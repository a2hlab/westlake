/*
 * InstallSourceLogic.java
 *
 * PackageManagerService's install-source answers for the adapter: one source of
 * truth for getInstallerPackageName and getInstallSourceInfo, so the two always
 * agree (same installer; an unknown package is IllegalArgumentException for the
 * one and null -- NameNotFoundException at the client -- for the other, as AOSP).
 * R-ADP-059.  No Android types (tool/tests/host_install_source_test.py).
 *
 * Source: frameworks/base android-17.0.0_r1
 *   services/core/java/com/android/server/pm/ComputerEngine.java
 *     getInstallerPackageName / getInstallSource / getInstallSourceInfo, enforceCrossUserPermission
 *   core/java/android/content/pm/InstallSourceInfo.java
 *
 * What OH records: ApplicationInfo.installSource of the bundle (application_info.h:336), one of
 *   - the installing bundle's name                      -> the installer (AOSP's mInstallerPackageName,
 *                                                          and the initiating package: OH records one name)
 *   - "pre-installed" / "ota" / "recovery" / "unknown"  -> no installer (AOSP: a preinstalled or sideloaded
 *                                                          package has none)
 *   - "+installSource:<caller>+<original>"              -> a clone install: <caller>
 * (base_bundle_installer.cpp:5889-5961 in the pinned OH tree, bundle_service_constants.h:62,272-274).  Nothing else is
 * recorded: no originating package, no initiating signing details, no update owner, no package source,
 * so those are AOSP's "absent" values (null, null, null, PACKAGE_SOURCE_UNSPECIFIED).  Never a made-up
 * store such as com.android.vending.
 */
package adapter.packagemanager;

public final class InstallSourceLogic {

    /** The raw facts; every decision is made here (the adapter's Host is one line per method). */
    public interface Host {
        /** OH BMS ApplicationInfo JSON of the bundle; null or empty when OH has no such bundle. */
        String ohApplicationInfoJson(String packageName);
        /** An Android package the resolver parses (AndroidPackageResolver.canResolve). */
        boolean parsedPackage(String packageName);
        /** applicationInfo.installSource of that JSON ("" when absent); throws when the JSON cannot be parsed. */
        String installSourceField(String json);
        int callingUid();
        int callingUserId();
        /** checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED */
        boolean hasPermission(String permission);
    }

    /** The fields of android.content.pm.InstallSourceInfo. */
    public static final class Facts {
        public final String initiatingPackageName;
        public final String originatingPackageName;
        public final String installingPackageName;
        public final String updateOwnerPackageName;
        public final int packageSource;

        Facts(String initiating, String originating, String installing, String updateOwner, int packageSource) {
            this.initiatingPackageName = initiating;
            this.originatingPackageName = originating;
            this.installingPackageName = installing;
            this.updateOwnerPackageName = updateOwner;
            this.packageSource = packageSource;
        }
    }

    public static final int PACKAGE_SOURCE_UNSPECIFIED = 0;   // PackageInstaller.PACKAGE_SOURCE_UNSPECIFIED
    static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";
    static final String INTERACT_ACROSS_USERS = "android.permission.INTERACT_ACROSS_USERS";
    static final int SYSTEM_UID = 1000;
    static final int ROOT_UID = 0;

    private final Host host;

    public InstallSourceLogic(Host host) {
        this.host = host;
    }

    /** OH's record as an installer package name, or null for the "no installer" markers. */
    static String normalise(String src) {
        if (src == null || src.isEmpty()) return null;
        final String clonePrefix = "+installSource:";
        if (src.startsWith(clonePrefix)) {
            src = src.substring(clonePrefix.length());
            int plus = src.indexOf('+');
            if (plus >= 0) src = src.substring(0, plus);
        }
        if (src.isEmpty() || "unknown".equals(src) || "pre-installed".equals(src) || "ota".equals(src)
                || "recovery".equals(src)) {
            return null;
        }
        return src;
    }

    /**
     * OH's record for an installed package, "" when it is installed and nothing was recorded (or the record cannot
     * be read: the package still exists), null when no such package is installed.  An Android package the resolver
     * parses exists even without an OH bundle -- the app's own package and WebView must never read as unknown.
     */
    String rawInstallSource(String packageName) {
        String json = host.ohApplicationInfoJson(packageName);
        if (json == null || json.isEmpty()) {
            return host.parsedPackage(packageName) ? "" : null;
        }
        try {
            String field = host.installSourceField(json);
            return field == null ? "" : field;
        } catch (RuntimeException e) {
            return "";
        }
    }

    /** An installed package of that name (AOSP: a PackageSetting exists). */
    boolean packageKnown(String packageName) {
        if (packageName == null || packageName.isEmpty()) return false;
        if (host.parsedPackage(packageName)) return true;
        String json = host.ohApplicationInfoJson(packageName);
        return json != null && !json.isEmpty();
    }

    /**
     * getInstallSource: the package's recorded installer as a one-element holder (its element may be null), or
     * null when the package is unknown.  A null or empty name is an unknown package (PMS has no setting for it).
     */
    private String[] installSource(String packageName) {
        if (packageName == null || packageName.isEmpty()) return null;
        String raw = rawInstallSource(packageName);
        if (raw == null) return null;
        return new String[] {normalise(raw)};
    }

    /** The installer if it is an installed package; else null (AOSP: ps == null -> null). */
    private String visibleInstaller(String installer) {
        return installer != null && packageKnown(installer) ? installer : null;
    }

    /** ComputerEngine.getInstallerPackageName: unknown package -> IllegalArgumentException. */
    public String installerPackageName(String packageName) {
        String[] src = installSource(packageName);
        if (src == null) {
            throw new IllegalArgumentException("Unknown package: " + packageName);
        }
        return visibleInstaller(src[0]);
    }

    /** ComputerEngine.getInstallSourceInfo: cross-user check, then null for an unknown package. */
    public Facts installSourceInfo(String packageName, int userId) {
        enforceCrossUserPermission(userId, "getInstallSourceInfo");
        String[] src = installSource(packageName);
        if (src == null) return null;
        String installer = visibleInstaller(src[0]);
        // the initiating package equals the installer when they are the same name (OH records one name)
        return new Facts(installer, null, installer, null, PACKAGE_SOURCE_UNSPECIFIED);
    }

    /** ComputerEngine.enforceCrossUserPermission(requireFullPermission=false, checkShell=false). */
    void enforceCrossUserPermission(int userId, String message) {
        if (userId < 0) {
            throw new IllegalArgumentException("Invalid userId " + userId);
        }
        int callingUid = host.callingUid();
        if (userId == host.callingUserId()) return;
        if (callingUid == SYSTEM_UID || callingUid == ROOT_UID) return;   // PackageManagerServiceUtils.isSystemOrRoot
        if (host.hasPermission(INTERACT_ACROSS_USERS_FULL) || host.hasPermission(INTERACT_ACROSS_USERS)) return;
        throw new SecurityException(message + ": UID " + callingUid + " requires " + INTERACT_ACROSS_USERS_FULL
                + " or " + INTERACT_ACROSS_USERS + " to access user " + userId + ".");
    }
}
