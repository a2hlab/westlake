/*
 * StorageManagerAdapter.java
 *
 * IStorageManager adapter: routes Android storage-manager ("mount" service)
 * queries to OpenHarmony.  Installed via OHServiceManager.lookupAdapter("mount")
 * so ServiceManager.getService("mount") — including the static
 * StorageManager.getVolumeList() path (StorageManager.java:1379) — returns this.
 *
 * Why this exists: android.app.NativeActivity.onCreate (NativeActivity.java:170-171)
 * calls getObbDir()/getExternalFilesDir(null), which route through
 * Environment.getExternalDirs() -> StorageManager.getVolumeList() ->
 * IStorageManager.getVolumeList().  Without an adapter the binder is null -> NPE.
 *
 * Design: doc/design/sub-service/Storage_Manager_Adapter_design.html
 *
 * No-Stub discipline (CLAUDE.md): this is NOT a stub.
 *   - REAL (3): getVolumeList returns a single primary emulated StorageVolume whose
 *     mPath is a writable directory inside the app's OH sandbox when it is available.
 *     Otherwise [PARTIAL] returns the AOSP MEDIA_REMOVED primary without creating
 *     the legacy path. mkdirs does a recursive mkdir; getExternalStorageMountMode
 *     reports the real (default, writable) mount mode.
 *   - NO-OP (7): advisory/listener voids where "do nothing" is the correct OH
 *     behaviour (no storage hot-plug events / OH manages maintenance).  Logged.
 *   - THROW (47): every other method throws UnsupportedOperationException rather
 *     than fake-return a default — so any unexpected dependency surfaces loudly
 *     and gets a real implementation (Phase 2/3) instead of a silent stub.
 */
package adapter.storage;

