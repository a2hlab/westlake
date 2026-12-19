/*
 * StorageStatsLogic.java
 *
 * The app-facing part of AOSP 17 StorageStatsService (frameworks/base/services/usage/java/com/android/server/
 * usage/StorageStatsService.java) for a device with only the private internal volume (UUID_PRIVATE_INTERNAL,
 * /data), no physical primary or adopted volume, and no installd.  Served in the app process by
 * StorageStatsAdapter ("storagestats").
 *
 * What AOSP does, and therefore what this class does:
 *  - the usage-stats check (checkStatsPermission: OP_GET_USAGE_STATS mode, MODE_DEFAULT falls back to
 *    PACKAGE_USAGE_STATS; AppOpsManager.noteOp / checkOp throw on MODE_ERRORED), enforced unless an app asks
 *    about itself; INTERACT_ACROSS_USERS for another user;
 *  - volumes as StorageManager.findVolumeByQualifiedUuid resolves them: null -> /data, nothing else exists;
 *    getTotalBytes = getPrimaryStorageSize (roundStorageSize of /data + /system), getFreeBytes = /data usable
 *    space (quota unsupported, so no clearable cache is added);
 *  - an app's own size as installd getAppSize measures it without quota (calculate_tree_size /
 *    collectManualStats, st_blocks * 512, one filesystem; a child entry that lstat reports as a symlink is
 *    counted by its own blocks and never descended -- the walk is lstat-then-list, not an atomic no-follow
 *    traversal, and each walk root is opened as installd's opendir opens it), on the paths this process
 *    has: code path, CE and DE data directories, external Android/data, media and obb; then
 *    StorageStatsService.translate.  The external root of this device lies inside the CE data directory
 *    (StorageManagerAdapter.resolveExternalRoot: <dataDir>/ext); the CE walk skips that directory, identified
 *    by (st_dev, st_ino) rather than by path string, so the external part is counted once, under the fields
 *    AOSP counts it in.  Each measurement logs its entry count and duration (it runs on the caller's thread,
 *    where AOSP asks installd or quota);
 *  - what needs other apps' directories or installd (user-level stats, another uid's stats, cache totals,
 *    crates when enabled) is answered as an IOException ([PARTIAL]) once AOSP's checks pass; ART-managed
 *    stats (StorageStats.getAppBytesByDataType reaches them) are zeros ([PARTIAL], no ArtManagerLocal).

 *
 * No Android types: Host supplies the caller, app-op modes, permissions, application info, the file system
 * (lstat / list), space figures, system properties and flags.  Failures that AOSP wraps in ParcelableException
 * are thrown as Parcel (the adapter rewraps them).
 *
 * Design: doc/design/sub-service/storagestats_adapter_design_v3.html
 */
package adapter.storage;

import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;

final class StorageStatsLogic {

    /** A node as lstat(2) reports it. */
    static final class Stat {
        final boolean dir;
        final boolean symlink;
        final long blocks;     // st_blocks (512-byte units)
        final long dev;        // st_dev
        final long ino;        // st_ino
        final long length;     // st_size

        Stat(boolean dir, boolean symlink, long blocks, long dev, long ino, long length) {
            this.dir = dir;
            this.symlink = symlink;
            this.blocks = blocks;
            this.dev = dev;
            this.ino = ino;
            this.length = length;
        }

        boolean sameNode(Stat o) {
            return o != null && dev == o.dev && ino == o.ino;
        }
    }

    /** The ApplicationInfo fields StorageStatsService and installd read. */
    static final class AppInfo {
        final int uid;
        final String codePath;           // ApplicationInfo.getCodePath()
        final String sourceDir;
        final String ceDataDir;          // credentialProtectedDataDir
        final String deDataDir;          // deviceProtectedDataDir
        final boolean systemApp;
        final boolean updatedSystemApp;

        AppInfo(int uid, String codePath, String sourceDir, String ceDataDir, String deDataDir, boolean systemApp,
                boolean updatedSystemApp) {
            this.uid = uid;
            this.codePath = codePath;
            this.sourceDir = sourceDir;
            this.ceDataDir = ceDataDir;
            this.deDataDir = deDataDir;
            this.systemApp = systemApp;
            this.updatedSystemApp = updatedSystemApp;
        }
    }

