/*
 * CompanionDeviceManagerAdapter.java
 *
 * Route B in-process adapter for Context.COMPANION_DEVICE_SERVICE ("companiondevice").
 * Honest 0-association baseline: safe own-app queries return empty lists / false,
 * associate() and startSystemDataTransfer() deliver immediate non-blocking failure
 * callbacks instead of hanging, attachSystemDataTransport() safely closes any passed
 * ParcelFileDescriptor before failing closed, and privileged APIs fail closed.
 */
package adapter.companion;

import android.app.ActivityThread;
import android.app.PendingIntent;
import android.companion.ActionRequest;
import android.companion.ActionResult;
import android.companion.AssociationInfo;
import android.companion.AssociationRequest;
import android.companion.DeviceId;
import android.companion.DevicePresenceEvent;
import android.companion.IAssociationRequestCallback;
import android.companion.ICompanionDeviceManager;
import android.companion.IOnActionResultListener;
import android.companion.IOnAssociationsChangedListener;
import android.companion.IOnDevicePresenceEventListener;
import android.companion.IOnMessageReceivedListener;
import android.companion.IOnTransportEventListener;
import android.companion.IOnTransportsChangedListener;
import android.companion.ISystemDataTransferCallback;
import android.companion.ObservingDevicePresenceRequest;
import android.companion.datatransfer.PermissionSyncRequest;
import android.content.ComponentName;
import android.os.ParcelFileDescriptor;
import android.os.PersistableBundle;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class CompanionDeviceManagerAdapter extends ICompanionDeviceManager.Stub {
    private static final String TAG = "OH_CompanionDevice";
    private static final CompanionDeviceManagerAdapter INSTANCE =
            new CompanionDeviceManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private CompanionDeviceManagerAdapter() {}

    public static CompanionDeviceManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "companiondevice: honest 0-association baseline (CDM pairing deferred)");
        }
    }

    private static String myPackage() {
        return ActivityThread.currentPackageName();
    }

    private static int myUserId() {
        return UserHandle.myUserId();
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException(
                "CompanionDeviceManager." + method + " requires system privilege");
    }

    private static void closeQuietly(ParcelFileDescriptor pfd) {
        if (pfd != null) {
            try {
                pfd.close();
            } catch (IOException ignored) {
                // Best-effort close before failing closed.
            }
        }
    }

    // --- Safe ordinary-app query & non-blocking callback surface ---

    @Override
    public void associate(
            AssociationRequest request, IAssociationRequestCallback callback,
            String callingPackage, int userId) throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
        if (callback != null) {
            callback.onFailure(
                    CompanionDeviceLogic.RESULT_INTERNAL_ERROR,
                    CompanionDeviceLogic.ERR_MSG_UNAVAILABLE);
        }
    }

    @Override
    public List<AssociationInfo> getAssociations(String callingPackage, int userId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
        return new ArrayList<>();
    }

    @Override
    public void legacyDisassociate(String deviceMacAddress, String callingPackage, int userId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void disassociate(int associationId) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public boolean hasNotificationAccess(ComponentName component) throws RemoteException {
        if (component != null) {
            CompanionDeviceLogic.checkOwnPackage(component.getPackageName(), myPackage());
        }
        logDeferredOnce();
        return CompanionDeviceLogic.hasNotificationAccess();
    }

    @Override
    public PendingIntent requestNotificationAccess(ComponentName component, int userId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        if (component != null) {
            CompanionDeviceLogic.checkOwnPackage(component.getPackageName(), myPackage());
        }
        logDeferredOnce();
        return null;
    }

    @Override
    public boolean isDeviceAssociatedForWifiConnection(
            String packageName, String macAddress, int userId) throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return CompanionDeviceLogic.isDeviceAssociatedForWifiConnection();
    }

    @Override
    public void legacyStartObservingDevicePresence(
            String deviceAddress, String callingPackage, int userId) throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void legacyStopObservingDevicePresence(
            String deviceAddress, String callingPackage, int userId) throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void startObservingDevicePresence(
            ObservingDevicePresenceRequest request, String callingPackage, int userId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void stopObservingDevicePresence(
            ObservingDevicePresenceRequest request, String callingPackage, int userId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public boolean canPairWithoutPrompt(
            String packageName, String deviceMacAddress, int userId) throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return CompanionDeviceLogic.canPairWithoutPrompt();
    }

    @Override
    public boolean isPermissionTransferUserConsented(
            String packageName, int userId, int associationId) throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return CompanionDeviceLogic.isPermissionTransferUserConsented();
    }

    @Override
    public PendingIntent buildPermissionTransferUserConsentIntent(
            String packageName, int userId, int associationId) throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return null;
    }

    @Override
    public void startSystemDataTransfer(
            String packageName, int userId, int associationId,
            ISystemDataTransferCallback callback) throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        if (callback != null) {
            callback.onError(CompanionDeviceLogic.ERR_MSG_UNAVAILABLE);
        }
    }

    @Override
    public boolean isCompanionApplicationBound(String packageName, int userId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return CompanionDeviceLogic.isCompanionApplicationBound();
    }

    @Override
    public PendingIntent buildAssociationCancellationIntent(String packageName, int userId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return null;
    }

    @Override
    public void enableSystemDataSync(int associationId, int flags) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void disableSystemDataSync(int associationId, int flags) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void enablePermissionsSync(int associationId) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void disablePermissionsSync(int associationId) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public PermissionSyncRequest getPermissionSyncRequest(int associationId)
            throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public AssociationInfo getAssociationByDeviceId(int userId, DeviceId deviceId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        return null;
    }

    @Override
    public DeviceId setDeviceId(int associationId, DeviceId deviceId) throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public void setLocalMetadata(int associationId, String key, PersistableBundle value)
            throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public PersistableBundle getLocalMetadata(int associationId) throws RemoteException {
        logDeferredOnce();
        return null;
    }

    @Override
    public boolean isSystemDataTransportAttached(int associationId) throws RemoteException {
        logDeferredOnce();
        return CompanionDeviceLogic.isSystemDataTransportAttached();
    }

    @Override
    public boolean isDevicePresent(int associationId) throws RemoteException {
        logDeferredOnce();
        return CompanionDeviceLogic.isDevicePresent();
    }

    @Override
    public void notifySelfManagedDeviceAppeared(int associationId) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void notifySelfManagedDeviceDisappeared(int associationId) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void detachSystemDataTransport(String packageName, int userId, int associationId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
    }

    @Override
    public void removeOnDevicePresenceEventListener(String callingPackage, int userId)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnUser(userId, myUserId());
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void clearOnActionResultListener(String callingPackage, String attributionTag)
            throws RemoteException {
        CompanionDeviceLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    // --- Privileged / system-only APIs (fail closed) ---

    @Override
    public List<AssociationInfo> getAllAssociationsForUser(int userId) {
        throw denySystemOnly("getAllAssociationsForUser");
    }

    @Override
    public List<AssociationInfo> getTrustedAssociationsForUser(int userId) {
        throw denySystemOnly("getTrustedAssociationsForUser");
    }

    @Override
    public void createAssociation(
            String packageName, String macAddress, int userId, byte[] certificate) {
        throw denySystemOnly("createAssociation");
    }

    @Override
    public void addOnAssociationsChangedListener(
            IOnAssociationsChangedListener listener, int userId) {
        throw denySystemOnly("addOnAssociationsChangedListener");
    }

    @Override
    public void removeOnAssociationsChangedListener(
            IOnAssociationsChangedListener listener, int userId) {
        throw denySystemOnly("removeOnAssociationsChangedListener");
    }

    @Override
    public void addOnTransportsChangedListener(IOnTransportsChangedListener listener) {
        throw denySystemOnly("addOnTransportsChangedListener");
    }

    @Override
    public void removeOnTransportsChangedListener(IOnTransportsChangedListener listener) {
        throw denySystemOnly("removeOnTransportsChangedListener");
    }

    @Override
    public List<AssociationInfo> getAllAssociationsWithTransports() {
        throw denySystemOnly("getAllAssociationsWithTransports");
    }

    @Override
    public void sendMessage(int messageType, byte[] data, int[] associationIds) {
        throw denySystemOnly("sendMessage");
    }

    @Override
    public void addOnMessageReceivedListener(int messageType, IOnMessageReceivedListener listener) {
        throw denySystemOnly("addOnMessageReceivedListener");
    }

    @Override
    public void removeOnMessageReceivedListener(
            int messageType, IOnMessageReceivedListener listener) {
        throw denySystemOnly("removeOnMessageReceivedListener");
    }

    @Override
    public void addOnTransportEventListener(int associationId, IOnTransportEventListener listener) {
        throw denySystemOnly("addOnTransportEventListener");
    }

    @Override
    public void removeOnTransportEventListener(
            int associationId, IOnTransportEventListener listener) {
        throw denySystemOnly("removeOnTransportEventListener");
    }

    @Override
    public void attachSystemDataTransport(
            String packageName, int userId, int associationId, ParcelFileDescriptor fd) {
        closeQuietly(fd);
        throw denySystemOnly("attachSystemDataTransport");
    }

    @Override
    public void overrideTransportType(int transportType) {
        throw denySystemOnly("overrideTransportType");
    }

    @Override
    public byte[] getBackupPayload(int userId) {
        throw denySystemOnly("getBackupPayload");
    }

    @Override
    public void applyRestoredPayload(byte[] payload, int userId) {
        throw denySystemOnly("applyRestoredPayload");
    }

    @Override
    public boolean removeBond(int associationId, String packageName, int userId) {
        throw denySystemOnly("removeBond");
    }

    @Override
    public void setOnDevicePresenceEventListener(
            int[] associationIds, String callingPackage,
            IOnDevicePresenceEventListener listener, int userId) {
        throw denySystemOnly("setOnDevicePresenceEventListener");
    }

    @Override
    public void notifyDevicePresence(int associationId, DevicePresenceEvent event) {
        throw denySystemOnly("notifyDevicePresence");
    }

    @Override
    public void requestAction(
            ActionRequest request, String callingPackage, String attributionTag,
            int[] associationIds) {
        throw denySystemOnly("requestAction");
    }

    @Override
    public void notifyActionResult(int associationId, ActionResult result) {
        throw denySystemOnly("notifyActionResult");
    }

    @Override
    public void setOnActionResultListener(
            int[] associationIds, String callingPackage, String attributionTag,
            IOnActionResultListener listener) {
        throw denySystemOnly("setOnActionResultListener");
    }

    @Override
    public void setRequestActionAllowList(List<String> packageNames) {
        throw denySystemOnly("setRequestActionAllowList");
    }
}
