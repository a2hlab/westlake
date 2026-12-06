package android.os;
public final class Process {
    public static volatile int uid, pid;
    public static int myUid() { return uid; }
    public static int myPid() { return pid; }
}
