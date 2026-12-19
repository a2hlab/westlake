#!/bin/bash
# ============================================================================
# build_ohos_service.sh — OH system service .so build entry (Phase 1)
# ============================================================================
#
# Builds the OH-tree libraries and files that ADAPTER PATCHES CHANGE, and only
# those (2026-11-09, R-OH-002): abilityms / libappms (ability_runtime),
# libbms / installs / libappexecfwk_common (bundle_framework), appspawn_client,
# the SELinux policy + contexts, the init sandbox config, and the adapter APK
# installer.  Every product lands flat in out/oh-service/ (no subdirectories
# for products).  Unpatched OH libraries are never built or collected here:
# scene_session / scene_session_manager (their window_manager patches retired
# with SceneBoard, R-061) and the graphic_2d + skia_canvaskit whole-stack
# replacement candidate (dropped by user decision) were removed 2026-11-09.
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT).
# Output: ~/oh/out/<product>/<subsystem>/lib*.z.so (collected to out/oh-service/
#         by this script's post-build collect loop)
#
# Usage:
#   bash build_ohos_service.sh                          # build all 5 targets
#   bash build_ohos_service.sh --target=libbms          # build the BMS recovery trio
#   bash build_ohos_service.sh --target=abilityms,libappms --clean
#   bash build_ohos_service.sh --help
# ============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# Authorize calls into inner/ (helpers refuse direct invocation)
export BUILD_INNER_INVOKED=1

# --- Phase 1 target list (subset of config.sh OH_SERVICE_TARGETS) ---
declare -a ALL_TARGETS=(
    "abilityms"
    "libappms"
    # scene_session_manager / scene_session REMOVED 2026-11-09 (R-OH-002): their
    # window_manager patches retired with SceneBoard (R-061), so building them
    # only produced the stock 7.0.0.39 libraries.
    # mission_list / libwms / libwmutil RETIRED 2026-11-05 (DAYU600): they only
    # carried the mission-list group and the dialog re-parent group, both
    # retired because DAYU600 runs SceneBoard (no legacy wmserver, no libwms.z.so;
    # AMS never reaches MissionListManager).  Without adapter patches they would be
    # the stock 7.0.0.39 build, so they are no longer built or collected here.
    "libbms"
    "accountmgr"
    # BMS restore verifies the actual SQLite connection through this paired library.
    "native_rdb"
    "sqlite"
    # BMS recovery needs the status-returning HAP token query from this SDK.
    "libaccesstoken_sdk"
    "accesstoken_manager_service"
    "installs"
    # bundle_framework common lib (libappexecfwk_common.z.so): carries the adapter
    # OH_ADAPTER_ANDROID define (common/BUILD.gn.patch) and the .apk acceptance in
    # BundleFileUtil::CheckFilePath (common/utils/src/bundle_file_util.cpp.patch),
    # used by BMS when it validates install paths.  It was never in this list, so
    # its patched link (rebuilt as a libbms dependency) was never collected and
    # out/oh-service kept a 2026-05 ARM32 copy (2026-11-09).
    "libappexecfwk_common"
    # appspawn innerkits client (libappspawn_client.z.so) — loaded by foundation;
    # carries the Android-APK spawn socket selection (CLIENT_FOR_APPSPAWNX ->
    # APPSPAWNX_SOCKET_NAME, direction 2: "Zygote").  ohos_patches: base/startup/appspawn.
    "appspawn_client"
    # adapter APK installer (libapk_installer.so -> out/app-bridge/) — standalone OH-clang
    # compile via inner/oh-service/compile_apk_installer.sh (revived 2026-08-06 from bkup, direction 1
    # BMS install hook dlopen target: oh_adapter_install_apk_with_manifest).
    "apk_installer"
    # SELinux policy (policy.31 + file_contexts). Needed by the zygote-x
    # property-area rules in src/ohos_patches/.../appspawn/system/appspawn.te.patch.
    # policy.31 is boot-critical: verify by runtime load (/sys/fs/selinux/load)
    # before persisting it to /system — see deploy/DEPLOY_SOP.md.
    "build_policy"
    "build_contexts"
    # init service sandbox mounts (system-sandbox.json). Pure ohos_prebuilt_etc
    # copy, no compile step; collected so the /system/android bind that installd
    # needs for dexopt actually reaches a deployable artifact (2026-09-10).
    "sandbox_config"
    # graphic_2d (whole-part group into out/oh-service/graphic_2d/) and
    # skia_canvaskit REMOVED 2026-11-09 (R-OH-002): the unpatched whole-stack
    # replacement candidate was dropped by user decision, and products are never
    # collected into subdirectories.  The part-group collector went with them.
)

