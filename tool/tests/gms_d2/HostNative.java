package adapter.activity;

final class HostNative {
    static {
        System.load(System.getProperty("d2.toy.native"));
    }

    static native int uid();
    static native boolean rejectsNonUnixPeer();
    static native int malformedFrameFdDelta();
    static native int openFile(String path);
    static native int readByte(int fd);
    static native boolean closeOnExec(int fd);
}
