#!/bin/bash
# ============================================================================
# compile_oh_camera2ndk.sh — Build Bionic arm64 libcamera2ndk.so (SA 3008)
# ============================================================================
# Compiles src/framework/app-bridge/camera/ndk/oh_camera2ndk.cpp into
# out/app-bridge/libcamera2ndk.so against oh-kit/camera, oh-kit/surface,
# oh-kit/samgr, liboh_kit_ipc.so (SONAME libipc_single.z.so), and
# liboh_adapter_bridge.so.
#
# Invoked via: bash build/build_adapter.sh --target=libcamera2ndk.so
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
source "$BUILD_DIR/config.sh"
source "$BUILD_DIR/inner/oh-kit/shim_env.sh"

CLEAN=0
for arg in "$@"; do
    case "$arg" in
        --clean) CLEAN=1 ;;
        *) log_error "compile_oh_camera2ndk: unknown arg: $arg"; exit 1 ;;
    esac
done

OUT_DIR="$ADAPTER_OUT/app-bridge"
OBJ_DIR="$OUT_DIR/obj-camera2ndk"
OUT_SO="$OUT_DIR/libcamera2ndk.so"
SRC="$ADAPTER_ROOT/src/framework/app-bridge/camera/ndk/oh_camera2ndk.cpp"
MAP="$ADAPTER_ROOT/src/framework/app-bridge/camera/ndk/libcamera2ndk.map"

[ "$CLEAN" = "1" ] && rm -rf "$OBJ_DIR" "$OUT_SO"
mkdir -p "$OBJ_DIR" "$OUT_DIR"

[ -f "$SRC" ] || { log_error "missing $SRC"; exit 1; }
[ -f "$MAP" ] || { log_error "missing $MAP"; exit 1; }
[ -f "$OUT_DIR/liboh_adapter_bridge.so" ] || {
    log_error "liboh_adapter_bridge.so missing — build --target=liboh_adapter_bridge.so first"
    exit 1
}
for k in liboh_kit_camera.so liboh_kit_surface.so liboh_kit_samgr.so liboh_kit_ipc.so liboh_kit_hilog.so liboh_kit_utils.so; do
    [ -f "$SHIM_OUT/$k" ] || { log_error "$k missing — run build_oh_kit.sh first"; exit 1; }
done

CAM_STG="$SHIM_OUT/src-camera"
CAM_FWK="$CAM_STG/foundation/multimedia/camera_framework"
SFS="$SHIM_OUT/src-surface"
IPCM="$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc"

INC_FLAGS=(
    -I"$AOSP_ROOT/frameworks/av/camera/ndk/include"
    -I"$AOSP_ROOT/frameworks/native/libs/nativewindow/include"
    -I"$AOSP_ROOT/frameworks/native/libs/nativebase/include"
    -I"$AOSP_ROOT/frameworks/native/libs/arect/include"
    -I"$AOSP_ROOT/system/media/camera/include"
    -I"$AOSP_ROOT/libnativehelper/include_jni"
    -I"$AOSP_ROOT/system/logging/liblog/include"
    -I"$ADAPTER_ROOT/src/framework/app-bridge/core/include"
    -I"$ADAPTER_ROOT/src/framework/app-bridge/core/jni"
    -I"$IPCM/interfaces/innerkits/ipc_core/include"
    -I"$IPCM/utils/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include"
    -I"$CAM_STG/drivers/interface/camera/metadata/include"
    -I"$CAM_STG/gen/drivers/interface/camera"
    -I"$CAM_STG/gen/drivers/interface"
    -I"$CAM_STG/gen/foundation/multimedia/camera_framework/services/camera_service/idls"
    -I"$CAM_STG/gen/foundation/multimedia/camera_framework/services/deferred_processing_service/idls"
    -I"$CAM_FWK/services/camera_service/binder/base/include"
    -I"$CAM_FWK/interfaces/inner_api/native/camera/include"
    -I"$CAM_FWK/interfaces/inner_api/native/camera/include/utils"
    -I"$CAM_FWK/interfaces/inner_api/native/camera/include/output"
    -I"$CAM_FWK/interfaces/inner_api/native/camera/include/input"
    -I"$CAM_FWK/interfaces/inner_api/native/camera/include/session"
    -I"$CAM_FWK/interfaces/inner_api/native/camera/include/deferred_proc_session"
    -I"$CAM_FWK/common/utils"
    -I"$CAM_FWK/interfaces/kits/native/include/camera"
    -I"$SFS/drivers/hdf_core/interfaces/inner_api/utils"
    -I"$SFS/drivers/hdf_core/interfaces/inner_api/osal/uhdf"
    -I"$SFS/drivers/hdf_core/interfaces/inner_api/hdi"
    -I"$SFS/drivers/hdf_core/interfaces/inner_api/hdi/base"
    -I"$SFS/foundation/graphic/graphic_surface/interfaces/inner_api/surface"
    -I"$SFS/foundation/graphic/graphic_surface/interfaces/inner_api/common"
    -I"$SFS/foundation/graphic/graphic_surface/interfaces/inner_api/buffer_handle"
    -I"$SFS/foundation/graphic/graphic_surface/surface/include"
)

