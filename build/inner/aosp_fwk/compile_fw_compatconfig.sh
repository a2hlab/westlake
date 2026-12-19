#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper -- invoke via build_aosp_fwk.sh --group=compatcfg or --target=compatcfg (in the default targets)" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_fw_compatconfig.sh -- group COMPATCFG: platform compat-change rules
# ============================================================================
# Why (2026-11-10): AOSP 17 evaluates app-compat defaults inside the app
# process.  Zygote preloads the rules once (ZygoteInit -> CompatibilityRules.
# loadSystemRules(), reading $ANDROID_ROOT/etc/compatconfig/*.xml), and
# AppCompatCallbacks.isChangeEnabledInternal() falls back to
# CompatibilityRules.isChangeEnabled(id, targetSdk) for every change not in the
# per-app override lists.  An unknown change counts as ENABLED.  With no rule
# files on the device every @Disabled / enableSinceTargetSdk change was treated
# as enabled; first casualty: OVERRIDE_ENABLE_VIRTUAL_GAMEPAD (447093535,
# @Disabled) sent handleBindApplication into WindowExtensionsHelper.
# initEmbedding and an NPE.  AMS only adds per-app overrides on top
# (CompatConfig.getDisabledChanges diffs out what the preloaded rules already
# disable), so the rule files ARE the defaults.
#
# What: the Soong platform_compat_config modules of the jars on our boot class
# path.  Each extracts the @ChangeId metadata of its jar into <module>.xml.
# services-platform-compat-config is deliberately absent: its changes are
# evaluated inside system_server only, which this platform does not run.
# libcore (T213, 2026-11-28): libcore-platform-compat-config holds the
# @ChangeIds of core-oj / core-libart (VMRuntime, java.*, libcore.*).  AOSP
# ships it in the ART APEX (art/build/apex/Android.bp compat_configs), which
# app-side CompatibilityRules.loadSystemRules() never reads (only
# $ANDROID_ROOT/etc and system_ext); there AMS sends those changes in
# disabledCompatChanges (CompatConfig reads every APEX's etc/compatconfig).
# This platform has no system_server, so the rules must be preloaded: without
# them THROW_ERROR_FOR_WRITABLE_DCL (463348571, enableSinceTargetSdk 37) was
# unknown, hence enabled, and System.load of an app-written library threw for
# every target SDK (360 jiagu, targets 29/30/34).  Generated from the AOSP
# sources like every module here, never hand-written.
# NSC: framework-network-security-config-compat-config and
# framework-conscrypt-nsc-compat-config are mutually exclusive (both gated on
# RELEASE_CONSCRYPT_NSC).  This product has RELEASE_CONSCRYPT_NSC=true
# (framework-conscrypt-nsc.jar is on the BCP), so Soong disables the former and
# the conscrypt one carries the NSC rules.
# Empty rule files are normal: a jar without any @ChangeId in this product
# yields a valid "<config />" (2026-11-10: crashrecovery, connectivity-t,
# platformtelephony).  They are still collected and deployed -- identical to the
# AOSP output, harmless to load, and they pick up rules automatically once the
# jar gains @ChangeId.  Only a non-<config> root or an all-empty set is fatal.
# The generated XML is a single line, so entries are counted by parsing it,
# never with grep -c (that counts lines).
#
# Usage (via build_aosp_fwk.sh --group=compatcfg, or --target=compatcfg -- in the default target list):
#   compile_fw_compatconfig.sh [--preflight-only] [-jN]
# Output: $ADAPTER_ROOT/out/aosp_fwk/compatconfig/<module>.xml
# Deployed (manifest group android_etc) to /system/android/etc/compatconfig/.
# ============================================================================
set -o pipefail

AOSP="${AOSP_ROOT:-$HOME/aosp}"
ADAPTER="${ADAPTER_ROOT:-$HOME/adapter}"
# FW_OUT, not OUT_DIR: OUT_DIR is Soong's own variable.  On a host whose build
# environment exports OUT_DIR (when caller exports OUT_DIR=out), assigning
# it here re-points every `m` this script starts at this directory
# (R-INFRA-012; same fix as compile_zygote_x.sh's ZX_OUT).
FW_OUT="$ADAPTER/out/aosp_fwk/compatconfig"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 8)}"
PREFLIGHT_ONLY=0

log()  { echo "[fw-compatcfg] $*"; }
fail() { echo "[fw-compatcfg] FATAL: $*" >&2; exit 1; }

for arg in "$@"; do
    case "$arg" in
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        -j*)              JOBS="${arg#-j}" ;;
        --clean|--dry-run|--modules=*|--no-collect) ;;
        *) fail "unknown arg: $arg" ;;
    esac
done

# module|Android.bp that defines it (one per boot-class-path jar that has rules)
MODULES="
framework-platform-compat-config|frameworks/base/Android.bp
framework-location-compat-config|frameworks/base/location/Android.bp
framework-platformcrashrecovery-compat-config|frameworks/base/packages/CrashRecovery/framework/Android.bp
framework-permission-s-compat-config|packages/modules/Permission/framework-s/Android.bp
framework-bluetooth-compat-config|packages/modules/Bluetooth/framework/Android.bp
wifi-compat-config|packages/modules/Wifi/framework/Android.bp
connectivity-platform-compat-config|packages/modules/Connectivity/framework/Android.bp
connectivity-t-platform-compat-config|packages/modules/Connectivity/framework-t/Android.bp
framework-platformtelephony-compat-config|packages/modules/Telephony/framework/Android.bp
framework-telecom-compat-config|packages/modules/Telephony/telecom/framework/Android.bp
framework-conscrypt-nsc-compat-config|external/conscrypt/Android.bp
libcore-platform-compat-config|libcore/JavaLibrary.bp
"

