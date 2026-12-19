#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of the netstats service (adapter.netstats.NetworkStatsAdapter over NetStatsLogic), S7 Phase A,
R-ADP-051 / R-ADP-102.

The gate is behavioural.  The REAL, unmodified NetworkStatsAdapter.java and NetStatsLogic.java are compiled together
against minimal stubs of the Android platform classes the adapter imports (written by this test into a temp dir), and
every INetworkStatsService and INetworkStatsSession method is driven through the adapter itself.  Nothing is faked at
the adapter's own Host (callingUid / permission checks / package lookup): the fakes sit at the true platform boundary,
the framework services AndroidHost calls -- Binder's calling identity, the app Context (ContextImpl's permission checks
and enforce text over a per-uid grant table, PackageManager over a per-user package table), AppOpsManager.noteOp (modes
per op and uid; MODE_ERRORED throws as the real noteOp does), DevicePolicyManager's owners, TelephonyManager's carrier
privilege lookup (a status, or the SecurityException of a refused lookup), ActivityThread's application / system
context, SystemClock, and AdapterLog.  The caller is the process (Process.myUid / myPid): AOSP's service sees the
sending process's euid, never the identity of an incoming call the app thread is serving, so a scenario serves app Q's
call (Binder.getCallingUid() = Q) and the app's own queries must still answer for the app.

