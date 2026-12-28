/*
 * InProcessActivityStarter.java
 *
 * Start decision of the in-process task model (Android_Task_InProcess_design
 * 5.2 / 5.10), in AOSP 17 ActivityStarter order, for tasks of THIS process:
 *
 *   setInitialState      adjustLaunchFlagsToDocumentMode, singleInstancePerTask
 *                        -> NEW_TASK, sendNewTaskResultRequestIfNeeded (an
 *                        explicit NEW_TASK cancels the result at once),
 *                        NEW_DOCUMENT without resultTo -> NEW_TASK, NEW_TASK +
 *                        documentLaunchMode always -> MULTIPLE_TASK
 *   computeLaunchingTaskFlags  no source Activity (resultTo null: Application /
 *                        Service context), source singleInstance, target
 *                        singleTask / singleInstance -> NEW_TASK
 *   resolveReusableTask  (NEW_TASK && !MULTIPLE_TASK) || singleTask ||
 *                        singleInstance, without resultTo:
 *                        AdapterTaskManager.findReusableTask (root class, else
 *                        rootAffinity); singleInstance only by the task root
 *   computeTargetTask    no reuse: NEW_TASK without resultTo -> new task via OH
 *                        (NOT_HANDLED); otherwise the source's task
 *   complyActivityFlags  on the target task: NEW_TASK|CLEAR_TASK -> clear task;
 *                        CLEAR_TOP / singleTask / singleInstance(PerTask) /
 *                        document into-existing -> performClearTop; REORDER_TO_FRONT;
 *                        target == task root class -> new intent to a singleTop
 *                        top, push for a different intent filter, or just bring
 *                        the task to the front (START_TASK_TO_FRONT)
 *   deliverToCurrentTopIfNeeded  singleTop onto the same top
 *
 * A reused task that is not OH-foreground is first brought to the front by
 * OH StartAbility of its root ability (SINGLETON reuse, design 8 V1 / V3);
 * a record pushed into it is started by the driver on the following OH
 * FOREGROUND.  Targets of another package / process, singleInstance targets
 * without their own task, and new tasks keep the OH path (NOT_HANDLED).
 *
 * T2 paths (source task: results, singleTop, CLEAR_TOP, REORDER_TO_FRONT,
 * NO_HISTORY, startActivities fold) are unchanged.
 */
package adapter.activity;

import adapter.core.AdapterLog;

import android.app.ActivityManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.os.Bundle;
import android.os.IBinder;

import com.android.internal.content.ReferrerIntent;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

public final class InProcessActivityStarter {

    private static final String TAG = AdapterTaskManager.TAG;

    /** Returned when the start is not taken in-process; the caller continues on the OH path. */
    public static final int NOT_HANDLED = Integer.MIN_VALUE;

    /**
     * A start this class resolved to an Activity of this package and then
     * handed to OH (new task, singleInstance, other affinity, other process).
     * It carries the launch flags computed here (AOSP ActivityStarter
     * setInitialState / computeLaunchingTaskFlags, V11); its presence means the
     * target is resolved, so the caller may follow ActivityStarter order and
     * pause the source before the OH launch (V12).
     */
    public static final class OhHandOff {
        public final int launchFlags;

        OhHandOff(int launchFlags) {
            this.launchFlags = launchFlags;
        }
    }

    /**
     * The hand-off travels to the OH path on the calling thread, keyed by the
     * Intent's identity: the app's Intent is the app's own object in this
     * process, so it is never modified (AOSP works on a copy in system_server).
     */
    private static final ThreadLocal<Object[]> sOhHandOff = new ThreadLocal<>();

    private static int handOffToOh(Intent intent, int flags) {
        sOhHandOff.set(new Object[] { intent, new OhHandOff(flags) });
        return NOT_HANDLED;
    }

    /**
     * The hand-off recorded for {@code intent} by the tryStart that just
     * returned NOT_HANDLED, or null when this class did not resolve it
     * (another app, implicit without a local match, or not tried).  Consumes it.
     */
    public static OhHandOff takeOhHandOff(Intent intent) {
        Object[] e = sOhHandOff.get();
        sOhHandOff.remove();
        if (intent == null || e == null || e[0] != intent) return null;
        OhHandOff h = (OhHandOff) e[1];
        if (h.launchFlags != intent.getFlags() && AdapterTaskManager.DIAG) {
            AdapterLog.i(TAG, "OH path launch flags 0x" + Integer.toHexString(h.launchFlags)
                    + " (intent 0x" + Integer.toHexString(intent.getFlags()) + ")");
        }
        return h;
    }

    /**
     * Android launch flags for {@code intent} on the OH path: the hand-off's,
     * else the Intent's own.  Consumes the hand-off.
     */
    public static int takeOhLaunchFlags(Intent intent) {
        OhHandOff h = takeOhHandOff(intent);
        if (h != null) return h.launchFlags;
        return intent != null ? intent.getFlags() : 0;
    }

    /**
     * Non-consuming peek of the OH launch flags computed for {@code intent},
     * used by same-package transition retries after {@link #takeOhHandOff} has
     * consumed the initial hand-off.
     */
    public static int peekOhLaunchFlags(Intent intent) {
        Object[] e = sOhHandOff.get();
        if (intent != null && e != null && e[0] == intent) {
            return ((OhHandOff) e[1]).launchFlags;
        }
        return intent != null ? intent.getFlags() : 0;
    }

    /** Flags a startActivities set cannot carry when folded in-process (5.9). */
    private static final int T3_TASK_FLAGS =
            Intent.FLAG_ACTIVITY_NEW_TASK
            | Intent.FLAG_ACTIVITY_CLEAR_TASK
            | Intent.FLAG_ACTIVITY_MULTIPLE_TASK
            | Intent.FLAG_ACTIVITY_NEW_DOCUMENT;

    // complyActivityFlags outcomes.
    private static final int A_PUSH = 0;
    private static final int A_CLEAR_TASK = 1;
    private static final int A_CLEAR_TOP_REUSE = 2;
    private static final int A_CLEAR_TOP_RECREATE = 3;
    private static final int A_REORDER = 4;
    private static final int A_DELIVER_TOP = 5;
    private static final int A_FRONT = 6;

