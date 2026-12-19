/*
 * ShortcutServiceAdapter.java
 *
 * IShortcutService adapter for the "shortcut" service
 * (Context.SHORTCUT_SERVICE).  AOSP serves it from ShortcutService in
 * system_server; here it is served in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("shortcut").  AOSP 17 registers
 * ShortcutManager with ServiceManager.getServiceOrThrow(Context.SHORTCUT_SERVICE)
 * (SystemServiceRegistry, SHORTCUT_SERVICE fetcher); while unrouted
 * getSystemService returned null and the apps died on the null manager:
 * play-services-games-v2 (ShortcutManager.getDynamicShortcuts on thread
 * initialize-shortcuts), a Cocos game (ShortcutManagerCompat
 * .isRequestPinShortcutSupported in Activity.onCreate), and one inferred case.
 * Evidence and scope: system-services bridge specification
 * SCOPE.md 2.4.
 *
 * Design: doc/design/sub-service/shortcut_adapter_design_v3.html
 *
 * Behaviour is ShortcutLogic's (AOSP 17 ShortcutService for a publisher
 * caller); this class is the binder surface and the Android side of
 * ShortcutLogic.Host:
 *  - shortcuts cross this surface by Parcel copy in both directions, as they
 *    cross the binder on a device: the app never shares an object with the
 *    store (ShortcutInfo is mutated by the service);
 *  - store: <dataDir>/shortcut_service/shortcuts.store (+ bitmaps/), shared
 *    by the app's processes under an exclusive FileChannel lock on
 *    shortcuts.lock, waited for at most 1.5 s (ShortcutLogic.tryLockStoreFile;
 *    see ShortcutLogic.beginCall/save and ShortcutInfoCodec);
 *  - activities / package / manifest shortcuts: this process's PackageManager
 *    (Android packages answer from the real PackageParser);
 *  - foreground: the lifecycle states of this process's Activity records and
 *    the launches in flight (adapter.notification.ForegroundProbe; ShortcutLogic
 *    decides: an Activity launching or not stopped is TOP), and the last switch
 *    to "an Activity resumed and not stopped"
 *    (ActivityClientControllerAdapter.lastForegroundElapsedRealtime), the
 *    in-process view of the uid state ShortcutService tracks;
 *  - default launcher: none.  ShortcutService takes it from the HOME role
 *    holder (getDefaultLauncher -> injectGetHomeRoleHolderAsUser); the home
 *    screen here is the OH launcher, which is not an Android package, and no
 *    role service exists in this process (OHServiceManager routes no "role"),
 *    so the HOME role has no holder.  With no default launcher,
 *    ShortcutRequestPinProcessor answers isRequestPinItemSupported false,
 *    requestPinShortcut false, createShortcutResultIntent null.
 */
package adapter.shortcut;

import android.app.ActivityManager;
import android.app.ActivityThread;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.IntentSender;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.IShortcutService;
import android.content.pm.LauncherApps;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.ParceledListSlice;
import android.content.pm.ResolveInfo;
import android.content.pm.ShortcutInfo;
import android.content.res.Resources;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.RectF;
import android.graphics.drawable.AdaptiveIconDrawable;
import android.graphics.drawable.Icon;
import android.os.Binder;
import android.os.LocaleList;
import android.os.Parcel;
import android.os.StrictMode;
import android.os.SystemClock;
import android.os.UserHandle;
import android.os.UserManager;
import android.provider.Settings;
import android.util.TypedValue;

