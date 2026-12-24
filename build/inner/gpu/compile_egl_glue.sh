#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_gpu_shim.sh (or restore_after_sync.sh)" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_egl_glue.sh -- build libGLES_mali.so (the D-class EGL glue) and
# gpu_ns_probe (the single-instance positive control).
# Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html chapter 7
#         and section 10.3 (glue gates).
#
# What gets built
#   libGLES_mali.so   The vendor "driver" AOSP's EGL Loader dlopen's.  It
#                     presents the blob's whole egl*/gl* export face: most
#                     entries are generated signature-agnostic tail jumps, four
#                     are hand-written because they carry semantics, and four
#                     more are synthesised because the blob lacks them.
#                     SONAME libGLES_mali.so, lives in the Bionic world
#                     (default namespace) -- NOT in the mali namespace, which is
#                     the musl island it manages from outside.
#   gpu_ns_probe      Standalone binary, BUILT BUT NEVER RUN BY THIS SCRIPT.
#                     Running it is a device step (design 10.3 gate 3).
#
# Inputs it will not generate for you
#   out/gpu-shim/libmc.so + out/gpu-mali/gen/  come from compile_libmc.sh, and
#   the glue MUST be built from the same generation run: mc_bind() checks the
#   table length at run time and refuses a mismatch.  This script therefore
#   requires them rather than regenerating them behind your back.
#
# Usage: bash build/inner/gpu/compile_egl_glue.sh [--clean]
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/../oh-kit/shim_env.sh"

GLUE_SRC="$ADAPTER_ROOT/src/framework/gpu-mali/egl-glue"
LIBMC_SRC="$ADAPTER_ROOT/src/framework/gpu-mali/libmc"
DATA="$ADAPTER_ROOT/src/framework/gpu-mali/data"
DEF="$DATA/mali_dynsym_def.txt"

WORK="$ADAPTER_ROOT/out/gpu-mali"
MC_GEN="$WORK/gen"            # produced by compile_libmc.sh
GEN="$WORK/gen-glue"
OBJ="$WORK/obj-glue"
OBJ_PROBE="$WORK/obj-probe"
OUT_SO="$ADAPTER_ROOT/out/gpu-shim/libGLES_mali.so"
OUT_BIN="$ADAPTER_ROOT/out/gpu-shim/gpu_ns_probe"

GLUE_SONAME="libGLES_mali.so"

# Device path of the Bionic linker, for gpu_ns_probe's PT_INTERP.  Same value
# deploy_update.sh P4.1 pushes the linker to; a probe with the wrong interpreter
# cannot start at all.
PROBE_INTERP="/system/android/bin/linker64"

for arg in "$@"; do
    case "$arg" in
        --clean) rm -rf "$GEN" "$OBJ" "$OBJ_PROBE" "$OUT_SO" "$OUT_BIN" ;;
    esac
done

