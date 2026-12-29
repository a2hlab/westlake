#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host + mutation tests for r5s fundamental Westlake platform fixes:
  1. 500-app scalability in PackageManagerAdapter.getInstalledPackages() + GmsPackageQueries +
     AndroidPackageResolver:
     - Scoped local-core catalogue record reuse eliminates 2*N redundant single-package BMS IPCs
       during getInstalledPackages() while preserving 100% of P27 fail-closed invariants
       (local UID/PID only, no D2 remote peer, no cross-user, no m403 drift, no self shortcut,
       no ABSENT synthesis, strict ThreadLocal cleanup on return/exception, and full
       view.requireSnapshotCurrent() re-verification before returning).
     - sApkZipAbiCache cap raised from 256 -> 4096 (prevents twice-per-call ZIP ABI cache wipe
       on 500+ app devices) and per-package device-paths log downgraded from i -> d.
  2. Mesa disk shader cache environment setup (MesaShaderCacheEnv + AppSchedulerBridge):
     - Sets MESA_SHADER_CACHE_DIR to the process's own verified writable <dataDir>/cache at
       bindApplication (before HWUI/EGL/OpenGL/Flutter/Unity init), eliminating OH libEGL_mesa.so
       EACCES on /data/storage/el2/base/cache//mesa_shader_cache_db while rejecting relative paths,
       traversal, NUL bytes, /nonexistent placeholders, symlinks, and unwritable directories, and
       preserving explicit operator overrides (overwrite=false).
