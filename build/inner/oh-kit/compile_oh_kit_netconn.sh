#!/bin/bash
# ============================================================================
# compile_oh_kit_netconn.sh — stage 6.8-NETCONN: liboh_kit_netconn.so
# (Direction 2 / Bionic. Template: compile_oh_kit_ces.sh / shim_env.sh.)
#
# Contents (connectivity domain, connectivitymanager_adapter_design_v3):
#   outbound : NetConnClient (SA 1151, token OHOS.NetManagerStandard.
#              INetConnService) + NetConnServiceProxy — the 18-method face
#              oh_net_conn_client.cpp calls (GetDefaultNet / GetNetCapabilities
#              / RegisterNetConnCallback / ... / NetDetection)
#   reverse  : NetConnCallbackStub (+ detection / factoryreset / interface /
#              supplier callback stubs compiled for closure)
#   values   : NetHandle / NetAllCapabilities / NetLinkInfo / INetAddr / Route
#              / HttpProxy / NetSpecifier Marshalling — the wire faces the
#              adapter converts to Android Network/NetworkCapabilities/
#              LinkProperties
#
# Defines mirror the rk3568 net_conn_manager_if ninja: APP_USE_ARM +
# PANDA_JS_ETS_HYBRID_MODE + NETMGR_DEBUG + NETMGR_LOG_TAG="NetConnManager" +
# LOG_DOMAIN=0xD0015B0.
#
# Source:   src/framework/oh-kit/netconn/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_netconn.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=netconn).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/netconn"
STAGING="$SHIM_OUT/src-netconn"
OBJDIR="$SHIM_OUT/obj-netconn"
OUT_SO="$SHIM_OUT/liboh_kit_netconn.so"
SONAME="liboh_kit_netconn.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_begetutil.so liboh_kit_ipc.so liboh_kit_samgr.so liboh_kit_eventhandler.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build earlier roster targets first"; exit 1; }
done

shim_stage_module "$MOD_DIR" "$STAGING"

NM="$STAGING/foundation/communication/netmanager_base"
NCC="$NM/frameworks/native/netconnclient"

# Exact union of the two device client libs (rk3568 ninjas, 2026-08-07):
#   net_conn_manager_if (10 TU) + net_conn_parcel (8 TU).
# NOT globbed: netconnclient/src also carries net_adj_* / socket_permission /
# network_security_config TUs that belong to other device targets and drag
# headers outside this closure.
SRCS=(
    "$NCC/src/net_conn_client.cpp"
    "$NCC/src/net_handle.cpp"
    "$NCC/src/net_supplier_callback_base.cpp"
    "$NCC/src/proxy/net_conn_callback_stub.cpp"
    "$NCC/src/proxy/net_conn_service_pac_proxy_helper.cpp"
    "$NCC/src/proxy/net_conn_service_proxy.cpp"
    "$NCC/src/proxy/net_detection_callback_stub.cpp"
    "$NCC/src/proxy/net_factoryreset_callback_stub.cpp"
    "$NCC/src/proxy/net_interface_callback_stub.cpp"
    "$NCC/src/proxy/net_supplier_callback_stub.cpp"
    "$NCC/src/proxy/refresh_http_proxy_callback_stub.cpp"
    "$NCC/src/http_proxy.cpp"
    "$NCC/src/inet_addr.cpp"
    "$NCC/src/net_all_capabilities.cpp"
    "$NCC/src/net_interface_config.cpp"
    "$NCC/src/net_link_info.cpp"
    "$NCC/src/net_specifier.cpp"
    "$NCC/src/net_supplier_info.cpp"
    "$NCC/src/route.cpp"
)
# common_utils: client-side subset only, link-evidence driven.  Trimmed:
# event_report.cpp (hisysevent DFX reporter), netmanager_base_permission.cpp
# (service-side permission gate), netmanager_base_common_utils.cpp (drags
# faultloggerd dfx_kernel_stack + hisysevent; re-add TUs only if the link
# demands their symbols).
for f in "$NM"/utils/common_utils/src/base64_utils.cpp \
         "$NM"/utils/common_utils/src/netmanager_base_common_utils.cpp \
         "$NM"/utils/common_utils/src/netmanager_hitrace.cpp \
         "$NM"/utils/common_utils/src/tiny_count_down_latch.cpp; do
    [ -f "$f" ] && SRCS+=("$f")
done
# errorcode_utils trimmed (errorcode_convertor drags netpolicyclient headers;
# its consumer is the napi error-reporting layer, not this closure).
# netmanager_base_permission.cpp trimmed: its single client consumer is the
# pre-check removed by patch 0004 (server-side gate authoritative).
# netmanagernative value types demanded by the proxy parcel closure:
SRCS+=("$NM/frameworks/native/netmanagernative/net_conn_info.cpp")
SRCS+=("$NM/frameworks/native/netmanagernative/net_port_states_info.cpp")
SRCS+=("$NM/frameworks/native/netmanagernative/net_ip_mac_info.cpp")
# fwmark client (BindSocket path: NetConnClient marks sockets via the netsys
# fwmark unix socket).  netsys_sock_client.cpp deliberately NOT compiled — it
# is the OH musl socket-hook installer (musl_socket_dispatch), meaningless in
# a Bionic process; patch 0001 drops its dead include from net_conn_client.
SRCS+=("$NM/services/netmanagernative/fwmarkclient/src/fwmark_client.cpp")

MOD_INC=(
    -I"$NM/interfaces/innerkits/netconnclient/include"
    -I"$NM/interfaces/innerkits/netconnclient/include/proxy"
    -I"$NM/interfaces/innerkits/include"
    -I"$NM/utils/common_utils/include"
    -I"$NM/utils/errorcode_utils/include"
    # OH 7.0.0.39 callbacks stay asynchronous and serial on EventRunner.
    -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/interfaces/inner_api"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/frameworks/eventhandler/include"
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
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/third_party/json/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/dynamic_cache/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/common/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/utils/native/include"
)
# bare-name cross-includes: every header-holding dir of the netconn trees
while IFS= read -r d; do MOD_INC+=(-I"$d"); done < <(
    find "$NM" -type f -name '*.h' -printf '%h\n' 2>/dev/null | sort -u
)

MOD_DEFS=(
    -DPANDA_JS_ETS_HYBRID_MODE
    -DNETMGR_DEBUG
    -DNETMGR_LOG_TAG='"NetConnManager"'
    -DLOG_DOMAIN=0xD0015B0
    # Upstream's own portability switch: gates the faultloggerd
    # DfxGetKernelStack diagnostics and the parameters.h/dfx include pair in
    # netmanager_base_common_utils.cpp (audited 2026-08-07: 9 uses in 2 files,
    # no struct-layout impact — delayed_queue helper + those diagnostics only).
    -DCROSS_PLATFORM
)

NC_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    NC_CXX_BASE+=("$f")
done

NC_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
NC_CXXFLAGS=( "${NC_CXX_BASE[@]}"     "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" NC_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" NC_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_begetutil -loh_kit_ipc -loh_kit_samgr -loh_kit_eventhandler
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_netconn.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
