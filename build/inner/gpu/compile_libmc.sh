#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_gpu_shim.sh (or restore_after_sync.sh)" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# ============================================================================
# compile_libmc.sh -- build libmc.so, the musl-ABI-on-Bionic forwarding layer.
# Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch8 (DAYU600, arm64)
#
# libmc is the library that gets loaded under the name "libc.so" inside the
# Mali linker namespace.  The Mali blob and OH libc++ were compiled against OH
# musl and import musl's ABI; libmc presents that ABI and reaches the real
# Bionic through a table of function pointers that the EGL glue fills at run
# time (mc_bind / mc_backend_fill).
#
# The one rule that shapes this whole script: libmc must carry ZERO DT_NEEDED.
# Inside the Mali namespace it IS libc.so, so a dependency on the real Bionic
# libc.so would be a self-reference.  That is why the link is -nostdlib with no
# -lc/-lm/-ldl, why the only archive on the command line is compiler-rt
# builtins, and why gate 2 below is not negotiable.
#
# Sources (all under src/framework/gpu-mali/libmc/):
#   generated : mc_slots.h, mc_forward.S           <- gen_libmc.sh, from the TSV
#   generated : mc_backend_fill.c                  <- for the GLUE, not built here
#   hand      : mc_bind.c mc_data.c mc_signal.c mc_stat.c mc_misc.c mc_pthread.c
#               (mc_time64.c retired: arm64 has no *_time64 aliases)
#
# Usage: bash build/inner/gpu/compile_libmc.sh
# ============================================================================
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/config.sh"

LIBMC_SRC="$ADAPTER_ROOT/src/framework/gpu-mali/libmc"
LIBMC_DATA="$ADAPTER_ROOT/src/framework/gpu-mali/data"
TSV="$LIBMC_DATA/libmc_symbols.tsv"
REQUIRED="$LIBMC_DATA/libmc_required.txt"

WORK="$ADAPTER_ROOT/out/gpu-mali"
GEN="$WORK/gen"
OBJ="$WORK/obj"
OUT_SO="$ADAPTER_ROOT/out/gpu-shim/libmc.so"

MC_SONAME="libc.so"

# ----------------------------------------------------------------------------
# Toolchain.  Same discovery rules as build/inner/oh-kit/shim_env.sh (AOSP
# prebuilt clang + an assembled Bionic sysroot), but shim_env.sh is not sourced:
# it force-includes the oh-kit compat header, requires the deployed Bionic .so
# set to be present, and links -lc -lm -ldl -lc++.  Every one of those is wrong
# for libmc, which links nothing at all.  Bionic HEADERS are still used -- a
# declaration emits no relocation, and they are what makes the _Static_assert
# ABI proofs in mc_musl_abi.h real.
# ----------------------------------------------------------------------------
MC_AOSP="${AOSP_ROOT:-$HOME/aosp}"

# clang: the exact version Soong used for this product (release flag
# RELEASE_BUILD_CLANG_VERSION), the same rule as shim_env.sh, so libmc comes
# from the same compiler as the Bionic headers / builtins it is built against.
# No "newest directory" fallback: several clang-r* trees coexist under
# prebuilts/clang (2026-11-09: picking the last one gave r596125 while every
# other AOSP-side artifact is r584948b); a missing flag is a hard error.
MC_SOONG_VARS="$MC_AOSP/out/soong/soong.oh_adapter.variables"
[ -f "$MC_SOONG_VARS" ] || { log_error "libmc: $MC_SOONG_VARS missing (run build_aosp_lib.sh --group=bionic first)"; exit 1; }
MC_CLANG_VER=$(sed -n 's/.*"RELEASE_BUILD_CLANG_VERSION": *"\(clang-[^"]*\)".*/\1/p' "$MC_SOONG_VARS" | head -1)
[ -n "$MC_CLANG_VER" ] || { log_error "libmc: RELEASE_BUILD_CLANG_VERSION not found in $MC_SOONG_VARS"; exit 1; }
MC_CLANGBIN="$MC_AOSP/prebuilts/clang/host/linux-x86/$MC_CLANG_VER/bin"
[ -x "$MC_CLANGBIN/clang" ] || { log_error "libmc: $MC_CLANGBIN/clang is not executable"; exit 1; }
log_info "libmc: clang $MC_CLANG_VER (Soong release flag)"

MC_CC="$MC_CLANGBIN/clang"
MC_READELF="$MC_CLANGBIN/llvm-readelf"
MC_STRIP="$MC_CLANGBIN/llvm-strip"

MC_BUILTINS=$(find "$(dirname "$MC_CLANGBIN")/lib" -name 'libclang_rt.builtins-aarch64-android.a' 2>/dev/null | head -1)
[ -n "$MC_BUILTINS" ] || { log_error "libmc: libclang_rt.builtins-aarch64-android.a not found"; exit 1; }

