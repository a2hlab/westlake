/*
 * BackupLogic.java
 *
 * Pure host-testable logic for BackupManagerAdapter ("backup").
 * Enforces own-user and own-package boundaries on an honest backup-disabled
 * baseline (no Android backup transport daemon on OHOS).
 */
package adapter.backup;

public final class BackupLogic {
    /** Matches UserHandle.USER_CURRENT. */
    public static final int USER_CURRENT = -2;

    private BackupLogic() {}

    public static boolean isBackupEnabled() {
        return false;
    }

    public static long getAvailableRestoreToken() {
        return 0L;
    }

    public static void checkOwnUser(int requestedUserId, int myUserId) {
        if (requestedUserId == USER_CURRENT || requestedUserId == myUserId) {
            return;
        }
        throw new SecurityException(
                "Cross-user backup access denied: userId=" + requestedUserId
                        + " callerUser=" + myUserId);
    }

    public static void checkOwnPackage(String pkg, String myPkg) {
        if (pkg == null || pkg.isEmpty()) {
            throw new IllegalArgumentException("Backup package name must not be empty");
        }
        if (myPkg == null || myPkg.isEmpty() || !pkg.equals(myPkg)) {
            throw new SecurityException("Foreign package backup access denied: " + pkg);
        }
    }
}
