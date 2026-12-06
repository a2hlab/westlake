#!/bin/bash
# ============================================================================
# compile_oh_kit_ces.sh — stage 6.8-CES: liboh_kit_ces.so
# (Direction 2 / Bionic. Template: compile_oh_kit_bms.sh / shim_env.sh.)
#
# Contents (broadcast domain, impl plan 6.8):
#   outbound : CommonEventManager Subscribe/UnSubscribe/Publish/GetSticky
#              (frameworks/native cesfwk_innerkits set) + CommonEvent core
#              client (frameworks/core: common_event.cpp + listener +
#              death_recipient) + idl-generated CommonEventProxy
#   reverse  : EventReceiveStub (idl-generated) — base of CommonEventListener,
#              which wraps the app-side CommonEventSubscriber
#   values   : CommonEventData / CommonEventSubscribeInfo / CommonEventPublishInfo
#              / MatchingSkills / AsyncCommonEventResult / CommonEventSupport
#
# Trims (documented, not patches):
#   - ces_xcollie.cpp NOT compiled: zero consumers in this closure (grep
#     2026-08-07); avoids the hicollie/xcollie watchdog dependency.
#   - common_event_stub.cpp / event_receive_proxy.cpp (gen-idl) NOT compiled:
#     server-side halves — the app process is client + receive-stub only.
#
# Defines mirror rk3568 cesfwk_innerkits/cesfwk_core ninja: APP_USE_ARM only
# (toolchain/FFRT/musl defines deliberately not mirrored; no FFRT use in the
# compiled set).
#
# Interface headers (common_event_manager.h etc. under interfaces/inner_api)
# come from the ability module staging — single source, no drift (same pattern
# as bms uses for appexecfwk_base).
#
# Source:   src/framework/oh-kit/ces/{pristine,origin.txt}
# Output:   out/oh-kit/liboh_kit_ces.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=ces).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/ces"
STAGING="$SHIM_OUT/src-ces"
OBJDIR="$SHIM_OUT/obj-ces"
OUT_SO="$SHIM_OUT/liboh_kit_ces.so"
SONAME="liboh_kit_ces.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_ipc.so liboh_kit_samgr.so liboh_kit_eventhandler.so liboh_kit_ability.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build earlier roster targets first"; exit 1; }
done
ABILITY_STG="$SHIM_OUT/src-ability"
[ -d "$ABILITY_STG" ] || { log_error "src-ability staging missing — ability must be staged before ces"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

CES="$STAGING/base/notification/common_event_service"
GEN="$STAGING/gen-idl/ces_core"
ABASE="$ABILITY_STG/foundation/ability/ability_base"

SRCS=(
    "$CES/frameworks/native/src/async_common_event_result.cpp"
    "$CES/frameworks/native/src/common_event_data.cpp"
    "$CES/frameworks/native/src/common_event_manager.cpp"
    "$CES/frameworks/native/src/common_event_publish_info.cpp"
    "$CES/frameworks/native/src/common_event_subscribe_info.cpp"
    "$CES/frameworks/native/src/common_event_subscriber.cpp"
    "$CES/frameworks/native/src/common_event_support.cpp"
    "$CES/frameworks/native/src/matching_skills.cpp"
    "$CES/frameworks/core/src/common_event.cpp"
    "$CES/frameworks/core/src/common_event_listener.cpp"
    "$CES/frameworks/core/src/common_event_death_recipient.cpp"
    "$GEN/common_event_proxy.cpp"
    "$GEN/event_receive_stub.cpp"
)

MOD_INC=(
    -I"$CES/frameworks/native/include"
    -I"$CES/frameworks/core/include"
    -I"$GEN"
    # public interface headers from the ability staging (single source)
    -I"$ABILITY_STG/base/notification/common_event_service/interfaces/inner_api"
    -I"$ABASE/interfaces/kits/native/want/include"
    -I"$ABASE/interfaces/kits/native/uri/include"
    -I"$ABASE/interfaces/inner_api/base/include"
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
    -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/interfaces/inner_api"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/frameworks/eventhandler/include"
)

MOD_DEFS=(
    -DAPP_USE_ARM
)

# CES builds with exceptions in OH (json/want chain); mirror bms/ability.
CES_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    CES_CXX_BASE+=("$f")
done

CES_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
CES_CXXFLAGS=( "${CES_CXX_BASE[@]}"     "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" CES_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" CES_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_ipc -loh_kit_samgr -loh_kit_eventhandler -loh_kit_ability
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_ces.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
