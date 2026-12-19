/*
 * NetStatsLogic.java
 *
 * The "netstats" service (INetworkStatsService) as AOSP 17 NetworkStatsService
 * answers an ordinary app caller, stage S7 Phase A: no OH traffic counters are
 * bridged yet.  No Android types: the platform side is Host, so the host test
 * drives every branch (tool/tests/host_netstats_test.py).
 *
 * Source: packages/modules/Connectivity, android-17.0.0_r1:
 *   service-t/src/com/android/server/net/NetworkStatsService.java (NSS)
 *   framework-t/src/android/net/TrafficStats.java (TS)
 *   staticlibs/framework/com/android/net/module/util/PermissionUtils.java (PU)
 *   framework-t/src/android/net/NetworkStatsAccess.java (NSA)
 *   framework-t/src/android/net/NetworkStatsCollection.java (NSC)
 *
 * Counters (getTotalStats / getUidStats / getIfaceStats): null.  That is NSS's
 * own answer when the kernel stat is unavailable (getStatsResultFromEntryOrNull,
 * NSS:2211-2260), and TrafficStats turns it into UNSUPPORTED (-1)
 * (getEntryValueForType) -- the documented "this device cannot report it"
 * value.  No byte count is ever invented.  This is a DEGRADED state -- the
 * branch AOSP takes when the kernel counters are unavailable, not what a
 * normal device shows; Phase B (real counters from OH NetStats) is the fix.
 * getMobileIfaces: empty -- NSS's mMobileIfaces before any mobile network has
 * been seen; getMobileRxBytes and friends then sum nothing (TS:853).
 * Sessions (openSession / openSessionForUsageStats): the same degraded branch.
 * With the kernel stats unavailable NSS's recorders never record anything, so
 * a session reads empty collections: no relevant uids, empty summaries and
 * histories.  The session keeps every check AOSP makes on the way: the access
 * level (NetworkStatsAccess.checkAccessLevel), the uid filter
 * (NetworkStatsCollection.getHistory, NSC), the fine-location check for
 * templates with Wi-Fi network keys, and the tagged-history uid check.  So an
 * ordinary app querying the whole device still gets AOSP's SecurityException,
 * and its own-uid queries get no usage instead of an invented one.
 * Usage callbacks and the own-uid data-layer snapshot still fail visibly with
 * UnsupportedOperationException.  Network-stack-only methods throw AOSP's
 * SecurityException (PU:81, :104-110).
 * Each Phase A limit is logged once per process ([PARTIAL]).
 * [PARTIAL] The Host's permission and app-op answers come from the platform adapters, whose limits this logic
 * inherits (see NetworkStatsAdapter.AndroidHost; the first two are R-ADP-109): ActivityManagerAdapter.checkPermission grants when the OH
 * access-token verifier fails (a session can then reach LEVEL_DEVICE); PermissionMapper maps fine and coarse
 * location to the one OH APPROXIMATELY_LOCATION grant (enforceTemplatePermissions accepts coarse-only); the
 * PACKAGE_USAGE_STATS app op has no OH permission (Usage Access never gives LEVEL_DEVICESUMMARY).
 */
package adapter.netstats;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

public final class NetStatsLogic {

