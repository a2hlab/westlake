package adapter.role;

import static android.Manifest.permission.INTERACT_ACROSS_USERS_FULL;
import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.app.ActivityThread;
import android.app.role.IOnRoleHoldersChangedListener;
import android.app.role.IRoleManager;
import android.os.Binder;
import android.os.Process;
import android.os.RemoteCallback;
import android.os.UserHandle;

import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import java.util.List;
import java.util.Objects;

/** RoleService reads for ordinary apps on the product without Android role provisioning. */
public final class RoleManagerAdapter extends IRoleManager.Stub implements IRoleManager {
    private static final String TAG = "OH_RoleManager";
    // Stock PermissionController roles.xml: static and system-only.
    private static final String SYSTEM_GALLERY = "android.app.role.SYSTEM_GALLERY";
    private static final RoleManagerAdapter INSTANCE = new RoleManagerAdapter();

    private RoleManagerAdapter() {}

    public static RoleManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void checkRoleName(String roleName) {
        if (roleName == null || roleName.isEmpty()) {
            throw new IllegalArgumentException("roleName cannot be null or empty");
        }
    }

    private static void enforceCallingUser(int userId, String operation) {
        if (userId < 0) {
            throw new IllegalArgumentException("Invalid user " + userId);
        }
        enforceCrossUserPermission(userId, operation);
    }

    private static void enforceCrossUserPermission(int userId, String operation) {
        if (userId != UserHandle.getCallingUserId() && !hasFullCrossUserPermission()) {
            String message = operation + " for another user requires " + INTERACT_ACROSS_USERS_FULL;
            AdapterLog.deferred(TAG, message);
            throw new SecurityException(message);
        }
    }

    private static boolean hasFullCrossUserPermission() {
        int uid = Binder.getCallingUid();
        if (uid == Process.ROOT_UID || uid == Process.SYSTEM_UID) {
            return true;
        }
        // The native OH verifier can fall back to the self token for foreign callers.
        if (uid != Process.myUid()) {
            return false;
        }
        String[] mapped = PermissionMapper.mapToOHAll(INTERACT_ACROSS_USERS_FULL);
        if (mapped.length == 0) {
            return false;
        }
        for (String permission : mapped) {
            if (PermissionMapper.isPseudo(permission)
                    || AppOpsManagerAdapter.verifyOhPermission(uid, null, permission)
                            != PERMISSION_GRANTED) {
                return false;
            }
        }
        return true;
    }

    private static final AdapterLog.RoutedKey ROUTED_HELD_GALLERY =
            AdapterLog.routedKey("role", "isRoleHeldAsUser", "SYSTEM_GALLERY");
    private static final AdapterLog.RoutedKey ROUTED_HELD_OTHER =
            AdapterLog.routedKey("role", "isRoleHeldAsUser", "OTHER");
    private static final AdapterLog.RoutedKey ROUTED_AVAILABLE_GALLERY =
            AdapterLog.routedKey("role", "isRoleAvailableAsUser", "SYSTEM_GALLERY");
    private static final AdapterLog.RoutedKey ROUTED_AVAILABLE_OTHER =
            AdapterLog.routedKey("role", "isRoleAvailableAsUser", "OTHER");

    /** Returns which ownership branch passed (BOUND_PACKAGE or PM_LOOKUP), for gate evidence. */
    private static String enforceCallingPackage(String packageName) {
        Objects.requireNonNull(packageName);
        int uid = Binder.getCallingUid();
        if (!packageName.isEmpty() && uid >= 0) {
            if (uid == Process.myUid() && packageName.equals(ActivityThread.currentPackageName())) {
                return "BOUND_PACKAGE";
            }
            if (PackageManagerAdapter.getInstance().getPackageUid(
                    packageName, 0, UserHandle.getUserId(uid)) == uid) {
                return "PM_LOOKUP";
            }
        }
        throw new SecurityException("Role query package does not belong to caller");
    }