"""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if "--source-root" in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index("--source-root") + 1]).resolve()

QUERIES_REL = "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java"
CATALOGUE_REL = "src/framework/app-bridge/package-manager/java/GmsBmsCatalogue.java"
ID_REL = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
REC_REL = "src/framework/app-bridge/package-manager/java/BmsMinimalPackageRecord.java"
VIS_REL = "src/framework/app-bridge/package-manager/java/GmsPackageVisibility.java"
PMA_REL = "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"
APR_REL = "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java"
MESA_REL = "src/framework/app-bridge/activity/java/MesaShaderCacheEnv.java"
ASB_REL = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"


def extract_method(source: str, signature: str) -> str:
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
    raise ValueError("unterminated method: " + signature)


STUBS = {
    "android/system/ErrnoException.java": (
        "package android.system;\n"
        "public final class ErrnoException extends Exception {\n"
        "    public final int errno;\n"
        "    public ErrnoException(String fn, int errno) { super(fn); this.errno = errno; }\n"
        "}\n"
    ),
    "android/system/Os.java": (
        "package android.system;\n"
        "import java.util.*;\n"
        "public final class Os {\n"
        "    public static final Map<String, String> setEnvMap = new LinkedHashMap<>();\n"
        "    public static Boolean lastOverwrite;\n"
        "    public static int setenvCalls;\n"
        "    public static void setenv(String name, String value, boolean overwrite) throws ErrnoException {\n"
        "        setenvCalls++;\n"
        "        lastOverwrite = overwrite;\n"
        "        if (overwrite || !setEnvMap.containsKey(name)) setEnvMap.put(name, value);\n"
        "    }\n"
        "}\n"
    ),
    "android/os/Process.java": (
        "package android.os;\n"
        "public class Process {\n"
        "    public static final int INVALID_UID = -1;\n"
        "    public static volatile int uid = 20010203;\n"
        "    public static volatile int pid = 1000;\n"
        "    public static int myUid() { return uid; }\n"
        "    public static int myPid() { return pid; }\n"
        "}\n"
    ),
    "android/os/Binder.java": (
        "package android.os;\n"
        "public class Binder {\n"
        "    public static volatile int uid = 20010203;\n"
        "    public static volatile int pid = 1000;\n"
        "    public static int getCallingUid() { return uid; }\n"
        "    public static int getCallingPid() { return pid; }\n"
        "}\n"
    ),
    "android/os/UserHandle.java": (
        "package android.os;\n"
        "public class UserHandle { public static int getUserId(int u) { return u / 100000; } }\n"
    ),
    "android/app/ActivityThread.java": (
        "package android.app;\n"
        "public class ActivityThread {\n"
        "    public static volatile String pkg = \"com.android.vending\";\n"
        "    public static String currentPackageName() { return pkg; }\n"
        "}\n"
    ),
    "android/content/pm/PackageManager.java": (
        "package android.content.pm;\n"
        "public class PackageManager { public static final int MATCH_SYSTEM_ONLY = 0x100000; }\n"
    ),
    "android/content/pm/ApplicationInfo.java": (
        "package android.content.pm;\n"
        "public class ApplicationInfo {\n"
        "    public String packageName;\n"
        "    public int uid = -1;\n"
        "    public boolean enabled = true;\n"
        "    public String sourceDir;\n"
        "}\n"
    ),
    "android/content/pm/PackageInfo.java": (
        "package android.content.pm;\n"
        "public class PackageInfo {\n"
        "    public String packageName;\n"
        "    public ApplicationInfo applicationInfo;\n"
        "    public long firstInstallTime;\n"
        "    public long lastUpdateTime;\n"
        "}\n"
    ),
    "android/content/pm/PackageInfoList.java": (
        "package android.content.pm;\n"
        "import java.util.*;\n"
        "public class PackageInfoList {\n"
        "    private final List<PackageInfo> list;\n"
        "    public PackageInfoList(List<PackageInfo> l) { this.list = l; }\n"
        "    public List<PackageInfo> getList() { return list; }\n"
        "}\n"
    ),
    "adapter/core/AdapterLog.java": (
        "package adapter.core;\n"
        "public class AdapterLog {\n"
        "    public static void d(String t, String m) {}\n"
        "    public static void i(String t, String m) {}\n"
        "    public static void w(String t, String m) {}\n"
        "    public static void e(String t, String m, Throwable e) {}\n"
        "}\n"
    ),
    "adapter/core/GmsM403Flags.java": (
        "package adapter.core;\n"
        "public class GmsM403Flags {\n"
        "    public static boolean anyEnabled() { return true; }\n"
        "    public static boolean visibility() { return true; }\n"
        "    public static boolean d2() { return true; }\n"
        "}\n"
    ),
    "adapter/core/GmsM403Runtime.java": (
        "package adapter.core;\n"
        "import adapter.packagemanager.BmsInstallationIdentity;\n"
        "public class GmsM403Runtime {\n"
        "    public static volatile BmsInstallationIdentity own;\n"
        "    public static String preparedPackageName() { return own == null ? null : own.packageName; }\n"
        "    public static BmsInstallationIdentity principal() { return own; }\n"
        "    public static BmsInstallationIdentity principal(boolean m403) { return own; }\n"
        "}\n"
    ),
    "adapter/activity/D2OperationPermission.java": (
        "package adapter.activity;\n"
        "public class D2OperationPermission {\n"
        "    public static volatile String peerPkg;\n"
        "    public static String authenticatedPackage() { return peerPkg; }\n"
        "    public static boolean hasOperationScope() { return peerPkg != null; }\n"
        "}\n"
    ),
    "adapter/webview/PreinstalledApkInfoBuilder.java": (
        "package adapter.webview;\n"
        "public class PreinstalledApkInfoBuilder { public static String apkPathFor(String n) { return null; } }\n"
    ),
    "adapter/packagemanager/GmsPackageTrust.java": (
        "package adapter.packagemanager;\n"
        "public class GmsPackageTrust {\n"
        "    public static String corePin(String n) { return \"pin-\" + n; }\n"
        "    public static BmsInstallationIdentity currentIdentity(String n, boolean m403) {\n"
        "        return adapter.core.GmsM403Runtime.own;\n"
        "    }\n"
        "}\n"
    ),
    "adapter/packagemanager/UserQueryPolicy.java": (
        "package adapter.packagemanager;\n"
        "public class UserQueryPolicy {\n"
        "    public boolean admitPackageQuery(long flags, int userId, String op) { return true; }\n"
        "}\n"
    ),
    "adapter/packagemanager/PackageInfoBuilder.java": (
        "package adapter.packagemanager;\n"
        "import android.content.pm.PackageInfo;\n"
        "public class PackageInfoBuilder {\n"
        "    public static PackageInfo fromBundleInfo(String j, PackageManagerAdapter.PackageReadRoute r) { return null; }\n"
        "}\n"
    ),
    "com/android/server/pm/pkg/AndroidPackage.java": (
        "package com.android.server.pm.pkg;\n"
        "import java.util.*;\n"
        "public class AndroidPackage {\n"
        "    public final String name;\n"
        "    public int targetSdk = 35;\n"
        "    public final List<String> reqPerms = new ArrayList<>();\n"
        "    public AndroidPackage(String n) { this.name = n; }\n"
        "    public Set<String> getProtectedBroadcasts() { return Collections.emptySet(); }\n"
        "    public Set<String> getQueriesPackages() { return Collections.emptySet(); }\n"
        "    public List<String> getRequestedPermissions() { return reqPerms; }\n"
        "    public Set<String> getUsesLibraries() { return Collections.emptySet(); }\n"
        "    public Set<String> getUsesOptionalLibraries() { return Collections.emptySet(); }\n"
        "    public Set<String> getLibraryNames() { return Collections.emptySet(); }\n"
        "    public int getTargetSdkVersion() { return targetSdk; }\n"
        "    public boolean isForceQueryable() { return false; }\n"
        "}\n"
    ),
    "adapter/packagemanager/GmsModernMetadata.java": (
        "package adapter.packagemanager;\n"
        "import com.android.server.pm.pkg.AndroidPackage;\n"
        "import java.io.File;\n"
        "import java.util.*;\n"
        "class GmsModernMetadata {\n"
        "    static final Map<String, AndroidPackage> apks = new HashMap<>();\n"
        "    static File committedBase(BmsInstallationIdentity i) { return new File(i.codePath); }\n"
        "    static AndroidPackage read(BmsInstallationIdentity i, Runnable r) {\n"
        "        r.run();\n"
        "        return apks.computeIfAbsent(i.packageName, AndroidPackage::new);\n"
        "    }\n"
        "    static AndroidPackage readPinnedForeign(BmsInstallationIdentity i, long v, Runnable r) { return read(i, r); }\n"
        "    static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity i, long v) { return null; }\n"
        "    static boolean componentsMatch(AndroidPackage a, AndroidPackage b, Set<String> pb) { return false; }\n"
        "}\n"
    ),
    "org/json/JSONException.java": "package org.json; public class JSONException extends Exception { public JSONException(String m){super(m);} }\n",
    "org/json/JSONTokener.java": (
        "package org.json;\n"
        "public class JSONTokener {\n"
        "    private final String s;\n"
        "    public JSONTokener(String s) { this.s = s; }\n"
        "    public Object nextValue() throws JSONException { return new JSONObject(s); }\n"
        "    public boolean more() { return false; }\n"
        "}\n"
    ),
    "org/json/JSONArray.java": (
        "package org.json;\n"
        "import java.util.*;\n"
        "public class JSONArray {\n"
        "    final List<Object> items = new ArrayList<>();\n"
        "    public JSONArray() {}\n"
        "    public JSONArray(String s) throws JSONException {}\n"
        "    public JSONArray put(Object o) { items.add(o); return this; }\n"
        "    public int length() { return items.size(); }\n"
        "    public JSONObject getJSONObject(int i) throws JSONException { return (JSONObject) items.get(i); }\n"
        "    public String getString(int i) throws JSONException { return String.valueOf(items.get(i)); }\n"
        "}\n"
    ),
    "org/json/JSONObject.java": (
        "package org.json;\n"
        "import java.util.*;\n"
        "public class JSONObject {\n"
        "    final Map<String, Object> m = new LinkedHashMap<>();\n"
        "    public JSONObject() {}\n"
        "    public JSONObject(String s) throws JSONException {\n"
        "        // Minimal sentinel parser for fixture catalogue lookup\n"
        "        m.put(\"__raw\", s);\n"
        "    }\n"
        "    public JSONObject put(String k, Object v) throws JSONException { m.put(k, v); return this; }\n"
        "    public Object get(String k) throws JSONException {\n"
        "        if (!m.containsKey(k)) throw new JSONException(\"missing \" + k);\n"
        "        return m.get(k);\n"
        "    }\n"
        "    public String getString(String k) throws JSONException { return (String) get(k); }\n"
        "    public int getInt(String k) throws JSONException { return ((Number) get(k)).intValue(); }\n"
        "    public long getLong(String k) throws JSONException { return ((Number) get(k)).longValue(); }\n"
        "    public boolean getBoolean(String k) throws JSONException { return (Boolean) get(k); }\n"
        "    public JSONObject getJSONObject(String k) throws JSONException { return (JSONObject) get(k); }\n"
        "    public JSONArray getJSONArray(String k) throws JSONException { return (JSONArray) get(k); }\n"
        "    public Iterator<String> keys() { return m.keySet().iterator(); }\n"
        "    public String optString(String k, String d) { Object v = m.get(k); return v instanceof String ? (String) v : d; }\n"
        "    @Override public String toString() { return m.toString(); }\n"
        "}\n"
    ),
    "adapter/packagemanager/GmsBmsCatalogue.java": (
        "package adapter.packagemanager;\n"
        "import java.util.*;\n"
        "class GmsBmsCatalogue {\n"
        "    static final class Entry {\n"
        "        final BmsInstallationIdentity identity;\n"
        "        final boolean enabled;\n"
        "        final long versionCode;\n"
        "        final String fingerprint;\n"
        "        Entry(BmsInstallationIdentity id, boolean en, long vc, String fp) {\n"
        "            this.identity = id; this.enabled = en; this.versionCode = vc; this.fingerprint = fp;\n"
        "        }\n"
        "    }\n"
        "    static final Map<String, Entry> rows = new LinkedHashMap<>();\n"
        "    static Runnable onCurrent;\n"
        "    static int currentCalls;\n"
        "    private final Map<String, Entry> snap;\n"
        "    GmsBmsCatalogue(Map<String, Entry> s) { this.snap = s; }\n"
        "    static GmsBmsCatalogue current() { return current(true); }\n"
        "    static GmsBmsCatalogue current(boolean m403) {\n"
        "        currentCalls++;\n"
        "        if (onCurrent != null) onCurrent.run();\n"
        "        return new GmsBmsCatalogue(new LinkedHashMap<>(rows));\n"
        "    }\n"
        "    Entry get(String n) { return snap.get(n); }\n"
        "    List<Entry> all() { return new ArrayList<>(snap.values()); }\n"
        "}\n"
    ),
    "adapter/packagemanager/AndroidPackageResolver.java": (
        "package adapter.packagemanager;\n"
        "import android.content.pm.*;\n"
        "import java.util.concurrent.atomic.AtomicInteger;\n"
        "public class AndroidPackageResolver {\n"
        "    public static final String PLATFORM_PACKAGE = \"android\";\n"
        "    public static volatile String failPackage;\n"
        "    public static final AtomicInteger resolvedCount = new AtomicInteger();\n"
        "    static boolean canResolve(String n, PackageManagerAdapter.PackageReadRoute route) { return false; }\n"
        "    static boolean verifiedPreinstalledApk(String n) { return false; }\n"
        "    static boolean isSystemPartition(String apk) { return apk != null && apk.startsWith(\"/system/\"); }\n"
        "    static PackageInfo getPackageInfo(String pkg, int flags, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        if (pkg.equals(failPackage)) throw new IllegalStateException(\"boom:\" + pkg);\n"
        "        // Simulate real locateApk + readDevicePaths: BOTH call readAdmittedPackageMinimalRecord!\n"
        "        BmsMinimalPackageRecord r1 = PackageManagerAdapter.readAdmittedPackageMinimalRecord(pkg, route);\n"
        "        BmsMinimalPackageRecord r2 = PackageManagerAdapter.readAdmittedPackageMinimalRecord(pkg, route);\n"
        "        if (r1.status() != BmsMinimalPackageRecord.Status.PRESENT || r2.status() != BmsMinimalPackageRecord.Status.PRESENT) {\n"
        "            return null;\n"
        "        }\n"
        "        resolvedCount.incrementAndGet();\n"
        "        PackageInfo pi = new PackageInfo();\n"
        "        pi.packageName = pkg;\n"
        "        pi.applicationInfo = new ApplicationInfo();\n"
        "        pi.applicationInfo.packageName = pkg;\n"
        "        pi.applicationInfo.uid = r1.identity().uid;\n"
        "        pi.applicationInfo.sourceDir = r1.identity().codePath;\n"
        "        return pi;\n"
        "    }\n"
        "}\n"
    ),
}


def build_pma_fixture(pma_src: str) -> str:
    rec_fn = extract_method(
        pma_src,
        "    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, PackageReadRoute route) {",
    )
    pub_installed = extract_method(
        pma_src,
        "    public android.content.pm.PackageInfoList getInstalledPackages(long flags, int userId) {",
    )
    priv_installed = extract_method(
        pma_src,
        "    private android.content.pm.PackageInfoList getInstalledPackages(long flags, int userId, PackageReadRoute route) {",
    )
    return (
        "package adapter.packagemanager;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.content.pm.*;\n"
        "import java.util.*;\n"
        "import java.util.concurrent.atomic.AtomicInteger;\n"
        "public class PackageManagerAdapter {\n"
        "    static final String TAG = \"PM\";\n"
        "    static final UserQueryPolicy sUsers = new UserQueryPolicy();\n"
        "    public record D2Installation(String bundle, int uid, int user, int token, String codePath,\n"
        "            String fingerprint, long installTime, long updateTime, long version, List<String> uidMembers) {}\n"
        "    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2, int targetUser) {\n"
        "        static final int CALLER_USER = -10000;\n"
        "        PackageReadRoute(boolean a, boolean v, boolean c, boolean m, boolean d) { this(a, v, c, m, d, CALLER_USER); }\n"
        "        PackageReadRoute forUser(int u) { return new PackageReadRoute(admitted, visibility, content, m403, d2, u); }\n"
        "        boolean hasTargetUser() { return targetUser != CALLER_USER; }\n"
        "    }\n"
        "    static volatile PackageReadRoute currentRoute = new PackageReadRoute(true, true, true, true, true);\n"
        "    static PackageReadRoute packageReadRoute() { return currentRoute; }\n"
        "    static boolean noPackageName(String n) { return n == null || n.isEmpty(); }\n"
        "    static boolean localOrdinaryQuery(PackageReadRoute r) { return false; }\n"
        "    static void logBridged(String a, String b) {}\n"
        "    static PackageInfo withGmsSharedUser(PackageInfo p) { return p; }\n"
        "    static String nativeGetAllBundleInfos(int f) { return \"[]\"; }\n"
        "    PackageInfo getPackageInfo(String pkg, long f, int u, PackageReadRoute r) { return null; }\n"
        "    static D2Installation d2DiscoverInstallation(String n) { return null; }\n"
        "    static BmsInstallationIdentity d2InstalledIdentity(String n) { return GmsBmsCatalogue.rows.get(n).identity; }\n"
        "    static String gmsCommittedBundleInfo(String n) { return \"{}\"; }\n"
        "    static final AtomicInteger nativeMinimalIpcCount = new AtomicInteger();\n"
        "    static final AtomicInteger foreignMinimalIpcCount = new AtomicInteger();\n"
        "    private static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, boolean enabled) {\n"
        "        nativeMinimalIpcCount.incrementAndGet();\n"
        "        if (!enabled) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DISABLED);\n"
        "        if (android.os.Binder.getCallingUid() != android.os.Process.myUid()\n"
        "                || android.os.Binder.getCallingPid() != android.os.Process.myPid())\n"
        "            return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DENIED);\n"
        "        if (!packageName.equals(adapter.core.GmsM403Runtime.preparedPackageName())) {\n"
        "            foreignMinimalIpcCount.incrementAndGet();\n"
        "        }\n"
        "        GmsBmsCatalogue.Entry e = GmsBmsCatalogue.rows.get(packageName);\n"
        "        if (e == null) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.ABSENT);\n"
        "        return new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, e.identity, e.enabled, e.versionCode);\n"
        "    }\n"
        + rec_fn + "\n"
        + pub_installed + "\n"
        + priv_installed + "\n"
        + "}\n"
    )


DRIVER = r"""package adapter.packagemanager;