# --- preflight ----------------------------------------------------------------
log "preflight: platform_compat_config modules present"
NAMES=""
while IFS='|' read -r mod bp; do
    [ -z "$mod" ] && continue
    grep -q "name: \"$mod\"" "$AOSP/$bp" 2>/dev/null || fail "$mod not defined in $bp"
    NAMES="$NAMES $mod"
done <<< "$MODULES"
log "preflight OK ($(echo $NAMES | wc -w) modules)"
[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping"; exit 0; }

# --- build only these modules -------------------------------------------------
mkdir -p "$FW_OUT"
BUILD_LOG="$FW_OUT/compatconfig_build.log"
log "Soong build:$NAMES"
(
    cd "$AOSP" || exit 1
    set +e
    source build/envsetup.sh >/dev/null 2>&1
    lunch "$LUNCH_TARGET" >/dev/null 2>&1 || { echo "### lunch FAILED"; exit 1; }
    source "$ADAPTER/build/inner/aosp_soong_env.sh" || { echo "### aosp_soong_env.sh missing"; exit 1; }
    aosp_soong_env
    m -j"$JOBS" $NAMES
) 2>&1 | tee "$BUILD_LOG" || fail "compat config build failed (see $BUILD_LOG)"

# Prints the number of <compat-change> entries; exits 1 unless the file is
# well-formed XML whose root is <config>.  xmllint (libxml2), not python:
# build scripts are .sh only (2026-11-10).
command -v xmllint >/dev/null 2>&1 || fail "xmllint not found (package libxml2-utils)"
count_changes() {
    local root
    xmllint --noout "$1" 2>/dev/null || { echo "parse error (xmllint --noout $1)"; return 1; }
    root=$(xmllint --xpath 'name(/*)' "$1" 2>/dev/null)
    [ "$root" = "config" ] || { echo "root <$root>, expected <config>"; return 1; }
    xmllint --xpath 'count(//compat-change)' "$1" 2>/dev/null
}

# --- collect: exactly one distinct <module>.xml per module --------------------
TOTAL=0
for mod in $NAMES; do
    cands=$(find "$AOSP/out/soong/.intermediates" -path "*/$mod/*" -name "$mod.xml" -type f 2>/dev/null)
    [ -n "$cands" ] || fail "$mod.xml not produced (see $BUILD_LOG)"
    nmd5=$(echo "$cands" | xargs md5sum | awk '{print $1}' | sort -u | wc -l)
    [ "$nmd5" = "1" ] || fail "$mod.xml: $(echo "$cands" | wc -l) candidates with different content: $cands"
    src=$(echo "$cands" | head -1)
    cp -f "$src" "$FW_OUT/$mod.xml" || fail "cp $mod.xml failed"
    n=$(count_changes "$FW_OUT/$mod.xml") || fail "$mod.xml: $n"
    if [ "$n" = "0" ]; then
        log "  $mod.xml  0 change(s): empty <config/> (no @ChangeId in this jar)  <- $src"
    else
        log "  $mod.xml  $n change(s)  <- $src"
    fi
    TOTAL=$((TOTAL + n))
done
[ "$TOTAL" -gt 0 ] || fail "all rule files are empty -- extraction is broken"
log "total: $TOTAL change(s)"

# --- the change that exposed the gap must be present and disabled -------------
gp_disabled=$(xmllint --xpath "string(//compat-change[@id='447093535']/@disabled)" \
    "$FW_OUT/framework-platform-compat-config.xml" 2>/dev/null)
[ "$gp_disabled" = "true" ] \
    || fail "framework-platform-compat-config.xml: 447093535 missing or not disabled"
log "check OK: OVERRIDE_ENABLE_VIRTUAL_GAMEPAD (447093535) present, disabled=true"
# T213: the libcore rules -- the writable-DCL throw stays gated at target SDK 37, and a @Disabled change reads disabled
LC="$FW_OUT/libcore-platform-compat-config.xml"
dcl_since=$(xmllint --xpath "string(//compat-change[@id='463348571']/@enableSinceTargetSdk)" "$LC" 2>/dev/null)
[ "$dcl_since" = "37" ] \
    || fail "libcore-platform-compat-config.xml: 463348571 (THROW_ERROR_FOR_WRITABLE_DCL) missing or enableSinceTargetSdk '$dcl_since' (want 37)"
ta_disabled=$(xmllint --xpath "string(//compat-change[@id='166236554']/@disabled)" "$LC" 2>/dev/null)
[ "$ta_disabled" = "true" ] \
    || fail "libcore-platform-compat-config.xml: 166236554 (ALLOW_TEST_API_ACCESS) missing or not disabled"
log "check OK: libcore 463348571 enableSinceTargetSdk=37, 166236554 disabled=true"
log "done: $(ls "$FW_OUT"/*.xml | wc -l) rule file(s) in $FW_OUT"
