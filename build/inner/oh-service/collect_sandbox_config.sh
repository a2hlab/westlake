#!/bin/bash
# ============================================================================
# collect_sandbox_config.sh — system-sandbox.json (init service sandbox mounts)
# ============================================================================
#
# WHY THIS SCRIPT EXISTS
# ----------------------
# src/ohos_patches/base/startup/init/services/sandbox/system-sandbox64.json.patch
# (arm64; the 32-bit system-sandbox.json.patch was retired 2026-11-05) adds
#
#     "src-path" : "/system/android", "sandbox-path" : "/system/android",
#     "sandbox-flags" : [ "bind", "rec", "private" ], "ignore": 1
#
# so that installd can see /system/android/bin/dex2oat from inside its sandbox.
# Without it, install-time dexopt dies at the very first check: 2026-09-10
# measurement on the device —
#     ls /proc/$(pidof installs)/root/system/  ->  app bin etc fonts lib
#                                                  profile resource usr
# (no "android"), so DexOptDeployedApk's access(dex2oat, X_OK) fails and it
# returns before it ever creates the oat dir.  The installed APK gets no
# oat/arm/base.{odex,vdex} and nothing looks broken.
#
# The file was never deployed: neither deploy script had a push site for it, and
# ~/oh/out/.../packages/phone/system/etc/sandbox/system-sandbox.json still
# carries the pristine 2026-04-04 copy.  Same disease as file_contexts before
# compile_selinux_contexts.sh — the patch existed, the artifact never followed.
#
# WHY THERE IS NO COMPILE STEP
# ----------------------------
# base/startup/init/services/sandbox/BUILD.gn declares
#   ohos_prebuilt_etc("system-sandbox.json") { source = "system-sandbox.json"
#                                              module_install_dir = "etc/sandbox" }
# — a pure copy, with the 64-bit variant (system-sandbox64.json) selected only
# for arm64/x86_64/riscv64.  Proven on 2026-09-10: the pristine source
# (.bak-preandroid, md5 4c4d9d0e) is byte-identical to both the packages/phone
# install copy and the file on the device.  So the deployable artifact for this
# 32-bit product IS the patched source file; collecting it is the whole job.
#
# Output: out/oh-service/system-sandbox.json
#
# NOT deployed by this script.  init reads this file when it spawns EVERY system
# service, so a malformed one breaks far more than dexopt — it is verified as
# JSON here and pushed as a single file by deploy_update.sh --only-files=
# system-sandbox.json (or deploy_all_init.sh stage 8 on a fresh device).
#
# Usage: via build/build_ohos_service.sh --target=sandbox_config
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_ohos_service.sh --target=sandbox_config" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"

OH_OUT="$OH_ROOT/out/$OH_PRODUCT_NAME"
SANDBOX_SRC_DIR="$OH_ROOT/base/startup/init/services/sandbox"
PYTHON="$OH_ROOT/prebuilts/python/linux-x86/current/bin/python3"
OUT_SANDBOX="$ADAPTER_OUT/oh-service/system-sandbox.json"
# Pristine install copy for the delta report; a --build-target OH build has no
# packages/phone/... tree, so the device's own file (hdc file recv) can be
# passed instead: SANDBOX_BASELINE=<dir>/system-sandbox.json (2026-11-05).
DEVICE_BASELINE="${SANDBOX_BASELINE:-$OH_OUT/packages/phone/system/etc/sandbox/system-sandbox.json}"

log_info "collect_sandbox_config: OH_ROOT=$OH_ROOT product=$OH_PRODUCT_NAME"

[ -d "$SANDBOX_SRC_DIR" ] || { log_error "missing $SANDBOX_SRC_DIR (OH source not synced?)"; exit 1; }
[ -x "$PYTHON" ]          || { log_error "missing OH prebuilt python at $PYTHON"; exit 1; }
[ -f "$OH_OUT/args.gn" ]  || { log_error "missing $OH_OUT/args.gn — cannot derive target_cpu"; exit 1; }

# ---------------------------------------------------------------------------
# 1. Pick the source the way BUILD.gn does.  Guessing here would silently ship
#    the 64-bit sandbox to a 32-bit product.
# ---------------------------------------------------------------------------
TARGET_CPU="$(sed -n 's/^[[:space:]]*target_cpu[[:space:]]*=[[:space:]]*"\(.*\)"[[:space:]]*$/\1/p' "$OH_OUT/args.gn" | tail -1)"
[ -n "$TARGET_CPU" ] || TARGET_CPU="arm"
case "$TARGET_CPU" in
    arm64|x86_64|riscv64) SRC_NAME="system-sandbox64.json" ;;
    *)                    SRC_NAME="system-sandbox.json" ;;
esac
SRC="$SANDBOX_SRC_DIR/$SRC_NAME"
log_info "  target_cpu=$TARGET_CPU -> source=$SRC_NAME (BUILD.gn ohos_prebuilt_etc)"
[ -f "$SRC" ] || { log_error "missing source $SRC"; exit 1; }

# ---------------------------------------------------------------------------
# 2. The adapter bind must be in the source.  Its absence means
#    apply_ohos_patches did not run (or the patch drifted) — publishing the
#    pristine file would look like success and change nothing on the device.
# ---------------------------------------------------------------------------
if grep -q '"/system/android"' "$SRC"; then
    log_ok "adapter bind entry present in $SRC_NAME (/system/android)"
else
    log_error "$SRC_NAME has no /system/android bind — ohos_patches not applied to the OH source"
    log_error "  expected from src/ohos_patches/base/startup/init/services/sandbox/${SRC_NAME}.patch"
    log_error "  run build/inner/apply_ohos_patches.sh (build_ohos_service.sh Phase 0 does it) first"
    exit 1
fi

# ---------------------------------------------------------------------------
# 3. JSON validity.  init parses this file with cJSON while setting up the
#    mount namespace of every system service; a syntax error does not degrade
#    gracefully.  Offline check before the file can ever reach a device.
# ---------------------------------------------------------------------------
if "$PYTHON" -c "import json,sys; json.load(open(sys.argv[1]))" "$SRC"; then
    log_ok "JSON parses cleanly"
else
    log_error "$SRC is not valid JSON — refusing to publish"
    exit 1
fi

# ---------------------------------------------------------------------------
# 4. Publish + show the delta against the pristine install copy, so the review
#    is about the diff, not about trusting the script.
# ---------------------------------------------------------------------------
mkdir -p "$ADAPTER_OUT/oh-service"
if [ -f "$DEVICE_BASELINE" ]; then
    log_info "delta vs pristine install copy ($(md5sum "$DEVICE_BASELINE" | cut -c1-8)):"
    diff "$DEVICE_BASELINE" "$SRC" | sed 's/^/    /' || true
fi

cp "$SRC" "$OUT_SANDBOX"
NEW_MD5="$(md5sum "$OUT_SANDBOX" | cut -d' ' -f1)"
NEW_SIZE="$(stat -c %s "$OUT_SANDBOX")"
log_ok "system-sandbox.json -> $OUT_SANDBOX  size=$NEW_SIZE  md5=$NEW_MD5"

log_ok "collect_sandbox_config complete"
log_warn "NOT deployed. init reads this file for every system service sandbox:"
log_warn "push it alone (deploy_update.sh --only-files=system-sandbox.json), then"
log_warn "reboot and verify foundation/render_service/launcher/hdcd are all alive."
