package adapter.webview;

/**
 * WV-2: the renderer-process answer behind WebViewDelegate.isMultiProcessEnabled()
 * (design: doc/design/core-service/webview_adapter_design_v3.html ch4 WV-2).
 *
 * AOSP 17 hard-codes isMultiProcessEnabled() to true, and the WebView provider
 * keys only off that answer: true appends "webview-sandboxed-renderer" and binds
 * the isolated SandboxedProcessService (refused on OH: no cross-process Android
 * services yet); false starts Chromium's own single-process branch, with the
 * renderer on Chrome_InProcRendererThread in the app process.
 *
 * Default: in-process (user decision 2026-11-18, DECISIONS row 98, WV-2
 * option A, after the board A/B wv2-ab-m01d02-20261118; ymote/westlake
 * hard-codes the same answer).  Only an explicit "true" in the OH parameter
 * brings back AOSP's multi-process renderer -- the escape hatch, kept for when
 * cross-process Android services exist; unset, empty, "default", "false" and
 * anything unrecognised mean in-process.  OH cannot delete a persist parameter,
 * so "default" is the explicit way back to the default:
 * `param set persist.oh_adapter.webview.multiprocess default`.  In-process, web content runs under the app
 * uid without the renderer sandbox.
 *
 * Pure Java so it can be host-tested (tool/tests/host_webview_wv2_test.py).
 */
final class WebViewMultiProcessPolicy {

    /**
     * OH parameter, the escape hatch (`param set ... true`).  Read on every call; the provider asks
     * once, while it is constructed, so a change takes effect at the next process start.
     */
    static final String PARAM = "persist.oh_adapter.webview.multiprocess";

    /** The parameter value, as read. */
    static final int RAW_UNSET = 0;
    static final int RAW_TRUE = 1;
    static final int RAW_FALSE = 2;
    static final int RAW_UNRECOGNISED = 3;
    /** "default": an explicit "use the default" (a persist parameter cannot be deleted). */
    static final int RAW_DEFAULT = 4;

    private WebViewMultiProcessPolicy() {
    }

    static int classify(String raw) {
        if (raw == null) return RAW_UNSET;
        String v = raw.trim();
        if (v.isEmpty()) return RAW_UNSET;
        if (v.equals("true")) return RAW_TRUE;
        if (v.equals("false")) return RAW_FALSE;
        if (v.equals("default")) return RAW_DEFAULT;
        return RAW_UNRECOGNISED;
    }

    static boolean multiProcess(String raw) {
        return classify(raw) == RAW_TRUE;
    }
}
