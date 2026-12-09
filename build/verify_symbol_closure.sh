#!/bin/bash
# ============================================================================
# verify_symbol_closure.sh — symbol-closure acceptance gate (direction 2)
# ============================================================================
#
# Verifies that the Bionic-world deployment set is loadable BEFORE anything is
# pushed to the device (memory: feedback_symbol_closure_before_deploy).  Two
# levels:
#
#   Level 1 (DT_NEEDED file closure): every DT_NEEDED of every root and every
#           collected .so must resolve to a file inside the deployed set or a
#           linker-provided soname.  The set mirrors what the device's default
#           (Bionic-world) linker namespace can reach:
#             out/aosp_lib/<group>/*.so  -> /system/android/lib64
#             out/oh-kit/liboh_kit_*.so  -> /system/android/lib64/oh-kit
#             out/app-bridge/liboh_adapter_bridge.so -> /system/android/lib64/oh-kit
#           i.e. exactly the files deploy_update.sh pushes there.  Not in the
#           set: out/app-bridge/libapk_installer.so -- an OH-world (musl)
#           library built by OH BUILD.gn and loaded by OH services.
#           plus the roots.  The mali namespace (libmc + the OH/vendor island,
#           design aosp_egl_compat_oh_gpu_design_v3 ch9) is deliberately NOT in
#           the set: libmc exports musl-ABI names (sigaction, ...) that would
#           mask genuine Bionic-side gaps.
#   Level 0 (ELF class): every file in the set must be ELF64 -- the device is
#           arm64-only, and a stale 32-bit artifact (the 2026-11-05 zygote case)
#           otherwise shows up only as confusing symbol gaps.
#   Level 2 (dynamic symbol closure): every non-weak undefined dynamic symbol
#           of every file must be exported by some file in the set (the linker
#           binary contributes its __loader_* exports).
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (needs binutils readelf and the collected out/ tree).
# Exit 0 = closure PASS; exit 1 = gaps found (each printed with its consumer).
#
# Usage:
#   bash verify_symbol_closure.sh                 # roots = zygote + GPU glue + gpu_ns_probe
#   bash verify_symbol_closure.sh --roots="<f1> <f2>"
#
# NOTE liblog.so: since 2026-08-05 out/aosp_lib/core/liblog.so IS the deployed
# impersonating hilog-backed liblog, so it participates normally — no special
# case.  ld-android.so is the linker's own soname (never a file on device).
# ============================================================================

set -e
# Default = this checkout's out/ (T177): the old default, $HOME/adapter/out, only matched a checkout at ~/adapter;
# anywhere else the gate failed with "root not found" before checking anything (T46 clean room).
OUT="${OUT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/out}"
# Default roots: the zygote and the two Bionic-world GPU artifacts (the EGL
# glue is dlopen'ed by the EGL Loader, the probe is an executable) -- neither is
# a DT_NEEDED of anything, so they must be roots to be checked at all.
ROOTS="$OUT/zygote-x/zygote $OUT/gpu-shim/libGLES_mali.so $OUT/gpu-shim/gpu_ns_probe"

for arg in "$@"; do
    case "$arg" in
        --roots=*) ROOTS="${arg#*=}" ;;
        -h|--help) grep '^#' "$0" | head -30; exit 0 ;;
        *) echo "[closure] unknown arg: $arg" >&2; exit 1 ;;
    esac
done

command -v readelf >/dev/null 2>&1 || { echo "[closure] FATAL: readelf not found" >&2; exit 1; }

