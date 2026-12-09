/*
 * OhTokenRegistry.java
 *
 * BCP-resident registry that bridges Android adapter-side IBinder tokens to
 * OH AbilityRecord token raw pointers (uint64 / long).
 *
 * Spec: doc/window_manager_ipc_adapter_design.html §3.1.4.6 / §3.1.5.6.1 / §3.1.5.6.3 / §3.1.5.6.4
 *
 * Lives in adapter.core (BCP / oh-adapter-framework.jar) so both
 * adapter.activity.AppSchedulerBridge (populates) and
 * adapter.window.WindowSessionAdapter (reads on addToDisplay) can reference it.
 *
 * All per-Activity state lives in ActivitySessionRecord; this class holds only
 * the two indices that reach a record, plus the two process-wide values that
 * are not per-Activity:
 *   sByOhToken      OH token raw addr -> record  (primary key; OH callbacks arrive with this)
 *   sByAndroidToken Android IBinder   -> record  (AOSP code passes this around)
 *   sForeground     the session that received the most recent OH FOREGROUND
 *   sSeqGen         monotonic launch-order generator
 *
 * ABI NOTE: removeByOhToken(long) is called from native by name —
 * app_scheduler_adapter.cpp::TokenDeathRecipient::OnRemoteDied does
 * FindClass("adapter/core/OhTokenRegistry") + GetStaticMethodID("removeByOhToken","(J)V").
 * Renaming the class, the package, that method or its signature silently
 * disables death cleanup (FindClass failure is only logged).
 */
package adapter.core;

import android.os.Binder;
import android.os.IBinder;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.Consumer;

public final class OhTokenRegistry {

    private static final ConcurrentHashMap<Long, ActivitySessionRecord> sByOhToken =
            new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<IBinder, ActivitySessionRecord> sByAndroidToken =
            new ConcurrentHashMap<>();

    /** Process-wide: session of the most recent OH FOREGROUND callback. */
    private static volatile ActivitySessionRecord sForeground;

    /**
     * Foreground history, newest last (bounded).  Needed because OH keeps the
     * activity UNDER a translucent / half-screen top in FOREGROUND
     * (mission_list_manager.cpp patch: "is translucent, keeping ... foreground")
     * and therefore never re-issues FOREGROUND for it when the top finishes.
     * Without this, removeByOhToken() left sForeground null after a
     * half-screen page closed, and the next resultTo-less startActivity hit
     * OH's anti-dominate-screen gate ("caller invalid") -- Toutiao search page
     * camera button, 2026-09-22.
     */
    private static final int FOREGROUND_HISTORY_MAX = 8;
    private static final ArrayList<ActivitySessionRecord> sForegroundHistory = new ArrayList<>();

    /** Process-wide: launch-order generator; 0 is reserved for "not assigned". */
    private static final AtomicLong sSeqGen = new AtomicLong(0);

    /**
     * Called with the Android token of every record dropped by removeByOhToken
     * (Android_Task_InProcess_design 5.1: the task table drops the task of a
     * root that never went in-process).  adapter.core must not depend on
     * adapter.activity, hence a plain hook.  Null = nobody listening.
     */
    private static volatile Consumer<IBinder> sRemovalListener;

    /**
     * OH tokens of failed launches already cleaned (T112): a lifecycle callback
     * arriving after the clean must not mint a new record for one -- getOrCreate
     * hands it a detached record instead, so its work never runs.  Safe as a
     * key: the native side keeps every token's sptr (g_tokenMap), so its
     * address is never reused; one entry per failed launch.
     */
    private static final Set<Long> sCleanedFailedLaunches = ConcurrentHashMap.newKeySet();
    private static final Object sCreateLock = new Object();

    private OhTokenRegistry() {}

