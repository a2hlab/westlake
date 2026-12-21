#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of the intent-query faces of adapter.packagemanager.AndroidPackageResolver: the ComponentInfo in every
ResolveInfo is generated with the caller's flags (R-ADP-055).

Before R-ADP-055 buildResolveInfo generated every result with flags 0, so queryIntentServices / Activities /
Receivers / ContentProviders with GET_META_DATA answered metaData == null.  AOSP 17 generates a query result with the
caller's flags (frameworks/base android-17.0.0_r1):
  - services/core/java/com/android/server/pm/resolution/ComponentResolver.java:1130-1131 (activities and receivers),
    :1461-1466 (providers), :1679-1680 (services): newResult -> PackageInfoUtils.generate*Info(..., customFlags, ...),
    and a null info is no result (:1132, :1467, :1681);
  - services/core/java/com/android/server/pm/parsing/PackageInfoUtils.java:640-646, :709-713, :759-763: metaData only
    with GET_META_DATA;
  - an explicit component goes through get*Info(comp, flags) (ComputerEngine.java:542, :678;
    ResolveIntentHelper.java:369, :476).
The adapter generates through this tree's PackageParser, whose generate*Info copy only when the flags ask for more
than the shared parsed object holds (core/java/android/content/pm/PackageParser.java:7933-7975 copyNeeded,
:8039-8065 generateApplicationInfo, :8243-8262, :8345-8364, :8453-8478).  First consumer: RegisteredServicesCache
(core/java/android/content/pm/RegisteredServicesCache.java:491-500 queries with GET_META_DATA, :718 loadXmlMetaData),
i.e. AccountAuthenticatorCache and SyncAdaptersCache.

R-ADP-056: a preinstalled APK under /system/ is a system package from the moment it is parsed.  PMS sets it at scan
time, before anything is generated (services/core/java/com/android/server/pm/ScanPackageUtils.java:911-925 applyPolicy:
SCAN_AS_SYSTEM -> setSystem(true); InitAppsHelper.java:116 scans the system dirs with SCAN_AS_SYSTEM).  The adapter set
FLAG_SYSTEM only in applyDevicePaths, after generate*Info, so the first MATCH_SYSTEM_ONLY|GET_META_DATA query of a
process dropped e.g. the WebView provider package (PackageParser.java:8042 isMatch -> isSystem on a copy without it).

AndroidPackageResolver needs the real framework, so this test compiles the methods themselves, cut out of the source
(parseApk, markSystemPartition, getParsedPackage, adjustFlags, getServiceInfo, matchFilter, candidatePackages, the four
query faces, collectComponentMatch, buildResolveInfo, normalize(ComponentInfo), enabledFor), with the real
ComponentEnabledPolicy, against small android.* stand-ins: the parser hands out fixture packages by APK path (with
FLAG_SYSTEM clear, as parsePackage(file, 0) leaves it), and locateApk / applyDevicePaths are reduced to the fixture path
and the partition step.  The stand-in PackageParser.generate*Info / copyNeeded / generateApplicationInfo are
transcriptions of the AOSP 17 code above for FrameworkPackageUserState.DEFAULT and user 0; when the AOSP checkout is
present their anchor lines are checked against it.  They record the flags they are called with, so the generation
flags (adjustFlags padding, long -> int) are checked as behaviour, against getServiceInfo and against the expected
value.  A source audit checks that PackageManagerAdapter passes the caller's flags to the four faces.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21 (~/aosp, ~/aosp or
~/aosp), else PATH (exit 3 when javac does not run).
Run: python3 tool/tests/host_resolver_query_flags_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
RESOLVER = 'src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java'
POLICY = 'src/framework/app-bridge/package-manager/java/ComponentEnabledPolicy.java'
ADAPTER = 'src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java'

AOSP_BASES = [Path(os.environ['AOSP_ROOT'])] if os.environ.get('AOSP_ROOT') else []
AOSP_BASES += [Path.home() / 'aosp', Path.home() / 'aosp', Path('~/aosp')]


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    for base in AOSP_BASES:
        for arch in archs:
            p = base / 'prebuilts/jdk/jdk21' / arch / 'bin'
            if (p / 'javac').exists():
                return p
    return Path(shutil.which('javac') or 'javac').parent


# The methods cut out of AndroidPackageResolver.java (signature line prefix; the body is brace-matched).
PARSE_SUPPORT = [
    'private static PackageParser.Package parseApk(String apkPath, boolean knownOnly)',
    'private record ApkMemberStamp(',
    'private static String cachePath(',
    'private static void dropClusterCache(',
    'private static void inheritSplitAliasDocumentMode(',
]

SLICES = PARSE_SUPPORT + [
    'public static PackageParser.Package parseApk(String apkPath)',
    'static void markSystemPartition(ApplicationInfo ai, String apk)',
    'static boolean isSystemPartition(String apk)',
    'private static PackageParser.Package getParsedPackage(String pkgName)',
    'private static PackageParser.Package getParsedPackage(String pkgName,',
    'public static ServiceInfo getServiceInfo(ComponentName cn, int flags)',
    'static ServiceInfo getServiceInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route)',
    'private static int adjustFlags(int flags)',
    'private static int matchFilter(IntentFilter filter, Intent intent, String resolvedType)',
    'private static List<PackageParser.Package> candidatePackages(Intent intent,',
    'static String targetPackage(Intent intent)',
    'private static List<PackageParser.Package> implicitCandidates(PackageManagerAdapter.PackageReadRoute route)',
    'public static List<ResolveInfo> queryActivities(',
    'static List<ResolveInfo> queryActivities(',
    'public static List<ResolveInfo> queryReceivers(',
    'static List<ResolveInfo> queryReceivers(',
    'public static List<ResolveInfo> queryServices(',
    'static List<ResolveInfo> queryServices(',
    'public static List<ResolveInfo> queryProviders(',
    'static List<ResolveInfo> queryProviders(',
    'private static <II extends IntentFilter> void collectComponentMatch(',
    'private static ResolveInfo buildResolveInfo(',
    'private static void normalize(android.content.pm.ComponentInfo ci, PackageManagerAdapter.PackageReadRoute route)',
    'private static void applyComponentProcess(android.content.pm.ComponentInfo ci)',
    'static boolean enabledFor(android.content.pm.ComponentInfo ci, long flags)',
]


def cut(src, sig):
    i = src.find('    ' + sig)
    if i < 0 or src.find('    ' + sig, i + 1) >= 0:
        raise ValueError('slice %r found %d times' % (sig, src.count('    ' + sig)))
    j = src.index('{', i)
    depth = 0
    for k in range(j, len(src)):
        depth += {'{': 1, '}': -1}.get(src[k], 0)
        if depth == 0:
            return src[i:k + 1]
    raise ValueError('slice %r: unbalanced' % sig)


