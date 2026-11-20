package adapter.packagemanager;

import android.content.pm.ApplicationInfo;
import android.content.pm.ComponentInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.PackageParser;
import android.content.pm.pkg.FrameworkPackageUserState;
import android.content.res.AssetManager;
import android.os.Parcel;
import android.os.Process;
import java.io.File;
import java.util.HashSet;
import java.util.Set;

/** Parsed original APK state for an explicitly configured source-runtime process. */
public final class SourcePackageRegistry {
    private static PackageParser.Package parsed;
    private static ApplicationInfo location;
    private static boolean certificatesCollected;

    private SourcePackageRegistry() {}

    public static synchronized ApplicationInfo register(ApplicationInfo runtime)
            throws PackageParser.PackageParserException {
        if (parsed != null) throw new IllegalStateException("Source package already registered");
        if (runtime.uid != Process.myUid()) throw new SecurityException("Source package UID differs");
        PackageParser parser = new PackageParser();
        PackageParser.Package candidate = parser.parsePackage(new File(runtime.sourceDir), 0);
        if (!runtime.packageName.equals(candidate.packageName)) {
            throw new SecurityException("Original APK package differs from launch request");
        }
        parseSplits(parser, candidate, runtime);
        location = new ApplicationInfo(runtime);
        parsed = candidate;
        applyLocation(parsed.applicationInfo);
        ApplicationInfo result = packageInfo(runtime.packageName, PackageManager.GET_META_DATA).applicationInfo;
        System.err.println("[SOURCE-PACKAGE] parsed " + result.packageName + " uid=" + result.uid
                + " version=" + parsed.mVersionCode + " targetSdk=" + result.targetSdkVersion
                + " nativeLibraryDir=" + result.nativeLibraryDir);
        return result;
    }

    /**
     * The split APKs' own manifests, parsed into the package as Android's cluster parse does: every
     * split in order, and each component a split declares takes that split's name, which gives its
     * activity the split's class loader and resources. Chrome declares ChromeTabbedActivity and 48
     * more activities in its "chrome" split (Brave 71 more). Parsed from the base APK alone, the
     * launch met that activity with no theme and no split, its context had none of the split's
     * resources, and SemanticColorUtils found its theme attribute unset. The splits are staged as
     * loose files, not in a package directory, so the parser's directory parse cannot find them; its
     * split parse is called for each one, with the split list the launch resolves (SplitApkResolver).
     */
    private static void parseSplits(PackageParser parser, PackageParser.Package pkg, ApplicationInfo runtime) {
        ApplicationInfo resolved = new ApplicationInfo(runtime);
        SplitApkResolver.populate(resolved);
        String[] names = resolved.splitNames;
        String[] paths = resolved.splitSourceDirs;
        if (names == null || paths == null || names.length == 0 || names.length != paths.length) return;
        int count = names.length;
        pkg.splitNames = names.clone();
        pkg.splitCodePaths = paths.clone();
        pkg.splitRevisionCodes = new int[count];
        pkg.splitFlags = new int[count];
        pkg.splitPrivateFlags = new int[count];
        // The package's ApplicationInfo names the same splits, as Android's cluster parse
        // (splitNames, splitDependencies) and package scan (splitSourceDirs and
        // splitPublicSourceDirs from the code paths) give it. Without them getPackageInfo answered
        // splitNames with no splitSourceDirs beside them. Play Core's asset-pack lookup reads
        // applicationInfo.splitSourceDirs at the index of the pack's name in splitNames, so a
        // racing game (com.longe.racehmt) died in GameActivity.onCreate with "Attempt to read
        // from null array" while looking up an asset in its install-time pack.
        pkg.applicationInfo.splitNames = names.clone();
        pkg.applicationInfo.splitSourceDirs = paths.clone();
        pkg.applicationInfo.splitPublicSourceDirs = paths.clone();
        pkg.applicationInfo.splitDependencies = resolved.splitDependencies;
        pkg.applicationInfo.splitClassLoaderNames = new String[count];
        java.lang.reflect.Method parseSplit;
        try {
            parseSplit = PackageParser.class.getDeclaredMethod("parseSplitApk", PackageParser.Package.class,
                    int.class, AssetManager.class, int.class);
            parseSplit.setAccessible(true);
        } catch (NoSuchMethodException e) {
            System.err.println("[WESTLAKE-PM] split manifests not parsed: " + e);
            return;
        }
        int before = componentCount(pkg);
        for (int i = 0; i < count; i++) {
            AssetManager assets = new AssetManager();
            try {
                if (assets.addAssetPath(paths[i]) == 0) {
                    System.err.println("[WESTLAKE-PM] split manifest unreadable: " + paths[i]);
                    continue;
                }
                parseSplit.invoke(parser, pkg, i, assets, 0);
            } catch (ReflectiveOperationException e) {
                Throwable cause = e.getCause() != null ? e.getCause() : e;
                System.err.println("[WESTLAKE-PM] split manifest " + names[i] + " not parsed: " + cause);
            } finally {
                assets.close();
            }
        }
        System.err.println("[WESTLAKE-PM] split manifests " + pkg.packageName + ": " + count + " splits, "
                + (componentCount(pkg) - before) + " components");
    }

