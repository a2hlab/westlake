/*
 * Copyright (c) 2026 adapter project
 *
 * The envp the zygote launcher (B′) hands to the real zygote binary: AOSP init's environment for its
 * zygote, in AOSP's order, with this layout's values (oh_zygote_env.h).  A pure function of the
 * launcher's own environ, so the host test runs it as is.
 */
#ifndef OH_ZYGOTE_LAUNCHER_ENV_H
#define OH_ZYGOTE_LAUNCHER_ENV_H

#include <stddef.h>

namespace oh_zygote_launcher {

constexpr size_t kMaxEnv = 32;
constexpr size_t kEnvBufSize = 8192;

struct Env {
    char buf[kEnvBufSize];
    size_t used;
    const char* envp[kMaxEnv + 1];  // NULL-terminated
    size_t count;
};

enum BuildResult {
    kBuildOk = 0,
    kBuildNoSocket = 1,     // an OHOS_SOCKET_* init publishes is missing
    kBuildBadSocket = 2,    // its value is not a decimal fd number
    kBuildOverflow = 3,     // kMaxEnv / kEnvBufSize exceeded
};

/*
 * Builds, from scratch (AOSP's first-stage init starts from a cleared environment):
 *   PATH; the ten init.environ.rc exports; DOWNLOAD_CACHE as `inherited` has it (OH init's export;
 *   absent there = absent here); BOOTCLASSPATH, DEX2OATBOOTCLASSPATH, SYSTEMSERVERCLASSPATH,
 *   STANDALONE_SYSTEMSERVER_JARS; ANDROID_BOOT_IMAGE, ICU_DATA; then ANDROID_SOCKET_zygote and
 *   ANDROID_SOCKET_usap_pool_primary with the fds of OHOS_SOCKET_Zygote / OHOS_SOCKET_UsapPoolPrimary.
 * Nothing else of `inherited` is carried over.  For a name present more than once in `inherited`,
 * the first one counts (getenv's rule).
 */
BuildResult BuildEnv(const char* const* inherited, Env* out);

}  // namespace oh_zygote_launcher

#endif  // OH_ZYGOTE_LAUNCHER_ENV_H
