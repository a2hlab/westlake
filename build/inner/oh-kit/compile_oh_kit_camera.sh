#!/bin/bash
# ============================================================================
# compile_oh_kit_camera.sh — liboh_kit_camera.so
#
# Manifest-driven (design §2.1.2): the source set, include set, trims and
# defines live in src/framework/oh-kit/camera/module.manifest.
#
# OH camera_service (SA 3008) client face, TYPE 1: the GENERATED IDL proxies
# (mirrored from OH's out/<product>/gen -- see the module's origin.txt) plus the
# HDI camera metadata library that marshals CameraMetadata across IPC.  The OH
# camera client framework (CameraManager / CaptureSession / *Output) is NOT
# ported; the Android-side session state machine lives in our JNI instead.
# Consumer: src/framework/app-bridge/camera/jni/* in liboh_adapter_bridge.so
# (design doc/design/sub-service/camera_adapter_design_v3.html/§7).
#
# Depends on (must be built first, see build/build_oh_kit.sh order): cutils
# hilog ipc samgr surface.
#
# pristine/ is populated by build/inner/oh-kit/fetch_oh_kit_camera_pristine.sh,
# which needs ~/oh; this script never reads ~/oh.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

SHIM_BUILD_ARGS=("$@")
shim_build_from_manifest "$ADAPTER_ROOT/src/framework/oh-kit/camera"
