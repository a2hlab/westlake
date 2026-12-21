#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers tool/tests/host_p27_m4b_fetch_route_test.py tool/tests/host_p27_m4_noncore_gms_visibility_test.py
# host-suite: covers src/framework/app-bridge/package-manager/java/GmsPackageQueries.java
# host-suite: covers src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java
# host-suite: covers src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java
"""PR-M4b: a core package PR-M4 admits to a local non-core caller is readable ("visible means fetchable").

Design: such a package is read on the existing admitted, identity-bound route (AndroidPackageResolver's
getAdmittedPackageInfo / getAdmittedComponent: fresh parse bound to the identity by APK stamps and signer, uid and
device paths from the identity, data directories redacted), with PackageManagerAdapter.readAdmittedPackageMinimalRecord
answering from PR-M4's verified discovery (GmsPackageQueries.admittedForeignRecord) instead of the core-only native read.

Compiled from production: GmsPackageQueries (whole, with PR-M4's View), BmsInstallationIdentity, GmsPackageTrust,
GmsPackageVisibility, AndroidPackageResolver.locateApk(name, route) and PackageManagerAdapter's
readAdmittedPackageMinimalRecord(name, route), cut by signature. The getter wiring is pinned by source text: each
affected entry point routes an admitted foreign core package to the admitted route through foreignCoreRead. The
admitted route itself is exercised by the existing admitted-read harnesses. Stubs come from the PR-M4 host test.
"""

import argparse
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

ROOT = TESTS.parents[1]
_spec = importlib.util.spec_from_file_location("m4_host", TESTS / "host_p27_m4_noncore_gms_visibility_test.py")
M4 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M4)

PM = "src/framework/app-bridge/package-manager/java/"
QUERIES = PM + "GmsPackageQueries.java"
ADAPTER = PM + "PackageManagerAdapter.java"
RESOLVER = PM + "AndroidPackageResolver.java"
REAL = [QUERIES, M4.TRUST, M4.IDENTITY, M4.VISIBILITY, ADAPTER, RESOLVER]

MUTANTS = [
    ("M4B_candidate_needs_d2", QUERIES, "|| !route.m403() || !route.d2() || !route.visibility() || !core(name)",
     "|| !route.m403() || !route.visibility() || !core(name)"),
    ("M4B_candidate_needs_visibility", QUERIES, "|| !route.m403() || !route.d2() || !route.visibility() || !core(name)",
     "|| !route.m403() || !route.d2() || !core(name)"),
    ("M4B_placeholder_missing", ADAPTER,
     "                && GmsPackageQueries.foreignCoreCandidate(view.packageName, route)) {",
     "                && false) {"),
    ("M4B_placeholder_unadmitted", ADAPTER,
     "            if (admitted.status() == BmsMinimalPackageRecord.Status.PRESENT && admitted.identity().uid == view.uid) {",
     "            if (admitted.status() != null) {"),
    ("M4B_placeholder_other_uid", ADAPTER,
     "            if (admitted.status() == BmsMinimalPackageRecord.Status.PRESENT && admitted.identity().uid == view.uid) {",
     "            if (admitted.status() == BmsMinimalPackageRecord.Status.PRESENT) {"),
    ("M4B_candidate_core_caller", QUERIES, "return caller != null && !core(caller) && !caller.equals(name);",
     "return caller != null && !caller.equals(name);"),
    ("M4B_candidate_remote_caller", QUERIES,
     "                || android.os.Binder.getCallingUid() != android.os.Process.myUid()) {\n            return false;",
     ") {\n            return false;"),
    ("M4B_record_throws", QUERIES,
     "        } catch (IllegalStateException | SecurityException unverified) {\n            return absent;\n        }",
     "        } finally {\n        }"),
    ("M4B_record_unverified_present", QUERIES, "            if (!view.visible(name)) return absent;\n", ""),
    ("M4B_read_exception_escapes", QUERIES,
     "            return read.get();\n        } catch (IllegalStateException | SecurityException unverified) {",
     "            return read.get();\n        } catch (UnsupportedOperationException unverified) {"),
    ("M4B_visible_revoked_throws", QUERIES, "            if (foreignCoreCandidate(name, route)) return false;\n            throw revoked;",
     "            throw revoked;"),
    ("M4B_component_unredacted", RESOLVER,
     "        T[] components = select.apply(PackageManagerAdapter.redactPackageDataDirs(info, route));",
     "        T[] components = select.apply(info);"),
    ("M4B_record_routing_missing", ADAPTER,
     "        if (GmsPackageQueries.foreignCoreCandidate(packageName, route))\n"
     "            return GmsPackageQueries.admittedForeignRecord(packageName, route);\n", ""),
    ("M4B_locate_raw_d2_fallback", RESOLVER,
     "        // PR-M4b: no unverified D2 discovery here.",
     "        if (path == null && route.d2()) {\n"
     "            PackageManagerAdapter.D2Installation installed = PackageManagerAdapter.d2DiscoverInstallation(pkgName);\n"
     "            if (installed != null) path = resolveBaseApkPath(installed.codePath(), pkgName);\n"
     "        }\n"
     "        // PR-M4b: no unverified D2 discovery here."),
]

