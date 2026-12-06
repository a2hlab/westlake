/*
 * NetworkStatsAdapter.java
 *
 * INetworkStatsService adapter for the "netstats" service
 * (Context.NETWORK_STATS_SERVICE).  AOSP serves it from NetworkStatsService in
 * system_server; here it is served in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("netstats").  AOSP 17
 * ActivityThread.handleBindApplication calls TrafficStats.init(appContext)
 * (ActivityThread.java:8219), which takes this binder from NetworkStatsManager
 * (ConnectivityFrameworkInitializerTiramisu.java:69-77, getServiceOrThrow).
 * While "netstats" was unrouted every process logged "TrafficStats not
 * initialized" and the first TrafficStats counter read threw
 * IllegalStateException (TrafficStats.getStatsService): clean.master,
 * fancyclean (getTotalRxBytes in Application.onCreate), discord
 * (getMobileRxBytes), sharechat (getUidRxBytes).  R-ADP-051.
 *
 * Behaviour is NetStatsLogic's (AOSP 17 NetworkStatsService for an app
 * caller, S7 Phase A: no OH counters bridged yet); this class is the binder
 * surface and the Android side of NetStatsLogic.Host.
 * Evidence and scope: system-services bridge specification 2.8.
 */
package adapter.netstats;

import android.app.ActivityThread;
import android.app.AppOpsManager;
import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.net.DataUsageRequest;
import android.net.INetworkStatsService;
import android.net.INetworkStatsSession;
import android.net.Network;
import android.net.NetworkStateSnapshot;
import android.net.NetworkStats;
import android.net.NetworkStatsHistory;
import android.net.NetworkTemplate;
import android.net.UnderlyingNetworkInfo;
// The connectivity module jar is jarjar'ed: these three AIDL types ship (and are
// named in the deployed INetworkStatsService signatures) under the module's
// prefix android.net.connectivity., not as android.net.netstats.*.
import android.net.connectivity.android.net.netstats.IUsageCallback;
import android.net.connectivity.android.net.netstats.StatsResult;
import android.net.connectivity.android.net.netstats.TrafficStatsRateLimitCacheConfig;
import android.net.netstats.provider.INetworkStatsProvider;
import android.net.netstats.provider.INetworkStatsProviderCallback;
import android.os.Binder;
import android.os.Parcel;
import android.os.Process;
import android.os.RemoteException;
import android.os.SystemClock;
import android.os.UserHandle;
import android.telephony.TelephonyManager;

import adapter.core.AdapterLog;

import java.util.Objects;

public final class NetworkStatsAdapter extends INetworkStatsService.Stub {

    private static final String TAG = "OH_NetStatsAdapter";

    private static volatile NetworkStatsAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static NetworkStatsAdapter getInstance() {
        if (sInstance == null) {
            synchronized (NetworkStatsAdapter.class) {
                if (sInstance == null) {
                    sInstance = new NetworkStatsAdapter();
                }
            }
        }
        return sInstance;
    }

    private final NetStatsLogic mLogic = new NetStatsLogic(new AndroidHost());

    // The sender of a real incoming binder transaction on a session object, for its duration; null otherwise.
    private static final ThreadLocal<Integer> sTransactionCaller = new ThreadLocal<>();

    private NetworkStatsAdapter() {
    }

    // ---- counters (TrafficStats) ----

    @Override
    public StatsResult getTotalStats() {
        return toResult(mLogic.totalStats());
    }

    @Override
    public StatsResult getUidStats(int uid) {
        return toResult(mLogic.uidStats(uid));
    }

    @Override
    public StatsResult getIfaceStats(String iface) {
        return toResult(mLogic.ifaceStats(iface));
    }

    @Override
    public String[] getMobileIfaces() {
        return mLogic.mobileIfaces();
    }

    @Override
    public TrafficStatsRateLimitCacheConfig getRateLimitCacheConfig() {
        return new TrafficStatsRateLimitCacheConfig.Builder()
                .setIsCacheEnabled(mLogic.rateLimitCacheEnabled())
                .setExpiryDurationMs(0)
                .setMaxEntries(0)
                .build();
    }

