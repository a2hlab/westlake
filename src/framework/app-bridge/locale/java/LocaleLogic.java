/*
 * LocaleLogic.java
 *
 * The "locale" service (ILocaleManager) as AOSP 17 LocaleManagerService
 * answers an app caller, served in the app process (S3, R-ADP-052).  No
 * Android types: locales are BCP 47 language-tag lists (LocaleList
 * .toLanguageTags form) and the platform side is Host, so
 * tool/tests/host_locale_test.py drives every branch.
 *
 * Source: frameworks/base android-17.0.0_r1,
 *   services/core/java/com/android/server/locales/LocaleManagerService.java (LMS)
 *
 * This process is one package, so the per-package state AOSP keeps in
 * system_server (ATMS package configuration, the override LocaleConfig file)
 * is AppLocaleOverride, and "apply the package configuration" is the
 * configuration re-dispatch of this process.
 *  - setApplicationLocales (LMS:235-301): requireNonNull; an unknown package
 *    is IllegalArgumentException; another package needs CHANGE_CONFIGURATION;
 *    the list is stored, and only a real change re-applies the configuration
 *    and sends ACTION_LOCALE_CHANGED to the package (notifyAppWhoseLocaleChanged).
 *  - getApplicationLocales (LMS:410-465): the stored list, or the empty list.
 *    Another package needs READ_APP_SPECIFIC_LOCALES.
 *  - getSystemLocales (LMS:540-560): the global configuration's locales,
 *    without this package's override (IActivityManager.getConfiguration).
 *  - set/getOverrideLocaleConfig (LMS:575-700, :757-790): stored per package;
 *    the same config again is ignored; a new or removed override drops the
 *    application locales the new config does not contain
 *    (removeUnsupportedAppLocales) -- with no override, the app's own resource
 *    LocaleConfig, and none declared means none contained.
 * Another package's or another user's state lives in another process here:
 * after AOSP's own permission check passes it is UnsupportedOperationException
 * ([PARTIAL]), never an empty answer that would claim "no locales".
 */
package adapter.locale;

import adapter.activity.AppLocaleOverride;
import adapter.core.IncomingUser;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.Set;

public final class LocaleLogic {

    public interface Host {
        int callingUid();
        int userId();
        String ownPackage();
        /** The uid that owns packageName for this user, or -1 when it is not installed. */
        int packageUid(String packageName);
        /** Context.enforceCallingOrSelfPermission(permission, message). */
        void enforcePermission(String permission, String message);
        /** checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED */
        boolean hasPermission(String permission);
        /** The global configuration's locales (without this package's override). */
        String systemLocales();
        /** This package's resource LocaleConfig (LocaleConfig.fromContextIgnoringOverride), or null when it declares none. */
        String resourceLocaleConfig();
        /** LocaleList.matchesLanguageAndScript(supported, desired) for two language tags. */
        boolean matchesLanguageAndScript(String supported, String desired);
        /**
         * Re-apply this process's configuration (the package configuration changed), then run
         * {@code after} once the new configuration has been dispatched -- AOSP commits the package
         * configuration before it notifies (LMS.setApplicationLocalesUnchecked).
         */
        void applyConfiguration(String why, Runnable after);
        /** ACTION_LOCALE_CHANGED to this package, with EXTRA_PACKAGE_NAME / EXTRA_LOCALE_LIST. */
        void broadcastLocaleChanged(String packageName, String tags);
        void logPartial(String message);
    }

    public static final String CHANGE_CONFIGURATION = "android.permission.CHANGE_CONFIGURATION";
    public static final String READ_APP_SPECIFIC_LOCALES = "android.permission.READ_APP_SPECIFIC_LOCALES";
    public static final String SET_APP_SPECIFIC_LOCALECONFIG = "android.permission.SET_APP_SPECIFIC_LOCALECONFIG";
    public static final String INTERACT_ACROSS_USERS = "android.permission.INTERACT_ACROSS_USERS";

    private final Host host;
    private final Set<String> said = new HashSet<>();

    public LocaleLogic(Host host) {
        this.host = host;
    }

    // ---- application locales ----

    public void setApplicationLocales(String packageName, int userId, String tags) {
        Objects.requireNonNull(packageName);
        Objects.requireNonNull(tags);
        sameUser(userId, "setApplicationLocales");
        if (!ownedByCaller(packageName, userId)) {
            host.enforcePermission(CHANGE_CONFIGURATION, "setApplicationLocales");
        }
        ownPackageOnly(packageName, "setApplicationLocales");
        setUnchecked(packageName, tags);
    }

    public String getApplicationLocales(String packageName, int userId) {
        Objects.requireNonNull(packageName);
        sameUser(userId, "getApplicationLocales");
        if (!ownedByCaller(packageName, userId)) {
            host.enforcePermission(READ_APP_SPECIFIC_LOCALES, "getApplicationLocales");
        }
        ownPackageOnly(packageName, "getApplicationLocales");
        return AppLocaleOverride.currentLocales();
    }

