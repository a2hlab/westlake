/*
 * oh_atrace_param_gate.cpp — OpenHarmony parameter gate for AOSP atrace
 * (direction 2 / Bionic).
 *
 * Compiled INTO the real AOSP libcutils.so (added to the android srcs of
 * system/core/libcutils/Android.bp by aosp_patches/.../Android.bp.patch; the
 * file is COPY'd next to the AOSP sources by apply_bionic_runtime_patches).
 *
 * Why this exists: on Android the atrace tool flips the Bionic property
 * debug.atrace.tags.enableflags through init's property_service and every
 * ATRACE_* site notices via the property serial (trace-dev.inc atrace_init).
 * This device has no property_service: the Bionic property area is seeded
 * once by zygote and nothing can write it afterwards, so the AOSP marks were
 * either permanently off or permanently on.  OpenHarmony's own switch is the
 * hitrace tool writing the system parameter debug.hitrace.tags.enableflags
 * (0 when no capture is running) into the shared parameter area, and
 * hitrace_meter noticing it with one atomic read of the area's commit id per
 * call (CachedParameterGetChanged, param/sys_param.h).  trace-dev.inc is
 * patched to take its "sequence number" and its tag mask from here, so the
 * OH switch drives the AOSP marks too.
 * Design: doc/design/infra/debug_bridge_design_v2.html section 4.2.
 *
 * Contract with trace-dev.inc (both extern "C"):
 *   oh_atrace_gate_seq()  replaces __system_property_serial(): returns a value
 *                         that changes whenever either OH parameter changed
 *                         since the previous call.
 *   oh_atrace_gate_tags() replaces the property_get() half of
 *                         atrace_get_property(): the OH tag mask mapped to
 *                         ATRACE_TAG_* bits with the per-app filter
 *                         (debug.hitrace.app_pid) applied.  The caller ORs
 *                         ATRACE_TAG_ALWAYS and masks ATRACE_TAG_VALID_MASK.
 *
 * Parameter client: liboh_kit_begetutil.so (the oh-kit port of OH's
 * libbegetutil) is dlopen'd on first use, the same way OH's ipc lazily loads
 * hitrace_meter (ipc_trace.cpp).  Only CachedParameterCreate is resolved by
 * name; CachedParameterGetChanged / CachedParameterGet are static inline in
 * oh_sys_param.h (verbatim copy of OH's param/sys_param.h, same COPY step).
 *
 * Timing mirrors hitrace_meter::PrepareTraceMarker: nothing is created before
 * 25 s of uptime (parameter service warm-up) and a failed creation is retried
 * at most once per second.  Until handles exist every tag is off, exactly the
 * state Android is in with no atrace running.
 *
 * Zygote: the gate stays INACTIVE in the zygote -- the process whose parent is
 * init (ppid 1) AND whose cmdline is "zygote" -- so handles are created by
 * each app after fork.  A child has ppid == zygote and is recognised on its
 * first atrace call, before setArgV0 renames it (a cmdline-only test left the
 * child inactive for up to 2 s of its cold start, measured 2026-09-14).  Measured
 * 2026-09-14: activating in zygote killed every fork.  Creating the handles
 * makes begetutil log through OH's hilog client (PARAM_LOGI in
 * InitParamWorkSpace and friends), and that client keeps an UNNAMED AF_UNIX
 * datagram socket open; the zygote's fork-time descriptor audit
 * (fd_utils.cpp GetSocketName) rejects every unnamed socket, and unlike the
 * adapter's liblog transport the OH client takes no part in
 * __android_log_close().  AOSP itself keeps the zygote out of tracing
 * (atrace_set_tracing_enabled exists for exactly that), so no zygote preload
 * marks is the native behaviour, not a loss.  No thread is created here
 * either: zygote must be single-threaded before fork
 * (ZygoteHooks.waitUntilAllThreadsStopped).
 *
 * Concurrency: CachedParameterGetChanged mutates the handle without a lock;
 * hitrace_meter calls it from any thread the same way, so the exposure is
 * identical to OH's own client.  Handle creation is serialised by a mutex.
 */
#define LOG_TAG "cutils-trace"

#include <dlfcn.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <atomic>

#include <cutils/trace.h>
#include <log/log.h>

// Verbatim OH header: its fallback param_atomic_uint64_load() leaves the
// `order` argument unused, which AOSP's -Werror=unused-parameter rejects.
// Silence it for the include only; the header itself is not edited.
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wunused-parameter"
#include "oh_sys_param.h"
#pragma clang diagnostic pop
// liblog (oh_hilog_transport.cpp): the zygote marker set by zygote-x's
// OhZygoteBootstrap().  Weak, the way oh_environment.cpp takes
// oh_adapter_probe_on: an older liblog without it leaves the cmdline test alone.
extern "C" int oh_log_is_zygote(void) __attribute__((weak));