# ----------------------------------------------------------------------------
log_info "glue: 0/6 preconditions"
# ----------------------------------------------------------------------------
[ -f "$DEF" ] || { log_error "glue: missing $DEF (measured data floor)"; exit 1; }
[ -f "$MC_GEN/mc_backend_fill.c" ] || {
    log_error "glue: $MC_GEN/mc_backend_fill.c missing — run build/inner/gpu/compile_libmc.sh first"
    exit 1
}
[ -f "$MC_GEN/mc_slots.h" ] || {
    log_error "glue: $MC_GEN/mc_slots.h missing — run build/inner/gpu/compile_libmc.sh first"
    exit 1
}
[ -f "$ADAPTER_ROOT/out/gpu-shim/libmc.so" ] || {
    log_error "glue: out/gpu-shim/libmc.so missing — run build/inner/gpu/compile_libmc.sh first"
    exit 1
}
# liboh_kit_surface provides NativeWindowHandleOpt (the four C entry points the
# blob calls) AND, by being a DT_NEEDED of the glue, guarantees that the one
# instance is already loaded in the default namespace before the blob's own
# libsurface.z.so dependency is resolved.  That ordering is a precondition of
# the single-instance hypothesis in design 6.3.
[ -f "$SHIM_OUT/liboh_kit_surface.so" ] || {
    log_error "glue: liboh_kit_surface.so missing — run compile_oh_kit_surface.sh first"
    exit 1
}
# android_get_exported_namespace lives in libdl_android.so, NOT in libdl.so:
# bionic/libdl/libdl_android.map.txt puts it in the LIBDL_ANDROID version of a
# SEPARATE library, and the deployed libdl.so exports no namespace symbol at
# all (verified on the artifact, 2026-08-07).  It is already part of the
# deployed Bionic world (the "spawn" group), so the glue links it rather than
# reaching for the linker's private __loader_ symbol.
AOSP_SPAWN_LIBS="$ADAPTER_ROOT/out/aosp_lib/spawn"
[ -f "$AOSP_SPAWN_LIBS/libdl_android.so" ] || {
    log_error "glue: $AOSP_SPAWN_LIBS/libdl_android.so missing — run build_aosp_lib.sh --group=spawn first"
    exit 1
}
# HiLogPrint: the diagnostic channel.  See src/framework/gpu-mali/egl-glue/glue_diag.h
# for why this and not __android_log_* (whose transport does not exist here).
[ -f "$SHIM_OUT/liboh_kit_hilog.so" ] || {
    log_error "glue: liboh_kit_hilog.so missing — run compile_oh_kit_hilog.sh first"
    exit 1
}
SURF_INC_ROOT="$SHIM_OUT/src-surface/foundation/graphic/graphic_surface/interfaces/inner_api"
[ -d "$SURF_INC_ROOT/surface" ] || {
    log_error "glue: surface staging headers missing at $SURF_INC_ROOT — run compile_oh_kit_surface.sh first"
    exit 1
}

mkdir -p "$GEN" "$OBJ" "$OBJ_PROBE" "$(dirname "$OUT_SO")"

# ----------------------------------------------------------------------------
log_info "glue: 1/6 generate thunks from $(basename "$DEF")"
# ----------------------------------------------------------------------------
bash "$GLUE_SRC/gen_thunks.sh" "$DEF" "$GEN"

# ----------------------------------------------------------------------------
log_info "glue: 2/6 compile"
# ----------------------------------------------------------------------------
# Include roots:
#   EGL/*        AOSP's own EGL headers -- the glue's typed entries must match
#                the prototypes the AOSP wrapper was compiled against, and the
#                compiler checks that for us because we define the very symbols
#                those headers declare.
#   nativewindow AOSP <system/window.h> closure: the ANativeWindow layout the
#   /nativebase  AdapterAnw uses.  Taken from the real headers -- a transcribed
#   /arect       struct here would be a silent wrong-offset write.
#   SURF_INC     OH's inner-api surface headers (NativeWindowHandleOpt and the
#                NativeWindowOperation codes), from the surface kit's staged
#                pristine tree.
#   MC_GEN       mc_slots.h + mc_backend_fill.c (libmc generation run)
#   LIBMC_SRC    mc_musl_abi.h, for the D5 runtime ABI cross-check
GLUE_INC=(
    -I"$GLUE_SRC"
    -I"$GEN"
    -I"$MC_GEN"
    -I"$LIBMC_SRC"
    -I"$SHIM_AOSP/frameworks/native/opengl/include"
    -I"$SHIM_AOSP/frameworks/native/libs/nativewindow/include"
    -I"$SHIM_AOSP/frameworks/native/libs/nativebase/include"
    -I"$SHIM_AOSP/frameworks/native/libs/arect/include"
    -I"$SHIM_AOSP/system/core/libsystem/include"
    -I"$SHIM_AOSP/system/core/libcutils/include"
    -I"$SURF_INC_ROOT"
    -I"$SURF_INC_ROOT/surface"
    -I"$SURF_INC_ROOT/buffer_handle"
    -I"$SURF_INC_ROOT/utils"
)

