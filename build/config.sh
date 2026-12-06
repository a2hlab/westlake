#!/bin/bash
# config.sh - Shared build configuration for Android-OH Adapter project
#
# Source this file from other build scripts:
#   source "$(dirname "$0")/config.sh"

# ============================================================
# Paths (can be overridden by environment or command-line args)
# ============================================================

# Adapter project root (auto-detected from this script's location)
export ADAPTER_ROOT="${ADAPTER_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

# Source roots (override via OH_ROOT and AOSP_ROOT environment variables)
OH_ROOT="${OH_ROOT:-$HOME/oh}"
AOSP_ROOT="${AOSP_ROOT:-$HOME/aosp}"

# OH product configuration
# Target: DAYU600 (Unisoc UMS9620), arm64, OH 7.0.0.39.  Used as
# `--product-name wukong100` in build.sh (vendor/revoview/wukong100;
# update_build_debug_report R-014).  The artifact maps below still describe the
# rk3568 out/ layout and are re-checked after the first wukong100 build.
OH_PRODUCT_NAME="${OH_PRODUCT_NAME:-wukong100}"

# OH output directory: $OH_ROOT/out/<product_name>
detect_oh_output_dir() {
    local dir="$OH_ROOT/out/$OH_PRODUCT_NAME"
    if [ -d "$dir" ]; then
        echo "$dir"
        return
    fi
    # Default: use product name, will be created by build
    echo "$dir"
}

# Adapter output directory
ADAPTER_OUT="$ADAPTER_ROOT/out"

# ============================================================
# OH build targets
# ============================================================

# System service ninja targets (all .so that OH patches produce)
# 2026-11-09 (R-OH-002): only libraries that adapter patches change.
# scene_session / scene_session_manager (window_manager patches retired with
# SceneBoard, R-061) and the unpatched graphic stack (graphic_2d part +
# skia_canvaskit, whole-stack replacement candidate dropped by user decision)
# are no longer built or collected.
OH_SERVICE_TARGETS=(abilityms libappms libbms native_rdb sqlite libaccesstoken_sdk accesstoken_manager_service libappexecfwk_common)

# GN args
OH_GN_ARGS="allow_sanitize_debug=true"

# Artifact paths (relative to OH output dir). Complete set of OH-built .so
# deployed by deploy/deploy_update.sh + deploy/deploy_all_init.sh.
# Paths verified against ~/oh/out/rk3568/ on 2026-04-17 (OH V7.0.0.18 / rk3568).
#
# Consumed by build_ohos_service.sh (post-build collect loop -> out/oh-service/)
# and deploy/deploy_update.sh. Every OH .so that deploy pushes MUST have an
# entry here — the 2026-05-12 post-mortem (3 .so drifted for ~3 weeks
# via ad-hoc scp routes bypassing this map) is the standing reason.
declare -A OH_ARTIFACTS
OH_ARTIFACTS[libabilityms.z.so]="ability/ability_runtime/libabilityms.z.so"
# 2026-11-05 (DAYU600): libmission_list / libwms / libwmutil entries removed.
# Their adapter patches (mission-list group, dialog re-parent group) were
# retired because DAYU600 runs SceneBoard; without patches they would only be the
# stock 7.0.0.39 build, so they are no longer built, collected or deployed.
OH_ARTIFACTS[libappms.z.so]="ability/ability_runtime/libappms.z.so"
OH_ARTIFACTS[libaccountmgr.z.so]="account/os_account/libaccountmgr.z.so"
OH_ARTIFACTS[libbms.z.so]="bundlemanager/bundle_framework/libbms.z.so"
OH_ARTIFACTS[libnative_rdb.z.so]="distributeddatamgr/relational_store/libnative_rdb.z.so"
OH_ARTIFACTS[libsqlite.z.so]="thirdparty/sqlite/libsqlite.z.so"
OH_ARTIFACTS[libaccesstoken_sdk.z.so]="security/access_token/libaccesstoken_sdk.z.so"
OH_ARTIFACTS[libaccesstoken_manager_service.z.so]="security/access_token/libaccesstoken_manager_service.z.so"
# 2026-11-09 (R-OH-002): libscene_session / libscene_session_manager /
# librender_service_base / libskia_canvaskit entries removed with their targets
# (unpatched OH libraries are not collected; see OH_SERVICE_TARGETS above).
# 2026-05-27: collect-map 缺口收口。以下 3 个是 deploy 脚本会推、且在 ~/oh/out 编出来、
# 但此前不在 OH_ARTIFACTS 的部署文件 -> collect_build_artifacts.sh 从未拷到 out/oh-service/，
# 只靠本机历史 collect/手动留底（违反一键恢复：本机丢了 ECS 无从重建）。源路径均经 md5 核验。
# libinstalls / libappexecfwk_common 是 OH .z.so；file_contexts 是 selinux_adapter 产物
# (621 行 = 618 factory + 3 adapter)，由 deploy_update.sh:697 推到设备。
# 注：policy.31 不纳入——无任何 deploy 脚本引用，属本机 leftover（非部署文件）。
OH_ARTIFACTS[libinstalls.z.so]="bundlemanager/bundle_framework/libinstalls.z.so"
OH_ARTIFACTS[libappspawn_client.z.so]="startup/appspawn/libappspawn_client.z.so"
OH_ARTIFACTS[libappexecfwk_common.z.so]="bundlemanager/bundle_framework/libappexecfwk_common.z.so"
OH_ARTIFACTS[file_contexts]="obj/base/security/selinux_adapter/file_contexts"
# system-sandbox.json 不进 OH_ARTIFACTS：它是 ohos_prebuilt_etc 的纯拷贝，安装件
# 就是源码树里那份（2026-09-10 实测 pristine 源与 packages/ 安装件、设备出厂件三方
# md5 同为 4c4d9d0e），而 OH_ARTIFACTS 的路径都相对 $OH_OUT 解析，塞进来会让 collect
# 循环去拿一份永远不含我方 patch 的旧件。改由 inner/oh-service/collect_sandbox_config.sh
# 从源码树收集（带 patch 存在性校验 + JSON 合法性校验）。

