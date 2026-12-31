/*
 * WifiP2pManagerAdapter.java
 *
 * Route B in-process adapter for Context.WIFI_P2P_SERVICE ("wifip2p").
 * Matches WifiManagerAdapter's honest Wi-Fi-disabled baseline: returns 0L
 * supported features / null messengers, bounds listener tracking, and fails
 * closed on privileged Miracast / Wi-Fi display controls.
 */
package adapter.wifi;

import android.app.ActivityThread;
import android.net.wifi.p2p.IWifiP2pListener;
import android.net.wifi.p2p.IWifiP2pManager;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Messenger;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.concurrent.atomic.AtomicBoolean;

public final class WifiP2pManagerAdapter extends IWifiP2pManager.Stub {
    private static final String TAG = "OH_WifiP2p";
    private static final WifiP2pManagerAdapter INSTANCE = new WifiP2pManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private final WifiP2pLogic mLogic = new WifiP2pLogic();

    private WifiP2pManagerAdapter() {}

    public static WifiP2pManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG, "wifip2p: honest Wi-Fi Direct unavailable baseline");
        }
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("WifiP2pManager." + method + " requires system privilege");
    }

    @Override
    public Messenger getMessenger(IBinder binder, String packageName, Bundle extras)
            throws RemoteException {
        WifiP2pLogic.checkOwnPackage(packageName, ActivityThread.currentPackageName());
        logDeferredOnce();
        return null;
    }

    @Override
    public Messenger getP2pStateMachineMessenger() throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public void close(IBinder binder) throws RemoteException {
        // No active channel to close.
    }

    @Override
    public void setMiracastMode(int mode) throws RemoteException {
        throw denySystemOnly("setMiracastMode");
    }

    @Override
    public void checkConfigureWifiDisplayPermission() throws RemoteException {
        throw denySystemOnly("checkConfigureWifiDisplayPermission");
    }

    @Override
    public long getSupportedFeatures() throws RemoteException {
        logDeferredOnce();
        return WifiP2pLogic.getSupportedFeatures();
    }

    @Override
    public void registerWifiP2pListener(IWifiP2pListener listener, String packageName, Bundle extras)
            throws RemoteException {
        WifiP2pLogic.checkNonNull(listener, "listener");
        WifiP2pLogic.checkOwnPackage(packageName, ActivityThread.currentPackageName());
        logDeferredOnce();
        mLogic.registerListener(listener.asBinder() != null ? listener.asBinder() : listener);
    }

    @Override
    public void unregisterWifiP2pListener(IWifiP2pListener listener) throws RemoteException {
        WifiP2pLogic.checkNonNull(listener, "listener");
        mLogic.unregisterListener(listener.asBinder() != null ? listener.asBinder() : listener);
    }
}
