#!/bin/bash
# ============================================================================
# compile_oh_kit_hilog_base.sh — stage 5.2 prerequisite: liboh_kit_hilog_base.so
# (Direction 2 / Bionic. Template: compile_oh_kit_cutils.sh / shim_env.sh.)
#
# OH's own layering split: libhilog_base.z.so is the dependency-free mini
# client (HiLogBasePrint -> direct hilogd socket write, no param/level check),
# separate from the full libhilog. Ported here as its own shim because the
# init/param stack (begetutil) and c_utils CONFIG_HILOG both log through
# HiLogBasePrint — they must not wait for the full hilog client (stage 5.3,
# which itself depends on begetutil for level params). Dependency DAG:
#   utils -> hilog_base -> begetutil -> hilog(5.3) -> ipc -> samgr
#
# Contents: frameworks/libhilog/base/hilog_base.c (single TU).
# Source:   src/framework/oh-kit/hilog_base/{pristine,patches,origin.txt}
# Output:   out/oh-kit/liboh_kit_hilog_base.so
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

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/hilog_base"
STAGING="$SHIM_OUT/src-hilog_base"
OBJDIR="$SHIM_OUT/obj-hilog_base"
OUT_SO="$SHIM_OUT/liboh_kit_hilog_base.so"
SONAME="liboh_kit_hilog_base.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

[ -f "$SHIM_OUT/liboh_kit_utils.so" ] || { log_error "liboh_kit_utils.so missing — build cutils first"; exit 1; }

shim_stage_module "$MOD_DIR" "$STAGING"

HILOG="$STAGING/base/hiviewdfx/hilog"

SRCS=(
    "$HILOG/frameworks/libhilog/base/hilog_base.c"
    "$HILOG/frameworks/libhilog/vsnprintf/vsnprintf_s_p.c"
)

MOD_INC=(
    -I"$HILOG/frameworks/libhilog/include"
    -I"$HILOG/frameworks/libhilog/vsnprintf/include"
    -I"$HILOG/interfaces/native/innerkits/include"
    -I"$HILOG/interfaces/native/innerkits/include/hilog_base"
    -I"$ADAPTER_ROOT/src/framework/oh-kit/cutils/pristine/third_party/bounds_checking_function/include"
)

HB_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}"   "${MOD_INC[@]}" )
HB_CXXFLAGS=( "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_INC[@]}" )

for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp|*.cc) shim_compile_one "$s" "$OBJDIR" HB_CXXFLAGS ;;
        *)          shim_compile_one "$s" "$OBJDIR" HB_CFLAGS ;;
    esac
done

shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR" -loh_kit_utils
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_hilog_base.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
