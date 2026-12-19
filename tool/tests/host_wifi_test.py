#!/usr/bin/env python3
"""Host test of the "wifi" service (adapter.wifi.WifiLogic / WifiManagerAdapter), R-ADP-074 A-1.

The real framework-wifi WifiFrameworkInitializer (:49-60) fetches getServiceOrThrow("wifi"); unrouted,
getSystemService(WIFI_SERVICE) was null (doc/design/sub-service/wifi_adapter_design_v3.html chapter 2).  The adapter
answers every IWifiManager.aidl method as AOSP 17 WifiServiceImpl answers an ordinary app while Wi-Fi is DISABLED and
there is no chip (design v3 4.2): getWifiEnabledState WIFI_STATE_DISABLED after ACCESS_WIFI_STATE, getConnectionInfo
AOSP's default WifiInfo after ACCESS_WIFI_STATE + checkPackage, getScanResults null on a SecurityException from
enforceCanAccessScanResults else the (empty) list, Wi-Fi locks tracked per binder behind WAKE_LOCK, setWifiEnabled false
(pre-Q: [PARTIAL]), callbacks registered de-duplicated by binder, every other method WifiServiceImpl's first check then
its disabled-state answer.  tool/tests/wifi_methods.tsv is the per-method table (A-1 / A-2).

1. WifiLogic with a fake Host (javac + java): every core branch -- permission order and AOSP message texts (ContextImpl
   enforce, AppOpsManager.checkPackage / noteOp, WifiPermissionsUtil), the location / app-op rules of
   enforceCanAccessScanResults, the Q boundary, lock and multicast-lock bookkeeping, RemoteCallbackList semantics,
   RssiUtil levels, suggestions status codes, nearby-devices checks, the caller's user for package lookups.
2. Source audits: the adapter extends IWifiManager.Stub, has public static getInstance(), overrides exactly the AOSP 17
   AIDL method set with the AIDL's parameter / return types (jarjar'd ParceledListSlice); the table has one row per AIDL
   method whose WifiServiceImpl line, oneway flag and WifiLogic call sequence match the adapter; A-2 rows log, A-1 rows do
   not; oneway methods drop exceptions as Binder does; every permission helper WifiServiceImpl calls before handing work
   to its Wi-Fi thread has its counterpart in the adapter (through WifiLogic); the "wifi" route; no invented identity
   (no MAC / SSID literal, no hardware / property read, getConnectionInfo returns new WifiInfo()).
3. AOSP 17 pins: the WifiServiceImpl / WifiPermissionsUtil / framework lines and config defaults the semantics come from.
--selftest-mutations: each mutation must make the test fail (a mutant that does not compile counts as killed).
Needs a JDK and the AOSP 17 source (AOSP_ROOT or the usual places).
Run: python3 tool/tests/host_wifi_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/wifi/java/WifiLogic.java'
ADAPTER = 'src/framework/app-bridge/wifi/java/WifiManagerAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
TSV = 'tool/tests/wifi_methods.tsv'
WIFI = 'packages/modules/Wifi/'
A_AIDL = WIFI + 'framework/java/android/net/wifi/IWifiManager.aidl'
A_WSI = WIFI + 'service/java/com/android/server/wifi/WifiServiceImpl.java'
A_WPU = WIFI + 'service/java/com/android/server/wifi/util/WifiPermissionsUtil.java'
A_WM = WIFI + 'framework/java/android/net/wifi/WifiManager.java'
A_WINFO = WIFI + 'framework/java/android/net/wifi/WifiInfo.java'
A_INIT = WIFI + 'framework/java/android/net/wifi/WifiFrameworkInitializer.java'
A_CTX = WIFI + 'framework/java/android/net/wifi/WifiContext.java'
A_JARJAR = WIFI + 'framework/jarjar-rules.txt'
A_CFG = WIFI + 'service/ServiceWifiResources/res/values/config.xml'
A_STORE = WIFI + 'service/java/com/android/server/wifi/WifiSettingsConfigStore.java'
A_CMD = WIFI + 'service/java/com/android/server/wifi/ClientModeDefaults.java'
A_AMW = WIFI + 'service/java/com/android/server/wifi/ActiveModeWarden.java'
A_LOCK = WIFI + 'service/java/com/android/server/wifi/WifiLockManager.java'
A_MCAST = WIFI + 'service/java/com/android/server/wifi/WifiMulticastLockManager.java'
A_SRP = WIFI + 'service/java/com/android/server/wifi/ScanRequestProxy.java'
A_WNS = WIFI + 'service/java/com/android/server/wifi/WifiNetworkSuggestionsManager.java'
A_QOS = WIFI + 'service/java/com/android/server/wifi/ApplicationQosPolicyRequestHandler.java'
A_RSSI = WIFI + 'service/java/com/android/server/wifi/util/RssiUtil.java'
A_CTXIMPL = 'frameworks/base/core/java/android/app/ContextImpl.java'
A_APPOPS = 'frameworks/base/core/java/android/app/AppOpsManager.java'
A_RCL = 'frameworks/base/core/java/android/os/RemoteCallbackList.java'
A_BINDER = 'frameworks/base/core/java/android/os/Binder.java'


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              '~/aosp', str(Path.home() / 'aosp')):
        if p and (Path(p) / A_AIDL).exists():
            return Path(p)
    return None


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    a = aosp_root()
    subs = ('linux-x86',) if sys.platform.startswith('linux') else ('darwin-arm64', 'darwin-x86')
    for sub in subs:
        if a and (a / 'prebuilts/jdk/jdk21' / sub / 'bin/javac').exists():
            return a / 'prebuilts/jdk/jdk21' / sub / 'bin'
    return Path(shutil.which('javac') or 'javac').parent


DRIVER = r'''
package adapter.wifi;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public class WifiLogicTest {
    static int passed = 0;
    static List<String> fails = new ArrayList<>();

    static void check(boolean ok, String what) {
        if (ok) passed++; else fails.add("FAIL " + what);
    }

    static void eq(String got, String want, String what) {
        check(want.equals(got), what + ": want <" + want + "> got <" + got + ">");
    }

    interface Call { Object run(); }

    /** "ok:<value>" or "<ExceptionClass>:<message>". */
    static String call(Call c) {
        try {
            return "ok:" + c.run();
        } catch (RuntimeException e) {
            return e.getClass().getSimpleName() + ":" + e.getMessage();
        }
    }

    static final String P = "android.permission.";

    static final class Fake implements WifiLogic.Host {
        int uid = 10123, pid = 4321;
        final Map<String, Integer> uids = new HashMap<>();      // "pkg@user" -> uid
        final Map<String, Integer> targets = new HashMap<>();   // "pkg@user" -> targetSdk
        final Set<String> perms = new HashSet<>();              // held by uid (any pid)
        final Map<String, Integer> ops = new HashMap<>();       // op -> mode (default ALLOWED)
        final Set<String> systemApps = new HashSet<>();
        boolean location = true, platformKey;
        final List<String> logs = new ArrayList<>(), partials = new ArrayList<>(), calls = new ArrayList<>();

        Fake install(String pkg, int uid, int targetSdk) {
            uids.put(pkg + "@" + (uid / 100000), uid);
            targets.put(pkg + "@" + (uid / 100000), targetSdk);
            return this;
        }
        Fake grant(String... ps) { for (String p : ps) perms.add(P + p); return this; }
        public int callingUid() { return uid; }
        public int callingPid() { return pid; }
        public int packageUidAsUser(String p, int user) {
            calls.add("uid " + p + "@" + user);
            Integer u = uids.get(p + "@" + user);
            return u == null ? -1 : u;
        }
        public int targetSdkVersion(String p, int user) {
            calls.add("sdk " + p + "@" + user);
            Integer t = targets.get(p + "@" + user);
            return t == null ? -1 : t;
        }
        public boolean hasPermission(String perm, int pid, int uid) {
            calls.add("perm " + perm.replace(P, "") + " " + pid + " " + uid);
            return uid == this.uid && perms.contains(perm);
        }
        public void enforcePermission(String perm, String message) {
            calls.add("enforce " + perm.replace(P, "") + " " + message);
            if (!hasPermission(perm, pid, uid)) {
                // ContextImpl.enforce(..., selfToo=true, Binder.getCallingUid(), message)
                throw new SecurityException((message != null ? (message + ": ") : "") + "Neither user " + uid
                        + " nor current process has " + perm + ".");
            }
        }
        public int noteOp(String op, int uid, String pkg, String featureId, String message) {
            calls.add("noteOp " + op + " " + uid + " " + pkg);
            Integer m = ops.get(op);
            return m == null ? WifiLogic.MODE_ALLOWED : m;
        }
        public int checkOp(String op, int uid, String pkg) {
            calls.add("checkOp " + op + " " + uid + " " + pkg);
            Integer m = ops.get(op);
            return m == null ? WifiLogic.MODE_ALLOWED : m;
        }
        public boolean isLocationEnabled() { return location; }
        public boolean isSystemApp(String pkg, int uid) { return systemApps.contains(pkg); }
        public boolean isSignedWithPlatformKey(int uid) { return platformKey; }
        public void log(String line) { logs.add(line); }
        public void partial(String line) { partials.add(line); }
    }

    static String neither(String perm, String message) {
        return "SecurityException:" + (message != null ? message + ": " : "") + "Neither user 10123 nor current process has "
                + P + perm + ".";
    }

    static Fake app(int target) {
        return new Fake().install("com.app", 10123, target).install("com.other", 10456, 35);
    }

    public static void main(String[] a) {
        // ---- 1. getWifiEnabledState (:1973-1987): ACCESS_WIFI_STATE, then WIFI_STATE_DISABLED ----
        Fake f = app(35);
        WifiLogic l = new WifiLogic(f);
        eq(call(l::getWifiEnabledState), neither("ACCESS_WIFI_STATE", "WifiService"), "getWifiEnabledState without ACCESS_WIFI_STATE");
        f.grant("ACCESS_WIFI_STATE");
        eq(call(l::getWifiEnabledState), "ok:1", "getWifiEnabledState -> WIFI_STATE_DISABLED");
        check(f.calls.contains("enforce ACCESS_WIFI_STATE WifiService"), "ACCESS_WIFI_STATE enforced with message WifiService: " + f.calls);

        // ---- 2. getConnectionInfo (:5262-5271): ACCESS first, then checkPackage(uid, pkg) ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l2 = l;
        eq(call(() -> { l2.getConnectionInfo("com.other"); return "x"; }), neither("ACCESS_WIFI_STATE", "WifiService"),
                "getConnectionInfo: ACCESS checked before the package");
        f.grant("ACCESS_WIFI_STATE");
        eq(call(() -> { l2.getConnectionInfo("com.app"); return "x"; }), "ok:x", "getConnectionInfo own package passes");
        eq(call(() -> { l2.getConnectionInfo(null); return "x"; }), "SecurityException:Checking UID 10123 but Package Name is Null",
                "getConnectionInfo null package");
        eq(call(() -> { l2.getConnectionInfo("com.other"); return "x"; }), "SecurityException:Package com.other does not belong to 10123",
                "getConnectionInfo foreign package");
        eq(call(() -> { l2.getConnectionInfo("com.absent"); return "x"; }), "SecurityException:Package com.absent does not belong to 10123",
                "getConnectionInfo package not installed");

        // ---- 3. getScanResults (:5346-5371) + enforceCanAccessScanResults (WPU :567-640) ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l3 = l;
        final Fake f3 = f;
        eq(call(() -> l3.getScanResults("com.app", null)), neither("ACCESS_WIFI_STATE", "WifiService"),
                "getScanResults: ACCESS thrown (outside the try)");
        f.grant("ACCESS_WIFI_STATE");
        f.location = false; f.grant("ACCESS_FINE_LOCATION");
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:false", "location mode off -> null");
        eq(f.logs.get(f.logs.size() - 1), "Permission violation - getScanResults not allowed for uid=10123, packageName=com.app, "
                + "reason=java.lang.SecurityException: Location mode is disabled for the device", "getScanResults log line");
        f.location = true;
        eq(call(() -> l3.getScanResults("com.app", "feat")), "ok:true", "FINE + location on + ops allowed -> (empty) list");
        check(f.calls.contains("noteOp android:fine_location 10123 com.app") && f.calls.contains("noteOp android:wifi_scan 10123 com.app"),
                "FINE_LOCATION and WIFI_SCAN app-ops noted: " + f.calls);
        f.ops.put(WifiLogic.OPSTR_WIFI_SCAN, WifiLogic.MODE_IGNORED);
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:false", "WIFI_SCAN app-op ignored -> null");
        check(f.logs.get(f.logs.size() - 1).endsWith("UID 10123 has no wifi scan permission"), "wifi scan op log: " + f.logs);
        f.ops.clear();
        f.ops.put(WifiLogic.OPSTR_FINE_LOCATION, WifiLogic.MODE_IGNORED);
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:false", "FINE app-op ignored, target Q+ -> null");
        check(f.logs.get(f.logs.size() - 1).endsWith("UID 10123 has no location permission"), "no location log: " + f.logs);
        f.ops.clear();
        f.perms.remove(P + "ACCESS_FINE_LOCATION"); f.grant("ACCESS_COARSE_LOCATION");
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:false", "COARSE only, target Q+ -> null");
        f.targets.put("com.app@0", 28);
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:true", "COARSE only, pre-Q: COARSE suffices (FINE op noted first)");
        f.perms.remove(P + "ACCESS_COARSE_LOCATION");
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:false", "pre-Q without COARSE -> null");
        f.grant("ACCESS_COARSE_LOCATION"); f.ops.put(WifiLogic.OPSTR_FINE_LOCATION, WifiLogic.MODE_IGNORED);
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:true", "pre-Q COARSE + coarse op -> list");
        f.ops.put(WifiLogic.OPSTR_COARSE_LOCATION, WifiLogic.MODE_IGNORED);
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:false", "pre-Q COARSE, coarse op ignored -> null");
        f.ops.clear(); f.perms.remove(P + "ACCESS_COARSE_LOCATION"); f.targets.put("com.app@0", 35);
        f.grant("PEERS_MAC_ADDRESS");
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:true", "PEERS_MAC_ADDRESS stands in for app location");
        f.perms.remove(P + "PEERS_MAC_ADDRESS");
        f.location = false; f.grant("NETWORK_SETTINGS");
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:true", "NETWORK_SETTINGS bypasses location mode");
        f.perms.remove(P + "NETWORK_SETTINGS"); f.grant("RADIO_SCAN_WITHOUT_LOCATION");
        eq(call(() -> l3.getScanResults("com.app", null)), "ok:true", "RADIO_SCAN_WITHOUT_LOCATION bypass");
        check(f.calls.contains("perm RADIO_SCAN_WITHOUT_LOCATION -1 10123"), "bypass checked for the uid (pid -1): " + f.calls);
        eq(call(() -> l3.getScanResults("com.other", null)), "ok:false", "foreign package inside the try -> null");
        eq(call(() -> l3.getScanResults(null, null)), "ok:false", "null package inside the try -> null");

        // ---- 4. enforceChangePermission (:1523-1533) and startScan (:1272-1319) ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l4 = l;
        eq(call(() -> l4.startScan("com.app", null)), neither("CHANGE_WIFI_STATE", "WifiService"), "startScan without CHANGE_WIFI_STATE");
        eq(call(() -> l4.startScan("com.other", null)), "SecurityException:Package com.other does not belong to 10123",
                "startScan: AppOps checkPackage first");
        eq(call(() -> l4.startScan(null, null)), "NullPointerException:null", "startScan null package: AppOpsService requireNonNull");
        f.grant("CHANGE_WIFI_STATE");
        f.ops.put(WifiLogic.OPSTR_CHANGE_WIFI_STATE, WifiLogic.MODE_IGNORED);
        eq(call(() -> l4.startScan("com.app", null)), "ok:false", "CHANGE_WIFI_STATE op ignored -> false");
        f.ops.put(WifiLogic.OPSTR_CHANGE_WIFI_STATE, WifiLogic.MODE_ERRORED);
        eq(call(() -> l4.startScan("com.app", null)), "SecurityException:com.app from uid 10123 not allowed to perform CHANGE_WIFI_STATE",
                "CHANGE_WIFI_STATE op errored -> AppOpsManager.noteOp throws");
        f.ops.clear();
        f.location = false;
        eq(call(() -> l4.startScan("com.app", null)), "ok:false", "startScan without location -> false");
        check(f.logs.get(f.logs.size() - 1).startsWith("Permission violation - startScan not allowed for uid=10123"), "startScan log " + f.logs);
        f.location = true; f.grant("ACCESS_FINE_LOCATION");
        eq(call(() -> l4.startScan("com.app", null)), "ok:false", "startScan with every permission -> false (scanning disabled)");
        eq(f.logs.get(f.logs.size() - 1), "Failed to start scan", "scanning disabled log");
        f.perms.clear(); f.grant("NETWORK_SETTINGS");
        eq(call(() -> l4.startScan("com.app", null)), "ok:false", "NETWORK_SETTINGS bypasses CHANGE_WIFI_STATE (still false)");
        check(!f.calls.contains("enforce CHANGE_WIFI_STATE WifiService") || f.calls.lastIndexOf("enforce CHANGE_WIFI_STATE WifiService") < f.calls.lastIndexOf("perm NETWORK_SETTINGS 4321 10123"),
                "NETWORK_SETTINGS checked with the calling pid before CHANGE_WIFI_STATE");

        // ---- 5. setWifiEnabled (:1681-1697) ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l5 = l;
        eq(call(() -> l5.setWifiEnabled("com.app", true)), neither("CHANGE_WIFI_STATE", "WifiService"), "setWifiEnabled needs CHANGE_WIFI_STATE");
        f.grant("CHANGE_WIFI_STATE");
        eq(call(() -> l5.setWifiEnabled("com.app", true)), "ok:false", "setWifiEnabled third-party Q+ -> false");
        check(f.partials.isEmpty() && f.logs.contains("setWifiEnabled not allowed for uid=10123"), "Q+ refusal is AOSP's, no [PARTIAL]: " + f.partials + f.logs);
        f.targets.put("com.app@0", 29);
        eq(call(() -> l5.setWifiEnabled("com.app", true)), "ok:false", "target exactly Q -> refused");
        check(f.partials.isEmpty(), "target Q is not pre-Q: " + f.partials);
        f.targets.put("com.app@0", 28);
        eq(call(() -> l5.setWifiEnabled("com.app", false)), "ok:false", "pre-Q -> false");
        check(f.partials.size() == 1 && f.partials.get(0).startsWith("R-ADP-074 A-2 wifi setWifiEnabled: setWifiEnabled(false)") && f.partials.get(0).contains("AOSP would toggle"),
                "pre-Q answer is one A-2 [PARTIAL] line: " + f.partials);
        eq(call(() -> l5.setWifiEnabled("com.app", false)), "ok:false", "pre-Q again -> false");
        check(f.partials.size() == 1, "A-2 logged once per method: " + f.partials);
        f.targets.put("com.app@0", 35); f.systemApps.add("com.app"); f.partials.clear();
        final WifiLogic l5s = new WifiLogic(f);   // a fresh process: the A-2 line is per method per process
        eq(call(() -> l5s.setWifiEnabled("com.app", true)), "ok:false", "system app -> false");
        check(f.partials.size() == 1, "system app (AOSP toggles) -> [PARTIAL]: " + f.partials);
        f.systemApps.clear(); f.partials.clear();
        eq(call(() -> l5.setWifiEnabled("com.other", true)), "SecurityException:Package com.other does not belong to 10123", "foreign package");
        f.targets.remove("com.app@0");
        eq(call(() -> l5.setWifiEnabled("com.app", true)), "ok:false", "unknown targetSdk is not pre-Q (WPU :352-355)");
        check(f.partials.isEmpty(), "unknown target: no [PARTIAL] " + f.partials);

        // ---- 6. Wi-Fi locks (:6409-6465, WifiLockManager) ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l6 = l;
        final Object b1 = new Object(), b2 = new Object();
        eq(call(() -> l6.acquireWifiLock(b1, 1, "t", null)), "NullPointerException:Package name should not be null", "null package -> NPE (before WAKE_LOCK)");
        eq(call(() -> l6.acquireWifiLock(b1, 1, "t", "com.app")), neither("WAKE_LOCK", null), "acquire needs WAKE_LOCK (null message)");
        eq(call(() -> l6.releaseWifiLock(b1)), neither("WAKE_LOCK", null), "release needs WAKE_LOCK");
        f.grant("WAKE_LOCK");
        eq(call(() -> l6.acquireWifiLock(b1, 0, "t", "com.app")), "IllegalArgumentException:lockMode =0", "mode 0 invalid");
        eq(call(() -> l6.acquireWifiLock(b1, 5, "t", "com.app")), "IllegalArgumentException:lockMode =5", "mode 5 invalid");
        eq(call(() -> l6.acquireWifiLock(b1, WifiLogic.WIFI_MODE_FULL_HIGH_PERF, "t", "com.app")), "ok:true", "acquire");
        eq(call(() -> l6.acquireWifiLock(b1, WifiLogic.WIFI_MODE_FULL, "t2", "com.app")), "ok:false", "second acquire on the same binder -> false");
        eq(call(() -> l6.acquireWifiLock(b2, WifiLogic.WIFI_MODE_FULL_LOW_LATENCY, "t", "com.app")), "ok:true", "second binder");
        check(l.wifiLockCount() == 2, "two locks tracked: " + l.wifiLockCount());
        eq(call(() -> l6.releaseWifiLock(b1)), "ok:true", "release held lock");
        eq(call(() -> l6.releaseWifiLock(b1)), "ok:false", "release again -> false");
        eq(call(() -> l6.releaseWifiLock(new Object())), "ok:false", "release unknown -> false");
        check(l.wifiLockCount() == 1, "one lock left: " + l.wifiLockCount());
        eq(call(() -> { l6.updateWifiLockWorkSource(b2); return "x"; }), neither("UPDATE_DEVICE_STATS", null), "update needs UPDATE_DEVICE_STATS");
        f.grant("UPDATE_DEVICE_STATS");
        eq(call(() -> { l6.updateWifiLockWorkSource(b1); return "x"; }), "IllegalArgumentException:Wifi lock not active", "update released lock");
        eq(call(() -> { l6.updateWifiLockWorkSource(b2); return "x"; }), "ok:x", "update held lock");
        eq(call(() -> l6.acquireWifiLock(b1, WifiLogic.WIFI_MODE_SCAN_ONLY, "t", "com.app")), "ok:true", "re-acquire after release");

        // ---- 7. multicast locks (:6468-6498, WifiMulticastLockManager) ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l7 = l;
        eq(call(() -> { l7.acquireMulticastLock(b1, "m"); return "x"; }), neither("CHANGE_WIFI_MULTICAST_STATE", "WifiService"), "multicast needs CHANGE_WIFI_MULTICAST_STATE");
        eq(call(l7::isMulticastEnabled), neither("ACCESS_WIFI_STATE", "WifiService"), "isMulticastEnabled needs ACCESS");
        f.grant("CHANGE_WIFI_MULTICAST_STATE", "ACCESS_WIFI_STATE");
        eq(call(l7::isMulticastEnabled), "ok:false", "no multicast lock");
        l.acquireMulticastLock(b1, "m"); l.acquireMulticastLock(b1, "m");
        eq(call(l7::isMulticastEnabled), "ok:true", "multicast lock held");
        l.releaseMulticastLock(b1, "other");
        l.releaseMulticastLock(b2, "m");
        l.releaseMulticastLock(b1, "m");
        eq(call(l7::isMulticastEnabled), "ok:true", "one of two acquisitions still held");
        l.releaseMulticastLock(b1, "m");
        eq(call(l7::isMulticastEnabled), "ok:false", "both released");

        // ---- 8. registrations (RemoteCallbackList semantics) ----
        l = new WifiLogic(app(35));
        check(l.register("scanResults", b1) && l.register("scanResults", b1), "register answers true, also again");
        check(l.registrationCount("scanResults") == 1, "same binder de-duplicated: " + l.registrationCount("scanResults"));
        l.register("scanResults", b2); l.register("softAp", b1);
        check(l.registrationCount("scanResults") == 2 && l.registrationCount("softAp") == 1, "kinds independent");
        check(l.unregister("scanResults", b1) && !l.unregister("scanResults", b1), "one unregister removes; second -> false");
        check(l.registrationCount("scanResults") == 1 && l.registrationCount("softAp") == 1, "the other binder / kind kept");
        check(!l.unregister("never", b1) && !l.unregister("scanResults", null), "unknown kind / null -> false");

        // ---- 9. privileged-check helpers ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l9 = l;
        eq(call(() -> { l9.requireSettingsOrSuw(); return "x"; }), "SecurityException:WifiService: Permission denied", "isSettingsOrSuw denial");
        eq(call(() -> { l9.requirePrivileged(); return "x"; }), "SecurityException:WifiService: Permission denied", "isPrivileged denial");
        eq(call(() -> { l9.requireSettingsOrSuwOrCarrierProvisioner(); return "x"; }), "SecurityException:WifiService: Permission denied", "carrier provisioner denial");
        eq(call(() -> { l9.denyUnlessUid("Uid={uid}, x", WifiLogic.MANAGE_WIFI_NETWORK_SELECTION, WifiLogic.NETWORK_SETTINGS); return "x"; }),
                "SecurityException:Uid=10123, x", "uid denial message");
        check(f.calls.contains("perm MANAGE_WIFI_NETWORK_SELECTION -1 10123") && f.calls.contains("perm NETWORK_SETTINGS -1 10123"),
                "uid checks use pid -1 (WifiPermissionsWrapper): " + f.calls);
        eq(call(() -> { l9.denyUnlessCalling("u {uid}/{pid}", WifiLogic.DUMP); return "x"; }), "SecurityException:u 10123/4321", "calling denial message");
        eq(call(() -> { l9.enforceAnyPermissionOf(WifiLogic.NETWORK_SETTINGS, WifiLogic.OVERRIDE_WIFI_CONFIG); return "x"; }),
                "SecurityException:Requires one of the following permissions: android.permission.NETWORK_SETTINGS, android.permission.OVERRIDE_WIFI_CONFIG.",
                "enforceAnyPermissionOf message");
        eq(call(() -> { l9.enforceNetworkStackPermission(); return "x"; }), neither("MAINLINE_NETWORK_STACK", "WifiService"),
                "NETWORK_STACK missing -> MAINLINE_NETWORK_STACK enforced");
        eq(call(() -> { l9.enforceNetworkSettingsPermission(); return "x"; }), neither("NETWORK_SETTINGS", "WifiService"), "NETWORK_SETTINGS enforced");
        f.grant("NETWORK_SETUP_WIZARD");
        eq(call(() -> { l9.requireSettingsOrSuw(); return "x"; }), "ok:x", "NETWORK_SETUP_WIZARD passes isSettingsOrSuw");
        eq(call(() -> { l9.requirePrivileged(); return "x"; }), "ok:x", "NETWORK_SETUP_WIZARD is privileged");
        f.perms.clear(); f.grant("NETWORK_STACK");
        eq(call(() -> { l9.enforceNetworkStackPermission(); return "x"; }), "ok:x", "NETWORK_STACK passes");
        eq(call(() -> { l9.requireSettingsOrSuw(); return "x"; }), "SecurityException:WifiService: Permission denied", "NETWORK_STACK is not settings / SUW");
        f.perms.clear(); f.platformKey = true;
        check(l.isPrivileged(), "platform-signed is privileged");
        f.platformKey = false;
        check(!l.isPrivileged(), "ordinary app is not privileged");
        f.grant("NETWORK_CARRIER_PROVISIONING");
        eq(call(() -> { l9.requireSettingsOrSuwOrCarrierProvisioner(); return "x"; }), "ok:x", "carrier provisioner passes");
        l.privileged("m");
        check(f.partials.size() == 1 && f.partials.get(0).contains("wifi m: privileged caller uid 10123"), "privileged path logged: " + f.partials);
        l.a2("x", "y"); l.a2("x", "y"); l.a2("z", "w");
        check(f.partials.size() == 3 && f.partials.get(1).equals("R-ADP-074 A-2 wifi x: y"), "A-2 logged once per method: " + f.partials);

        // ---- 10. legacy network calls (disconnect / reconnect / ... :3732-4863) ----
        f = app(35).grant("CHANGE_WIFI_STATE"); l = new WifiLogic(f);
        final WifiLogic l10 = l;
        eq(call(() -> l10.legacyNetworkCall("com.app", false)), "ok:false", "Q+ app refused");
        f.targets.put("com.app@0", 28);
        eq(call(() -> l10.legacyNetworkCall("com.app", false)), "ok:true", "pre-Q app passes");
        eq(call(() -> l10.legacyNetworkCall(null, true)), "NullPointerException:null", "enableNetwork(null): AppOps NPE before the IAE");
        f.ops.put(WifiLogic.OPSTR_CHANGE_WIFI_STATE, WifiLogic.MODE_IGNORED);
        eq(call(() -> l10.legacyNetworkCall("com.app", false)), "ok:false", "op ignored -> false");
        f.ops.clear(); f.targets.put("com.app@0", 35); f.systemApps.add("com.app");
        eq(call(() -> l10.legacyNetworkCall("com.app", false)), "ok:true", "system app passes");

        // ---- 11. getConfiguredNetworks (:3898-3967) ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l11 = l;
        eq(call(() -> { l11.getConfiguredNetworks("com.app", null, false); return "x"; }), neither("ACCESS_WIFI_STATE", "WifiService"), "needs ACCESS");
        f.grant("ACCESS_WIFI_STATE");
        eq(call(() -> { l11.getConfiguredNetworks(null, null, false); return "x"; }), "SecurityException:Checking UID 10123 but Package Name is Null", "null package");
        eq(call(() -> { l11.getConfiguredNetworks("com.app", null, false); return "x"; }), "ok:x", "no location -> empty list");
        check(f.logs.get(f.logs.size() - 1).startsWith("Permission violation - getConfiguredNetworks not allowed for uid=10123"), "log " + f.logs);
        eq(call(() -> { l11.getConfiguredNetworks("com.app", null, true); return "x"; }), "SecurityException:Not a DO, PO, carrier or privileged app",
                "callerNetworksOnly needs DO / PO / privileged");

        // ---- 12. RssiUtil.calculateSignalLevel with the default thresholds ----
        int[][] rssi = {{-127, 0}, {-89, 0}, {-88, 1}, {-78, 1}, {-77, 2}, {-67, 2}, {-66, 3}, {-56, 3}, {-55, 4}, {0, 4}};
        for (int[] r : rssi) check(WifiLogic.calculateSignalLevel(r[0]) == r[1], "level(" + r[0] + ") = " + WifiLogic.calculateSignalLevel(r[0]));

        // ---- 13. network suggestions (:7057-7166) ----
        f = app(35).grant("CHANGE_WIFI_STATE"); l = new WifiLogic(f);
        final WifiLogic l13 = l;
        eq(call(() -> l13.addNetworkSuggestions(true, "com.app")), "ok:0", "add null list -> SUCCESS");
        eq(call(() -> l13.addNetworkSuggestions(false, "com.app")), "ok:1", "add list -> ERROR_INTERNAL (A-2)");
        check(f.partials.size() == 1 && f.partials.get(0).contains("addNetworkSuggestions"), "A-2 logged: " + f.partials);
        eq(call(() -> l13.removeNetworkSuggestions(false, "com.app", 0)), "ok:5", "remove invalid action");
        eq(call(() -> l13.removeNetworkSuggestions(true, "com.app", WifiLogic.ACTION_REMOVE_SUGGESTION_LINGER)), "ok:0", "remove null -> SUCCESS");
        eq(call(() -> l13.removeNetworkSuggestions(false, "com.app", WifiLogic.ACTION_REMOVE_SUGGESTION_DISCONNECT)), "ok:5", "remove never-added -> REMOVE_INVALID");
        f.ops.put(WifiLogic.OPSTR_CHANGE_WIFI_STATE, WifiLogic.MODE_IGNORED);
        eq(call(() -> l13.addNetworkSuggestions(true, "com.app")), "ok:2", "op ignored -> APP_DISALLOWED");
        eq(call(() -> l13.removeNetworkSuggestions(true, "com.app", 1)), "ok:2", "remove: op ignored -> APP_DISALLOWED");
        eq(call(() -> l13.suggestionUserApprovalStatus("com.app")), "ok:3", "approval REJECTED_BY_USER when the op is ignored");
        check(f.calls.contains("checkOp android:change_wifi_state 10123 com.app"), "approval status checks (not notes) the op: " + f.calls);
        f.ops.clear();
        eq(call(() -> l13.suggestionUserApprovalStatus("com.app")), "ok:0", "approval UNKNOWN");
        eq(call(() -> { l13.getNetworkSuggestions("com.other"); return "x"; }), "SecurityException:Package com.other does not belong to 10123",
                "getNetworkSuggestions: package before ACCESS");
        eq(call(() -> { l13.getNetworkSuggestions("com.app"); return "x"; }), neither("ACCESS_WIFI_STATE", "WifiService"), "getNetworkSuggestions needs ACCESS");

        // ---- 14. nearby devices / location helpers ----
        f = app(35); l = new WifiLogic(f);
        final WifiLogic l14 = l;
        eq(call(() -> { l14.enforceNearbyDevicesPermission(false, false, -1, null, "null", false); return "x"; }),
                "SecurityException:enforceNearbyDevicesPermission attributionSource is null", "no attribution source");
        eq(call(() -> { l14.enforceNearbyDevicesPermission(true, false, 10123, "com.app", "AS", false); return "x"; }),
                "SecurityException:enforceNearbyDevicesPermission invalid attribution source=AS", "attribution uid mismatch");
        eq(call(() -> { l14.enforceNearbyDevicesPermission(true, true, 10123, "com.other", "AS", false); return "x"; }),
                "SecurityException:Package com.other does not belong to 10123", "attribution package check");
        eq(call(() -> { l14.enforceNearbyDevicesPermission(true, true, 10123, "com.app", "AS", false); return "x"; }),
                "SecurityException:package=com.app UID=10123 does not have nearby devices permission.", "no NEARBY_WIFI_DEVICES");
        f.grant("NEARBY_WIFI_DEVICES");
        eq(call(() -> { l14.enforceNearbyDevicesPermission(true, true, 10123, "com.app", "AS", false); return "x"; }), "ok:x", "NEARBY granted");
        f.location = false;
        eq(call(() -> { l14.enforceNearbyDevicesPermission(true, true, 10123, "com.app", "AS", true); return "x"; }),
                "SecurityException:Location mode is disabled for the device", "nearby with location, mode off");
        f.location = true;
        eq(call(() -> { l14.enforceNearbyDevicesPermission(true, true, 10123, "com.app", "AS", true); return "x"; }),
                "SecurityException:package=com.app, UID=10123 does not have Fine Location permission", "nearby with location, no FINE");
        f.grant("ACCESS_FINE_LOCATION");
        eq(call(() -> { l14.enforceNearbyDevicesPermission(true, true, 10123, "com.app", "AS", true); return "x"; }), "ok:x", "nearby + FINE");
        f.perms.clear();
        eq(call(() -> { l14.enforceLocationPermissionInManifest(true); return "x"; }),
                "SecurityException:UID 10123 does not have Location permission (isCoarseOnly = true )", "manifest location message");
        eq(call(() -> { l14.enforceLocationPermission("com.app", null); return "x"; }),
                "SecurityException:UID 10123 does not have Coarse/Fine Location permission", "enforceLocationPermission message");
        check(!l.checkCallersCoarseLocationPermission("com.app", null, "getCountryCode"), "no COARSE -> false");
        f.grant("ACCESS_COARSE_LOCATION");
        check(l.checkCallersCoarseLocationPermission("com.app", null, "getCountryCode"), "COARSE + op -> true");
        eq(call(() -> { l14.requireChangePermission("com.app"); return "x"; }), neither("CHANGE_WIFI_STATE", "WifiService"), "requireChangePermission enforces");
        f.grant("CHANGE_WIFI_STATE"); f.ops.put(WifiLogic.OPSTR_CHANGE_WIFI_STATE, WifiLogic.MODE_IGNORED);
        eq(call(() -> { l14.requireChangePermission("com.app"); return "x"; }), "SecurityException:Caller does not hold CHANGE_WIFI_STATE permission",
                "requireChangePermission: op ignored");
        eq(call(() -> { l14.requireOrganizationOwnedDeviceAdmin("com.app"); return "x"; }),
                "SecurityException:Caller is not device owner or profile owner of an organization owned device", "no organization-owned admin");
        eq(call(() -> { l14.checkPackage(l14.wifiDialogApkPkgName()); return "x"; }), "SecurityException:Checking UID 10123 but Package Name is Null",
                "replyTo*Dialog: no WifiDialog APK");

        // ---- 15. secondary user: packages looked up in the caller's user ----
        f = new Fake(); f.uid = 1010123; f.install("com.app", 1010123, 28); f.install("com.app", 10123, 35);
        f.grant("CHANGE_WIFI_STATE");
        l = new WifiLogic(f);
        check(l.legacyNetworkCall("com.app", false), "user 10: package and targetSdk from user 10: " + f.calls);
        check(f.calls.contains("uid com.app@10") && f.calls.contains("sdk com.app@10"), "lookups in user 10: " + f.calls);

        System.out.println("passed=" + passed);
        for (String s : fails) System.out.println(s);
        System.exit(fails.isEmpty() ? 0 : 1);
    }
}
'''


def strip(t):
    """Java / AIDL source without comments; string literals kept."""
    out, i, n = [], 0, len(t)
    while i < n:
        c = t[i]
        if c == '"' or c == "'":
            j = i + 1
            while j < n and t[j] != c:
                j += 2 if t[j] == '\\' else 1
            out.append(t[i:j + 1])
            i = j + 1
        elif t.startswith('//', i):
            j = t.find('\n', i)
            i = n if j < 0 else j
        elif t.startswith('/*', i):
            j = t.find('*/', i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def block_end(t, start):
    """Index just past the '}' closing the block whose '{' precedes start (strings / chars skipped)."""
    depth, i, n = 1, start, len(t)
    while i < n:
        c = t[i]
        if c == '"' or c == "'":
            j = i + 1
            while j < n and t[j] != c:
                j += 2 if t[j] == '\\' else 1
            i = j + 1
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def aidl_methods(aosp):
    """[(name, return type, [param types], oneway)] in AIDL order; in/out dropped as the Java backend does."""
    s = strip((aosp / A_AIDL).read_text())
    body = s[s.index('interface IWifiManager'):]
    body = body[body.index('{') + 1:body.rindex('}')]
    out = []
    for decl in body.split(';'):
        d = ' '.join(decl.split())
        if not d:
            continue
        d = re.sub(r'@\w+(\([^)]*\))?\s*', '', d)
        oneway = d.startswith('oneway ')
        if oneway:
            d = d[len('oneway '):]
        m = re.match(r'(.+?)\s+(\w+)\s*\((.*)\)$', d)
        ps, depth, cur = [], 0, ''
        for ch in m.group(3):
            depth += (ch == '<') - (ch == '>')
            if ch == ',' and depth == 0:
                ps.append(cur.strip())
                cur = ''
            else:
                cur += ch
        if cur.strip():
            ps.append(cur.strip())
        types = [re.sub(r'^(in|out|inout)\s+', '', p).rsplit(' ', 1)[0].strip() for p in ps]
        out.append((m.group(2), m.group(1).strip(), types, oneway))
    return out


def java_type(t):
    return 'TetheringManager.TetheringRequest' if t == 'TetheringRequest' else t


def adapter_methods(src):
    """name -> (return type, [param types], body) for the adapter's own @Override public methods."""
    out = {}
    for m in re.finditer(r'\n    @Override\n    public ([\w.<>\[\], ]+?) (\w+)\(([^)]*)\) \{', src):
        end = block_end(src, m.end())
        params = [p.strip().rsplit(' ', 1)[0] for p in m.group(3).split(',')] if m.group(3).strip() else []
        out[m.group(2)] = (m.group(1), [' '.join(p.split()) for p in params], src[m.end():end - 1])
    return out


