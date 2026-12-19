/*
 * PackageInstallerAdapter.java
 *
 * Sandboxed in-process android.content.pm.IPackageInstaller &
 * IPackageInstallerSession adapter (ADR-0012 compliant).
 *
 * Stages split-APK session files strictly inside the calling application's own
 * private cache directory (<cacheDir>/westlake_pkg_sessions/session_<id>/),
 * rejects any path traversal in split names, supports both FileBridge
 * (ENABLE_REVOCABLE_FD == false) and direct revocable-FD streams, tracks
 * session metadata and callbacks, and cleans up staged files on abandon.
 *
 * Commit is honestly fail-closed (STATUS_FAILURE_BLOCKED) because unprivileged
 * apps cannot silently mutate OpenHarmony BMS installations without system
 * installer consent.
 */
package adapter.packagemanager;

import android.app.ActivityThread;
import android.app.Application;
import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.Intent;
import android.content.IntentSender;
import android.content.pm.ArchivedPackageParcel;
import android.content.pm.Checksum;
import android.content.pm.DataLoaderParamsParcel;
import android.content.pm.IOnChecksumsReadyListener;
import android.content.pm.IPackageInstaller;
import android.content.pm.IPackageInstallerCallback;
import android.content.pm.IPackageInstallerSession;
import android.content.pm.PackageInstaller;
import android.content.pm.ParceledListSlice;
import android.content.pm.VersionedPackage;
import android.content.pm.verify.domain.DomainSet;
import android.graphics.Bitmap;
import android.os.Binder;
import android.os.FileBridge;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.RemoteCallback;
import android.os.RemoteException;
import android.os.UserHandle;
import android.system.Os;
import android.system.OsConstants;

import adapter.core.AdapterLog;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;

public final class PackageInstallerAdapter extends IPackageInstaller.Stub {

    private static final String TAG = "OH_PkgInstaller";
    private static final String SESSIONS_SUBDIR = "westlake_pkg_sessions";

    private static volatile PackageInstallerAdapter sInstance;

    private final AtomicInteger mNextSessionId = new AtomicInteger(1000);
    private final ConcurrentHashMap<Integer, SessionImpl> mSessions = new ConcurrentHashMap<>();
    private final CopyOnWriteArrayList<IPackageInstallerCallback> mCallbacks =
            new CopyOnWriteArrayList<>();

    /** Optional root override for host unit tests. */
    private volatile File mRootDirOverride;

