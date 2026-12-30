package adapter.appfunctions;

/**
 * Pure Java validation & fail-closed policy for {@link AppFunctionManagerAdapter}.
 *
 * <p>Honest 0-AppFunction baseline: no AppFunction execution runtime exists on OHOS,
 * so own-package / own-user queries return disabled/empty answers, cross-user or
 * foreign-package queries fail closed with {@link SecurityException}, and privileged
 * execution / observation / access-flag mutators fail closed.
 */
public final class AppFunctionLogic {
    public static final int USER_CURRENT = -2;
    public static final int USER_CURRENT_OR_SELF = -3;
    public static final int ACCESS_REQUEST_STATE_UNREQUESTABLE = 0;

    private AppFunctionLogic() {}

    public static void requireOwnUser(int userId, int ownUserId) {
        if (userId != ownUserId && userId != USER_CURRENT && userId != USER_CURRENT_OR_SELF) {
            throw new SecurityException("Cross-user app_function access denied: userId=" + userId
                    + " ownUserId=" + ownUserId);
        }
    }

    public static void requireOwnPackage(String pkg, String ownPkg) {
        if (pkg == null || pkg.isEmpty()) {
            throw new SecurityException("AppFunction package must not be empty");
        }
        if (ownPkg != null && !ownPkg.isEmpty() && !pkg.equals(ownPkg)) {
            throw new SecurityException("AppFunction package mismatch: pkg=" + pkg
                    + " ownPkg=" + ownPkg);
        }
    }

    public static boolean checkEnabledOwnOrThrow(String callingPkg, String targetPkg,
            String ownPkg) {
        requireOwnPackage(callingPkg, ownPkg);
        if (targetPkg == null || targetPkg.isEmpty()) {
            throw new IllegalArgumentException("targetPackage must not be empty");
        }
        if (ownPkg != null && !ownPkg.isEmpty() && !targetPkg.equals(ownPkg)) {
            throw new SecurityException(
                    "EXECUTE_APP_FUNCTIONS required to query foreign target: " + targetPkg);
        }
        return false;
    }

    public static void requireNonEmptyTarget(String targetPackageName) {
        if (targetPackageName == null || targetPackageName.isEmpty()) {
            throw new IllegalArgumentException("targetPackageName must not be empty");
        }
    }
}
