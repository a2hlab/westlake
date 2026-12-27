/*
 * TaskLifecycleDriver.java
 *
 * Lifecycle sequencing for Activities of an in-process Android task
 * (Android_Task_InProcess_design 5.3 / 5.5 / 5.6 / 5.7 / 5.9) -- the
 * TaskFragment / ActivityTaskSupervisor part of ATMS the adapter now plays:
 *
 *   start   pause the previous top (PauseActivityItem, wait activityPaused,
 *           500 ms fallback) -> LaunchActivityItem + ResumeActivityItem ->
 *           first frame of the new top (1000 ms fallback after RESUMED) ->
 *           hide + StopActivityItem for every record below the first
 *           occluding one (T4a: records behind a translucent / floating top
 *           stay visible and paused); a no-history record is finished
 *           instead of stopped
 *   finish  result queued on resultTo; top: pause -> reveal + resume the next
 *           (ActivityResultItem -> NewIntentItem -> ResumeActivityItem in one
 *           transaction) -> its first frame -> destroy; not top: destroy;
 *           last live record: OH TerminateAbility for the root
 *   T2      singleTop / CLEAR_TOP / REORDER_TO_FRONT new-intent delivery,
 *           startActivities deferred records (instantiated when revealed)
 *   T3a     taking over a reused task (adoptTask), clear-task, starts that
 *           wait for the OH FOREGROUND of a task brought to the front
 *           (pendingFrontStart), RESULT_CANCELED for new-task starts, and
 *           finish-all for IAppTask.finishAndRemoveTask (design 5.10)
 *   OH      FOREGROUND / BACKGROUND / INITIAL for the root ability fan out to
 *           the stack; the acknowledgement to OH is sent for the root token
 *           only and stands for "the task's visible state"
 *
 * Every ClientTransaction is built like LifecycleAdapter
 * .dispatchByActivityTokenOnMainLooper (AOSP 17 flat item list) and
 * scheduled on the main looper.  All step state lives on TaskRecord and is
 * main-looper confined; entry points hop to the main looper when needed.
 */
package adapter.activity;

import adapter.core.ActivitySessionRecord;
import adapter.core.AdapterLog;
import adapter.core.OhTokenRegistry;

import android.app.Activity;
import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.app.ResultInfo;
import android.app.servertransaction.ActivityLifecycleItem;
import android.app.servertransaction.ActivityResultItem;
import android.app.servertransaction.ClientTransaction;
import android.app.servertransaction.DestroyActivityItem;
import android.app.servertransaction.NewIntentItem;
import android.app.servertransaction.PauseActivityItem;
import android.app.servertransaction.ResumeActivityItem;
import android.app.servertransaction.StartActivityItem;
import android.app.servertransaction.StopActivityItem;
import android.content.Intent;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import com.android.internal.content.ReferrerIntent;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

final class TaskLifecycleDriver {

    private static final String TAG = AdapterTaskManager.TAG;

    static final long PAUSE_TIMEOUT_MS = 500;
    static final long DRAW_TIMEOUT_MS = 1000;
    static final long FG_ACK_TIMEOUT_MS = 800;
    static final long INITIAL_ACK_TIMEOUT_MS = 1500;

    // OH AbilityState values for AbilityTransitionDone (same as
    // ActivityClientControllerAdapter; translated natively).
    static final int OH_ACK_INITIAL = 0;
    static final int OH_ACK_FOREGROUND = 9;
    static final int OH_ACK_BACKGROUND = 10;

    private static final TaskLifecycleDriver sInstance = new TaskLifecycleDriver();

    static TaskLifecycleDriver getInstance() {
        return sInstance;
    }

    private final Handler mMain = new Handler(Looper.getMainLooper());

    private TaskLifecycleDriver() {}

    private static boolean onMain() {
        return Looper.myLooper() == Looper.getMainLooper();
    }

    private void runOnMain(Runnable r) {
        if (onMain()) {
            r.run();
        } else {
            mMain.post(r);
        }
    }

    private static AdapterTaskManager mgr() {
        return AdapterTaskManager.getInstance();
    }

    private static void diag(String msg) {
        if (AdapterTaskManager.DIAG) AdapterLog.i(TAG, msg);
    }

    private static boolean isResumedLike(TaskActivityRecord r) {
        TaskActivityRecord.State s = r.state;
        return s == TaskActivityRecord.State.RESUMED || s == TaskActivityRecord.State.RESUMING;
    }

    // ==================== token ====================

    /**
     * Mint the Android token of an in-process Activity: a registry record with
     * no OH token of its own, tied to the task root's OH token (callers that
     * need an OH caller identity use OhTokenRegistry.findTaskOhToken).
     */
    static IBinder mintToken(TaskRecord task, String callingPackage) {
        IBinder token = OhTokenRegistry.acquireAndroidToken(-1, 0L);
        ActivitySessionRecord s = OhTokenRegistry.findRecord(token);
        if (s != null) s.taskRootOhToken = task.rootOhToken;
        OhTokenRegistry.setLaunchCaller(token, android.os.Process.myUid(), callingPackage);
        return token;
    }

    // ==================== start (5.3) ====================

    /**
     * Put {@code rec} on top of {@code task} and start it.  The stack push and
     * the inProcess flag happen on the calling thread, so an immediate
     * finish() of the source Activity (splash pattern) already sees the new
     * record; the transactions are driven on the main looper.
     *
     * @return false when the task is ending (T19-B4: its last Activity finished meanwhile); nothing was pushed
     */
    boolean startInProcess(final TaskRecord task, final TaskActivityRecord rec) {
        // An ending task is not adopted for a start it will refuse (review ds-204-r4 N3); the push re-checks.
        if (task.finishRequested || task.ohTerminating) {
            refusedPush(task, rec);
            return false;
        }
        // T4a: a legacy-path task becomes in-process here; its root record is
        // seeded from the OH session first (adoptTask), else it stays INITIALIZING
        // and undrawn although it is resumed and on screen.
        if (!task.inProcess) adoptTask(task);
        rec.visible = true;
        if (!task.pushUnlessEnding(rec)) {
            refusedPush(task, rec);
            return false;
        }
        mgr().registerRecord(task, rec);
        task.touchActiveTime();
        AdapterLog.i(TAG, "in-process start " + rec.shortName() + " on task " + task.resolveTaskId()
                + " (stack " + task.size() + ")");
        runOnMain(() -> continueStart(task, rec));
        return true;
    }

    /** T19-B4 (review Codex on 745b8af8, 1): the start passed its checks, but the task's last Activity finished since. */
    private void refusedPush(TaskRecord task, TaskActivityRecord rec) {
        AdapterLog.partial(TAG, "start of " + rec.shortName() + " not pushed: task " + task.resolveTaskId()
                + " is ending (its last Activity finished meanwhile)");
    }

    /**
     * startActivities folded into the task (5.9): {@code lowers} (bottom ->
     * top) are pushed deferred -- in the stack, not instantiated -- then
     * {@code top} is started like any in-process start.
     */
    boolean startFolded(final TaskRecord task, List<TaskActivityRecord> lowers,
            final TaskActivityRecord top) {
        if (task.finishRequested || task.ohTerminating) {
            refusedPush(task, top);
            return false;
        }
        // T4a: a legacy-path task becomes in-process here; its root record is
        // seeded from the OH session first (adoptTask), else it stays INITIALIZING
        // and undrawn although it is resumed and on screen.
        if (!task.inProcess) adoptTask(task);
        List<TaskActivityRecord> all = new ArrayList<>(lowers);
        all.add(top);
        for (int i = 0; i < lowers.size(); i++) {
            TaskActivityRecord r = lowers.get(i);
            r.deferred = true;
            r.visible = false;
        }
        top.visible = true;
        // All or nothing against a finish of the task's last Activity (T19-B4).
        if (!task.pushAllUnlessEnding(all)) {
            refusedPush(task, top);
            return false;
        }
        for (int i = 0; i < all.size(); i++) mgr().registerRecord(task, all.get(i));
        task.touchActiveTime();
        AdapterLog.i(TAG, "startActivities: " + lowers.size() + " deferred record(s) + top " + top.shortName()
                + " pushed on task " + task.resolveTaskId() + " (stack " + task.size() + ")");
        runOnMain(() -> continueStart(task, top));
        return true;
    }

    // ==================== starts handed to OH (V12) ====================

    /**
     * AOSP ActivityStarter pauses the resumed top (TaskFragment.startPausing)
     * before it launches into another task, and launches once activityPaused
     * arrives.  For a start this process hands to OH, pause the source task's
     * top first and run {@code start} after its activityPaused
     * (PAUSE_TIMEOUT_MS fallback).  OH's later BACKGROUND for the source task
     * then only stops the already paused top (onOhBackground).
     *
     * Only an in-process task is handled: its records' lifecycle is driven
     * here and an in-process pause is never reported to OH.  Returns false
     * (nothing paused, caller starts right away) off the main looper, for
     * any other source, or when the top is not resumed.
     */
    boolean pauseSourceThenStart(IBinder resultTo, String what, Runnable start) {
        return pauseSourceThenStart(resultTo, what, start, true /* holdStopForLaunch */);
    }

    /**
     * @param holdStopForLaunch hold the source task's OH BACKGROUND until the
     *        launched Activity resumes.  Only for a launch into this process:
     *        an Activity of another app resumes in its own process, which this
     *        process never hears about, so the hold would only run into its
     *        1 s fallback; the source then stops on OH's BACKGROUND, which
     *        SceneBoard sends once the other app's session is in front.
     */
    boolean pauseSourceThenStart(IBinder resultTo, String what, Runnable start,
            boolean holdStopForLaunch) {
        if (!onMain() || resultTo == null) return false;
        TaskRecord task = mgr().inProcessTaskOf(resultTo);
        if (task == null || !task.ohForeground) return false;
        flushPending(task);
        TaskActivityRecord top = task.effectiveTop();
        if (top == null || !isResumedLike(top)) return false;
        TaskActivityRecord.State was = top.state;
        top.state = TaskActivityRecord.State.PAUSING;
        if (!schedulePause(top, false /* finished */, true /* userLeaving */)) {
            top.state = was;
            return false;
        }
        AdapterLog.i(TAG, "V12 " + what + ": pause " + top.shortName() + " of task "
                + task.resolveTaskId() + " before the OH start");
        if (holdStopForLaunch) {
            mStopAfterOhStart.put(task, android.os.SystemClock.uptimeMillis());
        }
        awaitPause(task, top, what, start);
        task.pendingOhStart = true;
        return true;
    }

    /**
     * V12 stop order.  AOSP stops the paused source only once the launched
     * Activity is resumed (ActivityRecord.completeResumeLocked -> idle ->
     * stop).  Under SceneBoard the OH BACKGROUND of the source task can reach
     * this process before the launch transaction of the new task, so for a
     * task that just handed a start to OH its BACKGROUND is held until any
     * other Activity of this process reports resumed (STOP_AFTER_LAUNCH_MAX_MS
     * fallback).  Main-looper confined.
     */
    static final long STOP_AFTER_LAUNCH_WINDOW_MS = 5000;
    static final long STOP_AFTER_LAUNCH_MAX_MS = 1000;
    private final java.util.Map<TaskRecord, Long> mStopAfterOhStart = new java.util.HashMap<>();
    private final java.util.Map<TaskRecord, Runnable> mHeldBackground = new java.util.HashMap<>();

