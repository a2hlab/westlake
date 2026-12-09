package android.os;
public final class StrictMode {
    public static final class ThreadPolicy {}
    public static ThreadPolicy getThreadPolicy() { return new ThreadPolicy(); }
    public static void setThreadPolicy(ThreadPolicy policy) {}
}
