/*
 * StorageQuotaLogic.java
 *
 * Pure testable AOSP 17 StorageManagerService quota & allocation contract for
 * StorageManagerAdapter ("mount"):
 *   - getPrimaryStorageUuid() -> StorageManager.UUID_PRIVATE_INTERNAL (null)
 *   - getCacheQuotaBytes(volumeUuid, uid) -> self-UID only (else fail-closed
 *     SecurityException), internal volume only (else Parcel(FileNotFoundException)),
 *     DEFAULT_CACHE_QUOTA_BYTES (64 MiB, matching StorageStatsLogic.DEFAULT_QUOTA)
 *   - getCacheSizeBytes(volumeUuid, uid) -> self-UID only, internal volume only,
 *     real non-symlink-following, cycle-safe lstat walk over the app's own cache
 *     directories (st_blocks * 512, same accounting as installd / StorageStatsLogic)
 *   - getAllocatableBytes(volumeUuid, flags, callingPackage) -> privileged
 *     allocate flags fail-closed (SecurityException), internal volume only,
 *     real usableSpace(dataDir) minus AOSP storage-low reserve (min(5% total, 500 MiB))
 *   - allocateBytes(volumeUuid, bytes, flags, callingPackage) -> negative bytes
 *     throws IllegalArgumentException, checks getAllocatableBytes, throws
 *     Parcel(IOException) if requested bytes exceed allocatable space.
 *
 * Zero Android framework imports so host mutation tests compile & execute this
 * exact production class directly with javac/java.
 */
package adapter.storage;

import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.HashSet;
import java.util.Set;

final class StorageQuotaLogic {

    /** AOSP StorageStatsService.DEFAULT_QUOTA = 64 MiB. */
    static final long DEFAULT_CACHE_QUOTA_BYTES = 64L * 1024L * 1024L;

    /** AOSP StorageManager.DEFAULT_STORAGE_THRESHOLD_PERCENT_LOW = 5%. */
    static final long STORAGE_LOW_PERCENT = 5L;

    /** AOSP StorageManager.DEFAULT_THRESHOLD_MAX_BYTES = 500 MiB. */
    static final long STORAGE_LOW_MAX_BYTES = 500L * 1024L * 1024L;

    /**
     * AOSP StorageManager privileged allocation flags (StorageManager.java):
     * FLAG_ALLOCATE_AGGRESSIVE = 1 << 0 (requires ALLOCATE_AGGRESSIVE)
     * FLAG_ALLOCATE_DEFY_ALL_RESERVED = 1 << 1 (requires ALLOCATE_AGGRESSIVE)
     * FLAG_ALLOCATE_DEFY_HALF_RESERVED = 1 << 2 (requires ALLOCATE_AGGRESSIVE)
     */
    static final int FLAG_ALLOCATE_AGGRESSIVE = 1 << 0;
    static final int FLAG_ALLOCATE_DEFY_ALL_RESERVED = 1 << 1;
    static final int FLAG_ALLOCATE_DEFY_HALF_RESERVED = 1 << 2;
    static final int PRIVILEGED_ALLOCATE_FLAGS =
            FLAG_ALLOCATE_AGGRESSIVE | FLAG_ALLOCATE_DEFY_ALL_RESERVED | FLAG_ALLOCATE_DEFY_HALF_RESERVED;

    /** Maximum directory entries walked in getCacheSizeBytes to stay bounded. */
    static final int MAX_WALK_ENTRIES = 50_000;

    static final class Stat {
        final boolean dir;
        final boolean symlink;
        final long blocks;  // st_blocks (512-byte units)
        final long dev;
        final long ino;

        Stat(boolean dir, boolean symlink, long blocks, long dev, long ino) {
            this.dir = dir;
            this.symlink = symlink;
            this.blocks = blocks;
            this.dev = dev;
            this.ino = ino;
        }
    }

    /** Wraps checked IOException/FileNotFoundException for adapter ParcelableException rethrow. */
    static final class Parcel extends RuntimeException {
        final IOException cause;

        Parcel(IOException cause) {
            super(cause);
            this.cause = cause;
        }
    }