# Unstripped artifact paths (not all .so have unstripped — script skips missing)
declare -A OH_ARTIFACTS_UNSTRIPPED
OH_ARTIFACTS_UNSTRIPPED[libabilityms.z.so]="lib.unstripped/ability/ability_runtime/libabilityms.z.so"
OH_ARTIFACTS_UNSTRIPPED[libappms.z.so]="lib.unstripped/ability/ability_runtime/libappms.z.so"
OH_ARTIFACTS_UNSTRIPPED[libappspawn_client.z.so]="lib.unstripped/startup/appspawn/libappspawn_client.z.so"
OH_ARTIFACTS_UNSTRIPPED[libaccountmgr.z.so]="lib.unstripped/account/os_account/libaccountmgr.z.so"
OH_ARTIFACTS_UNSTRIPPED[libbms.z.so]="lib.unstripped/bundlemanager/bundle_framework/libbms.z.so"
OH_ARTIFACTS_UNSTRIPPED[libnative_rdb.z.so]="lib.unstripped/distributeddatamgr/relational_store/libnative_rdb.z.so"
OH_ARTIFACTS_UNSTRIPPED[libsqlite.z.so]="lib.unstripped/thirdparty/sqlite/libsqlite.z.so"
OH_ARTIFACTS_UNSTRIPPED[libaccesstoken_sdk.z.so]="lib.unstripped/security/access_token/libaccesstoken_sdk.z.so"
OH_ARTIFACTS_UNSTRIPPED[libaccesstoken_manager_service.z.so]="lib.unstripped/security/access_token/libaccesstoken_manager_service.z.so"
# (scene_session / render_service_base / skia_canvaskit entries removed 2026-11-09, R-OH-002)
# 2026-05-27 collect-map 缺口收口（与上方 OH_ARTIFACTS 配套；file_contexts 无 unstripped 不列）
OH_ARTIFACTS_UNSTRIPPED[libinstalls.z.so]="lib.unstripped/bundlemanager/bundle_framework/libinstalls.z.so"
OH_ARTIFACTS_UNSTRIPPED[libappexecfwk_common.z.so]="lib.unstripped/bundlemanager/bundle_framework/libappexecfwk_common.z.so"

# ============================================================
# Patch file mappings
# ============================================================

# OH_BUILD_PATCHES + OH_FULL_FILE_REPLACEMENTS + OH_DIFF_PATCHES + OH_FUNC_PATCH_DIRS
# dicts REMOVED 2026-05-21 in Phase 7. All OH-side patches now use single mechanism:
# inner/apply_ohos_patches.sh P1 OH_DIFF_PATCH_LIST (full OH-mirrored path .patch files).
# apply_oh_patches.sh retired.

# Patch applied marker file (still referenced by some legacy code paths)
PATCH_MARKER="$OH_ROOT/.adapter_patches_applied"

# ============================================================
# Logging utilities
# ============================================================

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info()  { echo -e "${BLUE}[INFO]${NC}  $*"; }
log_ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# run() — DRY_RUN-aware executor (2026-05-27). 满足 inner/apply_*.sh 组件函数从 build_*.sh
# 调用时的契约(它们用 run 做实际 apply,以支持 --dry-run)。restore_after_sync.sh / deploy
# 各自定义了同名 run(),source 顺序使其本地版生效,不受此影响。
run() {
    if [ "${DRY_RUN:-0}" = "1" ]; then
        echo -e "${BLUE}[DRY]${NC}   $*"
    else
        eval "$@"
    fi
}

# ============================================================
# Prerequisite checks
# ============================================================