# Source-text wiring the fixture cannot run (each needs the full adapter and AOSP parser); each must occur once.
WIRING = [
    (ADAPTER, "            return GmsPackageQueries.foreignCoreRead(() -> redactPackageDataDirs(AndroidPackageResolver.getAdmittedPackageInfo(\n"
              "                    packageName, (int) flags, readAdmittedPackageMinimalRecord(packageName, route), route), route), null);"),
    (ADAPTER, "                PackageInfo info = AndroidPackageResolver.getAdmittedPackageInfo(\n"
              "                        packageName, (int) flags, readAdmittedPackageMinimalRecord(packageName, route), route);\n"
              "                return redactApplicationDataDirs(info == null ? null : info.applicationInfo, route);"),
    (ADAPTER, "                    () -> AndroidPackageResolver.getActivityInfo(component, (int) flags, route), null);"),
    (ADAPTER, "                    () -> AndroidPackageResolver.getReceiverInfo(arg0, (int) arg1, route), null);"),
    (ADAPTER, "                    () -> AndroidPackageResolver.getServiceInfo(arg0, (int) arg1, route), null);"),
    (ADAPTER, "                    () -> AndroidPackageResolver.getProviderInfo(arg0, (int) arg1, route), null);"),
    (ADAPTER, "                BmsMinimalPackageRecord foreign = readAdmittedPackageMinimalRecord(packageName, route);\n"
              "                return foreign.status() == BmsMinimalPackageRecord.Status.PRESENT\n"
              "                        ? foreign.identity().uid : android.os.Process.INVALID_UID;"),
    (RESOLVER, "                // PR-M4b: a core package PR-M4 admits to this non-core caller is read on the admitted route.\n"
               "                || GmsPackageQueries.foreignCoreCandidate(packageName, route);"),
]
# Each routed getter must take the foreign branch right after its visibility gate, before any other route.
GATED = [
    "        if (!m403Visible(packageName, route)) return null;\n        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {\n"
    "            // PR-M4b: the admitted, identity-bound route; sharedUserId",
    "        if (!m403Visible(packageName, route)) return null;\n        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {\n"
    "            // PR-M4b: the admitted, identity-bound route.\n",
    "        if (!m403Visible(pkg, route)) return null;\n        if (GmsPackageQueries.foreignCoreCandidate(pkg, route)) {",
]

