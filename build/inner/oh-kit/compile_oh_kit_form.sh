#!/bin/bash
# ============================================================================
# compile_oh_kit_form.sh — batch 2 (appwidget domain): liboh_kit_form.so
# (Direction 2 / Bionic. Template: compile_oh_kit_ces.sh / compile_oh_kit_bms.sh.)
#
# Contents (IFormMgr client proxy closure — appwidget -> OH Form bridge):
#   outbound : IFormMgr client proxy (form_mgr_proxy.cpp whole TU — the adapter
#              calls GetRunningFormInfosByBundleName via
#              appwidget/jni over iface_cast<IFormMgr>(GetSystemAbility(403))).
#              Descriptor: u"ohos.appexecfwk.FormMgr". FormMgrProxy carries a
#              `static inline BrokerDelegator<FormMgrProxy>` in its header, so
#              any TU including form_mgr_proxy.h registers it for iface_cast.
#   values   : the form-specific value types the single-TU proxy marshals —
#              RunningFormInfo / FormJsInfo / FormInstance / FormInstancesFilter
#              / FormInfoFilter / FormProviderData / FormShareInfo / FormLockInfo
#              / FormMajorInfo / TemplateFormDetailInfo / FormAshmem.
#              FormInfo / FormStateInfo (appexecfwk_base) and Want are NOT
#              compiled here — they live in liboh_kit_ability; this lib links it.
#
# Trims (documented in patches/, not stubs — no faked behavior):
#   0001 form_mgr_proxy.h drops services/data_center/database/form_db_info.h
#        (FormDBInfo/FormRecord referenced nowhere in the proxy closure — that
#        include would drag the whole FMS server tree).
#   0002 form_instance.h adds <unordered_map> (used but only transitively
#        included via the now-dropped form_db_info.h -> nlohmann/json).
#   0003 form_js_info.cpp drops 3 dead includes (iservice_registry.h /
#        bundle_mgr_interface.h / os_account_manager.h — no symbol referenced).
#   0004 form_provider_data.cpp drops buffer_handle_parcel.h (no BufferHandle
#        symbol referenced; only Ashmem/FormAshmem are used).
#
# Defines: APP_USE_ARM only. fms_log_wrapper.h self-defines FMS_LOG_DOMAIN
#   (0xD001301) / FMS_LOG_TAG ("FormManagerService") under #ifndef guards, so
#   no log-tag define is passed (and none is missing -> no silenced TU).
#
# Interface value-type headers (form_info.h / form_state_info.h) and Want come
# from the ability module staging (src-ability) — single source, no drift
# (same pattern bms/ces use for appexecfwk_base).
#
# Source:   src/framework/oh-kit/form/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_form.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=form).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/form"
STAGING="$SHIM_OUT/src-form"
OBJDIR="$SHIM_OUT/obj-form"
OUT_SO="$SHIM_OUT/liboh_kit_form.so"
SONAME="liboh_kit_form.so"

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
[ -d "$ABILITY_STG" ] || { log_error "src-ability staging missing — ability must be staged before form"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

FORM="$STAGING/foundation/ability/form_fwk/interfaces/inner_api"
ABF="$ABILITY_STG/foundation/bundlemanager/bundle_framework"
ABASE="$ABILITY_STG/foundation/ability/ability_base"

SRCS=(
    "$FORM/src/form_mgr_proxy.cpp"
    "$FORM/src/running_form_info.cpp"
    "$FORM/src/form_js_info.cpp"
    "$FORM/src/form_instance.cpp"
    "$FORM/src/form_instances_filter.cpp"
    "$FORM/src/form_info_filter.cpp"
    "$FORM/src/form_provider_data.cpp"
    "$FORM/src/form_share_info.cpp"
    "$FORM/src/form_lock_info.cpp"
    "$FORM/src/form_major_info.cpp"
    "$FORM/src/template_form_detail_info.cpp"
    "$FORM/src/form_ashmem.cpp"
    # 7.0.0.39: SafeJsonParse, used by form_provider_data.cpp
    "$STAGING/foundation/ability/form_fwk/common/src/json_util_form.cpp"
)

MOD_INC=(
    -I"$FORM/include"
    # 7.0.0.39: form_provider_data.cpp includes json_util_form.h
    -I"$STAGING/foundation/ability/form_fwk/common/include"
    # value types + gen-idl closure from the ability staging (single source)
    -I"$ABF/interfaces/inner_api/appexecfwk_base/include"
    -I"$ABILITY_STG/gen-idl/appexecfwk_core"
    -I"$ABASE/interfaces/kits/native/want/include"
    -I"$ABASE/interfaces/kits/native/uri/include"
    -I"$ABASE/interfaces/inner_api/base/include"
    # sibling shim exported headers
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc/interfaces/innerkits/ipc_core/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc/utils/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/third_party/json/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/common/include"
)
# OH headers cross-include bare-named from sibling subdirs — add every include
# subdir of the module's own header tree wholesale (6.1 lesson).
for d in "$FORM"/include/*/; do
    [ -d "$d" ] && MOD_INC+=(-I"${d%/}")
done

MOD_DEFS=(
    -DAPP_USE_ARM
)

# form_fwk builds WITH exceptions in OH (json/want chain); flip
# -fno-exceptions -> -fexceptions to match the native build (compile-align
# discipline, same as bms/ces/ability). -fno-rtti stays (hard rule).
FORM_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    FORM_CXX_BASE+=("$f")
done

FORM_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
FORM_CXXFLAGS=( "${FORM_CXX_BASE[@]}"    "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" FORM_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" FORM_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_ipc -loh_kit_samgr -loh_kit_ability
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_form.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
