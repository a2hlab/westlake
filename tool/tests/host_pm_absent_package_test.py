#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of R-ADP-106: what IPackageManager answers for a package that is not installed (or one OH will not show),
for a user that does not exist, and for another user.

AOSP 17 (ComputerEngine, ResolveIntentHelper): getPackageInfo / getApplicationInfo answer null for a name with no
PackageSetting (and for one shouldFilterApplication hides); getPackageUid INVALID_UID; getInstallSourceInfo null;
queryIntentActivities resolves an explicit component by itself first, else inside the package the intent names, so an
absent package is an empty list.  A user that does not exist is null / -1 / an empty list before anything else;
MATCH_ANY_USER, then another user, need INTERACT_ACROSS_USERS(_FULL) with AOSP's SecurityException text.
ApplicationPackageManager turns null / a negative uid into NameNotFoundException; every client variant (int flags,
*Flags, ...AsUser) funnels into the one IPackageManager call tested here.

Java part, compiled from the sources as they are: the PackageManagerAdapter bodies of getActivityInfo, findAbility,
abilityNamesFor, applicationInfoFor, getPackageInfo, getApplicationInfo, getPackageUid, resolveIntent,
queryIntentActivities, buildWantJson, getInstallSourceInfo, getInstallerPackageName, ohApplicationInfoJson,
noPackageName, thisUser, callerHolds and the GMS shared-user metadata helpers, with their real static fields
(the product user host is renamed PRODUCT_USERS); AndroidPackageResolver's locateApk / resolveBaseApkPath
(the app's own APK is found through its BMS codePath -- nothing preloaded), canResolve, targetPackage,
targetsResolvable, candidatePackages, queryActivities;
IntentWantConverter's ability <-> class naming; the whole real PackageInfoBuilder, PermissionMapper, InstallSourceLogic
and UserQueryPolicy, and AOSP's org.json.  Fixtures: OH BMS as the native client hands it over (another bundle only
with GET_BUNDLE_INFO, the OH peer of QUERY_ALL_PACKAGES; a uid only for the caller's own bundle; an untouched record for
an API-9+ caller; a bundle-scoped implicit Want answers from that bundle only), the APK parse, intentToWant.  The
permission answer is the harness's stub (never ActivityManagerAdapter's grant-on-error, R-ADP-109).  Two user layouts:
AOSP-shaped (users 0 and 10, caller u0a50) and this product's through the real host (one user, the caller's own:
uid 20010050 -> 200; 0 names it too), every API asked with 200 and with 0.  OH ability names round-trip
(query -> getActivityInfo / explicit query); the exact stored name wins, and a filtered (disabled) exact component is
null, never another ability.  Class initialization: the real PackageManagerAdapter.java may hold, in its body and in
every nested or anonymous class body, no initializer block and no field initializer beyond a literal or a
<Logic>(Host) whose constructor only stores the host (the harness rebuilds the class); unicode escapes are translated
and CR / LF / CR LF end a line comment first, as javac does.
Native part, compiled from oh_bundle_mgr_client.cpp as it is: getBundleInfo, getApplicationInfo, queryAbilityInfos
and the real flag maps against a fake IBundleMgr and answer cache (nlohmann/json from the OH tree): no record
(including an untouched one) is "" for every name; a connect failure is not cached; the GetBundleInfo fallback serves
only a bundle BMS has; a bundle-only Want is a bundle-scoped element; Android flags reach QueryAbilityInfos as OH
AbilityInfoFlag (MATCH_DISABLED_COMPONENTS: the ability and the application disable bits).
Mutants: each must make the test FAIL (KILLED); one that does not compile is NOCOMPILE and one the harness cannot run
is ERROR, neither counted as killed; a run passes only with rc 0 and its summary line.
Run: python3 tool/tests/host_pm_absent_package_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PMA = ROOT / 'src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java'
APR = ROOT / 'src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java'
ISL = ROOT / 'src/framework/app-bridge/package-manager/java/InstallSourceLogic.java'
UQP = ROOT / 'src/framework/app-bridge/package-manager/java/UserQueryPolicy.java'
CPP = ROOT / 'src/framework/app-bridge/package-manager/jni/oh_bundle_mgr_client.cpp'
BRIDGE = ROOT / 'src/framework/app-bridge/core/jni/adapter_bridge.cpp'
IWC = ROOT / 'src/framework/app-bridge/activity/java/IntentWantConverter.java'
PKB = ROOT / 'src/framework/app-bridge/package-manager/java/PackageInfoBuilder.java'
PMAP = ROOT / 'src/framework/app-bridge/package-manager/java/PermissionMapper.java'
D2F = ROOT / 'src/framework/app-bridge/core/java/GmsD2Feature.java'
ORG_JSON = 'libcore/json/src/main/java/org/json'   # AOSP's org.json, compiled as it is
# the real converter's explicit OH target for ACTION_SETTINGS, which the harness's converter stand-in reproduces
SOURCE_AUDITS = [
    (IWC, '        if ("android.settings.SETTINGS".equals(a)) {\n'
          '            params.bundleName = OH_SETTINGS_BUNDLE;\n'
          '            params.abilityName = "com.ohos.settings.MainAbility";'),
    (IWC, '    private static final String OH_SETTINGS_BUNDLE = "com.ohos.settings";'),
    (IWC, '        if (component == null && params.bundleName == null) {\n            applyExplicitTarget(intent, params);'),
]

CE = 'frameworks/base/services/core/java/com/android/server/pm/ComputerEngine.java'
APM = 'frameworks/base/core/java/android/app/ApplicationPackageManager.java'
PM = 'frameworks/base/core/java/android/content/pm/PackageManager.java'
RIH = 'frameworks/base/services/core/java/com/android/server/pm/ResolveIntentHelper.java'
PINS = [
    # flag constants
    (PM, '    public static final int MATCH_UNINSTALLED_PACKAGES = 0x00002000;'),
    (PM, '    public static final int MATCH_ANY_USER = 0x00400000;'),
    (PM, '    public static final int MATCH_KNOWN_PACKAGES = MATCH_UNINSTALLED_PACKAGES | MATCH_ANY_USER;'),
    (PM, '    public static final long MATCH_ARCHIVED_PACKAGES = 1L << 32;'),
    (PM, '    public static final int GET_SIGNING_CERTIFICATES = 0x08000000;'),
    (PM, '    public static final int GET_META_DATA               = 0x00000080;'),
    (PM, '    public static final int MATCH_DISABLED_COMPONENTS = 0x00000200;'),
    (PM, '    public static final int GET_SHARED_LIBRARY_FILES    = 0x00000400;'),
    (PM, '    public static final int MATCH_DIRECT_BOOT_UNAWARE = 0x00040000;'),
    (PM, '    public static final int MATCH_SYSTEM_ONLY = 0x00100000;'),
    # UserHandle.getUserId(uid) = uid / PER_USER_RANGE (MU_ENABLED); myUserId() = getUserId(Process.myUid())
    ('frameworks/base/core/java/android/os/UserHandle.java', '    public static final int PER_USER_RANGE = 100000;'),
    ('frameworks/base/core/java/android/os/UserHandle.java', '    public static final boolean MU_ENABLED = true;'),
    ('frameworks/base/core/java/android/os/UserHandle.java',
     '    public static @UserIdInt int myUserId() {\n        return getUserId(Process.myUid());'),
    ('frameworks/base/core/java/android/os/Process.java', '    public static final int myUid() {\n        return Os.getuid();'),
    # getPackageInfoInternal: user exists, MATCH_ANY_USER, cross user; then the body: no package -> null
    (CE, '        if (!mUserManager.exists(userId)) return null;\n'
         '        flags = updateFlagsForPackage(flags, userId);\n'
         '        enforceCrossUserPermission(Binder.getCallingUid(), userId,\n'
         '                false /* requireFullPermission */, false /* checkShell */, "get package info");'),
    (CE, '            return generatePackageInfo(ps, flags, userId);\n'
         '        }\n'
         '        return null;\n'
         '    }\n'
         '\n'
         '    @Override\n'
         '    public String[] getAllAvailablePackageNames() {'),
    # MATCH_UNINSTALLED_PACKAGES / MATCH_KNOWN_PACKAGES still need a PackageSetting
    (CE, '        if (!matchFactoryOnly && (flags & (MATCH_KNOWN_PACKAGES | MATCH_ARCHIVED_PACKAGES)) != 0) {\n'
         '            final PackageStateInternal ps = mSettings.getPackage(packageName);\n'
         '            if (ps == null) return null;'),
    # getApplicationInfoInternal
    (CE, '        if (!mUserManager.exists(userId)) return null;\n'
         '        flags = updateFlagsForApplication(flags, userId);\n'
         '\n'
         '        if (!isRecentsAccessingChildProfiles(Binder.getCallingUid(), userId)) {\n'
         '            enforceCrossUserPermission(Binder.getCallingUid(), userId,\n'
         '                    false /* requireFullPermission */, false /* checkShell */,\n'
         '                    "get application info");'),
    (CE, '        if ("android".equals(packageName) || "system".equals(packageName)) {\n'
         '            return androidApplication();\n'
         '        }'),
    (CE, '            return generateApplicationInfoFromSettings(packageName,\n'
         '                    flags, filterCallingUid, userId);\n'
         '        }\n'
         '        return null;\n'
         '    }'),
    # getPackageUid
    (CE, '        if (!mUserManager.exists(userId)) return -1;\n'
         '        final int callingUid = Binder.getCallingUid();\n'
         '        flags = updateFlagsForPackage(flags, userId);\n'
         '        enforceCrossUserPermission(callingUid, userId, false /*requireFullPermission*/,\n'
         '                false /*checkShell*/, "getPackageUid");'),
    (CE, '                return UserHandle.getUid(userId, forPcc ? ps.getPccId() : ps.getAppId());\n'
         '            }\n'
         '        }\n'
         '\n'
         '        return INVALID_UID;\n'
         '    }'),
    # updateFlagsForPackage: MATCH_ANY_USER, permission required even for the same user
    (CE, '        if ((flags & PackageManager.MATCH_ANY_USER) != 0) {\n'
         '            // require the permission to be held; the calling uid and given user id referring\n'
         '            // to the same user is not sufficient\n'
         '            enforceCrossUserPermission(Binder.getCallingUid(), userId, false, false,\n'
         '                    !isRecentsAccessingChildProfiles(Binder.getCallingUid(), userId),\n'
         '                    "MATCH_ANY_USER flag requires INTERACT_ACROSS_USERS permission");'),
    # enforceCrossUserPermission / hasCrossUserPermission / message
    (CE, '        if (userId < 0) {\n'
         '            throw new IllegalArgumentException("Invalid userId " + userId);\n'
         '        }'),
    (CE, '        if (!requirePermissionWhenSameUser && userId == callingUserId) {\n'
         '            return true;\n'
         '        }\n'
         '        if (PackageManagerServiceUtils.isSystemOrRoot(callingUid)) {\n'
         '            return true;\n'
         '        }'),
    (CE, '        builder.append("UID ");\n'
         '        builder.append(callingUid);\n'
         '        builder.append(" requires ");\n'
         '        builder.append(android.Manifest.permission.INTERACT_ACROSS_USERS_FULL);\n'
         '        if (!requireFullPermission) {\n'
         '            builder.append(" or ");\n'
         '            builder.append(android.Manifest.permission.INTERACT_ACROSS_USERS);\n'
         '        }\n'
         '        builder.append(" to access user ");\n'
         '        builder.append(userId);\n'
         '        builder.append(".");'),
    ('frameworks/base/services/core/java/com/android/server/pm/PackageManagerServiceUtils.java',
     '    public static boolean isSystemOrRoot(int uid) {\n'
     '        return uid == Process.SYSTEM_UID || uid == Process.ROOT_UID;'),
    # getInstallSource / getInstallSourceInfo
    (CE, '        if (ps == null || shouldFilterApplicationIncludingUninstalledNotArchived(ps, callingUid,\n'
         '                userId)) {\n'
         '            return null;\n'
         '        }\n'
         '\n'
         '        return ps.getInstallSource();'),
    (CE, '        final InstallSource installSource = getInstallSource(packageName, callingUid, userId);\n'
         '        if (installSource == null) {\n'
         '            return null;\n'
         '        }'),
    (CE, '        if (installSource == null) {\n'
         '            throw new IllegalArgumentException("Unknown package: " + packageName);\n'
         '        }'),
    # queryIntentActivitiesInternal: user, cross user, then the component branch before the package
    (CE, '        if (!mUserManager.exists(userId)) return Collections.emptyList();\n'
         '\n'
         '        // Allow to match activities of quarantined packages.\n'
         '        flags |= PackageManager.MATCH_QUARANTINED_COMPONENTS;\n'
         '\n'
         '        final String instantAppPkgName = getInstantAppPackageName(filterCallingUid);\n'
         '        enforceCrossUserPermission(Binder.getCallingUid(), userId,\n'
         '                false /* requireFullPermission */, false /* checkShell */,\n'
         '                "query intent activities");'),
    (CE, '        List<ResolveInfo> list = Collections.emptyList();\n'
         '        boolean skipPostResolution = false;\n'
         '        if (comp != null) {\n'
         '            final ActivityInfo ai = getActivityInfo(comp, flags, userId);'),
    (CE, '            final PackageStateInternal setting =\n'
         '                    getPackageStateInternal(pkgName, Process.SYSTEM_UID);\n'
         '\n'
         '            if (setting != null && setting.getAndroidPackage() != null && (resolveForStart\n'
         '                    || !shouldFilterApplication(setting, filterCallingUid, userId))) {'),
    (RIH, '            if (!mUserManager.exists(userId)) return null;\n'
          '            final int callingUid = Binder.getCallingUid();'),
    (RIH, '            computer.enforceCrossUserPermission(callingUid, userId, false /*requireFullPermission*/,\n'
          '                    false /*checkShell*/, "resolve intent");'),
    # MATCH_DISABLED_COMPONENTS admits disabled components and disabled applications
    ('frameworks/base/services/core/java/com/android/server/pm/pkg/PackageUserStateUtils.java',
     '            long flags) {\n'
     '        if ((flags & MATCH_DISABLED_COMPONENTS) != 0) {\n'
     '            return true;\n'
     '        }'),
    # generateActivityInfo: the ApplicationInfo with the same flags, no activity without it
    ('frameworks/base/services/core/java/com/android/server/pm/parsing/PackageInfoUtils.java',
     '        if (applicationInfo == null) {\n'
     '            applicationInfo = generateApplicationInfo(pkg, flags, state, userId, pkgSetting);\n'
     '        }\n'
     '\n'
     '        if (applicationInfo == null) {\n'
     '            return null;\n'
     '        }'),
    # getActivityInfoInternalBody: the component by its exact registered identity
    (CE, '        ParsedActivity a = mComponentResolver.getActivity(component);'),
    # getActivityInfoInternal: user, then the cross-user check ("get activity info")
    (CE, '        if (!mUserManager.exists(userId)) return null;\n'
         '        flags = updateFlagsForComponent(flags, userId);\n'
         '\n'
         '        if (!isRecentsAccessingChildProfiles(Binder.getCallingUid(), userId)) {\n'
         '            enforceCrossUserPermission(Binder.getCallingUid(), userId,\n'
         '                    false /* requireFullPermission */, false /* checkShell */,\n'
         '                    "get activity info");'),
    # the visibility rule the OH GET_BUNDLE_INFO permission stands in for
    ('frameworks/base/services/core/java/com/android/server/pm/AppsFilterUtils.java',
     '        return pkg.getRequestedPermissions().contains(\n'
     '                Manifest.permission.QUERY_ALL_PACKAGES);'),
    # the client side
    (APM, '        if (pi == null) {\n'
          '            throw new NameNotFoundException(packageName);\n'
          '        }\n'
          '        return pi;'),
    (APM, '        if (ai == null) {\n'
          '            throw new NameNotFoundException(packageName);\n'
          '        }\n'
          '        return maybeAdjustApplicationInfo(ai);'),
    (APM, '            int uid = mPM.getPackageUid(packageName,\n'
          '                    updateFlagsForPackage(flags.getValue(), userId), userId);\n'
          '            if (uid >= 0) {\n'
          '                return uid;\n'
          '            }'),
    (APM, '        if (installSourceInfo == null) {\n'
          '            throw new NameNotFoundException(packageName);\n'
          '        }\n'
          '        return installSourceInfo;'),
    (APM, '                if (parceledList == null) {\n'
          '                    return Collections.emptyList();\n'
          '                }\n'
          '                return parceledList.getList();'),
]

OH_BMS = 'foundation/bundlemanager/bundle_framework/services/bundlemgr/src/'
GSF_SELF = ROOT / ('src/ohos_patches/' + OH_BMS + 'bundle_mgr_host_impl.gms-m403-gsf-self.cpp.patch')
SELF_PERMISSION = ROOT / ('src/ohos_patches/' + OH_BMS + 'bundle_permission_mgr.gms-m403-self.cpp.patch')
OH_PINS = [
    (OH_BMS + 'bundle_mgr_host_impl.cpp',
     '    bool permissionVerify = [bundleName]() {\n'
     '        if (BundlePermissionMgr::VerifyCallingPermissionForAll(Constants::PERMISSION_GET_BUNDLE_INFO_PRIVILEGED)) {\n'
     '            return true;\n'
     '        }\n'
     '        if (BundlePermissionMgr::VerifyCallingPermissionForAll(Constants::PERMISSION_GET_BUNDLE_INFO) &&\n'
     '            BundlePermissionMgr::IsSystemApp()) {\n'
     '            return true;\n'
     '        }\n'
     '        if (BundlePermissionMgr::IsBundleSelfCalling(bundleName)) {\n'
     '            return true;\n'
     '        }'),
    (OH_BMS + 'bundle_permission_mgr.cpp',
     '    if (dataMgr->GetNameForUid(callingUid, callingBundleName) != ERR_OK) {\n'
     '        return false;\n'
     '    }\n'
     '    LOG_D(BMS_TAG_DEFAULT, "bundleName :%{public}s, callingBundleName : %{public}s",\n'
     '        bundleName.c_str(), callingBundleName.c_str());\n'
     '    if (bundleName != callingBundleName) {'),
    # GetBundleInfo / GetApplicationInfo answer true with the record untouched for an API-9+ non-system caller
    (OH_BMS + 'bundle_mgr_host_impl.cpp',
     '    // API9 need to be system app\n'
     '    int64_t intervalTime = ONE_DAY;\n'
     '    if (!BundlePermissionMgr::IsSystemApp() &&\n'
     '        !BundlePermissionMgr::VerifyCallingBundleSdkVersion(ServiceConstants::API_VERSION_NINE)) {\n'
     '        LOG_D(BMS_TAG_QUERY, "non-system app calling system api");\n'
     '        return true;\n'
     '    }'),
    (OH_BMS + 'bundle_mgr_host_impl.cpp',
     '        appName.c_str(), flags, userId);\n'
     '    if (!BundlePermissionMgr::IsSystemApp() &&\n'
     '        !BundlePermissionMgr::VerifyCallingBundleSdkVersion(ServiceConstants::API_VERSION_NINE)) {\n'
     '        LOG_D(BMS_TAG_QUERY, "non-system app calling system api");\n'
     '        return true;\n'
     '    }'),
    (OH_BMS + 'bundle_permission_mgr.cpp',
     '    if ((appApiVersion % BASE_API_VERSION) < beginApiVersion) {\n'
     '        LOG_I(BMS_TAG_DEFAULT, "previous app calling, verify success");\n'
     '        return true;\n'
     '    }\n'
     '    return false;'),
    # an element with a bundle name and no ability name scopes an implicit query to that bundle
    (OH_BMS + 'bundle_data_mgr.cpp',
     '    // explicit query\n'
     '    if (!bundleName.empty() && !abilityName.empty()) {'),
    (OH_BMS + 'bundle_data_mgr.cpp',
     '    std::string bundleName = want.GetElement().GetBundleName();\n'
     '    if (!bundleName.empty()) {\n'
     '        // query in current bundleName\n'
     '        if (!ImplicitQueryCurAbilityInfos(want, flags, requestUserId, abilityInfos, appIndex)) {'),
    # AbilityInfoFlag: Android GET_META_DATA (0x80) is OH SYSTEMAPP_ONLY, which drops every non-system bundle
    ('foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/ability_info.h',
     '    GET_ABILITY_INFO_DEFAULT = 0x00000000,\n'
     '    GET_ABILITY_INFO_WITH_PERMISSION = 0x00000002,\n'
     '    GET_ABILITY_INFO_WITH_APPLICATION = 0x00000004,\n'
     '    GET_ABILITY_INFO_WITH_METADATA = 0x00000020,\n'
     '    GET_ABILITY_INFO_SYSTEMAPP_ONLY = 0x00000080,\n'
     '    GET_ABILITY_INFO_WITH_DISABLE = 0x00000100,\n'
     '    GET_ABILITY_INFO_WITH_SKILL_URI = 0x00000200,\n'
     '    GET_ABILITY_INFO_WITH_SKILL = 0x00000400,'),
    ('foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/ability_info.h',
     '    GET_ABILITY_INFO_WITH_FUSION = 0x00040000,\n};'),
    (OH_BMS + 'bundle_data_mgr.cpp',
     '    if (CheckAbilityInfoFlagExist(flags, GET_ABILITY_INFO_SYSTEMAPP_ONLY) && !info.IsSystemApp()) {\n'
     '        return;\n'
     '    }'),
    # an implicit Want needs an action, entity, uri or type, else "param invalid" (a bundle-only Want is rejected)
    (OH_BMS + 'bundle_data_mgr.cpp',
     '    if (want.GetAction().empty() && want.GetEntities().empty()\n'
     '        && want.GetUriString().empty() && want.GetType().empty() && want.GetStringParam(LINK_FEATURE).empty()) {\n'
     '        LOG_W(BMS_TAG_QUERY, "param invalid");\n'
     '        return false;'),
    # a keep-data uninstall leaves an UninstallBundleInfo that only a privileged system app can read
    (OH_BMS + 'base_bundle_installer.cpp',
     'void BaseBundleInstaller::SaveUninstallBundleInfo(const std::string bundleName, bool isKeepData,'),
    (OH_BMS + 'bundle_mgr_host_impl.cpp',
     '    APP_LOGD("begin to GetUninstalledBundleInfo");\n'
     '    if (!BundlePermissionMgr::IsSystemApp()) {\n'
     '        APP_LOGE("non-system app calling system api");\n'
     '        return ERR_BUNDLE_MANAGER_SYSTEM_API_DENIED;\n'
     '    }\n'
     '    if (!BundlePermissionMgr::VerifyCallingPermissionForAll(Constants::PERMISSION_GET_BUNDLE_INFO_PRIVILEGED)) {'),
    # the stored ability name is what an explicit query matches
    (OH_BMS + 'bundle_data_mgr.cpp',
     '    // explicit query\n'
     '    if (!bundleName.empty() && !abilityName.empty()) {\n'
     '        AbilityInfo abilityInfo;\n'
     '        bool ret = ExplicitQueryAbilityInfo(want, flags, requestUserId, abilityInfo);'),
    ('foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_info.h',
     '    GET_BUNDLE_DEFAULT = 0x00000000,'),
    ('foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_info.h',
     '    GET_BUNDLE_WITH_ABILITIES = 0x00000001,'),
    ('foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_info.h',
     '    GET_BUNDLE_WITH_REQUESTED_PERMISSION = 0x00000010,'),
    ('foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_info.h',
     '    GET_BUNDLE_WITH_EXTENSION_INFO = 0x00000020,'),
    ('foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/bundle_info.h',
     '    GET_BUNDLE_WITH_SKILL = 0x00000800,'),
    ('foundation/bundlemanager/bundle_framework/interfaces/inner_api/appexecfwk_base/include/application_info.h',
     '    GET_BASIC_APPLICATION_INFO = 0x00000000,\n'
     '    GET_APPLICATION_INFO_WITH_PERMISSION = 0x00000008,\n'
     '    GET_APPLICATION_INFO_WITH_METADATA = 0x00000040,\n'
     '    GET_APPLICATION_INFO_WITH_DISABLE = 0x00000200,\n'
     '    GET_APPLICATION_INFO_WITH_CERTIFICATE_FINGERPRINT = 0x00000400,'),
    # MATCH_DISABLED_COMPONENTS: OH tests the ability bit and the application bit (ApplicationFlag 0x200)
    (OH_BMS + 'bundle_data_mgr.cpp',
     '    if (!(static_cast<uint32_t>(flags) & GET_ABILITY_INFO_WITH_DISABLE)) {\n'
     '        if (!innerBundleInfo.IsAbilityEnabled((*option), userId, appIndex)) {'),
    (OH_BMS + 'bundle_data_mgr.cpp',
     '    if (appIndex == 0) {\n'
     '        if (!(static_cast<uint32_t>(flags) & GET_APPLICATION_INFO_WITH_DISABLE)\n'
     '            && !innerBundleInfo.GetApplicationEnabled(responseUserId)) {'),
    # GetUidByBundleName: privileged or self only
    (OH_BMS + 'bundle_mgr_host_impl.cpp',
     '    if (!BundlePermissionMgr::VerifyCallingPermissionForAll(Constants::PERMISSION_GET_BUNDLE_INFO_PRIVILEGED) &&\n'
     '        !BundlePermissionMgr::IsBundleSelfCalling(bundleName)) {\n'
     '        APP_LOGE("verify token type failed");\n'
     '        return Constants::INVALID_UID;'),
]