CALL_RE = re.compile(r'mLogic\.(\w+)\(|WifiLogic\.(checkArgument|checkNotNull|calculateSignalLevel)\(|(enforceNearby)\(')


def calls_of(body):
    return [a or b or c for a, b, c in CALL_RE.findall(strip(body))]


def logic_closure(logic_src):
    """WifiLogic method -> every WifiLogic method it reaches (by name)."""
    s = strip(logic_src)
    bodies = {}
    for m in re.finditer(r'\n    (?:static )?[\w<>\[\]]+ (\w+)\([^)]*\) \{', s):
        bodies.setdefault(m.group(1), '')
        bodies[m.group(1)] += s[m.end():block_end(s, m.end())]
    direct = {k: set(re.findall(r'\b(\w+)\(', v)) & set(bodies) for k, v in bodies.items()}
    closure = {}
    for k in bodies:
        seen, todo = set(), [k]
        while todo:
            x = todo.pop()
            for y in direct.get(x, ()):
                if y not in seen:
                    seen.add(y)
                    todo.append(y)
        closure[k] = seen | {k}
    return closure


# A WifiServiceImpl permission helper called before the method hands work to its Wi-Fi thread -> the WifiLogic names
# that stand for it in the adapter (directly or through a WifiLogic method that reaches them).
HELPERS = [
    ('access', r'\benforceAccessPermission\(|\bisFeatureSupported\(', {'enforceAccessPermission'}),
    ('settings', r'\benforceNetworkSettingsPermission\(', {'enforceNetworkSettingsPermission'}),
    ('stack', r'\benforceNetworkStackPermission\(', {'enforceNetworkStackPermission'}),
    ('change', r'\benforceChangePermission\(', {'enforceChangePermission', 'requireChangePermission'}),
    ('credential', r'\benforceReadCredentialPermission\(', {'enforceReadCredentialPermission'}),
    ('multicast', r'\benforceMulticastChangePermission\(', {'enforceMulticastChangePermission'}),
    ('restart', r'\benforceRestartWifiSubsystemPermission\(', {'enforceRestartWifiSubsystemPermission'}),
    ('suw', r'\bisSettingsOrSuw\(', {'requireSettingsOrSuw', 'denyUnlessCalling'}),
    ('carrierProvisioner', r'\bisSettingsOrSuwOrCarrierProvisioner\(', {'requireSettingsOrSuwOrCarrierProvisioner'}),
    ('privileged', r'\bisPrivileged\(', {'isPrivileged', 'requirePrivileged'}),
    ('any', r'\benforceAnyPermissionOf\(', {'enforceAnyPermissionOf'}),
    ('enforce', r'mContext\.enforceCallingOrSelfPermission\(', {'enforce', 'enforceNoMessage', 'enforceNetworkSettingsPermission'}),
    ('package', r'(mWifiPermissionsUtil|mAppOps)\.checkPackage\(', {'checkPackage', 'appOpsCheckPackage'}),
    ('manifestLocation', r'\benforceLocationPermissionInManifest\(', {'enforceLocationPermissionInManifest'}),
    ('location', r'\benforceLocationPermission\(', {'enforceLocationPermission'}),
    ('nearby', r'\benforceNearbyDevicesPermission\(', {'enforceNearby', 'enforceNearbyDevicesPermission'}),
    ('scanResults', r'\benforceCanAccessScanResults\(', {'enforceCanAccessScanResults'}),
    ('coarse', r'\bcheckCallersCoarseLocationPermission\(', {'checkCallersCoarseLocationPermission'}),
    ('q', r'\bisTargetSdkLessThanQOrPrivileged\(', {'isTargetSdkLessThanQOrPrivileged'}),
    ('r', r'\bisTargetSdkLessThanROrPrivileged\(', {'isTargetSdkLessThanROrPrivileged'}),
    ('t', r'\bisPlatformOrTargetSdkLessThanT\(', {'isPlatformOrTargetSdkLessThanT'}),
    ('u', r'\bisPlatformOrTargetSdkLessThanU\(', {'isPlatformOrTargetSdkLessThanU'}),
    ('uidPermission', r'mWifiPermissionsUtil\.check(NetworkSettings|ManageWifiNetworkSelection|NetworkSetupWizard|ConfigOverride|'
     r'ManageWifiInterfaces|NetworkStack|MainlineNetworkStack|RequestCompanionProfileAutomotiveProjection)Permission\(',
     {'denyUnlessUid', 'denyUnlessCalling', 'checkNetworkSettingsUid'}),
    ('callingPermission', r'\bcheck(NetworkSettings|MainlineNetworkStack|ManageDeviceAdmins)Permission\(\s*Binder\.getCallingPid|'
     r'mContext\.checkPermission\(', {'denyUnlessCalling', 'denyUnlessUid'}),
]
_BEHIND = 'reached only past a check no app passes (signature|privileged permission); the adapter logs privileged() there'
# (method, helper key) where WifiServiceImpl's helper is not a check of the caller, or is never reached in this state.
HELPER_EXEMPT = {
    ('validateSoftApConfiguration', 'suw'): 'isSettingsOrSuw / NETWORK_STACK only pick the validation strictness (:2126-2133)',
    ('validateSoftApConfiguration', 'callingPermission'): 'idem',
    ('removeQosPolicies', 'package'): 'ApplicationQosPolicyRequestHandler.isFeatureEnabled() is false without a HAL: returns first',
    ('removeQosPolicies', 'uidPermission'): 'idem',
    ('removeAllQosPolicies', 'package'): 'idem',
    ('removeAllQosPolicies', 'uidPermission'): 'idem',
    ('getPrivilegedConfiguredNetworks', 'package'): _BEHIND + ' (READ_WIFI_CREDENTIAL)',
    ('getPrivilegedConfiguredNetworks', 'nearby'): _BEHIND, ('getPrivilegedConfiguredNetworks', 'scanResults'): _BEHIND,
    ('getPrivilegedConfiguredNetworks', 't'): _BEHIND,
    ('getPrivilegedConnectedNetwork', 'package'): _BEHIND + ' (READ_WIFI_CREDENTIAL)',
    ('getPrivilegedConnectedNetwork', 'nearby'): _BEHIND, ('getPrivilegedConnectedNetwork', 'scanResults'): _BEHIND,
    ('getPrivilegedConnectedNetwork', 't'): _BEHIND,
    ('queryPrivilegedConfiguredNetworks', 'nearby'): _BEHIND + ' (READ_WIFI_CREDENTIAL)',
    ('factoryReset', 'change'): _BEHIND + ' (NETWORK_SETTINGS)', ('factoryReset', 'package'): _BEHIND,
    ('forget', 'uidPermission'): 'NETWORK_SETTINGS only selects a metrics event, past isPrivileged',
    ('getPasspointConfigurations', 'uidPermission'): 'NETWORK_SETTINGS / SETUP_WIZARD only select which profiles are listed; none is installed',
    ('getConfiguredNetworks', 'q'): 'only selects which saved networks are listed; none is saved',
    ('addNetworkSuggestions', 'privileged'): 'exempts from the DISALLOW_ADD_WIFI_CONFIG restriction, which is not set',
    ('registerSuggestionConnectionStatusListener', 'location'): 'the pre-T branch (SdkLevel.isAtLeastT() is true on AOSP 17)',
}
# The A-2 rows whose [PARTIAL] line is written inside WifiLogic.
A2_IN_LOGIC = {'addNetworkSuggestions', 'setWifiEnabled'}
# Independent of the table: what these methods must hand to WifiLogic, in order.
EXPECT = {
    'getWifiEnabledState': ['getWifiEnabledState'],
    'getConnectionInfo': ['getConnectionInfo'],
    'getScanResults': ['getScanResults'],
    'startScan': ['startScan'],
    'setWifiEnabled': ['setWifiEnabled'],
    'acquireWifiLock': ['acquireWifiLock'],
    'releaseWifiLock': ['releaseWifiLock'],
    'updateWifiLockWorkSource': ['updateWifiLockWorkSource'],
    'isFeatureSupported': ['enforceAccessPermission'],
    'getDhcpInfo': ['enforceAccessPermission', 'checkPackage'],
    'getWifiApEnabledState': ['enforceAccessPermission'],
    'isScanThrottleEnabled': ['enforceAccessPermission'],
    'getFactoryMacAddresses': ['denyUnlessUid'],
    'addWifiStateChangedListener': ['enforceAccessPermission', 'checkArgument', 'register'],
    'removeWifiStateChangedListener': ['enforceAccessPermission', 'checkArgument', 'unregister'],
    'registerScanResultsCallback': ['checkArgument', 'enforceAccessPermission', 'register'],
    'unregisterScanResultsCallback': ['checkArgument', 'enforceAccessPermission', 'unregister'],
    'allowAutojoin': ['enforceNetworkSettingsPermission', 'privileged'],
    'factoryReset': ['enforceNetworkSettingsPermission', 'privileged'],
    'startSoftAp': ['enforceNetworkStackPermission', 'checkPackage', 'privileged'],
    'getCurrentNetwork': ['requireSettingsOrSuw'],
    'addNetworkSuggestions': ['addNetworkSuggestions'],
    'getConfiguredNetworks': ['getConfiguredNetworks'],
    'calculateSignalLevel': ['calculateSignalLevel'],
    'disconnect': ['legacyNetworkCall'],
    'getCountryCode': ['checkPackage', 'checkNetworkSettingsUid', 'checkCallersCoarseLocationPermission', 'a2'],
}
# A fixed answer an override must return (the device model); checked on the override's return statements.
RETURNS = {
    'getConnectionInfo': 'new WifiInfo()', 'getDhcpInfo': 'new DhcpInfo()', 'getFactoryMacAddresses': 'new String[0]',
    'getWifiApEnabledState': 'WifiLogic.WIFI_AP_STATE_DISABLED', 'isFeatureSupported': 'false',
    'getCurrentNetwork': 'null', 'is24GHzBandSupported': 'true', 'is5GHzBandSupported': 'false',
    'is6GHzBandSupported': 'false', 'is60GHzBandSupported': 'false', 'isWifiStandardSupported': 'false',
    'getVerboseLoggingLevel': '0', 'isPnoSupported': 'false', 'getMaxNumberOfChannelsPerRequest': '5',
    'getOemPrivilegedWifiAdminPackages': 'new String[0]', 'isScanThrottleEnabled': 'true',
    'getStaConcurrencyForMultiInternetMode': '0', 'matchProviderWithCurrentNetwork': '0',
    'getCurrentNetworkWpsNfcConfigurationToken': 'null', 'isDefaultCoexAlgorithmEnabled': 'false',
}


