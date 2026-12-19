package android.os;
public final class ParcelFileDescriptor implements AutoCloseable {
    public static ParcelFileDescriptor adoptFd(int fd) { throw new AssertionError("unexpected FD"); }
    public static ParcelFileDescriptor fromFd(int fd) { throw new AssertionError("unexpected FD"); }
    public int getFd() { throw new AssertionError("unexpected FD"); }
    public java.io.FileDescriptor getFileDescriptor() { throw new AssertionError("unexpected FD"); }
    public void close() throws java.io.IOException {}
}
