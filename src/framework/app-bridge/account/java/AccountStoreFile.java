/*
 * AccountStoreFile.java
 *
 * The account store on disk (S1, R-ADP-054): AccountLogic.Host's load / save / storeGeneration / lockStore /
 * unlockStore for AccountManagerAdapter.  No Android types: rename(2) and the directory fsync come through Ops
 * (android.system.Os in the adapter), so tool/tests/host_account_test.py runs this class on a real temp directory.
 *
 * Files in the app's no-backup directory:
 *   oh_accounts.db          the store; replaced only by rename, so a reader sees the old or the new store, whole
 *   oh_accounts.db.new-PID  a writer's temp file, alive only while that writer holds the lock
 *   oh_accounts.lock        the cross-process lock (exclusive FileChannel lock)
 */
package adapter.account;

import java.io.Closeable;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.OpenOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

public final class AccountStoreFile {

    /** A freshly created 0600 temp file writer (closed after fsync, before atomic rename). */
    public interface TempWriter extends Closeable {
        void writeAndSync(byte[] data) throws IOException;
        /** Device ID captured from the open staging fd (-1 if unavailable). */
        default long dev() { return -1L; }
        /** Inode number captured from the open staging fd (-1 if unavailable). */
        default long ino() { return -1L; }
        /**
         * Verify the committed target after rename is a regular, single-link, mode 0600 file matching
         * this staging inode and exact expected bytes — reading back through THIS open staging fd
         * (never calling open(target) on the committed pathname, so it can never block on a FIFO or
         * open/close a hardlink to oh_accounts.lock and drop held POSIX fcntl locks).
         */
        default boolean verifyCommitted0600(File target, byte[] expectedData) throws IOException {
            return verifyCommitted0600Default(target, dev(), ino(), expectedData);
        }
    }

