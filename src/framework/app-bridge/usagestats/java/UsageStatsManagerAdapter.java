package adapter.usagestats;

import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.Manifest;
import android.app.ActivityThread;
import android.app.PendingIntent;
import android.app.usage.BroadcastResponseStatsList;
import android.app.usage.IUsageStatsManager;
import android.app.usage.UsageEvents;
import android.app.usage.UsageEventsQuery;
import android.app.usage.UsageStatsManager;
import android.content.pm.ParceledListSlice;
import android.content.res.Resources;
import android.os.Binder;
import android.os.IBinder;
import android.os.PersistableBundle;
import android.os.Process;
import android.os.UserHandle;
import android.text.TextUtils;

import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import java.util.Collections;
import java.util.HashSet;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.WeakHashMap;

/**
 * UsageStatsService for an ordinary app.  Each method follows AOSP's checks for the caller; where
 * AOSP would serve data this product does not record, the call is WARN-deferred.
 * See tool/usagestats_ordinary_caller.tsv for the per-method AOSP pins.
 */
public final class UsageStatsManagerAdapter extends IUsageStatsManager.Stub
        implements IUsageStatsManager {
    private static final String TAG = "OH_UsageStats";
    private static final UsageStatsManagerAdapter INSTANCE = new UsageStatsManagerAdapter();

    // reportUsageStart/Stop bookkeeping, as UsageStatsService.mUsageReporters.  Weak keys release an
    // activity's token set once its Binder is collected; a live activity can still hold any number
    // of tokens, as in AOSP.  Nothing else in the adapter reads it.
    private final Map<IBinder, Set<String>> mUsageReporters = new WeakHashMap<>();

    private UsageStatsManagerAdapter() {}

    public static UsageStatsManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static SecurityException unsupported(String operation) {
        AdapterLog.deferred(TAG, operation + " requires an Android usage stats backend");
        return new SecurityException(operation + ": no Android usage stats data");
    }

    /**
     * Root and system callers (by app id) are deferred as callers AOSP would serve.  AOSP's path
     * is conditional on the app-op mode; see usagestats_adapter_design_v3.html §5.
     */
    private static boolean isPrivilegedCaller() {
        int appId = UserHandle.getAppId(Binder.getCallingUid());
        return appId == Process.ROOT_UID || appId == Process.SYSTEM_UID;
    }

    /** AOSP 17 AppStandbyController.isAppIdleEnabled build flag; false in the shipped framework-res. */
    private static boolean appStandbyEnabled() {
        return Resources.getSystem().getBoolean(
                com.android.internal.R.bool.config_enableAutoPowerModes);
    }

    /** BinderService.hasQueryPermission; only a verified PACKAGE_USAGE_STATS grant passes. */
    private static boolean hasQueryPermission() {
        if (isPrivilegedCaller()) {
            return true;
        }
        int uid = Binder.getCallingUid();
        // The native OH verifier can fall back to the self token for foreign callers.
        if (uid != Process.myUid()) {
            return false;
        }
        String[] mapped = PermissionMapper.mapToOHAll(Manifest.permission.PACKAGE_USAGE_STATS);
        if (mapped.length == 0) {
            return false;
        }
        for (String permission : mapped) {
            if (PermissionMapper.isPseudo(permission)
                    || AppOpsManagerAdapter.verifyOhPermission(uid, null, permission)
                            != PERMISSION_GRANTED) {
                return false;
            }
        }
        return true;
    }

    /** UserController.handleIncomingUser for a caller with no cross-user grant. */
    private static int handleIncomingUser(int userId, boolean requireFull, String name,
            String callerPackage) {
        int callingUid = Binder.getCallingUid();
        int callingUserId = UserHandle.getUserId(callingUid);
        if (userId == callingUserId) {
            return callingUserId;
        }
        // UserController.java:3389-3393: only USER_CURRENT_OR_SELF falls back to the caller's
        // own user; USER_CURRENT, like any other user, needs the cross-user grant.
        if (userId == UserHandle.USER_CURRENT_OR_SELF && !isPrivilegedCaller()) {
            return callingUserId;
        }
        if (isPrivilegedCaller()) {
            throw unsupported(name + " for user " + userId);
        }
        StringBuilder builder = new StringBuilder(128);
        builder.append("Permission Denial: ").append(name);
        if (callerPackage != null) {
            builder.append(" from ").append(callerPackage);
        }
        builder.append(" asks to run as user ").append(userId).append(" but is calling from uid ");
        UserHandle.formatUid(builder, callingUid);
        builder.append("; this requires ").append(Manifest.permission.INTERACT_ACROSS_USERS_FULL);
        if (!requireFull) {
            builder.append(" or ").append(Manifest.permission.INTERACT_ACROSS_USERS);
        }
        throw new SecurityException(builder.toString());
    }

    private static int packageUid(String packageName, int userId) {
        int uid = Binder.getCallingUid();
        // An isolated process runs under its own uid; AOSP's package lookup gives the host's.
        if (uid == Process.myUid() && !UserHandle.isIsolated(uid) && packageName != null
                && packageName.equals(ActivityThread.currentPackageName())) {
            return uid;
        }
        return PackageManagerAdapter.getInstance().getPackageUid(packageName, 0, userId);
    }

    /** ContextImpl.enforce message for a missing permission. */
    private static SecurityException denied(String message, String permission, boolean selfToo) {
        if (isPrivilegedCaller()) {
            return unsupported(message);
        }
        int uid = Binder.getCallingUid();
        return new SecurityException((message != null ? message + ": " : "")
                + (selfToo ? "Neither user " + uid + " nor current process has "
                        : "uid " + uid + " does not have ")
                + permission + ".");
    }

    /** PermissionEnforcer message for an AIDL @EnforcePermission method. */
    private static SecurityException accessDenied(String permission, String operation) {
        if (isPrivilegedCaller()) {
            return unsupported(operation);
        }
        return new SecurityException("Access denied, requires: " + permission);
    }

    private static SecurityException plainDenial(String message, String operation) {
        return isPrivilegedCaller() ? unsupported(operation) : new SecurityException(message);
    }

    private static ParceledListSlice queryDenied(String operation) {
        if (hasQueryPermission()) {
            throw unsupported(operation);
        }
        return null;
    }

    @Override
    public ParceledListSlice queryUsageStats(int bucketType, long beginTime, long endTime,
            String callingPackage, int userId) {
        // AOSP UsageStatsService.java:2400.
        return queryDenied("queryUsageStats");
    }

    @Override
    public ParceledListSlice queryConfigurationStats(int bucketType, long beginTime, long endTime,
            String callingPackage) {
        // AOSP UsageStatsService.java:2428.
        return queryDenied("queryConfigurationStats");
    }

    @Override
    public ParceledListSlice queryEventStats(int bucketType, long beginTime, long endTime,
            String callingPackage) {
        // AOSP UsageStatsService.java:2450.
        return queryDenied("queryEventStats");
    }

    @Override
    public UsageEvents queryEvents(long beginTime, long endTime, String callingPackage) {
        // AOSP UsageStatsService.java:2472.
        queryDenied("queryEvents");
        return null;
    }

    @Override
    public UsageEvents queryEventsWithFilter(UsageEventsQuery query, String callingPackage) {
        // AOSP UsageStatsService.java:2490-2495.
        Objects.requireNonNull(query);
        Objects.requireNonNull(callingPackage);
        queryDenied("queryEventsWithFilter");
        return null;
    }

    @Override
    public UsageEvents queryEventsForPackage(long beginTime, long endTime, String callingPackage) {
        // AOSP UsageStatsService.java:2526 checkCallerIsSameApp (message :2334).
        int callingUid = Binder.getCallingUid();
        if (callingPackage == null
                || packageUid(callingPackage, UserHandle.getUserId(callingUid)) != callingUid) {
            throw new SecurityException("Calling uid " + callingUid + " cannot query events"
                    + "for package " + callingPackage);
        }
        // Documented carve-out from the DEFERRED rule: AOSP returns the caller's own events, which
        // this product does not record.  An empty self-history is answered instead of a
        // SecurityException that AOSP never throws to the owning app.
        AdapterLog.partial(TAG, "queryEventsForPackage: this product records no usage events");
        return new UsageEvents(Collections.emptyList(), new String[0]);
    }

    @Override
    public UsageEvents queryEventsForUser(long beginTime, long endTime, int userId,
            String callingPackage) {
        // AOSP UsageStatsService.java:2547.
        queryDenied("queryEventsForUser");
        return null;
    }

    @Override
    public UsageEvents queryEventsForPackageForUser(long beginTime, long endTime, int userId,
            String pkg, String callingPackage) {
        // AOSP UsageStatsService.java:2566.
        queryDenied("queryEventsForPackageForUser");
        return null;
    }

    @Override
    public boolean isAppStandbyEnabled() {
        // AOSP UsageStatsService.java:2587 -> AppStandbyController.isAppIdleEnabled.
        if (appStandbyEnabled()) {
            throw unsupported("isAppStandbyEnabled");
        }
        return false;
    }

    @Override
    public boolean isAppInactive(String packageName, int userId, String callingPackage) {
        // AOSP UsageStatsService.java:2591-2609.
        int callingUid = Binder.getCallingUid();
        userId = handleIncomingUser(userId, false, "isAppInactive", null);
        if (packageName.equals(callingPackage)) {
            if (packageUid(callingPackage, userId) != callingUid) {
                return false;
            }
        } else if (!hasQueryPermission()) {
            return false;
        }
        // AppStandbyController.java:1546: nothing is idle while app standby is disabled.
        if (appStandbyEnabled()) {
            throw unsupported("isAppInactive");
        }
        return false;
    }

    @Override
    public void setAppInactive(String packageName, boolean inactive, int userId) {
        // AOSP UsageStatsService.java:2626-2633.
        handleIncomingUser(userId, true, "setAppInactive", null);
        throw denied("No permission to change app idle state",
                Manifest.permission.CHANGE_APP_IDLE_STATE, false);
    }

    private static final AdapterLog.RoutedKey ROUTED_BUCKET_OWN =
            AdapterLog.routedKey("usagestats", "getAppStandbyBucket", "OWN");
    private static final AdapterLog.RoutedKey ROUTED_BUCKET_OTHER =
            AdapterLog.routedKey("usagestats", "getAppStandbyBucket", "OTHER");

    @Override
    public int getAppStandbyBucket(String packageName, String callingPackage, int userId) {
        // AOSP UsageStatsService.java:2645-2671.
        int callingUid = Binder.getCallingUid();
        userId = handleIncomingUser(userId, false, "getAppStandbyBucket", null);
        int uid = packageUid(packageName, userId);
        boolean sameApp = uid == callingUid;
        if (!sameApp && !hasQueryPermission()) {
            throw new SecurityException("Don't have permission to query app standby bucket");
        }
        if (uid < 0) {
            throw new IllegalArgumentException(
                    "Cannot get standby bucket for non existent package (" + packageName + ")");
        }
        // AppStandbyController.java:1628-1629.
        boolean standbyEnabled = appStandbyEnabled();
        if (standbyEnabled) {
            throw unsupported("getAppStandbyBucket");
        }
        int bucket = UsageStatsManager.STANDBY_BUCKET_EXEMPTED;
        AdapterLog.Routed ev = AdapterLog.routedFirst(sameApp ? ROUTED_BUCKET_OWN : ROUTED_BUCKET_OTHER);
        if (ev != null) {
            ev.num(AdapterLog.RoutedField.RESULT, bucket)
                    .bool(AdapterLog.RoutedField.FLAG, standbyEnabled)
                    .token(AdapterLog.RoutedField.BRANCH, sameApp ? "SAME_APP" : "QUERY_PERMISSION").emit();
        }
        return bucket;
    }

    @Override
    public void setAppStandbyBucket(String packageName, int bucket, int userId) {
        // AOSP UsageStatsService.java:2681 (@EnforcePermission CHANGE_APP_IDLE_STATE).
        throw accessDenied(Manifest.permission.CHANGE_APP_IDLE_STATE, "setAppStandbyBucket");
    }

    @Override
    public ParceledListSlice getAppStandbyBuckets(String callingPackage, int userId) {
        // AOSP UsageStatsService.java:2699-2708.
        handleIncomingUser(userId, false, "getAppStandbyBucket", null);
        if (!hasQueryPermission()) {
            throw new SecurityException("Don't have permission to query app standby bucket");
        }
        throw unsupported("getAppStandbyBuckets");
    }

    @Override
    public void setAppStandbyBuckets(ParceledListSlice appBuckets, int userId) {
        // AOSP UsageStatsService.java:2733 (@EnforcePermission CHANGE_APP_IDLE_STATE).
        throw accessDenied(Manifest.permission.CHANGE_APP_IDLE_STATE, "setAppStandbyBuckets");
    }

    @Override
    public int getAppMinStandbyBucket(String packageName, String callingPackage, int userId) {
        // AOSP UsageStatsService.java:2747-2771.
        int callingUid = Binder.getCallingUid();
        userId = handleIncomingUser(userId, false, "getAppStandbyBucket", null);
        int uid = packageUid(packageName, userId);
        if (uid != callingUid && !hasQueryPermission()) {
            throw new SecurityException("Don't have permission to query min app standby bucket");
        }
        if (uid < 0) {
            throw new IllegalArgumentException("Cannot get min standby bucket for non existent package ("
                    + packageName + ")");
        }
        // AppStandbyController.java:1451-1452.
        if (appStandbyEnabled()) {
            throw unsupported("getAppMinStandbyBucket");
        }
        return UsageStatsManager.STANDBY_BUCKET_EXEMPTED;
    }

    @Override
    public void setEstimatedLaunchTime(String packageName, long estimatedLaunchTime, int userId) {
        // AOSP UsageStatsService.java:2786 (@EnforcePermission CHANGE_APP_LAUNCH_TIME_ESTIMATE).
        throw accessDenied(Manifest.permission.CHANGE_APP_LAUNCH_TIME_ESTIMATE,
                "setEstimatedLaunchTime");
    }

    @Override
    public void setEstimatedLaunchTimes(ParceledListSlice appLaunchTimes, int userId) {
        // AOSP UsageStatsService.java:2801 (@EnforcePermission CHANGE_APP_LAUNCH_TIME_ESTIMATE).
        throw accessDenied(Manifest.permission.CHANGE_APP_LAUNCH_TIME_ESTIMATE,
                "setEstimatedLaunchTimes");
    }

    @Override
    public void onCarrierPrivilegedAppsChanged() {
        // AOSP UsageStatsService.java:2817-2819.
        throw denied("onCarrierPrivilegedAppsChanged can only be called by privileged apps.",
                Manifest.permission.BIND_CARRIER_SERVICES, true);
    }

    @Override
    public void reportChooserSelection(String packageName, int userId, String contentType,
            String[] annotations, String action) {
        // AOSP UsageStatsService.java:2832-2845.
        if (packageName == null) {
            throw new IllegalArgumentException("Package selection must not be null.");
        }
        if (contentType == null || contentType.isBlank() || action == null || action.isBlank()) {
            return;
        }
        throw plainDenial("Only the system or holders of the REPORT_USAGE_STATS"
                + " permission are allowed to call reportChooserSelection", "reportChooserSelection");
    }

    @Override
    public void reportUserInteraction(String packageName, int userId) {
        // AOSP UsageStatsService.java:2373-2377.
        throw plainDenial("Only the system or holders of the REPORT_USAGE_STATS"
                + " permission are allowed to call reportUserInteraction", "reportUserInteraction");
    }

    @Override
    public void reportUserInteractionWithBundle(String packageName, int userId,
            PersistableBundle extras) {
        // AOSP UsageStatsService.java:2869-2885, then the :2373 check.
        Objects.requireNonNull(packageName);
        if (extras == null || extras.size() == 0) {
            throw new IllegalArgumentException("Emtry extras!");
        }
        if (TextUtils.isEmpty(extras.getString(UsageStatsManager.EXTRA_EVENT_CATEGORY))) {
            throw new IllegalArgumentException("Empty " + UsageStatsManager.EXTRA_EVENT_CATEGORY);
        }
        if (TextUtils.isEmpty(extras.getString(UsageStatsManager.EXTRA_EVENT_ACTION))) {
            throw new IllegalArgumentException("Empty " + UsageStatsManager.EXTRA_EVENT_ACTION);
        }
        reportUserInteraction(packageName, userId);
    }

    @Override
    public void registerAppUsageObserver(int observerId, String[] packages, long timeLimitMs,
            PendingIntent callback, String callingPackage) {
        // AOSP UsageStatsService.java:2899-2900.
        throw plainDenial("Caller doesn't have OBSERVE_APP_USAGE permission",
                "registerAppUsageObserver");
    }

    @Override
    public void unregisterAppUsageObserver(int observerId, String callingPackage) {
        // AOSP UsageStatsService.java:2922-2923.
        throw plainDenial("Caller doesn't have OBSERVE_APP_USAGE permission",
                "unregisterAppUsageObserver");
    }

    @Override
    public void registerUsageSessionObserver(int sessionObserverId, String[] observed,
            long timeLimitMs, long sessionThresholdTimeMs, PendingIntent limitReachedCallbackIntent,
            PendingIntent sessionEndCallbackIntent, String callingPackage) {
        // AOSP UsageStatsService.java:2941-2942.
        throw plainDenial("Caller doesn't have OBSERVE_APP_USAGE permission",
                "registerUsageSessionObserver");
    }

    @Override
    public void unregisterUsageSessionObserver(int sessionObserverId, String callingPackage) {
        // AOSP UsageStatsService.java:2965-2966.
        throw plainDenial("Caller doesn't have OBSERVE_APP_USAGE permission",
                "unregisterUsageSessionObserver");
    }

    @Override
    public void registerAppUsageLimitObserver(int observerId, String[] packages, long timeLimitMs,
            long timeUsedMs, PendingIntent callback, String callingPackage) {
        // AOSP UsageStatsService.java:2985-2989; this product has no supervision app.
        throw plainDenial("Caller must be the active supervision app or "
                + "it must have both SUSPEND_APPS and OBSERVE_APP_USAGE permissions",
                "registerAppUsageLimitObserver");
    }

    @Override
    public void unregisterAppUsageLimitObserver(int observerId, String callingPackage) {
        // AOSP UsageStatsService.java:3011-3015.
        throw plainDenial("Caller must be the active supervision app or "
                + "it must have both SUSPEND_APPS and OBSERVE_APP_USAGE permissions",
                "unregisterAppUsageLimitObserver");
    }

    @Override
    public void reportUsageStart(IBinder activity, String token, String callingPackage) {
        // AOSP UsageStatsService.java:3030.
        reportPastUsageStart(activity, token, 0, callingPackage);
    }

    @Override
    public void reportPastUsageStart(IBinder activity, String token, long timeAgoMs,
            String callingPackage) {
        // AOSP UsageStatsService.java:3041-3055.  With no usage observers registered, the
        // AppTimeLimitController note has no effect visible to an ordinary caller.
        Objects.requireNonNull(activity);
        Set<String> tokens;
        synchronized (mUsageReporters) {
            tokens = mUsageReporters.computeIfAbsent(activity, k -> new HashSet<>());
        }
        synchronized (tokens) {
            if (!tokens.add(token)) {
                throw new IllegalArgumentException(token + " for " + callingPackage
                        + " is already reported as started for this activity");
            }
        }
    }

    @Override
    public void reportUsageStop(IBinder activity, String token, String callingPackage) {
        // AOSP UsageStatsService.java:3070-3085.
        Objects.requireNonNull(activity);
        Set<String> tokens;
        synchronized (mUsageReporters) {
            tokens = mUsageReporters.get(activity);
            if (tokens == null) {
                throw new IllegalArgumentException(
                        "Unknown reporter trying to stop token " + token + " for "
                                + callingPackage);
            }
        }
        synchronized (tokens) {
            if (!tokens.remove(token)) {
                throw new IllegalArgumentException(token + " for " + callingPackage
                        + " is already reported as stopped for this activity");
            }
        }
    }

    @Override
    public int getUsageSource() {
        // AOSP UsageStatsService.java:3094-3095.
        throw plainDenial("Caller doesn't have OBSERVE_APP_USAGE permission", "getUsageSource");
    }

    @Override
    public void forceUsageSourceSettingRead() {
        // AOSP UsageStatsService.java:3103-3105 rereads a setting; nothing is returned or exposed.
    }

    @Override
    public long getLastTimeAnyComponentUsed(String packageName, String callingPackage) {
        // AOSP UsageStatsService.java:3109-3113.
        if (isPrivilegedCaller()) {
            throw unsupported("getLastTimeAnyComponentUsed");
        }
        throw new SecurityException("Caller doesn't have INTERACT_ACROSS_USERS permission");
    }

    @Override
    public BroadcastResponseStatsList queryBroadcastResponseStats(String packageName, long id,
            String callingPackage, int userId) {
        // AOSP UsageStatsService.java:3130-3138.
        Objects.requireNonNull(callingPackage);
        if (id < 0) {
            throw new IllegalArgumentException("id needs to be >=0");
        }
        throw denied("queryBroadcastResponseStats",
                Manifest.permission.ACCESS_BROADCAST_RESPONSE_STATS, true);
    }

    @Override
    public void clearBroadcastResponseStats(String packageName, long id, String callingPackage,
            int userId) {
        // AOSP UsageStatsService.java:3154-3162.
        Objects.requireNonNull(callingPackage);
        if (id < 0) {
            throw new IllegalArgumentException("id needs to be >=0");
        }
        throw denied("clearBroadcastResponseStats",
                Manifest.permission.ACCESS_BROADCAST_RESPONSE_STATS, true);
    }

    @Override
    public void clearBroadcastEvents(String callingPackage, int userId) {
        // AOSP UsageStatsService.java:3173-3177.
        Objects.requireNonNull(callingPackage);
        throw denied("clearBroadcastEvents",
                Manifest.permission.ACCESS_BROADCAST_RESPONSE_STATS, true);
    }

    @Override
    public boolean isPackageExemptedFromBroadcastResponseStats(String callingPackage, int userId) {
        // AOSP UsageStatsService.java:3188-3192.
        Objects.requireNonNull(callingPackage);
        throw denied("isPackageExemptedFromBroadcastResponseStats",
                Manifest.permission.DUMP, true);
    }

    @Override
    public String getAppStandbyConstant(String key) {
        // AOSP UsageStatsService.java:3200-3203.
        Objects.requireNonNull(key);
        throw plainDenial("Caller doesn't have READ_DEVICE_CONFIG permission",
                "getAppStandbyConstant");
    }
}
