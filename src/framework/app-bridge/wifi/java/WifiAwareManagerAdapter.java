/*
 * WifiAwareManagerAdapter.java
 *
 * Route B in-process adapter for Context.WIFI_AWARE_SERVICE ("wifiaware").
 * Serves an honest Wi-Fi Aware unavailable baseline: safe queries return
 * false/null, async callbacks resolve immediately (onConnectFail / empty list /
 * false) without hanging, and privileged NAN configuration APIs fail closed.
 */
package adapter.wifi;

import android.app.ActivityThread;
import android.net.wifi.IBooleanListener;
import android.net.wifi.IIntegerListener;
import android.net.wifi.IListListener;
import android.net.wifi.aware.AwareDataPathRequest;
import android.net.wifi.aware.AwareParams;
import android.net.wifi.aware.AwareResources;
import android.net.wifi.aware.Characteristics;
import android.net.wifi.aware.ConfigRequest;
import android.net.wifi.aware.IWifiAwareDiscoverySessionCallback;
import android.net.wifi.aware.IWifiAwareEventCallback;
import android.net.wifi.aware.IWifiAwareMacAddressProvider;
import android.net.wifi.aware.IWifiAwareManager;
import android.net.wifi.aware.PublishConfig;
import android.net.wifi.aware.SubscribeConfig;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.concurrent.atomic.AtomicBoolean;

public final class WifiAwareManagerAdapter extends IWifiAwareManager.Stub {
    private static final String TAG = "OH_WifiAware";
    private static final WifiAwareManagerAdapter INSTANCE = new WifiAwareManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private WifiAwareManagerAdapter() {}

