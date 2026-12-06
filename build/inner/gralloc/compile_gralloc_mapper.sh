#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_gpu_shim.sh --target=gralloc_mapper" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_gralloc_mapper.sh -- build mapper.oh.so, the stable-C AIMapper (V5)
# that AOSP 17 libui loads via AServiceManager_openDeclaredPassthroughHal(
# "mapper", "oh").  Design: doc/design/core-service/graphics_rendering_design_v3.html 第 6 章
# chapters 6 and 10.
#
# Sources (all local-authoritative, src/framework/app-bridge/gralloc/):
#   mapper/oh_mapper.cpp           the AIMapper implementation (direct dmabuf)
#   common/oh_gralloc_format.cpp   format / usage / handle rules shared with the
#                                  in-process IAllocator in liboh_adapter_bridge.so
#   gen-aidl/include               vendored AOSP 17 NDK-AIDL headers (origin.txt)
# AOSP headers (source tree, never out/): stable-c IMapper.h + implutils, NDK
# binder headers, libbase / liblog / libcutils / libsync / arect.
#
# Output: out/gpu-shim/mapper.oh.so   (deployed to /system/android/lib64/, the
# Bionic default namespace search path: android_load_sphal_library falls back
# to a plain dlopen there because this process has no sphal/vendor namespace).
#
# Usage: bash build/build_gpu_shim.sh --target=gralloc_mapper   (ECS only)
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/../oh-kit/shim_env.sh"

GR="$ADAPTER_ROOT/src/framework/app-bridge/gralloc"
WORK="$ADAPTER_ROOT/out/gpu-shim/obj-gralloc-mapper"
OUT_SO="$ADAPTER_ROOT/out/gpu-shim/mapper.oh.so"
SONAME="mapper.oh.so"
AOSP_CORE_LIBS="$ADAPTER_ROOT/out/aosp_lib/core"
AOSP_SPAWN_LIBS="$ADAPTER_ROOT/out/aosp_lib/spawn"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$WORK" "$OUT_SO" ;;
    esac
done

# ----------------------------------------------------------------------------
log_info "gralloc mapper: 0/4 preconditions"
# ----------------------------------------------------------------------------
for f in "$GR/mapper/oh_mapper.cpp" "$GR/common/oh_gralloc_format.cpp" "$GR/common/oh_gralloc_format.h" \
         "$GR/gen-aidl/files.md5"; do
    [ -f "$f" ] || { log_error "gralloc mapper: missing $f"; exit 1; }
done
( cd "$GR/gen-aidl" && md5sum -c --quiet files.md5 ) \
    || { log_error "gralloc mapper: gen-aidl/ deviates from files.md5 (regenerate per gen-aidl/origin.txt)"; exit 1; }
for f in "$AOSP_CORE_LIBS/liblog.so" "$AOSP_CORE_LIBS/libcutils.so" "$AOSP_SPAWN_LIBS/libsync.so"; do
    [ -f "$f" ] || { log_error "gralloc mapper: $f missing (build_aosp_lib.sh --group=core / spawn)"; exit 1; }
done
SC="$SHIM_AOSP/hardware/interfaces/graphics/mapper/stable-c"
[ -f "$SC/implutils/include/android/hardware/graphics/mapper/utils/IMapperProvider.h" ] \
    || { log_error "gralloc mapper: AOSP stable-c implutils headers missing under $SC"; exit 1; }
