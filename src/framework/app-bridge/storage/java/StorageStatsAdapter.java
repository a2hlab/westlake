/*
 * StorageStatsAdapter.java
 *
 * "storagestats" (Context.STORAGE_STATS_SERVICE): the IStorageStatsManager binder served in the app process.
 * Every AIDL method delegates to StorageStatsLogic, which answers as AOSP 17 StorageStatsService answers an
 * ordinary app on a device with only the private internal volume and no installd (an app's own size by
 * installd getAppSize's manual walk).  This class owns the Android side: caller identity, app-ops and
 * permissions, ApplicationInfo, Os.lstat / directory listing, space figures, system properties, flags, the
 * StorageStats / ExternalStorageStats types and the ParcelableException wrapping AOSP uses.
 *
 * Without the route, SystemServiceRegistry's STORAGE_STATS_SERVICE fetcher (getServiceOrThrow) failed and
 * getSystemService(StorageStatsManager) was null (Signal DiskUtil.getAvailableSpace NPE, LINE MAN startup cast).
 *
 * Design: doc/design/sub-service/storagestats_adapter_design_v3.html
 */
package adapter.storage;

import android.app.ActivityThread;
import android.app.AppOpsManager;
import android.app.usage.ExternalStorageStats;
import android.app.usage.IStorageStatsManager;
import android.app.usage.StorageStats;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ParceledListSlice;
import android.os.Environment;
import android.os.ParcelableException;
import android.os.Process;
import android.os.SystemProperties;
import android.os.UserHandle;
import android.os.storage.StorageManager;
import android.os.storage.StorageVolume;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;

import adapter.core.AdapterLog;
import adapter.core.BootFlags;

