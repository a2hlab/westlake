#!/bin/bash
# ============================================================================
# shim_env.sh — common toolchain environment for ALL compile_oh_kit_*.sh
# (Direction 2 / Bionic. First delivered with stage 5.1 c_utils.)
#
# Not an entry point: source it from a compile_oh_kit_<module>.sh AFTER that
# script sourced build/config.sh. Provides:
#   - AOSP prebuilts clang + assembled Bionic sysroot flags
#     ("AOSP clang + Bionic sysroot" per app_fwk_bionic_design_v3 rule 1.
#      This is an unpacked equivalent of an NDK: same clang family, same
#      bionic headers, and it links against the ACTUAL deployed Bionic libs
#      in out/aosp_lib/bionic/.)
#   - shim_stage_module   : pristine md5 verify -> staging copy -> apply patches
#   - shim_compile_one    : compile one TU (flattened obj name, mtime + flag-fingerprint skip)
#   - shim_link_so        : link a liboh_kit_*.so against the Bionic world
#   - shim_check_closure  : DT_NEEDED whitelist + UND report (ship gate)
#   - record mode         : SHIM_RECORD=<file> + SHIM_RECORD_OUT=<sandbox> make
#                           the three functions above log their inputs instead
#                           of building (oh_kit_graph_audit.sh); default off
#
# Hard rules enforced here (design §6.2 / oh_interface_bionic_impl_design_v3):
#   - -fno-rtti for every shim TU (OH inner classes: vtable without typeinfo)
#   - C++ runtime = the deployed AOSP libc++.so (never OH libc++, never NDK
#     libc++_shared) -> DT_NEEDED must say "libc++.so"
#   - link with --no-undefined: symbol closure is proven at link time
#   - oh_shim_bionic_compat.h force-included into every TU (fdsan/getprocpid)
# ============================================================================

[ -n "$ADAPTER_ROOT" ] || { echo "shim_env.sh: source build/config.sh first"; return 1 2>/dev/null || exit 1; }

SHIM_AOSP="${AOSP_ROOT:-$HOME/aosp}"

# --- clang: the exact version Soong used for this product (release flag
#     RELEASE_BUILD_CLANG_VERSION), so oh-kit objects come from the same
#     compiler as the Bionic / libc++ / crt they link against.  No "newest
#     directory" fallback: a missing or unreadable flag is a hard error. ---
SHIM_SOONG_VARS="$SHIM_AOSP/out/soong/soong.oh_adapter.variables"
[ -f "$SHIM_SOONG_VARS" ] || { log_error "shim_env: $SHIM_SOONG_VARS missing (run build_aosp_lib.sh --group=bionic first)"; exit 1; }
SHIM_CLANG_VER=$(sed -n 's/.*"RELEASE_BUILD_CLANG_VERSION": *"\(clang-[^"]*\)".*/\1/p' "$SHIM_SOONG_VARS" | head -1)
[ -n "$SHIM_CLANG_VER" ] || { log_error "shim_env: RELEASE_BUILD_CLANG_VERSION not found in $SHIM_SOONG_VARS"; exit 1; }
SHIM_CLANGBIN="$SHIM_AOSP/prebuilts/clang/host/linux-x86/$SHIM_CLANG_VER/bin"
[ -x "$SHIM_CLANGBIN/clang" ] || { log_error "shim_env: $SHIM_CLANGBIN/clang is not executable"; exit 1; }
log_info "shim_env: clang $SHIM_CLANG_VER (Soong release flag)"
SHIM_CC="$SHIM_CLANGBIN/clang"
SHIM_CXX="$SHIM_CLANGBIN/clang++"
SHIM_STRIP="$SHIM_CLANGBIN/llvm-strip"
SHIM_READELF="$SHIM_CLANGBIN/llvm-readelf"
SHIM_NM="$SHIM_CLANGBIN/llvm-nm"

