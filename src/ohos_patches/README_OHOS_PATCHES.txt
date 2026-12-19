src/ohos_patches/ -- OpenHarmony source patches of the Android-OH adapter
==========================================================================
Baseline: OH 7.0.0.39, product wukong100 (DAYU600, arm64, SceneBoard).
Inventory as of 2026-11-13: 36 .patch files + 5 whole files (sepolicy).
Every path below mirrors the OH source tree ($OH_ROOT = ~/oh on ECS).

HOW THEY ARE APPLIED
--------------------
Single entry: build/inner/apply_ohos_patches.sh (sourceable)
  P1  apply_ohos_patches            -- every .patch in OH_DIFF_PATCH_LIST
                                       (35 entries; -p1 -d $OH_ROOT; original
                                       backed up as <file>.adapter_orig first)
  P3  apply_ohos_adapter_sepolicy   -- cp the 5 whole zz_adapter_* files into
                                       $OH_ROOT/base/security/selinux_adapter/sepolicy
Callers: build/build_ohos_service.sh Phase 0, build/restore_after_sync.sh P2.2.
build/build.sh.patch is NOT in that list: restore_after_sync.sh applies it
itself (step before P2.2) because it guards the OH build entry.
The list in apply_ohos_patches.sh is authoritative.  Adding a patch = add the
file here AND an entry in OH_DIFF_PATCH_LIST; retiring one = remove both and
keep a copy under bkup/.

Legend for FILE NOTES: [hunk count, or "whole file"; applied by P1 / P3 / restore].

TREE
----
ohos_patches/
├── base/
│   ├── security/selinux_adapter/sepolicy/
│   │   ├── base/public/
│   │   │   ├── domain.te.patch
│   │   │   ├── hap_domain.te.patch
│   │   │   └── type.te.patch
│   │   └── ohos_policy/
│   │       ├── startup/appspawn/system/
│   │       │   ├── appspawn.te.patch
│   │       │   └── file_contexts.patch
│   │       ├── zz_adapter_compat/system/
│   │       │   └── faultloggerd.te
│   │       ├── zz_adapter_dexopt/
│   │       │   ├── public/
│   │       │   │   └── type.te
│   │       │   └── system/
│   │       │       ├── dex2oat.te
│   │       │       └── file_contexts
│   │       └── zz_adapter_media/system/
│   │           └── av_codec_service.te
│   └── startup/
│       ├── appspawn/
│       │   ├── interfaces/innerkits/
│       │   │   ├── client/
│       │   │   │   ├── appspawn_client.c.patch
│       │   │   │   └── appspawn_client.h.patch
│       │   │   └── include/
│       │   │       └── appspawn.h.patch
│       │   └── modules/module_engine/include/
│       │       └── appspawn_msg.h.patch
│       └── init/services/sandbox/
│           └── system-sandbox64.json.patch
├── build/
│   └── build.sh.patch
├── foundation/
│   ├── ability/ability_runtime/services/appmgr/
│   │   ├── include/
│   │   │   └── remote_client_manager.h.patch
│   │   └── src/
│   │       ├── app_mgr_service_inner.cpp.patch
│   │       ├── app_spawn_client.cpp.patch
│   │       ├── app_state_observer_manager.cpp.patch
│   │       └── remote_client_manager.cpp.patch
│   ├── arkui/ui_lite/ext/updater/
│   │   └── BUILD.gn.patch
│   └── bundlemanager/bundle_framework/
│       ├── common/
│       │   ├── BUILD.gn.patch
│       │   └── utils/src/
│       │       └── bundle_file_util.cpp.patch
│       ├── interfaces/inner_api/appexecfwk_base/include/
│       │   └── application_info.h.patch
│       └── services/bundlemgr/
│           ├── BUILD.gn.patch
│           ├── appexecfwk_bundlemgr.gni.patch
│           ├── include/
│           │   ├── installd/
│           │   │   ├── installd_constants.h.patch
│           │   │   └── installd_operator.h.patch
│           │   └── ipc/
│           │       └── extract_param.h.patch
│           └── src/
│               ├── aot/
│               │   ├── aot_device_idle_listener.cpp.patch
│               │   └── aot_handler.cpp.patch
│               ├── base_bundle_installer.cpp.patch
│               ├── bundle_data_mgr.cpp.patch
│               ├── bundle_installer.cpp.patch
│               ├── bundle_stream_installer_host_impl.cpp.patch
│               ├── bundle_util.cpp.patch
│               ├── installd/
│               │   └── installd_operator.cpp.patch
│               └── ipc/
│                   └── extract_param.cpp.patch
└── third_party/icu/icu4c/source/i18n/
    ├── decimfmt.cpp.patch
    └── number_decimalquantity.cpp.patch

