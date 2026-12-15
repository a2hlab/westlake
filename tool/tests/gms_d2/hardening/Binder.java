package android.os;

public class Binder {
    private static final long SELF = (long) Process.myUid() << 32 | Process.myPid();
    private static final ThreadLocal<Long> IDENTITY = ThreadLocal.withInitial(() -> SELF);
    private static final ThreadLocal<RestoreTrace> RESTORE = new ThreadLocal<>();
    private static final ThreadLocal<Boolean> KERNEL_TRANSACTION = new ThreadLocal<>();
    public record RestoreTrace(java.util.List<String> calls, String fail, Runnable checkScope) {}
    public static final class RestoreFailure extends RuntimeException {}

    public static void recordFixtureRestore(RestoreTrace trace) {
        RESTORE.set(trace);
    }

    public static void fixtureRestoreStep(String step) {
        RestoreTrace trace = RESTORE.get();
        if (trace == null) return;
        trace.checkScope().run();
        trace.calls().add(step);
        if (step.equals(trace.fail())) throw new RestoreFailure();
    }
    public static long clearCallingIdentity() {
        long previous = IDENTITY.get();
        IDENTITY.set(SELF);
        return previous;
    }
    public static void restoreCallingIdentity(long identity) {
        fixtureRestoreStep("identity");
        IDENTITY.set(identity);
    }
    public static int getCallingUid() { return (int) (IDENTITY.get() >>> 32); }
    public static int getCallingPid() { return IDENTITY.get().intValue() & 0x3fffffff; }
    public static boolean isDirectlyHandlingTransaction() { return KERNEL_TRANSACTION.get() != null; }
    public static void fixtureSetKernelTransaction(boolean active) {
        if (active) KERNEL_TRANSACTION.set(Boolean.TRUE);
        else KERNEL_TRANSACTION.remove();
    }
    // PRODUCTION_LOCAL_BINDER
    public static long clearCallingWorkSource() { return 0; }
    public static void restoreCallingWorkSource(long source) { fixtureRestoreStep("work-source"); }
    public static int getThreadStrictModePolicy() { return 0; }
    public static void setThreadStrictModePolicy(int policy) { fixtureRestoreStep("native-policy"); }
}
