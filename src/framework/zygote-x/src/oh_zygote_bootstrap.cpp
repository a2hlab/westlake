/*
 * OH adaptation for zygote-x — see oh_zygote_bootstrap.h.
 *
 * Design: doc/design/infra/zygote_x_design_v2.html section G1.
 * Every non-obvious constant below carries the source fact that forces it.
 */

#define LOG_TAG "zygote-x"

#include <cctype>
#include "oh_zygote_bootstrap.h"
#include "oh_zygote_env.h"

#include "oh_native_service_manager.h"

#include <dlfcn.h>
#include <map>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/resource.h>
#include <sys/stat.h>
#ifdef __linux__
#include <sys/syscall.h>
#endif
#include <sys/system_properties.h>
#include <time.h>
#include <unistd.h>

#include <string>
#include <vector>

#include <cutils/properties.h>
#include <property_info_serializer/property_info_serializer.h>
#include <utils/Log.h>
#include <log/oh_probe.h>  // oh_log_mark_zygote()

/*
 * LIBC_PLATFORM symbols (bionic/libc/libc.map.txt:1786-1790) are resolved at
 * RUNTIME, not at link time. Measured 2026-08-04, and this correction matters:
 *
 *   libc variant                          exports __system_property_area_init
 *   android_arm_armv8-a_shared_current            NO   <- what Soong links
 *   android_arm_armv8-a_shared_apex10000          YES
 *   out/aosp_lib/bionic/libc.so (deployed)        YES  (T @0x57174)
 *
 * Soong links app_process against the '_current' STUB, which deliberately omits
 * the LIBC_PLATFORM version block, so an ordinary extern "C" declaration fails
 * the link with "undefined symbol: __system_property_area_init" even though the
 * libc we actually ship exports it. PoC-6 concluded these were linkable, but it
 * linked a hand-picked libc.so path (the apex variant) rather than the one the
 * real build uses — the probe answered a question the build never asks.
 *
 * dlsym against the loaded libc is therefore the correct binding: it consults
 * the real library present at runtime instead of the link-time stub. A NULL
 * result is reported rather than skipped, so a libc without these symbols shows
 * up immediately instead of as a mysteriously empty property area.
 */
using SysPropAreaInitFn = int (*)();
using SysPropAddFn = int (*)(const char*, unsigned int, const char*, unsigned int);
using SysPropSetFilenameFn = int (*)(const char*);

