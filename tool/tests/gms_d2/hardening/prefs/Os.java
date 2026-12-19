package android.system;

import java.io.FileDescriptor;
import java.lang.reflect.Field;

public final class Os {
    static { System.loadLibrary("prefs_syscalls"); }

    private static final Field FD = fdField();

    private static Field fdField() {
        try {
            Field descriptor = FileDescriptor.class.getDeclaredField("fd");
            descriptor.setAccessible(true);
            return descriptor;
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
    }

    private static int number(FileDescriptor fd) {
        try {
            return FD.getInt(fd);
        } catch (IllegalAccessException e) {
            throw new AssertionError(e);
        }
    }

    private static native long[] nStat(String path, boolean follow) throws ErrnoException;
    private static native long[] nFstat(int fd) throws ErrnoException;
    private static native int nOpen(String path, int flags, int mode) throws ErrnoException;
    private static native void nRename(String from, String to) throws ErrnoException;
    private static native void nUnlink(String path) throws ErrnoException;
    private static native void nFsync(int fd) throws ErrnoException;
    private static native void nFchmod(int fd, int mode) throws ErrnoException;
    private static native void nClose(int fd) throws ErrnoException;

    private static StructStat stat(long[] data) {
        return new StructStat(data[2], data[4] * 1000000000L + data[5],
                data[6] * 1000000000L + data[7], data[0], data[1], (int) data[3], data[8]);
    }
    public static StructStat stat(String path) throws ErrnoException { return stat(nStat(path, true)); }
    public static StructStat lstat(String path) throws ErrnoException { return stat(nStat(path, false)); }
    public static StructStat fstat(FileDescriptor fd) throws ErrnoException { return stat(nFstat(number(fd))); }

    public static FileDescriptor open(String path, int flags, int mode) throws ErrnoException {
        var fd = new FileDescriptor();
        try {
            FD.setInt(fd, nOpen(path, flags, mode));
            return fd;
        } catch (IllegalAccessException e) {
            throw new AssertionError(e);
        }
    }

    public static void rename(String from, String to) throws ErrnoException { nRename(from, to); }
    public static void unlink(String path) throws ErrnoException { nUnlink(path); }
    public static void fsync(FileDescriptor fd) throws ErrnoException { nFsync(number(fd)); }
    public static void fchmod(FileDescriptor fd, int mode) throws ErrnoException { nFchmod(number(fd), mode); }

    public static void close(FileDescriptor fd) throws ErrnoException {
        if (!fd.valid()) return; // OpenJDK's fd-taking streams own the descriptor.
        nClose(number(fd));
        try {
            FD.setInt(fd, -1);
        } catch (IllegalAccessException e) {
            throw new AssertionError(e);
        }
    }
}
