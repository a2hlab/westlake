package adapter.gms;

import android.app.ActivityThread;
import android.os.Binder;
import android.os.Process;

import adapter.appops.AppOpsManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import java.util.Arrays;

/**
 * Strict fail-closed permission evaluator for adapter.gms.* service stubs.
 *
 * Unlike legacy ActivityManagerAdapter.checkPermission() (which falls back to GRANTED for
 * unmapped permissions, unknown AccessToken results, or AccessToken exceptions), this helper
 * grants ONLY when:
 *   1. The caller is same-process local (callingUid == myUid && callingPid == myPid), AND
 *   2. Either PackageManagerAdapter.grantsNormalPermission(permission, uid) proves it is an
 *      AOSP framework-res PROTECTION_NORMAL permission declared in the caller's manifest
 *      (with no OH counterpart), OR
 *   3. PermissionMapper.mapToOHAll(permission) maps exclusively to non-pseudo OH permissions
 *      and AppOpsManagerAdapter.verifyOhPermission(uid, pkg, ohPerm) returns exact 0 (GRANTED)
 *      for every mapped OH permission.
 *
 * Any pseudo/unmapped non-normal permission, non-zero verifyOhPermission result (denied or
 * unknown token), null/empty mapping, or runtime/linkage exception fails closed (DENIED).
 */
final class GmsStubPermissions {

    private GmsStubPermissions() {}

    static boolean hasPermission(String permission) {
        if (permission == null || permission.isEmpty()) {
            return false;
        }
        int uid = Binder.getCallingUid();
        if (uid != Process.myUid() || Binder.getCallingPid() != Process.myPid()) {
            return false;
        }
        try {
            if (PackageManagerAdapter.grantsNormalPermission(permission, uid)) {
                return true;
            }
        } catch (RuntimeException | LinkageError ignored) {
            return false;
        }
        String[] ohPerms;
        try {
            ohPerms = PermissionMapper.mapToOHAll(permission);
        } catch (RuntimeException | LinkageError ignored) {
            return false;
        }
        if (ohPerms == null || ohPerms.length == 0) {
            return false;
        }
        String pkg = resolvePackageName(uid);
        try {
            for (String ohPerm : ohPerms) {
                if (PermissionMapper.isPseudo(ohPerm)) {
                    return false;
                }
                if (AppOpsManagerAdapter.verifyOhPermission(uid, pkg, ohPerm) != 0) {
                    return false;
                }
            }
            return true;
        } catch (RuntimeException | LinkageError ignored) {
            return false;
        }
    }

    static boolean hasAnyPermission(String... permissions) {
        if (permissions == null) {
            return false;
        }
        for (String permission : permissions) {
            if (hasPermission(permission)) {
                return true;
            }
        }
        return false;
    }

    static void enforcePermission(String op, String permission) {
        if (!hasPermission(permission)) {
            throw new SecurityException(op + " requires " + permission);
        }
    }

    static void enforceAnyPermission(String op, String... permissions) {
        if (!hasAnyPermission(permissions)) {
            throw new SecurityException(op + " requires one of " + Arrays.toString(permissions));
        }
    }

    private static String resolvePackageName(int uid) {
        try {
            String[] pkgs = ActivityThread.getPackageManager().getPackagesForUid(uid);
            if (pkgs != null && pkgs.length > 0 && pkgs[0] != null && !pkgs[0].isEmpty()) {
                return pkgs[0];
            }
        } catch (Throwable ignored) {
            // Fall back to currentPackageName below.
        }
        return ActivityThread.currentPackageName();
    }
}
