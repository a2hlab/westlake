#!/bin/bash
# ============================================================================
# build_adapter.sh — app-bridge artifacts build entry (Direction 2 / Bionic)
# ============================================================================
#
# Single entry for the project's own app-bridge artifacts (out/app-bridge/):
#   liboh_adapter_bridge.so     — Direction-2 staged JNI bridge (Bionic
#                                 toolchain, links liboh_kit_*; run
#                                 build_oh_kit.sh first so the kit libs exist)
#   oh-adapter-framework.jar    — BCP jar carrying ALL adapter.* classes
#                                 (javac+d8 against AOSP turbine header jars;
#                                 run build_aosp_fwk.sh --group=framework first).
#                                 2026-08-14 merge: oh-adapter-runtime.jar is
#                                 RETIRED — AppSchedulerBridge is back in this
#                                 jar.
#
# Dispatches to inner/app-bridge/compile_*.sh. NOT in scope:
#   libapk_installer.so         — links OH inner_api (musl world), built by
#                                 build_ohos_service.sh
#
# Route B (2026-08-14): oh-adapter-framework.jar is on the runtime BCP but NOT
# in the boot image (gen_boot_image.sh G7) — rebuilding it no longer
# invalidates the image.  The old BCP→boot-image auto-trigger is removed;
# iterate with: rebuild jar → push jar → killall zygote.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
# Output: out/app-bridge/{liboh_adapter_bridge.so,oh-adapter-framework.jar}
#
# Usage:
#   bash build_adapter.sh                                    # both
#   bash build_adapter.sh --target=liboh_adapter_bridge.so
#   bash build_adapter.sh --target=oh-adapter-framework.jar
#   bash build_adapter.sh --clean
# ============================================================================

set -eo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# Authorize calls into inner/ (helpers refuse direct invocation)
export BUILD_INNER_INVOKED=1

declare -a ALL_TARGETS=(
    "liboh_adapter_bridge.so"
    "libcamera2ndk.so"
    "liboh_media_bridge.so"
    "oh-adapter-framework.jar"
)

CLEAN=0
DRY_RUN=0
NO_BOOT_IMAGE=0
TARGETS=()

dispatch() (
    local target="$1" script="$2"
    shift 2
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: bash $script $*"
        return 0
    fi

    local artifact="$ADAPTER_OUT/app-bridge/$target" check_dir rc
    check_dir=$(mktemp -d "${TMPDIR:-/tmp}/build-adapter.XXXXXX") || {
        log_error "[$target] could not create a build timestamp marker" >&2
        return 1
    }
    trap 'rm -rf -- "$check_dir"' EXIT
    # Keep the original mtime too, so a future-dated file cannot pass untouched.
    if [ -f "$artifact" ] && ! touch -r "$artifact" "$check_dir/before"; then
        log_error "[$target] could not record the previous artifact timestamp" >&2
        return 1
    fi
    if ! touch "$check_dir/start"; then
        log_error "[$target] could not record the compile start time" >&2
        return 1
    fi
    bash "$script" "$@" || {
        rc=$?
        log_error "[$target] $(basename "$script") failed (exit $rc)" >&2
        return "$rc"
    }
    if [ ! -f "$artifact" ] || [ ! "$artifact" -nt "$check_dir/start" ] ||
        { [ -f "$check_dir/before" ] && [ ! "$artifact" -nt "$check_dir/before" ] &&
          [ ! "$artifact" -ot "$check_dir/before" ]; }; then
        log_error "[$target] missing or stale artifact after compilation: $artifact" >&2
        return 1
    fi
)

print_help() {
    cat <<EOF
Usage: $0 [--clean] [--target=<list>] [--no-boot-image] [--dry-run] [--help]

Builds the adapter's own app-bridge artifacts (out/app-bridge/).

Valid --target= values (comma-separated, default: all):
EOF
    for t in "${ALL_TARGETS[@]}"; do
        if [ "$t" = "oh-adapter-framework.jar" ]; then
            echo "  $t  [BCP — triggers boot-image]"
        else
            echo "  $t"
        fi
    done
    cat <<EOF

Options:
  --clean             Clean build artifacts before compiling
  --target=<list>     Comma-separated subset
  --no-boot-image     Skip auto-trigger of build_boot_image.sh (DANGEROUS:
                      device deployment will fail ART checksum if the BCP jar
                      changed without a matching boot image)
  --dry-run           Print what would be executed, do not run
  --help              Show this help
EOF
}

