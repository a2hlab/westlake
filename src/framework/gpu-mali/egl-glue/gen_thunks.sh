#!/bin/bash
# ============================================================================
# gen_thunks.sh -- code generator for the Mali EGL glue (libGLES_mali.so).
# Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch10 (DAYU600,
#         arm64; architecture inherited from design v2 chapter 7).
#
# Input : src/framework/gpu-mali/data/mali_dynsym_def.txt   (M1 data floor: the
#         driver's 1514 exports, one "name<TAB>type<TAB>binding" row each;
#         748 of them are egl*/gl*)
# Output: (into the directory given as $2)
#   glue_slots.h    GLUE_SLOT_COUNT + one GLUE_SLOT_<name> index per egl*/gl*
#                   export + extern decls of the slot / name arrays
#   glue_names.c    const char *const g_mali_names[] -- the dlsym shopping list
#                   glue_init.c walks at bootstrap
#   glue_thunks.S   one signature-agnostic AArch64 tail-jump thunk per exported
#                   name that is NOT hand-written (see TYPED below)
#
# Why thunks and not C wrappers: a tail jump touches only x16 (IP0, the AAPCS64
# intra-procedure-call scratch register) and leaves x0-x8 / v0-v7 / the stack /
# x30 exactly as the caller set them, so it forwards ANY signature -- including
# varargs and floating-point arguments -- without the generator ever knowing
# the prototype.  Hand-transcribing ~745 GLES
# prototypes would be both enormous and a fresh source of silent ABI bugs (the
# lesson recorded in oh_interface_bionic_impl_design_v3).  This is the same
# technique libmc uses in mc_forward.S; the two generators are deliberately
# shaped alike.
#
# EVERY exported name gets a slot, including the hand-written ones: the C code
# in glue_display.c / glue_window.c reaches the blob's real implementation
# through g_mali_slots[GLUE_SLOT_<name>].  Only the THUNK is suppressed for
# those names, because the C definition provides the exported symbol instead.
#
# Usage: bash gen_thunks.sh <mali_dynsym_def.txt> <outdir>
# ============================================================================
set -euo pipefail

DEF="${1:?usage: gen_thunks.sh <mali_dynsym_def.txt> <outdir>}"
OUT="${2:?usage: gen_thunks.sh <mali_dynsym_def.txt> <outdir>}"
mkdir -p "$OUT"

# ----------------------------------------------------------------------------
# Hand-written ("typed") entries: these names are DEFINED in C, so no thunk is
# emitted for them.  Keep this list in sync with the __attribute__((visibility
# ("default"))) definitions in glue_display.c / glue_window.c -- gate 4 of
# build/inner/gpu/compile_egl_glue.sh cross-checks it against the linked .so,
# so a name added here without a C definition fails the build rather than
# silently disappearing from the driver's symbol face.
#
#   eglGetDisplay          design 7.4: the ONLY display path the blob has
#   eglQueryString         design 7.4: client-extension string policy
#   eglGetProcAddress      design 7.4: must hand out the synthesised entries,
#                          which the blob cannot know about
#   eglCreateWindowSurface design 7.5: ANativeWindow* -> OHNativeWindow*
#                          translation + window property completion
#   eglGetError            T37: reports the glue's own refusals (glue_window.c),
#                          else the blob's error
# ----------------------------------------------------------------------------
TYPED="eglGetDisplay eglQueryString eglGetProcAddress eglChooseConfig eglGetConfigs eglCreateContext eglDestroyContext eglQueryContext eglCreateWindowSurface eglCreatePbufferSurface eglQuerySurface eglDestroySurface eglCreateImageKHR eglGetError"

# ---- the exported face: every egl* and gl* symbol the blob defines ----------
# Restricted to FUNC on purpose.  A tail-jump thunk is meaningless for a data
# object, so an OBJECT export in this range must be handled by hand instead of
# being quietly turned into a broken function.  G0 measurement (DAYU600): all
# 748 egl*/gl* exports are FUNC/GLOBAL, so this filter currently removes nothing -- it
# exists to make a future blob revision fail loudly here.
awk -F'\t' '!/^#/ && $1 ~ /^(egl|gl)/ && $2=="FUNC" {print $1}' "$DEF" | sort -u > "$OUT/.glue_names"
awk -F'\t' '!/^#/ && $1 ~ /^(egl|gl)/ && $2!="FUNC" {print $1}' "$DEF" | sort -u > "$OUT/.glue_nonfunc"
if [ -s "$OUT/.glue_nonfunc" ]; then
    echo "gen_thunks: FATAL: non-FUNC egl*/gl* exports cannot be thunked:" >&2
    sed 's/^/    /' "$OUT/.glue_nonfunc" >&2
    exit 1
