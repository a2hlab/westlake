/*
 * UserQueryPolicy.java
 *
 * The user half of PackageManagerService's package queries, for the adapter: which user ids exist, the
 * cross-user permission check, and the MATCH_ANY_USER flag check, in ComputerEngine's order.  R-ADP-106.
 * No Android types (tool/tests/host_pm_absent_package_test.py).
 *
 * Source: frameworks/base android-17.0.0_r1
 *   services/core/java/com/android/server/pm/ComputerEngine.java
 *     getPackageInfoInternal / getApplicationInfoInternal / getPackageUid: !mUserManager.exists(userId) -> null / -1,
 *       then updateFlagsForPackage (MATCH_ANY_USER), then enforceCrossUserPermission(requireFull=false)
 *     queryIntentActivitiesInternal: !exists -> empty list, then enforceCrossUserPermission("query intent activities")
 *     updateFlagsForPackage, enforceCrossUserPermission, hasCrossUserPermission, buildInvalidCrossUserPermissionMessage
 *   services/core/java/com/android/server/pm/ResolveIntentHelper.java resolveIntentInternal ("resolve intent")
 *   services/core/java/com/android/server/pm/PackageManagerServiceUtils.java isSystemOrRoot
 *   core/java/android/content/pm/PackageManager.java MATCH_ANY_USER
 *
 * This device runs one Android user, the caller's own (UserHandle.getUserId(uid): 200 for an OH uid 2001xxxx,
 * as UserHandle.myUserId()).  [PARTIAL] USER_SYSTEM (0) names that same user whenever 0 is not itself a user of
 * the device, so 0 and the caller's own user both count as "self": the adapter's own
 * in-process callers (bindApplication's getApplicationInfo, ContentProviderRegistry, ServiceTargetClassifier,
 * ActivityTaskManagerAdapter.resolveIntent) ask with user 0, as system_server code would, and an app that hard-codes
 * user 0 gets what it gets on a phone, where apps run in user 0.  Any other id is a user that does not exist.
 */
package adapter.packagemanager;

public final class UserQueryPolicy {

    /** The raw facts; every decision is made here (the adapter's Host is one line per method). */
    public interface Host {
        /** Binder.getCallingUid() */
        int callingUid();
        /** UserManagerService.exists(userId) */
        boolean userExists(int userId);
        /** checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED */
        boolean hasPermission(String permission);
    }

    public static final long MATCH_ANY_USER = 0x00400000L;           // PackageManager.MATCH_ANY_USER
    static final int USER_SYSTEM = 0;                                 // UserHandle.USER_SYSTEM
    static final int PER_USER_RANGE = 100000;                         // UserHandle.PER_USER_RANGE
    static final int SYSTEM_UID = 1000;                               // Process.SYSTEM_UID
    static final int ROOT_UID = 0;                                    // Process.ROOT_UID
    static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";
    static final String INTERACT_ACROSS_USERS = "android.permission.INTERACT_ACROSS_USERS";
    static final String MATCH_ANY_USER_MESSAGE = "MATCH_ANY_USER flag requires INTERACT_ACROSS_USERS permission";

    private final Host host;

    public UserQueryPolicy(Host host) {
        this.host = host;
    }

    /** UserHandle.getUserId(Binder.getCallingUid()) (MU_ENABLED): the caller's own user. */
    public int callingUserId() {
        return host.callingUid() / PER_USER_RANGE;
    }

    /**
     * The user an id names: the caller's own user is itself, and USER_SYSTEM is the caller's user when 0 is not a
     * user of this device ([PARTIAL]); so 0 and the caller's user both count as the caller's own user.
     */
    public int canonicalUserId(int userId) {
        if (userId == USER_SYSTEM && !host.userExists(USER_SYSTEM)) {
            return callingUserId();
        }
        return userId;
    }

    /** mUserManager.exists(userId) */
    public boolean exists(int userId) {
        return host.userExists(canonicalUserId(userId));
    }

    /**
     * ComputerEngine.enforceCrossUserPermission(callingUid, userId, requireFullPermission, checkShell=false,
     * requirePermissionWhenSameUser, message).  The message names the id the caller passed.
     */
    public void enforceCrossUserPermission(int userId, boolean requireFullPermission,
            boolean requirePermissionWhenSameUser, String message) {
        if (userId < 0) {
            throw new IllegalArgumentException("Invalid userId " + userId);
        }
        int callingUid = host.callingUid();
        if (hasCrossUserPermission(callingUid, callingUserId(), canonicalUserId(userId),
                requireFullPermission, requirePermissionWhenSameUser)) {
            return;
        }
        StringBuilder builder = new StringBuilder();
        if (message != null) {
            builder.append(message).append(": ");
        }
        builder.append("UID ").append(callingUid).append(" requires ").append(INTERACT_ACROSS_USERS_FULL);
        if (!requireFullPermission) {
            builder.append(" or ").append(INTERACT_ACROSS_USERS);
        }
        builder.append(" to access user ").append(userId).append('.');
        throw new SecurityException(builder.toString());
    }

    /** ComputerEngine.hasCrossUserPermission (no isolated compute apps here). */
    private boolean hasCrossUserPermission(int callingUid, int callingUserId, int userId,
            boolean requireFullPermission, boolean requirePermissionWhenSameUser) {
        if (!requirePermissionWhenSameUser && userId == callingUserId) {
            return true;
        }
        if (callingUid == SYSTEM_UID || callingUid == ROOT_UID) {   // PackageManagerServiceUtils.isSystemOrRoot
            return true;
        }
        return requireFullPermission ? host.hasPermission(INTERACT_ACROSS_USERS_FULL)
                : host.hasPermission(INTERACT_ACROSS_USERS_FULL) || host.hasPermission(INTERACT_ACROSS_USERS);
    }

    /**
     * ComputerEngine.updateFlagsForPackage: MATCH_ANY_USER needs the cross-user permission even for the caller's
     * own user (requirePermissionWhenSameUser = !isRecentsAccessingChildProfiles, true for an app).
     */
    public long updateFlagsForPackage(long flags, int userId) {
        if ((flags & MATCH_ANY_USER) != 0) {
            enforceCrossUserPermission(userId, false, true, MATCH_ANY_USER_MESSAGE);
        }
        return flags;
    }

    /**
     * getPackageInfoInternal / getApplicationInfoInternal / getPackageUid: false when the user does not exist
     * (the caller answers null / -1); else the MATCH_ANY_USER check, then the cross-user check (which throw).
     */
    public boolean admitPackageQuery(long flags, int userId, String message) {
        if (!exists(userId)) return false;
        updateFlagsForPackage(flags, userId);
        enforceCrossUserPermission(userId, false, false, message);
        return true;
    }

    /**
     * queryIntentActivitiesInternal / resolveIntentInternal: false when the user does not exist (empty list /
     * null); else the cross-user check.  updateFlagsForResolve does not check MATCH_ANY_USER.
     */
    public boolean admitResolve(int userId, String message) {
        if (!exists(userId)) return false;
        enforceCrossUserPermission(userId, false, false, message);
        return true;
    }
}