    private static int componentCount(PackageParser.Package pkg) {
        return pkg.activities.size() + pkg.receivers.size() + pkg.services.size() + pkg.providers.size();
    }

    /** The registered package's <uses-library> names, required then optional. */
    public static synchronized java.util.List<String> usesLibraries() {
        java.util.ArrayList<String> names = new java.util.ArrayList<>();
        if (parsed != null) {
            if (parsed.usesLibraries != null) names.addAll(parsed.usesLibraries);
            if (parsed.usesOptionalLibraries != null) names.addAll(parsed.usesOptionalLibraries);
        }
        return names;
    }

    public static synchronized boolean contains(String packageName) {
        return parsed != null && parsed.packageName.equals(packageName);
    }

    /** The registered package's name, or null before the launch registers it. */
    public static synchronized String packageName() {
        return parsed != null ? parsed.packageName : null;
    }

    /** Whether the registered package declares a component (activity, alias, receiver, service, provider) by this class. */
    public static synchronized boolean hasComponent(String className) {
        if (parsed == null || className == null) return false;
        return declares(parsed.activities, className) || declares(parsed.receivers, className)
                || declares(parsed.services, className) || declares(parsed.providers, className);
    }

    /**
     * Whether a component is enabled as the package manager decides it: for the app's own, its run-time state
     * (setComponentEnabledSetting) over the manifest; for another app's, the manifest.
     */
    public static boolean isEnabled(android.content.pm.ComponentInfo info) {
        return ComponentStates.isEnabled(info);
    }

    private static boolean declares(java.util.List<? extends PackageParser.Component<?>> components, String className) {
        if (components == null) return false;
        for (PackageParser.Component<?> component : components) {
            if (className.equals(component.className)) return true;
        }
        return false;
    }

    /** The app's data directory, which also holds the guest packages' (GuestPackages). */
    public static synchronized String dataDir() {
        return location != null ? location.dataDir : null;
    }

    public static synchronized String packageForUid(int uid) {
        return parsed != null && uid == location.uid ? parsed.packageName : null;
    }

    private static void applyLocation(ApplicationInfo info) {
        info.uid = location.uid;
        info.sourceDir = location.sourceDir;
        info.publicSourceDir = location.publicSourceDir;
        info.scanSourceDir = location.sourceDir;
        info.scanPublicSourceDir = location.publicSourceDir;
        info.dataDir = location.dataDir;
        info.deviceProtectedDataDir = location.deviceProtectedDataDir;
        info.credentialProtectedDataDir = location.credentialProtectedDataDir;
        info.nativeLibraryDir = location.nativeLibraryDir;
        info.nativeLibraryRootDir = location.nativeLibraryDir;
        info.nativeLibraryRootRequiresIsa = false;
        info.primaryCpuAbi = "arm64-v8a";
        info.seInfo = "default";
        info.seInfoUser = "";
        // PackageParser leaves an application without android:process unnamed, and
        // PackageManagerService's fixProcessName names it after the package. Office's
        // ApplicationUtils.isPrimaryProcess compares getApplicationInfo(...).processName with
        // the running process's name and threw NullPointerException in Application.onCreate.
        if (info.processName == null) info.processName = info.packageName;
    }