    /** Any Activity of this process reported resumed (ActivityClientControllerAdapter). */
    void onAnyActivityResumed(IBinder token) {
        runOnMain(() -> {
            TaskRecord resumedTask = mgr().taskOf(token);
            TaskActivityRecord resumed = mgr().recordOf(token);
            if (resumedTask != null && resumed != null && resumedTask.effectiveTop() == resumed) {
                confirmTrampolineReceipts(resumedTask, token);
            }
            for (TaskRecord t : new ArrayList<>(mStopAfterOhStart.keySet())) {
                if (t != resumedTask) mStopAfterOhStart.remove(t);
            }
            for (TaskRecord t : new ArrayList<>(mHeldBackground.keySet())) {
                if (t == resumedTask) continue;
                Runnable held = mHeldBackground.remove(t);
                mMain.removeCallbacks(held);
                AdapterLog.i(TAG, "V12 launched Activity resumed -> OH BACKGROUND of task "
                        + t.resolveTaskId());
                held.run();
            }
            // RC-72: For an OH-owned root task not yet adopted in-process (inProcess=false),
            // ActivityClientControllerAdapter.activityResumed only calls onAnyActivityResumed
            // (not onActivityResumed). Drain any results or singleTop/clearTop new intents
            // queued while the root Activity was still INITIALIZING (e.g. startActivity(self)
            // from onCreate/onStart/SplashFragment).
            if (resumedTask != null && !resumedTask.inProcess) {
                drainPendingOnResume(resumedTask, resumed);
            }
        });
    }

    private static void confirmTrampolineReceipts(TaskRecord task, IBinder token) {
        if (!task.pendingTrampolineLaunchIds.isEmpty() && isLiveResume(token)) {
            String launchId;
            while ((launchId = task.pendingTrampolineLaunchIds.poll()) != null) {
                PendingOhLaunchGate.activated(task.originalRootToken, launchId);
            }
        }
    }

    private static boolean isLiveResume(IBinder token) {
        // ResumeActivityItem.postExecute also reports when ActivityThread skipped the resume.
        ActivityThread thread = ActivityThread.currentActivityThread();
        if (thread == null || thread.getActivitiesToBeDestroyed().containsKey(token)) return false;
        Activity activity = thread.getActivity(token);
        ActivityThread.ActivityClientRecord client = thread.getActivityClient(token);
        return activity != null && !activity.isFinishing() && !activity.isDestroyed()
                && client != null && client.getLifecycleState() == ActivityLifecycleItem.ON_RESUME;
    }

    /** True when OH BACKGROUND of {@code task} was held (see mStopAfterOhStart). */
    private boolean holdBackgroundAfterOhStart(final TaskRecord task) {
        Long armed = mStopAfterOhStart.remove(task);
        if (armed == null || mHeldBackground.containsKey(task)) return false;
        if (android.os.SystemClock.uptimeMillis() - armed > STOP_AFTER_LAUNCH_WINDOW_MS) return false;
        final Runnable held = new Runnable() {
            @Override public void run() {
                if (mHeldBackground.get(task) == this) mHeldBackground.remove(task);
                onOhBackgroundNow(task);
            }
        };
        final Runnable timeout = () -> {
            if (mHeldBackground.get(task) == held) {
                AdapterLog.partial(TAG, "V12 launched Activity not resumed within "
                        + STOP_AFTER_LAUNCH_MAX_MS + " ms -> OH BACKGROUND of task "
                        + task.resolveTaskId() + " now");
                held.run();
            }
        };
        mHeldBackground.put(task, held);
        mMain.postDelayed(timeout, STOP_AFTER_LAUNCH_MAX_MS);
        AdapterLog.i(TAG, "V12 OH BACKGROUND of task " + task.resolveTaskId()
                + " held until the launched Activity resumes");
        return true;
    }

    /**
     * The OH start that followed {@link #pauseSourceThenStart} failed: give the
     * paused top back (AOSP resumes the focused top when a launch aborts).
     */
    /**
     * V12 (b): another app's Activity this process cannot resolve beforehand
     * (the APK lacks QUERY_ALL_PACKAGES, so OH BMS will not answer the query)
     * was started synchronously -- that keeps AOSP's synchronous
     * ActivityNotFoundException -- and OH accepted it; pause the source now.
     * The pause runs as soon as the caller's current message returns, normally
     * well before the other process creates its Activity, but the order is not
     * guaranteed as in ATMS (registered known difference).  The source stops on
     * OH's BACKGROUND (no hold: the target resumes in another process).
     */
    void pauseSourceAfterOhStart(IBinder resultTo, String what) {
        if (!onMain() || resultTo == null) return;
        TaskRecord task = mgr().inProcessTaskOf(resultTo);
        if (task == null || !task.ohForeground) return;
        TaskActivityRecord top = task.effectiveTop();
        if (top == null || !isResumedLike(top)) return;
        TaskActivityRecord.State was = top.state;
        top.state = TaskActivityRecord.State.PAUSING;
        if (!schedulePause(top, false /* finished */, true /* userLeaving */)) {
            top.state = was;
            return;
        }
        AdapterLog.i(TAG, "V12(b) " + what + ": started through OH, pause " + top.shortName()
                + " of task " + task.resolveTaskId());
    }

    void resumeSourceAfterFailedStart(IBinder resultTo, String what) {
        runOnMain(() -> {
            TaskRecord task = mgr().inProcessTaskOf(resultTo);
            if (task == null || !task.ohForeground || task.finishRequested) return;
            TaskActivityRecord top = task.effectiveTop();
            if (top == null) return;
            if (top.state != TaskActivityRecord.State.PAUSED
                    && top.state != TaskActivityRecord.State.PAUSING) {
                return;
            }
            mStopAfterOhStart.remove(task);
            AdapterLog.w(TAG, "V12 " + what + ": OH start failed -> resume " + top.shortName());
            showRecord(task, top, false /* isForward */);
        });
    }

    // ==================== T3a: reused tasks (5.10) ====================

    /**
     * Take over a task that never went in-process before a T3a operation on
     * it (start / clear / new intent into a reused task, AppTask).  The legacy
     * per-Activity path does not track the root record's lifecycle (it stays
     * INITIALIZING), so its state is seeded from the OH session state: a
     * foreground root is RESUMED (drawn: see below), a background one STOPPED
     * (its visible flag is kept so that occludeBelow hides its window
     * explicitly).
     * From then on the driver owns the task like any in-process one.
     *
     * The cold-start FOREGROUND (ColdStartAck): when OH shows the task and the
     * root's first-frame gate has not answered yet, the driver owes the answer
     * from here (a splash root that starts its successor in onCreate never arms
     * that gate).  The answer stays pending until the effective top is resumed
     * and drawn; such a root is RESUMED but marked drawn only if its window
     * really drew before the takeover (AdapterTaskManager.onWindowDrawn).
     */
    void adoptTask(TaskRecord task) {
        if (task.inProcess) return;
        TaskActivityRecord top = task.effectiveTop();
        boolean owed = task.coldStartAck.onAdopt(task.ohForeground,
                OhTokenRegistry.isFgReported(task.originalRootToken));
        if (top != null && !top.deferred && top.state == TaskActivityRecord.State.INITIALIZING) {
            if (task.ohForeground) {
                top.state = TaskActivityRecord.State.RESUMED;
                top.visible = true;
                top.windowDrawn = ColdStartAck.markRootDrawn(true, owed, top.windowDrawn);
            } else {
                top.state = TaskActivityRecord.State.STOPPED;
                top.windowDrawn = false;
            }
        }
        task.inProcess = true;
        if (owed) {
            // No timer yet: the fallback is armed by a resume of the effective top (onActivityResumed).
            cancelOhAckTimer(task);
            task.pendingOhAck = TaskRecord.OhAck.FOREGROUND;
        }
        AdapterLog.i(TAG, "task " + task.resolveTaskId() + " taken over by the driver (top "
                + (top == null ? "none" : top.shortName() + " " + top.state) + ", ohFg="
                + task.ohForeground + (owed ? ", cold-start FOREGROUND now answered by the driver" : "") + ")");
    }

    /**
     * ActivityClientControllerAdapter's first-frame gate is about to send FOREGROUND for {@code token}.  For the
     * task's original OH root token it may only do so if the driver has not answered the cold start already -- also
     * after the root record left the stack (a destroyed splash root keeps its task mapping, forgetRecord).  When the
     * gate wins while the driver owed the answer, the driver's pending FOREGROUND is dropped on the main looper.
     * A gate whose task is gone (dropped: OH INITIAL or the root ability removed) sends only if its token is not
     * being destroyed: an in-process task's drop marks its root destroying (dropTask), and that task's cold start
     * was the driver's or this gate's to answer before (PR #39 R2 review N2).
     */
    static boolean firstFrameMaySend(IBinder token) {
        final TaskRecord task = mgr().taskOf(token);
        if (task == null) return !OhTokenRegistry.isDestroying(token);
        if (!task.coldStartAck.firstFrameMaySend(token, task.originalRootToken)) return false;
        getInstance().runOnMain(() -> {
            if (task.pendingOhAck == TaskRecord.OhAck.FOREGROUND && task.coldStartAck.takeSuperseded()) {
                getInstance().cancelOhAckTimer(task);
                task.pendingOhAck = TaskRecord.OhAck.NONE;
                AdapterLog.i(TAG, "task " + task.resolveTaskId() + ": owed cold-start FOREGROUND answered by the"
                        + " first-frame path, driver's pending ack dropped");
            }
        });
        return true;
    }

    /**
     * Push {@code rec} on {@code task} while the task is brought to the front
     * by OH StartAbility of its root (design 5.10): the record is in the stack
     * but not instantiated (deferred) and the next OH FOREGROUND starts it with
     * the normal start sequence (5.3).  When the task is already foreground by
     * the time the main looper runs, it is started at once.  The push happens
     * on the calling thread, like startInProcess.
     */
    boolean startWhenForeground(final TaskRecord task, final TaskActivityRecord rec) {
        if (task.finishRequested || task.ohTerminating) {
            refusedPush(task, rec);
            return false;
        }
        // T4a: a legacy-path task becomes in-process here; its root record is
        // seeded from the OH session first (adoptTask), else it stays INITIALIZING
        // and undrawn although it is resumed and on screen.
        if (!task.inProcess) adoptTask(task);
        if (!pushPending(task, rec, true /* unlessEnding */)) {
            refusedPush(task, rec);
            return false;
        }
        AdapterLog.i(TAG, "in-process start " + rec.shortName() + " on task " + task.resolveTaskId()
                + " waits for the task's OH FOREGROUND (stack " + task.size() + ")");
        runOnMain(() -> startPendingIfForeground(task, "task already foreground"));
        return true;
    }

    private void pushPending(TaskRecord task, TaskActivityRecord rec) {
        pushPending(task, rec, false);
    }

