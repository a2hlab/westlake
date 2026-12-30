/*
 * AutofillLogic.java
 *
 * Pure testable logic for AOSP 17 IAutoFillManager ("autofill") on a device
 * with no Android AutofillService configured.
 *
 * Semantics:
 *  - Cross-user queries/sessions fail closed with SecurityException.
 *  - addClient returns 0 flags (FLAG_ADD_CLIENT_ENABLED unset), telling
 *    AutofillManager that autofill is disabled without stalling SyncResultReceiver.
 *  - isServiceSupported / isServiceEnabled / isFieldClassificationEnabled -> false (0).
 *  - startSession / restoreSession -> NO_SESSION (Integer.MIN_VALUE / 0).
 *  - Privileged mutators (setUserData, setAugmentedAutofillWhitelist,
 *    disableOwnedAutofillServices) fail closed via systemOnly or no-op honestly
 *    per AOSP contract for an app that is not the active autofill service.
 */
package adapter.autofill;

import java.util.Objects;

public final class AutofillLogic {

    /** android.view.autofill.AutofillManager.NO_SESSION (Integer.MIN_VALUE). */
    public static final int NO_SESSION = Integer.MIN_VALUE;

    /** Result code 0: disabled / false / no flags. */
    public static final int RESULT_DISABLED = 0;

    public interface Host {
        int myUserId();
        SecurityException systemOnly(String method);
    }

    private final Host mHost;

    public AutofillLogic(Host host) {
        mHost = Objects.requireNonNull(host, "host");
    }

    public void enforceOwnUser(int userId, String method) {
        int own = mHost.myUserId();
        if (userId != own && userId != 0) {
            throw new SecurityException(method + ": cross-user access denied (userId="
                    + userId + ", own=" + own + ")");
        }
    }

    public int addClientFlags(int userId) {
        enforceOwnUser(userId, "addClient");
        return RESULT_DISABLED;
    }

    public void removeClient(int userId) {
        enforceOwnUser(userId, "removeClient");
    }

    public int isServiceSupportedResult(int userId) {
        enforceOwnUser(userId, "isServiceSupported");
        return RESULT_DISABLED;
    }

    public int isServiceEnabledResult(int userId, String packageName) {
        enforceOwnUser(userId, "isServiceEnabled");
        if (packageName == null || packageName.isEmpty()) {
            throw new IllegalArgumentException("isServiceEnabled: packageName must not be empty");
        }
        return RESULT_DISABLED;
    }

    public int startSessionResult(int userId) {
        enforceOwnUser(userId, "startSession");
        return NO_SESSION;
    }

    public int restoreSessionResult() {
        return RESULT_DISABLED;
    }

    public void enforceSessionUser(int userId, String method) {
        enforceOwnUser(userId, method);
    }

    public void rejectPrivilegedMutator(String method) {
        throw mHost.systemOnly(method);
    }
}
