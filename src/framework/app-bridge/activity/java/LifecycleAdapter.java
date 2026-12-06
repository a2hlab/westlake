/*
 * LifecycleAdapter.java
 *
 * Bidirectional mapping between Android Activity lifecycle and
 * OpenHarmony Ability lifecycle.
 *
 * Android:  onCreate -> onStart -> onResume -> onPause -> onStop -> onDestroy
 * OH:       onCreate -> onWindowStageCreate -> onForeground -> onBackground
 *                    -> onWindowStageDestroy -> onDestroy
 *
 * Mapping strategy:
 *   Android onCreate + onStart   <->  OH onCreate + onWindowStageCreate
 *   Android onResume             <->  OH onForeground
 *   Android onPause              <->  (intermediate state, no direct OH equivalent)
 *   Android onStop               <->  OH onBackground
 *   Android onDestroy            <->  OH onWindowStageDestroy + onDestroy
 */
package adapter.activity;

import adapter.core.OHEnvironment;

import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import adapter.core.AdapterLog;

public class LifecycleAdapter {

    private static final String TAG = "OH_LifecycleAdapter";

    // OH Ability lifecycle state constants (maps to OH AbilityLifecycleExecutor::LifecycleState)
    public static final int OH_STATE_INITIAL = 0;
    public static final int OH_STATE_INACTIVE = 1;       // onCreate completed
    public static final int OH_STATE_FOREGROUND_NEW = 2;  // onForeground
    public static final int OH_STATE_BACKGROUND_NEW = 4;  // onBackground

    // Android Activity lifecycle state constants
    public static final int ANDROID_STATE_CREATED = 1;
    public static final int ANDROID_STATE_STARTED = 2;
    public static final int ANDROID_STATE_RESUMED = 3;
    public static final int ANDROID_STATE_PAUSED = 4;
    public static final int ANDROID_STATE_STOPPED = 5;
    public static final int ANDROID_STATE_DESTROYED = 6;

    private static volatile LifecycleAdapter sInstance;

    public static LifecycleAdapter getInstance() {
        if (sInstance == null) {
            synchronized (LifecycleAdapter.class) {
                if (sInstance == null) {
                    sInstance = new LifecycleAdapter();
                }
            }
        }
        return sInstance;
    }

    private LifecycleAdapter() {
    }

    // ============================================================
    // W9 (2026-05-18): INACTIVE heartbeat via Application.ActivityLifecycleCallbacks
    //
    // AOSP fires no IPC to AMS between onCreate/onStart and onResume (confirmed via
    // grep over frameworks/base/core/java/android/app/servertransaction/*.java —
    // only ResumeActivityItem.postExecute calls ActivityClient.activityResumed).
    // OH protocol expects AbilityTransitionDone(token, INACTIVE=1) after onStart-done
    // (see doc §2.1 + §4.1.4 message 11 / W9). Adapter installs an
    // ActivityLifecycleCallbacks via Application.registerActivityLifecycleCallbacks
    // to hook onActivityStarted, which fires from Instrumentation.callActivityOnStart
    // → Activity.dispatchActivityStarted — semantically "onStart returned, onResume
    // not yet started".
    //
    // Idempotent: sCallbackRegistered guards against duplicate registration if
    // ensureBindApplication retries.
    // ============================================================
    private static volatile boolean sCallbackRegistered = false;