    /**
     * @param unlessEnding the calling-thread start (startWhenForeground): refused when the task's last Activity
     *        finished meanwhile (T19-B4).  The main-looper callers (clear-task / clear-top) push without it, after
     *        their head check.  An off-main finish() can still set finishRequested in between (its early set), but
     *        the terminate is only ever requested by doFinish, on this same looper, so it runs after the push; and
     *        that doFinish finds its record already finished by the clear (or not the last) and clears the flag
     *        (its ignore path / not-last clear) -- the push never lands in a task being terminated (review
     *        ds-204-r4 S1).  Moving the terminate off the main looper would break this.
     * @return false when refused; nothing was pushed
     */
    private boolean pushPending(TaskRecord task, TaskActivityRecord rec, boolean unlessEnding) {
        rec.deferred = true;
        rec.visible = false;
        if (unlessEnding) {
            if (!task.pushUnlessEnding(rec)) return false;
        } else {
            task.push(rec);
        }
        mgr().registerRecord(task, rec);
        TaskActivityRecord old = task.pendingFrontStart;
        if (old != null && old != rec) {
            diag("pending start " + old.shortName() + " superseded by " + rec.shortName()
                    + " (stays deferred)");
        }
        task.pendingFrontStart = rec;
        task.touchActiveTime();
        return true;
    }

    /** Start the task's pending front record when the task is foreground; true when started. */
    private boolean startPendingIfForeground(TaskRecord task, String why) {
        TaskActivityRecord rec = task.pendingFrontStart;
        if (rec == null || !task.ohForeground || task.ohTerminating) return false;
        task.pendingFrontStart = null;
        if (task.effectiveTop() != rec || !rec.deferred
                || rec.state != TaskActivityRecord.State.INITIALIZING) {
            // Something else became the top meanwhile: the record stays a
            // deferred one, instantiated when revealed (5.9).
            diag("pending start " + rec.shortName() + " no longer the top (" + why
                    + "); stays deferred");
            return false;
        }
        rec.deferred = false;
        rec.visible = true;
        AdapterLog.i(TAG, "start pending " + rec.shortName() + " on task " + task.resolveTaskId()
                + " (" + why + ")");
        continueStart(task, rec);
        return true;
    }

    /**
     * FLAG_ACTIVITY_NEW_TASK | FLAG_ACTIVITY_CLEAR_TASK into {@code task}
     * (ActivityStarter.complyActivityFlags -> Task.performClearTaskForReuse +
     * setIntent, design 5.10.1): every live record is finished (RESULT_CANCELED
     * to its resultTo, the shown top paused first), the new record becomes the
     * logical root and is started; the OH session and root ability stay (as
     * for a root finish under other Activities, 5.6).
     */
    void clearTask(final TaskRecord task, final InProcessActivityStarter.StartRequest req) {
        // T4a: a legacy-path task becomes in-process here; its root record is
        // seeded from the OH session first (adoptTask), else it stays INITIALIZING
        // and undrawn although it is resumed and on screen.
        if (!task.inProcess) adoptTask(task);
        runOnMain(() -> doClearTask(task, req));
    }

    private void doClearTask(final TaskRecord task, final InProcessActivityStarter.StartRequest req) {
        flushPending(task);
        // finishRequested: the task's last Activity finished and its OH ability is being terminated; a new root
        // pushed now would be a window with no session to join (T19-B4).
        if (task.ohTerminating || task.finishRequested || task.dropped) {
            handOffEndingStart(task, req, "clear-task");
            return;
        }
        final List<TaskActivityRecord> doomed = task.liveTopDown();
        final TaskActivityRecord curTop = task.effectiveTop();
        final boolean topWasResumed = curTop != null
                && (isResumedLike(curTop) || curTop.state == TaskActivityRecord.State.PAUSING);
        for (int i = 0; i < doomed.size(); i++) {
            TaskActivityRecord r = doomed.get(i);
            sendFinishResult(task, r, Activity.RESULT_CANCELED, null);
            r.state = TaskActivityRecord.State.FINISHING;
        }
        final TaskActivityRecord rec = req.newRecord(task);
        task.setBase(rec.intent, rec.info);
        AdapterLog.i(TAG, "clear-task " + task.resolveTaskId() + ": " + doomed.size()
                + " record(s) finished, " + rec.shortName() + " is the new root");
        if (req.bringingToFront && !task.ohForeground) {
            // Background task being brought to the front: nothing is shown;
            // the new root is pushed first (the stack never runs empty), the
            // old records go now and the new root starts on FOREGROUND.
            pushPending(task, rec);
            for (int i = 0; i < doomed.size(); i++) scheduleDestroy(task, doomed.get(i));
            mgr().dump("clear-task (pending front) " + rec.shortName());
            return;
        }
        rec.visible = true;
        task.push(rec);
        mgr().registerRecord(task, rec);
        task.touchActiveTime();
        armDrawWait(task, rec);
        // Hidden records go now; the shown top (and anything still visible)
        // after the new root drew, like a finish case A.
        for (int i = 0; i < doomed.size(); i++) {
            final TaskActivityRecord r = doomed.get(i);
            if (r == curTop || r.visible) {
                task.drawWaitActions.add(() -> scheduleDestroy(task, r));
            } else {
                scheduleDestroy(task, r);
            }
        }
        final Runnable launch = () -> launchNow(task, rec, curTop);
        if (topWasResumed && schedulePause(curTop, true /* finished */, false /* userLeaving */)) {
            awaitPause(task, curTop, "clear-task " + rec.shortName(), launch);
        } else {
            launch.run();
        }
    }

    /**
     * IAppTask.finishAndRemoveTask (design 5.10.2; recents removal is T3b):
     * every live record is finished top-down with RESULT_CANCELED; the bottom
     * one goes last, which ends the OH root ability (TerminateAbility, as the
     * last finish of 5.6).  OH then sends INITIAL, which destroys the rest.
     */
    void finishAllRecords(final TaskRecord task) {
        runOnMain(() -> {
            flushPending(task);
            if (task.ohTerminating || task.dropped) {
                diag("finish-all: task " + task.resolveTaskId() + " already ending");
                return;
            }
            List<TaskActivityRecord> live = task.liveTopDown();
            if (live.isEmpty()) return;
            TaskActivityRecord last = live.get(live.size() - 1);
            AdapterLog.i(TAG, "finish-all task " + task.resolveTaskId() + ": " + live.size()
                    + " record(s), " + last.shortName() + " last");
            for (int i = 0; i < live.size() - 1; i++) {
                TaskActivityRecord r = live.get(i);
                sendFinishResult(task, r, Activity.RESULT_CANCELED, null);
                r.state = TaskActivityRecord.State.FINISHING;
                scheduleDestroy(task, r);
            }
            doFinish(task, last, Activity.RESULT_CANCELED, null);
        });
    }

    /**
     * ActivityStarter.sendNewTaskResultRequestIfNeeded: a for-result start
     * that launches as a new task cancels the result at once.  A tracked
     * record of an in-process task goes through deliverResult (5.7:
     * ActivityResultItem when resumed, else queued for its next resume); any
     * other Activity -- including an OH root whose lifecycle the driver never
     * tracked -- gets ActivityResultItem directly (ActivityThread
     * .handleSendResult delivers it in any started state, pausing and resuming
     * a resumed Activity around it).
     */
    void cancelResultForNewTask(final IBinder resultTo, final String resultWho,
            final int requestCode, final String targetName) {
        runOnMain(() -> {
            ResultInfo ri = new ResultInfo(resultWho, requestCode, Activity.RESULT_CANCELED, null);
            String why = "new-task start of " + targetName;
            TaskRecord task = mgr().inProcessTaskOf(resultTo);
            TaskActivityRecord rec = mgr().recordOf(resultTo);
            boolean untracked = rec != null && rec.ownsOhToken && !rec.deferred
                    && rec.state == TaskActivityRecord.State.INITIALIZING;
            if (task != null && rec != null && !untracked) {
                deliverResult(task, rec, ri, why);
                return;
            }
            scheduleItems("ActivityResult RESULT_CANCELED (" + why + ")",
                    new ActivityResultItem(resultTo, Collections.singletonList(ri)));
        });
    }

    private void continueStart(final TaskRecord task, final TaskActivityRecord rec) {
        if (!task.contains(rec) || rec.state != TaskActivityRecord.State.INITIALIZING) {
            diag("start of " + rec.shortName() + " dropped: " + rec);
            return;
        }
        flushPending(task);
        // The record to pause is the topmost instantiated one below (a
        // startActivities fold puts deferred records in between).
        final TaskActivityRecord prev = task.instantiatedBelow(rec);
        armDrawWait(task, rec);
        final Runnable launch = () -> launchNow(task, rec, prev);
        if (prev != null && isResumedLike(prev)) {
            prev.state = TaskActivityRecord.State.PAUSING;
            if (schedulePause(prev, false /* finished */, true /* userLeaving */)) {
                awaitPause(task, prev, "start " + rec.shortName(), launch);
                return;
            }
        }
        launch.run();
    }

    private void launchNow(TaskRecord task, TaskActivityRecord rec, TaskActivityRecord prev) {
        if (!task.contains(rec) || rec.state != TaskActivityRecord.State.INITIALIZING) return;
        rec.state = TaskActivityRecord.State.RESUMING;
        rec.windowDrawn = false;
        if (ActivityLaunchHelper.scheduleLaunch(rec, true /* isForward */, true /* alsoResume */)) {
            mgr().dump("launched " + rec.shortName());
            return;
        }
        // Could not even schedule the launch: undo the push so the stack keeps
        // describing what the app really has, and give the top back.
        AdapterLog.e(TAG, "in-process launch of " + rec.shortName() + " failed; stack restored");
        rec.state = TaskActivityRecord.State.DESTROYED;
        task.remove(rec);
        mgr().forgetRecord(task, rec);
        OhTokenRegistry.removeByAndroidToken(rec.token);
        cancelDrawWait(task);
        if (prev != null && !prev.isLive()) {
            // CLEAR_TOP recreate: the finishing old top waited for this launch.
            scheduleDestroy(task, prev);
        }
        TaskActivityRecord back = task.effectiveTop();
        if (back != null && task.ohForeground && !isResumedLike(back)) {
            showRecord(task, back, false);
        }
        applyTaskTop(task);
    }

    // ==================== client reports (ActivityClientControllerAdapter) ====================

    void onActivityResumed(IBinder token) {
        runOnMain(() -> {
            TaskRecord task = mgr().taskOf(token);
            TaskActivityRecord rec = mgr().recordOf(token);
            if (task == null || rec == null) return;
            if (rec.isLive()) rec.state = TaskActivityRecord.State.RESUMED;
            diag("activityResumed " + rec);
            if (task.drawWaitFor == rec && task.drawWaitTimeout == null) {
                armDrawTimer(task);
            }
            if (task.coldStartAck.armFallbackOnResume(task.pendingOhAck == TaskRecord.OhAck.FOREGROUND,
                    rec == task.effectiveTop())) {
                armOwedForegroundFallback(task, rec);
            }
            checkForegroundAck(task);
            drainPendingOnResume(task, rec);
        });
    }

    /**
     * RC-72: Drain any results or singleTop/clearTop new intents queued while {@code rec}
     * was still INITIALIZING (before its initial ResumeActivityItem completed).
     */
    private void drainPendingOnResume(TaskRecord task, TaskActivityRecord rec) {
        if (task == null || rec == null || !rec.isLive() || rec.deferred || !task.contains(rec)) {
            return;
        }
        List<ResultInfo> pendingResults = rec.takeResults();
        if (pendingResults != null && !pendingResults.isEmpty()) {
            if (!scheduleItems("ActivityResult (post-resume) " + rec.shortName(),
                    new ActivityResultItem(rec.token, pendingResults))) {
                for (ResultInfo ri : pendingResults) rec.addResult(ri);
            }
        }
        List<ReferrerIntent> pendingIntents = rec.takeNewIntents();
        if (pendingIntents != null && !pendingIntents.isEmpty()) {
            if (!scheduleItems("NewIntent (post-resume) " + rec.shortName(),
                    new NewIntentItem(rec.token, pendingIntents, true /* resume */))) {
                for (ReferrerIntent ri : pendingIntents) rec.addNewIntent(ri);
            }
        }
    }

