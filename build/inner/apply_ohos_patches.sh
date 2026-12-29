#!/bin/bash
# ============================================================================
# apply_ohos_patches.sh — OH 源 .patch 应用(sourceable 函数库)
# ============================================================================
# 2026-05-27 重构:由独立子进程脚本改为 *sourceable 函数*,由
# restore_after_sync.sh(P2.2)与各 build_*.sh 构建前 `source` 后调用。
# **OH 源准备的唯一真相源**:任一 build 入口在干净源码树上单跑即可把 OH 源
# patch 到可编译态。
#
# 步骤编号见 build/README.txt NUMBERING RULES(2026-11-09 由 B6b/B10/B11 改为 P1-P3):
#   P1 apply_ohos_diff_patches      — OH-mirrored .patch 全列表(两层幂等,见下)
#   P2 apply_ohos_bmgr_sources      — cp android_dexopt_scheduler → bmgr/{include,src}/aot
#   P3 apply_ohos_adapter_sepolicy  — cp zz_adapter_* → selinux_adapter/sepolicy
# build.sh guard 补丁不属于构建产物依赖,留在 restore_after_sync.sh P2.1。
#
# 退役记录(不保留编号):
#   - rs_buffer_reclaim.cpp %u→%zu 格式修复、ets2abc_config.gni value-collision
#     修复:2026-11-02 OH 7.0.0.39 上游已含(R-015),补丁删除,原 no-op 函数于
#     2026-11-09 删除。
#   - 全文件快照 cp 覆盖:2026-07-02 退役(full-vs-patch 双表征漂移,实测丢过
#     base_bundle_installer 的 JSON resize-retry 修复)。OH 文件一律以 .patch 为
#     唯一权威,禁止再引入任何有 .patch 对应物的全文件覆盖。
#   - adapter unified-diff(patch -p0)通道:2026-11-05 唯一条目
#     selinux_adapter/file_contexts.patch 已不存在,appspawn file_contexts 补丁
#     由 P1 主列表应用。
#
# 依赖调用方作用域已定义:
#   变量: ADAPTER_ROOT, OH_ROOT, DRY_RUN
#   函数: run(), log_info(), log_ok(), log_warn()
#
# P1 stages the registered sequence on private copies, then publishes its final
# targets. The marker binds the patch input signature to the published bytes.
# P2 / P3 是 cp(天然幂等)。
# ============================================================================

# 顶层:完整 OH 源准备。restore 与 build 入口都调它。
apply_ohos_patches() {
    # 2026-09-07: patch 应用必须原子 —— 失败即中止,不再 log_warn 后继续。
    # 继续的后果是静默编出不含新改动的陈旧产物(实测两例见下方注释)。
    apply_ohos_diff_patches || return 1
    apply_ohos_bmgr_sources
    apply_ohos_adapter_sepolicy
}

# A C-locale diagnostic is part of the patch result: GNU patch accepts
# line offsets even with --fuzz=0. Reject these before allowing a live apply.
_oh_patch_exact() {
    local output status=0
    output=$(LC_ALL=C patch --verbose --force -F0 --no-backup-if-mismatch "$@" 2>&1) || status=$?
    [ -z "$output" ] || printf '%s\n' "$output"
    if [[ "$output" =~ Hunk[[:space:]]+#[0-9]+.*(offset[[:space:]]|fuzz[[:space:]]) ]]; then
        log_warn "P1: registered OH patch rejected: hunk offset or fuzz"
        return 4
    fi
    return "$status"
}

# The BMS host patches share one file. Rebuild it from a verified snapshot and
# publish only the expected full-file result.
_oh_apply_bms_host_patches() (
    local target="$1" pristine="$2" expected="$3"
    shift 3
    set -o pipefail
    local input_digest before snapshot_digest after temp patch_file
    [ -f "$target" ] && [ ! -L "$target" ] || return 1
    input_digest=$(cat -- "$@" | sha256sum) || return 1
    if [ "${input_digest%% *}" != "464f51cb60b2e3970484d8f56b64ddc8648a2ed729c95e439465c6196a9ba5e2" ]; then
        log_warn "P1: unexpected BMS host patch inputs"
        return 1
    fi
    before=$(sha256sum < "$target") || return 1
    before=${before%% *}
    if [ "$before" = "$expected" ]; then
        return 0
    fi

    local input
    case "$before" in
        "$pristine") input="$target" ;;
        # Recognized M4-03 and main BMS host outputs, each requiring the pristine backup.
        61028ad1727eae334988b095c2fba07a4308e7513210dc1b6a86217648deaa9c|\
20077466e7682252bde6044e59ccbaa1ccfba3c21bd65b531b497ded8add7b4f|\
cb095efd94c5a00a94d224860be49dd00fc97399e4d8bbb1e58e2aef39992e37|\
86e443bf8a7d3868097a8ef0f3527e20520f1647a39be5755422da53a5ee3385|\
1120b9525497625470c3bbd72270ea554d2c0122f0dbb9d2135609617c355c21|\
128beac7470922ce9846808b074548e0c43a86e8f0555bbdaa8261ba970ebff8|\
2c1e2b05f6f9de9dd950a2aba772c39c9c089815196803b66e51d7d370bf35d1|\
86dcc88328d9ad75da506f6973f1ecfb93f99da86b21c51e46e579014efeebc7|\
b8f5e0d0d351eceadbd39ff530c06a67257e8e271e70452e84af42d5b243bbab)
            input="$target.bak" ;;
        *)
            log_warn "P1: unknown BMS host preimage: $target"
            return 1 ;;
    esac
    if [ "${DRY_RUN:-0}" = 1 ]; then
        temp=$(mktemp -d) || return 1
    else
        temp=$(mktemp -d "${target}.m403.XXXXXX") || return 1
    fi
    trap 'rm -rf -- "$temp"' EXIT
    [ -f "$input" ] && [ ! -L "$input" ] || return 1
    cp -p -- "$input" "$temp/pristine" || return 1
    snapshot_digest=$(sha256sum < "$temp/pristine") || return 1
    if [ "${snapshot_digest%% *}" != "$pristine" ]; then
        log_warn "P1: BMS host pristine snapshot mismatch"
        return 1
    fi
    cp -p -- "$temp/pristine" "$temp/patched" || return 1
    for patch_file in "$@"; do
        _oh_patch_exact --dry-run "$temp/patched" < "$patch_file" || return 1
        _oh_patch_exact "$temp/patched" < "$patch_file" || return 1
    done
    after=$(sha256sum < "$temp/patched") || return 1
    [ "${after%% *}" = "$expected" ] || return 1
    after=$(sha256sum < "$target") || return 1
    [ "${after%% *}" = "$before" ] || return 1
    if [ "${DRY_RUN:-0}" != 1 ]; then
        if [ "$input" = "$target" ]; then
            [ ! -L "$target.bak" ] || return 1
            if [ -e "$target.bak" ]; then
                cmp -s -- "$temp/pristine" "$target.bak" || return 1
            else
                ln -- "$temp/pristine" "$target.bak" || return 1
            fi
        fi
        mv -f -- "$temp/patched" "$target" || return 1
    fi
)

