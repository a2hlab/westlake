#!/bin/bash
# adapter_jar_inputs.sh — the AOSP class jars oh-adapter-framework.jar compiles against, defined ONCE (T177).
#
# Two parts, both checked by build_adapter.sh: the three platform class jars below, and the mainline (APEX) class
# jars, whose module list and resolution stay in inner/aosp_fwk/compile_apex_module.sh (apex_classpath, the same
# call the jar build makes) so the check cannot drift from the compile classpath.
# Sourced by inner/app-bridge/compile_oh_adapter_framework.sh (which compiles against them) and by
# build_adapter.sh, which checks them BEFORE dispatching any target: run on its own without them, build_adapter
# used to rebuild the bridge first and only then fail inside the jar step, leaving the tracked jar in out/
# untouched (T46 clean room: ORDER step 7 ran before the AOSP framework build that produces them).
# Needs only AOSP_ROOT.
ADAPTER_JAR_FWK_HEADERS="$AOSP_ROOT/out/soong/.intermediates/frameworks/base/framework-minus-apex-headers/android_common/turbine-combined/framework.jar"
# AOSP 17 core libraries disable turbine; use their complete class jars.
ADAPTER_JAR_CORE_OJ="$AOSP_ROOT/out/soong/.intermediates/libcore/core-oj/android_common/javac/core-oj.jar"
ADAPTER_JAR_CORE_LIBART="$AOSP_ROOT/out/soong/.intermediates/libcore/core-libart/android_common/combined/core-libart.jar"

# adapter_jar_inputs_check: 0 when all three exist; else names each missing jar and the step that produces them.
adapter_jar_inputs_check() {
    local f missing=0
    for f in "$ADAPTER_JAR_FWK_HEADERS" "$ADAPTER_JAR_CORE_OJ" "$ADAPTER_JAR_CORE_LIBART"; do
        [ -f "$f" ] || { echo "  missing AOSP class jar: $f" >&2; missing=1; }
    done
    [ "$missing" = 0 ] && return 0
    echo "  These come from the AOSP framework build: run build/build_aosp_fwk.sh first (its framework step builds" >&2
    echo "  framework-minus-apex-headers; its default targets also build oh-adapter-framework.jar, after Phase A)." >&2
    echo "  To build only the JNI bridge now: build/build_adapter.sh --target=liboh_adapter_bridge.so" >&2
    return 1
}

# adapter_jar_mainline_check APEX_HELPER: 0 when every mainline module's class jar resolves, exactly as
# compile_oh_adapter_framework.sh resolves them (APEX_HELPER = inner/aosp_fwk/compile_apex_module.sh, sourced in a
# subshell: it resets SCRIPT_DIR); else its own message plus where the jars come from, and 1.
adapter_jar_mainline_check() {
    ( source "$1" && apex_classpath >/dev/null ) && return 0
    echo "  The mainline class jars come from build/build_aosp_fwk.sh too (Phase A, compile_apex_module.sh)." >&2
    echo "  To build only the JNI bridge now: build/build_adapter.sh --target=liboh_adapter_bridge.so" >&2
    return 1
}
