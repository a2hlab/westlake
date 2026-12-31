/*
 * BackupManagerAdapter.java
 *
 * Route B in-process adapter for Context.BACKUP_SERVICE ("backup").
 * Serves an honest backup-disabled baseline for ordinary apps: own-package
 * dataChanged() / opComplete() are clean no-ops, read-only status queries
 * return false / 0L, adbBackup/adbRestore close any passed FD cleanly before
 * failing closed, and all privileged backup/restore/transport mutators throw
 * SecurityException via AdapterLog.systemOnly.
 */
package adapter.backup;

import android.app.ActivityThread;
import android.app.backup.BackupRestoreEventLogger;
import android.app.backup.DelayedRestoreRequest;
import android.app.backup.IBackupManager;
import android.app.backup.IBackupManagerMonitor;
import android.app.backup.IBackupObserver;
import android.app.backup.IFullBackupRestoreObserver;
import android.app.backup.IRestoreSession;
import android.app.backup.ISelectBackupTransportCallback;
import android.content.ComponentName;
import android.content.Intent;
import android.os.ParcelFileDescriptor;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.io.IOException;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class BackupManagerAdapter extends IBackupManager.Stub {
    private static final String TAG = "OH_Backup";
    private static final BackupManagerAdapter INSTANCE = new BackupManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private BackupManagerAdapter() {}

    public static BackupManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "backup: honest backup-disabled baseline (no Android backup transport daemon)");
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
        return new SecurityException("BackupManager." + method + " requires BACKUP privilege");
    }

    private static void closeQuietly(ParcelFileDescriptor pfd) {
        if (pfd != null) {
            try {
                pfd.close();
            } catch (IOException ignored) {
                // Best-effort close on denial path.
            }
        }
    }

    // --- Safe ordinary-app surface ---

    @Override
    public void dataChangedForUser(int userId, String packageName) throws RemoteException {
        BackupLogic.checkOwnUser(userId, myUserId());
        BackupLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
    }

    @Override
    public void dataChanged(String packageName) throws RemoteException {
        dataChangedForUser(myUserId(), packageName);
    }

    @Override
    public boolean isBackupEnabledForUser(int userId) throws RemoteException {
        BackupLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        return BackupLogic.isBackupEnabled();
    }

    @Override
    public boolean isBackupEnabled() throws RemoteException {
        return isBackupEnabledForUser(myUserId());
    }

    @Override
    public boolean hasBackupPassword() throws RemoteException {
        logDeferredOnce();
        return false;
    }

    @Override
    public boolean isBackupServiceActive(int userId) throws RemoteException {
        BackupLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        return BackupLogic.isBackupEnabled();
    }

    @Override
    public boolean isUserReadyForBackup(int userId) throws RemoteException {
        BackupLogic.checkOwnUser(userId, myUserId());
        return false;
    }

    @Override
    public long getAvailableRestoreTokenForUser(int userId, String packageName)
            throws RemoteException {
        BackupLogic.checkOwnUser(userId, myUserId());
        BackupLogic.checkOwnPackage(packageName, myPackage());
        logDeferredOnce();
        return BackupLogic.getAvailableRestoreToken();
    }

    @Override
    public boolean isAppEligibleForBackupForUser(int userId, String packageName)
            throws RemoteException {
        BackupLogic.checkOwnUser(userId, myUserId());
        BackupLogic.checkOwnPackage(packageName, myPackage());
        return false;
    }

    @Override
    public void opCompleteForUser(int userId, int token, long result) throws RemoteException {
        BackupLogic.checkOwnUser(userId, myUserId());
    }

    @Override
    public void opComplete(int token, long result) throws RemoteException {
        opCompleteForUser(myUserId(), token, result);
    }

    // --- Privileged / system-only surface (fail closed) ---

    @Override
    public void clearBackupDataForUser(int userId, String transportName, String packageName)
            throws RemoteException {
        throw denySystemOnly("clearBackupDataForUser");
    }

    @Override
    public void clearBackupData(String transportName, String packageName) throws RemoteException {
        throw denySystemOnly("clearBackupData");
    }

    @Override
    public void initializeTransportsForUser(
            int userId, String[] transportNames, IBackupObserver observer) throws RemoteException {
        throw denySystemOnly("initializeTransportsForUser");
    }

    @Override
    public void restoreAtInstallForUser(int userId, String packageName, int token)
            throws RemoteException {
        throw denySystemOnly("restoreAtInstallForUser");
    }

    @Override
    public void restoreAtInstall(String packageName, int token) throws RemoteException {
        throw denySystemOnly("restoreAtInstall");
    }

    @Override
    public void setBackupEnabledForUser(int userId, boolean isEnabled) throws RemoteException {
        throw denySystemOnly("setBackupEnabledForUser");
    }

    @Override
    public void setFrameworkSchedulingEnabledForUser(int userId, boolean isEnabled)
            throws RemoteException {
        throw denySystemOnly("setFrameworkSchedulingEnabledForUser");
    }

    @Override
    public void setBackupEnabled(boolean isEnabled) throws RemoteException {
        throw denySystemOnly("setBackupEnabled");
    }

    @Override
    public void setAutoRestoreForUser(int userId, boolean doAutoRestore) throws RemoteException {
        throw denySystemOnly("setAutoRestoreForUser");
    }

    @Override
    public void setAutoRestore(boolean doAutoRestore) throws RemoteException {
        throw denySystemOnly("setAutoRestore");
    }

    @Override
    public boolean setBackupPassword(String currentPw, String newPw) throws RemoteException {
        throw denySystemOnly("setBackupPassword");
    }

    @Override
    public void backupNowForUser(int userId) throws RemoteException {
        throw denySystemOnly("backupNowForUser");
    }

    @Override
    public void backupNow() throws RemoteException {
        throw denySystemOnly("backupNow");
    }

    @Override
    public void adbBackup(
            int userId,
            ParcelFileDescriptor fd,
            boolean includeApks,
            boolean includeObbs,
            boolean includeShared,
            boolean doWidgets,
            boolean allApps,
            boolean allIncludesSystem,
            boolean doCompress,
            boolean doKeyValue,
            String[] packageNames) throws RemoteException {
        try {
            throw denySystemOnly("adbBackup");
        } finally {
            closeQuietly(fd);
        }
    }

    @Override
    public void fullTransportBackupForUser(int userId, String[] packageNames)
            throws RemoteException {
        throw denySystemOnly("fullTransportBackupForUser");
    }

    @Override
    public void adbRestore(int userId, ParcelFileDescriptor fd) throws RemoteException {
        try {
            throw denySystemOnly("adbRestore");
        } finally {
            closeQuietly(fd);
        }
    }

    @Override
    public void acknowledgeFullBackupOrRestoreForUser(
            int userId,
            int token,
            boolean allow,
            String curPassword,
            String encryptionPassword,
            IFullBackupRestoreObserver observer) throws RemoteException {
        throw denySystemOnly("acknowledgeFullBackupOrRestoreForUser");
    }

    @Override
    public void acknowledgeFullBackupOrRestore(
            int token,
            boolean allow,
            String curPassword,
            String encryptionPassword,
            IFullBackupRestoreObserver observer) throws RemoteException {
        throw denySystemOnly("acknowledgeFullBackupOrRestore");
    }

    @Override
    public void updateTransportAttributesForUser(
            int userId,
            ComponentName transportComponent,
            String name,
            Intent configurationIntent,
            String currentDestinationString,
            Intent dataManagementIntent,
            CharSequence dataManagementLabel) throws RemoteException {
        throw denySystemOnly("updateTransportAttributesForUser");
    }

    @Override
    public String getCurrentTransportForUser(int userId) throws RemoteException {
        throw denySystemOnly("getCurrentTransportForUser");
    }

    @Override
    public String getCurrentTransport() throws RemoteException {
        throw denySystemOnly("getCurrentTransport");
    }

    @Override
    public ComponentName getCurrentTransportComponentForUser(int userId) throws RemoteException {
        throw denySystemOnly("getCurrentTransportComponentForUser");
    }

    @Override
    public String[] listAllTransportsForUser(int userId) throws RemoteException {
        throw denySystemOnly("listAllTransportsForUser");
    }

    @Override
    public String[] listAllTransports() throws RemoteException {
        throw denySystemOnly("listAllTransports");
    }

    @Override
    public ComponentName[] listAllTransportComponentsForUser(int userId) throws RemoteException {
        throw denySystemOnly("listAllTransportComponentsForUser");
    }

    @Override
    public String[] getTransportWhitelist() throws RemoteException {
        throw denySystemOnly("getTransportWhitelist");
    }

    @Override
    public String selectBackupTransportForUser(int userId, String transport)
            throws RemoteException {
        throw denySystemOnly("selectBackupTransportForUser");
    }

    @Override
    public String selectBackupTransport(String transport) throws RemoteException {
        throw denySystemOnly("selectBackupTransport");
    }

    @Override
    public void selectBackupTransportAsyncForUser(
            int userId, ComponentName transport, ISelectBackupTransportCallback listener)
            throws RemoteException {
        throw denySystemOnly("selectBackupTransportAsyncForUser");
    }

    @Override
    public Intent getConfigurationIntentForUser(int userId, String transport)
            throws RemoteException {
        throw denySystemOnly("getConfigurationIntentForUser");
    }

    @Override
    public Intent getConfigurationIntent(String transport) throws RemoteException {
        throw denySystemOnly("getConfigurationIntent");
    }

    @Override
    public String getDestinationStringForUser(int userId, String transport)
            throws RemoteException {
        throw denySystemOnly("getDestinationStringForUser");
    }

    @Override
    public String getDestinationString(String transport) throws RemoteException {
        throw denySystemOnly("getDestinationString");
    }

    @Override
    public Intent getDataManagementIntentForUser(int userId, String transport)
            throws RemoteException {
        throw denySystemOnly("getDataManagementIntentForUser");
    }

    @Override
    public Intent getDataManagementIntent(String transport) throws RemoteException {
        throw denySystemOnly("getDataManagementIntent");
    }

    @Override
    public CharSequence getDataManagementLabelForUser(int userId, String transport)
            throws RemoteException {
        throw denySystemOnly("getDataManagementLabelForUser");
    }

    @Override
    public IRestoreSession beginRestoreSessionForUser(
            int userId, String packageName, String transportID) throws RemoteException {
        throw denySystemOnly("beginRestoreSessionForUser");
    }

    @Override
    public void setBackupServiceActive(int userId, boolean makeActive) throws RemoteException {
        throw denySystemOnly("setBackupServiceActive");
    }

    @Override
    public String[] filterAppsEligibleForBackupForUser(int userId, String[] packages)
            throws RemoteException {
        throw denySystemOnly("filterAppsEligibleForBackupForUser");
    }

    @Override
    public int requestBackupForUser(
            int userId,
            String[] packages,
            IBackupObserver observer,
            IBackupManagerMonitor monitor,
            int flags) throws RemoteException {
        throw denySystemOnly("requestBackupForUser");
    }

    @Override
    public int requestBackup(
            String[] packages,
            IBackupObserver observer,
            IBackupManagerMonitor monitor,
            int flags) throws RemoteException {
        throw denySystemOnly("requestBackup");
    }

    @Override
    public void cancelBackupsForUser(int userId) throws RemoteException {
        throw denySystemOnly("cancelBackupsForUser");
    }

    @Override
    public void cancelBackups() throws RemoteException {
        throw denySystemOnly("cancelBackups");
    }

    @Override
    public UserHandle getUserForAncestralSerialNumber(long ancestralSerialNumber)
            throws RemoteException {
        throw denySystemOnly("getUserForAncestralSerialNumber");
    }

    @Override
    public void setAncestralSerialNumber(long ancestralSerialNumber) throws RemoteException {
        throw denySystemOnly("setAncestralSerialNumber");
    }

    @Override
    public void excludeKeysFromRestore(String packageName, List<String> keys)
            throws RemoteException {
        throw denySystemOnly("excludeKeysFromRestore");
    }

    @Override
    public void reportDelayedRestoreResult(
            String packageName, List<BackupRestoreEventLogger.DataTypeResult> results)
            throws RemoteException {
        throw denySystemOnly("reportDelayedRestoreResult");
    }

    @Override
    public boolean scheduleDelayedRestore(DelayedRestoreRequest request) throws RemoteException {
        throw denySystemOnly("scheduleDelayedRestore");
    }
}
