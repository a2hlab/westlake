#!/bin/bash
# ============================================================================
# oh_kit_graph_audit.sh - maintenance-time completeness audit of liboh_kit_*
# against the OH product build graph (ECS only).
#
# For each kit it runs the kit's own compile_oh_kit_<kit>.sh in shim RECORD
# mode (shim_env.sh: SHIM_RECORD / SHIM_RECORD_OUT) inside a sandbox, so the
# exact production TU list, flags and link inputs are captured without
# compiling, and then oh_kit_graph_audit.py compares them with the native
# Ninja graph of ~/oh/out/<product> (read-only):
#   1 TU coverage  2 per-TU defines/includes/flags  3 link deps
#   4 exports      5 pristine drift vs OH tree      6 cross-kit header ODR
#   7 (--compile)  native-only TUs compiled in the sandbox
# Native targets are found by reverse lookup from the kit's sources, so no
# per-kit declaration is needed; oh_kit_graph_audit_exempt.json holds reviewed,
# intentional differences (each with a reason).
#
# Production safety: nothing is written below out/oh-kit; its file list
# (path, size, mtime) is snapshotted before and after and must be identical.
#
# Usage (ECS, from anywhere):
#   bash build/inner/oh-kit/oh_kit_graph_audit.sh --kit=rs[,power,...]
#   bash build/inner/oh-kit/oh_kit_graph_audit.sh --all [--compile] [--strict] [--keep]
#     --compile  also compile native-only TUs in the sandbox
#     --strict   exit 1 when a kit has unexempted findings
#     --keep     keep the sandbox (staging copies) after the run
# Output: out/oh-kit-audit/<UTC>/{summary.md, exit_code, <kit>/report.{md,json}}
# Design: doc/design/infra/oh_kit_graph_build_design_v3.html (maintenance audit chapter)
# ============================================================================
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
KIT_ROOT="$ADAPTER_ROOT/src/framework/oh-kit"

KITS=(); ALL=0; COMPILE=0; STRICT=0; KEEP=0
for arg in "$@"; do
    case "$arg" in
        --kit=*)   IFS=',' read -ra KITS <<< "${arg#--kit=}" ;;
        --all)     ALL=1 ;;
        --compile) COMPILE=1 ;;
        --strict)  STRICT=1 ;;
        --keep)    KEEP=1 ;;
        -h|--help) sed -n '2,32p' "$0"; exit 0 ;;
        *) log_error "unknown argument: $arg"; exit 2 ;;
    esac
done