    /** The platform side (StorageStatsAdapter.AndroidHost on the device, a fake in the host test). */
    interface Host {
        /** The caller: this process (the service is served in the app process). */
        int callingUid();

        /** UserHandle.getUserId(callingUid()). */
        int callingUserId();

        /** A monotonic clock (System.nanoTime) for the measurement log. */
        long nanoTime();

        /** AppOpsManager.noteOpNoThrow / unsafeCheckOpNoThrow(OPSTR_GET_USAGE_STATS, uid, pkg). */
        int usageStatsOpMode(boolean note, int uid, String packageName);

        boolean hasPermission(String permission);

        /** Context.enforceCallingOrSelfPermission(permission, message). */
        void enforcePermission(String permission, String message);

        /** getApplicationInfoAsUser(pkg, MATCH_UNINSTALLED_PACKAGES, user); null when not found. */
        AppInfo applicationInfo(String packageName, int userId);

        /** PackageManager.getPackagesForUid; null when none. */
        String[] packagesForUid(int uid);

        /** Environment.getDataDirectory() / getRootDirectory() paths. */
        String dataDirectory();

        String rootDirectory();

        long totalSpace(String path);

        long usableSpace(String path);

        /** The primary external storage root of this app (StorageVolume path); null when unknown. */
        String externalRoot();

        boolean systemPropertyBoolean(String key, boolean def);

        /** android.app.usage.Flags.<name>() as framework.jar answers it (adapter.core.BootFlags). */
        boolean flag(String name);

        /** lstat(path); null when it does not exist / cannot be read. */
        Stat lstat(String path);

        /** Directory entry names (without "." / ".."); null when it cannot be opened. */
        String[] list(String path);

        void log(String message);

        void logPartial(String message);
    }

    /** A failure AOSP returns as ParcelableException(cause); the adapter rewraps it. */
    static final class Parcel extends RuntimeException {
        final Exception cause;
        final String notFoundPackage;   // non-null: PackageManager.NameNotFoundException(package)

        Parcel(Exception cause) {
            super(cause);
            this.cause = cause;
            this.notFoundPackage = null;
        }

        Parcel(String notFoundPackage) {
            super("NameNotFoundException: " + notFoundPackage);
            this.cause = null;
            this.notFoundPackage = notFoundPackage;
        }
    }

    /** StorageStats as StorageStatsService.translate fills it. */
    static final class Stats {
        String packageName;
        int userHandle;
        int uid;
        long codeBytes, dataBytes, cacheBytes, apkBytes, libBytes, dmBytes, dexoptBytes, curProfBytes,
                refProfBytes, externalCacheBytes;
    }

    /** installd's struct stats, twice (stats / extStats), plus PackageStats' by-data-type fields. */
    static final class PackageStats {
        long codeSize, dataSize, cacheSize, externalCodeSize, externalDataSize, externalCacheSize;
        long apkSize, libSize, dmSize, dexoptSize, curProfSize, refProfSize;
    }

    // ------------------------------------------------------------------ AOSP 17 constants

    static final String PACKAGE_USAGE_STATS = "android.permission.PACKAGE_USAGE_STATS";
    static final String INTERACT_ACROSS_USERS = "android.permission.INTERACT_ACROSS_USERS";
    static final String MANAGE_CRATES = "android.permission.MANAGE_CRATES";
    static final String TAG = "StorageStatsService";

    // AppOpsManager modes; sAppOpInfos[OP_GET_USAGE_STATS].simpleName.
    static final int MODE_ALLOWED = 0;
    static final int MODE_ERRORED = 2;
    static final int MODE_DEFAULT = 3;
    static final String OP_SIMPLE_NAME = "GET_USAGE_STATS";

    static final String UUID_PRIMARY_PHYSICAL = "primary_physical";
    static final String PROP_HAS_RESERVED = "vold.has_reserved";
    static final String PROP_STORAGE_CRATES = "fw.storage_crates";
    static final String FLAG_APP_BYTES_BY_DATA_TYPE = "get_app_bytes_by_data_type_api";
    static final long DEFAULT_QUOTA = 64L * 1024 * 1024;           // DataUnit.MEBIBYTES.toBytes(64)
    static final long GB_512 = 512L * 1000 * 1000 * 1000;          // DataUnit.GIGABYTES.toBytes(512)
    static final long GB_3 = 3L * 1000 * 1000 * 1000;              // DataUnit.GIGABYTES.toBytes(3)

