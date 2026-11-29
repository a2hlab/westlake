/*
 * OhTokenRegistry.java
 *
 * BCP-resident registry that bridges Android adapter-side IBinder tokens to
 * OH AbilityRecord token raw pointers (uint64 / long).
 *
 * Spec: doc/window_manager_ipc_adapter_design.html §3.1.4.6 / §3.1.5.6.1 / §3.1.5.6.3 / §3.1.5.6.4
 *
 * Lives in adapter.core (BCP / oh-adapter-framework.jar) so both:
 *   - adapter.activity.AppSchedulerBridge   (oh-adapter-runtime.jar, populates)
 *   - adapter.window.WindowSessionAdapter   (BCP, reads on addToDisplay)
 * can reference it without circular jar dependencies.
 *
 * Three concurrent maps:
 *   ohToAndroid       OH token raw addr   -> Android IBinder (canonical reverse map)
 *   androidToOh       Android IBinder     -> OH token raw addr (forward lookup, used by addToDisplay)
 *   recordToAndroid   OH AbilityRecord id -> Android IBinder (legacy LifecycleAdapter path)
 *   androidToMainSession  Android IBinder -> OH SCB main SceneSession persistentId (§3.1.5.6.3)
 */
package adapter.core;

import android.os.IBinder;

import java.util.concurrent.ConcurrentHashMap;

public final class OhTokenRegistry {

    private static final ConcurrentHashMap<Long, IBinder> sOhToAndroid = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<IBinder, Long> sAndroidToOh = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<Integer, IBinder> sRecordToAndroid = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<IBinder, Integer> sAndroidToMainSession = new ConcurrentHashMap<>();

    private OhTokenRegistry() {}

    /**
     * Get-or-create an Android-side IBinder for the given OH AbilityRecord token.
     * Caches both directions so subsequent lookups are stable. Called from
     * AppSchedulerBridge.nativeOnScheduleLaunchAbility (B.47 path). An ActivityToken, not a
     * Binder: ActivityThread will not relaunch an activity whose token is a local Binder.
     */
    public static IBinder acquireAndroidToken(int abilityRecordId, long ohTokenAddr) {
        if (ohTokenAddr != 0L) {
            IBinder existing = sOhToAndroid.get(ohTokenAddr);
            if (existing != null) return existing;
        }
        IBinder b = new ActivityToken();
        if (ohTokenAddr != 0L) {
            sOhToAndroid.put(ohTokenAddr, b);
            sAndroidToOh.put(b, ohTokenAddr);
        }
        sRecordToAndroid.put(abilityRecordId, b);
        return b;
    }

    /**
     * An OH ability token this process holds (0 if none): the caller token of a start this app makes on its own
     * behalf. OH refuses an app's start without one as "dominate screen" (ability_permission_util, ERR_INVALID_CALLER
     * 2097205) unless the target is on the system's allow list.
     */
    public static long anyOhToken() {
        for (Long addr : sOhToAndroid.keySet()) {
            if (addr != null && addr.longValue() != 0L) return addr.longValue();
        }
        return 0L;
    }

    public static IBinder findByOhToken(long ohTokenAddr) {
        return sOhToAndroid.get(ohTokenAddr);
    }

    /** §3.1.5.6.1 — used by WindowSessionAdapter.addToDisplay to thread OH token to SCB. */
    public static Long findOhToken(IBinder androidBinder) {
        return sAndroidToOh.get(androidBinder);
    }

    public static IBinder findByRecordId(int abilityRecordId) {
        return sRecordToAndroid.get(abilityRecordId);
    }

    /**
     * Forget a record whose launch transaction already resumed its activity. The only reader of
     * this map is the native in-process start, which looks the record up to resume the activity
     * in a second transaction; that transaction carries an empty ActivityResultItem, and
     * ActivityThread pauses a resumed activity before delivering results, so the second resume
     * cost every in-process activity an onPause and onResume just after it started.
     */
    public static void forgetRecord(int abilityRecordId) {
        sRecordToAndroid.remove(abilityRecordId);
    }

    /**
     * §3.1.5.6.3 — record OH SCB-auto-created main SceneSession persistentId
     * (when SCB binds an existing main session to our SessionStageAdapter).
     * Triggers the addToDisplay reuse path instead of CreateAndConnect.
     */
    public static void setMainSessionId(long ohTokenAddr, int persistentId) {
        IBinder b = sOhToAndroid.get(ohTokenAddr);
        if (b != null && persistentId > 0) {
            sAndroidToMainSession.put(b, persistentId);
        }
    }

    public static int getMainSessionId(IBinder androidBinder) {
        if (androidBinder == null) return -1;
        Integer id = sAndroidToMainSession.get(androidBinder);
        return id == null ? -1 : id.intValue();
    }

    /**
     * §3.1.5.6.4 — DeathRecipient cleanup hook called from
     * app_scheduler_adapter.cpp::TokenDeathRecipient::OnRemoteDied via JNI.
     * Drops all maps keyed by the dead OH token.
     */
    /**
     * ADR-0008: the OH ability hosting the app's task outlives the activity that held its token. When that
     * activity finishes while others remain, the token passes to the task's top activity, so OH's lifecycle
     * reaches it and its finish ends the ability. Returns whether from held a token.
     */
    /** ADR-0008: the token's activity that finished while its task goes on, until its heir is decided. */
    private static IBinder sFinishingHolder;

    public static synchronized void holderFinishing(IBinder holder) {
        sFinishingHolder = holder;
    }

    public static synchronized IBinder finishingHolder() {
        return sFinishingHolder;
    }

    /** The finishing holder's token passes to {@code to} now, before the transfer queued at its finish(). */
    public static synchronized boolean takeFromFinishing(IBinder holder, IBinder to) {
        if (holder == null || holder != sFinishingHolder) return false;
        sFinishingHolder = null;
        return transfer(holder, to);
    }

    public static synchronized void finishingDone(IBinder holder) {
        if (sFinishingHolder == holder) sFinishingHolder = null;
    }

    /**
     * ADR-0008: the one activity that holds an OH ability token (a managed launch has one ability), or null when
     * none or more than one does.
     */
    public static IBinder soleHolder() {
        IBinder holder = null;
        for (IBinder b : sAndroidToOh.keySet()) {
            if (holder != null) return null;
            holder = b;
        }
        return holder;
    }

    /** The token passes from {@code holder} to {@code to}, unless holder is finishing (its finish decides). */
    public static synchronized boolean takeFromWindowless(IBinder holder, IBinder to) {
        if (holder == null || holder == sFinishingHolder) return false;
        return transfer(holder, to);
    }

    public static boolean transfer(IBinder from, IBinder to) {
        if (from == null || to == null) return false;
        Long ohTokenAddr = sAndroidToOh.remove(from);
        if (ohTokenAddr == null) return false;
        sOhToAndroid.put(ohTokenAddr, to);
        sAndroidToOh.put(to, ohTokenAddr);
        Integer session = sAndroidToMainSession.remove(from);
        if (session != null) sAndroidToMainSession.put(to, session);
        return true;
    }

    public static void removeByOhToken(long ohTokenAddr) {
        IBinder b = sOhToAndroid.remove(ohTokenAddr);
        if (b != null) {
            sAndroidToOh.remove(b);
            sAndroidToMainSession.remove(b);
            // sRecordToAndroid is keyed by abilityRecordId — left alone here;
            // LifecycleAdapter cleans on terminate.
        }
    }
}
