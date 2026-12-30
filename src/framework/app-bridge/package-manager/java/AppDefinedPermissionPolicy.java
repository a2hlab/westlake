/*
 * AppDefinedPermissionPolicy.java
 *
 * r5t: Evaluates app-defined install-time normal and signature permissions for
 * PackageManagerAdapter.checkPermission() when NormalPermissionPolicy (framework-res
 * only) makes no decision and PermissionMapper has no real OH counterpart.
 *
 * Without this policy, every app-defined permission (such as GMS's
 * com.google.android.c2dm.permission.SEND [signature|privileged, self-requested],
 * com.google.android.providers.gsf.permission.READ_GSERVICES [normal],
 * com.google.android.c2dm.permission.RECEIVE [normal],
 * com.google.android.gms.permission.AD_ID [normal], and AndroidX's per-app
 * <pkg>.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION [signature]) fell through to
 * OH AccessTokenKit with the synthesized name "ohos.permission.android.<NAME>",
 * which OH does not define and always denies.
 *
 * Security invariants (zero P27 weakening):
 *  - Never decides a permission with an OH counterpart (stays OH's call).
 *  - Never decides a framework permission (defined in framework-res.apk, or
 *    in the android.permission.* / com.android.permission.* namespaces).
 *  - Fails closed if framework-res.apk definitions are empty/unavailable.
 *  - Target package MUST request the permission in its <uses-permission> list.
 *  - Google-prefixed permissions (c2dm / gsf / gsettings / gms.permission) accept
 *    definitions ONLY from com.google.android.gms and com.google.android.gsf so
 *    an untrusted app can never spoof or downgrade Google permissions.
 *  - Duplicate definitions merge strictly: dangerous/internal > signature > normal.
 *  - PROTECTION_NORMAL (base 0): granted when requested and no definer is stricter.
 *  - PROTECTION_SIGNATURE (base 2) / PROTECTION_SIGNATURE_OR_SYSTEM (base 3,
 *    legacy alias normalized by PermissionInfo.fixProtectionLevel): granted ONLY
 *    when the target matches the definer's signing certificate (or is the definer).
 *  - PROTECTION_DANGEROUS (1), PROTECTION_INTERNAL (4), undefined, or mismatched
 *    signature: always DENIED (false).
 *
 * Pure Java with zero Android types (host-tested in
 * tool/tests/host_r5t_mesa_cache_guard_app_perms_insets_test.py).
 */
