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
 * Commit fails closed (STATUS_FAILURE_BLOCKED) for all unprivileged callers.
 * Under persist.oh.adapter.gms_d2=true, ONLY the cryptographically pinned
 * official Google Play Store (com.android.vending, verified both here and
 * authoritatively inside OpenHarmony BMS against VENDING_SIGNER) may commit
 * staged .apk splits via OpenHarmony BMS StreamInstall.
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
import adapter.core.GmsD2Feature;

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
    private static final String VENDING_PACKAGE = "com.android.vending";
    private static final String VENDING_SIGNER =
            "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
    private static final int OH_UID_USER_RANGE = 200000;
    private static final int OH_DEFAULT_USER_ID = 100;
    /** Matches {@code PackageInstaller.EXTRA_LEGACY_STATUS} (AOSP @hide). */
    static final String EXTRA_LEGACY_STATUS = "android.content.pm.extra.LEGACY_STATUS";
    private static final int LEGACY_INSTALL_SUCCEEDED = 1;
    private static final int LEGACY_INSTALL_FAILED_INVALID_APK = -2;
    private static final int LEGACY_INSTALL_FAILED_INSUFFICIENT_STORAGE = -4;
    private static final int LEGACY_INSTALL_FAILED_UPDATE_INCOMPATIBLE = -7;
    private static final int LEGACY_INSTALL_FAILED_CPU_ABI_INCOMPATIBLE = -16;
    private static final int LEGACY_INSTALL_FAILED_VERIFICATION_FAILURE = -22;
    private static final int LEGACY_INSTALL_FAILED_INTERNAL_ERROR = -110;

    interface CommitBridge {
        String commit(String[] apkPaths, String[] streamNames, int ohUserId);
    }

    private static volatile PackageInstallerAdapter sInstance;

    private final AtomicInteger mNextSessionId = new AtomicInteger(1000);
    private final java.security.SecureRandom mSessionIdRandom = new java.security.SecureRandom();
    private final ConcurrentHashMap<Integer, SessionImpl> mSessions = new ConcurrentHashMap<>();
    private final CopyOnWriteArrayList<IPackageInstallerCallback> mCallbacks =
            new CopyOnWriteArrayList<>();

    /** Optional root override for host unit tests. */
    private volatile File mRootDirOverride;
    /** Optional commit delegate override for host unit tests. */
    private volatile CommitBridge mCommitBridgeOverride;

    private static native String nativeCommitStagedApks(
            String[] apkPaths, String[] streamNames, int ohUserId);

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

    /** Test-only BMS commit bridge override. */
    void setCommitBridgeForTest(CommitBridge bridge) {
        mCommitBridgeOverride = bridge;
    }

    /**
     * Defense-in-depth check before invoking OH BMS StreamInstall.
     * OpenHarmony BMS authoritatively re-verifies callingUid, AccessTokenID,
     * bundleType==APP_ANDROID, enabled, and VENDING_SIGNER inside foundation.
     */
    boolean isVerifiedOfficialVendingCommit() {
        return isVerifiedOfficialVendingCaller();
    }

    static boolean isVerifiedOfficialVendingCaller() {
        if (!GmsD2Feature.enabled()) {
            return false;
        }
        String pkg;
        try {
            pkg = ActivityThread.currentPackageName();
        } catch (Throwable ignored) {
            return false;
        }
        if (!VENDING_PACKAGE.equals(pkg)) {
            return false;
        }
        int uid = Process.myUid();
        if (uid <= 0) {
            return false;
        }
        try {
            PackageManagerAdapter.D2Installation inst =
                    PackageManagerAdapter.d2Installation(uid, VENDING_PACKAGE);
            return inst != null
                    && VENDING_PACKAGE.equals(inst.bundle())
                    && inst.uid() == uid
                    && inst.token() != 0
                    && VENDING_SIGNER.equalsIgnoreCase(inst.fingerprint());
        } catch (Throwable t) {
            AdapterLog.w(TAG, "Vending commit identity check failed: " + t);
            return false;
        }
    }

    static boolean isVerifiedOfficialVendingPackage(String packageName, int userId) {
        return VENDING_PACKAGE.equals(packageName)
                && userId == UserHandle.myUserId()
                && isVerifiedOfficialVendingCaller();
    }

    static boolean isNonApkCompanionName(String name) {
        if (name == null) return false;
        String lower = name.toLowerCase(java.util.Locale.ROOT);
        return lower.endsWith(".dm")
                || lower.endsWith(".sdm")
                || lower.endsWith(".fsv_sig")
                || lower.endsWith(".idsig")
                || lower.endsWith(".prof");
    }

    static String normalizeStreamApkName(String splitName) {
        validateSplitName(splitName);
        if (splitName.endsWith(".apk") || splitName.endsWith(".APK")) {
            return splitName.substring(0, splitName.length() - 4) + ".apk";
        }
        return splitName + ".apk";
    }

    static int mapOhInstallErrorToStatus(int ohErrCode, String message) {
        String lower = message == null ? "" : message.toLowerCase(java.util.Locale.ROOT);
        if (lower.contains("space") || lower.contains("storage") || lower.contains("enospc")) {
            return PackageInstaller.STATUS_FAILURE_STORAGE;
        }
        if (lower.contains("signature") || lower.contains("inconsistent") || lower.contains("conflict")
                || lower.contains("downgrade")) {
            return PackageInstaller.STATUS_FAILURE_CONFLICT;
        }
        if (lower.contains("abi") || lower.contains("incompatible") || lower.contains("sdk")) {
            return PackageInstaller.STATUS_FAILURE_INCOMPATIBLE;
        }
        if (lower.contains("permission") || lower.contains("denied") || lower.contains("blocked")) {
            return PackageInstaller.STATUS_FAILURE_BLOCKED;
        }
        if (lower.contains("invalid") || lower.contains("parse") || lower.contains("missing_split")) {
            return PackageInstaller.STATUS_FAILURE_INVALID;
        }
        return ohErrCode == 0 ? PackageInstaller.STATUS_SUCCESS : PackageInstaller.STATUS_FAILURE;
    }

    private String invokeCommitBridge(String[] apkPaths, String[] streamNames, int ohUserId) {
        CommitBridge testBridge = mCommitBridgeOverride;
        if (testBridge != null) {
            return testBridge.commit(apkPaths, streamNames, ohUserId);
        }
        try {
            String res = nativeCommitStagedApks(apkPaths, streamNames, ohUserId);
            return res != null ? res : "ERR:-1:null native commit result";
        } catch (LinkageError le) {
            AdapterLog.w(TAG, "nativeCommitStagedApks linkage unavailable: " + le);
            return "ERR:-2:native BMS installer bridge unavailable";
        } catch (Throwable t) {
            AdapterLog.w(TAG, "nativeCommitStagedApks threw: " + t);
            return "ERR:-3:" + t;
        }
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
        File root = resolveSessionsRoot();
        int sessionId = -1;
        File stageDir = null;
        // Allocate a non-colliding session ID and atomically create a fresh empty
        // staging directory so sibling processes (e.g. main + :background) and
        // restarted sub-processes never inherit stale APKs from a prior session.
        for (int attempt = 0; attempt < 64; attempt++) {
            int candidate = 1000 + mSessionIdRandom.nextInt(Integer.MAX_VALUE - 2000);
            File candidateDir = new File(root, "session_" + candidate);
            if (!mSessions.containsKey(candidate) && !candidateDir.exists() && candidateDir.mkdir()) {
                sessionId = candidate;
                stageDir = candidateDir;
                break;
            }
        }
        if (stageDir == null) {
            sessionId = mNextSessionId.incrementAndGet();
            stageDir = new File(root, "session_" + sessionId);
            deleteRecursive(stageDir);
            if (!stageDir.mkdirs() && !stageDir.isDirectory()) {
                throw new IllegalStateException("Cannot create session stage dir: " + stageDir);
            }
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

    static int mapStatusToLegacyStatus(int status) {
        switch (status) {
            case PackageInstaller.STATUS_SUCCESS:
                return LEGACY_INSTALL_SUCCEEDED;
            case PackageInstaller.STATUS_FAILURE_BLOCKED:
                return LEGACY_INSTALL_FAILED_VERIFICATION_FAILURE;
            case PackageInstaller.STATUS_FAILURE_INVALID:
                return LEGACY_INSTALL_FAILED_INVALID_APK;
            case PackageInstaller.STATUS_FAILURE_CONFLICT:
                return LEGACY_INSTALL_FAILED_UPDATE_INCOMPATIBLE;
            case PackageInstaller.STATUS_FAILURE_STORAGE:
                return LEGACY_INSTALL_FAILED_INSUFFICIENT_STORAGE;
            case PackageInstaller.STATUS_FAILURE_INCOMPATIBLE:
                return LEGACY_INSTALL_FAILED_CPU_ABI_INCOMPATIBLE;
            default:
                return LEGACY_INSTALL_FAILED_INTERNAL_ERROR;
        }
    }

    private static void sendCommitStatus(IntentSender statusReceiver, int sessionId,
            int status, String msg, String appPackageName) {
        if (statusReceiver == null) return;
        try {
            Intent fillIn = new Intent();
            fillIn.putExtra(PackageInstaller.EXTRA_SESSION_ID, sessionId);
            fillIn.putExtra(PackageInstaller.EXTRA_STATUS, status);
            fillIn.putExtra(EXTRA_LEGACY_STATUS, mapStatusToLegacyStatus(status));
            fillIn.putExtra(PackageInstaller.EXTRA_STATUS_MESSAGE, msg != null ? msg : "");
            if (appPackageName != null && !appPackageName.isEmpty()) {
                fillIn.putExtra(PackageInstaller.EXTRA_PACKAGE_NAME, appPackageName);
            }
            Application app = ActivityThread.currentApplication();
            if (app != null) {
                statusReceiver.sendIntent(app, 0, fillIn, null, null);
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "sendCommitStatus(status=" + status + ") failed: " + t);
        }
    }

    private static void sendBlockedStatus(IntentSender statusReceiver, int sessionId, String msg) {
        sendCommitStatus(statusReceiver, sessionId, PackageInstaller.STATUS_FAILURE_BLOCKED, msg, null);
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
        final File mAppMetadataFile;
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
            mAppMetadataFile = new File(stageDir.getParentFile(), "session_" + sessionId + ".app_metadata");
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

        private static final class StagedBatch {
            final SessionImpl session;
            final String[] apkPaths;
            final String[] streamNames;

            StagedBatch(SessionImpl session, String[] apkPaths, String[] streamNames) {
                this.session = session;
                this.apkPaths = apkPaths;
                this.streamNames = streamNames;
            }
        }

        private StagedBatch collectStagedBatch() throws IOException {
            String[] names = getNames();
            if (names.length == 0) {
                return new StagedBatch(this, new String[0], new String[0]);
            }
            File canonicalStage = mStageDir.getCanonicalFile();
            List<String> paths = new ArrayList<>(names.length);
            List<String> streams = new ArrayList<>(names.length);
            java.util.HashSet<String> seenStreams = new java.util.HashSet<>();
            for (String name : names) {
                File f = new File(mStageDir, name).getCanonicalFile();
                if (!canonicalStage.equals(f.getParentFile()) || !f.isFile()) {
                    throw new SecurityException("Staged split escaped session dir: " + name);
                }
                if (isNonApkCompanionName(name)) {
                    AdapterLog.i(TAG, "commit(id=" + mSessionId
                            + "): skipping non-APK companion " + name);
                    continue;
                }
                String streamName = normalizeStreamApkName(name);
                if (!seenStreams.add(streamName)) {
                    streamName = "split_" + paths.size() + "_" + streamName;
                }
                paths.add(f.getAbsolutePath());
                streams.add(streamName);
            }
            return new StagedBatch(this,
                    paths.toArray(new String[0]),
                    streams.toArray(new String[0]));
        }

        private void sealForCommit() {
            synchronized (mLock) {
                if (mAbandoned) {
                    throw new IllegalStateException("Session " + mSessionId + " is abandoned");
                }
                mSealed = true;
                mCommitted = true;
                mUpdatedMillis = System.currentTimeMillis();
            }
            closeBridges();
        }

        private void executeVendingCommit(IntentSender statusReceiver,
                List<SessionImpl> targetSessions) {
            int ohUserId = Process.myUid() / OH_UID_USER_RANGE;
            if (ohUserId <= 0) {
                ohUserId = OH_DEFAULT_USER_ID;
            }
            boolean allOk = true;
            int failStatus = PackageInstaller.STATUS_FAILURE;
            String failMsg = "";
            List<String> installedPkgs = new ArrayList<>();
            try {
                List<StagedBatch> batches = new ArrayList<>(targetSessions.size());
                for (SessionImpl s : targetSessions) {
                    StagedBatch batch = s.collectStagedBatch();
                    if (batch.apkPaths.length == 0) {
                        allOk = false;
                        failStatus = PackageInstaller.STATUS_FAILURE_INVALID;
                        failMsg = "No staged APK files in session " + s.mSessionId;
                        break;
                    }
                    batches.add(batch);
                }
                if (allOk) {
                    for (StagedBatch batch : batches) {
                        AdapterLog.i(TAG, "commit(id=" + batch.session.mSessionId
                                + " pkg=" + batch.session.mAppPackageName
                                + " splits=" + batch.apkPaths.length
                                + " user=" + ohUserId + "): streaming to OH BMS");
                        String result = mOwner.invokeCommitBridge(
                                batch.apkPaths, batch.streamNames, ohUserId);
                        if ("OK".equals(result)) {
                            if (batch.session.mAppPackageName != null
                                    && !batch.session.mAppPackageName.isEmpty()) {
                                installedPkgs.add(batch.session.mAppPackageName);
                            }
                        } else {
                            allOk = false;
                            int code = -1;
                            String msg = result != null ? result : "install failed";
                            if (result != null && result.startsWith("ERR:")) {
                                int second = result.indexOf(':', 4);
                                if (second > 4) {
                                    try {
                                        code = Integer.parseInt(result.substring(4, second));
                                    } catch (NumberFormatException ignored) {}
                                    msg = result.substring(second + 1);
                                }
                            }
                            failStatus = mapOhInstallErrorToStatus(code, msg);
                            failMsg = "OH BMS install failed (code=" + code + "): " + msg;
                            AdapterLog.w(TAG, "commit(id=" + batch.session.mSessionId + "): " + failMsg);
                            break;
                        }
                    }
                }
            } catch (Throwable t) {
                allOk = false;
                failStatus = PackageInstaller.STATUS_FAILURE;
                failMsg = "Commit error: " + t;
                AdapterLog.w(TAG, "commit(id=" + mSessionId + ") threw: " + t);
            }

            try {
                if (allOk) {
                    if (installedPkgs.isEmpty()) {
                        try {
                            PackageManagerAdapter.onPackageChanged("android.intent.action.PACKAGE_ADDED", "");
                        } catch (Throwable ignored) {}
                    } else {
                        for (String pkg : installedPkgs) {
                            try {
                                PackageManagerAdapter.onPackageChanged("android.intent.action.PACKAGE_ADDED", pkg);
                            } catch (Throwable ignored) {}
                        }
                    }
                    AdapterLog.i(TAG, "commit(id=" + mSessionId + " pkg=" + mAppPackageName
                            + "): INSTALL_SUCCEEDED");
                    mOwner.notifyProgress(mSessionId, 1.0f);
                    sendCommitStatus(statusReceiver, mSessionId, PackageInstaller.STATUS_SUCCESS,
                            "INSTALL_SUCCEEDED", mAppPackageName);
                    mOwner.notifyFinished(mSessionId, true);
                } else {
                    sendCommitStatus(statusReceiver, mSessionId, failStatus, failMsg, mAppPackageName);
                    mOwner.notifyFinished(mSessionId, false);
                }
            } finally {
                for (SessionImpl s : targetSessions) {
                    mOwner.mSessions.remove(s.mSessionId, s);
                    deleteRecursive(s.mStageDir);
                    s.mAppMetadataFile.delete();
                }
                mOwner.mSessions.remove(mSessionId, this);
                deleteRecursive(mStageDir);
                mAppMetadataFile.delete();
            }
        }

        @Override
        public void commit(IntentSender statusReceiver, boolean forTransfer) {
            sealForCommit();
            if (!mOwner.isVerifiedOfficialVendingCommit()) {
                AdapterLog.i(TAG, "commit(id=" + mSessionId
                        + "): fail-closed STATUS_FAILURE_BLOCKED (no OH system install consent)");
                sendCommitStatus(statusReceiver, mSessionId, PackageInstaller.STATUS_FAILURE_BLOCKED,
                        "APK install commit requires OH system installer", mAppPackageName);
                mOwner.notifyFinished(mSessionId, false);
                return;
            }
            List<SessionImpl> targets = new ArrayList<>();
            if (mIsMultiPackage) {
                int[] childIds = getChildSessionIds();
                for (int cid : childIds) {
                    SessionImpl child = mOwner.mSessions.get(cid);
                    if (child != null && !child.isAbandoned()) {
                        child.sealForCommit();
                        targets.add(child);
                    }
                }
                if (targets.isEmpty()) {
                    sendCommitStatus(statusReceiver, mSessionId,
                            PackageInstaller.STATUS_FAILURE_INVALID,
                            "Multi-package session has no active child sessions",
                            mAppPackageName);
                    mOwner.notifyFinished(mSessionId, false);
                    return;
                }
            } else {
                targets.add(this);
            }

            if (mOwner.mCommitBridgeOverride != null) {
                executeVendingCommit(statusReceiver, targets);
                return;
            }
            Thread worker = new Thread(
                    () -> executeVendingCommit(statusReceiver, targets),
                    "WL-PkgCommit-" + mSessionId);
            worker.setDaemon(true);
            worker.start();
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
            mAppMetadataFile.delete();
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
            synchronized (mLock) {
                assertWritableLocked();
                try {
                    File parent = mAppMetadataFile.getParentFile();
                    if (parent != null && !parent.exists() && !parent.mkdirs() && !parent.isDirectory()) {
                        throw new IllegalStateException("Metadata dir vanished: " + parent);
                    }
                    ParcelFileDescriptor targetPfd = ParcelFileDescriptor.open(
                            mAppMetadataFile,
                            ParcelFileDescriptor.MODE_CREATE
                                    | ParcelFileDescriptor.MODE_TRUNCATE
                                    | ParcelFileDescriptor.MODE_READ_WRITE);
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
                    throw new IllegalStateException("openWriteAppMetadata failed", e);
                }
            }
        }

        @Override
        public void removeAppMetadata() {
            synchronized (mLock) {
                assertWritableLocked();
                if (mAppMetadataFile.exists() && !mAppMetadataFile.delete()) {
                    AdapterLog.w(TAG, "removeAppMetadata failed to delete " + mAppMetadataFile);
                }
                mUpdatedMillis = System.currentTimeMillis();
            }
        }

        @Override
        public ParcelFileDescriptor getAppMetadataFd() {
            synchronized (mLock) {
                if (mAbandoned) {
                    throw new IllegalStateException("Session " + mSessionId + " is abandoned");
                }
                try {
                    return ParcelFileDescriptor.open(mAppMetadataFile, ParcelFileDescriptor.MODE_READ_ONLY);
                } catch (IOException e) {
                    throw new IllegalStateException("getAppMetadataFd failed", e);
                }
            }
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
