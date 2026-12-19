#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_dex2oat.sh --target=device." >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_dex2oat_device.sh — 编 device(arm64) dex2oat + profman + dexoptanalyzer
# ============================================================================
#
# Background:
#   对齐原生:普通 app 安装期由 installd 在设备上跑 dex2oat 做 dexopt。为此设备
#   必须真有 dex2oat。本脚本编 arm64 dex2oat(64 位产物名 dex2oat64,部署为
#   /system/android/bin/dex2oat),
#   并把 PT_INTERP 改成 /system/android/bin/linker64(和 zygote 一致;
#   OH rootfs 没有 /system/bin/linker64,soong 默认写的就是它)。
#   2026-11-02 AOSP 17 / DAYU600:产品为纯 64 位(无第二架构),全部改为 arm64。
#   AOSP 17 removed art/dexlayout entirely (no libart-dexlayout module; dex2oat
#   has no dependency on it), so it is no longer built or collected (R-041
#   follow-up, 2026-11-04).
#
#   与 compile_dex2oat_host.sh 的关系:host 版产 dex2oat64(x86)给 boot image /
#   离线 AOT;本(device)版产 dex2oat64(arm64)给设备端安装期 dexopt。两者由
#   build_dex2oat.sh --target=host|device 分派,格式对称。
#
# [G1] 必须带 ART_USE_READ_BARRIER=false + CMS(同 host)。dex2oat 交叉编时的
#   RB 配置必须匹配 device libart.so(RB-off),否则它编出的 app odex 里 RB 指令
#   与 device libart ABI 错位 → app 随机 SIGSEGV / 堆损坏。
#   因此本脚本走 `m`(触发 RB-off soong 重分析),不能裸 ninja 复用现有图——现有
#   soong.variables 可能残留 ArtUseReadBarrier=true(实测 2026-08-19),裸 ninja
#   会把 RB-on 指令编进 dex2oat。编后校验 soong.environment.used 中为 false 作 gate。
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
# Output(collected): out/aosp_lib/art/{dex2oat64,profman,dexoptanalyzer}
# Deploy: deploy/deploy_update.sh(dex2oat -> /system/android/bin/dex2oat + chmod/chcon)
#         — never by hand.
#         NOTE 2026-11-02: the deploy script still expects dex2oat32 and
#         /system/android/lib; it is updated separately under the deploy rules.
#
# Usage:
#   bash compile_dex2oat_device.sh            # 实际编译
#   bash compile_dex2oat_device.sh --dry-run
# ============================================================================

set -e
set -o pipefail

DRY_RUN=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY_RUN=1;;
        --help|-h) sed -n '1,/^# =====$/p' "$0" | head -60; exit 0;;
        *) echo "ERROR: unknown arg: $arg"; exit 1;;
    esac
done

AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-16}"
ADAPTER_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

# ---- Required env (G1: RB-off + CMS, 不允许调用方覆盖) ----
# AOSP 17 tree is fully synced: no ALLOW_MISSING_DEPENDENCIES / Bazel switches
# (update_build_debug_report.html R-003).
# Single definition shared by every Soong caller (R-068).
source "$ADAPTER_ROOT/build/inner/aosp_soong_env.sh"
aosp_soong_env

# ---- Target intermediates(platform arm64 变体,非 apex;匹配 device platform libart) ----
# dex2oat's lib64 variant carries the "64" suffix (art/dex2oat/Android.bp).
DEX2OAT_T="out/soong/.intermediates/art/dex2oat/dex2oat/android_arm64_armv8-a/dex2oat64"

# dexopt P2 (2026-09-18): the two other ART tools the install-time / background
# dexopt engine fork+execs (apk_dexopt_profile_aot_design_v3 / 7.2).  Their
# Android.bp says compile_multilib "first", which is arm64 on this 64-bit-only
# product -- the AOSP 14 "both" patches were retired (R-004).
# libprofile.so (profman's shared dep) is collected by build_aosp_lib.sh --group=art.
PROFMAN_T="out/soong/.intermediates/art/profman/profman/android_arm64_armv8-a/profman"
DEXOPTANALYZER_T="out/soong/.intermediates/art/dexoptanalyzer/dexoptanalyzer/android_arm64_armv8-a/dexoptanalyzer"
WANT_INTERP="/system/android/bin/linker64"

echo "============================================================================"
echo "compile_dex2oat_device.sh"
echo "  AOSP_ROOT            = $AOSP_ROOT"
echo "  LUNCH_TARGET         = $LUNCH_TARGET"
echo "  ART_USE_READ_BARRIER = $ART_USE_READ_BARRIER  (forced, G1)"
echo "  ART_DEFAULT_GC_TYPE  = $ART_DEFAULT_GC_TYPE   (forced, G1)"
echo "  targets              = dex2oat64 + profman + dexoptanalyzer (arm64)"
echo "  WANT_INTERP          = $WANT_INTERP"
echo "  JOBS                 = $JOBS"
echo "  DRY_RUN              = $DRY_RUN"
echo "============================================================================"

