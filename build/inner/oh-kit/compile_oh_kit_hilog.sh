#!/bin/bash
# ============================================================================
# compile_oh_kit_hilog.sh — stage 5.3: liboh_kit_hilog.so
# (Direction 2 / Bionic. Template: compile_oh_kit_cutils.sh / shim_env.sh.)
#
# Contents: the FULL OH hilog client — HiLogPrint + C++ HiLog::Info/Warn/Error
# + hilogd socket write path + level control via system params. Source list is
# the exact libhilog_source template set from frameworks/libhilog/BUILD.gn:41-124
# (ohos platform branch): hilog.cpp hilog_printf.cpp + param/properties.cpp +
# ioctl/log_ioctl.cpp + socket/*.cpp (9) + utils/{log_print,log_utils}.cpp +
# vsnprintf_s_p.c.
#
# Defines mirror the device build: __RECV_MSG_WITH_UCRED_ __OHOS__.
# HILOG_USE_MUSL is deliberately NOT defined (this is a Bionic port).
#
# Serves the 133+ adapter call sites (HiLog:: inline wrappers + bare HiLogPrint
# at core/jni/adapter_bridge.cpp:58) and restores the hilog observation channel
# for all later stages. Hard prerequisite of the zygote-x rendering stage.
#
# Note: vsnprintfp_s is also compiled into liboh_kit_hilog_base.so (same
# pristine source, identical code) — duplicate export is benign; the two libs
# mirror OH's own libhilog / libhilog_base split.
#
# Source:   src/framework/oh-kit/hilog/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_hilog.so (links utils + begetutil)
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

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/hilog"
STAGING="$SHIM_OUT/src-hilog"
OBJDIR="$SHIM_OUT/obj-hilog"
OUT_SO="$SHIM_OUT/liboh_kit_hilog.so"
SONAME="liboh_kit_hilog.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

[ -f "$SHIM_OUT/liboh_kit_utils.so" ] || { log_error "liboh_kit_utils.so missing — build cutils first"; exit 1; }
[ -f "$SHIM_OUT/liboh_kit_begetutil.so" ] || { log_error "liboh_kit_begetutil.so missing — build begetutil first"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

LH="$STAGING/base/hiviewdfx/hilog/frameworks/libhilog"
HINC="$STAGING/base/hiviewdfx/hilog/interfaces/native/innerkits/include"

SRCS=(
    "$LH/hilog.cpp"
    "$LH/hilog_printf.cpp"
    "$LH/param/properties.cpp"
    "$LH/ioctl/log_ioctl.cpp"
    "$LH/socket/dgram_socket_client.cpp"
    "$LH/socket/dgram_socket_server.cpp"
    "$LH/socket/hilog_input_socket_client.cpp"
    "$LH/socket/hilog_input_socket_server.cpp"
    "$LH/socket/seq_packet_socket_client.cpp"
    "$LH/socket/seq_packet_socket_server.cpp"
    "$LH/socket/socket.cpp"
    "$LH/socket/socket_client.cpp"
    "$LH/socket/socket_server.cpp"
    "$LH/utils/log_print.cpp"
    "$LH/utils/log_utils.cpp"
    "$LH/vsnprintf/vsnprintf_s_p.c"
)
# OH 7.0.0.39 libhilog calls the sandbox-log client directly. Compile the
# complete client implementation instead of replacing its API with no-ops.
SANDBOX="$STAGING/base/hiviewdfx/hilog/frameworks/sandbox_log"
for s in "$SANDBOX"/*.cpp; do SRCS+=("$s"); done
SRCS+=("$STAGING/third_party/cJSON/cJSON.c")

MOD_INC=(
    -I"$STAGING/base/hiviewdfx/hilog/frameworks/include"
    -I"$LH/include"
    -I"$LH/param/include"
    -I"$LH/ioctl/include"
    -I"$LH/socket/include"
    -I"$LH/utils/include"
    -I"$LH/vsnprintf/include"
    -I"$HINC"
    -I"$HINC/hilog"
    -I"$STAGING/base/hiviewdfx/hilog/interfaces/sandbox_log/include"
    -I"$SANDBOX/include"
    -I"$STAGING/third_party/cJSON"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/begetutil/pristine/base/startup/init/interfaces/innerkits/include/syspara"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/commonlibrary/c_utils/base/include"   # singleton.h (sandbox_logger.h, 7.0.0.39)
)

MOD_DEFS=(-D__RECV_MSG_WITH_UCRED_ -D__OHOS__)

HILOG_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}"   "${MOD_INC[@]}" "${MOD_DEFS[@]}" )
HILOG_CXXFLAGS=( "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_INC[@]}" "${MOD_DEFS[@]}" -Wno-deprecated-declarations )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" HILOG_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" HILOG_CFLAGS ;;
    esac
done

# 7.0.0.39 sandbox_log reaches HiLogBasePrint (hilog_base/log_base.h).
shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" -loh_kit_utils -loh_kit_begetutil -loh_kit_hilog_base
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_hilog.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
