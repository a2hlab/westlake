/*
 * PowerStatsServiceAdapter.java
 *
 * Route B in-process adapter for Context.POWER_STATS_SERVICE ("powerstats").
 * Immediately resolves SystemHealthManager callbacks with an honest 0-monitor
 * baseline so callers never hang waiting for a missing powerstats binder.
 */
package adapter.powerstats;

import android.os.Bundle;
import android.os.IPowerStatsService;
import android.os.PowerMonitor;
import android.os.RemoteException;
import android.os.ResultReceiver;

import adapter.core.AdapterLog;

import java.util.concurrent.atomic.AtomicBoolean;

public final class PowerStatsServiceAdapter extends IPowerStatsService.Stub {
    private static final String TAG = "OH_PowerStats";
    private static final PowerStatsServiceAdapter INSTANCE = new PowerStatsServiceAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private PowerStatsServiceAdapter() {}

    public static PowerStatsServiceAdapter getInstance() {
        return INSTANCE;
    }

    private static void logNoEquivOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.noEquiv(TAG, "powerstats: honest 0-PowerMonitor baseline (no OH ODPM rail HAL)");
        }
    }

    @Override
    public void getSupportedPowerMonitors(ResultReceiver resultReceiver) throws RemoteException {
        PowerStatsLogic.validateReceiver(resultReceiver);
        logNoEquivOnce();
        Bundle data = new Bundle();
        data.putParcelableArray(IPowerStatsService.KEY_MONITORS, new PowerMonitor[0]);
        resultReceiver.send(PowerStatsLogic.RESULT_SUCCESS, data);
    }

    @Override
    public void getPowerMonitorReadings(int[] powerMonitorIndices, ResultReceiver resultReceiver)
            throws RemoteException {
        PowerStatsLogic.validateReceiver(resultReceiver);
        logNoEquivOnce();
        resultReceiver.send(PowerStatsLogic.resultCodeForReadings(powerMonitorIndices), null);
    }
}
