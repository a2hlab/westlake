#!/bin/bash
# ============================================================================
# restore_after_sync.sh — Single-Command Recovery Orchestrator
# ============================================================================
#
# Purpose: After a fresh `repo sync` of AOSP (~/aosp/) and/or OpenHarmony
# (~/oh/), this single script restores every modification needed to reach
# the last known-good buildable state. It is the canonical implementation
# of CLAUDE.md "一键恢复规则 (Single-Command Recovery Rule)".
#
# Step ids follow build/README.txt "NUMBERING RULES" (P<phase>.<step>,
# consecutive, renumbered when a step is inserted; 2026-11-09 renumbering of
# the former A*/B*/C*/G* ids).
#
# What it does (in order):
#   P0  Pre-flight (arguments, banner, source roots)
#   P1  AOSP source restoration
#     P1.1  Install custom product (device/adapter/oh_adapter)
#     P1.2  AOSP build-tree setup (setup_aosp_build_tree.sh)
#     P1.3  AOSP single-file patches (apply_aosp_singlefile_patches)
#     P1.4  L5 reflection patches (apply_aosp_fwk_patches)
#     P1.5  zygote-x patches (apply_zygote_x_patches)
#     P1.6  Sync PackageManagerAdapter.java into the AOSP tree
#     P1.7  Core AOSP native stack present? (art / core groups)
#     P1.8  Fetch AOSP projects missing from the partial sync
#     P1.9  Graphics (minikin) stack present?
#     P1.10 WebView provider APK source (external/chromium-webview, arm64)
#     P1.11 ART patches (apply_aosp_art_patches)
#     P1.12 Bionic-world runtime patches (impersonating liblog, linker config path)
#   P2  OH source restoration
#     P2.1  build.sh guard patch
#     P2.2  OH patches (inner/apply_ohos_patches.sh — the single OH patch path)
#     P2.3  gn regeneration unblocker (component_compilation_whitelist.json link)
#     P2.4  Leftover $OH_ROOT/adapter symlink report
#   P3  oh-kit pristine baseline tamper check
#   P4  Mali GPU integration
#     P4.1  src/framework/gpu-mali/data integrity (measured blob census)
#     P4.2  EGL Loader.cpp patch landed (applied by P1.3)
#     P4.3  Mali island link manifest (inner/gpu/stage_mali_island.sh)
#     P4.4  Rebuild libmc (inner/gpu/compile_libmc.sh)
#     P4.5  Rebuild the EGL glue (inner/gpu/compile_egl_glue.sh)
#     P4.6  libEGL rebuild reminder + "is the patch in the artifact" check
#   P5  Final state file
#   (Not run here: inner/musl_syscall_fix.sh runs AFTER `gn gen`; it is invoked
#    by build_ohos_service.sh on the first musl SYS_* error.)
#
# Retirement record (steps removed; no id kept):
#   - libandroidfw cross-compile patches (2026-11-02, R-011): direction-1 OH
#     toolchain only; AOSP 17 builds libandroidfw with Soong.
#   - AppSpawnXInit installer (2026-08-14): class dropped from both adapter jars;
#     installer retired.
#   - per-file hwui patches (2026-04-11), musl hwui stub deploy and musl hwui
#     patch application (2026-08-14): direction 2 builds hwui with Soong.
#   - Android.bp disabling and CTS/VTS stub files (2026-11-02, R-013): the AOSP
#     17 tree is used unmodified.
#   - dex2oat_stubs deployment (2026-04-11): failed parallel path; the real
#     dex2oat64 is AOSP's host tool.
#   - config.sh OH_BUILD_PATCHES / OH_FULL_FILE_REPLACEMENTS / OH_DIFF_PATCHES
#     dispatch and apply_oh_patches.sh (2026-05-21): all live entries moved to
#     inner/apply_ohos_patches.sh.
#   - musl syscall.h.in aarch64 time64 aliases (2026-04-11): dayu210 baggage.
#   - musl ADLTSection.h patch (disabled since 2026-04, never re-enabled;
#     rk3568-era build verification item) — 2026-11-09 its no-op log line went.
#   - Former inline OH steps now inside inner/apply_ohos_patches.sh (2026-05-27):
#     rs_buffer_reclaim.cpp format fix, ets2abc_config.gni value collision fix
#     (both later upstream in OH 7.0.0.39, R-015 era), adapter-owned bundlemgr
#     sources (android_dexopt_scheduler), full-file snapshots, file_contexts
#     unified diff.
#   - bundle_mgr_host.cpp %llu format fix (2026-11-02, R-015): upstream.
#   - BMS BUILD.gn semantic patch and the .py .apk-install-chain appliers
#     (2026-05-20): replaced by .patch files applied in P2.2.
#   - apply_appms_token_fallback.py (2026-05-21): converted to
#     app_mgr_service_inner.cpp.patch, applied in P2.2.
#   - $OH_ROOT/adapter symlink creation (2026-11-05): the oh_adapter subsystem
#     was retired; P2.4 only reports a leftover link.
#   - skia_compat_headers checks (2026-08-14), libarkruntime/libani_helpers
#     phony check (2026-04-11), liboh_skia_rtti_shim build and the musl-era
#     asset checks (2026-08-06): direction 2 superseded them.
#   - android-14.0.0_r1 chromium-webview clone (2026-11-09): replaced by the
#     arm64 source check in P1.10.
#
# Properties (per CLAUDE.md "三性"):
#   * Self-contained — operates from clean source trees, no hidden state
#   * Idempotent     — re-runnable; each phase checks before applying
#   * Traceable      — every action logged; exit-on-error; final state file
#
# IMPORTANT — Honest disclosure (per Post-Completion Feedback Rule):
#
#   * All paths use $OH_PRODUCT_NAME (default wukong100) and $HOME-based
#      defaults per CLAUDE.md. apply_aosp_java_patches.py accepts
#      $AOSP_ROOT env var as of 2026-04-11 cleanup.
#
#
# Usage:
#   bash restore_after_sync.sh                    # restore both AOSP & OH
#   bash restore_after_sync.sh --only-aosp        # restore only AOSP side
#   bash restore_after_sync.sh --only-oh          # restore only OH side
#   bash restore_after_sync.sh --aosp-root=PATH   # override AOSP root
#   bash restore_after_sync.sh --oh-root=PATH     # override OH root
#   bash restore_after_sync.sh --dry-run          # print actions without executing
#
# Exit codes:
#   0  — success
#   1  — fatal error (logged before exit)
#   2  — prerequisite missing (paths / source trees)
#   3  — partial success with warnings (some phase skipped)
#
# Author: Adapter project | Created 2026-04-11 per CLAUDE.md "一键恢复规则"
# ============================================================================

