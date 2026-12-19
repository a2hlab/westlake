/*
 * TaskRecord.java
 *
 * One Android task as the adapter holds it (Android_Task_InProcess_design 5.1):
 * one OH ability (the OH-launched root) == one OH SceneSession == one Android
 * task.  Activities started inside the task are created in-process and stacked
 * on top; OH only ever sees the root ability.
 *
 * Threading: the stack is mutated on the main looper (TaskLifecycleDriver,
 * InProcessActivityStarter on the starting thread) and read from window
 * callbacks on OH binder threads, so every stack access goes through the
 * synchronized helpers below.  The driver's step bookkeeping (pending* /
 * drawWait* fields) is main-looper confined.
 *
 * T2 adds the stack queries of AOSP Task.performClearTop /
 * moveActivityToFront / findActivityInHistory (design 3.1, 5.2) and the
 * "instantiated below" lookup that skips startActivities deferred records.
 *
 * T3a (design 5.10) adds the Task identity that ActivityStarter's task reuse
 * and the task queries read: the base intent with realActivity /
 * origActivity (Task.setIntent), rootAffinity (set once, as AOSP), the last
 * active time (Task.touchActiveTime), the component of the OH root ability
 * (what OH StartAbility names to bring the task to the front), the record
 * pushed while the task is being brought to the front, and the cached
 * IAppTask binder.
 */
package adapter.activity;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.os.IBinder;
import android.os.SystemClock;

import java.util.ArrayList;
import java.util.List;

public final class TaskRecord {

    /** The OH lifecycle acknowledgement the driver still owes for this task. */
    public enum OhAck { NONE, FOREGROUND, BACKGROUND, INITIAL }

    /** Android task id: the root session's persistentId (lazy, see resolveTaskId); -1 unknown. */
    volatile int taskId = -1;
    /** Root window persistentId once the session is connected; -1 until then. */
    volatile int sessionId = -1;
    /** OH ability token of the task root; all OH acks / requests for the task use it. */
    final long rootOhToken;
    /** Android token of the OH-launched root, kept even after that Activity is destroyed. */
    final IBinder originalRootToken;
    /**
     * Component of the OH root ability (never changes, even when the task is
     * cleared): OH StartAbility of it brings the task's session to the front
     * (design 8 V1 / V3, SINGLETON reuse).
     */
    final ComponentName ohRootComponent;

    // ---- Task identity (AOSP Task.setIntent / touchActiveTime), T3a ----
    /** Task.intent: the intent of the record that rooted (or re-rooted) the task. */
    volatile Intent baseIntent;
    /** Task.realActivity: the root component (an alias resolves to its target). */
    volatile ComponentName realActivity;
    /** Task.origActivity: the alias component when the root was started through one. */
    volatile ComponentName origActivity;
    /** Task.rootAffinity: the root's taskAffinity, set once when the task is created. */
    volatile String rootAffinity;
    /** Task.lastActiveTime (SystemClock.elapsedRealtime): OH foreground / new top. */
    volatile long lastActiveTime;
    /**
     * Record pushed (deferred) while the task is being brought to the front
     * by OH StartAbility of its root; the driver starts it on the next OH
     * FOREGROUND.  Null when nothing waits.
     */
    volatile TaskActivityRecord pendingFrontStart;
    /** IAppTask binder of this task (AdapterTaskManager.appTaskOf), created lazily. */
    volatile AdapterAppTask appTask;

    /** Bottom -> top. */
    private final ArrayList<TaskActivityRecord> stack = new ArrayList<>();

