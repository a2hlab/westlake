#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host + mutation tests for r4w: O(1)-IPC atomic batch visibility for local core callers
(GmsPackageQueries.batchVisibleLocalCore & visibleCoreCatalogueForUser) eliminating the
O(N^2) GetBundleInfosV9 IPC storm during Play Store / GMS startup while preserving every
P27 fail-closed, cross-user, non-core, remote-UID, and snapshot-drift invariant.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if "--source-root" in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index("--source-root") + 1]).resolve()

QUERIES_REL = "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java"
TRUST_REL = "src/framework/app-bridge/package-manager/java/GmsPackageTrust.java"
ID_REL = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
VIS_REL = "src/framework/app-bridge/package-manager/java/GmsPackageVisibility.java"

STUBS = {
    "android/os/Process.java": "package android.os; public class Process { public static final int INVALID_UID = -1; public static int myUid() { return 20010054; } public static int myPid() { return 100; } }",
    "android/os/Binder.java": "package android.os; public class Binder { public static int uid = 20010054; public static int pid = 100; public static int getCallingUid() { return uid; } public static int getCallingPid() { return pid; } }",
    "android/os/UserHandle.java": "package android.os; public class UserHandle { public static int getUserId(int u) { return u / 100000; } }",
    "android/content/pm/PackageManager.java": "package android.content.pm; public class PackageManager { public static final int MATCH_SYSTEM_ONLY = 0x100000; }",
    "android/app/ActivityThread.java": "package android.app; public class ActivityThread { public static String pkg = \"com.android.vending\"; public static String currentPackageName() { return pkg; } }",
    "org/json/JSONException.java": "package org.json; public class JSONException extends Exception {}",
    "org/json/JSONObject.java": "package org.json; public class JSONObject { public JSONObject(String s) throws JSONException {} public JSONObject getJSONObject(String k) throws JSONException { return this; } public Object get(String k) throws JSONException { return true; } public long getLong(String k) throws JSONException { return 1L; } }",
    "adapter/webview/PreinstalledApkInfoBuilder.java": "package adapter.webview; public class PreinstalledApkInfoBuilder { public static String apkPathFor(String n) { return null; } }",
    "adapter/activity/D2OperationPermission.java": "package adapter.activity; public class D2OperationPermission { public static String authenticatedPackage() { return null; } public static boolean hasOperationScope() { return false; } }",
    "adapter/core/GmsM403Flags.java": "package adapter.core; public class GmsM403Flags { public static boolean anyEnabled() { return true; } public static boolean visibility() { return true; } }",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.packagemanager.BmsInstallationIdentity;
public class GmsM403Runtime {
    public static BmsInstallationIdentity own;
    public static String preparedPackageName() { return own.packageName; }
    public static BmsInstallationIdentity principal() { return own; }
    public static BmsInstallationIdentity principal(boolean m403) { return own; }
}
""",
    "com/android/server/pm/pkg/AndroidPackage.java": """package com.android.server.pm.pkg;
import java.util.*;
public class AndroidPackage {
    public final Set<String> queries = new HashSet<>();
    public final List<String> reqPerms = new ArrayList<>();
    public Set<String> getProtectedBroadcasts() { return Set.of(); }
    public List<Object> getQueriesIntents() { return List.of(); }
    public Set<String> getQueriesPackages() { return queries; }
    public List<String> getRequestedPermissions() { return reqPerms; }
    public Set<String> getUsesLibraries() { return Set.of(); }
    public Set<String> getUsesOptionalLibraries() { return Set.of(); }
    public Set<String> getLibraryNames() { return Set.of(); }
    public int getTargetSdkVersion() { return 35; }
    public boolean isForceQueryable() { return false; }
}
""",
    "adapter/packagemanager/BmsMinimalPackageRecord.java": """package adapter.packagemanager;
public record BmsMinimalPackageRecord(Status status, BmsInstallationIdentity identity, boolean enabled, long versionCode) {
    public enum Status { PRESENT, ABSENT, DENIED, READ_FAILED, DISABLED }
    static BmsMinimalPackageRecord failed(Status s) { return new BmsMinimalPackageRecord(s, null, false, 0); }
}
""",
    "adapter/packagemanager/GmsBmsCatalogue.java": """package adapter.packagemanager;
import java.util.*;
class GmsBmsCatalogue {
    static class Entry {
        final BmsInstallationIdentity identity;
        boolean enabled = true;
        long versionCode = 1;
        String fingerprint;
        Entry(BmsInstallationIdentity i, boolean e, long v, String f) { identity = i; enabled = e; versionCode = v; fingerprint = f; }
    }
    static final Map<String, Entry> rows = new LinkedHashMap<>();
    static Runnable onCurrent;
    static int reads;
    private final Map<String, Entry> snap;
    GmsBmsCatalogue(Map<String, Entry> snap) { this.snap = snap; }
    static GmsBmsCatalogue current() { return current(true); }
    static GmsBmsCatalogue current(boolean m403) {
        reads++;
        if (onCurrent != null) onCurrent.run();
        return new GmsBmsCatalogue(new LinkedHashMap<>(rows));
    }
    Entry get(String n) { return snap.get(n); }
    List<Entry> all() { return new ArrayList<>(snap.values()); }
}
""",
    "adapter/packagemanager/GmsModernMetadata.java": """package adapter.packagemanager;
import com.android.server.pm.pkg.AndroidPackage;
import java.io.File;
import java.util.*;
class GmsModernMetadata {
    static final Map<String, AndroidPackage> apks = new HashMap<>();
    static File committedBase(BmsInstallationIdentity i) { return new File(i.codePath); }
    static AndroidPackage read(BmsInstallationIdentity i, Runnable r) { r.run(); return apks.get(i.packageName); }
    static AndroidPackage readPinnedForeign(BmsInstallationIdentity i, long v, Runnable r) { return read(i, r); }
    static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity i, long v) { return null; }
    static boolean componentsMatch(AndroidPackage a, AndroidPackage b, Set<String> p) { return false; }
}
""",
    "adapter/packagemanager/AndroidPackageResolver.java": """package adapter.packagemanager;
