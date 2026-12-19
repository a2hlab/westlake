#!/bin/bash
# ============================================================================
# compile_oh_kit_selftest.sh — stage 5 device-acceptance test binary
# (Direction 2 / Bionic. Not a shim library: a dynamic EXECUTABLE that loads
#  the liboh_kit_* chain: a dynamic executable exercises the Bionic linker
#  loading the shim family, which a static binary cannot.)
#
# Source:  src/framework/oh-kit/test/ohkit_selftest.cpp
# Output:  out/oh-kit/ohkit_selftest   (NOT deployed to system partitions;
#          the DAYU200-era runner deploy/run_ohkit_selftest.sh was retired
#          2026-11-13; a DAYU600 run method is not defined yet)
# PT_INTERP is set to /data/local/tmp/d2shim/linker64 — the runner ships the
# Bionic runtime set (linker/libc/libm/libdl/libc++) into the same dir, so the
# whole test is self-contained under /data/local/tmp (zero boot risk).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

SRC="$ADAPTER_ROOT/src/framework/oh-kit/test/ohkit_selftest.cpp"
OBJDIR="$SHIM_OUT/obj-selftest"
OUT_BIN="$SHIM_OUT/ohkit_selftest"
DEV_DIR="/data/local/tmp/d2shim"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$OBJDIR" "$OUT_BIN" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_begetutil.so liboh_kit_ipc.so liboh_kit_samgr.so liboh_kit_imf.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build stage 5.x first"; exit 1; }
done

# crt objects for a dynamic executable (inner/oh-kit/exe_crt.sh: which build step produces them, T177)
source "$SCRIPT_DIR/exe_crt.sh"
exe_crt_check || { log_error "oh-kit selftest: executable crt objects missing (see above)"; exit 1; }
CRTBEGIN_DYN="$SHIM_CRTBEGIN_DYN"
CRTEND_EXE="$SHIM_CRTEND_EXE"

IPCM="$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc"
SAMGRM="$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr"
HITR="$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/base/hiviewdfx/hitrace"

MOD_INC=(
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$IPCM/interfaces/innerkits/ipc_core/include"
    -I"$IPCM/utils/include"
    -I"$SAMGRM/interfaces/innerkits/samgr_proxy/include"
    -I"$SAMGRM/interfaces/innerkits/dynamic_cache/include"
    -I"$SAMGRM/interfaces/innerkits/common/include"
    -I"$SAMGRM/utils/native/include"
    -I"$HITR/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/third_party/json/include"
)

# ---- rs route-C sections ([rs-c1..c4], 2026-08-06): the selftest TU compiles
# ---- against the rs + surface module headers. INC list is the rs manifest's
# ---- SHIM_INC_TREES/DIRS translated to pristine paths; the two staging dirs
# ---- (skia_compat) come from the rs module's ECS staging — build rs BEFORE
# ---- selftest (build_oh_kit.sh --target=rs first; the default ALL_TARGETS
# ---- order lists selftest earlier, so an all-target run needs a second
# ---- selftest pass — acceptable for a hand-run acceptance binary).
# STAGING, not pristine: the selftest must see the PATCHED headers (e.g. rs
# 0010 removed a static-inline decode registrar, 0020 hoisted the carrier
# construction face to public) - pristine headers would re-emit trimmed
# symbols or fail access checks. Staging dirs exist after the module builds.
RSM="$SHIM_OUT/src-rs"
WMM="$SHIM_OUT/src-wm"
SFM="$SHIM_OUT/src-surface"
G2="$RSM/foundation/graphic/graphic_2d/rosen/modules"
RS_INC=(
    -I"$G2/render_service_client/core"
    -I"$G2/render_service_base/include"
    -I"$G2"
    -I"$G2/render_service_base/src"
    -I"$G2/2d_graphics/include"
    -I"$G2/2d_graphics/src"
    -I"$G2/2d_graphics/src/drawing/engine_adapter"
    -I"$G2/composer/vsync/include"
    -I"$G2/render_service_profiler"
    -I"$RSM/foundation/graphic/graphic_2d/utils/log"
    -I"$RSM/foundation/graphic/graphic_2d/frameworks/text/interface/export/rosen_text"
    -I"$RSM/foundation/graphic/graphic_surface/sandbox"
    -I"$RSM/foundation/multimedia/image_framework/interfaces/innerkits/include"
    -I"$RSM/foundation/resourceschedule/memmgr/interface/innerkits/include"
    -I"$RSM/foundation/resourceschedule/memmgr/services/memmgrservice/include/memory_level_manager"
    -I"$RSM/foundation/deviceprofile/device_info_manager/common/include/utils"
    -I"$RSM/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include"
    -I"$RSM/base/hiviewdfx/hicollie/interfaces/native/innerkits/include"
    -I"$RSM/foundation/graphic/graphic_2d/utils/color_manager/export"
    -I"$WMM/foundation/graphic/graphic_surface/surface/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc/ipc/native/src/core/framework/include"
    -I"$WMM/foundation/graphic/graphic_surface/interfaces/inner_api/surface_hdrs"
    -I"$WMM/foundation/graphic/graphic_surface/interfaces/inner_api/utils"
    -I"$WMM/foundation/graphic/graphic_surface/interfaces/inner_api/buffer_handle"
    -I"$WMM/foundation/graphic/graphic_2d/interfaces/inner_api/common"
    -I"$WMM/foundation/graphic/graphic_2d/interfaces/inner_api/composer"
    -I"$SFM/foundation/graphic/graphic_surface/interfaces/inner_api/surface"
    -I"$WMM/third_party/skia/m133"
    -I"$WMM/third_party/skia/m133/include"
    -I"$SHIM_OUT/src-rs/skia_compat/include"
    -I"$SHIM_OUT/src-rs/skia_compat"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/interfaces/inner_api"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/frameworks/eventhandler/include"
    -I"$HITR/interfaces/native/innerkits/include/hitrace"
    -I"$HITR/interfaces/native/innerkits/include/hitrace_meter"
    # [audio] backend inner_api (oh-kit audio_policy / audio_renderer)
    -I"$ADAPTER_ROOT/src/framework/oh-kit/audio_renderer/pristine/foundation/multimedia/audio_framework/interfaces/inner_api/native/audiorenderer/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/audio_policy/pristine/foundation/multimedia/audio_framework/interfaces/inner_api/native/audiocommon/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/audio_policy/pristine/foundation/multimedia/audio_framework/interfaces/inner_api/native/audiomanager/include"
    # [imf] OH IMF client inner_api (oh-kit imf, design input_method_adapter_design_v3)
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/base/inputmethod/imf/interfaces/inner_api/inputmethod_controller/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/base/inputmethod/imf/interfaces/inner_api/inputmethod_ability/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/base/inputmethod/imf/frameworks/native/inputmethod_controller/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/base/inputmethod/imf/frameworks/native/inputmethod_ability/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/base/inputmethod/imf/frameworks/common"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/base/inputmethod/imf/common/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/base/inputmethod/imf/services/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/gen/base/inputmethod/imf/interfaces/inner_api/inputmethod_controller"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/imf/pristine/gen/base/inputmethod/imf/interfaces/inner_api/inputmethod_ability"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ability/pristine/foundation/ability/ability_base/interfaces/kits/native/want/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/mmi/pristine/foundation/multimodalinput/input/interfaces/native/innerkits/event/include"
)
# Macro set MUST equal the rs module's SHIM_DEFINES: rs header #ifdefs are
# layout-visible, and this TU shares types with liboh_kit_rs.so (ODR).
RS_DEFS=(-DUSE_M133_SKIA -D__OHOS__ -DROSEN_OHOS
    -DACE_ENABLE_GL -DRS_ENABLE_GL -DRS_ENABLE_GPU -DRS_ENABLE_EGLIMAGE
    -DRS_ENABLE_EGLQUERYSURFACE -DRS_ENABLE_PARALLEL -DRS_ENABLE_PREFETCH)