    /** An Activity was started in-process into this task; from then on the driver owns it. */
    volatile boolean inProcess;
    /** Last OH session-level state: FOREGROUND (true) / BACKGROUND (false). */
    volatile boolean ohForeground;
    volatile OhAck pendingOhAck = OhAck.NONE;
    /** Who answers OH's cold-start FOREGROUND (first-frame gate or, after a takeover, the driver), exactly once. */
    final ColdStartAck coldStartAck = new ColdStartAck();
    /** OH sent INITIAL (terminate) for the root ability. */
    volatile boolean ohTerminating;
    /**
     * The task's last live Activity finished (TaskLifecycleDriver.doFinish, the "finish last" case): the OH ability
     * is being terminated, but OH's INITIAL (ohTerminating) only comes later.  From the finish on the task takes no
     * Activity -- AOSP marks the record finishing at once, and RootWindowContainer.findTask skips a task without a
     * non-finishing Activity, so a NEW_TASK start right after the finish gets a task of its own (GitHub: MainActivity
     * finishes, then starts its sign-in with NEW_TASK; reused into this task, its window had no session to join and
     * got ADD_INVALID_DISPLAY -- T19 / westlake 6b1dcd5).  Enforced where records enter a task:
     * InProcessActivityStarter.startIntoTask pushes nothing into such a task, TaskLifecycleDriver's clear-task and
     * fallback starts drop the start; an OH FOREGROUND before INITIAL (moveTaskToFront, an isNewWant re-launch) does
     * not revive the finished Activity.  Set at the finish request (TaskLifecycleDriver.finish, also off the main
     * looper) and again in doFinish; cleared only when the task is not ending after all -- both terminate routes
     * refused (the OH ability stays) or the finish was not the last -- so a live task is never kept out for good.
     * Written by requestFinishIfLast only, on this object's monitor; the calling-thread starts push through
     * pushUnlessEnding / pushAllUnlessEnding on the same monitor, so a start racing the finish is either pushed first
     * (the finish is then not the last) or refused.
     */
    volatile boolean finishRequested;
    /** Android has accepted a deferred finish; refuse reuse even if OH refuses its close. */
    volatile boolean finishWasDeferred;
    /** Exact OH foreground Wants awaiting a live resume in the target task. */
    final java.util.concurrent.ArrayBlockingQueue<String> pendingTrampolineLaunchIds =
            new java.util.concurrent.ArrayBlockingQueue<>(32);
    /**
     * T19-B4 (review ds-204-r2 B2): doFinish's "finish last" case had its terminate accepted (one of the two routes
     * answered rc 0).  The finish is then done: a second finish of the same record (Activity.finish() twice; AOSP's
     * second finishActivity is a no-op on a finishing record) is ignored, instead of terminating again -- a second
     * terminate on a terminating session is refused, and that refusal must not clear finishRequested.  Never cleared:
     * an accepted terminate is taken to end the ability (OH's INITIAL follows); bounding it is T27.
     */
    volatile boolean terminateRequested;
    /** INITIAL already acknowledged to OH. */
    volatile boolean initialAcked;
    /** The OH root token died (death recipient): no further OH calls with it. */
    volatile boolean ohDead;
    /** AdapterTaskManager.dropTask already ran for this task (driver dedup). */
    volatile boolean dropped;
    /** Window currently receiving the session's input (-1 = the session's own window). */
    volatile int inputTargetWindowId = -1;
    /** Activity whose main window connected the OH session. */
    volatile IBinder rootWindowToken;
    /** That window was removed while the session stayed connected for the rest of the stack. */
    volatile boolean rootWindowGone;

    // ---- TaskLifecycleDriver step state (main looper only) ----
    /** Continuation waiting for activityPaused(pendingPauseToken), with its timeout. */
    Runnable pendingContinuation;
    boolean pendingOhStart;
    Runnable finishAfterPause;
    Runnable pendingTimeout;
    IBinder pendingPauseToken;
    String pendingWhat;
    /** Actions waiting for drawWaitFor's first frame, with the fallback timer. */
    TaskActivityRecord drawWaitFor;
    final ArrayList<Runnable> drawWaitActions = new ArrayList<>();
    Runnable drawWaitTimeout;
    /** Fallback timer of the owed OH acknowledgement. */
    Runnable ohAckTimeout;

    TaskRecord(long rootOhToken, IBinder originalRootToken, ComponentName ohRootComponent) {
        this.rootOhToken = rootOhToken;
        this.originalRootToken = originalRootToken;
        this.ohRootComponent = ohRootComponent;
    }

    // ---------------- task identity (T3a) ----------------

    /**
     * AOSP Task.setIntent(Intent, ActivityInfo): base intent (selector and
     * source bounds dropped), realActivity / origActivity (alias -> target);
     * rootAffinity only the first time, as AOSP ("we don't want it changing
     * after initially set").
     */
    synchronized void setBase(Intent intent, ActivityInfo info) {
        boolean first = baseIntent == null && realActivity == null;
        Intent copy = intent == null ? null : new Intent(intent);
        if (copy != null) {
            copy.setSelector(null);
            copy.setSourceBounds(null);
        }
        ComponentName cn = copy != null ? copy.getComponent() : null;
        if (cn == null && info != null && info.name != null) {
            cn = new ComponentName(packageOf(info), info.name);
            if (copy != null) copy.setComponent(cn);
        }
        if (info != null && info.targetActivity != null) {
            realActivity = new ComponentName(packageOf(info), info.targetActivity);
            origActivity = cn;
        } else {
            realActivity = cn;
            origActivity = null;
        }
        baseIntent = copy;
        if (first) {
            rootAffinity = info != null ? info.taskAffinity : null;
        }
    }