    @Override
    public void incrementOperationCount(int uid, int tag, int operationCount) {
        mLogic.incrementOperationCount(uid, tag, operationCount);
    }

    // ---- usage history (sessions, callbacks, snapshots) ----

    @Override
    public INetworkStatsSession openSession() {
        return openSessionInternal(null);
    }

    @Override
    public INetworkStatsSession openSessionForUsageStats(int flags, String callingPackage) {
        Objects.requireNonNull(callingPackage);   // a null package is an NPE, as in AOSP (#66 review)
        mLogic.enforcePackageNameMatchesUid(callingPackage);
        return openSessionInternal(callingPackage);
    }

    /**
     * NSS openSessionInternal's session over the empty collections Phase A has (see NetStatsLogic).  Every query is
     * NetStatsLogic's (AOSP's checks in AOSP's order, then the empty collection's answer); these bodies only build
     * the Android objects from it.
     */
    private INetworkStatsSession openSessionInternal(final String callingPackage) {
        final NetStatsLogic.Session s = mLogic.openSession(callingPackage);
        return new INetworkStatsSession.Stub() {
            // A real incoming transaction on this session (its Binder handed to another process): NSS's per-call
            // checks -- the tagged-history rule and the template location check, Binder.getCallingUid() at call
            // time -- see that transaction's sender.  Direct Java calls (asInterface returns this object in-process)
            // never pass here and keep the process as the caller.  The session's caller uid and access level stay
            // fixed at open, as NSS's mCallingUid / mAccessLevel.  No Android binder reaches another process in this
            // product yet (app_internal_binder_design_v3 3.4-3.5); this keeps the session right when one does.
            @Override
            public boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
                final Integer outer = sTransactionCaller.get();
                sTransactionCaller.set(Binder.getCallingUid());
                try {
                    return super.onTransact(code, data, reply, flags);
                } finally {
                    if (outer == null) {
                        sTransactionCaller.remove();
                    } else {
                        sTransactionCaller.set(outer);
                    }
                }
            }

            @Override
            public int[] getRelevantUids() {
                return mLogic.relevantUids(s);
            }

            @Override
            public NetworkStats getDeviceSummaryForNetwork(NetworkTemplate template, long start, long end) {
                return deviceEntry(mLogic.summaryForNetwork(s, hasWifiKeys(template), isMatchTest(template), start, end));
            }

            @Override
            public NetworkStats getSummaryForNetwork(NetworkTemplate template, long start, long end) {
                return deviceEntry(mLogic.summaryForNetwork(s, hasWifiKeys(template), isMatchTest(template), start, end));
            }

            @Override
            public NetworkStatsHistory getHistoryForNetwork(NetworkTemplate template, int fields) {
                return history(mLogic.historyForNetwork(s, hasWifiKeys(template), isMatchTest(template),
                        Long.MIN_VALUE, Long.MAX_VALUE), fields);
            }

            @Override
            public NetworkStatsHistory getHistoryIntervalForNetwork(NetworkTemplate template, int fields,
                    long start, long end) {
                return history(mLogic.historyForNetwork(s, hasWifiKeys(template), isMatchTest(template), start, end),
                        fields);
            }

            @Override
            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,
                    boolean includeTags) {
                return new NetworkStats(mLogic.summaryForAllUid(s, hasWifiKeys(template), isMatchTest(template),
                        start, end), 24);
            }

            @Override
            public NetworkStats getTaggedSummaryForAllUid(NetworkTemplate template, long start, long end) {
                return new NetworkStats(mLogic.summaryForAllUid(s, hasWifiKeys(template), isMatchTest(template),
                        start, end), 24);
            }

            @Override
            public NetworkStatsHistory getHistoryForUid(NetworkTemplate template, int uid, int set, int tag,
                    int fields) {
                return history(mLogic.historyForUid(s, hasWifiKeys(template), isMatchTest(template), uid, tag,
                        Long.MIN_VALUE, Long.MAX_VALUE, false), fields);
            }

            @Override
            public NetworkStatsHistory getHistoryIntervalForUid(NetworkTemplate template, int uid, int set,
                    int tag, int fields, long start, long end) {
                return history(mLogic.historyForUid(s, hasWifiKeys(template), isMatchTest(template), uid, tag,
                        start, end, true), fields);
            }

