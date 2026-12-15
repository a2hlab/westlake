/*
 * PackageInfoBuilder.java
 *
 * OH-NATIVE BUNDLE CONVERTER ONLY (2026-08-24 native-conformance rewrite).
 *
 * Scope: OH bundles that have NO Android APK on the device (com.ohos.*,
 * system HAPs).  Those have no AndroidManifest, so no AOSP parser can describe
 * them; the only honest answer to an Android PackageManager query about them
 * is an explicit OH BundleInfo -> Android PackageInfo mapping, which is what
 * this class is.
 *
 * It is FORBIDDEN to route an Android package (anything for which
 * AndroidPackageResolver.locateApk() returns a path) through this class:
 * every field an Android app or the framework reads must come from the real
 * PackageParser (AndroidPackageResolver).  The entry points assert this.
 *
 * Field mapping authority: doc/design/core-service/package_manager_adapter_design_v2.html
 */
package adapter.packagemanager;

import adapter.activity.IntentWantConverter;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.ProviderInfo;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import adapter.core.AdapterLog;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

public class PackageInfoBuilder {

    private static final String TAG = "OH_PkgInfoBuilder";

    private PackageInfoBuilder() {}

    private static void assertOhNative(String packageName, PackageManagerAdapter.PackageReadRoute route) {
        if (AndroidPackageResolver.canResolveForFallback(packageName, route)) {
            throw new IllegalStateException("PackageInfoBuilder is OH-native only; "
                    + packageName + " has an APK and must go through AndroidPackageResolver");
        }
    }

    /**
     * Convert OH BundleInfo JSON (BMS via JNI) to Android PackageInfo.
     * Returns null when the JSON is empty/unparseable or names an Android package.
     */
    public static PackageInfo fromBundleInfo(String bundleInfoJson) {
        return fromBundleInfo(bundleInfoJson, PackageManagerAdapter.packageReadRoute());
    }

    static PackageInfo fromBundleInfo(String bundleInfoJson, PackageManagerAdapter.PackageReadRoute route) {
        if (bundleInfoJson == null || bundleInfoJson.isEmpty()) {
            AdapterLog.w(TAG, "Empty bundleInfoJson");
            return null;
        }
        try {
            return fromBundleInfoJson(new JSONObject(bundleInfoJson), route);
        } catch (JSONException e) {
            AdapterLog.e(TAG, "Failed to parse BundleInfo JSON", e);
            return null;
        }
    }

    public static PackageInfo fromBundleInfoJson(JSONObject json) throws JSONException {
        return fromBundleInfoJson(json, PackageManagerAdapter.packageReadRoute());
    }

    static PackageInfo fromBundleInfoJson(JSONObject json, PackageManagerAdapter.PackageReadRoute route)
            throws JSONException {
        String packageName = json.getString("name");
        assertOhNative(packageName, route);

        PackageInfo pi = new PackageInfo();
        pi.packageName = packageName;
        pi.versionCode = json.optInt("versionCode", 0);
        pi.versionName = json.optString("versionName", "");
        pi.applicationInfo = buildApplicationInfo(json, packageName, route);

        JSONArray abilities = json.optJSONArray("abilityInfos");
        if (abilities != null && abilities.length() > 0) {
            pi.activities = new ActivityInfo[abilities.length()];
            for (int i = 0; i < abilities.length(); i++) {
                pi.activities[i] = activityInfoFromAbility(abilities.getJSONObject(i),
                        packageName, pi.applicationInfo, route);
            }
        }

        JSONArray extensions = json.optJSONArray("extensionAbilityInfos");
        if (extensions != null && extensions.length() > 0) {
            buildExtensionInfos(extensions, pi);
        }

        JSONArray perms = json.optJSONArray("reqPermissions");
        if (perms != null && perms.length() > 0) {
            pi.requestedPermissions = new String[perms.length()];
            for (int i = 0; i < perms.length(); i++) {
                pi.requestedPermissions[i] = PermissionMapper.mapToAndroid(perms.getString(i));
            }
        }
        return pi;
    }