WORK=$(mktemp -d "${TMPDIR:-/tmp}/closure_verify.XXXXXX")   # not $HOME/.cache: a fresh HOME has none (T177)
trap 'rm -rf "$WORK"' EXIT
RS_INPUT="$OUT/aosp_lib/rs"
RS_CANONICAL=$(realpath -m -- "$RS_INPUT")
RS_LEXICAL=$(realpath -ms -- "$RS_INPUT")
RS_SNAPSHOT=
ORDINARY_ROOT=
ROOT_PATHS=()
for r in $ROOTS; do
    resolved=$(realpath -m -- "$r")
    lexical=$(realpath -ms -- "$r")
    if [[ "$lexical" = "$RS_LEXICAL/"* || "$resolved" = "$RS_CANONICAL/"* ]]; then
        member=$resolved
        if [[ "$lexical" = "$RS_LEXICAL/"* ]]; then member="$RS_CANONICAL/${lexical#"$RS_LEXICAL/"}"; fi
        if [[ "$member" != "$RS_CANONICAL/${member##*/}" ]] || [ ! -f "$r" ]; then
            echo "[closure] FATAL: invalid RS root: $r" >&2
            exit 1
        fi
        RS_SNAPSHOT="$WORK/rs"
        r="$RS_SNAPSHOT/${member##*/}"
    else
        ORDINARY_ROOT=1
    fi
    ROOT_PATHS+=("$r")
done
if [ -n "$RS_SNAPSHOT" ]; then
    mkdir "$RS_SNAPSHOT"
    python3 -I "$(dirname "${BASH_SOURCE[0]}")/../deploy/verify_rs_bundle.py" \
        --artifact-dir "$RS_INPUT" --snapshot "$RS_SNAPSHOT"
fi

# ---- assemble the set -------------------------------------------------------
SET_FILES=()
for f in "$OUT"/aosp_lib/*/*.so "$OUT"/oh-kit/liboh_kit_*.so "$OUT"/app-bridge/liboh_adapter_bridge.so; do
    [[ "$f" != "$RS_INPUT/"* ]] || continue
    [ -f "$f" ] && SET_FILES+=("$f")
done
if [ -n "$RS_SNAPSHOT" ]; then
    SET_FILES+=("$RS_SNAPSHOT"/*.so)
fi
for r in "${ROOT_PATHS[@]}"; do
    [ -f "$r" ] || { echo "[closure] FATAL: root not found: $r" >&2; exit 1; }
    SET_FILES+=("$r")
done
# arm64: the linker is linker64.  A missing linker used to be skipped silently,
# which dropped its __loader_* exports from Level 2 -- now it is fatal.
LINKER="$OUT/aosp_lib/bionic/linker64"
[ -f "$LINKER" ] || { echo "[closure] FATAL: linker not found: $LINKER" >&2; exit 1; }

echo "[closure] set: ${#SET_FILES[@]} files (roots: $ROOTS)"

# ---- Level 0: ELF class ----------------------------------------------------
L0_FAIL=0
for f in "${SET_FILES[@]}" "$LINKER"; do
    cls=$(readelf -h "$f" 2>/dev/null | awk '/Class:/{print $2}')
    if [ "$cls" != "ELF64" ]; then
        echo "[closure] L0 NOT ELF64: $(basename "$f") (class=${cls:-unreadable}) $f"
        L0_FAIL=1
    fi
done
if [ "$L0_FAIL" = "0" ]; then
    echo "[closure] Level 0 PASS: every file is ELF64"
fi

# provided sonames = basenames of the set + the linker's own soname
: > "$WORK/provided_names"
for f in "${SET_FILES[@]}"; do
    basename "$f" >> "$WORK/provided_names"
done
# An oh-kit library whose DT_SONAME differs from its file name is reachable
# under that soname too: the deploy scripts (P10) place a same-named link in
# /system/android/lib64/oh-kit (2026-11-10: libipc_single.z.so ->
# liboh_kit_ipc.so, the Mali verneed).  Keep this in step with those links.
for f in "$OUT"/oh-kit/liboh_kit_*.so; do
    [ -f "$f" ] || continue
    _so=$(readelf -d "$f" 2>/dev/null | awk '/SONAME/{gsub(/[\[\]]/,"",$NF); print $NF}')
    [ -n "$_so" ] && [ "$_so" != "$(basename "$f")" ] && echo "$_so" >> "$WORK/provided_names"
done
echo "ld-android.so" >> "$WORK/provided_names"
sort -u "$WORK/provided_names" -o "$WORK/provided_names"

# ---- Level 1: DT_NEEDED closure --------------------------------------------
L1_FAIL=0
for f in "${SET_FILES[@]}"; do
    bn=$(basename "$f")
    while read -r need; do
        [ -z "$need" ] && continue
        if ! grep -qxF "$need" "$WORK/provided_names"; then
            echo "[closure] L1 MISSING: $need  (DT_NEEDED of $bn)"
            L1_FAIL=1
        fi
    done < <(readelf -d "$f" 2>/dev/null | grep NEEDED | sed 's/.*\[\(.*\)\]/\1/')
done
if [ "$L1_FAIL" = "0" ]; then
    echo "[closure] Level 1 PASS: every DT_NEEDED resolves inside the set"
fi

# ---- Level 2: dynamic symbol closure ---------------------------------------
# exports = defined, non-local dynamic symbols of the whole set + the linker
# (which injects __loader_* into every process).
# NOTE field positions: binutils readelf renders IFUNC symbols as
# "<OS specific>: 10" — THREE tokens in the Type column — so fixed column
# numbers misparse exactly the libc string/memory IFUNCs (memcpy, strlen, …;
# 599 false unresolved on 2026-08-05).  Anchor on the tail instead: the last
# field is the name, the one before it is Ndx.  Header/blank lines leak a few
# junk tokens ("entries:", "Name") into the exports set — harmless, nothing
# imports those names.
{
    for f in "${SET_FILES[@]}" "$LINKER"; do
        [ -f "$f" ] || continue
        readelf -W --dyn-syms "$f" 2>/dev/null \
            | awk 'NF >= 8 && $(NF-1) != "UND" && $NF != "" {print $NF}'
    done
} | sed 's/@.*//' | sort -u > "$WORK/exports"

