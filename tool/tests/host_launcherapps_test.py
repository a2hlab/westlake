#!/usr/bin/env python3
# host-suite: darwin-safe
"""Compile the production LauncherApps adapter (R-ADP-113) against AOSP 17's ILauncherApps AIDL together with AOSP's
own LauncherApps client code, and drive the app's calls through them.

What is real:
- adapter.launcherapps.LauncherAppsAdapter and adapter.packagemanager.PermissionMapper (the production Android -> OH
  permission table), compiled as they are; signature / role / recents permissions that production leaves unmapped get
  a test row by reflection where a scenario needs a holder;
- OHServiceManager.lookupAdapter and getAdapterBinder, cut from OHServiceManager.java as they are: LauncherApps'
  constructor reaches them through ServiceManager.getService and gets the "launcherapps" Binder by reflection on the
  real adapter class;
- ILauncherApps and IOnAppsChangedListener, generated from the AOSP 17 AIDL (the abstract method set is AOSP's, so
  javac checks that the adapter answers every method and that LauncherApps' listener stub implements every callback);
- a slice of AOSP 17 android.content.pm.LauncherApps cut from the AOSP source as it is: its fields, both constructors,
  registerCallback (both) / unregisterCallback and the helpers they use (findCallbackLocked, addCallbackLocked,
  removeCallbackLocked, the mAppsChangedListener stub, CallbackMessageHandler, Callback), getActivityList and
  convertToActivityList, and the other client methods the scenarios call (resolveActivity, startMainActivity,
  startAppDetailsActivity, startPackageInstallerSessionDetailsActivity, getShortcutConfigActivityList,
  isPackageEnabled, isActivityEnabled, getApplicationInfo, getAppUsageLimit, hasShortcutHostPermission, pinShortcuts,
  startShortcut, getProfiles, getLauncherUserInfo, getPreInstalledSystemPackages, getAppMarketActivityIntent,
  getPrivateSpaceSettingsIntent, getAllPackageInstallerSessions, getAvailableShortcuts,
  getActivityLaunchIntentForAllApps, getMainActivityLaunchIntent, ShortcutQuery, AppUsageLimit);
- LauncherActivityInfo's constructor and accessors, LauncherActivityInfoInternal, IncrementalStatesInfo, android.net.Uri
  (with its UriCodec), compiled from the AOSP source as they are.
The platform boundary is a fixture: Process / UserHandle identity, the permission answers (the package's parsed
<uses-permission> list; AppOpsManagerAdapter.verifyOhPermission's OH grants, given directly by each scenario),
PackageManagerAdapter (a model of the production adapter: an implicit query walks only the packages this process has
parsed, a query naming a package parses it on demand, component settings, no manifest properties, an OH-native ability
without an ApplicationInfo, <permission> definitions and signers, and the native BMS ability query and BMS
ApplicationInfo record and samgr check under the production queryActivityPackagesFromBms, isAndroidBundle and hasSa, which are cut from
PackageManagerAdapter.java and compiled as they are), IntentWantConverter's explicit OH targets (pinned), the activity-start
path (ActivityTaskManagerAdapter, which records each start), Settings.Global, ActivityOptions over a Bundle,
RemoteCallbackList (records registrations; a broadcast fails the run, as the listeners never fire), Handler / Message,
AOSP's org.json (compiled as it is),
Binder, and the annotation / Parcel / Log stand-ins the AOSP sources need to compile.  Binder.getCallingUid() is
another app's uid throughout (the app thread serving an incoming call): the service must still answer for this
process.

Every AOSP answer the adapter reproduces is pinned (file, text) against the AOSP tree; constants, protection levels and
the release flag values are read from it.  A run passes only with rc 0 and exactly one "passed=N failed=0" line, N
equal to EXPECTED_CHECKS.  The harness reports a failed check (an AssertionError: a check or a fixture's assertion) as
"passed=N failed=1 CHECK <error>" and an exception of the code under test (a RuntimeException the scenario did not
expect) as "passed=N failed=1 UNEXPECTED <exception>", both with exit 1.  Any other Throwable (LinkageError,
NoClassDefFoundError, VerifyError, ExceptionInInitializerError, ...), also one the routing code swallowed
(getAdapterBinder catches Throwable; the OHEnvironment fixture records it), is a fault of the run:
"passed=N failed=0 ERROR <error>" with exit 2.  A throwable of any other thread (a worker's, or an uncaught one through
the default handler) fails the run the same way (a JVM error: ERROR; anything else: CHECK), and the runner scores any
output with uncaught-exception text ("Exception in thread") as ERROR.
--selftest-mutations applies MUTATIONS one at a time (in parallel) and classifies each: KILLED (it compiled and the
JVM exited 1 with exactly one CHECK or UNEXPECTED summary), NOCOMPILE (javac refused it; not a kill), SURVIVED (rc 0
with failed=0), ERROR (anything else: a JVM error, a crash, a missing or inconsistent summary, a check count other
than EXPECTED_CHECKS, a tool fault; never a kill).  Every mutant must be KILLED.  It then runs RUNNER_SELFTEST,
injected faults with a known verdict (JVM errors thrown and swallowed, a missing Java launcher, a worker failure, a
real behaviour change, no change); each must get exactly its verdict.  --inject-tool-failure gives every mutant run a
Java launcher that does not exist (every mutant must then be ERROR and the gate must fail).
AOSP: $AOSP_ROOT, else ~/aosp, ~/aosp, ~/aosp,
~/aosp.  JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21, else PATH.
Run: python3 tool/tests/host_launcherapps_test.py [--selftest-mutations [--inject-tool-failure]]
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routed_fixture import with_routed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / 'src/framework/app-bridge'
ADAPTER = BRIDGE / 'launcherapps/java/LauncherAppsAdapter.java'
ROUTE = BRIDGE / 'core/java/OHServiceManager.java'
PERMISSION_MAPPER = BRIDGE / 'package-manager/java/PermissionMapper.java'
PM_ADAPTER = BRIDGE / 'package-manager/java/PackageManagerAdapter.java'
# PackageManagerAdapter's methods compiled as they are inside the PM fixture.
PM_PARTS = ['    public java.util.List<String> queryActivityPackagesFromBms(String ohAction, long flags, int userId) {\n',
            '    public Boolean isAndroidBundle(String packageName) {\n',
            '    private Boolean isAndroidBundle(String packageName, PackageReadRoute route) {\n',
            '    private static boolean hasSa(int said) {\n']
ORG_JSON = 'libcore/json/src/main/java/org/json'

# The number of checks a passing run makes (a run with any other count is not a pass).
EXPECTED_CHECKS = 261

FB = 'frameworks/base/'
PM = FB + 'core/java/android/content/pm/'
AIDL = PM + 'ILauncherApps.aidl'
LISTENER_AIDL = PM + 'IOnAppsChangedListener.aidl'
CLIENT = PM + 'LauncherApps.java'
LAI = PM + 'LauncherActivityInfo.java'
LAII = PM + 'LauncherActivityInfoInternal.java'
INCREMENTAL = PM + 'IncrementalStatesInfo.java'
URI = FB + 'core/java/android/net/Uri.java'
URI_CODEC = FB + 'core/java/android/net/UriCodec.java'
PKG_MANAGER = PM + 'PackageManager.java'
APP_INFO = PM + 'ApplicationInfo.java'
PERMISSION_INFO = PM + 'PermissionInfo.java'
PACKAGE_ITEM_INFO = PM + 'PackageItemInfo.java'
COMPONENT_INFO = PM + 'ComponentInfo.java'
PARCELED = PM + 'ParceledListSlice.java'
BASE_PARCELED = PM + 'BaseParceledListSlice.java'
COMPONENT = FB + 'core/java/android/content/ComponentName.java'
INTENT = FB + 'core/java/android/content/Intent.java'
CONTEXT = FB + 'core/java/android/content/Context.java'
USER_HANDLE = FB + 'core/java/android/os/UserHandle.java'
PROCESS = FB + 'core/java/android/os/Process.java'
SETTINGS = FB + 'core/java/android/provider/Settings.java'
OPTIONS = FB + 'core/java/android/app/ActivityOptions.java'
APP_DETAILS = FB + 'core/java/android/app/AppDetailsActivity.java'
WINDOW_MANAGER = FB + 'core/java/android/view/WindowManager.java'
REGISTRY = FB + 'core/java/android/app/SystemServiceRegistry.java'
SYSTEM_SERVER = FB + 'services/java/com/android/server/SystemServer.java'
SVC = FB + 'services/core/java/com/android/server/pm/LauncherAppsService.java'
SHORTCUT_SVC = FB + 'services/core/java/com/android/server/pm/ShortcutService.java'
PMS = FB + 'services/core/java/com/android/server/pm/PackageManagerService.java'
UMS = FB + 'services/core/java/com/android/server/pm/UserManagerService.java'
INSTALL_HELPER = FB + 'services/core/java/com/android/server/pm/InstallPackageHelper.java'
ARCHIVER = FB + 'services/core/java/com/android/server/pm/PackageArchiver.java'
COMPUTER = FB + 'services/core/java/com/android/server/pm/ComputerEngine.java'
PARSER = FB + 'core/java/android/content/pm/PackageParser.java'
ATMS = FB + 'services/core/java/com/android/server/wm/ActivityTaskManagerService.java'
REMOTE_CALLBACKS = FB + 'core/java/android/os/RemoteCallbackList.java'
SUPERVISOR = FB + 'services/core/java/com/android/server/wm/ActivityTaskSupervisor.java'
STARTER = FB + 'services/core/java/com/android/server/wm/ActivityStarter.java'
ACTIVITY_MANAGER = FB + 'core/java/android/app/ActivityManager.java'
PROCESS_RECORD = FB + 'services/core/java/com/android/server/am/ProcessRecord.java'
WPC = FB + 'services/core/java/com/android/server/wm/WindowProcessController.java'
PACKAGE_MONITOR = FB + 'core/java/com/android/internal/content/PackageMonitor.java'
INSTALLER = FB + 'core/java/android/content/pm/PackageInstaller.java'
MANIFEST = FB + 'core/res/AndroidManifest.xml'
PERM_POLICY = FB + 'services/permission/java/com/android/server/permission/access/permission/AppIdPermissionPolicy.kt'
PRECONDITIONS = 'frameworks/libs/modules-utils/java/com/android/internal/util/Preconditions.java'
RELEASE = 'build/release/'

# (AOSP file, text that must still be there): the behaviour the adapter and the harness reproduce.
AOSP_PINS = [
    # The fetcher, the client's non-throwing lookup and the unconditional service start.
    (REGISTRY, 'registerService(Context.LAUNCHER_APPS_SERVICE, LauncherApps.class,'),
    (REGISTRY, 'return new LauncherApps(ctx);'),
    (CLIENT, '        this(context, ILauncherApps.Stub.asInterface(\n'
             '                ServiceManager.getService(Context.LAUNCHER_APPS_SERVICE)));'),
    (SYSTEM_SERVER, 'mSystemServiceManager.startService(LauncherAppsService.class);'),
    (SVC, 'publishBinderService(Context.LAUNCHER_APPS_SERVICE, mLauncherAppsImpl);'),
    # addOnAppsChangedListener / removeOnAppsChangedListener.
    (SVC, '            verifyCallingPackage(callingPackage);\n            synchronized (mListeners) {'),
    (SVC, '                mListeners.unregister(listener);\n'
          '                mListeners.register(listener, new BroadcastCookie(UserHandle.of(getCallingUserId()),\n'
          '                        callingPackage, injectBinderCallingPid(), injectBinderCallingUid()));'),
    (SVC, '            synchronized (mListeners) {\n                if (DEBUG) {\n'
          '                    Log.d(TAG, "Removing listener from " + Binder.getCallingUserHandle());\n'
          '                }\n                mListeners.unregister(listener);'),
    (SVC, 'startWatchingPackageBroadcasts();'),
    (REMOTE_CALLBACKS, '                Interface i = new Interface(callbackInterface, cookie);\n'
                       '                unregister(callbackInterface);\n                binder.linkToDeath(i, 0);'),
    (REMOTE_CALLBACKS, 'Interface i = mInterfaces.remove(callbackInterface.asBinder());'),
    # verifyCallingPackage / canAccessProfile / hidden profiles.
    (SVC, '            if (!mPackageManagerInternal.isSameApp(callingPackage,\n'
          '                    PackageManager.MATCH_DIRECT_BOOT_AWARE\n'
          '                            | PackageManager.MATCH_DIRECT_BOOT_UNAWARE\n'
          '                            | PackageManager.MATCH_UNINSTALLED_PACKAGES,\n'
          '                    callerUid, UserHandle.getUserId(callerUid))) {\n'
          '                throw new SecurityException("Calling package name mismatch");'),
    (PMS, '            if (packageName == null) {\n                return false;\n            }'),
    (PMS, 'return UserHandle.isSameApp(uid, callingUid);'),
    (SVC, '            if (targetUserId == callingUserId) return true;\n'
          '            if (injectHasInteractAcrossUsersFullPermission(callingPid, callingUid)) {\n'
          '                return true;\n            }'),
    (SVC, 'if (callingUserInfo != null && callingUserInfo.isProfile()) {'),
    (SVC, 'return mUserManagerInternal.isProfileAccessible(callingUserId, targetUserId,\n                    message, true);'),
    (UMS, '                if (targetUserInfo == null || !targetUserInfo.isEnabled()) {'),
    (UMS, '                        Slog.w(LOG_TAG, debugMsg + " for disabled profile "\n'
          '                                + targetUserId + " from " + callingUserId);\n                    }\n'
          '                    return false;'),
    (UMS, '            final UserProperties props = getUserPropertiesInternal(userId);\n            if (props == null) {'),
    (SVC, '                if (properties == null) {\n                    return false;\n                }'),
    (SVC, '            if (!Flags.enablePermissionToAccessHiddenProfiles()) {\n                return true;\n            }'),
    (SVC, '                if (mContext.checkPermission(\n'
          '                                Manifest.permission.ACCESS_HIDDEN_PROFILES_FULL,'),
    (SVC, '                if (isAccessToHiddenProfilesForNonSystemAppsForbidden()) {\n                    return false;'),
    (SVC, '                    FLAG_NON_SYSTEM_ACCESS_TO_HIDDEN_PROFILES,\n                    /* defaultValue= */ true);'),
    (SVC, '                                RoleManager.ROLE_HOME, UserHandle.getUserHandleForUid(callingUid))'),
    (SVC, '                Slog.e(TAG, "Caller cannot access hidden profiles");\n                return null;'),
    (SVC, '                userIds = mUserManagerInternal.getProfileIdsExcludingHidden(getCallingUserId(),'),
    # getLauncherActivities and its helpers.
    (SVC, '                            new Intent(Intent.ACTION_MAIN)\n'
          '                                    .addCategory(Intent.CATEGORY_LAUNCHER)\n'
          '                                    .setPackage(packageName),'),
    (SVC, '                            Settings.Global.SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED,\n'
          '                            1)\n                    == 0) {\n                return launcherActivities;'),
    (SVC, '            if (launcherActivities == null) {\n'
          '                // Cannot access profile, so we don\'t even return any hidden apps.\n                return null;'),
    (SVC, '                    if (result.size() > 0) {\n                        return launcherActivities;\n                    }'),
    (SVC, '                    if (shouldShowSyntheticActivity(user, appInfo)) {'),
    (SVC, '                final List<ApplicationInfo> installedPackages =\n'
          '                        mPackageManagerInternal.getInstalledApplications('),
    (SVC, 'if (mDpm.getDeviceOwnerComponentOnAnyUser() != null) {'),
    (SVC, '            if (appInfo == null || appInfo.isSystemApp() || appInfo.isUpdatedSystemApp()) {\n'
          '                return false;\n            }'),
    (SVC, '            return requestsPermissions(pkg) && hasDefaultEnableLauncherActivity(\n'
          '                    appInfo.packageName);'),
    (SVC, 'return !ArrayUtils.isEmpty(pkg.getRequestedPermissions());'),
    (SVC, '                    PackageManager.MATCH_DISABLED_COMPONENTS, Binder.getCallingUid(),'),
    (SVC, '                if (infoList.get(i).activityInfo.enabled) {'),
    (SVC, '            intent.setComponent(new ComponentName(packageName,\n'
          '                    PackageManager.APP_DETAILS_ACTIVITY_CLASS_NAME));'),
    (SVC, '            if (!canAccessProfile(user.getIdentifier(), "Cannot retrieve activities")) {\n'
          '                return null;\n            }'),
    (SVC, '                    PackageManager.MATCH_DIRECT_BOOT_AWARE\n'
          '                            | PackageManager.MATCH_DIRECT_BOOT_UNAWARE | getAppLockInfoFlag(\n'
          '                            callingPid, callingUid),'),
    (SVC, '                results.add(new LauncherActivityInfoInternal(ri.activityInfo,\n'
          '                        incrementalStatesInfo, user,'),
    (PMS, '            return new IncrementalStatesInfo(ps.isLoading(), ps.getLoadingProgress(),\n'
          '                    ps.getLoadingCompletedTime());'),
    (INSTALL_HELPER, '        if (!IncrementalManager.isIncrementalPath(pkgSetting.getPathString())) {\n'
                     '            pkgSetting.setLoadingProgress(1f);'),
    (SVC, '                return pm.getPropertyAsUser(\n'
          '                        PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI, component.getPackageName(),\n'
          '                        component.getClassName(), userId).getBoolean();'),
    (SVC, '                    return pm.getPropertyAsUser(\n'
          '                            PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI, component.getPackageName(),\n'
          '                            null, userId).getBoolean();'),
    (SVC, 'return (android.security.Flags.appLockApis() && hasLockAppsPermission(callingPid,'),
    (ARCHIVER, '    public static boolean isArchivingEnabled() {\n        return Flags.archiving();'),
    (PARSER, '            Activity a = generateAppDetailsHiddenActivity(owner, flags, outError,\n'
             '                    owner.baseHardwareAccelerated);\n            owner.activities.add(a);'),
    (PARSER, '        a.info.exported = true;\n        a.info.name = PackageManager.APP_DETAILS_ACTIVITY_CLASS_NAME;'),
    (PKG_MANAGER, 'public static final String APP_DETAILS_ACTIVITY_CLASS_NAME = AppDetailsActivity.class.getName();'),
    (APP_DETAILS, 'package android.app;'),
    (APP_DETAILS, 'public class AppDetailsActivity extends Activity {'),
    # resolveLauncherActivityInternal.
    (SVC, '            if (!canAccessProfile(user.getIdentifier(), "Cannot resolve activity")) {\n'
          '                return null;\n            }\n\n'
          '            if (component == null || component.getPackageName() == null) {'),
    # Shortcut config activities.
    (SVC, '            if (!mShortcutServiceInternal.areShortcutsSupportedOnHomeScreen(user.getIdentifier())) {\n'
          '                return null;\n            }'),
    (SVC, 'callingPackage, new Intent(Intent.ACTION_CREATE_SHORTCUT).setPackage(packageName),'),
    (SVC, 'if(android.content.pm.Flags.appLockShortcutRemoval() && activities != null) {'),
    (SHORTCUT_SVC, '        if (!Flags.disablePrivateSpaceItemsOnHome()) {\n            return true;\n        }'),
    (SHORTCUT_SVC, '                isSupported = !mUserManagerInternal.getUserProperties(userId)\n'
                   '                        .areItemsRestrictedOnHomeScreen();'),
    # isPackageEnabled / isActivityEnabled / getApplicationInfo / suspension / suggestions / usage limit.
    (SVC, '            if (!canAccessProfile(user.getIdentifier(), "Cannot check package")) {\n'
          '                return false;\n            }'),
    (SVC, '                    callingFlag |= PackageManager.MATCH_ARCHIVED_PACKAGES;'),
    (SVC, '                return info != null\n'
          '                        && (info.applicationInfo.enabled || info.applicationInfo.isArchived);'),
    (SVC, '            if (!canAccessProfile(userId, "Cannot get launcher extras")) {'),
    (SVC, '            if (!canAccessProfile(user.getIdentifier(), "Cannot check component")) {\n'
          '                return false;\n            }'),
    (SVC, '                case PackageManager.COMPONENT_ENABLED_STATE_DEFAULT:\n'
          '                    break; // Need to check the manifest\'s enabled state.\n'
          '                case PackageManager.COMPONENT_ENABLED_STATE_ENABLED:\n                    return true;'),
    (SVC, '                return info != null && info.isEnabled();'),
    (COMPUTER, '            throw new IllegalArgumentException("Unknown component: " + component);'),
    (COMPONENT_INFO, '        return enabled && applicationInfo.enabled;'),
    (SVC, '                final ApplicationInfo info = mPackageManagerInternal.getApplicationInfo(packageName,\n'
          '                        flags | getAppLockInfoFlag(callingPid, callingUid), callingUid,'),
    (SVC, '            if (!canAccessProfile(userId, "cannot get shouldHideFromSuggestions")) {\n'
          '                return false;\n            }'),
    (SVC, 'return (flags & PackageManager.RESTRICTION_HIDE_FROM_SUGGESTIONS) != 0;'),
    (SVC, '            verifyCallingPackage(callingPackage);\n'
          '            if (!canAccessProfile(user.getIdentifier(), "Cannot access usage limit")) {\n'
          '                return null;\n            }\n'
          '            if (!mActivityTaskManagerInternal.isCallerRecents(Binder.getCallingUid())) {\n'
          '                throw new SecurityException("Caller is not the recents app");'),
    (CLIENT, '                throw new NameNotFoundException("Package " + packageName + " not found for user "'),
    # Shortcut permission.
    (SVC, '            verifyCallingPackage(callingPackage, callerUid);\n'
          '            if (!mShortcutServiceInternal.hasShortcutHostPermission(UserHandle.getUserId(callerUid),\n'
          '                    callingPackage, callerPid, callerUid)) {\n'
          '                throw new SecurityException("Caller can\'t access shortcut information");'),
    (SVC, '            verifyCallingPackage(callingPackage);\n'
          '            if (!injectHasAccessShortcutsPermission(injectBinderCallingPid(),\n'
          '                    injectBinderCallingUid())) {\n'
          '                throw new SecurityException("Caller can\'t access shortcut information");'),
    (SHORTCUT_SVC, '        if (canSeeAnyPinnedShortcut(callingPackage, userId, callingPid, callingUid)) {\n'
                   '            return true;\n        }'),
    (SHORTCUT_SVC, '        if (injectHasAccessShortcutsPermission(callingPid, callingUid)) {\n            return true;'),
    (SHORTCUT_SVC, '                return defaultLauncher.equals(packageName);\n            } else {\n'
                   '                return false;'),
    (SHORTCUT_SVC, 'final String defaultLauncher = injectGetHomeRoleHolderAsUser('),
    (SHORTCUT_SVC, 'Slog.e(TAG, "Default launcher not found." + " userId=" + userId);'),
    (SVC, '        public boolean hasShortcutHostPermission(String callingPackage) {\n'
          '            verifyCallingPackage(callingPackage);'),
    (SVC, '        public ParceledListSlice getShortcuts(@NonNull final String callingPackage,\n'
          '                @NonNull final ShortcutQueryWrapper query, @NonNull final UserHandle targetUser) {\n'
          '            ensureShortcutPermission(callingPackage);'),
    (SVC, '            } else {\n                ensureShortcutPermission(callingPackage);\n            }\n'
          '            ensureShortcutPermission(callingPackage);\n'
          '            if (!canAccessProfile(targetUser.getIdentifier(), "Cannot pin shortcuts")) {'),
    (SVC, '            ensureStrictAccessShortcutsPermission(callingPackage);\n'
          '            if (!canAccessProfile(targetUser.getIdentifier(), "Cannot cache shortcuts")) {'),
    (SVC, '            ensureStrictAccessShortcutsPermission(callingPackage);\n'
          '            if (!canAccessProfile(targetUser.getIdentifier(), "Cannot uncache shortcuts")) {'),
    (SVC, '            ensureShortcutPermission(callingPackage);\n'
          '            if (!canAccessProfile(targetUserId, "Cannot access shortcuts")) {\n                return 0;'),
    (SVC, '            ensureShortcutPermission(callingPackage);\n'
          '            if (!canAccessProfile(targetUserId, "Cannot access shortcuts")) {\n                return null;'),
    (SVC, '            ensureShortcutPermission(callingPackage);\n'
          '            if (!canAccessProfile(userId, "Cannot access shortcuts")) {\n                return null;'),
    (SVC, '            ensureShortcutPermission(callingPackage);\n'
          '            if (!canAccessProfile(user.getIdentifier(), "Cannot check package")) {\n'
          '                return null;\n            }\n            Objects.requireNonNull(component);'),
    (SVC, '            Objects.requireNonNull(user);\n\n            ensureShortcutPermission(callingPackage);\n'
          '            if (!canAccessProfile(user.getIdentifier(), "Cannot get shortcuts")) {'),
    (SVC, '            ensureShortcutPermission(callingPackage);\n\n'
          '            if (query.getShortcutIds() != null && query.getPackage() == null) {'),
    (SVC, '            ensureShortcutPermission(callingPackage);\n\n'
          '            mShortcutChangeHandler.removeShortcutChangeCallback(callback);'),
    (SVC, '            ensureShortcutPermission(callingPackage);\n            int callingUid = Binder.getCallingUid();'),
    (SVC, '                UserHandle managedUserHandle = getManagedProfile(userId);\n'
          '                if (managedUserHandle == null) {\n                    return shortcutOverridesInfo;'),
    (SVC, '            verifyCallingPackage(callingPackage, callerUid);\n'
          '            if (!canAccessProfile(targetUserId, "Cannot start activity")) {\n                return false;\n'
          '            }\n\n            // Even without the permission, pinned shortcuts are always launchable.\n'
          '            if (!mShortcutServiceInternal.isPinnedByCaller(callingUserId,\n'
          '                    callingPackage, packageName, shortcutId, targetUserId)) {\n'
          '                ensureShortcutPermission(callerUid, callerPid, callingPackage);'),
    (SHORTCUT_SVC, '            Preconditions.checkStringNotEmpty(packageName, "packageName");\n'
                   '            Preconditions.checkStringNotEmpty(shortcutId, "shortcutId");\n\n'
                   '            synchronized (mServiceLock) {\n                throwIfUserLockedL(userId);'),
    (PRECONDITIONS, '        throw new IllegalArgumentException(String.valueOf(message));'),
    (CLIENT, '                throw new ActivityNotFoundException("Shortcut could not be started");'),
    (SVC, '            if (!mUserManagerInternal.isUserUnlocked(userId)) {\n'
          '                Log.d(TAG, "Unable to get shortcuts, user " + userId + " not unlocked");'),
    (SVC, '            } catch (SecurityException | IllegalStateException e) {\n'
          '                Log.e(TAG, "Failed to query for shortcuts", e);\n                return null;'),
    (SVC, '                    ShortcutQuery.FLAG_MATCH_MANIFEST | ShortcutQuery.FLAG_MATCH_DYNAMIC);'),
    # Activity starts.
    (SVC, '            if (!canAccessProfile(user.getIdentifier(), "Cannot start activity")) {\n                return;\n'
          '            }\n\n            Intent launchIntent = getMainActivityLaunchIntent(component, user,\n'
          '                    true /* includeArchivedApps */);'),
    (SVC, '                throw new SecurityException("Attempt to launch activity without "\n'
          '                        + " category Intent.CATEGORY_LAUNCHER " + component);'),
    (SVC, '            launchIntent.setSourceBounds(sourceBounds);\n\n'
          '            mActivityTaskManagerInternal.startActivityAsUser(caller, callingPackage,\n'
          '                    callingFeatureId, launchIntent, callingActivityToken /* resultTo */,\n'
          '                    Intent.FLAG_ACTIVITY_NEW_TASK, getActivityOptionsForLauncher(opts),\n'
          '                    user.getIdentifier());'),
    (SVC, '            launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK\n'
          '                    | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);\n'
          '            launchIntent.setPackage(component.getPackageName());'),
    (SVC, '                    if (activityInfo.packageName.equals(component.getPackageName()) &&\n'
          '                            activityInfo.name.equals(component.getClassName())) {\n'
          '                        if (!activityInfo.exported) {\n'
          '                            throw new SecurityException("Cannot launch non-exported components "\n'
          '                                    + component);'),
    (SVC, '                        launchIntent.setPackage(null);\n                        launchIntent.setComponent(component);'),
    (SVC, '            if (startActivityOptions == null) {\n'
          '                return ActivityOptions.makeBasic().setPendingIntentBackgroundActivityStartMode(\n'
          '                                MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle();'),
    (SVC, '            if (activityOptions.getPendingIntentBackgroundActivityStartMode()\n'
          '                    == MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED) {'),
    (SVC, '            return startActivityOptions;\n        }'),
    (SVC, '            if (!canAccessProfile(user.getIdentifier(), "Cannot show app details")) {\n                return;'),
    (SVC, '                    uId = mContext.getPackageManager().getApplicationInfo(\n'
          '                            packageName, PackageManager.MATCH_ANY_USER).uid;'),
    (SVC, '                intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,\n'
          '                        Uri.fromParts("package", packageName, null));\n'
          '                intent.putExtra("uId", uId);\n'
          '                intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);'),
    (SVC, '            if (!canAccessProfile(userId, "Cannot start details activity")) {\n                return;'),
    (SVC, '                            .scheme("market")\n                            .authority("details")\n'
          '                            .appendQueryParameter("id", sessionInfo.appPackageName)'),
    (SVC, '                    .putExtra(Intent.EXTRA_REFERRER, new Uri.Builder().scheme("android-app")\n'
          '                            .authority(callingPackage).build());'),
    (SVC, '                    callingFeatureId, i, callingActivityToken /* resultTo */,\n'
          '                    Intent.FLAG_ACTIVITY_NEW_TASK /* startFlags */,'),
    (ATMS, '                    intent.resolveTypeIfNeeded(mContext.getContentResolver()),\n'
           '                    resultTo, null, 0, startFlags, null, options, userId,\n'
           '                    false /*validateIncomingUser*/);'),
    (ATMS, '        assertPackageMatchesCallingUid(callingPackage);\n'
           '        enforceNotIsolatedCaller("startActivityAsUser");'),
    (ATMS, '        final String msg = "Permission Denial: package=" + packageName\n'
           '                + " does not belong to uid=" + callingUid;'),
    (ATMS, '            return mPmInternal.isSameApp(packageName, callingUid, UserHandle.getUserId(callingUid));'),
    (PMS, '            return isSameApp(packageName, /*flags=*/0, callingUid, userId);'),
    (SVC, '                throw new SecurityException("Permission START_TASKS_FROM_RECENTS required");'),
    (SVC, '                throw new ActivityNotFoundException("Activity could not be found");'),
    (SVC, '                Log.d(TAG, "Unable to get apps, user " + userId + " not unlocked");'),
    (SVC, '                    } catch (RuntimeException e) {\n'
          '                        Log.e(TAG, "Error getting launch intent for " + appInfo.getComponentName(),'),
    # Users, market, private space, installer sessions, dump callbacks, archive options.
    (SVC, '"Can\'t access LauncherUserInfo for another user")) {'),
    (SVC, '"Can\'t access preinstalled packages for another user")) {\n                return new ArrayList<>();'),
    (SVC, '"Can\'t access AppMarketActivity for another user")) {\n                return null;'),
    (SVC, '                return buildAppMarketIntentSenderForUser(user);'),
    (SVC, 'PackageManager.MATCH_SYSTEM_ONLY, callingUid, callingUser);'),
    (SVC, '            verifyCallingPackage(callingPackage);\n            List<SessionInfo> sessionInfos = new ArrayList<>();'),
    (SVC, '            verifyCallingPackage(callingPackage);\n            BroadcastCookie callerInfo =\n'
          '                    new BroadcastCookie(\n                            new UserHandle(getCallingUserId()),'),
    (SVC, '                String name = mContext.getPackageManager().getNameForUid(Binder.getCallingUid());\n'
          '                mDumpCallbacks.register(cb, name);\n            } else {\n'
          '                Log.w(TAG, "caller lacks permissions to registerDumpCallback");'),
    (SVC, '                Log.w(TAG, "caller lacks permissions to unRegisterDumpCallback");'),
    (SVC, '                                OP_ARCHIVE_ICON_OVERLAY,\n                                callingUid,'),
    # The requested-permission rule of the permission helper.
    (PERM_POLICY, 'if (permissionName !in requestedPermissions) {'),
    # The start permission check (ActivityStarter.executeRequest -> ActivityTaskSupervisor).
    (STARTER, '            abort = !mSupervisor.checkStartAnyActivityPermission(intent, aInfo, resultWho,'),
    (SUPERVISOR, '        final int startAnyPerm = mService.checkPermission(START_ANY_ACTIVITY, callingPid,\n                callingUid);\n'
                 '        if (startAnyPerm == PERMISSION_GRANTED || (isCallerRecents && launchingInTask)) {'),
    (SUPERVISOR, '        if (!ignoreTargetSecurity && mService.checkComponentPermission(activityInfo.permission,\n'
                 '                callingPid, callingUid, activityInfo.getUid(), activityInfo.exported)\n'
                 '                == PERMISSION_DENIED) {\n            return ACTIVITY_RESTRICTION_PERMISSION;'),
    (SUPERVISOR, '            } else if (!aInfo.exported) {\n                msg = "Permission Denial: starting " + intent.toString()\n'
                 '                        + " from " + callerApp + " (pid=" + callingPid\n                        + ", uid=" + callingUid + ")"\n'
                 '                        + " not exported from uid " + aInfo.getUid();\n            } else {\n'
                 '                msg = "Permission Denial: starting " + intent.toString()\n'
                 '                        + " from " + callerApp + " (pid=" + callingPid\n                        + ", uid=" + callingUid + ")"\n'
                 '                        + " requires " + aInfo.permission;'),
    (SUPERVISOR, '        ACTION_TO_RUNTIME_PERMISSION.put(MediaStore.ACTION_IMAGE_CAPTURE,\n                Manifest.permission.CAMERA);\n'
                 '        ACTION_TO_RUNTIME_PERMISSION.put(MediaStore.ACTION_MOTION_PHOTO_CAPTURE,\n                Manifest.permission.CAMERA);\n'
                 '        ACTION_TO_RUNTIME_PERMISSION.put(MediaStore.ACTION_VIDEO_CAPTURE,\n                Manifest.permission.CAMERA);\n'
                 '        ACTION_TO_RUNTIME_PERMISSION.put(Intent.ACTION_CALL,\n                Manifest.permission.CALL_PHONE);\n    }'),
    (ACTIVITY_MANAGER, '        if (owningUid >= 0 && UserHandle.isSameApp(uid, owningUid)) {\n            return PackageManager.PERMISSION_GRANTED;'),
    (ACTIVITY_MANAGER, '        if (!exported) {\n            /*'),
    (ACTIVITY_MANAGER, '        if (permission == null) {\n            return PackageManager.PERMISSION_GRANTED;\n        }'),
    (COMPONENT_INFO, '        return shouldRunInPccSandbox() ? applicationInfo.pccUid : applicationInfo.uid;'),
    (WPC, '    public String toString() {\n        return mOwner.toString();'),
    (PROCESS_RECORD, '        sb.append("ProcessRecord{");\n        sb.append(Integer.toHexString(System.identityHashCode(this)));\n        sb.append(\' \');'),
    (PROCESS_RECORD, '        sb.append(mPid);\n        sb.append(\':\');\n        sb.append(processName);\n        sb.append(\'/\');'),
    (PROCESS_RECORD, '            sb.append(\'u\');\n            sb.append(userId);\n            int appId = UserHandle.getAppId(info.uid);'),
    # Implicit starts resolve with MATCH_DEFAULT_ONLY.
    (SUPERVISOR, '            int modifiedFlags = flags\n                    | PackageManager.MATCH_DEFAULT_ONLY | ActivityManagerService.STOCK_PM_FLAGS;'),
    # App-defined permissions (AppIdPermissionPolicy) and the definitions PackageParser reports.
    (PERM_POLICY, '        if (permission.isNormal) {'),
    (PERM_POLICY, '        } else if (permission.isSignature || permission.isInternal) {'),
    (PERM_POLICY, '        // - it has the same set of signing certificates as the source package'),
    (PERM_POLICY, '                setPermissionFlags(appId, userId, permissionName, PermissionFlags.INSTALL_REVOKED)'),
    (PARSER, '        if ((flags&PackageManager.GET_PERMISSIONS) != 0) {'),
    # A package that redeclares a permission another signer owns is not installed: the owner's definition stands.
    (INSTALL_HELPER, '                    if (!doesSignatureMatchForPermissions(sourcePackageName, parsedPackage,\n'
                     '                            scanFlags)) {'),
    (INSTALL_HELPER, '                            throw new PrepareFailure(INSTALL_FAILED_DUPLICATE_PERMISSION,\n'
                     '                                    "Package "\n'
                     '                                            + parsedPackage.getPackageName()\n'
                     '                                            + " attempting to redeclare permission "'),
    # A start refused by result is not thrown: ActivityStarter's START_PERMISSION_DENIED, dropped by LauncherAppsImpl,
    # and turned into an exception only by Instrumentation.checkStartActivityResult (Activity.startActivity's path).
    (STARTER, '                SafeActivityOptions.abort(mRequest.activityOptions);\n                return START_PERMISSION_DENIED;'),
    (STARTER, '                        + ") when starting: " + intent.toString());\n                err = START_PERMISSION_DENIED;'),
    (SVC, '            launchIntent.setSourceBounds(sourceBounds);\n\n'
          '            mActivityTaskManagerInternal.startActivityAsUser(caller, callingPackage,\n'
          '                    callingFeatureId, launchIntent, callingActivityToken /* resultTo */,'),
    (CLIENT, '            mService.startActivityAsUser(caller, mContext.getIApplicationThread(),\n'
             '                    mContext.getPackageName(), mContext.getAttributionTag(),\n'
             '                    component, sourceBounds, opts, user);'),
    (FB + 'core/java/android/app/Instrumentation.java', '            case ActivityManager.START_PERMISSION_DENIED:\n'
                                                       '                throw new SecurityException("Not allowed to start activity "'),
    # LauncherActivityInfo.getIcon dereferences the entry's ApplicationInfo.
    (COMPONENT_INFO, '        return icon != 0 ? icon : applicationInfo.icon;'),
    (COMPONENT_INFO, '    @Override public ApplicationInfo getApplicationInfo() {\n        return applicationInfo;'),
    (PACKAGE_ITEM_INFO, '        return pm.loadItemIcon(this, getApplicationInfo());'),
    # The installer callback's teardown goes through PackageInstaller (null installer here).
    (CLIENT, '                    mPm.getPackageInstaller().unregisterSessionCallback(delegate.mCallback);'),
    (INSTALLER, '        Objects.requireNonNull(installer, "installer cannot be null");'),
    # The release configuration the flag values come from.
    (RELEASE + 'release_configs/cp2a.textproto', 'inherits: "cp1a"'),
    (RELEASE + 'release_configs/cp2a.textproto', 'inherits: "mainline_2026_04"'),
    (RELEASE + 'release_configs/cp1a.textproto', 'inherits: "bp4a"'),
    (RELEASE + 'release_configs/bp4a.textproto', 'inherits: "bp3a"'),
    (RELEASE + 'release_configs/bp3a.textproto', 'inherits: "bp2a"'),
    (RELEASE + 'release_configs/bp2a.textproto', 'inherits: "bp1a"'),
    (RELEASE + 'release_configs/bp1a.textproto', 'inherits: "ap4a"'),
    (FB + 'core/java/android/security/flags.aconfig', 'name: "app_lock_apis"'),
    (FB + 'core/java/android/content/pm/flags.aconfig', 'name: "app_lock_shortcut_removal"'),
]

# (repo file, text): the adapter-side facts the event relay and the candidate query rely on.
PM_ADAPTER = BRIDGE / 'package-manager/java/PackageManagerAdapter.java'
NATIVE_EVENTS = BRIDGE / 'package-manager/jni/package_cache_invalidator.cpp'
NATIVE_BMS = BRIDGE / 'package-manager/jni/oh_bundle_mgr_client.cpp'
NATIVE_PERMS = BRIDGE / 'package-manager/jni/permission_mapper.cpp'
CONVERTER = BRIDGE / 'activity/java/IntentWantConverter.java'
BMS_PATCH = ROOT / 'src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/base_bundle_installer.cpp.patch'
REPO_PINS = [
    # BMS's implicit query and the visibility permission an APK gets for QUERY_ALL_PACKAGES.
    (NATIVE_BMS, '        if (j.contains("action")) {\n            want.SetAction(j["action"].get<std::string>());'),
    (NATIVE_BMS, '    bool result = bundleMgr_->QueryAbilityInfos(want, flags,'),
    (NATIVE_PERMS, '{"android.permission.QUERY_ALL_PACKAGES",       "ohos.permission.GET_BUNDLE_INFO"},'),
    (CONVERTER, '        map(Intent.ACTION_MAIN, "ohos.want.action.home");'),
    # The product's implicit start: IntentWantConverter's explicit OH targets for settings actions.
    (CONVERTER, '        if (component == null && params.bundleName == null) {\n            applyExplicitTarget(intent, params);'),
    (CONVERTER, '        if ("android.settings.SETTINGS".equals(a)) {\n            params.bundleName = OH_SETTINGS_BUNDLE;'),
    (CONVERTER, '        } else if ("android.settings.APPLICATION_DETAILS_SETTINGS".equals(a)) {'),
    (CONVERTER, '            params.bundleName = OH_SETTINGS_BUNDLE;\n            params.abilityName = OH_SETTINGS_BUNDLE + ".MainAbility";'),
    (BRIDGE / 'activity/java/ActivityTaskManagerAdapter.java', '            IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(intent);'),
    # The native query: "" without a BMS connection or for BMS's false (never cached); "[]" or a list is the answer.
    (NATIVE_BMS, '    if (!connect()) {\n        LOGW("queryAbilityInfos: BMS connect failed -- no answer");\n        return "";'),
    # The native "qa" cache is read before the connection; samgr's BMS check asks every time and never starts BMS.
    (NATIVE_BMS, '    const std::string key = InfoCacheKey("qa", wantJson, flags);\n    std::string cached;\n'
                 '    if (InfoCacheGet(key, &cached)) return cached;\n'),
    (NATIVE_BMS, '    bool present = samgr->CheckSystemAbility(said) != nullptr;'),
    (NATIVE_BMS, '        LOGW("queryAbilityInfos: BMS answered false (refused, no match or failed transaction) -- not cached");\n'
                 '        return "";'),
    # BMS's record of a bundle carries its bundleType; the APK installer marks every bundle it installs APP_ANDROID.
    (NATIVE_BMS, '    appInfoJson["bundleType"] = static_cast<int32_t>(info.applicationInfo.bundleType);'),
    (NATIVE_BMS, '    a["bundleType"] = static_cast<int32_t>(app.bundleType);'),
    (BRIDGE / 'package-manager/jni/apk_bundle_parser.cpp', '    appInfo.bundleType = BundleType::APP_ANDROID;'),
    (ROOT / 'src/ohos_patches/foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/'
            'application_info.h.patch', '+    APP_ANDROID = 10,'),
    # PackageInfoBuilder: an OH-native ability from BMS has no ApplicationInfo.
    (BRIDGE / 'package-manager/java/PackageInfoBuilder.java', '                ri.activityInfo = activityInfoFromAbility(abilityJson, bundleName, null, route);'),
    # The APK installer: filter actions verbatim, plus the OH launcher action for MAIN/LAUNCHER; no Android permission.
    (BMS_PATCH, '+                                for (const auto &act : ab["actions"]) {\n'
                '+                                    skill.actions.push_back(act.get<std::string>());'),
    (BMS_PATCH, '+                            const bool declaredLauncher = ab.value("isMainAbility", false);\n'
                '+                            const bool enabled = entry.fromBase ||\n'
                '+                                (ab.value("enabled", false) && j.value("applicationEnabled", true));\n'
                '+                            if (!enabled) continue;'),
    (BMS_PATCH, '+                            const bool visible = entry.fromBase || ab.value("exported", false);\n'
                '+                            const bool isEntry = declaredLauncher && enabled && visible && moduleInfo.mainAbility.empty();\n'
                '+                            const bool isLauncher = entry.fromBase ? declaredLauncher : isEntry;'),
    (BMS_PATCH, '+                            innerAbility.visible = visible;\n'
                '+                            innerAbility.enabled = enabled;\n'
                '+                            innerAbility.isLauncherAbility = isLauncher;'),
    (BMS_PATCH, '+                            if (isLauncher) {\n'
                '+                                skill.actions.push_back("ohos.want.action.home");'),
]

def repo_pin_failures(path, source):
    return [f'FAIL repo pin {path.relative_to(ROOT)}: {text.strip()[:70]!r}'
            for pinned_path, text in REPO_PINS if pinned_path == path and text not in source]


def enabled_pin_kills_constant_true():
    source = BMS_PATCH.read_text()
    evaluated = '+                            innerAbility.enabled = enabled;'
    if source.count(evaluated) != 1 or repo_pin_failures(BMS_PATCH, source):
        print('MUTATION ERROR BMS ability enabled must use evaluated value')
        return False
    mutant = source.replace(evaluated, '+                            innerAbility.enabled = true;')
    killed = bool(repo_pin_failures(BMS_PATCH, mutant))
    print(f'MUTATION {"KILLED" if killed else "SURVIVED"} BMS ability enabled must use evaluated value')
    return killed


OH_ROOTS = ('~/ohos', '~/ohos', '~/ohos')
CES = 'base/notification/common_event_service/'
BMS = 'foundation/bundlemanager/bundle_framework/services/bundlemgr/src/'
BMS_INNER = 'foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_core/'
BMS_BASE = 'foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/'
OH_PINS = [
    # QueryAbilityInfos lists other bundles only to a caller with GET_BUNDLE_INFO(_PRIVILEGED).
    (BMS + 'bundle_mgr_host_impl.cpp', '    if (!BundlePermissionMgr::VerifyCallingPermissionsForAll({Constants::PERMISSION_GET_BUNDLE_INFO_PRIVILEGED,\n'
                                       '        Constants::PERMISSION_GET_BUNDLE_INFO}) &&\n'
                                       '        !BundlePermissionMgr::IsBundleSelfCalling(want.GetElement().GetBundleName())) {'),
    # Its false is also "no match"; a non-system API-9+ caller gets true with nothing.
    (BMS + 'bundle_mgr_host_impl.cpp', '        bmsExtensionClient->QueryAbilityInfos(want, flags, userId, abilityInfos);\n    }\n'
                                       '    return !abilityInfos.empty();'),
    # The proxy answers false for a failed transaction too: the bool cannot tell the two apart.
    (BMS_INNER + 'src/bundlemgr/bundle_mgr_proxy.cpp', '    if (!GetVectorFromParcelIntelligent<AbilityInfo>(\n'
                                                     '        BundleMgrInterfaceCode::QUERY_ABILITY_INFOS_MUTI_PARAM, data, abilityInfos)) {'),
    (BMS_INNER + 'src/bundlemgr/bundle_mgr_proxy.cpp', '    MessageParcel reply;\n    if (!SendTransactCmd(code, data, reply)) {\n'
                                                     '        return false;\n    }\n\n    if (!reply.ReadBool()) {'),
    # ApplicationInfo crosses IPC with its bundleType.
    (BMS_BASE + 'src/application_info.cpp', '    bundleType = static_cast<BundleType>(parcel.ReadInt32());'),
    (BMS_BASE + 'src/application_info.cpp', '    WRITE_PARCEL_AND_RETURN_FALSE_IF_FAIL(Int32, parcel, static_cast<int32_t>(bundleType));'),
]

# The release flags the adapter's answers depend on: (aconfig package, flag) -> 'ENABLED', or None for no value in
# the cp2a release chain (the declaration's default, DISABLED).
RELEASE_CHAIN = ['mainline_2026_04', 'mainline_2026_03', 'mainline_2026_02', 'mainline_2026_01', 'cp2a', 'cp1a',
                 'bp4a', 'bp3a', 'bp2a', 'bp1a', 'ap4a', 'ap3a', 'ap2a']
FLAGS = {
    ('android.multiuser', 'disable_private_space_items_on_home'): 'ENABLED',
    ('android.multiuser', 'enable_permission_to_access_hidden_profiles'): 'ENABLED',
    ('android.multiuser', 'add_launcher_user_config'): 'ENABLED',
    ('android.content.pm', 'archiving'): 'ENABLED',
    ('android.security', 'app_lock_apis'): None,
    ('android.content.pm', 'app_lock_shortcut_removal'): None,
}

# Protection levels (core AndroidManifest.xml) the permission answers rely on.
PROTECTION = {
    'INTERACT_ACROSS_USERS_FULL': 'signature|installer|module|role',
    'ACCESS_SHORTCUTS': 'signature|role|recents',
    'START_TASKS_FROM_RECENTS': 'signature|privileged|recents',
    'READ_FRAME_BUFFER': 'signature|recents',
    'ACCESS_HIDDEN_PROFILES_FULL': 'signature|privileged',
    'ACCESS_HIDDEN_PROFILES': 'normal',
    'INTERNET': 'normal|instant',
    'START_ANY_ACTIVITY': 'signature',
    'CAMERA': 'dangerous|instant',
}

# name -> (AOSP file, constant name): the right-hand side of `public static final <type> NAME = <rhs>;`.
CONSTANTS = {
    'LAUNCHER_APPS_SERVICE': (CONTEXT, 'LAUNCHER_APPS_SERVICE'),
    'ACTION_MAIN': (INTENT, 'ACTION_MAIN'),
    'ACTION_VIEW': (INTENT, 'ACTION_VIEW'),
    'ACTION_CREATE_SHORTCUT': (INTENT, 'ACTION_CREATE_SHORTCUT'),
    'CATEGORY_LAUNCHER': (INTENT, 'CATEGORY_LAUNCHER'),
    'EXTRA_REFERRER': (INTENT, 'EXTRA_REFERRER'),
    'FLAG_ACTIVITY_NEW_TASK': (INTENT, 'FLAG_ACTIVITY_NEW_TASK'),
    'FLAG_ACTIVITY_RESET_TASK_IF_NEEDED': (INTENT, 'FLAG_ACTIVITY_RESET_TASK_IF_NEEDED'),
    'FLAG_ACTIVITY_CLEAR_TASK': (INTENT, 'FLAG_ACTIVITY_CLEAR_TASK'),
    'MATCH_DISABLED_COMPONENTS': (PKG_MANAGER, 'MATCH_DISABLED_COMPONENTS'),
    'MATCH_UNINSTALLED_PACKAGES': (PKG_MANAGER, 'MATCH_UNINSTALLED_PACKAGES'),
    'MATCH_DIRECT_BOOT_UNAWARE': (PKG_MANAGER, 'MATCH_DIRECT_BOOT_UNAWARE'),
    'MATCH_DIRECT_BOOT_AWARE': (PKG_MANAGER, 'MATCH_DIRECT_BOOT_AWARE'),
    'MATCH_SYSTEM_ONLY': (PKG_MANAGER, 'MATCH_SYSTEM_ONLY'),
    'MATCH_ANY_USER': (PKG_MANAGER, 'MATCH_ANY_USER'),
    'MATCH_ARCHIVED_PACKAGES': (PKG_MANAGER, 'MATCH_ARCHIVED_PACKAGES'),
    'COMPONENT_ENABLED_STATE_DEFAULT': (PKG_MANAGER, 'COMPONENT_ENABLED_STATE_DEFAULT'),
    'COMPONENT_ENABLED_STATE_ENABLED': (PKG_MANAGER, 'COMPONENT_ENABLED_STATE_ENABLED'),
    'COMPONENT_ENABLED_STATE_DISABLED': (PKG_MANAGER, 'COMPONENT_ENABLED_STATE_DISABLED'),
    'COMPONENT_ENABLED_STATE_DISABLED_USER': (PKG_MANAGER, 'COMPONENT_ENABLED_STATE_DISABLED_USER'),
    'COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED': (PKG_MANAGER, 'COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED'),
    'FLAG_SYSTEM': (APP_INFO, 'FLAG_SYSTEM'),
    'FLAG_UPDATED_SYSTEM_APP': (APP_INFO, 'FLAG_UPDATED_SYSTEM_APP'),
    'ACTION_APPLICATION_DETAILS_SETTINGS': (SETTINGS, 'ACTION_APPLICATION_DETAILS_SETTINGS'),
    'SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED': (SETTINGS, 'SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED'),
    'MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED': (OPTIONS, 'MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED'),
    'MODE_BACKGROUND_ACTIVITY_START_ALLOWED': (OPTIONS, 'MODE_BACKGROUND_ACTIVITY_START_ALLOWED'),
    'MODE_BACKGROUND_ACTIVITY_START_DENIED': (OPTIONS, 'MODE_BACKGROUND_ACTIVITY_START_DENIED'),
    'PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI': (WINDOW_MANAGER, 'PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI'),
    'PS_SETTINGS_INTENT': (SVC, 'PS_SETTINGS_INTENT'),
    'PER_USER_RANGE': (USER_HANDLE, 'PER_USER_RANGE'),
    'SYSTEM_UID': (PROCESS, 'SYSTEM_UID'),
    'FIRST_APPLICATION_UID': (PROCESS, 'FIRST_APPLICATION_UID'),
    'CATEGORY_DEFAULT': (INTENT, 'CATEGORY_DEFAULT'),
    'MATCH_DEFAULT_ONLY': (PKG_MANAGER, 'MATCH_DEFAULT_ONLY'),
    'GET_PERMISSIONS': (PKG_MANAGER, 'GET_PERMISSIONS'),
    'GET_SIGNING_CERTIFICATES': (PKG_MANAGER, 'GET_SIGNING_CERTIFICATES'),
    'SIGNATURE_MATCH': (PKG_MANAGER, 'SIGNATURE_MATCH'),
    'PROTECTION_NORMAL': (PERMISSION_INFO, 'PROTECTION_NORMAL'),
    'PROTECTION_DANGEROUS': (PERMISSION_INFO, 'PROTECTION_DANGEROUS'),
    'PROTECTION_SIGNATURE': (PERMISSION_INFO, 'PROTECTION_SIGNATURE'),
    'PROTECTION_MASK_BASE': (PERMISSION_INFO, 'PROTECTION_MASK_BASE'),
}

# The adapter's own copies of AOSP constants it cannot import from the server: (adapter text, constant).
ADAPTER_CONSTANTS = [
    ('private static final String PS_SETTINGS_INTENT = %s;', 'PS_SETTINGS_INTENT'),
    ('private static final String PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI =\n            %s;',
     'PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI'),
]

# The parts of AOSP sources compiled as they are (start line; each runs to its closing brace at class indentation,
# a field initializer to its "};").
CLIENT_PARTS = [
    '    public static abstract class Callback {\n',
    '    public static class ShortcutQuery {\n',
    '    public LauncherApps(Context context, ILauncherApps service) {\n',
    '    public LauncherApps(Context context) {\n',
    '    private void logErrorForInvalidProfileAccess(@NonNull UserHandle target) {\n',
    '    public List<UserHandle> getProfiles() {\n',
    '    public List<LauncherActivityInfo> getActivityList(String packageName, UserHandle user) {\n',
    '    public PendingIntent getMainActivityLaunchIntent(@NonNull ComponentName component,\n',
    '    public final LauncherUserInfo getLauncherUserInfo(@NonNull UserHandle userHandle) {\n',
    '    public IntentSender getAppMarketActivityIntent(@Nullable String packageName,\n',
    '    public List<String> getPreInstalledSystemPackages(@NonNull UserHandle userHandle) {\n',
    '    public IntentSender getPrivateSpaceSettingsIntent() {\n',
    '    public LauncherActivityInfo resolveActivity(Intent intent, UserHandle user) {\n',
    '    public void startMainActivity(ComponentName component, UserHandle user, Rect sourceBounds,\n',
    '    public @NonNull Map<ComponentName, Intent> getActivityLaunchIntentForAllApps(\n',
    '    public @NonNull List<ShortcutInfo> getAvailableShortcuts(@NonNull UserHandle user) {\n',
    '    public void startPackageInstallerSessionDetailsActivity(@NonNull SessionInfo sessionInfo,\n',
    '    public void startAppDetailsActivity(ComponentName component, UserHandle user,\n',
    '    public List<LauncherActivityInfo> getShortcutConfigActivityList(@Nullable String packageName,\n',
    '    private List<LauncherActivityInfo> convertToActivityList(\n',
    '    public boolean isPackageEnabled(String packageName, UserHandle user) {\n',
    '    public ApplicationInfo getApplicationInfo(@NonNull String packageName,\n',
    '    public LauncherApps.AppUsageLimit getAppUsageLimit(@NonNull String packageName,\n',
    '    public boolean isActivityEnabled(ComponentName component, UserHandle user) {\n',
    '    public boolean hasShortcutHostPermission() {\n',
    '    public void pinShortcuts(@NonNull String packageName, @NonNull List<String> shortcutIds,\n',
    '    public void startShortcut(@NonNull String packageName, @NonNull String shortcutId,\n',
    '    private void startShortcut(@NonNull String packageName, @NonNull String shortcutId,\n',
    '    public void registerCallback(Callback callback) {\n',
    '    public void registerCallback(Callback callback, Handler handler) {\n',
    '    public void unregisterCallback(Callback callback) {\n',
    '    private int findCallbackLocked(Callback callback) {\n',
    '    private void removeCallbackLocked(Callback callback) {\n',
    '    private void addCallbackLocked(Callback callback, Handler handler) {\n',
    '    private final IOnAppsChangedListener.Stub mAppsChangedListener =\n',
    '    private static class CallbackMessageHandler extends Handler {\n',
    '    public @NonNull List<SessionInfo> getAllPackageInstallerSessions() {\n',
    '    public static final class AppUsageLimit implements Parcelable {\n',
]
CLIENT_CONSTANTS = ('    static final String TAG = "LauncherApps";\n    static final boolean DEBUG = false;\n')
CLIENT_KEY = '    private static final String LAUNCHER_USER_INFO_EXTRA_KEY = "launcher_user_info";\n'
CLIENT_FIELDS = ('    private final Context mContext;\n'
                 '    @UnsupportedAppUsage(maxTargetSdk = Build.VERSION_CODES.P, trackingBug = 115609023)\n'
                 '    private final ILauncherApps mService;\n    @UnsupportedAppUsage\n'
                 '    private final PackageManager mPm;\n    private final UserManager mUserManager;\n\n'
                 '    private final List<CallbackMessageHandler> mCallbacks = new ArrayList<>();\n')
LAI_PARTS = [
    '    LauncherActivityInfo(Context context, LauncherActivityInfoInternal internal) {\n',
    '    public ComponentName getComponentName() {\n',
    '    public UserHandle getUser() {\n',
    '    public @FloatRange(from = 0.0, to = 1.0) float getLoadingProgress() {\n',
    '    public ActivityInfo getActivityInfo() {\n',
    '    public ApplicationInfo getApplicationInfo() {\n',
    '    public String getName() {\n',
    '    public boolean supportsMultiInstance() {\n',
    '    public Drawable getIcon(int density) {\n',
]
LAI_FIELDS = '    private final PackageManager mPm;\n    private final LauncherActivityInfoInternal mInternal;\n'

CLIENT_HEAD = r'''package android.content.pm;

import static android.Manifest.permission;

import android.annotation.FlaggedApi;
import android.annotation.IntDef;
import android.annotation.NonNull;
import android.annotation.Nullable;
import android.annotation.RequiresPermission;
import android.annotation.SystemApi;
import android.app.PendingIntent;
import android.compat.annotation.UnsupportedAppUsage;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentSender;
import android.content.LocusId;
import android.content.pm.PackageInstaller.SessionInfo;
import android.content.pm.PackageManager.ApplicationInfoFlagsBits;
import android.content.pm.PackageManager.NameNotFoundException;
import android.graphics.Rect;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Parcel;
import android.os.Parcelable;
import android.os.RemoteException;
import android.os.ServiceManager;
import android.os.UserHandle;
import android.os.UserManager;
import android.util.Log;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/** A slice of AOSP 17 LauncherApps: its constants, fields and the members below are cut from the AOSP source. */
public class LauncherApps {
'''

LAI_HEAD = r'''package android.content.pm;

import android.annotation.FloatRange;
import android.annotation.NonNull;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager.NameNotFoundException;
import android.content.res.Resources;
import android.graphics.drawable.Drawable;
import android.os.UserHandle;

/** LauncherActivityInfo's constructor and accessors, cut from the AOSP source. */
public class LauncherActivityInfo {
'''

SERVICE_MANAGER = r'''package android.os;

/** ServiceManager.getService -> sServiceManager (OHServiceManager) -> lookupAdapter(name). */
public final class ServiceManager {
    public static IBinder getService(String name) {
        return adapter.core.OHServiceManagerSlice.lookup(name);
    }
}
'''


def fixtures(c):
    return {
        'android.annotation.NonNull': '@interface NonNull {}',
        'android.annotation.Nullable': '@interface Nullable {}',
        'android.annotation.SystemApi': '''@interface SystemApi {
            enum Client { PRIVILEGED_APPS, MODULE_LIBRARIES, SYSTEM_SERVER } Client client() default Client.PRIVILEGED_APPS; }''',
        'libcore.util.NonNull': '''@java.lang.annotation.Target({java.lang.annotation.ElementType.TYPE_USE, java.lang.annotation.ElementType.METHOD,
            java.lang.annotation.ElementType.PARAMETER, java.lang.annotation.ElementType.FIELD}) @interface NonNull {}''',
        'libcore.util.Nullable': '''@java.lang.annotation.Target({java.lang.annotation.ElementType.TYPE_USE, java.lang.annotation.ElementType.METHOD,
            java.lang.annotation.ElementType.PARAMETER, java.lang.annotation.ElementType.FIELD}) @interface Nullable {}''',
        'android.annotation.FlaggedApi': '@interface FlaggedApi { String value(); }',
        'android.annotation.IntDef': '@interface IntDef { boolean flag() default false; String[] prefix() default {}; int[] value() default {}; }',
        'android.annotation.FloatRange': '@interface FloatRange { double from() default 0; double to() default 0; }',
        'android.annotation.RequiresPermission': '@interface RequiresPermission { String value() default ""; }',
        'android.compat.annotation.UnsupportedAppUsage': '@interface UnsupportedAppUsage { int maxTargetSdk() default 0; long trackingBug() default 0; }',
        'android.Manifest': '''class Manifest { public static final class permission {
            public static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";
            public static final String ACCESS_SHORTCUTS = "android.permission.ACCESS_SHORTCUTS"; } }''',
        'android.os.Build': 'class Build { public static class VERSION_CODES { public static final int P = 28; } }',
        'android.multiuser.Flags': '''class Flags { public static final String FLAG_ADD_LAUNCHER_USER_CONFIG = "android.multiuser.add_launcher_user_config";
            public static boolean addLauncherUserConfig() { throw new AssertionError("a listener callback ran"); } }''',
        'android.content.pm.Flags': 'class Flags {}',
        'android.os.Environment': '''class Environment {
            public static java.io.File getExternalStorageDirectory() { throw new AssertionError("Environment"); }
            public static java.io.File getLegacyExternalStorageDirectory() { throw new AssertionError("Environment"); }
            public static boolean isExternalStorageEmulated() { throw new AssertionError("Environment"); } }''',
        'android.os.StrictMode': '''class StrictMode {
            public static void onFileUriExposed(android.net.Uri u, String l) { throw new AssertionError("StrictMode"); }
            public static void onContentUriWithoutPermission(android.net.Uri u, String l) { throw new AssertionError("StrictMode"); } }''',
        # In process nothing is parceled.
        'android.os.Parcel': '''class Parcel {
            public int readInt() { throw new AssertionError("Parcel"); } public void writeInt(int v) { throw new AssertionError("Parcel"); }
            public long readLong() { throw new AssertionError("Parcel"); } public void writeLong(long v) { throw new AssertionError("Parcel"); }
            public float readFloat() { throw new AssertionError("Parcel"); } public void writeFloat(float v) { throw new AssertionError("Parcel"); }
            public boolean readBoolean() { throw new AssertionError("Parcel"); } public void writeBoolean(boolean v) { throw new AssertionError("Parcel"); }
            public String readString() { throw new AssertionError("Parcel"); } public void writeString(String v) { throw new AssertionError("Parcel"); }
            public String readString8() { throw new AssertionError("Parcel"); } public void writeString8(String v) { throw new AssertionError("Parcel"); }
            public <T> T readTypedObject(Parcelable.Creator<T> c) { throw new AssertionError("Parcel"); }
            public <T extends Parcelable> void writeTypedObject(T v, int flags) { throw new AssertionError("Parcel"); } }''',
        'android.os.Parcelable': '''interface Parcelable { int describeContents(); void writeToParcel(Parcel dest, int flags);
            interface Creator<T> { T createFromParcel(Parcel source); T[] newArray(int size); } }''',
        'android.util.Log': '''class Log { public static final java.util.List<String> lines = new java.util.ArrayList<>();
            public static int v(String t, String m) { lines.add("V " + m); return 0; }
            public static int i(String t, String m) { lines.add("I " + m); return 0; }
            public static int d(String t, String m) { lines.add("D " + m); return 0; }
            public static int w(String t, String m) { lines.add("W " + m); return 0; }
            public static int w(String t, String m, Throwable e) { lines.add("W " + m); return 0; } }''',
        'android.text.TextUtils': '''class TextUtils {
            public static boolean isEmpty(CharSequence str) { return str == null || str.length() == 0; } }''',
        'com.android.internal.util.Preconditions': '''class Preconditions {
            public static <T extends CharSequence> T checkStringNotEmpty(final T string, final Object errorMessage) {
                if (android.text.TextUtils.isEmpty(string)) throw new IllegalArgumentException(String.valueOf(errorMessage));
                return string; } }''',
        'com.android.internal.infra.AndroidFuture': 'class AndroidFuture<T> {}',
        'android.app.ActivityThread': '''class ActivityThread { public static String packageName; public static Application app;
            public static String currentPackageName() { return packageName; }
            public static String currentProcessName() { return packageName; }
            public static Application currentApplication() { return app; } }''',
        'android.app.Application': '''class Application { public final android.content.ContentResolver resolver = new android.content.ContentResolver();
            public android.content.ContentResolver getContentResolver() { return resolver; } }''',
        'android.app.IApplicationThread': 'interface IApplicationThread {}',
        'android.app.PendingIntent': 'class PendingIntent {}',
        'android.app.ProfilerInfo': 'class ProfilerInfo {}',
        'android.app.ActivityOptions': '''class ActivityOptions {
            public static final int MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED = %(MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED)s,
                MODE_BACKGROUND_ACTIVITY_START_ALLOWED = %(MODE_BACKGROUND_ACTIVITY_START_ALLOWED)s,
                MODE_BACKGROUND_ACTIVITY_START_DENIED = %(MODE_BACKGROUND_ACTIVITY_START_DENIED)s;
            public static final String KEY = "test.pendingIntentBackgroundActivityStartMode";
            private int mode;
            public static ActivityOptions makeBasic() { return new ActivityOptions(); }
            public static ActivityOptions fromBundle(android.os.Bundle b) { ActivityOptions o = new ActivityOptions(); o.mode = b.getInt(KEY, 0); return o; }
            public ActivityOptions setPendingIntentBackgroundActivityStartMode(int m) { mode = m; return this; }
            public int getPendingIntentBackgroundActivityStartMode() { return mode; }
            public android.os.Bundle toBundle() { android.os.Bundle b = new android.os.Bundle(); b.putInt(KEY, mode); return b; } }''' % c,
        'android.content.Context': '''class Context { public static final String LAUNCHER_APPS_SERVICE = %(LAUNCHER_APPS_SERVICE)s;
            private final String pkg; public android.os.IBinder activityToken;
            public final android.app.IApplicationThread thread = new android.app.IApplicationThread() {};
            public final android.content.pm.PackageManager pm = new android.content.pm.PackageManager();
            public final android.os.UserManager um = new android.os.UserManager();
            public Context(String pkg) { this.pkg = pkg; }
            public String getPackageName() { return pkg; }
            public android.content.pm.PackageManager getPackageManager() { return pm; }
            public <T> T getSystemService(Class<T> c) { if (c == android.os.UserManager.class) return c.cast(um); throw new AssertionError("getSystemService " + c); }
            public int checkSelfPermission(String p) { throw new AssertionError("checkSelfPermission " + p); }
            public android.os.IBinder getActivityToken() { return activityToken; }
            public android.app.IApplicationThread getIApplicationThread() { return thread; }
            public String getAttributionTag() { return "launcher"; } }''' % c,
        'android.content.ContentResolver': 'class ContentResolver { public static final String SCHEME_CONTENT = "content"; }',
        'android.content.ActivityNotFoundException': '''class ActivityNotFoundException extends RuntimeException {
            public ActivityNotFoundException(String m) { super(m); } }''',
        'android.content.IntentSender': 'class IntentSender {}',
        'android.content.LocusId': 'class LocusId {}',
        'android.content.ComponentName': '''class ComponentName { private final String mPackage, mClass;
            public ComponentName(String pkg, String cls) {
                if (pkg == null) throw new NullPointerException("package name is null");
                if (cls == null) throw new NullPointerException("class name is null");
                mPackage = pkg; mClass = cls; }
            public String getPackageName() { return mPackage; } public String getClassName() { return mClass; }
            public boolean equals(Object o) { return o instanceof ComponentName && ((ComponentName) o).mPackage.equals(mPackage) && ((ComponentName) o).mClass.equals(mClass); }
            public int hashCode() { return mPackage.hashCode() + mClass.hashCode(); }
            public String toString() { return "ComponentInfo{" + mPackage + "/" + mClass + "}"; } }''',
        'android.content.Intent': '''class Intent {
            public static final String ACTION_MAIN = %(ACTION_MAIN)s, ACTION_VIEW = %(ACTION_VIEW)s, CATEGORY_DEFAULT = %(CATEGORY_DEFAULT)s,
                ACTION_CREATE_SHORTCUT = %(ACTION_CREATE_SHORTCUT)s, CATEGORY_LAUNCHER = %(CATEGORY_LAUNCHER)s,
                EXTRA_REFERRER = %(EXTRA_REFERRER)s;
            public static final int FLAG_ACTIVITY_NEW_TASK = %(FLAG_ACTIVITY_NEW_TASK)s,
                FLAG_ACTIVITY_RESET_TASK_IF_NEEDED = %(FLAG_ACTIVITY_RESET_TASK_IF_NEEDED)s,
                FLAG_ACTIVITY_CLEAR_TASK = %(FLAG_ACTIVITY_CLEAR_TASK)s;
            private String action, pkg, type; private ComponentName component; private int flags;
            private final java.util.Set<String> categories = new java.util.LinkedHashSet<>();
            private android.net.Uri data; private android.graphics.Rect bounds;
            public final java.util.Map<String, Object> extras = new java.util.LinkedHashMap<>();
            public Intent() {} public Intent(String action) { this.action = action; }
            public Intent(Intent o) { action = o.action; pkg = o.pkg; type = o.type; component = o.component; flags = o.flags;
                categories.addAll(o.categories); data = o.data; bounds = o.bounds; extras.putAll(o.extras); }
            public Intent(String action, android.net.Uri uri) { this.action = action; data = uri; }
            public Intent addCategory(String c) { categories.add(c); return this; }
            public Intent setPackage(String p) { pkg = p; return this; }
            public Intent setComponent(ComponentName c) { component = c; return this; }
            public Intent addFlags(int f) { flags |= f; return this; }
            public Intent setFlags(int f) { flags = f; return this; }
            public Intent setData(android.net.Uri d) { data = d; type = null; return this; }
            public Intent putExtra(String k, int v) { extras.put(k, v); return this; }
            public Intent putExtra(String k, android.os.Parcelable v) { extras.put(k, v); return this; }
            public void setSourceBounds(android.graphics.Rect r) { bounds = r; }
            public String getAction() { return action; } public String getPackage() { return pkg; }
            public ComponentName getComponent() { return component; } public String getType() { return type; }
            public java.util.Set<String> getCategories() { return categories; } public int getFlags() { return flags; }
            public android.net.Uri getData() { return data; } public android.graphics.Rect getSourceBounds() { return bounds; }
            public String toString() { return "Intent{" + action + " " + categories + " pkg=" + pkg + " cmp=" + component + "}"; }
            public static boolean isAccessUriMode(int flags) { throw new AssertionError("Intent.isAccessUriMode"); } }''' % c,
        'android.graphics.drawable.Drawable': 'class Drawable { public final String what; public Drawable(String w) { what = w; } }',
        'android.content.res.Resources': '''class Resources { public static class NotFoundException extends RuntimeException {}
            public android.graphics.drawable.Drawable getDrawableForDensity(int id, int density) {
                return new android.graphics.drawable.Drawable("res " + Integer.toHexString(id) + "@" + density); } }''',
        'android.graphics.Rect': '''class Rect { public final int left, top, right, bottom;
            public Rect(int l, int t, int r, int b) { left = l; top = t; right = r; bottom = b; } }''',
        'android.os.Bundle': '''class Bundle { private final java.util.Map<String, Object> map = new java.util.HashMap<>();
            public void putInt(String k, int v) { map.put(k, v); }
            public int getInt(String k, int d) { Object v = map.get(k); return v == null ? d : (Integer) v; }
            public void putParcelable(String k, Parcelable v) { map.put(k, v); }
            public <T> T getParcelable(String k, Class<T> c) { return c.cast(map.get(k)); } }''',
        'android.os.Handler': '''class Handler { public interface Callback { boolean handleMessage(Message m); }
            private final Looper looper;
            public Handler() { looper = new Looper(); }
            public Handler(Looper l, Callback c, boolean async) { looper = l; }
            public Looper getLooper() { return looper; }
            public void handleMessage(Message m) {}
            public final Message obtainMessage(int what, Object obj) { Message m = new Message(); m.what = what; m.obj = obj; m.target = this; return m; } }''',
        'android.os.Looper': 'class Looper {}',
        'android.os.Message': '''class Message { public int what; public Object obj; Handler target;
            public void sendToTarget() { throw new AssertionError("a listener callback was posted"); } }''',
        'android.os.UserManager': '''class UserManager { public boolean isManagedProfile() { return false; }
            public boolean isPrivateProfile() { return false; } }''',
        'android.os.ParcelFileDescriptor': 'class ParcelFileDescriptor {}',
        'android.os.IBinder': '''interface IBinder {
            interface DeathRecipient { void binderDied(); }
            void linkToDeath(DeathRecipient recipient, int flags) throws RemoteException;
            boolean unlinkToDeath(DeathRecipient recipient, int flags);
            boolean isBinderAlive(); }''',
        'android.os.IInterface': 'interface IInterface { IBinder asBinder(); }',
        'android.os.Binder': '''class Binder implements IBinder {
            // The app thread may be serving another app's incoming call: Binder's calling uid is not the caller here.
            public static int callingUid = 20010099;
            public static int getCallingUid() { return callingUid; }
            public void linkToDeath(DeathRecipient recipient, int flags) {}
            public boolean unlinkToDeath(DeathRecipient recipient, int flags) { return true; }
            public boolean isBinderAlive() { return true; } }''',
        'android.os.Process': '''class Process { public static final int SYSTEM_UID = %(SYSTEM_UID)s,
                FIRST_APPLICATION_UID = %(FIRST_APPLICATION_UID)s;
            public static int myUid() { return 20010000; } public static int myPid() { return 4321; }
            public static UserHandle myUserHandle() { return UserHandle.of(UserHandle.getUserId(myUid())); } }''' % c,
        'android.os.RemoteException': '''class RemoteException extends Exception {
            public RuntimeException rethrowFromSystemServer() { return new RuntimeException(this); }
            public RuntimeException rethrowAsRuntimeException() { throw new RuntimeException(this); } }''',
        'android.os.RemoteCallbackList': '''class RemoteCallbackList<E extends IInterface> {
            /** asBinder -> {callback, cookie}; the monitor is RemoteCallbackList's own (mInterfaces). */
            private final java.util.Map<IBinder, Object[]> callbacks = new java.util.LinkedHashMap<>();
            public boolean register(E cb) { return register(cb, null); }
            public boolean register(E cb, Object cookie) {
                synchronized (callbacks) { IBinder b = cb.asBinder(); unregister(cb); callbacks.put(b, new Object[] {cb, cookie}); return true; } }
            public boolean unregister(E cb) { synchronized (callbacks) { return callbacks.remove(cb.asBinder()) != null; } }
            public int getRegisteredCallbackCount() { synchronized (callbacks) { return callbacks.size(); } }
            public Object cookieOf(IInterface cb) { synchronized (callbacks) { Object[] e = callbacks.get(cb.asBinder()); return e == null ? null : e[1]; } }
            public int beginBroadcast() { throw new AssertionError("a callback list was broadcast"); } }''',
        'android.os.UserHandle': '''class UserHandle implements Parcelable { public static final int PER_USER_RANGE = %(PER_USER_RANGE)s;
            public static final Parcelable.Creator<UserHandle> CREATOR = null;
            final int mHandle;
            public UserHandle(int h) { mHandle = h; }
            public static UserHandle of(int u) { return new UserHandle(u); }
            public int getIdentifier() { return mHandle; }
            public static int getUserId(int uid) { return uid / PER_USER_RANGE; }
            public static int getAppId(int uid) { return uid %% PER_USER_RANGE; }
            public static boolean isSameApp(int uid1, int uid2) { return getAppId(uid1) == getAppId(uid2); }
            public static int myUserId() { return getUserId(Process.myUid()); }
            public boolean equals(Object o) { return o instanceof UserHandle && ((UserHandle) o).mHandle == mHandle; }
            public int hashCode() { return mHandle; }
            public String toString() { return "UserHandle{" + mHandle + "}"; }
            public int describeContents() { return 0; } public void writeToParcel(Parcel d, int f) { throw new AssertionError("Parcel"); } }''' % c,
        'android.provider.Settings': '''class Settings { public static final String ACTION_APPLICATION_DETAILS_SETTINGS = %(ACTION_APPLICATION_DETAILS_SETTINGS)s;
            public static final class Global {
                public static final String SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED = %(SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED)s;
                public static final java.util.Map<String, Integer> values = new java.util.HashMap<>();
                public static int getInt(android.content.ContentResolver cr, String name, int def) {
                    if (cr == null) throw new AssertionError("Settings read without a resolver");
                    Integer v = values.get(name); return v == null ? def : v; } } }''' % c,
        'android.window.IDumpCallback': 'interface IDumpCallback extends android.os.IInterface {}',
        'android.content.pm.IPackageInstallerCallback': 'interface IPackageInstallerCallback extends android.os.IInterface {}',
        'android.content.pm.IShortcutChangeCallback': 'interface IShortcutChangeCallback extends android.os.IInterface {}',
        'android.content.pm.PermissionInfo': '''class PermissionInfo { public static final int PROTECTION_NORMAL = %(PROTECTION_NORMAL)s,
            PROTECTION_DANGEROUS = %(PROTECTION_DANGEROUS)s, PROTECTION_SIGNATURE = %(PROTECTION_SIGNATURE)s,
            PROTECTION_MASK_BASE = %(PROTECTION_MASK_BASE)s;
            public String name; public int protectionLevel;
            public PermissionInfo(String name, int level) { this.name = name; protectionLevel = level; } }''' % c,
        'android.content.pm.SigningInfo': '''class SigningInfo { private final boolean past;
            public SigningInfo(boolean past) { this.past = past; } public boolean hasPastSigningCertificates() { return past; } }''',
        'android.content.pm.PackageManager': '''class PackageManager { public static final int PERMISSION_GRANTED = 0, PERMISSION_DENIED = -1;
            public static final int MATCH_DISABLED_COMPONENTS = %(MATCH_DISABLED_COMPONENTS)s,
                MATCH_UNINSTALLED_PACKAGES = %(MATCH_UNINSTALLED_PACKAGES)s, MATCH_DIRECT_BOOT_UNAWARE = %(MATCH_DIRECT_BOOT_UNAWARE)s,
                MATCH_DIRECT_BOOT_AWARE = %(MATCH_DIRECT_BOOT_AWARE)s, MATCH_SYSTEM_ONLY = %(MATCH_SYSTEM_ONLY)s,
                MATCH_ANY_USER = %(MATCH_ANY_USER)s, MATCH_DEFAULT_ONLY = %(MATCH_DEFAULT_ONLY)s,
                GET_PERMISSIONS = %(GET_PERMISSIONS)s, GET_SIGNING_CERTIFICATES = %(GET_SIGNING_CERTIFICATES)s,
                SIGNATURE_MATCH = %(SIGNATURE_MATCH)s;
            public static final long MATCH_ARCHIVED_PACKAGES = %(MATCH_ARCHIVED_PACKAGES)s;
            public static final int COMPONENT_ENABLED_STATE_DEFAULT = %(COMPONENT_ENABLED_STATE_DEFAULT)s,
                COMPONENT_ENABLED_STATE_ENABLED = %(COMPONENT_ENABLED_STATE_ENABLED)s,
                COMPONENT_ENABLED_STATE_DISABLED = %(COMPONENT_ENABLED_STATE_DISABLED)s,
                COMPONENT_ENABLED_STATE_DISABLED_USER = %(COMPONENT_ENABLED_STATE_DISABLED_USER)s,
                COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED = %(COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED)s;
            /** AppDetailsActivity.class.getName() (pinned: android.app.AppDetailsActivity). */
            public static final String APP_DETAILS_ACTIVITY_CLASS_NAME = "android.app.AppDetailsActivity";
            public @interface ApplicationInfoFlagsBits {}
            public static class NameNotFoundException extends Exception { public NameNotFoundException(String m) { super(m); } }
            public static class Property { public boolean getBoolean() { throw new AssertionError("a property"); } }
            /** ApplicationPackageManager.getResourcesForApplication: app.packageName first. */
            public android.content.res.Resources getResourcesForApplication(ApplicationInfo app) throws NameNotFoundException {
                if (app.packageName == null) throw new NameNotFoundException("null"); return new android.content.res.Resources(); }
            /** ApplicationPackageManager.loadItemIcon reads the ApplicationInfo it is given. */
            public android.graphics.drawable.Drawable loadItemIcon(Object item, ApplicationInfo app) {
                return new android.graphics.drawable.Drawable("icon of " + app.packageName); } }''' % c,
        'android.content.pm.ApplicationInfo': '''class ApplicationInfo {
            public static final int FLAG_SYSTEM = %(FLAG_SYSTEM)s, FLAG_UPDATED_SYSTEM_APP = %(FLAG_UPDATED_SYSTEM_APP)s;
            public String packageName; public int uid, flags, icon; public boolean enabled = true, isArchived;
            public boolean isSystemApp() { return (flags & ApplicationInfo.FLAG_SYSTEM) != 0; }
            public boolean isUpdatedSystemApp() { return (flags & ApplicationInfo.FLAG_UPDATED_SYSTEM_APP) != 0; } }''' % c,
        'android.content.pm.ActivityInfo': '''class ActivityInfo implements android.os.Parcelable {
            public static final android.os.Parcelable.Creator<ActivityInfo> CREATOR = null;
            public String packageName, name, permission; public boolean exported, enabled = true; public ApplicationInfo applicationInfo;
            public boolean isEnabled() { return enabled && applicationInfo.enabled; }
            public final int getUid() { return applicationInfo.uid; }
            public int icon;
            public final int getIconResource() { return icon != 0 ? icon : applicationInfo.icon; }
            public ApplicationInfo getApplicationInfo() { return applicationInfo; }
            public android.graphics.drawable.Drawable loadIcon(PackageManager pm) { return pm.loadItemIcon(this, getApplicationInfo()); }
            public android.content.ComponentName getComponentName() { return new android.content.ComponentName(packageName, name); }
            public int describeContents() { return 0; } public void writeToParcel(android.os.Parcel d, int f) { throw new AssertionError("Parcel"); } }''',
        'android.content.pm.ResolveInfo': '''class ResolveInfo implements android.os.Parcelable { public ActivityInfo activityInfo;
            public int describeContents() { return 0; } public void writeToParcel(android.os.Parcel d, int f) { throw new AssertionError("Parcel"); } }''',
        'android.content.pm.PackageInfo': '''class PackageInfo { public String packageName; public ApplicationInfo applicationInfo;
            public PermissionInfo[] permissions; public SigningInfo signingInfo; }''',
        'android.content.pm.ParceledListSlice': '''class ParceledListSlice<T extends android.os.Parcelable> { private final java.util.List<T> mList;
            public ParceledListSlice(java.util.List<T> list) { mList = list; }
            public java.util.List<T> getList() { return mList; } }''',
        'android.content.pm.ShortcutInfo': '''class ShortcutInfo implements android.os.Parcelable { public String getPackage() { throw new AssertionError("a shortcut"); }
            public int describeContents() { return 0; } public void writeToParcel(android.os.Parcel d, int f) { throw new AssertionError("Parcel"); } }''',
        'android.content.pm.AppLaunchInfo': '''class AppLaunchInfo implements android.os.Parcelable {
            public android.content.ComponentName getComponentName() { throw new AssertionError("an app launch info"); }
            public android.content.Intent getLaunchIntent() { throw new AssertionError("an app launch info"); }
            public int describeContents() { return 0; } public void writeToParcel(android.os.Parcel d, int f) { throw new AssertionError("Parcel"); } }''',
        'android.content.pm.LauncherUserInfo': '''class LauncherUserInfo implements android.os.Parcelable {
            public String getUserType() { throw new AssertionError("LauncherUserInfo"); }
            public android.os.Bundle getUserConfig() { throw new AssertionError("LauncherUserInfo"); }
            public int describeContents() { return 0; } public void writeToParcel(android.os.Parcel d, int f) { throw new AssertionError("Parcel"); } }''',
        'android.content.pm.ShortcutQueryWrapper': '''class ShortcutQueryWrapper extends LauncherApps.ShortcutQuery implements android.os.Parcelable {
            public ShortcutQueryWrapper(LauncherApps.ShortcutQuery query) { mChangedSince = query.mChangedSince; mPackage = query.mPackage;
                mLocusIds = query.mLocusIds; mShortcutIds = query.mShortcutIds; mActivity = query.mActivity; mQueryFlags = query.mQueryFlags; }
            public int getQueryFlags() { return mQueryFlags; }
            public int describeContents() { return 0; } public void writeToParcel(android.os.Parcel d, int f) { throw new AssertionError("Parcel"); } }''',
        'android.content.pm.PackageInstaller': '''class PackageInstaller { public static class SessionInfo implements android.os.Parcelable {
                public String appPackageName; public android.os.UserHandle user;
                public android.os.UserHandle getUser() { return user; }
                public int describeContents() { return 0; } public void writeToParcel(android.os.Parcel d, int f) { throw new AssertionError("Parcel"); } } }''',
        'adapter.appops.AppOpsManagerAdapter': '''class AppOpsManagerAdapter { public static java.util.Set<String> granted = new java.util.HashSet<>();
            public static int verifyOhPermission(int uid, String pkg, String permission) {
                if (uid != 20010000) throw new AssertionError("verified for uid " + uid);
                return granted.contains(permission) ? 0 : -1; } }''',
        'adapter.packagemanager.AndroidPackageResolver': '''class AndroidPackageResolver {
            public static java.util.Map<String, Integer> levels = new java.util.HashMap<>();
            public static java.util.Map<String, java.util.List<String>> requested = new java.util.HashMap<>();
            public static java.util.Map<String, Integer> frameworkPermissionLevels() { return levels; }
            public static java.util.List<String> requestedPermissions(String pkg) { return requested.get(pkg); }
            /** An Android package (an APK this process can parse); an OH-native bundle, or an APK it cannot read, is none. */
            public static boolean canResolve(String pkg) {
                PackageManagerAdapter.Pkg p = PackageManagerAdapter.installed.get(pkg); return p != null && p.android && !p.unreadable; } }''',
        # IntentWantConverter.intentToWant's explicit OH targets for settings actions (applyExplicitTarget, pinned).
        'adapter.activity.IntentWantConverter': '''class IntentWantConverter { public static final class WantParams { public String bundleName; }
            public static WantParams intentToWant(android.content.Intent intent) {
                if (intent.getComponent() != null) throw new AssertionError("an explicit start was converted");
                WantParams params = new WantParams(); String a = intent.getAction();
                if ("android.settings.SETTINGS".equals(a) || "android.settings.APPLICATION_DETAILS_SETTINGS".equals(a)) params.bundleName = "com.ohos.settings";
                return params; } }''',
        'adapter.activity.ActivityTaskManagerAdapter': '''class ActivityTaskManagerAdapter {
            private static final ActivityTaskManagerAdapter INSTANCE = new ActivityTaskManagerAdapter();
            public static ActivityTaskManagerAdapter getInstance() { return INSTANCE; }
            public static final java.util.List<Object[]> starts = new java.util.ArrayList<>();
            public static int result = 0;
            public int startActivityAsUser(android.app.IApplicationThread caller, String callingPackage, String callingFeatureId,
                    android.content.Intent intent, String resolvedType, android.os.IBinder resultTo, String resultWho, int requestCode,
                    int flags, android.app.ProfilerInfo profilerInfo, android.os.Bundle options, int userId) throws android.os.RemoteException {
                starts.add(new Object[] {caller, callingPackage, callingFeatureId, intent, resolvedType, resultTo, resultWho,
                        requestCode, flags, profilerInfo, options, userId});
                return result; } }''',
        'adapter.core.AdapterLog': with_routed('''class AdapterLog { public static String last;
            public static final java.util.List<String> lines = new java.util.ArrayList<>();
            public static void partial(String tag, String msg) { last = "PARTIAL " + msg; lines.add(last); }
            public static void deferred(String tag, String msg) { last = "DEFERRED " + msg; lines.add(last); }
            public static void w(String tag, String msg) { last = "W " + msg; lines.add(last); }
            public static void i(String tag, String msg) { lines.add("I " + msg); }
            public static void e(String tag, String msg) { lines.add("E " + msg); } }'''),
        'adapter.core.OHEnvironment': '''class OHEnvironment { static final ThreadLocal<Boolean> sSystemContextBootstrap = new ThreadLocal<>();
            public static int ensured;
            /** A JVM error getAdapterBinder swallowed (it catches Throwable): a fault of the run, never a kill. */
            public static Throwable swallowedError;
            static void ensureSystemContext() { ensured++; }
            static void logCauseChain(String tag, String what, Throwable t) {
                for (Throwable c = t; c != null; c = c.getCause()) {
                    if (c instanceof Error && !(c instanceof AssertionError) && swallowedError == null) swallowedError = c;
                } } }''',
    }


# The production PackageManagerAdapter's behaviour for this service: an implicit activity query walks only the Android
# packages this process has parsed; a query naming a package (or a component) parses that package on demand
# (AndroidPackageResolver.candidatePackages); an OH-native bundle answers from BMS (modelled by the same tables, never
# "parsed"); a component disabled by the manifest or a setting is no result unless MATCH_DISABLED_COMPONENTS
# (enabledFor); getActivityInfo answers null for a disabled component; getComponentEnabledSetting throws "Unknown
# component" for a package it cannot parse; getPropertyAsUser knows no property; MATCH_ANY_USER without the cross-user
# permission is a SecurityException (UserQueryPolicy.updateFlagsForPackage).  Every query must be for user 200, the
# caller's (the service never asks about a user it cannot access).
PM_FIXTURE = '''class PackageManagerAdapter {
    public static final class Act { public final String name; public boolean exported; public final boolean enabled;
        public final String action; public String permission;
        public final java.util.List<String> categories;
        public Act(String name, boolean exported, boolean enabled, String action, String... categories) {
            this.name = name; this.exported = exported; this.enabled = enabled; this.action = action;
            this.categories = java.util.Arrays.asList(categories); } }
    public static final class Pkg { public final String name; public final int uid, appFlags; public final boolean android;
        public boolean appEnabled = true, removed; public final java.util.List<Act> acts = new java.util.ArrayList<>();
        /** <permission> definitions, the signer and whether it has a signing lineage. */
        public final java.util.List<android.content.pm.PermissionInfo> defines = new java.util.ArrayList<>();
        public String signer = "release:" ; public boolean lineage;
        /** An Android package whose APK this process cannot read (BMS answers for it); one BMS shows no record of. */
        public boolean unreadable, bmsHidden;
        public Pkg(String name, int uid, int appFlags, boolean android) { this.name = name; this.uid = uid; this.appFlags = appFlags; this.android = android; } }
    public static final java.util.Map<String, Pkg> installed = new java.util.LinkedHashMap<>();
    /** The packages this process has parsed (production: AndroidPackageResolver.sParsed). */
    public static final java.util.Set<String> parsed = new java.util.LinkedHashSet<>();
    /** setComponentEnabledSetting writes: "pkg/cls" -> state (production: ComponentEnabledPolicy). */
    public static final java.util.Map<String, Integer> states = new java.util.HashMap<>();
    public static final java.util.List<String> calls = new java.util.ArrayList<>();
    public static Runnable onUidQuery;
    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2) {}
    static PackageReadRoute packageReadRoute() { return new PackageReadRoute(false, false, false, false, false); }
    static boolean admittedPackageReadEnabled() { return false; }
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName) {
        throw new AssertionError("LauncherApps OFF fixture reached authenticated BMS");
    }
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, PackageReadRoute route) {
        throw new AssertionError("LauncherApps OFF fixture reached authenticated BMS");
    }
    static class BmsMinimalPackageRecord {
        enum Status { PRESENT, ABSENT, DENIED, READ_FAILED, DISABLED }
        Status status() { throw new AssertionError("LauncherApps OFF fixture received authenticated record"); }
    }
    private static final PackageManagerAdapter INSTANCE = new PackageManagerAdapter();
    public static PackageManagerAdapter getInstance() { return INSTANCE; }

    static void user(int userId, String what) { if (userId != 200) throw new AssertionError(what + " for user " + userId); }
    static synchronized void call(String s) { calls.add(s); }
    static Pkg named(String pkg) { Pkg p = installed.get(pkg); if (p != null && p.android && !p.unreadable) parsed.add(pkg); return p; }
    static android.content.pm.ApplicationInfo app(Pkg p) { android.content.pm.ApplicationInfo ai = new android.content.pm.ApplicationInfo();
        ai.packageName = p.name; ai.uid = p.uid; ai.flags = p.appFlags; ai.enabled = p.appEnabled; ai.icon = 0x7f010001; return ai; }
    static android.content.pm.ActivityInfo info(Pkg p, Act a) { android.content.pm.ActivityInfo ai = new android.content.pm.ActivityInfo();
        ai.packageName = p.name; ai.name = a.name; ai.exported = a.exported; ai.enabled = a.enabled; ai.permission = a.permission;
        ai.applicationInfo = app(p); return ai; }
    static boolean enabled(Pkg p, Act a, long flags) {
        if ((flags & android.content.pm.PackageManager.MATCH_DISABLED_COMPONENTS) != 0) return true;
        Integer s = states.get(p.name + "/" + a.name);
        if (s != null && s == android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_ENABLED) return p.appEnabled;
        if (s != null && s != android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DEFAULT) return false;
        return a.enabled && p.appEnabled; }
    static void anyUser(long flags) {
        if ((flags & android.content.pm.PackageManager.MATCH_ANY_USER) != 0)
            throw new SecurityException("MATCH_ANY_USER flag requires INTERACT_ACROSS_USERS permission"); }

    public android.content.pm.ParceledListSlice<android.content.pm.ResolveInfo> queryIntentActivities(android.content.Intent intent,
            String resolvedType, long flags, int userId) {
        user(userId, "queryIntentActivities");
        call("query " + intent.getAction() + " " + intent.getCategories() + " pkg=" + intent.getPackage() + " cmp="
                + intent.getComponent() + " type=" + resolvedType + " flags=" + Long.toHexString(flags));
        java.util.List<android.content.pm.ResolveInfo> out = new java.util.ArrayList<>();
        java.util.List<Pkg> pkgs = new java.util.ArrayList<>();
        String target = intent.getComponent() != null ? intent.getComponent().getPackageName() : intent.getPackage();
        if (target != null) { Pkg p = named(target); if (p != null) pkgs.add(p); }
        else for (String n : parsed) pkgs.add(installed.get(n));
        for (Pkg p : pkgs) for (Act a : p.acts) {
            if (!enabled(p, a, flags)) continue;
            boolean match = intent.getComponent() != null ? a.name.equals(intent.getComponent().getClassName())
                    : a.action != null && a.action.equals(intent.getAction()) && a.categories.containsAll(intent.getCategories());
            if (match) { android.content.pm.ResolveInfo ri = new android.content.pm.ResolveInfo(); ri.activityInfo = info(p, a);
                // PackageInfoBuilder.resolveInfosFromAbilityInfos: an OH-native ability from BMS has no ApplicationInfo.
                if (!p.android || p.unreadable) ri.activityInfo.applicationInfo = null;
                out.add(ri); } }
        return new android.content.pm.ParceledListSlice<>(out); }

    /** getActivityInfo finds no record (a lookup BMS failed). */
    public static boolean activityInfoNull;

    public android.content.pm.ActivityInfo getActivityInfo(android.content.ComponentName c, long flags, int userId) {
        user(userId, "getActivityInfo"); call("activity " + c + " flags=" + Long.toHexString(flags));
        Pkg p = named(c.getPackageName()); if (p == null || activityInfoNull) return null;
        for (Act a : p.acts) if (a.name.equals(c.getClassName())) return enabled(p, a, flags) ? info(p, a) : null;
        return null; }

    public android.content.pm.ApplicationInfo getApplicationInfo(String pkg, long flags, int userId) {
        user(userId, "getApplicationInfo"); anyUser(flags); call("app " + pkg + " flags=" + Long.toHexString(flags));
        Pkg p = pkg == null ? null : named(pkg); return p == null || p.removed ? null : app(p); }

    public android.content.pm.PackageInfo getPackageInfo(String pkg, long flags, int userId) {
        user(userId, "getPackageInfo"); anyUser(flags); call("package " + pkg + " flags=" + Long.toHexString(flags));
        Pkg p = pkg == null ? null : named(pkg); if (p == null) return null;
        android.content.pm.PackageInfo pi = new android.content.pm.PackageInfo(); pi.packageName = p.name; pi.applicationInfo = app(p);
        // PackageParser.generatePackageInfo: the definitions with GET_PERMISSIONS (none -> null); SigningInfo with
        // GET_SIGNING_CERTIFICATES.
        if ((flags & android.content.pm.PackageManager.GET_PERMISSIONS) != 0 && !p.defines.isEmpty())
            pi.permissions = p.defines.toArray(new android.content.pm.PermissionInfo[0]);
        if ((flags & android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES) != 0) pi.signingInfo = new android.content.pm.SigningInfo(p.lineage);
        return pi; }

    /** SigningLogic.checkSignatures: the same signer set is SIGNATURE_MATCH (0), another NO_MATCH (-3). */
    public int checkSignatures(String pkg1, String pkg2, int userId) {
        call("signatures " + pkg1 + " " + pkg2);
        Pkg a = installed.get(pkg1), b = installed.get(pkg2);
        if (a == null || b == null) return -4;
        return a.signer.equals(b.signer) ? 0 : -3; }

    public int getPackageUid(String pkg, long flags, int userId) {
        user(userId, "getPackageUid"); call("uid " + pkg + " flags=" + Long.toHexString(flags));
        Runnable r = onUidQuery; if (r != null) r.run();
        if (bmsDown) return -1;  // oh_bundle_mgr_client: no BMS connection -> -1
        Pkg p = pkg == null ? null : installed.get(pkg); return p == null ? -1 : p.uid; }

    /** BMS unreachable (samgr has no BMS; the native client has no connection): uid lookups -1, no answers (""). */
    public static boolean bmsDown;
    /** Whether BMS lists other bundles to this caller (ohos.permission.GET_BUNDLE_INFO, granted for QUERY_ALL_PACKAGES). */
    public static boolean bmsListsOthers = true;
    /** A raw answer the native query returns instead (a malformed one). */
    public static String bmsAnswer;

    /**
     * nativeQueryAbilityInfos over this device: BMS's implicit ability query, one JSON object per ability.  The
     * installer gives an Android MAIN/LAUNCHER activity's ability ohos.want.action.home and keeps every filter action
     * verbatim; an OH app's launcher ability has ohos.want.action.home.  Run-time component settings are the app
     * process's own, so BMS lists the ability whatever they say.  "" (no answer: oh_bundle_mgr_client queryAbilityInfos)
     * without a connection, and when BMS answers false: it refuses the query (no GET_BUNDLE_INFO) or the transaction
     * fails, which the native client cannot tell apart.
     */
    /** The native "qa" cache, on only when a scenario warms it: read before connecting, it holds only true answers. */
    public static boolean qaCacheOn;
    public static final java.util.Map<String, String> qaCache = new java.util.HashMap<>();

    private static String nativeQueryAbilityInfos(String wantJson, int flags) {
        call("bms " + wantJson + " flags=" + Integer.toHexString(flags));
        String key = wantJson + "|" + flags;
        if (qaCacheOn && qaCache.containsKey(key)) return qaCache.get(key);
        String answer = bmsAnswerFor(wantJson);
        if (qaCacheOn && !answer.isEmpty()) qaCache.put(key, answer);
        return answer; }

    private static String bmsAnswerFor(String wantJson) {
        if (bmsAnswer != null) return bmsAnswer;
        if (bmsDown || !bmsListsOthers) return "";
        String ohAction;
        try {
            ohAction = new org.json.JSONObject(wantJson).getString("action");
        } catch (org.json.JSONException e) {
            throw new AssertionError("want " + wantJson);
        }
        StringBuilder out = new StringBuilder("[");
        for (Pkg p : installed.values()) for (Act a : p.acts) {
            boolean match = "ohos.want.action.home".equals(ohAction)
                    ? android.content.Intent.ACTION_MAIN.equals(a.action) && a.categories.contains(android.content.Intent.CATEGORY_LAUNCHER)
                    : ohAction.equals(a.action);
            if (match) out.append(out.length() > 1 ? "," : "").append("{\\"bundleName\\":\\"").append(p.name)
                    .append("\\",\\"name\\":\\"").append(a.name).append("\\"}"); }
        return out.append("]").toString(); }

    /** samgr: BMS (401) is registered unless it is down (pm_has_sa: CheckSystemAbility, asked on every call). */
    private static boolean nativeHasSa(int id) {
        if (id != 401) throw new AssertionError("SA " + id);
        return !bmsDown; }

    /** A BMS record without bundleType (a native client older than the field). */
    public static boolean bmsNoBundleType;

    /**
     * BMS's ApplicationInfo record as the native client gives it (oh_bundle_mgr_client getApplicationInfo): bundleType
     * APP_ANDROID (10) for a bundle the APK installer installed, BundleType::APP (0) for an OH app; "" without a record
     * this caller can read.
     */
    static String ohApplicationInfoJson(String pkg, PackageReadRoute route) {
        return ohApplicationInfoJson(pkg);
    }

    static String ohApplicationInfoJson(String pkg) {
        call("ohapp " + pkg);
        Pkg p = pkg == null ? null : installed.get(pkg);
        if (bmsDown || p == null || p.removed || p.bmsHidden) return "";
        return "{\\"applicationInfo\\":{\\"bundleName\\":\\"" + p.name + "\\"" + (bmsNoBundleType ? "" : ",\\"bundleType\\":" + (p.android ? 10 : 0)) + "}}"; }

    static final class Users { boolean admitResolve(int userId, String what) { user(userId, what); return true; } }
    static final Users sUsers = new Users();
    private static final String TAG = "OH_PMAdapter";
    private void logBridged(String method, String detail) {}

    // The production methods, cut from PackageManagerAdapter.java as they are:
    /*BRIDGE*/

    public int getComponentEnabledSetting(android.content.ComponentName c, int userId) throws android.os.RemoteException {
        user(userId, "getComponentEnabledSetting");
        if (c == null) return android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DEFAULT;
        call("state " + c);
        if (!AndroidPackageResolver.canResolve(c.getPackageName())) throw new IllegalArgumentException("Unknown component: " + c);
        Integer s = states.get(c.getPackageName() + "/" + c.getClassName());
        return s == null ? android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DEFAULT : s; }

    public android.content.pm.PackageManager.Property getPropertyAsUser(String name, String pkg, String cls, int userId) {
        user(userId, "getPropertyAsUser"); call("property " + name + " " + pkg + "/" + cls); return null; }

    public String getNameForUid(int uid) throws android.os.RemoteException {
        if (uid != 20010000) throw new AssertionError("getNameForUid " + uid);
        return "ginlemon.flowerfree"; } }'''


HARNESS = r'''
import adapter.activity.ActivityTaskManagerAdapter;
import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.core.OHEnvironment;
import adapter.core.OHServiceManagerSlice;
import adapter.launcherapps.LauncherAppsAdapter;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;
import android.app.ActivityOptions;
import android.app.ActivityThread;
import android.app.Application;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.ILauncherApps;
import android.content.pm.IOnAppsChangedListener;
import android.content.pm.IPackageInstallerCallback;
import android.content.pm.LauncherActivityInfo;
import android.content.pm.LauncherActivityInfoInternal;
import android.content.pm.LauncherApps;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.ParceledListSlice;
import android.content.pm.ShortcutQueryWrapper;
import android.graphics.Rect;
import android.os.Binder;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.IInterface;
import android.os.Process;
import android.os.RemoteCallbackList;
import android.os.RemoteException;
import android.os.UserHandle;
import android.provider.Settings;
import android.window.IDumpCallback;
import java.util.Arrays;
import java.util.List;

public class Main {
    static int passed;
    static final String OWN = "ginlemon.flowerfree", SHARED = "ginlemon.flowerfree.iconpacks", NOTES = "com.example.notes",
            VAULT = "com.example.vault", HIDDEN = "com.example.hidden", QUIET = "com.example.quiet",
            SYSUI = "com.example.systemtool", SERVICE = "com.example.syncservice", OFF = "com.example.disabled",
            CALENDAR = "com.ohos.calendar", REMOVED = "com.example.removed", SECURE = "com.example.secure",
            STORE = "com.example.store", MIRROR = "com.example.mirror", APPINFO = "com.example.appinfo", NOPE = "com.nope";
    static final String DETAILS = "android.app.AppDetailsActivity";
    static final int UID = 20010000;
    static final UserHandle ME = UserHandle.of(200), SYSTEM_USER = UserHandle.of(0), OTHER = UserHandle.of(201);
    static final String IAUF = "android.permission.INTERACT_ACROSS_USERS_FULL", SHORTCUTS = "android.permission.ACCESS_SHORTCUTS",
            RECENTS = "android.permission.START_TASKS_FROM_RECENTS", FRAME = "android.permission.READ_FRAME_BUFFER",
            HIDDEN_FULL = "android.permission.ACCESS_HIDDEN_PROFILES_FULL", INTERNET = "android.permission.INTERNET",
            START_ANY = "android.permission.START_ANY_ACTIVITY", OPEN_VAULT = "com.example.secure.permission.OPEN_VAULT",
            SEE = "com.example.secure.permission.SEE", HINT = "com.example.secure.permission.LOCATION_HINT",
            NOWHERE = "com.example.nowhere.permission.OPEN";
    static final String NO_SHORTCUTS = "Caller can't access shortcut information", MISMATCH = "Calling package name mismatch";
    static ILauncherApps service;
    static Context ctx;

    static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
        passed++;
    }

    static RuntimeException thrown(Runnable call) {
        try {
            call.run();
        } catch (RuntimeException e) {
            return e;
        }
        return null;
    }

    static void rejects(Class<? extends RuntimeException> type, String message, Runnable call) {
        RuntimeException e = thrown(call);
        check(e != null && e.getClass() == type && (message == null || message.equals(e.getMessage())),
                "expected " + type.getSimpleName() + " <" + message + ">, got " + e);
    }

    static void rejectsSecurity(String message, Runnable call) {
        rejects(SecurityException.class, message, call);
    }

    static void ok(String name, Runnable call) {
        RuntimeException e = thrown(call);
        check(e == null, name + ": unexpected " + e);
    }

    /** Signature / role / recents permissions production PermissionMapper leaves unmapped: a holder gets a test row. */
    static final java.util.Map<String, String> TEST_ROWS = java.util.Map.of(
            IAUF, "ohos.permission.TEST_INTERACT_ACROSS_USERS_FULL", SHORTCUTS, "ohos.permission.TEST_ACCESS_SHORTCUTS",
            RECENTS, "ohos.permission.TEST_START_TASKS_FROM_RECENTS", FRAME, "ohos.permission.TEST_READ_FRAME_BUFFER",
            HIDDEN_FULL, "ohos.permission.TEST_ACCESS_HIDDEN_PROFILES_FULL", START_ANY, "ohos.permission.TEST_START_ANY_ACTIVITY");

    @SuppressWarnings("unchecked")
    static void testRow(String permission, String oh) {
        try {
            java.lang.reflect.Field f = PermissionMapper.class.getDeclaredField("sAndroidToOH");
            f.setAccessible(true);
            java.util.Map<String, String> rows = (java.util.Map<String, String>) f.get(null);
            if (oh == null) rows.remove(permission); else rows.put(permission, oh);
        } catch (ReflectiveOperationException e) {
            throw new Error("harness: PermissionMapper test row", e);
        }
    }

    static void request(String permission, boolean requested) {
        List<String> list = AndroidPackageResolver.requested.computeIfAbsent(OWN, k -> new java.util.ArrayList<>());
        list.remove(permission);
        if (requested) list.add(permission);
    }

    /** A holder: requested in the manifest, mapped (test row) and granted by OH; false undoes all three. */
    static void grant(String permission, boolean held) {
        request(permission, held);
        testRow(permission, held ? TEST_ROWS.get(permission) : null);
        if (held) AppOpsManagerAdapter.granted.add(TEST_ROWS.get(permission));
        else AppOpsManagerAdapter.granted.remove(TEST_ROWS.get(permission));
    }

    static PackageManagerAdapter.Pkg pkg(String name, int uid, int flags, boolean android) {
        PackageManagerAdapter.Pkg p = new PackageManagerAdapter.Pkg(name, uid, flags, android);
        PackageManagerAdapter.installed.put(name, p);
        return p;
    }

    static PackageManagerAdapter.Act act(PackageManagerAdapter.Pkg p, String name, boolean exported, boolean enabled,
            String action, String... categories) {
        PackageManagerAdapter.Act a = new PackageManagerAdapter.Act(name, exported, enabled, action, categories);
        p.acts.add(a);
        return a;
    }

    /** Every Android package also gets the parser-generated app-details activity (PackageParser). */
    static void details(PackageManagerAdapter.Pkg p) {
        act(p, DETAILS, true, true, null);
    }

    static final String MAIN = Intent.ACTION_MAIN, LAUNCHER = Intent.CATEGORY_LAUNCHER, CREATE = Intent.ACTION_CREATE_SHORTCUT;

    static void device() {
        PackageManagerAdapter.Pkg own = pkg(OWN, UID, 0, true);
        own.signer = "ginlemon";
        act(own, "ginlemon.flower.HomeScreen", true, true, MAIN, LAUNCHER, "android.intent.category.HOME",
                "android.intent.category.DEFAULT");
        act(own, "ginlemon.flower.drawer.CreateDrawerShortcut", true, true, CREATE, "android.intent.category.DEFAULT");
        act(own, "ginlemon.flower.preferences.SettingsActivity", true, true, null);
        details(own);
        // A package of this uid (shared uid): its launcher activity needs a permission this app does not hold.
        PackageManagerAdapter.Pkg shared = pkg(SHARED, UID, 0, true);
        act(shared, "ginlemon.flowerfree.iconpacks.Picker", true, true, MAIN, LAUNCHER).permission = OPEN_VAULT;
        details(shared);
        PackageManagerAdapter.Pkg notes = pkg(NOTES, 20010042, 0, true);
        act(notes, "com.example.notes.MainActivity", true, true, MAIN, LAUNCHER);
        act(notes, "com.example.notes.QuickNoteShortcut", true, true, CREATE);
        act(notes, "com.example.notes.EditorActivity", false, true, null);
        details(notes);
        AndroidPackageResolver.requested.put(NOTES, List.of(INTERNET));
        PackageManagerAdapter.Pkg vault = pkg(VAULT, 20010043, 0, true);
        act(vault, "com.example.vault.LockScreen", false, true, MAIN, LAUNCHER);
        details(vault);
        // Installed, not parsed yet: a launcher activity the app disabled at run time, and permissions requested.
        PackageManagerAdapter.Pkg hidden = pkg(HIDDEN, 20010044, 0, true);
        act(hidden, "com.example.hidden.Splash", true, true, MAIN, LAUNCHER);
        act(hidden, "com.example.hidden.Beta", true, false, MAIN, LAUNCHER);
        details(hidden);
        PackageManagerAdapter.states.put(HIDDEN + "/com.example.hidden.Splash", PackageManager.COMPONENT_ENABLED_STATE_DISABLED);
        AndroidPackageResolver.requested.put(HIDDEN, List.of("android.permission.CAMERA"));
        // The same, without permissions: no synthetic activity.
        PackageManagerAdapter.Pkg quiet = pkg(QUIET, 20010045, 0, true);
        act(quiet, "com.example.quiet.Main", true, true, MAIN, LAUNCHER);
        details(quiet);
        PackageManagerAdapter.states.put(QUIET + "/com.example.quiet.Main", PackageManager.COMPONENT_ENABLED_STATE_DISABLED_USER);
        AndroidPackageResolver.requested.put(QUIET, List.of());
        // A system app with a hidden launcher activity: no synthetic activity.
        PackageManagerAdapter.Pkg sysui = pkg(SYSUI, 20010046, ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_UPDATED_SYSTEM_APP, true);
        act(sysui, "com.example.systemtool.Main", true, true, MAIN, LAUNCHER);
        details(sysui);
        PackageManagerAdapter.states.put(SYSUI + "/com.example.systemtool.Main", PackageManager.COMPONENT_ENABLED_STATE_DISABLED);
        AndroidPackageResolver.requested.put(SYSUI, List.of("android.permission.CAMERA"));
        // No launcher activity at all (it never had one): no synthetic activity.
        PackageManagerAdapter.Pkg syncService = pkg(SERVICE, 20010047, 0, true);
        details(syncService);
        AndroidPackageResolver.requested.put(SERVICE, List.of(INTERNET));
        // A disabled application.
        PackageManagerAdapter.Pkg off = pkg(OFF, 20010048, 0, true);
        off.appEnabled = false;
        act(off, "com.example.disabled.Main", true, true, MAIN, LAUNCHER);
        details(off);
        AndroidPackageResolver.requested.put(OFF, List.of(INTERNET));
        // An OH-native bundle (BMS answers; never "parsed").
        PackageManagerAdapter.Pkg calendar = pkg(CALENDAR, 20020000, ApplicationInfo.FLAG_SYSTEM, false);
        act(calendar, "com.ohos.calendar.MainAbility", true, true, MAIN, LAUNCHER);
        // Resolved by the query, then uninstalled before its ApplicationInfo was read (getIncrementalStatesInfo null).
        PackageManagerAdapter.Pkg removed = pkg(REMOVED, 20010049, 0, true);
        act(removed, "com.example.removed.Main", true, true, MAIN, LAUNCHER);
        details(removed);
        removed.removed = true;
        // Another app whose exported launcher activity needs a permission (signature, its own).
        PackageManagerAdapter.Pkg secure = pkg(SECURE, 20010050, 0, true);
        act(secure, "com.example.secure.Locked", true, true, MAIN, LAUNCHER).permission = OPEN_VAULT;
        details(secure);
        secure.signer = "secure";
        // Its <permission> definitions: a signature one, a normal one and a dangerous one.
        secure.defines.add(new android.content.pm.PermissionInfo(OPEN_VAULT, android.content.pm.PermissionInfo.PROTECTION_SIGNATURE));
        secure.defines.add(new android.content.pm.PermissionInfo(SEE, android.content.pm.PermissionInfo.PROTECTION_NORMAL));
        secure.defines.add(new android.content.pm.PermissionInfo(HINT, android.content.pm.PermissionInfo.PROTECTION_DANGEROUS));
        // A store with the one VIEW activity among the parsed packages (the session-details market page).
        PackageManagerAdapter.Pkg store = pkg(STORE, 20010051, 0, true);
        act(store, "com.example.store.Details", true, true, Intent.ACTION_VIEW, "android.intent.category.DEFAULT");
        details(store);
        // Another VIEW handler, protected, without CATEGORY_DEFAULT: an implicit start never resolves to it.
        PackageManagerAdapter.Pkg mirror = pkg(MIRROR, 20010052, 0, true);
        act(mirror, "com.example.mirror.Peek", true, true, Intent.ACTION_VIEW).permission = "com.example.mirror.permission.PEEK";
        details(mirror);
        // An APK handling APPLICATION_DETAILS_SETTINGS, protected (with and without CATEGORY_DEFAULT): the product's
        // start goes to OH Settings (IntentWantConverter), so neither is the target.
        PackageManagerAdapter.Pkg appinfo = pkg(APPINFO, 20010053, 0, true);
        act(appinfo, "com.example.appinfo.Details", true, true, Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                "android.intent.category.DEFAULT").permission = "com.example.appinfo.permission.SHOW";
        act(appinfo, "com.example.appinfo.Raw", true, true, Settings.ACTION_APPLICATION_DETAILS_SETTINGS).permission =
                "com.example.appinfo.permission.SHOW";
        details(appinfo);
        // This process has parsed itself (bindApplication) and other APKs it looked up by name.
        PackageManagerAdapter.parsed.addAll(List.of(OWN, NOTES, VAULT, REMOVED, STORE, MIRROR, APPINFO));
        // The framework's permission levels (core AndroidManifest.xml; base protections pinned in PROTECTION).
        AndroidPackageResolver.levels.put(INTERNET, android.content.pm.PermissionInfo.PROTECTION_NORMAL);
        for (String perm : List.of(IAUF, SHORTCUTS, RECENTS, FRAME, HIDDEN_FULL, START_ANY)) {
            AndroidPackageResolver.levels.put(perm, android.content.pm.PermissionInfo.PROTECTION_SIGNATURE);
        }
        AndroidPackageResolver.levels.put("android.permission.CAMERA", android.content.pm.PermissionInfo.PROTECTION_DANGEROUS);
        request(INTERNET, true);
    }

    /** IOnAppsChangedListener / IPackageInstallerCallback / IDumpCallback stand-ins: local Binders. */
    static final class Listener extends Binder implements IPackageInstallerCallback, IDumpCallback {
        public IBinder asBinder() { return this; }
    }

    /** Records what LauncherApps delivers to it (through CallbackMessageHandler). */
    static final class Cb extends LauncherApps.Callback {
        final List<String> events = new java.util.ArrayList<>();
        public void onPackageRemoved(String packageName, UserHandle user) { events.add("removed " + packageName + " " + user); }
        public void onPackageAdded(String packageName, UserHandle user) { events.add("added " + packageName + " " + user); }
        public void onPackageChanged(String packageName, UserHandle user) { events.add("changed " + packageName + " " + user); }
        public void onPackagesAvailable(String[] packageNames, UserHandle user, boolean replacing) { events.add("available"); }
        public void onPackagesUnavailable(String[] packageNames, UserHandle user, boolean replacing) { events.add("unavailable"); }
    }

    /** A listener as another client would register it: its callbacks throw what it is given. */
    static class Thrower extends IOnAppsChangedListener.Stub {
        final RuntimeException runtime; final Error error;
        int calls;
        Thrower(RuntimeException runtime, Error error) { this.runtime = runtime; this.error = error; }
        void fire() { calls++; if (error != null) throw error; if (runtime != null) throw runtime; }
        public void onPackageRemoved(UserHandle user, String packageName) { fire(); }
        public void onPackageAdded(UserHandle user, String packageName) { fire(); }
        public void onPackageChanged(UserHandle user, String packageName) { fire(); }
        public void onPackagesAvailable(UserHandle user, String[] packageNames, boolean replacing) { fire(); }
        public void onPackagesUnavailable(UserHandle user, String[] packageNames, boolean replacing) { fire(); }
        public void onPackagesSuspended(UserHandle user, String[] packageNames, Bundle launcherExtras) { fire(); }
        public void onPackagesUnsuspended(UserHandle user, String[] packageNames) { fire(); }
        public void onShortcutChanged(UserHandle user, String packageName, ParceledListSlice shortcuts) { fire(); }
        public void onPackageLoadingProgressChanged(UserHandle user, String packageName, float progress) { fire(); }
        public void onUserConfigChanged(android.content.pm.LauncherUserInfo launcherUserInfo) { fire(); }
    }

    @SuppressWarnings("unchecked")
    static <T> T field(Object target, String name) {
        try {
            java.lang.reflect.Field f = target.getClass().getDeclaredField(name);
            f.setAccessible(true);
            return (T) f.get(target);
        } catch (ReflectiveOperationException e) {
            throw new Error("harness: field " + name, e);
        }
    }

    static RemoteCallbackList<?> listeners() {
        return field(LauncherAppsAdapter.getInstance(), "mListeners");
    }

    static IOnAppsChangedListener stubOf(LauncherApps la) {
        return field(la, "mAppsChangedListener");
    }

    static String cookie(RemoteCallbackList<?> list, IInterface cb) {
        Object c = list.cookieOf(cb);
        if (c == null) return null;
        UserHandle user = field(c, "user");
        String pkg = field(c, "packageName");
        int uid = field(c, "callingUid"), pid = field(c, "callingPid");
        return user + " " + pkg + " pid=" + pid + " uid=" + uid;
    }

    static List<String> names(List<LauncherActivityInfo> list) {
        List<String> out = new java.util.ArrayList<>();
        for (LauncherActivityInfo lai : list) out.add(String.valueOf(lai.getComponentName()));
        return out;
    }

    static Object[] lastStart() {
        List<Object[]> s = ActivityTaskManagerAdapter.starts;
        return s.isEmpty() ? null : s.get(s.size() - 1);
    }

    static boolean logged(String line) {
        return AdapterLog.lines.contains(line);
    }

    /** Every throwable of any other thread: a worker's, or an uncaught one (default handler). */
    static final List<Throwable> threadFailures = new java.util.ArrayList<>();

    static synchronized void threadFailed(Throwable t) {
        threadFailures.add(t);
    }

    /** A JVM error (an Error other than AssertionError) anywhere in t: t itself, its causes and suppressed, at any depth. */
    static Throwable jvmError(Throwable t, java.util.Set<Throwable> seen) {
        if (t == null || !seen.add(t)) return null;
        if (t instanceof Error && !(t instanceof AssertionError)) return t;
        Throwable found = jvmError(t.getCause(), seen);
        for (Throwable s : t.getSuppressed()) {
            if (found == null) found = jvmError(s, seen);
        }
        return found;
    }

    static Throwable jvmError(Throwable t) {
        return jvmError(t, java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>()));
    }

    /** A daemon thread whose throwable is captured for the summary instead of dying silently. */
    static Thread worker(Runnable body) {
        Thread thread = new Thread(() -> {
            try {
                body.run();
            } catch (Throwable t) {
                threadFailed(t);
            }
        });
        thread.setDaemon(true);
        thread.start();
        return thread;
    }

    /**
     * The harness's summary.  "passed=N failed=0" (exit 0); "passed=N failed=1 CHECK <error>" for a failed check and
     * "passed=N failed=1 UNEXPECTED <exception>" for an exception of the code under test (exit 1); any other
     * Throwable, also a JVM error the routing code swallowed, is "passed=N failed=0 ERROR <error>" (exit 2).
     */
    public static void main(String[] ignored) {
        Thread.setDefaultUncaughtExceptionHandler((thread, t) -> threadFailed(t));
        Throwable failure = null;
        try {
            checks();
        } catch (Throwable t) {
            failure = t;
        }
        List<Throwable> others;
        synchronized (Main.class) {
            others = new java.util.ArrayList<>(threadFailures);
        }
        // A JVM error -- swallowed by the routing code, in any thread, or anywhere in the cause / suppressed chain of
        // the main failure or of any thread's throwable -- is a fault of the run and wins over a CHECK.
        Throwable fault = OHEnvironment.swallowedError;
        if (fault == null) fault = jvmError(failure);
        for (Throwable other : others) {
            if (fault == null) fault = jvmError(other);
        }
        if (failure == null && !others.isEmpty()) {
            // Anything else another thread threw fails the run's checks.
            failure = new AssertionError("a thread failed: " + others, others.get(0));
        }
        if (fault != null) {
            System.out.println("passed=" + passed + " failed=0 ERROR " + fault);
            System.exit(2);
        }
        if (failure instanceof AssertionError) {
            System.out.println("passed=" + passed + " failed=1 CHECK " + failure);
            System.exit(1);
        }
        if (failure != null) {
            System.out.println("passed=" + passed + " failed=1 UNEXPECTED " + failure);
            System.exit(1);
        }
        System.out.println("passed=" + passed + " failed=0");
    }

    static void checks() {
        ActivityThread.packageName = OWN;
        ActivityThread.app = new Application();
        device();
        ctx = new Context(OWN);
        ctx.activityToken = new Binder();

        // Before the route: getService found nothing, LauncherApps kept a null mService, and the app's
        // Application.onCreate died in registerCallback -> addOnAppsChangedListener.
        check(OHServiceManagerSlice.lookup("launcherapps_none") == null, "an unrouted name answers null");
        LauncherApps unrouted = new LauncherApps(ctx, null);
        rejects(NullPointerException.class, null, () -> unrouted.registerCallback(new Cb()));

        // The route: LauncherApps(Context) -> ServiceManager.getService("launcherapps") -> OHServiceManager.lookupAdapter.
        IBinder binder = OHServiceManagerSlice.lookup("launcherapps");
        service = ILauncherApps.Stub.asInterface(binder);
        check(service != null && service == LauncherAppsAdapter.getInstance(), "routed to LauncherAppsAdapter: " + binder);
        check(ILauncherApps.Stub.asInterface(OHServiceManagerSlice.lookup("launcherapps")) == service, "Binder singleton");
        check(OHEnvironment.ensured == 2, "getAdapterBinder ensured the system context");
        check(("PARTIAL LauncherApps: visibility by OH GET_BUNDLE_INFO only; listeners never called; one user, no profiles")
                .equals(AdapterLog.lines.get(0)), "PARTIAL logged once at creation: " + AdapterLog.lines);

        appCall();
        activities();
        resolve();
        packages();
        starts();
        permissions();
        shortcuts();
        users();
        order();
        locking();
    }

    /** ginlemon.flowerfree: SystemServiceRegistry's fetcher builds LauncherApps(ctx); App.onCreate registers a callback. */
    static void appCall() {
        LauncherApps la = new LauncherApps(ctx);
        Cb cb = new Cb();
        // BMS unreachable (every uid lookup -1): the app's own package is still the caller's.
        PackageManagerAdapter.bmsDown = true;
        ok("registerCallback", () -> la.registerCallback(cb));
        check(!PackageManagerAdapter.calls.contains("uid " + OWN + " flags=c2000"), "own package verified without BMS");
        // Another package without a uid answer is not the caller's (AOSP's answer for a package with no uid).
        rejectsSecurity(MISMATCH, () -> v(() -> service.addOnAppsChangedListener(SHARED, new Thrower(null, null))));
        PackageManagerAdapter.bmsDown = false;
        IOnAppsChangedListener stub = stubOf(la);
        check(listeners().getRegisteredCallbackCount() == 1, "one listener registered");
        check(("UserHandle{200} " + OWN + " pid=4321 uid=20010000").equals(cookie(listeners(), stub)),
                "BroadcastCookie of this process: " + cookie(listeners(), stub));
        check(AdapterLog.routedLines.equals(List.of("launcherapps.addOnAppsChangedListener[DEFAULT] result=list(1) branch=PROCESS_LOCAL")),
                "routed line: " + AdapterLog.routedLines);
        // The same callback again: LauncherApps keeps one registration; a second callback adds none either.
        ok("registerCallback again", () -> la.registerCallback(cb));
        Cb second = new Cb();
        ok("a second callback", () -> la.registerCallback(second, new Handler()));
        check(listeners().getRegisteredCallbackCount() == 1, "one listener per LauncherApps");
        // Another LauncherApps (another context) has its own listener.
        LauncherApps other = new LauncherApps(new Context(OWN));
        ok("another LauncherApps", () -> other.registerCallback(new Cb()));
        check(listeners().getRegisteredCallbackCount() == 2, "two listeners");
        // Re-registering a listener replaces its cookie (unregister, then register): a package of this uid.
        v(() -> service.addOnAppsChangedListener(SHARED, stubOf(other)));
        check(listeners().getRegisteredCallbackCount() == 2, "replaced, not added");
        check(("UserHandle{200} " + SHARED + " pid=4321 uid=20010000").equals(cookie(listeners(), stubOf(other))),
                "the new cookie: " + cookie(listeners(), stubOf(other)));
        // unregisterCallback removes the listener once the last callback of that LauncherApps goes.
        la.unregisterCallback(cb);
        check(listeners().getRegisteredCallbackCount() == 2, "a callback remains");
        la.unregisterCallback(second);
        check(listeners().getRegisteredCallbackCount() == 1 && listeners().cookieOf(stub) == null, "listener removed");
        v(() -> service.removeOnAppsChangedListener(stub));
        check(listeners().getRegisteredCallbackCount() == 1, "removing an unknown listener changes nothing");
        // verifyCallingPackage: another uid's package, an unknown package, null.
        rejectsSecurity(MISMATCH, () -> v(() -> service.addOnAppsChangedListener(NOTES, stub)));
        rejectsSecurity(MISMATCH, () -> v(() -> service.addOnAppsChangedListener(NOPE, stub)));
        rejectsSecurity(MISMATCH, () -> v(() -> service.addOnAppsChangedListener(null, stub)));
        check(listeners().getRegisteredCallbackCount() == 1, "refused listeners left nothing");
        check(PackageManagerAdapter.calls.contains("uid " + NOTES + " flags=c2000"), "isSameApp flags: " + PackageManagerAdapter.calls);
        // A null listener: AOSP's RemoteCallbackList dereferences it after the package check.
        rejects(NullPointerException.class, null, () -> v(() -> service.addOnAppsChangedListener(OWN, null)));
        other.unregisterCallback(new Cb());
        check(listeners().getRegisteredCallbackCount() == 1, "unregistering an unknown callback keeps the listener");
    }

    static List<String> ALL = List.of("ComponentInfo{ginlemon.flowerfree/ginlemon.flower.HomeScreen}",
            "ComponentInfo{ginlemon.flowerfree.iconpacks/ginlemon.flowerfree.iconpacks.Picker}",
            "ComponentInfo{com.example.notes/com.example.notes.MainActivity}",
            "ComponentInfo{com.example.vault/com.example.vault.LockScreen}",
            "ComponentInfo{com.ohos.calendar/com.ohos.calendar.MainAbility}",
            "ComponentInfo{com.example.secure/com.example.secure.Locked}",
            "ComponentInfo{com.example.hidden/android.app.AppDetailsActivity}");

    static void activities() {
        LauncherApps la = new LauncherApps(ctx);
        AdapterLog.routedReset();
        PackageManagerAdapter.calls.clear();
        // The app drawer: getActivityList(null, myUserHandle).  The candidates are this app, then every bundle BMS
        // lists for the OH launcher action; each is asked by name, so nothing depends on what was parsed before.
        List<LauncherActivityInfo> all = la.getActivityList(null, Process.myUserHandle());
        check(names(all).equals(ALL), "launcher activities: " + names(all));
        check(PackageManagerAdapter.calls.get(0).equals("bms {\"action\":\"ohos.want.action.home\"} flags=c0000")
                && PackageManagerAdapter.calls.get(1).equals("query android.intent.action.MAIN [android.intent.category.LAUNCHER] pkg=ginlemon.flowerfree cmp=null type=null flags=c0000"),
                "the candidate query, then each package by name: " + PackageManagerAdapter.calls);
        LauncherActivityInfo home = all.get(0);
        check(home.getUser().equals(ME) && home.getLoadingProgress() == 1f && !home.supportsMultiInstance()
                && home.getName().equals("ginlemon.flower.HomeScreen") && home.getApplicationInfo().uid == UID,
                "LauncherActivityInfo fields: " + home.getUser() + " " + home.getLoadingProgress());
        check(PackageManagerAdapter.calls.contains("property android.window.PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI ginlemon.flowerfree/ginlemon.flower.HomeScreen")
                && PackageManagerAdapter.calls.contains("property android.window.PROPERTY_SUPPORTS_MULTI_INSTANCE_SYSTEM_UI ginlemon.flowerfree/null"),
                "multi-instance: the component's property, then the app's");
        check(AdapterLog.routedLines.equals(List.of("launcherapps.getLauncherActivities[DEFAULT] result=list(7) branch=ALL_PACKAGES")),
                "routed line: " + AdapterLog.routedLines);
        // A cold list and one after by-name lookups (which parse those packages) are the same.
        PackageManagerAdapter.parsed.retainAll(List.of(OWN));
        List<String> cold = names(la.getActivityList(null, ME));
        // One package, by name: parsed on demand.
        check(names(la.getActivityList(NOTES, ME)).equals(List.of("ComponentInfo{com.example.notes/com.example.notes.MainActivity}")), "notes");
        check(names(la.getActivityList(CALENDAR, ME)).equals(List.of("ComponentInfo{com.ohos.calendar/com.ohos.calendar.MainAbility}")),
                "an OH-native bundle by name");
        check(cold.equals(ALL) && names(la.getActivityList(null, ME)).equals(cold), "before and after by-name lookups: " + cold);
        PackageManagerAdapter.parsed.addAll(List.of(VAULT, REMOVED, STORE, MIRROR, APPINFO));
        // An OH-native entry carries its package's ApplicationInfo (BMS gives the ability none): icon and app info work.
        LauncherActivityInfo calendar = all.get(4);
        check(calendar.getApplicationInfo() != null && CALENDAR.equals(calendar.getApplicationInfo().packageName)
                && calendar.getApplicationInfo().uid == 20020000, "an OH-native entry's ApplicationInfo");
        check("icon of com.ohos.calendar".equals(calendar.getIcon(0).what) && "res 7f010001@480".equals(calendar.getIcon(480).what),
                "an OH-native entry's icon");
        check(PackageManagerAdapter.calls.contains("app com.ohos.calendar flags=c0000"), "its ApplicationInfo with the query's flags");
        // [PARTIAL] Without GET_BUNDLE_INFO (no QUERY_ALL_PACKAGES) BMS refuses the query with false, which the native
        // client cannot tell from a failed transaction: no answer, only this app, said.  A clean empty answer is BMS's
        // answer: only this app, no WARN.
        List<String> own = List.of("ComponentInfo{ginlemon.flowerfree/ginlemon.flower.HomeScreen}");
        String incomplete = "W [PARTIAL] ohos.want.action.home: no BMS catalogue (unavailable, refused, failed or malformed); the list"
                + " is incomplete: this app's own package only";
        AdapterLog.lines.clear();
        PackageManagerAdapter.bmsListsOthers = false;
        check(names(la.getActivityList(null, ME)).equals(own) && logged(incomplete), "refused without GET_BUNDLE_INFO: own package, said");
        PackageManagerAdapter.bmsListsOthers = true;
        AdapterLog.lines.clear();
        PackageManagerAdapter.bmsAnswer = "[]";
        check(names(la.getActivityList(null, ME)).equals(own) && !logged(incomplete), "a clean empty answer: own package, no WARN");
        PackageManagerAdapter.bmsAnswer = null;
        // No catalogue -- no answer (BMS unreachable, or registered with samgr but its transaction failed: the native
        // client answers "" for both), or an answer that is not a clean array of abilities naming their bundles: the own
        // package, with the [PARTIAL] WARN, never a prefix of the answer.
        AdapterLog.lines.clear();
        PackageManagerAdapter.bmsDown = true;
        check(names(la.getActivityList(null, ME)).equals(own) && logged(incomplete), "BMS unavailable: incomplete, said");
        PackageManagerAdapter.bmsDown = false;
        // The native client keeps a true answer in its "qa" cache and reads it before connecting.  BMS gone from samgr
        // after a warmed query: still no catalogue (samgr is asked first; the cache is never read), the WARN said.
        PackageManagerAdapter.qaCacheOn = true;
        List<String> warm = names(la.getActivityList(null, ME));
        check(warm.size() > 1 && PackageManagerAdapter.qaCache.size() == 1, "a real answer warms the cache: " + warm);
        AdapterLog.lines.clear();
        int asked = PackageManagerAdapter.calls.size();
        PackageManagerAdapter.bmsDown = true;
        check(names(la.getActivityList(null, ME)).equals(own) && logged(incomplete), "BMS unregistered after a warmed cache: incomplete, said");
        check(PackageManagerAdapter.calls.subList(asked, PackageManagerAdapter.calls.size()).stream().noneMatch(c -> c.startsWith("bms ")),
                "the native query (and its cache) not consulted without BMS");
        PackageManagerAdapter.bmsDown = false;
        PackageManagerAdapter.qaCacheOn = false;
        PackageManagerAdapter.qaCache.clear();
        for (String answer : new String[] {"[{\"bundleName\":\"com.example.notes\"},7]", "[{\"bundleName\":\"com.example.notes\"},",
                "[{\"bundleName\":\"com.example.notes\"},{\"name\":\"x\"}]", "{\"bundleName\":\"com.example.notes\"}"}) {
            AdapterLog.lines.clear();
            PackageManagerAdapter.bmsAnswer = answer;
            check(names(la.getActivityList(null, ME)).equals(own) && logged(incomplete), "malformed " + answer + ": incomplete, said");
        }
        PackageManagerAdapter.bmsAnswer = null;
        // A package whose launcher activity is hidden: the synthetic app-details activity (permissions requested).
        List<LauncherActivityInfo> hidden = la.getActivityList(HIDDEN, ME);
        check(names(hidden).equals(List.of("ComponentInfo{com.example.hidden/android.app.AppDetailsActivity}")),
                "synthetic app-details activity: " + names(hidden));
        check(hidden.get(0).getActivityInfo().exported && hidden.get(0).getUser().equals(ME), "the parsed details activity");
        check(PackageManagerAdapter.calls.contains("query android.intent.action.MAIN [android.intent.category.LAUNCHER] pkg=com.example.hidden cmp=null type=null flags=200"),
                "hasDefaultEnableLauncherActivity: MATCH_DISABLED_COMPONENTS");
        check(PackageManagerAdapter.calls.contains("app com.example.hidden flags=0"), "getApplicationInfo with no app-lock flag");
        check(la.getActivityList(QUIET, ME).isEmpty(), "no permissions requested: none");
        check(la.getActivityList(SYSUI, ME).isEmpty(), "a system app: none");
        check(la.getActivityList(SERVICE, ME).isEmpty(), "no launcher activity in the manifest: none");
        check(la.getActivityList(OFF, ME).isEmpty(), "a disabled app: its launcher activity is not enabled, none");
        check(la.getActivityList(NOPE, ME).isEmpty(), "an unknown package: none");
        // The setting off: no synthetic activity, by name or in the full list.
        Settings.Global.values.put(Settings.Global.SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED, 0);
        check(la.getActivityList(HIDDEN, ME).isEmpty(), "setting off: none");
        check(names(la.getActivityList(null, ME)).equals(ALL.subList(0, 6)), "setting off: no synthetic entry in the full list");
        Settings.Global.values.remove(Settings.Global.SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED);
        // Another user: no profile to access (no PM query; the fixture refuses any other user).
        AdapterLog.lines.clear();
        check(la.getActivityList(null, SYSTEM_USER).isEmpty() && la.getActivityList(NOTES, OTHER).isEmpty(), "other users: empty");
        check(logged("W Cannot retrieve activities for disabled profile 0 from 200"), "isProfileAccessible's log: " + AdapterLog.lines);
        check(c(() -> service.getLauncherActivities(OWN, null, OTHER)) == null, "the service answers null for another user");
        // getLauncherActivities does not check the calling package.
        check(c(() -> service.getLauncherActivities(NOTES, NOTES, ME)).getList().size() == 1, "no calling-package check");
        // Shortcut config activities: ACTION_CREATE_SHORTCUT, own user only, over the same kind of candidates.
        PackageManagerAdapter.calls.clear();
        check(names(la.getShortcutConfigActivityList(null, ME)).equals(List.of(
                "ComponentInfo{ginlemon.flowerfree/ginlemon.flower.drawer.CreateDrawerShortcut}",
                "ComponentInfo{com.example.notes/com.example.notes.QuickNoteShortcut}")), "config activities");
        check(PackageManagerAdapter.calls.get(0).equals("bms {\"action\":\"android.intent.action.CREATE_SHORTCUT\"} flags=c0000"),
                "config candidates: the Android action as the installer keeps it: " + PackageManagerAdapter.calls);
        check(names(la.getShortcutConfigActivityList(NOTES, ME)).equals(List.of(
                "ComponentInfo{com.example.notes/com.example.notes.QuickNoteShortcut}")), "config activities of one package");
        // Another user has no UserProperties: areShortcutsSupportedOnHomeScreen dereferences null.
        rejects(NullPointerException.class, null, () -> la.getShortcutConfigActivityList(null, OTHER));
        // An INTERACT_ACROSS_USERS_FULL holder naming another user: deferred, never an answer for a user that is not here.
        grant(IAUF, true);
        rejectsSecurity("Cannot retrieve activities for user 201 requires another Android user", () -> la.getActivityList(null, OTHER));
        check(logged("DEFERRED Cannot retrieve activities for user 201 requires another Android user"), "deferred WARN");
        check(la.getActivityList(NOTES, ME).size() == 1, "the holder's own user");
        grant(IAUF, false);
    }

    static void resolve() {
        LauncherApps la = new LauncherApps(ctx);
        Intent notes = new Intent().setComponent(new ComponentName(NOTES, "com.example.notes.MainActivity"));
        LauncherActivityInfo lai = la.resolveActivity(notes, ME);
        check(lai != null && lai.getComponentName().equals(new ComponentName(NOTES, "com.example.notes.MainActivity"))
                && lai.getUser().equals(ME) && lai.getLoadingProgress() == 1f, "resolveActivity");
        check(PackageManagerAdapter.calls.contains("activity ComponentInfo{com.example.notes/com.example.notes.MainActivity} flags=c0000"),
                "getActivityInfo flags");
        // A component that is not a launcher activity resolves too (AOSP resolves any activity).
        check(la.resolveActivity(new Intent().setComponent(new ComponentName(NOTES, "com.example.notes.EditorActivity")), ME) != null,
                "any enabled activity");
        check(la.resolveActivity(new Intent().setComponent(new ComponentName(HIDDEN, "com.example.hidden.Splash")), ME) == null,
                "a disabled activity: null");
        check(la.resolveActivity(new Intent().setComponent(new ComponentName(NOPE, "x")), ME) == null, "unknown: null");
        check(la.resolveActivity(new Intent(Intent.ACTION_MAIN), ME) == null, "no component: null");
        check(la.resolveActivity(notes, SYSTEM_USER) == null, "another user: null");
    }

    static void packages() {
        LauncherApps la = new LauncherApps(ctx);
        PackageManagerAdapter.calls.clear();
        check(la.isPackageEnabled(NOTES, ME), "installed and enabled");
        check(PackageManagerAdapter.calls.equals(List.of("package com.example.notes flags=1000c0000")),
                "getPackageInfo flags (direct boot, archived): " + PackageManagerAdapter.calls);
        check(!la.isPackageEnabled(OFF, ME), "a disabled app");
        check(!la.isPackageEnabled(NOPE, ME), "not installed");
        check(!la.isPackageEnabled(NOTES, SYSTEM_USER), "another user");
        // isActivityEnabled: the setting, else the manifest.
        check(la.isActivityEnabled(new ComponentName(NOTES, "com.example.notes.MainActivity"), ME), "manifest enabled");
        check(!la.isActivityEnabled(new ComponentName(HIDDEN, "com.example.hidden.Splash"), ME), "setting DISABLED");
        check(!la.isActivityEnabled(new ComponentName(QUIET, "com.example.quiet.Main"), ME), "setting DISABLED_USER");
        check(!la.isActivityEnabled(new ComponentName(HIDDEN, "com.example.hidden.Beta"), ME), "manifest disabled");
        PackageManagerAdapter.states.put(HIDDEN + "/com.example.hidden.Beta", PackageManager.COMPONENT_ENABLED_STATE_ENABLED);
        check(la.isActivityEnabled(new ComponentName(HIDDEN, "com.example.hidden.Beta"), ME), "setting ENABLED");
        PackageManagerAdapter.states.put(HIDDEN + "/com.example.hidden.Beta", PackageManager.COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED);
        check(!la.isActivityEnabled(new ComponentName(HIDDEN, "com.example.hidden.Beta"), ME), "setting DISABLED_UNTIL_USED");
        PackageManagerAdapter.states.remove(HIDDEN + "/com.example.hidden.Beta");
        check(la.isActivityEnabled(new ComponentName(NOTES, "com.example.notes.EditorActivity"), ME), "exported is not checked");
        check(!la.isActivityEnabled(new ComponentName(NOTES, "com.example.notes.Missing"), ME), "no such activity");
        rejects(IllegalArgumentException.class, "Unknown component: ComponentInfo{com.nope/x}",
                () -> la.isActivityEnabled(new ComponentName(NOPE, "x"), ME));
        check(!la.isActivityEnabled(new ComponentName(NOPE, "x"), SYSTEM_USER), "another user: false before the lookup");
        // getApplicationInfo: the PM answer; null is the client's NameNotFoundException.
        try {
            ApplicationInfo ai = la.getApplicationInfo(NOTES, PackageManager.MATCH_ANY_USER, ME);
            check(ai.packageName.equals(NOTES) && ai.uid == 20010042, "getApplicationInfo");
        } catch (PackageManager.NameNotFoundException e) {
            check(false, "getApplicationInfo: " + e);
        }
        check(PackageManagerAdapter.calls.contains("app com.example.notes flags=0"), "MATCH_ANY_USER (the system's view) not passed on");
        for (UserHandle user : new UserHandle[] {ME, SYSTEM_USER}) {
            try {
                la.getApplicationInfo(user == ME ? NOPE : NOTES, 0, user);
                check(false, "NameNotFoundException expected");
            } catch (PackageManager.NameNotFoundException e) {
                check(("Package " + (user == ME ? NOPE : NOTES) + " not found for user " + user.getIdentifier()).equals(e.getMessage()),
                        "client text: " + e.getMessage());
            }
        }
        check(c(() -> service.getSuspendedPackageLauncherExtras(NOTES, ME)) == null, "no package is suspended");
        check(c(() -> service.getSuspendedPackageLauncherExtras(NOTES, OTHER)) == null, "another user");
        check(!c(() -> service.shouldHideFromSuggestions(NOTES, ME)) && !c(() -> service.shouldHideFromSuggestions(NOTES, OTHER)),
                "never hidden from suggestions");
        // App usage limits are the recents app's.
        rejectsSecurity("Caller is not the recents app", () -> la.getAppUsageLimit(NOTES, ME));
        check(la.getAppUsageLimit(NOTES, OTHER) == null, "another user: null before the recents check");
        rejectsSecurity(MISMATCH, () -> c(() -> service.getAppUsageLimit(NOTES, NOTES, OTHER)));
    }

    static void starts() {
        LauncherApps la = new LauncherApps(ctx);
        Rect bounds = new Rect(1, 2, 3, 4);
        ComponentName notesMain = new ComponentName(NOTES, "com.example.notes.MainActivity");
        ActivityTaskManagerAdapter.starts.clear();
        // startMainActivity: the launcher intent of the component, through the activity-start path.
        la.startMainActivity(notesMain, ME, bounds, null);
        Object[] s = lastStart();
        Intent i = (Intent) s[3];
        check(ActivityTaskManagerAdapter.starts.size() == 1 && s[0] == ctx.thread && OWN.equals(s[1]) && "launcher".equals(s[2]),
                "caller, package, feature");
        check(Intent.ACTION_MAIN.equals(i.getAction()) && i.getCategories().equals(java.util.Set.of(Intent.CATEGORY_LAUNCHER))
                && notesMain.equals(i.getComponent()) && i.getPackage() == null
                && i.getFlags() == (Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED)
                && i.getSourceBounds() == bounds, "launch intent: " + i + " flags=" + Integer.toHexString(i.getFlags()));
        check(s[4] == null && s[5] == ctx.activityToken && s[6] == null && (Integer) s[7] == 0
                && (Integer) s[8] == Intent.FLAG_ACTIVITY_NEW_TASK && s[9] == null && (Integer) s[11] == 200,
                "resolvedType, resultTo, resultWho, requestCode, startFlags, profiler, user");
        check(((Bundle) s[10]).getInt(ActivityOptions.KEY, -1) == ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED,
                "no options: background starts allowed");
        Bundle systemDefined = ActivityOptions.makeBasic().toBundle();
        la.startMainActivity(notesMain, ME, null, systemDefined);
        check(lastStart()[10] != systemDefined && ((Bundle) lastStart()[10]).getInt(ActivityOptions.KEY, -1)
                == ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED, "system-defined mode: allowed");
        Bundle denied = ActivityOptions.makeBasic().setPendingIntentBackgroundActivityStartMode(
                ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_DENIED).toBundle();
        la.startMainActivity(notesMain, ME, null, denied);
        check(lastStart()[10] == denied, "an explicit mode: the caller's options as they are");
        // The own home activity.
        la.startMainActivity(new ComponentName(OWN, "ginlemon.flower.HomeScreen"), ME, null, null);
        check(new ComponentName(OWN, "ginlemon.flower.HomeScreen").equals(((Intent) lastStart()[3]).getComponent()), "own launcher activity");
        int before = ActivityTaskManagerAdapter.starts.size();
        // AOSP's refusals, none started.
        rejectsSecurity("Cannot launch non-exported components ComponentInfo{com.example.vault/com.example.vault.LockScreen}",
                () -> la.startMainActivity(new ComponentName(VAULT, "com.example.vault.LockScreen"), ME, null, null));
        rejectsSecurity("Attempt to launch activity without  category Intent.CATEGORY_LAUNCHER ComponentInfo{com.example.notes/com.example.notes.EditorActivity}",
                () -> la.startMainActivity(new ComponentName(NOTES, "com.example.notes.EditorActivity"), ME, null, null));
        rejectsSecurity("Attempt to launch activity without  category Intent.CATEGORY_LAUNCHER ComponentInfo{com.example.hidden/com.example.hidden.Splash}",
                () -> la.startMainActivity(new ComponentName(HIDDEN, "com.example.hidden.Splash"), ME, null, null));
        rejectsSecurity("Attempt to launch activity without  category Intent.CATEGORY_LAUNCHER ComponentInfo{com.nope/x}",
                () -> la.startMainActivity(new ComponentName(NOPE, "x"), ME, null, null));
        ok("another user: nothing", () -> la.startMainActivity(notesMain, OTHER, null, null));
        // ActivityTaskManagerService.assertPackageMatchesCallingUid: the calling package must be this uid's.
        rejectsSecurity("Permission Denial: package=com.example.notes does not belong to uid=20010000",
                () -> v(() -> service.startActivityAsUser(null, ctx.thread, NOTES, null, notesMain, null, null, ME)));
        rejectsSecurity("Permission Denial: package=null does not belong to uid=20010000",
                () -> v(() -> service.startActivityAsUser(null, ctx.thread, null, null, notesMain, null, null, ME)));
        check(ActivityTaskManagerAdapter.starts.size() == before, "refused starts started nothing");
        ok("a package of this uid", () -> v(() -> service.startActivityAsUser(null, ctx.thread, SHARED, null, notesMain, null, null, ME)));
        check(ActivityTaskManagerAdapter.starts.size() == before + 1 && SHARED.equals(lastStart()[1]), "started as the shared-uid package");
        // A failed start: AOSP's LauncherApps ignores the result.
        ActivityTaskManagerAdapter.result = -91;
        AdapterLog.last = null;
        ok("failed start", () -> la.startMainActivity(notesMain, ME, null, null));
        check(AdapterLog.last != null && AdapterLog.last.startsWith("W start of Intent{") && AdapterLog.last.endsWith(" failed: -91"),
                "logged: " + AdapterLog.last);
        ActivityTaskManagerAdapter.result = 0;

        // startAppDetailsActivity: the settings details page of the package.
        la.startAppDetailsActivity(notesMain, ME, bounds, null);
        Intent d = (Intent) lastStart()[3];
        check(Settings.ACTION_APPLICATION_DETAILS_SETTINGS.equals(d.getAction()) && "package:com.example.notes".equals(String.valueOf(d.getData()))
                && Integer.valueOf(20010042).equals(d.extras.get("uId"))
                && d.getFlags() == (Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK) && d.getSourceBounds() == bounds
                && d.getComponent() == null && (Integer) lastStart()[8] == Intent.FLAG_ACTIVITY_NEW_TASK, "details intent: " + d);
        la.startAppDetailsActivity(new ComponentName(NOPE, "x"), ME, null, null);
        check(Integer.valueOf(-1).equals(((Intent) lastStart()[3]).extras.get("uId")), "unknown package: uId -1");
        before = ActivityTaskManagerAdapter.starts.size();
        ok("details for another user: nothing", () -> la.startAppDetailsActivity(notesMain, OTHER, null, null));
        rejectsSecurity("Permission Denial: package=com.example.notes does not belong to uid=20010000",
                () -> v(() -> service.showAppDetailsAsUser(null, ctx.thread, NOTES, null, notesMain, null, null, ME)));
        check(ActivityTaskManagerAdapter.starts.size() == before, "nothing started");

        // startPackageInstallerSessionDetailsActivity: the market page of the session's package.
        PackageInstaller.SessionInfo session = new PackageInstaller.SessionInfo();
        session.appPackageName = NOTES;
        session.user = ME;
        la.startPackageInstallerSessionDetailsActivity(session, bounds, null);
        Intent m = (Intent) lastStart()[3];
        check(Intent.ACTION_VIEW.equals(m.getAction()) && "market://details?id=com.example.notes".equals(String.valueOf(m.getData()))
                && "android-app://ginlemon.flowerfree".equals(String.valueOf(m.extras.get(Intent.EXTRA_REFERRER)))
                && m.getFlags() == 0 && m.getSourceBounds() == bounds && (Integer) lastStart()[8] == Intent.FLAG_ACTIVITY_NEW_TASK,
                "session details intent: " + m + " data=" + m.getData());
        session.user = OTHER;
        before = ActivityTaskManagerAdapter.starts.size();
        ok("another user: nothing", () -> la.startPackageInstallerSessionDetailsActivity(session, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == before, "nothing started for another user");

        // Launch intents are for START_TASKS_FROM_RECENTS holders.
        rejectsSecurity("Permission START_TASKS_FROM_RECENTS required", () -> la.getMainActivityLaunchIntent(notesMain, null, ME));
        check(la.getActivityLaunchIntentForAllApps(ME).isEmpty(), "no launch intents");
        check(la.getActivityLaunchIntentForAllApps(OTHER).isEmpty(), "another user: none");
        grant(RECENTS, true);
        rejects(ActivityNotFoundException.class, "Activity could not be found", () -> la.getMainActivityLaunchIntent(notesMain, null, OTHER));
        rejectsSecurity("Attempt to launch activity without  category Intent.CATEGORY_LAUNCHER ComponentInfo{com.nope/x}",
                () -> la.getMainActivityLaunchIntent(new ComponentName(NOPE, "x"), null, ME));
        rejectsSecurity("getActivityLaunchIntent requires a PendingIntent created by the system",
                () -> la.getMainActivityLaunchIntent(notesMain, null, ME));
        check(la.getActivityLaunchIntentForAllApps(ME).isEmpty(), "a holder: deferred, none");
        grant(RECENTS, false);
    }

    static void shortcuts() {
        LauncherApps la = new LauncherApps(ctx);
        Listener cb = new Listener();
        ShortcutQueryWrapper query = new ShortcutQueryWrapper(new LauncherApps.ShortcutQuery());
        check(!la.hasShortcutHostPermission(), "not the default launcher");
        check(logged("W Default launcher not found. userId=200"), "ShortcutService's log");
        check(!c(() -> service.hasShortcutHostPermission(SHARED)), "a package of this uid: verified, not a host");
        // The permission helper: an OH grant without the manifest request is not held; nor is a pseudo mapping.
        testRow(SHORTCUTS, TEST_ROWS.get(SHORTCUTS));
        AppOpsManagerAdapter.granted.add(TEST_ROWS.get(SHORTCUTS));
        check(!la.hasShortcutHostPermission(), "unrequested ACCESS_SHORTCUTS is not held");
        grant(SHORTCUTS, false);
        request(SHORTCUTS, true);
        check(PermissionMapper.isPseudo(PermissionMapper.mapToOHAll(SHORTCUTS)[0]), "production leaves ACCESS_SHORTCUTS unmapped");
        AppOpsManagerAdapter.granted.add(PermissionMapper.mapToOHAll(SHORTCUTS)[0]);
        check(!la.hasShortcutHostPermission(), "a pseudo mapping is not held");
        AppOpsManagerAdapter.granted.remove(PermissionMapper.mapToOHAll(SHORTCUTS)[0]);
        request(SHORTCUTS, false);
        rejectsSecurity(MISMATCH, () -> c(() -> service.hasShortcutHostPermission(NOTES)));
        // ensureShortcutPermission for every shortcut method.
        rejectsSecurity(NO_SHORTCUTS, () -> la.pinShortcuts(NOTES, List.of("a"), ME));
        rejectsSecurity(NO_SHORTCUTS, () -> la.startShortcut(NOTES, "compose", null, null, ME));
        rejectsSecurity(NO_SHORTCUTS, () -> c(() -> service.getShortcuts(OWN, query, ME)));
        rejectsSecurity(NO_SHORTCUTS, () -> c(() -> service.getShortcutIconResId(OWN, NOTES, "a", 200)));
        rejectsSecurity(NO_SHORTCUTS, () -> c(() -> service.getShortcutIconFd(OWN, NOTES, "a", 200)));
        rejectsSecurity(NO_SHORTCUTS, () -> c(() -> service.getShortcutIconUri(OWN, NOTES, "a", 200)));
        rejectsSecurity(NO_SHORTCUTS, () -> c(() -> service.getShortcutConfigActivityIntent(OWN, new ComponentName(NOTES, "q"), ME)));
        rejectsSecurity(NO_SHORTCUTS, () -> c(() -> service.getShortcutIntent(OWN, NOTES, "a", null, ME)));
        rejectsSecurity(NO_SHORTCUTS, () -> v(() -> service.registerShortcutChangeCallback(OWN, query, null)));
        rejectsSecurity(NO_SHORTCUTS, () -> v(() -> service.unregisterShortcutChangeCallback(OWN, null)));
        rejectsSecurity(NO_SHORTCUTS, () -> c(() -> service.getActivityOverrides(OWN, 200)));
        rejectsSecurity(NO_SHORTCUTS, () -> v(() -> service.cacheShortcuts(OWN, NOTES, List.of("a"), ME, 1)));
        rejectsSecurity(NO_SHORTCUTS, () -> v(() -> service.uncacheShortcuts(OWN, NOTES, List.of("a"), ME, 1)));
        check(la.getAvailableShortcuts(ME).isEmpty() && la.getAvailableShortcuts(OTHER).isEmpty(), "no available shortcuts");
        // startShortcut: another user returns false (the client's ActivityNotFoundException); the shortcut checks.
        rejects(ActivityNotFoundException.class, "Shortcut could not be started", () -> la.startShortcut(NOTES, "a", null, null, OTHER));
        rejects(IllegalArgumentException.class, "packageName", () -> la.startShortcut("", "a", null, null, ME));
        rejects(IllegalArgumentException.class, "shortcutId", () -> la.startShortcut(NOTES, "", null, null, ME));
        rejects(NullPointerException.class, null, () -> c(() -> service.getShortcutIntent(OWN, NOTES, null, null, ME)));
        // pinShortcuts for a user that does not exist: UserProperties null, before any permission check.
        rejects(NullPointerException.class, null, () -> la.pinShortcuts(NOTES, List.of("a"), OTHER));

        // An ACCESS_SHORTCUTS holder (not an ordinary app): deferred, or AOSP's answer where it needs no shortcut state.
        grant(SHORTCUTS, true);
        check(la.hasShortcutHostPermission(), "ACCESS_SHORTCUTS: host permission");
        rejectsSecurity("getShortcuts requires the Android shortcut service", () -> c(() -> service.getShortcuts(OWN, query, ME)));
        rejectsSecurity("pinShortcuts requires the Android shortcut service", () -> la.pinShortcuts(NOTES, List.of("a"), ME));
        rejectsSecurity("startShortcut requires the Android shortcut service", () -> la.startShortcut(NOTES, "a", null, null, ME));
        rejectsSecurity("cacheShortcuts requires the Android shortcut service", () -> v(() -> service.cacheShortcuts(OWN, NOTES, List.of("a"), ME, 1)));
        ok("cache for another user", () -> v(() -> service.cacheShortcuts(OWN, NOTES, List.of("a"), OTHER, 1)));
        ok("uncache for another user", () -> v(() -> service.uncacheShortcuts(OWN, NOTES, List.of("a"), OTHER, 1)));
        check(c(() -> service.getShortcutIconResId(OWN, NOTES, "a", 201)) == 0 && c(() -> service.getShortcutIconFd(OWN, NOTES, "a", 201)) == null
                && c(() -> service.getShortcutIconUri(OWN, NOTES, "a", 201)) == null, "another user's icons");
        check(c(() -> service.getActivityOverrides(OWN, 200)).isEmpty(), "no managed profile: no overrides");
        check(la.getAvailableShortcuts(ME).isEmpty(), "deferred getShortcuts: none available");
        rejectsSecurity(MISMATCH, () -> c(() -> service.getShortcuts(NOTES, query, ME)));
        grant(SHORTCUTS, false);

        // Package installer sessions and callbacks: none on this product; the calling package is verified.
        check(la.getAllPackageInstallerSessions().isEmpty(), "no sessions");
        rejectsSecurity(MISMATCH, () -> c(() -> service.getAllSessions(NOTES)));
        // registerPackageInstallerCallback: verified, then nothing kept (no installer, no way for the client to remove it).
        ok("installer callback", () -> v(() -> service.registerPackageInstallerCallback(OWN, cb)));
        rejectsSecurity(MISMATCH, () -> v(() -> service.registerPackageInstallerCallback(NOTES, new Listener())));
        rejectsSecurity(MISMATCH, () -> v(() -> service.registerPackageInstallerCallback(NOTES, null)));
        rejects(NullPointerException.class, null, () -> v(() -> service.registerPackageInstallerCallback(OWN, null)));
        // Dump callbacks need READ_FRAME_BUFFER; without it AOSP only logs.
        RemoteCallbackList<?> dumps = field(LauncherAppsAdapter.getInstance(), "mDumpCallbacks");
        v(() -> service.registerDumpCallback(cb));
        check(dumps.getRegisteredCallbackCount() == 0 && logged("W caller lacks permissions to registerDumpCallback"), "not registered");
        grant(FRAME, true);
        v(() -> service.registerDumpCallback(cb));
        check("ginlemon.flowerfree".equals(dumps.cookieOf(cb)), "registered with the uid's name");
        grant(FRAME, false);
        v(() -> service.unRegisterDumpCallback(cb));
        check(dumps.getRegisteredCallbackCount() == 1 && logged("W caller lacks permissions to unRegisterDumpCallback"), "kept without permission");
        grant(FRAME, true);
        v(() -> service.unRegisterDumpCallback(cb));
        check(dumps.getRegisteredCallbackCount() == 0, "unregistered");
        grant(FRAME, false);
        v(() -> service.setArchiveCompatibilityOptions(true, false));
        check(("PARTIAL setArchiveCompatibilityOptions(true, false): archive app-op modes not recorded (no archived package)").equals(AdapterLog.last),
                "archive options [PARTIAL]: " + AdapterLog.last);
    }

    static void users() {
        LauncherApps la = new LauncherApps(ctx);
        check(la.getProfiles().equals(List.of(ME)), "profiles: the caller's user");
        check(c(() -> service.getUserProfiles()).equals(List.of(ME)), "getUserProfiles");
        check(la.getLauncherUserInfo(ME) == null && "PARTIAL getLauncherUserInfo: no user type or serial number for user 200 -> null".equals(AdapterLog.last),
                "LauncherUserInfo [PARTIAL]");
        check(la.getLauncherUserInfo(OTHER) == null, "another user");
        check(la.getPreInstalledSystemPackages(ME).isEmpty() && "PARTIAL getPreInstalledSystemPackages: no system-package allowlist -> empty".equals(AdapterLog.last),
                "preinstalled [PARTIAL]");
        check(la.getPreInstalledSystemPackages(OTHER).isEmpty(), "another user: empty");
        check(la.getAppMarketActivityIntent(NOTES, ME) == null
                && "DEFERRED getAppMarketActivityIntent requires a PendingIntent created by the system -> null".equals(AdapterLog.last), "market [PARTIAL]");
        AdapterLog.last = null;
        check(la.getAppMarketActivityIntent(null, OTHER) == null && AdapterLog.last.startsWith("W Can't access AppMarketActivity"), "another user");
        // Private space: only for the home role holder or an ACCESS_HIDDEN_PROFILES_FULL holder.
        check(la.getPrivateSpaceSettingsIntent() == null && "W Caller cannot access hidden profiles".equals(AdapterLog.last), "no access");
        grant(HIDDEN_FULL, true);
        PackageManagerAdapter.calls.clear();
        check(la.getPrivateSpaceSettingsIntent() == null, "no private-space settings activity here");
        check(PackageManagerAdapter.calls.equals(List.of("query com.android.settings.action.OPEN_PRIVATE_SPACE_SETTINGS [] pkg=null cmp=null type=null flags=100000")),
                "the system-only query: " + PackageManagerAdapter.calls);
        grant(HIDDEN_FULL, false);
    }

    /** Where AOSP orders two checks, a caller failing both gets AOSP's first answer. */
    static void order() {
        ComponentName notesMain = new ComponentName(NOTES, "com.example.notes.MainActivity");
        // The permission before the user (getActivityLaunchIntent).
        rejectsSecurity("Permission START_TASKS_FROM_RECENTS required", () -> c(() -> service.getActivityLaunchIntent(OWN, notesMain, OTHER)));
        // The user before the launcher-intent check (startActivityAsUser): nothing, not a SecurityException.
        ok("user first", () -> v(() -> service.startActivityAsUser(null, ctx.thread, OWN, null, new ComponentName(NOPE, "x"), null, null, OTHER)));
        // The launcher-intent check before the package check (ATMS).
        rejectsSecurity("Attempt to launch activity without  category Intent.CATEGORY_LAUNCHER ComponentInfo{com.nope/x}",
                () -> v(() -> service.startActivityAsUser(null, ctx.thread, NOTES, null, new ComponentName(NOPE, "x"), null, null, ME)));
        rejectsSecurity("Cannot launch non-exported components ComponentInfo{com.example.vault/com.example.vault.LockScreen}",
                () -> v(() -> service.startActivityAsUser(null, ctx.thread, NOTES, null, new ComponentName(VAULT, "com.example.vault.LockScreen"), null, null, ME)));
        // verifyCallingPackage before the user (getAppUsageLimit, startShortcut) and before the host check.
        rejectsSecurity(MISMATCH, () -> c(() -> service.startShortcut(null, NOTES, NOTES, null, "a", null, null, 201)));
        rejectsSecurity(MISMATCH, () -> c(() -> service.getShortcuts(NOTES, null, ME)));
        rejectsSecurity(MISMATCH, () -> v(() -> service.pinShortcuts(NOTES, NOTES, List.of("a"), ME)));
        rejectsSecurity(MISMATCH, () -> v(() -> service.cacheShortcuts(NOTES, NOTES, List.of("a"), ME, 1)));
        // startShortcut: the user before isPinnedByCaller's argument checks, which come before the host check.
        check(!c(() -> service.startShortcut(null, OWN, "", null, "", null, null, 201)), "another user: false first");
        rejects(IllegalArgumentException.class, "packageName", () -> c(() -> service.startShortcut(null, OWN, null, null, null, null, null, 200)));
        // The host check before the user (getShortcutIconUri / pinShortcuts on the own user).
        rejectsSecurity(NO_SHORTCUTS, () -> c(() -> service.getShortcutIconUri(OWN, NOTES, "a", 201)));
        // getShortcutIntent: the arguments before the permission.
        rejects(NullPointerException.class, null, () -> c(() -> service.getShortcutIntent(NOTES, null, "a", null, ME)));
        // getAppUsageLimit: verify, then the user, then the recents check.
        check(c(() -> service.getAppUsageLimit(OWN, NOTES, OTHER)) == null, "the user before the recents check");
        // getShortcutConfigActivities: the home-screen check before the user check.
        rejects(NullPointerException.class, null, () -> c(() -> service.getShortcutConfigActivities(OWN, null, SYSTEM_USER)));
        // isActivityEnabled: the user before the component lookup.
        check(!c(() -> service.isActivityEnabled(OWN, new ComponentName(NOPE, "x"), OTHER)), "user before Unknown component");
        // Archive options need no check (AOSP sets the caller's own uid modes).
        ok("archive options", () -> v(() -> service.setArchiveCompatibilityOptions(false, false)));
    }

    /** No adapter lock is held across a package lookup: the listener list stays usable while verify runs. */
    /** Calls f on a worker and waits for it (2 s): true when the worker got through. */
    static boolean through(Runnable f) {
        Thread t = worker(f);
        try {
            t.join(2000);
        } catch (InterruptedException e) {
            throw new AssertionError(e);
        }
        return !t.isAlive();
    }

    /** No adapter lock is held across a package lookup or a listener call: the listener list stays usable. */
    static void locking() {
        Thrower l0 = new Thrower(null, null), l1 = new Thrower(null, null), l2 = new Thrower(null, null);
        int[] stuck = {0}, probes = {0};
        PackageManagerAdapter.onUidQuery = () -> {
            probes[0]++;
            // Another listener (never registered) is removed while the lookup runs.
            if (!through(() -> v(() -> LauncherAppsAdapter.getInstance().removeOnAppsChangedListener(l0)))) stuck[0]++;
        };
        try {
            // A package of this uid other than the app's own is looked up (getPackageUid), twice.
            v(() -> service.addOnAppsChangedListener(SHARED, l1));
            v(() -> service.addOnAppsChangedListener(SHARED, l2));
        } finally {
            PackageManagerAdapter.onUidQuery = null;
        }
        check(probes[0] == 2 && stuck[0] == 0, "verifyCallingPackage ran under the listener lock: probes=" + probes[0] + " stuck=" + stuck[0]);
        check(listeners().cookieOf(l1) != null && listeners().cookieOf(l2) != null, "registered after the probes");
        v(() -> service.removeOnAppsChangedListener(l1));
        v(() -> service.removeOnAppsChangedListener(l2));
        // Binder.getCallingUid() is another app's: nothing above used it (cookies, verify, starts are this process's).
        check(Binder.getCallingUid() == 20010099, "the binder calling uid stayed another app's");
    }

    static void permissions() {
        LauncherApps la = new LauncherApps(ctx);
        ComponentName locked = new ComponentName(SECURE, "com.example.secure.Locked");
        ComponentName picker = new ComponentName(SHARED, "ginlemon.flowerfree.iconpacks.Picker");
        String caller = "ProcessRecord{" + Integer.toHexString(System.identityHashCode(ctx.thread)) + " 4321:ginlemon.flowerfree/u200a0}";
        String launch = "Intent{android.intent.action.MAIN [android.intent.category.LAUNCHER] pkg=null cmp=" + locked + "}";
        String denial = "Permission Denial: starting " + launch + " from " + caller + " (pid=4321, uid=20010000) requires " + OPEN_VAULT;
        int before = ActivityTaskManagerAdapter.starts.size();
        // Another app's exported launcher activity needs a permission this app does not hold: AOSP's refusal, no start.
        rejectsSecurity(denial, () -> la.startMainActivity(locked, ME, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == before && logged("W " + denial), "refused before the start, logged");
        // Without a caller thread AOSP has no caller process: "from null".
        rejectsSecurity(denial.replace(" from " + caller, " from null"),
                () -> v(() -> service.startActivityAsUser(null, null, OWN, null, locked, null, null, ME)));
        // The package check (ATMS) comes before the permission check (ActivityStarter).
        rejectsSecurity("Permission Denial: package=com.example.notes does not belong to uid=20010000",
                () -> v(() -> service.startActivityAsUser(null, ctx.thread, NOTES, null, locked, null, null, ME)));
        // The same app (a package of this uid) needs no permission.
        ok("own app's protected activity", () -> la.startMainActivity(picker, ME, null, null));
        check(picker.equals(((Intent) lastStart()[3]).getComponent()), "the same app's activity started");
        // START_ANY_ACTIVITY skips the check.
        grant(START_ANY, true);
        ok("START_ANY_ACTIVITY", () -> la.startMainActivity(locked, ME, null, null));
        check(locked.equals(((Intent) lastStart()[3]).getComponent()), "started with START_ANY_ACTIVITY");
        grant(START_ANY, false);
        // A held permission (a requested normal one) passes; an unrequested one does not.
        PackageManagerAdapter.Act lockedAct = PackageManagerAdapter.installed.get(SECURE).acts.get(0);
        lockedAct.permission = INTERNET;
        ok("a held permission", () -> la.startMainActivity(locked, ME, null, null));
        lockedAct.permission = "android.permission.CAMERA";
        rejectsSecurity(denial.replace(OPEN_VAULT, "android.permission.CAMERA"), () -> la.startMainActivity(locked, ME, null, null));
        lockedAct.permission = OPEN_VAULT;
        // The market page of a session: the one VIEW activity among the parsed packages is the target.
        PackageInstaller.SessionInfo session = new PackageInstaller.SessionInfo();
        session.appPackageName = NOTES;
        session.user = ME;
        PackageManagerAdapter.Act page = PackageManagerAdapter.installed.get(STORE).acts.get(0);
        page.permission = "com.example.store.permission.DETAILS";
        String view = "Intent{android.intent.action.VIEW [] pkg=null cmp=null}";
        int mid = ActivityTaskManagerAdapter.starts.size();
        rejectsSecurity("Permission Denial: starting " + view + " from " + caller + " (pid=4321, uid=20010000) requires com.example.store.permission.DETAILS",
                () -> la.startPackageInstallerSessionDetailsActivity(session, null, null));
        // Not exported: refused whatever the permission (none here).
        page.exported = false;
        page.permission = null;
        rejectsSecurity("Permission Denial: starting " + view + " from " + caller + " (pid=4321, uid=20010000) not exported from uid 20010051",
                () -> la.startPackageInstallerSessionDetailsActivity(session, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == mid, "refused market starts started nothing");
        page.exported = true;
        page.permission = null;
        ok("an unprotected market page", () -> la.startPackageInstallerSessionDetailsActivity(session, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == mid + 1, "started");
        // MATCH_DEFAULT_ONLY: the protected VIEW handler without CATEGORY_DEFAULT is not the target; the store page is.
        page.permission = "com.example.store.permission.DETAILS";
        rejectsSecurity("Permission Denial: starting " + view + " from " + caller + " (pid=4321, uid=20010000) requires com.example.store.permission.DETAILS",
                () -> la.startPackageInstallerSessionDetailsActivity(session, null, null));
        page.permission = null;
        // The app-details page goes to OH Settings (IntentWantConverter): the APK's protected handlers are not the target.
        ok("app details with a protected APK handler", () -> la.startAppDetailsActivity(new ComponentName(NOTES, "x"), ME, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == mid + 2, "the details page started");
        // An OH-native ability: its record carries no Android permission (OH applies its own when it starts it).
        PackageManagerAdapter.Act ability = PackageManagerAdapter.installed.get(CALENDAR).acts.get(0);
        ability.permission = "ohos.permission.READ_CALENDAR";
        ok("an OH ability", () -> la.startMainActivity(new ComponentName(CALENDAR, "com.ohos.calendar.MainAbility"), ME, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == mid + 3, "the OH ability started");
        check(PackageManagerAdapter.calls.contains("ohapp " + CALENDAR), "OH-native by BMS's record (bundleType)");
        ability.permission = null;
        unreadable(la, locked, launch, caller, session, view);
        appDefined(la, locked, launch, caller);
    }

    /** A target whose manifest this process cannot read: OH-native only by BMS's record, else refused, never unchecked. */
    static void unreadable(LauncherApps la, ComponentName locked, String launch, String caller,
            PackageInstaller.SessionInfo session, String view) {
        PackageManagerAdapter.Pkg secure = PackageManagerAdapter.installed.get(SECURE);
        String tail = " (pid=4321, uid=20010000) cannot be checked: the manifest of ";
        String refused = "Permission Denial: starting " + launch + " from " + caller + tail + SECURE + " is not readable";
        int before = ActivityTaskManagerAdapter.starts.size();
        // An Android bundle (bundleType APP_ANDROID) whose APK cannot be read: refused, logged.
        secure.unreadable = true;
        AdapterLog.lines.clear();
        rejectsSecurity(refused, () -> la.startMainActivity(locked, ME, null, null));
        check(logged("W " + refused), "the refusal logged");
        // Unknown: BMS shows no record, or a record without bundleType: refused the same way.
        secure.bmsHidden = true;
        rejectsSecurity(refused, () -> la.startMainActivity(locked, ME, null, null));
        secure.bmsHidden = false;
        PackageManagerAdapter.bmsNoBundleType = true;
        rejectsSecurity(refused, () -> la.startMainActivity(locked, ME, null, null));
        PackageManagerAdapter.bmsNoBundleType = false;
        // The explicit target's package is the component's, also when the ActivityInfo lookup finds nothing.
        PackageManagerAdapter.activityInfoNull = true;
        rejectsSecurity(refused, () -> la.startMainActivity(locked, ME, null, null));
        secure.unreadable = false;
        // A readable package without the component: AOSP's START_CLASS_NOT_FOUND, a result LauncherApps ignores.
        ok("no such component in a readable package", () -> la.startMainActivity(locked, ME, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == before + 1, "started (the result is the activity path's)");
        PackageManagerAdapter.activityInfoNull = false;
        // An implicit start resolving to one activity of an unreadable package: refused.
        PackageManagerAdapter.Pkg store = PackageManagerAdapter.installed.get(STORE);
        store.unreadable = true;
        rejectsSecurity("Permission Denial: starting " + view + " from " + caller + tail + STORE + " is not readable",
                () -> la.startPackageInstallerSessionDetailsActivity(session, null, null));
        store.unreadable = false;
        check(ActivityTaskManagerAdapter.starts.size() == before + 1, "refused starts started nothing");
    }

    /** Permissions an app defines: AppIdPermissionPolicy's rule over the defining package's parsed manifest. */
    static void appDefined(LauncherApps la, ComponentName locked, String launch, String caller) {
        PackageManagerAdapter.Act lockedAct = PackageManagerAdapter.installed.get(SECURE).acts.get(0);
        PackageManagerAdapter.Pkg secure = PackageManagerAdapter.installed.get(SECURE);
        String prefix = "Permission Denial: starting " + launch + " from " + caller + " (pid=4321, uid=20010000) requires ";
        int before = ActivityTaskManagerAdapter.starts.size();
        // Signature: requested, another signer -> not held; the same signer -> held; a lineage -> not held ([PARTIAL]).
        request(OPEN_VAULT, true);
        rejectsSecurity(prefix + OPEN_VAULT, () -> la.startMainActivity(locked, ME, null, null));
        secure.signer = "ginlemon";
        ok("the same signer", () -> la.startMainActivity(locked, ME, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == before + 1, "started with the signature permission");
        check(PackageManagerAdapter.calls.contains("package com.example.secure flags=" + Integer.toHexString(PackageManager.GET_PERMISSIONS))
                && PackageManagerAdapter.calls.contains("signatures com.example.secure ginlemon.flowerfree"), "the definition and the signers");
        secure.lineage = true;
        AdapterLog.last = null;
        rejectsSecurity(prefix + OPEN_VAULT, () -> la.startMainActivity(locked, ME, null, null));
        check(logged("PARTIAL signature permission of com.example.secure: a signing lineage is not modelled -> not held"), "lineage [PARTIAL]");
        secure.lineage = false;
        secure.signer = "secure";
        request(OPEN_VAULT, false);
        // Normal: held when requested (defined by the package it protects), not otherwise.
        lockedAct.permission = SEE;
        rejectsSecurity(prefix + SEE, () -> la.startMainActivity(locked, ME, null, null));
        request(SEE, true);
        ok("an app-defined normal permission", () -> la.startMainActivity(locked, ME, null, null));
        check(ActivityTaskManagerAdapter.starts.size() == before + 2, "started with the normal permission");
        request(SEE, false);
        // Dangerous: no runtime grant source ([PARTIAL]).
        lockedAct.permission = HINT;
        request(HINT, true);
        rejectsSecurity(prefix + HINT, () -> la.startMainActivity(locked, ME, null, null));
        check(logged("PARTIAL app-defined dangerous permission " + HINT + ": no runtime grant source -> not held"), "dangerous [PARTIAL]");
        request(HINT, false);
        // Undefined: not granted, even requested.
        lockedAct.permission = NOWHERE;
        request(NOWHERE, true);
        rejectsSecurity(prefix + NOWHERE, () -> la.startMainActivity(locked, ME, null, null));
        // Declared by this app's own manifest (signature, or normal), not by the package it protects: not held -- AOSP
        // would not install a redeclaration by another signer (INSTALL_FAILED_DUPLICATE_PERMISSION).
        PackageManagerAdapter.Pkg self = PackageManagerAdapter.installed.get(OWN);
        self.defines.add(new android.content.pm.PermissionInfo(NOWHERE, android.content.pm.PermissionInfo.PROTECTION_SIGNATURE));
        rejectsSecurity(prefix + NOWHERE, () -> la.startMainActivity(locked, ME, null, null));
        self.defines.set(self.defines.size() - 1,
                new android.content.pm.PermissionInfo(NOWHERE, android.content.pm.PermissionInfo.PROTECTION_NORMAL));
        rejectsSecurity(prefix + NOWHERE, () -> la.startMainActivity(locked, ME, null, null));
        self.defines.remove(self.defines.size() - 1);
        request(NOWHERE, false);
        lockedAct.permission = OPEN_VAULT;
        check(ActivityTaskManagerAdapter.starts.size() == before + 2, "refusals started nothing");
    }

    interface Call<T> { T run() throws RemoteException; }
    interface VoidCall { void run() throws RemoteException; }

    static void v(VoidCall call) {
        try {
            call.run();
        } catch (RemoteException e) {
            throw new AssertionError("RemoteException from an in-process call", e);
        }
    }

    static <T> T c(Call<T> call) {
        try {
            return call.run();
        } catch (RemoteException e) {
            throw new AssertionError("RemoteException from an in-process call", e);
        }
    }
}
'''

A = ADAPTER
R = ROUTE
P = PM_ADAPTER
MUTATIONS = [
    # The route (OHServiceManager.lookupAdapter).
    ('route returns null', R, '                return getAdapterBinder("adapter.launcherapps.LauncherAppsAdapter");',
     '                return null; // return getAdapterBinder("adapter.launcherapps.LauncherAppsAdapter");'),
    ('route commented out', R, '            case "launcherapps":\n                return getAdapterBinder("adapter.launcherapps.LauncherAppsAdapter");',
     '            // case "launcherapps":\n            //     return getAdapterBinder("adapter.launcherapps.LauncherAppsAdapter");'),
    # The caller's identity and verifyCallingPackage.
    ('caller is the binder calling uid', A, '    private static int callingUid() {\n        return Process.myUid();',
     '    private static int callingUid() {\n        return android.os.Binder.getCallingUid();'),
    ('any package is the caller\'s', A, '        return UserHandle.isSameApp(pkgUid, uid);', '        return true;'),
    ('verify without its flags', A, '    private static final long VERIFY_FLAGS = DIRECT_BOOT | PackageManager.MATCH_UNINSTALLED_PACKAGES;',
     '    private static final long VERIFY_FLAGS = 0;'),
    ('verify text', A, '            throw new SecurityException("Calling package name mismatch");',
     '            throw new SecurityException("Package does not belong to the caller");'),
    ('listener without verify', A, '        verifyCallingPackage(callingPackage);\n        int count;\n', '        int count;\n'),
    ('installer callback without verify', A,
     '        verifyCallingPackage(callingPackage);\n        // PackageInstallerService.registerCallback keeps', '        // PackageInstallerService.registerCallback keeps'),
    ('sessions without verify', A, '        verifyCallingPackage(callingPackage);\n        // The caller\'s user and its profiles',
     '        // The caller\'s user and its profiles'),
    ('host permission without verify', A, '    public boolean hasShortcutHostPermission(String callingPackage) {\n        verifyCallingPackage(callingPackage);\n',
     '    public boolean hasShortcutHostPermission(String callingPackage) {\n'),
    ('usage limit without verify', A, '            UserHandle user) {\n        verifyCallingPackage(callingPackage);\n        if (!canAccessProfile(user.getIdentifier(), "Cannot access usage limit")) {',
     '            UserHandle user) {\n        if (!canAccessProfile(user.getIdentifier(), "Cannot access usage limit")) {'),
    ('shortcut permission without verify', A, '        verifyCallingPackage(callingPackage, callerUid);\n        if (!hasShortcutHostPermission(',
     '        if (!hasShortcutHostPermission('),
    ('strict shortcut permission without verify', A,
     '        verifyCallingPackage(callingPackage);\n        if (!checkPermission(ACCESS_SHORTCUTS, callingPid(), callingUid())) {',
     '        if (!checkPermission(ACCESS_SHORTCUTS, callingPid(), callingUid())) {'),
    ('startShortcut without verify', A, '        verifyCallingPackage(callingPackage, callerUid);\n        if (!canAccessProfile(targetUserId, "Cannot start activity")) {',
     '        if (!canAccessProfile(targetUserId, "Cannot start activity")) {'),
    # canAccessProfile.
    ('every user accessible', A, '        if (targetUserId == callingUserId) {\n            return true;\n        }',
     '        if (true) {\n            return true;\n        }'),
    ('a cross-user holder served', A, '            throw deferred(message + " for user " + targetUserId, ANOTHER_USER);', '            return true;'),
    ('no profile log', A, '        AdapterLog.w(TAG, message + " for disabled profile " + targetUserId + " from " + callingUserId);\n', ''),
    # getLauncherActivities.
    ('launcher query without the category', A, '.addCategory(Intent.CATEGORY_LAUNCHER).setPackage(packageName),\n',
     '.setPackage(packageName),\n'),
    ('launcher query without direct-boot flags', A,
     '        final List<ResolveInfo> apps = pm().queryIntentActivities(intent, intent.getType(), DIRECT_BOOT,',
     '        final List<ResolveInfo> apps = pm().queryIntentActivities(intent, intent.getType(), 0,'),
    ('hidden-icon setting ignored', A, '        if (showHiddenLauncherIconApps() == 0) {', '        if (false) {'),
    ('hidden-icon setting default 0', A, 'Settings.Global.SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED,\n                1);',
     'Settings.Global.SHOW_HIDDEN_LAUNCHER_ICON_APPS_ENABLED,\n                0);'),
    ('synthetic activity for a system app', A, '        if (appInfo == null || appInfo.isSystemApp() || appInfo.isUpdatedSystemApp()) {',
     '        if (appInfo == null) {'),
    ('synthetic activity without permissions', A,
     '        return requestsPermissions(appInfo.packageName) && hasDefaultEnableLauncherActivity(appInfo.packageName);',
     '        return hasDefaultEnableLauncherActivity(appInfo.packageName);'),
    ('synthetic activity without a launcher activity', A,
     '        return requestsPermissions(appInfo.packageName) && hasDefaultEnableLauncherActivity(appInfo.packageName);',
     '        return requestsPermissions(appInfo.packageName);'),
    ('default-enabled check without disabled components', A,
     '                PackageManager.MATCH_DISABLED_COMPONENTS, callingUserId()).getList();', '                0, callingUserId()).getList();'),
    ('synthetic activity not added', A, 'getHiddenAppActivityInfo(packageName, user);\n                if (info != null) {\n                    result.add(info);',
     'getHiddenAppActivityInfo(packageName, user);\n                if (info != null) {'),
    ('synthetic activity not added to the full list', A,
     'getHiddenAppActivityInfo(candidate, user);\n                if (info != null) {\n                    result.add(info);',
     'getHiddenAppActivityInfo(candidate, user);\n                if (info != null) {'),
    ('synthetic activity next to launcher activities', A,
     '            if (result.size() > 0) {\n                return launcherActivities;\n            }\n', ''),
    ('loading progress 0', A, '1f /* progress */', '0f /* progress */'),
    ('a removed package listed', A, '        if (app == null) {\n            return null;\n        }\n        if (activityInfo.applicationInfo == null) {',
     '        if (activityInfo.applicationInfo == null) {'),
    ('multi-instance true', A, '            } catch (Exception e2) {\n                return false;', '            } catch (Exception e2) {\n                return true;'),
    ('multi-instance without the app fallback', A, '        } catch (Exception e) {\n            try {',
     '        } catch (Exception e) {\n            if (e != null) return false;\n            try {'),
    ('routed count 0', A, '"list", result.getList().size())', '"list", 0)'),
    ('routed branch fixed', A, 'packageName == null ? "ALL_PACKAGES" : "ONE_PACKAGE"', '"ONE_PACKAGE"'),
    ('routed listener count 0', A, '"list", count)', '"list", 0)'),
    # resolveLauncherActivityInternal.
    ('resolve without the user check', A,
     '        if (!canAccessProfile(user.getIdentifier(), "Cannot resolve activity")) {\n            return null;\n        }\n', ''),
    ('resolve a null component', A, '        if (component == null || component.getPackageName() == null) {', '        if (false) {'),
    ('resolve without direct-boot flags', A,
     '        ActivityInfo activityInfo = pm().getActivityInfo(component, DIRECT_BOOT, user.getIdentifier());',
     '        ActivityInfo activityInfo = pm().getActivityInfo(component, 0, user.getIdentifier());'),
    # Shortcut config activities and the home-screen check.
    ('config activities of MAIN', A, 'new Intent(Intent.ACTION_CREATE_SHORTCUT).setPackage(packageName), OH_ACTION_CREATE_SHORTCUT',
     'new Intent(Intent.ACTION_MAIN).setPackage(packageName), OH_ACTION_CREATE_SHORTCUT'),
    ('another user\'s home screen supported', A, '        if (userId != callingUserId()) {\n            throw new NullPointerException(',
     '        if (false) {\n            throw new NullPointerException('),
    # isPackageEnabled / isActivityEnabled / getApplicationInfo / suggestions / usage limit.
    ('isPackageEnabled without the archived flag', A, '        long callingFlag = DIRECT_BOOT | PackageManager.MATCH_ARCHIVED_PACKAGES;',
     '        long callingFlag = DIRECT_BOOT;'),
    ('a disabled app enabled', A, '        return info != null && (info.applicationInfo.enabled || info.applicationInfo.isArchived);',
     '        return info != null;'),
    ('isPackageEnabled without the user check', A,
     '        if (!canAccessProfile(user.getIdentifier(), "Cannot check package")) {\n            return false;\n        }\n'
     '        long callingFlag', '        long callingFlag'),
    ('default component state enabled', A,
     '            case PackageManager.COMPONENT_ENABLED_STATE_DEFAULT:\n                break; // Need to check the manifest\'s enabled state.',
     '            case PackageManager.COMPONENT_ENABLED_STATE_DEFAULT:\n                return true;'),
    ('enabled state checks the manifest', A, '            case PackageManager.COMPONENT_ENABLED_STATE_ENABLED:\n                return true;',
     '            case PackageManager.COMPONENT_ENABLED_STATE_ENABLED:\n                break;'),
    ('isActivityEnabled without the user check', A,
     '        if (!canAccessProfile(user.getIdentifier(), "Cannot check component")) {\n            return false;\n        }\n', ''),
    ('MATCH_ANY_USER passed on', A, 'flags & ~PackageManager.MATCH_ANY_USER, user.getIdentifier());', 'flags, user.getIdentifier());'),
    ('getApplicationInfo without the user check', A,
     '        if (!canAccessProfile(user.getIdentifier(), "Cannot check package")) {\n            return null;\n        }\n'
     '        // AOSP asks with the caller\'s identity cleared',
     '        // AOSP asks with the caller\'s identity cleared'),
    ('usage limit null', A, '        throw new SecurityException("Caller is not the recents app");', '        return null;'),
    ('usage limit: user before verify', A,
     '        verifyCallingPackage(callingPackage);\n        if (!canAccessProfile(user.getIdentifier(), "Cannot access usage limit")) {\n'
     '            return null;\n        }\n',
     '        if (!canAccessProfile(user.getIdentifier(), "Cannot access usage limit")) {\n            return null;\n        }\n'
     '        verifyCallingPackage(callingPackage);\n'),
    ('hidden from suggestions', A, '        // never set.\n        return false;', '        // never set.\n        return true;'),
    # Shortcut host permission.
    ('the caller is the home role holder', A, '    private static String homeRoleHolder() {\n        return null;',
     '    private static String homeRoleHolder() {\n        return ActivityThread.currentPackageName();'),
    ('ACCESS_SHORTCUTS ignored', A,
     '        if (checkPermission(ACCESS_SHORTCUTS, callingPid, callingUid)) {\n            return true;\n        }\n', ''),
    ('shortcut methods without the host check', A, '        if (!hasShortcutHostPermission(callingPackage, callerPid, callerUid)) {', '        if (false) {'),
    ('startShortcut without the user check', A,
     '        if (!canAccessProfile(targetUserId, "Cannot start activity")) {\n            return false;\n        }\n', ''),
    ('startShortcut without the package-name check', A, '        Preconditions.checkStringNotEmpty(packageName, "packageName");\n', ''),
    ('getShortcutIntent without the id check', A, '        Objects.requireNonNull(shortcutId);\n', ''),
    ('overrides deferred for a host', A, '        return new HashMap<>();', '        throw deferred("getActivityOverrides", SHORTCUT_SERVICE);'),
    ('cache without the user check', A,
     '        if (!canAccessProfile(targetUser.getIdentifier(), "Cannot cache shortcuts")) {\n            return;\n        }\n', ''),
    ('icon res id without the user check', A,
     '        if (!canAccessProfile(targetUserId, "Cannot access shortcuts")) {\n            return 0;\n        }\n', ''),
    ('the permission helper takes an unrequested permission', A,
     '        if (requested == null || !requested.contains(permission)) {\n            return false;\n        }\n',
     '        if (requested == null) {\n            return false;\n        }\n'),
    ('the permission helper takes a pseudo mapping', A, '            if (PermissionMapper.isPseudo(oh)\n                    || ', '            if ('),
    # Activity starts.
    ('start without the user check', A,
     '        if (!canAccessProfile(user.getIdentifier(), "Cannot start activity")) {\n            return;\n        }\n', ''),
    ('a non-exported component started', A, '                if (!activityInfo.exported) {', '                if (false) {'),
    ('any activity started', A, '        if (!canLaunch) {\n            AdapterLog.w(TAG, "getMainActivityLaunchIntent',
     '        if (false) {\n            AdapterLog.w(TAG, "getMainActivityLaunchIntent'),
    ('launch intent without the component', A, '                launchIntent.setComponent(component);\n', ''),
    ('launch intent keeps the package', A, '                launchIntent.setPackage(null);\n', ''),
    ('launch intent without reset-task', A,
     '        launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);',
     '        launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);'),
    ('launch without source bounds', A, '        launchIntent.setSourceBounds(sourceBounds);\n', ''),
    ('launch start flags 0', A, '                callingActivityToken /* resultTo */, Intent.FLAG_ACTIVITY_NEW_TASK, getActivityOptionsForLauncher(opts),',
     '                callingActivityToken /* resultTo */, 0, getActivityOptionsForLauncher(opts),'),
    ('launch without resultTo', A, '                callingActivityToken /* resultTo */, Intent.FLAG_ACTIVITY_NEW_TASK, getActivityOptionsForLauncher(opts),',
     '                null /* resultTo */, Intent.FLAG_ACTIVITY_NEW_TASK, getActivityOptionsForLauncher(opts),'),
    ('no options: none', A, '            return ActivityOptions.makeBasic().setPendingIntentBackgroundActivityStartMode(\n'
     '                    ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle();\n        }\n        ActivityOptions activityOptions',
     '            return null;\n        }\n        ActivityOptions activityOptions'),
    ('system-defined mode kept', A, '                == ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED) {', '                == -1) {'),
    ('explicit mode overridden', A, '        return startActivityOptions;\n    }',
     '        return activityOptions.setPendingIntentBackgroundActivityStartMode(\n'
     '                ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle();\n    }'),
    ('start without the package check', A, '        assertPackageMatchesCallingUid(callerPackage);\n', ''),
    ('package check before the launcher checks', A,
     '        Intent launchIntent = getMainActivityLaunchIntent(component, user);\n        if (launchIntent == null) {\n'
     '            throw new SecurityException("Attempt to launch activity without "\n'
     '                    + " category Intent.CATEGORY_LAUNCHER " + component);\n        }\n        launchIntent.setSourceBounds',
     '        assertPackageMatchesCallingUid(callingPackage);\n'
     '        Intent launchIntent = getMainActivityLaunchIntent(component, user);\n        if (launchIntent == null) {\n'
     '            throw new SecurityException("Attempt to launch activity without "\n'
     '                    + " category Intent.CATEGORY_LAUNCHER " + component);\n        }\n        launchIntent.setSourceBounds'),
    ('package check text names the pid', A, '" does not belong to uid=" + callingUid;', '" does not belong to uid=" + callingPid();'),
    ('a failed start not logged', A, '            AdapterLog.w(TAG, "start of " + intent + " failed: " + res);\n', ''),
    ('details uId of the caller', A, '            uId = ai.uid;', '            uId = callingUid();'),
    ('details without clear-task', A, '        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);',
     '        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);'),
    ('details of another scheme', A, 'Uri.fromParts("package", packageName, null)', 'Uri.fromParts("market", packageName, null)'),
    ('details without the user check', A,
     '        if (!canAccessProfile(user.getIdentifier(), "Cannot show app details")) {\n            return;\n        }\n', ''),
    ('session details referrer', A, '                        .authority(callingPackage).build());', '                        .authority(sessionInfo.appPackageName).build());'),
    ('session details without the user check', A,
     '        if (!canAccessProfile(userId, "Cannot start details activity")) {\n            return;\n        }\n', ''),
    ('session details in a new task', A, '        i.setSourceBounds(sourceBounds);\n', '        i.setSourceBounds(sourceBounds);\n        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);\n'),
    # Launch intents.
    ('launch intents without START_TASKS_FROM_RECENTS', A,
     '        if (!checkPermission(START_TASKS_FROM_RECENTS, callingPid(), callingUid())) {', '        if (false) {'),
    ('launch intent for another user', A, '            throw new ActivityNotFoundException("Activity could not be found");', '            return null;'),
    ('all launch intents for another user', A, '        if (!isUserUnlocked(userId)) {\n            AdapterLog.i(TAG, "Unable to get apps, user "',
     '        if (false) {\n            AdapterLog.i(TAG, "Unable to get apps, user "'),
    # Users, private space, callbacks.
    ('no profiles', A, '        result.add(UserHandle.of(callingUserId()));\n', ''),
    ('profile of user 0', A, '        result.add(UserHandle.of(callingUserId()));', '        result.add(UserHandle.of(0));'),
    ('hidden profiles without ACCESS_HIDDEN_PROFILES_FULL', A,
     '        if (checkPermission(ACCESS_HIDDEN_PROFILES_FULL, callingPid, callingUid)) {\n            return true;\n        }\n', ''),
    ('private-space query not system-only', A, '                PackageManager.MATCH_SYSTEM_ONLY, callingUserId()).getList();', '                0, callingUserId()).getList();'),
    ('installer callback without the null check', A, '        Objects.requireNonNull(callback);\n', ''),
    ('listener cookie pid and uid swapped', A, '                    callingPid(), callingUid()));\n            count', '                    callingUid(), callingPid()));\n            count'),
    ('listener not removed', A, '        synchronized (mListeners) {\n            mListeners.unregister(listener);\n        }', '        synchronized (mListeners) {\n        }'),
    ('verify under the listener lock', A,
     '        verifyCallingPackage(callingPackage);\n        int count;\n        synchronized (mListeners) {\n',
     '        int count;\n        synchronized (mListeners) {\n            verifyCallingPackage(callingPackage);\n'),
    ('dump callback without READ_FRAME_BUFFER', A, '        if (checkPermission(READ_FRAME_BUFFER, callingPid(), callingUid())) {\n            String name',
     '        if (true) {\n            String name'),
    ('dump unregister without READ_FRAME_BUFFER', A, '        if (checkPermission(READ_FRAME_BUFFER, callingPid(), callingUid())) {\n            mDumpCallbacks.unregister(cb);',
     '        if (true) {\n            mDumpCallbacks.unregister(cb);'),
    ('dump cookie without the name', A, '            mDumpCallbacks.register(cb, name);', '            mDumpCallbacks.register(cb, null);'),
    ('user info without [PARTIAL]', A, '        AdapterLog.partial(TAG, "getLauncherUserInfo: no user type or serial number for user "\n'
     '                + user.getIdentifier() + " -> null");\n', ''),
    ('market intent without the user check', A,
     '        if (!canAccessProfile(user.getIdentifier(), "Can\'t access AppMarketActivity for another user")) {\n            return null;\n        }\n', ''),
    # Start permission (ActivityTaskSupervisor.checkStartAnyActivityPermission).
    ('start without the permission check', A, '        if (aInfo != null) {\n            checkStartAnyActivityPermission(intent, aInfo, caller);\n        }\n', ''),
    ('START_ANY_ACTIVITY ignored', A, '        if (checkPermission(START_ANY_ACTIVITY, callingPid, callingUid)) {\n            return;\n        }\n', ''),
    ('the same app not exempt', A, '        if (owningUid >= 0 && UserHandle.isSameApp(uid, owningUid)) {\n            return true;\n        }\n', ''),
    ('the permission ignored', A, '        if (permission == null) {\n            return true;\n        }\n        return checkPermission(permission, pid, uid, componentPackage);',
     '        if (permission != null || permission == null) {\n            return true;\n        }\n        return checkPermission(permission, pid, uid, componentPackage);'),
    ('a non-exported target allowed', A, '        if (!exported) {\n            return false;\n        }\n', ''),
    ('denial without the caller process', A, '+ " from " + callerApp(caller) + " (pid=" + callingPid\n                    + ", uid=" + callingUid + ")"\n                    + " requires "',
     '+ " from " + null + " (pid=" + callingPid\n                    + ", uid=" + callingUid + ")"\n                    + " requires "'),
    ('an implicit target never checked', A, '            aInfo = resolved.size() == 1 ? resolved.get(0).activityInfo : null;', '            aInfo = null;'),
    # PR #236 r1 item 1: a target whose manifest cannot be read.
    ('an OH ability refused', A, '        if (Boolean.FALSE.equals(pm().isAndroidBundle(targetPackage))) {\n            return null;\n        }\n', ''),
    ('an unreadable Android target started', A,
     '+ " cannot be checked: the manifest of " + targetPackage + " is not readable";\n        AdapterLog.w(TAG, msg);',
     '+ " cannot be checked: the manifest of " + targetPackage + " is not readable";\n        if (true) return null;\n        AdapterLog.w(TAG, msg);'),
    ('an unknown target taken as OH-native', A, '        if (Boolean.FALSE.equals(pm().isAndroidBundle(targetPackage))) {',
     '        if (!Boolean.TRUE.equals(pm().isAndroidBundle(targetPackage))) {'),
    ('explicit target package from its ActivityInfo', A, '            targetPackage = intent.getComponent().getPackageName();',
     '            targetPackage = aInfo == null ? null : aInfo.packageName;'),
    ('a readable target refused', A, '        if (targetPackage == null || AndroidPackageResolver.canResolve(targetPackage)) {',
     '        if (targetPackage == null) {'),
    # The app's own package without BMS.
    ('own package asks BMS', A, '        if (uid == Process.myUid() && packageName.equals(ActivityThread.currentPackageName())) {\n            return true;\n        }\n', ''),
    # Deterministic candidates for a query across packages.
    ('cross-package query from the parsed packages', A, '        if (intent.getPackage() != null) {\n            return new ParceledListSlice<>(queryIntentLauncherActivities(intent, user));',
     '        if (true) {\n            return new ParceledListSlice<>(queryIntentLauncherActivities(intent, user));'),
    ('own package not a candidate', A, '        if (own != null) {\n            packages.add(own);\n        }\n', ''),
    ('BMS candidates ignored', A, 'List<String> listed = pm().queryActivityPackagesFromBms(ohAction, DIRECT_BOOT, user.getIdentifier());',
     'List<String> listed = new ArrayList<>();'),
    ('no catalogue answered silently', A, '            AdapterLog.w(TAG, "[PARTIAL] " + ohAction + ": no BMS catalogue', '            AdapterLog.i(TAG, "[PARTIAL] " + ohAction + ": no BMS catalogue'),
    # B: every entry with its ApplicationInfo.
    ('an OH-native entry without its ApplicationInfo', A, '        if (activityInfo.applicationInfo == null) {\n            activityInfo.applicationInfo = app;\n        }\n', ''),
    ('ApplicationInfo with other flags', A, '            final ActivityInfo activityInfo = withApplicationInfo(ri.activityInfo, DIRECT_BOOT, user.getIdentifier());',
     '            final ActivityInfo activityInfo = withApplicationInfo(ri.activityInfo, 0, user.getIdentifier());'),
    # D: the real target of an implicit start.
    ('the OH Settings target ignored', A, '            if (IntentWantConverter.intentToWant(intent).bundleName != null) {\n                return null;\n            }\n', ''),
    ('implicit start without MATCH_DEFAULT_ONLY', A, '            Intent defaultOnly = new Intent(intent).addCategory(Intent.CATEGORY_DEFAULT);',
     '            Intent defaultOnly = new Intent(intent);'),
    # E: app-defined permissions.
    ('app-defined normal not granted', A, '        if (base == PermissionInfo.PROTECTION_NORMAL) {\n            return true;\n        }\n        if (base == PermissionInfo.PROTECTION_SIGNATURE) {',
     '        if (base == PermissionInfo.PROTECTION_SIGNATURE) {'),
    ('app-defined signature without the signers', A, '            return signedAlike(definer, own, userId);', '            return true;'),
    ('a signing lineage accepted', A, '        if (d.signingInfo.hasPastSigningCertificates() || o.signingInfo.hasPastSigningCertificates()) {', '        if (false) {'),
    ('signers not compared', A, '        return pm().checkSignatures(definer, own, userId) == PackageManager.SIGNATURE_MATCH;', '        return true;'),
    ('app-defined dangerous granted', A, '        if (base == PermissionInfo.PROTECTION_DANGEROUS) {\n            AdapterLog.partial(',
     '        if (base == PermissionInfo.PROTECTION_DANGEROUS) {\n            if (true) return true;\n            AdapterLog.partial('),
    ('an undefined permission granted', A, '        if (definition == null) {\n            return false;\n        }\n        final int base',
     '        if (definition == null) {\n            return true;\n        }\n        final int base'),
    ('the definer not consulted', A, '        PackageInfo pi = pm().getPackageInfo(definer, PackageManager.GET_PERMISSIONS, userId);',
     '        PackageInfo pi = null;'),
    # PR #236 r1 item 2: the requesting app's own declaration never stands in for the protected package's.
    ('the caller\'s manifest stands in for the definer', A, '        if (definition == null) {\n            return false;\n        }\n        final int base',
     '        if (definition == null) {\n'
     '            PackageInfo mine = pm().getPackageInfo(own, PackageManager.GET_PERMISSIONS, userId);\n'
     '            if (mine != null && mine.permissions != null) {\n'
     '                for (PermissionInfo p : mine.permissions) {\n'
     '                    if (permission.equals(p.name)) {\n'
     '                        definition = p;\n'
     '                        definer = own;\n'
     '                    }\n'
     '                }\n'
     '            }\n'
     '        }\n'
     '        if (definition == null) {\n            return false;\n        }\n        final int base'),
    # F: the production bridge (PackageManagerAdapter.queryActivityPackagesFromBms), compiled as it is.
    ('bridge drops every bundle', P, '                out.add(bundleName);\n', ''),
    ('bridge reverses BMS order', P, '                out.add(bundleName);\n', '                out.add(0, bundleName);\n'),
    # PR #236 r2: samgr before the native query (whose cache is read before it connects).
    ('bridge ignores samgr', P, '        if (!hasSa(401)) {\n            logBridged("queryActivityPackagesFromBms", ohAction + " -> no answer (BMS not registered)");\n            return null;\n        }\n', ''),
    ('samgr asked after the cached native read', P,
     '        if (!hasSa(401)) {\n            logBridged("queryActivityPackagesFromBms", ohAction + " -> no answer (BMS not registered)");\n            return null;\n        }\n'
     '        String json;\n        try {\n            org.json.JSONObject want = new org.json.JSONObject();\n            want.put("action", ohAction);\n'
     '            json = nativeQueryAbilityInfos(want.toString(), (int) flags);\n        } catch (org.json.JSONException e) {\n'
     '            AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): " + e);\n            return null;\n        }\n'
     '        if (json == null || json.isEmpty()) {',
     '        String json;\n        try {\n            org.json.JSONObject want = new org.json.JSONObject();\n            want.put("action", ohAction);\n'
     '            json = nativeQueryAbilityInfos(want.toString(), (int) flags);\n        } catch (org.json.JSONException e) {\n'
     '            AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): " + e);\n            return null;\n        }\n'
     '        if (json == null || json.isEmpty() || !hasSa(401)) {'),
    ('bridge reads no answer as an empty catalogue', P, '        if (json == null || json.isEmpty()) {\n            logBridged("queryActivityPackagesFromBms"',
     '        if (json != null && json.isEmpty()) json = "[]";\n        if (json == null) {\n            logBridged("queryActivityPackagesFromBms"'),
    # The production bridge's BMS bundle type (PackageManagerAdapter.isAndroidBundle).
    ('bundle type inverted', P, '            return app.getInt("bundleType") == 10;', '            return app.getInt("bundleType") != 10;'),
    ('a record without bundleType taken as OH-native', P, '            if (app == null || !app.has("bundleType")) {\n                return null;',
     '            if (app == null || !app.has("bundleType")) {\n                return false;'),
    ('no record taken as OH-native', P, '        String json = ohApplicationInfoJson(packageName, route);\n        if (json == null || json.isEmpty()) {\n            return null;',
     '        String json = ohApplicationInfoJson(packageName, route);\n        if (json == null || json.isEmpty()) {\n            return false;'),
    ('bridge keeps a prefix past a non-object', P, '                if (!(ability instanceof org.json.JSONObject)) {\n                    AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): entry " + i + " is not an ability");\n                    return null;',
     '                if (!(ability instanceof org.json.JSONObject)) {\n                    AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): entry " + i + " is not an ability");\n                    break;'),
    ('bridge skips an entry without a bundle', P, '                    AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): entry " + i + " names no bundle");\n                    return null;',
     '                    AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): entry " + i + " names no bundle");\n                    continue;'),
    ('bridge answers a parse error as empty', P, '            AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): unreadable BMS answer: " + e);\n            return null;',
     '            AdapterLog.w(TAG, "queryActivityPackagesFromBms(" + ohAction + "): unreadable BMS answer: " + e);\n            return out;'),
    ('synthetic step over no candidates', A, '        for (String candidate : candidatePackages(OH_ACTION_HOME, user)) {', '        for (String candidate : new ArrayList<String>()) {'),
    ('config candidates of the home action', A, 'OH_ACTION_CREATE_SHORTCUT, user);', 'OH_ACTION_HOME, user);'),
]

# Injected faults with a known verdict: the runner must score JVM errors (thrown, or swallowed by getAdapterBinder) and
# a missing launcher as ERROR, never as a kill; a worker's failure and a behaviour change as KILLED; no change as
# SURVIVED.
RUNNER_SELFTEST = [
    ('NoClassDefFoundError thrown by a call', A, '        final List<UserHandle> result = new ArrayList<>(1);\n',
     '        if (callingUid() > 0) throw new NoClassDefFoundError("injected");\n        final List<UserHandle> result = new ArrayList<>(1);\n',
     None, 'ERROR'),
    ('ExceptionInInitializerError swallowed while routing', A, '    private LauncherAppsAdapter() {\n',
     '    private LauncherAppsAdapter() {\n        if (true) throw new ExceptionInInitializerError("injected");\n', None, 'ERROR'),
    ('VerifyError thrown by a query', A, '        for (String packageName : listed) {\n',
     '        if (listed.size() > 5) throw new VerifyError("injected");\n        for (String packageName : listed) {\n', None, 'ERROR'),
    ('LinkageError swallowed by getAdapterBinder', A, '    public static LauncherAppsAdapter getInstance() {\n',
     '    public static LauncherAppsAdapter getInstance() {\n        if (Instance.SERVICE != null) throw new LinkageError("injected");\n',
     None, 'ERROR'),
    ('missing Java launcher', A, '        result.add(UserHandle.of(callingUserId()));', '        result.add(UserHandle.of(callingUserId()));',
     Path('/nonexistent/java'), 'ERROR'),
    ('a worker thread fails', A, '    public void removeOnAppsChangedListener(IOnAppsChangedListener listener) {\n',
     '    public void removeOnAppsChangedListener(IOnAppsChangedListener listener) {\n'
     '        if (Thread.currentThread().isDaemon()) throw new IllegalStateException("injected worker failure");\n', None, 'KILLED'),
    ('an uncaught exception on stderr', A, '        final List<UserHandle> result = new ArrayList<>(1);\n',
     '        if (System.getProperty("la.injected") == null) {\n            System.setProperty("la.injected", "1");\n'
     '            Thread.setDefaultUncaughtExceptionHandler(null);\n'
     '            Thread t = new Thread(() -> { throw new IllegalStateException("injected uncaught"); });\n            t.start();\n'
     '            try { t.join(); } catch (InterruptedException e) { }\n        }\n'
     '        final List<UserHandle> result = new ArrayList<>(1);\n', None, 'ERROR'),
    ('a JVM error in a worker, with a failed check', A, '    public void removeOnAppsChangedListener(IOnAppsChangedListener listener) {\n',
     '    public void removeOnAppsChangedListener(IOnAppsChangedListener listener) {\n'
     '        if (Thread.currentThread().isDaemon()) {\n            System.setProperty("la.jvm", "1");\n'
     '            throw new LinkageError("injected worker linkage error");\n        }\n'
     '        if (System.getProperty("la.jvm") != null) throw new IllegalStateException("after the worker");\n', None, 'ERROR'),
    ('two workers: an IllegalStateException, then a LinkageError', A, '    public void removeOnAppsChangedListener(IOnAppsChangedListener listener) {\n',
     '    public void removeOnAppsChangedListener(IOnAppsChangedListener listener) {\n'
     '        if (Thread.currentThread().isDaemon()) {\n            if (System.getProperty("la.first") == null) {\n'
     '                System.setProperty("la.first", "1");\n                throw new IllegalStateException("injected first worker");\n'
     '            }\n            throw new LinkageError("injected second worker");\n        }\n', None, 'ERROR'),
    ('a JVM error as the cause of a failed check', A, '        final List<UserHandle> result = new ArrayList<>(1);\n',
     '        if (callingUid() > 0) throw new IllegalStateException("wrapped", new LinkageError("injected cause"));\n'
     '        final List<UserHandle> result = new ArrayList<>(1);\n', None, 'ERROR'),
    ('a behaviour change', A, '        result.add(UserHandle.of(callingUserId()));', '        result.add(UserHandle.of(0));', None, 'KILLED'),
    ('no change', A, '        result.add(UserHandle.of(callingUserId()));', '        result.add(UserHandle.of(callingUserId()));', None, 'SURVIVED'),
]


def write(root, qualified_name, declaration):
    path = root / (qualified_name.replace('.', '/') + '.java')
    path.parent.mkdir(parents=True, exist_ok=True)
    package, _, _ = qualified_name.rpartition('.')
    path.write_text((f'package {package};\n' if package else '') + 'public ' + declaration)


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              str(Path.home() / 'aosp'), '~/aosp',
              '~/aosp'):
        if p and (Path(p) / AIDL).is_file():
            return Path(p)
    return None


def find_jdk(aosp):
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    javac = shutil.which('javac')
    if javac:
        candidates.append(Path(javac).parent)
    for candidate in candidates:
        try:
            if all(subprocess.run([candidate / tool, '-version'], capture_output=True).returncode == 0
                   for tool in ('javac', 'java')):
                return candidate
        except OSError:
            continue
    return None


def aidl_to_java(text, name, package):
    """The Java interface AOSP's aidl tool generates, reduced to its method set (each throws RemoteException)."""
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    imports = re.findall(r'^import [^;]+;', text, re.M) + ['import android.os.IBinder;', 'import java.util.Map;']
    body = text[text.index('{', text.index('interface ' + name)) + 1:text.rindex('}')]
    body = re.sub(r'@\w+(?:\((?:"[^"]*"|[^()"])*\))?\s*', '', body)
    body = re.sub(r'\boneway\s+', '', body)
    body = re.sub(r'\b(?:in|out|inout)\s+', '', body)
    methods = [' '.join(m.split()) for m in body.split(';') if m.strip()]
    decls = ''.join(f'    {m} throws android.os.RemoteException;\n' for m in methods)
    java = (f'package {package};\n' + '\n'.join(sorted(set(imports))) + f'\npublic interface {name} extends android.os.IInterface {{\n'
            f'    public static abstract class Stub extends android.os.Binder implements {name} {{\n'
            '        public android.os.IBinder asBinder() { return this; }\n'
            # Stub.asInterface: null for null, the local object itself (queryLocalInterface) in process.
            f'        public static {name} asInterface(android.os.IBinder obj) {{\n'
            '            if (obj == null) return null;\n'
            f'            if (obj instanceof {name}) return ({name}) obj;\n'
            '            throw new AssertionError("a remote binder: " + obj);\n        }\n    }\n' + decls + '}\n')
    return java, [re.search(r'(\w+)\s*\(', m).group(1) for m in methods]


