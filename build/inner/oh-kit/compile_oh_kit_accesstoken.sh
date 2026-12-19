#!/bin/bash
# ============================================================================
# compile_oh_kit_accesstoken.sh — stage 6.8-ACCESSTOKEN: liboh_kit_accesstoken.so
# (Direction 2 / Bionic. Template: compile_oh_kit_netconn.sh / shim_env.sh.)
#
# Contents (appops domain, appops_adapter_design_v3):
#   outbound : AccessTokenKit (VerifyAccessToken / GetHapTokenID via
#              AccessTokenManagerClient + idl-generated manager proxy) and
#              PrivacyKit (AddPermissionUsedRecord / Start/StopUsingPermission
#              via PrivacyManagerClient + idl-generated manager proxy);
#              token_setproc (GetSelfTokenID syscall wrapper)
#   values   : frameworks/accesstoken + frameworks/privacy parcels
#              (HapTokenInfo / PermissionUsedRecord ... wire faces)
#
# Relationship to oh-kit/appsec: appsec carries only HapDomainSetcontext +
# SetSelfTokenID (zygote child specialization); this module carries the full
# query/accounting client the appops bridge needs.  Overlapping token_setproc
# symbols are identical source — first-loaded wins, benign.
#
# Source:   src/framework/oh-kit/accesstoken/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_accesstoken.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=accesstoken).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/accesstoken"
STAGING="$SHIM_OUT/src-accesstoken"
OBJDIR="$SHIM_OUT/obj-accesstoken"
OUT_SO="$SHIM_OUT/liboh_kit_accesstoken.so"
SONAME="liboh_kit_accesstoken.so"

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

AT="$STAGING/base/security/access_token"
GEN="$STAGING/gen-idl/access_token"

SRCS=(
    "$GEN/services/accesstokenmanager/idl/access_token_manager_proxy.cpp"
    "$GEN/services/accesstokenmanager/idl/idl_common.cpp"
    "$GEN/services/privacymanager/privacy_manager_proxy.cpp"
)
# accesstoken innerkits: EXACT device libaccesstoken_sdk TU set (the src dir
# also carries accesstoken_compat_* variants that redefine the same symbols —
# the device build compiles one variant per lib, mirror it).
SRCS+=(
    "$AT/interfaces/innerkits/accesstoken/src/accesstoken_callbacks.cpp"
    "$AT/interfaces/innerkits/accesstoken/src/accesstoken_callback_stubs.cpp"
    "$AT/interfaces/innerkits/accesstoken/src/accesstoken_death_recipient.cpp"
    "$AT/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp"
    "$AT/interfaces/innerkits/accesstoken/src/accesstoken_manager_client.cpp"
    "$AT/interfaces/innerkits/accesstoken/src/perm_state_change_callback_customize.cpp"
)
for f in "$AT"/interfaces/innerkits/privacy/src/*.cpp \
         "$AT"/interfaces/innerkits/token_setproc/src/*.cpp \
         "$AT"/interfaces/innerkits/token_setproc/src/*.c \
         "$AT"/frameworks/accesstoken/src/*.cpp \
         "$AT"/frameworks/privacy/src/*.cpp \
         "$AT"/frameworks/common/src/*.cpp \
         "$AT"/services/common/proxy_death/src/*.cpp; do
    [ -f "$f" ] && SRCS+=("$f")
done

MOD_INC=(
    -I"$AT/interfaces/innerkits/accesstoken/include"
    -I"$AT/interfaces/innerkits/privacy/include"
    -I"$AT/interfaces/innerkits/token_setproc/include"
    -I"$AT/frameworks/accesstoken/include"
    -I"$AT/frameworks/privacy/include"
    -I"$AT/frameworks/common/include"
    -I"$GEN/services/accesstokenmanager/idl"
    -I"$GEN/services/privacymanager"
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
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/dynamic_cache/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/common/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/utils/native/include"
)
while IFS= read -r d; do MOD_INC+=(-I"$d"); done < <(
    find "$AT" "$GEN" -type f -name '*.h' -printf '%h\n' 2>/dev/null | sort -u
)

MOD_DEFS=(
    -DAPP_USE_ARM
    -DATM_BUILD_VARIANT_USER_ENABLE
)

ATK_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    ATK_CXX_BASE+=("$f")
done

ATK_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
ATK_CXXFLAGS=( "${ATK_CXX_BASE[@]}"     "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" ATK_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" ATK_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_begetutil -loh_kit_ipc -loh_kit_samgr
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_accesstoken.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
