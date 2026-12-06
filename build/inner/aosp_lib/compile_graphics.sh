#!/bin/bash
# ============================================================================
# compile_graphics.sh — build the GRAPHICS module group (direction 2, arm64)
# ============================================================================
#
# Builds the graphics/text native set with AOSP Soong.  The module list is NOT
# kept here: build/build_aosp_lib.sh owns GROUP_GRAPHICS and passes it in via
# --modules=, so there is exactly one copy of it in the tree.
#
# This script owns one thing the group list cannot express: WHICH REPO PROJECTS
# must exist before the build is even attempted.  The Soong analysis error for
# an absent project names modules (e.g. "module libhwui missing dependencies:
# libskia, ...") rather than the project to fetch; the preflight below turns
# that into an immediate failure naming the project.  (Historical: on the
# partial AOSP 14 sync the retired soong_common.sh exported
# ALLOW_MISSING_DEPENDENCIES=true, which deferred that error to build time.
# The AOSP 17 tree is fully synced and no script sets it any more, R-003.)
#
# Called by build_aosp_lib.sh (or directly with BUILD_INNER_INVOKED=1 for debug).
#
# Usage:
#   compile_graphics.sh --modules="..." [-jN] [--dry-run] [--no-collect]
#   compile_graphics.sh --preflight-only        # check projects, build nothing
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

log()  { echo "[graphics] $*"; }
fail() { echo "[graphics] FATAL: $*" >&2; exit 1; }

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
# Repo projects this group needs.  Each line states which module it supplies, so
# a future reader can tell whether dropping a module also drops the project.
# Presence measured 2026-08-04: only the first two were absent from this tree.
# ----------------------------------------------------------------------------
REQUIRED_PROJECTS="
external/skia|libskia — the foundation of libhwui
external/libjpeg-turbo|libjpeg
frameworks/minikin|libminikin
external/freetype|libft2
external/harfbuzz_ng|libharfbuzz_ng
external/libpng|libpng
external/icu|libicuuc, libicui18n
frameworks/base|libandroidfw, libhwui (in-tree sources)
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
    fail "$(cat <<EOF
missing repo project(s):$MISSING

These are in the AOSP manifest but were filtered out of the partial sync
(groups="pdk*"), so fetching them is legitimate — never write stand-in headers.
Fix:
    bash $SCRIPT_DIR/../fetch_missing_aosp_projects.sh
If the ECS mirrors are queued or serve broken packs (see that script's header),
clone on the dev machine from https://android.googlesource.com/platform/<proj>
and scp the tree in, then add a line per project to that script so the fix
survives a repo sync.
EOF
)"
fi
log "preflight OK — all required projects present"

[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping before build"; exit 0; }
[ -n "$MODULES" ] || fail "--modules is required (build_aosp_lib.sh owns GROUP_GRAPHICS and passes it in)"

# Build itself happens in build_aosp_lib.sh (engine merged there per user
# decision 2026-08-04; soong_common.sh retired).  This script is the group's
# repo-project preflight only — reaching this line means preflight passed but
# the caller forgot --preflight-only; succeed as a no-op for compatibility.
log "NOTE: build happens in build_aosp_lib.sh; this wrapper is preflight-only"
exit 0