Stubs:
- INetworkStatsService / INetworkStatsSession (with their abstract Stub) are GENERATED from AOSP 17's AIDL
  (packages/modules/Connectivity/framework-t/src/android/net/*.aidl), so the abstract method set is AOSP's and the
  adapter's @Override pins every signature; the jarjar'd module types (android.net.connectivity.android.net.netstats.*)
  are mapped as the deployed jar names them.
- NetworkStats / NetworkStats.Entry / NetworkStatsHistory record their constructor arguments and inserted entries; the
  constants they and the other stubs carry are AOSP 17's values, pinned below against the AOSP tree.

What is asserted (AOSP 17 NetworkStatsService for an app caller, packages/modules/Connectivity, android-17.0.0_r1):
counters null (TrafficStats UNSUPPORTED), another uid's counters null, getIfaceStats(null) NPE, no mobile ifaces,
rate-limit cache off, incrementOperationCount's checks with ContextImpl's enforce text, PermissionUtils' texts for the
network-stack / provider methods, registerUsageCallback / unregisterUsageRequest / getDataLayerSnapshotForUid,
openSessionForUsageStats' package check in the caller's user, the session's access level for every
NetworkStatsAccess.checkAccessLevel path (observed only through which queries a session may make), every session
query (AOSP's checks in AOSP's order and the empty collection's answer: elapsedRealtime, initial size, bucket duration,
capacity, fields, the all-device entry), and each [PARTIAL] line logged once.  The NetStatsLogic-level tests stay (the
level table, isAccessibleToUser per level, bucket estimate, operation counting).  The OHServiceManager route and the
AOSP pins (NetworkStatsService, NetworkStatsAccess, NetworkStatsCollection, LocationPermissionChecker, PermissionUtils,
UserHandle, the stub constants and platform texts, both AIDL method sets) are checked as well.  There is no source
audit of the adapter: a change that alters no behaviour is not a failure, one that does is.

A run passes only with rc 0, exactly one `passed=N failed=0` line and no FAIL line.  --selftest-mutations applies
MUTATIONS one at a time to a copy of the sources (one compile per mutant, in parallel) and classifies each: KILLED (it
compiled, the JVM completed normally and a behavioural assertion failed), NOCOMPILE (javac refused it; not a kill),
SURVIVED, ERROR (crash / missing or inconsistent summary; never a kill); every mutant must be KILLED.  The route is
checked by compiling the real OHServiceManager.java (against IServiceManager generated from AOSP's AIDL) and calling
every Java lookup Android makes for "netstats" -- getService2 / checkService2 (AOSP ServiceManager.rawGetService /
checkService), getService, checkService, checkServiceAccess -- through the real getAdapterBinder; each must give the
NetworkStatsAdapter instance.
JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21, else PATH.  AOSP: $AOSP_ROOT (default ~/aosp), also
~/aosp and ~/aosp.
Run: python3 tool/tests/host_netstats_test.py [--selftest-mutations]
"""
import concurrent.futures
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/netstats/java/NetStatsLogic.java'
ADAPTER = 'src/framework/app-bridge/netstats/java/NetworkStatsAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
FAST = ['-XX:TieredStopAtLevel=1', '-XX:+UseSerialGC']


def aosp_root():
    for p in (Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp')), Path.home() / 'aosp',
              Path('~/aosp')):
        if (p / NSS).is_file():
            return p
    return None


def jdk_bin(aosp):
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    arch = 'darwin-arm64' if sys.platform == 'darwin' else 'linux-x86'
    if aosp and (aosp / 'prebuilts/jdk/jdk21' / arch / 'bin/javac').exists():
        return aosp / 'prebuilts/jdk/jdk21' / arch / 'bin'
    return Path(shutil.which('javac')).parent


# NetStatsLogic against a fake Host: the level table, isAccessibleToUser, bucket estimate, operation counting.
# Its main also runs the adapter test below.
LOGIC_TEST = r'''
package adapter.netstats;

import java.util.*;

public class NetStatsHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) {
        n++;
        if (!ok) fails++;
        if (!ok) System.out.println("FAIL  " + what);
    }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.deepEquals(got, want);
        check(ok, what + (ok ? "" : "  got=" + (got instanceof String[] ? Arrays.toString((String[]) got) : got) + " want=" + want));
    }
    interface Body { void run() throws Exception; }
    static String thrown(Body b) {
        try { b.run(); return "none"; } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }

    static class Fake implements NetStatsLogic.Host {
        int uid = 10123;
        Set<String> perms = new HashSet<>();
        Map<String, Integer> pkgs = new HashMap<>();
        List<String> log = new ArrayList<>();
        public int callingUid() { return uid; }
        public boolean hasPermission(String p) { return perms.contains(p); }
        public void enforcePermission(String p, String m) {
            if (!perms.contains(p)) throw new SecurityException(m + ": Neither user " + uid + " nor current process has " + p + ".");
        }
        // pkgs: "name" is installed in user 0, "name@10" in user 10
        public int packageUid(String p, int user) { Integer u = pkgs.get(user == 0 ? p : p + "@" + user); return u == null ? -1 : u; }
        public void logPartial(String m) { log.add(m); }
        boolean carrier, fineOp = true;
        String deviceOwner, profileOwner;   // the system user's owners, by package
        int usageMode = 3;   // MODE_DEFAULT
        Set<String> uidPerms = new HashSet<>();
        List<String> calls = new ArrayList<>();
        public boolean hasCarrierPrivileges(String p) { calls.add("carrier:" + p); return carrier; }
        public String systemUserDeviceOwnerPackage() { calls.add("do"); return deviceOwner; }
        public String systemUserProfileOwnerPackage() { calls.add("po"); return profileOwner; }
        public int noteUsageStatsOp(int u, String p) {
            calls.add("op:" + u + ":" + p);
            if (usageMode == 2) throw new SecurityException("uid " + u + " does not have android:get_usage_stats.");
            return usageMode;
        }
        public boolean uidHasPermission(String p, int u) { calls.add("uidperm:" + p + ":" + u); return uidPerms.contains(p); }
        public boolean noteFineLocationAllowed(int u, String p) { calls.add("fine:" + u + ":" + p); return fineOp; }
        int count(String needle) { int c = 0; for (String l : log) if (l.contains(needle)) c++; return c; }
    }

    static void logic() {
        Fake h = new Fake();
        NetStatsLogic l = new NetStatsLogic(h);
        // counters: null -> TrafficStats UNSUPPORTED; said once
        eq(l.totalStats(), null, "getTotalStats: null (kernel stat unavailable)");
        eq(l.uidStats(10123), null, "getUidStats(own uid): null");
        eq(l.ifaceStats("wlan0"), null, "getIfaceStats(wlan0): null");
        l.totalStats(); l.uidStats(10123);
        eq(h.count("traffic counters are not bridged"), 1, "counters [PARTIAL] said once");
        check(h.log.get(0).startsWith("[PARTIAL] netstats S7 Phase A - "), "partial line prefix");
        Fake h2 = new Fake();
        NetStatsLogic l2 = new NetStatsLogic(h2);
        eq(l2.uidStats(10999), null, "getUidStats(another uid): null for privacy");
        eq(h2.count("traffic counters"), 0, "another uid: privacy answer, no counters line");
        h2.uid = 1000;
        l2.uidStats(10999);
        eq(h2.count("traffic counters"), 1, "system uid asking for another uid reaches the counters");
        eq(thrown(() -> l.ifaceStats(null)), "NullPointerException: null", "getIfaceStats(null): NPE");
        // mobile ifaces, cache
        eq(l.mobileIfaces(), new String[0], "getMobileIfaces: none");
        l.mobileIfaces();
        eq(h.count("mobile interfaces are not tracked"), 1, "mobile ifaces [PARTIAL] said once");
        eq(l.rateLimitCacheEnabled(), false, "rate-limit cache off");
        // incrementOperationCount
        l.incrementOperationCount(10123, 5, 3);
        l.incrementOperationCount(10123, 5, 2);
        l.incrementOperationCount(10123, 7, 1);
        eq(l.operationCount(10123, 5), 5L, "operations (uid, tag 5) accumulate");
        eq(l.operationCount(10123, 0), 6L, "operations (uid, TAG_NONE) total");
        eq(thrown(() -> l.incrementOperationCount(10123, 5, -1)), "IllegalArgumentException: operation count can only be incremented", "negative count");
        eq(thrown(() -> l.incrementOperationCount(10123, 0, 1)), "IllegalArgumentException: operation count must have specific tag", "TAG_NONE");
        eq(thrown(() -> l.incrementOperationCount(10999, 5, 1)),
           "SecurityException: NetworkStats: Neither user 10123 nor current process has android.permission.UPDATE_DEVICE_STATS.",
           "another uid without UPDATE_DEVICE_STATS");
        h.perms.add(NetStatsLogic.UPDATE_DEVICE_STATS);
        l.incrementOperationCount(10999, 5, 4);
        eq(l.operationCount(10999, 5), 4L, "another uid with UPDATE_DEVICE_STATS counted");
        h.perms.clear();
        // network stack / provider permissions
        eq(thrown(l::enforceNetworkStack),
           "SecurityException: Requires one of the following permissions: android.permission.NETWORK_STACK, android.permission.MAINLINE_NETWORK_STACK.",
           "network stack check: AOSP text");
        h.perms.add(NetStatsLogic.MAINLINE_NETWORK_STACK);
        eq(thrown(l::enforceNetworkStack), "none", "MAINLINE_NETWORK_STACK passes");
        h.perms.clear(); h.perms.add(NetStatsLogic.NETWORK_STACK);
        eq(thrown(l::enforceNetworkStack), "none", "NETWORK_STACK passes");
        h.perms.clear();
        eq(thrown(() -> l.enforceAnyPermissionOf(NetStatsLogic.NETWORK_STATS_PROVIDER, NetStatsLogic.MAINLINE_NETWORK_STACK)),
           "SecurityException: Requires one of the following permissions: android.permission.NETWORK_STATS_PROVIDER, android.permission.MAINLINE_NETWORK_STACK.",
           "provider check: AOSP text");
        // package / uid
        h.pkgs.put("com.example.app", 10123);
        h.pkgs.put("com.other", 10200);
        eq(thrown(() -> l.enforcePackageNameMatchesUid("com.example.app")), "none", "own package matches");
        eq(thrown(() -> l.enforcePackageNameMatchesUid("com.other")), "SecurityException: com.other does not belong to uid 10123", "foreign package");
        eq(thrown(() -> l.enforcePackageNameMatchesUid("not.installed")), "SecurityException: not.installed does not belong to uid 10123", "unknown package");
        // snapshot, history
        eq(l.dataLayerSnapshotIsEmptyForOtherUid(10999), true, "snapshot of another uid: empty");
        eq(l.dataLayerSnapshotIsEmptyForOtherUid(10123), false, "snapshot of own uid: not the empty branch");
        UnsupportedOperationException u = l.noHistory("openSession");
        l.noHistory("openSession");
        l.noHistory("registerUsageCallback");
        check(u.getMessage().contains("openSession is not available: network usage history is not collected"), "noHistory message");
        eq(h.count("openSession needs recorded network usage history"), 1, "history [PARTIAL] once per method");
        eq(h.count("registerUsageCallback needs recorded"), 1, "history [PARTIAL] per method");

        sessions();
    }

    public static void main(String[] args) {
        try {
            logic();
        } catch (Throwable t) {
            check(false, "logic tests threw " + t);
        }
        try {
            NetStatsAdapterHostTest.run();
        } catch (Throwable t) {
            check(false, "adapter tests threw " + t + " at " + (t.getStackTrace().length > 0 ? t.getStackTrace()[0] : "?"));
        }
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }

    static void sessions() {
        Fake h = new Fake();
        NetStatsLogic l = new NetStatsLogic(h);
        int D = NetStatsLogic.LEVEL_DEFAULT, U = NetStatsLogic.LEVEL_USER,
            S = NetStatsLogic.LEVEL_DEVICESUMMARY, A = NetStatsLogic.LEVEL_DEVICE;
        // checkAccessLevel: an ordinary app
        eq(l.accessLevel("com.example.app"), D, "ordinary app: DEFAULT");
        eq(h.calls, Arrays.asList("carrier:com.example.app", "do", "op:10123:com.example.app", "po"),
           "checkAccessLevel asks in AOSP's order");
        h.calls.clear();
        h.uid = 1000;
        eq(l.accessLevel("android"), A, "system uid: DEVICE");
        h.uid = 1101000;
        eq(l.accessLevel("android"), A, "system app id in user 11: DEVICE");
        eq(h.calls.size(), 0, "system uid asks nothing");
        h.uid = 10123;
        h.carrier = true;
        eq(l.accessLevel("p"), A, "carrier privileges: DEVICE");
        check(h.calls.contains("do"), "device owner is asked even when carrier privileged");
        check(!h.calls.contains("op:10123:p"), "no usage-stats op once DEVICE");
        h.carrier = false; h.calls.clear();
        h.deviceOwner = "p";
        eq(l.accessLevel("p"), A, "device owner: DEVICE");
        eq(l.accessLevel("q"), D, "another package is not the device owner");
        eq(l.accessLevel(null), D, "null package is not the device owner");
        h.deviceOwner = null;
        h.perms.add(NetStatsLogic.MAINLINE_NETWORK_STACK);
        eq(l.accessLevel("p"), A, "MAINLINE_NETWORK_STACK: DEVICE");
        h.perms.clear(); h.perms.add(NetStatsLogic.NETWORK_STACK);
        eq(l.accessLevel("p"), A, "NETWORK_STACK: DEVICE");
        h.perms.clear();
        h.usageMode = 0;
        eq(l.accessLevel("p"), S, "usage-stats op allowed: DEVICESUMMARY");
        h.usageMode = 1;
        eq(l.accessLevel("p"), D, "usage-stats op ignored: DEFAULT");
        h.perms.add(NetStatsLogic.PACKAGE_USAGE_STATS);
        eq(l.accessLevel("p"), D, "op ignored: PACKAGE_USAGE_STATS is not consulted");
        h.usageMode = 3;
        eq(l.accessLevel("p"), S, "op default + PACKAGE_USAGE_STATS: DEVICESUMMARY");
        h.perms.clear();
        h.perms.add(NetStatsLogic.READ_NETWORK_USAGE_HISTORY);
        eq(l.accessLevel("p"), S, "READ_NETWORK_USAGE_HISTORY: DEVICESUMMARY");
        h.perms.clear(); h.calls.clear();
        eq(l.accessLevel(null), D, "null package (openSession): DEFAULT");
        check(!h.calls.contains("op:10123:null"), "null package: no usage-stats op");
        h.usageMode = 2;
        eq(thrown(() -> l.accessLevel("p")), "SecurityException: uid 10123 does not have android:get_usage_stats.",
           "usage-stats op errored: noteOp's SecurityException");
        h.usageMode = 3;
        h.profileOwner = "p";
        eq(l.accessLevel("p"), U, "profile owner of the system user: USER");
        eq(l.accessLevel("q"), D, "another package is not the profile owner");
        h.perms.add(NetStatsLogic.READ_NETWORK_USAGE_HISTORY);
        eq(l.accessLevel("p"), S, "READ_NETWORK_USAGE_HISTORY before profile owner");
        h.perms.clear(); h.profileOwner = null;
        // isAccessibleToUser
        check(NetStatsLogic.isAccessibleToUser(10123, 10123, D), "DEFAULT: own uid");
        check(!NetStatsLogic.isAccessibleToUser(10124, 10123, D), "DEFAULT: another uid");
        check(!NetStatsLogic.isAccessibleToUser(-1, 10123, D), "DEFAULT: UID_ALL");
        check(!NetStatsLogic.isAccessibleToUser(1000, 10123, D), "DEFAULT: system uid");
        check(NetStatsLogic.isAccessibleToUser(10124, 10123, U), "USER: same user");
        check(!NetStatsLogic.isAccessibleToUser(1010124, 10123, U), "USER: another user");
        check(NetStatsLogic.isAccessibleToUser(-4, 1010123, U), "USER: UID_REMOVED");
        check(NetStatsLogic.isAccessibleToUser(-5, 1010123, U), "USER: UID_TETHERING");
        check(NetStatsLogic.isAccessibleToUser(1000, 1010123, U), "USER: system uid");
        check(NetStatsLogic.isAccessibleToUser(-1, 10123, U), "USER: UID_ALL is user 0 (getUserId truncates)");
        check(!NetStatsLogic.isAccessibleToUser(-1, 1010123, U), "USER: UID_ALL is not user 10");
        check(NetStatsLogic.isAccessibleToUser(-1, 1010123, S), "DEVICESUMMARY: UID_ALL from any user");
        check(!NetStatsLogic.isAccessibleToUser(10124, 1010123, S), "DEVICESUMMARY: another user's app");
        check(NetStatsLogic.isAccessibleToUser(1010124, 1010123, S), "DEVICESUMMARY: same user's app");
        check(NetStatsLogic.isAccessibleToUser(1010124, 10123, A), "DEVICE: anyone");
        // history checks
        eq(thrown(() -> l.checkHistoryAccess(-1, 10123, D)),
           "SecurityException: Network stats history of uid -1 is forbidden for caller 10123",
           "device history for an ordinary app: AOSP SecurityException");
        eq(thrown(() -> l.checkHistoryAccess(10123, 10123, D)), "none", "own uid history allowed");
        eq(thrown(() -> l.checkHistoryAccess(10200, 10123, S)), "none", "DEVICESUMMARY: same-user uid history");
        eq(thrown(() -> l.checkTaggedHistoryUid(10200, 5, "com.example.app")),
           "SecurityException: Calling package com.example.app cannot access tag information from a different uid",
           "tagged history of another uid");
        eq(thrown(() -> l.checkTaggedHistoryUid(10200, 0, "com.example.app")), "none", "untagged: no tag check");
        eq(thrown(() -> l.checkTaggedHistoryUid(10123, 5, "com.example.app")), "none", "own tagged history");
        // template permissions
        h.calls.clear();
        eq(thrown(() -> l.enforceTemplatePermissions(false, false, "p")), "none", "no Wi-Fi keys: no check");
        eq(thrown(() -> l.enforceTemplatePermissions(true, true, "p")), "none", "MATCH_TEST: no check");
        eq(h.calls.size(), 0, "no location check asked");
        String loc = "SecurityException: Access fine location is required when querying with wifi network keys, "
                + "make sure the app has the necessary" + "permissions and the location toggle is on.";
        eq(thrown(() -> l.enforceTemplatePermissions(true, false, "p")), loc, "Wi-Fi keys without fine location");
        eq(h.calls, Arrays.asList("uidperm:android.permission.ACCESS_FINE_LOCATION:10123"),
           "permission denied: the app op is not noted");
        h.uidPerms.add(NetStatsLogic.ACCESS_FINE_LOCATION);
        eq(thrown(() -> l.enforceTemplatePermissions(true, false, "p")), "none", "fine location + op allowed");
        h.fineOp = false;
        eq(thrown(() -> l.enforceTemplatePermissions(true, false, "p")), loc, "fine location op not allowed");
        // bucket estimate
        long hr = 3600000L;
        eq(NetStatsLogic.historyCapacity(hr, 0, 5 * hr), 5, "5 hours: 5 buckets");
        eq(NetStatsLogic.historyCapacity(hr, Long.MIN_VALUE, Long.MAX_VALUE), 0, "whole range overflows: 0");
        eq(NetStatsLogic.historyCapacity(hr, 0, 400L * 24 * hr), 180 * 24, "capped at 180 days");
        eq(NetStatsLogic.historyCapacity(2 * hr, 0, 400L * 24 * hr), 180 * 12, "uid buckets: capped at 180 days");
        eq(NetStatsLogic.historyCapacity(hr, 7, 7), 0, "start == end: 0");
        eq(NetStatsLogic.XT_BUCKET_MILLIS, hr, "XT bucket: 1 hour");
        eq(NetStatsLogic.UID_BUCKET_MILLIS, 2 * hr, "UID bucket: 2 hours");
        // partial once
        l.sessionOpened(); l.sessionOpened();
        eq(h.count("sessions read empty collections"), 1, "session [PARTIAL] said once");
        packageInCallersUser();
        sessionQueries();
    }

    // PermissionUtils.enforcePackageNameMatchesUid resolves the package in the calling uid's user (#215 Codex 3)
    static void packageInCallersUser() {
        Fake h = new Fake();
        NetStatsLogic l = new NetStatsLogic(h);
        h.uid = 1010123;
        h.pkgs.put("work.app@10", 1010123);
        h.pkgs.put("main.app", 10123);
        eq(thrown(() -> l.enforcePackageNameMatchesUid("work.app")), "none", "user 10 caller: its user-10 package");
        eq(thrown(() -> l.enforcePackageNameMatchesUid("main.app")),
           "SecurityException: main.app does not belong to uid 1010123", "user 10 caller: a user-0 package");
    }

    // The session as NSS answers it: behaviour of each query, in AOSP's check order (#215 Codex 4)
    static void sessionQueries() {
        Fake h = new Fake();
        NetStatsLogic l = new NetStatsLogic(h);
        long hr = 3600000L;
        String loc = "SecurityException: Access fine location is required when querying with wifi network keys, "
                + "make sure the app has the necessary" + "permissions and the location toggle is on.";
        h.pkgs.put("com.example.app", 10123);
        NetStatsLogic.Session s = l.openSession("com.example.app");
        eq(s.accessLevel, NetStatsLogic.LEVEL_DEFAULT, "ordinary app session: DEFAULT");
        eq(s.callingUid, 10123, "session caller");
        eq(l.relevantUids(s), new int[0], "no relevant uids");
        // stella's path: getSummaryForAllUid -> empty stats over the query range
        eq(l.summaryForAllUid(s, false, false, 1000, 5000), 4000L, "summary for all uids: empty, elapsed end - start");
        eq(thrown(() -> l.summaryForAllUid(s, true, false, 1000, 5000)), loc,
           "summary for all uids with Wi-Fi keys and no fine location: AOSP SecurityException (no early empty answer)");
        eq(l.summaryForAllUid(s, true, true, 1000, 5000), 4000L, "MATCH_TEST Wi-Fi keys: no location check");
        // device-wide: UID_ALL is not the caller's
        String forbidden = "SecurityException: Network stats history of uid -1 is forbidden for caller 10123";
        eq(thrown(() -> l.summaryForNetwork(s, false, false, 0, hr)), forbidden, "device summary for an ordinary app");
        eq(thrown(() -> l.historyForNetwork(s, false, false, 0, hr)), forbidden, "device history for an ordinary app");
        eq(thrown(() -> l.summaryForNetwork(s, true, false, 0, hr)), loc, "template check before the uid check");
        // own history: allowed, empty, UID bucket
        eq(l.historyForUid(s, false, false, 10123, 0, Long.MIN_VALUE, Long.MAX_VALUE, false),
           new long[] {2 * hr, 0}, "own uid history: 2 h bucket, whole range");
        eq(l.historyForUid(s, false, false, 10123, 5, 0, 10 * 2 * hr, true), new long[] {2 * hr, 10},
           "own tagged interval history");
        eq(thrown(() -> l.historyForUid(s, false, false, 10124, 0, 0, hr, true)),
           "SecurityException: Network stats history of uid 10124 is forbidden for caller 10123", "another uid's history");
        eq(thrown(() -> l.historyForUid(s, false, false, 10124, 5, 0, hr, true)),
           "SecurityException: Calling package com.example.app cannot access tag information from a different uid",
           "another uid's tagged interval history: the tag rule first");
        eq(thrown(() -> l.historyForUid(s, false, false, 10124, 5, 0, hr, false)),
           "SecurityException: Network stats history of uid 10124 is forbidden for caller 10123",
           "getHistoryForUid has no tag rule: the uid check");
        eq(thrown(() -> l.historyForUid(s, true, false, 10124, 5, 0, hr, true)), loc,
           "template check before the tag rule");
        // a privileged session sees device history (empty), with the XT bucket
        h.perms.add(NetStatsLogic.READ_NETWORK_USAGE_HISTORY);
        NetStatsLogic.Session p = l.openSession("com.example.app");
        eq(p.accessLevel, NetStatsLogic.LEVEL_DEVICESUMMARY, "READ_NETWORK_USAGE_HISTORY session");
        eq(l.summaryForNetwork(p, false, false, 0, hr), hr, "device summary: one zero entry, elapsed end - start");
        eq(l.historyForNetwork(p, false, false, 0, 3 * hr), new long[] {hr, 3}, "device history: 1 h bucket");
        eq(l.historyForUid(p, false, false, 10124, 0, 0, hr, true), new long[] {2 * hr, 0}, "same-user uid history");
        h.perms.clear();
        check(s.accessLevel == NetStatsLogic.LEVEL_DEFAULT, "the level is fixed at open");
        // work profile (#215 Codex 2): a profile owner of user 10 is not the system user's profile owner -> DEFAULT
        Fake w = new Fake();
        NetStatsLogic lw = new NetStatsLogic(w);
        w.uid = 1010123;
        w.profileOwner = null;
        NetStatsLogic.Session ws = lw.openSession("work.dpc");
        eq(ws.accessLevel, NetStatsLogic.LEVEL_DEFAULT, "user-10 profile owner without usage access: DEFAULT");
        eq(thrown(() -> lw.historyForUid(ws, false, false, 1010124, 0, 0, hr, true)),
           "SecurityException: Network stats history of uid 1010124 is forbidden for caller 1010123",
           "user-10 profile owner: another user-10 uid is forbidden");
        w.profileOwner = "work.dpc";
        eq(lw.openSession("work.dpc").accessLevel, NetStatsLogic.LEVEL_USER,
           "the system user's profile owner package: USER (compared by package name, as AOSP)");
    }
}
'''


# The adapter, compiled as it is, driven through its binder surface.  The platform state below is the only fake.
ADAPTER_TEST = r'''
package adapter.netstats;

import static adapter.netstats.NetStatsHostTest.check;
import static adapter.netstats.NetStatsHostTest.eq;
import static adapter.netstats.NetStatsHostTest.thrown;

import adapter.core.AdapterLog;
import android.app.ActivityThread;
import android.app.AppOpsManager;
import android.app.Application;
import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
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
import android.net.connectivity.android.net.netstats.IUsageCallback;
import android.net.connectivity.android.net.netstats.TrafficStatsRateLimitCacheConfig;
import android.os.Binder;
import android.os.Parcel;
import android.os.Process;
import android.os.SystemClock;
import android.os.UserHandle;
import android.telephony.TelephonyManager;

import java.lang.reflect.Field;
import java.util.*;

public class NetStatsAdapterHostTest {
    interface Body extends NetStatsHostTest.Body {}
    static final long HR = 3600000L;
    static final int FIELDS = 0x15;
    static final String P = "com.example.app";
    static final int ALL = NetworkStats.SET_ALL, NONE = NetworkStats.TAG_NONE;
    static final String NETWORK_STACK = "android.permission.NETWORK_STACK";
    static final String MAINLINE = "android.permission.MAINLINE_NETWORK_STACK";
    static final String UPDATE_DEVICE_STATS = "android.permission.UPDATE_DEVICE_STATS";
    static final String NETWORK_STATS_PROVIDER = "android.permission.NETWORK_STATS_PROVIDER";
    static final String READ_HISTORY = "android.permission.READ_NETWORK_USAGE_HISTORY";
    static final String PACKAGE_USAGE_STATS = "android.permission.PACKAGE_USAGE_STATS";
    static final String FINE = "android.permission.ACCESS_FINE_LOCATION";
    static final String LOC = "SecurityException: Access fine location is required when querying with wifi network keys, "
            + "make sure the app has the necessary" + "permissions and the location toggle is on.";
    static final String NS = "SecurityException: Requires one of the following permissions: "
            + "android.permission.NETWORK_STACK, android.permission.MAINLINE_NETWORK_STACK.";
    static final String NO_HISTORY = " is not available: network usage history is not collected on this platform yet";

    // ---- the platform boundary ----
    static final Map<Integer, Set<String>> PERMS = new HashMap<>();          // uid -> granted permissions
    static final Map<Integer, Map<String, Integer>> PKGS = new HashMap<>();  // user -> package -> uid

    /** The app's Context: ContextImpl's checks over PERMS (ActivityManager.checkComponentPermission grants root and
     *  system everything), its enforce text, PackageManager over PKGS, and the framework managers. */
    static final class App extends Application {
        @Override public int checkPermission(String permission, int pid, int uid) {
            if (permission == null) throw new IllegalArgumentException("permission is null");
            int appId = UserHandle.getAppId(uid);
            if (appId == Process.ROOT_UID || appId == Process.SYSTEM_UID) return PackageManager.PERMISSION_GRANTED;
            return PERMS.getOrDefault(uid, Collections.emptySet()).contains(permission)
                    ? PackageManager.PERMISSION_GRANTED : PackageManager.PERMISSION_DENIED;
        }
        @Override public int checkCallingOrSelfPermission(String permission) {
            if (permission == null) throw new IllegalArgumentException("permission is null");
            return checkPermission(permission, Binder.getCallingPid(), Binder.getCallingUid());
        }
        @Override public void enforceCallingOrSelfPermission(String permission, String message) {
            if (checkCallingOrSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
                throw new SecurityException((message != null ? (message + ": ") : "") + "Neither user "
                        + Binder.getCallingUid() + " nor current process has " + permission + ".");
            }
        }
        @Override public PackageManager getPackageManager() {
            return new PackageManager() {
                @Override public int getPackageUidAsUser(String packageName, int userId) throws NameNotFoundException {
                    Integer uid = PKGS.getOrDefault(userId, Collections.emptyMap()).get(packageName);
                    if (uid == null) throw new NameNotFoundException(packageName);
                    return uid;
                }
            };
        }
        @Override public <T> T getSystemService(Class<T> c) {
            Object s = c == AppOpsManager.class ? new AppOpsManager()
                    : c == DevicePolicyManager.class ? new DevicePolicyManager(UserHandle.myUserId())
                    : c == TelephonyManager.class ? new TelephonyManager() : null;
            return c.cast(s);
        }
    }

    static final App APP = new App();

    static void install(int uid, String pkg) {
        PKGS.computeIfAbsent(UserHandle.getUserId(uid), k -> new HashMap<>()).put(pkg, uid);
    }
    static void grant(int uid, String... perms) {
        PERMS.computeIfAbsent(uid, k -> new HashSet<>()).addAll(Arrays.asList(perms));
    }
    static void usageOp(int uid, int mode) { AppOpsManager.sModes.put(AppOpsManager.OPSTR_GET_USAGE_STATS + ":" + uid, mode); }
    static void fineOp(int uid, int mode) { AppOpsManager.sModes.put(AppOpsManager.OPSTR_FINE_LOCATION + ":" + uid, mode); }
    static long fineNoted() {
        return AppOpsManager.sNoted.stream().filter(n -> n.startsWith(AppOpsManager.OPSTR_FINE_LOCATION + ":")).count();
    }
    static ComponentName admin(String pkg) { return new ComponentName(pkg, pkg + ".Admin"); }

    /** A process of uid myUid calling its own in-process adapter (the calling identity is the process's), with the
     *  platform reset and the singleton reset: getInstance() builds a fresh adapter. */
    static NetworkStatsAdapter process(int myUid) throws Exception {
        PERMS.clear();
        PKGS.clear();
        AppOpsManager.sModes.clear();
        AppOpsManager.sNoted.clear();
        DevicePolicyManager.sDeviceOwner = null;
        DevicePolicyManager.sDeviceOwnerUserId = UserHandle.USER_SYSTEM;
        DevicePolicyManager.sProfileOwners.clear();
        TelephonyManager.sStatus.clear();
        TelephonyManager.sRefuse = false;
        AdapterLog.LINES.clear();
        Process.sMyUid = myUid;
        Binder.sCallingUid = myUid;
        ActivityThread.sCurrentApplication = APP;
        ActivityThread.sCurrentActivityThread = null;
        Field f = NetworkStatsAdapter.class.getDeclaredField("sInstance");
        f.setAccessible(true);
        f.set(null, null);
        return NetworkStatsAdapter.getInstance();
    }

    static NetworkTemplate template(int rule, String... keys) {
        return new NetworkTemplate(rule, new HashSet<>(Arrays.asList(keys)));
    }
    static final NetworkTemplate MOBILE = template(NetworkTemplate.MATCH_MOBILE);
    static final NetworkTemplate WIFI = template(NetworkTemplate.MATCH_WIFI, "\"HomeNet\"");
    static final NetworkTemplate TEST_NET = template(NetworkTemplate.MATCH_TEST, "test0");

    static String forbidden(int uid, int caller) {
        return "SecurityException: Network stats history of uid " + uid + " is forbidden for caller " + caller;
    }

    /** The access level, observed only through which queries the session may make: UID_ALL (device summary), a uid
     *  of the caller's user, a uid of another user.  For a user-0 caller USER and DEVICESUMMARY allow the same uids
     *  (UserHandle.getUserId(UID_ALL) is 0), so they read as one. */
    static String access(INetworkStatsSession s, int caller) {
        int user = UserHandle.getUserId(caller);
        String own = thrown(() -> s.getHistoryForUid(MOBILE, caller, ALL, NONE, FIELDS));
        String all = thrown(() -> s.getSummaryForNetwork(MOBILE, 0, HR));
        String same = thrown(() -> s.getHistoryForUid(MOBILE, user * 100000 + 10999, ALL, NONE, FIELDS));
        String other = thrown(() -> s.getHistoryForUid(MOBILE, (user == 0 ? 1 : 0) * 100000 + 10999, ALL, NONE, FIELDS));
        if (!own.equals("none")) return "own uid refused: " + own;
        for (String r : new String[] {all, same, other}) {
            if (!r.equals("none") && !r.startsWith("SecurityException: Network stats history of uid ")) return "unexpected: " + r;
        }
        boolean a = all.equals("none"), sm = same.equals("none"), o = other.equals("none");
        if (o) return a && sm ? "DEVICE" : "inconsistent";
        if (!sm) return a ? "inconsistent" : "DEFAULT";
        if (a) return user == 0 ? "DEVICESUMMARY|USER" : "DEVICESUMMARY";
        return "USER";
    }

    static String levelOf(NetworkStatsAdapter a, String pkg) {
        try {
            return access(a.openSessionForUsageStats(0, pkg), Process.myUid());
        } catch (Exception e) {
            return e.getClass().getSimpleName() + ": " + e.getMessage();
        }
    }

    static int partials(String needle) {
        int c = 0;
        for (String l : AdapterLog.LINES) {
            if (l.startsWith("OH_NetStatsAdapter: [PARTIAL] netstats S7 Phase A - ") && l.contains(needle)) c++;
        }
        return c;
    }

    static final IUsageCallback CB = new IUsageCallback() {};

    public static void run() throws Exception {
        singleton();
        route();
        counters();
        operations();
        networkStack();
        snapshotAndCallbacks();
        usageSessionPackage();
        levels();
        sessionQueries();
        privilegedSession();
        noContext();
        partialLines();
        servingAnotherApp();
        transferredSession();
        nullPackageSession();
    }

    /** openSession() has no package.  A Wi-Fi-key template needs the FINE_LOCATION op noted, and AppOpsService
     *  answers MODE_IGNORED for an app uid's null package (resolvePackageName gives none), so even with
     *  ACCESS_FINE_LOCATION the query is refused; the system uid's null package resolves to "android". */
    static void nullPackageSession() throws Exception {
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        grant(10123, FINE, READ_HISTORY);
        INetworkStatsSession s = a.openSession();
        eq(thrown(() -> s.getSummaryForNetwork(WIFI, 0, HR)), LOC, "openSession(), fine location held: Wi-Fi-key device summary refused");
        eq(thrown(() -> s.getSummaryForAllUid(WIFI, 0, HR, false)), LOC, "openSession(), fine location held: Wi-Fi-key all-uid summary refused");
        eq(thrown(() -> s.getHistoryForUid(WIFI, 10123, ALL, NONE, FIELDS)), LOC, "openSession(), fine location held: own Wi-Fi-key history refused");
        eq(thrown(() -> s.getSummaryForNetwork(MOBILE, 0, HR)), "none", "openSession(): templates without Wi-Fi keys are not location-checked");
        eq(thrown(() -> s.getSummaryForAllUid(TEST_NET, 0, HR, false)), "none", "openSession(): MATCH_TEST is not location-checked");
        INetworkStatsSession p = a.openSessionForUsageStats(0, P);
        eq(thrown(() -> p.getSummaryForAllUid(WIFI, 0, HR, false)), "none", "with the package, fine location held: the same query runs");
        eq(AppOpsManager.sNoted.stream().filter(n -> n.startsWith("android:get_usage_stats:") && n.endsWith(":null")).count(), 0L,
           "no usage-stats op is noted for a null package");
        NetworkStatsAdapter sys = process(1000);
        INetworkStatsSession ss = sys.openSession();
        eq(thrown(() -> ss.getSummaryForAllUid(WIFI, 0, HR, false)), "none", "system uid, openSession(): its null package resolves to \"android\"");
    }

    /** The real OHServiceManager, compiled as it is, through every Java lookup Android makes for "netstats": AOSP
     *  ServiceManager.getService / getServiceOrThrow (rawGetService) read getService2(name).getServiceWithMetadata()
     *  .service, checkService reads checkService2's; the legacy getService / checkService and checkServiceAccess("find")
     *  too.  Each must reach the real getAdapterBinder and give this adapter's instance.  (waitForService is native:
     *  waitForServiceNative, the native service manager, not this class.) */
    static void route() throws Exception {
        NetworkStatsAdapter want = NetworkStatsAdapter.getInstance();
        android.os.IServiceManager sm = new adapter.core.OHServiceManager();
        android.os.Service s2 = sm.getService2("netstats");
        check(s2 != null && s2.getTag() == android.os.Service.serviceWithMetadata, "route: getService2 answers the serviceWithMetadata arm");
        android.os.IBinder b = s2 == null ? null : s2.getServiceWithMetadata().service;
        check(b != null && b == want, "route: getService2(\"netstats\").getServiceWithMetadata().service is the NetworkStatsAdapter instance");
        check(b instanceof INetworkStatsService, "route: the binder is an INetworkStatsService");
        android.os.Service c2 = sm.checkService2("netstats");
        check(c2 != null && c2.getServiceWithMetadata().service == want, "route: checkService2(\"netstats\") gives the instance");
        check(sm.getService("netstats") == want, "route: getService(\"netstats\") gives the instance");
        check(sm.checkService("netstats") == want, "route: checkService(\"netstats\") gives the instance");
        check(sm.checkServiceAccess(new android.os.IServiceManager.CallerContext(), "netstats", "find"),
              "route: checkServiceAccess find \"netstats\"");
        eq(sm.getService2("no.such.service").getServiceWithMetadata().service, null, "route: an unknown name is a null binder");
    }

    /** A real incoming transaction on a session object, from (uid), through the generated Stub.onTransact. */
    static Object remote(INetworkStatsSession s, int uid, String method, Object... args) throws Exception {
        int code = INetworkStatsSession.Stub.class.getField("TRANSACTION_" + method).getInt(null);
        Parcel reply = new Parcel();
        if (!Binder.deliver((Binder) s, uid, 7000 + uid % 1000, code, new Parcel(args), reply)) {
            throw new IllegalStateException("transaction " + method + " not handled");
        }
        return reply.result;
    }

    /** uid 10123 opens a session and hands its Binder to uid 10124, which calls it: real incoming transactions.  NSS's
     *  per-call checks -- the tagged-history rule and the template location check, Binder.getCallingUid() at call
     *  time -- see that sender; the session's caller uid and level stay the opener's.  Direct calls stay the process's. */
    static void transferredSession() throws Exception {
        final int other = 10124;
        String tagText = "SecurityException: Calling package com.example.app cannot access tag information from a different uid";
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        install(other, "com.other");
        grant(10123, FINE);
        INetworkStatsSession s = a.openSessionForUsageStats(0, P);
        eq(thrown(() -> remote(s, other, "getHistoryIntervalForUid", MOBILE, 10123, ALL, 5, FIELDS, 0L, HR)), tagText,
           "from 10124: 10123's tagged history is another uid's");
        eq(thrown(() -> remote(s, other, "getHistoryIntervalForUid", MOBILE, other, ALL, 5, FIELDS, 0L, HR)), forbidden(other, 10123),
           "from 10124: its own tag passes the tag rule, the uid check is the session's (10123)");
        NetworkStatsHistory h = (NetworkStatsHistory) remote(s, other, "getHistoryIntervalForUid", MOBILE, 10123, ALL, NONE, FIELDS, 0L, 6 * HR);
        eq(Arrays.asList(h.bucketDuration, h.initialSize), Arrays.asList(2 * HR, 3), "from 10124: the opener's untagged history");
        eq(thrown(() -> remote(s, other, "getSummaryForAllUid", WIFI, 0L, HR, false)), LOC, "from 10124 without fine location: refused");
        grant(other, FINE);
        eq(thrown(() -> remote(s, other, "getSummaryForAllUid", WIFI, 0L, HR, false)), LOC,
           "from 10124 with fine location: the session's package is not 10124's, so the binding refuses (AppOpsService verifyAndGetBypass)");
        eq(thrown(() -> s.getSummaryForAllUid(WIFI, 0, HR, false)), "none", "direct call: the opener's fine location");
        eq(thrown(() -> remote(s, 10123, "getHistoryIntervalForUid", MOBILE, 10123, ALL, 5, FIELDS, 0L, HR)), "none",
           "from 10123 (the opener's other process): its own tagged history");
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, 10123, ALL, 5, FIELDS, 0, HR)), "none",
           "after a transaction that threw, direct calls are the process's again");
        eq(remote(s, other, "getRelevantUids"), new int[0], "from 10124: getRelevantUids");
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, 10123, ALL, 5, FIELDS, 0, HR)), "none",
           "after a transaction that returned, direct calls are the process's again");
        Binder.sCallingUid = other;
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, 10123, ALL, 5, FIELDS, 0, HR)), "none",
           "serving 10124's call, a direct call (no transaction on the session): the process");
        Binder.sCallingUid = 10123;
        NetworkStatsAdapter b = process(10123);
        install(10123, P);
        INetworkStatsSession t = b.openSessionForUsageStats(0, P);
        eq(thrown(() -> remote(t, other, "close")), "none", "from 10124: close");
        NetworkStatsAdapter w = process(1010123);
        install(1010123, P);
        grant(1010123, FINE);
        INetworkStatsSession ws = w.openSessionForUsageStats(0, P);
        eq(thrown(() -> ws.getSummaryForAllUid(WIFI, 0, HR, false)), "none",
           "user 10: its own package, owned in its user, passes the location check");
    }

    /** The app thread is serving app Q's binder call (a ContentProvider or bound-service method), so Binder's calling
     *  identity is Q.  NSS would see the app (the sending process's euid), so the app's own queries answer for the app:
     *  its package, its grants, its location access, its own uid. */
    static void servingAnotherApp() throws Exception {
        final int q = 10200;
        String tagText = "SecurityException: Calling package com.example.app cannot access tag information from a different uid";
        DataUsageRequest req = new DataUsageRequest(1, MOBILE, 1024);
        // Q holds everything, the app nothing
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        install(q, "com.q");
        grant(q, READ_HISTORY, NETWORK_STACK, MAINLINE, UPDATE_DEVICE_STATS, FINE, PACKAGE_USAGE_STATS, NETWORK_STATS_PROVIDER);
        usageOp(q, AppOpsManager.MODE_ALLOWED);
        Binder.sCallingUid = q;
        INetworkStatsSession s = a.openSessionForUsageStats(0, P);
        eq(access(s, 10123), "DEFAULT", "serving Q: the app's level, not Q's grants");
        check(AppOpsManager.sNoted.contains("android:get_usage_stats:10123:com.example.app"), "serving Q: the usage op is noted for the app");
        eq(thrown(() -> a.openSessionForUsageStats(0, "com.q")), "SecurityException: com.q does not belong to uid 10123",
           "serving Q: Q's package is not the caller's");
        eq(thrown(() -> s.getSummaryForAllUid(WIFI, 0, HR, false)), LOC, "serving Q: fine location is the app's");
        eq(thrown(a::forceUpdate), NS, "serving Q: NETWORK_STACK is the app's");
        eq(thrown(() -> a.registerNetworkStatsProvider("t", null)), "SecurityException: Requires one of the following permissions: "
           + "android.permission.NETWORK_STATS_PROVIDER, android.permission.MAINLINE_NETWORK_STACK.", "serving Q: provider permission is the app's");
        eq(thrown(() -> a.incrementOperationCount(10999, 5, 1)), "SecurityException: NetworkStats: Neither user 10123 nor current "
           + "process has android.permission.UPDATE_DEVICE_STATS.", "serving Q: UPDATE_DEVICE_STATS is the app's, text names the app");
        eq(thrown(() -> a.incrementOperationCount(10123, 5, 1)), "none", "serving Q: the app's own uid needs no UPDATE_DEVICE_STATS");
        eq(a.getUidStats(10123), null, "serving Q: own-uid counters");
        eq(partials("traffic counters are not bridged"), 1, "serving Q: own uid takes the counters path, not the privacy one");
        eq(thrown(() -> a.getDataLayerSnapshotForUid(10123)),
           "UnsupportedOperationException: netstats: getDataLayerSnapshotForUid" + NO_HISTORY, "serving Q: own snapshot");
        eq(thrown(() -> a.registerUsageCallback(P, req, CB)), "UnsupportedOperationException: netstats: registerUsageCallback" + NO_HISTORY, "serving Q: own package callback");
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, q, ALL, 5, FIELDS, 0, HR)), tagText, "serving Q: Q's tagged history is another uid's");
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, 10123, ALL, 5, FIELDS, 0, HR)), "none", "serving Q: own tagged history");
        // the app holds the grants, Q nothing
        NetworkStatsAdapter b = process(10123);
        install(10123, P);
        grant(10123, READ_HISTORY, UPDATE_DEVICE_STATS, FINE, NETWORK_STATS_PROVIDER);
        Binder.sCallingUid = q;
        INetworkStatsSession ps = b.openSessionForUsageStats(0, P);
        eq(access(ps, 10123), "DEVICESUMMARY|USER", "serving Q: the app's READ_NETWORK_USAGE_HISTORY");
        eq(thrown(() -> ps.getSummaryForAllUid(WIFI, 0, HR, false)), "none", "serving Q: the app's fine location");
        eq(thrown(() -> b.incrementOperationCount(10999, 5, 1)), "none", "serving Q: the app's UPDATE_DEVICE_STATS");
        eq(thrown(() -> b.registerNetworkStatsProvider("t", null)),
           "UnsupportedOperationException: netstats: registerNetworkStatsProvider" + NO_HISTORY, "serving Q: the app's NETWORK_STATS_PROVIDER");
        NetworkStatsAdapter c = process(10123);
        install(10123, P);
        grant(10123, NETWORK_STACK);
        Binder.sCallingUid = q;
        eq(thrown(c::forceUpdate), "none", "serving Q: the app's NETWORK_STACK");
        eq(levelOf(c, P), "DEVICE", "serving Q: the app's NETWORK_STACK level");
        // the adapter first built on a thread serving Q's call is still the app's
        process(10123);
        install(10123, P);
        Binder.sCallingUid = q;
        Field f = NetworkStatsAdapter.class.getDeclaredField("sInstance");
        f.setAccessible(true);
        f.set(null, null);
        NetworkStatsAdapter d = NetworkStatsAdapter.getInstance();
        Binder.sCallingUid = 10123;
        eq(thrown(() -> d.incrementOperationCount(10123, 5, 1)), "none", "built while serving Q: the caller is the app");
        eq(thrown(() -> d.openSessionForUsageStats(0, P)), "none", "built while serving Q: the app's package");
        Binder.sCallingUid = 10123;
    }

    static void singleton() throws Exception {
        NetworkStatsAdapter a = process(10123);
        check(a == NetworkStatsAdapter.getInstance(), "getInstance: one adapter per process");
        check(process(10123) != a, "singleton reset: getInstance builds a fresh adapter");
        INetworkStatsService svc = a;
        check(svc instanceof INetworkStatsService.Stub, "the adapter is an INetworkStatsService.Stub");
    }

    static void counters() throws Exception {
        NetworkStatsAdapter a = process(10123);
        eq(a.getTotalStats(), null, "getTotalStats: null (kernel stat unavailable -> TrafficStats UNSUPPORTED)");
        eq(a.getUidStats(10123), null, "getUidStats(own uid): null");
        eq(a.getIfaceStats("wlan0"), null, "getIfaceStats(wlan0): null");
        eq(thrown(() -> a.getIfaceStats(null)), "NullPointerException: null", "getIfaceStats(null): NPE");
        eq(partials("traffic counters are not bridged"), 1, "counters [PARTIAL] once");
        NetworkStatsAdapter b = process(10123);
        eq(b.getUidStats(10999), null, "getUidStats(another uid): null for privacy");
        eq(partials("traffic counters"), 0, "another uid: the privacy answer, not the counters");
        NetworkStatsAdapter c = process(1000);
        eq(c.getUidStats(10999), null, "system uid, another uid: null");
        eq(partials("traffic counters"), 1, "the system uid reaches the counters");
        NetworkStatsAdapter d = process(10123);
        eq(d.getMobileIfaces(), new String[0], "getMobileIfaces: none");
        d.getMobileIfaces();
        eq(partials("mobile interfaces are not tracked"), 1, "mobile ifaces [PARTIAL] once");
        TrafficStatsRateLimitCacheConfig cfg = d.getRateLimitCacheConfig();
        eq(cfg.isCacheEnabled, false, "rate-limit cache off");
        eq(cfg.expiryDurationMs, 0, "rate-limit cache expiry 0");
        eq(cfg.maxEntries, 0, "rate-limit cache max entries 0");
    }

    static void operations() throws Exception {
        NetworkStatsAdapter a = process(10123);
        eq(thrown(() -> a.incrementOperationCount(10123, 5, 3)), "none", "incrementOperationCount: own uid");
        eq(thrown(() -> a.incrementOperationCount(10123, 5, -1)),
           "IllegalArgumentException: operation count can only be incremented", "negative count");
        eq(thrown(() -> a.incrementOperationCount(10123, 0, 1)),
           "IllegalArgumentException: operation count must have specific tag", "TAG_NONE");
        String deny = "SecurityException: NetworkStats: Neither user 10123 nor current process has "
                + "android.permission.UPDATE_DEVICE_STATS.";
        eq(thrown(() -> a.incrementOperationCount(10999, 5, 1)), deny, "another uid without UPDATE_DEVICE_STATS: ContextImpl's text");
        eq(thrown(() -> a.incrementOperationCount(10999, 5, -1)), deny, "the permission check comes first");
        grant(10123, UPDATE_DEVICE_STATS);
        eq(thrown(() -> a.incrementOperationCount(10999, 5, 1)), "none", "another uid with UPDATE_DEVICE_STATS");
        NetworkStatsAdapter s = process(1000);
        eq(thrown(() -> s.incrementOperationCount(10999, 5, 1)), "none", "the system uid holds every permission");
    }

    static void networkStack() throws Exception {
        NetworkStatsAdapter a = process(10123);
        String prov = "SecurityException: Requires one of the following permissions: "
                + "android.permission.NETWORK_STATS_PROVIDER, android.permission.MAINLINE_NETWORK_STACK.";
        Map<String, Body> m = new LinkedHashMap<>();
        m.put("getUidStatsForTransport", () -> a.getUidStatsForTransport(0));
        m.put("notifyNetworkStatus", () -> a.notifyNetworkStatus(new Network[0], new NetworkStateSnapshot[0], "wlan0",
                new UnderlyingNetworkInfo[0]));
        m.put("forceUpdate", a::forceUpdate);
        m.put("noteUidForeground", () -> a.noteUidForeground(10123, true));
        m.put("advisePersistThreshold", () -> a.advisePersistThreshold(1L));
        m.put("setStatsProviderWarningAndLimitAsync", () -> a.setStatsProviderWarningAndLimitAsync("wlan0", 1L, 2L));
        for (Map.Entry<String, Body> e : m.entrySet()) {
            eq(thrown(e.getValue()), NS, e.getKey() + ": PermissionUtils' SecurityException for an app");
        }
        eq(thrown(() -> a.registerNetworkStatsProvider("t", null)), prov, "registerNetworkStatsProvider: AOSP text");
        for (String perm : new String[] {NETWORK_STACK, MAINLINE}) {
            NetworkStatsAdapter b = process(10123);
            grant(10123, perm);
            for (String k : new String[] {"notifyNetworkStatus", "forceUpdate", "noteUidForeground", "advisePersistThreshold",
                    "setStatsProviderWarningAndLimitAsync"}) {
                Body body = k.equals("forceUpdate") ? b::forceUpdate
                        : k.equals("noteUidForeground") ? () -> b.noteUidForeground(10123, true)
                        : k.equals("advisePersistThreshold") ? () -> b.advisePersistThreshold(1L)
                        : k.equals("notifyNetworkStatus") ? () -> b.notifyNetworkStatus(null, null, null, null)
                        : () -> b.setStatsProviderWarningAndLimitAsync("wlan0", 1L, 2L);
                eq(thrown(body), "none", k + " with " + perm);
            }
            eq(thrown(() -> b.getUidStatsForTransport(0)),
               "UnsupportedOperationException: netstats: getUidStatsForTransport" + NO_HISTORY, "getUidStatsForTransport with " + perm);
        }
        NetworkStatsAdapter c = process(10123);
        grant(10123, NETWORK_STATS_PROVIDER);
        eq(thrown(() -> c.registerNetworkStatsProvider("t", null)),
           "UnsupportedOperationException: netstats: registerNetworkStatsProvider" + NO_HISTORY, "provider with NETWORK_STATS_PROVIDER");
        NetworkStatsAdapter d = process(10123);
        grant(10123, MAINLINE);
        eq(thrown(() -> d.registerNetworkStatsProvider("t", null)),
           "UnsupportedOperationException: netstats: registerNetworkStatsProvider" + NO_HISTORY, "provider with MAINLINE_NETWORK_STACK");
    }

    static void snapshotAndCallbacks() throws Exception {
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        install(10200, "com.other");
        SystemClock.sElapsedRealtime = 987654321L;
        NetworkStats snap = a.getDataLayerSnapshotForUid(10999);
        eq(snap.elapsedRealtime, 987654321L, "another uid's snapshot: SystemClock.elapsedRealtime()");
        eq(snap.initialSize, 0, "another uid's snapshot: initial size 0");
        eq(snap.entries.size(), 0, "another uid's snapshot: empty");
        check(AdapterLog.LINES.contains("OH_NetStatsAdapter: Snapshots only available for calling UID"), "snapshot warning");
        eq(thrown(() -> a.getDataLayerSnapshotForUid(10123)),
           "UnsupportedOperationException: netstats: getDataLayerSnapshotForUid" + NO_HISTORY, "own snapshot: no history");
        DataUsageRequest req = new DataUsageRequest(1, MOBILE, 1024);
        eq(thrown(() -> a.registerUsageCallback(null, req, CB)), "NullPointerException: calling package is null", "callback: null package");
        eq(thrown(() -> a.registerUsageCallback(P, null, CB)), "NullPointerException: DataUsageRequest is null", "callback: null request");
        eq(thrown(() -> a.registerUsageCallback(P, new DataUsageRequest(1, null, 1024), CB)),
           "NullPointerException: NetworkTemplate is null", "callback: null template");
        eq(thrown(() -> a.registerUsageCallback(P, req, null)), "NullPointerException: callback is null", "callback: null callback");
        eq(thrown(() -> a.registerUsageCallback("com.other", req, CB)),
           "SecurityException: com.other does not belong to uid 10123", "callback: foreign package");
        eq(thrown(() -> a.registerUsageCallback(P, req, CB)),
           "UnsupportedOperationException: netstats: registerUsageCallback" + NO_HISTORY, "callback: no history");
        eq(thrown(() -> a.unregisterUsageRequest(null)), "NullPointerException: DataUsageRequest is null", "unregister: null");
        eq(thrown(() -> a.unregisterUsageRequest(req)), "none", "unregister: an unknown request is ignored");
    }

    static void usageSessionPackage() throws Exception {
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        install(10200, "com.other");
        eq(thrown(() -> a.openSessionForUsageStats(0, null)), "NullPointerException: null", "openSessionForUsageStats(null): NPE");
        eq(thrown(() -> a.openSessionForUsageStats(0, "com.other")),
           "SecurityException: com.other does not belong to uid 10123", "a package of another uid");
        eq(thrown(() -> a.openSessionForUsageStats(0, "not.installed")),
           "SecurityException: not.installed does not belong to uid 10123", "a package not installed");
        check(a.openSessionForUsageStats(0, P) != null, "own package: a session");
        check(a.openSession() != null, "openSession: a session");
        NetworkStatsAdapter w = process(1010123);
        install(1010123, "work.app");
        install(10123, "main.app");
        eq(thrown(() -> w.openSessionForUsageStats(0, "work.app")), "none", "a user-10 caller: its user-10 package");
        eq(thrown(() -> w.openSessionForUsageStats(0, "main.app")),
           "SecurityException: main.app does not belong to uid 1010123", "a user-10 caller: a user-0 package");
        // a user-0 process serving a user-10 app's call: the caller is still the process (NSS sees the sender's euid),
        // so its own user-0 package matches and the user-10 one does not
        NetworkStatsAdapter x = process(10123);
        install(1010123, "work.app");
        install(10123, "main.app");
        Binder.sCallingUid = 1010123;
        DataUsageRequest req = new DataUsageRequest(1, MOBILE, 1024);
        eq(thrown(() -> x.registerUsageCallback("main.app", req, CB)), "UnsupportedOperationException: netstats: registerUsageCallback" + NO_HISTORY,
           "serving a user-10 call: the process's own package matches");
        eq(thrown(() -> x.registerUsageCallback("work.app", req, CB)),
           "SecurityException: work.app does not belong to uid 10123", "serving a user-10 call: that app's package is not ours");
    }

    static void levels() throws Exception {
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        eq(levelOf(a, P), "DEFAULT", "ordinary app: DEFAULT");
        eq(access(a.openSession(), 10123), "DEFAULT", "openSession (no package): DEFAULT");
        a = process(1000);
        install(1000, "android");
        eq(levelOf(a, "android"), "DEVICE", "system uid: DEVICE");
        a = process(1101000);
        install(1101000, "android");
        eq(levelOf(a, "android"), "DEVICE", "system app id in user 11: DEVICE");
        a = process(10123);
        install(10123, P);
        TelephonyManager.sStatus.put(P, TelephonyManager.CARRIER_PRIVILEGE_STATUS_HAS_ACCESS);
        eq(levelOf(a, P), "DEVICE", "carrier privileges: DEVICE");
        a = process(10123);
        install(10123, P);
        TelephonyManager.sStatus.put(P, TelephonyManager.CARRIER_PRIVILEGE_STATUS_NO_ACCESS);
        eq(levelOf(a, P), "DEFAULT", "no carrier privileges: DEFAULT");
        a = process(10123);
        install(10123, P);
        TelephonyManager.sRefuse = true;
        eq(levelOf(a, P), "DEFAULT", "carrier lookup refused (SecurityException): no privilege, nothing thrown");
        a = process(10123);
        install(10123, P);
        DevicePolicyManager.sDeviceOwner = admin(P);
        eq(levelOf(a, P), "DEVICE", "device owner: DEVICE");
        a = process(10123);
        install(10123, P);
        DevicePolicyManager.sDeviceOwner = admin("com.dpc");
        eq(levelOf(a, P), "DEFAULT", "another package is the device owner: DEFAULT");
        for (String perm : new String[] {NETWORK_STACK, MAINLINE}) {
            a = process(10123);
            install(10123, P);
            grant(10123, perm);
            eq(levelOf(a, P), "DEVICE", perm + ": DEVICE");
        }
        // usage access: in a user-10 process, where DEVICESUMMARY (UID_ALL from any user) and USER differ
        int w = 1010123;
        a = process(w);
        install(w, P);
        usageOp(w, AppOpsManager.MODE_ALLOWED);
        eq(levelOf(a, P), "DEVICESUMMARY", "usage-stats op allowed: DEVICESUMMARY");
        check(AppOpsManager.sNoted.contains("android:get_usage_stats:1010123:com.example.app"), "the usage-stats op is noted for the caller");
        a = process(w);
        install(w, P);
        grant(w, PACKAGE_USAGE_STATS);
        eq(levelOf(a, P), "DEVICESUMMARY", "op default + PACKAGE_USAGE_STATS: DEVICESUMMARY");
        a = process(w);
        install(w, P);
        eq(levelOf(a, P), "DEFAULT", "op default without PACKAGE_USAGE_STATS: DEFAULT");
        a = process(w);
        install(w, P);
        grant(w, PACKAGE_USAGE_STATS);
        usageOp(w, AppOpsManager.MODE_IGNORED);
        eq(levelOf(a, P), "DEFAULT", "op ignored: DEFAULT (PACKAGE_USAGE_STATS not consulted)");
        a = process(w);
        install(w, P);
        usageOp(w, AppOpsManager.MODE_ERRORED);
        eq(levelOf(a, P), "SecurityException: com.example.app from uid 1010123 not allowed to perform GET_USAGE_STATS",
           "op errored: noteOp's SecurityException");
        a = process(w);
        install(w, P);
        grant(w, READ_HISTORY);
        eq(levelOf(a, P), "DEVICESUMMARY", "READ_NETWORK_USAGE_HISTORY: DEVICESUMMARY");
        a = process(w);
        usageOp(w, AppOpsManager.MODE_ALLOWED);
        eq(access(a.openSession(), w), "DEFAULT", "openSession: no package, so no usage-stats op");
        check(AppOpsManager.sNoted.isEmpty(), "openSession notes no op");
        a = process(w);
        grant(w, READ_HISTORY);
        eq(access(a.openSession(), w), "DEVICESUMMARY", "openSession with READ_NETWORK_USAGE_HISTORY: DEVICESUMMARY");
        // profile owners: NSA asks the system user's
        a = process(10123);
        install(10123, P);
        DevicePolicyManager.sProfileOwners.put(0, admin(P));
        eq(levelOf(a, P), "DEVICESUMMARY|USER", "system-user profile owner: USER");
        a = process(10123);
        install(10123, P);
        DevicePolicyManager.sProfileOwners.put(0, admin("com.dpc"));
        eq(levelOf(a, P), "DEFAULT", "another package is the profile owner: DEFAULT");
        NetworkStatsAdapter b = process(w);
        install(w, "work.dpc");
        install(1010124, "work.other");
        DevicePolicyManager.sProfileOwners.put(10, admin("work.dpc"));
        INetworkStatsSession ws = b.openSessionForUsageStats(0, "work.dpc");
        eq(access(ws, w), "DEFAULT", "a user-10 profile owner: DEFAULT");
        eq(thrown(() -> ws.getHistoryForUid(MOBILE, 1010124, ALL, NONE, FIELDS)), forbidden(1010124, w),
           "a user-10 profile owner: uid 1010124 forbidden");
        // the level is fixed when the session opens
        NetworkStatsAdapter c = process(10123);
        install(10123, P);
        INetworkStatsSession s0 = c.openSessionForUsageStats(0, P);
        grant(10123, READ_HISTORY);
        eq(access(s0, 10123), "DEFAULT", "the level is fixed at open");
        eq(levelOf(c, P), "DEVICESUMMARY|USER", "a new session sees the new permission");
    }

    static void sessionQueries() throws Exception {
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        INetworkStatsSession s = a.openSessionForUsageStats(0, P);
        String fAll = forbidden(-1, 10123);
        eq(s.getRelevantUids(), new int[0], "getRelevantUids: none");
        eq(thrown(() -> s.getDeviceSummaryForNetwork(MOBILE, 0, HR)), fAll, "DEFAULT: getDeviceSummaryForNetwork refused");
        eq(thrown(() -> s.getSummaryForNetwork(MOBILE, 0, HR)), fAll, "DEFAULT: getSummaryForNetwork refused");
        eq(thrown(() -> s.getHistoryForNetwork(MOBILE, FIELDS)), fAll, "DEFAULT: getHistoryForNetwork refused");
        eq(thrown(() -> s.getHistoryIntervalForNetwork(MOBILE, FIELDS, 0, HR)), fAll, "DEFAULT: getHistoryIntervalForNetwork refused");
        NetworkStats st = s.getSummaryForAllUid(MOBILE, 1000, 5000, false);
        eq(Arrays.asList(st.elapsedRealtime, st.initialSize, st.entries.size()), Arrays.asList(4000L, 24, 0),
           "getSummaryForAllUid: empty, elapsedRealtime end - start, initial size 24");
        st = s.getSummaryForAllUid(MOBILE, 1000, 5000, true);
        eq(Arrays.asList(st.elapsedRealtime, st.initialSize, st.entries.size()), Arrays.asList(4000L, 24, 0),
           "getSummaryForAllUid with tags: the same");
        st = s.getTaggedSummaryForAllUid(MOBILE, 7, 107);
        eq(Arrays.asList(st.elapsedRealtime, st.initialSize, st.entries.size()), Arrays.asList(100L, 24, 0),
           "getTaggedSummaryForAllUid: empty, end - start, 24");
        // Wi-Fi network keys need fine location: every query that takes a template, before any other check
        Map<String, Body> q = new LinkedHashMap<>();
        q.put("getDeviceSummaryForNetwork", () -> s.getDeviceSummaryForNetwork(WIFI, 0, HR));
        q.put("getSummaryForNetwork", () -> s.getSummaryForNetwork(WIFI, 0, HR));
        q.put("getHistoryForNetwork", () -> s.getHistoryForNetwork(WIFI, FIELDS));
        q.put("getHistoryIntervalForNetwork", () -> s.getHistoryIntervalForNetwork(WIFI, FIELDS, 0, HR));
        q.put("getSummaryForAllUid", () -> s.getSummaryForAllUid(WIFI, 0, HR, false));
        q.put("getTaggedSummaryForAllUid", () -> s.getTaggedSummaryForAllUid(WIFI, 0, HR));
        q.put("getHistoryForUid (another uid)", () -> s.getHistoryForUid(WIFI, 10124, ALL, NONE, FIELDS));
        q.put("getHistoryIntervalForUid (another uid, tagged)", () -> s.getHistoryIntervalForUid(WIFI, 10124, ALL, 5, FIELDS, 0, HR));
        q.put("getHistoryForUid (own)", () -> s.getHistoryForUid(WIFI, 10123, ALL, NONE, FIELDS));
        q.put("getSummaryForAllUid (includeTags)", () -> s.getSummaryForAllUid(WIFI, 0, HR, true));
        q.put("getHistoryForUid (own, tagged)", () -> s.getHistoryForUid(WIFI, 10123, ALL, 5, FIELDS));
        q.put("getHistoryForUid (another uid, tagged)", () -> s.getHistoryForUid(WIFI, 10124, ALL, 5, FIELDS));
        q.put("getHistoryIntervalForUid (own, untagged)", () -> s.getHistoryIntervalForUid(WIFI, 10123, ALL, NONE, FIELDS, 0, HR));
        q.put("getHistoryIntervalForUid (own, tagged)", () -> s.getHistoryIntervalForUid(WIFI, 10123, ALL, 5, FIELDS, 0, HR));
        q.put("getHistoryIntervalForUid (another uid, untagged)",
              () -> s.getHistoryIntervalForUid(WIFI, 10124, ALL, NONE, FIELDS, 0, HR));
        for (Map.Entry<String, Body> e : q.entrySet()) {
            eq(thrown(e.getValue()), LOC, "Wi-Fi keys without ACCESS_FINE_LOCATION: " + e.getKey());
        }
        eq(fineNoted(), 0L, "without the permission the FINE_LOCATION op is not noted");
        grant(10123, FINE);
        fineOp(10123, AppOpsManager.MODE_IGNORED);
        eq(thrown(() -> s.getSummaryForAllUid(WIFI, 0, HR, false)), LOC, "fine location held, op ignored: refused");
        for (Map.Entry<String, Body> e : q.entrySet()) {
            eq(thrown(e.getValue()), LOC, "fine location held, op ignored: " + e.getKey());
        }
        fineOp(10123, AppOpsManager.MODE_ERRORED);
        eq(thrown(() -> s.getSummaryForAllUid(WIFI, 0, HR, false)), LOC, "fine location held, op errored: refused, not noteOp's text");
        for (Map.Entry<String, Body> e : q.entrySet()) {
            eq(thrown(e.getValue()), LOC, "fine location held, op errored: " + e.getKey());
        }
        AppOpsManager.sModes.clear();
        AppOpsManager.sNoted.clear();
        eq(thrown(() -> s.getSummaryForAllUid(WIFI, 0, HR, false)), "none", "fine location held, op allowed: the query runs");
        eq(AppOpsManager.sNoted, Arrays.asList("android:fine_location:10123:com.example.app"), "the FINE_LOCATION op is noted for the caller");
        String tagText = "SecurityException: Calling package com.example.app cannot access tag information from a different uid";
        Map<String, String> after = new LinkedHashMap<>();
        after.put("getDeviceSummaryForNetwork", fAll);
        after.put("getSummaryForNetwork", fAll);
        after.put("getHistoryForNetwork", fAll);
        after.put("getHistoryIntervalForNetwork", fAll);
        after.put("getSummaryForAllUid", "none");
        after.put("getTaggedSummaryForAllUid", "none");
        after.put("getHistoryForUid (another uid)", forbidden(10124, 10123));
        after.put("getHistoryIntervalForUid (another uid, tagged)", tagText);
        after.put("getHistoryForUid (own)", "none");
        after.put("getSummaryForAllUid (includeTags)", "none");
        after.put("getHistoryForUid (own, tagged)", "none");
        after.put("getHistoryForUid (another uid, tagged)", forbidden(10124, 10123));
        after.put("getHistoryIntervalForUid (own, untagged)", "none");
        after.put("getHistoryIntervalForUid (own, tagged)", "none");
        after.put("getHistoryIntervalForUid (another uid, untagged)", forbidden(10124, 10123));
        eq(after.keySet(), q.keySet(), "every Wi-Fi query has its answer with fine location");
        for (Map.Entry<String, Body> e : q.entrySet()) {
            eq(thrown(e.getValue()), after.get(e.getKey()), "fine location: " + e.getKey() + " goes on to its next check");
        }
        st = s.getSummaryForAllUid(WIFI, 1000, 5000, true);
        eq(Arrays.asList(st.elapsedRealtime, st.initialSize, st.entries.size()), Arrays.asList(4000L, 24, 0),
           "fine location, getSummaryForAllUid(includeTags): empty, end - start, 24");
        NetworkStatsHistory wh = s.getHistoryForUid(WIFI, 10123, ALL, 5, FIELDS);
        eq(Arrays.asList(wh.bucketDuration, wh.initialSize, wh.fields), Arrays.asList(2 * HR, 0, FIELDS),
           "fine location, own tagged getHistoryForUid: 2 h bucket, whole range");
        wh = s.getHistoryIntervalForUid(WIFI, 10123, ALL, 5, FIELDS, 0, 6 * HR);
        eq(Arrays.asList(wh.bucketDuration, wh.initialSize, wh.fields), Arrays.asList(2 * HR, 3, FIELDS),
           "fine location, own tagged interval history: 3 buckets");
        wh = s.getHistoryIntervalForUid(WIFI, 10123, ALL, NONE, FIELDS, 0, 6 * HR);
        eq(Arrays.asList(wh.bucketDuration, wh.initialSize, wh.fields), Arrays.asList(2 * HR, 3, FIELDS),
           "fine location, own untagged interval history: 3 buckets");
        eq(thrown(() -> s.getSummaryForNetwork(WIFI, 0, HR)), fAll, "with fine location the device check still refuses");
        PERMS.get(10123).remove(FINE);
        AppOpsManager.sNoted.clear();
        eq(thrown(() -> s.getSummaryForAllUid(TEST_NET, 0, HR, false)), "none", "MATCH_TEST: the keys are not checked");
        eq(thrown(() -> s.getHistoryIntervalForUid(TEST_NET, 10123, ALL, 5, FIELDS, 0, HR)), "none", "MATCH_TEST own tagged history");
        eq(thrown(() -> s.getSummaryForNetwork(TEST_NET, 0, HR)), fAll, "MATCH_TEST: the device check still applies");
        eq(fineNoted(), 0L, "MATCH_TEST: no location op");
        // tag rule, uid check
        String tag = "SecurityException: Calling package com.example.app cannot access tag information from a different uid";
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, 10124, ALL, 5, FIELDS, 0, HR)), tag, "tagged interval history of another uid");
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, 10124, ALL, NONE, FIELDS, 0, HR)), forbidden(10124, 10123),
           "untagged interval history of another uid: the uid check");
        eq(thrown(() -> s.getHistoryForUid(MOBILE, 10124, ALL, 5, FIELDS)), forbidden(10124, 10123),
           "getHistoryForUid has no tag rule: the uid check");
        // own uid: empty UID history
        NetworkStatsHistory h = s.getHistoryForUid(MOBILE, 10123, ALL, NONE, FIELDS);
        eq(Arrays.asList(h.bucketDuration, h.initialSize, h.fields, h.size()), Arrays.asList(2 * HR, 0, FIELDS, 0),
           "own getHistoryForUid: 2 h bucket, whole range -> capacity 0, fields, empty");
        h = s.getHistoryForUid(MOBILE, 10123, ALL, 5, FIELDS);
        eq(Arrays.asList(h.bucketDuration, h.initialSize), Arrays.asList(2 * HR, 0), "own tagged getHistoryForUid");
        h = s.getHistoryIntervalForUid(MOBILE, 10123, ALL, 5, FIELDS, 0, 20 * HR);
        eq(Arrays.asList(h.bucketDuration, h.initialSize, h.fields), Arrays.asList(2 * HR, 10, FIELDS),
           "own tagged interval history: 20 h -> 10 buckets");
        h = s.getHistoryIntervalForUid(MOBILE, 10123, ALL, NONE, FIELDS, 0, 400L * 24 * HR);
        eq(h.initialSize, 180 * 12, "interval history capacity capped at 180 days");
        // NSS's tag rule (Binder.getCallingUid()) and its uid check (mCallingUid) both see the sending process: while the
        // app thread serves uid 10124's call, 10124's tagged history is still another uid's, and the app's own is its own
        Binder.sCallingUid = 10124;
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, 10124, ALL, 5, FIELDS, 0, HR)), tag,
           "serving 10124's call: 10124's tagged history is another uid's");
        eq(thrown(() -> s.getHistoryIntervalForUid(MOBILE, 10123, ALL, 5, FIELDS, 0, HR)), "none",
           "serving 10124's call: the app's own tagged history");
        Binder.sCallingUid = 10123;
        eq(thrown(s::close), "none", "close");
        eq(thrown(s::close), "none", "close twice");
        eq(thrown(() -> s.getSummaryForAllUid(null, 0, HR, false)).startsWith("NullPointerException"), true, "null template: NPE");
    }

    static void privilegedSession() throws Exception {
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        grant(10123, READ_HISTORY);
        INetworkStatsSession p = a.openSessionForUsageStats(0, P);
        for (int i = 0; i < 2; i++) {
            NetworkStats d = i == 0 ? p.getSummaryForNetwork(MOBILE, 1000, 1000 + HR) : p.getDeviceSummaryForNetwork(MOBILE, 1000, 1000 + HR);
            String m = i == 0 ? "getSummaryForNetwork" : "getDeviceSummaryForNetwork";
            eq(Arrays.asList(d.elapsedRealtime, d.initialSize, d.entries.size()), Arrays.asList(HR, 1, 1),
               m + ": one entry, elapsedRealtime end - start, initial size 1");
            NetworkStats.Entry e = d.entries.isEmpty() ? new NetworkStats.Entry("x", 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9) : d.entries.get(0);
            eq(Arrays.asList(e.iface, e.uid, e.set, e.tag, e.metered, e.roaming, e.defaultNetwork),
               Arrays.asList(null, -1, -1, 0, -1, -1, -1),
               m + ": IFACE_ALL, UID_ALL, SET_ALL, TAG_NONE, METERED_ALL, ROAMING_ALL, DEFAULT_NETWORK_ALL");
            eq(Arrays.asList(e.rxBytes, e.rxPackets, e.txBytes, e.txPackets, e.operations), Arrays.asList(0L, 0L, 0L, 0L, 0L),
               m + ": all zero");
        }
        NetworkStatsHistory h = p.getHistoryForNetwork(MOBILE, FIELDS);
        eq(Arrays.asList(h.bucketDuration, h.initialSize, h.fields, h.size()), Arrays.asList(HR, 0, FIELDS, 0),
           "getHistoryForNetwork: 1 h bucket, whole range -> 0, fields, empty");
        h = p.getHistoryIntervalForNetwork(MOBILE, FIELDS, 0, 3 * HR);
        eq(Arrays.asList(h.bucketDuration, h.initialSize, h.fields), Arrays.asList(HR, 3, FIELDS), "getHistoryIntervalForNetwork: 3 buckets");
        h = p.getHistoryForUid(MOBILE, 10124, ALL, NONE, FIELDS);
        eq(Arrays.asList(h.bucketDuration, h.initialSize), Arrays.asList(2 * HR, 0), "a same-user uid's history: 2 h bucket");
        eq(p.getRelevantUids(), new int[0], "privileged getRelevantUids: none");
    }

    static void noContext() throws Exception {
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        grant(10123, READ_HISTORY);
        ActivityThread.sCurrentApplication = null;
        ActivityThread at = new ActivityThread();
        at.mSystemContext = APP;
        ActivityThread.sCurrentActivityThread = at;
        eq(levelOf(a, P), "DEVICESUMMARY|USER", "no application yet: the system context answers");
        ActivityThread.sCurrentActivityThread = null;
        eq(thrown(() -> a.incrementOperationCount(10999, 5, 1)),
           "SecurityException: NetworkStats: requires android.permission.UPDATE_DEVICE_STATS (no context to check against)",
           "no context: enforcement refuses");
        eq(thrown(() -> a.openSessionForUsageStats(0, P)), "SecurityException: com.example.app does not belong to uid 10123",
           "no context: no package resolves");
        eq(access(a.openSession(), 10123), "DEFAULT", "no context: openSession is DEFAULT");
    }

    static void partialLines() throws Exception {
        NetworkStatsAdapter a = process(10123);
        install(10123, P);
        DataUsageRequest req = new DataUsageRequest(1, MOBILE, 1024);
        for (int i = 0; i < 2; i++) {
            a.getTotalStats();
            a.getMobileIfaces();
            a.openSession();
            a.openSessionForUsageStats(0, P);
            thrown(() -> a.getDataLayerSnapshotForUid(10123));
            thrown(() -> a.registerUsageCallback(P, req, CB));
        }
        eq(partials("traffic counters are not bridged"), 1, "[PARTIAL] counters once");
        eq(partials("mobile interfaces are not tracked"), 1, "[PARTIAL] mobile ifaces once");
        eq(partials("sessions read empty collections"), 1, "[PARTIAL] sessions once");
        eq(partials("getDataLayerSnapshotForUid needs recorded network usage history"), 1, "[PARTIAL] snapshot once");
        eq(partials("registerUsageCallback needs recorded network usage history"), 1, "[PARTIAL] callback once");
        eq(partials(""), 5, "five [PARTIAL] lines in all, tagged OH_NetStatsAdapter");
    }
}
'''

# ---- stubs of the Android platform the adapter imports (state fields marked "test control" are the fake) ----
STUBS = {
    'android/os/Process.java': '''package android.os;
