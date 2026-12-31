/*
 * WifiRttManagerAdapter.java
 *
 * Route B in-process adapter for Context.WIFI_RTT_RANGING_SERVICE ("wifirtt").
 * Serves an honest RTT-unavailable baseline: isAvailable()=false, ranging calls
 * immediately deliver STATUS_CODE_FAIL_RTT_NOT_AVAILABLE (2) to callbacks so
 * callers never hang, and privileged proximity controls fail closed.
 */
package adapter.wifi;

import android.app.ActivityThread;
import android.net.MacAddress;
import android.net.wifi.rtt.IContinuousRangingResultCallback;
import android.net.wifi.rtt.IProximityDetectionMacAddressCallback;
import android.net.wifi.rtt.IRttCallback;
import android.net.wifi.rtt.IWifiRttManager;
import android.net.wifi.rtt.ProximityDetectionCharacteristics;
import android.net.wifi.rtt.RangingRequest;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.WorkSource;

import adapter.core.AdapterLog;

import java.util.concurrent.atomic.AtomicBoolean;

public final class WifiRttManagerAdapter extends IWifiRttManager.Stub {
    private static final String TAG = "OH_WifiRtt";
    private static final WifiRttManagerAdapter INSTANCE = new WifiRttManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private WifiRttManagerAdapter() {}

    public static WifiRttManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG, "wifirtt: honest Wi-Fi RTT unavailable baseline");
        }
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("WifiRttManager." + method + " requires system privilege");
    }

    @Override
    public boolean isAvailable() throws RemoteException {
        logDeferredOnce();
        return WifiRttLogic.isAvailable();
    }

    @Override
    public void startRanging(
            IBinder binder,
            String callingPackage,
            String callingFeatureId,
            WorkSource workSource,
            RangingRequest request,
            IRttCallback callback,
            Bundle extras) throws RemoteException {
        WifiRttLogic.checkOwnPackage(callingPackage, ActivityThread.currentPackageName());
        WifiRttLogic.checkNonNull(callback, "callback");
        logDeferredOnce();
        callback.onRangingFailure(WifiRttLogic.failureCode());
    }

    @Override
    public void cancelRanging(WorkSource workSource) throws RemoteException {
        // No active ranging request.
    }

    @Override
    public Bundle getRttCharacteristics() throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public ProximityDetectionCharacteristics getProximityDetectionCharacteristics()
            throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public void setProximityDetectionDeviceName(String deviceName) throws RemoteException {
        throw denySystemOnly("setProximityDetectionDeviceName");
    }

    @Override
    public MacAddress getProximityDetectionRandomizedMacAddress() throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public void registerProximityDetectionMacAddressCallback(
            IProximityDetectionMacAddressCallback callback) throws RemoteException {
        throw denySystemOnly("registerProximityDetectionMacAddressCallback");
    }

    @Override
    public void unregisterProximityDetectionMacAddressCallback(
            IProximityDetectionMacAddressCallback callback) throws RemoteException {
        throw denySystemOnly("unregisterProximityDetectionMacAddressCallback");
    }

    @Override
    public void startContinuousRanging(
            IBinder binder,
            String callingPackage,
            String callingFeatureId,
            WorkSource workSource,
            RangingRequest request,
            IContinuousRangingResultCallback callback) throws RemoteException {
        WifiRttLogic.checkOwnPackage(callingPackage, ActivityThread.currentPackageName());
        WifiRttLogic.checkNonNull(callback, "callback");
        logDeferredOnce();
        callback.onRangingFailure(WifiRttLogic.failureCode());
    }

    @Override
    public void stopContinuousRanging(WorkSource workSource) throws RemoteException {
        // No active continuous ranging request.
    }
}