CLEAN=0
DRY_RUN=0
ACCEPT_NO_RELINK=0   # default OFF: a target that did not relink is a build FAILURE (2026-09-20)
FAST_REBUILD=1   # default ON: skip full GN gen, reuse build.ninja (hb --fast-rebuild)
JOBS=$(nproc 2>/dev/null || echo 4)
TARGETS=()

print_help() {
    cat <<EOF
Usage: $0 [--clean] [--target=<list>] [-j N] [--dry-run] [--help]

Builds OH system service .so (Phase 1 scope: 5 targets).

Valid --target= values (comma-separated, default: all):
EOF
    for t in "${ALL_TARGETS[@]}"; do echo "  $t"; done
    cat <<EOF

  Only adapter-patched OH targets are listed; every product is collected flat
  into $ADAPTER_OUT/oh-service/.

Options:
  --clean             Remove ~/oh/out/$OH_PRODUCT_NAME before building.  That is
                      the WHOLE OH product output (musl sysroot, innerkits
                      headers, every built OH library) -- an hour-plus full
                      GN gen + ninja to regenerate.  Asks you to type "yes"
                      on the terminal; refuses when there is no terminal.
  --full-gen          Force a full GN gen (PRELOAD/LOAD/gn_gen). Use after any
                      BUILD.gn/.gni/config.gni change. (aliases: --gen, --no-fast)
  --target=<list>     Comma-separated subset of valid targets
  -j N                Parallel job count (default: $JOBS)
  --dry-run           Print what would be executed, do not run
  --accept-no-relink  Downgrade "target did not relink" from a hard failure to a
                      warning.  Only for a deliberate no-change re-strip/re-copy;
                      never when sources were edited (2026-09-20: a Sep-14 library
                      was packaged and deployed as new because this was a warning).
  --help              Show this help

Notes:
  - This script must run on ECS (OH_ROOT=$OH_ROOT).
  - Exports OH_FULL_BUILD_INVOKED=1 to bypass build.sh guard.
  - By DEFAULT this script passes hb --fast-rebuild: it skips the full GN gen
    and reuses out/$OH_PRODUCT_NAME/build.ninja (fast .cpp-only rebuild). It
    auto-falls back to a full gen when the graph is missing, is a failed-gen
    stub, or --clean is used. Pass --full-gen to force a full gen after any
    GN-script change.
  - Phase 1: no musl SYS_* auto-retry. If first build hits musl error,
    run: bash $SCRIPT_DIR/inner/musl_syscall_fix.sh && rerun this script.
EOF
}

for arg in "$@"; do
    case "$arg" in
        --clean)        CLEAN=1 ;;
        --full-gen|--gen|--no-fast) FAST_REBUILD=0 ;;
        --no-apply)     NO_APPLY=1 ;;
        --dry-run)      DRY_RUN=1 ;;
        --accept-no-relink) ACCEPT_NO_RELINK=1 ;;
        --target=*)     IFS=',' read -ra TARGETS <<< "${arg#--target=}" ;;
        -j*)            JOBS="${arg#-j}" ;;
        --jobs=*)       JOBS="${arg#--jobs=}" ;;
        --help|-h)      print_help; exit 0 ;;
        *)              log_error "Unknown arg: $arg"; print_help; exit 1 ;;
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

# Recovery's SQLite file identity is an internal protocol across these
# three libraries. Even a single-target request builds and stages the trio.
recovery_targets=(libbms native_rdb sqlite)
recovery_build=0
for t in "${TARGETS[@]}"; do
    case "$t" in
        libbms|native_rdb|sqlite)
            recovery_build=1
            for component in "${recovery_targets[@]}"; do
                if [[ " ${TARGETS[*]} " != *" $component "* ]]; then
                    TARGETS+=("$component")
                fi
            done
            break ;;
    esac
done

# --- Prerequisite check ---
check_oh_source || exit 2

log_info "build_ohos_service: targets=${TARGETS[*]} clean=$CLEAN dry_run=$DRY_RUN jobs=$JOBS no_apply=${NO_APPLY:-0}"

# --- Phase 0: 自动 apply OH 源补丁(build 自包含,原则1) ---
# 两层幂等:已应用则秒跳(sig-marker + spot-check)。源码经 repo sync 清空后,本脚本即可
# 自带把 OH 源 patch 回可编译状态,不再依赖单独跑 restore_after_sync.sh。
# --no-apply 跳过(适用于"已确认源已 patch、只想纯编译"的场景)。
if [ "${NO_APPLY:-0}" = "1" ]; then
    log_warn "Phase 0 skipped via --no-apply (assuming OH source already patched)"