set -euo pipefail
export BUILD_INNER_INVOKED=1  # sanctioned orchestrator of inner/ helpers (P1.2 setup / P4.3-P4.5 gpu call them via bash)

# ----------------------------------------------------------------------------
# Globals & defaults
# ----------------------------------------------------------------------------

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ADAPTER_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Authoritative defaults per CLAUDE.md (override via env or --flag)
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"
OH_ROOT="${OH_ROOT:-$HOME/oh}"
OH_PRODUCT="${OH_PRODUCT:-wukong100}"   # DAYU600 (Unisoc UMS9620, arm64); update_build_debug_report R-014
OH_OUT_DIR="${OH_OUT_DIR:-$OH_ROOT/out/$OH_PRODUCT}"

DO_AOSP=1
DO_OH=1
DRY_RUN=0
WARNINGS=0
STATE_FILE="$ADAPTER_ROOT/out/restore_state.txt"

# Color codes (degrade gracefully on dumb terminals)
if [ -t 1 ]; then
    C_RED=$'\033[31m'; C_GREEN=$'\033[32m'; C_YELLOW=$'\033[33m'
    C_BLUE=$'\033[34m'; C_BOLD=$'\033[1m'; C_RESET=$'\033[0m'
else
    C_RED=""; C_GREEN=""; C_YELLOW=""; C_BLUE=""; C_BOLD=""; C_RESET=""
fi

log_info()  { printf '%s[INFO]%s  %s\n' "$C_BLUE"   "$C_RESET" "$*"; }
log_ok()    { printf '%s[OK]%s    %s\n' "$C_GREEN"  "$C_RESET" "$*"; }
log_warn()  { printf '%s[WARN]%s  %s\n' "$C_YELLOW" "$C_RESET" "$*" >&2; WARNINGS=$((WARNINGS+1)); }
log_error() { printf '%s[ERR]%s   %s\n' "$C_RED"    "$C_RESET" "$*" >&2; }
log_phase() { printf '\n%s========== %s ==========%s\n' "$C_BOLD" "$*" "$C_RESET"; }

run() {
    if [ "$DRY_RUN" = "1" ]; then
        printf '  [dry-run] %s\n' "$*"
    else
        eval "$@"
    fi
}

# ----------------------------------------------------------------------------
# Argument parsing
# ----------------------------------------------------------------------------

for arg in "$@"; do
    case "$arg" in
        --only-aosp)        DO_OH=0 ;;
        --only-oh)          DO_AOSP=0 ;;
        --aosp-root=*)      AOSP_ROOT="${arg#*=}" ;;
        --oh-root=*)        OH_ROOT="${arg#*=}"; OH_OUT_DIR="$OH_ROOT/out/$OH_PRODUCT" ;;
        --product=*)        OH_PRODUCT="${arg#*=}"; OH_OUT_DIR="$OH_ROOT/out/$OH_PRODUCT" ;;
        --dry-run)          DRY_RUN=1 ;;
        --help|-h)
            sed -n '/^# Usage:/,/^$/p' "$0" | sed 's/^# \?//'
            exit 0 ;;
        *)
            log_error "Unknown argument: $arg"
            exit 1 ;;
    esac
done

# ============================================================================
# P0 — Pre-flight
# ============================================================================

cat <<EOF
${C_BOLD}================================================================================
  Adapter Restore-After-Sync v1.0
================================================================================${C_RESET}
  ADAPTER_ROOT  = $ADAPTER_ROOT
  AOSP_ROOT     = $AOSP_ROOT     ($([ -d "$AOSP_ROOT" ] && echo "exists" || echo "${C_RED}MISSING${C_RESET}"))
  OH_ROOT       = $OH_ROOT       ($([ -d "$OH_ROOT" ] && echo "exists" || echo "${C_RED}MISSING${C_RESET}"))
  OH_PRODUCT    = $OH_PRODUCT
  OH_OUT_DIR    = $OH_OUT_DIR
  DO_AOSP       = $DO_AOSP
  DO_OH         = $DO_OH
  DRY_RUN       = $DRY_RUN
