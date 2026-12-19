#!/bin/bash
# ============================================================================
# compile_oh_kit_begetutil.sh — stage 5.2: liboh_kit_begetutil.so
# (Direction 2 / Bionic. Template: compile_oh_kit_cutils.sh / shim_env.sh.)
#
# Contents: OH system-parameter CLIENT, full real port. On OH-musl the param
# base (workspace mmap + trie lookup) is embedded in musl libc itself
# (startup_init_with_param_base=false -> parameterbase built with -nostdlib
# INTO libc); a Bionic process has no musl, so this shim carries the whole
# stack itself:
#   - param base:    services/param/base (param_base/param_comm/param_trie)
#   - os adapter:    services/param/linux/param_osadp.c
#   - DAC + SELinux: services/param/adapter/param_dac.c + param_selinux.c
#                    + selinux_adapter parameter lib (contexts_trie/selinux_map/
#                      selinux_parameter/selinux_share_mem) — the device init
#                    creates PER-SELINUX-LABEL workspaces; a client built
#                    without PARAM_SUPPORT_SELINUX maps the wrong layout and
#                    cannot read labeled params, so this is NOT optional.
#   - client:        services/param/linux/param_message.c + param_request.c
#                    + services/param/manager/param_manager.c
#   - API surface:   interfaces/innerkits/syspara (C GetParameter family +
#                    C++ OHOS::system::GetParameter via param_wrapper.cpp)
#
# Adapter call sites served: OHOS::system::GetParameter (arsc_resolver.cpp:83,
# apk_manifest_jni.cpp:201), C GetParameter (android_os_SystemProperties.cpp:169),
# OHEnvironment persist.oh.adapter.enabled probe.
#
# Source:   src/framework/oh-kit/begetutil/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_begetutil.so  (links liboh_kit_utils for securec)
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

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/begetutil"
STAGING="$SHIM_OUT/src-begetutil"
OBJDIR="$SHIM_OUT/obj-begetutil"
OUT_SO="$SHIM_OUT/liboh_kit_begetutil.so"
SONAME="liboh_kit_begetutil.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

# Dependencies: securec from liboh_kit_utils.so (5.1); HiLogBasePrint for
# init_log.c INIT_AGENT logging from liboh_kit_hilog_base.so.
[ -f "$SHIM_OUT/liboh_kit_utils.so" ] || { log_error "liboh_kit_utils.so missing — build cutils first"; exit 1; }
[ -f "$SHIM_OUT/liboh_kit_hilog_base.so" ] || { log_error "liboh_kit_hilog_base.so missing — build hilog_base first"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

INIT="$STAGING/base/startup/init"
SELA="$STAGING/base/security/selinux_adapter"

SRCS=(
    # --- API surface (innerkits syspara; BUILD.gn syspara_sources + wrapper) ---
    "$INIT/interfaces/innerkits/syspara/param_comm.c"
    "$INIT/interfaces/innerkits/syspara/parameter.c"
    "$INIT/interfaces/innerkits/syspara/sysversion.c"
    "$INIT/interfaces/innerkits/syspara/param_wrapper.cpp"
    "$INIT/interfaces/innerkits/syscap/init_syscap.c"
    "$INIT/interfaces/innerkits/socket/init_socket.c"
    # --- param base (parameterbase composition incl. base+dac+selinux+osadp) ---
    "$INIT/services/param/base/param_base.c"
    "$INIT/services/param/base/param_comm.c"
    "$INIT/services/param/base/param_trie.c"
    "$INIT/services/param/adapter/param_dac.c"
    "$INIT/services/param/adapter/param_selinux.c"
    "$INIT/services/param/linux/param_osadp.c"
    # --- client (param_client_sources) ---
    "$INIT/services/param/linux/param_message.c"
    "$INIT/services/param/linux/param_request.c"
    "$INIT/services/param/manager/param_manager.c"
    # --- udid module (GetSerial_/GetDevUdid_ referenced by parameter.c).
    #     udid_adp.c (CalcDevUdid via mbedtls) deliberately NOT compiled: the
    #     standard (non-OHOS_LITE) GetDevUdid_ path only reads params
    #     (const.product.udid / devUdid) and never calls CalcDevUdid — verified
    #     in udid_comm.c; the calc fallback is OHOS_LITE-only. ---
    "$INIT/services/modules/udid/udid_comm.c"
    # --- init utils + log ---
    "$INIT/services/utils/init_hashmap.c"
    "$INIT/services/utils/list.c"
    "$INIT/services/utils/init_utils.c"
    "$INIT/services/log/init_log.c"
    "$INIT/services/log/init_commlog.c"
    # --- selinux_adapter parameter lib (libselinux_parameter_static) ---
    "$SELA/framework/policycoreutils/src/contexts_trie.c"
    "$SELA/framework/policycoreutils/src/selinux_map.c"
    "$SELA/framework/policycoreutils/src/selinux_parameter.c"
    "$SELA/framework/policycoreutils/src/selinux_share_mem.c"
)

MOD_INC=(
    -I"$INIT/interfaces/innerkits/include"
    -I"$INIT/interfaces/innerkits/include/syspara"
    -I"$INIT/interfaces/innerkits/syspara"
    -I"$INIT/interfaces/innerkits/include/param"
    -I"$INIT/interfaces/innerkits/init_module_engine/include"
    -I"$INIT/services/param/include"
    -I"$INIT/services/param/adapter"
    -I"$INIT/services/param/linux"
    -I"$INIT/services/param/base"
    -I"$INIT/services/param/manager"
    -I"$INIT/services/init/include"
    -I"$INIT/services/log"
    -I"$INIT/services/loopevent/include"
    -I"$INIT/services/loopevent/loop"
    -I"$INIT/services/loopevent/task"
    -I"$INIT/services/loopevent/timer"
    -I"$INIT/services/loopevent/socket"
    -I"$INIT/services/loopevent/signal"
    -I"$INIT/services/loopevent/utils"
    -I"$INIT/services/loopevent/idle"
    -I"$INIT/services/modules/init_hook"
    -I"$STAGING/third_party/cJSON"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog_base/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/hilog_base/pristine/base/hiviewdfx/hilog/interfaces/native/innerkits/include/hilog_base"
    -I"$SELA/framework/policycoreutils/include"
    -I"$SELA/interfaces/policycoreutils/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"
)

# Defines mirror the device build of parameterbase + libbegetutil:
#   _GNU_SOURCE INIT_AGENT (client side), PARAM_SUPPORT_SELINUX +
#   PARAMWORKSPACE_NEED_MUTEX (build_selinux=true on rk3568).
#   NOT defined: __MUSL__ (this is a Bionic port), SUPPORT_64BIT (arm32),
#   PARAM_BASE (that variant is the musl-embedded build).
MOD_DEFS=(-D_GNU_SOURCE -DINIT_AGENT -DPARAM_SUPPORT_SELINUX -DPARAMWORKSPACE_NEED_MUTEX)

BEGET_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}"   "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
BEGET_CXXFLAGS=( "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp) shim_compile_one "$s" "$OBJDIR" BEGET_CXXFLAGS ;;
        *)     shim_compile_one "$s" "$OBJDIR" BEGET_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" -loh_kit_utils -loh_kit_hilog_base
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_begetutil.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