STUBS = dict(M4.STUBS)
STUBS["org/json/JSONObject.java"] = """package org.json;
public class JSONObject {
    final String raw;
    public JSONObject(String s) throws JSONException {
        if (s == null || s.isEmpty()) throw new JSONException("empty");
        this.raw = s;
    }
    public JSONObject getJSONObject(String k) { return this; }
    public JSONObject optJSONObject(String k) { return this; }
    public String optString(String k, String d) { return raw.startsWith("codePath=") ? raw.substring(9) : d; }
    public Object get(String k) { return Boolean.TRUE; }
    public long getLong(String k) { return 1L; }
}
"""
STUBS["android/content/pm/ApplicationInfo.java"] = """package android.content.pm;
public class ApplicationInfo {
    public String packageName, dataDir, credentialProtectedDataDir, deviceProtectedDataDir;
    public int uid;
    public ApplicationInfo() {}
    public ApplicationInfo(ApplicationInfo o) {
        packageName = o.packageName; uid = o.uid; dataDir = o.dataDir;
        credentialProtectedDataDir = o.credentialProtectedDataDir; deviceProtectedDataDir = o.deviceProtectedDataDir;
    }
}
"""
STUBS["adapter/core/AdapterLog.java"] = """package adapter.core;
public final class AdapterLog { public static void w(String tag, String msg) {} public static void e(String tag, String msg) {} }
"""
# Component getters (glm r1 #2): just enough of android.content.pm to run the real four resolver getters,
# getAdmittedComponent and PackageManagerAdapter.redactPackageDataDirs.
STUBS["android/content/ComponentName.java"] = """package android.content;
public final class ComponentName {
    final String pkg, cls;
    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
}
"""
STUBS["android/content/pm/ComponentInfo.java"] = """package android.content.pm;
public class ComponentInfo {
    public String name, packageName;
    public ApplicationInfo applicationInfo;
    public ComponentInfo() {}
    public ComponentInfo(ComponentInfo o) { name = o.name; packageName = o.packageName; applicationInfo = o.applicationInfo; }
}
"""
for _kind in ("Activity", "Service", "Provider"):
    STUBS["android/content/pm/%sInfo.java" % _kind] = """package android.content.pm;
public class %(k)sInfo extends ComponentInfo {
    public %(k)sInfo() {}
    public %(k)sInfo(%(k)sInfo o) { super(o); }
}
""" % {"k": _kind}
STUBS["android/content/pm/PackageInfo.java"] = """package android.content.pm;
public class PackageInfo {
    public String packageName;
    public ApplicationInfo applicationInfo;
    public ActivityInfo[] activities, receivers;
    public ServiceInfo[] services;
    public ProviderInfo[] providers;
}
"""
STUBS["android/content/pm/PackageManager.java"] = """package android.content.pm;
public class PackageManager {
    public static final int GET_ACTIVITIES = 1, GET_RECEIVERS = 2, GET_SERVICES = 4, GET_PROVIDERS = 8;
    public static final int MATCH_SYSTEM_ONLY = 0x100000;
}
"""
STUBS["android/content/pm/PackageParser.java"] = """package android.content.pm;
import java.util.ArrayList;
public class PackageParser {
    public static class Component { public String className; }
    public static class Activity extends Component {}
    public static class Service extends Component {}
    public static class Provider extends Component {}
    public static class Package {
        public ArrayList<Activity> activities = new ArrayList<>(), receivers = new ArrayList<>();
        public ArrayList<Service> services = new ArrayList<>();
        public ArrayList<Provider> providers = new ArrayList<>();
        public ArrayList<String> splitNames;
    }
    public static ActivityInfo generateActivityInfo(Activity a, int f, Object s, int u) { return null; }
    public static ServiceInfo generateServiceInfo(Service a, int f, Object s, int u) { return null; }
    public static ProviderInfo generateProviderInfo(Provider a, int f, Object s, int u) { return null; }
}
"""
STUBS["android/content/pm/pkg/FrameworkPackageUserState.java"] = """package android.content.pm.pkg;
public interface FrameworkPackageUserState { Object DEFAULT = new Object(); }
"""


def method(source, signature):
    start = source.index(signature)
    depth = 0
    for end in range(source.index("{", start), len(source)):
        depth += {"{": 1, "}": -1}.get(source[end], 0)
        if depth == 0:
            return source[start:end + 1] + "\n"
    raise ValueError("unterminated " + signature)


GETTERS = (
    "    static ActivityInfo getActivityInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {",
    "    static ActivityInfo getReceiverInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {",
    "    static ServiceInfo getServiceInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {",
    "    static ProviderInfo getProviderInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {",
)


