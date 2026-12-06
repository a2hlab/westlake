/*
 * NormalPermissionPolicy.java
 *
 * AOSP grants a requested normal-protection permission at install
 * (R-ADP-060).  AOSP 17's permission policy evaluates each requested permission:
 * a definition whose base protection is normal gets INSTALL_GRANTED
 * (AppIdPermissionPolicy.kt:1082-1088), whatever its flags (appop, instant, ...):
 * Permission.isNormal is (protectionLevel & PROTECTION_MASK_BASE) == PROTECTION_NORMAL
 * (Permission.java:217-220).  A permission with no definition is never granted
 * (INSTALL_REVOKED, AppIdPermissionPolicy.kt:1073-1081).
 *
 * Here a permission with no OH counterpart was always denied: PermissionMapper
 * synthesizes "ohos.permission.android.<NAME>", which OH does not define.  MTR died
 * on it: Window.setHideOverlayWindows checks HIDE_OVERLAY_WINDOWS, a normal
 * permission it requests (round-3 classification N7).
 *
 * This policy answers GRANTED only when ALL hold; otherwise it makes no decision
 * and the caller keeps today's answer:
 *  - the permission has no OH counterpart (an OH-mapped permission stays OH's call);
 *  - framework-res.apk defines it (an app-defined or other custom permission follows
 *    its own rules and is left unchanged);
 *  - its base protection level is normal;
 *  - a package of the uid requests it in its manifest (<uses-permission>).
 * No Android types (tool/tests/host_normal_permission_test.py).
 */
package adapter.packagemanager;

import java.util.List;
import java.util.Map;

public final class NormalPermissionPolicy {

    public interface Host {
        /** framework-res.apk's permission definitions: name -> protectionLevel (parsed once per process). */
        Map<String, Integer> frameworkPermissionLevels();
        /** The packages of the uid (getPackagesForUid), or null. */
        String[] packagesForUid(int uid);
        /** The package's <uses-permission> names, or null when it is not a parsed Android package. */
        List<String> requestedPermissions(String packageName);
        /** True when PermissionMapper maps the permission to a real OH permission (not the synthesized name). */
        boolean hasOhCounterpart(String permission);
    }

    static final int PROTECTION_MASK_BASE = 0xf;   // PermissionInfo.PROTECTION_MASK_BASE
    static final int PROTECTION_NORMAL = 0;        // PermissionInfo.PROTECTION_NORMAL

    private final Host host;
    private volatile Map<String, Integer> framework;

    public NormalPermissionPolicy(Host host) {
        this.host = host;
    }

    private Map<String, Integer> framework() {
        Map<String, Integer> m = framework;
        if (m == null) {
            m = host.frameworkPermissionLevels();
            framework = m;
        }
        return m;
    }

    /**
     * Put one framework-res definition into the name -> protectionLevel map.  The same name defined twice (AOSP's
     * manifest has flag-split variants, e.g. EXECUTE_APP_FUNCTIONS normal in one, internal|privileged in the other):
     * any non-normal definition wins, so a duplicate can never turn a permission normal.
     */
    public static void mergeDefinition(Map<String, Integer> out, String name, int protectionLevel) {
        Integer prev = out.get(name);
        if (prev == null || (prev & PROTECTION_MASK_BASE) == PROTECTION_NORMAL) out.put(name, protectionLevel);
    }

    /** A framework-defined normal permission with no OH counterpart. */
    boolean isFrameworkNormal(String permission) {
        if (permission == null || host.hasOhCounterpart(permission)) return false;
        Integer level = framework().get(permission);
        return level != null && (level & PROTECTION_MASK_BASE) == PROTECTION_NORMAL;
    }

    private boolean requests(String packageName, String permission) {
        List<String> requested = packageName == null ? null : host.requestedPermissions(packageName);
        return requested != null && requested.contains(permission);
    }

    /** checkPermission(permission, pid, uid): GRANTED here, or no decision. */
    public boolean grants(String permission, int uid) {
        if (!isFrameworkNormal(permission)) return false;
        String[] pkgs = host.packagesForUid(uid);
        if (pkgs == null) return false;
        for (String p : pkgs) {
            if (requests(p, permission)) return true;
        }
        return false;
    }

    /** checkPermission(permission, packageName): GRANTED here, or no decision. */
    public boolean grantsToPackage(String permission, String packageName) {
        return isFrameworkNormal(permission) && requests(packageName, permission);
    }
}
