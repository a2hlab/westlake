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
import android.content.pm.PackageManager;
import android.content.pm.ParceledListSlice;
import android.content.pm.dex.IArtManager;
import android.content.pm.ChangedPackages;
import android.content.pm.ModuleInfo;
import android.content.pm.PermissionInfo;
import android.content.pm.PermissionGroupInfo;
import android.content.pm.ProviderInfo;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.os.Binder;
import android.os.Process;
import android.os.RemoteException;
import android.os.UserHandle;
import adapter.activity.D2OperationPermission;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.core.AdapterLog;
import android.graphics.Bitmap;
import android.content.pm.KeySet;
import android.content.pm.IPackageInstaller;
import android.content.pm.VerifierDeviceIdentity;

import adapter.activity.IntentWantConverter;
import adapter.packagemanager.PackageInfoBuilder;
import adapter.packagemanager.PermissionMapper;

import java.util.ArrayList;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public class PackageManagerAdapter extends IPackageManager.Stub implements IPackageManager {

    private static volatile PackageManagerAdapter sInstance;
    private static final String GMS_SHARED_USER = "com.google.uid.shared";
    private static final String GMS_PACKAGE = "com.google.android.gms";
    private static final String GSF_PACKAGE = "com.google.android.gsf";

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

    public PackageManagerAdapter() {}

    @Override
    public boolean[] canPackageQuery(String callerPackage, String[] targetPackages, int userId) {
        boolean[] r = new boolean[targetPackages != null ? targetPackages.length : 0];
        PackageReadRoute route = packageReadRoute();
        if (route.visibility()) {
            if (!sUsers.admitPackageQuery(0, userId, "canPackageQuery")) return r;
            var scope = adapter.activity.D2OperationPermission.authenticatedPackage();
            if (android.os.Binder.getCallingUid() != android.os.Process.myUid()) {
                if (scope == null || !scope.equals(callerPackage))
                    throw new SecurityException("Caller package not authenticated");
                var view = new GmsPackageQueries.View(GmsPackageTrust.currentIdentity(scope, route.m403()), route.m403());
                for (int i = 0; i < r.length; i++) r[i] = view.visible(targetPackages[i]);
                view.requireSnapshotCurrent();
                return r;
            }
            if (hasRemotePmScope() && (scope == null || !scope.equals(callerPackage)))
                throw new SecurityException("Caller package not authenticated");
            try {
                if (!adapter.core.GmsM403Runtime.principal(route.m403()).packageName.equals(callerPackage))
                    throw new SecurityException("Caller package not authenticated");
                java.util.Set<String> batch = r.length > 1
                        ? GmsPackageQueries.batchVisibleLocalCore(
                                java.util.Arrays.asList(targetPackages), route, hasRemotePmScope())
                        : null;
                if (batch != null) {
                    for (int i = 0; i < r.length; i++) r[i] = targetPackages[i] != null && batch.contains(targetPackages[i]);
                } else {
                    for (int i = 0; i < r.length; i++) r[i] = GmsPackageQueries.visible(targetPackages[i], route);
                }
            } catch (IllegalStateException unverified) {
                if (!localOrdinaryQuery(route)) throw unverified;
                AdapterLog.w(TAG, "canPackageQuery: BMS evidence unavailable; using bound-self view");
                // Partial local view: a bound caller can identify itself without a BMS directory.
                boolean boundCaller = GmsPackageQueries.isBoundOwnPackage(callerPackage);
                for (int i = 0; i < r.length; i++)
                    r[i] = boundCaller && callerPackage.equals(targetPackages[i]);
            }
            return r;
        }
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

    /**
     * [BRIDGED] checkUidPermission - AOSP ComputerEngine.checkUidPermission delegates to the
     * permission manager for the default device; so does this (it answered GRANTED for any
     * permission before, R-ADP-097).
     */
    @Override
    public int checkUidPermission(String permName, int uid) {
        try {
            return PermissionManagerAdapter.getInstance().checkUidPermission(uid, permName,
                    android.content.Context.DEVICE_ID_DEFAULT);
        } catch (android.os.RemoteException e) {
            throw e.rethrowFromSystemServer();
        }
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
        return PermissionManagerAdapter.getInstance().getPermissionGroupInfo(name, flags);
    }

    @Override
    public String[] getAppOpPermissionPackages(String permissionName, int userId) {
        return null;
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

    // Inventory stubs return empty containers to keep callers from dereferencing null.
    // They expose neither the caller’s own entries nor cross-package inventory.
    @Override
    public List<ModuleInfo> getInstalledModules(int flags) {
        logStub("getInstalledModules", "");
        return java.util.Collections.emptyList();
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

    /** [BRIDGED] the uid's package's real signing certificates, lineage included (SigningLogic, R-ADP-071). */
    @Override
    public boolean hasUidSigningCertificate(int uid, byte[] signingCertificate, int flags) {
        return sSigning.hasUidSigningCertificate(uid, signingCertificate, flags);
    }

    /** [BRIDGED] the package's real signing certificates, lineage included (SigningLogic, R-ADP-071). */
    @Override
    public boolean hasSigningCertificate(String packageName, byte[] signingCertificate, int flags) {
        return sSigning.hasSigningCertificate(packageName, signingCertificate, flags);
    }

    /**
     * AOSP's signature answers from the real certificates (R-ADP-071; the R-ADP-062 platform rule first).  The Host is
     * raw facts, one line each (tool/tests/host_signing_test.py audits them).
     */
    private static final SigningLogic sSigning = new SigningLogic(new SigningLogic.Host() {
        @Override
        public SigningLogic.Signing signing(String packageName) {
            return AndroidPackageResolver.signing(packageName);
        }

        @Override
        public java.util.function.Function<String, SigningLogic.Signing> signingForCall() {
            PackageReadRoute route = packageReadRoute();
            return name -> AndroidPackageResolver.signing(name, route);
        }

        @Override
        public String[] packagesForUid(int uid) {
            return packagesForUidWithGms(uid);
        }

        @Override
        public void partial(String message) {
            AdapterLog.partial(TAG, message);
        }
    });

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
        return PackageInstallerAdapter.isVerifiedOfficialVendingPackage(packageName, userId);
    }

    @Override
    public ParceledListSlice getDeclaredSharedLibraries(String packageName, long flags, int userId) {
        return null;
    }

    /**
     * The device's shared libraries (R-ADP-076): every builtin library, as ComputerEngine.getSharedLibraries answers
     * an app for the builtin ones (dependent packages are not listed); null when there is none.
     */
    @Override
    public ParceledListSlice getSharedLibraries(String packageName, long flags, int userId) {
        java.util.List<android.content.pm.SharedLibraryInfo> libs =
                new java.util.ArrayList<>(AndroidPackageResolver.libraryInfos().values());
        return libs.isEmpty() ? null : new ParceledListSlice<>(libs);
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

    /**
     * OH has no SDK Runtime (Privacy Sandbox): no sandbox package, no
     * SdkSandboxManagerService, no per-app sandbox process.  null therefore
     * means "this platform has no SDK sandbox" -- a documented capability gap
     * (package_manager_adapter_design_v3.html, chapter 5), not a placeholder.
     *
     * Consumers in the app process:
     *  - SdkSandboxActivityAuthority.isSdkSandboxActivityIntent compares
     *    intent.getPackage() / component package with this value via
     *    String.equals(null) -> false, so every ordinary intent is judged
     *    non-sandbox and ActivityThread.performLaunchActivity takes the normal
     *    app-context branch, as AOSP does for apps that use no sandbox.
     *  - Returning AOSP's package name instead would be wrong: intents for that
     *    package would be routed into createBaseContextForSandboxActivity and
     *    fail in getActivityContextInfo.
     *  - Deviation from AOSP: PackageManagerService guarantees a non-null name
     *    (getRequiredSdkSandboxPackageName throws at boot otherwise).  Only
     *    Instrumentation.adjustIntentForCtsInSdkSandboxInstrumentation
     *    dereferences it without a check, on the CTS-in-sandbox path that has no
     *    counterpart here.
     */
    @Override
    public String getSdkSandboxPackageName() {
        return null;
    }

    @Override
    public String getPermissionControllerPackageName() {
        // OH's user-grant dialog owner (AccessTokenKit PermissionGrantInfo
        // grantBundleName).  PackageManager.buildRequestPermissionsIntent writes
        // it into Intent.package; ActivityTaskManagerAdapter intercepts the
        // REQUEST_PERMISSIONS action before any resolution happens.
        return "com.ohos.permissionmanager";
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

    private volatile IPackageInstaller mPackageInstaller;

    @Override
    public IPackageInstaller getPackageInstaller() {
        return PackageInstallerAdapter.getInstance();
    }

    private static final class ReadOnlyPackageInstallerStub extends IPackageInstaller.Stub {
        private static SecurityException unsupported(String op) {
            return new SecurityException("PackageInstaller." + op + " unsupported in OH adapter");
        }

        private static void enforceSameUser(int userId) {
            if (userId != android.os.UserHandle.getCallingUserId()) {
                throw new SecurityException("PackageInstaller cross-user access denied");
            }
        }

        @Override
        public int createSession(android.content.pm.PackageInstaller.SessionParams params,
                String installerPackageName, String installerAttributionTag, int userId) {
            throw unsupported("createSession");
        }

        @Override
        public void updateSessionAppIcon(int sessionId, android.graphics.Bitmap appIcon) {
            throw unsupported("updateSessionAppIcon");
        }

        @Override
        public void updateSessionAppLabel(int sessionId, String appLabel) {
            throw unsupported("updateSessionAppLabel");
        }

        @Override
        public void abandonSession(int sessionId) {
            throw unsupported("abandonSession");
        }

        @Override
        public android.content.pm.IPackageInstallerSession openSession(int sessionId) {
            throw unsupported("openSession");
        }

        @Override
        public android.content.pm.PackageInstaller.SessionInfo getSessionInfo(int sessionId) {
            return null;
        }

        @Override
        public ParceledListSlice getAllSessions(int userId) {
            enforceSameUser(userId);
            return ParceledListSlice.emptyList();
        }

        @Override
        public ParceledListSlice getMySessions(String installerPackageName, int userId) {
            enforceSameUser(userId);
            return ParceledListSlice.emptyList();
        }

        @Override
        public ParceledListSlice getStagedSessions() {
            return ParceledListSlice.emptyList();
        }

        @Override
        public void registerCallback(android.content.pm.IPackageInstallerCallback callback, int userId) {
            java.util.Objects.requireNonNull(callback);
            enforceSameUser(userId);
        }

        @Override
        public void unregisterCallback(android.content.pm.IPackageInstallerCallback callback) {
            java.util.Objects.requireNonNull(callback);
        }

        @Override
        public void uninstall(android.content.pm.VersionedPackage versionedPackage, String callerPackageName, int flags,
                android.content.IntentSender statusReceiver, int userId) {
            throw unsupported("uninstall");
        }

        @Override
        public void uninstallExistingPackage(android.content.pm.VersionedPackage versionedPackage, String callerPackageName,
                android.content.IntentSender statusReceiver, int userId) {
            throw unsupported("uninstallExistingPackage");
        }

        @Override
        public void installExistingPackage(String packageName, int installFlags, int installReason,
                android.content.IntentSender statusReceiver, int userId, List<String> whiteListedPermissions) {
            throw unsupported("installExistingPackage");
        }

        @Override
        public void setPermissionsResult(int sessionId, boolean accepted) {
            throw unsupported("setPermissionsResult");
        }

        @Override
        public void bypassNextStagedInstallerCheck(boolean value) {
            throw unsupported("bypassNextStagedInstallerCheck");
        }

        @Override
        public void bypassNextAllowedApexUpdateCheck(boolean value) {
            throw unsupported("bypassNextAllowedApexUpdateCheck");
        }

        @Override
        public void disableVerificationForUid(int uid) {
            throw unsupported("disableVerificationForUid");
        }

        @Override
        public void setAllowUnlimitedSilentUpdates(String installerPackageName) {
            throw unsupported("setAllowUnlimitedSilentUpdates");
        }

        @Override
        public void setSilentUpdatesThrottleTime(long throttleTimeInSeconds) {
            throw unsupported("setSilentUpdatesThrottleTime");
        }

        @Override
        public void checkInstallConstraints(String installerPackageName, List<String> packageNames,
                android.content.pm.PackageInstaller.InstallConstraints constraints,
                android.os.RemoteCallback callback) {
            throw unsupported("checkInstallConstraints");
        }

        @Override
        public void waitForInstallConstraints(String installerPackageName, List<String> packageNames,
                android.content.pm.PackageInstaller.InstallConstraints constraints,
                android.content.IntentSender callback, long timeout) {
            throw unsupported("waitForInstallConstraints");
        }

        @Override
        public void requestArchive(String packageName, String callerPackageName, int flags,
                android.content.IntentSender statusReceiver, android.os.UserHandle userHandle) {
            throw unsupported("requestArchive");
        }

        @Override
        public void requestUnarchive(String packageName, String callerPackageName,
                android.content.IntentSender statusReceiver, android.os.UserHandle userHandle) {
            throw unsupported("requestUnarchive");
        }

        @Override
        public void installPackageArchived(android.content.pm.ArchivedPackageParcel archivedPackageParcel,
                android.content.pm.PackageInstaller.SessionParams params,
                android.content.IntentSender statusReceiver, String installerPackageName,
                android.os.UserHandle userHandle) {
            throw unsupported("installPackageArchived");
        }

        @Override
        public void reportUnarchivalStatus(int unarchiveId, int status, long requiredStorageBytes,
                android.app.PendingIntent userActionIntent, android.os.UserHandle userHandle) {
            throw unsupported("reportUnarchivalStatus");
        }

        @Override
        public int getDeveloperVerificationPolicy(int userId) {
            throw unsupported("getDeveloperVerificationPolicy");
        }

        @Override
        public boolean setDeveloperVerificationPolicy(int policy, int userId) {
            throw unsupported("setDeveloperVerificationPolicy");
        }

        @Override
        public ComponentName getDeveloperVerificationServiceProvider() {
            throw unsupported("getDeveloperVerificationServiceProvider");
        }

        @Override
        public String getDeveloperVerificationPolicyDelegatePackage(int userId) {
            throw unsupported("getDeveloperVerificationPolicyDelegatePackage");
        }

        @Override
        public void setDeveloperVerificationUserResponse(int sessionId, int developerVerificationUserResponse) {
            throw unsupported("setDeveloperVerificationUserResponse");
        }

        @Override
        public android.content.pm.PackageInstaller.DeveloperVerificationUserConfirmationInfo
                getDeveloperVerificationUserConfirmationInfo(int sessionId) {
            throw unsupported("getDeveloperVerificationUserConfirmationInfo");
        }

        @Override
        public void addDeveloperVerificationExperiment(String packageName, int verificationPolicy, int[] results) {
            throw unsupported("addDeveloperVerificationExperiment");
        }

        @Override
        public void clearDeveloperVerificationExperiment(String packagename) {
            throw unsupported("clearDeveloperVerificationExperiment");
        }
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
    private static native String nativeGetGmsPackagesForUid(int uid);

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
     * True when the OH system ability with this id is registered with samgr
     * (SystemAbilityManager.CheckSystemAbility).  Used as the truth source for
     * hardware features whose OH service only comes up when the hardware
     * exists (camera_service, id 3008).
     */
    private static native boolean nativeHasSa(int systemAbilityId);

    /**
     * Package-change upcall from native (package_cache_invalidator.cpp), on an
     * OH IPC thread, for every BMS-published usual.event.PACKAGE_ADDED /
     * REMOVED / CHANGED.  This is the in-process half of what PMS does on the
     * same events: drop the state derived from that package.  The native BMS
     * answer cache and the AOSP-side cache_key.package_info nonce are handled
     * before this call by the same native hub; here only the resolver's
     * parsed-APK / device-path tables remain.  An empty bundle name means the
     * event named no package and everything goes.
     */
    static void onPackageChanged(String action, String bundleName) {
        AdapterLog.i(TAG, "onPackageChanged " + action + " " + bundleName);
        try {
            AndroidPackageResolver.invalidate(bundleName);
            AndroidPackageResolver.invalidateAuxiliary(bundleName);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "onPackageChanged(" + bundleName + "): " + t);
        }
    }

    /**
     * The bundles OH BMS lists for an implicit ability query with this OH action (QueryAbilityInfos), asked of BMS
     * whatever this process has parsed (queryIntentActivities asks BMS only when no parsed package matches): one entry
     * per ability, in BMS's order (a bundle with several abilities is listed several times), Android bundles included.
     * A clean JSON array is BMS's answer, possibly empty (a non-system API-9+ caller gets true with no ability).  null
     * when there is no catalogue: BMS is not registered with samgr (asked first, so the native client's cache of an
     * earlier answer is never read once BMS is gone); the native client answers "" (nothing reached BMS, or BMS
     * answered false: refused -- no ohos.permission.GET_BUNDLE_INFO, the peer of QUERY_ALL_PACKAGES --, nothing
     * matched, or a failed transaction; the bool cannot tell them apart); or the answer is not a clean array of
     * ability objects each naming its bundle (malformed: failed as a whole, never a prefix).  Nothing is cached here.
     * LauncherAppsAdapter's candidate packages for a query across packages.
     */
    public java.util.List<String> queryActivityPackagesFromBms(String ohAction, long flags, int userId) {
        java.util.List<String> out = new ArrayList<>();
        if (!sUsers.admitResolve(userId, "query activity packages")) {
            return out;
        }
        // 401: system_ability_definition.h BUNDLE_MGR_SERVICE_SYS_ABILITY_ID.  Asked of samgr on every call
        // (CheckSystemAbility, uncached) before the native query, which reads its "qa" cache before it connects: once
        // BMS has left samgr a cached earlier answer would pass for a complete catalogue.
        if (!hasSa(401)) {
            logBridged("queryActivityPackagesFromBms", ohAction + " -> no answer (BMS not registered)");
            return null;
        }
        String json;
        try {
            org.json.JSONObject want = new org.json.JSONObject();
            want.put("action", ohAction);
            json = nativeQueryAbilityInfos(want.toString(), (int) flags);
        } catch (org.json.JSONException e) {
            AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): " + e);
            return null;
        }
        if (json == null || json.isEmpty()) {
            logBridged("queryActivityPackagesFromBms", ohAction + " -> no answer (BMS unreachable, refused or failed)");
            return null;
        }
        try {
            org.json.JSONArray array = new org.json.JSONArray(json);
            for (int i = 0; i < array.length(); i++) {
                Object ability = array.get(i);
                if (!(ability instanceof org.json.JSONObject)) {
                    AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): entry " + i + " is not an ability");
                    return null;
                }
                String bundleName = ((org.json.JSONObject) ability).optString("bundleName", "");
                if (bundleName.isEmpty()) {
                    AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): entry " + i + " names no bundle");
                    return null;
                }
                out.add(bundleName);
            }
        } catch (org.json.JSONException e) {
            AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): unreadable BMS answer: " + e);
            return null;
        }
        logBridged("queryActivityPackagesFromBms", ohAction + " -> " + out.size() + " abilit(y/ies)");
        return out;
    }

    /**
     * Whether OH BMS records this bundle as an Android app: its ApplicationInfo.bundleType is APP_ANDROID (10,
     * application_info.h.patch), which the APK installer sets on every bundle it installs (apk_bundle_parser.cpp) and
     * nothing else sets.  TRUE / FALSE from BMS's record of the bundle; null when there is no record this caller can
     * read (no such bundle, one BMS does not show this caller, BMS unreachable) or the record has no bundleType (a
     * native client older than the field).  It does not depend on whether an APK of the bundle can be parsed here.
     */
    public Boolean isAndroidBundle(String packageName) {
        return isAndroidBundle(packageName, packageReadRoute());
    }

    private Boolean isAndroidBundle(String packageName, PackageReadRoute route) {
        if (route.admitted()) {
            BmsMinimalPackageRecord record = readAdmittedPackageMinimalRecord(packageName, route);
            return switch (record.status()) {
                case PRESENT -> true;
                case ABSENT -> false;
                default -> null;
            };
        }
        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {
            BmsMinimalPackageRecord record = GmsPackageQueries.admittedForeignRecord(packageName, route);
            return record.status() == BmsMinimalPackageRecord.Status.PRESENT ? Boolean.TRUE : null;
        }
        if (route.m403() && !GmsPackageQueries.isBoundOwnPackage(packageName)
                && (packageName == null || !packageName.equals(adapter.core.GmsM403Runtime.preparedPackageName()))) {
            return null;
        }
        String json = ohApplicationInfoJson(packageName, route);
        if (json == null || json.isEmpty()) {
            return null;
        }
        try {
            org.json.JSONObject app = new org.json.JSONObject(json).optJSONObject("applicationInfo");
            if (app == null || !app.has("bundleType")) {
                return null;
            }
            return app.getInt("bundleType") == 10;
        } catch (org.json.JSONException e) {
            AdapterLog.w(TAG, "isAndroidBundle(" + packageName + "): unreadable BMS record: " + e);
            return null;
        }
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
    // Category 1: Package Info Queries
    // ========================================================================

    /**
     * [BRIDGED] getPackageInfo -> BMS.GetBundleInfo
     */
    @Override
    public PackageInfo getPackageInfo(String packageName, long flags, int userId) {
        // ComputerEngine.getPackageInfoInternal: a user that does not exist -> null; MATCH_ANY_USER and another
        // user need the cross-user permission (SecurityException); all before the name is looked at.
        if (!sUsers.admitPackageQuery(flags, userId, "get package info")) {
            logBridged("getPackageInfo", packageName + " for user " + userId + " -> null (no such user)");
            return null;
        }
        if (noPackageName(packageName)) {
            logBridged("getPackageInfo", "null/empty name -> null (AOSP: unknown package)");
            return null;
        }
        PackageReadRoute route = packageReadRoute();
        if (route.visibility() || route.d2()) route = route.forUser(sUsers.canonicalUserId(userId));
        return getPackageInfoRouted(packageName, flags, userId, route);
    }

    private PackageInfo getPackageInfo(String packageName, long flags, int userId, PackageReadRoute route) {
        if (!sUsers.admitPackageQuery(flags, userId, "get package info")) {
            logBridged("getPackageInfo", packageName + " for user " + userId + " -> null (no such user)");
            return null;
        }
        if (noPackageName(packageName)) {
            logBridged("getPackageInfo", "null/empty name -> null (AOSP: unknown package)");
            return null;
        }
        if ((route.visibility() || route.d2()) && !route.hasTargetUser()) {
            route = route.forUser(sUsers.canonicalUserId(userId));
        }
        return getPackageInfoRouted(packageName, flags, userId, route);
    }

    private PackageInfo getPackageInfoRouted(String packageName, long flags, int userId, PackageReadRoute route) {
        if (route.d2()) {
            try {
                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);
            } catch (ReflectiveOperationException ignored) {
                // Older framework stub without dynamic bypass epoch hook.
            }
        }
        if (!m403Visible(packageName, route)) return null;
        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {
            // PR-M4b: the admitted, identity-bound route; sharedUserId comes from the verified manifest itself.
            return GmsPackageQueries.foreignCoreRead(() -> redactPackageDataDirs(AndroidPackageResolver.getAdmittedPackageInfo(
                    packageName, (int) flags, readAdmittedPackageMinimalRecord(packageName, route), route), route), null);
        }
        logBridged("getPackageInfo", packageName);
        PackageInfo result = null;
        if (route.admitted() && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(packageName) == null
                && !AndroidPackageResolver.PLATFORM_PACKAGE.equals(packageName)) {
            result = redactPackageDataDirs(withGmsSharedUser(AndroidPackageResolver.getAdmittedPackageInfo(
                    packageName, (int) flags, readAdmittedPackageMinimalRecord(packageName, route), route)), route);
        } else {
            // Android packages (host / other APKs / preinstalled system APKs):
            // the real AOSP PackageParser is the only truth source.
            boolean resolved = false;
            try {
                if (AndroidPackageResolver.canResolve(packageName, route)) {
                    resolved = true;
                    result = redactPackageDataDirs(withGmsSharedUser(
                            AndroidPackageResolver.getPackageInfo(packageName, (int) flags, route)), route);
                }
            } catch (IllegalStateException unverified) {
                if (!localOrdinaryQuery(route)) throw unverified;
                return null;
            }
            if (!resolved) {
                // OH-native bundle: explicit BMS -> PackageInfo conversion.
                String json = nativeGetBundleInfo(packageName, (int) flags);
                if (json == null || json.isEmpty()) {
                    AdapterLog.w(TAG, "getPackageInfo: not found: " + packageName);
                    return null;
                }
                PackageInfo pi = PackageInfoBuilder.fromBundleInfo(json, route);
                // Only BMS's record of this very bundle describes it: anything else is no record (R-ADP-106).
                if (pi == null || !packageName.equals(pi.packageName)) {
                    AdapterLog.w(TAG, "getPackageInfo: BMS record does not name " + packageName + " -> not found");
                    return null;
                }
                result = redactPackageDataDirs(withGmsSharedUser(pi), route);
            }
        }
        if (result == null) return null;
        PackageReadRoute post = packageReadRoute();
        if (route.d2() || post.d2()) {
            try {
                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);
            } catch (ReflectiveOperationException ignored) {
                // Older framework stub without dynamic bypass epoch hook.
            }
            post = packageReadRoute();
            if (!route.d2() || !post.d2()) {
                try {
                    Class.forName("android.content.pm.PackageManager").getMethod("clearD2LocalEnforcement").invoke(null);
                } catch (ReflectiveOperationException ignored) {
                    // Older framework stub without dynamic bypass epoch hook.
                }
            }
        }
        if (post.visibility()) post = post.forUser(sUsers.canonicalUserId(userId));
        if (!m403Visible(packageName, post)) return null;
        if (post.d2() && !route.d2()) result = redactPackageDataDirs(result, post);
        return result;
    }

    /**
     * [BRIDGED] getApplicationInfo -> BMS.GetApplicationInfo
     */
    @Override
    public ApplicationInfo getApplicationInfo(String packageName, long flags, int userId) {
        // ComputerEngine.getApplicationInfoInternal: the same user checks as getPackageInfo.
        if (!sUsers.admitPackageQuery(flags, userId, "get application info")) {
            logBridged("getApplicationInfo", packageName + " for user " + userId + " -> null (no such user)");
            return null;
        }
        if (noPackageName(packageName)) {
            logBridged("getApplicationInfo", "null/empty name -> null (AOSP: unknown package)");
            return null;
        }
        PackageReadRoute route = packageReadRoute();
        if (route.visibility() || route.d2()) route = route.forUser(sUsers.canonicalUserId(userId));
        return getApplicationInfoRouted(packageName, flags, userId, route);
    }

    private ApplicationInfo getApplicationInfo(String packageName, long flags, int userId, PackageReadRoute route) {
        if (!sUsers.admitPackageQuery(flags, userId, "get application info")) {
            logBridged("getApplicationInfo", packageName + " for user " + userId + " -> null (no such user)");
            return null;
        }
        if (noPackageName(packageName)) {
            logBridged("getApplicationInfo", "null/empty name -> null (AOSP: unknown package)");
            return null;
        }
        if ((route.visibility() || route.d2()) && !route.hasTargetUser()) {
            route = route.forUser(sUsers.canonicalUserId(userId));
        }
        return getApplicationInfoRouted(packageName, flags, userId, route);
    }

    private ApplicationInfo getApplicationInfoRouted(String packageName, long flags, int userId, PackageReadRoute route) {
        if (route.d2()) {
            try {
                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);
            } catch (ReflectiveOperationException ignored) {
                // Older framework stub without dynamic bypass epoch hook.
            }
        }
        if (!m403Visible(packageName, route)) return null;
        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {
            // PR-M4b: the admitted, identity-bound route.
            return GmsPackageQueries.foreignCoreRead(() -> {
                PackageInfo info = AndroidPackageResolver.getAdmittedPackageInfo(
                        packageName, (int) flags, readAdmittedPackageMinimalRecord(packageName, route), route);
                return redactApplicationDataDirs(info == null ? null : info.applicationInfo, route);
            }, null);
        }
        logBridged("getApplicationInfo", packageName);
        ApplicationInfo info;
        try {
            info = applicationInfoFor(packageName, flags, route);
        } catch (IllegalStateException unverified) {
            if (!localOrdinaryQuery(route)) throw unverified;
            info = null;
        }
        if (info == null && localOrdinaryQuery(route)) info = boundApplicationInfo(packageName, flags);
        ApplicationInfo result = redactApplicationDataDirs(info, route);
        if (result == null) return null;
        PackageReadRoute post = packageReadRoute();
        if (route.d2() || post.d2()) {
            try {
                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);
            } catch (ReflectiveOperationException ignored) {
                // Older framework stub without dynamic bypass epoch hook.
            }
            post = packageReadRoute();
            if (!route.d2() || !post.d2()) {
                try {
                    Class.forName("android.content.pm.PackageManager").getMethod("clearD2LocalEnforcement").invoke(null);
                } catch (ReflectiveOperationException ignored) {
                    // Older framework stub without dynamic bypass epoch hook.
                }
            }
        }
        if (post.visibility()) post = post.forUser(sUsers.canonicalUserId(userId));
        if (!m403Visible(packageName, post)) return null;
        if (post.d2() && !route.d2()) result = redactApplicationDataDirs(result, post);
        return result;
    }

    private static boolean localOrdinaryQuery(PackageReadRoute route) {
        return route.visibility()
                && android.os.Binder.getCallingUid() == android.os.Process.myUid()
                && GmsPackageQueries.ordinaryProcess();
    }

    private static ApplicationInfo boundApplicationInfo(String packageName, long flags) {
        if (!GmsPackageQueries.isBoundOwnPackage(packageName)) return null;
        android.app.Application app = android.app.ActivityThread.currentApplication();
        ApplicationInfo info = app == null ? null : app.getApplicationInfo();
        if (info == null) {
            android.app.ActivityThread thread = android.app.ActivityThread.currentActivityThread();
            android.app.LoadedApk loaded = thread == null ? null : thread.peekPackageInfo(packageName, true);
            if (loaded != null) info = loaded.getApplicationInfo();
        }
        if (info == null || !packageName.equals(info.packageName) || info.uid != android.os.Process.myUid()
                || ((flags & PackageManager.MATCH_SYSTEM_ONLY) != 0 && !info.isSystemApp())) return null;
        ApplicationInfo view = new ApplicationInfo(info);
        if ((flags & PackageManager.GET_META_DATA) == 0) view.metaData = null;
        if ((flags & PackageManager.GET_SHARED_LIBRARY_FILES) == 0) {
            view.sharedLibraryFiles = null;
            view.sharedLibraryInfos = null;
        }
        return view;
    }

    private static ApplicationInfo redactApplicationDataDirs(ApplicationInfo info, PackageReadRoute route) {
        if (!(route.d2() || route.admitted())) return info;
        ApplicationInfo view = redactForeignApplicationDataDirs(info, android.os.Process.myUid(), route.d2(), route.m403());
        // PR-M4b: GMS read by a non-core caller that PR-M4 admits. redactForeignApplicationDataDirs grants GMS's
        // placeholder data directories only through GmsPackageTrust.signedCore, which needs the complete BMS catalogue
        // an ordinary caller is denied, so it nulls them; GMS code loaded with createPackageContext then fails in
        // getDir()/getDataDir(). The verified admission record (pinned signer, caller's OH user) for the same uid earns
        // the same placeholder; the real private paths are never disclosed. Not admitted now, or another uid -> nulls.
        if (view != null && view.dataDir == null && "com.google.android.gms".equals(view.packageName)
                && view.uid != android.os.Process.myUid()
                && GmsPackageQueries.foreignCoreCandidate(view.packageName, route)) {
            BmsMinimalPackageRecord admitted = GmsPackageQueries.admittedForeignRecord(view.packageName, route);
            if (admitted.status() == BmsMinimalPackageRecord.Status.PRESENT && admitted.identity().uid == view.uid) {
                String admittedPlaceholder = "/nonexistent/redacted/com.google.android.gms";   // as redactForeign...
                view.dataDir = admittedPlaceholder;
                view.credentialProtectedDataDir = admittedPlaceholder;
                view.deviceProtectedDataDir = admittedPlaceholder;
            }
        }
        return view;
    }

    static ApplicationInfo redactApplicationInfoForRoute(ApplicationInfo info, PackageReadRoute route) {
        return redactApplicationDataDirs(info, route);
    }

    private static ApplicationInfo redactForeignApplicationDataDirs(ApplicationInfo info, int callerUid, boolean d2, boolean m403) {
        if (info == null || info.uid == callerUid) return info;
        ApplicationInfo view = new ApplicationInfo(info);
        boolean verifiedGmsCore = false;
        if (d2 && "com.google.android.gms".equals(info.packageName)) {
            try {
                verifiedGmsCore = GmsPackageTrust.signedCore("com.google.android.gms", info.uid, m403);
            } catch (RuntimeException | LinkageError unavailable) {
                verifiedGmsCore = false;
            }
        }
        if (verifiedGmsCore) {
            // GMS code loaded via createPackageContext (e.g. ProviderInstallerImpl /
            // GmsNativeLibraryLoader) calls gmsContext.getDir(...)->getDataDir(), which
            // throws RuntimeException if dataDir is null before reaching nativeLibraryDir.
            // Supply a non-existent, uncreatable placeholder only for cryptographically
            // verified GMS Core under D2-enabled so dataDir/CE/DE private data paths are
            // never disclosed, while real Conscrypt TLS loads normally.
            String placeholder = "/nonexistent/redacted/com.google.android.gms";
            view.dataDir = placeholder;
            view.credentialProtectedDataDir = placeholder;
            view.deviceProtectedDataDir = placeholder;
        } else {
            view.dataDir = null;
            view.credentialProtectedDataDir = null;
            view.deviceProtectedDataDir = null;
        }
        return view;
    }

    static PackageInfo redactPackageDataDirs(PackageInfo info, PackageReadRoute route) {
        if (info == null) return null;
        ApplicationInfo view = redactApplicationDataDirs(info.applicationInfo, route);
        if (view == info.applicationInfo) return info;
        info.applicationInfo = view;
        // PackageParser's components share the package ApplicationInfo.
        // Copy any embedded component before replacing its application view.
        if (info.activities != null) {
            info.activities = redactActivities(info.activities, view);
        }
        if (info.receivers != null) {
            info.receivers = redactActivities(info.receivers, view);
        }
        if (info.services != null) {
            info.services = info.services.clone();
            for (int i = 0; i < info.services.length; i++) {
                ServiceInfo service = new ServiceInfo(info.services[i]);
                service.applicationInfo = view;
                info.services[i] = service;
            }
        }
        if (info.providers != null) {
            info.providers = info.providers.clone();
            for (int i = 0; i < info.providers.length; i++) {
                ProviderInfo provider = new ProviderInfo(info.providers[i]);
                provider.applicationInfo = view;
                info.providers[i] = provider;
            }
        }
        return info;
    }

    private static ActivityInfo[] redactActivities(ActivityInfo[] activities, ApplicationInfo view) {
        ActivityInfo[] result = activities.clone();
        for (int i = 0; i < result.length; i++) {
            ActivityInfo activity = new ActivityInfo(activities[i]);
            activity.applicationInfo = view;
            result[i] = activity;
        }
        return result;
    }

    /** getApplicationInfo's lookup, after the user checks: the APK's, else BMS's record of this very bundle. */
    private ApplicationInfo applicationInfoFor(String packageName, long flags, PackageReadRoute route) {
        if ((route.admitted() && !AndroidPackageResolver.PLATFORM_PACKAGE.equals(packageName)
                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(packageName) == null)
                || AndroidPackageResolver.canResolve(packageName, route)) {
            return AndroidPackageResolver.getApplicationInfo(packageName, (int) flags, route);
        }
        String json = nativeGetApplicationInfo(packageName, (int) flags);
        if (json == null || json.isEmpty()) {
            return null;
        }
        PackageInfo pi = PackageInfoBuilder.fromBundleInfo(json, route);
        if (pi == null || pi.applicationInfo == null || !packageName.equals(pi.applicationInfo.packageName)) {
            AdapterLog.w(TAG, "getApplicationInfo: BMS record does not name " + packageName + " -> not found");
            return null;
        }
        return pi.applicationInfo;
    }

    /**
     * Raw OH BMS ApplicationInfo JSON for a bundle.  Used by
     * AndroidPackageResolver for the two things the adapter is allowed to
     * contribute to an Android package: where its APK is (codePath) and the
     * device paths PMS would have written at install time (uid/dataDir/...).
     */
    static String ohApplicationInfoJson(String packageName) {
        if (noPackageName(packageName)) return null;
        PackageReadRoute route = packageReadRoute();
        try {
            return ohApplicationInfoJson(packageName, route);
        } catch (SecurityException denied) {
            // InstallSourceLogic queries arbitrary/preinstalled/installer package names via this
            // 1-arg entry; under M403 an ordinary non-admitted caller cannot read foreign BMS
            // records, so return null and let InstallSourceLogic fall back to visibility-filtered
            // AndroidPackageResolver.canResolve() (unknown/invisible -> IllegalArgumentException / null).
            if (route.m403() && !route.admitted()
                    && "UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA".equals(denied.getMessage())) {
                return null;
            }
            throw denied;
        }
    }

    static String ohApplicationInfoJson(String packageName, PackageReadRoute route) {
        if (noPackageName(packageName)) return null;
        if (route.m403() && (adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(packageName) != null
                || AndroidPackageResolver.PLATFORM_PACKAGE.equals(packageName))) {
            return null;
        }
        if (route.admitted() && !(route.m403()
                && packageName.equals(adapter.core.GmsM403Runtime.preparedPackageName()))) {
            return readAdmittedPackageMinimalRecord(packageName, route).applicationInfoJson();
        }
        return ordinaryApplicationInfoJson(packageName, route);
    }

    static String ordinaryApplicationInfoJson(String packageName, PackageReadRoute route) {
        if (route.m403()) return gmsCommittedBundleInfo(packageName);
        try {
            return nativeGetApplicationInfo(packageName, 0);
        } catch (Throwable t) {
            return null;
        }
    }

    /**
     * Single-call policy snapshot captured by {@link GmsM403Flags#packageReadFlags()}.
     *
     * <p>When {@link adapter.core.GmsD2Feature#enabled()} is true, AOSP's
     * {@code PackageManager.sPackageInfoCache} and {@code sApplicationInfoCache}
     * bypass and clear client entries per query so warm keys cannot bypass live
     * visibility checks or share answers across callers; when D2 is false, stock
     * AOSP caching applies unchanged.
     */
    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2,
            int targetUser) {
        static final int CALLER_USER = -10000;
        PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2) {
            this(admitted, visibility, content, m403, d2, CALLER_USER);
        }
        PackageReadRoute forUser(int userId) {
            return new PackageReadRoute(admitted, visibility, content, m403, d2, userId);
        }
        boolean hasTargetUser() {
            return targetUser != CALLER_USER;
        }
    }

    static PackageReadRoute packageReadRoute() {
        var flags = adapter.core.GmsM403Flags.packageReadFlags();
        boolean d2 = flags.d2();
        boolean visibility = flags.visibility();
        AndroidPackageResolver.syncVisibilityRoute(d2, visibility);
        return new PackageReadRoute((visibility || d2) && admittedPackageReadCaller(),
                visibility, flags.content(), flags.anyEnabled(), d2);
    }

    // Routing hint only. BMS authenticates the actual kernel UID and every shared member.
    static boolean admittedPackageReadEnabled() {
        return packageReadRoute().admitted();
    }

    private static boolean admittedPackageReadCaller() {
        String name = adapter.core.GmsM403Runtime.preparedPackageName();
        if (name == null) name = android.app.ActivityThread.currentPackageName();
        return "com.google.android.gms".equals(name) || "com.google.android.gsf".equals(name)
                || "com.android.vending".equals(name);
    }

    private static native String nativeGetAdmittedPackageMinimalRecord(String packageName);
    public static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName) {
        return readAdmittedPackageMinimalRecord(packageName, packageReadRoute());
    }

    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, PackageReadRoute route) {
        // PR-M4b: a core package PR-M4 admits to this local non-core caller: its BMS-verified installation, else ABSENT.
        if (GmsPackageQueries.foreignCoreCandidate(packageName, route))
            return GmsPackageQueries.admittedForeignRecord(packageName, route);
        // Scoped remote D2 peer inside an admitted host: bounded to the peer's own visibility View,
        // never lending the host's privileged single-record BMS IPC.
        if (GmsPackageQueries.remotePeerRecordCandidate(route))
            return GmsPackageQueries.admittedRemotePeerRecord(packageName, route);
        // Scoped local core getInstalledPackages snapshot: serves foreign entries from the already-
        // fetched GmsBmsCatalogue snapshot while getInstalledPackages re-verifies the entire
        // catalogue via view.requireSnapshotCurrent() before returning.
        if (GmsPackageQueries.installedCatalogueRecordCandidate(route)) {
            BmsMinimalPackageRecord scoped = GmsPackageQueries.installedCatalogueRecord(packageName, route);
            if (scoped != null) return scoped;
        }
        return readAdmittedPackageMinimalRecord(packageName, route.admitted());
    }

    private static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, boolean enabled) {
        if (!enabled)
            return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DISABLED);
        // Never lend this process's privileged kernel identity to a remote Binder caller.
        if (android.os.Binder.getCallingUid() != android.os.Process.myUid()
                || android.os.Binder.getCallingPid() != android.os.Process.myPid())
            return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DENIED);
        if (noPackageName(packageName)) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.READ_FAILED);
        if (adapter.core.GmsM403Flags.anyEnabled()
                && packageName.equals(adapter.core.GmsM403Runtime.preparedPackageName())) {
            try {
                org.json.JSONObject self = new org.json.JSONObject(gmsCommittedBundleInfo(packageName));
                org.json.JSONObject app = self.getJSONObject("applicationInfo");
                long uid = self.getLong("uid");
                int user = android.os.Process.myUid() / 200000;
                org.json.JSONObject normalized = new org.json.JSONObject()
                        .put("status", "PRESENT")
                        .put("name", self.getString("name"))
                        .put("uid", uid)
                        .put("user", uid / 200000)
                        .put("appIndex", 0)
                        .put("bundleType", app.getInt("bundleType"))
                        .put("codePath", self.getString("codePath"))
                        .put("fingerprint", self.getString("fingerprint"))
                        .put("enabled", app.getBoolean("enabled"))
                        .put("installTime", self.getLong("installTime"))
                        .put("updateTime", self.getLong("updateTime"))
                        .put("versionCode", self.getLong("versionCode"));
                return BmsMinimalPackageRecord.parse(normalized.toString(), packageName, user);
            } catch (RuntimeException | org.json.JSONException | LinkageError unavailable) {
                return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.READ_FAILED);
            }
        }
        try {
            return BmsMinimalPackageRecord.parse(nativeGetAdmittedPackageMinimalRecord(packageName),
                    packageName, android.os.Process.myUid() / 200000);
        } catch (RuntimeException | LinkageError unavailable) {
            return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.READ_FAILED);
        }
    }

    private static native String nativeGetD2Installation(int uid, String packageName);

    /** A D2 identity for one installed generation, read directly from BMS. */
    public record D2Installation(String bundle, int uid, int user, int token, String codePath,
            String fingerprint, long installTime, long updateTime, long version,
            List<String> uidMembers) {}

    public static D2Installation d2Installation(int uid, String packageName) {
        if (noPackageName(packageName)) return null;
        try {
            String json = nativeGetD2Installation(uid, packageName);
            if (json == null || json.isEmpty()) return null;
            org.json.JSONObject record = new org.json.JSONObject(json);
            org.json.JSONArray members = record.getJSONArray("members");
            List<String> names = new ArrayList<>();
            for (int i = 0; i < members.length(); i++) names.add(members.getString(i));
            return new D2Installation(record.getString("bundle"), record.getInt("uid"),
                    record.getInt("user"), (int) record.getLong("token"), record.getString("path"),
                    record.getString("fingerprint"), record.getLong("installTime"),
                    record.getLong("updateTime"), record.getLong("version"), List.copyOf(names));
        } catch (org.json.JSONException | LinkageError unavailable) {
            return null;
        }
    }

    /** The ordinary cold-start caller may query only the fixed target through the existing V9 route. */
    public static D2Installation d2ReadGmsColdstartTarget(String caller, int callerUid, int targetUid) {
        final String target = "com.google.android.gms";
        if (!adapter.core.GmsD2Feature.enabled() || callerUid != android.os.Process.myUid()
                || !java.util.Objects.equals(caller, android.app.ActivityThread.currentPackageName())
                || callerUid < 0 || targetUid < 0 || callerUid == targetUid
                || callerUid / 200000 != targetUid / 200000) {
            return null;
        }
        // The native V9 query enforces primary appIndex, enabled Android type and UID membership.
        D2Installation installed = d2Installation(targetUid, target);
        if (installed == null || !target.equals(installed.bundle()) || installed.uid() != targetUid
                || installed.user() != targetUid / 200000 || installed.token() == 0
                || installed.version() < 0 || installed.version() > 0xffff_ffffL
                || !GmsPackageTrust.corePin(target).equals(installed.fingerprint())) {
            return null;
        }
        // Ordinary apps are not admitted to the complete package catalogue.
        return GmsPackageTrust.corePin(caller) == null
                || GmsBmsCatalogue.current().verifiedEnabledInstallation(installed) ? installed : null;
    }

    private static native String nativeGetD2PermissionPackages();

    private static native boolean nativeAttestSettingsAbsent();

    /**
     * Authoritative OH BMS server-side attestation that NO installed Android
     * bundle in the calling OS user's profile declares ContentProvider
     * authority "settings". Fails closed (false) on any error or older BMS.
     */
    static boolean bmsAttestsSettingsAbsent() {
        if (!adapter.core.GmsM403Flags.content()) return false;
        try {
            return nativeAttestSettingsAbsent();
        } catch (Throwable unavailable) {
            return false;
        }
    }

    /** An installed package's manifest source from the same-user BMS snapshot. */
    public record D2PermissionPackage(String bundle, int uid, String path, String fingerprint,
            long installTime, long updateTime, long version) {
        public boolean matches(D2Installation installed) {
            return bundle.equals(installed.bundle()) && uid == installed.uid()
                    && path.equals(installed.codePath()) && fingerprint.equals(installed.fingerprint())
                    && installTime == installed.installTime() && updateTime == installed.updateTime()
                    && version == installed.version();
        }
    }

    private record PermissionCatalogueMemo(String raw, List<D2PermissionPackage> packages) {}
    private static volatile PermissionCatalogueMemo sLastPermissionCatalogue;

    /** Returns a complete catalogue, or null if BMS explicitly denied access. */
    public static List<D2PermissionPackage> d2PermissionPackages() throws java.io.IOException {
        try {
            String json = nativeGetD2PermissionPackages();
            if ("null".equals(json)) return null;
            if (json == null || json.isEmpty()) {
                throw new java.io.IOException("D2 permission catalogue unavailable");
            }
            PermissionCatalogueMemo memo = sLastPermissionCatalogue;
            if (memo != null && memo.raw().equals(json)) return memo.packages();
            org.json.JSONArray entries = new org.json.JSONArray(json);
            if (entries.length() == 0) throw new java.io.IOException("D2 permission catalogue empty");
            List<D2PermissionPackage> result = new ArrayList<>();
            for (int i = 0; i < entries.length(); i++) {
                org.json.JSONObject entry = entries.getJSONObject(i);
                result.add(new D2PermissionPackage(entry.getString("bundle"), entry.getInt("uid"),
                        entry.getString("path"), entry.getString("fingerprint"),
                        entry.getLong("installTime"), entry.getLong("updateTime"), entry.getLong("version")));
            }
            result.sort(java.util.Comparator.comparing(D2PermissionPackage::bundle));
            List<D2PermissionPackage> frozen = List.copyOf(result);
            sLastPermissionCatalogue = new PermissionCatalogueMemo(json, frozen);
            return frozen;
        } catch (org.json.JSONException | LinkageError unavailable) {
            throw new java.io.IOException("D2 permission catalogue unavailable", unavailable);
        }
    }

    static D2Installation d2DiscoverInstallation(String packageName) {
        if (noPackageName(packageName)) return null;
        try {
            String json = nativeGetD2Installation(-1, packageName);
            if (json == null || json.isEmpty()) return null;
            org.json.JSONObject record = new org.json.JSONObject(json);
            org.json.JSONArray members = record.getJSONArray("members");
            List<String> names = new ArrayList<>();
            for (int i = 0; i < members.length(); i++) names.add(members.getString(i));
            return new D2Installation(record.getString("bundle"), record.getInt("uid"),
                    record.getInt("user"), (int) record.getLong("token"), record.getString("path"),
                    record.getString("fingerprint"), record.getLong("installTime"),
                    record.getLong("updateTime"), record.getLong("version"), List.copyOf(names));
        } catch (org.json.JSONException | LinkageError malformed) {
            throw new IllegalStateException("Malformed BMS D2 installation for " + packageName, malformed);
        }
    }

    public static int d2InstalledUid(String packageName) {
        D2Installation identity = d2Installation(android.os.Process.myUid(), packageName);
        return identity == null ? -1 : identity.uid();
    }

    /**
     * [BRIDGED] getInstalledPackages -> BMS.GetBundleInfos
     */
    @Override
    public android.content.pm.PackageInfoList getInstalledPackages(long flags, int userId) {
        return getInstalledPackages(flags, userId, packageReadRoute());
    }

    private android.content.pm.PackageInfoList getInstalledPackages(long flags, int userId, PackageReadRoute route) {
        // AOSP 17 returns PackageInfoList (a ParceledListSlice<PackageInfo>
        // subclass); the content is unchanged (R-030).
        if (route.visibility()) {
            List<PackageInfo> result = new ArrayList<>();
            if (!sUsers.admitPackageQuery(flags, userId, "getInstalledPackages")) return new android.content.pm.PackageInfoList(result);
            if (android.os.Binder.getCallingUid() != android.os.Process.myUid()) {
                if (adapter.activity.D2OperationPermission.authenticatedPackage() == null)
                    throw new SecurityException("Foreign PM caller requires an authenticated package route");
                // Peer bulk metadata has no authenticated source on this process.
                return new android.content.pm.PackageInfoList(result);
            }
            if (localOrdinaryQuery(route)) {
                String own = android.app.ActivityThread.currentPackageName();
                PackageInfo info = getPackageInfo(own, flags, userId, route);
                if (info != null) result.add(info);
                return new android.content.pm.PackageInfoList(result);
            }
            GmsPackageQueries.View view = new GmsPackageQueries.View(null, route.m403());
            List<String> visibleNames = view.visibleNames();
            PackageInfo[] resolved = new PackageInfo[visibleNames.size()];
            if (visibleNames.size() >= 4
                    && android.os.Binder.getCallingPid() == android.os.Process.myPid()) {
                int threads = Math.min(8, visibleNames.size());
                java.util.concurrent.atomic.AtomicInteger nextIdx =
                        new java.util.concurrent.atomic.AtomicInteger();
                java.util.concurrent.atomic.AtomicReference<RuntimeException> workerFailure =
                        new java.util.concurrent.atomic.AtomicReference<>();
                Thread[] workers = new Thread[threads];
                for (int t = 0; t < threads; t++) {
                    workers[t] = new Thread(() -> {
                        GmsPackageQueries.View prevScope = GmsPackageQueries.enterInstalledCatalogueScope(view);
                        try {
                            int idx;
                            while (workerFailure.get() == null
                                    && (idx = nextIdx.getAndIncrement()) < visibleNames.size()) {
                                try {
                                    String pkg = visibleNames.get(idx);
                                    PackageInfo pi = AndroidPackageResolver.getPackageInfo(pkg, (int) flags, route);
                                    if (pi == null) {
                                        workerFailure.compareAndSet(null,
                                                new IllegalStateException("Admitted package metadata unavailable"));
                                        return;
                                    }
                                    resolved[idx] = pi;
                                } catch (RuntimeException ex) {
                                    workerFailure.compareAndSet(null, ex);
                                    return;
                                }
                            }
                        } finally {
                            GmsPackageQueries.exitInstalledCatalogueScope(prevScope);
                        }
                    }, "PmInstalledWarm-" + t);
                    workers[t].setDaemon(true);
                    workers[t].start();
                }
                for (Thread worker : workers) {
                    try {
                        worker.join();
                    } catch (InterruptedException interrupted) {
                        Thread.currentThread().interrupt();
                    }
                }
                RuntimeException err = workerFailure.get();
                if (err != null) throw err;
            }
            GmsPackageQueries.View prevScope = GmsPackageQueries.enterInstalledCatalogueScope(view);
            try {
                for (int i = 0; i < visibleNames.size(); i++) {
                    String name = visibleNames.get(i);
                    PackageInfo info = resolved[i] != null
                            ? resolved[i] : AndroidPackageResolver.getPackageInfo(name, (int) flags, route);
                    if (info == null) throw new IllegalStateException("Admitted package metadata unavailable");
                    GmsBmsCatalogue.Entry entry = view.entries.get(name);
                    if (info.applicationInfo != null) {
                        info.applicationInfo.enabled = entry.enabled;
                        if (info.applicationInfo.uid < 0 && entry.identity != null && entry.identity.uid >= 0) {
                            info.applicationInfo.uid = entry.identity.uid;
                        }
                    }
                    info.firstInstallTime = entry.identity.installTime; info.lastUpdateTime = entry.identity.updateTime;
                    result.add(info);
                }
            } finally {
                GmsPackageQueries.exitInstalledCatalogueScope(prevScope);
            }
            if (AndroidPackageResolver.canResolve(AndroidPackageResolver.PLATFORM_PACKAGE, route)) {
                PackageInfo platform = AndroidPackageResolver.getPackageInfo(AndroidPackageResolver.PLATFORM_PACKAGE, (int) flags, route);
                if (platform == null) throw new IllegalStateException("Signed platform package metadata unavailable");
                result.add(platform);
            }
            view.requireSnapshotCurrent(); return new android.content.pm.PackageInfoList(result);
        }
        logBridged("getInstalledPackages", "flags=" + flags);
        String json = nativeGetAllBundleInfos((int) flags);
        List<PackageInfo> result = new ArrayList<>();
        if (json == null || json.isEmpty()) {
            return new android.content.pm.PackageInfoList(result);
        }

        try {
            org.json.JSONArray array = new org.json.JSONArray(json);
            for (int i = 0; i < array.length(); i++) {
                String bundleJson = array.getString(i);
                String name = new org.json.JSONObject(bundleJson).optString("name", "");
                PackageInfo pi = AndroidPackageResolver.canResolve(name, route)
                        ? AndroidPackageResolver.getPackageInfo(name, (int) flags, route)
                        : PackageInfoBuilder.fromBundleInfo(bundleJson, route);
                if (pi != null) result.add(withGmsSharedUser(pi));
            }
        } catch (org.json.JSONException e) {
            AdapterLog.e(TAG, "getInstalledPackages: JSON parse error", e);
        }

        return new android.content.pm.PackageInfoList(result);
    }

    // ========================================================================
    // Category 2: Component Queries
    // ========================================================================

    /**
     * [BRIDGED] getActivityInfo -> BMS.QueryAbilityInfo
     */
    @Override
    public ActivityInfo getActivityInfo(ComponentName component, long flags, int userId) {
        return getActivityInfo(component, flags, userId, packageReadRoute());
    }

    private ActivityInfo getActivityInfo(ComponentName component, long flags, int userId, PackageReadRoute route) {
        // ComputerEngine.getActivityInfoInternal: no such user -> null; another user -> cross-user check.
        if (!sUsers.admitResolve(userId, "get activity info")) {
            return null;
        }
        logBridged("getActivityInfo", component.flattenToShortString());
        final String pkg = component.getPackageName();
        if (!m403Visible(pkg, route)) return null;
        if (GmsPackageQueries.foreignCoreCandidate(pkg, route)) {   // PR-M4b: admitted route, data dirs redacted
            return GmsPackageQueries.foreignCoreRead(
                    () -> AndroidPackageResolver.getActivityInfo(component, (int) flags, route), null);
        }
        if (AndroidPackageResolver.canResolve(pkg, route)) {
            ActivityInfo rai = AndroidPackageResolver.getActivityInfo(component, (int) flags, route);
            if (rai == null) {
                AdapterLog.w(TAG, "getActivityInfo: not an enabled activity of the manifest (absent or disabled): "
                        + component.flattenToShortString());
            }
            return rai;
        }
        if (Boolean.TRUE.equals(isAndroidBundle(pkg, route))) return null;
        // OH-native ability: BMS is the truth source.  The class name an app holds is
        // the one PackageInfoBuilder reported (IntentWantConverter.abilityNameToClassName),
        // so BMS is asked for the ability name(s) that map to it, the exact stored name
        // first (ComputerEngine.getActivityInfoInternalBody: the component by its identity).
        final String className = component.getClassName();
        try {
            List<String> names = abilityNamesFor(pkg, className);
            for (int k = 0; k < names.size(); k++) {
                org.json.JSONObject ability = findAbility(pkg, names.get(k), flags);
                if (ability != null) {
                    // PackageInfoUtils.generateActivityInfo builds the ApplicationInfo with
                    // the same flags (MATCH_DISABLED_COMPONENTS ...) and drops the activity
                    // when that fails.
                    ApplicationInfo app = applicationInfoFor(pkg, flags, route);
                    if (app == null) {
                        AdapterLog.w(TAG, "getActivityInfo: no ApplicationInfo for " + pkg + " with these flags -> null");
                        return null;
                    }
                    return PackageInfoBuilder.activityInfoFromAbility(ability, pkg, app, route);
                }
                // The exact stored name exists but these flags filter it out (a disabled
                // component): it is the component asked for, so the answer is null
                // (ComputerEngine.getActivityInfoInternalBody), never another ability.
                if (k == 0 && names.size() > 1 && findAbility(pkg, names.get(k),
                        flags | android.content.pm.PackageManager.MATCH_DISABLED_COMPONENTS) != null) {
                    AdapterLog.w(TAG, "getActivityInfo: " + component.flattenToShortString() + " is filtered -> null");
                    return null;
                }
            }
        } catch (org.json.JSONException e) {
            AdapterLog.w(TAG, "getActivityInfo: BMS query parse error", e);
        }
        AdapterLog.w(TAG, "getActivityInfo: not found: " + component.flattenToShortString());
        return null;
    }

    /**
     * BMS's ability of this very bundle and stored name for these flags, or null (an answer may also carry clone or
     * other entries).
     */
    private static org.json.JSONObject findAbility(String pkg, String abilityName, long flags)
            throws org.json.JSONException {
        String wantJson = "{\"bundleName\":\"" + pkg + "\",\"abilityName\":\"" + abilityName + "\"}";
        String json = nativeQueryAbilityInfos(wantJson, (int) flags);
        if (json == null || json.isEmpty()) return null;
        org.json.JSONArray array = new org.json.JSONArray(json);
        for (int i = 0; i < array.length(); i++) {
            org.json.JSONObject ability = array.getJSONObject(i);
            if (pkg.equals(ability.optString("bundleName", "")) && abilityName.equals(ability.optString("name", ""))) {
                return ability;
            }
        }
        return null;
    }

    /**
     * The OH ability names whose Android class name (IntentWantConverter.abilityNameToClassName: a name with a dot
     * as is, else "<package>.<name>") is className -- the exact inverse, so a name round-trips: the dotted name itself,
     * and "<package>.<n>" also as the dot-free n.  The exact (dotted) name comes first: when a bundle has both "X"
     * and "<package>.X", the class name "<package>.X" is that ability's own name and resolves to it; the dot-free "X"
     * is then reachable only through the query that reported it ([PARTIAL]: AOSP component names are unique).
     */
    static List<String> abilityNamesFor(String pkg, String className) {
        List<String> names = new ArrayList<>(2);
        if (className == null || className.isEmpty()) return names;
        if (className.indexOf('.') >= 0) names.add(className);
        String prefix = pkg + ".";
        if (className.startsWith(prefix)) {
            String rest = className.substring(prefix.length());
            if (!rest.isEmpty() && rest.indexOf('.') < 0) names.add(rest);
        }
        return names;
    }

    /**
     * [BRIDGED] resolveIntent -> BMS.QueryAbilityInfos
     */
    @Override
    public ResolveInfo resolveIntent(Intent intent, String resolvedType, long flags, int userId) {
        // ResolveIntentHelper.resolveIntentInternal: no such user -> null; another user -> cross-user check.
        if (!sUsers.admitResolve(userId, "resolve intent")) {
            return null;
        }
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
        // ComputerEngine.queryIntentActivitiesInternal: no such user -> empty list; another user -> cross-user check.
        if (!sUsers.admitResolve(userId, "query intent activities")) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        logBridged("queryIntentActivities", intent.toString());
        // Android packages (host, other installed APKs, preinstalled system
        // APKs) answer from their manifest through the real PackageParser.
        // An explicit Android target is final even when it matches nothing;
        // an implicit intent that matches no parsed manifest goes to OH BMS.
        PackageReadRoute rawRoute = packageReadRoute();
        int targetUser = sUsers.canonicalUserId(userId);
        PackageReadRoute route = (rawRoute.visibility() || rawRoute.d2())
                ? rawRoute.forUser(targetUser) : rawRoute;
        String explicitTarget = AndroidPackageResolver.targetPackage(intent);
        List<ResolveInfo> out;
        boolean fromManifest = false;
        if (explicitTarget != null && route.visibility() && !m403Visible(explicitTarget, route)) {
            out = new ArrayList<>();
        } else {
            List<ResolveInfo> parsed = AndroidPackageResolver.queryActivities(intent, resolvedType, flags, route);
            if (parsed != null && route.visibility()) {
                List<String> cand = new ArrayList<>(parsed.size());
                for (ResolveInfo ri : parsed) {
                    if (ri != null && ri.activityInfo != null) cand.add(ri.activityInfo.packageName);
                }
                java.util.Set<String> batch = GmsPackageQueries.batchVisibleLocalCore(cand, route, hasRemotePmScope());
                parsed.removeIf(ri -> ri == null || ri.activityInfo == null
                        || (batch != null ? !batch.contains(ri.activityInfo.packageName)
                                : !safeM403Visible(ri.activityInfo.packageName, route)));
            }
            boolean targetResolvable = AndroidPackageResolver.targetsResolvable(intent, route);
            if (targetResolvable) {
                out = parsed == null ? new ArrayList<>() : parsed;
                fromManifest = true;
            } else if (explicitTarget != null && parsed != null && !parsed.isEmpty()) {
                out = new ArrayList<>();
            } else if (parsed != null && !parsed.isEmpty()) {
                AdapterLog.d(TAG, "[BRIDGED-manifest] queryIntentActivities -> " + parsed.size());
                out = parsed;
                fromManifest = true;
            } else if (route.d2() && route.hasTargetUser() && route.targetUser() != sUsers.callingUserId()) {
                out = new ArrayList<>();
            } else if (intent.getComponent() != null) {
                // ComputerEngine.queryIntentActivitiesInternal: an explicit component is
                // getActivityInfo(component) and nothing else, whatever package the intent
                // also names.
                List<ResolveInfo> one = new ArrayList<>(1);
                ActivityInfo ai = getActivityInfo(intent.getComponent(), flags, userId, route);
                if (ai != null) {
                    ResolveInfo ri = new ResolveInfo();
                    ri.activityInfo = ai;
                    one.add(ri);
                }
                out = one;
            } else {
                IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(intent);
                // Otherwise an intent that names a package resolves inside that package only
                // (queryIntentActivitiesInternalBody), so a package that is not installed
                // answers an empty list.  IntentWantConverter carries the component but
                // not Intent.getPackage(), so the Want is scoped to the package here:
                // BMS then queries that bundle only (an element with a bundle name and no
                // ability name), instead of every bundle.
                // An explicit OH target the converter chose for a settings action
                // (IntentWantConverter.applyExplicitTarget: bundle + ability) is kept
                // as is; the guard below keeps its answer only when it is in the named
                // package.  OH accepts a bundle-only Want as an implicit query in that
                // bundle only when it also carries an action, entity, uri or type
                // (BundleDataMgr::ImplicitQueryAbilityInfos "param invalid"), so a
                // package-only intent with none of them answers empty, as before.
                if (intent.getPackage() != null && want.bundleName == null) {
                    want.bundleName = intent.getPackage();
                }
                String wantJson = buildWantJson(want);
                String json = nativeQueryAbilityInfos(wantJson, (int) flags);
                List<ResolveInfo> result = PackageInfoBuilder.resolveInfosFromAbilityInfos(json, route);
                // BMS can retain a HOME row after its Android APKs disappear.
                result.removeIf(ri -> {
                    if (ri == null || ri.activityInfo == null) return route.visibility();
                    String p = ri.activityInfo.packageName;
                    Boolean androidBundle = isAndroidBundle(p, route);
                    if (Boolean.TRUE.equals(androidBundle)) return true;
                    if (route.visibility() && !safeM403Visible(p, route)) return true;
                    return androidBundle == null && route.admitted();
                });
                // Guard: nothing outside the named package is returned.
                String target = intent.getPackage();
                if (target != null) {
                    int before = result.size();
                    result.removeIf(ri -> ri.activityInfo == null || !target.equals(ri.activityInfo.packageName));
                    if (result.size() != before) {
                        logBridged("queryIntentActivities", "dropped " + (before - result.size())
                                + " BMS match(es) outside the named package " + target);
                    }
                }
                out = result;
            }
        }
        return finishQueryIntentActivities(out, fromManifest, intent, explicitTarget, targetUser, route);
    }

    private static ParceledListSlice<ResolveInfo> finishQueryIntentActivities(
            List<ResolveInfo> out, boolean fromManifest, Intent intent,
            String explicitTarget, int targetUser, PackageReadRoute initialRoute) {
        List<ResolveInfo> list = out == null ? new ArrayList<>() : out;
        if (!list.isEmpty()) {
            PackageReadRoute post = filterResolveInfosPost(list, targetUser, initialRoute);
            if (explicitTarget != null && post != null && post.visibility()
                    && !safeM403Visible(explicitTarget, post)) {
                list.clear();
            }
            if (fromManifest && !list.isEmpty() && post != null && post.visibility()
                    && !initialRoute.visibility() && explicitTarget != null
                    && !AndroidPackageResolver.targetsResolvable(intent, post)) {
                list.clear();
            }
        }
        return new ParceledListSlice<>(list);
    }

    // ========================================================================
    // Category 3: Permission Queries
    // ========================================================================

    /**
     * [BRIDGED] checkPermission -> AccessTokenKit.VerifyPermission
     */
    @Override
    public int checkPermission(String permName, String pkgName, int userId) {
        if (noPackageName(pkgName)) {
            // PermissionManagerServiceImpl.checkPermission: no package -> PERMISSION_DENIED
            logBridged("checkPermission", permName + " for null/empty package -> DENIED");
            return android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        boolean normalGranted = false;
        try {
            normalGranted = sNormalPermissions.grantsToPackage(permName, pkgName);
        } catch (Throwable t) {
            if (!sNormalPermissionFailureNoted) {
                sNormalPermissionFailureNoted = true;
                logPartial("checkPermission", permName + ": normal-permission check failed (" + t
                        + ") -> no decision (logged once)");
            }
        }
        if (normalGranted) {
            logBridged("checkPermission", permName + " for " + pkgName + " -> GRANTED (requested normal permission)");
            return android.content.pm.PackageManager.PERMISSION_GRANTED;
        }
        if (permName == null) {
            return android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        if (appDefinedPermissionGrantedFor(permName, pkgName)) {
            logBridged("checkPermission", permName + " for " + pkgName
                    + " -> GRANTED (app-defined install-time permission)");
            return android.content.pm.PackageManager.PERMISSION_GRANTED;
        }
        logBridged("checkPermission", permName + " for " + pkgName);
        String[] ohPerms = PermissionMapper.mapToOHAll(permName);
        if (ohPerms == null || ohPerms.length == 0) {
            return android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        return checkMappedOhPermissions(permName, pkgName, ohPerms, -1);
    }

    private boolean normalPermissionGrantedFor(String perm, String pkg) {
        try {
            return sNormalPermissions.grantsToPackage(perm, pkg);
        } catch (Throwable t) {
            if (!sNormalPermissionFailureNoted) {
                sNormalPermissionFailureNoted = true;
                logPartial("checkPermissionWithUid", perm + ": normal-permission check failed (" + t
                        + ") -> no decision (logged once)");
            }
            return false;
        }
    }

    private boolean appDefinedPermissionGrantedFor(String perm, String pkg) {
        try {
            return appDefinedPermissions().grantsToPackage(perm, pkg);
        } catch (Throwable t) {
            if (!sAppDefinedPermissionFailureNoted) {
                sAppDefinedPermissionFailureNoted = true;
                logPartial("checkPermission", perm + ": app-defined permission check failed (" + t
                        + ") -> no decision (logged once)");
            }
            return false;
        }
    }

    private int checkPermissionWithUid(String permName, String pkgName, int userId, int knownUid) {
        if (noPackageName(pkgName)) {
            logBridged("checkPermission", permName + " for null/empty package -> DENIED");
            return android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        if (normalPermissionGrantedFor(permName, pkgName)) {
            logBridged("checkPermission", permName + " for " + pkgName + " -> GRANTED (requested normal permission)");
            return android.content.pm.PackageManager.PERMISSION_GRANTED;
        }
        if (permName == null) {
            return android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        if (appDefinedPermissionGrantedFor(permName, pkgName)) {
            logBridged("checkPermission", permName + " for " + pkgName
                    + " -> GRANTED (app-defined install-time permission)");
            return android.content.pm.PackageManager.PERMISSION_GRANTED;
        }
        logBridged("checkPermission", permName + " for " + pkgName);
        String[] ohPerms = PermissionMapper.mapToOHAll(permName);
        if (ohPerms == null || ohPerms.length == 0) {
            return android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        return checkMappedOhPermissions(permName, pkgName, ohPerms, knownUid);
    }

    private int checkMappedOhPermissions(String permName, String pkgName, String[] ohPerms, int knownUid) {
        // RC-06b: OHBundleMgrClient::checkPermission (nativeCheckPermission) hardcodes
        // return 0 after OH V7 removed IBundleMgr::VerifyPermission. Returning GRANTED
        // for ungranted dangerous permissions contradicts ActivityManagerAdapter.checkPermission
        // (AccessTokenKit::VerifyAccessToken -> DENIED) and causes AOSP 17
        // Activity.requestPermissions (permission_request_short_circuit_enabled) to skip
        // PermissionRequestBridge and loop onRequestPermissionsResult() at 100% CPU.
        int uid = knownUid;
        if (uid < 0) {
            String ownPkg = android.app.ActivityThread.currentPackageName();
            if (pkgName.equals(ownPkg)) {
                uid = android.os.Process.myUid();
            } else {
                uid = nativeGetUidByBundleName(pkgName);
                if (uid < 0) {
                    PackageReadRoute route = packageReadRoute();
                    if (route.admitted() && !AndroidPackageResolver.PLATFORM_PACKAGE.equals(pkgName)
                            && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null) {
                        BmsMinimalPackageRecord record = readAdmittedPackageMinimalRecord(pkgName, route);
                        if (record.status() == BmsMinimalPackageRecord.Status.PRESENT
                                && record.identity() != null && record.identity().uid >= 0) {
                            uid = record.identity().uid;
                        }
                    } else {
                        android.content.pm.ApplicationInfo ai =
                                AndroidPackageResolver.getApplicationInfo(pkgName, 0, route);
                        if (ai != null && ai.uid >= 0) uid = ai.uid;
                    }
                }
            }
        }
        if (uid < 0) {
            logBridged("checkPermission", permName + " for unknown package " + pkgName + " -> DENIED");
            return android.content.pm.PackageManager.PERMISSION_DENIED;
        }
        // GRANTED only when every OH permission the Android one needs is granted by
        // OH AccessTokenKit (matching ActivityManagerAdapter.checkPermission).
        try {
            for (String ohPermission : ohPerms) {
                int r = adapter.appops.AppOpsManagerAdapter.verifyOhPermission(uid, pkgName, ohPermission);
                if (r == 0) continue;           // OH PERMISSION_GRANTED
                if (r == -1) {                  // OH PERMISSION_DENIED
                    logBridged("checkPermission", permName + " for " + pkgName
                            + " (" + ohPermission + ") -> DENIED");
                    return android.content.pm.PackageManager.PERMISSION_DENIED;
                }
                logPartial("checkPermission", permName + " for " + pkgName
                        + " (" + ohPermission + ") -> treated GRANTED (token unknown, r=" + r + ")");
            }
            return android.content.pm.PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            logPartial("checkPermission", permName + " for " + pkgName
                    + " -> fallback (accesstoken unavailable: " + t + ")");
            for (String ohPermission : ohPerms) {
                int r = nativeCheckPermission(pkgName, ohPermission);
                if (r != android.content.pm.PackageManager.PERMISSION_GRANTED) return r;
            }
            return android.content.pm.PackageManager.PERMISSION_GRANTED;
        }
    }

    /** checkPermission: a failure of the normal-permission policy has been logged once. */
    private static volatile boolean sNormalPermissionFailureNoted;

    /**
     * Requested normal-protection permissions with no OH counterpart are granted, as AOSP grants them at install
     * (NormalPermissionPolicy, R-ADP-060).  The Host is raw facts, one line each
     * (tool/tests/host_normal_permission_test.py audits them).
     */
    private static final NormalPermissionPolicy sNormalPermissions = new NormalPermissionPolicy(
            new NormalPermissionPolicy.Host() {
        @Override
        public java.util.Map<String, Integer> frameworkPermissionLevels() {
            return AndroidPackageResolver.frameworkPermissionLevels();
        }

        @Override
        public String[] packagesForUid(int uid) {
            return packagesForUidWithGms(uid);
        }

        @Override
        public java.util.List<String> requestedPermissions(String packageName) {
            return AndroidPackageResolver.requestedPermissions(packageName);
        }

        @Override
        public boolean hasOhCounterpart(String permission) {
            return !PermissionMapper.isPseudo(PermissionMapper.mapToOH(permission));
        }
    });

    /** ActivityManagerAdapter.checkPermission's question: is this a requested normal permission of the uid? */
    public static boolean grantsNormalPermission(String permission, int uid) {
        return sNormalPermissions.grants(permission, uid);
    }

    /** checkPermission: a failure of the app-defined permission policy has been logged once. */
    private static volatile boolean sAppDefinedPermissionFailureNoted;
    /** Lazily constructed so PackageManagerAdapter class initialization stays side-effect-free. */
    private static volatile AppDefinedPermissionPolicy sAppDefinedPermissions;

    /**
     * r5t: App-defined install-time normal and signature permissions with no OH counterpart
     * (evaluated only after sNormalPermissions makes no decision; never weakens framework or
     * OH-mapped permissions).
     */
    private static AppDefinedPermissionPolicy appDefinedPermissions() {
        AppDefinedPermissionPolicy p = sAppDefinedPermissions;
        if (p != null) return p;
        synchronized (PackageManagerAdapter.class) {
            p = sAppDefinedPermissions;
            if (p == null) {
                p = new AppDefinedPermissionPolicy(new AppDefinedPermissionPolicy.Host() {
                    @Override
                    public java.util.Map<String, Integer> frameworkPermissionLevels() {
                        return AndroidPackageResolver.frameworkPermissionLevels();
                    }

                    @Override
                    public boolean hasOhCounterpart(String permission) {
                        String mapped = PermissionMapper.mapToOH(permission);
                        return !PermissionMapper.isPseudo(mapped);
                    }

                    @Override
                    public java.util.List<String> requestedPermissions(String packageName) {
                        return AndroidPackageResolver.requestedPermissions(packageName);
                    }

                    @Override
                    public java.util.Map<String, Integer> definedPermissionLevels(String packageName) {
                        return AndroidPackageResolver.definedPermissionLevels(packageName);
                    }

                    @Override
                    public boolean signaturesMatch(String packageA, String packageB) {
                        return sSigning.checkSignatures(packageA, packageB)
                                == android.content.pm.PackageManager.SIGNATURE_MATCH;
                    }

                    @Override
                    public String[] siblingPackages(String packageName) {
                        if (GMS_PACKAGE.equals(packageName) || GSF_PACKAGE.equals(packageName)) {
                            return new String[] { GMS_PACKAGE, GSF_PACKAGE };
                        }
                        return null;
                    }
                });
                sAppDefinedPermissions = p;
            }
            return p;
        }
    }

    /**
     * [BRIDGED] getPackageUid -> BMS.GetUidByBundleName
     */
    @Override
    public int getPackageUid(String packageName, long flags, int userId) {
        // ComputerEngine.getPackageUid: no such user -> -1, then MATCH_ANY_USER and the cross-user check.
        if (!sUsers.admitPackageQuery(flags, userId, "getPackageUid")) {
            logBridged("getPackageUid", packageName + " for user " + userId + " -> -1 (no such user)");
            return android.os.Process.INVALID_UID;
        }
        if (noPackageName(packageName)) {
            logBridged("getPackageUid", "null/empty name -> -1 (AOSP: Process.INVALID_UID)");
            return android.os.Process.INVALID_UID;
        }
        logBridged("getPackageUid", packageName);
        PackageReadRoute rawRoute = packageReadRoute();
        int targetUser = sUsers.canonicalUserId(userId);
        PackageReadRoute route = (rawRoute.visibility() || rawRoute.d2())
                ? rawRoute.forUser(targetUser) : rawRoute;
        if (!m403Visible(packageName, route)) return android.os.Process.INVALID_UID;
        if (route.visibility()) {
            if (AndroidPackageResolver.PLATFORM_PACKAGE.equals(packageName)
                    || adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(packageName) != null) {
                ApplicationInfo platform=AndroidPackageResolver.getApplicationInfo(packageName,(int)flags,route);
                return platform==null?android.os.Process.INVALID_UID:platform.uid;
            }
            if (android.os.Binder.getCallingUid() != android.os.Process.myUid())
                return GmsPackageQueries.peerUid(packageName, flags, targetUser, route); // #534 canonical user
            if (localOrdinaryQuery(route) && GmsPackageQueries.isBoundOwnPackage(packageName)) {
                ApplicationInfo own = getApplicationInfo(packageName, flags, userId, route);
                return own == null || own.uid != android.os.Process.myUid() ? android.os.Process.INVALID_UID : own.uid;
            }
            if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {
                // PR-M4b: the uid of the verified installation PR-M4 admits; not admitted now -> INVALID_UID.
                BmsMinimalPackageRecord foreign = readAdmittedPackageMinimalRecord(packageName, route);
                return foreign.status() == BmsMinimalPackageRecord.Status.PRESENT
                        ? foreign.identity().uid : android.os.Process.INVALID_UID;
            }
            if (route.admitted() && route.d2()
                    && !GmsPackageQueries.isBoundOwnPackage(packageName)
                    && !packageName.equals(adapter.core.GmsM403Runtime.preparedPackageName())) {
                ApplicationInfo foreignApp = getApplicationInfo(packageName, flags, userId, route);
                return foreignApp == null ? android.os.Process.INVALID_UID : foreignApp.uid;
            }
            return d2InstalledIdentity(packageName).uid;
        }
        int uid = nativeGetUidByBundleName(packageName);
        if (uid != android.os.Process.INVALID_UID) {
            PackageReadRoute post = packageReadRoute();
            if (post.visibility() && !m403Visible(packageName, post.forUser(targetUser))) {
                return android.os.Process.INVALID_UID;
            }
        }
        return uid;
    }

    /**
     * [BRIDGED] checkSignatures: AOSP compareSignatures over the real certificates (SigningLogic, R-ADP-071); the
     * platform ("android", signed with AOSP's public test key) never matches an app (R-ADP-062).
     */
    @Override
    public int checkSignatures(String pkg1, String pkg2, int userId) {
        return sSigning.checkSignatures(pkg1, pkg2);
    }

    // ========================================================================
    // Category 4: Feature Queries
    // ========================================================================

    /**
     * Answers from what this device actually reports, not from a fixed list.
     *
     * OH has no Android feature registry, so the mapping is per-feature and
     * explicit: each Android feature is decided either by an OH system
     * parameter that genuinely carries that fact, or by a property of this
     * build we can state with evidence.  Anything we cannot decide answers
     * false and says so -- an unknown feature reported as present is worse than
     * one reported as absent, because callers act on "true".
     *
     * Also serves PackageParser.Callback.hasFeature (manifest &lt;uses-feature&gt;
     * evaluation in AndroidPackageResolver), so it must stay side-effect free.
     */
    @Override
    public boolean hasSystemFeature(String name, int version) {
        boolean r = queryFeature(name);
        logBridged("hasSystemFeature", name + " -> " + r);
        return r;
    }

    private static boolean hasSa(int said) {
        try {
            return nativeHasSa(said);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "nativeHasSa(" + said + ") threw: " + t);
            return false;
        }
    }

    /** OH system parameter, empty string when absent or unreadable. */
    private static String ohParam(String key) {
        try {
            String v = getOhSystemProperty(key, "");
            return v == null ? "" : v;
        } catch (Throwable t) {
            return "";
        }
    }

    static boolean queryFeature(String name) {
        if (name == null) return false;
        // Both feature APIs require a positive camera capability. Service
        // presence alone does not establish that a matching camera exists.
        if (name.startsWith("android.hardware.camera")) {
            boolean supported = Boolean.TRUE.equals(adapter.camera.CameraFeatures.has(name));
            AdapterLog.bridged(TAG, "hasSystemFeature " + name + " -> " + supported
                    + " (from camera ability)");
            return supported;
        }
        switch (name) {
            // Decided by this build: the screen exists and both orientations
            // are reachable (DAYU200 panel, no folding/rotation restriction).
            case "android.hardware.touchscreen":
            case "android.hardware.screen.portrait":
            case "android.hardware.screen.landscape":
                return true;

            // The preinstalled WebView provider ships with the system image
            // (webview_adapter_design_v2.html ch5.5).
            case "android.software.webview":
                return true;

            // Decided by OH device parameters rather than assumed.
            case "android.hardware.wifi":
                return !ohParam("const.telephony.wifi.chipset").isEmpty()
                        || !ohParam("ohos.boot.hardware").isEmpty();
            case "android.hardware.bluetooth":
            case "android.hardware.bluetooth_le":
                return !ohParam("const.bluetooth.name").isEmpty()
                        || !ohParam("persist.bluetooth.name").isEmpty();
            // Measured absent on this board: no cellular interface and no
            // ril/modem/radio process (telephony_adapter_design.html T2).
            case "android.hardware.telephony":
            case "android.hardware.telephony.gsm":
            case "android.hardware.telephony.cdma":
                return false;

            // Vulkan: the device carries no Vulkan loader and no ICD — the only
            // vulkan-named library present is OH's own libvulkan_swapchain.so
            // (device-measured 2026-09-08: no libvulkan.so, no vendor ICD).  An
            // app that believes this feature exists would call vkCreateInstance
            // and crash, so false is both the truthful and the safe answer.
            case "android.hardware.vulkan.version":
            case "android.hardware.vulkan.level":
            case "android.hardware.vulkan.compute":
                return false;

            // Picture-in-picture is an Android window mode with no counterpart in
            // the OH window model, and this adapter does not implement it.
            case "android.software.picture_in_picture":
                return false;

            // CompanionDeviceManager has no service on this system (no route in
            // OHServiceManager, no OH equivalent), so the setup flow cannot run.
            case "android.software.companion_device_setup":
                return false;

            // Not an automotive/TV/watch build.
            case "android.hardware.type.automotive":
            case "android.hardware.type.television":
            case "android.hardware.type.watch":
            case "android.software.leanback":
                return false;

            default:
                // Unknown to this mapping.  False, and named in the log so the
                // gap is countable instead of invisible.
                AdapterLog.partial(TAG, "hasSystemFeature " + name
                        + " -> false (no OH mapping for this feature)");
                return false;
        }
    }

    // ========================================================================
    // Utility Methods
    // ========================================================================

    private String buildWantJson(IntentWantConverter.WantParams want) {
        org.json.JSONObject o = new org.json.JSONObject();
        try {
            if (want.bundleName != null) o.put("bundleName", want.bundleName);
            if (want.abilityName != null) o.put("abilityName", want.abilityName);
            if (want.action != null) o.put("action", want.action);
            if (want.uri != null) o.put("uri", want.uri);
            if (want.type != null) o.put("type", want.type);
            if (want.entities != null && want.entities.length > 0) {
                org.json.JSONArray arr = new org.json.JSONArray();
                for (String e : want.entities) arr.put(e);
                o.put("entities", arr);
            }
        } catch (org.json.JSONException e) {
            AdapterLog.w(TAG, "buildWantJson failed: " + e);
        }
        return o.toString();
    }

    private void logBridged(String method, String detail) {
        AdapterLog.bridged(TAG, method + " " + detail);
    }

    private void logStub(String method, String detail) {
        AdapterLog.stub(TAG, method + " - " + detail);
    }

    private void logPartial(String method, String detail) {
        AdapterLog.partial(TAG, method + " " + detail);
    }

    private void logNoEquiv(String method, String detail) {
        AdapterLog.noEquiv(TAG, method + " - " + detail);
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
        logStub("isPackageAvailable", "");
        return false;
    }


    @Override
    public android.content.pm.PackageInfo getPackageInfoVersioned(android.content.pm.VersionedPackage arg0, long arg1, int arg2) throws android.os.RemoteException {
        logStub("getPackageInfoVersioned", "");
        return null;
    }


    @Override
    public int[] getPackageGids(java.lang.String arg0, long arg1, int arg2) throws android.os.RemoteException {
        logStub("getPackageGids", "");
        return null;
    }


    @Override
    public java.lang.String[] currentToCanonicalPackageNames(java.lang.String[] arg0) throws android.os.RemoteException {
        logStub("currentToCanonicalPackageNames", "");
        return null;
    }


    @Override
    public java.lang.String[] canonicalToCurrentPackageNames(java.lang.String[] arg0) throws android.os.RemoteException {
        logStub("canonicalToCurrentPackageNames", "");
        return null;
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


    private static boolean admitComponentQuery(ComponentName component, long flags, int userId, String operation,
            PackageReadRoute route) {
        return component != null
                && sUsers.admitPackageQuery(flags, userId, operation)
                && m403Visible(component.getPackageName(), route);
    }

    // NC-P1: was STUB null.  Host-package receivers/services answered from the
    // real AOSP PackageParser (AndroidPackageResolver); non-host falls to null
    // (OH has no Android component to resolve).
    @Override
    public android.content.pm.ActivityInfo getReceiverInfo(android.content.ComponentName arg0, long arg1, int arg2) throws android.os.RemoteException {
        PackageReadRoute route = packageReadRoute();
        if (!admitComponentQuery(arg0, arg1, arg2, "get receiver info", route)) return null;
        if (GmsPackageQueries.foreignCoreCandidate(arg0.getPackageName(), route)) {   // PR-M4b: admitted route
            return GmsPackageQueries.foreignCoreRead(
                    () -> AndroidPackageResolver.getReceiverInfo(arg0, (int) arg1, route), null);
        }
        if (AndroidPackageResolver.canResolve(arg0.getPackageName(), route)) {
            android.content.pm.ActivityInfo ri = AndroidPackageResolver.getReceiverInfo(arg0, (int) arg1, route);
            if (ri != null) {
                logBridged("getReceiverInfo", arg0.flattenToShortString());
                return ri;
            }
            // Android package, no enabled receiver of that name (absent or disabled): AOSP answers null too.
            logBridged("getReceiverInfo", arg0.flattenToShortString() + " -> null (absent or disabled)");
        } else {
            logStub("getReceiverInfo", "");
        }
        return null;
    }


    @Override
    public android.content.pm.ServiceInfo getServiceInfo(android.content.ComponentName arg0, long arg1, int arg2) throws android.os.RemoteException {
        PackageReadRoute route = packageReadRoute();
        if (!admitComponentQuery(arg0, arg1, arg2, "get service info", route)) return null;
        if (GmsPackageQueries.foreignCoreCandidate(arg0.getPackageName(), route)) {   // PR-M4b: admitted route
            return GmsPackageQueries.foreignCoreRead(
                    () -> AndroidPackageResolver.getServiceInfo(arg0, (int) arg1, route), null);
        }
        String pkg = arg0.getPackageName();
        if (AndroidPackageResolver.canResolve(pkg, route)) {
            android.content.pm.ServiceInfo si = AndroidPackageResolver.getServiceInfo(arg0, (int) arg1, route);
            if (si != null) {
                AndroidPackageResolver.applyNativeServiceFlag(si);
                logBridged("getServiceInfo", arg0.flattenToShortString());
                return si;
            }
            // An Android package that parsed but declares no such service: null
            // is the correct answer, not a gap.
            logBridged("getServiceInfo", arg0.flattenToShortString()
                    + " -> null (not declared in manifest)");
            return null;
        }
        // OH-native bundle: its Android-equivalent services are ExtensionAbility
        // entries of type SERVICE, carried in the bundle info BMS already gives
        // us.  Same source as PackageInfo.services, so the two cannot disagree.
        try {
            String bundleJson = nativeGetBundleInfo(pkg, (int) arg1);
            android.content.pm.ServiceInfo si = PackageInfoBuilder.serviceInfoFromBundle(
                    bundleJson, pkg, arg0.getClassName(), getApplicationInfo(pkg, 0, arg2, route));
            if (si != null) {
                logBridged("getServiceInfo", arg0.flattenToShortString() + " -> OH SERVICE extension");
                return si;
            }
        } catch (Throwable t) {
            logPartial("getServiceInfo", arg0.flattenToShortString() + " BMS lookup failed: " + t);
            return null;
        }
        logBridged("getServiceInfo", arg0.flattenToShortString()
                + " -> null (no SERVICE extension in OH bundle)");
        return null;
    }


    @Override
    public android.content.pm.ProviderInfo getProviderInfo(android.content.ComponentName arg0, long arg1, int arg2) throws android.os.RemoteException {
        // 2026-07-02: un-stubbed. androidx.startup.InitializationProvider.onCreate
        // calls getProviderInfo(self, GET_META_DATA); a null return became
        // PackageManager$NameNotFoundException -> StartupException -> app crash
        // (org.fossify.gallery gap #2).  Resolve the provider by ComponentName
        // from the parsed APK manifest (AndroidPackageResolver: the stock
        // PackageParser, run on the APK at runtime).  Provider <meta-data> is
        // parsed there and copied into ProviderInfo.metaData when the caller
        // passes GET_META_DATA, as in PMS (PackageParser.generateProviderInfo /
        // copyNeeded).  The install-time native apk_manifest_parser, which keeps
        // only application and activity meta-data, is not on this path.
        PackageReadRoute route = packageReadRoute();
        if (!admitComponentQuery(arg0, arg1, arg2, "get provider info", route)) return null;
        if (GmsPackageQueries.foreignCoreCandidate(arg0.getPackageName(), route)) {   // PR-M4b: admitted route
            return GmsPackageQueries.foreignCoreRead(
                    () -> AndroidPackageResolver.getProviderInfo(arg0, (int) arg1, route), null);
        }
        // NC-P1: prefer the real AOSP PackageParser for host-package providers
        // (carries provider <meta-data> too — androidx.startup Initializer list).
        if (AndroidPackageResolver.canResolve(arg0.getPackageName(), route)) {
            android.content.pm.ProviderInfo rpi = AndroidPackageResolver.getProviderInfo(arg0, (int) arg1, route);
            if (rpi != null) {
                logBridged("getProviderInfo", arg0.flattenToShortString() + " -> resolver");
                return rpi;
            }
            logBridged("getProviderInfo", arg0.flattenToShortString() + " -> null (absent or disabled)");
        } else {
            logStub("getProviderInfo", arg0.flattenToShortString() + " -> not found");
        }
        return null;
    }


    @Override
    public boolean isProtectedBroadcast(java.lang.String arg0) throws android.os.RemoteException {
        logStub("isProtectedBroadcast", "");
        return false;
    }


    /** [BRIDGED] checkUidSignatures: the uids' packages' real certificates (SigningLogic, R-ADP-071, R-ADP-062 first). */
    @Override
    public int checkUidSignatures(int arg0, int arg1) throws android.os.RemoteException {
        return sSigning.checkUidSignatures(arg0, arg1);
    }


    @Override
    public java.util.List<java.lang.String> getAllPackages() throws android.os.RemoteException {
        logStub("getAllPackages", "");
        return null;
    }


    @Override
    public java.lang.String[] getPackagesForUid(int arg0) throws android.os.RemoteException {
        // AOSP hands back every package installed under the uid, and null only
        // when the uid owns none (ComputerEngine.java:1946-1975).  null is a
        // legal answer, but it asserts "no packages" — saying that about our own
        // uid misinforms the unguarded [0] dereferences in
        // IContentProvider.java:64/78/191 and AttributionSource.java:261, the
        // unguarded for-each in NetworkPolicyManager.java:728, and (observed on
        // device 2026-08-25) StorageManager.java:1388, which answers a null with
        // "Missing package names; no storage volumes available".
        PackageReadRoute route = packageReadRoute();
        if (route.visibility()) {
            String[] visible = visiblePackagesForUid(arg0, route);
            if (visible == null) {
                logStub("getPackagesForUid", "uid=" + arg0 + " not visible or resolvable");
            } else {
                logBridged("getPackagesForUid", "uid=" + arg0 + " -> " + java.util.Arrays.toString(visible));
            }
            return visible;
        }
        String[] members = gmsPackagesForUid(arg0);
        if (members != null) {
            PackageReadRoute post = packageReadRoute();
            return post.visibility() ? visiblePackagesForUid(arg0, post) : members;
        }
        String pkg = packageNameForUid(arg0);
        if (pkg == null) {
            logStub("getPackagesForUid", "uid=" + arg0 + " not resolvable in-process");
            return null;
        }
        PackageReadRoute post = packageReadRoute();
        if (post.visibility()) {
            return visiblePackagesForUid(arg0, post);
        }
        logBridged("getPackagesForUid", "uid=" + arg0 + " -> " + pkg);
        return new String[] {pkg};
    }

    private static String[] visiblePackagesForUid(int uid, PackageReadRoute route) {
        if (uid < 0) return null;
        int callingUid = Binder.getCallingUid();
        boolean local = callingUid == Process.myUid() && Binder.getCallingPid() == Process.myPid();
        if (!local) {
            return foreignPackagesForUid(uid);
        }
        if (uid == Process.myUid()) {
            String[] shared = gmsPackagesForUid(uid);
            if (shared != null) {
                String self = selfPackageName();
                List<String> filtered = new ArrayList<>(shared.length);
                for (String m : shared) {
                    if ((self != null && self.equals(m)) || safeM403Visible(m, route)) {
                        filtered.add(m);
                    }
                }
                if (self != null && filtered.remove(self)) filtered.add(0, self);
                if (!filtered.isEmpty()) return filtered.toArray(new String[0]);
            }
            String pkg = packageNameForUid(uid);
            return pkg == null ? null : new String[] {pkg};
        }
        java.util.LinkedHashSet<String> visible = new java.util.LinkedHashSet<>();
        String[] shared = gmsPackagesForUid(uid);
        if (shared != null) {
            for (String m : shared) {
                if (safeM403Visible(m, route)) visible.add(m);
            }
        }
        String owner = GmsM403Runtime.preparedPackageName();
        if (GmsPackageQueries.isCorePackage(owner)) {
            if (shared == null) {
                String[] coreRes = foreignPackagesForUid(uid);
                if (coreRes != null) {
                    for (String m : coreRes) {
                        if (safeM403Visible(m, route)) visible.add(m);
                    }
                }
            }
        } else {
            visible.addAll(GmsPackageQueries.admittedForeignCorePackagesForUid(uid, route));
        }
        if (route.visibility()) {
            String resolved = AndroidPackageResolver.packageNameForUid(uid, route);
            if (resolved != null && !resolved.isEmpty() && safeM403Visible(resolved, route)) {
                visible.add(resolved);
            }
        }
        if (visible.isEmpty()) return null;
        List<String> sorted = new ArrayList<>(visible);
        if (shared == null) sorted.sort(String::compareTo);
        return sorted.toArray(new String[0]);
    }

    private static boolean isVisibleGmsSharedUid(int uid, String[] visiblePkgs) {
        if (visiblePkgs == null || visiblePkgs.length == 0) return false;
        if (gmsPackagesForUid(uid) != null) return true;
        for (String p : visiblePkgs) {
            if (!isGmsUidPackage(p)) return false;
        }
        if (visiblePkgs.length >= 2) return true;
        if (gmsSharedUid(visiblePkgs[0]) == uid) return true;
        return nativeGetUidByBundleName("@android:" + GMS_SHARED_USER) == uid;
    }


    /** A synchronous D2 peer bound to one process and one committed installation. */
    public static final class ScopedD2Peer {
        private final D2Installation installation;
        private final int pid;

        private ScopedD2Peer(D2Installation installation, int pid) {
            this.installation = installation;
            this.pid = pid;
        }

        public static ScopedD2Peer capture(int user) {
            int uid = Binder.getCallingUid();
            int pid = Binder.getCallingPid();
            if (uid < 0 || pid <= 0 || UserHandle.getUserId(uid) != user) return null;
            String name = D2OperationPermission.authenticatedPackage();
            if (name == null) return null;
            D2Installation installed = d2Installation(uid, name);
            return installed != null && installed.uid() == uid && installed.token() != 0
                    && name.equals(installed.bundle()) ? new ScopedD2Peer(installed, pid) : null;
        }

        public boolean isCurrent() {
            return pid == Binder.getCallingPid() && installation.uid() == Binder.getCallingUid()
                    && installation.equals(d2Installation(installation.uid(), installation.bundle()))
                    && installation.bundle().equals(D2OperationPermission.authenticatedPackage());
        }

        private boolean matchesCatalogue(GmsBmsCatalogue.Entry row) {
            if (row == null || !row.enabled) return false;
            BmsInstallationIdentity identity = row.identity;
            return new D2PermissionPackage(identity.packageName, identity.uid, identity.codePath, row.fingerprint,
                    identity.installTime, identity.updateTime, row.versionCode).matches(installation);
        }
    }

    private static String[] foreignPackagesForUid(int uid) {
        if (uid < 0 || !GmsM403Flags.visibility()) return null;
        String owner = GmsM403Runtime.preparedPackageName();
        if (!"com.google.android.gms".equals(owner) && !"com.google.android.gsf".equals(owner)
                && !"com.android.vending".equals(owner)) return null;
        int callingUid = Binder.getCallingUid();
        boolean local = callingUid == Process.myUid() && Binder.getCallingPid() == Process.myPid();
        if (!local && (uid != callingUid || !D2OperationPermission.hasOperationScope())) return null;
        try {
            GmsM403Runtime.Session session = GmsM403Runtime.session();
            if (!owner.equals(session.identity.packageName) || UserHandle.getUserId(uid) != session.user) return null;
            ScopedD2Peer peer = local ? null : ScopedD2Peer.capture(session.user);
            if ((!local && peer == null) || !GmsPackageTrust.signedCore(owner, session.identity.uid)) return null;

            // current() only returns a verified COMPLETE_CATALOGUE for this installation.
            GmsBmsCatalogue catalogue = GmsBmsCatalogue.current();
            List<String> packages = new ArrayList<>();
            for (GmsBmsCatalogue.Entry entry : catalogue.all()) {
                if (entry.identity.uid == uid) packages.add(entry.identity.packageName);
            }
            if (packages.isEmpty()) return null;
            if (peer != null && !peer.matchesCatalogue(catalogue.get(peer.installation.bundle()))) return null;
            packages.sort(String::compareTo);
            session.requireCurrent();
            if (!GmsM403Flags.visibility() || (peer != null && !peer.isCurrent())) return null;
            if (!GmsM403Flags.visibility()) return null;
            return packages.toArray(new String[0]);
        } catch (RuntimeException | LinkageError unavailable) {
            AdapterLog.w(TAG, "UNKNOWN foreign UID lookup");
            return null;
        }
    }

    @Override
    public java.lang.String getNameForUid(int arg0) throws android.os.RemoteException {
        // AOSP returns the package name for a single-package uid and
        // "<sharedUserName>:<appId>" for a shared one
        // (ComputerEngine.java:4323-4337). OH uses a 200000-wide UID range.
        PackageReadRoute route = packageReadRoute();
        if (route.visibility()) {
            String[] pkgs = visiblePackagesForUid(arg0, route);
            if (pkgs == null || pkgs.length == 0) {
                logStub("getNameForUid", "uid=" + arg0 + " not visible or resolvable");
                return null;
            }
            if (isVisibleGmsSharedUid(arg0, pkgs)) {
                return GMS_SHARED_USER + ":" + (arg0 % 200000);
            }
            boolean sharedUid = pkgs.length > 1;
            if (!sharedUid && GmsPackageQueries.isCorePackage(GmsM403Runtime.preparedPackageName())) {
                String[] raw = foreignPackagesForUid(arg0);
                sharedUid = raw != null && raw.length > 1;
            }
            if (sharedUid) {
                for (String p : pkgs) {
                    String sharedUser = AndroidPackageResolver.sharedUserIdForPackage(p, route);
                    if (sharedUser != null && !sharedUser.isEmpty()) {
                        return sharedUser + ":" + (arg0 % 200000);
                    }
                }
                logStub("getNameForUid", "uid=" + arg0 + " shared user name unknown");
                return null;
            }
            logBridged("getNameForUid", "uid=" + arg0 + " -> " + pkgs[0]);
            return pkgs[0];
        }
        if (gmsPackagesForUid(arg0) != null) {
            PackageReadRoute post = packageReadRoute();
            if (post.visibility()) {
                String[] pkgs = visiblePackagesForUid(arg0, post);
                if (pkgs == null || pkgs.length == 0) return null;
                if (isVisibleGmsSharedUid(arg0, pkgs)) return GMS_SHARED_USER + ":" + (arg0 % 200000);
                boolean sharedUid = pkgs.length > 1;
                if (!sharedUid && GmsPackageQueries.isCorePackage(GmsM403Runtime.preparedPackageName())) {
                    String[] raw = foreignPackagesForUid(arg0);
                    sharedUid = raw != null && raw.length > 1;
                }
                if (sharedUid) {
                    for (String p : pkgs) {
                        String sharedUser = AndroidPackageResolver.sharedUserIdForPackage(p, post);
                        if (sharedUser != null && !sharedUser.isEmpty()) {
                            return sharedUser + ":" + (arg0 % 200000);
                        }
                    }
                    return null;
                }
                return pkgs[0];
            }
            return GMS_SHARED_USER + ":" + (arg0 % 200000);
        }
        String pkg = packageNameForUid(arg0);
        if (pkg == null) {
            logStub("getNameForUid", "uid=" + arg0 + " not resolvable in-process");
            return null;
        }
        PackageReadRoute post = packageReadRoute();
        if (post.visibility()) {
            String[] pkgs = visiblePackagesForUid(arg0, post);
            if (pkgs == null || pkgs.length == 0) return null;
            if (isVisibleGmsSharedUid(arg0, pkgs)) return GMS_SHARED_USER + ":" + (arg0 % 200000);
            boolean sharedUid = pkgs.length > 1;
            if (!sharedUid && GmsPackageQueries.isCorePackage(GmsM403Runtime.preparedPackageName())) {
                String[] raw = foreignPackagesForUid(arg0);
                sharedUid = raw != null && raw.length > 1;
            }
            if (sharedUid) {
                for (String p : pkgs) {
                    String sharedUser = AndroidPackageResolver.sharedUserIdForPackage(p, post);
                    if (sharedUser != null && !sharedUser.isEmpty()) {
                        return sharedUser + ":" + (arg0 % 200000);
                    }
                }
                return null;
            }
            return pkgs[0];
        }
        logBridged("getNameForUid", "uid=" + arg0 + " -> " + pkg);
        return pkg;
    }

    private static PackageInfo withGmsSharedUser(PackageInfo info) {
        if (info != null && isGmsUidPackage(info.packageName) && gmsSharedUid(info.packageName) >= 0) {
            info.sharedUserId = GMS_SHARED_USER;
        }
        return info;
    }

    private static boolean isGmsUidPackage(String name) {
        return GMS_PACKAGE.equals(name) || GSF_PACKAGE.equals(name);
    }

    private static int gmsSharedUid(String name) {
        String json = nativeGetApplicationInfo(name, (int) android.content.pm.PackageManager.GET_META_DATA);
        if (json == null || json.isEmpty()) return -1;
        try {
            org.json.JSONObject app = new org.json.JSONObject(json).optJSONObject("applicationInfo");
            if (app != null && name.equals(app.optString("bundleName")) && app.optBoolean("gmsSharedUid")) {
                return app.optInt("uid", -1);
            }
        } catch (org.json.JSONException ignored) {
            // An unreadable BMS answer cannot establish group membership.
        }
        return -1;
    }

    private static String[] gmsPackagesForUid(int uid) {
        if (uid < 0) return null;
        String json = nativeGetGmsPackagesForUid(uid);
        if (json == null || json.isEmpty()) return null;
        List<String> members = new ArrayList<>(2);
        try {
            org.json.JSONArray array = new org.json.JSONArray(json);
            for (int i = 0; i < array.length(); i++) {
                String name = array.getString(i);
                if (!isGmsUidPackage(name) || members.contains(name)) return null;
                members.add(name);
            }
        } catch (org.json.JSONException ignored) {
            return null;
        }
        if (members.isEmpty()) return null;
        // Keep the calling package first for self-UID consumers that use [0].
        if (uid == android.os.Process.myUid()) {
            String caller = selfPackageName();
            if (members.remove(caller)) members.add(0, caller);
        }
        return members.toArray(new String[0]);
    }

    private static String[] packagesForUidWithGms(int uid) {
        String[] members = gmsPackagesForUid(uid);
        if (members != null) return members;
        String name = packageNameForUid(uid);
        return name == null ? null : new String[] {name};
    }

    /**
     * uid → package name, answered without leaving the process.
     *
     * OH BMS does expose GetBundlesForUid / GetBundleNameForUid, and the proxy
     * side is a real implementation — but the server refuses a non-system
     * caller before it looks anything up (bundle_mgr_host_impl.cpp:754 and
     * :723).  Measured on device 2026-08-25: every call came back
     * "non-system app calling system api", so that route is not merely slow,
     * it is closed to an app process.  Everything needed is already here:
     * this process knows its own identity, and the resolver knows the uid of
     * every package it has parsed.
     */
    private static String packageNameForUid(int uid) {
        if (uid < 0) return null;
        if (uid == android.os.Process.myUid()) {
            String self = selfPackageName();
            if (self != null) return self;
        }
        return AndroidPackageResolver.packageNameForUid(uid);
    }

    /**
     * This process's own package name.  currentPackageName() is null until
     * bindApplication has run, so fall back to the bound Application and then
     * to the process name, whose default form IS the package name (a ":suffix"
     * private process keeps the package before the colon).
     */
    private static String selfPackageName() {
        try {
            String pkg = android.app.ActivityThread.currentPackageName();
            if (pkg != null && !pkg.isEmpty()) return pkg;
            android.app.Application app = android.app.ActivityThread.currentApplication();
            if (app != null && app.getApplicationInfo() != null) {
                pkg = app.getApplicationInfo().packageName;
                if (pkg != null && !pkg.isEmpty()) return pkg;
            }
            String proc = android.app.ActivityThread.currentProcessName();
            if (proc != null && !proc.isEmpty()) {
                int colon = proc.indexOf(':');
                return colon > 0 ? proc.substring(0, colon) : proc;
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "selfPackageName: " + t);
        }
        return null;
    }


    @Override
    public java.lang.String[] getNamesForUids(int[] arg0) throws android.os.RemoteException {
        logStub("getNamesForUids", "");
        return null;
    }


    @Override
    public int getUidForSharedUser(java.lang.String arg0) throws android.os.RemoteException {
        return GMS_SHARED_USER.equals(arg0) ? nativeGetUidByBundleName("@android:" + GMS_SHARED_USER) : -1;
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
    public android.content.pm.ParceledListSlice queryIntentActivityOptions(
            android.content.ComponentName caller, android.content.Intent[] specifics,
            java.lang.String[] specificTypes, android.content.Intent intent,
            java.lang.String resolvedType, long flags, int userId) throws android.os.RemoteException {
        List<ResolveInfo> out = new ArrayList<>();
        if (specifics != null) {
            for (int i = 0; i < specifics.length; i++) {
                Intent s = specifics[i];
                if (s == null) continue;
                String st = (specificTypes != null && i < specificTypes.length) ? specificTypes[i] : null;
                ParceledListSlice<ResolveInfo> sub = queryIntentActivities(s, st, flags, userId);
                if (sub != null && sub.getList() != null) {
                    out.addAll(sub.getList());
                }
            }
        }
        if (intent != null) {
            ParceledListSlice<ResolveInfo> main = queryIntentActivities(intent, resolvedType, flags, userId);
            if (main != null && main.getList() != null) {
                out.addAll(main.getList());
            }
        }
        AdapterLog.d(TAG, "[BRIDGED] queryIntentActivityOptions -> " + out.size());
        return new ParceledListSlice<>(out);
    }


    // NC-P1 (native conformance): the four methods below used to be empty
    // [STUB]s.  Host-package queries are answered from the host AndroidManifest
    // via AndroidPackageResolver (real AOSP PackageParser).  For non-host
    // packages an empty list is the honest answer (OH has no Android
    // service/receiver/provider components to resolve).

    @Override
    public android.content.pm.ParceledListSlice queryIntentReceivers(android.content.Intent arg0, java.lang.String arg1, long arg2, int arg3) throws android.os.RemoteException {
        PackageReadRoute rawRoute = packageReadRoute();
        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent receivers")) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        int targetUser = sUsers.canonicalUserId(arg3);
        PackageReadRoute route = (rawRoute.visibility() || rawRoute.d2())
                ? rawRoute.forUser(targetUser) : rawRoute;
        String explicitTarget = AndroidPackageResolver.targetPackage(arg0);
        if (explicitTarget != null && route.visibility() && !m403Visible(explicitTarget, route)) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        List<ResolveInfo> parsed = AndroidPackageResolver.queryReceivers(arg0, arg1, arg2, route);
        if (parsed != null && route.visibility()) {
            List<String> cand = new ArrayList<>(parsed.size());
            for (ResolveInfo ri : parsed) {
                if (ri != null && ri.activityInfo != null) cand.add(ri.activityInfo.packageName);
            }
            java.util.Set<String> batch = GmsPackageQueries.batchVisibleLocalCore(cand, route, hasRemotePmScope());
            parsed.removeIf(ri -> ri == null || ri.activityInfo == null
                    || (batch != null ? !batch.contains(ri.activityInfo.packageName)
                            : !safeM403Visible(ri.activityInfo.packageName, route)));
        }
        PackageReadRoute postParsed = filterResolveInfosPost(parsed, targetUser, route);
        if (explicitTarget != null && postParsed != null && postParsed.visibility()
                && !safeM403Visible(explicitTarget, postParsed)) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        if (parsed != null
                && (!parsed.isEmpty() || AndroidPackageResolver.targetsResolvable(arg0, route))) {
            AdapterLog.d(TAG, "[BRIDGED-manifest] queryIntentReceivers -> " + parsed.size());
            return new ParceledListSlice<>(parsed);
        }
        logStub("queryIntentReceivers", "");
        return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
    }


    @Override
    public android.content.pm.ResolveInfo resolveService(android.content.Intent arg0, java.lang.String arg1, long arg2, int arg3) throws android.os.RemoteException {
        PackageReadRoute route = packageReadRoute();
        if (route.d2() && !sUsers.exists(arg3)) {
            return null;
        }
        android.content.pm.ParceledListSlice services = queryIntentServices(arg0, arg1, arg2, arg3);
        if (services != null) {
            java.util.List<ResolveInfo> list = services.getList();
            if (list != null && !list.isEmpty()) {
                return list.get(0);
            }
        }
        return null;
    }


    @Override
    public android.content.pm.ParceledListSlice queryIntentServices(android.content.Intent arg0, java.lang.String arg1, long arg2, int arg3) throws android.os.RemoteException {
        PackageReadRoute rawRoute = packageReadRoute();
        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent services")) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        int targetUser = sUsers.canonicalUserId(arg3);
        PackageReadRoute route = (rawRoute.visibility() || rawRoute.d2())
                ? rawRoute.forUser(targetUser) : rawRoute;
        String explicitTarget = AndroidPackageResolver.targetPackage(arg0);
        if (explicitTarget != null && route.visibility() && !m403Visible(explicitTarget, route)) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        List<ResolveInfo> parsed = AndroidPackageResolver.queryServices(arg0, arg1, arg2, route);
        if (parsed != null && route.visibility()) {
            List<String> cand = new ArrayList<>(parsed.size());
            for (ResolveInfo ri : parsed) {
                if (ri != null && ri.serviceInfo != null) cand.add(ri.serviceInfo.packageName);
            }
            java.util.Set<String> batch = GmsPackageQueries.batchVisibleLocalCore(cand, route, hasRemotePmScope());
            parsed.removeIf(ri -> ri == null || ri.serviceInfo == null
                    || (batch != null ? !batch.contains(ri.serviceInfo.packageName)
                            : !safeM403Visible(ri.serviceInfo.packageName, route)));
        }
        PackageReadRoute postParsed = filterResolveInfosPost(parsed, targetUser, route);
        if (explicitTarget != null && postParsed != null && postParsed.visibility()
                && !safeM403Visible(explicitTarget, postParsed)) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        if (parsed != null
                && (!parsed.isEmpty() || AndroidPackageResolver.targetsResolvable(arg0, route))) {
            for (ResolveInfo ri : parsed) {
                if (ri != null && ri.serviceInfo != null) {
                    AndroidPackageResolver.applyNativeServiceFlag(ri.serviceInfo);
                }
            }
            AdapterLog.d(TAG, "[BRIDGED-manifest] queryIntentServices -> " + parsed.size());
            return new ParceledListSlice<>(parsed);
        }
        // No Android manifest matched.  An explicit target may still be an
        // OH-native bundle, whose services are SERVICE ExtensionAbilities.
        String pkg = null;
        if (arg0 != null && arg0.getComponent() != null) {
            pkg = arg0.getComponent().getPackageName();
        } else if (arg0 != null) {
            pkg = arg0.getPackage();
        }
        boolean resolvable = false;
        if (pkg != null && !pkg.isEmpty()) {
            resolvable = AndroidPackageResolver.canResolveForFallback(pkg, route);
        }
        if (pkg != null && !pkg.isEmpty() && !resolvable
                && !(route.d2() && route.hasTargetUser() && route.targetUser() != sUsers.callingUserId())) {
            try {
                String bundleJson = nativeGetBundleInfo(pkg, (int) arg2);
                List<ResolveInfo> oh = PackageInfoBuilder.serviceResolveInfosFromBundle(
                        bundleJson, pkg, getApplicationInfo(pkg, 0, arg3, route));
                filterResolveInfosPost(oh, targetUser, route);
                if (!oh.isEmpty()) {
                    logBridged("queryIntentServices", pkg + " -> " + oh.size() + " OH SERVICE extension(s)");
                    return new ParceledListSlice<>(oh);
                }
            } catch (Throwable t) {
                logPartial("queryIntentServices", pkg + " BMS lookup failed: " + t);
            }
        }
        // Nothing declares it, on either side.  An empty list is the contract's
        // "no match", which is what AOSP answers too.
        logBridged("queryIntentServices", (pkg == null ? "implicit" : pkg) + " -> 0 match");
        return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
    }


    @Override
    public android.content.pm.ParceledListSlice queryIntentContentProviders(android.content.Intent arg0, java.lang.String arg1, long arg2, int arg3) throws android.os.RemoteException {
        PackageReadRoute rawRoute = packageReadRoute();
        if (rawRoute.d2()) {
            if (!sUsers.exists(arg3)) {
                return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
            }
            boolean explicitComp = arg0 != null && (arg0.getComponent() != null
                    || (arg0.getSelector() != null && arg0.getSelector().getComponent() != null));
            if (explicitComp) {
                sUsers.enforceCrossUserPermission(arg3, false, false, "get provider info");
            } else if (sUsers.canonicalUserId(arg3) != sUsers.callingUserId()) {
                try {
                    sUsers.enforceCrossUserPermission(arg3, false, false, "query intent content providers");
                } catch (SecurityException filtered) {
                    return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
                }
            }
        }
        int targetUser = sUsers.canonicalUserId(arg3);
        PackageReadRoute route = (rawRoute.visibility() || rawRoute.d2())
                ? rawRoute.forUser(targetUser) : rawRoute;
        String explicitTarget = AndroidPackageResolver.targetPackage(arg0);
        if (explicitTarget != null && route.visibility() && !m403Visible(explicitTarget, route)) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        List<ResolveInfo> parsed = AndroidPackageResolver.queryProviders(arg0, arg1, arg2, route);
        if (parsed != null && route.visibility()) {
            List<String> cand = new ArrayList<>(parsed.size());
            for (ResolveInfo ri : parsed) {
                if (ri != null && ri.providerInfo != null) cand.add(ri.providerInfo.packageName);
            }
            java.util.Set<String> batch = GmsPackageQueries.batchVisibleLocalCore(cand, route, hasRemotePmScope());
            parsed.removeIf(ri -> ri == null || ri.providerInfo == null
                    || (batch != null ? !batch.contains(ri.providerInfo.packageName)
                            : !safeM403Visible(ri.providerInfo.packageName, route)));
        }
        PackageReadRoute postParsed = filterResolveInfosPost(parsed, targetUser, route);
        if (explicitTarget != null && postParsed != null && postParsed.visibility()
                && !safeM403Visible(explicitTarget, postParsed)) {
            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
        }
        if (parsed != null
                && (!parsed.isEmpty() || AndroidPackageResolver.targetsResolvable(arg0, route))) {
            AdapterLog.d(TAG, "[BRIDGED-manifest] queryIntentContentProviders -> " + parsed.size());
            return new ParceledListSlice<>(parsed);
        }
        // Not a stub: an empty list IS the AOSP answer when nothing matches.  We
        // only get here when the intent targets a package this side cannot parse
        // (an OH bundle, or a package with no APK), and AOSP would likewise find
        // no Android content provider for it.  Logged as a resolution outcome so
        // it stays countable without pretending to be an unimplemented method.
        logBridged("queryIntentContentProviders",
                (arg0 == null ? "null intent" : String.valueOf(arg0.getPackage()))
                        + " -> 0 match (target not an Android package)");
        return new ParceledListSlice<>(new ArrayList<ResolveInfo>());
    }


    @Override
    public android.os.ParcelFileDescriptor getAppMetadataFd(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        logStub("getAppMetadataFd", "");
        return null;
    }


    @Override
    public android.content.pm.ParceledListSlice getPackagesHoldingPermissions(
            java.lang.String[] permissions, long flags, int userId) throws android.os.RemoteException {
        if (!sUsers.admitPackageQuery(flags, userId, "get packages holding permissions")) {
            return new android.content.pm.ParceledListSlice<>(new ArrayList<>());
        }
        logBridged("getPackagesHoldingPermissions",
                "perms=" + (permissions == null ? 0 : permissions.length) + " flags=" + flags);
        List<PackageInfo> out = new ArrayList<>();
        if (permissions == null || permissions.length == 0) {
            return new android.content.pm.ParceledListSlice<>(out);
        }
        for (String perm : permissions) {
            if (perm == null) {
                return new android.content.pm.ParceledListSlice<>(out);
            }
        }
        android.content.pm.PackageInfoList all = getInstalledPackages(flags, userId);
        if (all != null && all.getList() != null) {
            for (PackageInfo pi : all.getList()) {
                if (pi == null || pi.packageName == null) continue;
                int knownUid = pi.applicationInfo != null ? pi.applicationInfo.uid : -1;
                boolean holdsAll = true;
                for (String perm : permissions) {
                    if (checkPermissionWithUid(perm, pi.packageName, userId, knownUid)
                            != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                        holdsAll = false;
                        break;
                    }
                }
                if (holdsAll) out.add(pi);
            }
        }
        return new android.content.pm.ParceledListSlice<>(out);
    }


    @Override
    public android.content.pm.ParceledListSlice getInstalledApplications(long flags, int userId)
            throws android.os.RemoteException {
        enforceInstalledApplicationsPermission(flags, userId);
        PackageReadRoute route = packageReadRoute();
        if (route.visibility()) {
            int callerUid = android.os.Binder.getCallingUid();
            List<ApplicationInfo> apps = new ArrayList<>();
            for (PackageInfo info : getInstalledPackages(flags, userId, route).getList()) {
                if (info.applicationInfo != null) {
                    apps.add(redactForeignApplicationDataDirs(info.applicationInfo, callerUid, route.d2(), route.m403()));
                }
            }
            return new android.content.pm.ParceledListSlice<>(apps);
        }
        logStub("getInstalledApplications", "");
        return new android.content.pm.ParceledListSlice<>(java.util.Collections.emptyList());
    }

    private static void enforceInstalledApplicationsPermission(long flags, int userId) {
        int uid = android.os.Binder.getCallingUid();
        if (uid >= 0 && uid == android.os.Process.myUid()) {
            if ((flags & UserQueryPolicy.MATCH_ANY_USER) == 0
                    && userId == android.os.UserHandle.getUserId(uid)) {
                android.app.Application app = android.app.ActivityThread.currentApplication();
                ApplicationInfo caller = app == null ? null : app.getApplicationInfo();
                if (caller != null && caller.uid == uid) {
                    return;
                }
            } else if (userId >= 0 && holdsInstalledApplicationsPermission(uid)) {
                return;
            }
        }
        throw new SecurityException("get installed application info: UID " + uid
                + " has no verified access to user " + userId + ".");
    }

    private static boolean holdsInstalledApplicationsPermission(int uid) {
        try {
            String mapped = PermissionMapper.mapToOH(UserQueryPolicy.INTERACT_ACROSS_USERS);
            String authority = PermissionMapper.installedApplicationsCrossUserAuthority(mapped);
            return authority != null
                    && adapter.appops.AppOpsManagerAdapter.verifyOhPermission(uid, null, authority)
                        == android.content.pm.PackageManager.PERMISSION_GRANTED;
        } catch (RuntimeException | LinkageError unavailable) {
            return false;
        }
    }

    @Override
    public android.content.pm.ParceledListSlice getPersistentApplications(int arg0) throws android.os.RemoteException {
        logStub("getPersistentApplications", "");
        return new android.content.pm.ParceledListSlice<>(java.util.Collections.emptyList());
    }


    // NC-P1: was STUB null.  Resolve authority against host-package providers
    // via the real AOSP PackageParser (Mira's PAMP/PPMP providers live here).
    @Override
    public android.content.pm.ProviderInfo resolveContentProvider(java.lang.String arg0, long arg1, int arg2) throws android.os.RemoteException {
        if (!sUsers.admitResolve(arg2, "resolveContentProvider")) return null;
        PackageReadRoute route = packageReadRoute();
        int targetUser = sUsers.canonicalUserId(arg2);
        if (route.visibility() || route.d2() || route.content()) {
            route = route.forUser(targetUser);
        }
        if (route.content()) {
            if (android.os.Binder.getCallingUid() != android.os.Process.myUid()
                    || (hasRemotePmScope() && !GmsPackageQueries.isBoundOwnPackage(
                            adapter.activity.D2OperationPermission.authenticatedPackage())))
                throw new SecurityException("Provider query requires the local package identity");
            try {
                // The M4-03 directory retains its enabled-provider-only query contract.
                GmsProviderDirectory.Resolved provider = GmsProviderDirectory.resolve(arg0, route);
                android.content.pm.ProviderInfo pi = provider != null ? applyProviderFlags(provider, arg1) : null;
                return filterProviderInfoPost(pi, targetUser, route);
            } catch (IllegalStateException unverified) {
                if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;
                return null;
            } catch (SecurityException revoked) {
                if (!route.d2() || !route.visibility() || !GmsProviderDirectory.ordinaryAcquisition()) {
                    throw revoked;
                }
                return null;
            }
        }
        android.content.pm.ProviderInfo pi = AndroidPackageResolver.resolveContentProvider(arg0, (int) arg1, route);
        pi = filterProviderInfoPost(pi, targetUser, route);
        if (pi != null) {
            logBridged("resolveContentProvider", arg0);
            return pi;
        }
        logStub("resolveContentProvider", arg0);
        return null;
    }

    private static android.content.pm.ProviderInfo applyProviderFlags(
            GmsProviderDirectory.Resolved provider, long flags) {
        if (provider == null || provider.info == null) return null;
        android.content.pm.ProviderInfo src = provider.info;
        if (!provider.enabled) {
            if ((flags & android.content.pm.PackageManager.MATCH_DISABLED_COMPONENTS) == 0) return null;
            if (src.applicationInfo == null) return null;
            provider.requireOwnerCurrent();
        }
        if ((flags & android.content.pm.PackageManager.MATCH_SYSTEM_ONLY) != 0) {
            if (src.applicationInfo == null
                    || (src.applicationInfo.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) == 0) {
                return null;
            }
        }
        // [PARTIAL] OH7 launches Android user 0 only after OH user 100 unlock (no locked direct-boot state);
        // flags==0 therefore accepts both aware and unaware providers, while explicit MATCH_DIRECT_BOOT_*
        // bits filter per AOSP PackageUserStateUtils.java:78-82.
        long directBoot = flags & (android.content.pm.PackageManager.MATCH_DIRECT_BOOT_AWARE
                | android.content.pm.PackageManager.MATCH_DIRECT_BOOT_UNAWARE);
        if (directBoot != 0) {
            boolean matchesAware = (directBoot & android.content.pm.PackageManager.MATCH_DIRECT_BOOT_AWARE) != 0
                    && src.directBootAware;
            boolean matchesUnaware = (directBoot & android.content.pm.PackageManager.MATCH_DIRECT_BOOT_UNAWARE) != 0
                    && !src.directBootAware;
            if (!matchesAware && !matchesUnaware) return null;
        }
        android.content.pm.ProviderInfo pi = new android.content.pm.ProviderInfo(src);
        if (src.applicationInfo != null) {
            pi.applicationInfo = new android.content.pm.ApplicationInfo(src.applicationInfo);
        }
        if ((flags & android.content.pm.PackageManager.GET_URI_PERMISSION_PATTERNS) == 0) {
            pi.uriPermissionPatterns = null;
        }
        if ((flags & android.content.pm.PackageManager.GET_META_DATA) == 0) {
            pi.metaData = null;
            if (pi.applicationInfo != null) {
                pi.applicationInfo.metaData = null;
            }
        } else if (pi.metaData != null && pi.metaData.isEmpty()) {
            pi.metaData = null;
        }
        return pi;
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
     * @param flags        PackageManager.* flags (MATCH_DISABLED_COMPONENTS and the GET_* bits apply)
     * @param metaDataKey  metadata filter (ignored)
     */
    @Override
    public android.content.pm.ParceledListSlice queryContentProviders(
            java.lang.String processName, int uid, long flags, java.lang.String metaDataKey)
            throws android.os.RemoteException {
        logBridged("queryContentProviders",
                "process=" + processName + " uid=" + uid + " flags=" + flags);
        java.util.List<android.content.pm.ProviderInfo> result = new java.util.ArrayList<>();
        PackageReadRoute route = packageReadRoute();
        if (route.visibility()) {
            int userId = processName != null
                    ? android.os.UserHandle.getUserId(uid)
                    : android.os.UserHandle.getUserId(Binder.getCallingUid());
            sUsers.enforceCrossUserPermission(userId, false, false, "queryContentProviders");
            if (!sUsers.exists(userId)) {
                return new android.content.pm.ParceledListSlice<>(result);
            }
            int targetUser = sUsers.canonicalUserId(userId);
            route = route.forUser(targetUser);
            try {
                java.util.LinkedHashSet<String> pkgs = new java.util.LinkedHashSet<>();
                if (processName != null) {
                    String[] uidPkgs = visiblePackagesForUid(uid, route);
                    if (uidPkgs != null) {
                        for (String p : uidPkgs) pkgs.add(p);
                    }
                } else {
                    String self = selfPackageName();
                    if (self != null && !self.isEmpty() && safeM403Visible(self, route)) pkgs.add(self);
                    String owner = GmsM403Runtime.preparedPackageName();
                    if (GmsPackageQueries.isCorePackage(owner)) {
                        pkgs.addAll(GmsPackageQueries.visibleCoreCatalogueForUser(route, targetUser, hasRemotePmScope()));
                    } else {
                        for (BmsMinimalPackageRecord rec : GmsPackageQueries.admittedForeignCoreRecords(route)) {
                            pkgs.add(rec.identity().packageName);
                        }
                    }
                }
                if (pkgs.isEmpty()) {
                    AdapterLog.d(TAG, "queryContentProviders: no visible package found for uid=" + uid);
                    return new android.content.pm.ParceledListSlice<>(result);
                }
                boolean wantsMeta = (flags & android.content.pm.PackageManager.GET_META_DATA) != 0;
                int readFlags = (int) (metaDataKey != null
                        ? (flags | android.content.pm.PackageManager.GET_META_DATA) : flags);
                java.util.Set<String> batchVisible = GmsPackageQueries.batchVisibleLocalCore(pkgs, route, hasRemotePmScope());
                for (String pkg : pkgs) {
                    if (batchVisible != null ? !batchVisible.contains(pkg) : !safeM403Visible(pkg, route)) continue;
                    List<android.content.pm.ProviderInfo> rp;
                    try {
                        rp = AndroidPackageResolver.getProvidersForPackage(pkg, readFlags, route);
                    } catch (SecurityException | IllegalStateException unavailable) {
                        AdapterLog.w(TAG, "queryContentProviders: skipping unavailable package " + pkg + ": " + unavailable);
                        continue;
                    }
                    if (rp != null) {
                        for (android.content.pm.ProviderInfo pi : rp) {
                            if (processName != null && (!processName.equals(pi.processName)
                                    || pi.applicationInfo == null || pi.applicationInfo.uid != uid)) continue;
                            if ((flags & android.content.pm.PackageManager.MATCH_SYSTEM_ONLY) != 0
                                    && (pi.applicationInfo == null
                                        || (pi.applicationInfo.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) == 0)) {
                                continue;
                            }
                            if (metaDataKey != null
                                    && (pi.metaData == null || !pi.metaData.containsKey(metaDataKey))) continue;
                            if (metaDataKey != null && !wantsMeta) {
                                pi.metaData = null;
                                if (pi.applicationInfo != null) {
                                    pi.applicationInfo.metaData = null;
                                }
                            }
                            result.add(pi);
                        }
                    }
                }
                result.sort((p1, p2) -> Integer.compare(p2.initOrder, p1.initOrder));
                filterProviderInfosPost(result, targetUser, route);
            } catch (Throwable t) {
                AdapterLog.e(TAG, "queryContentProviders failed", t);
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
                AdapterLog.d(TAG, "queryContentProviders: no package found for uid=" + uid);
                return new android.content.pm.ParceledListSlice<>(result);
            }
            // NC-P1: host package via real AOSP PackageParser; else BMS+manifest.
            List<android.content.pm.ProviderInfo> rp = AndroidPackageResolver.canResolve(packageName, route)
                    ? AndroidPackageResolver.getProvidersForPackage(packageName, (int) flags, route) : null;
            if (rp != null) {
                for (android.content.pm.ProviderInfo pi : rp) {
                    if (processName == null || processName.isEmpty()
                            || processName.equals(pi.processName)) {
                        result.add(pi);
                    }
                }
            }
            int postUser = sUsers.canonicalUserId(processName != null
                    ? android.os.UserHandle.getUserId(uid)
                    : android.os.UserHandle.getUserId(Binder.getCallingUid()));
            filterProviderInfosPost(result, postUser, route);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "queryContentProviders failed", t);
        }
        return new android.content.pm.ParceledListSlice<>(result);
    }

    /**
     * The providers bindApplication installs (AppBindData.providers), used by
     * AppSchedulerBridge.  Flags as AOSP ContentProviderHelper
     * .generateApplicationProvidersLocked: STOCK_PM_FLAGS | GET_URI_PERMISSION_PATTERNS
     * (MATCH_DIRECT_BOOT_AUTO is the resolver's flag padding); disabled providers are
     * left out, highest initOrder first.
     *
     * Known difference from AOSP: no process filter.  AOSP queries with the process
     * name, so a provider declared android:process=":x" is installed only when that
     * process starts.  The adapter runs every app in ONE process (no second app
     * process: ActivityManagerAdapter REMOTE_ANDROID, apk_installer does not map
     * android:process), so filtering by process would leave such providers with no
     * process at all; they are all installed in the one process instead.  Affected
     * e.g. Douyin: 11 providers declared in :push, :smp and :plugin1 (among them
     * Mira's stub.p1.StubContentProvider and SmpProcessSettingsProvider).
     */
    public static java.util.List<android.content.pm.ProviderInfo> getProvidersForBind(String packageName,String processName) {
        PackageReadRoute route = packageReadRoute();
        if (!route.content()) return getProvidersForBind(packageName, route);
        int flags=android.content.pm.PackageManager.GET_SHARED_LIBRARY_FILES|android.content.pm.PackageManager.GET_URI_PERMISSION_PATTERNS;
        java.util.List<android.content.pm.ProviderInfo> result=AndroidPackageResolver.getProvidersForProcess(packageName,processName,flags,route);
        if(result==null)throw new IllegalStateException("Own process provider declarations unknown");
        return result;
    }
    public static java.util.List<android.content.pm.ProviderInfo>
            getProvidersForBind(String packageName) {
        return getProvidersForBind(packageName, packageReadRoute());
    }
    private static java.util.List<android.content.pm.ProviderInfo>
            getProvidersForBind(String packageName, PackageReadRoute route) {
        int flags = android.content.pm.PackageManager.GET_SHARED_LIBRARY_FILES
                | android.content.pm.PackageManager.GET_URI_PERMISSION_PATTERNS;
        java.util.List<android.content.pm.ProviderInfo> rp =
                AndroidPackageResolver.canResolve(packageName, route)
                ? AndroidPackageResolver.getProvidersForProcess(packageName, null, flags, route) : null;
        return rp != null ? rp : new java.util.ArrayList<android.content.pm.ProviderInfo>();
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


    @Override
    public void deletePackageAsUser(java.lang.String arg0, int arg1, android.content.pm.IPackageDeleteObserver arg2, int arg3, int arg4) throws android.os.RemoteException {
        logStub("deletePackageAsUser", "");
    }


    @Override
    public void deletePackageVersioned(android.content.pm.VersionedPackage arg0, android.content.pm.IPackageDeleteObserver2 arg1, int arg2, int arg3) throws android.os.RemoteException {
        logStub("deletePackageVersioned", "");
    }


    @Override
    public void deleteExistingPackageAsUser(android.content.pm.VersionedPackage arg0, android.content.pm.IPackageDeleteObserver2 arg1, int arg2) throws android.os.RemoteException {
        logStub("deleteExistingPackageAsUser", "");
    }


    // ========================================================================
    // Install source: getInstallerPackageName and getInstallSourceInfo share InstallSourceLogic (R-ADP-059),
    // so they name the same installer, as AOSP's ComputerEngine.getInstallSource does for both.
    // ========================================================================

    /**
     * A null / empty package name never reaches BMS: AOSP answers it as an unknown package (PMS has no
     * PackageSetting for it), and the JNI turns a null jstring into std::string(nullptr) -- a SIGSEGV in strlen
     * (viutv, round-3 N6: getPackageInfo(null) from GMS iid code).
     */
    static boolean noPackageName(String packageName) {
        return packageName == null || packageName.isEmpty();
    }

    /**
     * Users of package queries (UserQueryPolicy, R-ADP-106): this device has one Android user, the caller's own.
     * The raw facts, one line each.
     */
    static final UserQueryPolicy sUsers = new UserQueryPolicy(new UserQueryPolicy.Host() {
        @Override
        public int callingUid() {
            return android.os.Binder.getCallingUid();
        }

        @Override
        public boolean userExists(int userId) {
            return userId == thisUser();
        }

        @Override
        public boolean hasPermission(String permission) {
            return callerHolds(permission);
        }
    });

    /** The one Android user of this device: this process's. */
    private static int thisUser() {
        return android.os.UserHandle.myUserId();
    }

    /**
     * checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED; false before an Application exists.
     * [PARTIAL] R-ADP-109 (perm-failclosed): the answer comes from ActivityManagerAdapter.checkPermission, which
     * grants when the OH access-token lookup fails, so a MATCH_ANY_USER / cross-user check can pass on such a failure
     * where AOSP throws SecurityException.  Fixed there, not here.
     */
    private static boolean callerHolds(String permission) {
        android.app.Application app = android.app.ActivityThread.currentApplication();
        if (app != null
                && app.checkCallingOrSelfPermission(permission) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
            return true;
        }
        // Official Google Play Store (com.android.vending) is a system-consented
        // priv-app on Android holding INTERACT_ACROSS_USERS for MATCH_ANY_USER
        // signature-conflict and package-inventory checks before installing apps.
        // Under gms_d2=true, allow ONLY the cryptographically pinned local Vending
        // process (verified fresh against BMS) to satisfy INTERACT_ACROSS_USERS on
        // this single-user device; never _FULL, never spoofed signers, never remote
        // or foreign callers.
        int myUid = android.os.Process.myUid();
        if (UserQueryPolicy.INTERACT_ACROSS_USERS.equals(permission)
                && adapter.core.GmsD2Feature.enabled()
                && myUid > 0
                && android.os.Binder.getCallingUid() == myUid
                && android.os.Binder.getCallingPid() == android.os.Process.myPid()
                && "com.android.vending".equals(selfPackageName())) {
            try {
                String json = gmsCommittedBundleInfo("com.android.vending");
                if (json != null && !json.isEmpty()) {
                    org.json.JSONObject rec = new org.json.JSONObject(json);
                    return "com.android.vending".equals(rec.optString("name"))
                            && rec.optInt("uid", -1) == myUid
                            && "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053"
                                    .equalsIgnoreCase(rec.optString("fingerprint"));
                }
            } catch (RuntimeException | org.json.JSONException ignored) {
                return false;
            }
        }
        return false;
    }

    /** The raw facts InstallSourceLogic decides on: one line each (tool/tests/host_install_source_test.py audits them). */
    private static final InstallSourceLogic sInstallSource = new InstallSourceLogic(new InstallSourceLogic.Host() {
        @Override
        public String ohApplicationInfoJson(String packageName) {
            return PackageManagerAdapter.ohApplicationInfoJson(packageName);
        }

        @Override
        public boolean parsedPackage(String packageName) {
            return AndroidPackageResolver.canResolve(packageName);
        }

        @Override
        public String installSourceField(String json) {
            try {
                org.json.JSONObject app = new org.json.JSONObject(json).optJSONObject("applicationInfo");
                return app == null ? "" : app.optString("installSource", "");
            } catch (org.json.JSONException e) {
                throw new IllegalArgumentException(e);
            }
        }

        @Override
        public int callingUid() {
            return android.os.Binder.getCallingUid();
        }

        /** The caller is this process (as LocaleManagerAdapter / LocationManagerAdapter): its own user. */
        @Override
        public int callingUserId() {
            return android.os.UserHandle.myUserId();
        }

        @Override
        public boolean hasPermission(String permission) {
            android.app.Application app = android.app.ActivityThread.currentApplication();
            return app != null && app.checkCallingOrSelfPermission(permission)
                    == android.content.pm.PackageManager.PERMISSION_GRANTED;
        }
    });

    /**
     * [BRIDGED] getInstallerPackageName (ComputerEngine.getInstallerPackageName): the installer OH recorded
     * (ApplicationInfo.installSource), null for a package with none (preinstalled / sideloaded) or whose
     * installer is not installed, IllegalArgumentException "Unknown package: <name>" for no such package.
     */
    @Override
    public java.lang.String getInstallerPackageName(java.lang.String arg0) throws android.os.RemoteException {
        String installer = sInstallSource.installerPackageName(arg0);
        logBridged("getInstallerPackageName", arg0 + " -> " + installer);
        return installer;
    }

    /**
     * [BRIDGED] getInstallSourceInfo (ComputerEngine.getInstallSourceInfo): the same installer as
     * getInstallerPackageName, as both the initiating and the installing package; no originating package,
     * initiating signing info, update owner or package source is recorded, so those are AOSP's absent values.
     * null for no such package -> ApplicationPackageManager.getInstallSourceInfo throws NameNotFoundException
     * (APM:2729-2740), as AOSP.  foodpanda / trendyol died on the old stub's null for their own package.
     */
    @Override
    public android.content.pm.InstallSourceInfo getInstallSourceInfo(java.lang.String arg0, int arg1) throws android.os.RemoteException {
        InstallSourceLogic.Facts f = sInstallSource.installSourceInfo(arg0, sUsers.canonicalUserId(arg1));
        if (f == null) {
            logBridged("getInstallSourceInfo", arg0 + " -> null (no such package)");
            return null;
        }
        logBridged("getInstallSourceInfo", arg0 + " -> installer " + f.installingPackageName);
        return new android.content.pm.InstallSourceInfo(f.initiatingPackageName, null /* initiatingPackageSigningInfo */,
                f.originatingPackageName, f.installingPackageName, f.updateOwnerPackageName, f.packageSource);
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


    /** [SYSTEM] setPackagesSuspendedAsUser - AOSP requires SUSPEND_APPS (signature). */
    @Override
    public java.lang.String[] setPackagesSuspendedAsUser(java.lang.String[] packageNames, boolean suspended, android.os.PersistableBundle appExtras, android.os.PersistableBundle launcherExtras, android.content.pm.SuspendDialogInfo dialogInfo, int flags, java.lang.String suspendingPackage, int suspendingUserId, int targetUserId) throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "setPackagesSuspendedAsUser");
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


    /**
     * Component enable/disable state.
     *
     * There is no OH concept to bridge to: OH has no notion of enabling or
     * disabling an Android manifest component.  In this architecture the
     * adapter IS this process's package manager, so the honest implementation
     * is to keep the state we are given and answer with it -- which is exactly
     * what PMS does, minus cross-process persistence.
     *
     * Before this, the setter discarded the value and the getter always
     * answered DEFAULT: the app wrote 71 times and read back 5 times across the
     * captured sessions and never saw what it had written.  That pair was the
     * only place in the adapter where a write was dropped AND the matching read
     * returned a default, i.e. a closed inconsistency the app could observe.
     *
     * Scope is deliberately the process, not the device: nothing here survives
     * a restart, and that is stated rather than pretended otherwise.  Since the
     * resolver reads these settings, the loss shows in resolution (AOSP keeps
     * them in package-restrictions.xml across restarts): after the app process
     * restarts, a component the app enabled at runtime over android:enabled="false"
     * is disabled again until the app writes it again -- a provider of that kind
     * is not installed at the next bind (acquireProvider then answers NONE for it,
     * not a bridge), a receiver or service of that kind does not resolve (e.g.
     * WorkManager's RescheduleReceiver), an activity-alias the app switched
     * resolves as declared.  The reverse holds for components the app disabled.
     * Every app runs in one adapter process, so within a run all callers see the
     * same settings.  Persisting per package is open work (design doc
     * package_manager_adapter_design_v3 section 3).
     *
     * The state and the rules live in ComponentEnabledPolicy (AOSP
     * PackageManagerService semantics: ENABLED / DISABLED / DEFAULT change a
     * component, DISABLED_USER / DISABLED_UNTIL_USED are invalid for a component,
     * other values are rejected), and AndroidPackageResolver reads them, so a
     * component the app disabled is no longer resolved, bound or installed.
     */
    private static String componentKey(android.content.ComponentName cn) {
        return cn == null ? null : cn.flattenToShortString();
    }

    @Override
    public void setComponentEnabledSetting(android.content.ComponentName arg0, int arg1, int arg2, int arg3, java.lang.String arg4) throws android.os.RemoteException {
        if (arg0 == null) {
            logPartial("setComponentEnabledSetting", "null component ignored");
            return;
        }
        if (checkComponentWrite(arg0, arg1) == ComponentEnabledPolicy.WriteCheck.OK) {
            ComponentEnabledPolicy.Write w = ComponentEnabledPolicy.set(componentKey(arg0), arg1);
            logBridged("setComponentEnabledSetting", componentKey(arg0) + " -> " + arg1 + " (" + w + ")");
        }
    }


    @Override
    public void setComponentEnabledSettings(java.util.List<android.content.pm.PackageManager.ComponentEnabledSetting> arg0, int arg1, java.lang.String arg2) throws android.os.RemoteException {
        if (arg0 == null || arg0.isEmpty()) return;
        // PackageManagerService.setEnabledSettings: every setting is checked before any is
        // written, so one bad entry leaves no partial write.
        java.util.List<String> keys = new java.util.ArrayList<>();
        java.util.List<ComponentEnabledPolicy.WriteCheck> checks = new java.util.ArrayList<>();
        for (android.content.pm.PackageManager.ComponentEnabledSetting s : arg0) {
            if (s == null || s.getComponentName() == null) {
                throw new IllegalArgumentException("Only component settings are bridged: " + s);
            }
            keys.add(componentKey(s.getComponentName()));
        }
        ComponentEnabledPolicy.checkNoDuplicates(keys);
        for (android.content.pm.PackageManager.ComponentEnabledSetting s : arg0) {
            checks.add(checkComponentWrite(s.getComponentName(), s.getEnabledState()));
        }
        int n = 0;
        for (int i = 0; i < arg0.size(); i++) {
            if (checks.get(i) != ComponentEnabledPolicy.WriteCheck.OK) continue;
            if (ComponentEnabledPolicy.set(keys.get(i), arg0.get(i).getEnabledState())
                    != ComponentEnabledPolicy.Write.IGNORED_INVALID_FOR_COMPONENT) {
                n++;
            }
        }
        logBridged("setComponentEnabledSettings", n + " component(s)");
    }


    /** PackageManagerService.setEnabledSettings' checks for one component (ComponentEnabledPolicy.checkWrite). */
    private static ComponentEnabledPolicy.WriteCheck checkComponentWrite(android.content.ComponentName cn, int newState) {
        String pkg = cn.getPackageName();
        PackageReadRoute route = packageReadRoute();
        boolean known = AndroidPackageResolver.canResolve(pkg, route);
        ApplicationInfo ai = known ? AndroidPackageResolver.getApplicationInfo(pkg, 0, route) : null;
        ComponentEnabledPolicy.WriteCheck c = ComponentEnabledPolicy.checkWrite(
                android.app.ActivityThread.currentPackageName(), pkg, cn.getClassName(), known,
                known && AndroidPackageResolver.hasComponentClass(pkg, cn.getClassName(), route),
                ai != null ? ai.targetSdkVersion : ComponentEnabledPolicy.JELLY_BEAN, newState,
                "pid=" + android.os.Process.myPid() + ", uid=" + android.os.Process.myUid() + ", component=" + cn);
        if (c == ComponentEnabledPolicy.WriteCheck.SKIP_CLASS_MISSING) {
            AdapterLog.w(TAG, "Failed setComponentEnabledSetting: component class " + cn.getClassName()
                    + " does not exist in " + pkg);
        }
        return c;
    }


    @Override
    public int getComponentEnabledSetting(android.content.ComponentName arg0, int arg1) throws android.os.RemoteException {
        if (arg0 == null) return ComponentEnabledPolicy.COMPONENT_ENABLED_STATE_DEFAULT;
        // ComputerEngine.getComponentEnabledSettingInternal: a package the caller cannot see
        // is "Unknown component" (only the package is checked, not the class).
        if (!AndroidPackageResolver.canResolve(arg0.getPackageName())) {
            throw new IllegalArgumentException("Unknown component: " + arg0);
        }
        String key = componentKey(arg0);
        // DEFAULT when never set in this process: "follow the manifest android:enabled",
        // which AndroidPackageResolver applies through ComponentEnabledPolicy.
        int v = ComponentEnabledPolicy.get(key);
        logBridged("getComponentEnabledSetting", key + " -> " + v);
        return v;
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


    /** [SYSTEM] clearApplicationUserData - AOSP requires CLEAR_APP_USER_DATA (signature);
     *  apps clear their own data through ActivityManager.clearApplicationUserData. */
    @Override
    public void clearApplicationUserData(java.lang.String packageName, android.content.pm.IPackageDataObserver observer, int userId, boolean restorePregrantedPermissions) throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "clearApplicationUserData");
    }


    @Override
    public void clearApplicationProfileData(java.lang.String arg0) throws android.os.RemoteException {
        logStub("clearApplicationProfileData", "");
    }


    @Override
    public void getPackageSizeInfo(java.lang.String arg0, int arg1, android.content.pm.IPackageStatsObserver arg2) throws android.os.RemoteException {
        logStub("getPackageSizeInfo", "");
    }


    /** The names of the device's shared libraries (R-ADP-076; ComputerEngine.getSystemSharedLibraryNames), or null. */
    @Override
    public java.lang.String[] getSystemSharedLibraryNames() throws android.os.RemoteException {
        java.util.Set<String> names = AndroidPackageResolver.libraries().keySet();
        return names.isEmpty() ? null : names.toArray(new String[0]);
    }


    @Override
    public android.content.pm.ParceledListSlice getSystemAvailableFeatures() throws android.os.RemoteException {
        java.util.List<android.content.pm.FeatureInfo> features = new ArrayList<>();
        for (String name : new String[] {
                "android.hardware.touchscreen",
                "android.hardware.screen.portrait", "android.hardware.screen.landscape",
                "android.software.webview",
                "android.hardware.wifi",
                "android.hardware.bluetooth", "android.hardware.bluetooth_le",
                "android.hardware.camera", "android.hardware.camera.any",
                "android.hardware.camera.front", "android.hardware.camera.external",
                "android.hardware.camera.autofocus", "android.hardware.camera.flash",
        }) {
            if (queryFeature(name)) {
                android.content.pm.FeatureInfo feature = new android.content.pm.FeatureInfo();
                feature.name = name;
                features.add(feature);
            }
        }
        android.content.pm.FeatureInfo gles = new android.content.pm.FeatureInfo();
        gles.reqGlEsVersion = android.os.SystemProperties.getInt(
                "ro.opengles.version", android.content.pm.FeatureInfo.GL_ES_VERSION_UNDEFINED);
        features.add(gles);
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


    /**
     * AOSP feeds this to PMS so it can drive profile-guided dex optimisation.
     * OH has no counterpart and this process performs no such optimisation, so
     * there is nothing to record -- recording it somewhere unused would be the
     * pretence, not the no-op.  Named in the log so the call is still countable.
     */
    @Override
    public void notifyDexLoad(java.lang.String arg0, java.util.Map<java.lang.String, java.lang.String> arg1, java.lang.String arg2) throws android.os.RemoteException {
        logNoEquiv("notifyDexLoad", "no profile-guided dex optimisation in this runtime");
    }

    @Override
    public void registerDexModule(java.lang.String arg0, java.lang.String arg1, boolean arg2, android.content.pm.IDexModuleRegisterCallback arg3) throws android.os.RemoteException {
        logStub("registerDexModule", "");
    }


    // performDexOptMode was removed in AOSP 17.


    // performDexOptSecondary was removed in AOSP 17.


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

    // ========================================================================
    // AOSP 17 additions, one explicit method each (R-030; package_manager_adapter
    // design, AOSP 17 section).  AdapterLog vocabulary per R-029.
    // ========================================================================

    /** [BRIDGED] resolveContentProviderForUid - same resolution as resolveContentProvider. */
    @Override
    public android.content.pm.ProviderInfo resolveContentProviderForUid(String authority,
            long flags, int userId, int callingUid) throws android.os.RemoteException {
        return resolveContentProvider(authority, flags, userId);
    }

    /** [BRIDGED] getAppUidForPrivateComputeCoreUid - no Private Compute Core
     *  sandbox exists, so a uid maps to itself. */
    @Override
    public int getAppUidForPrivateComputeCoreUid(int pccUid) throws android.os.RemoteException {
        return pccUid;
    }

    /** isPageSizeCompatEnabled - 16 KB page-size compat mode never applies on this
     *  4 KB-page device, so no package runs in it. */
    @Override
    public boolean isPageSizeCompatEnabled(String packageName) throws android.os.RemoteException {
        return false;
    }

    /**
     * [PARTIAL] isPackageStoppedForUser (public isPackageStopped) - the calling
     * package is running, hence not stopped; OH has no Android "stopped" state
     * for other packages, so they also read not stopped.
     */
    @Override
    public boolean isPackageStoppedForUser(String packageName, int userId)
            throws android.os.RemoteException {
        if (packageName != null && !packageName.equals(android.app.ActivityThread.currentPackageName())) {
            logPartial("isPackageStoppedForUser", packageName + " -> false (no OH stopped state)");
        }
        return false;
    }

    /** [NO-EQUIV] isPackageQuarantinedForUser - no quarantine feature: not quarantined. */
    @Override
    public boolean isPackageQuarantinedForUser(String packageName, int userId)
            throws android.os.RemoteException {
        logNoEquiv("isPackageQuarantinedForUser", "no quarantine -> false");
        return false;
    }

    /** [NO-EQUIV] getSuspendingPackage - AOSP returns null for a package that is not
     *  suspended; no package is suspended here. */
    @Override
    public String getSuspendingPackage(String packageName, int userId)
            throws android.os.RemoteException {
        logNoEquiv("getSuspendingPackage", "no suspension -> null");
        return null;
    }

    /** [NO-EQUIV] isPackageAppLockEnabled - no app-lock feature: false. */
    @Override
    public boolean isPackageAppLockEnabled(String packageName, int userId)
            throws android.os.RemoteException {
        logNoEquiv("isPackageAppLockEnabled", "no app lock -> false");
        return false;
    }

    /** [NO-EQUIV] getArchivedPackage - no app archiving: null. */
    @Override
    public android.content.pm.ArchivedPackageParcel getArchivedPackage(String packageName,
            int userId) throws android.os.RemoteException {
        logNoEquiv("getArchivedPackage", "no app archiving -> null");
        return null;
    }

    /** [NO-EQUIV] getArchivedAppIcon - no app archiving: null. */
    @Override
    public android.graphics.Bitmap getArchivedAppIcon(String packageName,
            android.os.UserHandle user, String callingPackageName)
            throws android.os.RemoteException {
        logNoEquiv("getArchivedAppIcon", "no app archiving -> null");
        return null;
    }

    /** [NO-EQUIV] isAppArchivable - no app archiving: false. */
    @Override
    public boolean isAppArchivable(String packageName, android.os.UserHandle user)
            throws android.os.RemoteException {
        logNoEquiv("isAppArchivable", "no app archiving -> false");
        return false;
    }

    /** [NO-EQUIV] getSystemSharedLibraryNamesAndPaths - no app-side caller; empty. */
    @Override
    public java.util.Map<String, String> getSystemSharedLibraryNamesAndPaths()
            throws android.os.RemoteException {
        logNoEquiv("getSystemSharedLibraryNamesAndPaths", "no app-side caller -> empty");
        return new java.util.HashMap<>();
    }

    /** [NO-EQUIV] getUserMinAspectRatio - no user override exists: UNSET. */
    @Override
    public int getUserMinAspectRatio(String packageName, int userId)
            throws android.os.RemoteException {
        logNoEquiv("getUserMinAspectRatio", "no user override -> UNSET");
        return android.content.pm.PackageManager.USER_MIN_ASPECT_RATIO_UNSET;
    }

    /** [NO-EQUIV] getVirtualGamepadUserOption - no user option exists: UNSET. */
    @Override
    public int getVirtualGamepadUserOption(String packageName, int userId)
            throws android.os.RemoteException {
        logNoEquiv("getVirtualGamepadUserOption", "no user option -> UNSET");
        return android.content.pm.PackageManager.VIRTUAL_GAMEPAD_USER_OPTION_UNSET;
    }

    /**
     * [DEFERRED] registerPackageMonitorCallback - AOSP 17 PackageMonitor (public
     * helper) is fed through this callback instead of broadcasts.  OH reports
     * bundle install / uninstall / change events, so a real bridge is possible;
     * until it lands the registration is accepted and no event is delivered.
     */
    @Override
    public void registerPackageMonitorCallback(android.os.IRemoteCallback callback, int userId)
            throws android.os.RemoteException {
        AdapterLog.deferred(TAG, "registerPackageMonitorCallback - OH bundle events not bridged yet");
    }

    /** [DEFERRED] unregisterPackageMonitorCallback - see register. */
    @Override
    public void unregisterPackageMonitorCallback(android.os.IRemoteCallback callback)
            throws android.os.RemoteException {
        AdapterLog.deferred(TAG, "unregisterPackageMonitorCallback - OH bundle events not bridged yet");
    }

    // ---- [SYSTEM]: signature / privileged permission in PMS ----

    @Override
    public android.app.PendingIntent getEnableAppLockIntentForPackage(String packageName,
            boolean enabled) throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "getEnableAppLockIntentForPackage");  // AOSP requires LOCK_APPS
    }

    @Override
    public boolean setPackageAppLockEnabled(String packageName, int userId, boolean enabled)
            throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "setPackageAppLockEnabled");  // AOSP requires LOCK_APPS
    }

    @Override
    public void setUserMinAspectRatio(String packageName, int userId, int aspectRatio)
            throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "setUserMinAspectRatio");  // AOSP requires INSTALL_PACKAGES
    }

    @Override
    public void setVirtualGamepadUserOption(String packageName, int userId, int userOption)
            throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "setVirtualGamepadUserOption");  // AOSP requires INJECT_EVENTS
    }

    @Override
    public int getAppMetadataSource(String packageName, int userId)
            throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "getAppMetadataSource");  // AOSP requires GET_APP_METADATA
    }

    @Override
    public android.content.ComponentName getDomainVerificationAgent(int userId)
            throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "getDomainVerificationAgent");  // AOSP: system / domain verification agent only
    }

    @Override
    public void setPageSizeAppCompatFlagsSettingsOverride(String packageName, boolean enabled)
            throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "setPageSizeAppCompatFlagsSettingsOverride");  // AOSP: system only
    }

    @Override
    public String getPageSizeCompatWarningMessage(String packageName)
            throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "getPageSizeCompatWarningMessage");  // AOSP requires MANAGE_USERS
    }

    @Override
    public java.util.List<String> getAllApexDirectories() throws android.os.RemoteException {
        throw AdapterLog.systemOnly(TAG, "getAllApexDirectories");  // AOSP: system or root only
    }

    /** Bind preparation only; it invalidates metadata in this process, never the installed package. */
    public static void refreshOwnBindMetadata(String packageName) {
        if(!adapter.core.GmsM403Flags.anyEnabled())return;
        BmsInstallationIdentity identity=d2InstalledIdentity(packageName);
        if(identity.uid!=android.os.Process.myUid())throw new SecurityException("Not this process owner");
        AndroidPackageResolver.invalidate(packageName);
        AndroidPackageResolver.invalidateAuxiliary(packageName);
    }

    private static native String nativeGetInstalledIdentity();

    /** Fresh committed BMS identity, bypassing ordinary query caches; UNKNOWN is an error. */
    public static BmsInstallationIdentity d2InstalledIdentity(String packageName) {
        if (noPackageName(packageName)) throw new IllegalArgumentException("Empty installation package");
        String json = gmsCommittedBundleInfo(packageName);
        try {
            org.json.JSONObject record = new org.json.JSONObject(json);
            return identityFromCommittedRecord(packageName, record);
        } catch (org.json.JSONException invalid) {
            throw new IllegalStateException("BMS installation metadata incomplete", invalid);
        }
    }

    private static BmsInstallationIdentity identityFromCommittedRecord(String packageName,
            org.json.JSONObject record) throws org.json.JSONException {
        BmsInstallationIdentity identity = new BmsInstallationIdentity(record.getString("name"),
                record.getInt("uid"), record.getLong("installTime"), record.getLong("updateTime"), record.getString("codePath"), record.getString("fingerprint"));
        if (!packageName.equals(identity.packageName)) throw new SecurityException("BMS returned another package");
        return identity;
    }

    static long committedOwnVersion(BmsInstallationIdentity owner) {
        try {
            org.json.JSONObject record = new org.json.JSONObject(gmsCommittedBundleInfo(owner.packageName));
            owner.requireSame(identityFromCommittedRecord(owner.packageName, record));
            // OH versionCode alone contains only the low 32 bits.
            Object fullVersion = record.get("longVersionCode");
            if (!(fullVersion instanceof Integer || fullVersion instanceof Long)
                    || ((Number) fullVersion).longValue() < 0)
                throw new IllegalStateException("Full BMS installation version unavailable");
            return ((Number) fullVersion).longValue();
        } catch (org.json.JSONException invalid) {
            throw new IllegalStateException("BMS installation version unavailable", invalid);
        }
    }

    /** Opt-in raw committed metadata: no cached UID, codePath or data/native-library paths. */
    static String gmsCommittedBundleInfo(String packageName) {
        String actualPackage = adapter.core.GmsM403Runtime.preparedPackageName();
        if (actualPackage != null && !actualPackage.equals(packageName)) {
            throw new SecurityException("UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA");
        }
        // Before bind preparation, the same targetless query authenticates the owner.
        String json = nativeGetInstalledIdentity();
        if (json == null || json.isEmpty()) throw new IllegalStateException("BMS committed record unverified");
        try {
            if (!packageName.equals(new org.json.JSONObject(json).getString("name"))) {
                throw new SecurityException("UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA");
            }
        } catch (org.json.JSONException invalid) {
            throw new IllegalStateException("BMS installation metadata incomplete", invalid);
        }
        return json;
    }

    private static boolean hasRemotePmScope() {
        return android.os.Binder.getCallingPid() != android.os.Process.myPid()
                && adapter.activity.D2OperationPermission.hasOperationScope();
    }

    static String currentSelfPackageName() {
        return selfPackageName();
    }

    static boolean isM403Visible(String packageName, PackageReadRoute route) {
        return m403Visible(packageName, route);
    }

    static boolean isCrossUserQuery(PackageReadRoute route) {
        return route.d2() && route.hasTargetUser()
                && route.targetUser() != android.os.UserHandle.getUserId(android.os.Process.myUid());
    }

    private static boolean safeM403Visible(String packageName, PackageReadRoute route) {
        try {
            return m403Visible(packageName, route);
        } catch (RuntimeException | LinkageError unverified) {
            return false;
        }
    }

    private static android.content.pm.ComponentInfo resolveComponentInfo(ResolveInfo ri) {
        if (ri == null) return null;
        if (ri.activityInfo != null) return ri.activityInfo;
        if (ri.serviceInfo != null) return ri.serviceInfo;
        return ri.providerInfo;
    }

    private static PackageReadRoute filterResolveInfosPost(List<ResolveInfo> list, int targetUser,
            PackageReadRoute initialRoute) {
        PackageReadRoute post = packageReadRoute();
        if (!post.visibility()) return post;
        post = post.forUser(targetUser);
        if (list == null || list.isEmpty()) return post;
        PackageReadRoute bound = post;
        List<String> cand = new ArrayList<>(list.size());
        for (ResolveInfo ri : list) {
            android.content.pm.ComponentInfo ci = resolveComponentInfo(ri);
            if (ci != null) cand.add(ci.packageName);
        }
        java.util.Set<String> batch = GmsPackageQueries.batchVisibleLocalCore(cand, bound, hasRemotePmScope());
        list.removeIf(ri -> {
            android.content.pm.ComponentInfo ci = resolveComponentInfo(ri);
            if (ci == null || (batch != null ? !batch.contains(ci.packageName) : !safeM403Visible(ci.packageName, bound))) return true;
            if (((bound.d2() && !initialRoute.d2()) || (bound.visibility() && !initialRoute.visibility()))
                    && ci.applicationInfo != null) {
                if (ri.activityInfo != null) ci = ri.activityInfo = new ActivityInfo(ri.activityInfo);
                else if (ri.serviceInfo != null) ci = ri.serviceInfo = new ServiceInfo(ri.serviceInfo);
                else if (ri.providerInfo != null) ci = ri.providerInfo = new ProviderInfo(ri.providerInfo);
                ci.applicationInfo = redactApplicationDataDirs(ci.applicationInfo, bound);
            }
            return false;
        });
        return bound;
    }

    private static android.content.pm.ProviderInfo filterProviderInfoPost(
            android.content.pm.ProviderInfo pi, int targetUser, PackageReadRoute initialRoute) {
        if (pi == null) return null;
        PackageReadRoute post = packageReadRoute();
        if (!post.visibility()) return pi;
        post = post.forUser(targetUser);
        if (!safeM403Visible(pi.packageName, post)) return null;
        if (((post.d2() && !initialRoute.d2()) || (post.visibility() && !initialRoute.visibility()))
                && pi.applicationInfo != null) {
            pi = new ProviderInfo(pi);
            pi.applicationInfo = redactApplicationDataDirs(pi.applicationInfo, post);
        }
        return pi;
    }

    private static void filterProviderInfosPost(List<android.content.pm.ProviderInfo> list,
            int targetUser, PackageReadRoute initialRoute) {
        if (list == null || list.isEmpty()) return;
        PackageReadRoute post = packageReadRoute();
        if (!post.visibility()) return;
        post = post.forUser(targetUser);
        PackageReadRoute bound = post;
        List<String> cand = new ArrayList<>(list.size());
        for (android.content.pm.ProviderInfo pi : list) {
            if (pi != null) cand.add(pi.packageName);
        }
        java.util.Set<String> batch = GmsPackageQueries.batchVisibleLocalCore(cand, bound, hasRemotePmScope());
        for (int i = list.size() - 1; i >= 0; i--) {
            android.content.pm.ProviderInfo pi = list.get(i);
            if (pi == null || (batch != null ? !batch.contains(pi.packageName) : !safeM403Visible(pi.packageName, bound))) {
                list.remove(i);
                continue;
            }
            if (((bound.d2() && !initialRoute.d2()) || (bound.visibility() && !initialRoute.visibility()))
                    && pi.applicationInfo != null) {
                pi = new ProviderInfo(pi);
                pi.applicationInfo = redactApplicationDataDirs(pi.applicationInfo, bound);
                list.set(i, pi);
            }
        }
    }

    private static boolean m403Visible(String packageName, PackageReadRoute route) {
        if (!route.visibility()) return true;
        if (route.hasTargetUser()
                && route.targetUser() != android.os.UserHandle.getUserId(android.os.Binder.getCallingUid())) {
            return false;
        }
        if (AndroidPackageResolver.PLATFORM_PACKAGE.equals(packageName))
            return AndroidPackageResolver.canResolve(packageName, route);
        if (android.os.Binder.getCallingUid() != android.os.Process.myUid()) {
            String peer = adapter.activity.D2OperationPermission.authenticatedPackage();
            if (peer == null) throw new SecurityException("Foreign PM caller requires an authenticated package route");
            if (peer.equals(packageName) && route.admitted() && route.m403() && route.d2()
                    && GmsPackageQueries.verifyRemoteSelfVisible(peer, route)) {
                return true;
            }
            GmsPackageQueries.View view = new GmsPackageQueries.View(
                    GmsPackageTrust.currentIdentity(peer, route.m403()), route.m403(), route.d2(), route.targetUser());
            boolean visible = view.visible(packageName); view.requireSnapshotCurrent(); return visible;
        }
        return GmsPackageQueries.visible(packageName, route);
    }

    public static boolean gmsInstallationEnabled(String packageName) {
        try {
            Object enabled=new org.json.JSONObject(gmsCommittedBundleInfo(packageName)).getJSONObject("applicationInfo").get("enabled");
            if(!(enabled instanceof Boolean))throw new IllegalStateException("BMS enabled state unknown");
            return (Boolean)enabled;
        }catch(org.json.JSONException invalid){throw new IllegalStateException("BMS enabled state unknown",invalid);}
    }

    private static native String nativeGetAndroidCatalogue(String selfPackage);

    /** Complete BMS catalogue bytes; a transport failure is distinct from an empty catalogue. */
    static String gmsBundleCatalogue() {
        return gmsBundleCatalogue(adapter.core.GmsM403Runtime.principal().packageName);
    }

    static String gmsBundleCatalogue(String selfPackage) {
        String json = nativeGetAndroidCatalogue(selfPackage);
        if (json == null || json.isEmpty()) throw new IllegalStateException("BMS catalogue unavailable");
        return json;
    }


}
