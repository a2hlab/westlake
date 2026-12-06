package adapter.launcherapps;

import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.app.ActivityOptions;
import android.app.ActivityThread;
import android.app.Application;
import android.app.IApplicationThread;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Intent;
import android.content.IntentSender;
import android.content.pm.ActivityInfo;
import android.content.pm.AppLaunchInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.IOnAppsChangedListener;
import android.content.pm.IPackageInstallerCallback;
import android.content.pm.IShortcutChangeCallback;
import android.content.pm.ILauncherApps;
import android.content.pm.IncrementalStatesInfo;
import android.content.pm.LauncherActivityInfoInternal;
import android.content.pm.LauncherApps;
import android.content.pm.LauncherUserInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.ParceledListSlice;
import android.content.pm.PermissionInfo;
import android.content.pm.ResolveInfo;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutQueryWrapper;
import android.graphics.Rect;
import android.net.Uri;
import android.os.Bundle;
import android.os.IBinder;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.RemoteCallbackList;
import android.os.RemoteException;
import android.os.UserHandle;
import android.provider.Settings;
import android.window.IDumpCallback;

import adapter.activity.ActivityTaskManagerAdapter;
import adapter.activity.IntentWantConverter;
import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import com.android.internal.util.Preconditions;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * AOSP 17 LauncherAppsService (LauncherAppsImpl) answers for an ordinary third-party app that is not the default
 * home, on this product: one Android user (the caller's own), no profiles (managed, private or hidden), no Android
 * device owner, no archived or suspended package, and no Android HOME role holder (the home screen is OH's).
 *
 * SystemServer starts LauncherAppsService unconditionally and LauncherApps' constructor takes the binder with the
 * non-throwing ServiceManager.getService("launcherapps"), so without the route every LauncherApps method NPE'd on a
 * null mService (ginlemon.flowerfree: registerCallback in Application.onCreate).
 *
 * The caller is this app process: its uid, pid and user (AOSP's service sees them for every call), never the identity
 * of a Binder call it is serving.  Package, activity and application answers come from PackageManagerAdapter for the
 * caller's user, as LauncherAppsImpl asks PackageManagerInternal.
 *
 * [PARTIAL]
 * - Package visibility: AOSP filters every PackageManagerInternal answer by the caller's visibility (AppsFilter,
 *   <queries>).  A query across packages walks a fixed candidate list (candidatePackages: this app, then the bundles
 *   OH BMS lists, which needs ohos.permission.GET_BUNDLE_INFO, the peer of QUERY_ALL_PACKAGES); <queries> and the
 *   other AOSP grants of visibility are not modelled.  A query naming a package is not filtered (PackageManagerAdapter
 *   answers for any package it can find).
 * - The app-changed listeners are kept in a process-local RemoteCallbackList and never called.  No faithful package
 *   change source reaches the app process: adapter.event.PACKAGE_* (published by the adapter's installer hook) can be
 *   published by any app, so it is not authenticated; BMS's usual.event.PACKAGE_ADDED / REMOVED / CHANGED are system
 *   common events (CES lets only a system app or subsystem publish them), but CES delivers them to a normal app only
 *   for its own bundle; and the app's own setComponentEnabledSetting writes (process-local, ComponentEnabledPolicy)
 *   emit no event at all.  Follow-up: a faithful package-change source.  The dump callbacks are kept and never
 *   called (no dump here).
 * - A query across packages without a BMS catalogue (no answer: BMS unreachable, or its false -- a refusal, no match
 *   or a failed transaction, which the bool cannot tell apart -- or an answer that is not a clean list of abilities)
 *   lists this app's own package only and says so at WARN ([PARTIAL] ...): AOSP has no such state, and throwing would
 *   crash a launcher at startup.
 * - Start permission: an Android target's android:permission is checked as ActivityTaskSupervisor does
 *   (checkStartAnyActivityPermission); the app-op of a held permission and the visibility fallback are not
 *   modelled.  A permission an app defines is read from the protected package's own parsed manifest only (another
 *   package's definition is not found: not held); a signing lineage and app-defined dangerous permissions are not
 *   modelled (not held).  A target whose manifest this process cannot read is started only when BMS's record marks it
 *   OH-native, else refused (resolveStartTarget).  The adapter's general activity-start path
 *   (ActivityTaskManagerAdapter) does not check the target's Android permission at all (pre-existing; OH's ability
 *   record has no Android permission).
 * - The multi-instance property (supportsMultiInstance) is read through PackageManagerAdapter.getPropertyAsUser,
 *   which knows no manifest <property>: false.
 * - getLauncherUserInfo answers null and getPreInstalledSystemPackages an empty list for the caller's user: this
 *   product's user service has no user type, serial number or system-package allowlist to report.
 * - getAppMarketActivityIntent answers null: AOSP builds an IntentSender of a PendingIntent the system creates,
 *   which this process cannot create.
 * - setArchiveCompatibilityOptions is accepted and not recorded (no app-op store for the two archive ops; no
 *   archived package exists for them to affect).
 * - Callers AOSP would serve past its checks (an INTERACT_ACROSS_USERS_FULL holder naming another user, an
 *   ACCESS_SHORTCUTS holder, a START_TASKS_FROM_RECENTS holder, an ACCESS_HIDDEN_PROFILES_FULL holder) need state
 *   this product does not have (another user, the shortcut service's launcher view, a system PendingIntent): they
 *   get a deferred SecurityException with a WARN, never a fake answer.  An ordinary app holds none of these.
 *
 * Release flags (AOSP 17 cp2a, pinned by the host test): android.multiuser disable_private_space_items_on_home,
 * enable_permission_to_access_hidden_profiles, add_launcher_user_config and android.content.pm archiving are
 * ENABLED; android.security app_lock_apis and android.content.pm app_lock_shortcut_removal are not set, so DISABLED
 * (getAppLockInfoFlag is 0 and no app-locked activity is removed).
 *
 * Pre-existing gaps of PackageManagerAdapter this service meets (not changed here): getInstalledApplications
 * answers null and getPackageInstaller answers null (so the stock client's unregisterPackageInstallerSessionCallback
 * fails with "installer cannot be null", and registerPackageInstallerCallback keeps nothing).
 *
 * Locking: no lock of this class is held while calling out (package lookups, permission checks, activity starts).
 * add / removeOnAppsChangedListener hold the listener list's monitor around its unregister + register, as
 * LauncherAppsImpl holds mListeners; RemoteCallbackList calls the listener's asBinder() and linkToDeath under its own
 * monitor, as in AOSP.  The listener is LauncherApps' in-process IOnAppsChangedListener.Stub (asBinder is itself,
 * linkToDeath a local no-op).
 */
public final class LauncherAppsAdapter extends ILauncherApps.Stub implements ILauncherApps {
    private static final String TAG = "OH_LauncherApps";

    private static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";
    private static final String ACCESS_SHORTCUTS = "android.permission.ACCESS_SHORTCUTS";
    private static final String START_TASKS_FROM_RECENTS = "android.permission.START_TASKS_FROM_RECENTS";
    private static final String READ_FRAME_BUFFER = "android.permission.READ_FRAME_BUFFER";
    private static final String ACCESS_HIDDEN_PROFILES_FULL = "android.permission.ACCESS_HIDDEN_PROFILES_FULL";
    private static final String ACCESS_HIDDEN_PROFILES = "android.permission.ACCESS_HIDDEN_PROFILES";
    private static final String START_ANY_ACTIVITY = "android.permission.START_ANY_ACTIVITY";

    /** LauncherAppsService.PS_SETTINGS_INTENT. */
    private static final String PS_SETTINGS_INTENT = "com.android.settings.action.OPEN_PRIVATE_SPACE_SETTINGS";
    /** WindowManager.PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI. */
    private static final String PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI =
            "android.window.PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI";

    /** The OH action of an Android MAIN/LAUNCHER ability (IntentWantConverter's ACTION_MAIN; the APK installer). */
    private static final String OH_ACTION_HOME = "ohos.want.action.home";
    /** ACTION_CREATE_SHORTCUT has no OH form: the installer keeps an Android filter's action verbatim. */
    private static final String OH_ACTION_CREATE_SHORTCUT = "android.intent.action.CREATE_SHORTCUT";

    private static final long DIRECT_BOOT = PackageManager.MATCH_DIRECT_BOOT_AWARE
            | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
    /** verifyCallingPackage's isSameApp flags. */
    private static final long VERIFY_FLAGS = DIRECT_BOOT | PackageManager.MATCH_UNINSTALLED_PACKAGES;

    private static final String SHORTCUT_SERVICE = "the Android shortcut service";
    private static final String ANOTHER_USER = "another Android user";
    private static final String SYSTEM_PENDING_INTENT = "a PendingIntent created by the system";

    private static final AdapterLog.RoutedKey ROUTED_ADD_LISTENER =
            AdapterLog.routedKey("launcherapps", "addOnAppsChangedListener", "DEFAULT");
    private static final AdapterLog.RoutedKey ROUTED_ACTIVITIES =
            AdapterLog.routedKey("launcherapps", "getLauncherActivities", "DEFAULT");

    private static final class Instance {
        static final LauncherAppsAdapter SERVICE = new LauncherAppsAdapter();
    }

    public static LauncherAppsAdapter getInstance() {
        return Instance.SERVICE;
    }

    /** LauncherAppsService.BroadcastCookie: who registered a listener. */
    static final class BroadcastCookie {
        final UserHandle user;
        final String packageName;
        final int callingUid;
        final int callingPid;

        BroadcastCookie(UserHandle userHandle, String packageName, int callingPid, int callingUid) {
            this.user = userHandle;
            this.packageName = packageName;
            this.callingUid = callingUid;
            this.callingPid = callingPid;
        }
    }

    /** LauncherAppsImpl.mListeners; its monitor is the lock AOSP holds (see the class comment). */
    private final RemoteCallbackList<IOnAppsChangedListener> mListeners = new RemoteCallbackList<>();
    /** LauncherAppsImpl.mDumpCallbacks (no dump runs here). */
    private final RemoteCallbackList<IDumpCallback> mDumpCallbacks = new RemoteCallbackList<>();

    private LauncherAppsAdapter() {
        AdapterLog.partial(TAG, "LauncherApps: visibility by OH GET_BUNDLE_INFO only; listeners never called;"
                + " one user, no profiles");
    }

    // ------------------------------------------------------------------ caller facts

    /** The calling uid AOSP's service sees: this app process (never the identity of a call it is serving). */
    private static int callingUid() {
        return Process.myUid();
    }

    private static int callingPid() {
        return Process.myPid();
    }

    /** UserHandle.getUserId(Binder.getCallingUid()). */
    private static int callingUserId() {
        return UserHandle.getUserId(callingUid());
    }

    /**
     * Context.checkPermission(permission, pid, uid) of the system server, for this process (another uid's
     * permissions are not known here and count as not held).
     *
     * AOSP keeps permission state only for the permissions an app requests (AppIdPermissionPolicy
     * .trimPermissionStates clears the rest), so an unrequested permission is never granted.  The requested list is
     * this package's parsed <uses-permission> list; an unparsed manifest grants nothing.  A requested framework
     * permission whose base protection is normal is granted at install.  PackageManagerAdapter.checkPermission is
     * not used: its OH fallback answers granted for any installed bundle.  Any other requested permission needs
     * every OH permission it maps to, verified for this process; unmapped and pseudo mappings are denied, so the
     * signature / role / recents permissions this service asks for are never granted to an ordinary app.
     */
    private static boolean checkPermission(String permission, int pid, int uid) {
        return checkPermission(permission, pid, uid, null);
    }

    /**
     * checkPermission, also for a permission an app defines (not in the framework's manifest): its definition is
     * looked up only in the parsed manifest of the package it protects (definer, when there is one) and granted by
     * AppIdPermissionPolicy's rule (see appDefinedPermission).  [PARTIAL] AOSP finds the definition in whichever
     * installed package owns the permission; only the protected package's own <permission> is read here, so a
     * permission another package defines is not held.
     */
    private static boolean checkPermission(String permission, int pid, int uid, String definer) {
        if (uid != Process.myUid()) {
            return false;
        }
        String own = ActivityThread.currentPackageName();
        List<String> requested = own == null ? null : AndroidPackageResolver.requestedPermissions(own);
        if (requested == null || !requested.contains(permission)) {
            return false;
        }
        Integer level = AndroidPackageResolver.frameworkPermissionLevels().get(permission);
        if (level == null) {
            return appDefinedPermission(permission, own, definer);
        }
        if ((level & PermissionInfo.PROTECTION_MASK_BASE) == PermissionInfo.PROTECTION_NORMAL) {
            return true;
        }
        String[] mapped = PermissionMapper.mapToOHAll(permission);
        if (mapped.length == 0) {
            return false;
        }
        for (String oh : mapped) {
            if (PermissionMapper.isPseudo(oh)
                    || AppOpsManagerAdapter.verifyOhPermission(uid, null, oh) != PERMISSION_GRANTED) {
                return false;
            }
        }
        return true;
    }

    /**
     * AppIdPermissionPolicy for a requested permission an app defines.  Normal: granted at install
     * (INSTALL_GRANTED).  Signature: granted when the requester's signing certificates match the defining package's
     * (shouldGrantPermissionBySignature); checked here as both packages having no signing lineage and
     * checkSignatures answering SIGNATURE_MATCH (the same signer set).  [PARTIAL] A lineage (rotated keys with the
     * PERMISSION capability) is not modelled, so either package having one is denied.  An app is never signed with the
     * platform key here (R-ADP-062).  Dangerous: [PARTIAL] no runtime grant source for an app-defined permission, so
     * denied.  Anything else (internal, a missing definition: AOSP marks it INSTALL_REVOKED) is not granted.
     *
     * The definition is the protected package's own (definer) or none.  The requesting app's manifest never stands in
     * for it: AOSP refuses to install a package that redeclares a permission another signer owns
     * (InstallPackageHelper: INSTALL_FAILED_DUPLICATE_PERMISSION), so in AOSP an app cannot grant itself another
     * package's permission by declaring it; OH's installer has no such check, so this app's own declaration proves
     * nothing.
     */
    private static boolean appDefinedPermission(String permission, String own, String definer) {
        if (definer == null) {
            return false;
        }
        final int userId = callingUserId();
        PackageInfo pi = pm().getPackageInfo(definer, PackageManager.GET_PERMISSIONS, userId);
        PermissionInfo definition = null;
        if (pi != null && pi.permissions != null) {
            for (PermissionInfo p : pi.permissions) {
                if (permission.equals(p.name)) {
                    definition = p;
                    break;
                }
            }
        }
        if (definition == null) {
            return false;
        }
        final int base = definition.protectionLevel & PermissionInfo.PROTECTION_MASK_BASE;
        if (base == PermissionInfo.PROTECTION_NORMAL) {
            return true;
        }
        if (base == PermissionInfo.PROTECTION_SIGNATURE) {
            return signedAlike(definer, own, userId);
        }
        if (base == PermissionInfo.PROTECTION_DANGEROUS) {
            AdapterLog.partial(TAG, "app-defined dangerous permission " + permission + ": no runtime grant source"
                    + " -> not held");
        }
        return false;
    }

    /** The two packages have the same signer set and no signing lineage (see appDefinedPermission). */
    private static boolean signedAlike(String definer, String own, int userId) {
        if (definer.equals(own)) {
            return true;
        }
        PackageInfo d = pm().getPackageInfo(definer, PackageManager.GET_SIGNING_CERTIFICATES, userId);
        PackageInfo o = pm().getPackageInfo(own, PackageManager.GET_SIGNING_CERTIFICATES, userId);
        if (d == null || o == null || d.signingInfo == null || o.signingInfo == null) {
            return false;
        }
        if (d.signingInfo.hasPastSigningCertificates() || o.signingInfo.hasPastSigningCertificates()) {
            AdapterLog.partial(TAG, "signature permission of " + definer + ": a signing lineage is not modelled"
                    + " -> not held");
            return false;
        }
        return pm().checkSignatures(definer, own, userId) == PackageManager.SIGNATURE_MATCH;
    }

    /**
     * PackageManagerInternal.isSameApp(packageName, flags, callingUid, userId): the package's uid in the caller's
     * user is the caller's app.
     */
    private static boolean isSameApp(String packageName, long flags, int uid) {
        if (packageName == null) {
            return false;
        }
        // This process's own package is the caller's app without asking BMS: a transient BMS failure (-1) must not
        // turn the app's own package into a mismatch.  Another package is looked up; no uid for it (not installed,
        // or BMS unreachable) is AOSP's answer for a package that does not exist for the uid: not the same app.
        if (uid == Process.myUid() && packageName.equals(ActivityThread.currentPackageName())) {
            return true;
        }
        int pkgUid = PackageManagerAdapter.getInstance().getPackageUid(packageName, flags, UserHandle.getUserId(uid));
        return UserHandle.isSameApp(pkgUid, uid);
    }

    /** LauncherAppsImpl.verifyCallingPackage. */
    private static void verifyCallingPackage(String callingPackage) {
        verifyCallingPackage(callingPackage, callingUid());
    }

    private static void verifyCallingPackage(String callingPackage, int callerUid) {
        if (!isSameApp(callingPackage, VERIFY_FLAGS, callerUid)) {
            throw new SecurityException("Calling package name mismatch");
        }
    }

    /**
     * LauncherAppsImpl.canAccessProfile.  The caller's own user: true.  Another user: an INTERACT_ACROSS_USERS_FULL
     * holder is deferred (AOSP would serve a user this product does not have); otherwise the caller is the main user
     * (not a profile), no hidden profile exists (UserManagerInternal.getUserProperties is null for a user that does not
     * exist), and isProfileAccessible answers false for a target user that does not exist, logging it.
     */
    private static boolean canAccessProfile(int targetUserId, String message) {
        int callingUserId = callingUserId();
        if (targetUserId == callingUserId) {
            return true;
        }
        if (checkPermission(INTERACT_ACROSS_USERS_FULL, callingPid(), callingUid())) {
            throw deferred(message + " for user " + targetUserId, ANOTHER_USER);
        }
        AdapterLog.w(TAG, message + " for disabled profile " + targetUserId + " from " + callingUserId);
        return false;
    }

    /** UserManagerInternal.isUserUnlocked: the caller's user is unlocked; no other user exists. */
    private static boolean isUserUnlocked(int userId) {
        return userId == callingUserId();
    }

    /**
     * ShortcutService.areShortcutsSupportedOnHomeScreen (disable_private_space_items_on_home ENABLED):
     * !getUserProperties(userId).areItemsRestrictedOnHomeScreen().  The caller's user restricts nothing; a user that
     * does not exist has no UserProperties, which AOSP dereferences.
     */
    private static boolean areShortcutsSupportedOnHomeScreen(int userId) {
        if (userId != callingUserId()) {
            throw new NullPointerException("Attempt to invoke virtual method 'boolean android.content.pm"
                    + ".UserProperties.areItemsRestrictedOnHomeScreen()' on a null object reference");
        }
        return true;
    }

    /**
     * RoleManager's ROLE_HOME holder (ShortcutService.getDefaultLauncher, canAccessHiddenProfile): none.  The home
     * screen here is the OH launcher, which is not an Android package (as ShortcutServiceAdapter answers).
     */
    private static String homeRoleHolder() {
        return null;
    }

    /**
     * ShortcutService.hasShortcutHostPermission: ACCESS_SHORTCUTS or a host package (canSeeAnyPinnedShortcut; host
     * packages are set by the system only, none here), else the caller is the default launcher
     * (hasShortcutHostPermissionInner: the user is unlocked; getDefaultLauncher is the HOME role holder).
     */
    private static boolean hasShortcutHostPermission(String callingPackage, int callingPid, int callingUid) {
        if (checkPermission(ACCESS_SHORTCUTS, callingPid, callingUid)) {
            return true;
        }
        String defaultLauncher = homeRoleHolder();
        if (defaultLauncher != null) {
            return defaultLauncher.equals(callingPackage);
        }
        AdapterLog.w(TAG, "Default launcher not found. userId=" + UserHandle.getUserId(callingUid));
        return false;
    }

    /** LauncherAppsImpl.ensureShortcutPermission. */
    private static void ensureShortcutPermission(String callingPackage) {
        ensureShortcutPermission(callingUid(), callingPid(), callingPackage);
    }

    private static void ensureShortcutPermission(int callerUid, int callerPid, String callingPackage) {
        verifyCallingPackage(callingPackage, callerUid);
        if (!hasShortcutHostPermission(callingPackage, callerPid, callerUid)) {
            throw new SecurityException("Caller can't access shortcut information");
        }
    }

    /** LauncherAppsImpl.ensureStrictAccessShortcutsPermission. */
    private static void ensureStrictAccessShortcutsPermission(String callingPackage) {
        verifyCallingPackage(callingPackage);
        if (!checkPermission(ACCESS_SHORTCUTS, callingPid(), callingUid())) {
            throw new SecurityException("Caller can't access shortcut information");
        }
    }

    /**
     * LauncherAppsImpl.canAccessHiddenProfile (enable_permission_to_access_hidden_profiles ENABLED): this app's own
     * package exists; ACCESS_HIDDEN_PROFILES_FULL; the DeviceConfig switch keeps its default (non-system apps are
     * not forbidden); then the caller must hold the HOME role (none here) and ACCESS_HIDDEN_PROFILES.
     */
    private static boolean canAccessHiddenProfile(int callingUid, int callingPid) {
        if (checkPermission(ACCESS_HIDDEN_PROFILES_FULL, callingPid, callingUid)) {
            return true;
        }
        String home = homeRoleHolder();
        if (home == null || !home.equals(ActivityThread.currentPackageName())) {
            return false;
        }
        return checkPermission(ACCESS_HIDDEN_PROFILES, callingPid, callingUid);
    }

    /**
     * A caller AOSP would serve past its checks needs state this product does not have: deferred with a WARN, never
     * a fake answer.
     */
    private static SecurityException deferred(String operation, String what) {
        String message = operation + " requires " + what;
        AdapterLog.deferred(TAG, message);
        return new SecurityException(message);
    }

    // ------------------------------------------------------------------ package queries

    private static PackageManagerAdapter pm() {
        return PackageManagerAdapter.getInstance();
    }

    /**
     * PackageManagerInternal.getIncrementalStatesInfo for an installed package (the caller has its ApplicationInfo).
     * Nothing is installed incrementally here, so an installed package is fully loaded: InstallPackageHelper sets
     * loading progress 1 for a non-incremental install, and no completion time is set.
     */
    private static IncrementalStatesInfo getIncrementalStatesInfo() {
        return new IncrementalStatesInfo(false /* isLoading */, 1f /* progress */, 0 /* loadingCompletedTime */);
    }

    /**
     * The ActivityInfo of an entry with its ApplicationInfo, as PackageInfoUtils.generateActivityInfo always gives it:
     * the package's ApplicationInfo from PackageManagerAdapter with the query's flags.  An OH-native ability comes back
     * from BMS without one (PackageInfoBuilder.resolveInfosFromAbilityInfos); it gets the package's.  null when the
     * package has no ApplicationInfo (not installed any more): AOSP generates no ActivityInfo without one, and
     * getIncrementalStatesInfo answers null for such a package.
     */
    private static ActivityInfo withApplicationInfo(ActivityInfo activityInfo, long flags, int userId) {
        ApplicationInfo app = pm().getApplicationInfo(activityInfo.packageName, flags, userId);
        if (app == null) {
            return null;
        }
        if (activityInfo.applicationInfo == null) {
            activityInfo.applicationInfo = app;
        }
        return activityInfo;
    }

    /** LauncherAppsImpl.supportsMultiInstance over PackageManagerAdapter.getPropertyAsUser ([PARTIAL]: no properties). */
    static boolean supportsMultiInstance(ComponentName component, int userId) {
        try {
            // Try to get the property for the component
            return pm().getPropertyAsUser(PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI, component.getPackageName(),
                    component.getClassName(), userId).getBoolean();
        } catch (Exception e) {
            try {
                // Fallback to the property for the app
                return pm().getPropertyAsUser(PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI, component.getPackageName(),
                        null, userId).getBoolean();
            } catch (Exception e2) {
                return false;
            }
        }
    }

    /**
     * LauncherAppsImpl.queryIntentLauncherActivities.  The intents built here carry no data Uri, so
     * resolveTypeIfNeeded is their explicit type.
     */
    private static List<LauncherActivityInfoInternal> queryIntentLauncherActivities(Intent intent, UserHandle user) {
        final List<ResolveInfo> apps = pm().queryIntentActivities(intent, intent.getType(), DIRECT_BOOT,
                user.getIdentifier()).getList();
        final int numResolveInfos = apps.size();
        List<LauncherActivityInfoInternal> results = new ArrayList<>();
        for (int i = 0; i < numResolveInfos; i++) {
            final ResolveInfo ri = apps.get(i);
            final String packageName = ri.activityInfo.packageName;
            if (packageName == null) {
                // should not happen
                continue;
            }
            final ActivityInfo activityInfo = withApplicationInfo(ri.activityInfo, DIRECT_BOOT, user.getIdentifier());
            if (activityInfo == null) {
                // package doesn't exist any more; should not happen
                continue;
            }
            results.add(new LauncherActivityInfoInternal(activityInfo, getIncrementalStatesInfo(), user,
                    supportsMultiInstance(activityInfo.getComponentName(), user.getIdentifier())));
        }
        return results;
    }

    /**
     * LauncherAppsImpl.queryActivitiesForUser.  An intent that names no package is answered package by package over
     * candidatePackages (see there), each through the same query naming that package, so the answer does not depend
     * on which packages this process happened to parse before.
     */
    private static ParceledListSlice<LauncherActivityInfoInternal> queryActivitiesForUser(String callingPackage,
            Intent intent, String ohAction, UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "Cannot retrieve activities")) {
            return null;
        }
        if (intent.getPackage() != null) {
            return new ParceledListSlice<>(queryIntentLauncherActivities(intent, user));
        }
        List<LauncherActivityInfoInternal> results = new ArrayList<>();
        for (String packageName : candidatePackages(ohAction, user)) {
            results.addAll(queryIntentLauncherActivities(new Intent(intent).setPackage(packageName), user));
        }
        return new ParceledListSlice<>(results);
    }

    /**
     * The packages a query across packages can answer from, in a fixed order: this app's own package (an app always
     * sees itself), then the bundles OH BMS lists for the OH form of the action
     * (PackageManagerAdapter.queryActivityPackagesFromBms).  The APK installer gives an Android activity's ability the
     * actions of its intent filters verbatim, and a MAIN/LAUNCHER one also ohos.want.action.home (the OH launcher's
     * action, which IntentWantConverter maps ACTION_MAIN to), so BMS lists every installed Android app with such an
     * activity, whatever its run-time component state, and every OH app with a launcher ability.  [PARTIAL]
     * Visibility: BMS lists another bundle only to a caller holding ohos.permission.GET_BUNDLE_INFO, which the
     * installer grants for QUERY_ALL_PACKAGES; AOSP's other grants of visibility (<queries> intents and packages,
     * force-queryable and interacting packages) are not modelled, so without QUERY_ALL_PACKAGES only the app's own
     * package is listed.  [PARTIAL] Without a catalogue (queryActivityPackagesFromBms answers null: BMS unreachable,
     * its false -- a refusal, no match or a failed transaction, which the bool cannot tell apart -- or a malformed
     * answer) the list is the app's own package, said at WARN.
     */
    private static List<String> candidatePackages(String ohAction, UserHandle user) {
        List<String> packages = new ArrayList<>();
        String own = ActivityThread.currentPackageName();
        if (own != null) {
            packages.add(own);
        }
        List<String> listed = pm().queryActivityPackagesFromBms(ohAction, DIRECT_BOOT, user.getIdentifier());
        if (listed == null) {
            // [PARTIAL] No catalogue (BMS unreachable, refused or failed, or an answer that is not a clean list): AOSP
            // has no such state, and throwing would crash a launcher at startup, so the list is this app's own
            // package, said at WARN.
            AdapterLog.w(TAG, "[PARTIAL] " + ohAction + ": no BMS catalogue (unavailable, refused, failed or malformed);"
                    + " the list is incomplete: this app's own package only");
            return packages;
        }
        for (String packageName : listed) {
            if (!packages.contains(packageName)) {
                packages.add(packageName);
            }
        }
        return packages;
    }

    /** Settings.Global.SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED (default 1), read as the system reads it. */
    private static int showHiddenLauncherIconApps() {
        Application app = ActivityThread.currentApplication();
        if (app == null) {
            return 1;
        }
        return Settings.Global.getInt(app.getContentResolver(), Settings.Global.SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED,
                1);
    }

    // ------------------------------------------------------------------ listeners

    @Override
    public void addOnAppsChangedListener(String callingPackage, IOnAppsChangedListener listener) {
        verifyCallingPackage(callingPackage);
        int count;
        synchronized (mListeners) {
            // AOSP starts watching package broadcasts with the first listener; [PARTIAL] nothing is relayed here.
            mListeners.unregister(listener);
            mListeners.register(listener, new BroadcastCookie(UserHandle.of(callingUserId()), callingPackage,
                    callingPid(), callingUid()));
            count = mListeners.getRegisteredCallbackCount();
        }
        // [PARTIAL] AOSP starts watching package broadcasts here; nothing is relayed (class comment).
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_ADD_LISTENER);
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "list", count)
                    .token(AdapterLog.RoutedField.BRANCH, "PROCESS_LOCAL").emit();
        }
    }

    @Override
    public void removeOnAppsChangedListener(IOnAppsChangedListener listener) {
        synchronized (mListeners) {
            mListeners.unregister(listener);
        }
    }

    @Override
    public void registerPackageInstallerCallback(String callingPackage, IPackageInstallerCallback callback) {
        verifyCallingPackage(callingPackage);
        // PackageInstallerService.registerCallback keeps the callback until the client unregisters it through
        // IPackageInstaller.unregisterCallback.  [PARTIAL] No Android package installer exists here
        // (PackageManagerAdapter.getPackageInstaller() answers null, a pre-existing gap): no session and so no session
        // event exists, and the client's unregisterPackageInstallerSessionCallback cannot reach this process (it
        // fails in getPackageInstaller() with "installer cannot be null").  So nothing is kept: a callback the
        // client could never remove would only be retained for the life of the process.
        Objects.requireNonNull(callback);
    }

    @Override
    public ParceledListSlice getAllSessions(String callingPackage) {
        verifyCallingPackage(callingPackage);
        // The caller's user and its profiles (none): PackageInstallerService.getAllSessions.  No Android
        // package-installer session exists on this product (PackageManagerAdapter.getPackageInstaller() is null;
        // OH installs are not Android sessions), so there is none to filter.
        return new ParceledListSlice<PackageInstaller.SessionInfo>(new ArrayList<>());
    }

    @Override
    public List<UserHandle> getUserProfiles() {
        // getProfileIdsExcludingHidden or getProfileIds (canAccessHiddenProfile): either way the caller's user only,
        // as no profile exists.
        final List<UserHandle> result = new ArrayList<>(1);
        result.add(UserHandle.of(callingUserId()));
        return result;
    }

    // ------------------------------------------------------------------ activities

    @Override
    public ParceledListSlice getLauncherActivities(String callingPackage, String packageName, UserHandle user) {
        ParceledListSlice<LauncherActivityInfoInternal> result = getLauncherActivitiesInner(callingPackage,
                packageName, user);
        if (result != null) {
            AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_ACTIVITIES);
            if (ev != null) {
                ev.size(AdapterLog.RoutedField.RESULT, "list", result.getList().size())
                        .token(AdapterLog.RoutedField.BRANCH, packageName == null ? "ALL_PACKAGES" : "ONE_PACKAGE")
                        .emit();
            }
        }
        return result;
    }

    private ParceledListSlice<LauncherActivityInfoInternal> getLauncherActivitiesInner(String callingPackage,
            String packageName, UserHandle user) {
        ParceledListSlice<LauncherActivityInfoInternal> launcherActivities = queryActivitiesForUser(callingPackage,
                new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setPackage(packageName),
                OH_ACTION_HOME, user);
        // isArchivingEnabled(): no package is archived here, so getActivitiesForArchivedApp adds nothing.
        if (showHiddenLauncherIconApps() == 0) {
            return launcherActivities;
        }
        if (launcherActivities == null) {
            // Cannot access profile, so we don't even return any hidden apps.
            return null;
        }
        // The user is not a managed profile and the device has no device owner (DevicePolicyManagerAdapter).
        final ArrayList<LauncherActivityInfoInternal> result = new ArrayList<>(launcherActivities.getList());
        if (packageName != null) {
            // If this hidden app should not be shown, return the original list.
            // Otherwise, inject hidden activity that forwards user to app details page.
            if (result.size() > 0) {
                return launcherActivities;
            }
            final ApplicationInfo appInfo = pm().getApplicationInfo(packageName, 0 /* getAppLockInfoFlag */,
                    user.getIdentifier());
            if (shouldShowSyntheticActivity(user, appInfo)) {
                LauncherActivityInfoInternal info = getHiddenAppActivityInfo(packageName, user);
                if (info != null) {
                    result.add(info);
                }
            }
            return new ParceledListSlice<>(result);
        }
        // The installed applications: the same candidates the query walked.  An app that gets a synthetic activity
        // has a launcher activity enabled in its manifest, so BMS lists it (the installer gives that ability the
        // OH launcher action whatever its run-time state); others are left out by shouldShowSyntheticActivity anyway.
        final HashSet<String> visiblePackages = new HashSet<>();
        for (LauncherActivityInfoInternal info : result) {
            visiblePackages.add(info.getActivityInfo().packageName);
        }
        for (String candidate : candidatePackages(OH_ACTION_HOME, user)) {
            if (!visiblePackages.contains(candidate)) {
                ApplicationInfo applicationInfo = pm().getApplicationInfo(candidate, 0 /* getAppLockInfoFlag */,
                        user.getIdentifier());
                if (!shouldShowSyntheticActivity(user, applicationInfo)) {
                    continue;
                }
                LauncherActivityInfoInternal info = getHiddenAppActivityInfo(candidate, user);
                if (info != null) {
                    result.add(info);
                }
            }
        }
        return new ParceledListSlice<>(result);
    }

    /** LauncherAppsImpl.shouldShowSyntheticActivity. */
    private static boolean shouldShowSyntheticActivity(UserHandle user, ApplicationInfo appInfo) {
        if (appInfo == null || appInfo.isSystemApp() || appInfo.isUpdatedSystemApp()) {
            return false;
        }
        // isManagedProfileAdmin: no managed profile exists.
        // mPackageManagerInternal.getPackage: the Android package (an APK this process can parse); an OH-native
        // bundle has none.
        if (!AndroidPackageResolver.canResolve(appInfo.packageName)) {
            return false;
        }
        // If app does not have any default enabled launcher activity or any permissions,
        // the app can legitimately have no icon so we do not show the synthetic activity.
        return requestsPermissions(appInfo.packageName) && hasDefaultEnableLauncherActivity(appInfo.packageName);
    }

    private static boolean requestsPermissions(String packageName) {
        List<String> requested = AndroidPackageResolver.requestedPermissions(packageName);
        return requested != null && !requested.isEmpty();
    }

    private static boolean hasDefaultEnableLauncherActivity(String packageName) {
        final Intent matchIntent = new Intent(Intent.ACTION_MAIN);
        matchIntent.addCategory(Intent.CATEGORY_LAUNCHER);
        matchIntent.setPackage(packageName);
        final List<ResolveInfo> infoList = pm().queryIntentActivities(matchIntent, matchIntent.getType(),
                PackageManager.MATCH_DISABLED_COMPONENTS, callingUserId()).getList();
        final int size = infoList.size();
        for (int i = 0; i < size; i++) {
            if (infoList.get(i).activityInfo.enabled) {
                return true;
            }
        }
        return false;
    }

    /** LauncherAppsImpl.getHiddenAppActivityInfo: the parser-generated app-details activity. */
    private static LauncherActivityInfoInternal getHiddenAppActivityInfo(String packageName, UserHandle user) {
        Intent intent = new Intent();
        intent.setComponent(new ComponentName(packageName, PackageManager.APP_DETAILS_ACTIVITY_CLASS_NAME));
        final List<LauncherActivityInfoInternal> apps = queryIntentLauncherActivities(intent, user);
        if (apps.size() > 0) {
            return apps.get(0);
        }
        return null;
    }

    @Override
    public LauncherActivityInfoInternal resolveLauncherActivityInternal(String callingPackage,
            ComponentName component, UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "Cannot resolve activity")) {
            return null;
        }
        if (component == null || component.getPackageName() == null) {
            // should not happen
            return null;
        }
        ActivityInfo activityInfo = pm().getActivityInfo(component, DIRECT_BOOT, user.getIdentifier());
        if (activityInfo == null) {
            // isArchivingEnabled(): no archived package matches.
            return null;
        }
        activityInfo = withApplicationInfo(activityInfo, DIRECT_BOOT, user.getIdentifier());
        if (activityInfo == null) {
            // package does not exist; should not happen
            return null;
        }
        return new LauncherActivityInfoInternal(activityInfo, getIncrementalStatesInfo(), user,
                supportsMultiInstance(activityInfo.getComponentName(), user.getIdentifier()));
    }

    @Override
    public ParceledListSlice getShortcutConfigActivities(String callingPackage, String packageName,
            UserHandle user) {
        // Not supported for user-profiles with items restricted on home screen.
        if (!areShortcutsSupportedOnHomeScreen(user.getIdentifier())) {
            return null;
        }
        // app_lock_shortcut_removal is DISABLED: no activity is removed.
        return queryActivitiesForUser(callingPackage,
                new Intent(Intent.ACTION_CREATE_SHORTCUT).setPackage(packageName), OH_ACTION_CREATE_SHORTCUT, user);
    }

    @Override
    public boolean isPackageEnabled(String callingPackage, String packageName, UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "Cannot check package")) {
            return false;
        }
        long callingFlag = DIRECT_BOOT | PackageManager.MATCH_ARCHIVED_PACKAGES;
        final PackageInfo info = pm().getPackageInfo(packageName, callingFlag, user.getIdentifier());
        return info != null && (info.applicationInfo.enabled || info.applicationInfo.isArchived);
    }

    @Override
    public Bundle getSuspendedPackageLauncherExtras(String packageName, UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "Cannot get launcher extras")) {
            return null;
        }
        // filterAppAccess, then the package's suspension: no package is suspended here (suspending needs
        // SUSPEND_APPS, which PackageManagerAdapter refuses to every caller), so there are no launcher extras.
        return null;
    }

    @Override
    public boolean isActivityEnabled(String callingPackage, ComponentName component, UserHandle user)
            throws RemoteException {
        if (!canAccessProfile(user.getIdentifier(), "Cannot check component")) {
            return false;
        }
        // isArchivingEnabled(): no archived package.
        final int state = pm().getComponentEnabledSetting(component, user.getIdentifier());
        switch (state) {
            case PackageManager.COMPONENT_ENABLED_STATE_DEFAULT:
                break; // Need to check the manifest's enabled state.
            case PackageManager.COMPONENT_ENABLED_STATE_ENABLED:
                return true;
            case PackageManager.COMPONENT_ENABLED_STATE_DISABLED:
            case PackageManager.COMPONENT_ENABLED_STATE_DISABLED_USER:
            case PackageManager.COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED:
                return false;
        }
        final ActivityInfo info = pm().getActivityInfo(component, DIRECT_BOOT, user.getIdentifier());
        // Note we don't check "exported" because if the caller has the same UID as the
        // callee's UID, it can still be launched.
        return info != null && info.isEnabled();
    }

    @Override
    public ApplicationInfo getApplicationInfo(String callingPackage, String packageName, int flags,
            UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "Cannot check package")) {
            return null;
        }
        // AOSP asks with the caller's identity cleared, so MATCH_ANY_USER needs no cross-user permission there; with
        // one user it matches what the caller's user has.  PackageManagerAdapter checks the app's identity, so the
        // flag is not passed on.
        return pm().getApplicationInfo(packageName, flags & ~PackageManager.MATCH_ANY_USER, user.getIdentifier());
    }

    @Override
    public boolean shouldHideFromSuggestions(String packageName, UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "cannot get shouldHideFromSuggestions")) {
            return false;
        }
        // No package is archived; then filterAppAccess, then the distracting-package restrictions: none is set here
        // (setDistractingPackageRestrictionsAsUser needs SUSPEND_APPS), so RESTRICTION_HIDE_FROM_SUGGESTIONS is
        // never set.
        return false;
    }

    @Override
    public LauncherApps.AppUsageLimit getAppUsageLimit(String callingPackage, String packageName,
            UserHandle user) {
        verifyCallingPackage(callingPackage);
        if (!canAccessProfile(user.getIdentifier(), "Cannot access usage limit")) {
            return null;
        }
        // ActivityTaskManagerInternal.isCallerRecents: the recents component is the system's; none is an app here.
        throw new SecurityException("Caller is not the recents app");
    }

    // ------------------------------------------------------------------ activity starts

    /** LauncherAppsImpl.getActivityOptionsForLauncher. */
    private static Bundle getActivityOptionsForLauncher(Bundle startActivityOptions) {
        // starting a shortcut implies the user's consent, so grant the launchers/senders BAL
        // privileges (unless the caller explicitly defined the behavior)
        if (startActivityOptions == null) {
            return ActivityOptions.makeBasic().setPendingIntentBackgroundActivityStartMode(
                    ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle();
        }
        ActivityOptions activityOptions = ActivityOptions.fromBundle(startActivityOptions);
        if (activityOptions.getPendingIntentBackgroundActivityStartMode()
                == ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED) {
            // only override if the property was not explicitly set
            return activityOptions.setPendingIntentBackgroundActivityStartMode(
                    ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle();
        }
        return startActivityOptions;
    }

    /**
     * ActivityTaskManagerInternal.startActivityAsUser: ActivityTaskManagerService.startActivityAsUser with the
     * caller's identity (not cleared) and validateIncomingUser false.  Its checks: assertPackageMatchesCallingUid,
     * then (this app process is not isolated, and the user is the caller's own) the start, through the adapter's
     * activity-start path.  AOSP's LauncherApps ignores the start result; a failure is logged.
     *
     * A refusal further down is not thrown, as in AOSP: what ATMS throws (assertPackageMatchesCallingUid,
     * checkStartAnyActivityPermission) reaches the caller and is thrown here too, but a start ActivityStarter refuses by
     * result (START_PERMISSION_DENIED when the caller's process is not found) comes back as an int that
     * LauncherAppsImpl.startActivityAsUser drops; LauncherApps.startMainActivity is void and never calls
     * Instrumentation.checkStartActivityResult, the one place that turns that code into "Not allowed to start
     * activity" (the Activity.startActivity path).  A negative result of the adapter's start is that case.
     */
    private static void startActivityAsUserInternal(IApplicationThread caller, String callerPackage,
            String callerFeatureId, Intent intent, IBinder resultTo, int startFlags, Bundle options, int userId)
            throws RemoteException {
        assertPackageMatchesCallingUid(callerPackage);
        // ActivityStarter.executeRequest resolves the target, then checkStartAnyActivityPermission.
        ActivityInfo aInfo = resolveStartTarget(intent, userId, caller);
        if (aInfo != null) {
            checkStartAnyActivityPermission(intent, aInfo, caller);
        }
        int res = ActivityTaskManagerAdapter.getInstance().startActivityAsUser(caller, callerPackage,
                callerFeatureId, intent, intent.getType(), resultTo, null, 0, startFlags, null, options, userId);
        if (res < 0) {
            AdapterLog.w(TAG, "start of " + intent + " failed: " + res);
        }
    }

    /**
     * The Android activity a start really goes to, for its permission check: an explicit component's ActivityInfo; for
     * an implicit intent, nothing when the product's start sends it to an explicit OH target (IntentWantConverter's
     * settings-family mapping, e.g. APPLICATION_DETAILS_SETTINGS -> OH Settings: no Android activity, so no Android
     * component permission), else the one activity it resolves to as ActivityTaskSupervisor.resolveIntent resolves it
     * (MATCH_DEFAULT_ONLY: a filter without CATEGORY_DEFAULT does not take an implicit start).  null when no single
     * Android activity is the target: several matches (AOSP starts the chooser, a system activity without a
     * permission, and checks the chosen one when the user picks it; [PARTIAL] the pick is OH's here), nothing matches
     * (AOSP: START_INTENT_NOT_RESOLVED, a result LauncherApps ignores), or a component its package's readable manifest
     * does not have (START_CLASS_NOT_FOUND, ignored the same way), or the target is an OH-native ability, whose record
     * carries no Android permission (OH applies its own when it starts it).
     *
     * The permission an Android activity needs is in its package's manifest.  When this process cannot read that
     * manifest (AndroidPackageResolver.canResolve false) the target is an OH-native ability only if BMS's record says so
     * (PackageManagerAdapter.isAndroidBundle FALSE: bundleType is not APP_ANDROID); an Android bundle, or one BMS gives
     * no record of here, is refused: the permission check cannot be made, and the start never goes ahead unchecked.
     * [PARTIAL] AOSP always has the manifest; the refusal's text is checkStartAnyActivityPermission's "Permission
     * Denial: starting <intent> from <caller> (pid=, uid=)" with this service's own ending.
     */
    private static ActivityInfo resolveStartTarget(Intent intent, int userId, IApplicationThread caller) {
        ActivityInfo aInfo;
        String targetPackage;
        if (intent.getComponent() != null) {
            aInfo = pm().getActivityInfo(intent.getComponent(), DIRECT_BOOT, userId);
            targetPackage = intent.getComponent().getPackageName();
        } else {
            if (IntentWantConverter.intentToWant(intent).bundleName != null) {
                return null;
            }
            Intent defaultOnly = new Intent(intent).addCategory(Intent.CATEGORY_DEFAULT);
            List<ResolveInfo> resolved = pm().queryIntentActivities(defaultOnly, defaultOnly.getType(),
                    DIRECT_BOOT | PackageManager.MATCH_DEFAULT_ONLY, userId).getList();
            aInfo = resolved.size() == 1 ? resolved.get(0).activityInfo : null;
            targetPackage = aInfo == null ? null : aInfo.packageName;
        }
        if (targetPackage == null || AndroidPackageResolver.canResolve(targetPackage)) {
            return aInfo;
        }
        if (Boolean.FALSE.equals(pm().isAndroidBundle(targetPackage))) {
            return null;
        }
        final int callingPid = callingPid();
        final int callingUid = callingUid();
        final String msg = "Permission Denial: starting " + intent.toString()
                + " from " + callerApp(caller) + " (pid=" + callingPid
                + ", uid=" + callingUid + ")"
                + " cannot be checked: the manifest of " + targetPackage + " is not readable";
        AdapterLog.w(TAG, msg);
        throw new SecurityException(msg);
    }

    /**
     * ActivityTaskSupervisor.checkStartAnyActivityPermission for this caller: START_ANY_ACTIVITY skips it (the
     * caller is never the recents component); getComponentRestrictionForCallingPackage is
     * ActivityManager.checkComponentPermission (the same app, else exported, else no permission, else the caller
     * holds it); getActionRestrictionForCallingPackage is none, as none of these intents' actions is in
     * ACTION_TO_RUNTIME_PERMISSION.  A refusal is AOSP's SecurityException.  [PARTIAL] The app-op of a held
     * permission (ACTIVITY_RESTRICTION_APPOP, a silent abort) is not modelled: the OH grant stands for it.  AOSP
     * answers START_CLASS_NOT_FOUND instead when the caller cannot see the target package (filterAppAccess); package
     * visibility is not modelled, so the refusal is thrown.
     */
    private static void checkStartAnyActivityPermission(Intent intent, ActivityInfo aInfo, IApplicationThread caller) {
        final int callingPid = callingPid();
        final int callingUid = callingUid();
        if (checkPermission(START_ANY_ACTIVITY, callingPid, callingUid)) {
            return;
        }
        if (checkComponentPermission(aInfo.permission, aInfo.packageName, callingPid, callingUid, aInfo.getUid(),
                aInfo.exported)) {
            return;
        }
        final String msg;
        if (!aInfo.exported) {
            msg = "Permission Denial: starting " + intent.toString()
                    + " from " + callerApp(caller) + " (pid=" + callingPid
                    + ", uid=" + callingUid + ")"
                    + " not exported from uid " + aInfo.getUid();
        } else {
            msg = "Permission Denial: starting " + intent.toString()
                    + " from " + callerApp(caller) + " (pid=" + callingPid
                    + ", uid=" + callingUid + ")"
                    + " requires " + aInfo.permission;
        }
        AdapterLog.w(TAG, msg);
        throw new SecurityException(msg);
    }

    /**
     * ActivityManager.checkComponentPermission for an app uid (not root, system or isolated): the owning app always,
     * nobody else a component that is not exported, anybody one without a permission, else the caller's permission.
     */
    private static boolean checkComponentPermission(String permission, String componentPackage, int pid, int uid,
            int owningUid, boolean exported) {
        if (owningUid >= 0 && UserHandle.isSameApp(uid, owningUid)) {
            return true;
        }
        if (!exported) {
            return false;
        }
        if (permission == null) {
            return true;
        }
        return checkPermission(permission, pid, uid, componentPackage);
    }

    /**
     * The caller's WindowProcessController as AOSP prints it (its ProcessRecord: "ProcessRecord{hash pid:process/
     * u<user>a<n>}"), or null without a caller thread.  The identity hash is of the caller's IApplicationThread here
     * (AOSP: of its ProcessRecord; either is per process and carries no meaning).
     */
    private static String callerApp(IApplicationThread caller) {
        if (caller == null) {
            return null;
        }
        final int uid = callingUid();
        StringBuilder sb = new StringBuilder("ProcessRecord{");
        sb.append(Integer.toHexString(System.identityHashCode(caller))).append(' ');
        sb.append(callingPid()).append(':').append(ActivityThread.currentProcessName()).append('/');
        int appId = UserHandle.getAppId(uid);
        if (appId < Process.FIRST_APPLICATION_UID) {
            sb.append(uid);
        } else {
            sb.append('u').append(UserHandle.getUserId(uid)).append('a').append(appId - Process.FIRST_APPLICATION_UID);
        }
        return sb.append('}').toString();
    }

    /** ActivityTaskManagerService.assertPackageMatchesCallingUid (an app uid: isSameApp with flags 0). */
    private static void assertPackageMatchesCallingUid(String packageName) {
        final int callingUid = callingUid();
        if (isSameApp(packageName, 0, callingUid)) {
            return;
        }
        final String msg = "Permission Denial: package=" + packageName + " does not belong to uid=" + callingUid;
        AdapterLog.w(TAG, msg);
        throw new SecurityException(msg);
    }

    /** LauncherAppsImpl.getMainActivityLaunchIntent (no archived package here). */
    private static Intent getMainActivityLaunchIntent(ComponentName component, UserHandle user) {
        Intent launchIntent = new Intent(Intent.ACTION_MAIN);
        launchIntent.addCategory(Intent.CATEGORY_LAUNCHER);
        launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
        launchIntent.setPackage(component.getPackageName());

        boolean canLaunch = false;
        // Check that the component actually has Intent.CATEGORY_LAUCNCHER
        // as calling startActivityAsUser ignores the category and just
        // resolves based on the component if present.
        final List<ResolveInfo> apps = pm().queryIntentActivities(launchIntent, launchIntent.getType(), DIRECT_BOOT,
                user.getIdentifier()).getList();
        final int size = apps.size();
        for (int i = 0; i < size; ++i) {
            ActivityInfo activityInfo = apps.get(i).activityInfo;
            if (activityInfo.packageName.equals(component.getPackageName())
                    && activityInfo.name.equals(component.getClassName())) {
                if (!activityInfo.exported) {
                    throw new SecurityException("Cannot launch non-exported components " + component);
                }
                // Found an activity with category launcher that matches
                // this component so ok to launch.
                launchIntent.setPackage(null);
                launchIntent.setComponent(component);
                canLaunch = true;
                break;
            }
        }
        if (!canLaunch) {
            AdapterLog.w(TAG, "getMainActivityLaunchIntent return null because it can't launch component="
                    + component + " user=" + user + " appsSize=" + size);
            return null;
        }
        return launchIntent;
    }

    @Override
    public void startActivityAsUser(IBinder callingActivityToken, IApplicationThread caller, String callingPackage,
            String callingFeatureId, ComponentName component, Rect sourceBounds, Bundle opts, UserHandle user)
            throws RemoteException {
        if (!canAccessProfile(user.getIdentifier(), "Cannot start activity")) {
            return;
        }
        Intent launchIntent = getMainActivityLaunchIntent(component, user);
        if (launchIntent == null) {
            throw new SecurityException("Attempt to launch activity without "
                    + " category Intent.CATEGORY_LAUNCHER " + component);
        }
        launchIntent.setSourceBounds(sourceBounds);
        startActivityAsUserInternal(caller, callingPackage, callingFeatureId, launchIntent,
                callingActivityToken /* resultTo */, Intent.FLAG_ACTIVITY_NEW_TASK, getActivityOptionsForLauncher(opts),
                user.getIdentifier());
    }

    @Override
    public void showAppDetailsAsUser(IBinder callingActivityToken, IApplicationThread caller, String callingPackage,
            String callingFeatureId, ComponentName component, Rect sourceBounds, Bundle opts, UserHandle user)
            throws RemoteException {
        if (!canAccessProfile(user.getIdentifier(), "Cannot show app details")) {
            return;
        }
        String packageName = component.getPackageName();
        // The system's getApplicationInfo(packageName, MATCH_ANY_USER).uid: with one user, the package's uid in it.
        int uId = -1;
        ApplicationInfo ai = pm().getApplicationInfo(packageName, 0, callingUserId());
        if (ai != null) {
            uId = ai.uid;
        } else {
            AdapterLog.i(TAG, "package not found: " + packageName);
        }
        final Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.fromParts("package", packageName, null));
        intent.putExtra("uId", uId);
        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        intent.setSourceBounds(sourceBounds);
        startActivityAsUserInternal(caller, callingPackage, callingFeatureId, intent,
                callingActivityToken /* resultTo */, Intent.FLAG_ACTIVITY_NEW_TASK /* startFlags */,
                getActivityOptionsForLauncher(opts), user.getIdentifier());
    }

    @Override
    public void startSessionDetailsActivityAsUser(IBinder callingActivityToken, IApplicationThread caller,
            String callingPackage, String callingFeatureId, PackageInstaller.SessionInfo sessionInfo,
            Rect sourceBounds, Bundle opts, UserHandle userHandle) throws RemoteException {
        int userId = userHandle.getIdentifier();
        if (!canAccessProfile(userId, "Cannot start details activity")) {
            return;
        }
        Intent i = new Intent(Intent.ACTION_VIEW)
                .setData(new Uri.Builder()
                        .scheme("market")
                        .authority("details")
                        .appendQueryParameter("id", sessionInfo.appPackageName)
                        .build())
                .putExtra(Intent.EXTRA_REFERRER, new Uri.Builder().scheme("android-app")
                        .authority(callingPackage).build());
        i.setSourceBounds(sourceBounds);
        startActivityAsUserInternal(caller, callingPackage, callingFeatureId, i,
                callingActivityToken /* resultTo */, Intent.FLAG_ACTIVITY_NEW_TASK /* startFlags */,
                getActivityOptionsForLauncher(opts), userId);
    }

    @Override
    public PendingIntent getActivityLaunchIntent(String callingPackage, ComponentName component, UserHandle user) {
        AdapterLog.i(TAG, "getActivityLaunchIntent callingPackage=" + callingPackage + " component=" + component
                + " user=" + user);
        if (!checkPermission(START_TASKS_FROM_RECENTS, callingPid(), callingUid())) {
            AdapterLog.i(TAG, "getActivityLaunchIntent no permission callingPid=" + callingPid() + " callingUid="
                    + callingUid());
            throw new SecurityException("Permission START_TASKS_FROM_RECENTS required");
        }
        if (!canAccessProfile(user.getIdentifier(), "Cannot start activity")) {
            throw new ActivityNotFoundException("Activity could not be found");
        }
        final Intent launchIntent = getMainActivityLaunchIntent(component, user);
        if (launchIntent == null) {
            throw new SecurityException("Attempt to launch activity without "
                    + " category Intent.CATEGORY_LAUNCHER " + component);
        }
        throw deferred("getActivityLaunchIntent", SYSTEM_PENDING_INTENT);
    }

    @Override
    public ParceledListSlice getActivityLaunchIntentForAllApps(String callingPackage, UserHandle user) {
        List<AppLaunchInfo> availableApps = new ArrayList<>();
        final int userId = user.getIdentifier();
        if (!isUserUnlocked(userId)) {
            AdapterLog.i(TAG, "Unable to get apps, user " + userId + " not unlocked");
            return new ParceledListSlice<>(availableApps);
        }
        // getLauncherActivities (its gate line is the app's own call's, so the inner query is used).
        List<LauncherActivityInfoInternal> appInfos = getLauncherActivitiesInner(callingPackage, null, user)
                .getList();
        if (appInfos == null) {
            return new ParceledListSlice<>(availableApps);
        }
        int numAppInfos = appInfos.size();
        for (int i = 0; i < numAppInfos; i++) {
            LauncherActivityInfoInternal appInfo = appInfos.get(i);
            try {
                getActivityLaunchIntent(callingPackage, appInfo.getComponentName(), user);
                // Not reached: getActivityLaunchIntent throws for every caller here (START_TASKS_FROM_RECENTS is
                // not held, or its system PendingIntent is deferred), so no app is added.
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "Error getting launch intent for " + appInfo.getComponentName() + ": " + e);
            }
        }
        return new ParceledListSlice<>(availableApps);
    }

    // ------------------------------------------------------------------ users and hidden profiles

    @Override
    public LauncherUserInfo getLauncherUserInfo(UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "Can't access LauncherUserInfo for another user")) {
            return null;
        }
        // [PARTIAL] UserManagerInternal.getLauncherUserInfo needs the user's type and serial number, which this
        // product's user service does not have: null, AOSP's answer for a user without a UserInfo.
        AdapterLog.partial(TAG, "getLauncherUserInfo: no user type or serial number for user "
                + user.getIdentifier() + " -> null");
        return null;
    }

    @Override
    public List<String> getPreInstalledSystemPackages(UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "Can't access preinstalled packages for another user")) {
            return new ArrayList<>();
        }
        // [PARTIAL] UserSystemPackageInstaller's allowlist for the user type is not modelled: empty, the answer AOSP
        // gives when the allowlist is not enforced.
        AdapterLog.partial(TAG, "getPreInstalledSystemPackages: no system-package allowlist -> empty");
        return new ArrayList<>();
    }

    @Override
    public IntentSender getAppMarketActivityIntent(String callingPackage, String packageName, UserHandle user) {
        if (!canAccessProfile(user.getIdentifier(), "Can't access AppMarketActivity for another user")) {
            return null;
        }
        // [PARTIAL] Every path ends in PendingIntent.getActivityAsUser by the system (the installer's market page
        // or the CATEGORY_APP_MARKET chooser), which this process cannot create.
        AdapterLog.deferred(TAG, "getAppMarketActivityIntent requires " + SYSTEM_PENDING_INTENT + " -> null");
        return null;
    }

    @Override
    public IntentSender getPrivateSpaceSettingsIntent() {
        if (!canAccessHiddenProfile(callingUid(), callingPid())) {
            AdapterLog.w(TAG, "Caller cannot access hidden profiles");
            return null;
        }
        Intent psSettingsIntent = new Intent(PS_SETTINGS_INTENT);
        psSettingsIntent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        List<ResolveInfo> ri = pm().queryIntentActivities(psSettingsIntent, psSettingsIntent.getType(),
                PackageManager.MATCH_SYSTEM_ONLY, callingUserId()).getList();
        if (ri.isEmpty()) {
            return null;
        }
        throw deferred("getPrivateSpaceSettingsIntent", SYSTEM_PENDING_INTENT);
    }

    // ------------------------------------------------------------------ shortcuts

    @Override
    public boolean hasShortcutHostPermission(String callingPackage) {
        verifyCallingPackage(callingPackage);
        return hasShortcutHostPermission(callingPackage, callingPid(), callingUid());
    }

    @Override
    public ParceledListSlice getShortcuts(String callingPackage, ShortcutQueryWrapper query, UserHandle targetUser) {
        ensureShortcutPermission(callingPackage);
        throw deferred("getShortcuts", SHORTCUT_SERVICE);
    }

    @Override
    public void registerShortcutChangeCallback(String callingPackage, ShortcutQueryWrapper query,
            IShortcutChangeCallback callback) {
        ensureShortcutPermission(callingPackage);
        throw deferred("registerShortcutChangeCallback", SHORTCUT_SERVICE);
    }

    @Override
    public void unregisterShortcutChangeCallback(String callingPackage, IShortcutChangeCallback callback) {
        ensureShortcutPermission(callingPackage);
        throw deferred("unregisterShortcutChangeCallback", SHORTCUT_SERVICE);
    }

    @Override
    public void pinShortcuts(String callingPackage, String packageName, List<String> ids, UserHandle targetUser) {
        if (!areShortcutsSupportedOnHomeScreen(targetUser.getIdentifier())) {
            // Requires strict ACCESS_SHORTCUTS permission for user-profiles with items
            // restricted on home screen.
            ensureStrictAccessShortcutsPermission(callingPackage);
        } else {
            ensureShortcutPermission(callingPackage);
        }
        ensureShortcutPermission(callingPackage);
        if (!canAccessProfile(targetUser.getIdentifier(), "Cannot pin shortcuts")) {
            return;
        }
        throw deferred("pinShortcuts", SHORTCUT_SERVICE);
    }

    @Override
    public void cacheShortcuts(String callingPackage, String packageName, List<String> ids, UserHandle targetUser,
            int cacheFlags) {
        ensureStrictAccessShortcutsPermission(callingPackage);
        if (!canAccessProfile(targetUser.getIdentifier(), "Cannot cache shortcuts")) {
            return;
        }
        throw deferred("cacheShortcuts", SHORTCUT_SERVICE);
    }

    @Override
    public void uncacheShortcuts(String callingPackage, String packageName, List<String> ids, UserHandle targetUser,
            int cacheFlags) {
        ensureStrictAccessShortcutsPermission(callingPackage);
        if (!canAccessProfile(targetUser.getIdentifier(), "Cannot uncache shortcuts")) {
            return;
        }
        throw deferred("uncacheShortcuts", SHORTCUT_SERVICE);
    }

    @Override
    public int getShortcutIconResId(String callingPackage, String packageName, String id, int targetUserId) {
        ensureShortcutPermission(callingPackage);
        if (!canAccessProfile(targetUserId, "Cannot access shortcuts")) {
            return 0;
        }
        throw deferred("getShortcutIconResId", SHORTCUT_SERVICE);
    }

    @Override
    public ParcelFileDescriptor getShortcutIconFd(String callingPackage, String packageName, String id,
            int targetUserId) {
        ensureShortcutPermission(callingPackage);
        if (!canAccessProfile(targetUserId, "Cannot access shortcuts")) {
            return null;
        }
        throw deferred("getShortcutIconFd", SHORTCUT_SERVICE);
    }

    @Override
    public String getShortcutIconUri(String callingPackage, String packageName, String shortcutId, int userId) {
        ensureShortcutPermission(callingPackage);
        if (!canAccessProfile(userId, "Cannot access shortcuts")) {
            return null;
        }
        throw deferred("getShortcutIconUri", SHORTCUT_SERVICE);
    }

    @Override
    public IntentSender getShortcutConfigActivityIntent(String callingPackage, ComponentName component,
            UserHandle user) {
        ensureShortcutPermission(callingPackage);
        if (!canAccessProfile(user.getIdentifier(), "Cannot check package")) {
            return null;
        }
        Objects.requireNonNull(component);
        throw deferred("getShortcutConfigActivityIntent", SYSTEM_PENDING_INTENT);
    }

    @Override
    public PendingIntent getShortcutIntent(String callingPackage, String packageName, String shortcutId, Bundle opts,
            UserHandle user) {
        Objects.requireNonNull(callingPackage);
        Objects.requireNonNull(packageName);
        Objects.requireNonNull(shortcutId);
        Objects.requireNonNull(user);

        ensureShortcutPermission(callingPackage);
        if (!canAccessProfile(user.getIdentifier(), "Cannot get shortcuts")) {
            return null;
        }
        throw deferred("getShortcutIntent", SHORTCUT_SERVICE);
    }

    @Override
    public boolean startShortcut(IBinder callingActivityToken, String callingPackage, String packageName,
            String featureId, String shortcutId, Rect sourceBounds, Bundle startActivityOptions, int targetUserId) {
        final int callerUid = callingUid();
        final int callerPid = callingPid();
        verifyCallingPackage(callingPackage, callerUid);
        if (!canAccessProfile(targetUserId, "Cannot start activity")) {
            return false;
        }
        // ShortcutServiceInternal.isPinnedByCaller checks its arguments first.  A launcher pins a shortcut only
        // through pinShortcuts or an accepted pin request, both of which need the shortcut host permission, so
        // nothing is pinned by an ordinary app: "Even without the permission, pinned shortcuts are always
        // launchable" never applies.
        Preconditions.checkStringNotEmpty(packageName, "packageName");
        Preconditions.checkStringNotEmpty(shortcutId, "shortcutId");
        ensureShortcutPermission(callerUid, callerPid, callingPackage);
        throw deferred("startShortcut", SHORTCUT_SERVICE);
    }

    @Override
    public Map<String, LauncherActivityInfoInternal> getActivityOverrides(String callingPackage, int userId) {
        ensureShortcutPermission(callingPackage);
        // getManagedProfile(userId): no managed profile exists, so there is nothing to override.
        return new HashMap<>();
    }

    @Override
    public ParceledListSlice getAvailableShortcuts(String callingPackage, UserHandle user) {
        List<ShortcutInfo> availableShortcuts = new ArrayList<>();
        int userId = user.getIdentifier();
        if (!isUserUnlocked(userId)) {
            AdapterLog.i(TAG, "Unable to get shortcuts, user " + userId + " not unlocked");
            return new ParceledListSlice<>(availableShortcuts);
        }
        List<ShortcutInfo> shortcutInfos = getAllShortcutsForUser(callingPackage, user);
        if (shortcutInfos == null) {
            return new ParceledListSlice<>(availableShortcuts);
        }
        // Not reached here: getShortcuts throws for every caller (getAllShortcutsForUser).
        List<LauncherActivityInfoInternal> appInfos = getLauncherActivitiesInner(callingPackage, null, user)
                .getList();
        int numAppInfos = appInfos.size();
        for (int i = 0; i < numAppInfos; i++) {
            LauncherActivityInfoInternal appInfo = appInfos.get(i);
            String packageName = appInfo.getComponentName().getPackageName();
            for (int j = shortcutInfos.size() - 1; j >= 0; j--) {
                ShortcutInfo shortcut = shortcutInfos.get(j);
                if (shortcut.getPackage().equals(packageName)) {
                    availableShortcuts.add(shortcut);
                }
            }
        }
        return new ParceledListSlice<>(availableShortcuts);
    }

    /**
     * LauncherAppsImpl.getAllShortcutsForUser: getShortcuts, whose SecurityException or IllegalStateException means
     * no shortcuts.  It throws for every caller here: an ordinary app has no shortcut host permission, and a holder
     * of ACCESS_SHORTCUTS is deferred.
     */
    @SuppressWarnings("unchecked")
    private List<ShortcutInfo> getAllShortcutsForUser(String callingPackage, UserHandle user) {
        LauncherApps.ShortcutQuery query = new LauncherApps.ShortcutQuery();
        query.setQueryFlags(
                LauncherApps.ShortcutQuery.FLAG_MATCH_MANIFEST | LauncherApps.ShortcutQuery.FLAG_MATCH_DYNAMIC);
        try {
            return (List<ShortcutInfo>) getShortcuts(callingPackage, new ShortcutQueryWrapper(query), user).getList();
        } catch (SecurityException | IllegalStateException e) {
            AdapterLog.w(TAG, "Failed to query for shortcuts: " + e);
            return null;
        }
    }

    // ------------------------------------------------------------------ dump callbacks, archive options

    @Override
    public void registerDumpCallback(IDumpCallback cb) throws RemoteException {
        if (checkPermission(READ_FRAME_BUFFER, callingPid(), callingUid())) {
            String name = pm().getNameForUid(callingUid());
            mDumpCallbacks.register(cb, name);
        } else {
            AdapterLog.w(TAG, "caller lacks permissions to registerDumpCallback");
        }
    }

    @Override
    public void unRegisterDumpCallback(IDumpCallback cb) {
        if (checkPermission(READ_FRAME_BUFFER, callingPid(), callingUid())) {
            mDumpCallbacks.unregister(cb);
        } else {
            AdapterLog.w(TAG, "caller lacks permissions to unRegisterDumpCallback");
        }
    }

    @Override
    public void setArchiveCompatibilityOptions(boolean enableIconOverlay, boolean enableUnarchivalConfirmation) {
        // AOSP sets the caller uid's OP_ARCHIVE_ICON_OVERLAY and OP_UNARCHIVAL_CONFIRMATION modes as the system.
        AdapterLog.partial(TAG, "setArchiveCompatibilityOptions(" + enableIconOverlay + ", "
                + enableUnarchivalConfirmation + "): archive app-op modes not recorded (no archived package)");
    }
}