[ -d "$AOSP_ROOT" ] || { echo "ERROR: AOSP_ROOT $AOSP_ROOT missing"; exit 1; }
[ -f "$AOSP_ROOT/build/envsetup.sh" ] || { echo "ERROR: $AOSP_ROOT/build/envsetup.sh missing"; exit 1; }

echo ""
# patchelf first (T177): the collect step overwrites out/aosp_lib/art/{dex2oat64,profman,dexoptanalyzer}, so a
# missing patchelf found only at P4 left them with the stock interpreter.  A dry run builds nothing, so it reports a missing
# patchelf and goes on (it used to need no tools at all).
source "$ADAPTER_ROOT/build/inner/lib/find_patchelf.sh"
if ! find_patchelf; then
    [ "$DRY_RUN" = "1" ] || exit 1
    echo "  (dry run: continuing without patchelf; a real run stops here)"
fi

echo "[P1] source envsetup.sh + lunch $LUNCH_TARGET"
# The envsetup / lunch logs go to a private directory (build/inner/private_tmp.sh), not to fixed /tmp names (a `>`
# there clobbers another user's log and follows a pre-planted symlink): removed on success, kept and reported -- path
# and the logs' last lines, on the original stderr -- when the script fails, envsetup included (it is sourced under
# set -e as before).  The sourced code may set its own EXIT trap: private_tmp_keep_trap chains it.
source "$ADAPTER_ROOT/build/inner/private_tmp.sh"
private_tmp_make dex2oat_device_logs LOGD
cd "$AOSP_ROOT"
# shellcheck disable=SC1091
source build/envsetup.sh > "$LOGD/envsetup.log" 2>&1
private_tmp_keep_trap
lunch "$LUNCH_TARGET" > "$LOGD/lunch.log" 2>&1 || { echo "ERROR: lunch $LUNCH_TARGET failed"; cat "$LOGD/lunch.log"; exit 1; }
private_tmp_keep_trap
type m > /dev/null 2>&1 || { echo "ERROR: 'm' not available after envsetup"; exit 1; }

if [ "$DRY_RUN" = "1" ]; then
    echo "[P2] DRY-RUN: would run: m $DEX2OAT_T $PROFMAN_T $DEXOPTANALYZER_T -j$JOBS"
    echo "  then: verify soong RB-off, patchelf PT_INTERP, collect to out/aosp_lib/art/"
    echo "DRY-RUN done."
    exit 0
fi

echo ""
echo "[P2] Building (m triggers RB-off soong re-analysis) — this may take a while"
START_TS=$(date +%s)
m "$DEX2OAT_T" "$PROFMAN_T" "$DEXOPTANALYZER_T" -j"$JOBS"
echo "Build took $(( $(date +%s) - START_TS ))s"

echo ""
echo "[P3] RB-off gate (G1): soong analyzed with RB-off env"
# 不能查 soong.variables 的 ArtUseReadBarrier — 那是 board 默认(art.go:59 恒 true)。
# 真正的 RB 开关是 art.go:59 `!IsEnvFalse("ART_USE_READ_BARRIER")`;其生效证据是
# soong 把用到的 env 记进 soong.environment.used.<product>.build,Value=false 即 RB-off 分析。
# AOSP 17 (R-041 follow-up, 2026-11-04): the file name carries the product
# (soong.environment.used.oh_adapter.build); the AOSP 14 name
# soong.environment.used.build no longer exists, and under set -e/pipefail a
# grep on a missing file exited the script silently at this step.
ENV_USED="$AOSP_ROOT/out/soong/soong.environment.used.${TARGET_PRODUCT:-oh_adapter}.build"
if [ ! -f "$ENV_USED" ]; then
    echo "  [FAIL] Soong env record not found: $ENV_USED — cannot prove an RB-off analysis"
    exit 2
fi
RB_ENV=$(grep -A1 '"ART_USE_READ_BARRIER"' "$ENV_USED" | grep -o '"Value": *"[^"]*"' | head -1 || true)
echo "  $(basename "$ENV_USED"): ART_USE_READ_BARRIER -> ${RB_ENV:-<not recorded>}"
case "$RB_ENV" in
    *false*) echo "  [OK] soong analyzed with ART_USE_READ_BARRIER=false — odex RB-off (matches device libart)";;
    *)       echo "  [FAIL] soong's ART_USE_READ_BARRIER != false — RB 指令会漏进 odex,与 device libart ABI 错位"; exit 2;;
esac

