/*
 * MidiManagerAdapter.java
 *
 * Route B in-process adapter for Context.MIDI_SERVICE ("midi").
 * Honest 0-MIDI-device baseline with bounded listener tracking, immediate
 * non-blocking openDevice/openBluetoothDevice callbacks (null server), and
 * fail-closed device-server publishing APIs.
 */
package adapter.midi;

import android.bluetooth.BluetoothDevice;
import android.media.midi.IMidiDeviceListener;
import android.media.midi.IMidiDeviceOpenCallback;
import android.media.midi.IMidiDeviceServer;
import android.media.midi.IMidiManager;
import android.media.midi.MidiDeviceInfo;
import android.media.midi.MidiDeviceStatus;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.concurrent.atomic.AtomicBoolean;

public final class MidiManagerAdapter extends IMidiManager.Stub {
    private static final String TAG = "OH_Midi";
    private static final MidiManagerAdapter INSTANCE = new MidiManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);
    private static final MidiDeviceInfo[] EMPTY_DEVICES = new MidiDeviceInfo[0];

    private final MidiLogic<IMidiDeviceListener> mLogic = new MidiLogic<>();

    private MidiManagerAdapter() {}

    public static MidiManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG, "midi: 0 MIDI hardware devices attached (MIDI bridge deferred)");
        }
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("MidiManager." + method + " requires system MIDI service");
    }

    private static Object listenerKey(IBinder clientToken, IMidiDeviceListener listener) {
        if (listener != null && listener.asBinder() != null) {
            return listener.asBinder();
        }
        return clientToken;
    }

    @Override
    public MidiDeviceInfo[] getDevices() throws RemoteException {
        logDeferredOnce();
        return EMPTY_DEVICES;
    }

    @Override
    public MidiDeviceInfo[] getDevicesForTransport(int transport) throws RemoteException {
        logDeferredOnce();
        return EMPTY_DEVICES;
    }

    @Override
    public void registerListener(IBinder clientToken, IMidiDeviceListener listener)
            throws RemoteException {
        logDeferredOnce();
        mLogic.registerListener(listenerKey(clientToken, listener), listener);
    }

    @Override
    public void unregisterListener(IBinder clientToken, IMidiDeviceListener listener)
            throws RemoteException {
        logDeferredOnce();
        mLogic.unregisterListener(listenerKey(clientToken, listener));
    }

    @Override
    public void openDevice(
            IBinder clientToken, MidiDeviceInfo deviceInfo, IMidiDeviceOpenCallback callback)
            throws RemoteException {
        logDeferredOnce();
        if (callback != null) {
            try {
                callback.onDeviceOpened(null, null);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "openDevice callback.onDeviceOpened failed: " + e);
            }
        }
    }

    @Override
    public void openBluetoothDevice(
            IBinder clientToken, BluetoothDevice bluetoothDevice, IMidiDeviceOpenCallback callback)
            throws RemoteException {
        logDeferredOnce();
        if (callback != null) {
            try {
                callback.onDeviceOpened(null, null);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "openBluetoothDevice callback.onDeviceOpened failed: " + e);
            }
        }
    }

    @Override
    public void closeDevice(IBinder clientToken, IBinder deviceToken) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public MidiDeviceInfo registerDeviceServer(
            IMidiDeviceServer server,
            int numInputPorts,
            int numOutputPorts,
            String[] inputPortNames,
            String[] outputPortNames,
            Bundle properties,
            int type,
            int defaultProtocol) throws RemoteException {
        if (!MidiLogic.canPublishDeviceServer()) {
            throw denySystemOnly("registerDeviceServer");
        }
        return null;
    }

    @Override
    public void unregisterDeviceServer(IMidiDeviceServer server) throws RemoteException {
        if (!MidiLogic.canPublishDeviceServer()) {
            throw denySystemOnly("unregisterDeviceServer");
        }
    }

    @Override
    public MidiDeviceInfo getServiceDeviceInfo(String packageName, String className)
            throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public MidiDeviceStatus getDeviceStatus(MidiDeviceInfo deviceInfo) throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public void setDeviceStatus(IMidiDeviceServer server, MidiDeviceStatus status)
            throws RemoteException {
        if (!MidiLogic.canPublishDeviceServer()) {
            throw denySystemOnly("setDeviceStatus");
        }
    }

    @Override
    public void updateTotalBytes(IMidiDeviceServer server, int inputBytes, int outputBytes)
            throws RemoteException {
        if (!MidiLogic.canPublishDeviceServer()) {
            throw denySystemOnly("updateTotalBytes");
        }
    }
}