EOF

log_phase "P0 Pre-flight"
log_info  "OH_CONFIG_FILE is empty — no product config override; the wukong100 product config is left unmodified (no oh_adapter subsystem since 2026-11-05)."
log_info  "apply_aosp_java_patches.py reads \$AOSP_ROOT env var; this script passes it through."

# Placeholder patch detection — REMOVED 2026-05-21 (check_placeholder_patches.py
# retired: its inventory had limited live value; placeholder detection is now
# handled implicitly by the patch reverse-checks in P1.4 / P2.2).

WARNINGS=0  # reset counter — these are pre-flight notices, not action warnings

# Sanity check: at least one source root must exist (unless dry-run)
if [ "$DRY_RUN" = "0" ]; then
    if [ "$DO_AOSP" = "1" ] && [ ! -d "$AOSP_ROOT" ]; then
        log_error "AOSP_ROOT not found: $AOSP_ROOT"
        exit 2
    fi
    if [ "$DO_OH" = "1" ] && [ ! -d "$OH_ROOT" ]; then
        log_error "OH_ROOT not found: $OH_ROOT"
        exit 2
    fi
fi

# ============================================================================
# P1 — AOSP source restoration
# ============================================================================

if [ "$DO_AOSP" = "1" ]; then

log_phase "P1 AOSP source restoration"

# ---- P1.1 Install custom product (device/adapter/oh_adapter) ----
log_info "P1.1 Install custom product device/adapter/oh_adapter"
PRODUCT_SRC="$ADAPTER_ROOT/build/aosp-product"
PRODUCT_DST="$AOSP_ROOT/device/adapter/oh_adapter"
if [ -d "$PRODUCT_SRC" ]; then
    run "mkdir -p \"$PRODUCT_DST\""
    for f in AndroidProducts.mk oh_adapter.mk BoardConfig.mk; do
        if [ -f "$PRODUCT_SRC/$f" ]; then
            run "cp -v \"$PRODUCT_SRC/$f\" \"$PRODUCT_DST/\""
        fi
    done
    # Product release-config contribution (aconfig overrides on top of cp2a,
    # referenced by oh_adapter.mk PRODUCT_RELEASE_CONFIG_MAPS; R-023).  Replace
    # the whole directory so removed / renamed files do not linger.
    if [ -d "$PRODUCT_SRC/release" ]; then
        run "rm -rf \"$PRODUCT_DST/release\""
        run "cp -rv \"$PRODUCT_SRC/release\" \"$PRODUCT_DST/release\""
    fi
    log_ok "P1.1 done"
else
    log_warn "P1.1 skipped — $PRODUCT_SRC not found"
fi

# ---- P1.2 AOSP build-tree setup (product config + build_patches) ----
# setup_aosp_build_tree.sh is a multi-purpose AOSP build-tree preparation (not a
# plain patch applier); its build_patches step has its own reverse-check.
log_info "P1.2 Setup AOSP build tree via setup_aosp_build_tree.sh"
if [ -f "$SCRIPT_DIR/inner/setup_aosp_build_tree.sh" ]; then
    run "bash \"$SCRIPT_DIR/inner/setup_aosp_build_tree.sh\" --aosp-root=\"$AOSP_ROOT\""
    log_ok "P1.2 done (setup_aosp_build_tree.sh: product config; build_patches retired 2026-11-09 R-068, bp deletion / CTS stubs retired 2026-11-02 R-013)"
else
    log_warn "P1.2 skipped — setup_aosp_build_tree.sh not found"
fi

# The AOSP native apply function library is sourced once here; P1.3 and P1.11
# reuse it.
source "$SCRIPT_DIR/inner/apply_aosp_native_patches.sh"

# ---- P1.3 AOSP single-file patches ----
# 2026-05-09: these patches had been applied to the AOSP tree by hand (.bak
# copies + grep markers prove it) but were never sedimented here — orphans a
# repo sync would drop (feedback_no_revert_patch.md).
#
# Patches:
#   - external/icu/android_icu4j/Android.bp.patch: never existed as a file;
#       its dangling list entry was dropped 2026-05-27.
#   - frameworks/base/core/jni/AndroidRuntime.cpp.patch: RETIRED 2026-08-18
#       (the partial-sync Hidl/HwBinder workaround, later a diagnostic probe).
#   - src/aosp_patches/frameworks/base/core/jni/android_util_Process.cpp.patch
#       RETIRED 2026-11-02 (update_build_debug_report.html R-010): it existed
#       only for the direction-1 musl cross-compile without __ANDROID__.
#   - src/aosp_patches/frameworks/native/opengl/libs/EGL/Loader.cpp.patch
#       (verified in P4.2).
# Logic lives in inner/apply_aosp_native_patches.sh::apply_aosp_singlefile_patches.
apply_aosp_singlefile_patches

# ---- P1.4 L5 reflection patches ----
# 2026-05-21: apply_aosp_java_patches.py (in-place Python edit) was replaced by
# standard .patch files (feedback_no_py_apply_patches.md).  Each patch injects
# the OH-adapter reflection load into a Singleton.create() factory.  Logic in
# inner/apply_aosp_fwk_patches.sh (two-layer idempotent).
source "$SCRIPT_DIR/inner/apply_aosp_fwk_patches.sh"
apply_aosp_fwk_patches \
    || log_warn "apply_aosp_fwk_patches: some L5 patches failed (see above)"

