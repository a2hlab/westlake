#!/bin/bash
# ============================================================================
# compile_oh_kit_power.sh — stage 6.8-POWER: liboh_kit_power.so
# (Direction 2 / Bionic. Template: compile_oh_kit_workschedclient.sh.)
#
# Contents (power domain, doc/design/sub-service/power_manager_adapter_design_v3.html):
#   outbound : PowerMgrClient (SA 3301) + idl-generated PowerMgrProxy —
#              RunningLock create/lock/unlock, IsScreenOn / IsFoldScreenOn,
#              WakeupDevice / SuspendDevice / RebootDevice / ShutDownDevice,
#              IsStandby / GetDeviceMode
#   values   : RunningLockInfo Marshalling, PowerMgrStubAsync reply channel
#
# Scope decision (2026-09-08) — this is a SUBSET of the device powermgr_client
# GN target, and the subset is deliberate, not a simplification:
#   The device target also compiles 20 callback proxy/stub TUs under
#   services/zidl/src.  Android's IPowerManager exposes no app-facing power
#   callback registration, so our bridge closure never receives an OH power
#   callback — the client side only marshals sptr->AsObject() and never needs
#   a BrokerDelegator.  Six of those stubs pull in hicollie/xcollie (the
#   watchdog SA client), which would drag a whole new oh-kit module in for
#   zero consumers.  Same judgement already recorded in compile_oh_kit_ces.sh
#   for ces_xcollie.cpp.  If a future phase bridges an OH power callback into
#   Android, add the matching *_stub.cpp here and port hicollie first.
#   power_mgr_async_reply.cpp is NOT optional — power_mgr_client.cpp includes
#   power_mgr_async_reply_stub.h for the async Wakeup/Suspend replies.
#
# Tiny module: 6 TUs mirroring the powermgr_client ninja for the subset above.
#
# Source:   src/framework/oh-kit/power/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_power.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=power).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/power"
STAGING="$SHIM_OUT/src-power"
OBJDIR="$SHIM_OUT/obj-power"
OUT_SO="$SHIM_OUT/liboh_kit_power.so"
SONAME="liboh_kit_power.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_ipc.so liboh_kit_samgr.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build earlier roster targets first"; exit 1; }
done

shim_stage_module "$MOD_DIR" "$STAGING"

PM="$STAGING/base/powermgr/power_manager"
GEN="$STAGING/gen-idl/power_manager"

SRCS=(
    "$PM/frameworks/native/client_lifecycle.cpp"
    "$PM/frameworks/native/power_mgr_client.cpp"
    "$PM/frameworks/native/running_lock.cpp"
    "$PM/frameworks/native/running_lock_info.cpp"
    "$PM/services/zidl/src/power_mgr_async_reply.cpp"
    "$GEN/power_mgr_proxy.cpp"
    # shutdown/{shutdown_client,takeover_info}.cpp deliberately NOT compiled —
    # ShutdownClient is a separate singleton for shutdown TAKEOVER callbacks;
    # Android's PowerManager.reboot()/shutdown() route through PowerMgrClient
    # RebootDevice/ShutDownDevice, which live in power_mgr_client.cpp.
)

# Mirrors the device configs: powermgr_ipc_config + powermgr_public_config
# (inner_api/native/include + services/zidl/include), powermgr_private_config
# (frameworks/native), utils_config (utils/native/include), plus target_gen_dir
# for the idl_tool output.
MOD_INC=(
    -I"$PM/interfaces/inner_api/native/include"
    -I"$PM/interfaces/inner_api/native/include/hibernate"
    -I"$PM/interfaces/inner_api/native/include/shutdown"
    -I"$PM/interfaces/inner_api/native/include/suspend"
    -I"$PM/interfaces/inner_api/native/include/ulsr"
    -I"$PM/services/zidl/include"
    -I"$PM/frameworks/native"
    -I"$PM/utils/native/include"
    -I"$GEN"
    # sibling shim exported headers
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
while IFS= read -r d; do MOD_INC+=(-I"$d"); done < <(
    find "$PM" "$GEN" -type f -name '*.h' -printf '%h\n' 2>/dev/null | sort -u
)

MOD_DEFS=()

# OH power client code uses try/catch (PowerMgrClient::Connect death recovery);
# the shared shim base compiles with -fno-exceptions, so override it here —
# same override as compile_oh_kit_workschedclient.sh.
PWR_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    PWR_CXX_BASE+=("$f")
done

PWR_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
PWR_CXXFLAGS=( "${PWR_CXX_BASE[@]}"     "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" PWR_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" PWR_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_ipc -loh_kit_samgr
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_power.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
