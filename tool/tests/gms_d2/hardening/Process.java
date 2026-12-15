package android.os;
public final class Process {
    public static final int SYSTEM_UID = 1000;
    public static final int ROOT_UID = 0;
    public static final int INVALID_PID = -1;
    public static int fixtureUid = 20010002;
    public static int fixturePid = 3501;
    public static int myUid() { return fixtureUid; }
    public static int myPid() { return fixturePid; }
}
