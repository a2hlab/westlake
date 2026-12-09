/*
 * TaskActivityRecord.java
 *
 * One Activity inside an adapter-side Android task (Android_Task_InProcess_design
 * 5.1) -- the in-process counterpart of ActivityRecord.  The OH-launched task
 * root owns the OH ability token; every Activity started in-process has an
 * adapter-minted token with no OH token of its own (OhTokenRegistry record with
 * ohToken == 0 and taskRootOhToken set).
 *
 * T2 adds the ActivityRecord parts that results and onNewIntent need
 * (design 5.7): resultTo / resultWho / requestCode, the pending results
 * (ActivityRecord.results) and pending new intents (ActivityRecord.newIntents)
 * delivered with the next resume or launch, the no-history flag (5.3) and the
 * "deferred" state of a startActivities lower record that is in the stack but
 * not instantiated in the client yet (5.9).
 *
 * Threading: state transitions are made on the main looper by
 * TaskLifecycleDriver; fields read from other threads (window callbacks) are
 * volatile.  The pending queues are synchronized because a starter on another
 * thread may queue into them.
 */
package adapter.activity;

import adapter.core.AdapterLog;

import android.app.ResultInfo;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.os.IBinder;

import com.android.internal.content.ReferrerIntent;

import java.util.ArrayList;
import java.util.List;

public final class TaskActivityRecord {

    public enum State {
        INITIALIZING, RESUMING, RESUMED, PAUSING, PAUSED,
        STOPPING, STOPPED, FINISHING, DESTROYED
    }

    /** Adapter Android Activity token (ActivityThread key). */
    public final IBinder token;
    public final ActivityInfo info;
    public final Intent intent;
    /** Package that started this Activity (LaunchActivityItem referrer); null for the OH root. */
    public final String callingPackage;
    /** True only for the OH-launched task root: its token maps to the OH ability. */
    public final boolean ownsOhToken;
    /**
     * AOSP ActivityRecord.mOccludesParent: initially !(windowIsTranslucent ||
     * windowIsFloating) from the theme; changed at run time by
     * Activity.setTranslucent (convertToTranslucent / convertFromTranslucent,
     * AOSP setOccludesParent).  Records below a non-occluding top stay visible
     * and paused (T4a, Android_Task_InProcess_design 5.11).  Main-looper
     * writes; volatile for the binder-thread read in convert*.
     */
    public volatile boolean occludesParent;
    /** startActivityForResult request code (-1 = not for result). */
    public final int requestCode;
    /** startActivityForResult resultWho (fragment / child id), may be null. */
    public final String resultWho;
    /**
     * ActivityRecord.isNoHistory(): FLAG_ACTIVITY_NO_HISTORY on the intent or
     * android:noHistory in the manifest.  Finished instead of stopped.
     */
    public final boolean noHistory;

    /**
     * ActivityRecord.resultTo: the record that receives this one's result.
     * Cleared once the result was sent (ActivityRecord.finishActivityResults).
     */
    volatile TaskActivityRecord resultTo;
    /** startActivities lower record: in the stack, not instantiated in the client yet (5.9). */
    volatile boolean deferred;

    volatile State state = State.INITIALIZING;
    /** Window id of this Activity's main window (root: session persistentId; else alias); -1 = none. */
    volatile int windowId = -1;
    /** The main window reported a finished draw since it last became visible. */
    volatile boolean windowDrawn;
    /** App visibility last committed by the driver (WMS commitVisibility counterpart). */
    volatile boolean visible;
    /** DestroyActivityItem already scheduled (dedup). */
    volatile boolean destroyScheduled;

    /** ActivityRecord.results: results waiting for the next resume / launch. */
    private final ArrayList<ResultInfo> pendingResults = new ArrayList<>();
    /** ActivityRecord.newIntents: new intents waiting for the next resume / launch. */
    private final ArrayList<ReferrerIntent> pendingNewIntents = new ArrayList<>();

    /** OH-launched root (no result relationship inside the task). */
    TaskActivityRecord(IBinder token, ActivityInfo info, Intent intent, String callingPackage,
            boolean ownsOhToken, int requestCode) {
        this(token, info, intent, callingPackage, ownsOhToken, requestCode, null, null);
    }

    TaskActivityRecord(IBinder token, ActivityInfo info, Intent intent, String callingPackage,
            boolean ownsOhToken, int requestCode, TaskActivityRecord resultTo, String resultWho) {
        this.token = token;
        this.info = info;
        this.intent = intent;
        this.callingPackage = callingPackage;
        this.ownsOhToken = ownsOhToken;
        this.requestCode = requestCode;
        this.resultTo = resultTo;
        this.resultWho = resultWho;
        this.occludesParent = computeOccludesParent(info);
        this.noHistory = computeNoHistory(info, intent);
    }

