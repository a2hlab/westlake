/*
 * DeviceIdleAllowlist.java
 *
 * The power-save allowlist state of AOSP DeviceIdleController, computed in the
 * app process.  Every method here mirrors the DeviceIdleController member of
 * the same purpose (aosp.17 apex/jobscheduler/service/java/com/android/server/
 * DeviceIdleController.java):
 *
 *   system lists   onStart(): sysconfig <allow-in-power-save> and
 *                  <allow-in-power-save-except-idle>, kept only when the
 *                  package resolves as an installed SYSTEM app
 *                  (getApplicationInfo(pkg, MATCH_SYSTEM_ONLY)).
 *   user list      addPowerSaveWhitelistAppsInternal / removePowerSave-
 *                  WhitelistAppInternal (writers need DEVICE_POWER).
 *   removed list   removeSystemPowerWhitelistAppInternal /
 *                  restoreSystemPowerWhitelistAppInternal (DEVICE_POWER).
 *   temp list      addPowerSaveTempWhitelistAppDirectInternal: appId -> end
 *                  time, duration capped at MAX_TEMP_APP_ALLOWLIST_DURATION_MS
 *                  (writers need CHANGE_DEVICE_IDLE_TEMP_WHITELIST).
 *   read filter    package-name results drop packages the caller cannot see
 *                  (PackageManagerInternal.filterAppAccess).  Host decides
 *                  "can see"; on this system that degrades to "resolves at all"
 *                  (no Android package-visibility model; design doc D3).
 *
 * Why not the OH standby service: OH 7.0.0.39 StandbyServiceImpl answers a HAP
 * caller only if it is a system app holding ohos.permission.
 * DEVICE_STANDBY_EXEMPTION (CheckCallerPermission / IsSystemAppWithPermission),
 * and every Android app here is installed APL_NORMAL, non-system.  OH's own
 * exemption list is therefore invisible to Android apps; this class answers
 * from the inputs the app process does have.  See
 * doc/design/sub-service/deviceidle_adapter_design_v3.html.
 *
 * The user / removed / temp lists live in this process only: AOSP keeps them
 * in system_server and persists them to /data/system/deviceidle.xml, and no
 * system-wide store exists here.  Their writers require signature|privileged
 * permissions (DEVICE_POWER, CHANGE_DEVICE_IDLE_TEMP_WHITELIST); the check goes
 * through ActivityManagerAdapter.checkPermission, which maps neither to an OH
 * permission, so an installed app is expected to be refused and the lists to
 * stay empty -- inferred from source, not observed on a device, and
 * ActivityManagerAdapter grants on an unknown token or an exception (design
 * doc D2).
 *
 * No Android types: the platform side is behind Host so the logic runs in a
 * host unit test (tool/tests/host_deviceidle_test.py).
 */
package adapter.deviceidle;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;

final class DeviceIdleAllowlist {

    /** Platform side of the allowlist; implemented on Android by DeviceIdleControllerAdapter. */
    interface Host {
        /** appId of an installed system package, or -1 (getApplicationInfo(MATCH_SYSTEM_ONLY)). */
        int systemAppId(String pkg);

        /** appId of an installed package, or -1 (getApplicationInfo(pkg, 0)). */
        int installedAppId(String pkg);

        /** appId of pkg installed for userId, or -1 (getApplicationInfoAsUser(pkg, 0, userId)). */
        int installedAppIdAsUser(String pkg, int userId);

        /** Binder.getCallingUid (the app's own uid for an in-process call). */
        int callingUid();

        /** ActivityManager's current (foreground) user. */
        int currentUserId();

        /** Context.checkCallingOrSelfPermission == PERMISSION_GRANTED. */
        boolean hasCallingOrSelfPermission(String permission);

        /** False when the caller cannot see pkg (PackageManagerInternal.filterAppAccess). */
        boolean visibleToCaller(String pkg);

        /** Context.enforceCallingOrSelfPermission: throws SecurityException when not granted. */
        void enforceCallingOrSelfPermission(String permission, String message);

        /** SystemClock.uptimeMillis (AOSP Injector.getUptimeMillis). */
        long uptimeMillis();
    }

    static final String DEVICE_POWER = "android.permission.DEVICE_POWER";
    static final String CHANGE_DEVICE_IDLE_TEMP_WHITELIST =
            "android.permission.CHANGE_DEVICE_IDLE_TEMP_WHITELIST";

    static final String INTERACT_ACROSS_USERS = "android.permission.INTERACT_ACROSS_USERS";
    static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";

    // PowerExemptionManager.REASON_DENIED / TEMPORARY_ALLOW_LIST_TYPE_NONE
    // (getTempAllowListType: a REASON_DENIED request adds nothing).
    static final int REASON_DENIED = -1;

