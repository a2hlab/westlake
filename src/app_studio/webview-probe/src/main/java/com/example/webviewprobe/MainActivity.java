package com.example.webviewprobe;

import android.app.Activity;
import android.content.pm.PackageInfo;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Base64;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.ConsoleMessage;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;

import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Set;

/**
 * Two WebViews load the same offline page (a data: URL): the top one is drawn by hwui (the WebView draw
 * functor, S3), the bottom one has LAYER_TYPE_SOFTWARE (Chromium's software draw, no functor).  Telling them
 * apart separates "the renderer produces content" (S2) from "the functor puts it on screen" (S3)
 * (evidence/fix-webview-provider/SCOPE-S2-inprocess.md section 4).
 *
 * Every line goes to logcat (tag WebViewProbe, Log.i): provider package, page lifecycle and errors, the page's
 * own console line, renderer state, and after 6 s a software capture of each view (View.draw into a Bitmap)
 * with its count of distinct colours on a 32 x 32 grid -- a blank view has 1.  The on-screen result (the hwui
 * path) is judged from a screenshot of the device.  No network, no user data.
 */
public class MainActivity extends Activity {
    private static final String TAG = "WebViewProbe";
    private static final String PAGE =
            "<!doctype html><html><head><meta name='viewport' content='width=device-width'>"
            + "<style>body{margin:0;font:48px sans-serif;background:#1565c0;color:#fff}"
            + "#b{height:120px;background:linear-gradient(90deg,#e53935,#43a047)}</style></head>"
            + "<body><div>LABEL</div><div id='b'></div><canvas id='c' width='300' height='150'></canvas>"
            + "<script>var x=document.getElementById('c').getContext('2d');x.fillStyle='#fdd835';"
            + "x.fillRect(20,20,260,110);console.log('page ready LABEL');</script></body></html>";

    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private final Runnable mCapture = this::capture;
    private WebView mHw;
    private WebView mSw;

    private static void log(String line) {
        Log.i(TAG, line);
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        log("start sdk=" + Build.VERSION.SDK_INT);
        try {
            PackageInfo p = WebView.getCurrentWebViewPackage();
            log("provider = " + (p == null ? "null" : p.packageName + " " + p.versionName));
        } catch (Throwable t) {
            log("provider -> " + t.getClass().getName() + ": " + t.getMessage());
        }

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        try {
            mHw = new WebView(this);
            mSw = new WebView(this);
        } catch (Throwable t) {
            log("new WebView -> " + t.getClass().getName() + ": " + t.getMessage());
            setContentView(root);
            return;
        }
        mSw.setLayerType(View.LAYER_TYPE_SOFTWARE, null);
        root.addView(mHw, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        root.addView(mSw, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);
        load(mHw, "HW");
        load(mSw, "SW");
        mHandler.postDelayed(mCapture, 6000);
    }

    @Override
    protected void onDestroy() {
        mHandler.removeCallbacks(mCapture);
        mHw = destroy(mHw);
        mSw = destroy(mSw);
        super.onDestroy();
    }

    /** Detaches and destroys a WebView (also what onRenderProcessGone requires); returns null for the field. */
    private static WebView destroy(WebView w) {
        if (w != null) {
            if (w.getParent() instanceof ViewGroup) ((ViewGroup) w.getParent()).removeView(w);
            w.destroy();
        }
        return null;
    }

    private void load(WebView w, final String label) {
        w.getSettings().setJavaScriptEnabled(true);
        w.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                log(label + " onPageStarted");
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                log(label + " onPageFinished progress=" + view.getProgress());
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                log(label + " onReceivedError " + err.getErrorCode() + " " + err.getDescription());
            }

            @Override
            public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                log(label + " onRenderProcessGone didCrash=" + detail.didCrash());
                // Returning true keeps the probe alive to report the other view, and obliges us to stop
                // using this one: detach and destroy it; capture() then reports it as gone.
                if (view == mHw) mHw = destroy(mHw);
                if (view == mSw) mSw = destroy(mSw);
                return true;
            }
        });
        w.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage m) {
                log(label + " console: " + m.message());
                return true;
            }
        });
        String html = PAGE.replace("LABEL", label);
        w.loadData(Base64.encodeToString(html.getBytes(StandardCharsets.UTF_8), Base64.NO_PADDING),
                "text/html", "base64");
    }

    private void capture() {
        report(mHw, "HW");
        report(mSw, "SW");
        log("done");
    }

    private void report(WebView w, String label) {
        if (w == null) {
            log(label + " renderer gone (or activity destroyed): view destroyed, not captured");
            return;
        }
        try {
            log(label + " renderProcess = " + (w.getWebViewRenderProcess() == null ? "null" : "present")
                    + " progress=" + w.getProgress() + " size=" + w.getWidth() + "x" + w.getHeight());
        } catch (Throwable t) {
            log(label + " renderProcess -> " + t.getClass().getName() + ": " + t.getMessage());
        }
        try {
            int wd = w.getWidth(), ht = w.getHeight();
            if (wd <= 0 || ht <= 0) {
                log(label + " capture skipped: view not laid out");
                return;
            }
            Bitmap b = Bitmap.createBitmap(wd, ht, Bitmap.Config.ARGB_8888);
            try {
                w.draw(new Canvas(b));
                Set<Integer> colours = new HashSet<>();
                for (int y = 0; y < 32; y++) {
                    for (int x = 0; x < 32; x++) {
                        colours.add(b.getPixel(x * wd / 32, y * ht / 32));
                    }
                }
                log(label + " capture " + wd + "x" + ht + " distinctColours=" + colours.size()
                        + String.format(" centre=#%08x", b.getPixel(wd / 2, ht / 2)));
            } finally {
                b.recycle();
            }
        } catch (Throwable t) {
            log(label + " capture -> " + t.getClass().getName() + ": " + t.getMessage());
        }
    }
}