# ---- P1.5 zygote-x patches (direction 2 / Bionic) ----
# 2026-08-04: app_process gains oh_zygote_bootstrap.{h,cpp} (copied) plus two
# .patch files (app_main.cpp hook, Android.bp srcs/static_libs/PT_INTERP).
# build_zygote_x.sh applies these itself before it builds, but that only helps
# someone who runs THAT script; a plain repo sync followed by this restore has
# to put them back too, or the tree silently loses zygote-x. Two-layer
# idempotent, so a tree that already has them is a fast no-op.
source "$SCRIPT_DIR/inner/apply_zygote_x_patches.sh"
apply_zygote_x_patches \
    || log_warn "apply_zygote_x_patches: zygote-x patches failed (see above)"

# ---- P1.6 Sync local PackageManagerAdapter.java to AOSP oh_adapter_framework ----
# Mirrors src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java into the
# AOSP-side compile target so the auto-generated stubs survive a repo sync.
log_info "P1.6 Sync PackageManagerAdapter.java to AOSP oh_adapter_framework"
PMA_SRC="$ADAPTER_ROOT/src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
PMA_DST="$AOSP_ROOT/device/adapter/oh_adapter_framework/java/adapter/packagemanager/PackageManagerAdapter.java"
if [ -f "$PMA_SRC" ] && [ -d "$(dirname "$PMA_DST")" ]; then
    run "cp \"$PMA_SRC\" \"$PMA_DST\""
    log_ok "P1.6 done"
else
    log_warn "P1.6 skipped — source or destination missing"
fi

# ---- P1.7 Core AOSP native stack (arm64, built by build_aosp_lib.sh) ----
# The libart / libbase / liblog / libdexfile / libziparchive / ... stack the
# spawner needs.  Sedimented 2026-04-14: it used to be built by hand, and a
# clean repo sync left out/aosp_lib/ partially populated.
log_info "P1.7 Core AOSP native stack (arm64) in out/aosp_lib/"
if [ -f "$ADAPTER_ROOT/out/aosp_lib/libart.so" ] && [ -f "$ADAPTER_ROOT/out/aosp_lib/libbase.so" ] && [ -f "$ADAPTER_ROOT/out/aosp_lib/libziparchive.so" ]; then
    log_ok "P1.7 skipped — libart.so + libbase.so + libziparchive.so already present"
else
    # 2026-08-04: inner/cross_compile_arm32.sh (the musl cross-compile chain) is
    # GONE from both the dev machine and ECS. This branch used to invoke it and,
    # when absent, degrade to a log_warn — so a restore run looked successful
    # while silently doing nothing, and the "zero dangling reference" audit in
    # aosp_lib_adapter_design_v3.html could never go green.
    # Direction 2 rebuilds these natively instead:
    #     bash build/build_aosp_lib.sh --group=art      (libart, libartbase, ...)
    #     bash build/build_aosp_lib.sh --group=core     (libbase, libziparchive, ...)
    # Deliberately NOT invoked from here: those are full Soong builds measured in
    # tens of minutes, and restore_after_sync.sh's contract is to make the tree
    # buildable, not to build it.
    log_warn "P1.7: no artifacts and no producer — run build_aosp_lib.sh --group=art,core"
fi

# ---- P1.8 Fetch AOSP projects missing from the partial sync ----
# The ECS AOSP is a partial repo sync; several projects carry groups="pdk*" in
# the master manifest and were filtered out.  fetch_missing_aosp_projects.sh
# bypasses the permission-broken repo tool and git-clones them directly.
#
# 2026-07-23: this block used to point at a path that never existed, and the
# `else` branch turned that into a warning, so the step had been silently doing
# NOTHING.  A recovery step that cannot find its own script is a broken
# recovery, not a skippable one — the miss is fatal.
log_info "P1.8 Fetch AOSP projects missing from the partial sync"
_fetch_sh="$ADAPTER_ROOT/build/inner/fetch_missing_aosp_projects.sh"
if [ ! -f "$_fetch_sh" ]; then
    log_error "P1.8 FAILED — $_fetch_sh not found (recovery cannot complete)"
    exit 1
fi
run "AOSP_ROOT=\"$AOSP_ROOT\" bash \"$_fetch_sh\""
log_ok "P1.8 done"

# ---- P1.9 Graphics (minikin) stack (libft2/libicuuc/libicui18n/libharfbuzz_ng/libminikin/libandroidfw) ----
# Runs after P1.8; gated on the last libraries of the chain.
log_info "P1.9 Graphics (minikin) stack in out/aosp_lib/"
if [ -f "$ADAPTER_ROOT/out/aosp_lib/libminikin.so" ] && [ -f "$ADAPTER_ROOT/out/aosp_lib/libandroidfw.so" ]; then
    log_ok "P1.9 skipped — libminikin.so and libandroidfw.so already present"
else
    # Same as P1.7: inner/cross_compile_minikin_stack.sh no longer exists on
    # either side. Its outputs are direction-2's graphics group.
    log_warn "P1.9: no artifacts and no producer — run build_aosp_lib.sh --group=graphics"
fi

