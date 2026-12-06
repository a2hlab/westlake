/*
 * DeviceIdleControllerAdapter.java
 *
 * IDeviceIdleController adapter for the "deviceidle" service
 * (Context.DEVICE_IDLE_CONTROLLER).  AOSP serves it from DeviceIdleController
 * in system_server; here it is served in the app process from the inputs that
 * process has.
 *
 * Installed via OHServiceManager.lookupAdapter("deviceidle").
 * JobSchedulerFrameworkInitializer builds DeviceIdleManager from this binder,
 * and PowerWhitelistManager / PowerExemptionManager take their service from
 * DeviceIdleManager.getService().  Without the route the binder is null and
 * PowerExemptionManager.<init> throws NullPointerException, so every
 * PowerManager.isIgnoringBatteryOptimizations() call dies (Zello
 * com.zello.ui.Svc.onStartCommand, Patreon coroutine worker).
 *
 * Design: doc/design/sub-service/deviceidle_adapter_design_v3.html
 *
 * Behaviour (AOSP DeviceIdleController.BinderService, method by method):
 *  - Readers: AOSP logic over the sysconfig allow-in-power-save entries,
 *    resolved against the installed system packages and filtered by what the
 *    caller can see (DeviceIdleAllowlist).  No permission, as in AOSP.
 *  - Writers: the AOSP permission check runs first (DEVICE_POWER for the
 *    allowlist and exitIdle, CHANGE_DEVICE_IDLE_TEMP_WHITELIST for the
 *    temporary list).  Both are signature|privileged on AOSP.  Here the check
 *    goes Context -> ActivityManagerAdapter.checkPermission, and neither
 *    permission is mapped to an OH permission, so an installed app is refused
 *    with SecurityException -- inferred from source, not observed on a device;
 *    ActivityManagerAdapter grants on an unknown token or an exception (design
 *    doc D2).
 *  - Not routed to the OH standby service (SA 1914): StandbyServiceImpl::
 *    CheckCallerPermission refuses every HAP caller that is not a system app
 *    holding ohos.permission.DEVICE_STANDBY_EXEMPTION, and Android apps are
 *    installed APL_NORMAL, non-system.  OH's own exemption list is therefore
 *    not visible to Android apps (design doc, known differences).
 *  - Device idle state is not served here: PowerManager.isDeviceIdleMode goes
 *    to PowerManagerAdapter (PowerMgrClient::IsStandby), the single source.
 */
package adapter.deviceidle;