    private final Host mHost;
    private final AtomicBoolean mPartialLogged = new AtomicBoolean();
    private final Set<String> mPartialKeys = ConcurrentHashMap.newKeySet();

    StorageStatsLogic(Host host) {
        mHost = host;
    }

    private void partial(String what) {
        if (mPartialLogged.compareAndSet(false, true)) {
            mHost.logPartial("storage stats: no installd; quota unsupported, own-app sizes by installd's manual "
                    + "walk, profiles and split APKs not counted, other apps / users not measurable (first: " + what
                    + ")");
        }
    }

    /** An info line once per process per key (the board check of the app-op answer reads it). */
    private void logOnce(String key, String message) {
        if (mPartialKeys.add("log:" + key)) {
            mHost.log(message);
        }
    }

    /** A [PARTIAL] line once per process per key. */
    private void partialOnce(String key, String message) {
        if (mPartialKeys.add(key)) {
            mHost.logPartial(message);
        }
    }

    private Parcel notMeasurable(String what) {
        partialOnce(what, "storage stats: " + what + " needs installd / other apps' directories; IOException");
        return new Parcel(new IOException(what + ": not measurable on this device (no installd)"));
    }

    // ------------------------------------------------------------------ permissions

    /** AppOpsManager.noteOp / checkOp: MODE_ERRORED throws (buildSecurityExceptionMsg). */
    private int opMode(boolean note, int uid, String pkg) {
        int mode = mHost.usageStatsOpMode(note, uid, pkg);
        if (mode == MODE_ERRORED) {
            throw new SecurityException(pkg + " from uid " + uid + " not allowed to perform " + OP_SIMPLE_NAME);
        }
        return mode;
    }

    /** StorageStatsService.checkStatsPermission: null when allowed, else the denial message. */
    String checkStatsPermission(int callingUid, String callingPackage, boolean noteOp) {
        final int mode = opMode(noteOp, callingUid, callingPackage);
        final String err;
        switch (mode) {
            case MODE_ALLOWED:
                err = null;
                break;
            case MODE_DEFAULT:
                if (mHost.hasPermission(PACKAGE_USAGE_STATS)) {
                    err = null;
                    break;
                }
                err = "Caller does not have " + PACKAGE_USAGE_STATS + "; callingPackage=" + callingPackage
                        + ", callingUid=" + callingUid;
                break;
            default:
                err = "Package " + callingPackage + " from UID " + callingUid + " blocked by mode " + mode;
                break;
        }
        logOnce((noteOp ? "note:" : "check:") + mode + ":" + (err == null), "GET_USAGE_STATS "
                + (noteOp ? "noted" : "checked") + " for uid " + callingUid + ": mode " + mode + " -> "
                + (err == null ? "stats permission" : "no stats permission (" + err + ")"));
        return err;
    }

    private void enforceStatsPermission(int callingUid, String callingPackage) {
        final String err = checkStatsPermission(callingUid, callingPackage, true);
        if (err != null) {
            throw new SecurityException(err);
        }
    }

    private void checkUser(int userId) {
        if (userId != mHost.callingUserId()) {
            mHost.enforcePermission(INTERACT_ACROSS_USERS, TAG);
        }
    }

    // ------------------------------------------------------------------ volumes

    private static boolean isPrivateInternal(String volumeUuid) {
        return volumeUuid == null;   // StorageManager.UUID_PRIVATE_INTERNAL
    }

    boolean isQuotaSupported(String volumeUuid, String callingPackage) {
        partial("isQuotaSupported");
        return false;
    }

    boolean isReservedSupported(String volumeUuid, String callingPackage) {
        if (isPrivateInternal(volumeUuid)) {
            return mHost.systemPropertyBoolean(PROP_HAS_RESERVED, false);
        }
        return false;
    }

