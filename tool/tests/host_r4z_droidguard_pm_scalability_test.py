#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers tool/tests/host_r4z_droidguard_pm_scalability_test.py
# host-suite: covers src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java
# host-suite: covers src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java
# host-suite: covers src/framework/app-bridge/account/java/AccountManagerAdapter.java
"""r4z: DroidGuard / PackageManager scalability on >64-APK devices without weakening P27 invariants.

Compiles the real production members from AndroidPackageResolver.java (D2ManifestCache, d2ReadManifest,
d2ManifestStamp, ApkMemberStamp, readCtime, apkClusterStamp) and PackageManagerAdapter.java
(getInstalledPackages, getPackagesHoldingPermissions, checkPermission, checkPermissionWithUid,
normalPermissionGrantedFor, checkMappedOhPermissions) and verifies both performance invariants and
P27 fail-closed security invariants, including --selftest-mutations.
"""

import argparse
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
APR = ROOT / "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java"
PMA = ROOT / "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
AMA = ROOT / "src/framework/app-bridge/account/java/AccountManagerAdapter.java"

APR_MEMBERS = (
    "    private record ApkMemberStamp(",
    "    private static FileTime readCtime(",
    "    private static List<ApkMemberStamp> apkClusterStamp(",
    "    private static PackageParser.Package d2ReadManifest(",
    "    private static final class D2ManifestCache {",
    "    private static List<ApkMemberStamp> d2ManifestStamp(",
)

PMA_MEMBERS = (
    "    public android.content.pm.PackageInfoList getInstalledPackages(",
    "    private android.content.pm.PackageInfoList getInstalledPackages(long flags, int userId, PackageReadRoute route)",
    "    public int checkPermission(String permName, String pkgName, int userId)",
    "    private boolean normalPermissionGrantedFor(String perm, String pkg)",
    "    private int checkPermissionWithUid(String permName, String pkgName, int userId, int knownUid)",
    "    private int checkMappedOhPermissions(String permName, String pkgName, String[] ohPerms, int knownUid)",
    "    public android.content.pm.ParceledListSlice getPackagesHoldingPermissions(",
)

MUTANTS = (
    (
        "R4Z-M1-no-promote",
        "APR",
        "            if (entry != null) {\n                ADMITTED_SIGNED_ENTRIES.put(key, entry);\n            }",
        "            if (false && entry != null) {\n                ADMITTED_SIGNED_ENTRIES.put(key, entry);\n            }",
        "l2-180-hit",
    ),
    (
        "R4Z-M2-unbounded-l2",
        "APR",
        "return size() > MAX_ADMITTED_SIGNED;",
        "return false;",
        "l2-bounded-512",
    ),
    (
        "R4Z-M3-l2-feature-bypass",
        "APR",
        "        static PackageParser.Package getAdmitted(Key key) {\n"
        "            Cached entry;\n"
        "            synchronized (D2ManifestCache.class) {\n"
        "                entry = ADMITTED_SIGNED_ENTRIES.get(key);\n"
        "            }\n"
        "            return verifyCachedFeatures(entry);\n"
        "        }",
        "        static PackageParser.Package getAdmitted(Key key) {\n"
        "            Cached entry;\n"
        "            synchronized (D2ManifestCache.class) {\n"
        "                entry = ADMITTED_SIGNED_ENTRIES.get(key);\n"
        "            }\n"
        "            return entry == null ? null : entry.parsed();\n"
        "        }",
        "l2-feature-flip-misses",
    ),
    (
        "R4Z-M4-remove-misses-l2",
        "APR",
        "        static synchronized void remove(Key key) {\n"
        "            mapFor(key).remove(key);\n"
        "            ADMITTED_SIGNED_ENTRIES.remove(key);\n"
        "        }",
        "        static synchronized void remove(Key key) {\n"
        "            mapFor(key).remove(key);\n"
        "        }",
        "l2-evicted-on-remove",
    ),
    (
        "R4Z-M5-drop-known-uid",
        "PMA",
        "if (checkPermissionWithUid(perm, pi.packageName, userId, knownUid)",
        "if (checkPermissionWithUid(perm, pi.packageName, userId, -1)",
        "gphp-zero-native-uid-calls",
    ),
    (
        "R4Z-M6-null-perm-no-shortcircuit",
        "PMA",
        "        for (String perm : permissions) {\n"
        "            if (perm == null) {\n"
        "                return new android.content.pm.ParceledListSlice<>(out);\n"
        "            }\n"
        "        }",
        "        // removed null-perm short-circuit",
        "gphp-null-perm-shortcircuit",
    ),
    (
        "R4Z-M7-admitted-uid-falls-back-to-appinfo",
        "PMA",
        "                    if (route.admitted() && !AndroidPackageResolver.PLATFORM_PACKAGE.equals(pkgName)\n"
        "                            && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null) {",
        "                    if (false && route.admitted() && !AndroidPackageResolver.PLATFORM_PACKAGE.equals(pkgName)\n"
        "                            && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null) {",
        "direct-checkperm-used-minimal-record",
    ),
    (
        "R4Z-M8-parallel-ignores-calling-pid",
        "PMA",
        "            if (visibleNames.size() >= 4\n"
        "                    && android.os.Binder.getCallingPid() == android.os.Process.myPid()) {",
        "            if (visibleNames.size() >= 4) {",
        "cross-pid-no-parallel-worker",
    ),
    (
        "R4Z-M9-leak-peer-into-authenticator",
        "AMA",
        "        PeerCallContext prev = PEER_CALL.get();\n        if (prev != null) PEER_CALL.remove();",
        "        PeerCallContext prev = PEER_CALL.get();",
        "auth-sees-own-identity",
    ),
    (
        "R4Z-M10-drop-peer-restore-after-invoke",
        "AMA",
        "            if (prev != null) {\n                Binder.restoreCallingIdentity(bid);\n                PEER_CALL.set(prev);\n            }",
        "            if (prev != null) {\n                Binder.restoreCallingIdentity(bid);\n            }",
        "peer-restored-after-invoke",
    ),
)


