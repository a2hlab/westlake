/*
 * AdapterAppTask.java
 *
 * IAppTask of one adapter task (Android_Task_InProcess_design 5.10.2) -- the
 * in-process counterpart of AOSP AppTaskImpl.  One instance per TaskRecord
 * (AdapterTaskManager.appTaskOf), handed out by getAppTasks and wrapped by
 * ActivityManager.AppTask in the app.
 *
 *   getTaskInfo          RecentTasks.createRecentTaskInfo from the TaskRecord
 *   moveToFront          OH StartAbility of the task's root ability (SINGLETON
 *                        reuse; MoveMissionToFront needs MANAGE_MISSIONS, V1)
 *   startActivity        in-process start with the inTask rules; a target that
 *                        cannot live in this process goes through OH StartAbility
 *   setExcludeFromRecents  recorded on the base intent (as AppTaskImpl);
 *                        SceneBoard recents is not affected -> [PARTIAL]
 *   moveTaskTo / requestWindowingLayer  no OH counterpart -> [PARTIAL] and the
 *                        callback gets RESULT_FAILED_BAD_STATE
 *   finishAndRemoveTask  every Activity finished (the root last ends the OH
 *                        ability); no app-level remove-from-recents on
 *                        SceneBoard (gap G5, T3b) -> [PARTIAL]
 */
package adapter.activity;

import adapter.core.AdapterLog;

import android.app.ActivityManager;
import android.app.IAppTask;
import android.app.IApplicationThread;
import android.app.TaskInfo;
import android.content.Intent;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.IBinder;
import android.os.IRemoteCallback;

import java.util.List;
import java.util.Objects;

public final class AdapterAppTask extends IAppTask.Stub {

    private static final String TAG = AdapterTaskManager.TAG;

    // android.app.TaskMoveRequestHandler / TaskWindowingLayerRequestHandler (AOSP 17).
    static final String REMOTE_CALLBACK_RESULT_KEY = "result";
    static final int RESULT_FAILED_BAD_STATE = 1;

    private static final int INVALID_TASK_ID = -1;

    private final TaskRecord mTask;

    AdapterAppTask(TaskRecord task) {
        mTask = task;
    }

    /** AppTaskImpl anyTaskForId: the task while it still exists, else null. */
    private TaskRecord liveTask() {
        TaskRecord t = mTask;
        return (t.dropped || t.isEmpty()) ? null : t;
    }

    private int id() {
        return mTask.resolveTaskId();
    }

    @Override
    public void finishAndRemoveTask() {
        TaskRecord t = liveTask();
        if (t == null || t.ohTerminating) {
            throw new IllegalArgumentException("Unable to find task ID " + id());
        }
        AdapterLog.partial(TAG, "AppTask.finishAndRemoveTask task " + id() + ": every Activity is"
                + " finished, but the OH mission stays in recents (SceneBoard has no app-level"
                + " remove-from-recents, gap G5; T3b)");
        TaskLifecycleDriver d = TaskLifecycleDriver.getInstance();
        d.adoptTask(t);
        d.finishAllRecords(t);
    }

    @Override
    public ActivityManager.RecentTaskInfo getTaskInfo() {
        TaskRecord t = liveTask();
        if (t == null) {
            AdapterLog.w(TAG, "AppTask.getTaskInfo: Unable to find task ID " + id());
            return null;
        }
        return recentTaskInfo(t, false /* stripExtras */);
    }

    @Override
    public void moveToFront(IApplicationThread appThread, String callingPackage) {
        TaskRecord t = liveTask();
        if (t == null || t.ohTerminating) {
            throw new IllegalArgumentException("startActivityFromRecents: Task " + id()
                    + " not found.");
        }
        if (t.ohForeground) {
            if (AdapterTaskManager.DIAG) {
                AdapterLog.i(TAG, "AppTask.moveToFront task " + id() + ": already in front");
            }
            return;
        }
        int rc = ActivityTaskManagerAdapter.startTaskRootAbility(t, null, "AppTask.moveToFront");
        AdapterLog.i(TAG, "AppTask.moveToFront task " + id() + " -> OH StartAbility(root) rc=" + rc);
    }

    @Override
    public void moveTaskTo(int displayId, Rect bounds, IRemoteCallback outcomeCallback,
            String callingPackage) {
        AdapterLog.partial(TAG, "AppTask.moveTaskTo(display=" + displayId + ", bounds=" + bounds
                + ") task " + id() + ": OH has no app-level task move to another display /"
                + " bounds -> RESULT_FAILED_BAD_STATE");
        sendResult(outcomeCallback, RESULT_FAILED_BAD_STATE, "moveTaskTo");
    }

