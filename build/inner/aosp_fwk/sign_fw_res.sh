#!/bin/bash
# ============================================================================
# sign_fw_res.sh UNSIGNED SIGNED [KEY_PREFIX] -- sign framework-res (R-ADP-062)
# ============================================================================
# The platform package "android" is framework-res.apk; apps read the platform
# signature from it (getPackageInfo("android", GET_SIGNATURES): UAMP's
# PackageValidator in fmradio).  An unsigned framework-res has no certificates,
# so "android" cannot be resolved (AndroidPackageResolver.platformApk).
#
# KEY: KEY_PREFIX.pk8 / KEY_PREFIX.x509.pem, default AOSP's in-tree PLATFORM TEST
# KEY ($AOSP_ROOT/build/make/target/product/security/platform).  It is public:
# any APK signed with it carries the same certificate.  That grants nothing
# through our checkSignatures / checkUidSignatures (PlatformSignatures: exactly
# one side being the platform is SIGNATURE_NO_MATCH, whatever the certificates).
# No secret is read, written or logged here.
#
# Steps: zipalign -p 4, apksigner sign (v1 + v2 + v3), apksigner verify, then
# check_signed_res.py: every entry byte-identical to UNSIGNED, only META-INF/
# added -- any difference fails (exit 1) and SIGNED is removed.
# Tools from the AOSP view: prebuilts/build-tools zipalign, prebuilts/sdk
# apksigner.jar, prebuilts/jdk jdk21.  FW_RES_MIN_SDK (optional) is passed as
# --min-sdk-version (host tests sign a minimal APK without a binary manifest).
# ============================================================================
set -o pipefail

UNSIGNED="$1"
SIGNED="$2"
AOSP="${AOSP_ROOT:-$HOME/aosp}"
KEY="${3:-$AOSP/build/make/target/product/security/platform}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ZIPALIGN="$AOSP/prebuilts/build-tools/linux-x86/bin/zipalign"
APKSIGNER="$AOSP/prebuilts/sdk/tools/linux/lib/apksigner.jar"
JAVA="$AOSP/prebuilts/jdk/jdk21/linux-x86/bin/java"

log()  { echo "[fw-res-sign] $*"; }
fail() { echo "[fw-res-sign] FATAL: $*" >&2; rm -f "$SIGNED" "$SIGNED.aligned"; exit 1; }

[ -n "$UNSIGNED" ] && [ -n "$SIGNED" ] || { echo "usage: sign_fw_res.sh UNSIGNED SIGNED [KEY_PREFIX]" >&2; exit 2; }
[ -f "$UNSIGNED" ] || fail "no input $UNSIGNED"
for f in "$KEY.pk8" "$KEY.x509.pem" "$ZIPALIGN" "$APKSIGNER" "$JAVA"; do
    [ -f "$f" ] || fail "missing $f"
done
log "key: $KEY.{pk8,x509.pem}"
[ "$KEY" = "$AOSP/build/make/target/product/security/platform" ] \
    && log "  (AOSP platform TEST key: public, for this userdebug system only)"

rm -f "$SIGNED" "$SIGNED.aligned"
"$ZIPALIGN" -f -p 4 "$UNSIGNED" "$SIGNED.aligned" || fail "zipalign failed"
MIN=()
[ -n "$FW_RES_MIN_SDK" ] && MIN=(--min-sdk-version "$FW_RES_MIN_SDK")
"$JAVA" -jar "$APKSIGNER" sign --key "$KEY.pk8" --cert "$KEY.x509.pem" \
    --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true "${MIN[@]}" \
    --out "$SIGNED" "$SIGNED.aligned" || fail "apksigner sign failed"
rm -f "$SIGNED.aligned"
"$JAVA" -jar "$APKSIGNER" verify --print-certs "${MIN[@]}" "$SIGNED" | sed 's/^/[fw-res-sign]   /' \
    || fail "apksigner verify failed"
python3 "$HERE/check_signed_res.py" "$UNSIGNED" "$SIGNED" || fail "signed framework-res differs from the unsigned build"
log "signed: $SIGNED ($(stat -c%s "$SIGNED" 2>/dev/null || stat -f%z "$SIGNED") bytes)"
