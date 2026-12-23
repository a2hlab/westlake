#!/bin/bash
# ============================================================================
# compile_oh_kit_bms.sh — stage 6.2: liboh_kit_bms.so
# (Direction 2 / Bionic. Template: compile_oh_kit_ability.sh / shim_env.sh.)
#
# Contents (impl plan 6.2 bundle_framework):
#   outbound : IBundleMgr client proxy (bundle_mgr_proxy.cpp whole TU — the
#              adapter uses GetBundleInfo / GetApplicationInfo / GetBundleInfos
#              / QueryAbilityInfos / GetUidByBundleName via
#              package-manager/jni/oh_bundle_mgr_client.cpp)
#   dragged  : default_app_proxy.cpp + quick_fix_manager_proxy.cpp — their
#              headers carry `static inline BrokerDelegator<...>`, so any TU
#              including bundle_mgr_proxy.h instantiates both proxies;
#              param_validator.cpp (proxy-internal argument checks);
#              app_log_wrapper.cpp (AppLogWrapper::JudgeLevel etc.);
#              api_cache_manager.cpp (safwk — GetBundleInfoForSelf cache).
#   values   : BundleInfo / ApplicationInfo / AbilityInfo / Want serialization
#              are NOT compiled here — they live in liboh_kit_ability
#              (appexecfwk_base whole-dir set); this library links against it.
#
# Defines mirror the rk3568 device build of appexecfwk_core (harvested from
# out/rk3568/obj/.../appexecfwk_core.ninja, 2026-08-07):
#   BUNDLE_FRAMEWORK_{APP_CONTROL,BUNDLE_RESOURCE,DEFAULT_APP,GRAPHICS,
#   OVERLAY_INSTALLATION,QUICK_FIX} + GLOBAL_RESMGR_ENABLE + SUPPORT_GRAPHICS
#   + APP_USE_ARM + APP_LOG_TAG="BMS" + LOG_DOMAIN=0xD001120.
#   (__MUSL__ / FFRT_* / toolchain defines deliberately NOT mirrored; the
#   single ffrt use is removed by patches/0001 — see that patch header.)
#
# Include strategy: this module's own staging (src-bms) carries only the
# appexecfwk_core closure; appexecfwk_base / ability_base / gen-idl headers
# come from the ability module's staging (src-ability), which build_oh_kit.sh
# stages earlier in the roster — single source for shared headers, no drift.
#
# Source:   src/framework/oh-kit/bms/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_bms.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=bms).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/bms"
STAGING="$SHIM_OUT/src-bms"
OBJDIR="$SHIM_OUT/obj-bms"
OUT_SO="$SHIM_OUT/liboh_kit_bms.so"
SONAME="liboh_kit_bms.so"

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
[ -d "$ABILITY_STG" ] || { log_error "src-ability staging missing — ability must be staged before bms"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

BF="$STAGING/foundation/bundlemanager/bundle_framework"
CORE="$BF/interfaces/inner_api/appexecfwk_core"
SW="$STAGING/foundation/systemabilitymgr/safwk"
ABF="$ABILITY_STG/foundation/bundlemanager/bundle_framework"
ABASE="$ABILITY_STG/foundation/ability/ability_base"

SRCS=(
    "$CORE/src/bundlemgr/bundle_mgr_proxy.cpp"
    "$ABF/interfaces/inner_api/appexecfwk_core/src/bundlemgr/bundle_installer_proxy.cpp"
    "$ABF/interfaces/inner_api/appexecfwk_core/src/bundlemgr/bundle_stream_installer_proxy.cpp"
    "$ABF/interfaces/inner_api/appexecfwk_core/src/bundlemgr/status_receiver_host.cpp"
    "$ABF/common/utils/src/bundle_memory_guard.cpp"
    "$CORE/src/bundlemgr/param_validator.cpp"
    # 7.0.0.39: bundle_mgr_proxy.cpp constructs LocalPluginInstallerProxy
    "$CORE/src/bundlemgr/local_plugin_installer_proxy.cpp"
    # 7.0.0.39: constructed by local_plugin_installer_proxy.cpp
    "$CORE/src/bundlemgr/local_plugin_stream_installer_proxy.cpp"
    "$CORE/src/default_app/default_app_proxy.cpp"
    "$CORE/src/quick_fix/quick_fix_manager_proxy.cpp"
    "$BF/common/log/src/app_log_wrapper.cpp"
    # quick_fix_manager_proxy.cpp calls BundleFileUtil::CheckFilePath.
    # Pristine carries the UPSTREAM original (the on-ECS copy is patched by
    # ohos_patches for the OH-side install chain — .adapter_orig taken).
    "$BF/common/utils/src/bundle_file_util.cpp"
    "$SW/services/safwk/src/api_cache_manager.cpp"
)

MOD_INC=(
    -I"$CORE/include"
    -I"$CORE/include/bundlemgr"
    -I"$BF/common/log/include"
    -I"$BF/common/utils/include"
    -I"$ABF/common/utils/include"
    -I"$SW/interfaces/innerkits/safwk"
    -I"$SW/services/safwk/include"
    # shared headers from the ability staging (value types + gen-idl closure)
    -I"$ABF/interfaces/inner_api/appexecfwk_base/include"
    -I"$ABILITY_STG/gen-idl/appexecfwk_core"
    -I"$ABASE/interfaces/kits/native/want/include"
    -I"$ABASE/interfaces/kits/native/uri/include"
    -I"$ABASE/interfaces/inner_api/base/include"
    # bundle_event_callback_interface.h includes common_event_data.h bare-named
    -I"$ABILITY_STG/base/notification/common_event_service/interfaces/inner_api"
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
    # 7.0.0.39: bundle_file_util.cpp includes "parameter.h" (begetutil syspara)
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
)
# OH headers cross-include bare-named from sibling subdirs — add every include
# subdir of the core tree and the shared base tree wholesale.
for d in "$CORE"/include/*/ \
         "$ABF"/interfaces/inner_api/appexecfwk_base/include/*/; do
    [ -d "$d" ] && MOD_INC+=(-I"${d%/}")
done

MOD_DEFS=(
    -DAPP_USE_ARM
    -DBUNDLE_FRAMEWORK_APP_CONTROL
    -DBUNDLE_FRAMEWORK_BUNDLE_RESOURCE
    -DBUNDLE_FRAMEWORK_DEFAULT_APP
    -DBUNDLE_FRAMEWORK_GRAPHICS
    -DBUNDLE_FRAMEWORK_OVERLAY_INSTALLATION
    -DBUNDLE_FRAMEWORK_QUICK_FIX
    -DGLOBAL_RESMGR_ENABLE
    -DSUPPORT_GRAPHICS
    -DAPP_LOG_TAG='"BMS"'
    -DLOG_DOMAIN=0xD001120
)

# OH builds bundle_framework WITH exceptions (json_util try/catch); flip
# -fno-exceptions -> -fexceptions to match the native build (compile-align
# discipline, same as the ability module). -fno-rtti stays (hard rule).
BMS_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    BMS_CXX_BASE+=("$f")
done

BMS_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
BMS_CXXFLAGS=( "${BMS_CXX_BASE[@]}"     "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" BMS_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" BMS_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_ipc -loh_kit_samgr -loh_kit_ability \
    -loh_kit_begetutil   # 7.0.0.39: OHOS::system::GetIntParameter (param_wrapper.cpp)
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_bms.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