    public static WifiAwareManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG, "wifiaware: honest Wi-Fi Aware unavailable baseline");
        }
    }

    private static String myPackage() {
        return ActivityThread.currentPackageName();
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("WifiAwareManager." + method + " requires system privilege");
    }

    @Override
    public boolean isUsageEnabled() throws RemoteException {
        logDeferredOnce();
        return WifiAwareLogic.isUsageEnabled();
    }

    @Override
    public Characteristics getCharacteristics() throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public AwareResources getAvailableAwareResources() throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public boolean isDeviceAttached() throws RemoteException {
        logDeferredOnce();
        return WifiAwareLogic.isDeviceAttached();
    }

    @Override
    public void enableInstantCommunicationMode(String callingPackage, boolean enable)
            throws RemoteException {
        throw denySystemOnly("enableInstantCommunicationMode");
    }

    @Override
    public boolean isInstantCommunicationModeEnabled() throws RemoteException {
        logDeferredOnce();
        return WifiAwareLogic.isInstantCommunicationModeEnabled();
    }

    @Override
    public boolean isSetChannelOnDataPathSupported() throws RemoteException {
        logDeferredOnce();
        return WifiAwareLogic.isSetChannelOnDataPathSupported();
    }

    @Override
    public void setAwareParams(AwareParams params) throws RemoteException {
        throw denySystemOnly("setAwareParams");
    }

    @Override
    public void resetPairedDevices(String callingPackage) throws RemoteException {
        WifiAwareLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void removePairedDevice(String callingPackage, String alias) throws RemoteException {
        WifiAwareLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void getPairedDevices(String callingPackage, IListListener resultsCallback)
            throws RemoteException {
        WifiAwareLogic.checkOwnPackage(callingPackage, myPackage());
        WifiAwareLogic.checkNonNull(resultsCallback, "resultsCallback");
        logDeferredOnce();
        resultsCallback.onResult(new ArrayList<>());
    }

    @Override
    public void setOpportunisticModeEnabled(String callingPackage, boolean enable)
            throws RemoteException {
        WifiAwareLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void isOpportunisticModeEnabled(String callingPackage, IBooleanListener resultsCallback)
            throws RemoteException {
        WifiAwareLogic.checkOwnPackage(callingPackage, myPackage());
        WifiAwareLogic.checkNonNull(resultsCallback, "resultsCallback");
        logDeferredOnce();
        resultsCallback.onResult(false);
    }

    @Override
    public void connect(
            IBinder binder,
            String callingPackage,
            String callingFeatureId,
            IWifiAwareEventCallback callback,
            ConfigRequest configRequest,
            boolean notifyOnIdentityChanged,
            Bundle extras,
            boolean forOffloading) throws RemoteException {
        WifiAwareLogic.checkOwnPackage(callingPackage, myPackage());
        WifiAwareLogic.checkNonNull(callback, "callback");
        logDeferredOnce();
        callback.onConnectFail(WifiAwareLogic.CONNECT_FAIL_REASON_UNAVAILABLE);
    }

    @Override
    public void disconnect(int clientId, IBinder binder) throws RemoteException {
        // No active session.
    }

    @Override
    public void setMasterPreference(int clientId, IBinder binder, int mp) throws RemoteException {
        throw denySystemOnly("setMasterPreference");
    }

    @Override
    public void getMasterPreference(int clientId, IBinder binder, IIntegerListener resultsCallback)
            throws RemoteException {
        WifiAwareLogic.checkNonNull(resultsCallback, "resultsCallback");
        logDeferredOnce();
        resultsCallback.onResult(0);
    }

    @Override
    public void publish(
            String callingPackage,
            String callingFeatureId,
            int clientId,
            PublishConfig publishConfig,
            IWifiAwareDiscoverySessionCallback callback,
            Bundle extras) throws RemoteException {
        WifiAwareLogic.checkOwnPackage(callingPackage, myPackage());
        WifiAwareLogic.checkNonNull(callback, "callback");
        logDeferredOnce();
        callback.onSessionConfigFail(WifiAwareLogic.CONNECT_FAIL_REASON_UNAVAILABLE);
    }

    @Override
    public void subscribe(
            String callingPackage,
            String callingFeatureId,
            int clientId,
            SubscribeConfig subscribeConfig,
            IWifiAwareDiscoverySessionCallback callback,
            Bundle extras) throws RemoteException {
        WifiAwareLogic.checkOwnPackage(callingPackage, myPackage());
        WifiAwareLogic.checkNonNull(callback, "callback");
        logDeferredOnce();
        callback.onSessionConfigFail(WifiAwareLogic.CONNECT_FAIL_REASON_UNAVAILABLE);
    }

    @Override
    public void updatePublish(int clientId, int discoverySessionId, PublishConfig publishConfig)
            throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void updateSubscribe(
            int clientId, int discoverySessionId, SubscribeConfig subscribeConfig)
            throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void sendMessage(
            int clientId,
            int discoverySessionId,
            int peerId,
            byte[] message,
            int messageId,
            int retryCount) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void terminateSession(int clientId, int discoverySessionId) throws RemoteException {
        // No active session.
    }

    @Override
    public void initiateNanPairingSetupRequest(
            int clientId,
            int sessionId,
            int peerId,
            String password,
            String alias,
            int cipherSuite) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void responseNanPairingSetupRequest(
            int clientId,
            int sessionId,
            int peerId,
            int requestId,
            String password,
            String alias,
            boolean accept,
            int cipherSuite) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void initiateBootStrappingSetupRequest(
            int clientId, int sessionId, int peerId, int method, byte[] cookie)
            throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void suspend(int clientId, int sessionId) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void resume(int clientId, int sessionId) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void requestMacAddresses(
            int uid, int[] peerIds, IWifiAwareMacAddressProvider callback) throws RemoteException {
        throw denySystemOnly("requestMacAddresses");
    }

    @Override
    public void requestDataPath(
            int clientId, int sessionId, int peerId, AwareDataPathRequest request)
            throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void respondToDataPath(
            int clientId, int sessionId, int peerId, AwareDataPathRequest request, boolean accept)
            throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void releaseDataPath(int clientId, int sessionId, int peerId) throws RemoteException {
        // No active data path.
    }
}
