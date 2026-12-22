#!/bin/bash
# ============================================================================
# compile_oh_bridge.sh — stage 5.6: liboh_adapter_bridge.so
# (Direction 2 / Bionic, STAGED source sets — impl plan 5.6 / design §8.)
#
# This is the Direction-2 staged build of the adapter bridge. It does NOT
# touch build/inner/adapter/compile_oh_adapter_bridge.sh (the musl full
# build) — per the musl-baseline rule the musl pipeline stays intact as the regression
# baseline until the retirement table says otherwise.
#
# Staging mechanism (matches the OH_BRIDGE_STAGED gates in src/framework/app-bridge/core/jni):
#   STAGE_MODULES below lists the enabled modules. For each enabled module the
#   script adds -DOH_BRIDGE_MOD_<M>, the module's jni source files and its
#   liboh_kit_* link entries. Stage 5.6 enables NONE — core source set only:
#     core/jni/adapter_bridge.cpp        (staged: no mali preload, no OH-skia
#                                         codec bridge, no business register_*)
#     core/jni/oh_environment.cpp        (staged: OHEnvironment natives only)
#     core/jni/android_log_hilog_bridge.cpp (liblog logger → HiLogPrint)
#   Stage 6.x rounds append: ABILITY → activity/jni, WM → window/jni, ... —
#   each together with its compile_oh_kit_<mod>.sh product.
#
# libbc retirement (5.6 deliverable): nothing from src/framework/bionic-compat/
# participates here — APK .so loading belongs to the Bionic linker; the
# bcompat namespace/shadow-descriptor/sigchain-slot machinery has no
# Direction-2 build input at all. (The musl build keeps producing it until
# its own retirement step.)
#
# DT_NEEDED policy (closure gate below): Bionic core (libc/m/dl/c++) +
# liboh_kit_* + liblog.so (real AOSP liblog from out/aosp_lib/core; the
# android_log_hilog_bridge installs a logger that routes it into hilogd).
#
# Output: out/oh-kit/liboh_adapter_bridge.so
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_adapter.sh --target=liboh_adapter_bridge.so).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/../oh-kit/shim_env.sh"

CORE="$ADAPTER_ROOT/src/framework/app-bridge/core/jni"
BRIDGE_OUT="$ADAPTER_ROOT/out/app-bridge"
OBJDIR="$BRIDGE_OUT/obj-adapter_bridge"
OUT_SO="$BRIDGE_OUT/liboh_adapter_bridge.so"
SONAME="liboh_adapter_bridge.so"

# ---- staged module roster (6.x rounds append here as each shim lands) ----
# ABILITY (6.1): activity/jni + core/jni/oh_callback_handler.cpp, linked
# against liboh_kit_ability.so
# BMS (6.2): package-manager/jni/oh_bundle_mgr_client.cpp, linked against
# liboh_kit_bms.so.  Requires ABILITY in the roster: registration rides the
# D2-CL path and the value-type include set comes from the ABILITY branch.
# CES (6.8 broadcast): broadcast/jni source set, linked against
# liboh_kit_ces.so.  Requires ABILITY: the five CES natives live in
# activity_manager_adapter.cpp's JNINativeMethod table (registerReceiver
# rides ActivityManagerAdapter) and flip from staged-out(-1) to real impls
# when OH_BRIDGE_MOD_CES is defined.
# DATASHARE (6.8 contentprovider): contentprovider/jni source set, linked
# against liboh_kit_datashare.so; register_ContentProviderBridge rides
# JNI_OnLoad (BCP class) and initDataShareJniCache's gate opens.
# STORAGE (6.8 storage): storage/jni single TU — pure POSIX + hilog, no kit
# library; serves StorageManagerAdapter (routed via the 6.9 install point).
# CONNECTIVITY (6.8 connectivity): connectivity/jni TU, linked against
# liboh_kit_netconn.so; register_ConnectivityManagerAdapter's existing gate
# opens with the macro.
# APPOPS (6.8 appops): appops/jni TU, linked against liboh_kit_accesstoken.so.
# JOBSCHED (6.8 jobscheduler): jobscheduler/jni TU, linked against
# liboh_kit_workschedclient.so.
# MMI (6.6 input): window/jni's three input TUs, linked against liboh_kit_mmi.so.
# Without it adapter.window.InputManagerAdapter has no natives, so
# InputManagerGlobal.getInstance() yields null and the first KeyCharacterMap.load
# (PhoneWindow.preparePanel) NPEs the UI thread.
#
# The client half of oh-kit/mmi (libmmi-client + libmmi-util, stage 6.6) supplies
# the four symbols this module links against: InputManager::GetInstance /
# SetWindowInputEventConsumer / GetDeviceIds / GetDevice.  Direction 1 got them
# by linking "input:libmmi-client" in GN; a Bionic process cannot link the
# device's musl build, hence the source port.
# AUDIO (audio_adapter_design_v3 ch5/ch6): audio/jni + vendored gen-aidl AIDL layer; in-process
# media.audio_policy / media.audio_flinger (see the AUDIO case below).
# SENSOR (sensor_adapter_design_v3 ch5/ch6): sensor/jni single TU subclassing BnSensorServer from
# libsensor.so; in-process "sensorservice" (see the SENSOR case below).
# MEDIA (video_decode_adapter_design_v3 ch5): media/jni single TU subclassing the
# NDK-AIDL BnResourceManagerService from libmedia.so; in-process
# "media.resource_manager" (see the MEDIA case below).
# POWER (power domain): power/jni single TU over PowerMgrClient / RunningLock
# (SA 3301) via liboh_kit_power; backs adapter.power.PowerManagerAdapter.
# THERMAL (thermal domain): thermal/jni single TU over ThermalMgrClient via
# liboh_kit_thermal; backs adapter.thermal.ThermalManagerAdapter, which the
# AOSP PowerManager fetcher needs alongside the power binder.
# CAMERA (camera_adapter_design_v3 C-1): camera/jni over the OH camera_service
# (SA 3008) IDL proxies in liboh_kit_camera; backs
# adapter.camera.CameraServiceAdapter — camera2's whole service face is a Java
# binder, so enumeration + characteristics are answered in-process.
# GRALLOC (graphics_rendering_design_v3 第 6 章 ch6): gralloc/jni + gralloc/common, subclassing the NDK-AIDL
# BnAllocator (V2) from android.hardware.graphics.allocator-V2-ndk.so; in-process
# "android.hardware.graphics.allocator.IAllocator/default" (see the GRALLOC case below).
# Requires WM in the roster: its surface staging include set and -loh_kit_surface.
# TRUST (trust_adapter_design_v3 ch3): trust/jni single TU, a port of two
# ScreenLockManagerProxy calls (IS_SCREEN_LOCKED / IS_SECURE_MODE, SA 3704) over
# the core ipc + samgr kits only; backs adapter.trust.TrustManagerAdapter.
# BATTERY (R-ADP-073): battery/jni single TU, a port of the BatterySrvProxy getters
# (SA 3302) over the core ipc + samgr kits only (battery_srv_wire.h); backs
# adapter.battery.BatteryState.
STAGE_MODULES=(ABILITY BMS FORM CES DATASHARE STORAGE CONNECTIVITY APPOPS JOBSCHED POWER THERMAL BATTERY WM MMI IMF AUDIO SENSOR MEDIA CAMERA GRALLOC TRUST)

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$BRIDGE_OUT" "$OBJDIR"

for dep in liboh_kit_utils.so liboh_kit_hilog.so liboh_kit_begetutil.so liboh_kit_ipc.so liboh_kit_samgr.so; do
    [ -f "$SHIM_OUT/$dep" ] || { log_error "$dep missing — build stage 5.x first"; exit 1; }
done
AOSP_LIBLOG_DIR="$ADAPTER_ROOT/out/aosp_lib/core"
[ -f "$AOSP_LIBLOG_DIR/liblog.so" ] || { log_error "out/aosp_lib/core/liblog.so missing (build_aosp_lib --group=core)"; exit 1; }

# ---- OH kit dependency presence check ----------------------------------------
# Ensure required optional oh-kit shared libraries have been built into $SHIM_OUT
# when their module is enabled in STAGE_MODULES (symbol closure is validated
# downstream by build/verify_symbol_closure.sh).
_oh_kit_require() {  # <kit-file> <roster-module>
    case " ${STAGE_MODULES[*]} " in *" $2 "*) ;; *) return 0 ;; esac
    local p="$SHIM_OUT/$1"
    [ -s "$p" ] || { log_error "$1 missing — build oh-kit first (build/build_oh_kit.sh)"; exit 1; }
}
_oh_kit_require liboh_kit_thermal.so THERMAL
_oh_kit_require liboh_kit_power.so   POWER

# ---- core source set (module sets appended by the roster loop below) ----
# CXX20_SRCS: TUs vendored verbatim from AOSP that AOSP itself builds with its
# default C++ standard (soong CppDefaultStdVersion = gnu++20 on cp2a); compiled
# in a dedicated pass below with -std=gnu++20 instead of the bridge-wide C++17.
CXX20_SRCS=()
SRCS=(
    "$CORE/adapter_bridge.cpp"
    "$CORE/oh_environment.cpp"
    # Adapter log switch gate (debug_bridge_design_v3.html, stage 0):
    # OhAdapterLogThreshold / OhAdapterLogOn resolve the hilog level parameters
    # (type tag > domain > global, item default) via liboh_kit_begetutil.
    "$CORE/oh_adapter_log_gate.cpp"
    # T174: ServiceManagerProxy.getNativeServiceManager re-routed to OHServiceManager.
    "$CORE/service_manager_proxy_bridge.cpp"
    # android_log_hilog_bridge.cpp REMOVED (2026-08-07): its constructor called
    # __android_log_set_logger, overriding the logger installed by the
    # impersonated liblog (oh_hilog_transport.cpp) and creating a second hilogd
    # socket writer via liboh_kit_hilog — violating the single-writer hard rule
    # (oh_interface_bionic_impl_design_v3.html "全进程唯一写端").  liblog logging
    # now stays on the oh_hilog_transport path.  -loh_kit_hilog stays linked
    # for the core TUs' direct HiLogPrint calls (convergence tracked separately).
)

