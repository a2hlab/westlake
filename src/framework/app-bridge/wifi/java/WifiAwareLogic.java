/*
 * WifiAwareLogic.java
 *
 * Pure, host-testable logic for Context.WIFI_AWARE_SERVICE ("wifiaware").
 */
package adapter.wifi;

public final class WifiAwareLogic {
    public static final int CONNECT_FAIL_REASON_UNAVAILABLE = 0;

    private WifiAwareLogic() {}

    public static boolean isUsageEnabled() {
        return false;
    }

    public static boolean isDeviceAttached() {
        return false;
    }

    public static boolean isInstantCommunicationModeEnabled() {
        return false;
    }

    public static boolean isSetChannelOnDataPathSupported() {
        return false;
    }

    public static void checkOwnPackage(String requestedPkg, String myPkg) {
        if (requestedPkg != null && !requestedPkg.isEmpty()
                && (myPkg == null || !myPkg.equals(requestedPkg))) {
            throw new SecurityException("Foreign package wifiaware access denied: " + requestedPkg);
        }
    }

    public static void checkNonNull(Object obj, String name) {
        if (obj == null) {
            throw new IllegalArgumentException(name + " must not be null");
        }
    }
}