def extract_member(source: str, signature: str) -> str:
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for end in range(brace, len(source)):
        ch = source[end]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start:end + 1] + "\n"
    raise ValueError("unterminated member: " + signature)


def verify_source_invariants(apr_src: str, pma_src: str) -> None:
    m_adm = re.search(r"static PackageInfo getAdmittedPackageInfo\(.*?\n    \}", apr_src, re.S)
    assert m_adm is not None, "getAdmittedPackageInfo not found"
    adm = m_adm.group(0)
    idx_racy = adm.find("if (admittedRacy) D2ManifestCache.removeAdmitted(admittedKey);")
    idx_get = adm.find("D2ManifestCache.getAdmitted(admittedKey)")
    idx_read = adm.find("d2ReadManifest(name, identity.codePath, record.versionCode(), true,")
    idx_signer = adm.find('if (!identity.signerFingerprint.equals(hex.toString())) throw new SecurityException("APK signer changed");')
    idx_promote = adm.find("D2ManifestCache.promoteToAdmitted(admittedKey);")
    assert -1 not in (idx_racy, idx_get, idx_read, idx_signer, idx_promote), (
        f"missing admitted L2 cache step: racy={idx_racy} get={idx_get} read={idx_read} signer={idx_signer} promote={idx_promote}"
    )
    assert idx_racy < idx_get < idx_read < idx_signer < idx_promote, (
        "admitted L2 cache ordering broken: promoteToAdmitted must run AFTER signer SHA-256 verification"
    )
    assert "if (sAdmittedDevicePaths.size() >= 512) sAdmittedDevicePaths.clear();" in adm, (
        "sAdmittedDevicePaths cap must be 512"
    )
    assert "private static final int MAX = 64;" in apr_src, "D2ManifestCache.MAX must stay 64 for M3C-bound"
    assert "return size() > MAX;" in apr_src, "D2ManifestCache.ENTRIES bound anchor must remain intact"
    assert "if (info.applicationInfo.uid < 0 && entry.identity != null && entry.identity.uid >= 0)" in pma_src, (
        "getInstalledPackages must populate missing ApplicationInfo.uid from catalogue entry"
    )
    ama_src = AMA.read_text()
    m_inv = re.search(r"private static void invoke\(AccountServiceCall\.Body<RemoteException> body\).*?\n    \}", ama_src, re.S)
    assert m_inv is not None, "AccountManagerAdapter.invoke not found"
    inv = m_inv.group(0)
    assert "if (prev != null) PEER_CALL.remove();" in inv
    assert "Binder.clearCallingIdentity()" in inv
    assert "Binder.restoreCallingIdentity(bid);" in inv
    assert "PEER_CALL.set(prev);" in inv


CACHE_FIXTURE_HEAD = """package adapter.packagemanager;
import android.content.pm.PackageParser;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
public final class CacheFixtureResolver {
    static int parses;
    static final java.util.Map<String, Boolean> FEATURES = new java.util.HashMap<>();
    static String askFeature;
    static String overlayTarget;
    private static PackageParser.Package readManifest(String bundle, String path, long version,
            boolean verifySigning, boolean fullVersion) {
        parses++;
        if (askFeature != null) D2ManifestCache.recordFeature(askFeature, FEATURES.getOrDefault(askFeature, false));
        PackageParser.Package parsed = new PackageParser.Package();
        parsed.packageName = bundle;
        parsed.mOverlayTarget = overlayTarget;
        return parsed;
    }
    static PackageParser.Package readAdmittedSimulated(String bundle, String path, long version, String fp) {
        File code = new File(path);
        List<ApkMemberStamp> stamp = d2ManifestStamp(code);
        java.time.Instant stampedAt = D2ManifestCache.clock.get();
        boolean hasFp = fp != null && !fp.replace(":", "").isEmpty();
        D2ManifestCache.Key key = (hasFp && stamp != null)
                ? new D2ManifestCache.Key(bundle, path, version, true, stamp) : null;
        boolean racy = key != null && D2ManifestCache.racy(stamp, stampedAt);
        if (racy) D2ManifestCache.removeAdmitted(key);
        PackageParser.Package parsed = (key == null || racy) ? null : D2ManifestCache.getAdmitted(key);
        boolean hit = parsed != null;
        if (!hit) {
            parsed = d2ReadManifest(bundle, path, version, true, fp);
            if (key != null && !racy && parsed != null
                    && !D2ManifestCache.racy(stamp, D2ManifestCache.clock.get())) {
                D2ManifestCache.promoteToAdmitted(key);
            }
        }
        return parsed;
    }
    static void removeKey(String bundle, String path, long version) {
        List<ApkMemberStamp> stamp = d2ManifestStamp(new File(path));
        D2ManifestCache.remove(new D2ManifestCache.Key(bundle, path, version, true, stamp));
    }
    static void tryPromoteUnsigned(String bundle, String path, long version) {
        List<ApkMemberStamp> stamp = d2ManifestStamp(new File(path));
        D2ManifestCache.Key key = new D2ManifestCache.Key(bundle, path, version, false, stamp);
        d2ReadManifest(bundle, path, version, false, "ab:cd");
        D2ManifestCache.promoteToAdmitted(key);
        if (D2ManifestCache.getAdmitted(key) != null) throw new AssertionError("unsigned-promoted");
    }
    static void featureSource(java.util.function.Predicate<String> s) { D2ManifestCache.featureSource = s; }
    static void clock(java.util.function.Supplier<java.time.Instant> c) { D2ManifestCache.clock = c; }
    static void stampTime(java.util.function.UnaryOperator<FileTime> t) { D2ManifestCache.stampTime = t; }
"""

