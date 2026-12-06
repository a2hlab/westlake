/*
 * BatteryStatsAdapter.java
 *
 * IBatteryStats for the "batterystats" service (R-ADP-073), served in the app process.  AOSP serves it from
 * BatteryStatsService in system_server; SystemServiceRegistry's BATTERY_SERVICE fetcher (:606) needs it (and
 * "batteryproperties") or getSystemService(BATTERY_SERVICE) is null (inDriver, tencent.mm).
 *
 * Every AIDL method is overridden (tool/tests/host_battery_test.py audits it against
 * frameworks/base android-17.0.0_r1 core/java/com/android/internal/app/IBatteryStats.aidl):
 *  - the 92 @EnforcePermission methods enforce as the AIDL stub does (PermissionEnforcer.checkPermission for the
 *    calling pid / uid; "Access denied, requires: <perm>" / "...anyOf={...}").  An app never holds these
 *    (UPDATE_DEVICE_STATS, BATTERY_STATS, DEVICE_POWER, POWER_SAVER, NETWORK_STACK: signature / privileged), so a
 *    two-way call throws AOSP's SecurityException; a oneway call returns (in AOSP the exception stays in
 *    system_server).  With the permission there is nothing to record here: the call is a no-op;
 *  - the seven others as BatteryStatsService: noteWakeupSensorEvent (system uid only), isCharging (from OH's
 *    battery state, BatteryState), computeBatteryTimeRemaining / computeChargeTimeRemaining (-1: no history),
 *    takeUidSnapshot / takeUidSnapshots / takeUidSnapshotsAsync (the caller's own uid without BATTERY_STATS; an
 *    empty uid HealthStats -- getHealthStatsForUidLocked for a uid with no recorded stats).
 */
package adapter.battery;

import adapter.core.AdapterLog;

import android.app.ActivityThread;
import android.bluetooth.BluetoothActivityEnergyInfo;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.BatteryUsageStats;
import android.os.BatteryUsageStatsQuery;
import android.os.Binder;
import android.os.BluetoothBatteryStats;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.RemoteException;
import android.os.ResultReceiver;
import android.os.WakeLockStats;
import android.os.WorkSource;
import android.os.connectivity.CellularBatteryStats;
import android.os.connectivity.GpsBatteryStats;
import android.os.connectivity.WifiActivityEnergyInfo;
import android.os.connectivity.WifiBatteryStats;
import android.os.health.HealthStatsParceler;
import android.os.health.HealthStatsWriter;
import android.os.health.UidHealthStats;
import android.telephony.DataConnectionRealTimeInfo;
import android.telephony.ModemActivityInfo;
import android.telephony.SignalStrength;

import com.android.internal.app.IBatteryStats;