def resolver_fixture(source):
    locate = method(source, "    private static String locateApk(String pkgName, PackageManagerAdapter.PackageReadRoute route) {")
    locate += method(source, "    static boolean isSystemPartition(String apk) {")
    # The real four component getters and their admitted route (getAdmittedComponent); getAdmittedPackageInfo
    # stands for the identity-bound parse and returns the driver's package only for a PRESENT record.
    locate += method(source, "    private static boolean admittedComponentRead(String packageName, PackageManagerAdapter.PackageReadRoute route) {")
    locate += method(source, "    private static <T extends android.content.pm.ComponentInfo> T getAdmittedComponent(")
    for signature in GETTERS:
        locate += method(source, signature)
    return """package adapter.packagemanager;
import adapter.core.AdapterLog;
import android.content.ComponentName;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.PackageParser;
import android.content.pm.ProviderInfo;
import android.content.pm.ServiceInfo;
import android.content.pm.pkg.FrameworkPackageUserState;
import java.io.File;
import java.util.concurrent.ConcurrentHashMap;
import org.json.JSONObject;
public final class AndroidPackageResolver {
    public static final String PLATFORM_PACKAGE = "android";
    private static final String TAG = "fixture";
    static final ConcurrentHashMap<String, String> sApkPathByPkg = new ConcurrentHashMap<>();
    private static final Object sParsePublicationLock = new Object();
    private static long sParseEpoch = 0;
    private static final java.util.HashMap<String, Long> sParsePackageEpochs = new java.util.HashMap<>();
    private static int sAdmittedReadsInFlight = 0;
    public static boolean canResolve(String name, PackageManagerAdapter.PackageReadRoute route) { return true; }
    static void syncVisibilityRoute(boolean d2, boolean visibility) {}
    public static boolean verifiedPreinstalledApk(String name) { return false; }
    private static String platformApk() { return null; }
    private static String resolveBaseApkPath(String codePath, String packageName) {
        return codePath == null || codePath.isEmpty() ? null : new File(codePath, "base.apk").getPath();
    }
    static String locate(String name, PackageManagerAdapter.PackageReadRoute route) { return locateApk(name, route); }
    public static java.util.function.Supplier<PackageInfo> admittedPackage;
    public static int parsedReads = 0;
    static PackageInfo getAdmittedPackageInfo(String name, int flags, BmsMinimalPackageRecord record,
            PackageManagerAdapter.PackageReadRoute route) {
        return record.status() == BmsMinimalPackageRecord.Status.PRESENT ? admittedPackage.get() : null;
    }
    private static PackageParser.Package getParsedPackage(String name, PackageManagerAdapter.PackageReadRoute route) {
        parsedReads++;
        return null;
    }
    private static int adjustFlags(int flags) { return flags; }
    private static void normalize(Object info, PackageManagerAdapter.PackageReadRoute route) {}
    private static boolean currentSplitSnapshot(PackageParser.Package pkg) { return true; }
    private static boolean enabledFor(Object info, int flags) { return true; }
""" + locate + "}\n"


def adapter_fixture(source):
    record = method(source, "    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, PackageReadRoute route) {")
    record += method(source, "    private static ApplicationInfo redactApplicationDataDirs(ApplicationInfo info, PackageReadRoute route) {")
    record += method(source, "    private static ApplicationInfo redactForeignApplicationDataDirs(")
    record += method(source, "    static PackageInfo redactPackageDataDirs(PackageInfo info, PackageReadRoute route) {")
    record += method(source, "    private static ActivityInfo[] redactActivities(ActivityInfo[] activities, ApplicationInfo view) {")
    record += "    static ApplicationInfo redact(ApplicationInfo info, PackageReadRoute route) { return redactApplicationDataDirs(info, route); }\n"
    stub = M4.STUBS["adapter/packagemanager/PackageManagerAdapter.java"].rstrip()
    stub = stub.replace(
        "\n    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n, PackageReadRoute r) {\n"
        "        return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DISABLED);\n"
        "    }",
        "",
    )
    assert stub.endswith("}") and stub.count("import java.util.*;") == 1
    stub = stub.replace("import java.util.*;", "import java.util.*;\nimport android.content.pm.*;")
    return stub[:-1] + """
    public static int ordinaryReads = 0, coreRecordReads = 0;
    public static final java.util.Map<String, String> ordinaryJson = new java.util.HashMap<>();
    static String ordinaryApplicationInfoJson(String pkg, PackageReadRoute route) {
        ordinaryReads++;
        // Under M403 the production read is gmsCommittedBundleInfo: self-only, a foreign name throws.
        if (route.m403() && !selfIdentities.containsKey(pkg)) throw new SecurityException("UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA");
        return ordinaryJson.get(pkg);
    }
    static boolean isM403Visible(String pkg, PackageReadRoute route) { return GmsPackageQueries.visible(pkg, route); }
    static ApplicationInfo redactApplicationInfoForRoute(ApplicationInfo info, PackageReadRoute route) { return redactApplicationDataDirs(info, route); }
    private static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, boolean enabled) {
        coreRecordReads++;   // the core-only native read; a non-core caller gets DISABLED/DENIED from it
        return BmsMinimalPackageRecord.failed(enabled ? BmsMinimalPackageRecord.Status.DENIED : BmsMinimalPackageRecord.Status.DISABLED);
    }
""" + record + "}\n"


