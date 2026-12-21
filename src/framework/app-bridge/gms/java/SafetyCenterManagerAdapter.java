package adapter.gms;

import android.os.UserHandle;
import android.safetycenter.IOnSafetyCenterDataChangedListener;
import android.safetycenter.ISafetyCenterManager;
import android.safetycenter.SafetyCenterData;
import android.safetycenter.SafetyEvent;
import android.safetycenter.SafetySourceData;
import android.safetycenter.SafetySourceErrorDetails;
import android.safetycenter.config.SafetyCenterConfig;

import java.util.List;
import java.util.Objects;

/**
 * In-process ISafetyCenterManager.Stub adapter reporting SafetyCenter as disabled.
 * Enforces AOSP-equivalent permissions (READ_SAFETY_CENTER_STATUS / SEND_SAFETY_CENTER_UPDATE /
 * MANAGE_SAFETY_CENTER) fail-closed before returning disabled defaults; mutating, privileged,
 * listener, and test-only operations fail closed with SecurityException.
 */
public final class SafetyCenterManagerAdapter extends ISafetyCenterManager.Stub {

    private static final String READ_SAFETY_CENTER_STATUS =
            "android.permission.READ_SAFETY_CENTER_STATUS";
    private static final String SEND_SAFETY_CENTER_UPDATE =
            "android.permission.SEND_SAFETY_CENTER_UPDATE";
    private static final String MANAGE_SAFETY_CENTER =
            "android.permission.MANAGE_SAFETY_CENTER";

    private static volatile SafetyCenterManagerAdapter sInstance;

    private SafetyCenterManagerAdapter() {}

    public static SafetyCenterManagerAdapter getInstance() {
        SafetyCenterManagerAdapter inst = sInstance;
        if (inst == null) {
            synchronized (SafetyCenterManagerAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new SafetyCenterManagerAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private static SecurityException unsupported(String op) {
        return new SecurityException("SafetyCenter." + op + " unsupported in OH adapter");
    }

    private static void enforceSameUser(int userId) {
        if (userId != UserHandle.getCallingUserId()) {
            throw new SecurityException("SafetyCenter cross-user access denied");
        }
    }

    private static final String GMS_PACKAGE = "com.google.android.gms";

    /**
     * Pinned official GMS declares SEND_SAFETY_CENTER_UPDATE (signature|privileged on AOSP) and
     * queries isSafetyCenterEnabled() during ModuleInitializer. Under opt-in gms_d2=true, allow
     * ONLY same-process local (non-D2-scoped) calls from cryptographically pinned GMS to read the
     * constant disabled state (false). Ordinary apps, spoofed packages, same-UID peers (GSF),
     * remote D2 callers, and all other SafetyCenter operations remain fail-closed.
     */
    private static boolean isPinnedLocalGmsWithD2() {
        if (!adapter.core.GmsD2Feature.enabled()) {
            return false;
        }
        int uid = android.os.Binder.getCallingUid();
        if (uid != android.os.Process.myUid()
                || android.os.Binder.getCallingPid() != android.os.Process.myPid()
                || adapter.activity.D2OperationPermission.hasOperationScope()) {
            return false;
        }
        try {
            if (!GMS_PACKAGE.equals(adapter.core.GmsM403Runtime.principal(true).packageName)) {
                return false;
            }
            return adapter.packagemanager.GmsPackageTrust.signedCore(GMS_PACKAGE, uid, true);
        } catch (RuntimeException | LinkageError ignored) {
            return false;
        }
    }

    @Override
    public boolean isSafetyCenterEnabled() {
        if (!GmsStubPermissions.hasAnyPermission(
                READ_SAFETY_CENTER_STATUS, SEND_SAFETY_CENTER_UPDATE)
                && !isPinnedLocalGmsWithD2()) {
            GmsStubPermissions.enforceAnyPermission("isSafetyCenterEnabled",
                    READ_SAFETY_CENTER_STATUS, SEND_SAFETY_CENTER_UPDATE);
        }
        return false;
    }

    @Override
    public void setSafetySourceData(String sourceId, SafetySourceData safetySourceData,
            SafetyEvent safetyEvent, String packageName, int userId) {
        throw unsupported("setSafetySourceData");
    }

    @Override
    public SafetySourceData getSafetySourceData(String safetySourceId, String packageName,
            int userId) {
        Objects.requireNonNull(safetySourceId);
        Objects.requireNonNull(packageName);
        GmsStubPermissions.enforceAnyPermission("getSafetySourceData",
                SEND_SAFETY_CENTER_UPDATE, MANAGE_SAFETY_CENTER);
        enforceSameUser(userId);
        return null;
    }

    @Override
    public void reportSafetySourceError(String safetySourceId,
            SafetySourceErrorDetails safetySourceErrorDetails, String packageName, int userId) {
        throw unsupported("reportSafetySourceError");
    }

    @Override
    public void refreshSafetySources(int refreshReason, int userId) {
        throw unsupported("refreshSafetySources");
    }

    @Override
    public void refreshSpecificSafetySources(int refreshReason, int userId,
            List<String> safetySourceIds) {
        throw unsupported("refreshSpecificSafetySources");
    }

    @Override
    public SafetyCenterConfig getSafetyCenterConfig() {
        GmsStubPermissions.enforcePermission("getSafetyCenterConfig", MANAGE_SAFETY_CENTER);
        return null;
    }

    @Override
    public SafetyCenterData getSafetyCenterData(String packageName, int userId) {
        Objects.requireNonNull(packageName);
        GmsStubPermissions.enforcePermission("getSafetyCenterData", MANAGE_SAFETY_CENTER);
        enforceSameUser(userId);
        return null;
    }

    @Override
    public void addOnSafetyCenterDataChangedListener(IOnSafetyCenterDataChangedListener listener,
            String packageName, int userId) {
        throw unsupported("addOnSafetyCenterDataChangedListener");
    }

    @Override
    public void removeOnSafetyCenterDataChangedListener(IOnSafetyCenterDataChangedListener listener,
            int userId) {
        throw unsupported("removeOnSafetyCenterDataChangedListener");
    }

    @Override
    public void dismissSafetyCenterIssue(String issueId, int userId) {
        throw unsupported("dismissSafetyCenterIssue");
    }

    @Override
    public void executeSafetyCenterIssueAction(String safetyCenterIssueId,
            String safetyCenterIssueActionId, int userId) {
        throw unsupported("executeSafetyCenterIssueAction");
    }

    @Override
    public void executeSafetyCenterIssueActionWithTaskId(String safetyCenterIssueId,
            String safetyCenterIssueActionId, int taskId, int userId) {
        throw unsupported("executeSafetyCenterIssueActionWithTaskId");
    }

    @Override
    public void clearAllSafetySourceDataForTests() {
        throw unsupported("clearAllSafetySourceDataForTests");
    }

    @Override
    public void setSafetyCenterConfigForTests(SafetyCenterConfig safetyCenterConfig) {
        throw unsupported("setSafetyCenterConfigForTests");
    }

    @Override
    public void clearSafetyCenterConfigForTests() {
        throw unsupported("clearSafetyCenterConfigForTests");
    }
}
