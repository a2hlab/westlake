/*
 * OH child specialization hooks for the AOSP zygote (direction 2 / zygote-x G3).
 *
 * Declared separately so com_android_internal_os_Zygote.cpp only needs an
 * include plus the specialization hooks. Seccomp and identity handling
 * live in separate native sources. See zygote_x_design_v3.html section 9.
 */
#ifndef OH_OS_ZYGOTE_H_
#define OH_OS_ZYGOTE_H_

#include <jni.h>
#include <sys/types.h>

#include <functional>
#include <string>

namespace android {
namespace zygote_oh {

enum class OhSeccompMode { Off, Log, Enforce };
inline constexpr OhSeccompMode kOhDefaultSeccompMode = OhSeccompMode::Off;

OhSeccompMode OhReadSeccompMode();
void OhSetAppSeccompFilterLog();

// Matches com_android_internal_os_Zygote.cpp's fail_fn_t: aborts the child.
using OhFailFn = std::function<void(const std::string&)>;

// Registers OhZygoteConnection's native methods.  Called from
// register_com_android_internal_os_Zygote so the OH connection class is wired
// up on exactly the same path as the upstream Zygote class.
int RegisterOhZygoteNatives(JNIEnv* env);

// Applies the OH access-token id delivered with the spawn request.  MUST run
// while the child is still uid 0: the ioctl needs root or CAP_SYS_RESOURCE,
// so after setresgid/setresuid it can only fail (zygote_x_design 5.3).
// A zero token id is OH's own "no token" case and is skipped, matching what
// the OH spawner does.
void OhSetSelfTokenId(const OhFailFn& fail_fn);

// Replaces selinux_android_setcontext: moves the child into its OH hap domain
// (apl=normal -> normal_hap ...) by consulting sehap_contexts, which is the
// only domain map that exists on this device.  Failure is fatal, exactly as
// the AOSP call it replaces -- a child left in the zygote domain would run app
// code with spawner privileges.
void OhSetHapDomainContext(uid_t uid, const char* nice_name, const OhFailFn& fail_fn);

}  // namespace zygote_oh
}  // namespace android

#endif  // OH_OS_ZYGOTE_H_