# ---- P1.9a HttpEngine (Cronet) native group (libhttpengine.so + libcrypto_httpengine.so) ----
# 2026-11-09: AOSP 17 ZygoteInit.preload() calls HttpEngine.preload() (aconfig
# android.net.http.preload_httpengine_in_zygote, ENABLED); without
# libhttpengine.so zygote dies in preload.  The group builds from
# external/cronet/stable — without that tree the group cannot be built at all,
# so its absence is fatal; missing artifacts only warn (same contract as P1.7:
# this script makes the tree buildable, it does not run Soong builds).
log_info "P1.9a HttpEngine native group (external/cronet/stable) in out/aosp_lib/httpengine/"
for _f in external/cronet/Android.bp \
          external/cronet/stable/components/cronet/android/Android.bp \
          external/cronet/stable/third_party/boringssl/Android.bp; do
    if [ ! -f "$AOSP_ROOT/$_f" ]; then
        log_error "P1.9a FAILED — $AOSP_ROOT/$_f missing (httpengine group unbuildable; run build/inner/fetch_missing_aosp_projects.sh)"
        exit 1
    fi
done
if [ -f "$ADAPTER_ROOT/out/aosp_lib/httpengine/libhttpengine.so" ] && [ -f "$ADAPTER_ROOT/out/aosp_lib/httpengine/libcrypto_httpengine.so" ]; then
    log_ok "P1.9a skipped — libhttpengine.so + libcrypto_httpengine.so already present"
else
    log_warn "P1.9a: artifacts missing — run build_aosp_lib.sh --group=httpengine"
fi

# ---- P1.10 WebView provider APK source (external/chromium-webview, arm64) ----
# 2026-11-09: the AOSP 17 repo keeps the provider prebuilts at the repo root,
# <version>/<arch>/webview.apk (its prebuilt/ subdir holds only METADATA; R-067
# first misread that).  build/inner/aosp_lib/compile_webview.sh --build-apk
# builds the Soong module "webview" for RELEASE_PACKAGE_WEBVIEW_VERSION of the
# lunch target (cp2a: 145.0.7632.218), which needs <version>/arm64/webview.apk.
# Read the version from the release flag files without a kati run: the
# cp2a value file, falling back to trunk_staging.  A miss is fatal: the WebView
# provider cannot be produced without it.
log_info "P1.10 Check external/chromium-webview arm64 provider APK source"
WV_REPO="$AOSP_ROOT/external/chromium-webview"
WV_VER=""
for _wv_cfg in cp2a trunk_staging; do
    _wv_f="$AOSP_ROOT/build/release/flag_values/$_wv_cfg/RELEASE_PACKAGE_WEBVIEW_VERSION.textproto"
    if [ -f "$_wv_f" ]; then
        WV_VER=$(sed -n 's/.*string_value: *"\([^"]*\)".*/\1/p' "$_wv_f" | head -1)
        [ -n "$WV_VER" ] && break
    fi
done
[ -n "$WV_VER" ] || { log_error "P1.10: RELEASE_PACKAGE_WEBVIEW_VERSION not found under build/release/flag_values/{cp2a,trunk_staging}"; exit 1; }
[ -f "$WV_REPO/$WV_VER/arm64/webview.apk" ] \
    || { log_error "P1.10: $WV_REPO/$WV_VER/arm64/webview.apk missing — repo sync external/chromium-webview"; exit 1; }
log_ok "P1.10: WebView $WV_VER arm64 source present (build: compile_webview.sh --build-apk)"

# ---- P1.11 ART patches (src/aosp_patches/art/**/*.patch) ----
# Each patch mirrors the AOSP source tree under src/aosp_patches/art/; every *.patch
# found there is applied.  The AOSP 17 set and the reason each 14-era patch was
# kept, rewritten or retired are recorded in
# doc/report/update_build_debug_report.html R-004 (2026-11-02).
# (mark_compact.cc.patch RETIRED 2026-11-02: AOSP 17 bionic UAPI headers define
#  UFFDIO_CONTINUE.)
# (native_loader.cpp.patch RETIRED 2026-06-16; the RewriteDtNeededForCompat +
#  so_symbol_rewriter mechanism behind it was RETIRED 2026-08-07 with direction
#  2 — APK .so files are loaded by the Bionic linker unmodified.)
# Logic in inner/apply_aosp_native_patches.sh (two-layer idempotent).
source "$SCRIPT_DIR/inner/apply_aosp_native_patches.sh"
apply_aosp_art_patches \
    || log_warn "apply_aosp_art_patches: some art patches failed (see above)"

# ---- P1.12 Bionic-world runtime patches (direction 2, 2026-08-05) ----
# Impersonating liblog (hilog backend, system/logging/liblog) + the Bionic
# linker's ld.config.txt path (bionic/linker).  Function in
# inner/apply_aosp_native_patches.sh (sourced above); build_aosp_lib.sh calls the
# same function before building (self-restoring, idempotent).
apply_bionic_runtime_patches \
    || log_warn "apply_bionic_runtime_patches: liblog/linker patches failed (see above)"

fi  # DO_AOSP

# ============================================================================
# P2 — OH source restoration
# ============================================================================

if [ "$DO_OH" = "1" ]; then

log_phase "P2 OH source restoration"

