#!/bin/bash
# ============================================================================
# compile_webview.sh — WebView group (direction 2, arm64)
# ============================================================================
#
# Two jobs:
#
# 1) Group wrapper for build_aosp_lib.sh (--preflight-only): the group's .so
#    are libwebviewchromium_loader / libwebviewchromium_plat_support, built and
#    collected by the engine in build_aosp_lib.sh (GROUP_WEBVIEW owns the list).
#    libwebviewchromium_loader.so is AOSP's WebView address-space / relro loader
#    (frameworks/base/native/webview/loader/loader.cpp); without it
#    WebViewLibraryLoader.reserveAddressSpaceInZygote throws
#    UnsatisfiedLinkError and chromium is never loaded (getProvider -> null ->
#    createWebView NPE).  Design: doc/design/core-service/
#    webview_adapter_design_v3.html ch8 (relro).
#
# 2) --build-apk: produce the WebView provider APK out/app/webview.apk
#    (2026-11-09, user decision: AOSP-native route, `m webview`).
#    AOSP does not compile Chromium: the provider is Google's prebuilt in
#    external/chromium-webview/<version>/<arch>/webview.apk, and the Soong
#    module "webview" (webview_app_import, product_specific, default_dev_cert)
#    picks the file for RELEASE_PACKAGE_WEBVIEW_VERSION and the product arch,
#    re-signs it with the dev cert and installs it to
#    PRODUCT_OUT/product/app/webview/webview.apk — exactly what an AOSP image
#    ships.  On this arm64-only product that is the arm64 APK (arm64-v8a +
#    armeabi-v7a libwebviewchromium.so).  2026-11-13: the 32-bit armeabi-v7a
#    copy (77 MB, never loaded on this 64-bit-only platform) is dropped from
#    the shipped APK, which is then re-aligned and re-signed with the same dev
#    key (see "64-bit only" below); the arm64 library stays byte-identical.
#    History: until the AOSP 17 upgrade this script byte-copied the 32-bit
#    prebuilt/arm/webview.apk (Chromium 113) of an android-14.0.0_r1 clone;
#    a 32-bit provider cannot load in the 64-bit-only Bionic world.
#    Gates before out/app/webview.apk is replaced (any failure = no write):
#      - package name com.android.webview, versionName == the release flag;
#      - lib/arm64-v8a/libwebviewchromium.so present, ELF 64-bit aarch64, and
#        byte-identical to the one inside the source prebuilt (provenance:
#        re-signing changes the APK md5, never the native library).
#    The replaced APK is moved to ~/bkup/webview_apk_<date>/, not deleted.
#
# Usage:
#   (via build_aosp_lib.sh)  compile_webview.sh --preflight-only
#   bash build/inner/aosp_lib/compile_webview.sh --build-apk [-jN] [--dry-run]
# Output: $HOME/adapter/out/aosp_lib/webview/ (.so, engine) and
#         <checkout>/out/app/webview.apk (--build-apk; APP_OUT overrides the directory)
# ============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
# Default = this checkout's out/app (T177: was $HOME/adapter/out/app, outside any checkout not at ~/adapter).
APP_OUT="${APP_OUT:-$(cd "$SCRIPT_DIR/../../.." && pwd)/out/app}"
# Same lunch target and product path as build_aosp_lib.sh — a different Soong
# environment would make Soong re-analyse the tree back and forth.
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
PRODUCT_OUT_REL="out/target/product/oh_adapter"
# product_specific install path.  This product has no separate product
# partition: soong.oh_adapter.variables ProductPath = "system/product", so the
# install lands under PRODUCT_OUT/system/product/ (measured 2026-11-09; the
# first run's product/app/... target was "unknown target").
WV_INSTALL_REL="system/product/app/webview/webview.apk"
WV_REPO_REL="external/chromium-webview"

log()  { echo "[webview] $*"; }
fail() { echo "[webview] FATAL: $*" >&2; exit 1; }

PREFLIGHT_ONLY=0
BUILD_APK=0
DRY_RUN=0
JOBS=$(nproc 2>/dev/null || echo 8)
while [ $# -gt 0 ]; do
    case "$1" in
        --modules=*)       : ;;   # engine owns the .so list; not used here
        --preflight-only)  PREFLIGHT_ONLY=1 ;;
        --build-apk)       BUILD_APK=1 ;;
        --dry-run)         DRY_RUN=1 ;;
        --no-collect)      : ;;
        -j*)               JOBS="${1#-j}" ;;
        *) fail "unknown arg: $1" ;;
    esac
    shift
done

if [ "$BUILD_APK" != "1" ] && [ "${BUILD_INNER_INVOKED:-0}" != "1" ] && [ "$PREFLIGHT_ONLY" != "1" ]; then
    echo "ERROR: run via build/build_aosp_lib.sh, or with --build-apk for the provider APK" >&2
    exit 2
fi

