/*
 * ToastQueue.java
 *
 * NotificationManagerService toast queue, ported by semantics
 * (NotificationManager_Adapter_design_v2 5.2 / 5.5):
 *   - argument checks: pkg/token non-null, exactly one of text / callback;
 *   - caller must be this package (checkCallerIsSameApp);
 *   - checkCanEnqueueToast: "notifications disabled and not foreground" is
 *     refused (decision D-2 (a): in phase T notifications are disabled, D-1a),
 *     background custom toasts are blocked (CHANGE_BACKGROUND_CUSTOM_TOAST_BLOCK);
 *   - same (pkg, token) already queued: update duration in place;
 *   - MAX_PACKAGE_TOASTS = 5, fresh Binder windowToken per toast;
 *   - one toast on screen at a time; duration SHORT 2000 / LONG 3500 ms through
 *     AccessibilityManager.getRecommendedTimeoutMillis, +250 ms after a text
 *     toast, +333 ms for a text toast;
 *   - rate limiting only while not foreground (ToastRateLimiter);
 *   - cancel hides, removes, schedules the 11 s kill-token timeout, shows next.
 *
 * The queue is per process (honest boundary 9.2: Android's is system-wide).
 * Timers run on a main-Looper handler; queue state is guarded by `this`.
 */
package adapter.notification;

import android.app.ITransientNotification;
import android.app.ITransientNotificationCallback;
import android.app.compat.CompatChanges;
import android.os.Binder;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.view.accessibility.AccessibilityManager;
import android.widget.Toast;

import adapter.core.AdapterLog;

import java.util.ArrayList;

final class ToastQueue {

    private static final String TAG = "OH_NotifAdapter";

    // NotificationManagerService constants
    static final int MAX_PACKAGE_TOASTS = 5;
    static final int LONG_DELAY = 3500;   // TOAST_LONG_DELAY
    static final int SHORT_DELAY = 2000;  // TOAST_SHORT_DELAY
    static final int TEXT_TOAST_AFTER_TEXT_DELAY = 250;   // previous toast was text
    static final int TEXT_TOAST_EXTRA_DELAY = 333;        // this toast is text
    static final long FINISH_TOKEN_TIMEOUT = 11_000L;
    // NotificationManagerService.CHANGE_BACKGROUND_CUSTOM_TOAST_BLOCK
    static final long CHANGE_BACKGROUND_CUSTOM_TOAST_BLOCK = 128611929L;

    private final ArrayList<ToastEntry> mQueue = new ArrayList<>();
    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private final ToastRateLimiter mRateLimiter = new ToastRateLimiter();
    private boolean mIsCurrentToastShown;
    private boolean mRateLimitingEnabled = true;

    // ------------------------------------------------------------------
    // Entry points (NotificationManagerAdapter)
    // ------------------------------------------------------------------

    // AOSP 17 (R-032): INotificationManager.enqueue(Text)Toast returns whether the
    // toast was enqueued; false on exactly the rejections below (invalid
    // arguments, checkCanEnqueue refusal, per-package limit), as in NMS.
    boolean enqueueText(String pkg, IBinder token, CharSequence text, int duration,
            int displayId, ITransientNotificationCallback callback) {
        return enqueue(pkg, token, text, null, duration, displayId, callback);
    }

    boolean enqueueCustom(String pkg, IBinder token, ITransientNotification callback,
            int duration, int displayId) {
        return enqueue(pkg, token, null, callback, duration, displayId, null);
    }

    void cancel(String pkg, IBinder token) {
        if (pkg == null || token == null) {
            AdapterLog.w(TAG, "cancelToast: invalid pkg=" + pkg + " token=" + token);
            return;
        }
        synchronized (this) {
            int index = indexOfLocked(pkg, token);
            if (index >= 0) {
                cancelLocked(index);
            } else {
                AdapterLog.w(TAG, "cancelToast: toast not found pkg=" + pkg);
            }
        }
    }

