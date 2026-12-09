#!/bin/bash
# ============================================================================
# shim_manifest.sh — declarative module build engine for liboh_kit_*
# (Direction 2 / Bionic. Implements oh_interface_bionic_impl_design_v3
#  "实现框架三层": declaration layer -> engine layer -> artifact layer.)
#
# Not an entry point: sourced by shim_env.sh. A module compile script becomes
# a single call:
#
#     source "$SCRIPT_DIR/shim_env.sh"
#     shim_build_from_manifest "$ADAPTER_ROOT/src/framework/oh-kit/wm"
#
# ---------------------------------------------------------------------------
# module.manifest format (a bash fragment — no parser, no new toolchain)
# ---------------------------------------------------------------------------
# Identity / audit (documentation fields are read by humans and by
# shim_manifest_audit; they do not affect the build):
#   SHIM_NAME=wm                       # -> liboh_kit_wm.so, out/oh-kit/
#   SHIM_SA_ID=4606                    # audit: which system ability
#   SHIM_TOKEN=OHOS.IWindowManager     # audit: interface descriptor
#   SHIM_OUTBOUND=("CreateWindow" ...) # audit: §2.1.1 outbound proxy face
#   SHIM_REVERSE=("WindowStub(28)")    # audit: reverse stubs (full impl)
#   SHIM_VALUES=("WindowProperty" ...) # audit: value types carried
#   SHIM_TRIMS=("B3 SetMissionIcon: adapter never calls; drags PixelMap")
#                                      # audit: one line per trim, must cite a
#                                      # boundary id (B1/B2/B3) + evidence
#
# Build inputs:
#   SHIM_DEPS=(utils hilog ipc)        # sibling shims: link -loh_kit_<d> AND
#                                      # nothing else — link order is the array
#                                      # order after the base five
#   SHIM_SRC_FILES=(<path> ...)        # individual TUs
#   SHIM_SRC_GLOBS=(<dir>/*.cpp ...)   # whole-dir source sets
#   SHIM_SRC_EXCLUDE=(basename ...)    # dropped from any glob, with a reason
#                                      # comment on the same line
#   SHIM_INC_DIRS=(<path> ...)         # -I one dir
#   SHIM_INC_TREES=(<path> ...)        # -I the dir AND each of its */ subdirs
#                                      # (OH headers cross-include bare-named
#                                      #  from sibling subdirs — 6.1 lesson)
#   SHIM_DEFINES=(-DFOO)               # module defines on top of the base set
#   SHIM_CXX_DEFINES=(-std=c++20)      # C++-only extras (not fed to .c TUs), e.g.
#                                      # a language standard above the base c++17
#   SHIM_EXCEPTIONS=1                  # 1 = build this module with
#                                      # -fexceptions (OH ability/want libs use
#                                      # try/catch); default 0. -fno-rtti is a
#                                      # hard rule and is never overridable.
#
# Path prefixes (resolved by shim_manifest_path):
#   (none)        -> this module's staging dir (mirrors the OH tree)
#   <mod>:<path>  -> src/framework/oh-kit/<mod>/pristine/<path>   (sibling shim
#                    exported headers; never that module's staging, so a
#                    sibling's patches cannot leak into this build)
#   adapter:<p>   -> $ADAPTER_ROOT/<p>                          (adapter code)
#   aosp:<p>      -> $SHIM_AOSP/<p>                             (AOSP tree)
#   staging:<p>   -> explicit form of the default
#
# The engine never reads ~/oh: staging comes from pristine + patches only
# (repo-sync-proof, CLAUDE.md 一键恢复规则).
# ============================================================================

# shim_manifest_path <spec> -> absolute path
shim_manifest_path() {
    local spec="$1"
    case "$spec" in
        adapter:*)  echo "$ADAPTER_ROOT/${spec#adapter:}" ;;
        aosp:*)     echo "$SHIM_AOSP/${spec#aosp:}" ;;
        staging:*)  echo "$_SHIM_STAGING/${spec#staging:}" ;;
        *:*)
            local mod="${spec%%:*}" rest="${spec#*:}"
            echo "$ADAPTER_ROOT/src/framework/oh-kit/$mod/pristine/$rest" ;;
        *)          echo "$_SHIM_STAGING/$spec" ;;
    esac
}

