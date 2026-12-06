#!/bin/bash
# ============================================================================
# build_aosp_fwk.sh — AOSP Java framework + BCP jars build entry (Phase 1)
# ============================================================================
#
# Builds AOSP Java/jar artifacts:
#   framework.jar               — AOSP framework class library
#   core-oj.jar                 — AOSP core library
#   core-icu4j.jar              — ICU Java bindings
#   mainline-stubs.jar          — Mainline module Java stubs
#   framework-res-package.jar   — framework-res.apk (target res)
#   otacerts.zip                — OTA certificate zip (target otacerts)
#
# Run location: Linux x86_64 cross-compile host (requires OH_ROOT and AOSP_ROOT) (uses AOSP Soong + javac + d8).
# Output: out/aosp_fwk/*.jar
#
# CRITICAL: Editing any BCP jar above (especially
# framework.jar) requires rebuilding the ART boot image, otherwise ART
# rejects mismatched checksums at runtime. This script defaults to
# auto-triggering build_boot_image.sh after a successful BCP jar build.
# Use --no-boot-image to opt out (then you MUST run build_boot_image.sh
# manually before deploying).
#
# GROUPS (2026-08-04) — one inner wrapper per deviation class, mirroring
# build_aosp_lib.sh. Each wrapper owns its group's preconditions; this file owns
# what belongs to each group, so a group is defined in exactly one place.
#   framework  framework.jar                       inner/aosp_fwk/compile_fw_framework.sh
#   mainline   stub jar + real APEX module jars    inner/aosp_fwk/compile_fw_mainline.sh
#   bcp        7 stock BCP jars (core-oj, ...)     inner/aosp_fwk/compile_fw_bcp.sh
#   res        framework-res-package.jar           inner/aosp_fwk/compile_fw_res.sh
#   compatcfg  compat-change rule XMLs (no jar)    inner/aosp_fwk/compile_fw_compatconfig.sh
#   otacerts   /system/etc/security/otacerts.zip   inner/aosp_fwk/compile_fw_otacerts.sh
# Rationale for the split and for each group's open issues:
#   doc/design/aosp_framework_adapter_design_v3.html chapter 9.
#
# Usage:
#   bash build_aosp_fwk.sh                                # every target (default) + boot-image:
#                                                         #   framework, bcp, mainline stubs + APEX modules,
#                                                         #   adapter jar, Phase X, shared-libs, compatcfg, res,
#                                                         #   otacerts -- every --group's output and the adapter jar
#   bash build_aosp_fwk.sh --group=bcp                    # one group
#   bash build_aosp_fwk.sh --group=all --preflight-only   # check preconditions only
#   bash build_aosp_fwk.sh --target=framework.jar         # legacy jar-name alias
#   bash build_aosp_fwk.sh --no-boot-image                # skip boot-image
#   bash build_aosp_fwk.sh --clean
# ============================================================================

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# Authorize calls into inner/ (helpers refuse direct invocation)
export BUILD_INNER_INVOKED=1

declare -a ALL_TARGETS=(
    "framework.jar"
    "bcp-jars"
    "core-oj.jar"
    "core-icu4j.jar"
    "mainline-stubs.jar"
    "shared-libs"
    "compatcfg"
    "res"
    "otacerts"
)

# BCP jars — any of these triggers boot-image rebuild
declare -a BCP_TARGETS=(
    "framework.jar"
    "bcp-jars"
    "core-oj.jar"
    "core-icu4j.jar"
)

CLEAN=0
DRY_RUN=0
JOBS=$(nproc 2>/dev/null || echo 4)
TARGETS=()
NO_BOOT_IMAGE=0

dispatch() {
    if [ "$DRY_RUN" = "1" ]; then
        log_info "[DRY-RUN] would: $*"
    else
        "$@"
    fi
}

