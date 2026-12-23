#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host contract & mutation suite for r5a Play Store subprocess & ADR-0012 BMS install bridge.

Verifies:
  1. Stage 1 — SameAppSubProcessManager Vending admission & GMS/GSF single-process preservation,
     plus AppMgr kernel-verified child process security invariants (exe check, PPid+4xUid match,
     strict <parentBundle>:<suffix> prefix, TOCTOU double-read, direct record priority).
  2. Stage 2 — OHOS BMS pinned official Vending StreamInstall gate (VENDING_SIGNER pin,
     gms_d2 switch, same-user enforcement, .apk-only enforcement, rejection of .hap/.hsp/.app
     and signature/shared/pgo/extProfile streams, internal InstallFromVerifiedVendingStream
     isolation, non-Android overwrite refusal, authentic installSource recording).
  3. Stage 2 Java — PackageInstallerAdapter fail-closed commit boundary + multi-package support
     + split-name .apk normalization + BMS error mapping.
  4. 10 targeted behavioral/security mutants (--selftest-mutations).

Run: python3 tool/tests/host_r5a_playstore_subprocess_install_test.py --selftest-mutations
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

NAME = "host_r5a_playstore_subprocess_install_test"
ROOT = Path(__file__).resolve().parents[2]

SUBPROC_MGR = ROOT / "src/framework/app-bridge/activity/java/SameAppSubProcessManager.java"
SUBPROC_MAIN = ROOT / "src/framework/app-bridge/activity/java/SameAppSubProcessMain.java"
PKG_INST = ROOT / "src/framework/app-bridge/package-manager/java/PackageInstallerAdapter.java"
PKG_MGR = ROOT / "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
BCAST_CONV = ROOT / "src/framework/app-bridge/broadcast/java/BroadcastEventConverter.java"
ACT_MGR = ROOT / "src/framework/app-bridge/activity/java/ActivityManagerAdapter.java"
BMS_CLIENT = ROOT / "src/framework/app-bridge/package-manager/jni/oh_bundle_mgr_client.cpp"
ADAPTER_BRIDGE = ROOT / "src/framework/app-bridge/core/jni/adapter_bridge.cpp"
KIT_BMS = ROOT / "build/inner/oh-kit/compile_oh_kit_bms.sh"
APPLY_OH = ROOT / "build/inner/apply_ohos_patches.sh"

PATCH_APPMGR = ROOT / "src/ohos_patches/foundation/ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.vending-subproc.cpp.patch"
PATCH_BIH_H = ROOT / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_installer_host.h.patch"
PATCH_BIH_CPP = ROOT / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_installer_host.cpp.patch"
PATCH_BSI_H = ROOT / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_stream_installer_host_impl.h.patch"
PATCH_BSI_CPP = ROOT / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_stream_installer_host_impl.vending-apk.cpp.patch"
PATCH_BMH_CPP = ROOT / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.vending-installer.cpp.patch"
PATCH_BASE_CPP = ROOT / "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.vending-source.cpp.patch"

VENDING_SIGNER = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053"


