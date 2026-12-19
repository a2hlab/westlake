#!/usr/bin/env python3
"""Host test of the trust service (adapter.trust.TrustLogic, adapter.core.IncomingUser.handleFull), S5.

TrustLogic has no Android types: its platform side is the Host interface, replaced here by a fake (caller uid and
user, granted permissions, the OH screen-lock answers IS_SCREEN_LOCKED / IS_SECURE_MODE as 1 / 0 / a negative
failure code, a callback queue the test drains, and recorders for the ITrustListener / IDeviceLockedStateListener
calls and the log).  The checks are AOSP 17 TrustManagerService semantics for an app caller (frameworks/base
android-17.0.0_r1, services/core/java/com/android/server/trust/TrustManagerService.java, and KeyguardManager.java for
the "cannot answer" value): isDeviceLocked / isDeviceSecure (virtual device false, handleIncomingUser requireFull,
deviceLocked = secure && showing && !trusted && !biometric, unreadable OH state -> false + [PARTIAL] once), the
listener registration (TRUST_LISTENER, dedup by binder, updateTrustAll's onTrustManagedChanged(false) +
onTrustChanged(false, false, user, 0)), the keyguard reports (ACCESS_KEYGUARD_SECURE_STORAGE first, then the no-agent
behaviour, onEnabledTrustAgentsChanged, the biometric flag and device-locked notifications), the fixed answers
(isActiveUnlockRunning, isTrustUsuallyManaged, isInSignificantPlace) and the device-locked listener registry.

Source audit of TrustManagerAdapter / oh_screenlock_client.cpp / compile_oh_bridge.sh / OHServiceManager (they need
the real framework or the OH toolchain, so the jar and bridge builds compile them): every AOSP 17 ITrustManager
method is overridden and goes through the logic, the generated @EnforcePermission helpers run first where the AIDL
declares them, the JNI asks SA 3704 codes 0 / 1 with the ScreenLockManagerInterface token, the TRUST stage module
compiles it, and the "trust" route.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_trust_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/trust/java/TrustLogic.java'
ADAPTER = 'src/framework/app-bridge/trust/java/TrustManagerAdapter.java'
JNI = 'src/framework/app-bridge/trust/jni/oh_screenlock_client.cpp'
BUILD = 'build/inner/app-bridge/compile_oh_bridge.sh'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
IU = 'src/framework/app-bridge/core/java/IncomingUser.java'


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_trust_test.py')   # a JDK that runs here, else SKIP (T121)


TEST = r'''
package adapter.trust;

import java.util.*;

public class TrustHostTest {
    static int fails = 0, n = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { void run() throws Exception; }
    static String thrown(Body b) {
        try { b.run(); return "none"; } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }

    /** A listener proxy: the binder is the identity (TrustManager makes one ITrustListener.Stub per listener). */
    static final class L {
        final Object binder; boolean dead;
        L(Object binder) { this.binder = binder; }
        @Override public String toString() { return "L(" + binder + ")"; }
    }

    static class Fake implements TrustLogic.Host {
        int uid = 10123, user = 0, locked = 1, secure = 1;
        Set<String> perms = new HashSet<>();
        List<Runnable> queue = new ArrayList<>();
        List<String> calls = new ArrayList<>(), log = new ArrayList<>();
        public int callingUid() { return uid; }
        public int userId() { return user; }
        public boolean hasPermission(String p) { return perms.contains(p); }
        public void enforcePermission(String p, String m) {
            if (!perms.contains(p)) throw new SecurityException(m + ": Neither user " + uid + " nor current process has " + p + ".");
        }
        public int ohScreenLocked() { calls.add("oh:locked"); return locked; }
        public int ohSecureMode() { calls.add("oh:secure"); return secure; }
        public Object listenerBinder(Object l) { return ((L) l).binder; }
        public void post(Runnable r) { queue.add(r); }
        public boolean onTrustManagedChanged(Object l, boolean managed, int u) {
            if (((L) l).dead) { calls.add(((L) l).binder + ".dead"); return false; }
            calls.add(((L) l).binder + ".managed(" + managed + "," + u + ")"); return true;
        }
        public boolean onTrustChanged(Object l, boolean enabled, boolean newly, int u, int flags) {
            if (((L) l).dead) { calls.add(((L) l).binder + ".dead"); return false; }
            calls.add(((L) l).binder + ".trust(" + enabled + "," + newly + "," + u + "," + flags + ")"); return true;
        }
        public boolean onEnabledTrustAgentsChanged(Object l, int u) {
            if (((L) l).dead) { calls.add(((L) l).binder + ".dead"); return false; }
            calls.add(((L) l).binder + ".agents(" + u + ")"); return true;
        }
        public void onDeviceLockedStateChanged(Object l, boolean locked) { calls.add(((L) l).binder + ".locked(" + locked + ")"); }
        public void logPartial(String m) { log.add(m); }
        int processUid = 20010041;   // OH uid: user 100, app 10041
        List<String> state = new ArrayList<>();
        public int processUid() { return processUid; }
        public void logState(String m) { state.add(m); }
        void drain() { while (!queue.isEmpty()) queue.remove(0).run(); }
        int count(String s) { int c = 0; for (String x : log) if (x.contains(s)) c++; return c; }
        List<String> listenerCalls() { List<String> o = new ArrayList<>(); for (String c : calls) if (!c.startsWith("oh:")) o.add(c); return o; }
    }

    public static void main(String[] a) throws Exception {
        Fake h = new Fake();
        TrustLogic t = new TrustLogic(h);

        // ---- isDeviceLocked / isDeviceSecure from the OH screen-lock state ----
        eq(t.isDeviceLocked(0, 0), true, "secure + lock screen up: locked");
        eq(t.isDeviceSecure(0, 0), true, "PIN credential: secure");
        h.locked = 0;
        eq(t.isDeviceLocked(0, 0), false, "secure, lock screen dismissed: not locked");
        h.locked = 1; h.secure = 0;
        eq(t.isDeviceLocked(0, 0), false, "lock screen up but no credential (swipe): not locked (deviceLocked needs secure)");
        eq(t.isDeviceSecure(0, 0), false, "no credential: not secure");
        h.calls.clear();
        t.isDeviceLocked(0, 0);
        eq(h.calls, List.of("oh:secure"), "not secure: the lock screen is not even asked");
        h.secure = 1;
        eq(t.isDeviceLocked(0, 7), false, "a virtual device is considered insecure: isDeviceLocked false");
        eq(t.isDeviceSecure(0, 7), false, "a virtual device: isDeviceSecure false");
        h.calls.clear();
        t.isDeviceSecure(0, 7);
        eq(h.calls.size(), 0, "virtual device answered before any OH query");
        // unreadable OH state: KeyguardManager's answer for a TrustManager that cannot answer
        h.secure = -2;
        eq(t.isDeviceLocked(0, 0), false, "OH secure-mode unreadable: isDeviceLocked false");
        eq(t.isDeviceSecure(0, 0), false, "OH secure-mode unreadable: isDeviceSecure false");
        h.secure = 1; h.locked = -100;
        eq(t.isDeviceLocked(0, 0), false, "OH lock-screen unreadable (no native): isDeviceLocked false");
        eq(t.isDeviceSecure(0, 0), true, "isDeviceSecure needs only the secure-mode answer");
        eq(h.count("the OH screen-lock state is unreadable"), 1, "unreadable [PARTIAL] once");
        List<String> firsts = new ArrayList<>();
        for (String x : h.state) if (x.contains("(first answer;")) firsts.add(x);
        eq(firsts, List.of(
            "[STATE] trust S5 - isDeviceLocked = true (first answer; OH ScreenLock SA 3704: secure=1, lockScreenShowing=1, biometricUnlocked=false; Android user 0, OH uid 20010041, OH user 100)",
            "[STATE] trust S5 - isDeviceSecure = true (first answer; OH ScreenLock SA 3704: secure=1; Android user 0, OH uid 20010041, OH user 100)"),
            "board check 3: the first secure / locked answers logged once each, with the OH facts and the OH user");
        Fake hs = new Fake();
        TrustLogic ts = new TrustLogic(hs);
        ts.isDeviceLocked(0, 0); ts.isDeviceLocked(0, 0);
        hs.locked = 0; ts.isDeviceLocked(0, 0); ts.isDeviceLocked(0, 0);
        hs.locked = 1; ts.isDeviceLocked(0, 0);
        eq(hs.state, List.of(
            "[STATE] trust S5 - isDeviceLocked = true (first answer; OH ScreenLock SA 3704: secure=1, lockScreenShowing=1, biometricUnlocked=false; Android user 0, OH uid 20010041, OH user 100)",
            "[STATE] trust S5 - isDeviceLocked changed true -> false (OH ScreenLock SA 3704: secure=1, lockScreenShowing=0, biometricUnlocked=false; Android user 0, OH uid 20010041, OH user 100)",
            "[STATE] trust S5 - isDeviceLocked changed false -> true (OH ScreenLock SA 3704: secure=1, lockScreenShowing=1, biometricUnlocked=false; Android user 0, OH uid 20010041, OH user 100)"),
            "board check 2: every change of the answer logged (unlock, lock again), repeats not");
        for (int k = 0; k < 60; k++) { hs.locked = k % 2; ts.isDeviceLocked(0, 0); }
        long changes = hs.state.stream().filter(x -> x.contains(" changed ")).count();
        eq(changes, (long) TrustLogic.STATE_CHANGE_LINES, "change lines capped at STATE_CHANGE_LINES per process");
        eq(hs.state.get(hs.state.size() - 1), "[STATE] trust S5 - 50 state changes logged; later changes are not", "... then one closing note");
        eq(hs.state.size(), 1 + TrustLogic.STATE_CHANGE_LINES + 1, "... and nothing after it");
        h.locked = 1;
        // users
        String denial = "SecurityException: Permission Denial: %s asks to run as user %d but is calling from uid u0a123; "
                + "this requires android.permission.INTERACT_ACROSS_USERS_FULL";
        eq(thrown(() -> t.isDeviceLocked(10, 0)), String.format(denial, "isDeviceLocked", 10), "another user without INTERACT_ACROSS_USERS_FULL: denial naming FULL only");
        h.perms.add("android.permission.INTERACT_ACROSS_USERS");
        eq(thrown(() -> t.isDeviceSecure(10, 0)), String.format(denial, "isDeviceSecure", 10), "INTERACT_ACROSS_USERS alone is not enough (requireFull)");
        eq(thrown(() -> t.isDeviceLocked(-2, 0)), String.format(denial, "isDeviceLocked", -2), "USER_CURRENT without FULL: denied");
        eq(t.isDeviceLocked(-3, 0), true, "USER_CURRENT_OR_SELF without FULL: the caller's own user");
        h.perms.add("android.permission.INTERACT_ACROSS_USERS_FULL");
        eq(t.isDeviceLocked(-2, 0), true, "USER_CURRENT with FULL: the current (= own) user");
        check(thrown(() -> t.isDeviceLocked(10, 0)).startsWith("UnsupportedOperationException: trust: isDeviceLocked for user 10"),
              "another user with FULL: UnsupportedOperationException (OH answers for the foreground user only)");
        eq(thrown(() -> t.isDeviceLocked(-1, 0)), "IllegalArgumentException: Call does not support special user #-1", "USER_ALL: special user");
        eq(h.count("answer for the foreground user only"), 1, "other-user [PARTIAL] once");
        h.perms.clear();

        // ---- trust listeners ----
        L l1 = new L("t1"), l2 = new L("t2");
        eq(thrown(() -> t.registerTrustListener(l1)),
           "SecurityException: register trust listener: Neither user 10123 nor current process has android.permission.TRUST_LISTENER.",
           "registerTrustListener without TRUST_LISTENER: SecurityException (a normal app)");
        eq(thrown(() -> t.unregisterTrustListener(l1)),
           "SecurityException: register trust listener: Neither user 10123 nor current process has android.permission.TRUST_LISTENER.",
           "unregisterTrustListener without TRUST_LISTENER: SecurityException");
        eq(h.queue.size(), 0, "refused registration queues nothing");
        h.perms.add(TrustLogic.TRUST_LISTENER);
        h.calls.clear();
        t.registerTrustListener(l1);
        eq(h.listenerCalls().size(), 0, "listener callbacks never run inside the binder call (oneway)");
        h.drain();
        eq(h.listenerCalls(), List.of("t1.managed(false,0)", "t1.trust(false,false,0,0)"),
           "registration: updateTrustAll -> onTrustManagedChanged(false) then onTrustChanged(false,false,user,0)");
        h.calls.clear();
        t.registerTrustListener(new L("t1"));
        h.drain();
        eq(h.listenerCalls().size(), 0, "the same binder again: not added, no update");
        t.registerTrustListener(l2);
        h.drain();
        eq(h.listenerCalls(), List.of("t1.managed(false,0)", "t2.managed(false,0)", "t1.trust(false,false,0,0)", "t2.trust(false,false,0,0)"),
           "a new listener: every listener is updated, managed first");
        eq(t.trustListenerCount(), 2, "two listeners");
        t.unregisterTrustListener(new L("t1"));
        h.drain();
        eq(t.trustListenerCount(), 1, "unregister by binder");
        h.calls.clear();
        l2.dead = true;
        t.registerTrustListener(new L("t3"));
        h.drain();
        eq(t.trustListenerCount(), 1, "a dead listener (DeadObjectException) is dropped during dispatch");
        eq(h.listenerCalls(), List.of("t2.dead", "t3.managed(false,0)", "t3.trust(false,false,0,0)"),
           "the dead one is dropped at the first failed call and not called again; the live one is still told");
        h.perms.clear();

        // ---- keyguard reports: ACCESS_KEYGUARD_SECURE_STORAGE ----
        String rep = "SecurityException: reporting trust events: Neither user 10123 nor current process has android.permission.ACCESS_KEYGUARD_SECURE_STORAGE.";
        eq(thrown(() -> t.reportUnlockAttempt(true, 0)), rep, "reportUnlockAttempt: ACCESS_KEYGUARD_SECURE_STORAGE");
        eq(thrown(() -> t.reportUserRequestedUnlock(0, true)), rep, "reportUserRequestedUnlock: permission");
        eq(thrown(() -> t.reportUserMayRequestUnlock(0)), rep, "reportUserMayRequestUnlock: permission");
        eq(thrown(() -> t.reportUnlockLockout(1000, 0)), rep, "reportUnlockLockout: permission");
        eq(thrown(() -> t.reportEnabledTrustAgentsChanged(0)), rep, "reportEnabledTrustAgentsChanged: permission");
        eq(thrown(() -> t.reportKeyguardShowingChanged()), rep, "reportKeyguardShowingChanged: permission");
        eq(thrown(() -> t.setDeviceLockedForUser(0, false)), rep, "setDeviceLockedForUser: permission");
        eq(thrown(() -> t.unlockedByBiometricForUser(0)), rep, "unlockedByBiometricForUser: permission");
        eq(thrown(() -> t.clearAllBiometricRecognized(-1)), rep, "clearAllBiometricRecognized: permission");
        eq(t.isDeviceLocked(0, 0), true, "refused reports changed nothing");
        h.perms.add(TrustLogic.ACCESS_KEYGUARD_SECURE_STORAGE);
        t.reportUnlockAttempt(true, 0);
        t.reportKeyguardShowingChanged();
        t.setDeviceLockedForUser(0, false);
        eq(t.isDeviceLocked(0, 0), true, "no trust agents: reports do not unlock (setDeviceLockedForUser is for separate-challenge profiles)");
        eq(h.count("there are no Android trust agents"), 1, "no-agents [PARTIAL] once");
        h.calls.clear();
        t.reportEnabledTrustAgentsChanged(0);
        eq(h.listenerCalls().size(), 0, "trust listeners not called inside the binder call (posted)");
        h.drain();
        eq(h.listenerCalls(), List.of("t3.agents(0)"), "reportEnabledTrustAgentsChanged: dispatchOnEnabledTrustAgentsChanged to listeners");
        // biometric flag and device-locked listeners
        h.perms.clear();
        L d1 = new L("d1"), d2 = new L("d2");
        t.registerDeviceLockedStateListener(d1, 0);
        t.registerDeviceLockedStateListener(d2, 5);
        eq(t.deviceLockedListenerCount(), 1, "device-locked listener on a virtual device: ignored");
        t.registerDeviceLockedStateListener(new L("d1"), 0);
        eq(t.deviceLockedListenerCount(), 1, "the same binder again: replaced, not duplicated");
        eq(h.count("OH lock-screen changes"), 1, "locked-events [PARTIAL] once");
        h.perms.add(TrustLogic.ACCESS_KEYGUARD_SECURE_STORAGE);
        h.calls.clear();
        t.unlockedByBiometricForUser(0);
        eq(t.isDeviceLocked(0, 0), false, "unlockedByBiometricForUser: deviceLocked false (biometricAuthenticated)");
        eq(h.listenerCalls().size(), 0, "device-locked listener not called inside the binder call (oneway: posted)");
        h.drain();
        eq(h.listenerCalls(), List.of("d1.locked(false)"), "device-locked listener told about the change");
        h.calls.clear();
        t.unlockedByBiometricForUser(0);
        h.drain();
        eq(h.listenerCalls().size(), 0, "no change: no notification");
        t.clearAllBiometricRecognized(-1);
        eq(t.isDeviceLocked(0, 0), true, "clearAllBiometricRecognized: locked again");
        h.drain();
        eq(h.listenerCalls(), List.of("d1.locked(true)"), "told again");
        t.unregisterDeviceLockedStateListener(new L("d1"));
        eq(t.deviceLockedListenerCount(), 0, "unregister by binder");
        h.calls.clear();
        h.uid = 1010123;   // a listener of user 10 is not told about user 0
        t.registerDeviceLockedStateListener(new L("u10"), 0);
        h.uid = 10123;
        t.unlockedByBiometricForUser(0);
        h.drain();
        eq(h.listenerCalls().size(), 0, "device-locked listeners are per user (cookie = caller's user)");
        t.clearAllBiometricRecognized(-1);
        h.perms.clear();

        // ---- fixed answers ----
        eq(t.isActiveUnlockRunning(0), false, "isActiveUnlockRunning: no trust agents");
        eq(t.isTrustUsuallyManaged(0), false, "isTrustUsuallyManaged (after its generated check): never managed");
        eq(t.isInSignificantPlace(), false, "isInSignificantPlace (after its generated check): no provider bound");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

# AOSP 17 ITrustManager (core/java/android/app/trust/ITrustManager.aidl) and each adapter body.
AIDL = {
    'reportUnlockAttempt': r'mLogic\.reportUnlockAttempt\(successful, userId\)',
    'reportUserRequestedUnlock': r'mLogic\.reportUserRequestedUnlock\(userId, dismissKeyguard\)',
    'reportUserMayRequestUnlock': r'mLogic\.reportUserMayRequestUnlock\(userId\)',
    'reportUnlockLockout': r'mLogic\.reportUnlockLockout\(timeoutMs, userId\)',
    'reportEnabledTrustAgentsChanged': r'mLogic\.reportEnabledTrustAgentsChanged\(userId\)',
    'registerTrustListener': r'mLogic\.registerTrustListener\(trustListener\)',
    'unregisterTrustListener': r'mLogic\.unregisterTrustListener\(trustListener\)',
    'reportKeyguardShowingChanged': r'mLogic\.reportKeyguardShowingChanged\(\)',
    'setDeviceLockedForUser': r'mLogic\.setDeviceLockedForUser\(userId, locked\)',
    'isDeviceLocked': r'return mLogic\.isDeviceLocked\(userId, deviceId\)',
    'isDeviceSecure': r'return mLogic\.isDeviceSecure\(userId, deviceId\)',
    'isTrustUsuallyManaged': r'super\.isTrustUsuallyManaged_enforcePermission\(\);\s*return mLogic\.isTrustUsuallyManaged\(userId\);',
    'unlockedByBiometricForUser': r'mLogic\.unlockedByBiometricForUser\(userId\)',
    'clearAllBiometricRecognized': r'mLogic\.clearAllBiometricRecognized\(unlockedUser\)',
    'isActiveUnlockRunning': r'return mLogic\.isActiveUnlockRunning\(userId\)',
    'isInSignificantPlace': r'super\.isInSignificantPlace_enforcePermission\(\);\s*return mLogic\.isInSignificantPlace\(\);',
    'registerDeviceLockedStateListener': r'super\.registerDeviceLockedStateListener_enforcePermission\(\);\s*mLogic\.registerDeviceLockedStateListener\(listener, deviceId\);',
    'unregisterDeviceLockedStateListener': r'super\.unregisterDeviceLockedStateListener_enforcePermission\(\);\s*mLogic\.unregisterDeviceLockedStateListener\(listener\);',
}

STATIC = [
    (ADAPTER, 'adapter extends ITrustManager.Stub', r'extends ITrustManager\.Stub implements ITrustManager'),
    (ADAPTER, 'secure read is nativeIsSecureMode, locked read nativeIsScreenLocked',
     r'return secure \? nativeIsSecureMode\(\) : nativeIsScreenLocked\(\);'),
    (ADAPTER, 'missing native -> NO_NATIVE (unreadable), not an answer', r'catch \(UnsatisfiedLinkError e\) \{.*?return NO_NATIVE;'),
    (ADAPTER, 'host secure read', r'public int ohSecureMode\(\) \{\s*return readNative\(true\);'),
    (ADAPTER, 'host locked read', r'public int ohScreenLocked\(\) \{\s*return readNative\(false\);'),
    (ADAPTER, 'callbacks posted to the callback handler', r'public void post\(Runnable r\) \{\s*mCallbacks\.post\(r\);'),
    (ADAPTER, 'onTrustManagedChanged: DeadObjectException -> dropped',
     r'public boolean onTrustManagedChanged\(Object listener, boolean managed, int userId\) \{\s*try \{\s*\(\(ITrustListener\) listener\)\.onTrustManagedChanged\(managed, userId\);\s*return true;\s*\} catch \(DeadObjectException e\) \{\s*return false;'),
    (ADAPTER, 'onTrustChanged: DeadObjectException -> dropped',
     r'public boolean onTrustChanged\([^)]*\) \{\s*try \{\s*\(\(ITrustListener\) listener\)\.onTrustChanged\(enabled, newlyUnlocked, userId, flags,\s*Collections\.emptyList\(\)\);\s*return true;\s*\} catch \(DeadObjectException e\) \{\s*return false;'),
    (ADAPTER, 'onEnabledTrustAgentsChanged: DeadObjectException -> dropped',
     r'public boolean onEnabledTrustAgentsChanged\(Object listener, int userId\) \{\s*try \{\s*\(\(ITrustListener\) listener\)\.onEnabledTrustAgentsChanged\(userId\);\s*return true;\s*\} catch \(DeadObjectException e\) \{\s*return false;'),
    (ADAPTER, 'host uid is the process uid', r'public int processUid\(\) \{\s*return android\.os\.Process\.myUid\(\);'),
    (ADAPTER, 'state line at WARN (default log state)', r'public void logState\(String message\) \{\s*AdapterLog\.w\(TAG, message\);'),
    (ADAPTER, 'permission enforce path', r'ctx\.enforceCallingOrSelfPermission\(permission, message\);'),
    (ADAPTER, 'permission check path', r'ctx\.checkCallingOrSelfPermission\(permission\) == PackageManager\.PERMISSION_GRANTED'),
    (BUILD, 'TRUST in the stage roster', r'STAGE_MODULES=\([^)]*\bTRUST\b[^)]*\)'),
    (BUILD, 'TRUST compiles the screen-lock TU', r'TRUST\)\s*(#[^\n]*\n\s*)*SRCS\+=\("\$ADAPTER_ROOT/src/framework/app-bridge/trust/jni/oh_screenlock_client\.cpp"\)'),
    (SM, '"trust" route', r'case "trust":\s*return getAdapterBinder\("adapter\.trust\.TrustManagerAdapter"\);'),
]


# The JNI client compiled on the host against minimal stand-ins of the OH ipc / samgr headers, driven by a fake
# SystemAbilityManager and a fake ScreenLock SA whose OnRemoteRequest checks the interface token the way
# ScreenLockManagerStub does (screenlock_manager_stub.cpp:92-96: a wrong descriptor never reaches the handlers).
# OH 7.0.0.39: screenlock_manager_interface.h:31 DECLARE_INTERFACE_DESCRIPTOR(u"ohos.screenlock.ScreenLockManagerInterface");
# screenlock_server_ipc_interface_code.h:24-25 IS_SCREEN_LOCKED = 0, IS_SECURE_MODE = 1;
# system_ability_definition.h:249 SCREENLOCK_SERVICE_ID = 3704.
OH_SCREENLOCK_DESCRIPTOR = 'ohos.screenlock.ScreenLockManagerInterface'
OH_TREE_HEADER = 'base/theme/screenlock_mgr/interfaces/inner_api/include/screenlock_manager_interface.h'

JNI_STUBS = {
    'iremote_object.h': """#pragma once
