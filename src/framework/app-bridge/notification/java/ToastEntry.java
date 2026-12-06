/*
 * ToastEntry.java
 *
 * Queue records, the in-process counterparts of NotificationManagerService's
 * toast/ToastRecord, TextToastRecord and CustomToastRecord (services.jar, not
 * reusable; ported by semantics -- NotificationManager_Adapter_design_v2 5.2).
 *
 *   TextToastEntry   enqueueTextToast: the text is rendered by ToastUi, the
 *                    role SystemUI's ToastUI plays on Android.
 *   CustomToastEntry enqueueToast: the app's own Toast.TN (ITransientNotification)
 *                    renders it; we only tell it when to show and hide.
 *
 * show()/hide() only post work (ToastUi posts to its handler; TN is a local
 * Binder whose oneway show/hide post to the TN's looper), so they never
 * re-enter ToastQueue synchronously and may be called under its lock.
 */
package adapter.notification;

import android.app.ITransientNotification;
import android.app.ITransientNotificationCallback;
import android.os.IBinder;

import adapter.core.AdapterLog;

abstract class ToastEntry {

    private static final String TAG = "OH_NotifAdapter";

    final String pkg;
    final IBinder token;        // the app's Toast token (identity of this toast)
    final IBinder windowToken;  // issued by ToastQueue, carried by the toast window
    final int displayId;
    int duration;               // Toast.LENGTH_SHORT / LENGTH_LONG, updatable in place

    ToastEntry(String pkg, IBinder token, IBinder windowToken, int duration, int displayId) {
        this.pkg = pkg;
        this.token = token;
        this.windowToken = windowToken;
        this.duration = duration;
        this.displayId = displayId;
    }

    abstract boolean isText();

    /** Start showing; false means the toast could not be shown and is dropped. */
    abstract boolean show();

    abstract void hide();

    static final class TextToastEntry extends ToastEntry {
        final CharSequence text;
        final ITransientNotificationCallback callback;  // nullable (AIDL @nullable)

        TextToastEntry(String pkg, IBinder token, IBinder windowToken, int duration,
                int displayId, CharSequence text, ITransientNotificationCallback callback) {
            super(pkg, token, windowToken, duration, displayId);
            this.text = text;
            this.callback = callback;
        }

        @Override boolean isText() { return true; }

        @Override
        boolean show() {
            // TextToastRecord.show: hand the text to the renderer.  A rendering
            // failure (BadTokenException) is logged by ToastPresenter itself;
            // like SystemUI's ToastUI, the record stays until its duration ends.
            ToastUi.getInstance().show(this);
            return true;
        }

        @Override
        void hide() {
            ToastUi.getInstance().hide(this);
        }
    }

    static final class CustomToastEntry extends ToastEntry {
        final ITransientNotification callback;

        CustomToastEntry(String pkg, IBinder token, IBinder windowToken, int duration,
                int displayId, ITransientNotification callback) {
            super(pkg, token, windowToken, duration, displayId);
            this.callback = callback;
        }

        @Override boolean isText() { return false; }

        @Override
        boolean show() {
            try {
                callback.show(windowToken);
                return true;
            } catch (Throwable t) {
                // CustomToastRecord.show: RemoteException -> false (drop, next).
                AdapterLog.w(TAG, "custom toast show failed for " + pkg + ": " + t);
                return false;
            }
        }

        @Override
        void hide() {
            try {
                callback.hide();
            } catch (Throwable t) {
                AdapterLog.w(TAG, "custom toast hide failed for " + pkg + ": " + t);
            }
        }
    }
}
