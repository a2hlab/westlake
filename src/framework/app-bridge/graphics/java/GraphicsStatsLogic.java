package adapter.graphics;

/**
 * Pure Java validation and buffer-naming logic for {@link GraphicsStatsAdapter}.
 *
 * <p>Validates that {@code requestBufferForProcess} names the caller's own package
 * and passes a non-null callback; foreign packages fail closed with
 * {@link SecurityException}.
 */
public final class GraphicsStatsLogic {
    /**
     * One memory page (4 KiB): strictly >= AOSP 17 {@code android::uirenderer::ProfileData}
     * (~464-512 bytes) and page-aligned for {@code mmap(..., PROT_READ | PROT_WRITE, MAP_SHARED)}.
     */
    public static final int BUFFER_SIZE_BYTES = 4096;

    private GraphicsStatsLogic() {}

    public static void validateRequest(String packageName, String ownPkg, boolean hasCallback) {
        if (packageName == null || packageName.isEmpty()) {
            throw new SecurityException("GraphicsStats packageName must not be empty");
        }
        if (ownPkg != null && !ownPkg.isEmpty() && !packageName.equals(ownPkg)) {
            throw new SecurityException("GraphicsStats package mismatch: pkg=" + packageName
                    + " ownPkg=" + ownPkg);
        }
        if (!hasCallback) {
            throw new IllegalArgumentException("GraphicsStats callback must not be null");
        }
    }

    /** Matches AOSP {@code GraphicsStatsService} buffer name ({@code "GFXStats-<pid>"}). */
    public static String bufferNameForPid(int pid) {
        return "GFXStats-" + Math.max(0, pid);
    }
}