ROUTE_PARTS = ['    private static IBinder lookupAdapter(String name) {\n',
               '    private static IBinder getAdapterBinder(String fqcn) {\n']
ROUTE_SLICE_HEAD = '''package adapter.core;

import android.os.IBinder;

/** OHServiceManager's route methods: lookupAdapter and getAdapterBinder below are cut from OHServiceManager.java. */
public final class OHServiceManagerSlice {
    private static final String TAG = "OHServiceManager";

    /** OHServiceManager.getService / checkService answer lookupAdapter(name). */
    public static IBinder lookup(String name) {
        return lookupAdapter(name);
    }

'''


def cut(text, starts, where):
    """Each start line to its closing brace at class indentation (a field initializer to its "};");
    returns (failures, parts)."""
    fails, parts = [], []
    for start in starts:
        n = text.count(start)
        if n != 1:
            fails.append(f'FAIL {where}: {start.strip()[:70]!r} found {n} times')
            continue
        i = text.index(start)
        end = '\n    };\n' if start.rstrip().endswith('=') else '\n    }\n'
        parts.append(text[i:text.index(end, i) + len(end)])
    return fails, parts


def route_slice(route):
    fails, parts = cut(route, ROUTE_PARTS, 'OHServiceManager.java')
    return fails, ROUTE_SLICE_HEAD + '\n'.join(parts) + '}\n'


