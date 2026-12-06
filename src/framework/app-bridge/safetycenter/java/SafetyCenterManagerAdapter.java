package adapter.safetycenter;

import android.safetycenter.IOnSafetyCenterDataChangedListener;
import android.safetycenter.ISafetyCenterManager;
import android.safetycenter.SafetyCenterData;
import android.safetycenter.SafetyCenterStatus;
import android.safetycenter.SafetyEvent;
import android.safetycenter.SafetySourceData;
import android.safetycenter.SafetySourceErrorDetails;
import android.safetycenter.config.SafetyCenterConfig;

import adapter.core.AdapterLog;

import java.util.Collections;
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

    @Override
    public boolean isSafetyCenterEnabled() {
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_ENABLED);
        if (ev != null) ev.bool(AdapterLog.RoutedField.RESULT, false).emit();
        return false;
    }

    @Override
    public void setSafetySourceData(String safetySourceId, SafetySourceData safetySourceData,
            SafetyEvent safetyEvent, String packageName, int userId) {
        // No-op while Safety Center is disabled, matching AOSP SafetyCenterService.
    }

    @Override
    public SafetySourceData getSafetySourceData(String safetySourceId, String packageName,
            int userId) {
        return null;
    }

    @Override
    public void reportSafetySourceError(String safetySourceId,
            SafetySourceErrorDetails safetySourceErrorDetails, String packageName, int userId) {
        // No-op while Safety Center is disabled.
    }

    @Override
    public void refreshSafetySources(int refreshReason, int userId) {
        // No-op while Safety Center is disabled.
    }

    @Override
    public void refreshSpecificSafetySources(int refreshReason, int userId,
            List<String> safetySourceIds) {
        // No-op while Safety Center is disabled.
    }

    @Override
    public SafetyCenterConfig getSafetyCenterConfig() {
        return null;
    }

    @Override
    public SafetyCenterData getSafetyCenterData(String packageName, int userId) {
        SafetyCenterStatus status = new SafetyCenterStatus.Builder("", "").build();
        return new SafetyCenterData(
                status,
                Collections.emptyList(),
                Collections.emptyList(),
                Collections.emptyList());
    }

    @Override
    public void addOnSafetyCenterDataChangedListener(
            IOnSafetyCenterDataChangedListener listener, String packageName, int userId) {
        // No-op while Safety Center is disabled.
    }

    @Override
    public void removeOnSafetyCenterDataChangedListener(
            IOnSafetyCenterDataChangedListener listener, int userId) {
        // No-op while Safety Center is disabled.
    }

    @Override
    public void dismissSafetyCenterIssue(String safetyCenterIssueId, int userId) {
        // No-op while Safety Center is disabled.
    }

    @Override
    public void executeSafetyCenterIssueAction(String safetyCenterIssueId,
            String safetyCenterIssueActionId, int userId) {
        // No-op while Safety Center is disabled.
    }

    @Override
    public void executeSafetyCenterIssueActionWithTaskId(String safetyCenterIssueId,
            String safetyCenterIssueActionId, int userId, int taskId) {
        // No-op while Safety Center is disabled.
    }

    @Override
    public void setSafetyCenterConfigForTests(SafetyCenterConfig safetyCenterConfig) {
        throw new SecurityException("Caller does not have " + MANAGE_SAFETY_CENTER);
    }

    @Override
    public void clearSafetyCenterConfigForTests() {
        throw new SecurityException("Caller does not have " + MANAGE_SAFETY_CENTER);
    }

    @Override
    public void clearAllSafetySourceDataForTests() {
        throw new SecurityException("Caller does not have " + MANAGE_SAFETY_CENTER);
    }
}
