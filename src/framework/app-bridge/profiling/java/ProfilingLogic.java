package adapter.profiling;

/**
 * Pure Java validation & error-status constants for {@link ProfilingServiceAdapter}.
 *
 * <p>Honest no-profiler baseline: own-package/own-UID profiling requests immediately
 * resolve with {@link #ERROR_UNKNOWN} via the registered callback so callers never
 * stall; foreign packages, foreign UIDs, and all privileged system trigger/anomaly
 * APIs fail closed with {@link SecurityException}.
 */
public final class ProfilingLogic {
    /** Matches {@code android.os.ProfilingResult.ERROR_UNKNOWN}. */
    public static final int ERROR_UNKNOWN = 8;

    private ProfilingLogic() {}

    public static void requireOwnPackage(String pkg, String ownPkg) {
        if (pkg == null || pkg.isEmpty()) {
            throw new SecurityException("Profiling package must not be empty");
        }
        if (ownPkg != null && !ownPkg.isEmpty() && !pkg.equals(ownPkg)) {
            throw new SecurityException("Profiling package mismatch: pkg=" + pkg
                    + " ownPkg=" + ownPkg);
        }
    }

    public static void requireOwnUidAndPackage(int uid, int callingUid, String pkg, String ownPkg) {
        if (uid != callingUid) {
            throw new SecurityException("Profiling UID mismatch: uid=" + uid
                    + " callingUid=" + callingUid);
        }
        requireOwnPackage(pkg, ownPkg);
    }
}
