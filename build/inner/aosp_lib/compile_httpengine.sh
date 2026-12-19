#!/bin/bash
# ============================================================================
# compile_httpengine.sh — HttpEngine (Cronet) native group (direction 2, arm64)
# ============================================================================
#
# Group wrapper for build_aosp_lib.sh (--preflight-only).  The group's .so are
# built and collected by the engine in build_aosp_lib.sh, which owns the
# module list (GROUP_HTTPENGINE) and the module -> file-name map (MODULE_STEM):
#   stable_cronet_libcrypto                        -> libcrypto_httpengine.so
#   stable_cronet_components_cronet_android_cronet -> libhttpengine.so
#
# Why the group exists (2026-11-09): AOSP 17 ZygoteInit.preload() calls
# HttpEngine.preload() behind the read-only aconfig flag
# android.net.http.preload_httpengine_in_zygote (ENABLED in this release).
# It loads libhttpengine.so and catches only NoSuchMethodError, so without the
# library zygote dies in preload with UnsatisfiedLinkError and no Android app
# can start.  On a real device the library ships in the Tethering APEX.
#
# Why "stable": external/cronet/Android.bp picks the Java side with
# release_flag("RELEASE_ENABLE_TOT_CRONET"), unset for this product, so the
# framework carries stable_cronet_java; the JNI library must match it.
#
# Usage:
#   compile_httpengine.sh --preflight-only
# Output: $HOME/adapter/out/aosp_lib/httpengine/  (engine lives in build_aosp_lib.sh)
# ============================================================================

set -e
if [ "${BUILD_INNER_INVOKED:-0}" != "1" ]; then
    echo "ERROR: run via build/build_aosp_lib.sh" >&2
    echo "       (debug escape: BUILD_INNER_INVOKED=1 bash $(basename "$0"))" >&2
    exit 2
fi

AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"

log()  { echo "[httpengine] $*"; }
fail() { echo "[httpengine] FATAL: $*" >&2; exit 1; }

PREFLIGHT_ONLY=0
while [ $# -gt 0 ]; do
    case "$1" in
        --preflight-only) PREFLIGHT_ONLY=1 ;;
        --modules=*|--dry-run|--no-collect|-j*) ;;
        *) fail "unknown arg: $1" ;;
    esac
    shift
done

# ----------------------------------------------------------------------------
# Repo-project files this group needs.  Each line states which module it
# supplies.  Checked as files, not just the external/cronet directory: the
# stable/ tree is what the release selects.
# ----------------------------------------------------------------------------
REQUIRED_FILES="
external/cronet/Android.bp|stable/tot selection (cronet_api / cronet_impl)
external/cronet/stable/components/cronet/android/Android.bp|stable_cronet_components_cronet_android_cronet (libhttpengine.so)
external/cronet/stable/third_party/boringssl/Android.bp|stable_cronet_libcrypto (libcrypto_httpengine.so)
"

log "preflight: repo-project files required by this group"
MISSING=""
while IFS='|' read -r f why; do
    [ -z "$f" ] && continue
    if [ ! -f "$AOSP_ROOT/$f" ]; then
        echo "  MISSING  $f   ($why)"
        MISSING="$MISSING $f"
    fi
done <<< "$REQUIRED_FILES"

if [ -n "$MISSING" ]; then
    echo "" >&2
    fail "missing:$MISSING — run inner/fetch_missing_aosp_projects.sh (see its header for the dev-machine relay when mirrors fail)"
fi
log "preflight OK — all required files present"

[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping before build"; exit 0; }

# Build itself happens in build_aosp_lib.sh; reaching this line means the
# caller forgot --preflight-only.  Succeed as a no-op, like the other wrappers.
log "NOTE: build happens in build_aosp_lib.sh; this wrapper is preflight-only"
exit 0
