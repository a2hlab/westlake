#!/bin/bash
# ============================================================================
# compile_oh_kit_samgr.sh — stage 5.5: liboh_kit_samgr.so
# (Direction 2 / Bionic. Template: compile_oh_kit_cutils.sh / shim_env.sh.)
#
# Contents: OH samgr client — SystemAbilityManagerClient / GetSystemAbility
# (binder context manager, handle 0). Source list = the measured samgr_proxy
# closure: the full
# samgr_proxy frameworks source list + lsamgr + service_registry +
# dynamic_cache (declared in samgr_proxy headers, param-backed invalidation
# via begetutil).
#
# Adapter接入点: 4 (window/ability/appmgr/bundle each obtain their SA).
# Acceptance (device batch): GetSystemAbility(4606) + an interface-token
# probe that the server authenticates (ohkit_selftest samgr section).
#
# Source:   src/framework/oh-kit/samgr/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_samgr.so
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

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/samgr"
STAGING="$SHIM_OUT/src-samgr"
OBJDIR="$SHIM_OUT/obj-samgr"
OUT_SO="$SHIM_OUT/liboh_kit_samgr.so"
SONAME="liboh_kit_samgr.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_begetutil.so liboh_kit_ipc.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build its module first"; exit 1; }
done

shim_stage_module "$MOD_DIR" "$STAGING"

SAMGR="$STAGING/foundation/systemabilitymgr/samgr"

SRCS=(
    "$SAMGR/interfaces/innerkits/dynamic_cache/src/dynamic_cache.cpp"
    "$SAMGR/frameworks/native/source/system_ability_load_callback_stub.cpp"
    "$SAMGR/frameworks/native/source/system_ability_manager_proxy.cpp"
    "$SAMGR/frameworks/native/source/system_ability_on_demand_event.cpp"
    "$SAMGR/frameworks/native/source/system_ability_status_change_stub.cpp"
    "$SAMGR/frameworks/native/source/system_process_status_change_stub.cpp"
    "$SAMGR/services/lsamgr/src/local_ability_manager_proxy.cpp"
    "$SAMGR/services/lsamgr/src/local_abilitys.cpp"
    "$SAMGR/services/samgr/native/source/service_registry.cpp"
)

IPCM="$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc"
HITR="$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/base/hiviewdfx/hitrace"

MOD_INC=(
    -I"$SAMGR/interfaces/innerkits/samgr_proxy/include"
    -I"$SAMGR/interfaces/innerkits/dynamic_cache/include"
    -I"$SAMGR/interfaces/innerkits/lsamgr"
    -I"$SAMGR/interfaces/innerkits/common/include"
    -I"$SAMGR/services/samgr/native/include"
    -I"$SAMGR/services/lsamgr/include"
    -I"$SAMGR/utils/native/include"
    # sibling shim exported headers
    -I"$IPCM/interfaces/innerkits/ipc_core/include"
    -I"$IPCM/utils/include"
    -I"$HITR/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/third_party/json/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
)

MOD_DEFS=(-DSAMGR_PROXY)

SAMGR_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}"   "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
SAMGR_CXXFLAGS=( "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" SAMGR_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" SAMGR_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" -loh_kit_utils -loh_kit_hilog -loh_kit_begetutil -loh_kit_ipc
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_samgr.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
