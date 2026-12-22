#!/usr/bin/env python3
# host-suite: darwin-safe
"""Behavioral host test and mutation suite for PR-M4: non-core BMS-verified GMS visibility under D2."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

QUERIES = "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java"
TRUST = "src/framework/app-bridge/package-manager/java/GmsPackageTrust.java"
IDENTITY = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
VISIBILITY = "src/framework/app-bridge/package-manager/java/GmsPackageVisibility.java"
PMA = "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
REAL_FILES = [QUERIES, TRUST, IDENTITY, VISIBILITY]

MUTANTS = [
    (
        "M4_blocks_all_noncore",
        QUERIES,
        "if (!core(self.packageName) && !(route.m403() && route.d2() && name != null && core(name))) return false;",
        "if (!core(self.packageName)) return false;",
    ),
    (
        "M4_ignores_d2_gate",
        QUERIES,
        "if (!core(self.packageName) && !(route.m403() && route.d2() && name != null && core(name))) return false;",
        "if (!core(self.packageName) && !(route.m403() && name != null && core(name))) return false;",
    ),
    (
        "M4_allows_noncore_target",
        QUERIES,
        "if (!core(self.packageName) && !(route.m403() && route.d2() && name != null && core(name))) return false;",
        "if (!core(self.packageName) && !(route.m403() && route.d2())) return false;",
    ),
    (
        "M4_unpinned_core_signer",
        QUERIES,
        "            return isSignedCorePin(name, entry) ? entry : null;",
        "            return entry;",
    ),
    (
        "M4_name_only_without_queries",
        QUERIES,
        "if(!(targetApk.isForceQueryable()&&isSignedCorePin(name,target))) {",
        "if(!(true)) {",
    ),
    (
        "M4_aosp_user_scale",
        QUERIES,
        "|| installed.user() != ohUser || installed.uid() / OH_BASE_USER_RANGE != ohUser",
        "|| installed.user() != user",
    ),
    (
        "M4_ignores_target_uid_user",
        QUERIES,
        "|| installed.user() != ohUser || installed.uid() / OH_BASE_USER_RANGE != ohUser",
        "|| installed.user() != ohUser",
    ),
    (
        "M4_components_match_admits",
        QUERIES,
        "if(!(targetApk.isForceQueryable()&&isSignedCorePin(name,target))) {",
        "if(!(targetApk.isForceQueryable()&&isSignedCorePin(name,target))"
        "&&!GmsModernMetadata.componentsMatch(own,targetApk,new HashSet<>(own.getProtectedBroadcasts()))) {",
    ),
    (
        "M4_skips_recheck_foreign_core",
        QUERIES,
        "                GmsBmsCatalogue.Entry now = discoverSignedCore(entry.identity.packageName);\n"
        "                if (now == null) throw new SecurityException(\"Foreign core installation changed\");\n"
        "                entry.identity.requireSame(now.identity);",
        "                // skipped drift check",
    ),
]

STUBS = {
    "android/os/Binder.java": """package android.os;
public class Binder {
    public static volatile int callingUid = 20010099;
    public static volatile int callingPid = 1001;
    public static int getCallingUid() { return callingUid; }
    public static int getCallingPid() { return callingPid; }
}
""",
    "android/os/Process.java": """package android.os;
public final class Process {
    public static final int INVALID_UID = -1;
    public static volatile int uid = 20010099;
    public static volatile int pid = 1001;
    public static int myUid() { return uid; }
    public static int myPid() { return pid; }
}
""",
    "android/os/UserHandle.java": """package android.os;
public final class UserHandle {
    public static int getUserId(int uid) { return uid / 100000; }  // AOSP PER_USER_RANGE (not OH's 200000)
}
""",
    "android/app/ActivityThread.java": """package android.app;
public final class ActivityThread {
    public static volatile String pkg = "com.google.android.youtube";
    public static String currentPackageName() { return pkg; }
}
""",
    "org/json/JSONException.java": "package org.json; public class JSONException extends Exception { public JSONException(String m) { super(m); } }",
    "org/json/JSONObject.java": """package org.json;
