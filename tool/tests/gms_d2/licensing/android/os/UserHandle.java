package android.os;
public final class UserHandle {
    public static final int USER_SYSTEM = 0;
    public static int getUserId(int uid) { return uid / 200000; }
}
