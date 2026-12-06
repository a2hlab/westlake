package adapter.devicepolicy;

import adapter.core.AdapterLog;
import android.app.supervision.ISupervisionListener;
import android.app.supervision.ISupervisionManager;
import android.app.supervision.Policy;
import android.app.supervision.SupervisionRecoveryInfo;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.content.pm.UserInfo;
import android.os.Binder;
import android.os.Process;
import android.os.UserHandle;

import java.util.Collections;
import java.util.List;

/**
 * The process-local compatibility service has no supervision backend. It reports an
 * unconfigured state for sign-in queries and rejects privileged operations.
 */
public final class SupervisionManagerAdapter extends ISupervisionManager.Stub {
    private static final String TAG = "OH_Supervision";
    private static final SupervisionManagerAdapter INSTANCE = new SupervisionManagerAdapter();

    private SupervisionManagerAdapter() {}

    public static SupervisionManagerAdapter getInstance() { return INSTANCE; }

    private static void requireSameUser(int userId) {
        if (UserHandle.getUserId(Binder.getCallingUid()) != userId) {
            throw new SecurityException("Cross-user supervision access unsupported");
        }
    }

    private static void requireSystemCaller() {
        if (Binder.getCallingUid() != Process.SYSTEM_UID) {
            throw new SecurityException("Supervision operation requires the system UID");
        }
    }

    @Override public Intent createConfirmSupervisionCredentialsIntent(int userId) {
        throw new SecurityException("Privileged supervision query unsupported");
    }

    @Override public boolean isSupervisionEnabledForUser(int userId) {
        // GMS sign-in needs this same-user read without QUERY_USERS or MANAGE_USERS.
        // The process-local adapter has no supervision state to disclose.
        requireSameUser(userId);
        return false;
    }

    @Override public void setSupervisionEnabledForUser(int userId, boolean enabled) {
        throw new SecurityException("Supervision change unsupported");
    }

    @Override public String getActiveSupervisionAppPackage(int userId) {
        requireSameUser(userId);
        return null;
    }

    @Override public boolean shouldAllowBypassingSupervisionRoleQualification() {
        throw new SecurityException("Privileged supervision query unsupported");
    }

    @Override public void setSupervisionRecoveryInfo(SupervisionRecoveryInfo recoveryInfo) {
        throw new SecurityException("Supervision recovery write unsupported");
    }

    @Override public SupervisionRecoveryInfo getSupervisionRecoveryInfo() {
        throw new SecurityException("Privileged supervision query unsupported");
    }

    @Override public boolean hasSupervisionCredentials() {
        throw new SecurityException("Privileged supervision query unsupported");
    }

    @Override public void registerSupervisionListener(int userId, ISupervisionListener listener) {
        requireSameUser(userId);
        AdapterLog.partial(TAG, "registerSupervisionListener unsupported");
    }

    @Override public void unregisterSupervisionListener(ISupervisionListener listener) {
        AdapterLog.partial(TAG, "unregisterSupervisionListener unsupported");
    }

    @Override public List<Policy> getPolicies(int userId) {
        throw new SecurityException("Privileged supervision query unsupported");
    }

    @Override public void setPolicy(int userId, Policy policy) {
        throw new SecurityException("Supervision change unsupported");
    }

    @Override public boolean canLaunchPinRecovery(int userId) {
        requireSystemCaller();
        requireSameUser(userId);
        return false;
    }

    @Override public List<ResolveInfo> querySupervisionApprovalActivities(int userId) {
        requireSystemCaller();
        requireSameUser(userId);
        return Collections.emptyList();
    }

    @Override public boolean hasValidRecoveryMethod(int userId) {
        requireSystemCaller();
        requireSameUser(userId);
        return false;
    }

    @Override public List<UserInfo> getUsersThatRequirePlatformCredential() {
        throw new SecurityException("Privileged supervision query unsupported");
    }

    @Override public void setShouldAllowBypassingSupervisionRoleQualification(boolean allowBypassing) {
        throw new SecurityException("Supervision change unsupported");
    }
}