SOURCES = {
    # Feature/catalogue boundary fixtures. Actual policy and native catalogue are exercised separately.
    'adapter/activity/D2OperationPermission.java': 'package adapter.activity; public class D2OperationPermission {public static String authenticatedPackage(){return null;} public static boolean hasOperationScope(){return false;}}',
    'adapter/packagemanager/BmsMinimalPackageRecord.java': 'package adapter.packagemanager;class BmsMinimalPackageRecord {enum Status{PRESENT,ABSENT,DENIED,READ_FAILED,DISABLED}Status status(){throw new AssertionError();}static class Identity {String codePath;int uid;}Identity identity(){throw new AssertionError();}String applicationInfoJson(){throw new AssertionError();}}',
    'adapter/packagemanager/GmsPackageTrust.java': 'package adapter.packagemanager; public class GmsPackageTrust {public static boolean signedCore(String n, int u){return false;} public static boolean signedCore(String n, int u, boolean m403){return false;} public static BmsInstallationIdentity currentIdentity(String n){throw new AssertionError("Peer identity belongs to dedicated Delta test");} public static BmsInstallationIdentity currentIdentity(String n, boolean m403){return currentIdentity(n);}}',
    'adapter/core/GmsM403Flags.java': 'package adapter.core; public class GmsM403Flags { public static boolean enabled; public static boolean visibility(){return enabled;} public static boolean anyEnabled(){return enabled;} }',
    'adapter/packagemanager/GmsPackageQueries.java': 'package adapter.packagemanager; public class GmsPackageQueries { public static final java.util.Set<String> hidden=new java.util.HashSet<>(); public static boolean isCorePackage(String n){return "com.google.android.gms".equals(n)||"com.google.android.gsf".equals(n)||"com.android.vending".equals(n);} public static java.util.List<String> admittedForeignCorePackagesForUid(int uid, PackageManagerAdapter.PackageReadRoute r){return java.util.Collections.emptyList();} public static java.util.Set<String> batchVisibleLocalCore(java.util.Collection<String> c, PackageManagerAdapter.PackageReadRoute r){return null;} public static java.util.Set<String> batchVisibleLocalCore(java.util.Collection<String> c, PackageManagerAdapter.PackageReadRoute r, boolean rem){return null;} public static java.util.List<String> visibleCoreCatalogueForUser(PackageManagerAdapter.PackageReadRoute r, int u, boolean rem){return java.util.Collections.emptyList();} public static boolean foreignCoreCandidate(String n, PackageManagerAdapter.PackageReadRoute r){return false;} public static BmsMinimalPackageRecord admittedForeignRecord(String n, PackageManagerAdapter.PackageReadRoute r){throw new AssertionError("PR-M4b belongs to host_p27_m4b_fetch_route_test");} public static <T> T foreignCoreRead(java.util.function.Supplier<T> read, T nf){throw new AssertionError("PR-M4b belongs to host_p27_m4b_fetch_route_test");} public static boolean ordinaryProcess(){return true;} public static boolean isBoundOwnPackage(String name){return false;} public static boolean visible(String name){return !hidden.contains(name);} public static boolean visible(String name, PackageManagerAdapter.PackageReadRoute route){return visible(name);} public static int peerUid(String name){throw new AssertionError("Peer UID belongs to dedicated Delta test");} public static int peerUid(String name, long flags, int userId, PackageManagerAdapter.PackageReadRoute route){return peerUid(name);} public static class View {public View(BmsInstallationIdentity peer){throw new AssertionError("Peer view belongs to host_p27_delta_pr3_test");} public View(BmsInstallationIdentity peer, boolean m403){this(peer);} public View(BmsInstallationIdentity peer, boolean m403, boolean d2, int targetUser){this(peer);} public boolean visible(String name){throw new AssertionError("Unexpected peer view");} public void requireSnapshotCurrent(){throw new AssertionError("Unexpected peer view");}} }',
    'adapter/packagemanager/BmsInstallationIdentity.java': 'package adapter.packagemanager; public class BmsInstallationIdentity { public int uid; public BmsInstallationIdentity(int uid){this.uid=uid;} }',

    # annotations of AOSP's org.json (libcore/json), which the harness compiles as it is
    'android/annotation/SystemApi.java': '''package android.annotation; public @interface SystemApi {
        enum Client { PRIVILEGED_APPS, MODULE_LIBRARIES, SYSTEM_SERVER } Client client() default Client.PRIVILEGED_APPS; }''',
    'android/compat/annotation/UnsupportedAppUsage.java': 'package android.compat.annotation; public @interface UnsupportedAppUsage {}',
    'libcore/util/NonNull.java': '''package libcore.util; import java.lang.annotation.*;
        @Target({ElementType.TYPE_USE, ElementType.METHOD, ElementType.PARAMETER, ElementType.FIELD}) public @interface NonNull {}''',
    'libcore/util/Nullable.java': '''package libcore.util; import java.lang.annotation.*;
        @Target({ElementType.TYPE_USE, ElementType.METHOD, ElementType.PARAMETER, ElementType.FIELD}) public @interface Nullable {}''',
    'android/os/Bundle.java': '''package android.os; public class Bundle {
        final java.util.Map<String, Object> m = new java.util.LinkedHashMap<>();
        public void putString(String k, String v) { m.put(k, v); }
        public String getString(String k) { Object v = m.get(k); return v instanceof String ? (String) v : null; }
        public int size() { return m.size(); } public boolean containsKey(String k) { return m.containsKey(k); } }''',
    'android/os/Process.java': '''package android.os; public class Process { public static final int INVALID_UID = -1;
        public static int uid; public static int pid; public static int myUid() { return uid; } public static int myPid() { return pid; } }''',
    'android/os/UserHandle.java': '''package android.os; public class UserHandle {
        public static int getUserId(int uid) { return uid / 100000; }
        public static int myUserId() { return getUserId(Process.myUid()); } }''',
    'android/os/Binder.java': '''package android.os; public class Binder {
        public static int callingUid; public static int callingPid;
        public static int getCallingUid() { return callingUid; } public static int getCallingPid() { return callingPid; } }''',
    'android/os/RemoteException.java': 'package android.os; public class RemoteException extends Exception {}',
    # the permission answer is the harness's own stub, never ActivityManagerAdapter's grant-on-error (R-ADP-109)
    'android/app/Application.java': '''package android.app; public class Application {
        public android.content.pm.ApplicationInfo getApplicationInfo() {return null;}
        public int checkCallingOrSelfPermission(String p) {
            return adapter.packagemanager.PackageManagerAdapter.perms.contains(p) ? 0 : -1; } }''',
    'android/app/ActivityThread.java': '''package android.app; public class ActivityThread {
        public static Application app = new Application(); public static Application currentApplication() { return app; }
        public static ActivityThread currentActivityThread() { return null; }
        public LoadedApk peekPackageInfo(String s, boolean code) { return null; } }''',
    'android/app/LoadedApk.java': 'package android.app; public class LoadedApk {public android.content.pm.ApplicationInfo getApplicationInfo(){return null;}}',
    'android/content/ComponentName.java': '''package android.content; public class ComponentName {
        private final String pkg, cls; public ComponentName(String p, String c) { pkg = p; cls = c; }
        public String getPackageName() { return pkg; } public String getClassName() { return cls; }
        public String flattenToShortString() { return pkg + "/" + cls; } }''',
    'android/content/Intent.java': '''package android.content; public class Intent {
        private String action, pkg; private ComponentName component;
        public Intent(String action) { this.action = action; }
        public Intent setPackage(String p) { pkg = p; return this; }
        public Intent setComponent(ComponentName c) { component = c; return this; }
        public String getAction() { return action; } public String getPackage() { return pkg; }
        public ComponentName getComponent() { return component; }
        public String toString() { return "Intent{" + action + " pkg=" + pkg + " cmp=" + component + "}"; } }''',
    'android/content/IntentFilter.java': '''package android.content; public class IntentFilter {
        public final String action; public IntentFilter(String a) { action = a; } }''',
    'android/content/pm/PackageManager.java': '''package android.content.pm; public class PackageManager {
        public static final int PERMISSION_GRANTED = 0, PERMISSION_DENIED = -1, GET_META_DATA = 0x00000080,
            MATCH_DISABLED_COMPONENTS = 0x00000200, MATCH_SYSTEM_ONLY = 0x00100000, GET_SHARED_LIBRARY_FILES = 0x400; }''',
    'android/content/pm/ApplicationInfo.java': '''package android.content.pm; public class ApplicationInfo {
        public static final int FLAG_SYSTEM = 1, FLAG_DEBUGGABLE = 2, FLAG_INSTALLED = 1 << 23, FLAG_SUPPORTS_SCREEN_DENSITIES = 1 << 13;
        public String packageName, processName, dataDir, deviceProtectedDataDir, credentialProtectedDataDir, sourceDir,
                publicSourceDir, scanSourceDir, scanPublicSourceDir, nativeLibraryDir, primaryCpuAbi;
        public CharSequence nonLocalizedLabel; public android.os.Bundle metaData;
        public int uid, versionCode, targetSdkVersion, minSdkVersion, compileSdkVersion, flags; public long longVersionCode;
        public boolean enabled = true;
        public Object sharedLibraryInfos;
        public String[] sharedLibraryFiles;
        public boolean isSystemApp() {return false;}
        public ApplicationInfo() {}
        public ApplicationInfo(ApplicationInfo source) {
            if (!Boolean.getBoolean("fixture.d2")) throw new AssertionError("disabled D2 copied ApplicationInfo");
            packageName = source.packageName;
            uid = source.uid;
            sourceDir = source.sourceDir;
            dataDir = source.dataDir;
            credentialProtectedDataDir = source.credentialProtectedDataDir;
            deviceProtectedDataDir = source.deviceProtectedDataDir;
        } }''',
    'android/content/pm/ComponentInfo.java': '''package android.content.pm; public class ComponentInfo {
        public String name, packageName, processName; public ApplicationInfo applicationInfo; public android.os.Bundle metaData;
        public boolean exported, enabled = true; }''',
    'android/content/pm/ActivityInfo.java': '''package android.content.pm; public class ActivityInfo extends ComponentInfo {
        public static final int LAUNCH_MULTIPLE = 0, LAUNCH_SINGLE_TASK = 2, SCREEN_ORIENTATION_UNSPECIFIED = -1,
                SCREEN_ORIENTATION_LANDSCAPE = 0, SCREEN_ORIENTATION_PORTRAIT = 1;
        public int launchMode, screenOrientation;
        public ActivityInfo() {} public ActivityInfo(ActivityInfo from) {
            name = from.name; packageName = from.packageName; applicationInfo = from.applicationInfo;
        } }''',
    'android/content/pm/ServiceInfo.java': '''package android.content.pm; public class ServiceInfo extends ComponentInfo {
        public ServiceInfo() { enabled = false; } public ServiceInfo(ServiceInfo from) { applicationInfo = from.applicationInfo; } }''',
    'android/content/pm/ProviderInfo.java': '''package android.content.pm; public class ProviderInfo extends ComponentInfo {
        public String authority;
        public ProviderInfo() { enabled = false; } public ProviderInfo(ProviderInfo from) { applicationInfo = from.applicationInfo; } }''',
    'android/content/pm/PackageInfo.java': '''package android.content.pm; public class PackageInfo {
        public String packageName, versionName, sharedUserId; public int versionCode; public ApplicationInfo applicationInfo;
        public ActivityInfo[] activities, receivers; public ServiceInfo[] services; public ProviderInfo[] providers;
        public String[] requestedPermissions; }''',
    'android/content/pm/ResolveInfo.java': '''package android.content.pm; public class ResolveInfo {
        public ActivityInfo activityInfo; public ServiceInfo serviceInfo; public ProviderInfo providerInfo; public int priority; public int match; public boolean isDefault; }''',
    'android/content/pm/ParceledListSlice.java': '''package android.content.pm; public class ParceledListSlice<T> {
        private final java.util.List<T> list; public ParceledListSlice(java.util.List<T> l) { list = l; }
        public java.util.List<T> getList() { return list; } }''',
    'android/content/pm/InstallSourceInfo.java': '''package android.content.pm; public class InstallSourceInfo {
        public final String initiating, originating, installing, updateOwner; public final int source;
        public InstallSourceInfo(String initiating, Object signing, String originating, String installing,
                String updateOwner, int source) { this.initiating = initiating; this.originating = originating;
            this.installing = installing; this.updateOwner = updateOwner; this.source = source; } }''',
    'android/content/pm/PackageParser.java': '''package android.content.pm; import java.util.*; public class PackageParser {
        public static class Package { public String packageName; public final ArrayList<Activity> activities = new ArrayList<>();
            public Package(String p) { packageName = p; } }
        public static class Activity { public String className; public final ArrayList<android.content.IntentFilter> intents = new ArrayList<>(); }
        public static class Service { public String className; }
        public static class Provider { public String className; } }''',
    'adapter/core/AdapterLog.java': '''package adapter.core; public class AdapterLog {
        public static void d(String t, String m) {} public static void i(String t, String m) {}
        public static void w(String t, String m) {} public static void w(String t, String m, Throwable e) {}
        public static void e(String t, String m) {} public static void e(String t, String m, Throwable e) {}
        public static void bridged(String t, String m) {} public static void stub(String t, String m) {}
        public static void partial(String t, String m) {} public static void noEquiv(String t, String m) {} }''',
    'adapter/webview/PreinstalledApkInfoBuilder.java': '''package adapter.webview; public final class PreinstalledApkInfoBuilder {
        public static String webview; public static String apkPathFor(String p) {
            return "com.android.webview".equals(p) ? webview : null; } }''',
    # OH BMS as the native client hands it to Java (oh_bundle_mgr_client.cpp's JSON), for an app
    # (bundle_mgr_host_impl.cpp): another bundle only with GET_BUNDLE_INFO; a uid only for the caller's own bundle;
    # "true with an untouched record" for an API-9+ caller; a bundle-scoped implicit Want answers from that bundle only.
    'adapter/packagemanager/Bms.java': '''package adapter.packagemanager; import java.util.*; import org.json.*;
        public class Bms {
            public static final String SELF = "com.example.app";
            static final String OTHER_ABILITY_BUNDLE = "com.example.ohother", OTHER_ABILITY = "ViewAbility";
            public static final Map<String, Integer> uid = new HashMap<>();
            public static final Map<String, String> installSource = new HashMap<>(), codePath = new HashMap<>();
            public static final Map<String, String> abilities = new LinkedHashMap<>();     // "bundle/name" -> action
            public static final Map<String, String[][]> metadata = new HashMap<>();       // "bundle/name" -> {name, value, resource}
            public static final Set<String> hidden = new HashSet<>();         // "bundle/name" abilities not exported
            public static final Set<String> disabledAbilities = new HashSet<>();   // "bundle/name" abilities disabled
            public static final Set<String> disabledApps = new HashSet<>();   // the application is disabled
            public static final Set<String> gmsSharedUidMembers = new HashSet<>();
            public static boolean removeMembershipDuringLookup;
            public static final Set<String> appRecordFails = new HashSet<>(); // abilities answer, the application does not
            public static final List<String> wants = new ArrayList<>();
            public static boolean getBundleInfoGranted;   // ohos.permission.GET_BUNDLE_INFO (QUERY_ALL_PACKAGES)
            public static boolean api9Untouched;          // an API-9+ non-system caller: true, record untouched
            public static boolean ignoresScope;           // a BMS that answers outside the Want's bundle
            public static boolean explicitWrong;          // an explicit answer that names another ability first
            static boolean sees(String name) { return name.equals(SELF) || getBundleInfoGranted; }
            static JSONObject o(Object... kv) {
                try {
                    JSONObject j = new JSONObject();
                    for (int i = 0; i < kv.length; i += 2) j.put((String) kv[i], kv[i + 1]);
                    return j;
                } catch (JSONException e) { throw new IllegalStateException(e); }
            }
            static JSONObject ability(String bundle, String name) {
                JSONArray md = new JSONArray();
                for (String[] m : metadata.getOrDefault(bundle + "/" + name, new String[0][])) {
                    md.put(o("name", m[0], "value", m[1], "resource", m[2]));
                }
                return o("name", name, "bundleName", bundle, "visible", !hidden.contains(bundle + "/" + name), "metadata", md);
            }
            static String record(String name) {
                if (api9Untouched) return o("name", "", "uid", 0, "applicationInfo", o()).toString();
                if (!uid.containsKey(name) || !sees(name)) return "";
                JSONArray abs = new JSONArray();
                for (String key : abilities.keySet()) {
                    String[] bn = key.split("/", 2);
                    if (bn[0].equals(name)) abs.put(ability(bn[0], bn[1]));
                }
                JSONObject app = o("name", name, "bundleName", name, "codePath", codePath.getOrDefault(name, ""),
                        "installSource", installSource.getOrDefault(name, ""), "uid", uid.get(name),
                        "bundleType", name.equals(SELF) ? 10 : 0,
                        "gmsSharedUid", gmsSharedUidMembers.contains(name));
                return o("name", name, "versionCode", 1, "versionName", "1", "uid", uid.get(name), "applicationInfo", app,
                        "abilityInfos", abs).toString();
            }
            /** GetApplicationInfo with the caller's flags: a disabled application only with MATCH_DISABLED_COMPONENTS. */
            static String appRecord(String name, int flags) {
                if (appRecordFails.contains(name)) return "";
                if (disabledApps.contains(name) && (flags & 0x200) == 0) return "";
                return record(name);
            }
            // R2 BMS routes group membership by same OH account, independently of
            // application-record permissions and enabled state.
            static String callerPackage = SELF;
            static String membershipReply;
            static String membersForUid(int value) {
                if (membershipReply != null) return membershipReply;
                JSONArray names = new JSONArray();
                if (value >= 0 && value / 200000 == android.os.Process.myUid() / 200000) {
                    for (String name : new TreeSet<>(gmsSharedUidMembers)) {
                        if (uid.getOrDefault(name, -1) == value) names.put(name);
                    }
                }
                if (removeMembershipDuringLookup) gmsSharedUidMembers.clear();
                return names.length() == 0 ? "" : names.toString();
            }
            static int uidOf(String name) {
                if ("@android:com.google.uid.shared".equals(name)) {
                    for (String member : gmsSharedUidMembers) {
                        int value = uid.getOrDefault(member, -1);
                        if (value >= 0 && value / 200000 == android.os.Process.myUid() / 200000) return value;
                    }
                    return -1;
                }
                return name.equals(SELF) && uid.containsKey(name) ? uid.get(name) : -1;
            }
            static String query(String wantJson) { return query(wantJson, 0); }
            static String query(String wantJson, int flags) {
                String bundle, cls, action;
                try {
                    JSONObject w = new JSONObject(wantJson);
                    bundle = w.has("bundleName") ? w.getString("bundleName") : null;
                    cls = w.has("abilityName") ? w.getString("abilityName") : null;
                    action = w.has("action") ? w.getString("action") : null;
                } catch (JSONException e) { throw new AssertionError("want " + wantJson); }
                wants.add("bundle=" + bundle + ";ability=" + cls + ";action=" + action);
                // BMS refuses (false): the native client's no answer, "".
                if (!getBundleInfoGranted && !SELF.equals(bundle)) return "";
                JSONArray out = new JSONArray();
                boolean explicit = bundle != null && cls != null;
                if (explicitWrong && explicit) out.put(ability(OTHER_ABILITY_BUNDLE, OTHER_ABILITY));
                for (Map.Entry<String, String> a : abilities.entrySet()) {
                    String[] bn = a.getKey().split("/", 2);
                    boolean hit = explicit ? bn[0].equals(bundle) && bn[1].equals(cls)
                            : action != null && action.equals(a.getValue()) && (bundle == null || ignoresScope || bn[0].equals(bundle));
                    boolean admitted = (!disabledApps.contains(bn[0]) && !disabledAbilities.contains(a.getKey()))
                            || (flags & 0x200) != 0;
                    if (hit && admitted && uid.containsKey(bn[0])) out.put(ability(bn[0], bn[1]));
                }
                return out.toString();
            }
        }''',
}

# IntentWantConverter: intentToWant is a stand-in (the component, the action, ACTION_SETTINGS' explicit OH target --
# audited against the real converter); the ability <-> class naming is the real code, cut out of the source.
CONVERTER = r'''package adapter.activity;

public class IntentWantConverter {
    public static class WantParams {
        public String bundleName, abilityName, action, uri, type;
        public String[] entities;
    }
    public static WantParams intentToWant(android.content.Intent intent) {
        WantParams w = new WantParams();
        if (intent.getComponent() != null) {
            w.bundleName = intent.getComponent().getPackageName(); w.abilityName = intent.getComponent().getClassName();
        }
        w.action = intent.getAction();
        if (intent.getComponent() == null && "android.settings.SETTINGS".equals(intent.getAction())) {
            w.bundleName = "com.ohos.settings"; w.abilityName = "com.ohos.settings.MainAbility"; w.action = null;
        }
        return w;
    }
%s
}
'''