L2_FAIL=0
for f in "${SET_FILES[@]}"; do
    bn=$(basename "$f")
    readelf -W --dyn-syms "$f" 2>/dev/null \
        | awk '$7 == "UND" && $5 == "GLOBAL" && $8 != "" {print $8}' \
        | sed 's/@.*//' | sort -u > "$WORK/und"
    MISS=$(comm -23 "$WORK/und" "$WORK/exports")
    if [ -n "$MISS" ]; then
        while read -r sym; do
            [ -z "$sym" ] && continue
            echo "[closure] L2 UNRESOLVED: $sym  (imported by $bn)"
            L2_FAIL=1
        done <<< "$MISS"
    fi
done

# Add the stricter check for sealed RS without dropping any ordinary consumers
# from the original closure check above.
if [ -n "$RS_SNAPSHOT" ] && ! python3 -I "$(dirname "${BASH_SOURCE[0]}")/verify_rs_needed_closure.py" \
    "$LINKER" "$RS_SNAPSHOT" "${SET_FILES[@]}"; then
    L2_FAIL=1
fi

if [ "$L2_FAIL" = "0" ]; then
    if [ -n "$ORDINARY_ROOT" ] || [ -z "$RS_SNAPSHOT" ]; then
        echo "[closure] Level 2 PASS: every non-weak UND symbol is exported by the set"
    fi
    if [ -n "$RS_SNAPSHOT" ]; then
        echo "[closure] Level 2 PASS: every non-weak UND symbol resolves within its required closure"
    fi
fi

if [ "$L0_FAIL" = "0" ] && [ "$L1_FAIL" = "0" ] && [ "$L2_FAIL" = "0" ]; then
    echo "[closure] PASS"
    exit 0
fi
echo "[closure] FAIL — fix the gaps above before any device deploy" >&2
exit 1
