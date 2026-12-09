#!/bin/bash
# ============================================================================
# build_oh_kit.sh — OH client shim libraries build entry (Direction 2 / Bionic)
# ============================================================================
#
# Builds the liboh_kit_* family: OH client source selectively ported and
# recompiled with the Bionic toolchain (AOSP prebuilts clang + assembled
# Bionic sysroot; see inner/oh-kit/shim_env.sh). Design:
#   doc/design/oh_interface_bionic_impl_design_v3.html  (interface-level design)
#   doc/design/app_fwk_bionic_design_v3.html/§7      (architecture)
#
# Source layout: src/framework/oh-kit/<module>/{pristine,patches,origin.txt}
#   (~/oh does NOT participate in shim builds — repo-sync-proof)
# Output: out/oh-kit/liboh_kit_<name>.so
# Deploy: /system/android/lib/oh-kit/  (device path unchanged until step 3) (via deploy/, later stage)
#
# liboh_adapter_bridge.so is NOT built here (2026-08-14): it moved to
# build_adapter.sh --target=liboh_adapter_bridge.so (inner/app-bridge/
# compile_oh_bridge.sh, same shim_env toolchain). It links liboh_kit_*, so
# run this script first.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
#
# Usage:
#   bash build_oh_kit.sh                       # all currently-enabled shims
#   bash build_oh_kit.sh --target=utils
#   bash build_oh_kit.sh --target=utils,hilog --clean
# ============================================================================
set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

export BUILD_INNER_INVOKED=1

# Stage-gated roster: modules appear here the moment their compile script
# lands (impl plan 5.1 -> 5.5, then 6.x business groups).
# Order is the dependency DAG, not the historical unlock order: a target may
# only appear after every liboh_kit_* it links against.  A full `--clean` run
# links strictly in this order, so the in-tree consumer (the selftest) comes
# last.  (2026-08-06: the previous order had the bridge and selftest at
# positions 7-8, ahead of the rs/wm/surface/mmi/ability libraries they link
# - incremental builds hid it because the prior .so files were still lying in
# out/, a clean rebuild failed with "unable to find library -loh_kit_ability".
# The other consumer, liboh_adapter_bridge.so, is built by build_adapter.sh
# after this roster.)
declare -a ALL_TARGETS=(
    # --- foundation, in dependency order among themselves ---
    "cutils"
    "hilog_base"
    "begetutil"
    "hilog"
    "ipc"
    "samgr"
    # beget_proxy: OH param watcher client (WatchParameter -> param_watcher SA);
    # needs begetutil + ipc + samgr.  Consumer: oh_param_watcher.cpp (D3.5-03).
    "beget_proxy"
    "eventhandler"
    # --- OH client modules ---
    "surface"
    "media_foundation"   # histreamer core subset (avcodec stack base)
    # avcodec moved after bms (2026-11-02): its manifest links -loh_kit_bms.
    # audio_policy / audio_renderer moved after accesstoken: their manifests link
    # -loh_kit_ability, -loh_kit_bms, and -loh_kit_accesstoken.
    "native_image"   # OH_NativeImage (SurfaceTexture backend); depends on surface
    "display_buffer_vdi"   # rk3568 display-buffer VDI (gralloc gbm + libdrm), Bionic build; dlopen'd by display_mapper
    "display_mapper"       # IMapper passthrough (libmapper_service_1.x.z.so face); depends on surface
    "rs"
    # camera (C-1 of camera_adapter_design_v3): OH camera_service (SA 3008) client
    # face — the GENERATED IDL proxies + the HDI camera metadata library.  Needs
    # surface staged first (icamera_service.h reaches ibuffer_producer.h) and
    # links -loh_kit_ipc / -loh_kit_samgr / -loh_kit_hilog.
    "camera"
    "mmi"
    "ability"
    # imf (P1 of input_method_adapter_design_v3): IMF client half. Needs mmi
    # (KeyEvent value types + cJSON) and ability (ElementName / BundleInfo)
    # staged and linked first.
    "imf"
    # bms (6.2) needs ability staged first: shared appexecfwk_base / gen-idl
    # headers come from src-ability, and it links -loh_kit_ability.
    "bms"
    # avcodec: OH av_codec IPC client + OH_VideoDecoder CAPI (hardware decode).
    # Needs media_foundation and links -loh_kit_bms (SHIM_DEPS in its manifest;
    # codec_client.cpp asks BMS for the caller bundle name), so it builds here.
    "avcodec"
    # form (batch 2, appwidget domain): IFormMgr client proxy. Needs ability
    # staged first — FormInfo/FormStateInfo value types + Want come from the
    # appexecfwk_base/ability_base staging, and it links -loh_kit_ability.
    "form"
    # ces (6.8-CES, broadcast domain) needs ability staged (inner_api headers,
    # Want) and links -loh_kit_ability / -loh_kit_eventhandler.
    "ces"
    # datashare (6.8-DATASHARE, contentprovider domain) needs ability staged
    # (want/uri/rdb value types) and links -loh_kit_ability.
    "datashare"
    # netconn (6.8-NETCONN, connectivity domain) — foundation deps only.
    "netconn"
    # accesstoken (6.8-ACCESSTOKEN, appops domain) — foundation deps only.
    "accesstoken"
    # audio_policy / audio_renderer: OH audio_framework client stack; link ability, bms, accesstoken.
    "audio_policy"
    "audio_renderer"
    # workschedclient (6.8-WORKSCHED, jobscheduler domain) — foundation deps only.
    "workschedclient"
    # power (6.8-POWER, power domain) — foundation deps only. PowerMgrClient +
    # RunningLock; the OH callback stubs are out of scope, see the script header.
    "power"
    # thermal (6.8-THERMAL, thermal domain) — foundation deps only.
    # ThermalMgrClient + the two callback stubs.  Hard prerequisite of the power
    # domain: AOSP builds PowerManager from the power AND thermalservice binders.
    "thermal"
    # vsync (6.4 vsync client) — needs eventhandler + accesstoken staged.
    "vsync"
    "wm"
    # zygote-x child specialization: HapDomainSetcontext + SetSelfTokenID
    # (design 3.3-H small items; ported because a Bionic process cannot load
    # the musl libhap_restorecon.z.so).
    "appsec"
    # --- consumer: links against the modules above ---
    "selftest"
)

