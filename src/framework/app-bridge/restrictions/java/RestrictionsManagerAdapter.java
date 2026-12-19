package adapter.restrictions;

import android.app.ActivityThread;
import android.content.IRestrictionsManager;
import android.content.Intent;
import android.os.Bundle;
import android.os.PersistableBundle;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.List;

/** AOSP RestrictionsManagerService answers for an app on a device without Android admins. */
public final class RestrictionsManagerAdapter extends IRestrictionsManager.Stub
        implements IRestrictionsManager {
    private static final String TAG = "OH_RestrictionsAdapter";
    private static final String NO_PROVIDER =
            "Cannot request permission without a restrictions provider registered";

    private static final class Instance {
        static final RestrictionsManagerAdapter SERVICE = new RestrictionsManagerAdapter();
    }

    public static RestrictionsManagerAdapter getInstance() {
        return Instance.SERVICE;
    }

    private RestrictionsManagerAdapter() {
        AdapterLog.partial(TAG, "No Android restrictions provider or OH management policy bridge");
    }

    private static void enforceOwnApp(int userId, String packageName) {
        if (UserHandle.myUserId() != userId || packageName == null
                || !packageName.equals(ActivityThread.currentPackageName())) {
            throw new SecurityException("Only system may: get application restrictions for other user/app "
                    + packageName);
        }
    }

    private static final AdapterLog.RoutedKey ROUTED_RESTRICTIONS =
            AdapterLog.routedKey("restrictions", "getApplicationRestrictions", "DEFAULT");
    private static final AdapterLog.RoutedKey ROUTED_RESTRICTIONS_PER_ADMIN =
            AdapterLog.routedKey("restrictions", "getApplicationRestrictionsPerAdminForUser", "DEFAULT");

    @Override
    public Bundle getApplicationRestrictions(String packageName) {
        enforceOwnApp(UserHandle.myUserId(), packageName);
        Bundle restrictions = new Bundle();
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_RESTRICTIONS);
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "bundle", restrictions.size())
                    .token(AdapterLog.RoutedField.OWNER, "BOUND_PACKAGE").emit();
        }
        return restrictions;
    }

    @Override
    public List<Bundle> getApplicationRestrictionsPerAdminForUser(int userId, String packageName) {
        enforceOwnApp(userId, packageName);
        List<Bundle> perAdmin = new ArrayList<>();
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_RESTRICTIONS_PER_ADMIN);
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "list", perAdmin.size())
                    .token(AdapterLog.RoutedField.OWNER, "BOUND_PACKAGE").emit();
        }
        return perAdmin;
    }

    @Override
    public boolean hasRestrictionsProvider() {
        return false;
    }

    @Override
    public void requestPermission(String packageName, String requestType, String requestId,
            PersistableBundle requestData) {
        throw new IllegalStateException(NO_PROVIDER);
    }

    @Override
    public void notifyPermissionResponse(String packageName, PersistableBundle response) {
        throw new SecurityException("No restrictions provider registered for user");
    }

    @Override
    public Intent createLocalApprovalIntent() {
        throw new IllegalStateException(NO_PROVIDER);
    }
}