DRIVER = r"""package adapter.packagemanager;
import adapter.core.GmsM403Runtime;
import android.app.ActivityThread;
import android.os.Process;
import com.android.server.pm.pkg.AndroidPackage;
import java.io.File;
import java.nio.file.Files;
import java.util.List;

public final class M4bFetchRouteDriver {
    static final String YT = "com.google.android.youtube", GMS = "com.google.android.gms", GSF = "com.google.android.gsf";
    static final String OTHER = "com.example.other";
    static final String GMS_PIN = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    static int checks;
    static void check(boolean ok, String why) { checks++; if (!ok) throw new AssertionError("FAIL: " + why); }
    static String root;
    static PackageManagerAdapter.D2Installation inst(String pkg, int uid, int user, String pin, long upd) {
        return new PackageManagerAdapter.D2Installation(pkg, uid, user, 7, root + "/" + pkg, pin, 100L, upd, 10L, List.of(pkg));
    }
    interface Body { void run() throws Exception; }
    static void noThrow(Body body, String why) {
        try { body.run(); } catch (Throwable t) { throw new AssertionError("FAIL: " + why + " threw " + t); }
        checks++;
    }
    static BmsMinimalPackageRecord.Status status(String name, PackageManagerAdapter.PackageReadRoute r) {
        return GmsPackageQueries.admittedForeignRecord(name, r).status();
    }

    public static void main(String[] args) throws Exception {
        root = args[0];
        for (String pkg : List.of(GMS, OTHER)) {
            File dir = new File(root, pkg); dir.mkdirs();
            Files.writeString(new File(dir, "base.apk").toPath(), "apk");
        }
        BmsInstallationIdentity yt = new BmsInstallationIdentity(YT, 20010099, 100L, 100L, root + "/" + YT, "yt");
        Process.uid = yt.uid; ActivityThread.pkg = YT; GmsM403Runtime.self = yt;
        PackageManagerAdapter.selfIdentities.put(YT, yt);
        AndroidPackage ytApk = new AndroidPackage(), gmsApk = new AndroidPackage();
        GmsModernMetadata.apks.put(YT, ytApk); GmsModernMetadata.apks.put(GMS, gmsApk);
        GmsModernMetadata.apks.put(OTHER, new AndroidPackage());
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, GMS_PIN, 200L));
        PackageManagerAdapter.discovered.put(OTHER, inst(OTHER, 20010088, 100, "other-signer", 200L));
        var d2On = new PackageManagerAdapter.PackageReadRoute(false, true, true, true, true);
        var d2Off = new PackageManagerAdapter.PackageReadRoute(false, true, true, true, false);
        var m403Off = new PackageManagerAdapter.PackageReadRoute(false, false, false, false, true);
        var present = BmsMinimalPackageRecord.Status.PRESENT;
        var absent = BmsMinimalPackageRecord.Status.ABSENT;
        ytApk.queries.add(GMS);

        // 1. Candidate: only a local non-core caller, M403 and D2, a core package other than itself.
        check(GmsPackageQueries.foreignCoreCandidate(GMS, d2On), "YouTube asking for GMS under M403+D2 is a candidate");
        check(!GmsPackageQueries.foreignCoreCandidate(GMS, d2Off), "D2 off: not a candidate (main path)");
        check(!GmsPackageQueries.foreignCoreCandidate(GMS, m403Off), "M403 off: not a candidate (main path)");
        var visibilityOff = new PackageManagerAdapter.PackageReadRoute(false, false, true, true, true);
        check(!GmsPackageQueries.foreignCoreCandidate(GMS, visibilityOff),
                "visibility off (content and D2 on): not a candidate, as getPackageUid");
        check(!GmsPackageQueries.foreignCoreCandidate(OTHER, d2On), "a non-core target is not a candidate");
        check(!GmsPackageQueries.foreignCoreCandidate(YT, d2On), "the caller itself is not a candidate");
        GmsM403Runtime.self = new BmsInstallationIdentity(GMS, 20010053, 100L, 200L, root + "/" + GMS, GMS_PIN);
        check(!GmsPackageQueries.foreignCoreCandidate(GSF, d2On), "a core caller keeps main's path");
        GmsM403Runtime.self = null; ActivityThread.pkg = GMS;
        noThrow(() -> check(!GmsPackageQueries.foreignCoreCandidate(GSF, d2On),
                "a core caller without a prepared principal keeps main's path (no principal revalidation)"), "core caller");
        GmsM403Runtime.self = yt; ActivityThread.pkg = YT;
        android.os.Binder.callingUid = 20010001;
        check(!GmsPackageQueries.foreignCoreCandidate(GMS, d2On), "a remote (D2 peer) caller keeps its own path");
        android.os.Binder.callingUid = Process.uid;

        // 2. admittedForeignRecord: PRESENT with the verified identity and version; everything else ABSENT, never thrown.
        BmsMinimalPackageRecord rec = GmsPackageQueries.admittedForeignRecord(GMS, d2On);
        check(rec.status() == present && rec.identity().uid == 20010053 && rec.versionCode() == 10L
                && (root + "/" + GMS).equals(rec.identity().codePath) && rec.enabled(),
                "declared GMS: PRESENT with its verified uid, codePath and version");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, "spoofed", 200L));
        noThrow(() -> check(status(GMS, d2On) == absent, "spoofed signer: ABSENT"), "spoofed signer");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 40010053, 100, GMS_PIN, 200L));
        noThrow(() -> check(status(GMS, d2On) == absent, "another OH user: ABSENT"), "cross user");
        PackageManagerAdapter.discovered.remove(GMS);
        noThrow(() -> check(status(GMS, d2On) == absent, "disabled or removed (no discovery): ABSENT"), "revoked");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, GMS_PIN, 200L));
        ytApk.queries.remove(GMS);
        check(status(GMS, d2On) == absent, "undeclared, not force-queryable: ABSENT");
        ytApk.queries.add(GMS);
        check(status(GMS, d2Off) == absent && status(OTHER, d2On) == absent, "a non-candidate: ABSENT");
        check(GmsPackageQueries.admittedForeignRecord(GMS, d2On).identity()
                .equals(GmsPackageQueries.admittedForeignRecord(GMS, d2On).identity()), "an unchanged installation reads the same identity");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, GMS_PIN, 999L));
        check(!rec.identity().equals(GmsPackageQueries.admittedForeignRecord(GMS, d2On).identity()),
                "a replaced installation reads a different identity (the admitted route's re-read then refuses)");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, GMS_PIN, 200L));

        // 3. readAdmittedPackageMinimalRecord routes a candidate to the verified record, never to the core-only read.
        int core = PackageManagerAdapter.coreRecordReads;
        check(PackageManagerAdapter.readAdmittedPackageMinimalRecord(GMS, d2On).status() == present
                && PackageManagerAdapter.coreRecordReads == core, "candidate record comes from PR-M4's verification");
        check(PackageManagerAdapter.readAdmittedPackageMinimalRecord(GMS, d2Off).status() != present
                && PackageManagerAdapter.coreRecordReads == core + 1, "D2 off: the core-only read as on main");

        // 4. foreignCoreRead: unverifiable or changed -> not found.
        check("X".equals(GmsPackageQueries.foreignCoreRead(() -> "X", "NF")), "a read returns its result");
        check("NF".equals(GmsPackageQueries.foreignCoreRead(() -> {
            throw new SecurityException("APK signer changed"); }, "NF")), "SecurityException -> not found");
        check("NF".equals(GmsPackageQueries.foreignCoreRead(() -> {
            throw new IllegalStateException("Installed APK verification failed"); }, "NF")), "IllegalStateException -> not found");

        // 5. Visibility: revoked or replaced during the admission check -> not visible, not an exception.
        //    (the force-queryable path parses the target, so the drift lands between discovery and re-check)
        ytApk.queries.remove(GMS);
        gmsApk.forceQueryable = true;
        GmsModernMetadata.onRead = pkg -> {
            if (GMS.equals(pkg)) PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, GMS_PIN, 999L));
        };
        noThrow(() -> check(!GmsPackageQueries.visible(GMS, d2On), "drift during visibility: not visible"), "visibility drift");
        GmsModernMetadata.onRead = null;
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, GMS_PIN, 200L));
        check(GmsPackageQueries.visible(GMS, d2On), "visible again once stable");
        gmsApk.forceQueryable = false;
        ytApk.queries.add(GMS);

        // 6. Redaction: GMS's placeholder data directories for an admitted caller (GMS code loaded with
        //    createPackageContext calls getDir()/getDataDir(), which needs a non-null dataDir); real paths never leak.
        String placeholder = "/nonexistent/redacted/com.google.android.gms";
        android.content.pm.ApplicationInfo gmsInfo = new android.content.pm.ApplicationInfo();
        gmsInfo.packageName = GMS; gmsInfo.uid = 20010053;
        gmsInfo.dataDir = "/data/app/el2/100/base/" + GMS; gmsInfo.credentialProtectedDataDir = gmsInfo.dataDir;
        gmsInfo.deviceProtectedDataDir = "/data/app/el1/100/base/" + GMS;
        android.content.pm.ApplicationInfo view = PackageManagerAdapter.redact(gmsInfo, d2On);
        check(placeholder.equals(view.dataDir) && placeholder.equals(view.credentialProtectedDataDir)
                && placeholder.equals(view.deviceProtectedDataDir), "admitted GMS: placeholder data dirs (getDir works)");
        check(!new File(view.dataDir).exists() && gmsInfo.dataDir.startsWith("/data/"), "the placeholder is uncreatable; the input is untouched");
        ytApk.queries.remove(GMS);
        check(PackageManagerAdapter.redact(gmsInfo, d2On).dataDir == null, "not admitted: data dirs withheld");
        ytApk.queries.add(GMS);
        gmsInfo.uid = 20010054;
        check(PackageManagerAdapter.redact(gmsInfo, d2On).dataDir == null, "another uid than the admitted one: withheld");
        gmsInfo.uid = 20010053;
        PackageManagerAdapter.discovered.remove(GMS);
        noThrow(() -> check(PackageManagerAdapter.redact(gmsInfo, d2On).dataDir == null, "revoked: withheld"), "revoked redaction");
        PackageManagerAdapter.discovered.put(GMS, inst(GMS, 20010053, 100, GMS_PIN, 200L));
        android.content.pm.ApplicationInfo gsfInfo = new android.content.pm.ApplicationInfo(gmsInfo);
        gsfInfo.packageName = GSF;
        check(PackageManagerAdapter.redact(gsfInfo, d2On).dataDir == null, "not GMS: withheld");

        // 6b. The four component getters (glm r1 #2): executed on the real admitted route, every returned
        //     component's applicationInfo is redacted - GMS's placeholder for an admitted caller, never a real path.
        AndroidPackageResolver.admittedPackage = () -> {
            android.content.pm.PackageInfo pi = new android.content.pm.PackageInfo();
            pi.packageName = GMS;
            pi.applicationInfo = new android.content.pm.ApplicationInfo(gmsInfo);   // the parsed, real data dirs
            pi.activities = new android.content.pm.ActivityInfo[] {new android.content.pm.ActivityInfo()};
            pi.receivers = new android.content.pm.ActivityInfo[] {new android.content.pm.ActivityInfo()};
            pi.services = new android.content.pm.ServiceInfo[] {new android.content.pm.ServiceInfo()};
            pi.providers = new android.content.pm.ProviderInfo[] {new android.content.pm.ProviderInfo()};
            for (android.content.pm.ComponentInfo c : List.<android.content.pm.ComponentInfo>of(
                    pi.activities[0], pi.receivers[0], pi.services[0], pi.providers[0])) {
                c.name = GMS + ".C"; c.packageName = GMS; c.applicationInfo = pi.applicationInfo;
            }
            return pi;
        };
        android.content.ComponentName cn = new android.content.ComponentName(GMS, GMS + ".C");
        java.util.function.Function<PackageManagerAdapter.PackageReadRoute, List<android.content.pm.ComponentInfo>> getters =
            r -> java.util.Arrays.asList(AndroidPackageResolver.getActivityInfo(cn, 0, r), AndroidPackageResolver.getReceiverInfo(cn, 0, r),
                AndroidPackageResolver.getServiceInfo(cn, 0, r), AndroidPackageResolver.getProviderInfo(cn, 0, r));
        int parsed = AndroidPackageResolver.parsedReads;
        for (android.content.pm.ComponentInfo c : getters.apply(d2On)) {
            check(c != null && placeholder.equals(c.applicationInfo.dataDir)
                    && placeholder.equals(c.applicationInfo.credentialProtectedDataDir)
                    && placeholder.equals(c.applicationInfo.deviceProtectedDataDir),
                    "component getter, admitted GMS: dataDir/CE/DE are GMS's placeholder, not the real paths");
        }
        check(AndroidPackageResolver.parsedReads == parsed, "the four getters took the admitted route, not the raw parse");
        ytApk.queries.remove(GMS);
        for (android.content.pm.ComponentInfo c : getters.apply(d2On)) {
            check(c == null, "component getter, not admitted: no component at all");
        }
        ytApk.queries.add(GMS);

        // 7. Tightening: the old unverified D2 discovery fallback located any package for any caller under D2.
        check(AndroidPackageResolver.locate(OTHER, m403Off) == null,
                "D2 on, M403 off: a foreign package is no longer located through raw D2 discovery");
        PackageManagerAdapter.ordinaryJson.put(YT, "codePath=" + root + "/" + GMS);
        check(AndroidPackageResolver.locate(YT, d2On) != null, "the caller's own package still comes from its BMS record");

        System.out.println("M4B_FETCH_ROUTE_PASS checks=" + checks);
    }
}
"""