    /**
     * PackageManagerService applies Direct Boot match defaults server-side before matching
     * components. ApplicationPackageManager deliberately does not -- it only warns through
     * onImplicitDirectBoot -- so a caller's flags arrive here with neither bit set. This
     * adapter is the server side. Without the defaults every component fails
     * PackageParser.isMatch (which requires one of the direct-boot bits), num stays 0, and
     * ArrayUtils.trimToSize returns null for size 0 -- nulling out services, activities,
     * receivers and providers wholesale. The source app runs with its credential-encrypted
     * storage mounted, which is the unlocked-user case: match aware and unaware alike.
     */
    private static long withDirectBootMatchDefaults(long flags) {
        if ((flags & (PackageManager.MATCH_DIRECT_BOOT_AWARE
                | PackageManager.MATCH_DIRECT_BOOT_UNAWARE)) != 0) {
            return flags;
        }
        return flags | PackageManager.MATCH_DIRECT_BOOT_AWARE
                | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
    }

    /** Diagnostic: metadata size on Firebase's discovery service, or -1 / -2 when absent. */
    /**
     * SigningDetails parcels its public keys as Serializable objects and reads them back with the
     * boot class loader. On Android they come from system_server, so their classes are the boot
     * Conscrypt's. Here the package manager runs in the app's process, where parsing a certificate
     * uses the first security provider, and Play services installs its own first: the copy below
     * then cannot find com.google.android.gms.org.conscrypt.OpenSSLRSAPublicKey, the throw reaches
     * Play services' crash handler, and that handler ends the process. Make the keys with the boot
     * provider, as system_server would. Without it, the keys are dropped: only
     * SigningInfo.getPublicKeys reads them, and the certificates themselves stay.
     */
    static void bootClassSigningKeys(PackageInfo value) {
        if (value.signingInfo == null) return;
        android.content.pm.SigningDetails details = value.signingInfo.getSigningDetails();
        android.content.pm.Signature[] signers = details.getSignatures();
        if (signers == null) return;
        android.util.ArraySet<java.security.PublicKey> keys = new android.util.ArraySet<>(signers.length);
        try {
            java.security.cert.CertificateFactory factory =
                    java.security.cert.CertificateFactory.getInstance("X.509", "AndroidOpenSSL");
            for (android.content.pm.Signature signer : signers) {
                keys.add(factory.generateCertificate(
                        new java.io.ByteArrayInputStream(signer.toByteArray())).getPublicKey());
            }
        } catch (java.security.GeneralSecurityException e) {
            System.err.println("[SOURCE-PKG] signing keys dropped: " + e);
            keys = null;
        }
        value.signingInfo = new android.content.pm.SigningInfo(new android.content.pm.SigningDetails(
                signers, details.getSignatureSchemeVersion(), keys,
                details.getPastSigningCertificates()));
    }

    private static int probeDiscoveryMeta(PackageInfo info) {
        if (info == null || info.services == null) return -2;
        for (android.content.pm.ServiceInfo s : info.services) {
            if (s != null && s.name != null && s.name.endsWith("ComponentDiscoveryService")) {
                return s.metaData == null ? -1 : s.metaData.size();
            }
        }
        return -2;
    }

