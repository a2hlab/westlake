#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of #131 part B in adapter.packagemanager.AndroidPackageResolver: in-process isolated-split classloading
for App Bundles whose base declares android:isolatedSplits="true" (e.g. GMS core).

WHY B EXISTS
#131's installer puts the feature/config splits beside base.apk as split_<name>.apk.  AOSP's LoadedApk builds the per-split isolated classloader DAG only when ApplicationInfo carries
splitDependencies, PRIVATE_FLAG_ISOLATED_SPLIT_LOADING (=1<<15; the base parse already sets it) and a
splitClassLoaderNames array aligned to splitNames (LoadedApk indexes it at splitIdx - 1).  applyIsolatedSplits fills
them with AOSP's own cluster parser and dependency builder over the install dir, once per dir.

WHAT THIS TEST PROVES (host, no device)
AndroidPackageResolver needs the real framework, so - like host_resolver_query_flags_test.py - this test cuts the B
code out of the source and compiles it against small stand-ins:
  * from AndroidPackageResolver: IsolatedSplits, IsolatedSplitsFailure, applyIsolatedSplits, deriveIsolatedSplits,
    readSplitClassLoaderName, applyDevicePaths' split-attach block (the call site), normalize(ComponentInfo),
    queryActivities, collectComponentMatch and buildResolveInfo (the intent-query boundary);
  * android.content.pm.split.SplitDependencyLoader.createDependenciesFromPackage / append / IllegalDependencyException
    are a VERBATIM transcription of AOSP 17 SplitDependencyLoader.java:143-250, anchor-checked against the real
    checkout when present;
  * ApkLiteParseUtils.parseClusterPackageLite is a fixture parser (per install dir: the PackageLite AOSP would compose,
    with splitNames SORTED as SplitNameComparator leaves them, or an error); ApkAssets/XmlResourceParser serve each
    split's <application android:classLoader>; ClassLoaderFactory.isValidClassLoaderName is AOSP 17's rule.
Cases:
  1. GMS-shaped isolated set: the DAG is exactly AOSP's; names/paths come FROM the parsed lite; splitClassLoaderNames
     has one (null) entry per split; returns true;
  2. a base that is not isolated (Play Store shape): returns false with NO cluster parse, writes nothing;
  3-4. an isolated base whose splits cannot be wired fails CLOSED with IsolatedSplitsFailure [B][FAIL-CLOSED] and
     writes nothing: invalid graph, cluster parse error, a base-only cluster, a cluster that is not isolated;
  5-7. the call site: an isolated package keeps B's arrays (non-canonical file names, so paths cannot be rebuilt from
     names) and is not also given the non-isolated attach; a non-isolated one gets DevicePaths' arrays unchanged; an
     isolated failure leaves the info unwired; a wired isolated info is rewritten from the cache (no second cluster
     parse), a wired non-isolated one is left alone, and a second info of the same dir comes from the cache;
  8. declared split class loaders: kept at their index (not read from uses-sdk, a nested <application> or meta-data);
     an invalid one fails closed;
  9. a torn copy (splitSourceDirs without the rest) is completed; a failure is not cached; an install updated in
     place is derived again after invalidate; a lookup of the same ApplicationInfo waits while another is wiring it
     and then sees it complete, and that derivation, straddling an invalidate, is not cached;
  10. the intent-query boundary: queryActivities drops a candidate whose isolated package cannot be wired, keeps the
     other match, logs it, and throws nothing;
  11. the A<->B contract (A-B-INTERFACE-SPEC v1 s1): 11 isolated sets from part A's host_apk_set_test.py, label and A's
     expected result anchor-checked there; A accepts -> B accepts; A refuses for a graph reason -> B fails closed; the
     one set A refuses that AOSP's loader accepts is listed as A-stricter.

--selftest-mutations applies MUTATIONS one at a time; each must make this test FAIL.

JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21 (~/aosp, ~/aosp or
~/aosp), else PATH (exit 3 when javac does not run).
Run: python3 tool/tests/host_isolated_splits_test.py [--selftest-mutations]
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

AOSP_BASES = [Path(os.environ['AOSP_ROOT'])] if os.environ.get('AOSP_ROOT') else []
AOSP_BASES += [Path.home() / 'aosp', Path.home() / 'aosp',
               Path('~/aosp')]
AOSP_SPLIT_LOADER = 'frameworks/base/core/java/android/content/pm/split/SplitDependencyLoader.java'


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


def cut(src, sig):
    """Cut a member out of the source by brace-matching (same convention as host_resolver_query_flags_test)."""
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


# The members cut out of AndroidPackageResolver (each slice name -> its signature line).
SLICES = {
    "required": "private static boolean hasRequiredSplitTypes(android.content.pm.parsing.PackageLite lite)",
    "requiredTypes": "private static boolean hasRequiredSplitTypes(PackageLite lite, ApkLite base)",

    'holder': 'private static final class IsolatedSplits {',
    'failure': 'static final class IsolatedSplitsFailure extends IllegalStateException {',
    'apply': 'private static boolean applyIsolatedSplits(ApplicationInfo ai, boolean fresh)',
    'cachefor': 'private static IsolatedSplits isolatedSplitsFor(String dir)',
    'invalidate': 'static void invalidateIsolatedSplits(String apkDir)',
    'derive': 'private static IsolatedSplits deriveIsolatedSplits(File dir)',
    'loader': 'private static String readSplitClassLoaderName(String apkPath)',
    'componentProcess': 'private static void applyComponentProcess(android.content.pm.ComponentInfo ci)',
    'normalize': 'private static void normalize(android.content.pm.ComponentInfo ci, PackageManagerAdapter.PackageReadRoute route)',
    'query': 'public static List<ResolveInfo> queryActivities(Intent intent, String resolvedType, long flags)',
    'queryRouted': 'static List<ResolveInfo> queryActivities(Intent intent, String resolvedType, long flags,',
    'collect': 'private static <II extends IntentFilter> void collectComponentMatch(',
    'build': 'private static ResolveInfo buildResolveInfo(',
}
BLOCK_HEAD = 'if (d.splitNames != null) {'


def cut_block(src):
    """applyDevicePaths' split-attach block (the call site of applyIsolatedSplits), by brace-matching."""
    i = src.find(BLOCK_HEAD)
    if i < 0 or src.find(BLOCK_HEAD, i + 1) >= 0:
        raise ValueError('call-site block found %d times' % src.count(BLOCK_HEAD))
    j = src.index('{', i)
    depth = 0
    for k in range(j, len(src)):
        depth += {'{': 1, '}': -1}.get(src[k], 0)
        if depth == 0:
            return src[i:k + 1]
    raise ValueError('call-site block: unbalanced')


# ----------------------------------------------------------------------------
# Stand-in sources.  Minimal, but faithful to the API the cut code touches.
# ----------------------------------------------------------------------------

STANDINS = {}

STANDINS['android/util/SparseArray.java'] = r'''
package android.util;
import java.util.TreeMap;
// Stand-in: key-sorted int->T map, the subset of android.util.SparseArray that
// createDependenciesFromPackage and the test driver use (put/get/size/keyAt).
public final class SparseArray<T> {
    private final TreeMap<Integer, T> m = new TreeMap<>();
    public void put(int k, T v) { m.put(k, v); }
    public T get(int k) { return m.get(k); }
    public int size() { return m.size(); }
    public int keyAt(int i) { int n = 0; for (int k : m.keySet()) { if (n++ == i) return k; } throw new IndexOutOfBoundsException(); }
    public String toString() { return m.toString(); }
}
'''

STANDINS['android/content/pm/ApplicationInfo.java'] = r'''
package android.content.pm;
import android.util.SparseArray;
// Stand-in: the fields the cut code reads or writes.
public class ApplicationInfo {
    public static final int FLAG_SYSTEM = 1;
    public static final int PRIVATE_FLAG_ISOLATED_SPLIT_LOADING = 1 << 15;
    public int flags;
    public String packageName;
    public String sourceDir;
    public String publicSourceDir;
    public String processName;
    public boolean enabled = true;
    public String[] splitNames;
    public String[] splitSourceDirs;
    public String[] splitPublicSourceDirs;
    public String[] splitClassLoaderNames;
    public SparseArray<int[]> splitDependencies;
    public int privateFlags;
    public ApplicationInfo() {}
    public ApplicationInfo(ApplicationInfo o) {
        flags = o.flags; packageName = o.packageName; sourceDir = o.sourceDir; publicSourceDir = o.publicSourceDir;
        processName = o.processName; enabled = o.enabled; splitNames = o.splitNames; splitSourceDirs = o.splitSourceDirs;
        splitPublicSourceDirs = o.splitPublicSourceDirs; splitClassLoaderNames = o.splitClassLoaderNames;
        splitDependencies = o.splitDependencies; privateFlags = o.privateFlags;
    }
}
'''

