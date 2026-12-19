#!/bin/bash
# ============================================================================
# compile_apex_module.sh — unified "stub -> real APEX module" builder
# ============================================================================
# Builds real AOSP APEX/mainline framework modules as device DEX jars (Soong),
# replacing the adapter stub for those modules' classes. This is the unified
# stub->native pattern (doc/design/infra/build_and_deployment_design_v3.html):
#   1. resolve the module's production hiddenapi-encoded jar of its APEX
#      variant (find_encoded_jar.sh: the jar AOSP installs to
#      /apex/<apex>/javalib/) and Soong-build exactly that target; no Android.bp
#      change is needed.  The AOSP 14 era "apex_available += platform" patches
#      (build_patches/{external_conscrypt,modules_Bluetooth,modules_Connectivity,
#      modules_SdkExtensions}.patch and the MediaProvider one) were retired
#      2026-11-09 (R-068): every registered module is taken from its APEX
#      variant, so a platform variant was never used on the AOSP 17 tree.
#   2. fall back to the plain dex jar of <mod>.impl only when the graph has no
#      encoded variant for the module
#   3. stage the produced device DEX jar to out/aosp_fwk/<mod>.jar
# The staged jar is added to the device BCP as its own boot segment (each such
# module is a separate APEX bootclasspath jar in AOSP, e.g. framework-mediaprovider
# lives at /apex/com.android.mediaprovider/javalib/ — NOT part of framework.jar).
#
# Modules built this way are listed in APEX_MODULES below (embedded — a module
# migrates stub->native by: delete its stub .java from src/framework/aosp-stubs/mainline-stubs/
# + add its Soong module name to build/inner/aosp_native_modules.txt).
#
# Usage:
#   bash compile_apex_module.sh            # build all APEX_MODULES
#   bash compile_apex_module.sh <module>   # build a single module
# ============================================================================
# SOURCEABLE: everything above main() is declarations only, so another script
# can `source` this file to reach APEX_MODULES / apex_classpath() without
# triggering a build.  main() runs only when the file is executed directly
# (see the dispatch at the bottom).

# --- Native modules (stub -> real AOSP implementation). Embedded on purpose:
#     the list is build config, kept with the builder, not a separate file. ---
# Entry form: "<module>" or "<module>:<soong-target>".
#   - java_sdk_library modules wrap the real implementation in an inner
#     java_library, so the target to build is "<module>.impl" — that is the
#     default when no target is given.
#   - plain java_library modules have no ".impl" target; name it explicitly.
# 2026-07-31: the module list moved out of this array into the registry file
# inner/aosp_native_modules.txt.  It had been hard-coded here while
# compile_apex_stubs.sh and build_aosp_fwk.sh both told the reader the list lived
# in aosp_native_modules.txt — a file that did not exist.  That was a dangling
# reference AND a second source of truth; the registry now owns it, and each
# module keeps its rationale comment there.
#
# Entry syntax is unchanged (<module> or <module>:<impl>), so parsing below is
# untouched: strip comments, drop blanks, keep the first whitespace-delimited
# field.  Read once at source time because this file is also `source`d by other
# scripts that expect APEX_MODULES to be populated.
# 2026-08-05: registry lives one level up (build/inner/aosp_native_modules.txt,
# where the 2026-08-04 restructure put it) — this path used to point at
# inner/aosp_fwk/ and parsed an empty set, refusing every mainline jar rebuild.
_APEX_REGISTRY="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/aosp_native_modules.txt"
APEX_MODULES=()
if [ -f "$_APEX_REGISTRY" ]; then
    while IFS= read -r _line; do
        _line="${_line%%#*}"                    # strip trailing/whole-line comment
        # The registry also carries a [keep-stub] section (the reviewed
        # BCP-duplicate waivers read by check_bcp_stub_xor.sh).  Those lines are
        # "keep-stub <jar> <jar> <class>" and are NOT modules — skip them before
        # the whitespace squeeze below, which would otherwise glue the whole line
        # into one bogus module name.
        case "$_line" in keep-stub*|stand-in*) continue ;; esac   # [stand-in]: check_bcp_stub_xor.sh
        _line="$(echo "$_line" | tr -d '[:space:]')"
        [ -n "$_line" ] && APEX_MODULES+=("$_line")
    done < "$_APEX_REGISTRY"