import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class BatteryStatsAdapter extends IBatteryStats.Stub implements IBatteryStats {

    private static volatile BatteryStatsAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract (it calls getInstance() reflectively). */
    public static BatteryStatsAdapter getInstance() {
        if (sInstance == null) {
            synchronized (BatteryStatsAdapter.class) {
                if (sInstance == null) {
                    sInstance = new BatteryStatsAdapter();
                }
            }
        }
        return sInstance;
    }
    private static final String TAG = "OH_BatteryStats";
    static final String BATTERY_STATS = "android.permission.BATTERY_STATS";

    /** Whether the calling pid / uid holds the permission (what PermissionEnforcer asks). */
    static boolean granted(String permission) {
        Context ctx = ActivityThread.currentApplication();
        return ctx != null && ctx.checkPermission(permission, Binder.getCallingPid(), Binder.getCallingUid())
                == PackageManager.PERMISSION_GRANTED;
    }

    /** @EnforcePermission(permission): true when granted (the no-op call proceeds). */
    private static boolean enforce(String method, boolean oneway, String permission) {
        if (granted(permission)) return true;
        return deny(method, oneway, BatteryLogic.accessDenied(permission));
    }

    /** @EnforcePermission(anyOf = {...}). */
    private static boolean enforceAnyOf(String method, boolean oneway, String... permissions) {
        for (String p : permissions) {
            if (granted(p)) return true;
        }
        return deny(method, oneway, BatteryLogic.accessDeniedAnyOf(permissions));
    }

    private static boolean deny(String method, boolean oneway, String message) {
        if (oneway) {   // AOSP: thrown in system_server, never seen by the oneway caller
            AdapterLog.d(TAG, method + ": " + message + " (oneway: dropped)");
            return false;
        }
        throw new SecurityException(message);
    }

    // ---- the seven methods without @EnforcePermission (BatteryStatsService) ----

    @Override
    public void noteWakeupSensorEvent(long elapsedNanos, int uid, int handle) throws RemoteException {
        final int callingUid = Binder.getCallingUid();
        if (callingUid != Process.SYSTEM_UID) {
            throw new SecurityException("Calling uid " + callingUid + " is not system uid");
        }
    }

    @Override
    public boolean isCharging() throws RemoteException {
        return BatteryLogic.isCharging(BatteryState.current());
    }

    @Override
    public long computeBatteryTimeRemaining() throws RemoteException {
        BatteryState.partialOnce("timeRemaining", "computeBatteryTimeRemaining / computeChargeTimeRemaining -> -1 "
                + "(unknown: no discharge / charge history here)");
        return BatteryLogic.timeRemaining();
    }

    @Override
    public long computeChargeTimeRemaining() throws RemoteException {
        BatteryState.partialOnce("timeRemaining", "computeBatteryTimeRemaining / computeChargeTimeRemaining -> -1 "
                + "(unknown: no discharge / charge history here)");
        return BatteryLogic.timeRemaining();
    }

    /** getHealthStatsForUidLocked for a uid with no recorded stats: an empty uid HealthStats. */
    private static HealthStatsParceler emptyUidStats() {
        BatteryState.partialOnce("uidSnapshot", "takeUidSnapshot*: no per-uid battery accounting here -> empty "
                + "uid HealthStats");
        return new HealthStatsParceler(new HealthStatsWriter(UidHealthStats.CONSTANTS));
    }

    /** enforceCallingOrSelfPermission(BATTERY_STATS, null) as ContextImpl words it. */
    private static void enforceBatteryStatsCallingOrSelf() {
        if (!granted(BATTERY_STATS)) {
            throw new SecurityException(BatteryLogic.neitherUserNorProcess(Binder.getCallingUid(), BATTERY_STATS));
        }
    }

    @Override
    public HealthStatsParceler takeUidSnapshot(int requestUid) throws RemoteException {
        if (requestUid != Binder.getCallingUid()) enforceBatteryStatsCallingOrSelf();
        return emptyUidStats();
    }

    @Override
    public HealthStatsParceler[] takeUidSnapshots(int[] requestUids) throws RemoteException {
        if (!BatteryLogic.onlyCaller(requestUids, Binder.getCallingUid())) enforceBatteryStatsCallingOrSelf();
        HealthStatsParceler[] out = new HealthStatsParceler[requestUids.length];
        for (int i = 0; i < out.length; i++) out[i] = emptyUidStats();
        return out;
    }

    @Override
    public void takeUidSnapshotsAsync(int[] requestUids, ResultReceiver resultReceiver) throws RemoteException {
        if (!BatteryLogic.onlyCaller(requestUids, Binder.getCallingUid())) {
            try {
                enforceBatteryStatsCallingOrSelf();
            } catch (SecurityException ex) {
                resultReceiver.send(IBatteryStats.RESULT_SECURITY_EXCEPTION,
                        Bundle.forPair(IBatteryStats.KEY_EXCEPTION_MESSAGE, ex.getMessage()));
                return;
            }
        }
        HealthStatsParceler[] results = new HealthStatsParceler[requestUids.length];
        for (int i = 0; i < results.length; i++) results[i] = emptyUidStats();
        Bundle resultData = new Bundle(1);
        resultData.putParcelableArray(IBatteryStats.KEY_UID_SNAPSHOTS, results);
        resultReceiver.send(IBatteryStats.RESULT_OK, resultData);
    }

    // ---- the @EnforcePermission methods (generated from IBatteryStats.aidl) ----

    @Override
    public void noteStartSensor(int uid, int sensor) throws RemoteException {
        enforce("noteStartSensor", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStopSensor(int uid, int sensor) throws RemoteException {
        enforce("noteStopSensor", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStartVideo(int uid) throws RemoteException {
        enforce("noteStartVideo", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStopVideo(int uid) throws RemoteException {
        enforce("noteStopVideo", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStartAudio(int uid) throws RemoteException {
        enforce("noteStartAudio", true, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStopAudio(int uid) throws RemoteException {
        enforce("noteStopAudio", true, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteResetVideo() throws RemoteException {
        enforce("noteResetVideo", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteResetAudio() throws RemoteException {
        enforce("noteResetAudio", true, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteFlashlightOn(int uid) throws RemoteException {
        enforce("noteFlashlightOn", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteFlashlightOff(int uid) throws RemoteException {
        enforce("noteFlashlightOff", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStartCamera(int uid) throws RemoteException {
        enforce("noteStartCamera", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStopCamera(int uid) throws RemoteException {
        enforce("noteStopCamera", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteResetCamera() throws RemoteException {
        enforce("noteResetCamera", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteResetFlashlight() throws RemoteException {
        enforce("noteResetFlashlight", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public List<BatteryUsageStats> getBatteryUsageStats(List<BatteryUsageStatsQuery> queries) throws RemoteException {
        enforce("getBatteryUsageStats", false, "android.permission.BATTERY_STATS");
        return null;
    }

    @Override
    public long computeBatteryScreenOffRealtimeMs() throws RemoteException {
        enforce("computeBatteryScreenOffRealtimeMs", false, "android.permission.BATTERY_STATS");
        return 0;
    }

    @Override
    public long getScreenOffDischargeMah() throws RemoteException {
        enforce("getScreenOffDischargeMah", false, "android.permission.BATTERY_STATS");
        return 0;
    }

    @Override
    public void noteEvent(int code, String name, int uid) throws RemoteException {
        enforce("noteEvent", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteSyncStart(String name, int uid) throws RemoteException {
        enforce("noteSyncStart", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteSyncFinish(String name, int uid) throws RemoteException {
        enforce("noteSyncFinish", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteJobStart(String name, int uid) throws RemoteException {
        enforce("noteJobStart", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteJobFinish(String name, int uid, int stopReason) throws RemoteException {
        enforce("noteJobFinish", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStartWakelock(int uid, int pid, String name, String historyName, int type, boolean unimportantForLogging) throws RemoteException {
        enforce("noteStartWakelock", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStopWakelock(int uid, int pid, String name, String historyName, int type) throws RemoteException {
        enforce("noteStopWakelock", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStartWakelockFromSource(WorkSource ws, int pid, String name, String historyName, int type, boolean unimportantForLogging) throws RemoteException {
        enforce("noteStartWakelockFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteChangeWakelockFromSource(WorkSource ws, int pid, String name, String histyoryName, int type, WorkSource newWs, int newPid, String newName, String newHistoryName, int newType, boolean newUnimportantForLogging) throws RemoteException {
        enforce("noteChangeWakelockFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteStopWakelockFromSource(WorkSource ws, int pid, String name, String historyName, int type) throws RemoteException {
        enforce("noteStopWakelockFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteLongPartialWakelockStart(String name, String historyName, int uid) throws RemoteException {
        enforce("noteLongPartialWakelockStart", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteLongPartialWakelockStartFromSource(String name, String historyName, WorkSource workSource) throws RemoteException {
        enforce("noteLongPartialWakelockStartFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteLongPartialWakelockFinish(String name, String historyName, int uid) throws RemoteException {
        enforce("noteLongPartialWakelockFinish", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteLongPartialWakelockFinishFromSource(String name, String historyName, WorkSource workSource) throws RemoteException {
        enforce("noteLongPartialWakelockFinishFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteVibratorOn(int uid, long durationMillis) throws RemoteException {
        enforce("noteVibratorOn", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteVibratorOff(int uid) throws RemoteException {
        enforce("noteVibratorOff", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteGpsChanged(WorkSource oldSource, WorkSource newSource) throws RemoteException {
        enforce("noteGpsChanged", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteGpsSignalQuality(int signalLevel) throws RemoteException {
        enforce("noteGpsSignalQuality", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteScreenState(int displayId, int state, int reason) throws RemoteException {
        enforce("noteScreenState", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteScreenBrightness(int displayId, int brightness) throws RemoteException {
        enforce("noteScreenBrightness", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteUserActivity(int uid, int event) throws RemoteException {
        enforce("noteUserActivity", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWakeUp(String reason, int reasonUid) throws RemoteException {
        enforce("noteWakeUp", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteInteractive(boolean interactive) throws RemoteException {
        enforce("noteInteractive", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteConnectivityChanged(int type, String extra) throws RemoteException {
        enforce("noteConnectivityChanged", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteMobileRadioPowerState(int powerState, long timestampNs, int uid) throws RemoteException {
        enforce("noteMobileRadioPowerState", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void notePhoneOn() throws RemoteException {
        enforce("notePhoneOn", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void notePhoneOff() throws RemoteException {
        enforce("notePhoneOff", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void notePhoneSignalStrength(SignalStrength signalStrength) throws RemoteException {
        enforce("notePhoneSignalStrength", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void notePhoneDataConnectionState(int dataType, boolean hasData, int serviceType, int nrState, int nrFrequency) throws RemoteException {
        enforce("notePhoneDataConnectionState", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void notePhoneState(int phoneState) throws RemoteException {
        enforce("notePhoneState", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiOn() throws RemoteException {
        enforce("noteWifiOn", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiOff() throws RemoteException {
        enforce("noteWifiOff", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiRunning(WorkSource ws) throws RemoteException {
        enforce("noteWifiRunning", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiRunningChanged(WorkSource oldWs, WorkSource newWs) throws RemoteException {
        enforce("noteWifiRunningChanged", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiStopped(WorkSource ws) throws RemoteException {
        enforce("noteWifiStopped", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiState(int wifiState, String accessPoint) throws RemoteException {
        enforce("noteWifiState", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiSupplicantStateChanged(int supplState, boolean failedAuth) throws RemoteException {
        enforce("noteWifiSupplicantStateChanged", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiRssiChanged(int newRssi) throws RemoteException {
        enforce("noteWifiRssiChanged", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteFullWifiLockAcquired(int uid) throws RemoteException {
        enforce("noteFullWifiLockAcquired", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteFullWifiLockReleased(int uid) throws RemoteException {
        enforce("noteFullWifiLockReleased", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiScanStarted(int uid) throws RemoteException {
        enforce("noteWifiScanStarted", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiScanStopped(int uid) throws RemoteException {
        enforce("noteWifiScanStopped", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiMulticastEnabled(int uid) throws RemoteException {
        enforce("noteWifiMulticastEnabled", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiMulticastDisabled(int uid) throws RemoteException {
        enforce("noteWifiMulticastDisabled", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteFullWifiLockAcquiredFromSource(WorkSource ws) throws RemoteException {
        enforce("noteFullWifiLockAcquiredFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteFullWifiLockReleasedFromSource(WorkSource ws) throws RemoteException {
        enforce("noteFullWifiLockReleasedFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiScanStartedFromSource(WorkSource ws) throws RemoteException {
        enforce("noteWifiScanStartedFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiScanStoppedFromSource(WorkSource ws) throws RemoteException {
        enforce("noteWifiScanStoppedFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiBatchedScanStartedFromSource(WorkSource ws, int csph) throws RemoteException {
        enforce("noteWifiBatchedScanStartedFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiBatchedScanStoppedFromSource(WorkSource ws) throws RemoteException {
        enforce("noteWifiBatchedScanStoppedFromSource", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiRadioPowerState(int powerState, long timestampNs, int uid) throws RemoteException {
        enforce("noteWifiRadioPowerState", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteNetworkInterfaceForTransports(String iface, int[] transportTypes) throws RemoteException {
        enforceAnyOf("noteNetworkInterfaceForTransports", false, "android.permission.NETWORK_STACK", "android.net.NetworkStack.PERMISSION_MAINLINE_NETWORK_STACK");
    }

    @Override
    public void noteNetworkStatsEnabled() throws RemoteException {
        enforce("noteNetworkStatsEnabled", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteDeviceIdleMode(int mode, String activeReason, int activeUid) throws RemoteException {
        enforce("noteDeviceIdleMode", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void setBatteryState(int status, int health, int plugType, int level, int temp, int volt, int chargeUAh, int chargeFullUAh, long chargeTimeToFullSeconds) throws RemoteException {
        enforce("setBatteryState", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public long getAwakeTimeBattery() throws RemoteException {
        enforce("getAwakeTimeBattery", false, "android.permission.BATTERY_STATS");
        return 0;
    }

    @Override
    public long getAwakeTimePlugged() throws RemoteException {
        enforce("getAwakeTimePlugged", false, "android.permission.BATTERY_STATS");
        return 0;
    }

    @Override
    public void noteBleScanStarted(WorkSource ws, boolean isUnoptimized) throws RemoteException {
        enforce("noteBleScanStarted", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteBleScanStopped(WorkSource ws, boolean isUnoptimized) throws RemoteException {
        enforce("noteBleScanStopped", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteBleScanReset() throws RemoteException {
        enforce("noteBleScanReset", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteBleScanResults(WorkSource ws, int numNewResults) throws RemoteException {
        enforce("noteBleScanResults", false, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public CellularBatteryStats getCellularBatteryStats() throws RemoteException {
        enforceAnyOf("getCellularBatteryStats", false, "android.permission.UPDATE_DEVICE_STATS", "android.permission.BATTERY_STATS");
        return null;
    }

    @Override
    public WifiBatteryStats getWifiBatteryStats() throws RemoteException {
        enforceAnyOf("getWifiBatteryStats", false, "android.permission.UPDATE_DEVICE_STATS", "android.permission.BATTERY_STATS");
        return null;
    }

    @Override
    public GpsBatteryStats getGpsBatteryStats() throws RemoteException {
        enforce("getGpsBatteryStats", false, "android.permission.BATTERY_STATS");
        return null;
    }

    @Override
    public WakeLockStats getWakeLockStats() throws RemoteException {
        enforce("getWakeLockStats", false, "android.permission.BATTERY_STATS");
        return null;
    }

    @Override
    public BluetoothBatteryStats getBluetoothBatteryStats() throws RemoteException {
        enforce("getBluetoothBatteryStats", false, "android.permission.BATTERY_STATS");
        return null;
    }

    @Override
    public void noteBluetoothControllerActivity(BluetoothActivityEnergyInfo info) throws RemoteException {
        enforce("noteBluetoothControllerActivity", true, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteModemControllerActivity(ModemActivityInfo info) throws RemoteException {
        enforce("noteModemControllerActivity", true, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public void noteWifiControllerActivity(WifiActivityEnergyInfo info) throws RemoteException {
        enforce("noteWifiControllerActivity", true, "android.permission.UPDATE_DEVICE_STATS");
    }

    @Override
    public boolean setChargingStateUpdateDelayMillis(int delay) throws RemoteException {
        enforce("setChargingStateUpdateDelayMillis", false, "android.permission.POWER_SAVER");
        return false;
    }

    @Override
    public void setChargerAcOnline(boolean online, boolean forceUpdate) throws RemoteException {
        enforce("setChargerAcOnline", false, "android.permission.DEVICE_POWER");
    }

    @Override
    public void setBatteryLevel(int level, boolean forceUpdate) throws RemoteException {
        enforce("setBatteryLevel", false, "android.permission.DEVICE_POWER");
    }

    @Override
    public void unplugBattery(boolean forceUpdate) throws RemoteException {
        enforce("unplugBattery", false, "android.permission.DEVICE_POWER");
    }

    @Override
    public void resetBattery(boolean forceUpdate) throws RemoteException {
        enforce("resetBattery", false, "android.permission.DEVICE_POWER");
    }

    @Override
    public void suspendBatteryInput() throws RemoteException {
        enforce("suspendBatteryInput", false, "android.permission.DEVICE_POWER");
    }
}