ABILITY_PRISTINE="$ADAPTER_ROOT/src/framework/oh-kit/ability/pristine"
ART_P="$ABILITY_PRISTINE/foundation/ability/ability_runtime"
ABASE_P="$ABILITY_PRISTINE/foundation/ability/ability_base"

STAGE_DEFS=(-DOH_BRIDGE_STAGED)
STAGE_LIBS=()
STAGE_INC=()
for m in "${STAGE_MODULES[@]}"; do
    STAGE_DEFS+=("-DOH_BRIDGE_MOD_${m}")
    case "$m" in
        ABILITY)
            # 6.1: activity jni source set + the callback handler that owns the
            # three reverse-stub adapters (AppScheduler / AbilityScheduler /
            # AbilityConnection).
            for f in "$ADAPTER_ROOT"/src/framework/app-bridge/activity/jni/*.cpp; do SRCS+=("$f"); done
            SRCS+=("$CORE/oh_callback_handler.cpp")
            # AppSchedulerBridge.nativeParseManifestJson / nativeGetSysProp live
            # here (2026-08-06).  Direction 1 had them in the process too
            # (appspawnx_runtime.cpp:651-720 registered them explicitly); without
            # them applyManifestFieldsToAppInfoLocal throws UnsatisfiedLinkError,
            # so ApplicationInfo keeps a null sourceDir/dataDir and
            # LoadedApk.makePaths NPEs before the activity is created.
            # Closure is just these three TUs (arsc_resolver is not on the path).
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/package-manager/jni/apk_manifest_jni.cpp")
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/package-manager/jni/apk_manifest_parser.cpp")
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/package-manager/jni/axml_parser.cpp")
            # apk_manifest_parser reads the APK with minizip.  libapk_installer.so
            # solves this by compiling minizip in directly (compile_apk_installer.sh
            # :108-115: the device libz exports no unz*/zip* symbols); do the same.
            # Sources come from the OH tree, not AOSP's: AOSP's copy is the
            # chromium layout whose unzip.h includes "third_party/zlib/zlib.h",
            # a path that does not exist in this tree.  Only the plain zlib API
            # (inflate/crc32) is consumed, so the Bionic libz.so linked below
            # satisfies it.
            SRCS+=("$OH_ROOT/third_party/zlib/contrib/minizip/unzip.c")
            SRCS+=("$OH_ROOT/third_party/zlib/contrib/minizip/ioapi.c")
            STAGE_INC+=(-I"$ADAPTER_ROOT/src/framework/app-bridge/package-manager/jni"
                        -I"$OH_ROOT/third_party/zlib/contrib/minizip"
                        -I"$OH_ROOT/third_party/zlib")
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/spawn" -lz)
            STAGE_LIBS+=(-loh_kit_ability)
            # Mirror compile_oh_kit_ability.sh MOD_DEFS (rk3568 device build
            # defines both).  Without them IAbilityManager loses the 11
            # SUPPORT_SCREEN virtuals -> every vtable slot index and the
            # RefBase vbase group offset shift by 44 bytes against
            # liboh_kit_ability.so (2026-08-06: bx 0 in IncStrongRef's
            # OnFirstStrongRef tail-dispatch).  STAGE_DEFS is build-wide;
            # audited safe: no other kit module's include closure has
            # SUPPORT_SCREEN-gated declarations.
            STAGE_DEFS+=(-DSUPPORT_SCREEN -DSUPPORT_GRAPHICS)
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/activity/jni"
                -I"$ART_P/interfaces/inner_api/ability_manager/include"
                -I"$ART_P/interfaces/inner_api/app_manager/include"
                -I"$ART_P/interfaces/inner_api/app_manager/include/appmgr"
                # dataobs headers come from the ability STAGING (patch 0001
                # adds the missing <variant> include to dataobs_mgr_changeinfo.h)
                # — the pristine copy fails to compile once the DATASHARE TU
                # pulls the changeinfo header into the bridge closure.
                -I"$SHIM_OUT/src-ability/foundation/ability/ability_runtime/interfaces/inner_api/dataobs_manager/include"
                -I"$ART_P/services/abilitymgr/include"
                -I"$ART_P/services/common/include"
                -I"$ABASE_P/interfaces/kits/native/want/include"
                -I"$ABASE_P/interfaces/kits/native/uri/include"
                -I"$ABASE_P/interfaces/kits/native/configuration/include"
                -I"$ABASE_P/interfaces/inner_api/base/include"
                -I"$ABASE_P/interfaces/inner_api/log/include"
                -I"$ABILITY_PRISTINE/foundation/distributeddatamgr/relational_store/interfaces/inner_api/rdb/include"
                -I"$ABILITY_PRISTINE/foundation/distributeddatamgr/relational_store/interfaces/inner_api/dataability/include"
                -I"$ABILITY_PRISTINE/foundation/distributeddatamgr/relational_store/interfaces/inner_api/appdatafwk/include"
                -I"$SHIM_OUT/src-ability/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include"
                -I"$ABILITY_PRISTINE/third_party/jsoncpp/include"
                -I"$ABASE_P/interfaces/kits/native/session_info/include"
                -I"$ART_P/interfaces/kits/native/ability/native"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/dynamic_cache/include"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/third_party/json/include"
            )
            for d in "$ART_P"/interfaces/inner_api/ability_manager/include/*/ \
                     "$ART_P"/interfaces/inner_api/app_manager/include/*/ \
                     "$ART_P"/services/abilitymgr/include/*/ \
                     "$SHIM_OUT/src-ability"/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/*/; do
                [ -d "$d" ] && STAGE_INC+=(-I"${d%/}")
            done
            ;;
        BMS)
            # 6.2: the six IBundleMgr query natives of PackageManagerAdapter.
            # Headers: the proxy face comes from the bms STAGING tree (patched:
            # 0001 removes the ffrt cache-stop), the shared value-type /
            # want / json / samgr faces are already on the include line from
            # the ABILITY branch (roster ordering guarantees ABILITY < BMS).
            [ -f "$SHIM_OUT/liboh_kit_bms.so" ] || { log_error "liboh_kit_bms.so missing — build --target=bms first"; exit 1; }
            BMS_STG="$SHIM_OUT/src-bms"
            [ -d "$BMS_STG" ] || { log_error "src-bms staging missing — build --target=bms first"; exit 1; }
            # NOT in SRCS: this TU parses Want JSON via nlohmann try/catch, so
            # it compiles with -fexceptions (like the whole bms/ability kits do)
            # in a dedicated pass after the main -fno-exceptions loop.
            BMS_CLIENT_TU="$ADAPTER_ROOT/src/framework/app-bridge/package-manager/jni/oh_bundle_mgr_client.cpp"
            # 2026-09-16 package cache invalidator: the change sources (CES
            # package events + own-token permission state) and the
            # cache_key.package_info nonce bump.  No try/catch, so it stays in
            # the main loop; its CES / accesstoken headers and libs come from
            # the CES / APPOPS branches (STAGE_INC / STAGE_LIBS are global and
            # the roster always carries both).
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/package-manager/jni/package_cache_invalidator.cpp")
            STAGE_LIBS+=(-loh_kit_bms)
            BMS_BF="$BMS_STG/foundation/bundlemanager/bundle_framework"
            STAGE_INC+=(
                -I"$BMS_BF/interfaces/inner_api/appexecfwk_core/include"
                -I"$BMS_BF/interfaces/inner_api/appexecfwk_core/include/bundlemgr"
                -I"$BMS_BF/common/log/include"
                -I"$BMS_STG/foundation/systemabilitymgr/safwk/interfaces/innerkits/safwk"
                # idl_tool-generated interface headers (IBundleMgrExt /
                # IVerifyManager) needed by bundle_mgr_interface.h signature
                # closure — vendored in the ability module (provenance in its
                # origin.txt).
                -I"$ABILITY_PRISTINE/gen-idl/appexecfwk_core"
                # bundle_event_callback_interface.h includes common_event_data.h
                -I"$ABILITY_PRISTINE/base/notification/common_event_service/interfaces/inner_api"
            )
            for d in "$BMS_BF"/interfaces/inner_api/appexecfwk_core/include/*/; do
                [ -d "$d" ] && STAGE_INC+=(-I"${d%/}")
            done
            # Same macro face as liboh_kit_bms.so (rk3568 appexecfwk_core
            # harvest) — the proxy headers this TU includes are macro-gated.
            STAGE_DEFS+=(-DBUNDLE_FRAMEWORK_APP_CONTROL -DBUNDLE_FRAMEWORK_BUNDLE_RESOURCE
                -DBUNDLE_FRAMEWORK_DEFAULT_APP -DBUNDLE_FRAMEWORK_GRAPHICS
                -DBUNDLE_FRAMEWORK_OVERLAY_INSTALLATION -DBUNDLE_FRAMEWORK_QUICK_FIX
                -DGLOBAL_RESMGR_ENABLE)
            ;;
        FORM)
            # 2026-08-19 appwidget: AppWidgetServiceAdapter.getAppWidgetIds ->
            # OH FormMgr (SA 403) GetRunningFormInfosByBundleName, via
            # liboh_kit_form.  The shared appexecfwk_base / want / base faces are
            # already on the include line from the ABILITY branch (roster ordering
            # ABILITY < FORM); only the form_fwk inner_api face is form-specific.
            # oh_form_mgr_client.cpp has no JSON/try-catch, so it stays in the
            # main -fno-exceptions SRCS loop (unlike bms's client TU).
            [ -f "$SHIM_OUT/liboh_kit_form.so" ] || { log_error "liboh_kit_form.so missing — build --target=form first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/appwidget/jni/oh_form_mgr_client.cpp")
            STAGE_LIBS+=(-loh_kit_form)
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/oh-kit/form/pristine/foundation/ability/form_fwk/interfaces/inner_api/include"
            )
            ;;
        CES)
            # 6.8 broadcast: the CES client + reverse subscriber adapter.
            # The five CES natives themselves live in activity_manager_adapter
            # .cpp (ABILITY set) and flip to real impls under this macro; the
            # include paths below serve those TUs too (STAGE_INC is global).
            [ -f "$SHIM_OUT/liboh_kit_ces.so" ] || { log_error "liboh_kit_ces.so missing — build --target=ces first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/broadcast/jni/oh_common_event_client.cpp")
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/broadcast/jni/common_event_subscriber_adapter.cpp")
            STAGE_LIBS+=(-loh_kit_ces)
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/broadcast/jni"
                -I"$ABILITY_PRISTINE/base/notification/common_event_service/interfaces/inner_api"
            )
            ;;
        DATASHARE)
            # 6.8 contentprovider: the DataShare client bridge.  The nine
            # ContentProviderBridge natives register via
            # register_ContentProviderBridge (startReg model) in JNI_OnLoad.
            [ -f "$SHIM_OUT/liboh_kit_datashare.so" ] || { log_error "liboh_kit_datashare.so missing — build --target=datashare first"; exit 1; }
            DS_STG="$SHIM_OUT/src-datashare"
            [ -d "$DS_STG" ] || { log_error "src-datashare staging missing — build --target=datashare first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/contentprovider/jni/oh_datashare_client.cpp")
            STAGE_LIBS+=(-loh_kit_datashare)
            # OH-parameter change source for parameter-backed Settings keys
            # (WatchParameter, liboh_kit_beget_proxy; D3.5-03).  Its natives
            # register from register_ContentProviderBridge.
            [ -f "$SHIM_OUT/liboh_kit_beget_proxy.so" ] || { log_error "liboh_kit_beget_proxy.so missing — build --target=beget_proxy first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/contentprovider/jni/oh_param_watcher.cpp")
            STAGE_LIBS+=(-loh_kit_beget_proxy)
            DS_DS="$DS_STG/foundation/distributeddatamgr/data_share"
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/contentprovider/jni"
                -I"$DS_DS/interfaces/inner_api/common/include"
                -I"$DS_DS/interfaces/inner_api/consumer/include"
                -I"$DS_DS/interfaces/inner_api/provider/include"
                -I"$DS_DS/frameworks/native/common/include"
                -I"$DS_STG/foundation/ability/ability_runtime/interfaces/inner_api/dataobs_manager/include"
                -I"$DS_STG/foundation/distributeddatamgr/kv_store/interfaces/innerkits/distributeddata/include"
                -I"$DS_STG/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include"
            )
            ;;
        STORAGE)
            # 6.8 storage: single pure-POSIX TU (stat/mkdir + hilog), no kit
            # dependency.  register_StorageManagerAdapter rides JNI_OnLoad.
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/storage/jni/oh_storage_manager_client.cpp")
            ;;
        CONNECTIVITY)
            # 6.8 connectivity: the NetConnClient bridge (18 natives + 6
            # reverse callbacks, oh_net_conn_client.cpp — already startReg-
            # convention with its own register_ function).
            [ -f "$SHIM_OUT/liboh_kit_netconn.so" ] || { log_error "liboh_kit_netconn.so missing — build --target=netconn first"; exit 1; }
            NC_STG="$SHIM_OUT/src-netconn"
            [ -d "$NC_STG" ] || { log_error "src-netconn staging missing — build --target=netconn first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/connectivity/jni/oh_net_conn_client.cpp")
            STAGE_LIBS+=(-loh_kit_netconn)
            NC_NM="$NC_STG/foundation/communication/netmanager_base"
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/connectivity/jni"
                -I"$NC_NM/interfaces/innerkits/netconnclient/include"
                -I"$NC_NM/interfaces/innerkits/netconnclient/include/proxy"
                -I"$NC_NM/interfaces/innerkits/include"
                -I"$NC_NM/interfaces/innerkits/netmanagernative/include"
                -I"$NC_NM/services/netconnmanager/include"
                -I"$NC_NM/utils/common_utils/include"
            )
            ;;
        MMI)
            # 6.6 input: the three window/jni input TUs.  They are physically in
            # window/jni but belong here, so the WM loop above skips them.
            [ -f "$SHIM_OUT/liboh_kit_mmi.so" ] || { log_error "liboh_kit_mmi.so missing — build --target=mmi first"; exit 1; }
            MMI_STG="$SHIM_OUT/src-mmi"
            [ -d "$MMI_STG" ] || { log_error "src-mmi staging missing — build --target=mmi first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/window/jni/oh_input_bridge.cpp")
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/window/jni/oh_input_manager_bridge.cpp")
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/window/jni/input_event_bridge.cpp")
            STAGE_LIBS+=(-loh_kit_mmi)
            # AOSP libinput: the data plane publishes through AOSP's own
            # InputPublisher instead of hand-marshalling InputMessage bytes
            # (design input_adapter_design_v3).  Same shape as the -lz line
            # in the ABILITY branch: an AOSP-built library taken from
            # out/aosp_lib/spawn that already ships on the device.
            [ -f "$ADAPTER_ROOT/out/aosp_lib/spawn/libinput.so" ] || {
                log_error "out/aosp_lib/spawn/libinput.so missing (build_aosp_lib --group=spawn)"; exit 1; }
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/spawn" -linput)
            MMI_IK="$MMI_STG/foundation/multimodalinput/input/interfaces/native/innerkits"
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/window/jni"
                -I"$MMI_IK/proxy/include"
                -I"$MMI_IK/event/include"
                -I"$MMI_IK/common/include"
                # AOSP input transport headers (InputTransport.h / Input.h),
                # ui::Transform, and android-base/result.h for the Result<>
                # returned by receiveConsumerResponse.
                -I"$SHIM_AOSP/frameworks/native/include"
                -I"$SHIM_AOSP/frameworks/native/libs/ui/include"
                -I"$SHIM_AOSP/system/libbase/include"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/include"
                -I"$SHIM_AOSP/frameworks/native/libs/math/include"
                -I"$SHIM_AOSP/external/fmtlib/include"
                # Input.h:27 needs the AIDL-generated <android/os/IInputConstants.h>,
                # which only exists under out/soong.  It is fixated under
                # src/framework/ instead of -I'ing into out/ (memory
                # feedback_no_out_gen_include); see that file's provenance header.
                -I"$ADAPTER_ROOT/src/framework/app-bridge/window/jni/aosp-gen"
            )
            ;;
        IMF)
            # Input method (input_method_adapter_design_v3 ch6/7.4): the OH IMF
            # client TU lives in window/jni (it resolves window tokens through
            # WindowSessionAdapter) but belongs to this module's source set, so
            # the WM case's window/jni glob skips it.  Links liboh_kit_imf.so (P1 kit).
            [ -f "$SHIM_OUT/liboh_kit_imf.so" ] || { log_error "liboh_kit_imf.so missing — build --target=imf first"; exit 1; }
            IMF_STG="$SHIM_OUT/src-imf"
            [ -d "$IMF_STG" ] || { log_error "src-imf staging missing — build --target=imf first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/window/jni/oh_ime_client.cpp")
            STAGE_LIBS+=(-loh_kit_imf)
            IMF_P="$IMF_STG/base/inputmethod/imf"
            STAGE_INC+=(
                -I"$IMF_P/interfaces/inner_api/inputmethod_controller/include"
                -I"$IMF_P/interfaces/inner_api/inputmethod_ability/include"
                -I"$IMF_P/frameworks/native/inputmethod_controller/include"
                -I"$IMF_P/frameworks/native/inputmethod_ability/include"
                -I"$IMF_P/frameworks/common"
                -I"$IMF_P/common/include"
                -I"$IMF_P/services/include"
                -I"$IMF_STG/gen/base/inputmethod/imf/interfaces/inner_api/inputmethod_controller"
                -I"$IMF_STG/gen/base/inputmethod/imf/interfaces/inner_api/inputmethod_ability"
                # key_event.h (MMI::KeyEvent in input_method_utils.h), element_name.h,
                # event_handler.h (OnTextChangedListener::GetEventHandler) — public
                # headers of the sibling kits, taken from their staging like the
                # ability/mmi cases do.
                -I"$SHIM_OUT/src-mmi/foundation/multimodalinput/input/interfaces/native/innerkits/event/include"
                -I"$SHIM_OUT/src-ability/foundation/ability/ability_base/interfaces/kits/native/want/include"
                -I"$SHIM_OUT/src-eventhandler/base/notification/eventhandler/interfaces/inner_api"
                -I"$SHIM_OUT/src-eventhandler/base/notification/eventhandler/frameworks/eventhandler/include"
            )
            ;;
        AUDIO)
            # 音频进程内服务（audio_adapter_design_v3.html ch5/ch6）：进程内
            # media.audio_policy / media.audio_flinger + L2 工厂 OhNativeSmCreateService。
            # 继承真 AOSP BnAudioPolicyService/BnAudioFlingerService，链 spawn 组
            # 的 libaudioclient；发布可用 binder 让 get_audio_policy_service() 的
            # usleep 死循环（AudioSystem.cpp:875）退出，解主线程挂死。
            # AIDL 生成头走 vendored gen-aidl（feedback_no_out_gen_include，
            # src/framework/app-bridge/audio/gen-aidl/origin.txt）。
            [ -f "$ADAPTER_ROOT/out/aosp_lib/spawn/libaudioclient.so" ] || { log_error "out/aosp_lib/spawn/libaudioclient.so missing (build_aosp_lib --group=spawn)"; exit 1; }
            AUD="$ADAPTER_ROOT/src/framework/app-bridge/audio"
            SRCS+=("$AUD/jni/audio_policy_service_adapter.cpp")
            SRCS+=("$AUD/jni/audio_flinger_adapter.cpp")
            # 音频后端（audio_adapter_design_v3.html/5.4，2026-09-18）：createTrack 的
            # OhAudioTrack（AOSP cblk 共享内存 + OH AudioRenderer）、OH 侧门面、
            # AudioServiceAdapter natives；后端 = oh-kit audio_policy + audio_renderer。
            for _m in audio_policy audio_renderer; do
                [ -d "$SHIM_OUT/src-$_m" ] || { log_error "src-$_m staging missing — build_oh_kit.sh --target=$_m first"; exit 1; }
                [ -f "$SHIM_OUT/liboh_kit_$_m.so" ] || { log_error "liboh_kit_$_m.so missing — build_oh_kit.sh --target=$_m first"; exit 1; }
            done
            SRCS+=("$AUD/jni/oh_audio_track.cpp")
            SRCS+=("$AUD/jni/oh_audio_record.cpp")
            SRCS+=("$AUD/jni/oh_audio_port.cpp")
            SRCS+=("$AUD/jni/oh_audio_capturer_port.cpp")
            SRCS+=("$AUD/jni/audio_service_jni.cpp")
            # AOSP TUs vendored (provenance headers inside): the bridge does not link
            # libaudioclient / libshmemcompat (their AIDL types would collide with
            # gen-aidl, ODR), so their two small pieces we need are compiled here.
            # They are built with AOSP's own standard (gnu++20, libaudioclient /
            # libshmem Android.bp set no cpp_std): AOSP 17 AudioTrackShared.cpp
            # includes audio_utils/safe_math.h, which uses C++20 `requires`
            # (compile-flag alignment with AOSP, feedback_compile_align_aosp).
            # The shared header private/media/AudioTrackShared.h has no
            # standard-dependent code, so the C++17 users (oh_audio_track.cpp)
            # see the same layout.
            CXX20_SRCS+=("$AUD/jni/vendored/AudioTrackShared.cpp")
            CXX20_SRCS+=("$AUD/jni/vendored/ShmemCompat.cpp")
            CXX20_SRCS+=("$AUD/jni/vendored/ShmemUtil.cpp")
            AUDP="$SHIM_OUT/src-audio_policy/foundation/multimedia/audio_framework"
            AUDR="$SHIM_OUT/src-audio_renderer/foundation/multimedia/audio_framework"
            STAGE_INC+=(
                # oh_audio_port.cpp only: OH inner API (staged = pristine + patches)
                -I"$AUDR/interfaces/inner_api/native/audiorenderer/include"
                -I"$AUDR/interfaces/inner_api/native/audiocapturer/include"
                -I"$AUDP/interfaces/inner_api/native/audiocommon/include"
                -I"$AUDP/interfaces/inner_api/native/audiomanager/include"
                # inner_api header closure (same set the oh-kit audio_renderer manifest compiles with)
                -I"$AUDP/frameworks/native/audiopolicy/include"
                -I"$AUDP/frameworks/native/audiodefinitions/include"
                -I"$AUDP/frameworks/native/audiodefinitions/include/common"
                -I"$AUDP/frameworks/native/audioutils/include"
                -I"$AUDP/frameworks/native/hdiadapter_new/include/common"
                -I"$AUDP/services/audio_policy/client/interface"
                -I"$AUDP/services/audio_policy/client/service/include"
                -I"$AUDP/services/audio_policy/client/stub/include"
                -I"$AUDP/services/audio_policy/common/include"
                -I"$AUDP/services/audio_policy/common/definitions/include"
                -I"$AUDP/services/audio_policy/server/include"
                -I"$AUDP/services/audio_policy/server/include/service"
                -I"$AUDP/services/audio_policy/server/include/service/common"
                -I"$AUDP/services/audio_policy/server/domain/device/include"
                -I"$AUDP/services/audio_policy/server/domain/effect/include"
                -I"$AUDP/services/audio_policy/server/domain/volume/include"
                -I"$AUDP/services/audio_policy/server/infra/ipc_proxy/include"
                -I"$AUDP/services/audio_policy/server/service/service_main/include"
                -I"$AUDP/services/audio_service/client/include"
                -I"$AUDP/services/audio_service/common/include"
                -I"$AUDP/services/audio_service/idl"
                -I"$AUDR/frameworks/native/audiostream/include"
                -I"$SHIM_OUT/src-audio_policy/gen/foundation/multimedia/audio_framework/services/audio_service/idl"
                -I"$SHIM_OUT/src-audio_policy/foundation/multimedia/media_foundation/services/media_monitor/client/include"
                -I"$SHIM_OUT/src-audio_policy/foundation/multimedia/media_foundation/services/media_monitor/common/include"
                -I"$SHIM_OUT/src-audio_policy/gen/foundation/multimedia/media_foundation/services/media_monitor"
                # AudioTrackShared.h / AudioTimestamp.h / ShmemCompat.h / minifloat.h / system/audio.h
                -I"$SHIM_AOSP/frameworks/av/include"
                -I"$SHIM_AOSP/frameworks/av/media/libaudioclient/include"
                -I"$SHIM_AOSP/frameworks/av/media/libshmem/include"
                -I"$SHIM_AOSP/frameworks/av/media/libmedia/include"          # media/Modulo.h
                -I"$SHIM_AOSP/frameworks/av/media/libnbaio/include_mono"     # media/nbaio/SingleStateQueue.h
                -I"$SHIM_AOSP/system/media/audio_utils/include"
                -I"$SHIM_AOSP/system/media/audio/include"
                -I"$SHIM_AOSP/system/core/libcutils/include"
                -I"$SHIM_AOSP/system/libbase/include"
            )
            STAGE_LIBS+=(-L"$SHIM_OUT" -loh_kit_audio_renderer -loh_kit_audio_policy)
            # (no -laudioutils: float_from_gain is inlined in oh_audio_track.cpp; libaudioutils.so is outside the bridge DT_NEEDED whitelist)
            # oh_native_sm_provider.cpp moved to core/jni (2026-08-18, sensorservice)
            # and is appended after this loop — the factory dispatches per domain.
            # 整套 audio AIDL 生成 cpp（154 个，含服务端 Bn onTransact/descriptor + 所有
            # Parcelable 类型的 vtable/marshalling）编进 bridge：libaudioclient 只导出
            # client 侧且服务端 Bn 与类型 vtable 被 --gc-sections 剔除，故不依赖它，
            # bridge 自带完整 AIDL 层（gen-aidl/origin.txt）。
            audio_aidl_sources=$(find "$AUD/gen-aidl/src" -name "*.cpp") || {
                log_error "Could not enumerate generated audio AIDL sources"
                exit 1
            }
            while IFS= read -r _af; do
                [ -n "$_af" ] && SRCS+=("$_af")
            done <<< "$audio_aidl_sources"
            GA="$AUD/gen-aidl"
            STAGE_INC+=(
                -I"$AUD/jni"
                -I"$GA/include"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/include"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_cpp"
            )
            # 只需 binder（Parcel/IBinder/BBinder）+ utils（RefBase/String16）基础设施；
            # AIDL 层由 gen-aidl/src 自带，不链 libaudioclient。
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/spawn" -lbinder)
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/core" -lutils)
            ;;
        SENSOR)
            # sensorservice (sensor_adapter_design_v3.html ch5/ch6): in-process
            # "sensorservice" subclassing the real AOSP BnSensorServer.  A live
            # binder makes SensorManager::waitForSensorService
            # (SensorManager.cpp:116-137) return instead of timing out into the
            # LOG_ALWAYS_FATAL abort (:162) — the main-thread 1 Hz retry + crash
            # behind Toutiao's feed refresh.  Unlike AUDIO there is no gen-aidl
            # vendoring: ISensorServer is hand-written binder; Bn/onTransact and
            # all vtables ship in libsensor.so with public headers
            # (<sensor/ISensorServer.h>).
            [ -f "$ADAPTER_ROOT/out/aosp_lib/spawn/libsensor.so" ] || { log_error "out/aosp_lib/spawn/libsensor.so missing (build_aosp_lib --group=spawn)"; exit 1; }
            SEN="$ADAPTER_ROOT/src/framework/app-bridge/sensor"
            SRCS+=("$SEN/jni/sensor_server_adapter.cpp")
            SRCS+=("$SEN/jni/oh_sensor_port.cpp")
            STAGE_INC+=(
                -I"$SEN/jni"
                # AOSP 17 <sensor/ISensorServer.h> includes the AIDL-generated
                # <android/hardware/sensor/ISensorClientListener.h>; fixated under
                # src/framework/ with provenance (no -I into out/, 2026-11-05).
                -I"$SEN/jni/aosp-gen"
                # <sensor/*.h> plus its closure: <android/sensor.h> lives under
                # frameworks/native/include; <hardware/sensors.h> and the utils/
                # cutils trees are already in MOD_INC.
                -I"$SHIM_AOSP/frameworks/native/libs/sensor/include"
                -I"$SHIM_AOSP/frameworks/native/include"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/include"
            )
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/spawn" -lsensor -lbinder)
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/core" -lutils)
            ;;
        MEDIA)
            # media.resource_manager (video_decode_adapter_design_v3.html ch5):
            # android::MediaCodec::init() waits for this service before doing
            # anything else and fails with UNKNOWN_ERROR when it is absent —
            # the wall every Java/NDK MediaCodec hit on 2026-09-20.  The
            # adapter subclasses the real AOSP NDK-AIDL BnResourceManagerService;
            # its Bn/Bp bodies are exported by libmedia.so (nm -D: 55 symbols),
            # the generated headers are vendored under media/gen-aidl
            # (origin.txt, feedback_no_out_gen_include) — no generated cpp here.
            [ -f "$ADAPTER_ROOT/out/aosp_lib/spawn/libmedia.so" ] || { log_error "out/aosp_lib/spawn/libmedia.so missing (build_aosp_lib --group=spawn)"; exit 1; }
            [ -f "$ADAPTER_ROOT/out/aosp_lib/spawn/libbinder_ndk.so" ] || { log_error "out/aosp_lib/spawn/libbinder_ndk.so missing (build_aosp_lib --group=spawn)"; exit 1; }
            MED="$ADAPTER_ROOT/src/framework/app-bridge/media"
            SRCS+=("$MED/jni/media_resource_manager_adapter.cpp")
            STAGE_INC+=(
                -I"$MED/jni"
                -I"$MED/gen-aidl/include"
                # NDK binder headers (source tree): AIBinder / ScopedAStatus /
                # SharedRefBase / binder_to_string, plus the platform bridge
                # AIBinder_toPlatformBinder (include_platform).
                -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_ndk"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_cpp"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_platform"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/include"
            )
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/spawn" -lmedia -lbinder_ndk -lbinder)
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/core" -lutils)
            ;;
        CAMERA)
            # camera C-1 (camera_adapter_design_v3.html): OH camera_service
            # (SA 3008) enumeration + per-camera ability.  The proxies are OH's
            # own generated IDL code inside liboh_kit_camera, so this side only
            # calls ICameraService and translates the OHOS_* ability metadata
            # into the JSON the Java CameraCharacteristicsBuilder consumes.
            [ -f "$SHIM_OUT/liboh_kit_camera.so" ] || { log_error "liboh_kit_camera.so missing — build --target=camera first"; exit 1; }
            CAM_STG="$SHIM_OUT/src-camera"
            [ -d "$CAM_STG" ] || { log_error "src-camera staging missing — build --target=camera first"; exit 1; }
            CAM="$ADAPTER_ROOT/src/framework/app-bridge/camera"
            SRCS+=("$CAM/jni/oh_camera_client.cpp")
            SRCS+=("$CAM/jni/oh_camera_metadata.cpp")
            SRCS+=("$CAM/jni/oh_camera_session.cpp")
            STAGE_LIBS+=(-loh_kit_camera)
            CAM_FWK="$CAM_STG/foundation/multimedia/camera_framework"
            STAGE_INC+=(
                -I"$CAM/jni"
                # HDI camera metadata: CameraMetadata + the item operators.
                -I"$CAM_STG/drivers/interface/camera/metadata/include"
                # The HDI vendor-tag headers come with two different prefixes:
                # metadata/v1_0/icamera_vendor_tag.h and
                # camera/metadata/v1_0/vendor_tag_type.h.
                -I"$CAM_STG/gen/drivers/interface/camera"
                -I"$CAM_STG/gen/drivers/interface"
                # HDF core headers (hdf_base.h etc.), borrowed from the surface
                # kit staging exactly as the camera kit's manifest does.
                -I"$SHIM_OUT/src-surface/drivers/hdf_core/interfaces/inner_api/utils"
                -I"$SHIM_OUT/src-surface/drivers/hdf_core/interfaces/inner_api/osal/uhdf"
                -I"$SHIM_OUT/src-surface/drivers/hdf_core/interfaces/inner_api/hdi"
                -I"$SHIM_OUT/src-surface/drivers/hdf_core/interfaces/inner_api/hdi/base"
                # Generated camera SA interfaces + proxies.
                -I"$CAM_STG/gen/foundation/multimedia/camera_framework/services/camera_service/idls"
                -I"$CAM_STG/gen/foundation/multimedia/camera_framework/services/deferred_processing_service/idls"
                # icamera_broker.h, reached from the generated icamera_service.h.
                -I"$CAM_FWK/services/camera_service/binder/base/include"
                # Header closure of the generated interfaces — same set as the
                # camera kit's own manifest (see it for the measurement).
                -I"$CAM_FWK/interfaces/inner_api/native/camera/include"
                -I"$CAM_FWK/interfaces/inner_api/native/camera/include/utils"
                -I"$CAM_FWK/interfaces/inner_api/native/camera/include/output"
                -I"$CAM_FWK/interfaces/inner_api/native/camera/include/input"
                -I"$CAM_FWK/interfaces/inner_api/native/camera/include/session"
                -I"$CAM_FWK/interfaces/inner_api/native/camera/include/deferred_proc_session"
                -I"$CAM_FWK/common/utils"
                -I"$CAM_FWK/interfaces/kits/native/include/camera"
                # ibuffer_producer.h comes from the surface kit staging, exactly
                # as the camera kit's own manifest does it (no second copy).
                -I"$SHIM_OUT/src-surface/foundation/graphic/graphic_surface/interfaces/inner_api/surface"
                -I"$SHIM_OUT/src-surface/foundation/graphic/graphic_surface/interfaces/inner_api/common"
                -I"$SHIM_OUT/src-surface/foundation/graphic/graphic_surface/interfaces/inner_api/buffer_handle"
                # struct NativeWindow (its `surface` field) -- C-2a turns the
                # App's Surface into the OH producer the camera service wants.
                -I"$SHIM_OUT/src-surface/foundation/graphic/graphic_surface/surface/include"
            )
            ;;
        GRALLOC)
            # Gralloc5 allocator (graphics_rendering_design_v3.html 第 6 章 ch6/ch7): in-process
            # "android.hardware.graphics.allocator.IAllocator/default" subclassing
            # the real AOSP NDK-AIDL BnAllocator (V2).  Without it AOSP 17 libui's
            # GraphicBufferMapper ends in LOG_ALWAYS_FATAL("gralloc-mapper is
            # missing") on the first GraphicBuffer (hwuiTask0, 2026-11-10).  The
            # Bn body is exported by android.hardware.graphics.allocator-V2-ndk.so;
            # the generated headers are vendored under gralloc/gen-aidl
            # (origin.txt, feedback_no_out_gen_include).  Allocation runs through
            # OH SurfaceBuffer::Alloc (liboh_kit_surface, linked by the WM case,
            # whose surface staging include set this TU also uses).
            # gralloc/common is the format / usage / handle rule set shared with
            # mapper.oh.so (build_gpu_shim.sh --target=gralloc_mapper).
            case " ${STAGE_MODULES[*]} " in
                *" WM "*) ;;
                *) log_error "GRALLOC requires WM in STAGE_MODULES (surface include set + -loh_kit_surface)"; exit 1 ;;
            esac
            for _gf in android.hardware.graphics.allocator-V2-ndk.so android.hardware.graphics.common-V7-ndk.so \
                       android.hardware.common-V2-ndk.so libbinder_ndk.so; do
                [ -f "$ADAPTER_ROOT/out/aosp_lib/spawn/$_gf" ] || { log_error "out/aosp_lib/spawn/$_gf missing (build_aosp_lib --group=spawn)"; exit 1; }
            done
            GRA="$ADAPTER_ROOT/src/framework/app-bridge/gralloc"
            ( cd "$GRA/gen-aidl" && md5sum -c --quiet files.md5 ) \
                || { log_error "gralloc/gen-aidl deviates from files.md5 (regenerate per gen-aidl/origin.txt)"; exit 1; }
            SRCS+=("$GRA/jni/oh_allocator_service.cpp")
            SRCS+=("$GRA/common/oh_gralloc_format.cpp")
            STAGE_INC+=(
                -I"$GRA/jni"
                -I"$GRA/common"
                -I"$GRA/gen-aidl/include"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_ndk"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_cpp"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_platform"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/include"
                -I"$SHIM_AOSP/system/core/libcutils/include"
            )
            # -l:<file>: these sonames do not follow the lib<name>.so pattern.
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/spawn"
                -l:android.hardware.graphics.allocator-V2-ndk.so
                -l:android.hardware.graphics.common-V7-ndk.so
                -l:android.hardware.common-V2-ndk.so
                -lbinder_ndk -lbinder)
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/core" -lutils)
            ;;
        APPOPS)
            # 6.8 appops: AccessTokenKit gate + PrivacyKit accounting bridge (JNI
            # + native Tier-A "appops" BnAppOpsService).  BnAppOpsService::onTransact
            # and vtables ship in libpermission.so (built by build_aosp_lib --group=spawn);
            # AOSP 17 <binder/IAppOpsService.h> includes the AIDL-generated
            # <com/android/internal/app/IAppOpsCallback.h>, already vendored under
            # audio/gen-aidl/include (no -I into out/).
            [ -f "$SHIM_OUT/liboh_kit_accesstoken.so" ] || { log_error "liboh_kit_accesstoken.so missing — build --target=accesstoken first"; exit 1; }
            [ -f "$ADAPTER_ROOT/out/aosp_lib/spawn/libpermission.so" ] || { log_error "out/aosp_lib/spawn/libpermission.so missing (build_aosp_lib --group=spawn)"; exit 1; }
            AT_STG="$SHIM_OUT/src-accesstoken"
            [ -d "$AT_STG" ] || { log_error "src-accesstoken staging missing — build --target=accesstoken first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/appops/jni/oh_access_token_client.cpp")
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/appops/jni/appops_service_adapter.cpp")
            STAGE_LIBS+=(-loh_kit_accesstoken)
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/spawn" -lpermission -lbinder)
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/core" -lutils)
            AT_AT="$AT_STG/base/security/access_token"
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/appops/jni"
                -I"$SHIM_AOSP/frameworks/native/libs/permission/include"
                -I"$SHIM_AOSP/frameworks/native/libs/binder/include"
                -I"$ADAPTER_ROOT/src/framework/app-bridge/audio/gen-aidl/include"
                -I"$AT_AT/interfaces/innerkits/accesstoken/include"
                -I"$AT_AT/interfaces/innerkits/privacy/include"
                -I"$AT_AT/interfaces/innerkits/token_setproc/include"
                -I"$AT_AT/frameworks/accesstoken/include"
                -I"$AT_AT/frameworks/privacy/include"
                -I"$AT_AT/frameworks/common/include"
            )
            ;;
        POWER)
            # 6.8 power: PowerMgrClient / RunningLock bridge (SA 3301).
            [ -f "$SHIM_OUT/liboh_kit_power.so" ] || { log_error "liboh_kit_power.so missing — build --target=power first"; exit 1; }
            PWR_STG="$SHIM_OUT/src-power"
            [ -d "$PWR_STG" ] || { log_error "src-power staging missing — build --target=power first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/power/jni/oh_power_client.cpp")
            STAGE_LIBS+=(-loh_kit_power)
            PWR_PM="$PWR_STG/base/powermgr/power_manager"
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/power/jni"
                -I"$PWR_PM/interfaces/inner_api/native/include"
                -I"$PWR_PM/interfaces/inner_api/native/include/hibernate"
                -I"$PWR_PM/interfaces/inner_api/native/include/shutdown"
                -I"$PWR_PM/interfaces/inner_api/native/include/suspend"
                -I"$PWR_PM/interfaces/inner_api/native/include/ulsr"
                -I"$PWR_PM/services/zidl/include"
                -I"$PWR_PM/utils/native/include"
                -I"$PWR_STG/gen-idl/power_manager"
            )
            ;;
        TRUST)
            # S5 trust: OH screen-lock state (SA 3704) for TrustManagerAdapter.
            # Needs nothing beyond the core set: ipc_core + samgr_proxy headers
            # (MOD_INC) and -loh_kit_ipc / -loh_kit_samgr (linked for every build).
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/trust/jni/oh_screenlock_client.cpp")
            ;;
        BATTERY)
            # R-ADP-073 B: OH battery state (SA 3302) for adapter.battery.BatteryState.
            # Core set only, as TRUST; battery_srv_wire.h takes JsonString from
            # broadcast/jni/oh_event_params.h.
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/battery/jni/oh_battery_client.cpp")
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/battery/jni"
                -I"$ADAPTER_ROOT/src/framework/app-bridge/broadcast/jni"
            )
            ;;
        THERMAL)
            # 6.8 thermal: ThermalMgrClient bridge (SA thermal_manager).
            [ -f "$SHIM_OUT/liboh_kit_thermal.so" ] || { log_error "liboh_kit_thermal.so missing — build --target=thermal first"; exit 1; }
            THM_STG="$SHIM_OUT/src-thermal"
            [ -d "$THM_STG" ] || { log_error "src-thermal staging missing — build --target=thermal first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/thermal/jni/oh_thermal_client.cpp")
            STAGE_LIBS+=(-loh_kit_thermal)
            THM_TM="$THM_STG/base/powermgr/thermal_manager"
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/thermal/jni"
                -I"$THM_TM/interfaces/inner_api/native/include"
                -I"$THM_TM/services/zidl/include"
                -I"$THM_TM/utils/native/include"
                -I"$THM_STG/gen-idl/thermal_manager"
                # thermal_srv_sensor_info.h -> ability_info.h; same appexecfwk
                # header closure the oh-kit thermal module uses.
                -I"$SHIM_OUT/src-ability/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include"
                -I"$SHIM_OUT/src-ability/foundation/ability/ability_base/interfaces/kits/native/want/include"
                -I"$SHIM_OUT/src-ability/foundation/ability/ability_base/interfaces/kits/native/uri/include"
                -I"$SHIM_OUT/src-ability/foundation/ability/ability_base/interfaces/inner_api/base/include"
                -I"$SHIM_OUT/src-ability/foundation/ability/ability_base/interfaces/inner_api/log/include"
                -I"$SHIM_OUT/src-ability/third_party/jsoncpp/include"
                # PR #219 r1 (OH-liveness/null-safety): oh_thermal_bridge.cpp now owns the
                # thermal SA proxy directly (samgr CheckSystemAbility + iface_cast<IThermalSrv>
                # + IRemoteObject::DeathRecipient) instead of ThermalMgrClient, so it needs the
                # samgr_proxy + ipc_core headers.  NODE-BUILD FLAG: confirm these staging names
                # (src-samgr / src-ipc) on the node; if the kit stages them elsewhere, fix the
                # path.  Also confirm the link: SystemAbilityManagerClient (samgr_proxy),
                # ThermalSrvProxy/iface_cast + ThermalSrvSensorInfo (in liboh_kit_thermal.so),
                # and IRemoteObject::AddDeathRecipient (ipc_core) must all resolve -- add
                # -lsamgr_proxy / -lipc_core to STAGE_LIBS only if they are NOT already a
                # DT_NEEDED of liboh_kit_thermal.so, then re-run verify_symbol_closure.
                -I"$SHIM_OUT/src-samgr/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include"
                -I"$SHIM_OUT/src-ipc/foundation/communication/ipc/interfaces/innerkits/ipc_core/include"
            )
            # --- native tier-A thermalservice route (thermal_native_route_design_v1.html) ---
            # Gen-aidl integrity, like the GRALLOC case.  NOTE: thermal/gen-aidl/files.md5
            # holds sha256 digests (see gen-aidl/origin.txt), NOT md5 -- verify with sha256sum.
            ( cd "$ADAPTER_ROOT/src/framework/app-bridge/thermal/gen-aidl" \
                && sha256sum -c --quiet files.md5 ) \
                || { log_error "thermal/gen-aidl deviates from files.md5 (regenerate per gen-aidl/origin.txt)"; exit 1; }
            # Shared OH core (no JNI) + native BnThermalService adapter.
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/thermal/jni/oh_thermal_bridge.cpp")
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/thermal/jni/thermal_service_adapter.cpp")
            # Vendored thermal AIDL C++ layer: IThermalService + 3 listeners (I/Bn/Bp
            # onTransact + descriptor) and the hand-written Temperature/CoolingDevice
            # parcelable marshalling (real AOSP sources; the aidl placeholder headers were
            # replaced -- see gen-aidl/origin.txt second-source note).  Same pattern as AUDIO.
            while IFS= read -r _tf; do SRCS+=("$_tf"); done \
                < <(find "$ADAPTER_ROOT/src/framework/app-bridge/thermal/gen-aidl/src" -name "*.cpp")
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/thermal/gen-aidl/include"
                # libbinder C++ (Parcel/IBinder/BBinder/Parcelable/binder::Status/IInterface).
                -I"$SHIM_AOSP/frameworks/native/libs/binder/include"
            )
            # binder (Parcel/IBinder/BBinder) + utils (RefBase/String16) for the vendored
            # AIDL layer; AIDL bodies are self-carried, no libpowermanager link.  Same libs
            # the AUDIO case links (harmless if already added when AUDIO is enabled).
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/spawn" -lbinder)
            STAGE_LIBS+=(-L"$ADAPTER_ROOT/out/aosp_lib/core" -lutils)
            ;;
        JOBSCHED)
            # 6.8 jobscheduler: WorkScheduler client bridge (SA 1904).
            [ -f "$SHIM_OUT/liboh_kit_workschedclient.so" ] || { log_error "liboh_kit_workschedclient.so missing — build --target=workschedclient first"; exit 1; }
            WSC_STG="$SHIM_OUT/src-workschedclient"
            [ -d "$WSC_STG" ] || { log_error "src-workschedclient staging missing — build --target=workschedclient first"; exit 1; }
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/jobscheduler/jni/oh_work_scheduler_client.cpp")
            STAGE_LIBS+=(-loh_kit_workschedclient)
            WSC_WS="$WSC_STG/foundation/resourceschedule/work_scheduler"
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/jobscheduler/jni"
                -I"$WSC_WS/frameworks/include"
                -I"$WSC_WS/interfaces/inner_api"
                -I"$WSC_WS/utils/native/include"
                -I"$WSC_STG/gen-idl/work_scheduler"
            )
            ;;
        WM)
            # 6.3: window jni source set + the C-5 property wire encoder.
            # Compiled against the shim STAGING trees (patched headers), not
            # pristine - rs patch 0010 removes a static-inline decode
            # registrar and 0020 hoists the carrier construction face to
            # public; pristine headers would undo both.
            # (2026-08-07: the SCB/dead-code exclusions — oh_anativewindow_shim,
            # window_manager_agent_adapter, session_stage_adapter,
            # window_event_channel_adapter — are gone from window/jni entirely;
            # files moved to src/framework/retired/window-jni/, and on 2026-11-13 to
            # bkup/ab_20261113_framework_retired/window-jni/.)
            for f in "$ADAPTER_ROOT"/src/framework/app-bridge/window/jni/*.cpp; do
                case "$(basename "$f")" in
                    oh_input_bridge.cpp|oh_input_manager_bridge.cpp|input_event_bridge.cpp|oh_ime_client.cpp)
                        # These three live in window/jni but belong to the MMI
                        # module's source set, which the MMI case below adds
                        # (together with -loh_kit_mmi and the MMI include dirs).
                        # Skipping them here avoids adding them twice; it is NOT
                        # the MMI gate.  The gate is membership in STAGE_MODULES,
                        # which also drives -DOH_BRIDGE_MOD_MMI — the two must
                        # move together, or adapter_bridge.cpp declares and calls
                        # register_InputEventBridge with no definition to link.
                        continue ;;
                esac
                SRCS+=("$f")
            done
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/core/jni/rs_property_wire.cpp")
            # hitrace marks: oh_br_trace.h calls OH_HiTrace_StartTrace / FinishTrace
            # on every bridge entry/exit; liboh_kit_ipc.so exports them
            # (hitrace_meter_ndk.c real port, compile_oh_kit_ipc.sh).
            # OH->AOSP window object wrapper (design 5.1.1): hwui needs an
            # AOSP ANativeWindow backed by the OH producer.  Ported from the
            # direction-1 shim with the hand-copied AOSP ABI declarations
            # replaced by the real <system/window.h>.
            SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp")
            # surface/jni: NOT a separable slice. window_session_adapter.cpp calls
            # OHSurfaceBridge / OHGraphicBufferProducer directly (link evidence,
            # 2026-08-06: 12 undefined symbols), so the window and surface bridges
            # are one unit on the same window path.
            # (2026-08-07: rs_surface_helper / surface_oh_helper — direction-1
            # Option-B / consumer-queue files — moved to src/framework/retired/
            # surface-jni/ next to oh_canvas_renderer, since removed; no exclusions needed.)
            for f in "$ADAPTER_ROOT"/src/framework/app-bridge/surface/jni/*.cpp; do
                [ -f "$f" ] || continue
                case "$(basename "$f")" in
                    oh_egl_surface_adapter.cpp)
                        continue ;;   # EGL/Mali glue = stage 6.7 (type 5), needs EGL/egl.h
                esac
                SRCS+=("$f")
            done
            STAGE_LIBS+=(-loh_kit_wm -loh_kit_rs -loh_kit_surface -loh_kit_mmi -loh_kit_eventhandler -loh_kit_vsync)
            # SurfaceTexture (2026-09-16, graphics_rendering_design_v3 第 7 章 ch5):
            # oh_surface_texture.cpp maps android.graphics.SurfaceTexture onto
            # OH_NativeImage; liboh_kit_native_image.so exports the C face and
            # its header sits in that module's staging tree.
            NIS="$SHIM_OUT/src-native_image"
            [ -f "$SHIM_OUT/liboh_kit_native_image.so" ] || { log_error "liboh_kit_native_image.so missing — build --target=native_image first"; exit 1; }
            [ -d "$NIS" ] || { log_error "src-native_image staging missing — build --target=native_image first"; exit 1; }
            STAGE_LIBS+=(-loh_kit_native_image)
            STAGE_INC+=(-I"$NIS/foundation/graphic/graphic_2d/interfaces/inner_api/surface")   # native_image.h
            # frame clock: OH VSyncReceiver headers for the DisplayEventReceiver
            # JNI override (display_event_receiver_bridge.cpp, in the surface/jni
            # glob above).
            VSS="$SHIM_OUT/src-vsync"
            [ -d "$VSS" ] || { log_error "src-vsync staging missing — build --target=vsync first"; exit 1; }
            STAGE_INC+=(
                -I"$VSS/foundation/graphic/graphic_2d/interfaces/inner_api/composer"
                -I"$VSS/foundation/graphic/graphic_2d/rosen/modules/composer/vsync/include"
            )
            WMS="$SHIM_OUT/src-wm"
            RSS="$SHIM_OUT/src-rs"
            SFS="$SHIM_OUT/src-surface"
            MMS="$SHIM_OUT/src-mmi"
            WMROOT="$WMS/foundation/window/window_manager"
            G2="$RSS/foundation/graphic/graphic_2d/rosen/modules"
            STAGE_INC+=(
                -I"$ADAPTER_ROOT/src/framework/app-bridge/window/jni"
                -I"$ADAPTER_ROOT/src/framework/app-bridge/core/jni"
                -I"$ADAPTER_ROOT/src/framework/app-bridge/core/include"   # oh_br_trace.h (adapter own)
                # window_session_adapter.cpp includes the surface bridge header;
                # whether its IMPLEMENTATION is needed too is a link-time question
                # (surface/jni is slice 2 of 6.3).
                -I"$ADAPTER_ROOT/src/framework/app-bridge/surface/jni"
                # AOSP nativewindow headers for oh_native_window.cpp: the object
                # handed to hwui must carry AOSP's exact ANativeWindow layout,
                # so the struct comes from the real header instead of a hand
                # transcription (a wrong offset here stomps memory silently).
                # Closure is libc + system/graphics.h + apex/vndk window.h --
                # deliberately NOT libgui: deriving from IGraphicBufferProducer
                # would drag in libbinder/libui plus 81 generated AIDL headers,
                # and generated headers cannot be -I'd out of out/ per the
                # no-out-gen-include rule.  No new link library is added.
                -I"$SHIM_AOSP/frameworks/native/libs/nativewindow/include"
                -I"$SHIM_AOSP/frameworks/native/libs/nativebase/include"
                -I"$SHIM_AOSP/frameworks/native/libs/arect/include"
                -I"$SHIM_AOSP/system/core/libsystem/include"
                -I"$SHIM_AOSP/system/core/libcutils/include"
                # NOTE: the flat entries below are a fallback; the recursive
                # expansion right after this array is what actually resolves the
                # wm/graphic header webs (the shim manifest engine does the same
                # for SHIM_INC_TREES - headers cross-include by bare name from
                # many sibling dirs, so enumerating them by hand is whack-a-mole).
                -I"$WMROOT/wm/include"
                -I"$WMROOT/wmserver/include"
                -I"$WMROOT/utils/include"
                -I"$WMROOT/interfaces/innerkits"
                -I"$WMROOT/dm/include"
                -I"$WMROOT/dmserver/include"
                -I"$WMROOT/window_scene"
                -I"$WMROOT/window_scene/common/include"
                -I"$WMROOT/window_scene/interfaces/include"
                -I"$WMROOT/window_scene/interfaces/innerkits/include"
                -I"$WMROOT/window_scene/session/container/include"
                -I"$WMROOT/window_scene/session/container/include/zidl"
                -I"$WMROOT/window_scene/session/host/include"
                -I"$WMROOT/window_scene/session/host/include/zidl"
                -I"$WMROOT/window_scene/session_manager/include/zidl"
                -I"$WMROOT/window_scene/screen_session_manager/include/zidl"
                -I"$WMROOT/window_scene/screen_session_manager_client/include/zidl"
                -I"$WMROOT/wm/include/zidl"
                -I"$WMROOT/wmserver/include/zidl"
                -I"$WMROOT/window_scene/screen_session_manager/include"
                -I"$WMROOT/window_scene/screen_session_manager_client/include"
                -I"$WMROOT/window_scene/session_manager/include"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/wm/pristine/gen-idl/dmserver"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/wm/pristine/gen-idl/wmserver"
                -I"$G2/render_service_client/core"
                -I"$G2/render_service_base/include"
                -I"$G2"
                -I"$G2/render_service_base/src"
                -I"$G2/2d_graphics/include"
                -I"$G2/2d_graphics/src"
                -I"$G2/2d_graphics/src/drawing/engine_adapter"
                -I"$G2/composer/vsync/include"
                -I"$G2/render_service_profiler"
                -I"$G2/platform/image_native"
                -I"$RSS/foundation/graphic/graphic_2d/utils/log"
                -I"$RSS/foundation/graphic/graphic_2d/utils/color_manager/export"
                -I"$RSS/foundation/graphic/graphic_2d/frameworks/text/interface/export"
                -I"$RSS/foundation/graphic/graphic_2d/frameworks/text/interface/export/rosen_text"
                -I"$RSS/foundation/graphic/graphic_surface/sandbox"
                -I"$RSS/foundation/multimedia/image_framework/interfaces/innerkits/include"
                -I"$RSS/foundation/deviceprofile/device_info_manager/common/include/utils"
                -I"$RSS/base/hiviewdfx/hisysevent/interfaces/native/innerkits/hisysevent/include"
                -I"$RSS/base/hiviewdfx/hicollie/interfaces/native/innerkits/include"
                -I"$SFS/foundation/graphic/graphic_surface/interfaces/inner_api/surface"
                -I"$WMS/foundation/graphic/graphic_surface/interfaces/inner_api/surface_hdrs"
                -I"$WMS/foundation/graphic/graphic_surface/interfaces/inner_api/utils"
                -I"$WMS/foundation/graphic/graphic_surface/interfaces/inner_api/buffer_handle"
                -I"$WMS/foundation/graphic/graphic_2d/interfaces/inner_api/common"
                -I"$WMS/foundation/graphic/graphic_2d/interfaces/inner_api/composer"
                -I"$WMS/foundation/graphic/graphic_2d/rosen/modules/composer/vsync_hdrs"
                -I"$WMS/third_party/skia/m133"
                -I"$WMS/third_party/skia/m133/include"
                -I"$SHIM_OUT/src-rs/skia_compat/include"
                -I"$SHIM_OUT/src-rs/skia_compat"
                -I"$MMS/foundation/multimodalinput/input/interfaces/native/innerkits/event/include"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/interfaces/inner_api"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/eventhandler/pristine/base/notification/eventhandler/frameworks/eventhandler/include"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/ability/pristine/foundation/ability/ability_base/interfaces/inner_api/base/include"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/ability/pristine/foundation/ability/ability_base/interfaces/kits/native/want/include"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/ability/pristine/foundation/ability/ability_base/interfaces/kits/native/uri/include"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/ability/pristine/third_party/jsoncpp/include"
                -I"$ADAPTER_ROOT/src/framework/oh-kit/wm/pristine/base/security/access_token/interfaces/innerkits/accesstoken/include"
                # Last-resort fallback for rs client headers that only the wm
                # interfaces need (P1.3, 2026-11-05): session_stage_stub.h ->
                # rs_window_keyframe_node.h includes command_modifier/..., which
                # exists in the wm staging copy but not in the rs one.  Kept last
                # so every header rs ships still resolves from src-rs.
                -I"$WMS/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core"
            )
            # Recursive include expansion: every directory that actually holds
            # headers under the wm staging tree and the rosen modules tree.
            include_dirs=$(find "$WMROOT" "$G2" "$WMS/foundation/graphic" "$SFS/foundation/graphic" "$MMS/foundation/multimodalinput" \
                -type d \( -name include -o -name zidl -o -name export \))
            header_dirs=$(set -o pipefail; find "$WMROOT" -type f -name "*.h" -printf "%h\n" | sort -u)
            while IFS= read -r d; do
                if [ -n "$d" ]; then STAGE_INC+=(-I"$d"); fi
            done <<< "$include_dirs"$'\n'"$header_dirs"

            # rs headers are macro-sensitive and this TU shares types with
            # liboh_kit_rs.so: the define set MUST equal the rs manifest ODR-wise.
            # __OHOS__: vsync_receiver.h defines the real VSyncReceiver only
            # under it (:137); without the define this TU would bind to the
            # cross-platform stub class and mismatch liboh_kit_vsync's ABI.
            # Audited safe: it is the ONLY header in the wm/rs/surface/ability
            # staging trees gated on this macro (grep, 2026-08-07).
            STAGE_DEFS+=(-D__OHOS__)
            STAGE_DEFS+=(-DUSE_M133_SKIA -DROSEN_OHOS
                -DACE_ENABLE_GL -DRS_ENABLE_GL -DRS_ENABLE_GPU -DRS_ENABLE_EGLIMAGE
                -DRS_ENABLE_EGLQUERYSURFACE -DRS_ENABLE_PARALLEL -DRS_ENABLE_PREFETCH)
            ;;
    esac
done

# L2 factory TU (core/jni; relocated from audio/jni 2026-08-18): the single
# extern "C" OhNativeSmCreateService symbol, dispatching per staged domain.
# Compiled whenever a Tier-A native domain is staged; its domain includes come
# from that domain's STAGE_INC block above.
case " ${STAGE_MODULES[*]} " in
    *" AUDIO "*|*" SENSOR "*|*" MEDIA "*|*" GRALLOC "*|*" THERMAL "*|*" APPOPS "*) SRCS+=("$CORE/oh_native_sm_provider.cpp") ;;
esac

IPCM="$ADAPTER_ROOT/src/framework/oh-kit/ipc/pristine/foundation/communication/ipc"

MOD_INC=(
    -I"$CORE"
    # adapter-own headers shared by every module (oh_adapter_log_domains.h,
    # oh_br_trace.h); the WM stage block also lists it, harmlessly twice.
    -I"$ADAPTER_ROOT/src/framework/app-bridge/core/include"
    # jni.h + android/log.h from the AOSP tree (same headers the Soong-native
    # aosp_lib artifacts were built against)
    -I"$SHIM_AOSP/libnativehelper/include_jni"
    -I"$SHIM_AOSP/system/logging/liblog/include"
    # AOSP window-object ABI: the ANativeWindow bridge (design 5.1.1) uses the
    # REAL declarations instead of direction-1s hand-copied duplicate.
    -I"$SHIM_AOSP/frameworks/native/libs/nativewindow/include"
    -I"$SHIM_AOSP/frameworks/native/libs/nativebase/include"
    # transitive closure of <system/window.h>: native_handle_t and friends.
    # These are the same trees hwui itself compiles against, so the bridge and
    # hwui see identical layouts - which is the whole point of using the real
    # headers instead of a hand-copied ABI (design 5.1.1).
    -I"$SHIM_AOSP/system/core/libcutils/include"
    -I"$SHIM_AOSP/system/core/libsystem/include"
    -I"$SHIM_AOSP/system/core/libutils/include"
    -I"$SHIM_AOSP/hardware/libhardware/include"
    -I"$SHIM_AOSP/frameworks/native/libs/arect/include"
    # shim exported headers (staged: base five only)
    -I"$IPCM/interfaces/innerkits/ipc_core/include"
    -I"$IPCM/utils/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/samgr/pristine/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include"
)

BRIDGE_CXXFLAGS=( "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_INC[@]}" "${STAGE_INC[@]}" "${STAGE_DEFS[@]}" )
BRIDGE_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}"   "${MOD_INC[@]}" "${STAGE_INC[@]}" "${STAGE_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" BRIDGE_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" BRIDGE_CFLAGS ;;
    esac
done

# Vendored AOSP TUs: same flag face with AOSP's C++ standard (see CXX20_SRCS).
# Guard: the substitution must hit exactly one -std=c++17, otherwise the base
# flags changed and this pass would silently compile with the wrong standard.
if [ "${#CXX20_SRCS[@]}" -gt 0 ]; then
    BRIDGE_CXXFLAGS_CXX20=()
    _std_hits=0
    for f in "${BRIDGE_CXXFLAGS[@]}"; do
        if [ "$f" = "-std=c++17" ]; then f="-std=gnu++20"; _std_hits=$((_std_hits+1)); fi
        BRIDGE_CXXFLAGS_CXX20+=("$f")
    done
    [ "$_std_hits" -eq 1 ] || { log_error "CXX20 pass: expected one -std=c++17 in BRIDGE_CXXFLAGS, found $_std_hits (shim_env.sh base changed?)"; exit 1; }
    for s in "${CXX20_SRCS[@]}"; do
        shim_compile_one "$s" "$OBJDIR" BRIDGE_CXXFLAGS_CXX20
    done
fi

# BMS client TU: same flag face but with exceptions ON (nlohmann try/catch),
# mirroring how the bms/ability kit modules build their own TUs.
if [ -n "${BMS_CLIENT_TU:-}" ]; then
    BRIDGE_CXXFLAGS_EXC=()
    for f in "${BRIDGE_CXXFLAGS[@]}"; do
        [ "$f" = "-fno-exceptions" ] && f="-fexceptions"
        BRIDGE_CXXFLAGS_EXC+=("$f")
    done
    shim_compile_one "$BMS_CLIENT_TU" "$OBJDIR" BRIDGE_CXXFLAGS_EXC
fi

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" \
    -L"$AOSP_LIBLOG_DIR" -llog \
    -loh_kit_utils -loh_kit_hilog -loh_kit_begetutil -loh_kit_ipc -loh_kit_samgr \
    "${STAGE_LIBS[@]}"

# Closure gate — bridge policy: shim family + Bionic core + liblog.so
bad=0
needed=$(set -o pipefail; "$SHIM_READELF" -d "$OUT_SO" | awk '/NEEDED/{gsub(/[\[\]]/,"",$NF); print $NF}')
for n in $needed; do
    case "$n" in
        # libz.so joins the same class as liblog.so: an AOSP-built Bionic library
        # that already ships in /system/android/lib and is already a DT_NEEDED of
        # libandroid_runtime.so, so it is provably loadable in this very process.
        # minizip (compiled into this library for APK manifest parsing) needs its
        # inflate/crc32 entry points.
        # libinput.so joins liblog.so/libz.so by the same test: an AOSP-built
        # library that already ships in /system/android/lib (measured on device:
        # 715668 B) AND is already a DT_NEEDED of libandroid_runtime.so, hence
        # provably loadable in this very process.  It provides InputPublisher,
        # which owns the InputMessage encoding for the input data plane
        # (design input_adapter_design_v3).
        # libbinder.so/libutils.so join liblog.so/libz.so/libinput.so by the same
        # test: AOSP-built libraries that already ship in /system/android/lib AND
        # are already DT_NEEDED of libandroid_runtime.so, hence provably loadable
        # in this very process.  The audio adapters (AUDIO module) link them for
        # the binder/RefBase infrastructure the vendored AIDL cpp needs.
        # libsensor.so passes the same test: AOSP-built, ships in
        # /system/android/lib (64656 B measured on device) and is already a
        # DT_NEEDED of libandroid_runtime.so.  It provides BnSensorServer /
        # Sensor for the in-process sensorservice (SENSOR module).
        # libmedia.so / libbinder_ndk.so pass the same test (both DT_NEEDED of
        # libandroid_runtime.so, readelf-verified 2026-09-20).  They provide
        # BnResourceManagerService (NDK AIDL, static in libmedia) and the
        # AIBinder / AIBinder_toPlatformBinder runtime for the in-process
        # media.resource_manager (MEDIA module).
        # android.hardware.graphics.allocator-V2-ndk.so / android.hardware.graphics.common-V7-ndk.so /
        # android.hardware.common-V2-ndk.so (2026-11-10, GRALLOC module) pass the same test:
        # AOSP-built, deployed (deploy_manifest aosp_lib_spawn rows) and already DT_NEEDED of
        # libui.so, which libhwui.so needs -- provably loaded in this very process
        # (readelf, ECS 2026-11-10).  They provide BnAllocator and the graphics/common
        # Parcelable bodies for the in-process IAllocator.
        # libipc_single.z.so (2026-11-10): the ONE OH name admitted, and only
        # while the oh-kit IPC port really carries it as DT_SONAME.  The Mali
        # blob has a verneed on libipc_single.z.so and bionic resolves verneed
        # by soname, so compile_oh_kit_ipc.sh gives the port that soname and
        # every consumer relinked against it records this DT_NEEDED.  The deploy
        # scripts (P10) place /system/android/lib64/oh-kit/libipc_single.z.so ->
        # liboh_kit_ipc.so, and the Bionic default namespace never searches
        # /system/lib64, so OH's musl library of the same name is unreachable.
        libipc_single.z.so)
            _ipc_soname=$(set -o pipefail; "$SHIM_READELF" -d "$SHIM_OUT/liboh_kit_ipc.so" | awk '/SONAME/{gsub(/[\[\]]/,"",$NF); print $NF}')
            if [ "$_ipc_soname" != "libipc_single.z.so" ]; then
                log_error "closure: DT_NEEDED 'libipc_single.z.so' but out/oh-kit/liboh_kit_ipc.so has SONAME '${_ipc_soname:-<none>}'"; bad=1
            fi ;;
        # libpermission.so passes the same test as libsensor.so/libmedia.so:
        # AOSP-built (build_aosp_lib --group=spawn), ships in /system/android/lib64
        # (85432 B measured on device) and is already loaded in app processes by
        # libaudioclient.so / libmedia.so / libcamera_client.so. It provides
        # BnAppOpsService::onTransact and vtables for the in-process Tier-A "appops"
        # service (APPOPS module).
        libc.so|libm.so|libdl.so|libc++.so|liblog.so|libz.so|libinput.so|libbinder.so|libutils.so|libsensor.so|libmedia.so|libbinder_ndk.so|libpermission.so) ;;
        android.hardware.graphics.allocator-V2-ndk.so|android.hardware.graphics.common-V7-ndk.so|android.hardware.common-V2-ndk.so) ;;
        liboh_kit_*.so) ;;
        *) log_error "closure: forbidden DT_NEEDED '$n' in liboh_adapter_bridge.so"; bad=1 ;;
    esac
done
echo "DT_NEEDED: $needed"
[ "$bad" -eq 0 ] || exit 1
log_ok "closure OK: liboh_adapter_bridge.so"

out_size=$(stat -c%s "$OUT_SO")
out_md5=$(set -o pipefail; md5sum "$OUT_SO" | cut -c1-32)
log_ok "liboh_adapter_bridge.so (staged, modules: ${STAGE_MODULES[*]:-core-only}): $out_size bytes, md5 $out_md5"