# AndroidPackageResolver: the real APK location (locateApk / resolveBaseApkPath: the app's own APK is found through
# its BMS codePath, nothing is preloaded) and the real intent-target logic; parsing is a stand-in (the app declares
# one activity, .Main, for MAIN; WebView none).
RESOLVER = r'''package adapter.packagemanager;

import android.content.ComponentName;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.*;
import adapter.core.AdapterLog;
import org.json.JSONObject;
import java.io.File;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;

public class AndroidPackageResolver {
 static android.content.pm.PackageInfo getAdmittedPackageInfo(String n,int f,BmsMinimalPackageRecord r){throw new AssertionError("OFF admitted parser invoked");}
 static android.content.pm.PackageInfo getAdmittedPackageInfo(String n,int f,BmsMinimalPackageRecord r,PackageManagerAdapter.PackageReadRoute route){throw new AssertionError("OFF admitted parser invoked");}
    private static final String TAG = "OH_PkgResolver";
    static final String PLATFORM_PACKAGE = "android";
    static final ConcurrentHashMap<String, String> sApkPathByPkg = new ConcurrentHashMap<>();
    private static final Object sParsePublicationLock = new Object();
    private static long sParseEpoch;
    private static final HashMap<String, Long> sParsePackageEpochs = new HashMap<>();
    private static int sAdmittedReadsInFlight;
    static final Map<String, PackageParser.Package> parsed = new HashMap<>();
    static {
        PackageParser.Package self = new PackageParser.Package(Bms.SELF);
        PackageParser.Activity main = new PackageParser.Activity();
        main.className = Bms.SELF + ".Main";
        main.intents.add(new IntentFilter("android.intent.action.MAIN"));
        self.activities.add(main);
        parsed.put(Bms.SELF, self);
        parsed.put("com.android.webview", new PackageParser.Package("com.android.webview"));
    }
    static String platformApk() { return null; }
    private record ForeignCandidate(PackageParser.Package pkg, BmsMinimalPackageRecord record, Object clusterStamp) {}
    private static final ThreadLocal<Map<PackageParser.Package, ForeignCandidate>> sForeignBeforeScope = new ThreadLocal<>();
    private static ForeignCandidate parseAdmittedForeignCandidate(BmsMinimalPackageRecord r, PackageManagerAdapter.PackageReadRoute rt) { return null; }
    private static boolean foreignSplitSnapshotCurrent(ForeignCandidate fc) { return true; }
    static boolean canResolveForFallback(String p, PackageManagerAdapter.PackageReadRoute r) { return canResolve(p, r); }
    static String sharedUserIdForPackage(String p, PackageManagerAdapter.PackageReadRoute r) { return null; }
    static String packageNameForUid(int uid, PackageManagerAdapter.PackageReadRoute r) { return packageNameForUid(uid); }
    private static PackageParser.Package getParsedPackage(String p) { return locateApk(p) == null ? null : parsed.get(p); }
    private static PackageParser.Package getParsedPackage(String p, PackageManagerAdapter.PackageReadRoute route) { return locateApk(p, route) == null ? null : parsed.get(p); }
    private static List<PackageParser.Package> implicitCandidates() {
        return implicitCandidates(PackageManagerAdapter.packageReadRoute());
    }
    private static List<PackageParser.Package> implicitCandidates(PackageManagerAdapter.PackageReadRoute route) {
        List<PackageParser.Package> out = new ArrayList<>();
        for (String p : parsed.keySet()) if (locateApk(p, route) != null) out.add(parsed.get(p));
        return out;
    }
    static String mapAbi(String ohAbi) { return null; }
    static String packageNameForUid(int value) {
        return Bms.uid.getOrDefault(Bms.SELF, -1) == value ? Bms.SELF : null;
    }
    public static PackageInfo getPackageInfo(String p, int flags) {
        return getPackageInfo(p, flags, PackageManagerAdapter.packageReadRoute());
    }
    static PackageInfo getPackageInfo(String p, int flags, PackageManagerAdapter.PackageReadRoute route) {
        PackageInfo pi = new PackageInfo();
        pi.packageName = p;
        pi.applicationInfo = getApplicationInfo(p, flags, route);
        if ((flags & 1) != 0) {
            lastActivity = new ActivityInfo();
            lastActivity.applicationInfo = pi.applicationInfo;
            pi.activities = new ActivityInfo[]{lastActivity};
        }
        return pi;
    }
    static ActivityInfo lastActivity;
    public static ApplicationInfo getApplicationInfo(String p, int flags) {
        return getApplicationInfo(p, flags, PackageManagerAdapter.packageReadRoute());
    }
    static ApplicationInfo getApplicationInfo(String p, int flags, PackageManagerAdapter.PackageReadRoute route) {
        ApplicationInfo ai = new ApplicationInfo(); ai.packageName = p; ai.uid = 20010050; ai.sourceDir = locateApk(p);
        ai.dataDir = ai.credentialProtectedDataDir = "/data/fixture";
        ai.deviceProtectedDataDir = ai.dataDir + "/.device_protected";
        return ai;
    }
    public static ActivityInfo getActivityInfo(ComponentName cn, int flags) {
        return getActivityInfo(cn, flags, PackageManagerAdapter.packageReadRoute());
    }
    static ActivityInfo getActivityInfo(ComponentName cn, int flags, PackageManagerAdapter.PackageReadRoute route) {
        if (!(Bms.SELF + ".Main").equals(cn.getClassName())) return null;
        ActivityInfo a = new ActivityInfo(); a.packageName = Bms.SELF; a.name = cn.getClassName(); return a;
    }
    private static void collectComponentMatch(List<ResolveInfo> out, List<IntentFilter> filters,
            PackageParser.Activity act, PackageParser.Service svc, PackageParser.Provider prov,
            Intent intent, String resolvedType, long flags, PackageManagerAdapter.PackageReadRoute route) {
        collectComponentMatch(out, filters, act, svc, prov, intent, resolvedType, flags);
    }
    private static void collectComponentMatch(List<ResolveInfo> out, List<IntentFilter> filters,
            PackageParser.Activity act, PackageParser.Service svc, PackageParser.Provider prov,
            Intent intent, String resolvedType, long flags) {
        boolean hit = false;
        if (intent.getComponent() != null) {
            hit = act.className.equals(intent.getComponent().getClassName());
        } else {
            for (IntentFilter f : filters) hit |= f.action.equals(intent.getAction());
        }
        if (hit) {
            ResolveInfo ri = new ResolveInfo(); ri.activityInfo = new ActivityInfo();
            ri.activityInfo.packageName = Bms.SELF; ri.activityInfo.name = act.className; out.add(ri);
        }
    }
%s
}
'''

ADAPTER = r'''package adapter.packagemanager;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.ParceledListSlice;
import android.content.pm.ProviderInfo;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.os.Binder;
import android.os.Process;
import adapter.core.GmsM403Runtime;
import adapter.activity.IntentWantConverter;
import adapter.core.AdapterLog;
import java.util.ArrayList;
import java.util.List;

public class PackageManagerAdapter {
    static boolean admittedPackageReadEnabled(){return false;}
    record PackageReadRoute(boolean admitted, boolean visibility, boolean m403, boolean d2, int targetUser) {
        static final int CALLER_USER = -10000;
        PackageReadRoute(boolean a, boolean v, boolean m, boolean d) { this(a, v, m, d, CALLER_USER); }
        PackageReadRoute forUser(int u) { return new PackageReadRoute(admitted, visibility, m403, d2, u); }
        boolean hasTargetUser() { return targetUser != CALLER_USER; }
    }
    static PackageReadRoute packageReadRoute(){
        return new PackageReadRoute(false, adapter.core.GmsM403Flags.visibility(),
                adapter.core.GmsM403Flags.anyEnabled(), adapter.core.GmsD2Feature.enabled());
    }
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n,PackageReadRoute route){
        throw new AssertionError("OFF route invoked");
    }
    static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n){throw new AssertionError("OFF route invoked");}
    private static final String TAG = "OH_PMAdapter";
    private void logBridged(String m, String d) {}
    private void logStub(String m, String d) {}
    private void logPartial(String m, String d) {}
    private static String nativeGetBundleInfo(String n, int f) { return Bms.record(n); }
    private static String nativeGetApplicationInfo(String n, int f) { return Bms.appRecord(n, f); }
    private static native String nativeGetGmsPackagesForUid(int value);
    private static String[] foreignPackagesForUid(int uid) { return null; }
    private static String selfPackageName() { return Bms.callerPackage; }
    private static String nativeGetD2Installation(int uid, String name) {
        throw new AssertionError("disabled D2 queried fresh installation identity");
    }
    private static native int nativeGetUidByBundleName(String n);
    static String gmsCommittedBundleInfo(String n) {return Bms.appRecord(n,0);}
    static BmsInstallationIdentity d2InstalledIdentity(String n) {return new BmsInstallationIdentity(Bms.uidOf(n));}
    private static String nativeQueryAbilityInfos(String w, int f) { return Bms.query(w, f); }
    static final java.util.Set<Integer> users = new java.util.HashSet<>();
    public static final java.util.Set<String> perms = new java.util.HashSet<>();
    /** AOSP-shaped layouts: the users in the set exist. */
    static final UserQueryPolicy FIXTURE_USERS = new UserQueryPolicy(new UserQueryPolicy.Host() {
        public int callingUid() { return android.os.Binder.getCallingUid(); }
        public boolean userExists(int u) { return users.contains(u); }
        public boolean hasPermission(String p) { return perms.contains(p); }
    });
    static UserQueryPolicy sUsers = FIXTURE_USERS;
%s
}
'''

