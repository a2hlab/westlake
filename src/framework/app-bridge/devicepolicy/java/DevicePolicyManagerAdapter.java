package adapter.devicepolicy;

import static android.Manifest.permission.INTERACT_ACROSS_USERS;
import static android.Manifest.permission.INTERACT_ACROSS_USERS_FULL;
import static android.Manifest.permission.MANAGE_PROFILE_AND_DEVICE_OWNERS;
import static android.Manifest.permission.MANAGE_USERS;
import static android.Manifest.permission.MASTER_CLEAR;
import static android.Manifest.permission.QUERY_ADMIN_POLICY;
import static android.Manifest.permission.REQUEST_PASSWORD_COMPLEXITY;
import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.app.ActivityThread;
import android.app.admin.DevicePolicyManager;
import android.app.admin.IDevicePolicyManager;
import android.app.admin.ManagedSubscriptionsPolicy;
import android.app.admin.ParcelableResource;
import android.content.ComponentName;
import android.content.pm.ApplicationInfo;
import android.content.res.Resources;
import android.os.Binder;
import android.os.Build;
import android.os.Process;
import android.os.UserHandle;
import android.os.storage.StorageManager;

import com.android.internal.infra.AndroidFuture;

import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.core.BootFlags;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Objects;

/** AOSP device-policy reads for the ordinary app on a product without Android admins. */
public final class DevicePolicyManagerAdapter extends DevicePolicyDeniedOperations
        implements IDevicePolicyManager {
    private static final DevicePolicyManagerAdapter INSTANCE = new DevicePolicyManagerAdapter();

    private DevicePolicyManagerAdapter() {}

    public static DevicePolicyManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static boolean hasPermission(String permission) {
        int uid = Binder.getCallingUid();
        int appId = UserHandle.getAppId(uid);
        if (appId == Process.ROOT_UID || appId == Process.SYSTEM_UID) {
            return true;
        }
        // The OH verifier falls back to the app's own token on failed foreign lookups.
        // Use it only for that token's caller. Unknown Android permissions confer no authority.
        if (uid != Process.myUid()) {
            return false;
        }
        String[] mapped = PermissionMapper.mapToOHAll(permission);
        if (mapped.length == 0) {
            return false;
        }
        for (String ohPermission : mapped) {
            if (PermissionMapper.isPseudo(ohPermission)
                    || AppOpsManagerAdapter.verifyOhPermission(uid, null, ohPermission)
                            != PERMISSION_GRANTED) {
                return false;
            }
        }
        return true;
    }

    private static void requireNonnegativeUser(int userId) {
        if (userId < 0) {
            throw new IllegalArgumentException("Invalid userId");
        }
    }

    private static void enforceCrossUser(int userId, boolean allowNonFullPermission) {
        if (userId != UserHandle.getCallingUserId()
                && !hasPermission(INTERACT_ACROSS_USERS_FULL)
                && !(allowNonFullPermission && hasPermission(INTERACT_ACROSS_USERS))) {
            throw new SecurityException("Device policy query for another user");
        }
    }

    private static void enforceOwnerQueryPermission() {
        if (!hasPermission(MANAGE_USERS) && !hasPermission(MANAGE_PROFILE_AND_DEVICE_OWNERS)) {
            throw new SecurityException("MANAGE_USERS or MANAGE_PROFILE_AND_DEVICE_OWNERS required");
        }
    }

    private static boolean isCallingPackage(String callerPackage) {
        if (callerPackage == null || callerPackage.isEmpty()) {
            return false;
        }
        int uid = Binder.getCallingUid();
        String boundPackage = ActivityThread.currentPackageName();
        if (uid == Process.myUid() && boundPackage != null && !boundPackage.isEmpty()) {
            return callerPackage.equals(boundPackage);
        }
        return uid >= 0 && PackageManagerAdapter.getInstance().getPackageUid(
                callerPackage, 0, UserHandle.getUserId(uid)) == uid;
    }

    private static final AdapterLog.RoutedKey ROUTED_ACTIVE_ADMINS =
            AdapterLog.routedKey("device_policy", "getActiveAdmins", "DEFAULT");

    @Override
    public List<ComponentName> getActiveAdmins(int userId) {
        // One evaluation of the gate, logged as evaluated (FLAG = deviceAdminFeatureDisabled()).
        boolean featureDisabled = deviceAdminFeatureDisabled();
        if (featureDisabled) {
            List<ComponentName> admins = Collections.emptyList();
            AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_ACTIVE_ADMINS);
            if (ev != null) {
                ev.size(AdapterLog.RoutedField.RESULT, "list", admins.size())
                        .bool(AdapterLog.RoutedField.FLAG, featureDisabled)
                        .token(AdapterLog.RoutedField.BRANCH, "FEATURE_DISABLED").emit();
            }
            return admins;
        }
        requireNonnegativeUser(userId);
        enforceCrossUser(userId, false);
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_ACTIVE_ADMINS);
        if (ev != null) {
            ev.isNull(AdapterLog.RoutedField.RESULT)
                    .bool(AdapterLog.RoutedField.FLAG, featureDisabled)
                    .token(AdapterLog.RoutedField.BRANCH, "NO_ACTIVE_ADMINS")
                    .num(AdapterLog.RoutedField.USER_ID, userId).emit();
        }
        return null;
    }

    @Override
    public boolean isAdminActive(ComponentName admin, int userId) {
        if (!deviceAdminFeatureDisabled()) {
            requireNonnegativeUser(userId);
            enforceCrossUser(userId, false);
        }
        return false;
    }

    @Override
    public boolean isRemovingAdmin(ComponentName admin, int userId) {
        if (!deviceAdminFeatureDisabled()) {
            requireNonnegativeUser(userId);
            enforceCrossUser(userId, false);
        }
        return false;
    }

    @Override
    public ComponentName getDeviceOwnerComponent(boolean callingUserOnly) {
        if (!deviceAdminFeatureDisabled() && !callingUserOnly
                && !adapter.packagemanager.GmsPackageTrust.ownerQueryCaller()) {
            enforceOwnerQueryPermission();
        }
        return null;
    }

    @Override
    public ComponentName getDeviceOwnerComponentOnUser(int userId) {
        if (!deviceAdminFeatureDisabled() && userId != UserHandle.getCallingUserId() && !adapter.packagemanager.GmsPackageTrust.ownerQueryCaller()) {
            enforceOwnerQueryPermission();
        }
        return null;
    }

    @Override
    public int getDeviceOwnerUserId() {
        // AOSP DevicePolicyManagerService.java:9617; DeviceAdmins has no device owner.
        if (!deviceAdminFeatureDisabled() && !hasPermission(MANAGE_USERS) && !adapter.packagemanager.GmsPackageTrust.ownerQueryCaller()) {
            throw new SecurityException("MANAGE_USERS required");
        }
        return UserHandle.USER_NULL;
    }

    @Override
    public ComponentName getProfileOwnerAsUser(int userId) {
        if (!deviceAdminFeatureDisabled()) {
            requireNonnegativeUser(userId);
            enforceCrossUser(userId, true);
        }
        return null;
    }

    private static boolean isRetailDemoPackage(ComponentName admin) {
        String packageName = admin.getPackageName();
        return BootFlags.removeDeviceAdminFeatureChecks() && !packageName.isEmpty()
                && packageName.equals(retailDemoPackage());
    }

    private static String retailDemoPackage() {
        // AOSP config.xml defaults config_retailDemoPackage to "", which matches no package.
        try {
            return Resources.getSystem().getString(
                    com.android.internal.R.string.config_retailDemoPackage);
        } catch (Resources.NotFoundException e) {
            AdapterLog.partial(TAG, "config_retailDemoPackage missing; using the AOSP empty default");
            return "";
        }
    }

    @Override
    public void setActiveAdmin(ComponentName admin, boolean refreshing, int userId,
            String provisioningContext) {
        // AOSP DevicePolicyManagerService.java:3387.
        if (isRetailDemoPackage(admin)) {
            requireNonnegativeUser(userId);
            throw unsupported("setActiveAdmin");
        }
    }

    @Override
    public boolean setDeviceOwner(ComponentName admin, int userId,
            boolean setProfileOwnerOnCurrentUserIfNecessary) {
        // AOSP DevicePolicyManagerService.java:9300.
        if (isRetailDemoPackage(admin)) {
            throw unsupported("setDeviceOwner");
        }
        return false;
    }

    @Override
    public boolean setProfileOwner(ComponentName admin, int userId) {
        // AOSP DevicePolicyManagerService.java:9801.
        if (isRetailDemoPackage(admin)) {
            throw unsupported("setProfileOwner");
        }
        return false;
    }

    @Override
    public void wipeDataWithReason(String callerPackage, int flags, String reason,
            boolean parent, boolean factoryReset) {
        // AOSP DevicePolicyManagerService.java:7308; no wipe authority is implemented here.
        if (!deviceAdminFeatureDisabled() || hasPermission(MASTER_CLEAR)) {
            throw unsupported("wipeDataWithReason");
        }
    }

    @Override
    public void sendLostModeLocationUpdate(AndroidFuture<Boolean> future) {
        // AOSP DevicePolicyManagerService.java:7775.
        future.complete(false);
    }

    @Override
    public List<String> getMeteredDataDisabledPackages(ComponentName admin) {
        // AOSP DevicePolicyManagerService.java:17752.
        Objects.requireNonNull(admin);
        return new ArrayList<>();
    }

    @Override
    public List<String> setMeteredDataDisabledPackages(ComponentName admin, List<String> packageNames) {
        // AOSP DevicePolicyManagerService.java:17683; the owner check precedes the
        // no-feature exit at :17691, and this product has no device or profile owner.
        Objects.requireNonNull(admin);
        Objects.requireNonNull(packageNames);
        throw unsupported("setMeteredDataDisabledPackages");
    }

    @Override
    public boolean isSafeOperation(int reason) {
        // AOSP DevicePolicyManagerService.java:1789; setNextOperationSafety is denied, so no
        // safety checker is ever installed.
        return true;
    }

    @Override
    public boolean isMeteredDataDisabledPackageForUser(ComponentName admin, String pkg, int userId) {
        // AOSP DevicePolicyManagerService.java:17770.
        Objects.requireNonNull(admin);
        return false;
    }

    @Override
    public long getRequiredStrongAuthTimeout(ComponentName admin, int userId, boolean parent) {
        // AOSP DevicePolicyManagerService.java:5609,5655; the product is not an Android watch.
        return DevicePolicyManager.DEFAULT_STRONG_AUTH_TIMEOUT_MS;
    }

    @Override
    public boolean isUninstallBlocked(String packageName) {
        // AOSP DevicePolicyManagerService.java:13811.
        return PackageManagerAdapter.getInstance().getBlockUninstallForUser(
                packageName, UserHandle.getCallingUserId());
    }

    @Override
    public int getStorageEncryptionStatus(String callerPackage, int userId) {
        requireNonnegativeUser(userId);
        if (!isCallingPackage(callerPackage)) {
            throw new SecurityException("Package does not belong to the caller");
        }
        enforceCrossUser(userId, false);
        if (!StorageManager.isFileEncrypted()) {
            return DevicePolicyManager.ENCRYPTION_STATUS_UNSUPPORTED;
        }
        ApplicationInfo app = PackageManagerAdapter.getInstance()
                .getApplicationInfo(callerPackage, 0, userId);
        if (app == null) {
            throw unsupported("getStorageEncryptionStatus");
        }
        AdapterLog.partial(TAG, "getStorageEncryptionStatus derived from Android crypto properties");
        return app.targetSdkVersion <= Build.VERSION_CODES.M
                ? DevicePolicyManager.ENCRYPTION_STATUS_ACTIVE
                : DevicePolicyManager.ENCRYPTION_STATUS_ACTIVE_PER_USER;
    }

    private static List<String> policyExemptApps() {
        // AOSP DevicePolicyManagerService.java:13037-13055: the union of both arrays, both empty in AOSP.
        List<String> apps = new ArrayList<>();
        addExemptApps(apps, com.android.internal.R.array.policy_exempt_apps, "policy_exempt_apps");
        addExemptApps(apps, com.android.internal.R.array.vendor_policy_exempt_apps, "vendor_policy_exempt_apps");
        return apps;
    }

    private static void addExemptApps(List<String> apps, int id, String name) {
        try {
            Collections.addAll(apps, Resources.getSystem().getStringArray(id));
        } catch (Resources.NotFoundException e) {
            // A missing array contributes nothing; the other array still counts.
            AdapterLog.partial(TAG, name + " missing; using the AOSP empty default");
        }
    }

    @Override
    public boolean isLockTaskPermitted(String pkg) {
        // AOSP DevicePolicyManagerService.java:14370-14387 has no caller check.  A policy-exempt
        // package is permitted; otherwise the LOCK_TASK policy decides, and with no Android admin
        // there is no policy (:14384, null -> false).
        return policyExemptApps().contains(pkg);
    }

    @Override
    public ManagedSubscriptionsPolicy getManagedSubscriptionsPolicy() {
        // AOSP DevicePolicyManagerService.java:23722-23729; there is no organization-owned
        // profile owner.
        return new ManagedSubscriptionsPolicy(
                ManagedSubscriptionsPolicy.TYPE_ALL_PERSONAL_SUBSCRIPTIONS);
    }

    @Override
    public int getPermissionPolicy(ComponentName admin) {
        // AOSP DevicePolicyManagerService.java:16550-16553 and DevicePolicyCacheImpl.java:114-117;
        // setPermissionPolicy is denied, so the cache keeps its default.
        return DevicePolicyManager.PERMISSION_POLICY_PROMPT;
    }

    @Override
    public ParcelableResource getDrawable(String drawableId, String drawableStyle, String drawableSource) {
        // AOSP DevicePolicyManagerService.java:22729-22734 and DeviceManagementResourcesProvider.java:182-195;
        // setDrawables is denied, so no updated drawable exists and the client loads its default.
        return null;
    }

    @Override
    public ParcelableResource getString(String stringId) {
        // AOSP DevicePolicyManagerService.java:22768-22771 and DeviceManagementResourcesProvider.java:261-264;
        // setStrings is denied, so no updated string exists and the client loads its default.
        return null;
    }

    @Override
    public long getMaximumTimeToLock(ComponentName who, int userHandle, boolean parent) {
        // AOSP DevicePolicyManagerService.java:5521-5546.
        if (deviceAdminFeatureDisabled()) {
            return 0;
        }
        requireNonnegativeUser(userHandle);
        enforceCrossUser(userHandle, false);
        if (who != null && !isCallingPackage(who.getPackageName())
                && !hasPermission(QUERY_ADMIN_POLICY)) {
            throw new SecurityException("Not the admin package and no QUERY_ADMIN_POLICY");
        }
        // No active admin sets a timeout: :5538 for an admin, :5544 for the strictest (MAX_VALUE -> 0).
        return 0;
    }

    @Override
    public List<String> getDelegatedScopes(ComponentName who, String delegatePackage) {
        // AOSP DevicePolicyManagerService.java:6749-6771.
        Objects.requireNonNull(delegatePackage, "Delegate package is null");
        if (who != null) {
            // getCallerIdentity(who), :2203-2213: there is no active admin.
            throw new SecurityException("Admin " + who + " does not exist or is not owned by uid "
                    + Binder.getCallingUid());
        }
        if (!isCallingPackage(delegatePackage)) {
            throw new SecurityException("Caller with uid " + Binder.getCallingUid() + " is not "
                    + delegatePackage);
        }
        // setDelegatedScopes is denied, so the delegation map is empty (:6769).
        return Collections.emptyList();
    }

    @Override
    public boolean isProvisioningAllowed(String action, String packageName) {
        // AOSP DevicePolicyManagerService.java:16823-16838.
        Objects.requireNonNull(packageName);
        if (!isCallingPackage(packageName)) {
            throw new IllegalArgumentException(
                    "Caller uid doesn't match the one for the provided package.");
        }
        // The multi-user provisioning branches (:16871-16878) need a headless system user
        // (:17166, :17249).  Without FEATURE_DEVICE_ADMIN every other package stops at
        // STATUS_DEVICE_ADMIN_NOT_SUPPORTED (:16879-16881).  The retail demo package goes on to the
        // owner/profile preconditions (:16883-16887); it gets false too, because setDeviceOwner and
        // setProfileOwner deny it here, so no provisioning can succeed on this product.
        return false;
    }

    @Override
    public int getPasswordComplexity(boolean parent) {
        // AOSP DevicePolicyManagerService.java:4883-4910; there is no device or profile owner.
        // The unlocked-user check (:4891) always passes here: the user is modelled as unlocked
        // (UserManagerAdapter.java:75).
        if (parent) {
            if (UserHandle.getAppId(Binder.getCallingUid()) != Process.SYSTEM_UID) {
                throw new SecurityException(
                        "Only profile owner, device owner and system may call this method on parent.");
            }
        } else if (!hasPermission(REQUEST_PASSWORD_COMPLEXITY)
                && !PackageManagerAdapter.grantsNormalPermission(
                        REQUEST_PASSWORD_COMPLEXITY, Binder.getCallingUid())) {
            // REQUEST_PASSWORD_COMPLEXITY is a normal permission: granted when requested (R-ADP-060).
            throw new SecurityException("Must have " + REQUEST_PASSWORD_COMPLEXITY
                    + " permission, or be a profile owner or device owner.");
        }
        // :4908: no Android password metrics are known here, which AOSP answers with NONE.
        AdapterLog.partial(TAG, "getPasswordComplexity: no Android password metrics; AOSP's NONE");
        return DevicePolicyManager.PASSWORD_COMPLEXITY_NONE;
    }
}