            @Override
            public void close() {
                // NSS drops its cached collections; this session holds none.
            }
        };
    }

    // NSS enforceTemplatePermissions' inputs; a null template is an NPE there too.
    private static boolean hasWifiKeys(NetworkTemplate template) {
        return !template.getWifiNetworkKeys().isEmpty();
    }

    private static boolean isMatchTest(NetworkTemplate template) {
        return template.getMatchRule() == NetworkTemplate.MATCH_TEST;
    }

    // NSC getHistory: a history with no buckets, AOSP's bucket duration and initial capacity.
    private static NetworkStatsHistory history(long[] bucketAndCapacity, int fields) {
        return new NetworkStatsHistory(bucketAndCapacity[0], (int) bucketAndCapacity[1], fields);
    }

    // NSS internalGetSummaryForNetwork: one all-device entry, totals of the empty XT history.
    private static NetworkStats deviceEntry(long elapsedRealtime) {
        NetworkStats stats = new NetworkStats(elapsedRealtime, 1);
        stats.insertEntry(new NetworkStats.Entry(NetworkStats.IFACE_ALL, NetworkStats.UID_ALL,
                NetworkStats.SET_ALL, NetworkStats.TAG_NONE, NetworkStats.METERED_ALL,
                NetworkStats.ROAMING_ALL, NetworkStats.DEFAULT_NETWORK_ALL, 0L, 0L, 0L, 0L, 0L));
        return stats;
    }

    @Override
    public NetworkStats getDataLayerSnapshotForUid(int uid) {
        if (mLogic.dataLayerSnapshotIsEmptyForOtherUid(uid)) {
            AdapterLog.w(TAG, "Snapshots only available for calling UID");
            return new NetworkStats(SystemClock.elapsedRealtime(), 0);
        }
        throw mLogic.noHistory("getDataLayerSnapshotForUid");
    }

    @Override
    public DataUsageRequest registerUsageCallback(String callingPackage, DataUsageRequest request,
            IUsageCallback callback) {
        Objects.requireNonNull(callingPackage, "calling package is null");
        Objects.requireNonNull(request, "DataUsageRequest is null");
        Objects.requireNonNull(request.template, "NetworkTemplate is null");
        Objects.requireNonNull(callback, "callback is null");
        mLogic.enforcePackageNameMatchesUid(callingPackage);
        throw mLogic.noHistory("registerUsageCallback");
    }

    @Override
    public void unregisterUsageRequest(DataUsageRequest request) {
        // Nothing can have been registered (registerUsageCallback throws);
        // AOSP's NetworkStatsObservers.unregister ignores an unknown request too.
        Objects.requireNonNull(request, "DataUsageRequest is null");
    }

    // ---- network stack / provider only: AOSP's SecurityException for an app ----

    @Override
    public NetworkStats getUidStatsForTransport(int transport) {
        mLogic.enforceNetworkStack();
        throw mLogic.noHistory("getUidStatsForTransport");
    }

    @Override
    public void notifyNetworkStatus(Network[] defaultNetworks, NetworkStateSnapshot[] snapshots,
            String activeIface, UnderlyingNetworkInfo[] underlyingNetworkInfos) {
        mLogic.enforceNetworkStack();
    }

    @Override
    public void forceUpdate() {
        mLogic.enforceNetworkStack();
    }

    @Override
    public INetworkStatsProviderCallback registerNetworkStatsProvider(String tag,
            INetworkStatsProvider provider) {
        mLogic.enforceAnyPermissionOf(NetStatsLogic.NETWORK_STATS_PROVIDER, NetStatsLogic.MAINLINE_NETWORK_STACK);
        throw mLogic.noHistory("registerNetworkStatsProvider");
    }

    @Override
    public void noteUidForeground(int uid, boolean uidForeground) {
        mLogic.enforceNetworkStack();
    }

    @Override
    public void advisePersistThreshold(long thresholdBytes) {
        mLogic.enforceNetworkStack();
    }

    @Override
    public void setStatsProviderWarningAndLimitAsync(String iface, long warning, long limit) {
        mLogic.enforceNetworkStack();
    }

    // ------------------------------------------------------------------

    private static StatsResult toResult(long[] v) {
        // [rxBytes, rxPackets, txBytes, txPackets] -- the order of StatsResult's fields
        return v == null ? null : new StatsResult(v[0], v[1], v[2], v[3]);
    }

    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        return at != null ? at.getSystemContext() : null;
    }

    // [PARTIAL] Platform limits these bindings inherit (not netstats code; R-ADP-109 perm-failclosed fixes the first two):
    // - Grant on verifier failure: Context.checkPermission reaches ActivityManagerAdapter.checkPermission (via
    //   checkPermissionForDevice on a PermissionManager cache miss), which answers GRANTED when
    //   AppOpsManagerAdapter.verifyOhPermission throws or returns neither granted nor denied.  hasPermission,
    //   enforcePermission and uidHasPermission then read NETWORK_STACK, READ_NETWORK_USAGE_HISTORY,
    //   UPDATE_DEVICE_STATS, ACCESS_FINE_LOCATION... as held, so an ordinary app's session can reach DEVICE (an
    //   empty device answer where AOSP throws SecurityException).  The app-op path fails closed instead
    //   (AppOpsManagerAdapter.gate: MODE_ERRORED, so noteOp throws).
    // - Coarse passes as fine: PermissionMapper maps ACCESS_FINE_LOCATION and ACCESS_COARSE_LOCATION both to
    //   ohos.permission.APPROXIMATELY_LOCATION, and AppOpsManagerAdapter.gate checks OP_FINE_LOCATION through the
    //   same mapping, so uidHasPermission and noteFineLocationAllowed test one OH grant, the approximate one.
    //   An app with only approximate location passes the Wi-Fi network-key check (NetStatsLogic
    //   .enforceTemplatePermissions); AOSP requires fine.  Phase A answers are empty, so no usage is disclosed yet.
    // - Usage Access: OP_GET_USAGE_STATS maps to PACKAGE_USAGE_STATS, which PermissionMapper has no OH name for;
    //   the synthesized ohos.permission.android.PACKAGE_USAGE_STATS is undefined on OH, and AccessTokenKit
    //   ::VerifyAccessToken denies an unknown permission, so noteUsageStatsOp is MODE_IGNORED (MODE_ERRORED, a
    //   SecurityException out of openSessionForUsageStats, if the verifier fails).  AOSP's Usage Access path to
    //   DEVICESUMMARY is never taken.  Nothing can enable it: AppOpsManagerAdapter.setMode / setUidMode are no-ops
    //   and no adapter handles android.settings.USAGE_ACCESS_SETTINGS.
    // The caller is this process.  An app reaches NetworkStatsService over binder, and the service sees the sending
    // process's euid (IPCThreadState: mCallingUid = tr.sender_euid), never the identity of an incoming call the app
    // thread happens to be serving (a ContentProvider or bound-service method).  Binder.getCallingUid() and
    // checkCallingOrSelfPermission() read that thread identity, so the bindings use the process's uid and pid.  The
    // one exception is a real transaction on a session object (see its onTransact): its sender is the caller.  The
    // service binder itself is only reached in-process (OHServiceManager hands out the local Stub; no Android
    // binder crosses processes in this product), so it has no such path.
    private static final class AndroidHost implements NetStatsLogic.Host {
        @Override
        public int callingUid() {
            Integer sender = sTransactionCaller.get();
            return sender != null ? sender : Process.myUid();
        }

        @Override
        public boolean hasPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkPermission(permission, Process.myPid(), Process.myUid())
                    == PackageManager.PERMISSION_GRANTED;
        }

        // NSS enforceCallingOrSelfPermission in system_server, as the app receives it: ContextImpl's "Neither user"
        // text for the sending process's uid.
        @Override
        public void enforcePermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException(message + ": requires " + permission
                        + " (no context to check against)");
            }
            int uid = Process.myUid();
            if (ctx.checkPermission(permission, Process.myPid(), uid) != PackageManager.PERMISSION_GRANTED) {
                throw new SecurityException((message != null ? (message + ": ") : "") + "Neither user " + uid
                        + " nor current process has " + permission + ".");
            }
        }

        @Override
        public int packageUid(String packageName, int userId) {
            Context ctx = context();
            if (packageName == null || ctx == null) {
                return -1;
            }
            try {
                return ctx.getPackageManager().getPackageUidAsUser(packageName, userId);
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.w(TAG, message);
        }

        @Override
        public boolean hasCarrierPrivileges(String packageName) {
            Context ctx = context();
            TelephonyManager tm = ctx == null ? null : ctx.getSystemService(TelephonyManager.class);
            try {
                return tm != null && tm.checkCarrierPrivilegesForPackageAnyPhone(packageName)
                        == TelephonyManager.CARRIER_PRIVILEGE_STATUS_HAS_ACCESS;
            } catch (SecurityException e) {
                // NSA makes this lookup as the system (identity cleared); the app process lacks
                // READ_PRIVILEGED_PHONE_STATE.  Refused here means no carrier privilege, as for any app
                // without a carrier-signed SIM.
                return false;
            }
        }

        @Override
        public String systemUserDeviceOwnerPackage() {
            DevicePolicyManager dpm = systemUserDevicePolicyManager();
            ComponentName owner = dpm == null ? null : dpm.getDeviceOwnerComponentOnCallingUser();
            return owner == null ? null : owner.getPackageName();
        }

        @Override
        public String systemUserProfileOwnerPackage() {
            DevicePolicyManager dpm = systemUserDevicePolicyManager();
            ComponentName owner = dpm == null ? null : dpm.getProfileOwner();
            return owner == null ? null : owner.getPackageName();
        }

        @Override
        public int noteUsageStatsOp(int uid, String packageName) {
            return appOps().noteOp(AppOpsManager.OPSTR_GET_USAGE_STATS, uid, packageName, null, null);
        }

        @Override
        public boolean uidHasPermission(String permission, int uid) {
            Context ctx = context();
            return ctx != null && ctx.checkPermission(permission, -1, uid) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public boolean noteFineLocationAllowed(int uid, String packageName) {
            // AppOpsService.noteOperation resolves the package first (AppOpsManager.resolvePackageName): a null
            // package names only the system and special uids; for an app uid (openSession() has no package) it
            // answers MODE_IGNORED.  The app-op adapter accepts any package ([PARTIAL] R-ADP-109), so the binding
            // gives AppOpsService's answer itself.
            if (AppOpsManager.resolvePackageName(uid, packageName) == null) {
                return false;
            }
            // AppOpsService.verifyAndGetBypass then refuses a package the uid does not own (MODE_ERRORED; noteOp throws,
            // LocationPermissionChecker answers false) -- e.g. a session handed to another uid still names its opener's
            // package.  The app-op adapter resolves a token without that check (R-ADP-109), so the binding makes it.
            if (packageName != null && packageUid(packageName, UserHandle.getUserId(uid)) != uid) {
                return false;
            }
            try {
                return appOps().noteOp(AppOpsManager.OPSTR_FINE_LOCATION, uid, packageName, null, null)
                        == AppOpsManager.MODE_ALLOWED;
            } catch (SecurityException e) {
                return false;
            }
        }

        // NSA's DevicePolicyManager is the system context's: user 0.  From a process of user 0 the calling user is
        // user 0; from another user the app process cannot read user 0's owners (cross-user), so it answers none.
        // [PARTIAL] this product has one Android user and its device policy adapter has no owner on any user.
        private static DevicePolicyManager systemUserDevicePolicyManager() {
            Context ctx = context();
            if (ctx == null || UserHandle.myUserId() != UserHandle.USER_SYSTEM) {
                return null;
            }
            return ctx.getSystemService(DevicePolicyManager.class);
        }

        // NetworkStatsAccess and LocationPermissionChecker hold an AppOpsManager unconditionally.
        private static AppOpsManager appOps() {
            Context ctx = context();
            if (ctx == null) {
                throw new IllegalStateException("netstats: no context for AppOpsManager");
            }
            return ctx.getSystemService(AppOpsManager.class);
        }
    }
}
