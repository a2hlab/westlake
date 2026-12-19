#!/bin/bash
# ============================================================================
# compile_oh_kit_ipc.sh — stage 5.4: liboh_kit_ipc.so
# (Direction 2 / Bionic. Template: compile_oh_kit_cutils.sh / shim_env.sh.)
#
# Contents: OH ipc_single client — binder driver protocol, MessageParcel /
# MessageOption, IPCSkeleton, IRemoteObject/IRemoteStub/IRemoteBroker,
# DeathRecipient, binder thread pool — plus the hitracechain client (3 files,
# tls-context tracing used by hitrace_invoker.cpp) folded in, the hitrace_meter
# trace_marker writer (real port, param-gated) and the OH NDK hitrace C API
# (hitrace_meter_ndk.c: OH_HiTrace_StartTrace / FinishTrace, consumed by
# app-bridge oh_br_trace.h on every bridge entry/exit).
#
# Source list mirrors the ipc_single common_source + ipc_common targets of
# foundation/communication/ipc/BUILD.gn (measured closure of this build). Serialization TUs
# (message_parcel.cpp etc.) are byte-identical pristine — wire format
# correctness depends on it (design §6.2 rule 8).
#
# Deliberately NOT defined (dead or off configs, measured by this build):
#   FFRT_IPC_ENABLE (ffrt off; the one unguarded include is patched — see
#   patches/0001), CONFIG_IPC_SINGLE (dead config on this branch),
#   ENABLE_IPC_TRACE, ENABLE_IPC_PROXY_DFX_BACKTRACE,
#   HIVIEWDFX_HISYSEVENT_SUPPORT, FREEZE_PROCESS_ENABLED, MEMORY_USAGE_ENABLED.
# ipc_trace.cpp (lazy dlopen of hitrace_meter) is not compiled; the meter
# itself is linked in directly, see the hitrace section of SRCS.
# selinux GetSid: real procfs port from oh-kit common (getcon/freecon).
#
# Source:   src/framework/oh-kit/ipc/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_ipc.so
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

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/ipc"
STAGING="$SHIM_OUT/src-ipc"
OBJDIR="$SHIM_OUT/obj-ipc"
OUT_SO="$SHIM_OUT/liboh_kit_ipc.so"
# DT_SONAME is OH's own name, the file name stays liboh_kit_ipc.so (2026-11-10).
# The DAYU600 Mali blob carries a version requirement (.gnu.version_r) on
# "libipc_single.z.so" (MessageParcel::{Write,Read}FileDescriptor@1.0), and the
# bionic linker resolves a verneed entry by DT_SONAME string equality among the
# library's children (linker.cpp, "cannot find ... from verneed").  The island's
# libipc_single.z.so symlink to this file was not enough: glue step 5 failed
# until the loaded IPC soinfo answered to that soname.  Existing consumers keep
# DT_NEEDED liboh_kit_ipc.so and are matched by file/inode; a consumer RELINKED
# against this library records DT_NEEDED libipc_single.z.so, which no file in
# the Bionic search path is named yet -- closure checks fail loudly at build
# time (recorded in aosp_egl_compat_oh_gpu_design_v3.html).
SONAME="libipc_single.z.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_begetutil.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build its module first"; exit 1; }
done

shim_stage_module "$MOD_DIR" "$STAGING"

IPC="$STAGING/foundation/communication/ipc"
IPC_NATIVE="$IPC/ipc/native"
HITRACE="$STAGING/base/hiviewdfx/hitrace"

