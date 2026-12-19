#!/bin/bash
# ============================================================================
# compile_oh_kit_beget_proxy.sh — liboh_kit_beget_proxy.so (OH param watcher client)
# ============================================================================
# The parameter-watcher client of upstream libbeget_proxy
# (base/startup/init/interfaces/innerkits/BUILD.gn "libbeget_proxy", the
# enable_ohos_startup_init_feature_watcher branch):
#   WatchParameter / RemoveParameterWatcher   service_watcher.c
#   SystemWatchParameter -> WatcherManagerKits watcher_manager_kits.cpp
#   IWatcher callback stub                    watcher.cpp + gen-idl watcher_stub.cpp
#   IWatcherManager proxy (param_watcher SA)  gen-idl watcher_manager_proxy.cpp
# Upstream also links device_info*.cpp (UDID via the deviceinfo SA) into the
# same library; that is not part of watching and is not ported.
#
# Consumer: app-bridge contentprovider/jni/oh_param_watcher.cpp (Settings keys
# backed by OH parameters, e.g. the animation scales; open defect D3.5-03).
#
# Source:   src/framework/oh-kit/beget_proxy/{pristine,origin.txt}
# Output:   out/oh-kit/liboh_kit_beget_proxy.so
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

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/beget_proxy"
STAGING="$SHIM_OUT/src-beget_proxy"
OBJDIR="$SHIM_OUT/obj-beget_proxy"
OUT_SO="$SHIM_OUT/liboh_kit_beget_proxy.so"
SONAME="liboh_kit_beget_proxy.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_begetutil.so liboh_kit_ipc.so liboh_kit_samgr.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build earlier roster targets first"; exit 1; }
done

shim_stage_module "$MOD_DIR" "$STAGING"
INIT="$STAGING/base/startup/init"
GEN="$STAGING/gen-idl/init_param"
BEGET="$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init"

SRCS=(
    "$INIT/interfaces/innerkits/service_watcher/service_watcher.c"
    "$INIT/services/param/watcher/agent/watcher.cpp"
    "$INIT/services/param/watcher/agent/watcher_manager_kits.cpp"
    "$GEN/watcher_manager_proxy.cpp"
    "$GEN/watcher_stub.cpp"
)

MOD_INC=(
    -I"$INIT/services/param/watcher/agent"
    -I"$INIT/services/param/watcher/include"
    -I"$GEN"
    # include_common of upstream innerkits/BUILD.gn + the watcher branch dirs
    -I"$BEGET/interfaces/innerkits/include"
    -I"$BEGET/interfaces/innerkits/include/syspara"
    -I"$BEGET/interfaces/innerkits/include/param"
    -I"$BEGET/interfaces/innerkits/syspara"
    -I"$BEGET/services/param/include"
    -I"$BEGET/services/log"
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

# Defines mirror upstream libbeget_proxy: INIT_AGENT _GNU_SOURCE; the watcher
# feature is on (no NO_PARAM_WATCHER), deviceinfo is not ported (no
# PARAM_FEATURE_DEVICEINFO).
MOD_DEFS=(-D_GNU_SOURCE -DINIT_AGENT)

# watcher_manager_kits.cpp uses std::thread / new(std::nothrow); the IPC stack
# is built with exceptions, as in the power module.
BP_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    BP_CXX_BASE+=("$f")
done
BP_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
BP_CXXFLAGS=( "${BP_CXX_BASE[@]}"      "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp) shim_compile_one "$s" "$OBJDIR" BP_CXXFLAGS ;;
        *)     shim_compile_one "$s" "$OBJDIR" BP_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_begetutil -loh_kit_utils -loh_kit_hilog -loh_kit_ipc -loh_kit_samgr
shim_check_closure "$OUT_SO"
log_ok "liboh_kit_beget_proxy.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
