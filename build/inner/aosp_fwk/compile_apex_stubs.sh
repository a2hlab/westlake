#!/bin/bash
# ============================================================================
# compile_apex_stubs.sh — build adapter-mainline-stubs.jar (STUBS ONLY)
# ============================================================================
# Self-contained replacement for the old gap-driven compile_mainline_real.sh.
#
# Invariant (per project requirement, 2026-07-01):
#   - adapter-mainline-stubs.jar contains ONLY stub implementations — the
#     modules NOT yet switched to a real AOSP-native jar.
#   - Its sole source of truth is the CHECKED-IN stub tree under the project:
#       src/framework/aosp-stubs/mainline-stubs/java/**/*.java
#     (the separate mainline-stubs-handwritten/ tree no longer exists; its
#      entry was dropped 2026-11-09, R-067)
#   - NO dependency on doc/bcp_gap_report.txt, scan_bcp_class_gap.py, or any
#     file outside ./build (the stub .java are project sources; the classpath
#     is the AOSP build's turbine header jar).
#
# When a module is switched to native (real AOSP impl), its stub .java is
# DELETED from src/framework/aosp-stubs/mainline-stubs/java/ and the module is added to
# build/inner/aosp_native_modules.txt (built via build_aosp_module.sh into its own
# BCP jar). A class is therefore never both a stub here and a native jar —
# native XOR stub, enforced by construction.
#
# Pipeline: javac (stub sources) -> d8 -> classes.dex -> jar
# ============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# build/inner/aosp_fwk/ is three levels below the repo root.  The old "../.."
# resolved to build/, so a direct run wrote into build/out/ (R-068).
ADAPTER_ROOT="${ADAPTER_ROOT:-$(cd "$SCRIPT_DIR/../../.." && pwd)}"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"

JDK="$AOSP_ROOT/prebuilts/jdk/jdk21/linux-x86"
JAVAC="$JDK/bin/javac"
JAR="$JDK/bin/jar"
D8="$AOSP_ROOT/out/host/linux-x86/bin/d8"
FWK_TURBINE="$AOSP_ROOT/out/soong/.intermediates/frameworks/base/framework-minus-apex-headers/android_common/turbine-combined/framework.jar"
CORE_OJ="$AOSP_ROOT/out/soong/.intermediates/libcore/core-oj/android_common/javac/core-oj.jar"
CORE_LIBART="$AOSP_ROOT/out/soong/.intermediates/libcore/core-libart/android_common/combined/core-libart.jar"

STUB_DIRS=(
    "$ADAPTER_ROOT/src/framework/aosp-stubs/mainline-stubs/java"
)
# STUBS_OUT, not OUT_DIR: OUT_DIR is Soong's own variable and is exported on some
# build hosts (when caller exports OUT_DIR=out).  This script starts no Soong
# (javac / d8 / jar only); renamed so no build script assigns OUT_DIR
# (R-INFRA-012; same rule as compile_zygote_x.sh's ZX_OUT).
STUBS_OUT="$ADAPTER_ROOT/out/app-bridge"
OUT_JAR="$STUBS_OUT/adapter-mainline-stubs.jar"
BUILD_DIR="$STUBS_OUT/mainline-stubs-build"
CLASS_DIR="$BUILD_DIR/classes"
DEX_DIR="$BUILD_DIR/dex"

echo "=============================================="
echo "adapter-mainline-stubs.jar build (STUBS ONLY)"
echo "  stub dirs : ${STUB_DIRS[*]}"
echo "  out jar   : $OUT_JAR"
echo "=============================================="

[ -f "$FWK_TURBINE" ] || { echo "ERROR: $FWK_TURBINE not found (build: m framework-minus-apex)" >&2; exit 1; }

rm -rf "$BUILD_DIR"; mkdir -p "$CLASS_DIR" "$DEX_DIR" "$STUBS_OUT"

# 1. gather stub sources (checked-in; no gap report)
SRCS_FILE="$BUILD_DIR/sources.txt"; : > "$SRCS_FILE"
for d in "${STUB_DIRS[@]}"; do
    [ -d "$d" ] && find "$d" -name '*.java' >> "$SRCS_FILE"
done
NSRC=$(wc -l < "$SRCS_FILE")
echo "[P1 sources] $NSRC"
[ "$NSRC" -gt 0 ] || { echo "ERROR: no stub sources found" >&2; exit 1; }

# 2. javac
echo "[P2 javac] ..."
"$JAVAC" -source 17 -target 17 -classpath "$FWK_TURBINE" -d "$CLASS_DIR" \
    -encoding UTF-8 -nowarn -Xmaxerrs 100 @"$SRCS_FILE" \
    || { echo "ERROR: javac failed" >&2; exit 2; }
class_files=$(find "$CLASS_DIR" -name '*.class') || {
    echo "[ERROR] Could not enumerate compiled mainline stub classes" >&2
    exit 2
}
[ -n "$class_files" ] || { echo "[ERROR] javac produced no stub classes" >&2; exit 2; }
mapfile -t classes <<< "$class_files"
NCLS=${#classes[@]}
echo "      compiled .class: $NCLS"

# 3. d8 -> classes.dex -> jar, using the AOSP 17 default JDK.
echo "[P3 d8 + jar] ..."
export JAVA_HOME="$JDK"
export PATH="$JDK/bin:$PATH"
"$D8" --release --min-api 37 --output "$DEX_DIR" --lib "$FWK_TURBINE" \
    --lib "$CORE_OJ" --lib "$CORE_LIBART" \
    "${classes[@]}" \
    || { echo "ERROR: d8 failed" >&2; exit 3; }
rm -f "$OUT_JAR"
( cd "$DEX_DIR" && "$JAR" --date=1980-01-01T00:00:02Z -c -f "$OUT_JAR" classes.dex )
[ -f "$OUT_JAR" ] || { echo "[ERROR] Packager did not create $OUT_JAR" >&2; exit 1; }
jar_size=$(stat -c%s "$OUT_JAR") || { echo "[ERROR] Could not stat $OUT_JAR" >&2; exit 1; }
jar_sha256=$(sha256sum "$OUT_JAR") || { echo "[ERROR] Could not hash $OUT_JAR" >&2; exit 1; }
echo "=============================================="
echo "OK: $OUT_JAR ($jar_size bytes, SHA-256 ${jar_sha256%% *}, $NCLS classes, STUBS ONLY)"
echo "=============================================="
