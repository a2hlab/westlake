#!/usr/bin/env python3
"""Check production call-site contracts on both the rejected and repaired trees.

The behavioral companion tests execute the admission predicates, the applied OH
restore loop and the POSIX recovery code. This check protects the call sites
outside those harnesses, including JNI registration and the installer wrappers.
"""
import argparse
from pathlib import Path


def between(text, start, end):
    pos = text.index(start) if start in text else -1
    stop = text.find(end, pos + len(start)) if pos >= 0 else -1
    return text[pos:stop] if stop > pos else ""


def ordered(text, *needles):
    cursor = 0
    for needle in needles:
        cursor = text.find(needle, cursor)
        if cursor < 0:
            return False
        cursor += len(needle)
    return True


def checks(root):
    android = root / "src/framework/app-bridge"
    bms = root / ("src/ohos_patches/foundation/bundlemanager/bundle_framework/"
                  "services/bundlemgr/src")
    base = (bms / "base_bundle_installer.cpp.patch").read_text()
    manager = (bms / "bundle_data_mgr.cpp.patch").read_text()
    host_file = bms / "bundle_mgr_host_impl.cpp.patch"
    host = host_file.read_text() if host_file.exists() else ""
    direct = (bms / "bundle_installer.cpp.patch").read_text()
    stream = (bms / "bundle_stream_installer_host_impl.cpp.patch").read_text()
    pm = (android / "package-manager/java/PackageManagerAdapter.java").read_text()
    manifest = (android / "package-manager/jni/apk_manifest_jni.cpp").read_text()
    jni = (android / "core/jni/adapter_bridge.cpp").read_text()
    c_entry = (android / "package-manager/jni/oh_adapter_install_apk_c_entry.cpp").read_text()
    membership = between(manager, "bool BundleDataMgr::IsGmsPackage", "bool BundleDataMgr::GmsSharedUidEnabled")
    retirement = between(manager, 'if (record.operation == "uninstall") {\n+        if (installed && !DisableBundle(name)) {',
                         "if (!ClearGmsJournal(name))")
    finalizer = between(manager, "bool BundleDataMgr::FinalizeGmsUninstall", "bool BundleDataMgr::RecoverGmsTransaction")
    routes = between(pm, "private static String[] gmsPackagesForUid", "private static String[] packagesForUidWithGms")
    api = between(pm, "public int getUidForSharedUser(", "@Override")
    return {
        "C1 Vending independent": bool(membership) and "com.android.vending" not in membership
        and '"com.android.vending", "com.google.android.gms"' not in pm,
        "C2 single admission and mixed input rejection":
        "oh_adapter_install_apk" not in direct and "oh_adapter_install_apk" not in stream
        and 'extern "C" int oh_adapter_install_apk(const char *, int)\n{\n    return -1;' in c_entry
        and ordered(base, "if (!AdapterUniformApkRequest(bundlePaths", "AdapterCheckApkSet(adapterMembers",
                    "installd->CreateBundleDir(")
        and ordered(manifest, 'app->value("gmsSharedUid"', 'std::string p1 ='),
        "C3 re-read user state at commit, stop after persistence":
        ordered(manager, "uidLock(bundleIdMapMutex_)", "GetInnerBundleUserInfo(user, latest)",
                "info.AddInnerBundleUserInfo(latest)", "SaveStorageBundleInfo(info)")
        and "if (!gmsUpdate && adapterHasOld && installParam.GetKillProcess())" in base
        and ordered(base, "dataMgr->CommitGmsBundle", "dataMgr->RecoverGmsTransaction"),
        "C4 durable reservation and restart recovery":
        ordered(base, "BeginGmsTransaction(pkg", "installd->CreateBundleDir(")
        and ordered(manager, "fsync(fd)", "rename(temporary.c_str(), path.c_str())", "if (!SyncGmsJournalDirectory())")
        and "RestoreGmsTransactions();" in manager and "deployed ? record.previous : record.generation" in manager,
        "C5 checked cleanup before release; module entry guarded":
        ordered(retirement, "CleanupGmsInstall(", "FinalizeGmsUninstall(")
        and ordered(manager, "if (!ClearGmsJournal(name))", "FinishGmsUidReservation(name, false)")
        and ordered(base, "const std::string &modulePackage, const InstallParam &installParam)",
                    "IsGmsUidMember(bundleName)", "HITRACE_METER_NAME_EX"),
        "C6 authoritative JNI membership and group UID":
        bool(routes) and "nativeGetGmsPackagesForUid(uid)" in routes and "getOhSystemProperty" not in routes
        and 'nativeGetUidByBundleName("@android:" + GMS_SHARED_USER)' in api
        and '"nativeGetGmsPackagesForUid"' in jni and "@android:com.google.uid.shared" in host
        and "dataMgr->GetGmsUidMembers(uid, bundleNames)" in host,
        "G1 checked slots and explicit stock collision handling":
        "bundleIdMap_.at(" not in manager and "SetGmsCanonicalLocked(id)" in manager
        and "gmsOccupants" in manager and "bundleIdMap_.try_emplace(bundleId, innerBundleUserInfo.bundleName)" in manager,
        "G2 no sticky UNINSTALL_START on durable delete failure":
        bool(finalizer) and "UNINSTALL_START" not in finalizer
        and ordered(finalizer, "DeleteStorageBundleInfo(bundle->second)", "VerifyStorageBundleAbsent(name)", "return false;",
                    "bundleInfos_.erase(bundle)", "installStates_.erase(name)"),
        "G3 first and following members both get filesystem setup":
        ordered(base, "BeginGmsTransaction(pkg", "installd->CreateBundleDir(")
        and ordered(manager, "if (!SyncGmsJournalDirectory())", 'if (operation == "install")',
                    "BundleUtil::MakeFsConfig(name, id, ServiceConstants::HMDFS_CONFIG_PATH)",
                    "BundleUtil::MakeFsConfig(name, id, ServiceConstants::SHAREFS_CONFIG_PATH)"),
        "G4 authorization precedes writing, both deployed APKs come from admitted bytes":
        ordered(base, "if (!AdapterUniformApkRequest(bundlePaths", "AdapterGmsCheckApks(candidate, adapterMembers",
                "if (!AdapterGmsAdmit(true,", "if (!AdapterReadApk(bundlePaths[i], sources[i], remaining, views[i]))",
                "bind(view.path, view.bytes, view.size, -1)", "if (!AdapterGmsCheckApks(candidate, adapterMembers",
                "AdapterParseMembers(bundlePaths", "AdapterCheckApkSet(adapterMembers",
                "BeginGmsTransaction(pkg", "if (!protectedRequest && installParam.IsRenameInstall())",
                "AdapterPrivateApk(bundlePaths[i], sources[i], &views[i], privateApks)",
                "srcApkPath = deploymentPaths[&adapterMember - adapterMembers.data()]",
                "splitSrc = deploymentPaths[sp - adapterMembers.data()]")
        and ordered(base, "ScopeGuard removePrivateApks", "BundleUtil::DeleteDir(dir)")
        and ordered(base, "#ifndef OH_ADAPTER_ANDROID", "ChangeFileStatByParsedPaths(parsedPaths);", "#endif")
        and "memfd_create(" not in base and '"bms_gms_"' in manager,

    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tree", type=Path)
    args = parser.parse_args()
    verdicts = checks(args.tree)
    for title, result in verdicts.items():
        print(f"{'PASS' if result else 'FAIL'} {title}")
    return 0 if all(verdicts.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