# The loader is a single .cpp inside frameworks/base (already synced for every
# other group).  Assert it so a stripped tree fails immediately and names the
# source, rather than dying deep in soong with a missing-module message.
LOADER_SRC="frameworks/base/native/webview/loader/loader.cpp"
[ -f "$AOSP_ROOT/$LOADER_SRC" ] \
    || fail "missing $LOADER_SRC under $AOSP_ROOT (frameworks/base not synced?)"
log "preflight OK — $LOADER_SRC present"

if [ "$BUILD_APK" != "1" ]; then
    [ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping before build"; exit 0; }
    log "NOTE: the .so build happens in build_aosp_lib.sh; use --build-apk for the provider APK"
    exit 0
fi

# ---------------------------------------------------------------------------
# --build-apk
# ---------------------------------------------------------------------------
# Soong environment identical to build_aosp_lib.sh engine_build.
unset ART_USE_READ_BARRIER ART_DEFAULT_GC_TYPE ALLOW_MISSING_DEPENDENCIES BUILD_BROKEN_DISABLE_BAZEL
export ART_USE_READ_BARRIER=false
export ART_DEFAULT_GC_TYPE=CMS

cd "$AOSP_ROOT" || fail "AOSP_ROOT not found: $AOSP_ROOT"
log "envsetup + lunch $LUNCH_TARGET (log noise suppressed)"
# shellcheck disable=SC1091
source build/envsetup.sh >/dev/null 2>&1 || fail "envsetup.sh failed"
lunch "$LUNCH_TARGET" >/dev/null 2>&1 || fail "lunch $LUNCH_TARGET failed"
type m >/dev/null 2>&1 || fail "'m' is not a function after envsetup"

WV_VERSION=$(get_build_var RELEASE_PACKAGE_WEBVIEW_VERSION 2>/dev/null | tail -1)
[ -n "$WV_VERSION" ] || fail "RELEASE_PACKAGE_WEBVIEW_VERSION is empty for $LUNCH_TARGET"
WV_SRC="$AOSP_ROOT/$WV_REPO_REL/$WV_VERSION/arm64/webview.apk"
[ -f "$WV_SRC" ] || fail "source prebuilt missing: $WV_SRC (external/chromium-webview not synced?)"
log "release WebView version $WV_VERSION, source $WV_SRC ($(stat -c%s "$WV_SRC") bytes)"

PRODUCT_OUT="$AOSP_ROOT/$PRODUCT_OUT_REL"
TARGET="$PRODUCT_OUT_REL/$WV_INSTALL_REL"
if [ "$DRY_RUN" = "1" ]; then
    log "DRY-RUN: would run: m -j$JOBS $TARGET, gate it, then install to $APP_OUT/webview.apk"
    exit 0
fi

# Install-path target, not the module name: pins exactly the file we ship.
log "m -j$JOBS $TARGET"
m -j"$JOBS" "$TARGET"
BUILT="$AOSP_ROOT/$TARGET"
[ -f "$BUILT" ] || fail "build did not produce $BUILT"

# ---- gates -----------------------------------------------------------------
AAPT2="$AOSP_ROOT/out/host/linux-x86/bin/aapt2"
[ -x "$AAPT2" ] || AAPT2="$AOSP_ROOT/prebuilts/sdk/tools/linux/bin/aapt2"
[ -x "$AAPT2" ] || fail "aapt2 not found (out/host or prebuilts/sdk)"
BADGING=$("$AAPT2" dump badging "$BUILT" 2>/dev/null | head -1)
PKG=$(echo "$BADGING" | sed -n "s/.*package: name='\([^']*\)'.*/\1/p")
VNAME=$(echo "$BADGING" | sed -n "s/.*versionName='\([^']*\)'.*/\1/p")
[ "$PKG" = "com.android.webview" ] || fail "package name '$PKG' != com.android.webview"
[ "$VNAME" = "$WV_VERSION" ] || fail "versionName '$VNAME' != release flag $WV_VERSION"
log "gate: package $PKG, versionName $VNAME"

LIB="lib/arm64-v8a/libwebviewchromium.so"
TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD"' EXIT
unzip -p "$BUILT" "$LIB" > "$TMPD/built.so" 2>/dev/null || true
[ -s "$TMPD/built.so" ] || fail "$LIB missing from $BUILT"
file "$TMPD/built.so" | grep -q 'ELF 64-bit.*aarch64' || fail "$LIB is not ELF 64-bit aarch64: $(file -b "$TMPD/built.so")"
unzip -p "$WV_SRC" "$LIB" > "$TMPD/src.so" 2>/dev/null || true
B_MD5=$(md5sum < "$TMPD/built.so" | cut -d' ' -f1)
S_MD5=$(md5sum < "$TMPD/src.so" | cut -d' ' -f1)
[ "$B_MD5" = "$S_MD5" ] || fail "$LIB differs from the source prebuilt (built $B_MD5, source $S_MD5)"
log "gate: $LIB ELF64 aarch64, identical to the prebuilt ($B_MD5)"

# ---- 64-bit only: drop lib/armeabi-v7a/ (2026-11-13) ------------------------
# Google's arm64 prebuilt carries a second, 32-bit libwebviewchromium.so
# (77 MB) for 32-bit apps.  This platform is 64-bit only: the zygote seeds
# ro.product.cpu.abilist32 = "" (oh_zygote_bootstrap.cpp), so
# WebViewLibraryLoader never creates a 32-bit relro (SUPPORTED_32_BIT_ABIS is
# empty) and WebViewZygote runs the package's primaryCpuAbi = arm64-v8a.  The
# 32-bit copy is never loaded and the device system partition is full, so the
# shipped APK keeps arm64-v8a only.  Steps: delete the armeabi-v7a entries,
# re-align (uncompressed .so page-aligned with 16 KB pages, as Soong left
# them), re-sign with the key Soong signed with (default_dev_cert = testkey),
# then gate the result.  The arm64 library itself is never touched.
ZIPALIGN="$AOSP_ROOT/out/host/linux-x86/bin/zipalign"
JAVA="$AOSP_ROOT/prebuilts/jdk/jdk21/linux-x86/bin/java"
APKSIGNER_JAR="$AOSP_ROOT/prebuilts/sdk/tools/linux/lib/apksigner.jar"
DEV_KEY="$AOSP_ROOT/build/make/target/product/security/testkey"
for t in "$ZIPALIGN" "$JAVA" "$APKSIGNER_JAR" "$DEV_KEY.pk8" "$DEV_KEY.x509.pem"; do
    [ -e "$t" ] || fail "64-bit-only step needs $t"
done
command -v zip >/dev/null 2>&1 || fail "64-bit-only step needs zip"
apksig() { "$JAVA" -jar "$APKSIGNER_JAR" "$@"; }
cert_of() { apksig verify --print-certs "$1" 2>/dev/null | sed -n 's/^Signer #1 certificate SHA-256 digest: //p'; }

BUILT_CERT=$(cert_of "$BUILT")
[ -n "$BUILT_CERT" ] || fail "cannot read the signer certificate of $BUILT"
cp "$BUILT" "$TMPD/strip.apk"
zip -q -d "$TMPD/strip.apk" 'lib/armeabi-v7a/*' || fail "zip -d lib/armeabi-v7a/* failed"
"$ZIPALIGN" -f -P 16 4 "$TMPD/strip.apk" "$TMPD/aligned.apk" || fail "zipalign failed"
apksig sign --key "$DEV_KEY.pk8" --cert "$DEV_KEY.x509.pem" \
    --out "$TMPD/final.apk" "$TMPD/aligned.apk" || fail "apksigner sign failed"
FINAL="$TMPD/final.apk"

# gates on the shipped APK
unzip -Z1 "$FINAL" | grep -q '^lib/armeabi-v7a/' && fail "armeabi-v7a entries still present"
unzip -Z1 "$FINAL" | grep -q "^$LIB\$" || fail "$LIB missing after the 64-bit-only step"
"$ZIPALIGN" -c -P 16 4 "$FINAL" >/dev/null 2>&1 || fail "zipalign -c -P 16 4 failed on the shipped APK"
apksig verify "$FINAL" >/dev/null 2>&1 || fail "apksigner verify failed on the shipped APK"
F_CERT=$(cert_of "$FINAL")
[ "$F_CERT" = "$BUILT_CERT" ] || fail "signer changed: built $BUILT_CERT, shipped $F_CERT"
F_BADGING=$("$AAPT2" dump badging "$FINAL" 2>/dev/null)
echo "$F_BADGING" | head -1 | grep -q "name='$PKG'.*versionName='$VNAME'" || fail "package / version changed by the 64-bit-only step"
echo "$F_BADGING" | grep -q "^native-code: 'arm64-v8a'\$" || fail "native-code is not arm64-v8a only"
F_MD5=$(unzip -p "$FINAL" "$LIB" | md5sum | cut -d' ' -f1)
[ "$F_MD5" = "$S_MD5" ] || fail "$LIB changed by the 64-bit-only step ($F_MD5 != $S_MD5)"
log "gate: 64-bit only ($(stat -c%s "$BUILT") -> $(stat -c%s "$FINAL") bytes), aligned -P 16, signer unchanged ($BUILT_CERT), $LIB identical"

# ---- install into the artifact tree ---------------------------------------
mkdir -p "$APP_OUT"
DEST="$APP_OUT/webview.apk"
NEW_MD5=$(md5sum "$FINAL" | cut -d' ' -f1)
if [ -f "$DEST" ]; then
    OLD_MD5=$(md5sum "$DEST" | cut -d' ' -f1)
    if [ "$OLD_MD5" = "$NEW_MD5" ]; then
        log "out/app/webview.apk already identical ($NEW_MD5) — nothing to do"
        exit 0
    fi
    BK="$HOME/bkup/webview_apk_$(date +%Y%m%d)"
    mkdir -p "$BK"
    mv -f "$DEST" "$BK/webview.apk.$OLD_MD5"
    log "previous webview.apk ($OLD_MD5) moved to $BK/"
fi
cp "$FINAL" "$DEST"
log "DONE: $DEST ($(stat -c%s "$DEST") bytes, md5 $NEW_MD5, WebView $WV_VERSION arm64-v8a only)"