# DAYU600 runs a 64-bit-only Bionic world (core_64_bit_only), and the island
# libraries libmc serves are aarch64 musl builds.
MC_TRIPLE="aarch64-linux-android34"
MC_ARCH=(--target="$MC_TRIPLE")

MC_SYSINC=(
    -isystem "$MC_AOSP/bionic/libc/include"
    -isystem "$MC_AOSP/bionic/libc/kernel/uapi"
    -isystem "$MC_AOSP/bionic/libc/kernel/uapi/asm-arm64"
    -isystem "$MC_AOSP/bionic/libc/kernel/android/uapi"
)

# -ffreestanding + -fno-builtin: stop clang synthesising calls to libc helpers
#   we did not write.  (Even if one slipped through it would bind to libmc's own
#   memcpy/memset thunk rather than to an external libc, but relying on that is
#   not a design.)
# -fno-stack-protector: libmc DEFINES __stack_chk_guard for its callers; it must
#   not itself depend on a canary that is only valid after mc_bind().
# -fvisibility=hidden: exports are opt-in, one __attribute__ at a time, so the
#   dynsym holds exactly the musl ABI and nothing else.
# -mno-outline-atomics: on aarch64 clang may lower atomics to calls into the
#   compiler-rt __aarch64_* helpers, whose LSE detection constructor reads
#   getauxval -- an external libc symbol libmc must not have.  Inline atomics
#   keep gate 3 (no undefined symbols) true.
MC_CFLAGS=(
    "${MC_ARCH[@]}"
    -std=c11
    -fPIC -Os -ffunction-sections -fdata-sections
    -ffreestanding -fno-builtin -fno-stack-protector
    -mno-outline-atomics
    -fvisibility=hidden
    -w
    -nostdlibinc
    "${MC_SYSINC[@]}"
    -I"$LIBMC_SRC" -I"$GEN"
)

# ----------------------------------------------------------------------------
log_info "libmc: 1/4 generate from $(basename "$TSV")"
# ----------------------------------------------------------------------------
rm -rf "$GEN" "$OBJ"
mkdir -p "$GEN" "$OBJ" "$(dirname "$OUT_SO")"
bash "$LIBMC_SRC/gen_libmc.sh" "$TSV" "$GEN"

# ----------------------------------------------------------------------------
log_info "libmc: 2/4 compile"
# ----------------------------------------------------------------------------
MC_TU=(
    "$LIBMC_SRC/mc_bind.c"
    "$LIBMC_SRC/mc_data.c"
    "$LIBMC_SRC/mc_signal.c"
    "$LIBMC_SRC/mc_stat.c"
    "$LIBMC_SRC/mc_misc.c"
    "$LIBMC_SRC/mc_pthread.c"
    "$GEN/mc_forward.S"
    # Diagnostics D6: one counting trampoline per slot plus the table mc_bind
    # installs them from.  Dead weight when the census is off (mc_bind simply
    # never points a slot at them), so it costs image size and nothing else.
    "$GEN/mc_census.S"
    # Diagnostics D6: backend names, so the census report is readable without a
    # symbol map on the device.
    "$GEN/mc_names.c"
)
for src in "${MC_TU[@]}"; do
    [ -f "$src" ] || { log_error "libmc: missing source $src"; exit 1; }
    base=$(basename "$src"); base="${base%.*}"
    echo "  CC $(basename "$src")"
    "$MC_CC" "${MC_CFLAGS[@]}" -c "$src" -o "$OBJ/$base.o"
done

# mc_backend_fill.c is generated for the EGL glue and is deliberately NOT
# compiled here: it is the one file that must see the real Bionic.
log_info "libmc: glue-side input ready at $GEN/mc_backend_fill.c"

