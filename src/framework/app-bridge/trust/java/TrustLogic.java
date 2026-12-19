/*
 * TrustLogic.java
 *
 * The "trust" service (ITrustManager) as AOSP 17 TrustManagerService answers an
 * app caller, served in the app process (S5).  No Android types: listeners
 * travel as opaque Objects and the platform side (permissions, the OH
 * screen-lock state, listener calls) is Host, so tool/tests/host_trust_test.py
 * drives every branch.
 *
 * Source: frameworks/base android-17.0.0_r1,
 *   services/core/java/com/android/server/trust/TrustManagerService.java (TMS)
 *   core/java/android/app/KeyguardManager.java, core/java/android/app/trust/TrustManager.java
 *
 *  - isDeviceLocked / isDeviceSecure: a virtual device (deviceId != DEVICE_ID_DEFAULT)
 *    is insecure -> false; handleIncomingUser(allowAll=false, requireFull=true).
 *    Secure = LockPatternUtils.isSecure: the OH answer is ScreenLockManager
 *    GetSecure (a PIN credential exists).  Locked = TMS.refreshDeviceLockedForUser:
 *    secure && showingKeyguard && !trusted && !biometricAuthenticated; showing =
 *    OH IsScreenLocked; there are no Android trust agents, so never trusted;
 *    biometricAuthenticated only through unlockedByBiometricForUser.
 *    When the OH state cannot be read the answer is KeyguardManager's own for a
 *    TrustManager that cannot answer (RemoteException -> false), reported once.
 *  - registerTrustListener / unregisterTrustListener: TRUST_LISTENER; then
 *    addListener (dedup by binder) + updateTrustAll, which with no trust agents
 *    tells every listener onTrustManagedChanged(false) and
 *    onTrustChanged(false, false, user, 0, []) for each alive user.
 *  - report* / setDeviceLockedForUser / unlockedByBiometricForUser /
 *    clearAllBiometricRecognized: ACCESS_KEYGUARD_SECURE_STORAGE ("reporting trust
 *    events"), then what TMS does with no trust agents enabled.
 *  - isTrustUsuallyManaged (TRUST_LISTENER, checked by the generated helper):
 *    false, never managed; isActiveUnlockRunning: false, no agents;
 *    isInSignificantPlace (ACCESS_FINE_LOCATION, generated helper): false, no
 *    significant-place provider bound.
 *  - registerDeviceLockedStateListener (SUBSCRIBE_TO_KEYGUARD_LOCKED_STATE,
 *    generated helper): kept per user; notified when the locked answer changes
 *    through a state this process sees (biometric report).  OH lock-screen
 *    changes are not subscribed yet, reported once.
 */
package adapter.trust;