public class JSONObject {
    final String raw;
    public JSONObject(String s) throws JSONException {
        if (s == null || s.isEmpty()) throw new JSONException("empty");
        this.raw = s;
    }
    public JSONObject getJSONObject(String k) { return this; }
    public Object get(String k) { return Boolean.TRUE; }
    public long getLong(String k) { return 1L; }
}
""",
    "com/android/server/pm/pkg/AndroidPackage.java": """package com.android.server.pm.pkg;
import java.util.*;
public class AndroidPackage {
    public final Set<String> queries = new HashSet<>();
    public final Set<String> permissions = new HashSet<>();
    public final Set<String> protectedBroadcasts = new HashSet<>();
    public boolean forceQueryable = false;
    public int targetSdk = 35;
    public Set<String> getQueriesPackages() { return queries; }
    public Set<String> getRequestedPermissions() { return permissions; }
    public Set<String> getProtectedBroadcasts() { return protectedBroadcasts; }
    public Set<String> getUsesLibraries() { return Collections.emptySet(); }
    public Set<String> getUsesOptionalLibraries() { return Collections.emptySet(); }
    public Set<String> getLibraryNames() { return Collections.emptySet(); }
    public int getTargetSdkVersion() { return targetSdk; }
    public boolean isForceQueryable() { return forceQueryable; }
}
""",
    "adapter/core/GmsM403Flags.java": """package adapter.core;
public final class GmsM403Flags {
    public static volatile boolean enabled = true;
    public static boolean anyEnabled() { return enabled; }
    public static boolean visibility() { return enabled; }
}
""",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.packagemanager.BmsInstallationIdentity;
public final class GmsM403Runtime {
    public static volatile BmsInstallationIdentity self;
    public static String preparedPackageName() { return self == null ? null : self.packageName; }
    public static BmsInstallationIdentity principal() { return principal(GmsM403Flags.anyEnabled()); }
    public static BmsInstallationIdentity principal(boolean m403) {
        if (!m403 || self == null) throw new IllegalStateException("principal unavailable");
        return self;
    }
}
""",
    "adapter/activity/D2OperationPermission.java": """package adapter.activity;
public final class D2OperationPermission {
    public static boolean hasOperationScope() { return false; }
    public static String authenticatedPackage() { return null; }
}
""",
    "adapter/webview/PreinstalledApkInfoBuilder.java": """package adapter.webview;
public final class PreinstalledApkInfoBuilder {
    public static String apkPathFor(String name) { return null; }
}
""",
    "adapter/packagemanager/AndroidPackageResolver.java": """package adapter.packagemanager;
public final class AndroidPackageResolver {
    static boolean isSystemPartition(String apk) { return apk.startsWith("/system/"); }
    public static final String PLATFORM_PACKAGE = "android";
    public static boolean canResolve(String name, PackageManagerAdapter.PackageReadRoute route) { return true; }
    public static boolean verifiedPreinstalledApk(String name) { return false; }
}
""",
    "adapter/packagemanager/BmsMinimalPackageRecord.java": """package adapter.packagemanager;
public record BmsMinimalPackageRecord(Status status, BmsInstallationIdentity identity, boolean enabled, long versionCode) {
    public enum Status { PRESENT, ABSENT, DENIED, READ_FAILED, DISABLED }
    static BmsMinimalPackageRecord failed(Status status) { return new BmsMinimalPackageRecord(status, null, false, 0); }
}
""",
    "adapter/packagemanager/GmsBmsCatalogue.java": """package adapter.packagemanager;
import java.util.*;
final class GmsBmsCatalogue {
    static final class Entry {
        final BmsInstallationIdentity identity;
        final boolean enabled;
        final long versionCode;
        final String fingerprint;
        Entry(BmsInstallationIdentity id, boolean enabled, long vc, String fp) {
            this.identity = id; this.enabled = enabled; this.versionCode = vc; this.fingerprint = fp;
        }
    }
    static GmsBmsCatalogue current(boolean m403) { throw new IllegalStateException("non-core has no bulk catalogue"); }
    Entry get(String n) { return null; }
    List<Entry> all() { return Collections.emptyList(); }
}
""",
    "android/content/pm/PackageManager.java": "package android.content.pm;public class PackageManager {public static final int MATCH_SYSTEM_ONLY=0x100000;}",
    "adapter/packagemanager/GmsModernMetadata.java": """package adapter.packagemanager;
import com.android.server.pm.pkg.AndroidPackage;
import java.util.*;
final class GmsModernMetadata {
    static java.io.File committedBase(BmsInstallationIdentity id) { return new java.io.File(id.codePath); }
    static final Map<String, AndroidPackage> apks = new HashMap<>();
    static volatile boolean matchComponents = false;
    static volatile java.util.function.Consumer<String> onRead;
    static AndroidPackage read(BmsInstallationIdentity id, Runnable requireCurrent) {
        requireCurrent.run();
        var hook = onRead;
        if (hook != null) hook.accept(id.packageName);
        AndroidPackage pkg = apks.get(id.packageName);
        if (pkg == null) throw new IllegalStateException("missing apk " + id.packageName);
        requireCurrent.run();
        return pkg;
    }
    static AndroidPackage readPinnedForeign(BmsInstallationIdentity id, long v, Runnable requireCurrent) {
        return read(id, requireCurrent);
    }
    static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity id, long v) {
        return null;
    }
    static boolean componentsMatch(AndroidPackage q, AndroidPackage t, Set<String> pb) {
        return matchComponents;
    }
}
""",
    "adapter/packagemanager/PackageManagerAdapter.java": """package adapter.packagemanager;
import java.util.*;
public final class PackageManagerAdapter {
    public record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2, int targetUser) {
        static final int CALLER_USER = -10000;
        public PackageReadRoute(boolean a, boolean v, boolean c, boolean m, boolean d) { this(a, v, c, m, d, CALLER_USER); }
        PackageReadRoute forUser(int u) { return new PackageReadRoute(admitted, visibility, content, m403, d2, u); }
        boolean hasTargetUser() { return targetUser != CALLER_USER; }
    }
    public record D2Installation(String bundle, int uid, int user, int token, String codePath,
            String fingerprint, long installTime, long updateTime, long version, List<String> uidMembers) {}
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n, PackageReadRoute r) {
        return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DISABLED);
    }
    public static final Map<String, D2Installation> discovered = new HashMap<>();
    public static final Map<String, BmsInstallationIdentity> selfIdentities = new HashMap<>();
    public static volatile int discoverCalls = 0;
    public static BmsInstallationIdentity d2InstalledIdentity(String pkg) {
        BmsInstallationIdentity id = selfIdentities.get(pkg);
        if (id == null) throw new SecurityException("UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA");
        return id;
    }
    public static String gmsCommittedBundleInfo(String pkg) {
        if (!selfIdentities.containsKey(pkg)) throw new SecurityException("UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA");
        return "{\\"ok\\":true}";
    }
    static D2Installation d2DiscoverInstallation(String pkg) {
        discoverCalls++;
        return discovered.get(pkg);
    }
}
""",
}