# --- target & Bionic world ---
SHIM_TRIPLE="aarch64-linux-android37"         # API 37 = device AOSP 17 runtime (Platform_sdk_version)
SHIM_OUT="$ADAPTER_ROOT/out/oh-kit"
# Record mode (oh_kit_graph_audit.sh, default off): with SHIM_RECORD=<file>,
# shim_compile_one and shim_link_so append their exact inputs to <file> and
# return without compiling or linking, and shim_check_closure is a no-op.  A
# module script run this way writes only below SHIM_RECORD_OUT (staging, obj
# dirs), which must be a sandbox other than the production out/oh-kit.
if [ -n "${SHIM_RECORD:-}" ]; then
    _shim_rec_out=$(cd "${SHIM_RECORD_OUT:-/nonexistent}" 2>/dev/null && pwd -P)
    _shim_prod_out=$(cd "$SHIM_OUT" 2>/dev/null && pwd -P)
    if [ -z "$_shim_rec_out" ] || [ "$_shim_rec_out" = "$_shim_prod_out" ]; then
        log_error "shim_env: SHIM_RECORD needs SHIM_RECORD_OUT = an existing sandbox dir other than $SHIM_OUT"
        exit 1
    fi
    SHIM_OUT="$_shim_rec_out"
    log_info "shim_env: RECORD mode -> $SHIM_RECORD (sandbox $SHIM_OUT)"
fi
SHIM_BIONIC_LIBS="$ADAPTER_ROOT/out/aosp_lib/bionic"   # deployed linker/libc/libm/libdl/libc++
SHIM_COMMON_INC="$ADAPTER_ROOT/src/framework/oh-kit/common/include"
SHIM_COMMON_SRC="$ADAPTER_ROOT/src/framework/oh-kit/common/src"

for f in libc.so libm.so libdl.so libc++.so; do
    [ -f "$SHIM_BIONIC_LIBS/$f" ] || { log_error "shim_env: missing $SHIM_BIONIC_LIBS/$f (run build_aosp_lib.sh --group=bionic first)"; exit 1; }
done

# --- crt objects for shared libs (from the Soong bionic build) ---
SHIM_CRTBEGIN=$(ls "$SHIM_AOSP"/out/soong/.intermediates/bionic/libc/crtbegin_so/android_arm64_armv8-a*/crtbegin_so.o 2>/dev/null | head -1)
SHIM_CRTEND=$(ls "$SHIM_AOSP"/out/soong/.intermediates/bionic/libc/crtend_so/android_arm64_armv8-a*/crtend_so.o 2>/dev/null | head -1)
[ -n "$SHIM_CRTBEGIN" ] && [ -n "$SHIM_CRTEND" ] || { log_error "shim_env: arm64 crtbegin_so.o/crtend_so.o not found under $SHIM_AOSP/out/soong"; exit 1; }

# --- compiler-rt builtins + unwinder (arm64) ---
# The unwinder path is pinned: a pattern search finds two aarch64 libunwind.a
# under the Soong-selected clang (runtimes_ndk_cxx/aarch64 and aarch64-unknown-linux-musl),
# and the musl one must never reach a Bionic link.  UNVERIFIED (2026-11-02):
# that runtimes_ndk_cxx/aarch64 is the unwinder Soong itself links into arm64
# platform libraries -- confirm against the Soong link line once an arm64 app is linked end to end.
SHIM_BUILTINS=$(find "$(dirname "$SHIM_CLANGBIN")/lib" -name 'libclang_rt.builtins-aarch64-android.a' 2>/dev/null | head -1)
SHIM_UNWIND="$(dirname "$SHIM_CLANGBIN")/runtimes_ndk_cxx/aarch64/libunwind.a"
[ -n "$SHIM_BUILTINS" ] || { log_error "shim_env: libclang_rt.builtins-aarch64-android.a not found"; exit 1; }
[ -f "$SHIM_UNWIND" ] || { log_error "shim_env: $SHIM_UNWIND not found"; exit 1; }

