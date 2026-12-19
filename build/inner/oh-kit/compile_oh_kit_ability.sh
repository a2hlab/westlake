#!/bin/bash
# ============================================================================
# compile_oh_kit_ability.sh — stage 6.1: liboh_kit_ability.so
# (Direction 2 / Bionic. Template: compile_oh_kit_cutils.sh / shim_env.sh.)
#
# Contents (oh_interface_bionic_impl_design_v3):
#   outbound : IAbilityManager proxy (11 used methods incl. serialization of
#              the full proxy TU) + IAppMgr proxy (AttachApplication +
#              Foregrounded/Backgrounded/Terminated)
#   reverse  : AppSchedulerHost (38) / AbilitySchedulerStub (40) /
#              AbilityConnectionStub (2) — FULL real base classes
#   values   : Want/WantParams/Operation/ElementName (ability_base want),
#              Uri (zuri), Configuration, MissionInfo, AAFwk base wrappers,
#              native_rdb serialization definitions (ValuesBucket /
#              DataAbilityPredicates / AbsSharedResultSet — no rdb engine)
#
# Source-set strategy (measured iteration: build, read the closure, fill or trim):
#   - value-type libs (want/base/uri/configuration/appmgr) ported whole-dir —
#     they are pure value+serialization sets
#   - abilitymgr client set starts from the libability_manager BUILD.gn list;
#     files that drag out-of-scope subsystems get trimmed HERE with an inline
#     comment stating the evidence (adapter-unused + closure cost)
#   - SUPPORT_SCREEN/SUPPORT_GRAPHICS defined to match the rk3568 device
#     build — transaction/parcel layout must mirror the server exactly
#
# Source:   src/framework/oh-kit/ability/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_ability.so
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

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/ability"
STAGING="$SHIM_OUT/src-ability"
OBJDIR="$SHIM_OUT/obj-ability"
OUT_SO="$SHIM_OUT/liboh_kit_ability.so"
SONAME="liboh_kit_ability.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_begetutil.so liboh_kit_ipc.so liboh_kit_samgr.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build stage 5.x first"; exit 1; }
done

shim_stage_module "$MOD_DIR" "$STAGING"

# skcms legacy path mapping (OH GN maps this legacy path; replicated here
# because the shim build has no GN): skia m133 headers reference
# "include/third_party/skcms/skcms.h" relative to the skia root, but m133
# ships skcms at modules/skcms/. Generate a forwarding header in staging.
mkdir -p "$STAGING/skia_compat/include/third_party/skcms"
printf '#include "modules/skcms/skcms.h"\n' > "$STAGING/skia_compat/include/third_party/skcms/skcms.h"

ART="$STAGING/foundation/ability/ability_runtime"
ABASE="$STAGING/foundation/ability/ability_base"
RDB="$STAGING/foundation/distributeddatamgr/relational_store"
AMGR="$ART/services/abilitymgr/src"