fi
rm -f "$OUT/.glue_nonfunc"

NSLOT=$(wc -l < "$OUT/.glue_names")
[ "$NSLOT" -gt 0 ] || { echo "gen_thunks: FATAL: no egl*/gl* exports found in $DEF" >&2; exit 1; }

# Every TYPED name must actually be an export of the blob: a typo here would
# silently produce a C function that forwards through an unfilled slot.
for t in $TYPED; do
    if [ "$(grep -c "^$t\$" "$OUT/.glue_names" || true)" -eq 0 ]; then
        echo "gen_thunks: FATAL: TYPED entry '$t' is not an export of the blob" >&2
        exit 1
    fi
done
printf '%s\n' $TYPED | sort -u > "$OUT/.glue_typed"

# ---- glue_slots.h ----------------------------------------------------------
{
  echo "// GENERATED by gen_thunks.sh -- do not edit."
  echo "#ifndef GLUE_SLOTS_H"
  echo "#define GLUE_SLOTS_H"
  echo "#define GLUE_SLOT_COUNT $NSLOT"
  echo "#ifndef __ASSEMBLER__"
  echo "#ifdef __cplusplus"
  echo 'extern "C" {'
  echo "#endif"
  echo "// Hidden: resolved PC-relative inside this DSO, so the generated thunks"
  echo "// need no GOT entry and no dynamic relocation, and nothing outside the"
  echo "// glue can reach into the dispatch table."
  echo '__attribute__((visibility("hidden"))) extern void *g_mali_slots[GLUE_SLOT_COUNT];'
  echo '__attribute__((visibility("hidden"))) extern const char *const g_mali_names[GLUE_SLOT_COUNT];'
  echo "#ifdef __cplusplus"
  echo "}"
  echo "#endif"
  echo "#endif // __ASSEMBLER__"
  i=0
  while read -r n; do
    echo "#define GLUE_SLOT_$n $i"
    i=$((i+1))
  done < "$OUT/.glue_names"
  echo "#endif // GLUE_SLOTS_H"
} > "$OUT/glue_slots.h"

# ---- glue_names.c ----------------------------------------------------------
# The bootstrap in glue_init.c walks this table once and dlsym's every entry
# out of the blob handle.  Order is identical to the GLUE_SLOT_* indices above
# because both come from the same sorted list.
{
  echo "// GENERATED by gen_thunks.sh -- do not edit."
  echo '#include "glue_slots.h"'
  echo ""
  echo '__attribute__((visibility("hidden")))'
  echo "const char *const g_mali_names[GLUE_SLOT_COUNT] = {"
  while read -r n; do
    echo "    \"$n\","
  done < "$OUT/.glue_names"
  echo "};"
} > "$OUT/glue_names.c"

# ---- glue_thunks.S ---------------------------------------------------------
# AArch64: adrp/ldr reach the hidden g_mali_slots PC-relative (resolved at
# link time against a local symbol: no GOT, no dynamic relocation).  Slots are
# 8 bytes, so idx*8 keeps the :lo12: offset 8-byte aligned for the 64-bit LDR.
{
  echo "// GENERATED by gen_thunks.sh -- do not edit."
  echo "        .section .text.glue_thunks,\"ax\",%progbits"
  echo ""
  echo "        .macro GLTHUNK name, idx"
  echo "        .globl \\name"
  echo "        .type  \\name, %function"
  echo "        .p2align 2"
  echo "\\name:"
  echo "        adrp    x16, g_mali_slots + (\\idx * 8)"
  echo "        ldr     x16, [x16, #:lo12:g_mali_slots + (\\idx * 8)]   // x16 = g_mali_slots[idx]"
  echo "        br      x16                 // tail jump: x0-x8/v0-v7/sp/x30 untouched"
  echo "        .size   \\name, .-\\name"
  echo "        .endm"
  echo ""
  # Single awk pass over both lists: index the sorted name list, then emit one
  # GLTHUNK per non-typed row.  (Deliberately not a shell loop calling grep per
  # symbol -- that is 748 process spawns.)
  awk '
    FILENAME == ARGV[1] { typed[$0] = 1; next }
    { if (!($0 in typed)) printf "        GLTHUNK %s, %d\n", $0, FNR - 1 }
  ' "$OUT/.glue_typed" "$OUT/.glue_names"
} > "$OUT/glue_thunks.S"

NTHUNK=$(grep -c '        GLTHUNK' "$OUT/glue_thunks.S" || true)
NTYPED=$(grep -c . "$OUT/.glue_typed" || true)
rm -f "$OUT/.glue_names" "$OUT/.glue_typed"

echo "gen_thunks: slots=$NSLOT thunks=$NTHUNK typed=$NTYPED"
