#!/bin/bash
# print_build_order.sh — the build steps of doc/design/infra/BUILD_ORDER.md §3.1, one "N. bash <command>" per line
# (T177).  restore_after_sync.sh prints its "next steps" with this instead of carrying its own copy of the
# sequence, which had drifted from the order (all before oh-kit, no device dex2oat, the jar built twice).
# The steps' prerequisites stay in the doc; this prints only the commands.  rc 1 when the doc or §3.1 is missing.
DOC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/doc/design/infra/BUILD_ORDER.md"
[ -f "$DOC" ] || { echo "print_build_order: $DOC missing" >&2; exit 1; }
out=$(sed -n '/^### 3\.1 /,/^## 4\./p' "$DOC" | sed -nE 's/^([0-9]+)\. `([^`]+)`.*/\1. bash \2/p')
[ -n "$out" ] || { echo "print_build_order: no §3.1 steps in $DOC" >&2; exit 1; }
printf '%s\n' "$out"
