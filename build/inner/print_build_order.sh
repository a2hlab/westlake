#!/bin/bash
# print_build_order.sh — prints the ordered build steps from build/README.md §3.1,
# one "N. bash <command>" per line.
DOC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/README.md"
[ -f "$DOC" ] || { echo "print_build_order: $DOC missing" >&2; exit 1; }
out=$(sed -n '/^### 3\.1 /,/^## 4\./p' "$DOC" | sed -nE 's/^([0-9]+)\. `([^`]+)`.*/\1. bash \2/p')
[ -n "$out" ] || { echo "print_build_order: no §3.1 steps in $DOC" >&2; exit 1; }
printf '%s\n' "$out"