import adapter.core.IncomingUser;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class TrustLogic {

    public interface Host {
        int callingUid();
        int userId();
        /** checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED */
        boolean hasPermission(String permission);
        /** Context.enforceCallingOrSelfPermission(permission, message) */
        void enforcePermission(String permission, String message);
        /** OH ScreenLockManager IsScreenLocked (SA 3704, IS_SCREEN_LOCKED): 1 locked, 0 not, < 0 unreadable. */
        int ohScreenLocked();
        /** OH ScreenLockManager GetSecure (SA 3704, IS_SECURE_MODE): 1 secure, 0 not, < 0 unreadable. */
        int ohSecureMode();
        /** listener.asBinder() */
        Object listenerBinder(Object listener);
        /** Run on the callback thread (the listener interfaces are oneway: never inside the binder call). */
        void post(Runnable r);
        /** ITrustListener.onTrustManagedChanged; false when the listener is dead (DeadObjectException). */
        boolean onTrustManagedChanged(Object listener, boolean managed, int userId);
        /** ITrustListener.onTrustChanged(enabled, newlyUnlocked, userId, flags, []) */
        boolean onTrustChanged(Object listener, boolean enabled, boolean newlyUnlocked, int userId, int flags);
        /** ITrustListener.onEnabledTrustAgentsChanged */
        boolean onEnabledTrustAgentsChanged(Object listener, int userId);
        /** IDeviceLockedStateListener.onDeviceLockedStateChanged */
        void onDeviceLockedStateChanged(Object listener, boolean locked);
        void logPartial(String message);
        /** android.os.Process.myUid(): the OH uid of this process (the SA's caller). */
        int processUid();
        /** A state line visible in the default log state (board checks read it). */
        void logState(String message);
    }

    static final int DEVICE_ID_DEFAULT = 0;   // Context.DEVICE_ID_DEFAULT
    static final int PER_USER_RANGE = 100000;
    /** OH BASE_USER_RANGE (bundle_constants.h:64): OH user = uid / 200000 (GetOsAccountLocalIdFromUid). */
    static final int OH_BASE_USER_RANGE = 200000;
    /** Change lines per process (board check 2: lock / unlock seen in hilog); after that, one closing note. */
    static final int STATE_CHANGE_LINES = 50;

    public static final String TRUST_LISTENER = "android.permission.TRUST_LISTENER";
    public static final String ACCESS_KEYGUARD_SECURE_STORAGE = "android.permission.ACCESS_KEYGUARD_SECURE_STORAGE";

    private final Host host;
    private final Object mLock = new Object();
    /** TMS.mTrustListeners (touched on the callback thread only, as TMS's handler). */
    private final List<Object> mTrustListeners = new ArrayList<>();
    /** TMS.mDeviceLockedStateListeners: listener -> user (RemoteCallbackList cookie). */
    private final List<Object> mLockedListeners = new ArrayList<>();
    private final List<Integer> mLockedListenerUsers = new ArrayList<>();
    /** TMS.mUsersUnlockedByBiometric */
    private final Set<Integer> mUnlockedByBiometric = new HashSet<>();
    private final Set<String> said = new HashSet<>();
    /** The last answer of each query (isDeviceLocked / isDeviceSecure) and the change lines written so far. */
    private final java.util.Map<String, Boolean> lastAnswer = new java.util.HashMap<>();
    private int stateChangeLines;

    public TrustLogic(Host host) {
        this.host = host;
    }

    // ------------------------------------------------------------------ locked / secure

    public boolean isDeviceLocked(int userId, int deviceId) {
        if (deviceId != DEVICE_ID_DEFAULT) {
            return false;   // Virtual devices are considered insecure.
        }
        userId = ownUser(userId, "isDeviceLocked");
        Boolean locked = deviceLocked(userId);
        return locked != null && locked;
    }

    public boolean isDeviceSecure(int userId, int deviceId) {
        if (deviceId != DEVICE_ID_DEFAULT) {
            return false;   // Virtual devices are considered insecure.
        }
        ownUser(userId, "isDeviceSecure");
        int secure = host.ohSecureMode();
        if (secure < 0) {
            unreadable("isDeviceSecure", secure);
            return false;
        }
        stateOnce("isDeviceSecure", secure == 1, "secure=" + secure);
        return secure == 1;
    }

    /** refreshDeviceLockedForUser for the current user; null when the OH state is unreadable. */
    private Boolean deviceLocked(int userId) {
        int secure = host.ohSecureMode();
        if (secure < 0) {
            unreadable("isDeviceLocked", secure);
            return null;
        }
        if (secure == 0) {
            stateOnce("isDeviceLocked", false, "secure=0 (lock screen not read: never locked when not secure)");
            return false;   // not secure: never locked
        }
        int showing = host.ohScreenLocked();
        if (showing < 0) {
            unreadable("isDeviceLocked", showing);
            return null;
        }
        boolean biometric;
        synchronized (mLock) {
            biometric = mUnlockedByBiometric.contains(userId);
        }
        // trusted is always false: there are no Android trust agents here
        final boolean locked = showing == 1 && !biometric;
        stateOnce("isDeviceLocked", locked, "secure=1, lockScreenShowing=" + showing + ", biometricUnlocked=" + biometric);
        return locked;
    }

    // ------------------------------------------------------------------ trust listeners

    public void registerTrustListener(Object listener) {
        host.enforcePermission(TRUST_LISTENER, "register trust listener");
        final Object binder = host.listenerBinder(listener);
        host.post(() -> {
            // addListener
            for (Object l : mTrustListeners) {
                if (host.listenerBinder(l) == binder) return;
            }
            mTrustListeners.add(listener);
            // notifyListenerIsActiveUnlockRunningInitialState: no user ever had active unlock
            // running (mLastActiveUnlockRunningState stays empty without agents) -> nothing.
            updateTrustAll();
        });
    }

    public void unregisterTrustListener(Object listener) {
        host.enforcePermission(TRUST_LISTENER, "register trust listener");
        final Object binder = host.listenerBinder(listener);
        host.post(() -> {
            for (int i = 0; i < mTrustListeners.size(); i++) {
                if (host.listenerBinder(mTrustListeners.get(i)) == binder) {
                    mTrustListeners.remove(i);
                    return;
                }
            }
        });
    }

    /** TMS.updateTrustAll -> updateTrust(user, 0) for each alive user (this device: the process's user). */
    private void updateTrustAll() {
        final int userId = host.userId();
        // aggregateIsTrustManaged == false -> dispatchOnTrustManagedChanged(false, userId)
        for (int i = 0; i < mTrustListeners.size(); i++) {
            if (!host.onTrustManagedChanged(mTrustListeners.get(i), false, userId)) {
                mTrustListeners.remove(i--);
            }
        }
        // no agent trusts: pendingTrustState UNTRUSTED -> dispatchOnTrustChanged(false, false, userId, 0, [])
        for (int i = 0; i < mTrustListeners.size(); i++) {
            if (!host.onTrustChanged(mTrustListeners.get(i), false, false, userId, 0)) {
                mTrustListeners.remove(i--);
            }
        }
    }

    /** Listeners registered (for tests and dumps); read on the callback thread. */
    int trustListenerCount() {
        return mTrustListeners.size();
    }

    // ------------------------------------------------------------------ keyguard reports

    public void reportUnlockAttempt(boolean successful, int userId) {
        enforceReportPermission();
        noAgents("reportUnlockAttempt");   // dispatchUnlockAttempt: to trust agents only
    }

    public void reportUserRequestedUnlock(int userId, boolean dismissKeyguard) {
        enforceReportPermission();
        noAgents("reportUserRequestedUnlock");
    }

    public void reportUserMayRequestUnlock(int userId) {
        enforceReportPermission();
        noAgents("reportUserMayRequestUnlock");
    }

    public void reportUnlockLockout(int timeoutMs, int userId) {
        enforceReportPermission();
        noAgents("reportUnlockLockout");
    }

    /** MSG_ENABLED_AGENTS_CHANGED: refresh (no agents) + dispatchOnEnabledTrustAgentsChanged. */
    public void reportEnabledTrustAgentsChanged(int userId) {
        enforceReportPermission();
        host.post(() -> {
            for (int i = 0; i < mTrustListeners.size(); i++) {
                if (!host.onEnabledTrustAgentsChanged(mTrustListeners.get(i), userId)) {
                    mTrustListeners.remove(i--);
                }
            }
        });
    }

    /** dispatchTrustableDowngrade (agents) + refreshDeviceLockedForUser: the OH state is read live. */
    public void reportKeyguardShowingChanged() {
        enforceReportPermission();
        noAgents("reportKeyguardShowingChanged");
    }

    /** Only for a profile with a separate, secure challenge; there are no profiles here. */
    public void setDeviceLockedForUser(int userId, boolean locked) {
        enforceReportPermission();
        noAgents("setDeviceLockedForUser");
    }

    public void unlockedByBiometricForUser(int userId) {
        enforceReportPermission();
        changeBiometric(() -> mUnlockedByBiometric.add(userId));
    }

    public void clearAllBiometricRecognized(int unlockedUser) {
        enforceReportPermission();
        changeBiometric(mUnlockedByBiometric::clear);
    }

    /** Apply a biometric-flag change; device-locked listeners hear about a changed answer. */
    private void changeBiometric(Runnable change) {
        final int userId = host.userId();
        Boolean before = deviceLocked(userId);
        synchronized (mLock) {
            change.run();
        }
        Boolean after = deviceLocked(userId);
        if (before != null && after != null && !before.equals(after)) {
            notifyDeviceLockedListeners(userId, after);
        }
    }

    // ------------------------------------------------------------------ simple queries

    /** After the generated TRUST_LISTENER check: no trust agent ever managed trust here. */
    public boolean isTrustUsuallyManaged(int userId) {
        return false;
    }

    /** aggregateIsActiveUnlockRunning: no trust agents. */
    public boolean isActiveUnlockRunning(int userId) {
        return false;
    }

    /** After the generated ACCESS_FINE_LOCATION check: no significant-place provider is bound. */
    public boolean isInSignificantPlace() {
        return false;
    }

    // ------------------------------------------------------------------ device-locked listeners

    /** After the generated SUBSCRIBE_TO_KEYGUARD_LOCKED_STATE check. */
    public void registerDeviceLockedStateListener(Object listener, int deviceId) {
        if (deviceId != DEVICE_ID_DEFAULT) {
            return;   // Virtual devices are considered insecure.
        }
        final Object binder = host.listenerBinder(listener);
        final int user = host.callingUid() / PER_USER_RANGE;
        synchronized (mLock) {
            int i = indexOfLocked(binder);
            if (i >= 0) {
                mLockedListeners.set(i, listener);
                mLockedListenerUsers.set(i, user);
            } else {
                mLockedListeners.add(listener);
                mLockedListenerUsers.add(user);
            }
        }
        partialOnce("locked-events", "device-locked listeners are told about changes this process sees "
                + "(biometric reports) only: OH lock-screen changes (COMMON_EVENT_SCREEN_LOCKED / "
                + "COMMON_EVENT_SCREEN_UNLOCKED) are not subscribed yet");
    }

    public void unregisterDeviceLockedStateListener(Object listener) {
        final Object binder = host.listenerBinder(listener);
        synchronized (mLock) {
            int i = indexOfLocked(binder);
            if (i >= 0) {
                mLockedListeners.remove(i);
                mLockedListenerUsers.remove(i);
            }
        }
    }

    int deviceLockedListenerCount() {
        synchronized (mLock) {
            return mLockedListeners.size();
        }
    }

    private int indexOfLocked(Object binder) {
        for (int i = 0; i < mLockedListeners.size(); i++) {
            if (host.listenerBinder(mLockedListeners.get(i)) == binder) return i;
        }
        return -1;
    }

    /** notifyDeviceLockedListenersForUser */
    private void notifyDeviceLockedListeners(int userId, boolean locked) {
        final List<Object> targets = new ArrayList<>();
        synchronized (mLock) {
            for (int i = 0; i < mLockedListeners.size(); i++) {
                if (mLockedListenerUsers.get(i) == userId) targets.add(mLockedListeners.get(i));
            }
        }
        host.post(() -> {
            for (Object l : targets) host.onDeviceLockedStateChanged(l, locked);
        });
    }

    // ------------------------------------------------------------------ helpers

    private void enforceReportPermission() {
        host.enforcePermission(ACCESS_KEYGUARD_SECURE_STORAGE, "reporting trust events");
    }

    /** ActivityManager.handleIncomingUser(requireFull=true); another user's lock state is not readable here. */
    private int ownUser(int userId, String what) {
        int target = IncomingUser.handleFull(host.callingUid(), host.userId(), userId, host::hasPermission, what);
        if (target == host.userId()) return target;
        partialOnce("other-user", what + " for user " + target + ": the OH screen-lock queries answer for the "
                + "foreground user only - UnsupportedOperationException");
        throw new UnsupportedOperationException("trust: " + what + " for user " + target
                + " is not available here (the OH screen-lock state is the foreground user's)");
    }

    private void unreadable(String what, int code) {
        partialOnce("unreadable", what + ": the OH screen-lock state is unreadable (code " + code
                + "); answering false as KeyguardManager does when TrustManager cannot answer");
    }

    private void noAgents(String what) {
        partialOnce("no-agents", what + " and the other keyguard reports: there are no Android trust agents "
                + "or keyguard here, so as in TrustManagerService with none enabled they change nothing; "
                + "the OH lock screen is not told");
    }

    /**
     * The first answer of each query, with the OH facts behind it and the OH user the SA answered for; then every
     * change of that answer (lock / unlock seen through the app's queries), up to STATE_CHANGE_LINES per process.
     */
    private void stateOnce(String what, boolean answer, String facts) {
        final Boolean before;
        final int line;
        synchronized (said) {
            before = lastAnswer.put(what, answer);
            if (before != null && before == answer) return;
            if (before != null) {
                if (stateChangeLines > STATE_CHANGE_LINES) return;
                line = ++stateChangeLines;
            } else {
                line = 0;
            }
        }
        final int uid = host.processUid();
        final String who = "; Android user " + host.userId() + ", OH uid " + uid + ", OH user " + (uid / OH_BASE_USER_RANGE) + ")";
        if (before == null) {
            host.logState("[STATE] trust S5 - " + what + " = " + answer + " (first answer; OH ScreenLock SA 3704: " + facts + who);
        } else if (line <= STATE_CHANGE_LINES) {
            host.logState("[STATE] trust S5 - " + what + " changed " + before + " -> " + answer
                    + " (OH ScreenLock SA 3704: " + facts + who);
        } else {
            host.logState("[STATE] trust S5 - " + STATE_CHANGE_LINES + " state changes logged; later changes are not");
        }
    }

    private void partialOnce(String key, String message) {
        synchronized (said) {
            if (!said.add(key)) return;
        }
        host.logPartial("[PARTIAL] trust S5 - " + message);
    }
}
