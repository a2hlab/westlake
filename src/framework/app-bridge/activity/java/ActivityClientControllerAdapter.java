/*
 * ActivityClientControllerAdapter.java
 *
 * Adapter for Android IActivityClientController interface using class inheritance.
 * Extends IActivityClientController.Stub directly — every AIDL method is overridden
 * with a typed signature checked at compile time.
 *
 * Replaces the prior Proxy.newProxyInstance + InvocationHandler approach
 * (B.20.r11), which was flagged in feedback.txt P0 as a recurrence of the
 * pattern user explicitly rejected in AA.23 (2026-04-27).  Per project iron
 * rule (CLAUDE.md "Forward Bridge Pattern (Class Inheritance)"), all AIDL
 * stub-side adapters must use class inheritance, not InvocationHandler.
 *
 * Routing strategy:
 *   - lifecycle reporters (activityIdle / activityResumed / activityPaused / ...) are
 *     informational signals from the client.  Native OH AbilityScheduler already
 *     has equivalent callbacks; the Android-side ones can be no-op for HelloWorld
 *     as the OH schedule path drives lifecycle directly.  Future stages may
 *     forward them to OH AbilityManagerService.
 *   - getters (getDisplayId / getCallingPackage / ...) return safe defaults.
 *   - controls (setImmersive / ...) are no-op.  setRequestedOrientation is
 *     bridged: recorded per activity token (the single source of the
 *     requested orientation, see orientation_adapter_design_v2 ch.5) and
 *     pushed to the activity's main OH window as ACTION_UPDATE_ORIENTATION.
 *
 * Method tags:
 *   [STUB]    - Returns safe default; no OH route yet.  HelloWorld doesn't need.
 *   [BRIDGED] - Routes to OH equivalent (none yet at B.30; placeholder for
 *               future Activity lifecycle bridge).
 *
 * Singleton accessor pattern matches DisplayManagerAdapter / ActivityManagerAdapter
 * etc., used by AppSpawnXInit.installActivityClientControllerStub() for
 * ActivityClient.INTERFACE_SINGLETON injection.
 */
package adapter.activity;

import android.app.ActivityManager;
import android.app.HandoffActivityData;
import android.app.IActivityClientController;
import android.app.IRequestFinishCallback;
import android.app.PictureInPictureParams;
import android.content.ComponentName;
import android.content.Intent;
import android.content.res.Configuration;
import android.os.Bundle;
import android.os.IBinder;
import android.os.IRemoteCallback;
import android.os.PersistableBundle;
import android.os.RemoteException;
import adapter.core.AdapterLog;
import android.view.RemoteAnimationDefinition;
import android.window.SizeConfigurationBuckets;

import java.util.concurrent.ConcurrentHashMap;