FILE NOTES (same order as the tree)
----------------------------------
base/security/selinux_adapter/sepolicy/base/public/domain.te.patch
    [1 hunk; P1] exec neverallow: exempt data_app_el1_androidoat (Android oat files).
base/security/selinux_adapter/sepolicy/base/public/hap_domain.te.patch
    [1 hunk; P1] hap_domain getattr on /data/app: Android processes use the real data dir, and chromium's CreateDirectory stats every level.
base/security/selinux_adapter/sepolicy/base/public/type.te.patch
    [1 hunk; P1] dexopt base types: dex2oat domain + exec type.
base/security/selinux_adapter/sepolicy/ohos_policy/startup/appspawn/system/appspawn.te.patch
    [1 hunk; P1] zygote-x property area (androidprop_file and the names libc / zygote-x fsetxattr) and the rules appspawn needs on them. Derivation: doc/design/infra/zygote_x_design_v3.html 3.2.6.
base/security/selinux_adapter/sepolicy/ohos_policy/startup/appspawn/system/file_contexts.patch
    [2 hunks; P1] Labels for /system/bin/zygote, /dev/unix/socket/Zygote and the Android (Bionic) lib dirs.
base/security/selinux_adapter/sepolicy/ohos_policy/zz_adapter_compat/system/faultloggerd.te
    [whole file; P3] Factory rules the .39 sources lack (R-OH-003).
base/security/selinux_adapter/sepolicy/ohos_policy/zz_adapter_dexopt/public/type.te
    [whole file; P3] dexopt types.
base/security/selinux_adapter/sepolicy/ohos_policy/zz_adapter_dexopt/system/dex2oat.te
    [whole file; P3] dex2oat domain rules.
base/security/selinux_adapter/sepolicy/ohos_policy/zz_adapter_dexopt/system/file_contexts
    [whole file; P3] dex2oat / oat path labels.
base/security/selinux_adapter/sepolicy/ohos_policy/zz_adapter_media/system/av_codec_service.te
    [whole file; P3] av_codec_service <- normal_hap fd use (video_decode_adapter_design_v3 ch7).
base/startup/appspawn/interfaces/innerkits/client/appspawn_client.c.patch
    [2 hunks; P1] Client type for the Android spawner (zygote-x).
base/startup/appspawn/interfaces/innerkits/client/appspawn_client.h.patch
    [1 hunk; P1] New client enum value for the Android spawner.
base/startup/appspawn/interfaces/innerkits/include/appspawn.h.patch
    [1 hunk; P1] Android spawner server name.
base/startup/appspawn/modules/module_engine/include/appspawn_msg.h.patch
    [1 hunk; P1] Android spawner socket / message constants.
base/startup/init/services/sandbox/system-sandbox64.json.patch
    [1 hunk; P1] Bind /system/android into the system sandbox so installd can see dex2oat (arm64 installs the 64 variant).
build/build.sh.patch
    [1 hunk; restore] Guard: refuse a naked ./build.sh, require a build entry under ~/adapter/build/. Target file: build/build_scripts/build.sh.
foundation/ability/ability_runtime/services/appmgr/include/remote_client_manager.h.patch
    [2 hunks; P1] GetAndroidSpawnClient().
foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp.patch
    [1 hunk; P1] StartProcess: APP_ANDROID -> Android spawner (token-fallback hunk retired 2026-11-13, R-OH-004).
foundation/ability/ability_runtime/services/appmgr/src/app_spawn_client.cpp.patch
    [1 hunk; P1] Service name of the Android spawn client.
foundation/ability/ability_runtime/services/appmgr/src/app_state_observer_manager.cpp.patch
    [16 hunks; P1] App-state observer fan-out for APP_ANDROID (the bundle type had no filter entry, so every observer was dropped).