else
    log_info "Phase 0: apply OH source patches (apply_ohos_patches)"
    source "$SCRIPT_DIR/inner/apply_ohos_patches.sh"
    # 2026-09-07: 不再容忍半打补丁的源树 —— 继续构建会静默产出陈旧产物。
    apply_ohos_patches || {
        log_warn "Phase 0: OH patch application FAILED — aborting (patch 应用必须原子)"
        exit 1
    }
fi

# --- Clean if requested ---
# Guarded (2026-09-14, user rule): --clean once wiped ~/oh/out/rk3568 from a
# run that only meant to rebuild apk_installer's objects.  The removal is the
# whole OH product output and costs an hour-plus to regenerate, so it now
# requires the literal word "yes" typed on the controlling terminal.  No
# environment override: a non-interactive run (ssh -T, nohup, CI) cannot clean.
if [ "$CLEAN" = "1" ]; then
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: rm -rf $OH_ROOT/out/$OH_PRODUCT_NAME (after the yes-confirmation)"
    else
        log_warn "--clean will run: rm -rf $OH_ROOT/out/$OH_PRODUCT_NAME"
        log_warn "That is the whole OH product output (musl sysroot, innerkits headers, every"
        log_warn "built OH library); regenerating it is a full GN gen + ninja run of an hour or more."
        if ! ( : < /dev/tty ) 2>/dev/null || ! ( : > /dev/tty ) 2>/dev/null; then
            log_error "--clean needs an interactive terminal to confirm; refusing (nothing removed)."
            exit 2
        fi
        printf 'Type yes to remove it, anything else aborts: ' > /dev/tty
        _clean_answer=""
        IFS= read -r _clean_answer < /dev/tty || _clean_answer=""
        if [ "$_clean_answer" != "yes" ]; then
            log_error "--clean not confirmed; aborting (nothing removed)."
            exit 2
        fi
        log_warn "--clean confirmed: removing $OH_ROOT/out/$OH_PRODUCT_NAME"
        rm -rf "$OH_ROOT/out/$OH_PRODUCT_NAME"
    fi
fi

# --- gn regeneration unblocker (MUST run after --clean wipes the out dir) -----
# Without this, any ninja-triggered `gn --regeneration gen` fails with
# "//build/config/ not allow import other gni" and overwrites build.ninja with a
# 604-byte stub. Full rationale + strace evidence: config.sh
# ensure_gn_import_whitelist().
if [ "$DRY_RUN" = "1" ]; then
    log_info "[DRY-RUN] would: ensure_gn_import_whitelist (symlink component_compilation_whitelist.json into out/$OH_PRODUCT_NAME)"
else
    ensure_gn_import_whitelist
fi

# --- SELinux policy: built OUTSIDE the GN graph -----------------------------
# Historical context: this carve-out was added while `gn gen` failed tree-wide
# (//build/config/BUILDCONFIG.gn:731 refusing the
# //device/board/hihope/rk3568/config.gni import), which also left
# out/<product>/build.ninja as a 604-byte regeneration stub. That root cause is
# FIXED as of 2026-08-05 — see ensure_gn_import_whitelist() above; `gn ls
# out/<product>` lists //base/security/selinux_adapter:build_policy again.
#
# The carve-out is KEPT because inner/oh-service/compile_selinux_policy.sh
# drives the very same scripts/build_policy.py that action("build_policy")
# drives, deriving its arguments from BUILD.gn + out/<product>/args.gn, and
# additionally verifies the result offline — it is the verified path. It runs
# after Phase 0 so it sees the patched .te files. Re-pointing build_policy back
# at the GN target is now possible, but is a separate change needing its own
# boot-survival verification (deploy/DEPLOY_SOP.md).
REMAINING_TARGETS=()
DO_POLICY=0
DO_CONTEXTS=0
DO_SANDBOX=0
DO_APK_INSTALLER=0
for t in "${TARGETS[@]}"; do
    case "$t" in
        build_policy) DO_POLICY=1 ;;
        build_contexts) DO_CONTEXTS=1 ;;
        sandbox_config) DO_SANDBOX=1 ;;
        apk_installer) DO_APK_INSTALLER=1 ;;
        *)            REMAINING_TARGETS+=("$t") ;;
    esac
done

if [ "$DO_APK_INSTALLER" = "1" ]; then
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: bash $SCRIPT_DIR/inner/oh-service/compile_apk_installer.sh"
    else
        log_info "Building libapk_installer.so via inner/oh-service/compile_apk_installer.sh"
        bash "$SCRIPT_DIR/inner/oh-service/compile_apk_installer.sh"
    fi