import com.android.internal.policy.IKeyguardDismissCallback;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
//
public final class ActivityClientControllerAdapter extends IActivityClientController.Stub
        implements IActivityClientController {

    private static final String TAG = "OH_ACCAdapter";

    private static volatile ActivityClientControllerAdapter sInstance;

    public static ActivityClientControllerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (ActivityClientControllerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new ActivityClientControllerAdapter();
                }
            }
        }
        return sInstance;
    }

    public ActivityClientControllerAdapter() {
        sFgWatchdogPreconnector = adapter.window.WindowSessionAdapter::ensureSessionForegroundForStart;
        AdapterLog.i(TAG, "ActivityClientControllerAdapter created (extends Stub)");
    }

    // ====================================================================
    // Lifecycle reporters (oneway) — informational; OH AbilityScheduler
    // drives lifecycle directly so Android-side reports are no-op.  [STUB]
    // ====================================================================

    // ----- G2.1 (2026-04-30): OH AbilityTransitionDone reverse callback -----
    // OH AMS expects the App to call AbilityTransitionDone(token, ohState,...)
    // after each lifecycle transition.  Without it, AMS triggers
    // LIFECYCLE_HALF_TIMEOUT (~1s) and kills the process.  We hook the
    // Android-side lifecycle reporters and forward the equivalent OH state.
    //
    // OH AbilityState enum (foundation/ability/.../ability_state.h):
    //   INITIAL=0  INACTIVE=1  ACTIVE=2  INACTIVATING=5  ACTIVATING=6
    //   TERMINATING=8  FOREGROUND=9  BACKGROUND=10
    //   FOREGROUNDING=11  BACKGROUNDING=12
    //
    // NOTE: these are the INTERNAL AMS state values. AbilityTransitionDone IPC
    // expects AbilityLifeCycleState (different enum). The translation is done
    // in nativeAbilityTransitionDone (JNI side) — see oh_ability_manager_client.cpp.
    static final int OH_STATE_FOREGROUND   = 9;
    static final int OH_STATE_BACKGROUND   = 10;
    private static final int OH_STATE_INACTIVE     = 1;
    private static final int OH_STATE_INITIAL      = 0;

    private static native int nativeAbilityTransitionDone(long ohTokenAddr, int ohState);

    // RC-05: Track per-token FOREGROUND acknowledgement for the current OH foreground
    // transition cycle so an off-main-thread watchdog can satisfy OH AMS's 5s
    // LIFECYCLE_TIMEOUT (2.5s LIFECYCLE_HALF_TIMEOUT) on heavy cold-start Android apps
    // whose Application.onCreate()/Activity.onCreate() legitimately runs >2.5s on main,
    // without sending duplicate AbilityTransitionDone(FOREGROUND) IPCs once onDraw runs.
    private static final java.util.concurrent.ConcurrentHashMap<Long, Boolean> sFgAckedCycle =
            new java.util.concurrent.ConcurrentHashMap<>();
    private static final java.util.concurrent.ConcurrentHashMap<Long, Boolean> sBgAckedCycle =
            new java.util.concurrent.ConcurrentHashMap<>();
    private static final java.util.concurrent.ConcurrentHashMap<Long, Integer> sLatestOhTargetState =
            new java.util.concurrent.ConcurrentHashMap<>();

    static void noteOhTargetState(long ohTokenAddr, int ohState) {
        if (ohTokenAddr != 0L) {
            sLatestOhTargetState.put(ohTokenAddr, ohState);
        }
    }

    static void clearOhTargetState(long ohTokenAddr) {
        if (ohTokenAddr != 0L) {
            sLatestOhTargetState.remove(ohTokenAddr);
        }
    }

    static boolean isOhTargetForeground(long ohTokenAddr) {
        return ohTokenAddr != 0L
                && Integer.valueOf(OH_STATE_FOREGROUND).equals(sLatestOhTargetState.get(ohTokenAddr));
    }

    static void clearOhFgAck(long ohTokenAddr) {
        if (ohTokenAddr != 0L) {
            sFgAckedCycle.remove(ohTokenAddr);
        }
    }

    static boolean tryClaimOhFgAck(long ohTokenAddr) {
        return ohTokenAddr != 0L && sFgAckedCycle.putIfAbsent(ohTokenAddr, Boolean.TRUE) == null;
    }

    static void clearOhBgAck(long ohTokenAddr) {
        if (ohTokenAddr != 0L) {
            sBgAckedCycle.remove(ohTokenAddr);
        }
    }

    static boolean tryClaimOhBgAck(long ohTokenAddr) {
        return ohTokenAddr != 0L && sBgAckedCycle.putIfAbsent(ohTokenAddr, Boolean.TRUE) == null;
    }

    // r5k: Pre-connect the main SceneSession before sending watchdog FOREGROUND ack
    // so heavy cold-start apps (e.g. Unity games with 5-8s onCreate) do not leave
    // SceneBoard's ISession in STATE_DISCONNECT past SceneBoard's ~5s timeout
    // (which otherwise fails late connectMainSession with code 29189 / wsErr=1005).
    private static volatile java.util.function.LongConsumer sFgWatchdogPreconnector;

    public static void setFgWatchdogPreconnector(java.util.function.LongConsumer preconnector) {
        sFgWatchdogPreconnector = preconnector;
    }

    static void ackOhForegroundFromWatchdog(long ohTokenAddr) {
        if (ohTokenAddr == 0L) return;
        if (adapter.core.OhTokenRegistry.isLaunchFailed(ohTokenAddr)) return;
        if (!tryClaimOhFgAck(ohTokenAddr)) return;
        java.util.function.LongConsumer preconnect = sFgWatchdogPreconnector;
        if (preconnect != null) {
            try {
                preconnect.accept(ohTokenAddr);
            } catch (Throwable t) {
                AdapterLog.w(TAG, "[r5k] watchdog preconnect failed: " + t);
            }
        }
        try {
            int rc = nativeAbilityTransitionDone(ohTokenAddr, OH_STATE_FOREGROUND);
            AdapterLog.i(TAG, "[RC-05] watchdog OH AbilityTransitionDone(token=0x"
                    + Long.toHexString(ohTokenAddr) + ", state=FOREGROUND=9) rc=" + rc);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "[RC-05] watchdog foreground ack failed", t);
        }
    }

    static void ackOhBackgroundFromWatchdog(long ohTokenAddr) {
        if (ohTokenAddr == 0L) return;
        if (adapter.core.OhTokenRegistry.isLaunchFailed(ohTokenAddr)) return;
        if (isOhTargetForeground(ohTokenAddr)) return;
        if (!tryClaimOhBgAck(ohTokenAddr)) return;
        try {
            int rc = nativeAbilityTransitionDone(ohTokenAddr, OH_STATE_BACKGROUND);
            AdapterLog.i(TAG, "[r5h] watchdog OH AbilityTransitionDone(token=0x"
                    + Long.toHexString(ohTokenAddr) + ", state=BACKGROUND=10) rc=" + rc);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "[r5h] watchdog background ack failed", t);
        }
    }

    // G2.14ah reportOnCreateDone(...) REMOVED 2026-05-09 (R-fix root cause).
    // See AppSchedulerBridge.nativeOnScheduleLaunchAbility for full rationale.
    // Short version: it crashed main thread (SIGSEGV at 0x86c in sptr ctor),
    // and the reverse-notify it tried to provide was unnecessary — OH AMS drives
    // INACTIVE itself, and FOREGROUND is reverse-notified via activityResumed →
    // reportOhLifecycle below.

    // W9 (2026-05-18): INACTIVE heartbeat hook from Application.ActivityLifecycleCallbacks.onActivityStarted.
    // AOSP fires NO IPC between onCreate/onStart and onResume — investigation confirmed (see
    // doc §1.5 + §4.1.4 W9). Adapter therefore registers onActivityStarted via
    // Application.registerActivityLifecycleCallbacks (called once from
    // AppSchedulerBridge.ensureBindApplication after handleBindApplication returns) and forwards
    // AbilityTransitionDone(token, INACTIVE=1) to OH AMS at that point — semantic match for
    // OH "INACTIVE = onCreate completed, before onForeground" per §2.1.
    // Package-visible static wrapper so LifecycleAdapter (same package) can invoke it.
    static void reportInactiveHeartbeatForToken(IBinder token) {
        if (token == null) {
            AdapterLog.w(TAG, "W9 reportInactiveHeartbeatForToken: null token");
            return;
        }
        if (AdapterTaskManager.getInstance().isInProcess(token)) {
            // In-process task (Android_Task_InProcess_design 5.5): OH sees the
            // task root only, and TaskLifecycleDriver reports the task's state.
            if (AdapterTaskManager.DIAG) {
                AdapterLog.d(TAG, "W9 onActivityStarted: in-process task token, no OH INACTIVE");
            }
            return;
        }
        try {
            Long ohAddr = adapter.core.OhTokenRegistry.findOhToken(token);
            if (ohAddr != null && ohAddr != 0L) {
                int rc = nativeAbilityTransitionDone(ohAddr, OH_STATE_INACTIVE);
                AdapterLog.i(TAG, "W9 onActivityStarted: OH AbilityTransitionDone(token=0x"
                        + Long.toHexString(ohAddr) + ", state=INACTIVE=1) rc=" + rc);
            } else {
                AdapterLog.w(TAG, "W9 onActivityStarted: no OH token mapping for " + token);
            }
        } catch (Throwable t) {
            AdapterLog.e(TAG, "W9 onActivityStarted INACTIVE heartbeat failed", t);
        }
    }

    /**
     * Package-visible BACKGROUND acknowledgement for LifecycleAdapter.
     *
     * Same shape as reportInactiveHeartbeatForToken above: LifecycleAdapter runs
     * OH's background callback and needs to answer it, but reportOhLifecycle is
     * an instance method on the AIDL stub.  Called only from the main-looper
     * dispatch, after the Android stop transaction has gone out.
     */
    static void reportBackgroundAckForToken(IBinder token) {
        if (token == null) {
            AdapterLog.w(TAG, "reportBackgroundAckForToken: null token");
            return;
        }
        if (AdapterTaskManager.getInstance().isInProcess(token)) {
            // TaskLifecycleDriver acknowledges BACKGROUND for in-process tasks.
            return;
        }
        try {
            Long ohAddr = adapter.core.OhTokenRegistry.findOhToken(token);
            if (ohAddr == null || ohAddr == 0L) {
                AdapterLog.w(TAG, "reportBackgroundAckForToken: no OH token mapping for " + token);
                return;
            }
            if (isOhTargetForeground(ohAddr)) {
                AdapterLog.i(TAG, "reportBackgroundAckForToken: skipped stale BACKGROUND while target=FOREGROUND token=0x"
                        + Long.toHexString(ohAddr));
                return;
            }
            if (!tryClaimOhBgAck(ohAddr)) {
                AdapterLog.i(TAG, "reportBackgroundAckForToken: BACKGROUND already acked for token=0x"
                        + Long.toHexString(ohAddr));
                return;
            }
            int rc = nativeAbilityTransitionDone(ohAddr, OH_STATE_BACKGROUND);
            AdapterLog.i(TAG, "OH background callback ack: AbilityTransitionDone(token=0x"
                    + Long.toHexString(ohAddr) + ", state=BACKGROUND=10) rc=" + rc);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "reportBackgroundAckForToken failed", t);
        }
    }

    /**
     * Package-visible OH acknowledgement for TaskLifecycleDriver: the task's
     * state reported for its root ability token (Android_Task_InProcess_design
     * 5.5).  {@code ohState} uses the AbilityState values above.
     */
    static int ohTransitionDoneForTask(long rootOhTokenAddr, int ohState) {
        if (rootOhTokenAddr == 0L) return -1;
        try {
            if (ohState == OH_STATE_FOREGROUND) {
                clearOhBgAck(rootOhTokenAddr);
                if (!tryClaimOhFgAck(rootOhTokenAddr)) {
                    AdapterLog.i(TAG, "ohTransitionDoneForTask: FOREGROUND already acked for token=0x"
                            + Long.toHexString(rootOhTokenAddr));
                    return 0;
                }
            } else if (ohState == OH_STATE_BACKGROUND) {
                clearOhFgAck(rootOhTokenAddr);
                if (!tryClaimOhBgAck(rootOhTokenAddr)) {
                    AdapterLog.i(TAG, "ohTransitionDoneForTask: BACKGROUND already acked for token=0x"
                            + Long.toHexString(rootOhTokenAddr));
                    return 0;
                }
            } else if (ohState == OH_STATE_INITIAL) {
                clearOhFgAck(rootOhTokenAddr);
                clearOhBgAck(rootOhTokenAddr);
            }
            return nativeAbilityTransitionDone(rootOhTokenAddr, ohState);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "ohTransitionDoneForTask(state=" + ohState + ") failed", t);
            return -1;
        }
    }

    /** Package/window-visible OH TerminateAbility of a task root (TaskLifecycleDriver / headless fallback). */
    public static int terminateForTaskWithResult(long rootOhTokenAddr, int resultCode, Intent data) {
        if (rootOhTokenAddr == 0L) return -1;
        if (data == null) return terminateForTask(rootOhTokenAddr, resultCode);
        try {
            return terminateAbilityWithResult(rootOhTokenAddr, resultCode, data);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "terminateForTaskWithResult failed", t);
            return -1;
        }
    }

    static int terminateForTask(long rootOhTokenAddr, int resultCode) {
        if (rootOhTokenAddr == 0L) return -1;
        try {
            return nativeTerminateAbilityByTokenAddr(rootOhTokenAddr, resultCode);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "terminateForTask failed", t);
            return -1;
        }
    }

    /**
     * Android task id of {@code token} (IActivityClientController /
     * IActivityManager.getTaskForActivity, AOSP ActivityRecord
     * .getTaskForActivityLocked): the task's id; with onlyRoot, only the
     * task's root (its lowest non-finishing Activity) gets it.  Tokens in no
     * adapter task keep the previous answer, -1.
     */
    static int taskIdForActivity(IBinder token, boolean onlyRoot) {
        TaskRecord task = AdapterTaskManager.getInstance().taskOf(token);
        if (task == null) return -1;
        if (onlyRoot) {
            TaskActivityRecord root = null;
            for (TaskActivityRecord r : task.snapshot()) {
                if (r.isLive()) {
                    root = r;
                    break;
                }
            }
            if (root == null || root.token != token) return -1;
        }
        return task.resolveTaskId();
    }

    private void reportOhLifecycle(IBinder token, int ohState, String tag) {
        // Direct BCP call into the token registry.  The registry is BCP-resident
        // (adapter.core.OhTokenRegistry) precisely so this path needs neither
        // reflection nor a delegating shim: earlier attempts to reach it as
        // adapter.activity.AppSchedulerBridge$OhTokenRegistry failed because
        // system_server-style threads here carry a BCP-only context ClassLoader.
        try {
            Long ohAddr = adapter.core.OhTokenRegistry.findOhToken(token);
            if (ohAddr != null && ohAddr != 0L) {
                if (ohState == OH_STATE_FOREGROUND) {
                    if (!tryClaimOhFgAck(ohAddr)) {
                        AdapterLog.i(TAG, tag + ": OH FOREGROUND already acked for token=0x"
                                + Long.toHexString(ohAddr));
                        return;
                    }
                } else if (ohState == OH_STATE_BACKGROUND || ohState == OH_STATE_INITIAL) {
                    clearOhFgAck(ohAddr);
                }
                int rc = nativeAbilityTransitionDone(ohAddr, ohState);
                AdapterLog.i(TAG, tag + ": OH AbilityTransitionDone(token=0x"
                        + Long.toHexString(ohAddr) + ", state=" + ohState + ") rc=" + rc);
            } else {
                AdapterLog.w(TAG, tag + ": no OH token mapping for " + token);
            }
        } catch (Throwable t) {
            AdapterLog.e(TAG, tag + " reverse callback failed", t);
        }
    }

    @Override
    public void activityIdle(IBinder token, Configuration config, boolean stopProfiling) { /* no-op */ }

    // ====================================================================
    // Bug B first-frame gate (G2.14bk, 2026-05-13)
    // See doc/Ability_Lifecycle_Manangent_design.html Ch4 for design.
    //
    // AOSP `activityResumed` fires when Activity.onResume() returns, which
    // means "can accept input (rendering still async)".  OH AbilityState.
    // FOREGROUND semantically means "first frame composed".  Reporting FG at
    // the AOSP signal is semantically too early — OH AMS prematurely advances
    // to "rendered" state and the starting-window cancel chain
    // (IsStartingWindow + GetAbilityState + GetScheduler) misbehaves, leaving
    // leashWindow + startingWindow residual on the desktop after press-home
    // (the "Bug B" white-frame leak; see project_bugb_leashwindow_leak_deferred
    // memory).
    //
    // Fix: defer the OH_STATE_FOREGROUND report until the first hwui frame
    // actually draws.  Hook ViewTreeObserver.OnDrawListener on the Activity's
    // DecorView; on first onDraw → report FOREGROUND + remove listener.
    // Fallback 800ms timeout (< 1s OH AMS LIFECYCLE_HALF_TIMEOUT) ensures we
    // don't get stuck if the first frame never draws (e.g., empty Activity,
    // RenderThread death).
    // ====================================================================

    /** Guards the first-frame FG decision; the flag itself lives on the session record. */
    private static final Object sFgReportLock = new Object();

    /**
     * L2 of focus_key_dispatch_design_v2 6.1: reclaim OH input focus when this
     * Activity reaches the foreground.
     *
     * AOSP recomputes focus on every resume (ATMS.setFocusedApp); OH assigns it
     * on window Add/Remove only, and since the 2026-06-01 window-model rework a
     * window survives background/foreground without a show transition -- so
     * popping a second Activity reveals this window with focus left elsewhere.
     * OH routes KeyEvents to the focused window only, which is why back went
     * dead after a back-stack pop (measured 2026-08-10: "Focus window: 2",
     * one of five back presses reached this process).
     *
     * Only ever called on the FOREGROUND path (R1/R5: background and stopped
     * transitions must not touch focus).  The remaining guards live in the
     * native side, which knows the window state.
     */
    private static void reclaimOhFocus(IBinder token, String why) {
        try {
            Long ohAddr = adapter.core.OhTokenRegistry.findOhToken(token);
            if (ohAddr == null || ohAddr.longValue() == 0) {
                // R2: mapping absent -> rather not focus at all than focus the
                // wrong window.
                AdapterLog.w(TAG, "reclaimOhFocus(" + why + "): no OH token for activity, skipped");
                return;
            }
            adapter.window.WindowSessionAdapter.requestFocusForOhToken(ohAddr.longValue());
        } catch (Throwable t) {
            // Focus is an enhancement over the already-reported lifecycle state;
            // it must never take the resume path down with it.
            AdapterLog.w(TAG, "reclaimOhFocus(" + why + ") failed", t);
        }
    }

    // ====================================================================
    // Foreground switches of this process, for in-process services that port
    // AOSP uid-state rules (ShortcutService.handleOnUidStateChanged records
    // mUidLastForegroundElapsedTime when the uid enters a foreground process
    // state).  AMS keeps the process TOP while an Activity of it is not
    // stopped (paused but visible included), so the switch is "no Activity
    // resumed-and-not-stopped -> one", noted from activityResumed and ended by
    // activityStopped / activityDestroyed (a pause does not end it).  The time
    // before the first resume (launch, onCreate, onStart) is foreground too;
    // ShortcutLogic.isUidForeground sees it from the Activity records.
    // ====================================================================

    private static final java.util.Set<IBinder> sResumedTokens = new java.util.HashSet<>();
    private static volatile long sLastForegroundElapsed;

    private static void noteResumed(IBinder token) {
        synchronized (sResumedTokens) {
            if (sResumedTokens.isEmpty()) {
                sLastForegroundElapsed = android.os.SystemClock.elapsedRealtime();
            }
            sResumedTokens.add(token);
        }
    }

    private static void noteNotResumed(IBinder token) {
        synchronized (sResumedTokens) {
            sResumedTokens.remove(token);
        }
    }

    /** elapsedRealtime of the last switch of this process to "an Activity resumed"; 0 when never. */
    public static long lastForegroundElapsedRealtime() {
        return sLastForegroundElapsed;
    }

    /** True while {@code token} has reported activityResumed and has not yet stopped/destroyed. */
    static boolean isResumedToken(IBinder token) {
        if (token == null) return false;
        synchronized (sResumedTokens) {
            return sResumedTokens.contains(token);
        }
    }

    private static android.app.Activity findActivityForToken(IBinder token) {
        if (token == null) return null;
        try {
            android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
            return at != null ? at.getActivity(token) : null;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "findActivityForToken failed: " + t);
            return null;
        }
    }

    private static void maybeHandoffSplashScreen(IBinder token, boolean handleSplashScreenExit) {
        if (!handleSplashScreenExit || token == null) return;
        android.app.Activity activity = findActivityForToken(token);
        if (SplashScreenHandoffLogic.shouldHandoff(token, activity, handleSplashScreenExit)) {
            try {
                SplashScreenHandoff.onResumed(token, activity);
            } catch (Throwable t) {
                AdapterLog.e(TAG, "activityResumed: splash screen hand-off failed", t);
            }
        }
    }

    @Override
    public void activityResumed(IBinder token, boolean handleSplashScreenExit) {
        // Android Activity.onResume done → defer OH AbilityState.FOREGROUND
        // report until first hwui frame draws (Bug B fix).
        if (token == null) {
            AdapterLog.w(TAG, "activityResumed: null token");
            return;
        }
        noteResumed(token);
        // Port of upstream aa61dc4: when the activity registered a SplashScreen
        // OnExitAnimationListener (API 31+ androidx core-splashscreen / ZipoApps
        // PremiumHelper 5.x), hand over a SplashScreenView after its first frame.
        // Invoked before TaskLifecycleDriver / re-resume early returns so both root
        // cold-start activities and in-process driver-managed activities receive it
        // (SplashScreenHandoff deduplicates once per token via WeakHashMap).
        maybeHandoffSplashScreen(token, handleSplashScreenExit);
        // V12: a launched Activity resumed -> the source task held for its
        // OH BACKGROUND may now be stopped (AOSP stops after the resume).
        TaskLifecycleDriver.getInstance().onAnyActivityResumed(token);
        if (AdapterTaskManager.getInstance().isInProcess(token)) {
            // In-process task: the driver sequences the stack and owns the
            // OH acknowledgement (first frame of the top), see 5.5.
            TaskLifecycleDriver.getInstance().onActivityResumed(token);
            return;
        }

        // Re-resume scenario (token already saw first frame in a prior cycle):
        // OH AMS is already past first-launch state machine; reporting FG
        // immediately is safe + needed to satisfy LIFECYCLE_HALF_TIMEOUT.
        synchronized (sFgReportLock) {
            if (adapter.core.OhTokenRegistry.isFgReported(token)) {
                reportOhLifecycle(token, OH_STATE_FOREGROUND, "activityResumed (re-resume)");
                reclaimOhFocus(token, "re-resume");
                return;
            }
        }

        final IBinder fToken = token;
        final boolean[] fReported = new boolean[]{ false };
        final Runnable reporter = new Runnable() {
            @Override public void run() {
                synchronized (sFgReportLock) {
                    if (fReported[0]) return;  // already fired (other path)
                    fReported[0] = true;
                    adapter.core.OhTokenRegistry.setFgReported(fToken);
                }
                // A task the driver took over after this gate was armed (root resumed before the
                // takeover) owes the same cold-start answer from the driver: exactly one is sent.
                if (!TaskLifecycleDriver.firstFrameMaySend(fToken)) {
                    AdapterLog.i(TAG, "activityResumed (first-frame): FOREGROUND already answered by the task driver");
                    return;
                }
                reportOhLifecycle(fToken, OH_STATE_FOREGROUND, "activityResumed (first-frame)");
                reclaimOhFocus(fToken, "first-frame");
            }
        };

        // Try to attach OnDrawListener on the Activity's DecorView.  Need to
        // reach Activity from token via ActivityThread.mActivities reflection.
        boolean listenerAttached = false;
        try {
            android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
            if (at != null) {
                java.lang.reflect.Field activitiesField =
                        android.app.ActivityThread.class.getDeclaredField("mActivities");
                activitiesField.setAccessible(true);
                Object activities = activitiesField.get(at);  // ArrayMap<IBinder, ActivityClientRecord>
                java.lang.reflect.Method getMethod =
                        activities.getClass().getMethod("get", Object.class);
                Object record = getMethod.invoke(activities, token);
                if (record != null) {
                    java.lang.reflect.Field activityField =
                            record.getClass().getDeclaredField("activity");
                    activityField.setAccessible(true);
                    final android.app.Activity activity =
                            (android.app.Activity) activityField.get(record);
                    if (activity != null && activity.getWindow() != null) {
                        final android.view.View decor = activity.getWindow().getDecorView();
                        if (decor != null) {
                            final android.view.ViewTreeObserver.OnDrawListener[] dl =
                                    new android.view.ViewTreeObserver.OnDrawListener[1];
                            dl[0] = new android.view.ViewTreeObserver.OnDrawListener() {
                                @Override public void onDraw() {
                                    // OnDrawListener forbids self-removal inside onDraw();
                                    // post to main looper to detach.
                                    decor.post(new Runnable() {
                                        @Override public void run() {
                                            try {
                                                decor.getViewTreeObserver().removeOnDrawListener(dl[0]);
                                            } catch (Throwable ignored) { /* listener may already be gone */ }
                                        }
                                    });
                                    reporter.run();
                                }
                            };
                            // ViewTreeObserver mutators must be called on UI thread.
                            decor.post(new Runnable() {
                                @Override public void run() {
                                    try {
                                        decor.getViewTreeObserver().addOnDrawListener(dl[0]);
                                    } catch (Throwable t) {
                                        AdapterLog.e(TAG, "activityResumed: addOnDrawListener failed", t);
                                    }
                                }
                            });
                            listenerAttached = true;
                            AdapterLog.i(TAG, "activityResumed: OnDrawListener attached, FG deferred to first frame (token=" + token + ")");
                        }
                    }
                }
            }
        } catch (Throwable t) {
            AdapterLog.e(TAG, "activityResumed: OnDrawListener setup failed, falling back to 800ms timeout", t);
        }

        // Fallback timeout — fire reporter if first frame doesn't arrive in 800ms.
        // 800ms < OH AMS LIFECYCLE_HALF_TIMEOUT (1s) — keeps us safe from kill.
        new android.os.Handler(android.os.Looper.getMainLooper())
                .postDelayed(reporter, 800);

        if (!listenerAttached) {
            AdapterLog.w(TAG, "activityResumed: no OnDrawListener attached, relying on 800ms timeout for FG report");
        }
    }

    @Override
    public void activityRefreshed(IBinder token) { /* no-op */ }

    @Override
    public void activityTopResumedStateLost(IBinder token) { /* no-op */ }

    @Override
    public void activityPaused(IBinder token) {
        if (AdapterTaskManager.getInstance().isInProcess(token)) {
            // In-process pause (start / finish sequencing), never reported to OH.
            TaskLifecycleDriver.getInstance().onActivityPaused(token);
            return;
        }
        // Android Activity.onPause done → OH AbilityState.INACTIVE (active→inactive transition).
        reportOhLifecycle(token, OH_STATE_INACTIVE, "activityPaused");
    }

    @Override
    public void activityStopped(IBinder token, Bundle state, PersistableBundle persistentState,
            HandoffActivityData handoffActivityData, CharSequence description) {
        noteNotResumed(token);
        // handoffActivityData (AOSP 17): cross-device handoff payload.  OH has no
        // handoff counterpart, so it is not forwarded (registered gap).
        if (AdapterTaskManager.getInstance().isInProcess(token)) {
            // In-process stop; the task's BACKGROUND ack is the driver's.
            TaskLifecycleDriver.getInstance().onActivityStopped(token);
            return;
        }
        // Android Activity.onStop done → OH AbilityState.BACKGROUND.
        reportOhLifecycle(token, OH_STATE_BACKGROUND, "activityStopped");
    }

    @Override
    public void activityDestroyed(IBinder token) {
        noteNotResumed(token);
        // Android Activity.onDestroy done → OH AbilityState.INITIAL.
        //
        // 2026-07-21: this used to be a no-op on the assumption that
        // "finishActivity already drove OH TerminateAbility".  That conflates two
        // different messages.  TerminateAbility is the *request* (app asks OH to
        // tear the ability down); OH then moves the record to TERMINATING and asks
        // the app to destroy, and waits for the *completion ack* —
        // AbilityTransactionDone(token, ABILITY_STATE_INITIAL=0).  That ack is what
        // reaches MissionListManager::DispatchState -> DispatchTerminate, which
        // cancels the "terminate_<id>" timeout task and runs CompleteTerminate
        // (mission_list_manager.cpp:1458 / :2185 / :2196).
        //
        // Without it OH never learns the destroy finished and falls through to
        // DelayCompleteTerminate -> "terminate timeout!" (measured: OH completed
        // teardown ~13s after the adapter had finished, leaving the old mission
        // hanging next to any newly launched one).
        //
        // Sibling reporters already do the equivalent: activityPaused -> INACTIVE,
        // activityStopped -> BACKGROUND.  This one was the missing link.
        if (AdapterTaskManager.getInstance().isInProcess(token)) {
            // In-process destroy: the stack drops the record; INITIAL is
            // acknowledged for the root only once the whole task is gone.
            TaskLifecycleDriver.getInstance().onActivityDestroyed(token);
            sRequestedOrientation.remove(token);
            return;
        }
        reportOhLifecycle(token, OH_STATE_INITIAL, "activityDestroyed");
        if (token != null) sRequestedOrientation.remove(token);
    }

    @Override
    public void activityLocalRelaunch(IBinder token) { /* no-op */ }

    @Override
    public void activityRelaunched(IBinder token) { /* no-op */ }

    @Override
    public void reportSizeConfigurations(IBinder token, SizeConfigurationBuckets sizeConfigurations) {
        // The activity's resource size buckets: AOSP ActivityRecord filters
        // size changes through them before deciding a relaunch
        // (Runtime_Configuration_Change_design.html 4.8).
        ConfigurationChangeDispatcher.setSizeConfigurations(token, sizeConfigurations);
    }

    // ====================================================================
    // Task / activity control — return safe defaults.  [STUB]
    // ====================================================================

    /**
     * AOSP ActivityClientController.moveActivityTaskToBack (design 5.10.2):
     * the token's task (only when the token is its root, unless nonRoot) is
     * moved to the back.  On SceneBoard that is the task session's
     * ISession::RequestSessionBack(moveToBackground=true), the path the task
     * root back already uses (5.6): the session goes to the background, the
     * process and the stack stay.
     */
    @Override
    public boolean moveActivityTaskToBack(IBinder token, boolean nonRoot) {
        AdapterTaskManager tasks = AdapterTaskManager.getInstance();
        TaskRecord task = tasks.taskOf(token);
        if (task == null) {
            AdapterLog.i(TAG, "moveActivityTaskToBack: " + token + " is in no task -> false");
            return false;
        }
        if (!nonRoot) {
            TaskActivityRecord root = task.liveBottom();
            if (root == null || root.token != token) {
                AdapterLog.i(TAG, "moveActivityTaskToBack(nonRoot=false): not the root of task "
                        + task.resolveTaskId() + " -> false");
                return false;
            }
        }
        if (task.sessionId <= 0) {
            AdapterLog.partial(TAG, "moveActivityTaskToBack: task " + task.resolveTaskId()
                    + " has no connected OH session yet -> false");
            return false;
        }
        int rc = adapter.window.WindowSessionAdapter.requestSessionBack(task.sessionId, true);
        AdapterLog.i(TAG, "moveActivityTaskToBack: task " + task.resolveTaskId()
                + " -> ISession::RequestSessionBack(moveToBackground=true) rc=" + rc);
        return rc != Integer.MIN_VALUE;
    }

    @Override
    public boolean shouldUpRecreateTask(IBinder token, String destAffinity) { return false; }

    @Override
    public boolean navigateUpTo(IBinder token, Intent target, String resolvedType,
            int resultCode, Intent resultData) { return false; }

    @Override
    public boolean releaseActivityInstance(IBinder token) { return false; }

    /**
     * B.48 (2026-04-30 §1.2.4.3 P2 reverse): App finish() reverse callback.
     * Look up OH IRemoteObject token addr from OhTokenRegistry (set at SLA time),
     * then call OH AbilityMS::TerminateAbility via JNI bridge.
     * Returns true (App side expects success) regardless of OH result — OH-side
     * failure should not unwind App's onDestroy chain.
     */
    private static native int nativeTerminateAbilityByTokenAddr(long ohTokenAddr, int resultCode);
    private static native int nativeTerminateAbilityWithResult(long ohTokenAddr, int resultCode,
            String action, String uri, String type, String extrasJson, boolean hasData);

    private static int terminateAbilityWithResult(long ohTokenAddr, int resultCode, Intent data) {
        CrossProcessResultBridge.PackedResult packed =
                CrossProcessResultBridge.packResultIntent(data);
        return nativeTerminateAbilityWithResult(ohTokenAddr, resultCode,
                packed.action, packed.uri, packed.type, packed.extrasJson, packed.hasData);
    }

    // 2026-06-01 (back-key blocker fix, option B): drive OH AbilityMS::MinimizeAbility
    // for a task-root back press (back to home, keep process alive). See onBackPressed.
    // Retained for reference; onBackPressed now uses nativeBackPressedByTokenAddr.
    private static native int nativeMinimizeAbilityByTokenAddr(long ohTokenAddr);

    // 2026-06-01 (back-key fix, native-semantic): route Android back to OH
    // TerminateAbility (androidBack marker); OH decides root=minimize / non-root=pop.
    private static native int nativeBackPressedByTokenAddr(long ohTokenAddr);

    // Home-screen bundles whose launches make a task "launched from home"
    // (AOSP ActivityClientController.onBackPressed moves such a task back).
    private static final java.util.Set<String> HOME_CALLER_PACKAGES =
            new java.util.HashSet<>(java.util.Arrays.asList(
                    "com.ohos.sceneboard", "com.ohos.launcher"));
    // Diagnostics switch (engineering rule 2): logs the root launch caller and
    // the moveToBackground decision at W level on every task-root back.
    static boolean DIAG_BACK = true;

    @Override
    public boolean finishActivity(IBinder token, int code, Intent data, int finishTask) {
        // startActivities back stack (StartActivities_BackStack_design.html 4.4):
        // finishing the whole task drops the lower intents; finishing just this
        // activity reveals the next lower one first (started with this token as
        // caller), then the terminate below proceeds as before.
        if (finishTask == android.app.Activity.FINISH_TASK_WITH_ROOT_ACTIVITY
                || finishTask == android.app.Activity.FINISH_TASK_WITH_ACTIVITY) {
            PendingBackStackRegistry.getInstance().clearFor(token);
        } else {
            revealBackStack(token);
        }
        CrossProcessResultBridge.stashFinishResult(token, data);
        AdapterTaskManager tasks = AdapterTaskManager.getInstance();
        TaskRecord task = tasks.taskOf(token);
        if (task != null && !task.inProcess && task.originalRootToken == token) {
            synchronized (task) {
                // Exclude a deferred root from reuse before another start can push into the task.
                if (!task.inProcess && PendingOhLaunchGate.defer(token, () -> closeOhActivity(token, code), () -> {
                    task.finishWasDeferred = true;
                    task.requestFinishIfLast(tasks.recordOf(token));
                })) return true;
            }
        }
        if (task != null && task.inProcess) {
            // In-process task (Android_Task_InProcess_design 5.6): finish is
            // local unless it is the task's last Activity (the driver then
            // terminates the root ability through OH).
            TaskActivityRecord rec = tasks.recordOf(token);
            if (rec == null) {
                AdapterLog.w(TAG, "finishActivity: in-process token without record " + token);
                return true;
            }
            if (finishTask != android.app.Activity.DONT_FINISH_TASK_WITH_ACTIVITY) {
                AdapterLog.partial(TAG, "T3 finishTask=" + finishTask
                        + " finishes this Activity only (task-wide finish is T3)");
            }
            // The result (code, data) goes to the record's resultTo (5.7).
            TaskLifecycleDriver.getInstance().finish(task, rec, code, data);
            return true;
        }
        closeOhActivity(token, code);
        return true;
    }

    private boolean closeOhActivity(IBinder token, int code) {
        try {
            // 2026-05-26 Layer 2 dedup (mission_group_design.html §15): the App is
            // finishing this Activity locally, so the reverse ScheduleCleanAbility OH
            // sends back must NOT redispatch a second DestroyActivityItem (hazard B).
            adapter.core.OhTokenRegistry.markDestroying(token);
            // G2.14f — direct BCP call (see reportOhLifecycle for rationale).
            Long ohAddr = adapter.core.OhTokenRegistry.findOhToken(token);
            // A task that never went in-process holds just its OH root: end it
            // the way an OH UIAbility terminateSelf does under SceneBoard
            // (ISession::TerminateSession) so SceneBoard runs its exit
            // transition; a direct AMS TerminateAbility leaves SceneBoard
            // mid-transition (blurred wallpaper, nothing focused).
            Intent resultData = CrossProcessResultBridge.takeFinishResult(token);
            AdapterTaskManager tasks = AdapterTaskManager.getInstance();
            TaskRecord ownTask = tasks.taskOf(token);
            if (ownTask != null && ownTask.sessionId > 0 && ohAddr != null
                    && ohAddr == ownTask.rootOhToken) {
                int src = resultData != null
                        ? adapter.window.WindowSessionAdapter.terminateSessionWithResult(
                                ownTask.sessionId, code, resultData)
                        : adapter.window.WindowSessionAdapter.terminateSession(
                                ownTask.sessionId, code);
                if (src == 0) {
                    if (!ownTask.inProcess && ownTask.originalRootToken == token) {
                        synchronized (ownTask) {
                            ownTask.requestFinishIfLast(tasks.recordOf(token));
                            ownTask.terminateRequested = true;
                        }
                    }
                    AdapterLog.i(TAG, "finishActivity: task root -> ISession::TerminateSession(session "
                            + ownTask.sessionId + ", code=" + code + ") rc=0");
                    return true;
                }
                AdapterLog.partial(TAG, "finishActivity: ISession::TerminateSession(session "
                        + ownTask.sessionId + ") unavailable rc=" + src);
                if (!PendingOhLaunchGate.canSendAmsFallback(token, ohAddr)) return true;
            } else if (ohAddr != null && ohAddr != 0L) {
                // RC-47: Root Activity finished in onCreate() before adding any Android window
                // (e.g. Theme.NoDisplay trampoline). Connect & terminate the allocated SceneBoard
                // session so SceneBoard dismisses the placeholder and returns focus to the caller.
                String pkg = android.app.ActivityThread.currentPackageName();
                String abName = null;
                android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
                if (at != null) {
                    android.app.Activity act = at.getActivity(token);
                    if (act != null && act.getComponentName() != null) {
                        abName = act.getComponentName().getClassName();
                    }
                }
                int hrc = resultData != null
                        ? adapter.window.WindowSessionAdapter.terminateUnconnectedSessionWithResult(
                                ohAddr, pkg, abName, code, resultData)
                        : adapter.window.WindowSessionAdapter.terminateUnconnectedSession(
                                ohAddr, pkg, abName, code);
                if (hrc == 0) {
                    if (ownTask != null && !ownTask.inProcess && ownTask.originalRootToken == token) {
                        synchronized (ownTask) {
                            ownTask.requestFinishIfLast(tasks.recordOf(token));
                            ownTask.terminateRequested = true;
                        }
                    }
                    AdapterLog.i(TAG, "finishActivity: RC-47 headless root -> terminateUnconnectedSession(0x"
                            + Long.toHexString(ohAddr) + ", code=" + code + ") rc=0");
                    return true;
                }
            }
            if (ohAddr != null && ohAddr != 0L) {
                int rc = resultData != null
                        ? terminateAbilityWithResult(ohAddr, code, resultData)
                        : nativeTerminateAbilityByTokenAddr(ohAddr, code);
                if (rc == 0 && ownTask != null && !ownTask.inProcess && ownTask.originalRootToken == token) {
                    synchronized (ownTask) {
                        ownTask.requestFinishIfLast(tasks.recordOf(token));
                        ownTask.terminateRequested = true;
                    }
                }
                AdapterLog.i(TAG, "finishActivity: OH TerminateAbility(token=0x"
                        + Long.toHexString(ohAddr) + ", code=" + code + ") rc=" + rc);
                return rc == 0;
            } else {
                AdapterLog.w(TAG, "finishActivity: no OH token mapping for "
                        + token + " — finish-only Android-side");
            }
        } catch (Throwable t) {
            AdapterLog.e(TAG, "finishActivity reverse callback failed", t);
        }
        return false;
    }

    /** StartActivities_BackStack_design.html 4.4: reveal the next lower intent, if any. */
    private static void revealBackStack(IBinder token) {
        PendingBackStackRegistry reg = PendingBackStackRegistry.getInstance();
        PendingBackStackRegistry.Stack s = reg.takeFor(token);
        if (s != null) reg.revealNext(token, s);
    }

    /**
     * Activity.finishAffinity() (upstream commit 8f32498): finish this activity and any
     * contiguous activities below it in its task sharing the same taskAffinity (lower ones
     * first, stopping at the first activity with a different affinity).
     */
    @Override
    public boolean finishActivityAffinity(IBinder token) {
        if (token == null) return false;
        // The whole affinity group ends: no lower intent is revealed (4.4).
        PendingBackStackRegistry.getInstance().clearFor(token);
        AdapterTaskManager tasks = AdapterTaskManager.getInstance();
        TaskRecord task = tasks != null ? tasks.taskOf(token) : null;
        if (task != null) {
            java.util.List<TaskActivityRecord> snap = task.snapshot();
            java.util.List<IBinder> liveTokens = new java.util.ArrayList<>(snap.size());
            final java.util.Map<IBinder, String> affinities = new java.util.HashMap<>();
            for (TaskActivityRecord r : snap) {
                if (!r.isLive() || r.token == null) continue;
                liveTokens.add(r.token);
                String aff = (r.info != null && r.info.taskAffinity != null)
                        ? r.info.taskAffinity : resolveTaskAffinity(r.token);
                affinities.put(r.token, aff);
            }
            java.util.List<IBinder> targets = ActivityAffinityLogic.selectAffinityTargets(
                    liveTokens, token, affinities::get);
            boolean finishedSelf = false;
            for (IBinder target : targets) {
                boolean ok = finishActivity(target, android.app.Activity.RESULT_CANCELED, null,
                        0 /* Activity.DONT_FINISH_TASK_WITH_ACTIVITY */);
                if (target == token) finishedSelf = ok;
            }
            AdapterLog.i(TAG, "finishActivityAffinity: finished " + targets.size()
                    + " activity(s) in task (selfOk=" + finishedSelf + ")");
            return finishedSelf;
        }
        return finishActivity(token, android.app.Activity.RESULT_CANCELED, null,
                0 /* Activity.DONT_FINISH_TASK_WITH_ACTIVITY */);
    }

    private static String resolveTaskAffinity(IBinder token) {
        try {
            android.app.Activity activity = findActivityForToken(token);
            if (activity == null) return null;
            java.lang.reflect.Field f = android.app.Activity.class.getDeclaredField("mActivityInfo");
            f.setAccessible(true);
            android.content.pm.ActivityInfo info = (android.content.pm.ActivityInfo) f.get(activity);
            return info != null ? info.taskAffinity : null;
        } catch (Throwable t) {
            AdapterLog.d(TAG, "resolveTaskAffinity: " + t);
            return null;
        }
    }

    /**
     * AOSP ActivityClientController.finishSubActivity -> ActivityRecord
     * .finishSubActivity: every Activity of the task started for a result by
     * {@code token} with the same resultWho / requestCode is finished
     * (RESULT_CANCELED, which reaches {@code token} as its result).  In-process
     * tasks only; other tokens keep the previous no-op (their sub-activities
     * live in separate OH abilities).
     */
    @Override
    public void finishSubActivity(IBinder token, String resultWho, int requestCode) {
        AdapterTaskManager tasks = AdapterTaskManager.getInstance();
        TaskRecord task = tasks.inProcessTaskOf(token);
        TaskActivityRecord self = tasks.recordOf(token);
        if (task == null || self == null) {
            if (AdapterTaskManager.DIAG) {
                AdapterLog.d(TAG, "finishSubActivity: " + token + " not in an in-process task (no-op)");
            }
            return;
        }
        java.util.List<TaskActivityRecord> s = task.snapshot();
        int n = 0;
        for (int i = s.size() - 1; i >= 0; i--) {
            TaskActivityRecord r = s.get(i);
            if (!r.isLive() || r.resultTo != self || r.requestCode != requestCode) continue;
            boolean whoMatches = (r.resultWho == null) ? resultWho == null
                    : r.resultWho.equals(resultWho);
            if (!whoMatches) continue;
            TaskLifecycleDriver.getInstance().finish(task, r, android.app.Activity.RESULT_CANCELED, null);
            n++;
        }
        AdapterLog.i(TAG, "finishSubActivity(" + self.shortName() + ", who=" + resultWho
                + ", requestCode=" + requestCode + "): " + n + " record(s) finished");
    }

    @Override
    public void setForceSendResultForMediaProjection(IBinder token) { /* no-op */ }

    // ====================================================================
    // Activity state queries.  [STUB]
    // ====================================================================

    /** AOSP: the token is its task's top Activity; tokens in no adapter task keep true. */
    @Override
    public boolean isTopOfTask(IBinder token) {
        return AdapterTaskManager.getInstance().isTaskTop(token);
    }

    @Override
    public boolean willActivityBeVisible(IBinder token) { return true; }

    @Override
    public int getDisplayId(IBinder activityToken) { return 0; }   // OH default display

    @Override
    public int getTaskForActivity(IBinder token, boolean onlyRoot) {
        return taskIdForActivity(token, onlyRoot);
    }

    @Override
    public Configuration getTaskConfiguration(IBinder activityToken) { return null; }

    /** AOSP: the Activity directly below in the same task, or null. */
    @Override
    public IBinder getActivityTokenBelow(IBinder token) {
        AdapterTaskManager tasks = AdapterTaskManager.getInstance();
        TaskRecord task = tasks.taskOf(token);
        TaskActivityRecord rec = tasks.recordOf(token);
        if (task == null || rec == null) return null;
        TaskActivityRecord below = task.below(rec);
        return below == null ? null : below.token;
    }

    /**
     * AOSP ActivityClientController.getCallingActivity: the component of the
     * record's resultTo (only set when it was started for a result).  Tokens
     * outside adapter tasks keep the previous answer, null.
     */
    @Override
    public ComponentName getCallingActivity(IBinder token) {
        TaskActivityRecord caller = callingRecordOf(token);
        return caller == null ? null : caller.component();
    }

    /**
     * AOSP ActivityClientController.getCallingPackage: the package of the
     * record's resultTo (getCallingRecord(token).info.packageName); same rule
     * and fallback as getCallingActivity.
     */
    @Override
    public String getCallingPackage(IBinder token) {
        TaskActivityRecord caller = callingRecordOf(token);
        if (caller == null) return null;
        if (caller.info != null && caller.info.packageName != null) return caller.info.packageName;
        TaskActivityRecord self = AdapterTaskManager.getInstance().recordOf(token);
        return self == null ? null : self.callingPackage;
    }

    /** ActivityClientController.getCallingRecord: resultTo of a record started for result. */
    private static TaskActivityRecord callingRecordOf(IBinder token) {
        TaskActivityRecord r = AdapterTaskManager.getInstance().recordOf(token);
        if (r == null || r.requestCode < 0) return null;
        return r.resultTo;
    }

    @Override
    public int getLaunchedFromUid(IBinder token) { return 0; }

    @Override
    public String getLaunchedFromPackage(IBinder token) { return null; }

    // ----- AOSP 17 initial-caller queries (Activity.getInitialCaller) -----
    // Mirrors server ActivityClientController.getUid/getPackage with
    // isActivityCallerCall=true: the answer is given only when callerToken is
    // the Activity's initialCallerInfoAccessToken (isValidCaller) AND
    // canGetLaunchedFromLocked passes.  Under ACCESS_SHARED_IDENTITY (no
    // @EnabledSince, so on for every app) that means: caller uid == the
    // querying uid, OR the launcher opted in to share its identity, OR a direct
    // start-for-result.  OH conveys neither the share-identity opt-in nor the
    // result relationship, so only the same-uid case can be granted; anything
    // else returns INVALID_UID / null, exactly what AOSP returns when the
    // identity is not shared.  The caller uid/package come from the launch Want
    // (ActivitySessionRecord.callerUid / callerPackage).
    private static final long ACCESS_SHARED_IDENTITY = 259743961L;
    private static final int INVALID_UID = -1;

    private static adapter.core.ActivitySessionRecord callerVisibleRecord(
            IBinder activityToken, IBinder callerToken) {
        adapter.core.ActivitySessionRecord r = adapter.core.OhTokenRegistry.findRecord(activityToken);
        if (r == null || callerToken == null || callerToken != r.initialCallerInfoAccessToken) {
            return null;
        }
        if (!android.app.compat.CompatChanges.isChangeEnabled(ACCESS_SHARED_IDENTITY)) {
            return null;
        }
        if (r.callerUid < 0 || r.callerUid != android.os.Binder.getCallingUid()) {
            return null;
        }
        return r;
    }

    @Override
    public int getActivityCallerUid(IBinder activityToken, IBinder callerToken) {
        adapter.core.ActivitySessionRecord r = callerVisibleRecord(activityToken, callerToken);
        return r == null ? INVALID_UID : r.callerUid;
    }

    @Override
    public String getActivityCallerPackage(IBinder activityToken, IBinder callerToken) {
        adapter.core.ActivitySessionRecord r = callerVisibleRecord(activityToken, callerToken);
        return r == null ? null : r.callerPackage;
    }

    // ====================================================================
    // Orientation.  [BRIDGED]
    // ====================================================================

    /** Sentinel for "no runtime request recorded for this token". */
    public static final int ORIENTATION_NOT_REQUESTED = Integer.MIN_VALUE;

    // AOSP keeps the requested orientation on the ActivityRecord (WMS side);
    // here the activity token is the key.  WindowSessionAdapter reads it when
    // the main window is created (createSession) and when a runtime request
    // arrives for a window that already exists.  Entries are dropped in
    // activityDestroyed.
    private static final ConcurrentHashMap<IBinder, Integer> sRequestedOrientation =
            new ConcurrentHashMap<>();

    /** Last orientation requested at runtime for {@code token}, or ORIENTATION_NOT_REQUESTED. */
    public static int requestedOrientationFor(IBinder token) {
        if (token == null) return ORIENTATION_NOT_REQUESTED;
        Integer v = sRequestedOrientation.get(token);
        return v == null ? ORIENTATION_NOT_REQUESTED : v;
    }

    /**
     * Activity.setRequestedOrientation -> ActivityClient -> here.  AOSP:
     * ActivityClientController.setRequestedOrientation -> ActivityRecord
     * .setRequestedOrientation -> display rotation.  OH: the main window's
     * WindowProperty.requestedOrientation + UpdateProperty(ACTION_UPDATE_
     * ORIENTATION) -> WMS SetOrientationFromWindow (window_controller.cpp).
     */
    @Override
    public void setRequestedOrientation(IBinder token, int requestedOrientation) {
        if (token == null) return;
        sRequestedOrientation.put(token, requestedOrientation);
        AdapterLog.bridged(TAG, "setRequestedOrientation token=" + token
                + " orientation=" + requestedOrientation
                + " -> OH UpdateProperty(ACTION_UPDATE_ORIENTATION)");
        adapter.window.WindowSessionAdapter.applyRequestedOrientation(token, requestedOrientation);
    }

    /**
     * AOSP ActivityRecord.getRequestedOrientation: the runtime request if any,
     * else the manifest screenOrientation.
     */
    @Override
    public int getRequestedOrientation(IBinder token) {
        int v = requestedOrientationFor(token);
        if (v != ORIENTATION_NOT_REQUESTED) return v;
        return adapter.window.WindowSessionAdapter.resolveActivityOrientation(token);
    }

    // ====================================================================
    // Translucency / immersive.  [STUB]
    // ====================================================================

    /**
     * AOSP ActivityClientController.convertFromTranslucent ->
     * ActivityRecord.setOccludesParent(true); returns whether it changed.
     * The records below are re-evaluated (hidden + stopped) by the in-process
     * task driver (T4a, Android_Task_InProcess_design 5.11).
     */
    @Override
    public boolean convertFromTranslucent(IBinder token) {
        return convertTranslucency(token, true);
    }

    /**
     * AOSP ActivityClientController.convertToTranslucent ->
     * ActivityRecord.setOccludesParent(false); returns whether it changed.
     * The record below becomes visible (started + paused) and the client's
     * onTranslucentConversionComplete follows its first frame.  The
     * returningOptions handed to the Activity below (scene transitions) have
     * no consumer here: task-internal transitions are T4 (design 5.11).
     */
    @Override
    public boolean convertToTranslucent(IBinder token, Bundle options) {
        return convertTranslucency(token, false);
    }

    private static boolean convertTranslucency(IBinder token, boolean occludes) {
        if (AdapterTaskManager.getInstance().recordOf(token) == null) {
            // AOSP isInRootTaskLocked(token) == null -> false.
            AdapterLog.partial(TAG, (occludes ? "convertFromTranslucent" : "convertToTranslucent")
                    + ": no task record for " + token + " -> false");
            return false;
        }
        boolean changed = TaskLifecycleDriver.getInstance().setOccludes(token, occludes);
        AdapterLog.i(TAG, (occludes ? "convertFromTranslucent" : "convertToTranslucent")
                + " -> changed=" + changed);
        return changed;
    }

    @Override
    public boolean isImmersive(IBinder token) { return false; }

    @Override
    public void setImmersive(IBinder token, boolean immersive) { /* no-op */ }

    // ====================================================================
    // Picture-in-picture / multiwindow.  [STUB]
    // ====================================================================

    @Override
    public boolean enterPictureInPictureMode(IBinder token, PictureInPictureParams params) { return false; }

    @Override
    public void setPictureInPictureParams(IBinder token, PictureInPictureParams params) { /* no-op */ }

    @Override
    public void setShouldDockBigOverlays(IBinder token, boolean shouldDockBigOverlays) { /* no-op */ }

    @Override
    public void toggleFreeformWindowingMode(IBinder token) { /* no-op */ }

    @Override
    public void requestMultiwindowFullscreen(IBinder token, int request, IRemoteCallback callback) { /* no-op */ }

    // ====================================================================
    // Lock task / assist / voice interaction.  [STUB]
    // ====================================================================

    @Override
    public void startLockTaskModeByToken(IBinder token) { /* no-op */ }

    @Override
    public void stopLockTaskModeByToken(IBinder token) { /* no-op */ }

    @Override
    public void showLockTaskEscapeMessage(IBinder token) { /* no-op */ }

    @Override
    public void setTaskDescription(IBinder token, ActivityManager.TaskDescription values) { /* no-op */ }

    /** AOSP 17 oneway twin of setTaskDescription; same handling. */
    @Override
    public void setTaskDescriptionOneWay(IBinder token, ActivityManager.TaskDescription values) {
        setTaskDescription(token, values);
    }

    // ----- AOSP 17 additions (explicit per method, Ability_Lifecycle design 7.4.4) -----

    /**
     * [BRIDGED] setHandoffEnabled - stored on the session record exactly as
     * ActivityRecord.setHandoffEnabled does (disabling clears the params).  The
     * cross-device handoff itself never happens: OH has no task-continuity
     * counterpart (registered gap).
     */
    @Override
    public void setHandoffEnabled(IBinder token, boolean handoffEnabled,
            android.app.HandoffActivityParams handoffActivityParams) {
        adapter.core.ActivitySessionRecord r = adapter.core.OhTokenRegistry.findRecord(token);
        if (r == null) {
            AdapterLog.w(TAG, "setHandoffEnabled: no session for token " + token);
            return;
        }
        r.handoffEnabled = handoffEnabled;
        r.handoffActivityParams = handoffEnabled ? handoffActivityParams : null;
        AdapterLog.i(TAG, "setHandoffEnabled(" + handoffEnabled
                + ") stored; cross-device handoff not bridged");
    }

    /** [BRIDGED] getHandoffActivityParams - the params stored by setHandoffEnabled. */
    @Override
    public android.app.HandoffActivityParams getHandoffActivityParams(IBinder token) {
        adapter.core.ActivitySessionRecord r = adapter.core.OhTokenRegistry.findRecord(token);
        return r == null ? null : r.handoffActivityParams;
    }

    /**
     * [DEFERRED] checkActivityCallerContentUriPermission - the adapter has no URI
     * grant model, so it cannot confirm that the initial caller holds a grant
     * for the URI; it answers PERMISSION_DENIED (never grants access it cannot
     * verify).  Registered gap.
     */
    @Override
    public int checkActivityCallerContentUriPermission(IBinder activityToken,
            IBinder callerToken, android.net.Uri uri, int modeFlags, int userId) {
        AdapterLog.deferred(TAG, "checkActivityCallerContentUriPermission - no URI grant model"
                + " -> PERMISSION_DENIED for " + uri);
        return android.content.pm.PackageManager.PERMISSION_DENIED;
    }

    /**
     * setActivityRecordInputSinkEnabled - AOSP enforces INTERNAL_SYSTEM_WINDOW
     * (signature), which an app never holds; the same SecurityException is
     * raised here.
     */
    @Override
    public void setActivityRecordInputSinkEnabled(IBinder activityToken, boolean enabled) {
        throw AdapterLog.systemOnly(TAG, "setActivityRecordInputSinkEnabled");  // AOSP requires android.permission.INTERNAL_SYSTEM_WINDOW

    }

    @Override
    public boolean showAssistFromActivity(IBinder token, Bundle args) { return false; }

    @Override
    public boolean isRootVoiceInteraction(IBinder token) { return false; }

    @Override
    public void startLocalVoiceInteraction(IBinder token, Bundle options) { /* no-op */ }

    @Override
    public void stopLocalVoiceInteraction(IBinder token) { /* no-op */ }

    // ====================================================================
    // Show-when-locked / turn-screen-on / draw flags.  [STUB]
    // ====================================================================

    @Override
    public void setShowWhenLocked(IBinder token, boolean showWhenLocked) { /* no-op */ }

    @Override
    public void setInheritShowWhenLocked(IBinder token, boolean setInheritShownWhenLocked) { /* no-op */ }

    @Override
    public void setTurnScreenOn(IBinder token, boolean turnScreenOn) { /* no-op */ }

    @Override
    public void setAllowCrossUidActivitySwitchFromBelow(IBinder token, boolean allowed) { /* no-op */ }

    @Override
    public void reportActivityFullyDrawn(IBinder token, boolean restoredFromBundle) { /* no-op */ }

    // ====================================================================
    // Activity transitions.  [STUB]
    // ====================================================================

    @Override
    public void overrideActivityTransition(IBinder token, boolean open, int enterAnim,
            int exitAnim, int backgroundColor) { /* no-op */ }

    @Override
    public void clearOverrideActivityTransition(IBinder token, boolean open) { /* no-op */ }

    @Override
    public void overridePendingTransition(IBinder token, String packageName,
            int enterAnim, int exitAnim, int backgroundColor) { /* no-op */ }

    @Override
    public int setVrMode(IBinder token, boolean enabled, ComponentName packageName) { return 0; }

    @Override
    public void setRecentsScreenshotEnabled(IBinder token, boolean enabled) { /* no-op */ }

    @Override
    public void invalidateHomeTaskSnapshot(IBinder homeToken) { /* no-op */ }

    // ====================================================================
    // Keyguard / remote animations.  [STUB]
    // ====================================================================

    @Override
    public void dismissKeyguard(IBinder token, IKeyguardDismissCallback callback,
            CharSequence message) { /* no-op */ }

    @Override
    public void registerRemoteAnimations(IBinder token, RemoteAnimationDefinition definition) { /* no-op */ }

    @Override
    public void unregisterRemoteAnimations(IBinder token) { /* no-op */ }

    // ====================================================================
    // Misc.  [STUB]
    // ====================================================================

    @Override
    public void onBackPressed(IBinder activityToken, IRequestFinishCallback callback) {
        // 2026-06-01 (back-key fix, native-semantic redesign).
        //
        // AOSP Activity.onBackPressed() does NOT finish locally — it calls
        // ActivityClient.onBackPressed(token, RequestFinishCallback), an IPC to
        // ATMS.  The adapter replaces ATMS, so this entry — previously a no-op —
        // silently swallowed every back press ("back does nothing").
        //
        // OH-native truth (verified): back == TerminateAbility (Ability::
        // OnBackPressed -> TerminateAbility), while recents/multitask minimize ==
        // MinimizeAbility (WMS MinimizeApp -> AMS MinimizeAbility).  They are two
        // independent OH methods, so routing back to TerminateAbility keeps it
        // naturally separate from recents (no pid/caller guessing).
        //
        // We make ONE call (nativeBackPressedByTokenAddr -> OH TerminateAbility
        // with an "androidBack" marker Want).  OH MissionListManager decides the
        // root/non-root behavior — it owns the mission stack:
        //   - non-root (multi-Activity stack)  -> pop the top Activity (reveal below)
        //   - root      (single Activity)      -> minimize keep-alive (moveTaskToBack)
        // The 'callback' (IRequestFinishCallback) is unused: OH performs the
        // navigation directly; we do not ask the App to finish itself.
        TaskRecord inTask = AdapterTaskManager.getInstance().inProcessTaskOf(activityToken);
        if (inTask != null && inTask.liveCount() > 1) {
            // AOSP ActivityClientController.onBackPressed: a non-root Activity's
            // default back is to finish it -- requestCallbackFinish; the app's
            // finish() then reaches finishActivity -> in-process pop (5.6).
            try {
                if (callback != null) {
                    callback.requestFinish();
                    AdapterLog.i(TAG, "onBackPressed: in-process task "
                            + inTask.resolveTaskId() + " -> requestFinish (local pop)");
                } else {
                    AdapterLog.w(TAG, "onBackPressed: no IRequestFinishCallback for " + activityToken);
                }
            } catch (Throwable t) {
                AdapterLog.e(TAG, "onBackPressed: requestFinish failed", t);
            }
            return;
        }
        // Last Activity of its task (in-process or not): AOSP
        // ActivityClientController.onBackPressed moves a task launched from the
        // home screen to the back instead of finishing its root.  The OH-native
        // main-window back is ISession::RequestSessionBack (WindowSceneSessionImpl
        // ::PerformBack); SceneBoard performs it.  The former TerminateAbility +
        // androidBack marker relied on the retired legacy mission_list patch: on
        // SceneBoard it only backgrounded the ability while the window stayed up
        // (device 2026-11-11, CloseUIAbility -> BackgroundLifecycle, no removal).
        // A pending startActivities back stack keeps the reveal + terminate path.
        TaskRecord anyTask = AdapterTaskManager.getInstance().taskOf(activityToken);
        PendingBackStackRegistry.Stack pendingLower =
                PendingBackStackRegistry.getInstance().takeFor(activityToken);
        if (pendingLower != null) {
            // The top of a startActivities set that was not folded in-process is
            // logically a non-root Activity: AOSP finishes it (RESULT_CANCELED)
            // and the next lower one shows.  Reveal the lower intent first, then
            // end the top the way an OH UIAbility terminateSelf does under
            // SceneBoard (ISession::TerminateSession, as finishActivity does);
            // TerminateAbility + androidBack only backgrounds it on SceneBoard
            // and leaves its window up (R-ADP-018).
            PendingBackStackRegistry.getInstance().revealNext(activityToken, pendingLower);
            Long topOh = adapter.core.OhTokenRegistry.findOhToken(activityToken);
            if (anyTask != null && anyTask.sessionId > 0 && topOh != null
                    && topOh == anyTask.rootOhToken) {
                int src = adapter.window.WindowSessionAdapter.terminateSession(
                        anyTask.sessionId, android.app.Activity.RESULT_CANCELED);
                if (src == 0) {
                    AdapterLog.i(TAG, "onBackPressed: back-stack top of task "
                            + anyTask.resolveTaskId() + " -> ISession::TerminateSession(session "
                            + anyTask.sessionId + ", RESULT_CANCELED) rc=0");
                    return;
                }
                AdapterLog.partial(TAG, "onBackPressed: back-stack top ISession::TerminateSession"
                        + "(session " + anyTask.sessionId + ") unavailable rc=" + src
                        + " -> AMS TerminateAbility");
            } else {
                AdapterLog.partial(TAG, "onBackPressed: back-stack top has no own OH session"
                        + " (task=" + (anyTask != null ? anyTask.sessionId : -1)
                        + ") -> AMS TerminateAbility");
            }
        } else if (anyTask != null && anyTask.sessionId > 0) {
            // AOSP moves the task back only when its root was launched from
            // the home screen.  On OH the home screen is SceneBoard's desktop
            // (com.ohos.sceneboard; com.ohos.launcher on non-SceneBoard
            // products); the launch Want's ohos.aafwk.param.callerBundleName
            // (stored on the root's session record at launch) names the caller.
            // The launch Intent cannot be used: OH launch Wants do not carry
            // Android's MAIN + LAUNCHER (device 2026-11-11: that check gave
            // needMoveToBackground=false and SceneBoard destroyed the session).
            adapter.core.ActivitySessionRecord rootRec =
                    adapter.core.OhTokenRegistry.findRecord(anyTask.originalRootToken);
            String launchCaller = rootRec != null ? rootRec.callerPackage : null;
            int launchCallerUid = rootRec != null ? rootRec.callerUid : -1;
            boolean fromHome;
            if (launchCaller == null || launchCaller.isEmpty()) {
                // No caller params in the launch Want = a SceneBoard-initiated
                // start (desktop / recents): AMS StartUIAbilityBySCB does not
                // call UpdateCallerInfo, so the root was launched from home.
                fromHome = true;
                AdapterLog.i(TAG, "onBackPressed: task " + anyTask.resolveTaskId()
                        + " root launch Want has no caller (SceneBoard-initiated start)"
                        + " -> launched from home");
            } else {
                fromHome = HOME_CALLER_PACKAGES.contains(launchCaller);
            }
            if (DIAG_BACK) {
                // W level: the adapter's I-level Java logs are not always visible.
                AdapterLog.w(TAG, "onBackPressed diag: task " + anyTask.resolveTaskId()
                        + " root launch caller=" + launchCaller + " uid=" + launchCallerUid
                        + " -> moveToBackground=" + fromHome);
            }
            int ret = adapter.window.WindowSessionAdapter.requestSessionBack(
                    anyTask.sessionId, fromHome);
            AdapterLog.i(TAG, "onBackPressed: last Activity of task " + anyTask.resolveTaskId()
                    + " -> ISession::RequestSessionBack(moveToBackground=" + fromHome
                    + ") ret=" + ret);
            if (ret != Integer.MIN_VALUE) {
                return;
            }
            AdapterLog.w(TAG, "onBackPressed: RequestSessionBack unavailable, falling back to "
                    + "TerminateAbility");
        }
        try {
            Long ohAddr;
            if (inTask != null) {
                // Last Activity of an in-process task: OH back on the task root.
                ohAddr = inTask.rootOhToken != 0L ? Long.valueOf(inTask.rootOhToken) : null;
            } else {
                ohAddr = adapter.core.OhTokenRegistry.findOhToken(activityToken);
            }
            if (ohAddr == null || ohAddr == 0L) {
                AdapterLog.w(TAG, "onBackPressed: no OH token mapping for " + activityToken
                        + " — cannot drive OH back navigation");
                return;
            }
            // startActivities back stack (4.4): a pending lower intent is started
            // first, so the back press ends on it instead of relying on what OH /
            // SceneBoard reveals after the terminate.
            revealBackStack(activityToken);
            int rc = nativeBackPressedByTokenAddr(ohAddr);
            AdapterLog.i(TAG, "onBackPressed: → OH TerminateAbility(androidBack, token=0x"
                    + Long.toHexString(ohAddr) + ") rc=" + rc
                    + " [OH decides root=minimize / non-root=pop]");

        } catch (Throwable t) {
            AdapterLog.e(TAG, "onBackPressed reverse callback failed", t);
        }
    }

    @Override
    public void splashScreenAttached(IBinder token) { /* no-op */ }


    @Override
    public void enableTaskLocaleOverride(IBinder token) { /* no-op */ }

    @Override
    public boolean isRequestedToLaunchInTaskFragment(IBinder activityToken,
            IBinder taskFragmentToken) { return false; }
}