def check_contracts(sources: dict[str, str]) -> tuple[bool, str]:
    appmgr = sources["appmgr"]
    bih = sources["bih"]
    bsi = sources["bsi"]
    bmh = sources["bmh"]
    base = sources["base"]
    mgr = sources["mgr"]
    main = sources["main"]
    pi = sources["pi"]
    pm = sources["pm"]
    bcast = sources["bcast"]
    am = sources["am"]
    bms_jni = sources["bms_jni"]

    # Stage 1: SameAppSubProcessManager & AppMgr kernel-verified child check
    if 'return "com.google.android.gms".equals(pkg)' not in mgr or '"com.google.android.gsf".equals(pkg)' not in mgr:
        return False, "stage1-gms-gsf-exclusion-missing"
    if '"com.android.vending".equals(pkg)' in mgr.split("isGmsSingleProcessPackage")[1].split("}")[0]:
        return False, "stage1-vending-still-excluded"
    if 'Binder.clearCallingIdentity()' not in mgr or 'resolveLocalServiceInfo refused foreign package' not in mgr:
        return False, "stage1-subproc-resolve-clear-identity-missing"
    if 'WL-SubProc-Spawner' not in mgr or 'childPid = spawnSubProcessOnPermanentThread(' not in mgr:
        return False, "stage1-subproc-permanent-spawner-missing"
    if 'D2RemoteServiceBindings.start(' not in main or '":background"' not in main:
        return False, "stage1-vending-bg-d2-listener-missing"
    if 'preloadCompatRules();' not in main or 'getDeclaredMethod("loadSystemRules")' not in main:
        return False, "stage1-subproc-compat-preload-missing"
    if '!= "/system/android/bin/app_process64"' not in appmgr:
        return False, "stage1-appmgr-exe-check-missing"
    if 'ruid != euid || ruid != suid || ruid != fsuid' not in appmgr:
        return False, "stage1-appmgr-4x-uid-check-missing"
    if 'const std::string prefix = parentBundle + ":";' not in appmgr:
        return False, "stage1-appmgr-strict-colon-prefix-missing"
    if 'ReadProcParentAndUids(pid, ppid2, uid2)' not in appmgr:
        return False, "stage1-appmgr-toctou-recheck-missing"

    # Stage 2: BMS pinned Vending StreamInstall & APK-only enforcement
    if VENDING_SIGNER not in bih:
        return False, "stage2-bms-vending-signer-pin-missing"
    if 'persist.oh.adapter.gms_d2' not in bih:
        return False, "stage2-bms-gms-d2-gate-missing"
    if 'targetUserId != callerUserId' not in bih:
        return False, "stage2-bms-same-user-gate-missing"
    if 'vending.applicationInfo.accessTokenId != callingToken' not in bih:
        return False, "stage2-bms-token-check-missing"
    if 'streamInstaller->SetApkOnlyVendingMode(true);' not in bih:
        return False, "stage2-bms-apk-only-mode-missing"
    if 'IsApkOnlyVendingOwnedBy(IPCSkeleton::GetCallingUid())' not in bih:
        return False, "stage2-bms-destroy-owner-check-missing"
    if 'InstallFromVerifiedVendingStream(' not in bsi:
        return False, "stage2-bsi-internal-dispatch-missing"
    if '!BundleUtil::CheckFileType(fileName, ".apk")' not in bsi:
        return False, "stage2-bsi-apk-only-check-missing"
    for method in (
        "CreateSignatureFileStream rejected in vending apk-only mode",
        "CreateSharedBundleStream rejected in vending apk-only mode",
        "CreatePgoFileStream rejected in vending apk-only mode",
        "CreateExtProfileFileStream rejected in vending apk-only mode",
    ):
        if method not in bsi:
            return False, f"stage2-bsi-deny-non-apk:{method}"
    if 'BundleInstallerHost::IsVerifiedVendingCaller(' not in bmh:
        return False, "stage2-bmh-get-installer-gate-missing"
    if 'adapterOldInfo.GetApplicationBundleType() != BundleType::APP_ANDROID' not in base:
        return False, "stage2-base-non-android-overwrite-guard-missing"
    if 'appInfo.installSource   = GetInstallSource(installParam);' not in base:
        return False, "stage2-base-install-source-missing"

    # Stage 2 client JNI + Java fail-closed gate
    if 'VENDING_SIGNER.equalsIgnoreCase(inst.fingerprint())' not in pi:
        return False, "stage2-java-vending-signer-pin-missing"
    if 'if (!mOwner.isVerifiedOfficialVendingCommit())' not in pi:
        return False, "stage2-java-fail-closed-commit-missing"
    if 'if (isNonApkCompanionName(name))' not in pi or 'lower.endsWith(".dm")' not in pi:
        return False, "stage2-java-companion-filter-missing"
    if 'EXTRA_LEGACY_STATUS' not in pi or 'mapStatusToLegacyStatus(status)' not in pi:
        return False, "stage2-java-legacy-status-missing"
    if 'PackageInstallerAdapter.isVerifiedOfficialVendingPackage(packageName, userId)' not in pm:
        return False, "stage2-pm-can-request-installs-pin-missing"
    caller_holds = pm.split("private static boolean callerHolds(")[1].split("private static final InstallSourceLogic")[0]
    if ('UserQueryPolicy.INTERACT_ACROSS_USERS.equals(permission)' not in caller_holds
            or 'adapter.core.GmsD2Feature.enabled()' not in caller_holds
            or 'android.os.Binder.getCallingUid() == myUid' not in caller_holds
            or 'android.os.Binder.getCallingPid() == android.os.Process.myPid()' not in caller_holds
            or VENDING_SIGNER not in caller_holds):
        return False, "stage2-pm-callerholds-vending-pin-missing"
    if 'INTERACT_ACROSS_USERS_FULL' in caller_holds:
        return False, "stage2-pm-callerholds-must-not-grant-full"
    if 'private static final String PARCEL_KEY = "__wl_parcel_b64";' not in bcast or 'private static final String TYPE_META_KEY = "__wl_types";' not in bcast:
        return False, "stage2-bcast-typed-parcel-missing"
    if 'if (!m403Action && userId >= 0 && userId != ownUser)' not in am:
        return False, "stage2-am-cross-user-broadcast-guard-missing"
    if 'Java_adapter_packagemanager_PackageInstallerAdapter_nativeCommitStagedApks' not in bms_jni:
        return False, "stage2-jni-commit-entry-missing"
    if 'bundle_installer_proxy.cpp' not in KIT_BMS.read_text():
        return False, "stage2-kit-bms-proxy-missing"
    if 'nativeCommitStagedApks' not in ADAPTER_BRIDGE.read_text():
        return False, "stage2-bridge-register-missing"
    if 'bundle_mgr_host_impl.vending-installer.cpp.patch' not in APPLY_OH.read_text():
        return False, "stage2-apply-ohos-patches-missing"
    return True, "ok"