CLEAN=0
DRY_RUN=0
TARGETS=()

print_help() {
    cat <<EOF
Usage: $0 [--clean] [--target=<list>] [--dry-run] [--help]

Builds OH client shim libraries (liboh_kit_*.so) for the Bionic app process.
(liboh_adapter_bridge.so moved to build_adapter.sh.)

Valid --target= values (comma-separated, default: all):
EOF
    for t in "${ALL_TARGETS[@]}"; do echo "  $t"; done
}

for arg in "$@"; do
    case "$arg" in
        --clean)    CLEAN=1 ;;
        --dry-run)  DRY_RUN=1 ;;
        --target=*) IFS=',' read -ra TARGETS <<< "${arg#--target=}" ;;
        --help|-h)  print_help; exit 0 ;;
        *)          log_error "Unknown arg: $arg"; print_help; exit 1 ;;
    esac
done

[ ${#TARGETS[@]} -eq 0 ] && TARGETS=("${ALL_TARGETS[@]}")

for t in "${TARGETS[@]}"; do
    valid=0
    for v in "${ALL_TARGETS[@]}"; do [ "$t" = "$v" ] && valid=1 && break; done
    if [ "$valid" -eq 0 ]; then
        log_error "Unknown target: $t (valid: ${ALL_TARGETS[*]})"
        exit 1
    fi
done

FORWARD_ARGS=()
[ "$CLEAN" = "1" ] && FORWARD_ARGS+=(--clean)

log_info "build_oh_kit: targets=${TARGETS[*]} clean=$CLEAN"

# The selftest (last target) links an arm64 executable; its crt objects come from a different build step than
# the kits' (inner/oh-kit/exe_crt.sh).  Check them before the first kit, a dry run included, instead of failing
# only after every kit library is built (T177; T167 hit it at the end).
case " ${TARGETS[*]} " in
    *" selftest "*)
        source "$SCRIPT_DIR/inner/oh-kit/exe_crt.sh"
        exe_crt_check || { log_error "[selftest] executable crt objects missing (see above): no kit was built"; exit 1; }
        ;;
esac

for t in "${TARGETS[@]}"; do
    script="$SCRIPT_DIR/inner/oh-kit/compile_oh_kit_${t}.sh"
    [ -f "$script" ] || { log_error "missing $script"; exit 1; }
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: bash $script ${FORWARD_ARGS[*]}"
    else
        log_info "[$t] dispatching to $(basename "$script")"
        bash "$script" "${FORWARD_ARGS[@]}" || {
            rc=$?
            log_error "[$t] $(basename "$script") failed (exit $rc)" >&2
            exit "$rc"
        }
    fi
done

log_ok "build_oh_kit complete: ${TARGETS[*]}"
