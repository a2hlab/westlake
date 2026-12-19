package android.os;

public final class Binder {
    public static int callerUid;
    public static int getCallingUid() { return callerUid; }
}
