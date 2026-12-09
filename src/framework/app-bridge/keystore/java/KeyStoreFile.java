/*
 * KeyStoreFile.java
 *
 * The software AndroidKeyStore's file on disk (R-ADP-068): read, atomic replace, and the bounded cross-process
 * lock.  No Android types: the platform calls (owner-only create, chmod, rename(2), directory fsync) come through
 * Ops (android.system.Os in AndroidKeyStoreInstaller), so tool/tests/host_keystore_test.py runs this class on a
 * real temp directory and in two JVMs at once.
 *
 * Files in <dataDir>/no_backup/oh_keystore/ (directory 0700, files 0600; the app's own uid):
 *   keystore.db             the store; replaced only by rename, so a reader sees the old or the new store, whole
 *   keystore.db.new-PID     a writer's temp file, alive only while that writer holds the lock
 *   keystore.lock           the cross-process lock (exclusive FileChannel lock)
 *   keystore.db.corrupt-T   a store that failed its checksum, moved aside (never deleted) by SoftwareKeyStore
 *
 * Write discipline is AccountStoreFile's (R-ADP-054, PR #94): an in-process mutex keyed by the lock file's canonical
 * path is taken BEFORE the FileChannel lock (POSIX record locks belong to the process: a second descriptor of the
 * lock file closed by another thread would drop the lock), both waits are bounded by one deadline on the monotonic
 * clock, and a writer that does not get the lock is refused (null token) -- nothing is ever written unlocked.
 */
package adapter.keystore;

import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.locks.ReentrantLock;

public final class KeyStoreFile {

    /** The platform calls and the log. */
    public interface Ops {
        /** Create {@code dir} (and nothing above it) with mode 0700, or chmod an existing one to 0700. */
        void ensureOwnerOnlyDir(File dir) throws IOException;
        /** Create a NEW file with mode 0600 (O_CREAT | O_EXCL) and open it for writing. */
        OutputStream createOwnerOnly(File file) throws IOException;
        /** chmod 0600 (the lock file, created by RandomAccessFile). */
        void chmodOwnerOnly(File file) throws IOException;
        /** rename(2): atomic; a failure is an IOException. */
        void rename(File from, File to) throws IOException;
        /** Open the directory read-only and fsync it, so a rename in it is durable. */
        void fsyncDir(File dir) throws IOException;
        int pid();
        void warn(String message);
        void error(String message);
    }

    static final String STORE = "keystore.db";
    static final String LOCK = "keystore.lock";
    static final String TEMP_INFIX = ".new-";
    static final String CORRUPT_INFIX = ".corrupt-";
    /** How long a writer waits for the lock (in-process mutex and file lock together) before it is refused. */
    static final long LOCK_WAIT_MS = 1500;
    static final long LOCK_RETRY_MS = 50;

    private final File dir;
    private final Ops ops;
    private final LockIo io;

    public KeyStoreFile(File dir, Ops ops) {
        this(dir, ops, SYSTEM_LOCKS);
    }

    KeyStoreFile(File dir, Ops ops, LockIo io) {
        this.dir = dir;
        this.ops = ops;
        this.io = io;
    }

    public File dir() {
        return dir;
    }

    File storeFile() {
        return new File(dir, STORE);
    }

    /** The store's bytes; null when there is none; an IOException when it exists and cannot be read. */
    public byte[] read() throws IOException {
        File f = storeFile();
        if (!f.exists()) return null;
        return Files.readAllBytes(f.toPath());
    }