    /**
     * PackageParser leaves processName null on a component without android:process;
     * PackageManagerService fills in the application's process before anyone reads it.
     * This registry is that server side. Without the default, AppSchedulerBridge's
     * same-process filter drops every main-process provider at bind, so none is created
     * before Application.onCreate (Firebase, Forter and ML Kit all initialize that way).
     */
    private static void applyLocation(ComponentInfo[] components) {
        if (components != null) for (ComponentInfo component : components) {
            applyLocation(component.applicationInfo);
            if (component.processName == null && component.applicationInfo != null) {
                component.processName = component.applicationInfo.processName != null
                        ? component.applicationInfo.processName : component.packageName;
            }
        }
    }

    /**
     * Web hosts the app's activities declare in http/https intent filters: the domains Android
     * tracks for its link handling (DomainVerificationUserState's host map).
     */
    public static synchronized java.util.Set<String> webHosts() {
        java.util.Set<String> hosts = new java.util.TreeSet<>();
        if (parsed == null || parsed.activities == null) return hosts;
        for (PackageParser.Activity activity : parsed.activities) {
            for (PackageParser.ActivityIntentInfo filter : activity.intents) {
                if (!filter.hasDataScheme("http") && !filter.hasDataScheme("https")) continue;
                for (int i = 0; i < filter.countDataAuthorities(); i++) {
                    String host = filter.getDataAuthority(i).getHost();
                    if (host != null && !host.isEmpty()) hosts.add(host);
                }
            }
        }
        return hosts;
    }

    /**
     * The app's own services an intent resolves to, from their manifest intent filters.
     *
     * queryIntentServices answered null, so every library that looks up its own service by action
     * found nothing. Media3 resolves the app's MediaSessionService that way while the Application
     * is created, and Fossify Music Player died on "Failed to resolve SessionToken". Only this
     * package's services are known here; an intent for another package matches nothing.
     */
    public static synchronized java.util.List<android.content.pm.ResolveInfo> queryServices(
            android.content.Intent intent, String resolvedType, long flags) {
        java.util.List<android.content.pm.ResolveInfo> out = new java.util.ArrayList<>();
        if (parsed == null || intent == null || parsed.services == null) return out;
        android.content.ComponentName component = intent.getComponent();
        String target = component != null ? component.getPackageName() : intent.getPackage();
        if (target != null && !target.equals(parsed.packageName)) return out;
        PackageInfo info = packageInfo(parsed.packageName, flags | PackageManager.GET_SERVICES);
        if (info == null || info.services == null) return out;
        String type = resolvedType != null ? resolvedType : intent.getType();
        for (PackageParser.Service service : parsed.services) {
            android.content.IntentFilter matched = null;
            if (component != null) {
                if (!component.getClassName().equals(service.info.name)) continue;
            } else {
                for (PackageParser.ServiceIntentInfo filter : service.intents) {
                    if (filter.match(intent.getAction(), type, intent.getScheme(), intent.getData(),
                            intent.getCategories(), "WESTLAKE-PM") >= 0) {
                        matched = filter;
                        break;
                    }
                }
                if (matched == null) continue;
            }
            for (android.content.pm.ServiceInfo generated : info.services) {
                if (generated.name.equals(service.info.name)) {
                    android.content.pm.ResolveInfo resolved = new android.content.pm.ResolveInfo();
                    resolved.serviceInfo = generated;
                    if ((flags & PackageManager.GET_RESOLVED_FILTER) != 0) resolved.filter = matched;
                    if (matched != null) resolved.priority = matched.getPriority();
                    out.add(resolved);
                    break;
                }
            }
        }
        return out;
    }