# --- assembled Bionic sysroot (headers straight from the AOSP tree) ---
SHIM_SYSINC=(
    -isystem "$SHIM_AOSP/bionic/libc/include"
    -isystem "$SHIM_AOSP/bionic/libc/kernel/uapi"
    -isystem "$SHIM_AOSP/bionic/libc/kernel/uapi/asm-arm64"
    -isystem "$SHIM_AOSP/bionic/libc/kernel/android/uapi"
)
# libc++ headers = exactly what Soong exports for the device "libc++" module on
# AOSP 17: the clang prebuilt's libc++ (prebuilts/clang/host/linux-x86/soong/*.go
# androidLibcxxHeaderDirs(ctx, "platform", arch)): the target-specific
# __config_site dir FIRST, then the generic include/c++/v1 (cxxabi.h lives there
# too).  2026-11-04: was external/libcxx + external/libcxxabi, a stale LLVM 8
# copy (_LIBCPP_VERSION 8000) left in the AOSP 17 tree -- headers then did not
# match the LLVM 22 libc++.so every oh-kit library links against.
SHIM_CXXINC=(
    -isystem "$(dirname "$SHIM_CLANGBIN")/android_libc++/platform/aarch64/include/c++/v1"
    -isystem "$(dirname "$SHIM_CLANGBIN")/include/c++/v1"
)
for _d in "$(dirname "$SHIM_CLANGBIN")/android_libc++/platform/aarch64/include/c++/v1/__config_site" \
          "$(dirname "$SHIM_CLANGBIN")/include/c++/v1/cxxabi.h"; do
    [ -f "$_d" ] || { log_error "shim_env: libc++ header $_d not found"; exit 1; }
done

# Mirrors AOSP 17 arm64_device.go for the product's DeviceArchVariant armv8-a
# (no branchprot feature -> no -mbranch-protection): -march=armv8-a plus the
# LP64 -fstack-clash-protection.  x18 is reserved by the android target itself.
SHIM_ARCHFLAGS=(--target="$SHIM_TRIPLE" -march=armv8-a -fstack-clash-protection)
# arm64_device.go Arm64Ldflags; max-page-size = the product's
# DeviceMaxPageSizeSupported (16384, out/soong/soong.oh_adapter.variables).
SHIM_ARCH_LDFLAGS=(-Wl,-z,separate-code -Wl,-z,separate-loadable-segments -Wl,-z,max-page-size=16384)

# OH-source defines: the base set OH sources require; module scripts append.
SHIM_DEFINES=(-DOHOS_PLATFORM -DCONFIG_STANDARD_SYSTEM)

SHIM_CFLAGS_BASE=(
    "${SHIM_ARCHFLAGS[@]}"
    -fPIC -Os -ffunction-sections -fdata-sections
    -w
    -nostdlibinc
    -include "$SHIM_COMMON_INC/oh_shim_bionic_compat.h"
    -I"$SHIM_COMMON_INC"
    "${SHIM_DEFINES[@]}"
)
# C++: libc++ headers must precede bionic headers; -fno-rtti is a hard rule.
SHIM_CXXFLAGS_BASE=(
    "${SHIM_ARCHFLAGS[@]}"
    -std=c++17 -fno-rtti -fno-exceptions
    -fPIC -Os -ffunction-sections -fdata-sections
    -w -Wno-c++11-narrowing
    -nostdlibinc
    "${SHIM_CXXINC[@]}"
    -include "$SHIM_COMMON_INC/oh_shim_bionic_compat.h"
    -I"$SHIM_COMMON_INC"
    "${SHIM_DEFINES[@]}"
)
SHIM_CFLAGS_BASE+=("${SHIM_SYSINC[@]}")
SHIM_CXXFLAGS_BASE+=("${SHIM_SYSINC[@]}")