import android.app.ActivityThread;
import android.app.Application;
import android.app.LoadedApk;
import android.app.PendingIntent;
import android.content.pm.IPackageMoveObserver;
import android.content.res.ObbInfo;
import android.content.res.Resources;
import android.os.Environment;
import android.os.IVoldTaskListener;
import android.os.ParcelFileDescriptor;
import android.os.ParcelableException;
import android.os.Process;
import android.os.RemoteException;
import android.os.UserHandle;
import android.os.storage.DiskInfo;
import android.os.storage.IObbActionListener;
import android.os.storage.IStorageEventListener;
import android.os.storage.IStorageManager;
import android.os.storage.IStorageShutdownObserver;
import android.os.storage.StorageVolume;
import android.os.storage.VolumeInfo;
import android.os.storage.VolumeRecord;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import adapter.core.AdapterLog;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class StorageManagerAdapter extends IStorageManager.Stub implements IStorageManager {

    private static final String TAG = "OH_StorageAdapter";

    // Method classification -- one vocabulary across every Framework-service
    // adapter (adapter.core.AdapterLog, design doc §4.3).  This file classifies
    // with section comments today; the helpers are the runtime counterpart that
    // any method added from now on must use, so the classification is greppable
    // in a log and not only in the source.
    private static void logBridged(String m)  { AdapterLog.bridged(TAG, m); }
    private static void logPartial(String m)  { AdapterLog.partial(TAG, m); }
    private static void logNoEquiv(String m)  { AdapterLog.noEquiv(TAG, m); }
    private static void logDeferred(String m) { AdapterLog.deferred(TAG, m); }
    private static SecurityException systemOnly(String m) {
        return AdapterLog.systemOnly(TAG, m);
    }

    private static volatile StorageManagerAdapter sInstance;

    public static StorageManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (StorageManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new StorageManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private StorageManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"mount\" → OH storage_service / app sandbox)");
    }

    private final StorageQuotaLogic mQuotaLogic = new StorageQuotaLogic(new QuotaHost());

    private final class QuotaHost implements StorageQuotaLogic.Host {
        @Override
        public int callingUid() {
            return Process.myUid();
        }

        @Override
        public String dataDirectory() {
            return Environment.getDataDirectory().getPath();
        }

        @Override
        public long totalSpace(String path) {
            return new File(path).getTotalSpace();
        }

        @Override
        public long usableSpace(String path) {
            return new File(path).getUsableSpace();
        }

        @Override
        public String[] ownCacheDirs() {
            List<String> dirs = new ArrayList<>(3);
            try {
                Application app = ActivityThread.currentApplication();
                String dataDir = null;
                String pkg = ActivityThread.currentPackageName();
                if (app != null && app.getApplicationInfo() != null) {
                    dataDir = app.getApplicationInfo().dataDir;
                    if (pkg == null) pkg = app.getPackageName();
                } else if (pkg != null) {
                    ActivityThread thread = ActivityThread.currentActivityThread();
                    LoadedApk bound = thread == null ? null : thread.peekPackageInfo(pkg, true);
                    if (bound != null && bound.getApplicationInfo() != null) {
                        dataDir = bound.getApplicationInfo().dataDir;
                    }
                }
                if (dataDir != null && !dataDir.isEmpty()) {
                    dirs.add(new File(dataDir, "cache").getPath());
                    dirs.add(new File(dataDir, "code_cache").getPath());
                    if (pkg != null && !pkg.isEmpty()) {
                        dirs.add(new File(new File(dataDir, "ext"),
                                "Android/data/" + pkg + "/cache").getPath());
                    }
                }
            } catch (RuntimeException | LinkageError e) {
                AdapterLog.w(TAG, "ownCacheDirs: failed to resolve app cache paths: " + e);
            }
            return dirs.toArray(new String[0]);
        }

        @Override
        public StorageQuotaLogic.Stat lstat(String path) {
            try {
                StructStat s = Os.lstat(path);
                return new StorageQuotaLogic.Stat(OsConstants.S_ISDIR(s.st_mode),
                        OsConstants.S_ISLNK(s.st_mode), s.st_blocks, s.st_dev, s.st_ino);
            } catch (ErrnoException e) {
                return null;
            }
        }

        @Override
        public String[] list(String path) {
            return new File(path).list();
        }

        @Override
        public SecurityException systemOnly(String method) {
            return AdapterLog.systemOnly(TAG, method);
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.partial(TAG, message);
        }
    }

    // --- native bridge (liboh_adapter_bridge.so, runs in app process / app uid) ---

    /** Resolve + create the app's writable external-storage root inside the OH
     *  sandbox; returns absolute path, or "" on failure. */
    private static native String nativeResolveAppExternalRoot(String bundleName, int userId);

    /** Recursive mkdir of an absolute path the app owns; returns true on success. */
    private static native boolean nativeMkdirs(String path);

    // ========================================================================
    // REAL — bridged to OH
    // ========================================================================

    /**
     * [BRIDGED] Single primary emulated volume whose mPath is the app's real
     * writable sandbox external root.  This is what getExternalFilesDir/getObbDir
     * build their paths on (Environment.getExternalDirs -> getPathFile).
     * [PARTIAL] An unavailable root uses the AOSP MEDIA_REMOVED primary volume.
     * The fallback describes the legacy path without creating it.
     */
    @Override
    public StorageVolume[] getVolumeList(int userId, String callingPackage, int flags)
            throws RemoteException {
        String root = resolveExternalRoot(callingPackage, userId);
        if (root == null || root.isEmpty()) {
            logPartial("getVolumeList: no external root for " + callingPackage + " u" + userId
                    + "; primary volume removed");
            String legacyPath = System.getenv("EXTERNAL_STORAGE");
            File path = legacyPath == null || legacyPath.isEmpty()
                    ? new File("/sdcard") : Environment.getLegacyExternalStorageDirectory();
            // StorageManagerService supplies a removed primary when there is no real primary.
            return routedVolumes(ROUTED_VOLUMES_REMOVED, new StorageVolume[] { primaryVolume("stub_primary", path,
                    Resources.getSystem().getString(android.R.string.unknownName),
                    userId, Environment.MEDIA_REMOVED) });
        }
        AdapterLog.i(TAG, "getVolumeList: " + callingPackage + " u" + userId + " → " + root);
        return routedVolumes(ROUTED_VOLUMES_MOUNTED, new StorageVolume[] { primaryVolume("emulated;" + userId,
                new File(root), "Internal shared storage", userId, Environment.MEDIA_MOUNTED) });
    }

    private static final AdapterLog.RoutedKey ROUTED_VOLUMES_MOUNTED =
            AdapterLog.routedKey("mount", "getVolumeList", "MOUNTED");
    private static final AdapterLog.RoutedKey ROUTED_VOLUMES_REMOVED =
            AdapterLog.routedKey("mount", "getVolumeList", "REMOVED");

    private static StorageVolume[] routedVolumes(AdapterLog.RoutedKey key, StorageVolume[] volumes) {
        AdapterLog.Routed ev = AdapterLog.routedFirst(key);
        if (ev != null) ev.size(AdapterLog.RoutedField.RESULT, "array", volumes.length).emit();
        return volumes;
    }

    private static StorageVolume primaryVolume(String id, File path, String description,
            int userId, String state) {
        return new StorageVolume(id, path, path, description,
                true, false, true, false, false, 0L, UserHandle.of(userId), null, null, state);
    }

    /**
     * The bound package carries the real OH data directory. Android and OH can
     * assign different user numbers to the same UID, so deriving an OH path from
     * the Android user number can fail during Application construction.
     */
    private String resolveExternalRoot(String callingPackage, int userId) {
        try {
            Application app = ActivityThread.currentApplication();
            String dataDir = null;
            if (app != null && app.getApplicationInfo() != null) {
                dataDir = app.getApplicationInfo().dataDir;
            } else if (userId == UserHandle.myUserId() && callingPackage != null
                    && callingPackage.equals(ActivityThread.currentPackageName())) {
                ActivityThread thread = ActivityThread.currentActivityThread();
                LoadedApk bound = thread == null ? null : thread.peekPackageInfo(callingPackage, true);
                if (bound != null) {
                    dataDir = bound.getApplicationInfo().dataDir;
                }
            }
            if (dataDir != null && !dataDir.isEmpty()) {
                String ext = new File(dataDir, "ext").getPath();
                if (nativeMkdirs(ext)) {
                    return ext;
                }
                AdapterLog.w(TAG, "resolveExternalRoot: mkdirs failed under real dataDir " + ext);
            }
        } catch (RuntimeException | LinkageError e) {
            AdapterLog.w(TAG, "resolveExternalRoot: ActivityThread path failed: " + e);
        }
        // No usable bound data directory. The native fallback probes the OH layout.
        try {
            String ext = nativeResolveAppExternalRoot(callingPackage, userId);
            return ext != null && !ext.isEmpty() ? ext : null;
        } catch (RuntimeException | LinkageError e) {
            AdapterLog.e(TAG, "nativeResolveAppExternalRoot unavailable (STORAGE"
                    + " module not staged) — external root unresolved: " + e);
            return null;
        }
    }

    /** [BRIDGED] Real recursive mkdir (fallback path of ensureExternalDirsExistOrFilter). */
    @Override
    public void mkdirs(String callingPkg, String path) throws RemoteException {
        if (path == null || path.isEmpty()) {
            throw new IllegalArgumentException("mkdirs: empty path");
        }
        try {
            if (!nativeMkdirs(path)) {
                AdapterLog.w(TAG, "mkdirs failed: " + path + " (pkg=" + callingPkg + ")");
            }
        } catch (Throwable t) {
            AdapterLog.e(TAG, "nativeMkdirs unavailable (STORAGE module not staged): " + t);
        }
    }

    /** [BRIDGED] App sandbox external storage is writable → default mount mode. */
    @Override
    public int getExternalStorageMountMode(int uid, String packageName) throws RemoteException {
        return com.android.internal.os.Zygote.MOUNT_EXTERNAL_DEFAULT;
    }

    // ========================================================================
    // NO-OP — advisory / subscription voids (do-nothing is correct OH behaviour)
    // ========================================================================

    @Override public void registerListener(IStorageEventListener listener) throws RemoteException {
        AdapterLog.d(TAG, "registerListener: no storage events delivered in Phase 1");
    }
    @Override public void unregisterListener(IStorageEventListener listener) throws RemoteException { }
    @Override public void runMaintenance() throws RemoteException { }
    @Override public void runIdleMaintenance() throws RemoteException { }
    @Override public void abortIdleMaintenance() throws RemoteException { }
    @Override public void notifyAppIoBlocked(String volumeUuid, int uid, int tid, int reason)
            throws RemoteException { }
    @Override public void notifyAppIoResumed(String volumeUuid, int uid, int tid, int reason)
            throws RemoteException { }

    // ========================================================================
    // THROW — not implemented (Phase 2/3).  No-Stub: surface, do not fake.
    // ========================================================================

    private static UnsupportedOperationException nyi(String method) {
        return new UnsupportedOperationException("StorageManagerAdapter." + method
                + " not implemented (Phase 1 = getVolumeList/mkdirs/getExternalStorageMountMode). "
                + "No-Stub discipline: deferred methods throw rather than fake-return; "
                + "implement via full design when a real App needs it.");
    }

    @Override public void shutdown(IStorageShutdownObserver observer) throws RemoteException { throw nyi("shutdown"); }
    @Override public void mountObb(String rawPath, String canonicalPath, IObbActionListener token, int nonce, ObbInfo obbInfo) throws RemoteException { throw nyi("mountObb"); }
    @Override public void unmountObb(String rawPath, boolean force, IObbActionListener token, int nonce) throws RemoteException { throw nyi("unmountObb"); }
    @Override public boolean isObbMounted(String rawPath) throws RemoteException { throw nyi("isObbMounted"); }
    @Override public String getMountedObbPath(String rawPath) throws RemoteException { throw nyi("getMountedObbPath"); }
    @Override public long lastMaintenance() throws RemoteException { throw nyi("lastMaintenance"); }
    @Override public DiskInfo[] getDisks() throws RemoteException { throw nyi("getDisks"); }
    @Override public VolumeInfo[] getVolumes(int flags) throws RemoteException { throw nyi("getVolumes"); }
    @Override public VolumeRecord[] getVolumeRecords(int flags) throws RemoteException { throw nyi("getVolumeRecords"); }
    @Override public void mount(String volId) throws RemoteException { throw nyi("mount"); }
    @Override public void unmount(String volId) throws RemoteException { throw nyi("unmount"); }
    @Override public void format(String volId) throws RemoteException { throw nyi("format"); }
    @Override public void partitionPublic(String diskId) throws RemoteException { throw nyi("partitionPublic"); }
    @Override public void partitionPrivate(String diskId) throws RemoteException { throw nyi("partitionPrivate"); }
    @Override public void partitionMixed(String diskId, int ratio) throws RemoteException { throw nyi("partitionMixed"); }
    @Override public void setVolumeNickname(String fsUuid, String nickname) throws RemoteException { throw nyi("setVolumeNickname"); }
    @Override public void setVolumeUserFlags(String fsUuid, int flags, int mask) throws RemoteException { throw nyi("setVolumeUserFlags"); }
    @Override public void forgetVolume(String fsUuid) throws RemoteException { throw nyi("forgetVolume"); }
    @Override public void forgetAllVolumes() throws RemoteException { throw nyi("forgetAllVolumes"); }
    @Override public String getPrimaryStorageUuid() throws RemoteException {
        return mQuotaLogic.getPrimaryStorageUuid();
    }
    @Override public void setPrimaryStorageUuid(String volumeUuid, IPackageMoveObserver callback) throws RemoteException { throw nyi("setPrimaryStorageUuid"); }
    @Override public void benchmark(String volId, IVoldTaskListener listener) throws RemoteException { throw nyi("benchmark"); }
    @Override public void setDebugFlags(int flags, int mask) throws RemoteException { throw nyi("setDebugFlags"); }
    // createUserKey / destroyUserKey / unlockUserKey / lockUserKey /
    // isUserKeyUnlocked / prepareUserStorage / destroyUserStorage /
    // setUserKeyProtection were removed in AOSP 17 (moved to vold / replaced by
    // lockCeStorage and isCeStorageUnlocked below).
    @Override public void fstrim(int flags, IVoldTaskListener listener) throws RemoteException { throw nyi("fstrim"); }
    @Override public com.android.internal.os.AppFuseMount mountProxyFileDescriptorBridge() throws RemoteException { throw nyi("mountProxyFileDescriptorBridge"); }
    @Override public ParcelFileDescriptor openProxyFileDescriptor(int mountPointId, int fileId, int mode) throws RemoteException { throw nyi("openProxyFileDescriptor"); }
    @Override public long getCacheQuotaBytes(String volumeUuid, int uid) throws RemoteException {
        try {
            return mQuotaLogic.getCacheQuotaBytes(volumeUuid, uid);
        } catch (StorageQuotaLogic.Parcel p) {
            throw new ParcelableException(p.cause);
        }
    }
    @Override public long getCacheSizeBytes(String volumeUuid, int uid) throws RemoteException {
        try {
            return mQuotaLogic.getCacheSizeBytes(volumeUuid, uid);
        } catch (StorageQuotaLogic.Parcel p) {
            throw new ParcelableException(p.cause);
        }
    }
    @Override public long getAllocatableBytes(String volumeUuid, int flags, String callingPackage) throws RemoteException {
        try {
            return mQuotaLogic.getAllocatableBytes(volumeUuid, flags, callingPackage);
        } catch (StorageQuotaLogic.Parcel p) {
            throw new ParcelableException(p.cause);
        }
    }
    @Override public void allocateBytes(String volumeUuid, long bytes, int flags, String callingPackage) throws RemoteException {
        try {
            mQuotaLogic.allocateBytes(volumeUuid, bytes, flags, callingPackage);
        } catch (StorageQuotaLogic.Parcel p) {
            throw new ParcelableException(p.cause);
        }
    }
    @Override public void commitChanges() throws RemoteException { throw nyi("commitChanges"); }
    @Override public boolean supportsCheckpoint() throws RemoteException { throw nyi("supportsCheckpoint"); }
    @Override public void startCheckpoint(int numTries) throws RemoteException { throw nyi("startCheckpoint"); }
    @Override public boolean needsCheckpoint() throws RemoteException { throw nyi("needsCheckpoint"); }
    @Override public void abortChanges(String message, boolean retry) throws RemoteException { throw nyi("abortChanges"); }
    @Override public void fixupAppDir(String path) throws RemoteException { throw nyi("fixupAppDir"); }
    @Override public void disableAppDataIsolation(String pkgName, int pid, int userId) throws RemoteException { throw nyi("disableAppDataIsolation"); }
    @Override public PendingIntent getManageSpaceActivityIntent(String packageName, int requestCode) throws RemoteException { throw nyi("getManageSpaceActivityIntent"); }
    @Override public boolean isAppIoBlocked(String volumeUuid, int uid, int tid, int reason) throws RemoteException { throw nyi("isAppIoBlocked"); }
    @Override public void setCloudMediaProvider(String authority) throws RemoteException { throw nyi("setCloudMediaProvider"); }
    @Override public String getCloudMediaProvider() throws RemoteException { throw nyi("getCloudMediaProvider"); }

    // ====================================================================
    // AOSP 17 additions, one explicit method each (R-032).  AdapterLog
    // vocabulary per R-029.
    // ====================================================================

    /**
     * [BRIDGED] isCeStorageUnlocked - StorageManager.isCeStorageUnlocked (used by
     * StrictMode's credential-protected storage check).  OH single user: CE
     * storage is unlocked after boot, consistent with UserManagerAdapter
     * .isUserUnlocked.
     */
    @Override public boolean isCeStorageUnlocked(int userId) throws RemoteException { return true; }

    /**
     * [PARTIAL] getInternalStorageBlockDeviceSize - AOSP reports the raw block
     * device size from vold; the app sandbox only sees the data filesystem, so
     * its total size (StatFs on the data directory) is reported, which is
     * slightly smaller than the block device.
     */
    @Override public long getInternalStorageBlockDeviceSize() throws RemoteException {
        long total = new android.os.StatFs(android.os.Environment.getDataDirectory().getPath())
                .getTotalBytes();
        AdapterLog.partial(TAG, "getInternalStorageBlockDeviceSize -> " + total
                + " (data filesystem size; raw block device not visible)");
        return total;
    }

    @Override public int getInternalStorageRemainingLifetime() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "getInternalStorageRemainingLifetime");  // AOSP requires READ_PRIVILEGED_PHONE_STATE / ALLOCATE_AGGRESSIVE
    }

    @Override public void lockCeStorage(int userId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "lockCeStorage");  // AOSP requires STORAGE_INTERNAL
    }
}
