/*
 * OH child specialization for the AOSP zygote (direction 2 / zygote-x G3).
 *
 * The AOSP specialization sequence assumes Android's process identity model:
 * seapp_contexts for the SELinux domain, and no notion of an OH access token.
 * Neither exists here, so two steps are swapped for their OH equivalents while
 * the rest of SpecializeCommon runs unmodified:
 *
 *   AOSP                                  OH (this file)
 *   ------------------------------------  ------------------------------------
 *   (none)                                SetSelfTokenID -- access token ioctl
 *   selinux_android_setcontext(seapp)     HapContext::HapDomainSetcontext(sehap)
 *
 * Both call into liboh_shim_appsec.so, which is the OH source ported to Bionic
 * (framework/oh-kit/appsec); the musl libhap_restorecon.z.so cannot be loaded
 * into this process (oh_interface_bionic_impl_design 1.2.1).
 *
 * Ordering (zygote_x_design 5.3, unchanged by this file): token -> DAC
 * (setresgid/setresuid) -> setcon -> postForkChildHooks.
 */

#include "oh_os_Zygote.h"

#include <android-base/stringprintf.h>
#include <inttypes.h>
#include <nativehelper/JNIHelp.h>
#include <nativehelper/ScopedUtfChars.h>
#include <sys/types.h>

#include "hap_restorecon.h"
#include "token_setproc.h"

namespace android {
namespace zygote_oh {

namespace {

// The OH half of a spawn request: parsed from the appspawn TLVs by
// OhZygoteConnection and handed down just before forkAndSpecialize.
//
// Plain globals rather than TLS or a parameter chain, because the zygote is
// single-threaded at this point -- the same invariant AOSP itself relies on
// for the whole fork path (ZygoteHooks.preFork has already stopped the ART
// daemons, Zygote.java:359).  The setter runs on the connection thread
// immediately before the fork, and the child reads them before it starts any
// thread of its own.
std::string gApl;
std::string gExtensionType;
uint64_t gHapFlags = 0;
uint64_t gAccessTokenIdEx = 0;

void OhZygoteConnection_nativeSetOhSpawnContext(JNIEnv* env, jclass, jstring apl,
                                                jstring extension_type, jlong hap_flags,
                                                jlong access_token_id_ex) {
    gApl = (apl != nullptr) ? ScopedUtfChars(env, apl).c_str() : "";
    gExtensionType = (extension_type != nullptr) ? ScopedUtfChars(env, extension_type).c_str() : "";
    gHapFlags = static_cast<uint64_t>(hap_flags);
    gAccessTokenIdEx = static_cast<uint64_t>(access_token_id_ex);
}

const JNINativeMethod kOhZygoteConnectionMethods[] = {
    {"nativeSetOhSpawnContext", "(Ljava/lang/String;Ljava/lang/String;JJ)V",
     reinterpret_cast<void*>(OhZygoteConnection_nativeSetOhSpawnContext)},
};

}  // namespace

int RegisterOhZygoteNatives(JNIEnv* env) {
    return jniRegisterNativeMethods(env, "com/android/internal/os/OhZygoteConnection",
                                    kOhZygoteConnectionMethods,
                                    sizeof(kOhZygoteConnectionMethods) /
                                            sizeof(kOhZygoteConnectionMethods[0]));
}

void OhSetSelfTokenId(const OhFailFn& fail_fn) {
    if (gAccessTokenIdEx == 0) {
        // No token in the request.  OH's own spawner treats this as "nothing to
        // set" rather than an error; the OH-side gap that leaves the process
        // without a token is tracked separately (zygote_x_design 5.2, P4).
        return;
    }
    const int rc = SetSelfTokenID(gAccessTokenIdEx);
    if (rc != 0) {
        fail_fn(android::base::StringPrintf("SetSelfTokenID(0x%" PRIx64 ") failed: rc=%d",
                                            gAccessTokenIdEx, rc));
    }
}

void OhSetHapDomainContext(uid_t uid, const char* nice_name, const OhFailFn& fail_fn) {
    HapDomainInfo info;
    info.apl = gApl;
    info.packageName = (nice_name != nullptr) ? nice_name : "";
    info.extensionType = gExtensionType;
    info.hapFlags = gHapFlags;
    info.uid = static_cast<uint32_t>(uid);

    HapContext hapContext;
    const int rc = hapContext.HapDomainSetcontext(info);
    if (rc != 0) {
        // Fatal, like the selinux_android_setcontext call this replaces: the
        // alternative is an app running in the spawner's domain.
        fail_fn(android::base::StringPrintf(
                "HapDomainSetcontext(uid=%d, apl=\"%s\", package=\"%s\", hapFlags=0x%" PRIx64
                ") failed: rc=%d",
                uid, info.apl.c_str(), info.packageName.c_str(), info.hapFlags, rc));
    }
}

}  // namespace zygote_oh
}  // namespace android