    // UserHandle constants.
    static final int PER_USER_RANGE = 100000;
    static final int USER_CURRENT = -2;
    static final int USER_CURRENT_OR_SELF = -3;
    static final int ROOT_UID = 0;
    static final int SYSTEM_UID = 1000;

    private final Host mHost;
    private final long mMaxTempDurationMs;
    private final long mMmsTempDurationMs;
    private final long mSmsTempDurationMs;

    // AOSP field names, so the mirror stays readable side by side.
    private final Map<String, Integer> mPowerSaveWhitelistAppsExceptIdle = new LinkedHashMap<>();
    private final Map<String, Integer> mPowerSaveWhitelistApps = new LinkedHashMap<>();
    private final Map<String, Integer> mPowerSaveWhitelistUserApps = new LinkedHashMap<>();
    private final Map<String, Integer> mRemovedFromSystemWhitelistApps = new LinkedHashMap<>();
    private final Map<Integer, Long> mTempWhitelistAppIdEndTimes = new HashMap<>();

    /**
     * DeviceIdleController.onStart: resolve the sysconfig entries against the
     * installed system packages.  allow-in-power-save packages go on both the
     * except-idle and the full list, as in AOSP.
     */
    DeviceIdleAllowlist(Host host, Collection<String> allowInPowerSaveExceptIdle,
            Collection<String> allowInPowerSave, long maxTempDurationMs,
            long mmsTempDurationMs, long smsTempDurationMs) {
        mHost = host;
        mMaxTempDurationMs = maxTempDurationMs;
        mMmsTempDurationMs = mmsTempDurationMs;
        mSmsTempDurationMs = smsTempDurationMs;
        for (String pkg : allowInPowerSaveExceptIdle) {
            int appId = host.systemAppId(pkg);
            if (appId >= 0) {
                mPowerSaveWhitelistAppsExceptIdle.put(pkg, appId);
            }
        }
        for (String pkg : allowInPowerSave) {
            int appId = host.systemAppId(pkg);
            if (appId >= 0) {
                mPowerSaveWhitelistAppsExceptIdle.put(pkg, appId);
                mPowerSaveWhitelistApps.put(pkg, appId);
            }
        }
    }

    // ---------------------------------------------------------------- writers

    /** BinderService.addPowerSaveWhitelistApps + addPowerSaveWhitelistAppsInternal. */
    int addPowerSaveWhitelistApps(List<String> pkgNames) {
        mHost.enforceCallingOrSelfPermission(DEVICE_POWER, null);
        int numErrors = 0;
        synchronized (this) {
            for (int i = pkgNames.size() - 1; i >= 0; --i) {
                final String name = pkgNames.get(i);
                if (name == null) {
                    numErrors++;
                    continue;
                }
                int appId = mHost.installedAppId(name);
                if (appId < 0) {
                    numErrors++;
                    continue;
                }
                mPowerSaveWhitelistUserApps.put(name, appId);
            }
        }
        return pkgNames.size() - numErrors;
    }

    /** BinderService.removePowerSaveWhitelistApp. */
    void removePowerSaveWhitelistApp(String name) {
        mHost.enforceCallingOrSelfPermission(DEVICE_POWER, null);
        synchronized (this) {
            if (mPowerSaveWhitelistUserApps.remove(name) == null
                    && mPowerSaveWhitelistAppsExceptIdle.containsKey(name)) {
                throw new UnsupportedOperationException("Cannot remove system whitelisted app");
            }
        }
    }

    /** BinderService.removeSystemPowerWhitelistApp + removeSystemPowerWhitelistAppInternal. */
    void removeSystemPowerWhitelistApp(String name) {
        mHost.enforceCallingOrSelfPermission(DEVICE_POWER, null);
        synchronized (this) {
            if (mPowerSaveWhitelistApps.containsKey(name)) {
                mRemovedFromSystemWhitelistApps.put(name, mPowerSaveWhitelistApps.remove(name));
            }
        }
    }

    /** BinderService.restoreSystemPowerWhitelistApp + restoreSystemPowerWhitelistAppInternal. */
    void restoreSystemPowerWhitelistApp(String name) {
        mHost.enforceCallingOrSelfPermission(DEVICE_POWER, null);
        synchronized (this) {
            if (mRemovedFromSystemWhitelistApps.containsKey(name)) {
                mPowerSaveWhitelistApps.put(name, mRemovedFromSystemWhitelistApps.remove(name));
            }
        }
    }

