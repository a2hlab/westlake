package adapter.webview;

import android.content.pm.PackageInfo;
import adapter.core.AdapterLog;
import android.webkit.IWebViewUpdateService;
import android.webkit.WebViewFactory;
import android.webkit.WebViewProviderInfo;
import android.webkit.WebViewProviderResponse;

/**
 * In-process implementation of the "webviewupdate" service semantics for the
 * OH adapter environment (design: doc/design/core-service/
 * webview_adapter_design_v2.html ch5).
 *
 * There is no Android system_server on this system, so the binder service
 * WebViewFactory depends on (WebViewFactory.java:421, hard dependency with no
 * static fallback) is provided as a local object instead: the patched
 * WebViewFactory.getUpdateServiceUnchecked() returns this instance, turning
 * every AIDL call into an in-process direct call.
 *
 * Semantic model: SINGLE FIXED PROVIDER. Exactly one WebView provider exists
 * (com.android.webview, preinstalled at a fixed /system path, never updated
 * through package management, never user-switchable). Under that model every
 * one of the 8 IWebViewUpdateService methods below (AOSP 17) has a complete, truthful
 * implementation — none of them is a stub:
 *   - waitForAndGetProvider(): no waiting semantics exist (the provider is
 *     always installed and relro preparation does not apply — the client
 *     accepts that per WebViewFactory.java:425-426), so the answer is
 *     immediate.
 *   - getDefaultWebViewPackage(): the single provider is the default one.
 *   (isMultiProcessEnabled / enableMultiProcess were removed in AOSP 17.)
 *   - changeProviderAndSetting(): the method contract is "return the provider
 *     actually in effect after the request"; with one provider that is always
 *     the current package name, whatever was requested.
 *   - notifyRelroCreationCompleted(): no relro creator process exists, so
 *     there is never a completion event to record; the legitimate action is
 *     none (logged for traceability).
 */
// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class WebViewUpdateServiceAdapter extends IWebViewUpdateService.Stub
        implements IWebViewUpdateService {

    private static final String TAG = "OH_WVUAdapter";

    private static volatile WebViewUpdateServiceAdapter sInstance;

    /** Reflective entry used by the WebViewFactory.java patch. */
    public static WebViewUpdateServiceAdapter getInstance() {
        if (sInstance == null) {
            synchronized (WebViewUpdateServiceAdapter.class) {
                if (sInstance == null) {
                    sInstance = new WebViewUpdateServiceAdapter();
                }
            }
        }
        return sInstance;
    }

    private WebViewUpdateServiceAdapter() {
    }

    /**
     * Reflective entry used by the WebViewDelegate.java patch (WV-2): whether
     * the provider runs its renderer out of process.  The parameter is read on
     * every call; the provider asks once, while it is constructed, so a change
     * takes effect at the next process start.  Mapping and reasons:
     * WebViewMultiProcessPolicy.
     */
    public static boolean isMultiProcessEnabled() {
        String raw = adapter.packagemanager.PackageManagerAdapter.getOhSystemProperty(
                WebViewMultiProcessPolicy.PARAM, "");
        boolean multiProcess = WebViewMultiProcessPolicy.multiProcess(raw);
        if (WebViewMultiProcessPolicy.classify(raw) == WebViewMultiProcessPolicy.RAW_UNRECOGNISED) {
            AdapterLog.w(TAG, "isMultiProcessEnabled: unrecognised " + WebViewMultiProcessPolicy.PARAM
                    + "='" + raw + "', using the in-process renderer (only \"true\" selects multi-process)");
        }
        AdapterLog.i(TAG, "isMultiProcessEnabled: " + WebViewMultiProcessPolicy.PARAM + "='" + raw
                + "' -> " + multiProcess);
        return multiProcess;
    }

    // ------------------------------------------------------------------
    // Provider resolution
    // ------------------------------------------------------------------

    @Override
    public WebViewProviderResponse waitForAndGetProvider() {
        PackageInfo pi = PreinstalledApkInfoBuilder.getWebViewPackageInfo();
        if (pi == null) {
            // Mirror the server-side failure contract
            // (WebViewUpdateServiceImpl.java:263-264) instead of throwing, so
            // the client reports through its normal path
            // (WebViewFactory.java:425-429 -> MissingWebViewPackageException).
            AdapterLog.e(TAG, "waitForAndGetProvider: provider APK not available at "
                    + PreinstalledApkInfoBuilder.WEBVIEW_APK_PATH);
            return new WebViewProviderResponse(null,
                    WebViewFactory.LIBLOAD_FAILED_LISTING_WEBVIEW_PACKAGES);
        }
        AdapterLog.i(TAG, "waitForAndGetProvider: " + pi.packageName
                + " versionCode=" + pi.getLongVersionCode());
        return new WebViewProviderResponse(pi, WebViewFactory.LIBLOAD_SUCCESS);
    }

    @Override
    public PackageInfo getCurrentWebViewPackage() {
        return PreinstalledApkInfoBuilder.getWebViewPackageInfo();
    }

    @Override
    public String getCurrentWebViewPackageName() {
        return PreinstalledApkInfoBuilder.PROVIDER_PACKAGE;
    }

    @Override
    public WebViewProviderInfo[] getValidWebViewPackages() {
        return allProviders();
    }

    @Override
    public WebViewProviderInfo[] getAllWebViewPackages() {
        return allProviders();
    }

    private static WebViewProviderInfo[] allProviders() {
        // Single-element universe, aligned with the AOSP default provider
        // entry (config_webview_packages.xml:17-21). Signature list is empty:
        // in WebViewProviderInfo an empty list means "no release-signature
        // restriction", which is truthful here — validity of the preinstalled
        // provider is established by this service itself, not by a signature
        // whitelist.
        return new WebViewProviderInfo[] {
                new WebViewProviderInfo(PreinstalledApkInfoBuilder.PROVIDER_PACKAGE,
                        "Android WebView", true /* availableByDefault */,
                        false /* isFallback */, null /* signatures */),
        };
    }

    @Override
    public String changeProviderAndSetting(String newProvider) {
        if (newProvider != null
                && !PreinstalledApkInfoBuilder.PROVIDER_PACKAGE.equals(newProvider)) {
            AdapterLog.w(TAG, "changeProviderAndSetting(" + newProvider
                    + "): single-provider environment, provider is fixed");
        }
        return PreinstalledApkInfoBuilder.PROVIDER_PACKAGE;
    }

    // ------------------------------------------------------------------
    // Relro lifecycle (not applicable on this system)
    // ------------------------------------------------------------------

    @Override
    public void notifyRelroCreationCompleted() {
        // No relro creator process exists in this environment; there is no
        // state to advance. Logged so an unexpected caller stays visible.
        AdapterLog.i(TAG, "notifyRelroCreationCompleted: no relro flow in this environment");
    }

    // ------------------------------------------------------------------
    // AOSP 17 (R-036)
    // ------------------------------------------------------------------

    /** The single fixed provider is, by definition, the default one. */
    @Override
    public WebViewProviderInfo getDefaultWebViewPackage() {
        return allProviders()[0];
    }
}