public class Process {
    public static final int ROOT_UID = 0;
    public static final int SYSTEM_UID = 1000;
    public static final int MEDIA_UID = 1013;
    public static final int AUDIOSERVER_UID = 1041;
    public static final int CAMERASERVER_UID = 1047;
    public static final int SHELL_UID = 2000;
    public static int sMyUid = 10123;   // test control
    public static int sMyPid = 1234;    // test control
    public static int myUid() { return sMyUid; }
    public static int myPid() { return sMyPid; }
}
''',
    'android/os/Binder.java': '''package android.os;
public class Binder implements IBinder {
    public static int sCallingUid = 10123, sCallingPid = 4321;   // test control: the calling identity
    public static int getCallingUid() { return sCallingUid; }
    public static int getCallingPid() { return sCallingPid; }
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException { return false; }
    /** Test control: an incoming transaction from (callingUid, callingPid), as IPCThreadState delivers one: the calling
     *  identity is the sender's for the call's duration, then restored. */
    public static boolean deliver(Binder target, int callingUid, int callingPid, int code, Parcel data, Parcel reply)
            throws RemoteException {
        int uid = sCallingUid, pid = sCallingPid;
        sCallingUid = callingUid;
        sCallingPid = callingPid;
        try {
            return target.onTransact(code, data, reply, 0);
        } finally {
            sCallingUid = uid;
            sCallingPid = pid;
        }
    }
}
''',
    'android/os/IBinder.java': 'package android.os;\npublic interface IBinder {\n    int FIRST_CALL_TRANSACTION = 0x00000001;\n}\n',
    'android/os/Parcel.java': '''package android.os;