    /** IAppTask.setExcludeFromRecents (AppTaskImpl): the flag lives on the base intent. */
    synchronized void setExcludeFromRecents(boolean exclude) {
        Intent base = baseIntent;
        if (base == null) return;
        Intent copy = new Intent(base);
        if (exclude) {
            copy.addFlags(Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS);
        } else {
            copy.setFlags(copy.getFlags() & ~Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS);
        }
        baseIntent = copy;
    }

    boolean isExcludedFromRecents() {
        Intent base = baseIntent;
        return base != null
                && (base.getFlags() & Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS) != 0;
    }

    /** AOSP Task.touchActiveTime. */
    void touchActiveTime() {
        lastActiveTime = SystemClock.elapsedRealtime();
    }

    /** Task that can still take Activities: not dropped, not ending (finish of its last Activity included), something live in it. */
    boolean isUsable() {
        return !dropped && !finishRequested && !ohTerminating && !ohDead && effectiveTop() != null;
    }

    private static String packageOf(ActivityInfo info) {
        if (info.packageName != null) return info.packageName;
        return info.applicationInfo != null ? info.applicationInfo.packageName : null;
    }

    // ---------------- stack helpers (synchronized) ----------------

    synchronized void push(TaskActivityRecord r) {
        stack.add(r);
    }

    /**
     * T19-B4 (review Codex on 745b8af8, 1): the finish request's "is r the task's last live Activity" check and the
     * finishRequested write in one step, on the monitor every stack change takes -- so a concurrent start either
     * pushed before (r is not the last: no flag) or is refused by pushUnlessEnding after.
     *
     * @return whether r was the last live Activity (finishRequested is then set)
     */
    synchronized boolean requestFinishIfLast(TaskActivityRecord r) {
        if (!stack.contains(r) || !r.isLive() || liveCount() > 1) return false;
        finishRequested = true;
        return true;
    }

    /** Push r unless the task is ending (finishRequested / ohTerminating), atomically with requestFinishIfLast. */
    synchronized boolean pushUnlessEnding(TaskActivityRecord r) {
        if (finishRequested || ohTerminating) return false;
        stack.add(r);
        return true;
    }

    /** pushUnlessEnding for a startActivities fold: all records or none. */
    synchronized boolean pushAllUnlessEnding(java.util.List<TaskActivityRecord> rs) {
        if (finishRequested || ohTerminating) return false;
        stack.addAll(rs);
        return true;
    }

    synchronized boolean remove(TaskActivityRecord r) {
        return stack.remove(r);
    }

    synchronized int size() {
        return stack.size();
    }

    synchronized boolean isEmpty() {
        return stack.isEmpty();
    }

    synchronized boolean contains(TaskActivityRecord r) {
        return stack.contains(r);
    }

    synchronized TaskActivityRecord top() {
        return stack.isEmpty() ? null : stack.get(stack.size() - 1);
    }

    synchronized TaskActivityRecord bottom() {
        return stack.isEmpty() ? null : stack.get(0);
    }

    /** Topmost record that is not finishing / destroyed (the Activity the user sees). */
    synchronized TaskActivityRecord effectiveTop() {
        for (int i = stack.size() - 1; i >= 0; i--) {
            TaskActivityRecord r = stack.get(i);
            if (r.isLive()) return r;
        }
        return null;
    }

    /** Lowest record that is not finishing / destroyed (Task.getRootActivity). */
    synchronized TaskActivityRecord liveBottom() {
        for (int i = 0; i < stack.size(); i++) {
            TaskActivityRecord r = stack.get(i);
            if (r.isLive()) return r;
        }
        return null;
    }

    /** Record directly below {@code r} in the stack, or null. */
    synchronized TaskActivityRecord below(TaskActivityRecord r) {
        int i = stack.indexOf(r);
        return i > 0 ? stack.get(i - 1) : null;
    }

    /** Topmost live record below {@code r}, or null. */
    synchronized TaskActivityRecord liveBelow(TaskActivityRecord r) {
        int i = stack.indexOf(r);
        for (int j = i - 1; j >= 0; j--) {
            if (stack.get(j).isLive()) return stack.get(j);
        }
        return null;
    }

    /**
     * Topmost record below {@code r} that is instantiated in the client (skips
     * startActivities deferred records), whatever its state; null when none.
     * Without deferred records this is exactly below(r).
     */
    synchronized TaskActivityRecord instantiatedBelow(TaskActivityRecord r) {
        int i = stack.indexOf(r);
        for (int j = i - 1; j >= 0; j--) {
            if (!stack.get(j).deferred) return stack.get(j);
        }
        return null;
    }