apply_ohos_diff_patches() (
    log_info "P1 Apply OH diff patches at full OH-mirrored paths"
    log_info "  ADAPTER_ROOT=$ADAPTER_ROOT  OH_ROOT=$OH_ROOT"

    local OH_DIFF_PATCH_LIST=(
        "base/account/os_account/services/accountmgr/src/osaccount/os_account_manager_service.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/account_helper.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/account_helper.cpp.patch"
        "base/account/os_account/services/accountmgr/BUILD.gn.patch"
        "base/account/os_account/services/accountmgr/include/account_data_storage.h.patch"
        "base/account/os_account/services/accountmgr/include/osaccount/account_delete_coordinator.h.patch"
        "base/account/os_account/services/accountmgr/include/osaccount/iinner_os_account_manager.h.patch"
        "base/account/os_account/services/accountmgr/include/osaccount/os_account_control_file_manager.h.patch"
        "base/account/os_account/services/accountmgr/include/osaccount/os_account_database_operator.h.patch"
        "base/account/os_account/services/accountmgr/include/osaccount/os_account_delete_port.h.patch"
        "base/account/os_account/services/accountmgr/src/account_data_storage.cpp.patch"
        "base/account/os_account/services/accountmgr/include/domain_account/inner_domain_account_manager.h.patch"
        "base/account/os_account/services/accountmgr/src/domain_account/inner_domain_account_manager.cpp.patch"
        "base/account/os_account/services/accountmgr/src/osaccount/account_delete_coordinator.cpp.patch"
        "base/account/os_account/services/accountmgr/src/osaccount/inner_os_account_manager.cpp.patch"
        "base/account/os_account/services/accountmgr/src/osaccount/os_account_control_file_manager.cpp.patch"
        "base/account/os_account/services/accountmgr/src/osaccount/os_account_database_operator.cpp.patch"
        "base/account/os_account/services/accountmgr/src/osaccount/os_account_delete_port.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/BUILD.gn.patch"
        "foundation/bundlemanager/bundle_framework/common/BUILD.gn.patch"
        "foundation/bundlemanager/bundle_framework/common/utils/src/bundle_file_util.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_util.cpp.patch"
        "base/security/access_token/services/accesstokenmanager/main/cpp/include/permission/accesstoken_info_manager.h.patch"
        "base/security/access_token/services/accesstokenmanager/main/cpp/src/database/access_token_db.cpp.patch"
        "base/security/access_token/services/accesstokenmanager/main/cpp/src/permission/accesstoken_info_manager.cpp.patch"
        "base/security/access_token/services/accesstokenmanager/main/cpp/src/service/accesstoken_manager_service.cpp.patch"
        "base/security/access_token/services/accesstokenmanager/main/cpp/include/service/accesstoken_manager_service.h.patch"
        "base/security/access_token/services/accesstokenmanager/idl/IAccessTokenManager.idl.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_storage_interface.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_storage_rdb.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_util.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service_event_handler.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_host_impl.cpp.patch"
        "foundation/communication/ipc/ipc/native/src/core/framework/source/message_parcel.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/ipc/installd_proxy.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/ipc/installd_host.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd_client.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/ipc/installd_proxy.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/ipc/installd_interface.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/ipc/installd_host.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/installd_client.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/installd/installd_host_impl.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_framework_services_ipc_interface_code.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_installer_host.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_stream_installer_host_impl.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.vending-apk.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_manager.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_multiuser_installer.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_user_mgr_host_impl.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_user_mgr_host_impl.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/status_receiver_proxy.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.vending-source.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/base_bundle_installer.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.android-provision.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_storage_rdb.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_state_storage.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/rdb/rdb_data_manager.cpp.patch"
        "foundation/distributeddatamgr/relational_store/frameworks/native/rdb/src/rdb_store_impl.cpp.patch"
        "foundation/distributeddatamgr/relational_store/frameworks/native/rdb/src/sqlite_connection.cpp.patch"
        "third_party/sqlite/src/sqlite3.c.patch"
        "third_party/sqlite/patch/BUILD.gn.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/rdb/rdb_data_manager.h.patch"
        "base/security/access_token/interfaces/innerkits/accesstoken/include/accesstoken_kit.h.patch"
        "base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_kit.cpp.patch"
        "base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_manager_client.cpp.patch"
        "base/security/access_token/interfaces/innerkits/accesstoken/src/accesstoken_manager_client.h.patch"
        "base/security/access_token/interfaces/innerkits/accesstoken/libaccesstoken_sdk.map.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_mgr.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/clone/bundle_clone_installer.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/clone/bundle_clone_installer.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_mgr.gms-m403-snapshot.h.patch"
        # Apply the D2 host patch against its original method offsets before M4-03 adds methods.
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.gms-d2.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.gms-m403-catalogue.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.gms-m403-gsf-self.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.gms-auth-read.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.vending-installer.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.settings-attest.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_permission_mgr.gms-m403-self.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_storage.gms-m403-gsf-self.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/ipc/extract_param.h.patch"
        # 2026-09-18 dexopt P1: ExtractParam gains uid / bundleName / reason (Parcel both ways)
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/ipc/extract_param.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/installd/installd_operator.h.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_operator.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_operator.short-android-bundle.cpp.patch"
        # 2026-11-05 (OH 7.0.0.39): two adapter BundleDirScene values
        # (ADAPTER_COPY_APK_TO_INSTALL_PATH / ADAPTER_REMOVE_ART_PROFILE_DIR) for the
        # installd per-scene path allow-list; used by base_bundle_installer.cpp and
        # admitted by installd_operator.cpp (both patches above / below).
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/installd/installd_constants.h.patch"
        # 2026-09-20 dexopt scheduler: Android bg-dexopt / bm compile triggers (AndroidDexoptScheduler,
        # source copied in by P2 apply_ohos_bmgr_sources; gni adds it to bundle_mgr_source)
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/aot/aot_device_idle_listener.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/aot/aot_handler.cpp.patch"
        "foundation/bundlemanager/bundle_framework/services/bundlemgr/appexecfwk_bundlemgr.gni.patch"
        "base/startup/appspawn/interfaces/innerkits/include/appspawn.h.patch"
        "base/startup/appspawn/modules/module_engine/include/appspawn_msg.h.patch"
        "base/startup/appspawn/interfaces/innerkits/client/appspawn_client.c.patch"
        "base/startup/appspawn/interfaces/innerkits/client/appspawn_client.h.patch"
        "foundation/ability/ability_runtime/services/appmgr/src/app_spawn_client.cpp.patch"
        # 2026-07-23: these three were orphan modifications living only in the ECS
        # source tree with no patch behind them. remote_client_manager.{cpp,h}
        # create the AppSpawnClient("appspawn-x") and expose GetAndroidSpawnClient()
        # -- the sole route by which AMS spawns an Android app through appspawn-x.
        # A single repo sync would have silently removed Android app launching.
        "foundation/ability/ability_runtime/services/appmgr/src/remote_client_manager.cpp.patch"
        "foundation/ability/ability_runtime/services/appmgr/include/remote_client_manager.h.patch"
        # ability_manager_ipc_interface_code.h.patch RETIRED 2026-11-02
        # (update_build_debug_report R-015): it only added START_ABILITY_IN_MISSION
        # = 6200, which nothing sends or handles -- the client routes in-mission
        # starts through StartAbility + the __android_in_mission_id Want marker.
        "base/security/selinux_adapter/sepolicy/ohos_policy/startup/appspawn/system/file_contexts.patch"
        # Match the deployed DAYU600 policy baseline (da472de0) for these
        # services. The stock export substitutes telecom for account access
        # and omits two hiview processdump permissions.
        "base/security/selinux_adapter/sepolicy/ohos_policy/update/updater_sa/system/updater_sa.te.patch"
        "base/security/selinux_adapter/sepolicy/ohos_policy/hiviewdfx/hiview/system/hiview.te.patch"
        # zygote-x property area: gives /dev/__properties__ its own SELinux
        # types (androidprop_file + the two names libc/zygote-x fsetxattr) plus
        # a name-based type_transition, and authorises appspawn on THOSE rather
        # than on dev_file -- scheme B, mirroring AOSP's own model.  The
        # permission set is derived call site by call site, not copied off the
        # avc log (the four measured denials only mark where enforcement first
        # stops).  Design + full derivation + runtime evidence:
        # doc/design/infra/zygote_x_design_v3.html section 3.2.6 (2026-08-05;
        # it closes open point 1 in section 11.3).
        "base/security/selinux_adapter/sepolicy/ohos_policy/startup/appspawn/system/appspawn.te.patch"
        # hap_domain: grant getattr on /data/app.  Adapter-spawned Android
        # processes have no OH app sandbox, so their dataDir is the real
        # /data/app/el2/100/base/<bundle> and chromium's recursive
        # base::CreateDirectory stat()s /data/app on the way down.  `search`
        # (hap_domain.te:68) covers traversal but not stat, so every
        # not-yet-existing directory under the app's own data dir failed to be
        # created.  Rationale and the measured AVC are in the patch header.
        "base/security/selinux_adapter/sepolicy/base/public/hap_domain.te.patch"
        # 2026-11-02: dexopt SELinux base types (dex2oat domain + exec type)
        # and the exec-neverallow exemption for data_app_el1_androidoat, plus the
        # /system/android bind into the system sandbox.  These three patches
        # existed in src/ohos_patches/ but no script ever applied them (applied by
        # hand on the 7.0.0.18 tree) -- a repo sync would have lost them.
        "base/security/selinux_adapter/sepolicy/base/public/type.te.patch"
        "base/security/selinux_adapter/sepolicy/base/public/domain.te.patch"
        # 2026-11-24 (zygote launcher B'): registers the new native_system_domain
        # zygote_launcher (zz_adapter_zygote) in OH's domain baseline, which
        # selinux_check's check_domain.py (BUILD.gn action "selinux_check")
        # compares every native_system_domain type against.  Build-time only;
        # nothing of whitelist/ is installed on the device.
        "base/security/selinux_adapter/sepolicy/whitelist/flex/domain_baseline.json.patch"
        # 2026-11-24 (B′): appspawn's ioctl on the zygote's sockets, which carry zygote_launcher's SID under B′
        # (mirrored from appspawn's self rule, where OH's check_ioctl_xperm.py exempts "self unix_stream_socket"):
        # registered like OH's other unrestricted pairs.  Build-time only.
        "base/security/selinux_adapter/sepolicy/whitelist/ioctl_xperm_whitelist.json.patch"
        # 2026-11-05 (DAYU600): the /system/android bind now patches
        # system-sandbox64.json.  sandbox/BUILD.gn ohos_prebuilt_etc("system-sandbox.json")
        # installs system-sandbox64.json on arm64 (system-sandbox.json only on 32-bit);
        # the DAYU600 device file is byte-identical to the pristine 64-bit source.
        # system-sandbox.json.patch (32-bit source) RETIRED -- it never reached an arm64
        # device.  Copy: bkup/ab_20261105_selinux/.
        "base/startup/init/services/sandbox/system-sandbox64.json.patch"
        # Product config: DAYU600 = wukong100 (update_build_debug_report R-014).
        # vendor/hihope/rk3568/config.json.patch RETIRED 2026-11-02 with the
        # device change.  vendor/revoview/wukong100/config.json.patch RETIRED
        # 2026-11-05 together with build/subsystem_config.json.patch (see
        # below): it only added the oh_adapter subsystem to the product.
        # base/startup/init/services/init/include/init_service.h.patch RETIRED
        # 2026-11-05: it raised MAX_ENV_VALUE 128 -> 1024 "for BOOTCLASSPATH",
        # but MAX_ENV_VALUE is used only by init itself (services/init/*), and this
        # project never rebuilds or deploys init -- the patch never took effect,
        # neither on DAYU200 nor on DAYU600.  appspawn uses its own
        # MAX_ENV_VALUE_LEN (1024).  Copy: bkup/ab_20261105_init_patch/.
        # RS probes RETIRED 2026-11-02 (R-015): rs_surface_render_node /
        # rs_uni_render_visitor / rs_uni_render_processor carried only the
        # 2026-05 helloworld-only diagnostic logs; diagnostics are not migrated.
        # skia OH_SK_* probes RETIRED 2026-11-05: SkCanvas / GrDrawingManager /
        # GrAtlasManager / SmallPathAtlasMgr / AtlasPathRenderer /
        # GrOnFlushResourceProvider carried only the 2026-05-13 musl-hwui
        # fprintf(stderr) diagnostics (the last one a comment only); diagnostics
        # are not migrated.  Copies: bkup/ab_20261105_u56_gfx/skia_probes/.
        # adapter project (2026-05-20 A+B 改造): Android Activity-stack semantics
        # via OH Mission multi-ability mode.  See doc/build_patch_log.html I.A+B.
        # ability_record.cpp.patch RETIRED 2026-11-13: its one line set
        # lifeCycleStateInfo_.missionId inside AbilityRecord::SetMissionId, whose
        # only callers are in mission/mission_list_manager.cpp.  With SceneBoard
        # ENABLED (/etc/sceneboard.config on DAYU600) SubManagersHelper::
        # InitSubManagers creates only the UIAbilityManager, so the line never
        # ran.  Copy: bkup/ab_20261113_ohpatch/.
        # Mission-list group RETIRED 2026-11-05 (DAYU600): mission_list_manager
        # .h/.cpp, mission_ability_record.cpp, mission.h/.cpp, mission_list.cpp only
        # act on the MissionListManager path.  DAYU600 runs SceneBoard, and
        # AbilityManagerService::StartAbilityInner returns through
        # uiAbilityManager->NotifySCBToStartUIAbility() when IsSceneBoardEnabled(),
        # never reaching missionListManager->StartAbility().  The Android
        # Activity-stack semantics they carried must be re-designed on the
        # SceneBoard path (UIAbilityLifecycleManager) -- registered design item, not
        # a placeholder.  Copies: bkup/ab_20261105_ohpatch_retire/.
        # build/ohos/app/app_internal.gni.patch RETIRED 2026-11-05: an rk3568-era
        # gn-gen workaround (js loader deps); the clean 7.0.0.39 wukong100 tree
        # gn-gens and builds without it, and the hunk no longer applies.
        # 2026-05-27: updater/BUILD.gn 注释掉 rk3568 product 不存在的 graphic_utils_lite:utils_lite
        # 依赖 —— gn gen 解析整 product BUILD.gn 图时需要它(updater 虽非本项目构建 target,
        # 但缺此注释 gn gen 整体失败)。原 --- a/ext/updater 组件相对路径导致 -p1 -d OH_ROOT
        # MISSING,已 git diff 重派生为 OH-root 相对(2026-05-27)。
        "foundation/arkui/ui_lite/ext/updater/BUILD.gn.patch"
        # rs_transaction_data.cpp.patch RETIRED 2026-11-02 (R-015): OH 7.0.0.39
        # IsCallingPidValid() itself accepts callingPid <= 0 (async binder), so the
        # client-pid fallback (a documented security relaxation) is no longer
        # needed.  buffer_queue.cpp.patch RETIRED: 2026-05 diagnostic log only.
        # APP_ANDROID -> appspawn-x routing in StartProcess (the only hunk kept).
        # Token-fallback hunk RETIRED 2026-11-13: GetHapTokenIDEx(userId, bundle,
        # appIndex) matches the token the adapter installer registers (atm dump
        # vs bm dump), and a cold start logged the routing line but never the
        # fallback line.  Copy: bkup/ab_20261113_ohpatch/.
        "foundation/ability/ability_runtime/services/appmgr/BUILD.gn.patch"
        "foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp.patch"
        "foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.vending-subproc.cpp.patch"
        # 2026-09-20 (bionic_app_fwk_build_debug_report PI-81): observer fan-out for APP_ANDROID (BUNDLE_TYPE_TO_FILTER_MAP has no entry -> NONE -> every observer dropped)
        "foundation/ability/ability_runtime/services/appmgr/src/app_state_observer_manager.cpp.patch"
        # 2026-05-27 orphan-audit 收口:icu/skia cross-compile 修补(std::div→手写除模;OH
        # clang/musl 缺 std::div(long long) 重载)。历史已应用到 ECS 源但漏列 → repo sync 必丢
        # → libskia_canvaskit 编译断。reverse-check 验证为有效 diff。
        "third_party/icu/icu4c/source/i18n/decimfmt.cpp.patch"
        "third_party/icu/icu4c/source/i18n/number_decimalquantity.cpp.patch"
        # The skia/m133/third_party/externals/icu copies of the same two patches
        # were RETIRED 2026-11-02 (R-015): OH 7.0.0.39 has no externals/icu and
        # skia builds against //third_party/icu, patched by the two lines above.
        # 2026-05-27 orphan-audit:application_info.h 加 BundleType::APP_ANDROID=10(libbms/
        # base_bundle_installer 硬依赖)。已重派生为 OH-root 相对路径。
        "foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/application_info.h.patch"
        # 2026-08-17 dialog window re-parent group RETIRED 2026-11-05
        # (DAYU600): wm_common_inner.h, window_property.cpp,
        # window_node_container.h/.cpp, window_controller.cpp, window_root.cpp all
        # live on the legacy wmserver / WindowProperty chain.  DAYU600 runs
        # SceneBoard (WindowSessionProperty) and ships no libwms.z.so.  The
        # same-token dialog re-parent + home-follow behaviour must be re-designed on
        # the scene_session path -- registered design item, not a placeholder.
        # Copies: bkup/ab_20261105_ohpatch_retire/.
        # build/subsystem_config.json.patch RETIRED 2026-11-05, together with
        # vendor/revoview/wukong100/config.json.patch (the two only make sense as a
        # pair: one registers the oh_adapter subsystem, path "adapter", the other
        # puts it into the product).  The oh_adapter component declares no
        # sub_component / inner_kits, i.e. no build target; the clean 7.0.0.39 tree
        # gn-gened on 2026-11-02 without either patch and has built since.  Keeping
        # them would require $OH_ROOT/adapter plus a root bundle.json just to
        # register an empty component.  Copies: bkup/ab_20261105_oh_adapter_subsys/.
        # musl adapter-libc / loader variant patches (11 entries: BUILD.gn,
        # musl_template.gni, dlfcn.h x2, dynlink.c, pthread_arch.h, tlsdesc.S,
        # pthread_impl.h, pthread_create.c, __init_tls.c, ld-musl-namespace-arm.ini)
        # were RETIRED from this list on 2026-09-14: they belonged to the early
        # direction-2 "adapter libc" route (doc/design/compat/retired/
        # doc/retired/design/compat/direction2_libc_identity_ns_design.html), whose products and patch
        # files were removed on 2026-08-04 (deploy_update.sh retirement note);
        # nothing under build/ (outside retired/) builds the adapter variant.
        # The list kept naming them, and stale ECS copies let the signature
        # fast path report "already applied" until the copies were cleaned.
        # The ECS ~/oh tree still carries them applied (macro-gated, baseline
        # musl byte-identical); reverting + OH out rebuild is a registered
        # follow-up, not a build input.
    )

    local host_impl_rel="foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.cpp"
    local host_expected="59659d773763e67737344996931648d655002f404e2954c5d8359bba7ce2cddc"
    local host_pristine="5af2cae916ec9ad9269889557212c0e08d605cfe3fe5784173252d12c9031538"
    local patch_prefix="$ADAPTER_ROOT/src/ohos_patches/${host_impl_rel%.cpp}"
    local group_patch
    local -a remaining_patches=()
    for group_patch in "${OH_DIFF_PATCH_LIST[@]}"; do
        case "$group_patch" in
            "$host_impl_rel.patch"|"${host_impl_rel%.cpp}.gms-d2.cpp.patch"|"${host_impl_rel%.cpp}.gms-m403-catalogue.cpp.patch"|"${host_impl_rel%.cpp}.gms-m403-gsf-self.cpp.patch"|"${host_impl_rel%.cpp}.gms-auth-read.cpp.patch"|"${host_impl_rel%.cpp}.vending-installer.cpp.patch"|"${host_impl_rel%.cpp}.settings-attest.cpp.patch")
                continue ;;
        esac
        if awk -v target="$host_impl_rel" '
            function patch_path(header, parts, stack, n, level, i, out) {
                n = split(header, parts, "/")
                level = 0
                for (i = 2; i <= n; ++i) {
                    if (parts[i] == "" || parts[i] == ".") continue
                    if (parts[i] == "..") {
                        if (level == 0) return ""
                        --level
                    } else {
                        stack[++level] = parts[i]
                    }
                }
                out = ""
                for (i = 1; i <= level; ++i) out = out (i > 1 ? "/" : "") stack[i]
                return out
            }
            ($1 == "---" || $1 == "+++") && patch_path($2) == target { found = 1 }
            END { exit !found }
        ' "$ADAPTER_ROOT/src/ohos_patches/$group_patch"; then
            log_warn "P1: unregistered patch to BMS host target: $group_patch"
            return 1
        fi
        remaining_patches+=("$group_patch")
    done
    local marker_dir="$OH_ROOT/.adapter_applied"
    local marker="$marker_dir/ohos_service"
    local sig rel targets current recorded= sealed=
    local -a patch_inputs=()
    for rel in "${OH_DIFF_PATCH_LIST[@]}"; do
        patch_inputs+=("$ADAPTER_ROOT/src/ohos_patches/$rel")
    done
    sig=$(
        set -o pipefail
        { printf '%s\n' 'strict-patch-v2' && cat -- "${patch_inputs[@]}"; } | sha256sum
    ) || return 1
    sig=${sig%% *}
    targets=$(
        set -o pipefail
        awk '$1 == "+++" && $2 ~ /^b\// { print substr($2, 3) }' "${patch_inputs[@]}" | LC_ALL=C sort -u
    ) || return 1
    [ -n "$targets" ] || return 1
    _oh_target_digest() (
        set -o pipefail
        cd "$1" || return 1
        printf '%s\n' "$targets" | while IFS= read -r target; do
            [ -f "$target" ] && [ ! -L "$target" ] || exit 1
            sha256sum -- "$target" || exit 1
        done | sha256sum
    )
    if [ -f "$marker" ]; then
        recorded=$(cat -- "$marker") || return 1
        if [[ "$recorded" == "$sig:"* ]]; then
            sealed=${recorded#*:}
            current=$(_oh_target_digest "$OH_ROOT") || return 1
            if [ "$sealed" = "${current%% *}" ]; then
                log_ok "P1: verified all registered OH patch targets"
                return 0
            fi
        fi
    fi

    local stage target input snapshot probe rc temp path
    local -A next_files=() rollback_files=()
    local -a temps=() published=()
    stage=$(mktemp -d) || return 1
    _oh_clear_patch_stage() {
        rm -rf -- "$stage"
        if [ "${#temps[@]}" -gt 0 ]; then
            rm -f -- "${temps[@]}"
        fi
    }
    trap _oh_clear_patch_stage EXIT
    mkdir -p "$stage/before" "$stage/next" || return 1

    while IFS= read -r target; do
        input="$OH_ROOT/$target"
        snapshot="$stage/before/$target"
        mkdir -p -- "${snapshot%/*}" "$stage/next/${target%/*}" || return 1
        if [ -e "$input" ] || [ -L "$input" ]; then
            [ -f "$input" ] && [ ! -L "$input" ] || return 1
            cp -p -- "$input" "$snapshot" || return 1
        fi
        if [ -e "$input.bak" ] || [ -L "$input.bak" ]; then
            [ -f "$input.bak" ] && [ ! -L "$input.bak" ] || return 1
            if [ "$target" = "$host_impl_rel" ]; then
                cp -p -- "$input.bak" "$stage/next/$target.bak" || return 1
            else
                cp -p -- "$input.bak" "$stage/next/$target" || return 1
                continue
            fi
        fi
        if [ -f "$snapshot" ]; then
            cp -p -- "$snapshot" "$stage/next/$target" || return 1
        fi
    done <<< "$targets"

    # The hash-pinned host group retains its authorization on the staged input.
    DRY_RUN=0 _oh_apply_bms_host_patches "$stage/next/$host_impl_rel" "$host_pristine" "$host_expected" \
        "$patch_prefix.cpp.patch" "$patch_prefix.gms-d2.cpp.patch" "$patch_prefix.gms-m403-catalogue.cpp.patch" \
        "$patch_prefix.gms-m403-gsf-self.cpp.patch" "$patch_prefix.gms-auth-read.cpp.patch" \
        "$patch_prefix.vending-installer.cpp.patch" "$patch_prefix.settings-attest.cpp.patch" || return 1

    for rel in "${remaining_patches[@]}"; do
        input="$ADAPTER_ROOT/src/ohos_patches/$rel"
        rc=0
        probe=$(_oh_patch_exact --dry-run -p1 -d "$stage/next" < "$input") || rc=$?
        case "$rc" in
            0) _oh_patch_exact -p1 -d "$stage/next" < "$input" || return 1 ;;
            1)
                # A single patch already present without a backup may still be
                # proved at its exact position by reversing it in dry-run.
                _oh_patch_exact -R --dry-run -p1 -d "$stage/next" < "$input" || return 1
                ;;
            *)
                printf '%s\n' "$probe"
                log_warn "P1: refusing registered patch: $rel"
                return 1
                ;;
        esac
    done

    # Check the complete prepared roster before any live target or backup write.
    while IFS= read -r target; do
        [ -f "$stage/next/$target" ] && [ ! -L "$stage/next/$target" ] || return 1
        input="$OH_ROOT/$target"
        snapshot="$stage/before/$target"
        if [ -f "$snapshot" ]; then
            [ ! -L "$input" ] && cmp -s -- "$snapshot" "$input" || return 1
            if [ "$target" != "$host_impl_rel" ] && [ -f "$input.bak" ] &&
               ! cmp -s -- "$snapshot" "$input.bak" && ! cmp -s -- "$snapshot" "$stage/next/$target"; then
                log_warn "P1: refusing to overwrite an unrecognized OH source: $target"
                return 1
            fi
        else
            [ ! -e "$input" ] && [ ! -L "$input" ] || return 1
        fi
    done <<< "$targets"
    current=$(_oh_target_digest "$stage/next") || return 1
    if [ -n "$sealed" ] && [ "$sealed" != "${current%% *}" ]; then
        log_warn "P1: registered OH patch targets changed after exact apply"
        return 1
    fi
    if [ "${DRY_RUN:-0}" = 1 ]; then
        log_ok "P1: verified exact OH patch sequence in dry-run"
        return 0
    fi

    # Prepare replacement and rollback in their final directories before
    # modifying any live target.
    while IFS= read -r target; do
        input="$OH_ROOT/$target"
        snapshot="$stage/before/$target"
        [ ! -L "$input" ] || return 1
        if [ -f "$snapshot" ]; then
            cmp -s -- "$snapshot" "$input" || return 1
            if cmp -s -- "$snapshot" "$stage/next/$target"; then
                continue
            fi
            temp=$(mktemp "${input}.rollback.XXXXXX") || return 1
            temps+=("$temp")
            cp -p -- "$snapshot" "$temp" || return 1
            rollback_files["$target"]="$temp"
        else
            [ ! -e "$input" ] || return 1
        fi
        temp=$(mktemp "${input}.patch.XXXXXX") || return 1
        temps+=("$temp")
        cp -p -- "$stage/next/$target" "$temp" || return 1
        next_files["$target"]="$temp"
    done <<< "$targets"

    local marker_temp
    mkdir -p -- "$marker_dir" || return 1
    [ ! -L "$marker" ] && { [ ! -e "$marker" ] || [ -f "$marker" ]; } || return 1
    marker_temp=$(mktemp "$marker_dir/.ohos_service.XXXXXX") || return 1
    temps+=("$marker_temp")
    printf '%s\n' "$sig:${current%% *}" > "$marker_temp" || return 1

    _oh_rollback_publish() {
        local entry saved
        for entry in "${published[@]}"; do
            saved=${rollback_files[$entry]:-}
            if [ -n "$saved" ]; then
                mv -f -- "$saved" "$OH_ROOT/$entry" || log_warn "P1: restore failed: $entry"
            else
                rm -f -- "$OH_ROOT/$entry" || log_warn "P1: remove failed: $entry"
            fi
        done
        return 1
    }

    while IFS= read -r target; do
        path=${next_files[$target]:-}
        [ -n "$path" ] || continue
        input="$OH_ROOT/$target"
        temp=${rollback_files[$target]:-}
        if [ -n "$temp" ]; then
            if [ -L "$input.bak" ]; then
                _oh_rollback_publish
                return 1
            fi
            if [ ! -e "$input.bak" ] && ! ln -- "$temp" "$input.bak"; then
                _oh_rollback_publish
                return 1
            fi
        fi
        if ! mv -f -- "$path" "$input"; then
            _oh_rollback_publish
            return 1
        fi
        published+=("$target")
    done <<< "$targets"

    # A complete readback is required before the new marker can authorize a skip.
    while IFS= read -r target; do
        if [ -L "$OH_ROOT/$target" ] || ! cmp -s -- "$stage/next/$target" "$OH_ROOT/$target"; then
            _oh_rollback_publish
            return 1
        fi
    done <<< "$targets"
    if [ -L "$marker" ] || ! mv -f -- "$marker_temp" "$marker"; then
        _oh_rollback_publish
        return 1
    fi
    log_ok "P1: verified exact OH patch sequence and published targets"
)

