#!/bin/bash
# exe_crt.sh — the arm64 crt objects an oh-kit EXECUTABLE links (crtbegin_dynamic.o / crtend_android.o), found in
# one place (T177).  The shared-library crts (crtbegin_so / crtend_so) come with the bionic group build and are
# checked by shim_env.sh; these two do NOT: Soong first writes them when it links an arm64 dynamic executable,
# which in the build order is build_dex2oat.sh --target=device (or build_debuggerd.sh), not build_aosp_lib.sh
# --group=bionic (its linker64 is static).  Measured in the T46 clean room: crtbegin_so.o appeared during the
# bionic group, crtbegin_dynamic.o during dex2oat --target=device.
# Used by inner/oh-kit/compile_oh_kit_selftest.sh and by build_oh_kit.sh, which checks BEFORE building the ~30
# kit libraries rather than letting the selftest, the last target, fail after them (T167 hit it there).
# Needs only AOSP_ROOT; sets SHIM_CRTBEGIN_DYN / SHIM_CRTEND_EXE to the first REGULAR file matching (empty when there
# is none: a directory at the .o path does not count).
_exe_crt_first() { local f; for f in "$@"; do [ -f "$f" ] && { echo "$f"; return 0; }; done; return 0; }
SHIM_CRTBEGIN_DYN=$(_exe_crt_first "${AOSP_ROOT:-$HOME/aosp}"/out/soong/.intermediates/bionic/libc/crtbegin_dynamic/android_arm64_armv8-a*/crtbegin_dynamic.o)
SHIM_CRTEND_EXE=$(_exe_crt_first "${AOSP_ROOT:-$HOME/aosp}"/out/soong/.intermediates/bionic/libc/crtend_android/android_arm64_armv8-a*/crtend_android.o)

# exe_crt_check: 0 when both exist; else prints what is missing and how to produce it, and returns 1.
exe_crt_check() {
    [ -n "$SHIM_CRTBEGIN_DYN" ] && [ -n "$SHIM_CRTEND_EXE" ] && return 0
    echo "arm64 crtbegin_dynamic.o / crtend_android.o not found under ${AOSP_ROOT:-$HOME/aosp}/out/soong/.intermediates/bionic/libc/" >&2
    echo "  Soong writes them when it first links an arm64 dynamic executable: run build/build_dex2oat.sh --target=device" >&2
    echo "  (or build/build_debuggerd.sh) before the oh-kit selftest, or build them alone: m crtbegin_dynamic crtend_android" >&2
    return 1
}