# -fvisibility=hidden: the exported face is opt-in.  The generated thunks get
# their visibility from `.globl` in the assembler, and the typed C entries from
# EGLAPI, so the dynsym ends up holding exactly the driver face and none of the
# internals.
#
# -DANDROID IS LOAD-BEARING, NOT COSMETIC.  Soong defines it for every Android
# target, so AOSP headers treat it as always-on.  KHR/khrplatform.h:100-107 keys
# the visibility attribute on `defined(ANDROID)` -- note the spelling: NOT
# __ANDROID__, which the toolchain sets by itself.  Without -DANDROID, EGLAPI
# expands to NOTHING, -fvisibility=hidden then hides every typed EGL entry, and
# --gc-sections drops them: the driver links fine and silently ships without
# eglGetDisplay / eglCreateWindowSurface.  Gate 1 and gate 4 caught exactly that
# on the first build of this script.  The lesson generalises past this one macro
# (memory feedback_compile_align_aosp): a hand-rolled clang invocation over AOSP
# headers must reproduce Soong's defines, because every `defined(ANDROID)` in
# those headers silently takes the wrong branch otherwise.
GLUE_CFLAGS=(
    "${SHIM_ARCHFLAGS[@]}"
    -std=c11
    -DANDROID
    -fPIC -Os -ffunction-sections -fdata-sections
    -fvisibility=hidden
    -Wall -Wno-unused-parameter
    -nostdlibinc
    "${SHIM_SYSINC[@]}"
    "${GLUE_INC[@]}"
)

GLUE_TU=(
    "$GLUE_SRC/glue_init.c"
    "$GLUE_SRC/glue_display.c"
    "$GLUE_SRC/glue_window.c"
    "$GLUE_SRC/glue_image.c"
    "$GEN/glue_names.c"
    "$GEN/glue_thunks.S"
    # Generated for the glue by gen_libmc.sh: takes the address of every Bionic
    # target and hands the table to mc_bind.  This is the one file that must see
    # the real Bionic, which is why libmc does not compile it.
    "$MC_GEN/mc_backend_fill.c"
)

# mc_backend_fill.c declares every Bionic target as `extern char name[]` on
# purpose: it only ever takes addresses, so the type is irrelevant and the trick
# avoids pulling in ~40 system headers.  clang disagrees for the ~20 targets it
# knows as builtins (free, fmod, floorf, ilogb, fopen ...), where the implicit
# builtin declaration collides with the array one.  -fno-builtin removes those
# implicit declarations, which is the same flag libmc itself is built with and
# for the same reason.  Scoped to this ONE generated file so the hand-written
# glue TUs keep full warnings.
MC_FILL_CFLAGS=( "${GLUE_CFLAGS[@]}" -ffreestanding -fno-builtin -w )

for src in "${GLUE_TU[@]}"; do
    [ -f "$src" ] || { log_error "glue: missing source $src"; exit 1; }
    base=$(basename "$src"); base="${base%.*}"
    echo "  CC $(basename "$src")"
    case "$(basename "$src")" in
        mc_backend_fill.c) "$SHIM_CC" "${MC_FILL_CFLAGS[@]}" -c "$src" -o "$OBJ/$base.o" ;;
        *)                 "$SHIM_CC" "${GLUE_CFLAGS[@]}"    -c "$src" -o "$OBJ/$base.o" ;;
    esac
done

# ----------------------------------------------------------------------------
log_info "glue: 3/6 link $GLUE_SONAME"
# ----------------------------------------------------------------------------
# --no-undefined makes symbol closure a link-time proof rather than a device
# surprise (memory feedback_symbol_closure_before_deploy).
# NOT --gc-sections on the thunk section by accident: every thunk is a dynamic
# symbol, and dynamic symbols are GC roots for a shared library, so the section
# survives.  Gate 1 below verifies that claim on the actual artifact instead of
# trusting it.
"$SHIM_CC" "${SHIM_ARCHFLAGS[@]}" -shared -nostdlib \
    -Wl,-soname,"$GLUE_SONAME" \
    -Wl,--no-undefined -Wl,-z,defs \
    -Wl,--gc-sections -Wl,--hash-style=both \
    -Wl,--exclude-libs,ALL \
    "$SHIM_CRTBEGIN" \
    "$OBJ"/*.o \
    -L"$SHIM_OUT" -L"$SHIM_BIONIC_LIBS" -L"$AOSP_SPAWN_LIBS" \
    -loh_kit_surface -loh_kit_hilog -ldl_android \
    -lc -lm -ldl \
    "$SHIM_BUILTINS" \
    "$SHIM_CRTEND" \
    -o "$OUT_SO"
"$SHIM_STRIP" --strip-unneeded "$OUT_SO"
log_ok "glue: linked $OUT_SO ($(stat -c%s "$OUT_SO") bytes)"

# ----------------------------------------------------------------------------
log_info "glue: 4/6 link gpu_ns_probe (PT_INTERP=$PROBE_INTERP)"
# ----------------------------------------------------------------------------
# The probe links the SAME glue_init.o, so its bootstrap is bit-for-bit the one
# the driver runs -- a probe that set the island up its own way would be testing
# its own code rather than the product.  The thunk section is left out: the probe
# never dispatches, it only inspects.
PROBE_TU=(
    "$GLUE_SRC/glue_probe.c"
)
for src in "${PROBE_TU[@]}"; do
    base=$(basename "$src"); base="${base%.*}"
    echo "  CC $(basename "$src")"
    "$SHIM_CC" "${GLUE_CFLAGS[@]}" -c "$src" -o "$OBJ_PROBE/$base.o"
done

CRTBEGIN_DYN=$(ls "$SHIM_AOSP"/out/soong/.intermediates/bionic/libc/crtbegin_dynamic/android_arm64_armv8-a*/crtbegin_dynamic.o 2>/dev/null | head -1)
CRTEND_EXE=$(ls "$SHIM_AOSP"/out/soong/.intermediates/bionic/libc/crtend_android/android_arm64_armv8-a*/crtend_android.o 2>/dev/null | head -1)
[ -n "$CRTBEGIN_DYN" ] && [ -n "$CRTEND_EXE" ] || { log_error "glue: arm64 crtbegin_dynamic/crtend_android not found"; exit 1; }

