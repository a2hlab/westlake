#!/bin/bash
# ============================================================================
# find_encoded_jar.sh -- resolve a production encoded jar target from the
# current Ninja graph.
# ============================================================================
# Usage: find_encoded_jar.sh <aosp_root> <module>
# Prints the production hiddenapi-modular/encoded/<module>.jar target, or
# nothing when the module has no encoded variant.  Exits non-zero when the
# graph cannot be read or a module has more than one production target.
#
# History:
#   - Index (R-039, 2026-11-04, then find_encoded_jar.py): every ninja
#     invocation parses the whole AOSP 17 graph (out/soong/build.<product>.ninja
#     + shards, ~6.6 GB).  The module -> target map is built once with two ninja
#     runs (`targets all`, then `query` over all candidates) and stored in
#     out/soong/.adapter_encoded_jar_index; it is rebuilt whenever a graph file
#     is newer than the index.
#   - 2026-11-10: rewritten in bash/awk (build scripts are .sh only), same
#     index path and format, same selection rules plus the tie-break below.
#
# Selection rules:
#   1. candidates are */hiddenapi-modular/encoded/<module>.jar targets; the
#      debug / testing variants (android_common_*.debug|.testing) are skipped;
#   2. a candidate is production only if the target feeds an installed
#      out/target/product/*/apex/com.android.*/javalib/<module>.jar;
#   3. tie-break, applied ONLY when rule 2 leaves several candidates: keep the
#      candidate whose variant apex (android_common_<apex>) equals the apex that
#      owns the bootclasspath fragment (<apex>-bootclasspath-fragment).  Test
#      override_apex variants have their own install edge and survive rule 2:
#      com.android.adservices.{fullmodule,smallmodule} are defined only by
#      SdkSandboxSmallModuleHostTest, while base_system.mk installs
#      com.android.adservices (2026-11-10, framework-sdksandbox).  The tie-break
#      is accepted only when it leaves exactly one candidate; otherwise the
#      module stays ambiguous and the caller fails -- no arbitrary pick.
#
# Index format (one line per module): <module>\t<target>
#                               or    <module>\t!AMBIGUOUS <t1> <t2> ...
# ============================================================================
set -o pipefail

ROOT_ARG="$1"
MODULE="$2"
if [ -z "$ROOT_ARG" ] || [ -z "$MODULE" ]; then
    echo "usage: $(basename "$0") <aosp_root> <module>" >&2
    exit 2
fi
ROOT="$(cd "$ROOT_ARG" 2>/dev/null && pwd)" || { echo "cannot enter $ROOT_ARG" >&2; exit 1; }

PRODUCT="${TARGET_PRODUCT:-oh_adapter}"
NINJA="$ROOT/prebuilts/build-tools/linux-x86/bin/ninja"
COMBINED="out/combined-$PRODUCT.ninja"
INDEX="$ROOT/out/soong/.adapter_encoded_jar_index"
AMBIGUOUS='!AMBIGUOUS '

graph_files() {
    [ -f "$ROOT/$COMBINED" ] && echo "$ROOT/$COMBINED"
    ls "$ROOT"/out/soong/build."$PRODUCT"*.ninja 2>/dev/null | sort
}

build_index() {
    local w="$INDEX.work$$"
    mkdir -p "$w" || return 1
    trap 'rm -rf "$w"' RETURN

    if ! ( cd "$ROOT" && "$NINJA" -f "$COMBINED" -t targets all ) > "$w/all"; then
        echo "cannot read Ninja target graph" >&2
        return 1
    fi
    # Rule 1: encoded-jar targets, minus debug/testing variants.
    awk -F': ' '{ t = $1 }
        t ~ /\/hiddenapi-modular\/encoded\/[^\/]+\.jar$/ &&
        t !~ /\/android_common_[^\/]*\.(debug|testing)\// { print t }' "$w/all" \
        | sort -u > "$w/cand"

    : > "$w/pairs"
    if [ -s "$w/cand" ]; then
        if ! ( cd "$ROOT" && xargs -a "$w/cand" "$NINJA" -f "$COMBINED" -t query ) > "$w/query"; then
            echo "cannot query Ninja target graph" >&2
            return 1
        fi
        # Rule 2: keep candidates with an install edge into a production APEX
        # javalib.  Same state machine as the former .py parser: a non-indented
        # line names the target; "  outputs:" opens its output list; any other
        # two-space line closes it; four-space lines are list entries.
        awk -v C="$w/cand" '
            BEGIN {
                while ((getline l < C) > 0) {
                    m = l
                    sub(/.*\/hiddenapi-modular\/encoded\//, "", m)
                    sub(/\.jar$/, "", m)
                    cmod[l] = m
                }
            }
            {
                if ($0 != "" && substr($0, 1, 1) != " ") {
                    cur = $0; sub(/:$/, "", cur); inout = 0; next
                }
                s = $0; gsub(/^[ \t]+|[ \t]+$/, "", s)
                if (s == "outputs:") { inout = 1; next }
                if (substr($0, 1, 2) == "  " && substr($0, 1, 4) != "    ") { inout = 0; next }
                if (inout && (cur in cmod)) {
                    if (s ~ /^out\/target\/product\/[^\/]+\/apex\/com\.android\.[^\/]+\/javalib\/[^\/]+$/) {
                        n = split(s, p, "/")
                        if (p[n] == cmod[cur] ".jar") print cmod[cur] "\t" cur
                    }
                }
            }' "$w/query" | sort -u > "$w/pairs"
    fi

    # Group per module; rule 3 tie-break only for modules with >1 candidate.
    awk -F'\t' -v AMB="$AMBIGUOUS" '
        function apex_of_variant(t,   s) {
            if (!match(t, /\/android_common_[^\/]+\//)) return ""
            s = substr(t, RSTART + 16, RLENGTH - 17); return s
        }
        function apex_of_fragment(t,   s) {
            if (!match(t, /\/[^\/]+-bootclasspath-fragment\//)) return ""
            s = substr(t, RSTART + 1, RLENGTH - 1)
            sub(/-bootclasspath-fragment\/$/, "", s); return s
        }
        { n[$1]++; tg[$1, n[$1]] = $2 }
        END {
            for (m in n) {
                if (n[m] == 1) { print m "\t" tg[m, 1]; continue }
                keep = 0; all = ""
                for (i = 1; i <= n[m]; i++) {
                    t = tg[m, i]; all = all (all == "" ? "" : " ") t
                    va = apex_of_variant(t); fa = apex_of_fragment(t)
                    if (va != "" && va == fa) { keep++; k = t }
                }
                if (keep == 1) print m "\t" k
                else print m "\t" AMB all
            }
        }' "$w/pairs" | sort > "$w/index"

    mv -f "$w/index" "$INDEX"
}

mapfile -t GRAPH < <(graph_files)
if [ ${#GRAPH[@]} -eq 0 ]; then
    echo "cannot read Ninja target graph (no graph files)" >&2
    exit 1
fi
if [ ! -f "$INDEX" ] || [ -n "$(find "${GRAPH[@]}" -newer "$INDEX" -print -quit 2>/dev/null)" ]; then
    build_index || exit 1
fi

target="$(awk -F'\t' -v m="$MODULE" '$1 == m { print $2; exit }' "$INDEX")"
case "$target" in
    "$AMBIGUOUS"*)
        echo "ambiguous production encoded targets: ${target#"$AMBIGUOUS"}" >&2
        exit 1 ;;
esac
[ -n "$target" ] && echo "$target"
exit 0