    @Override
    public int startActivity(IBinder whoThread, String callingPackage, String callingFeatureId,
            Intent intent, String resolvedType, Bundle options) {
        TaskRecord t = liveTask();
        if (t == null || t.ohTerminating) {
            throw new IllegalArgumentException("Unable to find task ID " + id());
        }
        IApplicationThread appThread = IApplicationThread.Stub.asInterface(whoThread);
        if (appThread == null) {
            throw new IllegalArgumentException("Bad app thread " + appThread);
        }
        int rc;
        try {
            rc = InProcessActivityStarter.startInTask(t, callingPackage, intent, resolvedType,
                    options);
        } catch (IllegalArgumentException e) {
            throw e;
        } catch (Throwable e) {
            AdapterLog.e(TAG, "AppTask.startActivity in-process decision failed -> OH path", e);
            rc = InProcessActivityStarter.NOT_HANDLED;
        }
        if (rc != InProcessActivityStarter.NOT_HANDLED) return rc;
        AdapterLog.partial(TAG, "AppTask.startActivity " + intent + " into task " + id()
                + ": target cannot run in this process -> OH StartAbility, it does not join the"
                + " task (G1)");
        TaskActivityRecord top = t.effectiveTop();
        return ActivityTaskManagerAdapter.startViaOh(intent, top != null ? top.token : null);
    }

    @Override
    public void setExcludeFromRecents(boolean exclude) {
        TaskRecord t = liveTask();
        if (t == null) {
            throw new IllegalArgumentException("Unable to find task ID " + id());
        }
        t.setExcludeFromRecents(exclude);
        AdapterLog.partial(TAG, "AppTask.setExcludeFromRecents(" + exclude + ") task " + id()
                + ": recorded on the base intent (getRecentTasks honours it); the OH mission"
                + " list / SceneBoard recents is not affected (no app-level API)");
    }

    @Override
    public void requestWindowingLayer(int layer, IRemoteCallback outcomeCallback) {
        Objects.requireNonNull(outcomeCallback, "The callback provided is null.");
        AdapterLog.partial(TAG, "AppTask.requestWindowingLayer(" + layer + ") task " + id()
                + ": OH has no app-level windowing layer request -> RESULT_FAILED_BAD_STATE");
        sendResult(outcomeCallback, RESULT_FAILED_BAD_STATE, "requestWindowingLayer");
    }

    private static void sendResult(IRemoteCallback cb, int result, String what) {
        if (cb == null) return;
        Bundle b = new Bundle();
        b.putInt(REMOTE_CALLBACK_RESULT_KEY, result);
        try {
            cb.sendResult(b);
        } catch (Throwable e) {
            AdapterLog.w(TAG, "AppTask." + what + ": callback threw " + e);
        }
    }

    // ==================== TaskInfo (shared with ATM getTasks / getRecentTasks) ====================

    /** RecentTasks.createRecentTaskInfo. */
    static ActivityManager.RecentTaskInfo recentTaskInfo(TaskRecord t, boolean stripExtras) {
        ActivityManager.RecentTaskInfo info = new ActivityManager.RecentTaskInfo();
        fillTaskInfo(info, t, stripExtras);
        info.id = info.isRunning ? info.taskId : INVALID_TASK_ID;
        info.persistentId = info.taskId;
        return info;
    }

    /** RunningTasks.createRunningTaskInfo. */
    static ActivityManager.RunningTaskInfo runningTaskInfo(TaskRecord t, boolean stripExtras) {
        ActivityManager.RunningTaskInfo info = new ActivityManager.RunningTaskInfo();
        fillTaskInfo(info, t, stripExtras);
        info.id = info.taskId;
        return info;
    }

    /** Task.fillTaskInfo for the fields an in-process task knows. */
    private static void fillTaskInfo(TaskInfo info, TaskRecord t, boolean stripExtras) {
        List<TaskActivityRecord> s = t.snapshot();
        TaskActivityRecord bottom = null;
        TaskActivityRecord top = null;
        int n = 0;
        for (int i = 0; i < s.size(); i++) {
            TaskActivityRecord r = s.get(i);
            if (!r.isLive()) continue;
            if (bottom == null) bottom = r;
            top = r;
            n++;
        }
        info.userId = android.os.UserHandle.myUserId();
        info.taskId = t.resolveTaskId();
        info.effectiveUid = android.os.Process.myUid();
        info.displayId = android.view.Display.DEFAULT_DISPLAY;
        Intent base = t.baseIntent;
        int baseFlags = base == null ? 0 : base.getFlags();
        info.baseIntent = base == null ? new Intent()
                : stripExtras ? base.cloneFilter() : new Intent(base);
        info.baseIntent.setFlags(baseFlags);
        info.isRunning = top != null;
        info.baseActivity = bottom != null ? bottom.component() : null;
        info.topActivity = top != null ? top.component() : null;
        info.origActivity = t.origActivity;
        info.realActivity = t.realActivity;
        info.numActivities = n;
        info.lastActiveTime = t.lastActiveTime;
        info.taskDescription = new ActivityManager.TaskDescription();
        info.topActivityInfo = top != null ? top.info : null;
        info.isVisible = t.ohForeground;
        info.isVisibleRequested = t.ohForeground;
        info.isFocused = t.ohForeground;
        try {
            android.app.Application app = android.app.ActivityThread.currentApplication();
            if (app != null) info.configuration.setTo(app.getResources().getConfiguration());
        } catch (Throwable e) {
            if (AdapterTaskManager.DIAG) {
                AdapterLog.d(TAG, "fillTaskInfo: configuration unavailable: " + e);
            }
        }
    }
}
