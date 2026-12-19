/*
 * LocaleManagerAdapter.java
 *
 * ILocaleManager adapter for the "locale" service (Context.LOCALE_SERVICE).
 * AOSP serves it from LocaleManagerService in system_server; here it is served
 * in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("locale").  AOSP 17 registers
 * LocaleManager with ServiceManager.getServiceOrThrow(Context.LOCALE_SERVICE)
 * (SystemServiceRegistry.java:1743); while unrouted getSystemService returned
 * null and the apps died on the null manager: yandex taxi
 * (getApplicationLocales in attachBaseContext), viber (getApplicationLocales),
 * hermes / bytedance ttgame (setApplicationLocales in Application.onCreate),
 * paypal (getSystemLocales), disney (a cast).  R-ADP-052.
 *
 * Behaviour is LocaleLogic's (AOSP 17 LocaleManagerService for an app caller);
 * this class is the binder surface and the Android side of LocaleLogic.Host:
 *  - the package's state: adapter.activity.AppLocaleOverride, applied by
 *    AppSchedulerBridge.buildConfiguration and re-dispatched through
 *    AppSchedulerBridge.redispatchConfiguration (as UiModeManager's
 *    application night mode);
 *  - system locales: AppSchedulerBridge.globalConfiguration() (what
 *    IActivityManager.getConfiguration returns here: the OH system locale,
 *    without the package override);
 *  - ACTION_LOCALE_CHANGED to the package: delivered in-process to its
 *    registered receivers (ActivityManagerAdapter.deliverToOwnReceivers).
 * Evidence and scope: system-services bridge specification 2.3.
 */
package adapter.locale;

import android.app.ActivityThread;
import android.app.ILocaleManager;
import android.app.LocaleConfig;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Binder;
import android.os.LocaleList;
import android.os.UserHandle;

import adapter.activity.ActivityManagerAdapter;
import adapter.activity.AppSchedulerBridge;
import adapter.core.AdapterLog;

import java.util.Locale;

public final class LocaleManagerAdapter extends ILocaleManager.Stub {

    private static final String TAG = "OH_LocaleAdapter";