    /**
     * Activity token implementing {@link IBinder} without extending
     * {@link Binder}. AOSP {@code ActivityThread.scheduleRelaunchActivityIfPossible}
     * short-circuits with {@code if (r.token instanceof Binder) return;} assuming
     * real Activity tokens arrive as {@code BinderProxy}; using a non-Binder
     * {@link IBinder} lets {@link android.app.Activity#recreate()} execute
     * {@code handleRelaunchActivityLocally} normally (RC-08a).
     */
    private static final class ActivityToken implements IBinder {
        private static final String DESCRIPTOR = "adapter.core.ActivityToken";
        @Override public String getInterfaceDescriptor() { return DESCRIPTOR; }
        @Override public boolean pingBinder() { return true; }
        @Override public boolean isBinderAlive() { return true; }
        @Override public android.os.IInterface queryLocalInterface(String descriptor) { return null; }
        @Override public void dump(java.io.FileDescriptor fd, String[] args) {}
        @Override public void dumpAsync(java.io.FileDescriptor fd, String[] args) {}
        @Override public boolean transact(int code, android.os.Parcel data,
                android.os.Parcel reply, int flags) { return false; }
        @Override public void linkToDeath(DeathRecipient recipient, int flags) {}
        @Override public boolean unlinkToDeath(DeathRecipient recipient, int flags) { return true; }
        @Override public void shellCommand(java.io.FileDescriptor in, java.io.FileDescriptor out,
                java.io.FileDescriptor err, String[] args, android.os.ShellCallback shellCallback,
                android.os.ResultReceiver resultReceiver) {}
    }

    // ==================== record lookup / creation ====================

    /**
     * Get-or-create the record for an OH token.  Callers must not pass 0:
     * a 0 token identifies no OH ability, so it gets no primary-key entry.
     */
    private static ActivitySessionRecord getOrCreate(long ohTokenAddr) {
        ActivitySessionRecord existing = sByOhToken.get(ohTokenAddr);
        if (existing != null) {
            return existing;
        }
        // Creation and a failed launch's tombstone + unlink (removeByOhToken)
        // are serialized: a caller that passed an earlier tombstone check
        // cannot publish a replacement for a cleaned failed launch (T112).
        synchronized (sCreateLock) {
            if (sCleanedFailedLaunches.contains(ohTokenAddr)) {
                ActivitySessionRecord detached = new ActivitySessionRecord(ohTokenAddr, new ActivityToken(), -1);
                detached.removed = true;     // never published; work queued on it never runs
                return detached;
            }
            ActivitySessionRecord created = sByOhToken.computeIfAbsent(ohTokenAddr,
                    k -> new ActivitySessionRecord(k.longValue(), new ActivityToken(), -1));
            // Publish the secondary index for whichever record actually won the race.
            sByAndroidToken.put(created.androidToken, created);
            return created;
        }
    }

    /**
     * Get-or-create an Android-side IBinder for the given OH AbilityRecord token.
     * Called from AppSchedulerBridge.nativeOnScheduleLaunchAbility (B.47 path).
     *
     * The record may already exist without an abilityRecordId if a FOREGROUND
     * transaction raced ahead of the launch and created it via
     * runAfterLaunchComplete; in that case the id is filled in here and the
     * already-minted Binder is reused, so the token stays stable.
     */
    public static IBinder acquireAndroidToken(int abilityRecordId, long ohTokenAddr) {
        if (ohTokenAddr != 0L) {
            ActivitySessionRecord existing = sByOhToken.get(ohTokenAddr);
            if (existing != null) {
                return existing.androidToken;
            }
            ActivitySessionRecord r = getOrCreate(ohTokenAddr);
            r.abilityRecordId = abilityRecordId;
            return r.androidToken;
        }
        // No OH token: mint a session reachable by Android token only.
        // findOhToken() must keep returning null for it.
        ActivitySessionRecord r = new ActivitySessionRecord(0L, new ActivityToken(), abilityRecordId);
        sByAndroidToken.put(r.androidToken, r);
        return r.androidToken;
    }

    public static IBinder findByOhToken(long ohTokenAddr) {
        ActivitySessionRecord r = sByOhToken.get(ohTokenAddr);
        return r == null ? null : r.androidToken;
    }