import adapter.activity.D2OperationPermission;
import adapter.activity.MesaShaderCacheEnv;
import adapter.activity.R5sMesaBridgeTest;
import adapter.core.GmsM403Runtime;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInfoList;
import android.os.Binder;
import android.os.Process;
import android.system.Os;
import com.android.server.pm.pkg.AndroidPackage;
import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

public final class R5sDriver {
    private static void check(boolean ok, String marker) {
        if (!ok) throw new AssertionError("FAILED: " + marker);
    }

    private static BmsInstallationIdentity id(String pkg, int uid, long ver, String path) {
        return new BmsInstallationIdentity(pkg, uid, 1000L + ver, 2000L + ver, path, "fp-" + pkg);
    }

    private static void seed507Catalogue() {
        GmsBmsCatalogue.rows.clear();
        GmsBmsCatalogue.onCurrent = null;
        GmsBmsCatalogue.currentCalls = 0;
        GmsModernMetadata.apks.clear();
        String vending = "com.android.vending";
        BmsInstallationIdentity selfId = id(vending, 20010203, 1L, "/data/app/el1/bundle/public/" + vending);
        GmsM403Runtime.own = selfId;
        Process.uid = 20010203;
        Process.pid = 1000;
        Binder.uid = 20010203;
        Binder.pid = 1000;
        D2OperationPermission.peerPkg = null;
        AndroidPackage selfApk = new AndroidPackage(vending);
        selfApk.reqPerms.add(GmsPackageVisibility.QUERY_ALL);
        GmsModernMetadata.apks.put(vending, selfApk);
        GmsBmsCatalogue.rows.put(vending, new GmsBmsCatalogue.Entry(selfId, true, 100L, selfId.signerFingerprint));
        for (int i = 0; i < 506; i++) {
            String pkg = "com.hk.app" + i;
            int uid = 20011000 + i;
            BmsInstallationIdentity fid = id(pkg, uid, 10L + i, "/data/app/el1/bundle/public/" + pkg);
            GmsBmsCatalogue.rows.put(pkg, new GmsBmsCatalogue.Entry(fid, i % 7 != 0, 50L + i, fid.signerFingerprint));
        }
    }

