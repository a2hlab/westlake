/*
 * WifiRttLogic.java
 *
 * Pure, host-testable logic for Context.WIFI_RTT_RANGING_SERVICE ("wifirtt").
 */
package adapter.wifi;

public final class WifiRttLogic {
    /** Matches RangingResultCallback.STATUS_CODE_FAIL_RTT_NOT_AVAILABLE = 2. */
    public static final int STATUS_CODE_FAIL_RTT_NOT_AVAILABLE = 2;

    private WifiRttLogic() {}

    public static boolean isAvailable() {
        return false;
    }

    public static int failureCode() {
        return STATUS_CODE_FAIL_RTT_NOT_AVAILABLE;
    }

    public static void checkOwnPackage(String requestedPkg, String myPkg) {
        if (requestedPkg != null && !requestedPkg.isEmpty()
                && (myPkg == null || !myPkg.equals(requestedPkg))) {
            throw new SecurityException("Foreign package wifirtt access denied: " + requestedPkg);
        }
    }

    public static void checkNonNull(Object obj, String name) {
        if (obj == null) {
            throw new IllegalArgumentException(name + " must not be null");
        }
    }
}