    /** Logs a modeled role answer under a finite case: SYSTEM_GALLERY or OTHER. */
    private static void routedRole(AdapterLog.RoutedKey gallery, AdapterLog.RoutedKey other,
            String roleName, boolean result, String branch, String owner) {
        AdapterLog.Routed ev = AdapterLog.routedFirst(SYSTEM_GALLERY.equals(roleName) ? gallery : other);
        if (ev == null) return;
        ev.bool(AdapterLog.RoutedField.RESULT, result).token(AdapterLog.RoutedField.BRANCH, branch);
        if (owner != null) ev.token(AdapterLog.RoutedField.OWNER, owner);
        ev.emit();
    }

    @Override
    public boolean isRoleAvailableAsUser(String roleName, int userId) {
        enforceCallingUser(userId, "isRoleAvailableAsUser");
        if (userId != UserHandle.myUserId()) {
            routedRole(ROUTED_AVAILABLE_GALLERY, ROUTED_AVAILABLE_OTHER, roleName, false,
                    "ABSENT_USER", null);
            return false;
        }
        checkRoleName(roleName);
        if (SYSTEM_GALLERY.equals(roleName)) {
            routedRole(ROUTED_AVAILABLE_GALLERY, ROUTED_AVAILABLE_OTHER, roleName, true,
                    "PRODUCT_USER", null);
            return true;
        }
        AdapterLog.partial(TAG, "Only SYSTEM_GALLERY availability is modeled");
        routedRole(ROUTED_AVAILABLE_GALLERY, ROUTED_AVAILABLE_OTHER, roleName, false,
                "PRODUCT_USER", null);
        return false;
    }

    @Override
    public boolean isRoleHeldAsUser(String roleName, String packageName, int userId) {
        String owner = enforceCallingPackage(packageName);
        enforceCallingUser(userId, "isRoleHeldAsUser");
        if (userId != UserHandle.myUserId()) {
            routedRole(ROUTED_HELD_GALLERY, ROUTED_HELD_OTHER, roleName, false, "ABSENT_USER", owner);
            return false;
        }
        checkRoleName(roleName);
        if (!SYSTEM_GALLERY.equals(roleName)) {
            AdapterLog.partial(TAG, "No Android role state or OH default app mapping for this query");
        }
        // The product does not install or provision an Android system gallery role holder.
        routedRole(ROUTED_HELD_GALLERY, ROUTED_HELD_OTHER, roleName, false, "PRODUCT_USER", owner);
        return false;
    }

    @Override
    public String getBrowserRoleHolder(int userId) {
        // RoleService checks the cross-user permission directly for this legacy method.
        enforceCrossUserPermission(userId, "getBrowserRoleHolder");
        if (userId != UserHandle.myUserId()) {
            return null;
        }
        AdapterLog.partial(TAG, "No Android browser role state or OH default browser mapping");
        return null;
    }

    @Override
    public String getSmsRoleHolder(int userId) {
        enforceCallingUser(userId, "getSmsRoleHolder");
        if (userId != UserHandle.myUserId()) {
            return null;
        }
        AdapterLog.partial(TAG, "No Android SMS role state or OH default SMS app mapping");
        return null;
    }

    private static SecurityException unsupported(String operation) {
        AdapterLog.deferred(TAG, operation + " requires an Android role backend");
        return new SecurityException(operation + ": Android role management is unavailable");
    }

    @Override
    public List<String> getRoleHoldersAsUser(String roleName, int userId) {
        throw unsupported("getRoleHoldersAsUser");
    }

    @Override
    public void addRoleHolderAsUser(String roleName, String packageName, int flags, int userId,
            RemoteCallback callback) {
        throw unsupported("addRoleHolderAsUser");
    }

    @Override
    public void removeRoleHolderAsUser(String roleName, String packageName, int flags, int userId,
            RemoteCallback callback) {
        throw unsupported("removeRoleHolderAsUser");
    }

