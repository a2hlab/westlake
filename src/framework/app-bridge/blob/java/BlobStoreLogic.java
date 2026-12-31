/*
 * BlobStoreLogic.java
 *
 * Pure, host-testable logic for Context.BLOB_STORE_SERVICE ("blob_store").
 */
package adapter.blob;

public final class BlobStoreLogic {
    private BlobStoreLogic() {}

    public static long getRemainingLeaseQuotaBytes() {
        return 0L;
    }

    public static void checkOwnPackage(String requestedPkg, String myPkg) {
        if (requestedPkg == null || requestedPkg.isEmpty()) {
            throw new IllegalArgumentException("packageName must not be empty");
        }
        if (myPkg == null || !myPkg.equals(requestedPkg)) {
            throw new SecurityException("Foreign package blob_store access denied: " + requestedPkg);
        }
    }

    public static void checkNonNull(Object obj, String name) {
        if (obj == null) {
            throw new IllegalArgumentException(name + " must not be null");
        }
    }
}