def read_tsv(root):
    rows = {}
    for line in (root / TSV).read_text().splitlines():
        if not line or line.startswith('#'):
            continue
        c = line.split('\t')
        while len(c) < 8:
            c.append('')
        rows[c[0]] = dict(line=c[1], oneway=c[2], status=c[3], check=c[4], result=c[5], calls=c[6], note=c[7])
    return rows


STATS = []


def audit(root, aosp):
    fails = []
    logic = (root / LOGIC).read_text()
    adapter = (root / ADAPTER).read_text()
    a = strip(adapter)
    # ---- identity: nothing invented, nothing read from hardware ----
    code = strip(logic) + a
    if re.search(r'\b([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b', code):
        fails.append('FAIL a MAC-address literal in the code')
    bare = re.sub(r'"(\\.|[^"\\])*"', '""', code)   # string literals (AOSP messages) out of the way
    for bad in (r'\bSystemProperties\b', r'\bNetworkInterface\b', r'getHardwareAddress', r'/sys/class/net', r'\bwlan\d',
                r'WifiSsid\.from\w*\(', r'MacAddress\.from\w*\(', r'WifiInfo\.Builder', r'\.set(SSID|Ssid|BSSID|Bssid|MacAddress)\(',
                r'new ScanResult\(', r'Settings\.(Global|Secure|System)', r'getConnectionInfo\(\)\.', r'ro\.\w'):
        if re.search(bad, bare):
            fails.append('FAIL identity / hardware source in the code: %s' % bad)
    if re.search(r'"\\"[^"]*\\""', code):
        fails.append('FAIL a quoted-SSID literal in the code')
    # ---- class shape ----
    if not re.search(r'public final class WifiManagerAdapter extends IWifiManager\.Stub\b', a):
        fails.append('FAIL adapter does not extend IWifiManager.Stub')
    if not re.search(r'public static WifiManagerAdapter getInstance\(\)', a):
        fails.append('FAIL adapter has no public static getInstance()')
    if 'import com.android.wifi.x.com.android.modules.utils.ParceledListSlice;' not in a:
        fails.append('FAIL adapter does not use the jarjar\'d ParceledListSlice of framework-wifi')
    if not re.search(r'ctx\.checkPermission\(permission, pid, uid\)\s*==\s*PackageManager\.PERMISSION_GRANTED', a):
        fails.append('FAIL AndroidHost.hasPermission does not check the given pid / uid')
    if 'ctx.enforceCallingOrSelfPermission(permission, message);' not in a:
        fails.append('FAIL AndroidHost.enforcePermission is not Context.enforceCallingOrSelfPermission')
    if re.search(r'^import android\.', strip(logic), re.M):
        fails.append('FAIL WifiLogic imports Android types')
    # ---- every AIDL method, with the AIDL's types ----
    aidl = aidl_methods(aosp)
    names = [x[0] for x in aidl]
    ms = adapter_methods(a)
    if sorted(ms) != sorted(names):
        fails.append('FAIL adapter overrides != AIDL: missing %s extra %s'
                     % (sorted(set(names) - set(ms)), sorted(set(ms) - set(names))))
    wsi = (aosp / A_WSI).read_text().split('\n')
    wsi_text = '\n'.join(wsi)
    rows = read_tsv(root)
    if sorted(rows) != sorted(names):
        fails.append('FAIL %s rows != AIDL: missing %s extra %s' % (TSV, sorted(set(names) - set(rows)), sorted(set(rows) - set(names))))
    closure = logic_closure(logic)
    for name, ret, types, oneway in aidl:
        if name not in ms:
            continue
        aret, atypes, body = ms[name]
        if aret != java_type(ret) or atypes != [java_type(t) for t in types]:
            fails.append('FAIL %s signature %s(%s) != AIDL %s(%s)' % (name, aret, atypes, ret, types))
        calls = calls_of(body)
        sb = strip(body)
        if oneway and not (sb.strip().startswith('try {') and 'catch (RuntimeException e)' in sb and 'onewayFailed(' in sb):
            fails.append('FAIL oneway %s does not drop its exceptions as Binder does' % name)
        if name in EXPECT and [c for c in calls if c not in ('checkArgument', 'checkNotNull')] != \
                [c for c in EXPECT[name] if c not in ('checkArgument', 'checkNotNull')]:
            fails.append('FAIL %s hands %s to WifiLogic, expected %s' % (name, calls, EXPECT[name]))
        if name in EXPECT and 'checkArgument' in EXPECT[name] and calls[:len(EXPECT[name])] != EXPECT[name]:
            fails.append('FAIL %s order %s, expected %s' % (name, calls, EXPECT[name]))
        if name in RETURNS:
            rets = set(x.strip() for x in re.findall(r'\breturn ([^;]+);', sb))
            if rets != {RETURNS[name]}:
                fails.append('FAIL %s returns %s, the device model says %s' % (name, sorted(rets), RETURNS[name]))
        row = rows.get(name)
        if row is None:
            continue
        if row['calls'] != ','.join(calls):
            fails.append('FAIL %s: table says calls %s, adapter makes %s' % (name, row['calls'], ','.join(calls)))
        if row['oneway'] != ('oneway' if oneway else ''):
            fails.append('FAIL %s: table oneway flag wrong' % name)
        if row['status'] not in ('A-1', 'A-2'):
            fails.append('FAIL %s: status %r' % (name, row['status']))
        logs = re.search(r'^\s*mLogic\.a2\(', sb, re.M) is not None or name in A2_IN_LOGIC
        if row['status'] == 'A-2' and not logs:
            fails.append('FAIL %s is A-2 but answers silently (no [PARTIAL] line)' % name)
        if row['status'] == 'A-1' and 'a2' in calls:
            fails.append('FAIL %s is A-1 but logs an A-2 line' % name)
        if not row['check'] or not row['result']:
            fails.append('FAIL %s: table row lacks the AOSP check / A-1 result' % name)
        ln = int(row['line']) if row['line'].isdigit() else 0
        if not (0 < ln <= len(wsi) and re.search(r'\b%s\s*\(|^\s+%s\($' % (name, name), wsi[ln - 1] + ' ' + (wsi[ln] if ln < len(wsi) else ''))):
            fails.append('FAIL %s: WifiServiceImpl line %s is not its declaration' % (name, row['line']))
            continue
        # every permission helper before the hand-off to the Wi-Fi thread has its counterpart
        start = wsi_text.index('{', sum(len(x) + 1 for x in wsi[:ln - 1])) + 1
        wbody = strip(wsi_text[start:block_end(wsi_text, start) - 1])
        cut = wbody.find('mWifiThreadRunner')
        pre = wbody if cut < 0 else wbody[:cut]
        reach = set()
        for c in calls:
            reach |= closure.get(c, {c})
        for key, pat, want in HELPERS:
            if re.search(pat, pre) and not (reach & want) and (name, key) not in HELPER_EXEMPT:
                fails.append('FAIL %s: WifiServiceImpl calls %s first, the adapter has none of %s' % (name, pat, sorted(want)))
    st = {}
    for r in rows.values():
        st[r['status']] = st.get(r['status'], 0) + 1
    STATS[:] = ['table: %d methods, %s' % (len(rows), ', '.join('%s %d' % kv for kv in sorted(st.items())))]
    # ---- core bodies ----
    for name, needle in (('getConnectionInfo', 'return new WifiInfo();'),
                         ('getScanResults', 'return null;'),
                         ('addWifiStateChangedListener', 'listener.onWifiStateChanged();'),
                         ('addSuggestionUserApprovalStatusListener', 'mLogic.suggestionUserApprovalStatus(packageName)')):
        if name in ms and needle not in ms[name][2]:
            fails.append('FAIL %s lacks %s' % (name, needle))
    # ---- the route ----
    sm = strip((root / SM).read_text())
    if not re.search(r'case "wifi":\s*return getAdapterBinder\("adapter\.wifi\.WifiManagerAdapter"\);', sm):
        fails.append('FAIL OHServiceManager: no "wifi" route to WifiManagerAdapter')
    fails += pins(aosp)
    return fails


