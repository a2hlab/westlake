#!/bin/bash
# ============================================================================
# compile_bionic.sh — build the BIONIC runtime group (direction 2, arm64)
# ============================================================================
#
# Builds linker/libc/libm/libdl/libc++ with AOSP Soong.  The module list is NOT
# kept here: build/build_aosp_lib.sh owns GROUP_BIONIC and passes it in via
# --modules=, so there is exactly one copy of it in the tree.
#
# This script owns one thing the group list cannot express: WHICH REPO PROJECTS
# must exist before the build is even attempted (see compile_graphics.sh for
# why: ALLOW_MISSING_DEPENDENCIES turns absent projects into build-time
# "missing dependencies: <modules>" minutes in; the preflight names the project
# to fetch immediately instead).
#
# Called by build_aosp_lib.sh (or directly with BUILD_INNER_INVOKED=1 for debug).
#
# Usage:
#   compile_bionic.sh --modules="..." [-jN] [--dry-run] [--no-collect]
#   compile_bionic.sh --preflight-only
# Output: $HOME/adapter/out/aosp_lib/<group>/  (engine lives in build_aosp_lib.sh)
# ============================================================================

set -e
if [ "${BUILD_INNER_INVOKED:-0}" != "1" ]; then
    echo "ERROR: run via build/build_aosp_lib.sh" >&2
    echo "       (debug escape: BUILD_INNER_INVOKED=1 bash $(basename "$0"))" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"

log()  { echo "[bionic] $*"; }
fail() { echo "[bionic] FATAL: $*" >&2; exit 1; }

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
# Repo projects this group needs.  Each line states which module it supplies.
# All present 2026-08-04 (scudo/gwp_asan/arm-optimized-routines were fetched
# that day — see fetch_missing_aosp_projects.sh); the guard is for the next
# repo sync.  NOTE bionic/libc/versioner-dependencies contains a broken symlink
# into prebuilts/clang-tools (absent); harmless for these modules — versioner
# only runs for ndk_headers targets, which this group never builds.
# ----------------------------------------------------------------------------
REQUIRED_PROJECTS="
bionic|linker, libc, libm, libdl themselves
external/libcxx|libc++
external/libcxxabi|libc++abi (linked into libc++)
external/scudo|libscudo — libc's native allocator
external/gwp_asan|gwp_asan, gwp_asan_headers, gwp_asan_crash_handler
external/arm-optimized-routines|libarm-optimized-routines-{string,math}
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
[ -n "$MODULES" ] || fail "--modules is required (build_aosp_lib.sh owns GROUP_BIONIC and passes it in)"

# Build itself happens in build_aosp_lib.sh (engine merged there per user
# decision 2026-08-04; soong_common.sh retired).  This script is the group's
# repo-project preflight only — reaching this line means preflight passed but
# the caller forgot --preflight-only; succeed as a no-op for compatibility.
log "NOTE: build happens in build_aosp_lib.sh; this wrapper is preflight-only"
exit 0
