#!/bin/bash
# ============================================================================
# aot_precompile_apk.sh — offline AOT for an installed APK (build-host dexopt)
# ============================================================================
#
# WHAT THIS STANDS IN FOR
#   On a real Android device, installd (Android 14: ART Services / artd) runs
#   dex2oat at install time and drops the result next to the APK, in
#   <apk_dir>/oat/<isa>/base.odex. That path is not a convention we chose — ART
#   derives it in OatFileAssistant::DexLocationToOdexFilename (oat_file_assistant.cc,
#   "location = /foo/bar/baz.jar -> odex_location = /foo/bar/oat/<isa>/baz.odex").
#
#   This project has neither piece: there is no dex2oat on the device
#   (/system/android/bin does not exist) and the live install path
#   (oh_adapter_install_apk_with_manifest) performs no dexopt at all. So the
#   compile is done here, on the build host, and the artefact is pushed.
#
#   Note this is NOT what an app store does. Google Play ships a *profile*
#   (.dm / cloud profile), never compiled code, because an OAT file is bound to
#   ISA + ART version + boot image checksum + BCP checksums + compiler options.
#   Same reason applies to us, see the WARNING below.
#
# WARNING — REGENERATING THE BOOT IMAGE INVALIDATES EVERY odex PRODUCED HERE
#   The OAT header carries kBootClassPathChecksums and ART validates it on load
#   (oat_file_assistant.cc:854-865, image checksum prefix :779). After any
#   build_boot_image.sh run, re-run this script for every app or the device
#   silently falls back to compiler_filter=run-from-apk with no error.
#
# HOST vs DEVICE PATHS
#   dex2oat is given the host copies via -Xbootclasspath and --dex-file, but the
#   strings recorded into the OAT come from -Xbootclasspath-locations and
#   --dex-location, which must be the paths the *device* will use. Getting this
#   wrong produces an odex ART quietly refuses.
#
# Usage:
#   aot_precompile_apk.sh --apk=<host apk> --dex-location=<device apk path> \
#                         [--out=<dir>] [--filter=speed] [--isa=arm]
# ============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ADAPTER_ROOT="${ADAPTER_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
HOST_OUT="$AOSP_ROOT/out/host/linux-x86"
DEX2OAT="$HOST_OUT/bin/dex2oat64"
SIGCHAIN="$HOST_OUT/lib64/libsigchain.so"
BOOTIMG="$ADAPTER_ROOT/out/boot-image"
FWK="$ADAPTER_ROOT/out/aosp_fwk"
ADAPTER_OUT="$ADAPTER_ROOT/out/app-bridge"
ADAPTER_JARS="oh-adapter-framework.jar adapter-mainline-stubs.jar"

APK=""; DEX_LOCATION=""; OUT=""; FILTER="speed"; ISA="arm"
for arg in "$@"; do
    case "$arg" in
        --apk=*)          APK="${arg#*=}" ;;
        --dex-location=*) DEX_LOCATION="${arg#*=}" ;;
        --out=*)          OUT="${arg#*=}" ;;
        --filter=*)       FILTER="${arg#*=}" ;;
        --isa=*)          ISA="${arg#*=}" ;;
        *) echo "unknown arg: $arg" >&2; exit 2 ;;
    esac
done
[ -n "$APK" ] && [ -n "$DEX_LOCATION" ] || {
    echo "usage: $0 --apk=<host apk> --dex-location=<device apk path> [--out=DIR] [--filter=speed] [--isa=arm]" >&2
    exit 2
}
[ -f "$APK" ]      || { echo "ERROR: apk not found: $APK" >&2; exit 1; }
[ -x "$DEX2OAT" ]  || { echo "ERROR: dex2oat64 not found/executable: $DEX2OAT" >&2; exit 1; }
[ -f "$BOOTIMG/boot.art" ] || { echo "ERROR: boot image missing: $BOOTIMG/boot.art" >&2; exit 1; }

