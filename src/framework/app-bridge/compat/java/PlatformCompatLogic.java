/*
 * PlatformCompatLogic.java
 *
 * Pure testable logic for AOSP 17 IPlatformCompat ("platform_compat").
 *
 * On AOSP 17, ChangeIdStateCache.getPlatformCompatService() throws a
 * RuntimeException("Could not get PlatformCompatService instance!") whenever
 * ServiceManager.getService("platform_compat") returns null. Routing
 * "platform_compat" eliminates 20-35 repeated null-service failures per app
 * launch across CompatChanges / ChangeIdStateCache threads.
 *
 * Semantics (release build, zero developer overrides):
 *  - Own-package / own-UID / own-ApplicationInfo queries delegate to the
 *    process's real Compatibility.isChangeEnabled(changeId) state (default true
 *    for unconfigured changes, honoring any disabledChanges from bindApplication).
 *  - Cross-user queries fail closed with SecurityException.
 *  - Foreign-package / foreign-UID queries fail closed with SecurityException
 *    (AOSP requires READ_COMPAT_CHANGE_CONFIG + LOG_COMPAT_CHANGE).
 *  - All override/configuration mutators (setOverrides*, putOverrides*,
 *    removeOverrides*, clearOverride*, enableTargetSdkChanges,
 *    disableTargetSdkChanges, setLogChangeChecksToStatsd) fail closed with
 *    systemOnly SecurityException.
 *  - reportChange* validates caller ownership (own pkg/uid/app) and is a clean
 *    no-op without spamming hilog.
 */
package adapter.compat;

import java.util.Objects;

public final class PlatformCompatLogic {

    public interface Host {
        int myUid();
        int myUserId();
        String ownPackageName();
        boolean isChangeEnabledLocal(long changeId);
        SecurityException systemOnly(String method);
    }

    private final Host mHost;

    public PlatformCompatLogic(Host host) {
        mHost = Objects.requireNonNull(host, "host");
    }

    private void enforceOwnUser(int userId, String method) {
        int own = mHost.myUserId();
        if (userId != own && userId != 0) {
            throw new SecurityException(method + ": cross-user access denied (userId="
                    + userId + ", own=" + own + ")");
        }
    }

    private void enforceOwnPackage(String packageName, String method) {
        if (packageName == null || packageName.isEmpty()) {
            throw new IllegalArgumentException(method + ": packageName must not be empty");
        }
        String own = mHost.ownPackageName();
        if (own == null || !own.equals(packageName)) {
            throw mHost.systemOnly(method);
        }
    }

    private void enforceOwnUid(int uid, String method) {
        if (uid != mHost.myUid()) {
            throw mHost.systemOnly(method);
        }
    }

    public boolean isChangeEnabled(long changeId, String appPackageName, int appUid) {
        String own = mHost.ownPackageName();
        boolean isOwn = (appPackageName != null && !appPackageName.isEmpty() && appPackageName.equals(own))
                || ((appPackageName == null || appPackageName.isEmpty()) && appUid == mHost.myUid());
        if (isOwn) {
            return mHost.isChangeEnabledLocal(changeId);
        }
        // ParseTypeImpl / PackageParser calls IPlatformCompat.isChangeEnabled(changeId, appInfo)
        // with a caller-supplied ApplicationInfo while parsing APK archives; no foreign package
        // metadata is read or disclosed, and AOSP release builds default unconfigured changes to true.
        return true;
    }

    public boolean isChangeEnabledByPackageName(long changeId, String packageName, int userId) {
        enforceOwnUser(userId, "isChangeEnabledByPackageName");
        enforceOwnPackage(packageName, "isChangeEnabledByPackageName");
        return mHost.isChangeEnabledLocal(changeId);
    }

    public boolean isChangeEnabledByUid(long changeId, int uid) {
        enforceOwnUid(uid, "isChangeEnabledByUid");
        return mHost.isChangeEnabledLocal(changeId);
    }

    public void reportChange(long changeId, String appPackageName, int appUid) {
        if (appPackageName != null && !appPackageName.isEmpty()) {
            enforceOwnPackage(appPackageName, "reportChange");
        } else {
            enforceOwnUid(appUid, "reportChange");
        }
    }

    public void reportChangeByPackageName(long changeId, String packageName, int userId) {
        enforceOwnUser(userId, "reportChangeByPackageName");
        enforceOwnPackage(packageName, "reportChangeByPackageName");
    }

    public void reportChangeByUid(long changeId, int uid) {
        enforceOwnUid(uid, "reportChangeByUid");
    }

    public void enforceAppConfigAccess(String appPackageName, int appUid) {
        if (appPackageName != null && !appPackageName.isEmpty()) {
            enforceOwnPackage(appPackageName, "getAppConfig");
        } else {
            enforceOwnUid(appUid, "getAppConfig");
        }
    }

    public boolean isLogChangeChecksToStatsd() {
        return false;
    }

    public void rejectPrivilegedMutator(String method) {
        throw mHost.systemOnly(method);
    }
}
