/*
 * AdapterTaskManager.java
 *
 * In-process task table (Android_Task_InProcess_design 5.1, stage T1): the
 * part of ActivityTaskManagerService's task bookkeeping that the adapter plays
 * inside the App process.  One TaskRecord per OH-launched root ability; an
 * Activity started inside that task (InProcessActivityStarter) is stacked on it
 * and never reaches OH.
 *
 * A task whose `inProcess` flag never turned true is pure bookkeeping: every
 * existing (OH) code path keeps running unchanged for it.  Only once an
 * Activity has been started in-process do the activity/window adapters route
 * that task's tokens to TaskLifecycleDriver.
 *
 * T3a (design 5.10): the task identity (base intent, realActivity,
 * rootAffinity, lastActiveTime) is recorded at creation, and the table answers
 * ActivityStarter's reusable-task lookup (RootWindowContainer.FindTaskResult)
 * and the task queries (getTasks / getRecentTasks / getAppTasks) for the tasks
 * of this process.
 *
 * Window-domain callers (adapter.window) reach the task model only through the
 * public token-keyed queries below, so they never touch the records directly.
 *
 * Threading: lifecycle mutation happens on the main looper; the maps are
 * concurrent because window callbacks query them from OH binder threads.
 */
package adapter.activity;

import adapter.core.AdapterLog;
import adapter.core.OhTokenRegistry;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.net.Uri;
import android.os.IBinder;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.concurrent.ConcurrentHashMap;

public final class AdapterTaskManager {

    static final String TAG = "OH_Task";

    /** Verbose task diagnostics (dump on every change).  Switchable, never removed. */
    public static boolean DIAG = true;

    private static final AdapterTaskManager sInstance = new AdapterTaskManager();

    public static AdapterTaskManager getInstance() {
        return sInstance;
    }

    private final ConcurrentHashMap<IBinder, TaskActivityRecord> mRecords = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<IBinder, TaskRecord> mTaskByToken = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<Long, TaskRecord> mTaskByOhToken = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<Integer, TaskRecord> mTaskBySession = new ConcurrentHashMap<>();

    private AdapterTaskManager() {
        // removeByOhToken (OH death / clean) drops the task of a root that never
        // went in-process; adapter.core cannot import this package, hence the hook.
        OhTokenRegistry.setRemovalListener(this::onOhRecordRemoved);
    }

    // ==================== creation / lookup ====================

    /**
     * A new OH ability was launched (AppSchedulerBridge.doScheduleLaunchAbility,
     * right after acquireAndroidToken): it is the root of a new Android task.
     * The task identity (Task.setIntent: base intent, realActivity, rootAffinity)
     * comes from the root's ActivityInfo and launch Intent.  Idempotent for a
     * token that already roots a task.
     */
    public TaskRecord createTaskForRoot(IBinder token, long ohToken, ActivityInfo info, Intent intent) {
        if (token == null) return null;
        TaskRecord existing = mTaskByToken.get(token);
        if (existing != null) {
            if (DIAG) AdapterLog.i(TAG, "createTaskForRoot: token already roots " + existing);
            return existing;
        }
        TaskActivityRecord root = new TaskActivityRecord(token, info, intent,
                null /* OH launch: caller is in the Want */, true /* ownsOhToken */, -1);
        root.visible = true;
        TaskRecord task = new TaskRecord(ohToken, token, root.component());
        task.setBase(intent, info);
        task.touchActiveTime();
        task.push(root);
        mRecords.put(token, root);
        mTaskByToken.put(token, task);
        if (ohToken != 0L) mTaskByOhToken.put(ohToken, task);
        if (DIAG) AdapterLog.i(TAG, "task created for OH root " + root.shortName() + ": " + task);
        return task;
    }

    /** Index an in-process record (InProcessActivityStarter, before its launch). */
    void registerRecord(TaskRecord task, TaskActivityRecord rec) {
        mRecords.put(rec.token, rec);
        mTaskByToken.put(rec.token, task);
    }

    /** Forget a destroyed record; the original root keeps its task mapping (OH callbacks use it). */
    void forgetRecord(TaskRecord task, TaskActivityRecord rec) {
        mRecords.remove(rec.token, rec);
        if (rec.token != task.originalRootToken) {
            mTaskByToken.remove(rec.token, task);
        }
    }

    public TaskRecord taskOf(IBinder token) {
        return token == null ? null : mTaskByToken.get(token);
    }

    public TaskActivityRecord recordOf(IBinder token) {
        return token == null ? null : mRecords.get(token);
    }

    TaskRecord taskForOhToken(long ohToken) {
        return mTaskByOhToken.get(ohToken);
    }