# ----------------------------------------------------------------------------
# shim_stage_module <module_dir> <staging_dir>
#   1) verify pristine/ against origin.txt md5 baseline (tamper check)
#   2) fresh-copy pristine/ -> staging/ (idempotent: full re-copy each run)
#   3) apply patches/*.patch (sorted) with patch -p1 onto the staging copy
# ----------------------------------------------------------------------------
shim_stage_module() {
    local mod_dir="$1" staging="$2"
    [ -d "$mod_dir/pristine" ] || { log_error "no pristine/ in $mod_dir"; return 1; }
    [ -f "$mod_dir/origin.txt" ] || { log_error "no origin.txt in $mod_dir"; return 1; }

    log_info "shim: verifying pristine baseline ($mod_dir)"
    ( cd "$mod_dir/pristine" && grep -v '^#' "$mod_dir/origin.txt" | md5sum -c --quiet - ) \
        || { log_error "pristine/ deviates from origin.txt — pristine must never be edited (fix via patches/)"; return 1; }

    log_info "shim: staging -> $staging"
    rm -rf "$staging"
    mkdir -p "$staging"
    cp -a "$mod_dir/pristine/." "$staging/"
    # 2026-08-17: strip OH component descriptors from the staging.  oh-kit is
    # compiled by clang directly (never through GN), so these are dead weight —
    # but the staging lives under out/oh-kit/, inside the "adapter" subsystem path
    # (~/oh/adapter -> ~/adapter symlink), and OH's full gn-gen LOAD phase
    # recursively scans that path for bundle.json/ohos.build.  A pristine copy
    # (e.g. graphic_surface/bundle.json) declares its ORIGINAL subsystem name
    # while sitting under the adapter path -> "subsystem name config incorrect"
    # -> gn gen fails -> build_ohos_service.sh masks it as a benign deps_guard
    # failure and copies the STALE service .so (libwms never truly rebuilt).
    find "$staging" \( -name bundle.json -o -name ohos.build \) -delete || return $?

    if compgen -G "$mod_dir/patches/*.patch" >/dev/null; then
        local p
        for p in $(ls "$mod_dir"/patches/*.patch | sort); do
            log_info "shim: apply $(basename "$p")"
            patch -p1 -d "$staging" --no-backup-if-mismatch < "$p" \
                || { log_error "patch failed: $p"; return 1; }
        done
    fi
}

# ----------------------------------------------------------------------------
# SHIM_COMPILED_OBJS 鈥?every object shim_compile_one produced or validated in
# THIS process (non-measure mode).  The link step takes its object list from
# here instead of globbing the obj dir: an obj dir keeps objects of sources
# that were dropped, renamed or retired, and a glob link silently revives them
# (report section 12: un-staged module still linked; 2026-09-14: deleted stub
# source came back as T symbols; 2026-11-05: seven ARM32 leftovers broke the
# aarch64 bridge link).  Not reset if this file is sourced twice.
# ----------------------------------------------------------------------------
[ -n "${SHIM_COMPILED_OBJS+x}" ] || SHIM_COMPILED_OBJS=()

# ----------------------------------------------------------------------------
# shim_compile_one <src> <objdir> <cflags-array-name>
#   Flattened object name = <base>_<md5(path) first 8>.o, so same-named
#   sources from different directories never collide in one obj dir.
#   Skips recompile only when ALL hold: the object is newer than the source,
#   its sidecar <obj>.fp equals the current build fingerprint
#   md5(compiler path + full flag array), AND no file listed in its depfile
#   <obj>.d (clang -MD: every header the TU actually included) is newer than
#   the object or gone (shim_obj_deps_fresh).  The compiler path carries
#   $SHIM_CLANG_VER and the flags carry --target/-march/-D/-I, so a toolchain,
#   triple or flag change invalidates the object (2026-11-04: mtime alone
#   reused arm32 objects after the aarch64 switch, and clang-r596125 objects
#   after the r584948 pin).  The .fp is removed before compiling and written
#   only after success, so a failed compile always recompiles next time.
#   Sidecars are *.o.fp / *.o.d and never match the "$objdir"/*.o glob of
#   shim_objs_for.  -MD -MF is added outside the flag array, so it does not
#   change the fingerprint.  A missing depfile counts as stale (objects built
#   before 2026-11-13 recompile once).  2026-11-13: header changes used to be
#   ignored (a changed signature in oh_scene_session_client.h left
#   window_session_adapter.o stale and the bridge link failed); a layout-only
#   header change would not even have failed the link.
#
# Measure mode (SHIM_MEASURE=1) — include-closure convergence in ONE run:
#   clang stops at the FIRST missing header, so manual iteration exposes one
#   gap per build (the 6.1 lesson: 20 rounds for one include chain). In
#   measure mode a failing TU loops in place: grab the missing header from
#   stderr -> locate it in the READ-ONLY ~/oh tree (source first, then
#   out/<product>/gen for idl_tool-generated headers, tagged GEN-IDL) ->
#   append -I -> retry, up to 50 headers per TU. Failures never abort the
#   pass, so one run measures EVERY TU. Outputs (under $SHIM_OUT):
#     measure-<mod>.inc  accumulated extra include dirs (one per line)
#     measure-<mod>.map  "<header> -> <dir>" resolution log (+GEN-IDL tags)
#     measure-<mod>.bad  unresolved headers / non-header compile errors
#   Objects go to <objdir>-measure so the production cache never contains
#   objects built with -I flags the production script does not carry.
#   ~/oh stays untouched (read-only find) — production builds remain
#   pristine-only; the .map output is the shopping list for pristine fetches.
# ----------------------------------------------------------------------------
# shim_obj_deps_fresh <obj> : 0 when the depfile <obj>.d exists and none of the
# files it lists is newer than <obj> or missing; 1 for a cache miss and
# 2 if dependency discovery fails.
shim_obj_deps_fresh() {
    local obj="$1" dep="$1.d"
    [ -f "$dep" ] || return 1
    local -a deps=()
    # Make-rule syntax: "<obj>: a.cpp b.h \" ... ; drop the target, the
    # continuation backslashes and empty words.  Paths never contain spaces
    # in this tree (clang would escape them as "\ ").
    local deps_text newer
    deps_text=$(set -o pipefail
        sed -e '1s/^[^:]*:[[:space:]]*//' "$dep" |
            tr -s ' \t' '\n' | sed -e '/^$/d' -e '/^\\$/d'
    ) || { log_error "Could not read dependencies from $dep"; return 2; }
    [ -n "$deps_text" ] || return 1
    mapfile -t deps <<< "$deps_text"
    local d
    for d in "${deps[@]}"; do
        [ -e "$d" ] || return 1
    done
    # One find for the whole list: any dependency newer than the object.
    newer=$(find "${deps[@]}" -maxdepth 0 -newer "$obj" -print -quit) || {
        log_error "Could not check dependency timestamps for $obj"
        return 2
    }
    [ -z "$newer" ]
}

