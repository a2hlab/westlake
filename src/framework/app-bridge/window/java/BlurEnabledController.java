/*
 * BlurEnabledController.java
 *
 * Cross-window blur switch of the adapter's WMS stand-in (P2.2,
 * sceneboard_window_bridge_design 7.4).  Same rule and inputs as AOSP 17
 * com.android.server.wm.BlurController:
 *
 *   enabled = CROSS_WINDOW_BLUR_SUPPORTED && !Settings.Global.DISABLE_WINDOW_BLURS
 *             && !PowerManager.isPowerSaveMode() && !tunnel mode
 *             && thermal status < THERMAL_STATUS_SEVERE
 *
 *   - CROSS_WINDOW_BLUR_SUPPORTED: CrossWindowBlurListeners reads
 *     ro.surface_flinger.supports_background_blur, which zygote-x derives from
 *     OH RenderService's persist.sys.graphic.blurEnabled;
 *   - power save: ACTION_POWER_SAVE_MODE_CHANGED (PowerManagerAdapter bridges
 *     the OH power-mode callback) + PowerManager.isPowerSaveMode();
 *   - thermal: PowerManager thermal status listener (ThermalManagerAdapter);
 *   - tunnel mode: SurfaceFlinger's sideband-stream state
 *     (TunnelModeEnabledListener).  The OH app side has no sideband / tunnel
 *     composition, so it is never entered and stays false (design 7.4).
 *
 * Listeners registered through IWindowManager.registerCrossWindowBlurEnabled-
 * Listener are told every change; the dim layer re-evaluates its blur radius.
 */
package adapter.window;

import static android.os.PowerManager.THERMAL_STATUS_SEVERE;
import static android.view.CrossWindowBlurListeners.CROSS_WINDOW_BLUR_SUPPORTED;

import android.app.ActivityThread;
import android.app.Application;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.database.ContentObserver;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.RemoteCallbackList;
import android.os.RemoteException;
import android.provider.Settings;
import android.view.ICrossWindowBlurEnabledListener;

import adapter.core.AdapterLog;

final class BlurEnabledController {
    private static final String TAG = "OH_BlurController";

    private static BlurEnabledController sInstance;

    private final RemoteCallbackList<ICrossWindowBlurEnabledListener> mListeners =
            new RemoteCallbackList<>();
    private final Object mLock = new Object();
    private final Context mContext;
    private volatile boolean mBlurEnabled;
    private boolean mInPowerSaveMode;
    private boolean mDisabledByThermal;
    private boolean mBlurDisabledSetting;
    /** No tunnel-mode (sideband) composition on the OH app side; see the header. */
    private final boolean mTunnelModeEnabled = false;

    /** The process controller, created on first use; null before the Application exists. */
    static synchronized BlurEnabledController get() {
        if (sInstance == null) {
            Application app = ActivityThread.currentApplication();
            if (app == null) {
                return null;
            }
            sInstance = new BlurEnabledController(app);
        }
        return sInstance;
    }

    /** Blur state for callers that may run before the Application exists. */
    static boolean isEnabled() {
        BlurEnabledController c = get();
        return c != null && c.mBlurEnabled;
    }

    private BlurEnabledController(Context context) {
        mContext = context;
        final PowerManager pm = context.getSystemService(PowerManager.class);
        final Handler main = new Handler(Looper.getMainLooper());

        IntentFilter filter = new IntentFilter(PowerManager.ACTION_POWER_SAVE_MODE_CHANGED);
        context.registerReceiver(new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent intent) {
                if (PowerManager.ACTION_POWER_SAVE_MODE_CHANGED.equals(intent.getAction())) {
                    mInPowerSaveMode = pm != null && pm.isPowerSaveMode();
                    updateBlurEnabled();
                }
            }
        }, filter, null, main, Context.RECEIVER_EXPORTED);
        mInPowerSaveMode = pm != null && pm.isPowerSaveMode();

        context.getContentResolver().registerContentObserver(
                Settings.Global.getUriFor(Settings.Global.DISABLE_WINDOW_BLURS), false,
                new ContentObserver(main) {
                    @Override
                    public void onChange(boolean selfChange) {
                        mBlurDisabledSetting = readBlurDisabledSetting();
                        updateBlurEnabled();
                    }
                });
        mBlurDisabledSetting = readBlurDisabledSetting();

        if (pm != null) {
            pm.addThermalStatusListener(context.getMainExecutor(), status -> {
                mDisabledByThermal = status >= THERMAL_STATUS_SEVERE;
                updateBlurEnabled();
            });
            mDisabledByThermal = pm.getCurrentThermalStatus() >= THERMAL_STATUS_SEVERE;
        }

        updateBlurEnabled();
        AdapterLog.i(TAG, "created: supported=" + CROSS_WINDOW_BLUR_SUPPORTED + " enabled=" + mBlurEnabled
                + " disabledSetting=" + mBlurDisabledSetting + " powerSave=" + mInPowerSaveMode
                + " thermal=" + mDisabledByThermal);
    }

    boolean register(ICrossWindowBlurEnabledListener listener) {
        if (listener == null) return false;
        mListeners.register(listener);
        return mBlurEnabled;
    }

    void unregister(ICrossWindowBlurEnabledListener listener) {
        if (listener == null) return;
        mListeners.unregister(listener);
    }

    private void updateBlurEnabled() {
        final boolean newEnabled;
        synchronized (mLock) {
            newEnabled = CROSS_WINDOW_BLUR_SUPPORTED && !mBlurDisabledSetting
                    && !mInPowerSaveMode && !mTunnelModeEnabled && !mDisabledByThermal;
            if (mBlurEnabled == newEnabled) {
                return;
            }
            mBlurEnabled = newEnabled;
            int i = mListeners.beginBroadcast();
            while (i > 0) {
                i--;
                try {
                    mListeners.getBroadcastItem(i).onCrossWindowBlurEnabledChanged(newEnabled);
                } catch (RemoteException e) {
                    // dead listener: RemoteCallbackList drops it
                }
            }
            mListeners.finishBroadcast();
        }
        AdapterLog.i(TAG, "cross-window blur " + (newEnabled ? "enabled" : "disabled"));
        WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
        if (wsa != null) {
            wsa.onBlurEnabledChanged();
        }
    }

    private boolean readBlurDisabledSetting() {
        return Settings.Global.getInt(mContext.getContentResolver(),
                Settings.Global.DISABLE_WINDOW_BLURS, 0) == 1;
    }
}