    TaskRecord taskForSession(int sessionId) {
        return mTaskBySession.get(sessionId);
    }

    /** True when {@code token}'s task has gone in-process (the driver owns its lifecycle). */
    public boolean isInProcess(IBinder token) {
        TaskRecord t = taskOf(token);
        return t != null && t.inProcess;
    }

    TaskRecord inProcessTaskOf(IBinder token) {
        TaskRecord t = taskOf(token);
        return (t != null && t.inProcess) ? t : null;
    }

    // ==================== task set queries (T3a) ====================

    /**
     * Every task of this process that still holds a record and was not
     * dropped, most recently active first (the z-order ATMS walks).
     */
    List<TaskRecord> allTasks() {
        HashSet<TaskRecord> seen = new HashSet<>(mTaskByToken.values());
        seen.addAll(mTaskByOhToken.values());
        ArrayList<TaskRecord> out = new ArrayList<>();
        for (TaskRecord t : seen) {
            if (!t.dropped && !t.isEmpty()) out.add(t);
        }
        Collections.sort(out, (a, b) -> Long.compare(b.lastActiveTime, a.lastActiveTime));
        return out;
    }

    /** Task whose Android id is {@code taskId} (this process only), or null. */
    TaskRecord taskForId(int taskId) {
        if (taskId <= 0) return null;
        for (TaskRecord t : allTasks()) {
            if (t.resolveTaskId() == taskId) return t;
        }
        return null;
    }

    /**
     * ActivityStarter.resolveReusableTask -> RootWindowContainer.findTask
     * (FindTaskResult) over this process's tasks, most recent first: a task
     * whose realActivity is the target class with the same document data is
     * the ideal match (returned at once); otherwise the first non-document
     * task whose rootAffinity equals the target's taskAffinity.  Tasks whose
     * top is singleInstance, and tasks that are ending, are skipped.
     *
     * @param intent the start intent carrying the effective launch flags
     *               (FLAG_ACTIVITY_NEW_DOCUMENT decides the document match)
     */
    TaskRecord findReusableTask(ActivityInfo target, Intent intent) {
        if (target == null || intent == null) return null;
        ComponentName cls = targetClass(target, intent);
        boolean isDocument = (intent.getFlags() & Intent.FLAG_ACTIVITY_NEW_DOCUMENT) != 0;
        Uri documentData = isDocument ? intent.getData() : null;
        TaskRecord candidate = null;
        for (TaskRecord t : allTasks()) {
            if (!t.isUsable()) continue;
            TaskActivityRecord top = t.effectiveTop();
            if (top == null || (top.info != null
                    && top.info.launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE)) {
                continue;
            }
            Intent base = t.baseIntent;
            boolean taskIsDocument = base != null
                    && (base.getFlags() & Intent.FLAG_ACTIVITY_NEW_DOCUMENT) != 0;
            Uri taskDocumentData = taskIsDocument ? base.getData() : null;
            if (t.realActivity != null && t.realActivity.equals(cls)
                    && Objects.equals(documentData, taskDocumentData)) {
                if (DIAG) AdapterLog.i(TAG, "findReusableTask " + cls.getShortClassName()
                        + ": ideal (root class) task " + t.resolveTaskId());
                return t;
            }
            if (!isDocument && !taskIsDocument && candidate == null && t.rootAffinity != null
                    && t.rootAffinity.equals(target.taskAffinity)) {
                candidate = t;
            }
        }
        if (DIAG) {
            AdapterLog.i(TAG, "findReusableTask " + cls.getShortClassName() + " aff="
                    + target.taskAffinity + ": " + (candidate == null ? "none"
                            : "affinity candidate task " + candidate.resolveTaskId()));
        }
        return candidate;
    }

    /**
     * singleInstance target (ActivityStarter: RootWindowContainer.findActivity):
     * the live task of this process whose root is that component, or null.
     */
    TaskRecord findTaskWithRoot(ActivityInfo target, Intent intent) {
        ComponentName cls = targetClass(target, intent);
        for (TaskRecord t : allTasks()) {
            if (!t.isUsable()) continue;
            TaskActivityRecord root = t.liveBottom();
            if (cls.equals(t.realActivity) || (root != null && root.isComponent(cls))) return t;
        }
        return null;
    }

    /** The IAppTask binder of {@code t} (one per task, cached on the record). */
    AdapterAppTask appTaskOf(TaskRecord t) {
        AdapterAppTask a = t.appTask;
        if (a != null) return a;
        synchronized (t) {
            if (t.appTask == null) t.appTask = new AdapterAppTask(t);
            return t.appTask;
        }
    }