    private static ApplicationInfo buildApplicationInfo(JSONObject json, String packageName,
            PackageManagerAdapter.PackageReadRoute route) {
        ApplicationInfo ai = new ApplicationInfo();
        ai.packageName = packageName;

        JSONObject ohApp = json.optJSONObject("applicationInfo");
        if (ohApp == null) ohApp = new JSONObject();

        String process = ohApp.optString("process", "");
        ai.processName = process.isEmpty() ? packageName : process;

        String dataDir = ohApp.optString("dataDir", "");
        PackageDataDirs dirs = PackageDataDirs.resolve(
                dataDir.isEmpty() ? "/data/data/" + packageName : dataDir,
                route.d2());
        ai.dataDir = dirs.data;
        ai.deviceProtectedDataDir = dirs.device;
        ai.credentialProtectedDataDir = dirs.credential;

        // An OH bundle's code lives in its HAP directory; there is no APK.
        String codePath = ohApp.optString("codePath", "");
        ai.sourceDir = codePath;
        ai.publicSourceDir = codePath;
        ai.scanSourceDir = codePath;
        ai.scanPublicSourceDir = codePath;
        ai.nativeLibraryDir = ohApp.optString("nativeLibraryPath", "");
        // BMS records cpuAbi for an OH bundle that ships native libs; none
        // means no native code, which PMS also expresses as null.
        ai.primaryCpuAbi = AndroidPackageResolver.mapAbi(ohApp.optString("cpuAbi", ""));

        ai.uid = ohApp.optInt("uid", json.optInt("uid", -1));

        ai.versionCode = json.optInt("versionCode", 0);
        ai.longVersionCode = ai.versionCode;
        int targetVer = ohApp.optInt("apiTargetVersion", json.optInt("maxSdkVersion", 34));
        ai.targetSdkVersion = (targetVer >= 21 && targetVer <= 36) ? targetVer : 34;
        int compatVer = ohApp.optInt("apiCompatibleVersion", 24);
        ai.minSdkVersion = (compatVer >= 21 && compatVer <= 36) ? compatVer : 24;
        ai.compileSdkVersion = ai.targetSdkVersion;

        // OH resource ids are not Android resource ids (type byte 0x00):
        // leave every resource reference at 0 so platform defaults apply.
        String label = ohApp.optString("label", "");
        if (!label.isEmpty()) ai.nonLocalizedLabel = label;

        int flags = ApplicationInfo.FLAG_INSTALLED
                | ApplicationInfo.FLAG_SUPPORTS_SCREEN_DENSITIES;
        if (ohApp.optBoolean("debug", false)) flags |= ApplicationInfo.FLAG_DEBUGGABLE;
        if (ohApp.optBoolean("systemApp", false)) flags |= ApplicationInfo.FLAG_SYSTEM;
        ai.flags = flags;
        ai.enabled = ohApp.optBoolean("enabled", true);
        return ai;
    }

    /** OH AbilityInfo (BMS JSON) -> ActivityInfo for an OH-native ability. */
    public static ActivityInfo activityInfoFromAbility(JSONObject abilityJson,
            String packageName, ApplicationInfo appInfo) throws JSONException {
        return activityInfoFromAbility(abilityJson, packageName, appInfo, PackageManagerAdapter.packageReadRoute());
    }

    static ActivityInfo activityInfoFromAbility(JSONObject abilityJson,
            String packageName, ApplicationInfo appInfo,
            PackageManagerAdapter.PackageReadRoute route) throws JSONException {
        assertOhNative(packageName, route);
        ActivityInfo ai = new ActivityInfo();
        String abilityName = abilityJson.getString("name");
        ai.name = IntentWantConverter.abilityNameToClassName(packageName, abilityName);
        ai.packageName = packageName;
        ai.applicationInfo = appInfo;
        ai.processName = appInfo != null ? appInfo.processName : packageName;
        ai.exported = abilityJson.optBoolean("visible", false);
        ai.enabled = abilityJson.optBoolean("enabled", true);

        String launchMode = abilityJson.optString("launchMode", "STANDARD");
        ai.launchMode = "SINGLETON".equals(launchMode)
                ? ActivityInfo.LAUNCH_SINGLE_TASK : ActivityInfo.LAUNCH_MULTIPLE;

        switch (abilityJson.optString("orientation", "UNSPECIFIED")) {
            case "LANDSCAPE":
                ai.screenOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE; break;
            case "PORTRAIT":
                ai.screenOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT; break;
            default:
                ai.screenOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED; break;
        }
        return ai;
    }

    /**
     * BMS QueryAbilityInfos JSON array -> ResolveInfo list (OH-native abilities
     * matched by Want).  Android packages never appear here: their components
     * are resolved from their manifest by AndroidPackageResolver.
     */
    public static List<ResolveInfo> resolveInfosFromAbilityInfos(String abilityInfosJson) {
        return resolveInfosFromAbilityInfos(abilityInfosJson, PackageManagerAdapter.packageReadRoute());
    }

    static List<ResolveInfo> resolveInfosFromAbilityInfos(String abilityInfosJson,
            PackageManagerAdapter.PackageReadRoute route) {
        List<ResolveInfo> out = new ArrayList<>();
        if (abilityInfosJson == null || abilityInfosJson.isEmpty()) return out;
        try {
            JSONArray array = new JSONArray(abilityInfosJson);
            for (int i = 0; i < array.length(); i++) {
                JSONObject abilityJson = array.getJSONObject(i);
                String bundleName = abilityJson.optString("bundleName", "");
                if (bundleName.isEmpty() || AndroidPackageResolver.canResolveForFallback(bundleName, route)) {
                    continue;
                }
                ResolveInfo ri = new ResolveInfo();
                try {
                    ri.activityInfo = activityInfoFromAbility(abilityJson, bundleName, null, route);
                } catch (SecurityException | IllegalStateException unverified) {
                    if (route.admitted() || GmsPackageQueries.foreignCoreCandidate(bundleName, route)) {
                        continue;
                    }
                    throw unverified;
                }
                out.add(ri);
            }
        } catch (JSONException e) {
            AdapterLog.e(TAG, "resolveInfosFromAbilityInfos: parse error", e);
        }
        return out;
    }