print_help() {
    cat <<EOF
Usage: $0 [--clean] [--target=<list>] [--no-boot-image] [-j N] [--dry-run] [--help]

Builds AOSP Java jars (framework, core-oj, mainline-stubs, etc.), the compat-change
rule XMLs, framework-res-package.jar and otacerts.zip.
(oh-adapter-{framework,runtime}.jar are built by build_adapter.sh.)

Valid --target= values (comma-separated, default: all):
EOF
    for t in "${ALL_TARGETS[@]}"; do
        for b in "${BCP_TARGETS[@]}"; do
            if [ "$t" = "$b" ]; then echo "  $t  [BCP — triggers boot-image]"; continue 2; fi
        done
        echo "  $t"
    done
    cat <<EOF

Options:
  --clean             Clean build artifacts before compiling
  --target=<list>     Comma-separated subset
  --icu-only          With --group=bcp only: collect the ICU data file
                      (out/aosp_fwk/icu/icudt<ver>l.dat) without building any
                      jar and without regenerating the boot image (R-043)
  --no-boot-image     Skip auto-trigger of build_boot_image.sh (DANGEROUS:
                      device deployment will fail ART checksum if BCP jar
                      changed without matching boot image)
  -j N                Parallel job count (default: $JOBS)
  --dry-run           Print what would be executed, do not run
  --help              Show this help

Notes:
  - oh-adapter-{framework,runtime}.jar belong to build_adapter.sh (Direction-2 entry).
EOF
}

GROUP=""
PREFLIGHT_ONLY=0

# ----------------------------------------------------------------------------
# Output layout (2026-08-04). Each group owns a subdirectory, so it is obvious
# which script produced which jar and a group can be rebuilt or wiped alone:
#     out/aosp_fwk/framework/  framework.jar
#     out/aosp_fwk/bcp/        core-oj core-libart core-icu4j okhttp
#                              bouncycastle apache-xml
#     out/aosp_fwk/mainline/   adapter-mainline-stubs.jar framework-*.jar
#     out/aosp_fwk/adapter/    oh-adapter-{framework,runtime}.jar
#     out/aosp_fwk/res/        framework-res-package.jar
#
# The FLAT ROOT out/aosp_fwk/<jar> is kept as a compatibility view because two
# consumers address jars purely by filename and pre-date this layout:
#     build/inner/gen_boot_image.sh   (JARS list — the boot image inputs)
#     deploy/deploy_update.sh     (device push)
# Moving the jars without them would silently break the boot image and the
# deploy. The flat entry is a HARD LINK: one inode, so no second 40 MB of
# framework.jar and no way for the two views to drift; a copy is used only if
# the paths ever land on different filesystems. Not a symlink — this project has
# a measured symlink failure on device (OH ZipArchive rejects symlinked apks,
# 2026-05-09), and using one mechanism everywhere removes the question.
#
# When those two consumers learn the group layout, delete the flat-link step in
# fw_publish and the compatibility view disappears in one place.
#
# Exported so the inner/compile_fw_*.sh wrappers inherit them as child shells.
# ----------------------------------------------------------------------------
fw_out_dir() {
    local d="${ADAPTER_ROOT:-$HOME/adapter}/out/aosp_fwk/$1"
    mkdir -p "$d"
    echo "$d"
}

fw_publish() {
    local group="$1"; shift
    local flat="${ADAPTER_ROOT:-$HOME/adapter}/out/aosp_fwk"
    local gdir="$flat/$group"
    local f base
    mkdir -p "$gdir"
    for f in "$@"; do
        [ -f "$f" ] || { echo "[fw_publish] missing: $f" >&2; return 1; }
        base=$(basename "$f")
        # The group copy is authoritative; pull it in if the producer wrote elsewhere.
        if [ "$(cd "$(dirname "$f")" && pwd)" != "$gdir" ] && ! [ "$f" -ef "$gdir/$base" ]; then
            cp -f "$f" "$gdir/$base" || return 1
        fi
        rm -f "$flat/$base"
        if ! ln "$gdir/$base" "$flat/$base" 2>/dev/null; then
            cp -f "$gdir/$base" "$flat/$base" || return 1
            echo "[fw_publish] $base: hard link unavailable, copied instead"
        fi
    done
    return 0
}
export -f fw_out_dir fw_publish

for arg in "$@"; do
    case "$arg" in
        --clean)            CLEAN=1 ;;
        --no-apply)         NO_APPLY=1 ;;
        --dry-run)          DRY_RUN=1 ;;
        --target=*)         IFS=',' read -ra TARGETS <<< "${arg#--target=}" ;;
        --group=*)          GROUP="${arg#--group=}" ;;
        --preflight-only)   PREFLIGHT_ONLY=1 ;;
        --icu-only)         ICU_ONLY=1 ;;
        --no-boot-image)    NO_BOOT_IMAGE=1 ;;
        -j*)                JOBS="${arg#-j}" ;;
        --jobs=*)           JOBS="${arg#--jobs=}" ;;
        --help|-h)          print_help; exit 0 ;;
        *)                  log_error "Unknown arg: $arg"; print_help; exit 1 ;;
    esac
done

