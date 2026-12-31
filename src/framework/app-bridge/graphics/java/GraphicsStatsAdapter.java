package adapter.graphics;

import adapter.core.AdapterLog;
import android.app.ActivityThread;
import android.os.ParcelFileDescriptor;
import android.view.IGraphicsStats;
import android.view.IGraphicsStatsCallback;

/**
 * In-process AOSP 17 {@link IGraphicsStats} adapter for {@code "graphicsstats"}.
 *
 * <p>Validates own-package caller identity and non-null callback, then returns
 * {@code null} (no shared-memory graphicsstats daemon on OHOS; {@code HardwareRenderer}
 * handles a null buffer gracefully without leaking FDs).
 */
public final class GraphicsStatsAdapter extends IGraphicsStats.Stub {
    private static final String TAG = "GraphicsStatsAdapter";
    private static volatile GraphicsStatsAdapter sInstance;
    private static volatile boolean sLoggedNoFeature;

    public static GraphicsStatsAdapter getInstance() {
        GraphicsStatsAdapter inst = sInstance;
        if (inst == null) {
            synchronized (GraphicsStatsAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new GraphicsStatsAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private GraphicsStatsAdapter() {}

    @Override
    public ParcelFileDescriptor requestBufferForProcess(String packageName,
            IGraphicsStatsCallback callback) {
        GraphicsStatsLogic.validateRequest(packageName, ActivityThread.currentPackageName(),
                callback != null);
        if (!sLoggedNoFeature) {
            sLoggedNoFeature = true;
            AdapterLog.noEquiv(TAG, "requestBufferForProcess: no graphicsstats daemon on OHOS");
        }
        return null;
    }
}