public class AndroidPackageResolver {
    static final String PLATFORM_PACKAGE = "android";
    static boolean canResolve(String s, PackageManagerAdapter.PackageReadRoute r) { return PLATFORM_PACKAGE.equals(s); }
    static boolean verifiedPreinstalledApk(String p) { return false; }
    static boolean isSystemPartition(String p) { return p.startsWith("/system/"); }
}
""",
    "adapter/packagemanager/PackageManagerAdapter.java": """package adapter.packagemanager;
public class PackageManagerAdapter {
    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2, int targetUser) {
        static final int CALLER_USER = -10000;
        PackageReadRoute(boolean a, boolean v, boolean c, boolean m, boolean d) { this(a, v, c, m, d, CALLER_USER); }
        PackageReadRoute forUser(int u) { return new PackageReadRoute(admitted, visibility, content, m403, d2, u); }
        boolean hasTargetUser() { return targetUser != CALLER_USER; }
    }
    record D2Installation(String bundle, int uid, int user, int token, String codePath, String fingerprint, long installTime, long updateTime, long version) {}
    static int singleRecordReads;
    static Runnable onSingleRecord;
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n, PackageReadRoute r) {
        if (!r.admitted()) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DISABLED);
        singleRecordReads++;
        if (onSingleRecord != null) onSingleRecord.run();
        GmsBmsCatalogue.Entry e = GmsBmsCatalogue.rows.get(n);
        if (e == null) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.ABSENT);
        return new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, e.identity, e.enabled, e.versionCode);
    }
    static D2Installation d2DiscoverInstallation(String n) { return null; }
    static BmsInstallationIdentity d2InstalledIdentity(String n) { return GmsBmsCatalogue.rows.get(n).identity; }
    static String gmsCommittedBundleInfo(String n) { return "{}"; }
}
""",
    "adapter/packagemanager/BatchVisProbe.java": """package adapter.packagemanager;
import adapter.core.GmsM403Runtime;
import android.os.Binder;
import com.android.server.pm.pkg.AndroidPackage;
import java.util.*;

public class BatchVisProbe {
    static final String VENDING = "com.android.vending";
    static final String VENDING_PIN = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    static final String THIRD = "com.thirdparty.app";
    static int checks;

    static void check(boolean cond, String msg) {
        checks++;
        if (!cond) throw new AssertionError("FAIL: " + msg);
    }