# Auditable kit = OH-ported module: has origin.txt and its own compile script.
# (common = adapter compat layer, test = selftest: not OH ports, nothing to compare.)
declare -a AUDITABLE=()
for d in "$KIT_ROOT"/*/; do
    k=$(basename "$d")
    [ -f "$d/origin.txt" ] && [ -f "$SCRIPT_DIR/compile_oh_kit_$k.sh" ] && AUDITABLE+=("$k")
done
if [ "$ALL" = "1" ]; then
    KITS=("${AUDITABLE[@]}")
fi
[ "${#KITS[@]}" -gt 0 ] || { log_error "give --kit=<name>[,...] or --all (auditable: ${AUDITABLE[*]})"; exit 2; }
for k in "${KITS[@]}"; do
    [[ " ${AUDITABLE[*]} " == *" $k "* ]] || { log_error "not an auditable kit: $k (auditable: ${AUDITABLE[*]})"; exit 2; }
done

# Toolchain variables (production mode: SHIM_OUT = out/oh-kit, only read here).
source "$SCRIPT_DIR/shim_env.sh"
PROD_OUT="$SHIM_OUT"
NINJA_OUT="$OH_ROOT/out/$OH_PRODUCT_NAME"
[ -d "$NINJA_OUT/obj" ] || { log_error "OH build graph $NINJA_OUT/obj missing"; exit 2; }
command -v python3 >/dev/null || { log_error "python3 missing"; exit 2; }

RUN="$ADAPTER_ROOT/out/oh-kit-audit/$(date -u +%Y%m%dT%H%M%SZ)"
SB="$RUN/sandbox"
mkdir -p "$SB"
log_info "audit run: $RUN  kits: ${KITS[*]}"

prod_snapshot() { find "$PROD_OUT" -printf '%p %s %T@\n' 2>/dev/null | sort; }
prod_snapshot > "$RUN/prod_before.txt"

# Sandbox = copies of the production staging trees and libraries, so a kit
# that reads a sibling's staging or checks a sibling .so finds them; every
# write of the recorded compile scripts lands here.
for s in "$PROD_OUT"/src-*; do [ -d "$s" ] && cp -a "$s" "$SB/"; done
for f in "$PROD_OUT"/*.so; do [ -f "$f" ] && cp -a "$f" "$SB/"; done
( IFS=$'\x1f'; printf '%s' "${SHIM_CFLAGS_BASE[*]}"  > "$RUN/cflags_base.txt"
               printf '%s' "${SHIM_CXXFLAGS_BASE[*]}" > "$RUN/cxxflags_base.txt" )

declare -a ROWS=()
OVERALL=0
for k in "${KITS[@]}"; do
    kd="$RUN/$k"; mkdir -p "$kd"; : > "$kd/record.tsv"
    log_info "[$k] record run of compile_oh_kit_$k.sh"
    ( export BUILD_INNER_INVOKED=1 SHIM_RECORD="$kd/record.tsv" SHIM_RECORD_OUT="$SB"
      bash "$SCRIPT_DIR/compile_oh_kit_$k.sh" ) > "$kd/record.log" 2>&1
    rc=$?
    if [ "$rc" -ne 0 ] || ! grep -q '^C' "$kd/record.tsv" || ! grep -q '^L' "$kd/record.tsv"; then
        log_error "[$k] record run failed (rc=$rc), see $kd/record.log"
        ROWS+=("| $k | ERROR | record run rc=$rc |"); OVERALL=2; continue
    fi
    log_info "[$k] audit ($(grep -c '^C' "$kd/record.tsv") TUs)"
    py_args=(--kit "$k" --record "$kd/record.tsv" --sandbox "$SB" --adapter-root "$ADAPTER_ROOT"
             --oh-root "$OH_ROOT" --product "$OH_PRODUCT_NAME" --prod-out "$PROD_OUT" --nm "$SHIM_NM"
             --out "$kd" --exempt "$SCRIPT_DIR/oh_kit_graph_audit_exempt.json"
             --cflags-base "$RUN/cflags_base.txt" --cxxflags-base "$RUN/cxxflags_base.txt")
    [ "$COMPILE" = "1" ] && py_args+=(--compile)
    [ "$STRICT" = "1" ] && py_args+=(--strict)
    line=$(python3 "$SCRIPT_DIR/oh_kit_graph_audit.py" "${py_args[@]}" 2> "$kd/audit.err")
    prc=$?
    echo "$line"
    case "$prc" in
        0) ROWS+=("| $k | ok | ${line#*: } |") ;;
        1) ROWS+=("| $k | FINDINGS | ${line#*: } |"); [ "$OVERALL" -eq 0 ] && OVERALL=1 ;;
        *) log_error "[$k] audit error, see $kd/audit.err"; ROWS+=("| $k | ERROR | audit rc=$prc |"); OVERALL=2 ;;
    esac
done

prod_snapshot > "$RUN/prod_after.txt"
if ! cmp -s "$RUN/prod_before.txt" "$RUN/prod_after.txt"; then
    log_error "production $PROD_OUT changed during the audit (see $RUN/prod_{before,after}.txt)"
    OVERALL=2
fi
[ "$KEEP" = "1" ] || rm -rf "$SB"

{
    echo "# oh-kit graph audit $(basename "$RUN")"
    echo "graph: $NINJA_OUT  strict=$STRICT compile=$COMPILE"
    echo
    echo "| kit | status | summary |"
    echo "|---|---|---|"
    printf '%s\n' "${ROWS[@]}"
} > "$RUN/summary.md"
echo "$OVERALL" > "$RUN/exit_code"
cat "$RUN/summary.md"
log_info "done: $RUN (exit $OVERALL)"
exit "$OVERALL"