def run_case(jdk, texts, work):
    with tempfile.TemporaryDirectory(prefix="m4b-", dir=work) as td:
        td = Path(td)
        src, cls, apks = td / "src", td / "cls", td / "apks"
        cls.mkdir(); apks.mkdir()
        files = dict(STUBS)
        files["adapter/packagemanager/AndroidPackageResolver.java"] = resolver_fixture(texts[RESOLVER])
        files["adapter/packagemanager/PackageManagerAdapter.java"] = adapter_fixture(texts[ADAPTER])
        files["adapter/packagemanager/GmsPackageQueries.java"] = texts[QUERIES]
        files["adapter/packagemanager/GmsPackageTrust.java"] = texts[M4.TRUST]
        files["adapter/packagemanager/BmsInstallationIdentity.java"] = texts[M4.IDENTITY]
        files["adapter/packagemanager/GmsPackageVisibility.java"] = texts[M4.VISIBILITY]
        files["adapter/packagemanager/M4bFetchRouteDriver.java"] = DRIVER
        for rel, body in files.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        comp = subprocess.run([str(jdk / "javac"), "-d", str(cls)] + [str(p) for p in sorted(src.rglob("*.java"))],
                              capture_output=True, text=True)
        if comp.returncode:
            return False, "COMPILE_FAIL: " + comp.stderr[-1500:]
        run = subprocess.run([str(jdk / "java"), "-cp", str(cls), "adapter.packagemanager.M4bFetchRouteDriver", str(apks)],
                             capture_output=True, text=True, timeout=60)
        out = (run.stdout + run.stderr).strip()
        return run.returncode == 0 and "M4B_FETCH_ROUTE_PASS " in out, out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--selftest-mutations", action="store_true")
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    texts = {rel: (args.source_root / rel).read_text() for rel in REAL}
    for rel, needle in WIRING:
        if texts[rel].count(needle) != 1:
            print(f"WIRING_MISMATCH {rel}: {needle.strip()[:120]}")
            return 1
    for needle in GATED:
        if texts[ADAPTER].count(needle) != 1:
            print(f"GATE_MISMATCH: {needle.strip()[:120]}")
            return 1
    if texts[ADAPTER].count("if (GmsPackageQueries.foreignCoreCandidate(arg0.getPackageName(), route)) {   // PR-M4b: admitted route") != 3:
        print("GATE_MISMATCH: receiver/service/provider foreign branch")
        return 1
    if "d2DiscoverInstallation" in texts[RESOLVER]:
        print("UNVERIFIED_D2_DISCOVERY left in AndroidPackageResolver")
        return 1
    if "persist." in texts[QUERIES]:
        print("FLAG_POLICY_VIOLATION persist.* in GmsPackageQueries")
        return 1
    if args.selftest_mutations and mutanchors is not None:
        anchors = [mutanchors.check(name, texts[rel], old) for name, rel, old, _new in MUTANTS]
        mutanchors.done(len(MUTANTS))
        if not all(anchors):
            return 1
    jdk = hostreq.jdk_bin(__file__)
    ok, out = run_case(jdk, texts, args.work)
    print(out)
    if not ok:
        return 1
    if not args.selftest_mutations:
        return 0
    survived = 0
    for name, rel, old, new in MUTANTS:
        if texts[rel].count(old) != 1:
            print(f"MUTATION BADPAT {name}")
            survived += 1
            continue
        mutated = dict(texts)
        mutated[rel] = texts[rel].replace(old, new, 1)
        dead, detail = run_case(jdk, mutated, args.work)
        if detail.startswith("COMPILE_FAIL"):
            # glm r1 #3: a mutant that does not compile proves nothing about the behaviour; count it as surviving.
            survived += 1
            print(f"MUTATION COMPILE_FAIL {name} <- {detail.splitlines()[1][:160] if len(detail.splitlines()) > 1 else ''}")
            continue
        killed = not dead
        survived += not killed
        line = detail.splitlines()[-1] if detail else ""
        print(f"MUTATION {'KILLED' if killed else 'SURVIVED'} {name} <- {line[:160]}")
    print(f"M4B_FETCH_ROUTE_MUTANTS killed={len(MUTANTS) - survived}/{len(MUTANTS)}")
    return int(survived != 0)


if __name__ == "__main__":
    raise SystemExit(main())
