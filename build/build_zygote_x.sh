#!/bin/bash
# ============================================================================
# build_zygote_x.sh — zygote-x build entry (direction 2 / Bionic)
# ============================================================================
#
# Builds the Bionic-world app spawner: AOSP's own zygote (app_process +
# AndroidRuntime + ZygoteInit) with OH adaptation patches, replacing appspawn-x
# on the direction-2 route.
#
# Naming: project side "zygote-x", device side plain "zygote"
# (/system/bin/zygote, init service "zygote", socket "Zygote") — which is also
# AOSP's own LP32 nice name (app_main.cpp:165-171).
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
# Output: out/zygote-x/zygote  (arm64 executable, PT_INTERP=/system/android/bin/linker64;
#         deployed as /system/bin/app_process64)
#         out/zygote-x/zygote_launcher  (B′: static arm64 launcher, deployed as /system/bin/zygote)
#
# Design:  doc/design/infra/zygote_x_design_v3.html  (bootstrap patch set in section 3,
#          build in section 8, deploy in section 9)
#
# Usage:
#   bash build_zygote_x.sh                 # apply patches, then build
#   bash build_zygote_x.sh --clean         # clean rebuild of app_process
#   bash build_zygote_x.sh --no-apply      # skip P0 (tree already patched)
#   bash build_zygote_x.sh --apply-only    # only apply patches, do not build
#   bash build_zygote_x.sh --help
#
# NOTE: appspawn-x is untouched by this script.  Until the direction-2 route is
# verified end to end, the musl route stays the regression baseline (musl-baseline
# rule) — both spawners coexist on the device.
# ============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# Authorize calls into inner/ (helpers refuse direct invocation)
export BUILD_INNER_INVOKED=1

CLEAN=0
DRY_RUN=0
NO_APPLY=0
APPLY_ONLY=0
JOBS=$(nproc 2>/dev/null || echo 4)

dispatch() {
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: $*"
    else
        "$@"
    fi
}

print_help() {
    cat <<EOF
Usage: $0 [--clean] [--no-apply] [--apply-only] [-j N] [--dry-run] [--help]

Builds zygote-x — AOSP app_process (arm64) with the OH adaptation patches.

Options:
  --clean        Remove the app_process intermediates before building
  --no-apply     Skip P0 (assume the AOSP tree is already patched)
  --apply-only   Run P0 and stop (useful when only re-syncing patches)
  -j N           Parallel job count (default: $JOBS)
  --dry-run      Print what would be executed, do not run
  --help         Show this help

Product: oh_adapter-cp2a-userdebug by default (same as every other AOSP-side
artifact, R-AOSP-002); override with ZYGOTE_X_PRODUCT=<lunch target>.
         See compile_zygote_x.sh header G1 for the product and variant; the stock arm32 products
         do not work on this tree.

Prerequisites (checked by the inner script, fixed once):
  external/scudo, external/gwp_asan, external/arm-optimized-routines must exist
  in the AOSP tree — bash build/inner/fetch_missing_aosp_projects.sh.
EOF
}

for arg in "$@"; do
    case "$arg" in
        --clean)        CLEAN=1 ;;
        --no-apply)     NO_APPLY=1 ;;
        --apply-only)   APPLY_ONLY=1 ;;
        --dry-run)      DRY_RUN=1 ;;
        -j*)            JOBS="${arg#-j}" ;;
        --jobs=*)       JOBS="${arg#--jobs=}" ;;
        --help|-h)      print_help; exit 0 ;;
        *)              log_error "Unknown arg: $arg"; print_help; exit 1 ;;
    esac
done

log_info "build_zygote_x: clean=$CLEAN dry_run=$DRY_RUN jobs=$JOBS no_apply=$NO_APPLY apply_only=$APPLY_ONLY"

# --- P0: apply the AOSP source patches (build is self-contained) -----------
# Same principle as build_appspawn_x.sh: the build carries its own restore, so a
# repo sync does not require running restore_after_sync.sh first.  Two-layer
# idempotent — already-applied is a fast no-op.
if [ "$NO_APPLY" = "1" ]; then
    log_warn "P0 skipped via --no-apply (assuming AOSP tree already patched)"
else
    log_info "P0: apply zygote-x AOSP patches"
    # apply_zygote_x_patches expects ADAPTER_ROOT / AOSP_ROOT / DRY_RUN / run()
    # and the log_* helpers in scope — config.sh provides them.
    source "$SCRIPT_DIR/inner/apply_zygote_x_patches.sh"
    apply_zygote_x_patches || { log_error "P0 failed — not building on a half-patched tree"; exit 1; }
fi

if [ "$APPLY_ONLY" = "1" ]; then
    log_ok "build_zygote_x: --apply-only, stopping after P0"
    exit 0
fi

# --- P1: Soong build -------------------------------------------------------
log_info "P1: Soong build (app_process64) -> out/zygote-x/zygote"
dispatch env CLEAN="$CLEAN" JOBS="$JOBS" bash "$SCRIPT_DIR/inner/zygote-x/compile_zygote_x.sh"

log_ok "build_zygote_x complete"
log_info "Deploy with: bash deploy/deploy_update.sh --only-files=zygote"