HARNESS = r'''package adapter.packagemanager;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.*;
import java.util.*;

public class Main {
    static int passed;
    static { System.load(System.getProperty("gms.host.jni")); }
    static final PackageManagerAdapter pm = new PackageManagerAdapter();
    static void gmsReverseLookup() throws Exception {
        String gms = "com.google.android.gms";
        String gsf = "com.google.android.gsf";
        String vending = "com.android.vending";
        String group = "com.google.uid.shared";
        int uid = 20010078;
        int oldUid = android.os.Process.uid;
        int ordinaryUid = 20010050;
        android.os.Process.uid = ordinaryUid;
        boolean hadPermission = Bms.getBundleInfoGranted;
        Bms.getBundleInfoGranted = false;
        Bms.uid.put(gms, uid);
        Bms.uid.put(gsf, uid);
        Bms.uid.put(vending, uid + 1);
        check(pm.getPackagesForUid(uid) == null, "GMS reverse lookup absent before commit");
        check(pm.getUidForSharedUser(group) == -1, "shared group absent before commit");
        Bms.gmsSharedUidMembers.add(gsf);
        Bms.gmsSharedUidMembers.add(gms);
        Bms.disabledApps.add(gms);
        check(Arrays.equals(pm.getPackagesForUid(uid), new String[] {gms, gsf}),
                "same account enumeration includes disabled member without package-record permission");
        check(Arrays.equals(packagesThroughHelper(uid), new String[] {gms, gsf}), "host route uses the shared UID list");
        check((group + ":10078").equals(pm.getNameForUid(uid)), "shared UID name uses the OH app ID");
        check(pm.getUidForSharedUser(group) == uid, "shared user resolves to committed UID");
        check(pm.getUidForSharedUser(vending) == -1, "Vending retains independent identity");
        check(pm.getUidForSharedUser(null) == -1, "unknown shared user returns invalid UID");
        android.os.Process.uid = uid;
        Bms.callerPackage = gsf;
        check(Arrays.equals(pm.getPackagesForUid(uid), new String[] {gsf, gms}), "caller first for own UID");
        android.os.Process.uid = uid + 200000;
        Bms.callerPackage = Bms.SELF;
        check(pm.getPackagesForUid(uid) == null, "other OH account cannot enumerate shared UID");
        check(pm.getUidForSharedUser(group) == -1, "other OH account cannot resolve shared UID");
        android.os.Process.uid = ordinaryUid;
        for (String bad : new String[] {"[", "[\"com.android.vending\"]",
                "[\"com.google.android.gsf\",\"com.google.android.gsf\"]"}) {
            Bms.membershipReply = bad;
            check(pm.getPackagesForUid(uid) == null, "invalid BMS member response " + bad);
        }
        Bms.membershipReply = null;
        Bms.removeMembershipDuringLookup = true;
        check(pm.getPackagesForUid(uid) == null, "group retired between membership lookup and recheck");
        Bms.removeMembershipDuringLookup = false;
        Bms.gmsSharedUidMembers.add(gms);
        Bms.gmsSharedUidMembers.add(gsf);
        Bms.gmsSharedUidMembers.remove(gsf);
        check(Arrays.equals(pm.getPackagesForUid(uid), new String[] {gms}), "peer uninstall updates enumeration");
        check(pm.getUidForSharedUser(group) == uid, "peer uninstall holds shared UID");
        Bms.gmsSharedUidMembers.remove(gms);
        check(pm.getPackagesForUid(uid) == null && pm.getNameForUid(uid) == null, "last uninstall clears reverse lookup");
        check(pm.getUidForSharedUser(group) == -1, "last uninstall releases shared user");
        Bms.disabledApps.remove(gms);
        Bms.uid.remove(gms);
        Bms.uid.remove(gsf);
        Bms.uid.remove(vending);
        Bms.getBundleInfoGranted = hadPermission;
        android.os.Process.uid = oldUid;
    }
    static String[] packagesThroughHelper(int uid) throws Exception {
        var method = PackageManagerAdapter.class.getDeclaredMethod("packagesForUidWithGms", int.class);
        method.setAccessible(true);
        return (String[]) method.invoke(null, uid);
    }
    static final String ABSENT = "com.example.absent", OH = "com.example.ohnative", OTHER = "com.example.ohother",
            STORE = "com.example.store", SETTINGS = "com.ohos.settings", TWIN = "com.example.twin",
            DISABLED = "com.example.disabled", NOAPP = "com.example.noapp";
    static final long MATCH_DISABLED_COMPONENTS = 0x200;
    static final String OHD = "com.example.ohd";
    static final long GET_ACTIVITIES = 0x1, GET_SIGNATURES = 0x40, GET_META_DATA = 0x80, MATCH_UNINSTALLED_PACKAGES = 0x2000,
            MATCH_ANY_USER = 0x00400000, MATCH_KNOWN_PACKAGES = MATCH_UNINSTALLED_PACKAGES | MATCH_ANY_USER,
            GET_SIGNING_CERTIFICATES = 0x08000000L, MATCH_ARCHIVED_PACKAGES = 1L << 32;
    /** Flags with no user meaning; MATCH_ANY_USER (and MATCH_KNOWN_PACKAGES) are tested for their permission. */
    static final long[] FLAGS = {0, GET_ACTIVITIES, GET_SIGNATURES, GET_META_DATA, MATCH_UNINSTALLED_PACKAGES,
            GET_SIGNING_CERTIFICATES, MATCH_ARCHIVED_PACKAGES};
    static final String IAU = "android.permission.INTERACT_ACROSS_USERS",
            IAUF = "android.permission.INTERACT_ACROSS_USERS_FULL";
    static int me;   // the caller's user in the current layout

    static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
        passed++;
    }

    /** The Android class name PackageInfoBuilder reports for an OH ability (a dotted name as is). */
    static String cls(String bundle, String ability) {
        return ability.contains(".") ? ability : bundle + "." + ability;
    }

    static String entry(String bundle, String ability) { return bundle + "/" + cls(bundle, ability); }

    static List<String> names(ParceledListSlice<ResolveInfo> s) {
        List<String> out = new ArrayList<>();
        for (ResolveInfo ri : s.getList()) out.add(ri.activityInfo.packageName + "/" + ri.activityInfo.name);
        return out;
    }

    static List<String> query(Intent i, long flags, int user) { return names(pm.queryIntentActivities(i, null, flags, user)); }
    static Intent view(String pkg) { return new Intent("android.intent.action.VIEW").setPackage(pkg); }
    static Intent explicit(String pkg, String cls) { return new Intent(null).setComponent(new ComponentName(pkg, cls)); }

    interface Call { void run() throws Exception; }

    /** The call throws SecurityException with exactly AOSP's text. */
    static void denied(Call c, String message, String why) throws Exception {
        try {
            c.run();
            check(false, why + ": SecurityException expected");
        } catch (SecurityException e) {
            check(message.equals(e.getMessage()), why + ": text '" + e.getMessage() + "'");
        }
    }

    static String crossUser(String what, int user) {
        return what + ": UID " + android.os.Binder.getCallingUid() + " requires " + IAUF + " or " + IAU
                + " to access user " + user + ".";
    }

    /** Exactly AOSP's answer for a package with no PackageSetting, through every entry point. */
    static void absentShape(String p, String why) throws Exception {
        for (long f : FLAGS) {
            check(pm.getPackageInfo(p, f, me) == null, why + ": getPackageInfo(" + p + ", " + f + ") null");
            check(pm.getApplicationInfo(p, f, me) == null, why + ": getApplicationInfo(" + p + ", " + f + ") null");
            check(pm.getPackageUid(p, f, me) == android.os.Process.INVALID_UID, why + ": getPackageUid(" + p + ") -1");
        }
        check(pm.getInstallSourceInfo(p, me) == null, why + ": getInstallSourceInfo(" + p + ") null");
        try {
            pm.getInstallerPackageName(p);
            check(false, why + ": getInstallerPackageName(" + p + ") throws");
        } catch (IllegalArgumentException e) {
            check(("Unknown package: " + p).equals(e.getMessage()), why + ": IAE text " + e.getMessage());
        }
        if (p == null) return;   // setPackage(null) is an implicit intent
        check(query(view(p), 0, me).isEmpty(), why + ": setPackage(" + p + ") VIEW empty");
        check(query(new Intent("android.intent.action.MAIN").setPackage(p), 0, me).isEmpty(), why + ": setPackage MAIN empty");
        check(query(explicit(p, p + ".Main"), 0, me).isEmpty(), why + ": explicit " + p + "/.Main empty");
        check(query(explicit(p, cls(p, "ViewAbility")), 0, me).isEmpty(), why + ": explicit " + p + " ViewAbility empty");
        check(pm.getActivityInfo(new ComponentName(p, cls(p, "ViewAbility")), 0, me) == null, why + ": getActivityInfo null");
        check(pm.resolveIntent(view(p), null, 0, me) == null, why + ": resolveIntent setPackage(" + p + ") null");
    }

    /** An AOSP-shaped layout (the users listed exist), the caller's user computed from its uid. */
    static void layout(int uid, Integer... existing) {
        android.os.Process.uid = uid;
        android.os.Binder.callingUid = uid;
        PackageManagerAdapter.sUsers = PackageManagerAdapter.FIXTURE_USERS;
        PackageManagerAdapter.users.clear();
        PackageManagerAdapter.users.addAll(Arrays.asList(existing));
        PackageManagerAdapter.perms.clear();
        me = uid / 100000;
    }

    /** This product: the adapter's real UserQueryPolicy host (one user, the caller's own, UserHandle.myUserId()). */
    static void product(int uid) {
        layout(uid);
        PackageManagerAdapter.sUsers = PackageManagerAdapter.PRODUCT_USERS;
    }

    public static void main(String[] args) {
        try {
            run(args.length != 0);
        } catch (Throwable t) {
            // a failed check, or anything AOSP would not throw at this layer (SecurityException, NPE, ...)
            System.out.println("FAIL " + t);
            t.printStackTrace(System.out);
            System.out.println("passed=" + passed + " failed=1");
            System.exit(1);
        }
        System.out.println("passed=" + passed + " failed=0");
    }

    static boolean hasPrivateDirs(ApplicationInfo ai) {
        return ai.dataDir != null && ai.credentialProtectedDataDir != null && ai.deviceProtectedDataDir != null;
    }

    static boolean noPrivateDirs(ApplicationInfo ai) {
        return ai.dataDir == null && ai.credentialProtectedDataDir == null && ai.deviceProtectedDataDir == null;
    }

    static void d2PackageDataDirs() {
        product(20010051);
        PackageInfo foreign = pm.getPackageInfo(Bms.SELF, GET_ACTIVITIES, me);
        if (!Boolean.getBoolean("fixture.d2")) {
            check(hasPrivateDirs(foreign.applicationInfo)
                    && foreign.activities[0] == AndroidPackageResolver.lastActivity,
                    "D2 disabled keeps the original PackageInfo view and activity");
            return;
        }
        check(noPrivateDirs(foreign.applicationInfo)
                && noPrivateDirs(foreign.activities[0].applicationInfo)
                && hasPrivateDirs(AndroidPackageResolver.lastActivity.applicationInfo)
                && foreign.applicationInfo.uid == 20010050
                && foreign.applicationInfo.sourceDir != null,
                "D2 foreign PackageInfo redacts private paths without changing resolver data");
        check(noPrivateDirs(pm.getApplicationInfo(Bms.SELF, 0, me)),
                "D2 foreign ApplicationInfo also redacts private paths");
        product(20010050);
        check(hasPrivateDirs(pm.getPackageInfo(Bms.SELF, 0, me).applicationInfo),
                "D2 same UID keeps its private paths");
    }

    static void run(boolean onlyD2) throws Exception {
        java.io.File dir = java.nio.file.Files.createTempDirectory("pmabsent").toFile();
        dir.deleteOnExit();
        java.io.File selfDir = new java.io.File(dir, "app"), selfApk = new java.io.File(selfDir, "base.apk");
        selfDir.mkdirs();
        selfApk.createNewFile();
        java.io.File webview = new java.io.File(dir, "webview.apk");
        webview.createNewFile();
        for (java.io.File f : new java.io.File[] {selfApk, selfDir, webview}) f.deleteOnExit();
        adapter.webview.PreinstalledApkInfoBuilder.webview = webview.getPath();
        Bms.codePath.put(Bms.SELF, selfDir.getPath());

        Bms.uid.put(Bms.SELF, 20010050);
        Bms.installSource.put(Bms.SELF, STORE);
        Bms.uid.put(OH, 20010060);
        Bms.uid.put(OTHER, 20010061);
        Bms.uid.put(STORE, 20010062);
        if (onlyD2) {
            d2PackageDataDirs();
            return;
        }
        Bms.abilities.put(OH + "/ViewAbility", "android.intent.action.VIEW");
        Bms.abilities.put(OTHER + "/ViewAbility", "android.intent.action.VIEW");
        Bms.abilities.put(OTHER + "/MainAbility", "android.intent.action.MAIN");
        Bms.uid.put(TWIN, 20010063);
        Bms.abilities.put(TWIN + "/MainAbility", "twin.action");
        Bms.hidden.add(TWIN + "/MainAbility");
        Bms.abilities.put(TWIN + "/" + TWIN + ".MainAbility", "twin.action");
        Bms.abilities.put(TWIN + "/OnlyAbility", "twin.only");
        Bms.uid.put(DISABLED, 20010064);
        Bms.disabledApps.add(DISABLED);
        Bms.abilities.put(DISABLED + "/MainAbility", "dis.action");
        Bms.uid.put(NOAPP, 20010065);
        Bms.appRecordFails.add(NOAPP);
        Bms.abilities.put(NOAPP + "/MainAbility", "noapp.action");
        Bms.uid.put(OHD, 20010066);
        Bms.abilities.put(OHD + "/" + OHD + ".Main", "ohd.action");     // the exact name: disabled
        Bms.disabledAbilities.add(OHD + "/" + OHD + ".Main");
        Bms.abilities.put(OHD + "/Main", "ohd.action");                 // the short name: enabled, not exported
        Bms.hidden.add(OHD + "/Main");
        Bms.uid.put(SETTINGS, 20010010);
        Bms.abilities.put(SETTINGS + "/com.ohos.settings.MainAbility", "ohos.want.action.settings");

        // ===== AOSP-shaped users: 0 (the caller's, u0a50) and 10; a caller holding QUERY_ALL_PACKAGES =====
        layout(10050, 0, 10);
        Bms.getBundleInfoGranted = true;
        // cold: nothing preloaded -- the app's own APK is located through its BMS record's codePath
        check(AndroidPackageResolver.sApkPathByPkg.isEmpty(), "cold start: no APK path known yet");
        check(selfApk.getPath().equals(pm.getApplicationInfo(Bms.SELF, 0, 0).sourceDir), "own APK found through BMS codePath");
        absentShape(ABSENT, "absent, query-all caller");
        absentShape(null, "null name");
        absentShape("", "empty name");

        // MATCH_UNINSTALLED_PACKAGES still needs a PackageSetting: absent stays null, present stays present
        check(pm.getPackageInfo(ABSENT, MATCH_UNINSTALLED_PACKAGES, 0) == null, "absent with MATCH_UNINSTALLED_PACKAGES");
        check(pm.getPackageInfo(OH, MATCH_UNINSTALLED_PACKAGES, 0) != null, "installed with MATCH_UNINSTALLED_PACKAGES");

        // setPackage: the Want is scoped to the bundle, and only that bundle answers
        Bms.wants.clear();
        check(query(view(OH), 0, 0).equals(List.of(entry(OH, "ViewAbility"))), "setPackage(OH) VIEW: only the named bundle");
        check(Bms.wants.equals(List.of("bundle=" + OH + ";ability=null;action=android.intent.action.VIEW")),
                "setPackage Want scoped to the bundle: " + Bms.wants);
        Bms.wants.clear();
        check(query(view(ABSENT), 0, 0).isEmpty(), "setPackage(absent): empty");
        check(Bms.wants.equals(List.of("bundle=" + ABSENT + ";ability=null;action=android.intent.action.VIEW")),
                "absent package: Want scoped too: " + Bms.wants);
        // guard: a BMS answer outside the named bundle never comes back
        Bms.ignoresScope = true;
        check(query(view(OH), 0, 0).equals(List.of(entry(OH, "ViewAbility"))), "guard keeps only the named bundle");
        check(query(view(ABSENT), 0, 0).isEmpty(), "guard: absent stays empty");
        Bms.ignoresScope = false;
        check(query(new Intent("android.intent.action.VIEW"), 0, 0).equals(
                List.of(entry(OH, "ViewAbility"), entry(OTHER, "ViewAbility"))), "implicit VIEW: every bundle (unchanged)");
        ResolveInfo best = pm.resolveIntent(view(OTHER), null, 0, 0);
        check(best != null && best.activityInfo.name.equals(cls(OTHER, "ViewAbility"))
                && best.activityInfo.packageName.equals(OTHER), "resolveIntent: the match");

        var saved = AndroidPackageResolver.parsed.remove(Bms.SELF);
        String staleHome = Bms.SELF + "/" + Bms.SELF + ".Main";
        Bms.abilities.put(staleHome, "android.intent.action.MAIN");
        Bms.wants.clear();
        check(query(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), 0, 0).isEmpty()
                && Bms.wants.isEmpty(), "unreadable APK cluster does not fall back to stale BMS home");
        check(!query(new Intent("android.intent.action.MAIN"), 0, 0).contains(staleHome),
                "unscoped query drops a stale BMS home row");
        AndroidPackageResolver.sApkPathByPkg.remove(Bms.SELF);
        check(selfApk.delete(), "remove base APK while the Android BMS record remains");
        check(!query(new Intent("android.intent.action.MAIN"), 0, 0).contains(staleHome),
                "unscoped query drops the Android row when the base is missing");
        check(pm.getActivityInfo(new ComponentName(Bms.SELF, Bms.SELF + ".Main"), 0, 0) == null,
                "explicit query cannot resolve an Android BMS row without its base APK");
        check(selfApk.createNewFile(), "restore fixture base APK");
        Bms.abilities.remove(staleHome);
        AndroidPackageResolver.parsed.put(Bms.SELF, saved);

        // the component branch comes first and ignores Intent.getPackage(); it is getActivityInfo(component)
        check(query(explicit(Bms.SELF, Bms.SELF + ".Main").setPackage(ABSENT), 0, 0)
                .equals(List.of(Bms.SELF + "/" + Bms.SELF + ".Main")), "component (own APK) wins over setPackage(absent)");
        check(query(explicit(OH, cls(OH, "ViewAbility")).setPackage(ABSENT), 0, 0).equals(List.of(entry(OH, "ViewAbility"))),
                "component (OH bundle) wins over setPackage(absent)");
        check(query(explicit(OTHER, cls(OTHER, "ViewAbility")).setPackage(OH), 0, 0)
                .equals(List.of(entry(OTHER, "ViewAbility"))), "component wins over setPackage(another installed bundle)");
        check(query(explicit(OH, cls(OH, "ViewAbility")).setPackage(Bms.SELF), 0, 0).equals(List.of(entry(OH, "ViewAbility"))),
                "component (OH bundle) wins over setPackage(the app's own APK)");
        ResolveInfo ri = pm.resolveIntent(explicit(Bms.SELF, Bms.SELF + ".Main").setPackage(ABSENT), null, 0, 0);
        check(ri != null && ri.activityInfo.name.equals(Bms.SELF + ".Main"), "resolveIntent: component first");

        // OH names round-trip: the class name a query reports is the one getActivityInfo / an explicit query accepts
        for (ResolveInfo found : pm.queryIntentActivities(new Intent("android.intent.action.VIEW"), null, 0, 0).getList()) {
            ComponentName cn = new ComponentName(found.activityInfo.packageName, found.activityInfo.name);
            ActivityInfo back = pm.getActivityInfo(cn, 0, 0);
            check(back != null && back.name.equals(found.activityInfo.name), "round trip getActivityInfo " + cn.flattenToShortString());
            check(query(explicit(cn.getPackageName(), cn.getClassName()), 0, 0).equals(
                    List.of(cn.getPackageName() + "/" + cn.getClassName())), "round trip explicit query " + cn.flattenToShortString());
        }
        check(pm.getActivityInfo(new ComponentName(SETTINGS, "com.ohos.settings.MainAbility"), 0, 0) != null,
                "a dotted ability name is its own class name");
        check(pm.getActivityInfo(new ComponentName(OH, "ViewAbility"), 0, 0) == null,
                "the bare OH ability name is not the class name an app was given");
        check(pm.getActivityInfo(new ComponentName(OH, OTHER + ".ViewAbility"), 0, 0) == null,
                "another package's prefix does not name this bundle's ability");
        // "MainAbility" and "com.example.twin.MainAbility" both report as com.example.twin.MainAbility; the class name
        // is the dotted ability's own stored name, so it resolves to that ability (an exact match wins)
        check(query(new Intent("twin.action").setPackage(TWIN), 0, 0).equals(
                List.of(TWIN + "/" + TWIN + ".MainAbility", TWIN + "/" + TWIN + ".MainAbility")), "twin abilities: one class name");
        ActivityInfo twin = pm.getActivityInfo(new ComponentName(TWIN, TWIN + ".MainAbility"), 0, 0);
        check(twin != null && twin.exported, "exact stored name wins: the dotted (exported) ability");
        List<ResolveInfo> twinQuery = pm.queryIntentActivities(explicit(TWIN, TWIN + ".MainAbility"), null, 0, 0).getList();
        check(twinQuery.size() == 1 && twinQuery.get(0).activityInfo.exported, "explicit query: the exact ability");
        // the exact stored name exists but is disabled: null, never the short-named ability (ComputerEngine: the
        // component by its identity); with MATCH_DISABLED_COMPONENTS the exact one
        check(pm.getActivityInfo(new ComponentName(OHD, OHD + ".Main"), 0, 0) == null, "disabled exact component: null");
        check(query(explicit(OHD, OHD + ".Main"), 0, 0).isEmpty(), "disabled exact component: explicit query empty");
        ActivityInfo ohd = pm.getActivityInfo(new ComponentName(OHD, OHD + ".Main"), MATCH_DISABLED_COMPONENTS, 0);
        check(ohd != null && ohd.exported, "disabled exact component with MATCH_DISABLED_COMPONENTS: the exact one");
        ActivityInfo only = pm.getActivityInfo(new ComponentName(TWIN, TWIN + ".OnlyAbility"), 0, 0);
        check(only != null && only.name.equals(TWIN + ".OnlyAbility"), "an unambiguous ability of the same bundle");

        // ACTION_SETTINGS: the converter's explicit OH target (Settings MainAbility) survives package scoping
        String settingsMain = entry(SETTINGS, "com.ohos.settings.MainAbility");
        Bms.wants.clear();
        check(query(new Intent("android.settings.SETTINGS").setPackage(SETTINGS), 0, 0).equals(List.of(settingsMain)),
                "ACTION_SETTINGS.setPackage(com.ohos.settings): its MainAbility");
        check(Bms.wants.equals(List.of("bundle=" + SETTINGS + ";ability=com.ohos.settings.MainAbility;action=null")),
                "ACTION_SETTINGS keeps the explicit Want: " + Bms.wants);
        check(query(new Intent("android.settings.SETTINGS"), 0, 0).equals(List.of(settingsMain)), "ACTION_SETTINGS without a package");
        check(query(new Intent("android.settings.SETTINGS").setPackage("com.android.settings"), 0, 0).isEmpty(),
                "ACTION_SETTINGS in a package that is not installed: empty");
        // a package-only intent with no action / data: OH rejects a bundle-only Want ("param invalid") -> empty
        check(query(new Intent(null).setPackage(OH), 0, 0).isEmpty(), "package-only, no action: empty");

        // MATCH_DISABLED_COMPONENTS: a disabled application's ability, with its ApplicationInfo built with the same flags
        check(pm.getActivityInfo(new ComponentName(DISABLED, DISABLED + ".MainAbility"), 0, 0) == null,
                "disabled application: no activity without MATCH_DISABLED_COMPONENTS");
        ActivityInfo dis = pm.getActivityInfo(new ComponentName(DISABLED, DISABLED + ".MainAbility"),
                MATCH_DISABLED_COMPONENTS, 0);
        check(dis != null && dis.applicationInfo != null && DISABLED.equals(dis.applicationInfo.packageName),
                "disabled application with MATCH_DISABLED_COMPONENTS: with its ApplicationInfo");
        // no ApplicationInfo for the bundle: no activity (PackageInfoUtils.generateActivityInfo)
        check(pm.getActivityInfo(new ComponentName(NOAPP, NOAPP + ".MainAbility"), 0, 0) == null,
                "no ApplicationInfo: no ActivityInfo");

        // getActivityInfo: only the ability BMS reports for that bundle and name
        check(pm.getActivityInfo(new ComponentName(Bms.SELF, Bms.SELF + ".Main"), 0, 0) != null, "getActivityInfo own APK");
        Bms.explicitWrong = true;
        check(pm.getActivityInfo(new ComponentName(OH, cls(OH, "MissingAbility")), 0, 0) == null,
                "getActivityInfo: another bundle's ability is never stamped with the requested name");
        ActivityInfo right = pm.getActivityInfo(new ComponentName(OH, cls(OH, "ViewAbility")), 0, 0);
        check(right != null && right.name.equals(cls(OH, "ViewAbility")), "getActivityInfo: the matching entry, not the first");
        Bms.explicitWrong = false;

        check(pm.getPackageInfo(OH, 0, 0).packageName.equals(OH), "installed OH bundle: PackageInfo");
        String gms = "com.google.android.gms";
        check(pm.getPackageInfo(gms, 0, 0) == null, "absent GMS: PackageInfo");
        Bms.uid.put(gms, 10055);
        check(pm.getPackageInfo(gms, 0, 0).sharedUserId == null, "GMS without BMS membership: no shared user");
        Bms.gmsSharedUidMembers.add(gms);
        check("com.google.uid.shared".equals(pm.getPackageInfo(gms, 0, 0).sharedUserId),
                "BMS-confirmed GMS: shared user");
        Bms.gmsSharedUidMembers.remove(gms);
        Bms.uid.remove(gms);
        gmsReverseLookup();
        check(pm.getApplicationInfo(OH, 0, 0).uid == 20010060, "installed OH bundle: ApplicationInfo");
        InstallSourceInfo ohSource = pm.getInstallSourceInfo(OH, 0);
        check(ohSource != null && ohSource.installing == null, "installed OH bundle: InstallSourceInfo, no installer");

        // present: the app's own Android package, answered by the resolver; its installer is installed and visible
        for (long f : FLAGS) {
            check(pm.getPackageInfo(Bms.SELF, f, 0).packageName.equals(Bms.SELF), "own package: PackageInfo flags " + f);
            check(pm.getApplicationInfo(Bms.SELF, f, 0).packageName.equals(Bms.SELF), "own package: ApplicationInfo");
            check(pm.getPackageUid(Bms.SELF, f, 0) == 20010050, "own package: uid");
        }
        InstallSourceInfo self = pm.getInstallSourceInfo(Bms.SELF, 0);
        check(self != null && STORE.equals(self.installing) && STORE.equals(self.initiating),
                "own package: its visible installer");
        check(STORE.equals(pm.getInstallerPackageName(Bms.SELF)), "getInstallerPackageName: the installer");
        check(query(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), 0, 0)
                .equals(List.of(Bms.SELF + "/" + Bms.SELF + ".Main")), "setPackage(self) MAIN from the manifest");
        check(query(view(Bms.SELF), 0, 0).isEmpty(), "setPackage(self) VIEW: the manifest has none, nothing from BMS");
        check(pm.getPackageInfo("com.android.webview", 0, 0) != null, "WebView: PackageInfo");
        check(pm.getInstallSourceInfo("com.android.webview", 0) != null, "WebView: InstallSourceInfo");

        // users: one that does not exist -> null / -1 / empty, before MATCH_ANY_USER and before the name
        for (int u : new int[] {999, -1, -2}) {
            check(pm.getPackageInfo(Bms.SELF, 0, u) == null, "user " + u + ": getPackageInfo null");
            check(pm.getPackageInfo(Bms.SELF, MATCH_ANY_USER, u) == null, "user " + u + ": no SecurityException first");
            check(pm.getApplicationInfo(Bms.SELF, 0, u) == null, "user " + u + ": getApplicationInfo null");
            check(pm.getPackageUid(Bms.SELF, 0, u) == -1, "user " + u + ": getPackageUid -1");
            check(query(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), 0, u).isEmpty(), "user " + u + ": query empty");
            check(pm.resolveIntent(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), null, 0, u) == null,
                    "user " + u + ": resolveIntent null");
            check(pm.getActivityInfo(new ComponentName(Bms.SELF, Bms.SELF + ".Main"), 0, u) == null,
                    "user " + u + ": getActivityInfo null");
            check(pm.getActivityInfo(new ComponentName(OH, cls(OH, "ViewAbility")), 0, u) == null,
                    "user " + u + ": getActivityInfo (OH) null");
        }
        // getInstallSourceInfo has no existence check: the cross-user check (and Invalid userId) comes first
        denied(() -> pm.getInstallSourceInfo(Bms.SELF, 999), crossUser("getInstallSourceInfo", 999), "installer, user 999");
        // another existing user without the permission: AOSP's text per entry point
        denied(() -> pm.getPackageInfo(Bms.SELF, 0, 10), crossUser("get package info", 10), "getPackageInfo user 10");
        denied(() -> pm.getPackageInfo(ABSENT, 0, 10), crossUser("get package info", 10), "absent, user 10: check first");
        denied(() -> pm.getApplicationInfo(Bms.SELF, 0, 10), crossUser("get application info", 10), "getApplicationInfo user 10");
        denied(() -> pm.getPackageUid(Bms.SELF, 0, 10), crossUser("getPackageUid", 10), "getPackageUid user 10");
        denied(() -> pm.queryIntentActivities(view(OH), null, 0, 10), crossUser("query intent activities", 10), "query user 10");
        denied(() -> pm.resolveIntent(view(OH), null, 0, 10), crossUser("resolve intent", 10), "resolveIntent user 10");
        denied(() -> pm.getActivityInfo(new ComponentName(Bms.SELF, Bms.SELF + ".Main"), 0, 10),
                crossUser("get activity info", 10), "getActivityInfo user 10");
        denied(() -> pm.getInstallSourceInfo(Bms.SELF, 10), crossUser("getInstallSourceInfo", 10), "installer user 10");
        // MATCH_ANY_USER needs the permission even for the caller's own user; MATCH_KNOWN_PACKAGES includes it
        String anyUser = crossUser("MATCH_ANY_USER flag requires INTERACT_ACROSS_USERS permission", 0);
        denied(() -> pm.getPackageInfo(Bms.SELF, MATCH_ANY_USER, 0), anyUser, "MATCH_ANY_USER own user");
        denied(() -> pm.getPackageInfo(ABSENT, MATCH_KNOWN_PACKAGES, 0), anyUser, "MATCH_KNOWN_PACKAGES own user");
        denied(() -> pm.getApplicationInfo(Bms.SELF, MATCH_ANY_USER, 0), anyUser, "getApplicationInfo MATCH_ANY_USER");
        denied(() -> pm.getPackageUid(Bms.SELF, MATCH_ANY_USER, 0), anyUser, "getPackageUid MATCH_ANY_USER");
        check(query(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), MATCH_ANY_USER, 0).size() == 1,
                "queryIntentActivities: MATCH_ANY_USER is not checked (updateFlagsForResolve)");

        // with INTERACT_ACROSS_USERS: user 10 and MATCH_ANY_USER answer (one installation on this device)
        PackageManagerAdapter.perms.add(IAU);
        check(pm.getPackageInfo(Bms.SELF, MATCH_ANY_USER, 0) != null, "MATCH_ANY_USER with the permission");
        check(pm.getPackageInfo(Bms.SELF, 0, 10) != null, "user 10 with the permission");
        check(pm.getActivityInfo(new ComponentName(Bms.SELF, Bms.SELF + ".Main"), 0, 10) != null, "getActivityInfo user 10, permitted");
        check(pm.getPackageInfo(ABSENT, MATCH_KNOWN_PACKAGES, 10) == null, "absent, user 10, MATCH_KNOWN_PACKAGES: null");
        check(pm.getPackageUid(ABSENT, 0, 10) == -1, "absent, user 10: -1");
        check(query(view(ABSENT), 0, 10).isEmpty(), "absent, user 10: empty");
        check(pm.getInstallSourceInfo(ABSENT, 10) == null, "absent, user 10: no install source");
        // the system uid needs no permission
        layout(1000, 0, 10);
        check(pm.getPackageInfo(Bms.SELF, MATCH_ANY_USER, 10) != null, "system uid: any user");
        check(pm.getInstallSourceInfo(Bms.SELF, 10) != null, "system uid: install source of user 10");
        // a negative user that exists is impossible; getInstallSourceInfo checks the id itself
        layout(10050, 0, 10);
        try {
            pm.getInstallSourceInfo(Bms.SELF, -1);
            check(false, "getInstallSourceInfo(-1) throws");
        } catch (IllegalArgumentException e) {
            check("Invalid userId -1".equals(e.getMessage()), "Invalid userId text");
        }

        // ===== an installed bundle BMS will not show a caller without GET_BUNDLE_INFO =====
        Bms.getBundleInfoGranted = false;
        absentShape(OH, "installed but not visible");
        absentShape(ABSENT, "absent, ordinary caller");
        check(pm.getPackageInfo(Bms.SELF, 0, 0) != null && pm.getPackageUid(Bms.SELF, 0, 0) == 20010050,
                "own package still visible to itself");
        check(pm.getInstallSourceInfo(Bms.SELF, 0).installing == null, "installer not visible -> null");

        // ===== an API-9+ caller: BMS answers true and leaves the record untouched (another bundle) =====
        // (oh_bundle_mgr_client.cpp turns such a record into "" -- the native part tests that; here the Java converters
        // refuse a record that does not name the package)
        Bms.api9Untouched = true;
        for (String p : new String[] {OH, ABSENT}) {
            for (long f : FLAGS) {
                check(pm.getPackageInfo(p, f, 0) == null, "API-9+ untouched record: getPackageInfo(" + p + ") null");
                check(pm.getApplicationInfo(p, f, 0) == null, "API-9+ untouched record: getApplicationInfo(" + p + ") null");
            }
        }
        Bms.api9Untouched = false;
        Bms.getBundleInfoGranted = true;

        // ===== this product: one Android user, the caller's own (uid 20010050 -> 200); USER_SYSTEM names it =====
        product(20010050);
        check(me == 200 && android.os.UserHandle.myUserId() == 200, "product: the caller's user is 200");
        adapter.core.GmsM403Flags.enabled=true;
        GmsPackageQueries.hidden.add(Bms.SELF);
        check(pm.getPackageInfo(Bms.SELF,0,me)==null,"ON hidden package no info");
        check(pm.getApplicationInfo(Bms.SELF,0,me)==null,"ON hidden package no application");
        check(pm.getPackageUid(Bms.SELF,0,me)==-1,"ON hidden package no UID");
        check(pm.getActivityInfo(new ComponentName(Bms.SELF,Bms.SELF+".Main"),0,me)==null,"ON hidden activity no metadata");
        GmsPackageQueries.hidden.clear();
        check(pm.getPackageInfo(Bms.SELF,0,me)!=null,"ON visible package normal metadata");
        adapter.core.GmsM403Flags.enabled=false;

        absentShape(ABSENT, "product user");
        // the caller's own user (200), for every API
        check(pm.getPackageInfo(Bms.SELF, 0, me) != null, "own user 200: getPackageInfo");
        check(pm.getApplicationInfo(Bms.SELF, 0, me) != null, "own user 200: getApplicationInfo");
        check(pm.getPackageUid(Bms.SELF, 0, me) == 20010050, "own user 200: getPackageUid");
        check(query(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), 0, me).size() == 1, "own user 200: query");
        check(query(view(OH), 0, me).equals(List.of(entry(OH, "ViewAbility"))), "own user 200: query via BMS");
        check(pm.resolveIntent(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), null, 0, me) != null,
                "own user 200: resolveIntent");
        check(pm.getActivityInfo(new ComponentName(OH, cls(OH, "ViewAbility")), 0, me) != null, "own user 200: getActivityInfo");
        check(pm.getInstallSourceInfo(Bms.SELF, me) != null, "own user 200: getInstallSourceInfo");
        check(pm.getPackageInfo(OH, 0, me) != null && pm.getApplicationInfo(OH, 0, me) != null, "own user 200: OH bundle");
        me = 0;
        absentShape(ABSENT, "product, user 0");
        check(pm.getPackageInfo(Bms.SELF, 0, 0) != null, "product: user 0 is the caller's user (bindApplication asks so)");
        check(pm.getApplicationInfo(Bms.SELF, 0, 0) != null, "product: getApplicationInfo user 0");
        check(pm.getPackageUid(Bms.SELF, 0, 0) == 20010050, "product: getPackageUid user 0");
        check(pm.resolveIntent(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), null, 0, 0) != null,
                "product: resolveIntent user 0");
        check(pm.getActivityInfo(new ComponentName(Bms.SELF, Bms.SELF + ".Main"), 0, 0) != null, "product: getActivityInfo user 0");
        check(pm.getInstallSourceInfo(Bms.SELF, 0) != null, "product: getInstallSourceInfo user 0");
        check(pm.getPackageInfo(Bms.SELF, 0, 200) != null, "product: user 200");
        for (int u : new int[] {10, 100, 999}) {
            check(pm.getPackageInfo(Bms.SELF, 0, u) == null, "product: user " + u + " does not exist");
            check(pm.getPackageUid(Bms.SELF, 0, u) == -1, "product: uid, user " + u);
            check(query(new Intent("android.intent.action.MAIN").setPackage(Bms.SELF), 0, u).isEmpty(), "product: query, user " + u);
            check(pm.getActivityInfo(new ComponentName(Bms.SELF, Bms.SELF + ".Main"), 0, u) == null, "product: activity, user " + u);
        }
        denied(() -> pm.getPackageInfo(Bms.SELF, MATCH_ANY_USER, 0),
                "MATCH_ANY_USER flag requires INTERACT_ACROSS_USERS permission: UID 20010050 requires " + IAUF + " or " + IAU
                        + " to access user 0.", "product: MATCH_ANY_USER (the permission answer is stubbed: denied)");
        d2PackageDataDirs();
    }
}
'''

JAVA_METHODS = [
    r'private static boolean hasRemotePmScope\(\)',
    r'static boolean isM403Visible\(String packageName, PackageReadRoute route\)',
    r'static boolean isCrossUserQuery\(PackageReadRoute route\)',
    r'private static boolean safeM403Visible\(String packageName, PackageReadRoute route\)',
    r'private static android\.content\.pm\.ComponentInfo resolveComponentInfo\(ResolveInfo ri\)',
    r'private static PackageReadRoute filterResolveInfosPost\(List<ResolveInfo> list, int targetUser,',
    r'private static boolean m403Visible\(String packageName, PackageReadRoute route\)',
    r'public ActivityInfo getActivityInfo\(ComponentName component, long flags, int userId\)',
    r'private ActivityInfo getActivityInfo\(ComponentName component, long flags, int userId, PackageReadRoute route\)',
    r'public Boolean isAndroidBundle\(String packageName\)',
    r'private Boolean isAndroidBundle\(String packageName, PackageReadRoute route\)',
    r'static List<String> abilityNamesFor\(String pkg, String className\)',
    r'private ApplicationInfo applicationInfoFor\(String packageName, long flags, PackageReadRoute route\)',
    r'private static org\.json\.JSONObject findAbility\(String pkg, String abilityName, long flags\)',
    r'private String buildWantJson\(IntentWantConverter\.WantParams want\)',
    r'private static int thisUser\(\)',
    r'private static boolean callerHolds\(String permission\)',
    r'public PackageInfo getPackageInfo\(String packageName, long flags, int userId\)',
    r'private PackageInfo getPackageInfo\(String packageName, long flags, int userId, PackageReadRoute route\)',
    r'private PackageInfo getPackageInfoRouted\(String packageName, long flags, int userId, PackageReadRoute route\)',
    r'private static PackageInfo withGmsSharedUser\(PackageInfo info\)',
    r'private static boolean isGmsUidPackage\(String name\)',
    r'private static int gmsSharedUid\(String name\)',
    r'public java\.lang\.String\[\] getPackagesForUid\(int arg0\)',
    r'private static String\[\] visiblePackagesForUid\(int uid, PackageReadRoute route\)',
    r'private static boolean isVisibleGmsSharedUid\(int uid, String\[\] visiblePkgs\)',
    r'public java\.lang\.String getNameForUid\(int arg0\)',
    r'public int getUidForSharedUser\(java\.lang\.String arg0\)',
    r'private static String\[\] gmsPackagesForUid\(int uid\)',
    r'private static String\[\] packagesForUidWithGms\(int uid\)',
    r'private static String packageNameForUid\(int uid\)',
    r'public ApplicationInfo getApplicationInfo\(String packageName, long flags, int userId\)',
    r'private ApplicationInfo getApplicationInfo\(String packageName, long flags, int userId, PackageReadRoute route\)',
    r'private ApplicationInfo getApplicationInfoRouted\(String packageName, long flags, int userId, PackageReadRoute route\)',
    r'private static boolean localOrdinaryQuery\(PackageReadRoute route\)',
    r'private static ApplicationInfo boundApplicationInfo\(String packageName, long flags\)',
    r'private static ApplicationInfo redactApplicationDataDirs\(ApplicationInfo info, PackageReadRoute route\)',
    r'private static ApplicationInfo redactForeignApplicationDataDirs\(ApplicationInfo info, int callerUid, boolean d2, boolean m403\)',
    r'(?:private )?static PackageInfo redactPackageDataDirs\(PackageInfo info, PackageReadRoute route\)',
    r'private static ActivityInfo\[\] redactActivities\(ActivityInfo\[\] activities, ApplicationInfo view\)',
    r'public int getPackageUid\(String packageName, long flags, int userId\)',
    r'public ResolveInfo resolveIntent\(Intent intent, String resolvedType, long flags, int userId\)',
    r'public ParceledListSlice<ResolveInfo> queryIntentActivities\(Intent intent, String resolvedType,',
    r'private static ParceledListSlice<ResolveInfo> finishQueryIntentActivities\(',
    r'static String ohApplicationInfoJson\(String packageName\)',
    r'static String ohApplicationInfoJson\(String packageName,',
    r'static String ordinaryApplicationInfoJson\(String packageName,',
    r'public static D2Installation d2Installation\(int uid, String packageName\)',
    r'static D2Installation d2DiscoverInstallation\(String packageName\)',
    r'static boolean noPackageName\(String packageName\)',
    r'public java\.lang\.String getInstallerPackageName\(java\.lang\.String arg0\)',
    r'public android\.content\.pm\.InstallSourceInfo getInstallSourceInfo\(java\.lang\.String arg0, int arg1\)',
]
RESOLVER_METHODS = [
    r'public static String locateApk\(String pkgName\)',
    r'private static String locateApk\(String pkgName,',
    r'public static boolean canResolve\(String pkgName\)',
    r'static boolean canResolve\(String pkgName, PackageManagerAdapter\.PackageReadRoute route\)',
    r'private static String resolveBaseApkPath\(String codePath, String packageName\)',
    r'public static boolean targetsResolvable\(Intent intent\)',
    r'static boolean targetsResolvable\(Intent intent, PackageManagerAdapter\.PackageReadRoute route\)',
    r'static String targetPackage\(Intent intent\)',
    r'private static List<PackageParser\.Package> candidatePackages\(Intent intent,',
    r'public static List<ResolveInfo> queryActivities\(Intent intent, String resolvedType, long flags\)',
    r'static List<ResolveInfo> queryActivities\(Intent intent, String resolvedType, long flags,',
]
CONVERTER_METHODS = [
    r'public static String abilityNameToClassName\(String packageName, String abilityName\)',
    r'private static String mapAbilityToClassName\(String abilityName\)',
]
# real static fields of PackageManagerAdapter that run in the harness (the product host renamed PRODUCT_USERS)
ADAPTER_FIELDS = ['sUsers', 'sInstallSource', 'GMS_SHARED_USER', 'GMS_PACKAGE', 'GSF_PACKAGE']