CACHE_TEST = r"""package adapter.packagemanager;
import android.content.pm.PackageParser;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
public final class R4zCacheTest {
    private static void check(boolean ok, String marker) { if (!ok) throw new AssertionError(marker); }
    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]).toAbsolutePath().normalize();
        CacheFixtureResolver.featureSource(f -> CacheFixtureResolver.FEATURES.getOrDefault(f, false));
        java.time.Instant later = java.time.Instant.now().plusSeconds(60);
        CacheFixtureResolver.clock(() -> later);

        // 1. 180 distinct packages (> 64 L1 cap) stay 100% warm in bounded L2 (512).
        Path dir = Files.createDirectory(root.resolve("pkgs"));
        Files.writeString(dir.resolve("base.apk"), "base");
        String code = dir.toString();
        PackageParser.Package[] firstPass = new PackageParser.Package[180];
        for (int i = 0; i < 180; i++) {
            firstPass[i] = CacheFixtureResolver.readAdmittedSimulated("com.app.p" + i, code, 1, "aa:bb");
            check(firstPass[i] != null, "first-pass-nonnull");
        }
        int parsesAfterWarm = CacheFixtureResolver.parses;
        check(parsesAfterWarm == 180, "first-pass-count");
        for (int i = 0; i < 180; i++) {
            var again = CacheFixtureResolver.readAdmittedSimulated("com.app.p" + i, code, 1, "aa:bb");
            check(again == firstPass[i], "l2-180-hit");
        }
        check(CacheFixtureResolver.parses == parsesAfterWarm, "l2-180-hit");

        // 2. Device feature flip invalidates L2 hit immediately.
        CacheFixtureResolver.askFeature = "android.hardware.nfc";
        CacheFixtureResolver.FEATURES.put("android.hardware.nfc", true);
        var f1 = CacheFixtureResolver.readAdmittedSimulated("com.feat.app", code, 1, "aa:bb");
        var f1Again = CacheFixtureResolver.readAdmittedSimulated("com.feat.app", code, 1, "aa:bb");
        check(f1 != null && f1Again == f1, "l2-feature-hit");
        CacheFixtureResolver.FEATURES.put("android.hardware.nfc", false);
        var f2 = CacheFixtureResolver.readAdmittedSimulated("com.feat.app", code, 1, "aa:bb");
        check(f2 != null && f2 != f1, "l2-feature-flip-misses");
        CacheFixtureResolver.askFeature = null;

        // 3. Overlay and missing BMS fingerprint never cached in L2.
        CacheFixtureResolver.overlayTarget = "android";
        int p0 = CacheFixtureResolver.parses;
        CacheFixtureResolver.readAdmittedSimulated("com.ovl.app", code, 1, "aa:bb");
        CacheFixtureResolver.readAdmittedSimulated("com.ovl.app", code, 1, "aa:bb");
        check(CacheFixtureResolver.parses == p0 + 2, "l2-overlay-uncached");
        CacheFixtureResolver.overlayTarget = null;
        p0 = CacheFixtureResolver.parses;
        CacheFixtureResolver.readAdmittedSimulated("com.nofp.app", code, 1, "");
        CacheFixtureResolver.readAdmittedSimulated("com.nofp.app", code, 1, "");
        check(CacheFixtureResolver.parses == p0 + 2, "l2-nofp-uncached");

        // 4. Unsigned key is never promoted to L2.
        CacheFixtureResolver.tryPromoteUnsigned("com.unsigned.app", code, 1);

        // 5. D2ManifestCache.remove() evicts from L2 too.
        var rem = CacheFixtureResolver.readAdmittedSimulated("com.rem.app", code, 1, "aa:bb");
        CacheFixtureResolver.removeKey("com.rem.app", code, 1);
        p0 = CacheFixtureResolver.parses;
        var rem2 = CacheFixtureResolver.readAdmittedSimulated("com.rem.app", code, 1, "aa:bb");
        check(rem2 != rem && CacheFixtureResolver.parses == p0 + 1, "l2-evicted-on-remove");

        // 6. Racy clock rewind evicts L2 entry (Codex R2 A1).
        java.time.Instant t0 = java.time.Instant.parse("2026-12-22T00:00:00Z");
        CacheFixtureResolver.stampTime(t -> FileTime.from(t0));
        CacheFixtureResolver.clock(() -> t0.plusMillis(200));
        var rw = CacheFixtureResolver.readAdmittedSimulated("com.rw.app", code, 1, "aa:bb");
        check(CacheFixtureResolver.readAdmittedSimulated("com.rw.app", code, 1, "aa:bb") == rw, "rw-kept");
        CacheFixtureResolver.clock(() -> t0.minusSeconds(1));
        check(CacheFixtureResolver.readAdmittedSimulated("com.rw.app", code, 1, "aa:bb") != rw, "rw-not-served");
        CacheFixtureResolver.clock(() -> t0.plusMillis(200));
        p0 = CacheFixtureResolver.parses;
        check(CacheFixtureResolver.readAdmittedSimulated("com.rw.app", code, 1, "aa:bb") != rw
                && CacheFixtureResolver.parses == p0 + 1, "rw-evicted");
        CacheFixtureResolver.stampTime(t -> t);
        CacheFixtureResolver.clock(() -> later);

        // 7. L2 is strictly bounded at 512 entries: 512 newer keys evict the oldest.
        var oldest = CacheFixtureResolver.readAdmittedSimulated("com.bound.k0", code, 1, "aa:bb");
        for (int i = 1; i <= 512; i++) {
            CacheFixtureResolver.readAdmittedSimulated("com.bound.k" + i, code, 1, "aa:bb");
        }
        p0 = CacheFixtureResolver.parses;
        var reloaded = CacheFixtureResolver.readAdmittedSimulated("com.bound.k0", code, 1, "aa:bb");
        check(reloaded != oldest && CacheFixtureResolver.parses == p0 + 1, "l2-bounded-512");
        System.out.println("PASS r4z-cache");
    }
}
"""