def java_code(text):
    """Java source with comments removed; string and char literals kept whole (a lexer, not a regex)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            i = text.find('\n', i)
            i = n if i < 0 else i
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 2
            out.append(' ')
        elif c in '"\'':
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == '\\' else 1
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def aosp_slices(aosp):
    """The AOSP sources compiled as cut; returns (failures, {path: source})."""
    fails, out = [], {}
    client = (aosp / CLIENT).read_text()
    for block, what in ((CLIENT_CONSTANTS, 'constants'), (CLIENT_KEY, 'extra key'), (CLIENT_FIELDS, 'fields')):
        if block not in client:
            fails.append(f'FAIL LauncherApps.java: {what} changed')
    f, parts = cut(client, CLIENT_PARTS, 'LauncherApps.java')
    fails += f
    out['android/content/pm/LauncherApps.java'] = (CLIENT_HEAD + CLIENT_CONSTANTS + CLIENT_KEY + '\n' + CLIENT_FIELDS
                                                   + '\n' + '\n'.join(parts) + '}\n')
    lai = (aosp / LAI).read_text()
    if LAI_FIELDS not in lai:
        fails.append('FAIL LauncherActivityInfo.java: fields changed')
    f, parts = cut(lai, LAI_PARTS, 'LauncherActivityInfo.java')
    fails += f
    out['android/content/pm/LauncherActivityInfo.java'] = LAI_HEAD + LAI_FIELDS + '\n' + '\n'.join(parts) + '}\n'
    out['android/content/pm/LauncherActivityInfoInternal.java'] = (aosp / LAII).read_text()
    out['android/content/pm/IncrementalStatesInfo.java'] = (aosp / INCREMENTAL).read_text()
    out['android/net/Uri.java'] = (aosp / URI).read_text()
    out['android/net/UriCodec.java'] = (aosp / URI_CODEC).read_text()
    out['android/os/ServiceManager.java'] = SERVICE_MANAGER
    for f in sorted((aosp / ORG_JSON).glob('*.java')):
        out['org/json/' + f.name] = f.read_text()
    return fails, out


def constant(aosp, path, name):
    m = re.search(r'(?:public|private) static final (?:int|long|String) %s\s*=\s*([^;]+);' % name,
                  (aosp / path).read_text())
    return ' '.join(m.group(1).split()) if m else None


def check_aosp(aosp):
    """Pins, constants, protection levels, release flags and the route; returns (failures, constants)."""
    fails = []
    for path, text in AOSP_PINS:
        if text not in (aosp / path).read_text(errors='replace'):
            fails.append(f'FAIL pin {path}: {text.strip()[:70]!r}')
    constants = {}
    for name, (path, const) in CONSTANTS.items():
        value = constant(aosp, path, const)
        if value is None:
            fails.append(f'FAIL constant {name} in {path}')
            continue
        constants[name] = value
    adapter = ADAPTER.read_text()
    for text, name in ADAPTER_CONSTANTS:
        if name in constants and (text % constants[name]) not in adapter:
            fails.append(f'FAIL the adapter\'s {name} is not AOSP\'s {constants[name]}')
    manifest = (aosp / MANIFEST).read_text()
    for perm, level in PROTECTION.items():
        m = re.search(r'android:name="android\.permission\.%s"[^>]*?android:protectionLevel="([^"]*)"' % perm, manifest, re.S)
        if not m or m.group(1) != level:
            fails.append(f'FAIL protection level of {perm}: {m.group(1) if m else None} (expected {level})')
    for (package, flag), state in FLAGS.items():
        found = []
        for release in RELEASE_CHAIN:
            p = aosp / RELEASE / 'aconfig' / release / package / f'{flag}_flag_values.textproto'
            if p.is_file():
                m = re.search(r'name: "%s"\s*\n\s*state: (\w+)' % flag, p.read_text())
                found.append(m.group(1) if m else 'UNPARSED')
        if (found[:1] if state else found) != ([state] if state else []) or len(set(found)) > 1:
            fails.append(f'FAIL release flag {package}.{flag}: {found} (expected {state or "no value"})')
    for path in dict.fromkeys(path for path, _ in REPO_PINS):
        fails.extend(repo_pin_failures(path, path.read_text(errors='replace')))
    # The full-suite reference loop runs with HOME set to a scratch dir, so a "~" default is also tried under the
    # account's passwd home (where the build hosts keep their OH tree).
    oh_bases = [Path(os.environ['OH_ROOT'])] if os.environ.get('OH_ROOT') else []
    for p in OH_ROOTS:
        oh_bases.append(Path(p).expanduser())
        if p.startswith('~/'):
            oh_bases.append(Path(pwd.getpwuid(os.getuid()).pw_dir) / p[2:])
    oh = next((b for b in oh_bases if (b / OH_PINS[0][0]).is_file()), None)
    if oh is None:
        fails.append(f'FAIL set OH_ROOT to the OH 7.0.0.39 tree containing {OH_PINS[0][0]}')
    else:
        for path, text in OH_PINS:
            if text not in (oh / path).read_text(errors='replace'):
                fails.append(f'FAIL OH pin {path}: {text.strip()[:70]!r}')
    # The live code (comments removed): case "launcherapps" returns the adapter.  The harness also runs the route.
    if len(re.findall(r'case "launcherapps":\s*return getAdapterBinder\("adapter\.launcherapps\.LauncherAppsAdapter"\);',
                      java_code(ROUTE.read_text()))) != 1:
        fails.append('FAIL launcherapps Binder route missing in the code of OHServiceManager.lookupAdapter')
    return fails, constants


SUMMARY = re.compile(r'^passed=(\d+) failed=(\d+)( .*)?$', re.M)


def run(jdk, generated, sources, java=None):
    """Compile and run.  Returns (status, output): 'pass' (rc 0, one summary, failed=0, EXPECTED_CHECKS checks), 'fail'
    (rc 1, one summary, failed>0, reason CHECK or UNEXPECTED: a check failed), 'compile' (javac did not build it),
    'error' (anything else, including the harness's own ERROR summary for a JVM error or another check count)."""
    route_fails, route_src = route_slice(sources[ROUTE])
    if route_fails:
        return 'error', '\n'.join(route_fails)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, declaration in generated['fixtures'].items():
            write(root, name, declaration)
        files = dict(generated['aosp'])
        pm_fails, pm_parts = cut(sources[PM_ADAPTER], PM_PARTS, 'PackageManagerAdapter.java')
        if pm_fails:
            return 'error', '\n'.join(pm_fails)
        files['adapter/packagemanager/PackageManagerAdapter.java'] = (
            'package adapter.packagemanager;\nimport adapter.core.AdapterLog;\nimport java.util.ArrayList;\npublic '
            + PM_FIXTURE.replace('    /*BRIDGE*/\n', '\n'.join(pm_parts)))
        files.update({'android/content/pm/ILauncherApps.java': generated['aidl'],
                      'android/content/pm/IOnAppsChangedListener.java': generated['listener'],
                      'adapter/launcherapps/LauncherAppsAdapter.java': sources[ADAPTER],
                      'adapter/core/OHServiceManagerSlice.java': route_src,
                 # This binary exercises its own service with the unrelated GMS route closed.
                 'adapter/core/GmsM403Flags.java': 'package adapter.core; '
                                                  'final class GmsM403Flags { static boolean content() { return false; } }',
                 'adapter/core/GmsM403Runtime.java': 'package adapter.core; '
                                                     'public final class GmsM403Runtime { public static String preparedPackageName() { return null; } }',
                 'adapter/packagemanager/GmsPackageQueries.java': 'package adapter.packagemanager; '
                                                                  'final class GmsPackageQueries { '
                                                                  'static boolean foreignCoreCandidate(String n, PackageManagerAdapter.PackageReadRoute r) { return false; } '
                                                                  'static PackageManagerAdapter.BmsMinimalPackageRecord admittedForeignRecord(String n, PackageManagerAdapter.PackageReadRoute r) { throw new AssertionError("OFF fixture"); } '
                                                                  'static boolean isBoundOwnPackage(String n) { return false; } }',
                      'adapter/packagemanager/PermissionMapper.java': sources[PERMISSION_MAPPER],
                      'Main.java': HARNESS})
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        out = root / 'classes'
        try:
            compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', str(out)]
                                      + [str(p) for p in root.rglob('*.java')], capture_output=True, text=True)
        except OSError as e:
            return 'compile', str(e)
        if compiled.returncode or not (out / 'Main.class').exists():
            return 'compile', compiled.stdout + compiled.stderr
        try:
            result = subprocess.run([str(java or jdk / 'java'), '-cp', str(out), 'Main'], capture_output=True, text=True,
                                    timeout=300)
        except (OSError, subprocess.TimeoutExpired) as e:
            return 'error', str(e)
        text = result.stdout + result.stderr
        if 'Exception in thread' in text:
            # A thread died with an uncaught exception the harness did not capture: never a pass or a kill.
            return 'error', f'rc={result.returncode} uncaught exception in a thread: ' + text
        summary = SUMMARY.findall(result.stdout)
        if len(summary) == 1:
            count, failed, reason = summary[0]
            reason = reason.strip()
            if result.returncode == 0 and failed == '0' and not reason:
                if EXPECTED_CHECKS is not None and int(count) == EXPECTED_CHECKS:
                    return 'pass', text
                return 'error', f'rc=0 {count} checks, expected {EXPECTED_CHECKS}: ' + text
            if result.returncode == 1 and int(failed) > 0 and reason.startswith(('CHECK ', 'UNEXPECTED ')):
                return 'fail', text
        return 'error', f'rc={result.returncode} ' + text