# ----------------------------------------------------------------------------
# Group dispatch (2026-08-04). One wrapper per deviation class; each runs its own
# preconditions before building, the way build_aosp_lib.sh's groups do. Groups
# short-circuit the legacy per-jar path below, which stays for existing callers.
#
# Order for --group=all is not alphabetical, it is dependency order:
#   framework  first — its Soong run produces the turbine header jars the
#                      adapter group compiles against
#   bcp, mainline, res follow; all of them touch boot-classpath jars
#                      except res, so the boot image is rebuilt once at the end.
# ----------------------------------------------------------------------------
declare -A GROUP_WRAPPER=(
    [framework]="inner/aosp_fwk/compile_fw_framework.sh"
    [mainline]="inner/aosp_fwk/compile_fw_mainline.sh"
    [bcp]="inner/aosp_fwk/compile_fw_bcp.sh"
    [res]="inner/aosp_fwk/compile_fw_res.sh"
    [compatcfg]="inner/aosp_fwk/compile_fw_compatconfig.sh"
    [otacerts]="inner/aosp_fwk/compile_fw_otacerts.sh"
)
GROUP_ORDER="framework bcp mainline res compatcfg otacerts"
# res produces no boot-classpath jar (framework-res-package.jar is the resource
# apk under another name), so it alone does not invalidate the boot image.
# compatcfg produces rule XMLs only (Zygote preloads them), never a BCP jar.
# otacerts produces the OTA certificate zip only (an etc file), never a BCP jar.
GROUPS_TOUCHING_BCP="framework bcp mainline"

if [ "${ICU_ONLY:-0}" = "1" ] && [ -z "$GROUP" ]; then
    log_error "--icu-only requires --group=bcp"
    exit 1
fi
if [ -n "$GROUP" ]; then
    if [ "$GROUP" = "all" ]; then
        RUN_GROUPS="$GROUP_ORDER"
    elif [ -n "${GROUP_WRAPPER[$GROUP]:-}" ]; then
        RUN_GROUPS="$GROUP"
    else
        log_error "unknown group: $GROUP (valid: ${!GROUP_WRAPPER[*]} all)"
        exit 1
    fi

    # --icu-only (R-043): only compile_fw_bcp.sh understands it, and it builds no
    # jar, so it is accepted for --group=bcp alone and never marks the boot
    # image as stale.
    if [ "${ICU_ONLY:-0}" = "1" ] && [ "$GROUP" != "bcp" ]; then
        log_error "--icu-only is only valid with --group=bcp (got --group=$GROUP)"
        exit 1
    fi
    GFORWARD=()
    [ "${ICU_ONLY:-0}" = "1" ] && GFORWARD+=(--icu-only)
    [ "$CLEAN" = "1" ] && GFORWARD+=(--clean)
    [ "$DRY_RUN" = "1" ] && GFORWARD+=(--dry-run)
    [ "$PREFLIGHT_ONLY" = "1" ] && GFORWARD+=(--preflight-only)
    GFORWARD+=("-j$JOBS")

    # --- Phase 0 for the group path (2026-08-10 structural fix) ---
    # Phase 0 further down applies the L5 reflection patches AND the
    # src/framework/zygote-x source COPIES into the AOSP tree, but it is gated on
    # NEEDS_AOSP_FW, which only the --target= case loop ever sets.  The
    # --group= path returns before reaching it, so every group build compiled
    # whatever the AOSP tree happened to hold -- src/aosp_patches/ edits and
    # OhZygoteConnection.java changes were silently ignored while the build
    # still returned 0.  Same defect class as the build-graph staleness in
    # build_aosp_lib.sh (tool/compile.md 11) and the objdir staleness in
    # shim_link_so (12): a build mode quietly consuming stale input.
    # apply_aosp_fwk_patches is doubly idempotent (sig marker + per-patch
    # reverse check), so this is a no-op cost once applied.
    if [ "${NO_APPLY:-0}" = "1" ]; then
        log_warn "Phase 0 skipped via --no-apply (assuming AOSP source already patched)"
    else
        log_info "Phase 0: apply AOSP framework L5 reflection patches (group path)"
        source "$SCRIPT_DIR/inner/apply_aosp_fwk_patches.sh"
        apply_aosp_fwk_patches             || { log_error "Phase 0 failed — refusing to build groups from stale AOSP source"; exit 1; }
    fi

    TOUCHED_BCP=0
    for g in $RUN_GROUPS; do
        log_info "===== group: $g ====="
        bash "$SCRIPT_DIR/${GROUP_WRAPPER[$g]}" "${GFORWARD[@]}" \
            || { log_error "group '$g' failed"; exit 1; }
        [ "${ICU_ONLY:-0}" = "1" ] && continue
        case " $GROUPS_TOUCHING_BCP " in *" $g "*) TOUCHED_BCP=1 ;; esac
    done

    if [ "$PREFLIGHT_ONLY" = "1" ]; then
        log_ok "build_aosp_fw: --preflight-only, all group preconditions checked"
        exit 0
    fi

    if [ "$TOUCHED_BCP" = "1" ] && [ "$NO_BOOT_IMAGE" = "0" ]; then
        log_warn "BCP jar(s) rebuilt — auto-triggering build_boot_image.sh"
        BOOT_ARGS=()
        [ "$DRY_RUN" = "1" ] && BOOT_ARGS+=(--dry-run)
        dispatch bash "$SCRIPT_DIR/build_boot_image.sh" "${BOOT_ARGS[@]}"
    elif [ "$TOUCHED_BCP" = "1" ]; then
        log_warn "BCP jar(s) rebuilt but --no-boot-image set — run build_boot_image.sh before deploying"
    fi
    log_ok "build_aosp_fw complete (groups: $RUN_GROUPS)"
    exit 0