foundation/ability/ability_runtime/services/appmgr/src/remote_client_manager.cpp.patch
    [2 hunks; P1] Create the Android spawn client.
foundation/arkui/ui_lite/ext/updater/BUILD.gn.patch
    [1 hunk; P1] Comment out a dependency the product lacks, so gn gen of the whole product graph succeeds.
foundation/bundlemanager/bundle_framework/common/BUILD.gn.patch
    [1 hunk; P1] Define OH_ADAPTER_ANDROID.
foundation/bundlemanager/bundle_framework/common/utils/src/bundle_file_util.cpp.patch
    [1 hunk; P1] Accept .apk in CheckFilePath.
foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/application_info.h.patch
    [1 hunk; P1] BundleType::APP_ANDROID = 10.
foundation/bundlemanager/bundle_framework/services/bundlemgr/BUILD.gn.patch
    [1 hunk; P1] Define OH_ADAPTER_ANDROID for libbms.
foundation/bundlemanager/bundle_framework/services/bundlemgr/appexecfwk_bundlemgr.gni.patch
    [1 hunk; P1] Add the AndroidDexoptScheduler source (copied in by apply_ohos_bmgr_sources).
foundation/bundlemanager/bundle_framework/services/bundlemgr/include/installd/installd_constants.h.patch
    [1 hunk; P1] Two adapter BundleDirScene values (copy APK to install path, remove ART profile dir).
foundation/bundlemanager/bundle_framework/services/bundlemgr/include/installd/installd_operator.h.patch
    [1 hunk; P1] Adapter installd operations (APK extract, dexopt).
foundation/bundlemanager/bundle_framework/services/bundlemgr/include/ipc/extract_param.h.patch
    [2 hunks; P1] ExtractParam gains uid / bundleName / reason.
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/aot/aot_device_idle_listener.cpp.patch
    [2 hunks; P1] Android background dexopt trigger.
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/aot/aot_handler.cpp.patch
    [2 hunks; P1] bm compile trigger for Android bundles.
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp.patch
    [4 hunks; P1] Android APK install steps in the base installer.
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_data_mgr.cpp.patch
    [2 hunks; P1] Icon fallback: read the PNG from iconPath when iconId == 0 (an APK has no resources.index).
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer.cpp.patch
    [3 hunks; P1] Dispatch .apk to libapk_installer.so.
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp.patch
    [4 hunks; P1] Accept .apk in stream install; dlopen dispatch.
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_util.cpp.patch
    [1 hunk; P1] Accept .apk in CheckFilePath.
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/installd/installd_operator.cpp.patch
    [5 hunks; P1] Adapter installd operations; admit the two adapter BundleDirScene values.
foundation/bundlemanager/bundle_framework/services/bundlemgr/src/ipc/extract_param.cpp.patch
    [3 hunks; P1] Marshal the new ExtractParam fields.
third_party/icu/icu4c/source/i18n/decimfmt.cpp.patch
    [1 hunk; P1] Replace std::div(long long) (overload missing in OH clang/musl) with explicit / and %.
third_party/icu/icu4c/source/i18n/number_decimalquantity.cpp.patch
    [1 hunk; P1] Same std::div replacement.

APK INSTALL AND LAUNCH CHAIN (which patches carry each step)
-----------------------------------------------------------
(bundle_framework/ = foundation/bundlemanager/bundle_framework/; ".../" = its services/bundlemgr/)
1. Path check accepts .apk (all behind OH_ADAPTER_ANDROID):
     bundle_framework/common/BUILD.gn.patch                    define the macro
     bundle_framework/services/bundlemgr/BUILD.gn.patch        define the macro for libbms
     bundle_framework/common/utils/src/bundle_file_util.cpp.patch
     bundle_framework/services/bundlemgr/src/bundle_util.cpp.patch
     bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.cpp.patch
2. Dispatch: BundleInstaller hands an .apk to libapk_installer.so (dlopen):
     bundle_framework/services/bundlemgr/src/bundle_installer.cpp.patch
     bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp.patch
   libapk_installer.so itself is adapter code (src/framework/package-manager/),
   not a patch.
3. Bundle type:
     bundle_framework/interfaces/inner_api/appexecfwk_base/include/application_info.h.patch
                                                               BundleType::APP_ANDROID = 10
