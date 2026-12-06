#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_aosp_fwk.sh --group=bcp" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_fw_bcp.sh — group BCP: the stock AOSP boot-classpath jars
# ============================================================================
# Deviation class 3 of doc/design/aosp_framework_adapter_design_v3.html.
#
# WHY THIS GROUP EXISTS
# ---------------------
# out/aosp_fwk/ holds 15 jars; before 2026-08-04 only five could be regenerated
# by anything in build/. These seven had NO producer at all — they were leftovers
# of some past build sitting in out/, while gen_boot_image.sh bakes every one of
# them into the boot image. A repo sync, a cleaned out/, or a fresh ECS would
# have made them unrecoverable: a direct violation of the single-command-recovery
# rule. (Same defect class as the framework.jar target fixed 2026-07-20:
# --target=core-oj.jar used to dispatch to compile_oh_adapter_framework.sh, which
# only ever produces oh-adapter-framework.jar and merely *consumes* core-oj.jar
# on its classpath.)
#
# WHICH SOONG VARIANT — measured, not assumed
# -------------------------------------------
# AOSP encodes hidden-API flags (@hide, max-target-sdk) into the dex access flags
# of every BCP jar before shipping it. That encoding is what makes runtime
# reflection behave like a real device — precisely the dimension hardened apps
# probe. In this tree the encoding DOES run (3501 hiddenapi rules in
# out/soong/build.ninja) and lands at
#   .../<apex>-bootclasspath-fragment/android_common*/hiddenapi-modular/encoded/<jar>.jar
# Measured 2026-08-04:
#   encoded available : core-oj, core-libart, apache-xml, bouncycastle, okhttp
#                       (art-bootclasspath-fragment)
#   encoded ABSENT    : core-icu4j — its apex fragment (com.android.i18n) is not
#                       analysed in this tree.
# So this script prefers the encoded jar and falls back to dex-withres-aligned,
# saying so loudly per jar. It never substitutes silently: an unencoded BCP jar
# is a behavioural difference, not a packaging detail.
#
# WHAT ENCODING DOES TO THE ARCHIVE (build/soong/java/hiddenapi.go:234-247)
# ------------------------------------------------------------------------
# The rule's last step merges the freshly encoded dex back into the ORIGINAL jar:
#   merge_zips -j -D -zipToNotStrip $tmpDir/dex.jar \
#              -stripFile "classes*.dex" -stripFile "**/*.uau" $out $tmpDir/dex.jar $in
# so every other entry survives, and exactly two things are removed: the old
# classes*.dex (replaced by the encoded ones) and **/*.uau. The .uau files are
# hidden-API annotation metadata consumed by the hiddenapi tool — AOSP strips
# them on purpose, so an encoded jar being SMALLER is correct, not a loss.
# Consequence for the check below: assert that non-dex, non-.uau entries survive;
# a naive "entry count must not drop" test would reject a correct encoded jar.
# AOSP 17 validation traces the current encoder input through Ninja, then checks
# resource names and bytes. A previously staged AOSP 14 jar is not that input.
#
# Usage (via build_aosp_fwk.sh --group=bcp):
#   compile_fw_bcp.sh [--clean] [-jN] [--modules="core-oj okhttp"] [--preflight-only]
#   compile_fw_bcp.sh --icu-only     # only (re)collect the ICU data file
# Output: $ADAPTER_ROOT/out/aosp_fwk/<module>.jar
#         $ADAPTER_ROOT/out/aosp_fwk/icu/icudt<ver>l.dat
#
# ICU data (R-043, 2026-11-05): core-icu4j's ICU must read the data file of the
# same ICU version, so this group also produces it.  In AOSP the prebuilt_etc
# module apex_icu.dat (external/icu/icu4c/source/stubdata/Android.bp) copies
# external/icu/icu4c/source/stubdata/icudt<ver>l.dat verbatim into the i18n
# APEX: /apex/com.android.i18n/etc/icu/.  Under this project's prefix that is
# /system/android/etc/icu/ (ANDROID_I18N_ROOT=/system/android, ICU_DATA set in
# zygote-x), which deploy pushes from out/aosp_fwk/icu/.  The version comes from
# icu4c's uvernum.h, never a hard-coded number; older icudt*.dat files are moved
# out of out/aosp_fwk/icu/ so a stale version can never be deployed.
# ============================================================================
set -o pipefail