/** Test model of a transaction's payload: the generated Stub.onTransact reads args and writes result. */
public final class Parcel {
    public final Object[] args;
    public Object result;
    public Parcel(Object... args) { this.args = args; }
}
''',
    # Netstats runs the real router with unrelated GMS routes closed.
    'adapter/core/GmsM403Flags.java': '''package adapter.core;
public final class GmsM403Flags {
    public static boolean content() { return false; }
}
''',
    'adapter/core/OHEnvironment.java': '''package adapter.core;
public final class OHEnvironment {
    static final ThreadLocal<Boolean> sSystemContextBootstrap = new ThreadLocal<>();
    static void ensureSystemContext() { }
    static void logCauseChain(String tag, String what, Throwable t) { AdapterLog.LINES.add(tag + ": " + what + ": " + t); }
}
''',
    'android/os/ServiceWithMetadata.java': '''package android.os;
public class ServiceWithMetadata {
    public IBinder service;
    public boolean isLazyService = false;
}
''',
    'android/os/Service.java': '''package android.os;
/** AIDL union Service { ServiceWithMetadata serviceWithMetadata; IBinder accessor; } as the AIDL compiler emits it. */
public final class Service {
    public static final int serviceWithMetadata = 0, accessor = 1;
    private final int mTag;
    private final Object mValue;
    private Service(int tag, Object value) { mTag = tag; mValue = value; }
    public static Service serviceWithMetadata(ServiceWithMetadata v) { return new Service(serviceWithMetadata, v); }
    public static Service accessor(IBinder v) { return new Service(accessor, v); }
    public int getTag() { return mTag; }
    public ServiceWithMetadata getServiceWithMetadata() {
        if (mTag != serviceWithMetadata) throw new IllegalStateException("bad access: accessor, serviceWithMetadata is not the tag");
        return (ServiceWithMetadata) mValue;
    }
}
''',
    'android/os/ConnectionInfo.java': 'package android.os;\npublic class ConnectionInfo {}\n',
    'android/os/ServiceDebugInfo.java': 'package android.os;\npublic class ServiceDebugInfo {}\n',
    'android/os/IServiceCallback.java': 'package android.os;\npublic interface IServiceCallback {}\n',
    'android/os/IClientCallback.java': 'package android.os;\npublic interface IClientCallback {}\n',
    'android/os/RemoteException.java': 'package android.os;\npublic class RemoteException extends Exception {}\n',
    'android/os/UserHandle.java': '''package android.os;
