/*
 * DeviceIdentifiersLogic.java
 *
 * The app-facing part of AOSP 17 DeviceIdentifiersPolicyService (frameworks/base/services/core/
 * java/com/android/server/os/DeviceIdentifiersPolicyService.java) for an ordinary app.  Served in
 * the app process by DeviceIdentifiersPolicyAdapter ("device_identifiers", R-ADP-079); Build.getSerial
 * (Build.java:299-310) calls getSerialForPackage on it unchecked, so an unrouted service was an NPE.
 *
 * What AOSP answers an app that is not privileged, and therefore what this class answers:
 *  - getSerialForPackage: IllegalArgumentException unless the package belongs to the caller
 *    (checkPackageBelongsToCaller -> PackageManagerInternal.isSameApp, :70-76, :85-92);
 *  - then TelephonyPermissions.checkCallingOrSelfReadDeviceIdentifiers (:296-304).  Its granting
 *    branches -- the USE_ICC_AUTH_WITH_DEVICE_IDENTIFIER app op, carrier privilege on a
 *    subscription, LegacyPermissionManager.checkDeviceIdentifierAccess (READ_PRIVILEGED_PHONE_STATE,
 *    device / profile owner) -- are never taken here: no subscription exists and no app on this
 *    device holds the signature|privileged permission or is an owner.  So the caller always ends in
 *    reportAccessDeniedToReadIdentifiers (:417-458): Build.UNKNOWN when the package targets < Q
 *    and holds READ_PHONE_STATE, else SecurityException with AOSP's message;
 *  - getSerial (no package, :57-67): the same check with a null package, whose application info
 *    cannot be found -> SecurityException.
 * There is no path that reads ro.serialno or answers any serial, real or invented.
 *
 * No Android types: Host supplies the caller, the package lookups and the permission answer, so the
 * host test drives every branch.
 */
package adapter.telephony;

final class DeviceIdentifiersLogic {

    /** The platform side (DeviceIdentifiersPolicyAdapter.AndroidHost on the device, a fake in the host test). */
    interface Host {
        int callingUid();

        int callingPid();

        /** PackageManager.getPackageUidAsUser; -1 when the package is not installed for that user. */
        int packageUidAsUser(String packageName, int userId);

        /** getApplicationInfoAsUser(packageName, 0, user).targetSdkVersion; -1 when it is not found. */
        int targetSdkVersion(String packageName, int userId);

        /** Context.checkPermission(permission, pid, uid) == PERMISSION_GRANTED. */
        boolean checkPermission(String permission, int pid, int uid);

        /** AOSP Log.w "reportAccessDeniedToReadIdentifiers:<package>:<message>:<subId>". */
        void logDenied(String line);
    }

    /** Build.UNKNOWN. */
    static final String UNKNOWN = "unknown";
    static final String READ_PHONE_STATE = "android.permission.READ_PHONE_STATE";
    /** Build.VERSION_CODES.Q: from Q on, a denied caller gets the exception, not a placeholder. */
    static final int Q = 29;
    /**
     * UserHandle.PER_USER_RANGE.  Known fragility (DeepSeek #137, same as TelephonyRegistryLogic):
     * an OH-style uid such as 20010069 divides to user 200 here, not OH's user 100 (OH uses
     * 200000 per user).  Harmless today because PackageManagerAdapter ignores the userId of
     * getPackageUidAsUser / getApplicationInfoAsUser; the app-id comparison (uid % 100000) is
     * unaffected for both layouts' app uids.
     */
    static final int PER_USER_RANGE = 100000;
    /** SubscriptionManager.INVALID_SUBSCRIPTION_ID, the subId checkCallingOrSelfReadDeviceIdentifiers passes (:270-275). */
    static final int INVALID_SUBSCRIPTION_ID = -1;
    /** The message both service methods pass to TelephonyPermissions. */
    static final String MESSAGE = "getSerial";

    private final Host host;

    DeviceIdentifiersLogic(Host host) {
        this.host = host;
    }

    String getSerial() {
        // AOSP passes a null package: "the server's package name ... should not be used" (:58-61)
        return denyOrPlaceholder(null);
    }

    String getSerialForPackage(String callingPackage, String callingFeatureId) {
        int uid = host.callingUid();
        if (!isSameApp(callingPackage, uid)) {
            throw new IllegalArgumentException(
                    "Invalid callingPackage or callingPackage does not belong to caller's uid:" + uid);
        }
        return denyOrPlaceholder(callingPackage);
    }

    /** PackageManagerService.isSameApp (:7609-7622) -> UserHandle.isSameApp: same app id. */
    private boolean isSameApp(String packageName, int callingUid) {
        if (packageName == null) {
            return false;
        }
        int uid = host.packageUidAsUser(packageName, callingUid / PER_USER_RANGE);
        return uid >= 0 && uid % PER_USER_RANGE == callingUid % PER_USER_RANGE;
    }

    /**
     * TelephonyPermissions.reportAccessDeniedToReadIdentifiers: false (-> Build.UNKNOWN) for a pre-Q
     * package with READ_PHONE_STATE; otherwise throwSecurityExceptionAsUidDoesNotHaveAccess.  The
     * pre-Q carrier-privilege excuse needs a subscription, which does not exist.
     */
    private String denyOrPlaceholder(String callingPackage) {
        int uid = host.callingUid();
        int pid = host.callingPid();
        host.logDenied("reportAccessDeniedToReadIdentifiers:" + callingPackage + ":" + MESSAGE + ":"
                + INVALID_SUBSCRIPTION_ID);
        int targetSdk = callingPackage == null ? -1 : host.targetSdkVersion(callingPackage, uid / PER_USER_RANGE);
        if (targetSdk >= 0 && targetSdk < Q && host.checkPermission(READ_PHONE_STATE, pid, uid)) {
            return UNKNOWN;
        }
        throw new SecurityException(MESSAGE + ": The uid " + uid
                + " does not meet the requirements to access device identifiers.");
    }
}
