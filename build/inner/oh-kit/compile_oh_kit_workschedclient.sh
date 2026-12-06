#!/bin/bash
# ============================================================================
# compile_oh_kit_workschedclient.sh — stage 6.8-WORKSCHED: liboh_kit_workschedclient.so
# (Direction 2 / Bionic. Template: compile_oh_kit_netconn.sh / shim_env.sh.)
#
# Contents (jobscheduler domain, jobscheduler_adapter_design_v3):
#   outbound : WorkSchedulerSrvClient (SA 1904) + idl-generated
#              WorkSchedServiceProxy — StartWork / StopWork / ObtainAllWorks
#   values   : WorkInfo / WorkCondition Marshalling
#
# Tiny module: 3 TUs mirroring the device workschedclient ninja exactly.
#
# Source:   src/framework/oh-kit/workschedclient/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_workschedclient.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh --target=workschedclient).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/workschedclient"
STAGING="$SHIM_OUT/src-workschedclient"
OBJDIR="$SHIM_OUT/obj-workschedclient"
OUT_SO="$SHIM_OUT/liboh_kit_workschedclient.so"
SONAME="liboh_kit_workschedclient.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_ipc.so liboh_kit_samgr.so liboh_kit_ability.so liboh_kit_accesstoken.so liboh_kit_begetutil.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build earlier roster targets first"; exit 1; }
done
ABILITY_STG="$SHIM_OUT/src-ability"
[ -d "$ABILITY_STG" ] || { log_error "src-ability staging missing — ability must be staged before workschedclient"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

WS="$STAGING/foundation/resourceschedule/work_scheduler"
GEN="$STAGING/gen-idl/work_scheduler"

SRCS=(
    "$WS/frameworks/src/work_info.cpp"
    # 7.0.0.39: parcelables carried by iwork_sched_service.h
    "$WS/frameworks/src/background_loader_task_info.cpp"
    "$WS/frameworks/src/frequency_info.cpp"
    "$WS/frameworks/src/workscheduler_srv_client.cpp"
    "$GEN/work_sched_service_proxy.cpp"
    # work_sched_utils.cpp deliberately NOT compiled — dependency magnet
    # (os_account / tokenid_kit / bundle_mgr_proxy); its single consumed
    # function (GetCurrentTimeMs) is inlined into work_info.cpp by patch 0001.
)

MOD_INC=(
    -I"$WS/frameworks/include"
    -I"$WS/interfaces/inner_api"
    -I"$GEN"
    # tokenid_kit.h (work_sched_utils system-app check) from the accesstoken staging
    -I"$SHIM_OUT/src-accesstoken/base/security/access_token/interfaces/innerkits/accesstoken/include"
    # parameters.h (syspara) from the begetutil pristine
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
    # WorkInfo carries WantParams — want faces from the ability staging
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/kits/native/want/include"
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/kits/native/uri/include"
    -I"$ABILITY_STG/foundation/ability/ability_base/interfaces/inner_api/base/include"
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
    find "$WS" "$GEN" -type f -name '*.h' -printf '%h\n' 2>/dev/null | sort -u
)

MOD_DEFS=(
    -DAPP_USE_ARM
)

WSC_CXX_BASE=()
for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
    [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
    WSC_CXX_BASE+=("$f")
done

WSC_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
WSC_CXXFLAGS=( "${WSC_CXX_BASE[@]}"     "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" WSC_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" WSC_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -loh_kit_utils -loh_kit_hilog -loh_kit_begetutil -loh_kit_ipc -loh_kit_samgr -loh_kit_ability -loh_kit_accesstoken
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_workschedclient.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
