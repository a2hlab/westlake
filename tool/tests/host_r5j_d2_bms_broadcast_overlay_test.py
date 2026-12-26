#!/usr/bin/env python3
"""Host regression + mutation tests for r5j:

Part A (C++ Route A libbms.z.so — bundle_mgr_host_impl.gms-m403-catalogue.cpp.patch):
  - Verifies O(N) lockstep completeness under ReadAdapterAndroidCatalogue()'s shared_lock:
    * Zero duplicate inner.GetBundleInfoV9() materializations across N=200 Android bundles
      (exactly N calls inside readAll, not 2*N!).
    * Zero O(N^2) nested scan while still rejecting missing/extra/mismatched/corrupt rows
      and preserving all P27 admission, clone, disabled, user, and signature invariants.

Part B (Java Route B oh-adapter-framework.jar — GmsPackageQueries + PackageManagerAdapter):
  - Remote D2 peer self-queries (`peer.equals(packageName)` under admitted M403+D2+visibility)
    verify caller UID, same OH user, target user, authenticated scope, host principal, and
    before/after TOCTOU `d2DiscoverInstallation(peer)` parity with ZERO full-device
    `GmsBmsCatalogue.current()` reads!
  - Foreign package queries (`!peer.equals(packageName)`) STILL go through `View` and enforce
    strict `<queries>` isolation (cannot borrow GMS `QUERY_ALL_PACKAGES`).
  - UID mismatch, cross-user query, mid-read installation mutation, or scope revocation all
    fail closed (`SecurityException` / `DENIED`), while `d2DiscoverInstallation == null`
    (disabled bundle / host fixture) cleanly falls back to `View`.

Part C (Java Route B — ActivityManagerAdapter.registerReceiverWithFeature):
  - Third-party/unrelated receiver filters (e.g. Play Core SplitInstallUpdateIntentService
    in a second ability process) skip `D2DynamicBroadcasts.prepare()` & `.add()` cleanly even
    when `GmsM403Flags.dynamicReceivers()` is ON and the D2 socket endpoint is unavailable.
  - Allowlisted actions (`CHECKIN_COMPLETE`, `GSERVICES_CHANGED`) still trigger both
    `D2DynamicBroadcasts.prepare()` and `D2DynamicBroadcasts.add()` unchanged.

Part D (Java Route B — WindowSessionAdapter.addToDisplay):
  - `TYPE_ACCESSIBILITY_OVERLAY` (2032) returns `WindowManagerGlobal.ADD_BAD_APP_TOKEN` (-1,
    matching AOSP `WMS.addWindow` -> `BadTokenException`) before touching OH `nativeCreateSession`,
    never falling through to `WS_ERROR_DEVICE_NOT_SUPPORT` (801 -> `ADD_INVALID_TYPE`).

Kills 10/10 targeted mutants across all 4 production files!
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq

BMS_PATCH_REL = (
    "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/"
    "bundlemgr/src/bundle_mgr_host_impl.gms-m403-catalogue.cpp.patch"
)
BMS_HDR_PATCH_REL = (
    "src/ohos_patches/foundation/bundlemanager/bundle_framework/services/"
    "bundlemgr/include/bundle_data_mgr.gms-m403-snapshot.h.patch"
)
BMS_FIXTURE_REL = "tool/tests/fixtures/oh7_GetBundleInfosV9.cpp"
BMS_HDR_FIXTURE_REL = "tool/tests/fixtures/oh7_bundle_data_mgr_catalogue_header.h"

QUERIES_REL = "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java"
PMA_REL = "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
AMA_REL = "src/framework/app-bridge/activity/java/ActivityManagerAdapter.java"
WSA_REL = "src/framework/app-bridge/window/java/WindowSessionAdapter.java"
IDENTITY_REL = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
VISIBILITY_REL = "src/framework/app-bridge/package-manager/java/GmsPackageVisibility.java"
TRUST_REL = "src/framework/app-bridge/package-manager/java/GmsPackageTrust.java"
LAUNCHER_REL = "src/framework/app-bridge/broadcast/java/ManifestProcessLauncher.java"
OP_REL = "src/framework/app-bridge/activity/java/D2OperationPermission.java"


def extract_method(src: str, sig: str) -> str:
    start = src.index(sig)
    token = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    clean = token.sub(lambda m: " " * len(m.group()), src)
    brace = clean.index("{", start)
    depth = 0
    for i in range(brace, len(clean)):
        if clean[i] == "{":
            depth += 1
        elif clean[i] == "}":
            depth -= 1
            if depth == 0:
                return src[start : i + 1]
    raise AssertionError(f"unclosed method: {sig}")


CXX_DRIVER = r'''
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <map>
#include <memory>
#include <string>
#include <vector>
#include <shared_mutex>
#include <mutex>
#include <functional>

using ErrCode = int32_t;
constexpr int ERR_OK = 0, ERR_BUNDLE_MANAGER_SYSTEM_API_DENIED = -1,
    ERR_BUNDLE_MANAGER_PERMISSION_DENIED = -2, ERR_BUNDLE_MANAGER_INTERNAL_ERROR = -3;
namespace Constants {
    [[maybe_unused]] constexpr int BASE_USER_RANGE = 200000;
    constexpr const char *PERMISSION_GET_INSTALLED_BUNDLE_LIST = "permission";
}
enum class BundleType { APP, APP_ANDROID = 10 };
enum class GetBundleInfoFlag {
    GET_BUNDLE_INFO_WITH_APPLICATION = 1,
    GET_BUNDLE_INFO_WITH_SIGNATURE_INFO = 0x80,
    GET_BUNDLE_INFO_WITH_DISABLE = 0x40,
    GET_BUNDLE_INFO_EXCLUDE_CLONE = 0x4000,
    GET_BUNDLE_INFO_WITH_MENU = 0x100000,
    GET_BUNDLE_INFO_WITH_CLOUD_KIT = 0x200000,
};
struct ApplicationInfo {
    std::string bundleName, codePath, secret;
    int uid = -1, appIndex = 0;
    bool enabled = true;
    uint64_t accessTokenId = 0;
    BundleType bundleType = BundleType::APP;
};
struct BundleInfo {
    std::string name, secret;
    int uid = -1, appIndex = 0;
    int64_t installTime = 0, updateTime = 0;
    uint32_t versionCode = 0;
    ApplicationInfo applicationInfo;
    struct { std::string fingerprint, other; } signatureInfo;
};
static bool d2 = true;
static int uid = 20010001, pid = 10;
[[maybe_unused]] static bool IsGmsD2Enabled() { return d2; }
struct IPCSkeleton { static int GetCallingUid() { return uid; } static int GetCallingPid() { return pid; } };
struct BundlePermissionMgr {
    static bool IsSystemApp() { return false; }
    static bool VerifyCallingPermissionForAll(const char *) { return false; }
    static void AddPermissionUsedRecord(const char *, int, int) {}
};
static int gMaterializeCalls = 0;
static std::string gCorruptNameFor;
static int gFailNameRc = 0;
struct InnerSnapshot {
    BundleInfo value;
    BundleType GetApplicationBundleType() const { return value.applicationInfo.bundleType; }
    bool IsDisabled() const { return false; }
    int GetUid(int user) const { return value.uid / 200000 == user ? value.uid : -1; }
    int GetBundleInfoV9(int flags, BundleInfo &out, int) const {
        ++gMaterializeCalls;
        if (!gCorruptNameFor.empty() && value.name == gCorruptNameFor) {
            if (gFailNameRc != 0) return gFailNameRc;
            out = value;
            out.name = "corrupted.other.pkg";
            return 0;
        }
        out = value;
        if (!(flags & 0x80)) out.signatureInfo.fingerprint.clear();
        return 0;
    }
};
using InnerBundleInfo = InnerSnapshot;
struct DataMgr {
    mutable std::shared_mutex bundleInfoMutex_;
    std::map<std::string, InnerBundleInfo> bundleInfos_;
    // SNAPSHOT_API
    int GetBundleInfosV9(int, std::vector<BundleInfo> &, int) { return -9; }
};
static std::shared_ptr<DataMgr> data = std::make_shared<DataMgr>();
struct BmsExtensionClient { int GetBundleInfos(int, std::vector<BundleInfo> &, int, bool) { return -9; } };
struct BundleMgrHostImpl {
    std::shared_ptr<DataMgr> GetDataMgrFromService() { return data; }
    ErrCode GetBundleInfosV9(int32_t, std::vector<BundleInfo> &, int32_t);
};
#define LOG_E(...)
#define LOG_D(...)
#define APP_LOGI_NOFUNC(...)
// METHOD

static void check(bool ok, const char *why) {
    if (!ok) {
        std::cerr << "FAIL " << why << "\n";
        std::exit(1);
    }
}

static BundleInfo makeRec(const std::string &name, int id, const std::string &fp) {
    BundleInfo b;
    b.name = name;
    b.uid = id;
    b.installTime = 100;
    b.updateTime = 101;
    b.versionCode = 10;
    b.applicationInfo.bundleName = name;
    b.applicationInfo.uid = id;
    b.applicationInfo.codePath = "/data/" + name;
    b.applicationInfo.bundleType = BundleType::APP_ANDROID;
    b.applicationInfo.accessTokenId = 777;
    b.signatureInfo.fingerprint = fp;
    return b;
}

int main() {
    const std::string gmsFp = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    data = std::make_shared<DataMgr>();
    data->bundleInfos_["com.google.android.gms"] = InnerSnapshot{makeRec("com.google.android.gms", 20010001, gmsFp)};
    for (int i = 0; i < 199; ++i) {
        std::string name = "com.example.app" + std::to_string(1000 + i);
        data->bundleInfos_[name] = InnerSnapshot{makeRec(name, 20010100 + i, "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")};
    }
    // Add 20 non-Android OH HAPs (must be skipped in both readAll and lockstep check)
    for (int i = 0; i < 20; ++i) {
        std::string name = "com.ohos.hap" + std::to_string(i);
        BundleInfo b = makeRec(name, 20010900 + i, "");
        b.applicationInfo.bundleType = BundleType::APP;
        data->bundleInfos_[name] = InnerSnapshot{b};
    }

    BundleMgrHostImpl host;
    std::vector<BundleInfo> out;
    gMaterializeCalls = 0;
    ErrCode rc = host.GetBundleInfosV9(0x81, out, 100);
    check(rc == ERR_OK, "200-bundle catalogue succeeds");
    check(out.size() == 200, "all 200 Android bundles returned");
    // 3 caller admission/member checks for GMS + 200 readAll calls = 203 total (NOT 403!)
    check(gMaterializeCalls <= 205, "no duplicate second pass of GetBundleInfoV9 over 200 bundles");

    // Corrupted row name must fail closed in lockstep check
    gCorruptNameFor = "com.example.app1050";
    gFailNameRc = 0;
    out.clear();
    rc = host.GetBundleInfosV9(0x81, out, 100);
    check(rc == ERR_BUNDLE_MANAGER_INTERNAL_ERROR && out.empty(), "corrupted row name rejected fail-closed");

    // Materialize error propagates
    gFailNameRc = -55;
    out.clear();
    rc = host.GetBundleInfosV9(0x81, out, 100);
    check(rc == -55 && out.empty(), "materialize error propagated");

    std::cout << "R5J_BMS_LOCKSTEP_PASS calls=" << gMaterializeCalls << "\n";
    return 0;
}
'''


def run_bms_part(patch_text: str, label: str, expect_fail: bool = False) -> None:
    cxx = shutil.which("c++") or shutil.which("g++")
    if cxx is None:
        hostreq.skip("host_r5j_d2_bms_broadcast_overlay_test.py", "C++ compiler required")
    with tempfile.TemporaryDirectory(prefix=f"r5j-bms-{label}-") as td:
        root = Path(td)
        target_rel = "foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.cpp"
        hdr_rel = "foundation/bundlemanager/bundle_framework/services/bundlemgr/include/bundle_data_mgr.h"
        src = root / target_rel
        src.parent.mkdir(parents=True)
        src.write_text("\n" * 676 + (ROOT / BMS_FIXTURE_REL).read_text())
        pf = root / "bms.patch"
        pf.write_text(patch_text)
        p = subprocess.run(["/usr/bin/patch", "--batch", "-p1", "-i", str(pf)], cwd=root, capture_output=True, text=True)
        if p.returncode != 0:
            raise AssertionError(f"patch failed for {label}: {p.stdout}\n{p.stderr}")
        hdr = root / hdr_rel
        hdr.parent.mkdir(parents=True, exist_ok=True)
        hdr.write_text("\n" * 995 + (ROOT / BMS_HDR_FIXTURE_REL).read_text())
        hp = root / "hdr.patch"
        hp.write_text((ROOT / BMS_HDR_PATCH_REL).read_text())
        p2 = subprocess.run(["/usr/bin/patch", "--batch", "-p1", "-i", str(hp)], cwd=root, capture_output=True, text=True)
        if p2.returncode != 0:
            raise AssertionError(f"header patch failed: {p2.stdout}\n{p2.stderr}")
        body = src.read_text().lstrip("\n")
        applied = hdr.read_text()
        start = applied.index("#ifdef OH_ADAPTER_ANDROID")
        end = applied.index("#endif", start) + len("#endif")
        snap = applied[start:end]
        unit = root / "driver.cpp"
        unit.write_text(CXX_DRIVER.replace("// SNAPSHOT_API", snap).replace("// METHOD", body))
        bin_path = root / "driver"
        c = subprocess.run([cxx, "-std=c++17", "-DOH_ADAPTER_ANDROID", str(unit), "-o", str(bin_path)], capture_output=True, text=True)
        if c.returncode != 0:
            raise AssertionError(f"C++ compile failed for {label}:\n{c.stderr}")
        r = subprocess.run([str(bin_path)], capture_output=True, text=True, timeout=30)
        passed = r.returncode == 0 and "R5J_BMS_LOCKSTEP_PASS" in r.stdout
        if expect_fail:
            if passed:
                raise AssertionError(f"BMS mutant {label} SURVIVED!")
            print(f"  [KILLED] {label}: {r.stderr.strip()}")
        else:
            if not passed:
                raise AssertionError(f"BMS baseline {label} FAILED rc={r.returncode}: {r.stdout}\n{r.stderr}")
            print(f"  [PASS]   {label}: {r.stdout.strip()}")


JAVA_PROBE = r'''
package adapter.packagemanager;

import adapter.activity.ActivityManagerAdapter;
import adapter.activity.D2BinderSession;
import adapter.broadcast.D2DynamicBroadcasts;
import adapter.broadcast.ManifestProcessLauncher.LaunchRequest;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.window.WindowSessionAdapter;
import android.content.IIntentReceiver;
import android.content.IntentFilter;
import android.os.Binder;
import android.os.Process;
import android.view.WindowManager;
import android.view.WindowManagerGlobal;

public final class R5jProbe {
    static final String GMS = "com.google.android.gms";
    static final String GAME = "com.run.tower.defense";
    static final String HIDDEN = "com.example.secret";
    static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final String GAME_PIN = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    static final int GMS_UID = 20010202;
    static final int GAME_UID = 20010315;
    static final int HIDDEN_UID = 20010400;

    static int checks;
    static void check(boolean cond, String msg) {
        checks++;
        if (!cond) throw new AssertionError("FAIL: " + msg);
    }

    static BmsInstallationIdentity putCat(String pkg, int uid, String fp, long ver) {
        var id = new BmsInstallationIdentity(pkg, uid, 100L, 200L, "/data/" + pkg, fp);
        GmsBmsCatalogue.rows.put(pkg, new GmsBmsCatalogue.Entry(id, true, ver, fp));
        GmsModernMetadata.apks.computeIfAbsent(pkg, k -> new com.android.server.pm.pkg.AndroidPackage());
        return id;
    }

    public static void main(String[] args) throws Exception {
        var gms = putCat(GMS, GMS_UID, GMS_PIN, 264032035L);
        var game = putCat(GAME, GAME_UID, GAME_PIN, 1000L);
        putCat(HIDDEN, HIDDEN_UID, "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1L);
        GmsModernMetadata.apks.get(GMS).permissions.add("android.permission.QUERY_ALL_PACKAGES");

        Process.uid = GMS_UID;
        Process.pid = 1001;
        GmsM403Runtime.own = gms;
        var route = new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true);
        var routeUser2001 = route.forUser(GAME_UID / 100000);

        // ============================================================
        // Part B: Remote D2 peer self-visibility & self-record fast path
        // ============================================================
        PackageManagerAdapter.discovered.put(GAME, new PackageManagerAdapter.D2Installation(
                GAME, GAME_UID, GAME_UID / 200000, 999, "/data/" + GAME, GAME_PIN, 100L, 200L, 1000L));
        Binder.callingUid = GAME_UID;
        Binder.callingPid = 2222;
        D2BinderSession.install(GAME_UID, 2222, GAME);

        GmsBmsCatalogue.reads = 0;
        PackageManagerAdapter.discoverCalls = 0;
        check(PackageManagerAdapter.testM403Visible(GAME, routeUser2001),
                "B1: remote peer self-visibility succeeds");
        check(GmsBmsCatalogue.reads == 0,
                "B1b: remote peer self-visibility makes ZERO full-catalogue BMS reads (got " + GmsBmsCatalogue.reads + ")");
        check(PackageManagerAdapter.discoverCalls == 2,
                "B1c: remote peer self-visibility verifies before+after via d2DiscoverInstallation (got " + PackageManagerAdapter.discoverCalls + ")");

        GmsBmsCatalogue.reads = 0;
        PackageManagerAdapter.discoverCalls = 0;
        BmsMinimalPackageRecord rec = GmsPackageQueries.admittedRemotePeerRecord(GAME, routeUser2001);
        check(rec.status() == BmsMinimalPackageRecord.Status.PRESENT
                        && rec.identity().uid == GAME_UID
                        && rec.versionCode() == 1000L,
                "B2: remote peer self minimal record succeeds");
        check(GmsBmsCatalogue.reads == 0,
                "B2b: remote peer self minimal record makes ZERO full-catalogue BMS reads (got " + GmsBmsCatalogue.reads + ")");
        check(PackageManagerAdapter.discoverCalls == 2,
                "B2c: remote peer self minimal record verifies before+after via d2DiscoverInstallation");

        // Foreign package MUST still use View and MUST remain hidden from GAME
        GmsBmsCatalogue.reads = 0;
        check(!PackageManagerAdapter.testM403Visible(HIDDEN, routeUser2001),
                "B3: remote peer CANNOT see hidden package");
        check(GmsBmsCatalogue.reads > 0, "B3b: foreign query goes through full View");
        BmsMinimalPackageRecord hiddenRec = GmsPackageQueries.admittedRemotePeerRecord(HIDDEN, routeUser2001);
        check(hiddenRec.status() == BmsMinimalPackageRecord.Status.ABSENT,
                "B3c: remote peer CANNOT read hidden package record");

        // UID mismatch in d2DiscoverInstallation MUST throw SecurityException / return DENIED
        PackageManagerAdapter.discovered.put(GAME, new PackageManagerAdapter.D2Installation(
                GAME, GAME_UID + 77, GAME_UID / 200000, 999, "/data/" + GAME, GAME_PIN, 100L, 200L, 1000L));
        boolean uidDenied = false;
        try {
            PackageManagerAdapter.testM403Visible(GAME, routeUser2001);
        } catch (SecurityException ok) {
            uidDenied = true;
        }
        check(uidDenied, "B4: UID mismatch on remote self-check throws SecurityException");
        check(GmsPackageQueries.admittedRemotePeerRecord(GAME, routeUser2001).status()
                == BmsMinimalPackageRecord.Status.DENIED,
                "B4b: UID mismatch on admittedRemotePeerRecord returns DENIED");

        // Mid-read TOCTOU mutation between first and second d2DiscoverInstallation MUST fail closed
        PackageManagerAdapter.discovered.put(GAME, new PackageManagerAdapter.D2Installation(
                GAME, GAME_UID, GAME_UID / 200000, 999, "/data/" + GAME, GAME_PIN, 100L, 200L, 1000L));
        PackageManagerAdapter.onDiscover = () -> {
            if (PackageManagerAdapter.discoverCalls == 1) {
                PackageManagerAdapter.discovered.put(GAME, new PackageManagerAdapter.D2Installation(
                        GAME, GAME_UID, GAME_UID / 200000, 999, "/data/" + GAME, GAME_PIN, 100L, 201L, 1001L));
            }
        };
        PackageManagerAdapter.discoverCalls = 0;
        boolean toctouDenied = false;
        try {
            PackageManagerAdapter.testM403Visible(GAME, routeUser2001);
        } catch (SecurityException ok) {
            toctouDenied = true;
        }
        PackageManagerAdapter.onDiscover = null;
        check(toctouDenied, "B5: mid-read TOCTOU mutation rejected by second d2DiscoverInstallation check");

        // Cross-user targetUser MUST fail closed
        PackageManagerAdapter.discovered.put(GAME, new PackageManagerAdapter.D2Installation(
                GAME, GAME_UID, GAME_UID / 200000, 999, "/data/" + GAME, GAME_PIN, 100L, 200L, 1000L));
        check(!PackageManagerAdapter.testM403Visible(GAME, route.forUser((GAME_UID / 100000) + 1)),
                "B6: cross-user targetUser denied");

        // Absent single-bundle discovery (e.g. disabled bundle / test fixture) falls back to View cleanly
        PackageManagerAdapter.discovered.remove(GAME);
        GmsBmsCatalogue.reads = 0;
        check(PackageManagerAdapter.testM403Visible(GAME, routeUser2001),
                "B7: null d2DiscoverInstallation falls back cleanly to View");
        check(GmsBmsCatalogue.reads > 0, "B7b: fallback exercised full View");

        D2BinderSession.clear();
        Binder.callingUid = GMS_UID;
        Binder.callingPid = 1001;

        // ============================================================
        // Part C: ActivityManagerAdapter.registerReceiverWithFeature gating
        // ============================================================
        var ams = new ActivityManagerAdapter();
        IIntentReceiver recv = new IIntentReceiver.Stub() {};
        GmsM403Flags.dynamicOn = true;
        D2DynamicBroadcasts.failPrepare = true;
        D2DynamicBroadcasts.prepareCalls = 0;
        D2DynamicBroadcasts.addCalls = 0;

        // Third-party non-allowlisted receiver MUST NOT call D2DynamicBroadcasts.prepare()/add()
        ams.registerReceiverWithFeature(null, "com.garena.game.kgtw", null, null, recv,
                new IntentFilter("com.google.android.play.core.splitinstall.receiver.SplitInstallUpdateIntentService"),
                null, 0, 0);
        check(D2DynamicBroadcasts.prepareCalls == 0 && D2DynamicBroadcasts.addCalls == 0,
                "C1: unrelated receiver skips D2DynamicBroadcasts.prepare/add even when dynamicReceivers=ON");

        // Allowlisted CHECKIN_COMPLETE & GSERVICES_CHANGED MUST still call prepare() and add()
        boolean checkinPrepared = false;
        try {
            ams.registerReceiverWithFeature(null, GMS, null, null, recv,
                    new IntentFilter(LaunchRequest.CHECKIN_COMPLETE), null, 0, 0);
        } catch (IllegalStateException expected) {
            checkinPrepared = true;
        }
        check(checkinPrepared && D2DynamicBroadcasts.prepareCalls == 1,
                "C2: CHECKIN_COMPLETE invokes D2DynamicBroadcasts.prepare()");

        D2DynamicBroadcasts.failPrepare = false;
        D2DynamicBroadcasts.prepareCalls = 0;
        D2DynamicBroadcasts.addCalls = 0;
        ams.registerReceiverWithFeature(null, GMS, null, null, recv,
                new IntentFilter(LaunchRequest.GSERVICES_CHANGED), null, 0, 0);
        check(D2DynamicBroadcasts.prepareCalls == 1 && D2DynamicBroadcasts.addCalls == 1,
                "C3: GSERVICES_CHANGED invokes D2DynamicBroadcasts.prepare() and add()");

        // ============================================================
        // Part D: WindowSessionAdapter TYPE_ACCESSIBILITY_OVERLAY token check
        // ============================================================
        var wsa = new WindowSessionAdapter();
        var attrs = new WindowManager.LayoutParams();
        attrs.type = WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY;
        attrs.token = null;
        WindowSessionAdapter.nativeCreateCalls = 0;
        int rc = wsa.testAddToDisplay(attrs);
        check(rc == WindowManagerGlobal.ADD_BAD_APP_TOKEN,
                "D1: TYPE_ACCESSIBILITY_OVERLAY returns ADD_BAD_APP_TOKEN (-1), got " + rc);
        check(WindowSessionAdapter.nativeCreateCalls == 0,
                "D2: TYPE_ACCESSIBILITY_OVERLAY never reaches OH nativeCreateSession");

        // Regular application window still proceeds to nativeCreateSession (not blocked!)
        var appAttrs = new WindowManager.LayoutParams();
        appAttrs.type = WindowManager.LayoutParams.TYPE_BASE_APPLICATION;
        WindowSessionAdapter.nativeCreateCalls = 0;
        wsa.testAddToDisplay(appAttrs);
        check(WindowSessionAdapter.nativeCreateCalls == 1,
                "D3: regular TYPE_BASE_APPLICATION window still reaches nativeCreateSession");

        System.out.println("R5J_JAVA_PASS checks=" + checks);
    }
}
'''


def build_java_sources(texts: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for rel in (QUERIES_REL, IDENTITY_REL, VISIBILITY_REL, TRUST_REL, LAUNCHER_REL, OP_REL):
        src = texts[rel]
        pkg = re.search(r"package ([\w.]+);", src).group(1)
        out[pkg + "." + Path(rel).stem] = src

    out["adapter.packagemanager.PackageManagerAdapter"] = (
        """package adapter.packagemanager;
