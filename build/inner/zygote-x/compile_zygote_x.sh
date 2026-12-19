#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_zygote_x.sh / restore_after_sync.sh" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_zygote_x.sh — build zygote-x (AOSP app_process, arm64) via Soong
# ============================================================================
#
# Produces out/zygote-x/zygote -- the 64-bit app_process (AOSP 17, DAYU600),
# deployed as /system/bin/app_process64 (AOSP's own name; service "zygote",
# socket "Zygote"); its own LP64 default nice name would be zygote64, so
# zygote.cfg passes --nice-name=zygote -- and out/zygote-x/zygote_launcher (B′),
# deployed as /system/bin/zygote: the static launcher init starts, which execs
# app_process64 with AOSP init's environment on its initial stack.  "zygote-x"
# is the project-side name only.
#
# WHY SOONG AND NOT A STANDALONE CLANG SCRIPT (unlike compile_appspawnx.sh):
# zygote-x is AOSP's app_process, whose dependency closure (libandroid_runtime,
# libbinder, libnativeloader, libsigchain, libhidlbase, libwilhelm, ...) is
# resolvable only by the AOSP build system.  Build Division Principle: runs on
# the device AND depends on the AOSP source tree -> AOSP Soong.
#
# ---------------------------------------------------------------------------
# BUILD PREREQUISITES (AOSP 17 tree, updated 2026-11-02).
#
# [G1] Product: oh_adapter-cp2a-userdebug -- the SAME lunch target as every other
#   AOSP-side artifact (build_aosp_lib.sh, build_aosp_fwk.sh, ...).  It was
#   oh_adapter-cp2a-eng until 2026-11-09 (R-AOSP-002): the zygote binary was then
#   built under a different product configuration than the libraries it loads,
#   and every zygote build switched the variant, forcing a full Kati/Soong
#   re-analysis of the shared tree.  build/aosp-product is core_64_bit_only
#   with PRODUCT_DEVICE := oh_adapter (TARGET_ARCH arm64, armv8-a, generic, no
#   2nd arch), so only the arm64 variant exists: android_arm64_armv8-a, and
#   app_process's lib64 variant carries the "64" suffix -> app_process64.
#   (The AOSP 14 notes about aosp_arm / sdk_phone_armv7 and the arm32 variants
#   of generic_arm64 no longer apply.)
#
# [G2] No partial-sync switches.  The AOSP 17 tree is fully synced and its first
#   passed Soong analysis without ALLOW_MISSING_DEPENDENCIES or
#   BUILD_BROKEN_DISABLE_BAZEL (update_build_debug_report.html R-003), so this
#   script no longer exports them.
#
# [G3] Projects that must exist (libc link deps): external/scudo,
#   external/gwp_asan, external/arm-optimized-routines.  Part of the full sync;
#   the preflight below stays as a cheap guard.
#
# [G4] PT_INTERP is rewritten AFTER linking, by patchelf (see G5 below).
#   The Android.bp ldflags route was tried first and does not work: Soong appends
#   its own -Wl,-dynamic-linker,/system/bin/linker after user ldflags
#   (build/soong/cc/binary.go:351) and the last flag wins; the field behind it is
#   `blueprint:"mutated"` (binary.go:50), so no .bp property can override it
#   either.  Measured 2026-08-04 — the ldflags were present in the link command
#   and the produced ELF still carried /system/bin/linker.  The ldflags entry is
#   kept in the .bp patch as documentation of intent, but patchelf is what makes
#   it true.  The readelf check at the end of this script is the acceptance
#   signal and will fail loudly if the rewrite is ever skipped.
# ---------------------------------------------------------------------------
#
# Usage (via build_zygote_x.sh):
#   bash build_zygote_x.sh [--clean] [-j N] [--dry-run]
# ============================================================================
set -o pipefail

AOSP="${AOSP_ROOT:-$HOME/aosp}"
ADAPTER="${ADAPTER_ROOT:-$HOME/adapter}"
# ZX_OUT, not OUT_DIR: OUT_DIR is Soong's own variable.  On a host whose build
# environment exports OUT_DIR (when caller exports OUT_DIR=out), assigning
# it here re-pointed `m` at this directory, and Soong failed bootstrapping a
# fresh tree ("failed to load @config//main.star", 2026-11-17, fix/stubs-ext).
ZX_OUT="$ADAPTER/out/zygote-x"
PRODUCT="${ZYGOTE_X_PRODUCT:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 4)}"
CLEAN="${CLEAN:-0}"
WANT_INTERP="/system/android/bin/linker64"

mkdir -p "$ZX_OUT"

# patchelf first (T177): the collect step below overwrites $ZX_OUT/zygote, so a missing patchelf found only at the
# PT_INTERP rewrite left the stock interpreter there.  inner/lib/find_patchelf.sh looks in the per-user pip
# install (0.17.2.4), PATH, the cluster's shared tool dir and the system.
source "$(dirname "${BASH_SOURCE[0]}")/../lib/find_patchelf.sh"
if ! find_patchelf; then
    echo "        Without it PT_INTERP stays $(basename "$WANT_INTERP")'s default and the"
    echo "        binary cannot start on an OH rootfs (no /system/bin/linker there)."
    exit 1