    public String getSystemLocales() {
        String s = host.systemLocales();
        return s == null ? "" : s;
    }

    // ---- override LocaleConfig ----

    public void setOverrideLocaleConfig(String packageName, int userId, String configTags) {
        Objects.requireNonNull(packageName);
        sameUser(userId, "setOverrideLocaleConfig");
        if (!ownedByCaller(packageName, userId)) {
            host.enforcePermission(SET_APP_SPECIFIC_LOCALECONFIG, "setOverrideLocaleConfig");
        }
        ownPackageOnly(packageName, "setOverrideLocaleConfig");
        if (configTags == null) {
            AppLocaleOverride.storeConfig(null);
            removeUnsupportedAppLocales(packageName, host.resourceLocaleConfig());
            return;
        }
        String v = AppLocaleOverride.normalize(configTags);
        if (v.equals(AppLocaleOverride.currentConfig())) {
            return;   // LMS: "the same override, ignore it"
        }
        AppLocaleOverride.storeConfig(v);
        removeUnsupportedAppLocales(packageName, v);
    }

    public String getOverrideLocaleConfig(String packageName, int userId) {
        Objects.requireNonNull(packageName);
        sameUser(userId, "getOverrideLocaleConfig");
        ownPackageOnly(packageName, "getOverrideLocaleConfig");
        return AppLocaleOverride.currentConfig();
    }

    // ---- internals ----

    /** LMS.setApplicationLocalesUnchecked: store; only a change re-applies and notifies. */
    private void setUnchecked(String packageName, String tags) {
        String v = AppLocaleOverride.normalize(tags);
        if (v.equals(AppLocaleOverride.currentLocales())) {
            return;   // PackageConfigurationUpdater.commit() == false: no config change, no broadcast
        }
        AppLocaleOverride.storeLocales(v);
        host.applyConfiguration("LocaleManager.setApplicationLocales",
                () -> host.broadcastLocaleChanged(packageName, v));
        partialOnce("multi-process", "the application locales are applied to this process; other processes "
                + "of the package keep their locales until they restart");
        partialOnce("notify-others", "ACTION_APPLICATION_LOCALE_CHANGED to the installer and to "
                + "READ_APP_SPECIFIC_LOCALES receivers is not sent: there are no other Android app processes "
                + "to receive it");
    }

    /** LMS.removeUnsupportedAppLocales: keep the app locales the config contains; null config contains none. */
    private void removeUnsupportedAppLocales(String packageName, String configTags) {
        List<String> keep = new ArrayList<>();
        boolean reset = false;
        for (String app : split(AppLocaleOverride.currentLocales())) {
            if (!contains(configTags, app)) {
                reset = true;
                continue;
            }
            keep.add(app);
        }
        if (reset) {
            setUnchecked(packageName, String.join(",", keep));
        }
    }

    /** LocaleConfig.containsLocale: any supported locale matchesLanguageAndScript the desired one. */
    private boolean contains(String configTags, String desired) {
        if (configTags == null) return false;
        for (String supported : split(configTags)) {
            if (host.matchesLanguageAndScript(supported, desired)) return true;
        }
        return false;
    }

    /** LMS.isPackageOwnedByCaller: an unknown package is IllegalArgumentException. */
    private boolean ownedByCaller(String packageName, int userId) {
        int uid = host.packageUid(packageName);
        if (uid < 0) {
            throw new IllegalArgumentException("Unknown package: " + packageName + " for user " + userId);
        }
        return uid == host.callingUid();
    }

    /** UserController.handleIncomingUser (IncomingUser); a real other user's locales live in another process here. */
    private void sameUser(int userId, String what) {
        int target = IncomingUser.handle(host.callingUid(), host.userId(), userId, host::hasPermission, what);
        if (target == host.userId()) return;
        throw unsupported(what + " for user " + userId, "another user's locales live in another process");
    }

    /** Another package's state is in another process: after AOSP's permission check, say so. */
    private void ownPackageOnly(String packageName, String what) {
        if (packageName.equals(host.ownPackage())) return;
        throw unsupported(what + " for " + packageName, "another package's locales live in its own process");
    }

    private UnsupportedOperationException unsupported(String what, String why) {
        partialOnce("other:" + what.split(" ")[0], what + ": " + why + " - UnsupportedOperationException");
        return new UnsupportedOperationException("locale: " + what + " is not available here (" + why + ")");
    }

    private void partialOnce(String key, String message) {
        synchronized (said) {
            if (!said.add(key)) return;
        }
        host.logPartial("[PARTIAL] locale S3 - " + message);
    }

    static List<String> split(String tags) {
        List<String> out = new ArrayList<>();
        if (tags == null) return out;
        for (String t : tags.split(",")) {
            if (!t.isEmpty()) out.add(t);
        }
        return out;
    }
}