PM_STUBS = {
    "android/os/Process.java": "package android.os; public class Process { public static int uid = 20010010; public static int pid = 100; public static int myUid() { return uid; } public static int myPid() { return pid; } }",
    "android/os/Binder.java": "package android.os; public class Binder { public static int uid = 20010010; public static int pid = 100; public static int getCallingUid() { return uid; } public static int getCallingPid() { return pid; } }",
    "android/os/RemoteException.java": "package android.os; public class RemoteException extends Exception { public RemoteException() {} public RemoteException(String m) { super(m); } }",
    "android/app/ActivityThread.java": "package android.app; public class ActivityThread { public static String pkg = \"com.google.android.gms\"; public static String currentPackageName() { return pkg; } }",
    "android/content/pm/ApplicationInfo.java": "package android.content.pm; public class ApplicationInfo { public String packageName; public int uid = -1; public boolean enabled = true; }",
    "android/content/pm/PackageInfo.java": "package android.content.pm; public class PackageInfo { public String packageName; public ApplicationInfo applicationInfo; public long firstInstallTime; public long lastUpdateTime; }",
    "android/content/pm/PackageManager.java": "package android.content.pm; public class PackageManager { public static final int PERMISSION_GRANTED = 0; public static final int PERMISSION_DENIED = -1; }",
    "android/content/pm/PackageInfoList.java": "package android.content.pm; import java.util.List; public class PackageInfoList { private final List<PackageInfo> list; public PackageInfoList(List<PackageInfo> list) { this.list = list; } public List<PackageInfo> getList() { return list; } }",
    "android/content/pm/ParceledListSlice.java": "package android.content.pm; import java.util.List; public class ParceledListSlice<T> { private final List<T> list; public ParceledListSlice(List<T> list) { this.list = list; } public List<T> getList() { return list; } }",
    "android/content/pm/PackageParser.java": "package android.content.pm; public final class PackageParser { public static final class Package { public String packageName; public String mOverlayTarget; } }",
    "org/json/JSONArray.java": "package org.json; public class JSONArray { public JSONArray(String s) throws JSONException {} public int length() { return 0; } public String getString(int i) { return \"\"; } }",
    "org/json/JSONObject.java": "package org.json; public class JSONObject { public JSONObject(String s) throws JSONException {} public String optString(String k, String d) { return d; } }",
    "org/json/JSONException.java": "package org.json; public class JSONException extends Exception {}",
    "adapter/core/AdapterLog.java": "package adapter.core; public class AdapterLog { public static void e(String t, String m) {} public static void e(String t, String m, Throwable e) {} }",
    "adapter/activity/D2OperationPermission.java": "package adapter.activity; public class D2OperationPermission { public static String authPkg; public static String authenticatedPackage() { return authPkg; } }",
    "adapter/webview/PreinstalledApkInfoBuilder.java": "package adapter.webview; public class PreinstalledApkInfoBuilder { public static String apkPathFor(String pkg) { return \"com.preinstalled.wv\".equals(pkg) ? \"/system/wv.apk\" : null; } }",
    "adapter/appops/AppOpsManagerAdapter.java": """package adapter.appops;
import java.util.*;
public class AppOpsManagerAdapter {
    public static final Set<String> grantedKeys = new HashSet<>();
    public static int verifyCalls;
    public static int verifyOhPermission(int uid, String pkg, String ohPerm) {
        verifyCalls++;
        return grantedKeys.contains(uid + ":" + pkg + ":" + ohPerm) ? 0 : -1;
    }
}""",
    "adapter/packagemanager/PermissionMapper.java": """package adapter.packagemanager;
public class PermissionMapper {
    public static String[] mapToOHAll(String perm) {
        if ("android.permission.CAMERA".equals(perm)) return new String[] { "ohos.permission.CAMERA" };
        if ("android.permission.INJECT_EVENTS".equals(perm)) return new String[] { "ohos.permission.android.INJECT_EVENTS" };
        return new String[] { "ohos.permission.android." + perm };
    }
}""",
    "adapter/packagemanager/UserQueryPolicy.java": "package adapter.packagemanager; public class UserQueryPolicy { public boolean admitPackageQuery(long flags, int userId, String op) { return true; } }",
    "adapter/packagemanager/NormalPermissionPolicy.java": """package adapter.packagemanager;
import java.util.*;
public class NormalPermissionPolicy {
    public static final Set<String> normalGrants = new HashSet<>();
    public boolean grantsToPackage(String perm, String pkg) { return normalGrants.contains(perm + ":" + pkg); }
}""",
    "adapter/packagemanager/BmsInstallationIdentity.java": """package adapter.packagemanager;
public class BmsInstallationIdentity {
    public final String packageName;
    public final int uid;
    public final long installTime;
    public final long updateTime;
    public BmsInstallationIdentity(String pkg, int uid) {
        this.packageName = pkg; this.uid = uid; this.installTime = 100L; this.updateTime = 200L;
    }
}""",
    "adapter/packagemanager/BmsMinimalPackageRecord.java": """package adapter.packagemanager;
public class BmsMinimalPackageRecord {
    public enum Status { PRESENT, ABSENT, DENIED }
    private final Status status;
    private final BmsInstallationIdentity identity;
    public BmsMinimalPackageRecord(Status status, BmsInstallationIdentity id) { this.status = status; this.identity = id; }
    public Status status() { return status; }
    public BmsInstallationIdentity identity() { return identity; }
}""",
    "adapter/packagemanager/GmsBmsCatalogue.java": """package adapter.packagemanager;
public class GmsBmsCatalogue {
    public static class Entry {
        public final BmsInstallationIdentity identity;
        public final boolean enabled;
        public Entry(String pkg, int uid, boolean enabled) {
            this.identity = new BmsInstallationIdentity(pkg, uid);
            this.enabled = enabled;
        }
    }
}""",
    "adapter/packagemanager/GmsPackageQueries.java": """package adapter.packagemanager;
import java.util.*;
public class GmsPackageQueries {
    public static List<String> fixtureNames = new ArrayList<>();
    public static Map<String, GmsBmsCatalogue.Entry> fixtureEntries = new HashMap<>();
    public static int snapshotChecks;
    public static class View {
        public final Map<String, GmsBmsCatalogue.Entry> entries;
        public View(String caller, boolean m403) { this.entries = new HashMap<>(fixtureEntries); }
        public List<String> visibleNames() { return new ArrayList<>(fixtureNames); }
        public void requireSnapshotCurrent() { snapshotChecks++; }
    }
    public static View enterInstalledCatalogueScope(View view) { return null; }
    public static void exitInstalledCatalogueScope(View previous) {}
}""",
    "adapter/packagemanager/PackageInfoBuilder.java": "package adapter.packagemanager; import android.content.pm.PackageInfo; public class PackageInfoBuilder { public static PackageInfo fromBundleInfo(String j, PackageManagerAdapter.PackageReadRoute r) { return null; } }",
    "adapter/packagemanager/AndroidPackageResolver.java": """package adapter.packagemanager;
import android.content.pm.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
public class AndroidPackageResolver {
    public static final String PLATFORM_PACKAGE = "android";
    public static final AtomicInteger getPackageInfoCalls = new AtomicInteger();
    public static final AtomicInteger getApplicationInfoCalls = new AtomicInteger();
    public static final Set<String> workerThreadNames = Collections.synchronizedSet(new HashSet<>());
    public static volatile boolean returnNegativeUidOnPkgInfo;
    public static volatile String failPackage;
    public static Map<String, Integer> appUids = new HashMap<>();
    public static boolean canResolve(String pkg, PackageManagerAdapter.PackageReadRoute route) { return false; }
    public static PackageInfo getPackageInfo(String pkg, int flags, PackageManagerAdapter.PackageReadRoute route) {
        getPackageInfoCalls.incrementAndGet();
        workerThreadNames.add(Thread.currentThread().getName());
        if (pkg.equals(failPackage)) throw new IllegalStateException("boom:" + pkg);
        PackageInfo pi = new PackageInfo();
        pi.packageName = pkg;
        pi.applicationInfo = new ApplicationInfo();
        pi.applicationInfo.packageName = pkg;
        pi.applicationInfo.uid = returnNegativeUidOnPkgInfo ? -1 : appUids.getOrDefault(pkg, -1);
        return pi;
    }
    public static ApplicationInfo getApplicationInfo(String pkg, int flags, PackageManagerAdapter.PackageReadRoute route) {
        getApplicationInfoCalls.incrementAndGet();
        Integer u = appUids.get(pkg);
        if (u == null) return null;
        ApplicationInfo ai = new ApplicationInfo();
        ai.packageName = pkg;
        ai.uid = u;
        return ai;
    }
}""",
}