    /** The platform: caller identity, permissions, package uids, the log. */
    public interface Host {
        /**
         * The caller as NSS sees it: the app process's uid (binder sender_euid), not a thread's incoming identity; inside
         * a real incoming transaction on a session object, that transaction's sender (NSS's per-call
         * Binder.getCallingUid()).
         */
        int callingUid();
        /** NSS checkCallingOrSelfPermission for that caller: the process holds the permission. */
        boolean hasPermission(String permission);
        /** NSS enforceCallingOrSelfPermission(permission, message) for that caller: AOSP's own SecurityException. */
        void enforcePermission(String permission, String message);
        /** The uid that owns packageName in user userId, or -1 when it is not installed there. */
        int packageUid(String packageName, int userId);
        void logPartial(String message);
        /**
         * TelephonyManager.checkCarrierPrivilegesForPackageAnyPhone(pkg) == CARRIER_PRIVILEGE_STATUS_HAS_ACCESS, as
         * NSA asks it: with the caller's identity cleared, i.e. as the system.  An app process cannot make that
         * privileged lookup itself; a refusal is an answer of "no carrier privilege", never an exception.
         */
        boolean hasCarrierPrivileges(String packageName);
        /**
         * The device owner's package as NSA's DevicePolicyManager sees it: the system context with the caller's
         * identity cleared, i.e. user 0 (isDeviceOwnerApp -> getDeviceOwnerComponent(callingUserOnly)); null if none.
         */
        String systemUserDeviceOwnerPackage();
        /** The same for the profile owner: isProfileOwnerApp -> getProfileOwnerAsUser(myUserId() = 0); null if none. */
        String systemUserProfileOwnerPackage();
        /** AppOpsManager.noteOp(OPSTR_GET_USAGE_STATS, uid, pkg, null, null): the mode; MODE_ERRORED throws, as noteOp does. */
        int noteUsageStatsOp(int uid, String packageName);
        /** Context.checkPermission(permission, -1, uid) == PERMISSION_GRANTED */
        boolean uidHasPermission(String permission, int uid);
        /** AppOpsManager.noteOp(OPSTR_FINE_LOCATION, uid, pkg, null, null) == MODE_ALLOWED; a SecurityException is false. */
        boolean noteFineLocationAllowed(int uid, String packageName);
    }

    public static final String NETWORK_STACK = "android.permission.NETWORK_STACK";
    public static final String MAINLINE_NETWORK_STACK = "android.permission.MAINLINE_NETWORK_STACK";
    public static final String UPDATE_DEVICE_STATS = "android.permission.UPDATE_DEVICE_STATS";
    public static final String NETWORK_STATS_PROVIDER = "android.permission.NETWORK_STATS_PROVIDER";
    public static final String READ_NETWORK_USAGE_HISTORY = "android.permission.READ_NETWORK_USAGE_HISTORY";
    public static final String PACKAGE_USAGE_STATS = "android.permission.PACKAGE_USAGE_STATS";
    public static final String ACCESS_FINE_LOCATION = "android.permission.ACCESS_FINE_LOCATION";
    public static final int SYSTEM_UID = 1000;
    public static final int TAG_NONE = 0;   // NetworkStats.TAG_NONE
    public static final int UID_ALL = -1;   // NetworkStats.UID_ALL
    public static final int UID_REMOVED = -4;   // TrafficStats.UID_REMOVED
    public static final int UID_TETHERING = -5;   // TrafficStats.UID_TETHERING
    public static final int PER_USER_RANGE = 100000;   // UserHandle.PER_USER_RANGE
    // AppOpsManager modes
    public static final int MODE_ALLOWED = 0;
    public static final int MODE_DEFAULT = 3;
    // NetworkStatsAccess.Level
    public static final int LEVEL_DEFAULT = 0;
    public static final int LEVEL_USER = 1;
    public static final int LEVEL_DEVICESUMMARY = 2;
    public static final int LEVEL_DEVICE = 3;
    // NSS DefaultNetworkStatsSettings: getXtConfig / getUidConfig (and getUidTagConfig) bucket durations
    public static final long XT_BUCKET_MILLIS = 60 * 60 * 1000L;
    public static final long UID_BUCKET_MILLIS = 2 * 60 * 60 * 1000L;
    private static final long DAY_MILLIS = 24 * 60 * 60 * 1000L;

    private final Host host;
    private final Set<String> said = new HashSet<>();
    // NSS mUidOperations (uid, tag) -> count; kept as AOSP keeps it, read by nobody yet
    private final Map<Long, Long> operations = new HashMap<>();

    public NetStatsLogic(Host host) {
        this.host = host;
    }

    private void partialOnce(String key, String message) {
        synchronized (said) {
            if (!said.add(key)) return;
        }
        host.logPartial("[PARTIAL] netstats S7 Phase A - " + message);
    }

    private void countersUnavailable() {
        partialOnce("counters", "traffic counters are not bridged from OH yet: TrafficStats reports "
                + "UNSUPPORTED (-1), NetworkStatsService's answer when the kernel stat is unavailable");
    }

