#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via" >&2
    echo "        bash build/build_aosp_fwk.sh --target=shared-libs" >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# compile_shared_libraries.sh — the AOSP shared libraries of build/inner/aosp_shared_libraries.txt (R-ADP-076):
# each is Soong-built and staged to out/aosp_fwk/<name>.jar (zipaligned) by compile_apex_module.sh, one module per
# call (a name it does not know as a BCP module falls back to "<name>.impl", which is a java_sdk_library's
# implementation).  Not boot-classpath jars: no boot-image change follows.
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REGISTRY="$SCRIPT_DIR/../aosp_shared_libraries.txt"
[ -f "$REGISTRY" ] || { echo "ERROR: $REGISTRY missing" >&2; exit 1; }
n=0
while IFS= read -r line; do
    read -r entry _ <<< "${line%%#*}"
    [ -n "$entry" ] || continue
    echo "[shared-libs] === $entry ==="
    bash "$SCRIPT_DIR/compile_apex_module.sh" "$entry" || { echo "ERROR: shared library $entry failed" >&2; exit 1; }
    n=$((n + 1))
done < "$REGISTRY"
[ "$n" -gt 0 ] || { echo "ERROR: no shared library registered" >&2; exit 1; }
echo "[shared-libs] done: $n library jar(s) in ${ADAPTER_ROOT:-.}/out/aosp_fwk"