# ---- P2.1 build.sh guard patch (Build Entry Discipline, 2026-05-21) ----
# Inserts OH_FULL_BUILD_INVOKED env guard at top of ~/oh/build.sh so naked
# ./build.sh invocations are refused. The build entries under build/ (build_ohos_service.sh /
# build_aosp_fwk.sh / build_boot_image.sh / build_dex2oat.sh) export the env var themselves.
# See doc/build_patch_log.html section "Build Entry Discipline" for rationale.
log_info "P2.1 Apply build.sh guard patch (Build Entry Discipline)"
BUILD_SH_PATCH="$ADAPTER_ROOT/src/ohos_patches/build/build.sh.patch"
if [ -f "$BUILD_SH_PATCH" ] && [ -f "$OH_ROOT/build.sh" ]; then
    cd "$OH_ROOT"
    if git apply --check "$BUILD_SH_PATCH" 2>/dev/null; then
        run "git apply \"$BUILD_SH_PATCH\""
        log_ok "P2.1: build.sh guard applied"
    elif git apply --check --reverse "$BUILD_SH_PATCH" 2>/dev/null; then
        log_ok "P2.1: build.sh guard already applied (reverse-check passed)"
    else
        log_warn "P2.1: build.sh guard neither applies cleanly nor already applied — source drift"
    fi
    cd "$ADAPTER_ROOT"
else
    log_warn "P2.1 skipped — patch or ~/oh/build.sh not found"
fi

# ---- P2.2 OH patches via inner/apply_ohos_patches.sh ----
# The single OH patch application path: diff patches, full-file snapshots,
# unified diffs and the adapter-owned bundlemgr sources (list and order live
# ONLY in apply_ohos_patches.sh; this step just dispatches).  Sourced, so the
# functions use this script's run / log_* / variables; build_*.sh call the
# same function before building.
log_info "P2.2 Apply OH patches via inner/apply_ohos_patches.sh"
source "$SCRIPT_DIR/inner/apply_ohos_patches.sh"
apply_ohos_patches \
    || log_warn "apply_ohos_patches: some OH patches failed (see above)"

# ---- P2.3 gn regeneration unblocker (2026-08-05) ----
# OH 定制 gn 以 CWD 相对路径查找 build/component_compilation_whitelist.json;
# ninja 自身的 regeneration 边以 out/<product> 为 CWD,三个候选路径全落空 →
# 白名单为空 → //build/config/BUILDCONFIG.gn 里本已在白名单的 device config
# import 被拒,且 --regeneration 模式会先把 604 字节 bootstrap 桩写进 build.ninja
# 才失败,一次自动 regeneration 就摧毁整张图(2026-08-05 11:33 实际发生)。
# 修法与 strace 证据见 config.sh ensure_gn_import_whitelist()。幂等软链。
# 本脚本刻意自包含(不 source config.sh),故此处内联实现,与 config.sh 的
# ensure_gn_import_whitelist() 等价;两处需同步维护。
log_info "P2.3 Link component_compilation_whitelist.json into out/$OH_PRODUCT (gn regeneration fix)"
GN_WL_SRC="$OH_ROOT/build/component_compilation_whitelist.json"
GN_WL_DST="$OH_OUT_DIR/component_compilation_whitelist.json"
if [ ! -f "$GN_WL_SRC" ]; then
    log_warn "P2.3: $GN_WL_SRC missing — skipping (ninja gn-regeneration will break the graph)"
elif [ -L "$GN_WL_DST" ] && [ "$(readlink -f "$GN_WL_DST")" = "$(readlink -f "$GN_WL_SRC")" ]; then
    log_ok "P2.3: already linked ($GN_WL_DST)"
else
    run "mkdir -p '$OH_OUT_DIR'"
    run "ln -sfn '$GN_WL_SRC' '$GN_WL_DST'"
    log_ok "P2.3: linked $GN_WL_DST -> $GN_WL_SRC"
fi

# ---- P2.4 Leftover $OH_ROOT/adapter symlink report ----
# The link existed only for the oh_adapter subsystem (subsystem_config.json /
# product config.json patches), retired 2026-11-05: the component declared no
# build target, and the clean 7.0.0.39 tree gn-gens and builds without it.
# Nothing is created any more; a leftover link is only reported.
if [ -e "$OH_ROOT/adapter" ] || [ -L "$OH_ROOT/adapter" ]; then
    log_warn "P2.4: leftover $OH_ROOT/adapter found — no longer used; remove it by hand after checking what it is"
else
    log_ok "P2.4: no leftover \$OH_ROOT/adapter"
fi

fi  # DO_OH

# ============================================================================
# P3 — oh-kit pristine baselines (direction-2 OH shim modules)
# ============================================================================
# The liboh_kit_* build inputs live entirely inside the adapter repo
# (src/framework/oh-kit/<module>/{pristine,patches,origin.txt}) — a repo sync of
# ~/oh or ~/aosp cannot wipe them, so there is nothing to re-apply here.
# This phase verifies the pristine baselines are intact (tamper check) and
# names the rebuild entry. Registered 2026-08-05.