NATIVE_DRIVER = r'''
#include <cstdint>
#include <cstdio>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>
#include "nlohmann/json.hpp"
#define LOGW(...) ((void)0)
#define LOGI(...) ((void)0)
#define LOGE(...) ((void)0)
namespace OHOS {
using ErrCode = int;
constexpr int32_t ERR_OK = 0;
constexpr int32_t ERR_BUNDLE_MANAGER_PERMISSION_DENIED = 8521226;
constexpr int32_t ERR_BUNDLE_MANAGER_INTERNAL_ERROR = 1;
namespace AppExecFwk {
enum AbilityInfoFlag {   // ability_info.h, pinned
    GET_ABILITY_INFO_DEFAULT = 0x00000000, GET_ABILITY_INFO_WITH_PERMISSION = 0x00000002,
    GET_ABILITY_INFO_WITH_APPLICATION = 0x00000004, GET_ABILITY_INFO_WITH_METADATA = 0x00000020,
    GET_ABILITY_INFO_SYSTEMAPP_ONLY = 0x00000080, GET_ABILITY_INFO_WITH_DISABLE = 0x00000100,
    GET_ABILITY_INFO_WITH_SKILL_URI = 0x00000200, GET_ABILITY_INFO_WITH_SKILL = 0x00000400,
    GET_ABILITY_INFO_EXCLUDE_EXT = 0x00020000, GET_ABILITY_INFO_WITH_FUSION = 0x00040000,
};
enum class GetBundleInfoFlag { GET_BUNDLE_INFO_WITH_APPLICATION = 0x00000001, GET_BUNDLE_INFO_WITH_SIGNATURE_INFO = 0x80 };
enum BundleFlag {   // bundle_info.h, pinned
    GET_BUNDLE_DEFAULT = 0x00000000, GET_BUNDLE_WITH_ABILITIES = 0x00000001,
    GET_BUNDLE_WITH_REQUESTED_PERMISSION = 0x00000010, GET_BUNDLE_WITH_EXTENSION_INFO = 0x00000020,
    GET_BUNDLE_WITH_SKILL = 0x00000800,
};
enum ApplicationFlag {   // application_info.h, pinned
    GET_BASIC_APPLICATION_INFO = 0x00000000, GET_APPLICATION_INFO_WITH_PERMISSION = 0x00000008,
    GET_APPLICATION_INFO_WITH_METADATA = 0x00000040, GET_APPLICATION_INFO_WITH_DISABLE = 0x00000200,
    GET_APPLICATION_INFO_WITH_CERTIFICATE_FINGERPRINT = 0x00000400,
};
enum class BundleType { APP, APP_ANDROID=10 };
struct ApplicationInfo { std::string bundleName, codePath, dataDir, nativeLibraryPath, cpuAbi, installSource; int uid = 0, appIndex=0; bool enabled=true;
    BundleType bundleType=BundleType::APP_ANDROID; uint64_t accessTokenId=0; };
struct BundleInfo { std::string name; ApplicationInfo applicationInfo; int uid = -1; int64_t installTime = 0, updateTime = 0; bool abilities = false, extensions = false; int appIndex=0, versionCode=2; struct { std::string fingerprint; } signatureInfo; };
struct AbilityInfo { std::string name, bundleName; };
struct ElementName {
    std::string device, bundle, ability;
    ElementName() = default;
    ElementName(const std::string& d, const std::string& b, const std::string& a) : device(d), bundle(b), ability(a) {}
};
}
namespace AAFwk {
struct Want {
    AppExecFwk::ElementName element; std::string action, uri, type; std::vector<std::string> entities;
    void SetElement(const AppExecFwk::ElementName& e) { element = e; }
    void SetAction(const std::string& a) { action = a; }
    void SetUri(const std::string& u) { uri = u; }
    void SetType(const std::string& t) { type = t; }
    void AddEntity(const std::string& e) { entities.push_back(e); }
};
}}
using OHOS::AppExecFwk::ApplicationInfo;
using OHOS::AppExecFwk::BundleInfo;
static uint32_t kernelToken = 0;
static int32_t kernelUid = 20010001, activeUser = 100;
static uint64_t GetSelfTokenID() {return kernelToken;}
// OH BMS as an app sees it (bundle_mgr_host_impl.cpp)
struct FakeBms {
    std::string selfName="com.example.app";int selfQueries=0,selfUid=20010001;bool selfError=false;
    bool tokenSelfSupported = true;
    int tokenSelfCalls = 0;
    int32_t GetBundleInfoForSelf(int32_t flags, BundleInfo& out);
    int publicStockSelfCalls = 0;
    std::vector<std::string> replies;
    int32_t ReadStockSelf(int32_t flags, BundleInfo& out) {
        ++selfQueries;
        if (selfError) return -1;
        auto rc = ReadInstalledRow(selfName, flags, out, selfUid / 200000);
        if (flags == 0x20000001) out.signatureInfo.fingerprint = "private signer";
        if (selfUid != 20010001) {
            out.uid = selfUid;
            out.applicationInfo.uid = selfUid;
        }
        return rc;
    }
    bool getBundleInfoPrivileged = false, getBundleInfoPermission = false, systemApp = false;
    int namedRequests = 0;
    std::map<std::string, int> installed;       // bundle -> uid
    std::map<std::string, uint32_t> appTokens;
    bool wrongTokenReply = false, selfRowClone = false, selfRowReadError = false, selfRowReady = true;
    bool storedRow = true;
    uint32_t storedTokenOverride = 0;
    int32_t forceSelfErrorWithRecord = 0;
    bool corruptSelfUidReply = false, corruptSelfAppUidReply = false, corruptSelfAppNameReply = false;
    bool loseKernelTokenAfterReply = false;
    int64_t storedUpdateTime = 2000;
    int storedReads = 0;
    std::set<std::string> appInfoFails;         // GetApplicationInfo fails, GetBundleInfo answers
    bool api9Untouched = false;                 // true with the record untouched (non-system API-9+ caller)
    bool qaTransactionFails = false;            // BundleMgrProxy: SendTransactCmd fails -> false
    int bi = 0, ai = 0, qa = 0;
    int64_t installedAt = 1000, updatedAt = 2000;
    bool wrongName = false, emptyCodePath = false, v9ErrorWithRecord = false, badAppUid = false, badAppName = false;
    int biUser = -1, biFlags = -1;
    int bulkFlags=0,bulkUser=0,bulkError=0,bulkBad=0;
    bool bulkEmpty=false,bulkMissingSelf=false,changeSelfAfterBulk=false;
    int32_t GetBundleInfosV9(int32_t flags,std::vector<BundleInfo>& out,int32_t user) {
        bulkFlags=flags;bulkUser=user;if(bulkEmpty)return 0;
        for(auto& i:installed){
            if(bulkMissingSelf && i.first=="self")continue;
            BundleInfo b;ReadInstalledRow(i.first,flags,b,user);
            b.applicationInfo.enabled=i.first!="disabled";
            if(i.first=="disabled"){
                if(bulkBad==1)b.name="";
                if(bulkBad==2)b.uid=-1;
                if(bulkBad==3){b.uid=20210002;b.applicationInfo.uid=b.uid;}
                if(bulkBad==4)b.applicationInfo.uid++;
                if(bulkBad==5)b.applicationInfo.bundleName="other";
                if(bulkBad==6)b.applicationInfo.bundleType=OHOS::AppExecFwk::BundleType::APP;
                if(bulkBad==7)b.appIndex=1;
                if(bulkBad==8)b.applicationInfo.appIndex=1;
                if(bulkBad==9)b.applicationInfo.accessTokenId=999;
                if(bulkBad==10)b.installTime=0;
                if(bulkBad==11)b.updateTime=0;
                if(bulkBad==12)b.applicationInfo.codePath="";
            }
            out.push_back(b);
        }
        if(changeSelfAfterBulk)updatedAt++;
        return bulkError;
    }
    OHOS::AAFwk::Want lastWant;
    int32_t lastFlags = -1;
    bool GetBundleInfo(const std::string& n, int32_t f, BundleInfo& out, int32_t user) {
        biUser = user; biFlags = f; bi++; if (api9Untouched) return true;
        auto it = installed.find(n); if (it == installed.end()) return false;
        out.name = wrongName ? "another.package" : n; out.applicationInfo.bundleName = n; out.applicationInfo.uid = it->second;
        out.uid = it->second; out.installTime = installedAt; out.updateTime = updatedAt;
        out.applicationInfo.codePath = emptyCodePath ? "" : "/committed/owner";
        out.abilities = (f & 0x1) != 0;     // BundleFlag::GET_BUNDLE_WITH_ABILITIES
        out.extensions = (f & 0x20) != 0;   // BundleFlag::GET_BUNDLE_WITH_EXTENSION_INFO
        return true;
    }
    int32_t GetBundleInfoV9(const std::string& n, int32_t f, BundleInfo& out, int32_t user);
    int32_t ReadInstalledRow(const std::string& n, int32_t f, BundleInfo& out, int32_t user) {
        bool ok = GetBundleInfo(n, 0, out, user); biFlags = f;
        if ((f & 0x1) == 0) out.applicationInfo = ApplicationInfo();
        if (badAppUid) out.applicationInfo.uid = out.uid + 1;
        if (badAppName) out.applicationInfo.bundleName = "wrong.owner";
        if (appTokens.count(n)) out.applicationInfo.accessTokenId = appTokens.at(n);
        out.signatureInfo.fingerprint = (f & 0x80) ? "private signer" : "";
        return !ok || v9ErrorWithRecord ? -1 : OHOS::ERR_OK;
    }
    bool GetApplicationInfo(const std::string& n, int32_t, int32_t, ApplicationInfo& out) {
        ai++; if (api9Untouched) return true;
        auto it = installed.find(n); if (it == installed.end() || appInfoFails.count(n)) return false;
        out.bundleName = n; out.uid = it->second; return true;
    }
    bool QueryAbilityInfos(const OHOS::AAFwk::Want& w, int32_t f, int32_t, std::vector<OHOS::AppExecFwk::AbilityInfo>& out) {
        qa++; lastWant = w; lastFlags = f;
        if (qaTransactionFails) return false;
        if (api9Untouched) return true;
        if (!w.element.bundle.empty() && installed.count(w.element.bundle)) {
            out.push_back({w.element.ability.empty() ? std::string("ViewAbility") : w.element.ability, w.element.bundle});
        }
        return !out.empty();
    }
};

namespace OHOS::AppExecFwk {
#define OH_ADAPTER_ANDROID 1
#define HITRACE_METER_NAME_EX(...) ((void)0)
#define HITRACE_METER_NAME(...) ((void)0)
#define APP_LOGE(...) ((void)0)
#define LOG_D(...) ((void)0)
#define LOG_W(...) ((void)0)
#define LOG_E(...) ((void)0)
constexpr auto FUNCTION_GET_BUNDLE_INFO_FOR_SELF = "";
constexpr auto FUNCTION_GET_BUNDLE_INFO_V9 = "";
constexpr int64_t ONE_DAY = 86400;
struct XCollieHelper { static int32_t SetRecoveryTimer(const char*) {return 1;} static void CancelTimer(int32_t) {} };
template<class F> struct ScopeGuard { explicit ScopeGuard(F) {} };
struct Constants {
    static constexpr int32_t BASE_USER_RANGE = 200000;
    static constexpr int PERMISSION_GET_BUNDLE_INFO_PRIVILEGED = 1;
    static constexpr int PERMISSION_GET_BUNDLE_INFO = 2;
};
struct IPCSkeleton {
    static int32_t GetCallingUid() {return kernelUid;}
    static uint32_t GetCallingTokenID() {return kernelToken;}
};
struct InnerBundleUserInfo {
    struct { int32_t userId=100; } bundleUserInfo;
    int32_t uid=20010001;
    uint32_t accessTokenId=92;
    int64_t installTime=1000, updateTime=2000;
};
struct InnerBundleInfo {
    InnerBundleUserInfo user;
    bool GetInnerBundleUserInfo(int32_t id, InnerBundleUserInfo& out) const {
        out=user;
        return id==out.bundleUserInfo.userId;
    }
    uint32_t GetVersionCode() const { return 2; }
    BundleType GetApplicationBundleType() const { return BundleType::APP_ANDROID; }
    ApplicationInfo GetBaseApplicationInfo() const {
        ApplicationInfo app;
        app.codePath="/committed/owner";
        return app;
    }
};
struct FixtureDataMgr {
    FakeBms *bms;
    FixtureDataMgr *GetDataStorage() { return this; }
    bool ReadStoredBundle(const std::string& name, InnerBundleInfo& out) {
        ++bms->storedReads;
        out.user.updateTime = bms->storedUpdateTime;
        out.user.accessTokenId = bms->storedTokenOverride ? bms->storedTokenOverride :
            (name == "com.google.android.gsf" ? 92 : 91);
        return bms->storedRow && bms->installed.count(name);
    }
    int32_t GetNameForUid(int32_t, std::string& name) {
        name = bms->selfName;
        return bms->selfError ? -1 : 0;
    }
    int32_t GetBundleInfoForSelf(int32_t flags, BundleInfo& out) { return bms->ReadStockSelf(flags,out); }
    int32_t GetBundleInfoV9(const std::string& name, int32_t flags, BundleInfo& out, int32_t user) {
        if (!bms->selfRowReady || bms->selfRowReadError) return -1;
        auto rc=bms->ReadInstalledRow(name,flags,out,user);
        out.signatureInfo.fingerprint="private signer";
        out.applicationInfo.dataDir="/installed/data";
        out.applicationInfo.nativeLibraryPath="/installed/lib";
        out.applicationInfo.cpuAbi="arm64";
        out.applicationInfo.installSource="com.android.vending";
        if (bms->selfRowClone) out.appIndex=1;
        return rc;
    }
};
using BundleDataMgr = FixtureDataMgr;
using ErrCode = int32_t;
constexpr auto ERR_BUNDLE_MANAGER_INTERNAL_ERROR = -1;
struct QueryEventInfo {};
struct BmsExtensionClient {
    ErrCode GetBundleInfo(const std::string&, int32_t, BundleInfo&, int32_t, bool) {
        return ERR_BUNDLE_MANAGER_INTERNAL_ERROR;
    }
};
static FakeBms *activeBms = nullptr;
struct BundleMgrService {
    FixtureDataMgr mgr;
    FixtureDataMgr *GetDataMgr() {mgr.bms = activeBms; return &mgr;}
};
template<class T> struct DelayedSingleton {
    static T *GetInstance() { static T instance; return &instance; }
};
struct BundlePermissionMgr {
    static bool IsBundleSelfCalling(const std::string& name);
    static bool VerifyCallingPermissionForAll(int permission) {
        return permission == Constants::PERMISSION_GET_BUNDLE_INFO_PRIVILEGED
            ? activeBms->getBundleInfoPrivileged : activeBms->getBundleInfoPermission;
    }
    static bool IsSystemApp() { return activeBms->systemApp; }
};
struct BundleMgrHostImpl {
    FixtureDataMgr manager;
    FixtureDataMgr *GetDataMgrFromService() { return &manager; }
    ErrCode GetBundleInfoForSelf(int32_t flags, BundleInfo& out);
    ErrCode GetBundleInfoV9(const std::string& name, int32_t flags, BundleInfo& out, int32_t user);
    QueryEventInfo PrepareQueryEvent(ErrCode, const std::string&, const std::string&, int, int, int, int=0) {return {};}
    void SendQueryBundleInfoEvent(const QueryEventInfo&, int64_t, bool) {}
};
%s
} // namespace OHOS::AppExecFwk

int32_t FakeBms::GetBundleInfoForSelf(int32_t flags, BundleInfo& out) {
    if (flags == 0x20000001) {
        ++tokenSelfCalls;
        if (!tokenSelfSupported) return ReadStockSelf(flags, out);
    } else {
        ++publicStockSelfCalls;
    }
    OHOS::AppExecFwk::activeBms = this;
    OHOS::AppExecFwk::BundleMgrHostImpl host{{this}};
    auto rc = host.GetBundleInfoForSelf(flags, out);
    if (rc == OHOS::ERR_OK) {
        replies.push_back(out.name);
        if (wrongTokenReply) ++out.applicationInfo.accessTokenId;
        if (corruptSelfUidReply) {
            ++out.uid;
            ++out.applicationInfo.uid;
        }
        if (loseKernelTokenAfterReply) {
            kernelToken = 0;
            out.applicationInfo.accessTokenId = 0;
        }
        if (corruptSelfAppUidReply) ++out.applicationInfo.uid;
        if (corruptSelfAppNameReply) out.applicationInfo.bundleName = "wrong.owner";
        if (forceSelfErrorWithRecord) rc = forceSelfErrorWithRecord;
    }
    return rc;
}

int32_t FakeBms::GetBundleInfoV9(const std::string& n, int32_t f, BundleInfo& out, int32_t user) {
    ++namedRequests;
    OHOS::AppExecFwk::activeBms = this;
    OHOS::AppExecFwk::BundleMgrHostImpl host{{this}};
    const auto rc = host.GetBundleInfoV9(n, f, out, user);
    if (rc == OHOS::ERR_OK) replies.push_back(out.name);
    return rc;
}

static std::map<std::string, std::string> g_cache;
static std::string InfoCacheKey(const char* k, const std::string& b, int32_t f) { return std::string(k) + "|" + b + "|" + std::to_string(f); }
static bool InfoCacheGet(const std::string& key, std::string* out) {
    auto it = g_cache.find(key); if (it == g_cache.end()) return false; *out = it->second; return true;
}
static void InfoCachePut(const std::string& key, const char*, const std::string&, const std::string& v) { g_cache[key] = v; }
static bool InfoCacheLastPutInvalidated() { return false; }
%s
static int32_t ActiveUserId() {return activeUser;}
static uint32_t getuid() {return kernelUid;}
static std::string BundleInfoToJson(const BundleInfo& b) {
    return "{\"bundle\":\"" + b.name + "\"" + (b.abilities ? ",\"abilities\":1" : "") + (b.extensions ? ",\"extensions\":1" : "") + "}";
}
static std::string ApplicationInfoOnlyToJson(const ApplicationInfo& a) { return "{\"app\":\"" + a.bundleName + "\"}"; }
static std::string AbilityInfoToJson(const OHOS::AppExecFwk::AbilityInfo& a) {
    return "{\"name\":\"" + a.name + "\",\"bundleName\":\"" + a.bundleName + "\"}";
}
%s
struct OHBundleMgrClient {
    FakeBms* bundleMgr_ = nullptr;
    bool up = true;
    bool connect() { return up; }
    std::string getBundleInfo(const std::string& bundleName, int32_t flags);
    bool readCommittedSelf(BundleInfo& info);
    std::string getCommittedInstallation(const std::string& bundleName = {});
    std::string getAndroidCatalogue(const std::string& selfPackage);
    std::string getApplicationInfo(const std::string& bundleName, int32_t flags);
    std::string queryAbilityInfos(const std::string& wantJson, int32_t flags);
};
%s
static int n = 0, fails = 0;
static void check(bool ok, const char* what) { n++; if (!ok) { fails++; std::printf("FAIL  %%s\n", what); } }
int main() {
    FakeBms bms; OHBundleMgrClient c; c.bundleMgr_ = &bms;
    bms.installed["com.example.app"] = 20010050;
    bms.installed["com.example.flagged"] = 20010070;
    bms.installed["com.example.oh"] = 20010060;
    bms.appInfoFails.insert("com.example.flagged");
    // absent: no record, for every name -- the bring-up HelloWorld names included
    for (const char* name : {"com.example.absent", "com.example.helloworld", "com.example.HelloWorld"}) {
        check(c.getBundleInfo(name, 0).empty(), "getBundleInfo(absent) is empty");
        check(c.getApplicationInfo(name, 0).empty(), "getApplicationInfo(absent) is empty");
    }
    // present
    check(c.getBundleInfo("com.example.app", 0) == "{\"bundle\":\"com.example.app\"}", "getBundleInfo(present)");
    check(c.getApplicationInfo("com.example.app", 0) == "{\"app\":\"com.example.app\"}", "getApplicationInfo(present)");
    // New committed identity route uses the same real method body, bypassing the primed ordinary cache.
    bms.installed["com.example.app"]=20010001;
    int identityBefore = bms.bi;
    auto identity = nlohmann::json::parse(c.getCommittedInstallation("com.example.app"));
    check(identity.value("uid", -1) == 20010001 && identity.value("installTime", int64_t(-1)) == 1000
            && identity.value("updateTime", int64_t(-1)) == 2000
            && identity.value("codePath", std::string()) == "/committed/owner", "committed identity exact fields");
    check(bms.bi == identityBefore + 1 && bms.biUser == 100 && bms.biFlags == 0x81 && bms.namedRequests == 0,
          "committed identity reads a fresh targetless BMS row with APPLICATION and SIGNATURE_INFO");
    bms.installed["com.example.app"] = 20010001; bms.updatedAt = 2001;
    identity = nlohmann::json::parse(c.getCommittedInstallation("com.example.app"));
    check(identity.value("uid", -1) == 20010001 && identity.value("updateTime", int64_t(-1)) == 2001,
            "committed identity cannot reuse cached owner or generation");
    check(bms.bi == identityBefore + 2, "committed identity refreshes twice");
    bms.v9ErrorWithRecord = true; check(c.getCommittedInstallation("com.example.app").empty(), "V9 error wins over populated fields"); bms.v9ErrorWithRecord = false;
    bms.badAppUid = true; check(c.getCommittedInstallation("com.example.app").empty(), "inconsistent application uid unknown"); bms.badAppUid = false;
    bms.badAppName = true; check(c.getCommittedInstallation("com.example.app").empty(), "inconsistent application owner unknown"); bms.badAppName = false;
    bms.api9Untouched = true; check(c.getCommittedInstallation("com.example.app").empty(), "committed untouched record unknown");
    bms.api9Untouched = false; bms.wrongName = true;
    check(c.getCommittedInstallation("com.example.app").empty(), "committed wrong name unknown"); bms.wrongName = false;
    bms.installed["com.example.app"] = -1;
    bms.selfUid = kernelUid = -1;
    activeUser = 0;
    check(c.getCommittedInstallation("com.example.app").empty(), "committed invalid uid unknown");
    bms.selfUid = kernelUid = 20010001;
    activeUser = 100;
    bms.installed["com.example.app"] = 20010001; bms.installedAt = 0;
    check(c.getCommittedInstallation("com.example.app").empty(), "committed missing install time unknown");
    bms.installedAt = 1000; bms.updatedAt = 999;
    check(c.getCommittedInstallation("com.example.app").empty(), "committed inconsistent update time unknown");
    bms.updatedAt = 2000; bms.emptyCodePath = true;
    check(c.getCommittedInstallation("com.example.app").empty(), "committed missing codePath unknown"); bms.emptyCodePath = false;
    bms.selfUid = 20010002;
    const int beforeBadSelf = bms.namedRequests;
    check(c.getCommittedInstallation("com.example.app").empty() && bms.namedRequests == beforeBadSelf,
          "self proof must match actual kernel UID before querying even a matching target");
    bms.selfUid = 20010001;
    bms.installed["foreign"] = 20010001;
    const int beforeForeignNamed = bms.namedRequests;
    check(c.getCommittedInstallation("foreign").empty()&&bms.namedRequests==beforeForeignNamed,
          "foreign singular metadata rejected before any target query even for same UID");
    bms.selfError = true;
    check(c.getCommittedInstallation("com.example.app").empty() && bms.namedRequests == beforeForeignNamed,
          "unproved self fails before target query");
    bms.selfError = false;
    bms.corruptSelfUidReply = true;
    check(c.getCommittedInstallation("com.example.app").empty(), "bridge rejects incorrect authenticated reply UID");
    bms.corruptSelfUidReply = false;
    bms.corruptSelfAppUidReply = true;
    check(c.getCommittedInstallation("com.example.app").empty(), "bridge rejects inconsistent authenticated application UID");
    bms.corruptSelfAppUidReply = false;
    bms.corruptSelfAppNameReply = true;
    check(c.getCommittedInstallation("com.example.app").empty(), "bridge rejects inconsistent authenticated application name");
    bms.corruptSelfAppNameReply = false;
    bms.forceSelfErrorWithRecord = -1;
    check(c.getCommittedInstallation("com.example.app").empty(), "bridge rejects a transport error even with populated self");
    bms.forceSelfErrorWithRecord = 0;
    c.up = false; check(c.getCommittedInstallation("com.example.app").empty(), "committed failed IPC unknown"); c.up = true;
    check(c.getBundleInfo("com.example.app", 0) == "{\"bundle\":\"com.example.app\"}", "ordinary cache answer unchanged");
    {
        const std::string gms = "com.google.android.gms", gsf = "com.google.android.gsf";
        FakeBms shared;
        shared.selfName = gms;  // OH's single UID slot picks the GMS name for both processes.
        shared.installed = {{gms, 20010001}, {gsf, 20010001}};
        shared.appTokens = {{gms, 91}, {gsf, 92}};
        OHBundleMgrClient own;
        own.bundleMgr_ = &shared;
        kernelToken = 92;
        shared.getBundleInfoPermission = true;  // Insufficient for an APL_NORMAL non-system APK.
        BundleInfo denied;
        check(shared.GetBundleInfoV9(gms, 1, denied, 100) == OHOS::ERR_BUNDLE_MANAGER_PERMISSION_DENIED
                && denied.name.empty() && denied.applicationInfo.bundleName.empty() && shared.replies.empty()
                && shared.bi == 1,
              "ordinary V9 denies the UID-indexed sibling before output");
        check(shared.GetBundleInfoForSelf(1, denied) == OHOS::ERR_BUNDLE_MANAGER_PERMISSION_DENIED
                && denied.name.empty() && denied.applicationInfo.bundleName.empty() && shared.replies.empty(),
              "stock self denies the UID-indexed sibling before output");
        check(shared.GetBundleInfoForSelf(0, denied) == OHOS::ERR_BUNDLE_MANAGER_PERMISSION_DENIED
                && denied.name.empty() && denied.uid == -1 && shared.replies.empty(),
              "stock self without the application flag still denies the sibling before output");
        shared.getBundleInfoPrivileged = true;
        check(shared.GetBundleInfoV9(gms, 0, denied, 100) == OHOS::ERR_BUNDLE_MANAGER_PERMISSION_DENIED
                && denied.name.empty() && denied.applicationInfo.bundleName.empty() && shared.replies.empty(),
              "V9 output guard denies the sibling even after an explicit permission path");
        shared.getBundleInfoPrivileged = false;
        BundleInfo allowed;
        check(shared.GetBundleInfoV9(gsf, 1, allowed, 100) == OHOS::ERR_OK && allowed.name == gsf,
                "ordinary GSF V9 authenticates its own committed row despite the UID index");
        const auto gsfMetadata = own.getCommittedInstallation(gsf);
        check(!gsfMetadata.empty() && nlohmann::json::parse(gsfMetadata)["name"] == gsf,
              "GSF self returns committed row despite GMS canonical UID name");
        if (!gsfMetadata.empty()) {
            auto reply=nlohmann::json::parse(gsfMetadata);
            check(reply.size()==8 && reply["fingerprint"]=="private signer" && reply["applicationInfo"].size()==8 &&
                    reply["applicationInfo"]["dataDir"]=="/installed/data" &&
                    reply["applicationInfo"]["nativeLibraryPath"]=="/installed/lib" &&
                    reply["applicationInfo"]["cpuAbi"]=="arm64" &&
                    reply["applicationInfo"]["codePath"]=="/committed/owner" &&
                    reply["applicationInfo"]["bundleType"]==10 &&
                    reply["applicationInfo"]["installSource"]=="com.android.vending" &&
                    !reply["applicationInfo"].contains("accessTokenId"),
                    "self reply projects bind metadata without returning the token to Java");
            std::printf("GSF_BIND_METADATA %%s\n", gsfMetadata.c_str());
        }
        const int beforeSiblingNamed = shared.namedRequests;
        const int beforeStockSelf = shared.publicStockSelfCalls;
        const auto beforeSiblingReplies = shared.replies.size();
        check(own.getCommittedInstallation(gms).empty() && shared.namedRequests == beforeSiblingNamed
                && shared.publicStockSelfCalls == beforeStockSelf
                && shared.replies.size() == beforeSiblingReplies + 1 && shared.replies.back() == gsf,
              "GSF foreign attempt exchanges only the targetless request and receives zero sibling records");
        check(own.getCommittedInstallation() == gsfMetadata && shared.replies.back() == gsf,
              "startup authentication without a package parameter returns the GSF row");
        std::printf("GSF_WIRE_ONLY_SELF public_self_delta=%%d named_delta=%%d record=%%s\n",
                shared.publicStockSelfCalls - beforeStockSelf, shared.namedRequests - beforeSiblingNamed,
                shared.replies.back().c_str());
        BundleInfo wire;
        check(shared.GetBundleInfoForSelf(0x20000001,wire)==OHOS::ERR_OK &&
                wire.appIndex == -1 && wire.signatureInfo.fingerprint=="private signer"
                && wire.applicationInfo.accessTokenId == 92,
                "privileged service projects only the token-bound GSF row");
        shared.wrongTokenReply=true;
        check(own.getCommittedInstallation(gsf).empty(), "bridge rejects bad token even in the self reply");
        shared.wrongTokenReply = false;
        shared.loseKernelTokenAfterReply = true;
        check(own.getCommittedInstallation(gsf).empty(), "bridge rejects a zero local token and zero reply token");
        shared.loseKernelTokenAfterReply = false;
        kernelToken = 92;
        shared.tokenSelfSupported = false;
        check(own.getCommittedInstallation(gsf).empty(), "stock BMS cannot substitute the indexed sibling");
        shared.tokenSelfSupported=true;
        kernelToken = 93;
        const int rejectedStoredReads = shared.storedReads;
        wire = BundleInfo{};
        check(shared.GetBundleInfoForSelf(0x20000001, wire) == OHOS::ERR_BUNDLE_MANAGER_PERMISSION_DENIED
                && shared.storedReads == rejectedStoredReads && wire.name.empty(),
                "BMS rejects a nonmember token before storage or wire output");
        shared.installed.erase(gms);
        shared.storedTokenOverride = kernelToken;
        check(shared.GetBundleInfoForSelf(0x20000001, wire) == OHOS::ERR_BUNDLE_MANAGER_PERMISSION_DENIED && wire.name.empty(),
                "persisted token cannot replace missing live token ownership");
        shared.storedTokenOverride = 0;
        shared.installed[gms] = 20010001;
        kernelToken = 91;
        shared.selfName = gsf;
        check(!own.getCommittedInstallation(gms).empty() && own.getCommittedInstallation(gsf).empty(),
              "GMS remains allowed only its own shared-UID row under the opposite index");
        shared.selfName = gms;
        const int authorizedStoredReads = shared.storedReads;
        kernelToken = shared.selfUid;  // OH BinderInvoker's missing-token fallback.
        shared.appTokens[gsf] = kernelToken;
        shared.storedTokenOverride = kernelToken;
        check(shared.GetBundleInfoForSelf(0x20000001,wire)==OHOS::ERR_BUNDLE_MANAGER_PERMISSION_DENIED
                && shared.storedReads==authorizedStoredReads,
                "UID fallback is not a kernel token");
        kernelToken = 92;
        shared.appTokens[gsf] = kernelToken;
        shared.storedTokenOverride = 0;
        shared.selfRowReady = false;
        check(own.getCommittedInstallation(gsf).empty(), "uncommitted install cannot prepare the bind");
        shared.selfRowReady=true;
        shared.storedRow=false;
        check(own.getCommittedInstallation(gsf).empty(), "RAM install without a successful RDB write is denied");
        shared.storedRow=true;
        shared.updatedAt=3000;
        check(own.getCommittedInstallation(gsf).empty(), "RAM update newer than the committed RDB row is denied");
        shared.storedUpdateTime=3000;
        const auto updated=own.getCommittedInstallation(gsf);
        check(!updated.empty() && nlohmann::json::parse(updated)["updateTime"]==3000,
                "matching committed update is read fresh with its new generation");
        shared.updatedAt=2000;
        shared.storedUpdateTime=2000;
        shared.selfRowClone=true;
        check(own.getCommittedInstallation(gsf).empty(), "a clone is not the installed primary self");
        shared.selfRowClone=false;
        shared.selfRowReadError=true;
        check(own.getCommittedInstallation(gsf).empty(), "unreadable BMS self remains UNKNOWN");
        shared.selfRowReadError=false;
        shared.installed[gsf] = 20010002;
        check(own.getCommittedInstallation(gsf).empty(), "matching token cannot substitute for UID membership");
        shared.installed[gsf] = 20010001;
        shared.selfName = gsf;
        BundleInfo publicOwn;
        check(shared.GetBundleInfoForSelf(0, publicOwn) == OHOS::ERR_OK
                && publicOwn.name == gsf && publicOwn.applicationInfo.bundleName.empty(),
              "stock self with the actual token keeps the original no-application reply shape");
        BundleInfo ramOnly;
        shared.storedRow = false;
        check(shared.GetBundleInfoV9(gsf, 1, ramOnly, 100) == OHOS::ERR_BUNDLE_MANAGER_PERMISSION_DENIED
                && ramOnly.name.empty() && ramOnly.applicationInfo.bundleName.empty(),
                "UID-indexed GSF V9 emits no RAM row without a successful RDB write");
        const int indexedNamed = shared.namedRequests;
        const int indexedReads = shared.storedReads;
        const int indexedSelfCalls = shared.tokenSelfCalls;
        check(own.getCommittedInstallation(gsf).empty() && shared.namedRequests == indexedNamed
                && shared.storedReads == indexedReads + 1 && shared.tokenSelfCalls == indexedSelfCalls + 1,
                "UID-indexed GSF RAM-only rejects via persisted self without a named query");
        shared.tokenSelfSupported = false;
        check(own.getCommittedInstallation(gsf).empty() && shared.namedRequests == indexedNamed,
                "stock BMS self lacks the private proof tag even with a valid RAM row");
        shared.tokenSelfSupported = true;
        shared.storedRow = true;
        ++shared.updatedAt;
        check(own.getCommittedInstallation(gsf).empty() && shared.namedRequests == indexedNamed,
                "UID-indexed GSF refuses stale persisted generation");
        shared.storedUpdateTime = shared.updatedAt;
        check(own.getCommittedInstallation(gsf) != "" && shared.namedRequests == indexedNamed,
                "UID-indexed GSF returns a matching committed generation without a named query");
        shared.selfName = gms;
        shared.v9ErrorWithRecord = true;
        check(own.getCommittedInstallation(gsf).empty() && shared.namedRequests == indexedNamed,
                "read error within fixed GSF self has no V9 fallback");
        BundleInfo failedV9;
        // Let the call reach the real V9 output guard without granting a sibling reply.
        shared.getBundleInfoPrivileged = true;
        check(shared.GetBundleInfoV9(gsf, 1, failedV9, 100) != OHOS::ERR_OK && failedV9.name.empty(),
                "V9 materialization error with populated local record has no wire output");
        shared.getBundleInfoPrivileged = false;
        shared.v9ErrorWithRecord = false;
        kernelToken = 0;
        shared.appTokens[gms] = 0;
        check(own.getCommittedInstallation(gms).empty(), "zero kernel token cannot prove even the UID-indexed row");
    }

    {
        FakeBms bulk;bulk.selfName="self"; OHBundleMgrClient client; client.bundleMgr_=&bulk;
        bulk.installed["self"]=20010001;bulk.installed["disabled"]=20010002;
        bulk.installed["foreign"] = 20010001;
        const int beforeForeignCatalogue = bulk.namedRequests;
        check(client.getAndroidCatalogue("foreign").empty() && bulk.namedRequests == beforeForeignCatalogue
                && bulk.bulkFlags == 0, "catalogue foreign input cannot trigger named or bulk queries");
        bulk.installed.erase("foreign");
        auto valid=client.getAndroidCatalogue("self");
        auto parsed=nlohmann::json::parse(valid);
        check(parsed["status"]=="COMPLETE_CATALOGUE" && parsed["packages"].size()==2,"catalogue complete envelope");
        check(bulk.bulkFlags==0x81 && bulk.bulkUser==100,"catalogue V9 exact flags and OS user");
        check(parsed["packages"][0]["enabled"]==false,"disabled record preserved in client");
        bulk.bulkError=-66;check(client.getAndroidCatalogue("self").empty(),"catalogue error UNKNOWN");bulk.bulkError=0;
        bulk.bulkEmpty=true;check(client.getAndroidCatalogue("self").empty(),"catalogue empty UNKNOWN");bulk.bulkEmpty=false;
        bulk.bulkMissingSelf=true;check(client.getAndroidCatalogue("self").empty(),"catalogue missing self UNKNOWN");bulk.bulkMissingSelf=false;
        for(int mode=1;mode<=12;mode++) {bulk.bulkBad=mode;check(client.getAndroidCatalogue("self").empty(),"invalid catalogue row UNKNOWN");}
        bulk.bulkBad=0;bulk.changeSelfAfterBulk=true;
        check(client.getAndroidCatalogue("self").empty(),"catalogue caller changed during query UNKNOWN");bulk.changeSelfAfterBulk=false;
        bulk.installed["self"]=20010003;check(client.getAndroidCatalogue("self").empty(),"catalogue not kernel UID UNKNOWN");
        client.up=false;check(client.getAndroidCatalogue("self").empty(),"catalogue connection UNKNOWN");
    }
    // components asked for come with the record
    check(c.getBundleInfo("com.example.oh", 0x1) == "{\"bundle\":\"com.example.oh\",\"abilities\":1}", "GET_ACTIVITIES: abilities");
    check(c.getBundleInfo("com.example.oh", 0x4) == "{\"bundle\":\"com.example.oh\",\"abilities\":1,\"extensions\":1}",
          "GET_SERVICES: abilities and extensions");
    // GetApplicationInfo fails for an installed bundle: the GetBundleInfo fallback serves BMS's own record
    check(c.getApplicationInfo("com.example.flagged", 0) == "{\"bundle\":\"com.example.flagged\"}", "fallback serves an installed bundle");
    // an absent answer is BMS's answer: cached, no second IPC
    int before = bms.bi + bms.ai;
    check(c.getApplicationInfo("com.example.absent", 0).empty() && bms.bi + bms.ai == before, "absent answer cached");
    // true with an untouched record (API-9+ non-system caller) is no record, installed or not
    bms.api9Untouched = true;
    check(c.getBundleInfo("com.example.oh", 0x80).empty(), "untouched BundleInfo of an installed bundle: no record");
    check(c.getApplicationInfo("com.example.oh", 0x80).empty(), "untouched ApplicationInfo of an installed bundle: no record");
    check(c.getBundleInfo("com.example.gone", 0x80).empty(), "untouched BundleInfo of an absent bundle: no record");
    check(c.getApplicationInfo("com.example.gone", 0x80).empty(), "untouched ApplicationInfo of an absent bundle: no record");
    bms.api9Untouched = false;
    // a connect failure is not an answer: empty, uncached, the next query asks BMS
    c.up = false;
    check(c.getBundleInfo("com.example.late", 0).empty(), "connect failure: empty");
    check(c.getApplicationInfo("com.example.late", 0).empty(), "connect failure (application info): empty");
    c.up = true;
    bms.installed["com.example.late"] = 20010080;
    check(c.getBundleInfo("com.example.late", 0) == "{\"bundle\":\"com.example.late\"}", "connect failure was not cached (bundle info)");
    check(c.getApplicationInfo("com.example.late", 0) == "{\"app\":\"com.example.late\"}", "connect failure was not cached (application info)");
    // the Want: a bundle name alone is a bundle-scoped element (implicit query in that bundle)
    std::string r = c.queryAbilityInfos("{\"bundleName\":\"com.example.oh\",\"action\":\"ohos.want.action.viewData\"}", 0);
    check(bms.lastWant.element.bundle == "com.example.oh" && bms.lastWant.element.ability.empty(), "bundle-only Want scoped to the bundle");
    check(bms.lastWant.action == "ohos.want.action.viewData", "scoped Want keeps its action");
    check(r.find("com.example.oh") != std::string::npos, "scoped query answers that bundle");
    c.queryAbilityInfos("{\"bundleName\":\"com.example.oh\",\"abilityName\":\"Main\"}", 0);
    check(bms.lastWant.element.bundle == "com.example.oh" && bms.lastWant.element.ability == "Main", "explicit Want");
    c.queryAbilityInfos("{\"action\":\"ohos.want.action.viewData\"}", 0);
    check(bms.lastWant.element.bundle.empty(), "implicit Want: no bundle");
    // BMS's false (nothing matched, a refusal, or a failed transaction: the bool cannot tell them apart) is no answer:
    // "", never cached; a true is the answer and is cached, also with no ability (a non-system API-9+ caller).
    int q = bms.qa;
    check(c.queryAbilityInfos("{\"bundleName\":\"com.example.absent\",\"action\":\"x\"}", 0).empty(), "scoped to an absent bundle: no answer");
    check(c.queryAbilityInfos("{\"bundleName\":\"com.example.absent\",\"action\":\"x\"}", 0).empty() && bms.qa == q + 2,
          "BMS's false not cached");
    const std::string fq = "{\"bundleName\":\"com.example.oh\",\"action\":\"failing\"}";
    bms.qaTransactionFails = true;
    check(c.queryAbilityInfos(fq, 0).empty(), "failed transaction: no answer");
    bms.qaTransactionFails = false;
    q = bms.qa;
    check(c.queryAbilityInfos(fq, 0).find("com.example.oh") != std::string::npos && bms.qa == q + 1,
          "failed transaction not cached: the next query asks BMS");
    check(c.queryAbilityInfos(fq, 0).find("com.example.oh") != std::string::npos && bms.qa == q + 1, "an answer is cached");
    c.up = false;
    const std::string cq = "{\"bundleName\":\"com.example.oh\",\"action\":\"connecting\"}";
    check(c.queryAbilityInfos(cq, 0).empty(), "ability query, connect failure: no answer");
    c.up = true;
    q = bms.qa;
    check(c.queryAbilityInfos(cq, 0).find("com.example.oh") != std::string::npos && bms.qa == q + 1,
          "ability query, connect failure not cached");
    bms.api9Untouched = true;
    const std::string uq = "{\"action\":\"untouched\"}";
    check(c.queryAbilityInfos(uq, 0) == "[]", "true with no ability: the answer []");
    q = bms.qa;
    check(c.queryAbilityInfos(uq, 0) == "[]" && bms.qa == q, "true with no ability: cached");
    bms.api9Untouched = false;
    // Android flags -> OH AbilityInfoFlag: never the raw bits
    struct { int32_t android, oh; const char* what; } flagCases[] = {
        {0x00000080, OHOS::AppExecFwk::GET_ABILITY_INFO_WITH_METADATA, "GET_META_DATA -> WITH_METADATA (not SYSTEMAPP_ONLY)"},
        {0x00000200, OHOS::AppExecFwk::GET_ABILITY_INFO_WITH_DISABLE | OHOS::AppExecFwk::GET_APPLICATION_INFO_WITH_DISABLE,
         "MATCH_DISABLED_COMPONENTS -> the ability and the application disable bits"},
        {0x00100000, OHOS::AppExecFwk::GET_ABILITY_INFO_SYSTEMAPP_ONLY, "MATCH_SYSTEM_ONLY -> SYSTEMAPP_ONLY"},
        {0x00000080 | 0x00000200, 0x20 | 0x100 | 0x200, "GET_META_DATA | MATCH_DISABLED_COMPONENTS"},
        {0x00040000 | 0x00080000 | 0x00000400 | 0x00000040 | 0x00010000, 0,
         "MATCH_DIRECT_BOOT_*, GET_SHARED_LIBRARY_FILES, GET_RESOLVED_FILTER, MATCH_DEFAULT_ONLY: nothing"},
        {0, 0, "no flags"},
    };
    int i = 0;
    for (const auto& fc : flagCases) {
        c.queryAbilityInfos("{\"bundleName\":\"com.example.oh\",\"action\":\"f" + std::to_string(i++) + "\"}", fc.android);
        check(bms.lastFlags == fc.oh, fc.what);
    }
    std::printf("native passed=%%d failed=%%d\n", n - fails, fails);
    return fails ? 1 : 0;
}
'''

