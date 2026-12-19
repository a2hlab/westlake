/*
 * AlarmLogic.java
 *
 * The "alarm" service (IAlarmManager) as AOSP 17 AlarmManagerService answers an
 * app caller, served in the app process (S5).  No Android types: PendingIntent,
 * IAlarmListener and AlarmClockInfo travel as opaque Objects and the platform
 * side (clocks, timer, permissions, PendingIntent.send, IAlarmListener.doAlarm)
 * is Host, so tool/tests/host_alarm_test.py drives time and every branch.
 *
 * Source: frameworks/base android-17.0.0_r1,
 *   apex/jobscheduler/service/java/com/android/server/alarm/
 *     AlarmManagerService.java (AMS), Alarm.java, LazyAlarmStore.java
 *   apex/jobscheduler/framework/java/android/app/AlarmManager.java
 *
 *  - set: AMS.mService.set (caller package / uid check, listener + interval,
 *    UPDATE_DEVICE_STATS for a work source, FLAG_IDLE_UNTIL dropped for non-system,
 *    service-reserved flags cleared, alarm clock = exact + FLAG_WAKE_FROM_IDLE,
 *    SCHEDULE_PRIORITIZED_ALARM, the exact-alarm permission decision), then
 *    AMS.setImpl (PendingIntent xor listener else silently ignored, interval clamp
 *    MIN_INTERVAL..MAX_INTERVAL, type check, MIN_FUTURITY, window heuristic
 *    maxTriggerTime / getMinimumAllowedWindow / 1 day cap, MAX_ALARMS_PER_UID),
 *    setImplLocked (remove the alarm with the same PendingIntent / listener first).
 *  - remove: Alarm.matches (PendingIntent.equals, else listener binder equals).
 *  - removeAll: caller uid must own the package; alarms whose source package and
 *    creator uid match.
 *  - delivery: LazyAlarmStore.removePendingAlarms (wakeup / standalone batching),
 *    AMS.triggerAlarmsLocked (repeat count and next recurrence),
 *    mAlarmDispatchComparator (one package: requested elapsed order),
 *    DeliveryTracker.deliverLocked (PendingIntent.send with EXTRA_ALARM_COUNT;
 *    CanceledException drops a repeating alarm; IAlarmListener.doAlarm +
 *    LISTENER_TIMEOUT; alarmComplete).
 *  - canScheduleExactAlarms / hasScheduleExactAlarm and the internals
 *    hasScheduleExactAlarmInternal / hasUseExactAlarmInternal /
 *    isExemptFromExactAlarmPermissionNoLock; the compat changes are targetSdk
 *    gates (REQUIRE_EXACT_ALARM_PERMISSION, ENFORCE_MINIMUM_WINDOW_ON_INEXACT_ALARMS
 *    since S, ENABLE_USE_EXACT_ALARM, SCHEDULE_EXACT_ALARM_DENIED_BY_DEFAULT since T).
 *  - getNextAlarmClock / getNextWakeFromIdleTime / getConfigVersion /
 *    getPrioritizedAlarmDelay; RTC alarms re-evaluated after a wall-clock change
 *    of more than 1 s (AlarmThread TIME_CHANGED, reevaluateRtcAlarms).
 *
 * The process holds only its own alarms.  AOSP's system_server keeps them after
 * the process dies and starts it to deliver; nothing here can (gap: an OH
 * time_service timer with a WantAgent), so every set reports it, rate-limited.
 */
package adapter.alarm;

import adapter.core.IncomingUser;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.Set;

public final class AlarmLogic {

    public interface Host {
        /** SystemClock.elapsedRealtime() */
        long elapsedRealtime();
        /** System.currentTimeMillis() */
        long currentTimeMillis();
        int callingUid();
        int userId();
        /** The uid that owns packageName for userId, or -1 when it is not installed there. */
        int packageUidAsUser(String packageName, int userId);
        /** targetSdkVersion of this process's package (the compat-change gates). */
        int targetSdkVersion();
        /** This package's manifest requests the permission (PermissionManager.getAppOpPermissionPackages). */
        boolean requestsPermission(String permission);
        /** checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED */
        boolean hasPermission(String permission);
        /** Context.enforceCallingOrSelfPermission(permission, message) */
        void enforcePermission(String permission, String message);
        /** AppOpsManager.checkOpNoThrow(OP_SCHEDULE_EXACT_ALARM, uid, package) */
        int scheduleExactAlarmOpMode();
        /** IDeviceIdleController.getAppIdWhitelist (DeviceIdleController.isAppOnWhitelist). */
        int[] powerSaveAllowlistAppIds();
        /** IDeviceIdleController.getAppIdUserWhitelist (AppStateTracker.isUidPowerSaveUserExempt). */
        int[] powerSaveUserAllowlistAppIds();
        /** Call onTimer() at elapsed time whenElapsed; Long.MAX_VALUE cancels.  Replaces any earlier request. */
        void setTimer(long whenElapsed);
        /** Run r after delayMs (elapsed); returns a token for cancel. */
        Object postDelayed(Runnable r, long delayMs);
        void cancel(Object token);
        /** The binder identity of an IAlarmListener (listener.asBinder()). */
        Object listenerBinder(Object listener);
        /** PendingIntent.getCreatorPackage() / getCreatorUid() */
        String creatorPackage(Object operation);
        int creatorUid(Object operation);
        /** Remove-on-cancel: call onOperationCancelled(operation) once it is cancelled (or forget it). */
        void watchCancel(Object operation);
        void unwatchCancel(Object operation);
        /** AlarmClockInfo.getTriggerTime() */
        long alarmClockTriggerTime(Object alarmClock);
        /**
         * PendingIntent.send(context, 0, new Intent().addFlags(FLAG_FROM_BACKGROUND)
         * .putExtra(EXTRA_ALARM_COUNT, count), onFinished, handler, null, options).
         * False when the PendingIntent was cancelled (CanceledException).
         */
        boolean sendOperation(Object operation, int count);
        /** listener.doAlarm(completion); false when the call threw. */
        boolean deliverListener(Object listener);
        /** ACTION_NEXT_ALARM_CLOCK_CHANGED (AMS.sendNextAlarmClockChanged). */
        void nextAlarmClockChanged();
        void log(String message);
        void logPartial(String message);
    }