    /** FindTaskResult.cls: the alias's target when the target is an activity-alias. */
    private static ComponentName targetClass(ActivityInfo target, Intent intent) {
        String pkg = target.packageName != null ? target.packageName
                : (target.applicationInfo != null ? target.applicationInfo.packageName : null);
        if (target.targetActivity != null) return new ComponentName(pkg, target.targetActivity);
        if (target.name != null && pkg != null) return new ComponentName(pkg, target.name);
        return intent.getComponent();
    }

    // ==================== window-domain queries (token keyed) ====================

    /**
     * True when {@code activityToken}'s main window must be attached to its
     * task's session as an extra window (an in-process Activity: no OH token of
     * its own).
     */
    public boolean needsTaskWindow(IBinder activityToken) {
        TaskActivityRecord r = recordOf(activityToken);
        return r != null && !r.ownsOhToken && taskOf(activityToken) != null;
    }

    /** Session persistentId of {@code token}'s task, -1 when unknown / not connected. */
    public int sessionIdOf(IBinder token) {
        TaskRecord t = taskOf(token);
        return t == null ? -1 : t.sessionId;
    }

    /** OH root ability token of {@code token}'s task, 0 when none. */
    public long rootOhTokenOf(IBinder token) {
        TaskRecord t = taskOf(token);
        return t == null ? 0L : t.rootOhToken;
    }

    /** OH session-level foreground state of {@code token}'s task. */
    public boolean isOhForeground(IBinder token) {
        TaskRecord t = taskOf(token);
        return t != null && t.ohForeground;
    }

    /**
     * The original OH root of {@code token}'s task is finishing, gone, or already
     * superseded on top of the task before connecting its session (e.g. a launcher
     * / trampoline Activity that called {@code startActivity()} in {@code onCreate}
     * without immediately calling {@code finish()}, RC-08b): allow the current top
     * window of the task to connect the task's OH session using {@code rootOhToken}
     * instead of failing with {@code ADD_INVALID_DISPLAY}.
     */
    public boolean rootWillNotConnect(IBinder token) {
        TaskRecord t = taskOf(token);
        if (t == null || t.sessionId > 0) return false;
        TaskActivityRecord root = recordOf(t.originalRootToken);
        if (root == null || !root.isLive()) return true;
        return t.originalRootToken != token && isTaskTop(token);
    }

    /** {@code token} is its task's top live Activity (true when it has no task). */
    public boolean isTaskTop(IBinder token) {
        TaskRecord t = taskOf(token);
        if (t == null) return true;
        TaskActivityRecord top = t.effectiveTop();
        return top != null && top.token == token;
    }

    /** App visibility the driver last committed for {@code token} (true when unknown). */
    public boolean isActivityVisible(IBinder token) {
        TaskActivityRecord r = recordOf(token);
        return r == null || r.visible;
    }

    /** Other records than {@code token}'s still alive in its in-process task. */
    public boolean hasOtherLiveRecords(IBinder token) {
        TaskRecord t = inProcessTaskOf(token);
        if (t == null) return false;
        for (TaskActivityRecord r : t.snapshot()) {
            if (r.token != token && r.state != TaskActivityRecord.State.DESTROYED) return true;
        }
        return false;
    }

    /** Tokens (bottom -> top) of the in-process task on {@code sessionId}; null when not in-process. */
    public IBinder[] tokensOfSession(int sessionId) {
        TaskRecord t = mTaskBySession.get(sessionId);
        if (t == null || !t.inProcess) return null;
        List<TaskActivityRecord> s = t.snapshot();
        IBinder[] out = new IBinder[s.size()];
        for (int i = 0; i < out.length; i++) out[i] = s.get(i).token;
        return out;
    }

    /** Top live token of the in-process task on {@code sessionId}; null when not in-process. */
    public IBinder topTokenOfSession(int sessionId) {
        TaskRecord t = mTaskBySession.get(sessionId);
        if (t == null || !t.inProcess) return null;
        TaskActivityRecord top = t.effectiveTop();
        return top == null ? null : top.token;
    }

    // ==================== window-domain notifications ====================

    /** The main window of {@code token} connected the OH session {@code persistentId}. */
    public void onRootWindowConnected(IBinder token, int persistentId) {
        TaskRecord t = taskOf(token);
        if (t == null || persistentId <= 0) return;
        t.sessionId = persistentId;
        t.rootWindowToken = token;
        t.rootWindowGone = false;
        if (t.taskId <= 0) t.taskId = persistentId;
        mTaskBySession.put(persistentId, t);
        TaskActivityRecord r = recordOf(token);
        if (r != null) r.windowId = persistentId;
        if (DIAG) AdapterLog.i(TAG, "root window connected session=" + persistentId + " " + t);
    }

