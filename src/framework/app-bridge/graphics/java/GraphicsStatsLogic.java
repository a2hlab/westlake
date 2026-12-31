package adapter.graphics;

/**
 * Pure Java validation logic for {@link GraphicsStatsAdapter}.
 *
 * <p>Validates that {@code requestBufferForProcess} names the caller's own package
 * and passes a non-null callback; foreign packages fail closed with
 * {@link SecurityException}.
 */
public final class GraphicsStatsLogic {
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
}