HARNESS_HEAD = r'''
package adapter.packagemanager;

import android.content.ComponentName;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.PackageParser;
import android.content.pm.ProviderInfo;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.content.pm.pkg.FrameworkPackageUserState;
import android.net.Uri;
import adapter.core.AdapterLog;
import java.io.File;
import java.io.IOException;
import java.nio.file.attribute.FileTime;
import java.util.HashMap;
import android.content.pm.parsing.result.ParseTypeImpl;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** The parse and query sections of the real AndroidPackageResolver, around a fixture APK table. */
public final class AndroidPackageResolver {
    static final String TAG = "OH_PkgResolver";
    static final Map<String, PackageParser.Package> sParsed = new LinkedHashMap<>();
    static final Set<String> sParseFailed = new HashSet<>();
    static final Object sParsePublicationLock = new Object();
    static final Map<String, Object> sParseLocks = new HashMap<>();
    static long sParseEpoch;
    static final HashMap<String, Long> sParsePathEpochs = new HashMap<>();
    static boolean currentSplitSnapshot(PackageParser.Package pkg) {
        throw new AssertionError("unexpected split snapshot in a monolithic fixture");
    }
    static void validateCluster(File dir, File base, PackageParser.Package pkg) {
        throw new AssertionError("unexpected cluster-validation call for a monolithic fixture");
    }
    static final Map<String, List<ApkMemberStamp>> sApkClusters = new HashMap<>();
    static final Set<String> sKnownClusters = new HashSet<>();
    static final Set<PackageParser.Package> sCertsFailed = new HashSet<>();
    static final class DevicePaths {}
    static final Map<String, DevicePaths> sDevicePaths = new HashMap<>();
    // This test has an in-memory monolithic APK table. The split-entry test
    // exercises the production directory reader and installed split layout.
    static List<ApkMemberStamp> apkClusterStamp(File base) throws IOException { return List.of(); }
    record IsolatedSplits(String failure) {}
    static boolean hasRequiredSplitTypes(Object lite) {
        throw new AssertionError("unexpected split requirement check of a monolithic fixture");
    }
    static IsolatedSplits isolatedSplitsFor(String dir) {
        throw new AssertionError("unexpected split parse of a monolithic fixture");
    }
    // #131 part B (host_isolated_splits_test covers it): the failure buildResolveInfo catches, and the split cache
    // invalidate drops; no package here is isolatedSplits.
    static final class IsolatedSplitsFailure extends IllegalStateException { IsolatedSplitsFailure(String m) { super(m); } }
    static void invalidateIsolatedSplits(String apkDir) { }
    // R-ADP-076: parseApk resolves the package's shared libraries (host_shared_library_test covers it); none here.
    static void applySharedLibraries(PackageParser.Package p) { }
    static final PackageParser.Callback sCallback = new PackageParser.Callback() {
        public boolean hasFeature(String feature) { return false; }
    };
    static class AdmittedPackageInfo { ServiceInfo[] services; }
    static boolean admittedComponentRead(String name) { return false; }
    static boolean admittedComponentRead(String name, PackageManagerAdapter.PackageReadRoute route) { return false; }
    static <T extends android.content.pm.ComponentInfo> T getAdmittedComponent(ComponentName name, int flags, int componentFlag,
            java.util.function.Function<AdmittedPackageInfo, T[]> select) {
        throw new AssertionError("admitted component reached in the OFF fixture");
    }
    static <T extends android.content.pm.ComponentInfo> T getAdmittedComponent(ComponentName name, int flags, int componentFlag,
            java.util.function.Function<AdmittedPackageInfo, T[]> select,
            PackageManagerAdapter.PackageReadRoute route) {
        throw new AssertionError("admitted component reached in the OFF fixture");
    }
    /** packageName -> APK path (locateApk asks BMS / the preinstalled registry). */
    static final Map<String, String> APK = new LinkedHashMap<>();
    // These shared resolver fixtures exercise the ordinary parse path with M4-03 off.
    // The ON preinstalled proof is compiled and exercised by host_p27_m403b_unverified_query_test.
    static Object sVerifiedPreinstalled;
    static final Set<String> sWarmPackagesBeforeFlip = java.util.concurrent.ConcurrentHashMap.newKeySet();
    private record ForeignCandidate(PackageParser.Package pkg, BmsMinimalPackageRecord record, Object clusterStamp) {}
    static final ThreadLocal<Map<PackageParser.Package, ForeignCandidate>> sForeignBeforeScope = new ThreadLocal<>();
    static ForeignCandidate parseAdmittedForeignCandidate(BmsMinimalPackageRecord r, PackageManagerAdapter.PackageReadRoute rt) { return null; }
    static boolean foreignSplitSnapshotCurrent(ForeignCandidate fc) { return true; }
    static PackageParser.Package preinstalledPackage(String name) {
        throw new AssertionError("Preinstalled proof reached in the OFF fixture: " + name);
    }
    static String locateApk(String pkgName) { return APK.get(pkgName); }
    static String locateApk(String pkgName, PackageManagerAdapter.PackageReadRoute route) { return locateApk(pkgName); }
    static String resolveBaseApkPath(String codePath, String pkgName) { return codePath; }

    // applyDevicePaths also writes uid / dataDir / nativeLibraryDir / abi from BMS; nothing here reads them.
    static void applyDevicePaths(ApplicationInfo ai) {
        applyDevicePaths(ai, PackageManagerAdapter.packageReadRoute());
    }
    static void applyDevicePaths(ApplicationInfo ai, PackageManagerAdapter.PackageReadRoute route) {
        if (ai == null || ai.packageName == null) return;
        String apk = locateApk(ai.packageName, route);
        if (apk == null) return;
        markSystemPartition(ai, apk);
    }
'''