for arg in "$@"; do
    case "$arg" in
        --clean)         CLEAN=1 ;;
        --dry-run)       DRY_RUN=1 ;;
        --no-boot-image) NO_BOOT_IMAGE=1 ;;
        --target=*)      IFS=',' read -ra TARGETS <<< "${arg#--target=}" ;;
        --help|-h)       print_help; exit 0 ;;
        *)               log_error "Unknown arg: $arg"; print_help; exit 1 ;;
    esac
done

[ ${#TARGETS[@]} -eq 0 ] && TARGETS=("${ALL_TARGETS[@]}")

for t in "${TARGETS[@]}"; do
    valid=0
    for v in "${ALL_TARGETS[@]}"; do [ "$t" = "$v" ] && valid=1 && break; done
    if [ "$valid" -eq 0 ]; then
        log_error "Unknown target: $t"
        log_error "Valid targets: ${ALL_TARGETS[*]}"
        exit 1
    fi
done

log_info "build_adapter: targets=${TARGETS[*]} clean=$CLEAN dry_run=$DRY_RUN no_boot_image=$NO_BOOT_IMAGE"

# oh-adapter-framework.jar compiles against AOSP class jars that only build_aosp_fwk.sh produces.  Check them
# before ANY target is dispatched (T177): run without them, this script used to rebuild the bridge, then fail in
# the jar step with the tracked jar still in out/ -- a half build (T46 clean room, ORDER step 7 before step 9).
case " ${TARGETS[*]} " in
    *" oh-adapter-framework.jar "*)
        source "$SCRIPT_DIR/inner/app-bridge/adapter_jar_inputs.sh"
        if ! adapter_jar_inputs_check \
                || ! adapter_jar_mainline_check "$SCRIPT_DIR/inner/aosp_fwk/compile_apex_module.sh"; then
            log_error "[oh-adapter-framework.jar] AOSP class jars missing (see above): nothing was built"
            exit 1
        fi
        ;;
esac

FORWARD_ARGS=()
[ "$CLEAN" = "1" ] && FORWARD_ARGS+=(--clean)

BUILT_BCP=0
for t in "${TARGETS[@]}"; do
    case "$t" in
        liboh_adapter_bridge.so)
            log_info "[$t] dispatching to inner/app-bridge/compile_oh_bridge.sh"
            dispatch "$t" "$SCRIPT_DIR/inner/app-bridge/compile_oh_bridge.sh" "${FORWARD_ARGS[@]}"
            ;;
        libcamera2ndk.so)
            log_info "[$t] dispatching to inner/app-bridge/compile_oh_camera2ndk.sh"
            dispatch "$t" "$SCRIPT_DIR/inner/app-bridge/compile_oh_camera2ndk.sh" "${FORWARD_ARGS[@]}"
            ;;
        liboh_media_bridge.so)
            log_info "[$t] dispatching to inner/app-bridge/compile_oh_media_bridge.sh"
            dispatch "$t" "$SCRIPT_DIR/inner/app-bridge/compile_oh_media_bridge.sh" "${FORWARD_ARGS[@]}"
            ;;
        oh-adapter-framework.jar)
            log_info "[$t] dispatching to inner/app-bridge/compile_oh_adapter_framework.sh"
            dispatch "$t" "$SCRIPT_DIR/inner/app-bridge/compile_oh_adapter_framework.sh" "${FORWARD_ARGS[@]}"
            BUILT_BCP=1
            ;;
    esac
done

# Route B (2026-08-14): the BCP jar is NOT in the boot image any more —
# rebuilding it does not invalidate boot.art/oat, so the old auto-trigger of
# build_boot_image.sh is gone.  Deploy = push jar + killall zygote.
if [ "$BUILT_BCP" = "1" ]; then
    log_info "BCP jar rebuilt — boot image unaffected (Route B); deploy jar + killall zygote"
fi

log_ok "build_adapter complete: ${TARGETS[*]}"