    /**
     * One OH ExtensionAbility of type SERVICE -&gt; Android ServiceInfo.
     *
     * OH models an Android Service as an ExtensionAbility, not an Ability, so
     * this reads the bundle's <code>extensionAbilityInfos</code> rather than its
     * ability list -- the same source buildExtensionInfos already uses for
     * PackageInfo.services, kept as one helper so the two cannot drift.
     *
     * Returns null when the bundle has no SERVICE extension by that name, which
     * is the truthful answer for "this OH bundle exposes no such service".
     */
    public static ServiceInfo serviceInfoFromBundle(String bundleInfoJson,
            String packageName, String className, ApplicationInfo appInfo) {
        if (bundleInfoJson == null || bundleInfoJson.isEmpty()) return null;
        try {
            JSONObject json = new JSONObject(bundleInfoJson);
            JSONArray extensions = json.optJSONArray("extensionAbilityInfos");
            if (extensions == null) return null;
            for (int i = 0; i < extensions.length(); i++) {
                JSONObject ext = extensions.getJSONObject(i);
                if (!"SERVICE".equals(ext.optString("type", ""))) continue;
                String name = ext.optString("name", "");
                if (className != null && !className.equals(name)) continue;
                ServiceInfo si = new ServiceInfo();
                si.name = name;
                si.packageName = packageName;
                si.applicationInfo = appInfo;
                si.processName = appInfo != null ? appInfo.processName : packageName;
                si.exported = ext.optBoolean("visible", false);
                si.enabled = ext.optBoolean("enabled", true);
                return si;
            }
        } catch (JSONException e) {
            AdapterLog.e(TAG, "serviceInfoFromBundle: parse error", e);
        }
        return null;
    }

    /**
     * All SERVICE extensions of an OH bundle -&gt; ResolveInfo list.
     * Used as the OH-native leg of queryIntentServices, mirroring what
     * resolveInfosFromAbilityInfos does for activities.
     */
    public static List<ResolveInfo> serviceResolveInfosFromBundle(String bundleInfoJson,
            String packageName, ApplicationInfo appInfo) {
        List<ResolveInfo> out = new ArrayList<>();
        if (bundleInfoJson == null || bundleInfoJson.isEmpty()) return out;
        try {
            JSONObject json = new JSONObject(bundleInfoJson);
            JSONArray extensions = json.optJSONArray("extensionAbilityInfos");
            if (extensions == null) return out;
            for (int i = 0; i < extensions.length(); i++) {
                JSONObject ext = extensions.getJSONObject(i);
                if (!"SERVICE".equals(ext.optString("type", ""))) continue;
                ServiceInfo si = new ServiceInfo();
                si.name = ext.optString("name", "");
                si.packageName = packageName;
                si.applicationInfo = appInfo;
                si.processName = appInfo != null ? appInfo.processName : packageName;
                si.exported = ext.optBoolean("visible", false);
                si.enabled = ext.optBoolean("enabled", true);
                ResolveInfo ri = new ResolveInfo();
                ri.serviceInfo = si;
                out.add(ri);
            }
        } catch (JSONException e) {
            AdapterLog.e(TAG, "serviceResolveInfosFromBundle: parse error", e);
        }
        return out;
    }

    private static void buildExtensionInfos(JSONArray extensions, PackageInfo pi)
            throws JSONException {
        List<ServiceInfo> services = new ArrayList<>();
        List<ProviderInfo> providers = new ArrayList<>();
        for (int i = 0; i < extensions.length(); i++) {
            JSONObject ext = extensions.getJSONObject(i);
            String type = ext.optString("type", "");
            if ("SERVICE".equals(type)) {
                ServiceInfo si = new ServiceInfo();
                si.name = ext.getString("name");
                si.packageName = pi.packageName;
                si.applicationInfo = pi.applicationInfo;
                si.exported = ext.optBoolean("visible", false);
                services.add(si);
            } else if ("DATASHARE".equals(type)) {
                ProviderInfo pri = new ProviderInfo();
                pri.name = ext.getString("name");
                pri.packageName = pi.packageName;
                pri.applicationInfo = pi.applicationInfo;
                pri.exported = ext.optBoolean("visible", false);
                String uri = ext.optString("uri", "");
                if (uri.startsWith("datashare:///")) {
                    pri.authority = uri.substring("datashare:///".length());
                }
                providers.add(pri);
            }
            // STATICSUBSCRIBER -> BroadcastReceiver: not carried in PackageInfo arrays.
        }
        if (!services.isEmpty()) pi.services = services.toArray(new ServiceInfo[0]);
        if (!providers.isEmpty()) pi.providers = providers.toArray(new ProviderInfo[0]);
    }
}
