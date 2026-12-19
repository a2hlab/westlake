/*
 * BluetoothManagerAdapter.java
 *
 * Real-routed adapter for Android's android.bluetooth.IBluetoothManager
 * ("bluetooth_manager" service, Context.BLUETOOTH_SERVICE ->
 * BluetoothManager -> BluetoothAdapter.getDefaultAdapter()).
 *
 * Without this route, ServiceManager.getService("bluetooth_manager") returned
 * null, causing BluetoothAdapter.getDefaultAdapter() to return null and crash
 * Kotlin / wear / IoT apps that call BluetoothAdapter.getDefaultAdapter()
 * without a null guard (e.g. Mi Fitness com.xiaomi.wearable).
 *
 * Uses class inheritance (extends IBluetoothManager.Stub implements
 * IBluetoothManager) per the adapter forward-bridge rule.  Reports honest
 * radio-OFF state (BluetoothAdapter.STATE_OFF = 10) until OH Bluetooth
 * (SA 1130) bridging is wired.
 */
package adapter.bluetooth;

import adapter.core.AdapterLog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.IBluetoothManager;
import android.bluetooth.IBluetoothManagerCallback;
import android.content.AttributionSource;
import android.os.IBinder;
import android.os.RemoteException;

import java.util.Set;
import java.util.concurrent.CopyOnWriteArraySet;

public final class BluetoothManagerAdapter extends IBluetoothManager.Stub
        implements IBluetoothManager {

    private static final String TAG = "OH_BluetoothAdapter";
    private static final String DEFAULT_ADDRESS = "02:00:00:00:00:00";

    private static volatile BluetoothManagerAdapter sInstance;

    private final Set<IBluetoothManagerCallback> mCallbacks = new CopyOnWriteArraySet<>();
    private volatile String mName = "OpenHarmony";
    private volatile int mSnoopMode = BT_SNOOP_LOG_MODE_DISABLED;

    public static BluetoothManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (BluetoothManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new BluetoothManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private BluetoothManagerAdapter() {
        AdapterLog.i(TAG, "BluetoothManagerAdapter instantiated (radio STATE_OFF)");
    }

    @Override
    public IBinder registerAdapter(IBluetoothManagerCallback callback) throws RemoteException {
        if (callback != null) {
            mCallbacks.add(callback);
        }
        // Radio is OFF; AOSP BluetoothAdapter holds null mService while STATE_OFF.
        return null;
    }

    @Override
    public void unregisterAdapter(IBluetoothManagerCallback callback) throws RemoteException {
        if (callback != null) {
            mCallbacks.remove(callback);
        }
    }

    @Override
    public boolean enable(AttributionSource attributionSource) throws RemoteException {
        AdapterLog.partial(TAG, "enable() -> false (OH Bluetooth radio bridge not enabled)");
        return false;
    }

    @Override
    public boolean enableNoAutoConnect(AttributionSource attributionSource) throws RemoteException {
        return false;
    }

    @Override
    public boolean disable(AttributionSource attributionSource, boolean persist) throws RemoteException {
        return true;
    }

    @Override
    public int getState() throws RemoteException {
        return BluetoothAdapter.STATE_OFF;
    }

    @Override
    public boolean isBleScanAvailable() throws RemoteException {
        return false;
    }

    @Override
    public boolean enableBle(AttributionSource attributionSource, IBinder token) throws RemoteException {
        return false;
    }

    @Override
    public boolean disableBle(AttributionSource attributionSource, IBinder token) throws RemoteException {
        return true;
    }

    @Override
    public boolean factoryReset(AttributionSource attributionSource) throws RemoteException {
        return false;
    }

    @Override
    public String getAddress(AttributionSource attributionSource) throws RemoteException {
        return DEFAULT_ADDRESS;
    }

    @Override
    public String getName(AttributionSource attributionSource) throws RemoteException {
        return mName;
    }

    @Override
    public void setName(String name, AttributionSource attributionSource) throws RemoteException {
        if (name != null && !name.isEmpty()) {
            mName = name;
        }
    }

    @Override
    public int getBtHciSnoopLogMode() throws RemoteException {
        return mSnoopMode;
    }

    @Override
    public void setBtHciSnoopLogMode(int mode) throws RemoteException {
        mSnoopMode = mode;
    }

    @Override
    public boolean isAutoOnSupported() throws RemoteException {
        return false;
    }

    @Override
    public boolean isAutoOnEnabled() throws RemoteException {
        return false;
    }

    @Override
    public void setAutoOnEnabled(boolean status) throws RemoteException {
        // Auto-on is not supported while radio bridge is off.
    }
}