namespace {

// Parameter names: base/hiviewdfx/hitrace/common/common_define.h
constexpr const char kOhTagsParam[] = "debug.hitrace.tags.enableflags";
constexpr const char kOhAppPidParam[] = "debug.hitrace.app_pid";
constexpr const char kBegetutilLib[] = "liboh_kit_begetutil.so";
// hitrace_meter.cpp PrepareTraceMarker: "register after boot 25s".
constexpr time_t kWarmupSeconds = 25;
constexpr time_t kRetrySeconds = 1;

typedef CachedHandle (*CachedParameterCreateFn)(const char* name, const char* defValue);

// OH hitrace tag bit -> ATRACE_TAG_* mask.  OH bit numbers are the
// HITRACE_TAG_* values of hitrace_meter.h / the tag_offset fields of
// config/hitrace_utils.json; the category names are what the hitrace
// command takes on its command line.
struct TagMap {
    int ohBit;
    uint64_t atraceTags;
};
constexpr TagMap kTagMap[] = {
    {62, ATRACE_TAG_APP | ATRACE_TAG_VIEW | ATRACE_TAG_WEBVIEW | ATRACE_TAG_RESOURCES |
         ATRACE_TAG_DALVIK | ATRACE_TAG_DATABASE | ATRACE_TAG_SYNC_MANAGER},   // app
    {38, ATRACE_TAG_GRAPHICS | ATRACE_TAG_HAL},                               // graphic
    {39, ATRACE_TAG_VIEW},                                                    // ace
    {31, ATRACE_TAG_ACTIVITY_MANAGER | ATRACE_TAG_PACKAGE_MANAGER |
         ATRACE_TAG_SYSTEM_SERVER},                                           // ability
    {48, ATRACE_TAG_WINDOW_MANAGER},                                          // window
    {35, ATRACE_TAG_AUDIO},                                                   // zaudio
    {33, ATRACE_TAG_VIDEO | ATRACE_TAG_CAMERA},                               // zmedia
    {32, ATRACE_TAG_VIDEO | ATRACE_TAG_CAMERA},                               // zcamera
    {34, ATRACE_TAG_VIDEO | ATRACE_TAG_CAMERA},                               // zimage
    {42, ATRACE_TAG_INPUT},                                                   // multimodalinput
    {56, ATRACE_TAG_POWER | ATRACE_TAG_THERMAL},                              // power
    {46, ATRACE_TAG_AIDL},                                                    // rpc
    {47, ATRACE_TAG_DALVIK},                                                  // ark
    {12, ATRACE_TAG_BIONIC},                                                  // musl
    {23, ATRACE_TAG_NETWORK},                                                 // net
    {24, ATRACE_TAG_WEBVIEW},                                                 // nweb
    {41, ATRACE_TAG_ADB | ATRACE_TAG_VIBRATOR | ATRACE_TAG_NNAPI | ATRACE_TAG_RRO},  // misc
};

pthread_mutex_t gLock = PTHREAD_MUTEX_INITIALIZER;
std::atomic<CachedHandle> gTagsHandle{nullptr};
std::atomic<CachedHandle> gAppPidHandle{nullptr};
std::atomic<uint32_t> gSeq{0};
time_t gNextTry = 0;                        // guarded by gLock
CachedParameterCreateFn gCreate = nullptr;  // guarded by gLock
bool gLoadFailureLogged = false;            // guarded by gLock

time_t uptimeSeconds() {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return 0;
    }
    return ts.tv_sec;
}

// Decimal parse with the same acceptance rule as hitrace's StringToUint64
// (utils/common_utils.cpp): whole string, no sign, no error -> value; else 0.
uint64_t parseUint64(const char* s) {
    if (s == nullptr || *s == '\0' || *s == '-') {
        return 0;
    }
    char* end = nullptr;
    unsigned long long v = strtoull(s, &end, 10);
    if (end == s || *end != '\0') {
        return 0;
    }
    return static_cast<uint64_t>(v);
}

int64_t parseInt64(const char* s) {
    if (s == nullptr || *s == '\0') {
        return -1;
    }
    char* end = nullptr;
    long long v = strtoll(s, &end, 10);
    if (end == s || *end != '\0') {
        return -1;
    }
    return static_cast<int64_t>(v);
}