SRCS=(
    # --- ability_base value types (whole value dirs) ---
)
for f in "$ABASE"/interfaces/kits/native/want/src/*.cpp; do SRCS+=("$f"); done
for f in "$ABASE"/interfaces/inner_api/base/src/*.cpp; do SRCS+=("$f"); done
for f in "$ABASE"/interfaces/kits/native/uri/src/*.cpp; do SRCS+=("$f"); done
# configuration: serialization body only. configuration_convertor.cpp is the
# Configuration->ResConfig helper for the OH app framework (drags global
# resource_management res_common.h) — adapter only parcels Configuration,
# never converts to ResConfig; trimmed by that evidence.
SRCS+=("$ABASE/interfaces/kits/native/configuration/src/configuration.cpp")
# session_info: header provided for signature closure (iability_manager_
# collaborator.h includes it). session_info.cpp itself is NOT compiled — it
# unconditionally includes window_manager's napi-side js_window_animation_
# utils.h (SCB transition-animation coupling). If the link demands SessionInfo
# symbols they come from SCB-only proxy methods the adapter never calls —
# handled by method-level trim (design §2.1), not by faking the impl.

# --- app_manager client set (whole appmgr dir: proxies + hosts + values) ---
# Dead-file exclusions (evidence: absent from app_manager BUILD.gn source list
# AND their headers do not exist anywhere in this OH weekly):
#   app_resident_process_info.cpp — includes app_resident_process_info.h which
#   exists nowhere in ~/oh (verified 2026-08-05)
# --- appexecfwk_base value types (AppLaunchData/ApplicationInfo/AbilityInfo/
#     BundleInfo/HapModuleInfo Unmarshalling — demanded by the app_manager
#     parcel closure; the bundle CLIENT proxy itself is stage 6.2 scope) ---
for f in "$STAGING"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/src/*.cpp \
         "$STAGING"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/src/quick_fix/*.cpp \
         "$STAGING"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/src/overlay/*.cpp \
         "$STAGING"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/src/shared/*.cpp \
         "$STAGING"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/src/plugin/*.cpp; do
    # plugin/ (6.2): PluginBundleInfo / PluginModuleInfo Unmarshalling — demanded
    # by the bundle_mgr_proxy parcel closure in liboh_kit_bms.so
    [ -f "$f" ] && SRCS+=("$f")
done

for f in "$ART"/interfaces/inner_api/app_manager/src/appmgr/*.cpp; do
    case "$(basename "$f")" in
        app_resident_process_info.cpp) continue ;;
        # load_ability_callback_manager: holds ffrt::mutex (cpp/mutex.h) — the
        # async LoadAbility callback registry. Adapter call face is
        # AttachApplication + lifecycle only (oh_app_mgr_client.cpp:85-142),
        # never the async LoadAbility API; ffrt is gated by FFRT_IPC_ENABLE,
        # which shim builds never define.
        load_ability_callback_manager.cpp) continue ;;
    esac
    SRCS+=("$f")
done

SRCS+=(
    # --- abilitymgr client set (libability_manager BUILD.gn list, minus:
    #     ability_manager_client.cpp / ability_auto_startup_client.cpp — OH's
    #     own client singletons, drag SCB session_manager_lite; the adapter
    #     holds its own SA connection (oh_ability_manager_client.cpp includes
    #     ability_manager_proxy.h + system_ability_manager_proxy.h directly,
    #     never OH's ability_manager_client.h) ---
    "$AMGR/ability_manager_proxy.cpp"
    "$AMGR/ability_scheduler_stub.cpp"
    "$AMGR/ability_scheduler_proxy.cpp"
    "$AMGR/ability_connect_callback_stub.cpp"
    "$AMGR/ability_running_info.cpp"
    # 7.0.0.39: ModularObjectExtensionInfo parcelable, unmarshalled by
    # ability_manager_proxy.cpp (vtable/VTT + Unmarshalling live here)
    "$AMGR/modular_object_extension_info.cpp"
    # acquire_share_data_callback_* trimmed: their impls need real AppExecFwk
    # EventHandler (PostTask) — eventhandler shim is stage 6.6 scope, and the
    # adapter never uses the AcquireShareData API (measure-ability.bad
    # 2026-08-05). Re-add together with liboh_kit_eventhandler if the link
    # ever demands them.
    "$AMGR/auto_startup_info.cpp"
    "$AMGR/caller_info.cpp"
    "$AMGR/dialog_session/dialog_session_info.cpp"
    "$AMGR/exit_reason.cpp"
    "$AMGR/extension_running_info.cpp"
    # insight_intent_execute_callback_{proxy,stub} trimmed: stub header needs
    # real AppExecFwk EventHandler (6.6 scope); InsightIntent execution is
    # adapter-unused (production round 2026-08-05). Value types param/result
    # stay (parcelables referenced by the proxy TU).
    "$AMGR/insight_intent/insight_intent_execute_param.cpp"
    "$AMGR/insight_intent/insight_intent_execute_result.cpp"
    "$AMGR/insight_intent/insight_intent_info_for_query.cpp"
    "$AMGR/intent_exemption_info.cpp"
    "$AMGR/keep_alive/keep_alive_info.cpp"
    "$AMGR/kiosk_status.cpp"
    "$AMGR/last_exit_detail_info.cpp"
    "$AMGR/launch_param.cpp"
    "$AMGR/lifecycle_state_info.cpp"
    # mission_listener_stub / window_manager_service_handler_stub trimmed:
    # both decode Media::PixelMap (mission icon / SCB snapshot) and are
    # adapter-unused reverse stubs (no registration point in src/framework/*/jni).
    # Together with patch 0003 this removes every PixelMap link reference.
    "$AMGR/mission/mission_info.cpp"
    "$AMGR/open_link/open_link_options.cpp"
    "$AMGR/prepare_terminate_callback_proxy.cpp"
    "$AMGR/prepare_terminate_callback_stub.cpp"
    "$AMGR/remote_mission_listener_stub.cpp"
    "$AMGR/remote_on_listener_proxy.cpp"
    "$AMGR/remote_on_listener_stub.cpp"
    "$AMGR/rule.cpp"
    "$AMGR/sa_interceptor_proxy.cpp"
    "$AMGR/sa_interceptor_stub.cpp"
    "$AMGR/start_params_by_SCB.cpp"
    "$AMGR/start_specified_ability_params.cpp"
    "$AMGR/system_ability_token_callback_stub.cpp"
    # preload_ui_extension_execute_callback_* trimmed: header chain needs real
    # AppExecFwk EventRunner (6.6 scope); UI-extension preload is adapter-unused
    # (measure-ability.bad 2026-08-05)
    "$AMGR/ui_extension/ui_extension_ability_connect_info.cpp"
    "$AMGR/ui_extension/ui_extension_host_info.cpp"
    "$AMGR/ui_extension/ui_extension_session_info.cpp"
    "$AMGR/user_callback_proxy.cpp"
    "$AMGR/user_callback_stub.cpp"
    "$AMGR/window_config.cpp"
    "$ART/interfaces/inner_api/ability_manager/src/hidden_start_observer_proxy.cpp"
    "$ART/interfaces/inner_api/ability_manager/src/hidden_start_observer_stub.cpp"
    "$ART/interfaces/inner_api/ability_manager/src/status_bar_delegate/status_bar_delegate_proxy.cpp"
    "$ART/interfaces/inner_api/ability_manager/src/status_bar_delegate/status_bar_delegate_stub.cpp"
    "$ART/interfaces/inner_api/ability_manager/src/window_manager_service_handler_proxy.cpp"
    "$ART/interfaces/inner_api/ability_manager/src/aa_tools/ability_start_with_wait_data.cpp"
    "$ART/interfaces/inner_api/ability_manager/src/aa_tools/ability_start_with_wait_observer_proxy.cpp"
    "$ART/interfaces/inner_api/ability_manager/src/aa_tools/ability_start_with_wait_observer_stub.cpp"
    # --- scene_board_judgement (wm small piece: IsSceneBoardEnabled param
    #     probe; used by ability_manager_client.cpp; only dep is its own
    #     header. Re-homed into the wm shim at stage 6.3.) ---
    "$STAGING/foundation/window/window_manager/window_scene/interfaces/innerkits/src/scene_board_judgement.cpp"
    # --- jsoncpp (PacMap json backend; source = third_party/jsoncpp 1.9.6
    #     tarball, the exact source OH's own build extracts) ---
    "$STAGING/third_party/jsoncpp/src/lib_json/json_reader.cpp"
    "$STAGING/third_party/jsoncpp/src/lib_json/json_value.cpp"
    "$STAGING/third_party/jsoncpp/src/lib_json/json_writer.cpp"
    # --- ability_runtime util impls demanded by the proxy/stub link closure
    #     (llvm-nm external-closure measurement, 2026-08-05) ---
    "$ART/utils/global/freeze/src/freeze_util.cpp"
    "$ART/utils/global/freeze/src/error_msg_util.cpp"
    "$ART/utils/global/common/src/ui_extension_wrapper.cpp"
    "$ART/utils/server/startup/src/param.cpp"
    "$ART/services/common/src/app_utils.cpp"
    "$ART/services/common/src/hitrace_chain_utils.cpp"
    "$ART/services/common/src/json_utils.cpp"
    # config_policy C client (GetOneCfgFile — config file lookup used by
    # AAFwk::JsonUtils::GetConfigPath); single self-contained TU
    "$STAGING/base/customization/config_policy/frameworks/config_policy/src/config_policy_utils.c"
    # --- abilitymgr value types demanded by the same closure ---
    "$AMGR/want_sender_info.cpp"
    "$AMGR/sender_info.cpp"
    "$AMGR/ability_start_setting.cpp"
    "$AMGR/start_options.cpp"
    "$AMGR/wants_info.cpp"
    "$AMGR/process_options.cpp"
    "$AMGR/start_window_option.cpp"
    # session_info.cpp now compiles: patch 0004 drops its unused
    # js_window_animation_utils.h include (SCB napi coupling, no code use)
    "$ABASE/interfaces/kits/native/session_info/src/session_info.cpp"
    "$ART/utils/server/startup/src/extension_load_param.cpp"
    # --- shared result set / shared block (AbilitySchedulerStub Query path).
    #     NOTE: the relational_store copies (AppDataFwk::SharedBlock /
    #     NativeRdb::ISharedResultSet) are the ones the abilitymgr closure
    #     demands — data_share ships同名 files in its own DataShare namespace,
    #     which do NOT satisfy these symbols. ---
    "$RDB/frameworks/native/rdb/src/abs_result_set.cpp"
    "$RDB/frameworks/native/rdb/src/abs_predicates.cpp"
    "$RDB/frameworks/native/rdb/src/raw_data_parser.cpp"
    "$RDB/frameworks/native/rdb/src/sqlite_utils.cpp"
    "$STAGING/foundation/distributeddatamgr/kv_store/databaseutils/src/acl.cpp"
    # rdb support utilities demanded by the result-set/raw-data closure.
    # Boundary note (design §2.4 "移植序列化定义，不搬 rdb 引擎本体"): these are
    # the last util layer under the serialization files — config/file-system/
    # time/endian/json-serializable helpers, NOT the sqlite engine (no
    # rdb_store_impl / sqlite_connection / statement is compiled here).
    "$RDB/frameworks/native/appdatafwk/src/serializable.cpp"
    "$RDB/frameworks/native/appdatafwk/src/general_endian.cpp"
    "$RDB/frameworks/native/rdb/src/string_utils.cpp"
    "$RDB/frameworks/native/appdatafwk/src/shared_block.cpp"
    "$RDB/frameworks/native/dataability/src/ishared_result_set.cpp"
    "$RDB/frameworks/native/dataability/src/ishared_result_set_proxy.cpp"
    "$RDB/frameworks/native/dataability/src/ishared_result_set_stub.cpp"
    "$RDB/frameworks/native/dataability/src/predicates_utils.cpp"
    # --- data_ability value types (AbilitySchedulerStub ExecuteBatch/Query) ---
    "$ART/frameworks/native/ability/native/data_ability_operation.cpp"
    "$ART/frameworks/native/ability/native/data_ability_operation_builder.cpp"
    "$ART/frameworks/native/ability/native/data_ability_result.cpp"
    # --- native_rdb serialization definitions (no rdb engine) ---
    "$RDB/frameworks/native/rdb/src/values_bucket.cpp"
    "$RDB/frameworks/native/rdb/src/value_object.cpp"
    "$RDB/frameworks/native/rdb/src/big_integer.cpp"
    "$RDB/frameworks/native/rdb/src/rdb_types_util.cpp"
    "$RDB/frameworks/native/rdb/src/abs_shared_result_set.cpp"
    "$RDB/frameworks/native/dataability/src/data_ability_predicates.cpp"
)