PKG="$(basename "$(dirname "$DEX_LOCATION")")"
[ "$PKG" = "android" ] && PKG="$(basename "$(dirname "$(dirname "$DEX_LOCATION")")")"
OUT="${OUT:-$ADAPTER_ROOT/out/aot/$PKG/oat/$ISA}"
mkdir -p "$OUT"

# ---------------------------------------------------------------------------
# BCP list: parsed out of gen_boot_image.sh rather than copied.
#
# The project already has three places that must agree on this list and order
# (main.cpp kBootClasspath, main.cpp kDex2oatBootClasspath, gen_boot_image.sh
# JARS) — ART rejects the boot image if the runtime BCP diverges. Adding a
# fourth hand-maintained copy here would be a fourth thing to forget, so the
# list is read from gen_boot_image.sh at run time.
# ---------------------------------------------------------------------------
GEN="$SCRIPT_DIR/gen_boot_image.sh"
[ -f "$GEN" ] || { echo "ERROR: $GEN not found (BCP list source)" >&2; exit 1; }
JARS=$(grep -m1 '^    JARS="core-oj.jar' "$GEN" | sed 's/.*JARS="//; s/".*//')
[ -n "$JARS" ] || { echo "ERROR: could not parse JARS list from $GEN" >&2; exit 1; }
if [ -f "$ADAPTER_OUT/oh-adapter-framework.jar" ]; then
    JARS="$JARS oh-adapter-framework.jar"
else
    echo "ERROR: $ADAPTER_OUT/oh-adapter-framework.jar missing — BCP would diverge from device" >&2
    exit 1
fi

BCP_HOST=""; BCP_DEV=""
for jar in $JARS; do
    case " $ADAPTER_JARS " in
        *" $jar "*) src="$ADAPTER_OUT/$jar" ;;
        *)          src="$FWK/$jar" ;;
    esac
    [ -f "$src" ] || { echo "ERROR: BCP jar not found: $src" >&2; exit 1; }
    BCP_HOST="${BCP_HOST:+$BCP_HOST:}$src"
    BCP_DEV="${BCP_DEV:+$BCP_DEV:}/system/android/framework/$jar"
done

echo "=========================================="
echo "  Offline AOT: $PKG"
echo "=========================================="
echo "  apk (host)      = $APK"
echo "  dex-location    = $DEX_LOCATION"
echo "  isa / filter    = $ISA / $FILTER"
echo "  boot image      = $BOOTIMG/boot.art"
echo "  BCP jars        = $(echo "$JARS" | wc -w)"
echo "  out             = $OUT"
echo ""

export ANDROID_ROOT="$HOST_OUT"
# A private directory (build/inner/private_tmp.sh: removed on success, kept and reported on failure), not the
# predictable /tmp/aot_data_$$ (a reused pid's stale directory would be used and then removed).
source "$SCRIPT_DIR/private_tmp.sh"
private_tmp_make aot_data ANDROID_DATA
export ANDROID_DATA
mkdir -p "$ANDROID_DATA/dalvik-cache/$ISA"

LD_LIBRARY_PATH="$HOST_OUT/lib64" \
LD_PRELOAD="$SIGCHAIN" \
"$DEX2OAT" \
    --android-root="$HOST_OUT" \
    --instruction-set="$ISA" \
    --boot-image="$BOOTIMG/boot.art" \
    --runtime-arg -Xbootclasspath:"$BCP_HOST" \
    --runtime-arg -Xbootclasspath-locations:"$BCP_DEV" \
    --runtime-arg -Xms64m \
    --runtime-arg -Xmx512m \
    --dex-file="$APK" \
    --dex-location="$DEX_LOCATION" \
    --oat-file="$OUT/base.odex" \
    --compiler-filter="$FILTER"

echo ""
echo "=== Results ==="
ls -lh "$OUT"/base.* 2>/dev/null || { echo "ERROR: no output produced" >&2; exit 1; }
file "$OUT/base.odex" | sed 's/^/  /'
echo ""
echo "Deploy to: $(dirname "$DEX_LOCATION")/oat/$ISA/"
echo "  (owner must let the app uid read it; re-run after any boot image rebuild)"
