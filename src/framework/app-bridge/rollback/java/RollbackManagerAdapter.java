/*
 * RollbackManagerAdapter.java
 *
 * IRollbackManager adapter ("rollback" service, Context.ROLLBACK_SERVICE).
 *
 * Official Google Play Store (com.android.vending) injects RollbackManager via
 * context.getSystemService("rollback") on the app-acquisition path and throws
 * UnsupportedOperationException("Android is missing rollback service") if the
 * binder route is null.
 *
 * OpenHarmony BMS does not maintain Android rollback snapshots:
 *  - Read-only queries (getAvailableRollbacks, getRecentlyCommittedRollbacks)
 *    honestly return an empty ParceledListSlice (zero snapshots, zero data exposed).
 *  - All mutating / privileged system-server operations fail closed with
 *    SecurityException (requiring MANAGE_ROLLBACKS / system server).
 */
package adapter.rollback;

import android.content.IntentSender;
import android.content.pm.ParceledListSlice;
import android.content.rollback.IRollbackManager;
import android.content.rollback.RollbackInfo;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.Collections;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class RollbackManagerAdapter extends IRollbackManager.Stub implements IRollbackManager {

    private static final String TAG = "OH_RollbackAdapter";

    private static final class Instance {
        static final RollbackManagerAdapter SERVICE = new RollbackManagerAdapter();
    }

    public static RollbackManagerAdapter getInstance() {
        return Instance.SERVICE;
    }

    private RollbackManagerAdapter() {
        AdapterLog.partial(TAG, "created (route \"rollback\"; no OH rollback snapshot store)");
    }

    private static SecurityException unsupported(String op) {
        return new SecurityException("RollbackManager." + op
                + " requires MANAGE_ROLLBACKS (unsupported on OH)");
    }

    @Override
    public ParceledListSlice getAvailableRollbacks() throws RemoteException {
        return new ParceledListSlice<RollbackInfo>(Collections.emptyList());
    }

    @Override
    public ParceledListSlice getRecentlyCommittedRollbacks() throws RemoteException {
        return new ParceledListSlice<RollbackInfo>(Collections.emptyList());
    }

    @Override
    public void commitRollback(int rollbackId, ParceledListSlice causePackages,
            String callerPackageName, IntentSender statusReceiver) throws RemoteException {
        throw unsupported("commitRollback");
    }

    @Override
    public void snapshotAndRestoreUserData(String packageName, int[] userIds, int appId,
            int storageFlags, long ceDataInode, String seInfo, int token) throws RemoteException {
        throw unsupported("snapshotAndRestoreUserData");
    }

    @Override
    public void reloadPersistedData() throws RemoteException {
        throw unsupported("reloadPersistedData");
    }

    @Override
    public void expireRollbackForPackage(String packageName) throws RemoteException {
        throw unsupported("expireRollbackForPackage");
    }

    @Override
    public int notifyStagedSession(int sessionId) throws RemoteException {
        throw unsupported("notifyStagedSession");
    }

    @Override
    public void blockRollbackManager(long millis) throws RemoteException {
        throw unsupported("blockRollbackManager");
    }
}