public final class UserHandle {
    public static final int PER_USER_RANGE = 100000;
    public static final int USER_SYSTEM = 0;
    public static int getUserId(int uid) { return uid / PER_USER_RANGE; }
    public static int getAppId(int uid) { return uid % PER_USER_RANGE; }
    public static int myUserId() { return getUserId(Process.myUid()); }
}
''',
    'android/os/SystemClock.java': '''package android.os;
public final class SystemClock {
    public static long sElapsedRealtime = 987654321L;   // test control
    public static long elapsedRealtime() { return sElapsedRealtime; }
}
''',
    'android/content/Context.java': '''package android.content;
public abstract class Context {
    public abstract int checkPermission(String permission, int pid, int uid);
    public abstract int checkCallingOrSelfPermission(String permission);
    public abstract void enforceCallingOrSelfPermission(String permission, String message);
    public abstract android.content.pm.PackageManager getPackageManager();
    public abstract <T> T getSystemService(Class<T> serviceClass);
}
''',
    'android/content/ComponentName.java': '''package android.content;
public final class ComponentName {
    private final String mPackage, mClass;
    public ComponentName(String pkg, String cls) { mPackage = pkg; mClass = cls; }
    public String getPackageName() { return mPackage; }
    public String getClassName() { return mClass; }
}
''',
    'android/content/pm/PackageManager.java': '''package android.content.pm;
public abstract class PackageManager {
    public static final int PERMISSION_GRANTED = 0;
    public static final int PERMISSION_DENIED = -1;
    public static class NameNotFoundException extends Exception {
        public NameNotFoundException() {}
        public NameNotFoundException(String name) { super(name); }
    }
    public abstract int getPackageUidAsUser(String packageName, int userId) throws NameNotFoundException;
}
''',
    'android/app/Application.java': 'package android.app;\npublic abstract class Application extends android.content.Context {}\n',
    'android/app/ActivityThread.java': '''package android.app;
public final class ActivityThread {
    public static Application sCurrentApplication;           // test control
    public static ActivityThread sCurrentActivityThread;     // test control
    public android.content.Context mSystemContext;           // test control
    public static Application currentApplication() { return sCurrentApplication; }
    public static ActivityThread currentActivityThread() { return sCurrentActivityThread; }
    public android.content.Context getSystemContext() { return mSystemContext; }
}
''',
    'android/app/AppOpsManager.java': '''package android.app;
import java.util.*;
public class AppOpsManager {
    public static final int MODE_ALLOWED = 0;
    public static final int MODE_IGNORED = 1;
    public static final int MODE_ERRORED = 2;
    public static final int MODE_DEFAULT = 3;
    public static final String OPSTR_FINE_LOCATION = "android:fine_location";
    public static final String OPSTR_GET_USAGE_STATS = "android:get_usage_stats";
    public static final Map<String, Integer> sModes = new HashMap<>();   // test control: "op:uid" -> mode
    public static final List<String> sNoted = new ArrayList<>();         // "op:uid:package", in order
    // AppOpInfo: FINE_LOCATION defaults to MODE_ALLOWED, GET_USAGE_STATS to the Builder's MODE_DEFAULT
    private static int defaultMode(String op) { return op.equals(OPSTR_FINE_LOCATION) ? MODE_ALLOWED : MODE_DEFAULT; }
    private static String simpleName(String op) {
        return op.equals(OPSTR_FINE_LOCATION) ? "FINE_LOCATION" : op.equals(OPSTR_GET_USAGE_STATS) ? "GET_USAGE_STATS" : op;
    }
    public static String resolvePackageName(int uid, String packageName) {
        if (uid == android.os.Process.ROOT_UID) {
            return "root";
        } else if (uid == android.os.Process.SHELL_UID) {
            return "com.android.shell";
        } else if (uid == android.os.Process.MEDIA_UID) {
            return "media";
        } else if (uid == android.os.Process.AUDIOSERVER_UID) {
            return "audioserver";
        } else if (uid == android.os.Process.CAMERASERVER_UID) {
            return "cameraserver";
        } else if (uid == android.os.Process.SYSTEM_UID && packageName == null) {
            return "android";
        }
        return packageName;
    }
    // The product's app-op adapter (AppOpsManagerAdapter.gate -> nativeVerifyAccessToken): any package is accepted,
    // null or another uid's, and the mode is the uid's (R-ADP-109).  AppOpsService answers MODE_IGNORED for an app
    // uid's null package and MODE_ERRORED for a package the uid does not own; the netstats binding must make both
    // checks itself, so this fake does neither.
    public int noteOp(String op, int uid, String packageName, String attributionTag, String message) {
        final int mode = noteOpNoThrow(op, uid, packageName, attributionTag, message);
        if (mode == MODE_ERRORED) {
            throw new SecurityException(packageName + " from uid " + uid + " not allowed to perform " + simpleName(op));
        }
        return mode;
    }
    public int noteOpNoThrow(String op, int uid, String packageName, String attributionTag, String message) {
        sNoted.add(op + ":" + uid + ":" + packageName);
        Integer m = sModes.get(op + ":" + uid);
        return m != null ? m : defaultMode(op);
    }
}
''',
    'android/app/admin/DevicePolicyManager.java': '''package android.app.admin;
import android.content.ComponentName;
import android.os.UserHandle;
import java.util.*;
/** DevicePolicyManagerService as this process sees it: its binder calls arrive with the process's uid. */
public class DevicePolicyManager {
    public static ComponentName sDeviceOwner;                                   // test control
    public static int sDeviceOwnerUserId = UserHandle.USER_SYSTEM;              // test control
    public static final Map<Integer, ComponentName> sProfileOwners = new HashMap<>();   // test control: user -> owner
    private final int mContextUserId;
    public DevicePolicyManager(int contextUserId) { mContextUserId = contextUserId; }
    /** DPMS getDeviceOwnerComponent(callingUserOnly = true): none unless the calling user is the owner's. */
    public ComponentName getDeviceOwnerComponentOnCallingUser() {
        if (sDeviceOwner == null || UserHandle.myUserId() != sDeviceOwnerUserId) return null;
        return sDeviceOwner;
    }
    /** getProfileOwnerAsUser(mContext.getUserId()). */
    public ComponentName getProfileOwner() { return sProfileOwners.get(mContextUserId); }
}
''',
    'android/telephony/TelephonyManager.java': '''package android.telephony;
import java.util.*;
public class TelephonyManager {
    public static final int CARRIER_PRIVILEGE_STATUS_HAS_ACCESS = 1;
    public static final int CARRIER_PRIVILEGE_STATUS_NO_ACCESS = 0;
    public static final Map<String, Integer> sStatus = new HashMap<>();   // test control
    public static boolean sRefuse;                                       // test control: the caller lacks the permission
    public int checkCarrierPrivilegesForPackageAnyPhone(String packageName) {
        if (sRefuse) {
            throw new SecurityException("checkCarrierPrivilegesForPackageAnyPhone: Neither user "
                    + android.os.Process.myUid() + " nor current process has "
                    + "android.permission.READ_PRIVILEGED_PHONE_STATE.");
        }
        Integer s = sStatus.get(packageName);
        return s == null ? CARRIER_PRIVILEGE_STATUS_NO_ACCESS : s;
    }
}
''',
    'android/net/NetworkStats.java': '''package android.net;
import java.util.*;
public final class NetworkStats {
    public static final String IFACE_ALL = null;
    public static final int UID_ALL = -1;
    public static final int SET_ALL = -1;
    public static final int TAG_NONE = 0;
    public static final int METERED_ALL = -1;
    public static final int ROAMING_ALL = -1;
    public static final int DEFAULT_NETWORK_ALL = -1;
    public final long elapsedRealtime;   // recorded
    public final int initialSize;        // recorded
    public final List<Entry> entries = new ArrayList<>();
    public NetworkStats(long elapsedRealtime, int initialSize) {
        this.elapsedRealtime = elapsedRealtime;
        this.initialSize = initialSize;
    }
    public NetworkStats insertEntry(Entry entry) { entries.add(entry); return this; }
    public static class Entry {
        public String iface;
        public int uid, set, tag, metered, roaming, defaultNetwork;
        public long rxBytes, rxPackets, txBytes, txPackets, operations;
        public Entry(String iface, int uid, int set, int tag, int metered, int roaming, int defaultNetwork,
                long rxBytes, long rxPackets, long txBytes, long txPackets, long operations) {
            this.iface = iface; this.uid = uid; this.set = set; this.tag = tag; this.metered = metered;
            this.roaming = roaming; this.defaultNetwork = defaultNetwork; this.rxBytes = rxBytes;
            this.rxPackets = rxPackets; this.txBytes = txBytes; this.txPackets = txPackets; this.operations = operations;
        }
    }
}
''',
    'android/net/NetworkStatsHistory.java': '''package android.net;
public class NetworkStatsHistory {
    public final long bucketDuration;   // recorded
    public final int initialSize;       // recorded
    public final int fields;            // recorded
    public NetworkStatsHistory(long bucketDuration, int initialSize, int fields) {
        this.bucketDuration = bucketDuration;
        this.initialSize = initialSize;
        this.fields = fields;
    }
    public int size() { return 0; }
}
''',
    'android/net/NetworkTemplate.java': '''package android.net;
import java.util.Set;
public final class NetworkTemplate {
    public static final int MATCH_MOBILE = 1;
    public static final int MATCH_WIFI = 4;
    public static final int MATCH_TEST = 11;
    private final int mMatchRule;
    private final Set<String> mWifiNetworkKeys;
    public NetworkTemplate(int matchRule, Set<String> wifiNetworkKeys) {   // the test's way in (AOSP: Builder)
        mMatchRule = matchRule;
        mWifiNetworkKeys = wifiNetworkKeys;
    }
    public int getMatchRule() { return mMatchRule; }
    public Set<String> getWifiNetworkKeys() { return mWifiNetworkKeys; }
}
''',
    'android/net/DataUsageRequest.java': '''package android.net;
public final class DataUsageRequest {
    public final int requestId;
    public final NetworkTemplate template;
    public final long thresholdInBytes;
    public DataUsageRequest(int requestId, NetworkTemplate template, long thresholdInBytes) {
        this.requestId = requestId;
        this.template = template;
        this.thresholdInBytes = thresholdInBytes;
    }
}
''',
    'android/net/Network.java': 'package android.net;\npublic class Network {}\n',
    'android/net/NetworkStateSnapshot.java': 'package android.net;\npublic final class NetworkStateSnapshot {}\n',
    'android/net/UnderlyingNetworkInfo.java': 'package android.net;\npublic final class UnderlyingNetworkInfo {}\n',
    'android/net/netstats/provider/INetworkStatsProvider.java':
        'package android.net.netstats.provider;\npublic interface INetworkStatsProvider {}\n',
    'android/net/netstats/provider/INetworkStatsProviderCallback.java':
        'package android.net.netstats.provider;\npublic interface INetworkStatsProviderCallback {}\n',
    'android/net/connectivity/android/net/netstats/IUsageCallback.java':
        'package android.net.connectivity.android.net.netstats;\npublic interface IUsageCallback {}\n',
    'android/net/connectivity/android/net/netstats/StatsResult.java': '''package android.net.connectivity.android.net.netstats;
public final class StatsResult {
    public final long rxBytes, rxPackets, txBytes, txPackets;
    public StatsResult(long rxBytes, long rxPackets, long txBytes, long txPackets) {
        this.rxBytes = rxBytes; this.rxPackets = rxPackets; this.txBytes = txBytes; this.txPackets = txPackets;
    }
}
''',
    'android/net/connectivity/android/net/netstats/TrafficStatsRateLimitCacheConfig.java':
        '''package android.net.connectivity.android.net.netstats;
public final class TrafficStatsRateLimitCacheConfig {
    public final boolean isCacheEnabled;
    public final int expiryDurationMs;
    public final int maxEntries;
    private TrafficStatsRateLimitCacheConfig(boolean e, int x, int m) { isCacheEnabled = e; expiryDurationMs = x; maxEntries = m; }
    public static final class Builder {
        private boolean e;
        private int x, m;
        public Builder setIsCacheEnabled(boolean v) { e = v; return this; }
        public Builder setExpiryDurationMs(int v) { x = v; return this; }
        public Builder setMaxEntries(int v) { m = v; return this; }
        public TrafficStatsRateLimitCacheConfig build() { return new TrafficStatsRateLimitCacheConfig(e, x, m); }
    }
}
''',
    'adapter/core/AdapterLog.java': '''package adapter.core;