SRCS=(
    # --- ipc_single common_source (BUILD.gn order) ---
    "$IPC_NATIVE/src/core/dbinder/source/databus_socket_listener.cpp"
    "$IPC_NATIVE/src/core/dbinder/source/dbinder_callback_stub.cpp"
    "$IPC_NATIVE/src/core/dbinder/source/dbinder_databus_invoker.cpp"
    "$IPC_NATIVE/src/core/dbinder/source/dbinder_session_object.cpp"
    "$IPC_NATIVE/src/core/dbinder/source/dbinder_softbus_client.cpp"
    "$IPC_NATIVE/src/core/dbinder/source/dbinder_softbus_client_death_recipient.cpp"
    "$IPC_NATIVE/src/core/framework/source/binder_debug.cpp"
    "$IPC_NATIVE/src/core/framework/source/buffer_object.cpp"
    "$IPC_NATIVE/src/core/framework/source/comm_auth_info.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_file_descriptor.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_object_proxy.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_object_stub.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_payload_statistics.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_process_skeleton.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_skeleton.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_thread_pool.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_thread_skeleton.cpp"
    "$IPC_NATIVE/src/core/framework/source/ipc_workthread.cpp"
    "$IPC_NATIVE/src/core/framework/source/iremote_broker.cpp"
    "$IPC_NATIVE/src/core/framework/source/iremote_object.cpp"
    "$IPC_NATIVE/src/core/framework/source/message_option.cpp"
    "$IPC_NATIVE/src/core/framework/source/message_parcel.cpp"
    "$IPC_NATIVE/src/core/framework/source/peer_holder.cpp"
    "$IPC_NATIVE/src/core/framework/source/stub_refcount_object.cpp"
    "$IPC_NATIVE/src/core/invoker/source/binder_invoker.cpp"
    "$IPC_NATIVE/src/core/invoker/source/hitrace_invoker.cpp"
    "$IPC_NATIVE/src/core/invoker/source/invoker_factory.cpp"
    "$IPC_NATIVE/src/core/invoker/source/invoker_rawdata.cpp"
    # --- ipc_common target ---
    "$IPC_NATIVE/src/core/framework/source/ipc_payload_statistics_impl.cpp"
    "$IPC_NATIVE/src/core/framework/source/process_skeleton.cpp"
    "$IPC_NATIVE/src/core/invoker/source/binder_connector.cpp"
    # --- ipc C parts ---
    "$IPC_NATIVE/c/adapter/access_token/src/access_token_adapter.c"
    "$IPC_NATIVE/c/rpc/src/rpc_feature_set.c"
    # --- hitracechain client (real port, folded in) ---
    "$HITRACE/frameworks/native/hitracechain.cpp"
    "$HITRACE/frameworks/native/hitraceid.cpp"
    "$HITRACE/frameworks/native/hitracechainc.c"
    # --- hitrace_meter real port (StartTraceChainPoint / HiTraceFinishTrace
    #     referenced by hitracechainc.c; real trace_marker writer, param-gated) ---
    "$HITRACE/interfaces/native/innerkits/src/hitrace_meter.cpp"
    "$HITRACE/interfaces/native/innerkits/src/hitrace_meter_wrapper.cpp"
    "$HITRACE/interfaces/native/innerkits/src/hitrace_meter_c.c"
    # --- OH NDK hitrace C API (real port; replaces app-bridge oh_br_trace_stub.cpp) ---
    "$HITRACE/frameworks/hitrace_ndk/hitrace_meter_ndk.c"
    "$HITRACE/utils/common_utils.cpp"
    # --- oh-kit common real ports ---
    "$SHIM_COMMON_SRC/oh_shim_selinux_getcon.c"
    "$SHIM_COMMON_SRC/oh_shim_dfx_crash_obj.c"
    "$SHIM_COMMON_SRC/oh_shim_backtrace_local.cpp"
)

MOD_INC=(
    -I"$IPC/interfaces/innerkits/ipc_core/include"
    -I"$IPC_NATIVE/src/core/dbinder/include"
    -I"$IPC_NATIVE/src/core/framework/include"
    -I"$IPC_NATIVE/src/core/invoker/include"
    -I"$IPC_NATIVE/c/adapter/access_token/include"
    -I"$IPC_NATIVE/c/rpc/include"
    -I"$IPC/utils/include"
    -I"$IPC/dl_deps"
    -I"$HITRACE/interfaces/native/innerkits/include"
    -I"$HITRACE/interfaces/native/innerkits/include/hitrace_meter"
    -I"$HITRACE/frameworks/native"
    -I"$HITRACE/frameworks/include"
    -I"$HITRACE/common"
    -I"$HITRACE/utils"
    # header-only: ipc_object_proxy.cpp includes backtrace_local.h outside the
    # ENABLE_IPC_PROXY_DFX_BACKTRACE guard; no backtrace code is linked
    -I"$STAGING/base/hiviewdfx/faultloggerd/interfaces/innerkits/backtrace/include"
    -I"$STAGING/base/hiviewdfx/faultloggerd/interfaces/innerkits/signal_handler/include"
    -I"$STAGING/third_party/json/include"
    # sibling shim exported headers
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
)

IPC_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}"   "${MOD_INC[@]}" )
IPC_CXXFLAGS=( "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_INC[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" IPC_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" IPC_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" -loh_kit_utils -loh_kit_hilog -loh_kit_begetutil
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_ipc.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