4. installd operations used by the APK path:
     .../include/installd/installd_constants.h.patch   two adapter BundleDirScene values
     .../include/installd/installd_operator.h.patch
     .../src/installd/installd_operator.cpp.patch
     .../include/ipc/extract_param.h.patch             ExtractParam: uid / bundleName / reason
     .../src/ipc/extract_param.cpp.patch
5. Dexopt scheduling (Android background dexopt, bm compile):
     .../appexecfwk_bundlemgr.gni.patch                adds AndroidDexoptScheduler source
     .../src/aot/aot_device_idle_listener.cpp.patch
     .../src/aot/aot_handler.cpp.patch
6. Launcher icon: .../src/bundle_data_mgr.cpp.patch  iconPath fallback when iconId == 0
7. Launch routing in AppMgr (ability_runtime/services/appmgr):
     src/app_mgr_service_inner.cpp.patch     StartProcess: APP_ANDROID -> Android spawner
                                             (zygote-x)
     src/remote_client_manager.cpp.patch     create the Android spawn client
     include/remote_client_manager.h.patch   GetAndroidSpawnClient()
     src/app_spawn_client.cpp.patch          its service name
     src/app_state_observer_manager.cpp.patch  app-state observers for APP_ANDROID
   plus the appspawn client patches under base/startup/appspawn/.

The dexopt scheduler source is copied in by P2 apply_ohos_bmgr_sources.
Design: doc/design/core-service/apk_installation_design_v3.html.

OTHER FILES
-----------
This README is the only non-patch file in this directory (2026-11-13).  The former
README_BUNDLE_MGR_PATCHES.txt (merged above), README_BUILD_GN_ARGS.txt (rk3568-era),
README_BACKUPS.html and patch_diff_report.html (both 2026-04-07) were moved to
bkup/ab_20261113_ohpatch_readme/.  Current OH gn args: build/config.sh OH_GN_ARGS.

RETIRED (removed from the list and from this directory; copies under bkup/)
--------------------------------------------------------------------------
2026-09-14  musl adapter-libc / loader variant patches (11 files) -- early
            "adapter libc" route, products removed 2026-08-04
2026-11-02  ability_manager_ipc_interface_code.h (START_ABILITY_IN_MISSION, unused)
2026-11-02  vendor/hihope/rk3568/config.json (device change, R-014)
2026-11-02  RS probes: rs_surface_render_node / rs_uni_render_visitor /
            rs_uni_render_processor (diagnostics only, R-015)
2026-11-02  rs_transaction_data.cpp (OH .39 accepts callingPid <= 0 itself),
            buffer_queue.cpp (diagnostic log only)
2026-11-02  skia externals/icu copies of the two icu patches (.39 has no externals/icu)
2026-11-05  Mission-list group: mission_list_manager.h/.cpp, mission_ability_record.cpp,
            mission.h/.cpp, mission_list.cpp (SceneBoard never reaches
            MissionListManager)                         bkup/ab_20261105_ohpatch_retire/
2026-11-05  dialog re-parent group on the legacy wmserver chain: wm_common_inner.h,
            window_property.cpp, window_node_container.h/.cpp, window_controller.cpp,
            window_root.cpp (DAYU600 ships no libwms)  bkup/ab_20261105_ohpatch_retire/
2026-11-05  build/subsystem_config.json + vendor/revoview/wukong100/config.json
            (empty oh_adapter subsystem)               bkup/ab_20261105_oh_adapter_subsys/
2026-11-05  base/startup/init/services/init/include/init_service.h (init is never
            rebuilt by this project)                    bkup/ab_20261105_init_patch/
2026-11-05  skia OH_SK_* probes (diagnostics only)     bkup/ab_20261105_u56_gfx/skia_probes/
2026-11-05  build/ohos/app/app_internal.gni (rk3568-era gn workaround)
2026-11-05  system-sandbox.json (32-bit source; replaced by system-sandbox64.json)
                                                        bkup/ab_20261105_selinux/
2026-11-13  ability_record.cpp (SetMissionId line never runs under SceneBoard, R-OH-004)
                                                        bkup/ab_20261113_ohpatch/
2026-11-13  bundle.json of the retired oh_adapter subsystem (unreferenced)
                                                        bkup/ab_20261113_ohpatch_readme/
2026-11-13  69 empty directories left behind by the retirements above removed
            (local and ECS)