    private InProcessActivityStarter() {}

    /**
     * One decided in-process start (the parts of ActivityStarter's
     * mStartActivity the driver needs after the decision).
     */
    static final class StartRequest {
        final ActivityInfo target;
        final Intent launchIntent;
        final String callingPackage;
        /** ActivityStarter resultRecord: the live source when started for result, else null. */
        final TaskActivityRecord resultTo;
        final String resultWho;
        final int requestCode;
        /**
         * The target task is being brought to the front by OH StartAbility of
         * its root (5.10): a new record waits for the task's OH FOREGROUND.
         */
        volatile boolean bringingToFront;

        StartRequest(ActivityInfo target, Intent launchIntent, String callingPackage,
                TaskActivityRecord resultTo, String resultWho, int requestCode) {
            this.target = target;
            this.launchIntent = launchIntent;
            this.callingPackage = callingPackage;
            this.resultTo = resultTo;
            this.resultWho = resultWho;
            this.requestCode = requestCode;
        }

        /** Mint the token and build the record of a new instance. */
        TaskActivityRecord newRecord(TaskRecord task) {
            IBinder token = TaskLifecycleDriver.mintToken(task, callingPackage);
            return new TaskActivityRecord(token, target, launchIntent, callingPackage,
                    false /* ownsOhToken */, requestCode, resultTo,
                    resultTo != null ? resultWho : null);
        }

        /** ActivityRecord.deliverNewIntentLocked: the intent with the launching package as referrer. */
        ReferrerIntent referrerIntent() {
            return new ReferrerIntent(new Intent(launchIntent), callingPackage);
        }

        String targetName() {
            return target.name;
        }
    }

    /**
     * @param resultTo AOSP passes the source Activity token here even for a
     *                 plain startActivity (Instrumentation.execStartActivity);
     *                 null for a start from a non-Activity context
     * @return ActivityManager.START_SUCCESS / START_DELIVERED_TO_TOP /
     *         START_TASK_TO_FRONT when handled in-process, a negative START_*
     *         when bringing the reused task to the front failed, else NOT_HANDLED
     */
    public static int tryStart(IBinder resultTo, String callingPackage, Intent intent,
            String resolvedType, String resultWho, int requestCode, Bundle options) {
        sOhHandOff.remove();
        try {
            return tryStartInner(resultTo, callingPackage, intent, resolvedType, resultWho,
                    requestCode, options);
        } catch (Throwable t) {
            // The decision must never take the start down: fall back to OH.
            AdapterLog.e(TAG, "tryStart failed, OH path", t);
            return NOT_HANDLED;
        }
    }