package adapter.packagemanager;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class AppDefinedPermissionPolicy {

    public interface Host {
        /** framework-res.apk permission definitions: name -> protectionLevel. */
        Map<String, Integer> frameworkPermissionLevels();
        /** True when PermissionMapper maps permission to a real OH permission (non-pseudo). */
        boolean hasOhCounterpart(String permission);
        /** Target package's <uses-permission> list, or null when unavailable. */
        List<String> requestedPermissions(String packageName);
        /** Definer package's <permission> definitions (name -> protectionLevel), or null. */
        Map<String, Integer> definedPermissionLevels(String packageName);
        /** True when packageA and packageB share verified signing certificates (SIGNATURE_MATCH). */
        boolean signaturesMatch(String packageA, String packageB);
        /** Same-UID sibling packages for packageName, or null. */
        String[] siblingPackages(String packageName);
    }

    static final int PROTECTION_MASK_BASE = 0xf;             // PermissionInfo.PROTECTION_MASK_BASE
    static final int PROTECTION_NORMAL = 0;                  // PermissionInfo.PROTECTION_NORMAL
    static final int PROTECTION_SIGNATURE = 2;               // PermissionInfo.PROTECTION_SIGNATURE
    static final int PROTECTION_SIGNATURE_OR_SYSTEM = 3;     // legacy PermissionInfo.PROTECTION_SIGNATURE_OR_SYSTEM

    private static final String[] GOOGLE_AUTHORITATIVE_PREFIXES = {
        "com.google.android.c2dm.permission.",
        "com.google.android.providers.gsf.permission.",
        "com.google.android.providers.settings.permission.",
        "com.google.android.gms.permission.",
    };

    private static final String[] GOOGLE_AUTHORITATIVE_DEFINERS = {
        "com.google.android.gms",
        "com.google.android.gsf",
    };

    private final Host host;
    private volatile Map<String, Integer> framework;

    public AppDefinedPermissionPolicy(Host host) {
        this.host = host;
    }

    private Map<String, Integer> framework() {
        Map<String, Integer> m = framework;
        if (m == null) {
            m = host.frameworkPermissionLevels();
            if (m != null && !m.isEmpty()) {
                framework = m;
            }
        }
        return m;
    }

    private static int strictnessRank(int baseLevel) {
        if (baseLevel == PROTECTION_NORMAL) return 0;
        if (baseLevel == PROTECTION_SIGNATURE || baseLevel == PROTECTION_SIGNATURE_OR_SYSTEM) return 1;
        return 2; // dangerous / internal / unknown -> strictest (always denied)
    }

    /**
     * Merge one <permission> definition into a name -> protectionLevel map.
     * Stricter base protection levels always win regardless of declaration order:
     * dangerous/internal (rank 2) > signature/signatureOrSystem (rank 1) > normal (rank 0).
     */
    public static void mergeDefinition(Map<String, Integer> out, String name, int protectionLevel) {
        if (out == null || name == null || name.isEmpty()) return;
        Integer prev = out.get(name);
        if (prev == null) {
            out.put(name, protectionLevel);
            return;
        }
        int prevRank = strictnessRank(prev & PROTECTION_MASK_BASE);
        int nextRank = strictnessRank(protectionLevel & PROTECTION_MASK_BASE);
        if (nextRank > prevRank) {
            out.put(name, protectionLevel);
        }
    }

    static boolean isReservedFrameworkNamespace(String permission) {
        return permission.startsWith("android.permission.")
                || permission.startsWith("com.android.permission.");
    }

    static boolean isGoogleAuthoritativePermission(String permission) {
        for (String prefix : GOOGLE_AUTHORITATIVE_PREFIXES) {
            if (permission.startsWith(prefix)) return true;
        }
        return false;
    }

    private boolean requests(String packageName, String permission) {
        List<String> requested = host.requestedPermissions(packageName);
        return requested != null && requested.contains(permission);
    }

    /**
     * Returns true ONLY when the permission is a non-framework, non-OH-mapped
     * app-defined install-time permission (normal, or signature with verified
     * certificate match) that targetPackage requests in its manifest.
     */
    public boolean grantsToPackage(String permission, String targetPackage) {
        if (permission == null || permission.isEmpty()
                || targetPackage == null || targetPackage.isEmpty()) {
            return false;
        }
        if (host.hasOhCounterpart(permission) || isReservedFrameworkNamespace(permission)) {
            return false;
        }
        Map<String, Integer> fw = framework();
        if (fw == null || fw.isEmpty() || fw.containsKey(permission)) {
            return false;
        }
        if (!requests(targetPackage, permission)) {
            return false;
        }

        boolean googleScoped = isGoogleAuthoritativePermission(permission);
        Set<String> definers = new LinkedHashSet<>();
        if (googleScoped) {
            for (String g : GOOGLE_AUTHORITATIVE_DEFINERS) {
                definers.add(g);
            }
        } else {
            definers.add(targetPackage);
            String[] siblings = host.siblingPackages(targetPackage);
            if (siblings != null) {
                for (String s : siblings) {
                    if (s != null && !s.isEmpty()) definers.add(s);
                }
            }
        }

        boolean found = false;
        List<String> signatureDefiners = null;
        for (String definer : definers) {
            Map<String, Integer> defs = host.definedPermissionLevels(definer);
            if (defs == null) continue;
            Integer level = defs.get(permission);
            if (level == null) continue;
            found = true;
            int base = level & PROTECTION_MASK_BASE;
            if (base == PROTECTION_NORMAL) {
                continue;
            }
            if (base == PROTECTION_SIGNATURE || base == PROTECTION_SIGNATURE_OR_SYSTEM) {
                if (signatureDefiners == null) signatureDefiners = new ArrayList<>(2);
                signatureDefiners.add(definer);
                continue;
            }
            // Dangerous, internal, or unknown base level -> never auto-granted.
            return false;
        }

        if (!found) {
            return false;
        }
        if (signatureDefiners == null) {
            return true;
        }
        if (googleScoped) {
            // GMS and GSF co-define shared Google signature permissions (e.g. c2dm.SEND,
            // WRITE_GSERVICES) under com.google.uid.shared with distinct Google release
            // keys; matching any authoritative Google definer satisfies the signature check,
            // while untrusted apps match neither.
            for (String definer : signatureDefiners) {
                if (targetPackage.equals(definer) || host.signaturesMatch(targetPackage, definer)) {
                    return true;
                }
            }
            return false;
        }
        for (String definer : signatureDefiners) {
            if (!targetPackage.equals(definer) && !host.signaturesMatch(targetPackage, definer)) {
                return false;
            }
        }
        return true;
    }
}
