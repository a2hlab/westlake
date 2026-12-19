#!/bin/bash
# ============================================================================
# compile_ndk.sh — build the NDK public-library group (direction 2, arm64)
# ============================================================================
#
# The ndk group supplies the public.libraries.txt contract's first-priority
# libraries (app_fwk_bionic_design_v3.html): libandroid + libjnigraphics,
# which ZygoteInit.preloadSharedLibraries loads unconditionally
# (ZygoteInit.java:188-196) and which NDK apps hard-depend on.  Members are
# the net gap of the two roots' transitive DT_NEEDED closure (165 modules
# measured on true variants, 2026-08-05) against what the other groups
# already collect — 12 modules.  The module list is NOT kept here:
# build/build_aosp_lib.sh owns GROUP_NDK and passes it in via --modules=.
#
# Like art/spawn this builds via --intermediates.  Real-variant rule applies
# (unsuffixed android_arm64_armv8-a_shared, else _shared_cfi; numbered/current
# variants are API stubs — see resolve_intermediate in build_aosp_lib.sh).
# The media chain under libmediandk (libstagefright etc., _shared_cfi) is
# already collected by the spawn group; closure discovery and verification
# must use the same true-variant resolution rule or those members false-report as
# missing (zygote_x_design_v3.html).
#
# The power HAL interface members (android.hardware.power@1.0~1.3 /
# power-V4-cpp / power-V4-ndk) are loadable placeholders of the same kind as
# the spawn group's EGL/HAL members — the real HAL backend belongs to the OH
# shim stages, and these leave the group when that lands.
#
# Called by build_aosp_lib.sh (or directly with BUILD_INNER_INVOKED=1 for debug).
#
# Usage:
#   compile_ndk.sh --modules="..." [-jN] [--dry-run] [--no-collect]
#   compile_ndk.sh --preflight-only
# Output: $HOME/adapter/out/aosp_lib/ndk/  (engine lives in build_aosp_lib.sh)
# ============================================================================

set -e
if [ "${BUILD_INNER_INVOKED:-0}" != "1" ]; then
    echo "ERROR: run via build/build_aosp_lib.sh" >&2
    echo "       (debug escape: BUILD_INNER_INVOKED=1 bash $(basename "$0"))" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"

log()  { echo "[ndk] $*"; }
fail() { echo "[ndk] FATAL: $*" >&2; exit 1; }

MODULES=""
PREFLIGHT_ONLY=0
FORWARD=()

while [ $# -gt 0 ]; do
    case "$1" in
        --modules=*)      MODULES="${1#*=}" ;;
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        --dry-run|--no-collect|-j*) FORWARD+=("$1") ;;
        *) fail "unknown arg: $1" ;;
    esac
    shift
done

# ----------------------------------------------------------------------------
# Repo projects this group needs.  Derived from the closure BFS + the probe
# builds of 2026-08-05; each line states which modules it supplies.
# ----------------------------------------------------------------------------
REQUIRED_PROJECTS="
frameworks/base|libandroid (native/android), libjnigraphics (native/graphics/jni)
frameworks/native|libpowermanager (services/powermanager), libactivitymanager_aidl
hardware/interfaces|android.hardware.power@1.0~1.3, power-V4-cpp, power-V4-ndk
external/libxml2|libxml2 (libandroid system_fonts fonts.xml parsing)
external/libogg|libstagefright toc generation in the media chain the install closure touches
bionic|ld-android
"

log "preflight: repo projects required by this group"
MISSING=""
while IFS='|' read -r proj why; do
    [ -z "$proj" ] && continue
    if [ ! -d "$AOSP_ROOT/$proj" ]; then
        echo "  MISSING  $proj   ($why)"
        MISSING="$MISSING $proj"
    fi
done <<< "$REQUIRED_PROJECTS"

if [ -n "$MISSING" ]; then
    echo "" >&2
    fail "missing repo project(s):$MISSING — run inner/fetch_missing_aosp_projects.sh (see its header for the dev-machine relay when mirrors fail)"
fi
log "preflight OK — all required projects present"

[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping before build"; exit 0; }
[ -n "$MODULES" ] || fail "--modules is required (build_aosp_lib.sh owns GROUP_NDK and passes it in)"

# Build itself happens in build_aosp_lib.sh (engine merged there per user
# decision 2026-08-04).  This script is the group's repo-project preflight
# only — reaching this line means preflight passed but the caller forgot
# --preflight-only; succeed as a no-op for compatibility.
log "NOTE: build happens in build_aosp_lib.sh; this wrapper is preflight-only"
exit 0
