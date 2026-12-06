#!/bin/bash
# ============================================================================
# compile_base.sh — build the base group (direction 2, arm64)
# ============================================================================
#
# The base group holds the AOSP libraries that oh-kit LINKS AGAINST and that do
# not themselves depend on oh-kit: libselinux (compile_oh_kit_appsec.sh) and
# libEGL / libGLESv2 (src/framework/oh-kit/native_image/module.manifest).  Split out
# of spawn on 2026-11-04 to break the appsec <-> spawn cycle; see GROUP_BASE in
# build/build_aosp_lib.sh, which owns the module list and passes it in via
# --modules=, so there is exactly one copy of it in the tree.
#
# Build order: base -> build/build_oh_kit.sh -> runtime -> spawn / ndk.
# Built via --intermediates, same real-variant rule as spawn (these three were
# collected from spawn before the split, so the artifact source is unchanged).
#
# Called by build_aosp_lib.sh (or directly with BUILD_INNER_INVOKED=1 for debug).
#
# Usage:
#   compile_base.sh --modules="..." [-jN] [--dry-run] [--no-collect]
#   compile_base.sh --preflight-only
# Output: $HOME/adapter/out/aosp_lib/base/  (engine lives in build_aosp_lib.sh)
# ============================================================================

set -e
if [ "${BUILD_INNER_INVOKED:-0}" != "1" ]; then
    echo "ERROR: run via build/build_aosp_lib.sh" >&2
    echo "       (debug escape: BUILD_INNER_INVOKED=1 bash $(basename "$0"))" >&2
    exit 2
fi

AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
log()  { echo "[base] $*"; }
fail() { echo "[base] FATAL: $*" >&2; exit 1; }

MODULES=""
PREFLIGHT_ONLY=0
while [ $# -gt 0 ]; do
    case "$1" in
        --modules=*)      MODULES="${1#*=}" ;;
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        --dry-run|--no-collect|-j*) ;;
        *) fail "unknown arg: $1" ;;
    esac
    shift
done

REQUIRED_PROJECTS="
external/selinux|libselinux
external/pcre|libpcre2 (libselinux dependency)
frameworks/native|libEGL, libGLESv2 (opengl/libs)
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
[ -n "$MISSING" ] && fail "missing repo project(s):$MISSING — run inner/fetch_missing_aosp_projects.sh"
log "preflight OK — all required projects present"

[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping before build"; exit 0; }
[ -n "$MODULES" ] || fail "--modules is required (build_aosp_lib.sh owns GROUP_BASE and passes it in)"
log "NOTE: build happens in build_aosp_lib.sh; this wrapper is preflight-only"
exit 0
