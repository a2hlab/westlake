#!/bin/bash
# ============================================================================
# build_debuggerd.sh — AOSP crash_dump64 for the Bionic world (out-of-process
#                      native stacks)
# ============================================================================
# Background:
#   The Bionic linker's signal handler forks CRASH_DUMP_PATH; the child ptraces
#   the crashing process and unwinds it OUT OF PROCESS with libunwindstack.  The
#   AOSP 14 / DAYU200 (arm32) build chose this because the in-process
#   _Unwind_Backtrace yielded a single frame there; on arm64 (AOSP 17, DAYU600)
#   the out-of-process dump is kept as the design: it unwinds every thread and
#   feeds the OH faultloggerd bridge (oh_faultlog_sink.cpp).
#
#   [G1] PT_INTERP must be rewritten.  Soong hard-codes /system/bin/linker64
#   for device executables, and the OH rootfs has no such file.  A binary with a
#   missing interpreter fails execve with ENOENT although the file is present.
#   zygote-x and dex2oat solve this with the same post-link patchelf.
#
#   [G2] Variant: AOSP 17 builds crash_dump64 both as a platform variant
#   (android_arm64_armv8-a/) and as an APEX variant (..._apex10000/), confirmed
#   in the AOSP 17 build graph 2026-11-02.  The platform variant is pinned: it links
#   the platform libraries this project deploys, like dex2oat does.  (AOSP 14
#   only had the APEX variant, which is why the 32-bit build pinned that one.)
#
#   [G3] On this arm64-only product crash_dump has a single variant, named
#   crash_dump64 by its Android.bp lib64 suffix.  debuggerd and tombstoned are
#   not built: the faultloggerd bridge replaces tombstoned, see G4.
#
#   [G4] crash_dump64 ALONE is enough to get a full stack; tombstoned only adds
#   the persistent /data/tombstones file.  Without tombstoned the text still goes
#   out line by line through __android_log_buf_write(LOG_ID_CRASH, ...), and our
#   liblog IS the hilog transport, so those lines land in hilog; the faultloggerd
#   bridge additionally writes the all-thread file.
## Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
# Output(collected): out/aosp_lib/debuggerd/crash_dump64
# Deploy: deploy/deploy_update.sh P4.3 -- never by hand.
#
# Usage:
#   bash build_debuggerd.sh              # real build
#   bash build_debuggerd.sh --dry-run
# ============================================================================

set -e
set -o pipefail

DRY_RUN=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY_RUN=1;;
        --help|-h) sed -n '1,60p' "$0"; exit 0;;
        *) echo "ERROR: unknown arg: $arg"; exit 1;;
    esac
done

AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-16}"
ADAPTER_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WANT_INTERP="/system/android/bin/linker64"
DST="$ADAPTER_ROOT/out/aosp_lib/debuggerd"

# ---- Soong env: byte-identical to build_aosp_lib.sh:313-317 / dex2oat ----
# The reason is NOT that crash_dump needs the RB/GC settings (it does not depend
# on ART at all): it is to keep soong from re-analysing the tree back and forth.
# A changed env makes soong.environment.used mismatch, which triggers a full
# re-analysis and slows down / disturbs every other group's incremental build.
# Single definition shared by every Soong caller (R-068).
source "$ADAPTER_ROOT/build/inner/aosp_soong_env.sh"
aosp_soong_env

BP_DIR="system/core/debuggerd"
T_CRASH="out/soong/.intermediates/$BP_DIR/crash_dump/android_arm64_armv8-a/crash_dump64"

echo "============================================================================"
echo "build_debuggerd.sh"
echo "  AOSP_ROOT    = $AOSP_ROOT"
echo "  LUNCH_TARGET = $LUNCH_TARGET"
echo "  target       = crash_dump64 (arm64, platform variant)   [G2]"
echo "  WANT_INTERP  = $WANT_INTERP   [G1]"
echo "  JOBS         = $JOBS   DRY_RUN = $DRY_RUN"
echo "  NOTE         : tombstoned / debuggerd are not built [G3]"
echo "                 and are not needed for stacks [G4]"
echo "============================================================================"

[ -d "$AOSP_ROOT" ] || { echo "ERROR: AOSP_ROOT $AOSP_ROOT missing"; exit 1; }
[ -f "$AOSP_ROOT/build/envsetup.sh" ] || { echo "ERROR: $AOSP_ROOT/build/envsetup.sh missing"; exit 1; }

# ---- [P0] AOSP source patches (self-contained) --------------
# Same principle as build_aosp_lib.sh: the build carries its own restore, so a
# repo sync does not require running restore_after_sync.sh first.  It is also
# the only thing that puts oh_faultlog_sink.cpp into the tree and patches
# tombstoned_client.cpp / Android.bp -- without it this script would happily
# rebuild the STALE tree and report success, which is exactly the failure mode
# recorded for AndroidRuntime.cpp.patch and libandroidfw.  Two-layer idempotent,
# so an already-patched tree is a fast no-op.
export BUILD_INNER_INVOKED=1
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
source "$SCRIPT_DIR/config.sh"
source "$SCRIPT_DIR/inner/apply_aosp_native_patches.sh"
echo ""
# patchelf first (T177): P3 overwrites out/aosp_lib/debuggerd/crash_dump64, so a missing patchelf found only at P4
# left the stock /system/bin/linker64 interpreter there.  A dry run builds nothing, so it reports a missing
# patchelf and goes on (it used to need no tools at all).
source "$ADAPTER_ROOT/build/inner/lib/find_patchelf.sh"
if ! find_patchelf; then
    [ "$DRY_RUN" = "1" ] || exit 1
    echo "  (dry run: continuing without patchelf; a real run stops here)"