# ----------------------------------------------------------------------------
log_info "libmc: 3/4 link (soname=$MC_SONAME, no libraries at all)"
# ----------------------------------------------------------------------------
# No crtbegin_so.o/crtend_so.o on purpose: Bionic's crtbegin_so.o carries
# __on_dlclose, which references __cxa_finalize.  libmc has no static
# constructors or destructors of its own, so the CRT buys nothing and would
# only add an undefined symbol for gate 3 to trip over.
# --no-undefined turns "libmc calls nothing external" into a link-time proof
# rather than a post-hoc inspection.
"$MC_CC" "${MC_ARCH[@]}" -shared -nostdlib -nodefaultlibs \
    -Wl,-soname,"$MC_SONAME" \
    -Wl,--no-undefined -Wl,-z,defs \
    -Wl,--gc-sections -Wl,--hash-style=both \
    -Wl,--exclude-libs,ALL \
    "$OBJ"/*.o \
    "$MC_BUILTINS" \
    -o "$OUT_SO"

"$MC_STRIP" --strip-unneeded "$OUT_SO"
log_ok "libmc: linked $OUT_SO ($(stat -c%s "$OUT_SO") bytes)"

# ============================================================================
log_info "libmc: 4/4 ship gates"
# ============================================================================
# NOTE ON `grep -c ... || true`: every count below is taken that way and never
# with `grep -q`.  Under `set -o pipefail`, grep -q closes the pipe on its first
# match, the upstream producer dies of SIGPIPE, and the pipeline reports 141 --
# turning a PERFECTLY GOOD artifact into a gate failure.  This project has been
# bitten by exactly that; do not "simplify" these back to grep -q.
GATE_FAIL=0

"$MC_READELF" --dyn-syms -W "$OUT_SO" > "$WORK/dynsyms.txt"
"$MC_READELF" -d -W "$OUT_SO" > "$WORK/dynamic.txt"

# `$1 ~ /^[0-9]+:$/` keeps llvm-readelf's own column header out of the symbol
# lists -- without it the literal word "Name" is counted as an exported symbol.
awk '$1 ~ /^[0-9]+:$/ && $7!="UND" && $8!=""{print $8}' "$WORK/dynsyms.txt" | sed 's/@.*//' | sort -u > "$WORK/exported.txt"
awk '$1 ~ /^[0-9]+:$/ && $7=="UND" && $8!=""{print $8}' "$WORK/dynsyms.txt" | sed 's/@.*//' | sort -u > "$WORK/undef.txt"

# ---- gate 1: exports cover the required set minus the SKIP rows -------------
awk -F'\t' '!/^#/ && $2=="SKIP" {print $1}' "$TSV" | sort -u > "$WORK/skipped.txt"
sort -u "$REQUIRED" | grep -v '^$' > "$WORK/required.txt"
comm -23 "$WORK/required.txt" "$WORK/exported.txt" | comm -23 - "$WORK/skipped.txt" > "$WORK/gate1_missing.txt"

N_REQ=$(wc -l < "$WORK/required.txt")
N_SKIP=$(wc -l < "$WORK/skipped.txt")
N_MISS=$(grep -c . "$WORK/gate1_missing.txt" || true)
if [ "$N_MISS" -eq 0 ]; then
    log_ok "gate 1 PASS: all $N_REQ required symbols exported (minus $N_SKIP deliberate SKIP)"
else
    log_error "gate 1 FAIL: $N_MISS required symbols not exported:"
    sed 's/^/    /' "$WORK/gate1_missing.txt"
    GATE_FAIL=1
fi

# Report the SKIP rows every run: a deliberate omission must stay visible, not
# quietly become invisible because the gate subtracts it.
while read -r s; do log_warn "gate 1: '$s' deliberately NOT provided (see TSV note)"; done < "$WORK/skipped.txt"

# ---- gate 2: DT_NEEDED must be empty ---------------------------------------
N_NEEDED=$(grep -c 'NEEDED' "$WORK/dynamic.txt" || true)
if [ "$N_NEEDED" -eq 0 ]; then
    log_ok "gate 2 PASS: DT_NEEDED is empty (libmc depends on nothing)"
else
    log_error "gate 2 FAIL: libmc has $N_NEEDED DT_NEEDED entries -- it must depend on nothing:"
    grep 'NEEDED' "$WORK/dynamic.txt" | sed 's/^/    /' || true
    GATE_FAIL=1
fi

# ---- gate 3: no undefined symbols ------------------------------------------
# --no-undefined already refuses to link an unresolved reference, so this reads
# back what actually landed in the dynsym.  Anything here is a symbol the blob
# would have to satisfy from outside the namespace -- i.e. a silent DT_NEEDED.
N_UND=$(grep -c . "$WORK/undef.txt" || true)
if [ "$N_UND" -eq 0 ]; then
    log_ok "gate 3 PASS: no undefined symbols"
else
    log_error "gate 3 FAIL: $N_UND undefined symbols remain:"
    sed 's/^/    /' "$WORK/undef.txt"
    GATE_FAIL=1
fi

# ---- gate 4: SONAME ---------------------------------------------------------
SONAME=$(awk '/SONAME/{gsub(/[\[\]]/,"",$NF); print $NF}' "$WORK/dynamic.txt")
if [ "$SONAME" = "$MC_SONAME" ]; then
    log_ok "gate 4 PASS: SONAME == $MC_SONAME"
else
    log_error "gate 4 FAIL: SONAME is '$SONAME', expected '$MC_SONAME'"
    GATE_FAIL=1
fi

# ---- summary ---------------------------------------------------------------
N_EXP=$(grep -c . "$WORK/exported.txt" || true)
log_info "libmc: $N_EXP exported symbols, $N_UND undefined, $N_NEEDED DT_NEEDED, soname=$SONAME"

if [ "$GATE_FAIL" -ne 0 ]; then
    log_error "libmc: one or more ship gates FAILED"
    exit 1
fi
log_ok "libmc: all 4 ship gates PASS -> $OUT_SO"