AOSP="${AOSP_ROOT:-$HOME/aosp}"
ADAPTER="${ADAPTER_ROOT:-$HOME/adapter}"
# FW_OUT, not OUT_DIR: OUT_DIR is Soong's own variable.  On a host whose build
# environment exports OUT_DIR (when caller exports OUT_DIR=out), assigning
# it here re-points every `m` this script starts at this directory
# (R-INFRA-012; same fix as compile_zygote_x.sh's ZX_OUT).
FW_OUT="$(fw_out_dir bcp 2>/dev/null)"
[ -n "$FW_OUT" ] || FW_OUT="$ADAPTER/out/aosp_fwk/bcp"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 8)}"
CLEAN=0
PREFLIGHT_ONLY=0
ICU_ONLY=0

# Stock BCP jars with the .bp that defines each (verified 2026-08-04) so an
# upstream rename is traceable instead of a bare "module not found".
#   core-oj       libcore/JavaLibrary.bp:279        core-libart  libcore/JavaLibrary.bp:342
#   core-icu4j    external/icu/android_icu4j/Android.bp:129
#   okhttp        external/okhttp/Android.bp:104    bouncycastle external/bouncycastle/Android.bp:102
#   apache-xml    external/apache-xml/Android.bp:58
#
# conscrypt is deliberately NOT in this list even though it is a BCP jar
# (gen_boot_image.sh:195 bakes it in). It already has an owner:
# build/inner/aosp_native_modules.txt:35 maps conscrypt:conscrypt, so
# compile_apex_module.sh writes out/aosp_fwk/conscrypt.jar. Listing it here too
# would give one artifact two producers, and since build_aosp_fwk.sh runs this
# group before Phase A, Phase A's copy would silently win. One jar, one owner.
MODULES="core-oj core-libart core-icu4j okhttp bouncycastle apache-xml"

log()  { echo "[fw-bcp] $*"; }
fail() { echo "[fw-bcp] FATAL: $*" >&2; exit 1; }

collect_icu_data() {
    local hdr="$AOSP/external/icu/icu4c/source/common/unicode/uvernum.h"
    local ver name src dst_dir dst old_dir f
    ver=$(sed -n 's/^#define U_ICU_VERSION_MAJOR_NUM \([0-9][0-9]*\).*/\1/p' "$hdr" | head -1)
    [ -n "$ver" ] || fail "ICU: cannot read U_ICU_VERSION_MAJOR_NUM from $hdr"
    name="icudt${ver}l.dat"
    src="$AOSP/external/icu/icu4c/source/stubdata/$name"
    [ -f "$src" ] || fail "ICU: $src missing (ICU $ver data file expected there)"
    dst_dir="$ADAPTER/out/aosp_fwk/icu"
    dst="$dst_dir/$name"
    mkdir -p "$dst_dir"
    old_dir="$HOME/out_bak/aosp_fwk_icu_old_$(date +%Y%m%d)"
    for f in "$dst_dir"/icudt*.dat; do
        [ -f "$f" ] || continue
        [ "$(basename "$f")" = "$name" ] && continue
        mkdir -p "$old_dir"
        mv -f "$f" "$old_dir/"
        log "ICU: moved stale $(basename "$f") -> $old_dir/"
    done
    cp -f "$src" "$dst" || fail "ICU: cp failed"
    [ "$(md5sum < "$src")" = "$(md5sum < "$dst")" ] || fail "ICU: md5 mismatch after copy"
    log "ICU: $name ($(stat -c%s "$dst") bytes, ICU $ver) -> $dst"
}

for arg in "$@"; do
    case "$arg" in
        --clean)          CLEAN=1 ;;
        --modules=*)      MODULES="${arg#*=}" ;;
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        --icu-only)       ICU_ONLY=1 ;;
        -j*)              JOBS="${arg#-j}" ;;
        --dry-run|--no-collect) ;;   # accepted for uniformity with the lib groups
        *) fail "unknown arg: $arg" ;;
    esac
done

# --- preflight: the module definitions must exist -----------------------------
log "preflight: module definitions"
MISSING=""
for m in $MODULES; do
    if ! grep -rq "name: \"$m\"," "$AOSP"/libcore/*.bp "$AOSP"/external/*/Android.bp \
            "$AOSP"/external/*/*/Android.bp 2>/dev/null; then
        echo "  MISSING  $m (no 'name: \"$m\",' under libcore/ or external/)"
        MISSING="$MISSING $m"
    fi