def main():
    aosp = aosp_root()
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {AIDL}')
        return 1
    fails, constants = check_aosp(aosp)
    aidl, methods = aidl_to_java((aosp / AIDL).read_text(), 'ILauncherApps', 'android.content.pm')
    listener, callbacks = aidl_to_java((aosp / LISTENER_AIDL).read_text(), 'IOnAppsChangedListener', 'android.content.pm')
    slice_fails, aosp_src = aosp_slices(aosp)
    fails += slice_fails
    if len(methods) != len(set(methods)) or len(methods) != 41:
        fails.append(f'FAIL ILauncherApps method set not parsed (expected 41): {methods}')
    if len(callbacks) != 10:
        fails.append(f'FAIL IOnAppsChangedListener method set not parsed: {callbacks}')
    if fails:
        print('\n'.join(fails))
        return 1
    print(f'pins: {len(AOSP_PINS)} AOSP texts, {len(REPO_PINS)} repo texts, {len(OH_PINS)} OH texts, {len(constants)} constants, {len(PROTECTION)} protection levels, '
          f'{len(FLAGS)} release flags, route, ILauncherApps methods: {len(methods)}, IOnAppsChangedListener methods: '
          f'{len(callbacks)}, client parts: {len(CLIENT_PARTS)}, LauncherActivityInfo parts: {len(LAI_PARTS)}, '
          f'route parts: {len(ROUTE_PARTS)}, expected checks: {EXPECTED_CHECKS}')
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    generated = {'fixtures': fixtures(constants), 'aidl': aidl, 'listener': listener, 'aosp': aosp_src}
    sources = {ADAPTER: ADAPTER.read_text(), ROUTE: ROUTE.read_text(), PERMISSION_MAPPER: PERMISSION_MAPPER.read_text(),
               PM_ADAPTER: PM_ADAPTER.read_text()}
    status, output = run(jdk, generated, sources)
    print(output, end='')
    if status != 'pass':
        print(f'FAIL run: {status}')
        return 1
    if ('--selftest-mutations' in sys.argv or '--selftest-repo-pin-mutation' in sys.argv):
        if not enabled_pin_kills_constant_true():
            return 1
    if '--selftest-mutations' in sys.argv:
        java = Path('/nonexistent/java') if '--inject-tool-failure' in sys.argv else None
        counts = {'KILLED': 0, 'NOCOMPILE': 0, 'SURVIVED': 0, 'ERROR': 0}

        def one(mutation):
            name, target, old, new = mutation
            n = sources[target].count(old)
            if n != 1:
                return name, 'ERROR', f'anchor found {n} times'
            mutated = dict(sources)
            mutated[target] = sources[target].replace(old, new)
            status, output = run(jdk, generated, mutated, java)
            verdict = {'fail': 'KILLED', 'compile': 'NOCOMPILE', 'pass': 'SURVIVED'}.get(status, 'ERROR')
            reason = next((l for l in output.splitlines() if l.startswith(('passed=', 'rc=')) or 'error:' in l), '')
            return name, verdict, reason

        with ThreadPoolExecutor(max_workers=4) as pool:
            for name, verdict, reason in pool.map(one, MUTATIONS):
                counts[verdict] += 1
                print(f'MUTATION {verdict} {name}' + (f'  [{reason[:140]}]' if verdict != 'SURVIVED' else ''))
        print('mutations: ' + ', '.join(f'{k}={n}' for k, n in counts.items()) + f' of {len(MUTATIONS)}')

        def injected(case):
            name, target, old, new, launcher, expected = case
            if sources[target].count(old) != 1:
                return name, expected, 'BADPAT', ''
            mutated = dict(sources)
            mutated[target] = sources[target].replace(old, new)
            status, output = run(jdk, generated, mutated, launcher)
            verdict = {'fail': 'KILLED', 'compile': 'NOCOMPILE', 'pass': 'SURVIVED'}.get(status, 'ERROR')
            reason = next((l for l in output.splitlines() if l.startswith(('passed=', 'rc='))), '')
            return name, expected, verdict, reason

        with ThreadPoolExecutor(max_workers=4) as pool:
            selftest = list(pool.map(injected, RUNNER_SELFTEST))
        good = 0
        for name, expected, verdict, reason in selftest:
            good += verdict == expected
            print(f'RUNNER {"OK" if verdict == expected else "WRONG"} {name}: {verdict} (expected {expected})  [{reason[:120]}]')
        print(f'runner self-check: {good}/{len(RUNNER_SELFTEST)} as expected')
        if counts['KILLED'] != len(MUTATIONS) or good != len(RUNNER_SELFTEST):
            return 1
    print('host_launcherapps_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