    // AlarmManager types and flags
    public static final int RTC_WAKEUP = 0;
    public static final int RTC = 1;
    public static final int ELAPSED_REALTIME_WAKEUP = 2;
    public static final int ELAPSED_REALTIME = 3;
    public static final int FLAG_STANDALONE = 1 << 0;
    public static final int FLAG_WAKE_FROM_IDLE = 1 << 1;
    public static final int FLAG_ALLOW_WHILE_IDLE = 1 << 2;
    public static final int FLAG_ALLOW_WHILE_IDLE_UNRESTRICTED = 1 << 3;
    public static final int FLAG_IDLE_UNTIL = 1 << 4;
    public static final int FLAG_ALLOW_WHILE_IDLE_COMPAT = 1 << 5;
    public static final int FLAG_PRIORITIZE = 1 << 6;

    // AlarmManager.INTERVAL_*
    static final long INTERVAL_HOUR = 60L * 60 * 1000;
    static final long INTERVAL_DAY = 24 * INTERVAL_HOUR;

    // AMS.Constants defaults; no DeviceConfig server overrides them here.
    static final long MIN_FUTURITY = 5 * 1000;
    static final long MIN_INTERVAL = 60 * 1000;
    static final long MAX_INTERVAL = 365 * INTERVAL_DAY;
    static final long MIN_WINDOW = 10 * 60 * 1000;
    static final long LISTENER_TIMEOUT = 5 * 1000;
    static final int MAX_ALARMS_PER_UID = 500;
    static final long PRIORITY_ALARM_DELAY = 60_000;
    /** Constants.start() applies the alarm_manager DeviceConfig namespace once: mVersion 0 -> 1. */
    static final int CONFIG_VERSION = 1;
    // AMS.MIN_FUZZABLE_INTERVAL, LazyAlarmStore.ALARM_DEADLINE_SLOP
    static final long MIN_FUZZABLE_INTERVAL = 10000;
    static final long ALARM_DEADLINE_SLOP = 500;
    /** AlarmThread TIME_CHANGED filter: only a change of at least +/- 1000 ms re-evaluates RTC alarms. */
    static final long TIME_CHANGE_SLOP = 1000;

    // Build.VERSION_CODES used by the compat changes
    static final int S = 31;
    static final int TIRAMISU = 33;

    static final int SYSTEM_UID = 1000;
    static final int FIRST_APPLICATION_UID = 10000;
    static final int PER_USER_RANGE = 100000;
    // AppOpsManager modes
    static final int MODE_ALLOWED = 0;
    static final int MODE_DEFAULT = 3;

    public static final String SCHEDULE_EXACT_ALARM = "android.permission.SCHEDULE_EXACT_ALARM";
    public static final String USE_EXACT_ALARM = "android.permission.USE_EXACT_ALARM";
    public static final String SCHEDULE_PRIORITIZED_ALARM = "android.permission.SCHEDULE_PRIORITIZED_ALARM";
    public static final String UPDATE_DEVICE_STATS = "android.permission.UPDATE_DEVICE_STATS";
    public static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";

    /** Rate limit of the "will not fire after the process dies" report (see reportProcessBound). */
    static final long PROCESS_BOUND_REPORT_INTERVAL = 10 * 60 * 1000;

    static final class Alarm {
        final int type;
        final long origWhen;
        final boolean wakeup;
        long requestedElapsed;   // mPolicyWhenElapsed[REQUESTER_POLICY_INDEX]
        long whenElapsed;
        long maxWhenElapsed;
        final long windowLength;
        final long repeatInterval;
        final Object operation;
        final Object listener;
        final Object listenerBinder;
        final String listenerTag;
        final int flags;
        final Object alarmClock;
        final int uid;
        final String packageName;
        final String sourcePackage;
        final int creatorUid;
        int count;

        Alarm(int type, long when, long requestedWhenElapsed, long windowLength, long interval,
                Object operation, Object listener, Object listenerBinder, String listenerTag, int flags,
                Object alarmClock, int uid, String packageName, String sourcePackage, int creatorUid) {
            this.type = type;
            this.origWhen = when;
            this.wakeup = type == ELAPSED_REALTIME_WAKEUP || type == RTC_WAKEUP;
            this.requestedElapsed = requestedWhenElapsed;
            this.whenElapsed = requestedWhenElapsed;
            this.windowLength = windowLength;
            this.maxWhenElapsed = addClampPositive(requestedWhenElapsed, windowLength);
            this.repeatInterval = interval;
            this.operation = operation;
            this.listener = listener;
            this.listenerBinder = listenerBinder;
            this.listenerTag = listenerTag;
            this.flags = flags;
            this.alarmClock = alarmClock;
            this.uid = uid;
            this.packageName = packageName;
            this.sourcePackage = sourcePackage;
            this.creatorUid = creatorUid;
        }

