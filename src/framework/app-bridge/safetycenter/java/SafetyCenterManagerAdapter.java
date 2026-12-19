package adapter.safetycenter;

import static android.Manifest.permission.INTERACT_ACROSS_USERS_FULL;
import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.os.Binder;
import android.os.Process;
import android.os.UserHandle;
import android.safetycenter.IOnSafetyCenterDataChangedListener;
import android.safetycenter.ISafetyCenterManager;
import android.safetycenter.SafetyCenterData;
import android.safetycenter.SafetyCenterStatus;
import android.safetycenter.SafetyEvent;
import android.safetycenter.SafetySourceData;
import android.safetycenter.SafetySourceErrorDetails;
import android.safetycenter.config.SafetyCenterConfig;

import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import java.util.List;

/**
 * SafetyCenterService adapter for OpenHarmony (RC-71).
 *
 * OpenHarmony has no Android Safety Center backend. On AOSP 13+ (API 33+),
 * {@code Context.getSystemService(SafetyCenterManager.class)} always returns a
 * non-null manager whose {@link #isSafetyCenterEnabled()} reports {@code false}
 * when Safety Center is disabled. Leaving {@code "safety_center"} unrouted made
 * {@code getSystemService(SafetyCenterManager.class)} return {@code null}, which
 * caused callers that check {@code getSystemService(SafetyCenterManager.class)!!
 * .isSafetyCenterEnabled()} (including Official GMS
 * {@code credential.manager.operations.ModuleInitializer}) to crash with an NPE.
 */