import java.io.File;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class StorageStatsAdapter extends IStorageStatsManager.Stub implements IStorageStatsManager {

    private static final String TAG = "OH_StorageStats";

    private static volatile StorageStatsAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static StorageStatsAdapter getInstance() {
        if (sInstance == null) {
            synchronized (StorageStatsAdapter.class) {
                if (sInstance == null) {
                    sInstance = new StorageStatsAdapter();
                }
            }
        }
        return sInstance;
    }

    private final StorageStatsLogic mLogic = new StorageStatsLogic(new AndroidHost());

    private StorageStatsAdapter() {
        AdapterLog.i(TAG, "created (route \"storagestats\"; AOSP StorageStatsService logic in-process, "
                + "private internal volume only, own-app sizes by installd's manual walk)");
    }

    /** AOSP wraps these failures in ParcelableException; StorageStatsManager unwraps them (IOException etc.). */
    private static ParcelableException parcelable(StorageStatsLogic.Parcel p) {
        if (p.notFoundPackage != null) {
            return new ParcelableException(new PackageManager.NameNotFoundException(p.notFoundPackage));
        }
        return new ParcelableException(p.cause);
    }

    private static StorageStats toStats(StorageStatsLogic.Stats s) {
        StorageStats r = new StorageStats();
        r.packageName = s.packageName;
        r.userHandle = s.userHandle;
        r.uid = s.uid;
        r.codeBytes = s.codeBytes;
        r.dataBytes = s.dataBytes;
        r.cacheBytes = s.cacheBytes;
        r.apkBytes = s.apkBytes;
        r.libBytes = s.libBytes;
        r.dmBytes = s.dmBytes;
        r.dexoptBytes = s.dexoptBytes;
        r.curProfBytes = s.curProfBytes;
        r.refProfBytes = s.refProfBytes;
        r.externalCacheBytes = s.externalCacheBytes;
        return r;
    }

    // ------------------------------------------------------------------ IStorageStatsManager

    @Override
    public boolean isQuotaSupported(String volumeUuid, String callingPackage) {
        return mLogic.isQuotaSupported(volumeUuid, callingPackage);
    }

    @Override
    public boolean isReservedSupported(String volumeUuid, String callingPackage) {
        return mLogic.isReservedSupported(volumeUuid, callingPackage);
    }

    private static final AdapterLog.RoutedKey ROUTED_TOTAL =
            AdapterLog.routedKey("storagestats", "getTotalBytes", "DEFAULT");
    private static final AdapterLog.RoutedKey ROUTED_FREE =
            AdapterLog.routedKey("storagestats", "getFreeBytes", "DEFAULT");
    private static final AdapterLog.RoutedKey ROUTED_STATS_PACKAGE =
            AdapterLog.routedKey("storagestats", "queryStatsForPackage", "DEFAULT");
    private static final AdapterLog.RoutedKey ROUTED_STATS_UID =
            AdapterLog.routedKey("storagestats", "queryStatsForUid", "DEFAULT");

    private static long routedBytes(AdapterLog.RoutedKey key, long bytes) {
        AdapterLog.Routed ev = AdapterLog.routedFirst(key);
        if (ev != null) ev.num(AdapterLog.RoutedField.RESULT, bytes).emit();
        return bytes;
    }

    private static StorageStats routedStats(AdapterLog.RoutedKey key, StorageStats stats) {
        AdapterLog.Routed ev = AdapterLog.routedFirst(key);
        if (ev != null) {
            if (stats == null) ev.isNull(AdapterLog.RoutedField.RESULT);
            else ev.token(AdapterLog.RoutedField.RESULT, "STORAGE_STATS");
            ev.emit();
        }
        return stats;
    }

    @Override
    public long getTotalBytes(String volumeUuid, String callingPackage) {
        try {
            return routedBytes(ROUTED_TOTAL, mLogic.getTotalBytes(volumeUuid, callingPackage));
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
    }

    @Override
    public long getFreeBytes(String volumeUuid, String callingPackage) {
        try {
            return routedBytes(ROUTED_FREE, mLogic.getFreeBytes(volumeUuid, callingPackage));
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
    }

    @Override
    public long getCacheBytes(String volumeUuid, String callingPackage) {
        try {
            return mLogic.getCacheBytes(volumeUuid, callingPackage);
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
    }

    @Override
    public long getCacheQuotaBytes(String volumeUuid, int uid, String callingPackage) {
        return mLogic.getCacheQuotaBytes(volumeUuid, uid, callingPackage);
    }

    @Override
    public StorageStats queryStatsForPackage(String volumeUuid, String packageName, int userId,
            String callingPackage) {
        try {
            return routedStats(ROUTED_STATS_PACKAGE,
                    toStats(mLogic.queryStatsForPackage(volumeUuid, packageName, userId, callingPackage)));
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
    }

    @Override
    public StorageStats queryArtManagedStats(String packageName, int userId, int uid) {
        try {
            return toStats(mLogic.queryArtManagedStats(packageName, userId, uid));
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
    }

    @Override
    public StorageStats queryStatsForUid(String volumeUuid, int uid, String callingPackage) {
        try {
            return routedStats(ROUTED_STATS_UID, toStats(mLogic.queryStatsForUid(volumeUuid, uid, callingPackage)));
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
    }

    @Override
    public StorageStats queryStatsForUser(String volumeUuid, int userId, String callingPackage) {
        try {
            return toStats(mLogic.queryStatsForUser(volumeUuid, userId, callingPackage));
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
    }

    @Override
    public ExternalStorageStats queryExternalStatsForUser(String volumeUuid, int userId, String callingPackage) {
        try {
            mLogic.queryExternalStatsForUser(volumeUuid, userId, callingPackage);
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
        throw new IllegalStateException("queryExternalStatsForUser: the logic always throws");
    }

    @Override
    public ParceledListSlice queryCratesForPackage(String volumeUuid, String packageName, int userId,
            String callingPackage) {
        try {
            mLogic.queryCratesForPackage(volumeUuid, packageName, userId, callingPackage);
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
        throw new IllegalStateException("queryCratesForPackage: the logic always throws");
    }

    @Override
    public ParceledListSlice queryCratesForUid(String volumeUuid, int uid, String callingPackage) {
        try {
            mLogic.queryCratesForUid(volumeUuid, uid, callingPackage);
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
        throw new IllegalStateException("queryCratesForUid: the logic always throws");
    }

    @Override
    public ParceledListSlice queryCratesForUser(String volumeUuid, int userId, String callingPackage) {
        try {
            mLogic.queryCratesForUser(volumeUuid, userId, callingPackage);
        } catch (StorageStatsLogic.Parcel p) {
            throw parcelable(p);
        }
        throw new IllegalStateException("queryCratesForUser: the logic always throws");
    }

    // ------------------------------------------------------------------ platform side

    private static volatile Context sBoundPackageContext;

    /**
     * The app's context.  Before the Application exists (LINE MAN reaches storagestats from a content
     * provider's startup initializer) ActivityThread.currentApplication() is null; the bound package's context
     * is used then, as TelephonyRegistryAdapter.context().  The system context is the fallback only when the
     * package is unknown or createPackageContext fails; permissions and app-ops are still those of this
     * process, which is the only caller.
     */
    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return null;
        Context sys = at.getSystemContext();
        String pkg = ActivityThread.currentPackageName();
        if (pkg == null || pkg.equals(sys.getPackageName())) return sys;
        Context c = sBoundPackageContext;
        if (c == null || !pkg.equals(c.getPackageName())) {
            try {
                c = sys.createPackageContext(pkg, 0);
                sBoundPackageContext = c;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                AdapterLog.w(TAG, "[storagestats] no package context for " + pkg
                        + " before the Application exists: " + e);
                return sys;
            }
        }
        return c;
    }

    private static final class AndroidHost implements StorageStatsLogic.Host {
        // The service is served in the app process, so the caller is this process.  Binder.getCallingUid()
        // would name a remote peer while the app is itself serving an incoming transaction on a binder thread.
        @Override
        public int callingUid() {
            return Process.myUid();
        }

        @Override
        public int callingUserId() {
            return UserHandle.getUserId(Process.myUid());
        }

        @Override
        public long nanoTime() {
            return System.nanoTime();
        }

        @Override
        public int usageStatsOpMode(boolean note, int uid, String packageName) {
            Context ctx = context();
            AppOpsManager ops = ctx == null ? null : ctx.getSystemService(AppOpsManager.class);
            if (ops == null) {
                AdapterLog.w(TAG, "[storagestats] no AppOpsManager; GET_USAGE_STATS treated as MODE_DEFAULT");
                return AppOpsManager.MODE_DEFAULT;
            }
            return note
                    ? ops.noteOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, uid, packageName, null, null)
                    : ops.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, uid, packageName);
        }

        @Override
        public boolean hasPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void enforcePermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException(message + ": requires " + permission + " (no context to check against)");
            }
            ctx.enforceCallingOrSelfPermission(permission, message);
        }

        @Override
        public StorageStatsLogic.AppInfo applicationInfo(String packageName, int userId) {
            Context ctx = context();
            if (ctx == null || packageName == null) return null;
            final ApplicationInfo ai;
            try {
                ai = ctx.getPackageManager().getApplicationInfoAsUser(packageName,
                        PackageManager.MATCH_UNINSTALLED_PACKAGES, userId);
            } catch (PackageManager.NameNotFoundException e) {
                return null;
            }
            String ce = ai.credentialProtectedDataDir != null ? ai.credentialProtectedDataDir : ai.dataDir;
            return new StorageStatsLogic.AppInfo(ai.uid, ai.getCodePath(), ai.sourceDir, ce,
                    ai.deviceProtectedDataDir, ai.isSystemApp(), ai.isUpdatedSystemApp());
        }

        @Override
        public String[] packagesForUid(int uid) {
            Context ctx = context();
            return ctx == null ? null : ctx.getPackageManager().getPackagesForUid(uid);
        }

        @Override
        public String dataDirectory() {
            return Environment.getDataDirectory().getPath();
        }

        @Override
        public String rootDirectory() {
            return Environment.getRootDirectory().getPath();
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
        public String externalRoot() {
            // The primary StorageVolume's directory (not Environment.getExternalStorageDirectory, which indexes
            // an empty volume list while the Application does not exist yet).
            try {
                Context ctx = context();
                StorageManager sm = ctx == null ? null : ctx.getSystemService(StorageManager.class);
                if (sm == null) return null;
                StorageVolume v = sm.getPrimaryStorageVolume();
                File d = v == null ? null : v.getDirectory();
                return d == null ? null : d.getPath();
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "[storagestats] no external root: " + e);
                return null;
            }
        }

        @Override
        public boolean systemPropertyBoolean(String key, boolean def) {
            return SystemProperties.getBoolean(key, def);
        }

        @Override
        public boolean flag(String name) {
            if (StorageStatsLogic.FLAG_APP_BYTES_BY_DATA_TYPE.equals(name)) {
                return BootFlags.getAppBytesByDataTypeApi();
            }
            throw new IllegalArgumentException("unknown usage flag " + name);
        }

        @Override
        public StorageStatsLogic.Stat lstat(String path) {
            try {
                StructStat s = Os.lstat(path);
                return new StorageStatsLogic.Stat(OsConstants.S_ISDIR(s.st_mode), OsConstants.S_ISLNK(s.st_mode),
                        s.st_blocks, s.st_dev, s.st_ino, s.st_size);
            } catch (ErrnoException e) {
                return null;
            }
        }

        @Override
        public String[] list(String path) {
            return new File(path).list();
        }

        @Override
        public void log(String message) {
            AdapterLog.i(TAG, "[storagestats] " + message);
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.w(TAG, "[PARTIAL] " + message);
        }
    }
}