fi

echo "=========================================="
echo "  zygote-x (app_process arm64) via Soong"
echo "  product=$PRODUCT  jobs=$JOBS  clean=$CLEAN"
echo "=========================================="

# --- Preflight: the three projects from G3 ------------------------------------
MISSING=""
for p in external/scudo external/gwp_asan external/arm-optimized-routines; do
    [ -d "$AOSP/$p" ] || MISSING="$MISSING $p"
done
if [ -n "$MISSING" ]; then
    echo "ERROR: missing AOSP projects:$MISSING"
    echo "       run: bash $ADAPTER/build/inner/fetch_missing_aosp_projects.sh"
    echo "       (or relay them from the dev machine — see that script's header)"
    exit 1
fi

# --- Build -------------------------------------------------------------------
# The 64-bit variant of app_process: DAYU600 userspace is 64-bit only, and the
# Android.bp gives the lib64 variant the "64" suffix, hence app_process64.
ZX_TARGET="out/soong/.intermediates/frameworks/base/cmds/app_process/app_process/android_arm64_armv8-a/app_process64"
# B′: the zygote launcher, a second module of the same Android.bp patch (static, no PT_INTERP to rewrite).
ZL_TARGET="out/soong/.intermediates/frameworks/base/cmds/app_process/oh_zygote_launcher/android_arm64_armv8-a/oh_zygote_launcher"
BUILD_LOG="$ZX_OUT/zygote_build.log"
(
    cd "$AOSP" || exit 1
    set +e
    source build/envsetup.sh >/dev/null 2>&1
    lunch "$PRODUCT" >/dev/null 2>&1 || { echo "### lunch FAILED: $PRODUCT"; exit 1; }
    # G2 + R-068: the shared Soong env (also keeps the partial-sync switches unset).
    source "$ADAPTER/build/inner/aosp_soong_env.sh" || { echo "### aosp_soong_env.sh missing"; exit 1; }
    aosp_soong_env
    [ "$CLEAN" = "1" ] && rm -rf "$AOSP/out/soong/.intermediates/frameworks/base/cmds/app_process"
    # [G6] Build the INTERMEDIATE, not the module name.
    #
    # `m app_process` asks Soong to *install* app_process into the product image,
    # which drags its whole runtime dependency graph through the platform-install
    # policy.  That fails here on the ART libraries:
    #   libartbase / libartpalette: "Module is requested to be installed but is
    #   not available for platform because it does not have
    #   //apex_available:platform or it depends on other modules that are not"
    # -- they are apex-scoped by design, and src/aosp_patches/art/apex_available_platform.patch
    # only opens up the ones the musl-era build needed.  (2026-11-13 audit: that patch
    # no longer exists under src/aosp_patches/art/.)
    #
    # We never flash that product image: the deliverable is one ELF, which the
    # deploy script pushes to an OH rootfs.  Building the intermediate output
    # path directly produces exactly that and skips the install rules entirely.
    # pipefail is mandatory here: `m ... | tail` otherwise reports tail's status
    # (always 0) and a failed build looks like a successful one.  Measured
    # 2026-08-05: a liblog link error produced "ninja: build stopped" yet this
    # script exited 0, the collect step below then picked up the PREVIOUS run's
    # app_process and shipped it as if it were new — a stale binary reported as
    # a fresh build.  Never remove the pipefail or the status propagation.
    set -o pipefail
    m -j"$JOBS" "$ZX_TARGET" "$ZL_TARGET" 2>&1 | tail -60
) 2>&1 | tee "$BUILD_LOG"
BUILD_RC=${PIPESTATUS[0]}

if [ "$BUILD_RC" != "0" ]; then
    echo "  FAIL: Soong build failed (rc=$BUILD_RC) — see $BUILD_LOG"
    echo "  NOTE: $ZX_OUT/zygote (if present) is from an EARLIER build and was NOT refreshed."
    exit 1
fi

# --- Collect: the 64-bit variant ---------------------------------------------
# This product has no 2nd arch, so app_process64 is the only variant; it ships
# renamed to the device name "zygote".
#
# Reached only after a successful build (guard above): this find would otherwise
# happily return an intermediate left over from a previous run.
BIN=$(find "$AOSP/out/soong/.intermediates/frameworks/base/cmds/app_process" \
        -path "*android_arm64_*" -name "app_process64" -type f -perm -u+x 2>/dev/null | \
        grep -v "unstripped" | head -1)
