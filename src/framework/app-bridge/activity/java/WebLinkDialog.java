/*
 * WebLinkDialog.java
 *
 * Ported from upstream commits c970427 & b6361f3: in-app WebView dialog fallback when an
 * implicit ACTION_VIEW http(s):// Intent has no installed OHOS browser handler
 * (OH_RESOLVE_ABILITY_ERR / OH_RESOLVE_APP_ERR / OH_ERR_IMPLICIT_START_ABILITY_FAIL).
 *
 * Security & AOSP contract:
 *   - Only fires for implicit http(s) VIEW Intents (no component and no explicit package).
 *     Explicit package links keep AOSP's ActivityNotFoundException when that package is absent.
 *   - Non-http(s) navigations inside the WebView (e.g. OAuth custom-scheme redirects) are
 *     handed back to Activity.startActivity(ACTION_VIEW, next) and dismiss the dialog.
 *   - Logs never print raw URI query/fragment payloads (OAuth code/token redaction).
 */
package adapter.activity;

import android.app.Activity;
import android.app.ActivityThread;
import android.app.Dialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.view.ViewGroup;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import adapter.core.AdapterLog;

final class WebLinkDialog {
    private static final String TAG = "WL_WebLink";

    private WebLinkDialog() {}

    /** True iff intent is an implicit VIEW of an http or https URI (no component/package). */
    static boolean opensWebLink(Intent intent) {
        if (intent == null) return false;
        if (!Intent.ACTION_VIEW.equals(intent.getAction())) return false;
        if (intent.getComponent() != null) return false;
        String pkg = intent.getPackage();
        if (pkg != null && !pkg.isEmpty()) return false;
        return isWeb(intent.getData());
    }

    static boolean isWeb(Uri uri) {
        String scheme = uri != null ? uri.getScheme() : null;
        return "http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme);
    }

    /**
     * Show {@code uri} in a full-screen dialog over the caller Activity (or current foreground
     * Activity) on the main Looper. Returns false if no live Activity is available to host it.
     */
    static boolean show(Uri uri, IBinder resultTo) {
        if (!isWeb(uri)) return false;
        ActivityThread thread = ActivityThread.currentActivityThread();
        if (thread == null) return false;
        Activity over = resultTo != null ? thread.getActivity(resultTo) : null;
        if (over == null || over.isFinishing() || over.isDestroyed()) {
            IBinder fg = LifecycleAdapter.getForegroundToken();
            over = fg != null ? thread.getActivity(fg) : null;
        }
        if (over == null || over.isFinishing() || over.isDestroyed()) return false;
        final Activity activity = over;
        new Handler(Looper.getMainLooper()).post(() -> open(activity, uri));
        return true;
    }

    private static void open(final Activity activity, final Uri uri) {
        if (activity.isFinishing() || activity.isDestroyed()) {
            AdapterLog.i(TAG, "Web link skipped because its activity is gone");
            return;
        }
        try {
            final Dialog dialog = new Dialog(activity, android.R.style.Theme_DeviceDefault_Light_NoActionBar);
            final WebView web = new WebView(activity);
            web.getSettings().setJavaScriptEnabled(true);
            web.getSettings().setDomStorageEnabled(true);
            web.setWebViewClient(new WebViewClient() {
                @Override
                public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                    Uri next = request != null ? request.getUrl() : null;
                    if (next == null || isWeb(next)) return false;
                    try {
                        activity.startActivity(new Intent(Intent.ACTION_VIEW, next));
                    } catch (Throwable throwable) {
                        AdapterLog.i(TAG, "Redirect failed: " + throwable.getClass().getSimpleName());
                    }
                    dialog.dismiss();
                    return true;
                }
            });
            dialog.setContentView(web, new ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
            dialog.setOnDismissListener(d -> {
                try {
                    web.destroy();
                } catch (Throwable ignored) { }
            });
            dialog.show();
            web.loadUrl(uri.toString());
            AdapterLog.i(TAG, "Web link opened over " + activity.getComponentName()
                    + " target=" + ActivityAffinityLogic.redactUriForLog(uri.toString()));
        } catch (Throwable throwable) {
            AdapterLog.w(TAG, "Web link failed: " + throwable.getClass().getSimpleName());
        }
    }
}
