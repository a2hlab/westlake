#!/bin/bash
# ============================================================================
# compile_android_runtime.sh — build libandroid_runtime (direction 2, arm64)
# ============================================================================
#
# libandroid_runtime is the JNI layer of the whole framework and the first
# shared_lib of app_process, so zygote-x cannot link without it (impl plan
# stage 4.2, "预加载 native 全集原生编译").  It is deliberately its own entry
# rather than a member of GROUP_GRAPHICS: its prerequisite set is twice the size
# of that group's and is dominated by projects nothing else here needs (pdfium,
# tensorflow headers, textclassifier).
#
# WHY THE PREFLIGHT EXISTS: a never-synced project surfaces as a Soong message
# naming modules, not projects.  (Historical: on the partial AOSP 14 sync the
# retired soong_common.sh exported ALLOW_MISSING_DEPENDENCIES=true, deferring it
# to build time; the AOSP 17 tree is fully synced and no script sets it, R-003.)
# Example of the message:
#     module libandroid_runtime missing dependencies: external/skia/include/private,
#     system/media/camera/include, flatbuffer_headers, tensorflow_headers, libgif,
#     libscrypt_static, libskia, libmemtrack, libcamera_metadata, libjpeg, ...
# Measured 2026-08-04: 18 of those map to repo projects, 17 of which were absent
# from this tree — it was only ever provisioned for the musl-era build.  The
# table below is that mapping, so the failure is immediate and names what to
# fetch.
#
# Called by build_aosp_lib.sh (or directly with BUILD_INNER_INVOKED=1 for debug).
#
# The module list is NOT kept here: build/build_aosp_lib.sh owns GROUP_RUNTIME
# and passes it in via --modules=, so there is one copy of it in the tree.
#
# Usage:
#   compile_android_runtime.sh --modules="..." [-jN] [--dry-run] [--no-collect]
#   compile_android_runtime.sh --preflight-only   # check projects, build nothing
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

log()  { echo "[android_runtime] $*"; }
fail() { echo "[android_runtime] FATAL: $*" >&2; exit 1; }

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
# project | the soong module(s)/headers it supplies to libandroid_runtime
#
# Taken verbatim from what soong reported missing, then resolved to manifest
# paths (all carry groups="pdk", i.e. exactly the partial-sync filter).
# external/skia and external/libjpeg-turbo are shared with the graphics group.
# ----------------------------------------------------------------------------
REQUIRED_PROJECTS="
external/skia|libskia + external/skia/include/private
external/pdfium|libpdfium
external/tensorflow|tensorflow_headers
external/flatbuffers|flatbuffer_headers
external/libtextclassifier|libtextclassifier_hash_headers, libtextclassifier_hash_static
system/media|libcamera_metadata + camera/include + private/camera/include
external/libjpeg-turbo|libjpeg
external/giflib|libgif
external/scrypt|libscrypt_static
external/image_io|libimage_io
external/selinux|libselinux
hardware/libhardware|libhardware
hardware/libhardware_legacy|libhardware_legacy
system/memory/libmeminfo|libmeminfo + libdmabufinfo
system/memory/libmemunreachable|libmemunreachable
system/memory/libmemtrack|libmemtrack
system/libvintf|libvintf
system/server_configurable_flags|server_configurable_flags
"

log "preflight: repo projects required by libandroid_runtime"
MISSING=""
COUNT=0
while IFS='|' read -r proj why; do
    [ -z "$proj" ] && continue
    COUNT=$((COUNT+1))
    if [ ! -d "$AOSP_ROOT/$proj" ]; then
        echo "  MISSING  $proj   -> $why"
        MISSING="$MISSING $proj"
    fi
done <<< "$REQUIRED_PROJECTS"

if [ -n "$MISSING" ]; then
    echo "" >&2
    fail "$(cat <<EOF
missing repo project(s):$MISSING

All are in the AOSP manifest with groups="pdk" — filtered out of the partial
sync, so fetching them is legitimate.  Never substitute hand-written headers.
Fix:
    bash $SCRIPT_DIR/../fetch_missing_aosp_projects.sh
skia, pdfium and tensorflow are the large ones; the rest are small.  If the CN
mirrors are queued or serve broken packs, use the dev machine as a relay
exactly as that script's header documents (chmod -R u+w before scp, then
'git -C <proj> checkout -- .' on ECS), and add one line per project there so
the fix survives a repo sync.
EOF
)"
fi
log "preflight OK — all $COUNT required projects present"

[ "$PREFLIGHT_ONLY" = "1" ] && { log "--preflight-only: stopping before build"; exit 0; }
[ -n "$MODULES" ] || fail "--modules is required (build_aosp_lib.sh owns GROUP_RUNTIME and passes it in)"

# Build itself happens in build_aosp_lib.sh (engine merged there per user
# decision 2026-08-04; soong_common.sh retired).  This script is the group's
# repo-project preflight only — reaching this line means preflight passed but
# the caller forgot --preflight-only; succeed as a no-op for compatibility.
log "NOTE: build happens in build_aosp_lib.sh; this wrapper is preflight-only"
exit 0
