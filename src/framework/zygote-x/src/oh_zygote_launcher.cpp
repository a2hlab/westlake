/*
 * Copyright (c) 2026 adapter project
 *
 * zygote launcher (B′): OH init starts this as /system/bin/zygote in the zygote_launcher domain; it
 * builds AOSP init's environment for the zygote and execs the real zygote binary,
 * /system/bin/app_process64, which transitions into appspawn.  That transition is a security
 * transition, so the kernel keeps AT_SECURE=1 as on AOSP's init -> zygote exec, and the environment
 * (BOOTCLASSPATH, ANDROID_SOCKET_* last, ...) lands on zygote-x's initial exec stack instead of only
 * on its heap.  Design: anti-virt-scan/phase2/k3k5 zygote-env-phase2-design.md, option B′.
 *
 * Built static: it runs before anything of the Android world and must not depend on linker64.
 * No logging, no other fds.  Any failure exits non-zero, so init reports or respawns the service;
 * nothing falls back to starting the zygote some other way.
 */
#include <unistd.h>

#include "oh_zygote_launcher_env.h"

extern char** environ;

/* The host test (tool/tests/host_zygote_launcher_test.py) points this at a probe; the build never sets it. */
#ifndef OH_ZYGOTE_BINARY
#define OH_ZYGOTE_BINARY "/system/bin/app_process64"
#endif

namespace {

constexpr char kZygoteBinary[] = OH_ZYGOTE_BINARY;
constexpr int kMaxArgs = 64;

/* Exit codes (OH init logs a service's exit status). */
constexpr int kExitEnv = 2;     // + BuildResult: 3 no socket, 4 bad socket, 5 overflow
constexpr int kExitArgs = 6;    // too many arguments
constexpr int kExitExec = 127;  // execve returned

oh_zygote_launcher::Env gEnv;

}  // namespace

int main(int argc, char** argv) {
    oh_zygote_launcher::BuildResult r = oh_zygote_launcher::BuildEnv(environ, &gEnv);
    if (r != oh_zygote_launcher::kBuildOk) {
        return kExitEnv + r;
    }
    if (argc < 1 || argc >= kMaxArgs) {
        return kExitArgs;
    }
    /* argv[0] is the real binary's path, as AOSP init passes it (init.zygote64.rc's exec line). */
    char* args[kMaxArgs + 1];
    args[0] = const_cast<char*>(kZygoteBinary);
    for (int i = 1; i < argc; ++i) {
        args[i] = argv[i];
    }
    args[argc] = nullptr;
    execve(kZygoteBinary, args, const_cast<char* const*>(gEnv.envp));
    return kExitExec;
}