# ============================================================================
# P2 — 把 adapter 自有的 bundlemgr 源码投放进 bmgr/{include,src}/aot/
# (gn 禁跨组件 include,libbms 编译期需就地);cp 天然幂等。
# 2026-07-01: adapter_apk_install_minimal.cpp 已删除(死代码)。
# 2026-09-20: apk_manifest_parser.{h,cpp} 的投放已退役 —— ECS 核实其不在任何
# .gn/.gni 源列表、无人 include(apk_installation_design_v3 的处置规则),
# 现只投放 android_dexopt_scheduler.{h,cpp}(dexopt 调度器)。
# ============================================================================
apply_ohos_bmgr_sources() {
    log_info "P2 Deploy adapter-owned bundlemgr sources into bundlemgr/{include,src}/aot/"
    local BMS_DIR="$OH_ROOT/foundation/bundlemanager/bundle_framework/services/bundlemgr"
    if [ ! -d "$BMS_DIR/src" ]; then
        log_warn "P2 skipped — $BMS_DIR/src not found"
        return 0
    fi
    # AndroidDexoptScheduler (BMS-side bg-dexopt / bm compile trigger, dexopt design
    # 5.3/5.4) lives canonically in src/framework/app-bridge/package-manager/bms/ and is
    # copied beside the OH aot sources; appexecfwk_bundlemgr.gni.patch lists the .cpp.
    local ADS_SRC_DIR="$ADAPTER_ROOT/src/framework/app-bridge/package-manager/bms"
    if [ -f "$ADS_SRC_DIR/android_dexopt_scheduler.h" ] && [ -f "$ADS_SRC_DIR/android_dexopt_scheduler.cpp" ]; then
        run "cp \"$ADS_SRC_DIR/android_dexopt_scheduler.h\" \"$BMS_DIR/include/aot/android_dexopt_scheduler.h\""
        run "cp \"$ADS_SRC_DIR/android_dexopt_scheduler.cpp\" \"$BMS_DIR/src/aot/android_dexopt_scheduler.cpp\""
        log_ok "P2: android_dexopt_scheduler.{h,cpp} deployed into bundlemgr/{include,src}/aot/"
    else
        log_warn "P2: android_dexopt_scheduler.{h,cpp} missing under $ADS_SRC_DIR"
    fi
}