    public static void main(String[] args) throws Exception {
        // =====================================================================
        // PART 1: 507-app getInstalledPackages() scalability + P27 invariants
        // =====================================================================
        seed507Catalogue();
        PackageManagerAdapter pm = new PackageManagerAdapter();
        PackageManagerAdapter.nativeMinimalIpcCount.set(0);
        PackageManagerAdapter.foreignMinimalIpcCount.set(0);
        AndroidPackageResolver.resolvedCount.set(0);
        AndroidPackageResolver.failPackage = null;
        PackageManagerAdapter.currentRoute = new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true);

        PackageInfoList list = pm.getInstalledPackages(0, 200);
        check(list.getList().size() == 507, "all-507-returned");
        check(AndroidPackageResolver.resolvedCount.get() == 507, "all-507-resolved");
        // ZERO foreign single-package native BMS IPCs (was 1,012 IPCs before r5s)!
        check(PackageManagerAdapter.foreignMinimalIpcCount.get() == 0,
                "zero-foreign-minimal-ipcs-got=" + PackageManagerAdapter.foreignMinimalIpcCount.get());
        // Self still goes through live path (2 calls: locateApk + readDevicePaths)
        check(PackageManagerAdapter.nativeMinimalIpcCount.get() == 2,
                "self-still-uses-live-path-got=" + PackageManagerAdapter.nativeMinimalIpcCount.get());
        // Snapshot verified after scan
        check(GmsBmsCatalogue.currentCalls >= 2, "snapshot-reverified");
        // Scope cleaned up after normal return
        check(!GmsPackageQueries.installedCatalogueRecordCandidate(PackageManagerAdapter.currentRoute),
                "scope-cleared-after-return");