DRIVER = """package adapter.packagemanager;
import adapter.core.GmsM403Runtime;
import android.app.ActivityThread;
import android.os.Process;
import com.android.server.pm.pkg.AndroidPackage;
import java.lang.reflect.Modifier;
import java.util.List;

public final class M4NoncoreVisibilityDriver {
    static final String YT = "com.google.android.youtube";
    static final String GMS = "com.google.android.gms";
    static final String GSF = "com.google.android.gsf";
    static final String OTHER = "com.example.other";
    static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static final String GSF_PIN = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";

    static int checks;
    static void check(boolean ok, String why) {
        checks++;
        if (!ok) throw new AssertionError("FAIL: " + why);
    }

    static PackageManagerAdapter.D2Installation inst(String pkg, int uid, int user, int token, String pin, long upd) {
        return new PackageManagerAdapter.D2Installation(
                pkg, uid, user, token, "/data/app/" + pkg, pin, 100L, upd, 10L, List.of(pkg));
    }

    public static void main(String[] args) {
        // 0. Structural guard: package-private class and zero fix41 callerRequestsPermission bypass.
        check(!Modifier.isPublic(GmsPackageQueries.class.getModifiers()),
                "GmsPackageQueries remains package-private");
        for (var m : GmsPackageQueries.class.getDeclaredMethods()) {
            check(!"callerRequestsPermission".equals(m.getName()),
                    "fix41 callerRequestsPermission bypass must NOT exist");
        }

        BmsInstallationIdentity ytId = new BmsInstallationIdentity(
                YT, 20010099, 100L, 100L, "/data/app/" + YT, "yt-signer");
        Process.uid = ytId.uid;
        ActivityThread.pkg = YT;
        GmsM403Runtime.self = ytId;
        PackageManagerAdapter.selfIdentities.put(YT, ytId);

        AndroidPackage ytApk = new AndroidPackage();
        AndroidPackage gmsApk = new AndroidPackage();
        AndroidPackage gsfApk = new AndroidPackage();
        AndroidPackage otherApk = new AndroidPackage();
        GmsModernMetadata.apks.put(YT, ytApk);
        GmsModernMetadata.apks.put(GMS, gmsApk);
        GmsModernMetadata.apks.put(GSF, gsfApk);
        GmsModernMetadata.apks.put(OTHER, otherApk);

        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, 7, GMS_PIN, 200L));
        PackageManagerAdapter.discovered.put(GSF, inst(GSF, 20010053, 100, 8, GSF_PIN, 200L));
        PackageManagerAdapter.discovered.put(OTHER, inst(OTHER, 20010088, 100, 9, "other-signer", 200L));

        var d2On = new PackageManagerAdapter.PackageReadRoute(false, true, true, true, true);
        var d2Off = new PackageManagerAdapter.PackageReadRoute(false, true, true, true, false);

        // 1. Undeclared non-core caller cannot see GMS by name alone.
        check(!GmsPackageQueries.visible(GMS, d2On), "undeclared non-core cannot see GMS");
        check(!GmsPackageQueries.visible(GSF, d2On), "undeclared non-core cannot see GSF");

        // 2. Explicit <queries><package name="com.google.android.gms"/> grants visibility under D2 ON.
        ytApk.queries.add(GMS);
        check(GmsPackageQueries.visible(GMS, d2On), "declared <queries><package> sees GMS under D2 ON");

        // 3. D2 OFF and M403 OFF keep exact main behavior (not visible, zero d2DiscoverInstallation calls).
        int callsBeforeOff = PackageManagerAdapter.discoverCalls;
        gmsApk.forceQueryable = true;
        check(!GmsPackageQueries.visible(GMS, d2Off), "D2 OFF preserves main non-core invisibility");
        var m403Off = new PackageManagerAdapter.PackageReadRoute(false, true, true, false, true);
        check(!GmsPackageQueries.visible(GMS, m403Off), "M403 OFF with D2 ON still returns false");
        check(PackageManagerAdapter.discoverCalls == callsBeforeOff,
                "D2 OFF and M403 OFF make zero d2DiscoverInstallation calls");
        ytApk.queries.remove(GMS);

        // 4. Pinned-signer forceQueryable=true grants visibility under D2 ON.
        check(GmsPackageQueries.visible(GMS, d2On), "pinned-signer forceQueryable GMS is visible");

        // 5. Spoofed signer is REJECTED across ALL 3 paths (forceQueryable, <queries>, componentsMatch).
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, 7, "spoofed-signer", 200L));
        check(!GmsPackageQueries.visible(GMS, d2On), "spoofed-signer forceQueryable GMS is denied");
        gmsApk.forceQueryable = false;
        ytApk.queries.add(GMS);
        check(!GmsPackageQueries.visible(GMS, d2On), "spoofed-signer <queries> GMS is denied");
        ytApk.queries.remove(GMS);
        GmsModernMetadata.matchComponents = true;
        check(!GmsPackageQueries.visible(GMS, d2On), "spoofed-signer componentsMatch GMS is denied");
        GmsModernMetadata.matchComponents = false;
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, 7, GMS_PIN, 200L));

        // 5b. Vending (com.android.vending) pinned signer works with <queries> and forceQueryable.
        AndroidPackage vendingApk = new AndroidPackage();
        vendingApk.forceQueryable = true;
        GmsModernMetadata.apks.put("com.android.vending", vendingApk);
        PackageManagerAdapter.discovered.put("com.android.vending",
                inst("com.android.vending", 20010054, 100, 11, GSF_PIN, 200L));
        check(GmsPackageQueries.visible("com.android.vending", d2On), "pinned-signer vending is visible");

        // 6. A component match does NOT grant visibility on the non-core path (no platform protected-broadcast set).
        GmsModernMetadata.matchComponents = true;
        check(!GmsPackageQueries.visible(GMS, d2On), "componentsMatch alone does not grant GMS visibility");
        GmsModernMetadata.matchComponents = false;
        check(!GmsPackageQueries.visible(GMS, d2On), "without componentsMatch/forceQueryable/queries returns false");

        // 7. Non-core querying another non-core package stays DENIED even with <queries> + QUERY_ALL.
        ytApk.queries.add(OTHER);
        ytApk.permissions.add(GmsPackageVisibility.QUERY_ALL);
        int callsBeforeOther = PackageManagerAdapter.discoverCalls;
        check(!GmsPackageQueries.visible(OTHER, d2On), "non-core querying non-core OTHER stays denied");
        check(PackageManagerAdapter.discoverCalls == callsBeforeOther,
                "non-core querying OTHER makes zero d2DiscoverInstallation calls");
        ytApk.queries.remove(OTHER);
        ytApk.permissions.clear();

        // 7b. Real OH UIDs: the caller 20010099 is AOSP user 200 but OH user 100, as BMS reports it; GMS
        //     discovered for OH user 100 is admitted, and the AOSP scale is not used against BMS.
        ytApk.queries.add(GMS);
        check(android.os.UserHandle.getUserId(ytId.uid) == 200, "fixture uses AOSP UserHandle (user 200)");
        check(GmsPackageQueries.visible(GMS, d2On), "OH user 100 GMS visible to OH user 100 caller (AOSP user 200)");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 200, 7, GMS_PIN, 200L));
        check(!GmsPackageQueries.visible(GMS, d2On), "BMS user 200 (the AOSP number) is another OH user");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 40010053, 100, 7, GMS_PIN, 200L));
        check(!GmsPackageQueries.visible(GMS, d2On), "GMS uid of another OH user is denied");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, 7, GMS_PIN, 200L));

        // 7c. Disabled after admission (BMS discovery returns nothing for it): the next query is denied at once.
        check(GmsPackageQueries.visible(GMS, d2On), "admitted GMS visible before it is disabled");
        PackageManagerAdapter.discovered.remove(GMS);
        check(!GmsPackageQueries.visible(GMS, d2On), "disabled GMS invisible on the next query");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, 7, GMS_PIN, 200L));
        ytApk.queries.remove(GMS);

        // 8. Absent / unverified / wrong-user / zero-token GMS fails closed to false.
        ytApk.queries.add(GMS);
        PackageManagerAdapter.discovered.remove(GMS);
        check(!GmsPackageQueries.visible(GMS, d2On), "absent GMS returns false");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 101, 7, GMS_PIN, 200L));
        check(!GmsPackageQueries.visible(GMS, d2On), "cross-user GMS returns false");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, 0, GMS_PIN, 200L));
        check(!GmsPackageQueries.visible(GMS, d2On), "zero-token GMS returns false");

        // 9. Mid-call GMS generation drift fails closed with SecurityException.
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, 7, GMS_PIN, 200L));
        ytApk.queries.remove(GMS);
        gmsApk.forceQueryable = true;
        GmsModernMetadata.onRead = pkg -> {
            if (GMS.equals(pkg)) {
                PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, 7, GMS_PIN, 999L));
            }
        };
        // PR-M4b: drift during the admission check answers "not visible" instead of throwing at the caller.
        boolean driftVisible;
        try {
            driftVisible = GmsPackageQueries.visible(GMS, d2On);
        } finally {
            GmsModernMetadata.onRead = null;
        }
        check(!driftVisible, "mid-call GMS generation drift is rejected (not visible, no exception)");

        // 10. Null / empty / self boundaries.
        check(!GmsPackageQueries.visible(null, d2On), "null package returns false");
        check(!GmsPackageQueries.visible("", d2On), "empty package returns false");
        check(GmsPackageQueries.visible(YT, d2On), "self remains visible");

        System.out.println("M4_NONCORE_VISIBILITY_PASS checks=" + checks);
    }
}
"""