    /** getTotalStats: null (NSS:2255-2258 with no native entry). */
    public long[] totalStats() {
        countersUnavailable();
        return null;
    }

    /** getUidStats: another app's uid is null for privacy (NSS:2212-2215); our own, unavailable. */
    public long[] uidStats(int uid) {
        int caller = host.callingUid();
        if (caller != SYSTEM_UID && caller != uid) return null;
        countersUnavailable();
        return null;
    }

    /** getIfaceStats: Objects.requireNonNull(iface) (NSS:2236), then unavailable. */
    public long[] ifaceStats(String iface) {
        Objects.requireNonNull(iface);
        countersUnavailable();
        return null;
    }

    /** getMobileIfaces: mMobileIfaces before any mobile network was seen (NSS:2025). */
    public String[] mobileIfaces() {
        partialOnce("mobile-ifaces", "mobile interfaces are not tracked: none reported, "
                + "so the TrafficStats mobile counters sum to 0");
        return new String[0];
    }

    /** getRateLimitCacheConfig.isCacheEnabled: the client cache needs a live counter source. */
    public boolean rateLimitCacheEnabled() {
        return false;
    }

    /** incrementOperationCount, NSS:2030-2048. */
    public void incrementOperationCount(int uid, int tag, int operationCount) {
        if (host.callingUid() != uid) {
            host.enforcePermission(UPDATE_DEVICE_STATS, "NetworkStats");
        }
        if (operationCount < 0) {
            throw new IllegalArgumentException("operation count can only be incremented");
        }
        if (tag == TAG_NONE) {
            throw new IllegalArgumentException("operation count must have specific tag");
        }
        synchronized (operations) {
            operations.merge(key(uid, tag), (long) operationCount, Long::sum);
            operations.merge(key(uid, TAG_NONE), (long) operationCount, Long::sum);
        }
    }

    public long operationCount(int uid, int tag) {
        synchronized (operations) {
            return operations.getOrDefault(key(uid, tag), 0L);
        }
    }

    /** getDataLayerSnapshotForUid: another uid gets an empty snapshot (NSS:1956-1958). */
    public boolean dataLayerSnapshotIsEmptyForOtherUid(int uid) {
        return host.callingUid() != uid;
    }

    /** PermissionUtils.enforceAnyPermissionOf (PU:78-84). */
    public void enforceAnyPermissionOf(String... permissions) {
        for (String p : permissions) {
            if (host.hasPermission(p)) return;
        }
        throw new SecurityException("Requires one of the following permissions: "
                + String.join(", ", permissions) + ".");
    }

    /** PermissionUtils.enforceNetworkStackPermission (PU:92-110): NETWORK_STACK or MAINLINE_NETWORK_STACK. */
    public void enforceNetworkStack() {
        enforceAnyPermissionOf(NETWORK_STACK, MAINLINE_NETWORK_STACK);
    }

    /**
     * PermissionUtils.enforcePackageNameMatchesUid (PU:203-209): openSessionForUsageStats, registerUsageCallback.
     * The package is resolved in the calling uid's user (getAppUid with createContextAsUser).
     */
    public void enforcePackageNameMatchesUid(String packageName) {
        int caller = host.callingUid();
        if (host.packageUid(packageName, caller / PER_USER_RANGE) != caller) {
            throw new SecurityException(packageName + " does not belong to uid " + caller);
        }
    }

    // ---- sessions over empty collections ----

    /** A session is opened: say once that it reads empty collections. */
    public void sessionOpened() {
        partialOnce("sessions", "no network usage history is recorded (the counters are unavailable), so "
                + "sessions read empty collections: no relevant uids, empty summaries and histories");
    }