PMA_FIXTURE_HEAD = """package adapter.packagemanager;
import adapter.core.AdapterLog;
import android.content.pm.*;
import java.util.*;
public class PackageManagerAdapter {
    static final String TAG = "PM";
    static final UserQueryPolicy sUsers = new UserQueryPolicy();
    static final NormalPermissionPolicy sNormalPermissions = new NormalPermissionPolicy();
    static volatile boolean sNormalPermissionFailureNoted;
    private boolean appDefinedPermissionGrantedFor(String perm, String pkg) { return false; }
    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2) {}
    static volatile PackageReadRoute fixtureRoute = new PackageReadRoute(true, true, true, true, true);
    static PackageReadRoute packageReadRoute() { return fixtureRoute; }
    static boolean noPackageName(String s) { return s == null || s.isEmpty(); }
    static boolean localOrdinaryQuery(PackageReadRoute r) { return false; }
    static void logBridged(String m, String d) {}
    static void logPartial(String m, String d) {}
    static PackageInfo withGmsSharedUser(PackageInfo p) { return p; }
    PackageInfo getPackageInfo(String pkg, long flags, int userId, PackageReadRoute route) { return null; }
    static String nativeGetAllBundleInfos(int flags) { return "[]"; }
    static int nativeGetUidCalls;
    static int nativeGetUidByBundleName(String pkg) { nativeGetUidCalls++; return -1; }
    static int nativeCheckPermission(String pkg, String ohPerm) { return PackageManager.PERMISSION_DENIED; }
    static int minimalRecordCalls;
    static final Map<String, BmsMinimalPackageRecord> minimalRecords = new HashMap<>();
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String pkg, PackageReadRoute route) {
        minimalRecordCalls++;
        return minimalRecords.getOrDefault(pkg, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.ABSENT, null));
    }
"""