    static BmsInstallationIdentity addPkg(String name, int uid, String pin) {
        BmsInstallationIdentity id = new BmsInstallationIdentity(name, uid, 100L, 100L, "/data/" + name, pin);
        GmsBmsCatalogue.rows.put(name, new GmsBmsCatalogue.Entry(id, true, 1L, pin));
        GmsModernMetadata.apks.put(name, new AndroidPackage());
        return id;
    }

    public static void main(String[] args) {
        BmsInstallationIdentity vending = addPkg(VENDING, 20010054, VENDING_PIN);
        List<String> candidates = new ArrayList<>();
        candidates.add("android");
        candidates.add(VENDING);
        for (int i = 0; i < 40; i++) {
            String p = "com.vis.pkg" + i;
            addPkg(p, 20010100 + i, "sig" + i);
            GmsModernMetadata.apks.get(VENDING).queries.add(p);
            candidates.add(p);
        }
        for (int i = 0; i < 10; i++) {
            String p = "com.hidden.pkg" + i;
            addPkg(p, 20010200 + i, "hsig" + i);
            candidates.add(p);
        }
        GmsM403Runtime.own = vending;
        android.app.ActivityThread.pkg = VENDING;
        Binder.uid = 20010054;
        var route = new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true, 200);

        // 1. Batch check on 52 candidates does ONLY 2 catalogue reads (O(1), NOT O(N) = 104)!
        GmsBmsCatalogue.reads = 0;
        Set<String> vis = GmsPackageQueries.batchVisibleLocalCore(candidates, route, false);
        check(vis != null, "local core batch returns non-null set");
        check(GmsBmsCatalogue.reads == 2, "O(1) catalogue reads expected 2, got " + GmsBmsCatalogue.reads);
        check(vis.contains("android"), "platform android visible");
        check(vis.contains(VENDING), "self visible");
        check(vis.size() == 42, "exact visible count 42 (android + self + 40 queried), got " + vis.size());
        for (int i = 0; i < 10; i++) {
            check(!vis.contains("com.hidden.pkg" + i), "hidden package excluded: " + i);
        }

        // 2. visibleCoreCatalogueForUser returns exact 41 catalogue packages in 2 reads!
        GmsBmsCatalogue.reads = 0;
        List<String> catVis = GmsPackageQueries.visibleCoreCatalogueForUser(route, 200, false);
        check(GmsBmsCatalogue.reads == 2, "visibleCoreCatalogueForUser reads == 2, got " + GmsBmsCatalogue.reads);
        check(catVis.size() == 41, "catalogue visible count 41 (self + 40 queried), got " + catVis.size());
        check(!catVis.contains("com.hidden.pkg0"), "catalogue hides unqueried package");

        // 3. Mid-scan catalogue drift MUST fail closed (empty set & empty list)!
        var origVis0 = GmsBmsCatalogue.rows.get("com.vis.pkg0");
        GmsBmsCatalogue.reads = 0;
        GmsBmsCatalogue.onCurrent = () -> {
            if (GmsBmsCatalogue.reads == 2) {
                GmsBmsCatalogue.rows.put("com.vis.pkg0",
                        new GmsBmsCatalogue.Entry(origVis0.identity, false, origVis0.versionCode, origVis0.fingerprint));
            }
        };
        Set<String> drifted = GmsPackageQueries.batchVisibleLocalCore(candidates, route, false);
        check(drifted != null && drifted.isEmpty(), "mid-scan drift fails closed to empty set");
        GmsBmsCatalogue.rows.put("com.vis.pkg0", origVis0);
        GmsBmsCatalogue.reads = 0;
        List<String> driftedCat = GmsPackageQueries.visibleCoreCatalogueForUser(route, 200, false);
        check(driftedCat.isEmpty(), "visibleCoreCatalogueForUser fails closed on mid-scan drift");
        GmsBmsCatalogue.onCurrent = null;
        GmsBmsCatalogue.rows.put("com.vis.pkg0", origVis0);