STANDINS['android/content/pm/ComponentInfo.java'] = r'''
package android.content.pm;
public class ComponentInfo {
    public ApplicationInfo applicationInfo; public String packageName; public String name; public String processName; public String splitName; public boolean enabled = true;
    public ComponentInfo() {}
    public ComponentInfo(ComponentInfo o) { applicationInfo = o.applicationInfo; packageName = o.packageName; name = o.name; processName = o.processName; splitName = o.splitName; enabled = o.enabled; }
}
'''
STANDINS['android/content/pm/ActivityInfo.java'] = 'package android.content.pm;\npublic class ActivityInfo extends ComponentInfo { public String targetActivity; public ActivityInfo() {} public ActivityInfo(ActivityInfo o) { super(o); targetActivity = o.targetActivity; } }\n'
STANDINS['android/content/pm/ServiceInfo.java'] = 'package android.content.pm;\npublic class ServiceInfo extends ComponentInfo { public ServiceInfo() {} public ServiceInfo(ServiceInfo o) { super(o); } }\n'
STANDINS['android/content/pm/ProviderInfo.java'] = 'package android.content.pm;\npublic class ProviderInfo extends ComponentInfo { public boolean directBootAware; public ProviderInfo() {} public ProviderInfo(ProviderInfo o) { super(o); directBootAware = o.directBootAware; } }\n'
STANDINS['android/content/pm/PackageManager.java'] = 'package android.content.pm;\npublic class PackageManager { public static final int MATCH_SYSTEM_ONLY = 0x00100000; }\n'
STANDINS['android/content/pm/ResolveInfo.java'] = r'''
package android.content.pm;
import android.content.IntentFilter;
public class ResolveInfo { public ActivityInfo activityInfo; public ServiceInfo serviceInfo; public ProviderInfo providerInfo; public IntentFilter filter; public int match; public int priority; public boolean isDefault; }
'''
STANDINS['android/content/pm/pkg/FrameworkPackageUserState.java'] = r'''
package android.content.pm.pkg;
public final class FrameworkPackageUserState { public static final FrameworkPackageUserState DEFAULT = new FrameworkPackageUserState(); }
'''
# Stand-in: the parsed-package shapes the query path walks.  generate*Info hands out a new ComponentInfo whose
# applicationInfo is the package's SHARED one (PackageParser returns the shared object when no copy is needed).
STANDINS['android/content/pm/PackageParser.java'] = r'''
package android.content.pm;
import android.content.IntentFilter;
import android.content.pm.pkg.FrameworkPackageUserState;
import java.util.ArrayList;
public class PackageParser {
    public static class Package {
        public String[] splitNames;
        public ArrayList<Activity> activities = new ArrayList<>();
        public ArrayList<Activity> receivers = new ArrayList<>();
        public ArrayList<Service> services = new ArrayList<>();
        public ArrayList<Provider> providers = new ArrayList<>();
    }
    public static class Activity { public Package owner; public ActivityInfo info; public String className; public ArrayList<IntentFilter> intents = new ArrayList<>(); }
    public static class Service { public Package owner; public ServiceInfo info; public String className; public ArrayList<IntentFilter> intents = new ArrayList<>(); }
    public static class Provider { public Package owner; public ProviderInfo info; public String className; public ArrayList<IntentFilter> intents = new ArrayList<>(); }
    static <T extends ComponentInfo> T fill(T out, ComponentInfo in) {
        out.applicationInfo = in.applicationInfo; out.packageName = in.packageName; out.name = in.name; return out;
    }
    public static ActivityInfo generateActivityInfo(Activity a, int f, FrameworkPackageUserState s, int u) { return fill(new ActivityInfo(), a.info); }
    public static ServiceInfo generateServiceInfo(Service a, int f, FrameworkPackageUserState s, int u) { return fill(new ServiceInfo(), a.info); }
    public static ProviderInfo generateProviderInfo(Provider a, int f, FrameworkPackageUserState s, int u) { return fill(new ProviderInfo(), a.info); }
}
'''
STANDINS['android/content/ComponentName.java'] = r'''
package android.content;
public final class ComponentName { private final String cls; public ComponentName(String pkg, String cls) { this.cls = cls; } public String getClassName() { return cls; } }
'''
STANDINS['android/content/Intent.java'] = r'''
package android.content;
public class Intent { public static final String CATEGORY_DEFAULT = "android.intent.category.DEFAULT"; public String action; public ComponentName component; public ComponentName getComponent() { return component; } }
'''
STANDINS['android/content/IntentFilter.java'] = r'''
package android.content;
public class IntentFilter { public String action; public int getPriority() { return 0; } public boolean hasCategory(String c) { return false; } }
'''

STANDINS['android/content/pm/parsing/ApkLite.java'] = r'''
package android.content.pm.parsing;
public class ApkLite {
    public boolean splitRequired;
    public java.util.Set<String> providedTypes;
    public boolean isSplitRequired() { return splitRequired; }
    public java.util.Set<String> getSplitTypes() { return providedTypes; }
}
'''

STANDINS['android/content/pm/parsing/PackageLite.java'] = r'''
package android.content.pm.parsing;
// Stand-in: the getters createDependenciesFromPackage and deriveIsolatedSplits read.  splitNames MUST be sorted,
// exactly as AOSP's SplitNameComparator leaves them (createDependenciesFromPackage binary-searches it).
public final class PackageLite {
    private final String packageName;
    private final boolean isolatedSplits;
    private final String[] splitNames;
    private final String[] splitApkPaths;
    private final boolean[] isFeatureSplits;
    private final String[] usesSplitNames;
    private final String[] configForSplit;
    public PackageLite(String packageName, boolean isolatedSplits, String[] splitNames, String[] splitApkPaths,
                       boolean[] isFeatureSplits, String[] usesSplitNames, String[] configForSplit) {
        this.packageName = packageName; this.isolatedSplits = isolatedSplits;
        this.splitNames = splitNames; this.splitApkPaths = splitApkPaths;
        this.isFeatureSplits = isFeatureSplits; this.usesSplitNames = usesSplitNames;
        this.configForSplit = configForSplit;
    }
    public String getPackageName() { return packageName; }
    public boolean splitRequired;
    public String basePath;
    public java.util.Set<String> baseRequiredTypes;
    public java.util.Set<String>[] requiredTypes, providedTypes;
    public boolean isSplitRequired() { return splitRequired; }
    public String getBaseApkPath() { return basePath; }
    public java.util.Set<String> getBaseRequiredSplitTypes() { return baseRequiredTypes; }
    public java.util.Set<String>[] getRequiredSplitTypes() { return requiredTypes; }
    public java.util.Set<String>[] getSplitTypes() { return providedTypes; }
    public boolean isIsolatedSplits() { return isolatedSplits; }
    public String[] getSplitNames() { return splitNames; }
    public String[] getSplitApkPaths() { return splitApkPaths; }
    public boolean[] getIsFeatureSplits() { return isFeatureSplits; }
    public String[] getUsesSplitNames() { return usesSplitNames; }
    public String[] getConfigForSplit() { return configForSplit; }
}
'''

STANDINS['android/content/pm/parsing/result/ParseInput.java'] = r'''
package android.content.pm.parsing.result;
public interface ParseInput { }
'''

STANDINS['android/content/pm/parsing/result/ParseResult.java'] = r'''
package android.content.pm.parsing.result;
// Stand-in: the success/error holder, subset used by deriveIsolatedSplits.
public final class ParseResult<T> {
    private final boolean error; private final int code; private final T result;
    private ParseResult(boolean error, int code, T result) { this.error = error; this.code = code; this.result = result; }
    public static <T> ParseResult<T> success(T r) { return new ParseResult<>(false, 0, r); }
    public static <T> ParseResult<T> error(int code) { return new ParseResult<>(true, code, null); }
    public boolean isError() { return error; }
    public int getErrorCode() { return code; }
    public T getResult() { return result; }
}
'''

STANDINS['android/content/pm/parsing/result/ParseTypeImpl.java'] = r'''
package android.content.pm.parsing.result;
public final class ParseTypeImpl implements ParseInput {
    public static ParseTypeImpl forParsingWithoutPlatformCompat() { return new ParseTypeImpl(); }
}
'''