    public static PackageInstallerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (PackageInstallerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new PackageInstallerAdapter();
                }
            }
        }
        return sInstance;
    }

    PackageInstallerAdapter() {}

    /** Test-only staging root override. */
    void setRootDirForTest(File root) {
        mRootDirOverride = root;
    }

    private File resolveSessionsRoot() {
        File base = mRootDirOverride;
        if (base == null) {
            try {
                Application app = ActivityThread.currentApplication();
                if (app != null) {
                    base = app.getCacheDir();
                }
            } catch (Throwable ignored) {
            }
        }
        if (base == null) {
            throw new IllegalStateException("No app cacheDir available for PackageInstaller staging");
        }
        File root = new File(base, SESSIONS_SUBDIR);
        if (!root.exists() && !root.mkdirs() && !root.isDirectory()) {
            throw new IllegalStateException("Cannot create PackageInstaller staging dir: " + root);
        }
        return root;
    }

    /** Strict split filename guard preventing path traversal outside session dir. */
    static void validateSplitName(String name) {
        if (name == null || name.isEmpty()) {
            throw new IllegalArgumentException("Split name must not be empty");
        }
        if (".".equals(name) || "..".equals(name)) {
            throw new IllegalArgumentException("Invalid split name: " + name);
        }
        for (int i = 0; i < name.length(); i++) {
            char c = name.charAt(i);
            if (c == '/' || c == '\\' || c == '\0') {
                throw new IllegalArgumentException("Illegal character in split name: " + name);
            }
        }
    }

    private static void deleteRecursive(File f) {
        if (f == null || !f.exists()) return;
        if (f.isDirectory()) {
            File[] children = f.listFiles();
            if (children != null) {
                for (File child : children) {
                    deleteRecursive(child);
                }
            }
        }
        if (!f.delete()) {
            AdapterLog.w(TAG, "Failed to delete staged path: " + f);
        }
    }

    private void notifyCreated(int sessionId) {
        for (IPackageInstallerCallback cb : mCallbacks) {
            try {
                cb.onSessionCreated(sessionId);
            } catch (Throwable ignored) {}
        }
    }

    private void notifyProgress(int sessionId, float progress) {
        for (IPackageInstallerCallback cb : mCallbacks) {
            try {
                cb.onSessionProgressChanged(sessionId, progress);
            } catch (Throwable ignored) {}
        }
    }

    private void notifyBadging(int sessionId) {
        for (IPackageInstallerCallback cb : mCallbacks) {
            try {
                cb.onSessionBadgingChanged(sessionId);
            } catch (Throwable ignored) {}
        }
    }

    private void notifyFinished(int sessionId, boolean success) {
        for (IPackageInstallerCallback cb : mCallbacks) {
            try {
                cb.onSessionFinished(sessionId, success);
            } catch (Throwable ignored) {}
        }
    }

    // ---- IPackageInstaller core session lifecycle ----

    @Override
    public int createSession(PackageInstaller.SessionParams params,
            String installerPackageName, String installerAttributionTag, int userId) {
        if (params == null) {
            throw new IllegalArgumentException("SessionParams must not be null");
        }
        int sessionId = mNextSessionId.incrementAndGet();
        File root = resolveSessionsRoot();
        File stageDir = new File(root, "session_" + sessionId);
        if (!stageDir.mkdirs() && !stageDir.isDirectory()) {
            throw new IllegalStateException("Cannot create session stage dir: " + stageDir);
        }
        String pkg = installerPackageName;
        if (pkg == null || pkg.isEmpty()) {
            try {
                pkg = ActivityThread.currentPackageName();
            } catch (Throwable ignored) {}
        }
        int resolvedUserId = userId >= 0 ? userId : UserHandle.myUserId();
        SessionImpl session = new SessionImpl(this, sessionId, params, pkg,
                installerAttributionTag, resolvedUserId, Binder.getCallingUid(), stageDir);
        mSessions.put(sessionId, session);
        AdapterLog.i(TAG, "createSession: id=" + sessionId + " installer=" + pkg
                + " mode=" + params.mode + " dir=" + stageDir.getAbsolutePath());
        notifyCreated(sessionId);
        return sessionId;
    }

    @Override
    public void updateSessionAppIcon(int sessionId, Bitmap appIcon) {
        SessionImpl s = mSessions.get(sessionId);
        if (s != null) {
            s.setAppIcon(appIcon);
            notifyBadging(sessionId);
        }
    }

    @Override
    public void updateSessionAppLabel(int sessionId, String appLabel) {
        SessionImpl s = mSessions.get(sessionId);
        if (s != null) {
            s.setAppLabel(appLabel);
            notifyBadging(sessionId);
        }
    }

    @Override
    public void abandonSession(int sessionId) {
        SessionImpl s = mSessions.remove(sessionId);
        if (s != null) {
            s.abandonInternal();
            notifyFinished(sessionId, false);
        }
    }

    @Override
    public IPackageInstallerSession openSession(int sessionId) {
        SessionImpl s = mSessions.get(sessionId);
        if (s == null || s.isAbandoned()) {
            throw new SecurityException("Missing or abandoned session " + sessionId);
        }
        return s;
    }

    @Override
    public PackageInstaller.SessionInfo getSessionInfo(int sessionId) {
        SessionImpl s = mSessions.get(sessionId);
        return s != null && !s.isAbandoned() ? s.toSessionInfo() : null;
    }

    @Override
    public ParceledListSlice<PackageInstaller.SessionInfo> getAllSessions(int userId) {
        List<PackageInstaller.SessionInfo> out = new ArrayList<>();
        for (SessionImpl s : mSessions.values()) {
            if (!s.isAbandoned() && (userId < 0 || s.mUserId == userId)) {
                out.add(s.toSessionInfo());
            }
        }
        return new ParceledListSlice<>(out);
    }

    @Override
    public ParceledListSlice<PackageInstaller.SessionInfo> getMySessions(
            String installerPackageName, int userId) {
        List<PackageInstaller.SessionInfo> out = new ArrayList<>();
        for (SessionImpl s : mSessions.values()) {
            if (!s.isAbandoned()
                    && (userId < 0 || s.mUserId == userId)
                    && (installerPackageName == null
                        || installerPackageName.equals(s.mInstallerPackageName))) {
                out.add(s.toSessionInfo());
            }
        }
        return new ParceledListSlice<>(out);
    }

    @Override
    public ParceledListSlice<PackageInstaller.SessionInfo> getStagedSessions() {
        return new ParceledListSlice<>(Collections.emptyList());
    }

    @Override
    public void registerCallback(IPackageInstallerCallback callback, int userId) {
        if (callback != null && !mCallbacks.contains(callback)) {
            mCallbacks.add(callback);
        }
    }

    @Override
    public void unregisterCallback(IPackageInstallerCallback callback) {
        if (callback != null) {
            mCallbacks.remove(callback);
        }
    }

    // ---- IPackageInstaller fail-closed / unsupported system-installer ops ----

    private static void sendBlockedStatus(IntentSender statusReceiver, int sessionId, String msg) {
        if (statusReceiver == null) return;
        try {
            Intent fillIn = new Intent();
            fillIn.putExtra(PackageInstaller.EXTRA_SESSION_ID, sessionId);
            fillIn.putExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE_BLOCKED);
            fillIn.putExtra(PackageInstaller.EXTRA_STATUS_MESSAGE, msg);
            Application app = ActivityThread.currentApplication();
            if (app != null) {
                statusReceiver.sendIntent(app, 0, fillIn, null, null);
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "sendBlockedStatus failed: " + t);
        }
    }

    @Override
    public void uninstall(VersionedPackage versionedPackage, String callerPackageName, int flags,
            IntentSender statusReceiver, int userId) {
        sendBlockedStatus(statusReceiver, -1, "Uninstall requires OH system installer");
    }

    @Override
    public void uninstallExistingPackage(VersionedPackage versionedPackage,
            String callerPackageName, IntentSender statusReceiver, int userId) {
        sendBlockedStatus(statusReceiver, -1, "Uninstall requires OH system installer");
    }

    @Override
    public void installExistingPackage(String packageName, int installReason, int installFlags,
            IntentSender statusReceiver, int userId, List<String> whiteListedPermissions) {
        sendBlockedStatus(statusReceiver, -1, "Install existing requires OH system installer");
    }

    @Override
    public void setPermissionsResult(int sessionId, boolean accepted) {}

    @Override
    public void bypassNextStagedInstallerCheck(boolean value) {}

    @Override
    public void bypassNextAllowedApexUpdateCheck(boolean value) {}

    @Override
    public void setAllowUnlimitedSilentUpdates(String installerPackageName) {}

    @Override
    public void setSilentUpdatesThrottleTime(long throttleTimeInSeconds) {}

    @Override
    public void checkInstallConstraints(String packageName, List<String> packageNames,
            PackageInstaller.InstallConstraints constraints, RemoteCallback callback) {
        if (callback != null) {
            callback.sendResult(null);
        }
    }

    @Override
    public void waitForInstallConstraints(String packageName, List<String> packageNames,
            PackageInstaller.InstallConstraints constraints, IntentSender callback, long timeout) {
        sendBlockedStatus(callback, -1, "waitForInstallConstraints unsupported");
    }

    @Override
    public void requestArchive(String packageName, String callerPackageName, int flags,
            IntentSender statusReceiver, UserHandle userHandle) {
        sendBlockedStatus(statusReceiver, -1, "Archive unsupported on OH");
    }

    @Override
    public void requestUnarchive(String packageName, String callerPackageName,
            IntentSender statusReceiver, UserHandle userHandle) {
        sendBlockedStatus(statusReceiver, -1, "Unarchive unsupported on OH");
    }

    @Override
    public void installPackageArchived(ArchivedPackageParcel archivedPackageParcel,
            PackageInstaller.SessionParams params, IntentSender statusReceiver,
            String installerPackageName, UserHandle userHandle) {
        sendBlockedStatus(statusReceiver, -1, "Archived install unsupported on OH");
    }

    @Override
    public void reportUnarchivalStatus(int unarchiveId, int status, long requiredStorageBytes,
            PendingIntent userActionIntent, UserHandle userHandle) {}

    @Override
    public void disableVerificationForUid(int uid) {}

    @Override
    public int getDeveloperVerificationPolicy(int userId) {
        return 0;
    }

    @Override
    public boolean setDeveloperVerificationPolicy(int userId, int policy) {
        return false;
    }

    @Override
    public ComponentName getDeveloperVerificationServiceProvider() {
        return null;
    }

    @Override
    public String getDeveloperVerificationPolicyDelegatePackage(int userId) {
        return null;
    }

    @Override
    public PackageInstaller.DeveloperVerificationUserConfirmationInfo
            getDeveloperVerificationUserConfirmationInfo(int sessionId) {
        return null;
    }

    @Override
    public void setDeveloperVerificationUserResponse(int sessionId, int response) {}

    @Override
    public void addDeveloperVerificationExperiment(String packageName, int versionCode,
            int[] experimentIds) {}

    @Override
    public void clearDeveloperVerificationExperiment(String packageName) {}

    // =========================================================================
    // IPackageInstallerSession.Stub implementation (per-session sandbox dir)
    // =========================================================================

    static final class SessionImpl extends IPackageInstallerSession.Stub {
        private final PackageInstallerAdapter mOwner;
        final int mSessionId;
        final String mInstallerPackageName;
        final String mInstallerAttributionTag;
        final int mUserId;
        final int mInstallerUid;
        final File mStageDir;
        final int mMode;
        final int mInstallFlags;
        final int mInstallLocation;
        final int mInstallReason;
        final int mInstallScenario;
        final long mSizeBytes;
        final String mAppPackageName;
        final boolean mIsMultiPackage;
        final boolean mIsStaged;
        final boolean mApplicationEnabledSettingPersistent;
        final long mCreatedMillis;

        private final Object mLock = new Object();
        private final List<FileBridge> mBridges = new ArrayList<>();
        private final List<Integer> mChildSessionIds = new ArrayList<>();
        private String mAppLabel;
        private Bitmap mAppIcon;
        private float mProgress = 0f;
        private int mParentSessionId = -1;
        private boolean mSealed = false;
        private boolean mCommitted = false;
        private boolean mAbandoned = false;
        private long mUpdatedMillis;

        SessionImpl(PackageInstallerAdapter owner, int sessionId,
                PackageInstaller.SessionParams params, String installerPackageName,
                String installerAttributionTag, int userId, int installerUid, File stageDir) {
            mOwner = owner;
            mSessionId = sessionId;
            mInstallerPackageName = installerPackageName;
            mInstallerAttributionTag = installerAttributionTag;
            mUserId = userId;
            mInstallerUid = installerUid >= 0 ? installerUid : Process.myUid();
            mStageDir = stageDir;
            mMode = params.mode;
            mInstallFlags = params.installFlags;
            mInstallLocation = params.installLocation;
            mInstallReason = params.installReason;
            mInstallScenario = params.installScenario;
            mSizeBytes = params.sizeBytes;
            mAppPackageName = params.appPackageName;
            mAppLabel = params.appLabel;
            mAppIcon = params.appIcon;
            mIsMultiPackage = params.isMultiPackage;
            mIsStaged = params.isStaged;
            mApplicationEnabledSettingPersistent = params.applicationEnabledSettingPersistent;
            mCreatedMillis = System.currentTimeMillis();
            mUpdatedMillis = mCreatedMillis;
        }

        boolean isAbandoned() {
            synchronized (mLock) {
                return mAbandoned;
            }
        }

        void setAppLabel(String label) {
            synchronized (mLock) {
                mAppLabel = label;
                mUpdatedMillis = System.currentTimeMillis();
            }
        }

        void setAppIcon(Bitmap icon) {
            synchronized (mLock) {
                mAppIcon = icon;
                mUpdatedMillis = System.currentTimeMillis();
            }
        }

        private void assertWritableLocked() {
            if (mAbandoned) {
                throw new IllegalStateException("Session " + mSessionId + " is abandoned");
            }
            if (mSealed) {
                throw new IllegalStateException("Session " + mSessionId + " is sealed");
            }
        }

        private File stagedFileFor(String name) {
            validateSplitName(name);
            return new File(mStageDir, name);
        }

        PackageInstaller.SessionInfo toSessionInfo() {
            synchronized (mLock) {
                PackageInstaller.SessionInfo info = new PackageInstaller.SessionInfo();
                info.sessionId = mSessionId;
                info.userId = mUserId;
                info.installerPackageName = mInstallerPackageName;
                info.installerAttributionTag = mInstallerAttributionTag;
                info.installerUid = mInstallerUid;
                info.progress = mProgress;
                info.sealed = mSealed;
                info.active = !mAbandoned && !mCommitted;
                info.mode = mMode;
                info.installReason = mInstallReason;
                info.installScenario = mInstallScenario;
                info.sizeBytes = mSizeBytes;
                info.appPackageName = mAppPackageName;
                info.appIcon = mAppIcon;
                info.appLabel = mAppLabel;
                info.installLocation = mInstallLocation;
                info.installFlags = mInstallFlags;
                info.isMultiPackage = mIsMultiPackage;
                info.isStaged = mIsStaged;
                info.isCommitted = mCommitted;
                info.parentSessionId = mParentSessionId;
                info.childSessionIds = getChildSessionIds();
                info.createdMillis = mCreatedMillis;
                info.updatedMillis = mUpdatedMillis;
                info.applicationEnabledSettingPersistent = mApplicationEnabledSettingPersistent;
                return info;
            }
        }

        @Override
        public void setClientProgress(float progress) {
            float clamped = Math.max(0f, Math.min(1f, progress));
            synchronized (mLock) {
                mProgress = clamped;
                mUpdatedMillis = System.currentTimeMillis();
            }
            mOwner.notifyProgress(mSessionId, clamped);
        }

        @Override
        public void addClientProgress(float progress) {
            float updated;
            synchronized (mLock) {
                mProgress = Math.max(0f, Math.min(1f, mProgress + progress));
                mUpdatedMillis = System.currentTimeMillis();
                updated = mProgress;
            }
            mOwner.notifyProgress(mSessionId, updated);
        }

        @Override
        public String[] getNames() {
            synchronized (mLock) {
                if (mAbandoned) {
                    throw new IllegalStateException("Session " + mSessionId + " is abandoned");
                }
                String[] raw = mStageDir.list();
                if (raw == null) return new String[0];
                Arrays.sort(raw);
                return raw;
            }
        }

        @Override
        public ParcelFileDescriptor openWrite(String name, long offsetBytes, long lengthBytes) {
            if (offsetBytes < 0) {
                throw new IllegalArgumentException("offsetBytes must be >= 0");
            }
            File target = stagedFileFor(name);
            synchronized (mLock) {
                assertWritableLocked();
                try {
                    if (!mStageDir.exists() && !mStageDir.mkdirs() && !mStageDir.isDirectory()) {
                        throw new IllegalStateException("Stage dir vanished: " + mStageDir);
                    }
                    ParcelFileDescriptor targetPfd = ParcelFileDescriptor.open(
                            target,
                            ParcelFileDescriptor.MODE_CREATE
                                    | ParcelFileDescriptor.MODE_READ_WRITE);
                    if (offsetBytes > 0) {
                        Os.lseek(targetPfd.getFileDescriptor(), offsetBytes, OsConstants.SEEK_SET);
                    }
                    mUpdatedMillis = System.currentTimeMillis();
                    if (PackageInstaller.ENABLE_REVOCABLE_FD) {
                        return targetPfd;
                    }
                    FileBridge bridge = new FileBridge();
                    bridge.setTargetFile(targetPfd);
                    bridge.start();
                    mBridges.removeIf(FileBridge::isClosed);
                    mBridges.add(bridge);
                    return bridge.getClientSocket();
                } catch (Exception e) {
                    throw new IllegalStateException("openWrite failed for " + name, e);
                }
            }
        }

        @Override
        public ParcelFileDescriptor openRead(String name) {
            File target = stagedFileFor(name);
            synchronized (mLock) {
                if (mAbandoned) {
                    throw new IllegalStateException("Session " + mSessionId + " is abandoned");
                }
                try {
                    return ParcelFileDescriptor.open(target, ParcelFileDescriptor.MODE_READ_ONLY);
                } catch (IOException e) {
                    throw new IllegalStateException("openRead failed for " + name, e);
                }
            }
        }

        @Override
        public void write(String name, long offsetBytes, long lengthBytes,
                ParcelFileDescriptor incomingFd) {
            if (incomingFd == null) {
                throw new IllegalArgumentException("incomingFd must not be null");
            }
            if (offsetBytes < 0) {
                throw new IllegalArgumentException("offsetBytes must be >= 0");
            }
            File target = stagedFileFor(name);
            synchronized (mLock) {
                assertWritableLocked();
                try (FileInputStream in = new FileInputStream(incomingFd.getFileDescriptor());
                     FileOutputStream out = new FileOutputStream(target, offsetBytes > 0)) {
                    if (offsetBytes > 0) {
                        out.getChannel().position(offsetBytes);
                    }
                    byte[] buf = new byte[8192];
                    long remaining = lengthBytes >= 0 ? lengthBytes : Long.MAX_VALUE;
                    while (remaining > 0) {
                        int toRead = (int) Math.min(buf.length, remaining);
                        int n = in.read(buf, 0, toRead);
                        if (n <= 0) break;
                        out.write(buf, 0, n);
                        if (lengthBytes >= 0) remaining -= n;
                    }
                    out.getFD().sync();
                    mUpdatedMillis = System.currentTimeMillis();
                } catch (IOException e) {
                    throw new IllegalStateException("write failed for " + name, e);
                }
            }
        }

        @Override
        public void stageViaHardLink(String target) {
            throw new UnsupportedOperationException("stageViaHardLink unsupported");
        }

        @Override
        public void setChecksums(String name, Checksum[] checksums, byte[] signature) {}

        @Override
        public void requestChecksums(String name, int optional, int required,
                List trustedInstallers, IOnChecksumsReadyListener statusReceiver) {
            if (statusReceiver != null) {
                try {
                    statusReceiver.onChecksumsReady(Collections.emptyList());
                } catch (RemoteException ignored) {}
            }
        }

        @Override
        public void removeSplit(String splitName) {
            File target = stagedFileFor(splitName);
            synchronized (mLock) {
                assertWritableLocked();
                if (target.exists() && !target.delete()) {
                    AdapterLog.w(TAG, "removeSplit failed to delete " + target);
                }
                mUpdatedMillis = System.currentTimeMillis();
            }
        }

        @Override
        public void close() {
            closeBridges();
        }

        @Override
        public void commit(IntentSender statusReceiver, boolean forTransfer) {
            synchronized (mLock) {
                if (mAbandoned) {
                    throw new IllegalStateException("Session " + mSessionId + " is abandoned");
                }
                mSealed = true;
                mCommitted = true;
                mUpdatedMillis = System.currentTimeMillis();
            }
            closeBridges();
            AdapterLog.i(TAG, "commit(id=" + mSessionId
                    + "): fail-closed STATUS_FAILURE_BLOCKED (no OH system install consent)");
            sendBlockedStatus(statusReceiver, mSessionId,
                    "APK install commit requires OH system installer");
            mOwner.notifyFinished(mSessionId, false);
        }

        @Override
        public void transfer(String packageName) {
            throw new SecurityException("Session transfer unsupported");
        }

        @Override
        public void abandon() {
            mOwner.abandonSession(mSessionId);
        }

        void abandonInternal() {
            synchronized (mLock) {
                if (mAbandoned) return;
                mAbandoned = true;
                mUpdatedMillis = System.currentTimeMillis();
            }
            closeBridges();
            deleteRecursive(mStageDir);
            AdapterLog.i(TAG, "abandonSession: id=" + mSessionId + " cleaned " + mStageDir);
        }

        private void closeBridges() {
            List<FileBridge> toClose;
            synchronized (mLock) {
                toClose = new ArrayList<>(mBridges);
                mBridges.clear();
            }
            for (FileBridge b : toClose) {
                try {
                    b.forceClose();
                } catch (Throwable ignored) {}
            }
        }

        @Override
        public void seal() {
            synchronized (mLock) {
                assertWritableLocked();
                mSealed = true;
                mUpdatedMillis = System.currentTimeMillis();
            }
            closeBridges();
        }

        @Override
        public boolean isMultiPackage() {
            return mIsMultiPackage;
        }

        @Override
        public DataLoaderParamsParcel getDataLoaderParams() {
            return null;
        }

        @Override
        public void addFile(int location, String name, long lengthBytes, byte[] metadata,
                byte[] signature) {}

        @Override
        public void removeFile(int location, String name) {}

        @Override
        public int[] getChildSessionIds() {
            synchronized (mLock) {
                int[] ids = new int[mChildSessionIds.size()];
                for (int i = 0; i < ids.length; i++) {
                    ids[i] = mChildSessionIds.get(i);
                }
                return ids;
            }
        }

        @Override
        public void addChildSessionId(int childSessionId) {
            synchronized (mLock) {
                assertWritableLocked();
                if (!mChildSessionIds.contains(childSessionId)) {
                    mChildSessionIds.add(childSessionId);
                }
            }
        }

        @Override
        public void removeChildSessionId(int childSessionId) {
            synchronized (mLock) {
                assertWritableLocked();
                mChildSessionIds.remove(Integer.valueOf(childSessionId));
            }
        }

        @Override
        public int getParentSessionId() {
            synchronized (mLock) {
                return mParentSessionId;
            }
        }

        @Override
        public boolean isStaged() {
            return mIsStaged;
        }

        @Override
        public int getInstallFlags() {
            return mInstallFlags;
        }

        @Override
        public void requestUserPreapproval(PackageInstaller.PreapprovalDetails details,
                IntentSender statusReceiver) {
            sendBlockedStatus(statusReceiver, mSessionId, "Preapproval unsupported");
        }

        @Override
        public boolean isApplicationEnabledSettingPersistent() {
            return mApplicationEnabledSettingPersistent;
        }

        @Override
        public boolean isRequestUpdateOwnership() {
            return false;
        }

        @Override
        public ParcelFileDescriptor openWriteAppMetadata() {
            return openWrite("app_metadata", 0, -1);
        }

        @Override
        public void removeAppMetadata() {
            removeSplit("app_metadata");
        }

        @Override
        public ParcelFileDescriptor getAppMetadataFd() {
            return openRead("app_metadata");
        }

        @Override
        public void setPreVerifiedDomains(DomainSet preVerifiedDomains) {}

        @Override
        public DomainSet getPreVerifiedDomains() {
            return null;
        }

        @Override
        public List<String> fetchPackageNames() {
            if (mAppPackageName != null && !mAppPackageName.isEmpty()) {
                return Collections.singletonList(mAppPackageName);
            }
            return Collections.emptyList();
        }
    }
}
