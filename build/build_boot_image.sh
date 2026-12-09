#!/bin/bash
# ============================================================================
# build_boot_image.sh — ART boot image build entry (Phase 1)
# ============================================================================
#
# Generates the ARM64 ART boot image: one .art/.oat/.vdex per image-BCP jar
# (Route B 2026-08-14: 14 jars = 42 files — kBootClasspath 的前 14 个；
# oh-adapter-framework.jar 留在运行时 BCP 末位但不进 image，见
# build/inner/gen_boot_image.sh G7).
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
# Output: out/boot-image/boot-<jar>.{art,oat,vdex}  (count printed at the end)
#
# Requires:
#   - out/host-tools/dex2oat64 (built by build_dex2oat.sh)
#   - All BCP jars in out/aosp_fwk/ + out/app-bridge/ (built by build_aosp_fwk.sh)
#
# CRITICAL: When deploying, ALL segments must be pushed to device together,
# otherwise ART rejects checksum mismatch. The boot.{art,oat,vdex} aggregate
# files alone are NOT enough — see memory feedback_pull_all_boot_image_segments.md.
#
# HOW MANY SEGMENTS: one .art + .oat + .vdex per BCP jar, i.e. 3 × (number of
# jars in kBootClasspath).  This is DERIVED, never hard-coded — the count moved
# 9 -> 13 jars (27 -> 39 files) when conscrypt, framework-connectivity{,-t} and
# framework-mediaprovider joined the BCP, and the literal "27" in this script
# and in the completion message stayed behind and misled a reader on
# 2026-07-31.  Every count printed below is counted from the output directory.
#
# Usage:
#   bash build_boot_image.sh             # build the whole image (all segments)
#   bash build_boot_image.sh --clean
# ============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# Authorize calls into inner/ (helpers refuse direct invocation)
export BUILD_INNER_INVOKED=1

# One .art/.oat/.vdex per image-BCP jar; the list below is for --help reference
# only — the authoritative order is the FIRST 14 entries of kBootClasspath in
# src/framework/zygote-x/src/oh_zygote_env.h, and the real count is measured
# after the build. Phase 1: no granular subset (gen_boot_image.sh builds atomically).
# Route B 2026-08-14: oh-adapter-framework.jar (kBootClasspath 15th/last) is NOT
# in the image — ART prefix rule, see build/inner/gen_boot_image.sh G7.
# Below is the real set, in kBootClasspath order (the first jar's segment is
# plain "boot", the rest are "boot-<jar>").
declare -a BCP_SEGMENTS=(
    "boot"                            # core-oj.jar
    "boot-core-libart"
    "boot-core-icu4j"
    "boot-okhttp"
    "boot-bouncycastle"
    "boot-apache-xml"
    "boot-conscrypt"
    "boot-adapter-mainline-stubs"
    "boot-framework-connectivity"
    "boot-framework-connectivity-t"
    "boot-framework-mediaprovider"
    "boot-framework-graphics"
    "boot-framework-sdkextensions"
    "boot-framework"
    # Route B 2026-08-14: no boot-oh-adapter-framework segment — the jar stays
    # on the runtime BCP (tail) but is not part of the boot image.
)

CLEAN=0
DRY_RUN=0
JOBS=$(nproc 2>/dev/null || echo 4)
TARGETS=()

dispatch() {
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: $*"
    else
        "$@"
    fi
}

print_help() {
    cat <<EOF
Usage: $0 [--clean] [--target=<list>] [-j N] [--dry-run] [--help]

Generates the ARM64 ART boot image (one .art/.oat/.vdex per BCP jar).

Valid --target= values (Phase 1: ignored — image is atomic):
EOF
    for s in "${BCP_SEGMENTS[@]}"; do echo "  $s"; done
    cat <<EOF

Options:
  --clean             Remove existing boot-image artifacts before regenerating
  --target=<list>     Currently ignored — image generation is atomic.
                      Phase 4 will support per-segment rebuild.
  -j N                Parallel job count (default: $JOBS)
  --dry-run           Print what would be executed, do not run
  --help              Show this help

Notes:
  - Requires build_dex2oat.sh + build_aosp_fwk.sh to have completed.
  - Deployment: ALL segment files must be pushed to device together. The aggregate
    boot.{art,oat,vdex} alone is insufficient — push per-segment files too.
EOF
}

for arg in "$@"; do
    case "$arg" in
        --clean)        CLEAN=1 ;;
        --dry-run)      DRY_RUN=1 ;;
        --target=*)     IFS=',' read -ra TARGETS <<< "${arg#--target=}" ;;
        -j*)            JOBS="${arg#-j}" ;;
        --jobs=*)       JOBS="${arg#--jobs=}" ;;
        --help|-h)      print_help; exit 0 ;;
        *)              log_error "Unknown arg: $arg"; print_help; exit 1 ;;
    esac
done

if [ ${#TARGETS[@]} -gt 0 ]; then
    log_warn "Phase 1: --target= for boot-image is ignored — full image always regenerated"
fi

log_info "build_boot_image: clean=$CLEAN dry_run=$DRY_RUN jobs=$JOBS"

export OH_FULL_BUILD_INVOKED=1
FORWARD_ARGS=()
[ "$CLEAN" = "1" ] && FORWARD_ARGS+=(--clean)

log_info "Forwarding to gen_boot_image.sh..."
dispatch bash "$SCRIPT_DIR/inner/gen_boot_image.sh" "${FORWARD_ARGS[@]}"

# Count what was actually produced. A hard-coded number here told the reader
# "27 segments" long after the BCP had grown to 13 jars / 39 files (2026-07-31).
_SEG_ART=$(ls -1 "$ADAPTER_ROOT/out/boot-image"/*.art 2>/dev/null | wc -l)
_SEG_ALL=$(ls -1 "$ADAPTER_ROOT/out/boot-image"/*.art "$ADAPTER_ROOT/out/boot-image"/*.oat \
                 "$ADAPTER_ROOT/out/boot-image"/*.vdex 2>/dev/null | wc -l)
log_ok "build_boot_image complete: $_SEG_ALL files ($_SEG_ART segments × art/oat/vdex) in out/boot-image/"
log_info "Reminder: deploy ALL $_SEG_ALL files together — a partial push makes ART reject the"
log_info "          image on checksum mismatch (memory feedback_boot_image_full_27_deploy.md)"