PMA_TEST = r"""package adapter.packagemanager;
import android.content.pm.*;
import adapter.appops.AppOpsManagerAdapter;
import java.util.*;
public final class R4zPmTest {
    private static void check(boolean ok, String marker) { if (!ok) throw new AssertionError(marker); }
    public static void main(String[] args) throws Exception {
        PackageManagerAdapter pm = new PackageManagerAdapter();
        GmsPackageQueries.fixtureNames.clear();
        GmsPackageQueries.fixtureEntries.clear();
        AndroidPackageResolver.appUids.clear();
        for (int i = 0; i < 180; i++) {
            String pkg = "com.hk.app" + i;
            int uid = 20011000 + i;
            GmsPackageQueries.fixtureNames.add(pkg);
            GmsPackageQueries.fixtureEntries.put(pkg, new GmsBmsCatalogue.Entry(pkg, uid, i % 2 == 0));
            AndroidPackageResolver.appUids.put(pkg, uid);
            PackageManagerAdapter.minimalRecords.put(pkg, new BmsMinimalPackageRecord(
                    BmsMinimalPackageRecord.Status.PRESENT, new BmsInstallationIdentity(pkg, uid)));
        }
        AppOpsManagerAdapter.grantedKeys.clear();
        AppOpsManagerAdapter.grantedKeys.add("20011042:com.hk.app42:ohos.permission.CAMERA");

        // 1. getPackagesHoldingPermissions across 180 APKs uses knownUid -> 0 getApplicationInfo / 0 minimalRecord calls!
        AndroidPackageResolver.returnNegativeUidOnPkgInfo = true; // verifies getInstalledPackages backfills uid from entry!
        AndroidPackageResolver.getApplicationInfoCalls.set(0);
        AndroidPackageResolver.getPackageInfoCalls.set(0);
        AndroidPackageResolver.workerThreadNames.clear();
        PackageManagerAdapter.nativeGetUidCalls = 0;
        PackageManagerAdapter.minimalRecordCalls = 0;
        AppOpsManagerAdapter.verifyCalls = 0;

        ParceledListSlice<PackageInfo> held = pm.getPackagesHoldingPermissions(
                new String[] { "android.permission.CAMERA" }, 0, 200);
        check(held.getList().size() == 1 && "com.hk.app42".equals(held.getList().get(0).packageName), "gphp-exact-holder");
        check(held.getList().get(0).applicationInfo.uid == 20011042, "gphp-uid-backfilled");
        check(AndroidPackageResolver.getApplicationInfoCalls.get() == 0, "gphp-zero-appinfo-calls");
        check(PackageManagerAdapter.nativeGetUidCalls == 0, "gphp-zero-native-uid-calls");
        check(PackageManagerAdapter.minimalRecordCalls == 0, "gphp-zero-minimal-record-calls");
        check(AppOpsManagerAdapter.verifyCalls == 180, "gphp-all-180-checked");
        check(AndroidPackageResolver.workerThreadNames.stream().anyMatch(n -> n.startsWith("PmInstalledWarm-")),
                "installed-used-parallel-workers");

        // 2. DroidGuard INJECT_EVENTS returns empty list with 0 getApplicationInfo calls.
        AndroidPackageResolver.getApplicationInfoCalls.set(0);
        ParceledListSlice<PackageInfo> inject = pm.getPackagesHoldingPermissions(
                new String[] { "android.permission.INJECT_EVENTS" }, 0, 200);
        check(inject.getList().isEmpty(), "droidguard-inject-empty");
        check(AndroidPackageResolver.getApplicationInfoCalls.get() == 0, "droidguard-zero-appinfo");

        // 3. Null permission in array short-circuits before getInstalledPackages.
        AndroidPackageResolver.getPackageInfoCalls.set(0);
        ParceledListSlice<PackageInfo> withNull = pm.getPackagesHoldingPermissions(
                new String[] { "android.permission.CAMERA", null }, 0, 200);
        check(withNull.getList().isEmpty() && AndroidPackageResolver.getPackageInfoCalls.get() == 0,
                "gphp-null-perm-shortcircuit");

        // 4. Direct checkPermission(perm, foreignPkg, userId) under route.admitted() uses lightweight BMS minimal record,
        //    NOT AndroidPackageResolver.getApplicationInfo (no APK parsing/signing!).
        AndroidPackageResolver.getApplicationInfoCalls.set(0);
        PackageManagerAdapter.minimalRecordCalls = 0;
        int rGrant = pm.checkPermission("android.permission.CAMERA", "com.hk.app42", 200);
        check(rGrant == PackageManager.PERMISSION_GRANTED, "direct-checkperm-granted");
        check(PackageManagerAdapter.minimalRecordCalls == 1, "direct-checkperm-used-minimal-record");
        check(AndroidPackageResolver.getApplicationInfoCalls.get() == 0, "direct-checkperm-zero-appinfo");

        // 5. Absent foreign package under route.admitted() fails closed DENIED without calling getApplicationInfo.
        AndroidPackageResolver.getApplicationInfoCalls.set(0);
        int rAbsent = pm.checkPermission("android.permission.CAMERA", "com.ghost.absent", 200);
        check(rAbsent == PackageManager.PERMISSION_DENIED, "direct-checkperm-absent-denied");
        check(AndroidPackageResolver.getApplicationInfoCalls.get() == 0, "direct-checkperm-absent-zero-appinfo");

        // 6. Non-admitted route falls back to AndroidPackageResolver.getApplicationInfo.
        PackageManagerAdapter.fixtureRoute = new PackageManagerAdapter.PackageReadRoute(false, false, false, false, false);
        AndroidPackageResolver.getApplicationInfoCalls.set(0);
        int rLegacy = pm.checkPermission("android.permission.CAMERA", "com.hk.app42", 200);
        check(rLegacy == PackageManager.PERMISSION_GRANTED && AndroidPackageResolver.getApplicationInfoCalls.get() == 1,
                "legacy-route-uses-appinfo");
        PackageManagerAdapter.fixtureRoute = new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true);

        // 7. Same-UID cross-PID Binder caller MUST NOT spawn parallel workers (which would lend myPid!).
        android.os.Binder.uid = android.os.Process.myUid();
        android.os.Binder.pid = android.os.Process.myPid() + 77;
        AndroidPackageResolver.workerThreadNames.clear();
        PackageInfoList crossPidList = pm.getInstalledPackages(0, 200);
        check(crossPidList.getList().size() == 180, "cross-pid-size");
        check(AndroidPackageResolver.workerThreadNames.stream().noneMatch(n -> n.startsWith("PmInstalledWarm-")),
                "cross-pid-no-parallel-worker");
        android.os.Binder.pid = android.os.Process.myPid();

        // 8. Order preservation + exception propagation from parallel worker.
        PackageInfoList ordered = pm.getInstalledPackages(0, 200);
        for (int i = 0; i < 180; i++) {
            check(("com.hk.app" + i).equals(ordered.getList().get(i).packageName), "parallel-order");
            check(ordered.getList().get(i).applicationInfo.enabled == (i % 2 == 0), "parallel-enabled");
        }
        AndroidPackageResolver.failPackage = "com.hk.app99";
        boolean threw = false;
        try {
            pm.getInstalledPackages(0, 200);
        } catch (IllegalStateException expected) {
            threw = expected.getMessage().contains("boom:com.hk.app99");
        } finally {
            AndroidPackageResolver.failPackage = null;
        }
        check(threw, "parallel-exception-propagated");
        System.out.println("PASS r4z-pm");
    }
}
"""


