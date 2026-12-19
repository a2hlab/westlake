#!/usr/bin/env python3
"""Host test of the telephony registry (adapter.telephony.TelephonyRegistryLogic), R-ADP-070.

TelephonyRegistryLogic has no Android types: its platform side is the Host interface, replaced here by a fake with
the caller (uid, and a per-thread pid), a package -> uid table, targetSdk, granted permissions (enforce throws the
ContextImpl-style SecurityException), app-op modes, the location switch, callbacks whose identity is a binder object
(IInterface.asBinder), and recorders for the log and the [PARTIAL] lines.

The checks are AOSP 17 TelephonyRegistry semantics for an app caller on a device with 0 active modems and no
subscription (frameworks/base android-17.0.0_r1: services/core/java/com/android/server/TelephonyRegistry.java,
telephony/java/com/android/internal/telephony/TelephonyPermissions.java and LocationAccessPolicy.java,
core/java/android/telephony/TelephonyCallback.java, TelephonyRegistryManager.java, AppOpsManager.checkPackage):
  - every listen event type 1..50: registered with its permissions, and its initial callback - none, because
    listen() reports the initial state only when notifyNow && validatePhoneId(r.phoneId), and r.phoneId is
    INVALID_SIM_SLOT_INDEX with no active subscription and 0 active modems;
  - permission enforcement per event group (location / READ_PHONE_STATE with the targetSdk gates / precise /
    active emergency session / privileged / basic), the hard (SecurityException) and soft (not registered) outcomes,
    the carrier-privilege fallback messages, AppOpsManager.checkPackage;
  - unregister (empty event list, remove* calls), multiple listeners and binder de-duplication, the per-pid limit;
  - subscription / opportunistic / carrier-config / satellite listeners (no initial callback), carrier privileges;
  - the notify* calls as an app gets them (dropped, or SecurityException / IllegalArgumentException where AOSP throws);
  - the once-per-process [PARTIAL] line, and concurrency (registration / removal / limit races).

Source audit of TelephonyRegistryAdapter / OHServiceManager (they need the real framework, so the jar build compiles
them): every AOSP 17 ITelephonyRegistry method (66) is overridden and delegates with the right arguments and, for
notify*, AOSP's own checkNotifyPermission string; the Host implementation facts; no callback is ever invoked; the
"telephony.registry" route.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_telephony_registry_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/telephony/java/TelephonyRegistryLogic.java'
ADAPTER = 'src/framework/app-bridge/telephony/java/TelephonyRegistryAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_telephony_registry_test.py')   # a JDK that runs here, else SKIP (T121)


# notify* gated by checkNotifyPermission(<string>) in AOSP 17 TelephonyRegistry: AIDL method -> AOSP's string.
# (notifyCellInfo / notifyCallForwardingChanged delegate to their ForSubscriber forms; the NTN available-services
# call reuses the eligible-state string in AOSP.)
NOTIFY = {
    'notifyCallStateForAllSubs': 'notifyCallState()', 'notifyCallState': 'notifyCallState()',
    'notifyServiceStateForPhoneId': 'notifyServiceState()', 'notifySignalStrengthForPhoneId': 'notifySignalStrength()',
    'notifyMessageWaitingChangedForPhoneId': 'notifyMessageWaitingChanged()',
    'notifyCallForwardingChanged': 'notifyCallForwardingChanged()',
    'notifyCallForwardingChangedForSubscriber': 'notifyCallForwardingChanged()',
    'notifyDataActivityForSubscriber': 'notifyDataActivity()',
    'notifyDataActivityForSubscriberWithSlot': 'notifyDataActivityWithSlot()',
    'notifyDataConnectionForSubscriber': 'notifyDataConnection()',
    'notifyCellLocationForSubscriber': 'notifyCellLocation()', 'notifyCellInfo': 'notifyCellInfoForSubscriber()',
    'notifyPreciseCallState': 'notifyPreciseCallState()', 'notifyDisconnectCause': 'notifyDisconnectCause()',
    'notifyCellInfoForSubscriber': 'notifyCellInfoForSubscriber()', 'notifySrvccStateChanged': 'notifySrvccStateChanged()',
    'notifySimActivationStateChangedForPhoneId': 'notifySimActivationState()',
    'notifyOemHookRawEventForSubscriber': 'notifyOemHookRawEventForSubscriber',
    'notifySubscriptionInfoChanged': 'notifySubscriptionInfoChanged()',
    'notifyOpportunisticSubscriptionInfoChanged': 'notifyOpportunisticSubscriptionInfoChanged()',
    'notifyUserMobileDataStateChangedForPhoneId': 'notifyUserMobileDataStateChanged()',
    'notifyDisplayInfoChanged': 'notifyDisplayInfoChanged()', 'notifyPhoneCapabilityChanged': 'notifyPhoneCapabilityChanged()',
    'notifyActiveDataSubIdChanged': 'notifyActiveDataSubIdChanged()',
    'notifyRadioPowerStateChanged': 'notifyRadioPowerStateChanged()', 'notifyEmergencyNumberList': 'notifyEmergencyNumberList()',
    'notifyOutgoingEmergencyCall': 'notifyOutgoingEmergencyCall()', 'notifyOutgoingEmergencySms': 'notifyOutgoingEmergencySms()',
    'notifyCallQualityChanged': 'notifyCallQualityChanged()',
    'notifyMediaQualityStatusChanged': 'notifyMediaQualityStatusChanged()',
    'notifyImsDisconnectCause': 'notifyImsCallDisconnectCause()', 'notifyRegistrationFailed': 'notifyRegistrationFailed()',
    'notifyBarringInfoChanged': 'notifyBarringInfo()',
    'notifyPhysicalChannelConfigForSubscriber': 'notifyPhysicalChannelConfig()', 'notifyDataEnabled': 'notifyDataEnabled()',
    'notifyAllowedNetworkTypesChanged': 'notifyAllowedNetworkTypesChanged()',
    'notifyLinkCapacityEstimateChanged': 'notifyLinkCapacityEstimateChanged()',
    'notifySimultaneousCellularCallingSubscriptionsChanged': 'notifySimultaneousCellularCallingSubscriptionsChanged()',
    'notifyCarrierPrivilegesChanged': 'notifyCarrierPrivilegesChanged',
    'notifyCarrierServiceChanged': 'notifyCarrierServiceChanged',
    'notifyCallbackModeStarted': 'notifyCallbackModeStarted()', 'notifyCallbackModeRestarted': 'notifyCallbackModeRestarted()',
    'notifyCallbackModeStopped': 'notifyCallbackModeStopped()',
    'notifyCarrierRoamingNtnModeChanged': 'notifyCarrierRoamingNtnModeChanged',
    'notifyCarrierRoamingNtnEligibleStateChanged': 'notifyCarrierRoamingNtnEligibleStateChanged',
    'notifyCarrierRoamingNtnAvailableServicesChanged': 'notifyCarrierRoamingNtnEligibleStateChanged',
    'notifyCarrierRoamingNtnSignalStrengthChanged': 'notifyCarrierRoamingNtnSignalStrengthChanged',
    'notifySatelliteStateChanged': 'notifySatelliteStateChanged',
    'notifySecurityAlgorithmsChanged': 'notifySecurityAlgorithmChanged()',
    'notifyCellularIdentifierDisclosedChanged': 'notifyCellularIdentifierDisclosedChanged()',
    'notifyDomainSelectionEmergencyModeChanged': 'notifyDomainSelectionEmergencyModeChanged',
    'notifyNetworkSecurityEvents': 'notifyNetworkSecurityEvents()',
}

TEST = r'''
package adapter.telephony;

import java.lang.reflect.Method;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

public class TelephonyRegistryHostTest {
    static final AtomicInteger fails = new AtomicInteger(), n = new AtomicInteger();
    static void check(boolean ok, String what) { n.incrementAndGet(); if (!ok) { fails.incrementAndGet(); System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { void run() throws Exception; }
    static String thrown(Body b) {
        try { b.run(); return "none"; } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }

    /** A callback stub (IPhoneStateListener, IOnSubscriptionsChangedListener, ...): the binder is its identity. */
    static final class Cb {
        final Object binder;
        Cb() { binder = new Object(); }
        Cb(Object binder) { this.binder = binder; }
    }

    static final String OWN = "com.example.app";
    static final int APP_ID = 10123;

    static class Fake implements TelephonyRegistryLogic.Host {
        volatile int uid = APP_ID, target = 34;
        volatile boolean locationOn = true;
        final ThreadLocal<Integer> pid = ThreadLocal.withInitial(() -> 4321);
        final Map<String, Integer> appIds = new ConcurrentHashMap<>(Map.of(OWN, APP_ID, "com.other", 10200, "android", 1000));
        final Set<String> granted = ConcurrentHashMap.newKeySet();
        final Map<String, Integer> ops = new ConcurrentHashMap<>();
        final List<String> log = Collections.synchronizedList(new ArrayList<>());
        final List<String> partial = Collections.synchronizedList(new ArrayList<>());
        final List<String> noted = Collections.synchronizedList(new ArrayList<>());
        final List<String> enforced = Collections.synchronizedList(new ArrayList<>());
        public int callingUid() { return uid; }
        public int callingPid() { return pid.get(); }
        public int packageUidAsUser(String p, int user) { Integer a = appIds.get(p); return a == null ? -1 : user * 100000 + a; }
        public int targetSdkVersion() { return target; }
        public boolean hasPermission(String p) { return granted.contains(p); }
        public void enforcePermission(String p, String m) {
            enforced.add(p);
            if (!granted.contains(p)) throw new SecurityException((m == null ? "" : m + ": ") + "Neither user " + uid + " nor current process has " + p + ".");
        }
        public int noteOp(String op, int u, String pkg, String f) { noted.add(op); return ops.getOrDefault(op, 0); }
        public boolean isLocationEnabledForUser(int user) { return locationOn; }
        public Object binderOf(Object cb) { return ((Cb) cb).binder; }
        public void log(String m) { log.add(m); }
        public void logPartial(String m) { partial.add(m); }
        int count(List<String> l, String s) { synchronized (l) { int c = 0; for (String x : l) if (x.contains(s)) c++; return c; } }
    }

    static final String FINE = TelephonyRegistryLogic.ACCESS_FINE_LOCATION, COARSE = TelephonyRegistryLogic.ACCESS_COARSE_LOCATION;
    static final String RPS = TelephonyRegistryLogic.READ_PHONE_STATE, PRIV = TelephonyRegistryLogic.READ_PRIVILEGED_PHONE_STATE;
    static final String PRECISE = TelephonyRegistryLogic.READ_PRECISE_PHONE_STATE, EMERG = TelephonyRegistryLogic.READ_ACTIVE_EMERGENCY_SESSION;
    static final String BASIC = TelephonyRegistryLogic.READ_BASIC_PHONE_STATE, MODIFY = TelephonyRegistryLogic.MODIFY_PHONE_STATE;
    static final int DEF = Integer.MAX_VALUE;   // SubscriptionManager.DEFAULT_SUBSCRIPTION_ID (TelephonyManager's mSubId)

    // AOSP 17 TelephonyRegistry.checkListenerPermission groups, written out independently of the logic.
    static final Set<Integer> LOCATION = Set.of(5, 11);
    static final Set<Integer> PHONE_ALWAYS = Set.of(3, 4, 25);
    static final Set<Integer> PHONE_FROM_S = Set.of(6, 36, 23, 11);
    static final Set<Integer> PHONE_BELOW_S = Set.of(21);
    static final Set<Integer> PRECISE_EV = Set.of(12, 13, 14, 26, 27, 28, 31, 32, 33, 34, 37, 39);
    static final Set<Integer> EMERG_EV = Set.of(29, 30);
    static final Set<Integer> PRIV_EV = Set.of(16, 18, 24, 35, 40, 41, 46, 47, 48);
    static final Set<Integer> BASIC_EV = Set.of(49);

    /** What AOSP does for listen({e}) by an app holding no permission at all (location on, app-ops allowed). */
    static String expectDenied(int e, int target) {
        if (LOCATION.contains(e)) return "SecurityException: Unable to listen for events [" + e + "] due to insufficient location permissions.";
        boolean s = target >= 31;
        if (PHONE_ALWAYS.contains(e) || (s && PHONE_FROM_S.contains(e)) || (!s && PHONE_BELOW_S.contains(e))) {
            return "SecurityException: listen";   // READ_PHONE_STATE denied, subId DEFAULT is "valid" -> no carrier privilege
        }
        if (PRECISE_EV.contains(e)) return "SecurityException: listen";   // READ_PRECISE denied -> no carrier privilege
        if (EMERG_EV.contains(e)) return "SecurityException: Neither user 10123 nor current process has " + EMERG + ".";
        if (PRIV_EV.contains(e)) return "SecurityException: Neither user 10123 nor current process has " + PRIV + ".";
        if (BASIC_EV.contains(e)) return "SecurityException: Neither user 10123 nor current process has " + BASIC + ".";
        return "none";
    }

    static Fake grantedAll() {
        Fake h = new Fake();
        h.granted.addAll(List.of(FINE, COARSE, RPS, PRECISE, EMERG, PRIV, BASIC));
        return h;
    }

    static boolean registered(TelephonyRegistryLogic l, Cb cb) { return l.recordFor(cb.binder) != null; }

    static final String[] NOTIFY = {%NOTIFY%};

    public static void main(String[] a) throws Exception {
        // ---- structure: the logic has no way to call a callback; no slot is valid ----
        Set<String> hostMethods = new TreeSet<>();
        for (Method m : TelephonyRegistryLogic.Host.class.getDeclaredMethods()) hostMethods.add(m.getName());
        eq(hostMethods.toString(), "[binderOf, callingPid, callingUid, enforcePermission, hasPermission, isLocationEnabledForUser, "
                + "log, logPartial, noteOp, packageUidAsUser, targetSdkVersion]",
           "Host offers no delivery path (AOSP sends nothing on this device)");
        eq(TelephonyRegistryLogic.ACTIVE_MODEM_COUNT, 0, "0 active modems");
        for (int slot = -1; slot <= 2; slot++) check(!TelephonyRegistryLogic.validatePhoneId(slot), "validatePhoneId(" + slot + ") false");
        check(TelephonyRegistryLogic.isValidSubscriptionId(DEF) && TelephonyRegistryLogic.isValidSubscriptionId(0)
              && !TelephonyRegistryLogic.isValidSubscriptionId(-1), "isValidSubscriptionId: subId > -1");

        // ---- every event type, all permissions held: registered, and no initial callback (phoneId invalid) ----
        for (int target : new int[] {28, 30, 34}) {
            for (int e = 1; e <= 50; e++) {
                Fake h = grantedAll(); h.target = target;
                TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
                Cb cb = new Cb();
                final int ev = e;
                eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, "feat", cb, new int[] {ev}, true)), "none",
                   "event " + e + " target " + target + ": listen with its permissions");
                TelephonyRegistryLogic.Record r = l.recordFor(cb.binder);
                check(r != null && r.eventList.equals(Set.of(e)) && r.callback == cb, "event " + e + ": record kept with its event");
                check(r != null && r.phoneId == -1 && r.subId == DEF && !TelephonyRegistryLogic.validatePhoneId(r.phoneId),
                      "event " + e + ": phoneId INVALID_SIM_SLOT_INDEX -> AOSP's notifyNow block is skipped: no initial callback");
                check(r != null && r.callerUid == APP_ID && r.callerPid == 4321 && OWN.equals(r.callingPackage)
                      && "feat".equals(r.callingFeatureId), "event " + e + ": caller recorded");
            }
        }

        // ---- every event type, no permission: AOSP's hard / none outcome ----
        for (int target : new int[] {28, 30, 34}) {
            for (int e = 1; e <= 50; e++) {
                Fake h = new Fake(); h.target = target;
                TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
                Cb cb = new Cb();
                final int ev = e;
                String want = expectDenied(e, target);
                eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, cb, new int[] {ev}, true)), want,
                   "event " + e + " target " + target + " without permissions");
                eq(registered(l, cb), want.equals("none"), "event " + e + " target " + target + ": registered only when allowed");
            }
        }

        // ---- READ_PHONE_STATE details ----
        {
            Fake h = new Fake(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            Cb cb = new Cb();
            eq(thrown(() -> l.listenWithEventList(false, false, -1, OWN, null, cb, new int[] {4}, true)),
               "SecurityException: listen: Neither user 10123 nor current process has " + RPS + ".",
               "READ_PHONE_STATE denied, invalid subId: the permission's own SecurityException (no carrier-privilege path)");
            eq(thrown(() -> l.listenWithEventList(false, false, 1, OWN, null, cb, new int[] {4}, true)), "SecurityException: listen",
               "READ_PHONE_STATE denied, valid subId: carrier privilege enforced and absent");
            h.granted.add(RPS);
            h.ops.put(TelephonyRegistryLogic.OPSTR_READ_PHONE_STATE, 1);
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, cb, new int[] {4}, true)), "none",
               "READ_PHONE_STATE held but its app-op ignored: no exception (pre-M revoked app)");
            check(!registered(l, cb), "app-op ignored: soft denial, not registered");
            h.ops.clear();
            l.listenWithEventList(false, false, DEF, OWN, null, cb, new int[] {4, 1}, true);
            check(registered(l, cb), "app-op allowed: registered");
            h.ops.put(TelephonyRegistryLogic.OPSTR_READ_PHONE_STATE, 1);
            l.listenWithEventList(false, false, DEF, OWN, null, cb, new int[] {3}, true);
            eq(l.recordFor(cb.binder).eventList, Set.of(1, 4), "soft denial keeps the earlier registration unchanged");
            h.granted.remove(RPS); h.granted.add(PRIV); h.noted.clear();
            Cb p = new Cb();
            l.listenWithEventList(false, false, DEF, OWN, null, p, new int[] {25}, true);
            check(registered(l, p) && !h.noted.contains(TelephonyRegistryLogic.OPSTR_READ_PHONE_STATE),
                  "READ_PRIVILEGED_PHONE_STATE suffices; no READ_PHONE_STATE app-op noted");
        }
        {
            // targetSdk gates (CompatChanges @EnabledSince(S)); display info is the reverse
            for (int e : new int[] {6, 36, 23}) {
                for (int target : new int[] {30, 31}) {
                    Fake h = new Fake(); h.target = target; TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
                    final int ev = e;
                    eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {ev}, true)),
                       target >= 31 ? "SecurityException: listen" : "none", "event " + e + " needs READ_PHONE_STATE from S only (target " + target + ")");
                }
            }
            for (int target : new int[] {30, 31}) {
                Fake h = new Fake(); h.target = target; TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
                eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {21}, true)),
                   target >= 31 ? "none" : "SecurityException: listen", "display info needs READ_PHONE_STATE below S only (target " + target + ")");
            }
            Fake h = new Fake(); h.target = 31; h.granted.add(FINE); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {11}, true)), "SecurityException: listen",
               "cell info with fine location but no READ_PHONE_STATE (target S): refused");
            h.target = 30;
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {11}, true)), "none",
               "cell info with fine location, target R: allowed");
        }

        // ---- location (LocationAccessPolicy with TelephonyRegistry's query) ----
        {
            Fake h = new Fake(); h.granted.add(FINE); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            Cb c1 = new Cb();
            l.listenWithEventList(true, false, DEF, OWN, null, c1, new int[] {5}, true);
            check(registered(l, c1) && l.recordFor(c1.binder).renounceFineLocationAccess && !l.recordFor(c1.binder).renounceCoarseLocationAccess,
                  "fine granted: cell location registered; renounce flags recorded as given");
            h.locationOn = false;
            Cb c2 = new Cb();
            eq(thrown(() -> l.listenWithEventList(false, true, DEF, OWN, null, c2, new int[] {5}, true)), "none", "location switch off: no exception");
            check(!registered(l, c2), "location switch off: soft denial, not registered");
            h.locationOn = true;
            h.ops.put(TelephonyRegistryLogic.OPSTR_FINE_LOCATION, 1);
            Cb c3 = new Cb();
            l.listenWithEventList(false, false, DEF, OWN, null, c3, new int[] {5}, true);
            check(!registered(l, c3), "fine granted, app-op ignored: soft denial");
            h.ops.put(TelephonyRegistryLogic.OPSTR_FINE_LOCATION, 2);
            check(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {5}, true))
                  .startsWith("SecurityException: Unable to listen for events [5]"), "fine granted, app-op errored: hard denial");
            Fake h2 = new Fake(); h2.granted.add(COARSE); h2.target = 28; TelephonyRegistryLogic l2 = new TelephonyRegistryLogic(h2);
            Cb c4 = new Cb();
            l2.listenWithEventList(false, false, DEF, OWN, null, c4, new int[] {5}, true);
            check(registered(l2, c4), "coarse only, target 28: fine not enforced below Q, coarse allows");
            h2.target = 29;
            check(thrown(() -> l2.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {5}, true))
                  .startsWith("SecurityException: Unable to listen"), "coarse only, target Q: hard denial");
            Fake h3 = new Fake(); h3.uid = 1000; h3.locationOn = false; TelephonyRegistryLogic l3 = new TelephonyRegistryLogic(h3);
            Cb c5 = new Cb();
            l3.listenWithEventList(false, false, DEF, "android", null, c5, new int[] {5}, true);
            check(registered(l3, c5), "system uid: location always allowed");
            Fake h4 = new Fake(); TelephonyRegistryLogic l4 = new TelephonyRegistryLogic(h4);
            check(thrown(() -> l4.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {12, 5}, true))
                  .startsWith("SecurityException: Unable to listen for events [5, 12]"), "location is checked first");
        }

        // ---- other groups: their permission is the one enforced ----
        {
            Fake h = new Fake(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            h.granted.add(PRECISE);
            check(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {13}, true)).equals("none"), "READ_PRECISE_PHONE_STATE: precise data connection allowed");
            h.granted.add(EMERG);
            check(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {29}, true)).equals("none"), "READ_ACTIVE_EMERGENCY_SESSION: outgoing emergency call allowed");
            h.granted.add(BASIC);
            check(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {49}, true)).equals("none"), "READ_BASIC_PHONE_STATE: domain selection allowed");
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {24}, true)),
               "SecurityException: Neither user 10123 nor current process has " + PRIV + ".", "radio power state needs READ_PRIVILEGED_PHONE_STATE");
            Cb many = new Cb();
            l.listenWithEventList(false, false, DEF, OWN, null, many, new int[] {1, 2, 7, 8, 9, 22}, false);
            eq(l.recordFor(many.binder).eventList, Set.of(1, 2, 7, 8, 9, 22), "several events in one record");
        }

        // ---- AppOpsManager.checkPackage ----
        {
            Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, "com.other", null, new Cb(), new int[] {1}, true)),
               "SecurityException: Package com.other does not belong to 10123", "listen: another app's package refused");
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, "com.missing", null, new Cb(), new int[] {}, true)),
               "SecurityException: Package com.missing does not belong to 10123", "listen: package checked before the unregister branch");
            eq(thrown(() -> l.addOnSubscriptionsChangedListener("com.other", null, new Cb())),
               "SecurityException: Package com.other does not belong to 10123", "addOnSubscriptionsChangedListener: package checked");
            eq(thrown(() -> l.addOnOpportunisticSubscriptionsChangedListener(null, null, new Cb())),
               "SecurityException: Package null does not belong to 10123", "null package refused");
            eq(thrown(() -> l.addCarrierConfigChangeListener(new Cb(), "com.other", null)),
               "SecurityException: Package com.other does not belong to 10123", "addCarrierConfigChangeListener: package checked");
            eq(thrown(() -> l.removeCarrierConfigChangeListener(new Cb(), "com.other")),
               "SecurityException: Package com.other does not belong to 10123", "removeCarrierConfigChangeListener: package checked");
            eq(thrown(() -> l.addSatelliteStateChangeListener(new Cb(), "com.other", null)),
               "SecurityException: Package com.other does not belong to 10123", "addSatelliteStateChangeListener: package checked");
            eq(thrown(() -> l.addCarrierPrivilegesCallback(0, new Cb(), "com.other", null)),
               "SecurityException: Package com.other does not belong to 10123", "addCarrierPrivilegesCallback: package checked first");
            h.uid = 10 * 100000 + APP_ID;
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {1}, true)), "none",
               "checkPackage resolves the package in the caller's user (user 10)");
            h.uid = 10 * 100000 + 10200;
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {1}, true)),
               "SecurityException: Package com.example.app does not belong to 1010200", "a uid of another app in user 10 is refused");
        }

        // ---- subscription ids ----
        {
            Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            Cb c1 = new Cb(), c2 = new Cb();
            l.listenWithEventList(false, false, -1, OWN, null, c1, new int[] {1}, true);
            l.listenWithEventList(false, false, 3, OWN, null, c2, new int[] {1}, true);
            eq(l.recordFor(c1.binder).subId, DEF, "invalid subId -> DEFAULT_SUBSCRIPTION_ID");
            eq(l.recordFor(c2.binder).subId + "/" + l.recordFor(c2.binder).phoneId, "3/-1", "explicit subId kept; no active subscription -> phoneId -1");
        }

        // ---- unregister ----
        {
            Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            Cb c = new Cb();
            l.listenWithEventList(false, false, DEF, OWN, null, c, new int[] {1, 9}, true);
            l.listenWithEventList(false, false, DEF, OWN, null, c, new int[] {2}, true);
            eq(l.records().size() + " " + l.recordFor(c.binder).eventList, "1 [2]", "listen again on the same binder replaces the event list");
            l.listenWithEventList(false, false, DEF, OWN, null, c, new int[] {}, true);
            check(!registered(l, c) && l.records().isEmpty(), "listen with no events (LISTEN_NONE / unregisterTelephonyCallback) removes the record");
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {}, false)), "none", "unregistering an unknown callback: no-op");
            Cb s = new Cb();
            l.addOnSubscriptionsChangedListener(OWN, null, s);
            check(registered(l, s), "subscription listener registered");
            l.removeOnSubscriptionsChangedListener("ignored", s);
            check(!registered(l, s), "removeOnSubscriptionsChangedListener removes (no package check, as AOSP)");
            Cb o = new Cb();
            l.addOnOpportunisticSubscriptionsChangedListener(OWN, null, o);
            l.removeOnSubscriptionsChangedListener(OWN, o);
            check(!registered(l, o), "opportunistic listener removed by removeOnSubscriptionsChangedListener");
            Cb cc = new Cb();
            l.addCarrierConfigChangeListener(cc, OWN, null);
            check(registered(l, cc), "carrier config listener registered");
            l.removeCarrierConfigChangeListener(cc, OWN);
            check(!registered(l, cc), "carrier config listener removed");
            Cb sat = new Cb();
            l.addSatelliteStateChangeListener(sat, OWN, null);
            h.granted.remove(BASIC);
            eq(thrown(() -> l.removeSatelliteStateChangeListener(sat, OWN)),
               "SecurityException: removeSatelliteStateChangeListener: Neither user 10123 nor current process has " + BASIC + ".",
               "removeSatelliteStateChangeListener needs READ_BASIC_PHONE_STATE");
            check(registered(l, sat), "refused removal keeps the satellite listener");
            h.granted.add(BASIC);
            l.removeSatelliteStateChangeListener(sat, OWN);
            check(!registered(l, sat), "satellite listener removed");
            Cb shared = new Cb();
            l.addOnSubscriptionsChangedListener(OWN, null, shared);
            l.listenWithEventList(false, false, DEF, OWN, null, shared, new int[] {1}, true);
            l.listenWithEventList(false, false, DEF, OWN, null, shared, new int[] {}, true);
            check(!registered(l, shared), "AOSP removes by binder: the whole record goes, whatever it holds");
        }

        // ---- multiple listeners ----
        {
            Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            Cb a1 = new Cb(), a2 = new Cb(), a3 = new Cb(), s1 = new Cb(), s2 = new Cb(), op = new Cb(), cc = new Cb(), sat = new Cb();
            l.listenWithEventList(false, false, DEF, OWN, null, a1, new int[] {1}, true);
            l.listenWithEventList(false, false, DEF, OWN, null, a2, new int[] {9}, true);
            l.listenWithEventList(false, false, DEF, OWN, null, a3, new int[] {21, 7}, false);
            l.addOnSubscriptionsChangedListener(OWN, null, s1);
            l.addOnSubscriptionsChangedListener(OWN, null, s2);
            l.addOnOpportunisticSubscriptionsChangedListener(OWN, null, op);
            l.addCarrierConfigChangeListener(cc, OWN, null);
            l.addSatelliteStateChangeListener(sat, OWN, null);
            eq(l.records().size(), 8, "eight callbacks, eight records");
            eq(l.recordFor(a2.binder).eventList, Set.of(9), "each record keeps its own events");
            check(l.recordFor(s1.binder).onSubscriptionsChangedListenerCallback == s1 && l.recordFor(op.binder).onOpportunisticSubscriptionsChangedListenerCallback == op
                  && l.recordFor(cc.binder).carrierConfigChangeListener == cc && l.recordFor(sat.binder).satelliteStateChangeListener == sat,
                  "each record keeps its callback in its own slot");
            l.listenWithEventList(false, false, DEF, OWN, null, a2, new int[] {}, true);
            check(registered(l, a1) && !registered(l, a2) && registered(l, a3) && l.records().size() == 7, "removing one leaves the others");
            Cb wrapper2 = new Cb(a1.binder);
            l.listenWithEventList(false, false, DEF, OWN, null, wrapper2, new int[] {2}, true);
            eq(l.records().size() + " " + l.recordFor(a1.binder).eventList, "7 [2]", "same binder through another wrapper: same record");
            Cb both = new Cb();
            l.addOnSubscriptionsChangedListener(OWN, null, both);
            l.addOnOpportunisticSubscriptionsChangedListener(OWN, null, both);
            TelephonyRegistryLogic.Record rb = l.recordFor(both.binder);
            check(l.records().size() == 8 && rb.onSubscriptionsChangedListenerCallback == both && rb.onOpportunisticSubscriptionsChangedListenerCallback == both,
                  "one binder registered as both subscription kinds: one record, both slots");
        }

        // ---- satellite / carrier privileges ----
        {
            Fake h = new Fake(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            eq(thrown(() -> l.addSatelliteStateChangeListener(new Cb(), OWN, null)),
               "SecurityException: addSatelliteStateChangeListener: Neither user 10123 nor current process has " + BASIC + ".",
               "satellite listener: READ_BASIC_PHONE_STATE (no active subscription for READ_PHONE_STATE)");
            h.granted.add(RPS);
            check(thrown(() -> l.addSatelliteStateChangeListener(new Cb(), OWN, null)).startsWith("SecurityException"),
                  "READ_PHONE_STATE does not help: it counts only on an active subscription");
            eq(l.records().size(), 0, "refused satellite listeners not kept");
            eq(thrown(() -> l.addCarrierPrivilegesCallback(0, new Cb(), OWN, null)),
               "SecurityException: addCarrierPrivilegesCallback: Neither user 10123 nor current process has " + PRIV + ".",
               "carrier privileges callback: READ_PRIVILEGED_PHONE_STATE enforced");
            h.granted.add(PRIV);
            eq(thrown(() -> l.addCarrierPrivilegesCallback(0, new Cb(), OWN, null)), "IllegalArgumentException: Invalid slot index: 0",
               "carrier privileges callback with the permission: slot 0 invalid with 0 modems");
            eq(thrown(() -> l.addCarrierPrivilegesCallback(-1, new Cb(), OWN, null)), "IllegalArgumentException: Invalid slot index: -1", "slot -1 invalid");
            eq(l.records().size(), 0, "no carrier privileges record");
            h.granted.remove(PRIV);
            eq(thrown(() -> l.removeCarrierPrivilegesCallback(new Cb(), OWN)),
               "SecurityException: removeCarrierPrivilegesCallback: Neither user 10123 nor current process has " + PRIV + ".",
               "removeCarrierPrivilegesCallback: READ_PRIVILEGED_PHONE_STATE enforced");
            h.granted.add(PRIV);
            eq(thrown(() -> l.removeCarrierPrivilegesCallback(new Cb(), OWN)), "none", "removeCarrierPrivilegesCallback with the permission: no-op");
        }

        // ---- per-pid registration limit ----
        {
            Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            List<Cb> cbs = new ArrayList<>();
            for (int i = 0; i < 50; i++) {
                Cb c = new Cb(); cbs.add(c);
                if (i % 2 == 0) l.listenWithEventList(false, false, DEF, OWN, null, c, new int[] {1}, true);
                else l.addOnSubscriptionsChangedListener(OWN, null, c);
            }
            eq(l.records().size(), 50, "50 records for one pid");
            eq(h.count(h.log, "has exceeded half the number of permissible registered listeners. Now at 25"), 1, "warning at half the limit");
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {1}, true)),
               "IllegalStateException: Pid 4321 has exceeded the number of permissible registered listeners. Ignoring request to add.",
               "51st registration in the pid: IllegalStateException");
            eq(thrown(() -> l.addCarrierConfigChangeListener(new Cb(), OWN, null)).startsWith("IllegalStateException: Pid 4321"), true,
               "the limit counts every kind of listener");
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, cbs.get(0), new int[] {9}, true)), "none",
               "an existing binder re-registers at the limit");
            h.pid.set(999);
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {1}, true)), "none", "another pid has its own count");
            h.pid.set(4321);
            l.listenWithEventList(false, false, DEF, OWN, null, cbs.get(0), new int[] {}, true);
            eq(thrown(() -> l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {1}, true)), "none", "after an unregister there is room again");
            Fake hs = grantedAll(); hs.uid = 1000; TelephonyRegistryLogic ls = new TelephonyRegistryLogic(hs);
            for (int i = 0; i < 60; i++) ls.listenWithEventList(false, false, DEF, "android", null, new Cb(), new int[] {1}, true);
            eq(ls.records().size(), 60, "system uid is exempt from the limit");
            Fake hp = grantedAll(); hp.uid = 1001; hp.appIds.put("com.android.phone", 1001); TelephonyRegistryLogic lp = new TelephonyRegistryLogic(hp);
            for (int i = 0; i < 55; i++) lp.addOnSubscriptionsChangedListener("com.android.phone", null, new Cb());
            eq(lp.records().size(), 55, "phone uid is exempt from the limit");
        }

        // ---- notify* as an app gets them ----
        {
            Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            Cb keep = new Cb();
            l.listenWithEventList(false, false, DEF, OWN, null, keep, new int[] {1}, true);
            int partialBefore = h.partial.size();
            for (String m : NOTIFY) {
                eq(thrown(() -> l.notify(m)), "none", m + ": no exception for an app (AOSP returns after the permission check)");
                eq(h.count(h.log, "Modify Phone State Permission Denial: " + m + " from pid=4321, uid=10123"), 1, m + ": denial logged");
            }
            eq(h.partial.size(), partialBefore, "denied notify*: nothing reported as handled");
            eq(l.records().size(), 1, "denied notify*: registrations untouched");
            eq(thrown(() -> l.notifyCarrierNetworkChange()), "SecurityException: notifyCarrierNetworkChange without carrier privilege",
               "notifyCarrierNetworkChange: SecurityException (no subscription grants carrier privilege)");
            eq(thrown(() -> l.notifyCarrierNetworkChangeForPhoneAndSubId(5)),
               "SecurityException: notifyCarrierNetworkChange without carrier privilege on subId 5", "notifyCarrierNetworkChangeForPhoneAndSubId: SecurityException");
            eq(thrown(() -> l.notifyCarrierConfigChanged(0)), "IllegalArgumentException: Invalid phoneId: 0", "notifyCarrierConfigChanged: phoneId validated first");
            eq(thrown(() -> l.notifySatellitePurchaseModeChanged(1)), "none", "notifySatellitePurchaseModeChanged: no permission check in AOSP 17, invalid phone -> return");
            eq(h.partial.size(), partialBefore, "nothing reported for the app's notify* calls");
            h.granted.add(MODIFY);
            eq(thrown(() -> l.notify("notifyServiceState()")), "none", "MODIFY_PHONE_STATE holder: accepted");
            eq(h.count(h.partial, "notifyServiceState() from a MODIFY_PHONE_STATE holder dropped"), 1, "holder's notify: [PARTIAL] dropped (no phone state here)");
            eq(thrown(() -> l.notifyCarrierNetworkChangeForPhoneAndSubId(5)), "none", "holder: notifyCarrierNetworkChangeForPhoneAndSubId accepted");
            eq(thrown(() -> l.notifyCarrierConfigChanged(0)), "IllegalArgumentException: Invalid phoneId: 0", "holder: notifyCarrierConfigChanged still rejects slot 0");
            eq(thrown(() -> l.notifyCarrierNetworkChange()).startsWith("SecurityException"), true, "holder: notifyCarrierNetworkChange still needs carrier privilege");
        }

        // ---- the once-per-process [PARTIAL] ----
        {
            Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            l.notify("notifyCallState()");
            eq(h.partial.size(), 0, "no [PARTIAL] before the first registration");
            l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {1}, true);
            l.addOnSubscriptionsChangedListener(OWN, null, new Cb());
            l.addOnOpportunisticSubscriptionsChangedListener(OWN, null, new Cb());
            l.addCarrierConfigChangeListener(new Cb(), OWN, null);
            l.addSatelliteStateChangeListener(new Cb(), OWN, null);
            thrown(() -> l.addCarrierPrivilegesCallback(0, new Cb(), OWN, null));
            eq(h.partial.size(), 1, "one [PARTIAL] for many registrations");
            check(h.partial.get(0).startsWith("telephony registry: no modem; static no-service state"), "[PARTIAL] text");
            Fake h2 = grantedAll(); TelephonyRegistryLogic l2 = new TelephonyRegistryLogic(h2);
            l2.addCarrierConfigChangeListener(new Cb(), OWN, null);
            eq(h2.partial.size(), 1, "[PARTIAL] on the first registration of any kind");
            Fake h3 = new Fake(); TelephonyRegistryLogic l3 = new TelephonyRegistryLogic(h3);
            thrown(() -> l3.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {24}, true));
            eq(h3.partial.size(), 1, "[PARTIAL] also when the first registration is refused");
        }

        // ---- concurrency ----
        {
            final int THREADS = 16, OPS = 300;
            Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
            Cb shared = new Cb();
            ExecutorService ex = Executors.newFixedThreadPool(THREADS);
            CountDownLatch go = new CountDownLatch(1);
            List<Future<Integer>> fs = new ArrayList<>();
            AtomicInteger errors = new AtomicInteger();
            for (int t = 0; t < THREADS; t++) {
                final int tid = t;
                fs.add(ex.submit(() -> {
                    h.pid.set(5000 + tid);
                    go.await();
                    int kept = 0;
                    Deque<Cb> live = new ArrayDeque<>();
                    for (int i = 0; i < OPS; i++) {
                        try {
                            Cb c = new Cb();
                            switch (i % 4) {
                                case 0: l.listenWithEventList(false, false, DEF, OWN, null, c, new int[] {1, 9}, true); break;
                                case 1: l.addOnSubscriptionsChangedListener(OWN, null, c); break;
                                case 2: l.addCarrierConfigChangeListener(c, OWN, null); break;
                                default: l.addOnOpportunisticSubscriptionsChangedListener(OWN, null, c); break;
                            }
                            live.add(c);
                            if (live.size() > 20) l.removeOnSubscriptionsChangedListener(OWN, live.poll());
                            l.listenWithEventList(false, false, DEF, OWN, null, shared, new int[] {(i % 2) + 1}, true);
                            if (i % 3 == 0) l.listenWithEventList(false, false, DEF, OWN, null, shared, new int[] {}, true);
                            l.records();
                        } catch (RuntimeException e) {
                            errors.incrementAndGet();
                            System.out.println("concurrency error: " + e);
                        }
                    }
                    return live.size();
                }));
            }
            go.countDown();
            int expected = 0;
            for (Future<Integer> f : fs) expected += f.get(60, TimeUnit.SECONDS);
            ex.shutdown();
            eq(errors.get(), 0, "concurrent registrations: no exception (no thread reached its pid limit)");
            int sharedRecords = l.recordFor(shared.binder) == null ? 0 : 1;
            eq(l.records().size(), expected + sharedRecords, "concurrent registrations: every live callback has exactly one record");
            l.listenWithEventList(false, false, DEF, OWN, null, shared, new int[] {7}, true);
            int sharedCount = 0;
            for (TelephonyRegistryLogic.Record r : l.records()) if (r.binder == shared.binder) sharedCount++;
            eq(sharedCount, 1, "a binder raced by 16 threads ends with one record");
            eq(h.partial.size(), 1, "one [PARTIAL] under concurrency");
        }
        {
            // the limit is decided under the lock: 32 threads x 5 new callbacks in one pid -> exactly 50 kept
            boolean allExact = true;
            for (int round = 0; round < 25; round++) {
                Fake h = grantedAll(); TelephonyRegistryLogic l = new TelephonyRegistryLogic(h);
                ExecutorService ex = Executors.newFixedThreadPool(32);
                CyclicBarrier barrier = new CyclicBarrier(32);
                AtomicInteger ok = new AtomicInteger(), limited = new AtomicInteger(), other = new AtomicInteger();
                List<Future<?>> fs = new ArrayList<>();
                for (int t = 0; t < 32; t++) {
                    fs.add(ex.submit(() -> {
                        barrier.await();
                        for (int i = 0; i < 5; i++) {
                            try {
                                l.listenWithEventList(false, false, DEF, OWN, null, new Cb(), new int[] {1}, true);
                                ok.incrementAndGet();
                            } catch (IllegalStateException e) {
                                limited.incrementAndGet();
                            } catch (RuntimeException e) {
                                other.incrementAndGet();
                            }
                        }
                        return null;
                    }));
                }
                for (Future<?> f : fs) f.get(60, TimeUnit.SECONDS);
                ex.shutdown();
                if (ok.get() != 50 || limited.get() != 110 || other.get() != 0 || l.records().size() != 50) {
                    allExact = false;
                    System.out.println("limit race round " + round + ": ok=" + ok + " limited=" + limited + " other=" + other + " records=" + l.records().size());
                }
            }
            check(allExact, "limit race (25 rounds): exactly 50 registered, 110 IllegalStateException, 50 records");
        }

        System.out.println("passed=" + (n.get() - fails.get()) + " failed=" + fails.get());
        System.exit(fails.get() == 0 ? 0 : 1);
    }
}
'''

# AOSP 17 ITelephonyRegistry (core/java/com/android/internal/telephony/ITelephonyRegistry.aidl, 66 methods) and each
# adapter body.
AIDL = {
    'addOnSubscriptionsChangedListener': r'mLogic\.addOnSubscriptionsChangedListener\(pkg, featureId, callback\);',
    'addOnOpportunisticSubscriptionsChangedListener':
        r'mLogic\.addOnOpportunisticSubscriptionsChangedListener\(pkg, featureId, callback\);',
    'removeOnSubscriptionsChangedListener': r'mLogic\.removeOnSubscriptionsChangedListener\(pkg, callback\);',
    'listenWithEventList': r'mLogic\.listenWithEventList\(renounceFineLocationAccess, renounceCoarseLocationAccess, subId, pkg,'
                           r'\s*featureId, callback, events, notifyNow\);',
    'addCarrierPrivilegesCallback': r'mLogic\.addCarrierPrivilegesCallback\(phoneId, callback, pkg, featureId\);',
    'removeCarrierPrivilegesCallback': r'mLogic\.removeCarrierPrivilegesCallback\(callback, pkg\);',
    'addCarrierConfigChangeListener': r'mLogic\.addCarrierConfigChangeListener\(listener, pkg, featureId\);',
    'removeCarrierConfigChangeListener': r'mLogic\.removeCarrierConfigChangeListener\(listener, pkg\);',
    'addSatelliteStateChangeListener': r'mLogic\.addSatelliteStateChangeListener\(listener, pkg, featureId\);',
    'removeSatelliteStateChangeListener': r'mLogic\.removeSatelliteStateChangeListener\(listener, pkg\);',
    'notifyCarrierNetworkChange': r'mLogic\.notifyCarrierNetworkChange\(\);',
    'notifyCarrierNetworkChangeForPhoneAndSubId': r'mLogic\.notifyCarrierNetworkChangeForPhoneAndSubId\(subId\);',
    'notifyCarrierConfigChanged': r'mLogic\.notifyCarrierConfigChanged\(phoneId\);',
    'notifySatellitePurchaseModeChanged': r'mLogic\.notifySatellitePurchaseModeChanged\(subId\);',
}
for _m, _s in NOTIFY.items():
    AIDL[_m] = r'mLogic\.notify\("%s"\);' % re.escape(_s)

# Host implementation facts the adapter must keep (name, pattern).
HOST = [
    ('caller uid', r'return Binder\.getCallingUid\(\);'),
    ('caller pid', r'return Binder\.getCallingPid\(\);'),
    ('checkPackage via getPackageUidAsUser', r'return ctx\.getPackageManager\(\)\.getPackageUidAsUser\(packageName, userId\);'),
    ('permission check path', r'ctx\.checkCallingOrSelfPermission\(permission\) == PackageManager\.PERMISSION_GRANTED'),
    ('permission enforce path', r'ctx\.enforceCallingOrSelfPermission\(permission, message\);'),
    ('app-op noted', r'return ops\.noteOpNoThrow\(op, uid, packageName, featureId, null\);'),
    ('no AppOpsManager -> MODE_ERRORED', r'if \(ops == null\) return AppOpsManager\.MODE_ERRORED;'),
    ('location switch', r'return lm\.isLocationEnabledForUser\(UserHandle\.of\(userId\)\);'),
    ('no LocationManager -> location off', r'if \(lm == null\) return false;'),
    ('callback identity is asBinder()', r'return \(\(IInterface\) callback\)\.asBinder\(\);'),
    ('[PARTIAL] prefix', r'AdapterLog\.w\(TAG, "\[PARTIAL\] " \+ message\);'),
    ('targetSdk from the app', r'ctx\.getApplicationInfo\(\)\.targetSdkVersion'),
]


def body_of(src, name):
    m = re.search(r'@Override\s+public [\w.<>\[\] ]+ %s\(' % name, src)
    if not m:
        return None
    body = src[m.end():]
    depth, i = 0, body.index('{')
    for j in range(i, len(body)):
        depth += {'{': 1, '}': -1}.get(body[j], 0)
        if depth == 0:
            return body[i:j + 1]
    return None


def audit(root):
    out = []
    src = (root / ADAPTER).read_text()
    for name, pat in AIDL.items():
        body = body_of(src, name)
        if body is None:
            out.append('FAIL adapter: %s not overridden' % name)
        elif not re.search(pat, body, re.S):
            out.append('FAIL adapter %s: body does not match %s' % (name, pat))
    for what, pat in HOST:
        if not re.search(pat, src, re.S):
            out.append('FAIL adapter host: %s' % what)
    if 'extends ITelephonyRegistry.Stub implements ITelephonyRegistry' not in src:
        out.append('FAIL adapter: must extend ITelephonyRegistry.Stub')
    calls = re.findall(r'\b(?:callback|listener|cb|r\.\w+)\.on[A-Z]\w*\(', src)
    if calls or 'Handler' in re.sub(r'//[^\n]*|/\*.*?\*/', '', src, flags=re.S):
        out.append('FAIL adapter: invokes or schedules a callback %s (AOSP reports nothing on this device)' % calls)
    sm = (root / SM).read_text()
    if not re.search(r'case "telephony\.registry":\s*return getAdapterBinder\("adapter\.telephony\.TelephonyRegistryAdapter"\);', sm):
        out.append('FAIL OHServiceManager: "telephony.registry" not routed to TelephonyRegistryAdapter')
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'adapter/telephony').mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/telephony/TelephonyRegistryLogic.java')
        notify = ', '.join('"%s"' % s for s in sorted(set(NOTIFY.values())))
        (td / 'adapter/telephony/TelephonyRegistryHostTest.java').write_text(TEST.replace('%NOTIFY%', notify))
        srcs = [str(td / x) for x in ('adapter/telephony/TelephonyRegistryLogic.java',
                                       'adapter/telephony/TelephonyRegistryHostTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0
        try:
            r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.telephony.TelephonyRegistryHostTest'],
                               capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return fails + ['FAIL java: timeout'], 0
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return fails, (int(m.group(1)) if m else 0)


MUTATIONS = [
    ('location hard denial made soft', LOGIC,
     '                case DENIED_HARD:\n                    throw new SecurityException("Unable to listen for events " + events + " due to "\n                            + "insufficient location permissions.");',
     '                case DENIED_HARD:\n                    isPermissionCheckSuccessful = false;\n                    break;'),
    ('location soft denial ignored', LOGIC, '                case DENIED_SOFT:\n                    isPermissionCheckSuccessful = false;\n', '                case DENIED_SOFT:\n'),
    ('location switch ignored', LOGIC, '        if (!host.isLocationEnabledForUser(uid / PER_USER_RANGE)) {', '        if (false) {'),
    ('fine location enforced below Q', LOGIC, 'ACCESS_FINE_LOCATION, OPSTR_FINE_LOCATION, Q,', 'ACCESS_FINE_LOCATION, OPSTR_FINE_LOCATION, 0,'),
    ('coarse location excused below Q', LOGIC, 'ACCESS_COARSE_LOCATION, OPSTR_COARSE_LOCATION, 0,', 'ACCESS_COARSE_LOCATION, OPSTR_COARSE_LOCATION, Q,'),
    ('location app-op errored made soft', LOGIC, 'return mode == MODE_ERRORED ? LocationResult.DENIED_HARD : LocationResult.DENIED_SOFT;',
     'return LocationResult.DENIED_SOFT;'),
    ('system uid not exempt from location', LOGIC,
     '        if (isSystemOrPhone(uid) || isSameApp(uid, NETWORK_STACK_UID) || isSameApp(uid, ROOT_UID)) {\n            return LocationResult.ALLOWED;',
     '        if (isSameApp(uid, NETWORK_STACK_UID) || isSameApp(uid, ROOT_UID)) {\n            return LocationResult.ALLOWED;'),
    ('emergency number list needs no READ_PHONE_STATE', LOGIC,
     '                || events.contains(EVENT_EMERGENCY_NUMBER_LIST_CHANGED)) {\n            return true;', '                ) {\n            return true;'),
    ('call state READ_PHONE_STATE not targetSdk-gated', LOGIC,
     '        if ((events.contains(EVENT_LEGACY_CALL_STATE_CHANGED) || events.contains(EVENT_CALL_STATE_CHANGED))\n                && atLeastS) {',
     '        if ((events.contains(EVENT_LEGACY_CALL_STATE_CHANGED) || events.contains(EVENT_CALL_STATE_CHANGED))) {'),
    ('display info gate inverted', LOGIC, '        if (events.contains(EVENT_DISPLAY_INFO_CHANGED) && !atLeastS) {',
     '        if (events.contains(EVENT_DISPLAY_INFO_CHANGED) && atLeastS) {'),
    ('cell info READ_PHONE_STATE dropped', LOGIC, '        if (events.contains(EVENT_CELL_INFO_CHANGED) && atLeastS) {\n            return true;\n        }\n', ''),
    ('targetSdk S boundary off by one', LOGIC, '        final boolean atLeastS = host.targetSdkVersion() >= S;', '        final boolean atLeastS = host.targetSdkVersion() > S;'),
    ('READ_PHONE_STATE app-op ignored', LOGIC,
     '        return host.noteOp(OPSTR_READ_PHONE_STATE, host.callingUid(), callingPackage, callingFeatureId)\n                == MODE_ALLOWED;',
     '        return true;'),
    ('no carrier-privilege path for a valid subId', LOGIC,
     '                if (isValidSubscriptionId(subId)) {\n                    enforceCarrierPrivilege(message);\n                    return true;\n                }\n', ''),
    ('READ_PRIVILEGED_PHONE_STATE does not satisfy READ_PHONE_STATE', LOGIC,
     '            host.enforcePermission(READ_PRIVILEGED_PHONE_STATE, message);\n            return true;',
     '            if (true) throw new SecurityException("x");\n            return true;'),
    ('precise set misses DATA_ENABLED', LOGIC, '                || events.contains(EVENT_DATA_ENABLED_CHANGED)\n', ''),
    ('precise check dropped', LOGIC, '            try {\n                host.enforcePermission(READ_PRECISE_PHONE_STATE, null);\n            } catch (SecurityException se) {\n                enforceCarrierPrivilege(message);\n            }',
     '            ;'),
    ('emergency session check dropped', LOGIC, '            host.enforcePermission(READ_ACTIVE_EMERGENCY_SESSION, null);', '            ;'),
    ('privileged set misses NETWORK_SECURITY_EVENTS', LOGIC, '                || events.contains(EVENT_SECURITY_ALGORITHMS_CHANGED)\n                || events.contains(EVENT_NETWORK_SECURITY_EVENTS);',
     '                || events.contains(EVENT_SECURITY_ALGORITHMS_CHANGED);'),
    ('basic phone state check dropped', LOGIC, '            host.enforcePermission(READ_BASIC_PHONE_STATE, null);', '            ;'),
    ('checkPackage dropped', LOGIC, '        if (packageName == null || host.packageUidAsUser(packageName, uid / PER_USER_RANGE) != uid) {', '        if (packageName == null) {'),
    ('checkPackage ignores the caller user', LOGIC, 'host.packageUidAsUser(packageName, uid / PER_USER_RANGE) != uid', 'host.packageUidAsUser(packageName, 0) != uid'),
    ('package checked after the unregister branch', LOGIC,
     '        checkPackage(uid, callingPackage);\n\n        if (eventList.isEmpty()) {\n            remove(host.binderOf(callback));\n            return;\n        }',
     '        if (eventList.isEmpty()) {\n            remove(host.binderOf(callback));\n            return;\n        }\n        checkPackage(uid, callingPackage);'),
    ('empty event list does not unregister', LOGIC, '        if (eventList.isEmpty()) {\n            remove(host.binderOf(callback));\n            return;\n        }', ''),
    ('soft denial still registers', LOGIC, '        if (!checkListenerPermission(eventList, subId, callingPackage, callingFeatureId, "listen")) {\n            return;\n        }',
     '        checkListenerPermission(eventList, subId, callingPackage, callingFeatureId, "listen");'),
    ('no de-duplication by binder', LOGIC, '                if (binder == r.binder) {\n                    return r;    // already registered\n                }\n', ''),
    ('remove does nothing', LOGIC, '                if (mRecords.get(i).binder == binder) {\n                    mRecords.remove(i);', '                if (mRecords.get(i).binder == binder) {\n                    mRecords.get(i);'),
    ('per-pid limit not enforced', LOGIC, '        if (doesLimitApply && numRecordsForPid >= DEFAULT_PER_PID_REGISTRATION_LIMIT) {', '        if (false) {'),
    ('per-pid limit off by one', LOGIC, 'numRecordsForPid >= DEFAULT_PER_PID_REGISTRATION_LIMIT) {', 'numRecordsForPid > DEFAULT_PER_PID_REGISTRATION_LIMIT) {'),
    ('limit exempts the app itself (literal Process.myUid in-process)', LOGIC, '        return !isSystemOrPhone(callingUid);', '        return false;'),
    ('system uid not exempt from the limit', LOGIC, '        return !isSystemOrPhone(callingUid);', '        return true;'),
    ('default subId not applied', LOGIC, '            r.subId = subscriptionId;', '            r.subId = subId;'),
    ('renounce flags swapped', LOGIC, '            r.renounceCoarseLocationAccess = renounceCoarseLocationAccess;\n            r.renounceFineLocationAccess = renounceFineLocationAccess;',
     '            r.renounceCoarseLocationAccess = renounceFineLocationAccess;\n            r.renounceFineLocationAccess = renounceCoarseLocationAccess;'),
    ('a modem appears', LOGIC, '    static final int ACTIVE_MODEM_COUNT = 0;', '    static final int ACTIVE_MODEM_COUNT = 1;'),
    ('notify* throws for apps (not AOSP)', LOGIC, '        if (!checkNotifyPermission(method)) {\n            return;\n        }\n        notifyFromHolder(method);',
     '        if (!checkNotifyPermission(method)) {\n            throw new SecurityException(method);\n        }\n        notifyFromHolder(method);'),
    ('notify* denial not logged', LOGIC, '        host.log("Modify Phone State Permission Denial: " + method + " from pid=" + host.callingPid()\n                + ", uid=" + host.callingUid());',
     '        ;'),
    ('notifyCarrierNetworkChange accepted', LOGIC, '        throw new SecurityException("notifyCarrierNetworkChange without carrier privilege");', '        return;'),
    ('notifyCarrierNetworkChangeForPhoneAndSubId accepted', LOGIC,
     '            throw new SecurityException(\n                    "notifyCarrierNetworkChange without carrier privilege on subId " + subId);', '            return;'),
    ('notifyCarrierConfigChanged phoneId not validated', LOGIC, '            throw new IllegalArgumentException("Invalid phoneId: " + phoneId);', '            return;'),
    ('satellite listener needs no permission', LOGIC, '        host.enforcePermission(READ_BASIC_PHONE_STATE, message);', '        ;'),
    ('carrier privileges permission not enforced', LOGIC, '        host.enforcePermission(READ_PRIVILEGED_PHONE_STATE, "addCarrierPrivilegesCallback");\n', ''),
    ('[PARTIAL] on every registration', LOGIC, '        if (mNoModemNoted.compareAndSet(false, true)) {', '        if (!mNoModemNoted.getAndSet(true) || true) {'),
    ('[PARTIAL] never', LOGIC, '            host.logPartial(NO_MODEM_PARTIAL);', '            ;'),
    ('remove not under the lock', LOGIC, '    private void remove(Object binder) {\n        synchronized (mRecords) {',
     '    private void remove(Object binder) {\n        {'),
    ('adapter: renounce arguments swapped', ADAPTER, 'mLogic.listenWithEventList(renounceFineLocationAccess, renounceCoarseLocationAccess, subId, pkg,',
     'mLogic.listenWithEventList(renounceCoarseLocationAccess, renounceFineLocationAccess, subId, pkg,'),
    ('adapter: wrong AOSP string for notifyBarringInfoChanged', ADAPTER, 'mLogic.notify("notifyBarringInfo()");', 'mLogic.notify("notifyBarringInfoChanged()");'),
    ('adapter: identity is the wrapper, not asBinder()', ADAPTER, 'return ((IInterface) callback).asBinder();', 'return callback;'),
    ('adapter: [PARTIAL] prefix lost', ADAPTER, 'AdapterLog.w(TAG, "[PARTIAL] " + message);', 'AdapterLog.w(TAG, message);'),
    ('adapter: app-op not noted', ADAPTER, 'return ops.noteOpNoThrow(op, uid, packageName, featureId, null);', 'return AppOpsManager.MODE_ALLOWED;'),
    ('route dropped', SM, '            case "telephony.registry":\n', ''),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_telephony_registry_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + len(HOST) + 3
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL OHServiceManager')))
    print('passed=%d failed=%d' % (passed + audit_checks - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, SM):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_telephony_registry_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