fi

echo "[P0] Applying AOSP single-file patch batch (incl. the faultlog bridge)"
apply_aosp_singlefile_patches || { echo "  FAIL: phase 0 -- refusing to build on a half-patched tree"; exit 1; }

echo ""
echo "[P1] source envsetup.sh + lunch $LUNCH_TARGET"
cd "$AOSP_ROOT"
# shellcheck disable=SC1091
source build/envsetup.sh > /tmp/envsetup_dbgd.log 2>&1
lunch "$LUNCH_TARGET" > /tmp/lunch_dbgd.log 2>&1 || { echo "ERROR: lunch $LUNCH_TARGET failed"; cat /tmp/lunch_dbgd.log; exit 1; }
type m > /dev/null 2>&1 || { echo "ERROR: 'm' not available after envsetup"; exit 1; }

if [ "$DRY_RUN" = "1" ]; then
    echo "[P2] DRY-RUN: would run: m $T_CRASH -j$JOBS"
    echo "  then: patchelf --set-interpreter $WANT_INTERP, verify ELF64/aarch64/interp, collect -> $DST"
    echo "DRY-RUN done."
    exit 0
fi

echo ""
echo "[P2] Building (path target pins the arm64 platform variant, [G2])"
START_TS=$(date +%s)
m "$T_CRASH" -j"$JOBS"
echo "Build took $(( $(date +%s) - START_TS ))s"

echo ""
echo "[P3] Collect -> $DST"
mkdir -p "$DST"
SRC="$AOSP_ROOT/$T_CRASH"
[ -f "$SRC" ] || { echo "  FAIL: crash_dump64 not produced at $SRC"; exit 1; }
cp -f "$SRC" "$DST/crash_dump64"
echo "  collected crash_dump64 ($(stat -c%s "$DST/crash_dump64") bytes)"

echo ""
echo "[P4] patchelf PT_INTERP -> $WANT_INTERP   [G1]  ($PATCHELF)"
"$PATCHELF" --set-interpreter "$WANT_INTERP" "$DST/crash_dump64" || { echo "  FAIL: patchelf --set-interpreter failed"; exit 1; }
echo "  PT_INTERP rewritten ($PATCHELF)"

echo ""
echo "[P5] Verify (ELF64 + aarch64 + interp + DT_NEEDED)"
# llvm-readelf from the clang Soong used (RELEASE_BUILD_CLANG_VERSION), the same
# rule as shim_env.sh -- not "the newest clang-* directory" (R-067).
_CLANG_VER=$(sed -n 's/.*"RELEASE_BUILD_CLANG_VERSION": *"\(clang-[^"]*\)".*/\1/p' "$AOSP_ROOT/out/soong/soong.oh_adapter.variables" 2>/dev/null | head -1)
READELF="$AOSP_ROOT/prebuilts/clang/host/linux-x86/$_CLANG_VER/bin/llvm-readelf"
if [ -z "$_CLANG_VER" ] || [ ! -x "$READELF" ]; then
    echo "FATAL: cannot resolve Soong's llvm-readelf (RELEASE_BUILD_CLANG_VERSION in out/soong/soong.oh_adapter.variables)" >&2
    exit 1
fi
FTYPE=$(file "$DST/crash_dump64" 2>/dev/null | grep -o 'ELF 64-bit.*aarch64' | head -1)
INTERP=$("$READELF" -l "$DST/crash_dump64" 2>/dev/null | grep -o "/[^]]*linker[^]]*" | head -1)
echo "  crash_dump64 : ${FTYPE:-<NOT aarch64 ELF>}"
echo "  PT_INTERP    : ${INTERP:-<none found>}"
echo "  DT_NEEDED    :"
"$READELF" -d "$DST/crash_dump64" 2>/dev/null | grep 'NEEDED' | sed 's/^/    /'
[ -n "$FTYPE" ]                || { echo "  FAIL: not an aarch64 ELF ([G2])"; exit 1; }
[ "$INTERP" = "$WANT_INTERP" ] || { echo "  FAIL: PT_INTERP != $WANT_INTERP ([G1] patchelf didn't take)"; exit 1; }

echo ""
echo "✅ PASS: crash_dump64 ready (arm64, interp=$WANT_INTERP)"
echo "Next:"
echo "  bash build/pull_ecs_artifacts.sh --aosp_lib --debuggerd"
echo "  bash deploy/deploy_update.sh --only-files=crash_dump64   # deploy script: 64-bit update pending"
echo "  then: kill -ABRT a controllable process and read the DEBUG lines from hilog [G4]"