    long getTotalBytes(String volumeUuid, String callingPackage) {
        if (isPrivateInternal(volumeUuid)) {
            // StorageManager.getPrimaryStorageSize, kept as is up to 512 GB.
            long primary = roundStorageSize(mHost.totalSpace(mHost.dataDirectory())
                    + mHost.totalSpace(mHost.rootDirectory()));
            if (primary <= GB_512) {
                return primary;
            }
            // StorageManager.getInternalStorageBlockDeviceSize: the raw block device is not visible to the app;
            // the data filesystem size stands in for it, as StorageManagerAdapter answers it.
            partialOnce("above-512GB", "storage stats: primary storage above 512 GB; data filesystem size used "
                    + "for the block device size");
            final long totalBytes = mHost.totalSpace(mHost.dataDirectory());
            final long totalBytesRounded = roundStorageSize(totalBytes);
            return totalBytesRounded - totalBytes <= GB_3 ? totalBytesRounded : totalBytes;
        }
        // findVolumeByUuid: no adopted volume.
        throw new Parcel(new IOException("Failed to find storage device for UUID " + volumeUuid));
    }

    long getFreeBytes(String volumeUuid, String callingPackage) {
        final String path;
        if (isPrivateInternal(volumeUuid)) {
            path = mHost.dataDirectory();
        } else {
            // findPathForUuid: neither a physical primary (UUID_PRIMARY_PHYSICAL) nor an adopted volume.
            throw new Parcel(new FileNotFoundException("Failed to find a storage device for " + volumeUuid));
        }
        // isQuotaSupported == false: usable space only.
        partial("getFreeBytes");
        return mHost.usableSpace(path);
    }

    /** FileUtils.roundStorageSize. */
    static long roundStorageSize(long size) {
        long val = 1;
        long pow = 1;
        while ((val * pow) < size) {
            val <<= 1;
            if (val > 512) {
                val = 1;
                pow *= 1000;
            }
        }
        return val * pow;
    }

    long getCacheBytes(String volumeUuid, String callingPackage) {
        enforceStatsPermission(mHost.callingUid(), callingPackage);
        // The sum of queryStatsForUser(volumeUuid, user, null).cacheBytes over every user.
        throw notMeasurable("getCacheBytes");
    }

    long getCacheQuotaBytes(String volumeUuid, int uid, String callingPackage) {
        enforceStatsPermission(mHost.callingUid(), callingPackage);
        // mCacheQuotas holds nothing (no CacheQuotaStrategy run): DEFAULT_QUOTA.
        return DEFAULT_QUOTA;
    }

    // ------------------------------------------------------------------ app stats

    Stats queryStatsForPackage(String volumeUuid, String packageName, int userId, String callingPackage) {
        checkUser(userId);
        final AppInfo app = mHost.applicationInfo(packageName, userId);
        if (app == null) {
            throw new Parcel(packageName);
        }
        final int callingUid = mHost.callingUid();
        final boolean callerHasStatsPermission;
        if (callingUid == app.uid) {
            callerHasStatsPermission = checkStatsPermission(callingUid, callingPackage, false) == null;
        } else {
            enforceStatsPermission(callingUid, callingPackage);
            callerHasStatsPermission = true;
        }
        final Stats stats;
        if (defeatNullable(mHost.packagesForUid(app.uid)).length == 1) {
            stats = queryStatsForUid(volumeUuid, app.uid, callingPackage);
        } else {
            // Several packages in the uid: installd measures this one package (flags 0, no by-data-type pass).
            if (callingUid != app.uid) {
                throw notMeasurable("queryStatsForPackage of another app");
            }
            PackageStats ps = appSize(volumeUuid, new String[] {packageName}, new AppInfo[] {app}, false);
            stats = translate(ps);
        }
        stats.packageName = packageName;
        stats.userHandle = userId;
        return stats;
    }

    Stats queryStatsForUid(String volumeUuid, int uid, String callingPackage) {
        final int userId = uid / 100000;
        checkUser(userId);
        final int callingUid = mHost.callingUid();
        if (callingUid == uid) {
            checkStatsPermission(callingUid, callingPackage, false);
        } else {
            enforceStatsPermission(callingUid, callingPackage);
            throw notMeasurable("queryStatsForUid of another uid");
        }
        final String[] names = defeatNullable(mHost.packagesForUid(uid));
        final AppInfo[] infos = new AppInfo[names.length];
        for (int i = 0; i < names.length; i++) {
            infos[i] = mHost.applicationInfo(names[i], userId);
            if (infos[i] == null) {
                throw new Parcel(names[i]);
            }
        }
        PackageStats ps = appSize(volumeUuid, names, infos, mHost.flag(FLAG_APP_BYTES_BY_DATA_TYPE));
        Stats stats = translate(ps);
        stats.userHandle = userId;
        stats.uid = uid;
        return stats;
    }