MUTANTS = (
    ("R5A-M1-appmgr-drop-exe-check", "appmgr",
     'if (std::string(exeBuf) != "/system/android/bin/app_process64") {',
     'if (false) {', "stage1-appmgr-exe-check-missing"),
    ("R5A-M2-appmgr-drop-4x-uid", "appmgr",
     'ruid != euid || ruid != suid || ruid != fsuid',
     'false', "stage1-appmgr-4x-uid-check-missing"),
    ("R5A-M3-appmgr-drop-toctou", "appmgr",
     'if (!ReadProcParentAndUids(pid, ppid2, uid2) || ppid2 != ppid1 || uid2 != uid1 ||',
     'if (false ||', "stage1-appmgr-toctou-recheck-missing"),
    ("R5A-M4-bms-drop-vending-signer", "bih",
     f'"{VENDING_SIGNER}"',
     '"0000000000000000000000000000000000000000000000000000000000000000"', "stage2-bms-vending-signer-pin-missing"),
    ("R5A-M5-bms-drop-gms-d2-gate", "bih",
     'if (!OHOS::system::GetBoolParameter("persist.oh.adapter.gms_d2", false)) {',
     'if (false) {', "stage2-bms-gms-d2-gate-missing"),
    ("R5A-M6-bms-drop-same-user", "bih",
     'if (targetUserId != Constants::UNSPECIFIED_USERID && targetUserId != callerUserId) {',
     'if (false) {', "stage2-bms-same-user-gate-missing"),
    ("R5A-M7-bms-drop-apk-only-mode", "bih",
     'streamInstaller->SetApkOnlyVendingMode(true);',
     '/* dropped */', "stage2-bms-apk-only-mode-missing"),
    ("R5A-M8-bsi-allow-hap", "bsi",
     'if (!BundleUtil::CheckFileType(fileName, ".apk") ||',
     'if (false ||', "stage2-bsi-apk-only-check-missing"),
    ("R5A-M9-base-allow-non-android-overwrite", "base",
     'if (adapterHasOld && adapterOldInfo.GetApplicationBundleType() != BundleType::APP_ANDROID) {',
     'if (false) {', "stage2-base-non-android-overwrite-guard-missing"),
    ("R5A-M10-java-drop-vending-signer", "pi",
     'VENDING_SIGNER.equalsIgnoreCase(inst.fingerprint())',
     'true', "stage2-java-vending-signer-pin-missing"),
    ("R5A-M11-subproc-drop-compat-preload", "main",
     'preloadCompatRules();',
     '/* dropped */', "stage1-subproc-compat-preload-missing"),
    ("R5A-M12-subproc-drop-clear-calling-identity", "mgr",
     'final long ident = Binder.clearCallingIdentity();',
     'final long ident = 0L;', "stage1-subproc-resolve-clear-identity-missing"),
    ("R5A-M13-subproc-drop-permanent-spawner", "mgr",
     'childPid = spawnSubProcessOnPermanentThread(APP_PROCESS_BINARY, argv, extraEnv);',
     'childPid = nativeSpawnSubProcess(APP_PROCESS_BINARY, argv, extraEnv);',
     "stage1-subproc-permanent-spawner-missing"),
    ("R5A-M14-java-drop-dm-companion-filter", "pi",
     'if (isNonApkCompanionName(name)) {',
     'if (false) {', "stage2-java-companion-filter-missing"),
    ("R5A-M15-pm-callerholds-drop-vending-signer", "pm",
     f'&& "{VENDING_SIGNER}"',
     '&& "0000000000000000000000000000000000000000000000000000000000000000"',
     "stage2-pm-callerholds-vending-pin-missing"),
    ("R5A-M16-pm-can-request-installs-unpinned", "pm",
     'return PackageInstallerAdapter.isVerifiedOfficialVendingPackage(packageName, userId);',
     'return true;', "stage2-pm-can-request-installs-pin-missing"),
    ("R5A-M17-bcast-drop-parcel-key", "bcast",
     'private static final String PARCEL_KEY = "__wl_parcel_b64";',
     'private static final String PARCEL_KEY_DISABLED = "";',
     "stage2-bcast-typed-parcel-missing"),
    ("R5A-M18-am-drop-cross-user-broadcast-guard", "am",
     'if (!m403Action && userId >= 0 && userId != ownUser) {',
     'if (false) {', "stage2-am-cross-user-broadcast-guard-missing"),
)


