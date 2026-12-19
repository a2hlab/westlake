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

    @Override
    public boolean isSafetyCenterEnabled() {
        GmsStubPermissions.enforceAnyPermission("isSafetyCenterEnabled",
                READ_SAFETY_CENTER_STATUS, SEND_SAFETY_CENTER_UPDATE);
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