STUBS = {
    'android/content/pm/parsing/result/ParseTypeImpl.java': '''package android.content.pm.parsing.result;
public class ParseTypeImpl {
    public static ParseTypeImpl forParsingWithoutPlatformCompat() { return new ParseTypeImpl(); }
}
''',
    'android/content/pm/parsing/ApkLiteParseUtils.java': '''package android.content.pm.parsing;
public class ApkLiteParseUtils {
    public static Result parseClusterPackageLite(Object input, java.io.File file, int flags) {
        throw new AssertionError("unexpected cluster lite parse of a monolithic fixture");
    }
    public static Result parseApkLite(Object input, java.io.File file, int flags) {
        return new Result(false, new Lite(false));
    }
    public record Result(boolean isError, Lite getResult) {}
    public record Lite(boolean isSplitRequired) {}
}
''',
    'adapter/packagemanager/PackageManagerAdapter.java': """package adapter.packagemanager;
final class PackageManagerAdapter {
    record PackageReadRoute(boolean admitted,boolean visibility,boolean content,boolean m403,boolean d2) {
        PackageReadRoute(boolean admitted, boolean visibility) { this(admitted, visibility, false, false, false); }
    }
    static PackageReadRoute packageReadRoute() {
        return new PackageReadRoute(false,adapter.core.GmsM403Flags.visibility());
    }
    static boolean isM403Visible(String name, PackageReadRoute route) { return true; }
    static boolean isCrossUserQuery(PackageReadRoute route) { return false; }
    static String currentSelfPackageName() { return null; }
    static android.content.pm.ApplicationInfo redactApplicationInfoForRoute(android.content.pm.ApplicationInfo info, PackageReadRoute route) { return info; }
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String name, PackageReadRoute route) {
        throw new AssertionError("OFF fixture");
    }
}
class BmsMinimalPackageRecord {
    enum Status { PRESENT, ABSENT, DENIED, READ_FAILED, DISABLED }
    Status status() { return Status.ABSENT; }
    BmsInstallationIdentity identity() { return null; }
    void requireSame(BmsMinimalPackageRecord other) {}
}
class BmsInstallationIdentity { String packageName, codePath; int uid; }
final class GmsPackageQueries {
    static boolean foreignCoreCandidate(String n, PackageManagerAdapter.PackageReadRoute r) { return false; }
    static BmsMinimalPackageRecord admittedForeignRecord(String n, PackageManagerAdapter.PackageReadRoute r) { return new BmsMinimalPackageRecord(); }
    static java.util.List<BmsMinimalPackageRecord> admittedForeignCoreRecords(PackageManagerAdapter.PackageReadRoute r) { return java.util.Collections.emptyList(); }
    static java.util.List<String> visibleCoreCataloguePackages(PackageManagerAdapter.PackageReadRoute r) { return java.util.Collections.emptyList(); }
    static java.util.Set<String> batchVisibleLocalCore(java.util.Collection<String> c, PackageManagerAdapter.PackageReadRoute r) { return null; }
    static <T> T foreignCoreRead(java.util.function.Supplier<T> read, T notFound) { return read.get(); }
}
""",
    'adapter/core/GmsM403Flags.java': '''package adapter.core;
public final class GmsM403Flags { public static boolean visibility() { return false; } }
''',
    'adapter/webview/PreinstalledApkInfoBuilder.java': '''package adapter.webview;
public final class PreinstalledApkInfoBuilder {
    public static final String PROVIDER_PACKAGE = "com.android.webview";
    public static final String WEBVIEW_APK_PATH = "/system/android/app/webview/webview.apk";
    public static String apkPathFor(String name) { throw new AssertionError("Preinstalled registry reached in the OFF fixture"); }
}
''',
    'adapter/core/AdapterLog.java': '''package adapter.core;
public final class AdapterLog {
    public static void i(String t, String m) { } public static void w(String t, String m) { }
    public static void e(String t, String m) { } public static void d(String t, String m) { }
}
''',
    'android/os/SystemClock.java': '''package android.os;
public final class SystemClock { public static long uptimeMillis() { return System.nanoTime() / 1000000L; } }
''',
    'android/os/Bundle.java': '''package android.os;
public class Bundle { public final String tag; public Bundle(String tag) { this.tag = tag; } public String toString() { return "Bundle(" + tag + ")"; } }
''',
    'android/net/Uri.java': '''package android.net;
public class Uri { public String getScheme() { return null; } }
''',
    'android/content/ComponentName.java': '''package android.content;
public class ComponentName {
    final String p, c;
    public ComponentName(String p, String c) { this.p = p; this.c = c; }
    public String getPackageName() { return p; }
    public String getClassName() { return c; }
}
''',
    'android/content/Intent.java': '''package android.content;
public class Intent {
    public static final String CATEGORY_DEFAULT = "android.intent.category.DEFAULT";
    String action, pkg; ComponentName cn;
    public Intent(String action) { this.action = action; }
    public Intent setPackage(String p) { pkg = p; return this; }
    public Intent setComponent(ComponentName c) { cn = c; return this; }
    public String getAction() { return action; }
    public String getPackage() { return pkg; }
    public ComponentName getComponent() { return cn; }
    public android.net.Uri getData() { return null; }
    public java.util.Set<String> getCategories() { return null; }
}
''',
    # match on the action alone (AOSP IntentFilter.match: NO_MATCH_ACTION = -3, else MATCH_CATEGORY_EMPTY + NORMAL)
    'android/content/IntentFilter.java': '''package android.content;
public class IntentFilter {
    final String action; final int priority;
    public IntentFilter(String action, int priority) { this.action = action; this.priority = priority; }
    public final int match(String a, String type, String scheme, android.net.Uri data, java.util.Set<String> cats, String tag) {
        return action.equals(a) ? 0x108000 : -3;
    }
    public final int getPriority() { return priority; }
    public final boolean hasCategory(String c) { return false; }
}
''',
    'android/content/pm/PackageManager.java': '''package android.content.pm;
public abstract class PackageManager {   // AOSP 17 PackageManager.java:1141-1401
    public static final int GET_SERVICES = 0x00000004;
    public static final int GET_RESOLVED_FILTER = 0x00000040;
    public static final int GET_META_DATA = 0x00000080;
    public static final int MATCH_DISABLED_COMPONENTS = 0x00000200;
    public static final int GET_SHARED_LIBRARY_FILES = 0x00000400;
    public static final int GET_URI_PERMISSION_PATTERNS = 0x00000800;
    public static final int MATCH_DIRECT_BOOT_UNAWARE = 0x00040000;
    public static final int MATCH_DIRECT_BOOT_AWARE = 0x00080000;
    public static final int MATCH_SYSTEM_ONLY = 0x00100000;
}
''',
    'android/content/pm/pkg/FrameworkPackageUserState.java': '''package android.content.pm.pkg;
public final class FrameworkPackageUserState {   // DEFAULT: installed, not hidden / stopped / suspended / instant, enabled DEFAULT
    public static final FrameworkPackageUserState DEFAULT = new FrameworkPackageUserState();
}
''',
    'android/content/pm/ApplicationInfo.java': '''package android.content.pm;
public class ApplicationInfo {
    public static final int FLAG_SYSTEM = 1, PRIVATE_FLAG_ISOLATED_SPLIT_LOADING = 1 << 15;
    public String sourceDir, publicSourceDir;
    public String packageName, processName; public int flags, privateFlags; public boolean enabled = true;
    public android.os.Bundle metaData; public String[] sharedLibraryFiles;
    public ApplicationInfo() { }
    public ApplicationInfo(ApplicationInfo o) {
        packageName = o.packageName; processName = o.processName; flags = o.flags; enabled = o.enabled;
        metaData = o.metaData; sharedLibraryFiles = o.sharedLibraryFiles;
    }
    public boolean isSystemApp() { return (flags & FLAG_SYSTEM) != 0; }
}
''',
    'android/content/pm/ComponentInfo.java': '''package android.content.pm;
public class ComponentInfo {
    public String name, packageName, processName, splitName; public boolean enabled = true;
    public android.os.Bundle metaData; public ApplicationInfo applicationInfo;
    public ComponentInfo() { }
    public ComponentInfo(ComponentInfo o) {
        name = o.name; packageName = o.packageName; processName = o.processName; enabled = o.enabled;
        metaData = o.metaData; applicationInfo = o.applicationInfo;
    }
}
''',
    'android/content/pm/ActivityInfo.java': '''package android.content.pm;
public class ActivityInfo extends ComponentInfo { public String targetActivity; public int documentLaunchMode; public ActivityInfo() { } public ActivityInfo(ActivityInfo o) { super(o); } }
''',
    'android/content/pm/ServiceInfo.java': '''package android.content.pm;
public class ServiceInfo extends ComponentInfo { public ServiceInfo() { } public ServiceInfo(ServiceInfo o) { super(o); } }
''',
    'android/content/pm/ProviderInfo.java': '''package android.content.pm;
public class ProviderInfo extends ComponentInfo {
    public String[] uriPermissionPatterns;
    public ProviderInfo() { }
    public ProviderInfo(ProviderInfo o) { super(o); uriPermissionPatterns = o.uriPermissionPatterns; }
}
''',
    'android/content/pm/ResolveInfo.java': '''package android.content.pm;
public class ResolveInfo {
    public ActivityInfo activityInfo; public ServiceInfo serviceInfo; public ProviderInfo providerInfo;
    public android.content.IntentFilter filter; public int match, priority; public boolean isDefault;
}
''',
    # generate*Info / copyNeeded / generateApplicationInfo: AOSP 17 core/java/android/content/pm/PackageParser.java
    # for state DEFAULT and user 0 (checkUseInstalledOrHidden is true and updateApplicationInfo changes nothing then).
    'android/content/pm/PackageParser.java': '''package android.content.pm;
import android.content.IntentFilter;
import android.content.pm.pkg.FrameworkPackageUserState;
import android.os.Bundle;
import java.util.ArrayList;
public class PackageParser {
    public static int copies = 0, lastFlags = -1;
    /** APK path -> what parsePackage(file, 0, false) returns: no FLAG_SYSTEM (no PARSE_IS_SYSTEM_DIR, no scan policy). */
    public static final java.util.Map<String, Package> FIXTURES = new java.util.HashMap<>();
    public static int parses = 0;
    public interface Callback { boolean hasFeature(String feature); }
    public PackageParser() { }
    public void setCallback(Callback cb) { }
    public Package parsePackage(java.io.File f, int flags, boolean useCaches) {
        Package p = FIXTURES.get(f.getPath());
        if (p == null) throw new IllegalStateException("no APK " + f);
        parses++;
        return p;
    }
    public static class IntentInfo extends IntentFilter {
        public IntentInfo(String a) { super(a, 0); } public IntentInfo(String a, int prio) { super(a, prio); }
    }
    public static final class ActivityIntentInfo extends IntentInfo { public ActivityIntentInfo(String a) { super(a); } }
    public static final class ServiceIntentInfo extends IntentInfo {
        public ServiceIntentInfo(String a) { super(a); } public ServiceIntentInfo(String a, int prio) { super(a, prio); }
    }
    public static final class ProviderIntentInfo extends IntentInfo { public ProviderIntentInfo(String a) { super(a); } }
    public static class Component<II extends IntentInfo> {
        public Package owner; public String className; public Bundle metaData; public final ArrayList<II> intents = new ArrayList<>();
    }
    public static final class Activity extends Component<ActivityIntentInfo> { public final ActivityInfo info = new ActivityInfo(); }
    public static final class Service extends Component<ServiceIntentInfo> { public final ServiceInfo info = new ServiceInfo(); }
    public static final class Provider extends Component<ProviderIntentInfo> { public final ProviderInfo info = new ProviderInfo(); }
    public static final class Package {
        public String packageName, baseCodePath; public ApplicationInfo applicationInfo = new ApplicationInfo();
        public String[] splitNames;
        public Bundle mAppMetaData; public ArrayList<String> usesLibraryFilesList; public String[] usesLibraryFiles;
        public String staticSharedLibName;
        public final ArrayList<Activity> activities = new ArrayList<>(), receivers = new ArrayList<>();
        public final ArrayList<Service> services = new ArrayList<>();
        public final ArrayList<Provider> providers = new ArrayList<>();
        public boolean isSystem() { return applicationInfo.isSystemApp(); }
        public boolean isMatch(int flags) {                                       // :7311-7316
            if ((flags & PackageManager.MATCH_SYSTEM_ONLY) != 0) return isSystem();
            return true;
        }
    }
    private static boolean copyNeeded(int flags, Package p, Bundle metaData) {   // :7933-7975, the flag-dependent part
        if ((flags & PackageManager.GET_META_DATA) != 0
                && (metaData != null || p.mAppMetaData != null)) return true;
        if ((flags & PackageManager.GET_SHARED_LIBRARY_FILES) != 0
                && p.usesLibraryFiles != null) return true;
        if (p.staticSharedLibName != null) return true;
        return false;
    }
    public static ApplicationInfo generateApplicationInfo(Package p, int flags,
            FrameworkPackageUserState state, int userId) {                      // :8039-8065
        if (p == null) return null;
        if (!p.isMatch(flags)) return null;
        if (!copyNeeded(flags, p, null)) return p.applicationInfo;
        copies++;
        ApplicationInfo ai = new ApplicationInfo(p.applicationInfo);
        if ((flags & PackageManager.GET_META_DATA) != 0) ai.metaData = p.mAppMetaData;
        if ((flags & PackageManager.GET_SHARED_LIBRARY_FILES) != 0) ai.sharedLibraryFiles = p.usesLibraryFiles;
        return ai;
    }
    public static final ActivityInfo generateActivityInfo(Activity a, int flags,
            FrameworkPackageUserState state, int userId) {                      // :8238-8262
        lastFlags = flags;
        if (a == null) return null;
        if (!copyNeeded(flags, a.owner, a.metaData)) return a.info;
        copies++;
        ActivityInfo ai = new ActivityInfo(a.info);
        ai.metaData = a.metaData;
        ai.applicationInfo = generateApplicationInfo(a.owner, flags, state, userId);
        return ai;
    }
    public static final ServiceInfo generateServiceInfo(Service s, int flags,
            FrameworkPackageUserState state, int userId) {                      // :8340-8364
        lastFlags = flags;
        if (s == null) return null;
        if (!copyNeeded(flags, s.owner, s.metaData)) return s.info;
        copies++;
        ServiceInfo si = new ServiceInfo(s.info);
        si.metaData = s.metaData;
        si.applicationInfo = generateApplicationInfo(s.owner, flags, state, userId);
        return si;
    }
    public static final ProviderInfo generateProviderInfo(Provider p, int flags,
            FrameworkPackageUserState state, int userId) {                      // :8448-8478
        lastFlags = flags;
        if (p == null) return null;
        if (!copyNeeded(flags, p.owner, p.metaData)
                && ((flags & PackageManager.GET_URI_PERMISSION_PATTERNS) != 0
                || p.info.uriPermissionPatterns == null)) return p.info;
        copies++;
        ProviderInfo pi = new ProviderInfo(p.info);
        pi.metaData = p.metaData;
        if ((flags & PackageManager.GET_URI_PERMISSION_PATTERNS) == 0) pi.uriPermissionPatterns = null;
        pi.applicationInfo = generateApplicationInfo(p.owner, flags, state, userId);
        return pi;
    }
}
''',
}