def run_case(jdk, originals, mutation=None):
    texts = dict(originals)
    if mutation is not None:
        name, rel, old, new = mutation
        if texts[rel].count(old) != 1:
            return False, f"BADPAT {name} count={texts[rel].count(old)}"
        texts[rel] = texts[rel].replace(old, new, 1)

    with tempfile.TemporaryDirectory(prefix="m4-noncore-vis-") as td:
        td = Path(td)
        src = td / "src"
        cls = td / "cls"
        cls.mkdir()
        for rel, body in STUBS.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        pkg_map = {
            QUERIES: "adapter/packagemanager/GmsPackageQueries.java",
            TRUST: "adapter/packagemanager/GmsPackageTrust.java",
            IDENTITY: "adapter/packagemanager/BmsInstallationIdentity.java",
            VISIBILITY: "adapter/packagemanager/GmsPackageVisibility.java",
        }
        for orig, dst in pkg_map.items():
            p = src / dst
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(texts[orig])
        drv = src / "adapter/packagemanager/M4NoncoreVisibilityDriver.java"
        drv.write_text(DRIVER)

        java_files = [str(p) for p in sorted(src.rglob("*.java"))]
        comp = subprocess.run([str(jdk / "javac"), "-d", str(cls)] + java_files, capture_output=True, text=True)
        if comp.returncode != 0:
            return False, f"COMPILE_FAIL: {comp.stderr[-1200:]}"
        proc = subprocess.run(
            [str(jdk / "java"), "-cp", str(cls), "adapter.packagemanager.M4NoncoreVisibilityDriver"],
            capture_output=True, text=True, timeout=60,
        )
        out = (proc.stdout + proc.stderr).strip()
        if proc.returncode != 0 or "M4_NONCORE_VISIBILITY_PASS " not in out:
            return False, out
        return True, out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()

    originals = {rel: (args.source_root / rel).read_text() for rel in REAL_FILES}
    pma_src = (args.source_root / PMA).read_text()
    for needle in (
        "public record D2Installation(String bundle, int uid, int user, int token, String codePath,",
        "static D2Installation d2DiscoverInstallation(String packageName)",
    ):
        if needle not in pma_src:
            print(f"PRODUCTION_CONTRACT_MISMATCH missing: {needle}")
            return 1
    # The native BMS contract this Java relies on: getD2Installation reports OH users on the 200000 scale and
    # returns nothing for a disabled bundle (so a disabled core package is never discovered).
    native = (args.source_root / "src/framework/app-bridge/package-manager/jni/oh_bundle_mgr_client.cpp").read_text()
    body = native[native.index("std::string OHBundleMgrClient::getD2Installation("):]
    body = body[:body.index("\n}\n")]
    for needle in ("constexpr int32_t userRange = 200000;", "const int32_t user = static_cast<int32_t>(getuid()) / userRange;",
                   "|| !info.applicationInfo.enabled ||", '{"user", user}'):
        if needle not in body:
            print(f"NATIVE_CONTRACT_MISMATCH getD2Installation missing: {needle}")
            return 1
    if "persist." in originals[QUERIES] or "persist." in originals[TRUST]:
        print("FLAG_POLICY_VIOLATION persist.* found in GmsPackageQueries/GmsPackageTrust")
        return 1
    if mutanchors is not None and mutanchors.only():
        for name, rel, old, _new in MUTANTS:
            mutanchors.check(name, originals[rel], old)
        mutanchors.done(len(MUTANTS))
        return 0

    jdk = hostreq.jdk_bin("host_p27_m4_noncore_gms_visibility_test.py")
    ok, msg = run_case(jdk, originals)
    print(msg)
    if not ok:
        return 1
    if args.selftest_mutations:
        survived = 0
        for mut in MUTANTS:
            m_ok, m_msg = run_case(jdk, originals, mut)
            if m_msg.startswith("BADPAT") or m_msg.startswith("COMPILE_FAIL"):
                print(f"MUTATION ERROR {mut[0]}: {m_msg}")
                survived += 1
            elif m_ok:
                print(f"MUTATION SURVIVED {mut[0]}")
                survived += 1
            else:
                first = m_msg.splitlines()[0] if m_msg else ""
                print(f"MUTATION KILLED {mut[0]} <- {first}")
        print(f"M4_NONCORE_VISIBILITY_MUTANTS killed={len(MUTANTS) - survived}/{len(MUTANTS)}")
        if survived:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