    /**
     * ToastPresenter.hide -> finishToken(pkg, app token).  As in NMS the record
     * is usually gone already (cancel removed it before the renderer hid), in
     * which case the kill-token timeout reclaims the window token.
     */
    void finishToken(String pkg, IBinder token) {
        synchronized (this) {
            int index = indexOfLocked(pkg, token);
            if (index >= 0) {
                finishWindowTokenLocked(mQueue.get(index).windowToken);
            } else {
                AdapterLog.d(TAG, "finishToken: toast already killed pkg=" + pkg);
            }
        }
    }

    synchronized void setRateLimitingEnabled(boolean enabled) {
        mRateLimitingEnabled = enabled;
    }

    // ------------------------------------------------------------------
    // Queue state machine
    // ------------------------------------------------------------------

    private boolean enqueue(String pkg, IBinder token, CharSequence text,
            ITransientNotification customCallback, int duration, int displayId,
            ITransientNotificationCallback textCallback) {
        if (pkg == null || (text == null && customCallback == null)
                || (text != null && customCallback != null) || token == null) {
            AdapterLog.w(TAG, "enqueueToast: invalid pkg=" + pkg + " text=" + text
                    + " callback=" + customCallback + " token=" + token);
            return false;
        }
        NotificationManagerAdapter.checkCallerIsSameApp(pkg);
        final boolean isCustom = customCallback != null;
        final boolean foreground = ForegroundProbe.isForeground();
        if (!checkCanEnqueue(pkg, isCustom, foreground)) return false;

        synchronized (this) {
            int index = indexOfLocked(pkg, token);
            if (index >= 0) {
                // Same toast re-shown: only the duration is updated.
                mQueue.get(index).duration = duration;
            } else {
                int count = 0;
                for (ToastEntry r : mQueue) {
                    if (r.pkg.equals(pkg)) count++;
                }
                if (count >= MAX_PACKAGE_TOASTS) {
                    AdapterLog.e(TAG, "Package has already queued " + count
                            + " toasts. Not showing more. Package=" + pkg);
                    return false;
                }
                IBinder windowToken = new Binder();
                ToastWindowTokens.register(windowToken);
                ToastEntry r = isCustom
                        ? new ToastEntry.CustomToastEntry(pkg, token, windowToken, duration,
                                displayId, customCallback)
                        : new ToastEntry.TextToastEntry(pkg, token, windowToken, duration,
                                displayId, text, textCallback);
                mQueue.add(r);
                index = mQueue.size() - 1;
                AdapterLog.i(TAG, "toast enqueued pkg=" + pkg + " text=" + !isCustom
                        + " duration=" + duration + " queue=" + mQueue.size());
            }
            // The current toast is index 0: show it now if it just arrived.
            if (index == 0) showNextLocked(false);
        }
        return true;
    }

    /** NotificationManagerService.checkCanEnqueueToast (per-process form). */
    private boolean checkCanEnqueue(String pkg, boolean isCustom, boolean foreground) {
        // D-2 (a): phase T answers "notifications disabled" (D-1a), so a toast
        // from a non-foreground app is refused, as NMS does for a package whose
        // notifications the user turned off.  N-1 replaces this with ANS
        // IsAllowedNotifySelf.
        boolean notificationsDisabled = !NotificationManagerAdapter.notificationsEnabledForSelf();
        if (notificationsDisabled && !foreground) {
            AdapterLog.w(TAG, "Suppressing toast from package " + pkg
                    + " by user request (notifications disabled, not foreground).");
            return false;
        }
        if (isCustom && !foreground && backgroundCustomToastBlocked()) {
            AdapterLog.w(TAG, "Blocking custom toast from package " + pkg
                    + " due to package not in the foreground");
            return false;
        }
        return true;
    }