#include <cstdint>
#include <memory>
#include <string>
namespace OHOS {
constexpr int ERR_NONE = 0;
template <class T> using sptr = std::shared_ptr<T>;
class MessageParcel;
class MessageOption;
class IRemoteObject {
public:
    virtual ~IRemoteObject() = default;
    virtual int SendRequest(uint32_t code, MessageParcel& data, MessageParcel& reply, MessageOption& option) = 0;
};
}
""",
    'message_parcel.h': """#pragma once
#include <string>
namespace OHOS {
class MessageParcel {
public:
    static inline bool failWriteToken = false;
    bool WriteInterfaceToken(std::u16string name) { if (failWriteToken) return false; token = name; hasToken = true; return true; }
    bool ReadBool(bool& v) { if (!hasBool) return false; v = boolValue; hasBool = false; return true; }
    void WriteBool(bool v) { boolValue = v; hasBool = true; }
    std::u16string token;
    bool hasToken = false, boolValue = false, hasBool = false;
};
}
""",
    'message_option.h': "#pragma once\nnamespace OHOS { class MessageOption {}; }\n",
    'system_ability_definition.h': "#pragma once\nnamespace OHOS { enum { SCREENLOCK_SERVICE_ID = 3704 }; }\n",
    'iservice_registry.h': """#pragma once