fi

if [ "$DO_POLICY" = "1" ]; then
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: bash $SCRIPT_DIR/inner/oh-service/compile_selinux_policy.sh"
    else
        log_info "Building SELinux policy.31 via inner/oh-service/compile_selinux_policy.sh"
        bash "$SCRIPT_DIR/inner/oh-service/compile_selinux_policy.sh"
    fi
fi

if [ "$DO_CONTEXTS" = "1" ]; then
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: bash $SCRIPT_DIR/inner/oh-service/compile_selinux_contexts.sh"
    else
        log_info "Building SELinux file_contexts via inner/oh-service/compile_selinux_contexts.sh"
        bash "$SCRIPT_DIR/inner/oh-service/compile_selinux_contexts.sh"
    fi
fi

if [ "$DO_SANDBOX" = "1" ]; then
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: bash $SCRIPT_DIR/inner/oh-service/collect_sandbox_config.sh"
    else
        log_info "Collecting system-sandbox.json via inner/oh-service/collect_sandbox_config.sh"
        bash "$SCRIPT_DIR/inner/oh-service/collect_sandbox_config.sh"
    fi
fi

TARGETS=("${REMAINING_TARGETS[@]}")
if [ ${#TARGETS[@]} -eq 0 ]; then
    log_ok "build_ohos_service complete: SELinux policy/contexts / sandbox config only (no GN targets requested)."
    exit 0
fi

# build_contexts is action("build_contexts") at
# //base/security/selinux_adapter:build_contexts. It cannot go through the GN
# path below (its output is file_contexts, not lib<target>.z.so, so the
# post-build strip/collect loop would report a missing artifact and turn a
# successful build into a false failure). As of 2026-09-10 it is ported the way
# compile_selinux_policy.sh was — out-of-graph + offline verification — and is
# dispatched above to inner/oh-service/compile_selinux_contexts.sh.

# --- Build target flags ---
TARGET_FLAGS=()
for t in "${TARGETS[@]}"; do
    # Address SQLite by its output path because the GN graph omits the sqlite short alias.
    if [ "$t" = sqlite ]; then
        TARGET_FLAGS+=(--build-target "${OH_ARTIFACTS[libsqlite.z.so]}")
    else
        TARGET_FLAGS+=(--build-target "$t")
    fi
done

# --- Fast-rebuild preflight (default: skip full GN gen) ---
# build.sh -> hb build runs PRELOAD/LOAD/gn_gen on every invocation; the gn_gen
# step (enumerating the whole product, hundreds of components) is the slow part.
# hb --fast-rebuild skips prepare/preloader/gn_gen and reuses the existing
# out/<product>/build.ninja, going straight to ninja. We pass --build-target
# explicitly, and ninja consumes it directly (build_args_resolver/ninja.py), so
# it does not depend on the skipped loader output. Default ON because the common
# iteration only edits .cpp; auto-fall back to a full gen when there is no graph
# to reuse (clean tree / first build / --clean), and let --full-gen force it.
GEN_FLAGS=()
NINJA_GRAPH="$OH_ROOT/out/$OH_PRODUCT_NAME/build.ninja"
if [ "$FAST_REBUILD" = "1" ] && [ "$CLEAN" = "1" ]; then
    log_warn "--clean removes the GN graph; forcing a full GN gen this run."
    FAST_REBUILD=0
fi
if [ "$FAST_REBUILD" = "1" ] && [ ! -f "$NINJA_GRAPH" ]; then
    log_warn "No existing GN graph at $NINJA_GRAPH; forcing a full GN gen this run."
    FAST_REBUILD=0
fi
# A gn run that died in --regeneration mode leaves build.ninja as the bootstrap
# stub (~604 bytes: just "rule gn" + build.ninja.stamp, zero real edges).
# Reusing that is worse than useless — ninja immediately re-runs the very
# regeneration that just failed, so --fast-rebuild silently turns into a no-op
# that builds nothing. A real rk3568 graph is ~57 MB / ~132k targets, so
# anything under 64 KB is a stub, not a graph.
if [ "$FAST_REBUILD" = "1" ] && [ -f "$NINJA_GRAPH" ]; then
    graph_size=$(stat -c %s "$NINJA_GRAPH" 2>/dev/null || echo 0)
    if [ "$graph_size" -lt 65536 ]; then
        log_warn "$NINJA_GRAPH is only ${graph_size} bytes — a failed-gen stub, not a real graph."
        log_warn "Forcing a full GN gen this run."
        FAST_REBUILD=0
    fi
fi
if [ "$FAST_REBUILD" = "1" ] && [ "$recovery_build" = "1" ]; then
    graph_dir="${NINJA_GRAPH%/*}"
    bms_graph="$graph_dir/obj/foundation/bundlemanager/bundle_framework/services/bundlemgr/libbms.ninja"
    if ! grep -qsF 'thirdparty/openssl/libcrypto_openssl.z.so' "$bms_graph" ||
       ! grep -qsE '^build patched_sqlite/.* [^ ]*third_party/sqlite/src/sqlite3.c ' "$graph_dir/toolchain.ninja"; then
        log_warn "The existing graph lacks the BMS recovery dependencies. Forcing full GN gen."
        FAST_REBUILD=0
    fi
fi
if [ "$FAST_REBUILD" = "1" ]; then
    log_info "Fast mode: reusing $NINJA_GRAPH, skipping full GN gen (hb --fast-rebuild)."
    log_warn "If you changed any BUILD.gn/.gni/config.gni, re-run with --full-gen."
    GEN_FLAGS+=(--fast-rebuild)
else
    log_info "Full mode: running complete GN gen (preloader/loader/gn_gen + ninja)."
fi

# --- Invoke OH build (bypass guard) ---
export OH_FULL_BUILD_INVOKED=1
cd "$OH_ROOT"

# NOTE: the build entry is OH's own build.sh ($OH_ROOT/build.sh), invoked from
# $OH_ROOT (cd above). This is NOT the retired project-level ./build.sh.
if [ "$DRY_RUN" = "1" ]; then
    log_info "[DRY-RUN] would: cd $OH_ROOT && export OH_FULL_BUILD_INVOKED=1 && $OH_ROOT/build.sh --product-name $OH_PRODUCT_NAME --ccache --gn-args \"$OH_GN_ARGS\" ${GEN_FLAGS[*]} ${TARGET_FLAGS[*]}"
    log_info "[DRY-RUN] would then strip fresh lib.unstripped/<X>.z.so -> $ADAPTER_OUT/oh-service/ for: ${TARGETS[*]}"
    exit 0
fi

OH_OUT_DIR="$OH_ROOT/out/$OH_PRODUCT_NAME"
mkdir -p "$OH_OUT_DIR"
BUILD_STATE=$(mktemp -d "$OH_OUT_DIR/.adapter_build.XXXXXXXX")
trap 'status=$?; rm -rf -- "$BUILD_STATE" || :; exit "$status"' EXIT

IDENTITY_TOOL="$SCRIPT_DIR/inner/oh-service/build_file_identity.py"
DEPS_GUARD_TOOL="$SCRIPT_DIR/inner/oh-service/check_deps_guard_failure.py"

artifact_identity() {
    python3 "$IDENTITY_TOOL" "$OH_OUT_DIR" "$1"
}

declare -A BEFORE
for t in "${TARGETS[@]}"; do
    case "$t" in lib*) so="${t}.z.so" ;; *) so="lib${t}.z.so" ;; esac
    for rel in "${OH_ARTIFACTS_UNSTRIPPED[$so]}" "${OH_ARTIFACTS[$so]}"; do
        [ -n "$rel" ] || continue
        BEFORE[$rel]=$(artifact_identity "$rel")
    done
