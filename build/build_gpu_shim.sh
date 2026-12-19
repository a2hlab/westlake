#!/bin/bash
# ============================================================================
# build_gpu_shim.sh — Mali GPU integration build entry (Direction 2, stage 6.7)
# ============================================================================
#
# Single entry for the Mali island artifacts (design:
# doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html):
#   island    — stage the C-class members: OH real musl libc++.so (taken
#               byte-for-byte from the OH build output) + load-only libdrm
#               placeholder -> out/gpu-shim/mali/   (inner/gpu/stage_mali_island.sh)
#   libmc     — the musl-ABI-on-Bionic forwarding libc for the Mali linker
#               namespace (SONAME libc.so, ZERO DT_NEEDED) -> out/gpu-shim/libmc.so
#               (inner/gpu/compile_libmc.sh; needs src/framework/gpu-mali/data floor)
#   egl_glue  — libGLES_mali.so (D-class EGL glue) + gpu_ns_probe
#               -> out/gpu-shim/   (inner/gpu/compile_egl_glue.sh; needs oh-kit
#               surface/hilog shims + out/aosp_lib/spawn/libdl_android.so first)
# and the graphics-buffer mapper next to it (design:
# doc/design/core-service/graphics_rendering_design_v3.html 第 6 章):
#   gralloc_mapper — mapper.oh.so, the stable-C AIMapper V5 AOSP 17 libui loads
#               for Gralloc5 -> out/gpu-shim/mapper.oh.so
#               (inner/gralloc/compile_gralloc_mapper.sh; needs out/aosp_lib/core
#               liblog/libcutils + spawn libsync; independent of the island)
#
# Order matters on a full run: the glue links mc_backend_fill.c out of libmc's
# generation run (mc_bind() compares table length at run time), so egl_glue
# always comes after libmc.  gralloc_mapper has no ordering constraint.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
#
# Usage:
#   bash build_gpu_shim.sh                      # island -> libmc -> egl_glue -> gralloc_mapper
#   bash build_gpu_shim.sh --target=libmc
#   bash build_gpu_shim.sh --target=libmc,egl_glue
#   bash build_gpu_shim.sh --target=gralloc_mapper
# ============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# Authorize calls into inner/ (helpers refuse direct invocation)
export BUILD_INNER_INVOKED=1

declare -a ALL_TARGETS=(
    "island"
    "libmc"
    "egl_glue"
    "gralloc_mapper"
)

DRY_RUN=0
TARGETS=()

print_help() {
    cat <<EOF
Usage: $0 [--target=<list>] [--dry-run] [--help]

Builds the Mali GPU island artifacts (stage 6.7) and the Gralloc5 mapper.

Valid --target= values (comma-separated, default: all, in dependency order):
EOF
    for t in "${ALL_TARGETS[@]}"; do echo "  $t"; done
}

for arg in "$@"; do
    case "$arg" in
        --dry-run)  DRY_RUN=1 ;;
        --target=*) IFS=',' read -ra TARGETS <<< "${arg#--target=}" ;;
        --help|-h)  print_help; exit 0 ;;
        *)          log_error "Unknown arg: $arg"; print_help; exit 1 ;;
    esac
done

[ ${#TARGETS[@]} -eq 0 ] && TARGETS=("${ALL_TARGETS[@]}")

for t in "${TARGETS[@]}"; do
    valid=0
    for v in "${ALL_TARGETS[@]}"; do [ "$t" = "$v" ] && valid=1 && break; done
    if [ "$valid" -eq 0 ]; then
        log_error "Unknown target: $t (valid: ${ALL_TARGETS[*]})"
        exit 1
    fi
done

log_info "build_gpu_shim: targets=${TARGETS[*]}"

for t in "${TARGETS[@]}"; do
    case "$t" in
        island)         script="$SCRIPT_DIR/inner/gpu/stage_mali_island.sh" ;;
        libmc)          script="$SCRIPT_DIR/inner/gpu/compile_libmc.sh" ;;
        egl_glue)       script="$SCRIPT_DIR/inner/gpu/compile_egl_glue.sh" ;;
        gralloc_mapper) script="$SCRIPT_DIR/inner/gralloc/compile_gralloc_mapper.sh" ;;
    esac
    [ -f "$script" ] || { log_error "missing $script"; exit 1; }
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: bash $script"
    else
        log_info "[$t] dispatching to $(basename "$script")"
        bash "$script"
    fi
done

log_ok "build_gpu_shim complete: ${TARGETS[*]}"