"$SHIM_CC" "${SHIM_ARCHFLAGS[@]}" -nostdlib \
    -Wl,--dynamic-linker="$PROBE_INTERP" \
    -Wl,--no-undefined -Wl,-z,defs \
    -Wl,--hash-style=both \
    -Wl,--enable-new-dtags -Wl,-rpath,/system/android/lib64:/system/android/lib64/oh-kit \
    "$CRTBEGIN_DYN" \
    "$OBJ_PROBE"/*.o \
    "$OBJ/glue_init.o" "$OBJ/glue_names.o" "$OBJ/mc_backend_fill.o" \
    -L"$SHIM_OUT" -L"$SHIM_BIONIC_LIBS" -L"$AOSP_SPAWN_LIBS" \
    -loh_kit_surface -loh_kit_hilog -ldl_android \
    -lc -lm -ldl \
    "$SHIM_BUILTINS" \
    "$CRTEND_EXE" \
    -o "$OUT_BIN"
"$SHIM_STRIP" --strip-unneeded "$OUT_BIN"
log_ok "glue: linked $OUT_BIN ($(stat -c%s "$OUT_BIN") bytes) — NOT RUN (device step, design 10.3 gate 3)"

# ============================================================================
log_info "glue: 5/6 ship gates"
# ============================================================================
# NOTE ON `grep -c ... || true`: every count below is taken that way and never
# with `grep -q`.  Under `set -o pipefail`, grep -q closes the pipe on its first
# match, the upstream producer dies of SIGPIPE, and the pipeline reports 141 --
# turning a PERFECTLY GOOD artifact into a gate failure.  This project has been
# bitten by exactly that; do not "simplify" these back to grep -q.
GATE_FAIL=0

"$SHIM_READELF" --dyn-syms -W "$OUT_SO" > "$WORK/glue_dynsyms.txt"
"$SHIM_READELF" -d -W "$OUT_SO" > "$WORK/glue_dynamic.txt"
awk '$1 ~ /^[0-9]+:$/ && $7!="UND" && $8!=""{print $8}' "$WORK/glue_dynsyms.txt" | sed 's/@.*//' | sort -u > "$WORK/glue_exported.txt"
awk '$1 ~ /^[0-9]+:$/ && $7=="UND" && $8!=""{print $8}' "$WORK/glue_dynsyms.txt" | sed 's/@.*//' | sort -u > "$WORK/glue_undef.txt"

# ---- gate 1: the export face covers the blob's egl*/gl* set ----------------
grep -E '^(egl|gl)' "$DEF" | cut -f1 | sort -u > "$WORK/glue_want.txt"
comm -23 "$WORK/glue_want.txt" "$WORK/glue_exported.txt" > "$WORK/glue_gate1_missing.txt"
N_WANT=$(grep -c . "$WORK/glue_want.txt" || true)
N_MISS=$(grep -c . "$WORK/glue_gate1_missing.txt" || true)
if [ "$N_MISS" -eq 0 ]; then
    log_ok "gate 1 PASS: all $N_WANT blob egl*/gl* names are exported by the glue"