        /** Alarm.matches(PendingIntent, IAlarmListener) */
        boolean matches(Object pi, Object recBinder) {
            return (operation != null)
                    ? operation.equals(pi)
                    : recBinder != null && listenerBinder.equals(recBinder);
        }

        /** Alarm.setPolicyElapsed(REQUESTER_POLICY_INDEX, ...) / updateWhenElapsed; true when changed. */
        boolean setRequestedElapsed(long elapsed) {
            long oldWhen = whenElapsed, oldMax = maxWhenElapsed;
            requestedElapsed = elapsed;
            whenElapsed = elapsed;
            maxWhenElapsed = Math.max(addClampPositive(elapsed, windowLength), whenElapsed);
            return oldWhen != whenElapsed || oldMax != maxWhenElapsed;
        }
    }

    private final Host host;
    private final Object mLock = new Object();
    /** LazyAlarmStore.mAlarms: sorted by whenElapsed, decreasing (the next alarm is last). */
    private final ArrayList<Alarm> mAlarms = new ArrayList<>();
    private static final Comparator<Alarm> sDecreasingTimeOrder =
            Comparator.comparingLong((Alarm a) -> a.whenElapsed).reversed();
    /** Listener alarms delivered and not yet completed (DeliveryTracker.mInFlight), with their timeouts. */
    private final ArrayList<Object> mInFlightListeners = new ArrayList<>();
    private final ArrayList<Object> mInFlightTimeouts = new ArrayList<>();
    private Object mNextAlarmClock;
    private long mLastTimeChangeClockTime;
    private long mLastTimeChangeRealtime;
    private final Set<String> said = new HashSet<>();
    private long mProcessBoundReportedAt = Long.MIN_VALUE;
    private int mProcessBoundSuppressed;

    public AlarmLogic(Host host) {
        this.host = host;
        mLastTimeChangeClockTime = host.currentTimeMillis();
        mLastTimeChangeRealtime = host.elapsedRealtime();
    }

    // ------------------------------------------------------------------ set

    public void set(String callingPackage, int type, long triggerAtTime, long windowLength, long interval,
            int flags, Object operation, Object listener, String listenerTag, boolean hasWorkSource,
            Object alarmClock) {
        final int callingUid = host.callingUid();
        final int callingUserId = callingUid / PER_USER_RANGE;

        // make sure the caller is not lying about which package should be blamed
        if (!isSameApp(callingPackage, callingUid, callingUserId)) {
            throw new SecurityException("Package " + callingPackage
                    + " does not belong to the calling uid " + callingUid);
        }
        // Repeating alarms must use PendingIntent, not direct listener
        if (interval != 0 && listener != null) {
            throw new IllegalArgumentException("Repeating alarms cannot use AlarmReceivers");
        }
        if (hasWorkSource) {
            host.enforcePermission(UPDATE_DEVICE_STATS, "AlarmManager.set");
        }
        if ((flags & FLAG_IDLE_UNTIL) != 0) {
            if (callingUid != SYSTEM_UID) {
                flags &= ~FLAG_IDLE_UNTIL;
            } else {
                windowLength = 0;
            }
        }
        // Remove flags reserved for the service.
        flags &= ~(FLAG_WAKE_FROM_IDLE | FLAG_ALLOW_WHILE_IDLE_UNRESTRICTED | FLAG_ALLOW_WHILE_IDLE_COMPAT);

        if (alarmClock != null) {
            flags |= FLAG_WAKE_FROM_IDLE;
            windowLength = 0;
        } else if (!hasWorkSource && (isCore(callingUid) || isPowerSaveUserExempt(callingUid))) {
            // (isSameApp(callingUid, mSystemUiUid): there is no Android SystemUI package here.)
            flags |= FLAG_ALLOW_WHILE_IDLE_UNRESTRICTED;
            flags &= ~(FLAG_ALLOW_WHILE_IDLE | FLAG_PRIORITIZE);
        }

        final boolean allowWhileIdle = (flags & FLAG_ALLOW_WHILE_IDLE) != 0;
        final boolean exact = (windowLength == 0);

        if ((flags & FLAG_PRIORITIZE) != 0) {
            host.enforcePermission(SCHEDULE_PRIORITIZED_ALARM, "AlarmManager.setPrioritized");
            // The API doesn't allow using both together.
            flags &= ~FLAG_ALLOW_WHILE_IDLE;
        } else if (exact || allowWhileIdle) {
            // The doze quota bits (FLAG_ALLOW_WHILE_IDLE_COMPAT) are not modelled: nothing here
            // idles.  The permission decision is AOSP's.
            final boolean needsPermission = isExactAlarmChangeEnabled() && listener == null && exact;
            if (needsPermission
                    && !hasUseExactAlarmInternal(callingUid)
                    && !hasScheduleExactAlarmInternal(callingUid)
                    && !isExemptFromExactAlarmPermission(callingUid)) {
                throw new SecurityException("Caller " + callingPackage + " needs to hold "
                        + SCHEDULE_EXACT_ALARM + " or " + USE_EXACT_ALARM + " to set exact alarms.");
            }
        }
        if (exact) {
            // An exact alarm cannot be batched with other alarms.
            flags |= FLAG_STANDALONE;
        }
        setImpl(type, triggerAtTime, windowLength, interval, operation, listener, listenerTag, flags,
                alarmClock, callingUid, callingPackage);
    }

