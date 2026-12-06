/*
 * IncomingUser.java
 *
 * AOSP 17 UserController.handleIncomingUser(allowAll=false, ALLOW_NON_FULL) and
 * UserHandle.formatUid, for the in-process system services that take a userId
 * (LocaleLogic, LocationLogic; TrustLogic uses the ALLOW_FULL_ONLY form).  No Android types
 * (host-tested with them).
 *
 * Source: frameworks/base android-17.0.0_r1
 *   services/core/java/com/android/server/am/UserController.java:3341-3436
 *   core/java/android/os/UserHandle.java formatUid; core/java/android/os/Process.java uid ranges
 *
 * This device runs one user, so the current user is the caller's.
 */
package adapter.core;

public final class IncomingUser {

    public static final String INTERACT_ACROSS_USERS = "android.permission.INTERACT_ACROSS_USERS";
    public static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";
    public static final int USER_ALL = -1;               // UserHandle.USER_ALL
    public static final int USER_CURRENT = -2;           // UserHandle.USER_CURRENT
    public static final int USER_CURRENT_OR_SELF = -3;   // UserHandle.USER_CURRENT_OR_SELF

    // Process.java
    static final int FIRST_APPLICATION_UID = 10000;
    static final int FIRST_APP_ZYGOTE_ISOLATED_UID = 90000;
    static final int LAST_APP_ZYGOTE_ISOLATED_UID = 98999;
    static final int FIRST_ISOLATED_UID = 99000;
    static final int LAST_ISOLATED_UID = 99999;
    static final int PER_USER_RANGE = 100000;

    /** checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED */
    public interface Permissions {
        boolean has(String permission);
    }

    private IncomingUser() {
    }

    /**
     * The user the call acts for.  USER_CURRENT_OR_SELF falls back to the caller's user; USER_CURRENT and
     * another user need INTERACT_ACROSS_USERS_FULL or INTERACT_ACROSS_USERS, else AOSP's "Permission Denial"
     * SecurityException; USER_ALL (and any other negative id) is then "Call does not support special user".
     */
    public static int handle(int callingUid, int callingUserId, int userId, Permissions p, String name) {
        if (userId == callingUserId) return userId;
        int target = (userId == USER_CURRENT || userId == USER_CURRENT_OR_SELF) ? callingUserId : userId;
        boolean allow = p.has(INTERACT_ACROSS_USERS_FULL) || p.has(INTERACT_ACROSS_USERS);
        if (!allow) {
            if (userId == USER_CURRENT_OR_SELF) {
                target = callingUserId;
            } else {
                throw new SecurityException("Permission Denial: " + name + " asks to run as user " + userId
                        + " but is calling from uid " + formatUid(callingUid) + "; this requires "
                        + INTERACT_ACROSS_USERS_FULL + " or " + INTERACT_ACROSS_USERS);
            }
        }
        if (target < 0) {
            throw new IllegalArgumentException("Call does not support special user #" + target);
        }
        return target;
    }

    /**
     * handleIncomingUser(allowAll=false, ALLOW_FULL_ONLY), i.e. ActivityManager.handleIncomingUser(...,
     * requireFull=true, ...) as TrustManagerService.isDeviceLocked / isDeviceSecure call it: only
     * INTERACT_ACROSS_USERS_FULL lets a caller act for another user (or USER_CURRENT), and the denial names
     * that permission alone; USER_CURRENT_OR_SELF without it falls back to the caller's user.
     */
    public static int handleFull(int callingUid, int callingUserId, int userId, Permissions p, String name) {
        try {
            // ALLOW_FULL_ONLY: INTERACT_ACROSS_USERS alone never allows
            return handle(callingUid, callingUserId, userId,
                    perm -> INTERACT_ACROSS_USERS_FULL.equals(perm) && p.has(perm), name);
        } catch (SecurityException e) {
            // and the denial names INTERACT_ACROSS_USERS_FULL only
            String m = e.getMessage(), alt = " or " + INTERACT_ACROSS_USERS;
            throw new SecurityException(m != null && m.endsWith(alt) ? m.substring(0, m.length() - alt.length()) : m);
        }
    }

    /**
     * UserHandle.formatUid: system uids as the number; u<user>a<n> apps, u<user>s<n> per-user system ids,
     * u<user>i<n> isolated, u<user>ai<n> app-zygote isolated.  (Private-compute-core uids, flag-gated in AOSP,
     * are not modelled: no such uid exists here.)
     */
    public static String formatUid(int uid) {
        if (uid < FIRST_APPLICATION_UID) return Integer.toString(uid);
        int user = uid / PER_USER_RANGE, app = uid % PER_USER_RANGE;
        StringBuilder sb = new StringBuilder("u").append(user);
        boolean isolated = (app >= FIRST_ISOLATED_UID && app <= LAST_ISOLATED_UID)
                || (app >= FIRST_APP_ZYGOTE_ISOLATED_UID && app <= LAST_APP_ZYGOTE_ISOLATED_UID);
        if (isolated) {
            if (app > FIRST_ISOLATED_UID) {
                sb.append('i').append(app - FIRST_ISOLATED_UID);
            } else {
                sb.append("ai").append(app - FIRST_APP_ZYGOTE_ISOLATED_UID);
            }
        } else if (app >= FIRST_APPLICATION_UID) {
            sb.append('a').append(app - FIRST_APPLICATION_UID);
        } else {
            sb.append('s').append(app);
        }
        return sb.toString();
    }
}