    private static int tryStartInner(IBinder resultTo, String callingPackage, Intent intent,
            String resolvedType, String resultWho, int requestCode, Bundle options)
            throws Exception {
        if (intent == null) return NOT_HANDLED;
        AdapterTaskManager mgr = AdapterTaskManager.getInstance();
        // ActivityStarter sourceRecord: the resultTo Activity when it is in a task.
        TaskRecord sourceTask = mgr.taskOf(resultTo);
        TaskActivityRecord source = mgr.recordOf(resultTo);
        if (sourceTask == null || source == null) {
            if (resultTo != null && AdapterTaskManager.DIAG) {
                AdapterLog.d(TAG, "tryStart: resultTo " + resultTo
                        + " is in no adapter task -> non-Activity start rules");
            }
            sourceTask = null;
            source = null;
        }

        ActivityInfo target = resolve(intent, resolvedType);
        if (target == null) {
            if (AdapterTaskManager.DIAG) {
                AdapterLog.d(TAG, "startActivity: intent does not resolve locally -> OH path " + intent);
            }
            return NOT_HANDLED;
        }
        boolean local = isThisProcess(target, "startActivity");
        int launchMode = local ? target.launchMode : ActivityInfo.LAUNCH_MULTIPLE;

        // setInitialState.
        int flags = local ? adjustLaunchFlagsToDocumentMode(target, launchMode, intent.getFlags())
                : intent.getFlags();
        if (launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE_PER_TASK) {
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
        }
        // A source whose task's last Activity finished (the splash pattern finish(); startActivity(next)).  AOSP
        // keeps such a start in the source task, which survives because it gains a non-finishing Activity; here the
        // task's OH ability is already being terminated (TaskLifecycleDriver.doFinish, the "finish last" case), so
        // the start gets a task of its own via OH, flagged NEW_TASK as such a start is (OH places the new ability by
        // its launch mode -- UIAbilityLifecycleManager::GetPersistentIdByAbilityRequest -- not by the caller's
        // session).  Crash-avoidance, not AOSP parity (same-task semantics need a deferred terminate: T27).  The
        // result is dropped, as AOSP drops it for a finishing source (ActivityStarter: resultRecord = null).
        boolean sourceEnding = sourceTask != null && sourceTask.finishRequested;
        if (sourceEnding) {
            AdapterLog.i(TAG, "startActivity " + target.name + " from " + source.shortName() + ": task "
                    + sourceTask.resolveTaskId() + " finished its last Activity -> FLAG_ACTIVITY_NEW_TASK (T19-B4)");
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
        }
        // The result goes to the source only when it asked for one and is not finishing.
        TaskActivityRecord resultRecord = (requestCode >= 0 && source != null && source.isLive()
                && !sourceEnding) ? source : null;
        if (requestCode >= 0 && source != null && resultRecord == null) {
            AdapterLog.i(TAG, "startActivityForResult from finishing " + source.shortName()
                    + ": no result will be delivered (ActivityStarter resultRecord = null)");
        }
        if (resultRecord != null && (flags & Intent.FLAG_ACTIVITY_NEW_TASK) != 0) {
            // sendNewTaskResultRequestIfNeeded (explicit NEW_TASK only; the
            // singleTask / singleInstance one is added later).
            AdapterLog.i(TAG, "startActivityForResult of " + target.name + " launches as a new task"
                    + " -> RESULT_CANCELED to " + resultRecord.shortName() + " now");
            TaskLifecycleDriver.getInstance().cancelResultForNewTask(resultRecord.token, resultWho,
                    requestCode, target.name);
            resultRecord = null;
        }
        // Resolved to this package but another process: still a resolved
        // target, so the OH launch keeps ActivityStarter order (V12).
        if (!local) return handOffToOh(intent, flags);
        if ((flags & Intent.FLAG_ACTIVITY_NEW_DOCUMENT) != 0 && resultRecord == null) {
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
        }
        if ((flags & Intent.FLAG_ACTIVITY_NEW_TASK) != 0
                && target.documentLaunchMode == ActivityInfo.DOCUMENT_LAUNCH_ALWAYS) {
            flags |= Intent.FLAG_ACTIVITY_MULTIPLE_TASK;
        }
        // computeLaunchingTaskFlags (no inTask).
        if (source == null) {
            if ((flags & Intent.FLAG_ACTIVITY_NEW_TASK) == 0 && AdapterTaskManager.DIAG) {
                AdapterLog.i(TAG, "startActivity " + target.name + " from a non-Activity context"
                        + " -> FLAG_ACTIVITY_NEW_TASK");
            }
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
        } else if (source.info != null
                && source.info.launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE) {
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
        } else if (launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE
                || launchMode == ActivityInfo.LAUNCH_SINGLE_TASK) {
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
        }

        Intent launchIntent = launchIntentFor(intent, target);
        launchIntent.setFlags(flags);
        StartRequest req = new StartRequest(target, launchIntent, callingPackage, resultRecord,
                resultWho, requestCode);
        if (options != null && AdapterTaskManager.DIAG) {
            AdapterLog.d(TAG, "start options not applied in-process (transitions are T4)");
        }
        String from = source != null ? "from " + source.shortName() : "from a non-Activity context";

        // resolveReusableTask.
        boolean newTask = (flags & Intent.FLAG_ACTIVITY_NEW_TASK) != 0;
        boolean putIntoExisting = ((newTask && (flags & Intent.FLAG_ACTIVITY_MULTIPLE_TASK) == 0)
                || launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE
                || launchMode == ActivityInfo.LAUNCH_SINGLE_TASK)
                && resultRecord == null;
        if (launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE) {
            TaskRecord own = putIntoExisting ? mgr.findTaskWithRoot(target, launchIntent) : null;
            if (own == null) {
                AdapterLog.i(TAG, "startActivity singleInstance " + target.name + " " + from
                        + " -> its own task via OH");
                return handOffToOh(intent, flags);
            }
            return intoTaskOrOh(intent, own, req, flags, true /* reused */, false /* inTask */,
                    false /* addingToTask */, resultTo, "singleInstance " + from);
        }
        if (putIntoExisting) {
            TaskRecord hit = mgr.findReusableTask(target, launchIntent);
            if (hit != null && launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE_PER_TASK
                    && !componentOf(target).equals(hit.realActivity)) {
                hit = null;
            }
            if (hit == null) {
                AdapterLog.i(TAG, "startActivity " + target.name + " " + from + " flags=0x"
                        + Integer.toHexString(flags) + ": no reusable task in this process"
                        + " -> new task via OH");
                return handOffToOh(intent, flags);
            }
            return intoTaskOrOh(intent, hit, req, flags, true /* reused */, false /* inTask */,
                    false /* addingToTask */, resultTo, "reused task " + from);
        }
        if (newTask && resultRecord == null) {
            AdapterLog.i(TAG, "startActivity " + target.name + " " + from + " flags=0x"
                    + Integer.toHexString(flags) + " (MULTIPLE_TASK) -> new task via OH");
            return handOffToOh(intent, flags);
        }

        // computeTargetTask: the source's task.
        if (source == null || !sourceUsable(sourceTask, source, resultTo)) {
            // Decided here, not only at sourceEnding above: a finish() on another thread can land in between (review
            // Codex on bb4df90c, 1).  A start from an ending source goes to OH as a new task, like sourceEnding's; its
            // result is not carried (the OH start takes no requestCode).
            if (sourceTask != null && (sourceTask.finishRequested || sourceTask.ohTerminating)) {
                flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
            }
            return handOffToOh(intent, flags);
        }
        if (source.info != null && source.info.launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE) {
            AdapterLog.partial(TAG, "for-result start of " + target.name + " from singleInstance "
                    + source.shortName() + " (no task of its own) -> OH path");
            return handOffToOh(intent, flags);
        }
        return intoTaskOrOh(intent, sourceTask, req, flags, false /* reused */, false /* inTask */,
                false /* addingToTask */, resultTo, from);
    }

    /**
     * startIntoTask for tryStartInner.  NOT_HANDLED from it means the task is ending (T19-B4: its last Activity
     * finished, at the guard or since, at the push -- review Codex on 745b8af8, 1): the start goes to OH as a new
     * task, flagged NEW_TASK like a start from a finishing source.
     */
    private static int intoTaskOrOh(Intent intent, TaskRecord task, StartRequest req, int flags, boolean reused,
            boolean inTaskMode, boolean addingToTask, IBinder caller, String how) {
        int rc = startIntoTask(task, req, flags, reused, inTaskMode, addingToTask, caller, how);
        if (rc != NOT_HANDLED) return rc;
        return handOffToOh(intent, flags | Intent.FLAG_ACTIVITY_NEW_TASK);
    }