NATIVE_FUNCS = [r'bool OHBundleMgrClient::readCommittedSelf\(', r'std::string OHBundleMgrClient::getAndroidCatalogue\(', r'std::string OHBundleMgrClient::getCommittedInstallation\(', r'std::string OHBundleMgrClient::getBundleInfo\(', r'std::string OHBundleMgrClient::getApplicationInfo\(',
                r'std::string OHBundleMgrClient::queryAbilityInfos\(']
NATIVE_HELPERS = [r'int32_t MapAndroidToOhBundleFlags\(', r'int32_t MapAndroidToOhAppFlags\(', r'int32_t MapAndroidToOhAbilityFlags\(']

MUTATIONS = [
    ('self proof: package', CPP, ' || (!bundleName.empty() && info.name != bundleName)', ''),
    ('self proof: kernel uid', CPP, ' || info.uid != uid || info.name.empty()', ' || info.name.empty()'),
    ('shared member: kernel token', CPP, ' || app.accessTokenId != selfToken', ''),
    ('shared member: named request before token proof', CPP,
     'if (!readCommittedSelf(info) || (!bundleName.empty() && info.name != bundleName)) return "";',
     'bundleMgr_->GetBundleInfoV9(bundleName, 1, info, ActiveUserId()); '
     'if (!readCommittedSelf(info) || (!bundleName.empty() && info.name != bundleName)) return "";'),
    ('GSF self: reply tag ignored', CPP, 'info.appIndex != committedSelfReply || ', ''),
    ('GSF self: UID-indexed V9 bypass', CPP,
     'if (!readCommittedSelf(info) || (!bundleName.empty() && info.name != bundleName)) return "";',
     'if (bundleMgr_->GetBundleInfoV9(bundleName, 1, info, ActiveUserId()) != OHOS::ERR_OK) return "";'),
    ('shared member: zero token', CPP, 'selfToken == 0 || ', ''),
    ('GSF self: server token', GSF_SELF, '!AdapterTokenMatches(uid, token, app.accessTokenId) || ', ''),
    ('GSF self: UID fallback', GSF_SELF, ' && token != static_cast<uint32_t>(uid)', ''),
    ('GSF self: library path lost', CPP, '{"nativeLibraryPath", app.nativeLibraryPath}', '{"nativeLibraryPath", ""}'),
    ('GSF self: persisted generation ignored', GSF_SELF, 'persistedUser.updateTime == installed.updateTime &&', 'true &&'),
    ('GSF self: published generation cached', CPP, '{"updateTime", info.updateTime}, {"codePath", app.codePath}', '{"updateTime", 2000}, {"codePath", app.codePath}'),
    ('self proof: IPC error', CPP, 'bundleMgr_->GetBundleInfoForSelf(committedSelf, info) != OHOS::ERR_OK', '(bundleMgr_->GetBundleInfoForSelf(committedSelf, info), false)'),
    ('stock self: sibling output checked', GSF_SELF,
     'if (IsAdapterSharedBundle(indexed.name)) {', 'if (false) {'),
    ('V9: sibling output checked', GSF_SELF, 'if (candidate.uid == uid &&', 'if (false &&'),
    ('named self permission: uses token', SELF_PERMISSION, 'own.applicationInfo.accessTokenId == token;', 'true;'),
    ('M403 PM: visibility gate ignored', PMA, 'return GmsPackageQueries.visible(packageName, route);', 'return true;'),

    ('catalogue: kernel owner', CPP, ' || info.uid != uid || info.name.empty()', ' || info.name.empty()'),
    ('catalogue: error', CPP, 'bundleMgr_->GetBundleInfosV9(0x81, rows, user) != OHOS::ERR_OK', '(bundleMgr_->GetBundleInfosV9(0x81, rows, user),false)'),
    ('catalogue: missing self', CPP, 'if (!foundSelf) return "";', 'if (false) return "";'),
    ('catalogue: application uid', CPP, 'app.uid != info.uid', 'false'),
    ('catalogue: name', CPP, 'app.bundleName != info.name', 'false'),
    ('catalogue: type', CPP, '\n                || static_cast<int32_t>(app.bundleType) != kAndroidBundleType\n', '\n                || false\n'),
    ('catalogue: row clone', CPP, '|| info.appIndex != 0 || app.appIndex != 0 || app.accessTokenId != 0',
     '|| app.appIndex != 0 || app.accessTokenId != 0'),
    ('catalogue: app clone', CPP, '|| info.appIndex != 0 || app.appIndex != 0 || app.accessTokenId != 0',
     '|| info.appIndex != 0 || app.accessTokenId != 0'),
    ('catalogue: token', CPP, 'app.accessTokenId != 0', 'false'),
    ('catalogue: time', CPP, 'info.updateTime < info.installTime || app.codePath.empty()', 'false || app.codePath.empty()'),
    ('catalogue: caller after', CPP, 'after.updateTime != self.updateTime', 'false'),

    ('committed identity: V9 error ignored', GSF_SELF,
     'const auto ret = dataMgr.GetBundleInfoV9(name, flags | ADAPTER_SELF_APPLICATION, candidate, user);',
     'dataMgr.GetBundleInfoV9(name, flags | ADAPTER_SELF_APPLICATION, candidate, user); const auto ret = ERR_OK;'),
    ('committed identity: wrong application uid', CPP, 'info.applicationInfo.bundleName != info.name || info.applicationInfo.uid != info.uid', 'info.applicationInfo.bundleName != info.name'),
    ('committed identity: wrong application owner', CPP, '|| info.applicationInfo.bundleName != info.name', ''),
    ('committed identity: wrong owner', CPP, 'info.name != bundleName', 'false'),
    ('committed identity: invalid uid', CPP, 'if (uid < 0 || uid / 200000 != user)', 'if (uid / 200000 != user)'),
    ('committed identity: missing install', CPP, '|| info.signatureInfo.fingerprint.empty()\n            || info.installTime <= 0', '|| info.signatureInfo.fingerprint.empty()'),
    ('committed identity: update before install', CPP, '|| info.updateTime < info.installTime || info.applicationInfo.codePath.empty()', '|| info.applicationInfo.codePath.empty()'),
    ('committed identity: missing codepath', CPP, 'info.updateTime < info.installTime || info.applicationInfo.codePath.empty()) {', 'info.updateTime < info.installTime) {'),
    ('committed identity: ordinary cache reused', CPP,
     'std::string OHBundleMgrClient::getCommittedInstallation(const std::string& bundleName) {',
     'std::string OHBundleMgrClient::getCommittedInstallation(const std::string& bundleName) {\n    std::string cached; if (InfoCacheGet(InfoCacheKey("bi", bundleName, MapAndroidToOhBundleFlags(0)), &cached)) return cached;'),

    # intent resolution order and scope
    ('setPackage Want not scoped', PMA, '            want.bundleName = intent.getPackage();\n', ''),
    ('scoping replaces the converter\'s explicit target', PMA,
     'if (intent.getPackage() != null && want.bundleName == null) {\n'
     '            want.bundleName = intent.getPackage();',
     'if (intent.getPackage() != null) {\n'
     '            want.bundleName = intent.getPackage();\n            want.abilityName = null;'),
    ('explicit component through the Want', PMA, '        if (intent.getComponent() != null) {\n            List<ResolveInfo> one',
     '        if (false) {\n            List<ResolveInfo> one'),
    ('guard off', PMA, '        if (target != null) {\n            int before', '        if (false) {\n            int before'),
    ('guard inverted', PMA, '|| !target.equals(ri.activityInfo.packageName)', '|| target.equals(ri.activityInfo.packageName)'),
    ('resolver target: package before component', APR,
     '        if (intent.getComponent() != null) {\n            return intent.getComponent().getPackageName();\n        }\n        return intent.getPackage();',
     '        if (intent.getPackage() != null) return intent.getPackage();\n        if (intent.getComponent() != null) {\n            return intent.getComponent().getPackageName();\n        }\n        return null;'),
    ('resolveIntent always null', PMA, '            return results.get(0);', '            return null;'),
    # getActivityInfo
    ('getActivityInfo skips user admission', PMA, 'if (!sUsers.admitResolve(userId, "get activity info")) {', 'if (false) {'),
    ('short ability name before the exact one', PMA,
     '            if (!rest.isEmpty() && rest.indexOf(\'.\') < 0) names.add(rest);',
     '            if (!rest.isEmpty() && rest.indexOf(\'.\') < 0) names.add(0, rest);'),
    ('activity ApplicationInfo built without the caller\'s flags', PMA, 'ApplicationInfo app = applicationInfoFor(pkg, flags, route);',
     'ApplicationInfo app = applicationInfoFor(pkg, 0, route);'),
    ('OH names do not round-trip', PMA, '            if (!rest.isEmpty() && rest.indexOf(\'.\') < 0) names.add(rest);\n', ''),
    ('a bare ability name taken as a class name', PMA, '        if (className.indexOf(\'.\') >= 0) names.add(className);',
     '        names.add(className);'),
    # metadata
    ('synthetic PackageInfo for an absent package', PMA,
     '                    AdapterLog.w(TAG, "getPackageInfo: not found: " + packageName);\n                    return null;',
     '                    AdapterLog.w(TAG, "getPackageInfo: not found: " + packageName);\n'
     '                    PackageInfo fake = new PackageInfo(); fake.packageName = packageName; return fake;'),
    ('synthetic ApplicationInfo for an absent package', PMA,
     '        String json = nativeGetApplicationInfo(packageName, (int) flags);\n        if (json == null || json.isEmpty()) {\n            return null;',
     '        String json = nativeGetApplicationInfo(packageName, (int) flags);\n        if (json == null || json.isEmpty()) {\n'
     '            ApplicationInfo fake = new ApplicationInfo(); fake.packageName = packageName; return fake;'),
    ('PackageInfo record not checked', PMA, 'if (pi == null || !packageName.equals(pi.packageName)) {', 'if (pi == null) {'),
    ('ApplicationInfo record not checked', PMA,
     'if (pi == null || pi.applicationInfo == null || !packageName.equals(pi.applicationInfo.packageName)) {',
     'if (pi == null || pi.applicationInfo == null) {'),
    ('uid 0 for an absent package', PMA, '        int uid = nativeGetUidByBundleName(packageName);',
     '        int u = nativeGetUidByBundleName(packageName);\n        int uid = u < 0 ? 0 : u;'),
    ('null name reaches BMS for a uid', PMA, '            return android.os.Process.INVALID_UID;\n        }\n        logBridged("getPackageUid", packageName);',
     '            return 0;\n        }\n        logBridged("getPackageUid", packageName);'),
    ('empty InstallSourceInfo for an absent package', ISL, '        String raw = rawInstallSource(packageName);\n        if (raw == null) return null;',
     '        String raw = rawInstallSource(packageName);\n        if (raw == null) return new String[] {null};'),
    ('installer always null', ISL, '        return installer != null && packageKnown(installer) ? installer : null;', '        return null;'),
    ('permission denial instead of not-found', PMA, '        if (f == null) {\n            logBridged("getInstallSourceInfo"',
     '        if (f == null) {\n            if (arg0 != null) throw new SecurityException("denied");\n            logBridged("getInstallSourceInfo"'),
    ('own APK not answered by the resolver', PMA,
     '                if (AndroidPackageResolver.canResolve(packageName, route)) {\n                    resolved = true;\n                    result = redactPackageDataDirs(withGmsSharedUser(\n                            AndroidPackageResolver.getPackageInfo(',
     '                if (false) {\n                    resolved = true;\n                    result = redactPackageDataDirs(withGmsSharedUser(\n                            AndroidPackageResolver.getPackageInfo('),
    ('own APK path not taken from the BMS record', APR, '                    path = resolveBaseApkPath(codePath, pkgName);', '                    path = null;'),
    # users
    ('getPackageInfo ignores the user', PMA, 'if (!sUsers.admitPackageQuery(flags, userId, "get package info")) {\n            logBridged("getPackageInfo", packageName + " for user " + userId + " -> null (no such user)");\n            return null;\n        }\n        if (noPackageName(packageName)) {\n            logBridged("getPackageInfo", "null/empty name -> null (AOSP: unknown package)");\n            return null;\n        }\n        PackageReadRoute route = packageReadRoute();\n        if (route.visibility() || route.d2()) route = route.forUser(sUsers.canonicalUserId(userId));\n        return getPackageInfoRouted(packageName, flags, userId, route);', 'if (false) {\n            logBridged("getPackageInfo", packageName + " for user " + userId + " -> null (no such user)");\n            return null;\n        }\n        if (noPackageName(packageName)) {\n            logBridged("getPackageInfo", "null/empty name -> null (AOSP: unknown package)");\n            return null;\n        }\n        PackageReadRoute route = packageReadRoute();\n        if (route.visibility() || route.d2()) route = route.forUser(sUsers.canonicalUserId(userId));\n        return getPackageInfoRouted(packageName, flags, userId, route);'),
    ('getApplicationInfo ignores the user', PMA, 'if (!sUsers.admitPackageQuery(flags, userId, "get application info")) {\n            logBridged("getApplicationInfo", packageName + " for user " + userId + " -> null (no such user)");\n            return null;\n        }\n        if (noPackageName(packageName)) {\n            logBridged("getApplicationInfo", "null/empty name -> null (AOSP: unknown package)");\n            return null;\n        }\n        PackageReadRoute route = packageReadRoute();\n        if (route.visibility() || route.d2()) route = route.forUser(sUsers.canonicalUserId(userId));\n        return getApplicationInfoRouted(packageName, flags, userId, route);', 'if (false) {\n            logBridged("getApplicationInfo", packageName + " for user " + userId + " -> null (no such user)");\n            return null;\n        }\n        if (noPackageName(packageName)) {\n            logBridged("getApplicationInfo", "null/empty name -> null (AOSP: unknown package)");\n            return null;\n        }\n        PackageReadRoute route = packageReadRoute();\n        if (route.visibility() || route.d2()) route = route.forUser(sUsers.canonicalUserId(userId));\n        return getApplicationInfoRouted(packageName, flags, userId, route);'),
    ('getPackageUid ignores the user', PMA, 'if (!sUsers.admitPackageQuery(flags, userId, "getPackageUid")) {', 'if (false) {'),
    ('unreadable Android cluster falls back to BMS', PMA,
     'if (targetResolvable) {\n            return new ParceledListSlice<>(parsed == null ? java.util.Collections.emptyList() : parsed);',
     'if (parsed != null && targetResolvable) {\n            return new ParceledListSlice<>(parsed);'),
    ('queryIntentActivities ignores the user', PMA, 'if (!sUsers.admitResolve(userId, "query intent activities")) {', 'if (false) {'),
    ('resolveIntent has no check of its own', PMA, 'if (!sUsers.admitResolve(userId, "resolve intent")) {', 'if (false) {'),
    ('getInstallSourceInfo: USER_SYSTEM not the product user', PMA, 'sInstallSource.installSourceInfo(arg0, sUsers.canonicalUserId(arg1))',
     'sInstallSource.installSourceInfo(arg0, arg1)'),
    ('own user not a user (product host)', PMA, '            return userId == thisUser();', '            return false;'),
    ('own user taken as another (policy)', UQP, '        return host.callingUid() / PER_USER_RANGE;', '        return 0;'),
    ('no MATCH_ANY_USER check', UQP, '        if ((flags & MATCH_ANY_USER) != 0) {', '        if (false) {'),
    ('MATCH_ANY_USER passes for the same user', UQP, 'enforceCrossUserPermission(userId, false, true, MATCH_ANY_USER_MESSAGE);',
     'enforceCrossUserPermission(userId, false, false, MATCH_ANY_USER_MESSAGE);'),
    ('existence before MATCH_ANY_USER swapped', UQP, '        if (!exists(userId)) return false;\n        updateFlagsForPackage(flags, userId);',
     '        updateFlagsForPackage(flags, userId);\n        if (!exists(userId)) return false;'),
    ('cross-user text', UQP, '" to access user "', '" for user "'),
    ('system uid not privileged', UQP, '        if (callingUid == SYSTEM_UID || callingUid == ROOT_UID) {', '        if (false) {'),
    ('INTERACT_ACROSS_USERS not enough', UQP,
     ': host.hasPermission(INTERACT_ACROSS_USERS_FULL) || host.hasPermission(INTERACT_ACROSS_USERS);',
     ': host.hasPermission(INTERACT_ACROSS_USERS_FULL);'),
    ('USER_SYSTEM not the product user', UQP, '        if (userId == USER_SYSTEM && !host.userExists(USER_SYSTEM)) {', '        if (false) {'),
    ('every missing user is the caller', UQP, '        if (userId == USER_SYSTEM && !host.userExists(USER_SYSTEM)) {',
     '        if (!host.userExists(userId)) {'),
    # GMS reverse lookup
    ('shared group UID answers the R1 stub value', PMA,
     'return GMS_SHARED_USER.equals(arg0) ? nativeGetUidByBundleName("@android:" + GMS_SHARED_USER) : -1;',
     'logStub("getUidForSharedUser", "");\n        return 0;'),
    ('UID method drops GMS enumeration', PMA,
     'String[] members = gmsPackagesForUid(arg0);\n        if (members != null) {\n            PackageReadRoute post = packageReadRoute();\n            return post.visibility() ? visiblePackagesForUid(arg0, post) : members;\n        }',
     'String[] members = gmsPackagesForUid(arg0);'),
    ('UID helper drops GMS enumeration', PMA,
     'String[] members = gmsPackagesForUid(uid);\n        if (members != null) return members;',
     'String[] members = gmsPackagesForUid(uid);'),
    ('UID name drops the shared user', PMA,
     '            return GMS_SHARED_USER + ":" + (arg0 % 200000);\n        }\n        String pkg = packageNameForUid(arg0);',
     '            return null;\n        }\n        String pkg = packageNameForUid(arg0);'),
    ('caller ordering regressed', PMA, 'if (members.remove(caller)) members.add(0, caller);', 'if (false) return null;'),
    ('native reverse lookup ignores UID retirement', CPP,
     'names.empty() ||\n        getUidByBundleName("@android:com.google.uid.shared") != uid',
     'names.empty()'),
    # class initialization of the real adapter (the harness rebuilds the class around cut-out bodies)
    ('adapter: static initializer that throws', PMA, '    private static final String TAG = "OH_PMAdapter";\n',
     '    private static final String TAG = "OH_PMAdapter";\n    static { if (true) throw new IllegalStateException("adapter init"); }\n'),
    ('adapter: field initializer with a side effect', PMA, '    private static final String TAG = "OH_PMAdapter";\n',
     '    private static final String TAG = "OH_PMAdapter";\n    private static final int sProbe = Integer.parseInt("x");\n'),
    ('adapter: unicode-escape newline in a comment smuggles a static initializer', PMA,
     '    private static final String TAG = "OH_PMAdapter";\n',
     '    private static final String TAG = "OH_PMAdapter";\n'
     '    // keep in step \\u000a static { if (System.nanoTime() >= Long.MIN_VALUE) throw new IllegalStateException(); }\n'),
    ('adapter: unicode-escape CR in a comment smuggles a static initializer', PMA,
     '    private static final String TAG = "OH_PMAdapter";\n',
     '    private static final String TAG = "OH_PMAdapter";\n'
     '    // keep in step \\u000d static { if (System.nanoTime() >= Long.MIN_VALUE) throw new IllegalStateException(); }\n'),
    ('adapter: unicode-escape CR LF in a comment smuggles a static initializer', PMA,
     '    private static final String TAG = "OH_PMAdapter";\n',
     '    private static final String TAG = "OH_PMAdapter";\n'
     '    // keep in step \\u000d\\u000a static { if (System.nanoTime() >= Long.MIN_VALUE) throw new IllegalStateException(); }\n'),
    ('adapter: initializer block in an anonymous Host', PMA,
     '    private static final SigningLogic sSigning = new SigningLogic(new SigningLogic.Host() {\n',
     '    private static final SigningLogic sSigning = new SigningLogic(new SigningLogic.Host() {\n'
     '        { if (System.nanoTime() >= Long.MIN_VALUE) throw new IllegalStateException("host init"); }\n'),
    ('adapter: field initializer with a side effect in an anonymous Host', PMA,
     '    private static final SigningLogic sSigning = new SigningLogic(new SigningLogic.Host() {\n',
     '    private static final SigningLogic sSigning = new SigningLogic(new SigningLogic.Host() {\n'
     '        private final long probe = System.nanoTime();\n'),
    ('adapter: instance initializer', PMA, '    private static final String TAG = "OH_PMAdapter";\n',
     '    private static final String TAG = "OH_PMAdapter";\n    { if (true) throw new IllegalStateException("adapter init"); }\n'),
    # native
    ('getActivityInfo takes the first BMS entry', PMA,
     '            if (pkg.equals(ability.optString("bundleName", "")) && abilityName.equals(ability.optString("name", ""))) {',
     '            if (true) {'),
    ('activity kept without its ApplicationInfo', PMA,
     '                    if (app == null) {\n                        AdapterLog.w(TAG, "getActivityInfo: no ApplicationInfo',
     '                    if (false) {\n                        AdapterLog.w(TAG, "getActivityInfo: no ApplicationInfo'),
    ('a filtered exact component falls back to the short name', PMA,
     '                if (k == 0 && names.size() > 1 && findAbility(pkg, names.get(k),',
     '                if (false && names.size() > 1 && findAbility(pkg, names.get(k),'),
    ('the exact-name check ignores MATCH_DISABLED_COMPONENTS', PMA,
     '                        flags | android.content.pm.PackageManager.MATCH_DISABLED_COMPONENTS) != null) {',
     '                        flags) != null) {'),
    # native
    ('native: synthetic record for a missing bundle', CPP, '        InfoCachePut(key, "bi", bundleName, "");\n        return "";',
     '        const std::string synth = "{\\"bundle\\":\\"" + bundleName + "\\"}";\n'
     '        InfoCachePut(key, "bi", bundleName, synth);\n        return synth;'),
    ('native: connect failure cached', CPP, '        LOGW("BMS connect failed — no bundle info for: %{public}s", bundleName.c_str());\n        return "";',
     '        InfoCachePut(key, "bi", bundleName, "");\n        return "";'),
    ('native: no GetBundleInfo fallback', CPP, '    const std::string fallback = getBundleInfo(bundleName, flags);',
     '    const std::string fallback = "";'),
    ('native: untouched BundleInfo accepted', CPP, '    if (!result || bundleInfo.name.empty() || bundleInfo.name != bundleName) {',
     '    if (!result) {'),
    ('native: untouched ApplicationInfo accepted', CPP,
     '            && !appInfo.bundleName.empty() && appInfo.bundleName == bundleName) {', ') {'),
    ('native: raw Android flags to BMS', CPP, '    const int32_t flags = MapAndroidToOhAbilityFlags(androidFlags);',
     '    const int32_t flags = androidFlags;'),
    ('native: GET_META_DATA not mapped', CPP,
     '        oh |= static_cast<int32_t>(OHOS::AppExecFwk::GET_ABILITY_INFO_WITH_METADATA);', ''),
    ('native: MATCH_SYSTEM_ONLY not mapped', CPP,
     '        oh |= static_cast<int32_t>(OHOS::AppExecFwk::GET_ABILITY_INFO_SYSTEMAPP_ONLY);', ''),
    ('native: MATCH_DISABLED_COMPONENTS not mapped', CPP,
     '        oh |= static_cast<int32_t>(OHOS::AppExecFwk::GET_ABILITY_INFO_WITH_DISABLE);\n', ''),
    ('native: disabled applications not admitted', CPP,
     '        oh |= static_cast<int32_t>(OHOS::AppExecFwk::ApplicationFlag::GET_APPLICATION_INFO_WITH_DISABLE);\n', ''),
    ('native: bundle-only Want not scoped', CPP, '        if (j.contains("bundleName")) {',
     '        if (j.contains("bundleName") && j.contains("abilityName")) {'),
    # queryAbilityInfos: no answer is "" and is never cached (PR #236 r1 item 3).
    ('native: ability query false cached', CPP,
     '        LOGW("queryAbilityInfos: BMS answered false (refused, no match or failed transaction) -- not cached");\n        return "";',
     '        InfoCachePut(key, "qa", "", "");\n        return "";'),
    ('native: ability query false cached as empty', CPP,
     '        LOGW("queryAbilityInfos: BMS answered false (refused, no match or failed transaction) -- not cached");\n        return "";',
     '        InfoCachePut(key, "qa", "", "[]");\n        return "[]";'),
    ('native: ability query false answered as empty', CPP,
     '        LOGW("queryAbilityInfos: BMS answered false (refused, no match or failed transaction) -- not cached");\n        return "";',
     '        return "[]";'),
    ('native: ability query connect failure cached', CPP,
     '        LOGW("queryAbilityInfos: BMS connect failed -- no answer");\n        return "";',
     '        InfoCachePut(key, "qa", "", "");\n        return "";'),
    ('native: ability query connect failure answered as empty', CPP,
     '        LOGW("queryAbilityInfos: BMS connect failed -- no answer");\n        return "";', '        return "[]";'),
    ('native: ability answer not cached', CPP, '    const std::string json = array.dump();\n    InfoCachePut(key, "qa", "", json);',
     '    const std::string json = array.dump();'),
    ('D2 dormant: reads legacy property', D2F,
     '        return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", false);',
     '        return android.os.SystemProperties.getBoolean("persist.oh.adapter.gms_d2", true);'),
]