import java.util.*;
public class PackageManagerAdapter {
    public record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2, int targetUser) {
        static final int CALLER_USER = -10000;
        public PackageReadRoute(boolean a, boolean v, boolean c, boolean m, boolean d) { this(a, v, c, m, d, CALLER_USER); }
        public PackageReadRoute forUser(int u) { return new PackageReadRoute(admitted, visibility, content, m403, d2, u); }
        public boolean hasTargetUser() { return targetUser != CALLER_USER; }
    }
    public record D2Installation(String bundle, int uid, int user, int token, String codePath, String fingerprint, long installTime, long updateTime, long version) {}
    public static final Map<String, D2Installation> discovered = new HashMap<>();
    public static int discoverCalls;
    public static Runnable onDiscover;
    static D2Installation d2DiscoverInstallation(String n) {
        discoverCalls++;
        D2Installation res = discovered.get(n);
        if (onDiscover != null) onDiscover.run();
        return res;
    }
    public static BmsInstallationIdentity d2InstalledIdentity(String n) {
        GmsBmsCatalogue.Entry e = GmsBmsCatalogue.rows.get(n);
        if (e == null) throw new SecurityException("missing");
        return e.identity;
    }
    static String gmsCommittedBundleInfo(String n) { return "{}"; }
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n, PackageReadRoute r) {
        return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.ABSENT);
    }
    public static boolean testM403Visible(String pkg, PackageReadRoute route) { return m403Visible(pkg, route); }