else
    log_error "gate 1 FAIL: $N_MISS of $N_WANT names are NOT exported:"
    head -20 "$WORK/glue_gate1_missing.txt" | sed 's/^/    /'
    GATE_FAIL=1
fi

# ---- gate 2: DT_NEEDED whitelist ------------------------------------------
# Any *.z.so here would mean the glue picked up an OH musl library into the
# Bionic world, which is the failure the whole namespace design exists to
# prevent.  liboh_kit_surface is expected and load-bearing (see preconditions).
N_BAD_NEEDED=0
while read -r n; do
    case "$n" in
        libc.so|libm.so|libdl.so|libc++.so) ;;
        liboh_kit_surface.so|liboh_kit_hilog.so|libdl_android.so) ;;
        *) log_error "gate 2: forbidden DT_NEEDED '$n'"; N_BAD_NEEDED=$((N_BAD_NEEDED+1)) ;;
    esac
done < <(awk '/NEEDED/{gsub(/[\[\]]/,"",$NF); print $NF}' "$WORK/glue_dynamic.txt")
if [ "$N_BAD_NEEDED" -eq 0 ]; then
    log_ok "gate 2 PASS: DT_NEEDED closure is Bionic + libdl_android + oh-kit surface/hilog only"
else
    GATE_FAIL=1
fi

# ---- gate 3: SONAME --------------------------------------------------------
SONAME=$(awk '/SONAME/{gsub(/[\[\]]/,"",$NF); print $NF}' "$WORK/glue_dynamic.txt")
if [ "$SONAME" = "$GLUE_SONAME" ]; then
    log_ok "gate 3 PASS: SONAME == $GLUE_SONAME"
else
    log_error "gate 3 FAIL: SONAME is '$SONAME', expected '$GLUE_SONAME'"
    GATE_FAIL=1
fi

# ---- gate 4: the hand-written and synthesised entries are really there ------
# The generator suppresses a thunk for every TYPED name on the promise that a C
# definition supplies it.  If that promise is broken the name simply vanishes
# from the driver face and the Loader silently gets a driver with a hole in it,
# so the promise is checked against the linked artifact.
GATE4_MISS=0
for sym in eglGetDisplay eglQueryString eglGetProcAddress eglCreateWindowSurface eglCreateImageKHR eglGetError \
           eglGetPlatformDisplay eglGetPlatformDisplayEXT \
           eglCreatePlatformWindowSurfaceEXT eglCreatePlatformPixmapSurfaceEXT; do
    if [ "$(grep -c "^$sym\$" "$WORK/glue_exported.txt" || true)" -eq 0 ]; then
        log_error "gate 4: hand-written/synthesised entry '$sym' is NOT exported"
        GATE4_MISS=$((GATE4_MISS+1))
    fi
done
if [ "$GATE4_MISS" -eq 0 ]; then
    log_ok "gate 4 PASS: 4 typed + 4 synthesised entries present"
else
    GATE_FAIL=1
fi

# ---- gate 5: generator and libmc agree on the table --------------------------
# mc_bind() rejects a table whose length differs from the one libmc was built
# against.  That check happens on the device, at bootstrap, right before a 40 MB
# blob gets loaded; catching it here instead costs one grep.
MC_COUNT_H=$(awk '/#define MC_SLOT_COUNT/{print $3}' "$MC_GEN/mc_slots.h")
MC_COUNT_FILL=$(grep -c '^    (void \*)' "$MC_GEN/mc_backend_fill.c" || true)
if [ "$MC_COUNT_H" = "$MC_COUNT_FILL" ]; then
    log_ok "gate 5 PASS: mc_bind table length agrees ($MC_COUNT_H entries)"
else
    log_error "gate 5 FAIL: mc_slots.h says $MC_COUNT_H, mc_backend_fill.c has $MC_COUNT_FILL"
    GATE_FAIL=1
fi