    /** The platform calls (android.system.Os in the adapter) and its log. */
    public interface Ops {
        /** rename(2): atomic; a failure is an IOException. */
        void rename(String from, String to) throws IOException;
        /** Open the directory read-only and fsync it, so a rename in it is durable. */
        void fsyncDir(File dir) throws IOException;
        /**
         * Create a brand-new temp store file with owner-only 0600 permissions, refusing symlinks
         * and pre-existing files (O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600 + fchmod 0600).
         */
        default TempWriter openTemp0600(File tmp) throws IOException {
            return openTemp0600Default(tmp);
        }
        /**
         * Verify the committed target after rename is a regular, single-link, mode 0600 file
         * matching the staging inode (when expectedIno >= 0) and exact expected bytes on the same fd.
         */
        default boolean verifyCommitted0600(File file, long expectedDev, long expectedIno, byte[] expectedData)
                throws IOException {
            return verifyCommitted0600Default(file, expectedDev, expectedIno, expectedData);
        }
        /**
         * Best-effort tighten an existing regular single-link (non-symlink) file to 0600 without creating it.
         */
        default void tightenExisting0600(File file) throws IOException {
            tightenExisting0600Default(file);
        }
        /**
         * Best-effort ensure the lock file is 0600 BEFORE opening/locking it (never open/close a
         * second descriptor after tryLock, which would drop process-scoped POSIX fcntl locks).
         */
        default void prepareLock0600(File lockFile) throws IOException {
            prepareLock0600Default(lockFile);
        }
        /**
         * Unlink an unverified store file during fail-closed rollback (POSIX unlink operates on the
         * directory entry itself, including symlinks, without following them).
         */
        default boolean deleteUnverifiedStore(File file) throws IOException {
            return Files.deleteIfExists(file.toPath());
        }
        /**
         * Read a prior store snapshot for rollback via a single O_NOFOLLOW open + fstat inode check
         * against (lockDev, lockIno), reading bytes from that same open descriptor (never re-opening
         * by pathname). If the opened descriptor aliases the held lock inode, closing it is deferred
         * into deferredLockAliasCloses until unlockStore() so POSIX fcntl locks are never dropped.
         */
        default byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
            return readPriorSnapshotIfSafeDefault(file, lockDev, lockIno, deferredLockAliasCloses);
        }
        void warn(String message);
        void error(String message);
    }

    private static final Set<PosixFilePermission> MODE_0600 =
            PosixFilePermissions.fromString("rw-------");

    static TempWriter openTemp0600Default(File tmp) throws IOException {
        Path p = tmp.toPath();
        if (Files.isSymbolicLink(p)) {
            throw new IOException("Refusing symlink temp store: " + tmp);
        }
        Set<OpenOption> opts = new HashSet<>(Arrays.asList(
                StandardOpenOption.READ,
                StandardOpenOption.WRITE,
                StandardOpenOption.CREATE_NEW,
                LinkOption.NOFOLLOW_LINKS));
        FileChannel ch = FileChannel.open(p, opts, PosixFilePermissions.asFileAttribute(MODE_0600));
        boolean ok = false;
        try {
            if (Files.isSymbolicLink(p)) {
                throw new IOException("Refusing symlink temp store: " + tmp);
            }
            Files.setPosixFilePermissions(p, MODE_0600);
            final long dev = readUnixLongAttr(p, "unix:dev");
            final long ino = readUnixLongAttr(p, "unix:ino");
            ok = true;
            return new TempWriter() {
                @Override
                public void writeAndSync(byte[] data) throws IOException {
                    ByteBuffer buf = ByteBuffer.wrap(data);
                    while (buf.hasRemaining()) {
                        ch.write(buf);
                    }
                    ch.force(true);
                }

                @Override
                public long dev() {
                    return dev;
                }

                @Override
                public long ino() {
                    return ino;
                }

                @Override
                public boolean verifyCommitted0600(File target, byte[] expectedData) throws IOException {
                    Path tp = target.toPath();
                    if (Files.isSymbolicLink(tp)
                            || !Files.isRegularFile(tp, LinkOption.NOFOLLOW_LINKS)
                            || !isSingleHardLink(tp)) {
                        return false;
                    }
                    if (!MODE_0600.equals(Files.getPosixFilePermissions(tp, LinkOption.NOFOLLOW_LINKS))) {
                        return false;
                    }
                    if (ino >= 0) {
                        long tdev = readUnixLongAttr(tp, "unix:dev");
                        long tino = readUnixLongAttr(tp, "unix:ino");
                        if (tdev != dev || tino != ino) {
                            return false;
                        }
                    }
                    if (expectedData != null) {
                        if (ch.size() != expectedData.length) return false;
                        byte[] actual = new byte[expectedData.length];
                        ByteBuffer bb = ByteBuffer.wrap(actual);
                        long pos = 0;
                        while (bb.hasRemaining()) {
                            int n = ch.read(bb, pos);
                            if (n < 0) return false;
                            pos += n;
                        }
                        if (!Arrays.equals(actual, expectedData)) return false;
                    }
                    return true;
                }

                @Override
                public void close() throws IOException {
                    ch.close();
                }
            };
        } finally {
            if (!ok) {
                try {
                    ch.close();
                } catch (IOException ignored) {
                }
                try {
                    Files.deleteIfExists(p);
                } catch (IOException ignored) {
                }
            }
        }
    }

    private static long readUnixLongAttr(Path p, String attr) {
        try {
            Object v = Files.getAttribute(p, attr, LinkOption.NOFOLLOW_LINKS);
            return (v instanceof Number) ? ((Number) v).longValue() : -1L;
        } catch (IOException | UnsupportedOperationException | IllegalArgumentException e) {
            return -1L;
        }
    }

    private static boolean isSingleHardLink(Path p) throws IOException {
        Object nlink = Files.getAttribute(p, "unix:nlink", LinkOption.NOFOLLOW_LINKS);
        return (nlink instanceof Number) && ((Number) nlink).longValue() == 1L;
    }

    static boolean verifyCommitted0600Default(File file, long expectedDev, long expectedIno, byte[] expectedData)
            throws IOException {
        Path p = file.toPath();
        if (Files.isSymbolicLink(p)
                || !Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS)
                || !isSingleHardLink(p)) {
            return false;
        }
        if (!MODE_0600.equals(Files.getPosixFilePermissions(p, LinkOption.NOFOLLOW_LINKS))) {
            return false;
        }
        if (expectedIno >= 0) {
            long dev = readUnixLongAttr(p, "unix:dev");
            long ino = readUnixLongAttr(p, "unix:ino");
            if (dev != expectedDev || ino != expectedIno) {
                return false;
            }
        }
        return expectedData == null || Arrays.equals(Files.readAllBytes(p), expectedData);
    }

    static void tightenExisting0600Default(File file) throws IOException {
        Path p = file.toPath();
        if (Files.isSymbolicLink(p)
                || !Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS)
                || !isSingleHardLink(p)) {
            return;
        }
        if (!MODE_0600.equals(Files.getPosixFilePermissions(p, LinkOption.NOFOLLOW_LINKS))) {
            Files.setPosixFilePermissions(p, MODE_0600);
        }
    }

    static void prepareLock0600Default(File lockFile) throws IOException {
        Path p = lockFile.toPath();
        if (Files.isSymbolicLink(p)) {
            return;
        }
        if (!Files.exists(p, LinkOption.NOFOLLOW_LINKS)) {
            Set<OpenOption> opts = new HashSet<>(Arrays.asList(
                    StandardOpenOption.WRITE,
                    StandardOpenOption.CREATE_NEW,
                    LinkOption.NOFOLLOW_LINKS));
            try (FileChannel ch = FileChannel.open(p, opts, PosixFilePermissions.asFileAttribute(MODE_0600))) {
                if (isSingleHardLink(p)) {
                    Files.setPosixFilePermissions(p, MODE_0600);
                }
                return;
            } catch (java.nio.file.FileAlreadyExistsException ignored) {
                // Raced with another creator: fall through to tighten existing file.
            }
        }
        tightenExisting0600Default(lockFile);
    }

    static final String STORE = "oh_accounts.db";
    static final String UNVERIFIED_MARKER = STORE + ".unverified";
    static final String LOCK = "oh_accounts.lock";
    static final String TEMP_INFIX = ".new-";
    /** How long lockStore waits for another process's lock before the write is refused. */
    static final long LOCK_WAIT_MS = 1500;
    static final long LOCK_RETRY_MS = 50;

    private final File dir;
    private final int pid;
    private final Ops ops;
    private final LockIo io;

    public AccountStoreFile(File dir, int pid, Ops ops) {
        this(dir, pid, ops, SYSTEM_LOCKS);
    }

    AccountStoreFile(File dir, int pid, Ops ops, LockIo io) {
        this.dir = dir;
        this.pid = pid;
        this.ops = ops;
        this.io = io;
    }

    private File storeFile() {
        return new File(dir, STORE);
    }

    private File unverifiedMarkerFile() {
        return new File(dir, UNVERIFIED_MARKER);
    }

    private boolean hasUnverifiedMarker() {
        return Files.exists(unverifiedMarkerFile().toPath(), LinkOption.NOFOLLOW_LINKS);
    }

    private void writeUnverifiedMarker() {
        File marker = unverifiedMarkerFile();
        Path mp = marker.toPath();
        if (Files.isSymbolicLink(mp)) {
            ops.error("[account] unverified marker path is a symlink: " + marker);
            return;
        }
        try (TempWriter w = ops.openTemp0600(marker)) {
            w.writeAndSync("unverified\n".getBytes(java.nio.charset.StandardCharsets.UTF_8));
            ops.fsyncDir(dir);
        } catch (IOException | RuntimeException e) {
            try {
                ops.tightenExisting0600(marker);
            } catch (Throwable ignored) {
            }
            if (!Files.exists(mp, LinkOption.NOFOLLOW_LINKS)) {
                ops.error("[account] failed to write unverified store marker: " + e);
            }
        }
    }

    private void clearUnverifiedMarker() {
        File marker = unverifiedMarkerFile();
        try {
            if (Files.deleteIfExists(marker.toPath())) {
                ops.fsyncDir(dir);
            }
        } catch (IOException | RuntimeException e) {
            ops.warn("[account] failed to clear unverified store marker: " + e);
        }
    }

    static byte[] readPriorSnapshotIfSafeDefault(File file, long lockDev, long lockIno,
            java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
        Path p = file.toPath();
        if (Files.isSymbolicLink(p) || !Files.exists(p, LinkOption.NOFOLLOW_LINKS)) {
            return null;
        }
        Set<OpenOption> opts = new HashSet<>(Arrays.asList(
                StandardOpenOption.READ,
                LinkOption.NOFOLLOW_LINKS));
        FileChannel ch = FileChannel.open(p, opts);
        boolean deferred = false;
        try {
            long dev = readUnixLongAttr(p, "unix:dev");
            long ino = readUnixLongAttr(p, "unix:ino");
            if (lockIno >= 0 && ino >= 0 && dev == lockDev && ino == lockIno) {
                if (deferredLockAliasCloses != null) {
                    deferredLockAliasCloses.add(ch);
                    deferred = true;
                }
                return null;
            }
            if (!Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS) || !isSingleHardLink(p)) {
                return null;
            }
            long sz = ch.size();
            if (sz < 0 || sz > 16 * 1024 * 1024) return null;
            byte[] buf = new byte[(int) sz];
            ByteBuffer bb = ByteBuffer.wrap(buf);
            int off = 0;
            while (off < buf.length) {
                int n = ch.read(bb, off);
                if (n <= 0) break;
                off += n;
            }
            return off == buf.length ? buf : Arrays.copyOf(buf, off);
        } finally {
            if (!deferred) {
                ch.close();
            }
        }
    }

    private boolean aliasesLockFile(File f) {
        Path p = f.toPath();
        File lock = new File(dir, LOCK);
        final String key = lockKey(lock);
        final long[] heldIno;
        synchronized (HELD_IN_PROCESS) {
            heldIno = LOCK_HELD_INODE.get(key);
        }
        try {
            long fLDev = readUnixLongAttr(p, "unix:dev");
            long fLIno = readUnixLongAttr(p, "unix:ino");
            long fDev = fLDev;
            long fIno = fLIno;
            if (Files.isSymbolicLink(p)) {
                try {
                    Object dv = Files.getAttribute(p, "unix:dev");
                    Object iv = Files.getAttribute(p, "unix:ino");
                    if (dv instanceof Number) fDev = ((Number) dv).longValue();
                    if (iv instanceof Number) fIno = ((Number) iv).longValue();
                } catch (IOException | UnsupportedOperationException | IllegalArgumentException ignored) {
                }
            }
            if (heldIno != null && heldIno[1] >= 0
                    && ((fLIno >= 0 && fLDev == heldIno[0] && fLIno == heldIno[1])
                            || (fIno >= 0 && fDev == heldIno[0] && fIno == heldIno[1]))) {
                return true;
            }
            if (lock.exists()) {
                Path lp = lock.toPath();
                long lDev = readUnixLongAttr(lp, "unix:dev");
                long lIno = readUnixLongAttr(lp, "unix:ino");
                if (lIno >= 0
                        && ((fLIno >= 0 && fLDev == lDev && fLIno == lIno)
                                || (fIno >= 0 && fDev == lDev && fIno == lIno))) {
                    return true;
                }
            }
        } catch (RuntimeException ignored) {
        }
        return false;
    }

    private Path checkedReadableStorePath(File f) throws IOException {
        if (hasUnverifiedMarker()) {
            throw new IOException("store poisoned by unverified write marker");
        }
        if (aliasesLockFile(f)) {
            throw new IOException("store aliases lock file");
        }
        return f.toPath();
    }

    /**
     * The main file, read directly.  Not AtomicFile: its openRead deletes a ".new" file when the main file
     * exists (AtomicFile.java:254), which would destroy another process's write in progress.  A writer replaces
     * the main file by rename, so a reader sees either the old or the new store, whole.
     */
    public byte[] load() {
        File f = storeFile();
        if (!f.exists()) return null;
        final byte[] data;
        try {
            data = Files.readAllBytes(checkedReadableStorePath(f));
        } catch (IOException | RuntimeException e) {
            // an existing store that cannot be read: AccountLogic keeps it untouched (no write)
            ops.error("[account] store unreadable, kept as it is: " + e);
            return new byte[0];
        }
        // Coordinate with lockStore() via LOCK_ACTIVE + TIGHTENING_IN_PROCESS so tightenExisting0600()
        // NEVER runs concurrently with a held POSIX fcntl lock on oh_accounts.lock in this process:
        //  - if lockStore() has LOCK_ACTIVE for key, load() records PENDING_TIGHTEN_AFTER_UNLOCK (drained
        //    atomically with clearing LOCK_ACTIVE in unlockStore / lockStore failure);
        //  - otherwise load() increments TIGHTENING_IN_PROCESS so any subsequent lockStore() waits for
        //    tightening to finish before opening/locking oh_accounts.lock. Zero I/O inside synchronized.
        final String key = lockKey(new File(dir, LOCK));
        boolean enteredTighten = false;
        synchronized (HELD_IN_PROCESS) {
            if (!LOCK_ACTIVE.contains(key)) {
                TIGHTENING_IN_PROCESS.put(key, TIGHTENING_IN_PROCESS.getOrDefault(key, 0) + 1);
                enteredTighten = true;
            } else {
                PENDING_TIGHTEN_AFTER_UNLOCK.add(key);
            }
        }
        if (enteredTighten) {
            try {
                ops.tightenExisting0600(f);
            } catch (Throwable t) {
                ops.warn("[account] store chmod 0600 skipped: " + t);
            } finally {
                decrementTightening(key);
            }
        }
        return data;
    }

    /**
     * Write a per-process temp file, fsync it and rename it over the main file (rename(2) is atomic and its
     * failure is an error here, unlike AtomicFile.finishWrite, which only logs it -- AtomicFile.java:182).  True
     * only when the main file then holds exactly these bytes; otherwise AccountLogic rolls its change back.
     * Called only under the lock (AccountLogic.persist).
     */
    public boolean save(byte[] data) {
        File f = storeFile();
        File tmp = new File(dir, STORE + TEMP_INFIX + pid);
        if (Files.isSymbolicLink(f.toPath())) {
            ops.warn("[account] refusing symlink store: " + f);
            return false;
        }
        removeStaleTemps();
        final File snapLockFile = new File(dir, LOCK);
        final String lkSnap = lockKey(snapLockFile);
        long lockDev = -1L;
        long lockIno = -1L;
        synchronized (HELD_IN_PROCESS) {
            long[] held = LOCK_HELD_INODE.get(lkSnap);
            if (held != null && held[1] >= 0) {
                lockDev = held[0];
                lockIno = held[1];
            }
        }
        if (lockIno < 0 && snapLockFile.exists()) {
            lockDev = readUnixLongAttr(snapLockFile.toPath(), "unix:dev");
            lockIno = readUnixLongAttr(snapLockFile.toPath(), "unix:ino");
        }
        boolean hadPrior = false;
        byte[] priorBytes = null;
        java.util.List<AutoCloseable> deferredAliases = new java.util.ArrayList<>(1);
        try {
            if (Files.exists(f.toPath(), LinkOption.NOFOLLOW_LINKS) && !aliasesLockFile(f)) {
                priorBytes = ops.readPriorSnapshotIfSafe(f, lockDev, lockIno, deferredAliases);
                hadPrior = priorBytes != null;
            }
        } catch (IOException | RuntimeException e) {
            priorBytes = null;
        } finally {
            if (!deferredAliases.isEmpty()) {
                boolean deferToUnlock;
                synchronized (HELD_IN_PROCESS) {
                    deferToUnlock = LOCK_ACTIVE.contains(lkSnap);
                    if (deferToUnlock) {
                        DEFERRED_LOCK_ALIAS_CLOSES.computeIfAbsent(lkSnap, k -> new java.util.ArrayList<>())
                                .addAll(deferredAliases);
                    }
                }
                if (!deferToUnlock) {
                    closeQuietlyAll(deferredAliases);
                }
            }
        }
        boolean createdTmp = false;
        boolean renamed = false;
        boolean committed = false;
        try (TempWriter out = ops.openTemp0600(tmp)) {
            createdTmp = true;
            out.writeAndSync(data);
            if (Files.isSymbolicLink(tmp.toPath()) || Files.isSymbolicLink(f.toPath())) {
                ops.warn("[account] refusing symlink store during rename");
                return false;
            }
            // Pre-rename check refuses an existing symlink store; POSIX rename(2) itself never follows a
            // destination symlink, and out.verifyCommitted0600 proves f is our regular single-link 0600 inode
            // while reading back through our own staging fd (zero pathname open on f).
            ops.rename(tmp.getPath(), f.getPath());
            renamed = true;
            try {
                ops.fsyncDir(dir);   // make the rename itself durable
            } catch (IOException e) {
                ops.warn("[account] store dir fsync: " + e);
            }
            if (tmp.exists() || !out.verifyCommitted0600(f, data)) {
                ops.error("[account] store write not verified (temp left " + tmp.exists() + ")");
                rollbackUnverifiedCommit(f, hadPrior, priorBytes);
                return false;
            }
            clearUnverifiedMarker();
            final String lk = lockKey(new File(dir, LOCK));
            synchronized (HELD_IN_PROCESS) {
                PENDING_TIGHTEN_AFTER_UNLOCK.remove(lk);
            }
            committed = true;
            return true;
        } catch (IOException | RuntimeException e) {
            if (committed) {
                ops.warn("[account] store staging close after verified commit: " + e);
                return true;
            }
            if (renamed) {
                rollbackUnverifiedCommit(f, hadPrior, priorBytes);
            }
            ops.warn("[account] store write failed: " + e);
            return false;
        } catch (Error e) {
            if (!committed && renamed) {
                try {
                    rollbackUnverifiedCommit(f, hadPrior, priorBytes);
                } catch (Throwable t) {
                    if (t != e) e.addSuppressed(t);
                }
            }
            throw e;
        } finally {
            if (createdTmp && !Files.isSymbolicLink(tmp.toPath())) {
                if (tmp.exists() && !tmp.delete()) ops.warn("[account] temp store left: " + tmp);
            }
        }
    }

    /**
     * Fail-closed rollback when post-rename verification fails (or throws) (e.g., staging inode swapped to 0644):
     * never leave a world-readable 0644 file or unverified new-generation data on disk.
     */
    private void rollbackUnverifiedCommit(File f, boolean hadPrior, byte[] priorBytes) {
        try {
            ops.tightenExisting0600(f);
        } catch (Throwable ignored) {
        }
        if (hadPrior && priorBytes != null) {
            File rbTmp = new File(dir, STORE + TEMP_INFIX + pid + ".rb");
            boolean createdRb = false;
            boolean restored = false;
            try (TempWriter rb = ops.openTemp0600(rbTmp)) {
                createdRb = true;
                rb.writeAndSync(priorBytes);
                if (!Files.isSymbolicLink(rbTmp.toPath())) {
                    // POSIX rename(2) atomically replaces a destination symlink itself without following it.
                    ops.rename(rbTmp.getPath(), f.getPath());
                    ops.fsyncDir(dir);
                    if (!rbTmp.exists() && rb.verifyCommitted0600(f, priorBytes)) {
                        restored = true;
                        return;
                    }
                }
            } catch (IOException | RuntimeException e) {
                if (restored) {
                    ops.warn("[account] store rollback staging close after verified restore: " + e);
                    return;
                }
                ops.warn("[account] store rollback restore failed: " + e);
            } catch (Error e) {
                if (!restored) {
                    try {
                        ops.tightenExisting0600(f);
                    } catch (Throwable ignored) {
                    }
                    try {
                        ops.deleteUnverifiedStore(f);
                        ops.fsyncDir(dir);
                    } catch (Throwable t) {
                        if (t != e) e.addSuppressed(t);
                    }
                    if (Files.exists(f.toPath(), LinkOption.NOFOLLOW_LINKS)) {
                        writeUnverifiedMarker();
                    }
                }
                throw e;
            } finally {
                if (createdRb && !Files.isSymbolicLink(rbTmp.toPath()) && rbTmp.exists()) {
                    rbTmp.delete();
                }
            }
        }
        try {
            ops.tightenExisting0600(f);
        } catch (Throwable ignored) {
        }
        // ops.deleteUnverifiedStore unlinks f itself (including a post-rename symlink) without following it.
        try {
            ops.deleteUnverifiedStore(f);
            ops.fsyncDir(dir);
        } catch (IOException | RuntimeException e) {
            ops.warn("[account] store rollback delete failed: " + e);
        }
        if (Files.exists(f.toPath(), LinkOption.NOFOLLOW_LINKS)) {
            writeUnverifiedMarker();
        }
    }

    /**
     * Before this writer creates its temp file: a writer holds the store lock while its temp file exists (save is
     * only called under the lock), so any ".new-<pid>" here was left by a process that died mid-write (an earlier
     * process with this pid included).  Only names with the temp infix: never the store itself, never the lock file.
     * Symlinks are never unlinked or followed here so openTemp0600 fails closed on them.
     */
    private void removeStaleTemps() {
        File[] all = dir.listFiles();
        if (all == null) return;
        String prefix = STORE + TEMP_INFIX;
        for (File t : all) {
            if (t.getName().startsWith(prefix) && !Files.isSymbolicLink(t.toPath()) && !t.delete()) {
                ops.warn("[account] stale temp store not removed: " + t);
            }
        }
    }

    /** The generation in the header (int version, long generation): every write stores the next one. */
    public long storeGeneration() {
        File f = storeFile();
        if (!f.exists()) return -1;
        if (hasUnverifiedMarker()) return AccountLogic.STAMP_UNREADABLE;
        if (aliasesLockFile(f)) return AccountLogic.STAMP_UNREADABLE;
        try (DataInputStream in = new DataInputStream(new FileInputStream(f))) {
            int version = in.readInt();
            if (version == AccountLogic.STORE_VERSION_1) return 0;   // the first store format had no generation
            if (version != AccountLogic.STORE_VERSION) return AccountLogic.STAMP_UNREADABLE;
            return in.readLong();
        } catch (IOException | RuntimeException e) {
            return f.exists() ? AccountLogic.STAMP_UNREADABLE : -1;
        }
    }

    /** One lock file handle: FileChannel.tryLock / release / close (the platform side; tests replace it). */
    interface LockHandle {
        /** True when the exclusive lock was granted (kept by this handle until release). */
        boolean tryLock() throws IOException;
        void release() throws IOException;
        void close() throws IOException;
    }

    /** Opening a lock file, the monotonic clock and the retry sleep (tests replace them). */
    interface LockIo {
        LockHandle open(File lockFile) throws IOException;
        long nanoTime();
        void sleep(long ms) throws InterruptedException;
    }

    static final LockIo SYSTEM_LOCKS = new LockIo() {
        @Override
        public LockHandle open(File lockFile) throws IOException {
            final RandomAccessFile raf = new RandomAccessFile(lockFile, "rw");
            return new LockHandle() {
                private FileLock lock;

                @Override
                public boolean tryLock() throws IOException {
                    lock = raf.getChannel().tryLock();
                    return lock != null;
                }

                @Override
                public void release() throws IOException {
                    if (lock != null) lock.release();
                }

                @Override
                public void close() throws IOException {
                    raf.close();
                }
            };
        }

        @Override
        public long nanoTime() {
            return System.nanoTime();
        }

        @Override
        public void sleep(long ms) throws InterruptedException {
            Thread.sleep(ms);
        }
    };

    /**
     * Lock files this process holds (canonical paths).  POSIX record locks belong to the process: closing ANY
     * descriptor of the file drops the lock another descriptor in this process holds.  So a second caller here must
     * never open the lock file at all -- it is refused at once.
     */
    private static final Set<String> HELD_IN_PROCESS = new HashSet<>();
    /** Number of in-flight load() tightenExisting0600 calls per lock key (guarded by HELD_IN_PROCESS). */
    private static final java.util.Map<String, Integer> TIGHTENING_IN_PROCESS = new java.util.HashMap<>();
    /** Lock keys where a locked load() skipped tightening and deferred it until unlock (guarded by HELD_IN_PROCESS). */
    private static final Set<String> LOCK_ACTIVE = new HashSet<>();
    /** Held lock inode (dev, ino) per lock key while LOCK_ACTIVE (guarded by HELD_IN_PROCESS). */
    private static final java.util.Map<String, long[]> LOCK_HELD_INODE = new java.util.HashMap<>();
    /** Descriptors opened on a lock-inode alias during save() snapshot, deferred until unlock (guarded by HELD_IN_PROCESS). */
    private static final java.util.Map<String, java.util.List<AutoCloseable>> DEFERRED_LOCK_ALIAS_CLOSES =
            new java.util.HashMap<>();
    private static final Set<String> PENDING_TIGHTEN_AFTER_UNLOCK = new HashSet<>();
    private static final Set<String> DEFERRED_TIGHTEN_QUEUED = new HashSet<>();
    private static final java.util.concurrent.ThreadPoolExecutor DEFERRED_TIGHTEN_EXEC;
    static {
        java.util.concurrent.ThreadPoolExecutor exec = new java.util.concurrent.ThreadPoolExecutor(
                4, 4, 15L, java.util.concurrent.TimeUnit.SECONDS,
                new java.util.concurrent.LinkedBlockingQueue<>(),
                r -> {
                    Thread t = new Thread(r, "account-store-tighten");
                    t.setDaemon(true);
                    return t;
                });
        exec.allowCoreThreadTimeOut(true);
        DEFERRED_TIGHTEN_EXEC = exec;
    }

    private static void decrementTightening(String key) {
        synchronized (HELD_IN_PROCESS) {
            int remaining = TIGHTENING_IN_PROCESS.getOrDefault(key, 1) - 1;
            if (remaining <= 0) {
                TIGHTENING_IN_PROCESS.remove(key);
                HELD_IN_PROCESS.notifyAll();
            } else {
                TIGHTENING_IN_PROCESS.put(key, remaining);
            }
        }
    }

    private static void closeQuietlyAll(java.util.List<AutoCloseable> list) {
        if (list == null) return;
        for (AutoCloseable c : list) {
            if (c == null) continue;
            try {
                c.close();
            } catch (Exception ignored) {
            }
        }
    }

    private static void finishUnlockAndTightenIfDeferred(File dir, String key, Ops ops) {
        final boolean needTighten;
        final java.util.List<AutoCloseable> aliasCloses;
        synchronized (HELD_IN_PROCESS) {
            LOCK_ACTIVE.remove(key);
            LOCK_HELD_INODE.remove(key);
            aliasCloses = DEFERRED_LOCK_ALIAS_CLOSES.remove(key);
            needTighten = PENDING_TIGHTEN_AFTER_UNLOCK.remove(key) && dir != null;
            if (needTighten) {
                TIGHTENING_IN_PROCESS.put(key, TIGHTENING_IN_PROCESS.getOrDefault(key, 0) + 1);
            }
        }
        closeQuietlyAll(aliasCloses);
        if (needTighten) {
            try {
                ops.tightenExisting0600(new File(dir, STORE));
            } catch (Throwable t) {
                ops.warn("[account] deferred store chmod 0600 skipped: " + t);
            } finally {
                decrementTightening(key);
            }
        }
    }

    private static void scheduleDeferredTightenOnLockFailure(File dir, String key, Ops ops) {
        final boolean submit;
        final java.util.List<AutoCloseable> aliasCloses;
        synchronized (HELD_IN_PROCESS) {
            LOCK_ACTIVE.remove(key);
            LOCK_HELD_INODE.remove(key);
            aliasCloses = DEFERRED_LOCK_ALIAS_CLOSES.remove(key);
            boolean needTighten = PENDING_TIGHTEN_AFTER_UNLOCK.remove(key) && dir != null;
            if (needTighten && DEFERRED_TIGHTEN_QUEUED.add(key)) {
                TIGHTENING_IN_PROCESS.put(key, TIGHTENING_IN_PROCESS.getOrDefault(key, 0) + 1);
                submit = true;
            } else {
                submit = false;
            }
        }
        closeQuietlyAll(aliasCloses);
        if (!submit) return;
        try {
            DEFERRED_TIGHTEN_EXEC.execute(() -> {
                synchronized (HELD_IN_PROCESS) {
                    DEFERRED_TIGHTEN_QUEUED.remove(key);
                }
                try {
                    ops.tightenExisting0600(new File(dir, STORE));
                } catch (Throwable t) {
                    ops.warn("[account] deferred store chmod 0600 skipped: " + t);
                } finally {
                    decrementTightening(key);
                }
            });
        } catch (Throwable t) {
            synchronized (HELD_IN_PROCESS) {
                DEFERRED_TIGHTEN_QUEUED.remove(key);
                PENDING_TIGHTEN_AFTER_UNLOCK.add(key);
            }
            decrementTightening(key);
            ops.warn("[account] deferred store chmod 0600 dispatch skipped: " + t);
        }
    }

    /** A granted lock: its handle and the in-process entry (released once). */
    private static final class Token {
        final String key;
        final File dir;
        final LockHandle handle;
        boolean released;

        Token(String key, LockHandle handle) {
            this(key, null, handle);
        }

        Token(String key, File dir, LockHandle handle) {
            this.key = key;
            this.dir = dir;
            this.handle = handle;
        }
    }

    private static String lockKey(File lockFile) {
        try {
            return lockFile.getCanonicalPath();
        } catch (IOException e) {
            return lockFile.getAbsolutePath();
        }
    }

    /**
     * The app's processes share the store: an exclusive FileChannel lock on a sibling lock file.  Never a blocking
     * lock(): OH freezes background processes, and a frozen holder would block this caller -- possibly the main
     * thread -- for good (ANR).  Within LOCK_WAIT_MS on the monotonic clock (opening the file and every tryLock
     * included) tryLock is retried every LOCK_RETRY_MS; null when the lock is not taken by then, cannot be taken,
     * or is already held in this process: AccountLogic then refuses the write (fail closed).
     */
    public Object lockStore() {
        final long deadline = io.nanoTime() + LOCK_WAIT_MS * 1_000_000L;
        final File lockFile = new File(dir, LOCK);
        final String key = lockKey(lockFile);
        synchronized (HELD_IN_PROCESS) {
            if (!HELD_IN_PROCESS.add(key)) {
                ops.warn("[account] store lock already held in this process: not taken (no second handle)");
                return null;
            }
            LOCK_ACTIVE.add(key);
        }
        Token granted = null;
        LockHandle handle = null;
        try {
            // Wait for any in-flight load() tightenExisting0600 on this directory to finish closing its fd
            // BEFORE opening or locking oh_accounts.lock. New load() callers already see key in HELD_IN_PROCESS
            // and skip tightening. Respect deadline so lockStore() remains bounded, and never log inside the lock.
            boolean tightenTimedOut = false;
            boolean waitedTighten = false;
            synchronized (HELD_IN_PROCESS) {
                while (TIGHTENING_IN_PROCESS.getOrDefault(key, 0) > 0) {
                    waitedTighten = true;
                    final long leftNs = deadline - io.nanoTime();
                    if (leftNs <= 0) {
                        tightenTimedOut = true;
                        break;
                    }
                    long waitMs = Math.min(LOCK_RETRY_MS, (leftNs + 999_999L) / 1_000_000L);
                    HELD_IN_PROCESS.wait(Math.max(1L, waitMs));
                }
            }
            if (tightenTimedOut || (waitedTighten && deadline - io.nanoTime() <= 0)) {
                ops.warn("[account] store lock wait timed out waiting for load tighten");
                return null;
            }
            // Prepare/tighten lock file to 0600 BEFORE opening or locking it: HELD_IN_PROCESS
            // guarantees no descriptor for lockFile is open in this process yet, so closing a
            // chmod descriptor here cannot drop any POSIX fcntl record lock.
            try {
                ops.prepareLock0600(lockFile);
            } catch (IOException | RuntimeException e) {
                ops.warn("[account] lock chmod 0600 skipped: " + e);
            }
            if (deadline - io.nanoTime() <= 0) {
                ops.warn("[account] store lock wait timed out during lock prepare");
                return null;
            }
            Path lp = lockFile.toPath();
            if (Files.isSymbolicLink(lp)
                    || (Files.exists(lp, LinkOption.NOFOLLOW_LINKS)
                            && (!Files.isRegularFile(lp, LinkOption.NOFOLLOW_LINKS) || !isSingleHardLink(lp)))) {
                ops.warn("[account] store lock unavailable: unsafe lock path " + lockFile);
                return null;
            }
            handle = io.open(lockFile);
            long lockDev = readUnixLongAttr(lockFile.toPath(), "unix:dev");
            long lockIno = readUnixLongAttr(lockFile.toPath(), "unix:ino");
            if (lockIno >= 0) {
                synchronized (HELD_IN_PROCESS) {
                    LOCK_HELD_INODE.put(key, new long[] { lockDev, lockIno });
                }
            }
            Exception lastError = null;
            while (true) {
                try {
                    if (handle.tryLock()) {
                        granted = new Token(key, dir, handle);
                        break;
                    }
                } catch (IOException | RuntimeException e) {
                    lastError = e;   // e.g. no lock support here: retried, then refused
                }
                final long left = deadline - io.nanoTime();
                if (left <= 0) {
                    ops.warn("[account] store lock not taken in " + LOCK_WAIT_MS + " ms"
                            + (lastError == null ? ": held elsewhere" : ": " + lastError));
                    break;
                }
                io.sleep(Math.min(LOCK_RETRY_MS, (left + 999_999) / 1_000_000));
            }
        } catch (IOException | RuntimeException e) {
            ops.warn("[account] store lock unavailable: " + e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            ops.warn("[account] store lock wait interrupted");
        } finally {
            if (granted == null) {
                if (handle != null) {
                    try {
                        handle.close();
                    } catch (IOException ignored) {
                        // closing a file we failed to lock
                    }
                }
                try {
                    scheduleDeferredTightenOnLockFailure(dir, key, ops);
                } catch (Error e) {
                    synchronized (HELD_IN_PROCESS) {
                        HELD_IN_PROCESS.remove(key);
                    }
                    throw e;
                }
                synchronized (HELD_IN_PROCESS) {
                    HELD_IN_PROCESS.remove(key);
                }
            }
        }
        return granted;
    }

    /** Release a lockStore token (null: nothing).  Needs no store directory, so it works without an app context. */
    public static void unlockStore(Object token, Ops ops) {
        if (!(token instanceof Token)) return;
        final Token t = (Token) token;
        synchronized (t) {
            if (t.released) return;
            t.released = true;
        }
        try {
            t.handle.release();
        } catch (IOException | RuntimeException e) {
            ops.warn("[account] store unlock: " + e);
        }
        try {
            t.handle.close();
        } catch (IOException e) {
            // released above
        }
        try {
            finishUnlockAndTightenIfDeferred(t.dir, t.key, ops);
        } catch (Error e) {
            synchronized (HELD_IN_PROCESS) {
                HELD_IN_PROCESS.remove(t.key);
            }
            throw e;
        }
        synchronized (HELD_IN_PROCESS) {
            HELD_IN_PROCESS.remove(t.key);
        }
    }
}