fi
if [ ${#APEX_MODULES[@]} -eq 0 ]; then
    echo "[compile_apex_module][ERROR] no modules parsed from $_APEX_REGISTRY" >&2
    echo "[compile_apex_module][ERROR] the registry is the single source of truth — refusing to build an empty set" >&2
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# build/inner/aosp_fwk/ is three levels below the repo root.  The old "../.."
# resolved to build/, so a direct run staged jars into build/out/ (R-068).
ADAPTER_ROOT="${ADAPTER_ROOT:-$(cd "$SCRIPT_DIR/../../.." && pwd)}"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
LUNCH_TARGET="${LUNCH_TARGET:-oh_adapter-cp2a-userdebug}"
JOBS="${JOBS:-8}"
OUT_FWK="$ADAPTER_ROOT/out/aosp_fwk"

log()  { echo -e "[compile_apex_module] $*"; }
fail() { echo -e "[compile_apex_module][ERROR] $*" >&2; exit 1; }

# AOSP 17 java_sdk_library impls use the public module name as their stem.
# Prefer the complete jarjar class output, which the encoded build refreshes.
apex_class_jar() {
    local mod="$1" impl="$2" stage variant matches count encoded_target
    encoded_target=$(bash "$SCRIPT_DIR/find_encoded_jar.sh" "$AOSP_ROOT" "$mod") || return 1
    if [ -n "$encoded_target" ]; then
        bash "$SCRIPT_DIR/encoded_jar_tools.sh" class-jar "$AOSP_ROOT" "$encoded_target"
        return $?
    fi
    for stage in jarjar combined javac jarjar/turbine turbine-combined; do
      for variant in android_common 'android_common_apex[0-9]*'; do
        matches=$(find "$AOSP_ROOT/out/soong/.intermediates" -type f \
            -path "*/$impl/$variant/$stage/$mod.jar" 2>/dev/null | sort)
        count=$(printf '%s\n' "$matches" | grep -c . || true)
        [ "$count" -le 1 ] || { echo "ambiguous class jar for $impl: $matches" >&2; return 1; }
        if [ "$count" = 1 ]; then
            printf '%s\n' "$matches"
            return 0
        fi
      done
    done
    echo "no complete class jar for $impl (stem $mod); build the mainline group first" >&2
    return 1
}

# ---------------------------------------------------------------------------
# apex_classpath — javac -classpath entries for the SAME module list.
#
# Adapters that extend an AIDL interface owned by a mainline module (e.g.
# ConnectivityManagerAdapter extends android.net.IConnectivityManager.Stub)
# need that module on the compile classpath.  The staged out/aosp_fwk/<mod>.jar
# CANNOT be used for that: it is the device DEX jar (classes.dex only) and javac
# reads no .class from it.  The soong turbine-combined jar is the class jar --
# same tree, same target, one directory over from the dex jar the build loop
# picks up below.
#
# Sharing APEX_MODULES between the two is the point: a module that is compiled
# against but not deployed (or vice versa) fails at boot with
# NoClassDefFoundError instead of at build time.
# ---------------------------------------------------------------------------
apex_classpath() {
    local out=""
    local entry mod impl jar
    for entry in "${APEX_MODULES[@]}"; do
        mod="${entry%%:*}"
        if [ "$entry" = "$mod" ]; then impl="${mod}.impl"; else impl="${entry#*:}"; fi
        jar="$(apex_class_jar "$mod" "$impl")" || return 1
        out="${out:+$out:}$jar"
    done
    echo "$out"
}

main() {
    set -e
    MODULES=()
    if [ -n "${1:-}" ] && [[ "${1:-}" != --* ]]; then
        # Resolve the CLI name against APEX_MODULES so a bare "conscrypt" still picks
        # up the declared "conscrypt:conscrypt" target. Taking $1 verbatim would fall
        # back to the "<mod>.impl" default and fail with `unknown target conscrypt.impl`
        # — the declared config must win regardless of how the script is invoked.
        MODULES=()
        for _e in "${APEX_MODULES[@]}"; do
            [ "${_e%%:*}" = "$1" ] && MODULES=("$_e") && break
        done
        [ ${#MODULES[@]} -gt 0 ] || MODULES=("$1")
    else
        MODULES=("${APEX_MODULES[@]}")
    fi
    [ ${#MODULES[@]} -gt 0 ] || fail "no apex modules configured"
    [ -d "$AOSP_ROOT" ] || fail "AOSP_ROOT not found: $AOSP_ROOT"
    mkdir -p "$OUT_FWK"

    # Module Android.bp patches applied BEFORE building (idempotent: reverse-check
    # first).  Paths are ROOT-relative under src/aosp_patches/, applied with
    # `git apply -p1` from $AOSP_ROOT.  An explicit list, never a directory scan
    # (a scan once risked applying patches owned by other scripts, 2026-07-21).
    # Empty since 2026-11-09 (R-068): the only entry, the MediaProvider
    # "apex_available += platform" patch, was retired together with the four
    # build_patches of the same kind — every module comes from its APEX variant's
    # encoded jar (step 1 in the header), which needs no Android.bp change.
    APEX_MODULE_PATCHES=()
    for rel in "${APEX_MODULE_PATCHES[@]}"; do
        p="$ADAPTER_ROOT/src/aosp_patches/$rel"
        [ -f "$p" ] || fail "required patch missing: $rel"
        if ( cd "$AOSP_ROOT" && git apply --check --reverse -p1 "$p" ) 2>/dev/null; then
            : # already applied
        elif ( cd "$AOSP_ROOT" && git apply --check -p1 "$p" ) 2>/dev/null; then
            ( cd "$AOSP_ROOT" && git apply -p1 "$p" ) && log "applied apex_available patch: $rel"
        else
            fail "patch neither applies nor reverses (source drift): $rel"
        fi
    done

    # The AOSP 17 tree is complete. Build the upstream implementation targets;
    # Soong enforces their actual dependencies and APEX variants. The old checks
    # for partial-sync Cronet removal and platform-only availability do not apply.
    log "modules: ${MODULES[*]}  (lunch $LUNCH_TARGET)"
    for entry in "${MODULES[@]}"; do
        mod="${entry%%:*}"
        if [ "$entry" = "$mod" ]; then impl="${mod}.impl"; else impl="${entry#*:}"; fi
        encoded_target=$(bash "$SCRIPT_DIR/find_encoded_jar.sh" "$AOSP_ROOT" "$mod") \
            || fail "cannot resolve production encoded target for $mod"
        # APEX-only impl variants need not expose a Make phony named *.impl.
        # The exact encoded output builds their real implementation dependencies.
        if [ -n "$encoded_target" ]; then
            build_targets=("$encoded_target")
        else
            build_targets=("$impl")
        fi
        # zipalign (host tool, staging below) in the same Soong run (T177): without it the jar used to be staged
        # unaligned, so the same source gave different bytes depending on whether some earlier step had built it.
        build_targets+=(zipalign)
        log "=== $mod -> Soong build $impl ==="
        # Soong env: the shared definition (R-068); it also keeps the
        # partial-sync switches unset.
        ( source "$SCRIPT_DIR/../aosp_soong_env.sh" && aosp_soong_env && \
          cd "$AOSP_ROOT" && source build/envsetup.sh >/dev/null 2>&1 && \
          lunch "$LUNCH_TARGET" >/dev/null 2>&1 && \
          m "-j$JOBS" "${build_targets[@]}" ) \
          || fail "Soong build failed for $impl"

        if [ -n "$encoded_target" ]; then
            dexjar="$AOSP_ROOT/$encoded_target"
            [ -f "$dexjar" ] || fail "encoded target was not produced: $encoded_target"
            bash "$SCRIPT_DIR/encoded_jar_tools.sh" check-resources "$AOSP_ROOT" "$dexjar" \
                || fail "encoded resources differ from the Soong input for $mod"
        else
            dexjar="$(find "$AOSP_ROOT/out/soong/.intermediates" -type f \
                    -path "*/${impl}/android_common/dex/${mod}.jar" 2>/dev/null | sort)"
            log "WARNING: no encoded target in this graph for $mod; collecting plain dex"
        fi
        count=$(printf '%s\n' "$dexjar" | grep -c . || true)
        [ "$count" -le 1 ] || fail "ambiguous device dex jar for $impl: $dexjar"
        [ -n "$dexjar" ] || fail "no device dex jar found for $impl"
        unzip -l "$dexjar" 2>/dev/null | grep -q 'classes.dex' || fail "$dexjar has no classes.dex"

        dest="$OUT_FWK/${mod}.jar"
        # zipalign 4 on the way out.  Soong's dex jar stores classes.dex without
        # 4-byte alignment, and ART cannot mmap it directly then -- measured on
        # device 2026-09-08 for framework-bluetooth.jar:
        #   zygote: Can't mmap dex file .../framework-bluetooth.jar!classes.dex
        #           directly; please zipalign to 4 bytes. Falling back to
        #           extracting file.
        # The fallback works, so this is a startup cost (extract + copy on every
        # cold start of every process that loads the jar), not a failure -- but
        # these jars sit in the boot classpath, so every app pays it.
        # -p aligns uncompressed entries to page boundaries, -f overwrites.
        ZIPALIGN="$AOSP_ROOT/out/host/linux-x86/bin/zipalign"
        # Soong was asked for zipalign above, so its absence is a broken build, not a reason to stage a jar
        # whose bytes differ from an aligned run (T177; the old fallback staged it unaligned).
        [ -x "$ZIPALIGN" ] || fail "host zipalign missing at $ZIPALIGN although the Soong run asked for it"
        # Align into a temporary beside $dest and verify it; only a verified jar replaces $dest (T177: the
        # aligned output used to be written to $dest first, so a failed check left it there).
        tmp_dest="$OUT_FWK/.${mod}.staging.$$.jar"
        rm -f "$tmp_dest"
        "$ZIPALIGN" -f -p 4 "$dexjar" "$tmp_dest" 2>/dev/null \
            || { rm -f "$tmp_dest"; fail "zipalign failed for $mod"; }
        "$ZIPALIGN" -c 4 "$tmp_dest" >/dev/null 2>&1 \
            || { rm -f "$tmp_dest"; fail "$mod: the aligned jar failed zipalign verification"; }
        # never into a directory (mv would nest the jar inside it and "succeed") and never over a symlink, live
        # or dangling (mv would replace the link, not the file it names); check what landed
        if [ -L "$dest" ] || { [ -e "$dest" ] && [ ! -f "$dest" ]; }; then
            rm -f "$tmp_dest"; fail "$dest is a symlink or not a regular file; not publishing over it"
        fi
        tmp_sha=$(sha256sum < "$tmp_dest")
        mv -f "$tmp_dest" "$dest"
        [ ! -L "$dest" ] && [ -f "$dest" ] && [ "$(sha256sum < "$dest")" = "$tmp_sha" ] \
            || fail "$dest is not the verified jar after publishing"
        log "staged (zipaligned 4): $dest"
        log "staged: $dest ($(stat -c%s "$dest") bytes)"
    done
    log "done: ${#MODULES[@]} module(s) -> $OUT_FWK"
}

# Execute only when run directly; a `source` from another builder gets the
# declarations and apex_classpath() without side effects.
if [ "${BASH_SOURCE[0]}" = "${0}" ]; then
    main "$@"
fi