done
BUILD_STAMP="$BUILD_STATE/start"
BUILD_END="$BUILD_STATE/end"
stamp_identity=$(python3 "$IDENTITY_TOOL" "$BUILD_STATE" start create)
# A (r226d): create oh-build.log as a private O_EXCL marker and remember its birth
# dev:ino. tee writes this same inode in place, so a genuine transcript keeps this
# identity; a build step that rm+cp's a stale log in (or symlinks one) lands a new
# inode, which the post-build check below rejects before any deps_guard analysis.
oh_build_log_birth=$(python3 "$IDENTITY_TOOL" "$BUILD_STATE" oh-build.log create) || exit 1

log_info "Invoking OH build ($OH_ROOT/build.sh) with ${#TARGETS[@]} target(s)... (fast_rebuild=$FAST_REBUILD)"
GN_ERROR_LOG="$OH_OUT_DIR/error.log"
error_log_before=$(artifact_identity error.log)
set +e
"$OH_ROOT/build.sh" --product-name "$OH_PRODUCT_NAME" --ccache \
    --gn-args "$OH_GN_ARGS" \
    "${GEN_FLAGS[@]}" \
    "${TARGET_FLAGS[@]}" 2>&1 | tee "$BUILD_STATE/oh-build.log"
build_status=("${PIPESTATUS[@]}")
set -e
BUILD_RC=${build_status[0]}
log_info "OH build.sh rc=$BUILD_RC"
if [ "$BUILD_RC" -ne 0 ] && [ "$BUILD_RC" -ne 1 ]; then
    log_error "OH build.sh failed (rc=$BUILD_RC). Refusing to publish."
    exit "$BUILD_RC"