    /**
     * The first {@code n} bytes of the store (the header), or null when there is none or it is shorter.  Readers
     * use it to see whether another process replaced the store since they last read it.
     */
    public byte[] readHeader(int n) {
        File f = storeFile();
        try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
            byte[] b = new byte[n];
            int off = 0;
            while (off < n) {
                int r = in.read(b, off, n - off);
                if (r < 0) return null;
                off += r;
            }
            return b;
        } catch (IOException | RuntimeException e) {
            return null;
        }
    }

    /**
     * Write a per-process temp file (created 0600), fsync it and rename it over the store, fsync the directory, and
     * read the store back.  True only when the store then holds exactly these bytes.  Called only under the lock
     * (SoftwareKeyStore.mutate), so any other temp file here was left by a writer that died.
     */
    public boolean write(byte[] data) {
        File f = storeFile();
        File tmp = new File(dir, STORE + TEMP_INFIX + ops.pid());
        try {
            ops.ensureOwnerOnlyDir(dir);
        } catch (IOException | RuntimeException e) {
            ops.warn("[keystore] store dir: " + e);
            return false;
        }
        removeStaleTemps();
        try {
            try (OutputStream out = ops.createOwnerOnly(tmp)) {
                out.write(data);
                if (out instanceof java.io.FileOutputStream) ((java.io.FileOutputStream) out).getFD().sync();
            }
            ops.rename(tmp, f);
            try {
                ops.fsyncDir(dir);
            } catch (IOException e) {
                ops.warn("[keystore] store dir fsync: " + e);
            }
            byte[] now = Files.readAllBytes(f.toPath());
            if (tmp.exists() || !Arrays.equals(now, data)) {
                ops.error("[keystore] store write not verified (temp left " + tmp.exists() + ")");
                return false;
            }
            return true;
        } catch (IOException | RuntimeException e) {
            ops.warn("[keystore] store write failed: " + e);
            return false;
        } finally {
            if (tmp.exists() && !tmp.delete()) ops.warn("[keystore] temp store left: " + tmp);
        }
    }

    /**
     * Move a store that failed its checksum aside (keystore.db.corrupt-MILLIS; kept, never deleted) so the app can
     * start over.  Only under the lock, and only when the store still holds exactly {@code seen}: a store another
     * process replaced in the meantime is not touched.  True when moved.
     */
    public boolean quarantine(byte[] seen, long nowMillis) {
        File f = storeFile();
        try {
            byte[] now = f.exists() ? Files.readAllBytes(f.toPath()) : null;
            if (now == null || !Arrays.equals(now, seen)) return false;
            File aside = new File(dir, STORE + CORRUPT_INFIX + nowMillis);
            for (int i = 1; aside.exists(); i++) aside = new File(dir, STORE + CORRUPT_INFIX + nowMillis + "-" + i);
            ops.rename(f, aside);
            try {
                ops.fsyncDir(dir);
            } catch (IOException e) {
                ops.warn("[keystore] store dir fsync: " + e);
            }
            ops.error("[keystore] store failed its checksum; moved aside to " + aside.getName()
                    + " (kept); the app's keys start over");
            return true;
        } catch (IOException | RuntimeException e) {
            ops.warn("[keystore] corrupt store not moved aside: " + e);
            return false;
        }
    }

    /** Temp files of writers that died mid-write (only names with the temp infix; never the store or the lock). */
    private void removeStaleTemps() {
        File[] all = dir.listFiles();
        if (all == null) return;
        String prefix = STORE + TEMP_INFIX;
        for (File t : all) {
            if (t.getName().startsWith(prefix) && !t.delete()) {
                ops.warn("[keystore] stale temp store not removed: " + t);
            }
        }
    }

    // ---- the lock --------------------------------------------------------------------------------------------

    /** One lock file handle: FileChannel.tryLock / release / close (the platform side; tests replace it). */
    interface LockHandle {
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

    /** In-process mutexes, one per lock file (canonical path). */
    private static final Map<String, ReentrantLock> MUTEXES = new HashMap<>();

    static ReentrantLock mutexFor(String key) {
        synchronized (MUTEXES) {
            ReentrantLock m = MUTEXES.get(key);
            if (m == null) {
                m = new ReentrantLock();
                MUTEXES.put(key, m);
            }
            return m;
        }
    }

    static String lockKey(File lockFile) {
        try {
            return lockFile.getCanonicalPath();
        } catch (IOException e) {
            return lockFile.getAbsolutePath();
        }
    }

    /** A granted lock: the in-process mutex (held by the granting thread) and the file lock handle. */
    private static final class Token {
        final ReentrantLock mutex;
        final LockHandle handle;
        boolean released;

        Token(ReentrantLock mutex, LockHandle handle) {
            this.mutex = mutex;
            this.handle = handle;
        }
    }

    /**
     * Take the store lock: first this process's mutex for the lock file, then the exclusive FileChannel lock,
     * both within LOCK_WAIT_MS on the monotonic clock (opening the file and every tryLock included).  Never a
     * blocking lock(): OH freezes background processes, and a frozen holder would block this caller -- possibly the
     * main thread -- for good.  Null when the lock is not taken by then, cannot be taken, or this thread already
     * holds it (no nested second descriptor); the caller then refuses the write (fail closed).
     */
    public Object lock() {
        final long deadline = io.nanoTime() + TimeUnit.MILLISECONDS.toNanos(LOCK_WAIT_MS);
        try {
            ops.ensureOwnerOnlyDir(dir);
        } catch (IOException | RuntimeException e) {
            ops.warn("[keystore] store dir unavailable: " + e);
            return null;
        }
        final File lockFile = new File(dir, LOCK);
        final ReentrantLock mutex = mutexFor(lockKey(lockFile));
        if (mutex.isHeldByCurrentThread()) {
            ops.warn("[keystore] store lock already held by this thread: not taken (no second descriptor)");
            return null;
        }
        try {
            long wait = deadline - io.nanoTime();
            if (wait < 0 || !mutex.tryLock(Math.max(0, wait), TimeUnit.NANOSECONDS)) {
                ops.warn("[keystore] store lock not taken in " + LOCK_WAIT_MS + " ms: held in this process");
                return null;
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            ops.warn("[keystore] store lock wait interrupted");
            return null;
        }
        Token granted = null;
        LockHandle handle = null;
        try {
            boolean existed = lockFile.exists();
            handle = io.open(lockFile);
            if (!existed) {
                try {
                    ops.chmodOwnerOnly(lockFile);
                } catch (IOException e) {
                    ops.warn("[keystore] lock file mode: " + e);
                }
            }
            Exception lastError = null;
            while (true) {
                try {
                    if (handle.tryLock()) {
                        granted = new Token(mutex, handle);
                        break;
                    }
                } catch (IOException | RuntimeException e) {
                    lastError = e;   // e.g. no lock support here: retried, then refused
                }
                final long left = deadline - io.nanoTime();
                if (left <= 0) {
                    ops.warn("[keystore] store lock not taken in " + LOCK_WAIT_MS + " ms"
                            + (lastError == null ? ": held by another process" : ": " + lastError));
                    break;
                }
                io.sleep(Math.min(LOCK_RETRY_MS, (left + 999_999) / 1_000_000));
            }
        } catch (IOException | RuntimeException e) {
            ops.warn("[keystore] store lock unavailable: " + e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            ops.warn("[keystore] store lock wait interrupted");
        } finally {
            if (granted == null) {
                if (handle != null) {
                    try {
                        handle.close();
                    } catch (IOException ignored) {
                        // closing a file we failed to lock
                    }
                }
                mutex.unlock();
            }
        }
        return granted;
    }

    /** Release a lock() token (null: nothing).  Must be called on the thread that took it. */
    public void unlock(Object token) {
        if (!(token instanceof Token)) return;
        final Token t = (Token) token;
        synchronized (t) {
            if (t.released) return;
            t.released = true;
        }
        try {
            t.handle.release();
        } catch (IOException | RuntimeException e) {
            ops.warn("[keystore] store unlock: " + e);
        }
        try {
            t.handle.close();
        } catch (IOException e) {
            // released above
        }
        t.mutex.unlock();
    }
}