def run_behavioral_java_suite():
    for script in ("host_package_installer_session_test.py", "host_same_app_subprocess_test.py"):
        r = subprocess.run([sys.executable, str(ROOT / "tool/tests" / script)],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"{script} FAILED:\n{r.stdout}\n{r.stderr}")
        print(f"PASS {script}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()

    sources = {
        "appmgr": PATCH_APPMGR.read_text(),
        "bih": PATCH_BIH_CPP.read_text(),
        "bsi": PATCH_BSI_CPP.read_text(),
        "bmh": PATCH_BMH_CPP.read_text(),
        "base": PATCH_BASE_CPP.read_text(),
        "mgr": SUBPROC_MGR.read_text(),
        "main": SUBPROC_MAIN.read_text(),
        "pi": PKG_INST.read_text(),
        "pm": PKG_MGR.read_text(),
        "bcast": BCAST_CONV.read_text(),
        "am": ACT_MGR.read_text(),
        "bms_jni": BMS_CLIENT.read_text(),
    }
    ok, reason = check_contracts(sources)
    if not ok:
        print(f"{NAME}: FAIL contract: {reason}")
        return 1
    print("PASS r5a-contracts")

    run_behavioral_java_suite()

    if args.selftest_mutations:
        killed = 0
        for mid, key, target, repl, expected_reason in MUTANTS:
            if sources[key].count(target) != 1:
                print(f"{mid} BADPAT (count={sources[key].count(target)})")
                return 1
            mutated = dict(sources)
            mutated[key] = sources[key].replace(target, repl, 1)
            mok, mreason = check_contracts(mutated)
            if mok or mreason != expected_reason:
                print(f"{mid} SURVIVED (ok={mok}, reason={mreason}, expected={expected_reason})")
                return 1
            print(f"{mid} KILLED {mreason}")
            killed += 1
        print(f"MUTANTS {killed}/{len(MUTANTS)} KILLED")

    print(f"{NAME}: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