    void onActivityPaused(IBinder token) {
        runOnMain(() -> {
            TaskRecord task = mgr().taskOf(token);
            TaskActivityRecord rec = mgr().recordOf(token);
            if (task == null || rec == null) return;
            if (rec.state == TaskActivityRecord.State.PAUSING) {
                rec.state = TaskActivityRecord.State.PAUSED;
            }
            diag("activityPaused " + rec);
            if (task.pendingPauseToken == token) flushPending(task);
        });
    }

    void onActivityStopped(IBinder token) {
        runOnMain(() -> {
            TaskActivityRecord rec = mgr().recordOf(token);
            if (rec == null) return;
            if (rec.state == TaskActivityRecord.State.STOPPING
                    || rec.state == TaskActivityRecord.State.PAUSED
                    || rec.state == TaskActivityRecord.State.PAUSING) {
                rec.state = TaskActivityRecord.State.STOPPED;
            }
            diag("activityStopped " + rec);
        });
    }

    void onActivityDestroyed(IBinder token) {
        runOnMain(() -> {
            TaskRecord task = mgr().taskOf(token);
            TaskActivityRecord rec = mgr().recordOf(token);
            if (task == null || rec == null) return;
            rec.state = TaskActivityRecord.State.DESTROYED;
            task.remove(rec);
            mgr().forgetRecord(task, rec);
            LifecycleAdapter.cleanupDestroyed(token);
            if (!rec.ownsOhToken) {
                OhTokenRegistry.removeByAndroidToken(token);
            }
            AdapterLog.i(TAG, "activityDestroyed " + rec.shortName() + " (stack " + task.size() + ")");
            if (task.pendingPauseToken == token) flushPending(task);
            if (task.drawWaitFor == rec) completeDrawWait(task, "destroyed");
            if (task.isEmpty()) {
                if (task.ohTerminating) {
                    ackInitial(task, "stack empty");
                    dropTaskOnce(task);
                } else {
                    AdapterLog.partial(TAG, "T1 stack of task " + task.resolveTaskId()
                            + " empty without OH INITIAL -> terminate task");
                    if (!task.ohDead && PendingOhLaunchGate.canCloseEmptyTask(task.originalRootToken)) {
                        terminateTask(task, 0, "stack empty");
                    }
                }
                return;
            }
            if (rec.ownsOhToken) {
                TaskActivityRecord b = task.bottom();
                AdapterLog.i(TAG, "OH root " + rec.shortName() + " gone; logical root now "
                        + (b == null ? "none" : b.shortName())
                        + ", OH session / ability kept (acks use root 0x"
                        + Long.toHexString(task.rootOhToken) + ")");
            }
            mgr().dump("destroyed " + rec.shortName());
        });
    }

    /** WindowSessionAdapter.finishDrawing for an in-process task window. */
    void onWindowDrawnOnMain(IBinder token) {
        runOnMain(() -> {
            TaskRecord task = mgr().taskOf(token);
            TaskActivityRecord rec = mgr().recordOf(token);
            if (task == null || rec == null) return;
            boolean first = !rec.windowDrawn;
            rec.windowDrawn = true;
            if (first) diag("first frame " + rec.shortName());
            if (first) checkConversionWait(token);
            if (task.drawWaitFor == rec) completeDrawWait(task, "drawn");
            checkForegroundAck(task);
        });
    }

    // ==================== finish (5.6) ====================

    void finish(final TaskRecord task, final TaskActivityRecord rec, final int resultCode,
            final Intent data) {
        // T19-B4: from a caller off the main looper doFinish only runs later, and a start right after finish()
        // must already see the task ending.  Set here when rec is the task's last live Activity; doFinish sets it
        // again in the "finish last" case, and clears it when the finish turned out not to be the last.
        task.requestFinishIfLast(rec);
        runOnMain(() -> doFinish(task, rec, resultCode, data));
    }

    private void doFinish(TaskRecord task, TaskActivityRecord rec, int resultCode, Intent data) {
        if (!task.contains(rec) || !rec.isLive()) {
            diag("finish " + rec.shortName() + " ignored (already " + rec.state + ")");
            if (task.finishRequested && !task.finishWasDeferred && !task.terminateRequested && !task.ohDead) {
                // finish() set the flag early, but nothing was terminated for it (review ds-204-r2 S6): a flag
                // without a terminate would keep the task out for good, with no INITIAL ever coming.
                clearFinishRequested(task, "finish of " + rec.shortName() + " ignored, nothing to terminate");
            }
            return;
        }
        if (task.terminateRequested || task.finishAfterPause != null
                || PendingOhLaunchGate.isClosing(task.originalRootToken)) {
            // The task's last Activity already finished and its terminate was accepted (review ds-204-r2 B2): a
            // second finish (Activity.finish() twice) is a no-op, as AOSP's on a finishing record -- no second
            // result, no second terminate whose refusal would clear finishRequested.  Assumes, as the no-revival
            // block does, that an accepted TerminateSession / TerminateAbility ends the ability (OH's INITIAL
            // follows); a wedged ability that never sends INITIAL keeps the task ending (review ds-204-r4 S2;
            // deferring / bounding the terminate is T27).
            AdapterLog.i(TAG, "finish " + rec.shortName() + " ignored: task " + task.resolveTaskId()
                    + " is already being terminated");
            return;
        }
        // ActivityRecord.finishIfPossible -> finishActivityResults: the result
        // goes to resultTo before anything else happens.
        sendFinishResult(task, rec, resultCode, data);
        if (task.requestFinishIfLast(rec)) {
            if (data != null && task.originalRootToken != null) {
                CrossProcessResultBridge.stashFinishResult(task.originalRootToken, data);
            }
            // C: the last Activity of the task -> the OH ability ends; OH then
            // sends INITIAL for the root, which destroys the record.  From here
            // the task is not a reuse target (isUsable), before INITIAL arrives:
            // a NEW_TASK start right after this finish gets its own task (T19-B4).
            // requestFinishIfLast set finishRequested atomically with the check.
            AdapterLog.i(TAG, "finish last " + rec.shortName() + ": task " + task.resolveTaskId()
                    + " takes no Activity from now on (finishRequested)");
            Runnable afterPause = () -> {
                java.util.function.BooleanSupplier close = () -> {
                    if (task.ohDead || task.ohTerminating
                            || PendingOhLaunchGate.isDestroyed(task.originalRootToken)) {
                        return true;
                    }
                    OhTokenRegistry.markDestroying(rec.token);
                    if (terminateTask(task, resultCode, "finish last " + rec.shortName())) {
                        task.terminateRequested = true;
                        return true;
                    }
                    if (!task.finishWasDeferred) {
                        clearFinishRequested(task, "both terminate routes refused, the OH ability stays");
                    }
                    return false;
                };
                if (task.finishWasDeferred) {
                    PendingOhLaunchGate.finishAfterPause(task.originalRootToken, task.rootOhToken, close);
                } else if (!PendingOhLaunchGate.defer(task.originalRootToken, close,
                        () -> task.finishWasDeferred = true)) {
                    close.getAsBoolean();
                }
            };
            // Let the outstanding pause (or its existing timeout) flush the V12 start first.
            if (task.pendingOhStart) {
                task.finishWasDeferred = true;
                task.finishAfterPause = afterPause;
            } else {
                afterPause.run();
            }
            return;
        }
        if (task.finishRequested) {
            clearFinishRequested(task, "finish of " + rec.shortName() + " is not the task's last after all");
        }
        TaskActivityRecord top = task.effectiveTop();
        if (rec == top) {
            // A: finish the top -> pause, reveal the next, destroy after it drew.
            flushPending(task);
            boolean wasResumed = rec.state == TaskActivityRecord.State.RESUMED
                    || rec.state == TaskActivityRecord.State.RESUMING
                    || rec.state == TaskActivityRecord.State.PAUSING;
            rec.state = TaskActivityRecord.State.FINISHING;
            AdapterLog.i(TAG, "finish top " + rec.shortName() + " (wasResumed=" + wasResumed + ")");
            final Runnable reveal = () -> revealBelow(task, rec);
            if (wasResumed && schedulePause(rec, true /* finished */, false /* userLeaving */)) {
                awaitPause(task, rec, "finish " + rec.shortName(), reveal);
            } else {
                reveal.run();
            }
            return;
        }
        // B: finish below the top (incl. the OH root under others: the session
        // and ability stay, the new bottom becomes the logical root).
        rec.state = TaskActivityRecord.State.FINISHING;
        AdapterLog.i(TAG, "finish non-top " + rec.shortName()
                + (rec.ownsOhToken ? " (OH root; session kept)" : "")
                + (rec.deferred ? " (deferred, never instantiated)" : ""));
        if (task.drawWaitFor != null) {
            // A start is still waiting for its first frame: destroy with the
            // other below-top work at that point, as AOSP does at idle.
            task.drawWaitActions.add(() -> scheduleDestroy(task, rec));
        } else {
            scheduleDestroy(task, rec);
        }
    }

    private void revealBelow(TaskRecord task, TaskActivityRecord finishing) {
        TaskActivityRecord next = task.effectiveTop();
        if (next == null) {
            scheduleDestroy(task, finishing);
            return;
        }
        if (!task.ohForeground) {
            // Task is in the background: nothing is shown; the next one stays
            // stopped (or deferred) and is shown by the next OH FOREGROUND.
            diag("reveal " + next.shortName() + " deferred (task background)");
            scheduleDestroy(task, finishing);
            return;
        }
        if (!next.deferred && !next.ownsOhToken && next.state == TaskActivityRecord.State.INITIALIZING) {
            // r5l: next was pushed by an in-process start racing this finish's pause
            // (finish top -> startActivity before activityPaused, e.g. PixAI #527,
            // Hypic #553, MangoTV #598). Do not send a doomed ResumeActivityItem for
            // an unlaunched Activity or mutate its state out of INITIALIZING (which
            // would cause continueStart -> launchNow to skip LaunchActivityItem and
            // leave a phantom windowless top); arm drawWait so finishing is destroyed
            // once continueStart launches and draws next.
            armDrawWait(task, next);
            task.drawWaitActions.add(() -> scheduleDestroy(task, finishing));
            diag("reveal " + next.shortName() + " deferred to pending in-process launch");
            return;
        }
        if (next.visible && next.windowDrawn && !next.deferred) {
            // T4a: the next one was visible (and drawn) under a translucent /
            // floating top, so there is no first frame to wait for: it resumes
            // and the finishing one goes at once, as AOSP shows nothing new.
            diag("reveal " + next.shortName() + ": already visible behind " + finishing.shortName());
            if (!isResumedLike(next)) showRecord(task, next, false);
            scheduleDestroy(task, finishing);
            occludeBelow(task, next);
            applyTaskTop(task);
            return;
        }
        armDrawWait(task, next);
        task.drawWaitActions.add(() -> scheduleDestroy(task, finishing));
        if (!isResumedLike(next)) {
            // isForward=false: back navigation; the executor runs onRestart /
            // onStart for a stopped Activity before onResume.  A deferred
            // record is instantiated here (5.9).
            showRecord(task, next, false);
        } else {
            armDrawTimer(task);
        }
        applyTaskTop(task);
    }

