package adapter.graphics;

import adapter.core.AdapterLog;
import android.app.ActivityThread;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.SharedMemory;
import android.system.ErrnoException;
import android.view.IGraphicsStats;
import android.view.IGraphicsStatsCallback;

import java.io.IOException;

/**
 * In-process AOSP 17 {@link IGraphicsStats} adapter for {@code "graphicsstats"}.
 *
 * <p>Validates own-package caller identity and non-null callback, then hands
 * {@code HardwareRenderer} a duplicate FD backed by a single process-local 4 KiB
 * {@link SharedMemory} region (eliminating the unconditional {@code pfd.getFd()}
 * {@code NullPointerException} in {@code HardwareRenderer$ProcessInitializer} on
 * every HWUI app startup without leaking FDs; cross-process dumpsys aggregation
 * remains in-process only).
 */
public final class GraphicsStatsAdapter extends IGraphicsStats.Stub {
    private static final String TAG = "GraphicsStatsAdapter";
    private static volatile GraphicsStatsAdapter sInstance;

    private final Object mBufferLock = new Object();
    private SharedMemory mProcessBuffer;
    private volatile boolean mLoggedPartial;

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
        synchronized (mBufferLock) {
            try {
                if (mProcessBuffer == null) {
                    mProcessBuffer = SharedMemory.create(
                            GraphicsStatsLogic.bufferNameForPid(Process.myPid()),
                            GraphicsStatsLogic.BUFFER_SIZE_BYTES);
                }
                return ParcelFileDescriptor.dup(mProcessBuffer.getFileDescriptor());
            } catch (ErrnoException | IOException | RuntimeException e) {
                if (!mLoggedPartial) {
                    mLoggedPartial = true;
                    AdapterLog.partial(TAG, "requestBufferForProcess: SharedMemory unavailable ("
                            + e + ") -> null");
                }
                return null;
            }
        }
    }
}