DEX2OAT_BIN="$AOSP_ROOT/$DEX2OAT_T"
[ -f "$DEX2OAT_BIN" ]   || { echo "ERROR: dex2oat64 not produced at $DEX2OAT_BIN"; exit 1; }
PROFMAN_BIN="$AOSP_ROOT/$PROFMAN_T"
DEXOPTANALYZER_BIN="$AOSP_ROOT/$DEXOPTANALYZER_T"
[ -f "$PROFMAN_BIN" ]        || { echo "ERROR: profman (arm64) not produced at $PROFMAN_BIN"; exit 1; }
[ -f "$DEXOPTANALYZER_BIN" ] || { echo "ERROR: dexoptanalyzer (arm64) not produced at $DEXOPTANALYZER_BIN"; exit 1; }

# ---- Collect to out/aosp_lib/art/ (产物保全:AOSP out 树不活过 repo sync) ----
DST="$ADAPTER_ROOT/out/aosp_lib/art"
mkdir -p "$DST"
cp -f "$DEX2OAT_BIN"   "$DST/dex2oat64"

cp -f "$PROFMAN_BIN"        "$DST/profman"
cp -f "$DEXOPTANALYZER_BIN" "$DST/dexoptanalyzer"
echo "  collected -> $DST/{dex2oat64,profman,dexoptanalyzer}"

# ---- [P4] patchelf PT_INTERP (同 compile_zygote_x.sh G5:soong 写死 /system/bin/linker64,post-link 改写) ----
echo ""
echo "[P4] patchelf PT_INTERP -> $WANT_INTERP  ($PATCHELF)"
for b in dex2oat64 profman dexoptanalyzer; do
    "$PATCHELF" --set-interpreter "$WANT_INTERP" "$DST/$b" || { echo "  FAIL: patchelf --set-interpreter failed on $b"; exit 1; }
done
echo "  PT_INTERP rewritten on dex2oat64 profman dexoptanalyzer ($PATCHELF)"

# ---- [P5] Acceptance ----
echo ""
echo "[P5] Verify"
# llvm-readelf from the clang Soong used (RELEASE_BUILD_CLANG_VERSION), the same
# rule as shim_env.sh -- not "the newest clang-* directory" (R-067).
_CLANG_VER=$(sed -n 's/.*"RELEASE_BUILD_CLANG_VERSION": *"\(clang-[^"]*\)".*/\1/p' "$AOSP_ROOT/out/soong/soong.oh_adapter.variables" 2>/dev/null | head -1)
READELF="$AOSP_ROOT/prebuilts/clang/host/linux-x86/$_CLANG_VER/bin/llvm-readelf"
if [ -z "$_CLANG_VER" ] || [ ! -x "$READELF" ]; then
    echo "FATAL: cannot resolve Soong's llvm-readelf (RELEASE_BUILD_CLANG_VERSION in out/soong/soong.oh_adapter.variables)" >&2
    exit 1
fi
FTYPE=$(file "$DST/dex2oat64" 2>/dev/null | grep -o 'ELF 64-bit.*aarch64' | head -1)
INTERP=$("$READELF" -l "$DST/dex2oat64" 2>/dev/null | grep -o "/[^]]*linker[^]]*" | head -1)
echo "  dex2oat64 : ${FTYPE:-<not aarch64 ELF!>}"
echo "  PT_INTERP : ${INTERP:-<none found>}"

[ -n "$FTYPE" ]                || { echo "  FAIL: dex2oat64 is not an aarch64 ELF"; exit 1; }
[ "$INTERP" = "$WANT_INTERP" ] || { echo "  FAIL: PT_INTERP != $WANT_INTERP (patchelf didn't take)"; exit 1; }
for b in profman dexoptanalyzer; do
    FT=$(file "$DST/$b" 2>/dev/null | grep -o 'ELF 64-bit.*aarch64' | head -1)
    IN=$("$READELF" -l "$DST/$b" 2>/dev/null | grep -o "/[^]]*linker[^]]*" | head -1)
    echo "  $b : ${FT:-<not aarch64 ELF!>}  PT_INTERP=${IN:-<none>}  $(stat -c%s "$DST/$b") bytes"
    [ -n "$FT" ]                || { echo "  FAIL: $b is not an aarch64 ELF"; exit 1; }
    [ "$IN" = "$WANT_INTERP" ]  || { echo "  FAIL: $b PT_INTERP != $WANT_INTERP"; exit 1; }
    # DT_NEEDED must resolve inside the Android world already on the device
    # (/system/android/lib64): libprofile / libartbase / libdexfile / libart / libbase.
    "$READELF" -d "$DST/$b" 2>/dev/null | grep -o 'Shared library: \[[^]]*\]' | sed 's/^/      /'
done

echo ""
echo "✅ PASS: device dex2oat64 + profman + dexoptanalyzer ready (RB-off, interp=$WANT_INTERP)"
echo "Next: bash deploy/deploy_update.sh   (deploys dex2oat to device)"
