/*
 * PackageManagerAdapter.java
 *
 * IPackageManager adapter that routes Android PackageManager queries to OH BMS.
 *
 * Installation path: AOSP PackageManager singleton replaced with this adapter
 * (similar to ActivityManagerAdapter pattern).
 *
 * Query flow:
 *   App -> PackageManager -> IPackageManager.Stub (this class) -> JNI -> OH BMS
 *        -> BundleInfo JSON -> PackageInfoBuilder -> Android PackageInfo -> App
 *
 * Tags:
 *   [BRIDGED] - Fully implemented, routes to BMS
 *   [STUB]    - Returns default/empty value (Phase 1)
 */
package adapter.packagemanager;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.IPackageManager;
import android.content.pm.PackageInfo;
import android.content.pm.ParceledListSlice;
import android.content.pm.dex.IArtManager;
import android.content.pm.ChangedPackages;
import android.content.pm.ModuleInfo;
import android.content.pm.PermissionInfo;
import android.content.pm.PermissionGroupInfo;
import android.content.pm.ProviderInfo;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.os.RemoteException;
import android.util.Log;
import android.graphics.Bitmap;
import android.content.pm.KeySet;
import android.content.pm.IPackageInstaller;
import android.content.pm.VerifierDeviceIdentity;

import adapter.activity.IntentWantConverter;
import adapter.packagemanager.PackageInfoBuilder;
import adapter.packagemanager.PermissionMapper;

import java.util.ArrayList;
import java.util.List;

public class PackageManagerAdapter extends IPackageManager.Stub {

    /**
     * Optional AOSP WebView package exposed by the OH package boundary.
     *
     * Android normally gets this PackageInfo from PackageManagerService after
     * WebViewUpdateService has selected an installed provider.  appspawn-x has
     * neither Android PMS nor SystemServer, so a board-matched provider can be
     * supplied explicitly with ASX_WEBVIEW_APK.  Keeping this representation in
     * the package-manager adapter lets the unmodified framework continue through
     * WebViewFactory's normal verification, context creation, class loading, and
     * provider factory paths.
     */
    private static final String SIDELOADED_WEBVIEW_PACKAGE = "com.android.webview";
    private static final int SIDELOADED_WEBVIEW_VERSION_CODE = 541412303;
    private static final String SIDELOADED_WEBVIEW_VERSION_NAME = "109.0.5414.123";

    private static String getenv(String name, String fallback) {
        String value = System.getenv(name);
        return value == null || value.isEmpty() ? fallback : value;
    }

    /** Returns null unless an explicitly configured provider APK exists. */
    public static PackageInfo getSideloadedWebViewPackageInfo() {
        String apkPath = System.getenv("ASX_WEBVIEW_APK");
        if (apkPath == null || apkPath.isEmpty()
                || !new java.io.File(apkPath).isFile()) {
            return null;
        }

        String libDir = getenv("ASX_WEBVIEW_LIB_DIR",
                "/data/local/tmp/asx/webview-t-lib");
        String dataDir = getenv("ASX_WEBVIEW_DATA_DIR",
                "/data/local/tmp/asx/webview-t-data");

        ApplicationInfo ai = new ApplicationInfo();
        ai.packageName = SIDELOADED_WEBVIEW_PACKAGE;
        ai.processName = SIDELOADED_WEBVIEW_PACKAGE;
        ai.className = "org.chromium.android_webview.nonembedded.WebViewApkApplication";
        ai.sourceDir = apkPath;
        ai.publicSourceDir = apkPath;
        ai.scanSourceDir = apkPath;
        ai.scanPublicSourceDir = apkPath;
        ai.dataDir = dataDir;
        ai.deviceProtectedDataDir = DataDirs.deviceProtected(dataDir);
        ai.credentialProtectedDataDir = dataDir;
        ai.nativeLibraryDir = libDir;
        ai.nativeLibraryRootDir = libDir;
        ai.nativeLibraryRootRequiresIsa = false;
        ai.primaryCpuAbi = "arm64-v8a";
        ai.uid = android.os.Process.myUid();
        ai.enabled = true;
        // This is deliberately represented as an installed data package, not
        // FLAG_SYSTEM. LoadedApk's bundled-system-app branch derives a native
        // search path from the platform install root; a provider staged at the
        // OH boundary has an explicit nativeLibraryDir instead.
        ai.flags = ApplicationInfo.FLAG_HAS_CODE
                | ApplicationInfo.FLAG_INSTALLED
                | ApplicationInfo.FLAG_EXTRACT_NATIVE_LIBS
                | ApplicationInfo.FLAG_MULTIARCH;
        ai.minSdkVersion = 24;
        ai.targetSdkVersion = 33;
        ai.compileSdkVersion = 33;
        ai.versionCode = SIDELOADED_WEBVIEW_VERSION_CODE;
        ai.longVersionCode = SIDELOADED_WEBVIEW_VERSION_CODE;
        ai.splitSourceDirs = new String[0];
        ai.splitPublicSourceDirs = new String[0];
        ai.splitNames = new String[0];
        ai.splitDependencies = new android.util.SparseArray<int[]>(0);
        ai.sharedLibraryFiles = new String[0];
        ai.resourceDirs = new String[0];
        ai.seInfo = "default";
        ai.seInfoUser = "";
        ai.metaData = new android.os.Bundle();
        ai.metaData.putString("com.android.webview.WebViewLibrary",
                "libwebviewchromium.so");

        PackageInfo pi = new PackageInfo();
        pi.packageName = SIDELOADED_WEBVIEW_PACKAGE;
        pi.versionCode = SIDELOADED_WEBVIEW_VERSION_CODE;
        pi.versionName = SIDELOADED_WEBVIEW_VERSION_NAME;
        pi.compileSdkVersion = 33;
        pi.applicationInfo = ai;
        // Both WebViewUpdateServiceAdapter and IPackageManager return an
        // equivalent unsigned package. WebViewFactory treats two null signature
        // arrays as equal, while still checking package name, version, and
        // WebViewLibrary metadata exactly as upstream does.
        pi.signatures = null;
        return pi;
    }

    private static boolean isSideloadedWebViewPackage(String packageName) {
        return SIDELOADED_WEBVIEW_PACKAGE.equals(packageName)
                && getSideloadedWebViewPackageInfo() != null;
    }

    private static volatile PackageManagerAdapter sInstance;