    /**
     * Ends the task on the OH side the way an OH UIAbility terminateSelf does
     * under SceneBoard: ISession::TerminateSession on the task's session, so
     * SceneBoard runs its exit transition and closes the ability through AMS
     * (OH then sends INITIAL for the root).  A direct AMS TerminateAbility
     * bypasses SceneBoard and leaves it mid-transition (blurred wallpaper,
     * nothing focused).  AMS TerminateAbility remains only for a task whose
     * session is not addressable (never connected or already disconnected).
     *
     * @return whether OH accepted the terminate or the original OH target is already gone
     */
    private boolean terminateTask(TaskRecord task, int resultCode, String why) {
        Intent resultData = CrossProcessResultBridge.takeFinishResult(task.originalRootToken);
        int sessionId = task.sessionId;
        int rc = resultData != null
                ? adapter.window.WindowSessionAdapter.terminateSessionWithResult(
                        sessionId, resultCode, resultData)
                : adapter.window.WindowSessionAdapter.terminateSession(sessionId, resultCode);
        if (rc == 0) {
            AdapterLog.i(TAG, why + " -> ISession::TerminateSession(session " + sessionId
                    + ", code=" + resultCode + ") rc=0");
            return true;
        }
        AdapterLog.partial(TAG, why + ": ISession::TerminateSession(session " + sessionId
                + ") unavailable rc=" + rc);
        if (task.rootOhToken != 0L
                && !PendingOhLaunchGate.canSendAmsFallback(task.originalRootToken, task.rootOhToken)) return true;
        int amsRc = resultData != null
                ? ActivityClientControllerAdapter.terminateForTaskWithResult(
                        task.rootOhToken, resultCode, resultData)
                : ActivityClientControllerAdapter.terminateForTask(task.rootOhToken, resultCode);
        AdapterLog.i(TAG, why + " -> OH TerminateAbility(root 0x" + Long.toHexString(task.rootOhToken)
                + ", code=" + resultCode + ") rc=" + amsRc);
        return amsRc == 0;
    }

    /**
     * T19-B4: the task is not ending after all (the terminate was refused by both routes, or the finish was not the
     * last).  The flag would keep a live task out of every lookup for good; back to the state before the finish
     * request (a start may be reused into it again, as before T19-B4), logged.
     */
    private void clearFinishRequested(TaskRecord task, String why) {
        task.finishRequested = false;
        AdapterLog.partial(TAG, "task " + task.resolveTaskId() + ": finishRequested cleared (" + why + ")");
    }

    /** finishSubActivity / finish of a record: AOSP finishActivityResults. */
    private void sendFinishResult(TaskRecord task, TaskActivityRecord rec, int resultCode,
            Intent data) {
        TaskActivityRecord to = rec.resultTo;
        if (to == null) return;
        rec.resultTo = null;
        if (rec.requestCode < 0) return;
        // The client gets its own copy, as across the binder in AOSP.
        Intent copy = data == null ? null : new Intent(data);
        deliverResult(task, to, new ResultInfo(rec.resultWho, rec.requestCode, resultCode, copy),
                "finish " + rec.shortName());
    }

    // ==================== results / new intents (5.7) ====================

    /**
     * ActivityRecord.sendResult: a RESUMED target (incl. one whose resume is
     * already scheduled) gets ActivityResultItem now; otherwise the result is
     * queued and carried by its next resume / launch.  Main looper only.
     */
    private void deliverResult(TaskRecord task, TaskActivityRecord target, ResultInfo ri,
            String why) {
        if (target == null) return;
        if (!target.isLive() || !task.contains(target)) {
            diag("result (" + why + ") for " + target.shortName() + " dropped: target "
                    + target.state);
            return;
        }
        if (!target.deferred && (isResumedLike(target) || isOhRootAlreadyResumed(task, target))) {
            if (scheduleItems("ActivityResult " + target.shortName() + " (" + why + ")",
                    new ActivityResultItem(target.token, Collections.singletonList(ri)))) {
                return;
            }
        }
        target.addResult(ri);
        diag("result (" + why + ") queued on " + target.shortName()
                + " requestCode=" + ri.mRequestCode + " resultCode=" + ri.mResultCode);
    }

    private static boolean isOhRootAlreadyResumed(TaskRecord task, TaskActivityRecord target) {
        return task != null && !task.inProcess && target != null && target.ownsOhToken
                && target.state == TaskActivityRecord.State.INITIALIZING
                && task.ohForeground
                && ActivityClientControllerAdapter.isResumedToken(target.token);
    }

    /**
     * ActivityRecord.deliverNewIntentLocked: RESUMED / PAUSED target ->
     * NewIntentItem(resume = RESUMED) now; otherwise queued for its next
     * resume / launch.  Main looper only.
     */
    private void deliverNewIntent(TaskRecord task, TaskActivityRecord target, ReferrerIntent ri) {
        TaskActivityRecord.State s = target.state;
        boolean resumed = isResumedLike(target) || isOhRootAlreadyResumed(task, target);
        if (!target.deferred && (resumed || s == TaskActivityRecord.State.PAUSED)) {
            if (scheduleItems("NewIntent " + target.shortName() + " resume=" + resumed,
                    new NewIntentItem(target.token, Collections.singletonList(ri), resumed))) {
                return;
            }
        }
        target.addNewIntent(ri);
        diag("new intent queued on " + target.shortName() + " (" + s + ")");
    }

    /** ActivityStarter: the caller of a start that will never produce a result gets RESULT_CANCELED. */
    private void cancelStartResult(TaskRecord task, InProcessActivityStarter.StartRequest req) {
        if (req.resultTo == null || req.requestCode < 0) return;
        deliverResult(task, req.resultTo, new ResultInfo(req.resultWho, req.requestCode,
                Activity.RESULT_CANCELED, null), "start of " + req.targetName() + " reused an instance");
    }

    /**
     * A start the caller already got START_SUCCESS for (a queued clear-task / clear-top / reorder decision) whose task
     * is ending by the time the main looper runs it: handed to OH as a new task (NEW_TASK, on a copy of its launch
     * Intent), never dropped (review Codex on bb4df90c, 2).  Its result is cancelled, as before; the OH start takes no
     * requestCode.  A null caller lets the bridge attribute the start to the foreground Activity.
     */
    private void handOffEndingStart(TaskRecord task, InProcessActivityStarter.StartRequest req, String why) {
        cancelStartResult(task, req);
        Intent intent = new Intent(req.launchIntent);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        int rc = ActivityTaskManagerAdapter.startViaOh(intent, null);
        AdapterLog.w(TAG, why + "; task " + task.resolveTaskId() + " is ending -> start of " + req.targetName()
                + " handed to OH as a new task, rc=" + rc);
    }

    /** The decision's target vanished before the main looper ran it: plain start instead. */
    private void fallbackStart(TaskRecord task, InProcessActivityStarter.StartRequest req,
            String why) {
        if (task.ohTerminating || task.finishRequested) {
            handOffEndingStart(task, req, why);
            return;
        }
        AdapterLog.i(TAG, why + " -> plain in-process start of " + req.targetName());
        boolean pushed = req.bringingToFront && !task.ohForeground
                ? startWhenForeground(task, req.newRecord(task)) : startInProcess(task, req.newRecord(task));
        // Refused: an off-main finish() of the task's last Activity won the race (T19-B4, review ds-204-r4 N1).
        if (!pushed) cancelStartResult(task, req);
    }

    /** deliverToCurrentTopIfNeeded: singleTop onto the same top. */
    void deliverToTop(final TaskRecord task, final TaskActivityRecord top,
            final InProcessActivityStarter.StartRequest req) {
        runOnMain(() -> {
            if (!task.contains(top) || !top.isLive() || top.deferred
                    || task.effectiveTop() != top) {
                fallbackStart(task, req, "singleTop target " + top.shortName() + " no longer top");
                return;
            }
            cancelStartResult(task, req);
            deliverNewIntent(task, top, req.referrerIntent());
            mgr().dump("new intent to top " + top.shortName());
        });
    }

    /**
     * Task.performClearTop for {@code target}: finish every live record above
     * it (top-down; the top is paused first), then either reveal {@code target}
     * with the new intent ({@code reuse}) or finish it too and start a new
     * instance.
     */
    void clearTop(final TaskRecord task, final TaskActivityRecord target,
            final InProcessActivityStarter.StartRequest req, final boolean reuse) {
        runOnMain(() -> doClearTop(task, target, req, reuse));
    }

    private void doClearTop(final TaskRecord task, final TaskActivityRecord target,
            final InProcessActivityStarter.StartRequest req, final boolean reuse) {
        flushPending(task);
        // finishRequested (T19-B4, review Codex on 745b8af8, 2): the task's last Activity finished first; the start
        // is dropped by fallbackStart, no replacement is pushed into the ending task.
        if (task.ohTerminating || task.finishRequested || !task.contains(target) || !target.isLive()) {
            fallbackStart(task, req, "clear-top target " + target.shortName() + " gone or task ending");
            return;
        }
        List<TaskActivityRecord> doomed = task.liveAbove(target);
        if (!reuse) doomed.add(target);
        final TaskActivityRecord curTop = task.effectiveTop();
        if (reuse) {
            cancelStartResult(task, req);
            ReferrerIntent ri = req.referrerIntent();
            if (doomed.isEmpty()) {
                // Nothing above: the instance is the top already.
                deliverNewIntent(task, target, ri);
                mgr().dump("clear-top (top) " + target.shortName());
                return;
            }
            target.addNewIntent(ri);
        }
        final boolean topWasResumed = curTop != null && doomed.contains(curTop)
                && (isResumedLike(curTop) || curTop.state == TaskActivityRecord.State.PAUSING);
        // finishIfPossible for each (top-down): results to their resultTo.
        for (int i = 0; i < doomed.size(); i++) {
            TaskActivityRecord r = doomed.get(i);
            sendFinishResult(task, r, Activity.RESULT_CANCELED, null);
            r.state = TaskActivityRecord.State.FINISHING;
        }
        AdapterLog.i(TAG, "clear-top " + target.shortName() + ": " + doomed.size()
                + " record(s) finished" + (reuse ? ", instance reused" : ", new instance"));
        // Hidden records below the top go now; a visible one after the next top drew.
        final ArrayList<TaskActivityRecord> later = new ArrayList<>();
        for (int i = 0; i < doomed.size(); i++) {
            TaskActivityRecord r = doomed.get(i);
            if (r == curTop) continue;
            if (r.visible) {
                later.add(r);
            } else {
                scheduleDestroy(task, r);
            }
        }
        if (reuse) {
            final Runnable reveal = () -> {
                revealBelow(task, curTop);
                for (int i = 0; i < later.size(); i++) {
                    final TaskActivityRecord r = later.get(i);
                    afterTopDrawn(task, () -> scheduleDestroy(task, r));
                }
                mgr().dump("clear-top reveal " + target.shortName());
            };
            if (topWasResumed && schedulePause(curTop, true /* finished */, false /* userLeaving */)) {
                awaitPause(task, curTop, "clear-top " + target.shortName(), reveal);
            } else {
                reveal.run();
            }
            return;
        }
        // Recreate: the new instance goes on top; the finished old top is
        // destroyed after the new one drew, like a finish case A.
        final TaskActivityRecord rec = req.newRecord(task);
        if (req.bringingToFront && !task.ohForeground) {
            // Background task being brought to the front (5.10): nothing is
            // shown; the new instance starts on the task's OH FOREGROUND.
            pushPending(task, rec);
            if (curTop != null) scheduleDestroy(task, curTop);
            for (int i = 0; i < later.size(); i++) scheduleDestroy(task, later.get(i));
            mgr().dump("clear-top recreate (pending front) " + rec.shortName());
            return;
        }
        rec.visible = true;
        task.push(rec);
        mgr().registerRecord(task, rec);
        armDrawWait(task, rec);
        if (curTop != null) {
            final TaskActivityRecord old = curTop;
            task.drawWaitActions.add(() -> scheduleDestroy(task, old));
        }
        for (int i = 0; i < later.size(); i++) {
            final TaskActivityRecord r = later.get(i);
            task.drawWaitActions.add(() -> scheduleDestroy(task, r));
        }
        final Runnable launch = () -> launchNow(task, rec, curTop);
        if (topWasResumed && schedulePause(curTop, true /* finished */, false /* userLeaving */)) {
            awaitPause(task, curTop, "clear-top recreate " + rec.shortName(), launch);
        } else {
            launch.run();
        }
    }