    Stats queryStatsForUser(String volumeUuid, int userId, String callingPackage) {
        checkUser(userId);
        enforceStatsPermission(mHost.callingUid(), callingPackage);
        throw notMeasurable("queryStatsForUser");
    }

    void queryExternalStatsForUser(String volumeUuid, int userId, String callingPackage) {
        checkUser(userId);
        enforceStatsPermission(mHost.callingUid(), callingPackage);
        throw notMeasurable("queryExternalStatsForUser");
    }

    /**
     * Empty stats for a shared uid (AOSP's early "Multiple packages, skip").  Otherwise AOSP asks ArtManagerLocal
     * (computeAppArtStats); there is none here, so after AOSP's checks the answer is zeros ([PARTIAL]).  A public
     * API reaches this: StorageStats.getAppBytesByDataType for the dexopt / profile types.
     */
    Stats queryArtManagedStats(String packageName, int userId, int uid) {
        checkUser(userId);
        if (packageName != null && !packageName.isEmpty()) {
            AppInfo app = mHost.applicationInfo(packageName, userId);
            if (app == null) {
                throw new Parcel(packageName);
            }
            uid = app.uid;
            if (defeatNullable(mHost.packagesForUid(app.uid)).length > 1) {
                return translate(new PackageStats());
            }
        }
        final int callingUid = mHost.callingUid();
        if (callingUid != uid) {
            String[] own = mHost.packagesForUid(callingUid);
            enforceStatsPermission(callingUid, own != null && own.length > 0 ? own[0] : null);
        }
        partialOnce("queryArtManagedStats", "storage stats: queryArtManagedStats needs ArtManagerLocal; zeros");
        return translate(new PackageStats());
    }

    // ------------------------------------------------------------------ crates

    private void checkCratesEnable() {
        if (!mHost.systemPropertyBoolean(PROP_STORAGE_CRATES, false)) {
            throw new IllegalStateException("Storage Crate feature is disabled.");
        }
    }

    void queryCratesForPackage(String volumeUuid, String packageName, int userId, String callingPackage) {
        checkCratesEnable();
        checkUser(userId);
        AppInfo app = mHost.applicationInfo(packageName, userId);
        if (app == null) {
            throw new Parcel(packageName);
        }
        if (mHost.callingUid() != app.uid) {
            mHost.enforcePermission(MANAGE_CRATES, callingPackage);
        }
        throw notMeasurable("queryCratesForPackage");
    }

    void queryCratesForUid(String volumeUuid, int uid, String callingPackage) {
        checkCratesEnable();
        checkUser(uid / 100000);
        if (mHost.callingUid() != uid) {
            mHost.enforcePermission(MANAGE_CRATES, callingPackage);
        }
        throw notMeasurable("queryCratesForUid");
    }

    void queryCratesForUser(String volumeUuid, int userId, String callingPackage) {
        checkCratesEnable();
        checkUser(userId);
        mHost.enforcePermission(MANAGE_CRATES, callingPackage);
        throw notMeasurable("queryCratesForUser");
    }

    private static String[] defeatNullable(String[] a) {
        return a == null ? new String[0] : a;
    }

    // ------------------------------------------------------------------ installd getAppSize (manual)

