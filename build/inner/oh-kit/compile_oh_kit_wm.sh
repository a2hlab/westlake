#!/bin/bash
# ============================================================================
# compile_oh_kit_wm.sh — stage 6.2: liboh_kit_wm.so
#
# FIRST manifest-driven module (design §2.1.2): everything that used to be a
# hand-maintained source/include array now lives in
# src/framework/oh-kit/wm/module.manifest and is consumed by the shared engine
# (build/inner/oh-kit/shim_manifest.sh). This script only wires the entry.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (invoked via build/build_oh_kit.sh).
# ============================================================================
set -e

if [ "$BUILD_INNER_INVOKED" != "1" ]; then
    echo "ERROR: helper script - invoke via build/build_oh_kit.sh" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/../../config.sh"
source "$SCRIPT_DIR/shim_env.sh"

SHIM_BUILD_ARGS=("$@")
shim_build_from_manifest "$ADAPTER_ROOT/src/framework/oh-kit/wm"