    /**
     * IAppTask.startActivity (AppTaskImpl -> ActivityStarter.setInTask): start
     * into {@code task} with the inTask rules of computeLaunchingTaskFlags --
     * no reusable-task lookup; without NEW_TASK the record is added to the
     * task, with NEW_TASK complyActivityFlags decides.
     *
     * @return START_* when handled in-process, NOT_HANDLED when the target is
     *         not in-process eligible (another package / process, unresolved)
     * @throws IllegalArgumentException as AOSP for a singleTask /
     *         singleInstance target (the task always has a root here)
     */
    static int startInTask(TaskRecord task, String callingPackage, Intent intent,
            String resolvedType, Bundle options) throws Exception {
        if (intent == null) return NOT_HANDLED;
        if (task.finishRequested) {
            // The task's last Activity finished and its OH ability is being terminated (T19-B4, review ds-204-r2
            // S5): AOSP's answer for an AppTask whose task is gone, instead of an OH start attributed to the
            // finished record.
            AdapterLog.partial(TAG, "AppTask.startActivity into task " + task.resolveTaskId()
                    + ", whose last Activity finished -> IllegalArgumentException");
            throw new IllegalArgumentException("Unable to find task ID " + task.resolveTaskId());
        }
        ActivityInfo target = resolve(intent, resolvedType);
        if (target == null || !isThisProcess(target, "AppTask.startActivity")) return NOT_HANDLED;
        int launchMode = target.launchMode;
        if (launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE
                || launchMode == ActivityInfo.LAUNCH_SINGLE_TASK) {
            Intent base = task.baseIntent;
            ComponentName baseCn = base != null ? base.getComponent() : null;
            if (baseCn == null || !baseCn.equals(componentOf(target))) {
                throw new IllegalArgumentException("Trying to launch singleInstance/Task "
                        + target.name + " into different task " + task.resolveTaskId());
            }
            throw new IllegalArgumentException("Caller with mInTask " + task.resolveTaskId()
                    + " has root but target is singleInstance/Task " + target.name);
        }
        int flags = adjustLaunchFlagsToDocumentMode(target, launchMode, intent.getFlags());
        if (launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE_PER_TASK) {
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
        }
        if ((flags & Intent.FLAG_ACTIVITY_NEW_DOCUMENT) != 0) {
            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;
        }
        if ((flags & Intent.FLAG_ACTIVITY_NEW_TASK) != 0
                && target.documentLaunchMode == ActivityInfo.DOCUMENT_LAUNCH_ALWAYS) {
            flags |= Intent.FLAG_ACTIVITY_MULTIPLE_TASK;
        }
        Intent launchIntent = launchIntentFor(intent, target);
        launchIntent.setFlags(flags);
        StartRequest req = new StartRequest(target, launchIntent, callingPackage, null, null, -1);
        if (options != null && AdapterTaskManager.DIAG) {
            AdapterLog.d(TAG, "AppTask start options not applied in-process (transitions are T4)");
        }
        boolean adding = (flags & Intent.FLAG_ACTIVITY_NEW_TASK) == 0;
        int rc = startIntoTask(task, req, flags, false /* reused */, true /* inTask */, adding,
                null /* caller: foreground fallback */, "AppTask.startActivity");
        if (rc == NOT_HANDLED && (task.finishRequested || task.ohTerminating)) {
            // The task's last Activity finished since the check above (T19-B4): the same answer as there.
            throw new IllegalArgumentException("Unable to find task ID " + task.resolveTaskId());
        }
        return rc;
    }

    /**
     * ActivityStarter.recycleTask -> complyActivityFlags (+ the following
     * deliverToCurrentTopIfNeeded / add) applied to {@code task}.
     *
     * @param reused       the task came from resolveReusableTask (reusedActivity != null)
     * @param inTaskMode   IAppTask.startActivity (mInTask == task)
     * @param addingToTask mAddingToTask on entry (inTask without NEW_TASK)
     * @param caller       Android token the OH StartAbility that brings the
     *                     task to the front is attributed to (may be null)
     */
    private static int startIntoTask(TaskRecord task, StartRequest req, int flags, boolean reused,
            boolean inTaskMode, boolean addingToTask, IBinder caller, String how) {
        return startIntoTask(task, req, flags, reused, inTaskMode, addingToTask, caller, how,
                false /* frontByOh */);
    }

