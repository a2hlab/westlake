#!/bin/bash
# ============================================================================
# compile_oh_kit_vsync.sh — impl plan 6.4 (vsync client): liboh_kit_vsync.so
# (Direction 2 / Bionic. Template: compile_oh_kit_netconn.sh / shim_env.sh.)
#
# Contents (client half ONLY):
#   VSyncReceiver          — the frame clock face (Init / RequestNextVSync /
#                            GetVSyncPeriod), socketpair fd + EventHandler
#   VSyncCallBackListener  — reads the vsync socket, invokes FrameCallback
#   VSyncConnectionProxy   — IPC proxy to RenderService's VSyncConnection
#
# NOT compiled (server half, lives in RenderService): vsync_distributor,
# vsync_generator, vsync_controller, vsync_sampler, vsync_connection_stub,
# vsync_system_ability_listener.
# dvsync_lib_manager IS compiled (a first-link-pass addition, see SRCS): at
# run time it dlopen's OH's optional dvsync .z.so, which fails on this device
# ("Failed to load library libdvsync.z.so"; impact not yet assessed).
#
# Consumer: the AOSP DisplayEventReceiver JNI override.  Device evidence
# 2026-08-07: AOSP's nativeInit builds a SurfaceFlinger DisplayEventDispatcher
# and blocks forever (three watchdog samples, identical frame, state RUNNABLE)
# until AMS kills the app with APP_FREEZE / LIFECYCLE_TIMEOUT.  The OH frame
# clock replaces it — real hardware vsync, not a local timer.
#
# The IVSyncConnection itself comes from RenderService via the route-C
# transaction CREATE_VSYNC_CONNECTION (code 0x14, wire: interface token +
# name + VSyncIConnectionToken remote object + id + windowNodeId); the token
# proxy's BrokerDelegator is already exported by liboh_kit_rs.so.
#
# Source:   src/framework/oh-kit/vsync/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_vsync.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=vsync).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/vsync"
STAGING="$SHIM_OUT/src-vsync"
OBJDIR="$SHIM_OUT/obj-vsync"
OUT_SO="$SHIM_OUT/liboh_kit_vsync.so"
SONAME="liboh_kit_vsync.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_ipc.so liboh_kit_samgr.so \
           liboh_kit_eventhandler.so liboh_kit_begetutil.so liboh_kit_accesstoken.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build earlier roster targets first"; exit 1; }
done
AT_STG="$SHIM_OUT/src-accesstoken"
[ -d "$AT_STG" ] || { log_error "src-accesstoken staging missing — accesstoken must be staged before vsync"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

G2="$STAGING/foundation/graphic/graphic_2d"
VS="$G2/rosen/modules/composer/vsync"

SRCS=(
    "$VS/src/vsync_receiver.cpp"
    "$VS/src/vsync_callback_listener.cpp"
    "$VS/src/vsync_connection_proxy.cpp"
    # the vsync socketpair carrier (receiver reads the client end)
    "$G2/utils/socketpair/src/local_socketpair.cpp"
    # dvsync (SetTouchEvent delay hook) + bytrace + the frame_aware_sched
    # client — all three are link-evidence additions from the first link pass.
    "$VS/src/dvsync_lib_manager.cpp"
    "$G2/utils/scoped_bytrace/src/scoped_bytrace.cpp"
    # frame_report / frame_ui_intf NOT compiled: RsFrameReport hard-links
    # OHOS::RME::FrameUiIntf, whose impl drags the frame_aware_sched engine
    # (frame_msg_mgr ...).  patch 0002 removes the two telemetry call sites in
    # vsync_receiver.cpp instead — they are scheduler hints, not frame delivery.
    # ressched_event_listener.cpp deliberately NOT compiled: its only consumer
    # is vsync_system_ability_listener.cpp (server half, out of scope), and it
    # pulls ffrt_inner.h.  Grep-verified: the three client TUs never name it.
)

MOD_INC=(
    -I"$VS/include"
    -I"$G2/interfaces/inner_api/composer"
    -I"$G2/interfaces/inner_api/common"
    -I"$G2/utils/log"
    # accesstoken (vsync_receiver checks the caller's token type)
    -I"$AT_STG/base/security/access_token/interfaces/innerkits/accesstoken/include"
    # sandbox_utils.h (GetRealPid) — same upstream file the surface kit already
    # carries; referenced, not copied, so the two cannot drift.
    -I"$ADAPTER_ROOT/src/framework/oh-kit/surface/pristine/foundation/graphic/graphic_surface/sandbox"
    # sibling shim exported headers
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc/interfaces/innerkits/ipc_core/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc/utils/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/base/hiviewdfx/hitrace/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/base/hiviewdfx/hitrace/interfaces/native/innerkits/include/hitrace_meter"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/base/hiviewdfx/hitrace/interfaces/native/innerkits/include/hitrace"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/common/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/interfaces/inner_api"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/frameworks/eventhandler/include"
)
while IFS= read -r d; do MOD_INC+=(-I"$d"); done < <(
    find "$G2" "$STAGING/foundation/resourceschedule" -type f -name '*.h' -printf '%h\n' 2>/dev/null | sort -u
)

MOD_DEFS=(
    -DAPP_USE_ARM
    -DROSEN_OHOS
    # vsync_receiver.h defines TWO VSyncReceiver classes: the real one
    # (RefBase, :138) under __OHOS__ and a cross-platform stub (:298) without
    # it.  Without this define the .cpp's out-of-line definitions match no
    # declaration.  The device libvsync build defines it; mirror that.
    -D__OHOS__
)

VS_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    VS_CXX_BASE+=("$f")
done

VS_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
VS_CXXFLAGS=( "${VS_CXX_BASE[@]}"      "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" VS_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" VS_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_begetutil -loh_kit_ipc -loh_kit_samgr \
    -loh_kit_eventhandler -loh_kit_accesstoken
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_vsync.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
