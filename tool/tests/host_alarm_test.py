#!/usr/bin/env python3
"""Host test of the alarm service (adapter.alarm.AlarmLogic), S5.

AlarmLogic has no Android types: its platform side is the Host interface, replaced here by a fake with a virtual
clock (elapsed + an RTC offset the test can jump), a virtual timer and delayed-task queue that the test advances,
a uid / package table, targetSdk, manifest-requested and granted permissions, the SCHEDULE_EXACT_ALARM app-op mode,
the deviceidle allowlists, and recorders for PendingIntent.send (with EXTRA_ALARM_COUNT), IAlarmListener.doAlarm,
cancel watching, ACTION_NEXT_ALARM_CLOCK_CHANGED and the log.  PendingIntents are fakes whose equals() is identity of
their target (PendingIntent.equals compares mTarget), listeners are fakes with a binder (a new AlarmManager
ListenerWrapper for the same OnAlarmListener reuses the binder).

The checks are AOSP 17 AlarmManagerService semantics for an app caller (frameworks/base android-17.0.0_r1,
apex/jobscheduler/service/.../alarm/AlarmManagerService.java, Alarm.java, LazyAlarmStore.java): time-driven delivery
(MIN_FUTURITY, the maxTriggerTime window, explicit windows and the S minimum-window rule, the 1-day cap), RTC vs
ELAPSED clocks and re-evaluation after a wall-clock jump, set replacing the same PendingIntent / listener, remove and
cancel exact matching (PendingIntent.equals / listener binder), removeAll, repeating (MIN_INTERVAL clamp, catch-up
count, next recurrence), wakeup / standalone batching, the exact-alarm permission rules (targetSdk gates,
USE_EXACT_ALARM, SCHEDULE_EXACT_ALARM requested + granted / app-op, allowlist exemption, SecurityException text),
canScheduleExactAlarms / hasScheduleExactAlarm, alarm clocks (getNextAlarmClock, getNextWakeFromIdleTime, the
change broadcast), listener completion and timeout, cancelled PendingIntents, MAX_ALARMS_PER_UID, the reserved
system-only calls, and the rate-limited [PARTIAL].

Source audit of AlarmManagerAdapter / OHServiceManager (they need the real framework, so the jar build compiles
them): every AOSP 17 IAlarmManager method is overridden and goes through the logic; the @EnforcePermission helpers run
first; delivery uses the AOSP fill-in intent; the timer is sliced; the "alarm" route.

--selftest-mutations applies MUTATIONS one at a time to a copy of the sources; each must make this test fail.
JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: python3 tool/tests/host_alarm_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOGIC = 'src/framework/app-bridge/alarm/java/AlarmLogic.java'
ADAPTER = 'src/framework/app-bridge/alarm/java/AlarmManagerAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
IU = 'src/framework/app-bridge/core/java/IncomingUser.java'


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_alarm_test.py')   # a JDK that runs here, else SKIP (T121)


TEST = r'''
package adapter.alarm;

import java.util.*;

public class AlarmHostTest {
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

    /** PendingIntent.equals compares the IIntentSender target. */
    static final class PI {
        final Object target; final String creator; final int creatorUid;
        PI(Object target) { this(target, "com.example.app", 10123); }
        PI(Object target, String creator, int creatorUid) { this.target = target; this.creator = creator; this.creatorUid = creatorUid; }
        @Override public boolean equals(Object o) { return o instanceof PI && ((PI) o).target == target; }
        @Override public int hashCode() { return System.identityHashCode(target); }
        @Override public String toString() { return "PI(" + target + ")"; }
    }
    /** An AlarmManager ListenerWrapper: the binder is the identity. */
    static final class L {
        final Object binder; L(Object binder) { this.binder = binder; }
        @Override public String toString() { return "L(" + binder + ")"; }
    }
    static final class Clock {
        final long trigger; Clock(long t) { trigger = t; }
        @Override public boolean equals(Object o) { return o instanceof Clock && ((Clock) o).trigger == trigger; }
        @Override public int hashCode() { return Long.hashCode(trigger); }
        @Override public String toString() { return "Clock(" + trigger + ")"; }
    }

    static class Fake implements AlarmLogic.Host {
        long elapsed = 1_000_000, rtcOffset = 1_700_000_000_000L;
        int uid = 10123, user = 0, target = 34, opMode = 3;
        String own = "com.example.app";
        Set<String> requested = new HashSet<>(), granted = new HashSet<>();
        int[] allow = {}, userAllow = {};
        long timer = Long.MAX_VALUE;
        List<long[]> taskTimes = new ArrayList<>(); List<Runnable> tasks = new ArrayList<>();
        List<String> sent = new ArrayList<>(), log = new ArrayList<>(), partial = new ArrayList<>();
        Set<Object> cancelledPis = new HashSet<>(), watched = new HashSet<>();
        List<Object> deliveredListeners = new ArrayList<>();
        int clockChanges = 0;
        boolean listenerThrows = false;
        boolean completeInline = false;     // the listener's executor is direct: alarmComplete inside doAlarm
        boolean pkgUidAnyUser = false;      // the package's uid comes back in user 0 whatever user is asked
        AlarmLogic logic;
        public long elapsedRealtime() { return elapsed; }
        public long currentTimeMillis() { return elapsed + rtcOffset; }
        public int callingUid() { return uid; }
        public int userId() { return user; }
        public int packageUidAsUser(String p, int u) {
            if (u != 0 && !pkgUidAnyUser) return -1;
            if (own.equals(p)) return 10123;
            if ("com.other".equals(p)) return 10200;
            return -1;
        }
        public int targetSdkVersion() { return target; }
        public boolean requestsPermission(String p) { return requested.contains(p); }
        public boolean hasPermission(String p) { return granted.contains(p); }
        public void enforcePermission(String p, String m) {
            if (!granted.contains(p)) throw new SecurityException(m + ": Neither user " + uid + " nor current process has " + p + ".");
        }
        public int scheduleExactAlarmOpMode() { return opMode; }
        public int[] powerSaveAllowlistAppIds() { return allow; }
        public int[] powerSaveUserAllowlistAppIds() { return userAllow; }
        public void setTimer(long w) { timer = w; }
        public Object postDelayed(Runnable r, long d) { taskTimes.add(new long[] {elapsed + d}); tasks.add(r); return r; }
        public void cancel(Object t) { int i = tasks.indexOf(t); if (i >= 0) { tasks.remove(i); taskTimes.remove(i); } }
        public Object listenerBinder(Object l) { return ((L) l).binder; }
        public String creatorPackage(Object op) { return ((PI) op).creator; }
        public int creatorUid(Object op) { return ((PI) op).creatorUid; }
        public void watchCancel(Object op) { watched.add(op); }
        public void unwatchCancel(Object op) { watched.remove(op); }
        public long alarmClockTriggerTime(Object c) { return ((Clock) c).trigger; }
        public boolean sendOperation(Object op, int count) {
            if (cancelledPis.contains(op)) return false;
            sent.add(((PI) op).target + "@" + elapsed + "#" + count);
            return true;
        }
        public boolean deliverListener(Object l) {
            if (listenerThrows) return false;
            deliveredListeners.add(((L) l).binder);
            sent.add("L:" + ((L) l).binder + "@" + elapsed);
            if (completeInline) logic.alarmComplete(((L) l).binder);
            return true;
        }
        public void nextAlarmClockChanged() { clockChanges++; }
        public void log(String m) { log.add(m); }
        public void logPartial(String m) { partial.add(m); }
        int count(List<String> l, String s) { int c = 0; for (String x : l) if (x.contains(s)) c++; return c; }
        /** Advance the virtual elapsed clock to t, running the timer and delayed tasks in time order. */
        void advanceTo(long t) {
            while (true) {
                long next = timer; int ti = -1;
                for (int i = 0; i < taskTimes.size(); i++) if (taskTimes.get(i)[0] < next) { next = taskTimes.get(i)[0]; ti = i; }
                if (next > t) break;
                elapsed = Math.max(elapsed, next);
                if (ti >= 0) { Runnable r = tasks.remove(ti); taskTimes.remove(ti); r.run(); }
                else { timer = Long.MAX_VALUE; logic.onTimer(); }
            }
            elapsed = t;
        }
        void advance(long d) { advanceTo(elapsed + d); }
    }

    static final int RTC_WAKEUP = 0, RTC = 1, EW = 2, E = 3;

    public static void main(String[] a) throws Exception {
        Fake h = new Fake();
        AlarmLogic l = new AlarmLogic(h);
        h.logic = l;
        String P = h.own;
        long t0 = h.elapsed;

        // ---- AlarmManager.set(ELAPSED_REALTIME, ...) inexact (WINDOW_HEURISTIC) ----
        PI p1 = new PI("p1");
        l.set(P, E, t0 + 60_000, -1, 0, 0, p1, null, null, false, null);
        eq(l.size(), 1, "set: one alarm held");
        eq(h.timer, t0 + 60_000 + 45_000, "inexact: timer at the end of the maxTriggerTime window (trigger + 75% futurity)");
        check(h.watched.contains(p1), "set: the PendingIntent is watched for cancel");
        h.advanceTo(t0 + 104_999);
        eq(h.sent.size(), 0, "inexact: nothing before the window end");
        h.advanceTo(t0 + 105_000);
        eq(h.sent, List.of("p1@" + (t0 + 105_000) + "#1"), "inexact: delivered once at the window end, EXTRA_ALARM_COUNT=1");
        eq(l.size() + "/" + h.timer, "0/" + Long.MAX_VALUE, "delivered one-shot gone, timer cleared");
        check(!h.watched.contains(p1), "delivered one-shot: cancel watch dropped");
        eq(h.count(h.partial, "alarm will not fire after the process dies"), 1, "[PARTIAL] process-bound reported on the first set");

        // ---- the window heuristic caps a non-repeating window at one hour ----
        h.sent.clear();
        long t1 = h.elapsed;
        l.set(P, E, t1 + 10 * 3_600_000L, -1, 0, 0, new PI("far"), null, null, false, null);
        eq(h.timer, t1 + 10 * 3_600_000L + 3_600_000L, "maxTriggerTime: a non-repeating window is capped at 1 hour");
        l.removeAll(P);
        eq(l.size(), 0, "removeAll: own alarms removed");

        // ---- MIN_FUTURITY and trigger < 0 ----
        long t2 = h.elapsed;
        l.set(P, E, -5, -1, 0, 0, new PI("past"), null, null, false, null);
        eq(h.timer, t2 + 5_000, "a trigger in the past (and < 0) fires no sooner than MIN_FUTURITY (5 s); short futurity is not fuzzed");
        check(h.count(h.log, "Invalid alarm trigger time! -5") == 1, "negative trigger logged");
        h.advance(5_000);
        eq(h.sent.size(), 1, "MIN_FUTURITY alarm delivered after 5 s");
        h.sent.clear();

        // ---- exact alarms and the permission rules (targetSdk 34) ----
        long t3 = h.elapsed;
        String denied = "SecurityException: Caller com.example.app needs to hold android.permission.SCHEDULE_EXACT_ALARM or "
                + "android.permission.USE_EXACT_ALARM to set exact alarms.";
        eq(thrown(() -> l.set(P, EW, t3 + 30_000, 0, 0, 0, new PI("x"), null, null, false, null)), denied,
           "setExact without SCHEDULE_EXACT_ALARM / USE_EXACT_ALARM (targetSdk 34): SecurityException");
        eq(l.size(), 0, "refused exact alarm not held");
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "false", "canScheduleExactAlarms: false without either permission");
        h.granted.add(AlarmLogic.USE_EXACT_ALARM);
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "true", "canScheduleExactAlarms: USE_EXACT_ALARM (targetSdk >= T)");
        PI ex = new PI("ex");
        l.set(P, EW, t3 + 30_000, 0, 0, 0, ex, null, null, false, null);
        eq(h.timer, t3 + 30_000, "exact: timer at the trigger time");
        h.advance(30_000);
        eq(h.sent, List.of("ex@" + (t3 + 30_000) + "#1"), "exact: delivered at the trigger time");
        h.sent.clear();
        h.target = 32;
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "false", "targetSdk 32: USE_EXACT_ALARM is not enabled (ENABLE_USE_EXACT_ALARM is T)");
        h.requested.add(AlarmLogic.SCHEDULE_EXACT_ALARM);
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "true", "targetSdk 32: SCHEDULE_EXACT_ALARM requested, app-op MODE_DEFAULT -> allowed");
        h.opMode = 1;
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "false", "targetSdk 32: app-op MODE_IGNORED -> not allowed");
        h.opMode = 0;
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "true", "targetSdk 32: app-op MODE_ALLOWED -> allowed");
        h.target = 34;
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "true", "targetSdk 34: USE_EXACT_ALARM still granted");
        h.granted.clear();
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "false", "targetSdk 34: SCHEDULE_EXACT_ALARM requested but not granted (denied by default)");
        eq(Boolean.toString(l.hasScheduleExactAlarm(P, 0)), "false", "hasScheduleExactAlarm: requested, not granted");
        h.granted.add(AlarmLogic.SCHEDULE_EXACT_ALARM);
        eq(Boolean.toString(l.hasScheduleExactAlarm(P, 0)), "true", "hasScheduleExactAlarm: requested and granted");
        h.requested.clear();
        eq(Boolean.toString(l.hasScheduleExactAlarm(P, 0)), "false", "hasScheduleExactAlarm: granted but not requested (not a candidate)");
        h.granted.clear();
        h.allow = new int[] {10123};
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "true", "power-save allowlisted app: exempt from the exact-alarm permission");
        eq(Boolean.toString(l.hasScheduleExactAlarm(P, 0)), "false", "hasScheduleExactAlarm ignores the allowlist");
        l.set(P, E, h.elapsed + 30_000, 0, 0, 0, new PI("allow"), null, null, false, null);
        eq(l.size(), 1, "allowlisted: exact alarm accepted without the permission");
        l.removeAll(P);
        h.allow = new int[] {};
        h.target = 30;
        eq(Boolean.toString(l.canScheduleExactAlarms(P)), "true", "targetSdk 30: REQUIRE_EXACT_ALARM_PERMISSION not enabled -> true");
        l.set(P, E, h.elapsed + 30_000, 0, 0, 0, new PI("old"), null, null, false, null);
        eq(l.size(), 1, "targetSdk 30: exact alarm without permission accepted");
        l.removeAll(P);
        h.target = 34;
        eq(Boolean.toString(l.hasScheduleExactAlarm(P, 0)), "false", "targetSdk 34, nothing requested: hasScheduleExactAlarm false");
        eq(thrown(() -> l.canScheduleExactAlarms("com.other")), "SecurityException: Uid 10123 cannot query canScheduleExactAlarms for package com.other",
           "canScheduleExactAlarms for another package: SecurityException");
        eq(thrown(() -> l.hasScheduleExactAlarm("com.other", 0)), "SecurityException: Uid 10123 cannot query hasScheduleExactAlarm for package com.other",
           "hasScheduleExactAlarm for another package: SecurityException");
        eq(thrown(() -> l.hasScheduleExactAlarm("not.installed", 0)), "SecurityException: Uid 10123 cannot query hasScheduleExactAlarm for package not.installed",
           "hasScheduleExactAlarm for an unknown package: SecurityException (uid -1)");
        eq(thrown(() -> l.hasScheduleExactAlarm(P, 10)),
           "SecurityException: hasScheduleExactAlarm: Neither user 10123 nor current process has android.permission.INTERACT_ACROSS_USERS_FULL.",
           "hasScheduleExactAlarm for another user: INTERACT_ACROSS_USERS_FULL first");
        // allow-while-idle inexact needs no permission; a listener exact alarm needs none either
        l.set(P, E, h.elapsed + 30_000, -1, 0, AlarmLogic.FLAG_ALLOW_WHILE_IDLE, new PI("awi"), null, null, false, null);
        eq(l.size(), 1, "setAndAllowWhileIdle (inexact): no exact-alarm permission needed");
        l.removeAll(P);

        // ---- listener alarms: doAlarm, completion, timeout ----
        L l1 = new L("b1");
        long t4 = h.elapsed;
        l.set(P, E, t4 + 20_000, 0, 0, 0, null, l1, "tag", false, null);
        eq(l.size(), 1, "exact listener alarm without permission accepted (needsPermission false for listeners)");
        h.advance(20_000);
        eq(h.deliveredListeners, List.of("b1"), "listener: doAlarm at the trigger time");
        eq(l.inFlightCount(), 1, "listener delivered: in flight until alarmComplete");
        l.alarmComplete("b1");
        eq(l.inFlightCount() + "/" + h.tasks.size(), "0/0", "alarmComplete: in-flight cleared, timeout cancelled");
        l.set(P, E, h.elapsed + 20_000, 0, 0, 0, null, new L("b2"), "tag", false, null);
        h.advance(20_000);
        eq(l.inFlightCount(), 1, "second listener in flight");
        h.advance(4_999);
        eq(l.inFlightCount(), 1, "not timed out before LISTENER_TIMEOUT (5 s)");
        h.advance(1);
        eq(l.inFlightCount(), 0, "LISTENER_TIMEOUT: dropped from in flight");
        check(h.count(h.log, "timed out in delivery") == 1, "listener timeout logged");
        l.alarmComplete("b2");
        eq(l.inFlightCount(), 0, "late alarmComplete ignored");
        h.listenerThrows = true;
        l.set(P, E, h.elapsed + 20_000, 0, 0, 0, null, new L("b3"), "tag", false, null);
        h.advance(20_000);
        eq(l.inFlightCount() + "/" + h.tasks.size(), "0/0", "undeliverable listener: nothing in flight, no timeout");
        h.listenerThrows = false;
        // a direct executor: alarmComplete runs inside doAlarm
        h.completeInline = true;
        int timedOutBefore = h.count(h.log, "timed out in delivery"), spuriousBefore = h.count(h.log, "Spurious timeout");
        l.set(P, E, h.elapsed + 20_000, 0, 0, 0, null, new L("b4"), "tag", false, null);
        h.advance(20_000);
        eq(l.inFlightCount() + "/" + h.tasks.size(), "0/0", "listener completing inside doAlarm (direct executor): not left in flight, timeout cancelled");
        h.advance(10_000);
        eq(h.count(h.log, "timed out in delivery") - timedOutBefore, 0, "... and no timeout log later");
        eq(h.count(h.log, "Spurious timeout") - spuriousBefore, 0, "... nor a spurious one");
        h.completeInline = false;
        h.sent.clear();
        eq(thrown(() -> l.set(P, E, h.elapsed + 20_000, -1, 120_000, 0, null, new L("rep"), "t", false, null)),
           "IllegalArgumentException: Repeating alarms cannot use AlarmReceivers", "a repeating listener alarm: IllegalArgumentException");

        // ---- set replaces; remove / cancel exact matching ----
        Object target = new Object();
        PI a1 = new PI(target), a1copy = new PI(target), other = new PI(new Object());
        long t5 = h.elapsed;
        l.set(P, E, t5 + 100_000, -1, 0, 0, a1, null, null, false, null);
        l.set(P, E, t5 + 200_000, -1, 0, 0, a1copy, null, null, false, null);
        eq(l.size(), 1, "set with an equal PendingIntent replaces the alarm");
        eq(h.timer, t5 + 200_000 + 150_000, "the replacement's time stands");
        check(h.watched.contains(a1copy), "replacement still watched for cancel");
        l.set(P, E, t5 + 100_000, -1, 0, 0, other, null, null, false, null);
        eq(l.size(), 2, "a different PendingIntent is a second alarm");
        l.remove(new PI(new Object()), null);
        eq(l.size(), 2, "remove with an unequal PendingIntent: nothing removed");
        l.remove(new PI(target), null);
        eq(l.size(), 1, "remove (AlarmManager.cancel(PendingIntent)) with an equal PendingIntent: removed");
        check(!h.watched.contains(a1copy) && !h.watched.contains(a1), "removed alarm: cancel watch dropped");
        l.remove(other, null);
        eq(l.size(), 0, "remove: the other alarm");
        l.remove(null, null);
        check(h.count(h.log, "remove() with no intent or listener") == 1, "remove(null, null): logged, nothing else");
        l.set(P, E, t5 + 100_000, 0, 0, 0, null, new L(target), "t", false, null);
        l.set(P, E, t5 + 150_000, 0, 0, 0, null, new L(target), "t", false, null);
        eq(l.size(), 1, "set with the same listener binder replaces");
        l.remove(other, null);
        eq(l.size(), 1, "a PendingIntent never matches a listener alarm");
        l.remove(null, new L(new Object()));
        eq(l.size(), 1, "remove with another listener binder: nothing removed");
        l.remove(null, new L(target));
        eq(l.size(), 0, "remove (AlarmManager.cancel(OnAlarmListener)) by listener binder");
        // removeAll: source package and creator uid
        l.set(P, E, t5 + 100_000, -1, 0, 0, new PI("mine"), null, null, false, null);
        l.set(P, E, t5 + 100_000, -1, 0, 0, new PI("foreign", "com.other", 10200), null, null, false, null);
        l.removeAll(P);
        eq(l.size(), 1, "removeAll removes only alarms whose source package and creator uid are the caller's");
        eq(thrown(() -> l.removeAll("com.other")), "SecurityException: Package com.other does not belong to the calling uid 10123",
           "removeAll for another package: SecurityException");
        l.remove(new PI("foreign"), null);
        eq(l.size(), 0, "remove matches PendingIntent.equals (the target), whatever the creator");
        PI gone = new PI(new Object());
        l.set(P, E, t5 + 100_000, -1, 0, 0, gone, null, null, false, null);
        l.onOperationCancelled(new PI(new Object()));
        eq(l.size(), 1, "another PendingIntent's cancel leaves the alarm");
        l.onOperationCancelled(gone);
        eq(l.size(), 0, "a cancelled PendingIntent drops its alarm (AlarmManagerInternal.remove)");

        // ---- argument checks ----
        // isSameApp compares app ids (UserHandle.isSameApp): the package's uid reported in another user is the same app
        h.pkgUidAnyUser = true;
        h.uid = 1010123;
        PI su = new PI("su");
        eq(thrown(() -> l.set(P, E, h.elapsed + 10_000, -1, 0, 0, su, null, null, false, null)), "none",
           "isSameApp: same app id in another user's uid form -> accepted");
        eq(thrown(() -> l.set("com.other", E, h.elapsed + 10_000, -1, 0, 0, new PI("so"), null, null, false, null)),
           "SecurityException: Package com.other does not belong to the calling uid 1010123", "isSameApp: another app id -> SecurityException");
        eq(thrown(() -> l.set("com.none", E, h.elapsed + 10_000, -1, 0, 0, new PI("sn"), null, null, false, null)),
           "SecurityException: Package com.none does not belong to the calling uid 1010123", "isSameApp: package not installed -> SecurityException");
        l.remove(su, null);   // (removeAll compares the exact uid, as AOSP: not for this caller)
        eq(l.size(), 0, "isSameApp case cleaned up");
        h.uid = 10123;
        h.pkgUidAnyUser = false;
        eq(thrown(() -> l.set("com.other", E, h.elapsed + 10_000, -1, 0, 0, new PI("z"), null, null, false, null)),
           "SecurityException: Package com.other does not belong to the calling uid 10123", "set for another package: SecurityException");
        eq(thrown(() -> l.set(P, 7, h.elapsed + 10_000, -1, 0, 0, new PI("z"), null, null, false, null)),
           "IllegalArgumentException: Invalid alarm type 7", "invalid type: IllegalArgumentException");
        eq(thrown(() -> l.set(P, E, h.elapsed + 10_000, -1, 0, 0, new PI("ws"), null, null, true, null)),
           "SecurityException: AlarmManager.set: Neither user 10123 nor current process has android.permission.UPDATE_DEVICE_STATS.",
           "a work source needs UPDATE_DEVICE_STATS");
        eq(thrown(() -> l.set(P, E, h.elapsed + 10_000, 600_000, 0, AlarmLogic.FLAG_PRIORITIZE, null, new L("pr"), "t", false, null)),
           "SecurityException: AlarmManager.setPrioritized: Neither user 10123 nor current process has android.permission.SCHEDULE_PRIORITIZED_ALARM.",
           "setPrioritized needs SCHEDULE_PRIORITIZED_ALARM");
        h.userAllow = new int[] {10123};
        l.set(P, E, h.elapsed + 10_000, 600_000, 0, AlarmLogic.FLAG_PRIORITIZE, null, new L("pr"), "t", false, null);
        eq(l.size(), 1, "a user-allowlisted app: FLAG_PRIORITIZE cleared (ALLOW_WHILE_IDLE_UNRESTRICTED), no permission check");
        h.userAllow = new int[] {};
        l.remove(null, new L("pr"));
        l.set(P, E, h.elapsed + 10_000, -1, 0, 0, null, null, null, false, null);
        eq(l.size(), 0, "neither PendingIntent nor listener: silently ignored (AOSP)");
        l.set(P, E, h.elapsed + 10_000, -1, 0, 0, new PI("both"), new L("both"), "t", false, null);
        eq(l.size(), 0, "both PendingIntent and listener: silently ignored (AOSP)");
        check(h.count(h.log, "Alarms must either supply a PendingIntent or an AlarmReceiver") == 2, "ignored alarms logged");
        // FLAG_IDLE_UNTIL is dropped for an app: the alarm keeps its window
        long t6 = h.elapsed;
        l.set(P, E, t6 + 100_000, 80_000, 0, AlarmLogic.FLAG_IDLE_UNTIL, new PI("iu"), null, null, false, null);
        eq(h.timer, t6 + 180_000, "FLAG_IDLE_UNTIL from an app is dropped (window kept, no exact permission asked)");
        l.removeAll(P);

        // ---- explicit windows ----
        long t7 = h.elapsed;
        l.set(P, E, t7 + 60_000, 1_000, 0, 0, new PI("w"), null, null, false, null);
        eq(h.timer, t7 + 60_000 + 45_000, "targetSdk >= S: a too-short window is expanded to min(75% futurity, MIN_WINDOW)");
        l.removeAll(P);
        l.set(P, E, t7 + 3_600_000, 1_000, 0, 0, new PI("w"), null, null, false, null);
        eq(h.timer, t7 + 3_600_000 + 600_000, "a too-short window far ahead is expanded to MIN_WINDOW (10 min)");
        l.removeAll(P);
        h.target = 30;
        l.set(P, E, t7 + 60_000, 1_000, 0, 0, new PI("w"), null, null, false, null);
        eq(h.timer, t7 + 61_000, "targetSdk < S: the requested window stands");
        l.removeAll(P);
        h.target = 34;
        l.set(P, E, t7 + 60_000, 3L * 86_400_000, 0, 0, new PI("w"), null, null, false, null);
        eq(h.timer, t7 + 60_000 + 86_400_000, "a window over a day is limited to one day");
        l.removeAll(P);

        // ---- RTC vs ELAPSED, and a wall-clock jump ----
        h.granted.add(AlarmLogic.USE_EXACT_ALARM);
        long t8 = h.elapsed;
        long rtcNow = h.currentTimeMillis();
        PI r = new PI("rtc"), el = new PI("el");
        l.set(P, RTC_WAKEUP, rtcNow + 600_000, 0, 0, 0, r, null, null, false, null);
        eq(h.timer, t8 + 600_000, "RTC trigger converted to elapsed with the current wall clock");
        l.set(P, E, t8 + 900_000, 0, 0, 0, el, null, null, false, null);
        h.rtcOffset += 300_000;   // the wall clock jumps 5 minutes forward
        h.advance(60_000);        // the next timer check (one re-check slice) notices it
        l.onTimer();
        eq(h.timer, t8 + 300_000, "after a +5 min wall-clock jump the RTC alarm moves 5 min earlier in elapsed time");
        eq(h.count(h.partial, "wall-clock change is noticed"), 1, "time-change [PARTIAL] once");
        h.advanceTo(t8 + 300_000);
        eq(h.sent.size() == 1 && h.sent.get(0).startsWith("rtc@" + (t8 + 300_000)), true, "RTC alarm delivered at the new wall-clock time");
        eq(h.timer, t8 + 900_000, "ELAPSED alarm unaffected by the wall clock");
        PI r2 = new PI("rtc2");
        l.set(P, RTC, h.currentTimeMillis() + 400_000, 0, 0, 0, r2, null, null, false, null);
        long r2Elapsed = h.elapsed + 400_000;
        eq(h.timer, r2Elapsed, "RTC (non-wakeup) alarm earliest");
        h.rtcOffset -= 200;       // a sub-second adjustment is ignored
        l.onTimer();
        eq(h.timer, r2Elapsed, "a < 1 s wall-clock adjustment does not move RTC alarms");
        eq(h.count(h.log, "Time changed by"), 1, "only the 5 min jump counted as a time change");
        h.advanceTo(t8 + 900_000);
        eq(h.sent.size(), 3, "RTC and ELAPSED alarms delivered");
        h.sent.clear();
        // baseline refreshed when nothing was held: a drift meanwhile is not a time change
        h.rtcOffset += 5_000;
        h.advance(1_000);
        l.set(P, E, h.elapsed + 10_000, 0, 0, 0, new PI("after-idle"), null, null, false, null);
        h.advance(10_000);
        eq(h.count(h.log, "Time changed by"), 1, "drift while empty: baseline refreshed at the next set, no second time change");
        h.sent.clear();
        // R18: after a wall-clock jump the alarms are re-sorted: a due RTC alarm does not wait behind a later ELAPSED one
        long tR = h.elapsed;
        PI rtcLate = new PI("rtcLate"), elMid = new PI("elMid");
        l.set(P, RTC_WAKEUP, h.currentTimeMillis() + 3_600_000L, 0, 0, 0, rtcLate, null, null, false, null);
        l.set(P, EW, tR + 1_800_000L, 0, 0, 0, elMid, null, null, false, null);
        eq(h.timer, tR + 1_800_000L, "before the jump: the ELAPSED alarm (30 min) is next");
        h.rtcOffset += 3_000_000L;   // +50 min: the RTC alarm is now due in 10 min, before the ELAPSED one
        l.onTimer();
        eq(h.timer, tR + 600_000L, "after a +50 min jump: the RTC alarm (now 10 min) is next");
        h.timer = Long.MAX_VALUE;
        h.elapsed = tR + 600_000L;
        l.onTimer();
        eq(h.sent, List.of("rtcLate@" + (tR + 600_000L) + "#1"), "the now-due RTC alarm is delivered, not stuck behind the later ELAPSED alarm");
        eq(h.timer, tR + 1_800_000L, "... and the ELAPSED alarm keeps its time");
        l.removeAll(P);
        h.sent.clear();
        // R11: a due wakeup alarm whose deadline is within ALARM_DEADLINE_SLOP (500 ms) goes out now
        long tS = h.elapsed;
        l.set(P, EW, tS + 5_000, 4_000, 0, 0, new PI("slop"), null, null, false, null);   // when tS+5 s, deadline tS+9 s
        h.timer = Long.MAX_VALUE;
        h.elapsed = tS + 8_600;   // due; deadline 400 ms ahead
        l.onTimer();
        eq(h.sent, List.of("slop@" + (tS + 8_600) + "#1"), "wakeup alarm due, deadline 400 ms ahead (< 500 ms slop): delivered now");
        l.removeAll(P);
        h.sent.clear();
        long tS2 = h.elapsed;
        l.set(P, EW, tS2 + 5_000, 4_000, 0, 0, new PI("slop2"), null, null, false, null);
        h.timer = Long.MAX_VALUE;
        h.elapsed = tS2 + 8_000;  // due; deadline 1 s ahead
        l.onTimer();
        eq(h.sent.size(), 0, "wakeup alarm due, deadline 1 s ahead (> slop): waits for its deadline");
        l.removeAll(P);
        h.sent.clear();
        // R2: flags reserved for the service are cleared: FLAG_WAKE_FROM_IDLE from an app is not honoured
        l.set(P, EW, h.elapsed + 60_000, 0, 0, AlarmLogic.FLAG_WAKE_FROM_IDLE, null, new L("wfi"), "tag", false, null);
        eq(l.getNextWakeFromIdleTime(), Long.MAX_VALUE, "an app's FLAG_WAKE_FROM_IDLE is cleared (only alarm clocks wake from idle)");
        l.removeAll(P);
        l.remove(null, new L("wfi"));

        // ---- repeating ----
        long t9 = h.elapsed;
        PI rep = new PI("rep");
        l.set(P, E, t9 + 10_000, 0, 30_000, 0, rep, null, null, false, null);
        check(h.count(h.log, "Suspiciously short interval 30000 millis; expanding to 60 seconds") == 1, "interval < MIN_INTERVAL expanded to 60 s");
        h.advanceTo(t9 + 10_000);
        eq(h.sent, List.of("rep@" + (t9 + 10_000) + "#1"), "repeating: first delivery exact, count 1");
        eq(l.size(), 1, "repeating: next recurrence scheduled");
        eq(h.timer, t9 + 10_000 + 60_000 + 45_000, "next recurrence: requested + interval, window 75% of the interval (maxTriggerTime)");
        check(h.watched.contains(rep), "repeating PendingIntent stays watched");
        h.sent.clear();
        // late by 3.5 intervals: one delivery, count = 1 + late / interval
        h.timer = Long.MAX_VALUE;   // the device slept: no timer ran
        h.elapsed = t9 + 10_000 + 60_000 + 210_000;
        l.onTimer();
        eq(h.sent, List.of("rep@" + h.elapsed + "#4"), "repeating, late by 3.5 intervals: delivered once with EXTRA_ALARM_COUNT 4");
        eq(h.timer, t9 + 10_000 + 60_000 + 4 * 60_000 + 45_000, "the next recurrence keeps the original phase");
        h.sent.clear();
        h.cancelledPis.add(rep);
        h.advance(4 * 60_000);
        eq(l.size(), 0, "repeating alarm whose PendingIntent was cancelled: removed at delivery (CanceledException)");
        check(!h.watched.contains(rep), "removed repeating alarm: watch dropped");
        long tL = h.elapsed;
        l.set(P, E, tL + 10_000, 0, 2L * 365 * 86_400_000, 0, new PI("long"), null, null, false, null);
        check(h.count(h.log, "Suspiciously long interval") == 1, "interval > MAX_INTERVAL clamped");
        h.advanceTo(tL + 10_000);
        long maxIv = 365L * 86_400_000;
        eq(h.timer, tL + 10_000 + maxIv + (long) (0.75 * maxIv), "clamped: the next recurrence is 365 days on (window 75% of 365 days)");
        l.removeAll(P);
        h.sent.clear();
        PI once = new PI("once");
        h.cancelledPis.add(once);
        l.set(P, E, h.elapsed + 10_000, 0, 0, 0, once, null, null, false, null);
        h.advance(10_000);
        eq(l.size() + "/" + h.sent.size(), "0/0", "one-shot whose PendingIntent was cancelled: dropped, nothing sent");

        // ---- batching: standalone and wakeup ----
        long tA = h.elapsed;
        l.set(P, E, tA + 100_000, 50_000, 0, 0, new PI("inexact"), null, null, false, null);
        l.set(P, E, tA + 120_000, 0, 0, 0, new PI("exactB"), null, null, false, null);
        h.advanceTo(tA + 120_000);
        eq(h.sent, List.of("exactB@" + (tA + 120_000) + "#1"), "an exact (standalone) alarm goes out alone; the due inexact one waits");
        eq(h.timer, tA + 175_000, "the deferred inexact alarm waits for its own deadline (window expanded to 75% futurity)");
        h.advanceTo(tA + 175_000);
        eq(h.sent.size(), 2, "then the inexact alarm is sent");
        h.sent.clear();
        long tB = h.elapsed;
        l.set(P, EW, tB + 10_000, 600_000, 0, 0, new PI("wake"), null, null, false, null);
        l.set(P, E, tB + 20_000, 40_000, 0, 0, new PI("nowake"), null, null, false, null);
        h.advanceTo(tB + 60_000);
        eq(h.sent, List.of("nowake@" + (tB + 60_000) + "#1"), "at a non-wakeup deadline a due wakeup alarm with a later deadline is held back");
        h.advanceTo(tB + 610_000);
        eq(h.sent.size(), 2, "the wakeup alarm goes out at its own deadline");
        h.sent.clear();
        // dispatch order in one batch: requested time
        long tC = h.elapsed;
        l.set(P, E, tC + 50_000, 50_000, 0, 0, new PI("second"), null, null, false, null);
        l.set(P, E, tC + 40_000, 60_000, 0, 0, new PI("first"), null, null, false, null);
        h.advanceTo(tC + 100_000);
        eq(h.sent, List.of("first@" + (tC + 100_000) + "#1", "second@" + (tC + 100_000) + "#1"), "one batch dispatched in requested-time order");
        h.sent.clear();

        // ---- alarm clocks ----
        long tD = h.elapsed;
        long rtcD = h.currentTimeMillis();
        eq(l.getNextAlarmClock(0), null, "no alarm clock: getNextAlarmClock null");
        eq(l.getNextWakeFromIdleTime(), Long.MAX_VALUE, "no alarm clock: getNextWakeFromIdleTime Long.MAX_VALUE");
        eq(h.count(h.partial, "see this app's alarm clocks only"), 1, "system-wide alarm clock [PARTIAL] once");
        h.granted.clear();
        Clock c1 = new Clock(rtcD + 3_600_000);
        eq(thrown(() -> l.set(P, RTC_WAKEUP, c1.trigger, -1, 0, 0, new PI("clock"), null, null, false, c1)), denied,
           "setAlarmClock is exact: needs the exact-alarm permission at targetSdk 34");
        h.granted.add(AlarmLogic.USE_EXACT_ALARM);
        int changes0 = h.clockChanges;
        PI clockPi = new PI("clock");
        l.set(P, RTC_WAKEUP, c1.trigger, -1, 0, 0, clockPi, null, null, false, c1);
        eq(h.timer, tD + 3_600_000, "setAlarmClock: exact at the clock time (window forced to 0)");
        eq(l.getNextAlarmClock(0), c1, "getNextAlarmClock: the app's alarm clock");
        eq(l.getNextAlarmClock(-3), c1, "USER_CURRENT_OR_SELF without INTERACT_ACROSS_USERS: own user");
        eq(l.getNextWakeFromIdleTime(), tD + 3_600_000, "getNextWakeFromIdleTime: the alarm clock (FLAG_WAKE_FROM_IDLE)");
        eq(h.clockChanges, changes0 + 1, "ACTION_NEXT_ALARM_CLOCK_CHANGED once");
        Clock c0 = new Clock(rtcD + 1_800_000);
        l.set(P, RTC_WAKEUP, c0.trigger, -1, 0, 0, new PI("clock0"), null, null, false, c0);
        eq(l.getNextAlarmClock(0), c0, "an earlier alarm clock becomes next");
        eq(h.clockChanges, changes0 + 2, "changed again");
        l.set(P, E, tD + 10_000, -1, 0, 0, new PI("plain"), null, null, false, null);
        eq(h.clockChanges, changes0 + 2, "a plain alarm does not change the next alarm clock");
        eq(thrown(() -> l.getNextAlarmClock(10)), "SecurityException: Permission Denial: getNextAlarmClock asks to run as user 10 but is "
           + "calling from uid u0a123; this requires android.permission.INTERACT_ACROSS_USERS_FULL or android.permission.INTERACT_ACROSS_USERS",
           "getNextAlarmClock for another user without permission: handleIncomingUser's denial");
        h.granted.add("android.permission.INTERACT_ACROSS_USERS");
        eq(l.getNextAlarmClock(10), null, "another user with permission: null (not visible here)");
        eq(h.count(h.partial, "another user's alarms live in other processes"), 1, "other-user [PARTIAL]");
        h.granted.remove("android.permission.INTERACT_ACROSS_USERS");
        h.advanceTo(tD + 1_800_000);
        eq(l.getNextAlarmClock(0), c1, "after the first alarm clock fires, the next one is reported");
        eq(h.clockChanges, changes0 + 3, "changed on delivery");
        l.remove(clockPi, null);
        eq(l.getNextAlarmClock(0), null, "removing the last alarm clock: null");
        eq(l.getNextWakeFromIdleTime(), Long.MAX_VALUE, "and no wake-from-idle alarm");
        eq(h.clockChanges, changes0 + 4, "changed on removal");
        l.removeAll(P);
        h.sent.clear();

        // ---- MAX_ALARMS_PER_UID ----
        for (int i = 0; i < 500; i++) l.set(P, E, h.elapsed + 3_600_000, -1, 0, 0, new PI("m" + i), null, null, false, null);
        eq(thrown(() -> l.set(P, E, h.elapsed + 3_600_000, -1, 0, 0, new PI("m500"), null, null, false, null)),
           "IllegalStateException: Maximum limit of concurrent alarms 500 reached for uid: u0a123, callingPackage: com.example.app",
           "the 501st alarm: IllegalStateException");
        l.removeAll(P);
        eq(h.timer, Long.MAX_VALUE, "nothing held: timer cancelled");

        // ---- system-only calls and constants ----
        check(thrown(() -> l.setTime(0)).startsWith("UnsupportedOperationException: alarm: setTime is not available here"),
              "setTime past its permission check: UnsupportedOperationException ([PARTIAL])");
        eq(thrown(() -> l.setTimeZone("")), "none", "setTimeZone(\"\"): ignored as setTimeZoneImpl does");
        check(thrown(() -> l.setTimeZone("Europe/Paris")).startsWith("UnsupportedOperationException"), "setTimeZone: UnsupportedOperationException");
        eq(l.getConfigVersion(), 1, "getConfigVersion: 1 (Constants.start applied once, no DeviceConfig update)");
        eq(l.getPrioritizedAlarmDelay(), 60_000L, "getPrioritizedAlarmDelay: PRIORITY_ALARM_DELAY default 60 s");
        h.uid = 1000;
        l.removeAll("android");
        check(h.count(h.log, "Attempt to remove all alarms from the system uid package") == 1, "removeAll from the system uid: refused, logged");
        h.uid = 10123;

        // ---- the process-bound [PARTIAL]: first set, then once per 10 min with a count ----
        int before = h.count(h.partial, "alarm will not fire after the process dies");
        int twoBefore = h.count(h.partial, "2 more set(s) since the last report");
        h.advance(10 * 60_000);
        l.set(P, E, h.elapsed + 3_600_000, -1, 0, 0, new PI("rl1"), null, null, false, null);
        l.set(P, E, h.elapsed + 3_600_000, -1, 0, 0, new PI("rl2"), null, null, false, null);
        l.set(P, E, h.elapsed + 3_600_000, -1, 0, 0, new PI("rl3"), null, null, false, null);
        eq(h.count(h.partial, "alarm will not fire after the process dies"), before + 1, "rate limit: one report for three sets");
        h.advance(10 * 60_000);
        l.set(P, E, h.elapsed + 3_600_000, -1, 0, 0, new PI("rl4"), null, null, false, null);
        eq(h.count(h.partial, "2 more set(s) since the last report") - twoBefore, 1, "after the interval: reported again with the suppressed count");
        eq(h.count(h.partial, "does not wake a suspended device"), 1, "*_WAKEUP [PARTIAL] once");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

# AOSP 17 IAlarmManager (apex/jobscheduler/framework/java/android/app/IAlarmManager.aidl) and each adapter body.
AIDL = {
    'set': r'mLogic\.set\(callingPackage, type, triggerAtTime, windowLength, interval, flags, operation, listener,\s*listenerTag, workSource != null, alarmClock\)',
    'setTime': r'super\.setTime_enforcePermission\(\);\s*return mLogic\.setTime\(millis\);',
    'setTimeZone': r'super\.setTimeZone_enforcePermission\(\);\s*mLogic\.setTimeZone\(zone\);',
    'remove': r'mLogic\.remove\(operation, listener\)',
    'removeAll': r'mLogic\.removeAll\(packageName\)',
    'getNextWakeFromIdleTime': r'return mLogic\.getNextWakeFromIdleTime\(\)',
    'getNextAlarmClock': r'return \(AlarmManager\.AlarmClockInfo\) mLogic\.getNextAlarmClock\(userId\)',
    'canScheduleExactAlarms': r'return mLogic\.canScheduleExactAlarms\(packageName\)',
    'hasScheduleExactAlarm': r'return mLogic\.hasScheduleExactAlarm\(packageName, userId\)',
    'getConfigVersion': r'super\.getConfigVersion_enforcePermission\(\);\s*return mLogic\.getConfigVersion\(\);',
    'getPrioritizedAlarmDelay': r'return mLogic\.getPrioritizedAlarmDelay\(\)',
}

# Host implementation facts the adapter must keep (name, pattern).
HOST = [
    ('fill-in intent: FLAG_FROM_BACKGROUND + EXTRA_ALARM_COUNT',
     r'new Intent\(\)\.addFlags\(Intent\.FLAG_FROM_BACKGROUND\)\s*\.putExtra\(Intent\.EXTRA_ALARM_COUNT, count\)'),
    ('PendingIntent.send with OnFinished, handler and options',
     r'pi\.send\(context\(\), 0, fillIn, mOnFinished, mHandler, null, options\(pi\)\);\s*return true;'),
    ('CanceledException -> false', r'catch \(PendingIntent\.CanceledException e\) \{[^}]*return false;'),
    ('listener delivery via doAlarm(mCompletion)', r'\(\(IAlarmListener\) listener\)\.doAlarm\(mCompletion\);\s*return true;'),
    ('completion -> alarmComplete', r'public void alarmComplete\(IBinder who\) \{\s*mLogic\.alarmComplete\(who\);'),
    ('listener identity is asBinder()', r'return \(\(IAlarmListener\) listener\)\.asBinder\(\);'),
    ('timer sliced by RECHECK_SLICE_MS', r'mHandler\.postDelayed\(mTimerTick, Math\.min\(delay, RECHECK_SLICE_MS\)\);'),
    ('timer cancel on MAX_VALUE', r'mHandler\.removeCallbacks\(mTimerTick\);\s*if \(whenElapsed == Long\.MAX_VALUE\) return;'),
    ('cancel watch via addCancelListener', r'pi\.addCancelListener\(mHandler::post, l\);'),
    ('cancel -> onOperationCancelled', r'cancelled -> mLogic\.onOperationCancelled\(cancelled\)'),
    ('permission check path', r'ctx\.checkCallingOrSelfPermission\(permission\) == PackageManager\.PERMISSION_GRANTED'),
    ('permission enforce path', r'ctx\.enforceCallingOrSelfPermission\(permission, message\);'),
    ('allowlist from deviceidle', r'd\.getAppIdWhitelist\(\)'),
    ('user allowlist from deviceidle', r'd\.getAppIdUserWhitelist\(\)'),
    ('next alarm clock broadcast in-process', r'ActivityManagerAdapter\.getInstance\(\)\.deliverToOwnReceivers\(intent\)'),
    ('alarm broadcast options, background activity starts blocked',
     r'BroadcastOptions o = BroadcastOptions\.makeBasic\(\);[^\n]*\s*o\.setAlarmBroadcast\(true\);\s*o\.setPendingIntentBackgroundActivityLaunchAllowed\(false\);'),
    ('activity PendingIntent options, background activity starts blocked',
     r'ActivityOptions o = ActivityOptions\.makeBasic\(\);\s*o\.setPendingIntentBackgroundActivityLaunchAllowed\(false\);'),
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
    if 'extends IAlarmManager.Stub implements IAlarmManager' not in src:
        out.append('FAIL adapter: must extend IAlarmManager.Stub')
    sm = (root / SM).read_text()
    if not re.search(r'case "alarm":\s*return getAdapterBinder\("adapter\.alarm\.AlarmManagerAdapter"\);', sm):
        out.append('FAIL OHServiceManager: "alarm" not routed to AlarmManagerAdapter')
    return out


def run(root):
    fails = audit(root)
    jb = jdk_bin()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for pkg in ('alarm', 'core'):
            (td / 'adapter' / pkg).mkdir(parents=True)
        shutil.copy(root / LOGIC, td / 'adapter/alarm/AlarmLogic.java')
        shutil.copy(root / IU, td / 'adapter/core/IncomingUser.java')
        (td / 'adapter/alarm/AlarmHostTest.java').write_text(TEST)
        srcs = [str(td / x) for x in ('adapter/alarm/AlarmLogic.java', 'adapter/core/IncomingUser.java',
                                       'adapter/alarm/AlarmHostTest.java')]
        r = subprocess.run([str(jb / 'javac'), '-d', str(td / 'cls')] + srcs, capture_output=True, text=True)
        if r.returncode:
            return fails + ['FAIL javac:\n' + r.stderr[-2000:]], 0
        r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.alarm.AlarmHostTest'],
                           capture_output=True, text=True, timeout=120)
        fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if r.returncode and not m:
            fails.append('FAIL java rc=%d %s' % (r.returncode, r.stderr[-500:]))
        return fails, (int(m.group(1)) if m else 0)


MUTATIONS = [
    ('R2 reserved flags not cleared', LOGIC, "        flags &= ~(FLAG_WAKE_FROM_IDLE | FLAG_ALLOW_WHILE_IDLE_UNRESTRICTED | FLAG_ALLOW_WHILE_IDLE_COMPAT);\n", ""),
    ('R10 MAX_INTERVAL clamp dropped', LOGIC, "            interval = MAX_INTERVAL;\n", ""),
    ('R11 deadline slop dropped', LOGIC, "alarm.maxWhenElapsed <= nowElapsed + ALARM_DEADLINE_SLOP", "alarm.maxWhenElapsed <= nowElapsed"),
    ('R18 no re-sort after an RTC change', LOGIC, "            Collections.sort(mAlarms, sDecreasingTimeOrder);\n", ""),
    ('R24 broadcast: background activity starts not blocked', ADAPTER, "                o.setAlarmBroadcast(true);\n                o.setPendingIntentBackgroundActivityLaunchAllowed(false);", "                o.setAlarmBroadcast(true);"),
    ('activity options: background activity starts not blocked', ADAPTER, "                    ActivityOptions o = ActivityOptions.makeBasic();\n                    o.setPendingIntentBackgroundActivityLaunchAllowed(false);", "                    ActivityOptions o = ActivityOptions.makeBasic();"),
    ('isSameApp by exact uid', LOGIC, "        return uid >= 0 && uid % PER_USER_RANGE == callingUid % PER_USER_RANGE;", "        return uid == callingUid;"),
    ('isSameApp accepts a package not installed', LOGIC, "        return uid >= 0 && uid % PER_USER_RANGE == callingUid % PER_USER_RANGE;", "        return uid % PER_USER_RANGE == callingUid % PER_USER_RANGE || uid < 0;"),
    ('in flight only after doAlarm', LOGIC, "            mInFlightListeners.add(who);\n            mInFlightTimeouts.add(timeout);\n        }\n        if (!host.deliverListener(alarm.listener)) {", "        }\n        if (!host.deliverListener(alarm.listener)) {"),
    ('undeliverable listener left in flight', LOGIC, "            if (held) host.cancel(timeout);\n", ""),
    ('no MIN_FUTURITY', LOGIC, '        final long minTrigger = nowElapsed + (isCore(callingUid) ? 0L : MIN_FUTURITY);',
     '        final long minTrigger = nowElapsed;'),
    ('heuristic window not capped at an hour', LOGIC, '            maxElapsed = Math.min(maxElapsed, addClampPositive(triggerAtTime, INTERVAL_HOUR));', ''),
    ('window 100% instead of 75%', LOGIC, 'long maxElapsed = addClampPositive(triggerAtTime, (long) (0.75 * futurity));',
     'long maxElapsed = addClampPositive(triggerAtTime, futurity);'),
    ('set does not replace the same PendingIntent', LOGIC, '            removeLocked(alarm -> alarm.matches(operation, listenerBinder), unwatch);\n', ''),
    ('remove matches by identity, not PendingIntent.equals', LOGIC, '                    ? operation.equals(pi)', '                    ? operation == pi'),
    ('listener matched by wrapper, not binder', LOGIC, '                : recBinder != null && listenerBinder.equals(recBinder);',
     '                : recBinder != null && listener == recBinder;'),
    ('exact alarm: no permission check', LOGIC, '            final boolean needsPermission = isExactAlarmChangeEnabled() && listener == null && exact;',
     '            final boolean needsPermission = false;'),
    ('listener exact alarms need the permission too', LOGIC, '            final boolean needsPermission = isExactAlarmChangeEnabled() && listener == null && exact;',
     '            final boolean needsPermission = isExactAlarmChangeEnabled() && exact;'),
    ('USE_EXACT_ALARM before T', LOGIC, '        return host.targetSdkVersion() >= TIRAMISU && host.hasPermission(USE_EXACT_ALARM);',
     '        return host.hasPermission(USE_EXACT_ALARM);'),
    ('SCHEDULE_EXACT_ALARM without the manifest request', LOGIC, '        if (!host.requestsPermission(SCHEDULE_EXACT_ALARM)) {', '        if (false) {'),
    ('targetSdk 31/32: app-op ignored', LOGIC, '        return mode == MODE_DEFAULT || mode == MODE_ALLOWED;', '        return true;'),
    ('allowlist exemption dropped', LOGIC, '        return isCore(uid) || contains(host.powerSaveAllowlistAppIds(), uid % PER_USER_RANGE);',
     '        return isCore(uid);'),
    ('canScheduleExactAlarms true below S dropped', LOGIC, '        if (!isExactAlarmChangeEnabled()) {\n            return true;\n        }\n        final int packageUid',
     '        final int packageUid'),
    ('canScheduleExactAlarms other package allowed', LOGIC, "                    + \" cannot query canScheduleExactAlarms for package \" + packageName);\n        }",
     "                    + \" cannot query canScheduleExactAlarms for package \" + packageName);\n        }\n        if (true) return true;"),
    ('min window rule not targetSdk-gated', LOGIC, '                        && host.targetSdkVersion() >= S) {   // ENFORCE_MINIMUM_WINDOW_ON_INEXACT_ALARMS',
     '                        ) {'),
    ('window not capped at a day', LOGIC, '                windowLength = INTERVAL_DAY;\n', ''),
    ('interval not clamped to MIN_INTERVAL', LOGIC, '            interval = MIN_INTERVAL;\n', ''),
    ('repeat count ignores lateness', LOGIC, '                    alarm.count += (nowElapsed - alarm.requestedElapsed) / alarm.repeatInterval;\n', ''),
    ('repeat not rescheduled', LOGIC, '                    mAlarms.add(insertionIndex(next), next);\n', ''),
    ('cancelled repeating alarm kept', LOGIC, '                    removeMatching(a -> a.matches(alarm.operation, null));', '                    ;'),
    ('RTC not converted', LOGIC, '            when -= host.currentTimeMillis() - host.elapsedRealtime();', '            when -= 0;'),
    ('wall-clock change ignored', LOGIC, '                changed |= a.setRequestedElapsed(convertToElapsed(a.origWhen, a.type));', '                ;'),
    ('time-change slop dropped', LOGIC, '        if (nowRtc >= expectedClockTime - TIME_CHANGE_SLOP && nowRtc <= expectedClockTime + TIME_CHANGE_SLOP) {',
     '        if (nowRtc == expectedClockTime) {'),
    ('standalone batching dropped', LOGIC, '            if (standalonesOnly && (pendingAlarm.flags & FLAG_STANDALONE) == 0) {', '            if (false) {'),
    ('wakeup deferral dropped', LOGIC, '            if (!sendWakeups && pendingAlarm.wakeup) {', '            if (false) {'),
    ('dispatch order not sorted', LOGIC, '            Collections.sort(triggerList, Comparator.comparingLong(a -> a.requestedElapsed));\n', ''),
    ('removeAll ignores the creator uid', LOGIC, '        removeMatching(a -> callingPackage.equals(a.sourcePackage) && a.creatorUid == callingUid);',
     '        removeMatching(a -> true);'),
    ('removeAll other package allowed', LOGIC, '        if (callingUid != host.packageUidAsUser(callingPackage, callingUid / PER_USER_RANGE)) {', '        if (false) {'),
    ('set for another package allowed', LOGIC, "        if (!isSameApp(callingPackage, callingUid, callingUserId)) {", '        if (false) {'),
    ('listener timeout not armed', LOGIC, '        final Object timeout = host.postDelayed(() -> listenerTimedOut(who), LISTENER_TIMEOUT);', '        final Object timeout = new Object();'),
    ('alarmComplete ignored', LOGIC, '            if (i >= 0) {\n                mInFlightListeners.remove(i);\n                timeout = mInFlightTimeouts.remove(i);',
     '            if (false) {\n                mInFlightListeners.remove(i);\n                timeout = mInFlightTimeouts.remove(i);'),
    ('alarm clock not exact', LOGIC, '            flags |= FLAG_WAKE_FROM_IDLE;\n            windowLength = 0;', '            flags |= FLAG_WAKE_FROM_IDLE;'),
    ('next alarm clock change not broadcast', LOGIC, '        if (clockChanged) host.nextAlarmClockChanged();\n        for (Alarm alarm : triggerList)',
     '        for (Alarm alarm : triggerList)'),
    ('cancel watch never dropped', LOGIC, '            if (op != watch) host.unwatchCancel(op);', '            ;'),
    ('MAX_ALARMS_PER_UID not enforced', LOGIC, '            if (mAlarms.size() >= MAX_ALARMS_PER_UID) {', '            if (false) {'),
    ('process-bound partial every set', LOGIC, '                    || now - mProcessBoundReportedAt >= PROCESS_BOUND_REPORT_INTERVAL) {', '                    || true) {'),
    ('process-bound partial never', LOGIC, '        if (line != null) host.logPartial(line);', ''),
    ('setTime silently accepted', LOGIC, '        throw unsupported("setTime", "the OH system clock cannot be set from an app process");', '        return true;'),
    ('FLAG_IDLE_UNTIL kept for apps', LOGIC, '                flags &= ~FLAG_IDLE_UNTIL;', '                windowLength = 0;'),
    ('baseline not refreshed when empty', LOGIC, '                mLastTimeChangeClockTime = host.currentTimeMillis();\n                mLastTimeChangeRealtime = host.elapsedRealtime();\n            }\n            // setImplLocked',
     '            }\n            // setImplLocked'),
    ('getNextAlarmClock other user leaks own', LOGIC, '        if (target != host.userId()) {', '        if (false) {'),
    ('adapter: setTime skips its permission', ADAPTER, '        super.setTime_enforcePermission();\n', ''),
    ('adapter: count extra missing', ADAPTER, '.putExtra(Intent.EXTRA_ALARM_COUNT, count)', ''),
    ('adapter: timer not sliced', ADAPTER, 'mHandler.postDelayed(mTimerTick, Math.min(delay, RECHECK_SLICE_MS));', 'mHandler.postDelayed(mTimerTick, delay);'),
    ('adapter: completion not reported', ADAPTER, '            mLogic.alarmComplete(who);\n', ''),
    ('route dropped', SM, '            case "alarm":\n', ''),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_alarm_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    audit_checks = len(AIDL) + len(HOST) + 2
    audit_fails = sum(1 for f in fails if f.startswith(('FAIL adapter', 'FAIL OHServiceManager')))
    print('passed=%d failed=%d' % (passed + audit_checks - audit_fails, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (LOGIC, ADAPTER, SM, IU):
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
    print('host_alarm_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
