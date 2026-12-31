/*
 * FaceLogic.java
 *
 * Pure JVM-testable logic for Context.FACE_SERVICE ("face") honest 0-sensor
 * baseline (no Android framework/binder imports so host javac/java can verify it).
 */
package adapter.biometrics;

public final class FaceLogic {
    /** FaceManager.FACE_ERROR_HW_UNAVAILABLE = 1. */
    public static final int ERROR_HW_UNAVAILABLE = 1;
    /** BiometricLockout.LOCKOUT_NONE = 0. */
    public static final int LOCKOUT_NONE = 0;
    /** Sentinel operation ID returned when no hardware is present. */
    public static final long INVALID_OP_ID = -1L;

    private FaceLogic() {}

    public static boolean isHardwareDetected() {
        return false;
    }

    public static boolean hasEnrolledFaces() {
        return false;
    }

    public static int lockoutModeForUser() {
        return LOCKOUT_NONE;
    }

    public static long authenticatorId() {
        return 0L;
    }

    public static void checkOwnUser(int requestedUserId, int callingUserId) {
        if (requestedUserId != callingUserId) {
            throw new SecurityException(
                    "Cross-user face access denied: requested=" + requestedUserId
                            + " calling=" + callingUserId);
        }
    }

    public static void checkOwnPackage(String requestedPkg, String callingPkg) {
        if (requestedPkg == null || requestedPkg.isEmpty()) {
            return;
        }
        if (callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {
            throw new SecurityException(
                    "Cross-package face access denied: requested=" + requestedPkg
                            + " calling=" + callingPkg);
        }
    }
}