def java_body(text, signature):
    found = re.findall(r'^    ' + signature + r'[^{]*\{\n.*?^    \}', text, re.M | re.S)
    if len(found) != 1:
        raise ValueError(f'{signature}: {len(found)} matches')
    return found[0]


def cpp_body(text, signature):
    found = re.findall(r'^' + signature + r'.*?^\}', text, re.M | re.S)
    if len(found) != 1:
        raise ValueError(f'{signature}: {len(found)} matches')
    return found[0]


def adapter_field(text, name):
    """A static field of the real adapter with its literal or anonymous Host initializer."""
    found = re.findall(r'^    (?:private |public |protected )?static final \w+ ' + name
                       + r' = (?:new .*?^    \}\);|"[^"\n]*";)', text, re.M | re.S)
    if len(found) != 1:
        raise ValueError(f'{name}: {len(found)} matches')
    if name == 'sUsers':   # the product host; the harness switches between it and its own user layouts
        return found[0].replace(' sUsers =', ' PRODUCT_USERS =')
    return found[0]


# ---------------------------------------------------------------- class initialization audit
ALLOWED_HOSTS = ('SigningLogic', 'NormalPermissionPolicy', 'UserQueryPolicy', 'InstallSourceLogic')
HOST_CLASS_DIR = ROOT / 'src/framework/app-bridge/package-manager/java'


def blank_literals(text):
    """Java source as javac reads it -- unicode escapes translated first (JLS 3.3; a "// \\u000a" ends the comment) --
    with comments and the contents of string / char literals blanked, so braces in them do not count."""
    text = re.sub(r'(?<!\\)((?:\\\\)*)\\u+([0-9a-fA-F]{4})', lambda m: m.group(1) + chr(int(m.group(2), 16)), text)
    out, i, n = [], 0, len(text)
    while i < n:
        if text.startswith('//', i):
            # JLS 3.4: CR, LF and CR LF all end a line (and so a line comment)
            m = re.compile(r'[\r\n]').search(text, i)
            j = n if m is None else m.start()
            out.append(' ' * (j - i))
            i = j
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2) + 2
            out.append(re.sub(r'[^\n]', ' ', text[i:j]))
            i = j
        elif text[i] in '"\'':
            q, j = text[i], i + 1
            while j < n and text[j] != q:
                j += 2 if text[j] == '\\' else 1
            out.append(q + ' ' * (j - i - 1) + q)
            i = j + 1
        else:
            out.append(text[i])
            i += 1
    return ''.join(out)


ANON = re.compile(r'\bnew\s+[\w.$<>?, ]+\s*\((?:[^()]|\([^()]*\))*\)\s*$')
NESTED = re.compile(r'\b(class|interface|enum|record)\s+\w+[^;{}]*$')