def pins(aosp):
    """AOSP 17 still says what the adapter / WifiLogic follow: (file, line or 0 = anywhere, text)."""
    fails = []
    P = [
        (A_WSI, 286, 'private static final String TAG = "WifiService";'),
        (A_WSI, 1504, 'private void enforceAccessPermission() {'),
        (A_WSI, 1505, 'mContext.enforceCallingOrSelfPermission(android.Manifest.permission.ACCESS_WIFI_STATE,'),
        (A_WSI, 1523, 'private int enforceChangePermission(String callingPackage) {'),
        (A_WSI, 1524, 'mAppOps.checkPackage(Binder.getCallingUid(), callingPackage);'),
        (A_WSI, 1531, 'return mAppOps.noteOp('),
        (A_WSI, 1450, 'private boolean isSettingsOrSuw(int pid, int uid) {'),
        (A_WSI, 1438, 'private boolean isPrivileged(int pid, int uid) {'),
        (A_WSI, 1487, 'throw new SecurityException("Requires one of the following permissions: "'),
        (A_WSI, 1695, 'if (isThirdParty && !isTargetSdkLessThanQ) {'),
        (A_WSI, 1697, 'return false;'),
        (A_WSI, 1692, 'boolean isTargetSdkLessThanQ = mWifiPermissionsUtil.isTargetSdkLessThan(packageName,'),
        (A_WSI, 1974, 'enforceAccessPermission();'),
        (A_WSI, 1975, 'int state = mActiveModeWarden.getWifiState();'),
        (A_WSI, 5264, 'enforceAccessPermission();'),
        (A_WSI, 5269, 'mWifiPermissionsUtil.checkPackage(uid, callingPackage);'),
        (A_WSI, 5270, 'if (mActiveModeWarden.getWifiState() != WIFI_STATE_ENABLED) {'),
        (A_WSI, 5271, 'return new WifiInfo();'),
        (A_WSI, 5348, 'enforceAccessPermission();'),
        (A_WSI, 5355, 'mWifiPermissionsUtil.enforceCanAccessScanResults(callingPackage, callingFeatureId,'),
        (A_WSI, 5364, '} catch (SecurityException e) {'),
        (A_WSI, 5367, 'return null;'),
        (A_WSI, 6415, 'if (packageName == null) {'),
        (A_WSI, 6416, 'throw new NullPointerException("Package name should not be null");'),
        (A_WSI, 6420, 'mContext.enforceCallingOrSelfPermission(android.Manifest.permission.WAKE_LOCK, null);'),
        (A_WSI, 6427, 'throw new IllegalArgumentException("lockMode =" + lockMode);'),
        (A_WSI, 6444, 'android.Manifest.permission.UPDATE_DEVICE_STATS, null);'),
        (A_WSI, 6460, 'mContext.enforceCallingOrSelfPermission(android.Manifest.permission.WAKE_LOCK, null);'),
        (A_WSI, 3539, 'throw new UnsupportedOperationException("LocalOnlyHotspot is still in development");'),
        (A_WSI, 3846, 'if (!isFeatureSupported(WifiManager.WIFI_FEATURE_LINK_LAYER_STATS)) {'),
        (A_WSI, 3848, 'listener.onWifiActivityEnergyInfo(null);'),
        (A_WSI, 5606, 'return 0;'),
        (A_WSI, 1350, 'return null;'),
        (A_WSI, 8607, 'boolean featureSetSupportsPno = isFeatureSupported(WifiManager.WIFI_FEATURE_PNO);'),
        (A_WSI, 8613, 'return isFeatureSupported(WifiManager.WIFI_FEATURE_AGGRESSIVE_ROAMING_MODE_SUPPORT);'),
        (A_WSI, 9013, '} else if (!mApplicationQosPolicyRequestHandler.isFeatureEnabled()) {'),
        (A_WSI, 9824, 'if (mActiveModeWarden.getWifiState() != WIFI_STATE_ENABLED) {'),
        (A_WSI, 3914, 'return new ParceledListSlice<>(new ArrayList<>());'),
        (A_WSI, 3929, '"Not a DO, PO, carrier or privileged app");'),
        (A_WSI, 7137, 'return STATUS_NETWORK_SUGGESTIONS_SUCCESS;'),
        (A_WSI, 7061, 'return WifiManager.STATUS_NETWORK_SUGGESTIONS_ERROR_APP_DISALLOWED;'),
        (A_WSI, 7141, 'action), WifiManager.STATUS_NETWORK_SUGGESTIONS_ERROR_INTERNAL,'),
        (A_WSI, 7192, 'return new String[0];'),
        (A_WSI, 8410, 'static boolean isValidBandForGetUsableChannels(@WifiScanner.WifiBand int band) {'),
        (A_WSI, 8778, 'mWifiPermissionsUtil.checkPackage(uid, mContext.getWifiDialogApkPkgName());'),
        (A_WSI, 5887, 'DhcpInfo info = new DhcpInfo();'),
        (A_WPU, 567, 'public void enforceCanAccessScanResults(String pkgName, @Nullable String featureId, int uid,'),
        (A_WPU, 0, 'throw new SecurityException("Location mode is disabled for the device");'),
        (A_WPU, 0, 'throw new SecurityException("UID " + uid + " has no location permission");'),
        (A_WPU, 0, 'throw new SecurityException("UID " + uid + " has no wifi scan permission");'),
        (A_WPU, 0, 'throw new SecurityException("Checking UID " + uid + " but Package Name is Null");'),
        (A_WPU, 0, '"UID " + uid + " does not have Coarse/Fine Location permission");'),
        (A_WPU, 0, 'throw new SecurityException("UID " + uid + " does not have Location permission ("'),
        (A_WPU, 0, '+ " does not have nearby devices permission.");'),
        (A_WPU, 0, 'throw new SecurityException("enforceNearbyDevicesPermission attributionSource is null");'),
        (A_WPU, 0, 'if (coarseForTargetSdkLessThanQ && isTargetSdkLessThanQ) {'),
        (A_WPU, 0, 'return getUidPermission(permissionType, uid, -1);') if False else (A_WPU, 0, 'checkNetworkSettingsPermission(uid)'),
        (A_WPU, 0, 'return noteAppOpAllowed(AppOpsManager.OPSTR_WIFI_SCAN, pkgName, featureId, uid, null);'),
        (A_WM, 0, 'public static final int WIFI_STATE_DISABLED = 1;'),
        (A_WM, 0, 'public static final int WIFI_AP_STATE_DISABLED = 11;'),
        (A_WM, 0, 'public static final int WIFI_MODE_FULL_LOW_LATENCY = 4;'),
        (A_WM, 0, 'public static final int STATUS_NETWORK_SUGGESTIONS_ERROR_REMOVE_INVALID = 5;'),
        (A_WM, 0, 'public static final int STATUS_NETWORK_SUGGESTIONS_ERROR_INTERNAL = 1;'),
        (A_WM, 0, 'public static final int ERROR_GENERIC = 2;'),
        (A_WM, 0, 'public static final int API_MAX = 40;'),
        (A_WINFO, 0, 'public static final String DEFAULT_MAC_ADDRESS = "02:00:00:00:00:00";'),
        (A_WINFO, 512, 'public WifiInfo() {'),
        (A_WINFO, 0, 'mNetworkId = -1;'),
        (A_INIT, 58, 'IWifiManager service = IWifiManager.Stub.asInterface(serviceBinder);'),
        (A_INIT, 59, 'return new WifiManager(context, service);'),
        (A_CTX, 0, 'mWifiDialogApkPkgName = getApkPkgNameForAction(ACTION_WIFI_DIALOG_APK,'),
        (A_JARJAR, 0, 'rule com.android.modules.utils.** com.android.wifi.x.@0'),
        (A_CFG, 0, '<bool translatable="false" name ="config_wifi24ghzSupport">true</bool>'),
        (A_CFG, 0, '<bool translatable="false" name ="config_wifi5ghzSupport">false</bool>'),
        (A_CFG, 0, '<bool translatable="false" name ="config_wifi6ghzSupport">false</bool>'),
        (A_CFG, 0, '<bool translatable="false" name ="config_wifi60ghzSupport">false</bool>'),
        (A_CFG, 0, '<bool translatable="false" name="config_wifiDefaultCoexAlgorithmEnabled">false</bool>'),
        (A_CFG, 0, '<bool translatable="false" name="config_wifiSwPnoEnabled">false</bool>'),
        (A_CFG, 0, '<bool translatable="false" name="config_wifi_background_scan_support">false</bool>'),
        (A_CFG, 0, '<integer translatable="false" name ="config_wifiNetworkSpecifierMaxPreferredChannels">5</integer>'),
        (A_CFG, 0, '<item>-88</item> <!-- (-infinity, -88)             0 -->'),
        (A_CFG, 0, '<item>-77</item> <!-- [-88, -77)                   1 -->'),
        (A_CFG, 0, '<item>-66</item> <!-- [-77, -66)                   2 -->'),
        (A_CFG, 0, '<item>-55</item> <!-- [-66, -55)                   3 -->'),
        (A_STORE, 0, 'new Key<>("wifi_scan_throttle_enabled", true);'),
        (A_STORE, 0, 'new Key<>("d2d_allowed_when_infra_sta_disabled", false);'),
        (A_STORE, 0, 'WifiManager.WIFI_MULTI_INTERNET_MODE_DISABLED);'),
        (A_CMD, 0, 'default boolean isTdlsOperationCurrentlyAvailable() {\n        return false;'),
        (A_CMD, 0, 'default int getMaxSupportedConcurrentTdlsSessions() {\n        return -1;'),
        (A_CMD, 0, 'default int getNumberOfEnabledTdlsSessions() {\n        return 0;'),
        (A_CMD, 0, 'default boolean enableTdls(String remoteMacAddress, boolean enable) {\n        return false;'),
        (A_CMD, 0, 'default DhcpResultsParcelable syncGetDhcpResultsParcelable() {\n        return new DhcpResultsParcelable();'),
        (A_AMW, 0, 'mWifiStateChangedListeners.register(listener);\n        try {\n            listener.onWifiStateChanged();'),
        (A_LOCK, 0, 'if (findLockByBinder(lock.getBinder()) != null) {'),
        (A_LOCK, 0, 'throw new IllegalArgumentException("Wifi lock not active");'),
        (A_LOCK, 0, '// attempting to release a lock that does not exist.\n            return false;'),
        (A_MCAST, 0, 'if ((m != null) && (m.getUid() == uid) && (m.getTag().equals(lockTag))'),
        (A_MCAST, 0, 'return !mNumLocksPerActiveOwner.isEmpty();'),
        (A_SRP, 0, 'if (!mScanningEnabled || !retrieveWifiScannerIfNecessary()) {'),
        (A_SRP, 0, 'if (!enable) clearScanResults();'),
        (A_WNS, 0, 'return WifiManager.STATUS_SUGGESTION_APPROVAL_REJECTED_BY_USER;'),
        (A_WNS, 0, 'return WifiManager.STATUS_SUGGESTION_APPROVAL_UNKNOWN;'),
        (A_WNS, 0, '+ ". No network suggestions found");\n            return WifiManager.STATUS_NETWORK_SUGGESTIONS_ERROR_REMOVE_INVALID;'),
        (A_QOS, 0, 'return isEnabledInOverlay() && isSupportedInHal();'),
        (A_RSSI, 0, 'if (rssi < thresholds[level]) {'),
        (A_CTXIMPL, 0, '? "Neither user " + uid + " nor current process has "'),
        (A_APPOPS, 0, '"Package " + packageName + " does not belong to " + uid);'),
        (A_APPOPS, 0, 'return packageName + " from uid " + uid + " not allowed to perform " +'),
        (A_RCL, 0, 'unregister(callbackInterface);\n                binder.linkToDeath(i, 0);'),
        (A_BINDER, 0, 'if ((flags & FLAG_ONEWAY) != 0) {'),
    ]
    cache = {}
    for f, ln, text in P:
        if f not in cache:
            cache[f] = (aosp / f).read_text()
        t = cache[f]
        if ln:
            lines = t.split('\n')
            if not (ln <= len(lines) and lines[ln - 1].strip() == text.strip()):
                fails.append('FAIL AOSP 17 %s:%d is no longer "%s"' % (f.rsplit('/', 1)[1], ln, text))
        elif text not in t:
            fails.append('FAIL AOSP 17 %s no longer has "%s"' % (f.rsplit('/', 1)[1], text.split('\n')[0]))
    return fails


