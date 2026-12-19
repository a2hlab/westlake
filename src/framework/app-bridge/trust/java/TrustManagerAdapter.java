/*
 * TrustManagerAdapter.java
 *
 * ITrustManager adapter for the "trust" service (Context.TRUST_SERVICE).  AOSP
 * serves it from TrustManagerService in system_server; here it is served in
 * the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("trust").  KeyguardManager's own
 * constructor calls ServiceManager.getServiceOrThrow(Context.TRUST_SERVICE)
 * (KeyguardManager(Context)), and the TRUST_SERVICE fetcher in
 * SystemServiceRegistry does too, so while "trust" was unrouted
 * getSystemService(KEYGUARD_SERVICE) was null: phonetracker died on a
 * KeyguardManager cast in MyApplication.onCreate; viber's early run failed on
 * the same thread right after getService("trust") -> null.
 *
 * Design: doc/design/sub-service/trust_adapter_design_v3.html
 *
 * Behaviour is TrustLogic's (AOSP 17 TrustManagerService for an app caller);
 * this class is the binder surface and the Android side of TrustLogic.Host:
 *  - the OH screen-lock state: liboh_adapter_bridge.so (trust/jni/
 *    oh_screenlock_client.cpp) asks the OH ScreenLock SA (3704) IS_SCREEN_LOCKED
 *    and IS_SECURE_MODE, the two interface codes the SA serves without a
 *    system-app or permission check (ScreenLockManagerStub OnIsScreenLocked /
 *    OnGetSecure); a bridge built without that TU, or an SA that does not
 *    answer, reads as "unreadable" and TrustLogic answers false, as
 *    KeyguardManager does when TrustManager cannot answer;
 *  - permissions: Context.check/enforceCallingOrSelfPermission
 *    (ActivityManagerAdapter), as uimode / locale; the generated
 *    @EnforcePermission helpers for isTrustUsuallyManaged / isInSignificantPlace /
 *    (un)registerDeviceLockedStateListener (an in-process call never runs onTransact);
 *  - listener callbacks: one HandlerThread ("OH-TrustManager"), never inside the
 *    binder call (ITrustListener / IDeviceLockedStateListener are oneway).
 */
package adapter.trust;

import android.app.ActivityThread;
import android.app.trust.ITrustListener;
import android.app.trust.ITrustManager;
import android.content.Context;
import android.content.pm.PackageManager;
import android.hardware.biometrics.BiometricSourceType;
import android.os.Binder;
import android.os.DeadObjectException;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.RemoteException;
import android.os.UserHandle;

import com.android.internal.policy.IDeviceLockedStateListener;

import adapter.core.AdapterLog;