import android.app.ActivityThread;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.res.Resources;
import android.os.Binder;
import android.os.IDeviceIdleController;
import android.os.SystemClock;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.util.Arrays;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class DeviceIdleControllerAdapter extends IDeviceIdleController.Stub
        implements IDeviceIdleController {

    private static final String TAG = "OH_DeviceIdleAdapter";

    // AOSP SystemConfig.readAllPermissions reads <root>/etc/sysconfig, then
    // <root>/etc/permissions.  Our Android root is /system/android (same
    // directory PermissionManagerAdapter reads platform.xml from).
    private static final String[] SYSCONFIG_DIRS = {
        "/system/android/etc/sysconfig",
        "/system/android/etc/permissions",
    };

    // DeviceIdleController.Constants defaults, used only if the framework
    // resource cannot be read.
    private static final long DEFAULT_MAX_TEMP_MS = 5 * 60 * 1000L;
    private static final long DEFAULT_MMS_TEMP_MS = 60 * 1000L;
    private static final long DEFAULT_SMS_TEMP_MS = 20 * 1000L;

    private static final AndroidHost HOST = new AndroidHost();

    private static volatile DeviceIdleControllerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static DeviceIdleControllerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (DeviceIdleControllerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new DeviceIdleControllerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final long mMaxTempMs;
    private final long mMmsTempMs;
    private final long mSmsTempMs;
    private volatile DeviceIdleAllowlist mAllowlist;

    // Stub() takes its PermissionEnforcer from the system context
    // (@EnforcePermission on exitIdle); OHServiceManager.getAdapterBinder
    // calls OHEnvironment.ensureSystemContext() before getInstance().
    private DeviceIdleControllerAdapter() {
        mMaxTempMs = frameworkInteger(
                com.android.internal.R.integer.device_idle_max_temp_app_allowlist_duration_ms,
                DEFAULT_MAX_TEMP_MS);
        mMmsTempMs = frameworkInteger(
                com.android.internal.R.integer.device_idle_mms_temp_app_allowlist_duration_ms,
                DEFAULT_MMS_TEMP_MS);
        mSmsTempMs = frameworkInteger(
                com.android.internal.R.integer.device_idle_sms_temp_app_allowlist_duration_ms,
                DEFAULT_SMS_TEMP_MS);
        AdapterLog.i(TAG, "created (route \"deviceidle\"; AOSP allowlist logic in-process, "
                + "maxTemp=" + mMaxTempMs + "ms mms=" + mMmsTempMs + "ms sms=" + mSmsTempMs + "ms)");
    }

    /**
     * Built on first use rather than in the constructor: the allowlist needs
     * the PackageManager of the application, which may not exist yet when
     * SystemServiceRegistry first fetches the service.
     */
    private DeviceIdleAllowlist allowlist() {
        DeviceIdleAllowlist a = mAllowlist;
        if (a != null) {
            return a;
        }
        synchronized (this) {
            if (mAllowlist == null) {
                SysconfigPowerSaveReader sc = new SysconfigPowerSaveReader(m -> AdapterLog.w(TAG, m))
                        .readDirs(Arrays.asList(SYSCONFIG_DIRS));
                mAllowlist = new DeviceIdleAllowlist(HOST, sc.allowInPowerSaveExceptIdle,
                        sc.allowInPowerSave, mMaxTempMs, mMmsTempMs, mSmsTempMs);
                AdapterLog.i(TAG, "[BRIDGED] allowlist from sysconfig: allow-in-power-save="
                        + sc.allowInPowerSave.size() + " except-idle="
                        + sc.allowInPowerSaveExceptIdle.size() + " -> installed system "
                        + mAllowlist.describe());
            }
            return mAllowlist;
        }
    }

    // ------------------------------------------------------------------
    // Readers (no permission in AOSP)
    // ------------------------------------------------------------------

    @Override
    public String[] getRemovedSystemPowerWhitelistApps() {
        return allowlist().getRemovedSystemPowerWhitelistApps();
    }

    @Override
    public String[] getSystemPowerWhitelistExceptIdle() {
        return allowlist().getSystemPowerWhitelistExceptIdle();
    }

    @Override
    public String[] getSystemPowerWhitelist() {
        return allowlist().getSystemPowerWhitelist();
    }

    @Override
    public String[] getUserPowerWhitelist() {
        return allowlist().getUserPowerWhitelist();
    }

    @Override
    public String[] getFullPowerWhitelistExceptIdle() {
        return allowlist().getFullPowerWhitelistExceptIdle();
    }

    @Override
    public String[] getFullPowerWhitelist() {
        return allowlist().getFullPowerWhitelist();
    }

    @Override
    public int[] getAppIdWhitelistExceptIdle() {
        return allowlist().getAppIdWhitelistExceptIdle();
    }

    @Override
    public int[] getAppIdWhitelist() {
        return allowlist().getAppIdWhitelist();
    }

    @Override
    public int[] getAppIdUserWhitelist() {
        return allowlist().getAppIdUserWhitelist();
    }

    @Override
    public int[] getAppIdTempWhitelist() {
        return allowlist().getAppIdTempWhitelist();
    }

    @Override
    public boolean isPowerSaveWhitelistExceptIdleApp(String name) {
        return allowlist().isPowerSaveWhitelistExceptIdleApp(name);
    }

    @Override
    public boolean isPowerSaveWhitelistApp(String name) {
        return allowlist().isPowerSaveWhitelistApp(name);
    }

    // ------------------------------------------------------------------
    // Writers (DEVICE_POWER / CHANGE_DEVICE_IDLE_TEMP_WHITELIST in AOSP)
    // ------------------------------------------------------------------

    @Override
    public void addPowerSaveWhitelistApp(String name) {
        addPowerSaveWhitelistApps(java.util.Collections.singletonList(name));
    }

    @Override
    public int addPowerSaveWhitelistApps(List<String> packageNames) {
        int n = allowlist().addPowerSaveWhitelistApps(packageNames);
        AdapterLog.partial(TAG, "addPowerSaveWhitelistApps: " + n + " added to the process-local "
                + "user list (AOSP persists it in system_server)");
        return n;
    }

    @Override
    public void removePowerSaveWhitelistApp(String name) {
        allowlist().removePowerSaveWhitelistApp(name);
    }

    @Override
    public void removeSystemPowerWhitelistApp(String name) {
        allowlist().removeSystemPowerWhitelistApp(name);
    }

    @Override
    public void restoreSystemPowerWhitelistApp(String name) {
        allowlist().restoreSystemPowerWhitelistApp(name);
    }

    @Override
    public void addPowerSaveTempWhitelistApp(String name, long duration, int userId,
            int reasonCode, String reason) {
        allowlist().addPowerSaveTempWhitelistApp(name, duration, userId, reasonCode,
                "addPowerSaveTempWhitelistApp");
        logTemp("addPowerSaveTempWhitelistApp", name);
    }

    @Override
    public long addPowerSaveTempWhitelistAppForMms(String name, int userId, int reasonCode,
            String reason) {
        long d = allowlist().addPowerSaveTempWhitelistAppForMms(name, userId, reasonCode);
        logTemp("addPowerSaveTempWhitelistAppForMms", name);
        return d;
    }

    @Override
    public long addPowerSaveTempWhitelistAppForSms(String name, int userId, int reasonCode,
            String reason) {
        long d = allowlist().addPowerSaveTempWhitelistAppForSms(name, userId, reasonCode);
        logTemp("addPowerSaveTempWhitelistAppForSms", name);
        return d;
    }

    @Override
    public long whitelistAppTemporarily(String name, int userId, int reasonCode, String reason) {
        long d = allowlist().whitelistAppTemporarily(name, userId, reasonCode);
        logTemp("whitelistAppTemporarily", name);
        return d;
    }

    @Override
    public void exitIdle(String reason) {
        exitIdle_enforcePermission();
        // AOSP: exitIdleInternal -> becomeActiveLocked.  The idle state here
        // is the OH standby state, which only a system app holding
        // DEVICE_STANDBY_EXEMPTION may change (StandbyServiceImpl::
        // ReportDeviceStateChanged); an app that passed the Android check
        // still has no OH path to it.
        AdapterLog.noEquiv(TAG, "exitIdle(" + reason + "): OH standby state is not changeable "
                + "from an app process");
    }

    /** Reached only when the caller passed CHANGE_DEVICE_IDLE_TEMP_WHITELIST. */
    private static void logTemp(String method, String name) {
        AdapterLog.partial(TAG, method + "(" + name
                + "): process-local temp list (AOSP keeps it in system_server)");
    }

    // ------------------------------------------------------------------
    // Platform side
    // ------------------------------------------------------------------

    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        return at != null ? at.getSystemContext() : null;
    }

    private static final class AndroidHost implements DeviceIdleAllowlist.Host {
        @Override
        public int systemAppId(String pkg) {
            ApplicationInfo ai = applicationInfo(pkg, PackageManager.MATCH_SYSTEM_ONLY);
            // MATCH_SYSTEM_ONLY is the AOSP filter; the flag check keeps the
            // answer right even if the package manager ignores the match flag.
            return ai != null && (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0
                    ? UserHandle.getAppId(ai.uid) : -1;
        }

        @Override
        public int installedAppId(String pkg) {
            ApplicationInfo ai = applicationInfo(pkg, 0);
            return ai != null ? UserHandle.getAppId(ai.uid) : -1;
        }

        @Override
        public int installedAppIdAsUser(String pkg, int userId) {
            if (userId == UserHandle.myUserId()) {
                return installedAppId(pkg);
            }
            Context ctx = context();
            if (pkg == null || ctx == null) {
                return -1;
            }
            try {
                return UserHandle.getAppId(
                        ctx.getPackageManager().getApplicationInfoAsUser(pkg, 0, userId).uid);
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public boolean visibleToCaller(String pkg) {
            // AOSP: PackageManagerInternal.filterAppAccess (AppsFilter: <queries>,
            // QUERY_ALL_PACKAGES, ...).  This system's PackageManager has no Android
            // package-visibility model, so "visible" degrades to "resolves"
            // (design doc D3).
            return applicationInfo(pkg, 0) != null;
        }

        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int currentUserId() {
            // Single-user device: the foreground user is this process's user.
            return UserHandle.myUserId();
        }

        @Override
        public boolean hasCallingOrSelfPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission)
                    == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void enforceCallingOrSelfPermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException((message != null ? message + ": " : "")
                        + "requires " + permission + " (no context to check against)");
            }
            ctx.enforceCallingOrSelfPermission(permission, message);
        }

        @Override
        public long uptimeMillis() {
            return SystemClock.uptimeMillis();
        }

        private static ApplicationInfo applicationInfo(String pkg, int flags) {
            Context ctx = context();
            if (pkg == null || ctx == null) {
                return null;
            }
            try {
                return ctx.getPackageManager().getApplicationInfo(pkg, flags);
            } catch (PackageManager.NameNotFoundException e) {
                return null;
            }
        }
    }

    private static long frameworkInteger(int id, long fallback) {
        try {
            return Resources.getSystem().getInteger(id);
        } catch (Resources.NotFoundException e) {
            AdapterLog.w(TAG, "framework integer 0x" + Integer.toHexString(id)
                    + " not found, using the AOSP default " + fallback);
            return fallback;
        }
    }
}