# shim_build_from_manifest <module_dir>
shim_build_from_manifest() {
    local mod_dir="$1"
    local manifest="$mod_dir/module.manifest"
    [ -f "$manifest" ] || { log_error "no module.manifest in $mod_dir"; return 1; }

    # --- reset every manifest variable so a stale value cannot leak in ---
    SHIM_NAME=""; SHIM_SA_ID=""; SHIM_TOKEN=""; SHIM_EXCEPTIONS=0
    SHIM_DEPS=(); SHIM_SRC_FILES=(); SHIM_SRC_GLOBS=(); SHIM_SRC_EXCLUDE=()
    SHIM_INC_DIRS=(); SHIM_INC_TREES=(); SHIM_DEFINES=(); SHIM_SKIA_COMPAT=0
    SHIM_OUTBOUND=(); SHIM_REVERSE=(); SHIM_VALUES=(); SHIM_TRIMS=()
    SHIM_EXTRA_LDLIBS=()   # optional: extra -L/-l for Bionic-world AOSP libs (e.g. libEGL/libGLESv2 for native_image)
    SHIM_CXX_DEFINES=()    # optional: C++-only flags (audio_framework needs -std=c++20 while carrying sonic.c)

    # shellcheck disable=SC1090
    source "$manifest"
    [ -n "$SHIM_NAME" ] || { log_error "$manifest: SHIM_NAME unset"; return 1; }

    local soname="liboh_kit_${SHIM_NAME}.so"
    local out_so="$SHIM_OUT/$soname"
    local objdir="$SHIM_OUT/obj-${SHIM_NAME}"
    _SHIM_STAGING="$SHIM_OUT/src-${SHIM_NAME}"

    for arg in "${SHIM_BUILD_ARGS[@]}"; do
        case "$arg" in
            --clean) rm -rf "$_SHIM_STAGING" "$objdir" "$out_so" ;;
        esac
    done
    mkdir -p "$SHIM_OUT" "$objdir"

    # --- sibling shim dependencies must already exist (§2.1.3 order) ---
    local d
    for d in "${SHIM_DEPS[@]}"; do
        [ -f "$SHIM_OUT/liboh_kit_$d.so" ] || {
            log_error "$SHIM_NAME: dependency liboh_kit_$d.so missing — build it first"; return 1; }
    done

    shim_stage_module "$mod_dir" "$_SHIM_STAGING" || return 1

    # skia m133 legacy path mapping (OH GN configs map these legacy paths;
    # replicated here because the shim build has no GN): OH
    # headers reference "include/third_party/skcms/skcms.h" relative to the
    # skia root while m133 ships skcms at modules/skcms/. Any module whose
    # header closure reaches skia declares SHIM_SKIA_COMPAT=1 and gets the
    # forwarding header + the skia include roots in staging.
    if [ "${SHIM_SKIA_COMPAT:-0}" = "1" ]; then
        mkdir -p "$_SHIM_STAGING/skia_compat/include/third_party/skcms"
        echo '#include "modules/skcms/skcms.h"' \
            > "$_SHIM_STAGING/skia_compat/include/third_party/skcms/skcms.h"
    fi

    # --- assemble the source set ---
    local -a srcs=()
    local f g bn skip x
    for f in "${SHIM_SRC_FILES[@]}"; do
        srcs+=("$(shim_manifest_path "$f")")
    done
    for g in "${SHIM_SRC_GLOBS[@]}"; do
        for f in $(shim_manifest_path "$g"); do
            [ -f "$f" ] || continue
            bn=$(basename "$f"); skip=0
            for x in "${SHIM_SRC_EXCLUDE[@]}"; do
                [ "$bn" = "$x" ] && { skip=1; break; }
            done
            [ "$skip" -eq 0 ] && srcs+=("$f")
        done
    done
    [ ${#srcs[@]} -gt 0 ] || { log_error "$SHIM_NAME: empty source set"; return 1; }

    # --- assemble include flags ---
    # ORDER MATTERS: the module's own header trees come FIRST. OH ships
    # same-named headers in different subsystems (e.g. window_manager
    # interfaces/innerkits/wm/window.h vs graphic_surface
    # interfaces/inner_api/surface/window.h); a cross-module -I listed earlier
    # silently shadows the module's own header and produces "undeclared
    # identifier" errors far from the real cause.
    local -a inc=()
    for f in "${SHIM_INC_TREES[@]}"; do
        local root0; root0=$(shim_manifest_path "$f")
        [ -d "$root0" ] && inc+=(-I"$root0")
        for d in "$root0"/*/; do
            [ -d "$d" ] && inc+=(-I"${d%/}")
        done
    done
    for f in "${SHIM_INC_DIRS[@]}"; do
        inc+=(-I"$(shim_manifest_path "$f")")
    done

    # --- flags: -fno-rtti is a hard rule; exceptions are per-module ---
    local -a cxxbase=()
    for f in "${SHIM_CXXFLAGS_BASE[@]}"; do
        if [ "$f" = "-fno-exceptions" ] && [ "${SHIM_EXCEPTIONS:-0}" = "1" ]; then
            cxxbase+=("-fexceptions")
        else
            cxxbase+=("$f")
        fi
    done
    local -a MF_CXXFLAGS=( "${cxxbase[@]}"          "${inc[@]}" "${SHIM_DEFINES[@]}" "${SHIM_CXX_DEFINES[@]}" )
    local -a MF_CFLAGS=(   "${SHIM_CFLAGS_BASE[@]}" "${inc[@]}" "${SHIM_DEFINES[@]}" )

    log_info "$SHIM_NAME: ${#srcs[@]} TUs, ${#inc[@]} include dirs, deps=[${SHIM_DEPS[*]}]"

    local s
    for s in "${srcs[@]}"; do
        case "$s" in
            *.cpp|*.cc) shim_compile_one "$s" "$objdir" MF_CXXFLAGS || return 1 ;;
            *)          shim_compile_one "$s" "$objdir" MF_CFLAGS   || return 1 ;;
        esac
    done

    # Purge stale objects: when a source is dropped from the manifest its .o
    # stays behind, and a wildcard link would still pull it in — the symbols of
    # a file we deliberately excluded then reappear in the product (and drag
    # their own undefined references). Keep only objects of the current set.
    local -A keep=()
    local base tag
    for s in "${srcs[@]}"; do
        base=$(basename "$s"); tag=$(echo "$s" | md5sum | cut -c1-8)
        keep["${base%.*}_$tag.o"]=1
    done
    local o
    for o in "$objdir"/*.o; do
        [ -e "$o" ] || continue
        if [ -z "${keep[$(basename "$o")]:-}" ]; then
            log_info "$SHIM_NAME: dropping stale object $(basename "$o")"
            rm -f "$o"
        fi
    done

    local -a linklibs=()
    for d in "${SHIM_DEPS[@]}"; do linklibs+=("-loh_kit_$d"); done

    shim_link_so "$soname" "$out_so" "$objdir" "${linklibs[@]}" "${SHIM_EXTRA_LDLIBS[@]}" || return 1
    shim_check_closure "$out_so" || return 1

    [ "${SHIM_MEASURE:-0}" = "1" ] && return 0
    log_ok "$soname: $(ls -l "$out_so" | awk '{print $5}') bytes, md5 $(md5sum "$out_so" | cut -c1-32)"
}

# shim_manifest_audit <module_dir> — print the declared interface face and the
# trim register. Used by the module章节 of the design doc and by review; keeps
# "what this shim claims to cover" answerable without reading the build script.
shim_manifest_audit() {
    local mod_dir="$1"
    # shellcheck disable=SC1090
    source "$mod_dir/module.manifest"
    echo "=== $SHIM_NAME (SA $SHIM_SA_ID, token $SHIM_TOKEN) ==="
    echo "outbound (${#SHIM_OUTBOUND[@]}): ${SHIM_OUTBOUND[*]}"
    echo "reverse  (${#SHIM_REVERSE[@]}): ${SHIM_REVERSE[*]}"
    echo "values   (${#SHIM_VALUES[@]}): ${SHIM_VALUES[*]}"
    echo "trims    (${#SHIM_TRIMS[@]}):"
    local t
    for t in "${SHIM_TRIMS[@]}"; do echo "  - $t"; done
}
