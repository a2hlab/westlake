#!/bin/bash
# ============================================================================
# compile_spawn.sh — build the zygote spawn-closure group (direction 2, arm64)
# ============================================================================
#
# The spawn group is the transitive DT_NEEDED closure of out/zygote-x/zygote
# MINUS what the other groups (bionic/core/art/graphics/crypto/runtime) already
# collect: the binder/hidl/media/gui chain that app_process links (libbinder,
# libhidlbase, libwilhelm and everything they drag in — 179 modules, measured
# by BFS over readelf -d on 2026-08-05; zygote_x_design_v3.html).  The module
# list is NOT kept here: build/build_aosp_lib.sh owns GROUP_SPAWN and passes it
# in via --modules=, so there is exactly one copy of it in the tree.
#
# Like the art group this builds via --intermediates: many members are
# apex/sdk-scoped and have no platform install path.  Real-variant rule:
# unsuffixed android_arm64_armv8-a_shared, else _shared_cfi (cfi-enabled modules
# such as libmedia/libstagefright have no unsuffixed variant).  Numbered or
# "current" variants (_shared_1, _shared_current) are API STUBS and must never
# ship — see resolve_intermediate in build_aosp_lib.sh.
#
# Several members (libEGL/libGLESv*/libvulkan/media HALs) are placeholders for
# later OH integration stages (Mali 收编 / shim, impl plan stages 4-5); the first zygote-x
# stage only needs them present so the Bionic linker can complete the load — no
# rendering happens before the later zygote-x stages.
# 2026-11-04: libselinux / libEGL / libGLESv2 moved to the base group
# (compile_base.sh), which builds before oh-kit.
#
# Called by build_aosp_lib.sh (or directly with BUILD_INNER_INVOKED=1 for debug).
#
# Usage:
#   compile_spawn.sh --modules="..." [-jN] [--dry-run] [--no-collect]
#   compile_spawn.sh --preflight-only
# Output: $HOME/adapter/out/aosp_lib/spawn/  (engine lives in build_aosp_lib.sh)
# ============================================================================

set -e
if [ "${BUILD_INNER_INVOKED:-0}" != "1" ]; then
    echo "ERROR: run via build/build_aosp_lib.sh" >&2
    echo "       (debug escape: BUILD_INNER_INVOKED=1 bash $(basename "$0"))" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"

log()  { echo "[spawn] $*"; }
fail() { echo "[spawn] FATAL: $*" >&2; exit 1; }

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
# Repo projects this group needs.  Derived from the closure BFS intermediates
# paths (2026-08-05); each line states which modules it supplies.
# ----------------------------------------------------------------------------
REQUIRED_PROJECTS="
frameworks/native|libbinder, libgui, libui, libGLESv1_CM/libGLESv3 (libEGL/libGLESv2 moved to base), libinput, libsensor, libnativewindow, libpermission, aidl cpp libs
frameworks/av|libmedia, libstagefright*, libaudioclient*, libcodec2*, libmediadrm, libheif, libwilhelm's media chain
frameworks/wilhelm|libwilhelm (OpenSL ES, app_process shared_libs)
frameworks/libs|libnetdutils (frameworks/libs/net)
frameworks/base|libmedia_jni_utils, lib-platform-compat-native-api, libandroid_net
hardware/interfaces|android.hardware.* HIDL/AIDL interface libs
hardware/libhardware|libhardware
hardware/libhardware_legacy|libhardware_legacy
system/libhidl|libhidlbase, libhidlmemory, android.hidl.* transport libs
system/libfmq|libfmq
system/hardware|android.media.audio.common.types-V2-cpp, android.system.suspend-V1-ndk
system/media|libcamera_metadata, libaudioutils
system/memory|libmeminfo, libmemtrack, libmemunreachable, libdmabufheap, libion
system/core|libprocessgroup, libcgrouprc, libdebuggerd_client, libtombstoned_client, libsync, libusbhost, libpackagelistparser
system/netd|libnetd_client
system/incremental_delivery|libincfs, libdataloader
system/libsysprop|libPlatformProperties
system/libvintf|libvintf
system/libprocinfo|libprocinfo
system/server_configurable_flags|server_configurable_flags
packages/modules/StatsD|libstatssocket (real arm64 variant, NOT the _shared_current stub)
external/bcc|libbpf_bcc
external/libbpf|libbpf_minimal
external/dng_sdk|libdng_sdk
external/image_io|libimage_io
external/piex|libpiex
external/speex|libspeexresampler
external/pcre|libpcre2 (spawn member; libselinux moved to base)
external/protobuf|libprotobuf-cpp-lite
external/pdfium|libpdfium
external/zlib|libz
external/lzma|liblzma
external/icu|libicu, libandroidicu
external/perfetto|heapprofd_client_api
art|libnativebridge_lazy, libnativeloader_lazy
bionic|libdl_android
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
[ -n "$MODULES" ] || fail "--modules is required (build_aosp_lib.sh owns GROUP_SPAWN and passes it in)"

# Build itself happens in build_aosp_lib.sh (engine merged there per user
# decision 2026-08-04).  This script is the group's repo-project preflight
# only — reaching this line means preflight passed but the caller forgot
# --preflight-only; succeed as a no-op for compatibility.
log "NOTE: build happens in build_aosp_lib.sh; this wrapper is preflight-only"
exit 0
