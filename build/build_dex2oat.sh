#!/bin/bash
# ============================================================================
# build_dex2oat.sh — dex2oat build entry (host + device targets)
# ============================================================================
#
# Builds dex2oat for either target, dispatching to a symmetric inner script:
#   --target=host   (default) -> inner/compile_dex2oat_host.sh
#                      Output: out/host-tools/dex2oat64 (x86)
#                      Used by build_boot_image.sh + 离线 AOT (build_aot.sh)
#   --target=device          -> inner/compile_dex2oat_device.sh
#                      Output: out/aosp_lib/art/{dex2oat64,libart-dexlayout.so,profman,dexoptanalyzer}
#                      (arm64, PT_INTERP=/system/android/bin/linker64)
#                      给设备端安装期 dexopt(对齐原生 installd)
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
#
# CRITICAL (both targets): dex2oat MUST be built with ART_USE_READ_BARRIER=false
# + ART_DEFAULT_GC_TYPE=CMS to stay ABI-compatible with device libart.so (CMS,
# no read barrier). Both inner scripts enforce this via fixed export — do not
# override. The device script additionally gates on soong.variables landing
# ArtUseReadBarrier=false after the build (read-barrier off on device and host).
#
# Usage:
#   bash build_dex2oat.sh                        # host (default)
#   bash build_dex2oat.sh --target=host
#   bash build_dex2oat.sh --target=device
#   bash build_dex2oat.sh --target=device --dry-run
# ============================================================================

set -e
unset CDPATH  # [CR-6] keep every `cd` below (and in inner/ helpers) on the literal path, never a CDPATH entry
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# [CR-6] Resolve AOSP_ROOT to its physical path once and export it, so the host-header
# guard and compile_dex2oat_host.sh's `cd` act on the same tree (no `link/../aosp` split).
if [ -d "${AOSP_ROOT:-}" ]; then
    AOSP_ROOT="$(cd -P "$AOSP_ROOT" && pwd -P)"
    export AOSP_ROOT
fi
# [CR-6] Do NOT override ADAPTER_ROOT globally: the device Phase-0 art patches read it from config.sh
# and must honor a caller-set product-patches root. The host guard derives its own script-tree
# ADAPTER_ROOT below (host case only), so this stays host-scoped and device behavior is unchanged.

# Authorize calls into inner/ (helpers refuse direct invocation)
export BUILD_INNER_INVOKED=1

TARGET="host"
DRY_RUN=0

print_help() {
    cat <<EOF
Usage: $0 [--target=host|device] [--dry-run] [--help]

Builds dex2oat for host (x86, default) or device (arm64).

Options:
  --target=host    (default) out/host-tools/dex2oat64 — boot image / 离线 AOT
  --target=device            out/aosp_lib/art/{dex2oat64,libart-dexlayout.so,profman,dexoptanalyzer}
                             — 设备端安装期 dexopt (对齐原生 installd)
  --dry-run        Print what would be executed, do not run
  --help           Show this help

Notes:
  - Both targets forced RB-off + CMS (ABI match with device libart.so).
  - host   -> inner/compile_dex2oat_host.sh
  - device -> inner/compile_dex2oat_device.sh
EOF
}

for arg in "$@"; do
    case "$arg" in
        --target=*)  TARGET="${arg#--target=}" ;;
        --dry-run)   DRY_RUN=1 ;;
        --help|-h)   print_help; exit 0 ;;
        *)           log_error "Unknown arg: $arg"; print_help; exit 1 ;;
    esac
done

case "$TARGET" in
    host|device) ;;
    *) log_error "Unknown --target: $TARGET (expected host|device)"; exit 1 ;;
esac

log_info "build_dex2oat: target=$TARGET dry_run=$DRY_RUN"

# Phase 0 (2026-09-18, dexopt P2): the device build now also produces profman
# and dexoptanalyzer, whose arm variants exist only once
# src/aosp_patches/art/{profman,dexoptanalyzer}/Android.bp.patch ("first" -> "both")
# is applied.  (2026-11-13 audit: those two patches no longer exist under
# src/aosp_patches/art/ -- the art batch now holds only runtime/ patches.)  Same idempotent batch build_aosp_lib.sh runs; a half-patched
# tree is refused, not built on.
if [ "$TARGET" = "device" ] && [ "$DRY_RUN" != "1" ]; then
    source "$SCRIPT_DIR/inner/apply_aosp_native_patches.sh"
    apply_aosp_art_patches || { log_error "Phase 0 failed — art patch batch did not apply cleanly"; exit 1; }
fi

FORWARD_ARGS=()
[ "$DRY_RUN" = "1" ] && FORWARD_ARGS+=(--dry-run)

case "$TARGET" in
    host)
        # [CR-6] compile_dex2oat_host.sh goes straight to Soong, which compiles
        # whatever system/logging/liblog/include/log/oh_probe.h is staged. After an
        # adapter-only edit of oh_probe.h without a re-run of restore_after_sync.sh,
        # a stale staged copy would still reference oh_adapter_probe_on (on-device
        # only) and break the host libart link again. Verify the staged header
        # matches the adapter source BEFORE compiling; refuse fail-closed otherwise
        # (read-only guard; honors --dry-run via DRY_RUN). Host-scoped: the guard uses THIS
        # script's own tree, passed as a separate ADAPTER_ROOT only on this call, so the global
        # ADAPTER_ROOT (device Phase-0 patch source) is untouched.
        CR6_ADAPTER_ROOT="$(cd -P "$SCRIPT_DIR/.." && pwd -P)"
        if [ -n "${ADAPTER_ROOT:-}" ] && [ "$ADAPTER_ROOT" != "$CR6_ADAPTER_ROOT" ]; then
            log_warn "CR-6 host-header guard: using this script's tree $CR6_ADAPTER_ROOT, not inherited ADAPTER_ROOT=$ADAPTER_ROOT"
        fi
        BUILD_INNER_INVOKED=1 DRY_RUN="${DRY_RUN:-0}" ADAPTER_ROOT="$CR6_ADAPTER_ROOT" AOSP_ROOT="$AOSP_ROOT" \
            bash "$SCRIPT_DIR/inner/cr6_stage_host_header.sh"
        # host build participates in the full-build gating used elsewhere
        export OH_FULL_BUILD_INVOKED=1
        log_info "Forwarding to compile_dex2oat_host.sh..."
        bash "$SCRIPT_DIR/inner/compile_dex2oat_host.sh" "${FORWARD_ARGS[@]}"
        ;;
    device)
        log_info "Forwarding to compile_dex2oat_device.sh..."
        bash "$SCRIPT_DIR/inner/compile_dex2oat_device.sh" "${FORWARD_ARGS[@]}"
        ;;
esac

log_ok "build_dex2oat complete (target=$TARGET)"
