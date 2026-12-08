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
import android.content.pm.parsing.result.ParseTypeImpl;
import android.content.pm.pkg.FrameworkPackageUserState;
import android.net.Uri;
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
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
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
    /** Cross-UID lookup cache populated via kernel el2 stat fallback. */
    private static final ConcurrentHashMap<Integer, String> sUidToPkgCache =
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
    static void invalidate(String pkgName) {
        synchronized (sParsePublicationLock) {
            if (pkgName == null || pkgName.isEmpty()) {
                sParseEpoch++;
                sParsePathEpochs.clear();
                int n = sApkPathByPkg.size() + sParsed.size() + sDevicePaths.size();
                sApkPathByPkg.clear();
                sParsed.clear();
                sParseFailed.clear();
                sApkClusters.clear();
                sKnownClusters.clear();
                sDevicePaths.clear();
                invalidateIsolatedSplits(null);
                synchronized (sCertsFailed) {
                    sCertsFailed.clear();
                }
                AdapterLog.i(TAG, "[RESOLVE] invalidated all (" + n + " entries)");
                return;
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
                AdapterLog.i(TAG, "[RESOLVE] invalidated " + pkgName + " (apk=" + apk
                        + " parsed=" + parsed + " devicePaths=" + (dp != null) + ")");
            }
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
        if (PLATFORM_PACKAGE.equals(pkgName)) return platformApk();
        String cached = sApkPathByPkg.get(pkgName);
        if (cached != null) return cached;

        String path = adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName);
        if (path == null) {
            String json = PackageManagerAdapter.ohApplicationInfoJson(pkgName);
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
        if (path == null && adapter.core.GmsD2Feature.enabled()) {
            PackageManagerAdapter.D2Installation installed =
                    PackageManagerAdapter.d2DiscoverInstallation(pkgName);
            if (installed != null) path = resolveBaseApkPath(installed.codePath(), pkgName);
        }
        if (path != null && new File(path).isFile()) {
            sApkPathByPkg.put(pkgName, path);
            return path;
        }
        return null;
    }

    /** True when this package is described by an APK we can parse. */
    public static boolean canResolve(String pkgName) {
        return locateApk(pkgName) != null;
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
        String pkg = targetPackage(intent);
        return pkg != null && canResolve(pkg);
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
            AdapterLog.i(TAG, "resolveBaseApkPath: " + apkCount + " APKs under " + codePath
                    + " for " + packageName + "; base.apk is the base, split_*.apk are its splits (#131)");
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
            return PackageManagerAdapter.queryFeature(feature);
        }
    };

    /** Read and verify an APK from the current BMS install generation, without resolver caches. */
    public static PackageParser.Package d2ReadInstalledManifest(PackageManagerAdapter.D2Installation installed) {
        return d2ReadManifest(installed.bundle(), installed.codePath(), installed.version(), true);
    }

    public static PackageParser.Package d2ReadPermissionManifest(
            PackageManagerAdapter.D2PermissionPackage installed, boolean verifySigning) {
        return d2ReadManifest(installed.bundle(), installed.path(), installed.version(), verifySigning);
    }

    /** The legacy parser verifies splits but drops modern signature scheme metadata. */
    public static SigningDetails d2VerifiedSigningDetails(PackageParser.Package apk) {
        try {
            var input = ParseTypeImpl.forDefaultParsing();
            int minimum = ApkSignatureVerifier
                    .getMinimumSignatureSchemeVersionForTargetSdk(apk.applicationInfo.targetSdkVersion);
            if (apk.applicationInfo.isStaticSharedLibrary()) {
                minimum = SigningDetails.SignatureSchemeVersion.SIGNING_BLOCK_V2;
            }
            var checked = ApkSignatureVerifier.verify(input, apk.baseCodePath, minimum);
            if (!checked.isSuccess()) return null;
            var details = checked.getResult();
            return Signature.areExactMatch(details, apk.mSigningDetails.signatures) ? details : null;
        } catch (RuntimeException | LinkageError failure) {
            return null;
        }
    }

    private static PackageParser.Package d2ReadManifest(String bundle, String path, long version,
            boolean verifySigning) {
        return readManifest(bundle, path, version, verifySigning, false);
    }

    private static PackageParser.Package readManifest(String bundle, String path, long version,
            boolean verifySigning, boolean fullVersion) {
        try {
            File code = new File(path);
            if (!code.isAbsolute() || !code.toPath().normalize().equals(code.toPath())) return null;
            PackageParser parser = new PackageParser();
            parser.setCallback(sCallback);
            PackageParser.Package parsed = parser.parsePackage(code, 0, false);
            long parsedVersion = fullVersion ? parsed.getLongVersionCode()
                    : Integer.toUnsignedLong(parsed.mVersionCode);
            if (!bundle.equals(parsed.packageName) || version != parsedVersion) return null;
            if (verifySigning) PackageParser.collectCertificates(parsed, false);
            return parsed;
        } catch (PackageParser.PackageParserException | RuntimeException failure) {
            return null;
        }
    }

    private record ApkMemberStamp(String name, Object key, long size, FileTime modified,
            FileTime created) {}

    private static List<ApkMemberStamp> apkClusterStamp(File base) throws IOException {
        File[] files = base.getParentFile().listFiles((dir, name) -> name.endsWith(".apk"));
        if (files == null) throw new IOException("Cannot read APK directory: " + base.getParent());
        Arrays.sort(files);
        List<ApkMemberStamp> stamps = new ArrayList<>(files.length);
        for (File file : files) {
            BasicFileAttributes attrs = Files.readAttributes(file.toPath(), BasicFileAttributes.class);
            if (!attrs.isRegularFile() || !Files.isReadable(file.toPath())) {
                throw new IOException("Unreadable APK: " + file);
            }
            stamps.add(new ApkMemberStamp(file.getName(), attrs.fileKey(), attrs.size(),
                    attrs.lastModifiedTime(), attrs.creationTime()));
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
        if (ai != null && apk != null && apk.startsWith("/system/")) {
            ai.flags |= ApplicationInfo.FLAG_SYSTEM;
        }
    }

    /**
     * The legacy parse of a package's APK.  Never framework-res: PackageParser rejects its permission definitions
     * (PlatformPackage), so "android" is answered by PlatformPackage and has no PackageParser.Package -- its
     * components are not offered to component / intent queries.
     */
    private static PackageParser.Package getParsedPackage(String pkgName) {
        if (adapter.core.GmsM403Flags.visibility()
                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) != null)
            return preinstalledPackage(pkgName);
        String apk = locateApk(pkgName);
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

    /** Invalidate auxiliary RC-50/RC-65 caches alongside {@link #invalidate(String)}. */
    static void invalidateAuxiliary(String pkgName) {
        if (pkgName == null || pkgName.isEmpty()) {
            sUidToPkgCache.clear();
            sNativeServices.clear();
            return;
        }
        sNativeServices.remove(pkgName);
        sUidToPkgCache.values().removeIf(pkgName::equals);
    }

    /**
     * RC-50: Fast zero-IPC discovery of every installed Android package on device.
     * Checks /data/app/el1/bundle/public/<pkg>/android directly with local stat()
     * so we NEVER burn 100+ OH BMS IPCs probing OH-native system bundles.
     */
    public static List<String> listInstalledPackageNames() {
        java.util.LinkedHashSet<String> names = new java.util.LinkedHashSet<>();
        try {
            String self = android.app.ActivityThread.currentPackageName();
            if (self != null && !self.isEmpty() && canResolve(self)) {
                names.add(self);
            }
        } catch (Throwable ignored) {}
        if (canResolve(PLATFORM_PACKAGE)) {
            names.add(PLATFORM_PACKAGE);
        }
        if (canResolve(adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE)) {
            names.add(adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE);
        }
        try {
            java.io.File pubDir = new java.io.File("/data/app/el1/bundle/public");
            java.io.File[] dirs = pubDir.listFiles();
            if (dirs != null) {
                for (java.io.File d : dirs) {
                    if (!d.isDirectory()) continue;
                    String pkg = d.getName();
                    if (names.contains(pkg)) continue;
                    String cached = sApkPathByPkg.get(pkg);
                    if (cached != null) {
                        names.add(pkg);
                        continue;
                    }
                    java.io.File androidDir = new java.io.File(d, "android");
                    if (!androidDir.isDirectory()) continue;
                    String apk = resolveBaseApkPath(androidDir.getAbsolutePath(), pkg);
                    if (apk != null && new java.io.File(apk).isFile()) {
                        sApkPathByPkg.put(pkg, apk);
                        names.add(pkg);
                    }
                }
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "listInstalledPackageNames scan note: " + t);
        }
        for (String keyPkg : new String[] { "com.google.android.gms", "com.android.vending" }) {
            if (!names.contains(keyPkg) && canResolve(keyPkg)) {
                names.add(keyPkg);
            }
        }
        return new ArrayList<>(names);
    }

    private static volatile java.util.Set<String> sCachedSelfQueriesPkgs;
    private static volatile String sCachedSelfQueriesOwner;

    private static java.util.Set<String> readQueriesPackages(String selfPkg) {
        if (selfPkg == null || selfPkg.isEmpty()) return java.util.Collections.emptySet();
        if (selfPkg.equals(sCachedSelfQueriesOwner) && sCachedSelfQueriesPkgs != null) {
            return sCachedSelfQueriesPkgs;
        }
        java.util.LinkedHashSet<String> out = new java.util.LinkedHashSet<>();
        String apkPath = locateApk(selfPkg);
        if (apkPath != null && !FRAMEWORK_RES.equals(apkPath)) {
            try {
                final android.content.res.ApkAssets assets = android.content.res.ApkAssets.loadFromPath(apkPath);
                try (android.content.res.XmlResourceParser p = assets.openXml("AndroidManifest.xml")) {
                    boolean inQueries = false;
                    for (int t = p.next(); t != org.xmlpull.v1.XmlPullParser.END_DOCUMENT; t = p.next()) {
                        if (t == org.xmlpull.v1.XmlPullParser.START_TAG) {
                            if (p.getDepth() == 2 && "queries".equals(p.getName())) {
                                inQueries = true;
                            } else if (inQueries && p.getDepth() == 3 && "package".equals(p.getName())) {
                                String qPkg = p.getAttributeValue(
                                        "http://schemas.android.com/apk/res/android", "name");
                                if (qPkg != null && !qPkg.isEmpty()) out.add(qPkg);
                            }
                        } else if (t == org.xmlpull.v1.XmlPullParser.END_TAG
                                && p.getDepth() == 2 && "queries".equals(p.getName())) {
                            inQueries = false;
                        }
                    }
                } finally {
                    assets.close();
                }
            } catch (Throwable ignored) {}
        }
        java.util.Set<String> unmod = java.util.Collections.unmodifiableSet(out);
        sCachedSelfQueriesPkgs = unmod;
        sCachedSelfQueriesOwner = selfPkg;
        return unmod;
    }

    /**
     * RC-50 (AOSP API 30+ package visibility + startup perf):
     * Return installed packages visible to the calling process without forcing
     * synchronous PackageParser parses of unrelated giant third-party APKs.
     */
    public static List<String> visibleInstalledPackageNames() {
        String self = null;
        try {
            self = android.app.ActivityThread.currentPackageName();
        } catch (Throwable ignored) {}
        if (self == null || self.isEmpty()
                || PLATFORM_PACKAGE.equals(self)
                || "com.google.android.gms".equals(self)
                || "com.android.vending".equals(self)
                || "com.google.android.gsf".equals(self)) {
            return listInstalledPackageNames();
        }
        PackageParser.Package selfParsed = getParsedPackage(self);
        boolean seeAll = false;
        if (selfParsed != null) {
            if (selfParsed.applicationInfo != null
                    && (selfParsed.applicationInfo.targetSdkVersion < 30
                        || (selfParsed.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0)) {
                seeAll = true;
            } else if (selfParsed.requestedPermissions != null
                    && selfParsed.requestedPermissions.contains("android.permission.QUERY_ALL_PACKAGES")) {
                seeAll = true;
            }
        }
        if (seeAll) {
            return listInstalledPackageNames();
        }
        java.util.LinkedHashSet<String> visible = new java.util.LinkedHashSet<>();
        if (canResolve(self)) visible.add(self);
        for (String core : new String[] {
                PLATFORM_PACKAGE,
                adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE,
                "com.google.android.gms",
                "com.android.vending",
                "com.google.android.gsf" }) {
            if (canResolve(core)) visible.add(core);
        }
        for (String qPkg : readQueriesPackages(self)) {
            if (!visible.contains(qPkg) && canResolve(qPkg)) {
                visible.add(qPkg);
            }
        }
        return new ArrayList<>(visible);
    }

    /**
     * Parsed packages for implicit lookups (intent filters, content authorities): framework-res is left out.  Its
     * components run in system_server, never in an app process.  Since B2 framework-res never reaches the legacy
     * parse at all (getParsedPackage; PlatformPackage answers "android"), so the filter is defensive only.
     */
    private static List<PackageParser.Package> implicitCandidates() {
        List<PackageParser.Package> out = new ArrayList<>();
        String webviewPath = adapter.core.GmsM403Flags.visibility()
                ? adapter.webview.PreinstalledApkInfoBuilder.WEBVIEW_APK_PATH : null;
        Set<String> paths = new HashSet<>(sKnownClusters);
        paths.addAll(sParsed.keySet());
        for (String path : paths) {
            if (FRAMEWORK_RES.equals(path) || path.equals(webviewPath)) continue;
            PackageParser.Package current = parseApk(path, true);
            if (current != null) out.add(current);
        }
        if (webviewPath != null && sVerifiedPreinstalled != null) {
            PackageParser.Package webview = preinstalledPackage(adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE);
            if (webview != null) out.add(webview);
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
        if (PLATFORM_PACKAGE.equals(pkgName)) return PlatformPackage.signing();
        PackageParser.Package pkg = getParsedPackage(pkgName);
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
        if (uid < 0) return null;
        for (java.util.Map.Entry<String, DevicePaths> e : sDevicePaths.entrySet()) {
            if (e.getValue() != null && e.getValue().uid == uid) {
                String k = e.getKey();
                if (uid < 20000000 || new File("/data/app/el1/bundle/public/" + k).isDirectory()) {
                    return k;
                }
            }
        }
        String cached = sUidToPkgCache.get(uid);
        if (cached != null) {
            if (uid < 20000000 || new File("/data/app/el1/bundle/public/" + cached).isDirectory()) {
                return cached;
            }
            sUidToPkgCache.remove(uid, cached);
        }
        if (uid >= 20000000) {
            try {
                File pubDir = new File("/data/app/el1/bundle/public");
                File[] dirs = pubDir.listFiles();
                if (dirs != null) {
                    for (File d : dirs) {
                        if (!d.isDirectory()) continue;
                        String name = d.getName();
                        try {
                            android.system.StructStat st = android.system.Os.stat(
                                    "/data/app/el2/100/base/" + name);
                            if (st != null && st.st_uid >= 20000000) {
                                sUidToPkgCache.put(st.st_uid, name);
                                if (st.st_uid == uid) return name;
                            }
                        } catch (Throwable ignored) {}
                    }
                }
            } catch (Throwable ignored) {}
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
    private static String deriveAbiFromApk(String apkDir, String apkPath) {
        final String[] abis = android.os.Build.SUPPORTED_ABIS;
        for (String abi : abis) {
            if (new File(apkDir + "/lib/" + abi).isDirectory()) return abi;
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
        for (String abi : abis) {
            if (inApk.contains(abi)) return abi;
        }
        if (!inApk.isEmpty()) {
            // The installer refuses such an APK (INSTALL_FAILED_NO_MATCHING_ABIS);
            // one installed before that check cannot load its libs here.
            AdapterLog.w(TAG, "deriveAbiFromApk(" + apkPath + "): native code only for "
                    + inApk + ", device supports " + java.util.Arrays.toString(abis));
        }
        return null;
    }

    private static DevicePaths devicePathsFor(String pkgName, String apkPath,
            PackageParser.Package pkg) {
        final String key = cachePath(apkPath);
        final long epoch, pathEpoch;
        final List<ApkMemberStamp> cluster;
        synchronized (sParsePublicationLock) {
            DevicePaths cached = sDevicePaths.get(pkgName);
            if (cached != null) return cached;
            epoch = sParseEpoch;
            pathEpoch = sParsePathEpochs.getOrDefault(key, 0L);
            cluster = sApkClusters.get(key);
        }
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
        String json = preinstalled ? null : PackageManagerAdapter.ohApplicationInfoJson(pkgName);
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
        if (!preinstalled && d.uid < 0 && adapter.core.GmsD2Feature.enabled()) {
            PackageManagerAdapter.D2Installation installed =
                    PackageManagerAdapter.d2DiscoverInstallation(pkgName);
            if (installed != null && apkPath.equals(resolveBaseApkPath(installed.codePath(), pkgName))) {
                d.uid = installed.uid();
            }
        }
        if (!preinstalled && d.uid < 0) {
            // Authoritative kernel fallback when OH BMS denies cross-package GetApplicationInfo
            // or lags on a freshly installed bundle.
            try {
                android.system.StructStat st = android.system.Os.stat(
                        "/data/app/el2/100/base/" + pkgName);
                if (st != null && st.st_uid >= 20000000) {
                    d.uid = st.st_uid;
                }
            } catch (Throwable ignored) {}
        }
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
        findSplitsBesideBase(apkPath, d);
        synchronized (sParsePublicationLock) {
            if (epoch != sParseEpoch || pathEpoch != sParsePathEpochs.getOrDefault(key, 0L)
                    || cluster != sApkClusters.get(key) || pkg != sParsed.get(key)) {
                throw new IsolatedSplitsFailure("APK changed while reading device paths");
            }
            sDevicePaths.put(pkgName, d);
        }
        AdapterLog.i(TAG, "[RESOLVE] device paths " + pkgName + ": uid=" + d.uid
                + " dataDir=" + d.dataDir + " nativeLibraryDir=" + d.nativeLibraryDir
                + " abi=" + d.primaryCpuAbi + " (" + abiSource + ")"
                + " splits=" + (d.splitNames == null ? "[]" : java.util.Arrays.toString(d.splitNames)));
        return d;
    }

    private static void applyDevicePaths(ApplicationInfo ai) {
        if (ai == null || ai.packageName == null) return;
        String apk = locateApk(ai.packageName);
        if (apk == null) return;
        if (applyPlatformPaths(ai, apk)) return;
        DevicePaths d = devicePathsFor(ai.packageName, apk, sParsed.get(cachePath(apk)));
        if (d.uid >= 0) ai.uid = d.uid;
        PackageDataDirs dirs = PackageDataDirs.resolve(d.dataDir,
                adapter.core.GmsD2Feature.enabled());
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
                if (!applyIsolatedSplits(ai) && ai.splitSourceDirs == null) {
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
    private static boolean applyIsolatedSplits(ApplicationInfo ai) {
        if ((ai.privateFlags & ApplicationInfo.PRIVATE_FLAG_ISOLATED_SPLIT_LOADING) == 0) return false;
        final String dir = ai.sourceDir == null ? null : new File(ai.sourceDir).getParent();
        final IsolatedSplits s = dir == null ? IsolatedSplits.failed("no install dir") : isolatedSplitsFor(dir);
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
        Set<String> required = new HashSet<>();
        Set<String> provided = new HashSet<>();
        if (lite.getBaseRequiredSplitTypes() != null) required.addAll(lite.getBaseRequiredSplitTypes());
        if (base.getResult().getSplitTypes() != null) provided.addAll(base.getResult().getSplitTypes());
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

    /** AOSP 17 ServiceInfo.FLAG_NATIVE_SERVICE (android:nativeService="true", attr 0x010106ae). */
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
    private static void normalize(android.content.pm.ComponentInfo ci) {
        if (ci == null) return;
        applyDevicePaths(ci.applicationInfo);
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

    private static void normalize(PackageInfo pi) {
        if (pi == null) return;
        applyDevicePaths(pi.applicationInfo);
        // #131: PackageInfo.splitNames mirrors the application's (PMS fills
        // both); revision codes default to 0 as for a split without one.
        if (pi.splitNames == null && pi.applicationInfo != null && pi.applicationInfo.splitNames != null) {
            pi.splitNames = pi.applicationInfo.splitNames.clone();
            pi.splitRevisionCodes = new int[pi.splitNames.length];
        }
        if (pi.activities != null) for (ActivityInfo c : pi.activities) normalize(c);
        if (pi.receivers != null) for (ActivityInfo c : pi.receivers) normalize(c);
        if (pi.services != null) for (ServiceInfo c : pi.services) normalize(c);
        if (pi.providers != null) for (ProviderInfo c : pi.providers) normalize(c);
    }

    // ------------------------------------------------------------------
    // Whole-package + application query faces
    // ------------------------------------------------------------------

    public static PackageInfo getPackageInfo(String pkgName, int flags) {
        if (PLATFORM_PACKAGE.equals(pkgName)) return PlatformPackage.packageInfo(flags & 0xffffffffL);
        PackageParser.Package pkg = getParsedPackage(pkgName);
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
            normalize(pi);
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
        if (PLATFORM_PACKAGE.equals(pkgName)) return PlatformPackage.applicationInfo(flags & 0xffffffffL);
        PackageParser.Package pkg = getParsedPackage(pkgName);
        if (pkg == null) return null;
        try {
            ApplicationInfo ai = PackageParser.generateApplicationInfo(pkg,
                    adjustFlags(flags), FrameworkPackageUserState.DEFAULT, 0);
            applyDevicePaths(ai);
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

    public static ActivityInfo getActivityInfo(ComponentName cn, int flags) {
        if (cn == null) return null;
        PackageParser.Package pkg = getParsedPackage(cn.getPackageName());
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            String cls = cn.getClassName();
            for (PackageParser.Activity a : pkg.activities) {
                if (cls.equals(a.className)) {
                    ActivityInfo ai = PackageParser.generateActivityInfo(a, f,
                            FrameworkPackageUserState.DEFAULT, 0);
                    normalize(ai);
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
        if (cn == null) return null;
        PackageParser.Package pkg = getParsedPackage(cn.getPackageName());
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            String cls = cn.getClassName();
            for (PackageParser.Activity r : pkg.receivers) {
                if (cls.equals(r.className)) {
                    ActivityInfo ai = PackageParser.generateActivityInfo(r, f,
                            FrameworkPackageUserState.DEFAULT, 0);
                    normalize(ai);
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
        if (cn == null) return null;
        PackageParser.Package pkg = getParsedPackage(cn.getPackageName());
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            String cls = cn.getClassName();
            for (PackageParser.Service s : pkg.services) {
                if (cls.equals(s.className)) {
                    ServiceInfo si = PackageParser.generateServiceInfo(s, f,
                            FrameworkPackageUserState.DEFAULT, 0);
                    normalize(si);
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
        if (cn == null) return null;
        PackageParser.Package pkg = getParsedPackage(cn.getPackageName());
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            String cls = cn.getClassName();
            for (PackageParser.Provider p : pkg.providers) {
                if (cls.equals(p.className)) {
                    ProviderInfo pi = PackageParser.generateProviderInfo(p, f,
                            FrameworkPackageUserState.DEFAULT, 0);
                    normalize(pi);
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
        if (authority == null) return null;
        try {
            int f = adjustFlags(flags);
            for (PackageParser.Package pkg : implicitCandidates()) {
                for (PackageParser.Provider p : pkg.providers) {
                    String auth = p.info != null ? p.info.authority : null;
                    if (auth == null) continue;
                    for (String seg : auth.split(";")) {
                        if (authority.equals(seg)) {
                            ProviderInfo pi = PackageParser.generateProviderInfo(p, f,
                                    FrameworkPackageUserState.DEFAULT, 0);
                            normalize(pi);
                            if (pi != null && pkg.splitNames != null && !currentSplitSnapshot(pkg)) return null;
                            return enabledFor(pi, flags) ? pi : null;
                        }
                    }
                }
            }
            return null;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "resolveContentProvider(" + authority + ") failed: " + t);
            return null;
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
        PackageParser.Package pkg = getParsedPackage(pkgName);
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
                        normalize(pi);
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
        BmsInstallationIdentity identity = adapter.core.GmsM403Runtime.principal();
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
        ProviderInfo provider = declaredProvider(pkg, authority);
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

    private static ProviderInfo declaredProvider(PackageParser.Package pkg, String authority) {
        int flags = adjustFlags(PackageManager.MATCH_DISABLED_COMPONENTS);
        for (PackageParser.Provider declaration : pkg.providers) {
            String names = declaration.info == null ? null : declaration.info.authority;
            if (names == null) continue;
            for (String name : names.split(";")) {
                if (!authority.equals(name.trim())) continue;
                ProviderInfo info = PackageParser.generateProviderInfo(declaration, flags,
                        FrameworkPackageUserState.DEFAULT, 0);
                if (info == null) throw new IllegalStateException("Own provider declaration unavailable");
                normalize(info);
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
        PackageParser.Package pkg = getParsedPackage(pkgName);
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
        return getProvidersForProcess(pkgName, null, flags);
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
        PackageParser.Package pkg = getParsedPackage(pkgName);
        if (pkg == null) return null;
        try {
            int f = adjustFlags(flags);
            List<ProviderInfo> out = new ArrayList<>();
            for (PackageParser.Provider p : pkg.providers) {
                ProviderInfo pi = PackageParser.generateProviderInfo(p, f,
                        FrameworkPackageUserState.DEFAULT, 0);
                if (pi == null) continue;
                normalize(pi);
                if (processName != null && !processName.equals(pi.processName)) continue;
                if (!enabledFor(pi, flags)) {
                    AdapterLog.i(TAG, "provider " + pi.name + " left out: disabled (android:enabled / setting)");
                    continue;
                }
                out.add(pi);
            }
            out.sort((p1, p2) -> Integer.compare(p2.initOrder, p1.initOrder));
            if (pkg.splitNames != null && !currentSplitSnapshot(pkg)) out.clear();
            return out;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "getProvidersForProcess(" + pkgName + ", " + processName + ") failed: " + t);
            return null;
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

    private static List<PackageParser.Package> candidatePackages(Intent intent) {
        List<PackageParser.Package> out = new ArrayList<>();
        String pkg = targetPackage(intent);
        if (pkg != null) {
            PackageParser.Package p = getParsedPackage(pkg);
            if (p != null) out.add(p);
            return out;
        }
        out.addAll(implicitCandidates());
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
        PackageParser.Package pkg = getParsedPackage(pkgName);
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

    /** null = no parsable package involved (caller uses the OH route); else the matches. */
    public static List<ResolveInfo> queryActivities(Intent intent, String resolvedType, long flags) {
        List<PackageParser.Package> pkgs = candidatePackages(intent);
        if (pkgs.isEmpty()) return null;
        List<ResolveInfo> out = new ArrayList<>();
        for (PackageParser.Package pkg : pkgs) {
            for (PackageParser.Activity a : pkg.activities) {
                collectComponentMatch(out, a.intents, a, null, null, intent, resolvedType, flags);
            }
        }
        return out;
    }

    public static List<ResolveInfo> queryReceivers(Intent intent, String resolvedType, long flags) {
        List<PackageParser.Package> pkgs = candidatePackages(intent);
        if (pkgs.isEmpty()) return null;
        List<ResolveInfo> out = new ArrayList<>();
        for (PackageParser.Package pkg : pkgs) {
            for (PackageParser.Activity r : pkg.receivers) {
                collectComponentMatch(out, r.intents, r, null, null, intent, resolvedType, flags);
            }
        }
        return out;
    }

    public static List<ResolveInfo> queryServices(Intent intent, String resolvedType, long flags) {
        List<PackageParser.Package> pkgs = candidatePackages(intent);
        if (pkgs.isEmpty()) return null;
        List<ResolveInfo> out = new ArrayList<>();
        for (PackageParser.Package pkg : pkgs) {
            for (PackageParser.Service s : pkg.services) {
                collectComponentMatch(out, s.intents, null, s, null, intent, resolvedType, flags);
            }
        }
        return out;
    }

    public static List<ResolveInfo> queryProviders(Intent intent, String resolvedType, long flags) {
        List<PackageParser.Package> pkgs = candidatePackages(intent);
        if (pkgs.isEmpty()) return null;
        List<ResolveInfo> out = new ArrayList<>();
        for (PackageParser.Package pkg : pkgs) {
            for (PackageParser.Provider p : pkg.providers) {
                collectComponentMatch(out, p.intents, null, null, p, intent, resolvedType, flags);
            }
        }
        return out;
    }

    private static <II extends IntentFilter> void collectComponentMatch(
            List<ResolveInfo> out, List<II> filters,
            PackageParser.Activity act,      // activity OR receiver
            PackageParser.Service svc,
            PackageParser.Provider prov,
            Intent intent, String resolvedType, long flags) {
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
                ResolveInfo ri = buildResolveInfo(act, svc, prov, null, 0, flags);
                if (ri != null) out.add(ri);
            }
            return;
        }
        if (filters == null) return;
        for (II f : filters) {
            int match = matchFilter(f, intent, resolvedType);
            if (match >= 0) {
                ResolveInfo ri = buildResolveInfo(act, svc, prov, f, match, flags);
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
            IntentFilter filter, int match, long flags) {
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
        try {
            normalize(ci);
        } catch (IsolatedSplitsFailure e) {
            // #131 part B: this component's isolatedSplits package cannot be
            // wired; drop it from the query (as get*Info answers null for it)
            // and keep the other matches.
            AdapterLog.e(TAG, "[RESOLVE] dropped " + ci.packageName + "/" + ci.name
                    + " from an intent query: " + e.getMessage());
            return null;
        }
        PackageParser.Package owner = act != null ? act.owner : (svc != null ? svc.owner : prov.owner);
        if (owner.splitNames != null && !currentSplitSnapshot(owner)) return null;
        ri.filter = filter;
        ri.match = match;
        if (filter != null) {
            ri.priority = filter.getPriority();
        }
        return ri;
    }
}