shim_compile_one() {
    local src="$1" objdir="$2" flags_name="$3"
    local -n _flags="$flags_name"
    local base tag obj tool
    base=$(basename "$src"); tag=$(echo "$src" | md5sum | cut -c1-8)
    case "$src" in
        *.cpp|*.cc) tool="$SHIM_CXX" ;;
        *)          tool="$SHIM_CC" ;;
    esac

    if [ -n "${SHIM_RECORD:-}" ]; then
        # record mode: C <tab> compiler <tab> source <tab> flags joined by 0x1f
        local IFS=$'\x1f'
        printf 'C\t%s\t%s\t%s\n' "$tool" "$src" "${_flags[*]}" >> "$SHIM_RECORD"
        return 0
    fi

    if [ "${SHIM_MEASURE:-0}" != "1" ]; then
        obj="$objdir/${base%.*}_$tag.o"
        local fp; fp=$(printf '%s\n' "$tool" "${_flags[@]}" | md5sum | cut -c1-32)
        if [ "$obj" -nt "$src" ] && [ "$(cat "$obj.fp" 2>/dev/null)" = "$fp" ]; then
            local freshness_rc=0
            shim_obj_deps_fresh "$obj" || freshness_rc=$?
            case "$freshness_rc" in
                0) SHIM_COMPILED_OBJS+=("$obj"); return 0 ;;
                1) ;; # Recompile on a cache miss.
                *) return "$freshness_rc" ;;
            esac
        fi
        echo "CC $base"
        rm -f "$obj.fp" "$obj.d" "$obj.d.tmp"
        "$tool" "${_flags[@]}" -MD -MF "$obj.d.tmp" -c "$src" -o "$obj" || return $?
        mv -f "$obj.d.tmp" "$obj.d"
        echo "$fp" > "$obj.fp"
        SHIM_COMPILED_OBJS+=("$obj")
        return 0
    fi

    # ---- measure mode ----
    local mod_tag; mod_tag=$(basename "$objdir"); mod_tag="${mod_tag#obj-}"
    local mdir="${objdir}-measure"
    local finc="$SHIM_OUT/measure-$mod_tag.inc"
    local fmap="$SHIM_OUT/measure-$mod_tag.map"
    local fbad="$SHIM_OUT/measure-$mod_tag.bad"
    mkdir -p "$mdir"; touch "$finc" "$fmap" "$fbad"
    obj="$mdir/${base%.*}_$tag.o"
    if [ "$obj" -nt "$src" ]; then return 0; fi

    local extra=() d err missing cand
    while IFS= read -r d; do [ -n "$d" ] && extra+=(-I"$d"); done < "$finc"

    local attempt=0
    while [ $attempt -lt 50 ]; do
        attempt=$((attempt+1))
        if err=$("$tool" "${_flags[@]}" "${extra[@]}" -c "$src" -o "$obj" 2>&1); then
            echo "OK  $base"
            return 0
        fi
        missing=$(echo "$err" | grep -o "fatal error: '[^']*' file not found" | head -1 | sed "s/fatal error: '//;s/' file not found//")
        if [ -z "$missing" ]; then
            {
                echo "== NON-HEADER FAILURE: $src"
                echo "$err" | head -8
            } >> "$fbad"
            echo "ERR $base (non-header, logged)"
            return 0
        fi
        # already mapped in a parallel TU this run?
        cand=""
        if [ "$missing" != "$(basename "$missing")" ]; then
            # dir-qualified include (e.g. json/json.h): match full subpath
            cand=$(find "$OH_ROOT/foundation" "$OH_ROOT/base" "$OH_ROOT/commonlibrary" "$OH_ROOT/third_party" -path "*/$missing" 2>/dev/null | grep -vE "/test/|/tests/|/unittest/|/mock/|/previewer/|/out/|googletest|googlemock" | head -1)
            [ -n "$cand" ] && cand="${cand%/$missing}"
        else
            cand=$(find "$OH_ROOT/foundation" "$OH_ROOT/base" "$OH_ROOT/commonlibrary" "$OH_ROOT/third_party" -name "$missing" 2>/dev/null | grep -vE "/test/|/tests/|/unittest/|/mock/|/previewer/|googletest|googlemock" | head -1)
            [ -n "$cand" ] && cand=$(dirname "$cand")
        fi
        if [ -z "$cand" ]; then
            # idl_tool-generated headers live only in the build gen dir
            cand=$(find "$OH_ROOT/out/$OH_PRODUCT_NAME/gen" -name "$(basename "$missing")" 2>/dev/null | head -1)
            if [ -n "$cand" ]; then
                cand=$(dirname "$cand")
                echo "$missing -> $cand   [GEN-IDL]" >> "$fmap"
                echo "$cand" >> "$finc"; extra+=(-I"$cand")
                continue
            fi
            echo "UNRESOLVED: $missing (wanted by $src)" >> "$fbad"
            echo "ERR $base (unresolved header $missing, logged)"
            return 0
        fi
        echo "$missing -> $cand" >> "$fmap"
        echo "$cand" >> "$finc"
        extra+=(-I"$cand")
    done
    echo "LOOP-LIMIT: $src exceeded 50 header fixes" >> "$fbad"
    return 0
}