fi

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

log_info "build_aosp_fw: targets=${TARGETS[*]} clean=$CLEAN dry_run=$DRY_RUN no_boot_image=$NO_BOOT_IMAGE jobs=$JOBS"

# --- Detect if any selected target is a BCP jar ---
BUILT_BCP=0
for t in "${TARGETS[@]}"; do
    for b in "${BCP_TARGETS[@]}"; do
        if [ "$t" = "$b" ]; then BUILT_BCP=1; break 2; fi
    done
done

export OH_FULL_BUILD_INVOKED=1
FORWARD_ARGS=()
[ "$CLEAN" = "1" ] && FORWARD_ARGS+=(--clean)

# --- Dispatch per target ---
# Phase 1: most AOSP jar targets are co-built by compile_oh_adapter_framework.sh
# (which drives AOSP Soong). Mainline-stubs has a separate path.
NEEDS_AOSP_FW=0
NEEDS_MAINLINE_STUBS=0
NEEDS_FRAMEWORK_JAR=0
NEEDS_BCP_JARS=0
NEEDS_SHARED_LIBS=0
NEEDS_COMPATCFG=0
NEEDS_RES=0
NEEDS_OTACERTS=0
for t in "${TARGETS[@]}"; do
    case "$t" in
        framework.jar)
            NEEDS_AOSP_FW=1; NEEDS_FRAMEWORK_JAR=1 ;;
        # 2026-08-04: core-oj.jar / core-icu4j.jar used to set NEEDS_AOSP_FW and
        # nothing else, i.e. they dispatched to compile_oh_adapter_framework.sh —
        # which produces ONLY oh-adapter-framework.jar and merely consumes these
        # two on its classpath. The targets were named after jars nobody built
        # (same defect class as framework.jar, fixed 2026-07-20). They now route
        # to compile_aosp_bcp_jars.sh, which really builds them.
        bcp-jars|core-oj.jar|core-icu4j.jar)
            NEEDS_BCP_JARS=1 ;;
        mainline-stubs.jar)
            NEEDS_MAINLINE_STUBS=1 ;;
        shared-libs)
            NEEDS_SHARED_LIBS=1 ;;
        compatcfg)
            NEEDS_COMPATCFG=1 ;;
        res)
            NEEDS_RES=1 ;;
        otacerts)
            NEEDS_OTACERTS=1 ;;
    esac
done

# --- Phase 0: 自动 apply AOSP framework L5 反射注入补丁(build 自包含,原则1) ---
# 两层幂等(sig-marker + 逐 patch reverse-check),已应用则秒跳。framework.jar 等 AOSP
# jar 的 L5 注入(ActivityManager/ActivityTaskManager/ActivityThread/WindowManagerGlobal
# 的 Singleton.create() 反射加载 adapter)必须在编 jar 前落到 AOSP 源。源经 repo sync 清空
# 后本脚本即可自带恢复,不再依赖单独跑 restore_after_sync.sh。--no-apply 跳过。
# res also needs it: the patch set includes frameworks/base/core/res/res/values/dimens.xml.patch (status_bar_height),
# so --target=res alone would otherwise build framework-res from unpatched resources (T181).
if [ "${NO_APPLY:-0}" = "1" ]; then
    log_warn "Phase 0 skipped via --no-apply (assuming AOSP source already patched)"