def init_audit(texts):
    """The real PackageManagerAdapter has, in its own body and in every nested or anonymous class body (a Host), no
    initializer block and no field initializer that can run code beyond a literal or a new <Logic>(new <Logic>.Host()
    {...}) whose constructor only stores the host -- the harness rebuilds the class from cut-out bodies, so this is
    what stands for its class and instance initialization."""
    s = blank_literals(texts[PMA])
    m = re.search(r'\bclass\s+PackageManagerAdapter\b[^{]*\{', s)
    fails = []
    # one entry per open brace: [kind ('class' body or 'code'), paren depth at its opening, start of its member]
    stack = [['class', 0, m.end()]]
    paren, start, i = 0, m.end(), m.end()
    while i < len(s) and stack:
        c = s[i]
        if c == '(':
            paren += 1
        elif c == ')':
            paren -= 1
        elif c == '{':
            kind, p0, _ = stack[-1]
            header = re.sub(r'@\w+(\([^)]*\))?', '', s[start:i]).strip()
            member = kind == 'class' and paren == p0
            if ANON.search(header) or NESTED.search(header):
                new = 'class'
            elif member and re.fullmatch(r'(static)?', header):
                fails.append('FAIL init audit: initializer block' + (' (static)' if header else '')
                             + (' in a nested / anonymous class' if len(stack) > 1 else ''))
                new = 'code'
            elif member and not re.search(r'\)\s*(throws\b[^=]*)?$', header):
                fails.append('FAIL init audit: member with an initializer: ' + header[:80])
                new = 'code'
            else:
                new = 'code'
            stack.append([new, paren, i + 1])
            start = i + 1
        elif c == '}':
            stack.pop()
            if stack and stack[-1][0] == 'class' and paren == stack[-1][1]:
                stack[-1][2] = i + 1          # a member body of this class ended
            start = i + 1
        elif c == ';':
            kind, p0, mstart = stack[-1]
            if kind == 'class' and paren == p0:
                decl = s[mstart:i].strip()
                stack[-1][2] = i + 1
                if '=' in decl and '(' not in decl.split('=', 1)[0]:
                    name = decl.split('=', 1)[0].split()[-1]
                    rhs = decl.split('=', 1)[1].strip()
                    literal = re.fullmatch(r'"\s*"|\'\s*\'|-?\d+[lLfF]?|0x[0-9a-fA-F]+[lL]?|true|false|null', rhs)
                    host = re.fullmatch(r'new (\w+)\(\s*new \1\.Host\(\)\s*\{.*\}\s*\)', rhs, re.S)
                    if not literal and not (host and host.group(1) in ALLOWED_HOSTS):
                        fails.append('FAIL init audit: field initializer that can run code: ' + name)
            start = i + 1
        i += 1
    for cls in ALLOWED_HOSTS:
        src = (HOST_CLASS_DIR / (cls + '.java')).read_text()
        if not re.search(r'public ' + cls + r'\(Host host\) \{\s*this\.host = host;\s*\}', src):
            fails.append('FAIL init audit: ' + cls + ' constructor does more than store its host')
    return fails


def classify(r, summary):
    """'pass': rc 0 and a summary with failed=0; 'fail': rc 1 and a summary with failed > 0 (a normal run that found a
    failure); anything else -- another exit code (127, ...), a signal, a missing or inconsistent summary -- 'error'."""
    m = re.findall(summary, r.stdout, re.M)
    if len(m) != 1:
        return 'error'
    failed = int(m[0])
    if r.returncode == 0 and failed == 0:
        return 'pass'
    if r.returncode == 1 and failed > 0:
        return 'fail'
    return 'error'


def build_pm_jni(root, jdk, cxx, json_inc, texts):
    native_methods = ("nativeGetGmsPackagesForUid", "nativeGetUidByBundleName")
    client_methods = (r"std::string OHBundleMgrClient::getGmsPackagesForUid\(",
                      r"int32_t OHBundleMgrClient::getUidByBundleName\(")
    client = "\n".join(cpp_body(texts[CPP], signature) for signature in client_methods)
    endpoints = "\n".join(cpp_body(texts[CPP],
        r"JNIEXPORT \w+ JNICALL\nJava_adapter_packagemanager_PackageManagerAdapter_" + name + r"\(")
        for name in native_methods)
    entries = []
    for name in native_methods:
        matches = re.findall(r'\{ const_cast<char\*>\("' + name + r'"\),[^}]*\},', texts[BRIDGE])
        if len(matches) != 1:
            raise ValueError(f"JNI registration for {name}: {len(matches)} entries")
        entries.append(matches[0])

    (root / "pm_client.inc").write_text(client)
    (root / "pm_endpoints.inc").write_text(endpoints)
    (root / "pm_registration.inc").write_text("\n".join(entries))
    library = root / "pm_host_jni.so"
    platform = "darwin" if sys.platform == "darwin" else "linux"
    return library, subprocess.run([
        cxx, "-std=c++17", "-shared", "-fPIC", "-I", str(root), "-I", str(CPP.parent),
        "-I", str(jdk.parent / "include"), "-I", str(jdk.parent / "include" / platform),
        "-I", str(json_inc), str(ROOT / "tool/tests/data/gms_uid/pm_jni_host.cpp"), "-o", str(library),
    ], capture_output=True, text=True)


def run_java(jdk, aosp, cxx, json_inc, texts):
    """('pass' | 'fail' | 'nocompile', output); pass needs rc 0 AND the summary line."""
    methods = '\n'.join(java_body(texts[PMA], s) for s in JAVA_METHODS
                        if 'redact' not in s or re.search(s, texts[PMA]))
    record = re.search(r'^    public record D2Installation\([^{}]*\) \{\}', texts[PMA], re.M)
    if record is None:
        raise ValueError('D2Installation record not found')
    methods += '\n' + record.group(0)
    fields = '\n'.join(adapter_field(texts[PMA], f) for f in ADAPTER_FIELDS)
    resolver = '\n'.join(java_body(texts[APR], s) for s in RESOLVER_METHODS)
    converter = '\n'.join(java_body(texts[IWC], s) for s in CONVERTER_METHODS)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = dict(SOURCES)
        for f in sorted((aosp / ORG_JSON).glob('*.java')):
            files['org/json/' + f.name] = f.read_text()
        files['adapter/activity/IntentWantConverter.java'] = CONVERTER % converter
        files['adapter/packagemanager/PackageManagerAdapter.java'] = ADAPTER % (fields + '\n' + methods)
        files['adapter/packagemanager/AndroidPackageResolver.java'] = RESOLVER % resolver
        files['adapter/packagemanager/PackageInfoBuilder.java'] = texts[PKB]
        files['adapter/packagemanager/PackageDataDirs.java'] = PKB.with_name('PackageDataDirs.java').read_text()
        files['adapter/core/GmsD2Feature.java'] = texts[D2F]
        files['adapter/core/GmsM403Runtime.java'] = """
            package adapter.core;
            public final class GmsM403Runtime {
                public static String preparedPackageName() { return null; }
            }
        """
        files['android/os/SystemProperties.java'] = """
            package android.os;
            public final class SystemProperties {
                public static boolean getBoolean(String key, boolean fallback) {
                    String value = System.getProperty(key);
                    return value != null ? Boolean.parseBoolean(value) : fallback;
                }
            }
        """
        files['adapter/packagemanager/PermissionMapper.java'] = texts[PMAP]
        files['adapter/packagemanager/InstallSourceLogic.java'] = texts[ISL]
        files['adapter/packagemanager/UserQueryPolicy.java'] = texts[UQP]
        files['adapter/packagemanager/Main.java'] = HARNESS
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        out = root / 'classes'
        compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', str(out)] + [str(p) for p in root.rglob('*.java')],
                                  capture_output=True, text=True)
        if compiled.returncode:
            return 'nocompile', compiled.stdout + compiled.stderr
        library, native = build_pm_jni(root, jdk, cxx, json_inc, texts)
        if native.returncode:
            return 'nocompile', native.stdout + native.stderr
        output = []
        for options, args in ((['-Dpersist.oh.adapter.gms_m403=true'], []), (['-Dpersist.oh.adapter.gms_d2=true', '-Dfixture.d2=true'], ['d2-only'])):
            r = subprocess.run([str(jdk / 'java'), *options, '-Dgms.host.jni=' + str(library), '-cp', str(out),
                                'adapter.packagemanager.Main', *args], capture_output=True, text=True)
            output.extend((r.stdout, r.stderr))
            status = classify(r, r'^passed=\d+ failed=(\d+)$')
            if status != 'pass':
                return status, ''.join(output)
        return 'pass', ''.join(output)


def run_native(cxx, json_inc, texts):
    """('pass' | 'fail' | 'nocompile', output); pass needs rc 0 AND the summary line."""
    funcs = '\n'.join(cpp_body(texts[CPP], s) for s in NATIVE_FUNCS)
    consts = '\n'.join(re.findall(r'^constexpr int32_t kAndroid\w+ *= (?:0x[0-9A-Fa-f]+|[0-9]+);$', texts[CPP], re.M))
    helpers = '\n'.join(cpp_body(texts[CPP], s) for s in NATIVE_HELPERS)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        target = OH_BMS + 'bundle_mgr_host_impl.cpp'
        applied = work / target
        applied.parent.mkdir(parents=True)
        shutil.copyfile(json_inc.parents[2] / target, applied)
        canonical = work / 'canonical.patch'
        canonical.write_text(GSF_SELF.read_text())
        base = ['patch', '--batch', '-F0', '-p1']
        reverse = base + ['--reverse', '--force', '-i', str(canonical)]
        if subprocess.run(reverse + ['--dry-run'], cwd=work, capture_output=True).returncode == 0:
            result = subprocess.run(reverse, cwd=work, capture_output=True, text=True)
            if result.returncode:
                return 'nocompile', result.stdout + result.stderr
        patch = work / 'self.patch'
        patch.write_text(texts[GSF_SELF])
        result = subprocess.run(base + ['--forward', '-i', str(patch)], cwd=work, capture_output=True, text=True)
        if result.returncode:
            return 'nocompile', result.stdout + result.stderr
        host = applied.read_text()
        helpers_start = host.index('constexpr int32_t ADAPTER_COMMITTED_SELF =')
        helpers_end = host.index('#endif\nstd::atomic<uint32_t>', helpers_start)
        permission = work / OH_BMS / 'bundle_permission_mgr.cpp'
        shutil.copyfile(json_inc.parents[2] / (OH_BMS + 'bundle_permission_mgr.cpp'), permission)
        permission_patch = work / 'permission.patch'
        permission_patch.write_text(texts[SELF_PERMISSION])
        result = subprocess.run(base + ['--forward', '-i', str(permission_patch)], cwd=work, capture_output=True, text=True)
        if result.returncode:
            return 'nocompile', result.stdout + result.stderr
        server = '\n'.join((
            host[helpers_start:helpers_end],
            cpp_body(permission.read_text(), r'bool BundlePermissionMgr::IsBundleSelfCalling\(const std::string &bundleName\)'),
            cpp_body(host, r'ErrCode BundleMgrHostImpl::GetBundleInfoForSelf\('),
            cpp_body(host, r'ErrCode BundleMgrHostImpl::GetBundleInfoV9\('),
        ))
        src = work / 'driver.cpp'
        src.write_text(NATIVE_DRIVER % (server, consts, helpers, funcs))
        exe = work / 'driver'
        compiled = subprocess.run([cxx, '-std=c++17', '-I', str(json_inc), '-o', str(exe), str(src)],
                                  capture_output=True, text=True)
        if compiled.returncode:
            return 'nocompile', compiled.stdout + compiled.stderr
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        return classify(r, r'^native passed=\d+ failed=(\d+)$'), r.stdout + r.stderr


def run_gsf_bind(jdk, aosp, pm, metadata):
    """Run bind preparation with the record emitted by the native bridge fixture."""
    runtime = (ROOT / 'src/framework/app-bridge/core/java/GmsM403Runtime.java').read_text()
    identity = PMA.with_name('BmsInstallationIdentity.java').read_text()
    methods = '\n'.join(java_body(pm, s) for s in (
        r'static boolean noPackageName\(', r'public static BmsInstallationIdentity d2InstalledIdentity\(',
        r'static String gmsCommittedBundleInfo\(', r'public static void refreshOwnBindMetadata\(',
        r'public Boolean isAndroidBundle\(', r'private Boolean isAndroidBundle\(',
        r'static String ohApplicationInfoJson\(String packageName\)',
        r'static String ohApplicationInfoJson\(String packageName,', r'static String ordinaryApplicationInfoJson\('))
    committed_identity = r'private static BmsInstallationIdentity identityFromCommittedRecord\('
    if re.search(committed_identity, pm):
        methods += '\n' + java_body(pm, committed_identity)
    prepare = '\n'.join(java_body(runtime, s) for s in (
        r'private static void requireBindCaller\(', r'public static synchronized BmsInstallationIdentity beforeLookup\('))
    prepare += '\n' + '\n'.join(java_body(runtime, sig) for sig in (
        r'public static String preparedPackageName\(',
        r'public static synchronized void beforeBind\(',
        r'private static void requireCodePath\(',
    ))
    sources = {
        'adapter/activity/D2OperationPermission.java': 'package adapter.activity; public class D2OperationPermission {public static String authenticatedPackage(){return null;} public static boolean hasOperationScope(){return false;}}',
    'adapter/packagemanager/GmsPackageTrust.java': 'package adapter.packagemanager; public class GmsPackageTrust {public static boolean signedCore(String n, int u){return false;} public static boolean signedCore(String n, int u, boolean m403){return false;} public static BmsInstallationIdentity currentIdentity(String n){throw new AssertionError("Peer identity belongs to dedicated Delta test");} public static BmsInstallationIdentity currentIdentity(String n, boolean m403){return currentIdentity(n);}}',
    'adapter/core/GmsM403Flags.java': SOURCES['adapter/core/GmsM403Flags.java'],
        'adapter/core/AdapterLog.java': SOURCES['adapter/core/AdapterLog.java'],
        'adapter/core/GmsM403Runtime.java': 'package adapter.core; import adapter.packagemanager.*; '
            'import android.os.Process; import android.content.pm.ApplicationInfo; import java.io.*; '
            'public class GmsM403Runtime {static BmsInstallationIdentity pending; '
            'private static Session session; private static class Session {'
            'final BmsInstallationIdentity identity; final String process; '
            'Session(BmsInstallationIdentity identity, String process) {this.identity=identity;this.process=process;}'
            '}\n' + prepare + '\n}',
        'adapter/packagemanager/BmsInstallationIdentity.java': identity,
        'adapter/packagemanager/BmsMinimalPackageRecord.java': SOURCES['adapter/packagemanager/BmsMinimalPackageRecord.java'],
        'adapter/packagemanager/GmsPackageQueries.java': 'package adapter.packagemanager; '
            'final class GmsPackageQueries {static boolean foreignCoreCandidate(String n,PackageManagerAdapter.PackageReadRoute r){return false;} '
            'static BmsMinimalPackageRecord admittedForeignRecord(String n,PackageManagerAdapter.PackageReadRoute r){return null;} '
            'static boolean isBoundOwnPackage(String n){return n!=null && n.equals(android.app.ActivityThread.currentPackageName());}}',
        'adapter/packagemanager/AndroidPackageResolver.java': 'package adapter.packagemanager; '
            'public class AndroidPackageResolver {public static int invalidations; '
            'static void invalidate(String name) {invalidations++;} static void invalidateAuxiliary(String p) {}}',
        'android/content/pm/ApplicationInfo.java': 'package android.content.pm; public class ApplicationInfo {'
            'public int uid; public String packageName; public String sourceDir;}',
        'android/app/ActivityThread.java': 'package android.app; public class ActivityThread {'
            'public static android.content.pm.ApplicationInfo bound; '
            'public static String currentPackageName(){return bound==null ? null : bound.packageName;}}',
        'android/os/Process.java': 'package android.os; public class Process {public static int myUid(){return 20010001;}}',
        'adapter/packagemanager/PackageManagerAdapter.java': 'package adapter.packagemanager; import adapter.core.AdapterLog; '
            'public class PackageManagerAdapter {public static String metadata; '
            'static boolean admittedPackageReadEnabled(){return false;} '
            'record PackageReadRoute(boolean admitted,boolean m403){} '
            'static PackageReadRoute packageReadRoute(){return new PackageReadRoute(false,true);} '
            'static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n,PackageReadRoute r){'
            'throw new AssertionError("ordinary query fixture");} '
            'static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String n){throw new AssertionError("ordinary query fixture");} '
            'public static final java.util.List<String> requests = new java.util.ArrayList<>(); '
            'private static final String TAG = "GSF bind fixture"; '
            'static String nativeGetApplicationInfo(String n, int f) {throw new AssertionError("ordinary route");} '
            'static String nativeGetInstalledIdentity() {requests.add("SELF"); return metadata;}\n'
            + methods + '\n}',
        'adapter/activity/AppSchedulerBridge.java': '''package adapter.activity;
import adapter.core.*;
import adapter.packagemanager.*;
public class AppSchedulerBridge {
    public static void main(String[] args) {
        GmsM403Flags.enabled=true;
        PackageManagerAdapter.metadata=args[0];
        String gsf="com.google.android.gsf";
        String gms="com.google.android.gms";
        try {
            PackageManagerAdapter.d2InstalledIdentity(gms);
            throw new AssertionError("Unprepared foreign lookup passed");
        } catch (SecurityException expected) {
            if (!PackageManagerAdapter.requests.equals(java.util.List.of("SELF"))) {
                throw new AssertionError("Startup foreign lookup sent a target");
            }
            System.out.println("GSF_UNPREPARED_ONLY_TOKEN_SELF " + PackageManagerAdapter.requests);
        }
        PackageManagerAdapter.requests.clear();
        BmsInstallationIdentity id=GmsM403Runtime.beforeLookup(gsf);
        if (!gsf.equals(id.packageName) || id.uid!=20010001 || id.installTime!=1000
                || AndroidPackageResolver.invalidations!=1
                || !PackageManagerAdapter.requests.equals(java.util.List.of("SELF", "SELF"))) {
            throw new AssertionError("GSF bind preparation did not consume its fresh committed identity");
        }
        if (!Boolean.TRUE.equals(new PackageManagerAdapter().isAndroidBundle(gsf))) {
            throw new AssertionError("GSF classification lost its installed Android type");
        }
        expectForeignWithoutNative("prepared");
        android.content.pm.ApplicationInfo app=new android.content.pm.ApplicationInfo();
        app.uid=id.uid;
        app.packageName=gsf;
        app.sourceDir=id.codePath;
        GmsM403Runtime.beforeBind(id, app, gsf);
        android.app.ActivityThread.bound=app;
        expectForeignWithoutNative("bound");
        app.packageName=gms;
        if (!gms.equals(android.app.ActivityThread.currentPackageName())) {
            throw new AssertionError("Fixture did not mutate the framework package name source");
        }
        expectForeignWithoutNative("bound-mutated-application-info");
        if (!gsf.equals(PackageManagerAdapter.d2InstalledIdentity(gsf).packageName)) {
            throw new AssertionError("Mutated ApplicationInfo replaced the authentic GSF owner");
        }
        System.out.println("GSF_BIND_PREPARATION_PASS");
    }

    private static void expectForeignWithoutNative(String phase) {
        java.util.List<String> before = java.util.List.copyOf(PackageManagerAdapter.requests);
        try {
            PackageManagerAdapter.d2InstalledIdentity("com.google.android.gms");
            throw new AssertionError("Foreign lookup passed: " + phase);
        } catch (SecurityException expected) {
            if (!PackageManagerAdapter.requests.equals(before)) {
                throw new AssertionError("Foreign lookup reached native: " + phase + " " + PackageManagerAdapter.requests);
            }
            System.out.println("GSF_FOREIGN_ZERO_NATIVE " + phase + " " + before);
        }
    }
}
''',
    }
    for name in ('android/annotation/SystemApi.java', 'android/compat/annotation/UnsupportedAppUsage.java',
                 'libcore/util/NonNull.java', 'libcore/util/Nullable.java'):
        sources[name] = SOURCES[name]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for source in sorted((aosp / ORG_JSON).glob('*.java')):
            sources['org/json/' + source.name] = source.read_text()
        for name, source in sources.items():
            dest = work / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(source)
        classes = work / 'classes'
        cmd = [str(jdk / 'javac'), '-nowarn', '-d', str(classes)] + [str(work / p) for p in sources]
        if subprocess.run(cmd).returncode:
            return False
        return subprocess.run([str(jdk / 'java'), '-cp', str(classes),
                               'adapter.activity.AppSchedulerBridge', metadata]).returncode == 0


def run_all(jdk, aosp, cxx, json_inc, texts):
    """('pass' | 'fail' | 'nocompile', output) for one source state."""
    audit = init_audit(texts)
    audit += [f'FAIL source audit {path.name}: {text.splitlines()[0].strip()}'
              for path, text in SOURCE_AUDITS if text not in texts.get(path, path.read_text())]
    if audit:
        return 'fail', '\n'.join(audit) + '\n'
    status, out = run_java(jdk, aosp, cxx, json_inc, texts)
    if status != 'pass':
        return status, out
    nstatus, nout = run_native(cxx, json_inc, texts)
    return nstatus, out + nout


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


def tree(env, defaults, probe):
    # The full-suite reference loop runs with HOME set to a scratch dir, so a "~" default is also tried under the
    # account's passwd home (where the build hosts keep their AOSP / OH trees).
    bases = [Path(os.environ[env])] if os.environ.get(env) else []
    for p in defaults:
        bases.append(Path(p).expanduser())
        if p.startswith('~/'):
            bases.append(Path(pwd.getpwuid(os.getuid()).pw_dir) / p[2:])
    return next((p for p in bases if (p / probe).is_file()), None)


def main():
    aosp = tree('AOSP_ROOT', ('~/aosp', '~/aosp', '~/aosp'), CE)
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {CE}')
        return 1
    oh = tree('OH_ROOT', ('~/ohos', '~/ohos', '~/ohos'),
              OH_PINS[0][0])
    if oh is None:
        print(f'FAIL set OH_ROOT to the OH 7.0.0.39 tree containing {OH_PINS[0][0]}')
        return 1
    for base, pins in ((aosp, PINS), (oh, OH_PINS)):
        for path, text in pins:
            if text not in (base / path).read_text():
                print(f'FAIL pin {path}: {text.splitlines()[0].strip()}')
                return 1
    print(f'pins: {len(PINS)} AOSP verbatim in {aosp}, {len(OH_PINS)} OH verbatim in {oh}; '
          f'{len(SOURCE_AUDITS)} source audits')
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    cxx = os.environ.get('CXX') or shutil.which('clang++') or shutil.which('g++')
    if cxx is None:
        print('FAIL no C++ compiler (clang++ / g++); set CXX')
        return 1
    json_inc = oh / 'third_party/json/single_include'
    if not (json_inc / 'nlohmann/json.hpp').is_file():
        print(f'FAIL no nlohmann/json.hpp under {json_inc}')
        return 1
    texts = {p: p.read_text() for p in (PMA, APR, ISL, UQP, PKB, PMAP, IWC, CPP, BRIDGE, GSF_SELF, SELF_PERMISSION, D2F)}
    status, output = run_all(jdk, aosp, cxx, json_inc, texts)
    print(output, end='')
    if status != 'pass':
        print(f'host_pm_absent_package_test: FAIL ({status})')
        return 1
    records = re.findall(r'^GSF_BIND_METADATA (.+)$', output, re.M)
    if len(records) != 1 or not run_gsf_bind(jdk, aosp, texts[PMA], records[0]):
        print('host_pm_absent_package_test: FAIL (GSF bind preparation)')
        return 1
    if '--selftest-mutations' in sys.argv:
        # KILLED: the test fails; NOCOMPILE: javac / clang++ rejects the mutant; SURVIVED: the test passes;
        # ERROR: the harness itself could not run it (pattern not found exactly once, a slice not found, a crash)
        counts = {'KILLED': 0, 'NOCOMPILE': 0, 'SURVIVED': 0, 'ERROR': 0}
        for name, path, old, new in MUTATIONS:
            if texts[path].count(old) != 1:
                verdict = 'ERROR'
            else:
                mutated = dict(texts)
                mutated[path] = texts[path].replace(old, new)
                try:
                    status, _ = run_all(jdk, aosp, cxx, json_inc, mutated)
                    verdict = {'fail': 'KILLED', 'nocompile': 'NOCOMPILE', 'pass': 'SURVIVED', 'error': 'ERROR'}[status]
                except Exception as e:   # noqa: BLE001 -- reported, never counted as killed
                    print(f'  error: {e!r}')
                    verdict = 'ERROR'
            counts[verdict] += 1
            print(f'MUTATION {verdict} {name}')
        print('mutations: {}/{} killed, {} nocompile, {} survived, {} error'.format(
            counts['KILLED'], len(MUTATIONS), counts['NOCOMPILE'], counts['SURVIVED'], counts['ERROR']))
        if counts['KILLED'] != len(MUTATIONS):
            return 1
    print('host_pm_absent_package_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