# ----------------------------------------------------------------------------
# shim_objs_for <objdir> <out-array-name>
#   Objects of <objdir> that shim_compile_one built or validated in this
#   process, in "$objdir"/*.o glob order (same order the old glob link used,
#   so an unchanged source set links byte-identically).  Any other *.o found
#   in the dir is reported and NOT linked (left in place).  An empty result is
#   an error: nothing of the current source set would be linked.
# ----------------------------------------------------------------------------
shim_objs_for() {
    local objdir="${1%/}"
    local -n _objs_out="$2"
    _objs_out=()
    local -A _objs_cur=()
    local o
    for o in "${SHIM_COMPILED_OBJS[@]}"; do
        [ "$(dirname "$o")" = "$objdir" ] && _objs_cur["$(basename "$o")"]=1
    done
    for o in "$objdir"/*.o; do
        [ -e "$o" ] || continue
        if [ -n "${_objs_cur[$(basename "$o")]:-}" ]; then
            _objs_out+=("$o")
        else
            log_warn "shim: $(basename "$objdir")/$(basename "$o") is not from the current source set - not linked"
        fi
    done
    if [ "${#_objs_out[@]}" -eq 0 ]; then
        log_error "shim: no object of the current source set in $objdir"
        return 1
    fi
}

# ----------------------------------------------------------------------------
# shim_link_so <soname> <output.so> <objdir> [extra -l / -L / .a args...]
#   -nostdlib + explicit crt/libs so the ONLY libc world in sight is the
#   deployed Bionic set. --no-undefined makes closure a link-time proof.
# ----------------------------------------------------------------------------
shim_link_so() {
    local soname="$1" out="$2" objdir="$3"; shift 3
    if [ "${SHIM_MEASURE:-0}" = "1" ]; then
        log_info "shim: MEASURE mode — link of $soname skipped (see $SHIM_OUT/measure-*.{map,bad})"
        return 0
    fi
    if [ -n "${SHIM_RECORD:-}" ]; then
        # record mode: L <tab> soname <tab> objdir <tab> extra link args joined by 0x1f
        local IFS=$'\x1f'
        printf 'L\t%s\t%s\t%s\n' "$soname" "$objdir" "$*" >> "$SHIM_RECORD"
        return 0
    fi
    local -a _link_objs=()
    shim_objs_for "$objdir" _link_objs || return 1
    log_info "shim: link $soname (${#_link_objs[@]} objects)"
    "$SHIM_CXX" "${SHIM_ARCHFLAGS[@]}" "${SHIM_ARCH_LDFLAGS[@]}" -shared -nostdlib \
        -Wl,-soname,"$soname" \
        -Wl,--no-undefined -Wl,-z,defs \
        -Wl,--gc-sections -Wl,--hash-style=both \
        -Wl,--exclude-libs,libclang_rt.builtins-aarch64-android.a \
        -Wl,--exclude-libs,libunwind.a \
        "$SHIM_CRTBEGIN" \
        "${_link_objs[@]}" \
        "$@" \
        -L"$SHIM_BIONIC_LIBS" -L"$SHIM_OUT" \
        -lc -lm -ldl -lc++ \
        "$SHIM_BUILTINS" ${SHIM_UNWIND:+"$SHIM_UNWIND"} \
        "$SHIM_CRTEND" \
        -o "$out" || return $?
    "$SHIM_STRIP" --strip-unneeded "$out"
}

# ----------------------------------------------------------------------------
# shim_check_closure <so>
#   Ship gate (oh_interface_bionic_impl_design_v3):
#     - every DT_NEEDED must be a Bionic system lib or a liboh_kit_* sibling
#     - any *.z.so in DT_NEEDED = FAIL
#   (--no-undefined already proved UND resolution at link time.)
# ----------------------------------------------------------------------------
shim_check_closure() {
    local so="$1" bad=0 n
    if [ "${SHIM_MEASURE:-0}" = "1" ] || [ -n "${SHIM_RECORD:-}" ]; then
        return 0
    fi
    log_info "shim: closure check $(basename "$so")"
    local needed
    needed=$(set -o pipefail; "$SHIM_READELF" -d "$so" | awk '/NEEDED/{gsub(/[\[\]]/,"",$NF); print $NF}') || return $?
    for n in $needed; do
        case "$n" in
            # libipc_single.z.so (2026-11-10): the ONE OH name admitted, and only
            # while the oh-kit IPC port really carries it as DT_SONAME.  The Mali
            # blob has a verneed on libipc_single.z.so and bionic resolves verneed
            # by soname, so compile_oh_kit_ipc.sh gives the port that soname and
            # every consumer relinked against it records this DT_NEEDED.  The deploy
            # scripts (P10) place /system/android/lib64/oh-kit/libipc_single.z.so ->
            # liboh_kit_ipc.so, and the Bionic default namespace never searches
            # /system/lib64, so OH's musl library of the same name is unreachable.
            libipc_single.z.so)
                _ipc_soname=$(set -o pipefail; "$SHIM_READELF" -d "$SHIM_OUT/liboh_kit_ipc.so" | awk '/SONAME/{gsub(/[\[\]]/,"",$NF); print $NF}') || return $?
                if [ "$_ipc_soname" != "libipc_single.z.so" ]; then
                    log_error "closure: DT_NEEDED 'libipc_single.z.so' but out/oh-kit/liboh_kit_ipc.so has SONAME '${_ipc_soname:-<none>}'"; bad=1
                fi ;;
            libc.so|libm.so|libdl.so|libc++.so) ;;
            liboh_kit_*.so) ;;
            # AOSP Bionic-built system libs are legitimate DT_NEEDED: the rule
            # this gate enforces is "no musl .z.so", not "nothing outside the
            # Bionic four".  liboh_kit_appsec links AOSP libselinux (kernel
            # SELinux interface is common to both systems, so the AOSP build is
            # used directly instead of porting a second copy); liboh_kit_appsec
            # also links liblog, which on this system IS the hilog write end --
            # it is the impersonated AOSP liblog (design section 5.1), so routing
            # shim logs through it keeps the process at ONE hilogd socket.
            libselinux.so|liblog.so) ;;
            # libEGL / libGLESv2 are the AOSP wrappers over the Mali glue in the
            # Bionic world and are public.libraries.txt entries; liboh_kit_native_image
            # links them for OH_NativeImage's EGLImage binding
            # (graphics_rendering_design_v3.html 第 7 章 ch7).
            libEGL.so|libGLESv2.so) ;;
            *) log_error "closure: forbidden DT_NEEDED '$n' in $(basename "$so")"; bad=1 ;;
        esac
    done
    echo "DT_NEEDED: $needed"
    [ "$bad" -eq 0 ] || return 1
    log_ok "closure OK: $(basename "$so")"
}

# ----------------------------------------------------------------------------
# Declarative module engine (design §2.1.2). Module scripts written against a
# module.manifest call shim_build_from_manifest instead of hand-maintaining
# source/include arrays.
# ----------------------------------------------------------------------------
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/shim_manifest.sh"
