/*
 * DeviceStateManagerAdapter.java
 *
 * Routes Context.DEVICE_STATE_SERVICE ("device_state") -> IDeviceStateManager.
 *
 * Answers AOSP 17 DeviceStateManagerGlobal queries (Jetpack WindowManager /
 * Compose Adaptive) with the truthful single DEFAULT state of a non-foldable
 * candybar device, and fails closed on all privileged CONTROL_DEVICE_STATE
 * override mutators.
 */
package adapter.window;

import android.hardware.devicestate.DeviceState;
import android.hardware.devicestate.DeviceStateInfo;
import android.hardware.devicestate.IDeviceStateManager;
import android.hardware.devicestate.IDeviceStateManagerCallback;
import android.os.IBinder;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.ArrayList;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class DeviceStateManagerAdapter
        extends IDeviceStateManager.Stub
        implements IDeviceStateManager {

    private static final String TAG = "OH_DeviceState";

    private static volatile DeviceStateManagerAdapter sInstance;

    public static DeviceStateManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (DeviceStateManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new DeviceStateManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final DeviceStateLogic mLogic = new DeviceStateLogic(
            method -> AdapterLog.systemOnly(TAG, method));
    private final DeviceState mDefaultState;

    private DeviceStateManagerAdapter() {
        DeviceState.Configuration cfg = new DeviceState.Configuration.Builder(
                mLogic.defaultIdentifier(), mLogic.defaultName()).build();
        mDefaultState = new DeviceState(cfg);
        AdapterLog.i(TAG, "instantiated (routes \"device_state\"; single DEFAULT candybar state)");
    }

    private DeviceStateInfo buildInfo() {
        ArrayList<DeviceState> supported = new ArrayList<>(1);
        supported.add(mDefaultState);
        return new DeviceStateInfo(supported, mDefaultState, mDefaultState);
    }

    @Override
    public DeviceStateInfo getDeviceStateInfo() throws RemoteException {
        return buildInfo();
    }

    @Override
    public DeviceStateInfo registerCallback(IDeviceStateManagerCallback callback)
            throws RemoteException {
        mLogic.registerCallback(callback == null ? null : callback.asBinder());
        return buildInfo();
    }

    @Override
    public void requestState(IBinder token, int state, int flags) throws RemoteException {
        mLogic.requestState();
    }

    @Override
    public void cancelStateRequest() throws RemoteException {
        mLogic.cancelStateRequest();
    }

    @Override
    public void requestBaseStateOverride(IBinder token, int state, int flags)
            throws RemoteException {
        mLogic.requestBaseStateOverride();
    }

    @Override
    public void cancelBaseStateOverride() throws RemoteException {
        mLogic.cancelBaseStateOverride();
    }

    @Override
    public void onStateRequestOverlayDismissed(boolean shouldCancelMode) throws RemoteException {
        mLogic.onStateRequestOverlayDismissed();
    }
}