import java.util.*;
public final class AdapterLog {
    public static final List<String> LINES = new ArrayList<>();   // recorded: "tag: message"
    public static void w(String tag, String msg) { LINES.add(tag + ": " + msg); }
    public static void i(String tag, String msg) { }
    public static void e(String tag, String msg) { LINES.add(tag + ": " + msg); }
    public static void partial(String tag, String msg) { }
}
''',
}

CONN = 'packages/modules/Connectivity/'
NSS = CONN + 'service-t/src/com/android/server/net/NetworkStatsService.java'
NSA = CONN + 'framework-t/src/android/net/NetworkStatsAccess.java'
NSC = CONN + 'framework-t/src/android/net/NetworkStatsCollection.java'
LPC = CONN + 'staticlibs/framework/com/android/net/module/util/LocationPermissionChecker.java'
PU = CONN + 'staticlibs/framework/com/android/net/module/util/PermissionUtils.java'
SERVICE_AIDL = CONN + 'framework-t/src/android/net/INetworkStatsService.aidl'
SESSION_AIDL = CONN + 'framework-t/src/android/net/INetworkStatsSession.aidl'
NS_JAVA = CONN + 'framework-t/src/android/net/NetworkStats.java'
NSH_JAVA = CONN + 'framework-t/src/android/net/NetworkStatsHistory.java'
NT_JAVA = CONN + 'framework-t/src/android/net/NetworkTemplate.java'
DUR_JAVA = CONN + 'framework-t/src/android/net/DataUsageRequest.java'
STATS_RESULT = CONN + 'framework-t/src/android/net/netstats/StatsResult.aidl'
CACHE_CONFIG = CONN + 'framework-t/src/android/net/netstats/TrafficStatsRateLimitCacheConfig.aidl'
USER_HANDLE = 'frameworks/base/core/java/android/os/UserHandle.java'
PROCESS = 'frameworks/base/core/java/android/os/Process.java'
APP_OPS = 'frameworks/base/core/java/android/app/AppOpsManager.java'
APP_OP_INFO = 'frameworks/base/core/java/android/app/AppOpInfo.java'
PM = 'frameworks/base/core/java/android/content/pm/PackageManager.java'
CONTEXT_IMPL = 'frameworks/base/core/java/android/app/ContextImpl.java'
AM = 'frameworks/base/core/java/android/app/ActivityManager.java'
DPM = 'frameworks/base/core/java/android/app/admin/DevicePolicyManager.java'
DPMS = 'frameworks/base/services/devicepolicy/java/com/android/server/devicepolicy/DevicePolicyManagerService.java'
TM = 'frameworks/base/telephony/java/android/telephony/TelephonyManager.java'
IPC_THREAD_STATE = 'frameworks/native/libs/binder/IPCThreadState.cpp'
IBINDER = 'frameworks/base/core/java/android/os/IBinder.java'
SM_AIDL = 'frameworks/native/libs/binder/aidl/android/os/IServiceManager.aidl'
SERVICE_UNION = 'frameworks/native/libs/binder/aidl/android/os/Service.aidl'
SWM_AIDL = 'frameworks/native/libs/binder/aidl/android/os/ServiceWithMetadata.aidl'
SERVICE_MANAGER = 'frameworks/base/core/java/android/os/ServiceManager.java'
BINDER = 'frameworks/base/core/java/android/os/Binder.java'
APP_OPS_SERVICE = 'frameworks/base/services/core/java/com/android/server/appop/AppOpsService.java'

# The jarjar'd connectivity module names these AIDL types under its prefix (see the adapter's imports).
JARJAR = {'android.net.netstats.' + n: 'android.net.connectivity.android.net.netstats.' + n
          for n in ('IUsageCallback', 'StatsResult', 'TrafficStatsRateLimitCacheConfig')}


def aidl_interface(text):
    """An AOSP AIDL interface as Java: the interface (each method throws RemoteException) and its abstract Stub,
    whose abstract method set is therefore exactly the AIDL's; the Stub numbers the transactions in AIDL order from
    FIRST_CALL_TRANSACTION and its onTransact dispatches them, as the AIDL compiler's does (the payload is the test's
    Parcel model, not real marshalling).  Returns (java, {method: arity})."""
    src = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    src = re.sub(r'@\w+(\s*\([^()]*\))?', '', src)
    pkg = re.search(r'^\s*package ([\w.]+);', src, re.M).group(1)
    imports = {n.rsplit('.', 1)[1]: JARJAR.get(n, n) for n in re.findall(r'^\s*import ([\w.]+);', src, re.M)}
    name = re.search(r'\binterface (\w+)', src).group(1)
    body = src[src.index('{', src.index('interface ' + name)) + 1:src.rindex('}')]
    nested = []
    for pname, fields in re.findall(r'parcelable (\w+)\s*\{([^}]*)\}', body):
        imports[pname] = '%s.%s.%s' % (pkg, name, pname)
        nested.append((pname, [f.split() for f in fields.split(';') if f.strip()]))
    body = re.sub(r'parcelable \w+\s*\{[^}]*\}', '', body)

    def resolve(t):
        base, arr = re.fullmatch(r'([\w.]+)((?:\[\])*)', t).groups()
        if base in ('void', 'int', 'long', 'boolean', 'byte', 'char', 'float', 'double', 'String') or '.' in base:
            return base + arr
        return imports.get(base, pkg + '.' + base) + arr

    methods, lines, cases = {}, [], []
    for decl in body.split(';'):
        decl = ' '.join(decl.split())
        if not decl or decl.startswith('const '):
            continue
        ret, mname, params = re.fullmatch(r'(?:oneway )?([\w.\[\]]+) (\w+) ?\((.*)\)', decl).groups()
        ps = []
        for p in filter(None, (x.strip() for x in params.split(','))):
            t, n = re.sub(r'^(in|out|inout) ', '', p).rsplit(' ', 1)
            ps.append(resolve(t) + ' ' + n)
        methods[mname] = len(ps)
        lines.append('    %s %s(%s) throws android.os.RemoteException;' % (resolve(ret), mname, ', '.join(ps)))
        call = '%s(%s)' % (mname, ', '.join('(%s) data.args[%d]' % (p.rsplit(' ', 1)[0], k) for k, p in enumerate(ps)))
        cases.append('                case TRANSACTION_%s: %s; return true;' % (
            mname, call if resolve(ret) == 'void' else 'reply.result = ' + call))
    codes = ''.join('        public static final int TRANSACTION_%s = android.os.IBinder.FIRST_CALL_TRANSACTION + %d;\n'
                    % (m, k) for k, m in enumerate(methods))
    lines += ['    public static class %s {\n%s    }' % (pn, ''.join('        public %s %s;\n' % (resolve(t), f) for t, f in fs))
              for pn, fs in nested]
    java = ('package %s;\n\npublic interface %s {\n%s\n\n    abstract class Stub extends android.os.Binder implements %s {\n'
            '%s        @Override\n        public boolean onTransact(int code, android.os.Parcel data, android.os.Parcel reply, '
            'int flags)\n                throws android.os.RemoteException {\n            switch (code) {\n%s\n            }\n'
            '            return super.onTransact(code, data, reply, flags);\n        }\n    }\n}\n'
            % (pkg, name, '\n'.join(lines), name, codes, '\n'.join(cases)))
    return java, methods


# Every INetworkStatsService / INetworkStatsSession method, as the adapter test drives it (pinned to the AIDL sets).
SERVICE_METHODS = {'openSession': 0, 'openSessionForUsageStats': 2, 'getDataLayerSnapshotForUid': 1,
                   'getUidStatsForTransport': 1, 'getMobileIfaces': 0, 'incrementOperationCount': 3,
                   'notifyNetworkStatus': 4, 'forceUpdate': 0, 'registerUsageCallback': 3, 'unregisterUsageRequest': 1,
                   'getUidStats': 1, 'getIfaceStats': 1, 'getTotalStats': 0, 'registerNetworkStatsProvider': 2,
                   'noteUidForeground': 2, 'advisePersistThreshold': 1, 'setStatsProviderWarningAndLimitAsync': 3,
                   'getRateLimitCacheConfig': 0}
SESSION_METHODS = {'getDeviceSummaryForNetwork': 3, 'getSummaryForNetwork': 3, 'getHistoryForNetwork': 2,
                   'getHistoryIntervalForNetwork': 4, 'getSummaryForAllUid': 4, 'getTaggedSummaryForAllUid': 3,
                   'getHistoryForUid': 5, 'getHistoryIntervalForUid': 7, 'getRelevantUids': 0, 'close': 0}


def build_stubs(aosp, td):
    """Writes and compiles the platform stubs once; returns (classes dir, failures)."""
    src = td / 'stubsrc'
    fails = []
    for rel, text in STUBS.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text(text)
    java, _ = aidl_interface((aosp / SM_AIDL).read_text())
    (src / 'android/os/IServiceManager.java').write_text(java)
    for aidl, want, kind in ((SERVICE_AIDL, SERVICE_METHODS, 'INetworkStatsService'),
                             (SESSION_AIDL, SESSION_METHODS, 'INetworkStatsSession')):
        java, methods = aidl_interface((aosp / aidl).read_text())
        (src / ('android/net/%s.java' % kind)).write_text(java)
        if methods != want:
            fails.append('FAIL pin %s.aidl: methods/arity %s, the test drives %s' % (kind, sorted(methods.items()),
                                                                                    sorted(want.items())))
        for m in want:
            if not re.search(r'[.:]%s\b' % m, ADAPTER_TEST):
                fails.append('FAIL test: %s.%s is not driven' % (kind, m))
    cls = td / 'stubcls'
    r = subprocess.run([str(jdk_bin(aosp) / 'javac'), '-J-XX:TieredStopAtLevel=1', '-nowarn', '-d', str(cls)]
                       + [str(p) for p in src.rglob('*.java')], capture_output=True, text=True)
    if r.returncode:
        fails.append('FAIL javac stubs:\n' + r.stderr[-3000:])
    return cls, fails


SUMMARY = re.compile(r'^passed=(\d+) failed=(\d+)$', re.M)


def classify(rc, stdout, stderr=''):
    """The verdict of one JVM run of the test: (fails, passed, kind), kind as run() documents it.  A failure counts as
    behavioural only when the JVM completed normally: exactly one summary line, as many FAIL lines as it reports, and
    rc 1 when it reports failures (0 when none).  Anything else is 'error', whatever FAIL lines it printed."""
    asserts = [l for l in stdout.splitlines() if l.startswith('FAIL')]
    sums = SUMMARY.findall(stdout)
    completed = (len(sums) == 1 and int(sums[0][1]) == len(asserts)
                 and rc == (1 if int(sums[0][1]) else 0))
    if not completed:
        return asserts + ['FAIL java: no normal completion: rc=%d, %d summary lines, %d FAIL lines %s' % (
            rc, len(sums), len(asserts), stderr[-500:])], 0, 'error'
    return asserts, int(sums[0][0]), ('behaviour' if asserts else 'ok')


# The harness's own verdicts (#215 self-review: a failed JVM printing a clean summary must not pass).
CLASSIFY_CASES = [
    (0, 'passed=346 failed=0\n', 'ok'),
    (127, 'passed=346 failed=0\n', 'error'),
    (1, 'passed=346 failed=0\n', 'error'),
    (0, '', 'error'),
    (0, 'passed=3 failed=0\npassed=3 failed=0\n', 'error'),
    (1, 'FAIL  x\npassed=345 failed=1\n', 'behaviour'),
    (0, 'FAIL  x\npassed=345 failed=1\n', 'error'),
    (1, 'FAIL  x\npassed=345 failed=2\n', 'error'),
    (134, 'FAIL  x\n', 'error'),
    (127, 'FAIL  route: netstats\npassed=345 failed=1\n', 'error'),
    (1, 'FAIL  route: netstats\n', 'error'),
]


def run(root, aosp, stubcls):
    """Compiles the real NetStatsLogic + NetworkStatsAdapter of `root` with the tests against the stubs and runs them.

    Returns (fails, passed, kind).  kind: 'ok' (rc 0, exactly one summary line, failed=0, no FAIL line); 'nocompile'
    (javac refused the sources); 'behaviour' (the JVM completed normally -- one summary line counting its FAIL lines,
    rc 1 -- and an assertion failed, the route probe's included); 'error' (anything else: a crash, a timeout, a
    missing or inconsistent summary, an unexpected exit code), never a kill."""
    jb = jdk_bin(aosp)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        d = td / 'adapter/netstats'
        d.mkdir(parents=True)
        shutil.copy(root / LOGIC, d / 'NetStatsLogic.java')
        shutil.copy(root / ADAPTER, d / 'NetworkStatsAdapter.java')
        (d / 'NetStatsHostTest.java').write_text(LOGIC_TEST)
        (d / 'NetStatsAdapterHostTest.java').write_text(ADAPTER_TEST)
        (td / 'adapter/core').mkdir(parents=True)
        shutil.copy(root / SM, td / 'adapter/core/OHServiceManager.java')
        r = subprocess.run([str(jb / 'javac'), '-J-XX:TieredStopAtLevel=1', '-nowarn', '-cp', str(stubcls),
                            '-d', str(td / 'cls')] + [str(p) for p in sorted(td.rglob('*.java'))],
                           capture_output=True, text=True)
        if r.returncode:
            return ['FAIL javac:\n' + r.stderr[-2000:]], 0, 'nocompile'
        try:
            r = subprocess.run([str(jb / 'java')] + FAST + ['-cp', '%s%s%s' % (td / 'cls', os.pathsep, stubcls),
                               'adapter.netstats.NetStatsHostTest'], capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            return ['FAIL java: timeout'], 0, 'error'
    return classify(r.returncode, r.stdout, r.stderr)


# (file, verbatim AOSP 17 text) the session logic follows.
AOSP_PINS = [
    (NSS, 'return openSessionInternal(flags, callingPackage);'),
    (NSS, 'private final @NetworkStatsAccess.Level int mAccessLevel = checkAccessLevel(\n                    callingPackage);'),
    (NSS, 'return getUidComplete().getRelevantUids(mAccessLevel);'),
    (NSS, 'mXtStatsCached.getHistory(template, augmentPlan,\n                    UID_ALL, SET_ALL, TAG_NONE, fields, start, end, accessLevel, callingUid);'),
    (NSS, 'final NetworkStats stats = new NetworkStats(end - start, 1);\n'
          '        stats.insertEntry(new NetworkStats.Entry(IFACE_ALL, UID_ALL, SET_ALL, TAG_NONE,\n'
          '                METERED_ALL, ROAMING_ALL, DEFAULT_NETWORK_ALL, entry.rxBytes, entry.rxPackets,'),
    (NSS, '                } else if (uid == Binder.getCallingUid()) {'),
    (NSS, 'throw new SecurityException("Calling package " + mCallingPackage\n'
          '                            + " cannot access tag information from a different uid");'),
    (NSS, 'if (!template.getWifiNetworkKeys().isEmpty() && template.getMatchRule() != MATCH_TEST) {'),
    (NSS, 'false /* coarseForTargetSdkLessThanQ */'),
    (NSS, 'throw new SecurityException("Access fine location is required when querying"\n'
          '                        + " with wifi network keys, make sure the app has the necessary"\n'
          '                        + "permissions and the location toggle is on.");'),
    (NSS, 'return new Config(HOUR_IN_MILLIS, 15 * DAY_IN_MILLIS, 90 * DAY_IN_MILLIS);'),
    (NSS, 'return new Config(2 * HOUR_IN_MILLIS, 15 * DAY_IN_MILLIS, 90 * DAY_IN_MILLIS);'),
    (NSS, 'return new Config(2 * HOUR_IN_MILLIS, 5 * DAY_IN_MILLIS, 15 * DAY_IN_MILLIS);'),
    (NSA, 'if (appId == Process.SYSTEM_UID) {'),
    (NSA, 'if (mode == AppOpsManager.MODE_DEFAULT) {'),
    (NSA, 'return uid == android.os.Process.SYSTEM_UID || uid == UID_REMOVED\n'
          '                        || uid == UID_TETHERING || uid == UID_ALL\n'
          '                        || userId == callerUserId;'),
    (NSA, 'return uid == callerUid;'),
    (NSC, 'throw new SecurityException("Network stats history of uid " + uid\n'
          '                    + " is forbidden for caller " + callerUid);'),
    (NSC, '((end - start) / mBucketDurationMillis), 0,\n'
          '                (180 * DateUtils.DAY_IN_MILLIS) / mBucketDurationMillis);'),
    (NSC, 'final NetworkStats stats = new NetworkStats(end - start, 24);'),
    (LPC, 'return mAppOpsManager.noteOp(op, uid, pkgName, featureId, message)\n                  == AppOpsManager.MODE_ALLOWED;'),
    (LPC, 'return mContext.checkPermission(permissionType, -1, uid);'),
    (USER_HANDLE, 'return of(getUserId(uid));'),
    (USER_HANDLE, 'return uid / PER_USER_RANGE;'),
    (USER_HANDLE, 'return uid % PER_USER_RANGE;'),
    (USER_HANDLE, 'public static final int PER_USER_RANGE = 100000;'),
]

# The stubs' constants and the platform behaviour the fakes reproduce, AOSP 17 verbatim.
STUB_PINS = [
    (NS_JAVA, '@Nullable public static final String IFACE_ALL = null;'),
    (NS_JAVA, 'public static final int UID_ALL = -1;'),
    (NS_JAVA, 'public static final int SET_ALL = -1;'),
    (NS_JAVA, 'public static final int TAG_NONE = 0;'),
    (NS_JAVA, 'public static final int METERED_ALL = -1;'),
    (NS_JAVA, 'public static final int ROAMING_ALL = -1;'),
    (NS_JAVA, 'public static final int DEFAULT_NETWORK_ALL = -1;'),
    (NS_JAVA, 'public NetworkStats(long elapsedRealtime, int initialSize) {'),
    (NS_JAVA, 'public Entry(@Nullable String iface, int uid, @State int set, int tag,\n'
              '                @Meteredness int metered, @Roaming int roaming, @DefaultNetwork int defaultNetwork,\n'
              '                long rxBytes, long rxPackets, long txBytes, long txPackets, long operations) {'),
    (NSH_JAVA, 'public NetworkStatsHistory(long bucketDuration, int initialSize, int fields) {'),
    (NT_JAVA, 'public static final int MATCH_MOBILE = 1;'),
    (NT_JAVA, 'public static final int MATCH_WIFI = 4;'),
    (NT_JAVA, 'public static final int MATCH_TEST = 11;'),
    (NT_JAVA, 'public Set<String> getWifiNetworkKeys() {'),
    (DUR_JAVA, 'public DataUsageRequest(int requestId, NetworkTemplate template, long thresholdInBytes) {'),
    (STATS_RESULT, 'long rxBytes;\n    long rxPackets;\n    long txBytes;\n    long txPackets;'),
    (CACHE_CONFIG, 'boolean isCacheEnabled;'),
    (CACHE_CONFIG, 'int expiryDurationMs;'),
    (CACHE_CONFIG, 'int maxEntries;'),
    (APP_OPS, 'public static final int MODE_ALLOWED = 0;'),
    (APP_OPS, 'public static final int MODE_IGNORED = 1;'),
    (APP_OPS, 'public static final int MODE_ERRORED = 2;'),
    (APP_OPS, 'public static final int MODE_DEFAULT = 3;'),
    (APP_OPS, 'public static final String OPSTR_FINE_LOCATION =\n            "android:fine_location";'),
    (APP_OPS, 'public static final String OPSTR_GET_USAGE_STATS\n            = "android:get_usage_stats";'),
    (APP_OPS, 'if (mode == MODE_ERRORED) {\n            throw new SecurityException(buildSecurityExceptionMsg(op, uid, packageName));'),
    (APP_OPS, 'return packageName + " from uid " + uid + " not allowed to perform " +\n            sAppOpInfos[op].simpleName;'),
    (APP_OPS, 'new AppOpInfo.Builder(OP_GET_USAGE_STATS, OPSTR_GET_USAGE_STATS, "GET_USAGE_STATS")\n'
              '            .setPermission(android.Manifest.permission.PACKAGE_USAGE_STATS).build(),'),
    (APP_OPS, 'new AppOpInfo.Builder(OP_FINE_LOCATION, OPSTR_FINE_LOCATION, "FINE_LOCATION")\n'
              '            .setPermission(android.Manifest.permission.ACCESS_FINE_LOCATION)\n'
              '            .setRestriction(UserManager.DISALLOW_SHARE_LOCATION)\n'
              '            .setAllowSystemRestrictionBypass(new RestrictionBypass(true, false, false))\n'
              '            .setDefaultMode(AppOpsManager.MODE_ALLOWED).build(),'),
    (APP_OP_INFO, 'private int mDefaultMode = AppOpsManager.MODE_DEFAULT;'),
    (PM, 'public static final int PERMISSION_GRANTED = 0;'),
    (PM, 'public static final int PERMISSION_DENIED = -1;'),
    (TM, 'public static final int CARRIER_PRIVILEGE_STATUS_HAS_ACCESS = 1;'),
    (TM, 'public static final int CARRIER_PRIVILEGE_STATUS_NO_ACCESS = 0;'),
    (USER_HANDLE, 'public static final @UserIdInt int USER_SYSTEM = 0;'),
    (USER_HANDLE, 'return getUserId(Process.myUid());'),
    (PROCESS, 'public static final int ROOT_UID = 0;'),
    (PROCESS, 'public static final int SYSTEM_UID = 1000;'),
    (CONTEXT_IMPL, 'return checkPermission(permission, Binder.getCallingPid(),\n                Binder.getCallingUid());'),
    (CONTEXT_IMPL, '(message != null ? (message + ": ") : "") +\n                    (selfToo\n'
                   '                     ? "Neither user " + uid + " nor current process has "'),
    (CONTEXT_IMPL, 'checkCallingOrSelfPermission(permission),\n                true,\n                Binder.getCallingUid(),'),
    (AM, '// Root, system server get to do everything.\n        if (canAccessUnexportedComponents(uid)) {'),
    (AM, 'return (appId == Process.ROOT_UID || appId == Process.SYSTEM_UID);'),
    (DPM, 'return getDeviceOwnerComponentInner(/* callingUserOnly =*/ true);'),
    (DPM, 'return getProfileOwnerAsUser(mContext.getUserId());'),
    (DPMS, 'if (callingUserOnly && mInjector.userHandleGetCallingUserId() !=\n                    mDeviceAdmins.getDeviceOwnerUserId()) {'),
    (PU, 'throw new SecurityException("Requires one of the following permissions: "\n'
         '                    + String.join(", ", permissions) + ".");'),
    (PU, 'final UserHandle user = UserHandle.getUserHandleForUid(uid);'),
    (PU, 'throw new SecurityException(packageName + " does not belong to uid " + uid);'),
    (NSS, 'static final String TAG = "NetworkStats";'),
    (NSS, 'mContext.enforceCallingOrSelfPermission(UPDATE_DEVICE_STATS, TAG);'),
    (NSS, 'throw new IllegalArgumentException("operation count can only be incremented");'),
    (NSS, 'throw new IllegalArgumentException("operation count must have specific tag");'),
    (NSS, 'Log.w(TAG, "Snapshots only available for calling UID");\n'
          '            return new NetworkStats(SystemClock.elapsedRealtime(), 0);'),
    (NSS, 'private final int mCallingUid = Binder.getCallingUid();'),
    # the service's Binder.getCallingUid() is the transaction's sender: the app process, not a call the app is serving
    (IPC_THREAD_STATE, 'mCallingUid = tr.sender_euid;'),
    # per-call identity inside the session: the location check's uid (the tag rule's is pinned above)
    (NSS, 'Binder.getCallingUid(),\n                            false /* coarseForTargetSdkLessThanQ */'),
    (IBINDER, 'int FIRST_CALL_TRANSACTION  = 0x00000001;'),
    # how Android's ServiceManager reaches "netstats": IServiceManager.getService2 / checkService2, the union's
    # serviceWithMetadata arm, its .service (getServiceOrThrow -> getService -> rawGetService)
    (SERVICE_MANAGER, 'getIServiceManager().getService2(name).getServiceWithMetadata().service;'),
    (SERVICE_MANAGER, 'getIServiceManager().checkService2(name).getServiceWithMetadata().service);'),
    (SERVICE_MANAGER, 'final IBinder binder = getService(name);\n        if (binder != null) {\n            return binder;'),
    (SERVICE_UNION, 'union Service {'),
    (SERVICE_UNION, 'ServiceWithMetadata serviceWithMetadata;'),
    (SWM_AIDL, '@nullable IBinder service;'),
    (SWM_AIDL, 'boolean isLazyService;'),
    (BINDER, 'public class Binder implements IBinder {'),
    (BINDER, 'protected boolean onTransact(int code, @NonNull Parcel data, @Nullable Parcel reply,\n            int flags) throws RemoteException {'),
    (APP_OPS_SERVICE, 'logVerifyAndGetBypassFailure(uid, e, "noteOperation");'),
    # verifyAndGetBypass: the package must belong to the uid
    (APP_OPS_SERVICE, 'if (pkgUid != uid) {'),
    (APP_OPS_SERVICE, 'throw new SecurityException("Specified package \\"" + packageName + "\\" under uid " + uid\n'
                      '                    + otherUidMessage);'),
    (NSS, '.checkCallersLocationPermission(callingPackage,'),
    # a null package: valid as input, then resolved; an app uid has no name, so noteOp answers MODE_IGNORED
    (APP_OPS_SERVICE, 'if (packageName == null || isSpecialPackage(callingUid, packageName)) {\n            return true;'),
    (APP_OPS_SERVICE, 'resolvedPackageName = AppOpsManager.resolvePackageName(uid, packageName);\n'
                      '            if (resolvedPackageName == null) {\n'
                      '                return new SyncNotedAppOp(AppOpsManager.MODE_IGNORED, code, attributionTag,'),
    (APP_OPS, 'public static @Nullable String resolvePackageName(int uid, @Nullable String packageName)  {\n'
              '        if (uid == Process.ROOT_UID) {\n            return "root";\n'
              '        } else if (uid == Process.SHELL_UID) {\n            return "com.android.shell";\n'
              '        } else if (uid == Process.MEDIA_UID) {\n            return "media";\n'
              '        } else if (uid == Process.AUDIOSERVER_UID) {\n            return "audioserver";\n'
              '        } else if (uid == Process.CAMERASERVER_UID) {\n            return "cameraserver";\n'
              '        } else if (uid == Process.SYSTEM_UID && packageName == null) {\n            return "android";\n'
              '        }\n        return packageName;'),
    (PROCESS, 'public static final int SHELL_UID = 2000;'),
    (PROCESS, 'public static final int MEDIA_UID = 1013;'),
    (PROCESS, 'public static final int AUDIOSERVER_UID = 1041;'),
    (PROCESS, 'public static final int CAMERASERVER_UID = 1047;'),
    (CONTEXT_IMPL, 'String permission, int pid, int uid, String message) {\n        enforce(permission,\n                checkPermission(permission, pid, uid),\n                false,'),
    (NSA, 'hasCarrierPrivileges = tm != null\n                    && tm.checkCarrierPrivilegesForPackageAnyPhone(callingPackage)\n'
          '                            == TelephonyManager.CARRIER_PRIVILEGE_STATUS_HAS_ACCESS;'),
    (LPC, '} catch (SecurityException e) {\n            // Can happen, for example, if the app is not currently installed.'),
]

# NetworkStatsAccess.checkAccessLevel: the order the logic asks in.
ACCESS_ORDER = (r'hasCarrierPrivileges = tm != null.*isDeviceOwner = mDpm != null.*isNetworkStack = .*'
                r'hasAppOpsPermission\(context, callingUid, callingPackage\);\s*if \(hasAppOpsPermission \|\| '
                r'context\.checkCallingOrSelfPermission\(\s*READ_NETWORK_USAGE_HISTORY\).*return NetworkStatsAccess\.Level\.DEVICESUMMARY;'
                r'.*isProfileOwner = mDpm != null.*return NetworkStatsAccess\.Level\.USER;')


def aosp_pins(aosp):
    out = []
    for path, text in AOSP_PINS + STUB_PINS:
        if text not in (aosp / path).read_text():
            out.append('FAIL pin %s: %s' % (path.rsplit('/', 1)[1], text.splitlines()[0].strip()[:80]))
    if not re.search(ACCESS_ORDER, (aosp / NSA).read_text(), re.S):
        out.append('FAIL pin NetworkStatsAccess.java: checkAccessLevel order')
    return out, len(AOSP_PINS) + len(STUB_PINS) + 1


# Each mutant must make the behavioural test fail.  Patterns occur exactly once in their file.
MUTATIONS = [
    # ---- NetStatsLogic ----
    ('counters report zeros', LOGIC, '        countersUnavailable();\n        return null;\n    }\n\n    /** getUidStats',
     '        countersUnavailable();\n        return new long[4];\n    }\n\n    /** getUidStats'),
    ('uid privacy check dropped', LOGIC, '        if (caller != SYSTEM_UID && caller != uid) return null;\n', ''),
    ('iface null accepted', LOGIC, '        Objects.requireNonNull(iface);\n', ''),
    ('partial said every time', LOGIC, '            if (!said.add(key)) return;', '            said.add(key);'),
    ('a mobile iface invented', LOGIC, '        return new String[0];', '        return new String[] {"rmnet0"};'),
    ('rate-limit cache on', LOGIC, '    public boolean rateLimitCacheEnabled() {\n        return false;', '    public boolean rateLimitCacheEnabled() {\n        return true;'),
    ('other uid counted without permission', LOGIC, '            host.enforcePermission(UPDATE_DEVICE_STATS, "NetworkStats");\n', ''),
    ('negative count accepted', LOGIC, '        if (operationCount < 0) {', '        if (operationCount < -1000) {'),
    ('TAG_NONE accepted', LOGIC, '        if (tag == TAG_NONE) {', '        if (false) {'),
    ('TAG_NONE total not kept', LOGIC, '            operations.merge(key(uid, TAG_NONE), (long) operationCount, Long::sum);\n', ''),
    ('network stack check passes everyone', LOGIC, '            if (host.hasPermission(p)) return;', '            return;'),
    ('package check dropped', LOGIC, '        if (host.packageUid(packageName, caller / PER_USER_RANGE) != caller) {', '        if (false) {'),
    ('package resolved in user 0', LOGIC, 'host.packageUid(packageName, caller / PER_USER_RANGE)', 'host.packageUid(packageName, 0)'),
    ('history partial key shared', LOGIC, 'partialOnce("history:" + method,', 'partialOnce("history",'),
    ('system app id not DEVICE', LOGIC, '        if (uid % PER_USER_RANGE == SYSTEM_UID) {', '        if (uid == SYSTEM_UID) {'),
    ('carrier privilege ignored', LOGIC, '        if (hasCarrierPrivileges || isDeviceOwner || isNetworkStack) {',
     '        if (isDeviceOwner || isNetworkStack) {'),
    ('device owner short-circuits carrier', LOGIC, '        String deviceOwner = host.systemUserDeviceOwnerPackage();',
     '        String deviceOwner = hasCarrierPrivileges ? null : host.systemUserDeviceOwnerPackage();'),
    ('any package is the device owner', LOGIC, '        boolean isDeviceOwner = callingPackage != null && callingPackage.equals(deviceOwner);',
     '        boolean isDeviceOwner = deviceOwner != null;'),
    ('any package is the profile owner', LOGIC, '        if (profileOwner != null && profileOwner.equals(callingPackage)) {',
     '        if (profileOwner != null) {'),
    ('network stack not DEVICE', LOGIC,
     '        boolean isNetworkStack = host.hasPermission(NETWORK_STACK) || host.hasPermission(MAINLINE_NETWORK_STACK);',
     '        boolean isNetworkStack = host.hasPermission(NETWORK_STACK);'),
    ('usage-stats op mode default treated as allowed', LOGIC, '            return host.hasPermission(PACKAGE_USAGE_STATS);',
     '            return true;'),
    ('usage-stats op ignored mode allowed', LOGIC, '        return mode == MODE_ALLOWED;\n    }\n\n    /** NetworkStatsAccess.isAccessibleToUser',
     '        return mode != 2;\n    }\n\n    /** NetworkStatsAccess.isAccessibleToUser'),
    ('READ_NETWORK_USAGE_HISTORY ignored', LOGIC,
     '        if (hasAppOpsPermission(uid, callingPackage) || host.hasPermission(READ_NETWORK_USAGE_HISTORY)) {',
     '        if (hasAppOpsPermission(uid, callingPackage)) {'),
    ('profile owner gets DEVICESUMMARY', LOGIC, '            return LEVEL_USER;\n        }\n        return LEVEL_DEFAULT;',
     '            return LEVEL_DEVICESUMMARY;\n        }\n        return LEVEL_DEFAULT;'),
    ('ordinary app gets USER', LOGIC, '            return LEVEL_USER;\n        }\n        return LEVEL_DEFAULT;',
     '            return LEVEL_USER;\n        }\n        return LEVEL_USER;'),
    ('null package notes the op', LOGIC, '        if (callingPackage == null) {\n            return false;\n        }\n        int mode',
     '        int mode'),
    ('DEFAULT sees every uid', LOGIC, '            default:\n                return uid == callerUid;', '            default:\n                return true;'),
    ('DEVICESUMMARY drops UID_ALL', LOGIC, ' || uid == UID_TETHERING || uid == UID_ALL\n', ' || uid == UID_TETHERING\n'),
    ('USER gains UID_ALL from any user', LOGIC,
     '                return uid == SYSTEM_UID || uid == UID_REMOVED || uid == UID_TETHERING\n                        || userId == callerUserId;',
     '                return uid == SYSTEM_UID || uid == UID_REMOVED || uid == UID_TETHERING || uid == UID_ALL\n                        || userId == callerUserId;'),
    ('user id floors negative uids', LOGIC, '        int userId = uid / PER_USER_RANGE;', '        int userId = Math.floorDiv(uid, PER_USER_RANGE);'),
    ('history check dropped', LOGIC, '        if (!isAccessibleToUser(uid, callerUid, accessLevel)) {', '        if (false) {'),
    ('tagged history of others allowed', LOGIC, '        if (tag != TAG_NONE && uid != host.callingUid()) {', '        if (false) {'),
    ('tag check on untagged history', LOGIC, '        if (tag != TAG_NONE && uid != host.callingUid()) {',
     '        if (uid != host.callingUid()) {'),
    ('Wi-Fi key templates unchecked', LOGIC, '        if (!hasWifiNetworkKeys || isMatchTest) {', '        if (true) {'),
    ('MATCH_TEST checked', LOGIC, '        if (!hasWifiNetworkKeys || isMatchTest) {', '        if (!hasWifiNetworkKeys) {'),
    ('fine-location op without permission', LOGIC,
     '        boolean canAccessFineLocation = host.uidHasPermission(ACCESS_FINE_LOCATION, uid)\n                && host.noteFineLocationAllowed(uid, callingPackage);',
     '        boolean canAccessFineLocation = host.noteFineLocationAllowed(uid, callingPackage);'),
    ('bucket estimate uncapped', LOGIC, '        return (int) (estimate < 0 ? 0 : Math.min(estimate, max));',
     '        return (int) (estimate < 0 ? 0 : estimate);'),
    ('UID bucket of 1 hour', LOGIC, '    public static final long UID_BUCKET_MILLIS = 2 * 60 * 60 * 1000L;',
     '    public static final long UID_BUCKET_MILLIS = 60 * 60 * 1000L;'),
    ('session partial said every time', LOGIC, '        partialOnce("sessions",', '        said.remove("sessions");\n        partialOnce("sessions",'),
    ('session invents a relevant uid', LOGIC, '    public int[] relevantUids(Session s) {\n        return new int[0];',
     '    public int[] relevantUids(Session s) {\n        return new int[] {s.callingUid};'),
    ('device summary skips the history check', LOGIC,
     '        checkHistoryAccess(UID_ALL, s.callingUid, s.accessLevel);\n        return end - start;', '        return end - start;'),
    ('device history skips the history check', LOGIC,
     '        checkHistoryAccess(UID_ALL, s.callingUid, s.accessLevel);\n        return new long[] {XT_BUCKET_MILLIS',
     '        return new long[] {XT_BUCKET_MILLIS'),
    ('summary for all uids: early empty answer for DEFAULT (Codex)', LOGIC,
     '    public long summaryForAllUid(Session s, boolean hasWifiNetworkKeys, boolean isMatchTest, long start, long end) {\n',
     '    public long summaryForAllUid(Session s, boolean hasWifiNetworkKeys, boolean isMatchTest, long start, long end) {\n'
     '        if (s.accessLevel == LEVEL_DEFAULT) return end - start;\n'),
    ('tag check before the template check (Codex)', LOGIC,
     '        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);\n        if (interval) {',
     '        if (interval) {\n            checkTaggedHistoryUid(uid, tag, s.callingPackage);\n        }\n'
     '        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);\n        if (interval) {'),
    ('tag rule on getHistoryForUid too', LOGIC, '        if (interval) {\n            checkTaggedHistoryUid', '        if (true) {\n            checkTaggedHistoryUid'),
    ('summary for all uids: XT elapsed', LOGIC, '        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);\n        return end - start;\n    }\n\n    /**\n     * getHistoryForUid',
     '        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);\n        return start;\n    }\n\n    /**\n     * getHistoryForUid'),
    ('uid history skips the template check', LOGIC,
     '            long start, long end, boolean interval) {\n        enforceTemplatePermissions(hasWifiNetworkKeys, isMatchTest, s.callingPackage);\n',
     '            long start, long end, boolean interval) {\n'),
    ('tagged history unchecked', LOGIC, '            checkTaggedHistoryUid(uid, tag, s.callingPackage);\n        }\n        checkHistoryAccess(uid',
     '        }\n        checkHistoryAccess(uid'),
    ('uid history without the uid check', LOGIC,
     '        checkHistoryAccess(uid, s.callingUid, s.accessLevel);\n        return new long[] {UID_BUCKET_MILLIS', '        return new long[] {UID_BUCKET_MILLIS'),
    ('access level not computed at open', LOGIC, '        return new Session(uid, callingPackage, accessLevel(callingPackage));',
     '        return new Session(uid, callingPackage, LEVEL_DEVICE);'),
    # ---- the adapter, driven through its binder surface ----
    ('adapter: openSession returns null', ADAPTER, '        return openSessionInternal(null);', '        return null;'),
    ('adapter: session without package check', ADAPTER,
     '        mLogic.enforcePackageNameMatchesUid(callingPackage);\n        return openSessionInternal(callingPackage);',
     '        return openSessionInternal(callingPackage);'),
    ('adapter: early empty summary (Codex)', ADAPTER,
     '            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,\n                    boolean includeTags) {\n',
     '            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,\n                    boolean includeTags) {\n'
     '                if (s.accessLevel == 0) return new NetworkStats(end - start, 24);\n'),
    # #215 Codex round 4: an early return on one tag / includeTags branch, ahead of the template check
    ('adapter: early return for includeTags only (Codex 4)', ADAPTER,
     '            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,\n                    boolean includeTags) {\n',
     '            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,\n                    boolean includeTags) {\n'
     '                if (includeTags) return new NetworkStats(end - start, 24);\n'),
    ('adapter: early return for a tagged getHistoryForUid', ADAPTER,
     '            public NetworkStatsHistory getHistoryForUid(NetworkTemplate template, int uid, int set, int tag,\n                    int fields) {\n',
     '            public NetworkStatsHistory getHistoryForUid(NetworkTemplate template, int uid, int set, int tag,\n                    int fields) {\n'
     '                if (tag != NetworkStats.TAG_NONE) return new NetworkStatsHistory(2 * 60 * 60 * 1000L, 0, fields);\n'),
    ('adapter: early return for own tagged interval history', ADAPTER,
     '                    int tag, int fields, long start, long end) {\n',
     '                    int tag, int fields, long start, long end) {\n'
     '                if (tag != NetworkStats.TAG_NONE && uid == s.callingUid) return history(new long[] {2 * 60 * 60 * 1000L,\n'
     '                        NetStatsLogic.historyCapacity(2 * 60 * 60 * 1000L, start, end)}, fields);\n'),
    ('adapter: early return for own untagged interval history', ADAPTER,
     '                    int tag, int fields, long start, long end) {\n',
     '                    int tag, int fields, long start, long end) {\n'
     '                if (tag == NetworkStats.TAG_NONE && uid == s.callingUid) return history(new long[] {2 * 60 * 60 * 1000L,\n'
     '                        NetStatsLogic.historyCapacity(2 * 60 * 60 * 1000L, start, end)}, fields);\n'),
    ('adapter: early return for the tagged all-uid summary', ADAPTER,
     '            public NetworkStats getTaggedSummaryForAllUid(NetworkTemplate template, long start, long end) {\n',
     '            public NetworkStats getTaggedSummaryForAllUid(NetworkTemplate template, long start, long end) {\n'
     '                if (start >= 0) return new NetworkStats(end - start, 24);\n'),
    ('adapter: interval uid history as whole-range', ADAPTER, '                        start, end, true), fields);', '                        start, end, false), fields);'),
    ('adapter: carrier refusal escapes', ADAPTER,
     '            } catch (SecurityException e) {\n                // NSA makes this lookup as the system', '            } catch (IllegalStateException e) {\n                // NSA makes this lookup as the system'),
    ('adapter: hasCarrierPrivileges swallows nothing', ADAPTER,
     '            try {\n                return tm != null && tm.checkCarrierPrivilegesForPackageAnyPhone(packageName)\n'
     '                        == TelephonyManager.CARRIER_PRIVILEGE_STATUS_HAS_ACCESS;\n            } catch (SecurityException e) {\n'
     '                // NSA makes this lookup as the system (identity cleared); the app process lacks\n'
     '                // READ_PRIVILEGED_PHONE_STATE.  Refused here means no carrier privilege, as for any app\n'
     '                // without a carrier-signed SIM.\n                return false;\n            }\n',
     '            return tm != null && tm.checkCarrierPrivilegesForPackageAnyPhone(packageName)\n'
     '                    == TelephonyManager.CARRIER_PRIVILEGE_STATUS_HAS_ACCESS;\n'),
    ('adapter: owners of the calling user', ADAPTER, '            if (ctx == null || UserHandle.myUserId() != UserHandle.USER_SYSTEM) {', '            if (ctx == null) {'),
    ('adapter: profile owner read as the device owner', ADAPTER, 'dpm == null ? null : dpm.getProfileOwner();',
     'dpm == null ? null : dpm.getDeviceOwnerComponentOnCallingUser();'),
    # 'package in the host user' (getPackageUidAsUser(.., UserHandle.myUserId())) is dropped: with the process as the
    # caller, the caller's user is the process's user, so it is equivalent.
    ('adapter: MATCH_TEST ignored', ADAPTER, 'template.getMatchRule() == NetworkTemplate.MATCH_TEST', 'false'),
    ('adapter: Wi-Fi keys ignored', ADAPTER, '        return !template.getWifiNetworkKeys().isEmpty();', '        return false;'),
    ('adapter: fine-location op exception escapes', ADAPTER,
     '            } catch (SecurityException e) {\n                return false;', '            } catch (IllegalStateException e) {\n                return false;'),
    ('adapter: provider registration unchecked', ADAPTER,
     '        mLogic.enforceAnyPermissionOf(NetStatsLogic.NETWORK_STATS_PROVIDER, NetStatsLogic.MAINLINE_NETWORK_STACK);\n', ''),
    ('adapter: forceUpdate unchecked', ADAPTER, '    public void forceUpdate() {\n        mLogic.enforceNetworkStack();', '    public void forceUpdate() {'),
    ('adapter: callback accepted', ADAPTER, '        mLogic.enforcePackageNameMatchesUid(callingPackage);\n        throw mLogic.noHistory("registerUsageCallback");',
     '        mLogic.enforcePackageNameMatchesUid(callingPackage);\n        return request;'),
    ('adapter: callback without package check', ADAPTER,
     '        mLogic.enforcePackageNameMatchesUid(callingPackage);\n        throw mLogic.noHistory("registerUsageCallback");',
     '        throw mLogic.noHistory("registerUsageCallback");'),
    ('adapter: callback template not checked', ADAPTER, '        Objects.requireNonNull(request.template, "NetworkTemplate is null");\n', ''),
    ('adapter: unregister accepts null', ADAPTER, '        Objects.requireNonNull(request, "DataUsageRequest is null");\n    }', '    }'),
    ('adapter: total stats bypass the logic', ADAPTER, '        return toResult(mLogic.totalStats());', '        return new StatsResult(0, 0, 0, 0);'),
    ('adapter: rate-limit cache on', ADAPTER, '.setIsCacheEnabled(mLogic.rateLimitCacheEnabled())', '.setIsCacheEnabled(true)'),
    ('adapter: rate-limit expiry invented', ADAPTER, '.setExpiryDurationMs(0)', '.setExpiryDurationMs(1000)'),
    ('adapter: other-uid snapshot at time 0', ADAPTER, 'return new NetworkStats(SystemClock.elapsedRealtime(), 0);', 'return new NetworkStats(0L, 0);'),
    ('adapter: own snapshot empty', ADAPTER, '        throw mLogic.noHistory("getDataLayerSnapshotForUid");',
     '        return new NetworkStats(SystemClock.elapsedRealtime(), 0);'),
    ('adapter: device entry SET_ALL -> TAG_NONE', ADAPTER, 'NetworkStats.SET_ALL, NetworkStats.TAG_NONE, NetworkStats.METERED_ALL',
     'NetworkStats.TAG_NONE, NetworkStats.TAG_NONE, NetworkStats.METERED_ALL'),
    ('adapter: device entry initial size 0', ADAPTER, 'new NetworkStats(elapsedRealtime, 1)', 'new NetworkStats(elapsedRealtime, 0)'),
    ('adapter: all-uid summary initial size 10', ADAPTER,
     '                        start, end), 24);\n            }\n\n            @Override\n            public NetworkStats getTaggedSummaryForAllUid',
     '                        start, end), 10);\n            }\n\n            @Override\n            public NetworkStats getTaggedSummaryForAllUid'),
    ('adapter: history fields dropped', ADAPTER, '(int) bucketAndCapacity[1], fields);', '(int) bucketAndCapacity[1], 0);'),
    ('adapter: network history over 3 hours', ADAPTER, '                        Long.MIN_VALUE, Long.MAX_VALUE), fields);',
     '                        0, 3 * 60 * 60 * 1000L), fields);'),
    ('adapter: device summary answered as all-uid', ADAPTER,
     'public NetworkStats getDeviceSummaryForNetwork(NetworkTemplate template, long start, long end) {\n'
     '                return deviceEntry(mLogic.summaryForNetwork(',
     'public NetworkStats getDeviceSummaryForNetwork(NetworkTemplate template, long start, long end) {\n'
     '                return deviceEntry(mLogic.summaryForAllUid('),
    ('adapter: no system-context fallback', ADAPTER, '        return at != null ? at.getSystemContext() : null;', '        return null;'),
    ('route dropped', SM,
     '            case "netstats":\n                return getAdapterBinder("adapter.netstats.NetworkStatsAdapter");\n', ''),
    ('route wrapped in a block comment', SM,
     '            case "netstats":\n                return getAdapterBinder("adapter.netstats.NetworkStatsAdapter");\n',
     '            /* case "netstats":\n                return getAdapterBinder("adapter.netstats.NetworkStatsAdapter"); */\n'),
    # #215 self-review: the route is checked by running OHServiceManager's lookups
    ('route: early return before the switch', SM, '        if (name == null) return null;\n        switch (name) {',
     '        if (name == null) return null;\n        if ("netstats".equals(name)) return null;\n        switch (name) {'),
    ('route: unicode-escape early return in a comment', SM, '        if (name == null) return null;\n        switch (name) {',
     '        if (name == null) return null;\n        // keep \\u000a if ("netstats".equals(name)) return null;\n        switch (name) {'),
    ('route: getService skips netstats', SM, '        IBinder b = lookupAdapter(name);',
     '        IBinder b = "netstats".equals(name) ? null : lookupAdapter(name);'),
    ('route: checkService skips netstats', SM, '        return lookupAdapter(name);',
     '        return "netstats".equals(name) ? null : lookupAdapter(name);'),
    ('route: netstats to another class', SM, 'getAdapterBinder("adapter.netstats.NetworkStatsAdapter")',
     'getAdapterBinder("adapter.netstats.NetStatsLogic")'),
    # #215 self-review at de7e272a: the paths Android actually takes, through the real getAdapterBinder
    ('route: getService2 gives a null binder for netstats', SM, '        return wrapService(getService(name));',
     '        return wrapService("netstats".equals(name) ? null : getService(name));'),
    ('route: checkService2 gives a null binder for netstats', SM, '        return wrapService(checkService(name));',
     '        return wrapService("netstats".equals(name) ? null : checkService(name));'),
    ('route: getAdapterBinder null for NetworkStatsAdapter', SM, '        OHEnvironment.ensureSystemContext();\n',
     '        OHEnvironment.ensureSystemContext();\n        if (fqcn.endsWith(".NetworkStatsAdapter")) return null;\n'),
    ('route: the service answered on the accessor arm', SM, '        return android.os.Service.serviceWithMetadata(swm);',
     '        return android.os.Service.accessor(binder);'),
    ('route: checkServiceAccess find denies netstats', SM, '            allowed = lookupAdapter(name) != null;',
     '            allowed = !"netstats".equals(name) && lookupAdapter(name) != null;'),
    ('route behind a line comment', SM,
     '            case "netstats":\n                return getAdapterBinder("adapter.netstats.NetworkStatsAdapter");\n',
     '            // case "netstats": return getAdapterBinder("adapter.netstats.NetworkStatsAdapter");\n'),
    # AndroidHost bindings returning constants
    ('adapter: callingUid -> 1000', ADAPTER, '            return sender != null ? sender : Process.myUid();', '            return 1000;'),
    ('adapter: hasPermission -> true', ADAPTER,
     '            return ctx != null && ctx.checkPermission(permission, Process.myPid(), Process.myUid())\n'
     '                    == PackageManager.PERMISSION_GRANTED;',
     '            return true;'),
    ('adapter: enforcePermission -> no-op', ADAPTER, '        public void enforcePermission(String permission, String message) {\n',
     '        public void enforcePermission(String permission, String message) {\n            if (true) return;\n'),
    ('adapter: packageUid -> the caller\'s uid', ADAPTER, '        public int packageUid(String packageName, int userId) {\n',
     '        public int packageUid(String packageName, int userId) {\n            if (true) return Process.myUid();\n'),
    ('adapter: logPartial -> no-op', ADAPTER, '            AdapterLog.w(TAG, message);\n', ''),
    ('adapter: uidHasPermission -> true', ADAPTER, 'ctx.checkPermission(permission, -1, uid) == PackageManager.PERMISSION_GRANTED;', 'true;'),
    ('adapter: noteUsageStatsOp -> MODE_ALLOWED', ADAPTER,
     '            return appOps().noteOp(AppOpsManager.OPSTR_GET_USAGE_STATS, uid, packageName, null, null);',
     '            return AppOpsManager.MODE_ALLOWED;'),
    ('adapter: the fine-location op skips the package ownership check', ADAPTER,
     '            if (packageName != null && packageUid(packageName, UserHandle.getUserId(uid)) != uid) {\n'
     '                return false;\n            }\n', ''),
    ('adapter: ownership checked in user 0', ADAPTER, 'packageUid(packageName, UserHandle.getUserId(uid)) != uid',
     'packageUid(packageName, 0) != uid'),
    ('adapter: a null package passes the fine-location op', ADAPTER,
     '            if (AppOpsManager.resolvePackageName(uid, packageName) == null) {\n                return false;\n            }\n', ''),
    ('adapter: a null package is refused for every uid', ADAPTER, 'if (AppOpsManager.resolvePackageName(uid, packageName) == null) {',
     'if (packageName == null) {'),
    ('adapter: noteFineLocationAllowed -> true', ADAPTER,
     '                return appOps().noteOp(AppOpsManager.OPSTR_FINE_LOCATION, uid, packageName, null, null)\n'
     '                        == AppOpsManager.MODE_ALLOWED;', '                return true;'),
    # #215 Codex: bypasses of the old source audit, now behavioural
    ('adapter: expected body copied into a comment, early return in the real one', ADAPTER,
     '            @Override\n            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,\n'
     '                    boolean includeTags) {\n',
     '            /* @Override public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end, '
     'boolean includeTags) { return new NetworkStats(mLogic.summaryForAllUid(s, hasWifiKeys(template), '
     'isMatchTest(template), start, end), 24); } */\n'
     '            @Override\n            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,\n'
     '                    boolean includeTags) {\n                if (s.accessLevel == 0) return new NetworkStats(end - start, 24);\n'),
    ('adapter: unicode-escape newline in a comment smuggles an early return', ADAPTER,
     '            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,\n                    boolean includeTags) {\n',
     '            public NetworkStats getSummaryForAllUid(NetworkTemplate template, long start, long end,\n                    boolean includeTags) {\n'
     '                // keep in step with NSS \\u000a if (s.accessLevel == NetStatsLogic.LEVEL_DEFAULT) return new NetworkStats(end - start, 24);\n'),
    ('adapter: session initializer throws for DEFAULT', ADAPTER, '        return new INetworkStatsSession.Stub() {\n',
     '        return new INetworkStatsSession.Stub() {\n            { if (s.accessLevel == 0) throw new SecurityException("x"); }\n'),
    ('adapter: session field initializer throws for DEFAULT', ADAPTER, '        return new INetworkStatsSession.Stub() {\n',
     '        return new INetworkStatsSession.Stub() {\n'
     '            private final int mGuard = Integer.parseInt(s.accessLevel == NetStatsLogic.LEVEL_DEFAULT ? "denied" : "0");\n'),
    ('adapter: AndroidHost field initializer captures the calling uid', ADAPTER,
     '    private static final class AndroidHost implements NetStatsLogic.Host {\n        @Override\n        public int callingUid() {\n'
     '            Integer sender = sTransactionCaller.get();\n            return sender != null ? sender : Process.myUid();',
     '    private static final class AndroidHost implements NetStatsLogic.Host {\n'
     '        private final int mUid = Binder.getCallingUid();\n\n        @Override\n        public int callingUid() {\n'
     '            Integer sender = sTransactionCaller.get();\n            return sender != null ? sender : mUid;'),
    # #215 self-review: a real incoming transaction on a session object sees its sender
    ('adapter: session onTransact does not set the caller', ADAPTER, '                sTransactionCaller.set(Binder.getCallingUid());\n', ''),
    ('adapter: session onTransact sets the process uid', ADAPTER, 'sTransactionCaller.set(Binder.getCallingUid());',
     'sTransactionCaller.set(Process.myUid());'),
    ('adapter: session onTransact does not clear the caller', ADAPTER,
     '                    if (outer == null) {\n                        sTransactionCaller.remove();\n                    } else {\n'
     '                        sTransactionCaller.set(outer);\n                    }\n', ''),
    ('adapter: session onTransact clears only on success', ADAPTER,
     '                try {\n                    return super.onTransact(code, data, reply, flags);\n                } finally {\n'
     '                    if (outer == null) {\n                        sTransactionCaller.remove();\n                    } else {\n'
     '                        sTransactionCaller.set(outer);\n                    }\n                }\n',
     '                boolean handled = super.onTransact(code, data, reply, flags);\n                sTransactionCaller.remove();\n'
     '                return handled;\n'),
    ('adapter: per-call checks ignore the transaction caller', ADAPTER, '            return sender != null ? sender : Process.myUid();',
     '            return Process.myUid();'),
    ('adapter: no session onTransact', ADAPTER,
     '            @Override\n            public boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {\n',
     '            public boolean onTransactUnused(int code, Parcel data, Parcel reply, int flags) throws RemoteException {\n'),
    # #215 Codex round 4 / decision A: the caller is the process; the thread's incoming identity must not leak in
    ('adapter: callingUid reads Binder.getCallingUid()', ADAPTER, '            return sender != null ? sender : Process.myUid();',
     '            return sender != null ? sender : Binder.getCallingUid();'),
    ('adapter: hasPermission via checkCallingOrSelfPermission', ADAPTER,
     '            return ctx != null && ctx.checkPermission(permission, Process.myPid(), Process.myUid())\n',
     '            return ctx != null && ctx.checkCallingOrSelfPermission(permission)\n'),
    ('adapter: hasPermission checks the Binder calling uid', ADAPTER,
     'ctx.checkPermission(permission, Process.myPid(), Process.myUid())',
     'ctx.checkPermission(permission, android.os.Binder.getCallingPid(), android.os.Binder.getCallingUid())'),
    ('adapter: enforcePermission via enforceCallingOrSelfPermission', ADAPTER,
     '            int uid = Process.myUid();\n'
     '            if (ctx.checkPermission(permission, Process.myPid(), uid) != PackageManager.PERMISSION_GRANTED) {\n'
     '                throw new SecurityException((message != null ? (message + ": ") : "") + "Neither user " + uid\n'
     '                        + " nor current process has " + permission + ".");\n'
     '            }\n',
     '            ctx.enforceCallingOrSelfPermission(permission, message);\n'),
    ('adapter: enforcePermission checks the Binder calling uid', ADAPTER, '            int uid = Process.myUid();',
     '            int uid = android.os.Binder.getCallingUid();'),
    ('adapter: enforcePermission with Context.enforcePermission text', ADAPTER,
     '"Neither user " + uid\n                        + " nor current process has "',
     '"uid " + uid\n                        + " does not have "'),
    ('adapter: class static initializer caches the context', ADAPTER,
     '    private static Context context() {\n        Context app = ActivityThread.currentApplication();',
     '    private static final Context sContext;\n    static { sContext = ActivityThread.currentApplication(); }\n\n'
     '    private static Context context() {\n        Context app = sContext;'),
]


VERDICT = {'behaviour': 'KILLED', 'nocompile': 'NOCOMPILE', 'ok': 'SURVIVED', 'error': 'ERROR'}


def mutate(name, f, a, b, aosp, stubcls):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for p in (LOGIC, ADAPTER, SM):
            (td / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / p, td / p)
        s = (td / f).read_text()
        if s.count(a) != 1:
            return 'BADPAT', '(%d occurrences)' % s.count(a)
        (td / f).write_text(s.replace(a, b))
        f2, _, kind = run(td, aosp, stubcls)
        return VERDICT[kind], ('<- ' + f2[0].splitlines()[0][:110]) if f2 else ''


def main():
    aosp = aosp_root()
    if aosp is None:
        print('FAIL set AOSP_ROOT to the AOSP 17 tree containing ' + NSS)
        print('host_netstats_test: FAIL')
        return 1
    jb = jdk_bin(aosp)
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_netstats_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    with tempfile.TemporaryDirectory() as std:
        stubcls, fails = build_stubs(aosp, Path(std))
        if fails:
            for f in fails:
                print(f)
            print('host_netstats_test: FAIL')
            return 1
        tf, passed, kind = run(ROOT, aosp, stubcls)
        if kind != 'ok' and not tf:
            tf = ['FAIL run: %s' % kind]
        pin_fails, pin_checks = aosp_pins(aosp)
        fails = tf + pin_fails
        for f in fails:
            print(f)
        print('passed=%d failed=%d (behavioural checks + route=%d, AOSP pins=%d, AIDL method sets=2)' % (
            passed + pin_checks - len(pin_fails) + 2, len(fails), passed, pin_checks))
        if '--selftest-mutations' in sys.argv:
            for rc, out, want in CLASSIFY_CASES:
                got = classify(rc, out)[2]
                if got != want:
                    fails.append('FAIL harness: rc=%d %r -> %s, want %s' % (rc, out, got, want))
                    print(fails[-1])
            print('harness verdicts: %d cases checked' % len(CLASSIFY_CASES))
            counts = {}
            workers = max(1, min(8, (os.cpu_count() or 2) - 1))
            with concurrent.futures.ThreadPoolExecutor(workers) as ex:
                futs = [ex.submit(mutate, name, f, a, b, aosp, stubcls) for name, f, a, b in MUTATIONS]
                for (name, *_), fut in zip(MUTATIONS, futs):
                    verdict, why = fut.result()
                    counts[verdict] = counts.get(verdict, 0) + 1
                    print('MUTATION %-9s %s  %s' % (verdict, name, why))
            bad = len(MUTATIONS) - counts.get('KILLED', 0)
            print('mutations: %d run, KILLED=%d NOCOMPILE=%d SURVIVED=%d ERROR=%d BADPAT=%d' % (
                len(MUTATIONS), counts.get('KILLED', 0), counts.get('NOCOMPILE', 0), counts.get('SURVIVED', 0),
                counts.get('ERROR', 0), counts.get('BADPAT', 0)))
            fails = fails + ['not killed'] * bad
    print('host_netstats_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
