#!/bin/bash
# ============================================================================
# compile_oh_kit_thermal.sh — stage 6.8-THERMAL: liboh_kit_thermal.so
# (Direction 2 / Bionic. Template: compile_oh_kit_power.sh.)
#
# Contents (thermal domain, doc/design/sub-service/thermal_service_adapter_design_v3.html):
#   outbound : ThermalMgrClient (SA thermal_manager) + idl-generated
#              ThermalSrvProxy — GetThermalLevel / GetThermalSensorTemp,
#              Subscribe/UnSubscribe ThermalLevel + ThermalTemp callbacks
#   inbound  : ThermalLevelCallbackStub / ThermalTempCallbackStub — this module
#              RECEIVES OH callbacks, unlike oh-kit/power which only sends
#   values   : ThermalSrvSensorInfo Marshalling
#
# Why this module exists at all: AOSP's SystemServiceRegistry builds
# PowerManager from BOTH the "power" and the "thermalservice" binders, so the
# power domain cannot be verified end to end until thermalservice is routed.
#
# Scope decisions (design doc ch4), each a deliberate exclusion, not a cut:
#   - thermal_action_callback_stub.cpp NOT compiled: OH's action callback is the
#     server's policy-dispatch face (SetScene / UpdateThermalPolicy); Android's
#     IThermalService has no counterpart, so it has zero consumers here.
#   - the three services/zidl *_proxy.cpp NOT compiled: those are the SENDING
#     side of the callbacks, which lives in the OH service, not in a client.
#   - thermal_mgr_listener.cpp NOT compiled: an OH convenience wrapper around
#     the level callback; our JNI subclasses the stub directly.
#   - frameworks/native/thermal_level_callback_stub.cpp NOT compiled: it is a
#     SECOND definition of the same class that no BUILD.gn in the OH tree
#     references.  Compiling it alongside the zidl copy would be a duplicate
#     symbol / ODR violation.  See patches/0001 for how it is used as evidence.
#
# Build-order dependency: the ability module must be STAGED first.
#   thermal_srv_sensor_info.h includes ability_info.h (the GN target's
#   bundle_framework:appexecfwk_base external_dep).  Nothing in this module's
#   TU set references AppExecFwk or AbilityInfo, but the include lives in an
#   OH header and pristine/ is read-only, so it is satisfied through include
#   paths taken from src-ability rather than by editing OH source.  No
#   -loh_kit_ability: the symbol reference count is zero, and an empty
#   DT_NEEDED would be a dependency with no semantics behind it.
#   (ALL_TARGETS already lists ability well before thermal.)
#
# Source:   src/framework/oh-kit/thermal/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_thermal.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=thermal).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/thermal"
STAGING="$SHIM_OUT/src-thermal"
OBJDIR="$SHIM_OUT/obj-thermal"
OUT_SO="$SHIM_OUT/liboh_kit_thermal.so"
SONAME="liboh_kit_thermal.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_ipc.so liboh_kit_samgr.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build earlier roster targets first"; exit 1; }
done
ABILITY_STG="$SHIM_OUT/src-ability"
[ -d "$ABILITY_STG" ] || { log_error "src-ability staging missing — ability must be staged before thermal"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

TM="$STAGING/base/powermgr/thermal_manager"
GEN="$STAGING/gen-idl/thermal_manager"

# The unreferenced duplicate must not reach the compiler even by accident.
rm -f "$TM/frameworks/native/thermal_level_callback_stub.cpp"

SRCS=(
    "$TM/frameworks/native/thermal_mgr_client.cpp"
    "$TM/frameworks/native/thermal_srv_sensor_info.cpp"
    "$TM/services/zidl/src/thermal_level_callback_stub.cpp"
    "$TM/services/zidl/src/thermal_temp_callback_stub.cpp"
    "$GEN/thermal_srv_proxy.cpp"
)

# Mirrors the device thermalsrv_client configs: thermalmgr_ipc_public_config
# (inner_api/native/include + services/zidl/include + target_gen_dir) and
# utils_config (utils/native/include).
MOD_INC=(
    -I"$TM/interfaces/inner_api/native/include"
    -I"$TM/services/zidl/include"
    -I"$TM/utils/native/include"
    -I"$TM/frameworks/native"
    -I"$GEN"
    # thermal_srv_sensor_info.h -> ability_info.h -> extension_ability_info.h
    # -> skill.h -> want.h ...  This is the same appexecfwk_base header closure
    # that compile_oh_kit_bms.sh and compile_oh_kit_form.sh already use; taken
    # verbatim from there so the three modules converge on one set.
    -I"$ABILITY_STG/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include"
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/kits/native/want/include"
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/kits/native/uri/include"
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/inner_api/base/include"
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/inner_api/log/include"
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
while IFS= read -r d; do MOD_INC+=(-I"$d"); done < <(
    find "$TM" "$GEN" -type f -name '*.h' -printf '%h\n' 2>/dev/null | sort -u
)

MOD_DEFS=()

# OH client code uses try/catch; the shared shim base compiles with
# -fno-exceptions, so override it here — same as compile_oh_kit_power.sh.
THM_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    THM_CXX_BASE+=("$f")
done

THM_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
THM_CXXFLAGS=( "${THM_CXX_BASE[@]}"     "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" THM_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" THM_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_ipc -loh_kit_samgr
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_thermal.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
