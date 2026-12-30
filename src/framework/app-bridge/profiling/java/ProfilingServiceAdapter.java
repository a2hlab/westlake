package adapter.profiling;

import adapter.core.AdapterLog;
import android.app.ActivityThread;
import android.os.Binder;
import android.os.Bundle;
import android.os.IProfilingAnomalyCallback;
import android.os.IProfilingResultCallback;
import android.os.IProfilingService;
import android.os.IProfilingTriggerCallback;
import android.os.ParcelFileDescriptor;
import android.os.ProfilingTriggerValueParcel;
import android.os.RemoteException;

import java.io.IOException;
import java.util.List;

/**
 * In-process AOSP 17 {@link IProfilingService} adapter for {@code "profiling_service"}.
 */
public final class ProfilingServiceAdapter extends IProfilingService.Stub {
    private static final String TAG = "ProfilingServiceAdapter";
    private static volatile ProfilingServiceAdapter sInstance;

    private volatile IProfilingResultCallback mGeneralCallback;
    private volatile IProfilingResultCallback mResultsCallback;

    public static ProfilingServiceAdapter getInstance() {
        ProfilingServiceAdapter inst = sInstance;
        if (inst == null) {
            synchronized (ProfilingServiceAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new ProfilingServiceAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private ProfilingServiceAdapter() {}

    private static String ownPackage() {
        return ActivityThread.currentPackageName();
    }

    @Override
    public void requestProfiling(int profilingType, Bundle params, String tag,
            long keyMostSigBits, long keyLeastSigBits, String packageName) {
        ProfilingLogic.requireOwnPackage(packageName, ownPackage());
        IProfilingResultCallback cb = mResultsCallback != null ? mResultsCallback : mGeneralCallback;
        if (cb != null) {
            try {
                cb.sendResult(null, keyMostSigBits, keyLeastSigBits,
                        ProfilingLogic.ERROR_UNKNOWN, tag, "Profiling unavailable on OHOS", 0);
            } catch (RemoteException ignored) {
            }
        }
    }

    @Override
    public void registerResultsCallback(boolean isGeneralCallback,
            IProfilingResultCallback callback) {
        if (isGeneralCallback) {
            mGeneralCallback = callback;
        } else {
            mResultsCallback = callback;
        }
    }

    @Override
    public void generalListenerAdded() {
        // Honest no-op: no pending buffered traces exist.
    }

    @Override
    public void requestCancel(long keyMostSigBits, long keyLeastSigBits) {
        // Honest no-op: no active profiling session exists.
    }

    @Override
    public void receiveFileDescriptor(ParcelFileDescriptor fileDescriptor,
            long keyMostSigBits, long keyLeastSigBits) {
        if (fileDescriptor != null) {
            try {
                fileDescriptor.close();
            } catch (IOException ignored) {
            }
        }
    }

    @Override
    public void addProfilingTriggers(List<ProfilingTriggerValueParcel> triggers,
            String packageName) {
        ProfilingLogic.requireOwnPackage(packageName, ownPackage());
    }

    @Override
    public void removeProfilingTriggers(int[] triggers, String packageName) {
        ProfilingLogic.requireOwnPackage(packageName, ownPackage());
    }

    @Override
    public void addAllProfilingTriggers(String packageName) {
        ProfilingLogic.requireOwnPackage(packageName, ownPackage());
    }

    @Override
    public void clearProfilingTriggers(String packageName) {
        ProfilingLogic.requireOwnPackage(packageName, ownPackage());
    }

    @Override
    public void processTrigger(int uid, String packageName, int triggerType, String tag,
            IProfilingTriggerCallback callback) {
        throw AdapterLog.systemOnly(TAG, "processTrigger");
    }

    @Override
    public void stopActiveProfiling(int uid, String packageName, int triggerType) {
        throw AdapterLog.systemOnly(TAG, "stopActiveProfiling");
    }

    @Override
    public void registerAnomalyCallback(IProfilingAnomalyCallback callbacks) {
        throw AdapterLog.systemOnly(TAG, "registerAnomalyCallback");
    }

    @Override
    public boolean isTriggerRegistered(int uid, String packageName, int triggerType) {
        ProfilingLogic.requireOwnUidAndPackage(uid, Binder.getCallingUid(),
                packageName, ownPackage());
        return false;
    }

    @Override
    public void sendAnomalyProfile(long keyMostSigBits, long keyLeastSigBits, int uid,
            String packageName, int triggerType, String tag, String resultFileName) {
        throw AdapterLog.systemOnly(TAG, "sendAnomalyProfile");
    }

    @Override
    public void collectAnomalyProfile(long keyMostSigBits, long keyLeastSigBits, int uid,
            String packageName, int profilingType, int triggerType,
            boolean returnToAnomalyDetectorOnly, String tag, Bundle params) {
        throw AdapterLog.systemOnly(TAG, "collectAnomalyProfile");
    }

    @Override
    public void notifyResultDelivered(long keyMostSigBits, long keyLeastSigBits) {
        // Honest no-op.
    }
}