log_phase "P3 oh-kit pristine baselines"
P3_BAD=0
for mod_dir in "$ADAPTER_ROOT"/src/framework/oh-kit/*/; do
    [ -f "$mod_dir/origin.txt" ] || continue
    if ( cd "$mod_dir/pristine" 2>/dev/null && grep -v '^#' "$mod_dir/origin.txt" | md5sum -c --quiet - ); then
        log_ok "P3: $(basename "$mod_dir") pristine baseline intact"
    else
        log_warn "P3: $(basename "$mod_dir") pristine deviates from origin.txt — re-fetch from ~/oh @ locked version or move the change into patches/"
        P3_BAD=$((P3_BAD+1)); WARNINGS=$((WARNINGS+1))
    fi
done
[ "$P3_BAD" -eq 0 ] && log_ok "P3: shim rebuild entry = bash build/build_oh_kit.sh -> out/oh-kit/liboh_kit_*.so"

# ============================================================================
# P4 — Mali GPU integration (direction 2)
# ============================================================================
# Registered 2026-08-07 (zero-orphan audit).  Before this phase existed the GPU
# work was an orphan in the exact sense CLAUDE.md warns about: the build chain
# lived only in build/inner/gpu/, one AOSP patch was reachable only through
# another phase, and the OH-tree file the island needs was taken by hand.  A
# repo sync of ~/aosp would have silently dropped the Loader patch and nothing
# here would have said so.
#
# What a repo sync can and cannot destroy, for this phase:
#   * src/framework/gpu-mali/{data,libmc,egl-glue,libdrm} live in the ADAPTER repo
#     -> untouched by any repo sync.  P4.1 only checks they are intact, because
#        the data floor is MEASURED (blob dynsym census) and cannot be
#        regenerated on ECS without the device blob.
#   * src/aosp_patches/.../EGL/Loader.cpp.patch is applied into ~/aosp -> destroyed
#     by a sync.  It is re-applied by P1.3 (apply_aosp_singlefile_patches); P4.2
#     verifies that actually happened rather than assuming it.
#   * The island link manifest is regenerated by P4.3 (stage_mali_island.sh).
#   * libmc / the EGL glue are our own artifacts -> P4.4 / P4.5 rebuild them
#     when their inputs are present.

log_phase "P4 Mali GPU integration"

# ---- P4.1 Data floor (measured facts — not regenerable on ECS) ----
log_info "P4.1 src/framework/gpu-mali/data integrity"
GPU_DATA="$ADAPTER_ROOT/src/framework/gpu-mali/data"
P41_BAD=0
for f in mali_dynsym_def.txt mali_dynsym_und.txt mali_needed.txt \
         ohcxx_dynsym_und.txt ohcxx_needed.txt oh_platform_syms.txt \
         libmc_symbols.tsv libmc_required.txt island_members.tsv; do
    if [ -s "$GPU_DATA/$f" ]; then
        continue
    fi
    log_warn "P4.1: $GPU_DATA/$f missing or empty — the GPU build cannot be reproduced without it (it is a measurement of the device blob, see $GPU_DATA/README.txt)"
    P41_BAD=$((P41_BAD+1))
done
if [ "$P41_BAD" -eq 0 ]; then
    log_ok "P4.1: data floor intact (9 files)"
fi

# ---- P4.2 EGL Loader patch actually landed in the AOSP tree ----
# Two hunks: constant driver suffix "mali" (OH has no property area, so all
# three HAL_SUBNAME_KEY_PROPERTIES read back empty) and the driver directory
# /system/android/lib64/egl in place of /vendor/lib64/egl (we patch AOSP to know
# OH's layout rather than write into OH's /vendor tree; AOSP 17 searches one
# directory only, R-011).  Applied by P1.3; verified here because a
# silently-unapplied patch means libEGL simply never finds our driver, and the
# symptom is a blank screen with no error naming EGL.
if [ "$DO_AOSP" = "1" ]; then
    log_info "P4.2 Verify EGL Loader patch in \$AOSP_ROOT"
    GPU_LOADER="$AOSP_ROOT/frameworks/native/opengl/libs/EGL/Loader.cpp"
    if [ ! -f "$GPU_LOADER" ]; then
        log_warn "P4.2: $GPU_LOADER absent (frameworks/native not in this partial sync) — libEGL cannot be built"
    elif [ "$(grep -c '/system/android/lib64/egl' "$GPU_LOADER" || true)" -gt 0 ] \
      && [ "$(grep -c 'attempt_to_load_system_driver(cnx, "mali"' "$GPU_LOADER" || true)" -gt 0 ]; then
        log_ok "P4.2: both Loader.cpp hunks present (mali suffix fallback + /system/android/lib64/egl driver dir)"
    else
        log_warn "P4.2: Loader.cpp is missing one or both adapter hunks — P1.3 did not apply src/aosp_patches/frameworks/native/opengl/libs/EGL/Loader.cpp.patch; rebuild libEGL after fixing"
    fi
fi

# ---- P4.3 Mali island link manifest (DAYU600: nothing copied) ----
# Design v3 9.1: the driver, its vendor libraries and OH's libc++ /
# ubsan_minimal / sec_shared are the DEVICE's own files, reached in place or
# through symlinks; ECS has no byte-identical copy of the device firmware's OH
# build.  This step only turns src/framework/gpu-mali/data/island_members.tsv into
# out/gpu-shim/mali/island_links.tsv (link -> target -> expected md5) and gates
# ld.config.txt's allowed_libs against it.
log_info "P4.3 Mali island link manifest (out/gpu-shim/mali/island_links.tsv)"
GPU_STAGE_SH="$SCRIPT_DIR/inner/gpu/stage_mali_island.sh"
if [ ! -f "$GPU_STAGE_SH" ]; then
    log_warn "P4.3: $GPU_STAGE_SH not found — the island cannot be assembled"
else
    run "BUILD_INNER_INVOKED=1 bash \"$GPU_STAGE_SH\"" || log_warn "P4.3: stage_mali_island.sh failed (see gate output above)"
    log_ok "P4.3 done"
fi

# ---- P4.4 / P4.5 Rebuild libmc + the EGL glue ----
# Both are seconds-long clang invocations over adapter-owned sources, so unlike
# the Soong groups in P1.7 / P1.9 they are cheap enough to run from a restore.
# The glue additionally needs artifacts other build entries own (the oh-kit
# surface and hilog shims, and libdl_android from the spawn group); when those
# are missing we name the producer instead of failing, because "make the tree
# buildable" is this script's contract and building oh-kit is not part of it.
#
# Order is not optional: the glue links mc_backend_fill.c out of libmc's
# generation run and mc_bind() compares the table length at run time, so a glue
# built against a stale generation is rejected on the device.
log_info "P4.4 Rebuild libmc"
GPU_LIBMC_SH="$SCRIPT_DIR/inner/gpu/compile_libmc.sh"
GPU_GLUE_SH="$SCRIPT_DIR/inner/gpu/compile_egl_glue.sh"
if [ -f "$GPU_LIBMC_SH" ] && [ "$P41_BAD" -eq 0 ]; then
    run "bash \"$GPU_LIBMC_SH\"" || log_warn "P4.4: compile_libmc.sh failed (see gate output above)"
    log_ok "P4.4: libmc rebuilt -> out/gpu-shim/libmc.so (SONAME libc.so, zero DT_NEEDED)"
else
    log_warn "P4.4 skipped — compile_libmc.sh absent or data floor incomplete"
fi
log_info "P4.5 Rebuild the EGL glue"
GPU_KIT_OUT="$ADAPTER_ROOT/out/oh-kit"
if [ ! -f "$GPU_GLUE_SH" ]; then
    log_warn "P4.5 skipped — $GPU_GLUE_SH absent"
elif [ ! -f "$GPU_KIT_OUT/liboh_kit_surface.so" ] || [ ! -f "$GPU_KIT_OUT/liboh_kit_hilog.so" ]; then
    log_warn "P4.5 skipped — liboh_kit_surface/hilog missing; run: bash build/build_oh_kit.sh"
elif [ ! -f "$ADAPTER_ROOT/out/aosp_lib/spawn/libdl_android.so" ]; then
    log_warn "P4.5 skipped — out/aosp_lib/spawn/libdl_android.so missing; run: bash build/build_aosp_lib.sh --group=spawn"
else
    run "bash \"$GPU_GLUE_SH\"" || log_warn "P4.5: compile_egl_glue.sh failed (see gate output above)"
    log_ok "P4.5: glue rebuilt -> out/gpu-shim/libGLES_mali.so + out/gpu-shim/gpu_ns_probe"
fi

# ---- P4.6 libEGL must be rebuilt AFTER the Loader patch ----
# Not run from here (it is a Soong build, same reasoning as P1.7): naming it is
# the point, because a libEGL built before the P4.2 patch landed contains neither
# the "mali" suffix fallback nor our search path, and it fails by finding no
# driver at all rather than by any message mentioning the patch.
# 2026-11-04: libEGL moved from the spawn group to the base group.
log_info "P4.6 libEGL rebuild reminder: bash build/build_aosp_lib.sh --group=base --modules=\"libEGL\""
if [ -f "$ADAPTER_ROOT/out/aosp_lib/base/libEGL.so" ]; then
    if [ "$(strings "$ADAPTER_ROOT/out/aosp_lib/base/libEGL.so" 2>/dev/null | grep -c '/system/android/lib64/egl' || true)" -gt 0 ]; then
        log_ok "P4.6: out/aosp_lib/base/libEGL.so already carries the adapter search path"
    else
        log_warn "P4.6: out/aosp_lib/base/libEGL.so does NOT contain /system/android/lib64/egl — it predates the AOSP 17 Loader patch and must be rebuilt"
    fi
fi

# ============================================================================
# P5 — Final state file
# ============================================================================

log_phase "P5 Final"

mkdir -p "$(dirname "$STATE_FILE")"
{
    echo "Adapter restore-after-sync state"
    echo "Date:        $(date -Iseconds)"
    echo "AOSP_ROOT:   $AOSP_ROOT"
    echo "OH_ROOT:     $OH_ROOT"
    echo "OH_PRODUCT:  $OH_PRODUCT"
    echo "DO_AOSP:     $DO_AOSP"
    echo "DO_OH:       $DO_OH"
    echo "DRY_RUN:     $DRY_RUN"
    echo "WARNINGS:    $WARNINGS"
} > "$STATE_FILE"

if [ "$WARNINGS" -gt 0 ]; then
    log_warn "Restore completed with $WARNINGS warning(s). Review the output above before building."
    log_warn "State file: $STATE_FILE"
    exit 3
else
    log_ok "Restore completed cleanly. State file: $STATE_FILE"
    log_ok "Next step: run your build pipeline."
    log_ok "Build order (doc/design/infra/BUILD_ORDER.md §3, with each step's prerequisites; printed from the doc):"
    while IFS= read -r _step; do log_ok "  $_step"; done < <(bash "$SCRIPT_DIR/inner/print_build_order.sh")
    log_ok "  (direction-1 entries build_all.sh / build_appspawn_x.sh are retired; build_adapter.sh is the revived Direction-2 app-bridge entry)"
    log_ok "Reminder: post-GN-gen patch (inner/musl_syscall_fix.sh) auto-invoked by build_ohos_service.sh on first musl SYS_* error."
    exit 0
fi