    /**
     * OH started the root ability of an existing task again (SINGLETON reuse:
     * the FOREGROUND with isNewWant carries the new Want).  AOSP
     * ActivityStarter.recycleTask / complyActivityFlags for that intent, i.e.
     * the same decision as a start into a reused task: deliver it to the
     * existing instance (singleTop on top, singleTask / singleInstance,
     * CLEAR_TOP), clear the activities above, reorder, push a new record, or
     * only bring the task to the front (a launcher re-launch: no new intent).
     * OH already brings the task to the front -- its FOREGROUND is dispatched
     * right after this on the main looper -- so nothing is asked of OH here.
     * Main looper only.
     */
    public static void recycleFromOh(IBinder token, Intent intent, String referrer) {
        try {
            TaskRecord task = AdapterTaskManager.getInstance().taskOf(token);
            if (task == null || intent == null) {
                AdapterLog.w(TAG, "OH reuse: no task for " + token + " -> FOREGROUND only");
                return;
            }
            ActivityInfo target = resolve(intent, null);
            if (target == null) {
                AdapterLog.w(TAG, "OH reuse: " + intent + " does not resolve -> FOREGROUND only");
                return;
            }
            // computeLaunchingTaskFlags with no source record: NEW_TASK.
            int flags = adjustLaunchFlagsToDocumentMode(target, target.launchMode, intent.getFlags())
                    | Intent.FLAG_ACTIVITY_NEW_TASK;
            Intent launchIntent = launchIntentFor(intent, target);
            launchIntent.setFlags(flags);
            StartRequest req = new StartRequest(target, launchIntent, referrer, null, null, -1);
            int rc = startIntoTask(task, req, flags, true /* reused */, false /* inTask */,
                    false /* addingToTask */, null, "OH reuse (isNewWant)", true /* frontByOh */);
            AdapterLog.i(TAG, "OH reuse of task " + task.resolveTaskId() + " for " + target.name
                    + " flags=0x" + Integer.toHexString(flags) + " -> rc=" + rc);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "OH reuse: recycle failed -> FOREGROUND only", t);
        }
    }

    private static int startIntoTask(TaskRecord task, StartRequest req, int flags, boolean reused,
            boolean inTaskMode, boolean addingToTask, IBinder caller, String how,
            boolean frontByOh) {
        if (task.finishRequested) {
            // The task's last Activity finished and its OH ability is being terminated: a record pushed now would be
            // a window with no session to join (ADD_INVALID_DISPLAY, T19-B4).  The one place every start into a task
            // passes; an app start goes to OH instead, an OH re-launch (isNewWant) only brings the ability forward.
            AdapterLog.partial(TAG, how + ": task " + task.resolveTaskId() + " finished its last Activity -> "
                    + req.target.name + (frontByOh ? " not pushed (FOREGROUND only)" : " via OH"));
            return NOT_HANDLED;
        }
        ActivityInfo target = req.target;
        ComponentName cn = componentOf(target);
        int launchMode = target.launchMode;
        TaskLifecycleDriver driver = TaskLifecycleDriver.getInstance();
        TaskActivityRecord top = task.effectiveTop();
        boolean intoExisting = (flags & Intent.FLAG_ACTIVITY_NEW_DOCUMENT) != 0
                && (flags & Intent.FLAG_ACTIVITY_MULTIPLE_TASK) == 0;
        boolean resetTask = reused && (flags & Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED) != 0;
        boolean adding = addingToTask;
        int action;
        TaskActivityRecord found = null;
        boolean reuse = false;

        if ((flags & (Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK))
                == (Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK)) {
            action = A_CLEAR_TASK;
            adding = true;
        } else if (isBareOhLauncherResume(frontByOh, reused, intoExisting, flags, task, cn,
                req.launchIntent)) {
            // OH brings an existing task to the foreground via StartAbility(rootAbility)
            // with isNewWant=true rather than Android Recents' moveTaskToFront(taskId).
            // When that OH re-launch carries a bare launcher Want targeting this task's
            // own root (no CLEAR_TOP/CLEAR_TASK, no data/type/extras, same filter as task
            // base), only bring the existing task stack to the front so stacked activities
            // above a singleTask/singleInstance root are preserved.
            action = A_FRONT;
        } else if ((flags & Intent.FLAG_ACTIVITY_CLEAR_TOP) != 0 || intoExisting
                || launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE
                || launchMode == ActivityInfo.LAUNCH_SINGLE_TASK
                || launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE_PER_TASK) {
            // Task.performClearTop: a standard target without SINGLE_TOP (and
            // not a document into-existing launch) is finished too and recreated.
            found = task.findNewestLive(cn);
            if (found != null) {
                reuse = !(launchMode == ActivityInfo.LAUNCH_MULTIPLE
                        && (flags & Intent.FLAG_ACTIVITY_SINGLE_TOP) == 0 && !intoExisting);
                action = reuse ? A_CLEAR_TOP_REUSE : A_CLEAR_TOP_RECREATE;
                if (!reuse) adding = true;
            } else {
                action = A_PUSH;
                adding = true;
            }
        } else if (!adding && (flags & Intent.FLAG_ACTIVITY_REORDER_TO_FRONT) != 0) {
            found = task.findNewestLive(cn);
            if (found != null) {
                action = A_REORDER;
            } else {
                action = A_PUSH;
                adding = true;
            }
        } else if (cn.equals(task.realActivity)) {
            if (inTaskMode) {
                action = adding ? A_PUSH : A_FRONT;
            } else if (((flags & Intent.FLAG_ACTIVITY_SINGLE_TOP) != 0
                    || launchMode == ActivityInfo.LAUNCH_SINGLE_TOP)
                    && top != null && !top.deferred && top.isComponent(cn) && req.resultTo == null) {
                action = A_DELIVER_TOP;
            } else if (!sameIntentFilter(task, req.launchIntent, cn)) {
                action = A_PUSH;
                adding = true;
            } else if (!reused) {
                action = A_PUSH;
                adding = true;
            } else {
                action = adding ? A_PUSH : A_FRONT;
            }
        } else if (!resetTask) {
            action = A_PUSH;
            adding = true;
        } else {
            action = adding ? A_PUSH : A_FRONT;
            AdapterLog.partial(TAG, "FLAG_ACTIVITY_RESET_TASK_IF_NEEDED into task "
                    + task.resolveTaskId() + ": task reset rules (clearWhenTaskReset /"
                    + " allowTaskReparenting) are not applied; the task is only brought to the front");
        }

        // deliverToCurrentTopIfNeeded (only reached when the record is added).
        boolean deliveredWhileAdding = false;
        if (action == A_PUSH && top != null && !top.deferred && top.isComponent(cn)
                && ((flags & Intent.FLAG_ACTIVITY_SINGLE_TOP) != 0
                        || launchMode == ActivityInfo.LAUNCH_SINGLE_TOP)) {
            action = A_DELIVER_TOP;
            deliveredWhileAdding = true;
        }

        // frontByOh: OH is already bringing the task to the front (its FOREGROUND
        // follows); asking OH again would start the root ability a second time.
        boolean toFront = (reused || inTaskMode) && !task.ohForeground && !frontByOh;
        if (frontByOh && !task.ohForeground) {
            // A new record waits for that FOREGROUND, as after startTaskRootAbility.
            req.bringingToFront = action != A_FRONT;
        }
        if (action != A_FRONT && (reused || inTaskMode)) {
            // The driver takes the reused task over (seeds the untracked root state).
            driver.adoptTask(task);
        }
        int taskId = task.resolveTaskId();
        if (toFront) {
            req.bringingToFront = action != A_FRONT;
            int rc = ActivityTaskManagerAdapter.startTaskRootAbility(task, caller,
                    "start " + target.name);
            if (rc != ActivityManager.START_SUCCESS) {
                if (rc == ActivityManager.START_PERMISSION_DENIED) {
                    // RC-43: OH AMS returns 2097177 (START_ABILITIES_FROM_BACKGROUND) when a
                    // permission dialog or overlay momentarily covers our own task. On AOSP,
                    // an app starting its own Activity inside its own existing task never throws
                    // SecurityException from BAL: A_FRONT returns START_ABORTED, while stack
                    // transitions enqueue pending until OH delivers FOREGROUND when the overlay closes.
                    AdapterLog.w(TAG, "startActivity " + target.name + " (" + how + "): bringing own task "
                            + taskId + " to front deferred (OH background start denied); "
                            + (action == A_FRONT ? "returning START_ABORTED" : "queueing pending for FOREGROUND"));
                    if (action == A_FRONT) {
                        return ActivityManager.START_ABORTED;
                    }
                    toFront = false;
                } else {
                    AdapterLog.e(TAG, "startActivity " + target.name + " (" + how + "): bringing task "
                            + taskId + " to the front failed rc=" + rc + " -> start not performed");
                    return rc;
                }
            }
        }
        int notAdded = toFront ? ActivityManager.START_TASK_TO_FRONT
                : ActivityManager.START_DELIVERED_TO_TOP;

        switch (action) {
            case A_CLEAR_TASK:
                AdapterLog.i(TAG, "startActivity " + target.name + " NEW_TASK|CLEAR_TASK (" + how
                        + ") -> clear task " + taskId + (toFront ? " (brought to front)" : ""));
                driver.clearTask(task, req);
                return ActivityManager.START_SUCCESS;
            case A_CLEAR_TOP_REUSE:
            case A_CLEAR_TOP_RECREATE:
                AdapterLog.i(TAG, "startActivity " + target.name + " clear-top (" + how
                        + "): instance found (" + (reuse ? "reused, new intent"
                                : "finished and recreated") + "), task " + taskId
                        + (toFront ? " (brought to front)" : ""));
                if (reuse && found == task.liveBottom()) {
                    // complyActivityFlags: clearTop.isRootOfTask -> Task.setIntent.
                    task.setBase(req.launchIntent, target);
                }
                driver.clearTop(task, found, req, reuse);
                return reuse ? notAdded : ActivityManager.START_SUCCESS;
            case A_REORDER:
                AdapterLog.i(TAG, "startActivity " + target.name + " REORDER_TO_FRONT (" + how
                        + "): instance moved to front, task " + taskId
                        + (toFront ? " (brought to front)" : ""));
                driver.reorderToFront(task, found, req);
                return notAdded;
            case A_DELIVER_TOP:
                AdapterLog.i(TAG, "startActivity " + target.name + " singleTop onto the same top ("
                        + how + ") -> new intent, task " + taskId
                        + (toFront ? " (brought to front)" : ""));
                if (!deliveredWhileAdding && top == task.liveBottom()) {
                    task.setBase(req.launchIntent, target);
                }
                driver.deliverToTop(task, top, req);
                return deliveredWhileAdding ? ActivityManager.START_DELIVERED_TO_TOP : notAdded;
            case A_FRONT:
                AdapterLog.i(TAG, "startActivity " + target.name + " (" + how + ") is the root of task "
                        + taskId + " with the same intent -> " + (toFront
                                ? "task brought to the front" : "task already in front")
                        + ", no new instance");
                return notAdded;
            case A_PUSH:
            default:
                TaskActivityRecord rec = req.newRecord(task);
                AdapterLog.i(TAG, "startActivity " + target.name + " " + how
                        + " -> in-process, task " + taskId
                        + (req.requestCode >= 0 && req.resultTo != null
                                ? " (for result, requestCode=" + req.requestCode + ")" : "")
                        + (rec.noHistory ? " (noHistory)" : "")
                        + (toFront ? " (brought to front, starts on FOREGROUND)" : ""));
                boolean pushed = req.bringingToFront ? driver.startWhenForeground(task, rec)
                        : driver.startInProcess(task, rec);
                // Not pushed: the task's last Activity finished since startIntoTask's guard (T19-B4).
                return pushed ? ActivityManager.START_SUCCESS : NOT_HANDLED;
        }
    }

    /**
     * IActivityTaskManager.startActivities folded into the source task (design
     * 5.9): when every intent is eligible for a plain in-process push, the
     * lower n-1 records are pushed deferred (instantiated only when revealed)
     * and the top one is started normally.  Otherwise NOT_HANDLED and the
     * caller keeps the PendingBackStackRegistry path.
     *
     * @param intents       filtered intents (>= 2), bottom -> top
     * @param resolvedTypes aligned with {@code intents}
     */
    public static int tryStartActivities(IBinder resultTo, String callingPackage,
            List<Intent> intents, List<String> resolvedTypes, Bundle options) {
        try {
            return tryStartActivitiesInner(resultTo, callingPackage, intents, resolvedTypes,
                    options);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "tryStartActivities failed, PendingBackStackRegistry path", t);
            return NOT_HANDLED;
        }
    }

    private static int tryStartActivitiesInner(IBinder resultTo, String callingPackage,
            List<Intent> intents, List<String> resolvedTypes, Bundle options) throws Exception {
        if (resultTo == null || intents == null || intents.size() < 2) return NOT_HANDLED;
        AdapterTaskManager mgr = AdapterTaskManager.getInstance();
        TaskRecord task = mgr.taskOf(resultTo);
        TaskActivityRecord source = mgr.recordOf(resultTo);
        if (task != null && source != null && task.finishRequested) {
            // As tryStartInner's sourceEnding (review ds-204-r2 S4): the set goes to OH (top via StartAbility, the
            // lower intents in PendingBackStackRegistry), each flagged NEW_TASK.  These are ATMA's copies, not the
            // app's Intents.  Crash-avoidance, not AOSP parity (T19-B4, T27).
            for (Intent in : intents) in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            AdapterLog.i(TAG, "startActivities from " + source.shortName() + ": task " + task.resolveTaskId()
                    + " finished its last Activity -> OH path, FLAG_ACTIVITY_NEW_TASK (T19-B4)");
            return NOT_HANDLED;
        }
        if (!sourceUsable(task, source, resultTo)) {
            // The same decision at the refusal itself (review Codex on bb4df90c, 1): the source's task may have
            // ended since the check above; the set then goes to OH with NEW_TASK on every intent (ATMA's copies).
            if (task != null && (task.finishRequested || task.ohTerminating)) {
                for (Intent in : intents) in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            }
            return NOT_HANDLED;
        }

        final int n = intents.size();
        ActivityInfo[] targets = new ActivityInfo[n];
        Intent[] launch = new Intent[n];
        TaskActivityRecord curTop = task.effectiveTop();
        ComponentName prev = curTop != null ? curTop.component() : null;
        for (int i = 0; i < n; i++) {
            Intent in = intents.get(i);
            String what = "startActivities[" + i + "/" + n + "]";
            ActivityInfo t = eligibleTarget(source, in, resolvedTypes.get(i), what);
            if (t == null) {
                AdapterLog.i(TAG, what + " not eligible in-process -> whole set keeps the"
                        + " PendingBackStackRegistry path");
                return NOT_HANDLED;
            }
            int flags = in.getFlags();
            if ((flags & (Intent.FLAG_ACTIVITY_CLEAR_TOP
                    | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)) != 0) {
                AdapterLog.partial(TAG, what + " CLEAR_TOP/REORDER_TO_FRONT inside a"
                        + " startActivities set is not folded in-process -> PendingBackStackRegistry path");
                return NOT_HANDLED;
            }
            ComponentName cn = componentOf(t);
            if (cn.equals(prev) && ((flags & Intent.FLAG_ACTIVITY_SINGLE_TOP) != 0
                    || t.launchMode == ActivityInfo.LAUNCH_SINGLE_TOP)) {
                AdapterLog.partial(TAG, what + " would be delivered to the top (singleTop "
                        + t.name + ") inside a startActivities set; not folded in-process"
                        + " -> PendingBackStackRegistry path");
                return NOT_HANDLED;
            }
            prev = cn;
            targets[i] = t;
            launch[i] = launchIntentFor(in, t);
        }

        // ActivityStartController.startActivities: each start's resultTo is
        // the record below it, requestCode -1.
        ArrayList<TaskActivityRecord> lowers = new ArrayList<>();
        TaskActivityRecord below = source;
        for (int i = 0; i < n - 1; i++) {
            IBinder token = TaskLifecycleDriver.mintToken(task, callingPackage);
            TaskActivityRecord r = new TaskActivityRecord(token, targets[i], launch[i],
                    callingPackage, false /* ownsOhToken */, -1, below, null);
            r.deferred = true;
            lowers.add(r);
            below = r;
        }
        IBinder topToken = TaskLifecycleDriver.mintToken(task, callingPackage);
        TaskActivityRecord top = new TaskActivityRecord(topToken, targets[n - 1], launch[n - 1],
                callingPackage, false /* ownsOhToken */, -1, below, null);
        AdapterLog.i(TAG, "startActivities x" + n + " from " + source.shortName()
                + " -> folded in-process, task " + task.resolveTaskId() + ": "
                + (n - 1) + " deferred + top " + targets[n - 1].name);
        if (options != null && AdapterTaskManager.DIAG) {
            AdapterLog.d(TAG, "startActivities options not applied in-process (transitions are T4)");
        }
        if (!TaskLifecycleDriver.getInstance().startFolded(task, lowers, top)) {
            // The task's last Activity finished since the check above (T19-B4): as that check's answer.
            for (Intent in : intents) in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            return NOT_HANDLED;
        }
        return ActivityManager.START_SUCCESS;
    }

    /** The source token is an Activity of a usable adapter task. */
    private static boolean sourceUsable(TaskRecord task, TaskActivityRecord source,
            IBinder resultTo) {
        if (task == null || source == null) {
            if (AdapterTaskManager.DIAG) {
                AdapterLog.d(TAG, "tryStart: source " + resultTo + " is in no adapter task -> OH path");
            }
            return false;
        }
        if (task.ohTerminating) {
            AdapterLog.partial(TAG, "source task " + task.resolveTaskId()
                    + " is terminating -> OH path");
            return false;
        }
        if (task.finishRequested) {
            // The source finished its task's last Activity: OH's INITIAL has not come yet, but the task is ending.
            // tryStartInner already turned such a start into NEW_TASK; this answers startActivities (its fold would
            // push into the task) and any other caller.  Crash-avoidance, not AOSP parity (T19-B4, T27).
            AdapterLog.i(TAG, "source task " + task.resolveTaskId()
                    + " finished its last Activity -> OH path (new task)");
            return false;
        }
        return true;
    }

    /**
     * The target is of this package and runs in this process (cross-process
     * task membership is gap G1).  Logs the reason when not.
     */
    private static boolean isThisProcess(ActivityInfo target, String what) {
        String myPackage = currentPackageName();
        String myProcess = android.app.ActivityThread.currentProcessName();
        String targetProcess = target.processName != null ? target.processName
                : (target.applicationInfo != null ? target.applicationInfo.processName : null);
        if (targetProcess == null) targetProcess = target.packageName;
        if (myPackage == null || !myPackage.equals(target.packageName)
                || myProcess == null || !myProcess.equals(targetProcess)) {
            if (AdapterTaskManager.DIAG) {
                AdapterLog.i(TAG, what + ": " + target.packageName + "/" + target.name
                        + " process=" + targetProcess + " is not this process (" + myProcess
                        + ") -> OH path");
            }
            return false;
        }
        return true;
    }

    /**
     * The plain in-process eligibility of the startActivities fold: resolves
     * locally, this package and process, no task flags, launchMode standard /
     * singleTop, no document mode, the source is not singleInstance.  Returns
     * the target or null (logged).
     */
    private static ActivityInfo eligibleTarget(TaskActivityRecord source, Intent intent,
            String resolvedType, String what) throws Exception {
        ActivityInfo target = resolve(intent, resolvedType);
        if (target == null) {
            if (AdapterTaskManager.DIAG) {
                AdapterLog.d(TAG, what + ": intent does not resolve locally -> OH path " + intent);
            }
            return null;
        }
        if (!isThisProcess(target, what)) return null;
        int blocking = intent.getFlags() & T3_TASK_FLAGS;
        if (blocking != 0) {
            AdapterLog.partial(TAG, "task flags 0x" + Integer.toHexString(blocking)
                    + " (NEW_TASK/CLEAR_TASK/MULTIPLE_TASK/NEW_DOCUMENT)"
                    + " for " + target.name + " (" + what + ") -> not folded");
            return null;
        }
        if (target.launchMode != ActivityInfo.LAUNCH_MULTIPLE
                && target.launchMode != ActivityInfo.LAUNCH_SINGLE_TOP) {
            AdapterLog.partial(TAG, "launchMode " + target.launchMode + " of " + target.name
                    + " (" + what + ") -> not folded");
            return null;
        }
        if (target.documentLaunchMode != ActivityInfo.DOCUMENT_LAUNCH_NONE) {
            AdapterLog.partial(TAG, "documentLaunchMode " + target.documentLaunchMode
                    + " of " + target.name + " (" + what + ") -> not folded");
            return null;
        }
        if (source.info != null && source.info.launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE) {
            AdapterLog.partial(TAG, "source " + source.shortName()
                    + " is singleInstance (start goes to a new task) (" + what + ") -> not folded");
            return null;
        }
        return target;
    }

    /** ActivityStarter.adjustLaunchFlagsToDocumentMode (AOSP 17). */
    private static int adjustLaunchFlagsToDocumentMode(ActivityInfo target, int launchMode,
            int launchFlags) {
        boolean singleInstance = launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE;
        boolean singleTask = launchMode == ActivityInfo.LAUNCH_SINGLE_TASK;
        if ((launchFlags & Intent.FLAG_ACTIVITY_NEW_DOCUMENT) != 0
                && (singleInstance || singleTask)) {
            AdapterLog.i(TAG, "Ignoring FLAG_ACTIVITY_NEW_DOCUMENT, launchMode is singleInstance"
                    + " or singleTask (" + target.name + ")");
            return launchFlags
                    & ~(Intent.FLAG_ACTIVITY_NEW_DOCUMENT | Intent.FLAG_ACTIVITY_MULTIPLE_TASK);
        }
        switch (target.documentLaunchMode) {
            case ActivityInfo.DOCUMENT_LAUNCH_INTO_EXISTING:
            case ActivityInfo.DOCUMENT_LAUNCH_ALWAYS:
                return launchFlags | Intent.FLAG_ACTIVITY_NEW_DOCUMENT;
            case ActivityInfo.DOCUMENT_LAUNCH_NEVER:
                if (launchMode == ActivityInfo.LAUNCH_SINGLE_INSTANCE_PER_TASK
                        && (launchFlags & Intent.FLAG_ACTIVITY_NEW_DOCUMENT) == 0) {
                    return launchFlags;
                }
                return launchFlags
                        & ~(Intent.FLAG_ACTIVITY_NEW_DOCUMENT | Intent.FLAG_ACTIVITY_MULTIPLE_TASK);
            case ActivityInfo.DOCUMENT_LAUNCH_NONE:
            default:
                return launchFlags;
        }
    }

    /** True when {@code activityComponent} matches the task root (direct component or activity-alias). */
    private static boolean matchesTaskRoot(TaskRecord task, ComponentName activityComponent) {
        return activityComponent != null
                && (Objects.equals(task.realActivity, activityComponent)
                        || Objects.equals(task.origActivity, activityComponent));
    }

    /**
     * True when OH reused an existing task's root ability (isNewWant) with a bare
     * launcher Intent (no CLEAR_TOP/CLEAR_TASK, not document into-existing, no URI/type/extras,
     * empty or ACTION_MAIN action, matching the task's base intent filter).
     */
    static boolean isBareOhLauncherResume(boolean frontByOh, boolean reused, boolean intoExisting,
            int flags, TaskRecord task, ComponentName activityComponent, Intent launchIntent) {
        if (!frontByOh || !reused || intoExisting || task == null || launchIntent == null) {
            return false;
        }
        if ((flags & (Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_CLEAR_TASK)) != 0) {
            return false;
        }
        if (!matchesTaskRoot(task, activityComponent)) {
            return false;
        }
        if (launchIntent.getData() != null || launchIntent.getType() != null) {
            return false;
        }
        Bundle extras = launchIntent.getExtras();
        if (extras != null && !extras.isEmpty()) {
            return false;
        }
        String act = launchIntent.getAction();
        if (act != null && !act.isEmpty() && !Intent.ACTION_MAIN.equals(act)) {
            return false;
        }
        return sameIntentFilter(task, launchIntent, activityComponent);
    }

    /** Task.isSameIntentFilter: the start intent filter-equals the task's base intent. */
    private static boolean sameIntentFilter(TaskRecord task, Intent launchIntent,
            ComponentName activityComponent) {
        Intent base = task.baseIntent;
        if (base == null) return false;
        Intent probe = new Intent(launchIntent);
        if (matchesTaskRoot(task, activityComponent)) {
            probe.setComponent(base.getComponent());
            if (probe.getSelector() == null) probe.setPackage(base.getPackage());
        }
        return probe.filterEquals(base);
    }

    /** AOSP ActivityStarter: the started intent carries the resolved component. */
    private static Intent launchIntentFor(Intent intent, ActivityInfo target) {
        Intent launchIntent = new Intent(intent);
        launchIntent.setComponent(componentOf(target));
        return launchIntent;
    }

    private static ComponentName componentOf(ActivityInfo target) {
        return new ComponentName(target.applicationInfo != null
                ? target.applicationInfo.packageName : target.packageName, target.name);
    }

    /** Explicit component first, else PackageManager.resolveActivity (as ActivityStarter). */
    private static ActivityInfo resolve(Intent intent, String resolvedType) throws Exception {
        ComponentName cn = intent.getComponent();
        if (cn == null) {
            android.app.Application app = android.app.ActivityThread.currentApplication();
            if (app == null) return null;
            Intent probe = new Intent(intent);
            if (resolvedType != null && probe.getType() == null && probe.getData() != null) {
                probe.setDataAndType(probe.getData(), resolvedType);
            }
            android.content.pm.ResolveInfo ri = app.getPackageManager().resolveActivity(probe,
                    android.content.pm.PackageManager.MATCH_DEFAULT_ONLY);
            if (ri == null || ri.activityInfo == null) return null;
            cn = new ComponentName(ri.activityInfo.packageName, ri.activityInfo.name);
        }
        String myPackage = currentPackageName();
        if (myPackage == null || !myPackage.equals(cn.getPackageName())) {
            // Not ours: do not ask the package manager for a foreign
            // component's ActivityInfo just to decide "OH path".
            ActivityInfo foreign = new ActivityInfo();
            foreign.packageName = cn.getPackageName();
            foreign.name = cn.getClassName();
            return foreign;
        }
        return ActivityLaunchHelper.resolveActivityInfo(cn);
    }

    private static String currentPackageName() {
        try {
            String p = android.app.ActivityThread.currentPackageName();
            if (p != null) return p;
            android.app.Application app = android.app.ActivityThread.currentApplication();
            return app == null ? null : app.getPackageName();
        } catch (Throwable t) {
            return null;
        }
    }
}