    /**
     * REORDER_TO_FRONT: Task.moveActivityToFront(target) + new intent; the old
     * top is paused, the target shown and resumed, the old top stopped after
     * the target's first frame (like a start).
     */
    void reorderToFront(final TaskRecord task, final TaskActivityRecord target,
            final InProcessActivityStarter.StartRequest req) {
        runOnMain(() -> doReorderToFront(task, target, req));
    }

    private void doReorderToFront(final TaskRecord task, final TaskActivityRecord target,
            final InProcessActivityStarter.StartRequest req) {
        flushPending(task);
        if (task.ohTerminating || task.finishRequested || !task.contains(target) || !target.isLive()) {
            fallbackStart(task, req, "reorder target " + target.shortName() + " gone or task ending");
            return;
        }
        cancelStartResult(task, req);
        ReferrerIntent ri = req.referrerIntent();
        final TaskActivityRecord curTop = task.effectiveTop();
        if (curTop == target) {
            deliverNewIntent(task, target, ri);
            mgr().dump("reorder (already top) " + target.shortName());
            return;
        }
        target.addNewIntent(ri);
        task.moveToTop(target);
        if (!target.deferred) {
            int rc = adapter.window.WindowSessionAdapter.moveTaskWindowToTop(target.token);
            AdapterLog.i(TAG, "reorder-to-front " + target.shortName() + ": window to top rc=" + rc);
        }
        if (!task.ohForeground) {
            diag("reorder-to-front " + target.shortName() + " in background: shown on next FOREGROUND");
            applyTaskTop(task);
            mgr().dump("reorder (background) " + target.shortName());
            return;
        }
        armDrawWait(task, target);
        final Runnable show = () -> {
            if (!task.contains(target) || !target.isLive()) return;
            if (!isResumedLike(target)) {
                showRecord(task, target, true /* isForward */);
            } else {
                armDrawTimer(task);
            }
            applyTaskTop(task);
            mgr().dump("reorder-to-front " + target.shortName());
        };
        if (curTop != null && isResumedLike(curTop)) {
            curTop.state = TaskActivityRecord.State.PAUSING;
            if (schedulePause(curTop, false /* finished */, true /* userLeaving */)) {
                awaitPause(task, curTop, "reorder " + target.shortName(), show);
                return;
            }
        }
        show.run();
    }

    // ==================== OH session transactions (5.5) ====================

    void onOhTransactionOnMain(final TaskRecord task, final int ohState, final boolean isNewWant) {
        runOnMain(() -> onOhTransaction(task, ohState, isNewWant));
    }

    void onOhTransaction(TaskRecord task, int ohState, boolean isNewWant) {
        AdapterLog.i(TAG, "OH transaction state=" + ohState + " newWant=" + isNewWant
                + " for task " + task.resolveTaskId());
        flushPending(task);
        if (ohState == LifecycleAdapter.OH_STATE_INITIAL) {
            onOhInitial(task);
        } else if (ohState == LifecycleAdapter.OH_STATE_BACKGROUND_NEW) {
            onOhBackground(task);
        } else if (ohState == LifecycleAdapter.OH_STATE_FOREGROUND_NEW || isNewWant) {
            onOhForeground(task);
        } else {
            diag("OH state " + ohState + " has no in-process fan-out (INACTIVE is OH-internal)");
        }
        mgr().dump("OH state " + ohState);
    }

    private void onOhForeground(TaskRecord task) {
        // A BACKGROUND still held for V12 is superseded by this FOREGROUND.
        Runnable held = mHeldBackground.remove(task);
        if (held != null) {
            AdapterLog.i(TAG, "V12 held OH BACKGROUND of task " + task.resolveTaskId()
                    + " superseded by FOREGROUND");
        }
        mStopAfterOhStart.remove(task);
        task.ohForeground = true;
        task.touchActiveTime();
        task.coldStartAck.onForegroundTransaction();
        if (task.finishRequested && !task.ohTerminating) {
            // The task's last Activity finished (T19-B4) and OH brings the ability to the front before its INITIAL:
            // a moveTaskToFront (StartAbility of the root), an isNewWant re-launch, or the cold start's own
            // FOREGROUND.  A finished Activity does not come back (AOSP never resumes a finishing record): answered
            // like an empty stack, nothing is shown.  The terminate was accepted (a refused one clears the flag), so
            // OH's INITIAL follows; it is not sent again.
            // The ack only (sendForegroundAck skips focus and task top for a finishing task; review ds-204-r2 N9).
            // ColdStartAck: an owed cold-start answer is consumed here; a not-owed one stays unsent, and the root's
            // first-frame gate never fires -- the finished record is never shown.
            AdapterLog.partial(TAG, "OH FOREGROUND for task " + task.resolveTaskId()
                    + " whose last Activity finished -> not revived");
            sendForegroundAck(task, "finished task, not revived");
            return;
        }
        TaskActivityRecord top = task.effectiveTop();
        if (top == null) {
            sendForegroundAck(task, "empty stack");
            return;
        }
        if (top == task.pendingFrontStart && startPendingIfForeground(task, "OH FOREGROUND")) {
            // The task was brought to the front for this start (5.10): the
            // normal start sequence runs; the ack waits for its first frame.
            requestForegroundAck(task, false);
            return;
        }
        boolean already = top.state == TaskActivityRecord.State.RESUMED;
        if (!already && top.state != TaskActivityRecord.State.RESUMING) {
            top.windowDrawn = false;
            showRecord(task, top, true);
        }
        // T4a: records visible behind a translucent / floating top come back
        // started and paused; the occluded rest stays stopped.
        if (!top.occludesParent && task.drawWaitFor == null) occludeBelow(task, top);
        requestForegroundAck(task, already);
        if (already) confirmTrampolineReceipts(task, top.token);
    }

    private void onOhBackground(TaskRecord task) {
        if (holdBackgroundAfterOhStart(task)) return;
        onOhBackgroundNow(task);
    }

    private void onOhBackgroundNow(TaskRecord task) {
        task.ohForeground = false;
        // Converge a start still waiting for its first frame (stops the
        // covered records) before the top itself goes.
        completeDrawWait(task, "background");
        if (task.pendingOhAck == TaskRecord.OhAck.FOREGROUND) {
            cancelOhAckTimer(task);
            task.pendingOhAck = TaskRecord.OhAck.NONE;
        }
        task.coldStartAck.cancel();
        TaskActivityRecord top = task.effectiveTop();
        if (top != null) {
            TaskActivityRecord.State s = top.state;
            if (s == TaskActivityRecord.State.RESUMED || s == TaskActivityRecord.State.RESUMING
                    || s == TaskActivityRecord.State.PAUSED || s == TaskActivityRecord.State.PAUSING) {
                if (top.noHistory && task.liveCount() > 1) {
                    // AOSP "stop-no-history": finished instead of stopped.
                    AdapterLog.i(TAG, "stop-no-history (OH BACKGROUND): finish " + top.shortName());
                    setVisible(top, false);
                    top.windowDrawn = false;
                    doFinish(task, top, Activity.RESULT_CANCELED, null);
                } else {
                    if (top.noHistory) {
                        AdapterLog.partial(TAG, "noHistory " + top.shortName() + " is the last Activity"
                                + " of task " + task.resolveTaskId() + ": stopped on OH BACKGROUND, not"
                                + " finished (ending the OH ability from a background transition is T3)");
                    }
                    if (scheduleStop(top)) top.state = TaskActivityRecord.State.STOPPING;
                    setVisible(top, false);
                    top.windowDrawn = false;
                }
            }
            // T4a: the records kept visible behind a translucent top go too.
            for (TaskActivityRecord r : task.snapshot()) {
                if (r == top || r.deferred || !r.isLive() || !r.visible) continue;
                TaskActivityRecord.State rs = r.state;
                if (rs == TaskActivityRecord.State.PAUSED || rs == TaskActivityRecord.State.PAUSING
                        || rs == TaskActivityRecord.State.RESUMED
                        || rs == TaskActivityRecord.State.RESUMING) {
                    if (scheduleStop(r)) r.state = TaskActivityRecord.State.STOPPING;
                }
                setVisible(r, false);
                r.windowDrawn = false;
            }
        }
        // Same point the legacy path acknowledges: right after the stop went out.
        if (!task.ohDead) {
            int rc = ActivityClientControllerAdapter.ohTransitionDoneForTask(task.rootOhToken,
                    OH_ACK_BACKGROUND);
            AdapterLog.i(TAG, "OH BACKGROUND ack (root 0x" + Long.toHexString(task.rootOhToken)
                    + ") rc=" + rc);
        }
    }

    private void onOhInitial(final TaskRecord task) {
        task.ohTerminating = true;
        cancelDrawWait(task);
        if (task.pendingOhAck == TaskRecord.OhAck.FOREGROUND) cancelOhAckTimer(task);
        task.coldStartAck.cancel();
        task.pendingOhAck = TaskRecord.OhAck.INITIAL;
        List<TaskActivityRecord> s = task.snapshot();
        for (int i = s.size() - 1; i >= 0; i--) {
            TaskActivityRecord r = s.get(i);
            if (r.state == TaskActivityRecord.State.DESTROYED) continue;
            scheduleDestroy(task, r);
        }
        if (task.isEmpty()) {
            ackInitial(task, "already empty");
            dropTaskOnce(task);
            return;
        }
        cancelOhAckTimer(task);
        Runnable t = () -> {
            if (!task.initialAcked) {
                AdapterLog.partial(TAG, "T1 INITIAL ack after " + INITIAL_ACK_TIMEOUT_MS
                        + " ms with " + task.size() + " record(s) still alive");
                ackInitial(task, "timeout");
            }
        };
        task.ohAckTimeout = t;
        mMain.postDelayed(t, INITIAL_ACK_TIMEOUT_MS);
    }

