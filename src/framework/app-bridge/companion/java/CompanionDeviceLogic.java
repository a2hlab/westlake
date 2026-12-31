/*
 * CompanionDeviceLogic.java
 *
 * Pure JVM-testable logic for Context.COMPANION_DEVICE_SERVICE ("companiondevice").
 * Honest 0-association baseline with own-user/own-pkg enforcement and immediate
 * non-blocking failure callbacks.
 */
package adapter.companion;

public final class CompanionDeviceLogic {
    /** CompanionDeviceManager.RESULT_INTERNAL_ERROR = 3 (or unavailable failure code). */
    public static final int RESULT_INTERNAL_ERROR = 3;
    public static final String ERR_MSG_UNAVAILABLE =
            "Companion device association unavailable";

    private CompanionDeviceLogic() {}

    public static boolean hasNotificationAccess() {
        return false;
    }

    public static boolean isDeviceAssociatedForWifiConnection() {
        return false;
    }

    public static boolean canPairWithoutPrompt() {
        return false;
    }

    public static boolean isCompanionApplicationBound() {
        return false;
    }

    public static boolean isPermissionTransferUserConsented() {
        return false;
    }

    public static boolean isSystemDataTransportAttached() {
        return false;
    }

    public static boolean isDevicePresent() {
        return false;
    }

    public static void checkOwnUser(int requestedUserId, int callingUserId) {
        if (requestedUserId != callingUserId) {
            throw new SecurityException(
                    "Cross-user companiondevice access denied: requested=" + requestedUserId
                            + " calling=" + callingUserId);
        }
    }

    public static void checkOwnPackage(String requestedPkg, String callingPkg) {
        if (requestedPkg == null || requestedPkg.isEmpty()) {
            return;
        }
        if (callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {
            throw new SecurityException(
                    "Cross-package companiondevice access denied: requested=" + requestedPkg
                            + " calling=" + callingPkg);
        }
    }
}