    /**
     * The app's own manifest receivers an intent resolves to, from their intent filters, the highest
     * priority first (the order an ordered broadcast reaches them in); for an explicit intent, the
     * receiver it names. queryIntentReceivers answered null, and a broadcast the app sent its own
     * receivers had nothing to go to. Only this package's receivers are known here.
     */
    public static synchronized java.util.List<android.content.pm.ResolveInfo> queryReceivers(
            android.content.Intent intent, String resolvedType, long flags) {
        java.util.List<android.content.pm.ResolveInfo> out = new java.util.ArrayList<>();
        if (parsed == null || intent == null || parsed.receivers == null) return out;
        android.content.ComponentName component = intent.getComponent();
        String target = component != null ? component.getPackageName() : intent.getPackage();
        if (target != null && !target.equals(parsed.packageName)) return out;
        PackageInfo info = packageInfo(parsed.packageName, flags | PackageManager.GET_RECEIVERS);
        if (info == null || info.receivers == null) return out;
        String type = resolvedType != null ? resolvedType : intent.getType();
        for (PackageParser.Activity receiver : parsed.receivers) {
            android.content.IntentFilter matched = null;
            if (component != null) {
                if (!component.getClassName().equals(receiver.info.name)) continue;
            } else {
                for (PackageParser.ActivityIntentInfo filter : receiver.intents) {
                    if (filter.match(intent.getAction(), type, intent.getScheme(), intent.getData(),
                            intent.getCategories(), "WESTLAKE-PM") >= 0) {
                        matched = filter;
                        break;
                    }
                }
                if (matched == null) continue;
            }
            for (android.content.pm.ActivityInfo generated : info.receivers) {
                if (generated.name.equals(receiver.info.name)) {
                    android.content.pm.ResolveInfo resolved = new android.content.pm.ResolveInfo();
                    resolved.activityInfo = generated;
                    if ((flags & PackageManager.GET_RESOLVED_FILTER) != 0) resolved.filter = matched;
                    if (matched != null) resolved.priority = matched.getPriority();
                    out.add(resolved);
                    break;
                }
            }
        }
        out.sort((a, b) -> Integer.compare(b.priority, a.priority));   // stable: manifest order within one
        return out;
    }

    /**
     * The app's own activities an intent resolves to, from their manifest intent filters, as
     * PackageManagerService's activity resolver answers: with MATCH_DEFAULT_ONLY (what
     * Intent.resolveActivity and an implicit startActivity ask for) only through a filter in
     * CATEGORY_DEFAULT, and the highest priority first.
     *
     * Implicit queries went to OH's bundle manager alone, which knows nothing of the app's manifest.
     * Shazam's splash resolves VIEW shazam_activity://configuration in its own package before it
     * starts its first screen; nothing resolved, nothing started, and the splash finished.
     */
    public static synchronized java.util.List<android.content.pm.ResolveInfo> queryActivities(
            android.content.Intent intent, String resolvedType, long flags) {
        java.util.List<android.content.pm.ResolveInfo> out = new java.util.ArrayList<>();
        if (parsed == null || intent == null || parsed.activities == null) return out;
        android.content.ComponentName component = intent.getComponent();
        String target = component != null ? component.getPackageName() : intent.getPackage();
        if (target != null && !target.equals(parsed.packageName)) return out;
        PackageInfo info = packageInfo(parsed.packageName, flags | PackageManager.GET_ACTIVITIES);
        if (info == null || info.activities == null) return out;
        String type = resolvedType != null ? resolvedType : intent.getType();
        boolean defaultOnly = (flags & PackageManager.MATCH_DEFAULT_ONLY) != 0;
        for (PackageParser.Activity activity : parsed.activities) {
            android.content.IntentFilter matched = null;
            int match = 0;
            if (component != null) {
                if (!component.getClassName().equals(activity.info.name)) continue;
            } else {
                for (PackageParser.ActivityIntentInfo filter : activity.intents) {
                    int result = filter.match(intent.getAction(), type, intent.getScheme(), intent.getData(),
                            intent.getCategories(), "WESTLAKE-PM");
                    if (result >= 0 && (!defaultOnly || filter.hasCategory(android.content.Intent.CATEGORY_DEFAULT))) {
                        matched = filter;
                        match = result;
                        break;
                    }
                }
                if (matched == null) continue;
            }
            for (android.content.pm.ActivityInfo generated : info.activities) {
                if (generated.name.equals(activity.info.name)) {
                    android.content.pm.ResolveInfo resolved = new android.content.pm.ResolveInfo();
                    resolved.activityInfo = generated;
                    if ((flags & PackageManager.GET_RESOLVED_FILTER) != 0) resolved.filter = matched;
                    if (matched != null) {
                        resolved.priority = matched.getPriority();
                        resolved.match = match;
                        resolved.isDefault = matched.hasCategory(android.content.Intent.CATEGORY_DEFAULT);
                    }
                    out.add(resolved);
                    break;
                }
            }
        }
        out.sort((a, b) -> Integer.compare(b.priority, a.priority));   // stable: manifest order within one
        return out;
    }

