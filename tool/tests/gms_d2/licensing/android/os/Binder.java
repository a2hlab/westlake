package android.os;
public class Binder implements IBinder {
    private static final ThreadLocal<Long> identity = ThreadLocal.withInitial(() -> 0L);
    private record LocalCall(Binder binder, LocalCall parent) {}
    private static final ThreadLocal<LocalCall> localCall = new ThreadLocal<>();
    public static Object getD2LocalCall() { return localCall.get(); }
    public static boolean matchesD2LocalCall(Object binder, Object parent) {
        LocalCall call = localCall.get();
        return call != null && call.binder() == binder && call.parent() == parent;
    }
    public static long clearCallingIdentity() {
        long previous = identity.get();
        identity.set(0L);
        return previous;
    }
    public static void restoreCallingIdentity(long token) { identity.set(token); }
    public static int getCallingUid() { return (int) (identity.get() >>> 32); }
    public static int getCallingPid() { return (int) (identity.get() & ((1 << 30) - 1)); }
    public static long clearCallingWorkSource() { return 0; }
    public static void restoreCallingWorkSource(long token) {}
    public static int getThreadStrictModePolicy() { return 0; }
    public static void setThreadStrictModePolicy(int policy) {}
    public static void flushPendingCommands() {}
    public final boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        data.setDataPosition(0);
        LocalCall parent = localCall.get();
        localCall.set(new LocalCall(this, parent));
        try {
            boolean result = onTransact(code, data, reply, flags);
            if (reply != null) reply.setDataPosition(0);
            return result;
        } finally {
            if (parent == null) localCall.remove();
            else localCall.set(parent);
        }
    }
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        return false;
    }
    public String getInterfaceDescriptor() { return null; }
    public boolean pingBinder() { return true; }
    public boolean isBinderAlive() { return true; }
    public void linkToDeath(DeathRecipient recipient, int flags) {}
    public boolean unlinkToDeath(DeathRecipient recipient, int flags) { return false; }
}
