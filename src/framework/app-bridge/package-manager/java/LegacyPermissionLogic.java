/*
 * LegacyPermissionLogic.java
 *
 * Pure testable logic for AOSP 17 ILegacyPermissionManager ("legacy_permission").
 *
 * Strictly fail-closed under P27:
 *  - checkDeviceIdentifierAccess -> PERMISSION_DENIED (-1): ordinary apps never
 *    hold READ_PRIVILEGED_PHONE_STATE or device-identifier access.
 *  - checkPhoneNumberAccess -> PERMISSION_DENIED (-1): ordinary apps never hold
 *    READ_PHONE_NUMBERS / carrier privileges on Westlake.
 *  - All 7 grantDefaultPermissionsTo* / revokeDefaultPermissionsFrom* system
 *    mutators fail closed with systemOnly SecurityException.
 */
package adapter.packagemanager;

import java.util.Objects;

public final class LegacyPermissionLogic {

    /** android.content.pm.PackageManager.PERMISSION_DENIED (-1). */
    public static final int PERMISSION_DENIED = -1;

    public interface Host {
        SecurityException systemOnly(String method);
    }

    private final Host mHost;

    public LegacyPermissionLogic(Host host) {
        mHost = Objects.requireNonNull(host, "host");
    }

    public int checkDeviceIdentifierAccess(String packageName, String message,
            String callingFeatureId, int pid, int uid) {
        return PERMISSION_DENIED;
    }

    public int checkPhoneNumberAccess(String packageName, String message,
            String callingFeatureId, int pid, int uid) {
        return PERMISSION_DENIED;
    }

    public void rejectPrivilegedMutator(String method) {
        throw mHost.systemOnly(method);
    }
}
