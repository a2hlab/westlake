/*
 * AndroidPackageResolver.java
 *
 * THE single truth source for every Android package-manager domain object
 * (PackageInfo / ApplicationInfo / ActivityInfo / ServiceInfo / ProviderInfo /
 * ResolveInfo) that describes an Android APK on this device.
 *
 * Native-conformance rule (2026-08-24, supersedes the 2026-08-19 NC-P1 host-only
 * version): these objects are produced ONLY by Android's own parser — the real
 * AOSP PackageParser running inside the app process — never assembled by hand
 * from OH BMS BundleInfo, never re-parsed from AXML by our C++, never "guessed
 * and patched" field by field.  Every hand-assembled ApplicationInfo this
 * project ever shipped eventually crashed a consumer that read a field we had
 * not thought of (dataDir -> LoadedApk, versionName -> WebViewFactory,
 * className -> chromium AwBrowserProcess.initializeApkType ...).  PackageParser
 * fills all of them, exactly as PMS would.
 *
 * The adapter is allowed to contribute exactly two things:
 *   1. WHERE the APK is (locateApk): the host bundle's base.apk located through
 *      the OH BMS codePath, or a preinstalled system APK from a static registry.
 *   2. The device-specific install paths PMS writes at install time and which
 *      are therefore absent from the APK (applyDevicePaths): uid, dataDir
 *      family, nativeLibraryDir, primaryCpuAbi.
 *
 * Invocation shape mirrors PackageManager.getPackageArchiveInfo
 * (PackageManager.java:8330-8356): new PackageParser() + setCallback +
 * parsePackage(file, 0, false), flags padded with MATCH_DIRECT_BOOT_* (else
 * isMatch drops components), conditional collectCertificates, then
 * generatePackageInfo / generate*Info with FrameworkPackageUserState.DEFAULT.
 *
 * No dependency on ActivityThread.currentApplication(): parsing is keyed by
 * APK path, so the same object feeds bindApplication (before any Application
 * exists) and every later query.
 *
 * Fault rule: a package that HAS an APK but fails to parse is an error, not a
 * reason to fall back to hand assembly — callers get null and log it.
 * Packages without an APK (OH-native bundles) are simply "not ours":
 * locateApk() returns null and the caller uses the OH-native converter.
 */
package adapter.packagemanager;

import android.content.ComponentName;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.PackageParser;
import android.content.pm.ProviderInfo;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.content.pm.Signature;
import android.content.pm.SigningDetails;
import android.content.pm.parsing.ApkLite;
import android.content.pm.parsing.ApkLiteParseUtils;
import android.content.pm.parsing.PackageLite;
import android.content.pm.parsing.result.ParseTypeImpl;
import android.content.pm.pkg.FrameworkPackageUserState;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import android.util.ArrayMap;
import android.util.apk.ApkSignatureVerifier;
import adapter.core.AdapterLog;