elif [ "$NEEDS_AOSP_FW" = "1" ] || [ "$NEEDS_RES" = "1" ]; then
    log_info "Phase 0: apply AOSP framework L5 reflection patches (apply_aosp_fwk_patches)"
    source "$SCRIPT_DIR/inner/apply_aosp_fwk_patches.sh"
    apply_aosp_fwk_patches || { log_error "Phase 0 failed — refusing to build targets from stale AOSP source"; exit 1; }
fi

# --- Phase 0.5: 真正 Soong 重编 full framework.jar (2026-07-20 结构性缺陷修复) ---
# 此前 --target=framework.jar「名不副实」：只复用现成 out/aosp_fwk/framework.jar 去
# 烘焙 boot image，从不触发 Soong 重编 -> src/aosp_patches/ 下 framework 源码修改
# (如 ViewRootImpl BBQ null-guard) 永远编不进产物 (血训见 build_patch_log 2026-07-20)。
# compile_aosp_framework.sh 用 Soong 精确重编 framework dex jar 并写 out/aosp_fwk/。
# 必须在 Phase 0 (apply patches) 之后、boot image 烘焙 (Phase 2) 之前。
if [ "$NEEDS_FRAMEWORK_JAR" = "1" ]; then
    log_info "Phase 0.5: REAL Soong rebuild of framework.jar (compile_aosp_framework.sh)"
    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_aosp_framework.sh"
fi

# --- Phase 0.7: stock BCP jars (core-oj / core-libart / core-icu4j / okhttp /
# bouncycastle / apache-xml / conscrypt). Before 2026-08-04 nothing in build/
# could produce these seven, yet gen_boot_image.sh bakes every one of them into
# the boot image — a repo sync or a cleaned out/ made them unrecoverable.
if [ "$NEEDS_BCP_JARS" = "1" ]; then
    # 2026-08-06: the builder was renamed to inner/aosp_fwk/compile_fw_bcp.sh in
    # the build/ reorganisation (it is the --group=bcp entry point); this call
    # site still pointed at the old path, which exists on neither side, so any
    # full run died here before the boot image could be re-baked.
    log_info "Phase 0.7: stock AOSP BCP jars (aosp_fwk/compile_fw_bcp.sh)"
    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_fw_bcp.sh" "${FORWARD_ARGS[@]}"
    BUILT_BCP=1
fi

if [ "$NEEDS_MAINLINE_STUBS" = "1" ]; then
    # Phase S: stub-only jar. Self-contained — compiles ONLY the checked-in stub
    # tree (src/framework/aosp-stubs/mainline-stubs/**); no
    # doc/bcp_gap_report.txt or scan_bcp_class_gap.py. Modules already switched to
    # a real AOSP-native jar have their stub .java deleted, so they are NOT here
    # (native XOR stub). Replaces the old gap-driven compile_mainline_real.sh.
    log_info "Dispatching to compile_apex_stubs.sh (Phase S: STUBS ONLY, self-contained)"
    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_apex_stubs.sh" "${FORWARD_ARGS[@]}"
    BUILT_BCP=1
fi

# Phase A: real APEX modules (stub->real-implementation migrations). The module
# list is embedded in compile_apex_module.sh (APEX_MODULES); each is Soong-built
# (apex_available:platform patch + m <mod>.impl) into its own real BCP jar
# out/aosp_fwk/<mod>.jar (a separate APEX bootclasspath jar, AOSP-consistent).
# Counterpart of Phase S above, which builds the stub jar for the modules that
# have NOT been migrated yet (a module is stub XOR real, never both).
# It also runs whenever the adapter jar is built (NEEDS_AOSP_FW, e.g. --target=framework.jar): the adapter jar
# compiles against the complete mainline classpath (apex_classpath), which since R-ADP-074 A-1 (#140) includes
# framework-wifi's class jar, built only here (2026-11-19, r9 build attempt 1; DeepSeek #151).
RAN_PHASE_A=0
if [ "$NEEDS_MAINLINE_STUBS" = "1" ] || [ "$NEEDS_AOSP_FW" = "1" ]; then
    log_info "Dispatching to compile_apex_module.sh (Phase A: real APEX modules)"
    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_apex_module.sh"
    BUILT_BCP=1
    RAN_PHASE_A=1
fi