    /**
     * OH token to act for an Activity token in its task: the Activity's own OH
     * token, else the OH token of its task root (an Activity started in-process
     * has no OH token of its own; Android_Task_InProcess_design 5.1).  Used
     * where an OH caller identity is needed (StartAbility callerToken).  Null
     * when neither exists.  findOhToken stays strict.
     */
    public static Long findTaskOhToken(IBinder androidBinder) {
        if (androidBinder == null) {
            return null;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        if (r == null) {
            return null;
        }
        long t = r.ohToken != 0L ? r.ohToken : r.taskRootOhToken;
        return t == 0L ? null : Long.valueOf(t);
    }

    /** §3.1.5.6.1 — used by WindowSessionAdapter.addToDisplay to thread OH token to SCB. */
    public static Long findOhToken(IBinder androidBinder) {
        if (androidBinder == null) {
            return null;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        // A record with no OH token must read as "no mapping", not as 0.
        if (r == null || r.ohToken == 0L) {
            return null;
        }
        return Long.valueOf(r.ohToken);
    }

    /**
     * The session record for an Android Activity token, or null.  Used where a
     * caller needs several per-Activity values at once (AOSP 17 launch identity
     * tokens and initial caller, see ActivitySessionRecord) instead of one
     * accessor per field.
     */
    public static ActivitySessionRecord findRecord(IBinder androidBinder) {
        return androidBinder == null ? null : sByAndroidToken.get(androidBinder);
    }

    /**
     * Record the initial caller identity OH supplied with the launch Want.
     * Ignored for an unknown token.
     */
    public static void setLaunchCaller(IBinder androidBinder, int callerUid, String callerPackage) {
        ActivitySessionRecord r = findRecord(androidBinder);
        if (r != null) {
            r.callerUid = callerUid;
            r.callerPackage = callerPackage;
        }
    }

    // ==================== destroy dedup (Layer 2, hazard B) ====================

    /**
     * Mark an Activity token whose destroy is already in flight, so the forward
     * finishActivity path (ActivityClientControllerAdapter) and the reverse
     * ScheduleCleanAbility path (AppSchedulerBridge) never dispatch two
     * DestroyActivityItems for the same Activity.
     */
    public static void markDestroying(IBinder androidBinder) {
        if (androidBinder == null) {
            return;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        if (r != null) {
            r.destroying = true;
        }
    }

    /** true if this Activity token is already being destroyed. */
    public static boolean isDestroying(IBinder androidBinder) {
        if (androidBinder == null) {
            return false;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        return r != null && r.destroying;
    }

    // ==================== first-frame FOREGROUND report ====================

    /**
     * Whether OH AbilityState.FOREGROUND was already reported for this session.
     * The check-and-set discipline lives in the caller
     * (ActivityClientControllerAdapter), which holds its own lock across the
     * decision; the registry only owns the storage.
     */
    public static boolean isFgReported(IBinder androidBinder) {
        if (androidBinder == null) {
            return false;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        return r != null && r.fgReported;
    }

    public static void setFgReported(IBinder androidBinder) {
        if (androidBinder == null) {
            return;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        if (r != null) {
            r.fgReported = true;
        }
    }

    // ==================== launch order / foreground session ====================

    /**
     * Assign this session's launch-order number if it does not have one yet.
     * Lazy by design — see ActivitySessionRecord.launchSeq.
     */
    public static void ensureLaunchSeq(IBinder androidBinder) {
        if (androidBinder == null) {
            return;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        if (r == null) {
            return;
        }
        synchronized (r) {
            if (r.launchSeq == 0L) {
                r.launchSeq = sSeqGen.incrementAndGet();
            }
        }
    }

    /** Launch-order number, or 0 when this session has none (or is unknown). */
    public static long getLaunchSeq(IBinder androidBinder) {
        if (androidBinder == null) {
            return 0L;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        return r == null ? 0L : r.launchSeq;
    }

    /** Record the session that just went foreground (OH FOREGROUND callback). */
    public static void setForeground(IBinder androidBinder) {
        ActivitySessionRecord r = (androidBinder == null) ? null : sByAndroidToken.get(androidBinder);
        sForeground = r;
        if (r != null) {
            synchronized (sForegroundHistory) {
                sForegroundHistory.remove(r);
                sForegroundHistory.add(r);
                while (sForegroundHistory.size() > FOREGROUND_HISTORY_MAX) {
                    sForegroundHistory.remove(0);
                }
            }
        }
    }

    /** Android token of the current foreground session, or null. */
    public static IBinder getForegroundToken() {
        ActivitySessionRecord r = sForeground;
        return r == null ? null : r.androidToken;
    }

    // ==================== SCB main session id (§3.1.5.6.3) ====================

    /**
     * Record the OH SCB-auto-created main SceneSession persistentId (when SCB
     * binds an existing main session to our SessionStageAdapter).  Triggers the
     * addToDisplay reuse path instead of CreateAndConnect.
     */
    public static void setMainSessionId(long ohTokenAddr, int persistentId) {
        if (persistentId <= 0) {
            return;
        }
        ActivitySessionRecord r = sByOhToken.get(ohTokenAddr);
        if (r != null) {
            r.mainSessionId = persistentId;
        }
    }

    /**
     * RC-56: Store or clear (persistentId <= 0) a preserved main SceneSession id
     * keyed by the Activity's Android token, so ActivityRelaunchItem
     * (preserveWindow=false) reuses the live OH session instead of calling
     * ConnectInner on an already-connected session (wsErr=1005).
     */
    public static void setMainSessionId(IBinder androidBinder, int persistentId) {
        if (androidBinder == null) {
            return;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        if (r != null) {
            r.mainSessionId = persistentId > 0 ? persistentId : -1;
        }
    }

    public static int getMainSessionId(IBinder androidBinder) {
        if (androidBinder == null) {
            return -1;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        return r == null ? -1 : r.mainSessionId;
    }

    // ==================== death cleanup (§3.1.5.6.4) ====================

    /**
     * DeathRecipient cleanup hook called from
     * app_scheduler_adapter.cpp::TokenDeathRecipient::OnRemoteDied via JNI.
     * The single point where a session is dropped.
     *
     * Do not rename or change the signature — see the ABI NOTE at the top.
     */
    public static void removeByOhToken(long ohTokenAddr) {
        ActivitySessionRecord r = sByOhToken.get(ohTokenAddr);
        if (r == null) {
            return;
        }
        // Invalidate under the record's monitor BEFORE unlinking (T112): an
        // answer that already holds the record (answerFailedLaunch) sees
        // removed once it gets the monitor, so nothing stale goes out after.
        // Deferred lifecycle work for the dead token is dropped with it.
        synchronized (r) {
            if (r.removed) {
                return;
            }
            r.removed = true;
            r.pending.clear();
            r.launchDone = false;
        }
        synchronized (sCreateLock) {
            if (r.launchFailed) {
                sCleanedFailedLaunches.add(ohTokenAddr);
            }
            sByOhToken.remove(ohTokenAddr, r);
        }
        sByAndroidToken.remove(r.androidToken);
        // The foreground pointer must not outlive the session it names, but it
        // must not go null while a live session is still on screen either:
        // fall back to the newest still-registered session in the history
        // (the activity under a translucent top, which OH kept in FOREGROUND).
        // Callers of getForegroundToken() still handle null (empty history).
        synchronized (sForegroundHistory) {
            sForegroundHistory.remove(r);
        }
        if (sForeground == r) {
            sForeground = null;
            synchronized (sForegroundHistory) {
                sForegroundHistory.remove(r);
                for (int i = sForegroundHistory.size() - 1; i >= 0; i--) {
                    ActivitySessionRecord prev = sForegroundHistory.get(i);
                    if (sByAndroidToken.get(prev.androidToken) == prev) {
                        sForeground = prev;
                        break;
                    }
                    sForegroundHistory.remove(i);
                }
            }
        }
        Consumer<IBinder> l = sRemovalListener;
        if (l != null) {
            try {
                l.accept(r.androidToken);
            } catch (Throwable t) {
                android.util.Log.w("OH_TokenRegistry", "removal listener failed: " + t);
            }
        }
    }

    /** Install the removeByOhToken hook (AdapterTaskManager). */
    public static void setRemovalListener(Consumer<IBinder> listener) {
        sRemovalListener = listener;
    }

    /**
     * Drop a record that has no OH token (an Activity started in-process,
     * minted with acquireAndroidToken(id, 0)) when its Activity is destroyed.
     * Records with an OH token are dropped only by removeByOhToken; this is a
     * no-op for them.  Mirrors removeByOhToken's foreground-history handling.
     */
    public static void removeByAndroidToken(IBinder androidBinder) {
        if (androidBinder == null) {
            return;
        }
        ActivitySessionRecord r = sByAndroidToken.get(androidBinder);
        if (r == null || r.ohToken != 0L) {
            return;
        }
        if (!sByAndroidToken.remove(androidBinder, r)) {
            return;
        }
        synchronized (sForegroundHistory) {
            sForegroundHistory.remove(r);
        }
        if (sForeground == r) {
            sForeground = null;
            synchronized (sForegroundHistory) {
                for (int i = sForegroundHistory.size() - 1; i >= 0; i--) {
                    ActivitySessionRecord prev = sForegroundHistory.get(i);
                    if (sByAndroidToken.get(prev.androidToken) == prev) {
                        sForeground = prev;
                        break;
                    }
                    sForegroundHistory.remove(i);
                }
            }
        }
        synchronized (r) {
            r.pending.clear();
            r.launchDone = false;
        }
    }

    // ==================== launch / deferred lifecycle work ====================

    /**
     * Run {@code action} once the launch for {@code ohTokenAddr} has completed
     * (token registered + onCreate scheduled).  Runs immediately if the launch
     * already completed; otherwise defers until {@link #markLaunchComplete}.
     *
     * Replaces the old "drop FOREGROUND transaction when token not yet
     * registered" behavior, which lost the FOREGROUND ack and tripped OH AMS
     * LIFECYCLE_TIMEOUT.
     *
     * The flag check and the enqueue are one atomic step: testing launchDone and
     * enqueueing separately leaves a window in which markLaunchComplete flips
     * the flag and drains an empty queue in between, stranding the action
     * forever (markLaunchComplete runs once per launch).  The action itself runs
     * outside the lock — it dispatches a ClientTransaction and may re-enter here.
     */
    public static void runAfterLaunchComplete(long ohTokenAddr, Runnable action) {
        if (action == null) {
            return;
        }
        if (ohTokenAddr == 0L) {
            action.run();
            return;
        }
        ActivitySessionRecord r = getOrCreate(ohTokenAddr);
        synchronized (r) {
            if (!r.launchDone) {
                r.pending.add(action);
                return;
            }
        }
        action.run();
    }

    /**
     * The launch for {@code ohTokenAddr} failed before an Activity existed
     * (T112): records it and releases the deferred lifecycle work, whose
     * FOREGROUND then reports FOREGROUND_FAILED to OH AMS
     * (AbilitySchedulerBridge.onScheduleAbilityTransaction).
     */
    public static void markLaunchFailed(long ohTokenAddr) {
        if (ohTokenAddr == 0L) {
            return;
        }
        complete(getOrCreate(ohTokenAddr), true);
    }

    /**
     * Runs {@code answer} (an OH answer for a failed launch, T112) under the
     * session record's lock, unless the session was removed meanwhile
     * ({@link #removeByOhToken}: ScheduleCleanAbility or token death).  Never
     * creates a record.  False when nothing was sent.
     */
    public static boolean answerFailedLaunch(long ohTokenAddr, Runnable answer) {
        ActivitySessionRecord r = ohTokenAddr == 0L ? null : sByOhToken.get(ohTokenAddr);
        if (r == null) {
            return false;
        }
        synchronized (r) {
            if (!r.launchFailed || r.removed) {
                return false;
            }
            answer.run();
            return true;
        }
    }

    /** True when {@link #markLaunchFailed} ran for this token. */
    public static boolean isLaunchFailed(long ohTokenAddr) {
        ActivitySessionRecord r = ohTokenAddr == 0L ? null : sByOhToken.get(ohTokenAddr);
        return r != null && r.launchFailed;
    }

    /**
     * Called from AppSchedulerBridge.nativeOnScheduleLaunchAbility right after
     * the LaunchActivityItem (onCreate) transaction is scheduled.  Marks the
     * launch complete and flushes any deferred lifecycle work for this token,
     * so a FOREGROUND transaction that raced ahead is dispatched now — AFTER
     * onCreate.
     */
    public static void markLaunchComplete(long ohTokenAddr) {
        if (ohTokenAddr == 0L) {
            return;
        }
        complete(getOrCreate(ohTokenAddr), false);
    }

    // One record for the flag and the drain: a death cleanup in between cannot
    // make a second lookup mint a fresh record for a dead token (T112).
    private static void complete(ActivitySessionRecord r, boolean failed) {
        List<Runnable> drained;
        synchronized (r) {
            if (failed) {
                r.launchFailed = true;
            }
            r.launchDone = true;
            if (r.pending.isEmpty()) {
                return;
            }
            drained = new ArrayList<>(r.pending);
            r.pending.clear();
        }
        for (int i = 0; i < drained.size(); i++) {
            drained.get(i).run();
        }
    }
}