import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileTime;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public final class AndroidPackageResolver {

    private static final String TAG = "OH_PkgResolver";

    // #131 part B: verbose per-package isolated-split wiring log.  Off in
    // production; a static switch (not deletion) per the project's diagnostic
    // rule, so the board run can flip it to trace splitDependencies without a
    // rebuild of the call site.
    private static final boolean DEBUG_ISOLATED_SPLITS = false;

    /** Parsed Package per APK path (one parse per process lifetime). */
    private static final ConcurrentHashMap<String, PackageParser.Package> sParsed =
            new ConcurrentHashMap<>();
    /** APK paths whose parse failed deterministically — never retried. */
    private static final Set<String> sParseFailed = ConcurrentHashMap.newKeySet();
    private static final ConcurrentHashMap<String, List<ApkMemberStamp>> sApkClusters =
            new ConcurrentHashMap<>();
    private static final Set<String> sKnownClusters = ConcurrentHashMap.newKeySet();
    /** packageName -> APK path (null-able results are not cached). */
    private static final ConcurrentHashMap<String, String> sApkPathByPkg =
            new ConcurrentHashMap<>();
    /** packageName -> device paths (uid/dataDir/nativeLib/abi), computed once. */
    private static final ConcurrentHashMap<String, DevicePaths> sDevicePaths =
            new ConcurrentHashMap<>();
    /**
     * #131 part B: install dir -> the isolated-split wiring derived for it, so
     * a package's splits are cluster-parsed once, not on every generated
     * ApplicationInfo / ComponentInfo.  Only successes are kept (a failure is
     * derived again on the next lookup).  An entry is published only if no
     * invalidate ran while it was being derived: sIsolatedSplitsEpoch, read
     * before the derivation and compared under sIsolatedSplitsLock, which
     * invalidateIsolatedSplits holds to bump it and drop entries.
     */
    private static final ConcurrentHashMap<String, IsolatedSplits> sIsolatedSplits =
            new ConcurrentHashMap<>();
    private static final Object sIsolatedSplitsLock = new Object();
    private static long sIsolatedSplitsEpoch;  // guarded by sIsolatedSplitsLock
    private static final ConcurrentHashMap<String, Object> sParseLocks = new ConcurrentHashMap<>();
    private static final Object sParsePublicationLock = new Object();
    private static long sParseEpoch; // guarded by sParsePublicationLock
    private static final HashMap<String, Long> sParsePathEpochs = new HashMap<>(); // same lock
    private static final HashMap<String, Long> sParsePackageEpochs = new HashMap<>(); // same lock
    private static int sAdmittedReadsInFlight; // same lock

    private AndroidPackageResolver() {}

    /**
     * Drop everything remembered about {@code pkgName}: its APK location, the
     * parsed Package (and a latched parse failure) for that APK, and its device
     * paths.  Driven by PackageManagerAdapter.onPackageChanged for every
     * BMS-published package event, which is the same trigger on which PMS
     * rewrites its own PackageSetting — these tables are the adapter's copy of
     * that state and were never invalidated before (cache audit, 2026-09-16).
     * An empty name clears every table; a package that was never looked up is
     * a no-op.  The next query re-locates and re-parses on demand.
     */
    private record ForeignCandidate(PackageParser.Package pkg, BmsMinimalPackageRecord record,
            List<ApkMemberStamp> clusterStamp) {}

    private static volatile int sLastVisibilityRoute = -1;
    private static final Set<String> sWarmPackagesBeforeFlip = ConcurrentHashMap.newKeySet();
    private static final ThreadLocal<Map<PackageParser.Package, ForeignCandidate>> sForeignBeforeScope =
            new ThreadLocal<>();

    static void syncVisibilityRoute(boolean d2, boolean visibility) {
        int state = visibility ? (d2 ? 2 : 1) : 0;
        if (sLastVisibilityRoute == state) return;
        int invalidatedCount = -1;
        synchronized (sParsePublicationLock) {
            int prev = sLastVisibilityRoute;
            if (prev != state) {
                if (prev != -1) {
                    sParseEpoch++;
                    if (visibility) {
                        List<String> preserved = new ArrayList<>();
                        for (String path : sParsed.keySet()) {
                            PackageParser.Package p = sParsed.get(path);
                            if (p != null && p.packageName != null && !p.packageName.isEmpty()) {
                                preserved.add(p.packageName);
                            }
                        }
                        preserved.addAll(sWarmPackagesBeforeFlip);
                        sParsePathEpochs.clear();
                        sParsePackageEpochs.clear();
                        invalidatedCount = sApkPathByPkg.size() + sParsed.size() + sDevicePaths.size();
                        sApkPathByPkg.clear();
                        sParsed.clear();
                        sParseFailed.clear();
                        sApkClusters.clear();
                        sKnownClusters.clear();
                        sDevicePaths.clear();
                        sWarmPackagesBeforeFlip.clear();
                        invalidateIsolatedSplits(null);
                        synchronized (sCertsFailed) {
                            sCertsFailed.clear();
                        }
                        sWarmPackagesBeforeFlip.addAll(preserved);
                    } else {
                        // Switching OFF preserves shared parse/path/device caches (matching main);
                        // only clear D2/visibility-specific flip tracking.
                        sWarmPackagesBeforeFlip.clear();
                    }
                }
                sLastVisibilityRoute = state;
            }
        }
        if (invalidatedCount >= 0) {
            AdapterLog.i(TAG, "[RESOLVE] invalidated all (" + invalidatedCount + " entries)");
        }
    }

    static void invalidate(String pkgName) {
        if (pkgName == null || pkgName.isEmpty()) {
            int n;
            synchronized (sParsePublicationLock) {
                sParseEpoch++;
                sParsePathEpochs.clear();
                sParsePackageEpochs.clear();
                n = sApkPathByPkg.size() + sParsed.size() + sDevicePaths.size();
                sApkPathByPkg.clear();
                sParsed.clear();
                sParseFailed.clear();
                sApkClusters.clear();
                sKnownClusters.clear();
                sDevicePaths.clear();
                sWarmPackagesBeforeFlip.clear();
                invalidateIsolatedSplits(null);
                synchronized (sCertsFailed) {
                    sCertsFailed.clear();
                }
            }
            AdapterLog.i(TAG, "[RESOLVE] invalidated all (" + n + " entries)");
            return;
        }
        String logMsg = null;
        synchronized (sParsePublicationLock) {
            sWarmPackagesBeforeFlip.remove(pkgName);
            if (sAdmittedReadsInFlight > 0) {
                sParsePackageEpochs.merge(pkgName, 1L, Long::sum);
            }
            String apk = sApkPathByPkg.remove(pkgName);
            if (apk != null) apk = cachePath(apk);
            DevicePaths dp = sDevicePaths.remove(pkgName);
            boolean parsed = false;
            if (apk != null) {
                sParsePathEpochs.merge(apk, 1L, Long::sum);
                PackageParser.Package old = sParsed.remove(apk);
                parsed = old != null;
                sParseFailed.remove(apk);
                sApkClusters.remove(apk);
                sKnownClusters.remove(apk);
                String apkDir = new File(apk).getParent();
                if (apkDir != null) invalidateIsolatedSplits(apkDir);
                if (old != null) {
                    synchronized (sCertsFailed) {
                        sCertsFailed.remove(old);
                    }
                }
            }
            if (apk != null || dp != null) {
                logMsg = "[RESOLVE] invalidated " + pkgName + " (apk=" + apk
                        + " parsed=" + parsed + " devicePaths=" + (dp != null) + ")";
            }
        }
        if (logMsg != null) {
            AdapterLog.i(TAG, logMsg);
        }
    }

    /** RC-65: Clear auxiliary per-package manifest caches (nativeService flags). */
    static void invalidateAuxiliary(String pkgName) {
        if (pkgName == null || pkgName.isEmpty()) {
            sNativeServices.clear();
        } else {
            sNativeServices.remove(pkgName);
        }
    }

    // ------------------------------------------------------------------
    // 1. Where is the APK
    // ------------------------------------------------------------------

    /**
     * Absolute path of the base APK for {@code pkgName}, or null when the
     * package has no Android APK on this device (an OH-native bundle).
     */
    public static String locateApk(String pkgName) {
        if (pkgName == null || pkgName.isEmpty()) return null;
        return locateApk(pkgName, PackageManagerAdapter.packageReadRoute());
    }

    private static String locateApk(String pkgName, PackageManagerAdapter.PackageReadRoute route) {
        if (pkgName == null || pkgName.isEmpty()) return null;
        if (PLATFORM_PACKAGE.equals(pkgName)) return platformApk();
        if (route.admitted()
                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null) {
            BmsMinimalPackageRecord record = PackageManagerAdapter.readAdmittedPackageMinimalRecord(pkgName, route);
            if (record.status() == BmsMinimalPackageRecord.Status.ABSENT) return null;
            if (record.status() != BmsMinimalPackageRecord.Status.PRESENT)
                throw new SecurityException("Authenticated BMS APK location unavailable: " + record.status());
            String cp = record.identity().codePath;
            File cpFile = cp != null && !cp.isEmpty() ? new File(cp) : null;
            File baseApk = (cpFile != null && cpFile.isDirectory()) ? new File(cpFile, "base.apk") : null;
            String apk = (baseApk != null && baseApk.isFile())
                    ? baseApk.getAbsolutePath() : resolveBaseApkPath(cp, pkgName);
            if (apk == null || !new File(apk).isFile())
                throw new IllegalStateException("Installed BMS APK path unreadable");
            return apk;
        }
        if (GmsPackageQueries.foreignCoreCandidate(pkgName, route)) {
            BmsMinimalPackageRecord record = PackageManagerAdapter.readAdmittedPackageMinimalRecord(pkgName, route);
            if (record.status() != BmsMinimalPackageRecord.Status.PRESENT) return null;
            String cp = record.identity().codePath;
            File cpFile = cp != null && !cp.isEmpty() ? new File(cp) : null;
            File baseApk = (cpFile != null && cpFile.isDirectory()) ? new File(cpFile, "base.apk") : null;
            String apk = (baseApk != null && baseApk.isFile())
                    ? baseApk.getAbsolutePath() : resolveBaseApkPath(cp, pkgName);
            return apk != null && new File(apk).isFile() ? apk : null;
        }
        if (!route.admitted() && route.visibility()
                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null
                && !PackageManagerAdapter.isM403Visible(pkgName, route)) {
            return null;
        }
        String cached = sApkPathByPkg.get(pkgName);
        if (cached != null) return cached;
        for (int attempt = 0; attempt < 4; attempt++) {
            final long startEpoch;
            final long startPackageEpoch;
            synchronized (sParsePublicationLock) {
                cached = sApkPathByPkg.get(pkgName);
                if (cached != null) return cached;
                sAdmittedReadsInFlight++;
                startEpoch = sParseEpoch;
                startPackageEpoch = sParsePackageEpochs.getOrDefault(pkgName, 0L);
            }

            try {
                String path = adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName);
                if (path == null) {
                    String json = PackageManagerAdapter.ordinaryApplicationInfoJson(pkgName, route);
                    if (json != null && !json.isEmpty()) {
                        try {
                            JSONObject j = new JSONObject(json);
                            JSONObject ohApp = j.optJSONObject("applicationInfo");
                            String codePath = ohApp != null ? ohApp.optString("codePath", "") : "";
                            path = resolveBaseApkPath(codePath, pkgName);
                        } catch (Throwable t) {
                            AdapterLog.w(TAG, "locateApk(" + pkgName + "): BMS json unreadable: " + t);
                        }
                    }
                }
                // PR-M4b: no unverified D2 discovery here. It located any package's APK for any caller under D2; a core
                // package PR-M4 admits to a non-core caller is read on the admitted route from its verified installation.
                if (path != null && new File(path).isFile()) {
                    synchronized (sParsePublicationLock) {
                        if (startEpoch == sParseEpoch
                                && startPackageEpoch == sParsePackageEpochs.getOrDefault(pkgName, 0L)) {
                            sApkPathByPkg.put(pkgName, path);
                            return path;
                        }
                    }
                    // Generation invalidated while resolving: retry against fresh state
                    // rather than caching the stale path or returning a false null.
                    continue;
                }
                synchronized (sParsePublicationLock) {
                    if (startEpoch != sParseEpoch
                            || startPackageEpoch != sParsePackageEpochs.getOrDefault(pkgName, 0L)) {
                        continue;
                    }
                }
                return null;
            } finally {
                synchronized (sParsePublicationLock) {
                    if (--sAdmittedReadsInFlight == 0) {
                        sParsePackageEpochs.clear();
                    }
                }
            }
        }
        return null;
    }

    /** True when this package is described by an APK we can parse. */
    public static boolean canResolve(String pkgName) {
        return canResolve(pkgName, PackageManagerAdapter.packageReadRoute());
    }

    static boolean canResolve(String pkgName, PackageManagerAdapter.PackageReadRoute route) {
        return locateApk(pkgName, route) != null;
    }

    private record PreinstalledProof(Path path, Map<String, Object> generation, PackageParser.Package parsed) {}
    private static volatile PreinstalledProof sVerifiedPreinstalled;

    /** A preinstalled package claim requires current system APK bytes and verified certificates. */
    static boolean verifiedPreinstalledApk(String packageName) {
        return preinstalledPackage(packageName) != null;
    }

    private static PackageParser.Package preinstalledPackage(String packageName) {
        String configured = adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(packageName);
        if (configured == null) return null;
        Path path = Path.of(configured);
        try {
            Map<String, Object> generation = preinstalledGeneration(path);
            if (!Boolean.TRUE.equals(generation.get("isRegularFile")) || (Long) generation.get("size") == 0)
                return null;
            PreinstalledProof prior = sVerifiedPreinstalled;
            if (prior != null && prior.path().equals(path) && prior.generation().equals(generation))
                return prior.parsed();
            PackageParser.Package parsed = readPreinstalledPackage(path.toFile(), packageName);
            if (parsed == null || !generation.equals(preinstalledGeneration(path))) return null;
            sVerifiedPreinstalled = new PreinstalledProof(path, generation, parsed);
            return parsed;
        } catch (IOException | RuntimeException unavailable) {
            AdapterLog.w(TAG, "Preinstalled APK evidence unavailable for " + packageName);
            return null;
        }
    }

    private static Map<String, Object> preinstalledGeneration(Path path) throws IOException {
        // Include inode and ctime so an atomic replacement or a rewrite with restored mtime
        // cannot use the previous parser object and its verified certificates.
        return Files.readAttributes(path, "unix:dev,ino,size,lastModifiedTime,ctime,isRegularFile",
                LinkOption.NOFOLLOW_LINKS);
    }

    private static PackageParser.Package readPreinstalledPackage(File archive, String packageName) {
        try {
            PackageParser parser = new PackageParser();
            parser.setCallback(sCallback);
            PackageParser.Package parsed = parser.parsePackage(archive, 0, false);
            if (!packageName.equals(parsed.packageName)) return null;
            PackageParser.collectCertificates(parsed, false /* skipVerify */);
            if (parsed.mSigningDetails.signatures == null || parsed.mSigningDetails.signatures.length == 0)
                return null;
            markSystemPartition(parsed.applicationInfo, archive.getPath());
            applySharedLibraries(parsed);
            return parsed;
        } catch (PackageParser.PackageParserException rejected) {
            return null;
        }
    }

    /** True when the intent explicitly targets a package we can parse. */
    public static boolean targetsResolvable(Intent intent) {
        return targetsResolvable(intent, PackageManagerAdapter.packageReadRoute());
    }

    static boolean canResolveForFallback(String pkgName, PackageManagerAdapter.PackageReadRoute route) {
        try {
            return canResolve(pkgName, route);
        } catch (SecurityException | IllegalStateException unverified) {
            if (route.admitted() || GmsPackageQueries.foreignCoreCandidate(pkgName, route)) return true;
            throw unverified;
        }
    }

    static boolean targetsResolvable(Intent intent, PackageManagerAdapter.PackageReadRoute route) {
        String pkg = targetPackage(intent);
        if (pkg == null) return false;
        if (route.visibility() && !PackageManagerAdapter.isM403Visible(pkg, route)) return false;
        try {
            return canResolve(pkg, route);
        } catch (SecurityException | IllegalStateException unverified) {
            if (route.admitted() || GmsPackageQueries.foreignCoreCandidate(pkg, route)) return false;
            throw unverified;
        }
    }

    /**
     * The package an intent resolves in, in ComputerEngine.queryIntentActivitiesInternal's order: an explicit
     * component first (resolved by itself, whatever Intent.getPackage() says), else Intent.getPackage().
     */
    static String targetPackage(Intent intent) {
        if (intent == null) return null;
        if (intent.getComponent() != null) {
            return intent.getComponent().getPackageName();
        }
        return intent.getPackage();
    }

    /**
     * Mirror AOSP's install-time base-APK discovery
     * (ApkLiteParseUtils.parseClusterPackageLite :187-225) on the query side:
     * codePath ending in ".apk" is the monolithic file; a directory is
     * enumerated for its APKs (single -> that one; several -> "base.apk";
     * none -> null).  Never synthesizes "<pkg>.apk" (PI-25).
     */
    private static String resolveBaseApkPath(String codePath, String packageName) {
        if (codePath == null || codePath.isEmpty()) return null;
        if (codePath.endsWith(".apk")) return codePath;
        File[] files = new File(codePath).listFiles();
        if (files == null) return null;
        File onlyApk = null;
        File canonical = null;
        int apkCount = 0;
        for (File f : files) {
            if (f.isFile() && f.getName().endsWith(".apk")) {
                apkCount++;
                onlyApk = f;
                if ("base.apk".equals(f.getName())) canonical = f;
            }
        }
        if (apkCount == 1) return onlyApk.getAbsolutePath();
        if (canonical != null) {
            AdapterLog.i(TAG, "resolveBaseApkPath: " + apkCount + " APKs for "
                    + packageName + "; base.apk is the base, split_*.apk are its splits (#131)");
            return canonical.getAbsolutePath();
        }
        return null;
    }

    // ------------------------------------------------------------------
    // 2. Parse (once per APK)
    // ------------------------------------------------------------------

    /** PackageParser.Callback: the only manifest question the parser asks us. */
    private static final PackageParser.Callback sCallback = new PackageParser.Callback() {
        @Override
        public boolean hasFeature(String feature) {
            boolean answer = PackageManagerAdapter.queryFeature(feature);
            D2ManifestCache.recordFeature(feature, answer);
            return answer;
        }
    };

    static {
        D2ManifestCache.featureSource = PackageManagerAdapter::queryFeature;
    }

    /**
     * Read and verify an APK from the current BMS install generation, without the resolver's package
     * caches; a repeat read of unchanged APK files reuses the verified parse (D2ManifestCache).
     */
    public static PackageParser.Package d2ReadInstalledManifest(PackageManagerAdapter.D2Installation installed) {
        return d2ReadManifest(installed.bundle(), installed.codePath(), installed.version(), true,
                installed.fingerprint());
    }

    public static PackageParser.Package d2ReadPermissionManifest(
            PackageManagerAdapter.D2PermissionPackage installed, boolean verifySigning) {
        return d2ReadManifest(installed.bundle(), installed.path(), installed.version(), verifySigning,
                installed.fingerprint());
    }

    private static final class D2SigningDetailsCache {
        record Key(String baseCodePath, int minimum, List<ApkMemberStamp> stamp) {}
        private static final int CAP = 64;
        private static final Map<Key, SigningDetails> ENTRIES =
                new java.util.LinkedHashMap<>(16, 0.75f, true) {
                    @Override
                    protected boolean removeEldestEntry(Map.Entry<Key, SigningDetails> eldest) {
                        return size() > CAP;
                    }
                };

        static synchronized SigningDetails get(Key key) {
            return ENTRIES.get(key);
        }

        static synchronized void put(Key key, SigningDetails details) {
            ENTRIES.put(key, details);
        }

        static synchronized void remove(Key key) {
            ENTRIES.remove(key);
        }
    }

    /** The legacy parser verifies splits but drops modern signature scheme metadata. */
    public static SigningDetails d2VerifiedSigningDetails(PackageParser.Package apk) {
        try {
            int minimum = ApkSignatureVerifier
                    .getMinimumSignatureSchemeVersionForTargetSdk(apk.applicationInfo.targetSdkVersion);
            if (apk.applicationInfo.isStaticSharedLibrary()) {
                minimum = SigningDetails.SignatureSchemeVersion.SIGNING_BLOCK_V2;
            }
            String path = apk.baseCodePath;
            File baseFile = path == null ? null : new File(path);
            List<ApkMemberStamp> before = baseFile == null ? null : d2ManifestStamp(baseFile);
            java.time.Instant stampedAt = D2ManifestCache.clock.get();
            D2SigningDetailsCache.Key key = before == null ? null
                    : new D2SigningDetailsCache.Key(path, minimum, before);
            boolean racyNow = key != null && D2ManifestCache.racy(before, stampedAt);
            if (racyNow) D2SigningDetailsCache.remove(key);
            SigningDetails details = (key == null || racyNow) ? null : D2SigningDetailsCache.get(key);
            if (details == null) {
                details = verifiedSigningDetails(path, minimum);
                boolean fresh = details != null && key != null
                        && before.equals(d2ManifestStamp(baseFile))
                        && !D2ManifestCache.racy(before, stampedAt)
                        && !D2ManifestCache.racy(before, D2ManifestCache.clock.get());
                if (fresh) {
                    D2SigningDetailsCache.put(key, details);
                }
            }
            return details != null && Signature.areExactMatch(details, apk.mSigningDetails.signatures)
                    ? details : null;
        } catch (RuntimeException | LinkageError failure) {
            return null;
        }
    }

    private static SigningDetails verifiedSigningDetails(String path, int minimum) {
        var checked = ApkSignatureVerifier.verify(ParseTypeImpl.forDefaultParsing(), path, minimum);
        return checked.isSuccess() ? checked.getResult() : null;
    }

    /** Opens and verifies the uncached committed code set; the caller owns the whole set until launch. */
    public static D2ApkSet d2OpenColdstartApks(PackageManagerAdapter.D2Installation installed)
            throws IOException {
        String pin = GmsPackageTrust.corePin(installed.bundle());
        if (!"com.google.android.gms".equals(installed.bundle()) || !pin.equals(installed.fingerprint())) {
            throw new IOException("D2 cold-start signer not pinned");
        }
        D2ApkSet set = new D2ApkSet(new File(installed.codePath()));
        boolean verified = false;
        try {
            Set<String> splits = new HashSet<>();
            ApkLite base = null;
            ArrayMap<String, ApkLite> splitApks = new ArrayMap<>();
            for (var entry : set.members.entrySet()) {
                ParcelFileDescriptor fd = entry.getValue();
                // The FD overload parses the same file the verifier opens through procfs.
                // Certificate collection in parseApkLite's FD overload requires a pathname.
                var result = ApkLiteParseUtils.parseApkLite(ParseTypeImpl.forDefaultParsing(),
                        fd.getFileDescriptor(), entry.getKey().getName(), 0);
                if (!result.isSuccess()) throw new IOException("Unparseable D2 APK");
                var apk = result.getResult();
                // V9 exposes a 32-bit version. A nonzero major version cannot be proven by V9.
                if (!installed.bundle().equals(apk.getPackageName())
                        || apk.getLongVersionCode() != installed.version()
                        || ("base.apk".equals(entry.getKey().getName()) != (apk.getSplitName() == null))
                        || !splits.add(apk.getSplitName())) {
                    throw new IOException("D2 APK set does not match the committed package");
                }
                int minimum = Math.max(SigningDetails.SignatureSchemeVersion.SIGNING_BLOCK_V2,
                        ApkSignatureVerifier.getMinimumSignatureSchemeVersionForTargetSdk(apk.getTargetSdkVersion()));
                SigningDetails details = verifiedSigningDetails("/proc/self/fd/" + fd.getFd(), minimum);
                if (details == null || !pin.equals(uniqueSignerDigest(details.getSignatures()))) {
                    throw new IOException("D2 APK signer not pinned");
                }
                if (apk.getSplitName() == null) base = apk;
                else splitApks.put(apk.getSplitName(), apk);
            }
            if (!splits.contains(null)) throw new IOException("D2 APK set has no base");
            requireColdstartSplits(set.code, base, splitApks);
            set.requireCurrent();
            verified = true;
            return set;
        } finally {
            if (!verified) set.close();
        }
    }

    private static void requireColdstartSplits(File code, ApkLite base, ArrayMap<String, ApkLite> splits)
            throws IOException {
        // Compose the cluster from the already verified descriptors. A second pathname parse could
        // validate a different APK set from the one held by the launcher proof.
        var cluster = ApkLiteParseUtils.composePackageLiteFromApks(ParseTypeImpl.forDefaultParsing(),
                code, base, splits);
        if (!cluster.isSuccess() || !hasRequiredSplitTypes(cluster.getResult(), base)) {
            throw new IOException("D2 APK set is missing required splits");
        }
    }

    private static String uniqueSignerDigest(Signature[] signers) {
        if (signers == null || signers.length != 1) return null;
        try {
            StringBuilder hex = new StringBuilder(64);
            for (byte value : MessageDigest.getInstance("SHA-256").digest(signers[0].toByteArray())) {
                hex.append(Character.forDigit((value & 0xff) >>> 4, 16));
                hex.append(Character.forDigit(value & 15, 16));
            }
            return hex.toString();
        } catch (NoSuchAlgorithmException impossible) {
            throw new AssertionError(impossible);
        }
    }

    public static final class D2ApkSet implements AutoCloseable {
        // OH installs service identity also used by the registered
        // base_bundle_installer.cpp.patch when publishing Android code.
        private static final int INSTALLS_UID = 3060;
        private final File code;
        private final Map<File, FileStamp> observed;
        private final Map<File, ParcelFileDescriptor> members = new LinkedHashMap<>();

        private record FileStamp(long dev, long ino, int mode, int uid, int gid, long size,
                long changed, long changedNs, long modified, long modifiedNs) {
            FileStamp(StructStat s) {
                this(s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid, s.st_size,
                        s.st_ctim.tv_sec, s.st_ctim.tv_nsec, s.st_mtim.tv_sec, s.st_mtim.tv_nsec);
            }
        }

        private D2ApkSet(File code) throws IOException {
            this.code = code;
            boolean complete = false;
            try {
                observed = snapshot();
                for (var entry : observed.entrySet()) {
                    if (!OsConstants.S_ISREG(entry.getValue().mode())) continue;
                    var fd = Os.open(entry.getKey().getPath(), OsConstants.O_RDONLY | OsConstants.O_NOFOLLOW
                            | OsConstants.O_NONBLOCK | OsConstants.O_CLOEXEC, 0);
                    try {
                        if (!entry.getValue().equals(new FileStamp(Os.fstat(fd)))) {
                            throw new IOException("D2 APK changed during open");
                        }
                        members.put(entry.getKey(), ParcelFileDescriptor.dup(fd));
                    } finally {
                        Os.close(fd);
                    }
                }
                complete = true;
            } catch (ErrnoException denied) {
                throw new IOException("D2 APK descriptors unverified", denied);
            } finally {
                if (!complete) close();
            }
        }

        private Map<File, FileStamp> snapshot() throws IOException, ErrnoException {
            if (!code.isAbsolute() || !code.equals(code.getCanonicalFile())) {
                throw new IOException("Noncanonical D2 code path");
            }
            File dir = code.isDirectory() ? code : code.getParentFile();
            if (dir == null || (!code.equals(dir) && !"base.apk".equals(code.getName()))) {
                throw new IOException("D2 code path does not identify a complete APK set");
            }
            Map<File, FileStamp> facts = new LinkedHashMap<>();
            for (File parent = dir; parent != null; parent = parent.getParentFile()) {
                StructStat stat = Os.lstat(parent.getPath());
                if (!OsConstants.S_ISDIR(stat.st_mode) || !installerControlled(stat)) {
                    if (!isSystemDataAncestor(parent, stat)) {
                        throw new IOException("Untrusted D2 APK directory");
                    }
                }
                facts.put(parent, new FileStamp(stat));
            }
            File[] files = dir.listFiles((parent, name) -> name.endsWith(".apk"));
            if (files == null || files.length == 0 || files.length > 128) {
                throw new IOException("Incomplete D2 APK set");
            }
            for (File file : files) {
                StructStat stat = Os.lstat(file.getPath());
                if (!OsConstants.S_ISREG(stat.st_mode) || !installerControlled(stat) || stat.st_size <= 0) {
                    throw new IOException("Untrusted D2 APK file");
                }
                facts.put(file, new FileStamp(stat));
            }
            return facts;
        }

        private static boolean installerControlled(StructStat stat) {
            return (stat.st_uid == 0 || stat.st_uid == INSTALLS_UID) && (stat.st_mode & 0002) == 0
                    && ((stat.st_mode & 0020) == 0 || stat.st_gid == INSTALLS_UID || stat.st_gid == 0);
        }

        private static boolean isSystemDataAncestor(File parent, StructStat stat) {
            // OpenHarmony 7.0 mounts /data and /data/app as 0771 system:system (1000:1000).
            // Every descendant under /data/app/el1/... and every APK file still requires
            // strict root/installs ownership via installerControlled().
            String path = parent.getPath();
            return ("/data".equals(path) || "/data/app".equals(path))
                    && OsConstants.S_ISDIR(stat.st_mode)
                    && stat.st_uid == 1000 && stat.st_gid == 1000
                    && (stat.st_mode & 0002) == 0;
        }

        public void requireCurrent() throws IOException {
            try {
                if (members.isEmpty() || !observed.equals(snapshot())) {
                    throw new IOException("D2 APK set changed");
                }
                for (var entry : members.entrySet()) {
                    if (!observed.get(entry.getKey()).equals(
                            new FileStamp(Os.fstat(entry.getValue().getFileDescriptor())))) {
                        throw new IOException("D2 APK descriptor changed");
                    }
                }
            } catch (ErrnoException denied) {
                throw new IOException("D2 APK generation unverified", denied);
            }
        }

        @Override
        public void close() throws IOException {
            IOException failure = null;
            for (ParcelFileDescriptor fd : members.values()) {
                try {
                    fd.close();
                } catch (IOException closeFailed) {
                    if (failure == null) failure = closeFailed;
                    else failure.addSuppressed(closeFailed);
                }
            }
            members.clear();
            if (failure != null) throw failure;
        }
    }

    /**
     * bmsFingerprint: BMS's recorded signer for this installation. An installation without one (older
     * Android installs) is authenticated from the APK's own signature, so its parse is never reused:
     * each read parses and verifies the APK as it is now (Copilot ruling 12-09, PR-M3-c).
     */
    private static PackageParser.Package d2ReadManifest(String bundle, String path, long version,
            boolean verifySigning, String bmsFingerprint) {
        if (path == null) return null;
        if (bmsFingerprint == null || bmsFingerprint.replace(":", "").isEmpty()) {
            return readManifest(bundle, path, version, verifySigning, false);
        }
        File code = new File(path);
        List<ApkMemberStamp> before = d2ManifestStamp(code);
        java.time.Instant stampedAt = D2ManifestCache.clock.get();
        D2ManifestCache.Key key = before == null ? null
                : new D2ManifestCache.Key(bundle, path, version, verifySigning, before);
        // A racy stamp is never served either (Codex A1): after a clock step back a stamp can lie in the future, and an
        // entry written under it may hide a change that landed in the same coarse tick.
        boolean racyNow = key != null && D2ManifestCache.racy(before, stampedAt);
        if (racyNow) D2ManifestCache.remove(key);   // and never kept for after the clock recovers (Codex R2 A1)
        PackageParser.Package cached = key == null || racyNow ? null : D2ManifestCache.get(key);
        if (cached != null) return cached;
        D2ManifestCache.Recording features = D2ManifestCache.beginRecording();
        PackageParser.Package parsed;
        try {
            parsed = readManifest(bundle, path, version, verifySigning, false);
        } finally {
            D2ManifestCache.endRecording();
        }
        // Kept only if no input moved while it ran: a concurrent reader that stamped the inputs before
        // the change holds this same key, so a parse of the changed APK must not be stored under it.
        // Not kept either: a parse that saw one feature answered both ways (it changed mid-parse), and
        // an overlay, whose eligibility AOSP reads from a system property outside the stamp; nor a racy stamp
        // (an input changed within the last RACY_WINDOW, see D2ManifestCache.racy).
        if (parsed != null && key != null && !features.conflicted && parsed.mOverlayTarget == null
                && before.equals(d2ManifestStamp(code))
                && !D2ManifestCache.racy(before, stampedAt) && !D2ManifestCache.racy(before, D2ManifestCache.clock.get())) {
            D2ManifestCache.put(key, parsed, features.answers);
        }
        return parsed;
    }

    /**
     * Verified D2 manifests: D2 peer authentication, requested-permission and service endpoint checks
     * read one per bind. An entry is reused only while (a) the APK directory and every APK it holds keep
     * the same file key, size, mtime, birth time and ctime, so an added, removed, replaced or rewritten
     * APK (even with the same size and mtime) is parsed again, and (b) every device feature the parse
     * asked about (uses-permission requiredFeature/requiredNotFeature) still has the same answer.
     * Overlays are never kept, and neither is a racy stamp (an input changed within RACY_WINDOW_NANOS of the
     * write). Entries are shared and must be treated as read-only: every current D2
     * caller only reads them. Residual window, as for the uncached read: an APK changed after the stamp
     * is taken but before the entry is used is seen at its stamped state.
     */
    private static final class D2ManifestCache {
        record Key(String bundle, String path, long version, boolean verifySigning,
                List<ApkMemberStamp> stamp) {}
        /**
         * Racy-timestamp rule (git's): kernels before multigrain timestamps (Linux 6.13) move mtime/ctime only on a
         * clock tick (1-10 ms), so an APK added and removed within the tick of the last change leaves every stamp
         * as it was. An entry is therefore never written while any stamped mtime or ctime is less than this before
         * the clock (UR1-M3C-RACY), checked both when the stamp is taken and when the entry would be written: a parse
         * that outlasts the window must not launder a stamp that was racy when it was taken (GLM pre-review B1).
         */
        static final long RACY_WINDOW_NANOS = 100_000_000L;
        /** A stamped time before this is absurd (no APK is that old), so it is racy too (Codex R2 A2). */
        static final java.time.Instant RACY_FLOOR = java.time.Instant.parse("1980-01-01T00:00:00Z");
        /** The clock an entry is written against; injectable for tests. */
        static volatile java.util.function.Supplier<java.time.Instant> clock = java.time.Instant::now;
        /** Applied to every timestamp of a D2 manifest stamp: identity in production, a simulated tick in tests. */
        static volatile java.util.function.UnaryOperator<FileTime> stampTime = time -> time;

        static boolean racy(List<ApkMemberStamp> stamp, java.time.Instant now) {
            for (ApkMemberStamp member : stamp) {
                for (FileTime time : new FileTime[] {member.modified(), member.ctime()}) {
                    // Never throws (GLM B2, Codex A2): an absurd timestamp (Instant.MAX) is racy, so the parse that was
                    // read is still returned, just not kept.
                    try {
                        if (time == null || time.toInstant().isBefore(RACY_FLOOR)
                                || time.toInstant().plusNanos(RACY_WINDOW_NANOS).isAfter(now)) {
                            return true;   // too recent, or in the future
                        }
                    } catch (java.time.DateTimeException | ArithmeticException absurd) {
                        return true;
                    }
                }
            }
            return false;
        }
        private record Cached(PackageParser.Package parsed, Map<String, Boolean> features) {}
        private static final int MAX = 64;
        private static final int MAX_UNSIGNED = 512;
        private static final int MAX_ADMITTED_SIGNED = 512;
        private static final Map<Key, Cached> ENTRIES =
                new java.util.LinkedHashMap<>(16, 0.75f, true) {
                    @Override
                    protected boolean removeEldestEntry(Map.Entry<Key, Cached> eldest) {
                        return size() > MAX;
                    }
                };
        private static final Map<Key, Cached> UNSIGNED_ENTRIES =
                new java.util.LinkedHashMap<>(64, 0.75f, true) {
                    @Override
                    protected boolean removeEldestEntry(Map.Entry<Key, Cached> eldest) {
                        return size() > MAX_UNSIGNED;
                    }
                };
        private static final Map<Key, Cached> ADMITTED_SIGNED_ENTRIES =
                new java.util.LinkedHashMap<>(64, 0.75f, true) {
                    @Override
                    protected boolean removeEldestEntry(Map.Entry<Key, Cached> eldest) {
                        return size() > MAX_ADMITTED_SIGNED;
                    }
                };

        private static Map<Key, Cached> mapFor(Key key) {
            return key.verifySigning() ? ENTRIES : UNSIGNED_ENTRIES;
        }
        static final class Recording {
            final Map<String, Boolean> answers = new java.util.TreeMap<>();
            boolean conflicted;
        }
        private static final ThreadLocal<Recording> RECORDING = new ThreadLocal<>();
        /** The live feature answer; until the resolver sets it, an entry that asked about a feature is not reused. */
        static volatile java.util.function.Predicate<String> featureSource;

        static Recording beginRecording() {
            Recording recording = new Recording();
            RECORDING.set(recording);
            return recording;
        }

        static void endRecording() {
            RECORDING.remove();
        }

        /** Called by the parser callback with each answer it gives during a recorded parse. */
        static void recordFeature(String feature, boolean answer) {
            Recording recording = RECORDING.get();
            if (recording == null) return;
            Boolean previous = recording.answers.putIfAbsent(feature, answer);
            if (previous != null && previous != answer) recording.conflicted = true;
        }

        private static PackageParser.Package verifyCachedFeatures(Cached entry) {
            if (entry == null) return null;
            java.util.function.Predicate<String> source = featureSource;
            for (Map.Entry<String, Boolean> asked : entry.features().entrySet()) {
                if (source == null || source.test(asked.getKey()) != asked.getValue()) return null;
            }
            return entry.parsed();
        }

        static PackageParser.Package get(Key key) {
            Cached entry;
            synchronized (D2ManifestCache.class) {
                entry = mapFor(key).get(key);
            }
            return verifyCachedFeatures(entry);
        }

        static synchronized void put(Key key, PackageParser.Package parsed, Map<String, Boolean> features) {
            mapFor(key).put(key, new Cached(parsed, Map.copyOf(features)));
        }

        static synchronized void remove(Key key) {
            mapFor(key).remove(key);
            ADMITTED_SIGNED_ENTRIES.remove(key);
        }

        static PackageParser.Package getAdmitted(Key key) {
            Cached entry;
            synchronized (D2ManifestCache.class) {
                entry = ADMITTED_SIGNED_ENTRIES.get(key);
            }
            return verifyCachedFeatures(entry);
        }

        static synchronized void promoteToAdmitted(Key key) {
            if (key == null || !key.verifySigning()) return;
            Cached entry = ENTRIES.get(key);
            if (entry != null) {
                ADMITTED_SIGNED_ENTRIES.put(key, entry);
            }
        }

        static synchronized void removeAdmitted(Key key) {
            ADMITTED_SIGNED_ENTRIES.remove(key);
        }
    }

    /**
     * What a D2 read parses: the APK directory entry, then every *.apk in it (a directory path, or an APK
     * file path with its siblings). Null (read uncached) if unreadable, if the path is not absolute and
     * normal, if there is no APK, or if a file path is not itself one of the stamped APKs.
     */
    private static List<ApkMemberStamp> d2ManifestStamp(File code) {
        try {
            if (!code.isAbsolute() || !code.toPath().normalize().equals(code.toPath())) return null;
            File dir = code.isDirectory() ? code : code.getParentFile();
            List<ApkMemberStamp> members = apkClusterStamp(new File(dir, "base.apk"));
            if (members.isEmpty()) return null;
            if (dir != code && members.stream().noneMatch(member -> member.name().equals(code.getName()))) {
                return null;
            }
            Path dirPath = dir.toPath();
            BasicFileAttributes attrs = Files.readAttributes(dirPath, BasicFileAttributes.class);
            List<ApkMemberStamp> stamp = new ArrayList<>(members.size() + 1);
            java.util.function.UnaryOperator<FileTime> tick = D2ManifestCache.stampTime;
            stamp.add(new ApkMemberStamp(".", attrs.fileKey(), attrs.size(), tick.apply(attrs.lastModifiedTime()),
                    tick.apply(attrs.creationTime()), tick.apply(readCtime(dirPath))));
            for (ApkMemberStamp member : members) {
                stamp.add(new ApkMemberStamp(member.name(), member.key(), member.size(), tick.apply(member.modified()),
                        tick.apply(member.created()), tick.apply(member.ctime())));
            }
            return stamp;
        } catch (IOException | RuntimeException unreadable) {
            return null;
        }
    }

    private static PackageParser.Package readManifest(String bundle, String path, long version,
            boolean verifySigning, boolean fullVersion) {
        try {
            File code = new File(path);
            if (!code.isAbsolute() || !code.toPath().normalize().equals(code.toPath())) return null;
            List<ApkMemberStamp> stamp = null;
            java.time.Instant t0 = null;
            D2ManifestCache.Key cacheKey = null;
            if (fullVersion) {
                stamp = d2ManifestStamp(code);
                t0 = D2ManifestCache.clock.get();
                cacheKey = stamp == null ? null
                        : new D2ManifestCache.Key(bundle, path, version, verifySigning, stamp);
                boolean racy = cacheKey != null && D2ManifestCache.racy(stamp, t0);
                if (racy) {
                    D2ManifestCache.remove(cacheKey);
                } else if (cacheKey != null) {
                    PackageParser.Package cached = D2ManifestCache.get(cacheKey);
                    if (cached != null && cached.getLongVersionCode() == version) return cached;
                }
            }
            D2ManifestCache.Recording rec = fullVersion ? D2ManifestCache.beginRecording() : null;
            PackageParser.Package parsed;
            try {
                PackageParser parser = new PackageParser();
                parser.setCallback(sCallback);
                parsed = parser.parsePackage(code, 0, false);
                long parsedVersion = fullVersion ? parsed.getLongVersionCode()
                        : Integer.toUnsignedLong(parsed.mVersionCode);
                if (!bundle.equals(parsed.packageName) || version != parsedVersion) return null;
                if (verifySigning) PackageParser.collectCertificates(parsed, false);
            } finally {
                if (rec != null) D2ManifestCache.endRecording();
            }
            if (fullVersion && cacheKey != null && !rec.conflicted && null == parsed.mOverlayTarget
                    && stamp.equals(d2ManifestStamp(code))
                    && !D2ManifestCache.racy(stamp, t0)) {
                java.time.Instant t1 = D2ManifestCache.clock.get();
                if (!D2ManifestCache.racy(stamp, t1)) {
                    D2ManifestCache.put(cacheKey, parsed, rec.answers);
                }
            }
            return parsed;
        } catch (PackageParser.PackageParserException | RuntimeException failure) {
            return null;
        }
    }

    private record ApkMemberStamp(String name, Object key, long size, FileTime modified,
            FileTime created, FileTime ctime) {}

    private static FileTime readCtime(Path path) throws IOException {
        Object value = Files.getAttribute(path, "unix:ctime");
        if (!(value instanceof FileTime)) {
            throw new IOException("POSIX ctime unavailable: " + path);
        }
        return (FileTime) value;
    }

    private static List<ApkMemberStamp> apkClusterStamp(File base) throws IOException {
        File[] files = base.getParentFile().listFiles((dir, name) -> name.endsWith(".apk"));
        if (files == null) throw new IOException("Cannot read APK directory: " + base.getParent());
        Arrays.sort(files);
        List<ApkMemberStamp> stamps = new ArrayList<>(files.length);
        for (File file : files) {
            Path path = file.toPath();
            BasicFileAttributes attrs = Files.readAttributes(path, BasicFileAttributes.class);
            if (!attrs.isRegularFile() || !Files.isReadable(path)) {
                throw new IOException("Unreadable APK: " + file);
            }
            stamps.add(new ApkMemberStamp(file.getName(), attrs.fileKey(), attrs.size(),
                    attrs.lastModifiedTime(), attrs.creationTime(), readCtime(path)));
        }
        return stamps;
    }

    private static void inheritSplitAliasDocumentMode(PackageParser.Package pkg) {
        // ParsedActivityImpl.makeAlias copies the document mode. The legacy
        // PackageParser copies other target launch fields but omits this one.
        var modes = new HashMap<String, Integer>();
        for (PackageParser.Activity activity : pkg.activities) {
            ActivityInfo info = activity.info;
            Integer targetMode = modes.get(info.targetActivity);
            int mode = targetMode == null ? info.documentLaunchMode : targetMode;
            if (targetMode != null && info.splitName != null) info.documentLaunchMode = mode;
            modes.putIfAbsent(info.name, mode);
        }
    }

    private static void dropClusterCache(File base) {
        synchronized (sParsePublicationLock) {
            String path = base.getPath();
            PackageParser.Package old = sParsed.remove(path);
            if (old != null) {
                sDevicePaths.remove(old.packageName);
                synchronized (sCertsFailed) {
                    sCertsFailed.remove(old);
                }
            }
            sParseFailed.remove(path);
            sApkClusters.remove(path);
            invalidateIsolatedSplits(base.getParent());
        }
    }

    private static String cachePath(String apkPath) {
        try {
            return new File(apkPath).getAbsoluteFile().toPath().normalize().toString();
        } catch (java.nio.file.InvalidPathException failure) {
            return null;
        }
    }

    private static void validateCluster(File dir, File base, PackageParser.Package parsed) throws Exception {
        // The legacy parser produces PackageParser.Package for existing callers.
        // Check modern manifest rules (including SDK 31+ exported) first.
        var metrics = new android.util.DisplayMetrics();
        metrics.setToDefaults();
        var validator = new com.android.internal.pm.pkg.parsing.ParsingPackageUtils(
                null, metrics, List.of(), PlatformPackage.parsingCallback(sCallback::hasFeature));
        var validation = validator.parsePackage(ParseTypeImpl.forParsingWithoutPlatformCompat(), dir, 0);
        if (validation.isError()) {
            throw new IllegalStateException("Invalid APK cluster: " + validation.getErrorMessage());
        }
        if (!base.getPath().equals(validation.getResult().getBaseApkPath())) {
            throw new IllegalStateException("Validated cluster base differs from " + base);
        }
        // The modern parser applies the platform's manifest feature flags.
        // Keep only split activities and filters it actually returned.
        var modernActivities = validation.getResult().getActivities();
        parsed.activities.removeIf(activity -> {
            if (activity.info.splitName == null) return false;
            for (var modern : modernActivities) {
                if (!activity.className.equals(modern.getName())) continue;
                activity.info.exported = modern.isExported();
                activity.intents.removeIf(filter -> modern.getIntents().stream()
                        .noneMatch(intent -> IntentFilter.filterEquals(filter, intent.getIntentFilter())));
                return false;
            }
            return true;
        });
        var modernPackage = validation.getResult();
        parsed.services.removeIf(service -> service.info.splitName != null
                && modernPackage.getServices().stream().noneMatch(s -> service.className.equals(s.getName())));
        parsed.receivers.removeIf(receiver -> receiver.info.splitName != null
                && modernPackage.getReceivers().stream().noneMatch(r -> receiver.className.equals(r.getName())));
        parsed.providers.removeIf(provider -> provider.info.splitName != null
                && modernPackage.getProviders().stream().noneMatch(p -> provider.className.equals(p.getName())));
    }

    public static PackageParser.Package parseApk(String apkPath) {
        return parseApk(apkPath, false);
    }

    private static PackageParser.Package parseApk(String apkPath, boolean knownOnly) {
        if (apkPath == null) return null;
        apkPath = cachePath(apkPath);
        if (apkPath == null) return null;
        final File base = new File(apkPath);
        boolean watchCluster = "base.apk".equals(base.getName());
        final long startEpoch, startPathEpoch;
        final Object parseLock;
        synchronized (sParsePublicationLock) {
            if (knownOnly && !sKnownClusters.contains(apkPath) && !sParsed.containsKey(apkPath)) return null;
            startEpoch = sParseEpoch;
            startPathEpoch = sParsePathEpochs.getOrDefault(apkPath, 0L);
            parseLock = sParseLocks.computeIfAbsent(apkPath, ignored -> new Object());
        }
        PackageParser.Package cached = sParsed.get(apkPath);
        if (!watchCluster) {
            if (cached != null || sParseFailed.contains(apkPath)) return cached;
        } else if (cached != null) {
            List<ApkMemberStamp> expected = sApkClusters.get(apkPath);
            try {
                if (apkClusterStamp(base).equals(expected)
                        && cached == sParsed.get(apkPath) && expected == sApkClusters.get(apkPath)) {
                    return cached;
                }
            } catch (IOException | SecurityException failure) {
                // Invalidate under this path's parse lock.
            }
        }
        synchronized (parseLock) {
            synchronized (sParsePublicationLock) {
                if (startEpoch != sParseEpoch ||
                        startPathEpoch != sParsePathEpochs.getOrDefault(apkPath, 0L)) return null;
            }
            List<ApkMemberStamp> before;
            try {
                before = watchCluster ? apkClusterStamp(base) : List.of();
            } catch (IOException | SecurityException failure) {
                dropClusterCache(base);
                AdapterLog.e(TAG, "[RESOLVE] cluster unreadable: " + failure);
                return null;
            }
            if (watchCluster && !before.equals(sApkClusters.get(apkPath))) {
                dropClusterCache(base);
                sApkClusters.put(apkPath, before);
            }
            PackageParser.Package pkg = sParsed.get(apkPath);
            if (pkg != null) return pkg;
            if (sParseFailed.contains(apkPath)) return null;
            try {
                PackageParser parser = new PackageParser();
                parser.setCallback(sCallback);
                long t0 = android.os.SystemClock.uptimeMillis();
                File input = base;
                if (before.stream().anyMatch(member -> member.name().startsWith("split_"))) {
                    input = base.getParentFile();
                } else if (watchCluster) {
                    var lite = android.content.pm.parsing.ApkLiteParseUtils.parseApkLite(
                            ParseTypeImpl.forParsingWithoutPlatformCompat(), base, 0);
                    if (lite.isError() || lite.getResult() == null || lite.getResult().isSplitRequired()) {
                        throw new IsolatedSplitsFailure("required APK members are absent");
                    }
                }
                PackageParser.Package parsed = parser.parsePackage(input, 0, false);
                if (!input.equals(base)) {
                    // The legacy parser reports baseCodePath before PMS assigns sourceDir.
                    if (!base.getPath().equals(parsed.baseCodePath)
                            || (parsed.applicationInfo.sourceDir != null
                                    && !base.getPath().equals(parsed.applicationInfo.sourceDir))) {
                        throw new IllegalStateException("Cluster base differs from " + base);
                    }
                    parsed.applicationInfo.sourceDir = base.getPath();
                    parsed.applicationInfo.publicSourceDir = base.getPath();
                    inheritSplitAliasDocumentMode(parsed);
                }
                boolean isolated = (parsed.applicationInfo.privateFlags & ApplicationInfo.PRIVATE_FLAG_ISOLATED_SPLIT_LOADING) != 0;
                boolean hasSplitComponents = parsed.activities.stream().anyMatch(a -> a.info.splitName != null)
                        || parsed.receivers.stream().anyMatch(r -> r.info.splitName != null)
                        || parsed.services.stream().anyMatch(s -> s.info.splitName != null)
                        || parsed.providers.stream().anyMatch(p -> p.info.splitName != null);
                if (!input.equals(base) && (isolated || hasSplitComponents)) validateCluster(input, base, parsed);
                if (isolated) {
                    if (!input.equals(base)) {
                        IsolatedSplits wiring = isolatedSplitsFor(base.getParent());
                        if (wiring.failure != null) throw new IsolatedSplitsFailure(wiring.failure);
                    }
                } else if (!input.equals(base)) {
                    var lite = android.content.pm.parsing.ApkLiteParseUtils.parseClusterPackageLite(
                            ParseTypeImpl.forParsingWithoutPlatformCompat(), input, 0);
                    if (lite.isError() || lite.getResult() == null || !hasRequiredSplitTypes(lite.getResult())) {
                        throw new IsolatedSplitsFailure("required split types are absent");
                    }
                }
                markSystemPartition(parsed.applicationInfo, apkPath);
                applySharedLibraries(parsed);
                long dt = android.os.SystemClock.uptimeMillis() - t0;
                AdapterLog.i(TAG, "[RESOLVE] parsed " + apkPath + " (" + parsed.packageName
                        + ") in " + dt + "ms: " + parsed.activities.size() + " activities, "
                        + parsed.services.size() + " services, "
                        + parsed.providers.size() + " providers, "
                        + parsed.receivers.size() + " receivers");
                if (watchCluster && !before.equals(apkClusterStamp(base))) {
                    dropClusterCache(base);
                    AdapterLog.e(TAG, "[RESOLVE] cluster changed while parsing: " + base);
                    return null;
                }
                synchronized (sParsePublicationLock) {
                    if (startEpoch != sParseEpoch ||
                            startPathEpoch != sParsePathEpochs.getOrDefault(apkPath, 0L)) return null;
                    if (watchCluster) sKnownClusters.add(apkPath);
                    sParsed.put(apkPath, parsed);
                    return parsed;
                }
            } catch (Throwable t) {
                if (watchCluster) {
                    // An install may have changed again during either parser.
                    // Let the next lookup observe that generation afresh.
                    invalidateIsolatedSplits(base.getParent());
                } else {
                    synchronized (sParsePublicationLock) {
                        if (startEpoch == sParseEpoch
                                && startPathEpoch == sParsePathEpochs.getOrDefault(apkPath, 0L)) {
                            sParseFailed.add(apkPath);
                        }
                    }
                }
                AdapterLog.e(TAG, "[RESOLVE] parse FAILED for " + apkPath + ": " + t);
                return null;
            }
        }
    }

    /**
     * PMS derives FLAG_SYSTEM from the install partition, not from the manifest,
     * and does it at scan time, before anything is generated from the package
     * (ScanPackageUtils.applyPolicy: SCAN_AS_SYSTEM -> setSystem(true); the
     * system dirs are scanned with SCAN_AS_SYSTEM, InitAppsHelper).  parseApk
     * therefore marks the parsed ApplicationInfo, which every parsed component
     * shares: a generate*Info copy (GET_META_DATA ...) inherits the flag, and
     * MATCH_SYSTEM_ONLY (Package.isMatch -> isSystem) sees a preinstalled APK
     * as system on the first query of the process, not only after
     * applyDevicePaths has normalized the shared object (R-ADP-056).
     * It matters for more than matching: LoadedApk.createOrUpdateClassLoaderLocked
     * treats a system app as bundled and gives its ClassLoader a *shared* linker
     * namespace (clns-shared-N) that sees every platform library -- the
     * preinstalled WebView provider needs that for libwebviewchromium_plat_support.so.
     * AOSP also counts /vendor, /odm, /oem, /product and /system_ext as system
     * partitions (PackagePartitions.SYSTEM_PARTITIONS), but none of them holds
     * Android APKs on OH today, so only /system/ is marked.
     */
    static void markSystemPartition(ApplicationInfo ai, String apk) {
        if (ai != null && isSystemPartition(apk)) {
            ai.flags |= ApplicationInfo.FLAG_SYSTEM;
        }
    }

    static boolean isSystemPartition(String apk) {
        return apk != null && apk.startsWith("/system/");
    }

    /**
     * The legacy parse of a package's APK.  Never framework-res: PackageParser rejects its permission definitions
     * (PlatformPackage), so "android" is answered by PlatformPackage and has no PackageParser.Package -- its
     * components are not offered to component / intent queries.
     */
    private static PackageParser.Package getParsedPackage(String pkgName) {
        return getParsedPackage(pkgName, PackageManagerAdapter.packageReadRoute());
    }

    private static PackageParser.Package getParsedPackage(String pkgName, PackageManagerAdapter.PackageReadRoute route) {
        if (route.visibility() && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) != null)
            return preinstalledPackage(pkgName);
        String apk = locateApk(pkgName, route);
        return apk != null && !FRAMEWORK_RES.equals(apk) ? parseApk(apk) : null;
    }

    // ------------------------------------------------------------------
    // Shared libraries (R-ADP-076)
    // ------------------------------------------------------------------

    /** The <library> declarations of this device (SystemConfig reads etc/permissions; ours is under /system/android). */
    static final String PERMISSIONS_DIR = "/system/android/etc/permissions";
    private static volatile java.util.Map<String, SharedLibraryLogic.Entry> sLibraries;
    private static volatile java.util.Map<String, android.content.pm.SharedLibraryInfo> sLibraryInfos;

    /**
     * The device's shared libraries, read once per process: every *.xml of PERMISSIONS_DIR, platform.xml last (as
     * SystemConfig.readPermissions defers it); a library whose file does not exist is absent.
     */
    static java.util.Map<String, SharedLibraryLogic.Entry> libraries() {
        java.util.Map<String, SharedLibraryLogic.Entry> m = sLibraries;
        if (m != null) return m;
        synchronized (AndroidPackageResolver.class) {
            if (sLibraries != null) return sLibraries;
            java.util.Map<String, SharedLibraryLogic.Entry> out = new java.util.LinkedHashMap<>();
            java.util.List<String> log = new ArrayList<>();
            File[] files = new File(PERMISSIONS_DIR).listFiles((d, n) -> n.endsWith(".xml"));
            if (files != null) {
                java.util.Arrays.sort(files, (a, b) -> a.getName().equals("platform.xml") ? 1
                        : b.getName().equals("platform.xml") ? -1 : a.getName().compareTo(b.getName()));
                for (File f : files) {
                    try {
                        String xml = new String(java.nio.file.Files.readAllBytes(f.toPath()),
                                java.nio.charset.StandardCharsets.UTF_8);
                        SharedLibraryLogic.readLibraries(xml, android.os.Build.VERSION.SDK_INT,
                                p -> new File(p).exists(), out, log);
                    } catch (java.io.IOException | RuntimeException e) {
                        AdapterLog.w(TAG, "[RESOLVE] " + f + " unreadable: " + e);
                    }
                }
            }
            for (String l : log) AdapterLog.i(TAG, "[RESOLVE] " + l);
            AdapterLog.i(TAG, "[RESOLVE] shared libraries on this device: " + out.keySet());
            // builtin SharedLibraryInfo per library; dependencies attached only when present (PMS :2215-2237)
            java.util.Map<String, android.content.pm.SharedLibraryInfo> infos = new java.util.LinkedHashMap<>();
            for (SharedLibraryLogic.Entry e : out.values()) {
                infos.put(e.name, new android.content.pm.SharedLibraryInfo(e.file, null, null, e.name,
                        android.content.pm.SharedLibraryInfo.VERSION_UNDEFINED,
                        android.content.pm.SharedLibraryInfo.TYPE_BUILTIN,
                        new android.content.pm.VersionedPackage(PLATFORM_PACKAGE, 0L), null, null, false));
            }
            for (SharedLibraryLogic.Entry e : out.values()) {
                for (SharedLibraryLogic.Entry d : SharedLibraryLogic.presentDependencies(e, out)) {
                    infos.get(e.name).addDependency(infos.get(d.name));
                }
            }
            sLibraryInfos = java.util.Collections.unmodifiableMap(infos);
            sLibraries = java.util.Collections.unmodifiableMap(out);
            return sLibraries;
        }
    }

    /** The builtin SharedLibraryInfo of each library (getSharedLibraries / the package's usesLibraryInfos). */
    static java.util.Map<String, android.content.pm.SharedLibraryInfo> libraryInfos() {
        libraries();
        return sLibraryInfos;
    }

    /**
     * What PMS does at scan (PackageBackwardCompatibility, then SharedLibrariesImpl): the package's requested
     * libraries adjusted, resolved against this device's, and set on the parsed package -- usesLibraryFiles /
     * usesLibraryInfos, which PackageParser.generateApplicationInfo copies into sharedLibraryFiles /
     * sharedLibraryInfos for GET_SHARED_LIBRARY_FILES (LoadedApk builds the class loader from them).  A required
     * library this device lacks: AOSP refuses the install; this app is installed already, so it runs without it
     * ([PARTIAL] naming the library).
     */
    static void applySharedLibraries(PackageParser.Package pkg) {
        java.util.Map<String, SharedLibraryLogic.Entry> libs = libraries();
        SharedLibraryLogic.Requested r = new SharedLibraryLogic.Requested(pkg.usesLibraries, pkg.usesOptionalLibraries);
        boolean isSystem = (pkg.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
        SharedLibraryLogic.update(r, pkg.applicationInfo.targetSdkVersion, isSystem, android.os.Build.VERSION.SDK_INT, libs);
        SharedLibraryLogic.Resolution res = SharedLibraryLogic.resolve(r, libs);
        pkg.usesLibraries = r.required.isEmpty() ? null : new ArrayList<>(r.required);
        pkg.usesOptionalLibraries = r.optional.isEmpty() ? null : new ArrayList<>(r.optional);
        pkg.usesLibraryFiles = res.files.isEmpty() ? null : res.files.toArray(new String[0]);
        if (res.libraries.isEmpty()) {
            pkg.usesLibraryInfos = null;
        } else {
            ArrayList<android.content.pm.SharedLibraryInfo> infos = new ArrayList<>();
            for (SharedLibraryLogic.Entry e : res.libraries) infos.add(libraryInfos().get(e.name));
            pkg.usesLibraryInfos = infos;
        }
        for (String missing : res.missingRequired) {
            AdapterLog.partial(TAG, "R-ADP-076 " + pkg.packageName + " requires shared library " + missing
                    + ", which this device does not have: runs without it (AOSP refuses such an install)");
        }
    }

    // ------------------------------------------------------------------
    // Permission facts for NormalPermissionPolicy (R-ADP-060)
    // ------------------------------------------------------------------

    /** The platform's permission definitions: framework-res.apk on this device (apk_installer.cpp:434, 542). */
    public static final String FRAMEWORK_RES = "/system/android/framework/framework-res.apk";

    /**
     * framework-res.apk's permission definitions, name -> protectionLevel (duplicates merged by
     * NormalPermissionPolicy.mergeDefinition), read once per process from PlatformPackage's parse (AOSP's
     * PackageParser2: the legacy parser rejects framework-res).  The parse does not join the parsed-package cache,
     * so it never reaches implicit lookups; it needs no signature.  A missing or unparsable file gives an empty map,
     * so nothing is granted (fail closed).
     */
    public static java.util.Map<String, Integer> frameworkPermissionLevels() {
        return PlatformPackage.permissionLevels();
    }

    // ------------------------------------------------------------------
    // The platform package "android" (R-ADP-062)
    // ------------------------------------------------------------------

    /** The platform package: framework-res.apk (PMS scans /system/framework, InitAppsHelper.java:358, 374-375). */
    public static final String PLATFORM_PACKAGE = "android";
    /** android.uid.system (framework-res AndroidManifest.xml: android:sharedUserId) */
    static final int SYSTEM_UID = 1000;

    /**
     * locateApk("android"): framework-res.apk when its certificates verify (compile_fw_res.sh signs it with AOSP's
     * platform test key; PlatformPackage parses it as AOSP does).  An unsigned or unparsable file leaves "android"
     * unresolved (NameNotFoundException) and says so once: never a made-up signature.
     */
    static String platformApk() {
        return PlatformPackage.signed() != null ? FRAMEWORK_RES : null;
    }

    /**
     * applyDevicePaths for the platform package (true when apk is framework-res): what PMS gives it -- uid
     * SYSTEM_UID, dataDir /data/system with no DE / CE dirs (PackageInfoUtils.java:1149-1151 returns before
     * assigning them), FLAG_SYSTEM and FLAG_PERSISTENT (PackageInfoUtils.java:1015, 1034), PRIVATE_FLAG_PRIVILEGED
     * (a privileged system dir, InitAppsHelper.java:374-375; PackageInfoUtils.java:1076).  There is no OH bundle
     * behind it, so nothing is asked of BMS.
     */
    static boolean applyPlatformPaths(ApplicationInfo ai, String apk) {
        if (!FRAMEWORK_RES.equals(apk)) return false;
        ai.uid = SYSTEM_UID;
        ai.dataDir = "/data/system";
        ai.deviceProtectedDataDir = null;
        ai.credentialProtectedDataDir = null;
        if (ai.sourceDir == null) ai.sourceDir = apk;
        if (ai.publicSourceDir == null) ai.publicSourceDir = apk;
        ai.flags |= ApplicationInfo.FLAG_INSTALLED | ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_PERSISTENT;
        ai.privateFlags |= ApplicationInfo.PRIVATE_FLAG_PRIVILEGED;
        return true;
    }

    /**
     * Parsed packages for implicit lookups (intent filters, content authorities): framework-res is left out.  Its
     * components run in system_server, never in an app process.  Since B2 framework-res never reaches the legacy
     * parse at all (getParsedPackage; PlatformPackage answers "android"), so the filter is defensive only.
     */
    private static ForeignCandidate parseAdmittedForeignCandidate(
            BmsMinimalPackageRecord before, PackageManagerAdapter.PackageReadRoute route) {
        if (before == null || before.status() != BmsMinimalPackageRecord.Status.PRESENT) return null;
        BmsInstallationIdentity identity = before.identity();
        String canonicalCode = cachePath(identity.codePath);
        if (canonicalCode == null) return null;
        try {
            List<ApkMemberStamp> beforeCluster = admittedApkStamp(canonicalCode);
            File codeFile = new File(identity.codePath);
            File baseFile = codeFile.isDirectory() ? new File(codeFile, "base.apk") : codeFile;
            if (beforeCluster.stream().noneMatch(member -> member.name().startsWith("split_"))
                    && "base.apk".equals(baseFile.getName())) {
                var lite = android.content.pm.parsing.ApkLiteParseUtils.parseApkLite(
                        ParseTypeImpl.forParsingWithoutPlatformCompat(), baseFile, 0);
                if (lite.isError() || lite.getResult() == null || lite.getResult().isSplitRequired()) {
                    return null;
                }
            }
            byte[] preVerifiedSig = GmsModernMetadata.cachedVerifiedForeignSignerBytes(
                    identity, before.versionCode());
            PackageParser.Package parsed;
            byte[] sigBytes;
            if (preVerifiedSig != null) {
                parsed = d2ReadManifest(identity.packageName, identity.codePath,
                        before.versionCode(), false, identity.signerFingerprint);
                if (parsed == null) return null;
                sigBytes = preVerifiedSig;
            } else {
                parsed = d2ReadManifest(identity.packageName, identity.codePath,
                        before.versionCode(), true, identity.signerFingerprint);
                if (parsed == null || parsed.mSigningDetails.signatures == null
                        || parsed.mSigningDetails.signatures.length != 1) {
                    return null;
                }
                sigBytes = parsed.mSigningDetails.signatures[0].toByteArray();
            }
            if (!beforeCluster.equals(admittedApkStamp(canonicalCode))) return null;
            byte[] digest = java.security.MessageDigest.getInstance("SHA-256")
                    .digest(sigBytes);
            StringBuilder signerHex = new StringBuilder();
            for (byte b : digest) signerHex.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
            if (!signerHex.toString().equals(identity.signerFingerprint)) return null;
            before.requireSame(GmsPackageQueries.admittedForeignRecord(identity.packageName, route));
            return new ForeignCandidate(parsed, before, beforeCluster);
        } catch (Exception unverified) {
            return null;
        }
    }

    private static boolean foreignSplitSnapshotCurrent(ForeignCandidate fc) {
        if (fc == null || fc.record() == null || fc.record().status() != BmsMinimalPackageRecord.Status.PRESENT) {
            return false;
        }
        String canonicalCode = cachePath(fc.record().identity().codePath);
        if (canonicalCode == null) return false;
        try {
            return fc.clusterStamp().equals(admittedApkStamp(canonicalCode));
        } catch (Exception unverified) {
            return false;
        }
    }

    private static List<PackageParser.Package> implicitCandidates(PackageManagerAdapter.PackageReadRoute route) {
        List<PackageParser.Package> out = new ArrayList<>();
        if (PackageManagerAdapter.isCrossUserQuery(route)) return out;
        Set<String> seenPackages = new HashSet<>();
        String webviewPath = route.visibility()
                ? adapter.webview.PreinstalledApkInfoBuilder.WEBVIEW_APK_PATH : null;
        Set<String> paths = new HashSet<>(sKnownClusters);
        paths.addAll(sParsed.keySet());
        List<PackageParser.Package> parsedFromPaths = new ArrayList<>();
        for (String path : paths) {
            if (FRAMEWORK_RES.equals(path) || path.equals(webviewPath)) continue;
            PackageParser.Package current = parseApk(path, true);
            if (current == null) continue;
            if (GmsPackageQueries.foreignCoreCandidate(current.packageName, route)) continue;
            parsedFromPaths.add(current);
        }
        Set<String> pathBatch = null;
        if (route.visibility() && parsedFromPaths.size() > 1) {
            List<String> cand = new ArrayList<>(parsedFromPaths.size());
            for (PackageParser.Package p : parsedFromPaths) {
                if (p.packageName != null) cand.add(p.packageName);
            }
            pathBatch = GmsPackageQueries.batchVisibleLocalCore(cand, route);
        }
        for (PackageParser.Package current : parsedFromPaths) {
            if (route.visibility()) {
                if (pathBatch != null) {
                    if (current.packageName == null || !pathBatch.contains(current.packageName)) continue;
                } else {
                    try {
                        if (!PackageManagerAdapter.isM403Visible(current.packageName, route)) continue;
                    } catch (SecurityException | IllegalStateException unavailable) {
                        continue;
                    }
                }
            }
            out.add(current);
            if (current.packageName != null) seenPackages.add(current.packageName);
        }
        if (webviewPath != null && sVerifiedPreinstalled != null) {
            boolean webviewVisible = true;
            if (route.visibility()) {
                try {
                    webviewVisible = PackageManagerAdapter.isM403Visible(
                            adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE, route);
                } catch (SecurityException | IllegalStateException unavailable) {
                    webviewVisible = false;
                }
            }
            if (webviewVisible) {
                PackageParser.Package webview = preinstalledPackage(adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE);
                if (webview != null) out.add(webview);
                if (webview != null) seenPackages.add(webview.packageName);
            }
        }
        if (route.d2() && route.visibility()) {
            String selfPkg = PackageManagerAdapter.currentSelfPackageName();
            if (selfPkg != null && !selfPkg.isEmpty() && !seenPackages.contains(selfPkg)) {
                try {
                    if (PackageManagerAdapter.isM403Visible(selfPkg, route)) {
                        PackageParser.Package selfParsed = getParsedPackage(selfPkg, route);
                        if (selfParsed != null && selfPkg.equals(selfParsed.packageName) && seenPackages.add(selfPkg)) {
                            out.add(selfParsed);
                        }
                    }
                } catch (SecurityException | IllegalStateException unavailable) {
                    AdapterLog.w(TAG, "implicitCandidates: self lookup unavailable for " + selfPkg + ": " + unavailable);
                }
            }
        }
        if (!sWarmPackagesBeforeFlip.isEmpty()) {
            for (String warmPkg : new ArrayList<>(sWarmPackagesBeforeFlip)) {
                if (warmPkg == null || warmPkg.isEmpty() || seenPackages.contains(warmPkg)) continue;
                if (GmsPackageQueries.foreignCoreCandidate(warmPkg, route)) continue;
                try {
                    if (route.visibility() && !PackageManagerAdapter.isM403Visible(warmPkg, route)) continue;
                    PackageParser.Package warmParsed = getParsedPackage(warmPkg, route);
                    if (warmParsed != null && warmPkg.equals(warmParsed.packageName) && seenPackages.add(warmPkg)) {
                        sWarmPackagesBeforeFlip.remove(warmPkg);
                        out.add(warmParsed);
                    }
                } catch (SecurityException | IllegalStateException unavailable) {
                    AdapterLog.w(TAG, "implicitCandidates: warm peer unavailable for " + warmPkg + ": " + unavailable);
                }
            }
        }
        if (route.m403() && route.d2() && route.visibility()) {
            Map<PackageParser.Package, ForeignCandidate> scope = sForeignBeforeScope.get();
            for (BmsMinimalPackageRecord rec : GmsPackageQueries.admittedForeignCoreRecords(route)) {
                String coreName = rec.identity().packageName;
                if (seenPackages.contains(coreName)) continue;
                ForeignCandidate fc = parseAdmittedForeignCandidate(rec, route);
                if (fc != null && coreName.equals(fc.pkg().packageName) && seenPackages.add(coreName)) {
                    if (scope != null) scope.put(fc.pkg(), fc);
                    out.add(fc.pkg());
                }
            }
            List<String> unparsedCore = new ArrayList<>();
            for (String visiblePkg : GmsPackageQueries.visibleCoreCataloguePackages(route)) {
                if (seenPackages.contains(visiblePkg)) continue;
                unparsedCore.add(visiblePkg);
            }
            if (unparsedCore.size() >= 4) {
                int workers = Math.min(8, Math.min(
                        Math.max(4, Runtime.getRuntime().availableProcessors()), unparsedCore.size()));
                java.util.concurrent.atomic.AtomicInteger next = new java.util.concurrent.atomic.AtomicInteger(0);
                Thread[] threads = new Thread[workers];
                for (int i = 0; i < workers; i++) {
                    threads[i] = new Thread(() -> {
                        for (;;) {
                            int idx = next.getAndIncrement();
                            if (idx >= unparsedCore.size()) return;
                            try {
                                getParsedPackage(unparsedCore.get(idx), route);
                            } catch (Throwable ignored) {
                                // Serial collection below observes any real failure deterministically.
                            }
                        }
                    }, "AprPkgWarm-" + i);
                    threads[i].setDaemon(true);
                    threads[i].start();
                }
                for (Thread t : threads) {
                    try {
                        t.join();
                    } catch (InterruptedException ie) {
                        Thread.currentThread().interrupt();
                        break;
                    }
                }
            }
            for (String visiblePkg : unparsedCore) {
                if (seenPackages.contains(visiblePkg)) continue;
                try {
                    PackageParser.Package visParsed = getParsedPackage(visiblePkg, route);
                    if (visParsed != null && visiblePkg.equals(visParsed.packageName) && seenPackages.add(visiblePkg)) {
                        out.add(visParsed);
                    }
                } catch (SecurityException | IllegalStateException unavailable) {
                    AdapterLog.w(TAG, "implicitCandidates: catalogue package unavailable: " + visiblePkg);
                }
            }
        }
        return out;
    }

    // ------------------------------------------------------------------
    // Signing certificates (R-ADP-071)
    // ------------------------------------------------------------------

    /**
     * Parsed packages whose APK the signature verifier rejected (unsigned, a bad or inconsistent signature): not
     * retried until the package changes (invalidate drops the entry with the parsed package).
     */
    private static final Set<PackageParser.Package> sCertsFailed =
            java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());

    /**
     * PackageParser.collectCertificates once per parsed package (full verification): getPackageInfo(GET_SIGNATURES /
     * GET_SIGNING_CERTIFICATES) and signing() both read pkg.mSigningDetails afterwards.  collectCertificates resets
     * mSigningDetails before it verifies, so running it again on the shared cached package while another thread reads
     * it could hand that reader UNKNOWN; once collected, it is never run again.
     *
     * Only a verdict on the APK itself is remembered: a PackageParserException with no I/O error behind it
     * (ApkSignatureVerifier: no signature, a signature that does not verify, inconsistent signers).  ApkSignatureVerifier
     * also reports an I/O error reading the APK as a PackageParserException (NO_CERTIFICATES / UNEXPECTED_EXCEPTION,
     * the IOException as its cause); that, and any other failure (OutOfMemoryError, a runtime exception), is retried
     * on the next call: until then the package reads as unsigned.
     */
    static void ensureCertificates(PackageParser.Package pkg, String pkgName) {
        synchronized (pkg) {
            if (pkg.mSigningDetails != PackageParser.SigningDetails.UNKNOWN) return;
            if (certsRejected(pkg)) return;
            try {
                PackageParser.collectCertificates(pkg, false /* skipVerify */);
            } catch (PackageParser.PackageParserException e) {
                if (ioCause(e)) {
                    AdapterLog.w(TAG, "collectCertificates(" + pkgName + ") failed reading the APK, retried on the "
                            + "next call: " + e);
                    return;
                }
                synchronized (sCertsFailed) {
                    sCertsFailed.add(pkg);
                }
                AdapterLog.w(TAG, "collectCertificates(" + pkgName + "): APK rejected, not retried: " + e);
            } catch (Throwable t) {
                AdapterLog.w(TAG, "collectCertificates(" + pkgName + ") failed, retried on the next call: " + t);
            }
        }
    }

    /** True when the verifier rejected this parsed package's APK (ensureCertificates). */
    static boolean certsRejected(PackageParser.Package pkg) {
        synchronized (sCertsFailed) {
            return sCertsFailed.contains(pkg);
        }
    }

    /** An IOException anywhere in the cause chain (bounded: a chain that loops is not followed forever). */
    static boolean ioCause(Throwable t) {
        for (int i = 0; t != null && i < 16; i++, t = t.getCause()) {
            if (t instanceof java.io.IOException) return true;
        }
        return false;
    }

    /**
     * The package's signing details for SigningLogic: null when no Android package of that name is parsed (an unknown
     * package); UNSIGNED when its certificates cannot be collected (the verifier rejected the APK, or a transient
     * failure until the next call); else the current signers and, for a rotated key,
     * the past signing certificates (oldest first, the current signer last) -- what PackageParser.collectCertificates
     * gives getPackageInfo(GET_SIGNING_CERTIFICATES).
     */
    public static SigningLogic.Signing signing(String pkgName) {
        return signing(pkgName, PackageManagerAdapter.packageReadRoute());
    }

    static SigningLogic.Signing signing(String pkgName, PackageManagerAdapter.PackageReadRoute route) {
        if (PLATFORM_PACKAGE.equals(pkgName)) return PlatformPackage.signing();
        if (pkgName != null && !pkgName.isEmpty() && route.admitted()
                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null) {
            try {
                BmsMinimalPackageRecord record = PackageManagerAdapter.readAdmittedPackageMinimalRecord(pkgName, route);
                PackageInfo info = getAdmittedPackageInfo(pkgName, PackageManager.GET_SIGNING_CERTIFICATES, record, route);
                if (info == null || info.signingInfo == null) return null;
                return new SigningLogic.Signing(certBytes(info.signingInfo.getApkContentsSigners()),
                        info.signingInfo.hasPastSigningCertificates()
                                ? certBytes(info.signingInfo.getSigningCertificateHistory()) : null,
                        () -> record.equals(PackageManagerAdapter.readAdmittedPackageMinimalRecord(pkgName, route)));
            } catch (SecurityException | IllegalStateException unavailable) {
                return null;
            }
        }
        PackageParser.Package pkg = getParsedPackage(pkgName, route);
        if (pkg == null) return null;
        ensureCertificates(pkg, pkgName);
        PackageParser.SigningDetails d;
        synchronized (pkg) {
            d = pkg.mSigningDetails;
        }
        if (d == null || !d.hasSignatures()) return SigningLogic.Signing.UNSIGNED;
        return new SigningLogic.Signing(certBytes(d.signatures),
                d.hasPastSigningCertificates() ? certBytes(d.pastSigningCertificates) : null);
    }

    static byte[][] certBytes(android.content.pm.Signature[] sigs) {
        byte[][] out = new byte[sigs.length][];
        for (int i = 0; i < sigs.length; i++) out[i] = sigs[i].toByteArray();
        return out;
    }

    /** The package's <uses-permission> names (PackageParser drops maxSdkVersion-excluded ones), null if not parsed. */
    public static java.util.List<String> requestedPermissions(String pkgName) {
        PackageParser.Package pkg = getParsedPackage(pkgName);
        return pkg == null ? null : java.util.Collections.unmodifiableList(pkg.requestedPermissions);
    }

    /**
     * r5t: The package's <permission> definitions (name -> protectionLevel, merged strictly so
     * non-normal wins over normal and dangerous/internal wins over signature), null if not parsed.
     */
    public static java.util.Map<String, Integer> definedPermissionLevels(String pkgName) {
        PackageParser.Package pkg = getParsedPackage(pkgName);
        if (pkg == null) return null;
        if (pkg.permissions == null || pkg.permissions.isEmpty()) {
            return java.util.Collections.emptyMap();
        }
        java.util.Map<String, Integer> out = new java.util.HashMap<>(pkg.permissions.size() * 2);
        for (PackageParser.Permission p : pkg.permissions) {
            if (p != null && !p.tree && p.info != null && p.info.name != null && !p.info.name.isEmpty()) {
                AppDefinedPermissionPolicy.mergeDefinition(out, p.info.name, p.info.protectionLevel);
            }
        }
        return java.util.Collections.unmodifiableMap(out);
    }

    /**
     * Pad flags with MATCH_DIRECT_BOOT_AWARE|UNAWARE when the caller expressed
     * no boot-state preference — exactly as getPackageArchiveInfo does
     * (PackageManager.java:8337-8344).  Without this, generatePackageInfo's
     * isMatch() silently drops every component.
     */
    private static int adjustFlags(int flags) {
        if ((flags & (PackageManager.MATCH_DIRECT_BOOT_AWARE
                | PackageManager.MATCH_DIRECT_BOOT_UNAWARE)) == 0) {
            flags |= PackageManager.MATCH_DIRECT_BOOT_AWARE
                    | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
        }
        return flags;
    }

    // ------------------------------------------------------------------
    // 3. Device paths (what PMS writes at install time; absent from the APK)
    // ------------------------------------------------------------------

    private static final class DevicePaths {
        int uid = -1;
        String dataDir;
        String nativeLibraryDir;
        // null = the APK carries no native code for this device, which is what
        // PMS records for a pure-Java package (PackageAbiHelperImpl).
        String primaryCpuAbi;
        // #131: split members installed beside the base as split_<name>.apk,
        // ordered by split name; null when the package is a single APK.
        String[] splitNames;
        String[] splitPaths;
    }

    /**
     * #131: the split members libbms placed next to {@code baseApk} as
     * {@code split_<name>.apk} (AOSP's own file naming), sorted by split name
     * as ApkLiteParseUtils orders them.  Fills both arrays of {@code d}, or
     * leaves them null when the base stands alone.
     */
    private static void findSplitsBesideBase(String baseApk, DevicePaths d) {
        File[] files = new File(baseApk).getParentFile() != null
                ? new File(baseApk).getParentFile().listFiles() : null;
        if (files == null) return;
        java.util.TreeMap<String, String> byName = new java.util.TreeMap<>();
        for (File f : files) {
            String n = f.getName();
            if (f.isFile() && n.startsWith("split_") && n.endsWith(".apk") && n.length() > 10) {
                byName.put(n.substring(6, n.length() - 4), f.getAbsolutePath());
            }
        }
        if (byName.isEmpty()) return;
        d.splitNames = byName.keySet().toArray(new String[0]);
        d.splitPaths = byName.values().toArray(new String[0]);
    }

    /**
     * Reverse of {@link DevicePaths#uid}: the package name whose uid matches,
     * among the packages this process has already resolved.  Answered from the
     * in-process cache on purpose — OH BMS does expose GetBundleNameForUid /
     * GetBundlesForUid, but both refuse a non-system caller
     * (bundle_mgr_host_impl.cpp:723 / :754, observed on device as
     * "non-system app calling system api"), so an app process can never use
     * them.  Returns null when no resolved package carries that uid; callers
     * must treat that as "unknown", not as "no such package".
     */
    public static String packageNameForUid(int uid) {
        return packageNameForUid(uid, PackageManagerAdapter.packageReadRoute());
    }

    static String packageNameForUid(int uid, PackageManagerAdapter.PackageReadRoute route) {
        if (uid < 0) return null;
        for (java.util.Map.Entry<String, DevicePaths> e : sDevicePaths.entrySet()) {
            if (e.getValue() != null && e.getValue().uid == uid) {
                if (route.visibility() && !PackageManagerAdapter.isM403Visible(e.getKey(), route)) continue;
                return e.getKey();
            }
        }
        if (route.d2()) {
            String webviewPkg = adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE;
            if (uid == adapter.webview.PreinstalledApkInfoBuilder.uidFor(webviewPkg)
                    && verifiedPreinstalledApk(webviewPkg)
                    && (!route.visibility() || PackageManagerAdapter.isM403Visible(webviewPkg, route))) {
                return webviewPkg;
            }
        }
        return null;
    }

    /**
     * OH cpuAbi name -> Android ABI name.  null when OH reports none: BMS
     * leaves cpuAbi empty for a bundle without native code, and for every
     * adapter-installed APK (the APK branch of base_bundle_installer does not
     * record one), so "empty" must not be read as any particular ABI.
     */
    static String mapAbi(String ohAbi) {
        if (ohAbi == null || ohAbi.isEmpty()) return null;
        switch (ohAbi) {
            case "arm": case "armeabi": case "armeabi-v7a": return "armeabi-v7a";
            case "arm64": case "arm64-v8a": return "arm64-v8a";
            case "x86": return "x86";
            case "x86_64": return "x86_64";
            default: return ohAbi;
        }
    }

    /**
     * primaryCpuAbi as PackageAbiHelperImpl derives it, for an APK whose
     * installer recorded none: the first of Build.SUPPORTED_ABIS (the device's
     * ro.product.cpu.abilist) the APK has native code for -- an extracted
     * <apkDir>/lib/<abi> first (what libapk_installer writes at install time),
     * then lib/<abi>/*.so inside the APK itself (extractNativeLibs=false,
     * preinstalled APKs).  null = no native code for this device.
     */
    private static final ConcurrentHashMap<String, String> sApkZipAbiCache =
            new ConcurrentHashMap<>();
    private static final String NO_ZIP_ABI = "";

    private static String deriveAbiFromApk(String apkDir, String apkPath) {
        final String[] abis = android.os.Build.SUPPORTED_ABIS;
        for (String abi : abis) {
            if (new File(apkDir + "/lib/" + abi).isDirectory()) return abi;
        }
        File apkFile = new File(apkPath);
        long len = apkFile.length();
        long mtime = apkFile.lastModified();
        String cacheKey = (len > 0 && mtime > 0)
                ? apkPath + "|" + len + "|" + mtime + "|" + java.util.Arrays.toString(abis)
                : null;
        if (cacheKey != null) {
            String cached = sApkZipAbiCache.get(cacheKey);
            if (cached != null) return cached.isEmpty() ? null : cached;
        }
        java.util.Set<String> inApk = new java.util.TreeSet<>();
        try (java.util.zip.ZipFile zf = new java.util.zip.ZipFile(apkPath)) {
            java.util.Enumeration<? extends java.util.zip.ZipEntry> en = zf.entries();
            while (en.hasMoreElements()) {
                // NativeLibraryHelper rule: only lib/<abi>/<name>.so counts.
                String n = en.nextElement().getName();
                if (!n.startsWith("lib/") || !n.endsWith(".so")) continue;
                int slash = n.indexOf('/', 4);
                if (slash <= 4 || n.indexOf('/', slash + 1) >= 0) continue;
                inApk.add(n.substring(4, slash));
            }
        } catch (java.io.IOException e) {
            AdapterLog.w(TAG, "deriveAbiFromApk(" + apkPath + "): unreadable: " + e);
            return null;
        }
        String matched = null;
        for (String abi : abis) {
            if (inApk.contains(abi)) {
                matched = abi;
                break;
            }
        }
        if (matched == null && !inApk.isEmpty()) {
            // The installer refuses such an APK (INSTALL_FAILED_NO_MATCHING_ABIS);
            // one installed before that check cannot load its libs here.
            AdapterLog.w(TAG, "deriveAbiFromApk(" + apkPath + "): native code only for "
                    + inApk + ", device supports " + java.util.Arrays.toString(abis));
        }
        if (cacheKey != null) {
            if (sApkZipAbiCache.size() >= 4096) sApkZipAbiCache.clear();
            sApkZipAbiCache.put(cacheKey, matched != null ? matched : NO_ZIP_ABI);
        }
        return matched;
    }

    private static DevicePaths devicePathsFor(String pkgName, String apkPath,
            PackageParser.Package pkg, PackageManagerAdapter.PackageReadRoute route) {
        if (route.admitted()
                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null)
            return readDevicePaths(pkgName, apkPath, pkg, null, route);
        if (GmsPackageQueries.foreignCoreCandidate(pkgName, route)) {
            BmsMinimalPackageRecord record = PackageManagerAdapter.readAdmittedPackageMinimalRecord(pkgName, route);
            if (record.status() != BmsMinimalPackageRecord.Status.PRESENT) {
                throw new SecurityException("Admitted foreign core package unavailable");
            }
            return readDevicePaths(pkgName, apkPath, pkg, record.identity(), route);
        }
        final String key = cachePath(apkPath);
        final long epoch, pathEpoch, packageEpoch;
        final List<ApkMemberStamp> cluster;
        synchronized (sParsePublicationLock) {
            DevicePaths cached = sDevicePaths.get(pkgName);
            if (cached != null) return cached;
            sAdmittedReadsInFlight++;
            epoch = sParseEpoch;
            pathEpoch = sParsePathEpochs.getOrDefault(key, 0L);
            packageEpoch = sParsePackageEpochs.getOrDefault(pkgName, 0L);
            cluster = sApkClusters.get(key);
        }
        try {
            DevicePaths fresh = readDevicePaths(pkgName, apkPath, pkg, null, route);
            synchronized (sParsePublicationLock) {
                String currentApk = sApkPathByPkg.get(pkgName);
                if (epoch != sParseEpoch || pathEpoch != sParsePathEpochs.getOrDefault(key, 0L)
                        || packageEpoch != sParsePackageEpochs.getOrDefault(pkgName, 0L)
                        || currentApk == null || !key.equals(cachePath(currentApk))
                        || cluster != sApkClusters.get(key) || pkg != sParsed.get(key)) {
                    throw new IsolatedSplitsFailure("APK changed while reading device paths");
                }
                sDevicePaths.put(pkgName, fresh);
            }
            return fresh;
        } finally {
            synchronized (sParsePublicationLock) {
                if (--sAdmittedReadsInFlight == 0) {
                    sParsePackageEpochs.clear();
                }
            }
        }
    }

    private static DevicePaths readDevicePaths(String pkgName, String apkPath, PackageParser.Package pkg,
            BmsInstallationIdentity admitted, PackageManagerAdapter.PackageReadRoute route) {
        DevicePaths d = new DevicePaths();

        String bmsDataDir = "";
        String bmsNativeLib = "";
        // A preinstalled Android system APK is not an OH bundle by definition
        // (same short-circuit locateApk applies): BMS cannot know it, so do not
        // ask -- three failed BMS IPCs per query were the only outcome.  Its
        // uid comes from the preinstalled registry, the way PMS' packages.xml
        // would have supplied it; PackageParser's own default is -1
        // (PackageParser.java:6977), a value PMS never hands to an app.
        final boolean preinstalled =
                adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) != null;
        if (preinstalled) {
            d.uid = adapter.webview.PreinstalledApkInfoBuilder.uidFor(pkgName);
        }
        if (admitted != null) d.uid = admitted.uid;
        String json = preinstalled || (admitted != null && admitted.uid != android.os.Process.myUid())
                ? null : PackageManagerAdapter.ohApplicationInfoJson(pkgName, route);
        if (json != null && !json.isEmpty()) {
            try {
                JSONObject j = new JSONObject(json);
                JSONObject ohApp = j.optJSONObject("applicationInfo");
                if (ohApp == null) ohApp = new JSONObject();
                d.uid = ohApp.optInt("uid", j.optInt("uid", -1));
                bmsDataDir = ohApp.optString("dataDir", "");
                bmsNativeLib = ohApp.optString("nativeLibraryPath", "");
                d.primaryCpuAbi = mapAbi(ohApp.optString("cpuAbi", ""));
            } catch (Throwable t) {
                AdapterLog.w(TAG, "devicePathsFor(" + pkgName + "): BMS json unreadable: " + t);
            }
        }
        // PR-M4b: no unverified D2 discovery of a uid either (see locateApk).
        final String apkDir = new File(apkPath).getParent();
        String abiSource = "bms";
        if (d.primaryCpuAbi == null) {
            d.primaryCpuAbi = deriveAbiFromApk(apkDir, apkPath);
            abiSource = d.primaryCpuAbi != null ? "apk" : "none";
        }

        // dataDir: OH el2 layout for this user, probed in the same order the
        // bindApplication fixup used since P2-B.
        int userId = d.uid >= 0 ? android.os.UserHandle.getUserId(d.uid) : 100;
        String[] dataCandidates = {
            bmsDataDir,
            "/data/app/el2/" + userId + "/base/" + pkgName,
            "/data/app/el1/" + userId + "/base/" + pkgName,
            "/data/app/el2/100/base/" + pkgName,
            "/data/data/" + pkgName,
        };
        for (String c : dataCandidates) {
            if (c != null && !c.isEmpty() && new File(c).isDirectory()) { d.dataDir = c; break; }
        }
        if (d.dataDir == null) {
            // Must be non-null: LoadedApk.canAccessDataDir does new File(mDataDir)
            // (LoadedApk.java:1115).  A missing dir is a safe "false" there.
            d.dataDir = "/data/app/el2/" + userId + "/base/" + pkgName;
        }

        // nativeLibraryDir: the BMS-reported dir when it exists; else, for an
        // APK with native code, the extracted dir next to the APK when present,
        // else the in-APK form ("<apk>!/lib/<abi>") when the manifest declared
        // extractNativeLibs=false (LoadedApk feeds that to nativeloader for
        // uncompressed in-APK libs), else the conventional extracted dir.  A
        // pure-Java APK gets <apkDir>/lib/<isa of the preferred device ABI>, as
        // PackageAbiHelperImpl.deriveNativeLibraryPaths does through
        // getPrimaryInstructionSet(null); that dir need not exist.
        if (bmsNativeLib != null && !bmsNativeLib.isEmpty() && new File(bmsNativeLib).isDirectory()) {
            d.nativeLibraryDir = bmsNativeLib;
        } else if (d.primaryCpuAbi != null) {
            final String extracted = apkDir + "/lib/" + d.primaryCpuAbi;
            boolean extract = pkg != null && pkg.applicationInfo != null
                    && (pkg.applicationInfo.flags & ApplicationInfo.FLAG_EXTRACT_NATIVE_LIBS) != 0;
            d.nativeLibraryDir = (new File(extracted).isDirectory() || extract)
                    ? extracted
                    : apkPath + "!/lib/" + d.primaryCpuAbi;
        } else {
            d.nativeLibraryDir = apkDir + "/lib/" + dalvik.system.VMRuntime.getInstructionSet(
                    android.os.Build.SUPPORTED_ABIS[0]);
        }
        if (GmsPackageQueries.foreignCoreCandidate(pkgName, route)) {
            if (pkg != null && pkg.splitNames != null && pkg.splitCodePaths != null
                    && pkg.splitNames.length == pkg.splitCodePaths.length) {
                d.splitNames = pkg.splitNames.clone();
                d.splitPaths = pkg.splitCodePaths.clone();
            }
        } else {
            findSplitsBesideBase(apkPath, d);
        }
        boolean redactLog = (route.d2() || route.admitted()) && d.uid != android.os.Process.myUid();
        AdapterLog.d(TAG, "[RESOLVE] device paths " + pkgName + ": uid=" + d.uid
                + " dataDir=" + (redactLog ? "<redacted>" : d.dataDir)
                + " nativeLibraryDir=" + (redactLog ? "<redacted>" : d.nativeLibraryDir)
                + " abi=" + d.primaryCpuAbi + " (" + abiSource + ")"
                + " splits=" + (d.splitNames == null ? "[]" : java.util.Arrays.toString(d.splitNames)));
        return d;
    }

    private static PackageParser.Package parsedForDevicePaths(
            String pkgName, String apk, PackageManagerAdapter.PackageReadRoute route) {
        if (GmsPackageQueries.foreignCoreCandidate(pkgName, route)) {
            Map<PackageParser.Package, ForeignCandidate> scope = sForeignBeforeScope.get();
            if (scope != null) {
                for (ForeignCandidate fc : scope.values()) {
                    if (fc != null && pkgName.equals(fc.pkg().packageName)) {
                        return fc.pkg();
                    }
                }
            }
            return null;
        }
        return sParsed.get(cachePath(apk));
    }

    static String sharedUserIdForPackage(String pkgName, PackageManagerAdapter.PackageReadRoute route) {
        if (pkgName == null || pkgName.isEmpty()) return null;
        try {
            PackageParser.Package pkg = getParsedPackage(pkgName, route);
            return pkg != null ? pkg.mSharedUserId : null;
        } catch (SecurityException | IllegalStateException unavailable) {
            return null;
        }
    }

    private static void applyDevicePaths(ApplicationInfo ai, PackageManagerAdapter.PackageReadRoute route) {
        if (ai == null || ai.packageName == null) return;
        String apk = locateApk(ai.packageName, route);
        if (apk == null) return;
        if (applyPlatformPaths(ai, apk)) return;
        DevicePaths d = devicePathsFor(ai.packageName, apk, parsedForDevicePaths(ai.packageName, apk, route), route);
        boolean freshSplits = GmsPackageQueries.foreignCoreCandidate(ai.packageName, route);
        applyDevicePaths(ai, apk, d, freshSplits, route);
    }

    private static void applyDevicePaths(ApplicationInfo ai, String apk, DevicePaths d, boolean freshSplits,
            PackageManagerAdapter.PackageReadRoute route) {
        if (d.uid >= 0) ai.uid = d.uid;
        PackageDataDirs dirs = PackageDataDirs.resolve(d.dataDir, route.d2());
        ai.dataDir = dirs.data;
        ai.deviceProtectedDataDir = dirs.device;
        ai.credentialProtectedDataDir = dirs.credential;
        ai.nativeLibraryDir = d.nativeLibraryDir;
        ai.primaryCpuAbi = d.primaryCpuAbi;
        // The parser already set sourceDir/publicSourceDir to the parsed file.
        if (ai.sourceDir == null) ai.sourceDir = apk;
        if (ai.publicSourceDir == null) ai.publicSourceDir = apk;
        // #131: supply the installed split paths to LoadedApk.  An isolatedSplits package needs the dependency DAG, the
        // aligned class loader names and the isolated private flag
        // (applyIsolatedSplits, part B); every other multi-split package keeps
        // today's non-isolated attach, where the splits' resources, code and
        // native libraries simply join the base's paths.  The parser may hand
        // the same ApplicationInfo to concurrent lookups, and may copy it while
        // another lookup writes it, so the writes run under its monitor and an
        // isolated package is wired again on every lookup (a copy torn between
        // two writes is completed, not trusted).
        if (d.splitNames != null) {
            synchronized (ai) {
                if (!applyIsolatedSplits(ai, freshSplits) && ai.splitSourceDirs == null) {
                    ai.splitNames = d.splitNames.clone();
                    ai.splitPublicSourceDirs = d.splitPaths.clone();
                    ai.splitSourceDirs = d.splitPaths.clone();
                }
            }
        }
        ai.flags |= ApplicationInfo.FLAG_INSTALLED;
        // Set on the parsed object at parse time (markSystemPartition);
        // repeating it here is idempotent.
        markSystemPartition(ai, apk);
        // PMS defaults the legacy parser leaves null when the manifest omits
        // android:process (PackageParser.buildProcessName returns defProc ==
        // null): the application runs in a process named after the package.
        if (ai.processName == null) ai.processName = ai.packageName;
    }

    /** #131 part B: one install dir's isolated-split wiring, or why there is none. */
    private static final class IsolatedSplits {
        final String[] names;
        final String[] paths;
        final String[] classLoaderNames;
        final android.util.SparseArray<int[]> deps;
        final String failure;  // non-null: the package cannot be wired and fails closed

        IsolatedSplits(String[] names, String[] paths, String[] classLoaderNames,
                android.util.SparseArray<int[]> deps, String failure) {
            this.names = names;
            this.paths = paths;
            this.classLoaderNames = classLoaderNames;
            this.deps = deps;
            this.failure = failure;
        }

        static IsolatedSplits failed(String why) {
            return new IsolatedSplits(null, null, null, null, why);
        }
    }

    /**
     * #131 part B: an isolatedSplits package whose splits cannot be wired.
     * getApplicationInfo / getPackageInfo / the component lookups turn it into
     * null; buildResolveInfo drops the candidate from an intent query.
     */
    static final class IsolatedSplitsFailure extends IllegalStateException {
        IsolatedSplitsFailure(String message) {
            super(message);
        }
    }

    /**
     * #131 part B — isolatedSplits classloading.  When the deployed package
     * declares {@code android:isolatedSplits="true"}, its feature/config splits
     * must load in dependency order with isolated class and resource visibility.
     * AOSP's own {@code LoadedApk} builds that per-split classloader DAG (with
     * its private {@code SplitDependencyLoaderImpl}), but ONLY when
     * {@link ApplicationInfo} carries {@code splitDependencies}, the
     * {@link ApplicationInfo#PRIVATE_FLAG_ISOLATED_SPLIT_LOADING} flag and a
     * {@code splitClassLoaderNames} array aligned to {@code splitNames}
     * (LoadedApk indexes it at {@code splitIdx - 1} for every feature).  Our
     * parser is handed base.apk alone: it sets the flag from the base manifest
     * (PackageParser.parseBaseApkCommon) and leaves the other two null.
     *
     * <p>The gate is the base's own declaration, the flag the parser already
     * set: a package whose base is not isolatedSplits returns {@code false}
     * here at once, so every ordinary multi-split package keeps today's attach
     * with no extra parse.  For an isolated base the wiring comes from AOSP's
     * own code over the install dir (see {@link #deriveIsolatedSplits}), once
     * per dir ({@link #isolatedSplitsFor}), and all five fields are written on
     * every call, whatever the info already holds: PackageParser may have
     * copied a shared info while another lookup was writing it, and such a
     * copy can hold some of the fields and not others.  Each lookup's own
     * info is therefore complete when applyDevicePaths returns; the caller
     * holds the info's monitor around the writes, and rewriting a wired info
     * writes the same values.
     *
     * <p>Known residual: the monitor excludes only the resolver's own writers.
     * While the shared parsed object is wired for the first time, a reader
     * outside the resolver (the ApplicationInfo copy constructor,
     * LoadedApk.setApplicationInfo) can see some of the five fields set and
     * others not.  A copy made that way is completed by its own lookup; a
     * reader that already holds the shared object and reads it during that
     * first wiring is not.  Closing it
     * means wiring only the copies handed out, never the shared object (a
     * follow-up, "B: wire copies only").
     *
     * <p>An isolated base whose splits cannot be wired fails closed: this
     * throws {@link IsolatedSplitsFailure} and writes nothing.  Attaching the
     * splits non-isolated instead would leave the parser's isolated flag set
     * with no graph, which LoadedApk dereferences.  getApplicationInfo /
     * getPackageInfo / the component lookups catch it and answer null;
     * buildResolveInfo drops that one candidate from an intent query and keeps
     * the others.  On a set part A installed this does not happen: A refuses at
     * install every graph createDependenciesFromPackage rejects
     * (A-B-INTERFACE-SPEC v1 §1); it guards against the files changing after.
     *
     * @return {@code true}  the base is isolatedSplits and the info is now fully
     *                       wired — the caller must NOT also run the
     *                       non-isolated attach;
     *         {@code false} the base is not isolatedSplits — the caller runs
     *                       today's non-isolated attach unchanged.
     * @throws IsolatedSplitsFailure the base is isolatedSplits and its splits
     *                       cannot be wired.
     */
    private static boolean applyIsolatedSplits(ApplicationInfo ai, boolean fresh) {
        if ((ai.privateFlags & ApplicationInfo.PRIVATE_FLAG_ISOLATED_SPLIT_LOADING) == 0) return false;
        final String dir = ai.sourceDir == null ? null : new File(ai.sourceDir).getParent();
        final IsolatedSplits s = dir == null ? IsolatedSplits.failed("no install dir")
                : fresh ? deriveIsolatedSplits(new File(dir)) : isolatedSplitsFor(dir);
        if (s.failure != null) {
            throw new IsolatedSplitsFailure("[B][FAIL-CLOSED] isolatedSplits package " + ai.packageName
                    + " (" + dir + "): " + s.failure);
        }
        ai.splitNames = s.names.clone();
        ai.splitClassLoaderNames = s.classLoaderNames.clone();
        ai.splitDependencies = s.deps;
        ai.splitPublicSourceDirs = s.paths.clone();
        ai.splitSourceDirs = s.paths.clone();  // last: the "already wired" marker
        if (DEBUG_ISOLATED_SPLITS) {
            AdapterLog.i(TAG, "applyIsolatedSplits(" + ai.packageName + "): isolated, "
                    + s.names.length + " split(s) " + java.util.Arrays.toString(s.names)
                    + ", loaders=" + java.util.Arrays.toString(s.classLoaderNames) + ", deps=" + s.deps);
        }
        return true;
    }

    /**
     * The cached wiring of {@code dir}, else a fresh derivation.  A success is
     * cached unless invalidateIsolatedSplits ran meanwhile (then it serves
     * only this lookup, which started before the change); a failure is never
     * cached, so a transient one does not outlive the next lookup.
     */
    private static IsolatedSplits isolatedSplitsFor(String dir) {
        IsolatedSplits s = sIsolatedSplits.get(dir);
        if (s != null) return s;
        final long epoch;
        synchronized (sIsolatedSplitsLock) {
            epoch = sIsolatedSplitsEpoch;
        }
        s = deriveIsolatedSplits(new File(dir));
        if (s.failure != null) return s;
        synchronized (sIsolatedSplitsLock) {
            if (epoch != sIsolatedSplitsEpoch) return s;
            IsolatedSplits raced = sIsolatedSplits.putIfAbsent(dir, s);
            return raced != null ? raced : s;
        }
    }

    /** Drop the cached wiring of {@code apkDir} (null: of every dir); in-flight derivations are not cached. */
    static void invalidateIsolatedSplits(String apkDir) {
        synchronized (sIsolatedSplitsLock) {
            sIsolatedSplitsEpoch++;
            if (apkDir == null) sIsolatedSplits.clear();
            else sIsolatedSplits.remove(apkDir);
        }
    }

    // The legacy parser does not enforce the install-time split type closure.
    private static boolean hasRequiredSplitTypes(android.content.pm.parsing.PackageLite lite) {
        if (!lite.isSplitRequired()) return true;
        var base = android.content.pm.parsing.ApkLiteParseUtils.parseApkLite(
                ParseTypeImpl.forParsingWithoutPlatformCompat(), new File(lite.getBaseApkPath()), 0);
        if (base.isError() || base.getResult() == null) return false;
        if (!base.getResult().isSplitRequired()) return true;
        return hasRequiredSplitTypes(lite, base.getResult());
    }

    private static boolean hasRequiredSplitTypes(PackageLite lite, ApkLite base) {
        if (base.isSplitRequired() && (lite.getSplitNames() == null || lite.getSplitNames().length == 0)) {
            return false;
        }
        Set<String> required = new HashSet<>();
        Set<String> provided = new HashSet<>();
        if (lite.getBaseRequiredSplitTypes() != null) required.addAll(lite.getBaseRequiredSplitTypes());
        if (base.getSplitTypes() != null) provided.addAll(base.getSplitTypes());
        if (lite.getRequiredSplitTypes() != null) {
            for (Set<String> types : lite.getRequiredSplitTypes()) {
                if (types != null) required.addAll(types);
            }
        }
        if (lite.getSplitTypes() != null) {
            for (Set<String> types : lite.getSplitTypes()) {
                if (types != null) provided.addAll(types);
            }
        }
        return provided.containsAll(required);
    }

    /**
     * The isolated-split wiring of one install dir, from AOSP's own code: the
     * cluster lite parse ({@code ApkLiteParseUtils.parseClusterPackageLite},
     * which names each split by its {@code <manifest split=...>} and sorts them
     * with SplitNameComparator), the dependency graph from
     * {@code android.content.pm.split.SplitDependencyLoader.createDependenciesFromPackage}
     * (the static builder is declared there; LoadedApk's loader and
     * {@code com.android.internal.pm.split.SplitAssetDependencyLoader} only
     * extend that class), and each split's {@code <application
     * android:classLoader>} as PackageParser.parseSplitApplication reads it.
     * Names, paths and loader names share the graph's index space (0 = base,
     * {@code i + 1} = split {@code i}).  Never throws: any reason the dir
     * cannot be wired comes back as {@link IsolatedSplits#failure}.
     */
    private static IsolatedSplits deriveIsolatedSplits(File dir) {
        try {
            // forParsingWithoutPlatformCompat avoids the IPlatformCompat binder
            // (unavailable and irrelevant in an app process); flags 0 — no
            // certificate collection, only the split graph is needed.
            android.content.pm.parsing.result.ParseResult<android.content.pm.parsing.PackageLite> r =
                    android.content.pm.parsing.ApkLiteParseUtils.parseClusterPackageLite(
                            android.content.pm.parsing.result.ParseTypeImpl.forParsingWithoutPlatformCompat(),
                            dir, /* flags */ 0);
            if (r.isError()) return IsolatedSplits.failed("cluster parse failed (code " + r.getErrorCode() + ")");
            android.content.pm.parsing.PackageLite lite = r.getResult();
            if (lite == null || !lite.isIsolatedSplits()) {
                return IsolatedSplits.failed("the cluster does not declare isolatedSplits though the base does");
            }
            final String[] names = lite.getSplitNames();
            final String[] paths = lite.getSplitApkPaths();
            if (names == null || names.length == 0 || paths == null || paths.length != names.length) {
                return IsolatedSplits.failed("no split in the cluster");
            }
            if (!hasRequiredSplitTypes(lite)) return IsolatedSplits.failed("missing required split types");
            final android.util.SparseArray<int[]> deps;
            try {
                deps = android.content.pm.split.SplitDependencyLoader.createDependenciesFromPackage(lite);
            } catch (android.content.pm.split.SplitDependencyLoader.IllegalDependencyException e) {
                return IsolatedSplits.failed("invalid split dependency graph (" + e.getMessage() + ")");
            }
            final String[] loaders = new String[names.length];
            for (int i = 0; i < names.length; i++) {
                loaders[i] = readSplitClassLoaderName(paths[i]);
            }
            return new IsolatedSplits(names.clone(), paths.clone(), loaders, deps, null);
        } catch (Exception e) {
            return IsolatedSplits.failed("cannot read the splits (" + e + ")");
        }
    }

    /**
     * {@code <application android:classLoader>} of one split APK, or null when
     * it declares none (the default loader), as PackageParser
     * .parseSplitApplication fills {@code splitClassLoaderNames[i]}.  An
     * invalid name is a parse failure there; here it throws.
     *
     * <p>Limitation: the raw attribute value is read, so a resource reference
     * ({@code android:classLoader="@string/..."}, which AOSP resolves through
     * Resources) is not a valid name here and the package fails closed.  No
     * pinned GMS / Play Store / GSF member uses one: of 166 members, the 9
     * GMS feature splits declare the literal
     * {@code dalvik.system.DelegateLastClassLoader} and no other member
     * declares a loader (aapt2 dump xmltree, PR #262 evidence
     * classloader-scan-gms-store-gsf.tsv).
     */
    private static String readSplitClassLoaderName(String apkPath) throws Exception {
        final android.content.res.ApkAssets assets = android.content.res.ApkAssets.loadFromPath(apkPath);
        try (android.content.res.XmlResourceParser p = assets.openXml("AndroidManifest.xml")) {
            for (int t = p.next(); t != org.xmlpull.v1.XmlPullParser.END_DOCUMENT; t = p.next()) {
                if (t == org.xmlpull.v1.XmlPullParser.START_TAG && p.getDepth() == 2
                        && "application".equals(p.getName())) {
                    final String name = p.getAttributeValue("http://schemas.android.com/apk/res/android",
                            "classLoader");
                    if (name == null || com.android.internal.os.ClassLoaderFactory.isValidClassLoaderName(name)) {
                        return name;
                    }
                    throw new IllegalArgumentException("invalid class loader name " + name + " in " + apkPath);
                }
            }
            return null;
        } finally {
            assets.close();
        }
    }

    public static final int SERVICE_FLAG_NATIVE_SERVICE = 0x20;
    private static final int ATTR_NATIVE_SERVICE = 0x010106ae;
    private static final ConcurrentHashMap<String, Set<String>> sNativeServices = new ConcurrentHashMap<>();

    /**
     * RC-65: Legacy PackageParser.parseService() does not parse AOSP 17's
     * android:nativeService="true" (0x010106ae) attribute, leaving ServiceInfo.FLAG_NATIVE_SERVICE
     * unset. Scan AndroidManifest.xml once per package (cached & invalidated with package state)
     * so both PackageManager.getServiceInfo() and ActivityManager service dispatch observe
     * FLAG_NATIVE_SERVICE accurately.
     */
    private static Set<String> getDeclaredNativeServices(String pkgName) {
        if (pkgName == null || pkgName.isEmpty() || PLATFORM_PACKAGE.equals(pkgName)) {
            return java.util.Collections.emptySet();
        }
        Set<String> cached = sNativeServices.get(pkgName);
        if (cached != null) return cached;
        String apkPath = locateApk(pkgName);
        if (apkPath == null || FRAMEWORK_RES.equals(apkPath)) {
            sNativeServices.put(pkgName, java.util.Collections.emptySet());
            return java.util.Collections.emptySet();
        }
        Set<String> found = null;
        try {
            final android.content.res.ApkAssets assets = android.content.res.ApkAssets.loadFromPath(apkPath);
            try (android.content.res.XmlResourceParser p = assets.openXml("AndroidManifest.xml")) {
                for (int t = p.next(); t != org.xmlpull.v1.XmlPullParser.END_DOCUMENT; t = p.next()) {
                    if (t == org.xmlpull.v1.XmlPullParser.START_TAG && "service".equals(p.getName())) {
                        boolean isNative = false;
                        String svcName = null;
                        int nAttr = p.getAttributeCount();
                        for (int i = 0; i < nAttr; i++) {
                            int resId = p.getAttributeNameResource(i);
                            String attrName = p.getAttributeName(i);
                            if (resId == ATTR_NATIVE_SERVICE
                                    || ("nativeService".equals(attrName)
                                            && "http://schemas.android.com/apk/res/android".equals(p.getAttributeNamespace(i)))) {
                                isNative = p.getAttributeBooleanValue(i, false);
                            } else if (resId == android.R.attr.name
                                    || ("name".equals(attrName)
                                            && "http://schemas.android.com/apk/res/android".equals(p.getAttributeNamespace(i)))) {
                                svcName = p.getAttributeValue(i);
                            }
                        }
                        if (isNative && svcName != null && !svcName.isEmpty()) {
                            String fq = svcName.startsWith(".")
                                    ? (pkgName + svcName)
                                    : (svcName.indexOf('.') < 0 ? (pkgName + "." + svcName) : svcName);
                            if (found == null) found = new java.util.HashSet<>();
                            found.add(fq);
                        }
                    }
                }
            } finally {
                assets.close();
            }
        } catch (Throwable ignored) {}
        Set<String> result = (found == null) ? java.util.Collections.emptySet() : java.util.Collections.unmodifiableSet(found);
        sNativeServices.put(pkgName, result);
        return result;
    }

    /** RC-65: True if the service is declared android:nativeService="true" (AOSP 17 pure-native service). */
    public static boolean isNativeService(ServiceInfo si) {
        if (si == null) return false;
        if ((si.flags & SERVICE_FLAG_NATIVE_SERVICE) != 0) return true;
        if (si.packageName == null || si.name == null) return false;
        return getDeclaredNativeServices(si.packageName).contains(si.name);
    }

    /** RC-65: Apply SERVICE_FLAG_NATIVE_SERVICE to a generated ServiceInfo when declared in manifest. */
    public static void applyNativeServiceFlag(ServiceInfo si) {
        if (si == null || si.packageName == null || si.name == null) return;
        if (getDeclaredNativeServices(si.packageName).contains(si.name)) {
            si.flags |= SERVICE_FLAG_NATIVE_SERVICE;
        }
    }

    /**
     * Component-level PMS defaults on top of applyDevicePaths: a component
     * without android:process runs in its application's process
     * (ParsingPackageUtils / PackageInfoUtils semantics).
     */
    private static void normalize(android.content.pm.ComponentInfo ci, PackageManagerAdapter.PackageReadRoute route) {
        if (ci == null) return;
        if ((route.d2() || route.visibility()) && ci.applicationInfo != null) {
            ci.applicationInfo = new ApplicationInfo(ci.applicationInfo);
        }
        applyDevicePaths(ci.applicationInfo, route);
        if (ci.applicationInfo != null && route.visibility()) {
            ci.applicationInfo = PackageManagerAdapter.redactApplicationInfoForRoute(ci.applicationInfo, route);
        }
        applyComponentProcess(ci);
    }

    private static void applyComponentProcess(android.content.pm.ComponentInfo ci) {
        if (ci.processName == null) {
            ci.processName = ci.applicationInfo != null && ci.applicationInfo.processName != null
                    ? ci.applicationInfo.processName : ci.packageName;
        }
    }

    /**
     * The enabled half of AOSP isEnabledAndMatches (PackageUserStateUtils.isEnabled;
     * the direct-boot half is the resolver's flag padding) for an adapter-generated
     * ComponentInfo: the manifest
     * values on the info (ApplicationInfo.enabled, ComponentInfo.enabled) plus the
     * app's own setComponentEnabledSetting writes (ComponentEnabledPolicy).
     */
    static boolean enabledFor(android.content.pm.ComponentInfo ci, long flags) {
        if (ci == null) return false;
        return ComponentEnabledPolicy.isEnabled(ci.applicationInfo == null || ci.applicationInfo.enabled,
                ci.enabled, ComponentEnabledPolicy.key(ci.packageName, ci.name), flags);
    }

    private static void normalize(PackageInfo pi, PackageManagerAdapter.PackageReadRoute route) {
        if (pi == null) return;
        applyDevicePaths(pi.applicationInfo, route);
        final ApplicationInfo sharedApp = pi.applicationInfo != null && route.visibility()
                ? PackageManagerAdapter.redactApplicationInfoForRoute(new ApplicationInfo(pi.applicationInfo), route)
                : pi.applicationInfo;
        finishPackagePaths(pi, component -> {
            if (component == null) return;
            if (sharedApp != null && component.applicationInfo != null
                    && java.util.Objects.equals(sharedApp.packageName, component.applicationInfo.packageName)) {
                component.applicationInfo = (route.d2() || route.visibility())
                        ? new ApplicationInfo(sharedApp) : sharedApp;
                applyComponentProcess(component);
            } else {
                normalize(component, route);
            }
        });
    }

    private static void finishPackagePaths(PackageInfo pi,
            java.util.function.Consumer<android.content.pm.ComponentInfo> finishComponent) {
        // #131: PackageInfo.splitNames mirrors the application's (PMS fills
        // both); revision codes default to 0 as for a split without one.
        if (pi.splitNames == null && pi.applicationInfo != null && pi.applicationInfo.splitNames != null) {
            pi.splitNames = pi.applicationInfo.splitNames.clone();
            pi.splitRevisionCodes = new int[pi.splitNames.length];
        }
        if (pi.activities != null) for (ActivityInfo c : pi.activities) finishComponent.accept(c);
        if (pi.receivers != null) for (ActivityInfo c : pi.receivers) finishComponent.accept(c);
        if (pi.services != null) for (ServiceInfo c : pi.services) finishComponent.accept(c);
        if (pi.providers != null) for (ProviderInfo c : pi.providers) finishComponent.accept(c);
    }

    // ------------------------------------------------------------------
    // Whole-package + application query faces
    // ------------------------------------------------------------------

    private static List<ApkMemberStamp> admittedApkStamp(String codePath) {
        try {
            File target = new File(codePath);
            List<ApkMemberStamp> stamps;
            if (target.isDirectory()) {
                stamps = apkClusterStamp(new File(target, "base.apk"));
            } else if ("base.apk".equals(target.getName())) {
                stamps = apkClusterStamp(target);
            } else {
                Path path = target.toPath();
                BasicFileAttributes attrs = Files.readAttributes(path, BasicFileAttributes.class);
                if (!attrs.isRegularFile() || !Files.isReadable(path)) {
                    throw new IllegalStateException("Unreadable admitted APK");
                }
                stamps = List.of(new ApkMemberStamp(target.getName(), attrs.fileKey(), attrs.size(),
                        attrs.lastModifiedTime(), attrs.creationTime(), readCtime(path)));
            }
            if (stamps.isEmpty()) {
                throw new IllegalStateException("Admitted APK cluster empty");
            }
            return stamps;
        } catch (IOException failure) {
            throw new IllegalStateException("Admitted APK cluster unreadable");
        }
    }

    /** Tracks cached D2 manifests whose one-time system-partition/shared-lib normalization already ran. */
    private static final Set<PackageParser.Package> sAdmittedLibsApplied =
            java.util.Collections.newSetFromMap(new java.util.WeakHashMap<>());
    /** Bounded DevicePaths cache for admitted reads, keyed by BMS identity + base APK + cluster stamp. */
    private static final ConcurrentHashMap<String, DevicePaths> sAdmittedDevicePaths =
            new ConcurrentHashMap<>();
    /**
     * Bounded isolated-split DAG cache for admitted reads, keyed by parse epoch + canonical dir +
     * full APK cluster stamp (inode/size/mtime/ctime of every APK). Only successful wirings are
     * cached, and getAdmittedPackageInfo re-verifies afterCluster + requireAdmittedSplitPathsMatchCluster()
     * before returning, so any single-file modification misses and fails closed while eliminating
     * redundant 240 MB cluster lite parses on repeated GMS getApplicationInfo/getPackageInfo calls.
     */
    private static final ConcurrentHashMap<String, IsolatedSplits> sAdmittedIsolatedSplits =
            new ConcurrentHashMap<>();

    private static void applyAdmittedIsolatedSplits(ApplicationInfo ai, String splitDir,
            long parseEpoch, List<ApkMemberStamp> clusterStamp) {
        final String canonicalDir = splitDir == null ? null : cachePath(splitDir);
        final IsolatedSplits s;
        if (canonicalDir == null || clusterStamp == null || clusterStamp.isEmpty()) {
            s = splitDir == null ? IsolatedSplits.failed("no install dir")
                    : deriveIsolatedSplits(new File(splitDir));
        } else {
            final long isoEpoch;
            synchronized (sIsolatedSplitsLock) {
                isoEpoch = sIsolatedSplitsEpoch;
            }
            String key = parseEpoch + "|" + isoEpoch + "|" + canonicalDir + "|" + clusterStamp;
            IsolatedSplits cached = sAdmittedIsolatedSplits.get(key);
            if (cached != null) {
                s = cached;
            } else {
                s = deriveIsolatedSplits(new File(canonicalDir));
                if (s.failure == null) {
                    synchronized (sIsolatedSplitsLock) {
                        if (isoEpoch == sIsolatedSplitsEpoch) {
                            if (sAdmittedIsolatedSplits.size() >= 64) sAdmittedIsolatedSplits.clear();
                            sAdmittedIsolatedSplits.put(key, s);
                        }
                    }
                }
            }
        }
        if (s.failure != null) {
            throw new IsolatedSplitsFailure("[B][FAIL-CLOSED] isolatedSplits package " + ai.packageName
                    + " (" + splitDir + "): " + s.failure);
        }
        synchronized (ai) {
            ai.splitNames = s.names.clone();
            ai.splitClassLoaderNames = s.classLoaderNames.clone();
            ai.splitDependencies = s.deps;
            ai.splitPublicSourceDirs = s.paths.clone();
            ai.splitSourceDirs = s.paths.clone();
        }
    }

    /** No resolver cache or legacy OH fallback on the authenticated single-package route. */
    static PackageInfo getAdmittedPackageInfo(String name, int flags, BmsMinimalPackageRecord record,
            PackageManagerAdapter.PackageReadRoute route) {
        if (record.status() == BmsMinimalPackageRecord.Status.ABSENT) return null;
        if (record.status() != BmsMinimalPackageRecord.Status.PRESENT)
            throw new SecurityException("Authenticated BMS package unavailable: " + record.status());
        BmsInstallationIdentity identity = record.identity();
        if (!name.equals(identity.packageName)) throw new SecurityException("Wrong BMS package");
        String canonicalCode = cachePath(identity.codePath);
        if (canonicalCode == null) throw new IllegalStateException("Invalid admitted codePath");
        File codeFile = new File(canonicalCode);
        String resolvedBase;
        if (codeFile.isDirectory()) {
            File baseFile = new File(codeFile, "base.apk");
            resolvedBase = baseFile.isFile() ? baseFile.getAbsolutePath() : resolveBaseApkPath(canonicalCode, name);
        } else {
            resolvedBase = canonicalCode;
        }
        String baseKey = cachePath(resolvedBase != null
                ? resolvedBase : new File(codeFile, "base.apk").getPath());
        final long startEpoch, startPathEpoch, startBaseEpoch, startPackageEpoch;
        synchronized (sParsePublicationLock) {
            sAdmittedReadsInFlight++;
            startEpoch = sParseEpoch;
            startPathEpoch = sParsePathEpochs.getOrDefault(canonicalCode, 0L);
            startBaseEpoch = baseKey != null ? sParsePathEpochs.getOrDefault(baseKey, 0L) : 0L;
            startPackageEpoch = sParsePackageEpochs.getOrDefault(name, 0L);
        }
        try {
            List<ApkMemberStamp> beforeCluster = admittedApkStamp(canonicalCode);
            // Reuse D2ManifestCache (stamped on dir + every APK inode/size/mtime/ctime + racy guard +
            // recorded feature answers) so repeated getPackageInfo/getApplicationInfo on large bundles
            // (e.g. 220 MB GMS) do not re-hash every APK on the main thread while retaining full
            // before/after cluster stamps, signer SHA-256 verification, and BMS re-checks.
            // Bounded L2 (512 entries in ADMITTED_SIGNED_ENTRIES) prevents 64-slot LRU thrashing on
            // devices with >64 installed APKs while inheriting identical stamp/racy/feature invariants.
            File admittedCode = new File(identity.codePath);
            List<ApkMemberStamp> admittedStamp = d2ManifestStamp(admittedCode);
            java.time.Instant admittedStampedAt = D2ManifestCache.clock.get();
            boolean hasBmsFp = identity.signerFingerprint != null
                    && !identity.signerFingerprint.replace(":", "").isEmpty();
            D2ManifestCache.Key admittedKey = (hasBmsFp && admittedStamp != null)
                    ? new D2ManifestCache.Key(name, identity.codePath, record.versionCode(), true, admittedStamp)
                    : null;
            boolean admittedRacy = admittedKey != null && D2ManifestCache.racy(admittedStamp, admittedStampedAt);
            if (admittedRacy) D2ManifestCache.removeAdmitted(admittedKey);
            PackageParser.Package parsed = (admittedKey == null || admittedRacy)
                    ? null : D2ManifestCache.getAdmitted(admittedKey);
            boolean admittedCacheHit = parsed != null;
            if (!admittedCacheHit) {
                parsed = d2ReadManifest(name, identity.codePath, record.versionCode(), true,
                        identity.signerFingerprint);
            }
            if (parsed == null || parsed.mSigningDetails.signatures == null || parsed.mSigningDetails.signatures.length != 1)
                throw new IllegalStateException("Installed APK verification failed");
            if (!beforeCluster.equals(admittedApkStamp(canonicalCode))) {
                throw new SecurityException("Admitted APK cluster changed during manifest parse");
            }
            try {
                byte[] digest = java.security.MessageDigest.getInstance("SHA-256")
                        .digest(parsed.mSigningDetails.signatures[0].toByteArray());
                StringBuilder hex = new StringBuilder();
                for (byte b : digest) hex.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
                if (!identity.signerFingerprint.equals(hex.toString())) throw new SecurityException("APK signer changed");
            } catch (java.security.NoSuchAlgorithmException unavailable) { throw new IllegalStateException(unavailable); }
            if (!admittedCacheHit && admittedKey != null && !admittedRacy
                    && !D2ManifestCache.racy(admittedStamp, D2ManifestCache.clock.get())) {
                D2ManifestCache.promoteToAdmitted(admittedKey);
            }
            synchronized (sAdmittedLibsApplied) {
                if (sAdmittedLibsApplied.add(parsed)) {
                    markSystemPartition(parsed.applicationInfo, identity.codePath);
                    applySharedLibraries(parsed);
                }
            }
            final boolean enabled = parsed.applicationInfo.enabled && record.enabled();
            PackageInfo info = PackageParser.generatePackageInfo(parsed, null,
                    adjustFlags(flags) | PackageManager.MATCH_DISABLED_COMPONENTS, record.identity().installTime,
                    record.identity().updateTime, null, FrameworkPackageUserState.DEFAULT);
            if (info == null) return null; // AOSP flag mismatch, e.g. MATCH_SYSTEM_ONLY on a data APK.
            if (info.applicationInfo == null) throw new IllegalStateException("APK metadata unavailable");
            String apk = parsed.baseCodePath;
            String dpKey = startEpoch + "|" + startPathEpoch + "|" + startPackageEpoch + "|"
                    + identity.leaseIdentity() + "|" + apk + "|" + route.visibility() + "|" + beforeCluster;
            DevicePaths admittedPaths = sAdmittedDevicePaths.get(dpKey);
            if (admittedPaths == null) {
                admittedPaths = readDevicePaths(name, apk, parsed, identity, route);
                if (sAdmittedDevicePaths.size() >= 512) sAdmittedDevicePaths.clear();
                sAdmittedDevicePaths.put(dpKey, admittedPaths);
            }
            if ((info.applicationInfo.privateFlags & ApplicationInfo.PRIVATE_FLAG_ISOLATED_SPLIT_LOADING) != 0
                    && admittedPaths.splitNames != null) {
                DevicePaths baseOnly = new DevicePaths();
                baseOnly.uid = admittedPaths.uid;
                baseOnly.dataDir = admittedPaths.dataDir;
                baseOnly.nativeLibraryDir = admittedPaths.nativeLibraryDir;
                baseOnly.primaryCpuAbi = admittedPaths.primaryCpuAbi;
                applyDevicePaths(info.applicationInfo, apk, baseOnly, false, route);
                applyAdmittedIsolatedSplits(info.applicationInfo,
                        new File(apk).getParent(), startEpoch, beforeCluster);
            } else {
                applyDevicePaths(info.applicationInfo, apk, admittedPaths, true, route);
            }
            finishPackagePaths(info, component -> {
                if (component == null) return;
                component.applicationInfo = info.applicationInfo;
                applyComponentProcess(component);
            });
            info.applicationInfo.uid = identity.uid;
            info.applicationInfo.enabled = enabled;
            info.firstInstallTime = identity.installTime;
            info.lastUpdateTime = identity.updateTime;
            info.activities = keepEnabled(info.activities, flags, ActivityInfo[]::new);
            info.receivers = keepEnabled(info.receivers, flags, ActivityInfo[]::new);
            info.services = keepEnabled(info.services, flags, ServiceInfo[]::new);
            info.providers = keepEnabled(info.providers, flags, ProviderInfo[]::new);
            record.requireSame(PackageManagerAdapter.readAdmittedPackageMinimalRecord(name, route));
            List<ApkMemberStamp> afterCluster = admittedApkStamp(canonicalCode);
            if (!beforeCluster.equals(afterCluster)) {
                throw new SecurityException("Admitted APK cluster changed during read");
            }
            requireAdmittedSplitPathsMatchCluster(canonicalCode, parsed, info.applicationInfo, afterCluster);
            synchronized (sParsePublicationLock) {
                if (startEpoch != sParseEpoch
                        || startPackageEpoch != sParsePackageEpochs.getOrDefault(name, 0L)
                        || startPathEpoch != sParsePathEpochs.getOrDefault(canonicalCode, 0L)
                        || (baseKey != null && startBaseEpoch != sParsePathEpochs.getOrDefault(baseKey, 0L))) {
                    throw new SecurityException("Admitted APK parse epoch invalidated during read");
                }
            }
            return info;
        } finally {
            synchronized (sParsePublicationLock) {
                if (--sAdmittedReadsInFlight == 0) {
                    sParsePackageEpochs.clear();
                }
            }
        }
    }

    private static void requireAdmittedSplitPathsMatchCluster(String canonicalCode,
            PackageParser.Package parsed, ApplicationInfo ai, List<ApkMemberStamp> cluster) {
        File codeTarget = new File(canonicalCode);
        File clusterDir = codeTarget.isDirectory() ? codeTarget : codeTarget.getParentFile();
        String expectedBase = cachePath(codeTarget.isDirectory()
                ? new File(codeTarget, "base.apk").getPath() : canonicalCode);
        String parsedBase = parsed.baseCodePath != null ? cachePath(parsed.baseCodePath) : null;
        String returnedBase = ai.sourceDir != null ? cachePath(ai.sourceDir) : null;
        if (expectedBase == null || !expectedBase.equals(parsedBase) || !expectedBase.equals(returnedBase)) {
            throw new SecurityException("Admitted base APK path diverged from verified snapshot");
        }
        if (ai.publicSourceDir != null && !expectedBase.equals(cachePath(ai.publicSourceDir))) {
            throw new SecurityException("Admitted public base APK path diverged from verified snapshot");
        }
        Set<String> stampedSplits = new HashSet<>();
        for (ApkMemberStamp member : cluster) {
            if (member.name().startsWith("split_") && member.name().endsWith(".apk")
                    && member.name().length() > 10) {
                String full = clusterDir != null ? cachePath(new File(clusterDir, member.name()).getPath()) : null;
                if (full == null) {
                    throw new SecurityException("Admitted stamped split path invalid");
                }
                stampedSplits.add(full);
            }
        }
        Set<String> verifiedSplits = new HashSet<>();
        if (parsed.splitCodePaths != null) {
            for (String splitPath : parsed.splitCodePaths) {
                if (splitPath == null) {
                    throw new SecurityException("Verified split path missing");
                }
                String full = cachePath(splitPath);
                if (full == null || !verifiedSplits.add(full)) {
                    throw new SecurityException("Verified split path invalid or duplicate");
                }
            }
        }
        Set<String> returnedSplits = new HashSet<>();
        if (ai.splitSourceDirs != null) {
            if (ai.splitPublicSourceDirs != null && !Arrays.equals(ai.splitSourceDirs, ai.splitPublicSourceDirs)) {
                throw new SecurityException("Admitted split public paths diverged from split source paths");
            }
            for (String splitPath : ai.splitSourceDirs) {
                if (splitPath == null) {
                    throw new SecurityException("Admitted split path missing");
                }
                String full = cachePath(splitPath);
                if (full == null || !returnedSplits.add(full)) {
                    throw new SecurityException("Admitted split path invalid or duplicate");
                }
            }
        }
        if (!returnedSplits.equals(verifiedSplits)) {
            throw new SecurityException("Admitted split paths diverged from verified PackageParser splits");
        }
        if (!returnedSplits.equals(stampedSplits)) {
            throw new SecurityException("Admitted split paths diverged from verified APK cluster");
        }
    }

    public static PackageInfo getPackageInfo(String pkgName, int flags) {
        return getPackageInfo(pkgName, flags, PackageManagerAdapter.packageReadRoute());
    }

    static PackageInfo getPackageInfo(String pkgName, int flags, PackageManagerAdapter.PackageReadRoute route) {
        if (PLATFORM_PACKAGE.equals(pkgName)) return PlatformPackage.packageInfo(flags & 0xffffffffL);
        PackageParser.Package pkg = getParsedPackage(pkgName, route);
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            if ((f & (PackageManager.GET_SIGNATURES
                    | PackageManager.GET_SIGNING_CERTIFICATES)) != 0) {
                ensureCertificates(pkg, pkgName);
            }
            // Generate every component (MATCH_DISABLED_COMPONENTS), then keep the ones
            // enabledFor(caller's flags) accepts: generatePackageInfo's own isMatch sees
            // only the manifest android:enabled (FrameworkPackageUserState.DEFAULT), not
            // the app's setComponentEnabledSetting writes, so getPackageInfo(GET_*) and
            // get*Info would otherwise disagree about one component (AOSP PackageInfoUtils
            // builds both from the same user state).
            PackageInfo pi = PackageParser.generatePackageInfo(pkg, null /*gids*/,
                    f | PackageManager.MATCH_DISABLED_COMPONENTS,
                    0 /*firstInstallTime*/, 0 /*lastUpdateTime*/,
                    null /*grantedPermissions*/, FrameworkPackageUserState.DEFAULT);
            // Components share pi.applicationInfo (generatePackageInfo:717-723),
            // so correcting it once fixes every embedded ComponentInfo too.
            normalize(pi, route);
            pi.activities = keepEnabled(pi.activities, flags, ActivityInfo[]::new);
            pi.receivers = keepEnabled(pi.receivers, flags, ActivityInfo[]::new);
            pi.services = keepEnabled(pi.services, flags, ServiceInfo[]::new);
            pi.providers = keepEnabled(pi.providers, flags, ProviderInfo[]::new);
            return pkg.splitNames == null || currentSplitSnapshot(pkg) ? pi : null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getPackageInfo(" + pkgName + ") failed: " + t);
            return null;
        }
    }

    /**
     * The components of a generated array that enabledFor(flags) accepts.  null stays
     * null (GET_* not requested); an array that ends up empty becomes null, as
     * PackageParser.generatePackageInfo leaves it when no component matches.
     */
    private static <T extends android.content.pm.ComponentInfo> T[] keepEnabled(
            T[] in, int flags, java.util.function.IntFunction<T[]> mk) {
        if (in == null) return null;
        java.util.List<T> out = new ArrayList<>(in.length);
        for (T c : in) if (enabledFor(c, flags)) out.add(c);
        return out.isEmpty() ? null : out.toArray(mk.apply(out.size()));
    }

    public static ApplicationInfo getApplicationInfo(String pkgName, int flags) {
        PackageManagerAdapter.PackageReadRoute route = PackageManagerAdapter.packageReadRoute();
        if (flags == 0 && route.visibility()
                && pkgName != null && !pkgName.isEmpty()
                && !PLATFORM_PACKAGE.equals(pkgName)
                && android.app.ActivityThread.currentActivityThread() == null) {
            ApplicationInfo preBindOwn = resolvePreBindOwnApplicationInfo(pkgName);
            if (preBindOwn != null) return preBindOwn;
        }
        return getApplicationInfo(pkgName, flags, route);
    }

    /**
     * Kernel-verified self-only ApplicationInfo lookup strictly during zygote
     * child bootstrap (before ActivityThread.main() creates the ActivityThread).
     * OhZygoteConnection.resolveTargetSdk(niceName) and SameAppSubProcessMain
     * call the 2-arg getApplicationInfo(bundleName, 0) here; without this,
     * M4-03 visibility rejects the unbound process and targetSdk stays 0 across
     * every Android app under gms_d2=true. Authenticated strictly against BMS
     * GetBundleInfoForSelf (IPCSkeleton::GetCallingUid() == Process.myUid()).
     */
    private static ApplicationInfo resolvePreBindOwnApplicationInfo(String pkgName) {
        try {
            if (android.os.Binder.getCallingPid() != android.os.Process.myPid()
                    || android.os.Binder.getCallingUid() != android.os.Process.myUid()) {
                return null;
            }
            String json = PackageManagerAdapter.gmsCommittedBundleInfo(pkgName);
            if (json == null || json.isEmpty()) return null;
            JSONObject rec = new JSONObject(json);
            if (!pkgName.equals(rec.optString("name", ""))) return null;
            if (rec.optInt("uid", -1) != android.os.Process.myUid()) return null;
            JSONObject appObj = rec.optJSONObject("applicationInfo");
            String codePath = appObj != null ? appObj.optString("codePath", "") : "";
            if (codePath.isEmpty()) return null;
            File cpFile = new File(codePath);
            File baseApk = cpFile.isDirectory() ? new File(cpFile, "base.apk") : null;
            String apk = (baseApk != null && baseApk.isFile())
                    ? baseApk.getAbsolutePath() : resolveBaseApkPath(codePath, pkgName);
            if (apk == null || !new File(apk).isFile()) return null;
            PackageParser.Package parsed = parseApk(apk);
            if (parsed == null || !pkgName.equals(parsed.packageName)) return null;
            return PackageParser.generateApplicationInfo(parsed,
                    adjustFlags(0), FrameworkPackageUserState.DEFAULT, 0);
        } catch (Throwable unavailable) {
            return null;
        }
    }

    static ApplicationInfo getApplicationInfo(String pkgName, int flags, PackageManagerAdapter.PackageReadRoute route) {
        if (route.admitted() && !PLATFORM_PACKAGE.equals(pkgName)
                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null) {
            PackageInfo info = getAdmittedPackageInfo(pkgName, flags,
                    PackageManagerAdapter.readAdmittedPackageMinimalRecord(pkgName, route), route);
            return info == null ? null : info.applicationInfo;
        }
        if (PLATFORM_PACKAGE.equals(pkgName)) return PlatformPackage.applicationInfo(flags & 0xffffffffL);
        PackageParser.Package pkg = getParsedPackage(pkgName, route);
        if (pkg == null) return null;
        try {
            ApplicationInfo ai = PackageParser.generateApplicationInfo(pkg,
                    adjustFlags(flags), FrameworkPackageUserState.DEFAULT, 0);
            applyDevicePaths(ai, route);
            return pkg.splitNames == null || currentSplitSnapshot(pkg) ? ai : null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getApplicationInfo(" + pkgName + ") failed: " + t);
            return null;
        }
    }

    // ------------------------------------------------------------------
    // Component query faces
    // ------------------------------------------------------------------

    private static boolean currentSplitSnapshot(PackageParser.Package pkg) {
        if (pkg == null || pkg.baseCodePath == null) return false;
        File base = new File(pkg.baseCodePath);
        var expected = sApkClusters.get(base.getPath());
        try {
            return expected != null && expected.equals(apkClusterStamp(base))
                    && sParsed.get(base.getPath()) == pkg && sApkClusters.get(base.getPath()) == expected;
        } catch (IOException | SecurityException failure) {
            return false;
        }
    }

    private static boolean admittedComponentRead(String packageName, PackageManagerAdapter.PackageReadRoute route) {
        return (route.admitted()
                && !PLATFORM_PACKAGE.equals(packageName)
                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(packageName) == null)
                // PR-M4b: a core package PR-M4 admits to this non-core caller is read on the admitted route.
                || GmsPackageQueries.foreignCoreCandidate(packageName, route);
    }

    private static <T extends android.content.pm.ComponentInfo> T getAdmittedComponent(
            ComponentName cn, int flags, int componentFlag, java.util.function.Function<PackageInfo, T[]> select,
            PackageManagerAdapter.PackageReadRoute route) {
        String name = cn.getPackageName();
        PackageInfo info = getAdmittedPackageInfo(name, flags | componentFlag,
                PackageManagerAdapter.readAdmittedPackageMinimalRecord(name, route), route);
        if (info == null) return null;
        T[] components = select.apply(PackageManagerAdapter.redactPackageDataDirs(info, route));
        if (components != null) {
            for (T component : components) {
                if (cn.getClassName().equals(component.name)) return component;
            }
        }
        return null;
    }

    public static ActivityInfo getActivityInfo(ComponentName cn, int flags) {
        return getActivityInfo(cn, flags, PackageManagerAdapter.packageReadRoute());
    }

    static ActivityInfo getActivityInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {
        if (cn == null) return null;
        if (admittedComponentRead(cn.getPackageName(), route))
            return getAdmittedComponent(cn, flags, PackageManager.GET_ACTIVITIES, info -> info.activities, route);
        PackageParser.Package pkg = getParsedPackage(cn.getPackageName(), route);
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            String cls = cn.getClassName();
            for (PackageParser.Activity a : pkg.activities) {
                if (cls.equals(a.className)) {
                    ActivityInfo ai = PackageParser.generateActivityInfo(a, f,
                            FrameworkPackageUserState.DEFAULT, 0);
                    if (ai != null && (route.d2() || route.visibility())) ai = new ActivityInfo(ai);
                    normalize(ai, route);
                    if (ai != null && pkg.splitNames != null && !currentSplitSnapshot(pkg)) return null;
                    return enabledFor(ai, flags) ? ai : null;
                }
            }
            return null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getActivityInfo(" + cn + ") failed: " + t);
            return null;
        }
    }

    public static ActivityInfo getReceiverInfo(ComponentName cn, int flags) {
        return getReceiverInfo(cn, flags, PackageManagerAdapter.packageReadRoute());
    }

    static ActivityInfo getReceiverInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {
        if (cn == null) return null;
        if (admittedComponentRead(cn.getPackageName(), route))
            return getAdmittedComponent(cn, flags, PackageManager.GET_RECEIVERS, info -> info.receivers, route);
        PackageParser.Package pkg = getParsedPackage(cn.getPackageName(), route);
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            String cls = cn.getClassName();
            for (PackageParser.Activity r : pkg.receivers) {
                if (cls.equals(r.className)) {
                    ActivityInfo ai = PackageParser.generateActivityInfo(r, f,
                            FrameworkPackageUserState.DEFAULT, 0);
                    if (ai != null && (route.d2() || route.visibility())) ai = new ActivityInfo(ai);
                    normalize(ai, route);
                    if (ai != null && pkg.splitNames != null && !currentSplitSnapshot(pkg)) return null;
                    return enabledFor(ai, flags) ? ai : null;
                }
            }
            return null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getReceiverInfo(" + cn + ") failed: " + t);
            return null;
        }
    }

    public static ServiceInfo getServiceInfo(ComponentName cn, int flags) {
        return getServiceInfo(cn, flags, PackageManagerAdapter.packageReadRoute());
    }

    static ServiceInfo getServiceInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {
        if (cn == null) return null;
        if (admittedComponentRead(cn.getPackageName(), route))
            return getAdmittedComponent(cn, flags, PackageManager.GET_SERVICES, info -> info.services, route);
        PackageParser.Package pkg = getParsedPackage(cn.getPackageName(), route);
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            String cls = cn.getClassName();
            for (PackageParser.Service s : pkg.services) {
                if (cls.equals(s.className)) {
                    ServiceInfo si = PackageParser.generateServiceInfo(s, f,
                            FrameworkPackageUserState.DEFAULT, 0);
                    if (si != null && (route.d2() || route.visibility())) si = new ServiceInfo(si);
                    normalize(si, route);
                    if (si != null && pkg.splitNames != null && !currentSplitSnapshot(pkg)) return null;
                    return enabledFor(si, flags) ? si : null;
                }
            }
            return null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getServiceInfo(" + cn + ") failed: " + t);
            return null;
        }
    }

    public static ProviderInfo getProviderInfo(ComponentName cn, int flags) {
        return getProviderInfo(cn, flags, PackageManagerAdapter.packageReadRoute());
    }

    static ProviderInfo getProviderInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {
        if (cn == null) return null;
        if (admittedComponentRead(cn.getPackageName(), route))
            return getAdmittedComponent(cn, flags, PackageManager.GET_PROVIDERS, info -> info.providers, route);
        PackageParser.Package pkg = getParsedPackage(cn.getPackageName(), route);
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            String cls = cn.getClassName();
            for (PackageParser.Provider p : pkg.providers) {
                if (cls.equals(p.className)) {
                    ProviderInfo pi = PackageParser.generateProviderInfo(p, f,
                            FrameworkPackageUserState.DEFAULT, 0);
                    if (pi != null && (route.d2() || route.visibility())) pi = new ProviderInfo(pi);
                    normalize(pi, route);
                    if (pi != null && pkg.splitNames != null && !currentSplitSnapshot(pkg)) return null;
                    return enabledFor(pi, flags) ? pi : null;
                }
            }
            return null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getProviderInfo(" + cn + ") failed: " + t);
            return null;
        }
    }

    /**
     * Resolve a content authority against every parsed package.  authority is
     * stored un-split (PackageParser.java:5199) and may be a semicolon-separated
     * list — split and match each segment exactly, as PMS does.
     */
    public static ProviderInfo resolveContentProvider(String authority, int flags) {
        return resolveContentProvider(authority, flags, PackageManagerAdapter.packageReadRoute());
    }

    static ProviderInfo resolveContentProvider(String authority, int flags,
            PackageManagerAdapter.PackageReadRoute route) {
        if (authority == null) return null;
        Map<PackageParser.Package, ForeignCandidate> prevForeign = sForeignBeforeScope.get();
        Map<PackageParser.Package, ForeignCandidate> foreignBeforeMap = new java.util.IdentityHashMap<>();
        sForeignBeforeScope.set(foreignBeforeMap);
        try {
            int f = adjustFlags(flags);
            List<PackageParser.Package> cands = implicitCandidates(route);
            Set<String> cpBatch = null;
            if (route.visibility() && cands.size() > 1) {
                List<String> names = new ArrayList<>(cands.size());
                for (PackageParser.Package p : cands) {
                    if (p != null && p.packageName != null) names.add(p.packageName);
                }
                cpBatch = GmsPackageQueries.batchVisibleLocalCore(names, route);
            }
            for (PackageParser.Package pkg : cands) {
                if (route.visibility() && (cpBatch != null
                        ? (pkg.packageName == null || !cpBatch.contains(pkg.packageName))
                        : !PackageManagerAdapter.isM403Visible(pkg.packageName, route))) continue;
                for (PackageParser.Provider p : pkg.providers) {
                    String auth = p.info != null ? p.info.authority : null;
                    if (auth == null) continue;
                    for (String seg : auth.split(";")) {
                        if (authority.equals(seg)) {
                            boolean foreignCore = GmsPackageQueries.foreignCoreCandidate(pkg.packageName, route);
                            ForeignCandidate fc = foreignCore ? foreignBeforeMap.get(pkg) : null;
                            BmsMinimalPackageRecord before = fc != null ? fc.record() : null;
                            if (foreignCore && (before == null || before.status() != BmsMinimalPackageRecord.Status.PRESENT)) {
                                continue;
                            }
                            ProviderInfo gen = PackageParser.generateProviderInfo(p, f,
                                    FrameworkPackageUserState.DEFAULT, 0);
                            if (gen == null) return null;
                            final boolean copy = foreignCore || route.d2() || route.visibility();
                            final ProviderInfo pi = copy ? new ProviderInfo(gen) : gen;
                            if (copy && pi.applicationInfo != null) {
                                pi.applicationInfo = new ApplicationInfo(pi.applicationInfo);
                            }
                            if (foreignCore) {
                                ProviderInfo checked = GmsPackageQueries.foreignCoreRead(() -> {
                                    normalize(pi, route);
                                    before.requireSame(GmsPackageQueries.admittedForeignRecord(pkg.packageName, route));
                                    return pi;
                                }, null);
                                if (checked == null) continue;
                                if (!foreignSplitSnapshotCurrent(fc)) return null;
                            } else {
                                normalize(pi, route);
                                if (pkg.splitNames != null && !currentSplitSnapshot(pkg)) return null;
                            }
                            if (route.d2()) {
                                if ((flags & PackageManager.MATCH_SYSTEM_ONLY) != 0
                                        && (pi.applicationInfo == null
                                            || (pi.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) == 0)) {
                                    return null;
                                }
                                int bootMask = PackageManager.MATCH_DIRECT_BOOT_AWARE | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
                                int effBoot = (f & bootMask) == 0 ? bootMask : (f & bootMask);
                                boolean matchesAware = (effBoot & PackageManager.MATCH_DIRECT_BOOT_AWARE) != 0 && pi.directBootAware;
                                boolean matchesUnaware = (effBoot & PackageManager.MATCH_DIRECT_BOOT_UNAWARE) != 0 && !pi.directBootAware;
                                if (!matchesAware && !matchesUnaware) return null;
                            }
                            return enabledFor(pi, flags) ? pi : null;
                        }
                    }
                }
            }
            return null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "resolveContentProvider(" + authority + ") failed: " + t);
            return null;
        } finally {
            if (prevForeign == null) {
                sForeignBeforeScope.remove();
            } else {
                sForeignBeforeScope.set(prevForeign);
            }
        }
    }

    public static final class StaleProviderDeclaration extends IllegalStateException {
        private StaleProviderDeclaration() {
            super("APK cluster changed while reading a provider declaration");
        }
    }

    /**
     * The provider of pkgName whose authority list contains authority, generated whatever
     * its enabled state (MATCH_DISABLED_COMPONENTS), or null when the package does not
     * declare it.  Lets ContentProviderRegistry tell an own-app authority that bind did not
     * install (disabled, or enabled at runtime) from a foreign one.
     */
    public static ProviderInfo findDeclaredProvider(String pkgName, String authority) {
        if (pkgName == null || authority == null) return null;
        PackageManagerAdapter.PackageReadRoute route = PackageManagerAdapter.packageReadRoute();
        PackageParser.Package pkg = getParsedPackage(pkgName, route);
        if (pkg == null) return null;
        try {
            int f = adjustFlags(PackageManager.MATCH_DISABLED_COMPONENTS);
            for (PackageParser.Provider p : pkg.providers) {
                String auth = p.info != null ? p.info.authority : null;
                if (auth == null) continue;
                for (String seg : auth.split(";")) {
                    if (authority.equals(seg.trim())) {
                        ProviderInfo pi = PackageParser.generateProviderInfo(p, f,
                                FrameworkPackageUserState.DEFAULT, 0);
                        if (pi != null) {
                            pi = new ProviderInfo(pi);
                            if (pi.applicationInfo != null) {
                                pi.applicationInfo = new ApplicationInfo(pi.applicationInfo);
                            }
                        }
                        normalize(pi, route);
                        if (pi != null && pkg.splitNames != null && !currentSplitSnapshot(pkg)) {
                            throw new StaleProviderDeclaration();
                        }
                        return pi;
                    }
                }
            }
            return null;
        } catch (StaleProviderDeclaration e) {
            throw e;
        } catch (IsolatedSplitsFailure e) {
            throw new StaleProviderDeclaration();
        } catch (Throwable t) {
            AdapterLog.e(TAG, "findDeclaredProvider(" + pkgName + ", " + authority + ") failed: " + t);
            return null;
        }
    }

    /** Prove an own declaration or its absence before reserving a cacheable OH authority. */
    public static ProviderInfo findCurrentDeclaredProvider(String authority) {
        PackageManagerAdapter.PackageReadRoute route = PackageManagerAdapter.packageReadRoute();
        BmsInstallationIdentity identity = adapter.core.GmsM403Runtime.principal(route.m403());
        // The targetless self proof is token-bound, including a shared-UID member
        // that does not occupy the UID index.
        long version = PackageManagerAdapter.committedOwnVersion(identity);
        File code = new File(identity.codePath);
        if (!code.isAbsolute() || !code.toPath().normalize().equals(code.toPath()))
            throw new IllegalStateException("Own provider manifest path unavailable");
        boolean directory = code.isDirectory();
        File base = directory || "base.apk".equals(code.getName())
                ? GmsModernMetadata.committedBase(identity) : null;
        List<ApkMemberStamp> before = base == null ? null : providerClusterStamp(base);
        String manifestPath = identity.codePath;
        if (base != null) {
            manifestPath = directory || before.size() > 1 ? base.getParent() : base.getPath();
        }
        PackageParser.Package pkg = readManifest(identity.packageName, manifestPath, version, true, true);
        if (base != null && !before.equals(providerClusterStamp(base))) throw new StaleProviderDeclaration();
        if (pkg == null) throw new IllegalStateException("Own provider manifest unavailable");
        if (base == null ? pkg.splitNames != null : !base.getPath().equals(pkg.baseCodePath))
            throw new StaleProviderDeclaration();
        ProviderInfo provider = declaredProvider(pkg, authority, route);
        if (version != PackageManagerAdapter.committedOwnVersion(identity))
            throw new IllegalStateException("Own provider manifest version changed");
        if (base != null && !before.equals(providerClusterStamp(base))) {
            throw new StaleProviderDeclaration();
        }
        return provider;
    }

    private static List<ApkMemberStamp> providerClusterStamp(File base) {
        try {
            List<ApkMemberStamp> stamp = apkClusterStamp(base);
            if (stamp.stream().noneMatch(member -> base.getName().equals(member.name())))
                throw new StaleProviderDeclaration();
            return stamp;
        } catch (IOException | SecurityException unavailable) {
            throw new StaleProviderDeclaration();
        }
    }

    private static ProviderInfo declaredProvider(PackageParser.Package pkg, String authority,
            PackageManagerAdapter.PackageReadRoute route) {
        int flags = adjustFlags(PackageManager.MATCH_DISABLED_COMPONENTS);
        for (PackageParser.Provider declaration : pkg.providers) {
            String names = declaration.info == null ? null : declaration.info.authority;
            if (names == null) continue;
            for (String name : names.split(";")) {
                if (!authority.equals(name.trim())) continue;
                ProviderInfo info = PackageParser.generateProviderInfo(declaration, flags,
                        FrameworkPackageUserState.DEFAULT, 0);
                if (info == null) throw new IllegalStateException("Own provider declaration unavailable");
                info = new ProviderInfo(info);
                if (info.applicationInfo != null) {
                    info.applicationInfo = new ApplicationInfo(info.applicationInfo);
                }
                normalize(info, route);
                return info;
            }
        }
        return null;
    }

    /**
     * Whether pkgName declares a component with exactly this class name (activity,
     * activity-alias, receiver, service or provider), as AndroidPackageUtils
     * .hasComponentClassName.
     */
    public static boolean hasComponentClass(String pkgName, String cls) {
        return hasComponentClass(pkgName, cls, PackageManagerAdapter.packageReadRoute());
    }

    static boolean hasComponentClass(String pkgName, String cls, PackageManagerAdapter.PackageReadRoute route) {
        PackageParser.Package pkg = getParsedPackage(pkgName, route);
        if (pkg == null || cls == null) return false;
        for (PackageParser.Activity a : pkg.activities) if (cls.equals(a.className)) return true;
        for (PackageParser.Activity r : pkg.receivers) if (cls.equals(r.className)) return true;
        for (PackageParser.Service v : pkg.services) if (cls.equals(v.className)) return true;
        for (PackageParser.Provider p : pkg.providers) if (cls.equals(p.className)) return true;
        return false;
    }

    /** Enabled for a query without MATCH_DISABLED_COMPONENTS (manifest values + the app's settings). */
    public static boolean isEnabledNow(android.content.pm.ComponentInfo ci) {
        return enabledFor(ci, 0);
    }

    /**
     * The enabled ProviderInfo of a package (queryContentProviders): like
     * ComputerEngine.queryContentProviders, a provider is left out unless
     * ComponentEnabledPolicy says it is enabled for these flags.
     */
    public static List<ProviderInfo> getProvidersForPackage(String pkgName, int flags) {
        return getProvidersForPackage(pkgName, flags, PackageManagerAdapter.packageReadRoute());
    }

    static List<ProviderInfo> getProvidersForPackage(String pkgName, int flags,
            PackageManagerAdapter.PackageReadRoute route) {
        return getProvidersForProcess(pkgName, null, flags, route);
    }

    /**
     * The enabled providers of a package, highest initOrder first (ComputerEngine
     * .queryContentProviders sorts with sProviderInitOrderSorter; List.sort is
     * stable, so equal initOrder keeps manifest order).  A provider declared
     * android:enabled="false" is left out, so it is never instantiated
     * (AlipayGphone's HMS UpdateProvider, whose class is not in the APK).
     * processName != null keeps only that process's providers
     * (ComponentResolverBase.queryProviders; the uid / PCC-sandbox checks there
     * are implied: every provider of one package shares its app id and the
     * adapter has no PCC sandbox).  The bind path passes null, see
     * PackageManagerAdapter.getProvidersForBind.
     */
    public static List<ProviderInfo> getProvidersForProcess(String pkgName, String processName, int flags) {
        return getProvidersForProcess(pkgName, processName, flags, PackageManagerAdapter.packageReadRoute());
    }

    static List<ProviderInfo> getProvidersForProcess(String pkgName, String processName, int flags,
            PackageManagerAdapter.PackageReadRoute route) {
        if (PackageManagerAdapter.isCrossUserQuery(route)) return null;
        if (route.visibility() && !PackageManagerAdapter.isM403Visible(pkgName, route)) return null;
        boolean foreignCore = GmsPackageQueries.foreignCoreCandidate(pkgName, route);
        BmsMinimalPackageRecord before = foreignCore
                ? GmsPackageQueries.admittedForeignRecord(pkgName, route) : null;
        if (foreignCore && before.status() != BmsMinimalPackageRecord.Status.PRESENT) return null;
        ForeignCandidate fc = foreignCore ? parseAdmittedForeignCandidate(before, route) : null;
        PackageParser.Package pkg = foreignCore
                ? (fc != null ? fc.pkg() : null)
                : getParsedPackage(pkgName, route);
        if (pkg == null) return null;
        Map<PackageParser.Package, ForeignCandidate> prevForeign = sForeignBeforeScope.get();
        if (foreignCore && fc != null) {
            Map<PackageParser.Package, ForeignCandidate> scoped = new java.util.IdentityHashMap<>();
            scoped.put(fc.pkg(), fc);
            sForeignBeforeScope.set(scoped);
        }
        try {
            int f = adjustFlags(flags);
            List<ProviderInfo> out = new ArrayList<>();
            ApplicationInfo normalizedAppInfo = null;
            for (PackageParser.Provider p : pkg.providers) {
                ProviderInfo pi = PackageParser.generateProviderInfo(p, f,
                        FrameworkPackageUserState.DEFAULT, 0);
                if (pi == null) continue;
                if (foreignCore || route.d2() || route.visibility()) {
                    pi = new ProviderInfo(pi);
                    if (pi.applicationInfo != null) {
                        pi.applicationInfo = new ApplicationInfo(pi.applicationInfo);
                    }
                }
                if (normalizedAppInfo != null && pi.applicationInfo != null
                        && pkgName.equals(pi.applicationInfo.packageName)) {
                    pi.applicationInfo = (foreignCore || route.d2() || route.visibility())
                            ? new ApplicationInfo(normalizedAppInfo) : normalizedAppInfo;
                    applyComponentProcess(pi);
                } else {
                    normalize(pi, route);
                    if (normalizedAppInfo == null && pi.applicationInfo != null
                            && pkgName.equals(pi.applicationInfo.packageName)) {
                        normalizedAppInfo = pi.applicationInfo;
                    }
                }
                String effectiveProcess = route.d2() && "com.google.android.gms".equals(pi.packageName)
                        ? "com.google.android.gms" : pi.processName;
                if (processName != null && !processName.equals(effectiveProcess)) continue;
                // [PARTIAL] OH7 launches Android user 0 only after OH user 100 unlock (no locked direct-boot state);
                // flags==0 therefore admits both aware and unaware providers (consistent with adjustFlags above),
                // while explicit MATCH_DIRECT_BOOT_AWARE / MATCH_DIRECT_BOOT_UNAWARE bits filter per AOSP
                // PackageUserStateUtils.java:78-82.
                if (route.d2()) {
                    int bootMask = PackageManager.MATCH_DIRECT_BOOT_AWARE | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
                    int effBoot = (f & bootMask) == 0 ? bootMask : (f & bootMask);
                    boolean matchesAware = (effBoot & PackageManager.MATCH_DIRECT_BOOT_AWARE) != 0 && pi.directBootAware;
                    boolean matchesUnaware = (effBoot & PackageManager.MATCH_DIRECT_BOOT_UNAWARE) != 0 && !pi.directBootAware;
                    if (!matchesAware && !matchesUnaware) continue;
                }
                if (!enabledFor(pi, flags)) {
                    AdapterLog.i(TAG, "provider " + pi.name + " left out: disabled (android:enabled / setting)");
                    continue;
                }
                out.add(pi);
            }
            if (foreignCore) {
                before.requireSame(GmsPackageQueries.admittedForeignRecord(pkgName, route));
                if (!foreignSplitSnapshotCurrent(fc)) out.clear();
            } else {
                if (pkg.splitNames != null && !currentSplitSnapshot(pkg)) out.clear();
            }
            out.sort((p1, p2) -> Integer.compare(p2.initOrder, p1.initOrder));
            return out;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getProvidersForProcess(" + pkgName + ", " + processName + ") failed: " + t);
            return null;
        } finally {
            if (foreignCore && fc != null) {
                if (prevForeign == null) sForeignBeforeScope.remove();
                else sForeignBeforeScope.set(prevForeign);
            }
        }
    }

    // ------------------------------------------------------------------
    // Intent query faces — over every parsed package (explicit targets are
    // parsed on demand; implicit intents match what is already parsed, which
    // always includes the host once bindApplication ran)
    // ------------------------------------------------------------------

    private static int matchFilter(IntentFilter filter, Intent intent, String resolvedType) {
        String scheme = intent.getData() != null ? intent.getData().getScheme() : null;
        Uri data = intent.getData();
        Set<String> categories = intent.getCategories();
        return filter.match(intent.getAction(), resolvedType, scheme, data, categories, TAG);
    }

    private static List<PackageParser.Package> candidatePackages(Intent intent,
            PackageManagerAdapter.PackageReadRoute route) {
        List<PackageParser.Package> out = new ArrayList<>();
        if (PackageManagerAdapter.isCrossUserQuery(route)) return out;
        String pkg = targetPackage(intent);
        if (pkg != null) {
            if (route.visibility() && !PackageManagerAdapter.isM403Visible(pkg, route)) return out;
            if (GmsPackageQueries.foreignCoreCandidate(pkg, route)) {
                BmsMinimalPackageRecord before = GmsPackageQueries.admittedForeignRecord(pkg, route);
                if (before.status() != BmsMinimalPackageRecord.Status.PRESENT) return out;
                ForeignCandidate fc = parseAdmittedForeignCandidate(before, route);
                if (fc != null) {
                    Map<PackageParser.Package, ForeignCandidate> scope = sForeignBeforeScope.get();
                    if (scope != null) scope.put(fc.pkg(), fc);
                    out.add(fc.pkg());
                }
                return out;
            }
            try {
                PackageParser.Package p = getParsedPackage(pkg, route);
                if (p != null) out.add(p);
            } catch (SecurityException | IllegalStateException unverified) {
                if (!route.admitted()) throw unverified;
            }
            return out;
        }
        out.addAll(implicitCandidates(route));
        return out;
    }

    /** Bitmask flags returned by {@link #queryActivityLauncherFlags(String, String)} (RC-62). */
    public static final int LAUNCHER_FLAG_MAIN_LAUNCHER = 1;
    public static final int LAUNCHER_FLAG_HOME = 2;

    /**
     * RC-62: Inspect the locally parsed manifest for an activity (or activity-alias)
     * and return bitmask flags indicating whether it declares an ACTION_MAIN +
     * CATEGORY_LAUNCHER filter and/or a CATEGORY_HOME filter.
     */
    public static int queryActivityLauncherFlags(String pkgName, String className) {
        if (pkgName == null || pkgName.isEmpty() || className == null || className.isEmpty()) {
            return 0;
        }
        PackageParser.Package pkg = getParsedPackage(pkgName, PackageManagerAdapter.packageReadRoute());
        if (pkg == null || pkg.activities == null) return 0;
        String resolvedCls = className.startsWith(".") ? (pkgName + className) : className;
        int flags = 0;
        for (PackageParser.Activity a : pkg.activities) {
            if (a == null) continue;
            String aName = a.className;
            String infoName = (a.info != null) ? a.info.name : null;
            if (!resolvedCls.equals(aName) && !resolvedCls.equals(infoName)) continue;
            if (a.intents == null) continue;
            for (PackageParser.ActivityIntentInfo f : a.intents) {
                if (f == null) continue;
                if (f.hasAction(Intent.ACTION_MAIN) && f.hasCategory(Intent.CATEGORY_LAUNCHER)) {
                    flags |= LAUNCHER_FLAG_MAIN_LAUNCHER;
                }
                if (f.hasCategory(Intent.CATEGORY_HOME)) {
                    flags |= LAUNCHER_FLAG_HOME;
                }
            }
        }
        return flags;
    }

    /**
     * [r5d] Inspect enabled ACTION_MAIN + CATEGORY_LAUNCHER activities (including
     * activity-aliases) of {@code pkgName} in its locally parsed manifest. When at
     * least one such enabled launcher entry exists and every enabled launcher entry
     * resolves to the exact same non-default same-package sub-process
     * ({@code pkgName + ":" + suffix}, e.g. Google Search's {@code :googleapp}),
     * return that process name; otherwise return {@code null}.
     */
    public static String queryUniformLauncherSubProcess(String pkgName) {
        if (pkgName == null || pkgName.isEmpty()) return null;
        PackageParser.Package pkg = getParsedPackage(pkgName, PackageManagerAdapter.packageReadRoute());
        if (pkg == null || pkg.activities == null || pkg.activities.isEmpty()) return null;
        String defaultProc = (pkg.applicationInfo != null && pkg.applicationInfo.processName != null
                && !pkg.applicationInfo.processName.isEmpty())
                ? pkg.applicationInfo.processName : pkgName;
        Map<String, PackageParser.Activity> byName = null;
        String commonSubProc = null;
        int matched = 0;
        for (PackageParser.Activity a : pkg.activities) {
            if (a == null || a.info == null || a.intents == null) continue;
            boolean isLauncher = false;
            for (PackageParser.ActivityIntentInfo f : a.intents) {
                if (f != null && f.hasAction(Intent.ACTION_MAIN)
                        && f.hasCategory(Intent.CATEGORY_LAUNCHER)) {
                    isLauncher = true;
                    break;
                }
            }
            if (!isLauncher) continue;
            if (!isEnabledNow(a.info)) continue;
            String proc = a.info.processName;
            if (a.info.targetActivity != null && !a.info.targetActivity.isEmpty()) {
                if (byName == null) {
                    byName = new HashMap<>();
                    for (PackageParser.Activity cand : pkg.activities) {
                        if (cand != null && cand.info != null && cand.info.name != null) {
                            byName.putIfAbsent(cand.info.name, cand);
                        }
                    }
                }
                String tgtName = a.info.targetActivity.startsWith(".")
                        ? (pkgName + a.info.targetActivity) : a.info.targetActivity;
                PackageParser.Activity tgt = byName.get(tgtName);
                if (tgt != null && tgt.info != null) {
                    if (!isEnabledNow(tgt.info)) continue;
                    if (proc == null || proc.isEmpty() || pkgName.equals(proc)) {
                        if (tgt.info.processName != null && !tgt.info.processName.isEmpty()) {
                            proc = tgt.info.processName;
                        }
                    }
                }
            }
            if (proc == null || proc.isEmpty()) proc = defaultProc;
            matched++;
            if (!isValidSamePackageSubProcess(pkgName, proc)) {
                return null;
            }
            if (commonSubProc == null) {
                commonSubProc = proc;
            } else if (!commonSubProc.equals(proc)) {
                return null;
            }
        }
        return matched > 0 ? commonSubProc : null;
    }

    static boolean isValidSamePackageSubProcess(String pkgName, String proc) {
        if (pkgName == null || pkgName.isEmpty() || proc == null) return false;
        String prefix = pkgName + ":";
        if (!proc.startsWith(prefix) || proc.length() <= prefix.length()) return false;
        for (int i = prefix.length(); i < proc.length(); i++) {
            char c = proc.charAt(i);
            boolean ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-';
            if (!ok) return false;
        }
        return true;
    }

    /** null = no parsable package involved (caller uses the OH route); else the matches. */
    public static List<ResolveInfo> queryActivities(Intent intent, String resolvedType, long flags) {
        return queryActivities(intent, resolvedType, flags, PackageManagerAdapter.packageReadRoute());
    }

    static List<ResolveInfo> queryActivities(Intent intent, String resolvedType, long flags,
            PackageManagerAdapter.PackageReadRoute route) {
        Map<PackageParser.Package, ForeignCandidate> prevForeign = sForeignBeforeScope.get();
        sForeignBeforeScope.set(new java.util.IdentityHashMap<>());
        try {
            List<PackageParser.Package> pkgs = candidatePackages(intent, route);
            if (pkgs.isEmpty()) return null;
            List<ResolveInfo> out = new ArrayList<>();
            for (PackageParser.Package pkg : pkgs) {
                for (PackageParser.Activity a : pkg.activities) {
                    collectComponentMatch(out, a.intents, a, null, null, intent, resolvedType, flags, route);
                }
            }
            if (route.d2()) {
                out.sort((a, b) -> {
                    if (a.priority != b.priority) return Integer.compare(b.priority, a.priority);
                    if (a.isDefault != b.isDefault) return a.isDefault ? -1 : 1;
                    if (a.match != b.match) return Integer.compare(b.match, a.match);
                    boolean sa = a.activityInfo != null && a.activityInfo.applicationInfo != null
                            && (a.activityInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    boolean sb = b.activityInfo != null && b.activityInfo.applicationInfo != null
                            && (b.activityInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    if (sa != sb) return sa ? -1 : 1;
                    String pa = a.activityInfo != null && a.activityInfo.packageName != null ? a.activityInfo.packageName : "";
                    String pb = b.activityInfo != null && b.activityInfo.packageName != null ? b.activityInfo.packageName : "";
                    return pa.compareTo(pb);
                });
            }
            return out;
        } finally {
            if (prevForeign == null) {
                sForeignBeforeScope.remove();
            } else {
                sForeignBeforeScope.set(prevForeign);
            }
        }
    }

    public static List<ResolveInfo> queryReceivers(Intent intent, String resolvedType, long flags) {
        return queryReceivers(intent, resolvedType, flags, PackageManagerAdapter.packageReadRoute());
    }

    static List<ResolveInfo> queryReceivers(Intent intent, String resolvedType, long flags,
            PackageManagerAdapter.PackageReadRoute route) {
        Map<PackageParser.Package, ForeignCandidate> prevForeign = sForeignBeforeScope.get();
        sForeignBeforeScope.set(new java.util.IdentityHashMap<>());
        try {
            List<PackageParser.Package> pkgs = candidatePackages(intent, route);
            if (pkgs.isEmpty()) return null;
            List<ResolveInfo> out = new ArrayList<>();
            for (PackageParser.Package pkg : pkgs) {
                for (PackageParser.Activity r : pkg.receivers) {
                    collectComponentMatch(out, r.intents, r, null, null, intent, resolvedType, flags, route);
                }
            }
            if (route.d2()) {
                out.sort((a, b) -> {
                    if (a.priority != b.priority) return Integer.compare(b.priority, a.priority);
                    if (a.isDefault != b.isDefault) return a.isDefault ? -1 : 1;
                    if (a.match != b.match) return Integer.compare(b.match, a.match);
                    boolean sa = a.activityInfo != null && a.activityInfo.applicationInfo != null
                            && (a.activityInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    boolean sb = b.activityInfo != null && b.activityInfo.applicationInfo != null
                            && (b.activityInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    if (sa != sb) return sa ? -1 : 1;
                    String pa = a.activityInfo != null && a.activityInfo.packageName != null ? a.activityInfo.packageName : "";
                    String pb = b.activityInfo != null && b.activityInfo.packageName != null ? b.activityInfo.packageName : "";
                    return pa.compareTo(pb);
                });
            }
            return out;
        } finally {
            if (prevForeign == null) {
                sForeignBeforeScope.remove();
            } else {
                sForeignBeforeScope.set(prevForeign);
            }
        }
    }

    public static List<ResolveInfo> queryServices(Intent intent, String resolvedType, long flags) {
        return queryServices(intent, resolvedType, flags, PackageManagerAdapter.packageReadRoute());
    }

    static List<ResolveInfo> queryServices(Intent intent, String resolvedType, long flags,
            PackageManagerAdapter.PackageReadRoute route) {
        Map<PackageParser.Package, ForeignCandidate> prevForeign = sForeignBeforeScope.get();
        sForeignBeforeScope.set(new java.util.IdentityHashMap<>());
        try {
            List<PackageParser.Package> pkgs = candidatePackages(intent, route);
            if (pkgs.isEmpty()) return null;
            List<ResolveInfo> out = new ArrayList<>();
            for (PackageParser.Package pkg : pkgs) {
                for (PackageParser.Service s : pkg.services) {
                    collectComponentMatch(out, s.intents, null, s, null, intent, resolvedType, flags, route);
                }
            }
            if (route.d2()) {
                out.sort((a, b) -> {
                    if (a.priority != b.priority) return Integer.compare(b.priority, a.priority);
                    if (a.isDefault != b.isDefault) return a.isDefault ? -1 : 1;
                    if (a.match != b.match) return Integer.compare(b.match, a.match);
                    boolean sa = a.serviceInfo != null && a.serviceInfo.applicationInfo != null
                            && (a.serviceInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    boolean sb = b.serviceInfo != null && b.serviceInfo.applicationInfo != null
                            && (b.serviceInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    if (sa != sb) return sa ? -1 : 1;
                    String pa = a.serviceInfo != null && a.serviceInfo.packageName != null ? a.serviceInfo.packageName : "";
                    String pb = b.serviceInfo != null && b.serviceInfo.packageName != null ? b.serviceInfo.packageName : "";
                    return pa.compareTo(pb);
                });
            }
            return out;
        } finally {
            if (prevForeign == null) {
                sForeignBeforeScope.remove();
            } else {
                sForeignBeforeScope.set(prevForeign);
            }
        }
    }

    public static List<ResolveInfo> queryProviders(Intent intent, String resolvedType, long flags) {
        return queryProviders(intent, resolvedType, flags, PackageManagerAdapter.packageReadRoute());
    }

    static List<ResolveInfo> queryProviders(Intent intent, String resolvedType, long flags,
            PackageManagerAdapter.PackageReadRoute route) {
        Map<PackageParser.Package, ForeignCandidate> prevForeign = sForeignBeforeScope.get();
        sForeignBeforeScope.set(new java.util.IdentityHashMap<>());
        try {
            List<PackageParser.Package> pkgs = candidatePackages(intent, route);
            if (pkgs.isEmpty()) return null;
            List<ResolveInfo> out = new ArrayList<>();
            for (PackageParser.Package pkg : pkgs) {
                for (PackageParser.Provider p : pkg.providers) {
                    collectComponentMatch(out, p.intents, null, null, p, intent, resolvedType, flags, route);
                }
            }
            if (route.d2()) {
                out.sort((a, b) -> {
                    if (a.priority != b.priority) return Integer.compare(b.priority, a.priority);
                    if (a.isDefault != b.isDefault) return a.isDefault ? -1 : 1;
                    if (a.match != b.match) return Integer.compare(b.match, a.match);
                    boolean sa = a.providerInfo != null && a.providerInfo.applicationInfo != null
                            && (a.providerInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    boolean sb = b.providerInfo != null && b.providerInfo.applicationInfo != null
                            && (b.providerInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    if (sa != sb) return sa ? -1 : 1;
                    String pa = a.providerInfo != null && a.providerInfo.packageName != null ? a.providerInfo.packageName : "";
                    String pb = b.providerInfo != null && b.providerInfo.packageName != null ? b.providerInfo.packageName : "";
                    return pa.compareTo(pb);
                });
            }
            return out;
        } finally {
            if (prevForeign == null) {
                sForeignBeforeScope.remove();
            } else {
                sForeignBeforeScope.set(prevForeign);
            }
        }
    }

    private static <II extends IntentFilter> void collectComponentMatch(
            List<ResolveInfo> out, List<II> filters,
            PackageParser.Activity act,      // activity OR receiver
            PackageParser.Service svc,
            PackageParser.Provider prov,
            Intent intent, String resolvedType, long flags,
            PackageManagerAdapter.PackageReadRoute route) {
        // A disabled component is no result: AOSP's intent resolvers drop it in
        // newResult / allowFilterResult (isEnabledAndMatches), and an explicit
        // component goes through get*Info, which returns null for it.
        android.content.pm.ComponentInfo ci = act != null ? act.info : (svc != null ? svc.info : prov.info);
        if (ci != null && !enabledFor(ci, flags)) return;
        // Explicit component intents match the component directly, filters or not.
        if (intent.getComponent() != null) {
            String cls = intent.getComponent().getClassName();
            String name = act != null ? act.className
                    : (svc != null ? svc.className : prov.className);
            if (name != null && name.equals(cls)) {
                ResolveInfo ri = buildResolveInfo(act, svc, prov, null, 0, flags, route);
                if (ri != null) out.add(ri);
            }
            return;
        }
        if (filters == null) return;
        for (II f : filters) {
            int match = matchFilter(f, intent, resolvedType);
            if (match >= 0) {
                ResolveInfo ri = buildResolveInfo(act, svc, prov, f, match, flags, route);
                if (ri != null) out.add(ri);
                break;  // one ResolveInfo per component (AOSP semantics)
            }
        }
    }

    /**
     * ResolveInfo assembly mirrors PMS (ComputerEngine.createResolveInfo): the
     * embedded ComponentInfo comes from generate*Info; only the match bookkeeping
     * (filter/match/priority) is set here.
     *
     * R-ADP-055: the info is generated with the caller's flags, padded by
     * adjustFlags exactly as get*Info, because AOSP generates it with them too
     * (ComponentResolver.*Resolver.newResult -> PackageInfoUtils.generate*Info(
     * ..., customFlags, ...)).  GET_META_DATA then fills metaData
     * (RegisteredServicesCache: AccountAuthenticatorCache, SyncAdaptersCache;
     * SDKs that discover components by query + meta-data).  Flags without an
     * info bit still return the shared parsed object (PackageParser.copyNeeded),
     * so a copy is made only when one is asked for.  null when the info cannot
     * be generated for these flags (no ApplicationInfo), as newResult answers
     * null: the component is then no result.
     */
    private static ResolveInfo buildResolveInfo(
            PackageParser.Activity act,
            PackageParser.Service svc,
            PackageParser.Provider prov,
            IntentFilter filter, int match, long flags,
            PackageManagerAdapter.PackageReadRoute route) {
        int f = adjustFlags((int) flags);
        ResolveInfo ri = new ResolveInfo();
        android.content.pm.ComponentInfo ci;
        if (act != null) {
            ci = ri.activityInfo = PackageParser.generateActivityInfo(
                    act, f, FrameworkPackageUserState.DEFAULT, 0);
        } else if (svc != null) {
            ci = ri.serviceInfo = PackageParser.generateServiceInfo(
                    svc, f, FrameworkPackageUserState.DEFAULT, 0);
        } else {
            ci = ri.providerInfo = PackageParser.generateProviderInfo(
                    prov, f, FrameworkPackageUserState.DEFAULT, 0);
        }
        if (ci == null || ci.applicationInfo == null) return null;
        PackageParser.Package owner = act != null ? act.owner : (svc != null ? svc.owner : prov.owner);
        boolean foreignCore = GmsPackageQueries.foreignCoreCandidate(ci.packageName, route);
        Map<PackageParser.Package, ForeignCandidate> scope = sForeignBeforeScope.get();
        ForeignCandidate fc = (foreignCore && scope != null) ? scope.get(owner) : null;
        BmsMinimalPackageRecord foreignBefore = fc != null ? fc.record() : null;
        if (foreignCore && (foreignBefore == null || foreignBefore.status() != BmsMinimalPackageRecord.Status.PRESENT)) {
            return null;
        }
        if (foreignCore || route.d2() || route.visibility()) {
            if (act != null) ci = ri.activityInfo = new ActivityInfo((ActivityInfo) ci);
            else if (svc != null) ci = ri.serviceInfo = new ServiceInfo((ServiceInfo) ci);
            else ci = ri.providerInfo = new ProviderInfo((ProviderInfo) ci);
            ci.applicationInfo = new ApplicationInfo(ci.applicationInfo);
        }
        try {
            normalize(ci, route);
            if (route.d2() && (flags & PackageManager.MATCH_SYSTEM_ONLY) != 0
                    && (ci.applicationInfo == null
                        || (ci.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) == 0)) {
                return null;
            }
            if (foreignCore) {
                foreignBefore.requireSame(GmsPackageQueries.admittedForeignRecord(ci.packageName, route));
            }
        } catch (IsolatedSplitsFailure e) {
            // #131 part B: this component's isolatedSplits package cannot be
            // wired; drop it from the query (as get*Info answers null for it)
            // and keep the other matches.
            AdapterLog.e(TAG, "[RESOLVE] dropped " + ci.packageName + "/" + ci.name
                    + " from an intent query: " + e.getMessage());
            return null;
        } catch (SecurityException | IllegalStateException unverified) {
            if (foreignCore) return null;
            throw unverified;
        }
        if (foreignCore) {
            if (!foreignSplitSnapshotCurrent(fc)) return null;
        } else {
            if (owner.splitNames != null && !currentSplitSnapshot(owner)) return null;
        }
        ri.filter = filter;
        ri.match = match;
        if (filter != null) {
            ri.priority = filter.getPriority();
            if (route.d2()) {
                ri.isDefault = filter.hasCategory(Intent.CATEGORY_DEFAULT);
            }
        }
        return ri;
    }
}