log_info "camera2ndk: compiling oh_camera2ndk.cpp"
"$SHIM_CXX" "${SHIM_CXXFLAGS_BASE[@]}" "${INC_FLAGS[@]}" \
    -fPIC -O2 -std=c++17 -fvisibility=hidden \
    -c "$SRC" -o "$OBJ_DIR/oh_camera2ndk.o"

LIB_DIRS=(
    -L"$OUT_DIR"
    -L"$SHIM_OUT"
    -L"$SHIM_BIONIC_LIBS"
    -L"$ADAPTER_OUT/aosp_lib/core"
    -L"$ADAPTER_OUT/aosp_lib/graphics"
    -L"$ADAPTER_OUT/aosp_lib/ndk"
    -L"$ADAPTER_OUT/aosp_lib/spawn"
)

log_info "camera2ndk: linking libcamera2ndk.so"
"$SHIM_CXX" "${SHIM_ARCHFLAGS[@]}" "${SHIM_ARCH_LDFLAGS[@]}" \
    -shared -nostdlib \
    -Wl,-soname,libcamera2ndk.so \
    -Wl,--version-script="$MAP" \
    -Wl,--no-undefined -Wl,-z,defs \
    -Wl,--gc-sections -Wl,--hash-style=both \
    -Wl,--exclude-libs,libclang_rt.builtins-aarch64-android.a \
    -Wl,--exclude-libs,libunwind.a \
    -Wl,--as-needed \
    "${LIB_DIRS[@]}" \
    "$SHIM_CRTBEGIN" \
    "$OBJ_DIR/oh_camera2ndk.o" \
    -loh_kit_camera -loh_kit_surface -loh_kit_samgr -loh_kit_ipc \
    -loh_kit_hilog -loh_kit_utils -loh_adapter_bridge \
    -lcamera_metadata -lnativewindow -llog \
    -lc++ -lm -ldl -lc \
    "$SHIM_BUILTINS" ${SHIM_UNWIND:+"$SHIM_UNWIND"} \
    "$SHIM_CRTEND" \
    -o "$OUT_SO"

"$SHIM_STRIP" --strip-unneeded "$OUT_SO"

EXPORT_CNT=$("$SHIM_NM" -D --defined-only "$OUT_SO" | grep -cE ' T (ACamera|ACapture)' || true)
[ "$EXPORT_CNT" -ge 70 ] || {
    log_error "camera2ndk: expected >= 70 exported ACamera*/ACapture* symbols, got $EXPORT_CNT"
    exit 1
}

# Bionic-only DT_NEEDED closure gate (zero musl .z.so except Bionic libipc_single.z.so)
bad=0
needed=$(set -o pipefail; "$SHIM_READELF" -d "$OUT_SO" | awk '/NEEDED/{gsub(/[\[\]]/,"",$NF); print $NF}')
for n in $needed; do
    case "$n" in
        libipc_single.z.so)
            _ipc_soname=$(set -o pipefail; "$SHIM_READELF" -d "$SHIM_OUT/liboh_kit_ipc.so" | awk '/SONAME/{gsub(/[\[\]]/,"",$NF); print $NF}')
            [ "$_ipc_soname" = "libipc_single.z.so" ] || { log_error "closure: libipc_single.z.so SONAME mismatch"; bad=1; } ;;
        libc.so|libm.so|libdl.so|libc++.so|liblog.so|libcamera_metadata.so|libnativewindow.so|liboh_adapter_bridge.so) ;;
        liboh_kit_*.so) ;;
        *) log_error "closure: forbidden DT_NEEDED '$n' in libcamera2ndk.so"; bad=1 ;;
    esac
done
echo "DT_NEEDED: $needed"
[ "$bad" -eq 0 ] || exit 1
log_ok "libcamera2ndk.so: $(stat -c%s "$OUT_SO") bytes, $EXPORT_CNT ACamera* symbols, md5 $(md5sum "$OUT_SO" | awk '{print $1}')"