fi
if [ "${build_status[1]}" -ne 0 ]; then
    log_error "Failed to capture the current OH build transcript."
    exit 1
fi
python3 "$IDENTITY_TOOL" "$BUILD_STATE" end create > /dev/null
current_stamp=$(python3 "$IDENTITY_TOOL" "$BUILD_STATE" start)
if [ "$current_stamp" != "$stamp_identity" ]; then
    log_error "Build start marker is missing or changed. Refusing to publish."
    exit 1
fi
# A (r226d): fingerprint the tee-written oh-build.log, then make a private mode-600
# COPY of it and verify the copy's sha256 against the fingerprint. The deps_guard
# analysis reads ONLY the copy ($OH_BUILD_LOG), never re-opening BUILD_STATE/oh-build.log
# by path -- so a swap of that path to a symlink/other file during analysis cannot
# change the result (the copy already holds the fingerprinted bytes).
oh_build_log_fp=$(python3 "$IDENTITY_TOOL" "$BUILD_STATE" oh-build.log) || exit 1
# A (r226d): the transcript must still be the inode we created at line ~380. A
# symlink swap already failed the O_NOFOLLOW fingerprint above; an rm+cp swap to a
# stale positive log lands a different inode and is rejected here, before the copy.
if [ "${oh_build_log_fp%% *}" != "${oh_build_log_birth%% *}" ]; then
    log_error "OH build transcript (oh-build.log) inode changed since creation -- it was replaced during the build. Refusing to publish."
    exit 1
fi
cp -- "$BUILD_STATE/oh-build.log" "$BUILD_STATE/oh-build.log.verified" || exit 1
chmod 600 "$BUILD_STATE/oh-build.log.verified"
oh_build_log_copy_fp=$(python3 "$IDENTITY_TOOL" "$BUILD_STATE" oh-build.log.verified) || exit 1
if [ "${oh_build_log_copy_fp##* }" != "${oh_build_log_fp##* }" ]; then
    log_error "OH build transcript copy does not match the fingerprinted oh-build.log. Refusing to publish."
    exit 1
fi
OH_BUILD_LOG="$BUILD_STATE/oh-build.log.verified"

error_log_after=$(artifact_identity error.log)
if [ "$error_log_after" != "$error_log_before" ] && [ "$error_log_after" != missing ]; then
    if grep -q '^FAILED: ' "$GN_ERROR_LOG"; then
        log_error "ninja compile/link FAILED this run (see the FAILED records below)."
    else
        log_error "gn gen FAILED or unclassified current OH error log. Refusing to publish."
    fi
    sed -n '1,40p' "$GN_ERROR_LOG" >&2
    exit 1
fi
if [ "$error_log_after" = missing ]; then
    log_info "No current error.log is available. Checking the captured build transcript."
fi

DEPS_GUARD_EXIT=0
if [ "$BUILD_RC" -eq 0 ]; then
    linked_outputs=$(python3 "$DEPS_GUARD_TOOL" "$OH_BUILD_LOG" --links "$OH_PRODUCT_NAME") || exit 1
else
    links=()
    for t in "${TARGETS[@]}"; do
        case "$t" in lib*) so="${t}.z.so" ;; *) so="lib${t}.z.so" ;; esac
        links+=("${OH_ARTIFACTS[$so]}")
    done
    if linked_outputs=$(python3 "$DEPS_GUARD_TOOL" "$OH_BUILD_LOG" --deps-guard-links "${links[@]}"); then
        DEPS_GUARD_EXIT=1
        log_warn "OH linked all selected targets before the recorded deps_guard failure. Checking unstripped outputs."
    else
        log_error "OH build.sh failed (rc=$BUILD_RC). Refusing to publish."
        exit "$BUILD_RC"
    fi
fi

STRIP_BIN="$OH_ROOT/prebuilts/clang/ohos/linux-x86_64/llvm/bin/llvm-strip"
SERVICE_OUT="$ADAPTER_OUT/oh-service"
mkdir -p "$SERVICE_OUT"
STAGING_DIR=$(mktemp -d "$SERVICE_OUT/.collect.XXXXXXXX")
PUBLISH_ATTEMPTS=()