    private void requestForegroundAck(final TaskRecord task, boolean immediate) {
        cancelOhAckTimer(task);
        task.pendingOhAck = TaskRecord.OhAck.FOREGROUND;
        if (immediate) {
            sendForegroundAck(task, "top already resumed");
            return;
        }
        Runnable t = () -> {
            if (task.pendingOhAck == TaskRecord.OhAck.FOREGROUND) {
                sendForegroundAck(task, "timeout " + FG_ACK_TIMEOUT_MS + " ms");
            }
        };
        task.ohAckTimeout = t;
        mMain.postDelayed(t, FG_ACK_TIMEOUT_MS);
        checkForegroundAck(task);
    }

    /**
     * The owed cold-start answer when the resumed top draws nothing within FG_ACK_TIMEOUT_MS: sent only while that
     * same top is still the effective top and RESUMED (ColdStartAck.fallbackMaySend), never unconditionally.
     */
    private void armOwedForegroundFallback(final TaskRecord task, final TaskActivityRecord rec) {
        cancelOhAckTimer(task);
        Runnable t = () -> {
            TaskActivityRecord top = task.effectiveTop();
            if (ColdStartAck.fallbackMaySend(task.pendingOhAck == TaskRecord.OhAck.FOREGROUND,
                    top == rec && top.state == TaskActivityRecord.State.RESUMED)) {
                sendForegroundAck(task, "owed cold start: " + rec.shortName() + " resumed, no frame in "
                        + FG_ACK_TIMEOUT_MS + " ms");
            }
        };
        task.ohAckTimeout = t;
        mMain.postDelayed(t, FG_ACK_TIMEOUT_MS);
    }

    private void checkForegroundAck(TaskRecord task) {
        if (task.pendingOhAck != TaskRecord.OhAck.FOREGROUND) return;
        TaskActivityRecord top = task.effectiveTop();
        if (top != null && top.state == TaskActivityRecord.State.RESUMED && top.windowDrawn) {
            sendForegroundAck(task, "top resumed + drawn");
        }
    }

    private void sendForegroundAck(TaskRecord task, String why) {
        cancelOhAckTimer(task);
        task.pendingOhAck = TaskRecord.OhAck.NONE;
        if (task.ohDead) return;
        if (!task.coldStartAck.driverMaySend()) {
            AdapterLog.i(TAG, "OH FOREGROUND ack (" + why + ") skipped: the cold start was already answered by the"
                    + " first-frame path (root 0x" + Long.toHexString(task.rootOhToken) + ")");
            return;
        }
        int rc = ActivityClientControllerAdapter.ohTransitionDoneForTask(task.rootOhToken,
                OH_ACK_FOREGROUND);
        AdapterLog.i(TAG, "OH FOREGROUND ack (" + why + ", root 0x"
                + Long.toHexString(task.rootOhToken) + ") rc=" + rc);
        // A task whose last Activity finished (T19-B4) gets the ack only: no focus request, and its finished record
        // is not made the session's input target (review ds-204-r2 N9).
        if (task.finishRequested) return;
        adapter.window.WindowSessionAdapter.requestFocusForOhToken(task.rootOhToken);
        applyTaskTop(task);
    }

    private void ackInitial(TaskRecord task, String why) {
        cancelOhAckTimer(task);
        if (task.initialAcked) return;
        task.initialAcked = true;
        task.pendingOhAck = TaskRecord.OhAck.NONE;
        if (task.ohDead) return;
        int rc = ActivityClientControllerAdapter.ohTransitionDoneForTask(task.rootOhToken,
                OH_ACK_INITIAL);
        AdapterLog.i(TAG, "OH INITIAL ack (" + why + ", root 0x"
                + Long.toHexString(task.rootOhToken) + ") rc=" + rc);
    }

    private void cancelOhAckTimer(TaskRecord task) {
        Runnable t = task.ohAckTimeout;
        if (t != null) {
            mMain.removeCallbacks(t);
            task.ohAckTimeout = null;
        }
    }

    /** AdapterTaskManager.dropTask at most once per task (a deferred drop can empty the stack early). */
    private static void dropTaskOnce(TaskRecord task) {
        if (task.dropped) return;
        task.dropped = true;
        mgr().dropTask(task);
    }

    // ==================== step bookkeeping ====================

    /** Wait for activityPaused(prev) (PAUSE_TIMEOUT_MS fallback), then run {@code cont}. */
    private void awaitPause(final TaskRecord task, TaskActivityRecord prev, String what,
            final Runnable cont) {
        flushPending(task);
        task.pendingPauseToken = prev.token;
        task.pendingContinuation = cont;
        task.pendingWhat = what;
        Runnable timeout = () -> {
            if (task.pendingContinuation == cont) {
                AdapterLog.partial(TAG, "T1 activityPaused(" + prev.shortName() + ") not reported within "
                        + PAUSE_TIMEOUT_MS + " ms -> continue " + what);
                flushPending(task);
            }
        };
        task.pendingTimeout = timeout;
        mMain.postDelayed(timeout, PAUSE_TIMEOUT_MS);
        diag("waiting activityPaused(" + prev.shortName() + ") for " + what);
    }

    /** Run the pending continuation now (state converges before the next step). */
    private void flushPending(TaskRecord task) {
        Runnable c = task.pendingContinuation;
        if (c == null) return;
        if (task.pendingTimeout != null) mMain.removeCallbacks(task.pendingTimeout);
        task.pendingContinuation = null;
        task.pendingOhStart = false;
        task.pendingTimeout = null;
        task.pendingPauseToken = null;
        diag("continue " + task.pendingWhat);
        task.pendingWhat = null;
        Runnable finish = task.finishAfterPause;
        task.finishAfterPause = null;
        try {
            c.run();
        } finally {
            if (finish != null) finish.run();
        }
    }

    /** {@code top} became the visible top: below-top work waits for its first frame. */
    private void armDrawWait(TaskRecord task, TaskActivityRecord top) {
        if (task.drawWaitFor != null && task.drawWaitFor != top) {
            completeDrawWait(task, "superseded by " + top.shortName());
        }
        task.drawWaitFor = top;
        top.windowDrawn = false;
    }

    /** Run {@code action} after the awaited top's first frame, or now when nothing is awaited. */
    private void afterTopDrawn(TaskRecord task, Runnable action) {
        if (task.drawWaitFor != null) {
            task.drawWaitActions.add(action);
        } else {
            action.run();
        }
    }

    private void armDrawTimer(final TaskRecord task) {
        final TaskActivityRecord w = task.drawWaitFor;
        if (w == null) return;
        if (task.drawWaitTimeout != null) mMain.removeCallbacks(task.drawWaitTimeout);
        Runnable t = () -> {
            if (task.drawWaitFor == w) {
                AdapterLog.partial(TAG, "T1 " + w.shortName() + " drew nothing within "
                        + DRAW_TIMEOUT_MS + " ms of RESUMED -> occlude below anyway");
                completeDrawWait(task, "timeout");
            }
        };
        task.drawWaitTimeout = t;
        mMain.postDelayed(t, DRAW_TIMEOUT_MS);
    }

    private void cancelDrawWait(TaskRecord task) {
        if (task.drawWaitTimeout != null) mMain.removeCallbacks(task.drawWaitTimeout);
        task.drawWaitTimeout = null;
        task.drawWaitFor = null;
        task.drawWaitActions.clear();
    }

    /** First frame of the awaited top (or fallback): occlude below, run queued work, re-apply top. */
    private void completeDrawWait(TaskRecord task, String why) {
        TaskActivityRecord w = task.drawWaitFor;
        if (w == null) return;
        if (task.drawWaitTimeout != null) mMain.removeCallbacks(task.drawWaitTimeout);
        task.drawWaitTimeout = null;
        task.drawWaitFor = null;
        List<Runnable> actions = new ArrayList<>(task.drawWaitActions);
        task.drawWaitActions.clear();
        diag("top " + w.shortName() + " settled (" + why + "), " + actions.size() + " queued action(s)");
        if (task.effectiveTop() == w) {
            occludeBelow(task, w);
        }
        for (int i = 0; i < actions.size(); i++) {
            try {
                actions.get(i).run();
            } catch (Throwable t) {
                AdapterLog.e(TAG, "queued task action failed", t);
            }
        }
        applyTaskTop(task);
    }

    /**
     * Visibility below {@code top}, AOSP EnsureActivitiesVisibleHelper: walking
     * down from the top, every record up to and including the first one that
     * occludes its parent stays visible (and paused -- only the top is
     * resumed); everything under that is hidden and stopped, a no-history
     * record finished instead (AOSP "stop-no-history").  A translucent /
     * floating top therefore keeps the Activity below it on screen (T4a,
     * design 5.11).  Deferred records are never shown, so they are skipped.
     */
    private void occludeBelow(TaskRecord task, TaskActivityRecord top) {
        List<TaskActivityRecord> s = task.snapshot();
        int idx = s.indexOf(top);
        boolean behindOccluded = top.occludesParent;
        for (int i = idx - 1; i >= 0; i--) {
            TaskActivityRecord r = s.get(i);
            if (!behindOccluded && r.deferred) {
                // startActivities lower record under a translucent top: AOSP
                // would instantiate it to show it; it is shown when revealed.
                AdapterLog.partial(TAG, "T4a deferred " + r.shortName() + " under translucent "
                        + top.shortName() + " stays uninstantiated (shown when revealed)");
                behindOccluded = true;
                continue;
            }
            if (r.deferred) continue;
            if (!behindOccluded) {
                if (r.isLive()) keepVisibleBehind(r, top);
                behindOccluded = r.occludesParent;
                continue;
            }
            TaskActivityRecord.State st = r.state;
            if (st == TaskActivityRecord.State.RESUMED || st == TaskActivityRecord.State.RESUMING
                    || st == TaskActivityRecord.State.PAUSED || st == TaskActivityRecord.State.PAUSING) {
                setVisible(r, false);
                r.windowDrawn = false;
                if (r.noHistory) {
                    finishNoHistory(task, r);
                } else if (scheduleStop(r)) {
                    r.state = TaskActivityRecord.State.STOPPING;
                }
            } else if (r.visible && r.isLive()) {
                setVisible(r, false);
            }
        }
    }

    /**
     * T4a: {@code r} sits in the visible run under a translucent / floating
     * {@code top}.  AOSP keeps it visible and paused: a resumed one is paused
     * (normally already done by the start of the top), a stopped one is made
     * visible and brought to the started-then-paused state
     * (ActivityRecord.makeVisibleIfNeeded -> StartActivityItem, then
     * makeActiveIfNeeded -> PauseActivityItem).
     */
    private void keepVisibleBehind(TaskActivityRecord r, TaskActivityRecord top) {
        TaskActivityRecord.State st = r.state;
        if (st == TaskActivityRecord.State.PAUSED || st == TaskActivityRecord.State.PAUSING) {
            if (!r.visible) setVisible(r, true);
            return;
        }
        if (st == TaskActivityRecord.State.RESUMED || st == TaskActivityRecord.State.RESUMING) {
            if (!r.visible) setVisible(r, true);
            if (schedulePause(r, false, false)) r.state = TaskActivityRecord.State.PAUSING;
            return;
        }
        if (st == TaskActivityRecord.State.STOPPED || st == TaskActivityRecord.State.STOPPING) {
            setVisible(r, true);
            r.windowDrawn = false;
            boolean ok = scheduleItems("Start " + r.shortName() + " (visible behind "
                    + top.shortName() + ")", new StartActivityItem(r.token, null));
            ok = ok && scheduleItems("Pause " + r.shortName() + " (visible behind "
                    + top.shortName() + ")", new PauseActivityItem(r.token));
            if (ok) r.state = TaskActivityRecord.State.PAUSED;
            diag("T4a " + r.shortName() + " visible+paused behind " + top.shortName());
        }
    }

