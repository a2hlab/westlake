#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_aosp_fwk.sh --group=framework" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_fw_framework.sh — group FRAMEWORK: framework.jar
# ============================================================================
# Deviation class 1 of doc/design/aosp_framework_adapter_design_v3.html.
#
# The heavy lifting stays in compile_aosp_framework.sh (real Soong build of the
# framework-minus-apex dex jar, added 2026-07-20 when --target=framework.jar was
# found to be baking boot images out of a stale jar and never recompiling). This
# wrapper adds what that script has no business knowing: the group's
# preconditions, and the hidden-API question.
#
# THE HIDDEN-API GAP (open; deliberate since 2026-11-04, report R-026)
# ------------------------------------------------------------------
# A real device's framework.jar is hidden-API encoded: the @hide / max-target-sdk
# classification lives in the dex HiddenapiClassData section, and that is what
# makes reflection behave the way apps — especially hardened ones — expect.
# AOSP 17 (build/soong/java/hiddenapi.go initHiddenAPI) encodes a platform jar
# only when the product declares it in PRODUCT_BOOT_JARS. oh_adapter.mk
# deliberately declares no BCP: a non-empty PRODUCT_APEX_BOOT_JARS makes
# bootclasspath_fragment.go configuredJars require the members of every enabled
# fragment, and com.android.npumanager-bootclasspath-fragment then fails Soong
# analysis for the whole graph (report R-019). The adapter keeps its own 14-jar
# boot image (gen_boot_image.sh) and defers encoding to the switch to the
# standard full BCP. APEX fragment jars are still encoded (output at
# .../<apex>-bootclasspath-fragment/android_common*/hiddenapi-modular/encoded/);
# framework-minus-apex and framework-graphics are not.
# (AOSP 14 history, no longer applicable: the cause then was platform-
# bootclasspath failing analysis on frameworks/base/boot/Android.bp.)
# The check below reports the state on every build so the gap stays visible;
# flip FW_REQUIRE_ENCODED=1 once the encoded jar exists to make it enforced.
#
# Usage (via build_aosp_fwk.sh --group=framework):
#   compile_fw_framework.sh [--clean] [-jN] [--preflight-only]
# Output: $ADAPTER_ROOT/out/aosp_fwk/framework.jar
# ============================================================================
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AOSP="${AOSP_ROOT:-$HOME/aosp}"
ADAPTER="${ADAPTER_ROOT:-$HOME/adapter}"
OUT_JAR="$ADAPTER/out/aosp_fwk/framework.jar"
PREFLIGHT_ONLY=0
FORWARD=()

log()  { echo "[fw-framework] $*"; }
fail() { echo "[fw-framework] FATAL: $*" >&2; exit 1; }

for arg in "$@"; do
    case "$arg" in
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        --clean|-j*|--dry-run) FORWARD+=("$arg") ;;
        --modules=*|--no-collect) ;;   # accepted for uniformity, not meaningful here
        *) fail "unknown arg: $arg" ;;
    esac
done

# --- preflight ----------------------------------------------------------------
# The L5 reflection patches must already be in the source: framework.jar is what
# carries them onto the device, so building before they are applied produces a
# jar that looks fine and silently lacks the adapter injection.
log "preflight: L5 reflection patches present in AOSP source"
L5_MARK="$AOSP/frameworks/base/core/java/android/app/ActivityManager.java"
if [ ! -f "$L5_MARK" ]; then
    fail "$L5_MARK missing — AOSP tree incomplete"
fi
if grep -q "OHEnvironment\|ActivityManagerAdapter" "$L5_MARK" 2>/dev/null; then
    log "  ActivityManager.java carries the adapter injection"
else
    log "  WARNING: no adapter injection in ActivityManager.java —"
    log "  run build_aosp_fwk.sh without --no-apply, or bash build/restore_after_sync.sh"
fi
log "preflight OK"
[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping"; exit 0; }

# --- build --------------------------------------------------------------------
log "delegating to compile_aosp_framework.sh (Soong, precise dex-jar target)"
bash "$SCRIPT_DIR/compile_aosp_framework.sh" "${FORWARD[@]}" || fail "compile_aosp_framework.sh failed"

# --- hidden-API state report --------------------------------------------------
# Platform jars encode to <module>/android_common/hiddenapi/<stem>.jar; APEX
# fragment members to hiddenapi-modular/encoded/. Accept either.
ENC=$(find "$AOSP/out/soong/.intermediates" \( \
        -path "*hiddenapi-modular/encoded/framework-minus-apex.jar" -o \
        -path "*/framework-minus-apex/android_common/hiddenapi/framework.jar" \) \
        2>/dev/null | head -1)
if [ -n "$ENC" ]; then
    log "hidden-API encoded framework-minus-apex EXISTS: $ENC"
    log "  -> encoding is active; switch compile_aosp_framework.sh's"
    log "     SOONG_FWK_DEX_REL to this path and make it a hard requirement."
    [ "${FW_REQUIRE_ENCODED:-0}" = "1" ] && fail "FW_REQUIRE_ENCODED=1 but the build still collected the unencoded jar"
else
    log "hidden-API: NOT encoded (no encoded framework-minus-apex jar in this tree)"
    log "  Cause: framework-minus-apex is not in PRODUCT_BOOT_JARS (deliberate, R-026;"
    log "         deferred until the standard full BCP)."
    log "  Effect: runtime hidden-API enforcement differs from a real device."
    log "  Tracked: aosp_framework_adapter_design_v3.html, deviation 1."
    [ "${FW_REQUIRE_ENCODED:-0}" = "1" ] && fail "FW_REQUIRE_ENCODED=1 and no encoded jar exists"
fi

[ -f "$OUT_JAR" ] || fail "expected $OUT_JAR after the build"
# compile_aosp_framework.sh writes the flat root; publish moves it into
# out/aosp_fwk/framework/ and hard-links it back for gen_boot_image.sh / deploy.
fw_publish framework "$OUT_JAR" 2>/dev/null || log "publish skipped (fw_publish unavailable — standalone run?)"
log "done — $OUT_JAR $(stat -c%s "$OUT_JAR") bytes"
