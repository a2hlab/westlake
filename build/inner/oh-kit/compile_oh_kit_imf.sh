#!/bin/bash
# ============================================================================
# compile_oh_kit_imf.sh — liboh_kit_imf.so
#
# Manifest-driven (design §2.1.2): the source set, include set, trims and
# defines live in src/framework/oh-kit/imf/module.manifest.
#
# OH input method framework, client half: InputMethodController (outbound to
# SA 3703) + the reverse stubs IInputClient / IInputDataChannel /
# IKeyEventConsumer, i.e. the Bionic port of libinputmethod_client.z.so with
# the client-used part of libinputmethod_common / libimf_hisysevent compiled
# in.  Consumer: window/jni/oh_ime_client.cpp in liboh_adapter_bridge.so
# (design doc/design/core-service/input_method_adapter_design_v3.html/§7).
#
# Depends on (must be built first, see build_oh_kit.sh order): utils hilog ipc
# eventhandler samgr mmi ability.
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
shim_build_from_manifest "$ADAPTER_ROOT/src/framework/oh-kit/imf"