done
[ -z "$MISSING" ] || fail "module(s) not defined in this tree:$MISSING — check the .bp paths in this script's header against upstream renames"
log "preflight OK"
[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping"; exit 0; }
[ "$ICU_ONLY" = "1" ] && { collect_icu_data; log "--icu-only: done"; exit 0; }

mkdir -p "$FW_OUT"
BUILD_LOG="$FW_OUT/fw_bcp_build.log"
log "modules: $MODULES"
log "lunch=$LUNCH_TARGET jobs=$JOBS clean=$CLEAN"

(
    cd "$AOSP" || exit 1
    set +e
    source build/envsetup.sh >/dev/null 2>&1
    lunch "$LUNCH_TARGET" >/dev/null 2>&1 || { echo "### lunch FAILED"; exit 1; }
    # The Soong env must stay identical across build scripts: the shared
    # definition (R-068) also keeps the partial-sync switches unset (R-003).
    source "$ADAPTER/build/inner/aosp_soong_env.sh" || { echo "### aosp_soong_env.sh missing"; exit 1; }
    aosp_soong_env
    [ "$CLEAN" = "1" ] && for m in $MODULES; do
        rm -rf "$AOSP"/out/soong/.intermediates/*/"$m" "$AOSP"/out/soong/.intermediates/*/*/"$m"
    done
    m -j"$JOBS" $MODULES
) 2>&1 | tee "$BUILD_LOG" || fail "BCP build failed; refusing to collect stale output (see $BUILD_LOG)"

# --- collect ------------------------------------------------------------------
OK=0
UNENCODED=""
FAILED=""
for m in $MODULES; do
    src=""; used=""
    # 1) hidden-API encoded (what a real device ships)
    # Production APEX only: debug/testing are separate builds, not tie-breakers.
    candidates=$(find "$AOSP/out/soong/.intermediates" -path "*hiddenapi-modular/encoded/$m.jar" \
             2>/dev/null | grep -vE '/android_common_[^/]*\.(debug|testing)/' | sort)
    count=$(printf '%s\n' "$candidates" | grep -c . || true)
    [ "$count" -le 1 ] || fail "ambiguous production encoded jar for $m: $candidates"
    cand="$candidates"
    if [ -n "$cand" ]; then src="$cand"; used="encoded"; fi
    # 2) fall back to the plain dexed jar, and record that we did
    if [ -z "$src" ]; then
        cand=$(find "$AOSP/out/soong/.intermediates" -path "*/$m/android_common*/dex-withres-aligned/$m.jar" \
                 2>/dev/null | sort | head -1)
        [ -n "$cand" ] && { src="$cand"; used="dex-withres-aligned (NOT hidden-API encoded)"; }
    fi
    if [ -z "$src" ]; then
        echo "  MISS  $m — neither an encoded nor a dex-withres-aligned jar exists"
        FAILED="$FAILED $m"
        continue
    fi

    # A BCP jar without classes.dex is accepted by cp and then rejected by ART at
    # image-build time, which is far harder to trace back to here.
    if ! unzip -l "$src" 2>/dev/null | grep -q 'classes\.dex'; then
        echo "  BAD   $m — $used variant carries no classes.dex ($src)"
        FAILED="$FAILED $m"
        continue
    fi

    dst="$FW_OUT/$m.jar"
    if [ -f "$dst" ]; then
        old=$(stat -c%s "$dst"); new=$(stat -c%s "$src")
        [ "$old" != "$new" ] && echo "  NOTE  $m size $old -> $new"
    fi
    # Compare the encoder's exact current-build input, not a staged AOSP 14 jar.
    # Resource names AND bytes must survive; dex and .uau are the only exclusions.
    if [ "$used" = "encoded" ]; then
        if ! bash "$(dirname "$0")/encoded_jar_tools.sh" check-resources "$AOSP" "$src"; then
            FAILED="$FAILED $m"
            continue
        fi
    fi
    cp -f "$src" "$dst" || fail "cp failed for $m"
    # Group dir is authoritative; fw_publish hard-links it into the flat root
    # that gen_boot_image.sh and deploy_update.sh still address by filename.
    fw_publish bcp "$dst" 2>/dev/null || true
    echo "  OK    $m.jar  $(stat -c%s "$dst") bytes  [$used]"
    case "$used" in encoded) ;; *) UNENCODED="$UNENCODED $m" ;; esac
    OK=$((OK+1))
done

echo ""
log "collected $OK/$(echo $MODULES | wc -w) into $FW_OUT"
if [ -n "$UNENCODED" ]; then
    log "WARNING — shipped WITHOUT hidden-API encoding:$UNENCODED"
    log "  Their apex bootclasspath_fragment is not analysed in this tree, so no"
    log "  encoded variant exists yet. Runtime hidden-API enforcement for classes"
    log "  in these jars therefore differs from a real device. Tracked as an open"
    log "  item in doc/design/aosp_framework_adapter_design_v3.html (deviation 3)."
fi
[ -z "$FAILED" ] || fail "no usable jar for:$FAILED (see $BUILD_LOG)"
collect_icu_data
log "done — these are boot-image inputs; rerun build_boot_image.sh after this"