// True while this process is the zygote (see the file header).  Read fresh on
// every attempt: a forked child inherits nothing cached here and its ppid is
// the zygote's pid, never 1.
bool isZygoteProcess() {
    // The marker is authoritative: AOSP 17 app_main runs the zygote's bootstrap
    // (and its first log lines) before setArgv0("zygote"), so the cmdline below
    // still reads "/system/bin/zygote" there and would answer "not the zygote".
    if (oh_log_is_zygote != nullptr && oh_log_is_zygote() != 0) {
        return true;
    }
    if (getppid() != 1) {
        return false;
    }
    char cmdline[64] = {0};
    int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        return true;  // cannot tell: stay inactive, retry later
    }
    ssize_t n = read(fd, cmdline, sizeof(cmdline) - 1);
    close(fd);
    if (n <= 0) {
        return true;
    }
    cmdline[n] = '\0';
    return strcmp(cmdline, "zygote") == 0;
}

// Creates the two parameter handles lazily.  Returns true when both exist.
bool ensureHandles() {
    if (gTagsHandle.load(std::memory_order_acquire) != nullptr &&
        gAppPidHandle.load(std::memory_order_acquire) != nullptr) {
        return true;
    }
    time_t now = uptimeSeconds();
    if (now < kWarmupSeconds) {
        return false;
    }
    pthread_mutex_lock(&gLock);
    bool ok = gTagsHandle.load(std::memory_order_relaxed) != nullptr &&
              gAppPidHandle.load(std::memory_order_relaxed) != nullptr;
    if (ok) {
        pthread_mutex_unlock(&gLock);
        return true;
    }
    // Zygote test first and unthrottled: the throttle only covers a failed
    // dlopen / create below, and a child must not inherit a wait from its
    // parent's last attempt.
    if (isZygoteProcess()) {
        pthread_mutex_unlock(&gLock);
        return false;
    }
    if (now < gNextTry) {
        pthread_mutex_unlock(&gLock);
        return false;
    }
    gNextTry = now + kRetrySeconds;
    if (gCreate == nullptr) {
        void* lib = dlopen(kBegetutilLib, RTLD_NOW | RTLD_LOCAL);
        if (lib != nullptr) {
            gCreate = reinterpret_cast<CachedParameterCreateFn>(dlsym(lib, "CachedParameterCreate"));
        }
        if (gCreate == nullptr) {
            if (!gLoadFailureLogged) {
                ALOGW("OH parameter gate: %s / CachedParameterCreate unavailable (%s); "
                      "atrace tags stay off", kBegetutilLib, dlerror());
                gLoadFailureLogged = true;
            }
            pthread_mutex_unlock(&gLock);
            return false;
        }
    }
    if (gTagsHandle.load(std::memory_order_relaxed) == nullptr) {
        gTagsHandle.store(gCreate(kOhTagsParam, "0"), std::memory_order_release);
    }
    if (gAppPidHandle.load(std::memory_order_relaxed) == nullptr) {
        gAppPidHandle.store(gCreate(kOhAppPidParam, "-1"), std::memory_order_release);
    }
    ok = gTagsHandle.load(std::memory_order_relaxed) != nullptr &&
         gAppPidHandle.load(std::memory_order_relaxed) != nullptr;
    if (ok) {
        // A capture may already be running: force one tag reload right away,
        // CachedParameterGetChanged reports "unchanged" for a fresh handle.
        gSeq.fetch_add(1, std::memory_order_acq_rel);
    }
    pthread_mutex_unlock(&gLock);
    return ok;
}

}  // namespace

extern "C" uint32_t oh_atrace_gate_seq(void) {
    if (!ensureHandles()) {
        return gSeq.load(std::memory_order_acquire);
    }
    int changed = 0;
    CachedParameterGetChanged(gTagsHandle.load(std::memory_order_acquire), &changed);
    if (changed != 0) {
        gSeq.fetch_add(1, std::memory_order_acq_rel);
    }
    changed = 0;
    CachedParameterGetChanged(gAppPidHandle.load(std::memory_order_acquire), &changed);
    if (changed != 0) {
        gSeq.fetch_add(1, std::memory_order_acq_rel);
    }
    return gSeq.load(std::memory_order_acquire);
}

extern "C" uint64_t oh_atrace_gate_tags(void) {
    if (!ensureHandles()) {
        return 0;
    }
    uint64_t ohTags = parseUint64(CachedParameterGet(gTagsHandle.load(std::memory_order_acquire)));
    uint64_t tags = 0;
    for (const TagMap& m : kTagMap) {
        if (ohTags & (1ULL << m.ohBit)) {
            tags |= m.atraceTags;
        }
    }
    int64_t appPid = parseInt64(CachedParameterGet(gAppPidHandle.load(std::memory_order_acquire)));
    if (appPid > 0 && appPid != static_cast<int64_t>(getpid())) {
        tags &= ~static_cast<uint64_t>(ATRACE_TAG_APP);
    }
    return tags;
}