[ -z "$BIN" ] && BIN=$(find "$AOSP/out/target/product"/*/system/bin -name "app_process64" \
        2>/dev/null | head -1)

if [ -z "$BIN" ] || [ ! -f "$BIN" ]; then
    echo "  FAIL: no arm64 app_process produced — see $BUILD_LOG"
    exit 1
fi

cp -f "$BIN" "$ZX_OUT/zygote"
chmod 755 "$ZX_OUT/zygote"

# --- [G5] PT_INTERP rewrite, post-link --------------------------------------
# The ldflags route in Android.bp does NOT work, measured 2026-08-04: the linker
# line ends with Soong's own "-Wl,-dynamic-linker,/system/bin/linker64", appended
# AFTER any user ldflags (build/soong/cc/binary.go:351), and last one wins. The
# field it comes from is `DynamicLinker string \`blueprint:"mutated"\``
# (binary.go:50) — mutated internally, so no .bp property can set it either.
# Hence a post-link rewrite, which the design listed as the fallback.
#
# patchelf ($PATCHELF) was looked up at the top, before anything was built (inner/lib/find_patchelf.sh).
"$PATCHELF" --set-interpreter "$WANT_INTERP" "$ZX_OUT/zygote" || {
    echo "  FAIL: patchelf --set-interpreter failed"; exit 1; }
echo "  PT_INTERP rewritten to $WANT_INTERP ($PATCHELF)"
echo "  produced: $ZX_OUT/zygote  (from $BIN)"

# --- Acceptance: PT_INTERP (G4) ---------------------------------------------
# Not decoration: with the stock interpreter path the binary cannot start on an
# OH rootfs at all (no /system/bin/linker64), and the failure looks like init
# silently failing to bring the service up.
# llvm-readelf from the clang Soong used (RELEASE_BUILD_CLANG_VERSION), the same
# rule as shim_env.sh -- not "the newest clang-* directory" (R-067).
_CLANG_VER=$(sed -n 's/.*"RELEASE_BUILD_CLANG_VERSION": *"\(clang-[^"]*\)".*/\1/p' "$AOSP/out/soong/soong.oh_adapter.variables" 2>/dev/null | head -1)
READELF="$AOSP/prebuilts/clang/host/linux-x86/$_CLANG_VER/bin/llvm-readelf"
if [ -z "$_CLANG_VER" ] || [ ! -x "$READELF" ]; then
    echo "FATAL: cannot resolve Soong's llvm-readelf (RELEASE_BUILD_CLANG_VERSION in out/soong/soong.oh_adapter.variables)" >&2
    exit 1
fi
INTERP=$("$READELF" -l "$ZX_OUT/zygote" 2>/dev/null | grep -o "/[^]]*linker[^]]*" | head -1)
echo "  PT_INTERP: ${INTERP:-<none found>}"
case "$INTERP" in
    "$WANT_INTERP") echo "  OK: interpreter matches the Bionic world root" ;;
    *)  echo "  FAIL: expected $WANT_INTERP — is src/aosp_patches/.../Android.bp.patch applied?"
        echo "        (apply_zygote_x_patches.sh is the component that applies it)"
        exit 1 ;;
esac

ls -lh "$ZX_OUT/zygote"
# --- B′: the zygote launcher ----------------------------------------------------
# Collected only after the successful build above (same rule as the zygote: a find
# would otherwise return a previous run's file).  Acceptance: an AArch64 executable
# with no PT_INTERP at all -- it runs before anything of the Android world, so a
# dynamic launcher (linker64, ld.config.txt) is refused here, not on the board.
LBIN="$AOSP/$ZL_TARGET"
if [ ! -f "$LBIN" ]; then
    echo "  FAIL: no oh_zygote_launcher produced at $ZL_TARGET -- see $BUILD_LOG"
    exit 1
fi
# The collected file must be this build's: a failed cp / chmod would otherwise
# leave an earlier launcher in place for the checks below to pass.
cp -f "$LBIN" "$ZX_OUT/zygote_launcher" || { echo "  FAIL: cannot copy $LBIN to $ZX_OUT/zygote_launcher"; exit 1; }
chmod 755 "$ZX_OUT/zygote_launcher" || { echo "  FAIL: cannot chmod $ZX_OUT/zygote_launcher"; exit 1; }
cmp -s "$LBIN" "$ZX_OUT/zygote_launcher" || { echo "  FAIL: $ZX_OUT/zygote_launcher is not the launcher Soong just built"; exit 1; }
LHDR=$("$READELF" -h "$ZX_OUT/zygote_launcher" 2>/dev/null)
LPH=$("$READELF" -l "$ZX_OUT/zygote_launcher" 2>/dev/null)
echo "$LHDR" | grep -q "Machine:.*AArch64" || { echo "  FAIL: zygote_launcher is not an AArch64 ELF"; exit 1; }
echo "$LHDR" | grep -qE "Type:.*(EXEC|DYN)" || { echo "  FAIL: zygote_launcher is not an executable"; exit 1; }
[ -n "$LPH" ] || { echo "  FAIL: cannot read zygote_launcher's program headers"; exit 1; }
if echo "$LPH" | grep -q "INTERP"; then
    echo "  FAIL: zygote_launcher has a PT_INTERP -- it must be static (static_executable in the Android.bp patch)"
    exit 1
fi
echo "  OK: zygote_launcher is static AArch64 (no PT_INTERP)"
ls -lh "$ZX_OUT/zygote_launcher"
echo "=== compile_zygote_x done ==="