#include "iremote_object.h"
namespace OHOS {
class ISystemAbilityManager {
public:
    virtual ~ISystemAbilityManager() = default;
    virtual sptr<IRemoteObject> CheckSystemAbility(int32_t systemAbilityId) = 0;
};
class SystemAbilityManagerClient {
public:
    static SystemAbilityManagerClient& GetInstance() { static SystemAbilityManagerClient c; return c; }
    sptr<ISystemAbilityManager> GetSystemAbilityManager() { return samgr; }
    sptr<ISystemAbilityManager> samgr;
};
}
""",
    'oh_adapter_log.h': "#pragma once\n#define LOGD(...) ((void)0)\n#define LOGI(...) ((void)0)\n#define LOGW(...) ((void)0)\n#define LOGE(...) ((void)0)\n",
}

JNI_DRIVER = r"""
#include <jni.h>
#include <cstdio>
#include <vector>
#include "expected.h"
#include "iservice_registry.h"
#include "message_option.h"
#include "message_parcel.h"
extern "C" jint Java_adapter_trust_TrustManagerAdapter_nativeIsScreenLocked(JNIEnv*, jclass);
extern "C" jint Java_adapter_trust_TrustManagerAdapter_nativeIsSecureMode(JNIEnv*, jclass);
static int n = 0, fails = 0;
static void eq(long got, long want, const char* what) {
    n++;
    if (got != want) { fails++; std::printf("FAIL  jni: %s  got=%ld want=%ld\n", what, got, want); }
}
// The SA side: ScreenLockManagerStub::OnRemoteRequest checks the token, then OnIsScreenLocked / OnGetSecure write one bool.
struct FakeSa : OHOS::IRemoteObject {
    bool locked = true, secure = false, noBool = false;
    int sendFail = 0;
    std::vector<uint32_t> codes;
    int SendRequest(uint32_t code, OHOS::MessageParcel& data, OHOS::MessageParcel& reply, OHOS::MessageOption&) override {
        codes.push_back(code);
        if (sendFail) return sendFail;
        if (!data.hasToken || data.token != std::u16string(EXPECTED_DESCRIPTOR)) return 305;   // IPCObjectStub default
        if (noBool) return OHOS::ERR_NONE;
        if (code == 0) reply.WriteBool(locked);
        else if (code == 1) reply.WriteBool(secure);
        else return 305;
        return OHOS::ERR_NONE;
    }
};
struct FakeSamgr : OHOS::ISystemAbilityManager {
    OHOS::sptr<FakeSa> sa;
    int checks = 0, lastId = -1;
    OHOS::sptr<OHOS::IRemoteObject> CheckSystemAbility(int32_t id) override {
        checks++; lastId = id;
        return id == 3704 ? sa : nullptr;
    }
};
static jint locked() { return Java_adapter_trust_TrustManagerAdapter_nativeIsScreenLocked(nullptr, nullptr); }
static jint secure() { return Java_adapter_trust_TrustManagerAdapter_nativeIsSecureMode(nullptr, nullptr); }
int main() {
    auto& client = OHOS::SystemAbilityManagerClient::GetInstance();
    eq(locked(), -1, "no SystemAbilityManager -> kNoSamgr (-1), not an answer");
    auto samgr = std::make_shared<FakeSamgr>();
    client.samgr = samgr;
    eq(locked(), -2, "SA 3704 not available -> kNoService (-2)");
    eq(samgr->lastId, 3704, "looked up SCREENLOCK_SERVICE_ID 3704");
    auto sa = std::make_shared<FakeSa>();
    samgr->sa = sa;
    int before = samgr->checks;
    eq(locked(), 1, "IS_SCREEN_LOCKED answered true (token = OH's ScreenLockManagerInterface descriptor)");
    eq(sa->codes.empty() ? -1 : sa->codes.back(), 0, "isScreenLocked sends code 0 (IS_SCREEN_LOCKED)");
    eq(secure(), 0, "IS_SECURE_MODE answered false");
    eq(sa->codes.empty() ? -1 : sa->codes.back(), 1, "isSecureMode sends code 1 (IS_SECURE_MODE)");
    sa->locked = false; sa->secure = true;
    eq(locked(), 0, "IS_SCREEN_LOCKED answered false");
    eq(secure(), 1, "IS_SECURE_MODE answered true");
    eq(samgr->checks - before, 1, "the remote is looked up once and cached while it works");
    sa->sendFail = 29189;   // the SA died
    eq(locked(), -4, "failed request -> kSendFailed (-4), not false");
    sa->sendFail = 0;
    before = samgr->checks;
    eq(locked(), 0, "next call answers again");
    eq(samgr->checks - before, 1, "after a failed request the cached remote is dropped and looked up again");
    sa->noBool = true;
    eq(secure(), -5, "reply without a bool -> kReadFailed (-5)");
    sa->noBool = false;
    OHOS::MessageParcel::failWriteToken = true;
    eq(secure(), -3, "interface token not written -> kWriteFailed (-3)");
    OHOS::MessageParcel::failWriteToken = false;
    eq(secure(), 1, "and answers again");
    std::printf("passed=%d failed=%d\n", n - fails, fails);
    return fails == 0 ? 0 : 1;
}
"""


def oh_descriptor_check(say=True):
    """The pinned descriptor against the OH tree's own header.  OH_ROOT set: that tree must have the header (FAIL
    otherwise).  Not set: the default tree if present, else SKIP said loudly -- the pin is then unverified."""
    if os.environ.get('OH_ROOT'):
        h = Path(os.environ['OH_ROOT']) / OH_TREE_HEADER
        if not h.exists():
            return ['FAIL jni: OH_ROOT=%s has no %s' % (os.environ['OH_ROOT'], OH_TREE_HEADER)]
    else:
        h = Path.home() / 'oh' / OH_TREE_HEADER
        if not h.exists():
            if say: print('SKIP  jni: no OH tree (set OH_ROOT): the pinned descriptor %s is NOT checked against OH' % OH_SCREENLOCK_DESCRIPTOR)
            return []
    m = re.search(r'DECLARE_INTERFACE_DESCRIPTOR\(u"([^"]+)"\)', h.read_text())
    if not m or m.group(1) != OH_SCREENLOCK_DESCRIPTOR:
        return ['FAIL jni: OH tree %s declares %s, test pins %s' % (h, m and m.group(1), OH_SCREENLOCK_DESCRIPTOR)]
    if say: print('OK    jni: pinned descriptor matches %s' % h)
    return []


def descriptor_check_selftest():
    """oh_descriptor_check itself: OH_ROOT without the header fails, a tree declaring another descriptor fails."""
    out, saved = [], os.environ.get('OH_ROOT')
    try:
        with tempfile.TemporaryDirectory() as td:
            os.environ['OH_ROOT'] = td
            if not oh_descriptor_check(say=False):
                out.append('FAIL descriptor check: OH_ROOT set without the header passed')
            h = Path(td) / OH_TREE_HEADER
            h.parent.mkdir(parents=True)
            h.write_text('    DECLARE_INTERFACE_DESCRIPTOR(u"ohos.screenlock.ScreenLockManager");\n')
            if not oh_descriptor_check(say=False):
                out.append('FAIL descriptor check: a tree declaring another descriptor passed')
            h.write_text('    DECLARE_INTERFACE_DESCRIPTOR(u"%s");\n' % OH_SCREENLOCK_DESCRIPTOR)
            if oh_descriptor_check(say=False):
                out.append('FAIL descriptor check: the matching tree failed')
    finally:
        if saved is None:
            os.environ.pop('OH_ROOT', None)
        else:
            os.environ['OH_ROOT'] = saved
    return out


def jni_part(root, td):
    cxx = shutil.which('g++') or shutil.which('clang++')
    if not cxx:
        return ['FAIL jni: no C++ compiler (g++ / clang++) to build the screen-lock client harness'], 0
    jh = jdk_bin().parent / 'include'
    plat = 'darwin' if sys.platform == 'darwin' else 'linux'
    d = td / 'jni'
    d.mkdir()
    for name, text in JNI_STUBS.items():
        (d / name).write_text(text)
    (d / 'expected.h').write_text('#pragma once\n#define EXPECTED_DESCRIPTOR u"%s"\n' % OH_SCREENLOCK_DESCRIPTOR)
    (d / 'driver.cpp').write_text(JNI_DRIVER)
    r = subprocess.run([cxx, '-std=c++17', '-w', '-I', str(d), '-I', str(jh), '-I', str(jh / plat),
                        str(root / JNI), str(d / 'driver.cpp'), '-o', str(d / 'jni_test')], capture_output=True, text=True)
    if r.returncode:
        return ['FAIL jni: compile\n' + r.stderr[-2000:]], 0
    r = subprocess.run([str(d / 'jni_test')], capture_output=True, text=True, timeout=60)
    fails = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    if r.returncode and not m:
        fails.append('FAIL jni: rc=%d %s' % (r.returncode, r.stderr[-400:]))
    return fails, (int(m.group(1)) if m else 0)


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
    for f, what, pat in STATIC:
        if not re.search(pat, (root / f).read_text(), re.S):
            out.append('FAIL static %s: %s' % (Path(f).name, what))
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for pkg in ('trust', 'core'):
            (td / 'adapter' / pkg).mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/trust/TrustLogic.java')
        shutil.copy(root / IU, td / 'adapter/core/IncomingUser.java')
        (td / 'adapter/trust/TrustHostTest.java').write_text(TEST)
        srcs = [str(td / x) for x in ('adapter/trust/TrustLogic.java', 'adapter/core/IncomingUser.java',
                                       'adapter/trust/TrustHostTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.trust.TrustHostTest'],
                           capture_output=True, text=True, timeout=120)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        jf, jp = jni_part(root, td)
        return fails + jf + oh_descriptor_check() + descriptor_check_selftest(), (int(m.group(1)) if m else 0) + jp


MUTATIONS = [
    ('virtual device not insecure (locked)', LOGIC, '        if (deviceId != DEVICE_ID_DEFAULT) {\n            return false;   // Virtual devices are considered insecure.\n        }\n        userId = ownUser',
     '        userId = ownUser'),
    ('locked ignores secure', LOGIC, '            return false;   // not secure: never locked\n', ''),
    ('locked ignores the lock screen', LOGIC, '        final boolean locked = showing == 1 && !biometric;', '        final boolean locked = !biometric;'),
    ('biometric flag ignored', LOGIC, '        final boolean locked = showing == 1 && !biometric;', '        final boolean locked = showing == 1;'),
    ('unreadable secure read as secure', LOGIC, '        if (secure < 0) {\n            unreadable("isDeviceSecure", secure);\n            return false;',
     '        if (secure < 0) {\n            unreadable("isDeviceSecure", secure);\n            return true;'),
    ('unreadable lock screen read as locked', LOGIC, '        if (showing < 0) {\n            unreadable("isDeviceLocked", showing);\n            return null;',
     '        if (showing < 0) {\n            unreadable("isDeviceLocked", showing);\n            return true;'),
    ('unreadable not reported', LOGIC, '        partialOnce("unreadable",', '        if (false) partialOnce("unreadable",'),
    ('other user answered as own', LOGIC, '        if (target == host.userId()) return target;', '        if (true) return target;'),
    ('handleFull accepts INTERACT_ACROSS_USERS', IU, '                    perm -> INTERACT_ACROSS_USERS_FULL.equals(perm) && p.has(perm), name);', '                    p, name);'),
    ('handleFull message keeps the non-full alternative', IU, '            throw new SecurityException(m != null && m.endsWith(alt) ? m.substring(0, m.length() - alt.length()) : m);',
     '            throw new SecurityException(m);'),
    ('register without TRUST_LISTENER', LOGIC, '        host.enforcePermission(TRUST_LISTENER, "register trust listener");\n        final Object binder = host.listenerBinder(listener);\n        host.post(() -> {\n            // addListener',
     '        final Object binder = host.listenerBinder(listener);\n        host.post(() -> {\n            // addListener'),
    ('listener deduped by wrapper, not binder', LOGIC, '                if (host.listenerBinder(l) == binder) return;', '                if (l == listener) return;'),
    ('no updateTrustAll on register', LOGIC, '            mTrustListeners.add(listener);\n            // notifyListenerIsActiveUnlockRunningInitialState: no user ever had active unlock\n            // running (mLastActiveUnlockRunningState stays empty without agents) -> nothing.\n            updateTrustAll();',
     '            mTrustListeners.add(listener);'),
    ('trust changed before managed', LOGIC, '            if (!host.onTrustManagedChanged(mTrustListeners.get(i), false, userId)) {', '            if (!host.onTrustChanged(mTrustListeners.get(i), false, false, userId, 0)) {'),
    ('dead listener kept', LOGIC, '            if (!host.onTrustManagedChanged(mTrustListeners.get(i), false, userId)) {\n                mTrustListeners.remove(i--);',
     '            if (!host.onTrustManagedChanged(mTrustListeners.get(i), false, userId)) {\n                ;'),
    ('callbacks inline (not posted)', LOGIC, '        final Object binder = host.listenerBinder(listener);\n        host.post(() -> {\n            // addListener',
     '        final Object binder = host.listenerBinder(listener);\n        ((Runnable) () -> {\n            // addListener'),
    ('reports without ACCESS_KEYGUARD_SECURE_STORAGE', LOGIC, '        host.enforcePermission(ACCESS_KEYGUARD_SECURE_STORAGE, "reporting trust events");', ''),
    ('enabled-agents change not dispatched', LOGIC, '                if (!host.onEnabledTrustAgentsChanged(mTrustListeners.get(i), userId)) {', '                if (false) {'),
    ('biometric unlock not recorded', LOGIC, '        changeBiometric(() -> mUnlockedByBiometric.add(userId));', '        changeBiometric(() -> { });'),
    ('device-locked listeners not told', LOGIC, '            notifyDeviceLockedListeners(userId, after);', ''),
    ('device-locked listeners not per user', LOGIC, '                if (mLockedListenerUsers.get(i) == userId) targets.add(mLockedListeners.get(i));', '                targets.add(mLockedListeners.get(i));'),
    ('virtual-device locked listener registered', LOGIC, '        if (deviceId != DEVICE_ID_DEFAULT) {\n            return;   // Virtual devices are considered insecure.', '        if (false) {\n            return;'),
    ('active unlock claimed', LOGIC, '    public boolean isActiveUnlockRunning(int userId) {\n        return false;', '    public boolean isActiveUnlockRunning(int userId) {\n        return true;'),
    ('adapter: isTrustUsuallyManaged skips its permission', ADAPTER, '        super.isTrustUsuallyManaged_enforcePermission();\n', ''),
    ('adapter: secure / locked swapped', ADAPTER, 'return secure ? nativeIsSecureMode() : nativeIsScreenLocked();', 'return secure ? nativeIsScreenLocked() : nativeIsSecureMode();'),
    ('adapter: missing native read as unlocked', ADAPTER, '            return NO_NATIVE;', '            return 0;'),
    ('jni: wrong interface code', JNI, 'constexpr uint32_t kIsSecureMode = 1;', 'constexpr uint32_t kIsSecureMode = 6;'),
    ('jni: failed request read as false', JNI, '        DropRemote();   // the SA may have restarted: look it up again next time\n        return kSendFailed;',
     '        DropRemote();   // the SA may have restarted: look it up again next time\n        return 0;'),
    ('build: TRUST not in the roster', BUILD, 'CAMERA GRALLOC TRUST)', 'CAMERA GRALLOC)'),
    ('route dropped', SM, '            case "trust":\n', ''),
    ('state change not logged', LOGIC, "            if (before != null && before == answer) return;", "            if (before != null) return;"),
    ('state repeats logged', LOGIC, "            if (before != null && before == answer) return;", "            if (false) return;"),
    ('state changes not capped', LOGIC, "                if (stateChangeLines > STATE_CHANGE_LINES) return;\n", ""),
    ('T6 device-locked listeners called inline', LOGIC, "        host.post(() -> {\n            for (Object l : targets) host.onDeviceLockedStateChanged(l, locked);\n        });", "        for (Object l : targets) host.onDeviceLockedStateChanged(l, locked);"),
    ('T10 jni descriptor typo', JNI, 'const std::u16string kDescriptor = u"ohos.screenlock.ScreenLockManagerInterface";', 'const std::u16string kDescriptor = u"ohos.screenlock.ScreenLockManager";'),
    ('T13 jni cached remote never dropped', JNI, "        DropRemote();   // the SA may have restarted: look it up again next time\n", ""),
    ('T16 adapter keeps a dead listener (managed)', ADAPTER, "            ((ITrustListener) listener).onTrustManagedChanged(managed, userId);\n                return true;\n            } catch (DeadObjectException e) {\n                return false;", "            ((ITrustListener) listener).onTrustManagedChanged(managed, userId);\n                return true;\n            } catch (DeadObjectException e) {\n                return true;"),
    ('adapter keeps a dead listener (agents)', ADAPTER, "            ((ITrustListener) listener).onEnabledTrustAgentsChanged(userId);\n                return true;\n            } catch (DeadObjectException e) {\n                return false;", "            ((ITrustListener) listener).onEnabledTrustAgentsChanged(userId);\n                return true;\n            } catch (DeadObjectException e) {\n                return true;"),
    ('jni: remote not cached', JNI, "    out = gRemote;\n    return 0;", "    out = gRemote;\n    gRemote = nullptr;\n    return 0;"),
    ('jni: reply without bool read as false', JNI, "        return kReadFailed;", "        return 0;"),
    ('jni: wrong SA id', JNI, "CheckSystemAbility(OHOS::SCREENLOCK_SERVICE_ID)", "CheckSystemAbility(OHOS::SCREENLOCK_SERVICE_ID + 1)"),
    ('jni: codes swapped', JNI, "    return QueryBool(kIsScreenLocked);", "    return QueryBool(kIsSecureMode);"),
    ('jni: token write failure ignored', JNI, "        return kWriteFailed;", "        (void)0;"),
    ('state line never logged', LOGIC, '            host.logState("[STATE] trust S5 - " + what + " = " + answer', '            if (false) host.logState("[STATE] trust S5 - " + what + " = " + answer'),
    ('state line: OH user wrong range', LOGIC, "    static final int OH_BASE_USER_RANGE = 200000;", "    static final int OH_BASE_USER_RANGE = 100000;"),
    ('state line at INFO (silent by default)', ADAPTER, "            AdapterLog.w(TAG, message);   // WARN: visible in the default log state (board check 3)", "            AdapterLog.i(TAG, message);"),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_trust_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + len(STATIC)
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL static')))
    print('passed=%d failed=%d' % (passed + audit_checks - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, JNI, BUILD, SM, IU):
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
    print('host_trust_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