    /**
     * Newest (topmost) live record of component {@code cn}, or null
     * (Task.findActivityInHistory / performClearTop search order).
     */
    synchronized TaskActivityRecord findNewestLive(ComponentName cn) {
        if (cn == null) return null;
        for (int i = stack.size() - 1; i >= 0; i--) {
            TaskActivityRecord r = stack.get(i);
            if (r.isLive() && r.isComponent(cn)) return r;
        }
        return null;
    }

    /** Live records above {@code r}, top-down (performClearTop finish order). */
    synchronized List<TaskActivityRecord> liveAbove(TaskActivityRecord r) {
        ArrayList<TaskActivityRecord> out = new ArrayList<>();
        int idx = stack.indexOf(r);
        if (idx < 0) return out;
        for (int i = stack.size() - 1; i > idx; i--) {
            TaskActivityRecord a = stack.get(i);
            if (a.isLive()) out.add(a);
        }
        return out;
    }

    /** Every live record, top-down (Task.performClearTask finish order). */
    synchronized List<TaskActivityRecord> liveTopDown() {
        ArrayList<TaskActivityRecord> out = new ArrayList<>();
        for (int i = stack.size() - 1; i >= 0; i--) {
            TaskActivityRecord a = stack.get(i);
            if (a.isLive()) out.add(a);
        }
        return out;
    }

    /**
     * Task.moveActivityToFront: move {@code r} to the stack top.  Returns true
     * when it actually moved (it was in the stack and not already on top).
     */
    synchronized boolean moveToTop(TaskActivityRecord r) {
        int idx = stack.indexOf(r);
        if (idx < 0 || idx == stack.size() - 1) return false;
        stack.remove(idx);
        stack.add(r);
        return true;
    }

    synchronized int liveCount() {
        int n = 0;
        for (int i = 0; i < stack.size(); i++) {
            if (stack.get(i).isLive()) n++;
        }
        return n;
    }

    /** Bottom -> top copy. */
    synchronized List<TaskActivityRecord> snapshot() {
        return new ArrayList<>(stack);
    }

    /**
     * Android task id = the root session's persistentId (SceneBoard
     * sessionAbilityMap_ key; design 8 V1).  Before the root window connects it
     * is asked from the native session table by the root's OH token.
     */
    int resolveTaskId() {
        int id = taskId;
        if (id > 0) return id;
        if (sessionId > 0) {
            taskId = sessionId;
            return sessionId;
        }
        try {
            int p = adapter.window.WindowSessionAdapter.persistentIdForOhToken(rootOhToken);
            if (p > 0) {
                taskId = p;
                return p;
            }
        } catch (Throwable ignored) {
            // native table unavailable: unknown, as before the task model
        }
        // The session table is filled by OH's FOREGROUND transaction, which can
        // reach this process after LaunchActivityItem already ran onCreate.
        // AOSP has the task id at onCreate, so ask OH AMS for the session of
        // the root ability (GetMissionIdByToken -> GetSessionIdByAbilityToken
        // under SceneBoard).
        try {
            int m = ActivityTaskManagerAdapter.missionIdForOhToken(rootOhToken);
            if (m > 0) {
                taskId = m;
                return m;
            }
        } catch (Throwable ignored) {
            // AMS unreachable: unknown
        }
        return -1;
    }

    @Override
    public synchronized String toString() {
        StringBuilder sb = new StringBuilder();
        sb.append("TaskRecord{taskId=").append(taskId)
          .append(" session=").append(sessionId)
          .append(" rootOh=0x").append(Long.toHexString(rootOhToken))
          .append(" real=").append(realActivity != null ? realActivity.getShortClassName() : null)
          .append(" aff=").append(rootAffinity)
          .append(" inProcess=").append(inProcess)
          .append(" ohFg=").append(ohForeground)
          .append(" ack=").append(pendingOhAck)
          .append(" terminating=").append(ohTerminating)
          .append(" finish=").append(finishRequested)
          .append(" termReq=").append(terminateRequested)
          .append(" inputTarget=").append(inputTargetWindowId)
          .append(" rootWindowGone=").append(rootWindowGone)
          .append(pendingFrontStart != null ? " pendingFront=" + pendingFrontStart.shortName() : "")
          .append(" stack=[");
        for (int i = 0; i < stack.size(); i++) {
            if (i > 0) sb.append(", ");
            sb.append(stack.get(i));
        }
        return sb.append("]}").toString();
    }
}
