/*
 * PreinstalledApkInfoBuilder.java
 *
 * Registry of preinstalled Android system APKs (APKs that are not OH bundles
 * and therefore unknown to BMS), plus the WebView provider's PackageInfo
 * accessor used by WebViewUpdateServiceAdapter.
 *
 * 2026-08-24 native-conformance rewrite: this class no longer assembles any
 * PackageInfo/ApplicationInfo itself.  The 2026-08-18/19 hand-built version
 * (ApkLite identity + fields typed in by hand) crashed chromium three times on
 * fields it had not filled (dataDir, versionName, className — the last one is
 * AwBrowserProcess.initializeApkType doing applicationInfo.className
 * .toLowerCase(), the real root cause of the blank detail page).  The only
 * thing this class knows is WHERE the APK is and the appId PMS would have
 * registered for it; everything else comes from the real AOSP PackageParser
 * through AndroidPackageResolver.
 *
 * Design: doc/design/core-service/webview_adapter_design_v2.html ch5.
 */
package adapter.webview;

import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Process;
import android.os.UserHandle;
import adapter.core.AdapterLog;

import adapter.packagemanager.AndroidPackageResolver;

public final class PreinstalledApkInfoBuilder {

    private static final String TAG = "OH_WVUAdapter";

    public static final String PROVIDER_PACKAGE = "com.android.webview";
    public static final String WEBVIEW_APK_PATH =
            "/system/android/app/webview/webview.apk";

    private PreinstalledApkInfoBuilder() {
    }

    /**
     * APK path for a preinstalled Android system package, or null when the
     * package is not one.  Consulted by AndroidPackageResolver.locateApk()
     * before the OH BMS route.
     */
    public static String apkPathFor(String packageName) {
        if (PROVIDER_PACKAGE.equals(packageName)) return WEBVIEW_APK_PATH;
        return null;
    }

    /**
     * appId a preinstalled system package would hold in PMS' packages.xml:
     * AOSP hands every /system package an appId >= FIRST_APPLICATION_UID via
     * AppIdSettingMap.acquireAndRegisterNewAppId (Settings.java:1293).  OH has
     * no PMS registry for Android system APKs, so this table is that registry
     * -- deterministic per package, as packages.xml is.
     */
    private static final int WEBVIEW_APP_ID = Process.FIRST_APPLICATION_UID;

    /**
     * uid for a preinstalled system package, or -1 when the package is not
     * one.  Same user as the host (createApplicationContext derives the
     * UserHandle from application.uid, ContextImpl.java:2623) and never the
     * host's own uid (LoadedApk:396/1367 key "same app" off uid == myUid; the
     * provider is a different app on AOSP too).  Consulted by
     * AndroidPackageResolver.devicePathsFor() instead of the OH BMS route,
     * which cannot know a non-bundle.
     */
    public static int uidFor(String packageName) {
        if (!PROVIDER_PACKAGE.equals(packageName)) return -1;
        return UserHandle.getUid(UserHandle.getUserId(Process.myUid()), WEBVIEW_APP_ID);
    }

    /**
     * The WebView provider PackageInfo exactly as PMS would hand it to
     * WebViewFactory (WebViewFactory.java:444-454 needs signatures + metaData):
     * real PackageParser output plus device paths.  Null when the APK is
     * absent or unparsable (the caller reports through the provider chain's
     * normal failure path — no exception thrown here).
     */
    public static PackageInfo getWebViewPackageInfo() {
        PackageInfo pi = AndroidPackageResolver.getPackageInfo(PROVIDER_PACKAGE,
                PackageManager.GET_META_DATA | PackageManager.GET_SIGNATURES
                | PackageManager.GET_SIGNING_CERTIFICATES
                | PackageManager.GET_SHARED_LIBRARY_FILES);
        if (pi == null) {
            AdapterLog.e(TAG, "provider PackageInfo unavailable: " + WEBVIEW_APK_PATH
                    + " missing or failed to parse");
        }
        return pi;
    }
}
