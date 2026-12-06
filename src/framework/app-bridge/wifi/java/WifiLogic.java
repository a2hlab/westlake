/*
 * WifiLogic.java
 *
 * The app-facing part of AOSP 17 WifiServiceImpl (packages/modules/Wifi/service/java/com/android/
 * server/wifi/WifiServiceImpl.java, "WSI" below) and of its permission helpers in WifiPermissionsUtil
 * (.../wifi/util/WifiPermissionsUtil.java, "WPU"), for the device model of R-ADP-074 A-1: Wi-Fi is
 * DISABLED and there is no Wi-Fi chip or Wi-Fi service behind the adapter.  That is
 * ActiveModeWarden.getWifiState() == WIFI_STATE_DISABLED for ever, the primary ClientModeManager is
 * the DefaultClientModeManager (ClientModeDefaults.java answers), no network is saved, no scan result
 * exists, no suggestion / passpoint profile is stored, the chip never reported a feature or a band.
 * Served in the app process by WifiManagerAdapter ("wifi", R-ADP-074).
 *
 * Every check runs in WifiServiceImpl's order with its exception type and message text.  Privileged
 * permissions (NETWORK_SETTINGS, NETWORK_STACK, ...) are never held by apps here, but they are checked
 * through Host like any other so the code stays honest; if one ever passes, the privileged path is not
 * modelled and says so with a [PARTIAL] line (privileged()).  Methods whose exact AOSP answer in this
 * state could not be determined are marked A-2 in the adapter's table (tool/tests/wifi_methods.tsv)
 * and log a [PARTIAL] line on first use (a2()); nothing is answered silently.
 *
 * Not modelled (documented A-2, doc/design/sub-service/wifi_adapter_design_v3.html 4.4 / 4.5):
 * binder death of a registered callback / lock owner (linkToDeath), WorkSource attribution of Wi-Fi
 * locks, uid foreground / background transitions of multicast lock owners, the scan-failure broadcast.
 *
 * Users: this device is single-user (UserManagerAdapter), so the calling app's user is the current
 * user (WPU.doesUidBelongToUser :1204, isGuestUser :1182 false).  Device / profile owners do not exist:
 * This adapter's Wi-Fi policy derives the absence of device, profile and legacy admins from the
 * product's lack of Android admin state. The DevicePolicyManager Binder still checks permissions
 * for all-user owner queries when the framework flag removes the no-feature exit. Its no-feature
 * getUserRestrictions() answer is null. The OEM admin list config_oemPrivilegedWifiAdminPackages
 * is empty (ServiceWifiResources config.xml:1065).  No
 * subscription exists, so no app has carrier privileges.  FEATURE_AUTOMOTIVE is absent, so
 * enforceValidCallingUser (WSI :1570-1603) always passes.
 *
 * No Android types: Host supplies caller identity, package lookups, permission / app-op answers and
 * location mode, so tool/tests/host_wifi_test.py drives every branch on the build host.
 */