def behaviour(root, td):
    jb = jdk_bin()
    pk = td / 'src/adapter/wifi'
    pk.mkdir(parents=True)
    shutil.copy(root / LOGIC, pk / 'WifiLogic.java')
    (pk / 'WifiLogicTest.java').write_text(DRIVER)
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'cls'), str(pk / 'WifiLogic.java'),
                        str(pk / 'WifiLogicTest.java')], capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile: ' + r.stderr.strip()[:600]], 0
    r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.wifi.WifiLogicTest'],
                       capture_output=True, text=True)
    out = r.stdout.splitlines()
    passed = int(out[0].split('=')[1]) if out and out[0].startswith('passed=') else 0
    fails = [l for l in out if l.startswith('FAIL')]
    if r.returncode and not fails:
        fails = ['FAIL driver rc=%d %s' % (r.returncode, r.stderr.strip()[:400])]
    return fails, passed


def run(root):
    aosp = aosp_root()
    fails = audit(root, aosp)
    with tempfile.TemporaryDirectory() as td:
        f2, passed = behaviour(root, Path(td))
    return fails + f2, passed


MUTATIONS = [
    # WifiLogic: states, checks, messages, bookkeeping
    ('Wi-Fi reported ENABLED', LOGIC, '    static final int WIFI_STATE_DISABLED = 1; ', '    static final int WIFI_STATE_DISABLED = 3; '),
    ('getWifiEnabledState without ACCESS_WIFI_STATE', LOGIC,
     '    int getWifiEnabledState() {\n        enforceAccessPermission();\n', '    int getWifiEnabledState() {\n'),
    ('getConnectionInfo package not checked', LOGIC,
     '        enforceAccessPermission();\n        checkPackage(host.callingUid(), callingPackage);\n    }',
     '        enforceAccessPermission();\n    }'),
    ('getScanResults SecurityException answered with the list', LOGIC,
     '                    + uid + ", packageName=" + callingPackage + ", reason=" + e);\n            return false;',
     '                    + uid + ", packageName=" + callingPackage + ", reason=" + e);\n            return true;'),
    ('location mode not required for scan results', LOGIC,
     '        if (!host.isLocationEnabled()) {\n            throw new SecurityException("Location mode is disabled for the device");\n        }\n        boolean canCallingUidAccessLocation',
     '        boolean canCallingUidAccessLocation'),
    ('WIFI_SCAN app-op not checked', LOGIC, 'if (!noteAllowed(OPSTR_WIFI_SCAN, packageName, featureId, uid, null)) {', 'if (false) {'),
    ('COARSE accepted for Q+ apps', LOGIC, '        if (coarseForTargetSdkLessThanQ && lessThanQ) {\n            permissionType',
     '        if (coarseForTargetSdkLessThanQ) {\n            permissionType'),
    ('setWifiEnabled Q boundary off by one', LOGIC,
     'boolean thirdParty = !privileged && !isAdmin(packageName) && !host.isSystemApp(packageName, uid);\n        boolean lessThanQ = isTargetSdkLessThan(packageName, Q, uid);',
     'boolean thirdParty = !privileged && !isAdmin(packageName) && !host.isSystemApp(packageName, uid);\n        boolean lessThanQ = isTargetSdkLessThan(packageName, Q + 1, uid);'),
    ('setWifiEnabled pre-Q claims success', LOGIC,
     '+ ": AOSP would toggle Wi-Fi for this caller; no Wi-Fi chip here, answered false");\n        return false;',
     '+ ": AOSP would toggle Wi-Fi for this caller; no Wi-Fi chip here, answered false");\n        return true;'),
    ('setWifiEnabled pre-Q silent', LOGIC, '        a2("setWifiEnabled", "setWifiEnabled(" + enable', '        if (false) a2("setWifiEnabled", "setWifiEnabled(" + enable'),
    ('getChannelData A-2 silent', ADAPTER, '        mLogic.a2("getChannelData", ', '        if (false) mLogic.a2("getChannelData", '),
    ('change permission ignores the app-op', LOGIC, '        return mode;\n    }\n\n    /** "if (enforceChangePermission',
     '        return MODE_ALLOWED;\n    }\n\n    /** "if (enforceChangePermission'),
    ('foreign package accepted by AppOps checkPackage', LOGIC, 'if (pkgUid < 0 || pkgUid != uid) {', 'if (pkgUid < 0) {'),
    ('null package accepted by checkPackage', LOGIC,
     '            throw new SecurityException("Checking UID " + uid + " but Package Name is Null");', '            return;'),
    ('acquireWifiLock: wrong exception for a null package', LOGIC,
     'throw new NullPointerException("Package name should not be null");', 'throw new IllegalArgumentException("Package name should not be null");'),
    ('acquireWifiLock without WAKE_LOCK', LOGIC,
     '        enforceNoMessage(WAKE_LOCK);\n        if (!isValidLockMode', '        if (!isValidLockMode'),
    ('Wi-Fi lock not tracked per binder', LOGIC, '            if (wifiLocks.containsKey(binder)) {\n                return false;',
     '            if (false) {\n                return false;'),
    ('releaseWifiLock always true', LOGIC, '            return wifiLocks.remove(binder) != null;', '            wifiLocks.remove(binder);\n            return true;'),
    ('multicast release removes every lock', LOGIC, '                    multicasters.remove(i);\n                    break;',
     '                    multicasters.clear();\n                    break;'),
    ('callback not de-duplicated by binder', LOGIC, '            set.remove(binder);\n            set.add(binder);',
     '            set.add(new Object());'),
    ('unregister does nothing', LOGIC, '            return set != null && set.remove(binder);', '            return set != null && set.contains(binder);'),
    ('wrong enforce message tag', LOGIC, '    static final String TAG = "WifiService";', '    static final String TAG = "WifiServiceImpl";'),
    ('isSettingsOrSuw drops SETUP_WIZARD', LOGIC,
     '        return calling(NETWORK_SETTINGS) || calling(NETWORK_SETUP_WIZARD);\n', '        return calling(NETWORK_SETTINGS);\n'),
    ('RSSI thresholds changed', LOGIC, 'RSSI_LEVEL_THRESHOLDS = {-88, -77, -66, -55};', 'RSSI_LEVEL_THRESHOLDS = {-89, -77, -66, -55};'),
    ('nearby devices permission not required', LOGIC, '        if (!uidHas(NEARBY_WIFI_DEVICES, asUid)) {', '        if (false) {'),
    ('suggestion add claims success', LOGIC, '        return STATUS_NETWORK_SUGGESTIONS_ERROR_INTERNAL;\n    }',
     '        return STATUS_NETWORK_SUGGESTIONS_SUCCESS;\n    }'),
    ('uid permission checks with the calling pid', LOGIC, '        return host.hasPermission(permission, -1, uid);',
     '        return host.hasPermission(permission, host.callingPid(), uid);'),
    ('package looked up in user 0', LOGIC, 'host.packageUidAsUser(packageName, uid / PER_USER_RANGE)', 'host.packageUidAsUser(packageName, 0)'),
    # adapter: shape, identity, checks
    ('adapter: a fake connection', ADAPTER, '        return new WifiInfo();\n',
     '        WifiInfo w = new WifiInfo();\n        w.setSSID(WifiSsid.fromString("\\"HomeNet\\""));\n        return w;\n'),
    ('adapter: an invented factory MAC', ADAPTER,
     '        mLogic.denyUnlessUid("App not allowed to get Wi-Fi factory MAC address (uid = {uid})", WifiLogic.NETWORK_SETTINGS);\n        return new String[0];',
     '        mLogic.denyUnlessUid("App not allowed to get Wi-Fi factory MAC address (uid = {uid})", WifiLogic.NETWORK_SETTINGS);\n        return new String[] {"aa:bb:cc:dd:ee:ff"};'),
    ('adapter: getScanResults never null', ADAPTER,
     '        if (!mLogic.getScanResults(callingPackage, callingFeatureId)) {\n            return null;\n        }\n', '        mLogic.getScanResults(callingPackage, callingFeatureId);\n'),
    ('adapter: allowAutojoin permission dropped (table edited too)', ADAPTER,
     '    public void allowAutojoin(int netId, boolean choice) {\n        mLogic.enforceNetworkSettingsPermission();\n',
     '    public void allowAutojoin(int netId, boolean choice) {\n'),
    ('adapter: getDhcpInfo package check dropped', ADAPTER,
     '    public DhcpInfo getDhcpInfo(String packageName) {\n        mLogic.enforceAccessPermission();\n        mLogic.checkPackage(packageName);\n',
     '    public DhcpInfo getDhcpInfo(String packageName) {\n        mLogic.enforceAccessPermission();\n'),
    ('adapter: isScanAlwaysAvailable answers silently', ADAPTER,
     '        mLogic.a2("isScanAlwaysAvailable", ', '        if (false) mLogic.a2("isScanAlwaysAvailable", '),
    ('adapter: oneway connect throws into the app', ADAPTER,
     '        } catch (RuntimeException e) {\n            onewayFailed("connect", e);\n        }\n', '        } finally {\n        }\n'),
    ('adapter: method missing (calculateSignalLevel)', ADAPTER,
     '    @Override\n    public int calculateSignalLevel(int rssi) {\n        return WifiLogic.calculateSignalLevel(rssi);\n    }\n', ''),
    ('adapter: AIDL parameter type changed', ADAPTER, 'public void setSsidsAllowlist(String packageName, List<WifiSsid> ssids) {',
     'public void setSsidsAllowlist(String packageName, List ssids) {'),
    ('adapter: plain com.android.modules.utils ParceledListSlice', ADAPTER,
     'import com.android.wifi.x.com.android.modules.utils.ParceledListSlice;', 'import com.android.modules.utils.ParceledListSlice;'),
    ('adapter: no getInstance', ADAPTER, '    public static WifiManagerAdapter getInstance() {', '    static WifiManagerAdapter getInstance() {'),
    ('adapter: host checks its own permission', ADAPTER, 'ctx.checkPermission(permission, pid, uid)', 'ctx.checkSelfPermission(permission)'),
    ('adapter: addWifiStateChangedListener not de-registered', ADAPTER,
     '        mLogic.unregister("wifiState", listener == null ? null : listener.asBinder());\n', ''),
    ('adapter: is5GHzBandSupported claims a band', ADAPTER,
     '    public boolean is5GHzBandSupported() {\n        return false;', '    public boolean is5GHzBandSupported() {\n        return true;'),
    ('adapter: setPerSsidRoamingMode skips the implied ACCESS check', ADAPTER,
     '        mLogic.enforceAccessPermission();\n        if (roamingMode == WifiManager.ROAMING_MODE_AGGRESSIVE) {',
     '        if (roamingMode == WifiManager.ROAMING_MODE_AGGRESSIVE) {'),
    # table / route
    ('table: A-2 row relabelled A-1', TSV, 'getCountryCode\t5703\t\tA-2\t', 'getCountryCode\t5703\t\tA-1\t'),
    ('table: wrong WifiServiceImpl line', TSV, 'getWifiEnabledState\t1973\t', 'getWifiEnabledState\t1974\t'),
    ('table: row dropped', TSV, 'isPnoSupported\t', 'isPnoSupportedX\t'),
    ('route dropped', SM, '            case "wifi":\n', ''),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_wifi_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    if aosp_root() is None:
        print('host_wifi_test: no AOSP 17 source; set AOSP_ROOT')
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('\n'.join(STATS))
    print('passed=%d failed=%d' % (passed, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, SM, TSV):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                if name.startswith('adapter: allowAutojoin'):
                    t = (td / TSV).read_text().replace('allowAutojoin\t5062\t\tA-1\tenforceNetworkSettingsPermission\tSecurityException\t'
                                                       'enforceNetworkSettingsPermission,privileged',
                                                       'allowAutojoin\t5062\t\tA-1\tenforceNetworkSettingsPermission\tSecurityException\tprivileged')
                    (td / TSV).write_text(t)
                f2, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:110]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_wifi_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
