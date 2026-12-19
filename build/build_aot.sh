#!/bin/bash
# ============================================================================
# build_aot.sh — offline AOT (dexopt) for every APK this project ships
# ============================================================================
#
# WHAT IT IS
#   The top-level entry for inner/aot_precompile_apk.sh.  That helper compiles
#   ONE apk; this file owns the LIST of apks that need compiling, so a clean
#   tree can rebuild every odex with one command instead of someone
#   remembering the argument set for each app.
#
# WHY OFFLINE AOT IS NEEDED AT ALL
#   On a real Android device installd (A14: ART Services / artd) runs dex2oat at
#   install time and drops the result in <apk_dir>/oat/<isa>/base.odex — a path
#   ART derives itself (OatFileAssistant::DexLocationToOdexFilename).  This
#   project has neither half: dex2oat is a host-only artifact and is refused on
#   device (apk_installer.cpp:912), and the installer's own dexopt writes beside
#   its own copy of the APK rather than the BMS copy ART loads
#   (apk_installer.cpp:194-200).  Without an odex, ART inflates the APK's dex
#   entries from the zip ON THE MAIN THREAD inside handleBindApplication —
#   measured >= 7.4 s for 今日头条, which overruns the AMS lifecycle window and
#   ends in APP_FREEZE.
#
# ORDERING — THIS RUNS LAST, AND AGAIN AFTER EVERY BOOT IMAGE REBUILD
#   An OAT file is bound to ISA + ART version + boot image checksum + BCP
#   checksums + compiler options.  The header carries kBootClassPathChecksums
#   and ART validates it on load, so:
#     * this must run AFTER build_aosp_fwk.sh (BCP jars + boot image) — it reads
#       both, and inner/aot_precompile_apk.sh fails loudly if either is missing;
#     * any later build_boot_image.sh run invalidates EVERY odex produced here.
#   A stale odex is not an error on device: ART silently ignores it and runs
#   from the APK, so the only symptom is the app being slow again.
#
#   For the same reason restore_after_sync.sh only PRINTS this entry rather than
#   invoking it: it cannot run from a freshly synced tree, and running it at the
#   wrong point produces artefacts that look fine and are already dead.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (needs $AOSP_ROOT/out/host/linux-x86/bin/dex2oat64).
# Output:       out/aot/<pkg>/oat/<isa>/base.{odex,vdex}
# Deploy:       deploy/deploy_update.sh [AOT] section (never by hand — it also
#               does the mandatory chmod/chcon; a pushed file does not inherit
#               the data_app_el1_file label and ART then cannot read it).
#
# Usage:
#   bash build/build_aot.sh                 # every app in the table below
#   bash build/build_aot.sh --app=<pkg>     # just one
#   bash build/build_aot.sh --list
# ============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ADAPTER_ROOT="${ADAPTER_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
export BUILD_INNER_INVOKED=1

log()  { echo "[aot] $*"; }
fail() { echo "[aot] FATAL: $*" >&2; exit 1; }

# ----------------------------------------------------------------------------
# The app table: <pkg>|<host apk, relative to ADAPTER_ROOT>|<device dex-location>
#
# The device dex-location is the path ART will record and later match against —
# it must be the BMS copy under /data/app/el1/bundle/public/, NOT the installer
# staging copy.  Getting it wrong produces an odex ART quietly refuses.
# ----------------------------------------------------------------------------
APPS=(
    "com.ss.android.article.news|out/app/toutiao_17.6.0.apk|/data/app/el1/bundle/public/com.ss.android.article.news/android/base.apk"
)

FILTER="speed"
ISA="arm"
ONLY_APP=""
for arg in "$@"; do
    case "$arg" in
        --app=*)    ONLY_APP="${arg#*=}" ;;
        --filter=*) FILTER="${arg#*=}" ;;
        --isa=*)    ISA="${arg#*=}" ;;
        --list)     for e in "${APPS[@]}"; do echo "  ${e%%|*}"; done; exit 0 ;;
        *) fail "unknown arg: $arg" ;;
    esac
done

HELPER="$SCRIPT_DIR/inner/aot_precompile_apk.sh"
[ -f "$HELPER" ] || fail "helper not found: $HELPER"

built=0
for entry in "${APPS[@]}"; do
    pkg="${entry%%|*}"
    rest="${entry#*|}"
    apk_rel="${rest%%|*}"
    dexloc="${rest#*|}"
    [ -n "$ONLY_APP" ] && [ "$ONLY_APP" != "$pkg" ] && continue

    apk="$ADAPTER_ROOT/$apk_rel"
    # A missing APK is fatal, not a skip: silently producing no odex is the
    # exact failure this script exists to prevent (the device would keep
    # running from the zip and nobody would see an error).
    [ -f "$apk" ] || fail "apk not found for $pkg: $apk"

    log "compiling $pkg (filter=$FILTER, isa=$ISA)"
    bash "$HELPER" --apk="$apk" --dex-location="$dexloc" --filter="$FILTER" --isa="$ISA"

    out="$ADAPTER_ROOT/out/aot/$pkg/oat/$ISA"
    [ -f "$out/base.odex" ] && [ -f "$out/base.vdex" ] \
        || fail "$pkg: expected base.odex + base.vdex under $out"
    built=$((built + 1))
done

[ "$built" -gt 0 ] || fail "no app matched${ONLY_APP:+ --app=$ONLY_APP}"

log "DONE: $built app(s) compiled -> out/aot/<pkg>/oat/$ISA/"
log "Deploy with: bash deploy/deploy_update.sh --only-files=base.odex,base.vdex"
log "Re-run this script after ANY build_boot_image.sh — stale odex is ignored silently."
