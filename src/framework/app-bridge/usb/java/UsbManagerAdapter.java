package adapter.usb;

import android.app.PendingIntent;
import android.content.ComponentName;
import android.hardware.usb.IBc12TypeListener;
import android.hardware.usb.IDisplayPortAltModeInfoListener;
import android.hardware.usb.IPowerProfileInfoListener;
import android.hardware.usb.IUsbManager;
import android.hardware.usb.IUsbOperationInternal;
import android.hardware.usb.ParcelableUsbPort;
import android.hardware.usb.UsbAccessory;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.hardware.usb.UsbPortStatus;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.util.Collections;
import java.util.List;

/**
 * RC-49: AOSP-conformant IUsbManager adapter for an ordinary app on an OH
 * runtime without Android USB host/gadget HAL delegation.  SystemServiceRegistry
 * constructs UsbManager from ServiceManager.getServiceOrThrow("usb"); unrouted,
 * getSystemService(Context.USB_SERVICE) returned null and Kotlin apps casting
 * `getSystemService(USB_SERVICE) as UsbManager` crashed at startup (e.g.
 * com.arashivision.insta360akiko).
 *
 * Answers exactly as AOSP UsbService answers an ordinary app when no USB host
 * devices or accessories are attached: empty device map, null accessory, empty
 * port list, no granted device/accessory permissions, FUNCTION_NONE.
 */
public final class UsbManagerAdapter extends IUsbManager.Stub implements IUsbManager {
    private static final String TAG = "OH_UsbManagerAdapter";

    private static final class Instance {
        static final UsbManagerAdapter SERVICE = new UsbManagerAdapter();
    }

    public static UsbManagerAdapter getInstance() {
        return Instance.SERVICE;
    }

    private UsbManagerAdapter() {
        AdapterLog.partial(TAG, "USB host/gadget hardware not bridged to OH; reporting empty device/port inventory");
    }

    @Override
    public void getDeviceList(Bundle devices) throws RemoteException {
        // Leave Bundle empty: zero attached USB devices.
    }

    @Override
    public ParcelFileDescriptor openDevice(String deviceName, String packageName) throws RemoteException {
        return null;
    }

    @Override
    public UsbAccessory getCurrentAccessory() throws RemoteException {
        return null;
    }

    @Override
    public ParcelFileDescriptor openAccessory(UsbAccessory accessory, String packageName) throws RemoteException {
        return null;
    }

    @Override
    public ParcelFileDescriptor openAccessoryForInputStream(UsbAccessory accessory, String packageName)
            throws RemoteException {
        return null;
    }

    @Override
    public ParcelFileDescriptor openAccessoryForOutputStream(UsbAccessory accessory, String packageName)
            throws RemoteException {
        return null;
    }

    @Override
    public ParcelFileDescriptor getControlFd(long function) throws RemoteException {
        return null;
    }

    @Override
    public void setDevicePackage(UsbDevice device, String packageName, int userId) throws RemoteException {
    }

    @Override
    public void setAccessoryPackage(UsbAccessory accessory, String packageName, int userId) throws RemoteException {
    }

    @Override
    public void addDevicePackagesToPreferenceDenied(UsbDevice device, String[] packageNames, UserHandle user)
            throws RemoteException {
    }

    @Override
    public void addAccessoryPackagesToPreferenceDenied(UsbAccessory accessory, String[] packageNames, UserHandle user)
            throws RemoteException {
    }

    @Override
    public void removeDevicePackagesFromPreferenceDenied(UsbDevice device, String[] packageNames, UserHandle user)
            throws RemoteException {
    }

    @Override
    public void removeAccessoryPackagesFromPreferenceDenied(UsbAccessory accessory, String[] packageNames,
            UserHandle user) throws RemoteException {
    }

    @Override
    public boolean hasDevicePermission(UsbDevice device, String packageName) throws RemoteException {
        return false;
    }

    @Override
    public boolean hasDevicePermissionWithIdentity(UsbDevice device, String packageName, int pid, int uid)
            throws RemoteException {
        return false;
    }

    @Override
    public boolean hasAccessoryPermission(UsbAccessory accessory, String packageName) throws RemoteException {
        return false;
    }

    @Override
    public boolean hasAccessoryPermissionWithIdentity(UsbAccessory accessory, String packageName, int pid, int uid)
            throws RemoteException {
        return false;
    }

    @Override
    public void requestDevicePermission(UsbDevice device, String packageName, PendingIntent pi)
            throws RemoteException {
    }

    @Override
    public void requestAccessoryPermission(UsbAccessory accessory, String packageName, PendingIntent pi)
            throws RemoteException {
    }