finish_collection() {
    local status=$? artifact previous rollback_failed=0
    trap '' HUP INT TERM
    for artifact in "${PUBLISH_ATTEMPTS[@]}"; do
        # A same-filesystem rename consumes the staged file. The attempt is
        # registered before mv so a signal just after the rename is covered.
        [ ! -e "$STAGING_DIR/$artifact" ] || continue
        previous="$STAGING_DIR/previous/$artifact"
        if [ -e "$previous" ] || [ -L "$previous" ]; then
            mv -f -- "$previous" "$SERVICE_OUT/$artifact" || rollback_failed=1
        else
            rm -f -- "$SERVICE_OUT/$artifact" || rollback_failed=1
        fi
    done
    if [ "$rollback_failed" -ne 0 ]; then
        log_error "Artifact rollback failed. Remaining backups are in $STAGING_DIR/previous."
    else
        rm -rf -- "$STAGING_DIR" || :
    fi
    rm -rf -- "$BUILD_STATE" || :
    exit "$status"
}
trap finish_collection EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

ARTIFACTS=()
REPORTS=()
declare -A AFTER
declare -A STAGED_FP
for t in "${TARGETS[@]}"; do
    case "$t" in lib*) so="${t}.z.so" ;; *) so="lib${t}.z.so" ;; esac
    urel="${OH_ARTIFACTS_UNSTRIPPED[$so]}"
    srel="${OH_ARTIFACTS[$so]}"
    staged="$STAGING_DIR/$so"
    # Repeated target arguments refer to the same output file.
    [ ! -f "$staged" ] || continue
    link_state=missing
    component_state=missing
    for rel in "$urel" "$srel"; do
        [ -n "$rel" ] || continue
        identity=$(artifact_identity "$rel")
        [ "$identity" != missing ] || continue
        AFTER[$rel]=$identity
        before=${BEFORE[$rel]}
        state=unverified
        if [ "$OH_OUT_DIR/$rel" -nt "$BUILD_END" ]; then
            state=unverified
        elif [ "$identity" = "$before" ]; then
            state=existing
        elif [ "$OH_OUT_DIR/$rel" -nt "$BUILD_STAMP" ] &&
             [[ $'\n'"$linked_outputs"$'\n' == *$'\n'"$srel"$'\n'* ]]; then
            # A byte-identical output needs evidence independent of the clock.
            # The target SOLINK binds the link output. A corresponding stripped
            # copy must independently change bytes or be replaced.
            if [ "${identity##* }" != "${before##* }" ] ||
               [ "${identity%% *}" != "${before%% *}" ] ||
               [ "$rel" = "$urel" ] || [ "$link_state" = missing ]; then
                state=fresh
            fi
        fi
        if [ "$rel" = "$urel" ]; then link_state=$state; else component_state=$state; fi
    done

    if [ "$DEPS_GUARD_EXIT" = 1 ] && [ "$link_state" != fresh ]; then
        log_error "$so: deps_guard compatibility requires a fresh unstripped link. Refusing to publish."
        exit "$BUILD_RC"
    fi

    strip_required=0
    if [ "$link_state" != missing ]; then
        if [ "$link_state" != fresh ] &&
           { [ "$link_state" != existing ] || [ "$ACCEPT_NO_RELINK" != "1" ]; }; then
            log_error "$so: unstripped output is stale or unverified. Refusing to publish."
            exit 1
        fi
        # Prefer OH's stripped component when it belongs to the same link.
        if [ "$DEPS_GUARD_EXIT" = 0 ] && [ "$component_state" = "$link_state" ] &&
           [ ! "$OH_OUT_DIR/$urel" -nt "$OH_OUT_DIR/$srel" ]; then
            source_rel=$srel
            source_note="component stripped (keeps .gnu_debugdata)"
        else
            source_rel=$urel
            strip_required=1
            source_note="self-stripped from lib.unstripped (no .gnu_debugdata)"
        fi
        if [ "$link_state" = existing ]; then
            source_note="$source_note; existing link reused (--accept-no-relink)"
        fi
    elif [ "$component_state" = fresh ]; then
        source_rel=$srel
        source_note="component copied (no unstripped)"
    elif [ "$component_state" = existing ] && [ "$ACCEPT_NO_RELINK" = "1" ]; then
        source_rel=$srel
        source_note="existing component reused (--accept-no-relink; no unstripped)"
    elif [ "$component_state" != missing ]; then
        log_error "$so: only a stale or unverified component output. Refusing to publish."
        exit 1
    else
        log_error "$so: no artifact under $OH_OUT_DIR (OH build.sh rc=$BUILD_RC)."
        exit 1
    fi
    cp "$OH_OUT_DIR/$source_rel" "$staged"
    copied_identity=$(python3 "$IDENTITY_TOOL" "$STAGING_DIR" "$so")
    current_identity=$(artifact_identity "$source_rel")
    if [ "$current_identity" != "${AFTER[$source_rel]}" ] ||
       [ "${copied_identity##* }" != "${current_identity##* }" ]; then
        log_error "$so: build source changed while staging. Refusing to publish."
        exit 1
    fi
    if [ "$strip_required" = 1 ]; then
        "$STRIP_BIN" --strip-all "$staged"
    fi
    # B (r226d): record the staged identity AFTER strip and BEFORE validation + hashing,
    # so the validator and md5sum are provably reading these exact bytes.
    STAGED_FP[$so]=$(python3 "$IDENTITY_TOOL" "$STAGING_DIR" "$so") || exit 1
    python3 "$SCRIPT_DIR/inner/oh-service/validate_service_elf.py" "$staged"
    if digest_output=$(md5sum < "$staged"); then
        if [[ ! "$digest_output" =~ ^([[:xdigit:]]{32})[[:blank:]]+-$ ]]; then
            log_error "$so: missing or invalid md5 from md5sum (OH build.sh rc=$BUILD_RC)."
            exit 1
        fi
    else
        digest_rc=$?
        log_error "$so: md5sum failed (md5sum rc=$digest_rc, OH build.sh rc=$BUILD_RC)."
        exit 1
    fi
    # B (r226d): the validator and md5sum must have read the recorded bytes -- a hook
    # that mutated the staged file during validation or hashing is refused here.
    staged_after_hash=$(python3 "$IDENTITY_TOOL" "$STAGING_DIR" "$so") || exit 1
    if [ "${staged_after_hash%% *}" != "${STAGED_FP[$so]%% *}" ] ||
       [ "${staged_after_hash##* }" != "${STAGED_FP[$so]##* }" ]; then
        log_error "$so: staged file changed during validation or hashing (inode/hash mismatch). Refusing to publish."
        exit 1
    fi
    if [ -L "$SERVICE_OUT/$so" ]; then
        log_error "$so: destination is a symbolic link: $SERVICE_OUT/$so"
        exit 1
    fi
    if [ -d "$SERVICE_OUT/$so" ]; then
        log_error "$so: destination is a directory: $SERVICE_OUT/$so"
        exit 1
    fi
    ARTIFACTS+=("$so")
    REPORTS+=("$so: $source_note -> out/oh-service/ (md5 ${BASH_REMATCH[1]}, OH build.sh rc=$BUILD_RC)")