# C-5 property wire encoder (our own code, src/framework/app-bridge/core/jni) -
# compiled into the selftest binary; the adapter bridge picks up the same
# file in its own source set when the WM module lands (6.3).
RS_INC+=( -I"$ADAPTER_ROOT/src/framework/app-bridge/core/jni" )

SELFTEST_CXXFLAGS=( "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_INC[@]}" "${RS_INC[@]}" "${RS_DEFS[@]}" )
shim_compile_one "$SRC" "$OBJDIR" SELFTEST_CXXFLAGS
shim_compile_one "$ADAPTER_ROOT/src/framework/app-bridge/core/jni/rs_property_wire.cpp" "$OBJDIR" SELFTEST_CXXFLAGS

# Link only the objects of this run's source set (shim_objs_for, shim_env.sh).
SELFTEST_OBJS=()
shim_objs_for "$OBJDIR" SELFTEST_OBJS || exit 1
log_info "selftest: link ohkit_selftest (PT_INTERP=$DEV_DIR/linker64)"
"$SHIM_CXX" "${SHIM_ARCHFLAGS[@]}" -nostdlib \
    -Wl,--dynamic-linker="$DEV_DIR/linker64" \
    -Wl,--no-undefined -Wl,-z,defs \
    -Wl,--gc-sections -Wl,--hash-style=both \
    -Wl,--enable-new-dtags -Wl,-rpath,'$ORIGIN' \
    "$CRTBEGIN_DYN" \
    "${SELFTEST_OBJS[@]}" \
    -L"$SHIM_OUT" -L"$SHIM_BIONIC_LIBS" \
    -loh_kit_utils -loh_kit_begetutil -loh_kit_hilog -loh_kit_ipc -loh_kit_samgr \
    -loh_kit_rs -loh_kit_surface \
    -loh_kit_audio_renderer -loh_kit_audio_policy \
    -loh_kit_imf -loh_kit_mmi -loh_kit_ability -loh_kit_eventhandler \
    -lc -lm -ldl -lc++ \
    "$SHIM_BUILTINS" ${SHIM_UNWIND:+"$SHIM_UNWIND"} \
    "$CRTEND_EXE" \
    -o "$OUT_BIN"
"$SHIM_STRIP" --strip-unneeded "$OUT_BIN"

"$SHIM_READELF" -l "$OUT_BIN" | grep -A1 INTERP | tail -1
log_ok "ohkit_selftest: $(ls -l "$OUT_BIN" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_BIN" | cut -c1-32)"