        // 4. Cross-user targetUser != callerUser MUST fail closed!
        var crossUserRoute = new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true, 201);
        Set<String> cross = GmsPackageQueries.batchVisibleLocalCore(candidates, crossUserRoute, false);
        check(cross != null && cross.isEmpty(), "cross-user batch fails closed");
        check(GmsPackageQueries.visibleCoreCatalogueForUser(crossUserRoute, 201, false).isEmpty(), "cross-user catalogue fails closed");

        // 5. Remote UID or active remote scope MUST NOT borrow local core batch!
        Binder.uid = 20010999;
        check(GmsPackageQueries.batchVisibleLocalCore(candidates, route, false) == null, "remote UID rejected");
        check(GmsPackageQueries.visibleCoreCatalogueForUser(route, 200, false).isEmpty(), "remote UID catalogue rejected");
        Binder.uid = 20010054;
        check(GmsPackageQueries.batchVisibleLocalCore(candidates, route, true) == null, "remote PM scope rejected");
        check(GmsPackageQueries.visibleCoreCatalogueForUser(route, 200, true).isEmpty(), "remote PM scope catalogue rejected");

        // 6. Non-core caller MUST NOT enter core batch path!
        BmsInstallationIdentity third = addPkg(THIRD, 20010054, "thirdsig");
        GmsM403Runtime.own = third;
        android.app.ActivityThread.pkg = THIRD;
        check(GmsPackageQueries.batchVisibleLocalCore(candidates, route, false) == null, "non-core caller rejected");
        check(GmsPackageQueries.visibleCoreCatalogueForUser(route, 200, false).isEmpty(), "non-core catalogue rejected");

        // 7. GmsPackageTrust.provider() atomic 2-snapshot bracket (2 reads instead of 10)!
        String GMS = "com.google.android.gms";
        String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
        BmsInstallationIdentity gms = addPkg(GMS, 20010055, GMS_PIN);
        GmsBmsCatalogue.reads = 0;
        check(GmsPackageTrust.provider(vending, gms, true), "exported signed Triad permitted");
        check(GmsBmsCatalogue.reads == 2, "provider() takes exactly 2 catalogue reads, got " + GmsBmsCatalogue.reads);
        check(!GmsPackageTrust.provider(vending, gms, false), "unexported Triad denied");
        check(!GmsPackageTrust.provider(third, gms, true), "non-core caller denied by provider()");

        // 8. GmsPackageTrust.provider() detects mid-call signer/enabled drift between before and after!
        var origGms = GmsBmsCatalogue.rows.get(GMS);
        GmsBmsCatalogue.reads = 0;
        GmsBmsCatalogue.onCurrent = () -> {
            if (GmsBmsCatalogue.reads == 2) {
                GmsBmsCatalogue.rows.put(GMS, new GmsBmsCatalogue.Entry(gms, true, 1L, "spoof-pin"));
            }
        };
        check(!GmsPackageTrust.provider(vending, gms, true), "mid-call signer drift between before/after denied");
        GmsBmsCatalogue.onCurrent = null;
        GmsBmsCatalogue.rows.put(GMS, origGms);

        // 9. GmsPackageTrust.provider() detects identity drift on after snapshot (throws SecurityException)!
        BmsInstallationIdentity driftedGms = new BmsInstallationIdentity(GMS, 20010055, 999L, 999L, "/data/gms2", GMS_PIN);
        GmsBmsCatalogue.reads = 0;
        GmsBmsCatalogue.onCurrent = () -> {
            if (GmsBmsCatalogue.reads == 2) {
                GmsBmsCatalogue.rows.put(GMS, new GmsBmsCatalogue.Entry(driftedGms, true, 2L, GMS_PIN));
            }
        };
        boolean threwDrift = false;
        try {
            GmsPackageTrust.provider(vending, gms, true);
        } catch (SecurityException expected) {
            threwDrift = true;
        }
        check(threwDrift, "mid-call identity drift throws SecurityException");
        GmsBmsCatalogue.onCurrent = null;
        GmsBmsCatalogue.rows.put(GMS, origGms);

        // 10. Direct signedCore() retains 3-read bracket when PROVIDER_BRACKET is cleared (even after exception)!
        GmsBmsCatalogue.reads = 0;
        check(GmsPackageTrust.signedCore(VENDING, vending.uid), "signedCore works after exception");
        check(GmsBmsCatalogue.reads == 3, "direct signedCore still performs 3 reads, got " + GmsBmsCatalogue.reads);

        // 11. publicGmsChimeraProvider completeCatalogue takes exactly 2 reads & catches drift!
        BmsInstallationIdentity yt = addPkg("com.google.android.youtube", 20010088, "ytsig");
        GmsBmsCatalogue.reads = 0;
        check(GmsPackageTrust.publicGmsChimeraProvider("com.google.android.gms.chimera", yt, gms, GMS, true, true, true),
                "public Chimera provider permitted");
        check(GmsBmsCatalogue.reads == 2, "publicGmsChimeraProvider completeCatalogue reads == 2, got " + GmsBmsCatalogue.reads);

        // 12. Single-target GmsPackageQueries.visible() fast path for admitted local core caller uses 0 full catalogues!
        GmsM403Runtime.own = vending;
        android.app.ActivityThread.pkg = VENDING;
        Binder.uid = 20010054;
        GmsModernMetadata.apks.get(VENDING).reqPerms.add(GmsPackageVisibility.QUERY_ALL);
        GmsBmsCatalogue.reads = 0;
        PackageManagerAdapter.singleRecordReads = 0;
        check(GmsPackageQueries.visible(GMS, route), "core QUERY_ALL fast path sees GMS");
        check(GmsBmsCatalogue.reads == 0, "fast path skips full GetBundleInfosV9 catalogue, got " + GmsBmsCatalogue.reads);
        check(PackageManagerAdapter.singleRecordReads == 2, "fast path performs before+after single-record reads");
        GmsBmsCatalogue.reads = 0;
        PackageManagerAdapter.singleRecordReads = 0;
        check(!GmsPackageQueries.visible("com.no.such.pkg", route), "fast path returns false for absent target");
        check(GmsBmsCatalogue.reads == 0, "absent fast path skips full catalogue");
        // Fast path MUST reject mid-read single-record drift!
        var gmsEntryBefore = GmsBmsCatalogue.rows.get(GMS);
        PackageManagerAdapter.singleRecordReads = 0;
        PackageManagerAdapter.onSingleRecord = () -> {
            if (PackageManagerAdapter.singleRecordReads == 2) {
                GmsBmsCatalogue.rows.put(GMS, new GmsBmsCatalogue.Entry(gms, false, 1L, GMS_PIN));
            }
        };
        boolean fastDriftCaught = false;
        try {
            GmsPackageQueries.visible(GMS, route);
        } catch (SecurityException expected) {
            fastDriftCaught = true;
        }
        check(fastDriftCaught, "fast path throws SecurityException on mid-read enable/identity drift");
        PackageManagerAdapter.onSingleRecord = null;
        GmsBmsCatalogue.rows.put(GMS, gmsEntryBefore);

        System.out.println("R4W_BATCH_VIS_PASS checks=" + checks);
    }
}
""",
}


def run_probe(queries_text: str, trust_text: str | None = None) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "src"
        out = Path(td) / "out"
        out.mkdir()
        for rel, body in STUBS.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        for rel in (TRUST_REL, ID_REL, VIS_REL):
            dest = src / "adapter/packagemanager" / Path(rel).name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if rel == TRUST_REL and trust_text is not None:
                dest.write_text(trust_text)
            else:
                dest.write_text((ROOT / rel).read_text())
        q_dest = src / "adapter/packagemanager/GmsPackageQueries.java"
        q_dest.write_text(queries_text)
        files = sorted(str(p) for p in src.rglob("*.java"))
        c = subprocess.run(["javac", "-d", str(out), *files], capture_output=True, text=True)
        if c.returncode != 0:
            return False, "javac failed: " + c.stderr
        r = subprocess.run(["java", "-cp", str(out), "adapter.packagemanager.BatchVisProbe"],
                           capture_output=True, text=True)
        ok = r.returncode == 0 and "R4W_BATCH_VIS_PASS" in r.stdout
        return ok, (r.stdout + r.stderr).strip()


def main() -> int:
    orig = (ROOT / QUERIES_REL).read_text()
    orig_trust = (ROOT / TRUST_REL).read_text()
    ok, msg = run_probe(orig, orig_trust)
    assert ok, f"Baseline failed: {msg}"
    print(f"[PASS] baseline: {msg}")

    mutants = [
        ("R4W_M1_skip_snapshot_recheck", QUERIES_REL,
         "            view.requireSnapshotCurrent();\n            return visible;",
         "            return visible;"),
        ("R4W_M2_allow_noncore_batch", QUERIES_REL,
         "        if (caller == null || !core(caller)) return null;\n        int callerUser = UserHandle.getUserId(Process.myUid());\n        if (route.hasTargetUser() && route.targetUser() != callerUser) return Collections.emptySet();\n        try {\n            BmsInstallationIdentity self = GmsM403Runtime.principal(route.m403());\n            if (route.hasTargetUser() && route.targetUser() != UserHandle.getUserId(self.uid)) {\n                return Collections.emptySet();\n            }\n            if (!core(self.packageName)) return null;",
         "        if (caller == null) return null;\n        int callerUser = UserHandle.getUserId(Process.myUid());\n        if (route.hasTargetUser() && route.targetUser() != callerUser) return Collections.emptySet();\n        try {\n            BmsInstallationIdentity self = GmsM403Runtime.principal(route.m403());\n            if (route.hasTargetUser() && route.targetUser() != UserHandle.getUserId(self.uid)) {\n                return Collections.emptySet();\n            }"),
        ("R4W_M3_allow_remote_uid_batch", QUERIES_REL,
         "                || android.os.Binder.getCallingUid() != Process.myUid()) {\n            return null;\n        }",
         "                || false) {\n            return null;\n        }"),
        ("R4W_M4_allow_cross_user_batch", QUERIES_REL,
         "        if (route.hasTargetUser() && route.targetUser() != callerUser) return Collections.emptySet();\n        try {\n            BmsInstallationIdentity self = GmsM403Runtime.principal(route.m403());\n            if (route.hasTargetUser() && route.targetUser() != UserHandle.getUserId(self.uid)) {\n                return Collections.emptySet();\n            }",
         "        try {\n            BmsInstallationIdentity self = GmsM403Runtime.principal(route.m403());"),
        ("R4W_M5_fail_open_on_exception", QUERIES_REL,
         "            view.requireSnapshotCurrent();\n            return visible;\n        } catch (IllegalStateException | SecurityException unverified) {\n            return Collections.emptySet();",
         "            try { view.requireSnapshotCurrent(); } catch (SecurityException ignored) {}\n            return visible;\n        } catch (IllegalStateException | SecurityException unverified) {\n            return Collections.emptySet();"),
        ("R4W_M6_bypass_view_visible", QUERIES_REL,
         "                } else if (self.packageName.equals(pkg) || view.visible(pkg)) {\n                    visible.add(pkg);",
         "                } else if (true) {\n                    visible.add(pkg);"),
        ("R4W_M7_provider_skip_after_snapshot", TRUST_REL,
         "        GmsBmsCatalogue after=GmsBmsCatalogue.current(m403);",
         "        GmsBmsCatalogue after=before;"),
        ("R4W_M8_provider_ignore_exported", TRUST_REL,
         "boolean allowed=exported&&",
         "boolean allowed=true&&"),
        ("R4W_M9_provider_allow_noncore", TRUST_REL,
         "&&signedCore(caller.packageName,caller.uid,m403)&&signedCore(owner.packageName,owner.uid,m403);",
         "&&true;"),
        ("R4W_M10_visible_fastpath_skip_recheck", QUERIES_REL,
         "                        BmsMinimalPackageRecord after = PackageManagerAdapter.readAdmittedPackageMinimalRecord(name, route);\n                        if (after.status() != BmsMinimalPackageRecord.Status.PRESENT\n                                || after.enabled() != before.enabled()) {\n                            throw new SecurityException(\"Target package installation/enable changed\");\n                        }\n                        before.identity().requireSame(after.identity());",
         "                        // mutant: skip post-read single-record verification"),
    ]
    for name, target_rel, before, after in mutants:
        if target_rel == QUERIES_REL:
            assert before in orig, f"Anchor missing for {name}"
            m_ok, _ = run_probe(orig.replace(before, after, 1), orig_trust)
        else:
            assert before in orig_trust, f"Anchor missing for {name}"
            m_ok, _ = run_probe(orig, orig_trust.replace(before, after, 1))
        assert not m_ok, f"Mutant {name} SURVIVED!"
        print(f"[KILLED] {name}")

    print("R4W_HOST_TEST_PASS mutants_killed=10/10")
    return 0


if __name__ == "__main__":
    sys.exit(main())