    // ==================== translucency (T4a, design 5.11) ====================

    /** Translucent-conversion waits: record being drawn -> converted Activity token. */
    private final java.util.HashMap<IBinder, IBinder> mConversionWaits = new java.util.HashMap<>();
    /** AOSP Task TRANSLUCENT_CONVERSION_TIMEOUT. */
    private static final long TRANSLUCENT_CONVERSION_TIMEOUT_MS = 2000L;

    /**
     * ActivityClientController.convertToTranslucent / convertFromTranslucent:
     * AOSP ActivityRecord.setOccludesParent.  Returns whether the value
     * changed (the binder result); the visibility below is re-evaluated on the
     * main looper.  For a conversion to translucent, the client's
     * onTranslucentConversionComplete is driven once the record that becomes
     * visible below has drawn (AOSP Task.notifyActivityDrawnLocked ->
     * scheduleTranslucentConversionComplete), false after the AOSP timeout.
     */
    boolean setOccludes(final IBinder token, final boolean occludes) {
        final TaskActivityRecord rec = mgr().recordOf(token);
        final TaskRecord task = mgr().taskOf(token);
        if (rec == null || task == null) return false;
        if (rec.occludesParent == occludes) return false;
        rec.occludesParent = occludes;
        AdapterLog.i(TAG, "setOccludesParent " + rec.shortName() + " -> " + occludes);
        runOnMain(() -> {
            TaskActivityRecord top = task.effectiveTop();
            if (top == null || !task.ohForeground || task.drawWaitFor != null) {
                // Background: re-evaluated on the next OH FOREGROUND; a start in
                // flight: re-evaluated when its first frame settles.
                if (!occludes) conversionComplete(token, true, "deferred evaluation");
                return;
            }
            List<TaskActivityRecord> s = task.snapshot();
            TaskActivityRecord newlyShown = null;
            if (!occludes) {
                int idx = s.indexOf(rec);
                for (int i = idx - 1; i >= 0; i--) {
                    TaskActivityRecord r = s.get(i);
                    if (r.deferred || !r.isLive()) continue;
                    if (!r.visible) newlyShown = r;
                    break;
                }
            }
            occludeBelow(task, top);
            if (!occludes) {
                if (newlyShown == null || newlyShown.windowDrawn) {
                    conversionComplete(token, true, "nothing to draw below");
                } else {
                    final IBinder awaited = newlyShown.token;
                    mConversionWaits.put(awaited, token);
                    mMain.postDelayed(() -> {
                        if (mConversionWaits.remove(awaited) != null) {
                            conversionComplete(token, false, "timeout "
                                    + TRANSLUCENT_CONVERSION_TIMEOUT_MS + " ms");
                        }
                    }, TRANSLUCENT_CONVERSION_TIMEOUT_MS);
                }
            }
        });
        return true;
    }

    /** The record below drew: complete a pending translucent conversion. */
    private void checkConversionWait(IBinder drawnToken) {
        IBinder converted = mConversionWaits.remove(drawnToken);
        if (converted != null) conversionComplete(converted, true, "below drawn");
    }

    private static void conversionComplete(IBinder token, boolean drawComplete, String why) {
        try {
            IApplicationThread app = appThread();
            if (app == null) return;
            app.scheduleTranslucentConversionComplete(token, drawComplete);
            diag("translucent conversion complete drawComplete=" + drawComplete + " (" + why + ")");
        } catch (Throwable t) {
            AdapterLog.e(TAG, "scheduleTranslucentConversionComplete failed", t);
        }
    }

    /** AOSP "stop-no-history": finishIfPossible(RESULT_CANCELED) instead of a stop. */
    private void finishNoHistory(TaskRecord task, TaskActivityRecord r) {
        AdapterLog.i(TAG, "stop-no-history: finish " + r.shortName()
                + (r.ownsOhToken ? " (OH root; session kept)" : ""));
        sendFinishResult(task, r, Activity.RESULT_CANCELED, null);
        r.state = TaskActivityRecord.State.FINISHING;
        scheduleDestroy(task, r);
    }

    void applyTaskTopOnMain(final TaskRecord task) {
        runOnMain(() -> applyTaskTop(task));
    }

    /** Session properties follow the top (design 5.4): orientation, bars, input, focus. */
    private void applyTaskTop(TaskRecord task) {
        TaskActivityRecord top = task.effectiveTop();
        if (top == null || task.sessionId <= 0) return;
        List<TaskActivityRecord> s = task.snapshot();
        IBinder[] tokens = new IBinder[s.size()];
        for (int i = 0; i < tokens.length; i++) tokens[i] = s.get(i).token;
        try {
            task.inputTargetWindowId = adapter.window.WindowSessionAdapter.applyTaskTop(
                    task.sessionId, top.token, tokens);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "applyTaskTop failed", t);
        }
    }

    // ==================== transactions ====================

    /**
     * Make {@code r} the shown top: a deferred record is instantiated
     * (LaunchActivityItem + Resume), any other is made visible and resumed.
     * Sets RESUMING on success.
     */
    private boolean showRecord(TaskRecord task, TaskActivityRecord r, boolean isForward) {
        if (r.deferred) return launchDeferred(task, r);
        setVisible(r, true);
        if (scheduleResume(r, isForward)) {
            r.state = TaskActivityRecord.State.RESUMING;
            return true;
        }
        return false;
    }

    /**
     * Instantiate a startActivities deferred record now that it is revealed
     * (5.9): LaunchActivityItem (carrying its queued results / new intents) +
     * ResumeActivityItem, isForward=false (back navigation).
     */
    private boolean launchDeferred(TaskRecord task, TaskActivityRecord r) {
        r.deferred = false;
        r.state = TaskActivityRecord.State.RESUMING;
        r.visible = true;
        r.windowDrawn = false;
        AdapterLog.i(TAG, "instantiate deferred " + r.shortName() + " on task " + task.resolveTaskId());
        if (ActivityLaunchHelper.scheduleLaunch(r, false /* isForward */, true /* alsoResume */)) {
            mgr().dump("deferred launched " + r.shortName());
            return true;
        }
        AdapterLog.e(TAG, "deferred launch of " + r.shortName() + " failed; record dropped");
        r.state = TaskActivityRecord.State.FINISHING;
        r.destroyScheduled = true;
        onActivityDestroyed(r.token);
        return false;
    }

    private static void setVisible(TaskActivityRecord r, boolean visible) {
        r.visible = visible;
        LifecycleAdapter.setTaskAppVisibility(r.token, visible);
    }

    private static IApplicationThread appThread() {
        ActivityThread at = ActivityThread.currentActivityThread();
        return at == null ? null : at.getApplicationThread();
    }

    private static boolean scheduleItems(String what,
            android.app.servertransaction.ClientTransactionItem... items) {
        try {
            IApplicationThread app = appThread();
            if (app == null) {
                AdapterLog.e(TAG, what + ": ApplicationThread not available");
                return false;
            }
            ClientTransaction tx = new ClientTransaction(app);
            for (int i = 0; i < items.length; i++) {
                if (items[i] != null) tx.addTransactionItem(items[i]);
            }
            app.scheduleTransaction(tx);
            diag("scheduled " + what);
            return true;
        } catch (Throwable t) {
            AdapterLog.e(TAG, what + " failed", t);
            return false;
        }
    }

    private static boolean schedulePause(TaskActivityRecord r, boolean finished, boolean userLeaving) {
        // dontReport=false: the client reports activityPaused, which the driver waits for.
        return scheduleItems("Pause " + r.shortName() + " finished=" + finished,
                new PauseActivityItem(r.token, finished, userLeaving,
                        false /* dontReport */, false /* autoEnteringPip */));
    }

    private static boolean scheduleStop(TaskActivityRecord r) {
        return scheduleItems("Stop " + r.shortName(), new StopActivityItem(r.token));
    }

    /**
     * Resume, carrying what AOSP resumeTopActivity / the legacy RESUMED
     * dispatch carry, in AOSP order: ActivityResultItem (results queued on the
     * record + results parked by PermissionRequestBridge) -> NewIntentItem
     * (resume=false; queued new intents) -> a configuration change decided now
     * (ConfigurationChangeDispatcher.replayIfPending) -> ResumeActivityItem.
     */
    private static boolean scheduleResume(TaskActivityRecord r, boolean isForward) {
        List<ResultInfo> own = null;
        List<ReferrerIntent> intents = null;
        try {
            IApplicationThread app = appThread();
            if (app == null) {
                AdapterLog.e(TAG, "Resume " + r.shortName() + ": ApplicationThread not available");
                return false;
            }
            ClientTransaction tx = new ClientTransaction(app);
            ArrayList<ResultInfo> results = new ArrayList<>();
            List<ResultInfo> parked = PermissionRequestBridge.takePendingResults(r.token);
            if (parked != null) results.addAll(parked);
            own = r.takeResults();
            if (own != null) results.addAll(own);
            if (!results.isEmpty()) {
                tx.addTransactionItem(new ActivityResultItem(r.token, results));
            }
            intents = r.takeNewIntents();
            if (intents != null) {
                // resume=true as AOSP 17 TaskFragment.resumeTopActivity: the
                // executor first cycles a stopped Activity to ON_START, so the
                // order is onRestart -> onStart -> onNewIntent -> onResume
                // (device 2026-11-11: resume=false gave onNewIntent before onRestart).
                tx.addTransactionItem(new NewIntentItem(r.token, intents, true /* resume */));
            }
            ConfigurationChangeDispatcher.replayIfPending(r.token, tx);
            tx.addTransactionItem(new ResumeActivityItem(r.token, isForward,
                    false /* shouldSendCompatFakeFocus */));
            app.scheduleTransaction(tx);
            diag("scheduled Resume " + r.shortName() + " isForward=" + isForward
                    + (results.isEmpty() ? "" : " results=" + results.size())
                    + (intents == null ? "" : " newIntents=" + intents.size()));
            return true;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "Resume " + r.shortName() + " failed", t);
            // Keep the record's own queue for the next resume.
            if (own != null) for (ResultInfo ri : own) r.addResult(ri);
            if (intents != null) for (ReferrerIntent i : intents) r.addNewIntent(i);
            return false;
        }
    }

    private void scheduleDestroy(TaskRecord task, TaskActivityRecord r) {
        if (r.destroyScheduled || r.state == TaskActivityRecord.State.DESTROYED) return;
        r.destroyScheduled = true;
        r.state = TaskActivityRecord.State.FINISHING;
        if (r.deferred) {
            if (task.pendingFrontStart == r) task.pendingFrontStart = null;
            // Never instantiated: nothing to tell the client; drop the record
            // and its token registrations (5.9).
            diag("deferred " + r.shortName() + " dropped (never instantiated)");
            onActivityDestroyed(r.token);
            return;
        }
        OhTokenRegistry.markDestroying(r.token);
        if (!scheduleItems("Destroy " + r.shortName(), new DestroyActivityItem(r.token, true /* finished */))) {
            // Keep the stack truthful even when the client could not be told.
            onActivityDestroyed(r.token);
        }
    }
}