    private void setImpl(int type, long triggerAtTime, long windowLength, long interval, Object operation,
            Object listener, String listenerTag, int flags, Object alarmClock, int callingUid,
            String callingPackage) {
        if ((operation == null && listener == null) || (operation != null && listener != null)) {
            // AOSP: "previous releases failed silently here, so we are continuing to do the same"
            host.log("Alarms must either supply a PendingIntent or an AlarmReceiver");
            return;
        }
        if (interval > 0 && interval < MIN_INTERVAL) {
            host.log("Suspiciously short interval " + interval + " millis; expanding to "
                    + (MIN_INTERVAL / 1000) + " seconds");
            interval = MIN_INTERVAL;
        } else if (interval > MAX_INTERVAL) {
            host.log("Suspiciously long interval " + interval + " millis; clamping");
            interval = MAX_INTERVAL;
        }
        if (type < RTC_WAKEUP || type > ELAPSED_REALTIME) {
            throw new IllegalArgumentException("Invalid alarm type " + type);
        }
        if (triggerAtTime < 0) {
            host.log("Invalid alarm trigger time! " + triggerAtTime + " from uid=" + callingUid);
            triggerAtTime = 0;
        }

        final long nowElapsed = host.elapsedRealtime();
        final long nominalTrigger = convertToElapsed(triggerAtTime, type);
        // Try to prevent spamming by making sure apps aren't firing alarms in the immediate future
        final long minTrigger = nowElapsed + (isCore(callingUid) ? 0L : MIN_FUTURITY);
        final long triggerElapsed = Math.max(minTrigger, nominalTrigger);

        final long maxElapsed;
        if (windowLength == 0) {
            maxElapsed = triggerElapsed;
        } else if (windowLength < 0) {
            maxElapsed = maxTriggerTime(nowElapsed, triggerElapsed, interval);
            // Fix this window in place, so that as time approaches we don't collapse it.
            windowLength = maxElapsed - triggerElapsed;
        } else {
            // The window was explicitly requested. Snap it to allowable limits.
            final long minAllowedWindow = getMinimumAllowedWindow(nowElapsed, triggerElapsed);
            if (windowLength > INTERVAL_DAY) {
                host.log("Window length " + windowLength + "ms too long; limiting to 1 day");
                windowLength = INTERVAL_DAY;
            } else if ((flags & FLAG_PRIORITIZE) == 0 && windowLength < minAllowedWindow) {
                if (!isExemptFromExactAlarmPermission(callingUid)
                        && host.targetSdkVersion() >= S) {   // ENFORCE_MINIMUM_WINDOW_ON_INEXACT_ALARMS
                    host.log("Window length " + windowLength + "ms too short; expanding to "
                            + minAllowedWindow + "ms.");
                    windowLength = minAllowedWindow;
                }
            }
            maxElapsed = triggerElapsed + windowLength;
        }
        final Object listenerBinder = listener != null ? host.listenerBinder(listener) : null;
        final String sourcePackage = operation != null ? host.creatorPackage(operation) : callingPackage;
        final int creatorUid = operation != null ? host.creatorUid(operation) : callingUid;
        List<Object> unwatch = new ArrayList<>();
        boolean clockChanged;
        synchronized (mLock) {
            if (mAlarms.size() >= MAX_ALARMS_PER_UID) {
                final String errorMsg = "Maximum limit of concurrent alarms " + MAX_ALARMS_PER_UID
                        + " reached for uid: " + IncomingUser.formatUid(callingUid)
                        + ", callingPackage: " + callingPackage;
                host.log(errorMsg);
                if (callingUid != SYSTEM_UID) {
                    throw new IllegalStateException(errorMsg);
                }
            }
            Alarm a = new Alarm(type, triggerAtTime, triggerElapsed, maxElapsed - triggerElapsed, interval,
                    operation, listener, listenerBinder, listenerTag, flags, alarmClock, callingUid,
                    callingPackage, sourcePackage, creatorUid);
            if (mAlarms.isEmpty()) {
                // No timer ran while nothing was held: take the clock baseline afresh, so that a
                // drift accumulated meanwhile is not read as a time change at the next check.
                mLastTimeChangeClockTime = host.currentTimeMillis();
                mLastTimeChangeRealtime = host.elapsedRealtime();
            }
            // setImplLocked: the alarm with the same PendingIntent / listener is replaced
            removeLocked(alarm -> alarm.matches(operation, listenerBinder), unwatch);
            mAlarms.add(insertionIndex(a), a);
            clockChanged = afterChangeLocked();
        }
        finishChange(unwatch, operation, clockChanged);
        reportProcessBound(type);
    }

    // ------------------------------------------------------------------ remove

    public void remove(Object operation, Object listener) {
        if (operation == null && listener == null) {
            host.log("remove() with no intent or listener");
            return;
        }
        final Object binder = listener != null ? host.listenerBinder(listener) : null;
        removeMatching(alarm -> alarm.matches(operation, binder));
    }

