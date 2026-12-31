/*
 * HintManagerAdapter.java
 *
 * Route B in-process adapter for Context.PERFORMANCE_HINT_SERVICE
 * ("performance_hint"). Answers AOSP 17 PerformanceHintManager and
 * SystemHealthManager with an honest Power-HAL-hint-unavailable baseline
 * (preferredRateNanos = -1, usesSessions = false, headroom unsupported).
 */
package adapter.perfhint;

import android.hardware.power.ChannelConfig;
import android.hardware.power.CpuHeadroomResult;
import android.hardware.power.GpuHeadroomResult;
import android.hardware.power.SessionConfig;
import android.hardware.power.SupportInfo;
import android.os.CpuHeadroomParamsInternal;
import android.os.GpuHeadroomParamsInternal;
import android.os.IBinder;
import android.os.IHintManager;
import android.os.IHintSession;
import android.os.RemoteException;
import android.os.SessionCreationConfig;

import adapter.core.AdapterLog;

import java.util.concurrent.atomic.AtomicBoolean;

public final class HintManagerAdapter extends IHintManager.Stub {
    private static final String TAG = "OH_PerfHint";
    private static final HintManagerAdapter INSTANCE = new HintManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private final PerformanceHintLogic mLogic = new PerformanceHintLogic();

    private HintManagerAdapter() {}

    public static HintManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logNoEquivOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.noEquiv(TAG,
                    "performance_hint: honest Power-HAL-hint-unavailable baseline on OHOS");
        }
    }

    private static IHintManager.HintManagerClientData buildUnsupportedClientData() {
        IHintManager.HintManagerClientData data = new IHintManager.HintManagerClientData();
        data.powerHalVersion = 0;
        data.maxGraphicsPipelineThreads = 0;
        data.maxCpuHeadroomThreads = 0;
        data.preferredRateNanos = PerformanceHintLogic.PREFERRED_RATE_UNSUPPORTED;
        SupportInfo support = new SupportInfo();
        support.usesSessions = false;
        support.headroom = new SupportInfo.HeadroomSupportInfo();
        support.headroom.isCpuSupported = false;
        support.headroom.isGpuSupported = false;
        support.compositionData = new SupportInfo.CompositionDataSupportInfo();
        support.compositionData.isSupported = false;
        data.supportInfo = support;
        return data;
    }

    @Override
    public IHintManager.SessionCreationReturn createHintSessionWithConfig(
            IBinder token, int tag, SessionCreationConfig config, SessionConfig configOut)
            throws RemoteException {
        PerformanceHintLogic.validateNonNull(token, "token");
        PerformanceHintLogic.validateNonNull(config, "config");
        logNoEquivOnce();
        return null;
    }

    @Override
    public void setHintSessionThreads(IHintSession hintSession, int[] tids) throws RemoteException {
        PerformanceHintLogic.validateNonNull(hintSession, "hintSession");
        PerformanceHintLogic.validateTids(tids);
        throw new UnsupportedOperationException("Hint session unsupported on this device");
    }

    @Override
    public int[] getHintSessionThreadIds(IHintSession hintSession) throws RemoteException {
        PerformanceHintLogic.validateNonNull(hintSession, "hintSession");
        return new int[0];
    }

    @Override
    public ChannelConfig getSessionChannel(IBinder token) throws RemoteException {
        PerformanceHintLogic.validateNonNull(token, "token");
        logNoEquivOnce();
        return null;
    }

    @Override
    public void closeSessionChannel() throws RemoteException {
        // No session channel is ever opened in the unsupported baseline.
    }

    @Override
    public CpuHeadroomResult getCpuHeadroom(CpuHeadroomParamsInternal params)
            throws RemoteException {
        logNoEquivOnce();
        throw new UnsupportedOperationException("CPU headroom unsupported on this device");
    }

    @Override
    public long getCpuHeadroomMinIntervalMillis() throws RemoteException {
        logNoEquivOnce();
        return PerformanceHintLogic.HEADROOM_MIN_INTERVAL_UNSUPPORTED;
    }

    @Override
    public GpuHeadroomResult getGpuHeadroom(GpuHeadroomParamsInternal params)
            throws RemoteException {
        logNoEquivOnce();
        throw new UnsupportedOperationException("GPU headroom unsupported on this device");
    }

    @Override
    public long getGpuHeadroomMinIntervalMillis() throws RemoteException {
        logNoEquivOnce();
        return PerformanceHintLogic.HEADROOM_MIN_INTERVAL_UNSUPPORTED;
    }

    @Override
    public void passSessionManagerBinder(IBinder sessionManager) throws RemoteException {
        AdapterLog.systemOnly(TAG, "passSessionManagerBinder");
        throw new SecurityException("HintManager.passSessionManagerBinder requires system privilege");
    }

    @Override
    public IHintManager.HintManagerClientData registerClient(
            IHintManager.IHintManagerClient client) throws RemoteException {
        PerformanceHintLogic.validateNonNull(client, "client");
        logNoEquivOnce();
        mLogic.registerClient(client.asBinder() != null ? client.asBinder() : client);
        return buildUnsupportedClientData();
    }

    @Override
    public IHintManager.HintManagerClientData getClientData() throws RemoteException {
        logNoEquivOnce();
        return buildUnsupportedClientData();
    }
}