mkdir -p "$WORK" "$(dirname "$OUT_SO")"
rm -f "$WORK"/*.o

# ----------------------------------------------------------------------------
log_info "gralloc mapper: 1/4 compile"
# ----------------------------------------------------------------------------
# -DANDROID: Soong defines it for every Android target and AOSP headers key on
# it (memory feedback_compile_align_aosp).  gnu++20: implutils'
# provideStandardMetadata / applyStandardMetadata are C++20-only, and minigbm's
# mapper.minigbm builds with cpp_std c++20 for the same reason.
# -fvisibility=hidden: the export face is exactly the two extern "C" symbols.
MAPPER_INC=(
    -I"$GR/common"
    -I"$GR/gen-aidl/include"
    -I"$SC/include"
    -I"$SC/implutils/include"
    -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_ndk"
    -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_cpp"
    -I"$SHIM_AOSP/frameworks/native/libs/binder/ndk/include_platform"
    -I"$SHIM_AOSP/frameworks/native/libs/arect/include"
    -I"$SHIM_AOSP/system/libbase/include"
    -I"$SHIM_AOSP/system/logging/liblog/include"
    -I"$SHIM_AOSP/system/core/libcutils/include"
    -I"$SHIM_AOSP/system/core/libsync/include"
)
MAPPER_CXXFLAGS=(
    "${SHIM_ARCHFLAGS[@]}"
    -std=gnu++20 -fno-rtti -fno-exceptions
    -DANDROID
    -fPIC -Os -ffunction-sections -fdata-sections
    -fvisibility=hidden -fvisibility-inlines-hidden
    -Wall -Wno-unused-parameter -Wno-unused-variable -Wno-nullability-completeness
    -nostdlibinc
    "${SHIM_CXXINC[@]}"
    "${SHIM_SYSINC[@]}"
    "${MAPPER_INC[@]}"
)
for src in "$GR/mapper/oh_mapper.cpp" "$GR/common/oh_gralloc_format.cpp"; do
    base=$(basename "$src" .cpp)
    echo "  CXX $(basename "$src")"
    "$SHIM_CXX" "${MAPPER_CXXFLAGS[@]}" -c "$src" -o "$WORK/$base.o"
done

# ----------------------------------------------------------------------------
log_info "gralloc mapper: 2/4 link $SONAME"
# ----------------------------------------------------------------------------
"$SHIM_CXX" "${SHIM_ARCHFLAGS[@]}" "${SHIM_ARCH_LDFLAGS[@]}" -shared -nostdlib \
    -Wl,-soname,"$SONAME" \
    -Wl,--no-undefined -Wl,-z,defs \
    -Wl,--gc-sections -Wl,--hash-style=both \
    -Wl,--exclude-libs,libclang_rt.builtins-aarch64-android.a \
    -Wl,--exclude-libs,libunwind.a \
    "$SHIM_CRTBEGIN" \
    "$WORK"/*.o \
    -L"$SHIM_BIONIC_LIBS" -L"$AOSP_CORE_LIBS" -L"$AOSP_SPAWN_LIBS" \
    -llog -lcutils -lsync \
    -lc -lm -ldl -lc++ \
    "$SHIM_BUILTINS" "$SHIM_UNWIND" \
    "$SHIM_CRTEND" \
    -o "$OUT_SO"
"$SHIM_STRIP" --strip-unneeded "$OUT_SO"
log_ok "gralloc mapper: linked $OUT_SO ($(stat -c%s "$OUT_SO") bytes)"

# ----------------------------------------------------------------------------
log_info "gralloc mapper: 3/4 ship gates"
# ----------------------------------------------------------------------------
# grep -c ... || true, never grep -q: under pipefail grep -q's early exit
# SIGPIPEs the producer and fails a good artifact (see compile_egl_glue.sh).
GATE_FAIL=0
"$SHIM_READELF" -d -W "$OUT_SO" > "$WORK/dynamic.txt"
"$SHIM_READELF" --dyn-syms -W "$OUT_SO" > "$WORK/dynsyms.txt"
awk '$1 ~ /^[0-9]+:$/ && $7!="UND" && $8!=""{print $8}' "$WORK/dynsyms.txt" | sed 's/@.*//' | sort -u > "$WORK/exported.txt"

# gate 1: SONAME is the name libui dlopen's
SO_NAME=$(awk '/SONAME/{gsub(/[\[\]]/,"",$NF); print $NF}' "$WORK/dynamic.txt")
if [ "$SO_NAME" = "$SONAME" ]; then
    log_ok "gate 1 PASS: SONAME == $SONAME"
else
    log_error "gate 1 FAIL: SONAME '$SO_NAME', expected '$SONAME'"; GATE_FAIL=1
fi

# gate 2: the loader entry and the version marker are exported.  libui dlsym's
# AIMapper_loadIMapper WITHOUT a null check (Gralloc5.cpp), so a missing export
# is a crash, not a fallback.
for sym in AIMapper_loadIMapper ANDROID_HAL_MAPPER_VERSION; do
    if [ "$(grep -c "^$sym\$" "$WORK/exported.txt" || true)" -eq 0 ]; then
        log_error "gate 2 FAIL: '$sym' is not exported"; GATE_FAIL=1
    fi
done
[ "$GATE_FAIL" -eq 0 ] && log_ok "gate 2 PASS: AIMapper_loadIMapper + ANDROID_HAL_MAPPER_VERSION exported"

# gate 3: DT_NEEDED whitelist -- Bionic + the three AOSP core libraries this
# mapper is designed to use.  No *.z.so, no oh-kit library (decision D1: the
# mapper talks to dmabuf directly).
N_BAD=0
while read -r n; do
    case "$n" in
        libc.so|libm.so|libdl.so|libc++.so|liblog.so|libcutils.so|libsync.so) ;;
        *) log_error "gate 3: forbidden DT_NEEDED '$n'"; N_BAD=$((N_BAD+1)) ;;
    esac
done < <(awk '/NEEDED/{gsub(/[\[\]]/,"",$NF); print $NF}' "$WORK/dynamic.txt")
if [ "$N_BAD" -eq 0 ]; then
    log_ok "gate 3 PASS: DT_NEEDED = $(awk '/NEEDED/{gsub(/[\[\]]/,"",$NF); printf "%s ", $NF}' "$WORK/dynamic.txt")"
else
    GATE_FAIL=1
fi

# ----------------------------------------------------------------------------
log_info "gralloc mapper: 4/4 summary"
# ----------------------------------------------------------------------------
log_info "gralloc mapper: $(grep -c . "$WORK/exported.txt" || true) exported symbols, md5 $(md5sum "$OUT_SO" | cut -c1-32)"
if [ "$GATE_FAIL" -ne 0 ]; then
    log_error "gralloc mapper: ship gates FAILED"
    exit 1
fi
log_ok "gralloc mapper: all 3 ship gates PASS -> $OUT_SO"