# Fixture parser: per install-dir path, the lite AOSP would compose, or an error.  CALLS counts parses; a dir in
# BLOCK_FIRST makes the FIRST parse of it read its fixture, then wait on RELEASE (signalling ENTERED): used once, for
# the concurrency case and the invalidate-during-derivation case together (one latch pair).
STANDINS['android/content/pm/parsing/ApkLiteParseUtils.java'] = r'''
package android.content.pm.parsing;
import android.content.pm.parsing.result.ParseInput;
import android.content.pm.parsing.result.ParseResult;
import java.io.File;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicInteger;
public final class ApkLiteParseUtils {
    public static final Map<String, ApkLite> BASES = new ConcurrentHashMap<>();
    public static ParseResult<ApkLite> parseApkLite(ParseInput input, File path, int flags) {
        ApkLite value = BASES.get(path.getPath());
        return value == null ? ParseResult.error(-999) : ParseResult.success(value);
    }
    public static final Map<String, PackageLite> FIXTURES = new ConcurrentHashMap<>();
    public static final Map<String, Integer> ERRORS = new ConcurrentHashMap<>();
    public static final AtomicInteger CALLS = new AtomicInteger();
    public static final Set<String> BLOCK_FIRST = ConcurrentHashMap.newKeySet();
    public static final CountDownLatch ENTERED = new CountDownLatch(1);
    public static final CountDownLatch RELEASE = new CountDownLatch(1);
    public static ParseResult<PackageLite> parseClusterPackageLite(ParseInput input, File packageDir, int flags) {
        CALLS.incrementAndGet();
        String key = packageDir.getPath();
        Integer err = ERRORS.get(key);
        PackageLite lite = FIXTURES.get(key);   // read before any block: a blocked parse has read the old install
        if (BLOCK_FIRST.remove(key)) {
            ENTERED.countDown();
            try { RELEASE.await(); } catch (InterruptedException e) { throw new RuntimeException(e); }
        }
        if (err != null) return ParseResult.error(err);
        if (lite == null) return ParseResult.error(-999);
        return ParseResult.success(lite);
    }
}
'''

STANDINS['org/xmlpull/v1/XmlPullParser.java'] = r'''
package org.xmlpull.v1;
public interface XmlPullParser { int END_DOCUMENT = 1; int START_TAG = 2; int END_TAG = 3; }
'''
STANDINS['android/content/res/XmlResourceParser.java'] = r'''
package android.content.res;
// Stand-in: the XmlPullParser calls readSplitClassLoaderName makes, over a fixed event list.
public interface XmlResourceParser extends AutoCloseable {
    int next() throws Exception;
    int getDepth();
    String getName();
    String getAttributeValue(String namespace, String name);
    void close();
}
'''
# Each split's manifest: <manifest> (depth 1) > <uses-sdk/>, <queries><application/></queries> (a nested element named
# application, depth 3) and <application> (depth 2), the last carrying android:classLoader when CLASS_LOADERS names one
# for that path; uses-sdk, the nested application and a <meta-data> inside the application also carry a classLoader
# attribute, none of which may be read as the application's.
STANDINS['android/content/res/ApkAssets.java'] = r'''
package android.content.res;
import java.io.IOException;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
public final class ApkAssets {
    public static final Map<String, String> CLASS_LOADERS = new ConcurrentHashMap<>();
    private final String path;
    private ApkAssets(String path) { this.path = path; }
    public static ApkAssets loadFromPath(String path) throws IOException { return new ApkAssets(path); }
    public void close() { }
    public XmlResourceParser openXml(String fileName) throws IOException {
        if (!"AndroidManifest.xml".equals(fileName)) throw new IOException(fileName);
        final String loader = CLASS_LOADERS.get(path);
        return new XmlResourceParser() {
            // manifest(1) > uses-sdk(2), queries(2) > application(3), application(2) > meta-data(3); END_DOCUMENT
            final int[] types = {2, 2, 3, 2, 2, 3, 3, 2, 2, 3, 3, 3, 1};
            final int[] depths = {1, 2, 2, 2, 3, 3, 2, 2, 3, 3, 2, 1, 0};
            final String[] names = {"manifest", "uses-sdk", "uses-sdk", "queries", "application", "application", "queries",
                    "application", "meta-data", "meta-data", "application", "manifest", null};
            int i = -1;
            public int next() { return types[++i]; }
            public int getDepth() { return depths[i]; }
            public String getName() { return names[i]; }
            public String getAttributeValue(String ns, String n) {
                if (!"http://schemas.android.com/apk/res/android".equals(ns) || !"classLoader".equals(n)) return null;
                if ("application".equals(names[i]) && depths[i] == 2) return loader;
                if ("application".equals(names[i])) return "dalvik.system.PathClassLoader";
                if ("meta-data".equals(names[i]) || "uses-sdk".equals(names[i])) return "dalvik.system.DexClassLoader";
                return null;
            }
            public void close() { }
        };
    }
}
'''

# AOSP 17 ClassLoaderFactory.isValidClassLoaderName (frameworks/base/core/java/com/android/internal/os/
# ClassLoaderFactory.java:55-76): PathClassLoader, DexClassLoader or DelegateLastClassLoader; null is not valid.
STANDINS['com/android/internal/os/ClassLoaderFactory.java'] = r'''
package com.android.internal.os;
public final class ClassLoaderFactory {
    public static boolean isValidClassLoaderName(String name) {
        return name != null && ("dalvik.system.PathClassLoader".equals(name) || "dalvik.system.DexClassLoader".equals(name)
                || "dalvik.system.DelegateLastClassLoader".equals(name));
    }
}
'''

STANDINS['adapter/core/AdapterLog.java'] = r'''
package adapter.core;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
public final class AdapterLog {
    public static final List<String> WARN = new CopyOnWriteArrayList<>();
    public static final List<String> INFO = new CopyOnWriteArrayList<>();
    public static final List<String> ERROR = new CopyOnWriteArrayList<>();
    public static void w(String tag, String m) { WARN.add(m); }
    public static void i(String tag, String m) { INFO.add(m); }
    public static void e(String tag, String m) { ERROR.add(m); }
}
'''


# Verbatim transcription of AOSP 17 SplitDependencyLoader.java:143-250 (append + createDependenciesFromPackage +
# IllegalDependencyException).  Anchor-checked against the real checkout when present.
AOSP_METHODS = r'''
    private static int[] append(int[] src, int elem) {
        if (src == null) {
            return new int[] { elem };
        }
        int[] dst = Arrays.copyOf(src, src.length + 1);
        dst[src.length] = elem;
        return dst;
    }

    /**
     * Build the split dependency tree by the given package
     */
    public static @NonNull SparseArray<int[]> createDependenciesFromPackage(PackageLite pkg)
            throws IllegalDependencyException {
        final SparseArray<int[]> splitDependencies = new SparseArray<>();

        // The base depends on nothing.
        splitDependencies.put(0, new int[] {-1});

        // First write out the <uses-split> dependencies.
        for (int splitIdx = 0; splitIdx < pkg.getSplitNames().length; splitIdx++) {
            if (!pkg.getIsFeatureSplits()[splitIdx]) {
                continue;
            }
            final int targetIdx;
            final String splitDependency = pkg.getUsesSplitNames()[splitIdx];
            if (splitDependency != null) {
                final int depIdx = Arrays.binarySearch(pkg.getSplitNames(), splitDependency);
                if (depIdx < 0) {
                    throw new IllegalDependencyException("Split '" + pkg.getSplitNames()[splitIdx]
                            + "' requires split '" + splitDependency + "', which is missing.");
                }
                targetIdx = depIdx + 1;
            } else {
                targetIdx = 0;
            }
            splitDependencies.put(splitIdx + 1, new int[] {targetIdx});
        }

        // Write out the configForSplit reverse-dependencies.
        for (int splitIdx = 0, size = pkg.getSplitNames().length; splitIdx < size; splitIdx++) {
            if (pkg.getIsFeatureSplits()[splitIdx]) {
                continue;
            }
            final int targetSplitIdx;
            final String configForSplit = pkg.getConfigForSplit()[splitIdx];
            if (configForSplit != null) {
                final int depIdx = Arrays.binarySearch(pkg.getSplitNames(), configForSplit);
                if (depIdx < 0) {
                    throw new IllegalDependencyException("Split '" + pkg.getSplitNames()[splitIdx]
                            + "' targets split '" + configForSplit + "', which is missing.");
                }
                if (!pkg.getIsFeatureSplits()[depIdx]) {
                    throw new IllegalDependencyException("Split '" + pkg.getSplitNames()[splitIdx]
                            + "' declares itself as configuration split for a non-feature split '"
                            + pkg.getSplitNames()[depIdx] + "'");
                }
                targetSplitIdx = depIdx + 1;
            } else {
                targetSplitIdx = 0;
            }
            splitDependencies.put(targetSplitIdx,
                    append(splitDependencies.get(targetSplitIdx), splitIdx + 1));
        }

        // Verify that there are no cycles.
        final BitSet bitset = new BitSet();
        for (int i = 0, size = splitDependencies.size(); i < size; i++) {
            int splitIdx = splitDependencies.keyAt(i);
            bitset.clear();
            while (splitIdx != -1) {
                if (bitset.get(splitIdx)) {
                    throw new IllegalDependencyException("Cycle detected in split dependencies.");
                }
                bitset.set(splitIdx);
                final int[] deps = splitDependencies.get(splitIdx);
                splitIdx = deps != null ? deps[0] : -1;
            }
        }
        return splitDependencies;
    }

    public static class IllegalDependencyException extends Exception {
        IllegalDependencyException(String message) { super(message); }
    }
'''