    private static volatile LocaleManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static LocaleManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (LocaleManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new LocaleManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final LocaleLogic mLogic = new LocaleLogic(new AndroidHost());

    private LocaleManagerAdapter() {
    }

    @Override
    public void setApplicationLocales(String packageName, int userId, LocaleList locales, boolean fromDelegate) {
        mLogic.setApplicationLocales(packageName, userId, locales == null ? null : locales.toLanguageTags());
    }

    @Override
    public LocaleList getApplicationLocales(String packageName, int userId) {
        return LocaleList.forLanguageTags(mLogic.getApplicationLocales(packageName, userId));
    }

    @Override
    public LocaleList getSystemLocales() {
        return LocaleList.forLanguageTags(mLogic.getSystemLocales());
    }

    @Override
    public void setOverrideLocaleConfig(String packageName, int userId, LocaleConfig localeConfig) {
        String tags = null;
        if (localeConfig != null) {
            // LMS: a config without supported locales is stored as the empty list
            LocaleList l = localeConfig.getSupportedLocales();
            tags = l == null ? "" : l.toLanguageTags();
        }
        mLogic.setOverrideLocaleConfig(packageName, userId, tags);
    }

    @Override
    public LocaleConfig getOverrideLocaleConfig(String packageName, int userId) {
        String tags = mLogic.getOverrideLocaleConfig(packageName, userId);
        return tags == null ? null : new LocaleConfig(LocaleList.forLanguageTags(tags));
    }

    // ------------------------------------------------------------------

    private static volatile Context sBoundPackageContext;

    /**
     * The app's context.  During Application.attachBaseContext -- yandex taxi calls
     * getApplicationLocales() there -- ActivityThread.mInitialApplication is not set yet
     * (ActivityThread.java:8278, after app.attach at :8260), but the bound package is
     * (currentPackageName(): mBoundApplication, set before attach).  So before the
     * Application exists the context is a package context for the bound package, never
     * the system context, whose package would be "android" (#70 review).
     */
    private static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) {
            return app;
        }
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return null;
        Context sys = at.getSystemContext();
        String pkg = ActivityThread.currentPackageName();
        if (pkg == null || pkg.equals(sys.getPackageName())) return sys;
        Context c = sBoundPackageContext;
        if (c == null || !pkg.equals(c.getPackageName())) {
            try {
                c = sys.createPackageContext(pkg, 0);
                sBoundPackageContext = c;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                AdapterLog.w(TAG, "[locale] no package context for " + pkg + " before the Application exists: " + e);
                return sys;
            }
        }
        return c;
    }

    private static final class AndroidHost implements LocaleLogic.Host {
        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public int userId() {
            return UserHandle.myUserId();
        }

        @Override
        public String ownPackage() {
            // mBoundApplication's package: right also inside attachBaseContext (see context())
            return ActivityThread.currentPackageName();
        }

        @Override
        public int packageUid(String packageName) {
            Context ctx = context();
            if (packageName == null || ctx == null) {
                return -1;
            }
            try {
                return ctx.getPackageManager().getPackageUidAsUser(packageName, UserHandle.myUserId());
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public void enforcePermission(String permission, String message) {
            Context ctx = context();
            if (ctx == null) {
                throw new SecurityException(message + ": requires " + permission + " (no context to check against)");
            }
            ctx.enforceCallingOrSelfPermission(permission, message);
        }

        @Override
        public boolean hasPermission(String permission) {
            Context ctx = context();
            return ctx != null && ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public String systemLocales() {
            LocaleList l = AppSchedulerBridge.globalConfiguration().getLocales();
            return l == null ? "" : l.toLanguageTags();
        }

        @Override
        public String resourceLocaleConfig() {
            Context ctx = context();
            if (ctx == null) return null;
            LocaleConfig c = LocaleConfig.fromContextIgnoringOverride(ctx);
            LocaleList l = c.getStatus() == LocaleConfig.STATUS_SUCCESS ? c.getSupportedLocales() : null;
            return l == null ? null : l.toLanguageTags();
        }

        @Override
        public boolean matchesLanguageAndScript(String supported, String desired) {
            return LocaleList.matchesLanguageAndScript(Locale.forLanguageTag(supported), Locale.forLanguageTag(desired));
        }

        @Override
        public void applyConfiguration(String why, Runnable after) {
            AdapterLog.i(TAG, "[locale] " + why + " -> re-dispatching this process's configuration");
            AppSchedulerBridge.redispatchConfiguration(why, after);
        }

        @Override
        public void broadcastLocaleChanged(String packageName, String tags) {
            // LMS.notifyAppWhoseLocaleChanged / createBaseIntent
            Intent intent = new Intent(Intent.ACTION_LOCALE_CHANGED)
                    .putExtra(Intent.EXTRA_PACKAGE_NAME, packageName)
                    .putExtra(Intent.EXTRA_LOCALE_LIST, LocaleList.forLanguageTags(tags))
                    .addFlags(Intent.FLAG_RECEIVER_INCLUDE_BACKGROUND | Intent.FLAG_RECEIVER_FOREGROUND
                            | Intent.FLAG_RECEIVER_VISIBLE_TO_INSTANT_APPS);
            intent.setPackage(packageName);
            int reached = ActivityManagerAdapter.getInstance().deliverToOwnReceivers(intent);
            AdapterLog.i(TAG, "[locale] ACTION_LOCALE_CHANGED (" + tags + ") delivered to " + reached
                    + " registered receiver(s) of this process");
            logPartial("[PARTIAL] locale S3 - ACTION_LOCALE_CHANGED reaches this process's registered "
                    + "receivers only; manifest receivers are not started for it");
        }

        private volatile boolean mManifestNoted;

        @Override
        public void logPartial(String message) {
            if (message.contains("manifest receivers")) {
                if (mManifestNoted) return;
                mManifestNoted = true;
            }
            AdapterLog.w(TAG, message);
        }
    }
}