    interface Host {
        int callingUid();
        String dataDirectory();
        long totalSpace(String path);
        long usableSpace(String path);
        /** Real cache directories owned by the calling app (e.g. cache, code_cache, external cache). */
        String[] ownCacheDirs();
        Stat lstat(String path);
        String[] list(String path);
        SecurityException systemOnly(String method);
        void logPartial(String message);
    }

    private final Host mHost;

    StorageQuotaLogic(Host host) {
        mHost = host;
    }

    /** AOSP StorageManager.UUID_PRIVATE_INTERNAL is null when primary storage is internal. */
    String getPrimaryStorageUuid() {
        return null;
    }

    private static boolean isPrivateInternal(String volumeUuid) {
        return volumeUuid == null;
    }

    private static void requirePrivateInternal(String volumeUuid) {
        if (!isPrivateInternal(volumeUuid)) {
            throw new Parcel(new FileNotFoundException("Failed to find a storage device for " + volumeUuid));
        }
    }

    private void requireOwnUid(String method, int uid) {
        if (uid != mHost.callingUid()) {
            throw mHost.systemOnly(method + "(uid=" + uid + ")");
        }
    }

    long getCacheQuotaBytes(String volumeUuid, int uid) {
        requireOwnUid("getCacheQuotaBytes", uid);
        requirePrivateInternal(volumeUuid);
        return DEFAULT_CACHE_QUOTA_BYTES;
    }

    long getCacheSizeBytes(String volumeUuid, int uid) {
        requireOwnUid("getCacheSizeBytes", uid);
        requirePrivateInternal(volumeUuid);
        String[] roots = mHost.ownCacheDirs();
        if (roots == null || roots.length == 0) {
            return 0L;
        }
        long totalBytes = 0L;
        Set<String> visited = new HashSet<>();
        int entries = 0;
        for (String root : roots) {
            if (root == null || root.isEmpty()) continue;
            Stat rootStat = mHost.lstat(root);
            if (rootStat == null) continue;
            long rootDev = rootStat.dev;
            ArrayDeque<String> stack = new ArrayDeque<>();
            stack.push(root);
            while (!stack.isEmpty() && entries < MAX_WALK_ENTRIES) {
                String path = stack.pop();
                Stat st = mHost.lstat(path);
                if (st == null) continue;
                if (st.dev != rootDev) continue;
                String key = st.dev + ":" + st.ino;
                if (!visited.add(key)) continue;
                entries++;
                if (st.blocks > 0L) {
                    totalBytes += st.blocks * 512L;
                }
                // Never follow symlinks: count the link's own blocks only.
                if (st.dir && !st.symlink) {
                    String[] names = mHost.list(path);
                    if (names != null) {
                        for (String name : names) {
                            if (name == null || name.isEmpty() || ".".equals(name) || "..".equals(name)) {
                                continue;
                            }
                            stack.push(path.endsWith("/") ? path + name : path + "/" + name);
                        }
                    }
                }
            }
        }
        return totalBytes;
    }

    long getAllocatableBytes(String volumeUuid, int flags, String callingPackage) {
        if ((flags & PRIVILEGED_ALLOCATE_FLAGS) != 0) {
            throw mHost.systemOnly("getAllocatableBytes(flags=0x" + Integer.toHexString(flags) + ")");
        }
        requirePrivateInternal(volumeUuid);
        String dataDir = mHost.dataDirectory();
        if (dataDir == null || dataDir.isEmpty()) {
            return 0L;
        }
        long total = Math.max(0L, mHost.totalSpace(dataDir));
        long usable = Math.max(0L, mHost.usableSpace(dataDir));
        long lowReserve = Math.min((total * STORAGE_LOW_PERCENT) / 100L, STORAGE_LOW_MAX_BYTES);
        return Math.max(0L, usable - lowReserve);
    }

    void allocateBytes(String volumeUuid, long bytes, int flags, String callingPackage) {
        if (bytes < 0L) {
            throw new IllegalArgumentException("Cannot allocate negative bytes: " + bytes);
        }
        long allocatable = getAllocatableBytes(volumeUuid, flags, callingPackage);
        if (bytes > allocatable) {
            throw new Parcel(new IOException(
                    "Failed to allocate " + bytes + " because only " + allocatable + " allocatable"));
        }
        // Space verified available on the backing OH filesystem; no clearable cache
        // eviction is required when bytes <= allocatable.
    }
}