# ---- gate 6: the diagnostics really are in the artifact ----------------------
# D1-D6 are only worth anything if they survived the link.  A stripped-away
# logger or a census table that got garbage-collected would leave us with the
# silent-failure mode this whole exercise exists to eliminate.
GATE6_MISS=0
if [ "$(grep -c ' mc_glue_log$' "$WORK/glue_dynsyms.txt" || true)" -eq 0 ]; then
    log_error "gate 6: mc_glue_log (D3 logger for libmc) is not exported by the glue"
    GATE6_MISS=$((GATE6_MISS+1))
fi
for sym in glue_is_ready glue_mali_namespace glue_blob_handle glue_blob_base \
           glue_attribute_pc glue_dump_census glue_ensure_init; do
    if [ "$(grep -c "^$sym\$" "$WORK/glue_exported.txt" || true)" -eq 0 ]; then
        log_error "gate 6: diagnostic entry '$sym' is not exported"
        GATE6_MISS=$((GATE6_MISS+1))
    fi
done
MC_CENSUS_N=$("$SHIM_READELF" --syms -W "$ADAPTER_ROOT/out/gpu-shim/libmc.so" 2>/dev/null \
              | grep -c ' mc_dump_census$' || true)
if [ "$MC_CENSUS_N" -eq 0 ]; then
    # libmc is stripped, so look at the dynamic table instead.
    MC_CENSUS_N=$("$SHIM_READELF" --dyn-syms -W "$ADAPTER_ROOT/out/gpu-shim/libmc.so" \
                  | grep -c ' mc_dump_census$' || true)
fi
if [ "$MC_CENSUS_N" -eq 0 ]; then
    log_error "gate 6: libmc does not export mc_dump_census (D6) — rebuild libmc"
    GATE6_MISS=$((GATE6_MISS+1))
fi
if [ "$GATE6_MISS" -eq 0 ]; then
    log_ok "gate 6 PASS: D1-D6 diagnostic entry points present in the artifacts"
else
    GATE_FAIL=1
fi

# ---- gate 7: no AOSP logging transport crept in ------------------------------
# Hard rule from design 7.1: async_safe_* and __android_log_* have no working
# transport on this device -- a message sent down them is simply lost, which is
# how the "abort with no output at all" failure was born.  An UND reference to
# either means some diagnostic in here is writing into the void.
N_BADLOG=$(grep -cE '^(__android_log_|async_safe_)' "$WORK/glue_undef.txt" || true)
if [ "$N_BADLOG" -eq 0 ]; then
    log_ok "gate 7 PASS: no __android_log_* / async_safe_* dependency"
else
    log_error "gate 7 FAIL: $N_BADLOG references to a dead-on-OH logging transport:"
    grep -E '^(__android_log_|async_safe_)' "$WORK/glue_undef.txt" | sed 's/^/    /'
    GATE_FAIL=1
fi

# ---- gate 8: the HW_COMPOSER usage bit agrees across every copy -------------
# glue_window.c is C and OH declares BUFFER_USAGE_HW_COMPOSER only inside a C++
# enum in surface_type.h, so the bit number necessarily exists in more than one
# place.  Two adapter copies of this very constant HAVE already drifted apart
# once: one said (1<<12), which is OH's BUFFER_USAGE_CAMERA_READ, and the drift
# cost a device SIGABRT (OH HWC "Apply:250 gfx composition can not surpport the
# type 0", buffer released under the app).  So the agreement is proven here on
# every build instead of being left to review.
#
# Sources compared:
#   1. src/framework/gpu-mali/egl-glue/glue_window.c   GLUE_USAGE_HW_COMPOSER_BIT
#   2. src/framework/app-bridge/surface/jni/pixel_format_mapper.h  OH_USAGE_HW_COMPOSER
#      (the adapter's verified copy; its own comment records the 2026-05-02 fix)
#   3. OH's authoritative surface_type.h, when the OH out/ tree is present --
#      compared whenever it can be read, skipped only when it is absent.
PFM_H="$ADAPTER_ROOT/src/framework/app-bridge/surface/jni/pixel_format_mapper.h"
OH_SURF_TYPE="$OH_ROOT/out/$OH_PRODUCT_NAME/innerkits/ohos-arm64/graphic_surface/surface/include/surface_type.h"