# Anchors of the transcription above in AOSP 17 PackageParser.java (checked when the checkout is present).
AOSP_PP = 'frameworks/base/core/java/android/content/pm/PackageParser.java'
AOSP_ANCHORS = [
    r'if \(\(flags & PackageManager\.GET_META_DATA\) != 0\s+&& \(metaData != null \|\| p\.mAppMetaData != null\)\) \{\s+return true;',
    r'if \(\(flags & PackageManager\.GET_SHARED_LIBRARY_FILES\) != 0\s+&& p\.usesLibraryFiles != null\) \{\s+return true;',
    r'if \(!checkUseInstalledOrHidden\(flags, state, p\.applicationInfo\) \|\| !p\.isMatch\(flags\)\) \{\s+return null;',
    r'if \(\(flags & PackageManager\.GET_META_DATA\) != 0\) \{\s+ai\.metaData = p\.mAppMetaData;',
    r'if \(!copyNeeded\(flags, a\.owner, state, a\.metaData, userId\)\) \{\s+updateApplicationInfo\(a\.info\.applicationInfo, flags, state\);\s+return a\.info;\s+\}'
    r'\s+// Make shallow copies so we can store the metadata safely\s+ActivityInfo ai = new ActivityInfo\(a\.info\);\s+ai\.metaData = a\.metaData;',
    r'if \(!copyNeeded\(flags, s\.owner, state, s\.metaData, userId\)\) \{\s+updateApplicationInfo\(s\.info\.applicationInfo, flags, state\);\s+return s\.info;\s+\}'
    r'\s+// Make shallow copies so we can store the metadata safely\s+ServiceInfo si = new ServiceInfo\(s\.info\);\s+si\.metaData = s\.metaData;',
    r'if \(!copyNeeded\(flags, p\.owner, state, p\.metaData, userId\)\s+&& \(\(flags & PackageManager\.GET_URI_PERMISSION_PATTERNS\) != 0\s+'
    r'\|\| p\.info\.uriPermissionPatterns == null\)\) \{',
    r'if \(\(flags & PackageManager\.MATCH_SYSTEM_ONLY\) != 0\) \{\s+return isSystem\(\);',
]