package adapter.wifi;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class WifiLogic {

    /** The platform side (WifiManagerAdapter.AndroidHost on the device, a fake in the host test). */
    interface Host {
        int callingUid();

        int callingPid();

        /** PackageManager.getPackageUidAsUser; -1 when the package is not installed for that user. */
        int packageUidAsUser(String packageName, int userId);

        /** The package's targetSdkVersion; -1 when it is not found. */
        int targetSdkVersion(String packageName, int userId);

        /** Context.checkPermission(permission, pid, uid) == PERMISSION_GRANTED. */
        boolean hasPermission(String permission, int pid, int uid);

        /**
         * Context.enforceCallingOrSelfPermission(permission, message): SecurityException
         * "[message: ]Neither user <uid> nor current process has <permission>." (ContextImpl.enforce).
         */
        void enforcePermission(String permission, String message);

        /** AppOpsManager.noteOpNoThrow(op, uid, packageName, featureId, message): the mode. */
        int noteOp(String op, int uid, String packageName, String featureId, String message);

        /** AppOpsManager.unsafeCheckOpNoThrow(op, uid, packageName): the mode, nothing noted. */
        int checkOp(String op, int uid, String packageName);

        /** LocationManager.isLocationEnabledForUser(current user). */
        boolean isLocationEnabled();

        /** ApplicationInfo.flags & (FLAG_SYSTEM | FLAG_UPDATED_SYSTEM_APP) != 0 (WPU.isSystem :1136). */
        boolean isSystemApp(String packageName, int uid);

        /** PackageManager.checkSignatures(uid, SYSTEM_UID) == SIGNATURE_MATCH (WPU :1368). */
        boolean isSignedWithPlatformKey(int uid);

        /** WifiServiceImpl's mLog / Log lines. */
        void log(String line);

        /** One "[PARTIAL]" line: a known difference from AOSP. */
        void partial(String line);
    }

    // ---- WifiManager constants (framework-wifi WifiManager.java) ----
    static final int WIFI_STATE_DISABLED = 1;          // WifiManager.java:1243
    static final int WIFI_STATE_ENABLED = 3;
    static final int WIFI_AP_STATE_DISABLED = 11;      // WifiManager.java:1374
    static final int WIFI_MODE_FULL = 1;               // :1925
    static final int WIFI_MODE_SCAN_ONLY = 2;          // :1939
    static final int WIFI_MODE_FULL_HIGH_PERF = 3;     // :1967
    static final int WIFI_MODE_FULL_LOW_LATENCY = 4;   // :1997
    static final int STATUS_NETWORK_SUGGESTIONS_SUCCESS = 0;              // :225
    static final int STATUS_NETWORK_SUGGESTIONS_ERROR_INTERNAL = 1;       // :231
    static final int STATUS_NETWORK_SUGGESTIONS_ERROR_APP_DISALLOWED = 2; // :237
    static final int STATUS_NETWORK_SUGGESTIONS_ERROR_REMOVE_INVALID = 5; // :264
    static final int ACTION_REMOVE_SUGGESTION_LINGER = 1;                 // :506
    static final int ACTION_REMOVE_SUGGESTION_DISCONNECT = 2;             // :512
    static final int STATUS_SUGGESTION_APPROVAL_UNKNOWN = 0;              // :432
    static final int STATUS_SUGGESTION_APPROVAL_REJECTED_BY_USER = 3;
    static final int API_SCANNING_ENABLED = 1;                            // :626
    static final int API_MAX = 40;                                        // :1011

    // ---- AppOpsManager ----
    static final int MODE_ALLOWED = 0;
    static final int MODE_IGNORED = 1;
    static final int MODE_ERRORED = 2;
    static final String OPSTR_CHANGE_WIFI_STATE = "android:change_wifi_state";
    static final String OPSTR_FINE_LOCATION = "android:fine_location";
    static final String OPSTR_COARSE_LOCATION = "android:coarse_location";
    static final String OPSTR_WIFI_SCAN = "android:wifi_scan";

    // ---- Build.VERSION_CODES ----
    static final int Q = 29;
    static final int R = 30;
    static final int TIRAMISU = 33;
    static final int UPSIDE_DOWN_CAKE = 34;

    /** UserHandle.PER_USER_RANGE (same caveat as DeviceIdentifiersLogic: PackageManagerAdapter ignores userId). */
    static final int PER_USER_RANGE = 100000;

    /** WifiServiceImpl.TAG (:286): the message of every enforceCallingOrSelfPermission and "Permission denied". */
    static final String TAG = "WifiService";

    // ---- permissions ----
    static final String ACCESS_WIFI_STATE = "android.permission.ACCESS_WIFI_STATE";
    static final String CHANGE_WIFI_STATE = "android.permission.CHANGE_WIFI_STATE";
    static final String CHANGE_WIFI_MULTICAST_STATE = "android.permission.CHANGE_WIFI_MULTICAST_STATE";
    static final String WAKE_LOCK = "android.permission.WAKE_LOCK";
    static final String UPDATE_DEVICE_STATS = "android.permission.UPDATE_DEVICE_STATS";
    static final String ACCESS_FINE_LOCATION = "android.permission.ACCESS_FINE_LOCATION";
    static final String ACCESS_COARSE_LOCATION = "android.permission.ACCESS_COARSE_LOCATION";
    static final String LOCATION_HARDWARE = "android.permission.LOCATION_HARDWARE";
    static final String NEARBY_WIFI_DEVICES = "android.permission.NEARBY_WIFI_DEVICES";
    static final String PEERS_MAC_ADDRESS = "android.permission.PEERS_MAC_ADDRESS";
    static final String RADIO_SCAN_WITHOUT_LOCATION = "android.permission.RADIO_SCAN_WITHOUT_LOCATION";
    static final String NETWORK_SETTINGS = "android.permission.NETWORK_SETTINGS";
    static final String NETWORK_SETUP_WIZARD = "android.permission.NETWORK_SETUP_WIZARD";
    static final String NETWORK_STACK = "android.permission.NETWORK_STACK";
    /** NetworkStack.PERMISSION_MAINLINE_NETWORK_STACK. */
    static final String MAINLINE_NETWORK_STACK = "android.permission.MAINLINE_NETWORK_STACK";
    static final String NETWORK_MANAGED_PROVISIONING = "android.permission.NETWORK_MANAGED_PROVISIONING";
    static final String NETWORK_CARRIER_PROVISIONING = "android.permission.NETWORK_CARRIER_PROVISIONING";
    static final String READ_WIFI_CREDENTIAL = "android.permission.READ_WIFI_CREDENTIAL";
    static final String OVERRIDE_WIFI_CONFIG = "android.permission.OVERRIDE_WIFI_CONFIG";
    static final String MANAGE_WIFI_NETWORK_SELECTION = "android.permission.MANAGE_WIFI_NETWORK_SELECTION";
    static final String MANAGE_WIFI_INTERFACES = "android.permission.MANAGE_WIFI_INTERFACES";
    static final String MANAGE_WIFI_COUNTRY_CODE = "android.permission.MANAGE_WIFI_COUNTRY_CODE";
    static final String WIFI_UPDATE_COEX_UNSAFE_CHANNELS = "android.permission.WIFI_UPDATE_COEX_UNSAFE_CHANNELS";
    static final String WIFI_ACCESS_COEX_UNSAFE_CHANNELS = "android.permission.WIFI_ACCESS_COEX_UNSAFE_CHANNELS";
    static final String WIFI_UPDATE_USABILITY_STATS_SCORE = "android.permission.WIFI_UPDATE_USABILITY_STATS_SCORE";
    static final String WIFI_SET_DEVICE_MOBILITY_STATE = "android.permission.WIFI_SET_DEVICE_MOBILITY_STATE";
    static final String RESTART_WIFI_SUBSYSTEM = "android.permission.RESTART_WIFI_SUBSYSTEM";
    static final String DUMP = "android.permission.DUMP";
    static final String MANAGE_DEVICE_ADMINS = "android.permission.MANAGE_DEVICE_ADMINS";
    static final String REQUEST_COMPANION_PROFILE_AUTOMOTIVE_PROJECTION =
            "android.permission.REQUEST_COMPANION_PROFILE_AUTOMOTIVE_PROJECTION";

    /** config_wifiRssiLevelThresholds, ServiceWifiResources/res/values/config.xml:517-523 (no device overlay). */
    static final int[] RSSI_LEVEL_THRESHOLDS = {-88, -77, -66, -55};

    private final Host host;

    /** Registered callbacks / listeners per AIDL registration kind, keyed by IBinder (RemoteCallbackList). */
    private final Map<String, Set<Object>> registrations = new LinkedHashMap<>();
    /** WifiLockManager.mWifiLocks (:693-745, findLockByBinder :1086): one lock per binder. */
    private final Map<Object, WifiLockRecord> wifiLocks = new IdentityHashMap<>();
    /** WifiMulticastLockManager.mMulticasters (:283-333): a list, duplicates allowed. */
    private final List<Multicaster> multicasters = new ArrayList<>();
    /** Methods whose A-2 line has been logged (one line per method). */
    private final Set<String> a2Logged = new HashSet<>();

    static final class WifiLockRecord {
        final int mode;
        final String tag;
        final int uid;

        WifiLockRecord(int mode, String tag, int uid) {
            this.mode = mode;
            this.tag = tag;
            this.uid = uid;
        }
    }

    static final class Multicaster {
        final int uid;
        final Object binder;
        final String tag;

        Multicaster(int uid, Object binder, String tag) {
            this.uid = uid;
            this.binder = binder;
            this.tag = tag;
        }
    }

    WifiLogic(Host host) {
        this.host = host;
    }

    int callingUid() {
        return host.callingUid();
    }

    // =====================================================================================
    // Argument checks (the AOSP exception types; most precede the permission check)
    // =====================================================================================

    /** "throw new IllegalArgumentException(message)" when !ok; message null -> no message. */
    static void checkArgument(boolean ok, String message) {
        if (!ok) {
            throw message == null ? new IllegalArgumentException() : new IllegalArgumentException(message);
        }
    }

    /** Objects.requireNonNull(value, message) / "throw new NullPointerException(message)". */
    static void checkNotNull(Object value, String message) {
        if (value == null) {
            throw message == null ? new NullPointerException() : new NullPointerException(message);
        }
    }

    // =====================================================================================
    // WifiServiceImpl permission helpers (:1405-1660)
    // =====================================================================================

    private boolean calling(String permission) {
        return host.hasPermission(permission, host.callingPid(), host.callingUid());
    }

    /** WifiPermissionsWrapper.getUidPermission(permission, uid): Context.checkPermission(p, -1, uid). */
    private boolean uidHas(String permission, int uid) {
        return host.hasPermission(permission, -1, uid);
    }

    /** enforceAccessPermission (:1504-1507). */
    void enforceAccessPermission() {
        host.enforcePermission(ACCESS_WIFI_STATE, TAG);
    }

    /** enforceNetworkSettingsPermission (:1471-1474). */
    void enforceNetworkSettingsPermission() {
        host.enforcePermission(NETWORK_SETTINGS, TAG);
    }

    /** enforceNetworkStackPermission (:1492-1502): NETWORK_STACK, else MAINLINE_NETWORK_STACK enforced. */
    void enforceNetworkStackPermission() {
        if (calling(NETWORK_STACK)) {
            return;
        }
        host.enforcePermission(MAINLINE_NETWORK_STACK, TAG);
    }

    /** enforceReadCredentialPermission (:1535-1538). */
    void enforceReadCredentialPermission() {
        host.enforcePermission(READ_WIFI_CREDENTIAL, TAG);
    }

    /** enforceMulticastChangePermission (:1540-1544). */
    void enforceMulticastChangePermission() {
        host.enforcePermission(CHANGE_WIFI_MULTICAST_STATE, TAG);
    }

    /** enforceRestartWifiSubsystemPermission (:1509-1512). */
    void enforceRestartWifiSubsystemPermission() {
        host.enforcePermission(RESTART_WIFI_SUBSYSTEM, TAG);
    }

    /** mContext.enforceCallingOrSelfPermission(permission, "WifiService"). */
    void enforce(String permission) {
        host.enforcePermission(permission, TAG);
    }

    /** mContext.enforceCallingOrSelfPermission(permission, null) (acquire/release/updateWifiLock). */
    void enforceNoMessage(String permission) {
        host.enforcePermission(permission, null);
    }

    /** enforceAnyPermissionOf (:1485-1490). */
    void enforceAnyPermissionOf(String... permissions) {
        for (String p : permissions) {
            if (calling(p)) {
                return;
            }
        }
        throw new SecurityException("Requires one of the following permissions: "
                + String.join(", ", permissions) + ".");
    }

    /** isSettingsOrSuw (:1450-1453). */
    boolean isSettingsOrSuw() {
        return calling(NETWORK_SETTINGS) || calling(NETWORK_SETUP_WIZARD);
    }

    /** "if (!isSettingsOrSuw(pid, uid)) throw new SecurityException(TAG + \": Permission denied\")". */
    void requireSettingsOrSuw() {
        if (!isSettingsOrSuw()) {
            throw new SecurityException(TAG + ": Permission denied");
        }
    }

    /** isSettingsOrSuwOrCarrierProvisioner (:1455-1459), denied with TAG + ": Permission denied". */
    void requireSettingsOrSuwOrCarrierProvisioner() {
        if (!isSettingsOrSuw() && !calling(NETWORK_CARRIER_PROVISIONING)) {
            throw new SecurityException(TAG + ": Permission denied");
        }
    }

    /** isPrivileged (:1438-1444). */
    boolean isPrivileged() {
        return calling(NETWORK_SETTINGS) || calling(NETWORK_SETUP_WIZARD) || calling(NETWORK_STACK)
                || calling(NETWORK_MANAGED_PROVISIONING) || host.isSignedWithPlatformKey(host.callingUid());
    }

    /** "if (!isPrivileged(pid, uid)) throw new SecurityException(TAG + \": Permission denied\")". */
    void requirePrivileged() {
        if (!isPrivileged()) {
            throw new SecurityException(TAG + ": Permission denied");
        }
    }

    /**
     * The WifiPermissionsUtil uid checks (checkNetworkSettingsPermission(uid) ...; pid -1): throws
     * SecurityException(template with "{uid}" replaced) unless the calling uid holds one of permissions.
     */
    void denyUnlessUid(String template, String... permissions) {
        int uid = host.callingUid();
        for (String p : permissions) {
            if (uidHas(p, uid)) {
                return;
            }
        }
        throw new SecurityException(template.replace("{uid}", String.valueOf(uid)));
    }

    /** The WifiServiceImpl (pid, uid) checks: as denyUnlessUid, "{pid}" also replaced. */
    void denyUnlessCalling(String template, String... permissions) {
        for (String p : permissions) {
            if (calling(p)) {
                return;
            }
        }
        throw new SecurityException(template.replace("{uid}", String.valueOf(host.callingUid()))
                .replace("{pid}", String.valueOf(host.callingPid())));
    }

    /** WPU.checkNetworkSettingsPermission(callingUid) (:840). */
    boolean checkNetworkSettingsUid() {
        return uidHas(NETWORK_SETTINGS, host.callingUid());
    }

    /**
     * isDeviceOrProfileOwner / WPU.isAdmin / isOrganizationOwnedDeviceAdmin / isLegacyDeviceAdmin /
     * isOemPrivilegedAdmin: false here because this product has no Android admins or OEM admin list.
     */
    boolean isAdmin(String packageName) {
        return false;
    }

    /** isPrivileged || WPU.isSystem || WPU.isAdmin (addOrUpdateNetwork :4567-4571, addOrUpdateNetworkPrivileged :4489). */
    boolean isPrivilegedSystemOrAdmin(String packageName) {
        return isPrivileged() || host.isSystemApp(packageName, host.callingUid()) || isAdmin(packageName);
    }

    /** removeNonCallerConfiguredNetworks (:4731-4734): WPU.isOrganizationOwnedDeviceAdmin, never true here. */
    void requireOrganizationOwnedDeviceAdmin(String packageName) {
        if (!isAdmin(packageName)) {
            throw new SecurityException("Caller is not device owner or profile owner "
                    + "of an organization owned device");
        }
    }

    /**
     * WifiContext.getWifiDialogApkPkgName (framework WifiContext.java:91-104): the WifiDialog APK of the
     * Wi-Fi APEX.  This device has no Wi-Fi APEX apps, so it resolves to null (replyTo*Dialog then fail
     * WPU.checkPackage with "Package Name is Null").
     */
    String wifiDialogApkPkgName() {
        return null;
    }

    /** AppOpsManager.checkPackage (AppOpsManager.java:10494-10507; AppOpsService.checkPackage requireNonNull). */
    void appOpsCheckPackage(int uid, String packageName) {
        if (packageName == null) {
            throw new NullPointerException();
        }
        int pkgUid = host.packageUidAsUser(packageName, uid / PER_USER_RANGE);
        if (pkgUid < 0 || pkgUid != uid) {
            throw new SecurityException("Package " + packageName + " does not belong to " + uid);
        }
    }

    /** WPU.checkPackage (:723-728) for the calling uid. */
    void checkPackage(String packageName) {
        checkPackage(host.callingUid(), packageName);
    }

    void checkPackage(int uid, String packageName) {
        if (packageName == null) {
            throw new SecurityException("Checking UID " + uid + " but Package Name is Null");
        }
        appOpsCheckPackage(uid, packageName);
    }

    /**
     * enforceChangePermission (:1523-1533): AppOps checkPackage, NETWORK_SETTINGS bypass, CHANGE_WIFI_STATE
     * enforced, then AppOpsManager.noteOp(OPSTR_CHANGE_WIFI_STATE) whose MODE_ERRORED throws
     * (AppOpsManager.java:10022-10029, buildSecurityExceptionMsg :9703).
     */
    int enforceChangePermission(String packageName) {
        int uid = host.callingUid();
        appOpsCheckPackage(uid, packageName);
        if (calling(NETWORK_SETTINGS)) {
            return MODE_ALLOWED;
        }
        host.enforcePermission(CHANGE_WIFI_STATE, TAG);
        int mode = host.noteOp(OPSTR_CHANGE_WIFI_STATE, uid, packageName, null, null);
        if (mode == MODE_ERRORED) {
            throw new SecurityException(packageName + " from uid " + uid
                    + " not allowed to perform CHANGE_WIFI_STATE");
        }
        return mode;
    }

    /** "if (enforceChangePermission(pkg) != MODE_ALLOWED) throw ..." (removeNonCallerConfiguredNetworks et al.). */
    void requireChangePermission(String packageName) {
        if (enforceChangePermission(packageName) != MODE_ALLOWED) {
            throw new SecurityException("Caller does not hold CHANGE_WIFI_STATE permission");
        }
    }

    /** WPU.isTargetSdkLessThan (:328-357): false when the package cannot be found. */
    boolean isTargetSdkLessThan(String packageName, int versionCode, int uid) {
        int target = packageName == null ? -1 : host.targetSdkVersion(packageName, uid / PER_USER_RANGE);
        return target >= 0 && target < versionCode;
    }

    /** isTargetSdkLessThanQOrPrivileged (:1618-1624); isGuestUser false (single-user owner). */
    boolean isTargetSdkLessThanQOrPrivileged(String packageName) {
        int uid = host.callingUid();
        return isTargetSdkLessThan(packageName, Q, uid) || isPrivileged() || isAdmin(packageName)
                || host.isSystemApp(packageName, uid);
    }

    /** isTargetSdkLessThanROrPrivileged (:1640-1646). */
    boolean isTargetSdkLessThanROrPrivileged(String packageName) {
        int uid = host.callingUid();
        return isTargetSdkLessThan(packageName, R, uid) || isPrivileged() || isAdmin(packageName)
                || host.isSystemApp(packageName, uid);
    }

    /** isPlatformOrTargetSdkLessThanT (:1648-1653); SdkLevel.isAtLeastT() is true on AOSP 17. */
    boolean isPlatformOrTargetSdkLessThanT(String packageName) {
        return isTargetSdkLessThan(packageName, TIRAMISU, host.callingUid());
    }

    /** isPlatformOrTargetSdkLessThanU (:1655-1661). */
    boolean isPlatformOrTargetSdkLessThanU(String packageName) {
        return isTargetSdkLessThan(packageName, UPSIDE_DOWN_CAKE, host.callingUid());
    }

    private boolean noteAllowed(String op, String packageName, String featureId, int uid, String message) {
        return host.noteOp(op, uid, packageName, featureId, message) == MODE_ALLOWED;
    }

    /** WPU.checkCallersLocationPermission (:406-459). */
    boolean checkCallersLocationPermission(String packageName, String featureId, int uid,
            boolean coarseForTargetSdkLessThanQ, String message) {
        boolean lessThanQ = isTargetSdkLessThan(packageName, Q, uid);
        String permissionType = ACCESS_FINE_LOCATION;
        if (coarseForTargetSdkLessThanQ && lessThanQ) {
            permissionType = ACCESS_COARSE_LOCATION;
        }
        if (!uidHas(permissionType, uid)) {
            return false;
        }
        if (noteAllowed(OPSTR_FINE_LOCATION, packageName, featureId, uid, message)) {
            return true;
        }
        if (coarseForTargetSdkLessThanQ && lessThanQ) {
            return noteAllowed(OPSTR_COARSE_LOCATION, packageName, featureId, uid, message);
        }
        return false;
    }

    /** WPU.checkCallersCoarseLocationPermission (:528-551). */
    boolean checkCallersCoarseLocationPermission(String packageName, String featureId, String message) {
        int uid = host.callingUid();
        if (!uidHas(ACCESS_COARSE_LOCATION, uid)) {
            return false;
        }
        return noteAllowed(OPSTR_COARSE_LOCATION, packageName, featureId, uid, message);
    }

    /** WPU.enforceLocationPermission (:168-174). */
    void enforceLocationPermission(String packageName, String featureId) {
        int uid = host.callingUid();
        if (!checkCallersLocationPermission(packageName, featureId, uid, true, null)) {
            throw new SecurityException("UID " + uid + " does not have Coarse/Fine Location permission");
        }
    }

    /** WPU.enforceLocationPermissionInManifest (:371-384). */
    void enforceLocationPermissionInManifest(boolean isCoarseOnly) {
        int uid = host.callingUid();
        if (!uidHas(isCoarseOnly ? ACCESS_COARSE_LOCATION : ACCESS_FINE_LOCATION, uid)) {
            throw new SecurityException("UID " + uid + " does not have Location permission ("
                    + "isCoarseOnly = " + isCoarseOnly + " )");
        }
    }

    /** WPU.isLocationModeEnabled (:780-794). */
    boolean isLocationModeEnabled() {
        return host.isLocationEnabled();
    }

    /** WPU.enforceCanAccessScanResults (:567-640). */
    void enforceCanAccessScanResults(String packageName, String featureId, int uid, String message) {
        checkPackage(uid, packageName);
        if (uidHas(NETWORK_SETTINGS, uid) || uidHas(NETWORK_SETUP_WIZARD, uid)
                || uidHas(NETWORK_MANAGED_PROVISIONING, uid) || uidHas(NETWORK_STACK, uid)
                || uidHas(MAINLINE_NETWORK_STACK, uid) || uidHas(RADIO_SCAN_WITHOUT_LOCATION, uid)) {
            return;
        }
        if (!host.isLocationEnabled()) {
            throw new SecurityException("Location mode is disabled for the device");
        }
        boolean canCallingUidAccessLocation = uidHas(PEERS_MAC_ADDRESS, uid);
        boolean canAppPackageUseLocation =
                checkCallersLocationPermission(packageName, featureId, uid, true, message);
        if (!canCallingUidAccessLocation && !canAppPackageUseLocation) {
            throw new SecurityException("UID " + uid + " has no location permission");
        }
        if (!noteAllowed(OPSTR_WIFI_SCAN, packageName, featureId, uid, null)) {
            throw new SecurityException("UID " + uid + " has no wifi scan permission");
        }
        // isCurrentProfile: the single user is the current user (header), no "profile not permitted".
    }

    /**
     * WPU.enforceNearbyDevicesPermission (:201-326).  The attribution source arrives decomposed:
     * present, checkCallingUid() result, uid, package, toString().
     * PermissionManager.checkPermissionForDataDelivery is answered by the runtime permission grant (its
     * app-op data-delivery note is A-2).  checkForLocation: the two disavowals (renounced
     * ACCESS_FINE_LOCATION along the chain, neverForLocation in the manifest, :259-305) are A-2 and
     * treated as absent, so location mode and FINE are required as for an app that did not disavow.
     */
    void enforceNearbyDevicesPermission(boolean present, boolean callingUidOk, int asUid, String asPackage,
            String asString, boolean checkForLocation) {
        if (!present) {
            throw new SecurityException("enforceNearbyDevicesPermission attributionSource is null");
        }
        if (!callingUidOk) {
            throw new SecurityException("enforceNearbyDevicesPermission invalid attribution source="
                    + asString);
        }
        checkPackage(asUid, asPackage);
        if (uidHas(NETWORK_SETTINGS, asUid) || uidHas(NETWORK_SETUP_WIZARD, asUid)
                || uidHas(NETWORK_MANAGED_PROVISIONING, asUid) || uidHas(NETWORK_STACK, asUid)
                || uidHas(MAINLINE_NETWORK_STACK, asUid) || uidHas(RADIO_SCAN_WITHOUT_LOCATION, asUid)) {
            return;
        }
        if (!uidHas(NEARBY_WIFI_DEVICES, asUid)) {
            throw new SecurityException("package=" + asPackage + " UID=" + asUid
                    + " does not have nearby devices permission.");
        }
        if (!checkForLocation) {
            return;
        }
        if (!host.isLocationEnabled()) {
            throw new SecurityException("Location mode is disabled for the device");
        }
        if (uidHas(ACCESS_FINE_LOCATION, asUid)) {
            return;
        }
        throw new SecurityException("package=" + asPackage + ", UID=" + asUid
                + " does not have Fine Location permission");
    }

    // =====================================================================================
    // Logging of the not-modelled paths
    // =====================================================================================

    /** A privileged check passed: the privileged path is not modelled (no Wi-Fi service behind). */
    void privileged(String method) {
        host.partial("R-ADP-074 wifi " + method + ": privileged caller uid " + host.callingUid()
                + " passed WifiServiceImpl's check; no Wi-Fi service behind the adapter, nothing done");
    }

    /** An A-2 method answered with the value its table row names (first call per method logged). */
    void a2(String method, String what) {
        synchronized (a2Logged) {
            if (!a2Logged.add(method)) {
                return;
            }
        }
        host.partial("R-ADP-074 A-2 wifi " + method + ": " + what);
    }

    // =====================================================================================
    // Core methods (design v3 4.2)
    // =====================================================================================

    /** getWifiEnabledState (:1973-1987): ACCESS_WIFI_STATE, then ActiveModeWarden's state: DISABLED. */
    int getWifiEnabledState() {
        enforceAccessPermission();
        return WIFI_STATE_DISABLED;
    }

    /**
     * getConnectionInfo (:5262-5271): ACCESS_WIFI_STATE; checkPackage(uid, callingPackage); state !=
     * ENABLED -> new WifiInfo() (the adapter builds it: AOSP defaults, no SSID / BSSID / MAC of any kind).
     */
    void getConnectionInfo(String callingPackage) {
        enforceAccessPermission();
        checkPackage(host.callingUid(), callingPackage);
    }

    /**
     * getScanResults (:5346-5371): ACCESS_WIFI_STATE (outside the try), then enforceCanAccessScanResults;
     * a SecurityException is logged and answered with null.  True: the (empty) scan list -- scanning is
     * disabled with Wi-Fi off and ScanRequestProxy cleared its cache (:312, :579-582).
     */
    boolean getScanResults(String callingPackage, String callingFeatureId) {
        enforceAccessPermission();
        int uid = host.callingUid();
        try {
            enforceCanAccessScanResults(callingPackage, callingFeatureId, uid, null);
            return true;
        } catch (SecurityException e) {
            host.log("Permission violation - getScanResults not allowed for uid="
                    + uid + ", packageName=" + callingPackage + ", reason=" + e);
            return false;
        }
    }

    /**
     * startScan (:1272-1319): enforceChangePermission, checkPackage, enforceCanAccessScanResults (a
     * SecurityException -> false); then ScanRequestProxy.startScan finds scanning disabled (:startScan
     * "!mScanningEnabled") and answers false.  The scan-failure broadcast to the package is A-2.
     */
    boolean startScan(String packageName, String featureId) {
        if (enforceChangePermission(packageName) != MODE_ALLOWED) {
            return false;
        }
        int uid = host.callingUid();
        checkPackage(uid, packageName);
        try {
            enforceCanAccessScanResults(packageName, featureId, uid, null);
        } catch (SecurityException e) {
            host.log("Permission violation - startScan not allowed for uid=" + uid
                    + ", packageName=" + packageName + ", reason=" + e);
            return false;
        }
        host.log("Failed to start scan");
        return false;
    }

    /**
     * setWifiEnabled (:1681-1753).  A third-party app targeting Q or later: false (:1695-1697).  A
     * pre-Q app (or a privileged / system one) would have Wi-Fi toggled by AOSP; this device has nothing
     * to toggle: false and one [PARTIAL] line (design v3 4.2, known difference).
     */
    boolean setWifiEnabled(String packageName, boolean enable) {
        if (enforceChangePermission(packageName) != MODE_ALLOWED) {
            return false;
        }
        int uid = host.callingUid();
        boolean privileged = isPrivileged();
        boolean thirdParty = !privileged && !isAdmin(packageName) && !host.isSystemApp(packageName, uid);
        boolean lessThanQ = isTargetSdkLessThan(packageName, Q, uid);
        checkPackage(uid, packageName);
        if (thirdParty && !lessThanQ) {
            host.log("setWifiEnabled not allowed for uid=" + uid);
            return false;
        }
        // A-2 (DeepSeek #140): AOSP answers true and toggles Wi-Fi for a pre-Q / privileged / system caller
        a2("setWifiEnabled", "setWifiEnabled(" + enable + ") by " + packageName + " uid " + uid
                + ": AOSP would toggle Wi-Fi for this caller; no Wi-Fi chip here, answered false");
        return false;
    }

    /**
     * acquireWifiLock (:6409-6433 + WifiLockManager.acquireWifiLock :216 / addLock :693): NPE for a null
     * package, WAKE_LOCK, IllegalArgumentException for an invalid mode, then one lock per binder (a second
     * acquire on the same binder is false).  Wi-Fi is off, so a lock changes nothing.
     */
    boolean acquireWifiLock(Object binder, int lockMode, String tag, String packageName) {
        if (packageName == null) {
            throw new NullPointerException("Package name should not be null");
        }
        enforceNoMessage(WAKE_LOCK);
        if (!isValidLockMode(lockMode)) {
            throw new IllegalArgumentException("lockMode =" + lockMode);
        }
        synchronized (wifiLocks) {
            if (wifiLocks.containsKey(binder)) {
                return false;
            }
            wifiLocks.put(binder, new WifiLockRecord(lockMode, tag, host.callingUid()));
            return true;
        }
    }

    /** WifiLockManager.isValidLockMode (:519-527). */
    static boolean isValidLockMode(int lockMode) {
        return lockMode == WIFI_MODE_FULL || lockMode == WIFI_MODE_SCAN_ONLY
                || lockMode == WIFI_MODE_FULL_HIGH_PERF || lockMode == WIFI_MODE_FULL_LOW_LATENCY;
    }

    /** releaseWifiLock (:6456-6465 + releaseLock :739): WAKE_LOCK, then false when the binder holds no lock. */
    boolean releaseWifiLock(Object binder) {
        enforceNoMessage(WAKE_LOCK);
        synchronized (wifiLocks) {
            return wifiLocks.remove(binder) != null;
        }
    }

    /**
     * updateWifiLockWorkSource (:6436-6453 + WifiLockManager :324-331): UPDATE_DEVICE_STATS, then
     * IllegalArgumentException("Wifi lock not active") for an unknown binder.  The WorkSource itself is A-2.
     */
    void updateWifiLockWorkSource(Object binder) {
        enforceNoMessage(UPDATE_DEVICE_STATS);
        synchronized (wifiLocks) {
            if (!wifiLocks.containsKey(binder)) {
                throw new IllegalArgumentException("Wifi lock not active");
            }
        }
    }

    int wifiLockCount() {
        synchronized (wifiLocks) {
            return wifiLocks.size();
        }
    }

    /** acquireMulticastLock (:6475-6481 + WifiMulticastLockManager.acquireLock :283-318). */
    void acquireMulticastLock(Object binder, String lockTag) {
        enforceMulticastChangePermission();
        int uid = host.callingUid();
        synchronized (multicasters) {
            multicasters.add(new Multicaster(uid, binder, lockTag));
        }
    }

    /** releaseMulticastLock (:6484-6489 + releaseLock :320-333): the last (uid, tag, binder) match. */
    void releaseMulticastLock(Object binder, String lockTag) {
        enforceMulticastChangePermission();
        int uid = host.callingUid();
        synchronized (multicasters) {
            for (int i = multicasters.size() - 1; i >= 0; i--) {
                Multicaster m = multicasters.get(i);
                if (m != null && m.uid == uid && m.tag.equals(lockTag) && m.binder == binder) {
                    multicasters.remove(i);
                    break;
                }
            }
        }
    }

    /**
     * isMulticastEnabled (:6492-6498 + :373-377): any lock owner active.  Owners are taken as active;
     * WifiMulticastLockManager's uid importance transitions are A-2.
     */
    boolean isMulticastEnabled() {
        enforceAccessPermission();
        synchronized (multicasters) {
            return !multicasters.isEmpty();
        }
    }

    /**
     * getConfiguredNetworks (:3898-3967) for a caller that is not shell / root: ACCESS_WIFI_STATE,
     * checkPackage, location access unless callerNetworksOnly (SecurityException -> empty list),
     * callerNetworksOnly needs DO / PO / carrier / privileged.  No network is ever saved here, so every
     * path that gets past the checks answers the empty list as well.
     */
    void getConfiguredNetworks(String packageName, String featureId, boolean callerNetworksOnly) {
        enforceAccessPermission();
        int uid = host.callingUid();
        checkPackage(uid, packageName);
        if (!callerNetworksOnly) {
            try {
                enforceCanAccessScanResults(packageName, featureId, uid, null);
            } catch (SecurityException e) {
                host.log("Permission violation - getConfiguredNetworks not allowed for uid="
                        + uid + ", packageName=" + packageName + ", reason=" + e);
                return;
            }
        }
        if (callerNetworksOnly && !isAdmin(packageName) && !isPrivileged()) {
            throw new SecurityException("Not a DO, PO, carrier or privileged app");
        }
    }

    /**
     * Legacy network calls (disconnect :3732, reconnect :3757, reassociate :3779, removeNetwork :4707,
     * enableNetwork :4787, disableNetwork :4846): enforceChangePermission (not allowed -> false),
     * checkPackage, then a non-privileged app targeting Q or later gets false.  Returns true when the
     * caller passed (the method then answers its disabled-state value).
     */
    boolean legacyNetworkCall(String packageName, boolean nullPackageIsIllegal) {
        if (enforceChangePermission(packageName) != MODE_ALLOWED) {
            return false;
        }
        if (nullPackageIsIllegal && packageName == null) {
            throw new IllegalArgumentException("packageName must not be null");
        }
        checkPackage(host.callingUid(), packageName);
        return isTargetSdkLessThanQOrPrivileged(packageName);
    }

    /** RssiUtil.calculateSignalLevel (:calculateSignalLevel) with the default thresholds. */
    static int calculateSignalLevel(int rssi) {
        for (int level = 0; level < RSSI_LEVEL_THRESHOLDS.length; level++) {
            if (rssi < RSSI_LEVEL_THRESHOLDS[level]) {
                return level;
            }
        }
        return RSSI_LEVEL_THRESHOLDS.length;
    }

    /**
     * addNetworkSuggestions (:7057-7110): APP_DISALLOWED when CHANGE_WIFI_STATE's app-op is not allowed;
     * a null list is SUCCESS.  A real list would be stored by WifiNetworkSuggestionsManager: not modelled
     * (A-2), answered with ERROR_INTERNAL, AOSP's own answer when the Wi-Fi thread cannot take the call.
     */
    int addNetworkSuggestions(boolean listIsNull, String packageName) {
        if (enforceChangePermission(packageName) != MODE_ALLOWED) {
            return STATUS_NETWORK_SUGGESTIONS_ERROR_APP_DISALLOWED;
        }
        if (listIsNull) {
            return STATUS_NETWORK_SUGGESTIONS_SUCCESS;
        }
        a2("addNetworkSuggestions", "suggestions are not stored; answered STATUS_NETWORK_SUGGESTIONS_ERROR_INTERNAL");
        return STATUS_NETWORK_SUGGESTIONS_ERROR_INTERNAL;
    }

    /**
     * removeNetworkSuggestions (:7121-7147 + WifiNetworkSuggestionsManager.remove): APP_DISALLOWED, an
     * invalid action, a null list SUCCESS; the app never stored a suggestion here (perAppInfo == null),
     * so any list is ERROR_REMOVE_INVALID.
     */
    int removeNetworkSuggestions(boolean listIsNull, String packageName, int action) {
        if (enforceChangePermission(packageName) != MODE_ALLOWED) {
            return STATUS_NETWORK_SUGGESTIONS_ERROR_APP_DISALLOWED;
        }
        if (action != ACTION_REMOVE_SUGGESTION_DISCONNECT && action != ACTION_REMOVE_SUGGESTION_LINGER) {
            return STATUS_NETWORK_SUGGESTIONS_ERROR_REMOVE_INVALID;
        }
        if (listIsNull) {
            return STATUS_NETWORK_SUGGESTIONS_SUCCESS;
        }
        return STATUS_NETWORK_SUGGESTIONS_ERROR_REMOVE_INVALID;
    }

    /** getNetworkSuggestions (:7155-7166): AppOps checkPackage, ACCESS_WIFI_STATE; none stored -> empty. */
    void getNetworkSuggestions(String packageName) {
        appOpsCheckPackage(host.callingUid(), packageName);
        enforceAccessPermission();
    }

    /**
     * WifiNetworkSuggestionsManager.getNetworkSuggestionUserApprovalStatus (:2673-2690): REJECTED when
     * the CHANGE_WIFI_STATE app-op is MODE_IGNORED, else UNKNOWN (the app has no suggestions here).
     */
    int suggestionUserApprovalStatus(String packageName) {
        int uid = host.callingUid();
        if (host.checkOp(OPSTR_CHANGE_WIFI_STATE, uid, packageName) == MODE_IGNORED) {
            return STATUS_SUGGESTION_APPROVAL_REJECTED_BY_USER;
        }
        return STATUS_SUGGESTION_APPROVAL_UNKNOWN;
    }

    // =====================================================================================
    // Callback registrations (RemoteCallbackList semantics: keyed by the callback's binder)
    // =====================================================================================

    /**
     * RemoteCallbackList.register (RemoteCallbackList.java:441-460): keyed by the callback's binder; a
     * second register of the same binder replaces the first (unregister + put) and still answers true,
     * so registrations are de-duplicated, not counted.
     */
    boolean register(String kind, Object binder) {
        synchronized (registrations) {
            Set<Object> set = registrations.get(kind);
            if (set == null) {
                set = Collections.newSetFromMap(new IdentityHashMap<>());
                registrations.put(kind, set);
            }
            set.remove(binder);
            set.add(binder);
            return true;
        }
    }

    /** RemoteCallbackList.unregister (:479-489): false when it was not registered; one call removes it. */
    boolean unregister(String kind, Object binder) {
        synchronized (registrations) {
            Set<Object> set = registrations.get(kind);
            return set != null && set.remove(binder);
        }
    }

    int registrationCount(String kind) {
        synchronized (registrations) {
            Set<Object> set = registrations.get(kind);
            return set == null ? 0 : set.size();
        }
    }
}