        // Scope cleaned up even when a worker throws!
        AndroidPackageResolver.failPackage = "com.hk.app42";
        boolean threw = false;
        try {
            pm.getInstalledPackages(0, 200);
        } catch (IllegalStateException expected) {
            threw = expected.getMessage().contains("boom:com.hk.app42");
        }
        check(threw, "worker-exception-propagated");
        check(!GmsPackageQueries.installedCatalogueRecordCandidate(PackageManagerAdapter.currentRoute),
                "scope-cleared-after-exception");
        AndroidPackageResolver.failPackage = null;

        // Concurrent catalogue drift during getInstalledPackages MUST still fail closed via requireSnapshotCurrent!
        seed507Catalogue();
        final int[] calls = {0};
        GmsBmsCatalogue.onCurrent = () -> {
            calls[0]++;
            if (calls[0] == 3) {
                GmsBmsCatalogue.rows.remove("com.hk.app99");
            }
        };
        boolean driftRejected = false;
        try {
            pm.getInstalledPackages(0, 200);
        } catch (SecurityException se) {
            driftRejected = true;
        }
        check(driftRejected, "concurrent-drift-fails-closed");
        check(!GmsPackageQueries.installedCatalogueRecordCandidate(PackageManagerAdapter.currentRoute),
                "scope-cleared-after-drift");

