/*
 * FingerprintLogic.java
 *
 * Pure host-testable logic for FingerprintServiceAdapter ("fingerprint").
 * Enforces own-user and own-package boundaries on an honest 0-sensor baseline
 * matching NoHardwareAuthServiceAdapter / BiometricServiceAdapter.
 */
package adapter.biometrics;

public final class FingerprintLogic {
    /** Matches FingerprintManager.FINGERPRINT_ERROR_HW_UNAVAILABLE. */
    public static final int ERROR_HW_UNAVAILABLE = 1;
    /** Matches BiometricManager / FingerprintService LOCKOUT_NONE. */
    public static final int LOCKOUT_NONE = 0;
    /** Matches UserHandle.USER_CURRENT. */
    public static final int USER_CURRENT = -2;

    private FingerprintLogic() {}

    public static boolean isHardwareDetected() {
        return false;
    }

    public static boolean hasEnrolledFingerprints() {
        return false;
    }

    public static int getLockoutMode() {
        return LOCKOUT_NONE;
    }

    public static long getAuthenticatorId() {
        return 0L;
    }

    public static void checkOwnUser(int requestedUserId, int myUserId) {
        if (requestedUserId == USER_CURRENT || requestedUserId == myUserId) {
            return;
        }
        throw new SecurityException(
                "Cross-user fingerprint access denied: userId=" + requestedUserId
                        + " callerUser=" + myUserId);
    }

    public static void checkOwnPackage(String opPackageName, String myPackageName) {
        if (opPackageName == null || opPackageName.isEmpty()) {
            return;
        }
        if (myPackageName == null || myPackageName.isEmpty()) {
            return;
        }
        if (!opPackageName.equals(myPackageName)) {
            throw new SecurityException(
                    "Foreign package fingerprint access denied: " + opPackageName);
        }
    }

    public static void checkNonNullReceiver(Object receiver) {
        if (receiver == null) {
            throw new IllegalArgumentException("IFingerprintServiceReceiver must not be null");
        }
    }
}