    /** An extra (in-process) main window was attached to the task session. */
    public void onWindowAttached(IBinder token, int windowId) {
        TaskActivityRecord r = recordOf(token);
        TaskRecord t = taskOf(token);
        if (r == null || t == null) return;
        r.windowId = windowId;
        if (DIAG) AdapterLog.i(TAG, "task window attached " + r.shortName() + " window=" + windowId);
        if (t.inProcess && t.effectiveTop() == r) {
            TaskLifecycleDriver.getInstance().applyTaskTopOnMain(t);
        }
    }

    /** {@code token}'s main window was removed. */
    public void onWindowDetached(IBinder token) {
        TaskActivityRecord r = recordOf(token);
        if (r != null) r.windowId = -1;
    }

    /** The root window was removed while the session stays for the rest of the stack. */
    public void onRootWindowRemoved(IBinder token) {
        TaskRecord t = taskOf(token);
        if (t == null) return;
        t.rootWindowGone = true;
        TaskActivityRecord r = recordOf(token);
        if (r != null) r.windowId = -1;
        if (DIAG) AdapterLog.i(TAG, "root window removed, session kept: " + t);
    }

    /**
     * finishDrawing for {@code token}'s main window (WindowSessionAdapter).  For a task not in-process yet only the
     * record notes it: adoptTask keeps a root that really drew marked drawn (ColdStartAck.markRootDrawn).
     */
    public void onWindowDrawn(IBinder token) {
        TaskRecord t = inProcessTaskOf(token);
        if (t == null) {
            TaskActivityRecord r = recordOf(token);
            if (r != null) r.windowDrawn = true;
            return;
        }
        TaskLifecycleDriver.getInstance().onWindowDrawnOnMain(token);
    }

    // ==================== OH-side bookkeeping ====================

    /**
     * OH session-level state seen for {@code token} (LifecycleAdapter, every
     * task).  Pure bookkeeping for a task that is not in-process; a FOREGROUND
     * also makes the task the most recently active one (Task.touchActiveTime).
     */
    void noteOhState(IBinder token, int ohState) {
        TaskRecord t = taskOf(token);
        if (t == null) return;
        if (ohState == LifecycleAdapter.OH_STATE_FOREGROUND_NEW) {
            t.ohForeground = true;
            t.touchActiveTime();
        } else if (ohState == LifecycleAdapter.OH_STATE_BACKGROUND_NEW) {
            t.ohForeground = false;
        }
    }

    /** OhTokenRegistry.removeByOhToken hook (OH death recipient / clean ability). */
    private void onOhRecordRemoved(IBinder token) {
        PendingOhLaunchGate.destroyed(token);
        TaskRecord t = taskOf(token);
        if (t == null || token != t.originalRootToken) return;
        if (!t.inProcess) {
            dropTask(t);
            return;
        }
        // The OH root ability is gone while the in-process stack still lives
        // (death recipient): tear the stack down as for INITIAL, without
        // talking to OH with the dead token again.
        t.ohDead = true;
        AdapterLog.w(TAG, "OH root token removed under an in-process task -> teardown " + t);
        TaskLifecycleDriver.getInstance().onOhTransactionOnMain(t,
                LifecycleAdapter.OH_STATE_INITIAL, false);
    }

    /** Drop every mapping of {@code t}; disconnects the session if its root window is already gone. */
    void dropTask(TaskRecord t) {
        t.dropped = true;
        t.pendingFrontStart = null;
        for (TaskActivityRecord r : t.snapshot()) {
            mRecords.remove(r.token, r);
            mTaskByToken.remove(r.token, t);
        }
        mRecords.remove(t.originalRootToken);
        mTaskByToken.remove(t.originalRootToken, t);
        if (t.rootOhToken != 0L) mTaskByOhToken.remove(t.rootOhToken, t);
        if (t.sessionId > 0) mTaskBySession.remove(t.sessionId, t);
        if (t.inProcess) {
            // A later OH ScheduleCleanAbility for the root must only drop the
            // registry entry, never dispatch a second destroy (hazard B dedup).
            OhTokenRegistry.markDestroying(t.originalRootToken);
            if (t.rootWindowGone && t.sessionId > 0) {
                adapter.window.WindowSessionAdapter.destroyTaskSession(t.sessionId);
            }
        }
        if (DIAG) AdapterLog.i(TAG, "task dropped: " + t);
    }

    /** Log every task (DIAG). */
    public void dump(String why) {
        if (!DIAG) return;
        HashSet<TaskRecord> seen = new HashSet<>(mTaskByToken.values());
        AdapterLog.i(TAG, "dump(" + why + "): " + seen.size() + " task(s)");
        for (TaskRecord t : seen) {
            AdapterLog.i(TAG, "  " + t);
        }
    }
}
