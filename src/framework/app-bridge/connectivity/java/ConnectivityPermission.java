/*
 * ConnectivityPermission — ACCESS_NETWORK_STATE where AOSP 17 ConnectivityService enforces it (R-ADP-080).
 *
 * Pure Java (no android.* types): tool/tests/host_conn_access_permission_test.py compiles this file as it is
 * and drives it.  ConnectivityManagerAdapter supplies the Enforcer (Context.enforceCallingOrSelfPermission on the
 * app's own Context), so a caller without the permission gets the SecurityException AOSP throws, with AOSP's
 * message "ConnectivityService".
 */
package adapter.connectivity;

final class ConnectivityPermission {
    static final String ACCESS_NETWORK_STATE = "android.permission.ACCESS_NETWORK_STATE";
    static final String ACCESS_WIFI_STATE = "android.permission.ACCESS_WIFI_STATE";
    /** The message AOSP passes to enforceCallingOrSelfPermission. */
    static final String MESSAGE = "ConnectivityService";
    /** NetworkCapabilities.TRANSPORT_WIFI */
    static final int TRANSPORT_WIFI = 1;

    /** Context.enforceCallingOrSelfPermission(permission, message): throws SecurityException when not granted. */
    interface Enforcer {
        void enforce(String permission, String message);
    }

    private ConnectivityPermission() {}

    /** ConnectivityService.enforceAccessPermission (:4245-4248). */
    static void enforceAccess(Enforcer e) {
        e.enforce(ACCESS_NETWORK_STATE, MESSAGE);
    }

    /**
     * requestNetwork (:9454-9487) enforces ACCESS_NETWORK_STATE only for TRACK_DEFAULT and LISTEN_FOR_BEST
     * (NetworkRequest.Type names); the other types are checked against other permissions (not this class).
     */
    static boolean requestNeedsAccess(String requestType) {
        return "TRACK_DEFAULT".equals(requestType) || "LISTEN_FOR_BEST".equals(requestType);
    }

    /**
     * listenForNetwork (:9878-9880) / pendingListenForNetwork (:9916-9918):
     * {@code if (!hasWifiNetworkListenPermission(nc)) enforceAccessPermission();}.  hasWifiNetworkListenPermission
     * (:9777-9795) is true only when the transports are exactly [TRANSPORT_WIFI] and the caller holds
     * ACCESS_WIFI_STATE.  {@code transports} is nc.getTransportTypes(), null when nc is null.
     */
    static void enforceListen(int[] transports, Enforcer e) {
        if (transports != null && transports.length == 1 && transports[0] == TRANSPORT_WIFI) {
            try {
                e.enforce(ACCESS_WIFI_STATE, MESSAGE);
                return;
            } catch (SecurityException noWifiState) {
                // not granted: AOSP falls through to enforceAccessPermission
            }
        }
        enforceAccess(e);
    }
}
