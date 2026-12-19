#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_aosp_fwk.sh --group=mainline" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_fw_mainline.sh — group MAINLINE: stub jar + real APEX module jars
# ============================================================================
# Deviation class 2 of doc/design/aosp_framework_adapter_design_v3.html.
#
# Three phases, in this order, all delegated to the existing scripts:
#   S  compile_apex_stubs.sh   hand-written stub tree -> adapter-mainline-stubs.jar
#                              (javac + d8; NOT an AOSP artifact — the largest
#                              deliberate deviation in the Java domain)
#   A  compile_apex_module.sh  modules already migrated to a real implementation,
#                              each Soong-built into its own BCP jar
#   X  check_bcp_stub_xor.sh   enforces "a module is stub XOR real, never both".
#                              Without it a duplicated BCP class resolves silently
#                              by jar order and gets baked into the boot image.
#
# THE HIDDEN-API GAP HERE IS FIXABLE TODAY (unlike framework.jar's)
# ----------------------------------------------------------------
# compile_apex_module.sh:222-225 collects
#     */<impl>/android_common/dex/<impl>.jar
# i.e. the plain dexed jar. But these modules DO have hidden-API encoded variants
# in this tree, e.g.
#     packages/modules/Connectivity/Tethering/apex/com.android.tethering-bootclasspath-fragment/
#       android_common_apex30/hiddenapi-modular/encoded/framework-connectivity.jar
# (measured 2026-08-04; framework-connectivity-t, framework-mediaprovider,
# framework-statsd, framework-wifi and others likewise). So unlike deviation 1 —
# which waits on platform-bootclasspath — this group can ship encoded jars as soon
# as the collector prefers that path. The audit below reports, per collected jar,
# whether an encoded variant exists that we are NOT using, so the gap is measured
# rather than assumed.
#
# Migration direction: modules move from the stub tree to a real implementation.
# The criterion for "can be migrated" is exactly "an encoded variant exists in
# this tree" — the audit output doubles as that worklist.
#
# Usage (via build_aosp_fwk.sh --group=mainline):
#   compile_fw_mainline.sh [--clean] [-jN] [--preflight-only] [--skip-stubs] [--skip-real]
# Output: $ADAPTER_ROOT/out/aosp_fwk/{adapter-mainline-stubs,<module>}.jar
# ============================================================================
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AOSP="${AOSP_ROOT:-$HOME/aosp}"
ADAPTER="${ADAPTER_ROOT:-$HOME/adapter}"
# FW_OUT, not OUT_DIR: OUT_DIR is Soong's own variable.  On a host whose build
# environment exports OUT_DIR (when caller exports OUT_DIR=out), assigning
# it here re-points every `m` this script starts at this directory
# (R-INFRA-012; same fix as compile_zygote_x.sh's ZX_OUT).
FW_OUT="$(fw_out_dir mainline 2>/dev/null)"
[ -n "$FW_OUT" ] || FW_OUT="$ADAPTER/out/aosp_fwk/mainline"
PREFLIGHT_ONLY=0
SKIP_STUBS=0
SKIP_REAL=0
FORWARD=()

log()  { echo "[fw-mainline] $*"; }
fail() { echo "[fw-mainline] FATAL: $*" >&2; exit 1; }

for arg in "$@"; do
    case "$arg" in
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        --skip-stubs)     SKIP_STUBS=1 ;;
        --skip-real)      SKIP_REAL=1 ;;
        --clean|-j*|--dry-run) FORWARD+=("$arg") ;;
        --modules=*|--no-collect) ;;
        *) fail "unknown arg: $arg" ;;
    esac
done

# --- preflight ----------------------------------------------------------------
log "preflight: toolchain + stub tree"
D8="$AOSP/out/host/linux-x86/bin/d8"
[ -x "$D8" ] || log "  WARNING: $D8 absent — compile_apex_stubs.sh will ask you to run 'm d8'"
STUB_TREE="$ADAPTER/src/framework/aosp-stubs/mainline-stubs"
[ -d "$STUB_TREE" ] || log "  WARNING: $STUB_TREE absent — Phase S has no sources"
for s in compile_apex_stubs.sh compile_apex_module.sh check_bcp_stub_xor.sh; do
    [ -f "$SCRIPT_DIR/$s" ] || fail "missing helper: $s"