    /**
     * InstalldNativeService::getAppSize without FLAG_USE_QUOTA (IsQuotaSupported false), for this process's
     * own packages, plus StorageStatsService.computeAppStatsByDataTypes when byDataType.
     */
    PackageStats appSize(String volumeUuid, String[] packageNames, AppInfo[] infos, boolean byDataType) {
        if (volumeUuid != null && !isValidFilename(volumeUuid)) {
            // checkArgumentUuid -> EX_ILLEGAL_ARGUMENT -> InstallerException(e.toString()) -> IOException.
            throw new Parcel(new IOException("java.lang.IllegalArgumentException: UUID " + volumeUuid
                    + " is malformed"));
        }
        partial("appSize");
        final long t0 = mHost.nanoTime();
        final long[] n = new long[1];     // entries lstat'ed by this measurement
        final PackageStats stats = new PackageStats();
        final long[] ext = new long[3];   // extStats: code, data, cache
        final String extRoot = mHost.externalRoot();
        // The external root as a node: the CE walk skips the directory with this (st_dev, st_ino), whatever path
        // string reaches it (the root before the Application exists comes from another resolver than ceDataDir).
        final Stat extNode = extRoot == null ? null : mHost.lstat(extRoot);
        final boolean internal = volumeUuid == null;

        // obb: create_data_media_package_path(uuid, user, "obb", pkg) -> extStats.codeSize.
        if (internal && extRoot != null) {
            for (String p : packageNames) ext[0] += treeSize(extRoot + "/Android/obb/" + p, null, n);
        }
        // code
        for (AppInfo a : infos) {
            if (a.systemApp && !a.updatedSystemApp) continue;   // StorageStatsService: not baked-in code
            if (a.codePath != null) stats.codeSize += treeSize(a.codePath, null, n);
            if (byDataType && a.sourceDir != null) dataTypes(stats, a.sourceDir);
        }
        if (internal) {
            for (AppInfo a : infos) {
                // CE and DE data; the external root of this device lies inside the CE directory: skipped there.
                long[] s = new long[2];   // data, cache
                collectManualStats(a.ceDataDir, s, extNode, n);
                if (a.deDataDir != null && !a.deDataDir.equals(a.ceDataDir)) {
                    collectManualStats(a.deDataDir, s, extNode, n);
                }
                stats.dataSize += s[0];
                stats.cacheSize += s[1];
            }
            if (extRoot != null) {
                for (String p : packageNames) {
                    long[] e = new long[2];
                    collectManualStats(extRoot + "/Android/data/" + p, e, null, n);
                    ext[1] += e[0];
                    ext[2] += e[1];
                    ext[1] += treeSize(extRoot + "/Android/media/" + p, null, n);
                }
            }
        }
        stats.externalCodeSize = ext[0];
        stats.externalDataSize = ext[1];
        stats.externalCacheSize = ext[2];
        mHost.log("appSize " + String.join(",", packageNames) + ": " + n[0] + " entries, "
                + (mHost.nanoTime() - t0) / 1_000_000 + " ms");
        return stats;
    }

    /** installd is_valid_filename. */
    static boolean isValidFilename(String name) {
        return !(name.isEmpty() || name.equals(".") || name.equals("..") || name.indexOf('/') >= 0);
    }

    /** StorageStatsService.computeAppStatsByDataTypes: .apk / .dm file lengths and lib/ bytes. */
    private void dataTypes(PackageStats stats, String sourceDir) {
        Stat s = mHost.lstat(sourceDir);
        String dir = sourceDir;
        if (s != null && !s.dir) {
            int slash = sourceDir.lastIndexOf('/');
            dir = slash > 0 ? sourceDir.substring(0, slash) : "/";
        }
        stats.apkSize += fileBytesInDir(dir, ".apk");
        stats.dmSize += fileBytesInDir(dir, ".dm");
        stats.libSize += dirBytes(dir + "/lib");
    }

    private long fileBytesInDir(String dir, String suffix) {
        String[] names = mHost.list(dir);
        if (names == null) return 0;
        long size = 0;
        for (String n : names) {
            Stat s = mHost.lstat(dir + "/" + n);
            if (s != null && !s.dir && !s.symlink && n.endsWith(suffix)) size += s.length;
        }
        return size;
    }

    /** StorageStatsService.getDirBytes: regular file lengths, recursively (File.isFile follows links). */
    private long dirBytes(String dir) {
        Stat d = mHost.lstat(dir);
        if (d == null || !d.dir) return 0;
        String[] names = mHost.list(dir);
        if (names == null) return 0;
        long size = 0;
        for (String n : names) {
            String p = dir + "/" + n;
            Stat s = mHost.lstat(p);
            if (s == null) continue;
            if (!s.dir && !s.symlink) {
                size += s.length;
            } else if (s.dir) {
                size += dirBytes(p);
            }
        }
        return size;
    }

