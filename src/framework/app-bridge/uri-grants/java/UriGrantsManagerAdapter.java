package adapter.urigrants;

import android.app.ActivityThread;
import android.app.IUriGrantsManager;
import android.content.Intent;
import android.content.pm.ParceledListSlice;
import android.net.Uri;
import android.os.Binder;
import android.os.IBinder;
import android.os.Process;
import android.os.UserHandle;

import com.android.internal.util.Preconditions;

import adapter.core.AdapterLog;
import adapter.packagemanager.PackageManagerAdapter;

import java.util.ArrayList;
import java.util.Objects;

/**
 * UriGrantsManagerService for an ordinary app on a product without an Android URI grant store.
 * OH picker grants are not bridged into Android grants, so the app holds no persistable grant.
 */
public final class UriGrantsManagerAdapter extends IUriGrantsManager.Stub
        implements IUriGrantsManager {
    private static final String TAG = "OH_UriGrants";
    private static final UriGrantsManagerAdapter INSTANCE = new UriGrantsManagerAdapter();

    private UriGrantsManagerAdapter() {}

    public static UriGrantsManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void enforceNotIsolatedCaller(String caller) {
        if (UserHandle.isIsolated(Binder.getCallingUid())) {
            throw new SecurityException("Isolated process not allowed to call " + caller);
        }
    }

    // ownerBranch stands in for PackageManagerInternal.isSameApp, which compares the full uid for
    // the calling user; on this single-user product the package UID lookup in the caller's user
    // gives the same answer.  It returns the branch that passed (or null) for gate evidence.
    private static String ownerBranch(String packageName, int uid) {
        if (uid == Process.myUid() && packageName.equals(ActivityThread.currentPackageName())) {
            return "BOUND_PACKAGE";
        }
        return PackageManagerAdapter.getInstance().getPackageUid(
                packageName, 0, UserHandle.getUserId(uid)) == uid ? "PM_LOOKUP" : null;
    }

    // One case per query variant, so an OUTGOING_ALL sample cannot stand in for INCOMING_PERSISTED.
    private static final AdapterLog.RoutedKey ROUTED_URI_INCOMING_PERSISTED =
            AdapterLog.routedKey("uri_grants", "getUriPermissions", "INCOMING_PERSISTED");
    private static final AdapterLog.RoutedKey ROUTED_URI_INCOMING_ALL =
            AdapterLog.routedKey("uri_grants", "getUriPermissions", "INCOMING_ALL");
    private static final AdapterLog.RoutedKey ROUTED_URI_OUTGOING_PERSISTED =
            AdapterLog.routedKey("uri_grants", "getUriPermissions", "OUTGOING_PERSISTED");
    private static final AdapterLog.RoutedKey ROUTED_URI_OUTGOING_ALL =
            AdapterLog.routedKey("uri_grants", "getUriPermissions", "OUTGOING_ALL");

    private static void checkModeFlags(int modeFlags) {
        Preconditions.checkFlagsArgument(modeFlags,
                Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
    }

    private static SecurityException unsupported(String operation) {
        AdapterLog.deferred(TAG, operation + " requires an Android URI grant backend");
        return new SecurityException(operation + ": no Android URI grant authority");
    }

    @Override
    public ParceledListSlice getUriPermissions(String packageName, boolean incoming,
            boolean persistedOnly) {
        // AOSP UriGrantsManagerService.java:331-343.
        enforceNotIsolatedCaller("getUriPermissions");
        Objects.requireNonNull(packageName, "packageName");
        int callingUid = Binder.getCallingUid();
        String owner = ownerBranch(packageName, callingUid);
        if (owner == null) {
            throw new SecurityException(
                    "Package " + packageName + " does not belong to calling UID " + callingUid);
        }
        // No Android grant exists in either direction; AOSP returns a fresh mutable list.
        ParceledListSlice<?> grants = new ParceledListSlice<>(new ArrayList<>());
        AdapterLog.Routed ev = AdapterLog.routedFirst(incoming
                ? (persistedOnly ? ROUTED_URI_INCOMING_PERSISTED : ROUTED_URI_INCOMING_ALL)
                : (persistedOnly ? ROUTED_URI_OUTGOING_PERSISTED : ROUTED_URI_OUTGOING_ALL));
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "list", grants.getList().size())
                    .token(AdapterLog.RoutedField.OWNER, owner).emit();
        }
        return grants;
    }

    @Override
    public void takePersistableUriPermission(Uri uri, int modeFlags, String toPackage,
            int userId) {
        // AOSP UriGrantsManagerService.java:410-441.
        if (toPackage != null) {
            throw unsupported("takePersistableUriPermission");
        }
        enforceNotIsolatedCaller("takePersistableUriPermission");
        int uid = Binder.getCallingUid();
        checkModeFlags(modeFlags);
        throw new SecurityException("No persistable permission grants found for UID "
                + uid + " and Uri " + uri.toSafeString());
    }

    @Override
    public void releasePersistableUriPermission(Uri uri, int modeFlags, String toPackage,
            int userId) {
        // AOSP UriGrantsManagerService.java:474-500.
        if (toPackage != null) {
            throw unsupported("releasePersistableUriPermission");
        }
        enforceNotIsolatedCaller("releasePersistableUriPermission");
        int uid = Binder.getCallingUid();
        checkModeFlags(modeFlags);
        throw new SecurityException("No permission grants found for UID " + uid
                + " and Uri " + uri.toSafeString());
    }

    @Override
    public int checkGrantUriPermission_ignoreNonSystem(int sourceUid, String targetPkg,
            Uri uri, int modeFlags, int userId) {
        // AOSP UriGrantsManagerService.java:1644-1648.
        int uid = Binder.getCallingUid();
        if (uid != Process.SYSTEM_UID && uid != Process.ROOT_UID) {
            return Process.INVALID_UID;
        }
        throw unsupported("checkGrantUriPermission_ignoreNonSystem");
    }

    @Override
    public void grantUriPermissionFromOwner(IBinder owner, int fromUid, String targetPkg,
            Uri uri, int mode, int sourceUserId, int targetUserId) {
        throw unsupported("grantUriPermissionFromOwner");
    }

    @Override
    public ParceledListSlice getGrantedUriPermissions(String packageName, int userId) {
        throw unsupported("getGrantedUriPermissions");
    }

    @Override
    public void clearGrantedUriPermissions(String packageName, int userId) {
        throw unsupported("clearGrantedUriPermissions");
    }
}