SPLIT_LOADER_STANDIN = r'''
package android.content.pm.split;
import android.content.pm.parsing.PackageLite;
import android.util.SparseArray;
import java.util.Arrays;
import java.util.BitSet;
// @NonNull is dropped to a no-op marker to avoid pulling android.annotation.
@interface NonNull { }
public abstract class SplitDependencyLoader {
%s
}
''' % AOSP_METHODS




def harness(sl):
    """The resolver subset: TAG, the DEBUG flag, the cache, the cut B members and query boundary, the call-site block
    as attach(ai, d), and stand-ins for the non-B helpers they call (applyDevicePaths runs only the split block)."""
    return (
        'package adapter.packagemanager;\n'
        'import android.content.Intent;\n'
        'import android.content.IntentFilter;\n'
        'import android.content.pm.*;\n'
        'import android.content.pm.parsing.ApkLite;\n'
        'import android.content.pm.parsing.PackageLite;\n'
        'import android.content.pm.pkg.FrameworkPackageUserState;\n'
        'import adapter.core.AdapterLog;\n'
        'import java.io.File;\n'
        'import java.util.ArrayList;\n'
        'import java.util.HashSet;\n'
        'import java.util.Set;\n'
        'import android.content.pm.parsing.result.ParseTypeImpl;\n'
        'import java.util.List;\n'
        'import java.util.Map;\n'
        'import java.util.concurrent.ConcurrentHashMap;\n'
        'public final class HostResolver {\n'
        '    private static final String TAG = "OH_PkgResolver";\n'
        '    private static final boolean DEBUG_ISOLATED_SPLITS = false;\n'
        '    static final ConcurrentHashMap<String, IsolatedSplits> sIsolatedSplits = new ConcurrentHashMap<>();\n'
        '    private static final Object sIsolatedSplitsLock = new Object();\n'
        '    private static long sIsolatedSplitsEpoch;\n'
        '    private record ForeignCandidate(PackageParser.Package pkg, BmsMinimalPackageRecord record, Object clusterStamp) {}\n'
        '    private static final ThreadLocal<Map<PackageParser.Package, ForeignCandidate>> sForeignBeforeScope = new ThreadLocal<>();\n'
        '    private static ForeignCandidate parseAdmittedForeignCandidate(BmsMinimalPackageRecord r, PackageManagerAdapter.PackageReadRoute rt) { return null; }\n'
        '    private static boolean foreignSplitSnapshotCurrent(ForeignCandidate fc) { return true; }\n'
        '    public static final class DevicePaths { public String[] splitNames; public String[] splitPaths; }\n'
        '    public static final Map<String, DevicePaths> DEVICE_PATHS = new ConcurrentHashMap<>();\n'
        '    public static List<PackageParser.Package> CANDIDATES = new ArrayList<>();\n'
        '    public static boolean call(ApplicationInfo ai) { return applyIsolatedSplits(ai, false); }\n'
        '    public static void attach(ApplicationInfo ai, DevicePaths d) {\n'
        '        boolean freshSplits = false;\n'
        '        ' + sl['block'] + '\n'
        '    }\n'
        '    private static void applyDevicePaths(ApplicationInfo ai, PackageManagerAdapter.PackageReadRoute route) {\n'
        '        if (ai == null) return;\n'
        '        DevicePaths d = DEVICE_PATHS.get(ai.packageName);\n'
        '        if (d != null) attach(ai, d);\n'
        '    }\n'
        '    private static List<PackageParser.Package> candidatePackages(Intent intent, PackageManagerAdapter.PackageReadRoute route) { return CANDIDATES; }\n'
        '    static boolean enabledFor(android.content.pm.ComponentInfo ci, long flags) { return ci != null; }\n'
        '    private static int matchFilter(IntentFilter f, Intent i, String t) { return f.action != null && f.action.equals(i.action) ? 1 : -1; }\n'
        '    private static int adjustFlags(int flags) { return flags; }\n'
        '    private static boolean currentSplitSnapshot(PackageParser.Package p) { return false; }\n'
        + '\n'.join(sl[k] for k in ('holder', 'failure', 'apply', 'cachefor', 'invalidate', 'derive', 'required', 'requiredTypes', 'loader', 'normalize', 'componentProcess',
                                     'query', 'queryRouted', 'collect', 'build'))
        + '\n}\n'
    )


