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

import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

public final class AccountStoreFile {

    /** The platform calls (android.system.Os in the adapter) and its log. */
    public interface Ops {
        /** rename(2): atomic; a failure is an IOException. */
        void rename(String from, String to) throws IOException;
        /** Open the directory read-only and fsync it, so a rename in it is durable. */
        void fsyncDir(File dir) throws IOException;
        void warn(String message);
        void error(String message);
    }

    static final String STORE = "oh_accounts.db";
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

    /**
     * The main file, read directly.  Not AtomicFile: its openRead deletes a ".new" file when the main file
     * exists (AtomicFile.java:254), which would destroy another process's write in progress.  A writer replaces
     * the main file by rename, so a reader sees either the old or the new store, whole.
     */
    public byte[] load() {
        File f = storeFile();
        if (!f.exists()) return null;
        try {
            return Files.readAllBytes(f.toPath());
        } catch (IOException | RuntimeException e) {
            // an existing store that cannot be read: AccountLogic keeps it untouched (no write)
            ops.error("[account] store unreadable, kept as it is: " + e);
            return new byte[0];
        }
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
        removeStaleTemps();
        try {
            try (FileOutputStream out = new FileOutputStream(tmp)) {
                out.write(data);
                out.getFD().sync();
            }
            ops.rename(tmp.getPath(), f.getPath());
            try {
                ops.fsyncDir(dir);   // make the rename itself durable
            } catch (IOException e) {
                ops.warn("[account] store dir fsync: " + e);
            }
            byte[] now = Files.readAllBytes(f.toPath());
            if (tmp.exists() || !Arrays.equals(now, data)) {
                ops.error("[account] store write not verified (temp left " + tmp.exists() + ")");
                return false;
            }
            return true;
        } catch (IOException | RuntimeException e) {
            ops.warn("[account] store write failed: " + e);
            return false;
        } finally {
            if (tmp.exists() && !tmp.delete()) ops.warn("[account] temp store left: " + tmp);
        }
    }

    /**
     * Before this writer creates its temp file: a writer holds the store lock while its temp file exists (save is
     * only called under the lock), so any ".new-<pid>" here was left by a process that died mid-write (an earlier
     * process with this pid included).  Only names with the temp infix: never the store itself, never the lock file.
     */
    private void removeStaleTemps() {
        File[] all = dir.listFiles();
        if (all == null) return;
        String prefix = STORE + TEMP_INFIX;
        for (File t : all) {
            if (t.getName().startsWith(prefix) && !t.delete()) {
                ops.warn("[account] stale temp store not removed: " + t);
            }
        }
    }

    /** The generation in the header (int version, long generation): every write stores the next one. */
    public long storeGeneration() {
        File f = storeFile();
        if (!f.exists()) return -1;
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

    /** A granted lock: its handle and the in-process entry (released once). */
    private static final class Token {
        final String key;
        final LockHandle handle;
        boolean released;

        Token(String key, LockHandle handle) {
            this.key = key;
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
        }
        Token granted = null;
        LockHandle handle = null;
        try {
            handle = io.open(lockFile);
            Exception lastError = null;
            while (true) {
                try {
                    if (handle.tryLock()) {
                        granted = new Token(key, handle);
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
        synchronized (HELD_IN_PROCESS) {
            HELD_IN_PROCESS.remove(t.key);
        }
    }
}