    @Override
    public void grantDevicePermission(UsbDevice device, String packageName, int uid, boolean isAllow)
            throws RemoteException {
    }

    @Override
    public void grantAccessoryPermission(UsbAccessory accessory, String packageName, int uid) throws RemoteException {
    }

    @Override
    public void revokeDevicePermission(UsbDevice device, String packageName, int uid) throws RemoteException {
    }

    @Override
    public List<String> getPackagesWithDevicePermission(UsbDevice device) throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public boolean hasDefaults(String packageName, int userId) throws RemoteException {
        return false;
    }

    @Override
    public void clearDefaults(String packageName, int userId) throws RemoteException {
    }

    @Override
    public boolean isFunctionEnabled(String function) throws RemoteException {
        return false;
    }

    @Override
    public void setCurrentFunction(String function, boolean usbDataUnlocked, int operationId) throws RemoteException {
    }

    @Override
    public void setCurrentFunctions(long functions, int operationId) throws RemoteException {
    }

    @Override
    public long getCurrentFunctions() throws RemoteException {
        return UsbManager.FUNCTION_NONE;
    }

    @Override
    public void setScreenUnlockedFunctions(long functions) throws RemoteException {
    }

    @Override
    public long getScreenUnlockedFunctions() throws RemoteException {
        return UsbManager.FUNCTION_NONE;
    }

    @Override
    public int getCurrentUsbSpeed() throws RemoteException {
        return 0;
    }

    @Override
    public int getGadgetHalVersion() throws RemoteException {
        return UsbManager.GADGET_HAL_NOT_SUPPORTED;
    }

    @Override
    public void resetUsbGadget() throws RemoteException {
    }

    @Override
    public int getUsbHalVersion() throws RemoteException {
        return -1;
    }

    @Override
    public boolean isUvcGadgetSupportEnabled() throws RemoteException {
        return false;
    }

    @Override
    public boolean isAccessoryFfsEnabled() throws RemoteException {
        return false;
    }

    @Override
    public int getMaxPacketSize(UsbAccessory accessory) throws RemoteException {
        return 0;
    }

    @Override
    public List<ParcelableUsbPort> getPorts() throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public UsbPortStatus getPortStatus(String portId) throws RemoteException {
        return null;
    }

    @Override
    public void setPortRoles(String portId, int powerRole, int dataRole) throws RemoteException {
    }

    @Override
    public void enableLimitPowerTransfer(String portId, boolean limit, int transactionId,
            IUsbOperationInternal callback) throws RemoteException {
    }

    @Override
    public void enableContaminantDetection(String portId, boolean enable) throws RemoteException {
    }

    @Override
    public boolean enableUsbData(String portId, boolean enable, int transactionId, IUsbOperationInternal callback)
            throws RemoteException {
        return false;
    }

    @Override
    public void enableUsbDataWhileDocked(String portId, int transactionId, IUsbOperationInternal callback)
            throws RemoteException {
    }

    @Override
    public void resetUsbPort(String portId, int transactionId, IUsbOperationInternal callback) throws RemoteException {
    }

    @Override
    public boolean isModeChangeSupported(String portId) throws RemoteException {
        return false;
    }

    @Override
    public void setUsbDeviceConnectionHandler(ComponentName usbDeviceConnectionHandler) throws RemoteException {
    }

    @Override
    public void setAuthorizationResponse(UsbDevice device, int uid, boolean authorized) throws RemoteException {
    }

    @Override
    public boolean registerForDisplayPortEvents(IDisplayPortAltModeInfoListener listener) throws RemoteException {
        return false;
    }

    @Override
    public void unregisterForDisplayPortEvents(IDisplayPortAltModeInfoListener listener) throws RemoteException {
    }

    @Override
    public boolean registerForBc12TypeEvents(IBc12TypeListener listener) throws RemoteException {
        return false;
    }

    @Override
    public void unregisterForBc12TypeEvents(IBc12TypeListener listener) throws RemoteException {
    }

    @Override
    public boolean registerForPowerProfileInfoEvents(IPowerProfileInfoListener listener) throws RemoteException {
        return false;
    }

    @Override
    public void unregisterForPowerProfileInfoEvents(IPowerProfileInfoListener listener) throws RemoteException {
    }

    @Override
    public boolean isPciTunnelingEnabled() throws RemoteException {
        return false;
    }

    @Override
    public void setPciTunnelingEnabled(boolean enabled) throws RemoteException {
    }

    @Override
    public int getPciTunnelingControlAllowedStatus() throws RemoteException {
        return UsbManager.PCI_TUNNEL_CTRL_DISALLOWED_FOR_NONADMIN_USER;
    }
}