    /**
     * installd calculate_tree_size(path): fts with FTS_PHYSICAL | FTS_XDEV, every node's st_blocks * 512
     * (directories in preorder, files, symlinks), no descent into another filesystem; 0 when the path does not
     * exist.  Like fts the traversal keeps its stack on the heap (no depth limit, no StackOverflowError on a deep
     * app-controlled tree), and a directory that is the same node as one of its ancestors is FTS_DC: neither
     * counted nor descended.
     * exclude: a directory node that is not counted (this device's external root inside the CE directory).
     * count: entries lstat'ed, accumulated into count[0] (may be null).
     */
    long treeSize(String path, Stat exclude, long[] count) {
        Stat root = mHost.lstat(path);
        if (count != null) count[0]++;
        if (root == null) return 0;
        return walk(path, root, root.dev, exclude, count);
    }

    /** A directory being listed: its path, its entries, the next one to visit, and its node key. */
    private static final class Frame {
        final String path;
        final String[] names;
        final String key;
        int next;

        Frame(String path, String[] names, String key) {
            this.path = path;
            this.names = names;
            this.key = key;
        }
    }

    private static String nodeKey(Stat s) {
        return s.dev + ":" + s.ino;
    }

    private long walk(String rootPath, Stat root, long rootDev, Stat exclude, long[] count) {
        if (root.dir && root.sameNode(exclude)) return 0;
        long size = root.blocks * 512;
        final ArrayDeque<Frame> stack = new ArrayDeque<>();
        final HashSet<String> ancestors = new HashSet<>();
        descend(rootPath, root, rootDev, stack, ancestors);
        while (!stack.isEmpty()) {
            final Frame f = stack.peek();
            if (f.next >= f.names.length) {
                stack.pop();
                ancestors.remove(f.key);
                continue;
            }
            final String p = f.path + "/" + f.names[f.next++];
            final Stat s = mHost.lstat(p);
            if (count != null) count[0]++;
            if (s == null) continue;
            if (s.dir && (s.sameNode(exclude) || ancestors.contains(nodeKey(s)))) continue;   // excluded / FTS_DC
            size += s.blocks * 512;
            descend(p, s, rootDev, stack, ancestors);
        }
        return size;
    }

    /** Lists a directory of the walk's filesystem onto the stack; anything else is a leaf (FTS_XDEV, FTS_DNR). */
    private void descend(String path, Stat st, long rootDev, ArrayDeque<Frame> stack, HashSet<String> ancestors) {
        if (!st.dir || st.symlink || st.dev != rootDev) return;
        final String[] names = mHost.list(path);
        if (names == null) return;
        final String key = nodeKey(st);
        ancestors.add(key);
        stack.push(new Frame(path, names, key));
    }

    /**
     * installd collectManualStats(path): every entry (and the "." node) is data; a directory named cache or
     * code_cache is also cache; the legacy "lib" symlink is not the app's.  out[0] = data, out[1] = cache.
     */
    void collectManualStats(String path, long[] out, Stat exclude, long[] count) {
        if (path == null) return;
        Stat self = mHost.lstat(path);
        String[] names = mHost.list(path);
        if (self == null || names == null) return;
        out[0] += self.blocks * 512;   // "." : counted, not recursed
        for (String n : names) {
            String p = path + "/" + n;
            Stat s = mHost.lstat(p);
            if (count != null) count[0]++;
            if (s == null) continue;
            long size;
            if (s.dir && !s.symlink) {
                size = treeSize(p, exclude, count);
                if (n.equals("cache") || n.equals("code_cache")) {
                    out[1] += size;
                }
            } else {
                size = s.blocks * 512;
                if (s.symlink && n.equals("lib")) {
                    continue;
                }
            }
            out[0] += size;
        }
    }

    /** StorageStatsService.translate. */
    static Stats translate(PackageStats p) {
        Stats s = new Stats();
        s.codeBytes = p.codeSize + p.externalCodeSize;
        s.dataBytes = p.dataSize + p.externalDataSize;
        s.cacheBytes = p.cacheSize + p.externalCacheSize;
        s.dexoptBytes = p.dexoptSize;
        s.curProfBytes = p.curProfSize;
        s.refProfBytes = p.refProfSize;
        s.apkBytes = p.apkSize;
        s.libBytes = p.libSize;
        s.dmBytes = p.dmSize;
        s.externalCacheBytes = p.externalCacheSize;
        return s;
    }
}