import java.util.Collections;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class TrustManagerAdapter extends ITrustManager.Stub implements ITrustManager {

    private static final String TAG = "OH_TrustAdapter";

    /** Returned by the screen-lock reads when the bridge has no screen-lock TU (UnsatisfiedLinkError). */
    static final int NO_NATIVE = -100;

    private static volatile TrustManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract (the system context exists first: @EnforcePermission). */
    public static TrustManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (TrustManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new TrustManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final Handler mCallbacks;
    private final TrustLogic mLogic;

    private TrustManagerAdapter() {
        HandlerThread t = new HandlerThread("OH-TrustManager");
        t.start();
        mCallbacks = new Handler(t.getLooper());
        mLogic = new TrustLogic(new AndroidHost());
        AdapterLog.i(TAG, "created (route \"trust\"; AOSP TrustManagerService logic in-process over the OH "
                + "ScreenLock SA IS_SCREEN_LOCKED / IS_SECURE_MODE)");
    }

    // ------------------------------------------------------------------ ITrustManager

    @Override
    public void reportUnlockAttempt(boolean successful, int userId) {
        mLogic.reportUnlockAttempt(successful, userId);
    }

    @Override
    public void reportUserRequestedUnlock(int userId, boolean dismissKeyguard) {
        mLogic.reportUserRequestedUnlock(userId, dismissKeyguard);
    }

    @Override
    public void reportUserMayRequestUnlock(int userId) {
        mLogic.reportUserMayRequestUnlock(userId);
    }

    @Override
    public void reportUnlockLockout(int timeoutMs, int userId) {
        mLogic.reportUnlockLockout(timeoutMs, userId);
    }

    @Override
    public void reportEnabledTrustAgentsChanged(int userId) {
        mLogic.reportEnabledTrustAgentsChanged(userId);
    }

    @Override
    public void registerTrustListener(ITrustListener trustListener) {
        mLogic.registerTrustListener(trustListener);
    }

    @Override
    public void unregisterTrustListener(ITrustListener trustListener) {
        mLogic.unregisterTrustListener(trustListener);
    }

    @Override
    public void reportKeyguardShowingChanged() {
        mLogic.reportKeyguardShowingChanged();
    }

    @Override
    public void setDeviceLockedForUser(int userId, boolean locked) {
        mLogic.setDeviceLockedForUser(userId, locked);
    }

    @Override
    public boolean isDeviceLocked(int userId, int deviceId) {
        return mLogic.isDeviceLocked(userId, deviceId);
    }

    @Override
    public boolean isDeviceSecure(int userId, int deviceId) {
        return mLogic.isDeviceSecure(userId, deviceId);
    }

    @Override
    public boolean isTrustUsuallyManaged(int userId) {
        super.isTrustUsuallyManaged_enforcePermission();
        return mLogic.isTrustUsuallyManaged(userId);
    }

    @Override
    public void unlockedByBiometricForUser(int userId, BiometricSourceType source) {
        mLogic.unlockedByBiometricForUser(userId);
    }

    @Override
    public void clearAllBiometricRecognized(BiometricSourceType target, int unlockedUser) {
        mLogic.clearAllBiometricRecognized(unlockedUser);
    }

    @Override
    public boolean isActiveUnlockRunning(int userId) {
        return mLogic.isActiveUnlockRunning(userId);
    }

    @Override
    public boolean isInSignificantPlace() {
        super.isInSignificantPlace_enforcePermission();
        return mLogic.isInSignificantPlace();
    }

    @Override
    public void registerDeviceLockedStateListener(IDeviceLockedStateListener listener, int deviceId) {
        super.registerDeviceLockedStateListener_enforcePermission();
        mLogic.registerDeviceLockedStateListener(listener, deviceId);
    }

    @Override
    public void unregisterDeviceLockedStateListener(IDeviceLockedStateListener listener) {
        super.unregisterDeviceLockedStateListener_enforcePermission();
        mLogic.unregisterDeviceLockedStateListener(listener);
    }

    // ------------------------------------------------------------------ native (liboh_adapter_bridge.so)

    /** OH ScreenLockManagerProxy::IsScreenLocked over SA 3704: 1 / 0, or a negative failure code. */
    private static native int nativeIsScreenLocked();

    /** OH ScreenLockManagerProxy::GetSecure over SA 3704: 1 / 0, or a negative failure code. */
    private static native int nativeIsSecureMode();

    private static volatile boolean sNoNativeNoted;

    private static int readNative(boolean secure) {
        try {
            return secure ? nativeIsSecureMode() : nativeIsScreenLocked();
        } catch (UnsatisfiedLinkError e) {
            if (!sNoNativeNoted) {
                sNoNativeNoted = true;
                AdapterLog.w(TAG, "[trust] liboh_adapter_bridge.so has no screen-lock client (" + e.getMessage()
                        + "): the bridge was built without the TRUST stage module");
            }
            return NO_NATIVE;
        }
    }

    // ------------------------------------------------------------------ context

    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) return app;
        ActivityThread at = ActivityThread.currentActivityThread();
        return at == null ? null : at.getSystemContext();
    }

    private final class AndroidHost implements TrustLogic.Host {
        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int userId() {
            return UserHandle.myUserId();
        }

        @Override
        public boolean hasPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void enforcePermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException(message + ": requires " + permission + " (no context to check against)");
            }
            ctx.enforceCallingOrSelfPermission(permission, message);
        }

        @Override
        public int ohScreenLocked() {
            return readNative(false);
        }

        @Override
        public int ohSecureMode() {
            return readNative(true);
        }

        @Override
        public Object listenerBinder(Object listener) {
            if (listener instanceof ITrustListener) return ((ITrustListener) listener).asBinder();
            return ((IDeviceLockedStateListener) listener).asBinder();
        }

        @Override
        public void post(Runnable r) {
            mCallbacks.post(r);
        }

        @Override
        public boolean onTrustManagedChanged(Object listener, boolean managed, int userId) {
            try {
                ((ITrustListener) listener).onTrustManagedChanged(managed, userId);
                return true;
            } catch (DeadObjectException e) {
                return false;
            } catch (RemoteException | RuntimeException e) {
                AdapterLog.w(TAG, "[trust] Exception while notifying TrustListener: " + e);
                return true;
            }
        }

        @Override
        public boolean onTrustChanged(Object listener, boolean enabled, boolean newlyUnlocked, int userId, int flags) {
            try {
                ((ITrustListener) listener).onTrustChanged(enabled, newlyUnlocked, userId, flags,
                        Collections.emptyList());
                return true;
            } catch (DeadObjectException e) {
                return false;
            } catch (RemoteException | RuntimeException e) {
                AdapterLog.w(TAG, "[trust] Exception while notifying TrustListener: " + e);
                return true;
            }
        }

        @Override
        public boolean onEnabledTrustAgentsChanged(Object listener, int userId) {
            try {
                ((ITrustListener) listener).onEnabledTrustAgentsChanged(userId);
                return true;
            } catch (DeadObjectException e) {
                return false;
            } catch (RemoteException | RuntimeException e) {
                AdapterLog.w(TAG, "[trust] Exception while notifying TrustListener: " + e);
                return true;
            }
        }

        @Override
        public void onDeviceLockedStateChanged(Object listener, boolean locked) {
            try {
                ((IDeviceLockedStateListener) listener).onDeviceLockedStateChanged(locked);
            } catch (RemoteException | RuntimeException e) {
                AdapterLog.w(TAG, "[trust] device-locked listener failed: " + e);
            }
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.w(TAG, message);
        }

        @Override
        public int processUid() {
            return android.os.Process.myUid();
        }

        @Override
        public void logState(String message) {
            AdapterLog.w(TAG, message);   // WARN: visible in the default log state (board check 3)
        }
    }
}
