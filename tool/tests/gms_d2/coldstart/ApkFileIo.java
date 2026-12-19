package adapter.packagemanager;

import java.io.FileDescriptor;
import java.io.FileInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.Map;

final class ErrnoException extends Exception {
    ErrnoException(Exception cause) { super(cause); }
}

final class OsConstants {
    static final int O_RDONLY = 0, O_NOFOLLOW = 1, O_NONBLOCK = 2, O_CLOEXEC = 4;
    static boolean S_ISREG(int mode) { return (mode & 0170000) == 0100000; }
    static boolean S_ISDIR(int mode) { return (mode & 0170000) == 0040000; }
}

final class StructStat {
    static final class Time {
        final long tv_sec, tv_nsec;
        Time(long sec, long nanos) { tv_sec = sec; tv_nsec = nanos; }
    }
    final long st_dev = 1, st_ino, st_size;
    final int st_uid, st_gid, st_mode;
    final Time st_ctim, st_mtim;

    StructStat(BasicFileAttributes attrs, boolean writable) {
        st_ino = attrs.fileKey().hashCode();
        st_size = attrs.isDirectory() ? 1 : attrs.size();
        st_uid = 0;
        st_gid = 0;
        st_mode = (attrs.isDirectory() ? 0040000 : attrs.isRegularFile() ? 0100000 : 0120000)
                | (writable ? 0777 : 0755);
        var instant = attrs.lastModifiedTime().toInstant();
        st_ctim = st_mtim = new Time(instant.getEpochSecond(), instant.getNano());
    }

    StructStat(int uid, int gid, int mode) {
        st_uid = uid;
        st_gid = gid;
        st_mode = mode;
        st_ino = st_size = 1;
        st_ctim = st_mtim = new Time(1, 0);
    }
}

final class Os {
    static Path untrusted;
    static boolean badFstat;
    private final static Map<FileDescriptor, FileInputStream> streams = new HashMap<>();
    private final static Map<FileDescriptor, Path> paths = new IdentityHashMap<>();
    private final static Map<FileDescriptor, StructStat> statAtOpen = new IdentityHashMap<>();

    static StructStat lstat(String path) throws ErrnoException {
        Path file = Path.of(path);
        try {
            return new StructStat(Files.readAttributes(file, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS),
                    file.equals(untrusted));
        } catch (IOException e) {
            throw new ErrnoException(e);
        }
    }

    static FileDescriptor open(String path, int flags, int mode) throws ErrnoException {
        if (flags != (OsConstants.O_RDONLY | OsConstants.O_NOFOLLOW | OsConstants.O_NONBLOCK
                | OsConstants.O_CLOEXEC) || mode != 0) throw new AssertionError("unsafe APK open");
        StructStat stat = lstat(path);
        try {
            FileInputStream stream = new FileInputStream(path);
            FileDescriptor fd = stream.getFD();
            paths.put(fd, Path.of(path));
            streams.put(fd, stream);
            statAtOpen.put(fd, stat);
            return fd;
        } catch (IOException e) {
            throw new ErrnoException(e);
        }
    }

    static StructStat fstat(FileDescriptor fd) throws ErrnoException {
        Path path = paths.get(fd);
        return badFstat ? lstat(path.resolveSibling("other").toString()) : statAtOpen.get(fd);
    }

    static ParcelFileDescriptor dup(FileDescriptor fd) throws IOException {
        try {
            return new ParcelFileDescriptor(open(paths.get(fd).toString(), 7, 0));
        } catch (ErrnoException e) {
            throw new IOException(e);
        }
    }

    static void close(FileDescriptor fd) throws ErrnoException {
        try {
            paths.remove(fd);
            statAtOpen.remove(fd);
            streams.remove(fd).close();
        } catch (IOException e) {
            throw new ErrnoException(e);
        }
    }

    static int count() { return streams.size(); }
}

record ParcelFileDescriptor(FileDescriptor getFileDescriptor) implements AutoCloseable {
    static ParcelFileDescriptor dup(FileDescriptor fd) throws IOException { return Os.dup(fd); }
    int getFd() { return 42; }
    public void close() throws IOException {
        try {
            Os.close(getFileDescriptor);
        } catch (ErrnoException e) {
            throw new IOException(e);
        }
    }
}