    boolean isLive() {
        State s = state;
        return s != State.FINISHING && s != State.DESTROYED;
    }

    /** Started for a result that is still owed to a record (ActivityRecord.resultTo != null). */
    boolean isStartedForResult() {
        return requestCode >= 0 && resultTo != null;
    }

    /** Component of this record (ActivityRecord.mActivityComponent). */
    ComponentName component() {
        if (info != null && info.name != null) {
            String pkg = info.packageName != null ? info.packageName
                    : (info.applicationInfo != null ? info.applicationInfo.packageName : null);
            if (pkg != null) return new ComponentName(pkg, info.name);
        }
        return intent != null ? intent.getComponent() : null;
    }

    /** Same component as {@code cn} (null never matches). */
    boolean isComponent(ComponentName cn) {
        ComponentName mine = component();
        return mine != null && mine.equals(cn);
    }

    // ---------------- pending results / new intents ----------------

    synchronized void addResult(ResultInfo r) {
        pendingResults.add(r);
    }

    /** Drain the pending results; null when there are none. */
    synchronized List<ResultInfo> takeResults() {
        if (pendingResults.isEmpty()) return null;
        List<ResultInfo> out = new ArrayList<>(pendingResults);
        pendingResults.clear();
        return out;
    }

    synchronized void addNewIntent(ReferrerIntent i) {
        pendingNewIntents.add(i);
    }

    /** Drain the pending new intents; null when there are none. */
    synchronized List<ReferrerIntent> takeNewIntents() {
        if (pendingNewIntents.isEmpty()) return null;
        List<ReferrerIntent> out = new ArrayList<>(pendingNewIntents);
        pendingNewIntents.clear();
        return out;
    }

    synchronized int pendingCount() {
        return pendingResults.size() + pendingNewIntents.size();
    }

    String shortName() {
        if (info == null || info.name == null) return String.valueOf(token);
        int dot = info.name.lastIndexOf('.');
        return dot >= 0 ? info.name.substring(dot + 1) : info.name;
    }

    private static boolean computeNoHistory(ActivityInfo info, Intent intent) {
        boolean byIntent = intent != null
                && (intent.getFlags() & Intent.FLAG_ACTIVITY_NO_HISTORY) != 0;
        boolean byManifest = info != null && (info.flags & ActivityInfo.FLAG_NO_HISTORY) != 0;
        return byIntent || byManifest;
    }

    /**
     * Theme lookup as ActivityRecord does through AttributeCache
     * (Window_windowIsTranslucent / Window_windowIsFloating).  Any failure
     * reads as occluding, which is the T1 behaviour anyway.
     */
    private static boolean computeOccludesParent(ActivityInfo info) {
        if (info == null) return true;
        try {
            android.app.Application app = android.app.ActivityThread.currentApplication();
            if (app == null) return true;
            int themeRes = info.getThemeResource();
            if (themeRes == 0) return true;
            android.content.res.Resources.Theme theme = app.getResources().newTheme();
            theme.applyStyle(themeRes, true);
            boolean translucent = readBool(theme, android.R.attr.windowIsTranslucent);
            boolean floating = readBool(theme, android.R.attr.windowIsFloating);
            return !(translucent || floating);
        } catch (Throwable t) {
            if (AdapterTaskManager.DIAG) {
                AdapterLog.d(AdapterTaskManager.TAG, "occludesParent lookup failed for "
                        + info.name + ": " + t);
            }
            return true;
        }
    }

    private static boolean readBool(android.content.res.Resources.Theme theme, int attr) {
        android.content.res.TypedArray a = theme.obtainStyledAttributes(new int[] { attr });
        try {
            return a.getBoolean(0, false);
        } finally {
            a.recycle();
        }
    }

    @Override
    public String toString() {
        TaskActivityRecord rt = resultTo;
        return "TaskActivityRecord{" + shortName() + " state=" + state
                + " ownsOh=" + ownsOhToken + " occludes=" + occludesParent
                + " window=" + windowId + " drawn=" + windowDrawn + " visible=" + visible
                + " req=" + requestCode
                + (rt != null ? " resultTo=" + rt.shortName() : "")
                + (noHistory ? " noHistory" : "")
                + (deferred ? " deferred" : "")
                + " pending=" + pendingCount()
                + " token=" + token + "}";
    }
}