# sed, not grep -q: see the note at the top of this gate block.  `|| true` on
# every pipeline for the same SIGPIPE reason.
GLUE_BIT=$(sed -n 's/^#define[[:space:]][[:space:]]*GLUE_USAGE_HW_COMPOSER_BIT[[:space:]][[:space:]]*\([0-9][0-9]*\).*/\1/p' "$GLUE_SRC/glue_window.c" | head -1 || true)
PFM_BIT=$(sed -n 's/.*OH_USAGE_HW_COMPOSER[[:space:]]*=[[:space:]]*(1ULL[[:space:]]*<<[[:space:]]*\([0-9][0-9]*\)).*/\1/p' "$PFM_H" | head -1 || true)
# Must actually be OR-ed into the usage mask, not merely defined.  The pattern
# ends in ')' so it cannot match the "..._BIT)" of the definition itself.
N_USE=$(grep -c 'GLUE_USAGE_HW_COMPOSER)' "$GLUE_SRC/glue_window.c" || true)

GATE8_FAIL=0
if [ -z "$GLUE_BIT" ]; then
    log_error "gate 8: GLUE_USAGE_HW_COMPOSER_BIT not found in glue_window.c (renamed or removed — the cross-check has no anchor left)"
    GATE8_FAIL=1
fi
if [ -z "$PFM_BIT" ]; then
    log_error "gate 8: OH_USAGE_HW_COMPOSER not found in $PFM_H (the adapter's verified copy is gone)"
    GATE8_FAIL=1
fi
if [ -n "$GLUE_BIT" ] && [ -n "$PFM_BIT" ] && [ "$GLUE_BIT" != "$PFM_BIT" ]; then
    log_error "gate 8 FAIL: HW_COMPOSER bit DRIFT — glue_window.c says $GLUE_BIT, pixel_format_mapper.h says $PFM_BIT"
    log_error "gate 8: this is the 2026-05-02 HW_COMPOSER-bit drift failure mode; do not 'fix' by changing whichever one is convenient — check OH surface_type.h"
    GATE8_FAIL=1
fi
if [ -f "$OH_SURF_TYPE" ]; then
    OH_BIT=$(sed -n 's/.*BUFFER_USAGE_HW_COMPOSER[[:space:]]*=[[:space:]]*(1ULL[[:space:]]*<<[[:space:]]*\([0-9][0-9]*\)).*/\1/p' "$OH_SURF_TYPE" | head -1 || true)
    if [ -z "$OH_BIT" ]; then
        log_error "gate 8: BUFFER_USAGE_HW_COMPOSER not found in $OH_SURF_TYPE (header shape changed — re-derive before trusting either copy)"
        GATE8_FAIL=1
    elif [ -n "$GLUE_BIT" ] && [ "$OH_BIT" != "$GLUE_BIT" ]; then
        log_error "gate 8 FAIL: glue says bit $GLUE_BIT but OH surface_type.h says $OH_BIT"
        GATE8_FAIL=1
    fi
else
    OH_BIT="(absent)"
    log_warn "gate 8: $OH_SURF_TYPE not present — compared glue against pixel_format_mapper.h only"
fi
if [ "$N_USE" -eq 0 ]; then
    log_error "gate 8 FAIL: GLUE_USAGE_HW_COMPOSER is defined but never OR-ed into GLUE_GPU_USAGE — the bit would not reach SET_USAGE"
    GATE8_FAIL=1
fi
if [ "$GATE8_FAIL" -eq 0 ]; then
    log_ok "gate 8 PASS: HW_COMPOSER bit = $GLUE_BIT (glue) == $PFM_BIT (pixel_format_mapper.h) == $OH_BIT (OH surface_type.h), and it is OR-ed into GLUE_GPU_USAGE"
else
    GATE_FAIL=1
fi

# ----------------------------------------------------------------------------
log_info "glue: 6/6 summary"
# ----------------------------------------------------------------------------
N_EXP=$(grep -c . "$WORK/glue_exported.txt" || true)
N_UND=$(grep -c . "$WORK/glue_undef.txt" || true)
log_info "glue: $N_EXP exported, $N_UND undefined, soname=$SONAME"
log_info "glue: DT_NEEDED: $(awk '/NEEDED/{gsub(/[\[\]]/,"",$NF); printf "%s ", $NF}' "$WORK/glue_dynamic.txt")"

if [ "$GATE_FAIL" -ne 0 ]; then
    log_error "glue: one or more ship gates FAILED"
    exit 1
fi
log_ok "glue: all 8 ship gates PASS -> $OUT_SO + $OUT_BIN"