        // Direct P27 security boundary tests on installedCatalogueRecord
        seed507Catalogue();
        GmsPackageQueries.View v = new GmsPackageQueries.View(null, true);
        PackageManagerAdapter.PackageReadRoute r = new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true);
        GmsPackageQueries.View prev = GmsPackageQueries.enterInstalledCatalogueScope(v);
        try {
            check(GmsPackageQueries.installedCatalogueRecordCandidate(r), "local-core-candidate-true");
            BmsMinimalPackageRecord hit = GmsPackageQueries.installedCatalogueRecord("com.hk.app5", r);
            check(hit != null && hit.status() == BmsMinimalPackageRecord.Status.PRESENT
                    && hit.identity().uid == 20011005, "foreign-entry-served");
            // Self must NEVER be served from snapshot
            check(GmsPackageQueries.installedCatalogueRecord("com.android.vending", r) == null,
                    "self-never-shortcut");
            // Unknown package must NEVER synthesize ABSENT (returns null -> falls through to live BMS)
            check(GmsPackageQueries.installedCatalogueRecord("com.unknown.pkg", r) == null,
                    "unknown-never-synthesizes-absent");
            // Remote UID rejected
            Binder.uid = 20019999;
            check(!GmsPackageQueries.installedCatalogueRecordCandidate(r), "remote-uid-rejected");
            check(GmsPackageQueries.installedCatalogueRecord("com.hk.app5", r) == null, "remote-uid-record-null");
            Binder.uid = Process.uid;
            // Remote PID rejected
            Binder.pid = 9999;
            check(!GmsPackageQueries.installedCatalogueRecordCandidate(r), "remote-pid-rejected");
            check(GmsPackageQueries.installedCatalogueRecord("com.hk.app5", r) == null, "remote-pid-record-null");
            Binder.pid = Process.pid;
            // Remote D2 peer rejected
            D2OperationPermission.peerPkg = "com.peer.app";
            check(!GmsPackageQueries.installedCatalogueRecordCandidate(r), "remote-peer-rejected");
            check(GmsPackageQueries.installedCatalogueRecord("com.hk.app5", r) == null, "remote-peer-record-null");
            D2OperationPermission.peerPkg = null;
            // Cross-user route rejected
            PackageManagerAdapter.PackageReadRoute crossUser = r.forUser(201);
            check(!GmsPackageQueries.installedCatalogueRecordCandidate(crossUser), "cross-user-rejected");
            check(GmsPackageQueries.installedCatalogueRecord("com.hk.app5", crossUser) == null, "cross-user-record-null");
            // Non-admitted route rejected
            PackageManagerAdapter.PackageReadRoute nonAdmitted = new PackageManagerAdapter.PackageReadRoute(false, true, true, true, true);
            check(!GmsPackageQueries.installedCatalogueRecordCandidate(nonAdmitted), "non-admitted-rejected");
            // m403 mismatch rejected
            PackageManagerAdapter.PackageReadRoute m403Flip = new PackageManagerAdapter.PackageReadRoute(true, true, true, false, true);
            check(GmsPackageQueries.installedCatalogueRecord("com.hk.app5", m403Flip) == null, "m403-mismatch-rejected");
            // Malformed path in entry rejected
            BmsInstallationIdentity badPathId = id("com.bad.path", 20019000, 1L, "/data/app/../etc");
            v.entries.put("com.bad.path", new GmsBmsCatalogue.Entry(badPathId, true, 1L, "fp"));
            check(GmsPackageQueries.installedCatalogueRecord("com.bad.path", r) == null, "bad-path-rejected");
            // Cross-user UID in entry rejected
            BmsInstallationIdentity badUidId = id("com.bad.uid", 40019000, 1L, "/data/app/el1/bundle/public/com.bad.uid");
            v.entries.put("com.bad.uid", new GmsBmsCatalogue.Entry(badUidId, true, 1L, "fp"));
            check(GmsPackageQueries.installedCatalogueRecord("com.bad.uid", r) == null, "bad-uid-rejected");
        } finally {
            GmsPackageQueries.exitInstalledCatalogueScope(prev);
        }
        check(!GmsPackageQueries.installedCatalogueRecordCandidate(r), "scope-removed-cleanly");

        // =====================================================================
        // PART 2: MesaShaderCacheEnv unit + security isolation tests
        // =====================================================================
        Path tmp = Files.createTempDirectory("r5s_mesa_test_");
        Path appDir = tmp.resolve("com.instagram.android");
        Files.createDirectories(appDir);
        Os.setEnvMap.clear();
        Os.setenvCalls = 0;
        Os.lastOverwrite = null;

        // Happy path: creates missing <dataDir>/cache and calls Os.setenv(..., overwrite=false)
        String note1 = MesaShaderCacheEnv.configureAtBind(appDir.toString());
        Path expectedCache = appDir.resolve("cache").normalize();
        check(note1.equals("set:" + expectedCache.toString()), "mesa-created-and-set:" + note1);
        check(Files.isDirectory(expectedCache), "mesa-cache-dir-exists");
        check(Os.setenvCalls == 1, "mesa-setenv-called-once");
        check(Boolean.FALSE.equals(Os.lastOverwrite), "mesa-overwrite-must-be-false");
        check(expectedCache.toString().equals(Os.setEnvMap.get("MESA_SHADER_CACHE_DIR")), "mesa-env-value");

        // Existing non-empty MESA_SHADER_CACHE_DIR must be respected (never overwritten)
        Os.setenvCalls = 0;
        Map<String, String> customEnv = new HashMap<>();
        customEnv.put("MESA_SHADER_CACHE_DIR", "/custom/operator/cache");
        // Verify via reflection-free package-private test? Driver is in adapter.packagemanager, so test via
        // public configureAtBind on invalid paths + a dedicated helper in adapter.activity!
        R5sMesaBridgeTest.runAll(tmp);

        System.out.println("R5S_JAVA_PASS");
    }
}
"""

MESA_TEST_HELPER = r"""package adapter.activity;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

public final class R5sMesaBridgeTest {
    private static void check(boolean ok, String marker) {
        if (!ok) throw new AssertionError("MESA_FAILED: " + marker);
    }

    static final class MockOps implements MesaShaderCacheEnv.EnvOps {
        final Map<String, String> env = new HashMap<>();
        Boolean lastOverwrite;
        int setenvCalls;
        boolean writable = true;
        final Set<Path> symlinks = new HashSet<>();

        @Override public String getenv(String name) { return env.get(name); }
        @Override public void setenv(String name, String value, boolean overwrite) {
            setenvCalls++;
            lastOverwrite = overwrite;
            if (overwrite || !env.containsKey(name)) env.put(name, value);
        }
        @Override public boolean mkdirs(File dir) { return dir.mkdirs(); }
        @Override public boolean canWrite(File dir) { return writable && dir.canWrite(); }
        @Override public boolean isSymbolicLink(Path path) {
            return symlinks.contains(path.normalize()) || Files.isSymbolicLink(path);
        }
    }