    /** NetworkStatsAccess.checkAccessLevel (NSA:112-167), evaluated when a session is opened (NSS:1686). */
    public int accessLevel(String callingPackage) {
        int uid = host.callingUid();
        if (uid % PER_USER_RANGE == SYSTEM_UID) {
            return LEVEL_DEVICE;
        }
        boolean hasCarrierPrivileges = host.hasCarrierPrivileges(callingPackage);
        // DevicePolicyManager.isDeviceOwnerApp(null) is false; otherwise the owner's package must equal the caller's
        String deviceOwner = host.systemUserDeviceOwnerPackage();
        boolean isDeviceOwner = callingPackage != null && callingPackage.equals(deviceOwner);
        boolean isNetworkStack = host.hasPermission(NETWORK_STACK) || host.hasPermission(MAINLINE_NETWORK_STACK);
        if (hasCarrierPrivileges || isDeviceOwner || isNetworkStack) {
            return LEVEL_DEVICE;
        }
        if (hasAppOpsPermission(uid, callingPackage) || host.hasPermission(READ_NETWORK_USAGE_HISTORY)) {
            return LEVEL_DEVICESUMMARY;
        }
        // NSA asks with the system context: the profile owner of user 0, compared by package name only, so a
        // profile owner of a work profile (user 10) is not USER here
        String profileOwner = host.systemUserProfileOwnerPackage();
        if (profileOwner != null && profileOwner.equals(callingPackage)) {
            return LEVEL_USER;
        }
        return LEVEL_DEFAULT;
    }

    /** NetworkStatsAccess.hasAppOpsPermission (NSA:201-219). */
    private boolean hasAppOpsPermission(int uid, String callingPackage) {
        if (callingPackage == null) {
            return false;
        }
        int mode = host.noteUsageStatsOp(uid, callingPackage);
        if (mode == MODE_DEFAULT) {
            return host.hasPermission(PACKAGE_USAGE_STATS);
        }
        return mode == MODE_ALLOWED;
    }

    /** NetworkStatsAccess.isAccessibleToUser (NSA:173-199); UserHandle.getUserId is uid / PER_USER_RANGE. */
    public static boolean isAccessibleToUser(int uid, int callerUid, int accessLevel) {
        int userId = uid / PER_USER_RANGE;
        int callerUserId = callerUid / PER_USER_RANGE;
        switch (accessLevel) {
            case LEVEL_DEVICE:
                return true;
            case LEVEL_DEVICESUMMARY:
                return uid == SYSTEM_UID || uid == UID_REMOVED || uid == UID_TETHERING || uid == UID_ALL
                        || userId == callerUserId;
            case LEVEL_USER:
                return uid == SYSTEM_UID || uid == UID_REMOVED || uid == UID_TETHERING
                        || userId == callerUserId;
            case LEVEL_DEFAULT:
            default:
                return uid == callerUid;
        }
    }

    /** NetworkStatsCollection.getHistory's uid check (NSC:258-261); the network queries pass UID_ALL. */
    public void checkHistoryAccess(int uid, int callerUid, int accessLevel) {
        if (!isAccessibleToUser(uid, callerUid, accessLevel)) {
            throw new SecurityException("Network stats history of uid " + uid
                    + " is forbidden for caller " + callerUid);
        }
    }

    /** getHistoryIntervalForUid: tagged history of another uid (NSS:1840-1849). */
    public void checkTaggedHistoryUid(int uid, int tag, String callingPackage) {
        if (tag != TAG_NONE && uid != host.callingUid()) {
            throw new SecurityException("Calling package " + callingPackage
                    + " cannot access tag information from a different uid");
        }
    }

    /**
     * NSS enforceTemplatePermissions (NSS:1860-1880): Wi-Fi network keys reveal location, so they need
     * LocationPermissionChecker.checkCallersLocationPermission with coarseForTargetSdkLessThanQ false:
     * ACCESS_FINE_LOCATION held by the uid, then the FINE_LOCATION app op noted as allowed.
     */
    public void enforceTemplatePermissions(boolean hasWifiNetworkKeys, boolean isMatchTest, String callingPackage) {
        if (!hasWifiNetworkKeys || isMatchTest) {
            return;
        }
        int uid = host.callingUid();
        boolean canAccessFineLocation = host.uidHasPermission(ACCESS_FINE_LOCATION, uid)
                && host.noteFineLocationAllowed(uid, callingPackage);
        if (!canAccessFineLocation) {
            throw new SecurityException("Access fine location is required when querying"
                    + " with wifi network keys, make sure the app has the necessary"
                    + "permissions and the location toggle is on.");
        }
    }