public final class SafetyCenterManagerAdapter extends ISafetyCenterManager.Stub
        implements ISafetyCenterManager {
    private static final String TAG = "OH_SafetyCenter";
    private static final String READ_SAFETY_CENTER_STATUS =
            "android.permission.READ_SAFETY_CENTER_STATUS";
    private static final String SEND_SAFETY_CENTER_UPDATE =
            "android.permission.SEND_SAFETY_CENTER_UPDATE";
    private static final String MANAGE_SAFETY_CENTER = "android.permission.MANAGE_SAFETY_CENTER";

    private static final SafetyCenterManagerAdapter INSTANCE = new SafetyCenterManagerAdapter();

    private static final AdapterLog.RoutedKey ROUTED_ENABLED =
            AdapterLog.routedKey("safety_center", "isSafetyCenterEnabled", "DISABLED");

    private SafetyCenterManagerAdapter() {
        AdapterLog.partial(TAG, "No Android Safety Center backend on OpenHarmony; reporting disabled");
    }

    public static SafetyCenterManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static boolean hasPermission(int uid, String permission) {
        if (uid == Process.ROOT_UID || uid == Process.SYSTEM_UID) return true;
        // The OH token verifier can fall back to the local token for foreign callers.
        // An unmapped/pseudo permission is not proof of an Android privileged grant.
        if (uid != Process.myUid()) return false;
        String[] mapped = PermissionMapper.mapToOHAll(permission);
        if (mapped.length == 0) return false;
        for (String ohPermission : mapped) {
            if (PermissionMapper.isPseudo(ohPermission)
                    || AppOpsManagerAdapter.verifyOhPermission(uid, null, ohPermission)
                            != PERMISSION_GRANTED) {
                return false;
            }
        }
        return true;
    }

    private static void enforcePermission(String operation, String... permissions) {
        int uid = Binder.getCallingUid();
        for (String permission : permissions) {
            if (hasPermission(uid, permission)) return;
        }
        throw new SecurityException(operation + " requires a Safety Center permission");
    }

    private static void enforceUser(String operation, int userId) {
        if (userId < 0) throw new IllegalArgumentException("Invalid user " + userId);
        if (userId != UserHandle.getCallingUserId()) {
            enforcePermission(operation, INTERACT_ACROSS_USERS_FULL);
        }
    }

    private static void enforcePackage(String packageName, int userId) {
        if (packageName == null || packageName.isEmpty()) {
            throw new IllegalArgumentException("packageName may not be empty");
        }
        int uid = Binder.getCallingUid();
        int actualUid = PackageManagerAdapter.getInstance().getPackageUid(packageName, 0, userId);
        if (actualUid < 0 || UserHandle.getUserId(actualUid) != userId
                || (uid != Process.ROOT_UID && uid != Process.SYSTEM_UID
                && !UserHandle.isSameApp(uid, actualUid))) {
            throw new SecurityException("Package does not belong to the Safety Center caller");
        }
    }

    @Override
    public boolean isSafetyCenterEnabled() {
        enforcePermission("isSafetyCenterEnabled", READ_SAFETY_CENTER_STATUS, SEND_SAFETY_CENTER_UPDATE);
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_ENABLED);
        if (ev != null) ev.bool(AdapterLog.RoutedField.RESULT, false).emit();
        return false;
    }

    @Override
    public void setSafetySourceData(String safetySourceId, SafetySourceData safetySourceData,
            SafetyEvent safetyEvent, String packageName, int userId) {
        enforcePermission("setSafetySourceData", SEND_SAFETY_CENTER_UPDATE);
        enforceUser("setSafetySourceData", userId);
        enforcePackage(packageName, userId);
        // No-op while Safety Center is disabled, matching AOSP SafetyCenterService.
    }

    @Override
    public SafetySourceData getSafetySourceData(String safetySourceId, String packageName,
            int userId) {
        enforcePermission("getSafetySourceData", SEND_SAFETY_CENTER_UPDATE, MANAGE_SAFETY_CENTER);
        enforceUser("getSafetySourceData", userId);
        enforcePackage(packageName, userId);
        return null;
    }

    @Override
    public void reportSafetySourceError(String safetySourceId,
            SafetySourceErrorDetails safetySourceErrorDetails, String packageName, int userId) {
        enforcePermission("reportSafetySourceError", SEND_SAFETY_CENTER_UPDATE);
        enforceUser("reportSafetySourceError", userId);
        enforcePackage(packageName, userId);
        // No-op while Safety Center is disabled.
    }

    @Override
    public void refreshSafetySources(int refreshReason, int userId) {
        enforcePermission("refreshSafetySources", MANAGE_SAFETY_CENTER);
        if (Binder.getCallingPid() == Process.myPid()) {
            throw new SecurityException("Refresh requires an external Binder caller");
        }
        enforceUser("refreshSafetySources", userId);
        // No-op while Safety Center is disabled.
    }

    @Override
    public void refreshSpecificSafetySources(int refreshReason, int userId,
            List<String> safetySourceIds) {
        enforcePermission("refreshSpecificSafetySources", MANAGE_SAFETY_CENTER);
        if (Binder.getCallingPid() == Process.myPid()) {
            throw new SecurityException("Refresh requires an external Binder caller");
        }
        enforceUser("refreshSpecificSafetySources", userId);
        // No-op while Safety Center is disabled.
    }

    @Override
    public SafetyCenterConfig getSafetyCenterConfig() {
        enforcePermission("getSafetyCenterConfig", MANAGE_SAFETY_CENTER);
        return null;
    }

    @Override
    public SafetyCenterData getSafetyCenterData(String packageName, int userId) {
        enforcePermission("getSafetyCenterData", MANAGE_SAFETY_CENTER);
        enforceUser("getSafetyCenterData", userId);
        enforcePackage(packageName, userId);
        SafetyCenterStatus status = new SafetyCenterStatus.Builder("Safety Center", "Unavailable")
                .setSeverityLevel(SafetyCenterStatus.OVERALL_SEVERITY_LEVEL_UNKNOWN)
                .build();
        return new SafetyCenterData.Builder(status).build();
    }

    @Override
    public void addOnSafetyCenterDataChangedListener(
            IOnSafetyCenterDataChangedListener listener, String packageName, int userId) {
        enforcePermission("addOnSafetyCenterDataChangedListener", MANAGE_SAFETY_CENTER);
        enforceUser("addOnSafetyCenterDataChangedListener", userId);
        enforcePackage(packageName, userId);
        // No-op while Safety Center is disabled.
    }

    @Override
    public void removeOnSafetyCenterDataChangedListener(
            IOnSafetyCenterDataChangedListener listener, int userId) {
        enforcePermission("removeOnSafetyCenterDataChangedListener", MANAGE_SAFETY_CENTER);
        enforceUser("removeOnSafetyCenterDataChangedListener", userId);
        // No-op while Safety Center is disabled.
    }

    @Override
    public void dismissSafetyCenterIssue(String safetyCenterIssueId, int userId) {
        enforcePermission("dismissSafetyCenterIssue", MANAGE_SAFETY_CENTER);
        enforceUser("dismissSafetyCenterIssue", userId);
        // No-op while Safety Center is disabled.
    }

    @Override
    public void executeSafetyCenterIssueAction(String safetyCenterIssueId,
            String safetyCenterIssueActionId, int userId) {
        enforcePermission("executeSafetyCenterIssueAction", MANAGE_SAFETY_CENTER);
        enforceUser("executeSafetyCenterIssueAction", userId);
        // No-op while Safety Center is disabled.
    }

    @Override
    public void executeSafetyCenterIssueActionWithTaskId(String safetyCenterIssueId,
            String safetyCenterIssueActionId, int userId, int taskId) {
        enforcePermission("executeSafetyCenterIssueActionWithTaskId", MANAGE_SAFETY_CENTER);
        enforceUser("executeSafetyCenterIssueActionWithTaskId", userId);
        // No-op while Safety Center is disabled.
    }

    @Override
    public void setSafetyCenterConfigForTests(SafetyCenterConfig safetyCenterConfig) {
        enforcePermission("setSafetyCenterConfigForTests", MANAGE_SAFETY_CENTER);
    }

    @Override
    public void clearSafetyCenterConfigForTests() {
        enforcePermission("clearSafetyCenterConfigForTests", MANAGE_SAFETY_CENTER);
    }

    @Override
    public void clearAllSafetySourceDataForTests() {
        enforcePermission("clearAllSafetySourceDataForTests", MANAGE_SAFETY_CENTER);
    }
}