check_oh_source() {
    if [ ! -d "$OH_ROOT/build" ] || [ ! -f "$OH_ROOT/build.sh" ]; then
        log_error "OH source not found at $OH_ROOT"
        log_error "Set OH_ROOT or pass --oh-root=PATH"
        return 1
    fi
    log_ok "OH source found at $OH_ROOT"
}

# ensure_gn_import_whitelist() — repair OH gn's CWD-relative whitelist lookup.
#
# OH's custom gn ($OH_ROOT/prebuilts/build-tools/linux-x86/bin/gn, driven by
# ohos_components_support=true in .gn plus ohos_components_checktype=4 /
# ohos_interception_rule_switch=1023 that hb hardcodes for rk3568 —
# build/hb/resolver/build_args_resolver.py:466-469) enforces a "not allow import
# other gni" rule and reads its exemption list from
# $OH_ROOT/build/component_compilation_whitelist.json. That list DOES contain
#     "//build/config/": ["//device/board/hihope/rk3568/config.gni"]
# which is exactly the import at //build/config/BUILDCONFIG.gn:731.
#
# The bug: gn opens the whitelist through CWD-RELATIVE paths, not source-root
# relative. strace of that same gn binary (2026-08-05) shows three candidates:
#   CWD=$OH_ROOT            -> "out/rk3568/component_compilation_whitelist.json" ENOENT
#                              "out/products_ext/component_compil...json"        ENOENT
#                              "build/component_compilation_whitelist.json"      = fd 3 (OK)
#   CWD=$OH_ROOT/out/rk3568 -> "./component_compilation_whitelist.json"          ENOENT
#                              "out/products_ext/component_compil...json"        ENOENT
#                              "build/component_compilation_whitelist.json"      ENOENT
# i.e. from the build dir the whitelist comes up EMPTY.
#
# hb always runs gn from $OH_ROOT, so a normal build.sh gen works. But ninja's
# own regeneration edge ("rule gn" that gn writes into build.ninja) runs
#     cd out/<product> && gn --root=../.. -q --regeneration gen .
# with CWD = the build dir. The whitelist is then empty and the FIRST
# whitelisted import in the tree (BUILDCONFIG.gn:731) is rejected. Worse, in
# --regeneration mode gn writes the ~604-byte bootstrap stub over build.ninja
# BEFORE failing, so a single auto-regeneration destroys the entire 57 MB /
# 132k-target graph. That is exactly what happened on 2026-08-05 11:33, and it
# is triggered by any BUILD.gn/.gni edit — routine in this project.
#
# Fix: put the whitelist at candidate #1, which resolves to the SAME file under
# both CWDs ("out/<product>/..." seen from $OH_ROOT, "./..." seen from the build
# dir). Idempotent symlink, costs nothing when already correct. Must be called
# AFTER any --clean (which rm -rf's the out dir).
ensure_gn_import_whitelist() {
    local src="$OH_ROOT/build/component_compilation_whitelist.json"
    local dst="$OH_ROOT/out/$OH_PRODUCT_NAME/component_compilation_whitelist.json"
    if [ ! -f "$src" ]; then
        log_warn "gn import whitelist source missing: $src — skipping gn-regeneration fix"
        return 0
    fi
    mkdir -p "$(dirname "$dst")"
    if [ -L "$dst" ] && [ "$(readlink -f "$dst")" = "$(readlink -f "$src")" ]; then
        log_ok "gn import whitelist already linked into out/$OH_PRODUCT_NAME/"
        return 0
    fi
    ln -sfn "$src" "$dst"
    log_ok "gn import whitelist linked: $dst -> $src (unblocks ninja gn-regeneration)"
}

check_disk_space() {
    local avail_gb
    avail_gb=$(df -BG "$OH_ROOT" | awk 'NR==2{print $4}' | tr -d 'G')
    if [ "$avail_gb" -lt 50 ]; then
        log_warn "Low disk space: ${avail_gb}GB available (recommend >50GB)"
    else
        log_ok "Disk space: ${avail_gb}GB available"
    fi
}

check_prerequisites() {
    check_oh_source || return 1
    check_disk_space

    if ! command -v ccache &>/dev/null; then
        log_warn "ccache not found - build will be slower"
    fi

    # Check OH Python has pyyaml
    local oh_python="$OH_ROOT/prebuilts/python/linux-x86/3.11.4/bin/python3"
    if [ -x "$oh_python" ]; then
        if ! "$oh_python" -c "import yaml" 2>/dev/null; then
            log_warn "pyyaml not installed in OH Python - installing..."
            "$oh_python" -m pip install pyyaml -q
        fi
    fi

    # Check autotools (needed by libnl)
    if ! command -v autoreconf &>/dev/null; then
        log_warn "autotools not found - installing..."
        apt-get install -y autoconf automake libtool -q 2>/dev/null || true
    fi

    # Create prebuilt SDK dir to skip SDK build
    mkdir -p "$OH_ROOT/prebuilts/ohos-sdk/linux/23"
}