    /**
     * addPowerSaveTempAllowlistAppChecked + addPowerSaveTempAllowlistAppInternal
     * + addPowerSaveTempWhitelistAppDirectInternal, in AOSP order: the
     * CHANGE_DEVICE_IDLE_TEMP_WHITELIST check, handleIncomingUser(allowAll =
     * false, requireFull = false), getTempAllowListType (REASON_DENIED adds
     * nothing), then the package looked up for the resolved user.  A package
     * that does not resolve adds nothing, as in AOSP.
     */
    void addPowerSaveTempWhitelistApp(String packageName, long durationMs, int userId,
            int reasonCode, String name) {
        mHost.enforceCallingOrSelfPermission(CHANGE_DEVICE_IDLE_TEMP_WHITELIST,
                "No permission to change device idle whitelist");
        int resolvedUserId = handleIncomingUser(userId, name);
        if (reasonCode == REASON_DENIED) {
            return;
        }
        int appId = mHost.installedAppIdAsUser(packageName, resolvedUserId);
        if (appId < 0) {
            return;
        }
        long timeNow = mHost.uptimeMillis();
        synchronized (this) {
            long duration = Math.min(durationMs, mMaxTempDurationMs);
            mTempWhitelistAppIdEndTimes.put(appId, timeNow + duration);
        }
    }

    /** BinderService.addPowerSaveTempWhitelistAppForMms: returns the MMS duration. */
    long addPowerSaveTempWhitelistAppForMms(String packageName, int userId, int reasonCode) {
        addPowerSaveTempWhitelistApp(packageName, mMmsTempDurationMs, userId, reasonCode,
                "addPowerSaveTempWhitelistApp");
        return mMmsTempDurationMs;
    }

    /** BinderService.addPowerSaveTempWhitelistAppForSms: returns the SMS duration. */
    long addPowerSaveTempWhitelistAppForSms(String packageName, int userId, int reasonCode) {
        addPowerSaveTempWhitelistApp(packageName, mSmsTempDurationMs, userId, reasonCode,
                "addPowerSaveTempWhitelistApp");
        return mSmsTempDurationMs;
    }

    /** BinderService.whitelistAppTemporarily: at least 10 s, half the maximum duration. */
    long whitelistAppTemporarily(String packageName, int userId, int reasonCode) {
        long durationMs = Math.max(10_000L, mMaxTempDurationMs / 2);
        addPowerSaveTempWhitelistApp(packageName, durationMs, userId, reasonCode,
                "addPowerSaveTempWhitelistApp");
        return durationMs;
    }

    /**
     * UserController.handleIncomingUser(callingPid, callingUid, userId,
     * allowAll = false, ALLOW_NON_FULL, name, null), the mode
     * ActivityManagerService uses for requireFull = false.  Profiles do not
     * exist here, so the recents / across-profiles branches never allow
     * (isSameProfileGroup only matters for them); the shell
     * DISALLOW_DEBUGGING_FEATURES branch does not apply to app uids.
     */
    int handleIncomingUser(int userId, String name) {
        final int callingUid = mHost.callingUid();
        final int callingUserId = callingUid / PER_USER_RANGE;
        if (callingUserId == userId) {
            return userId;
        }
        int targetUserId = (userId == USER_CURRENT || userId == USER_CURRENT_OR_SELF)
                ? mHost.currentUserId() : userId;
        if (callingUid != ROOT_UID && callingUid != SYSTEM_UID) {
            final boolean allow;
            if (mHost.hasCallingOrSelfPermission(INTERACT_ACROSS_USERS_FULL)) {
                allow = true;
            } else {
                allow = mHost.hasCallingOrSelfPermission(INTERACT_ACROSS_USERS);
            }
            if (!allow) {
                if (userId == USER_CURRENT_OR_SELF) {
                    targetUserId = callingUserId;
                } else {
                    throw new SecurityException("Permission Denial: " + name
                            + " asks to run as user " + userId + " but is calling from uid "
                            + callingUid + "; this requires " + INTERACT_ACROSS_USERS_FULL
                            + " or " + INTERACT_ACROSS_USERS);
                }
            }
        }
        // ensureNotSpecialUser (allowAll == false)
        if (targetUserId < 0) {
            throw new IllegalArgumentException("Call does not support special user #" + targetUserId);
        }
        return targetUserId;
    }

    // ---------------------------------------------------------------- readers

    String[] getRemovedSystemPowerWhitelistApps() {
        return visible(snapshot(mRemovedFromSystemWhitelistApps.keySet()));
    }

    String[] getSystemPowerWhitelistExceptIdle() {
        return visible(snapshot(mPowerSaveWhitelistAppsExceptIdle.keySet()));
    }