namespace android {
namespace {

/*
 * Boot classpath, carried over verbatim from the appspawn-x implementation
 * (framework/appspawn-x/src/main.cpp:62-98) together with its ordering rules.
 * Image-vs-BCP rule (Route B, 2026-08-14): ART only requires the boot image's
 * BCP to be a PREFIX of this runtime BCP (image_space.cc:3644 "oat BCP is a
 * prefix of current BCP"); BCP jars past the image are opened as raw dex via
 * AddExtraBootDexFiles (runtime.cc:1902-1925) — the official path, not a
 * fallback.  The image is built from the FIRST 14 entries here
 * (build/inner/gen_boot_image.sh [B-7]); the tail jars (15th to 31st:
 * framework-bluetooth.jar, the AOSP 17 module jars below, framework-wifi.jar
 * (2026-11-18, R-ADP-074 A-1: the real com.android.wifi API jar), ext.jar and
 * oh-adapter-framework.jar) deliberately have NO
 * image segment, so changing either needs only a jar push + zygote restart,
 * never a boot image rebuild -- for the tail jar itself.  Moving a module from
 * the stub jar (#8, inside the image prefix) to the tail, as framework-wifi.jar
 * did (2026-11-18), also changes the stub jar and therefore the image: that is a
 * group deploy (deploy/DEPLOY_SOP.md, "r9 Wi-Fi 组").  framework-bluetooth.jar (2026-08-18, B1-a,
 * bluetooth_adapter_design_v2.html) is the real com.android.btservices API
 * jar: it supplies android.bluetooth.BluetoothAdapter et al, absent from
 * every other BCP jar (Toutiao bdlocation NCDFE crash); its classes that ARE
 * stubbed in adapter-mainline-stubs.jar (#8) stay shadowed by the stub —
 * reviewed [keep-stub] waivers in aosp_native_modules.txt.  The module jars
 * after it (R-039's eleven, 2026-11-04, plus later additions) hold classes AOSP 17 moved out of
 * framework.jar into modules (location, network security config, NFC,
 * profiling, telecom, telephony, tethering, connectivity-b, config
 * infrastructure, on-device intelligence, web app; permission-s added 2026-11-10 for
 * EnhancedConfirmationFrameworkInitializer; sdksandbox added 2026-11-10 for
 * SdkSandboxActivityAuthority, which ActivityThread.performLaunchActivity calls
 * unconditionally; ext added 2026-11-17 (fix/stubs-ext): AOSP's "ext" boot
 * jar -- tagsoup for android.text.Html, libphonenumber for PhoneNumberUtils,
 * rappor -- whose classes had only empty stand-ins in the stubs jar);
 * framework.jar references them,
 * several from SystemServiceRegistry.<clinit>,
 * ActivityThread.handleBindApplication and performLaunchActivity, so they must
 * be on the BCP.  The
 * module list is build/inner/aosp_native_modules.txt.  oh-adapter-
 * framework.jar stays LAST (platform jars first, adapter jar last).  The
 * gen_boot_image.sh JARS list must stay an exact prefix of this array.
 *
 * Ordering rules that are not free to change:
 *   - conscrypt.jar after the ART/i18n jars and before the other mainline
 *     modules, mirroring real AOSP.  It supplies the JCA providers named by
 *     security.properties inside core-oj.jar and is the only SecureRandom
 *     provider; without it any app touching UUID.randomUUID() or TLS dies in
 *     Application.attachBaseContext.
 *   - adapter-mainline-stubs.jar BEFORE framework.jar.  dex2oat's "Skipping
 *     class ... previously found in stubs.jar" is benign, but with the stubs
 *     absent from the BCP, runtime Class.forName cannot find those classes.
 *   - framework.jar stays even though this project no longer builds or deploys
 *     it: most android.* classes live there and ART validates the BCP against
 *     the boot image segments.  Removing it requires removing
 *     boot-framework.{art,oat,vdex} in lockstep.
 */
using oh_zygote_env::kBootClasspath;  // oh_zygote_env.h, shared with the launcher (B′)

/*
 * DEX2OATBOOTCLASSPATH: the part of the boot class path that is compiled into
 * the boot image.  ART's contract (libartbase/base/file_utils.cc,
 * GetFirstMainlineFrameworkLibraryFilename): it MUST be a prefix of
 * BOOTCLASSPATH, and the jars after it are the "mainline" tail that the
 * default boot image location is derived from.  This list is therefore the
 * boot.oat header's bootclasspath verbatim (build/inner/gen_boot_image.sh;
 * measured on device 2026-09-20: 14 segments boot-*.art, ending at
 * framework.jar), i.e. kBootClasspath minus its tail (framework-bluetooth.jar,
 * the R-039 module jars, ext.jar and oh-adapter-framework.jar; route B: BCP tail
 * outside the image).
 * The previous 10-jar list (a musl-era carry-over that skipped okhttp,
 * bouncycastle, apache-xml and conscrypt although they are in the image) broke
 * the prefix rule; nothing failed only because zygote passes -Ximage and the
 * dexopt engine passes --image explicitly, so the derivation was never run.
 * Changing the boot image contents means changing this list in lockstep.
 */
using oh_zygote_env::kDex2oatBootClasspath;

/* Android world root on an OH filesystem (oh_zygote_env.h). */
using oh_zygote_env::kAndroidRoot;
using oh_zygote_env::kBootImage;

/*
 * OH init delivers the listening socket as a file descriptor named after the
 * service's socket entry; AOSP's ZygoteServer looks for the Android spelling
 * (Zygote.java:263,1097-1116 -> "ANDROID_SOCKET_" + name, and the native
 * android_get_control_socket in com_android_internal_os_Zygote.cpp:2614-2628).
 * Bridging the two names is all that is needed -- ZygoteServer and Zygote.java
 * are then used unmodified.  The pairs live in oh_zygote_env.h (the launcher,
 * B′, bridges the same two onto the initial stack).
 *
 * ZygoteServer's constructor creates the USAP pool socket unconditionally
 * (ZygoteServer.java:158) even while dalvik.vm.usap_pool_enabled keeps its
 * default false -- the flag gates pool USE, not socket creation.  AOSP's
 * own init.rc declares both sockets side by side for the same reason, so
 * zygote.cfg does too (socket entry "UsapPoolPrimary").
 */
using oh_zygote_env::kSocketBridges;

/*
 * Property area location -- the AOSP path, unchanged.
 *
 * Bionic hard-codes /dev/__properties__ in at least three places (PROP_FILENAME
 * in _system_properties.h:44, the probe in system_properties.cpp:76, and
 * LoadDefaultPath() reached from contexts_serialized.cpp:86), and there is no
 * evidence those are the only ones.  Moving the area was tried on 2026-08-05
 * and each hidden hard-coding surfaced as a separate silent failure, so the
 * area stays where every AOSP consumer already expects it and the OH policy is
 * extended instead: ohos_patches/.../appspawn/system/appspawn.te.patch grants
 * this domain exactly the operations measured as denied here.
 */
const char kPropDir[] = "/dev/__properties__";
const char kPropInfo[] = "/dev/__properties__/property_info";
const char kPropSerial[] = "/dev/__properties__/properties_serial";

/*
 * Build-time properties (2026-11-13): no built-in seed table.  As AOSP init's
 * PropertyLoadBootDefaults loads /system/etc/build.prop, zygote-x loads the
 * Android side's build.prop (loadBuildProps): Android framework facts and the
 * device integrator's choices -- ro.build.version.*, dalvik.vm.* (boot image,
 * madvise, heap tier, ...), ro.hardware.egl, ro.product.first_api_level, etc.
 * Facts OH holds come from OH parameters (seedDerivedProperties).
 */
const char* const kBuildPropFiles[] = {
    "/system/android/etc/build.prop",   // AOSP /system/etc/build.prop
};

/*
 * OH init cannot be relied on to deliver environment variables:
 *   - init_service_manager.c:1023 uses srcLen+1 as destMax in strcpy_s, so any
 *     value longer than 127 bytes corrupts the adjacent ServiceEnv structure;
 *   - the execve into the appspawn domain strips AT_SECURE-sensitive variables.
 * zygote.cfg has no env block: the zygote launcher (B′) builds the initial
 * environment from oh_zygote_env.h, and this function sets the same values
 * in-process, plus ANDROID_DNS_MODE (on bionic's AT_SECURE list: heap only, as
 * before), so a zygote started any other way is whole as well.
 * (Same reasoning and same list as appspawn-x, framework/appspawn-x/src/main.cpp:125-150,
 * plus ANDROID_ART_ROOT which appspawn-x never needed and zygote-x does.)
 */
void seedEnvironment() {
    setenv("BOOTCLASSPATH", kBootClasspath, 1);
    setenv("DEX2OATBOOTCLASSPATH", kDex2oatBootClasspath, 1);

    setenv("ANDROID_ROOT", kAndroidRoot, 1);
    setenv("ANDROID_DATA", "/data", 1);
    setenv("ANDROID_BOOT_IMAGE", kBootImage, 1);

    /*
     * AndroidRuntime::start LOG_FATALs when any of ART_ROOT / I18N_ROOT /
     * TZDATA_ROOT is unset (AndroidRuntime.cpp:1216-1231).  There is no apex
     * layout here, so all three point at the Android world root.  How much of
     * ART actually consults ANDROID_ART_ROOT under this layout is a Z1
     * verification item (design doc section 10.3 open point 2).
     */
    setenv("ANDROID_ART_ROOT", kAndroidRoot, 1);
    setenv("ANDROID_I18N_ROOT", kAndroidRoot, 1);
    setenv("ANDROID_TZDATA_ROOT", kAndroidRoot, 1);
    setenv("ICU_DATA", oh_zygote_env::kIcuData, 1);

    /*
     * DNS resolver: run every forked app in Bionic "local" mode so libc's
     * in-process resolver cache is enabled.  _res_cache_get_max_entries()
     * (res_cache.c:1456) returns 640 only when ANDROID_DNS_MODE=local, else 0.
     * On stock Android only netd sets this, because apps resolve through the
     * netd proxy socket (/dev/socket/dnsproxyd); that socket does not exist
     * here, so apps must self-resolve via nameservers injected into the per-netid
     * cache (oh_net_conn_client.cpp InjectDnsToBionic).  Without local mode that
     * cache is created with max_entries=0, and the first getaddrinfo lookup does
     * `hash % 0` over a zero-length entries array -> reads a garbage node pointer
     * -> SIGSEGV in _cache_lookup_p (observed in Cronet on toutiao).  The var
     * survives fork and is scrubbed only under AT_SECURE (libc_init_common.cpp:280),
     * which zygote-forked apps are not.
     */
    setenv("ANDROID_DNS_MODE", "local", 1);

    /*
     * The rest of the environment AOSP's init hands its zygote (R-ADP-105,
     * antivirt ENV-PARITY K3: an app's getenv() of a name AOSP always sets
     * returned NULL and the app's strlen() of it crashed).  Values are the ones
     * true for this layout; the cfg env block lists the non-empty ones too.
     *   system/core/rootdir/init.environ.rc.in:3,5,7,11,12 (early-init exports)
     *     ANDROID_BOOTLOGO 1, ANDROID_ASSETS /system/app, ANDROID_STORAGE /storage,
     *     EXTERNAL_STORAGE /sdcard, ASEC_MOUNTPOINT /mnt/asec;
     *     ANDROID_ASSETS follows ANDROID_ROOT (/system -> /system/android)
     *   [PARTIAL] EXTERNAL_STORAGE=/sdcard: on AOSP the root alias
     *     /sdcard -> /storage/self/primary makes it true; that alias is not on
     *     this board's root (C641) and whether an app's sandbox has it is not
     *     known yet.  Kept as AOSP's string (an app compares it with its own
     *     paths); a stat() from an app is the pending check.
     *   [PARTIAL] ASEC_MOUNTPOINT=/mnt/asec: AOSP init.rc:249 creates the dir;
     *     not created here (unverified that /mnt is writable at boot).  ASEC
     *     is gone from Android; nothing opens the path.
     *   DOWNLOAD_CACHE (AOSP init.rc:431, /data/cache) is not set here: OH's
     *     own init.cfg exports the same name and value, and it reaches the
     *     zygote's initial stack (board read C641, m05-d02, 2026-11-23).  The
     *     dir did not exist; zygote.cfg's boot job creates it (one-arg mkdir,
     *     [PARTIAL] 0755 root root, not AOSP init.rc:1001's 0770 system cache).
     *   init.rc:1050 load_exports /data/system/environ/classpath, written by
     *     derive_classpath.cpp:221-224: SYSTEMSERVERCLASSPATH and
     *     STANDALONE_SYSTEMSERVER_JARS, non-empty jar lists on AOSP.
     * [PARTIAL] the two system-server classpaths are empty here: there is no
     * system_server and no system-server jar on this device (OH provides the
     * system services, --start-system-server is never passed).  Empty is the
     * true value for this layout; getenv() returns "" rather than NULL.
     * Under the zygote launcher (B′, oh_zygote_launcher.cpp) all of these are
     * already on the initial exec stack, in AOSP's order, from the same
     * oh_zygote_env.h tables; setting them again here is a no-op there and keeps
     * a zygote started any other way (a diagnostic launch from a shell) whole.
     */
    /*
     * PATH: AOSP init sets it before anything else (first_stage_init.cpp:348-349
     * clearenv + setenv; init.cpp:1087) to bionic's _PATH_DEFPATH, which names
     * APEX / system_ext / odm dirs this device does not have.  The board's zygote
     * had no PATH at all (C641).  This layout's binaries: OH's /system/bin
     * first -- what bionic's built-in fallback searched before, so execvp of
     * sh / toybox tools resolves exactly as it did -- then the Android world's.
     */
    setenv(oh_zygote_env::kPath.name, oh_zygote_env::kPath.value, 1);
    for (const auto& v : oh_zygote_env::kInitEnvironExports) {
        setenv(v.name, v.value, 1);
    }
    for (const auto& v : oh_zygote_env::kClasspathExports) {
        setenv(v.name, v.value, 1);
    }
}

void bridgeInitSocket() {
    for (const auto& bridge : kSocketBridges) {
        const char* fd = getenv(bridge.ohEnv);
        if (fd == nullptr) {
            /* Not fatal: a shell-launched zygote-x for diagnosis has no init
             * sockets.  ZygoteServer will fail later with a clear message of
             * its own. */
            ALOGW("%s not set -- no init-provided socket to bridge", bridge.ohEnv);
            continue;
        }
        setenv(bridge.androidEnv, fd, 1);
        ALOGI("socket bridged: %s=%s -> %s", bridge.ohEnv, fd, bridge.androidEnv);
    }
}

/*
 * Scheme P-A (design doc section 3.2): build the property area in-process so
 * that fork children inherit it.
 *
 * Status: the link half is proven (PoC-6, poc/poc6_property_area/README.txt);
 * the runtime half is NOT yet measured on a device, and two preconditions
 * decide it:
 *   1. /dev/__properties__ must be creatable and writable from this domain --
 *      the path is hard-coded, see kPropDir above;
 *   2. ContextsSerialized always loads /dev/__properties__/property_info
 *      (contexts_serialized.cpp:84-88, property_info_parser.cpp:195-197).  On
 *      Android that file is produced at runtime by init
 *      (system/core/init/property_service.cpp:1239 CreateSerializedPropertyInfo);
 *      nothing on an OH device produces it, so we must generate it ourselves --
 *      that generator is NOT implemented yet and is why this function can still
 *      come back empty-handed.
 *
 * rc semantics, corrected 2026-08-05: fsetxattr CAN succeed on OH once the
 * contexts named by this bootstrap exist as types in the loaded kernel policy
 * (ohos_patches/.../appspawn/system/appspawn.te.patch declares default_prop and
 * properties_serial), and with that policy loaded __system_property_area_init
 * returns 0 (measured in the appspawn domain).  A -1 means those types are
 * missing from the RUNNING policy (fsetxattr EINVAL — typically because the
 * runtime-loaded policy.31 does not survive reboot); libc records the failure
 * and carries on (prop_area.cpp:69-84) while system_property_api.cpp:57-60
 * reports -1, so seeding is still judged by whether the writes below land.
 */
/*
 * Writes the serialized property_info trie that ContextsSerialized loads.  This
 * is what init does on Android (property_service.cpp CreateSerializedPropertyInfo)
 * and what nothing does on OH, so zygote-x does it for itself.
 *
 * The trie carries a single default context and no per-prefix entries.  That is
 * deliberate: every context string named here must exist as a type in the
 * loaded OH policy for fsetxattr to succeed (appspawn.te.patch declares exactly
 * the ones this bootstrap emits), so a per-prefix table would mean declaring
 * one OH policy type per Android property prefix — a large set to keep in sync
 * with AOSP, buying per-property enforcement nothing here relies on.
 */
bool writePropertyInfo() {
    const std::vector<android::properties::PropertyInfoEntry> infos;
    std::string trie;
    std::string error;
    if (!android::properties::BuildTrie(infos, "u:object_r:default_prop:s0", "string", &trie,
                                        &error)) {
        ALOGE("BuildTrie failed: %s", error.c_str());
        return false;
    }
    const int fd = open(kPropInfo, O_CREAT | O_WRONLY | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0) {
        ALOGE("open %s for write failed: %s", kPropInfo, strerror(errno));
        return false;
    }
    const char* p = trie.data();
    size_t left = trie.size();
    while (left > 0) {
        const ssize_t n = write(fd, p, left);
        if (n <= 0) {
            ALOGE("write %s failed: %s", kPropInfo, strerror(errno));
            close(fd);
            return false;
        }
        p += n;
        left -= static_cast<size_t>(n);
    }
    close(fd);
    ALOGI("generated %s (%zu bytes)", kPropInfo, trie.size());
    return true;
}

/*
 * Removes a property area left behind by a previous zygote-x in this same boot.
 *
 * Measured 2026-08-05: with a populated area already on disk, __system_property_area_init()
 * dies without a word (the process vanished between the socket-bridge log and the
 * area_init log; a control run with the area removed reached ART reproducibly).
 * Re-initialising an already-initialised, already-mapped area is simply not a
 * supported operation in libc.
 *
 * This is NOT a corner case: the area lives on /dev (tmpfs), so a reboot wipes
 * it, but any zygote restart WITHIN one boot — an init respawn or a manual
 * diagnostic rerun — lands on the previous run's area.  The area has exactly
 * one producer and one consumer tree (this process and its forked children), so
 * discarding it on startup is safe — nothing outside our own process tree can be
 * holding a mapping that matters after we are gone.
 */
void discardStaleArea() {
    /* ContextsSerialized lays out: property_info, properties_serial, plus one
     * file per context name.  We wrote a single default context, so the third
     * file is that one; glob-free removal keeps this free of dirent walking. */
    static const char* const kAreaFiles[] = {
            kPropInfo,
            kPropSerial,
            "/dev/__properties__/u:object_r:default_prop:s0",
    };
    int removed = 0;
    for (const char* f : kAreaFiles) {
        if (unlink(f) == 0) {
            removed++;
        } else if (errno != ENOENT) {
            ALOGW("unlink %s failed: %s (stale area may break area_init)", f, strerror(errno));
        }
    }
    if (removed > 0) {
        ALOGI("discarded stale property area (%d file(s)) -- restart within one boot", removed);
    }
}

namespace {

/*
 * Device-derived properties (2026-11-13).  An Android property that declares
 * a fact of THIS device is computed from the device / OH, never fixed here.
 *
 * OH parameters: zygote.cfg's boot job (before "start zygote") recreates
 * kDerivedDir and writes one file per Android property from the OH parameter
 * that holds the same fact (init expands ${param}; an unset parameter skips
 * the write, so its file is absent).  zygote only open/read/closes those
 * files: no OH library is loaded and no descriptor survives into the
 * fork-time FileDescriptorTable check.  A missing or invalid value is logged
 * and NOT seeded, so AOSP's own default applies -- nothing is invented.
 *
 * Facts OH does not hold are in build.prop (loadBuildProps), never derived
 * here: the heap tier (no OH memory-size parameter; /proc/meminfo is not open
 * to the appspawn domain), ro.hardware.egl, ro.product.first_api_level.
 */
constexpr char kDerivedDir[] = "/data/service/el1/public/zygote/props";

// Whole file content minus trailing whitespace; false when unreadable.
bool readTrimmed(const std::string& path, std::string& out) {
    out.clear();
    const int fd = open(path.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) return false;
    char buf[256];
    ssize_t n;
    while ((n = read(fd, buf, sizeof(buf))) > 0) {
        out.append(buf, static_cast<size_t>(n));
        if (out.size() > 4096) break;
    }
    close(fd);
    while (!out.empty() && (out.back() == '\n' || out.back() == '\r' || out.back() == ' ' ||
                            out.back() == '\t')) {
        out.pop_back();
    }
    // A grossly oversized OH file is garbage, treated as unreadable so nothing truncated is
    // published (#190 r1 C3).  The per-key identity length limit is in publishProp, so long
    // non-identity values (e.g. ro.build.display.id) are kept (#190 r2 C2).
    if (out.size() > 4096) {
        ALOGE("derived: %s is %zu bytes (oversized); treated as unreadable", path.c_str(), out.size());
        out.clear();
        return false;
    }
    return true;
}

// Exact raw regular-file reader for strict boolean handoff without opening any directory:
// - On Linux 5.6+ (OH7 / D600 / OnePlus 6), uses SYS_openat2(RESOLVE_NO_SYMLINKS) with
//   O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC, which requires ONLY dir:search on every
//   parent directory and file:{open,read} on the leaf (matching shipped policy.31 where
//   appspawn lacks rootfs/data_service_file dir open/read/getattr and data_service_el1_file
//   file getattr). Non-regular FIFOs/sockets are rejected via lseek(fd, 0, SEEK_CUR) (ESPIPE,
//   no getattr hook) and directories via read() (EISDIR).
// - On non-Linux hosts or ENOSYS fallback, walks every parent component with lstat() (rejecting
//   S_ISLNK / !S_ISDIR without opening directories), lstat()s the leaf, opens with
//   O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC, and checks fstat() S_ISREG + st_dev/st_ino
//   match against the leaf lstat().
// Never trims whitespace (exact token match with OH GetBoolParameter and AOSP ParseBool) and
// enforces a hard 4096-byte raw cap.
bool readExactHandoff(const std::string& dir, const char* leaf, std::string& out) {
    out.clear();
    if (dir.empty() || leaf == nullptr || leaf[0] == '\0' || strchr(leaf, '/') != nullptr) {
        errno = EINVAL;
        return false;
    }
    std::string fullPath = dir;
    if (fullPath.back() != '/') fullPath.push_back('/');
    fullPath.append(leaf);

    int fd = -1;
    bool usedOpenat2 = false;
#if defined(__linux__) && defined(SYS_openat2)
    {
        struct OpenHow {
            uint64_t flags;
            uint64_t mode;
            uint64_t resolve;
        };
        constexpr uint64_t kResolveNoSymlinks = 0x04ULL;
        OpenHow how{};
        how.flags = static_cast<uint64_t>(O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
        how.mode = 0;
        how.resolve = kResolveNoSymlinks;
        const long r = syscall(SYS_openat2, AT_FDCWD, fullPath.c_str(), &how, sizeof(how));
        if (r >= 0) {
            fd = static_cast<int>(r);
            usedOpenat2 = true;
        } else if (errno != ENOSYS) {
            return false;
        }
    }
#endif
    if (fd < 0) {
        // Portable / ENOSYS fallback: walk every directory prefix with lstat() (never open a dir).
        std::string prefix;
        size_t pos = 0;
        if (dir[0] == '/') {
            prefix = "/";
            while (pos < dir.size() && dir[pos] == '/') ++pos;
        }
        while (pos < dir.size()) {
            size_t slash = dir.find('/', pos);
            if (slash == std::string::npos) slash = dir.size();
            const std::string comp = dir.substr(pos, slash - pos);
            pos = slash;
            while (pos < dir.size() && dir[pos] == '/') ++pos;
            if (comp.empty() || comp == ".") continue;
            if (comp == "..") {
                errno = EINVAL;
                return false;
            }
            if (!prefix.empty() && prefix.back() != '/') prefix.push_back('/');
            prefix.append(comp);
            struct stat pst;
            if (lstat(prefix.c_str(), &pst) != 0) return false;
            if (S_ISLNK(pst.st_mode)) {
                errno = ELOOP;
                return false;
            }
            if (!S_ISDIR(pst.st_mode)) {
                errno = ENOTDIR;
                return false;
            }
        }
        struct stat lst;
        if (lstat(fullPath.c_str(), &lst) != 0) return false;
        if (S_ISLNK(lst.st_mode)) {
            errno = ELOOP;
            return false;
        }
        if (!S_ISREG(lst.st_mode)) {
            errno = S_ISDIR(lst.st_mode) ? EISDIR : EINVAL;
            return false;
        }
        fd = open(fullPath.c_str(), O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) return false;
        struct stat fst;
        if (fstat(fd, &fst) != 0) {
            const int saved = errno;
            close(fd);
            errno = saved;
            return false;
        }
        if (!S_ISREG(fst.st_mode) || fst.st_dev != lst.st_dev || fst.st_ino != lst.st_ino) {
            close(fd);
            errno = ELOOP;
            return false;
        }
    } else if (usedOpenat2) {
        // Reject FIFO / pipe / socket without requiring SELinux file:getattr (fstat).
        if (lseek(fd, 0, SEEK_CUR) < 0) {
            const int saved = errno;
            close(fd);
            errno = saved;
            return false;
        }
    }

    char buf[256];
    ssize_t n;
    while (true) {
        n = read(fd, buf, sizeof(buf));
        if (n < 0) {
            if (errno == EINTR) continue;
            const int saved = errno;
            close(fd);
            out.clear();
            errno = saved;
            return false;
        }
        if (n == 0) break;
        if (static_cast<size_t>(n) > 4096 - out.size()) {
            close(fd);
            ALOGE("derived: %s exceeds 4096 bytes (oversized); treated as unreadable",
                  fullPath.c_str());
            out.clear();
            errno = EFBIG;
            return false;
        }
        out.append(buf, static_cast<size_t>(n));
    }
    close(fd);
    return true;
}

bool isDigits(const std::string& s) {
    if (s.empty()) return false;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
    }
    return true;
}

// PROP_VALUE_MAX (bionic sys/system_properties.h): a value this long incl. the NUL
// is truncated by the classic __system_property_get even though Java's read_callback
// sees it whole, so the two identity views disagree.  Refuse to publish one (#190 r1
// C1), and refuse fingerprint components that would break the CTS brand/.../tags
// format (#190 r1 C2).
constexpr size_t kPropValueMax = 92;

bool isIdentityKey(const char* key) {
    // The fingerprint and the product identity.  Non-identity long ro.* values (e.g.
    // ro.build.version.known_codenames, ro.build.display.id) keep AOSP's long-property behaviour.
    static const char* const kIdentity[] = {
        "ro.build.fingerprint",
        "ro.product.brand", "ro.product.model", "ro.product.manufacturer",
        "ro.product.name", "ro.product.device",
        "ro.product.vendor.brand", "ro.product.vendor.model", "ro.product.vendor.manufacturer",
        "ro.product.vendor.name", "ro.product.vendor.device",
        // the build.* fields that are also fingerprint inputs.  AOSP Build.deriveFingerprint reads
        // ro.build.version.release (and ro.build.version.codename for a preview), so gate all three.
        "ro.build.version.release_or_codename", "ro.build.version.release",
        "ro.build.version.codename", "ro.build.id", "ro.build.version.incremental",
        "ro.build.type", "ro.build.tags",
    };
    for (const char* k : kIdentity) {
        if (strcmp(key, k) == 0) return true;
    }
    return false;
}

bool isFullFingerprintKey(const char* key) {
    // ro.build.fingerprint and every ro.<partition>.build.fingerprint
    // (Build.getFingerprintedPartitions reads ro.{vendor,odm,product,system,system_ext,bootimage}
    // .build.fingerprint).  Each must be a well-formed CTS fingerprint that fits PROP_VALUE_MAX, or
    // Java reconstructs a malformed/overlong partition fingerprint (#190 r5).
    static const char kSuffix[] = ".build.fingerprint";
    const size_t n = strlen(key), m = sizeof(kSuffix) - 1;
    return n >= m && strncmp(key, "ro.", 3) == 0 && strcmp(key + n - m, kSuffix) == 0;
}

bool isFingerprintComponentKey(const char* key) {
    // Every input of Build.deriveFingerprint (brand/product.name/device, and the build.* version
    // fields), in both the ro.product.* and ro.product.vendor.* variants.  Each must satisfy the CTS
    // fingerprint-field charset, or Java rebuilds a malformed fingerprint (#190 r2/r3).
    // model/manufacturer are identity but not fingerprint fields, so they are length-only and may
    // contain spaces.
    static const char* const kComp[] = {
        "ro.product.brand", "ro.product.name", "ro.product.device",
        "ro.product.vendor.brand", "ro.product.vendor.name", "ro.product.vendor.device",
        "ro.build.version.release_or_codename", "ro.build.version.release",
        "ro.build.version.codename", "ro.build.id", "ro.build.version.incremental",
        "ro.build.type", "ro.build.tags",
    };
    for (const char* k : kComp) {
        if (strcmp(key, k) == 0) return true;
    }
    return false;
}

// The non-vendor fingerprint components that Build.deriveFingerprint concatenates.  These are
// withheld at publish time (collected into g_fpCollect) so finalizeBuildFingerprint can enforce the
// PROP_VALUE_MAX aggregate bound: if the composed fingerprint would overflow, none of them are
// published, so Java derives an all-"unknown" (short) fingerprint instead of an overlong one.
bool isDeriveFingerprintInput(const char* key) {
    static const char* const kInput[] = {
        "ro.product.brand", "ro.product.name", "ro.product.device",
        "ro.build.version.release_or_codename", "ro.build.version.release",
        "ro.build.version.codename", "ro.build.id", "ro.build.version.incremental",
        "ro.build.type", "ro.build.tags",
    };
    for (const char* k : kInput) {
        if (strcmp(key, k) == 0) return true;
    }
    return false;
}

// Set non-null (pointing at a caller-owned map) while loadBuildProps/seedDerivedProperties run, so
// publishProp withholds the derive-fingerprint inputs for finalizeBuildFingerprint's aggregate gate.
std::map<std::string, std::string>* g_fpCollect = nullptr;

bool validFingerprintComponent(const std::string& s) {
    // CTS fingerprint field charset: 0-9 A-Z a-z . _ - (empty is allowed; it maps to "unknown").
    for (unsigned char c : s) {
        if (!(isalnum(c) || c == '.' || c == '_' || c == '-')) return false;
    }
    return true;
}

bool validBuildTags(const std::string& s) {
    // ro.build.tags / the fingerprint's tags field is a comma-separated list of CTS-charset tokens
    // (AOSP sysprop.mk, e.g. "release-keys" or "release-keys,debug"; CTS BuildVersionTest accepts
    // the comma list).  Each token must be non-empty and in the plain fingerprint charset -- no
    // leading/trailing/double comma -- or Build.deriveFingerprint rebuilds a malformed tags field.
    if (s.empty()) return false;
    size_t start = 0;
    for (size_t i = 0; i <= s.size(); ++i) {
        if (i == s.size() || s[i] == ',') {
            if (i == start) return false;                // empty token (leading/trailing/double comma)
            start = i + 1;
        } else if (!(isalnum((unsigned char)s[i]) || s[i] == '.' || s[i] == '_' || s[i] == '-')) {
            return false;
        }
    }
    return true;
}

// The CTS rule for a fingerprint component by key: ro.build.tags is a comma list; all others are the
// plain charset.  Used both at publish (publishProp) and inside the whole-fingerprint grammar.
bool validComponentForKey(const char* key, const std::string& value) {
    return (strcmp(key, "ro.build.tags") == 0) ? validBuildTags(value) : validFingerprintComponent(value);
}

bool fingerprintMatchesCts(const std::string& s) {
    // brand/product/device:release_or_codename/id/incremental:type/tags -- 8 fields with separators
    // / / : / / : / (the CTS BuildTest fingerprint grammar).  Fields 1-7 are the plain charset; the
    // 8th (tags) is a comma-separated CTS list.
    static const char seps[] = {'/', '/', ':', '/', '/', ':', '/'};
    size_t start = 0, sep = 0;
    for (size_t i = 0; i <= s.size(); ++i) {
        const bool end = (i == s.size());
        if (end || (sep < 7 && s[i] == seps[sep])) {
            if (i == start) return false;                // empty field
            const std::string field = s.substr(start, i - start);
            if (!(end ? validBuildTags(field) : validFingerprintComponent(field))) return false;
            if (end) return sep == 7;                    // all 7 separators consumed -> 8 fields
            ++sep;
            start = i + 1;
        }
    }
    return false;
}

bool publishProp(SysPropAddFn propAdd, const char* key, const std::string& value) {
    // Identity values must survive the classic __system_property_get (PROP_VALUE_MAX) so Java's
    // read_callback view and native get agree (#190 r1 C1); a fingerprint-component identity must
    // also satisfy the CTS charset, or Build.deriveFingerprint rebuilds a malformed fingerprint
    // from the raw prop (#190 r2 C1).  A refused identity value is logged and left unset -- never
    // published raw.
    if (isIdentityKey(key) && value.size() >= kPropValueMax) {
        ALOGE("%s: identity value length %zu >= PROP_VALUE_MAX; not seeded", key, value.size());
        return true;
    }
    if (isFullFingerprintKey(key) &&
        (!fingerprintMatchesCts(value) || value.size() >= kPropValueMax)) {
        ALOGE("%s: value '%s' (len %zu) is not a well-formed CTS fingerprint within PROP_VALUE_MAX; "
              "not seeded", key, value.c_str(), value.size());
        return true;  // a malformed/overlong partition fingerprint is refused; Java falls back/unsets
    }
    if (isFingerprintComponentKey(key) && !validComponentForKey(key, value)) {
        ALOGE("%s: identity value '%s' has a reserved character ('/' ':' or space, or a malformed "
              "tags list); not seeded", key, value.c_str());
        return true;
    }
    if (g_fpCollect != nullptr && (isDeriveFingerprintInput(key) ||
                                   strcmp(key, "ro.build.fingerprint") == 0)) {
        // Withhold the derive inputs AND a supplied ro.build.fingerprint; finalizeBuildFingerprint
        // publishes the fingerprint derived from the components (honest platform values win) only if
        // it fits PROP_VALUE_MAX (#190 r5 aggregate bound), and leaves a supplied fingerprint that
        // disagrees with those components unpublished so the two identities can't conflict (#190 r6).
        (*g_fpCollect)[key] = value;
        return true;
    }
    const int rc = propAdd(key, strlen(key), value.c_str(), value.size());
    if (rc != 0) {
        ALOGE("__system_property_add(%s) failed rc=%d", key, rc);
        return false;
    }
    return true;
}

bool seedDerivedProperties(SysPropAddFn propAdd) {
    bool ok = true;
    auto add = [&](const char* key, const std::string& value, const char* source) {
        ALOGI("derived %s=%s (%s)", key, value.c_str(), source);
        if (!publishProp(propAdd, key, value)) ok = false;
    };
    auto fromOh = [&](const char* key, std::string& value) -> bool {
        const std::string path = std::string(kDerivedDir) + "/" + key;
        if (!readTrimmed(path, value)) {
            ALOGE("derived %s: %s unreadable (errno=%d) - OH parameter unset or not delivered by "
                  "init; not seeded", key, path.c_str(), errno);
            return false;
        }
        return true;
    };
    std::string v;
    // Publish the single runtime D2 master switch from OH init (boot-only handoff: Android side
    // uses the boot value; changing persist.oh.adapter.gms_d2 mid-boot does NOT take effect on
    // Android and requires a device reboot so OH init re-runs zygote.cfg's boot job). Exact token
    // match aligns with OH param_wrapper.cpp and AOSP parsebool.cpp. Publish "true" ONLY on a
    // verified truthy handoff; on absent, invalid, or failed handoff (FIFO, symlink on props dir
    // or leaf, directory, oversized, EACCES, ...), leave the key ABSENT (default OFF, preserving
    // clean-boot property snapshot parity with main; loadBuildProps already refuses build.prop
    // presets) and continue startup cleanly.
    {
        const char* const d2Key = "persist.oh.adapter.gms_d2";
        const std::string d2Path = std::string(kDerivedDir) + "/" + d2Key;
        errno = 0;
        if (readExactHandoff(kDerivedDir, d2Key, v) &&
            (v == "1" || v == "y" || v == "yes" || v == "on" || v == "true")) {
            add(d2Key, "true", d2Path.c_str());
        } else if (errno != 0 && errno != ENOENT) {
            ALOGE("derived %s: %s rejected/unreadable (errno=%d); leaving absent (D2 OFF)",
                  d2Key, d2Path.c_str(), errno);
        }
    }
    // The _16kb fingerprint suffix keys off this property; seed it from the real page
    // size when build.prop did not, so the deployed path is not dead (#190 r1 C4).
    // D600 is a 4 KiB platform, so this is "false" there.
    if (!__system_property_find("ro.product.build.16k_page.enabled")) {
        add("ro.product.build.16k_page.enabled", getpagesize() == 16384 ? "true" : "false", "page size");
    }

    // 1. Device identity / locale / time zone / form factor: OH value as is.
    static const struct { const char* key; const char* vendorKey; } kVerbatim[] = {
        {"ro.product.model", "ro.product.vendor.model"},
        {"ro.product.brand", "ro.product.vendor.brand"},
        {"ro.product.manufacturer", "ro.product.vendor.manufacturer"},
        {"ro.product.name", "ro.product.vendor.name"},
        {"ro.product.device", "ro.product.vendor.device"},
        {"ro.hardware", nullptr}, {"ro.product.board", nullptr},
        {"ro.build.display.id", nullptr}, {"ro.serialno", nullptr},
        {"persist.sys.timezone", nullptr}, {"ro.product.locale", nullptr},
        {"ro.build.characteristics", nullptr},
    };
    for (const auto& entry : kVerbatim) {
        if (fromOh(entry.key, v)) {
            if (v.empty()) {
                ALOGE("derived %s: OH parameter is empty; not seeded", entry.key);
            } else {
                add(entry.key, v, "OH parameter");
                if (entry.vendorKey) add(entry.vendorKey, v, entry.key);
            }
        }
    }
    // persist.sys.locale is the user's override: empty in OH means "none set".
    if (fromOh("persist.sys.locale", v) && !v.empty()) add("persist.sys.locale", v, "OH parameter");

    // 2. Density in dpi (DisplayMetrics.DENSITY_DEVICE, a zygote-preloaded constant).
    if (fromOh("ro.sf.lcd_density", v)) {
        if (isDigits(v)) {
            add("ro.sf.lcd_density", v, "OH persist.window.screen.dpi");
        } else {
            ALOGE("derived ro.sf.lcd_density: OH value '%s' is not a dpi; not seeded", v.c_str());
        }
    }

    // 3. Build type: AOSP accepts user / userdebug / eng only.
    {
        auto valid = [](const std::string& t) { return t == "user" || t == "userdebug" || t == "eng"; };
        std::string t, alt;
        const bool have = fromOh("ro.build.type", t);
        if (have && valid(t)) {
            add("ro.build.type", t, "OH const.product.build.type");
        } else if (readTrimmed(std::string(kDerivedDir) + "/oh.vendor.build.type", alt) && valid(alt)) {
            ALOGI("derived ro.build.type: OH const.product.build.type='%s' is not an Android build "
                  "type; using ro.vendor.radio.build.type", t.c_str());
            add("ro.build.type", alt, "OH ro.vendor.radio.build.type");
        } else {
            ALOGE("derived ro.build.type: neither OH build type ('%s' / '%s') is user/userdebug/eng; "
                  "not seeded", t.c_str(), alt.c_str());
        }
    }

    // 4. Background blur: OH RenderService draws it while blurEnabled != 0.
    if (fromOh("ro.surface_flinger.supports_background_blur", v)) {
        add("ro.surface_flinger.supports_background_blur",
            (!v.empty() && v[0] == '0') ? "0" : "1", "OH persist.sys.graphic.blurEnabled");
    } else {
        // Unset parameter: RSSystemProperties::GetBlurEnabled defaults to "1".
        add("ro.surface_flinger.supports_background_blur", "1", "OH default of unset blurEnabled");
    }

    // 5. OpenGL ES version from OH's GLES system capabilities (3.0 / 2.0).
    {
        std::string g3, g2;
        const bool h3 = readTrimmed(std::string(kDerivedDir) + "/oh.gles3", g3);
        const bool h2 = readTrimmed(std::string(kDerivedDir) + "/oh.gles2", g2);
        if (h3 && g3 == "true") {
            add("ro.opengles.version", "196608", "OH SystemCapability GLES3");
        } else if (h2 && g2 == "true") {
            add("ro.opengles.version", "131072", "OH SystemCapability GLES2");
        } else {
            ALOGE("derived ro.opengles.version: no OH GLES capability; not seeded");
        }
    }

    // 6. CPU ABI lists from OH const.product.cpu.abilist (comma list, preferred
    //    first).  app_main (LP64) LOG_ALWAYS_FATALs on an empty abilist64, so a
    //    missing value is loud.  32-bit entries go to abilist32 (empty on a
    //    64-bit-only device, as on Android).
    if (fromOh("ro.product.cpu.abilist", v) && !v.empty()) {
        std::string l32, l64;
        size_t pos = 0;
        while (pos <= v.size()) {
            size_t end = v.find(',', pos);
            if (end == std::string::npos) end = v.size();
            const std::string abi = v.substr(pos, end - pos);
            if (!abi.empty()) {
                const bool is64 = abi == "arm64-v8a" || abi == "x86_64" || abi == "riscv64";
                std::string& dst = is64 ? l64 : l32;
                if (!dst.empty()) dst += ',';
                dst += abi;
            }
            pos = end + 1;
        }
        add("ro.product.cpu.abilist", v, "OH const.product.cpu.abilist");
        add("ro.product.cpu.abilist64", l64, "OH const.product.cpu.abilist (64-bit)");
        add("ro.product.cpu.abilist32", l32, "OH const.product.cpu.abilist (32-bit)");
        if (l64.empty()) {
            ALOGE("derived ro.product.cpu.abilist64 is empty (OH '%s') -- app_main aborts", v.c_str());
        }
    } else {
        ALOGE("derived ro.product.cpu.abilist: OH const.product.cpu.abilist unset -- app_main aborts");
    }
    return ok;
}

// AOSP init property_service.cpp, property_derive_build_fingerprint. Java
// Build.deriveFingerprint() first reads this same property when ART starts.
// Publish the withheld derive-fingerprint inputs (g_fpCollect is null here, so publishProp actually
// seeds them rather than re-collecting).  Each already passed its CTS/length gate when collected.
bool publishFingerprintComponents(SysPropAddFn propAdd,
                                  const std::map<std::string, std::string>& comp) {
    for (const auto& kv : comp) {
        // ro.build.fingerprint is withheld only to compare against the components; the honest
        // derived fingerprint is published by finalizeBuildFingerprint, never the supplied one.
        if (kv.first == "ro.build.fingerprint") continue;
        if (!publishProp(propAdd, kv.first.c_str(), kv.second)) return false;
    }
    return true;
}

bool finalizeBuildFingerprint(SysPropAddFn propAdd,
                              const std::map<std::string, std::string>& comp) {
    // A missing/empty component maps to "unknown", exactly as AOSP Build.deriveFingerprint and the
    // "unknown" default did, so the composed fingerprint stays well-formed.
    auto get = [&](const char* k) -> std::string {
        auto it = comp.find(k);
        return (it == comp.end() || it->second.empty()) ? std::string("unknown") : it->second;
    };
    const char* key = "ro.build.fingerprint";

    std::string name = get("ro.product.name");
    if (property_get_bool("ro.product.build.16k_page.enabled", false) && getpagesize() == 16384) {
        name += "_16kb";  // matches Build.deriveFingerprint's 16k suffix
    }
    // Compose the fingerprint from the withheld components (each already CTS-gated at collection).
    // This is byte-identical to what Java's Build.deriveFingerprint rebuilds from the same props, so
    // publishing it keeps the fingerprint consistent with Build.BRAND/PRODUCT/DEVICE/ID (#190 r6):
    // a fingerprint supplied by build.prop is used only to detect a disagreement -- the honest
    // component-derived value always wins and is what we publish.
    const std::string fingerprint =
            get("ro.product.brand") + "/" + name + "/" + get("ro.product.device") + ":" +
            get("ro.build.version.release_or_codename") + "/" + get("ro.build.id") + "/" +
            get("ro.build.version.incremental") + ":" + get("ro.build.type") + "/" +
            get("ro.build.tags");
    // Aggregate bound (#190 r5): Build.deriveFingerprint rebuilds this same string from the
    // component props when ro.build.fingerprint is unset.  If it would overflow PROP_VALUE_MAX (or
    // isn't well-formed), withhold the components too -- leave them unset ("unknown") and log -- so
    // Java can only derive a short all-"unknown" fingerprint, never an overlong one.
    if (fingerprint.size() >= kPropValueMax || !fingerprintMatchesCts(fingerprint)) {
        ALOGE("%s: composed fingerprint '%s' (len %zu) exceeds PROP_VALUE_MAX or fails CTS; "
              "components left unset", key, fingerprint.c_str(), fingerprint.size());
        return true;
    }
    auto supplied = comp.find(key);
    if (supplied != comp.end() && supplied->second != fingerprint) {
        ALOGI("%s: supplied '%s' disagrees with the component-derived '%s'; using the derived value "
              "so the fingerprint stays consistent with Build.BRAND/PRODUCT/DEVICE/ID",
              key, supplied->second.c_str(), fingerprint.c_str());
    }
    if (!publishFingerprintComponents(propAdd, comp)) return false;
    ALOGI("derived %s=%s (init fingerprint)", key, fingerprint.c_str());
    return publishProp(propAdd, key, fingerprint);
}

/*
 * AOSP init LoadProperties / PropertyLoadBootDefaults for the Android side's
 * build.prop files: "key=value" per line, '#' comments and blank lines
 * skipped, "import" (an init-only directive) ignored, key and value trimmed;
 * all files are read into one map (a later value overrides an earlier one)
 * and then written to the property area.  A missing file is an error: it
 * carries ro.build.version.*, without which Build.VERSION.<clinit> fails.
 */
bool loadBuildProps(SysPropAddFn propAdd) {
    bool ok = true;
    std::map<std::string, std::string> props;
    auto trim = [](std::string t) {
        size_t b = t.find_first_not_of(" \t\r");
        size_t e = t.find_last_not_of(" \t\r");
        return b == std::string::npos ? std::string() : t.substr(b, e - b + 1);
    };
    for (const char* file : kBuildPropFiles) {
        const int fd = open(file, O_RDONLY | O_CLOEXEC);
        if (fd < 0) {
            ALOGE("build.prop %s unreadable (errno=%d) -- its properties are not set", file, errno);
            ok = false;
            continue;
        }
        std::string data;
        char buf[4096];
        ssize_t n;
        while ((n = read(fd, buf, sizeof(buf))) > 0) data.append(buf, static_cast<size_t>(n));
        close(fd);
        size_t count = 0;
        size_t pos = 0;
        while (pos < data.size()) {
            size_t end = data.find('\n', pos);
            if (end == std::string::npos) end = data.size();
            const std::string line = trim(data.substr(pos, end - pos));
            pos = end + 1;
            if (line.empty() || line[0] == '#') continue;
            if (line.compare(0, 7, "import ") == 0) {
                ALOGI("build.prop %s: '%s' ignored (init-only directive)", file, line.c_str());
                continue;
            }
            const size_t eq = line.find('=');
            if (eq == std::string::npos) {
                ALOGE("build.prop %s: malformed line '%s'", file, line.c_str());
                continue;
            }
            props[trim(line.substr(0, eq))] = trim(line.substr(eq + 1));
            ++count;
        }
        ALOGI("build.prop %s: %zu properties", file, count);
    }
    for (const auto& kv : props) {
        // Defer an empty fingerprint to init-style derivation before the
        // write-once ro.* entry is created.
        if (kv.first == "ro.build.fingerprint" && kv.second.empty()) continue;
        // Runtime D2 switches must come solely from the OH boot handoff (seedDerivedProperties);
        // never let build.prop preset persist.oh.adapter.gms_* keys.
        if (strncmp(kv.first.c_str(), "persist.oh.adapter.gms_", 23) == 0) {
            ALOGE("build.prop must not preset %s=%s; ignored", kv.first.c_str(), kv.second.c_str());
            continue;
        }
        if (!publishProp(propAdd, kv.first.c_str(), kv.second)) ok = false;
    }
    return ok;
}

}  // namespace

bool bootstrapProperties() {
    struct stat st;
    if (stat(kPropDir, &st) != 0 && mkdir(kPropDir, 0755) != 0) {
        ALOGE("mkdir %s failed: %s -- property scheme P-A cannot proceed", kPropDir,
              strerror(errno));
        return false;
    }

    /* Point libc at our area BEFORE anything touches it.  A -1 here means the
     * running libc is stock AOSP (the dead stub), i.e. the wrong libc.so is
     * deployed — carrying on would build the area under /dev and be denied. */
    auto setFilename = reinterpret_cast<SysPropSetFilenameFn>(
            dlsym(RTLD_DEFAULT, "__system_property_set_filename"));
    if (setFilename == nullptr || setFilename(kPropDir) != 0) {
        ALOGE("__system_property_set_filename(%s) unavailable or refused -- deployed "
              "/system/android/lib64/libc.so lacks the adapter property-path patch "
              "(aosp_patches/bionic/libc/bionic/system_property_api.cpp.patch)", kPropDir);
        return false;
    }

    discardStaleArea();
    /* Measured on device 2026-08-04: the directory creates fine and the only
     * thing standing between us and a working property area was this file
     * (area_init returned -1/EBADF from LoadPath fstat'ing a failed open). */
    /* Unconditional: discardStaleArea() just removed any previous trie, and a
     * half-written one from a killed run must not be trusted either. */
    if (!writePropertyInfo()) {
        return false;
    }

    /* Resolved here rather than declared extern — see the header block. */
    auto areaInit = reinterpret_cast<SysPropAreaInitFn>(dlsym(RTLD_DEFAULT, "__system_property_area_init"));
    auto propAdd = reinterpret_cast<SysPropAddFn>(dlsym(RTLD_DEFAULT, "__system_property_add"));
    if (areaInit == nullptr || propAdd == nullptr) {
        ALOGE("dlsym failed: __system_property_area_init=%p __system_property_add=%p (%s). "
              "The running libc does not export LIBC_PLATFORM — check that "
              "/system/android/lib64/libc.so is the platform build, not a stub.",
              reinterpret_cast<void*>(areaInit), reinterpret_cast<void*>(propAdd), dlerror());
        return false;
    }

    const int rc = areaInit();
    ALOGI("__system_property_area_init rc=%d (0 is the healthy result; -1 means fsetxattr "
          "failed because default_prop/properties_serial are missing from the RUNNING kernel "
          "policy -- the runtime-loaded policy.31 does not survive reboot, reload it; see "
          "ohos_patches/.../appspawn/system/appspawn.te.patch)",
          rc);

    bool allSeeded = true;
    // Withhold the derive-fingerprint inputs while the loaders run; finalizeBuildFingerprint
    // publishes them only if their composition fits PROP_VALUE_MAX (#190 r5 aggregate bound).
    std::map<std::string, std::string> fpComponents;
    g_fpCollect = &fpComponents;
    // Build-time properties (AOSP init PropertyLoadBootDefaults).
    if (!loadBuildProps(propAdd)) {
        allSeeded = false;
    }
    // Device-derived properties: OH parameters (via zygote.cfg) + device files.
    if (!seedDerivedProperties(propAdd)) {
        allSeeded = false;
    }
    g_fpCollect = nullptr;
    if (!finalizeBuildFingerprint(propAdd, fpComponents)) {
        allSeeded = false;
    }
    /*
     * cache_key.* nonces -- the enable/invalidate tokens of AOSP's app-side
     * PropertyInvalidatedCaches.  PropertyInvalidatedCache.query treats an
     * absent property as NONCE_UNSET and recomputes every call (reserved values
     * 0..3); any other value enables the cache, and a change of value clears
     * it.  On Android each key is written by the system_server service that
     * owns the fact (PMS, DMS, UMS, ...) at boot and on every change.  There is
     * no system_server here, so this seed is the boot-time write, and the
     * per-change one is done from the app process by the adapter that plays
     * that service (package_cache_invalidator.cpp for package_info /
     * get_packages_for_uid, display_manager_adapter_jni.cpp for display_info),
     * through __system_property_update on the RW/MAP_SHARED mapping every
     * forked child inherits.
     *
     * Seeded only where the adapter either drives invalidation from an OH
     * change source, or answers a fact that cannot change within a boot
     * (marked "constant" below) -- a nonce with no invalidation behind it would
     * be a stale cache by construction, so keys whose service is not adapted
     * (accounts, device policy, lock settings) are deliberately left unset.
     * Values are random and differ per boot, the way the Java writers'
     * random nonces do, so a process that outlived a zygote restart cannot
     * mistake a stale cache for a fresh one; Java parses them with
     * Long.parseLong, hence positive.
     */
    static const char* const kCacheKeys[] = {
        "cache_key.package_info",          // PackageManager + PermissionManager; bumped on package/permission change
        "cache_key.get_packages_for_uid",  // ApplicationPackageManager; bumped with package_info
        "cache_key.display_info",          // DisplayManagerGlobal; bumped on OH IDisplayListener events
        "cache_key.has_system_feature",    // constant: features are a property of this build/device
        "cache_key.is_user_unlocked",      // constant: single always-unlocked user, no direct-boot
        "cache_key.is_user_unlocking",     // constant, same
        "cache_key.static_user_props",     // constant within a boot
        "cache_key.user_properties",       // constant within a boot
        "cache_key.is_compat_change_enabled", // constant: compat config is static, no PlatformCompat service
    };
    for (const char* key : kCacheKeys) {
        uint64_t nonce = 0;
        if (getrandom(&nonce, sizeof(nonce), 0) != static_cast<ssize_t>(sizeof(nonce))) {
            struct timespec ts;
            clock_gettime(CLOCK_MONOTONIC, &ts);
            nonce = (static_cast<uint64_t>(ts.tv_sec) << 32) ^ static_cast<uint64_t>(ts.tv_nsec)
                    ^ (static_cast<uint64_t>(getpid()) << 48) ^ reinterpret_cast<uintptr_t>(key);
        }
        nonce &= 0x7fffffffffffffffULL;
        if (nonce <= 3) nonce += 4;
        char value[32];
        const int n = snprintf(value, sizeof(value), "%llu", static_cast<unsigned long long>(nonce));
        const int addRc = propAdd(key, strlen(key), value, static_cast<size_t>(n));
        if (addRc != 0) {
            ALOGE("__system_property_add(%s) failed rc=%d -- that AOSP cache stays in "
                  "NONCE_UNSET bypass in every app process", key, addRc);
            allSeeded = false;
        } else {
            ALOGI("%s seeded = %s", key, value);
        }
    }

    if (allSeeded) {
        ALOGI("property area seeded: build.prop + OH-derived + %zu cache_key nonces",
              sizeof(kCacheKeys) / sizeof(kCacheKeys[0]));
    }
    return allSeeded;
}

/*
 * ART's ClassLinker parses dex recursively deeply enough that the default stack
 * is not sufficient; appspawn-x carried the same 16 MB floor
 * (framework/appspawn-x/src/main.cpp:225-228).  Children inherit it.
 */
void raiseStackLimit() {
    struct rlimit rl;
    if (getrlimit(RLIMIT_STACK, &rl) != 0) {
        ALOGW("getrlimit(RLIMIT_STACK) failed: %s", strerror(errno));
        return;
    }
    const rlim_t wanted = 16 * 1024 * 1024;
    if (rl.rlim_cur >= wanted) {
        return;
    }
    rl.rlim_cur = wanted;
    if (rl.rlim_max != RLIM_INFINITY && rl.rlim_max < wanted) {
        rl.rlim_cur = rl.rlim_max;
    }
    if (setrlimit(RLIMIT_STACK, &rl) != 0) {
        ALOGW("setrlimit(RLIMIT_STACK, %llu) failed: %s", (unsigned long long)rl.rlim_cur,
              strerror(errno));
    }
}

}  // namespace

void OhZygoteBootstrap() {
    // First, before any log line: tell liblog this process is the zygote.  The
    // transport's own cmdline test cannot see it yet (setArgv0("zygote") runs
    // later in app_main), and getting it wrong dlopens begetutil, whose OH hilog
    // client socket then fails the fork-time fd audit (2026-11-10).
    oh_log_mark_zygote();
    ALOGI("zygote-x bootstrap: pid=%d uid=%d", (int)getpid(), (int)getuid());
    seedEnvironment();
    bridgeInitSocket();
    raiseStackLimit();
    if (!bootstrapProperties()) {
        /*
         * Deliberately not fatal here.  app_main and AndroidRuntime have their
         * own hard checks a few hundred microseconds later
         * (app_main.cpp:313-318, AndroidRuntime.cpp:1090-1101) and aborting
         * there names the missing property, whereas aborting here would only
         * say "properties failed".  The error logged above is the diagnosis;
         * this line records the consequence.
         */
        ALOGE("property bootstrap incomplete; continuing startup (see preceding errors)");
    }

    /*
     * Must come after the property area is up, so that the router's own log
     * lines have an outlet, and must come before anything in this process
     * calls defaultServiceManager() -- libbinder aborts on a late install.
     *
     * Without it, the first C++ caller of defaultServiceManager() spins
     * forever inside WaitForProperty("servicemanager.ready"), a property this
     * device never grows.  Observed cost: hwui's preload thread blocks inside
     * egl_init_drivers() while holding libEGL's driver mutex, so the real
     * RenderThread never gets past eglGetDisplay and the frame never lands.
     * See service_manager_adapter_design_v2.html chapters 3 and 6.2.
     */
    oh_adapter::InstallOhNativeServiceManager();
}

}  // namespace android
