/*
 * ActivitySessionRecord.java
 *
 * Single per-Activity session entity for the adapter layer.
 *
 * Before this record existed, one Activity's adapter-side state was scattered
 * across nine containers in three files (OhTokenRegistry,
 * ActivityClientControllerAdapter, LifecycleAdapter), each with its own
 * lifetime.  That made "what does the adapter currently believe about this
 * Activity" impossible to answer in one place, and let dead fields survive
 * unnoticed.  All per-Activity state now lives here; OhTokenRegistry keeps only
 * the two indices that reach a record, and one cleanup point drops all of it.
 *
 * Identity: an Activity session has two keys and needs both (neither can be
 * derived from the other):
 *   ohToken       OH IRemoteObject raw address  — the key OH callbacks arrive with
 *   androidToken  adapter-minted Binder         — the key AOSP code passes around
 *
 * Threading: written from the OH binder threads (lifecycle callbacks, JNI death)
 * and from the App main thread.  Independent flags are volatile; the one pair
 * that must stay consistent (launchDone + pending) is guarded by synchronizing
 * on the record itself — see OhTokenRegistry.runAfterLaunchComplete.
 */
package adapter.core;

import android.os.Binder;
import android.os.IBinder;

import java.util.ArrayDeque;
import java.util.Queue;

public final class ActivitySessionRecord {

    /** OH AbilityRecord token raw address.  0 = no OH token bound yet. */
    public final long ohToken;

    /** Adapter-minted Android Activity token. */
    public final IBinder androidToken;

    /*
     * AOSP 17 LaunchActivityItem identity tokens.  The adapter plays the ATMS
     * role, so each is minted exactly like ActivityRecord does (a fresh Binder
     * per Activity, fixed for the Activity's lifetime) and handed to the client
     * in the LaunchActivityItem:
     *   assistToken                   identifies the Activity to assist / voice APIs
     *   shareableActivityToken        token the app may share (e.g. content capture)
     *   initialCallerInfoAccessToken  key for Activity.getInitialCaller();
     *                                 IActivityClientController.getActivityCaller*
     *                                 accept only this token (ActivityCallerState)
     */
    public final IBinder assistToken = new Binder();
    public final IBinder shareableActivityToken = new Binder();
    public final IBinder initialCallerInfoAccessToken = new Binder();

    /**
     * Initial caller identity, taken at launch from the OH Want parameters
     * ohos.aafwk.param.callerUid / ohos.aafwk.param.callerBundleName (set by
     * OH AMS, Want::PARAM_RESV_CALLER_UID / PARAM_RESV_CALLER_BUNDLE_NAME).
     * -1 / null = OH did not supply it.
     */
    public volatile int callerUid = -1;
    public volatile String callerPackage;

    /**
     * AOSP 17 task-continuity (handoff) state, stored as ActivityRecord stores
     * it (IActivityClientController.setHandoffEnabled / getHandoffActivityParams).
     * Params are cleared when handoff is disabled.  Nothing consumes them: OH
     * has no cross-device handoff counterpart (registered gap).
     */
    public volatile boolean handoffEnabled;
    public volatile android.app.HandoffActivityParams handoffActivityParams;

    /**
     * OH AbilityRecord id, for logging.  Not final: a record can be created by
     * runAfterLaunchComplete() before the launch that carries the id arrives
     * (a FOREGROUND transaction can precede ScheduleLaunchAbility), in which
     * case it stays -1 until acquireAndroidToken() fills it in.
     */
    public volatile int abilityRecordId;

    /** AOSP Activity destroy already in flight (dedup between the two teardown paths). */
    public volatile boolean destroying;

    /** Launch completed: token registered and onCreate scheduled. */
    public volatile boolean launchDone;

    /**
     * The launch failed before any Activity existed (T112): the FOREGROUND
     * transaction for this token is answered with FOREGROUND_FAILED instead of
     * being skipped, so OH AMS cleans up at once rather than after its
     * lifecycle timeout.
     */
    public volatile boolean launchFailed;

    /** Removed from the registry (OhTokenRegistry.removeByOhToken); set under this record's lock. */
    public volatile boolean removed;

    /**
     * OH AbilityState.FOREGROUND already reported for this session, so a later
     * resume takes the immediate-report path instead of waiting for a first
     * frame that will not come again.  Read/written under the caller's own lock
     * (ActivityClientControllerAdapter) — the registry only stores it.
     */
    public volatile boolean fgReported;

    /**
     * Monotonic launch order, assigned lazily on the first OH lifecycle callback
     * for this token.  0 = not assigned yet, which the covered-window decision
     * treats as "unknown, do not claim covered".  Deliberately lazy: assigning
     * at record creation would give a sequence number to sessions that never
     * received a callback and could flip that decision from false to true.
     */
    public volatile long launchSeq;

    /** OH SCB main SceneSession persistentId; -1 = none recorded. */
    public volatile int mainSessionId = -1;

    /**
     * OH ability token of the task root this Activity was started into
     * in-process (Android_Task_InProcess_design 5.1).  0 for an OH-launched
     * Activity (it has its own ohToken).  Read by
     * OhTokenRegistry.findTaskOhToken.
     */
    public volatile long taskRootOhToken;

    /**
     * Lifecycle work deferred until the launch completes.  Guarded by
     * synchronized(this) together with launchDone — checking the flag and
     * enqueueing must be one step, or an action enqueued just after the flag
     * flips is never drained (the FOREGROUND ack is then lost, which OH AMS
     * reports as LIFECYCLE_TIMEOUT).  Actions themselves always run OUTSIDE
     * the lock: they dispatch ClientTransactions and can re-enter the registry.
     */
    public final Queue<Runnable> pending = new ArrayDeque<>();

    ActivitySessionRecord(long ohToken, IBinder androidToken, int abilityRecordId) {
        this.ohToken = ohToken;
        this.androidToken = androidToken;
        this.abilityRecordId = abilityRecordId;
    }

    @Override
    public String toString() {
        return "ActivitySessionRecord{ohToken=0x" + Long.toHexString(ohToken)
                + " androidToken=" + androidToken
                + " recordId=" + abilityRecordId
                + " launchDone=" + launchDone
                + " destroying=" + destroying
                + " fgReported=" + fgReported
                + " launchSeq=" + launchSeq
                + " mainSessionId=" + mainSessionId
                + " taskRootOhToken=0x" + Long.toHexString(taskRootOhToken)
                + " callerUid=" + callerUid
                + " callerPackage=" + callerPackage + "}";
    }
}