done

mkdir "$STAGING_DIR/previous"
for so in "${ARTIFACTS[@]}"; do
    if [ -e "$SERVICE_OUT/$so" ] || [ -L "$SERVICE_OUT/$so" ]; then
        cp -pP -- "$SERVICE_OUT/$so" "$STAGING_DIR/previous/$so"
    fi
    # The original cp overwrote existing regular outputs in place, retaining
    # their permissions. New files still get the source mode filtered by umask.
    if [ -f "$SERVICE_OUT/$so" ]; then
        mode=$(stat -Lc '%a' -- "$SERVICE_OUT/$so" 2>/dev/null ||
               stat -Lf '%Lp' "$SERVICE_OUT/$so")
        chmod "$mode" "$STAGING_DIR/$so"
    fi
done

# Two-phase publish (r226d): phase 1 re-checks every staged artifact's identity
# (dev:ino + sha256; a mode-only chmod is ignored, any byte/inode change is
# fail-stop). Nothing is renamed until ALL pass, so a late mismatch on any artifact
# publishes none and makes no rollback write. Phase 2 renames each, registering the
# rollback attempt only at the moment of its own rename.
for so in "${ARTIFACTS[@]}"; do
    staged_now=$(python3 "$IDENTITY_TOOL" "$STAGING_DIR" "$so") || exit 1
    if [ "${staged_now%% *}" != "${STAGED_FP[$so]%% *}" ] ||
       [ "${staged_now##* }" != "${STAGED_FP[$so]##* }" ]; then
        log_error "$so: staged file changed between validation and publish (inode/hash mismatch). Refusing to publish."
        exit 1
    fi
done
for so in "${ARTIFACTS[@]}"; do
    PUBLISH_ATTEMPTS+=("$so")
    if ! mv -f -- "$STAGING_DIR/$so" "$SERVICE_OUT/$so"; then
        log_error "$so: publication failed (OH build.sh rc=$BUILD_RC)."
        exit 1
    fi
done
PUBLISH_ATTEMPTS=()

for report in "${REPORTS[@]}"; do
    log_ok "$report"
done

log_ok "build_ohos_service complete: ${TARGETS[*]} — stripped .so in $SERVICE_OUT/"
