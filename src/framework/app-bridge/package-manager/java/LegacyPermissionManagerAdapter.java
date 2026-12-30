/*
 * LegacyPermissionManagerAdapter.java
 *
 * Routes Context.LEGACY_PERMISSION_SERVICE ("legacy_permission") ->
 * ILegacyPermissionManager.
 *
 * Eliminates `getService("legacy_permission") -> null` on startup while
 * strictly denying device identifier / phone number access (-1) and failing
 * closed on all privileged default-permission grant/revoke mutators.
 */
package adapter.packagemanager;

import android.os.RemoteException;
import android.permission.ILegacyPermissionManager;

import adapter.core.AdapterLog;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class LegacyPermissionManagerAdapter
        extends ILegacyPermissionManager.Stub
        implements ILegacyPermissionManager {

    private static final String TAG = "OH_LegacyPerm";

    private static volatile LegacyPermissionManagerAdapter sInstance;

    public static LegacyPermissionManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (LegacyPermissionManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new LegacyPermissionManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final LegacyPermissionLogic mLogic = new LegacyPermissionLogic(
            method -> AdapterLog.systemOnly(TAG, method));

    private LegacyPermissionManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"legacy_permission\"; fail-closed P27 baseline)");
    }

    @Override
    public int checkDeviceIdentifierAccess(String packageName, String message,
            String callingFeatureId, int pid, int uid) throws RemoteException {
        return mLogic.checkDeviceIdentifierAccess(packageName, message, callingFeatureId, pid, uid);
    }

    @Override
    public int checkPhoneNumberAccess(String packageName, String message,
            String callingFeatureId, int pid, int uid) throws RemoteException {
        return mLogic.checkPhoneNumberAccess(packageName, message, callingFeatureId, pid, uid);
    }

    @Override
    public void grantDefaultPermissionsToEnabledCarrierApps(String[] packageNames, int userId)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("grantDefaultPermissionsToEnabledCarrierApps");
    }

    @Override
    public void grantDefaultPermissionsToEnabledImsServices(String[] packageNames, int userId)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("grantDefaultPermissionsToEnabledImsServices");
    }

    @Override
    public void grantDefaultPermissionsToEnabledTelephonyDataServices(String[] packageNames,
            int userId) throws RemoteException {
        mLogic.rejectPrivilegedMutator("grantDefaultPermissionsToEnabledTelephonyDataServices");
    }

    @Override
    public void revokeDefaultPermissionsFromDisabledTelephonyDataServices(String[] packageNames,
            int userId) throws RemoteException {
        mLogic.rejectPrivilegedMutator("revokeDefaultPermissionsFromDisabledTelephonyDataServices");
    }

    @Override
    public void grantDefaultPermissionsToActiveLuiApp(String packageName, int userId)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("grantDefaultPermissionsToActiveLuiApp");
    }

    @Override
    public void revokeDefaultPermissionsFromLuiApps(String[] packageNames, int userId)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("revokeDefaultPermissionsFromLuiApps");
    }

    @Override
    public void grantDefaultPermissionsToCarrierServiceApp(String packageName, int userId)
            throws RemoteException {
        mLogic.rejectPrivilegedMutator("grantDefaultPermissionsToCarrierServiceApp");
    }
}
