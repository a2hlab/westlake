/*
 * ToastUi.java
 *
 * Text-toast renderer: the role SystemUI's ToastUI plays for
 * NotificationManagerService (TextToastRecord.show -> StatusBarManagerInternal
 * .showToast -> ToastUI.showToast).  OH has no system toast service (the OH
 * model is per-process rendering into a TOAST window, ArkUI SubwindowOhos), so
 * the text is rendered in this process with the framework's own ToastPresenter
 * into a TYPE_TOAST window (NotificationManager_Adapter_design_v2 5.3).
 *
 * View: ToastPresenter.getTextToastView (framework layout transient_notification,
 * the look apps targeting <= Q get on Android); SystemUI's text_toast layout is
 * not available in-process (honest boundary 9.2).
 *
 * Thread: ToastPresenter requires show/hide on one thread; everything runs on
 * a main-Looper handler (decision D-3).
 */
package adapter.notification;

import android.app.ActivityThread;
import android.app.Application;
import android.content.res.Resources;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.ToastPresenter;

import adapter.core.AdapterLog;

import java.util.HashMap;

final class ToastUi {

    private static final String TAG = "OH_NotifAdapter";

    private static final ToastUi sInstance = new ToastUi();

    private final Handler mHandler = new Handler(Looper.getMainLooper());
    /** Presenters of toasts currently on screen, by the app's toast token. Main thread only. */
    private final HashMap<IBinder, ToastPresenter> mPresenters = new HashMap<>();

    private int mGravity = -1;
    private int mYOffset;

    static ToastUi getInstance() {
        return sInstance;
    }

    private ToastUi() {}

    void show(ToastEntry.TextToastEntry r) {
        mHandler.post(() -> showOnMain(r));
    }

    void hide(ToastEntry.TextToastEntry r) {
        mHandler.post(() -> hideOnMain(r));
    }

    private void showOnMain(ToastEntry.TextToastEntry r) {
        Application app = ActivityThread.currentApplication();
        if (app == null) {
            AdapterLog.w(TAG, "text toast from " + r.pkg + " dropped: no Application context");
            return;
        }
        if (mPresenters.containsKey(r.token)) {
            // Same token re-shown (update in place): ToastUI hides the old one first.
            hideOnMain(r);
        }
        resolveDefaults(app.getResources());
        // Passing this adapter as INotificationManager makes ToastPresenter.hide's
        // finishToken land back in ToastQueue.  The accessibility service is not
        // routed, so AccessibilityManager reports disabled and no event is sent.
        ToastPresenter presenter = new ToastPresenter(app, null /* IAccessibilityManager */,
                NotificationManagerAdapter.getInstance(), r.pkg);
        View view = ToastPresenter.getTextToastView(app, r.text);
        mPresenters.put(r.token, presenter);
        presenter.show(view, r.token, r.windowToken, r.duration, mGravity, 0, mYOffset,
                0f, 0f, r.callback);
        AdapterLog.i(TAG, "text toast shown pkg=" + r.pkg + " duration=" + r.duration);
    }

    private void hideOnMain(ToastEntry.TextToastEntry r) {
        ToastPresenter presenter = mPresenters.remove(r.token);
        if (presenter == null) return;
        try {
            presenter.hide(r.callback);
        } catch (IllegalStateException e) {
            // "No toast to hide": the view never attached (BadTokenException path).
            AdapterLog.w(TAG, "text toast hide for " + r.pkg + ": " + e.getMessage());
        }
        AdapterLog.i(TAG, "text toast hidden pkg=" + r.pkg);
    }

    /** Same defaults Toast.TN takes: config_toastDefaultGravity, toast_y_offset. */
    private void resolveDefaults(Resources res) {
        if (mGravity != -1) return;
        Resources sys = Resources.getSystem();
        int gravityId = sys.getIdentifier("config_toastDefaultGravity", "integer", "android");
        int yId = sys.getIdentifier("toast_y_offset", "dimen", "android");
        mGravity = gravityId != 0 ? res.getInteger(gravityId)
                : (Gravity.CENTER_HORIZONTAL | Gravity.BOTTOM);
        mYOffset = yId != 0 ? res.getDimensionPixelSize(yId) : 0;
    }
}
