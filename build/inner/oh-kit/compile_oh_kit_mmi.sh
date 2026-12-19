#!/bin/bash
# ============================================================================
# compile_oh_kit_mmi.sh — liboh_kit_mmi.so
#
# Manifest-driven (design §2.1.2): the source set, include set, trims and
# defines live in src/framework/oh-kit/mmi/module.manifest.
#
# MMI input-event VALUE TYPES only (OH's libmmi-common mirror) — stage 6.6
# pulled forward for the wm shim link face; the full MMI client grows this
# module at 6.6.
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
shim_build_from_manifest "$ADAPTER_ROOT/src/framework/oh-kit/mmi"