MOD_INC=(
    -I"$ART/interfaces/inner_api/ability_manager/include"
    -I"$ART/interfaces/inner_api/app_manager/include"
    -I"$ART/interfaces/inner_api/app_manager/include/appmgr"
    -I"$ART/interfaces/inner_api/deps_wrapper/include"
    -I"$ART/interfaces/kits/native/ability/native"
    -I"$ART/services/abilitymgr/include"
    -I"$ART/services/abilitymgr/include/utils"
    -I"$ART/interfaces/kits/native/appkit/ability_bundle_manager_helper"
    -I"$ART/services/common/include"
    -I"$ART/utils/global/freeze/include"
    -I"$ART/utils/global/common/include"
    -I"$ART/utils/global/constant"
    -I"$ART/utils/global/time/include"
    -I"$ART/utils/server/startup/include"
    -I"$ART/utils/server/constant"
    -I"$ABASE/interfaces/kits/native/want/include"
    -I"$ABASE/interfaces/kits/native/uri/include"
    -I"$ABASE/interfaces/kits/native/configuration/include"
    -I"$ABASE/interfaces/kits/native/session_info/include"
    -I"$ABASE/interfaces/inner_api/base/include"
    -I"$ABASE/interfaces/inner_api/log/include"
    # bundle_framework value-type headers (AppLaunchData carries ApplicationInfo;
    # ability/app_manager types reference AbilityInfo/errors) — sources added
    # UND-driven below
    -I"$STAGING/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include"
    -I"$STAGING/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/include"
    -I"$STAGING/base/notification/common_event_service/interfaces/inner_api"
    # gen-idl/: VENDORED idl_tool-generated headers (IBundleMgrExt/IVerifyManager,
    # copied from ~/oh/out/rk3568/gen @ weekly_20260302 — provenance in
    # origin.txt). Needed for bundle_mgr_interface.h signature closure only;
    # adapter never calls these interfaces. Standing debt (impl plan 6.6
    # prereq ①): replace with self-run idl_tool for ALL idl-generated shims.
    -I"$STAGING/gen-idl/appexecfwk_core"
    # image_framework: HEADER-level coupling only — the pixel_map chain needs
    # include paths; its link face is resolved at the link stage (patch 0003)
    -I"$STAGING/foundation/multimedia/image_framework/interfaces/innerkits/include"
    # pixel_map header chain tail: color_manager + skia m133 headers —
    # include-path-only constraint, no skia code compiled or linked
    -I"$STAGING/foundation/graphic/graphic_2d/utils/color_manager/export"
    -I"$STAGING/third_party/skia/m133"
    -I"$STAGING/third_party/skia/m133/include"
    -I"$STAGING/foundation/bundlemanager/bundle_framework/common/log/include"
    -I"$STAGING/foundation/window/window_manager/window_scene/interfaces/innerkits/include"
    # wm innerkits headers (StartOptions carries window animation options);
    # re-homed into the wm shim at stage 6.3
    -I"$STAGING/foundation/window/window_manager/interfaces/innerkits/wm"
    -I"$STAGING/third_party/jsoncpp/include"
    -I"$RDB/interfaces/inner_api/rdb/include"
    -I"$RDB/interfaces/inner_api/dataability/include"
    -I"$RDB/interfaces/inner_api/appdatafwk/include"
    -I"$RDB/frameworks/native/rdb/include"
    -I"$RDB/frameworks/native/dataability/include"
    # real dataobs_manager headers (IDataAbilityObserver with the interface
    # descriptor macros — the preferences/ mock copy lacks them)
    -I"$ART/interfaces/inner_api/dataobs_manager/include"
    # rdb logging (namespace Rdb single-arg LOG_* macros) + kv_store common
    # ITypesUtil (values_bucket.cpp serialization helper)
    -I"$RDB/frameworks/common/include"
    # config_policy (AAFwk::JsonUtils config file lookup) + kv_store
    # databaseutils (OHOS::DATABASE_UTILS Acl, used by rdb sqlite_utils)
    -I"$STAGING/base/customization/config_policy/interfaces/inner_api/include"
    -I"$STAGING/foundation/distributeddatamgr/kv_store/databaseutils/include"
    # distributeddb + sqlite headers (rdb sqlite_utils / raw_data_parser)
    -I"$STAGING/foundation/distributeddatamgr/kv_store/frameworks/libs/distributeddb/include"
    -I"$STAGING/foundation/distributeddatamgr/kv_store/frameworks/libs/distributeddb/interfaces/include"
    -I"$STAGING/foundation/distributeddatamgr/kv_store/frameworks/libs/distributeddb/interfaces/include/relational"
    -I"$STAGING/third_party/sqlite/include"
    -I"$RDB/frameworks/native/dfx/include"
    -I"$STAGING/foundation/distributeddatamgr/kv_store/frameworks/common"
    -I"$STAGING/skia_compat/include"
    -I"$STAGING/skia_compat"
    # sibling shim exported headers
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/param"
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

# SUPPORT_SCREEN / SUPPORT_GRAPHICS: rk3568 device build defines them —
# transaction code sets and parcel layouts must mirror the server side.
MOD_DEFS=(-DSUPPORT_SCREEN -DSUPPORT_GRAPHICS)

# OH builds the ability/want libs WITH exceptions (array_wrapper.cpp etc. use
# try/catch); flip -fno-exceptions -> -fexceptions for this module to match
# the native build (compile-align discipline). -fno-rtti stays (hard rule).
ABILITY_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    ABILITY_CXX_BASE+=("$f")
done
# OH headers cross-include each other bare-named from sibling subdirs
# (bundlemgr/ <-> app_control/, status_bar_delegate/, mission/ ...) — add
# every include subdir of these trees wholesale instead of chasing one by one.
for d in "$STAGING"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/*/ \
         "$STAGING"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/include/*/ \
         "$ART"/interfaces/inner_api/ability_manager/include/*/ \
         "$ART"/interfaces/inner_api/app_manager/include/*/ \
         "$ART"/services/abilitymgr/include/*/; do
    [ -d "$d" ] && MOD_INC+=(-I"${d%/}")
done

ABILITY_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}"   "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
ABILITY_CXXFLAGS=( "${ABILITY_CXX_BASE[@]}"   "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" ABILITY_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" ABILITY_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_begetutil -loh_kit_ipc -loh_kit_samgr
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_ability.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