def run_suite(jdk: Path, apr_src: str, pma_src: str, ama_src: str, expected_fail: str | None = None) -> bool:
    with tempfile.TemporaryDirectory(prefix="r4z-") as tmp:
        root = Path(tmp)
        src_dir = root / "src"
        for rel, content in PM_STUBS.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)

        # 1. Cache fixture (real D2ManifestCache + d2ReadManifest)
        apr_body = "".join(extract_member(apr_src, sig) for sig in APR_MEMBERS)
        (src_dir / "adapter/packagemanager/CacheFixtureResolver.java").write_text(
            CACHE_FIXTURE_HEAD + apr_body + "}\n"
        )
        (src_dir / "adapter/packagemanager/R4zCacheTest.java").write_text(CACHE_TEST)

        # 2. PM fixture (real getInstalledPackages, checkPermission, getPackagesHoldingPermissions)
        pma_body = "".join(extract_member(pma_src, sig) for sig in PMA_MEMBERS)
        (src_dir / "adapter/packagemanager/PackageManagerAdapter.java").write_text(
            PMA_FIXTURE_HEAD + pma_body + "}\n"
        )
        (src_dir / "adapter/packagemanager/R4zPmTest.java").write_text(PMA_TEST)

        # 3. AccountManagerAdapter.invoke() fixture (real invoke() method)
        (src_dir / "adapter/core/AccountServiceCall.java").write_text(
            "package adapter.core;\n"
            "public final class AccountServiceCall {\n"
            "    public interface Body<E extends Throwable> { void run() throws E; }\n"
            "    public static <E extends Throwable> void run(Body<E> b) throws E { b.run(); }\n"
            "}\n"
        )
        (src_dir / "adapter/account").mkdir(parents=True, exist_ok=True)
        ama_invoke = extract_member(ama_src, "    private static void invoke(AccountServiceCall.Body<RemoteException> body)")
        (src_dir / "adapter/account/R4zAccountInvokeTest.java").write_text(
            "package adapter.account;\n"
            "import adapter.core.AccountServiceCall;\n"
            "import adapter.core.AdapterLog;\n"
            "import android.os.RemoteException;\n"
            "public final class R4zAccountInvokeTest {\n"
            "    static final String TAG = \"Acct\";\n"
            "    record PeerCallContext(int uid, String pkg) {}\n"
            "    static final ThreadLocal<PeerCallContext> PEER_CALL = new ThreadLocal<>();\n"
            "    static final class AccountLogic { static final class RemoteFailure extends Exception { RemoteFailure(String m) { super(m); } } }\n"
            "    static final class Binder {\n"
            "        static int callingUid = 20010203;\n"
            "        static long clearCallingIdentity() { int old = callingUid; callingUid = 20010202; return old; }\n"
            "        static void restoreCallingIdentity(long tok) { callingUid = (int) tok; }\n"
            "    }\n"
            "    static void check(boolean ok, String m) { if (!ok) throw new AssertionError(m); }\n"
            + ama_invoke +
            "    public static void main(String[] args) throws Exception {\n"
            "        PeerCallContext vending = new PeerCallContext(20010203, \"com.android.vending\");\n"
            "        PEER_CALL.set(vending);\n"
            "        Binder.callingUid = 20010203;\n"
            "        invoke(() -> {\n"
            "            check(PEER_CALL.get() == null, \"auth-sees-own-identity\");\n"
            "            check(Binder.callingUid == 20010202, \"auth-sees-cleared-binder-uid\");\n"
            "        });\n"
            "        check(PEER_CALL.get() == vending, \"peer-restored-after-invoke\");\n"
            "        check(Binder.callingUid == 20010203, \"binder-restored-after-invoke\");\n"
            "        boolean failed = false;\n"
            "        try {\n"
            "            invoke(() -> { throw new RemoteException(\"boom\"); });\n"
            "        } catch (AccountLogic.RemoteFailure expected) {\n"
            "            failed = true;\n"
            "        }\n"
            "        check(failed && PEER_CALL.get() == vending && Binder.callingUid == 20010203, \"peer-restored-on-error\");\n"
            "        PEER_CALL.remove();\n"
            "        System.out.println(\"PASS r4z-account-invoke\");\n"
            "    }\n"
            "}\n"
        )

        files = [str(p) for p in sorted(src_dir.rglob("*.java"))]
        built = subprocess.run(
            [str(jdk / "javac"), "--release", "17", "-d", str(root / "classes"), *files],
            capture_output=True, text=True,
        )
        if built.returncode != 0:
            raise RuntimeError("javac failed:\n" + built.stderr)

        work = root / "work"
        work.mkdir()
        all_out = ""
        all_err = ""
        any_failed = False
        for main_cls, extra in (
            ("adapter.packagemanager.R4zCacheTest", [str(work)]),
            ("adapter.packagemanager.R4zPmTest", []),
            ("adapter.account.R4zAccountInvokeTest", []),
        ):
            r = subprocess.run(
                [str(jdk / "java"), "-cp", str(root / "classes"), main_cls, *extra],
                capture_output=True, text=True, timeout=120,
            )
            all_out += r.stdout
            all_err += r.stderr
            if r.returncode != 0:
                any_failed = True
        if expected_fail is None:
            if any_failed:
                raise AssertionError(all_out + all_err)
            print(all_out, end="", flush=True)
            return True
        return any_failed and f"java.lang.AssertionError: {expected_fail}" in all_err


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    opts = parser.parse_args()

    apr_src = APR.read_text()
    pma_src = PMA.read_text()
    ama_src = AMA.read_text()
    verify_source_invariants(apr_src, pma_src)

    jdk = hostreq.jdk_bin(__file__)
    print(f"HOST {platform.node()} {platform.system()} {platform.machine()} {jdk}", flush=True)
    run_suite(jdk, apr_src, pma_src, ama_src)
    if not opts.selftest_mutations:
        print("PASS r4z-droidguard-pm-scalability", flush=True)
        return 0

    killed = 0
    for label, which, before, after, marker in MUTANTS:
        src = apr_src if which == "APR" else (pma_src if which == "PMA" else ama_src)
        if src.count(before) != 1:
            raise AssertionError(f"{label}: anchor count={src.count(before)} (expected 1)")
        mut_apr = apr_src.replace(before, after, 1) if which == "APR" else apr_src
        mut_pma = pma_src.replace(before, after, 1) if which == "PMA" else pma_src
        mut_ama = ama_src.replace(before, after, 1) if which == "AMA" else ama_src
        dead = run_suite(jdk, mut_apr, mut_pma, mut_ama, expected_fail=marker)
        killed += int(dead)
        print(f"{label} {'KILLED' if dead else 'SURVIVED'} {marker}", flush=True)
    print(f"MUTANTS {killed}/{len(MUTANTS)} KILLED", flush=True)
    return int(killed != len(MUTANTS))


if __name__ == "__main__":
    raise SystemExit(main())