    /**
     * The permission checks run outside this class's lock. The first one in a process loads the permission
     * helper (PermissionManagerAdapter.Native: System.load, which takes the Runtime's lock), and an app thread
     * inside System.loadLibrary holds that lock while the library it loads asks the package manager, which takes
     * this one: the permission-check-trace thread, in here, waited for the Runtime while the app's loading thread
     * waited for this class, and the main thread behind both (a game in the HK round on the OnePlus 6).
     */
    public static PackageInfo packageInfo(String packageName, long flags) {
        String[] requested = new String[0];
        int uid;
        synchronized (SourcePackageRegistry.class) {
            if (!contains(packageName)) return null;
            if ((flags & PackageManager.GET_PERMISSIONS) != 0 && parsed.requestedPermissions != null) {
                requested = parsed.requestedPermissions.toArray(new String[0]);
            }
            uid = location.uid;
        }
        Set<String> granted = new HashSet<>();
        for (String permission : requested) {
            if (PermissionManagerAdapter.checkProcessPermission(permission, -1, uid)
                    == PackageManager.PERMISSION_GRANTED) granted.add(permission);
        }
        return packageInfo(packageName, flags, granted);
    }

    private static synchronized PackageInfo packageInfo(String packageName, long flags, Set<String> granted) {
        if (!contains(packageName)) return null;
        flags = withDirectBootMatchDefaults(flags);
        if ((flags & (PackageManager.GET_SIGNATURES | PackageManager.GET_SIGNING_CERTIFICATES)) != 0
                && !certificatesCollected) {
            try {
                PackageParser.collectCertificates(parsed, false);
                certificatesCollected = true;
            } catch (PackageParser.PackageParserException failure) {
                throw new SecurityException("Original APK certificate verification failed", failure);
            }
        }
        // The app's own run-time component states (setComponentEnabledSetting) over its manifest, as
        // Android's parser applies a user's states: DEFAULT for an app that never set one.
        FrameworkPackageUserState userState = ComponentStates.userState();
        PackageInfo value = PackageParser.generatePackageInfo(parsed, null, (int) flags,
                0, 0, granted, userState, 0);
        if (value == null) return null;
        int preMeta = probeDiscoveryMeta(value);
        bootClassSigningKeys(value);
        // PackageParser can share objects with its resident state. Match Binder
        // value semantics so an app cannot mutate future package-manager results.
        Parcel parcel = Parcel.obtain();
        try {
            value.writeToParcel(parcel, 0);
            parcel.setDataPosition(0);
            value = PackageInfo.CREATOR.createFromParcel(parcel);
        } finally {
            parcel.recycle();
        }
        if ((flags & PackageManager.GET_SERVICES) != 0) {
            System.err.println("[SOURCE-PKG] packageInfo flags=0x" + Long.toHexString(flags)
                    + " parsedServices=" + (parsed.services == null ? -1 : parsed.services.size())
                    + " genServices=" + (value.services == null ? -1 : value.services.length)
                    + " discoveryMeta pre-parcel=" + preMeta
                    + " post-parcel=" + probeDiscoveryMeta(value));
        }
        applyLocation(value.applicationInfo);
        applyLocation(value.activities);
        applyLocation(value.receivers);
        applyLocation(value.services);
        applyLocation(value.providers);
        return value;
    }
}