    @Override
    public void clearRoleHoldersAsUser(String roleName, int flags, int userId,
            RemoteCallback callback) {
        throw unsupported("clearRoleHoldersAsUser");
    }

    @Override
    public String getDefaultApplicationAsUser(String roleName, int userId) {
        throw unsupported("getDefaultApplicationAsUser");
    }

    @Override
    public void setDefaultApplicationAsUser(String roleName, String packageName, int flags,
            int userId, RemoteCallback callback) {
        throw unsupported("setDefaultApplicationAsUser");
    }

    @Override
    public int getActiveUserForRoleAsUser(String roleName, int userId) {
        throw unsupported("getActiveUserForRoleAsUser");
    }

    @Override
    public void setActiveUserForRoleAsUser(String roleName, int activeUserId, int flags, int userId) {
        throw unsupported("setActiveUserForRoleAsUser");
    }

    @Override
    public void addOnRoleHoldersChangedListenerAsUser(IOnRoleHoldersChangedListener listener,
            int userId) {
        throw unsupported("addOnRoleHoldersChangedListenerAsUser");
    }

    @Override
    public void removeOnRoleHoldersChangedListenerAsUser(IOnRoleHoldersChangedListener listener,
            int userId) {
        throw unsupported("removeOnRoleHoldersChangedListenerAsUser");
    }

    @Override
    public boolean isBypassingRoleQualification() {
        throw unsupported("isBypassingRoleQualification");
    }

    @Override
    public void setBypassingRoleQualification(boolean bypassRoleQualification) {
        throw unsupported("setBypassingRoleQualification");
    }

    @Override
    public boolean isRoleFallbackEnabledAsUser(String roleName, int userId) {
        throw unsupported("isRoleFallbackEnabledAsUser");
    }

    @Override
    public void setRoleFallbackEnabledAsUser(String roleName, boolean fallbackEnabled, int userId) {
        throw unsupported("setRoleFallbackEnabledAsUser");
    }

    @Override
    public void setRoleNamesFromControllerAsUser(List<String> roleNames, int userId) {
        throw unsupported("setRoleNamesFromControllerAsUser");
    }

    @Override
    public boolean addRoleHolderFromControllerAsUser(String roleName, String packageName,
            int userId) {
        throw unsupported("addRoleHolderFromControllerAsUser");
    }

    @Override
    public boolean removeRoleHolderFromControllerAsUser(String roleName, String packageName,
            int userId) {
        throw unsupported("removeRoleHolderFromControllerAsUser");
    }

    @Override
    public List<String> getHeldRolesFromControllerAsUser(String packageName, int userId) {
        throw unsupported("getHeldRolesFromControllerAsUser");
    }

    @Override
    public boolean setBrowserRoleHolder(String packageName, int userId) {
        throw unsupported("setBrowserRoleHolder");
    }

    @Override
    public String getEmergencyRoleHolder(int userId) {
        throw unsupported("getEmergencyRoleHolder");
    }

    @Override
    public boolean isRoleVisibleAsUser(String roleName, int userId) {
        throw unsupported("isRoleVisibleAsUser");
    }

    @Override
    public boolean isApplicationVisibleForRoleAsUser(String roleName, String packageName,
            int userId) {
        throw unsupported("isApplicationVisibleForRoleAsUser");
    }

    @Override
    public List<String> getDefaultHoldersForTestAsUser(String roleName, int userId) {
        throw unsupported("getDefaultHoldersForTestAsUser");
    }

    @Override
    public void setDefaultHoldersForTestAsUser(String roleName, List<String> packageNames,
            int userId) {
        throw unsupported("setDefaultHoldersForTestAsUser");
    }

    @Override
    public boolean isRoleVisibleForTestAsUser(String roleName, int userId) {
        throw unsupported("isRoleVisibleForTestAsUser");
    }

    @Override
    public void setRoleVisibleForTestAsUser(String roleName, boolean visible, int userId) {
        throw unsupported("setRoleVisibleForTestAsUser");
    }
}
