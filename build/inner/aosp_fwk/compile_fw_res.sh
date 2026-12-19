#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_aosp_fwk.sh --group=res or --target=res (in the default targets)" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_fw_res.sh — group RES: framework resources, and the unexplained jar
# ============================================================================
# Deviation class 5 of doc/design/aosp_framework_adapter_design_v3.html.
#
# TWO ARTIFACTS, ONE OF WHICH IS PROBABLY DEAD WEIGHT
# ---------------------------------------------------
# framework-res-package.jar (34,449,293 B)
#   IS framework-res.apk, byte for byte — same md5 (verified 2026-08-04), only
#   the suffix differs. The device needs it present as
#   /system/android/framework/framework-res.apk because that path is hard-coded
#   in AppSpawnXInit.java (FRAMEWORK_APK_PATH) and in
#   core/jni/android_content_res_ApkAssets.cpp. It must be a REAL FILE: OH's
#   ZipArchive fails on a symlink (its fstat/realpath handling differs from a
#   regular file, measured 2026-05-09), and without it InitSysAM's loadFromPath
#   throws, sSystemApkAssets stays length 0, and AssetManager2::FindEntryInternal
#   dereferences NULL -> SEGV. deploy_all_init.sh carries that reasoning at the push
#   site; this script's job is only to produce the artifact.
#
# framework-classes.dex.jar (39,457,968 B)
#   Deployed to /system/android/framework/ by deploy_all_init.sh and DEPLOY_SOP.md,
#   and referenced NOWHERE ELSE. Measured 2026-08-04:
#     - not in gen_boot_image.sh's JARS list (:195)
#     - not in either boot-classpath array (oh_zygote_env.h:
#       zero hits; appspawn-x main.cpp: zero hits)
#     - 5 entries, all classes*.dex; classes2/3/5 md5-identical to framework.jar's,
#       while classes.dex and classes4.dex differ and framework.jar's are larger
#       by 936 B and 784 B
#   That reads like an older dex snapshot of framework.jar taken before some
#   patches landed — a 39 MB file pushed to every device that nothing loads.
#   It is NOT deleted here: this script reports the evidence and leaves the call
#   to a deliberate decision (see --audit below; the jar was retired from device and out/ on 2026-08-18).
#
# SIGNED (R-ADP-062): the artifact is the fresh aapt2 output signed by
# sign_fw_res.sh -- AOSP's in-tree platform TEST key by default, another key
# with --sign-key=<prefix> (<prefix>.pk8 / <prefix>.x509.pem).  The platform
# package "android" is this file, and apps read the platform signature from it.
# The build fails unless every entry is byte-identical to the unsigned output.
#
# Usage (via build_aosp_fwk.sh --group=res, or --target=res — in the default target list):
#   compile_fw_res.sh [--preflight-only] [--audit] [--sign-key=<prefix>]
# Output: $ADAPTER_ROOT/out/aosp_fwk/framework-res-package.jar
# ============================================================================
set -o pipefail

AOSP="${AOSP_ROOT:-$HOME/aosp}"
ADAPTER="${ADAPTER_ROOT:-$HOME/adapter}"
# FW_OUT, not OUT_DIR: OUT_DIR is Soong's own variable.  On a host whose build
# environment exports OUT_DIR (when caller exports OUT_DIR=out), assigning
# it here re-points every `m` this script starts at this directory
# (R-INFRA-012; same fix as compile_zygote_x.sh's ZX_OUT).
FW_OUT="$(fw_out_dir res 2>/dev/null)"
[ -n "$FW_OUT" ] || FW_OUT="$ADAPTER/out/aosp_fwk/res"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 8)}"
PREFLIGHT_ONLY=0
AUDIT=0
SIGN_KEY=""   # empty: sign_fw_res.sh's default, AOSP's platform test key

log()  { echo "[fw-res] $*"; }
fail() { echo "[fw-res] FATAL: $*" >&2; exit 1; }

for arg in "$@"; do
    case "$arg" in
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        --audit)          AUDIT=1 ;;
        --sign-key=*)     SIGN_KEY="${arg#--sign-key=}" ;;
        -j*)              JOBS="${arg#-j}" ;;
        --clean|--dry-run|--modules=*|--no-collect) ;;
        *) fail "unknown arg: $arg" ;;
    esac
done

mkdir -p "$FW_OUT"

