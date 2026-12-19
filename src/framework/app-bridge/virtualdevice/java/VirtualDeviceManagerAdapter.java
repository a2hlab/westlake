package adapter.virtualdevice;

import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.companion.virtual.IVirtualDevice;
import android.companion.virtual.IVirtualDeviceActivityListener;
import android.companion.virtual.IVirtualDeviceListener;
import android.companion.virtual.IVirtualDeviceManager;
import android.companion.virtual.IVirtualDeviceSoundEffectListener;
import android.companion.virtual.VirtualDevice;
import android.companion.virtual.VirtualDeviceParams;
import android.companion.virtual.computercontrol.ComputerControlSessionParams;
import android.companion.virtual.computercontrol.IAutomatedPackageListener;
import android.companion.virtual.computercontrol.IComputerControlConsentManager;
import android.companion.virtual.computercontrol.IComputerControlSessionCallback;
import android.content.AttributionSource;
import android.content.Context;
import android.content.Intent;
import android.media.AudioManager;
import android.os.IBinder;
import android.os.Process;
import android.os.RemoteCallbackList;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/** VirtualDeviceManagerService behavior for an ordinary app with no Android virtual devices. */
public final class VirtualDeviceManagerAdapter extends IVirtualDeviceManager.Stub
        implements IVirtualDeviceManager {
    private static final String TAG = "OH_VirtualDeviceAdapter";
    private static final String MANAGE_CONSENT = "android.permission.MANAGE_COMPUTER_CONTROL_CONSENT";

    private final RemoteCallbackList<IVirtualDeviceListener> mListeners = new RemoteCallbackList<>();
    private final IComputerControlConsentManager mConsent = new ConsentManager();

    private static final class Instance {
        static final VirtualDeviceManagerAdapter SERVICE = new VirtualDeviceManagerAdapter();
    }

    public static VirtualDeviceManagerAdapter getInstance() {
        return Instance.SERVICE;
    }

    private VirtualDeviceManagerAdapter() {
        AdapterLog.partial(TAG, "No Android virtual device creation or computer control backend");
    }

    private static SecurityException permissionDenied(String permission) {
        return new SecurityException("Caller does not have " + permission);
    }

    private static SecurityException launcherOnly() {
        return new SecurityException("Caller is neither recents, nor a HOME role holder.");
    }

    @Override
    public IVirtualDevice createVirtualDevice(IBinder token, AttributionSource attributionSource,
            int associationId, VirtualDeviceParams params, IVirtualDeviceActivityListener activityListener,
            IVirtualDeviceSoundEffectListener soundEffectListener) {
        throw permissionDenied("android.permission.CREATE_VIRTUAL_DEVICE");
    }

    private static final AdapterLog.RoutedKey ROUTED_VIRTUAL_DEVICES =
            AdapterLog.routedKey("virtualdevice", "getVirtualDevices", "DEFAULT");

    @Override
    public List<VirtualDevice> getVirtualDevices() {
        List<VirtualDevice> devices = new ArrayList<>();
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_VIRTUAL_DEVICES);
        if (ev != null) ev.size(AdapterLog.RoutedField.RESULT, "list", devices.size()).emit();
        return devices;
    }

    @Override
    public VirtualDevice getVirtualDevice(int deviceId) {
        return null;
    }

    @Override
    public void registerVirtualDeviceListener(IVirtualDeviceListener listener) {
        mListeners.register(listener);
    }

    @Override
    public void unregisterVirtualDeviceListener(IVirtualDeviceListener listener) {
        mListeners.unregister(listener);
    }

    @Override
    public void registerAutomatedPackageListener(IAutomatedPackageListener listener) {
        throw launcherOnly();
    }

    @Override
    public void unregisterAutomatedPackageListener(IAutomatedPackageListener listener) {
        throw launcherOnly();
    }

    @Override
    public boolean validateAutomatedAppLaunchWarningIntent(Intent intent) {
        Objects.requireNonNull(intent);
        return false;
    }

    @Override
    public int getDeviceIdForDisplayId(int displayId) {
        return Context.DEVICE_ID_DEFAULT;
    }

    @Override
    public CharSequence getDisplayNameForPersistentDeviceId(String persistentDeviceId) {
        return null;
    }

    @Override
    public boolean isValidVirtualDeviceId(int deviceId) {
        return false;
    }

    @Override
    public int getDevicePolicy(int deviceId, int policyType) {
        return deviceId == Context.DEVICE_ID_DEFAULT
                ? VirtualDeviceParams.DEVICE_POLICY_DEFAULT : VirtualDeviceParams.DEVICE_POLICY_INVALID;
    }

    @Override
    public int getDevicePolicyForDisplayId(int displayId, int policyType) {
        return VirtualDeviceParams.DEVICE_POLICY_DEFAULT;
    }

    @Override
    public int getAudioPlaybackSessionId(int deviceId) {
        return AudioManager.AUDIO_SESSION_ID_GENERATE;
    }

    @Override
    public int getAudioRecordingSessionId(int deviceId) {
        return AudioManager.AUDIO_SESSION_ID_GENERATE;
    }

    @Override
    public void playSoundEffect(int deviceId, int effectType) {
        // AOSP only plays the effect when the device exists.
    }

    @Override
    public boolean isVirtualDeviceOwnedMirrorDisplay(int displayId) {
        return false;
    }

    @Override
    public List<String> getAllPersistentDeviceIds() {
        return new ArrayList<>();
    }

    @Override
    public IBinder getAudioFocusEnvironment(int deviceId) {
        return null;
    }

    @Override
    public boolean isComputerControlAvailable(AttributionSource source, int targetComputerControlVersion) {
        Objects.requireNonNull(source);
        return false;
    }

    @Override
    public void requestComputerControlSession(IApplicationThread appThread, AttributionSource source,
            ComputerControlSessionParams params, IComputerControlSessionCallback callback) {
        throw new IllegalStateException("Cannot create ComputerControlSession - backend unavailable");
    }

    @Override
    public IComputerControlConsentManager getComputerControlConsentManager() {
        return mConsent;
    }

    @Override
    public boolean isPackageApprovedToRunComputerControlAutomation(String packageName, int userId) {
        throw permissionDenied(MANAGE_CONSENT);
    }

    @Override
    public boolean isPackageTargetableForComputerControlAutomation(String packageName, int userId) {
        throw permissionDenied(MANAGE_CONSENT);
    }

    private static final class ConsentManager extends IComputerControlConsentManager.Stub {
        @Override
        public void addAppToAutomatableAppListForAgent(int uid, String agentPackage, String packageName) {
            throw permissionDenied(MANAGE_CONSENT);
        }

        @Override
        public void removeAppFromAutomatableAppListForAgent(int uid, String agentPackage, String packageName) {
            throw permissionDenied(MANAGE_CONSENT);
        }

        @Override
        public void clearAutomatableAppListForAgent(int uid, String agentPackage) {
            throw permissionDenied(MANAGE_CONSENT);
        }

        @Override
        public String[] getAutomatableAppListForAgent(int uid, String agentPackage) {
            int callingUid = Process.myUid();
            if (callingUid != uid) {
                throw permissionDenied(MANAGE_CONSENT);
            }
            String callingPackage = ActivityThread.currentPackageName();
            if (callingPackage == null || !callingPackage.equals(agentPackage)) {
                throw new SecurityException("Package name " + agentPackage
                        + " does not belong to calling uid " + callingUid);
            }
            return new String[0];
        }
    }
}
