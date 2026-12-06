package adapter.crossprofile;

import android.app.ActivityThread;
import android.app.IApplicationThread;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ICrossProfileApps;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.activity.ActivityTaskManagerAdapter;
import adapter.core.AdapterLog;
import adapter.packagemanager.PackageManagerAdapter;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/** CrossProfileApps for an ordinary Android app on a product with a single profile. */
public final class CrossProfileAppsAdapter extends ICrossProfileApps.Stub
        implements ICrossProfileApps {
    private static final String TAG = "OH_CrossProfileApps";
    private static final long MATCH_FLAGS = PackageManager.MATCH_DIRECT_BOOT_AWARE
            | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;

    private static final class Instance {
        static final CrossProfileAppsAdapter SERVICE = new CrossProfileAppsAdapter();
    }

    public static CrossProfileAppsAdapter getInstance() {
        return Instance.SERVICE;
    }

    private CrossProfileAppsAdapter() {
        AdapterLog.partial(TAG, "Android managed profiles and administrative app-op changes unavailable");
    }

    private static final AdapterLog.RoutedKey ROUTED_TARGET_PROFILES =
            AdapterLog.routedKey("crossprofileapps", "getTargetUserProfiles", "DEFAULT");

    private static void enforceCallingPackage(String callingPackage) {
        // The adapter lives in the app process. Check its bound package rather than the
        // Binder thread identity or the adapter AppOps checkPackage placeholder.
        if (!callingPackage.equals(ActivityThread.currentPackageName())) {
            throw new SecurityException("Package " + callingPackage + " does not belong to the caller");
        }
    }

    private static SecurityException unrelatedUser(String callingPackage, int userId) {
        return new SecurityException(callingPackage + " cannot access unrelated user " + userId);
    }

    @Override
    public List<UserHandle> getTargetUserProfiles(String callingPackage) {
        enforceCallingPackage(callingPackage);
        List<UserHandle> profiles = new ArrayList<>();
        // Gate evidence after the bound-package check above passed.
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_TARGET_PROFILES);
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "list", profiles.size())
                    .token(AdapterLog.RoutedField.OWNER, "BOUND_PACKAGE").emit();
        }
        return profiles;
    }

    @Override
    public boolean canInteractAcrossProfiles(String callingPackage) {
        enforceCallingPackage(callingPackage);
        return false;
    }

    @Override
    public boolean canRequestInteractAcrossProfiles(String callingPackage) {
        enforceCallingPackage(callingPackage);
        return false;
    }

    @Override
    public void startActivityAsUser(IApplicationThread caller, String callingPackage,
            String callingFeatureId, ComponentName component, int userId, boolean launchMainActivity,
            IBinder task, Bundle options) {
        Objects.requireNonNull(callingPackage);
        Objects.requireNonNull(component);
        enforceCallingPackage(callingPackage);
        // The component overload always requires a target from getTargetUserProfiles.
        throw unrelatedUser(callingPackage, userId);
    }

    @Override
    public void startActivityAsUserByIntent(IApplicationThread caller, String callingPackage,
            String callingFeatureId, Intent intent, int userId, IBinder callingActivity,
            Bundle options) throws RemoteException {
        Objects.requireNonNull(callingPackage);
        Intent launchIntent = new Intent(Objects.requireNonNull(intent));
        ComponentName component = Objects.requireNonNull(launchIntent.getComponent(),
                "The intent must have a Component set");
        enforceCallingPackage(callingPackage);
        if (UserHandle.myUserId() != userId) {
            throw unrelatedUser(callingPackage, userId);
        }
        launchIntent.setPackage(callingPackage);
        if (!callingPackage.equals(component.getPackageName())) {
            throw new SecurityException(callingPackage + " attempts to start an activity in other package - "
                    + component.getPackageName());
        }
        // Intent.resolveTypeIfNeeded returns the explicit type for our own component.
        String resolvedType = launchIntent.getType();
        if (PackageManagerAdapter.getInstance().queryIntentActivities(launchIntent, resolvedType,
                MATCH_FLAGS, userId).getList().isEmpty()) {
            throw new SecurityException("Activity cannot handle intent");
        }
        ActivityTaskManagerAdapter.getInstance().startActivityAsUser(caller, callingPackage,
                callingFeatureId, launchIntent, resolvedType, callingActivity, null, -1, 0, null,
                options, userId);
    }

    @Override
    public boolean canConfigureInteractAcrossProfiles(int userId, String packageName) {
        return false;
    }

    @Override
    public boolean canUserAttemptToConfigureInteractAcrossProfiles(int userId, String packageName) {
        return false;
    }

    private static SecurityException appOpMutationDenied() {
        return new SecurityException("INTERACT_ACROSS_USERS or INTERACT_ACROSS_USERS_FULL is required to set"
                + " the app-op for interacting across profiles.");
    }

    @Override
    public void setInteractAcrossProfilesAppOp(int userId, String packageName, int newMode) {
        throw appOpMutationDenied();
    }

    @Override
    public void resetInteractAcrossProfilesAppOps(int userId, List<String> packageNames) {
        // An empty reset succeeds in AOSP without entering the per-package permission check.
        if (!packageNames.isEmpty()) {
            throw appOpMutationDenied();
        }
    }

    @Override
    public void clearInteractAcrossProfilesAppOps(int userId) {
        // At least the calling app is installed, so AOSP reaches its permission check.
        throw appOpMutationDenied();
    }
}