done
log "preflight OK"
[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping"; exit 0; }

# --- Phase S ------------------------------------------------------------------
if [ "$SKIP_STUBS" = "0" ]; then
    log "Phase S: stub jar (compile_apex_stubs.sh)"
    bash "$SCRIPT_DIR/compile_apex_stubs.sh" "${FORWARD[@]}" || fail "Phase S failed"
else
    log "Phase S skipped (--skip-stubs)"
fi

# --- Phase A ------------------------------------------------------------------
if [ "$SKIP_REAL" = "0" ]; then
    log "Phase A: real APEX modules (compile_apex_module.sh)"
    bash "$SCRIPT_DIR/compile_apex_module.sh" || fail "Phase A failed"
else
    log "Phase A skipped (--skip-real)"
fi

# --- Phase X ------------------------------------------------------------------
log "Phase X: BCP native-XOR-stub check"
bash "$SCRIPT_DIR/check_bcp_stub_xor.sh" || fail "native XOR stub violated — a duplicated BCP class would resolve by jar order and be baked into the boot image"

# --- Phase P: publish into the group directory --------------------------------
# The delegated scripts predate the group layout and still write to the flat
# root. fw_publish moves each artifact into out/aosp_fwk/mainline/ (authoritative)
# and hard-links it back to the flat root for gen_boot_image.sh / deploy.
FLAT="$ADAPTER/out/aosp_fwk"
MAINLINE_JARS=()
while IFS= read -r line; do
    read -r entry _ <<< "${line%%#*}"
    case "$entry" in ''|keep-stub|stand-in) continue ;; esac
    MAINLINE_JARS+=("${entry%%:*}.jar")
done < "$SCRIPT_DIR/../aosp_native_modules.txt"
[ "${#MAINLINE_JARS[@]}" -gt 0 ] || fail "no registered mainline jars"
# The adapter-built legacy jar stays exclusively in out/app-bridge.
for name in "${MAINLINE_JARS[@]}"; do
    fw_publish mainline "$FLAT/$name" || fail "publish failed for $name"
done

# --- Phase E: hidden-API encoding audit --------------------------------------
# Audit only the registered jars and the same production targets the builder used.
log "Phase E: hidden-API encoding audit of the collected module jars"
AUDIT_ENC=0
AUDIT_PLAIN=0
for name in "${MAINLINE_JARS[@]}"; do
    jar="$FW_OUT/$name"
    mod=$(basename "$jar" .jar)
    enc_rel=$(bash "$SCRIPT_DIR/find_encoded_jar.sh" "$AOSP" "$mod") \
        || fail "cannot resolve encoded audit target for $mod"
    enc="${enc_rel:+$AOSP/$enc_rel}"
    if [ -n "$enc" ]; then
        if cmp -s "$jar" "$enc"; then
            echo "  encoded    $mod (collected jar IS the encoded one)"
            AUDIT_ENC=$((AUDIT_ENC+1))
        else
            echo "  PLAIN      $mod — encoded variant exists but was NOT collected:"
            echo "               $enc"
            AUDIT_PLAIN=$((AUDIT_PLAIN+1))
        fi
    else
        echo "  no-encoded $mod (no encoded variant in this tree)"
    fi
done
if [ "$AUDIT_PLAIN" -gt 0 ]; then
    log "$AUDIT_PLAIN module jar(s) shipped unencoded while an encoded variant exists."
    log "  Fix = point compile_apex_module.sh:222-225 at hiddenapi-modular/encoded/"
    log "  first, keeping the current dex path as fallback (deviation 2)."
fi
log "done — encoded=$AUDIT_ENC plain=$AUDIT_PLAIN"