    String[] getSystemPowerWhitelist() {
        return visible(snapshot(mPowerSaveWhitelistApps.keySet()));
    }

    String[] getUserPowerWhitelist() {
        return visible(snapshot(mPowerSaveWhitelistUserApps.keySet()));
    }

    String[] getFullPowerWhitelistExceptIdle() {
        List<String> all;
        synchronized (this) {
            all = new ArrayList<>(mPowerSaveWhitelistAppsExceptIdle.keySet());
            all.addAll(mPowerSaveWhitelistUserApps.keySet());
        }
        return visible(all);   // outside the lock, as AOSP filters after copying
    }

    String[] getFullPowerWhitelist() {
        List<String> all;
        synchronized (this) {
            all = new ArrayList<>(mPowerSaveWhitelistApps.keySet());
            all.addAll(mPowerSaveWhitelistUserApps.keySet());
        }
        return visible(all);
    }

    /** mPowerSaveWhitelistExceptIdleAppIdArray: system-except-idle plus user, sorted, unique. */
    synchronized int[] getAppIdWhitelistExceptIdle() {
        return buildAppIdArray(mPowerSaveWhitelistAppsExceptIdle, mPowerSaveWhitelistUserApps);
    }

    /** mPowerSaveWhitelistAllAppIdArray: system plus user. */
    synchronized int[] getAppIdWhitelist() {
        return buildAppIdArray(mPowerSaveWhitelistApps, mPowerSaveWhitelistUserApps);
    }

    /** mPowerSaveWhitelistUserAppIdArray. */
    synchronized int[] getAppIdUserWhitelist() {
        return buildAppIdArray(null, mPowerSaveWhitelistUserApps);
    }

    /** mTempWhitelistAppIdArray: entries whose end time has not passed. */
    int[] getAppIdTempWhitelist() {
        long timeNow = mHost.uptimeMillis();
        synchronized (this) {
            mTempWhitelistAppIdEndTimes.values().removeIf(end -> end <= timeNow);
            TreeSet<Integer> ids = new TreeSet<>(mTempWhitelistAppIdEndTimes.keySet());
            int[] out = new int[ids.size()];
            int i = 0;
            for (int id : ids) {
                out[i++] = id;
            }
            return out;
        }
    }

    /** BinderService.isPowerSaveWhitelistExceptIdleApp + ...Internal. */
    boolean isPowerSaveWhitelistExceptIdleApp(String name) {
        if (!mHost.visibleToCaller(name)) {
            return false;
        }
        synchronized (this) {
            return mPowerSaveWhitelistAppsExceptIdle.containsKey(name)
                    || mPowerSaveWhitelistUserApps.containsKey(name);
        }
    }

    /** BinderService.isPowerSaveWhitelistApp + ...Internal. */
    boolean isPowerSaveWhitelistApp(String name) {
        if (!mHost.visibleToCaller(name)) {
            return false;
        }
        synchronized (this) {
            return mPowerSaveWhitelistApps.containsKey(name)
                    || mPowerSaveWhitelistUserApps.containsKey(name);
        }
    }

    /** Counts for the adapter's creation log line. */
    synchronized String describe() {
        return "system=" + mPowerSaveWhitelistApps.size()
                + " systemExceptIdle=" + mPowerSaveWhitelistAppsExceptIdle.size()
                + " user=" + mPowerSaveWhitelistUserApps.size()
                + " removed=" + mRemovedFromSystemWhitelistApps.size();
    }

    // ---------------------------------------------------------------- helpers

    private synchronized List<String> snapshot(Collection<String> keys) {
        return new ArrayList<>(keys);
    }

    /** ArrayUtils.filter(apps, String[]::new, pkg -> !filterAppAccess(pkg, ...)). */
    private String[] visible(List<String> apps) {
        List<String> out = new ArrayList<>(apps.size());
        for (String pkg : apps) {
            if (mHost.visibleToCaller(pkg)) {
                out.add(pkg);
            }
        }
        return out.toArray(new String[0]);
    }

    /** DeviceIdleController.buildAppIdArray: union of the appIds, sorted ascending. */
    private static int[] buildAppIdArray(Map<String, Integer> systemApps,
            Map<String, Integer> userApps) {
        TreeSet<Integer> ids = new TreeSet<>();
        if (systemApps != null) {
            ids.addAll(systemApps.values());
        }
        ids.addAll(userApps.values());
        int[] out = new int[ids.size()];
        int i = 0;
        for (int id : ids) {
            out[i++] = id;
        }
        return out;
    }

    @Override
    public String toString() {
        return "DeviceIdleAllowlist{" + describe() + " temp="
                + Arrays.toString(getAppIdTempWhitelist()) + "}";
    }
}