    private void showNextLocked(boolean lastToastWasTextRecord) {
        if (mIsCurrentToastShown) return;  // one at a time
        ToastEntry r = mQueue.isEmpty() ? null : mQueue.get(0);
        while (r != null) {
            final boolean foreground = ForegroundProbe.isForeground();
            if (tryShowLocked(r, foreground)) {
                scheduleDurationReachedLocked(r, lastToastWasTextRecord);
                mIsCurrentToastShown = true;
                if (mRateLimitingEnabled && !foreground) mRateLimiter.noteEvent();
                return;
            }
            int index = mQueue.indexOf(r);
            if (index >= 0) mQueue.remove(index);
            ToastWindowTokens.unregister(r.windowToken);
            r = mQueue.isEmpty() ? null : mQueue.get(0);
        }
    }

    private boolean tryShowLocked(ToastEntry r, boolean foreground) {
        if (mRateLimitingEnabled && !foreground && !mRateLimiter.isWithinQuota()) {
            AdapterLog.w(TAG, "Package " + r.pkg + " is above allowed toast quota, the "
                    + "following toast was blocked and discarded: " + r.token);
            return false;
        }
        if (!r.isText() && !foreground && backgroundCustomToastBlocked()) {
            AdapterLog.w(TAG, "Blocking custom toast from package " + r.pkg
                    + " due to package not in the foreground at the time of showing");
            return false;
        }
        return r.show();
    }

    private void scheduleDurationReachedLocked(ToastEntry r, boolean lastToastWasTextRecord) {
        int delay = r.duration == Toast.LENGTH_LONG ? LONG_DELAY : SHORT_DELAY;
        android.app.Application app = android.app.ActivityThread.currentApplication();
        if (app != null) {
            delay = AccessibilityManager.getInstance(app).getRecommendedTimeoutMillis(
                    delay, AccessibilityManager.FLAG_CONTENT_TEXT);
        }
        if (lastToastWasTextRecord) delay += TEXT_TOAST_AFTER_TEXT_DELAY;
        if (r.isText()) delay += TEXT_TOAST_EXTRA_DELAY;
        mHandler.postDelayed(() -> handleDurationReached(r), r, delay);
    }

    private void handleDurationReached(ToastEntry r) {
        synchronized (this) {
            int index = indexOfLocked(r.pkg, r.token);
            if (index >= 0) cancelLocked(index);
        }
    }

    private void cancelLocked(int index) {
        ToastEntry r = mQueue.get(index);
        mHandler.removeCallbacksAndMessages(r);  // pending duration timer
        r.hide();
        if (index == 0) mIsCurrentToastShown = false;
        ToastEntry last = mQueue.remove(index);
        scheduleKillTokenTimeoutLocked(last);
        AdapterLog.i(TAG, "toast done pkg=" + last.pkg + " remaining=" + mQueue.size());
        if (!mQueue.isEmpty()) showNextLocked(last.isText());
    }

    private void scheduleKillTokenTimeoutLocked(ToastEntry r) {
        final IBinder windowToken = r.windowToken;
        mHandler.postDelayed(() -> {
            synchronized (ToastQueue.this) {
                finishWindowTokenLocked(windowToken);
            }
        }, windowToken, FINISH_TOKEN_TIMEOUT);
    }

    private void finishWindowTokenLocked(IBinder windowToken) {
        mHandler.removeCallbacksAndMessages(windowToken);
        ToastWindowTokens.unregister(windowToken);
    }

    private int indexOfLocked(String pkg, IBinder token) {
        for (int i = 0; i < mQueue.size(); i++) {
            ToastEntry r = mQueue.get(i);
            if (r.pkg.equals(pkg) && r.token == token) return i;
        }
        return -1;
    }

    private static boolean backgroundCustomToastBlocked() {
        try {
            return CompatChanges.isChangeEnabled(CHANGE_BACKGROUND_CUSTOM_TOAST_BLOCK);
        } catch (Throwable t) {
            return true;  // targetSdk >= R default
        }
    }
}
