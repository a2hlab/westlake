/*
 * CredentialLogic.java
 *
 * Pure JVM-testable logic for Context.CREDENTIAL_SERVICE ("credential").
 * Uses official AOSP 17 GetCredentialException / CreateCredentialException error type
 * strings so callers receive immediate non-blocking failure callbacks instead of hanging.
 */
package adapter.credentials;

public final class CredentialLogic {
    public static final String ERR_NO_CREDENTIAL =
            "android.credentials.GetCredentialException.TYPE_NO_CREDENTIAL";
    public static final String ERR_NO_CREATE_OPTIONS =
            "android.credentials.CreateCredentialException.TYPE_NO_CREATE_OPTIONS";
    public static final String ERR_MSG_UNAVAILABLE =
            "No credential providers available";

    private CredentialLogic() {}

    public static boolean isServiceEnabled() {
        return false;
    }

    public static boolean isEnabledCredentialProviderService() {
        return false;
    }

    public static void checkOwnPackage(String requestedPkg, String callingPkg) {
        if (requestedPkg == null || requestedPkg.isEmpty()) {
            return;
        }
        if (callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {
            throw new SecurityException(
                    "Cross-package credential access denied: requested=" + requestedPkg
                            + " calling=" + callingPkg);
        }
    }
}