    public void removeAll(String callingPackage) {
        final int callingUid = host.callingUid();
        if (callingUid == SYSTEM_UID) {
            host.log("Attempt to remove all alarms from the system uid package: " + callingPackage);
            return;
        }
        if (callingUid != host.packageUidAsUser(callingPackage, callingUid / PER_USER_RANGE)) {
            throw new SecurityException("Package " + callingPackage
                    + " does not belong to the calling uid " + callingUid);
        }
        removeMatching(a -> callingPackage.equals(a.sourcePackage) && a.creatorUid == callingUid);
    }

    /** PendingIntentController cancel -> AlarmManagerInternal.remove(pi) (REMOVE_FOR_CANCELED). */
    public void onOperationCancelled(Object operation) {
        removeMatching(a -> a.matches(operation, null));
    }

    private void removeMatching(java.util.function.Predicate<Alarm> which) {
        List<Object> unwatch = new ArrayList<>();
        boolean clockChanged;
        synchronized (mLock) {
            if (!removeLocked(which, unwatch)) return;
            clockChanged = afterChangeLocked();
        }
        finishChange(unwatch, null, clockChanged);
    }

    /** removeAlarmsInternalLocked over the store; true when something was removed. */
    private boolean removeLocked(java.util.function.Predicate<Alarm> which, List<Object> unwatch) {
        boolean removed = false;
        for (int i = mAlarms.size() - 1; i >= 0; i--) {
            Alarm a = mAlarms.get(i);
            if (which.test(a)) {
                mAlarms.remove(i);
                if (a.operation != null) unwatch.add(a.operation);
                removed = true;
            }
        }
        return removed;
    }

    // ------------------------------------------------------------------ delivery

    /** The timer fired (or a re-check slice ended): AlarmThread loop body. */
    public void onTimer() {
        final ArrayList<Alarm> triggerList = new ArrayList<>();
        final List<Object> unwatch = new ArrayList<>();
        final List<Object> watch = new ArrayList<>();
        boolean clockChanged;
        boolean timeShifted;
        synchronized (mLock) {
            timeShifted = checkTimeChangeLocked();
            final long nowElapsed = host.elapsedRealtime();
            for (Alarm alarm : removePendingAlarmsLocked(nowElapsed)) {
                alarm.count = 1;
                if (alarm.operation != null) unwatch.add(alarm.operation);
                triggerList.add(alarm);
                // Recurring alarms may have passed several intervals; pass the trigger count.
                if (alarm.repeatInterval > 0) {
                    alarm.count += (nowElapsed - alarm.requestedElapsed) / alarm.repeatInterval;
                    final long delta = alarm.count * alarm.repeatInterval;
                    final long nextElapsed = alarm.requestedElapsed + delta;
                    final long nextMaxElapsed = maxTriggerTime(nowElapsed, nextElapsed, alarm.repeatInterval);
                    Alarm next = new Alarm(alarm.type, alarm.origWhen + delta, nextElapsed,
                            nextMaxElapsed - nextElapsed, alarm.repeatInterval, alarm.operation, null, null,
                            null, alarm.flags, alarm.alarmClock, alarm.uid, alarm.packageName,
                            alarm.sourcePackage, alarm.creatorUid);
                    removeLocked(a -> a.matches(next.operation, null), unwatch);
                    mAlarms.add(insertionIndex(next), next);
                    watch.add(next.operation);
                }
            }
            // Dispatch order within one package: requested delivery time (mAlarmDispatchComparator).
            Collections.sort(triggerList, Comparator.comparingLong(a -> a.requestedElapsed));
            clockChanged = afterChangeLocked();
        }
        for (Object op : unwatch) {
            if (!watch.contains(op)) host.unwatchCancel(op);
        }
        if (timeShifted) {
            partialOnce("time-change", "a wall-clock change is noticed at the next timer check (at most "
                    + "the re-check slice later), not from a kernel time-change event; RTC alarms are "
                    + "re-evaluated then");
        }
        if (clockChanged) host.nextAlarmClockChanged();
        for (Alarm alarm : triggerList) {
            deliver(alarm);
        }
    }

    /** DeliveryTracker.deliverLocked */
    private void deliver(Alarm alarm) {
        if (alarm.operation != null) {
            if (!host.sendOperation(alarm.operation, alarm.count)) {
                if (alarm.repeatInterval > 0) {
                    // This IntentSender is no longer valid, but this is a repeating alarm, so toss it
                    removeMatching(a -> a.matches(alarm.operation, null));
                }
            }
            return;
        }
        // In flight before doAlarm (AOSP delivers under mLock, so alarmComplete waits for it): a listener on a
        // direct executor completes inside doAlarm, and must find the alarm in flight.
        final Object who = alarm.listenerBinder;
        final Object timeout = host.postDelayed(() -> listenerTimedOut(who), LISTENER_TIMEOUT);
        synchronized (mLock) {
            mInFlightListeners.add(who);
            mInFlightTimeouts.add(timeout);
        }
        if (!host.deliverListener(alarm.listener)) {
            // undeliverable: no timeout, nothing in flight
            boolean held;
            synchronized (mLock) {
                int i = mInFlightTimeouts.indexOf(timeout);
                held = i >= 0;
                if (held) {
                    mInFlightListeners.remove(i);
                    mInFlightTimeouts.remove(i);
                }
            }
            if (held) host.cancel(timeout);
        }
    }