import adapter.activity.ActivityClientControllerAdapter;
import adapter.activity.AppSchedulerBridge;
import adapter.core.AdapterLog;
import adapter.notification.ForegroundProbe;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class ShortcutServiceAdapter extends IShortcutService.Stub implements IShortcutService {

    private static final String TAG = "OH_ShortcutAdapter";

    /** ShortcutService.PACKAGE_MATCH_FLAGS */
    private static final int PACKAGE_MATCH_FLAGS = PackageManager.MATCH_DIRECT_BOOT_AWARE
            | PackageManager.MATCH_DIRECT_BOOT_UNAWARE
            | PackageManager.MATCH_UNINSTALLED_PACKAGES
            | PackageManager.MATCH_DISABLED_COMPONENTS;
    /** ShortcutService.SYSTEM_APP_MASK */
    private static final int SYSTEM_APP_MASK = ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_UPDATED_SYSTEM_APP;

    static final String STORE_DIR = "shortcut_service";
    static final String STORE_FILE = "shortcuts.store";
    static final String LOCK_FILE = "shortcuts.lock";
    static final String BITMAP_DIR = "bitmaps";

    private static volatile ShortcutServiceAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static ShortcutServiceAdapter getInstance() {
        if (sInstance == null) {
            synchronized (ShortcutServiceAdapter.class) {
                if (sInstance == null) {
                    sInstance = new ShortcutServiceAdapter();
                }
            }
        }
        return sInstance;
    }

    private final AndroidHost mHost = new AndroidHost();
    private volatile ShortcutLogic mLogic;

    private ShortcutServiceAdapter() {
        AdapterLog.i(TAG, "created (route \"shortcut\"; AOSP ShortcutService publisher logic in-process,"
                + " store in the app's data dir)");
    }

    /**
     * The logic reads its configuration (icon size from the display density, Settings.Global
     * constants) when it is created, so it is created at the first call, after the app is bound.
     */
    private ShortcutLogic logic() {
        ShortcutLogic l = mLogic;
        if (l == null) {
            synchronized (this) {
                l = mLogic;
                if (l == null) {
                    l = new ShortcutLogic(mHost);
                    mLogic = l;
                }
            }
        }
        return l;
    }

    // ------------------------------------------------------------------ publishing

    @Override
    public boolean setDynamicShortcuts(String packageName, ParceledListSlice shortcutInfoList, int userId) {
        return logic().setDynamicShortcuts(packageName, itemsIn(shortcutInfoList), userId);
    }

    @Override
    public boolean addDynamicShortcuts(String packageName, ParceledListSlice shortcutInfoList, int userId) {
        return logic().addDynamicShortcuts(packageName, itemsIn(shortcutInfoList), userId);
    }

    @Override
    public void removeDynamicShortcuts(String packageName, List<String> shortcutIds, int userId) {
        logic().removeDynamicShortcuts(packageName, copyIds(shortcutIds), userId);
    }

    @Override
    public void removeAllDynamicShortcuts(String packageName, int userId) {
        logic().removeAllDynamicShortcuts(packageName, userId);
    }

    @Override
    public boolean updateShortcuts(String packageName, ParceledListSlice shortcuts, int userId) {
        return logic().updateShortcuts(packageName, itemsIn(shortcuts), userId);
    }

    @Override
    public boolean requestPinShortcut(String packageName, ShortcutInfo shortcut, IntentSender resultIntent,
            int userId) {
        // With no confirmation activity AOSP neither creates the request nor sends resultIntent.
        return logic().requestPinShortcut(packageName, itemIn(shortcut), userId);
    }

    @Override
    public Intent createShortcutResultIntent(String packageName, ShortcutInfo shortcut, int userId) {
        logic().createShortcutResultIntent(packageName, itemIn(shortcut), userId);
        return null;   // ShortcutRequestPinProcessor.createShortcutResultIntent: no default launcher
    }

    @Override
    public void disableShortcuts(String packageName, List<String> shortcutIds, CharSequence disabledMessage,
            int disabledMessageResId, int userId) {
        logic().disableShortcuts(packageName, copyIds(shortcutIds), disabledMessage, disabledMessageResId, userId);
    }

    @Override
    public void enableShortcuts(String packageName, List<String> shortcutIds, int userId) {
        logic().enableShortcuts(packageName, copyIds(shortcutIds), userId);
    }

    @Override
    public void pushDynamicShortcut(String packageName, ShortcutInfo shortcut, int userId) {
        logic().pushDynamicShortcut(packageName, itemIn(shortcut), userId);
    }

    @Override
    public void removeLongLivedShortcuts(String packageName, List<String> shortcutIds, int userId) {
        logic().removeLongLivedShortcuts(packageName, copyIds(shortcutIds), userId);
    }

    @Override
    public void reportShortcutUsed(String packageName, String shortcutId, int userId) {
        logic().reportShortcutUsed(packageName, shortcutId, userId);
    }

    // ------------------------------------------------------------------ queries

    @Override
    public ParceledListSlice getShortcuts(String packageName, int matchFlags, int userId) {
        return itemsOut(logic().getShortcuts(packageName, matchFlags, userId));
    }

    @Override
    public int getMaxShortcutCountPerActivity(String packageName, int userId) {
        return logic().getMaxShortcutCountPerActivity(packageName, userId);
    }

    @Override
    public int getRemainingCallCount(String packageName, int userId) {
        return logic().getRemainingCallCount(packageName, userId);
    }

    @Override
    public long getRateLimitResetTime(String packageName, int userId) {
        return logic().getRateLimitResetTime(packageName, userId);
    }

    @Override
    public int getIconMaxDimensions(String packageName, int userId) {
        return logic().getIconMaxDimensions(packageName, userId);
    }

    @Override
    public boolean isRequestPinItemSupported(String packageName, int user, int requestType) {
        return logic().isRequestPinItemSupported(packageName, user, requestType);
    }

    // ------------------------------------------------------------------ system / share sheet

    @Override
    public void resetThrottling() {
        logic().resetThrottling();
    }

    /**
     * oneway in IShortcutService.aidl: on a device an exception stays in the service (the
     * binder logs it) and the caller returns normally.  The local Stub is called directly, so
     * the exception is caught here as Binder.execTransactInternal does.
     */
    @Override
    public void onApplicationActive(String packageName, int userId) {
        try {
            logic().onApplicationActive(packageName, userId);
        } catch (RuntimeException e) {
            AdapterLog.w(TAG, "Caught a RuntimeException from the binder stub implementation"
                    + " (oneway onApplicationActive).", e);
        }
    }

    @Override
    public byte[] getBackupPayload(int user) {
        return logic().getBackupPayload(user);
    }

    @Override
    public void applyRestore(byte[] payload, int user) {
        logic().applyRestore(payload, user);
    }

    @Override
    public ParceledListSlice getShareTargets(String packageName, IntentFilter filter, int userId) {
        logic().getShareTargets(packageName, filter, userId);   // always throws, see ShortcutLogic
        throw new AssertionError("ShortcutLogic.getShareTargets returned");
    }

    @Override
    public boolean hasShareTargets(String packageName, String packageToCheck, int userId) {
        return logic().hasShareTargets(packageName, packageToCheck, userId);
    }

    // ------------------------------------------------------------------ crossing the surface

    /** Binder semantics: the service works on its own copy of what the app passed. */
    private static ShortcutInfo parcelCopy(ShortcutInfo si) {
        if (si == null) return null;
        Parcel p = Parcel.obtain();
        try {
            si.writeToParcel(p, 0);
            p.setDataPosition(0);
            return ShortcutInfo.CREATOR.createFromParcel(p);
        } finally {
            p.recycle();
        }
    }

    private static ShortcutLogic.Item itemIn(ShortcutInfo si) {
        return si == null ? null : new InfoItem(parcelCopy(si));
    }

    @SuppressWarnings("unchecked")
    private static List<ShortcutLogic.Item> itemsIn(ParceledListSlice slice) {
        List<ShortcutInfo> list = (List<ShortcutInfo>) slice.getList();   // NPE on a null slice, as AOSP
        List<ShortcutLogic.Item> out = new ArrayList<>(list.size());
        for (ShortcutInfo si : list) out.add(itemIn(si));
        return out;
    }

    private static ParceledListSlice<ShortcutInfo> itemsOut(List<ShortcutLogic.Item> items) {
        List<ShortcutInfo> out = new ArrayList<>(items.size());
        for (ShortcutLogic.Item it : items) out.add(parcelCopy(((InfoItem) it).si));
        return new ParceledListSlice<>(out);
    }

    private static List<String> copyIds(List<String> ids) {
        return ids == null ? null : new ArrayList<>(ids);
    }

    /** ShortcutLogic.Item over a ShortcutInfo (the service-side copy). */
    static final class InfoItem implements ShortcutLogic.Item {
        final ShortcutInfo si;

        InfoItem(ShortcutInfo si) {
            this.si = si;
        }

        @Override public String getId() { return si.getId(); }
        @Override public String getPackage() { return si.getPackage(); }
        @Override public int getUserId() { return si.getUserId(); }

        @Override
        public String getActivity() {
            ComponentName c = si.getActivity();
            return c == null ? null : c.flattenToString();
        }

        @Override
        public void setActivity(String flattened) {
            si.setActivity(flattened == null ? null : ComponentName.unflattenFromString(flattened));
        }

        @Override public int getFlags() { return si.getFlags(); }
        @Override public void replaceFlags(int flags) { si.replaceFlags(flags); }
        @Override public int getRank() { return si.getRank(); }
        @Override public void setRank(int rank) { si.setRank(rank); }
        @Override public void clearImplicitRankAndRankChangedFlag() { si.clearImplicitRankAndRankChangedFlag(); }
        @Override public void setImplicitRank(int rank) { si.setImplicitRank(rank); }
        @Override public int getImplicitRank() { return si.getImplicitRank(); }
        @Override public void setRankChanged() { si.setRankChanged(); }
        @Override public boolean isRankChanged() { return si.isRankChanged(); }
        @Override public long getLastChangedTimestamp() { return si.getLastChangedTimestamp(); }
        @Override public void setTimestamp(long value) { si.setTimestamp(value); }
        @Override public int getDisabledReason() { return si.getDisabledReason(); }
        @Override public void setDisabledReason(int reason) { si.setDisabledReason(reason); }
        @Override public void setDisabledMessage(String message) { si.setDisabledMessage(message); }
        @Override public void setDisabledMessageResId(int resId) { si.setDisabledMessageResId(resId); }
        @Override public int getExcludedFromSurfaces() { return si.getExcludedFromSurfaces(); }
        @Override public boolean hasStringResources() { return si.hasStringResources(); }

        @Override
        public int getIconType() {
            Icon icon = si.getIcon();
            return icon == null ? -1 : icon.getType();
        }

        @Override public String getIconResPackage() { return si.getIcon().getResPackage(); }
        @Override public void adoptIconResource() { si.setIconResourceId(si.getIcon().getResId()); }
        @Override public void adoptIconUri() { si.setIconUri(si.getIcon().getUriString()); }
        @Override public void clearIcon() { si.clearIcon(); }

        @Override
        public void clearIconFields() {
            // ShortcutBitmapSaver.removeIcon (the flags are cleared by the logic)
            si.setIconResourceId(0);
            si.setIconResName(null);
            si.setBitmapPath(null);
            si.setIconUri(null);
        }

        @Override public String getBitmapPath() { return si.getBitmapPath(); }
        @Override public void setBitmapPath(String path) { si.setBitmapPath(path); }
        @Override public void enforceMandatoryFields(boolean forPinned) { si.enforceMandatoryFields(forPinned); }
        @Override public void validateIcon() { ShortcutInfo.validateIcon(si.getIcon()); }
        @Override public void copyNonNullFieldsFrom(ShortcutLogic.Item source) { si.copyNonNullFieldsFrom(((InfoItem) source).si); }
        @Override public ShortcutLogic.Item clone(int cloneFlags) { return new InfoItem(si.clone(cloneFlags)); }
    }

    // ------------------------------------------------------------------ Host

    private static volatile Context sBoundPackageContext;

    /**
     * The app's context; before the Application exists (attachBaseContext) a package context of
     * the bound package, never the system context (same rule as LocaleManagerAdapter.context).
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
                AdapterLog.w(TAG, "[shortcut] no package context for " + pkg + " before the Application exists: " + e);
                return sys;
            }
        }
        return c;
    }

    private static Context requireContext() {
        Context ctx = context();
        if (ctx == null) {
            throw new IllegalStateException("shortcut: no application context in this process yet");
        }
        return ctx;
    }

    private static final class AndroidHost implements ShortcutLogic.Host, ShortcutManifestParser.Env {
        private final Set<String> mSaid = new HashSet<>();

        @Override
        public int callingUid() {
            return Binder.getCallingUid();
        }

        @Override
        public String ownPackage() {
            return ActivityThread.currentPackageName();
        }

        @Override
        public int packageUid(String packageName, int userId) {
            try {
                return requireContext().getPackageManager().getPackageUidAsUser(packageName, userId);
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            }
        }

        @Override
        public boolean isInstantApp(String packageName) {
            try {
                return requireContext().getPackageManager().getApplicationInfo(packageName, 0).isInstantApp();
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return false;   // ShortcutService.isEphemeralApp(null ApplicationInfo) is false
            }
        }

        @Override
        public boolean isUserUnlocked(int userId) {
            UserManager um = requireContext().getSystemService(UserManager.class);
            return um != null && um.isUserUnlockingOrUnlocked(UserHandle.of(userId));
        }

        @Override
        public boolean hasPermission(String permission) {
            return requireContext().checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public void enforceCallingPermission(String permission, String message) {
            // ShortcutService: mContext.enforceCallingPermission(permission, message).  The caller is
            // this app; in-process there is no binder transaction, so the app's own grant is the
            // calling uid's grant.  The text is ContextImpl.enforce's for selfToo = false.
            if (requireContext().checkCallingOrSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
                throw new SecurityException((message != null ? (message + ": ") : "")
                        + "uid " + Binder.getCallingUid() + " does not have " + permission + ".");
            }
        }

        @Override
        public String chooserActivityPackage() {
            try {
                ComponentName c = ComponentName.unflattenFromString(Resources.getSystem().getString(
                        com.android.internal.R.string.config_chooserActivity));
                return c == null ? null : c.getPackageName();
            } catch (RuntimeException e) {
                return null;
            }
        }

        @Override
        public String homeRoleHolder(int userId) {
            // No HOME role holder: see the class comment (OH launcher, no role service).
            return null;
        }

        @Override
        public String pinConfirmationActivity(String launcherPackageName, int requestType) {
            // ShortcutService.injectGetPinConfirmationActivity
            String action = requestType == LauncherApps.PinItemRequest.REQUEST_TYPE_SHORTCUT
                    ? LauncherApps.ACTION_CONFIRM_PIN_SHORTCUT : LauncherApps.ACTION_CONFIRM_PIN_APPWIDGET;
            Intent confirmIntent = new Intent(action).setPackage(launcherPackageName);
            for (ResolveInfo ri : queryActivities(confirmIntent, false)) {
                return ri.activityInfo.getComponentName().flattenToString();
            }
            return null;
        }

        @Override
        public boolean areShortcutsSupportedOnHomeScreen(int userId) {
            // ShortcutService.areShortcutsSupportedOnHomeScreen: false only for a profile whose items
            // are restricted on the home screen (private space); the only user here is the main one.
            return true;
        }

        @Override
        public boolean isPackageAppLockEnabled(String packageName) {
            // ShortcutService.isPackageAppLockEnabled -> PackageManagerInternal: this platform has no
            // Android app lock, so no package is app-locked.
            return false;
        }

        @Override
        public String defaultMainActivity(String packageName) {
            // ShortcutService.injectGetDefaultMainActivity
            List<ResolveInfo> resolved = queryActivities(mainActivityIntent(), packageName, null, true);
            return resolved.size() == 0 ? null : resolved.get(0).activityInfo.getComponentName().flattenToString();
        }

        @Override
        public boolean isMainActivity(String flattenedComponent) {
            ComponentName activity = ComponentName.unflattenFromString(flattenedComponent);
            if (activity == null) return false;
            return queryActivities(mainActivityIntent(), activity.getPackageName(), activity, true).size() > 0;
        }

        @Override
        public boolean isActivityEnabledAndExported(String flattenedComponent) {
            ComponentName activity = ComponentName.unflattenFromString(flattenedComponent);
            if (activity == null) return false;
            return queryActivities(new Intent(), activity.getPackageName(), activity, true).size() > 0;
        }

        @Override
        public long[] packageVersion(String packageName) {
            try {
                PackageInfo pi = requireContext().getPackageManager().getPackageInfo(packageName, PACKAGE_MATCH_FLAGS);
                if (pi == null || pi.applicationInfo == null
                        || (pi.applicationInfo.flags & ApplicationInfo.FLAG_INSTALLED) == 0) {
                    return null;
                }
                return new long[] { pi.getLongVersionCode(), pi.lastUpdateTime };
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return null;
            }
        }

        @Override
        public List<ShortcutLogic.Item> parseManifestShortcuts(String packageName, int userId, int max) {
            List<ShortcutInfo> parsed;
            try {
                parsed = ShortcutManifestParser.parseShortcuts(this, packageName, userId, max);
            } catch (IOException | org.xmlpull.v1.XmlPullParserException e) {
                AdapterLog.e(TAG, "Failed to load shortcuts from AndroidManifest.xml.", e);
                return null;
            } catch (RuntimeException e) {
                // ShortcutParser.parseShortcuts: "we don't crash the device, so just swallow them".
                AdapterLog.e(TAG, "wtf: Exception caught while parsing shortcut XML for package=" + packageName, e);
                return null;
            }
            if (parsed == null) return null;
            List<ShortcutLogic.Item> out = new ArrayList<>(parsed.size());
            for (ShortcutInfo si : parsed) out.add(new InfoItem(si));
            return out;
        }

        @Override
        public boolean isLowRamDevice() {
            return ActivityManager.isLowRamDeviceStatic();
        }

        @Override
        public int dipToPixel(int dip) {
            // ShortcutService.injectDipToPixel uses system_server's display metrics, i.e. the
            // default display; this process's resources carry the same display's metrics.
            Context ctx = context();
            Resources res = ctx != null ? ctx.getResources() : Resources.getSystem();
            return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, dip, res.getDisplayMetrics());
        }

        @Override
        public String managerConstants() {
            try {
                return Settings.Global.getString(requireContext().getContentResolver(),
                        Settings.Global.SHORTCUT_MANAGER_CONSTANTS);
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "[shortcut] Settings.Global shortcut_manager_constants unreadable, defaults used: " + e);
                return null;
            }
        }

        @Override
        public String systemLocaleTags() {
            LocaleList l = AppSchedulerBridge.globalConfiguration().getLocales();
            return l == null ? "" : l.toLanguageTags();
        }

        @Override
        public float adaptiveIconExtraInsetFraction() {
            return AdaptiveIconDrawable.getExtraInsetFraction();
        }

        @Override
        public long currentTimeMillis() {
            return System.currentTimeMillis();
        }

        @Override
        public long elapsedRealtime() {
            return SystemClock.elapsedRealtime();
        }

        @Override
        public int[] activityLifecycleStates() {
            // ShortcutLogic.isUidForeground decides from these (AMS: TOP while an Activity is not stopped).
            return ForegroundProbe.lifecycleStates();
        }

        @Override
        public int launchingActivities() {
            return ForegroundProbe.launchingActivities();
        }

        @Override
        public long uidLastForegroundElapsedTime() {
            return ActivityClientControllerAdapter.lastForegroundElapsedRealtime();
        }

        private Resources publisherResources(String packageName) {
            // ShortcutService.injectGetResourcesForApplicationAsUser
            try {
                return requireContext().getPackageManager().getResourcesForApplication(packageName);
            } catch (PackageManager.NameNotFoundException e) {
                AdapterLog.e(TAG, "Resources of package " + packageName + " not found");
                return null;
            }
        }

        @Override
        public void fixUpShortcutResourceNamesAndValues(ShortcutLogic.Item item) {
            ShortcutInfo si = ((InfoItem) item).si;
            Resources res = publisherResources(si.getPackage());
            if (res != null) {
                si.lookupAndFillInResourceNames(res);
                si.resolveResourceStrings(res);
            }
        }

        @Override
        public void lookupAndFillInResourceIds(ShortcutLogic.Item item) {
            ShortcutInfo si = ((InfoItem) item).si;
            Resources res = publisherResources(si.getPackage());
            if (res != null) si.lookupAndFillInResourceIds(res);
        }

        @Override
        public void resolveResourceStrings(ShortcutLogic.Item item) {
            ShortcutInfo si = ((InfoItem) item).si;
            Resources res = publisherResources(si.getPackage());
            if (res != null) si.resolveResourceStrings(res);
        }

        @Override
        public void validateIconUri(ShortcutLogic.Item item) {
            // ShortcutService.validateIconURI asks UriGrantsManagerInternal.checkGrantUriPermission;
            // there is no uri grants service in this process.
            logPartial("icon-uri", "the URI of a shortcut icon (" + ((InfoItem) item).si.getIcon().getUriString()
                    + ") is not checked against URI grants: there is no uri_grants service here");
        }

        @Override
        public byte[] compressIcon(ShortcutLogic.Item item, int maxDimension, String format, int quality) {
            // ShortcutBitmapSaver.saveBitmapLocked
            ShortcutInfo si = ((InfoItem) item).si;
            Bitmap original = si.getIcon().getBitmap();
            if (original == null) {
                AdapterLog.e(TAG, "Missing icon: " + si.getId());
                return null;
            }
            try {
                Bitmap shrunk = shrinkBitmap(original, maxDimension);
                try (ByteArrayOutputStream out = new ByteArrayOutputStream(64 * 1024)) {
                    if (!shrunk.compress(Bitmap.CompressFormat.valueOf(format), quality, out)) {
                        AdapterLog.e(TAG, "wtf: Unable to compress bitmap");
                    }
                    out.flush();
                    return out.toByteArray();
                } finally {
                    if (shrunk != original) shrunk.recycle();
                }
            } catch (IOException | RuntimeException | OutOfMemoryError e) {
                AdapterLog.e(TAG, "wtf: Unable to write bitmap to file", e);
                return null;
            }
        }

        /** ShortcutService.shrinkBitmap */
        private static Bitmap shrinkBitmap(Bitmap in, int maxSize) {
            final int ow = in.getWidth();
            final int oh = in.getHeight();
            if ((ow <= maxSize) && (oh <= maxSize)) {
                return in;
            }
            final int longerDimension = Math.max(ow, oh);
            final int nw = ow * maxSize / longerDimension;
            final int nh = oh * maxSize / longerDimension;
            final Bitmap scaledBitmap = Bitmap.createBitmap(nw, nh, Bitmap.Config.ARGB_8888);
            final Canvas c = new Canvas(scaledBitmap);
            c.drawBitmap(in, /* src= */ null, new RectF(0, 0, nw, nh), /* paint= */ null);
            return scaledBitmap;
        }

        private static File bitmapDir() {
            String dataDir = requireContext().getApplicationInfo().dataDir;
            return dataDir == null ? null : new File(new File(dataDir, STORE_DIR), BITMAP_DIR);
        }

        @Override
        public String writeIconFile(byte[] bytes) {
            // ShortcutService.openIconFileForWrite + ShortcutBitmapSaver.processPendingItems
            final StrictMode.ThreadPolicy old = StrictMode.allowThreadDiskWrites();
            try {
                return writeIconFileInner(bytes);
            } finally {
                StrictMode.setThreadPolicy(old);
            }
        }

        private String writeIconFileInner(byte[] bytes) {
            File dir = bitmapDir();
            File file = null;
            try {
                if (dir == null || (!dir.isDirectory() && !dir.mkdirs())) {
                    throw new IOException("cannot create " + dir);
                }
                final String baseName = String.valueOf(System.currentTimeMillis());
                for (int suffix = 0; ; suffix++) {
                    final String filename = (suffix == 0 ? baseName : baseName + "_" + suffix) + ".png";
                    file = new File(dir, filename);
                    if (!file.exists()) break;
                }
                try (FileOutputStream out = new FileOutputStream(file)) {
                    out.write(bytes);
                }
                return file.getAbsolutePath();
            } catch (IOException | RuntimeException e) {
                AdapterLog.e(TAG, "Unable to write bitmap to file", e);
                if (file != null && file.exists()) file.delete();
                return null;
            }
        }

        @Override
        public void cleanupDanglingBitmaps(Set<String> used) {
            // ShortcutPackage.cleanupDanglingBitmapFiles
            File dir = bitmapDir();
            File[] files = dir == null ? null : dir.listFiles();
            if (files == null) return;
            for (File f : files) {
                if (f.isFile() && !used.contains(f.getAbsolutePath())) {
                    f.delete();
                }
            }
        }

        @Override
        public String encode(ShortcutLogic.Item item) {
            return ShortcutInfoCodec.encode(((InfoItem) item).si);
        }

        @Override
        public ShortcutLogic.Item decode(String encoded, String packageName, int userId) {
            return new InfoItem(ShortcutInfoCodec.decode(encoded, packageName, userId));
        }

        /**
         * The app's processes share the store: an exclusive FileChannel lock on a sibling lock file, waited for at
         * most ShortcutLogic.STORE_LOCK_WAIT_MS (ShortcutLogic.tryLockStoreFile).  OH freezes background processes;
         * a frozen process of the app holding the lock must not keep this thread -- often the app's main thread --
         * waiting into an ANR.  null (not taken in time, or an I/O error): the call reads the last saved store and
         * does not write (ShortcutLogic.saveIfDirty).
         */
        @Override
        public Object lockStore() {
            final StrictMode.ThreadPolicy old = StrictMode.allowThreadDiskWrites();
            try {
                String dataDir = requireContext().getApplicationInfo().dataDir;
                if (dataDir == null) return null;
                File dir = new File(dataDir, STORE_DIR);
                if (!dir.isDirectory() && !dir.mkdirs()) {
                    throw new IOException("cannot create " + dir);
                }
                final Object[] token = ShortcutLogic.tryLockStoreFile(new File(dir, LOCK_FILE),
                        ShortcutLogic.STORE_LOCK_WAIT_MS);
                if (token == null) {
                    AdapterLog.w(TAG, "[shortcut] store lock not taken within " + ShortcutLogic.STORE_LOCK_WAIT_MS
                            + " ms (another process of the app holds it, possibly frozen, or interrupted):"
                            + " this call does not write the store");
                }
                return token;
            } catch (IOException | RuntimeException e) {
                AdapterLog.w(TAG, "[shortcut] store lock unavailable: " + e);
                return null;
            } finally {
                StrictMode.setThreadPolicy(old);
            }
        }

        @Override
        public void unlockStore(Object token) {
            try {
                ShortcutLogic.releaseStoreFile((Object[]) token);
            } catch (IOException | RuntimeException e) {
                AdapterLog.w(TAG, "[shortcut] store unlock: " + e);
            }
        }

        @Override
        public int myPid() {
            return android.os.Process.myPid();
        }

        @Override
        public void syncDirectory(File dir) {
            if (dir == null) return;
            try {
                java.io.FileDescriptor fd = android.system.Os.open(dir.getPath(), android.system.OsConstants.O_RDONLY, 0);
                try {
                    android.system.Os.fsync(fd);
                } finally {
                    android.system.Os.close(fd);
                }
            } catch (android.system.ErrnoException | RuntimeException e) {
                AdapterLog.w(TAG, "[shortcut] fsync of " + dir + " failed: " + e);
            }
        }

        @Override
        public Object allowDiskIo() {
            // In AOSP the store is read and written by system_server; the app's StrictMode thread
            // policy must not see this process doing it for the service.
            return StrictMode.allowThreadDiskWrites();
        }

        @Override
        public void restoreDiskIo(Object token) {
            StrictMode.setThreadPolicy((StrictMode.ThreadPolicy) token);
        }

        @Override
        public File storeFile() {
            String dataDir = requireContext().getApplicationInfo().dataDir;
            return dataDir == null ? null : new File(new File(dataDir, STORE_DIR), STORE_FILE);
        }

        // ---- ShortcutManifestParser.Env ----

        @Override
        public List<ResolveInfo> mainActivities(String packageName) {
            // ShortcutService.injectGetMainActivities
            return queryActivities(mainActivityIntent(), packageName, null, true);
        }

        @Override
        public ActivityInfo activityInfoWithMetadata(ComponentName activity) {
            // ShortcutService.getActivityInfoWithMetadata (installed only)
            try {
                ActivityInfo ai = requireContext().getPackageManager().getActivityInfo(activity,
                        PACKAGE_MATCH_FLAGS | PackageManager.GET_META_DATA);
                return isInstalled(ai) ? ai : null;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return null;
            }
        }

        @Override
        public PackageManager packageManager() {
            return requireContext().getPackageManager();
        }

        @Override
        public void logPartial(String key, String message) {
            synchronized (mSaid) {
                if (!mSaid.add(key)) return;
            }
            AdapterLog.w(TAG, "[PARTIAL] shortcut S4 - " + message);
        }

        // ---- logging ----

        @Override
        public void logInfo(String message) {
            AdapterLog.i(TAG, message);
        }

        @Override
        public void logWarn(String message) {
            AdapterLog.w(TAG, message);
        }

        @Override
        public void logError(String message, Throwable t) {
            if (t == null) AdapterLog.e(TAG, message); else AdapterLog.e(TAG, message, t);
        }

        @Override
        public void logPartial(String message) {
            AdapterLog.w(TAG, message);
        }

        // ---- ShortcutService.queryActivities ----

        private static Intent mainActivityIntent() {
            final Intent intent = new Intent(Intent.ACTION_MAIN);
            intent.addCategory(Intent.CATEGORY_LAUNCHER);
            return intent;
        }

        private static List<ResolveInfo> queryActivities(Intent baseIntent, String packageName,
                ComponentName activity, boolean exportedOnly) {
            baseIntent.setPackage(packageName);
            if (activity != null) {
                baseIntent.setComponent(activity);
            }
            return queryActivities(baseIntent, exportedOnly);
        }

        private static List<ResolveInfo> queryActivities(Intent intent, boolean exportedOnly) {
            final PackageManager pm = requireContext().getPackageManager();
            final List<ResolveInfo> resolved;
            try {
                resolved = pm.queryIntentActivities(intent, PACKAGE_MATCH_FLAGS | PackageManager.MATCH_DISABLED_COMPONENTS);
            } catch (RuntimeException e) {
                // In system_server this query does not fail; here a PackageManager adapter fault is
                // logged and answered as "no such activity".
                AdapterLog.e(TAG, "[shortcut] queryIntentActivities(" + intent + ") failed", e);
                return new ArrayList<>(0);
            }
            if (resolved == null || resolved.size() == 0) {
                return new ArrayList<>(0);
            }
            final List<ResolveInfo> out = new ArrayList<>(resolved);
            out.removeIf(ri -> !isInstalled(ri.activityInfo));
            out.removeIf(ri -> !isSystem(ri.activityInfo) && !isEnabled(pm, ri.activityInfo));
            if (exportedOnly) {
                out.removeIf(ri -> !ri.activityInfo.exported);
            }
            return out;
        }

        private static boolean isInstalled(ActivityInfo ai) {
            return ai != null && ai.applicationInfo != null
                    && (ai.applicationInfo.flags & ApplicationInfo.FLAG_INSTALLED) != 0;
        }

        private static boolean isSystem(ActivityInfo ai) {
            return ai != null && ai.applicationInfo != null && (ai.applicationInfo.flags & SYSTEM_APP_MASK) != 0;
        }

        /** ShortcutService.isEnabled(ActivityInfo, userId) */
        private static boolean isEnabled(PackageManager pm, ActivityInfo ai) {
            if (ai == null) return false;
            final int enabledFlag;
            try {
                enabledFlag = pm.getComponentEnabledSetting(ai.getComponentName());
            } catch (IllegalArgumentException e) {
                AdapterLog.w(TAG, "Failed to get component enabled setting of " + ai.getComponentName(), e);
                return false;
            }
            return (enabledFlag == PackageManager.COMPONENT_ENABLED_STATE_DEFAULT && ai.enabled)
                    || enabledFlag == PackageManager.COMPONENT_ENABLED_STATE_ENABLED;
        }
    }
}