# ============================================================================
# P3 — 把 adapter 自建的 sepolicy 全文件投放进 selinux_adapter/sepolicy/
# (2026-09-10 新增)。
#
# 为什么需要它：zz_adapter_dexopt/ 这个目录上游 OH 根本不存在，无从"打补丁"，只能
# 以整份文件存在于 src/ohos_patches/ 下。而全文件此前没有任何投放通道 —— 全文件
# 快照通道已于 2026-07-02 退役清空，P2 是硬编码的两件 bmgr 源码。结果是 09-08 手工
# cp 进 ~/oh 之后，仓库侧再改就同步不过去：2026-09-10 实测 dex2oat.te 新增 5 条
# allow，重编出的 policy.31 md5 一字未变 (24f52134)，因为编译器读的是 ~/oh 里的旧副本。
#
# 边界（与全文件快照的禁令不冲突）：只投放"上游没有、且没有 .patch 对应物"的文件。
# appspawn/system/file_contexts 同时存在整份与 .patch 两种表征，属 full-vs-patch
# 漂移形态，此处不投放，由 patch 通道负责。
# ============================================================================
apply_ohos_adapter_sepolicy() {
    log_info "P3 Deploy adapter-owned sepolicy files into selinux_adapter/sepolicy/"
    local SEPOLICY_SRC="$ADAPTER_ROOT/src/ohos_patches/base/security/selinux_adapter/sepolicy"
    local SEPOLICY_DST="$OH_ROOT/base/security/selinux_adapter/sepolicy"
    if [ ! -d "$SEPOLICY_DST" ]; then
        log_warn "P3 skipped — $SEPOLICY_DST not found"
        return 0
    fi
    local rel src dst n=0
    # zz_adapter_compat (2026-11-09, R-OH-003): factory rules the .39 sources
    # dropped (faultloggerd -> toybox_exec), restored so our policy is a strict
    # superset of the device's factory policy.
    # zz_adapter_etc (R-ADP-077, HOLD until the next P2 deploy): /system/android/etc/permissions -> system_etc_file.
    # zz_adapter_zygote (2026-11-24, B′): the zygote launcher's domain and exec type
    # (zygote-env-phase2 design; zygote_launcher.te header).
    # zz_adapter_media (2026-09-20): av_codec_service <- normal_hap fd use, the
    # release-fence transfer an app-side TextureView consumer needs
    # (video_decode_adapter_design_v3.html ch7 / the .te header).
    # zz_adapter_appdata (2026-11-25, T91): normal_hap -> appdat named FIFOs, the
    # Realm condition variables under files/.realm.temp (normal_hap.te header).
    for rel in ohos_policy/zz_adapter_dexopt/public/type.te ohos_policy/zz_adapter_dexopt/system/dex2oat.te ohos_policy/zz_adapter_dexopt/system/file_contexts                ohos_policy/zz_adapter_media/system/av_codec_service.te                ohos_policy/zz_adapter_compat/system/faultloggerd.te                ohos_policy/zz_adapter_zygote/public/type.te ohos_policy/zz_adapter_zygote/system/zygote_launcher.te ohos_policy/zz_adapter_zygote/system/file_contexts                ohos_policy/zz_adapter_appdata/system/normal_hap.te                ohos_policy/zz_adapter_etc/system/file_contexts; do
        src="$SEPOLICY_SRC/$rel"
        dst="$SEPOLICY_DST/$rel"
        if [ ! -f "$src" ]; then
            log_warn "P3: missing source $src"
            continue
        fi
        run "mkdir -p ${dst%/*}"
        run "cp $src $dst"
        n=$((n+1))
    done
    log_ok "P3: $n adapter sepolicy file(s) deployed into $SEPOLICY_DST"
}
