#!/bin/bash
# ============================================================================
# compile_oh_kit_cutils.sh — stage 5.1: liboh_kit_utils.so
# (Direction 2 / Bionic. FIRST shim script — doubles as the template.)
#
# Contents: OH c_utils subset (RefBase/sptr, Parcel, ashmem, string_ex,
#           unicode_ex, datetime_ex, directory_ex) + bounds_checking (securec)
#           + oh-kit common musl-ext (getprocpid family).
# Source:   src/framework/oh-kit/cutils/{pristine,patches,origin.txt}
#           (pristine fetched from ~/oh @ weekly_20260302; ~/oh itself is NOT
#            a build input — repo-sync-proof by construction)
# Output:   out/oh-kit/liboh_kit_utils.so
#
# Config note (NOT a stub): CONFIG_HILOG is deliberately left undefined, the
# official OH compile-time gate in c_utils utils_log.h — all UTILS_LOG* expand
# to nothing and the lib has ZERO hilog dependency. Matches the measured
# configuration. Revisit at stage 5.3: define CONFIG_HILOG + link the shim
# hilog_base to light c_utils logging back up.
#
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

MOD_DIR="$ADAPTER_ROOT/src/framework/oh-kit/cutils"
STAGING="$SHIM_OUT/src-cutils"
OBJDIR="$SHIM_OUT/obj-cutils"
OUT_SO="$SHIM_OUT/liboh_kit_utils.so"
SONAME="liboh_kit_utils.so"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$STAGING" "$OBJDIR" "$OUT_SO" ;;
    esac
done
mkdir -p "$SHIM_OUT" "$OBJDIR"

# --- stage: verify pristine, copy, apply patches ---
shim_stage_module "$MOD_DIR" "$STAGING"

CUTILS="$STAGING/commonlibrary/c_utils"
SECFN="$STAGING/third_party/bounds_checking_function"

SRCS=(
    "$CUTILS/base/src/parcel.cpp"
    "$CUTILS/base/src/refbase.cpp"
    "$CUTILS/base/src/string_ex.cpp"
    "$CUTILS/base/src/unicode_ex.cpp"
    "$CUTILS/base/src/ashmem.cpp"
    "$CUTILS/base/src/datetime_ex.cpp"
    "$CUTILS/base/src/directory_ex.cpp"
    # 7.0.0.39: LoadStringFromFile, used by ability's freeze_util.cpp
    "$CUTILS/base/src/file_ex.cpp"
    "$SHIM_COMMON_SRC/oh_shim_musl_ext.c"
)
for f in "$SECFN"/src/*.c; do SRCS+=("$f"); done

MOD_INC=(
    -I"$CUTILS/base/include"
    -I"$CUTILS/base/src"
    -I"$SECFN/include"
    -I"$SECFN/src"
)

CUTILS_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}"   "${MOD_INC[@]}" )
CUTILS_CXXFLAGS=( "${SHIM_CXXFLAGS_BASE[@]}" "${MOD_INC[@]}" )

# --- compile ---
for s in "${SRCS[@]}"; do
    case "$s" in
        *.cpp) shim_compile_one "$s" "$OBJDIR" CUTILS_CXXFLAGS ;;
        *)     shim_compile_one "$s" "$OBJDIR" CUTILS_CFLAGS ;;
    esac
done

# --- link + ship gate ---
shim_link_so "$SONAME" "$OUT_SO" "$OBJDIR"
shim_check_closure "$OUT_SO"

log_ok "liboh_kit_utils.so: $(ls -l "$OUT_SO" | awk '{print $5}') bytes, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
