#!/bin/bash
# === GUARD: internal helper, do not invoke directly ===
if [ "${BUILD_INNER_INVOKED}" != "1" ]; then
    echo "[GUARD] $(basename "$0") is an internal helper — invoke via build_*.sh / restore_after_sync.sh / etc." >&2
    echo "[GUARD] Escape hatch (debug only): BUILD_INNER_INVOKED=1 bash $(basename "$0")" >&2
    exit 2
fi
# === END GUARD ===
# setup_aosp_build_tree.sh -- AOSP build-tree preparation (renamed from apply_aosp_patches.sh 2026-05-27)
#
#   Step 1: cp the custom product config (build/aosp-product -> device/adapter/oh_adapter)
#
# Retired 2026-11-09 (update_build_debug_report.html R-068):
#   Step 2 applied src/aosp_patches/build_patches/*.patch -- four //apex_available:platform
#   edits (conscrypt, framework-bluetooth, framework-sdkextensions, framework-connectivity).
#   They were retired together with the MediaProvider platform patch; the copies moved
#   from src/aosp_patches/retired/ to bkup/ab_20261113_aospatch_retired/ on 2026-11-13
#   and the empty build_patches/ directory was removed.  If a later build needs such an
#   edit, add it to the patch list of the script that owns that module.
#
# Retired 2026-11-02 (R-013):
#   Step 3b deleted the 7 Android.bp files listed in deleted_bp_files.txt and
#   Step 4 wrote "14" into cts/tests/tests/os/assets/platform_{versions,releases}.txt
#   and created empty CTS/VTS config.mk files.  On the AOSP 17 tree those are real
#   files (platform_releases.txt reads "17"), the first AOSP 17 build passed with all of
#   them in place, and running the steps would have damaged the tree.  If a later build target
#   turns out to need one of them, re-derive it from that build's actual error.

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ADAPTER_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
AOSP_DIR="${AOSP_ROOT:-$HOME/aosp}"
for arg in "$@"; do case "$arg" in --aosp-root=*) AOSP_DIR="${arg#*=}" ;; esac; done

# Build configuration, so it lives under build/ (CLAUDE.md), not src/aosp_patches/.
PRODUCT_DIR="$ADAPTER_ROOT/build/aosp-product"

echo "=== Step 1: Install custom product ==="
mkdir -p "$AOSP_DIR/device/adapter/oh_adapter"
cp -v "$PRODUCT_DIR/AndroidProducts.mk" "$AOSP_DIR/device/adapter/oh_adapter/"
cp -v "$PRODUCT_DIR/oh_adapter.mk" "$AOSP_DIR/device/adapter/oh_adapter/"
cp -v "$PRODUCT_DIR/BoardConfig.mk" "$AOSP_DIR/device/adapter/oh_adapter/"
# Product release-config contribution (aconfig overrides on top of cp2a,
# referenced by oh_adapter.mk PRODUCT_RELEASE_CONFIG_MAPS; R-023).  Replace the
# whole directory so removed / renamed files do not linger.
if [ -d "$PRODUCT_DIR/release" ]; then
    rm -rf "$AOSP_DIR/device/adapter/oh_adapter/release"
    cp -rv "$PRODUCT_DIR/release" "$AOSP_DIR/device/adapter/oh_adapter/release"
fi


echo ""
echo "=== AOSP build tree ready. ==="
