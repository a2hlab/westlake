#!/bin/bash
# ============================================================================
# compile_art.sh — build the ART closure group (direction 2, arm64)
# ============================================================================
#
# Builds libart/libartbase/libdexfile/libjavacore/... with AOSP Soong.  The
# module list is NOT kept here: build/build_aosp_lib.sh owns GROUP_ART and
# passes it in via --modules=, so there is exactly one copy of it in the tree.
#
# This script owns the group's repo-project preflight (see compile_graphics.sh
# for the rationale).  Two extra facts specific to this group:
#   - the OH-platform art patches (src/aosp_patches/art/**) are applied by
#     restore_after_sync.sh, not here; patch presence is not preflighted because
#     an unpatched tree still BUILDS — it fails at runtime on device instead.
#   - RB/GC coherence with host dex2oat is enforced by the product config plus
#     the engine's (soong_common.sh) post-build `nm` check on libart (read-barrier off on device and host).
#
# Called by build_aosp_lib.sh (or directly with BUILD_INNER_INVOKED=1 for debug).
#
# Usage:
#   compile_art.sh --modules="..." [-jN] [--dry-run] [--no-collect]
#   compile_art.sh --preflight-only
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

log()  { echo "[art] $*"; }
fail() { echo "[art] FATAL: $*" >&2; exit 1; }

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
# All present 2026-08-04.
# ----------------------------------------------------------------------------
REQUIRED_PROJECTS="
art|libart, libart-compiler, libartbase, libdexfile, libprofile, libelffile, libsigchain, libnativeloader, libnativebridge, libartpalette
external/vixl|libvixl (libart-compiler backend)
libnativehelper|libnativehelper
libcore|libjavacore, libopenjdk, libopenjdkjvm, libandroidio (ojluni native)
external/icu|libicuuc/libicui18n reached via libjavacore
external/lzma|liblzma (libdexfile/libelffile dependency)
system/libziparchive|libziparchive (libart dependency)
external/zlib|zlib (libziparchive dependency)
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
[ -n "$MODULES" ] || fail "--modules is required (build_aosp_lib.sh owns GROUP_ART and passes it in)"

# Build itself happens in build_aosp_lib.sh (engine merged there per user
# decision 2026-08-04; soong_common.sh retired).  This script is the group's
# repo-project preflight only — reaching this line means preflight passed but
# the caller forgot --preflight-only; succeed as a no-op for compatibility.
log "NOTE: build happens in build_aosp_lib.sh; this wrapper is preflight-only"
exit 0
