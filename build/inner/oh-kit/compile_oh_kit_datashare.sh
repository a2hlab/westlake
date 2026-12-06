#!/bin/bash
# ============================================================================
# compile_oh_kit_datashare.sh — stage 6.8-DATASHARE: liboh_kit_datashare.so
# (Direction 2 / Bionic. Template: compile_oh_kit_bms.sh / shim_env.sh.)
#
# Contents (contentprovider domain, impl plan 6.8):
#   outbound : DataShareHelper factory + impl (Creator(uri, CreateOptions,
#              bundleName) — the face oh_datashare_client.cpp:118 calls),
#              extension path (datashare_connection via data_share's own
#              ams_mgr_proxy) and service path (data_share_service_proxy),
#              DataSharePredicates / DataShareValuesBucket / ResultSet chain
#              (shared_block ashmem transport + ishared_result_set proxy/stub)
#   reverse  : data_proxy_observer_stub / subscriber managers (compiled for
#              closure; Observer wiring is a later stage — adapter is
#              outbound-only today)
#
# Source lists mirror the rk3568 device build ninjas
# (datashare_consumer.ninja 22 TU + datashare_common.ninja 13 TU); defines
# mirror the same ninjas: PANDA_JS_ETS_HYBRID_MODE + SUPPORT_SCREEN/GRAPHICS
# + SUPPORT_APP_PREFERRED_LANGUAGE.
#
# Source:   src/framework/oh-kit/datashare/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_datashare.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=datashare).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/datashare"
STAGING="$SHIM_OUT/src-datashare"
OBJDIR="$SHIM_OUT/obj-datashare"
OUT_SO="$SHIM_OUT/liboh_kit_datashare.so"
SONAME="liboh_kit_datashare.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_ipc.so liboh_kit_samgr.so liboh_kit_ability.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build earlier roster targets first"; exit 1; }
done
ABILITY_STG="$SHIM_OUT/src-ability"
[ -d "$ABILITY_STG" ] || { log_error "src-ability staging missing — ability must be staged before datashare"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

DS="$STAGING/foundation/distributeddatamgr/data_share"
FN="$DS/frameworks/native"
ABASE="$ABILITY_STG/foundation/ability/ability_base"

SRCS=(
    # --- datashare_common set (device ninja list) ---
    "$FN/common/src/call_reporter.cpp"
    "$FN/common/src/datashare_abs_result_set.cpp"
    "$FN/common/src/datashare_block_writer_impl.cpp"
    "$FN/common/src/datashare_itypes_utils.cpp"
    "$FN/common/src/datashare_predicates.cpp"
    "$FN/common/src/datashare_predicates_verify.cpp"
    "$FN/common/src/datashare_result_set.cpp"
    "$FN/common/src/datashare_string_utils.cpp"
    "$FN/common/src/datashare_template.cpp"
    "$FN/common/src/datashare_valuebucket_convert.cpp"
    "$FN/common/src/ikvstore_data_service.cpp"
    "$FN/common/src/ishared_result_set.cpp"
    "$FN/common/src/ishared_result_set_proxy.cpp"
    "$FN/common/src/ishared_result_set_stub.cpp"
    "$FN/common/src/serializable.cpp"
    "$FN/common/src/shared_block.cpp"
    "$FN/common/src/datashare_uri_utils.cpp"
    # --- datashare_consumer set (device ninja list) ---
    "$FN/consumer/src/dataproxy_handle.cpp"
    "$FN/consumer/src/datashare_connection.cpp"
    "$FN/consumer/src/datashare_helper.cpp"
    "$FN/consumer/src/datashare_helper_impl.cpp"
    "$FN/consumer/src/datashare_proxy.cpp"
    "$FN/consumer/src/datashare_sa_connection.cpp"
    "$FN/consumer/controller/provider/src/ext_special_controller.cpp"
    "$FN/consumer/controller/provider/src/general_controller_provider_impl.cpp"
    "$FN/consumer/controller/service/src/general_controller_service_impl.cpp"
    "$FN/consumer/controller/service/src/persistent_data_controller.cpp"
    "$FN/consumer/controller/service/src/published_data_controller.cpp"
    "$FN/proxy/src/ams_mgr_proxy.cpp"
    "$FN/proxy/src/data_proxy_observer_stub.cpp"
    "$FN/proxy/src/data_share_manager_impl.cpp"
    "$FN/proxy/src/data_share_service_proxy.cpp"
    "$FN/proxy/src/idata_share_client_death_observer.cpp"
    "$FN/proxy/src/proxy_data_subscriber_manager.cpp"
    "$FN/proxy/src/published_data_subscriber_manager.cpp"
    "$FN/proxy/src/rdb_subscriber_manager.cpp"
    # ability_runtime extension_manager proxy — datashare's ams_mgr_proxy
    # connects DataShareExtensionAbility through it (own pristine copy; the
    # ability module does not carry extension_manager).
    "$STAGING/foundation/ability/ability_runtime/interfaces/inner_api/extension_manager/src/extension_manager_proxy.cpp"
    # dataobs client (ObserverImpl in datashare_helper inherits
    # DataAbilityObserverStub; registerObserver goes through DataObsMgrClient)
    "$STAGING/foundation/ability/ability_runtime/services/dataobsmgr/src/dataobs_mgr_client.cpp"
    "$STAGING/foundation/ability/ability_runtime/services/dataobsmgr/src/data_ability_observer_stub.cpp"
    "$STAGING/foundation/ability/ability_runtime/services/dataobsmgr/src/data_ability_observer_proxy.cpp"
    "$STAGING/foundation/ability/ability_runtime/services/dataobsmgr/src/dataobs_mgr_changeinfo.cpp"
    "$STAGING/foundation/ability/ability_runtime/services/dataobsmgr/src/dataobs_mgr_proxy.cpp"
    # real HiSysEvent client (radar telemetry write path — ported, not stubbed;
    # device ninja TU set of libhisysevent)
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/hisysevent.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/hisysevent_c.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/encoded_param.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/event_socket_factory.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/raw_data.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/raw_data_base_def.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/raw_data_encoder.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/stringfilter.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/transport.cpp"
    "$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/write_controller.cpp"
)

MOD_INC=(
    # datashare's OWN dirs first — it ships an ams_mgr_proxy.h whose bare name
    # collides with the ability staging's appmgr/ams_mgr_proxy.h; -I order is
    # the tiebreaker (first hit wins), so these must precede the ability set.
    -I"$DS/interfaces/inner_api/common/include"
    -I"$DS/interfaces/inner_api/consumer/include"
    -I"$DS/interfaces/inner_api/provider/include"
    -I"$FN/common/include"
    -I"$FN/consumer/include"
    -I"$FN/consumer/controller/include"
    -I"$FN/consumer/controller/provider/include"
    -I"$FN/consumer/controller/service/include"
    -I"$FN/proxy/include"
    # shared headers from the ability staging (want / uri / rdb value types,
    # kv_store common: concurrent_map.h for call_reporter)
    -I"$ABASE/interfaces/kits/native/want/include"
    -I"$ABASE/interfaces/kits/native/uri/include"
    -I"$ABASE/interfaces/inner_api/base/include"
    -I"$ABILITY_STG/foundation/distributeddatamgr/kv_store/frameworks/common"
    # executor_pool.h chain (datashare_connection_base) — own pristine copy
    -I"$STAGING/foundation/distributeddatamgr/kv_store/interfaces/innerkits/distributeddata/include"
    # datashare_radar_reporter.h includes hisysevent.h (DFX telemetry)
    -I"$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include"
    # extension_manager proxy (own pristine copy)
    -I"$STAGING/foundation/ability/ability_runtime/interfaces/inner_api/extension_manager/include"
    # dataobs client impl headers + hisysevent client internal headers
    -I"$STAGING/foundation/ability/ability_runtime/services/dataobsmgr/include"
    -I"$STAGING/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include"
    # idatashare.h includes data_ability_observer_interface.h (dataobs_manager)
    -I"$ABILITY_STG/foundation/ability/ability_runtime/interfaces/inner_api/dataobs_manager/include"
    # datashare_connection.h inherits AbilityConnectionStub (ability_manager)
    -I"$ABILITY_STG/foundation/ability/ability_runtime/interfaces/inner_api/ability_manager/include"
    -I"$ABILITY_STG/foundation/ability/ability_runtime/interfaces/inner_api/app_manager/include"
    -I"$ABILITY_STG/foundation/ability/ability_runtime/interfaces/inner_api/app_manager/include/appmgr"
    -I"$ABILITY_STG/foundation/ability/ability_runtime/services/abilitymgr/include"
    -I"$ABILITY_STG/foundation/ability/ability_runtime/services/common/include"
    -I"$ABILITY_STG/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include"
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/kits/native/configuration/include"
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/kits/native/session_info/include"
    -I"$ABILITY_STG/third_party/jsoncpp/include"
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
# OH headers cross-include bare-named, and several datashare dirs hold
# headers WITHOUT an include/ subdir (e.g. consumer/controller/common/) —
# add every directory that actually contains headers (wm-style expansion),
# plus the ability staging's ability_manager/appexecfwk_base include subdirs.
while IFS= read -r d; do MOD_INC+=(-I"$d"); done < <(
    find "$DS" -type f -name '*.h' -printf '%h\n' 2>/dev/null | sort -u
)
for d in "$ABILITY_STG"/foundation/ability/ability_runtime/interfaces/inner_api/ability_manager/include/*/ \
         "$ABILITY_STG"/foundation/ability/ability_runtime/interfaces/inner_api/app_manager/include/*/ \
         "$ABILITY_STG"/foundation/ability/ability_runtime/services/abilitymgr/include/*/ \
         "$ABILITY_STG"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/*/; do
    [ -d "$d" ] && MOD_INC+=(-I"${d%/}")
done

MOD_DEFS=(
    -DPANDA_JS_ETS_HYBRID_MODE
    -DSUPPORT_SCREEN
    -DSUPPORT_GRAPHICS
    -DSUPPORT_APP_PREFERRED_LANGUAGE
)

# datashare builds with exceptions in OH; mirror bms/ability/ces.
DS_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    DS_CXX_BASE+=("$f")
done

DS_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
DS_CXXFLAGS=( "${DS_CXX_BASE[@]}"     "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" DS_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" DS_CFLAGS ;;
    esac
done

# Export control mirrors OH (libdatashare_common.map + libdatashare_consumer.map), R-ADP-121:
# data_share's private AppDataFwk::SharedBlock must stay local, or its calls bind to
# relational_store's same-named class in liboh_kit_ability.so (loaded first; different layout).
DS_MAP="$SCRIPT_DIR/liboh_kit_datashare.map"
[ -f "$DS_MAP" ] || { log_error "version script missing: $DS_MAP"; exit 1; }
shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -Wl,--version-script="$DS_MAP" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_ipc -loh_kit_samgr -loh_kit_ability
shim_check_closure "$OUT_SO"
# >>> SharedBlock guard (R-ADP-121; host_oh_kit_datashare_exports_test.py runs this block as is)
# No SharedBlock member may be exported (names that merely mention SharedBlock as a
# parameter of DataShareResultSet methods are fine).  Fail closed: nm must succeed and list
# symbols, and only grep's "no match" (rc 1) counts as clean.
DS_SYMS=$("$SHIM_NM" -D --defined-only "$OUT_SO") || { log_error "nm failed on $OUT_SO"; exit 1; }
[ -n "$DS_SYMS" ] || { log_error "nm listed no dynamic symbols in $OUT_SO"; exit 1; }
ds_rc=0
DS_LEAK=$(printf '%s\n' "$DS_SYMS" | awk '{print $3}' | grep '^_ZN4OHOS10AppDataFwk11SharedBlock') || ds_rc=$?
case "$ds_rc" in
    1) ;;
    0)
        log_error "liboh_kit_datashare.so exports AppDataFwk::SharedBlock members (ODR clash with relational_store):"
        echo "$DS_LEAK" >&2
        exit 1
        ;;
    *) log_error "SharedBlock guard: grep failed (rc $ds_rc)"; exit 1 ;;
esac
# <<< SharedBlock guard

log_ok "liboh_kit_datashare.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