    public static PackageManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (PackageManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new PackageManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    public PackageManagerAdapter() { super(OHPermissionEnforcer.getInstance()); }

    @Override
    public boolean[] canPackageQuery(String callerPackage, String[] targetPackages, int userId) {
        boolean[] r = new boolean[targetPackages != null ? targetPackages.length : 0];
        java.util.Arrays.fill(r, true);
        return r;
    }

    @Override
    public boolean waitForHandler(long timeoutMillis, boolean forBackgroundHandler) {
        return true;
    }

    @Override
    public void setKeepUninstalledPackages(java.util.List<String> packageNames) {
        // stub
    }

    @Override
    public void holdLock(android.os.IBinder token, int duration) {
        // stub
    }


    @Override
    public void makeUidVisible(int recipientAppId, int visibleUid) {
        
    }

    @Override
    public void makeProviderVisible(int recipientAppId, String visibleAuthority) {
        
    }

    @Override
    public boolean isAutoRevokeWhitelisted(String packageName) {
        return false;
    }

    @Override
    public List<String> getMimeGroup(String packageName, String group) {
        return null;
    }

    @Override
    public void setSplashScreenTheme(String packageName, String themeName, int userId) {
        
    }

    @Override
    public String getSplashScreenTheme(String packageName, int userId) {
        return null;
    }

    @Override
    public void setMimeGroup(String packageName, String group, List<String> mimeTypes) {
        
    }

    @Override
    public int checkUidPermission(String permName, int uid) {
        return 0;
    }

    @Override
    public void grantRuntimePermission(String packageName, String permissionName, int userId) {
        
    }

    @Override
    public void removePermission(String name) {
        
    }

    @Override
    public boolean addPermissionAsync(PermissionInfo info) {
        return false;
    }

    @Override
    public boolean addPermission(PermissionInfo info) {
        return false;
    }

    @Override
    public PermissionGroupInfo getPermissionGroupInfo(String name, int flags) {
        return null;
    }

    @Override
    public String[] getAppOpPermissionPackages(String permissionName, int userId) {
        return new String[0]; // none, as Android answers; PackageManager passes it to the caller as is
    }

    @Override
    public android.content.IntentSender getLaunchIntentSenderForPackage(String packageName, String callingPackage, String featureId, int userId) {
        return null;
    }
    @Override
    public void requestPackageChecksums(String packageName, boolean includeSplits,
            int optional, int required, java.util.List trustedInstallers,
            android.content.pm.IOnChecksumsReadyListener onChecksumsReadyListener, int userId) {
        // stub
    }


    @Override
    public void notifyPackagesReplacedReceived(String[] packages) {
        
    }

    @Override
    public void setRuntimePermissionsVersion(int version, int userId) {
        
    }

    @Override
    public int getRuntimePermissionsVersion(int userId) {
        return 0;
    }

    @Override
    public ModuleInfo getModuleInfo(String packageName, int flags) {
        return null;
    }

    /**
     * None: Westlake's framework isn't made of mainline modules. Empty, as Android answers a device
     * without them; ApplicationPackageManager hands this list to the app as it comes, and the Play
     * Store streams it while it starts (a null one ended its process).
     */
    @Override
    public List<ModuleInfo> getInstalledModules(int flags) {
        return new java.util.ArrayList<>();
    }

    @Override
    public void sendDeviceCustomizationReadyBroadcast() {
        
    }

    @Override
    public boolean isPackageStateProtected(String packageName, int userId) {
        return false;
    }

    @Override
    public String getIncidentReportApproverPackageName() {
        return null;
    }

    @Override
    public String getSetupWizardPackageName() {
        return null;
    }

    @Override
    public String getSystemCaptionsServicePackageName() {
        return null;
    }

    @Override
    public String getAppPredictionServicePackageName() {
        return null;
    }

    @Override
    public String getWellbeingPackageName() {
        return null;
    }

    @Override
    public String getRotationResolverPackageName() {
        return null;
    }

    @Override
    public String getAttentionServicePackageName() {
        return null;
    }

    @Override
    public String getSystemTextClassifierPackageName() {
        return null;
    }

    @Override
    public String getDefaultTextClassifierPackageName() {
        return null;
    }

    /**
     * Whether the package holding a uid is signed with a certificate. PackageManagerService looks
     * the uid up and answers as hasSigningCertificate does for that package.
     */
    @Override
    public boolean hasUidSigningCertificate(int uid, byte[] signingCertificate, int flags) {
        String packageName = SourcePackageRegistry.packageForUid(uid);
        if (packageName == null) packageName = RemotePackages.packageForUid(uid);
        return packageName != null && hasSigningCertificate(packageName, signingCertificate, flags);
    }

    /**
     * Whether a package is signed with a certificate, given as its X.509 bytes
     * (CERT_INPUT_RAW_X509) or their SHA-256 (CERT_INPUT_SHA256). PackageManagerService answers
     * from the package's signing details, current signers and past ones. These are the details
     * getPackageInfo returns with GET_SIGNING_CERTIFICATES, so both calls give one answer.
     *
     * It used to answer false for every package. accurate.weather's libencore checks its own
     * package with it in JNI_OnLoad (API 28 and later, SHA-256) and returns JNI_ERR on false, so
     * the app's process never bound. AndroidX's PackageInfoCompat.hasSignatures asks the same.
     */
    @Override
    public boolean hasSigningCertificate(String packageName, byte[] signingCertificate, int flags) {
        if (packageName == null || signingCertificate == null) return false;
        PackageInfo info;
        try {
            info = getPackageInfo(packageName,
                    android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES, 0);
        } catch (RuntimeException e) {
            Log.w(TAG, "hasSigningCertificate: " + packageName + ": " + e);
            return false;
        }
        if (info == null || info.signingInfo == null) return false;
        android.content.pm.SigningDetails details = info.signingInfo.getSigningDetails();
        switch (flags) {
            case android.content.pm.PackageManager.CERT_INPUT_RAW_X509:
                return details.hasCertificate(signingCertificate);
            case android.content.pm.PackageManager.CERT_INPUT_SHA256:
                return details.hasSha256Certificate(signingCertificate);
            default:
                return false;
        }
    }

    @Override
    public CharSequence getHarmfulAppWarning(String packageName, int userId) {
        return null;
    }

    @Override
    public void setHarmfulAppWarning(String packageName, CharSequence warning, int userId) {
        
    }

    @Override
    public IArtManager getArtManager() {
        return null;
    }

    @Override
    public String getInstantAppAndroidId(String packageName, int userId) {
        return null;
    }

    @Override
    public ComponentName getInstantAppInstallerComponent() {
        return null;
    }

    @Override
    public ComponentName getInstantAppResolverSettingsComponent() {
        return null;
    }

    @Override
    public ComponentName getInstantAppResolverComponent() {
        return null;
    }

    @Override
    public void deletePreloadsFileCache() {
        
    }

    @Override
    public boolean canRequestPackageInstalls(String packageName, int userId) {
        // Android lets an app that requests REQUEST_INSTALL_PACKAGES start installs once the user allows "install
        // unknown apps" for it in Settings. Westlake has no such Settings page; it asks the user to confirm each
        // install instead (InstallerSessions), so an app that requests the permission may ask, and nothing is
        // installed without that confirmation. An app that does not request it still may not.
        try {
            android.content.pm.PackageInfo info = getPackageInfo(packageName,
                    android.content.pm.PackageManager.GET_PERMISSIONS, userId);
            if (info == null || info.requestedPermissions == null) return false;
            for (String permission : info.requestedPermissions) {
                if (android.Manifest.permission.REQUEST_INSTALL_PACKAGES.equals(permission)) return true;
            }
        } catch (RuntimeException e) {
            System.err.println("[WESTLAKE-PM] canRequestPackageInstalls " + packageName + ": " + e);
        }
        return false;
    }

    @Override
    public ParceledListSlice getDeclaredSharedLibraries(String packageName, long flags, int userId) {
        return null;
    }

    @Override
    public ParceledListSlice getSharedLibraries(String packageName, long flags, int userId) {
        return null;
    }

    @Override
    public int getInstallReason(String packageName, int userId) {
        return 0;
    }

    @Override
    public String getSharedSystemSharedLibraryPackageName() {
        return null;
    }

    @Override
    public ChangedPackages getChangedPackages(int sequenceNumber, int userId) {
        return null;
    }

    @Override
    public boolean isPackageDeviceAdminOnAnyUser(String packageName) {
        return false;
    }


    @Override
    public String getServicesSystemSharedLibraryPackageName() {
        return null;
    }

    @Override
    public void setUpdateAvailable(String packageName, boolean updateAvaialble) {
        
    }

    @Override
    public boolean setRequiredForSystemUser(String packageName, boolean systemUserApp) {
        return false;
    }

    @Override
    public boolean isInstantApp(String packageName, int userId) {
        return false;
    }

    @Override
    public Bitmap getInstantAppIcon(String packageName, int userId) {
        return null;
    }

    @Override
    public boolean setInstantAppCookie(String packageName, byte[] cookie, int userId) {
        return false;
    }

    @Override
    public byte[] getInstantAppCookie(String packageName, int userId) {
        return null;
    }

    @Override
    public ParceledListSlice getInstantApps(int userId) {
        return null;
    }

    @Override
    public String getSdkSandboxPackageName() {
        return null;
    }

    @Override
    public String getPermissionControllerPackageName() {
        return null;
    }

    @Override
    public boolean isPackageSignedByKeySetExactly(String packageName, KeySet ks) {
        return false;
    }

    @Override
    public boolean isPackageSignedByKeySet(String packageName, KeySet ks) {
        return false;
    }

    @Override
    public KeySet getSigningKeySet(String packageName) {
        return null;
    }

    @Override
    public KeySet getKeySetByAlias(String packageName, String alias) {
        return null;
    }

    @Override
    public boolean getBlockUninstallForUser(String packageName, int userId) {
        return false;
    }

    @Override
    public boolean setBlockUninstallForUser(String packageName, boolean blockUninstall, int userId) {
        return false;
    }

    @Override
    public IPackageInstaller getPackageInstaller() {
        // PackageInstaller's constructor requires one; see LocalServiceBinders.packageInstaller.
        return (IPackageInstaller) adapter.core.LocalServiceBinders.packageInstaller();
    }

    @Override
    public boolean setSystemAppInstallState(String packageName, boolean installed, int userId) {
        return false;
    }

    @Override
    public void setSystemAppHiddenUntilInstalled(String packageName, boolean hidden) {
        
    }

    @Override
    public boolean getApplicationHiddenSettingAsUser(String packageName, int userId) {
        return false;
    }

    @Override
    public boolean setApplicationHiddenSettingAsUser(String packageName, boolean hidden, int userId) {
        return false;
    }

    @Override
    public boolean isStorageLow() {
        return false;
    }

    @Override
    public boolean isDeviceUpgrading() {
        return false;
    }

    @Override
    public boolean isFirstBoot() {
        return false;
    }

    @Override
    public VerifierDeviceIdentity getVerifierDeviceIdentity() {
        return null;
    }

    @Override
    public ParceledListSlice getAllIntentFilters(String packageName) {
        return null;
    }

    @Override
    public ParceledListSlice getIntentFilterVerifications(String packageName) {
        return null;
    }

    @Override
    public boolean updateIntentVerificationStatus(String packageName, int status, int userId) {
        return false;
    }

    @Override
    public int getIntentVerificationStatus(String packageName, int userId) {
        return 0;
    }

    @Override
    public void verifyIntentFilter(int id, int verificationCode, List<String> failedDomains) {
        
    }

    @Override
    public android.os.IBinder getHoldLockToken() {
        return null;
    }

    @Override
    public android.content.pm.PackageManager.Property getPropertyAsUser(String propertyName, String packageName, String className, int userId) {
        return null;
    }

    @Override
    public android.content.pm.ParceledListSlice queryProperty(String propertyName, int componentType) {
        return new android.content.pm.ParceledListSlice(java.util.Collections.emptyList());
    }

    private static final String TAG = "OH_PMAdapter";

    // ========================================================================
    // JNI native methods — each calls OH BMS via JNI
    // ========================================================================

    /**
     * Query BMS.GetBundleInfo(bundleName, flags).
     * Returns BundleInfo as JSON string.
     */
    private static native String nativeGetBundleInfo(String bundleName, int flags);

    /**
     * Query BMS.GetApplicationInfo(bundleName, flags).
     * Returns ApplicationInfo as JSON string.
     */
    private static native String nativeGetApplicationInfo(String bundleName, int flags);

    /**
     * Query BMS.GetBundleInfos(flags).
     * Returns JSON array of BundleInfo strings.
     */
    private static native String nativeGetAllBundleInfos(int flags);

    /**
     * Query BMS.QueryAbilityInfos(want, flags).
     * Returns JSON array of AbilityInfo.
     */
    private static native String nativeQueryAbilityInfos(String wantJson, int flags);

    /**
     * Query BMS.GetUidByBundleName(bundleName).
     * Returns UID, or -1 if not found.
     */
    private static native int nativeGetUidByBundleName(String bundleName);

    /**
     * Query BMS.CheckPermission(bundleName, permission).
     * Returns 0 for granted, -1 for denied.
     */
    private static native int nativeCheckPermission(String bundleName, String permission);

    /**
     * 2026-04-30 P2-B — On-demand parse of installed APK's AndroidManifest.xml.
     * Returns JSON with Android-specific fields not stored in OH BMS (className,
     * theme, providers, largeHeap, appComponentFactory, classLoaderName,
     * networkSecurityConfigRes, processName). Empty string on failure.
     * Spec: doc/ability_manager_ipc_adapter_design.html §1.1.4
     */
    private static native String nativeParseApkManifestJson(String packageName);

    /**
     * 2026-04-30 P2-B — Read OH SystemProperties (OHOS::system::GetParameter).
     * Used for properties not in AOSP's property store (e.g. ro.serialno).
     */
    private static native String nativeGetOhSystemProperty(String key, String defValue);

    /**
     * Public accessor: parse the installed APK manifest for Android-specific fields.
     * Result cached per packageName.
     */
    private static final java.util.concurrent.ConcurrentHashMap<String, String> sManifestCache =
            new java.util.concurrent.ConcurrentHashMap<>();

    /**
     * Packages BMS has already said it does not have. Nothing installs packages into a running
     * child, and an app that polls for an absent one (a Play-services check, typically) otherwise
     * pays a full APK path resolution and manifest query on every call.
     */
    private static final java.util.Set<String> sAbsentPackages =
            java.util.concurrent.ConcurrentHashMap.newKeySet();
    public static String getApkManifestJson(String packageName) {
        if (packageName == null || packageName.isEmpty()) return "";
        String cached = sManifestCache.get(packageName);
        if (cached != null) return cached;
        String result = nativeParseApkManifestJson(packageName);
        if (result == null) result = "";
        sManifestCache.put(packageName, result);
        return result;
    }

    /** Public accessor for the OH system properties bridge. */
    public static String getOhSystemProperty(String key, String defValue) {
        try {
            String v = nativeGetOhSystemProperty(key, defValue);
            return v != null ? v : defValue;
        } catch (Throwable t) {
            return defValue;
        }
    }

    // ========================================================================
    // The platform package
    // ========================================================================

    /**
     * The platform package, "android": the framework itself, which every Android device lists, with
     * uid 1000, the SDK level as its version and its own signing certificate. OH's bundle manager has
     * no such bundle, so getPackageInfo("android") threw NameNotFoundException: the media library's
     * package validator reads the platform's signature when a media service starts, and NewPipe's
     * player service and Retro Music's music service failed in onCreate. No caller here is signed
     * by the platform, so its certificate is one of Westlake's own (self-signed, "CN=Android,
     * O=Westlake platform"), exactly one, as validators require.
     */
    private static final String PLATFORM_CERTIFICATE =
            "MIIDRjCCAi6gAwIBAgIBATANBgkqhkiG9w0BAQsFADA7MQswCQYDVQQGEwJVUzEaMBgGA1UECgwRV2VzdGxha2UgcGxhdGZv" +
            "cm0xEDAOBgNVBAMMB0FuZHJvaWQwIBcNMjYxMDA4MTYzNzIwWhgPMjEyNjA5MTQxNjM3MjBaMDsxCzAJBgNVBAYTAlVTMRow" +
            "GAYDVQQKDBFXZXN0bGFrZSBwbGF0Zm9ybTEQMA4GA1UEAwwHQW5kcm9pZDCCASIwDQYJKoZIhvcNAQEBBQADggEPADCCAQoC" +
            "ggEBAIN3L4z0DYfay1T+emM/JK+AwRO9XcecBghzpCtIwou/KERfwD+wzEbJ1c2mrcnjQgklh0mH4IbTv+73DJoZjN/VsVuW" +
            "qCZFJO2zSB6+yPwdN+IQF/BTiIJIy4A8r9wbFynBl6qkYZfaLbZqF4PrhhEABMg0s2J/I4eLnxWaf+ULMN1UNhJek9Vip1Um" +
            "p1A6z7Is8zVVOLn7mDIJo+pHIfe7konwGRXhW3gY3UqxIWA/vC0cXkIk92uHhyyRZi2lgNGDN/Y8WftoHn/jpsO3Nz4kFXkB" +
            "cKDCnk+BKRxM6pYff0fwUbky7NtqX4CUrIPKW1BkWIIJy2Rm44+sVuJXLckCAwEAAaNTMFEwHQYDVR0OBBYEFGqyKAXlby1x" +
            "Vu0HU3z9oQk4N8KjMB8GA1UdIwQYMBaAFGqyKAXlby1xVu0HU3z9oQk4N8KjMA8GA1UdEwEB/wQFMAMBAf8wDQYJKoZIhvcN" +
            "AQELBQADggEBAHN0GjVVb8fvUztHE4zrEad7Yn4ujDW2ImZ81YwR02eTHVWb4PNfRn0PfV+akZSs44LT4l0TRR0RHvaDM8pL" +
            "NmGWEevNIJMkVnuAORxSQjf56jDRn5mu6Vw9nfsJsk0bGvENSDztoW5HV/oBzdFsbiCxSAB0z2ZECmYERyhLdyBtiqBWL+d3" +
            "n9DZBvZPPMFqZfi0ESkSxAwwzVf11e/eIWLrz268tWe+QqVTtmrJK6HF+1vfWsaMVwwPduFsbj3BWqO260djD4DFdXdpaqC4" +
            "J+FdUFsCw4pfmgHI0qbX4+FC/UClLoUBM9ZROPiXqLcdbWMBaVF/SjNPoBU31KaouLg=";

    private static PackageInfo platformPackageInfo(long flags) {
        PackageInfo info = new PackageInfo();
        info.packageName = "android";
        info.versionName = android.os.Build.VERSION.RELEASE;
        info.setLongVersionCode(android.os.Build.VERSION.SDK_INT);
        info.sharedUserId = "android.uid.system";
        ApplicationInfo app = new ApplicationInfo();
        app.packageName = "android";
        app.processName = "system";
        app.uid = android.os.Process.SYSTEM_UID;
        app.flags = ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_PERSISTENT | ApplicationInfo.FLAG_INSTALLED;
        app.enabled = true;
        app.minSdkVersion = app.targetSdkVersion = android.os.Build.VERSION.SDK_INT;
        app.sourceDir = app.publicSourceDir = "/system/android/framework/framework-res.apk";
        app.nonLocalizedLabel = "Android System";
        info.applicationInfo = app;
        signWithPlatformCertificate(info, flags);
        return info;
    }

    /** The platform certificate as a package's signature, when flags ask for signatures. */
    private static void signWithPlatformCertificate(PackageInfo info, long flags) {
        if ((flags & (android.content.pm.PackageManager.GET_SIGNATURES
                | android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES)) == 0) {
            return;
        }
        android.content.pm.Signature platform = new android.content.pm.Signature(
                android.util.Base64.decode(PLATFORM_CERTIFICATE, android.util.Base64.DEFAULT));
        info.signatures = new android.content.pm.Signature[] {platform};
        try {
            info.signingInfo = new android.content.pm.SigningInfo(new android.content.pm.SigningDetails(
                    info.signatures, android.content.pm.SigningDetails.SignatureSchemeVersion.SIGNING_BLOCK_V3));
        } catch (java.security.cert.CertificateException e) {
            Log.w(TAG, info.packageName + ": no signing info: " + e);
        }
    }

    /**
     * The browser every Android device has, for an app that looks one up before it opens a web link.
     * OH answers no handler for VIEW of an http(s) address on the board, so the lookup found nothing,
     * and apps that check first gave up: Flow's sign-in said "No browser available to complete login"
     * (AppAuth's BrowserSelector), Truecaller "install/enable your browser". A link started without
     * asking already opens in WebLinkDialog over the app; this names that answer as a browser package
     * with one activity, a full browser by Android's measure (VIEW, BROWSABLE, http and https, any
     * host), signed with the platform certificate. ActivityTaskManagerAdapter opens a start of it in
     * the same dialog. It offers no Custom Tabs service, so apps fall back to a plain link.
     */
    public static final String WEB_LINK_BROWSER = "org.westlake.weblink";
    private static final String WEB_LINK_ACTIVITY = WEB_LINK_BROWSER + ".WebLinkActivity";
    private static final String WEB_LINK_LABEL = "Web link";

    /** Whether an intent looks for a web browser: VIEW of an http(s) address, or of the scheme alone. */
    private static boolean looksForBrowser(Intent intent) {
        if (!Intent.ACTION_VIEW.equals(intent.getAction())) return false;
        String target = intent.getComponent() != null ? intent.getComponent().getPackageName() : intent.getPackage();
        if (target != null && !WEB_LINK_BROWSER.equals(target)) return false;
        String scheme = intent.getScheme();
        return "http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme);
    }

    private static ApplicationInfo webLinkApplicationInfo() {
        ApplicationInfo app = new ApplicationInfo();
        app.packageName = WEB_LINK_BROWSER;
        app.processName = WEB_LINK_BROWSER;
        app.uid = android.os.Process.FIRST_APPLICATION_UID;
        app.flags = ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_INSTALLED;
        app.enabled = true;
        app.minSdkVersion = app.targetSdkVersion = android.os.Build.VERSION.SDK_INT;
        app.sourceDir = app.publicSourceDir = "/system/android/framework/framework-res.apk";
        app.nonLocalizedLabel = WEB_LINK_LABEL;
        return app;
    }

    private static ActivityInfo webLinkActivityInfo() {
        ActivityInfo activity = new ActivityInfo();
        activity.packageName = WEB_LINK_BROWSER;
        activity.name = WEB_LINK_ACTIVITY;
        activity.processName = WEB_LINK_BROWSER;
        activity.exported = true;
        activity.enabled = true;
        activity.nonLocalizedLabel = WEB_LINK_LABEL;
        activity.applicationInfo = webLinkApplicationInfo();
        return activity;
    }

    private static ResolveInfo webLinkResolveInfo(long flags) {
        ResolveInfo info = new ResolveInfo();
        info.activityInfo = webLinkActivityInfo();
        info.nonLocalizedLabel = WEB_LINK_LABEL;
        info.match = android.content.IntentFilter.MATCH_CATEGORY_SCHEME
                | android.content.IntentFilter.MATCH_ADJUSTMENT_NORMAL;
        info.isDefault = true;
        if ((flags & android.content.pm.PackageManager.GET_RESOLVED_FILTER) != 0) {
            android.content.IntentFilter filter = new android.content.IntentFilter(Intent.ACTION_VIEW);
            filter.addCategory(Intent.CATEGORY_DEFAULT);
            filter.addCategory(Intent.CATEGORY_BROWSABLE);
            filter.addDataScheme("http");
            filter.addDataScheme("https");
            info.filter = filter;
        }
        return info;
    }

    private static PackageInfo webLinkPackageInfo(long flags) {
        PackageInfo info = new PackageInfo();
        info.packageName = WEB_LINK_BROWSER;
        info.versionName = "1";
        info.setLongVersionCode(1);
        info.applicationInfo = webLinkApplicationInfo();
        if ((flags & android.content.pm.PackageManager.GET_ACTIVITIES) != 0) {
            info.activities = new ActivityInfo[] {webLinkActivityInfo()};
        }
        signWithPlatformCertificate(info, flags);
        return info;
    }

    // ========================================================================
    // Category 1: Package Info Queries
    // ========================================================================

    /**
     * [BRIDGED] getPackageInfo -> BMS.GetBundleInfo
     */
    @Override
    public PackageInfo getPackageInfo(String packageName, long flags, int userId) {
        logBridged("getPackageInfo", packageName);
        if (SourcePackageRegistry.contains(packageName)) {
            return SourcePackageRegistry.packageInfo(packageName, flags);
        }
        if ("android".equals(packageName)) {
            return platformPackageInfo(flags);
        }
        if (WEB_LINK_BROWSER.equals(packageName)) {
            return webLinkPackageInfo(flags);
        }
        if (GuestPackages.contains(packageName)) {
            return GuestPackages.packageInfo(packageName, flags);
        }
        if (RemotePackages.contains(packageName)) {
            return RemotePackages.packageInfo(packageName, flags);
        }
        if (InstalledPackages.contains(packageName)) {   // published by an installer's session (ADR-0006)
            sAbsentPackages.remove(packageName);
            return InstalledPackages.packageInfo(packageName, flags);
        }
        if (isSideloadedWebViewPackage(packageName)) {
            System.err.println("[WESTLAKE-WEBVIEW] IPackageManager.getPackageInfo -> "
                    + System.getenv("ASX_WEBVIEW_APK"));
            return getSideloadedWebViewPackageInfo();
        }
        if (sAbsentPackages.contains(packageName)) {
            return null;   // asked and answered; see sAbsentPackages
        }
        String json = nativeGetBundleInfo(packageName, (int) flags);
        if (json == null || json.isEmpty()) {
            if (sAbsentPackages.add(packageName)) {
                Log.w(TAG, "getPackageInfo: not found: " + packageName
                        + " (remembered; later lookups answer null without re-resolving the APK)");
            }
            return null;
        }
        PackageInfo result = PackageInfoBuilder.fromBundleInfo(json);
        // OH BMS describes OH ExtensionAbilities, not the Android providers
        // declared in the unchanged APK manifest. PackageManager.GET_PROVIDERS
        // is nevertheless required to return those ProviderInfo entries. The
        // adapter already parses the APK manifest for AppBindData; reuse that
        // same boundary parser here so package queries and process binding see
        // one authoritative component set.
        if (result != null
                && (flags & android.content.pm.PackageManager.GET_PROVIDERS) != 0) {
            java.util.List<ProviderInfo> providers =
                    getProvidersForPackage(packageName);
            if (result.applicationInfo != null) {
                for (ProviderInfo provider : providers) {
                    provider.applicationInfo = result.applicationInfo;
                }
            }
            result.providers = providers.toArray(new ProviderInfo[providers.size()]);
            System.err.println("[WESTLAKE-PM] getPackageInfo providers "
                    + packageName + " count=" + result.providers.length);
        }
        return result;
    }

    /**
     * [BRIDGED] getApplicationInfo -> BMS.GetApplicationInfo
     */
    @Override
    public ApplicationInfo getApplicationInfo(String packageName, long flags, int userId) {
        logBridged("getApplicationInfo", packageName);
        if (SourcePackageRegistry.contains(packageName)) {
            PackageInfo info = SourcePackageRegistry.packageInfo(packageName, flags);
            return info == null ? null : info.applicationInfo;
        }
        if ("android".equals(packageName)) {
            return platformPackageInfo(flags).applicationInfo;
        }
        if (WEB_LINK_BROWSER.equals(packageName)) {
            return webLinkApplicationInfo();
        }
        if (GuestPackages.contains(packageName)) {
            return GuestPackages.applicationInfo(packageName, flags);
        }
        if (RemotePackages.contains(packageName)) {
            return GuestPackages.besideDefaults(packageName, RemotePackages.applicationInfo(packageName, flags));
        }
        if (InstalledPackages.contains(packageName)) {
            return InstalledPackages.applicationInfo(packageName, flags);
        }
        if (isSideloadedWebViewPackage(packageName)) {
            return getSideloadedWebViewPackageInfo().applicationInfo;
        }
        ApplicationInfo cached = ApplicationInfoCache.get(packageName, flags, userId);
        if (cached != null) {
            return cached;
        }
        if (sAbsentPackages.contains(packageName)) {
            return null;   // asked and answered; see sAbsentPackages
        }
        String json = nativeGetApplicationInfo(packageName, (int) flags);
        if (json == null || json.isEmpty()) {
            sAbsentPackages.add(packageName);
            return null;
        }
        PackageInfo pi = PackageInfoBuilder.fromBundleInfo(json);
        ApplicationInfo result = pi != null ? pi.applicationInfo : null;
        return ApplicationInfoCache.putAndCopy(packageName, flags, userId, result);
    }

    /**
     * [BRIDGED] getInstalledPackages -> BMS.GetBundleInfos
     */
    /** Play's packages, listed when this process reaches them (RemotePackages answers for them). */
    private static final String[] PLAY_PACKAGES = {
            "com.google.android.gms", "com.android.vending", "com.google.android.gsf"};

    @Override
    public ParceledListSlice<PackageInfo> getInstalledPackages(long flags, int userId) {
        logBridged("getInstalledPackages", "flags=" + flags);
        List<PackageInfo> result = new ArrayList<>();
        java.util.Set<String> listed = new java.util.HashSet<>();
        // The packages this process answers for come first: the app itself, which Android always
        // lists to its caller, then the guests and Play packages it hosts or reaches. OH's bundle
        // manager lists the host's bundles, never the APK this process runs. Prime Video's MAP
        // library finds its own MapInfoProvider by listing installed packages and reading their
        // providers: it found none, could not make a device serial, DeviceProperties never
        // initialized, and the app's start-up waited on it with a black splash screen.
        List<String> answered = new ArrayList<>();
        String self = SourcePackageRegistry.packageName();
        if (self != null) answered.add(self);
        answered.addAll(GuestPackages.names());
        answered.addAll(InstalledPackages.names());
        for (String play : PLAY_PACKAGES) {
            if (RemotePackages.contains(play)) answered.add(play);
        }
        for (String name : answered) {
            PackageInfo info = getPackageInfo(name, flags, userId);
            if (info != null && listed.add(info.packageName)) result.add(info);
        }
        String json = nativeGetAllBundleInfos((int) flags);
        if (json == null || json.isEmpty()) {
            return new ParceledListSlice<>(result);
        }

        try {
            org.json.JSONArray array = new org.json.JSONArray(json);
            for (int i = 0; i < array.length(); i++) {
                String bundleJson = array.getString(i);
                PackageInfo pi = PackageInfoBuilder.fromBundleInfo(bundleJson);
                if (pi != null && listed.add(pi.packageName)) {
                    result.add(pi);
                }
            }
        } catch (org.json.JSONException e) {
            Log.e(TAG, "getInstalledPackages: JSON parse error", e);
        }

        return new ParceledListSlice<>(result);
    }

    // ========================================================================
    // Category 2: Component Queries
    // ========================================================================

    /**
     * [BRIDGED] getActivityInfo -> BMS.QueryAbilityInfo
     */
    @Override
    public ActivityInfo getActivityInfo(ComponentName component, long flags, int userId) {
        logBridged("getActivityInfo", component.flattenToShortString());
        if (WEB_LINK_BROWSER.equals(component.getPackageName())) {
            return WEB_LINK_ACTIVITY.equals(component.getClassName()) ? webLinkActivityInfo() : null;
        }
        if (SourcePackageRegistry.contains(component.getPackageName())) {
            PackageInfo info = SourcePackageRegistry.packageInfo(component.getPackageName(),
                    flags | android.content.pm.PackageManager.GET_ACTIVITIES);
            if (info != null && info.activities != null) for (ActivityInfo activity : info.activities) {
                if (component.getClassName().equals(activity.name)) return activity;
            }
            return null;
        }
        // Convert ComponentName to Want-style query
        java.util.List<ResolveInfo> remote = adapter.activity.RemoteActivities.query(
                new Intent().setComponent(component), null, flags);
        if (!remote.isEmpty()) return remote.get(0).activityInfo;
        IntentWantConverter.WantParams want = new IntentWantConverter.WantParams();
        want.bundleName = component.getPackageName();
        want.abilityName = IntentWantConverter.abilityNameToClassName(component.getClassName());
        // Actually we need class->ability name conversion
        String abilityName = component.getClassName();
        int lastDot = abilityName.lastIndexOf('.');
        if (lastDot >= 0) {
            abilityName = abilityName.substring(lastDot + 1);
        }
        abilityName += "Ability";

        String wantJson = "{\"bundleName\":\"" + component.getPackageName()
                + "\",\"abilityName\":\"" + abilityName + "\"}";
        String json = nativeQueryAbilityInfos(wantJson, (int) flags);
        if (json == null || json.isEmpty()) {
            return null;
        }

        try {
            org.json.JSONArray array = new org.json.JSONArray(json);
            if (array.length() > 0) {
                org.json.JSONObject abilityJson = array.getJSONObject(0);
                ActivityInfo ai = new ActivityInfo();
                ai.name = IntentWantConverter.abilityNameToClassName(
                    component.getPackageName(), abilityJson.getString("name"));
                ai.packageName = component.getPackageName();
                ai.exported = abilityJson.optBoolean("visible", false);
                return ai;
            }
        } catch (org.json.JSONException e) {
            Log.e(TAG, "getActivityInfo: parse error", e);
        }
        return null;
    }

    /**
     * [BRIDGED] resolveIntent -> BMS.QueryAbilityInfos
     */
    @Override
    public ResolveInfo resolveIntent(Intent intent, String resolvedType, long flags, int userId) {
        logBridged("resolveIntent", intent.toString());
        List<ResolveInfo> results = queryIntentActivities(intent, resolvedType, flags, userId).getList();
        if (results != null && !results.isEmpty()) {
            return results.get(0);
        }
        return null;
    }

    /**
     * [BRIDGED] queryIntentActivities -> BMS.QueryAbilityInfos
     */
    @Override
    public ParceledListSlice<ResolveInfo> queryIntentActivities(Intent intent, String resolvedType,
                                                     long flags, int userId) {
        logBridged("queryIntentActivities", intent.toString());
        // The app's own activities first, matched against their manifest intent filters: OH's
        // bundle manager knows only OH abilities. An intent for the app's own package ends there.
        List<ResolveInfo> result = new ArrayList<>(SourcePackageRegistry.queryActivities(intent, resolvedType, flags));
        String target = intent.getComponent() != null ? intent.getComponent().getPackageName() : intent.getPackage();
        if (target != null && SourcePackageRegistry.contains(target)) {
            return new ParceledListSlice<>(result);
        }
        List<ResolveInfo> outside = ohAbilities(intent, flags);
        outside.addAll(adapter.activity.RemoteActivities.query(intent, resolvedType, flags));
        result.addAll(outside);
        // A web link nothing outside the app handles: the stand-in browser (WEB_LINK_BROWSER).
        if (outside.isEmpty() && looksForBrowser(intent)) result.add(webLinkResolveInfo(flags));
        return new ParceledListSlice<>(result);
    }

    /** OH's abilities an intent resolves to, from its bundle manager: what handles it outside the app. */
    private static List<ResolveInfo> ohAbilities(Intent intent, long flags) {
        List<ResolveInfo> result = new ArrayList<>();
        IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(intent);
        String json = nativeQueryAbilityInfos(buildWantJson(want), (int) flags);
        if (json == null || json.isEmpty()) return result;
        try {
            org.json.JSONArray array = new org.json.JSONArray(json);
            for (int i = 0; i < array.length(); i++) {
                org.json.JSONObject abilityJson = array.getJSONObject(i);
                ResolveInfo ri = new ResolveInfo();
                ri.activityInfo = new ActivityInfo();
                String bundleName = abilityJson.optString("bundleName", "");
                ri.activityInfo.name = IntentWantConverter.abilityNameToClassName(
                    bundleName, abilityJson.getString("name"));
                ri.activityInfo.packageName = bundleName;
                ri.activityInfo.exported = abilityJson.optBoolean("visible", false);
                result.add(ri);
            }
        } catch (org.json.JSONException e) {
            Log.e(TAG, "queryIntentActivities: parse error", e);
        }
        return result;
    }

    /**
     * Whether an OH ability handles the intent: ActivityTaskManagerAdapter asks before it starts
     * anything outside the app, as ActivityStarter resolves an intent before it starts it.
     */
    public static boolean ohHandles(Intent intent) {
        boolean handled = !ohAbilities(intent, 0).isEmpty();
        Log.i(TAG, "ohHandles " + intent + " -> " + handled);
        return handled;
    }

    // ========================================================================
    // Category 3: Permission Queries
    // ========================================================================

    /**
     * [BRIDGED] checkPermission -> AccessTokenKit.VerifyPermission
     */
    @Override
    public int checkPermission(String permName, String pkgName, int userId) {
        logBridged("checkPermission", permName + " for " + pkgName);
        if (RemotePackages.contains(pkgName)) {
            return RemotePackages.holdsPermission(pkgName, permName)
                    ? android.content.pm.PackageManager.PERMISSION_GRANTED
                    : android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        if ("android.permission.POST_NOTIFICATIONS".equals(permName)
                && android.app.ActivityThread.currentPackageName() != null
                && android.app.ActivityThread.currentPackageName().equals(pkgName)) {
            return PermissionManagerAdapter.postNotifications();
        }
        String ohPermission = PermissionMapper.mapToOH(permName);
        return nativeCheckPermission(pkgName, ohPermission);
    }

    /**
     * [BRIDGED] getPackageUid -> BMS.GetUidByBundleName
     */
    @Override
    public int getPackageUid(String packageName, long flags, int userId) {
        logBridged("getPackageUid", packageName);
        if (SourcePackageRegistry.contains(packageName)) return android.os.Process.myUid();
        if (GuestPackages.contains(packageName)) return android.os.Process.myUid();
        int remoteUid = RemotePackages.uidOf(packageName);
        if (remoteUid >= 0) return remoteUid;
        if (RemotePackages.contains(packageName)) return android.os.Process.myUid();
        return nativeGetUidByBundleName(packageName);
    }

    /**
     * [STUB] checkSignatures
     */
    @Override
    public int checkSignatures(String pkg1, String pkg2, int userId) {
        logStub("checkSignatures", pkg1 + " vs " + pkg2);
        return 0;  // SIGNATURE_MATCH
    }

    // ========================================================================
    // Category 4: Feature Queries
    // ========================================================================

    /**
     * [STUB] hasSystemFeature
     */
    @Override
    public boolean hasSystemFeature(String name, int version) {
        logStub("hasSystemFeature", name);
        // A feature is claimed only where its Android API reaches the hardware: an app that is
        // told the hardware exists takes its hardware path without further checks.
        //
        // Cameras as "media.camera" lists them (OhCameraService over OH's cameras): CameraX checks its
        // camera list against these features, and with a back camera claimed and none listed its init
        // retries until a timeout and then fails ("Device reporting less cameras than anticipated").
        // No Bluetooth either. The adapter is present and off (LocalServiceBinders answers
        // the manager service); claimed, the feature sends apps to ACTION_REQUEST_ENABLE,
        // which nothing here answers.
        if ("android.software.webview".equals(name)) {
            return getSideloadedWebViewPackageInfo() != null;
        }
        if (name != null && name.startsWith("android.hardware.camera")
                && adapter.core.OhCameraService.claimedFeatures().contains(name)) {
            return version <= 0;
        }
        // As PackageManagerService answers: claimed, at the version asked for or a later one.
        Integer claimed = name != null ? CLAIMED_FEATURES.get(name) : null;
        if (claimed == null && name != null && adapter.core.LocationManagerAdapter.claimedFeatures().contains(name)) {
            claimed = 0;
        }
        return claimed != null && claimed >= version;
    }

    /*
     * Vulkan as the board's driver provides it: the Mali ICD reports API 1.2.275, reached through
     * the runtime's libvulkan (OH's loader plus VK_KHR_android_surface), where Flutter's Impeller
     * draws. Unclaimed, an app's two halves disagreed: Godot's Java side found no
     * android.hardware.vulkan.version, fell back to an OpenGL view and never handed its engine a
     * window, while the engine found a working libvulkan, chose Vulkan, failed on the null window
     * and then called its renderer through a null pointer (duckrun, playmaker). The level is 0,
     * the minimum; level 1 promises optional features nobody has checked here.
     */
    private static final int VULKAN_API_VERSION = (1 << 22) | (2 << 12);  // VK_MAKE_API_VERSION(0, 1, 2, 0)

    /**
     * Every claimed feature and its version, for hasSystemFeature and getSystemAvailableFeatures. Each is
     * backed by a working service. faketouch comes with the touchscreen, as Android's touchscreen.xml
     * declares both. The microphone is AudioRecord over OH's audio capturer (the host holds OH's microphone
     * permission). Google Play filters apps against this list, implied features included: faketouch for
     * every app, and the microphone for any app requesting RECORD_AUDIO. Location is claimed apart from this list,
     * where OH's location service answers (LocationManagerAdapter.claimedFeatures): any app requesting a location
     * permission needs android.hardware.location on Play, 255 of 982 HK corpus apps.
     */
    private static final java.util.Map<String, Integer> CLAIMED_FEATURES = new java.util.LinkedHashMap<>();
    static {
        CLAIMED_FEATURES.put("android.hardware.touchscreen", 0);
        CLAIMED_FEATURES.put("android.hardware.faketouch", 0);
        CLAIMED_FEATURES.put("android.hardware.microphone", 0);
        CLAIMED_FEATURES.put("android.hardware.wifi", 0);
        // Bluetooth as on a phone whose user has it off: LocalServiceBinders' bluetooth_manager gives apps an adapter
        // in STATE_OFF that refuses enable(). Unclaimed, Play hid every app that asks for Bluetooth ("This app won't
        // work for your device": Telegram, Kwai, DiDi among the HK top apps), and Android has no such device: a phone
        // without the feature has no adapter at all, while Westlake's apps get one.
        CLAIMED_FEATURES.put("android.hardware.bluetooth", 0);
        CLAIMED_FEATURES.put("android.hardware.bluetooth_le", 0);
        // Telephony as on a phone with no SIM in use: TelephonyManager's answers without a "phone" service are
        // Android's own defaults (no SIM, no service), which apps meet on any SIM-less phone. Unclaimed, Google Play
        // registered every Westlake phone as a tablet ("This app is available only for your other devices": Uber, X,
        // Instagram, Waze on a OnePlus 6, 11-30); the D600 showed as a phone only because it registered under its own
        // Android.
        CLAIMED_FEATURES.put("android.hardware.telephony", 0);
        CLAIMED_FEATURES.put("android.hardware.screen.portrait", 0);
        CLAIMED_FEATURES.put("android.hardware.screen.landscape", 0);
        CLAIMED_FEATURES.put("android.hardware.vulkan.version", VULKAN_API_VERSION);
        CLAIMED_FEATURES.put("android.hardware.vulkan.level", 0);
        CLAIMED_FEATURES.put("android.hardware.vulkan.compute", 0);
    }

    // ========================================================================
    // Utility Methods
    // ========================================================================

    private static String buildWantJson(IntentWantConverter.WantParams want) {
        StringBuilder sb = new StringBuilder("{");
        if (want.bundleName != null) {
            sb.append("\"bundleName\":\"").append(want.bundleName).append("\",");
        }
        if (want.abilityName != null) {
            sb.append("\"abilityName\":\"").append(want.abilityName).append("\",");
        }
        if (want.action != null) {
            sb.append("\"action\":\"").append(want.action).append("\",");
        }
        if (want.uri != null) {
            sb.append("\"uri\":\"").append(want.uri).append("\",");
        }
        // Remove trailing comma
        if (sb.charAt(sb.length() - 1) == ',') {
            sb.setLength(sb.length() - 1);
        }
        sb.append("}");
        return sb.toString();
    }

    // An app that asks the same question in a loop must not fill the log with the answer.
    // McDonald's polls getPackageInfo("com.android.vending") ~300 times a second while Play
    // services are absent: one run wrote 59k copies of each trace line and pushed every other
    // process's logs out of the hilog ring, which is where a diagnosis has to come from.
    private static final int TRACE_REPEAT_LIMIT = 3;
    private static final java.util.concurrent.ConcurrentHashMap<String, java.util.concurrent.atomic.AtomicInteger>
            sTraceCounts = new java.util.concurrent.ConcurrentHashMap<>();

    private static boolean traceAllowed(String key) {
        int seen = sTraceCounts.computeIfAbsent(key, unused -> new java.util.concurrent.atomic.AtomicInteger())
                .incrementAndGet();
        if (seen <= TRACE_REPEAT_LIMIT) {
            return true;
        }
        // One note per key that the rest are suppressed, then silence.
        return false;
    }

    private void logBridged(String method, String detail) {
        String key = "B:" + method + ":" + detail;
        if (traceAllowed(key)) {
            Log.d(TAG, "[BRIDGED] " + method + ": " + detail);
        } else if (sTraceCounts.get(key).get() == TRACE_REPEAT_LIMIT + 1) {
            Log.d(TAG, "[BRIDGED] " + method + ": " + detail + " (repeats suppressed)");
        }
    }

    private void logStub(String method, String detail) {
        String key = "S:" + method + ":" + detail;
        if (traceAllowed(key)) {
            Log.d(TAG, "[STUB] " + method + ": " + detail);
        } else if (sTraceCounts.get(key).get() == TRACE_REPEAT_LIMIT + 1) {
            Log.d(TAG, "[STUB] " + method + ": " + detail + " (repeats suppressed)");
        }
    }


    // === AUTO-GENERATED STUBS (generate_pma_stubs.py, 2026-04-11) ===
    // These satisfy IPackageManager.Stub's abstract contract. They log
    // and return safe defaults. Replace with [BRIDGED] OH BMS routing when
    // needed per use-case. Not runtime stubs in the 禁止用 stub 回避问题 sense —
    // these are Java compile-satisfaction stubs; the real work happens
    // at the adapter JNI layer in oh_bundle_mgr_client.cpp.

    @Override
    public void checkPackageStartable(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        logStub("checkPackageStartable", "");
    }


    @Override
    public boolean isPackageAvailable(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        // Installed, and neither hidden nor suspended, which no package here is.
        return arg0 != null && getPackageInfo(arg0, 0, arg1) != null;
    }


    @Override
    public android.content.pm.PackageInfo getPackageInfoVersioned(android.content.pm.VersionedPackage arg0, long arg1, int arg2) throws android.os.RemoteException {
        // PackageManager.getPackageInfo(VersionedPackage, flags): the installed package if it is that version,
        // or any version with VERSION_CODE_HIGHEST. It answered null for every package.
        if (arg0 == null) return null;
        PackageInfo info = getPackageInfo(arg0.getPackageName(), arg1, arg2);
        long wanted = arg0.getLongVersionCode();
        return info != null && (wanted == android.content.pm.PackageManager.VERSION_CODE_HIGHEST
                || wanted == info.getLongVersionCode()) ? info : null;
    }


    @Override
    public int[] getPackageGids(java.lang.String arg0, long arg1, int arg2) throws android.os.RemoteException {
        // No permission here maps to a supplementary group: an installed package has none, an unknown one null.
        return arg0 != null && getPackageInfo(arg0, 0, arg2) != null ? new int[0] : null;
    }


    @Override
    public java.lang.String[] currentToCanonicalPackageNames(java.lang.String[] arg0) throws android.os.RemoteException {
        // No package here was renamed (original-package), so each name is its own: an array as long as the
        // one asked about, as Android answers. ApplicationPackageManager hands the result to the app as is.
        return arg0 == null ? null : arg0.clone();
    }


    @Override
    public java.lang.String[] canonicalToCurrentPackageNames(java.lang.String[] arg0) throws android.os.RemoteException {
        // See currentToCanonicalPackageNames.
        return arg0 == null ? null : arg0.clone();
    }


    @Override
    public int getTargetSdkVersion(java.lang.String arg0) throws android.os.RemoteException {
        logStub("getTargetSdkVersion", "");
        return 0;
    }


    @Override
    public boolean activitySupportsIntentAsUser(android.content.ComponentName arg0, android.content.Intent arg1, java.lang.String arg2, int arg3) throws android.os.RemoteException {
        logStub("activitySupportsIntentAsUser", "");
        return false;
    }


    @Override
    public android.content.pm.ActivityInfo getReceiverInfo(android.content.ComponentName arg0, long arg1, int arg2) throws android.os.RemoteException {
        if (SourcePackageRegistry.contains(arg0.getPackageName())) {
            PackageInfo info = SourcePackageRegistry.packageInfo(arg0.getPackageName(),
                    arg1 | android.content.pm.PackageManager.GET_RECEIVERS);
            if (info != null && info.receivers != null) for (ActivityInfo receiver : info.receivers) {
                if (arg0.getClassName().equals(receiver.name)) return receiver;
            }
            return null;
        }
        logStub("getReceiverInfo", "");
        return null;
    }


    @Override
    public android.content.pm.ServiceInfo getServiceInfo(android.content.ComponentName arg0, long arg1, int arg2) throws android.os.RemoteException {
        logBridged("getServiceInfo", String.valueOf(arg0));
        if (SourcePackageRegistry.contains(arg0.getPackageName())) {
            PackageInfo info = SourcePackageRegistry.packageInfo(arg0.getPackageName(),
                    arg1 | android.content.pm.PackageManager.GET_SERVICES);
            if (info != null && info.services != null) for (ServiceInfo service : info.services) {
                if (arg0.getClassName().equals(service.name)) {
                    System.err.println("[SOURCE-PM] getServiceInfo HIT " + arg0.getClassName()
                            + " flags=0x" + Long.toHexString(arg1)
                            + " meta=" + (service.metaData == null ? -1 : service.metaData.size()));
                    return service;
                }
            }
            System.err.println("[SOURCE-PM] getServiceInfo MISS " + arg0
                    + " flags=0x" + Long.toHexString(arg1)
                    + " services=" + (info == null ? "null-info"
                            : (info.services == null ? "null" : String.valueOf(info.services.length))));
            return null;
        }
        if (GuestPackages.contains(arg0.getPackageName())) return GuestPackages.serviceInfo(arg0, arg1);
        if (RemotePackages.contains(arg0.getPackageName())) return RemotePackages.serviceInfo(arg0, arg1);
        return ServiceInfoResolver.resolve(arg0, arg1);
    }


    @Override
    public android.content.pm.ProviderInfo getProviderInfo(android.content.ComponentName arg0, long arg1, int arg2) throws android.os.RemoteException {
        logBridged("getProviderInfo", String.valueOf(arg0));
        if (SourcePackageRegistry.contains(arg0.getPackageName())) {
            PackageInfo info = SourcePackageRegistry.packageInfo(arg0.getPackageName(),
                    arg1 | android.content.pm.PackageManager.GET_PROVIDERS);
            if (info != null && info.providers != null) for (ProviderInfo provider : info.providers) {
                if (arg0.getClassName().equals(provider.name)) return provider;
            }
            return null;
        }
        if (GuestPackages.contains(arg0.getPackageName())) return GuestPackages.providerInfo(arg0, arg1);
        if (RemotePackages.contains(arg0.getPackageName())) return RemotePackages.providerInfo(arg0, arg1);
        return ProviderInfoResolver.resolve(arg0, arg1);
    }


    @Override
    public boolean isProtectedBroadcast(java.lang.String arg0) throws android.os.RemoteException {
        logStub("isProtectedBroadcast", "");
        return false;
    }


    @Override
    public int checkUidSignatures(int arg0, int arg1) throws android.os.RemoteException {
        logStub("checkUidSignatures", "");
        return 0;
    }


    @Override
    public java.util.List<java.lang.String> getAllPackages() throws android.os.RemoteException {
        logStub("getAllPackages", "");
        return null;
    }


    @Override
    public java.lang.String[] getPackagesForUid(int arg0) throws android.os.RemoteException {
        String sourcePackage = SourcePackageRegistry.packageForUid(arg0);
        if (sourcePackage != null) {
            // In the shared Play services process, the packages whose code runs there under its uid
            // too (Companion's asset module service), as a uid shared by several packages answers.
            java.util.List<String> code = arg0 == android.os.Process.myUid()
                    ? GuestPackages.codePackages() : java.util.Collections.<String>emptyList();
            java.util.List<String> all = new java.util.ArrayList<>();
            all.add(sourcePackage);
            for (String name : code) if (!all.contains(name)) all.add(name);
            return all.toArray(new String[0]);
        }
        String remotePackage = RemotePackages.packageForUid(arg0);
        if (remotePackage != null) return new String[] {remotePackage};
        logStub("getPackagesForUid", "");
        return null;
    }


    @Override
    public java.lang.String getNameForUid(int arg0) throws android.os.RemoteException {
        String sourcePackage = SourcePackageRegistry.packageForUid(arg0);
        if (sourcePackage != null) return sourcePackage;
        String remotePackage = RemotePackages.packageForUid(arg0);
        if (remotePackage != null) return remotePackage;
        logStub("getNameForUid", "");
        return null;
    }


    @Override
    public java.lang.String[] getNamesForUids(int[] arg0) throws android.os.RemoteException {
        // One name per uid, null for a uid no package has, as Android answers.
        if (arg0 == null) return null;
        String[] names = new String[arg0.length];
        for (int i = 0; i < arg0.length; i++) names[i] = getNameForUid(arg0[i]);
        return names;
    }


    @Override
    public int getUidForSharedUser(java.lang.String arg0) throws android.os.RemoteException {
        logStub("getUidForSharedUser", "");
        return 0;
    }


    @Override
    public int getFlagsForUid(int arg0) throws android.os.RemoteException {
        logStub("getFlagsForUid", "");
        return 0;
    }


    @Override
    public int getPrivateFlagsForUid(int arg0) throws android.os.RemoteException {
        logStub("getPrivateFlagsForUid", "");
        return 0;
    }


    @Override
    public boolean isUidPrivileged(int arg0) throws android.os.RemoteException {
        logStub("isUidPrivileged", "");
        return false;
    }


    @Override
    public android.content.pm.ResolveInfo findPersistentPreferredActivity(android.content.Intent arg0, int arg1) throws android.os.RemoteException {
        logStub("findPersistentPreferredActivity", "");
        return null;
    }


    @Override
    public boolean canForwardTo(android.content.Intent arg0, java.lang.String arg1, int arg2, int arg3) throws android.os.RemoteException {
        logStub("canForwardTo", "");
        return false;
    }


    @Override
    public android.content.pm.ParceledListSlice queryIntentActivityOptions(android.content.ComponentName arg0, android.content.Intent[] arg1, java.lang.String[] arg2, android.content.Intent arg3, java.lang.String arg4, long arg5, int arg6) throws android.os.RemoteException {
        logStub("queryIntentActivityOptions", "");
        return null;
    }


    @Override
    public android.content.pm.ParceledListSlice queryIntentReceivers(android.content.Intent arg0, java.lang.String arg1, long arg2, int arg3) throws android.os.RemoteException {
        // The app's own receivers, matched against their manifest intent filters.
        return new android.content.pm.ParceledListSlice<>(SourcePackageRegistry.queryReceivers(arg0, arg1, arg2));
    }


    @Override
    public android.content.pm.ResolveInfo resolveService(android.content.Intent arg0, java.lang.String arg1, long arg2, int arg3) throws android.os.RemoteException {
        java.util.List<android.content.pm.ResolveInfo> found = SourcePackageRegistry.queryServices(arg0, arg1, arg2);
        if (found.isEmpty()) found = GuestPackages.queryServices(arg0, arg1, arg2);
        if (found.isEmpty()) found = RemotePackages.queryServices(arg0, arg1, arg2);
        return found.isEmpty() ? null : found.get(0);
    }


    @Override
    public android.content.pm.ParceledListSlice queryIntentServices(android.content.Intent arg0, java.lang.String arg1, long arg2, int arg3) throws android.os.RemoteException {
        // The app's own services, matched against their manifest intent filters, then the guests'.
        java.util.List<android.content.pm.ResolveInfo> found = SourcePackageRegistry.queryServices(arg0, arg1, arg2);
        found.addAll(GuestPackages.queryServices(arg0, arg1, arg2));
        found.addAll(RemotePackages.queryServices(arg0, arg1, arg2));
        return new android.content.pm.ParceledListSlice<>(found);
    }


    @Override
    public android.content.pm.ParceledListSlice queryIntentContentProviders(android.content.Intent arg0, java.lang.String arg1, long arg2, int arg3) throws android.os.RemoteException {
        logStub("queryIntentContentProviders", "");
        return null;
    }


    @Override
    public android.os.ParcelFileDescriptor getAppMetadataFd(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        logStub("getAppMetadataFd", "");
        return null;
    }


    @Override
    public android.content.pm.ParceledListSlice getPackagesHoldingPermissions(java.lang.String[] arg0, long arg1, int arg2) throws android.os.RemoteException {
        logStub("getPackagesHoldingPermissions", "");
        return null;
    }


    @Override
    public android.content.pm.ParceledListSlice getInstalledApplications(long flags, int userId) throws android.os.RemoteException {
        // The applications of the packages getInstalledPackages lists, the app itself first: Android
        // lists the caller here too, and 352 of the HK top 1000 call this.
        logBridged("getInstalledApplications", "flags=" + flags);
        List<ApplicationInfo> result = new ArrayList<>();
        for (PackageInfo info : getInstalledPackages(flags, userId).getList()) {
            if (info.applicationInfo != null) result.add(info.applicationInfo);
        }
        return new ParceledListSlice<>(result);
    }


    @Override
    public android.content.pm.ParceledListSlice getPersistentApplications(int arg0) throws android.os.RemoteException {
        logStub("getPersistentApplications", "");
        return null;
    }


    /**
     * Providers resolve themselves by authority here, not by ComponentName.
     *
     * androidx FileProvider.parsePathStrategy calls resolveContentProvider(authority,
     * GET_META_DATA) and throws IllegalArgumentException("Couldn't find meta-data for provider
     * with authority ...") when it gets null. Newer androidx does that from attachInfo, so the
     * throw lands during handleBindApplication and takes the whole binding down before any
     * activity starts — markor and anki both died there with no other gap in front of it.
     *
     * The component-keyed path (ProviderInfoResolver) already builds these entries from the APK
     * manifest with authority and metaData filled in. This is the same set, keyed the other way.
     */
    @Override
    public android.content.pm.ProviderInfo resolveContentProvider(java.lang.String authority, long flags, int userId) throws android.os.RemoteException {
        android.content.pm.ProviderInfo guest = GuestPackages.resolveProvider(authority, flags);
        if (guest != null) return guest;
        android.content.pm.ProviderInfo remote = RemotePackages.resolveProvider(authority, flags);
        if (remote != null) return remote;
        String packageName = SourcePackageRegistry.packageForUid(android.os.Process.myUid());
        if (authority == null || authority.isEmpty() || packageName == null) {
            logStub("resolveContentProvider", "");
            return null;
        }
        for (android.content.pm.ProviderInfo info : getProvidersForPackage(packageName)) {
            if (info == null || info.authority == null) continue;
            // android:authorities is a semicolon-separated list; any segment names the provider.
            for (String declared : info.authority.split(";")) {
                if (!authority.equals(declared.trim())) continue;
                System.err.println("[WESTLAKE-PM] resolveContentProvider " + authority
                        + " -> " + info.name
                        + " metadata=" + (info.metaData != null ? info.metaData.size() : 0));
                return info;
            }
        }
        System.err.println("[WESTLAKE-PM] resolveContentProvider not found: " + authority);
        return null;
    }


    @Override
    public void querySyncProviders(java.util.List<java.lang.String> arg0, java.util.List<android.content.pm.ProviderInfo> arg1) throws android.os.RemoteException {
        logStub("querySyncProviders", "");
    }


    /**
     * [BRIDGED] queryContentProviders — 2026-04-30 P2-B real implementation.
     * Reads provider list from on-demand parsed APK manifest (via
     * nativeParseApkManifestJson). Result returned as ParceledListSlice<ProviderInfo>.
     *
     * Spec: doc/ability_manager_ipc_adapter_design.html §1.1.4.6
     *
     * @param processName  filter by ApplicationInfo.processName, or null = all
     * @param uid          UID filter (ignored — all providers belong to one UID)
     * @param flags        PackageManager.* flags (currently ignored)
     * @param metaDataKey  metadata filter (ignored)
     */
    @Override
    public android.content.pm.ParceledListSlice queryContentProviders(
            java.lang.String processName, int uid, long flags, java.lang.String metaDataKey)
            throws android.os.RemoteException {
        logBridged("queryContentProviders",
                "process=" + processName + " uid=" + uid + " flags=" + flags);
        java.util.List<android.content.pm.ProviderInfo> result = new java.util.ArrayList<>();
        // The app's own uid is the host's, so the walk below would answer for the host's OH bundle;
        // the app's providers come from its manifest, filtered as Android filters them. With no
        // process name Android ignores the uid and answers every provider the caller can see, which
        // here are the app's own.
        String self = SourcePackageRegistry.packageName();
        if (self != null && (processName == null || uid == android.os.Process.myUid())) {
            long asked = (metaDataKey != null ? flags | android.content.pm.PackageManager.GET_META_DATA : flags)
                    | android.content.pm.PackageManager.GET_PROVIDERS;
            List<PackageInfo> packages = new ArrayList<>();
            packages.add(SourcePackageRegistry.packageInfo(self, asked));
            if (processName == null) {
                for (String guest : GuestPackages.names()) packages.add(GuestPackages.packageInfo(guest, asked));
            }
            for (PackageInfo info : packages) {
                if (info == null || info.providers == null) continue;
                for (ProviderInfo provider : info.providers) {
                    if (processName != null && !processName.equals(provider.processName)) continue;
                    if (metaDataKey != null
                            && (provider.metaData == null || !provider.metaData.containsKey(metaDataKey))) {
                        continue;
                    }
                    result.add(provider);
                }
            }
            return new android.content.pm.ParceledListSlice<>(result);
        }
        try {
            // Resolve packageName from UID. The caller may pass uid or processName;
            // we walk all installed packages and pick by uid match.
            String packageName = null;
            String allBundlesJson = nativeGetAllBundleInfos(0);
            if (allBundlesJson != null && !allBundlesJson.isEmpty()) {
                org.json.JSONArray arr = new org.json.JSONArray(allBundlesJson);
                for (int i = 0; i < arr.length(); i++) {
                    String bundleJson = arr.getString(i);
                    org.json.JSONObject obj = new org.json.JSONObject(bundleJson);
                    int bundleUid = obj.optInt("uid", -1);
                    String name = obj.optString("name", "");
                    if (bundleUid == uid && !name.isEmpty()) {
                        packageName = name;
                        break;
                    }
                }
            }
            if (packageName == null) {
                Log.d(TAG, "queryContentProviders: no package found for uid=" + uid);
                return new android.content.pm.ParceledListSlice<>(result);
            }
            collectProvidersForPackage(packageName, processName, result);
        } catch (Throwable t) {
            Log.e(TAG, "queryContentProviders failed", t);
        }
        return new android.content.pm.ParceledListSlice<>(result);
    }

    /**
     * Public helper — collect ContentProvider list for a package by name.
     * Used by AppSchedulerBridge to populate AppBindData.providers at bindApplication.
     */
    public static java.util.List<android.content.pm.ProviderInfo>
            getProvidersForPackage(String packageName) {
        java.util.List<android.content.pm.ProviderInfo> out = new java.util.ArrayList<>();
        collectProvidersForPackage(packageName, null, out);
        return out;
    }

    private static void collectProvidersForPackage(String packageName,
            String processFilter,
            java.util.List<android.content.pm.ProviderInfo> out) {
        if (SourcePackageRegistry.contains(packageName)) {
            // Every provider, disabled ones too, in manifest order: PackageManager gives each authority
            // to the first provider that declares it, enabled or not, and installs a provider only
            // under the authorities it won; one left with none is never installed
            // (ComponentResolver.addProvidersLocked: "Skipping provider name ...: name already used").
            // Quitter declares a disabled androidx WorkManagerInitializer and then a Flutter plugin's
            // provider for the same authority, whose class R8 removed: installing the second failed
            // the bind with ClassNotFoundException, where Android never instantiates it.
            PackageInfo info = SourcePackageRegistry.packageInfo(packageName,
                    android.content.pm.PackageManager.GET_PROVIDERS
                    | android.content.pm.PackageManager.GET_META_DATA
                    | android.content.pm.PackageManager.MATCH_DISABLED_COMPONENTS);
            java.util.Set<String> claimed = new java.util.HashSet<>();
            if (info != null && info.providers != null) for (ProviderInfo provider : info.providers) {
                String won = null;
                for (String authority : provider.authority != null ? provider.authority.split(";") : new String[0]) {
                    if (authority.isEmpty() || !claimed.add(authority)) continue;
                    won = won == null ? authority : won + ";" + authority;
                }
                boolean enabled = provider.enabled
                        && (provider.applicationInfo == null || provider.applicationInfo.enabled);
                if (!enabled) continue;
                if (won == null) {
                    System.err.println("[WESTLAKE-PM] skipping provider " + provider.name
                            + ": authority " + provider.authority + " already used");
                    continue;
                }
                provider.authority = won;
                if (processFilter == null || processFilter.equals(provider.processName)) out.add(provider);
            }
            return;
        }
        String json = getApkManifestJson(packageName);
        if (json == null || json.isEmpty()) return;
        try {
            org.json.JSONObject manifest = new org.json.JSONObject(json);
            org.json.JSONArray provs = manifest.optJSONArray("providers");
            if (provs == null) return;

            // Build a single ApplicationInfo for all providers — they share
            // packageName/uid/dataDir from the host package.
            android.content.pm.ApplicationInfo appInfoTmpl =
                    new android.content.pm.ApplicationInfo();
            appInfoTmpl.packageName = packageName;
            appInfoTmpl.processName = packageName;
            appInfoTmpl.dataDir = "/data/data/" + packageName;
            appInfoTmpl.sourceDir =
                    "/system/app/" + packageName + "/" + packageName + ".apk";
            appInfoTmpl.publicSourceDir = appInfoTmpl.sourceDir;
            appInfoTmpl.enabled = true;

            for (int i = 0; i < provs.length(); i++) {
                org.json.JSONObject p = provs.getJSONObject(i);
                String procName = p.optString("processName", "");
                if (procName.isEmpty()) procName = packageName;
                if (processFilter != null && !processFilter.isEmpty()
                        && !processFilter.equals(procName)) {
                    continue;
                }
                android.content.pm.ProviderInfo pi = new android.content.pm.ProviderInfo();
                pi.name = p.optString("name", "");
                pi.packageName = packageName;
                pi.processName = procName;
                pi.authority = p.optString("authorities", "");
                pi.exported = p.optBoolean("exported", false);
                pi.readPermission = nullIfEmpty(p.optString("readPermission", ""));
                pi.writePermission = nullIfEmpty(p.optString("writePermission", ""));
                pi.grantUriPermissions = p.optBoolean("grantUriPermissions", false);
                pi.multiprocess = p.optBoolean("multiprocess", false);
                pi.initOrder = p.optInt("initOrder", 0);
                pi.applicationInfo = appInfoTmpl;
                pi.flags = 0;
                pi.enabled = true;
                org.json.JSONObject meta = p.optJSONObject("metaData");
                if (meta != null) {
                    android.os.Bundle bundle = new android.os.Bundle();
                    java.util.Iterator<String> keys = meta.keys();
                    while (keys.hasNext()) {
                        String key = keys.next();
                        bundle.putString(key, meta.optString(key, ""));
                    }
                    pi.metaData = bundle;
                }
                out.add(pi);
            }
            Log.i(TAG, "collectProvidersForPackage: " + packageName
                    + " -> " + out.size() + " providers");
        } catch (Throwable t) {
            Log.e(TAG, "collectProvidersForPackage failed for " + packageName, t);
        }
    }

    private static String nullIfEmpty(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }


    @Override
    public android.content.pm.InstrumentationInfo getInstrumentationInfoAsUser(android.content.ComponentName arg0, int arg1, int arg2) throws android.os.RemoteException {
        logStub("getInstrumentationInfoAsUser", "");
        return null;
    }


    @Override
    public android.content.pm.ParceledListSlice queryInstrumentationAsUser(java.lang.String arg0, int arg1, int arg2) throws android.os.RemoteException {
        logStub("queryInstrumentationAsUser", "");
        return null;
    }


    @Override
    public void finishPackageInstall(int arg0, boolean arg1) throws android.os.RemoteException {
        logStub("finishPackageInstall", "");
    }


    @Override
    public void setInstallerPackageName(java.lang.String arg0, java.lang.String arg1) throws android.os.RemoteException {
        logStub("setInstallerPackageName", "");
    }


    @Override
    public void relinquishUpdateOwnership(java.lang.String arg0) throws android.os.RemoteException {
        logStub("relinquishUpdateOwnership", "");
    }


    @Override
    public void setApplicationCategoryHint(java.lang.String arg0, int arg1, java.lang.String arg2) throws android.os.RemoteException {
        logStub("setApplicationCategoryHint", "");
    }


    /**
     * PackageManager.deletePackage (DELETE_PACKAGES, which no Westlake app holds): an uninstall the user confirms, of a
     * package an installer published here (InstallerSessions.uninstall). The outcome goes to the observer.
     */
    @Override
    public void deletePackageAsUser(java.lang.String packageName, int versionCode, android.content.pm.IPackageDeleteObserver observer, int userId, int flags) throws android.os.RemoteException {
        logBridged("deletePackageAsUser", packageName);
        InstallerSessions.uninstall(packageName, versionCode, android.app.ActivityThread.currentPackageName(), (code, message) -> {
            try {
                if (observer != null) observer.packageDeleted(packageName, code);
            } catch (android.os.RemoteException | RuntimeException ignored) {
            }
        });
    }


    @Override
    public void deletePackageVersioned(android.content.pm.VersionedPackage target, android.content.pm.IPackageDeleteObserver2 observer, int userId, int flags) throws android.os.RemoteException {
        logBridged("deletePackageVersioned", target.getPackageName());
        InstallerSessions.uninstall(target.getPackageName(), target.getLongVersionCode(),
                android.app.ActivityThread.currentPackageName(), (code, message) -> {
            try {
                if (observer != null) observer.onPackageDeleted(target.getPackageName(), code, message);
            } catch (android.os.RemoteException | RuntimeException ignored) {
            }
        });
    }


    @Override
    public void deleteExistingPackageAsUser(android.content.pm.VersionedPackage arg0, android.content.pm.IPackageDeleteObserver2 arg1, int arg2) throws android.os.RemoteException {
        logStub("deleteExistingPackageAsUser", "");
    }


    /*
     * The installer of the launched app is the Play Store (com.android.vending), as for an app installed
     * from Google Play, which is where the apps run here come from. The Play Store is installed (the
     * microG Companion, or the Play Store guest beside shared Play services), so the name resolves.
     * Packages installed with the system image report no installer, as on a phone.
     *
     * A host answers the same for the apps connected to it (RemotePackages clients): each is the launched
     * app of its own process, and the Play Store host must see what that app sees of itself. Asked about a
     * client, it got null, and the Play Store judged the app not installed from Play: split installs failed
     * with APP_NOT_OWNED (-15) and every asset pack was "unavailable".
     */
    private static final String PLAY_STORE_PACKAGE = "com.android.vending";

    /** Whether a package is presented as installed by the Play Store: this process's app or a client's. */
    private static boolean installedByPlayStore(String packageName) {
        return packageName != null
                && (SourcePackageRegistry.contains(packageName) || RemotePackages.uidOf(packageName) >= 0);
    }

    @Override
    public java.lang.String getInstallerPackageName(java.lang.String arg0) throws android.os.RemoteException {
        // A package an installer published here: what its install record says (ADR-0006 decision 4).
        if (arg0 != null && InstalledPackages.contains(arg0)) return InstalledPackages.recorded(arg0, "installer");
        if (installedByPlayStore(arg0)) return PLAY_STORE_PACKAGE;
        logStub("getInstallerPackageName", arg0 == null ? "" : arg0);
        return null;
    }


    @Override
    public android.content.pm.InstallSourceInfo getInstallSourceInfo(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        // ApplicationPackageManager turns null into NameNotFoundException, which told apps their
        // own package was not installed: package_info_plus failed with PlatformException(Name not
        // found, <package>) and FOSS Warn, mucke and Cardabase stopped at startup. The launched app
        // reports what PackageManagerService records for a Play Store install on Android 14 and
        // later: the Play Store initiated and installed it, owns its updates, and the source is a
        // store. Its signing info stays unknown (null), which Android also reports when it has none.
        // A package an installer published here answers from its install record instead: the installer that
        // committed the session initiated and installed it, the update owner is the one the commit settled, and the
        // source is what the installer declared (ADR-0006 decision 4).
        if (arg0 != null && InstalledPackages.contains(arg0)) {
            String installer = InstalledPackages.recorded(arg0, "installer");
            String source = InstalledPackages.recorded(arg0, "packageSource");
            return new android.content.pm.InstallSourceInfo(installer, null, null, installer,
                    InstalledPackages.recorded(arg0, InstallerSessions.UPDATE_OWNER),
                    source != null ? Integer.parseInt(source) : android.content.pm.PackageInstaller.PACKAGE_SOURCE_UNSPECIFIED);
        }
        if (installedByPlayStore(arg0)) {
            return new android.content.pm.InstallSourceInfo(PLAY_STORE_PACKAGE, null, null, PLAY_STORE_PACKAGE,
                    PLAY_STORE_PACKAGE, android.content.pm.PackageInstaller.PACKAGE_SOURCE_STORE);
        }
        logStub("getInstallSourceInfo", arg0 == null ? "" : arg0);
        return null;
    }


    @Override
    public void resetApplicationPreferences(int arg0) throws android.os.RemoteException {
        logStub("resetApplicationPreferences", "");
    }


    @Override
    public android.content.pm.ResolveInfo getLastChosenActivity(android.content.Intent arg0, java.lang.String arg1, int arg2) throws android.os.RemoteException {
        logStub("getLastChosenActivity", "");
        return null;
    }


    @Override
    public void setLastChosenActivity(android.content.Intent arg0, java.lang.String arg1, int arg2, android.content.IntentFilter arg3, int arg4, android.content.ComponentName arg5) throws android.os.RemoteException {
        logStub("setLastChosenActivity", "");
    }


    @Override
    public void addPreferredActivity(android.content.IntentFilter arg0, int arg1, android.content.ComponentName[] arg2, android.content.ComponentName arg3, int arg4, boolean arg5) throws android.os.RemoteException {
        logStub("addPreferredActivity", "");
    }


    @Override
    public void replacePreferredActivity(android.content.IntentFilter arg0, int arg1, android.content.ComponentName[] arg2, android.content.ComponentName arg3, int arg4) throws android.os.RemoteException {
        logStub("replacePreferredActivity", "");
    }


    @Override
    public void clearPackagePreferredActivities(java.lang.String arg0) throws android.os.RemoteException {
        logStub("clearPackagePreferredActivities", "");
    }


    @Override
    public int getPreferredActivities(java.util.List<android.content.IntentFilter> arg0, java.util.List<android.content.ComponentName> arg1, java.lang.String arg2) throws android.os.RemoteException {
        logStub("getPreferredActivities", "");
        return 0;
    }


    @Override
    public void addPersistentPreferredActivity(android.content.IntentFilter arg0, android.content.ComponentName arg1, int arg2) throws android.os.RemoteException {
        logStub("addPersistentPreferredActivity", "");
    }


    @Override
    public void clearPackagePersistentPreferredActivities(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        logStub("clearPackagePersistentPreferredActivities", "");
    }


    @Override
    public void clearPersistentPreferredActivity(android.content.IntentFilter arg0, int arg1) throws android.os.RemoteException {
        logStub("clearPersistentPreferredActivity", "");
    }


    @Override
    public void addCrossProfileIntentFilter(android.content.IntentFilter arg0, java.lang.String arg1, int arg2, int arg3, int arg4) throws android.os.RemoteException {
        logStub("addCrossProfileIntentFilter", "");
    }


    @Override
    public boolean removeCrossProfileIntentFilter(android.content.IntentFilter arg0, java.lang.String arg1, int arg2, int arg3, int arg4) throws android.os.RemoteException {
        logStub("removeCrossProfileIntentFilter", "");
        return false;
    }


    @Override
    public void clearCrossProfileIntentFilters(int arg0, java.lang.String arg1) throws android.os.RemoteException {
        logStub("clearCrossProfileIntentFilters", "");
    }


    @Override
    public java.lang.String[] setDistractingPackageRestrictionsAsUser(java.lang.String[] arg0, int arg1, int arg2) throws android.os.RemoteException {
        logStub("setDistractingPackageRestrictionsAsUser", "");
        return null;
    }



    public java.lang.String[] setPackagesSuspendedAsUser(java.lang.String[] arg0, boolean arg1, android.os.PersistableBundle arg2, android.os.PersistableBundle arg3, android.content.pm.SuspendDialogInfo arg4, java.lang.String arg5, int arg6) throws android.os.RemoteException {
        logStub("setPackagesSuspendedAsUser", "");
        return null;
    }


    @Override
    public java.lang.String[] getUnsuspendablePackagesForUser(java.lang.String[] arg0, int arg1) throws android.os.RemoteException {
        logStub("getUnsuspendablePackagesForUser", "");
        return null;
    }


    @Override
    public boolean isPackageSuspendedForUser(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        logStub("isPackageSuspendedForUser", "");
        return false;
    }


    @Override
    public android.os.Bundle getSuspendedPackageAppExtras(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        logStub("getSuspendedPackageAppExtras", "");
        return null;
    }


    @Override
    public byte[] getPreferredActivityBackup(int arg0) throws android.os.RemoteException {
        logStub("getPreferredActivityBackup", "");
        return null;
    }


    @Override
    public void restorePreferredActivities(byte[] arg0, int arg1) throws android.os.RemoteException {
        logStub("restorePreferredActivities", "");
    }


    @Override
    public byte[] getDefaultAppsBackup(int arg0) throws android.os.RemoteException {
        logStub("getDefaultAppsBackup", "");
        return null;
    }


    @Override
    public void restoreDefaultApps(byte[] arg0, int arg1) throws android.os.RemoteException {
        logStub("restoreDefaultApps", "");
    }


    @Override
    public byte[] getDomainVerificationBackup(int arg0) throws android.os.RemoteException {
        logStub("getDomainVerificationBackup", "");
        return null;
    }


    @Override
    public void restoreDomainVerification(byte[] arg0, int arg1) throws android.os.RemoteException {
        logStub("restoreDomainVerification", "");
    }


    @Override
    public android.content.ComponentName getHomeActivities(java.util.List<android.content.pm.ResolveInfo> arg0) throws android.os.RemoteException {
        logStub("getHomeActivities", "");
        return null;
    }


    @Override
    public void setHomeActivity(android.content.ComponentName arg0, int arg1) throws android.os.RemoteException {
        logStub("setHomeActivity", "");
    }


    @Override
    public void overrideLabelAndIcon(android.content.ComponentName arg0, java.lang.String arg1, int arg2, int arg3) throws android.os.RemoteException {
        logStub("overrideLabelAndIcon", "");
    }


    @Override
    public void restoreLabelAndIcon(android.content.ComponentName arg0, int arg1) throws android.os.RemoteException {
        logStub("restoreLabelAndIcon", "");
    }


    // The app's own component states, kept as Android keeps them (ComponentStates).
    @Override
    public void setComponentEnabledSetting(android.content.ComponentName component, int newState, int flags, int userId,
            java.lang.String callingPackage) throws android.os.RemoteException {
        if (component == null) return;
        ComponentStates.apply(java.util.Collections.singletonList(
                new android.content.pm.PackageManager.ComponentEnabledSetting(component, newState, flags)));
    }


    @Override
    public void setComponentEnabledSettings(java.util.List<android.content.pm.PackageManager.ComponentEnabledSetting> settings,
            int userId, java.lang.String callingPackage) throws android.os.RemoteException {
        if (settings == null || settings.isEmpty()) return;
        ComponentStates.apply(settings);
    }


    @Override
    public int getComponentEnabledSetting(android.content.ComponentName component, int userId)
            throws android.os.RemoteException {
        if (component == null) return android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DEFAULT;
        if (component.getPackageName().equals(SourcePackageRegistry.packageName())) return ComponentStates.get(component);
        // Another package's states are kept in its own process; this one knows only their manifests.
        logStub("getComponentEnabledSetting", component.getPackageName());
        return android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DEFAULT;
    }


    @Override
    public void setApplicationEnabledSetting(java.lang.String arg0, int arg1, int arg2, int arg3, java.lang.String arg4) throws android.os.RemoteException {
        logStub("setApplicationEnabledSetting", "");
    }


    @Override
    public int getApplicationEnabledSetting(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        logStub("getApplicationEnabledSetting", "");
        return 0;
    }


    @Override
    public void logAppProcessStartIfNeeded(java.lang.String arg0, java.lang.String arg1, int arg2, java.lang.String arg3, java.lang.String arg4, int arg5) throws android.os.RemoteException {
        logStub("logAppProcessStartIfNeeded", "");
    }


    @Override
    public void flushPackageRestrictionsAsUser(int arg0) throws android.os.RemoteException {
        logStub("flushPackageRestrictionsAsUser", "");
    }


    @Override
    public void setPackageStoppedState(java.lang.String arg0, boolean arg1, int arg2) throws android.os.RemoteException {
        logStub("setPackageStoppedState", "");
    }


    @Override
    public void freeStorageAndNotify(java.lang.String arg0, long arg1, int arg2, android.content.pm.IPackageDataObserver arg3) throws android.os.RemoteException {
        logStub("freeStorageAndNotify", "");
    }


    @Override
    public void freeStorage(java.lang.String arg0, long arg1, int arg2, android.content.IntentSender arg3) throws android.os.RemoteException {
        logStub("freeStorage", "");
    }


    @Override
    public void deleteApplicationCacheFiles(java.lang.String arg0, android.content.pm.IPackageDataObserver arg1) throws android.os.RemoteException {
        logStub("deleteApplicationCacheFiles", "");
    }


    @Override
    public void deleteApplicationCacheFilesAsUser(java.lang.String arg0, int arg1, android.content.pm.IPackageDataObserver arg2) throws android.os.RemoteException {
        logStub("deleteApplicationCacheFilesAsUser", "");
    }


    @Override
    public void clearApplicationUserData(java.lang.String arg0, android.content.pm.IPackageDataObserver arg1, int arg2) throws android.os.RemoteException {
        logStub("clearApplicationUserData", "");
    }


    @Override
    public void clearApplicationProfileData(java.lang.String arg0) throws android.os.RemoteException {
        logStub("clearApplicationProfileData", "");
    }


    @Override
    public void getPackageSizeInfo(java.lang.String arg0, int arg1, android.content.pm.IPackageStatsObserver arg2) throws android.os.RemoteException {
        logStub("getPackageSizeInfo", "");
    }


    /**
     * The builtin shared libraries this runtime provides: the jars in <runtime root>/framework, where
     * uses-library names resolve (AppSchedulerBridge.sharedLibraryJars), as Android's are in
     * /system/framework. It was null, which Android returns only on a device with no shared libraries.
     * Google's Play Store builds its device configuration with
     * Arrays.asList(getSystemSharedLibraryNames()), so the null threw there, the configuration's
     * device-attribute sections were never synced, and every table-of-contents request asked for them
     * again until the Play Store gave up ("Failed to converge on device attributes for TOC").
     */
    @Override
    public java.lang.String[] getSystemSharedLibraryNames() throws android.os.RemoteException {
        return systemSharedLibraries().keySet().toArray(new String[0]);
    }

    /** Library name to jar path for each builtin shared library (see getSystemSharedLibraryNames). */
    private static java.util.Map<String, String> systemSharedLibraries() {
        java.util.TreeMap<String, String> libraries = new java.util.TreeMap<>();
        String root = System.getenv("WESTLAKE_RUNTIME_ROOT");
        java.io.File[] jars = root != null ? new java.io.File(root, "framework").listFiles() : null;
        if (jars != null) {
            for (java.io.File jar : jars) {
                String name = jar.getName();
                if (jar.isFile() && name.endsWith(".jar")) {
                    libraries.put(name.substring(0, name.length() - ".jar".length()), jar.getPath());
                }
            }
        }
        return libraries;
    }


    /**
     * The claimed features with their versions, plus the WebView when one is installed: the list
     * hasSystemFeature answers from. It was null, which ApplicationPackageManager turns into no
     * features at all, while hasSystemFeature said yes to the touchscreen.
     */
    @Override
    public android.content.pm.ParceledListSlice getSystemAvailableFeatures() throws android.os.RemoteException {
        logStub("getSystemAvailableFeatures", "");
        java.util.List<android.content.pm.FeatureInfo> features = new java.util.ArrayList<>();
        for (java.util.Map.Entry<String, Integer> entry : CLAIMED_FEATURES.entrySet()) {
            android.content.pm.FeatureInfo info = new android.content.pm.FeatureInfo();
            info.name = entry.getKey();
            info.version = entry.getValue();
            features.add(info);
        }
        for (String camera : adapter.core.OhCameraService.claimedFeatures()) {
            android.content.pm.FeatureInfo info = new android.content.pm.FeatureInfo();
            info.name = camera;
            features.add(info);
        }
        for (String name : adapter.core.LocationManagerAdapter.claimedFeatures()) {
            android.content.pm.FeatureInfo info = new android.content.pm.FeatureInfo();
            info.name = name;
            features.add(info);
        }
        if (getSideloadedWebViewPackageInfo() != null) {
            android.content.pm.FeatureInfo info = new android.content.pm.FeatureInfo();
            info.name = "android.software.webview";
            features.add(info);
        }
        return new android.content.pm.ParceledListSlice<>(features);
    }


    @Override
    public java.util.List<java.lang.String> getInitialNonStoppedSystemPackages() throws android.os.RemoteException {
        logStub("getInitialNonStoppedSystemPackages", "");
        return null;
    }


    @Override
    public void enterSafeMode() throws android.os.RemoteException {
        logStub("enterSafeMode", "");
    }


    @Override
    public boolean isSafeMode() throws android.os.RemoteException {
        logStub("isSafeMode", "");
        return false;
    }


    @Override
    public boolean hasSystemUidErrors() throws android.os.RemoteException {
        logStub("hasSystemUidErrors", "");
        return false;
    }


    @Override
    public void notifyPackageUse(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        logStub("notifyPackageUse", "");
    }


    @Override
    public void notifyDexLoad(java.lang.String arg0, java.util.Map<java.lang.String, java.lang.String> arg1, java.lang.String arg2) throws android.os.RemoteException {
        logStub("notifyDexLoad", "");
    }


    @Override
    public void registerDexModule(java.lang.String arg0, java.lang.String arg1, boolean arg2, android.content.pm.IDexModuleRegisterCallback arg3) throws android.os.RemoteException {
        logStub("registerDexModule", "");
    }


    @Override
    public boolean performDexOptMode(java.lang.String arg0, boolean arg1, java.lang.String arg2, boolean arg3, boolean arg4, java.lang.String arg5) throws android.os.RemoteException {
        logStub("performDexOptMode", "");
        return false;
    }


    @Override
    public boolean performDexOptSecondary(java.lang.String arg0, java.lang.String arg1, boolean arg2) throws android.os.RemoteException {
        logStub("performDexOptSecondary", "");
        return false;
    }


    @Override
    public int getMoveStatus(int arg0) throws android.os.RemoteException {
        logStub("getMoveStatus", "");
        return 0;
    }


    @Override
    public void registerMoveCallback(android.content.pm.IPackageMoveObserver arg0) throws android.os.RemoteException {
        logStub("registerMoveCallback", "");
    }


    @Override
    public void unregisterMoveCallback(android.content.pm.IPackageMoveObserver arg0) throws android.os.RemoteException {
        logStub("unregisterMoveCallback", "");
    }


    @Override
    public int movePackage(java.lang.String arg0, java.lang.String arg1) throws android.os.RemoteException {
        logStub("movePackage", "");
        return 0;
    }


    @Override
    public int movePrimaryStorage(java.lang.String arg0) throws android.os.RemoteException {
        logStub("movePrimaryStorage", "");
        return 0;
    }


    @Override
    public boolean setInstallLocation(int arg0) throws android.os.RemoteException {
        logStub("setInstallLocation", "");
        return false;
    }


    @Override
    public int getInstallLocation() throws android.os.RemoteException {
        logStub("getInstallLocation", "");
        return 0;
    }


    @Override
    public int installExistingPackageAsUser(java.lang.String arg0, int arg1, int arg2, int arg3, java.util.List<java.lang.String> arg4) throws android.os.RemoteException {
        logStub("installExistingPackageAsUser", "");
        return 0;
    }


    @Override
    public void verifyPendingInstall(int arg0, int arg1) throws android.os.RemoteException {
        logStub("verifyPendingInstall", "");
    }


    @Override
    public void extendVerificationTimeout(int arg0, int arg1, long arg2) throws android.os.RemoteException {
        logStub("extendVerificationTimeout", "");
    }


    // Android 15 service boundary. Unsupported OH capabilities fail explicitly.
    @Override
    public java.lang.String[] setPackagesSuspendedAsUser(java.lang.String[] packageNames, boolean suspended, android.os.PersistableBundle appExtras, android.os.PersistableBundle launcherExtras, android.content.pm.SuspendDialogInfo dialogInfo, int flags, java.lang.String suspendingPackage, int suspendingUserId, int targetUserId) throws android.os.RemoteException {
        throw new SecurityException("Package suspension requires the OH bundle manager");
    }

    @Override
    public boolean isPackageQuarantinedForUser(java.lang.String packageName, int userId) throws android.os.RemoteException {
        return false;
    }

    @Override
    public boolean isPackageStoppedForUser(java.lang.String packageName, int userId) throws android.os.RemoteException {
        ApplicationInfo info = getApplicationInfo(packageName, 0, userId);
        return info != null && (info.flags & ApplicationInfo.FLAG_STOPPED) != 0;
    }

    @Override
    public java.lang.String getSuspendingPackage(java.lang.String packageName, int userId) throws android.os.RemoteException {
        return null;
    }

    @Override
    public java.util.Map<java.lang.String,java.lang.String> getSystemSharedLibraryNamesAndPaths() throws android.os.RemoteException {
        return systemSharedLibraries();
    }

    @Override
    public int getUserMinAspectRatio(java.lang.String packageName, int userId) throws android.os.RemoteException {
        return 0;
    }

    @Override
    public void setUserMinAspectRatio(java.lang.String packageName, int userId, int aspectRatio) throws android.os.RemoteException {
        throw new UnsupportedOperationException("OpenHarmony user aspect-ratio policy is not connected");
    }

    @Override
    public void registerPackageMonitorCallback(android.os.IRemoteCallback callback, int userId) throws android.os.RemoteException {
        throw new UnsupportedOperationException("OpenHarmony package change subscription is not connected");
    }

    @Override
    public void unregisterPackageMonitorCallback(android.os.IRemoteCallback callback) throws android.os.RemoteException {
        logStub("unregisterPackageMonitorCallback", "no OH subscription");
    }

    @Override
    public android.content.pm.ArchivedPackageParcel getArchivedPackage(java.lang.String packageName, int userId) throws android.os.RemoteException {
        return null;
    }

    @Override
    public android.graphics.Bitmap getArchivedAppIcon(java.lang.String packageName, android.os.UserHandle user, java.lang.String callingPackageName) throws android.os.RemoteException {
        return null;
    }

    @Override
    public boolean isAppArchivable(java.lang.String packageName, android.os.UserHandle user) throws android.os.RemoteException {
        return false;
    }

    @Override
    public int getAppMetadataSource(java.lang.String packageName, int userId) throws android.os.RemoteException {
        return 0;
    }

    @Override
    public android.content.ComponentName getDomainVerificationAgent(int userId) throws android.os.RemoteException {
        return null;
    }
}