    /** DeliveryTracker.alarmComplete(IBinder who) */
    public void alarmComplete(Object who) {
        if (who == null) {
            host.log("Invalid alarmComplete: uid=" + host.callingUid());
            return;
        }
        Object timeout = null;
        synchronized (mLock) {
            int i = mInFlightListeners.indexOf(who);
            if (i >= 0) {
                mInFlightListeners.remove(i);
                timeout = mInFlightTimeouts.remove(i);
            }
        }
        if (timeout != null) host.cancel(timeout);
    }

    /** DeliveryTracker.alarmTimedOut */
    void listenerTimedOut(Object who) {
        synchronized (mLock) {
            int i = mInFlightListeners.indexOf(who);
            if (i < 0) {
                host.log("Spurious timeout of listener " + who);
                return;
            }
            mInFlightListeners.remove(i);
            mInFlightTimeouts.remove(i);
        }
        host.log("Alarm listener " + who + " timed out in delivery");
    }

    /** Listener alarms delivered whose completion has not been reported (for tests and dumps). */
    public int inFlightCount() {
        synchronized (mLock) {
            return mInFlightListeners.size();
        }
    }

    /** LazyAlarmStore.removePendingAlarms */
    private ArrayList<Alarm> removePendingAlarmsLocked(long nowElapsed) {
        final ArrayList<Alarm> pending = new ArrayList<>();
        boolean sendWakeups = false;
        boolean standalonesOnly = false;
        for (int i = mAlarms.size() - 1; i >= 0; i--) {
            final Alarm alarm = mAlarms.get(i);
            if (alarm.whenElapsed > nowElapsed) {
                break;
            }
            mAlarms.remove(i);
            pending.add(alarm);
            if (alarm.wakeup && alarm.maxWhenElapsed <= nowElapsed + ALARM_DEADLINE_SLOP) {
                sendWakeups = true;
            }
            if ((alarm.flags & FLAG_STANDALONE) != 0) {
                standalonesOnly = true;
            }
        }
        final ArrayList<Alarm> toSend = new ArrayList<>();
        for (int i = pending.size() - 1; i >= 0; i--) {
            final Alarm pendingAlarm = pending.get(i);
            if (!sendWakeups && pendingAlarm.wakeup) {
                continue;
            }
            if (standalonesOnly && (pendingAlarm.flags & FLAG_STANDALONE) == 0) {
                continue;
            }
            pending.remove(i);
            toSend.add(pendingAlarm);
        }
        // Perhaps some alarms could not be sent right now. Adding them back for later.
        for (Alarm a : pending) {
            mAlarms.add(insertionIndex(a), a);
        }
        return toSend;
    }

    /** LazyAlarmStore.getNextDeliveryTime (0 = none) */
    private long nextDeliveryTimeLocked() {
        final int n = mAlarms.size();
        if (n == 0) return 0;
        long nextDelivery = mAlarms.get(n - 1).maxWhenElapsed;
        for (int i = n - 2; i >= 0; i--) {
            final Alarm a = mAlarms.get(i);
            if (a.whenElapsed > nextDelivery) break;
            nextDelivery = Math.min(nextDelivery, a.maxWhenElapsed);
        }
        return nextDelivery;
    }

    /** LazyAlarmStore.getNextWakeupDeliveryTime (0 = none) */
    private long nextWakeupDeliveryTimeLocked() {
        long nextWakeup = 0;
        for (int i = mAlarms.size() - 1; i >= 0; i--) {
            final Alarm a = mAlarms.get(i);
            if (!a.wakeup) continue;
            if (nextWakeup == 0) {
                nextWakeup = a.maxWhenElapsed;
            } else {
                if (a.whenElapsed > nextWakeup) break;
                nextWakeup = Math.min(nextWakeup, a.maxWhenElapsed);
            }
        }
        return nextWakeup;
    }

    /** rescheduleKernelAlarmsLocked + updateNextAlarmClockLocked; true when the next alarm clock changed. */
    private boolean afterChangeLocked() {
        long wake = nextWakeupDeliveryTimeLocked();
        long any = nextDeliveryTimeLocked();
        long next = Long.MAX_VALUE;
        if (wake != 0) next = wake;
        if (any != 0) next = Math.min(next, any);
        host.setTimer(next);
        return updateNextAlarmClockLocked();
    }

    private void finishChange(List<Object> unwatch, Object watch, boolean clockChanged) {
        for (Object op : unwatch) {
            if (op != watch) host.unwatchCancel(op);
        }
        if (watch != null) host.watchCancel(watch);
        if (clockChanged) host.nextAlarmClockChanged();
    }

    /** updateNextAlarmClockLocked for this process's user. */
    private boolean updateNextAlarmClockLocked() {
        Object next = null;
        // asList(): increasing delivery order
        for (int i = mAlarms.size() - 1; i >= 0; i--) {
            Alarm a = mAlarms.get(i);
            if (a.alarmClock == null) continue;
            if (next == null) {
                next = a.alarmClock;
            } else if (a.alarmClock.equals(mNextAlarmClock)
                    && host.alarmClockTriggerTime(mNextAlarmClock) <= host.alarmClockTriggerTime(next)) {
                // same/earlier time and it's the one we cited before, so stick with it
                next = mNextAlarmClock;
            }
        }
        if (Objects.equals(next, mNextAlarmClock)) return false;
        mNextAlarmClock = next;
        return true;
    }

