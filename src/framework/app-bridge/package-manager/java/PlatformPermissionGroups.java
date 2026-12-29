/*
 * PlatformPermissionGroups.java
 *
 * Real PermissionGroupInfo definitions declared by the AOSP 17 platform package
 * "android" (framework-res.apk), parsed once via PlatformPackage.parsed().
 *
 * Mirrors PlatformPackage.permissionInfo(...) without altering PlatformPackage:
 *   - Returns a fresh PermissionGroupInfo copy on each call with packageName = "android".
 *   - Copies real resource IDs, priority, flags, and (only when GET_META_DATA is set)
 *     a defensive Bundle copy of metaData.
 *   - Never fabricates groups absent from framework-res.apk: notably,
 *     android.permission-group.HEALTH (Health Connect mainline module, absent on this
 *     device) and all unknown/null/empty names strictly return null
 *     (NameNotFoundException in ApplicationPackageManager).
 */
package adapter.packagemanager;

import android.content.pm.PackageManager;
import android.content.pm.PermissionGroupInfo;

import com.android.internal.pm.pkg.component.ParsedPermissionGroup;
import com.android.server.pm.pkg.AndroidPackage;

import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

final class PlatformPermissionGroups {

    private static volatile Map<String, ParsedPermissionGroup> sGroups;

    private PlatformPermissionGroups() {}

    static PermissionGroupInfo permissionGroupInfo(String groupName, int flags) {
        if (groupName == null || groupName.isEmpty()) return null;
        Map<String, ParsedPermissionGroup> map = sGroups;
        if (map == null) {
            AndroidPackage p = PlatformPackage.parsed();
            if (p == null) return null;  // transient parse failure: do not cache empty map
            Map<String, ParsedPermissionGroup> built = new HashMap<>();
            List<ParsedPermissionGroup> groups = p.getPermissionGroups();
            if (groups != null) {
                for (ParsedPermissionGroup g : groups) {
                    if (g != null && g.getName() != null) {
                        built.putIfAbsent(g.getName(), g);
                    }
                }
            }
            map = Collections.unmodifiableMap(built);
            sGroups = map;
        }
        ParsedPermissionGroup group = map.get(groupName);
        if (group == null) return null;
        PermissionGroupInfo pgi = new PermissionGroupInfo(
                group.getRequestDetailRes(),
                group.getBackgroundRequestRes(),
                group.getBackgroundRequestDetailRes());
        pgi.name = group.getName();
        pgi.packageName = "android";
        pgi.labelRes = group.getLabelRes();
        pgi.nonLocalizedLabel = group.getNonLocalizedLabel();
        pgi.icon = group.getIcon();
        pgi.banner = group.getBanner();
        pgi.logo = group.getLogo();
        pgi.descriptionRes = group.getDescriptionRes();
        pgi.requestRes = group.getRequestRes();
        pgi.priority = group.getPriority();
        pgi.flags = group.getFlags();
        if ((flags & PackageManager.GET_META_DATA) != 0) {
            android.os.Bundle meta = group.getMetaData();
            pgi.metaData = (meta == null || meta.isEmpty()) ? null : new android.os.Bundle(meta);
        }
        return pgi;
    }
}