MAIN = r'''
package adapter.packagemanager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageParser;
import android.content.pm.ResolveInfo;
import android.content.pm.parsing.ApkLiteParseUtils;
import android.content.pm.parsing.PackageLite;
import android.content.res.ApkAssets;
import android.util.SparseArray;
import adapter.core.AdapterLog;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

public class Main {
    static int fails = 0;
    static final int ISO = ApplicationInfo.PRIVATE_FLAG_ISOLATED_SPLIT_LOADING;
    static void check(boolean ok, String what) {
        System.out.println((ok ? "  ok   " : "  FAIL ") + what);
        if (!ok) fails++;
    }
    static String deps(SparseArray<int[]> s) {
        StringBuilder b = new StringBuilder("{");
        for (int i = 0; i < s.size(); i++) { int k = s.keyAt(i); b.append(k).append("=").append(Arrays.toString(s.get(k))).append(" "); }
        return b.append("}").toString();
    }
    // An ApplicationInfo as the base-only parse leaves it: sourceDir = base.apk, and the isolated flag set when the
    // base manifest declares isolatedSplits (PackageParser.parseBaseApkCommon).
    static ApplicationInfo ai(String dir, String pkg, boolean isolatedBase) {
        ApplicationInfo a = new ApplicationInfo();
        a.packageName = pkg;
        a.sourceDir = dir + "/base.apk";
        if (isolatedBase) a.privateFlags |= ISO;
        return a;
    }
    static ApplicationInfo ai(String dir) { return ai(dir, "com.google.android.gms", true); }
    static void lite(String dir, boolean iso, String[] n, String[] p, boolean[] f) {
        String[] none = new String[n == null ? 0 : n.length];
        ApkLiteParseUtils.FIXTURES.put(dir, new PackageLite("p", iso, n, p, f, none, none));
    }
    static boolean unwired(ApplicationInfo a) {
        return a.splitNames == null && a.splitSourceDirs == null && a.splitPublicSourceDirs == null
                && a.splitClassLoaderNames == null && a.splitDependencies == null;
    }
    static String failure(ApplicationInfo a) {
        try { HostResolver.call(a); return null; }
        catch (IllegalStateException e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }
    static final String P = "/data/app/el1/bundle/public/";

    public static void main(String[] args) throws Exception {
        // -------- Case 1: GMS-shaped isolated set --------
        // splitNames SORTED: config.en, config.xxhdpi (configs of base), f_a, f_b (installtime features).  GMS uses
        // split-TYPES not uses-split, and its config splits carry no configForSplit (they attach to base).
        String d1 = P + "com.google.android.gms/android";
        String[] n1 = {"config.en", "config.xxhdpi", "f_a", "f_b"};
        String[] p1 = {d1+"/split_config.en.apk", d1+"/split_config.xxhdpi.apk", d1+"/split_f_a.apk", d1+"/split_f_b.apk"};
        lite(d1, true, n1, p1, new boolean[]{false, false, true, true});
        ApplicationInfo a1 = ai(d1);
        boolean r1 = HostResolver.call(a1);
        check(r1, "case1: returns true (isolated handled)");
        check((a1.privateFlags & ISO) != 0, "case1: the base's isolated flag kept");
        check(Arrays.equals(a1.splitNames, n1), "case1: splitNames from lite (sorted)");
        check(Arrays.equals(a1.splitSourceDirs, p1), "case1: splitSourceDirs from lite");
        check(Arrays.equals(a1.splitPublicSourceDirs, p1), "case1: splitPublicSourceDirs from lite");
        check(a1.splitClassLoaderNames != null && a1.splitClassLoaderNames.length == n1.length
                && Arrays.stream(a1.splitClassLoaderNames).allMatch(x -> x == null),
                "case1: splitClassLoaderNames aligned to splitNames (4 x default loader)");
        SparseArray<int[]> s1 = a1.splitDependencies;
        boolean dagOk = s1 != null
            && Arrays.equals(s1.get(0), new int[]{-1, 1, 2})
            && Arrays.equals(s1.get(3), new int[]{0})
            && Arrays.equals(s1.get(4), new int[]{0})
            && s1.get(1) == null && s1.get(2) == null;
        check(dagOk, "case1: dependency DAG == AOSP (base={-1,1,2}, f_a=f_b={0}); got " + (s1==null?"null":deps(s1)));

        // -------- Case 2: a base that is not isolated (Play Store shape): no cluster parse, nothing written --------
        String d2 = P + "com.android.vending/android";
        lite(d2, false, new String[]{"config.arm64_v8a"}, new String[]{d2+"/split_config.arm64_v8a.apk"}, new boolean[]{false});
        ApplicationInfo a2 = ai(d2, "com.android.vending", false);
        int c2 = ApkLiteParseUtils.CALLS.get();
        boolean r2 = HostResolver.call(a2);
        check(!r2, "case2: returns false (caller does today's attach)");
        check(ApkLiteParseUtils.CALLS.get() == c2, "case2: no cluster parse for a non-isolated base");
        check(unwired(a2) && (a2.privateFlags & ISO) == 0, "case2: nothing written");

        // -------- Case 3: isolated base, invalid graph -> fail CLOSED, nothing written --------
        String d3 = P + "com.broken.iso/android";
        ApkLiteParseUtils.FIXTURES.put(d3, new PackageLite("com.broken.iso", true, new String[]{"c_bad", "f_x"},
                new String[]{d3+"/split_c_bad.apk", d3+"/split_f_x.apk"}, new boolean[]{false, true},
                new String[]{null, null}, new String[]{"nope", null}));
        ApplicationInfo a3 = ai(d3, "com.broken.iso", true);
        String f3 = failure(a3);
        check(f3 != null && f3.startsWith("IsolatedSplitsFailure: [B][FAIL-CLOSED]") && f3.contains("invalid split dependency graph"),
                "case3: invalid graph -> IsolatedSplitsFailure [B][FAIL-CLOSED]; got: " + f3);
        check(unwired(a3), "case3: nothing written");

        // -------- Case 4: isolated base whose cluster cannot be wired -> fail CLOSED (no non-isolated fallback) --------
        String d4a = P + "com.parse.err/android";
        ApkLiteParseUtils.ERRORS.put(d4a, -102);
        ApplicationInfo a4a = ai(d4a, "com.parse.err", true);
        String f4a = failure(a4a);
        check(f4a != null && f4a.contains("[B][FAIL-CLOSED]") && f4a.contains("cluster parse failed (code -102)"),
                "case4a: cluster parse error on an isolated base -> fail closed; got: " + f4a);
        check(unwired(a4a), "case4a: nothing written");
        String d4b = P + "com.base.only/android";
        lite(d4b, true, null, null, null);
        ApplicationInfo a4b = ai(d4b, "com.base.only", true);
        String f4b = failure(a4b);
        check(f4b != null && f4b.contains("[B][FAIL-CLOSED]") && f4b.contains("no split in the cluster"),
                "case4b: base-only cluster (null split names) -> fail closed; got: " + f4b);
        String d4c = P + "com.not.iso/android";
        lite(d4c, false, new String[]{"f_a"}, new String[]{d4c+"/split_f_a.apk"}, new boolean[]{true});
        ApplicationInfo a4c = ai(d4c, "com.not.iso", true);
        String f4c = failure(a4c);
        check(f4c != null && f4c.contains("[B][FAIL-CLOSED]") && f4c.contains("does not declare isolatedSplits"),
                "case4c: cluster not isolated though the base is -> fail closed; got: " + f4c);
        check(unwired(a4b) && unwired(a4c), "case4b/4c: nothing written");

        // -------- Case 5: the call site, isolated: B's arrays, NON-canonical file names --------
        // AOSP names a split by its <manifest split=...>, not its file: paths must come from the lite, never be rebuilt
        // from names.  DevicePaths carries findSplitsBesideBase's file-order arrays, which must not win.
        String d5 = P + "com.iso.callsite/android";
        String[] n5 = {"config.en", "f_a"};
        String[] p5 = {d5+"/lang-en.apk", d5+"/feature-alpha.apk"};
        lite(d5, true, n5, p5, new boolean[]{false, true});
        ApplicationInfo a5 = ai(d5, "com.iso.callsite", true);
        HostResolver.DevicePaths dp5 = new HostResolver.DevicePaths();
        dp5.splitNames = new String[]{"f_a", "config.en"};
        dp5.splitPaths = new String[]{d5+"/split_f_a.apk", d5+"/split_config.en.apk"};
        HostResolver.attach(a5, dp5);
        check(Arrays.equals(a5.splitNames, n5) && Arrays.equals(a5.splitSourceDirs, p5)
                && Arrays.equals(a5.splitPublicSourceDirs, p5), "case5: call site keeps B's lite arrays (non-canonical paths, no overwrite)");
        check(a5.splitDependencies != null && a5.splitClassLoaderNames != null && a5.splitClassLoaderNames.length == 2,
                "case5: call site leaves the DAG and the aligned loader names");

        // -------- Case 6: the call site, non-isolated base: DevicePaths' arrays, unchanged --------
        ApplicationInfo a6 = ai(d2, "com.android.vending", false);
        HostResolver.DevicePaths dp6 = new HostResolver.DevicePaths();
        dp6.splitNames = new String[]{"config.arm64_v8a"};
        dp6.splitPaths = new String[]{d2+"/split_config.arm64_v8a.apk"};
        HostResolver.attach(a6, dp6);
        check(Arrays.equals(a6.splitNames, dp6.splitNames) && Arrays.equals(a6.splitSourceDirs, dp6.splitPaths)
                && Arrays.equals(a6.splitPublicSourceDirs, dp6.splitPaths), "case6: non-isolated -> DevicePaths' arrays attached");
        check(a6.splitDependencies == null && a6.splitClassLoaderNames == null, "case6: non-isolated -> no DAG, no loader names");
        // isolated base that cannot be wired, through the call site: throws, the info stays unwired
        ApplicationInfo a6b = ai(d4a, "com.parse.err", true);
        HostResolver.DevicePaths dp6b = new HostResolver.DevicePaths();
        dp6b.splitNames = new String[]{"f_a"}; dp6b.splitPaths = new String[]{d4a+"/split_f_a.apk"};
        String f6b = null;
        try { HostResolver.attach(a6b, dp6b); } catch (IllegalStateException e) { f6b = e.getMessage(); }
        check(f6b != null && f6b.contains("[B][FAIL-CLOSED]") && unwired(a6b),
                "case6b: call site, isolated failure -> throws, no non-isolated attach");

        // -------- Case 7: cached; a wired isolated info is wired again (same values, no re-parse); legacy idempotent --------
        int c7 = ApkLiteParseUtils.CALLS.get();
        HostResolver.attach(a5, dp5);
        check(Arrays.equals(a5.splitSourceDirs, p5) && Arrays.equals(a5.splitNames, n5) && ApkLiteParseUtils.CALLS.get() == c7,
                "case7: second attach on a wired isolated ApplicationInfo rewrites the same values without a cluster parse");
        String[] keep6 = a6.splitSourceDirs;
        HostResolver.attach(a6, dp6);
        check(a6.splitSourceDirs == keep6, "case7: second attach on a wired non-isolated ApplicationInfo does nothing");
        ApplicationInfo a7 = ai(d5, "com.iso.callsite", true);
        HostResolver.attach(a7, dp5);
        check(ApkLiteParseUtils.CALLS.get() == c7 && Arrays.equals(a7.splitSourceDirs, p5) && a7.splitDependencies == a5.splitDependencies,
                "case7: a second ApplicationInfo of the same dir is wired from the cache (no second cluster parse)");

        // -------- Case 8: declared split class loaders --------
        String d8 = P + "com.loaders/android";
        String[] n8 = {"f_a", "f_b"};
        String[] p8 = {d8+"/split_f_a.apk", d8+"/split_f_b.apk"};
        lite(d8, true, n8, p8, new boolean[]{true, true});
        ApkAssets.CLASS_LOADERS.put(p8[1], "dalvik.system.DelegateLastClassLoader");
        ApplicationInfo a8 = ai(d8, "com.loaders", true);
        HostResolver.call(a8);
        check(a8.splitClassLoaderNames != null
                && Arrays.equals(a8.splitClassLoaderNames, new String[]{null, "dalvik.system.DelegateLastClassLoader"}),
                "case8: declared loader kept at its index, the other default (uses-sdk's and meta-data's attribute ignored); got "
                + Arrays.toString(a8.splitClassLoaderNames));
        String d8b = P + "com.bad.loader/android";
        String[] p8b = {d8b+"/split_f_a.apk"};
        lite(d8b, true, new String[]{"f_a"}, p8b, new boolean[]{true});
        ApkAssets.CLASS_LOADERS.put(p8b[0], "com.example.MyLoader");
        ApplicationInfo a8b = ai(d8b, "com.bad.loader", true);
        String f8b = failure(a8b);
        check(f8b != null && f8b.contains("[B][FAIL-CLOSED]") && f8b.contains("invalid class loader name") && unwired(a8b),
                "case8: an invalid split class loader name -> fail closed; got: " + f8b);

        // -------- Case 9a: a copy torn between two writes (PackageParser copied the shared info mid-publication) --------
        // It holds splitSourceDirs (copied after the write) but not splitNames / the graph / the loaders (copied
        // before): the lookup of that copy must complete it, not trust splitSourceDirs as "already wired".
        ApplicationInfo torn = ai(d5, "com.iso.callsite", true);
        torn.splitSourceDirs = p5.clone();
        HostResolver.attach(torn, dp5);
        check(Arrays.equals(torn.splitNames, n5) && torn.splitDependencies != null && torn.splitClassLoaderNames != null
                && torn.splitClassLoaderNames.length == n5.length && Arrays.equals(torn.splitPublicSourceDirs, p5),
                "case9a: a torn copy (splitSourceDirs only) is completed by its lookup");

        // -------- Case 9b: a failure is not cached --------
        String d9b = P + "com.transient/android";
        ApkLiteParseUtils.ERRORS.put(d9b, -101);
        String f9b = failure(ai(d9b, "com.transient", true));
        ApkLiteParseUtils.ERRORS.remove(d9b);
        lite(d9b, true, new String[]{"f_a"}, new String[]{d9b + "/split_f_a.apk"}, new boolean[]{true});
        String f9b2 = failure(ai(d9b, "com.transient", true));
        check(f9b != null && f9b2 == null, "case9b: a transient failure is not cached; the next lookup wires the package ("
                + f9b2 + ")");

        // -------- Case 9c: same-path update after invalidate --------
        String d9c = P + "com.update/android";
        lite(d9c, true, new String[]{"f_old"}, new String[]{d9c + "/split_f_old.apk"}, new boolean[]{true});
        ApplicationInfo u1 = ai(d9c, "com.update", true);
        HostResolver.call(u1);
        lite(d9c, true, new String[]{"f_new"}, new String[]{d9c + "/split_f_new.apk"}, new boolean[]{true});
        HostResolver.invalidateIsolatedSplits(d9c);
        ApplicationInfo u2 = ai(d9c, "com.update", true);
        HostResolver.call(u2);
        check(Arrays.equals(u1.splitNames, new String[]{"f_old"}) && Arrays.equals(u2.splitNames, new String[]{"f_new"}),
                "case9c: after invalidate the same install path is derived again (f_new, not the cached f_old)");

        // -------- Case 9: concurrent lookups of one shared ApplicationInfo, and invalidate during that derivation --------
        // A's derivation reads the old install (f_a) and blocks; B looks up the same info; meanwhile the package is
        // updated in place (f_b) and invalidated.  B must wait for A; A's stale result must not be cached, so a later
        // lookup sees f_b.
        String d9 = P + "com.concurrent/android";
        String[] p9 = {d9+"/split_f_a.apk"};
        lite(d9, true, new String[]{"f_a"}, p9, new boolean[]{true});
        ApkLiteParseUtils.BLOCK_FIRST.add(d9);
        final ApplicationInfo a9 = ai(d9, "com.concurrent", true);
        final HostResolver.DevicePaths dp9 = new HostResolver.DevicePaths();
        dp9.splitNames = new String[]{"f_a"}; dp9.splitPaths = p9;
        final AtomicReference<Throwable> err = new AtomicReference<>();
        final AtomicBoolean bDone = new AtomicBoolean(), bSawComplete = new AtomicBoolean();
        Thread ta = new Thread(() -> { try { HostResolver.attach(a9, dp9); } catch (Throwable t) { err.set(t); } });
        ta.start();
        boolean entered = ApkLiteParseUtils.ENTERED.await(10, TimeUnit.SECONDS);
        Thread tb = new Thread(() -> {
            try {
                HostResolver.attach(a9, dp9);
                bSawComplete.set(a9.splitSourceDirs != null && a9.splitDependencies != null && a9.splitClassLoaderNames != null
                        && a9.splitNames != null && a9.splitPublicSourceDirs != null);
            } catch (Throwable t) { err.set(t); }
            bDone.set(true);
        });
        tb.start();
        Thread.sleep(500);
        boolean bWaited = !bDone.get();
        lite(d9, true, new String[]{"f_b"}, new String[]{d9 + "/split_f_b.apk"}, new boolean[]{true});
        HostResolver.invalidateIsolatedSplits(d9);
        ApkLiteParseUtils.RELEASE.countDown();
        ta.join(10000); tb.join(10000);
        check(entered && bWaited, "case9: a second lookup of the same ApplicationInfo waits while the first is wiring it");
        check(bDone.get() && bSawComplete.get() && err.get() == null && a9.splitSourceDirs != null,
                "case9: ... and then sees it fully wired (" + err.get() + ")");
        ApplicationInfo a9n = ai(d9, "com.concurrent", true);
        HostResolver.call(a9n);
        check(Arrays.equals(a9n.splitNames, new String[]{"f_b"}),
                "case9: the derivation that straddled invalidate is not cached; a later lookup sees the update (got "
                + Arrays.toString(a9n.splitNames) + ")");

        // -------- Case 10: the intent-query boundary --------
        // com.bad's base is isolated and its cluster cannot be parsed; com.good is an ordinary single-APK package.
        String d10 = P + "com.bad/android";
        ApkLiteParseUtils.ERRORS.put(d10, -100);
        PackageParser.Package bad = new PackageParser.Package(), good = new PackageParser.Package();
        PackageParser.Activity ba = new PackageParser.Activity(), ga = new PackageParser.Activity();
        ba.owner = bad; ga.owner = good;
        ba.info = new ActivityInfo(); ba.info.applicationInfo = ai(d10, "com.bad", true); ba.info.packageName = "com.bad"; ba.info.name = "B"; ba.className = "B";
        ga.info = new ActivityInfo(); ga.info.applicationInfo = ai(P + "com.good/android", "com.good", false); ga.info.packageName = "com.good"; ga.info.name = "G"; ga.className = "G";
        IntentFilter fb = new IntentFilter(); fb.action = "ACT"; ba.intents.add(fb);
        IntentFilter fg = new IntentFilter(); fg.action = "ACT"; ga.intents.add(fg);
        bad.activities.add(ba); good.activities.add(ga);
        HostResolver.DevicePaths dpb = new HostResolver.DevicePaths();
        dpb.splitNames = new String[]{"f_a"}; dpb.splitPaths = new String[]{d10 + "/split_f_a.apk"};
        HostResolver.DEVICE_PATHS.put("com.bad", dpb);
        HostResolver.CANDIDATES = new ArrayList<>(Arrays.asList(bad, good));
        Intent implicit = new Intent(); implicit.action = "ACT";
        List<ResolveInfo> q = null; Throwable qt = null;
        int errs = AdapterLog.ERROR.size();
        try { q = HostResolver.queryActivities(implicit, null, 0); } catch (Throwable t) { qt = t; }
        check(qt == null && q != null && q.size() == 1 && "com.good".equals(q.get(0).activityInfo.packageName),
                "case10: implicit query keeps the good match and drops the unwirable one, no throw (" + qt + ")");
        check(AdapterLog.ERROR.size() > errs && AdapterLog.ERROR.get(AdapterLog.ERROR.size() - 1).contains("dropped com.bad/B"),
                "case10: the dropped candidate is logged as an error");
        Intent explicit = new Intent(); explicit.component = new ComponentName("com.bad", "B");
        q = null; qt = null;
        try { q = HostResolver.queryActivities(explicit, null, 0); } catch (Throwable t) { qt = t; }
        check(qt == null && q != null && q.isEmpty(), "case10: explicit query for the unwirable component -> empty, no throw (" + qt + ")");

        // -------- Case 11: the A<->B contract (A-B-INTERFACE-SPEC v1 s1) --------
        // Every isolated set part A ACCEPTS (host_apk_set_test.py, label and expected result anchor-checked by the
        // Python driver) must be accepted by B; every set A refuses for a dependency-graph reason that
        // createDependenciesFromPackage also rejects must make B fail closed.  "A-stricter" rows are sets A refuses
        // and AOSP's loader would accept: allowed by the contract (A may refuse more), listed so a change is seen.
@@CONTRACT@@

        if (fails == 0) System.out.println("ALL-OK");
        else System.out.println("FAILURES=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''
# ----------------------------------------------------------------------------
# The A<->B contract table.  Each row is an isolated set from part A's host test (host_apk_set_test.py, the iso(...)
# label verbatim and A's expected result), reduced to what createDependenciesFromPackage reads: per split its name,
# feature-ness, uses-split and configForSplit.  B's verdict must be:
#   A accepts        -> B accepts (returns true, DAG built): the contract's direction, B never throws on an A set;
#   A refuses, graph -> B fails closed (the loader rejects the same graph);
#   A-stricter       -> A refuses a graph AOSP's loader accepts (allowed: A may refuse more); B accepts.
# Rows that A decides on split types, readings or base-alone facts are not graph rows and are left out.
# ----------------------------------------------------------------------------
F, C = True, False
GMS_FEATURES = ["AdsDynamite_installtime", "CronetDynamite_installtime", "DynamiteLoader_installtime",
                "DynamiteModulesA_installtime", "DynamiteModulesC_installtime", "GoogleCertificates_installtime",
                "MapsDynamite_installtime", "MeasurementDynamite_installtime"]
CONTRACT = [
    # (A label verbatim, A expected, B expected, splits: (name, feature, usesSplit, configForSplit))
    ("REAL GMS base + config.xxhdpi + config.en + 8 installtime -> accepted", True, "accept",
     [("config.xxhdpi", C, None, None), ("config.en", C, None, None)] + [(m, F, None, None) for m in GMS_FEATURES]),
    ("ISO uses-split chain -> accepted", True, "accept",
     [("f0", F, None, None), ("f1", F, "f0", None), ("config.f1", C, None, "f1")]),
    ("ISO base requiring nothing: a feature's unprovided type not enforced -> accepted", True, "accept",
     [("f1", F, None, None)]),
    ("ISO comma-only type list (no entries) -> accepted", True, "accept", [("config.x", C, None, None)]),
    ("ISO uses-split target missing -> refused", False, "reject", [("f1", F, "nosuch", None)]),
    ("ISO configForSplit names a non-feature split -> refused", False, "reject",
     [("config.a", C, None, None), ("config.b", C, None, "config.a")]),
    ('ISO configForSplit=\\"\\" (present, empty) -> refused', False, "reject", [("config.en", C, None, "")]),
    ("ISO configForSplit names a missing split -> refused", False, "reject", [("config.en", C, None, "nosuch")]),
    ("ISO cycle f1 -> f2 -> f1 -> refused", False, "reject", [("f1", F, "f2", None), ("f2", F, "f1", None)]),
    ("ISO self-cycle f1 -> f1 -> refused", False, "reject", [("f1", F, "f1", None)]),
    ("ISO uses-split names a configuration split -> refused", False, "A-stricter",
     [("config.a", C, None, None), ("f1", F, "config.a", None)]),
]
A_TEST = 'tool/tests/host_apk_set_test.py'


def contract_anchor_check():
    """Each row's label must still be an iso(...) case in part A's test with the same expected result, so a change on
    A's side shows up here instead of leaving a stale contract."""
    src = (ROOT / A_TEST).read_text()
    for label, a_ok, _, _ in CONTRACT:
        hits = [ln for ln in src.splitlines() if ('iso("%s"' % label) in ln]
        if len(hits) != 1:
            return 'DRIFT: %d iso("%s") line(s) in %s' % (len(hits), label, A_TEST)
        m = re.search(r'\b(true|false)(?:, (?:true|false))*\);\s*$', hits[0])
        if not m or (m.group(1) == 'true') != a_ok:
            return 'DRIFT: A\'s expected result for "%s" is not %s' % (label, a_ok)
    return 'OK (%d rows against %s)' % (len(CONTRACT), A_TEST)


def jstr(v):
    return 'null' if v is None else '"%s"' % v.replace('\\', '\\\\').replace('"', '\\"')


def contract_java():
    out = []
    for i, (label, a_ok, b_want, splits) in enumerate(CONTRACT):
        sp = sorted(splits, key=lambda t: t[0])  # SplitNameComparator order, as parseClusterPackageLite leaves them
        d = '/data/app/el1/bundle/public/contract.c%d/android' % i
        names = ', '.join(jstr(t[0]) for t in sp)
        paths = ', '.join(jstr(d + '/split_' + t[0] + '.apk') for t in sp)
        feats = ', '.join('true' if t[1] else 'false' for t in sp)
        uses = ', '.join(jstr(t[2]) for t in sp)
        cfgs = ', '.join(jstr(t[3]) for t in sp)
        out.append('        {\n'
                   '            String dc = %s;\n'
                   '            ApkLiteParseUtils.FIXTURES.put(dc, new PackageLite("contract.c%d", true, new String[]{%s}, '
                   'new String[]{%s}, new boolean[]{%s}, new String[]{%s}, new String[]{%s}));\n'
                   '            ApplicationInfo ac = ai(dc); ac.packageName = "contract.c%d";\n'
                   '            String got;\n'
                   '            try { got = HostResolver.call(ac) ? "accept" : "fallback"; }\n'
                   '            catch (IllegalStateException e) { got = String.valueOf(e.getMessage()).contains("[B][FAIL-CLOSED]") ? "reject" : "other"; }\n'
                   '            String want = %s;\n'
                   '            check(got.equals(want.equals("A-stricter") ? "accept" : want), "case11 contract: A %s %s -> B " + got + " (" + want + ")");\n'
                   '        }'
                   % (jstr(d), i, names, paths, feats, uses, cfgs, i, jstr(b_want),
                      'accepts' if a_ok else 'refuses', jstr(label)[1:-1]))
    return '\n'.join(out)




def write_tree(base, sl):
    for rel, content in STANDINS.items():
        p = base / 'src' / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    (base / 'src/android/content/pm/split').mkdir(parents=True, exist_ok=True)
    (base / 'src/android/content/pm/split/SplitDependencyLoader.java').write_text(SPLIT_LOADER_STANDIN)
    (base / 'src/adapter/packagemanager').mkdir(parents=True, exist_ok=True)
    (base / 'src/adapter/packagemanager/PackageManagerAdapter.java').write_text(
        'package adapter.packagemanager;\n'
        'final class PackageManagerAdapter {\n'
        '    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2) {}\n'
        '    static PackageReadRoute packageReadRoute() { return new PackageReadRoute(false, false, false, false, false); }\n'
        '    static boolean isM403Visible(String name, PackageReadRoute route) { return true; }\n'
        '    static boolean isCrossUserQuery(PackageReadRoute route) { return false; }\n'
        '    static String currentSelfPackageName() { return null; }\n'
        '    static android.content.pm.ApplicationInfo redactApplicationInfoForRoute(android.content.pm.ApplicationInfo info, PackageReadRoute route) { return info; }\n'
        '}\n'
        'class BmsInstallationIdentity { String packageName, codePath; int uid; }\n'
        'class BmsMinimalPackageRecord {\n'
        '    enum Status { PRESENT, ABSENT, DENIED, READ_FAILED, DISABLED }\n'
        '    Status status() { return Status.ABSENT; }\n'
        '    BmsInstallationIdentity identity() { return null; }\n'
        '    void requireSame(BmsMinimalPackageRecord other) {}\n'
        '}\n'
        'final class GmsPackageQueries {\n'
        '    static boolean foreignCoreCandidate(String n, PackageManagerAdapter.PackageReadRoute r) { return false; }\n'
        '    static BmsMinimalPackageRecord admittedForeignRecord(String n, PackageManagerAdapter.PackageReadRoute r) { return new BmsMinimalPackageRecord(); }\n'
        '    static java.util.List<BmsMinimalPackageRecord> admittedForeignCoreRecords(PackageManagerAdapter.PackageReadRoute r) { return java.util.Collections.emptyList(); }\n'
        '    static java.util.List<String> visibleCoreCataloguePackages(PackageManagerAdapter.PackageReadRoute r) { return java.util.Collections.emptyList(); }\n'
        '    static <T> T foreignCoreRead(java.util.function.Supplier<T> read, T notFound) { return read.get(); }\n'
        '}\n')
    (base / 'src/adapter/packagemanager/HostResolver.java').write_text(harness(sl))
    (base / 'src/adapter/packagemanager/Main.java').write_text(MAIN.replace('@@CONTRACT@@', contract_java()))


def compile_and_run(sl):
    jb = jdk_bin()
    javac, java = jb / 'javac', jb / 'java'
    if not shutil.which(str(javac)) and not javac.exists():
        print('javac not runnable at %s' % javac)
        return (3, None)
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        write_tree(base, sl)
        srcs = [str(p) for p in (base / 'src').rglob('*.java')]
        out = base / 'classes'
        out.mkdir()
        r = subprocess.run([str(javac), '-d', str(out), *srcs], capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout + r.stderr)
            return ('COMPILE_FAIL', None)
        r = subprocess.run([str(java), '-cp', str(out), 'adapter.packagemanager.Main'], capture_output=True, text=True,
                           timeout=120)
        return ('RAN', r)


def anchor_check():
    """Guard the AOSP transcription against the real checkout, when present."""
    for base in AOSP_BASES:
        f = base / AOSP_SPLIT_LOADER
        if f.exists():
            real = f.read_text()
            for anchor in ('splitDependencies.put(0, new int[] {-1});',
                           'targetIdx = depIdx + 1;',
                           'as configuration split for a non-feature split',
                           'Cycle detected in split dependencies.',
                           'append(splitDependencies.get(targetSplitIdx), splitIdx + 1));'):
                if anchor not in real:
                    return 'DRIFT: %r absent from %s' % (anchor, f)
            cl = base / 'frameworks/base/core/java/com/android/internal/os/ClassLoaderFactory.java'
            if cl.exists() and 'return name != null && (isPathClassLoaderName(name) || isDelegateLastClassLoaderName(name));' \
                    not in cl.read_text():
                return 'DRIFT: isValidClassLoaderName changed in %s' % cl
            return 'OK (%s)' % f
    return 'SKIP (no AOSP checkout)'


# Each mutation is (label, slice, find, replace) applied to one cut slice; each MUST make the test fail.
MUTATIONS = [
    ('gate inverted (non-isolated bases take the B path)', 'apply',
     '& ApplicationInfo.PRIVATE_FLAG_ISOLATED_SPLIT_LOADING) == 0) return false;',
     '& ApplicationInfo.PRIVATE_FLAG_ISOLATED_SPLIT_LOADING) != 0) return false;'),
    ('no gate (cluster parse for every base)', 'apply',
     'if ((ai.privateFlags & ApplicationInfo.PRIVATE_FLAG_ISOLATED_SPLIT_LOADING) == 0) return false;', ''),
    ('source dirs from names', 'apply', 'ai.splitSourceDirs = s.paths.clone();', 'ai.splitSourceDirs = s.names.clone();'),
    ('return false when handled', 'apply', 'return true;', 'return false;'),
    ('parse failures fall back to the non-isolated attach', 'apply',
     'if (s.failure != null) {', 'if (s.failure != null) { if (!s.failure.contains("graph")) return false;'),
    ('loader names left null', 'apply', 'ai.splitClassLoaderNames = s.classLoaderNames.clone();', ''),
    ('no cache', 'cachefor', 'IsolatedSplits s = sIsolatedSplits.get(dir);', 'IsolatedSplits s = null;'),
    ('a derivation that straddled invalidate is cached', 'cachefor', 'if (epoch != sIsolatedSplitsEpoch) return s;', ''),
    ('failures cached', 'cachefor', 'if (s.failure != null) return s;', ''),
    ('invalidate does not bump the epoch', 'invalidate', 'sIsolatedSplitsEpoch++;', ''),
    ('invalidate keeps the entry', 'invalidate', 'else sIsolatedSplits.remove(apkDir);', ''),
    ('paths rebuilt from names', 'derive', 'return new IsolatedSplits(names.clone(), paths.clone(), loaders, deps, null);',
     'return new IsolatedSplits(names.clone(), java.util.Arrays.stream(names).map(n -> new File(dir, "split_" + n + ".apk")'
     '.getPath()).toArray(String[]::new), loaders, deps, null);'),
    ('lite isolation not checked', 'derive', 'if (lite == null || !lite.isIsolatedSplits()) {', 'if (lite == null) {'),
    ('base-only cluster not named', 'derive', 'if (names == null || names.length == 0 || paths == null || paths.length != names.length) {',
     'if (false) {'),
    ('invalid graph tolerated (empty deps)', 'derive',
     'return IsolatedSplits.failed("invalid split dependency graph (" + e.getMessage() + ")");',
     'return new IsolatedSplits(names.clone(), paths.clone(), new String[names.length], new android.util.SparseArray<int[]>(), null);'),
    ('declared loaders ignored', 'derive', 'loaders[i] = readSplitClassLoaderName(paths[i]);', 'loaders[i] = null;'),
    ('invalid loader names accepted', 'loader',
     'if (name == null || com.android.internal.os.ClassLoaderFactory.isValidClassLoaderName(name)) {', 'if (true) {'),
    ('loader read from the first depth-2 element, whatever its name', 'loader', '&& "application".equals(p.getName())', ''),
    ('loader read from an application element at any depth', 'loader', 'p.getDepth() == 2', 'p.getDepth() >= 2'),
    ('call site: negation dropped', 'block', 'if (!applyIsolatedSplits(ai, freshSplits) && ai.splitSourceDirs == null) {',
     'if (applyIsolatedSplits(ai, freshSplits) && ai.splitSourceDirs == null) {'),
    ('call site: non-isolated attach also after B', 'block',
     'if (!applyIsolatedSplits(ai, freshSplits) && ai.splitSourceDirs == null) {', 'if (ai.splitSourceDirs == null) { applyIsolatedSplits(ai, freshSplits);'),
    ('call site: a torn copy trusted as wired', 'block',
     'if (!applyIsolatedSplits(ai, freshSplits) && ai.splitSourceDirs == null) {', 'if (ai.splitSourceDirs == null && !applyIsolatedSplits(ai, freshSplits)) {'),
    ('call site: legacy idempotence guard dropped', 'block', ' && ai.splitSourceDirs == null', ''),
    ('call site: no monitor', 'block', 'synchronized (ai) {', '{'),
    ('query boundary: failure not caught', 'build', '} catch (IsolatedSplitsFailure e) {', '} catch (UnsupportedOperationException e) {'),
    ('query boundary: failure caught but the candidate kept', 'build',
     '+ " from an intent query: " + e.getMessage());\n            return null;',
     '+ " from an intent query: " + e.getMessage());'),
]


def main():
    selftest = '--selftest-mutations' in sys.argv
    src = (ROOT / RESOLVER).read_text()
    sl = {k: cut(src, sig) for k, sig in SLICES.items()}
    sl['block'] = cut_block(src)

    ac = anchor_check()
    print('AOSP transcription anchor check: ' + ac)
    if ac.startswith('DRIFT'):
        return 2
    cc = contract_anchor_check()
    print('A<->B contract anchor check: ' + cc)
    if cc.startswith('DRIFT'):
        return 2

    status, r = compile_and_run(sl)
    if status == 'COMPILE_FAIL':
        print('baseline COMPILE FAILED')
        return 2
    if status == 3:
        return 3
    print(r.stdout + (r.stderr or ''))
    if 'ALL-OK' not in r.stdout:
        print('baseline test FAILED')
        return 1
    print('baseline: PASS')

    if selftest:
        print('\n--selftest-mutations (each must FAIL):')
        bad = 0
        for label, key, find, repl in MUTATIONS:
            if sl[key].count(find) != 1:
                print('  MUTATION ANCHOR NOT UNIQUE (%d): %s' % (sl[key].count(find), label))
                bad += 1
                continue
            msl = dict(sl)
            msl[key] = sl[key].replace(find, repl, 1)
            try:
                st, rr = compile_and_run(msl)
            except subprocess.TimeoutExpired:
                st, rr = 'TIMEOUT', None
            if st == 'COMPILE_FAIL':
                caught, note = True, 'compile-fail'
            elif st == 'TIMEOUT':
                caught, note = True, 'timeout'
            else:
                caught = 'ALL-OK' not in rr.stdout
                note = 'test-fail' if caught else 'SURVIVED'
            print('  %-7s %s' % ('killed' if caught else 'SURVIVED', label + ' (' + note + ')'))
            if not caught:
                bad += 1
        if bad:
            print('MUTATION SURVIVORS=%d' % bad)
            return 1
        print('all mutations killed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