    /** AlarmThread TIME_CHANGED: an RTC shift of at least 1 s re-evaluates RTC alarms. */
    private boolean checkTimeChangeLocked() {
        final long nowRtc = host.currentTimeMillis();
        final long nowElapsed = host.elapsedRealtime();
        final long expectedClockTime = mLastTimeChangeClockTime + (nowElapsed - mLastTimeChangeRealtime);
        if (nowRtc >= expectedClockTime - TIME_CHANGE_SLOP && nowRtc <= expectedClockTime + TIME_CHANGE_SLOP) {
            return false;
        }
        host.log("Time changed by " + (nowRtc - expectedClockTime) + " ms; re-evaluating RTC alarms");
        // reevaluateRtcAlarms: restoreRequestedTime for every RTC alarm
        boolean changed = false;
        for (Alarm a : mAlarms) {
            if (isRtc(a.type)) {
                changed |= a.setRequestedElapsed(convertToElapsed(a.origWhen, a.type));
            }
        }
        if (changed) {
            Collections.sort(mAlarms, sDecreasingTimeOrder);
        }
        mLastTimeChangeClockTime = nowRtc;
        mLastTimeChangeRealtime = nowElapsed;
        return true;
    }

    private int insertionIndex(Alarm a) {
        int index = Collections.binarySearch(mAlarms, a, sDecreasingTimeOrder);
        return index < 0 ? -index - 1 : index;
    }

    // ------------------------------------------------------------------ queries

    public boolean canScheduleExactAlarms(String packageName) {
        final int callingUid = host.callingUid();
        final int userId = callingUid / PER_USER_RANGE;
        if (!isSameApp(packageName, callingUid, userId)) {
            throw new SecurityException("Uid " + callingUid
                    + " cannot query canScheduleExactAlarms for package " + packageName);
        }
        if (!isExactAlarmChangeEnabled()) {
            return true;
        }
        final int packageUid = host.packageUidAsUser(packageName, userId);
        return isExemptFromExactAlarmPermission(packageUid)
                || hasScheduleExactAlarmInternal(packageUid)
                || hasUseExactAlarmInternal(packageUid);
    }

    public boolean hasScheduleExactAlarm(String packageName, int userId) {
        final int callingUid = host.callingUid();
        if (callingUid / PER_USER_RANGE != userId) {
            host.enforcePermission(INTERACT_ACROSS_USERS_FULL, "hasScheduleExactAlarm");
        }
        final int uid = host.packageUidAsUser(packageName, userId);
        if (callingUid != uid && !isCore(callingUid)) {
            throw new SecurityException("Uid " + callingUid
                    + " cannot query hasScheduleExactAlarm for package " + packageName);
        }
        return (uid > 0) && hasScheduleExactAlarmInternal(uid);
    }

    /** getNextWakeFromIdleTimeImpl: the earliest FLAG_WAKE_FROM_IDLE alarm, else Long.MAX_VALUE. */
    public long getNextWakeFromIdleTime() {
        long next = Long.MAX_VALUE;
        synchronized (mLock) {
            for (Alarm a : mAlarms) {
                if ((a.flags & FLAG_WAKE_FROM_IDLE) != 0) next = Math.min(next, a.whenElapsed);
            }
        }
        partialOnce("system-wide", "getNextAlarmClock / getNextWakeFromIdleTime see this app's alarm clocks "
                + "only; other apps' (and the OH clock's) alarms are not visible");
        return next;
    }