    /**
     * Register the OH INACTIVE heartbeat callback on the given Application.
     * Called from AppSchedulerBridge.ensureBindApplication after handleBindApplication
     * returns (i.e., Application.onCreate done, but before any Activity launch).
     */
    public void registerInactiveHeartbeatCallback(android.app.Application app) {
        if (app == null) {
            AdapterLog.w(TAG, "W9 registerInactiveHeartbeatCallback: null Application");
            return;
        }
        if (sCallbackRegistered) {
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "W9 callback already registered, skip");
            return;
        }
        try {
            app.registerActivityLifecycleCallbacks(new OhInactiveHeartbeatCallbacks());
            sCallbackRegistered = true;
            if (AdapterLog.on(AdapterLog.INFO)) AdapterLog.i(TAG, "W9 ActivityLifecycleCallbacks registered for OH INACTIVE heartbeat");
        } catch (Throwable t) {
            AdapterLog.e(TAG, "W9 registerInactiveHeartbeatCallback failed", t);
        }
    }

    /**
     * ActivityLifecycleCallbacks impl that fires OH AbilityTransitionDone(INACTIVE=1)
     * at Activity.onStart-done timing (between onStart and onResume).
     * Other callbacks intentionally no-op — Resume/Pause/Stop/Destroy heartbeats are
     * already handled by ActivityClientControllerAdapter overrides on the
     * IActivityClientController.Stub path.
     */
    private static final class OhInactiveHeartbeatCallbacks
            implements android.app.Application.ActivityLifecycleCallbacks {
        @Override
        public void onActivityCreated(android.app.Activity activity, android.os.Bundle savedInstanceState) { /* no-op */ }

        @Override
        public void onActivityStarted(android.app.Activity activity) {
            // Get Android Activity token via reflection (Activity.mToken is private).
            // Same access pattern as ActivityClientControllerAdapter uses for first-frame gate.
            IBinder token = null;
            try {
                java.lang.reflect.Field mTokenField =
                        android.app.Activity.class.getDeclaredField("mToken");
                mTokenField.setAccessible(true);
                Object tok = mTokenField.get(activity);
                if (tok instanceof IBinder) token = (IBinder) tok;
            } catch (Throwable t) {
                AdapterLog.e(TAG, "W9 onActivityStarted: failed to read Activity.mToken", t);
                return;
            }
            if (token == null) {
                AdapterLog.w(TAG, "W9 onActivityStarted: Activity.mToken is null");
                return;
            }
            // Forward to ActivityClientControllerAdapter (same package, package-visible
            // static wrapper). It does OhTokenRegistry lookup + nativeAbilityTransitionDone.
            ActivityClientControllerAdapter.reportInactiveHeartbeatForToken(token);
        }

        @Override
        public void onActivityResumed(android.app.Activity activity) { /* no-op — handled by ActivityClientControllerAdapter.activityResumed */ }

        @Override
        public void onActivityPaused(android.app.Activity activity) { /* no-op — handled by activityPaused override */ }

        @Override
        public void onActivityStopped(android.app.Activity activity) { /* no-op — handled by activityStopped override */ }

        @Override
        public void onActivitySaveInstanceState(android.app.Activity activity, android.os.Bundle outState) { /* no-op */ }

        @Override
        public void onActivityDestroyed(android.app.Activity activity) { /* no-op — handled by activityDestroyed override */ }
    }

    /**
     * Legacy int-keyed OH lifecycle callback.  Bound from native
     * (core/jni/adapter_bridge.cpp:132 GetMethodID "onOHLifecycleCallback"),
     * but nothing ever reaches it: AdapterBridge::callbackLifecycleChange --
     * its only invoker -- has no callers of its own.  Real OH lifecycle events
     * all arrive through dispatchOhLifecycleByActivityToken (IBinder-keyed).
     *
     * Kept as a shell only because AdapterBridge::initialize returns false when
     * this method ID is missing, which would disable the whole bridge.  Do not
     * delete it without removing that GetMethodID in the same change.
     */
    public void onOHLifecycleCallback(int abilityToken, int ohState) {
        AdapterLog.w(TAG, "onOHLifecycleCallback: legacy int-key path is not wired"
                + " (abilityToken=" + abilityToken
                + " ohState=" + ohStateName(ohState) + ")");
    }

    /**
     * G2.14m (2026-05-01): direct dispatch by Android Activity IBinder.
     * Used by AbilitySchedulerBridge.onScheduleAbilityTransaction when the
     * OH ability tokenAddr has already been resolved via OhTokenRegistry to
     * the Android Activity IBinder.  This is the only live OH lifecycle entry
     * point; the abilityRecordId-keyed one it replaced never had the right key
     * for the IAbilityScheduler IPC path and is gone.
     */
    public void dispatchOhLifecycleByActivityToken(android.os.IBinder activityToken,
                                                     int ohState) {
        dispatchOhLifecycleByActivityToken(activityToken, ohState, false /* isNewWant */);
    }

    /**
     * Same, carrying OH's isNewWant (the root ability was started again while
     * alive).  A task that went in-process (Android_Task_InProcess_design 5.5)
     * is a session-level target: the transaction fans out to its stack in
     * TaskLifecycleDriver, which also owns the acknowledgement.  Every other
     * token takes the existing per-Activity path below; isNewWant is not used
     * there (unchanged behaviour).
     */
    public void dispatchOhLifecycleByActivityToken(android.os.IBinder activityToken,
                                                     int ohState, boolean isNewWant) {
        dispatchOhLifecycleByActivityToken(activityToken, ohState, isNewWant, null);
    }

    void dispatchOhLifecycleByActivityToken(android.os.IBinder activityToken,
                                            int ohState, boolean isNewWant, String wantJson) {
        if (ohState == OH_STATE_INITIAL) PendingOhLaunchGate.destroyed(activityToken);
        AdapterTaskManager tasks = AdapterTaskManager.getInstance();
        TaskRecord task = tasks.taskOf(activityToken);
        if (task != null) {
            if (ohState == OH_STATE_FOREGROUND_NEW) {
                String launchId = PendingOhLaunchGate.launchIdFromWant(wantJson);
                // A warm task may never report another resume. Overflow uses the caller's timeout.
                if (launchId != null) task.pendingTrampolineLaunchIds.offer(launchId);
            } else if (ohState == OH_STATE_BACKGROUND_NEW || ohState == OH_STATE_INITIAL) {
                task.pendingTrampolineLaunchIds.clear();
            }
        }
        if (task != null && task.inProcess) {
            AdapterLog.i(TAG, "OH callback (task " + task.resolveTaskId() + "): state="
                    + ohStateName(ohState) + " newWant=" + isNewWant + " -> in-process fan-out");
            adapter.core.OhTokenRegistry.ensureLaunchSeq(activityToken);
            if (ohState == OH_STATE_FOREGROUND_NEW) {
                adapter.core.OhTokenRegistry.setForeground(activityToken);
            }
            tasks.noteOhState(activityToken, ohState);
            TaskLifecycleDriver.getInstance().onOhTransactionOnMain(task, ohState, isNewWant);
            return;
        }
        // Bookkeeping only (a task that may go in-process later needs to know
        // whether its session is foreground); no behaviour change here.
        tasks.noteOhState(activityToken, ohState);
        int androidState = mapOHToAndroid(ohState);
        AdapterLog.i(TAG, "OH callback (direct token): state=" + ohStateName(ohState)
                + " -> " + androidStateName(androidState)
                + " activityToken=" + activityToken);
        // 2026-06-01 issue-1 (flicker) tracking — done HERE (on the OH callback
        // thread, before the main-looper post) so it is reliable + early:
        //  - assign a monotonic launch seq on first sight of a token (cold-launch
        //    resume may arrive via LaunchActivityItem, not the RESUMED dispatch);
        //  - mark the current foreground activity on every FOREGROUND callback,
        //    so a sibling's FOREGROUND is recorded before the previous top's
        //    window relayout-hide fires.
        adapter.core.OhTokenRegistry.ensureLaunchSeq(activityToken);
        if (ohState == OH_STATE_FOREGROUND_NEW) {
            adapter.core.OhTokenRegistry.setForeground(activityToken);
        }
        dispatchByActivityToken(activityToken, androidState);
    }

    /**
     * Internal: dispatch directly with a known Android Activity IBinder.
     * Builds the ClientTransaction straight from the Android token, with no
     * int → IBinder lookup in between.
     *
     * 2026-05-08 G2.14x: this method is invoked from the OH binder thread
     * (e.g. OH_AbilitySched-XXXX). hitrace evidence showed every lifecycle
     * Choreographer / doFrame / activityResume mark was emitted on the binder
     * thread, while main thread (Looper.loop()) sat idle in epoll_wait. Reason:
     * appThread.scheduleTransaction() local-call goes through ActivityThread.H
     * Handler which is bound to main Looper, but ClientTransaction.preExecute()
     * and any synchronous follow-up runs on the calling thread first; subsequent
     * callbacks from the lifecycle pipeline (vsync, doFrame stub) then fired in
     * the binder thread context, never giving control back to main. Solution:
     * post the entire transaction-build + schedule onto main Looper so the
     * whole lifecycle handling runs in the proper thread context that
     * ViewRootImpl / ThreadedRenderer / hwui RenderThread expects.
     *
     * Same pattern already proved correct in AppSchedulerBridge.notifyForegroundDeferred
     * (Handler(Looper.getMainLooper()).post(...)).
     */
    private void dispatchByActivityToken(final android.os.IBinder activityToken,
                                          final int androidState) {
        Handler mainHandler = new Handler(Looper.getMainLooper());
        mainHandler.post(new Runnable() {
            @Override public void run() {
                dispatchByActivityTokenOnMainLooper(activityToken, androidState);
                // Acknowledge OH's background transition.
                //
                // OH backgrounds an ability and waits for
                // AbilityTransitionDone(BACKGROUND) before terminating it.  The
                // adapter's other BACKGROUND reporter is
                // ActivityClientControllerAdapter.activityStopped, which AOSP does
                // not call for a FINISHING Activity (it goes straight to destroy),
                // so a back-key pop produced no acknowledgement at all: measured
                // 2026-08-10, OH waited the full 3 s and logged
                //   AMS: LIFECYCLE_TIMEOUT ... SecondActivity background timeout!
                // after which the window was never removed and the next window's
                // buffer allocation failed (EGL_BAD_ALLOC -> RenderThread abort).
                //
                // Timing matters and was measured the hard way: acknowledging
                // eagerly from onBackPressed (right after TerminateAbility) is
                // rejected with rc=22, because OH has not entered the background
                // transition yet.  Here we are inside OH's own background
                // callback and the Android stop transaction has just been
                // dispatched on the main looper -- the same point at which AOSP
                // itself would report activityStopped.
                if (androidState == ANDROID_STATE_STOPPED) {
                    ActivityClientControllerAdapter.reportBackgroundAckForToken(activityToken);
                }
            }
        });
        AdapterLog.i(TAG, "dispatchByActivityToken posted to main Looper: "
                + androidStateName(androidState));
    }

    private void dispatchByActivityTokenOnMainLooper(android.os.IBinder activityToken,
                                                      int androidState) {
        try {
            android.app.ActivityThread activityThread =
                    android.app.ActivityThread.currentActivityThread();
            if (activityThread == null) {
                AdapterLog.e(TAG, "ActivityThread not available");
                return;
            }
            android.app.IApplicationThread appThread = activityThread.getApplicationThread();
            if (appThread == null) {
                AdapterLog.e(TAG, "ApplicationThread not available");
                return;
            }
            // AOSP 17: a transaction is a flat item list; every item carries its
            // own Activity token and items execute in insertion order, so a
            // result item must be added before the lifecycle item it rides on
            // (ActivityTaskSupervisor.realStartActivityLocked does the same).
            android.app.servertransaction.ClientTransaction transaction =
                    new android.app.servertransaction.ClientTransaction(appThread);
            switch (androidState) {
                case ANDROID_STATE_RESUMED: {
                    // Results parked while the Activity was not resumed ride on
                    // its resume transaction, as ATMS does for ActivityRecord
                    // pending results (PermissionRequestBridge, design 6.4).
                    java.util.List<android.app.ResultInfo> parked =
                            PermissionRequestBridge.takePendingResults(activityToken);
                    if (parked != null && !parked.isEmpty()) {
                        transaction.addTransactionItem(
                                new android.app.servertransaction.ActivityResultItem(
                                        activityToken, parked));
                        AdapterLog.i(TAG, "resume carries " + parked.size() + " parked result(s)");
                    }
                    // A configuration change that arrived while this activity was
                    // stopped is decided now (AOSP ensureActivityConfiguration on
                    // becoming visible) and rides on this resume transaction
                    // (Runtime_Configuration_Change_design.html 4.5).
                    ConfigurationChangeDispatcher.replayIfPending(activityToken, transaction);
                    transaction.addTransactionItem(
                            new android.app.servertransaction.ResumeActivityItem(
                                    activityToken, true /* isForward */,
                                    false /* shouldSendCompatFakeFocus */));
                    break;
                }
                case ANDROID_STATE_PAUSED:
                    transaction.addTransactionItem(
                            new android.app.servertransaction.PauseActivityItem(activityToken));
                    break;
                case ANDROID_STATE_STOPPED:
                    transaction.addTransactionItem(
                            new android.app.servertransaction.StopActivityItem(activityToken));
                    break;
                case ANDROID_STATE_DESTROYED:
                    // finished=true: reaching DESTROYED means OH sent INITIAL, which
                    // (since the 2026-07-20 bridge-constant fix, see mapOHToAndroid)
                    // comes only from AbilityRecord::Terminate — a real teardown, never
                    // a recents minimize.  Two consequences, both wanted:
                    //   - Activity.isFinishing() becomes true (ActivityThread:5580),
                    //     matching what AOSP reports for a genuine finish;
                    //   - handleDestroyActivity calls ActivityClient.activityDestroyed()
                    //     (ActivityThread:5705, gated on finishing), which is the OH
                    //     terminate completion ack — without it OH never learns the
                    //     destroy finished and waits out its "terminate timeout".
                    // ActivityClientRecord removal is unaffected: mActivities.remove()
                    // at ActivityThread:5627 is unconditional.
                    transaction.addTransactionItem(
                            new android.app.servertransaction.DestroyActivityItem(
                                    activityToken, true /* finished */));
                    cleanupDestroyed(activityToken);
                    break;
                default:
                    AdapterLog.w(TAG, "dispatchByActivityToken: unsupported androidState="
                            + androidState);
                    return;
            }
            appThread.scheduleTransaction(transaction);
            AdapterLog.i(TAG, "ClientTransaction scheduled on main Looper (direct token): "
                    + androidStateName(androidState));

            // 2026-06-01 multi-Activity back-stack fix — unified WMS-role coordinator.
            // The adapter replaced WMS but, on the legacy WindowManager path, never
            // drives IWindow.dispatchAppVisibility (SessionStageBridge only serves
            // the SCB path).  So a re-shown activity (Main revealed by a back-stack
            // pop) keeps ViewRootImpl.mAppVisible=false -> getHostVisibility()=GONE
            // -> relayout GONE -> its window is never re-shown/re-focused.  Mirror
            // WMS: tie app-visibility to the activity's foreground/background.  Once
            // mAppVisible flips true the app's next relayout reports VISIBLE, which
            // drives showWindow()+RequestFocus() (oh_window_manager_client) — closing
            // the whole revealed-window-show+focus chain.
            if (androidState == ANDROID_STATE_RESUMED) {
                setAppVisibility(activityToken, true);
            } else if (androidState == ANDROID_STATE_STOPPED) {
                setAppVisibility(activityToken, false);
            }

        } catch (Throwable t) {
            AdapterLog.e(TAG, "dispatchByActivityTokenOnMainLooper failed", t);
        }
    }

    /**
     * Per-Activity adapter state that ends with the Activity's destroy.  Shared
     * by the OH INITIAL dispatch above and TaskLifecycleDriver (in-process
     * Activities are destroyed without OH).
     */
    static void cleanupDestroyed(android.os.IBinder activityToken) {
        // AOSP clearPendingResultForActivity: ACTIVITY_RESULT senders
        // (Activity.createPendingResult) die with their hosting activity
        // (PendingIntent_WantAgent_design.html 5.3).
        PendingIntentController.getInstance().onActivityDestroyed(activityToken);
        // startActivities back stack hosted by this activity ends with it
        // (StartActivities_BackStack_design.html 4.5).
        PendingBackStackRegistry.getInstance().clearFor(activityToken);
        ConfigurationChangeDispatcher.remove(activityToken);
    }

    // 2026-06-01 multi-Activity back-stack fix (issue 1, flicker): launch order
    // and the current foreground activity decide whether a window is kept
    // (not RemoveWindow'd) instead of flickering the launcher through the gap.
    // Both now live on the session record in adapter.core.OhTokenRegistry, so a
    // dead session drops them with everything else it owns.

    /**
     * Whether {@code token}'s window is currently COVERED by a newer sibling
     * activity that is foreground (e.g. Main covered by Second in the same
     * mission), as opposed to being minimized (foreground is itself / launcher)
     * or being torn down on top (it is the newer one).  WindowSessionAdapter
     * uses this to keep a covered window in WMS (mirrors native — covered
     * windows are retained behind the opaque covering window) instead of
     * RemoveWindow, which left a launcher-flicker gap before the new window
     * appeared.  Correct for: cover (skip), back-pop (remove the popped top),
     * home/recents minimize (remove).
     */
    /** Current foreground activity token (most recent OH FOREGROUND callback). */
    public static android.os.IBinder getForegroundToken() {
        return adapter.core.OhTokenRegistry.getForegroundToken();
    }

    public static boolean isCoveredByNewerForeground(android.os.IBinder token) {
        android.os.IBinder fg = adapter.core.OhTokenRegistry.getForegroundToken();
        long fgSeq = adapter.core.OhTokenRegistry.getLaunchSeq(fg);
        long mySeq = adapter.core.OhTokenRegistry.getLaunchSeq(token);
        boolean covered = token != null && fg != null && fg != token
                && fgSeq != 0L && mySeq != 0L
                && fgSeq > mySeq;
        AdapterLog.i(TAG, "isCoveredByNewerForeground token=" + token + " mySeq=" + mySeq
                + " fg=" + fg + " fgSeq=" + fgSeq + " -> " + covered);
        return covered;
    }

    /**
     * 2026-06-01 multi-Activity back-stack fix — adapter-as-WMS app-visibility driver.
     *
     * Reflectively calls the activity's ViewRootImpl.mWindow.dispatchAppVisibility,
     * the exact callback real WMS sends to set ViewRootImpl.mAppVisible.  Needed
     * because the legacy WindowManager path never routes through SessionStageBridge
     * (SCB-only), so on a back-stack pop the revealed Main kept mAppVisible=false.
     * Idempotent / best-effort; failures are logged and swallowed.
     */
    private static void setAppVisibility(android.os.IBinder activityToken, boolean visible) {
        // AOSP 17 IWindow has only dispatchAppVisibility(boolean, int); the
        // former reflective lookup of the one-argument form threw on every call
        // (NoSuchMethodException, R2 in Android_Task_InProcess design 8), so the
        // legacy path never set ViewRootImpl.mAppVisible.  One implementation
        // for both paths: the typed AOSP 17 call in setTaskAppVisibility.
        setTaskAppVisibility(activityToken, visible);
    }
    /**
     * App visibility for an Activity of an in-process task
     * (TaskLifecycleDriver; WMS commitVisibility counterpart, design 5.4).
     *
     * Same lookup as setAppVisibility above, but calls the AOSP 17 IWindow
     * signature dispatchAppVisibility(boolean visible, int seqId) (seqId 0 under
     * the legacy seq semantics, R-023) through the typed interface.  The legacy
     * setAppVisibility is left exactly as it is (zero-regression rule) -- it
     * still looks up the one-argument form.
     */
    static void setTaskAppVisibility(android.os.IBinder activityToken, boolean visible) {
        try {
            android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
            if (at == null) return;
            java.lang.reflect.Field mActivitiesF =
                    android.app.ActivityThread.class.getDeclaredField("mActivities");
            mActivitiesF.setAccessible(true);
            Object mActivities = mActivitiesF.get(at);
            Object r = mActivities.getClass().getMethod("get", Object.class)
                    .invoke(mActivities, activityToken);
            if (r == null) {
                if (AdapterTaskManager.DIAG) {
                    AdapterLog.i(TAG, "setTaskAppVisibility(" + visible
                            + "): no ActivityClientRecord yet for " + activityToken);
                }
                return;
            }
            java.lang.reflect.Field activityF = r.getClass().getDeclaredField("activity");
            activityF.setAccessible(true);
            Object activity = activityF.get(r);
            if (!(activity instanceof android.app.Activity)) return;
            android.view.Window window = ((android.app.Activity) activity).getWindow();
            if (window == null) return;
            android.view.View decor = window.peekDecorView();
            if (decor == null) return;
            android.view.ViewRootImpl viewRoot = decor.getViewRootImpl();
            if (viewRoot == null) {
                if (AdapterTaskManager.DIAG) {
                    AdapterLog.i(TAG, "setTaskAppVisibility(" + visible
                            + "): decor not attached yet, token=" + activityToken);
                }
                return;
            }
            java.lang.reflect.Field mWindowF = viewRoot.getClass().getDeclaredField("mWindow");
            mWindowF.setAccessible(true);
            Object w = mWindowF.get(viewRoot);  // ViewRootImpl.W (IWindow.Stub)
            if (!(w instanceof android.view.IWindow)) return;
            android.view.IWindow iwindow = (android.view.IWindow) w;
            iwindow.dispatchAppVisibility(visible, 0);
            AdapterLog.i(TAG, "setTaskAppVisibility(" + visible + ") token=" + activityToken);
            adapter.window.WindowSessionAdapter.propagateAppVisibility(
                    activityToken, iwindow.asBinder(), visible);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "setTaskAppVisibility(" + visible + ") failed: " + t);
        }
    }

    // ==================== State Mapping ====================

    /**
     * OH→Android lifecycle state mapping.
     *
     * Each OH AbilityLifeCycleState maps to one Android Activity lifecycle state:
     *   FOREGROUND_NEW (Home-return / launch resume) → RESUMED
     *   BACKGROUND_NEW (Home / recents minimize, MoveToBackground) → STOPPED
     *                  (keep the Activity alive so a later FOREGROUND re-resumes it)
     *   INACTIVE       → STARTED
     *   INITIAL        → DESTROYED
     *
     * OH emits INITIAL ONLY from AbilityRecord::Terminate (verified in
     * lifecycle_deal.cpp — Terminate sets ABILITY_STATE_INITIAL, while
     * MoveToBackground/BackgroundNew set BACKGROUND/BACKGROUND_NEW), so INITIAL
     * unambiguously means terminate and maps straight to DESTROYED (drives
     * onDestroy → destroySession → OH window node cleanup, fixing the
     * multitask-removal window residue).  Minimize arrives as BACKGROUND_NEW
     * (→ STOPPED) since the AbilitySchedulerBridge BACKGROUND_NEW constant was
     * fixed (was 4, OH's real value is 6).  Cold-launch does not use this path
     * (it goes through LaunchActivityItem).
     */
    private int mapOHToAndroid(int newOhState) {
        switch (newOhState) {
            case OH_STATE_INACTIVE:
                return ANDROID_STATE_STARTED;
            case OH_STATE_FOREGROUND_NEW:
                return ANDROID_STATE_RESUMED;
            case OH_STATE_BACKGROUND_NEW:
                return ANDROID_STATE_STOPPED;
            case OH_STATE_INITIAL:
                // 2026-07-20: re-applied unconditional DESTROYED.  OH emits INITIAL ONLY
                // from AbilityRecord::Terminate (lifecycle_deal.cpp), so it unambiguously
                // means terminate — drive onDestroy → destroySession → OH window node
                // cleanup (fixes multitask-removal window residue).  Minimize now arrives
                // as BACKGROUND_NEW (→ STOPPED, above) thanks to the bridge constant fix,
                // so the prev-based STOPPED special-case is no longer needed.  The bug #2
                // experiment (prev-based revert) is over — the back-stack regression was
                // the BBQ-destroy race, not this mapping.
                return ANDROID_STATE_DESTROYED;
            default:
                return ANDROID_STATE_DESTROYED;
        }
    }

    /**
     * 2026-05-26 — back-key dispatch structural probe.
     *
     * The IME probe (probeAndFixIme, retired 2026-09-22 with the real OH IMF
     * bridge -- input_method_adapter_design_v2 G6) reported mCurBindState==null → key events
     * SHOULD forward past ImeInputStage to ViewPostImeInputStage.processKeyEvent,
     * which calls mView.dispatchKeyEvent → DecorView.dispatchKeyEvent →
     * decorWindow.getCallback().dispatchKeyEvent (== Activity) → onKeyUp →
     * onBackPressed.  The native side already confirms the key reaches
     * ViewRootImpl's InputConsumer (OnInputEvent ENTERED + writeKeyEvent sent +
     * FINISHED ACK).  Yet back does nothing, so the `cb != null` branch in
     * DecorView.dispatchKeyEvent is being skipped.
     *
     * Standard attach (Activity.attach → PhoneWindow.setCallback(activity))
     * should make getCallback() non-null, so a structural invariant must be
     * broken.  DecorView.dispatchKeyEvent uses `mWindow.getCallback()` where
     * mWindow is the DecorView's OWN window field — not Activity.getWindow()
     * directly.  This probe dumps every object on that path so we can see which
     * invariant fails:
     *   - is ViewRootImpl.mView the SAME object as Activity.mDecor?
     *   - is Activity.getWindow().getCallback() the Activity (non-null)?
     *   - is DecorView.mWindow == Activity.getWindow(), and is its callback the
     *     Activity?  (If decor belongs to a different PhoneWindow whose callback
     *     was never set, the cb branch is skipped even though Activity's own
     *     window callback is fine.)
     *   - mLastWasImTarget (cross-check the IME-stage engagement for keys).
     * Read-only; no state mutation; idempotent.
     */
    private static void probeKeyDispatchPath(Object activity, Object mDecor, String tp) {
        try {
            // ViewRootImpl.mView vs Activity.mDecor identity + mLastWasImTarget
            Object viewRoot = null;
            Object vrMView = null;
            boolean vrMLastWasImTarget = false;
            boolean imTargetFound = false;
            try {
                Class<?> viewClass = Class.forName("android.view.View");
                viewRoot = viewClass.getMethod("getViewRootImpl").invoke(mDecor);
                if (viewRoot != null) {
                    Class<?> vriClass = viewRoot.getClass();
                    java.lang.reflect.Field mViewF = vriClass.getDeclaredField("mView");
                    mViewF.setAccessible(true);
                    vrMView = mViewF.get(viewRoot);
                    try {
                        java.lang.reflect.Field imF = vriClass.getDeclaredField("mLastWasImTarget");
                        imF.setAccessible(true);
                        vrMLastWasImTarget = imF.getBoolean(viewRoot);
                        imTargetFound = true;
                    } catch (NoSuchFieldException ignore) { }
                }
            } catch (Throwable t) { /* fall through with nulls */ }

            int decorId = System.identityHashCode(mDecor);
            int mViewId = (vrMView == null) ? 0 : System.identityHashCode(vrMView);
            boolean mViewIsDecor = (vrMView == mDecor);

            // Activity.getWindow() + its callback (standard-attach side)
            Object actWindow = null, actCb = null;
            try {
                actWindow = activity.getClass().getMethod("getWindow").invoke(activity);
                if (actWindow != null) {
                    actCb = actWindow.getClass().getMethod("getCallback").invoke(actWindow);
                }
            } catch (Throwable t) { /* ignore */ }

            // DecorView.mWindow + its callback — this is what
            // DecorView.dispatchKeyEvent actually reads.
            Object decorWindow = null, decorCb = null;
            try {
                java.lang.reflect.Field mWindowF = mDecor.getClass().getDeclaredField("mWindow");
                mWindowF.setAccessible(true);
                decorWindow = mWindowF.get(mDecor);
                if (decorWindow != null) {
                    decorCb = decorWindow.getClass().getMethod("getCallback").invoke(decorWindow);
                }
            } catch (Throwable t) { /* ignore */ }

            String m = tp + "[KEY-DISPATCH]"
                    + " mView=" + (vrMView == null ? "null"
                            : vrMView.getClass().getSimpleName() + "@" + mViewId)
                    + " mDecor=" + mDecor.getClass().getSimpleName() + "@" + decorId
                    + " mView==mDecor=" + mViewIsDecor
                    + " | actWindow=" + (actWindow == null ? "null"
                            : "@" + System.identityHashCode(actWindow))
                    + " actCb=" + (actCb == null ? "NULL"
                            : actCb.getClass().getName() + "@" + System.identityHashCode(actCb))
                    + " actCb==activity=" + (actCb == activity)
                    + " | decorWindow=" + (decorWindow == null ? "null"
                            : "@" + System.identityHashCode(decorWindow))
                    + " decorWindow==actWindow=" + (decorWindow != null && decorWindow == actWindow)
                    + " decorCb=" + (decorCb == null ? "NULL"
                            : decorCb.getClass().getName() + "@" + System.identityHashCode(decorCb))
                    + " decorCb==activity=" + (decorCb == activity)
                    + " | mLastWasImTarget=" + (imTargetFound ? String.valueOf(vrMLastWasImTarget) : "<no-field>");
            if (AdapterLog.on(AdapterLog.INFO)) AdapterLog.i(TAG, m);
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, m);
        } catch (Throwable t) {
            AdapterLog.e(TAG, tp + "[KEY-DISPATCH] failed", t);
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, tp + "[KEY-DISPATCH] failed: " + t);
        }
    }


    // ==================== Utility Methods ====================

    private static String androidStateName(int state) {
        switch (state) {
            case ANDROID_STATE_CREATED:   return "CREATED";
            case ANDROID_STATE_STARTED:   return "STARTED";
            case ANDROID_STATE_RESUMED:   return "RESUMED";
            case ANDROID_STATE_PAUSED:    return "PAUSED";
            case ANDROID_STATE_STOPPED:   return "STOPPED";
            case ANDROID_STATE_DESTROYED: return "DESTROYED";
            default: return "UNKNOWN(" + state + ")";
        }
    }

    private static String ohStateName(int state) {
        switch (state) {
            case OH_STATE_INITIAL:        return "INITIAL";
            case OH_STATE_INACTIVE:       return "INACTIVE";
            case OH_STATE_FOREGROUND_NEW: return "FOREGROUND";
            case OH_STATE_BACKGROUND_NEW: return "BACKGROUND";
            default: return "UNKNOWN(" + state + ")";
        }
    }
}
