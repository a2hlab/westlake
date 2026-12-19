/*
 * AndroidKeyStoreInstaller.java
 *
 * Installs the software AndroidKeyStore (R-ADP-068) in the app process at bind, before any app code runs:
 * AppSchedulerBridge.ensureBindApplicationLocked calls installAtBind(appInfo.dataDir) next to the other per-package
 * state it restores there (AppNightOverride, AppLocaleOverride) -- the place westlake installs its provider
 * (westlake framework/activity/java/AppSchedulerBridge.java, "Android's zygote installs the AndroidKeyStore
 * provider before any app code runs").  The keys live in <dataDir>/no_backup/oh_keystore/ (excluded from backups,
 * as keystore2 keys are never backed up), directory 0700 and files 0600 under the app's own uid.
 *
 * This class is the Android side of KeyStoreFile.Ops (android.system.Os): owner-only create with O_EXCL, chmod,
 * rename(2), directory fsync.  KeyStoreFile / SoftwareKeyStore / SoftwareAndroidKeyStore hold the logic and are
 * host-tested (tool/tests/host_keystore_test.py); this file is audited there by source patterns.
 */
package adapter.keystore;

import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;

import adapter.core.AdapterLog;

import java.io.File;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;

public final class AndroidKeyStoreInstaller {

    private static final String TAG = SoftwareAndroidKeyStore.TAG;
    static final String NO_BACKUP = "no_backup";
    static final String DIR = "oh_keystore";

    private AndroidKeyStoreInstaller() {
    }

    static final KeyStoreFile.Ops OPS = new KeyStoreFile.Ops() {
        @Override
        public void ensureOwnerOnlyDir(File dir) throws IOException {
            try {
                Os.mkdir(dir.getPath(), 0700);
            } catch (ErrnoException e) {
                if (e.errno != OsConstants.EEXIST) throw e.rethrowAsIOException();
                try {
                    Os.chmod(dir.getPath(), 0700);
                } catch (ErrnoException c) {
                    throw c.rethrowAsIOException();
                }
            }
        }

        @Override
        public OutputStream createOwnerOnly(File file) throws IOException {
            try {
                FileDescriptor fd = Os.open(file.getPath(),
                        OsConstants.O_WRONLY | OsConstants.O_CREAT | OsConstants.O_EXCL | OsConstants.O_CLOEXEC, 0600);
                return new FileOutputStream(fd) {
                    @Override
                    public void close() throws IOException {
                        try {
                            super.close();
                        } finally {
                            try {
                                Os.close(fd);
                            } catch (ErrnoException ignored) {
                                // nothing more to do: FileOutputStream(FileDescriptor) does not own the fd on
                                // Android (libcore isFdOwner false), so this Os.close is its only close
                            }
                        }
                    }
                };
            } catch (ErrnoException e) {
                throw e.rethrowAsIOException();
            }
        }

        @Override
        public void chmodOwnerOnly(File file) throws IOException {
            try {
                Os.chmod(file.getPath(), 0600);
            } catch (ErrnoException e) {
                throw e.rethrowAsIOException();
            }
        }

        @Override
        public void rename(File from, File to) throws IOException {
            try {
                Os.rename(from.getPath(), to.getPath());
            } catch (ErrnoException e) {
                throw e.rethrowAsIOException();
            }
        }

        @Override
        public void fsyncDir(File dir) throws IOException {
            FileDescriptor fd = null;
            try {
                fd = Os.open(dir.getPath(), OsConstants.O_RDONLY, 0);
                Os.fsync(fd);
            } catch (ErrnoException e) {
                throw e.rethrowAsIOException();
            } finally {
                if (fd != null) {
                    try {
                        Os.close(fd);
                    } catch (ErrnoException ignored) {
                        // closing a read-only dir fd
                    }
                }
            }
        }

        @Override
        public int pid() {
            return android.os.Process.myPid();
        }

        @Override
        public void warn(String message) {
            AdapterLog.w(TAG, message);
        }

        @Override
        public void error(String message) {
            AdapterLog.e(TAG, message);
        }
    };

    /**
     * Replace AOSP's keystore2 provider pair with the software AndroidKeyStore whose keys live under
     * {@code dataDir}/no_backup/oh_keystore.  Returns a line for the bind log.  Never throws: a process without a
     * data dir (or one whose no_backup cannot be made) gets a memory-only store and a [PARTIAL] line.
     */
    public static String installAtBind(String dataDir) {
        KeyStoreFile file = null;
        String why = null;
        if (dataDir == null || dataDir.isEmpty()) {
            why = "no dataDir";
        } else {
            File noBackup = new File(dataDir, NO_BACKUP);
            try {
                // ContextImpl.getNoBackupFilesDir creates it the same way (ensurePrivateDirExists, 0771).
                if (!noBackup.isDirectory()) Os.mkdir(noBackup.getPath(), 0771);
            } catch (ErrnoException e) {
                if (e.errno != OsConstants.EEXIST) why = "no_backup not created: " + e;
            }
            if (why == null) file = new KeyStoreFile(new File(noBackup, DIR), OPS);
        }
        SoftwareKeyStore store = new SoftwareKeyStore(file, SoftwareAndroidKeyStore.LOG);
        if (file == null) {
            SoftwareAndroidKeyStore.partialOnce("memory", why + ": keys kept in memory only, lost at exit");
        }
        return SoftwareAndroidKeyStore.install(store);
    }
}