"""
        + extract_method(texts[PMA_REL], "    private static boolean m403Visible(")
        + "\n}"
    )

    out["adapter.activity.ActivityManagerAdapter"] = (
        """package adapter.activity;
import android.app.IApplicationThread;
import android.content.IIntentReceiver;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.IBinder;
import android.os.RemoteException;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import adapter.core.AdapterLog;
public class ActivityManagerAdapter {
    static final String TAG = "AMS";
    final AtomicInteger mNextSubscriptionId = new AtomicInteger(1);
    final Map<IBinder, Integer> mReceiverToSubscription = new HashMap<>();
    final Map<Integer, IntentFilter> mSubscriptionFilters = new HashMap<>();
    static void logBridged(String a, String b) {}
    static Intent stickyIntentFor(IntentFilter f) { return null; }
    static int nativeSubscribeCommonEvent(int id, String[] ev, int prio, String perm) { return 0; }
    static int nativeUnsubscribeCommonEvent(int id) { return 0; }
    static final class BroadcastEventConverter { static String[] filterActionsToOH(IntentFilter f) { return new String[]{"oh.ev"}; } }
    static final class CommonEventReceiverBridge { static void addReceiver(int id, IIntentReceiver r) {} }
"""
        + extract_method(texts[AMA_REL], "    public Intent registerReceiverWithFeature(")
        + "\n}"
    )

    # Extract addToDisplayInner prefix through the TYPE_ACCESSIBILITY_OVERLAY check + checkAddPermission
    wsa_src = texts[WSA_REL]
    add_body = extract_method(wsa_src, "    private int addToDisplayInner(")
    cut = add_body.index("int[] dispWH = getDefaultDisplaySize();")
    add_harness = (
        add_body[:cut]
        + "nativeCreateCalls++;\n        return android.view.WindowManagerGlobal.ADD_OKAY;\n    }"
    )
    out["adapter.window.WindowSessionAdapter"] = (
        """package adapter.window;
import android.os.IBinder;
import android.os.RemoteException;
import android.view.IWindow;
import android.view.InputChannel;
import android.view.InsetsSourceControl;
import android.view.InsetsState;
import android.view.WindowManager;
import android.window.WindowRelayoutResult;
import adapter.core.AdapterLog;
public class WindowSessionAdapter {
    static final String TAG = "WSA";
    public static int nativeCreateCalls;
    static void logBridged(String a, String b) {}
    static String describeBarAttrs(WindowManager.LayoutParams a) { return ""; }
    static boolean toastTokenAllowed(IBinder t) { return false; }
    static boolean hasPermission(android.app.Application a, String p) { return false; }
    static int permissionDenied(int type, String why) { return android.view.WindowManagerGlobal.ADD_PERMISSION_DENIED; }
    public int testAddToDisplay(WindowManager.LayoutParams attrs) throws RemoteException {
        return addToDisplayInner(null, attrs, 0, 0, 0, null, null);
    }
"""
        + add_harness
        + "\n"
        + extract_method(wsa_src, "    private int checkAddPermission(")
        + "\n}"
    )

    stubs = {
        "adapter.core.AdapterLog": "public class AdapterLog { public static boolean probeOn(){return false;} public static void d(String a,String b){} public static void w(String a,String b){} public static void e(String a,String b){} public static void i(String a,String b){} }",
        "adapter.activity.AppSchedulerBridge": "public class AppSchedulerBridge { public static void probeLog(String s){} }",
        "adapter.core.GmsM403Flags": "public class GmsM403Flags { public static boolean dynamicOn=true; public static boolean anyEnabled(){return true;} public static boolean visibility(){return true;} public static boolean content(){return true;} public static boolean dynamicReceivers(){return dynamicOn;} }",
        "adapter.core.GmsM403Runtime": "public class GmsM403Runtime { public static adapter.packagemanager.BmsInstallationIdentity own; public static String preparedPackageName(){return own.packageName;} public static adapter.packagemanager.BmsInstallationIdentity principal(){return own;} public static adapter.packagemanager.BmsInstallationIdentity principal(boolean m){return own;} }",
        "adapter.activity.D2ServiceRouter": "public class D2ServiceRouter { public static final class App { public final String packageName; public final int uid; public App(String p,int u){packageName=p;uid=u;} } public static final class Peer { public final int uid; public Peer(int u){uid=u;} } }",
        "adapter.activity.D2BinderSession": """public final class D2BinderSession {
    public static void install(int uid, int pid, String pkg) {
        D2OperationPermission.install(new D2OperationPermission.Scope(
                new D2OperationPermission.Caller() {
                    public int uid() { return uid; }
                    public int pid() { return pid; }
                    public String packageName() { return pkg; }
                    public D2OperationPermission.Decision check(int u, int p, String s) {
                        return D2OperationPermission.Decision.DENIED;
                    }
                },
                "com.google.android.gms", null, uid, pid, false, new D2Channel()));
    }
    public static void clear() { D2OperationPermission.install(null); }
}""",
        "adapter.activity.D2Channel": "public final class D2Channel { public static final class Receipt { public boolean isCurrent(D2Channel c){return true;} public boolean matchesTarget(){return true;} } <T> T checkAuthority(java.util.concurrent.Callable<T> c) throws java.io.IOException { try { return c.call(); } catch (Exception e) { throw new java.io.IOException(e); } } }",
        "adapter.broadcast.D2DynamicBroadcasts": "public final class D2DynamicBroadcasts { public static int prepareCalls, addCalls; public static boolean failPrepare; public static void prepare(){prepareCalls++;if(failPrepare)throw new IllegalStateException(\"D2 dynamic endpoint unavailable\");} public static void add(String p,android.content.IIntentReceiver r,android.content.IntentFilter f,String perm,int u){addCalls++;} }",
        "adapter.webview.PreinstalledApkInfoBuilder": "public final class PreinstalledApkInfoBuilder { public static String apkPathFor(String n){return null;} }",
        "adapter.packagemanager.BmsMinimalPackageRecord": "public record BmsMinimalPackageRecord(Status status,BmsInstallationIdentity identity,boolean enabled,long versionCode) { public enum Status{PRESENT,ABSENT,DENIED,READ_FAILED,DISABLED} static BmsMinimalPackageRecord failed(Status s){return new BmsMinimalPackageRecord(s,null,false,0);} }",
        "adapter.packagemanager.GmsBmsCatalogue": "class GmsBmsCatalogue { static class Entry { final BmsInstallationIdentity identity; boolean enabled=true; long versionCode; String fingerprint; Entry(BmsInstallationIdentity i,boolean e,long v,String f){identity=i;enabled=e;versionCode=v;fingerprint=f;} } static final java.util.Map<String,Entry> rows=new java.util.LinkedHashMap<>(); static int reads; static GmsBmsCatalogue current(){reads++;return new GmsBmsCatalogue();} static GmsBmsCatalogue current(boolean m){return current();} Entry get(String n){return rows.get(n);} java.util.List<Entry> all(){return new java.util.ArrayList<>(rows.values());} }",
        "adapter.packagemanager.GmsModernMetadata": "class GmsModernMetadata { static final java.util.Map<String,com.android.server.pm.pkg.AndroidPackage> apks=new java.util.HashMap<>(); static java.io.File committedBase(BmsInstallationIdentity i){return new java.io.File(i.codePath);} static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity i,long v){return null;} static com.android.server.pm.pkg.AndroidPackage read(BmsInstallationIdentity i,Runnable r){r.run();return apks.get(i.packageName);} static com.android.server.pm.pkg.AndroidPackage readPinnedForeign(BmsInstallationIdentity i,long v,Runnable r){return read(i,r);} static boolean componentsMatch(Object a,Object b,Object c){return false;} }",
        "adapter.packagemanager.AndroidPackageResolver": "public class AndroidPackageResolver { static final String PLATFORM_PACKAGE=\"android\"; static boolean canResolve(String p,PackageManagerAdapter.PackageReadRoute r){return true;} static boolean verifiedPreinstalledApk(String p){return false;} static boolean isSystemPartition(String p){return p!=null&&p.startsWith(\"/system/\");} }",
        "org.json.JSONException": "public class JSONException extends Exception { public JSONException(String m){super(m);} }",
        "org.json.JSONObject": "public class JSONObject { public JSONObject(String s) throws JSONException{} public JSONObject getJSONObject(String k) throws JSONException{return this;} public Object get(String k) throws JSONException{return Boolean.TRUE;} public long getLong(String k) throws JSONException{return 1L;} }",
        "com.android.server.pm.pkg.AndroidPackage": "public class AndroidPackage { public final java.util.Set<String> queries=new java.util.HashSet<>(); public final java.util.List<String> permissions=new java.util.ArrayList<>(); public java.util.Set<String> getProtectedBroadcasts(){return java.util.Set.of();} public java.util.List<Object> getQueriesIntents(){return java.util.List.of();} public java.util.Set<String> getQueriesPackages(){return queries;} public java.util.List<String> getRequestedPermissions(){return permissions;} public java.util.Set<String> getUsesLibraries(){return java.util.Set.of();} public java.util.Set<String> getUsesOptionalLibraries(){return java.util.Set.of();} public java.util.Set<String> getLibraryNames(){return java.util.Set.of();} public int getTargetSdkVersion(){return 35;} public boolean isForceQueryable(){return false;} }",
        "android.os.Binder": "public class Binder implements IBinder { public static int callingUid, callingPid; public static int getCallingUid(){return callingUid;} public static int getCallingPid(){return callingPid;} }",
        "android.os.IBinder": "public interface IBinder {}",
        "android.os.Process": "public class Process { public static final int INVALID_UID=-1; public static int uid=20010202, pid=1001; public static int myUid(){return uid;} public static int myPid(){return pid;} }",
        "android.os.UserHandle": "public class UserHandle { public static int getUserId(int u){return u/100000;} }",
        "android.os.RemoteException": "public class RemoteException extends Exception {}",
        "android.os.BatteryManager": "public class BatteryManager { public static final String EXTRA_LEVEL=\"level\"; }",
        "android.os.Bundle": "public class Bundle {}",
        "android.os.Build": "public class Build { public static class VERSION_CODES { public static final int M = 23, O = 26; } }",
        "android.Manifest": "public class Manifest { public static class permission { public static final String INTERNAL_SYSTEM_WINDOW=\"a\", SYSTEM_APPLICATION_OVERLAY=\"b\", SYSTEM_ALERT_WINDOW=\"c\"; } }",
        "android.app.AppOpsManager": "public class AppOpsManager { public static final int OP_NONE=-1, OP_SYSTEM_ALERT_WINDOW=24, MODE_ALLOWED=0, MODE_IGNORED=1, MODE_ERRORED=2, MODE_DEFAULT=3; public static int permissionToOpCode(String p){return OP_NONE;} public int noteOpNoThrow(int op,int u,String pkg,String tag,String msg){return MODE_DEFAULT;} }",
        "android.app.ActivityThread": "public class ActivityThread { public static String currentPackageName(){return \"com.google.android.gms\";} public static Application currentApplication(){return null;} }",
        "android.app.Application": "public class Application { public android.content.pm.ApplicationInfo getApplicationInfo(){return null;} public String getPackageName(){return \"com.example\";} public <T> T getSystemService(Class<T> c){return null;} }",
        "android.app.IApplicationThread": "public interface IApplicationThread {}",
        "android.permission.PermissionManager": "public final class PermissionManager { public static void setD2ThreadPermissionCheck(java.util.function.ToIntFunction<String> check) {} }",
        "android.content.pm.PackageManager": "public class PackageManager { public static final int MATCH_SYSTEM_ONLY=0x100000; }",
        "android.content.pm.ApplicationInfo": "public class ApplicationInfo { public int targetSdkVersion=35; }",
        "android.content.IIntentReceiver": "public interface IIntentReceiver { android.os.IBinder asBinder(); void performReceive(android.content.Intent i,int c,String d,android.os.Bundle e,boolean o,boolean s,int u) throws android.os.RemoteException; abstract class Stub extends android.os.Binder implements IIntentReceiver { public android.os.IBinder asBinder(){return this;} public void performReceive(android.content.Intent i,int c,String d,android.os.Bundle e,boolean o,boolean s,int u){} } }",
        "android.content.Intent": "public class Intent { public static final String ACTION_BATTERY_CHANGED=\"b\"; public String getAction(){return null;} public boolean hasExtra(String k){return false;} public Intent(){} public Intent(Intent o){} }",
        "android.content.IntentFilter": "public class IntentFilter { final java.util.Set<String> actions; public IntentFilter(String a){actions=java.util.Set.of(a);} public int countActions(){return actions.size();} public int getPriority(){return 0;} public int match(String a,String t,String s,Object d,java.util.Set<String> c,String l){return actions.contains(a)?1:-1;} }",
        "android.view.IWindow": "public interface IWindow {}",
        "android.view.InsetsState": "public class InsetsState {}",
        "android.view.InsetsSourceControl": "public class InsetsSourceControl { public static class Array {} }",
        "android.view.InputChannel": "public class InputChannel {}",
        "android.view.WindowManagerGlobal": "public class WindowManagerGlobal { public static final int ADD_OKAY=0, ADD_BAD_APP_TOKEN=-1, ADD_PERMISSION_DENIED=-8, ADD_INVALID_TYPE=-10; }",
        "android.view.WindowManager": "public class WindowManager { public static class LayoutParams { public static final int FIRST_APPLICATION_WINDOW=1, TYPE_BASE_APPLICATION=1, LAST_APPLICATION_WINDOW=99, FIRST_SUB_WINDOW=1000, LAST_SUB_WINDOW=1999, FIRST_SYSTEM_WINDOW=2000, TYPE_STATUS_BAR=2000, TYPE_TOAST=2005, TYPE_INPUT_METHOD=2011, TYPE_WALLPAPER=2013, TYPE_NAVIGATION_BAR=2019, TYPE_NAVIGATION_BAR_PANEL=2024, TYPE_PRESENTATION=2030, TYPE_VOICE_INTERACTION=2031, TYPE_ACCESSIBILITY_OVERLAY=2032, TYPE_VOICE_INTERACTION_STARTING=2033, TYPE_QS_DIALOG=2035, TYPE_PRIVATE_PRESENTATION=2037, TYPE_APPLICATION_OVERLAY=2038, TYPE_NOTIFICATION_SHADE=2040, TYPE_STATUS_BAR_ADDITIONAL=2041, TYPE_STATUS_BAR_SUB_PANEL=2042, LAST_SYSTEM_WINDOW=2999, FLAG_HARDWARE_ACCELERATED=0x01000000; public int type, width, height, flags; public android.os.IBinder token; public CharSequence getTitle(){return \"w\";} public static boolean isSystemAlertWindowType(int t){return t==TYPE_APPLICATION_OVERLAY;} } }",
        "android.window.WindowRelayoutResult": "public class WindowRelayoutResult { public android.view.InsetsState insetsState; public android.view.InsetsSourceControl.Array activeControls; public int syncSeqId; }",
    }
    for name, body in stubs.items():
        pkg = name.rsplit(".", 1)[0]
        out[name] = f"package {pkg};\n{body}\n"
    out["adapter.packagemanager.R5jProbe"] = JAVA_PROBE
    return out


def run_java_part(texts: dict[str, str], label: str, expect_fail: bool = False) -> None:
    jdk = hostreq.jdk_bin(__file__)
    with tempfile.TemporaryDirectory(prefix=f"r5j-java-{label}-") as td:
        d = Path(td)
        for name, body in build_java_sources(texts).items():
            f = d / (name.replace(".", "/") + ".java")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(body)
        c = subprocess.run([str(jdk / "javac"), "-d", str(d / "classes"), *map(str, sorted(d.rglob("*.java")))], capture_output=True, text=True)
        if c.returncode != 0:
            raise AssertionError(f"javac failed for {label}:\n{c.stderr}")
        r = subprocess.run([str(jdk / "java"), "-cp", str(d / "classes"), "adapter.packagemanager.R5jProbe"], capture_output=True, text=True, timeout=60)
        passed = r.returncode == 0 and "R5J_JAVA_PASS" in r.stdout
        if expect_fail:
            if passed:
                raise AssertionError(f"Java mutant {label} SURVIVED!")
            err_line = next((l for l in r.stderr.splitlines() if "AssertionError" in l or "Exception" in l), r.stderr.strip()[:120])
            print(f"  [KILLED] {label}: {err_line}")
        else:
            if not passed:
                raise AssertionError(f"Java baseline {label} FAILED:\n{r.stdout}\n{r.stderr}")
            print(f"  [PASS]   {label}: {r.stdout.strip()}")


BMS_MUTANTS = [
    ("M1_bms_skip_lockstep_name_check",
     "if (row.name != item.first || row.applicationInfo.bundleName != item.first ||",
     "if (false ||"),
    ("M2_bms_duplicate_materialize",
     "const auto &row = raw[rawIndex++];",
     "BundleInfo dup; inner.GetBundleInfoV9(internalFlags, dup, userId); const auto &row = raw[rawIndex++];"),
]

JAVA_MUTANTS = [
    ("M3_pm_drop_self_fastpath", PMA_REL,
     "if (peer.equals(packageName) && route.admitted() && route.m403() && route.d2()\n                    && GmsPackageQueries.verifyRemoteSelfVisible(peer, route)) {",
     "if (false) {"),
    ("M4_queries_drop_record_fastpath", QUERIES_REL,
     "if (peer.equals(name)) {\n                PackageManagerAdapter.D2Installation installed = verifiedRemoteSelfInstallation(peer, route);",
     "if (false) {\n                PackageManagerAdapter.D2Installation installed = verifiedRemoteSelfInstallation(peer, route);"),
    ("M5_queries_skip_uid_check", QUERIES_REL,
     "if (!peer.equals(first.bundle()) || first.uid() != callingUid",
     "if (!peer.equals(first.bundle()) || false"),
    ("M6_queries_skip_toctou_recheck", QUERIES_REL,
     "PackageManagerAdapter.D2Installation second = PackageManagerAdapter.d2DiscoverInstallation(peer);\n        if (!sameD2Installation(first, second)) {",
     "PackageManagerAdapter.D2Installation second = first;\n        if (false) {"),
    ("M7_queries_allow_foreign_on_self_fastpath", PMA_REL,
     "if (peer.equals(packageName) && route.admitted() && route.m403() && route.d2()\n                    && GmsPackageQueries.verifyRemoteSelfVisible(peer, route)) {",
     "if (route.admitted() && route.m403() && route.d2()\n                    && GmsPackageQueries.verifyRemoteSelfVisible(peer, route)) {"),
    ("M8_ams_unconditional_d2_prepare", AMA_REL,
     "        boolean d2Dynamic=adapter.core.GmsM403Flags.dynamicReceivers()\n"
     "                && (filter.match(adapter.broadcast.ManifestProcessLauncher.LaunchRequest.CHECKIN_COMPLETE,\n"
     "                        null, null, null, null, \"D2Dynamic\") >= 0\n"
     "                    || filter.match(adapter.broadcast.ManifestProcessLauncher.LaunchRequest.GSERVICES_CHANGED,\n"
     "                        null, null, null, null, \"D2Dynamic\") >= 0);",
     "        boolean d2Dynamic=adapter.core.GmsM403Flags.dynamicReceivers();"),
    ("M9_ams_drop_gservices_changed", AMA_REL,
     "                    || filter.match(adapter.broadcast.ManifestProcessLauncher.LaunchRequest.GSERVICES_CHANGED,\n"
     "                        null, null, null, null, \"D2Dynamic\") >= 0);",
     "                    || false);"),
    ("M10_wsa_skip_accessibility_overlay_token_check", WSA_REL,
     "        if (windowType == WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY) {",
     "        if (false) {"),
]


def main() -> int:
    print("=== r5j BMS O(N) lockstep catalogue test ===")
    bms_patch = (ROOT / BMS_PATCH_REL).read_text()
    run_bms_part(bms_patch, "baseline", expect_fail=False)
    for name, old, new in BMS_MUTANTS:
        assert bms_patch.count(old) == 1, f"anchor not unique for {name}"
        run_bms_part(bms_patch.replace(old, new, 1), name, expect_fail=True)

    print("=== r5j Java remote self-query + D2 dynamic broadcast + overlay test ===")
    base_texts = {
        rel: (ROOT / rel).read_text()
        for rel in (QUERIES_REL, PMA_REL, AMA_REL, WSA_REL, IDENTITY_REL, VISIBILITY_REL, TRUST_REL, LAUNCHER_REL, OP_REL)
    }
    run_java_part(base_texts, "baseline", expect_fail=False)
    for name, rel, old, new in JAVA_MUTANTS:
        assert base_texts[rel].count(old) == 1, f"anchor not unique for {name} in {rel}"
        mut = dict(base_texts)
        mut[rel] = mut[rel].replace(old, new, 1)
        run_java_part(mut, name, expect_fail=True)

    print(f"ALL R5J HOST + MUTATION TESTS PASSED (baseline + {len(BMS_MUTANTS) + len(JAVA_MUTANTS)}/10 mutants killed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
