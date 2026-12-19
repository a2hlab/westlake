#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper -- invoke via build_aosp_fwk.sh --group=otacerts or --target=otacerts (in the default targets)" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_fw_otacerts.sh -- group OTACERTS: the platform OTA certificate store
# ============================================================================
# Why (2026-11-19, R-AOSP-011): stock AOSP 17 installs /system/etc/security/
# otacerts.zip (module "otacerts", listed in build/make/target/product/
# base_system.mk; android.os.RecoverySystem's default keystore).  This product
# (build/aosp-product/oh_adapter.mk) inherits no base_system.mk, so the file
# was never built or deployed.  Apps test for it: the cyberkatze iroot library
# (InternalRootDetection, "checkforOverTheAirCertificates") reports root when
# /etc/security/otacerts.zip does not exist -- Manulife's REF10007.  In the app
# sandbox /etc is OH's /system/etc (out/oh-service/system-sandbox.json), so the
# file is deployed there, at the stock path.
#
# What: the Soong otacerts_zip module "otacerts" (build/make/target/product/
# security/Android.bp, build/soong/etc/otacerts_zip.go): soong_zip -j of the
# x509 certificate of PRODUCT_DEFAULT_DEV_CERTIFICATE (unset here, so the AOSP
# default build/make/target/product/security/testkey, the same test key family
# framework-res is signed with, R-ADP-062) plus PRODUCT_EXTRA_OTA_KEYS (none).
# The stock module and the stock default -- not a file made for a check.
#
# Usage (via build_aosp_fwk.sh --group=otacerts, or --target=otacerts -- in the default target list):
#   compile_fw_otacerts.sh [--preflight-only] [--dry-run] [-jN]
# --dry-run: the read-only preflight, then the operations a build would run are
# printed and nothing is built, created or copied (build_aosp_fwk.sh forwards
# --dry-run to the group helpers and invokes them directly, not via dispatch).
# Output: $ADAPTER_ROOT/out/aosp_fwk/otacerts/otacerts.zip
# Deployed (manifest group android_etc) to /system/etc/security/otacerts.zip.
# ============================================================================
set -o pipefail
AOSP="${AOSP_ROOT:-$HOME/aosp}"
ADAPTER="${ADAPTER_ROOT:-$HOME/adapter}"
# FW_OUT, not OUT_DIR: OUT_DIR is Soong's own variable (R-INFRA-012).
FW_OUT="$ADAPTER/out/aosp_fwk/otacerts"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 8)}"
PREFLIGHT_ONLY=0
DRY_RUN=0
MODULE=otacerts
MODULE_BP=build/make/target/product/security/Android.bp
DEV_CERT_PEM=build/make/target/product/security/testkey.x509.pem

log()  { echo "[fw-otacerts] $*"; }
fail() { echo "[fw-otacerts] FATAL: $*" >&2; exit 1; }

for arg in "$@"; do
    case "$arg" in
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        --dry-run)        DRY_RUN=1 ;;
        -j*)              JOBS="${arg#-j}" ;;
        --clean|--modules=*|--no-collect) ;;
        *) fail "unknown arg: $arg" ;;
    esac
done

# --- preflight ----------------------------------------------------------------
log "preflight: module, default dev certificate, product listing"
grep -q "name: \"$MODULE\"" "$AOSP/$MODULE_BP" 2>/dev/null || fail "$MODULE not defined in $MODULE_BP"
[ -f "$AOSP/$DEV_CERT_PEM" ] || fail "default dev certificate missing: $DEV_CERT_PEM"
grep -qE '^[[:space:]]*otacerts[[:space:]]*\\?$|PRODUCT_PACKAGES \+= otacerts' "$ADAPTER/build/aosp-product/oh_adapter.mk" \
    || fail "oh_adapter.mk does not list otacerts in PRODUCT_PACKAGES"
# An assignment only (the product file's comment names the variable).  Both the repo copy and the copy Soong reads
# (installed into the AOSP tree by restore_after_sync.sh P1.1).
for mk in "$ADAPTER/build/aosp-product/oh_adapter.mk" "$AOSP/device/adapter/oh_adapter/oh_adapter.mk"; do
    [ -f "$mk" ] || continue
    grep -qE '^[[:space:]]*PRODUCT_DEFAULT_DEV_CERTIFICATE[[:space:]]*[:?+]?=' "$mk" \
        && fail "$mk sets PRODUCT_DEFAULT_DEV_CERTIFICATE: the content would not be the stock default"
done
command -v unzip >/dev/null 2>&1 || fail "unzip not found"
log "preflight OK"
[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping"; exit 0; }
if [ "$DRY_RUN" = "1" ]; then
    log "[DRY-RUN] would: mkdir -p $FW_OUT"
    log "[DRY-RUN] would: (cd $AOSP; source build/envsetup.sh; lunch $LUNCH_TARGET; aosp_soong_env; m -j$JOBS $MODULE)"
    log "[DRY-RUN] would: collect out/soong/.intermediates/build/make/target/product/security/$MODULE/*android_common*/otacerts.zip -> $FW_OUT/otacerts.zip"
    log "[DRY-RUN] would: require one entry testkey.x509.pem identical to $DEV_CERT_PEM"
    exit 0
fi

# --- build only this module ----------------------------------------------------
mkdir -p "$FW_OUT"
BUILD_LOG="$FW_OUT/otacerts_build.log"
log "Soong build: $MODULE"
(
    cd "$AOSP" || exit 1
    set +e
    source build/envsetup.sh >/dev/null 2>&1
    lunch "$LUNCH_TARGET" >/dev/null 2>&1 || { echo "### lunch FAILED"; exit 1; }
    source "$ADAPTER/build/inner/aosp_soong_env.sh" || { echo "### aosp_soong_env.sh missing"; exit 1; }
    aosp_soong_env
    m -j"$JOBS" "$MODULE"
) 2>&1 | tee "$BUILD_LOG" || fail "otacerts build failed (see $BUILD_LOG)"

# --- collect from the module's own output ---------------------------------------
SRC=$(find "$AOSP/out/soong/.intermediates/build/make/target/product/security/$MODULE" \
          -name otacerts.zip -path '*android_common*' 2>/dev/null | head -1)
[ -n "$SRC" ] || fail "no otacerts.zip under out/soong/.intermediates/build/make/target/product/security/$MODULE"
cp -f "$SRC" "$FW_OUT/otacerts.zip" || fail "copy failed: $SRC"
log "collected <- $SRC"

# --- the content must be exactly the default dev certificate ---------------------
entries=$(unzip -Z1 "$FW_OUT/otacerts.zip") || fail "otacerts.zip is not a zip"
[ "$entries" = "testkey.x509.pem" ] || fail "unexpected entries: $(echo $entries)"
unzip -p "$FW_OUT/otacerts.zip" testkey.x509.pem | cmp -s - "$AOSP/$DEV_CERT_PEM" \
    || fail "testkey.x509.pem in the zip differs from $DEV_CERT_PEM"
log "check OK: one entry, identical to $DEV_CERT_PEM"
log "sha256 $(sha256sum "$FW_OUT/otacerts.zip" | cut -c1-64)  out/aosp_fwk/otacerts/otacerts.zip"
if command -v openssl >/dev/null 2>&1; then
    log "certificate $(openssl x509 -in "$AOSP/$DEV_CERT_PEM" -noout -subject -fingerprint -sha256 | tr '\n' ' ')"
fi
log "done: $FW_OUT/otacerts.zip"