    /** getNextAlarmClock(userId): handleIncomingUser(allowAll=false, ALLOW_NON_FULL), then the user's next. */
    public Object getNextAlarmClock(int userId) {
        int target = IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission,
                "getNextAlarmClock");
        partialOnce("system-wide", "getNextAlarmClock / getNextWakeFromIdleTime see this app's alarm clocks "
                + "only; other apps' (and the OH clock's) alarms are not visible");
        if (target != host.userId()) {
            partialOnce("other-user", "getNextAlarmClock for user " + target
                    + ": another user's alarms live in other processes - null (no alarm clock)");
            return null;
        }
        synchronized (mLock) {
            return mNextAlarmClock;
        }
    }

    /** After the generated SET_TIME check: the OH wall clock cannot be set from an app process. */
    public boolean setTime(long millis) {
        throw unsupported("setTime", "the OH system clock cannot be set from an app process");
    }

    /** After the generated SET_TIME_ZONE check; an empty id is ignored as setTimeZoneImpl does. */
    public void setTimeZone(String tz) {
        if (tz == null || tz.isEmpty()) return;
        throw unsupported("setTimeZone", "the OH system time zone cannot be set from an app process");
    }

    /** After the generated DUMP check. */
    public int getConfigVersion() {
        return CONFIG_VERSION;
    }

    public long getPrioritizedAlarmDelay() {
        return PRIORITY_ALARM_DELAY;
    }

    /** Alarms held (for tests and dumps). */
    public int size() {
        synchronized (mLock) {
            return mAlarms.size();
        }
    }

    // ------------------------------------------------------------------ permission internals

    /** CompatChanges REQUIRE_EXACT_ALARM_PERMISSION (enabled since S). */
    private boolean isExactAlarmChangeEnabled() {
        return host.targetSdkVersion() >= S;
    }

    /** hasUseExactAlarmInternal: ENABLE_USE_EXACT_ALARM (since T) and USE_EXACT_ALARM granted. */
    private boolean hasUseExactAlarmInternal(int uid) {
        return host.targetSdkVersion() >= TIRAMISU && host.hasPermission(USE_EXACT_ALARM);
    }

    /** hasScheduleExactAlarmInternal */
    private boolean hasScheduleExactAlarmInternal(int uid) {
        if (!host.requestsPermission(SCHEDULE_EXACT_ALARM)) {
            return false;   // not in mExactAlarmCandidates
        }
        if (!isExactAlarmChangeEnabled()) {
            return false;
        }
        if (host.targetSdkVersion() >= TIRAMISU) {   // SCHEDULE_EXACT_ALARM_DENIED_BY_DEFAULT
            return host.hasPermission(SCHEDULE_EXACT_ALARM);
        }
        // Compatibility permission check for older apps.
        final int mode = host.scheduleExactAlarmOpMode();
        return mode == MODE_DEFAULT || mode == MODE_ALLOWED;
    }

    /** isExemptFromExactAlarmPermissionNoLock: core uid or on the power-save allowlist. */
    private boolean isExemptFromExactAlarmPermission(int uid) {
        return isCore(uid) || contains(host.powerSaveAllowlistAppIds(), uid % PER_USER_RANGE);
    }

    private boolean isPowerSaveUserExempt(int uid) {
        return contains(host.powerSaveUserAllowlistAppIds(), uid % PER_USER_RANGE);
    }

    /**
     * PackageManagerInternal.isSameApp(packageName, 0, callingUid, userId): the package's uid in userId and the
     * caller are the same app (UserHandle.isSameApp compares app ids); a package not installed there (-1) is not.
     */
    private boolean isSameApp(String packageName, int callingUid, int userId) {
        if (packageName == null) return false;
        final int uid = host.packageUidAsUser(packageName, userId);
        return uid >= 0 && uid % PER_USER_RANGE == callingUid % PER_USER_RANGE;
    }

    // ------------------------------------------------------------------ helpers

    /** Every set: the alarm lives as long as this process.  First report, then at most once per interval. */
    private void reportProcessBound(int type) {
        final long now = host.elapsedRealtime();
        String line = null;
        synchronized (said) {
            if (mProcessBoundReportedAt == Long.MIN_VALUE
                    || now - mProcessBoundReportedAt >= PROCESS_BOUND_REPORT_INTERVAL) {
                line = "[PARTIAL] alarm S5 - alarm will not fire after the process dies (held in-process; "
                        + "no OH timer bridge)" + (mProcessBoundSuppressed > 0
                        ? "; " + mProcessBoundSuppressed + " more set(s) since the last report" : "");
                mProcessBoundReportedAt = now;
                mProcessBoundSuppressed = 0;
            } else {
                mProcessBoundSuppressed++;
            }
        }
        if (line != null) host.logPartial(line);
        if (type == RTC_WAKEUP || type == ELAPSED_REALTIME_WAKEUP) {
            partialOnce("wakeup", "a *_WAKEUP alarm does not wake a suspended device: it is delivered once the "
                    + "device is awake (AOSP's own behaviour without the kernel alarm driver, AlarmHandler "
                    + "ALARM_EVENT)");
        }
    }

    private UnsupportedOperationException unsupported(String what, String why) {
        partialOnce("unsupported:" + what, what + ": " + why + " - UnsupportedOperationException");
        return new UnsupportedOperationException("alarm: " + what + " is not available here (" + why + ")");
    }

    private void partialOnce(String key, String message) {
        synchronized (said) {
            if (!said.add(key)) return;
        }
        host.logPartial("[PARTIAL] alarm S5 - " + message);
    }

    private long convertToElapsed(long when, int type) {
        if (isRtc(type)) {
            when -= host.currentTimeMillis() - host.elapsedRealtime();
        }
        return when;
    }

    static boolean isRtc(int type) {
        return type == RTC || type == RTC_WAKEUP;
    }

    /** UserHandle.isCore */
    static boolean isCore(int uid) {
        return uid >= 0 && uid % PER_USER_RANGE < FIRST_APPLICATION_UID;
    }

    /** AMS.getMinimumAllowedWindow */
    static long getMinimumAllowedWindow(long nowElapsed, long triggerElapsed) {
        final long futurity = triggerElapsed - nowElapsed;
        return Math.min((long) (futurity * 0.75), MIN_WINDOW);
    }

    /** AMS.maxTriggerTime */
    static long maxTriggerTime(long now, long triggerAtTime, long interval) {
        long futurity = (interval == 0) ? (triggerAtTime - now) : interval;
        if (futurity < MIN_FUZZABLE_INTERVAL) {
            futurity = 0;
        }
        long maxElapsed = addClampPositive(triggerAtTime, (long) (0.75 * futurity));
        // For non-repeating alarms, window is capped at a maximum of one hour from the requested time.
        if (interval == 0) {
            maxElapsed = Math.min(maxElapsed, addClampPositive(triggerAtTime, INTERVAL_HOUR));
        }
        return maxElapsed;
    }

    /** AMS.addClampPositive */
    static long addClampPositive(long val1, long val2) {
        long val = val1 + val2;
        if (val >= 0) {
            return val;
        } else if (val1 >= 0 && val2 >= 0) {
            return Long.MAX_VALUE;
        } else {
            return 0;
        }
    }

    private static boolean contains(int[] a, int v) {
        if (a == null) return false;
        for (int x : a) {
            if (x == v) return true;
        }
        return false;
    }
}