    /** NetworkStatsCollection.getHistory's initial bucket count (NSC:265-267). */
    public static int historyCapacity(long bucketMillis, long start, long end) {
        long estimate = (end - start) / bucketMillis;
        long max = (180 * DAY_MILLIS) / bucketMillis;
        return (int) (estimate < 0 ? 0 : Math.min(estimate, max));
    }

    /** One opened session: the caller and its access level, fixed when the session is opened, as in NSS. */
    public static final class Session {
        public final int callingUid;
        public final String callingPackage;
        public final int accessLevel;

        Session(int callingUid, String callingPackage, int accessLevel) {
            this.callingUid = callingUid;
            this.callingPackage = callingPackage;
            this.accessLevel = accessLevel;
        }
    }

    /** NSS openSessionInternal: no poll (nothing to poll), then the session's caller and access level (NSS:1683-1687). */
    public Session openSession(String callingPackage) {
        sessionOpened();
        int uid = host.callingUid();
        return new Session(uid, callingPackage, accessLevel(callingPackage));
    }

    // Each session query below makes NSS's checks in NSS's order, then returns what the empty collection answers;
    // the adapter only turns that into the Android object.

    /** getRelevantUids: the empty collection has no uid (NSC getRelevantUids). */
    public int[] relevantUids(Session s) {
        return new int[0];
    }

    /**
     * getSummaryForNetwork / getDeviceSummaryForNetwork (internalGetSummaryForNetwork): the template check, then the
     * XT history read with UID_ALL (its uid check).  Returns the elapsedRealtime (end - start) of the one all-zero
     * IFACE_ALL / UID_ALL entry.
     */
    public long summaryForNetwork(Session s, boolean hasWifiNetworkKeys, boolean isMatchTest, long start, long end) {
        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);
        checkHistoryAccess(UID_ALL, s.callingUid, s.accessLevel);
        return end - start;
    }

    /** getHistoryForNetwork / getHistoryIntervalForNetwork: same checks; {bucket, initial capacity} of an empty XT history. */
    public long[] historyForNetwork(Session s, boolean hasWifiNetworkKeys, boolean isMatchTest, long start, long end) {
        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);
        checkHistoryAccess(UID_ALL, s.callingUid, s.accessLevel);
        return new long[] {XT_BUCKET_MILLIS, historyCapacity(XT_BUCKET_MILLIS, start, end)};
    }

    /**
     * getSummaryForAllUid / getTaggedSummaryForAllUid: the template check; NSC getSummary filters by uid instead of
     * throwing, so the empty collection answers an empty NetworkStats.  Returns its elapsedRealtime (end - start).
     */
    public long summaryForAllUid(Session s, boolean hasWifiNetworkKeys, boolean isMatchTest, long start, long end) {
        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);
        return end - start;
    }

    /**
     * getHistoryForUid (interval false: the whole range, no tag rule) / getHistoryIntervalForUid (interval true: a
     * tagged history of another uid is refused before the uid check).  {bucket, initial capacity} of an empty UID history.
     */
    public long[] historyForUid(Session s, boolean hasWifiNetworkKeys, boolean isMatchTest, int uid, int tag,
            long start, long end, boolean interval) {
        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);
        if (interval) {
            checkTaggedHistoryUid(uid, tag, s.callingPackage);
        }
        checkHistoryAccess(uid, s.callingUid, s.accessLevel);
        return new long[] {UID_BUCKET_MILLIS, historyCapacity(UID_BUCKET_MILLIS, start, end)};
    }

    /** A method whose answer needs recorded usage history that Phase A does not have. */
    public UnsupportedOperationException noHistory(String method) {
        partialOnce("history:" + method, method + " needs recorded network usage history, which is "
                + "not collected yet - UnsupportedOperationException instead of zero usage");
        return new UnsupportedOperationException("netstats: " + method
                + " is not available: network usage history is not collected on this platform yet");
    }

    private static long key(int uid, int tag) {
        return ((long) uid << 32) | (tag & 0xffffffffL);
    }
}