    public static void runAll(Path tmp) throws Exception {
        Path appDir = tmp.resolve("com.app.valid");
        Files.createDirectories(appDir.resolve("cache"));

        // 1. Respects pre-existing non-empty MESA_SHADER_CACHE_DIR
        MockOps keptOps = new MockOps();
        keptOps.env.put("MESA_SHADER_CACHE_DIR", "/operator/override");
        check("kept".equals(MesaShaderCacheEnv.configureAtBind(appDir.toString(), keptOps)), "mesa-kept-existing");
        check(keptOps.setenvCalls == 0, "mesa-kept-no-setenv");

        // 2. Empty existing env var still configures cache dir with overwrite=false
        MockOps emptyEnvOps = new MockOps();
        emptyEnvOps.env.put("MESA_SHADER_CACHE_DIR", "");
        String r2 = MesaShaderCacheEnv.configureAtBind(appDir.toString(), emptyEnvOps);
        check(r2.equals("set:" + appDir.resolve("cache").normalize()), "mesa-empty-env-configured");
        check(emptyEnvOps.setenvCalls == 1 && Boolean.FALSE.equals(emptyEnvOps.lastOverwrite), "mesa-overwrite-false");

        // 3. Rejects null, empty, relative, root, NUL, traversal, /nonexistent placeholder, missing dir
        check(MesaShaderCacheEnv.validateDataDir("/nonexistent/redacted/com.google.android.gms") == null,
                "mesa-validate-rejects-nonexistent");
        String[] invalidDirs = {
            null, "", "relative/path", "/", "/data/app\0evil",
            appDir.toString() + "/../com.app.valid",
            "/nonexistent/redacted/com.google.android.gms",
            tmp.resolve("does_not_exist").toString(),
        };
        for (String bad : invalidDirs) {
            MockOps ops = new MockOps();
            String res = MesaShaderCacheEnv.configureAtBind(bad, ops);
            check(res.startsWith("skip:"), "mesa-reject-bad:" + bad + "->" + res);
            check(ops.setenvCalls == 0, "mesa-reject-bad-no-setenv:" + bad);
        }

        // 4. Rejects unwritable cache dir
        MockOps roOps = new MockOps();
        roOps.writable = false;
        check("skip:unwritable-cache-dir".equals(MesaShaderCacheEnv.configureAtBind(appDir.toString(), roOps)),
                "mesa-reject-unwritable");
        check(roOps.setenvCalls == 0, "mesa-reject-unwritable-no-setenv");

        // 5. Rejects symlinked cache dir (and symlinked data dir)
        MockOps symCacheOps = new MockOps();
        symCacheOps.symlinks.add(appDir.resolve("cache").normalize());
        check("skip:symlink-cache-dir".equals(MesaShaderCacheEnv.configureAtBind(appDir.toString(), symCacheOps)),
                "mesa-reject-symlink-cache");
        check(symCacheOps.setenvCalls == 0, "mesa-reject-symlink-cache-no-setenv");

        MockOps symDataOps = new MockOps();
        symDataOps.symlinks.add(appDir.normalize());
        check("skip:missing-data-dir".equals(MesaShaderCacheEnv.configureAtBind(appDir.toString(), symDataOps)),
                "mesa-reject-symlink-data");
        check(symDataOps.setenvCalls == 0, "mesa-reject-symlink-data-no-setenv");
    }
}
"""


def verify_source_invariants(sources: dict[str, str]) -> None:
    apr = sources[APR_REL]
    assert "if (sApkZipAbiCache.size() >= 4096) sApkZipAbiCache.clear();" in apr, (
        "sApkZipAbiCache cap must be >= 4096 for 500+ app scalability"
    )
    assert 'AdapterLog.d(TAG, "[RESOLVE] device paths "' in apr, (
        "[RESOLVE] device paths must log at debug level (AdapterLog.d), not info"
    )
    assert 'AdapterLog.i(TAG, "[RESOLVE] device paths "' not in apr, (
        "[RESOLVE] device paths must not spam INFO log"
    )

    asb = sources[ASB_REL]
    idx_ks = asb.find("AndroidKeyStoreInstaller.installAtBind(")
    idx_mesa = asb.find("MesaShaderCacheEnv.configureAtBind(appInfo.dataDir)")
    idx_bind = asb.find("appThread.bindApplication(")
    assert -1 not in (idx_ks, idx_mesa, idx_bind), (
        f"missing AppSchedulerBridge bind hook: ks={idx_ks} mesa={idx_mesa} bind={idx_bind}"
    )
    assert idx_ks < idx_mesa < idx_bind, (
        "MesaShaderCacheEnv.configureAtBind must run after keystore install and before appThread.bindApplication"
    )


def run_once(sources: dict[str, str]) -> None:
    verify_source_invariants(sources)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        src_dir = root / "src"
        cls_dir = root / "cls"
        cls_dir.mkdir()
        for rel, body in STUBS.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        # Real production sources
        real_files = {
            "adapter/packagemanager/BmsInstallationIdentity.java": sources[ID_REL],
            "adapter/packagemanager/BmsMinimalPackageRecord.java": sources[REC_REL],
            "adapter/packagemanager/GmsPackageVisibility.java": sources[VIS_REL],
            "adapter/packagemanager/GmsPackageQueries.java": sources[QUERIES_REL],
            "adapter/packagemanager/PackageManagerAdapter.java": build_pma_fixture(sources[PMA_REL]),
            "adapter/activity/MesaShaderCacheEnv.java": sources[MESA_REL],
            "adapter/activity/R5sMesaBridgeTest.java": MESA_TEST_HELPER,
            "adapter/packagemanager/R5sDriver.java": DRIVER,
        }
        for rel, body in real_files.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")

        java_files = [str(p) for p in sorted(src_dir.rglob("*.java"))]
        cp = subprocess.run(
            ["javac", "--release", "17", "-d", str(cls_dir), *java_files],
            capture_output=True, text=True,
        )
        if cp.returncode != 0:
            raise AssertionError(f"javac failed:\n{cp.stdout}\n{cp.stderr}")
        run = subprocess.run(
            ["java", "-cp", str(cls_dir), "adapter.packagemanager.R5sDriver"],
            capture_output=True, text=True,
        )
        if run.returncode != 0 or "R5S_JAVA_PASS" not in run.stdout:
            raise AssertionError(f"java failed rc={run.returncode}:\n{run.stdout}\n{run.stderr}")


MUTANTS = [
    (
        "M1_drop_installed_catalogue_scope_in_pma",
        PMA_REL,
        "        if (GmsPackageQueries.installedCatalogueRecordCandidate(route)) {\n"
        "            BmsMinimalPackageRecord scoped = GmsPackageQueries.installedCatalogueRecord(packageName, route);\n"
        "            if (scoped != null) return scoped;\n"
        "        }",
        "        if (false && GmsPackageQueries.installedCatalogueRecordCandidate(route)) {\n"
        "            BmsMinimalPackageRecord scoped = GmsPackageQueries.installedCatalogueRecord(packageName, route);\n"
        "            if (scoped != null) return scoped;\n"
        "        }",
    ),
    (
        "M2_drop_scope_exit_cleanup",
        PMA_REL,
        "            } finally {\n"
        "                GmsPackageQueries.exitInstalledCatalogueScope(prevScope);\n"
        "            }",
        "            } finally {\n"
        "                // leaked scope\n"
        "            }",
    ),
    (
        "M3_allow_remote_uid_in_scope",
        QUERIES_REL,
        "&& android.os.Binder.getCallingUid() == Process.myUid()",
        "&& true",
    ),
    (
        "M4_allow_remote_pid_in_scope",
        QUERIES_REL,
        "&& android.os.Binder.getCallingPid() == Process.myPid()",
        "&& true",
    ),
    (
        "M5_allow_remote_peer_in_scope",
        QUERIES_REL,
        "&& adapter.activity.D2OperationPermission.authenticatedPackage() == null;",
        "&& true;",
    ),
    (
        "M6_allow_cross_user_in_scope",
        QUERIES_REL,
        "route != null && route.admitted() && !route.hasTargetUser()",
        "route != null && route.admitted()",
    ),
    (
        "M7_allow_self_shortcut_in_scope",
        QUERIES_REL,
        "|| !core(view.self.packageName) || view.self.packageName.equals(packageName))",
        "|| !core(view.self.packageName))",
    ),
    (
        "M8_revert_zip_abi_cache_cap_256",
        APR_REL,
        "if (sApkZipAbiCache.size() >= 4096) sApkZipAbiCache.clear();",
        "if (sApkZipAbiCache.size() >= 256) sApkZipAbiCache.clear();",
    ),
    (
        "M9_revert_device_paths_log_info",
        APR_REL,
        'AdapterLog.d(TAG, "[RESOLVE] device paths "',
        'AdapterLog.i(TAG, "[RESOLVE] device paths "',
    ),
    (
        "M10_mesa_overwrite_true",
        MESA_REL,
        "ops.setenv(ENV_MESA_SHADER_CACHE_DIR, cachePath, false);",
        "ops.setenv(ENV_MESA_SHADER_CACHE_DIR, cachePath, true);",
    ),
    (
        "M11_mesa_ignore_existing_env",
        MESA_REL,
        "if (existing != null && !existing.isEmpty()) {\n            return \"kept\";\n        }",
        "if (false && existing != null && !existing.isEmpty()) {\n            return \"kept\";\n        }",
    ),
    (
        "M12_mesa_allow_nonexistent_placeholder",
        MESA_REL,
        "if (!normalized.equals(trimmed) || normalized.equals(\"/\")\n"
        "                || normalized.startsWith(\"/nonexistent\"))",
        "if (!normalized.equals(trimmed) || normalized.equals(\"/\"))",
    ),
    (
        "M13_mesa_allow_symlink_cache",
        MESA_REL,
        "if (ops.isSymbolicLink(cache.toPath())) {\n            return \"skip:symlink-cache-dir\";\n        }",
        "if (false && ops.isSymbolicLink(cache.toPath())) {\n            return \"skip:symlink-cache-dir\";\n        }",
    ),
    (
        "M14_mesa_drop_bind_hook",
        ASB_REL,
        'AdapterLog.d(TAG, "[mesa-cache] " + MesaShaderCacheEnv.configureAtBind(appInfo.dataDir));',
        'AdapterLog.d(TAG, "[mesa-cache] disabled");',
    ),
]


def load_sources() -> dict[str, str]:
    rels = [QUERIES_REL, CATALOGUE_REL, ID_REL, REC_REL, VIS_REL, PMA_REL, APR_REL, MESA_REL, ASB_REL]
    return {rel: (ROOT / rel).read_text(encoding="utf-8") for rel in rels}


def main() -> int:
    sources = load_sources()
    run_once(sources)
    print("PASS: host_r5s_pm_scale_and_mesa_shader_cache_test (baseline)")
    if "--selftest-mutations" in sys.argv:
        killed = 0
        for name, rel, old, new in MUTANTS:
            assert old in sources[rel], f"mutant {name} anchor missing in {rel}"
            mut = dict(sources)
            mut[rel] = sources[rel].replace(old, new, 1)
            try:
                run_once(mut)
            except AssertionError:
                killed += 1
                print(f"  KILLED mutant {name}")
            else:
                print(f"  SURVIVED mutant {name}", file=sys.stderr)
                return 1
        print(f"PASS: all {killed}/{len(MUTANTS)} mutants killed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