# The adapter jar: after Phase A (its classpath, above).  Before 2026-11-19 it ran before Phase S/A and a fresh tree
# stopped here with "[mainline-classpath] no complete class jar" (r9 build, attempt 1).
if [ "$NEEDS_AOSP_FW" = "1" ]; then
    log_info "Dispatching to compile_oh_adapter_framework.sh (AOSP Soong jars)"
    dispatch bash "$SCRIPT_DIR/inner/app-bridge/compile_oh_adapter_framework.sh" "${FORWARD_ARGS[@]}"
fi

# Phase X: enforce "native XOR stub" on what Phase S and Phase A just produced.
# Until 2026-07-31 that rule existed only as the comments above ("a module is
# stub XOR real, never both"); nothing checked it, and the registry those
# comments named did not exist. A missed stub deletion puts the same class in
# two BCP jars, where the earlier one wins SILENTLY — and BCP changes get baked
# into the boot image, so the mistake then reaches every App.
# Judgement comes from the jars' actual class sets, not from a hand list.
# It reads every jar of kBootClasspath, which ends in oh-adapter-framework.jar (a missing BCP jar is rc 4), so it
# runs after the adapter jar: it must check this run's jar, never a previous build's (DeepSeek #151).
if [ "$NEEDS_MAINLINE_STUBS" = "1" ] || [ "$RAN_PHASE_A" = "1" ]; then
    log_info "Phase X: BCP native-XOR-stub check (inner/aosp_fwk/check_bcp_stub_xor.sh)"
    if ! dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/check_bcp_stub_xor.sh"; then
        log_error "BCP native XOR stub violated — see above. Refusing to continue:"
        log_error "  a duplicated BCP class resolves silently by jar order and would be"
        log_error "  baked into the boot image."
        exit 1
    fi
fi

# compat-change rule XMLs (Zygote preloads them; no jar, no boot-image change).  The --group path had this group; the
# target path had none, so a default build never produced a rule file that is not tracked in out/ (2026-11-19:
# wifi-compat-config.xml, R-ADP-074 A-1).
if [ "$NEEDS_COMPATCFG" = "1" ]; then
    log_info "Dispatching to compile_fw_compatconfig.sh (compat-change rule XMLs)"
    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_fw_compatconfig.sh" "${FORWARD_ARGS[@]}"
fi

# framework-res-package.jar and otacerts.zip (both deployed, neither a BCP jar, so no boot-image change).  The --group
# path had both groups; the target path had neither, so a default build (BUILD_ORDER step 10) left the tracked copies
# in place (T46 clean-room build, 2026-11-27; T181).
if [ "$NEEDS_RES" = "1" ]; then
    log_info "Dispatching to compile_fw_res.sh (framework-res-package.jar)"
    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_fw_res.sh" "${FORWARD_ARGS[@]}"
fi
if [ "$NEEDS_OTACERTS" = "1" ]; then
    log_info "Dispatching to compile_fw_otacerts.sh (otacerts.zip)"
    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_fw_otacerts.sh" "${FORWARD_ARGS[@]}"
fi

# --- AOSP shared libraries (R-ADP-076): SystemConfig <library> jars, NOT on the boot classpath ---
# build/inner/aosp_shared_libraries.txt; each Soong-built into out/aosp_fwk/<name>.jar.  No boot-image change.
if [ "$NEEDS_SHARED_LIBS" = "1" ]; then
    log_info "Dispatching to compile_shared_libraries.sh (AOSP shared libraries, not BCP)"
    dispatch bash "$SCRIPT_DIR/inner/aosp_fwk/compile_shared_libraries.sh"
fi

log_ok "build_aosp_fw jar build complete: ${TARGETS[*]}"

# --- BCP jar auto-trigger boot-image rebuild ---
if [ "$BUILT_BCP" = "1" ] && [ "$NO_BOOT_IMAGE" = "0" ]; then
    log_warn "BCP jar(s) rebuilt — auto-triggering build_boot_image.sh"
    log_warn "(use --no-boot-image to skip; only safe if you know what you're doing)"
    BOOT_ARGS=()
    [ "$DRY_RUN" = "1" ] && BOOT_ARGS+=(--dry-run)
    dispatch bash "$SCRIPT_DIR/build_boot_image.sh" "${BOOT_ARGS[@]}"
elif [ "$BUILT_BCP" = "1" ] && [ "$NO_BOOT_IMAGE" = "1" ]; then
    log_warn "BCP jar(s) rebuilt but --no-boot-image set — SKIPPING boot-image rebuild"
    log_warn "DEPLOYMENT WILL FAIL on device until you run: bash $SCRIPT_DIR/build_boot_image.sh"
fi

log_ok "build_aosp_fw complete"