# --- preflight ----------------------------------------------------------------
log "preflight: framework-res module present"
grep -rq "name: \"framework-res\"" "$AOSP"/frameworks/base/core/res/Android.bp 2>/dev/null \
    || log "  WARNING: framework-res not found in frameworks/base/core/res/Android.bp — path may have moved"
log "preflight OK"
[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping"; exit 0; }

# --- audit mode: report on the unexplained jar, build nothing ------------------
if [ "$AUDIT" = "1" ]; then
    log "audit: framework-classes.dex.jar"
    F="$FW_OUT/framework-classes.dex.jar"
    if [ ! -f "$F" ]; then log "  absent — nothing to audit"; exit 0; fi
    echo "  size: $(stat -c%s "$F")"
    echo "  entries:"; unzip -l "$F" 2>/dev/null | awk 'NR>3 && NF>=4 {print "    " $NF}' | head -10
    echo "  referenced by (excluding deploy):"
    grep -rl "framework-classes.dex" "$ADAPTER/build" "$ADAPTER/src/framework" 2>/dev/null | sed 's/^/    /' \
        || echo "    <nothing>"
    echo "  in gen_boot_image JARS: $(grep -c 'framework-classes' "$ADAPTER/build/inner/gen_boot_image.sh" 2>/dev/null)"
    echo ""
    echo "  If those three come back empty/zero, the file is deployed but never"
    echo "  opened. Confirm on device before removing it from the deploy list:"
    echo "    hdc shell 'lsof 2>/dev/null | grep framework-classes'   # while an app runs"
    exit 0
fi

# --- build framework-res and collect it under both names ----------------------
log "Soong build: framework-res"
BUILD_LOG="$FW_OUT/fw_res_build.log"
(
    cd "$AOSP" || exit 1
    set +e
    source build/envsetup.sh >/dev/null 2>&1
    lunch "$LUNCH_TARGET" >/dev/null 2>&1 || { echo "### lunch FAILED"; exit 1; }
    # The Soong env must stay identical across build scripts: the shared
    # definition (R-068) also keeps the partial-sync switches unset (R-003).
    source "$ADAPTER/build/inner/aosp_soong_env.sh" || { echo "### aosp_soong_env.sh missing"; exit 1; }
    aosp_soong_env
    m -j"$JOBS" framework-res
) 2>&1 | tee "$BUILD_LOG" || fail "framework-res build failed; refusing to collect stale output (see $BUILD_LOG)"

# Source the UNSIGNED aapt2-link output (package-res.apk), NOT Soong's signed
# framework-res.apk, and sign it here (sign_fw_res.sh, R-ADP-062).  Why not
# Soong's (2026-08-17):
#   1. (history) The device loaded framework-res.apk unsigned until R-ADP-062;
#      package-res.apk is the same archive minus the signature, and the signing
#      step below adds only that (checked entry by entry).
#   2. The partial AOSP sync lacks tools/apksig, so `m framework-res` fails to
#      build the signapk host tool and never (re)produces framework-res.apk.
#      Finding "framework-res.apk" then silently picks up a STALE signed
#      intermediate from an earlier build, masking the failure (this hid a
#      status_bar_height change for a full cycle).  package-res.apk is the fresh
#      aapt2 link output that always reflects the current sources.
SRC=$(find "$AOSP/out/soong/.intermediates/frameworks/base/core/res/framework-res" \
        -name "package-res.apk" -type f 2>/dev/null | grep -v "unstripped" | sort | head -1)
[ -n "$SRC" ] || fail "package-res.apk not produced (see $BUILD_LOG)"

DST="$FW_OUT/framework-res-package.jar"
bash "$(dirname "${BASH_SOURCE[0]}")/sign_fw_res.sh" "$SRC" "$DST.signed" ${SIGN_KEY:+"$SIGN_KEY"} \
    || fail "signing framework-res failed (see above); nothing collected"
if [ -f "$DST" ]; then
    old_md5=$(md5sum "$DST" | awk '{print $1}')
    new_md5=$(md5sum "$DST.signed" | awk '{print $1}')
    [ "$old_md5" != "$new_md5" ] && log "NOTE md5 $old_md5 -> $new_md5 (framework-res.apk changed)"
fi
mv -f "$DST.signed" "$DST" || fail "mv failed"
fw_publish res "$DST" 2>/dev/null || true
log "  framework-res-package.jar  $(stat -c%s "$DST") bytes  <- $SRC"
log "  (deployed to the device as framework-res.apk — a real file, never a symlink)"
log "done"