DRIVER = r'''
package adapter.packagemanager;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.*;
import android.os.Bundle;
import java.util.*;

public class ResolverQueryFlagsTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    static final int META = PackageManager.GET_META_DATA, LIBS = PackageManager.GET_SHARED_LIBRARY_FILES;
    static final int URIP = PackageManager.GET_URI_PERMISSION_PATTERNS, SYS = PackageManager.MATCH_SYSTEM_ONLY;
    static final int MDC = PackageManager.MATCH_DISABLED_COMPONENTS;
    static final String AUTH = "android.accounts.AccountAuthenticator";
    static Bundle APP = new Bundle("app"), ACT = new Bundle("act"), RCV = new Bundle("rcv"), SVC = new Bundle("svc"),
            PRV = new Bundle("prv"), SYSB = new Bundle("sys"), WVB = new Bundle("wv");
    static final int DB = PackageManager.MATCH_DIRECT_BOOT_AWARE | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
    static final String WV = "com.android.webview";
    static PackageParser.Activity a1, r1, aOff; static PackageParser.Service s1, s2, s4, wvs;
    static PackageParser.Provider p1, p2, p3;
    static String hex(int v) { return "0x" + Integer.toHexString(v); }
    /** The flags generate*Info must see for query flags F: the low int, padded as adjustFlags pads get*Info's. */
    static String want(long F) { int lo = (int) F; return hex((lo & DB) == 0 ? lo | DB : lo); }

    static <T extends PackageParser.Component<?>> T comp(PackageParser.Package pkg, T c, ComponentInfo info, String cls,
                                                         Bundle md, String action, String process) {
        c.owner = pkg; c.className = cls; c.metaData = md;
        info.name = cls; info.packageName = pkg.packageName; info.processName = process; info.applicationInfo = pkg.applicationInfo;
        return c;
    }
    // an APK as parsePackage(file, 0, false) returns it: FLAG_SYSTEM clear whatever the partition
    static PackageParser.Package pkg(String name, String apk) {
        PackageParser.Package p = new PackageParser.Package();
        p.packageName = name;
        p.applicationInfo.packageName = name; p.applicationInfo.processName = name;
        PackageParser.FIXTURES.put(apk, p);
        AndroidPackageResolver.APK.put(name, apk);
        return p;
    }

    static List<ResolveInfo> q(char kind, Intent i, long flags) {
        switch (kind) {
            case 'a': return AndroidPackageResolver.queryActivities(i, null, flags);
            case 'r': return AndroidPackageResolver.queryReceivers(i, null, flags);
            case 's': return AndroidPackageResolver.queryServices(i, null, flags);
            default:  return AndroidPackageResolver.queryProviders(i, null, flags);
        }
    }
    static ComponentInfo info(char kind, ResolveInfo ri) {
        return kind == 's' ? ri.serviceInfo : kind == 'p' ? ri.providerInfo : ri.activityInfo;
    }
    static ComponentInfo only(char kind, Intent i, long flags, String what) {
        List<ResolveInfo> l = q(kind, i, flags);
        eq(l == null ? -1 : l.size(), 1, what + ": one result");
        return l == null || l.size() != 1 ? new ComponentInfo() : info(kind, l.get(0));
    }

    public static void main(String[] args) {
        PackageParser.Package eg = pkg("com.eg", "/data/app/~~x/com.eg-1/base.apk");
        eg.mAppMetaData = APP;
        eg.usesLibraryFiles = new String[] {"/system/framework/org.apache.http.legacy.jar"};
        a1 = new PackageParser.Activity(); comp(eg, a1, a1.info, "com.eg.Main", ACT, null, null);
        a1.intents.add(new PackageParser.ActivityIntentInfo("eg.ACT"));
        eg.activities.add(a1);
        r1 = new PackageParser.Activity(); comp(eg, r1, r1.info, "com.eg.Rcv", RCV, null, "com.eg:push");
        r1.intents.add(new PackageParser.ActivityIntentInfo("eg.RCV"));
        eg.receivers.add(r1);
        aOff = new PackageParser.Activity(); comp(eg, aOff, aOff.info, "com.eg.Off", new Bundle("off"), null, null);
        aOff.info.enabled = false;
        aOff.intents.add(new PackageParser.ActivityIntentInfo("eg.OFF"));
        eg.activities.add(aOff);
        s1 = new PackageParser.Service(); comp(eg, s1, s1.info, "com.eg.Auth", SVC, null, null);
        s1.intents.add(new PackageParser.ServiceIntentInfo(AUTH, 5));
        s2 = new PackageParser.Service(); comp(eg, s2, s2.info, "com.eg.Bare", null, null, null);
        s2.intents.add(new PackageParser.ServiceIntentInfo("eg.BARE"));
        s4 = new PackageParser.Service(); comp(eg, s4, s4.info, "com.eg.Twice", null, null, null);
        s4.intents.add(new PackageParser.ServiceIntentInfo("eg.TWICE", 3));
        s4.intents.add(new PackageParser.ServiceIntentInfo("eg.TWICE", 9));
        eg.services.add(s1); eg.services.add(s2); eg.services.add(s4);
        p1 = new PackageParser.Provider(); comp(eg, p1, p1.info, "com.eg.Prov", PRV, null, null);
        p1.intents.add(new PackageParser.ProviderIntentInfo("eg.PROV"));
        eg.providers.add(p1);
        p3 = new PackageParser.Provider(); comp(eg, p3, p3.info, "com.eg.Uri", null, null, null);
        p3.info.uriPermissionPatterns = new String[] {"/x"};
        p3.intents.add(new PackageParser.ProviderIntentInfo("eg.URIP"));
        eg.providers.add(p3);
        PackageParser.Package sys = pkg("android.sys", "/system/priv-app/Docs/Docs.apk");
        p2 = new PackageParser.Provider(); comp(sys, p2, p2.info, "android.sys.Docs", SYSB, null, null);
        p2.intents.add(new PackageParser.ProviderIntentInfo("eg.PROV"));
        sys.providers.add(p2);
        PackageParser.Package wv = pkg(WV, "/system/app/WebViewGoogle/WebViewGoogle.apk");
        wv.mAppMetaData = new Bundle("wv-app");
        wv.applicationInfo.flags = 0x8004;   // bits the parser set (FLAG_HAS_CODE, FLAG_ALLOW_BACKUP): kept by the mark
        wvs = new PackageParser.Service(); comp(wv, wvs, wvs.info, "org.chromium.android_webview.services.Dev", WVB, null, null);
        wvs.intents.add(new PackageParser.ServiceIntentInfo("eg.WV"));
        wv.services.add(wvs);

        // R-ADP-056: the first MATCH_SYSTEM_ONLY|GET_META_DATA query of the process reaches a /system/ APK before
        // anything normalized its shared ApplicationInfo; AOSP marks it system at scan time and returns it.
        List<ResolveInfo> w = q('s', new Intent("eg.WV").setPackage(WV), SYS | META);
        eq(w.size(), 1, "first MATCH_SYSTEM_ONLY|GET_META_DATA query of a /system/ APK (implicit, package): returned");
        check(w.size() == 1 && w.get(0).serviceInfo.metaData == WVB && w.get(0).serviceInfo.applicationInfo.isSystemApp()
              && w.get(0).serviceInfo.applicationInfo.metaData == wv.mAppMetaData,
              "  ... with its meta-data and a system ApplicationInfo carrying the application meta-data");
        List<ResolveInfo> d = q('p', new Intent(null).setComponent(new ComponentName("android.sys", "android.sys.Docs")), SYS | META);
        eq(d.size(), 1, "first MATCH_SYSTEM_ONLY|GET_META_DATA query of a /system/ APK (explicit component): returned");
        check(AndroidPackageResolver.parseApk(AndroidPackageResolver.APK.get(WV)).applicationInfo.isSystemApp(),
              "parsed /system/ APK: FLAG_SYSTEM on the shared ApplicationInfo");
        check(!AndroidPackageResolver.parseApk(AndroidPackageResolver.APK.get("com.eg")).applicationInfo.isSystemApp(),
              "parsed /data/app APK: not system");
        eq(PackageParser.parses, 3, "each APK parsed once");
        eq(hex(wv.applicationInfo.flags), hex(0x8004 | ApplicationInfo.FLAG_SYSTEM), "system mark ORs FLAG_SYSTEM in, the parser's bits kept");
        // only /system/ itself: a path that merely contains "system", and /system_ext (an AOSP system partition --
        // PackagePartitions.java:68-87 -- that holds no Android APK on OH), are not marked
        pkg("com.system.foo", "/data/app/~~x/com.system.foo-1/base.apk");
        pkg("com.ext.foo", "/system_ext/app/Foo/Foo.apk");
        check(!AndroidPackageResolver.parseApk(AndroidPackageResolver.APK.get("com.system.foo")).applicationInfo.isSystemApp(),
              "/data/app APK with \"system\" in its path: not system");
        check(!AndroidPackageResolver.parseApk(AndroidPackageResolver.APK.get("com.ext.foo")).applicationInfo.isSystemApp(),
              "/system_ext APK: not marked (/system/ only)");
        ApplicationInfo mk = new ApplicationInfo();
        mk.flags = 0x40000;
        AndroidPackageResolver.markSystemPartition(mk, "/system");
        eq(hex(mk.flags), hex(0x40000), "\"/system\" without the slash: not marked");
        AndroidPackageResolver.markSystemPartition(mk, "/system/framework/x.apk");
        eq(hex(mk.flags), hex(0x40000 | ApplicationInfo.FLAG_SYSTEM), "/system/ path: FLAG_SYSTEM ORed in");
        AndroidPackageResolver.markSystemPartition(null, "/system/x.apk");
        AndroidPackageResolver.markSystemPartition(mk, null);
        check(true, "null ApplicationInfo / path: no throw");
        eq(q('s', new Intent("eg.WV").setPackage(WV), SYS | META).size(), 1, "second query: still returned");

        Object[][] kinds = {{'a', "eg.ACT", a1, ACT}, {'r', "eg.RCV", r1, RCV}, {'s', AUTH, s1, SVC}, {'p', "eg.PROV", p1, PRV}};
        for (Object[] k : kinds) {
            char kind = (Character) k[0]; String action = (String) k[1]; Bundle md = (Bundle) k[3];
            ComponentInfo parsed = kind == 's' ? ((PackageParser.Service) k[2]).info
                    : kind == 'p' ? ((PackageParser.Provider) k[2]).info : ((PackageParser.Activity) k[2]).info;
            String K = "query" + kind + " ";
            Intent i = new Intent(action).setPackage("com.eg");
            // flags 0: unchanged -- the shared parsed object, no meta-data
            int c0 = PackageParser.copies;
            ComponentInfo z = only(kind, i, 0, K + "flags 0");
            eq(z.metaData, null, K + "flags 0: metaData null (AOSP: no GET_META_DATA, no meta-data)");
            check(z == parsed, K + "flags 0: the shared parsed info, no copy (copyNeeded false)");
            eq(PackageParser.copies, c0, K + "flags 0: nothing copied");
            check(z.applicationInfo == ((PackageParser.Component<?>) k[2]).owner.applicationInfo, K + "flags 0: the package's ApplicationInfo");
            // GET_META_DATA: the component's meta-data, in a copy; the parsed object keeps none
            ComponentInfo m = only(kind, i, META, K + "GET_META_DATA");
            check(m.metaData == md, K + "GET_META_DATA: the component's meta-data (" + m.metaData + ")");
            check(m != parsed, K + "GET_META_DATA: a copy, the shared parsed info is not written");
            eq(parsed.metaData, null, K + "GET_META_DATA: the parsed info keeps no meta-data");
            check(m.applicationInfo != null && m.applicationInfo.metaData == APP, K + "GET_META_DATA: ApplicationInfo carries the application meta-data");
            eq(m.name, parsed.name, K + "GET_META_DATA: same component");
            check(m.processName != null, K + "GET_META_DATA: processName normalized");
            // the long flags of the IPackageManager query faces carry the int bits
            ComponentInfo hi = only(kind, i, (1L << 33) | META, K + "long flags");
            check(hi.metaData == md, K + "flags above 32 bits do not hide GET_META_DATA");
            // GET_SHARED_LIBRARY_FILES reaches the ApplicationInfo
            ComponentInfo l = only(kind, i, LIBS, K + "GET_SHARED_LIBRARY_FILES");
            check(l.applicationInfo != null && l.applicationInfo.sharedLibraryFiles == eg.usesLibraryFiles,
                  K + "GET_SHARED_LIBRARY_FILES: ApplicationInfo.sharedLibraryFiles filled");
            // (GET_SHARED_LIBRARY_FILES alone copies, and this PackageParser's copy keeps the component meta-data --
            // :8253 / :8355 / :8467, also in get*Info -- unlike PackageInfoUtils; not asserted either way.)
            eq(z.applicationInfo.sharedLibraryFiles, null, K + "flags 0: no shared library files");
            // explicit component: the same flags
            Intent ex = new Intent(null).setComponent(new ComponentName("com.eg", parsed.name));
            check(only(kind, ex, META, K + "explicit GET_META_DATA").metaData == md, K + "explicit component, GET_META_DATA: meta-data");
            eq(only(kind, ex, 0, K + "explicit flags 0").metaData, null, K + "explicit component, flags 0: no meta-data");
            // MATCH_SYSTEM_ONLY with an info bit on a non-system package: no ApplicationInfo for it -> no result
            // (AOSP: generateApplicationInfo null -> generate*Info null -> newResult null), never a null applicationInfo
            eq(q(kind, i, SYS | META).size(), 0, K + "MATCH_SYSTEM_ONLY|GET_META_DATA, non-system: no result");
            eq(q(kind, ex, SYS | META).size(), 0, K + "explicit, MATCH_SYSTEM_ONLY|GET_META_DATA, non-system: no result");
        }
        // a component with no meta-data under GET_META_DATA: still a result, metaData null
        ComponentInfo bare = only('s', new Intent("eg.BARE"), META, "service without meta-data");
        eq(bare.metaData, null, "service without meta-data, GET_META_DATA: metaData null");
        check(bare.applicationInfo != null && bare.applicationInfo.metaData == APP, "service without meta-data: application meta-data still there");
        // RegisteredServicesCache shape: implicit, every package, GET_META_DATA
        List<ResolveInfo> auth = q('s', new Intent(AUTH), META);
        eq(auth.size(), 1, "implicit authenticator query: one service");
        check(auth.size() == 1 && auth.get(0).serviceInfo.metaData == SVC, "implicit authenticator query: meta-data for loadXmlMetaData");
        // receiver keeps its own process; the activity without android:process gets the application's
        eq(only('r', new Intent("eg.RCV"), META, "receiver process").processName, "com.eg:push", "receiver: android:process kept");
        eq(only('a', new Intent("eg.ACT"), META, "activity process").processName, "com.eg", "activity: application process when none declared");
        eq(only('a', new Intent("eg.ACT"), 0, "activity process flags 0").processName, "com.eg", "activity flags 0: application process");
        // provider: uri permission patterns only with GET_URI_PERMISSION_PATTERNS (pre-existing AOSP behaviour, kept)
        Intent pi = new Intent("eg.URIP").setPackage("com.eg");
        eq(((ProviderInfo) only('p', pi, 0, "provider flags 0")).uriPermissionPatterns, null, "provider flags 0: no uri permission patterns");
        check(((ProviderInfo) only('p', pi, URIP, "provider URIP")).uriPermissionPatterns == p3.info.uriPermissionPatterns,
              "provider GET_URI_PERMISSION_PATTERNS: patterns kept");
        check(((ProviderInfo) only('p', pi, URIP, "provider URIP shared")) == p3.info, "provider GET_URI_PERMISSION_PATTERNS alone: the shared parsed info");
        // MATCH_SYSTEM_ONLY|GET_META_DATA over every package: the system provider only, with its meta-data
        List<ResolveInfo> sp = q('p', new Intent("eg.PROV"), SYS | META);
        eq(sp.size(), 1, "MATCH_SYSTEM_ONLY|GET_META_DATA implicit: the system package's provider only");
        check(sp.size() == 1 && sp.get(0).providerInfo.metaData == SYSB && sp.get(0).providerInfo.applicationInfo != null,
              "system provider: meta-data and ApplicationInfo");
        // enabled rule still applies before generation
        eq(q('a', new Intent("eg.OFF"), META).size(), 0, "disabled activity, GET_META_DATA: no result");
        List<ResolveInfo> off = q('a', new Intent("eg.OFF"), META | MDC);
        check(off.size() == 1 && off.get(0).activityInfo.metaData != null, "disabled activity, MATCH_DISABLED_COMPONENTS|GET_META_DATA: result with meta-data");
        // match bookkeeping unchanged
        ResolveInfo ri = q('s', new Intent(AUTH), META).get(0);
        check(ri.filter == s1.intents.get(0) && ri.match == 0x108000, "filter / match set as before");
        eq(ri.priority, 5, "priority: the matching filter's");
        ResolveInfo rx = q('s', new Intent(null).setComponent(new ComponentName("com.eg", "com.eg.Auth")), META).get(0);
        check(rx.filter == null && rx.priority == 0 && rx.match == 0, "explicit component: no filter, priority 0, match 0");
        List<ResolveInfo> tw = q('s', new Intent("eg.TWICE"), META);
        eq(tw.size(), 1, "two matching filters on one component: one ResolveInfo (AOSP: one result per component)");
        check(tw.size() >= 1 && tw.get(0).filter == s4.intents.get(0) && tw.get(0).priority == 3,
              "two matching filters: the first one's filter and priority");
        // the generation flags, as behaviour: what generate*Info receives equals the padded low int of the query
        // flags, for the filter path, the explicit path and getServiceInfo alike
        long[] fl = {0, META, LIBS, URIP, META | LIBS, SYS, MDC | META, PackageManager.MATCH_DIRECT_BOOT_AWARE | META,
                     PackageManager.MATCH_DIRECT_BOOT_UNAWARE, DB, (1L << 33) | META, (1L << 40) | SYS | META, 1L << 32};
        ComponentName cn = new ComponentName("com.eg", "com.eg.Auth");
        for (long F : fl) {
            String W = want(F), L = "flags 0x" + Long.toHexString(F);
            PackageParser.lastFlags = -1; q('s', new Intent(AUTH).setPackage("com.eg"), F);
            eq(hex(PackageParser.lastFlags), W, L + ": filter path generates with the padded flags");
            PackageParser.lastFlags = -1; q('s', new Intent(null).setComponent(cn), F);
            eq(hex(PackageParser.lastFlags), W, L + ": explicit path generates with the padded flags");
            PackageParser.lastFlags = -1; AndroidPackageResolver.getServiceInfo(cn, (int) F);
            eq(hex(PackageParser.lastFlags), W, L + ": getServiceInfo generates with the same flags");
            PackageParser.lastFlags = -1; q('s', new Intent("eg.WV").setPackage(WV), F);
            eq(hex(PackageParser.lastFlags), W, L + ": system package, filter path");
        }
        for (char kind : new char[] {'a', 'r', 'p'}) {
            String action = kind == 'a' ? "eg.ACT" : kind == 'r' ? "eg.RCV" : "eg.PROV";
            for (long F : new long[] {0, (1L << 33) | META}) {
                PackageParser.lastFlags = -1; q(kind, new Intent(action).setPackage("com.eg"), F);
                eq(hex(PackageParser.lastFlags), want(F), "query" + kind + " flags 0x" + Long.toHexString(F) + ": padded low int");
            }
        }
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

# PackageManagerAdapter's four query faces hand the caller's flags to the resolver.
ADAPTER_CALLS = [
    'AndroidPackageResolver.queryActivities(intent, resolvedType, flags, route)',
    'AndroidPackageResolver.queryReceivers(arg0, arg1, arg2, route)',
    'AndroidPackageResolver.queryServices(arg0, arg1, arg2, route)',
    'AndroidPackageResolver.queryProviders(arg0, arg1, arg2, route)',
]


def audit(root):
    out = []
    ad = (root / ADAPTER).read_text()
    for c in ADAPTER_CALLS:
        if ad.count(c) != 1:
            out.append('FAIL adapter: %s (found %d)' % (c, ad.count(c)))
    rs = (root / RESOLVER).read_text()
    # (the generation flags -- padding, long -> int -- are checked as behaviour by the driver)
    if 'GEN_FLAGS' in rs:
        out.append('FAIL resolver: GEN_FLAGS (fixed generation flags) is back')
    return out


def aosp_pin():
    for base in AOSP_BASES:
        p = base / AOSP_PP
        if p.exists():
            s = p.read_text(errors='replace')
            return ['FAIL AOSP anchor not in %s: %s' % (p, a[:70]) for a in AOSP_ANCHORS if not re.search(a, s)], True
    return [], False


def run(root):
    try:
        fails = audit(root)
        rs = (root / RESOLVER).read_text()
        body = '\n\n'.join(cut(rs, s) for s in SLICES)
    except ValueError as e:
        return ['FAIL slice: %s' % e], 0
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        files = []
        for rel, text in STUBS.items():
            (td / rel).parent.mkdir(parents=True, exist_ok=True)
            (td / rel).write_text(text)
            files.append(td / rel)
        pk = td / 'adapter/packagemanager'
        pk.mkdir(parents=True, exist_ok=True)
        shutil.copy(root / POLICY, pk / 'ComponentEnabledPolicy.java')
        # implicitCandidates leaves framework-res out of implicit lookups (R-ADP-062): its path constant
        fw = re.search(r'    public static final String FRAMEWORK_RES = "[^"]+";\n', rs).group(0)
        (pk / 'AndroidPackageResolver.java').write_text(HARNESS_HEAD + '\n' + fw + '\n' + body + '\n}\n')
        (pk / 'ResolverQueryFlagsTest.java').write_text(DRIVER)
        files += [pk / 'ComponentEnabledPolicy.java', pk / 'AndroidPackageResolver.java', pk / 'ResolverQueryFlagsTest.java']
        r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'cls')] + [str(f) for f in files],
                           capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.packagemanager.ResolverQueryFlagsTest'],
                           capture_output=True, text=True, timeout=120)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return fails, (int(m.group(1)) if m else 0)


MUTATIONS = [
    ('activity info generated with flags 0', RESOLVER, 'act, f, FrameworkPackageUserState.DEFAULT, 0);', 'act, 0, FrameworkPackageUserState.DEFAULT, 0);'),
    ('service info generated with flags 0', RESOLVER, 'svc, f, FrameworkPackageUserState.DEFAULT, 0);', 'svc, 0, FrameworkPackageUserState.DEFAULT, 0);'),
    ('provider info generated with flags 0', RESOLVER, 'prov, f, FrameworkPackageUserState.DEFAULT, 0);', 'prov, 0, FrameworkPackageUserState.DEFAULT, 0);'),
    ('explicit component: flags dropped', RESOLVER, 'buildResolveInfo(act, svc, prov, null, 0, flags, route);', 'buildResolveInfo(act, svc, prov, null, 0, 0, route);'),
    ('filter match: flags dropped', RESOLVER, 'buildResolveInfo(act, svc, prov, f, match, flags, route);', 'buildResolveInfo(act, svc, prov, f, match, 0, route);'),
    ('GET_META_DATA always (flags 0 changed)', RESOLVER, 'int f = adjustFlags((int) flags);', 'int f = adjustFlags((int) flags | PackageManager.GET_META_DATA);'),
    # (the DIRECT_BOOT padding changes nothing generate*Info computes for state DEFAULT -- isMatch looks at
    # MATCH_SYSTEM_ONLY only -- so the padding and long -> int mutants are caught by the flags the stand-in records.)
    ('not padded as get*Info', RESOLVER, 'int f = adjustFlags((int) flags);', 'int f = (int) flags;'),
    ('long flags truncated to the low byte', RESOLVER, 'int f = adjustFlags((int) flags);', 'int f = adjustFlags((int) (flags & 0x7f));'),
    ('long flags truncated to the low 16 bits', RESOLVER, 'int f = adjustFlags((int) flags);', 'int f = adjustFlags((int) (flags & 0xffff));'),
    ('long flags: high bits folded in', RESOLVER, 'int f = adjustFlags((int) flags);', 'int f = adjustFlags((int) (flags | (flags >>> 32)));'),
    ('getServiceInfo not padded', RESOLVER, 'int f = adjustFlags(flags);\n            String cls = cn.getClassName();\n            for (PackageParser.Service s',
     'int f = flags;\n            String cls = cn.getClassName();\n            for (PackageParser.Service s'),
    ('one result per component: break removed', RESOLVER, '                break;  // one ResolveInfo per component (AOSP semantics)\n', ''),
    ('priority not set', RESOLVER, 'ri.priority = filter.getPriority();', 'ri.priority = 0;'),
    ('priority from the match value', RESOLVER, 'ri.priority = filter.getPriority();', 'ri.priority = match >> 16;'),
    ('R-ADP-056: no system mark at parse time', RESOLVER, '                markSystemPartition(parsed.applicationInfo, apkPath);\n', ''),
    ('R-ADP-056: system mark sets nothing', RESOLVER, 'ai.flags |= ApplicationInfo.FLAG_SYSTEM;', 'ai.flags |= 0;'),
    ('R-ADP-056: any path containing "system"', RESOLVER, 'apk.startsWith("/system/");', 'apk.contains("system");'),
    ('R-ADP-056: /system without the trailing slash', RESOLVER, 'apk.startsWith("/system/");', 'apk.startsWith("/system");'),
    ('R-ADP-056: flags overwritten, not ORed', RESOLVER, 'ai.flags |= ApplicationInfo.FLAG_SYSTEM;', 'ai.flags = ApplicationInfo.FLAG_SYSTEM;'),
    ('R-ADP-056: every APK marked system', RESOLVER, 'if (ai != null && isSystemPartition(apk)) {', 'if (ai != null && apk != null) {'),
    ('no ApplicationInfo still a result', RESOLVER, '        if (ci == null || ci.applicationInfo == null) return null;\n',
     '        if (ci == null) return null;\n'),
    ('explicit: null result added', RESOLVER,
     'ResolveInfo ri = buildResolveInfo(act, svc, prov, null, 0, flags, route);\n                if (ri != null) out.add(ri);',
     'out.add(buildResolveInfo(act, svc, prov, null, 0, flags, route));'),
    ('filter match: null result added', RESOLVER,
     'ResolveInfo ri = buildResolveInfo(act, svc, prov, f, match, flags, route);\n                if (ri != null) out.add(ri);',
     'out.add(buildResolveInfo(act, svc, prov, f, match, flags, route));'),
    ('generated info not normalized', RESOLVER, '        try {\n            normalize(ci, route);\n            if (route.d2() && (flags & PackageManager.MATCH_SYSTEM_ONLY) != 0', '        try {\n            if (route.d2() && (flags & PackageManager.MATCH_SYSTEM_ONLY) != 0'),
    ('adapter: queryIntentServices drops the flags', ADAPTER, 'AndroidPackageResolver.queryServices(arg0, arg1, arg2, route)',
     'AndroidPackageResolver.queryServices(arg0, arg1, 0, route)'),
    ('adapter: queryIntentActivities drops the flags', ADAPTER, 'AndroidPackageResolver.queryActivities(intent, resolvedType, flags, route)',
     'AndroidPackageResolver.queryActivities(intent, resolvedType, 0, route)'),
    ('adapter: queryIntentReceivers drops the flags', ADAPTER, 'AndroidPackageResolver.queryReceivers(arg0, arg1, arg2, route)',
     'AndroidPackageResolver.queryReceivers(arg0, arg1, 0, route)'),
    ('adapter: queryIntentContentProviders drops the flags', ADAPTER, 'AndroidPackageResolver.queryProviders(arg0, arg1, arg2, route)',
     'AndroidPackageResolver.queryProviders(arg0, arg1, 0, route)'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_resolver_query_flags_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    pin, pinned = aosp_pin()
    fails, passed = run(ROOT)
    fails = pin + fails
    for f in fails:
        print(f)
    checks = len(ADAPTER_CALLS) + 1 + (len(AOSP_ANCHORS) if pinned else 0)
    bad = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL resolver', 'FAIL AOSP')))
    print('AOSP transcription anchors: %s' % ('checked (%d)' % len(AOSP_ANCHORS) if pinned else 'skipped (no AOSP checkout)'))
    print('passed=%d failed=%d' % (passed + checks - bad, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (RESOLVER, POLICY, ADAPTER):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d survived' % survived)
        fails = fails + ['survivor'] * survived
    print('host_resolver_query_flags_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
