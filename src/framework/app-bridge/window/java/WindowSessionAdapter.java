/*
 * WindowSessionAdapter.java
 *
 * Replaces IWindowSessionBridge (InvocationHandler pattern) with a direct
 * class inheritance approach extending IWindowSession.Stub.
 *
 * Routes Android IWindowSession calls to OpenHarmony ISession /
 * ISceneSessionManager system services via JNI.
 *
 * Methods are categorized as:
 *   [BRIDGED] - Mapped to OH equivalent via native call
 *   [STUB]    - No OH equivalent, returns safe default
 */
package adapter.window;

import adapter.window.InputEventBridge;

import android.content.ClipData;
import android.content.res.Configuration;
import android.graphics.Point;
import android.graphics.Rect;
import android.graphics.Region;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteCallback;
import android.os.RemoteException;
import adapter.core.AdapterLog;
import android.util.MergedConfiguration;
import android.view.DisplayCutout;
import android.view.InputChannel;
import android.view.IWindow;
import android.view.IWindowId;
import android.view.IWindowSession;
import android.view.MotionEvent;
import android.view.InsetsSource;
import android.view.InsetsSourceControl;
import android.view.InsetsState;
import android.view.Surface;
import android.view.SurfaceControl;
import android.view.WindowManager;
import android.view.WindowRelayoutResult;
import android.view.inputmethod.ImeTracker;
import android.window.ClientWindowFrames;
import android.window.OnBackInvokedCallbackInfo;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Adapter that bridges Android's IWindowSession to OpenHarmony's
 * ISession + ISceneSessionManager.
 *
 * Extends IWindowSession.Stub directly instead of using an InvocationHandler
 * proxy, providing compile-time safety for all 42 AIDL methods.
 */
// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public class WindowSessionAdapter extends IWindowSession.Stub implements IWindowSession {

    private static final String TAG = "OH_WSAdapter";

    private final long mOhSession;

    // 2026-07-01 Phase 1b: process-wide handle so WindowCallbackBridge (the OH IWindow
    // rect callback) can push a display-rotation resize into this adapter. One adapter
    // per app process (WindowManagerGlobal caches the session), so a static handle is
    // unambiguous. See orientation_adapter_design.html.
    private static volatile WindowSessionAdapter sInstance;

    // All per-session state lives on WindowSessionRecord; the two indices below
    // are the only way to reach it, and dropping both entries drops all of it.
    // Adding a field to the record needs no cleanup change anywhere.
    //   mByWindow   IWindow.asBinder() -> record  (every App-side call arrives with this)
    //   mBySession  OH sessionId       -> record  (every OH-side and internal path)
    private final Map<IBinder, WindowSessionRecord> mByWindow =
            new java.util.concurrent.ConcurrentHashMap<>();
    private final Map<Integer, WindowSessionRecord> mBySession =
            new java.util.concurrent.ConcurrentHashMap<>();
    /** Per-window IWindowId tokens returned by getWindowId(IBinder) (RC-21). */
    private final Map<IBinder, WindowIdImpl> mWindowIds =
            new java.util.concurrent.ConcurrentHashMap<>();

    // Phase A-0 (2026-08-24, Input design ch8.5): SHADOW frame computation.
    // Runs AOSP's own android.view.WindowLayout.computeFrames (the code WMS and
    // ViewRootImpl use) beside the adapter's current fixed (0,0,W,H) frame and
    // logs both, so the true frame of main / dialog / popup windows on this
    // device is known before any behavior change.  No behavior change here.
    private final android.view.WindowLayout mShadowLayout = new android.view.WindowLayout();

    // 2026-05-25 (a) fix — per-session persistent SurfaceControl, mirroring AOSP
    // WMS WindowStateAnimator.mSurfaceController (createSurfaceLocked() reuses it;
    // relayoutWindow copies it into outSurfaceControl on every call).  Returning
    // the SAME SurfaceControl handle across relayouts makes ViewRootImpl's
    // BLASTBufferQueue.isSameSurfaceControl() == true → BBQ.update() instead of
    // destroy+recreate → the hwui RenderThread keeps one EGLSurface and does NOT
    // re-run eglCreateWindowSurface on an already-bound window (the same-process
    // SecondActivity 2nd-window abort).  Keyed by OH sessionId.

    // 2026-06-01 (BBQ-null crash fix): per-session last viewVisibility passed to
    // relayout.  When a window goes non-VISIBLE (minimize → Activity onStop →
    // GONE), ViewRootImpl runs renderer.pause()+destroySurface() → mBlastBufferQueue
    // = null.  On the hidden→VISIBLE restore the persistent SurfaceControl makes
    // relayout look "unchanged", so ViewRootImpl neither pauses the RenderThread
    // (to drain in-flight frames) nor re-runs the full surface setup — an in-flight
    // RT frame's onFrameDraw then calls applyPendingTransactions() on the null BBQ
    // (ViewRootImpl.java:4601) → JNI NPE abort after a few minimize/restore cycles.
    // Reporting RELAYOUT_RES_SURFACE_CHANGED on the non-VISIBLE→VISIBLE edge makes
    // ViewRootImpl pause+drain the RT and recreate the BBQ (steady-state VISIBLE→
    // VISIBLE relayouts still do NOT set it, avoiding the 2026-05-25 churn abort).

    // 2026-05-26 Layer-1 fix — per-session last reverse-pushed window size,
    // packed as ((long)w << 32) | (h & 0xffffffffL).  The IWindow.resized
    // reverse-push now fires ONLY when this size actually changes, mirroring
    // AOSP WMS (which calls IWindow.resized only on a real server-side frame
    // change, never every relayout).  Pushing every relayout with
    // forceLayout=true perpetually re-armed ViewRootImpl.mForceNextWindowRelayout
    // → requestLayout → relayout → push → infinite relayout oscillation.

    // Insets fix (2026-09-01, gallery cold-start covered search bar): per-session
    // last non-empty system-bar rects from OH GetAvoidAreaByType.  OH answers an
    // empty avoid area for a hidden window; delivering that empty InsetsState
    // erased the app's correct state.  Last good rects are re-delivered instead.

    // Deterministic steady-state insets push (2026-09-01 round 2): deliveries
    // inside the app's FIRST traversal (addToDisplay out-param or the first
    // relayout out-param) demonstrably never make gallery pad, and a repeat of
    // an identical state is refused by InsetsController.onStateChanged:849 —
    // so the one real transition (empty -> bars) is held back and pushed via
    // IWindow.insetsControlChanged right after the first traversal, the same
    // consumer path the accidental hide/show cure was observed to use.

    // 2026-06-01 issue-1 (flicker): sessionId -> owning activity token, recorded
    // when the window relayouts VISIBLE (its owner is then foreground; attrs.token
    // is null in the relayout path).  Used to decide covered (keep) vs minimized
    // (remove) when the window later hides.

    // 2026-06-02 deterministic show-before-hide.  Sessions whose RemoveWindow was
    // DEFERRED because they were covered by a newer foreground sibling (a window
    // relayouts GONE before the covering window's relayout VISIBLE arrives).  The
    // deferred removal is flushed (RemoveWindow) when ANY window is next shown
    // (the coverer is then composited on top -> no launcher gap), so a covered
    // window is removed promptly instead of lingering to be revealed on
    // home/back-to-desktop.  Event-driven (no timer) -> no race.

    // DIM (AOSP FLAG_DIM_BEHIND): sessions with an active dim background color, so
    // the dim is cleared exactly once when the flagged window hides or drops the
    // flag (and never churned on unchanged-attrs relayouts).  See relayout below.

    /** Flush deferred hides — RemoveWindow each covered window now that a coverer is up. */
    private void flushDeferredHides() {
        for (WindowSessionRecord r : new java.util.ArrayList<>(mBySession.values())) {
            if (!r.deferredHide) continue;
            r.deferredHide = false;
            int sid = r.sessionId;
            sPendingFocusSessions.remove(sid);
            int rc = nativeHideWindow(sid);
            if (rc == 0) {
                MainSessionForegroundResyncLogic.noteClientHidden(sid);
            }
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA-relayout] flush deferred hide session=" + sid + " rc=" + rc);
        }
    }

    private static native long nativeGetOHSessionService();
    /**
     * Spec: doc/window_manager_ipc_adapter_design.html §3.1.5.2 / §3.1.5.6.1
     * - bundleName/abilityName/moduleName: SCB decoration / theme routing (§3.1.4.2)
     * - ohTokenAddr: OH AbilityRecord token raw pointer; lookup via
     *   adapter.core.OhTokenRegistry.findOhToken(attrs.token).
     *   Native side reinterpret_cast → sptr<IRemoteObject> → CreateAndConnect
     *   with property->SetTokenState(true). Pre-fix value 0 meant "no token";
     *   non-zero closes the §3.1.4.6.3 流转断点.
     * Returns int[6]: {sessionId, surfaceNodeId, displayId, w, h, wsErrCode}
     *   wsErrCode = 0 on success, OH WSError integer on failure (§3.1.5.6.2)
     */
    private static native int[] nativeCreateSession(Object androidWindow,
            String bundleName, String abilityName, String moduleName,
            String windowName,
            int androidWindowType, int displayId,
            int requestedWidth, int requestedHeight,
            int androidOrientation,
            // L1 (focus_key_dispatch_design_v2 6.1): the raw LayoutParams flags.
            // Only FLAG_NOT_FOCUSABLE is consumed today, to drive OH
            // WindowProperty.SetFocusable -- OH refuses RequestFocus when
            // GetFocusable() is false, which is why every RequestFocus so far
            // returned rc=1.
            int androidWindowFlags,
            long ohTokenAddr,
            int parentWindowId);
    private static native int nativeUpdateSessionRect(int sessionId,
            int x, int y, int width, int height);
    private static native int nativeNotifyDrawingCompleted(int sessionId);
    private static native void nativeDestroySession(int sessionId);
    // 2026-05-19: visibility transition helpers — counterpart to AddWindow at
    // session creation.  Called from relayout based on viewVisibility arg.
    // See oh_window_manager_client.cpp::hideWindow / showWindow for design
    // notes (in-App-process C++ cache, idempotent at native layer).
    private static native int nativeHideWindow(int sessionId);
    private static native int nativeShowWindow(int sessionId);
    private static native int nativeRequestFocus(int sessionId);
    private static native int nativeRequestFocusByOhToken(long ohTokenAddr);
    // OH-native main-window back: ISession::RequestSessionBack(moveToBackground).
    private static native int nativeRequestSessionBack(int sessionId, boolean moveToBackground);
    // OH-native terminateSelf under SceneBoard: ISession::TerminateSession.
    private static native int nativeTerminateSession(int sessionId, int resultCode);
    private static native int nativeTerminateSessionWithResult(int sessionId, int resultCode,
            String action, String uri, String type, String extrasJson, boolean hasData);
    // Runtime orientation change for an existing main window: WindowProperty
    // .SetRequestedOrientation + UpdateProperty(ACTION_UPDATE_ORIENTATION)
    // (orientation_adapter_design_v2 ch.5 / R4).
    private static native int nativeUpdateSessionOrientation(int sessionId, int androidOrientation);
    // System-bar visibility requested by the App (requestedVisibleTypes) ->
    // this OH window's SystemBarProperty.enable_ for status / navigation bar
    // (Window_Lifecycle_Manangent_design_v2 5.12).
    private static native int nativeSetSystemBarEnable(int sessionId, boolean statusEnable, boolean navEnable);

    /**
     * Re-take OH input focus for a session's window (design
     * focus_key_dispatch_design_v2 6.1, layer L2).
     *
     * Called from the activity domain when an Activity reaches the foreground.
     * Focus lives in the window domain, so the call is routed through here
     * rather than having the activity adapter reach into window natives.
     *
     * Silent about failures on purpose: every negative return from the native
     * side is a deliberate skip (unknown session, window not shown yet, a
     * same-token dialog holding focus) and is already logged there with the
     * reason.
     */
    public static void requestFocusForSession(int sessionId) {
        if (sessionId <= 0) {
            return;   // R2: no valid mapping -> do not guess a window
        }
        try {
            int rc = nativeRequestFocus(sessionId);
            if (rc == 0) {
                sPendingFocusSessions.remove(sessionId);
            }
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "requestFocusForSession: native unavailable, session=" + sessionId, e);
        }
    }

    /**
     * L2 entry used by the activity domain, which holds an OH ability token
     * rather than a session id.  The window lookup happens natively, where the
     * session table already records each window's ohTokenAddr — the Java-side
     * OhTokenRegistry.getMainSessionId is an SCB-only surface that nothing
     * writes on this device (see addToDisplay's note), so it cannot be used.
     */
    public static void requestFocusForOhToken(long ohTokenAddr) {
        if (ohTokenAddr == 0) {
            return;   // R2
        }
        try {
            int rc = nativeRequestFocusByOhToken(ohTokenAddr);
            int sid = resolveMainSessionIdForOhToken(ohTokenAddr);
            if (rc == 0) {
                if (sid > 0) sPendingFocusSessions.remove(sid);
            } else if (sid > 0) {
                // r5l: Foreground focus arrived before relayout called nativeShowWindow
                // (e.g. Unity/SurfaceView warm BG->FG ret=8 on #518/#589). Remember this
                // session and replay once immediately after nativeShowWindow succeeds.
                sPendingFocusSessions.add(sid);
            }
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "requestFocusForOhToken: native unavailable", e);
        }
    }

    private static int resolveMainSessionIdForOhToken(long ohTokenAddr) {
        int sid = persistentIdForOhToken(ohTokenAddr);
        if (sid > 0) return sid;
        WindowSessionAdapter self = sInstance;
        android.os.IBinder actToken = adapter.core.OhTokenRegistry.findByOhToken(ohTokenAddr);
        if (self != null && actToken != null) {
            for (WindowSessionRecord r : self.mBySession.values()) {
                if (actToken.equals(r.activityToken) && r.parentSessionId <= 0) {
                    return r.taskSessionId > 0 ? r.taskSessionId : r.sessionId;
                }
            }
        }
        return -1;
    }

    private static void replayPendingFocusAfterShow(int sessionId) {
        if (sessionId <= 0 || !sPendingFocusSessions.remove(sessionId)) return;
        try {
            int rc = nativeRequestFocus(sessionId);
            AdapterLog.i(TAG, "[OH_WSA-relayout] replayed deferred focus after show session="
                    + sessionId + " rc=" + rc);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "replayPendingFocusAfterShow: native unavailable, session=" + sessionId, e);
        }
    }
    private static native long nativeGetSurfaceNodeId(int sessionId);
    // P5-41 semantic alignment: OH WMS system-bar avoid area as
    // {statusL,statusT,statusR,statusB, navL,navT,navR,navB} for the InsetsState.
    private static native int[] nativeGetSystemBarInsets(int sessionId);
    private static native int nativeInjectTouchEvent(int sessionId, int action,
            float x, float y, long downTime, long eventTime);

    // Surface bridge native methods
    private static native boolean nativeCreateOHSurface(int sessionId, String windowName,
            int width, int height, int format,
            // SB-3 v2 (2026-08-18): original AOSP surfaceInsets, read from
            // LayoutParams.ohSurfaceInsets (ViewRootImpl captures them there and
            // clears surfaceInsets so content draws at the buffer origin).  The
            // bridge converts them into an RS window shadow (elevation = si/2)
            // on the session's surface node; geometry stays frame-sized at (0,0).
            // 0 for non-elevated windows (main/popup) -> no shadow.
            int siL, int siT, int siR, int siB);
    private static native long nativeGetSurfaceHandle(int sessionId,
            int width, int height, int format);
    private static native void nativeNotifySurfaceDrawingCompleted(int sessionId);
    private static native void nativeUpdateSurfaceSize(int sessionId, int x, int y, int width, int height);
    private static native void nativeDestroyOHSurface(int sessionId);
    // DIM (AOSP FLAG_DIM_BEHIND minimal verification): set a semi-transparent
    // black background color on this session's window node. argb A = dimAmount*255.
    // Dim / blur-behind layer of the task windowId belongs to (P2.2): one frame
    // of its appearance; alpha 0 and blur 0 remove it.  Any thread.
    // taskKey: the task's main session; windowId -1: no dimming window left,
    // the layer keeps its place (AOSP: the dim animates out where it is).
    private static native int nativeSetDim(int taskKey, int windowId, int rgb, float alpha, float blurRadius);

    /** DimAnimator's frame sink (its own thread). */
    static int setDimLayer(int taskKey, int windowId, int rgb, float alpha, float blurRadius) {
        try {
            return nativeSetDim(taskKey, windowId, rgb, alpha, blurRadius);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeSetDim unavailable", e);
            return -1;
        }
    }
    private static native int[] nativeDequeueBuffer(long producerHandle,
            int width, int height, int format, long usage);
    private static native int nativeQueueBuffer(long producerHandle, int slot, int fenceFd,
            long timestamp, int cropLeft, int cropTop, int cropRight, int cropBottom);
    private static native int nativeCancelBuffer(long producerHandle, int slot, int fenceFd);
    // Stamps the authoritative window sessionId onto a relayout-built
    // SurfaceControl (impl: window_session_adapter.cpp -> surfacecontrol_bridge
    // oh_sc_attach_session).  Replaces the process-global "last created
    // session" guess, which mis-stamped the dialog SC in multi-window
    // processes (Toutiao splash dialog+main -> second eglCreateWindowSurface
    // on the same OHNativeWindow rejected by Mali -> hwui abort).
    private static native void nativeAttachSessionToSc(long scHandle, int sessionId);

    // ---- Android task windows (Android_Task_InProcess_design 5.4, stage T1) ----
    // One Android task = one OH session.  The main window of an Activity started
    // in-process is attached to its task's session as an extra child surface
    // (alias window id >= 0x40000000); all per-window natives accept the alias,
    // session-level natives resolve it to the session.  nativeShowWindow /
    // nativeHideWindow / nativeDestroySession are only ever called with the
    // ROOT session id.
    /** Returns int[6] like nativeCreateSession: {id, surfaceNode, displayId, w, h, wsErr}; id<0 = failure. */
    private static native int[] nativeAttachTaskWindow(int sessionId, String windowName);
    private static native void nativeDetachTaskWindow(int windowId);
    private static native int nativeSetTaskWindowVisible(int windowId, boolean visible);
    private static native int nativeMoveTaskWindowToTop(int windowId);
    /** Session persistentId of the main window connected with this OH ability token; -1 unknown. */
    private static native int nativeGetPersistentIdForOhToken(long ohTokenAddr);

    /**
     * Root window binder -> task session id, for every main window that
     * connected a task's session.  Kept after that window is removed while the
     * session lives on (WindowCallbackBridge stays bound to the root window and
     * fans session callbacks out through it); dropped with the session.
     */
    private final Map<IBinder, Integer> mTaskRootWindows =
            new java.util.concurrent.ConcurrentHashMap<>();

    // RC-54: OH root sessions that have already received DrawingCompleted +
    // RemoveStartingWindow.  When a trampoline root Activity (e.g. SplashActivity)
    // starts an in-process Activity before drawing its own first frame, the first
    // drawn extra task window triggers nativeNotifyDrawingCompleted(taskSessionId)
    // once so SceneBoard's StartingWindow does not stay permanently over the task.
    private final java.util.Set<Integer> mNotifiedDrawingSessions =
            java.util.concurrent.ConcurrentHashMap.newKeySet();

    /**
     * Creates a new WindowSessionAdapter.
     */
    public WindowSessionAdapter() {
        mOhSession = nativeGetOHSessionService();
        if (AdapterLog.on(AdapterLog.INFO)) AdapterLog.i(TAG, "WindowSessionAdapter created, ohSession=0x" + Long.toHexString(mOhSession));
        sInstance = this;
    }

    /** Phase 1b: process-wide handle for WindowCallbackBridge (OH IWindow rect callback). */
    public static WindowSessionAdapter getInstance() { return sInstance; }

    /**
     * OH windowId (== the session id, createSession sets persistentId =
     * windowId) for an Android window token, or -1 when the token is not a
     * window this adapter created.  The token InputMethodManager hands to
     * IInputMethodManager is View.getWindowToken() == the IWindow binder, the
     * same key mByWindow uses.  Read-only; used by InputMethodManagerAdapter
     * (design input_method_adapter_design_v2 5.3 step 1).
     */
    public int sessionIdForWindow(IBinder windowToken) {
        if (windowToken == null) return -1;
        WindowSessionRecord rec = mByWindow.get(windowToken);
        if (rec == null) return -1;
        // An extra task window is addressed through its task session (OH windowId).
        if (rec.taskSessionId > 0 && !rec.taskRootWindow) return rec.taskSessionId;
        return rec.sessionId;
    }

    /**
     * Session for a window binder, or for the token windows carry in
     * LayoutParams.token (an Activity token, or a parent window for
     * sub-windows).  For an Activity token the Activity's main window wins
     * over its sub-windows / dialogs.  -1 when this process has no such window.
     * Used by WindowManagerAdapter.getWindowInsets (AOSP 17, R-025).
     */
    public int sessionIdForToken(IBinder token) {
        if (token == null) return -1;
        WindowSessionRecord direct = mByWindow.get(token);
        if (direct != null) return direct.sessionId;
        int fallback = -1;
        for (WindowSessionRecord r : mByWindow.values()) {
            WindowManager.LayoutParams a = r.lastAttrs;
            if (a == null || a.token != token) continue;
            if (isMainAppWindow(a.type)) return r.sessionId;
            if (fallback < 0) fallback = r.sessionId;
        }
        return fallback;
    }

    /**
     * r5t: Fallback session for display-scoped queries (e.g. WindowMetricsController
     * calling IWindowManager.getWindowInsets(DEFAULT_DISPLAY, null, outInsetsState))
     * where AOSP answers from display policy without a window token.  Prefers a main
     * app window session; falls back to the first live session when only dialogs or
     * sub-windows exist; returns -1 when this process has no active window yet.
     */
    public int activeMainSessionId() {
        int fallback = -1;
        for (WindowSessionRecord r : mByWindow.values()) {
            if (r == null || r.sessionId < 0) continue;
            WindowManager.LayoutParams a = r.lastAttrs;
            if (a != null && isMainAppWindow(a.type)) return r.sessionId;
            if (fallback < 0) fallback = r.sessionId;
        }
        return fallback;
    }

    /**
     * 2026-07-01 Phase 1b: OH rotated the display and pushed the new (landscape) window
     * rect via IWindow.UpdateWindowRect(reason=ROTATION). Update this window's cached
     * session size and reverse-push it to ViewRootImpl so the NEXT relayout hands the app
     * a surface of the rotated size. Without this, relayout keeps using the stale
     * createSession-time size (720x1280) and the app renders at the pre-rotation
     * orientation (e.g. a landscape game shows portrait on a landscape display).
     * Called from WindowCallbackBridge.onUpdateWindowRect for full-window rects
     * (left==0 && top==0); the size no-op guard below prevents oscillation.
     */
    public void onOhWindowRectChanged(IWindow window, int width, int height) {
        if (window == null || width <= 0 || height <= 0) return;
        WindowSessionRecord rec = mByWindow.get(window.asBinder());
        if (rec == null) return;
        if (rec.width == width && rec.height == height) return;  // no change
        rec.width = width;
        rec.height = height;
        AdapterLog.d(TAG, "[OH_WSA] onOhWindowRectChanged session=" + rec.sessionId
                + " -> " + width + "x" + height + " (OH rotation) — reverse-push to ViewRootImpl");
        reversePushSize(window, rec.sessionId, width, height);
    }

    /**
     * Runtime configuration change (ConfigurationChangeDispatcher): push every
     * window an IWindow.resized carrying the new merged configuration, as WMS
     * reports a configuration change to each WindowState.  Called after the
     * ClientTransaction with the ConfigurationChangeItem has run, so the
     * configuration reversePushSize builds from Resources.getSystem() is the
     * new one (Runtime_Configuration_Change_design.html 4.6).
     */
    public void pushConfigurationToAllWindows() {
        java.util.List<WindowSessionRecord> recs;
        synchronized (mBySession) {
            recs = new java.util.ArrayList<>(mBySession.values());
        }
        for (WindowSessionRecord rec : recs) {
            if (rec.windowBinder == null || rec.width <= 0 || rec.height <= 0) continue;
            IWindow window = IWindow.Stub.asInterface(rec.windowBinder);
            if (window == null) continue;
            reversePushSize(window, rec.sessionId, rec.width, rec.height);
        }
        AdapterLog.i(TAG, "[OH_WSA] configuration pushed to " + recs.size() + " window(s)");
    }

    /** Build rotated frames+config and reverse-push via IWindow.resized (mirror the
     *  relayout reverse-push). Forces ViewRootImpl to re-measure/relayout at the new size. */
    private void reversePushSize(IWindow window, int sessionId, int width, int height) {
        try {
            Configuration winCfg = new Configuration(
                    android.content.res.Resources.getSystem().getConfiguration());
            // Display geometry through the shared builder (same values as the
            // launch configuration and the relayout configuration).
            int[] dispWH2 = getDefaultDisplaySize();
            DisplayConfigurationBuilder.apply(winCfg, dispWH2[0], dispWH2[1],
                    winCfg.densityDpi, currentDisplayRotation());
            // Fresh seq, as WMS stamps every configuration it reports (AOSP
            // ActivityRecord.resolveOverrideConfiguration): copying the system
            // Configuration above copied its seq, and the client's seq checks then
            // treated the pushed configuration as stale (no resources update, no
            // Activity.onConfigurationChanged).  equals()/compareTo ignore seq, so
            // an unchanged configuration still reads as unchanged.
            winCfg.seq = adapter.activity.AppSchedulerBridge.nextConfigSeq();

            ClientWindowFrames pushedFrames = new ClientWindowFrames();
            pushedFrames.frame.set(0, 0, width, height);
            pushedFrames.displayFrame.set(0, 0, width, height);
            pushedFrames.parentFrame.set(0, 0, width, height);
            pushedFrames.attachedFrame = new Rect(0, 0, width, height);

            android.util.MergedConfiguration cfg = new android.util.MergedConfiguration();
            cfg.setOverrideConfiguration(winCfg);
            cfg.setGlobalConfiguration(new Configuration(winCfg));

            // AOSP contract (2026-09-16): resized carries the current real
            // InsetsState, as WMS does.  An empty state here made
            // InsetsController drop the bars it already held (probe-verified).
            InsetsState pushedInsets = buildBarInsetsState(sessionId, "resized");
            // AOSP 17: frames / configuration / insets travel in one
            // WindowRelayoutResult; syncSeqId stays 0 = no BLAST sync
            // (always_seq_id_layout is DISABLED for this product, R-023).
            window.resized(new WindowRelayoutResult(pushedFrames, cfg, pushedInsets,
                            null /* activeControls: not read by resized */),
                    false /* reportDraw */, false /* forceLayout */,
                    0 /* displayId */, false /* syncWithBuffers */, false /* dragResizing */);
            long sizeKey = (((long) width) << 32) | (height & 0xffffffffL);
            WindowSessionRecord pushed = mBySession.get(sessionId);
            if (pushed != null) pushed.lastPushedSize = sizeKey;
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] reversePushSize session=" + sessionId + " pushed " + width + "x" + height);
        } catch (Throwable t) {
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] reversePushSize failed: " + t);
        }
    }

    // §3.1.5.6.3 — Android attrs.type → "is this the main DecorView?" predicate.
    // Reuse path applies only to main windows; sub windows / system overlays
    // legitimately need their own SceneSession.
    private static boolean isMainAppWindow(int androidWindowType) {
        // P2.2 (design 7.2.1): only TYPE_BASE_APPLICATION is the Activity main
        // window.  TYPE_APPLICATION (2, a Dialog) shares the Activity token but
        // is its own SceneBoard sub session; TYPE_APPLICATION_STARTING (3) is
        // drawn by SceneBoard, never added by the app.
        return androidWindowType == WindowManager.LayoutParams.TYPE_BASE_APPLICATION;
    }

    /**
     * P2.2 (design 7.4): window types connected as SceneBoard sub sessions --
     * the Dialog (TYPE_APPLICATION, Activity token) and the sub windows
     * 1000-1999 (PopupWindow panels, attached dialog; parent IWindow token).
     */
    private static boolean isAppSubSessionType(int androidWindowType) {
        return androidWindowType == WindowManager.LayoutParams.TYPE_APPLICATION
                || (androidWindowType >= WindowManager.LayoutParams.FIRST_SUB_WINDOW
                    && androidWindowType <= WindowManager.LayoutParams.LAST_SUB_WINDOW);
    }

    /** The Activity main window record of {@code activityToken} (root or task window), or null. */
    private WindowSessionRecord mainWindowRecordOf(IBinder activityToken) {
        if (activityToken == null) return null;
        for (WindowSessionRecord r : mByWindow.values()) {
            WindowManager.LayoutParams a = r.lastAttrs;
            if (a != null && a.token == activityToken && isMainAppWindow(a.type)) return r;
        }
        return null;
    }

    // §3.1.5.6.2 — OH WSError to AOSP ADD_* code. Real WSError enum values
    // (from foundation/window/window_manager/window_scene/interfaces/include/ws_common.h):
    //   0  = WS_OK
    //   1  = WS_DO_NOTHING
    //   2..18 = various invalid/permission codes
    //   8  = WS_ERROR_NOT_SYSTEM_APP
    //   1000 = WS_ERROR_NEED_REPORT_BASE
    //   1001 = WS_ERROR_NULLPTR
    //   1002 = WS_ERROR_INVALID_TYPE
    //   1003 = WS_ERROR_INVALID_PARAM
    //   1004 = WS_ERROR_SAMGR
    //   1005 = WS_ERROR_IPC_FAILED   ← G2.14 currently observed, comes from
    //                                  early-exit when ssmProxy_==nullptr (3-hop
    //                                  chain blocked by foundation-side IMockSession
    //                                  systemic IPC issue)
    private static int mapWsErrorToAddCode(int wsErr) {
        return mapWsErrorToAddCode(wsErr, WindowManager.LayoutParams.TYPE_BASE_APPLICATION);
    }

    /**
     * P2.2: the parent / type failures of a sub session map to the AOSP code a
     * WMS addWindow gives for the same cause (WindowManagerService.addWindow:
     * a missing parent of a sub window is ADD_BAD_SUBWINDOW_TOKEN, of a Dialog
     * ADD_BAD_APP_TOKEN; an unsupported type ADD_INVALID_TYPE), never a display
     * error (design 7.6).
     */
    private static int mapWsErrorToAddCode(int wsErr, int windowType) {
        final boolean subWindow = windowType >= WindowManager.LayoutParams.FIRST_SUB_WINDOW
                && windowType <= WindowManager.LayoutParams.LAST_SUB_WINDOW;
        switch (wsErr) {
            case 6:    // WS_ERROR_INVALID_OPERATION (CheckSubWindowCallingProcess: parent of another process)
            case 11:   // WS_ERROR_INVALID_PARENT (parent not connected here)
                return subWindow ? android.view.WindowManagerGlobal.ADD_BAD_SUBWINDOW_TOKEN   // -2
                                 : android.view.WindowManagerGlobal.ADD_BAD_APP_TOKEN;        // -1
            case 4:    // WS_ERROR_INVALID_WINDOW (sub window level above MAX_SUB_WINDOW_LEVEL)
            case 801:  // WS_ERROR_DEVICE_NOT_SUPPORT (type not connected yet: toast P2.3, system P2.5)
                return android.view.WindowManagerGlobal.ADD_INVALID_TYPE;           // -10
            case 8:    // WS_ERROR_NOT_SYSTEM_APP
                return android.view.WindowManagerGlobal.ADD_PERMISSION_DENIED;     // -8
            case 1003: // WS_ERROR_INVALID_PARAM — real "bad token / bad window" cause
                return android.view.WindowManagerGlobal.ADD_BAD_APP_TOKEN;          // -1
            case 1002: // WS_ERROR_INVALID_TYPE — bad windowType param
                return android.view.WindowManagerGlobal.ADD_INVALID_TYPE;           // -10
            case 1001: // WS_ERROR_NULLPTR
            case 1004: // WS_ERROR_SAMGR
            case 1005: // WS_ERROR_IPC_FAILED
            default:
                return android.view.WindowManagerGlobal.ADD_INVALID_DISPLAY;       // -9, IPC layer
        }
    }

    // §3.1.4.2 — best-effort lookup of the App's bundleName.
    // ActivityThread.currentPackageName() may return null very early (before
    // handleBindApplication completes); fall back to "android" so the SSM
    // call still has a non-null bundleName for SCB routing.
    private static String currentPackageName() {
        try {
            Class<?> c = Class.forName("android.app.ActivityThread");
            String name = (String) c.getMethod("currentPackageName").invoke(null);
            if (name != null && !name.isEmpty()) return name;
        } catch (Throwable ignored) {}
        return "android";
    }

    // §3.1.4.2 — best-effort lookup of the current Activity's simple name.
    // We don't have a stable ActivityThread API for this, so we walk the
    // top-of-stack record reflectively. Falls back to "MainAbility" so
    // native side fallback kicks in identically.
    private static String currentActivityName() {
        try {
            Class<?> at = Class.forName("android.app.ActivityThread");
            Object instance = at.getMethod("currentActivityThread").invoke(null);
            if (instance == null) return "MainAbility";
            java.lang.reflect.Field f = at.getDeclaredField("mActivities");
            f.setAccessible(true);
            Object map = f.get(instance);
            if (map instanceof java.util.Map) {
                @SuppressWarnings("unchecked")
                java.util.Map<Object, Object> m = (java.util.Map<Object, Object>) map;
                for (Object record : m.values()) {
                    if (record == null) continue;
                    java.lang.reflect.Field af = record.getClass().getDeclaredField("activity");
                    af.setAccessible(true);
                    Object activity = af.get(record);
                    if (activity != null) {
                        String full = activity.getClass().getName();
                        int dot = full.lastIndexOf('.');
                        return (dot >= 0 && dot + 1 < full.length()) ? full.substring(dot + 1) : full;
                    }
                }
            }
        } catch (Throwable ignored) {}
        return "MainAbility";
    }

    /**
     * The activity's effective requested orientation, as AOSP's
     * ActivityRecord.getRequestedOrientation resolves it: the runtime
     * setRequestedOrientation value recorded by ActivityClientControllerAdapter
     * when one exists and is not UNSPECIFIED, else the manifest
     * android:screenOrientation (ActivityInfo.screenOrientation).  Used by
     * createSession (initial rotation) and getRequestedOrientation.
     */
    public static int resolveActivityOrientation(android.os.IBinder token) {
        int requested = adapter.activity.ActivityClientControllerAdapter.requestedOrientationFor(token);
        if (requested != adapter.activity.ActivityClientControllerAdapter.ORIENTATION_NOT_REQUESTED
                && requested != -1 /* SCREEN_ORIENTATION_UNSPECIFIED */) {
            return requested;
        }
        return manifestActivityOrientation(token);
    }

    /**
     * Runtime Activity.setRequestedOrientation for an activity whose main window
     * already exists (the fullscreen-video case: manifest portrait, landscape
     * requested on the fullscreen button).  AOSP: ActivityRecord
     * .setRequestedOrientation -> DisplayContent rotation -> resized/config to the
     * client.  Here: the main window's WindowProperty gets the orientation and
     * ACTION_UPDATE_ORIENTATION is sent; OH WMS rotates the display and pushes
     * the rotated rect back through onOhWindowRectChanged.  A request of
     * UNSPECIFIED clears the runtime request, so the manifest value is what is
     * sent (AOSP semantics).  No main window yet -> nothing to send; createSession
     * reads the recorded value through resolveActivityOrientation.
     */
    public static void applyRequestedOrientation(android.os.IBinder activityToken, int androidOrientation) {
        WindowSessionAdapter self = sInstance;
        if (self == null || activityToken == null) return;
        int effective = (androidOrientation == -1 /* UNSPECIFIED */)
                ? manifestActivityOrientation(activityToken) : androidOrientation;
        WindowSessionRecord main = null;
        for (WindowSessionRecord rec : self.mByWindow.values()) {
            WindowManager.LayoutParams a = rec.lastAttrs;
            if (a != null && a.token == activityToken && isMainAppWindow(a.type)) {
                main = rec;
                break;
            }
        }
        if (main == null) {
            AdapterLog.d(TAG, "[OH_WSA] applyRequestedOrientation: no main window yet for token="
                    + activityToken + " orientation=" + effective + " (recorded for createSession)");
            return;
        }
        if (isTaskWindowNotTop(main)) {
            // The session's orientation follows the task top; this request is
            // recorded (ActivityClientControllerAdapter) and applied by
            // applyTaskTop when the Activity becomes the top.
            AdapterLog.i(TAG, "[OH_WSA] applyRequestedOrientation: " + activityToken
                    + " is not its task's top -> recorded only");
            return;
        }
        try {
            int rc = nativeUpdateSessionOrientation(main.sessionId, effective);
            AdapterLog.i(TAG, "[OH_WSA] applyRequestedOrientation session=" + main.sessionId
                    + " requested=" + androidOrientation + " effective=" + effective + " rc=" + rc);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "applyRequestedOrientation: native unavailable", e);
        }
    }

    // 2026-07-01 Phase 1a (orientation_adapter_design.html §5 change #1 source):
    // the manifest screen orientation (ActivityInfo.screenOrientation, set from
    // android:screenOrientation).  We reflect ActivityThread.mActivities[token]
    // .activityInfo, mirroring currentActivityName()'s reflection pattern.
    // Runtime setRequestedOrientation is layered on top by
    // resolveActivityOrientation / applyRequestedOrientation.
    // Returns SCREEN_ORIENTATION_UNSPECIFIED (-1) on any failure so the native
    // side leaves the panel un-rotated (helloworld path unchanged).
    private static int manifestActivityOrientation(android.os.IBinder token) {
        try {
            Class<?> at = Class.forName("android.app.ActivityThread");
            Object instance = at.getMethod("currentActivityThread").invoke(null);
            if (instance == null) return -1;
            java.lang.reflect.Field f = at.getDeclaredField("mActivities");
            f.setAccessible(true);
            Object map = f.get(instance);
            if (map instanceof java.util.Map) {
                @SuppressWarnings("unchecked")
                java.util.Map<Object, Object> m = (java.util.Map<Object, Object>) map;
                Object record = (token != null) ? m.get(token) : null;
                if (record == null) {
                    // Fallback: single-activity app process — take first record.
                    for (Object r : m.values()) { if (r != null) { record = r; break; } }
                }
                if (record != null) {
                    java.lang.reflect.Field aif = record.getClass().getDeclaredField("activityInfo");
                    aif.setAccessible(true);
                    Object ai = aif.get(record);
                    if (ai instanceof android.content.pm.ActivityInfo) {
                        return ((android.content.pm.ActivityInfo) ai).screenOrientation;
                    }
                }
            }
        } catch (Throwable ignored) {}
        return -1;  // SCREEN_ORIENTATION_UNSPECIFIED
    }

    // ====================================================================
    // Category 1: Window Lifecycle
    // ====================================================================

    /**
     * [BRIDGED] addToDisplay -> OH ISceneSessionManager.CreateAndConnectSpecificSession
     */
    static {
        // r5k: Wire watchdog preconnect defensively on class load as well as in
        // ActivityClientControllerAdapter's constructor.
        adapter.activity.ActivityClientControllerAdapter.setFgWatchdogPreconnector(
                WindowSessionAdapter::ensureSessionForegroundForStart);
    }

    @Override
    public int addToDisplay(IWindow window, WindowManager.LayoutParams attrs,
            int viewVisibility, int layerStackId, int requestedVisibleTypes,
            InputChannel outInputChannel, WindowRelayoutResult outResult)
            throws RemoteException {
        int res;
        if (attrs != null && isMainAppWindow(attrs.type)) {
            synchronized (sMainConnectLock) {
                res = addToDisplayInner(window, attrs, viewVisibility, layerStackId,
                        requestedVisibleTypes, outInputChannel, outResult);
            }
        } else {
            res = addToDisplayInner(window, attrs, viewVisibility, layerStackId,
                    requestedVisibleTypes, outInputChannel, outResult);
        }
        // P2.4: an Activity's main window just went in -> windows of the same
        // Activity added before it (Dialog from onCreate) get their OH sessions
        // now and become visible with the Activity (AOSP commitVisibility).
        if (res >= android.view.WindowManagerGlobal.ADD_OKAY && attrs != null && attrs.token != null
                && attrs.type == WindowManager.LayoutParams.TYPE_BASE_APPLICATION) {
            attachPendingWindows(attrs.token);
        }
        return res;
    }

    private int addToDisplayInner(IWindow window, WindowManager.LayoutParams attrs,
            int viewVisibility, int layerStackId, int requestedVisibleTypes,
            InputChannel outInputChannel, WindowRelayoutResult outResult)
            throws RemoteException {
        // AOSP 17: the add out-params (insets state, attached frame, compat
        // scale, active controls) are fields of one WindowRelayoutResult.
        // ViewRootImpl hands its own object in-process; activeControls must be
        // non-null for handleInsetsControlChanged (no controls are granted, as
        // before), and syncSeqId 0 = no BLAST sync.
        InsetsState insetsState = outResult != null ? outResult.insetsState : null;
        if (outResult != null) {
            if (outResult.activeControls == null) {
                outResult.activeControls = new InsetsSourceControl.Array();
            }
            outResult.syncSeqId = 0;
        }
        AdapterLog.d(TAG, "[OH_WSA] ENTRY addToDisplay attrs.type=" + attrs.type
                + " attrs.token=" + attrs.token + " w=" + attrs.width + " h=" + attrs.height
                + " flags=0x" + Integer.toHexString(attrs.flags)
                + " (HW_ACCEL=" + ((attrs.flags
                        & WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED) != 0)
                + ")");
        logBridged("addToDisplay", "-> OH ISceneSessionManager.CreateAndConnectSpecificSession");
        if (AdapterLog.probeOn()) {
            adapter.activity.AppSchedulerBridge.probeLog(TAG + " [OH_WSA-bars-probe] add "
                    + describeBarAttrs(attrs) + " requested=0x" + Integer.toHexString(requestedVisibleTypes));
        }

        String windowName = attrs.getTitle() != null ? attrs.getTitle().toString() : "AndroidWindow";
        int windowType = attrs.type;
        // P2.5: the policy's window-type permission check, before any OH call.
        int permRes = checkAddPermission(attrs);
        if (permRes != android.view.WindowManagerGlobal.ADD_OKAY) {
            return permRes;
        }
        // W-2 (NotificationManager_Adapter_design_v2 5.6): WMS.addWindow accepts a
        // TYPE_TOAST window from an app targeting >= O only with a token that
        // NotificationManagerService registered as a toast window token.
        if (windowType == WindowManager.LayoutParams.TYPE_TOAST && !toastTokenAllowed(attrs.token)) {
            AdapterLog.w(TAG, "addToDisplay: TYPE_TOAST with a token that is not a toast "
                    + "window token -> ADD_BAD_APP_TOKEN");
            return android.view.WindowManagerGlobal.ADD_BAD_APP_TOKEN;
        }
        // AOSP WindowManagerService.addWindow: TYPE_ACCESSIBILITY_OVERLAY requires an
        // accessibility window token issued by AccessibilityManagerService. Westlake has
        // no registered accessibility window tokens yet, so adding one returns
        // ADD_BAD_APP_TOKEN (BadTokenException) instead of falling through to OH
        // nativeCreateSession -> WS_ERROR_DEVICE_NOT_SUPPORT (801) -> ADD_INVALID_TYPE.
        if (windowType == WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY) {
            AdapterLog.w(TAG, "addToDisplay: TYPE_ACCESSIBILITY_OVERLAY without accessibility "
                    + "window token -> ADD_BAD_APP_TOKEN");
            return android.view.WindowManagerGlobal.ADD_BAD_APP_TOKEN;
        }
        // 2026-05-11 G2.14ak — for MATCH_PARENT / FILL_PARENT (-1) / WRAP_CONTENT (-2)
        // attrs.width/height we must resolve to actual display pixels here, because
        // (a) AOSP IPC carries the raw flag (-1) — server side resolves;
        // (b) we are the binder server (extends IWindowSession.Stub) in this scope;
        // (c) OH IWindowManager::CreateWindow/AddWindow take rect IN only, no out param
        //     for resolved rect (verified via oh_window_manager_client.cpp + OH 7.0.0.18
        //     headers).  Source of truth = DisplayManagerGlobal → our OH_DisplayMgrAdapter
        //     → OH NativeDisplayManager, which returns DAYU200 native 720×1280.
        // Old code hardcoded 1080×2340 fallback (dayu210 residue); that propagated through
        // sessionInfo → relayout → SurfaceControl.setBufferSize → hwui drew at 1080×2340
        // coordinates → frame buffer mostly-white because content was outside 720×1280
        // composited region.
        int[] dispWH = getDefaultDisplaySize();
        int width = attrs.width > 0 ? attrs.width : dispWH[0];
        int height = attrs.height > 0 ? attrs.height : dispWH[1];

        // §3.1.4.2 — fetch real bundleName/abilityName from ActivityThread so
        // OH SCB routes window decoration / theme correctly. Native side
        // applies safe fallbacks ("entry" / "MainAbility") if any are blank.
        String bundleName  = currentPackageName();
        String abilityName = currentActivityName();
        String moduleName  = "entry";  // HAP default; P3: derive from APK manifest

        // §3.1.5.6.1 P1 — close the token 流转断点. attrs.token is the Activity's
        // adapter-side IBinder set by OhTokenRegistry on ScheduleLaunchAbility;
        // findOhToken reverses it to the OH AbilityRecord token raw pointer
        // which is what SCB CreateAndConnectSpecificSession expects in its
        // token IRemoteObject param. 0 = no token (P1 fallback).
        long ohTokenAddr = 0L;
        if (attrs.token != null) {
            Long addr = adapter.core.OhTokenRegistry.findOhToken(attrs.token);
            if (addr != null) ohTokenAddr = addr;
        }

        // Android task (design 5.4): the main window of an Activity started
        // in-process (no OH token of its own) becomes an extra window of its
        // task's session.  Only when the task root will never connect the
        // session itself (it finished before adding a window) does this window
        // connect it, with the root's OH token, through the normal path below.
        boolean connectsTaskSession = false;
        if (windowType == WindowManager.LayoutParams.TYPE_BASE_APPLICATION
                && attrs.token != null && ohTokenAddr == 0L) {
            adapter.activity.AdapterTaskManager tasks = adapter.activity.AdapterTaskManager.getInstance();
            if (tasks.needsTaskWindow(attrs.token)) {
                if (tasks.sessionIdOf(attrs.token) > 0) {
                    return addTaskWindow(window, attrs, windowName, requestedVisibleTypes,
                            outInputChannel, outResult, insetsState);
                }
                if (tasks.rootWillNotConnect(attrs.token) && tasks.rootOhTokenOf(attrs.token) != 0L) {
                    ohTokenAddr = tasks.rootOhTokenOf(attrs.token);
                    connectsTaskSession = true;
                    AdapterLog.i(TAG, "addToDisplay: task root never connected its session;"
                            + " this window connects it with the root OH token");
                } else {
                    AdapterLog.e(TAG, "addToDisplay: task window for " + attrs.token
                            + " before its task session is connected -> ADD_INVALID_DISPLAY");
                    return android.view.WindowManagerGlobal.ADD_INVALID_DISPLAY;
                }
            }
        }

        // r5g: When a child Activity in an in-process task inherits the root's
        // ohTokenAddr (connectsTaskSession), check whether the OH session for
        // that ohTokenAddr is already live in mBySession (another main window
        // already connected it before task.sessionId was populated); if so,
        // synchronize AdapterTaskManager and attach as a task child window
        // instead of double-connecting connectMainSession() (wsErr=14 -> -9).
        if (isMainAppWindow(windowType) && attrs.token != null
                && connectsTaskSession && ohTokenAddr != 0L) {
            int livePid = persistentIdForOhToken(ohTokenAddr);
            if (livePid > 0 && mBySession.containsKey(livePid)) {
                IBinder rootTok = adapter.core.OhTokenRegistry.findByOhToken(ohTokenAddr);
                adapter.activity.AdapterTaskManager.getInstance()
                        .onRootWindowConnected(rootTok != null ? rootTok : attrs.token, livePid);
                AdapterLog.i(TAG, "addToDisplay: ohToken=0x" + Long.toHexString(ohTokenAddr)
                        + " persistentId=" + livePid + " already live in mBySession; routing to addTaskWindow");
                return addTaskWindow(window, attrs, windowName, requestedVisibleTypes,
                        outInputChannel, outResult, insetsState);
            }
        }

        // §3.1.5.6.3 P2 — reuse OH SCB-auto-created or pre-connected main SceneSession
        // when available, instead of creating a duplicate via CreateAndConnect.
        if (isMainAppWindow(windowType) && attrs.token != null) {
            int existing = adapter.core.OhTokenRegistry.getMainSessionId(attrs.token);
            IBinder existingOwnerToken = attrs.token;
            if (existing <= 0 && ohTokenAddr != 0L) {
                // r5g: A trampoline root Activity may have pre-connected or preserved
                // its main SceneSession under the root token / sPreconnectedSessions
                // before finishing and handing ohTokenAddr to this child Activity
                // (connectsTaskSession). Reuse that connected session instead of
                // calling connectMainSession() twice (wsErr=14 -> InvalidDisplayException).
                Integer preId = sPreconnectedSessions.get(ohTokenAddr);
                IBinder rootTok = adapter.core.OhTokenRegistry.findByOhToken(ohTokenAddr);
                if (preId != null && preId > 0) {
                    existing = preId;
                    if (rootTok != null) existingOwnerToken = rootTok;
                } else if (rootTok != null && rootTok != attrs.token) {
                    int rootMainId = adapter.core.OhTokenRegistry.getMainSessionId(rootTok);
                    if (rootMainId > 0) {
                        existing = rootMainId;
                        existingOwnerToken = rootTok;
                    }
                }
            }
            if (existing > 0) {
                AdapterLog.i(TAG, "addToDisplay: reusing existing OH main SceneSession id="
                        + existing + " (skipping CreateAndConnect)");
                adapter.core.OhTokenRegistry.setMainSessionId(existingOwnerToken, -1);
                if (existingOwnerToken != attrs.token) {
                    adapter.core.OhTokenRegistry.setMainSessionId(attrs.token, -1);
                }
                // A reused sessionId must not inherit the previous window's state:
                // a fresh record replaces whatever the old window left behind.
                int[] reuseInfo = new int[] { existing, -1, layerStackId, width, height, 0 };
                WindowSessionRecord reuseRec = new WindowSessionRecord(window.asBinder(), reuseInfo);
                reuseRec.activityToken = attrs.token;
                reuseRec.requestedVisibleTypes = requestedVisibleTypes;
                if (ohTokenAddr != 0L) sPreconnectedSessions.remove(ohTokenAddr);
                if (adapter.activity.AdapterTaskManager.getInstance().taskOf(attrs.token) != null) {
                    reuseRec.taskSessionId = existing;
                    reuseRec.taskRootWindow = true;
                    mTaskRootWindows.put(window.asBinder(), existing);
                    if (adapter.activity.AdapterTaskManager.getInstance().sessionIdOf(attrs.token) <= 0) {
                        adapter.activity.AdapterTaskManager.getInstance()
                                .onRootWindowConnected(attrs.token, existing);
                    }
                }
                indexSession(reuseRec);
                rememberAttrs(existing, attrs);
                WindowCallbackBridge.rebindSessionWindow(existing, window.asBinder());
                applySystemBarRequest(existing, windowType, requestedVisibleTypes, "add-reuse");
                updateInputTruth(existing,
                        android.view.WindowLayout.UNSPECIFIED_LENGTH,
                        android.view.WindowLayout.UNSPECIFIED_LENGTH);
                if (outInputChannel != null) {
                    InputChannel clientChannel = InputEventBridge.getInstance()
                            .createInputChannelPair(window.asBinder(), existing, windowName);
                    clientChannel.copyTo(outInputChannel);
                }
                if (insetsState != null) insetsState.set(buildBarInsetsState(existing, "add-reuse"));
                if (outResult != null) {
                    outResult.frames.compatScale = 1.0f;
                    outResult.frames.attachedFrame = new Rect(0, 0, width, height);
                }
                return buildAddDisplayFlags(attrs);  // ADD_FLAG_APP_VISIBLE | IN_TOUCH_MODE
            }
        }

        // 2026-07-01 Phase 1a: resolve the activity's requested orientation so
        // createSession can drive OH display rotation for landscape apps
        // (runtime setRequestedOrientation record first, then manifest).
        int androidOrientation = resolveActivityOrientation(attrs.token);
        if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] PRE-native nativeCreateSession orientation=" + androidOrientation);

        // Sub-windows (PopupWindow: TYPE_APPLICATION_PANEL=1000 .. LAST_SUB_WINDOW
        // =1999) must be attached to their parent app window on the OH side so WMS
        // keeps them in the parent's children_ tree (InputWindowMonitor enumerates
        // them into MMI's windowsInfo, enabling touch hit-testing).  A sub-window's
        // attrs.token IS the parent window's IWindow.asBinder() (View.AttachInfo
        // mWindowToken = window.asBinder(), same-process Stub identity), which is
        // exactly the record's window key — so resolve the parent's OH windowId here.
        int parentWindowId = -1;
        boolean isSubWindow = attrs.type >= WindowManager.LayoutParams.FIRST_SUB_WINDOW
                && attrs.type <= WindowManager.LayoutParams.LAST_SUB_WINDOW;
        if (isSubWindow && attrs.token != null) {
            WindowSessionRecord parentRec = mByWindow.get(attrs.token);
            int[] parentInfo = parentRec == null ? null : new int[] { parentRec.sessionId };
            if (parentInfo != null) {
                parentWindowId = parentInfo[0];
            } else {
                AdapterLog.w(TAG, "addToDisplay: sub-window type=" + attrs.type
                        + " parent token has no session record; creating without parent");
            }
        } else if (windowType == WindowManager.LayoutParams.TYPE_APPLICATION && attrs.token != null) {
            // P2.2: a Dialog carries the Activity token; its SceneBoard parent is
            // that Activity's main window (a task window resolves natively to
            // its session).  A Dialog shown before its Activity's main window is
            // added has no parent yet -- that case is P2.4 (design 7.4).
            WindowSessionRecord mainRec = mainWindowRecordOf(attrs.token);
            if (mainRec != null) {
                parentWindowId = mainRec.sessionId;
            } else {
                // P2.4: added before its Activity's main window (Dialog.show()
                // in onCreate).  SceneBoard cannot take a sub session under a
                // main session the app has not connected yet, and AOSP shows
                // this window only once its Activity is visible: keep it
                // pending until the main window is added.
                PendingAdd p = new PendingAdd(attrs.token, bundleName, abilityName, moduleName,
                        windowName, windowType, layerStackId, width, height, androidOrientation,
                        attrs.flags, ohTokenAddr);
                return addPendingWindow(window, attrs, p, requestedVisibleTypes,
                        outInputChannel, outResult);
            }
        } else if (windowType == WindowManager.LayoutParams.TYPE_TOAST) {
            // P2.3: an AOSP toast belongs to the display; an OH app toast is a
            // toast sub session of one of the app's own windows (ArkUI under
            // SceneBoard), so its parent is the foreground Activity's main window.
            WindowSessionRecord mainRec =
                    mainWindowRecordOf(adapter.activity.LifecycleAdapter.getForegroundToken());
            if (mainRec == null) {
                // [NO-EQUIV] A normal OH app may not create a WINDOW_TYPE_TOAST
                // system window, and with no foreground window there is nothing
                // to attach the toast to.  BAD_APP_TOKEN -> BadTokenException,
                // which ToastPresenter catches: the toast is dropped with a warning.
                AdapterLog.w(TAG, "[NO-EQUIV] addToDisplay: toast " + windowName
                        + " with no foreground main window in this process -- OH shows an app"
                        + " toast only under one of its own windows; not shown");
                return android.view.WindowManagerGlobal.ADD_BAD_APP_TOKEN;
            }
            parentWindowId = mainRec.sessionId;
        }

        // r5g: An in-process trampoline child Activity (connectsTaskSession) or
        // early resume can reach addToDisplay before OH AMS delivers SessionInfo
        // in ScheduleAbilityTransaction(FOREGROUND_NEW). Flush ApplicationForegrounded
        // off-main-thread and wait briefly for SessionInfo so connectMainSession
        // does not fail with "no SessionInfo for ohToken" (wsErr=14 -> -9).
        if (isMainAppWindow(windowType) && ohTokenAddr != 0L
                && persistentIdForOhToken(ohTokenAddr) <= 0) {
            int waitedPid = waitForSessionInfo(ohTokenAddr, MAIN_SESSION_WAIT_MS);
            if (waitedPid > 0) {
                AdapterLog.i(TAG, "addToDisplay: SessionInfo arrived after wait ohToken=0x"
                        + Long.toHexString(ohTokenAddr) + " persistentId=" + waitedPid);
            }
        }

        int[] sessionInfo;
        try {
            sessionInfo = nativeCreateSession(window.asBinder(),
                    bundleName, abilityName, moduleName, windowName,
                    windowType, layerStackId, width, height,
                    androidOrientation, attrs.flags, ohTokenAddr, parentWindowId);
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] POST-native sessionInfo length=" + (sessionInfo == null ? -1 : sessionInfo.length));
        } catch (Throwable t) {
            AdapterLog.e(TAG, "[OH_WSA] nativeCreateSession threw ", t);
            throw t;
        }

        // §3.1.5.6.2 — semantic error code mapping. nativeCreateSession returns
        // int[6]={sessionId, surfaceNodeId, displayId, w, h, wsErr} — wsErr is
        // the raw OH WSError on failure. Map each to the AOSP ADD_* code that
        // most closely reflects the cause; avoid the pre-fix blanket
        // ADD_BAD_APP_TOKEN which masquerades as a token problem.
        if (sessionInfo == null || sessionInfo.length < 6) {
            AdapterLog.e(TAG, "nativeCreateSession returned malformed array");
            return android.view.WindowManagerGlobal.ADD_INVALID_DISPLAY;  // -3, JNI fault
        }
        if (sessionInfo[0] < 0) {
            int wsErr = sessionInfo[5];
            int addCode = mapWsErrorToAddCode(wsErr, windowType);
            AdapterLog.e(TAG, "Failed to create OH session, wsErr=" + wsErr
                    + " -> addCode=" + addCode);
            return addCode;
        }

        // G2.14d step-by-step instrumentation (DEBUG, Adapter_Java switch).
        // Originally printed to stderr because Log.i was swallowed by the liblog
        // quiet-window defect (fixed 2026-08-07); now AdapterLog.d.  Each step
        // identifies which line throws if ViewRootImpl post-add code or
        // adapter post-success code triggers preallocated NCDFE.
        AdapterLog.d(TAG, "[OH_WSA] step1 native returned sessionId=" + sessionInfo[0]
                + " surfaceNode=" + sessionInfo[1] + " size="
                + sessionInfo[3] + "x" + sessionInfo[4]);
        indexSession(new WindowSessionRecord(window.asBinder(), sessionInfo));
        rememberAttrs(sessionInfo[0], attrs);
        {
            WindowSessionRecord newRec = mBySession.get(sessionInfo[0]);
            if (newRec != null) newRec.requestedVisibleTypes = requestedVisibleTypes;
            if (newRec != null && isMainAppWindow(windowType) && attrs.token != null) {
                newRec.activityToken = attrs.token;
            }
            if (newRec != null && isAppSubSessionType(windowType)) newRec.parentSessionId = parentWindowId;
            // Android task root window (design 5.4): record the task binding.
            // Bookkeeping only while the task has not gone in-process.
            if (newRec != null && windowType == WindowManager.LayoutParams.TYPE_BASE_APPLICATION
                    && attrs.token != null
                    && adapter.activity.AdapterTaskManager.getInstance().taskOf(attrs.token) != null
                    && (connectsTaskSession
                        || adapter.core.OhTokenRegistry.findOhToken(attrs.token) != null)) {
                newRec.taskSessionId = sessionInfo[0];
                newRec.taskRootWindow = true;
                newRec.activityToken = attrs.token;
                mTaskRootWindows.put(window.asBinder(), sessionInfo[0]);
                adapter.activity.AdapterTaskManager.getInstance()
                        .onRootWindowConnected(attrs.token, sessionInfo[0]);
            }
        }
        if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step2 session indexed OK");
        // A window created with FLAG_FULLSCREEN / SYSTEM_UI_FLAG_FULLSCREEN
        // arrives with the bars already requested hidden (ViewRootImpl passes
        // the InsetsController's requested types to addToDisplay).
        applySystemBarRequest(sessionInfo[0], windowType, requestedVisibleTypes, "add");

        // Input truth layer (ch8.7): express the initial hit-testing truth right
        // after the OH window exists.  Requested sizes are UNSPECIFIED_LENGTH at
        // add time (ViewRootImpl:1389 passes the same), so a w=0 popup is
        // disarmed before it can swallow its first tap.
        updateInputTruth(sessionInfo[0],
                android.view.WindowLayout.UNSPECIFIED_LENGTH,
                android.view.WindowLayout.UNSPECIFIED_LENGTH);

        if (outInputChannel != null) {
            try {
                InputChannel clientChannel = InputEventBridge.getInstance()
                        .createInputChannelPair(window.asBinder(), sessionInfo[0], windowName);
                if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step3a createInputChannelPair OK");
                clientChannel.copyTo(outInputChannel);
                if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step3b InputChannel.copyTo OK");
            } catch (Throwable t) {
                AdapterLog.e(TAG, "[OH_WSA] step3 FAIL ", t);
                throw t;
            }
        } else {
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step3 SKIP outInputChannel=null");
        }

        if (insetsState != null) {
            try {
                // AOSP contract (2026-09-16): the add out-param carries the real
                // system-bar geometry; ViewRootImpl.setView feeds it to
                // InsetsController and to WindowLayout.computeFrames before the
                // first traversal.  OH answering an empty avoid area here is
                // delivered as-is and logged (the relayout out-param follows).
                insetsState.set(buildBarInsetsState(sessionInfo[0], "add"));
                if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step4 insetsState.set(bars) sources=" + insetsState.sourceSize());
            } catch (Throwable t) {
                AdapterLog.e(TAG, "[OH_WSA] step4 FAIL ", t);
                throw t;
            }
        } else {
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step4 SKIP insetsState=null");
        }

        if (outResult != null) {
            outResult.frames.compatScale = 1.0f;
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step5 compatScale=1.0f OK");
        }

        if (outResult != null) {
            try {
                // 2026-05-11 G2.14ak — same dayu210 hardcoded fallback removed here.
                // sessionInfo[3]/[4] come from nativeCreateSession which now gets correct
                // values from the addToDisplay path above; fallback uses Display.
                // AOSP 17 ViewRootImpl takes frames.attachedFrame as-is (AOSP 14
                // dropped an empty rect), so it is only set here, on success.
                int[] _wh = getDefaultDisplaySize();
                Rect parentFrame = isSubWindow ? attachedFrameFor(sessionInfo[0]) : null;
                // AOSP WindowManagerService.addWindow: a child window gets its
                // parent's frame as attachedFrame (P2.2).
                outResult.frames.attachedFrame = parentFrame != null ? parentFrame : new Rect(0, 0,
                        sessionInfo[3] > 0 ? sessionInfo[3] : _wh[0],
                        sessionInfo[4] > 0 ? sessionInfo[4] : _wh[1]);
                if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step6 attachedFrame.set OK");
            } catch (Throwable t) {
                AdapterLog.e(TAG, "[OH_WSA] step6 FAIL ", t);
                throw t;
            }
        }

        int flags = buildAddDisplayFlags(attrs);
        if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] step7 returning addFlags=0x" + Integer.toHexString(flags));
        return flags;
    }

    /**
     * Build the bitfield return value for addToDisplay/addToDisplayAsUser per
     * AOSP IWindowSession protocol. Mirrors AOSP WindowManagerService.addWindow
     * (line 1797-1799 frameworks/base/services/.../WindowManagerService.java):
     *
     *   if (mActivityRecord == null || mActivityRecord.isClientVisible()) {
     *       res |= ADD_FLAG_APP_VISIBLE;
     *   }
     *   res |= ADD_FLAG_IN_TOUCH_MODE  (when display is in touch mode)
     *
     * adapter mapping (legacy WMS / SCB both apply since this is the AOSP
     * client-side protocol, independent of OH internal routing):
     *
     *   ADD_FLAG_APP_VISIBLE — set when (a) attrs.token == null (system window,
     *      AOSP isClientVisible() returns true for null mActivityRecord), or
     *      (b) attrs.token registered in OhTokenRegistry (ability is in
     *      launching/resuming, AOSP equivalent of mActivityRecord.isClientVisible())
     *   ADD_FLAG_IN_TOUCH_MODE — always set (DAYU200 is touch device)
     *   ADD_FLAG_USE_BLAST — NOT set (BLAST adapter incompatible with OH SurfaceControl)
     *   ADD_FLAG_ALWAYS_CONSUME_SYSTEM_BARS — NOT set (left for future)
     *
     * Without ADD_FLAG_APP_VISIBLE, ViewRootImpl initializes mAppVisible=false
     * (line 1469 ~/aosp/.../ViewRootImpl.java), getHostVisibility() returns
     * View.GONE, relayoutWindow vis=false, RenderThread does not draw frames,
     * helloworld window never appears on screen even though AMS state is
     * FOREGROUND. Verified G2.14y via hitrace.
     *
     * 2026-05-08 G2.14ag — ADD_FLAG_USE_BLAST attempt reverted:
     *   Initial hypothesis was that setting ADD_FLAG_USE_BLAST would route
     *   ViewRootImpl through BBQ_nativeGetSurface so mSurface.mNativeObject
     *   gets a real OHNativeWindow*. Implemented + deployed; helloworld cold
     *   start regressed to LIFECYCLE_TIMEOUT before reaching setView at all
     *   (onCreate→onResume gap independent of this flag). Reverted to keep
     *   diagnostic baseline; the onCreate→onResume gap is the actual blocker
     *   and has nothing to do with the BLAST gating in ViewRootImpl.
     */
    /** W-2: may this token carry a TYPE_TOAST window? (WMS addWindow rule) */
    private static boolean toastTokenAllowed(IBinder token) {
        int targetSdk = android.os.Build.VERSION_CODES.CUR_DEVELOPMENT;
        try {
            android.app.Application app = android.app.ActivityThread.currentApplication();
            if (app != null) targetSdk = app.getApplicationInfo().targetSdkVersion;
        } catch (Throwable ignored) { }
        if (targetSdk < android.os.Build.VERSION_CODES.O) return true;
        return adapter.notification.ToastWindowTokens.isToastToken(token);
    }

    // W-5: WMS (DisplayPolicy) caps a TYPE_TOAST window's hideTimeoutMilliseconds
    // at TOAST_WINDOW_TIMEOUT and hides (does not remove) the window when it
    // fires, so a toast whose owner never hides it cannot stay on screen.
    private static final long TOAST_WINDOW_TIMEOUT = 3500 + 600;  // LONG_DELAY + anim buffer
    private final android.os.Handler mToastTimeoutHandler =
            new android.os.Handler(android.os.Looper.getMainLooper());
    private final java.util.Set<Integer> mToastTimeoutArmed =
            java.util.concurrent.ConcurrentHashMap.newKeySet();

    private void armToastHideTimeout(WindowSessionRecord rec, int sessionId,
            WindowManager.LayoutParams a) {
        if (!mToastTimeoutArmed.add(sessionId)) return;  // counted from first VISIBLE
        long timeout = a.hideTimeoutMilliseconds;
        if (timeout < 0 || timeout > TOAST_WINDOW_TIMEOUT) timeout = TOAST_WINDOW_TIMEOUT;
        mToastTimeoutHandler.postDelayed(() -> {
            if (!mToastTimeoutArmed.remove(sessionId)) return;
            int rc = nativeHideWindow(sessionId);
            AdapterLog.w(TAG, "toast window session=" + sessionId + " hidden by hide timeout ("
                    + TOAST_WINDOW_TIMEOUT + " ms cap) rc=" + rc);
        }, rec, timeout);
    }

    private void disarmToastHideTimeout(WindowSessionRecord rec) {
        mToastTimeoutHandler.removeCallbacksAndMessages(rec);
        mToastTimeoutArmed.remove(rec.sessionId);
    }

    private int buildAddDisplayFlags(WindowManager.LayoutParams attrs) {
        int flags = android.view.WindowManagerGlobal.ADD_FLAG_IN_TOUCH_MODE;
        boolean isSystemWindow = (attrs == null || attrs.token == null);
        // Sub-windows (PopupWindow's TYPE_APPLICATION_PANEL=1000 .. LAST_SUB_WINDOW
        // =1999) inherit their parent activity's visibility in real WMS: they are
        // only added while the parent is visible, and their attrs.token is the
        // parent's WINDOW token, never an ability token — so it is never in
        // OhTokenRegistry and findOhToken returns null.  Without treating them as
        // client-visible, ADD_FLAG_APP_VISIBLE is withheld -> ViewRootImpl
        // mAppVisible=false -> getHostVisibility()=GONE -> relayout reports GONE ->
        // the relayout GONE branch RemoveWindow's the popup, so it leaves the WMS
        // WindowNodeContainer, MMI's TraverseContainer never enumerates it, and
        // touch falls back to the focus window (Toutiao privacy dialog 同意 button
        // unresponsive, 2026-08-14).
        boolean isSubWindow = attrs != null
                && attrs.type >= WindowManager.LayoutParams.FIRST_SUB_WINDOW
                && attrs.type <= WindowManager.LayoutParams.LAST_SUB_WINDOW;
        // A system-type window (FIRST_SYSTEM_WINDOW..LAST_SYSTEM_WINDOW, e.g.
        // TYPE_TOAST) whose token is not an Activity token belongs to a WMS
        // WindowToken without an ActivityRecord, which AOSP treats as client
        // visible (NotificationManager_Adapter_design_v2 5.6 W-1).
        boolean isSystemType = attrs != null
                && attrs.type >= WindowManager.LayoutParams.FIRST_SYSTEM_WINDOW
                && attrs.type <= WindowManager.LayoutParams.LAST_SYSTEM_WINDOW;
        boolean isActivityToken = attrs != null
                // Any adapter Activity token, including one started in-process
                // (no OH token of its own): AOSP mActivityRecord != null.
                && adapter.core.OhTokenRegistry.findRecord(attrs.token) != null;
        boolean isClientVisible = isSystemWindow || isSubWindow
                || isActivityToken || isSystemType;
        if (isClientVisible) {
            flags |= android.view.WindowManagerGlobal.ADD_FLAG_APP_VISIBLE;
        }
        return flags;
    }

    // 2026-07-21, tried and reverted: gating ADD_FLAG_APP_VISIBLE per Activity token
    // (withhold it until the main window is added, then dispatch appVisibility to all
    // of the token's windows) to stop gallery's onCreate Dialog from appearing ~470ms
    // before the main window.  It does not work, because this flag is NOT the
    // on-screen switch — it only controls whether the CLIENT draws.  The OH window is
    // put on the RS tree unconditionally by createSession's AddWindow, independent of
    // this flag.  Withholding it therefore changed nothing about the ordering and
    // instead produced churn: window added to the RS tree (and taking focus) at
    // createSession, then RemoveWindow'd ~180ms later when relayout reported GONE
    // (hideWindow does RemoveWindow), then added again on the unified dispatch —
    // visible to the user as a new flash before the dialog, plus a stale dialog in the
    // recents thumbnail.  Any real fix has to group the OH-side AddWindow/RemoveWindow
    // timing, not the client draw flag — and must avoid the P0 first-frame-gate trap
    // (see oh_window_manager_client.cpp createSession).

    /**
     * [BRIDGED] addToDisplayAsUser -> OH ISceneSessionManager.CreateAndConnectSpecificSession (with userId)
     */
    @Override
    public int addToDisplayAsUser(IWindow window, WindowManager.LayoutParams attrs,
            int viewVisibility, int layerStackId, int userId, int requestedVisibleTypes,
            InputChannel outInputChannel, WindowRelayoutResult outResult)
            throws RemoteException {
        AdapterLog.d(TAG, "[OH_WSA] ENTRY addToDisplayAsUser userId=" + userId
                + " attrs.type=" + attrs.type
                + " flags=0x" + Integer.toHexString(attrs.flags)
                + " (HW_ACCEL=" + ((attrs.flags
                        & WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED) != 0)
                + ")");
        logBridged("addToDisplayAsUser", "-> OH ISceneSessionManager.CreateAndConnectSpecificSession");
        try {
            int r = addToDisplay(window, attrs, viewVisibility, layerStackId,
                    requestedVisibleTypes, outInputChannel, outResult);
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA] addToDisplayAsUser delegate returned " + r);
            return r;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "[OH_WSA] addToDisplayAsUser delegate threw ", t);
            throw t;
        }
    }


    /**
     * [BRIDGED] remove -> OH ISession.Disconnect + ISceneSessionManager.DestroySession
     */
    @Override
    public void remove(IBinder windowBinder) throws RemoteException {
        // AOSP 17 passes the window binder (ViewRootImpl: mWindow.asBinder()),
        // which is exactly the record key used throughout this class.
        logBridged("remove", "-> OH ISession.Disconnect");

        InputEventBridge.getInstance().destroyInputChannel(windowBinder);

        WindowIdImpl wid = mWindowIds.remove(windowBinder);
        if (wid != null) wid.onRemoved();

        WindowSessionRecord rec = mByWindow.remove(windowBinder);
        if (rec == null) {
            AdapterLog.w(TAG, "remove: no session found for window");
            return;
        }
        boolean wasPending;
        synchronized (mPendingAdds) {
            wasPending = mPendingAdds.remove(windowBinder) != null;
        }
        if (wasPending) {
            // P2.4: removed before its Activity's main window came: no OH session.
            mBySession.remove(rec.sessionId, rec);
            AdapterLog.i(TAG, "remove: pending window " + rec.sessionId + " dropped (never connected)");
            return;
        }
        // P2.2: a removed window stops dimming (AOSP: it leaves the Dimmer's
        // candidates); the task's dim falls back or fades out.
        dimWindowGone(rec);
        if (rec.taskSessionId > 0 && !rec.taskRootWindow) {
            // Extra task window (design 5.4): detach the child surface; the
            // task session is never destroyed from here.
            mBySession.remove(rec.sessionId, rec);
            disarmToastHideTimeout(rec);
            nativeDestroyOHSurface(rec.sessionId);
            nativeDetachTaskWindow(rec.sessionId);
            SurfaceControl xsc = rec.surfaceControl;
            if (xsc != null && xsc.isValid()) xsc.release();
            if (rec.activityToken != null) {
                adapter.activity.AdapterTaskManager.getInstance().onWindowDetached(rec.activityToken);
            }
            AdapterLog.i(TAG, "task window detached: id=" + rec.sessionId
                    + " session=" + rec.taskSessionId);
            return;
        }
        if (rec.taskRootWindow && rec.activityToken != null
                && adapter.activity.AdapterTaskManager.getInstance().hasOtherLiveRecords(rec.activityToken)) {
            // Root window of an in-process task whose stack lives on: drop this
            // window's surface but keep the session connected; the task drop
            // disconnects it later (destroyTaskSession).
            mBySession.remove(rec.sessionId, rec);
            disarmToastHideTimeout(rec);
            nativeDestroyOHSurface(rec.sessionId);
            nativeSetTaskWindowVisible(rec.sessionId, false);
            SurfaceControl rsc = rec.surfaceControl;
            if (rsc != null && rsc.isValid()) rsc.release();
            adapter.activity.AdapterTaskManager.getInstance().onRootWindowRemoved(rec.activityToken);
            AdapterLog.i(TAG, "task root window removed, session kept: id=" + rec.sessionId);
            return;
        }
        // RC-56: Activity relaunch (preserveWindow=false) removes the old
        // DecorView before attaching the replacement Activity's DecorView with
        // the SAME ActivityToken & OH AbilityRecord.  Keep the OH SceneSession
        // connected so addToDisplayAsUser reuses it instead of calling
        // ConnectInner on an already-connected session (wsErr=1005).
        boolean isMainApp = rec.lastAttrs != null && isMainAppWindow(rec.lastAttrs.type);
        if (isMainApp && rec.activityToken != null
                && adapter.core.OhTokenRegistry.findOhToken(rec.activityToken) != null
                && !adapter.core.OhTokenRegistry.isDestroying(rec.activityToken)) {
            if (rec.taskRootWindow) mTaskRootWindows.remove(windowBinder);
            mNotifiedDrawingSessions.remove(rec.sessionId);
            mBySession.remove(rec.sessionId, rec);
            disarmToastHideTimeout(rec);
            nativeDestroyOHSurface(rec.sessionId);
            SurfaceControl rsc = rec.surfaceControl;
            if (rsc != null && rsc.isValid()) {
                rsc.release();
            }
            adapter.core.OhTokenRegistry.setMainSessionId(rec.activityToken, rec.sessionId);
            WindowCallbackBridge.rememberRebindOrigin(rec.sessionId, windowBinder);
            AdapterLog.i(TAG, "RC-56: main window removed for non-destroying activity; "
                    + "preserving OH session id=" + rec.sessionId + " for relaunch reuse");
            return;
        }
        if (rec.taskRootWindow) mTaskRootWindows.remove(windowBinder);
        WindowCallbackBridge.clearRebindForSession(rec.sessionId);
        mNotifiedDrawingSessions.remove(rec.sessionId);
        sPendingFocusSessions.remove(rec.sessionId);
        mBySession.remove(rec.sessionId, rec);
        disarmToastHideTimeout(rec);
        // Destroy order unchanged: surface first, then the OH session.  Neither
        // native call reads Java-side state, so the record is dropped after.
        nativeDestroyOHSurface(rec.sessionId);
        nativeDestroySession(rec.sessionId);
        SurfaceControl sc = rec.surfaceControl;
        if (sc != null && sc.isValid()) {
            sc.release();
        }
        if (AdapterLog.on(AdapterLog.INFO)) AdapterLog.i(TAG, "OH session destroyed: id=" + rec.sessionId);
    }

    // ====================================================================
    // Android task windows (Android_Task_InProcess_design 5.4)
    // ====================================================================

    /**
     * addToDisplay of an in-process Activity's main window: attach it to the
     * task session as an extra child surface, then the same steps as the main
     * path (index, attrs, InputChannel, insets, attached frame, flags).  No
     * orientation at add (applyTaskTop sets the session's); system bars and
     * input truth are applied only while it is the task top (else stored).
     */
    private int addTaskWindow(IWindow window, WindowManager.LayoutParams attrs, String windowName,
            int requestedVisibleTypes, InputChannel outInputChannel, WindowRelayoutResult outResult,
            InsetsState insetsState) {
        adapter.activity.AdapterTaskManager tasks = adapter.activity.AdapterTaskManager.getInstance();
        int taskSession = tasks.sessionIdOf(attrs.token);
        int[] info;
        try {
            info = nativeAttachTaskWindow(taskSession, windowName);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "nativeAttachTaskWindow failed session=" + taskSession, t);
            return android.view.WindowManagerGlobal.ADD_INVALID_DISPLAY;
        }
        if (info == null || info.length < 6) {
            AdapterLog.e(TAG, "nativeAttachTaskWindow returned malformed array");
            return android.view.WindowManagerGlobal.ADD_INVALID_DISPLAY;
        }
        if (info[0] < 0) {
            int addCode = mapWsErrorToAddCode(info[5]);
            AdapterLog.e(TAG, "Failed to attach task window to session " + taskSession
                    + ", wsErr=" + info[5] + " -> addCode=" + addCode);
            return addCode;
        }
        WindowSessionRecord rec = new WindowSessionRecord(window.asBinder(), info);
        rec.taskSessionId = taskSession;
        rec.taskRootWindow = false;
        rec.activityToken = attrs.token;
        rec.requestedVisibleTypes = requestedVisibleTypes;
        indexSession(rec);
        rememberAttrs(info[0], attrs);
        AdapterLog.i(TAG, "task window attached: id=" + info[0] + " session=" + taskSession
                + " size=" + info[3] + "x" + info[4] + " token=" + attrs.token);
        // Gated to the task top inside both (isTaskWindowNotTop).
        applySystemBarRequest(info[0], attrs.type, requestedVisibleTypes, "add-task");
        updateInputTruth(info[0], android.view.WindowLayout.UNSPECIFIED_LENGTH,
                android.view.WindowLayout.UNSPECIFIED_LENGTH);
        if (outInputChannel != null) {
            InputChannel clientChannel = InputEventBridge.getInstance()
                    .createInputChannelPair(window.asBinder(), info[0], windowName);
            clientChannel.copyTo(outInputChannel);
        }
        if (insetsState != null) {
            insetsState.set(buildBarInsetsState(info[0], "add-task"));
        }
        if (outResult != null) {
            outResult.frames.compatScale = 1.0f;
            int[] wh = getDefaultDisplaySize();
            outResult.frames.attachedFrame = new Rect(0, 0,
                    info[3] > 0 ? info[3] : wh[0], info[4] > 0 ? info[4] : wh[1]);
        }
        tasks.onWindowAttached(attrs.token, info[0]);
        return buildAddDisplayFlags(attrs);
    }

    /** A window of an in-process task (the driver owns its visibility). */
    private static boolean isInProcessTaskWindow(WindowSessionRecord rec) {
        return rec != null && rec.taskSessionId > 0 && rec.activityToken != null
                && adapter.activity.AdapterTaskManager.getInstance().isInProcess(rec.activityToken);
    }

    /** In-process task window that is not its task's top: session-level properties stay with the top. */
    private static boolean isTaskWindowNotTop(WindowSessionRecord rec) {
        return isInProcessTaskWindow(rec)
                && !adapter.activity.AdapterTaskManager.getInstance().isTaskTop(rec.activityToken);
    }

    /** Live window records of task session {@code sessionId} (root window first when present). */
    private java.util.List<WindowSessionRecord> taskWindowsFor(int sessionId) {
        java.util.ArrayList<WindowSessionRecord> out = new java.util.ArrayList<>();
        if (sessionId <= 0) return out;
        for (WindowSessionRecord r : mBySession.values()) {
            if (r.taskSessionId != sessionId) continue;
            if (r.taskRootWindow) out.add(0, r); else out.add(r);
        }
        return out;
    }

    /**
     * relayout visibility of an in-process task window (replaces the covered /
     * deferred-hide heuristic for it): the child surface follows the window;
     * the session is shown while the task is OH-foreground, and hidden (root
     * session id) only when the task is background and none of its windows is
     * visible any more.
     */
    private void handleTaskWindowVisibility(WindowSessionRecord rec, int viewVisibility) {
        adapter.activity.AdapterTaskManager tasks = adapter.activity.AdapterTaskManager.getInstance();
        boolean visible = viewVisibility == android.view.View.VISIBLE;
        int session = rec.taskSessionId;
        rec.deferredHide = false;
        int rc = nativeSetTaskWindowVisible(rec.sessionId, visible);
        boolean fg = tasks.isOhForeground(rec.activityToken);
        AdapterLog.d(TAG, "[OH_WSA-relayout] task window id=" + rec.sessionId + " session=" + session
                + " visible=" + visible + " ohForeground=" + fg + " rc=" + rc);
        if (visible) {
            if (fg) {
                if (MainSessionForegroundResyncLogic.needsHideBeforeShow(false, session, true)) {
                    int rcResync = nativeHideWindow(session);
                    AdapterLog.i(TAG, "[OH_WSA-relayout] task session=" + session
                            + " resynced C++ visible cache before Foreground (hideRc=" + rcResync + ")");
                    if (rcResync == 0) {
                        MainSessionForegroundResyncLogic.noteClientHidden(session);
                    }
                }
                int rcShow = nativeShowWindow(session);
                if (rcShow != 0) {
                    AdapterLog.d(TAG, "[OH_WSA-relayout] task nativeShowWindow session=" + session
                            + " rc=" + rcShow);
                } else {
                    MainSessionForegroundResyncLogic.noteClientShown(session);
                    replayPendingFocusAfterShow(session);
                }
            }
            flushDeferredHides();
            return;
        }
        if (fg) return;
        for (WindowSessionRecord r : taskWindowsFor(session)) {
            if (r != rec && r.lastViewVis == android.view.View.VISIBLE) {
                // C++ rec->visible stays true while OHOS moved this task session to
                // STATE_BACKGROUND; mark server-deactivated so the next foreground show
                // resyncs C++ rec->visible before calling nativeShowWindow(session).
                MainSessionForegroundResyncLogic.noteServerDeactivated(session);
                return;
            }
        }
        sPendingFocusSessions.remove(session);
        int rcHide = nativeHideWindow(session);
        if (rcHide != 0) {
            AdapterLog.d(TAG, "[OH_WSA-relayout] task nativeHideWindow session=" + session
                    + " rc=" + rcHide);
        } else {
            MainSessionForegroundResyncLogic.noteClientHidden(session);
        }
        flushDeferredHides();
    }

    /**
     * Session properties follow the task top (design 5.4; TaskLifecycleDriver
     * on every top change): orientation, system bars, input truth, input route
     * and window focus.  Returns the input target window id (-1 = the session's
     * own window).
     */
    public static int applyTaskTop(int sessionId, IBinder topToken, IBinder[] tokens) {
        WindowSessionAdapter self = sInstance;
        if (self == null || sessionId <= 0 || topToken == null) return -1;
        java.util.List<WindowSessionRecord> wins = self.taskWindowsFor(sessionId);
        WindowSessionRecord top = null;
        for (WindowSessionRecord r : wins) {
            if (r.activityToken == topToken) top = r;
        }
        if (top == null) {
            AdapterLog.i(TAG, "[OH_WSA-task] applyTaskTop session=" + sessionId
                    + ": top window not attached yet (applied on attach)");
            return -1;
        }
        try {
            int orientation = resolveActivityOrientation(topToken);
            int rc = nativeUpdateSessionOrientation(top.sessionId, orientation);
            AdapterLog.d(TAG, "[OH_WSA-task] top orientation=" + orientation + " rc=" + rc);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "applyTaskTop: orientation failed", t);
        }
        WindowManager.LayoutParams a = top.lastAttrs;
        self.applySystemBarRequest(top.sessionId,
                a == null ? WindowManager.LayoutParams.TYPE_BASE_APPLICATION : a.type,
                top.requestedVisibleTypes, "task-top");
        top.inputTruthExpressed = null;
        self.updateInputTruth(top.sessionId, top.lastReqW, top.lastReqH);
        int target = top.taskRootWindow ? -1 : top.sessionId;
        InputEventBridge.getInstance().setTaskInputTarget(sessionId, target);
        boolean fg = adapter.activity.AdapterTaskManager.getInstance().isOhForeground(topToken);
        if (fg && MainSessionForegroundResyncLogic.needsHideBeforeShow(false, sessionId, true)) {
            int taskSid = sessionId;
            int rcResync = nativeHideWindow(taskSid);
            AdapterLog.i(TAG, "[OH_WSA-task] applyTaskTop session=" + taskSid
                    + " resynced C++ visible cache before Foreground (hideRc=" + rcResync + ")");
            if (rcResync == 0) {
                MainSessionForegroundResyncLogic.noteClientHidden(taskSid);
            }
            int rcShow = nativeShowWindow(taskSid);
            if (rcShow == 0) {
                MainSessionForegroundResyncLogic.noteClientShown(taskSid);
                replayPendingFocusAfterShow(taskSid);
            }
        }
        for (WindowSessionRecord r : wins) {
            boolean focus = (r == top) && fg;
            WindowCallbackBridge.dispatchWindowFocus(r.windowBinder, focus);
        }
        AdapterLog.i(TAG, "[OH_WSA-task] applyTaskTop session=" + sessionId + " top window="
                + top.sessionId + " inputTarget=" + target + " windows=" + wins.size()
                + " stack=" + (tokens == null ? 0 : tokens.length));
        return target;
    }

    /** Session persistentId for an OH ability token (task id before the root window connects); -1 unknown. */
    /**
     * Back on a task's last Activity, the OH-native way (WindowSceneSessionImpl
     * ::PerformBack -> ISession::RequestSessionBack): SceneBoard handles it;
     * moveToBackground=true is Android's moveTaskToBack (back to the desktop,
     * process kept).  Returns the WSError, or Integer.MIN_VALUE when the native
     * is unavailable / sessionId is invalid.
     */
    /**
     * REORDER_TO_FRONT (Android_Task_InProcess T2): put the window of an
     * Activity of an in-process task above the task's other windows.
     * Returns 0, -1 (unknown window), or -2 (no window / native unavailable).
     */
    public static int moveTaskWindowToTop(IBinder activityToken) {
        WindowSessionAdapter self = sInstance;
        if (self == null || activityToken == null) return -2;
        WindowSessionRecord rec = null;
        for (WindowSessionRecord r : self.mBySession.values()) {
            if (r != null && r.activityToken == activityToken) {
                rec = r;
                break;
            }
        }
        if (rec == null) return -2;
        try {
            return nativeMoveTaskWindowToTop(rec.sessionId);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeMoveTaskWindowToTop unavailable", e);
            return -2;
        }
    }

    public static int requestSessionBack(int sessionId, boolean moveToBackground) {
        if (sessionId <= 0) return Integer.MIN_VALUE;
        try {
            return nativeRequestSessionBack(sessionId, moveToBackground);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeRequestSessionBack unavailable", e);
            return Integer.MIN_VALUE;
        }
    }

    /**
     * Ends the task's session the way an OH UIAbility terminateSelf does under
     * SceneBoard (ISession::TerminateSession): SceneBoard plays the exit
     * transition, picks what to show next and closes the ability through AMS.
     * Returns Integer.MIN_VALUE when there is no session to address.
     */
    public static int terminateSession(int sessionId, int resultCode) {
        if (sessionId <= 0) return Integer.MIN_VALUE;
        MainSessionForegroundResyncLogic.noteSessionClosed(sessionId);
        try {
            return nativeTerminateSession(sessionId, resultCode);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeTerminateSession unavailable", e);
            return Integer.MIN_VALUE;
        }
    }

    public static int terminateSessionWithResult(int sessionId, int resultCode,
            android.content.Intent resultData) {
        if (sessionId <= 0) return Integer.MIN_VALUE;
        if (resultData == null) return terminateSession(sessionId, resultCode);
        MainSessionForegroundResyncLogic.noteSessionClosed(sessionId);
        try {
            adapter.activity.CrossProcessResultBridge.PackedResult packed =
                    adapter.activity.CrossProcessResultBridge.packResultIntent(resultData);
            return nativeTerminateSessionWithResult(sessionId, resultCode,
                    packed.action, packed.uri, packed.type, packed.extrasJson, packed.hasData);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeTerminateSessionWithResult unavailable", e);
            return terminateSession(sessionId, resultCode);
        }
    }

    /**
     * RC-47: Terminate a SceneBoard main session allocated by OH AMS (present in
     * OhSessionRegistry) for a root Activity that called finish() before adding
     * any Android window (e.g. Theme.NoDisplay trampolines such as Play Games'
     * GamesSignInActivity).  Calling AMS TerminateAbility alone leaves the
     * SceneBoard launch placeholder session stuck foreground over the caller;
     * connecting and immediately issuing ISession::TerminateSession lets
     * SceneBoard dismiss the session cleanly and restore focus to the caller.
     */
    private static final long HEADLESS_SESSION_WAIT_MS = 300L;

    private static final class PendingHeadlessTerminate {
        final long ohTokenAddr;
        final String bundleName;
        final String abilityName;
        final int resultCode;
        final android.content.Intent resultData;
        Runnable fallbackTask;

        PendingHeadlessTerminate(long ohTokenAddr, String bundleName, String abilityName,
                int resultCode, android.content.Intent resultData) {
            this.ohTokenAddr = ohTokenAddr;
            this.bundleName = bundleName;
            this.abilityName = abilityName;
            this.resultCode = resultCode;
            this.resultData = resultData;
        }
    }

    private static final java.util.concurrent.ConcurrentHashMap<Long, PendingHeadlessTerminate>
            sPendingHeadlessTerminates = new java.util.concurrent.ConcurrentHashMap<>();
    // r5k: Serialize main SceneSession connect/reuse between off-main OH-FgWatchdog
    // ensureSessionForegroundForStart() and main-thread addToDisplay() so they can
    // never race and double-connect connectMainSession() (wsErr=14).
    private static final Object sMainConnectLock = new Object();
    // r4y: Main SceneSessions pre-connected + foregrounded before an early
    // onCreate() StartAbility (trampoline) so SceneBoard sees STATE_FOREGROUND
    // instead of STATE_DISCONNECT (DisallowActivationFromPendingBackground).
    private static final java.util.concurrent.ConcurrentHashMap<Long, Integer>
            sPreconnectedSessions = new java.util.concurrent.ConcurrentHashMap<>();
    private static final java.util.concurrent.ConcurrentHashMap<Long, Object>
            sSessionInfoSignals = new java.util.concurrent.ConcurrentHashMap<>();
    // r5l: Sessions whose foreground requestFocusForOhToken failed while hidden
    // (e.g. ret=8 during warm BG->FG before relayout calls nativeShowWindow);
    // replayed once when nativeShowWindow succeeds, cleared on hide/destroy.
    private static final java.util.Set<Integer>
            sPendingFocusSessions = java.util.concurrent.ConcurrentHashMap.newKeySet();
    private static final long PRECONNECT_SESSION_WAIT_MS = 1000L;
    private static final long MAIN_SESSION_WAIT_MS = 1500L;

    /**
     * Wait up to {@code timeoutMs} for OH AMS to deliver SessionInfo for
     * {@code ohTokenAddr} via ScheduleAbilityTransaction, flushing any queued
     * ApplicationForegrounded ack off-main-thread so AMS can proceed while
     * the main looper is inside onCreate()/onResume().
     */
    static int waitForSessionInfo(long ohTokenAddr, long timeoutMs) {
        if (ohTokenAddr == 0L) return 0;
        int pid = persistentIdForOhToken(ohTokenAddr);
        if (pid > 0 || timeoutMs <= 0L) return pid;
        Object signal = sSessionInfoSignals.computeIfAbsent(ohTokenAddr, k -> new Object());
        adapter.activity.AppSchedulerBridge.enterSessionInfoWait();
        try {
            long deadline = android.os.SystemClock.uptimeMillis() + timeoutMs;
            synchronized (signal) {
                while ((pid = persistentIdForOhToken(ohTokenAddr)) <= 0) {
                    long rem = deadline - android.os.SystemClock.uptimeMillis();
                    if (rem <= 0L) break;
                    try {
                        signal.wait(rem);
                    } catch (InterruptedException ie) {
                        Thread.currentThread().interrupt();
                        break;
                    }
                }
            }
        } finally {
            adapter.activity.AppSchedulerBridge.exitSessionInfoWait();
            sSessionInfoSignals.remove(ohTokenAddr, signal);
        }
        return pid;
    }

    /**
     * r4y: Ensure the caller's OH SceneSession is connected and FOREGROUND
     * before issuing OH StartAbility.  A trampoline Activity (such as Google
     * Play's AssetBrowserActivity) calling startActivity() inside onCreate()
     * before adding any Android window leaves its SceneBoard SceneSession in
     * STATE_DISCONNECT (0), causing SceneBoard to reject NotifySCBPendingActivation
     * with DisallowActivationFromPendingBackground.
     *
     * Fast-path no-op when a main window or pre-connected session already exists.
     */
    public static int ensureSessionForegroundForStart(long ohTokenAddr) {
        if (ohTokenAddr == 0L) return 0;
        IBinder activityToken = adapter.core.OhTokenRegistry.findByOhToken(ohTokenAddr);
        if (activityToken == null || adapter.core.OhTokenRegistry.isDestroying(activityToken)) {
            return 0;
        }
        WindowSessionAdapter self = sInstance;
        if (self != null && self.mainWindowRecordOf(activityToken) != null) {
            return 0;
        }
        adapter.activity.AdapterTaskManager tasks = adapter.activity.AdapterTaskManager.getInstance();
        if (tasks != null && tasks.sessionIdOf(activityToken) > 0) {
            return 0;
        }
        Integer already = sPreconnectedSessions.get(ohTokenAddr);
        if (already != null && already > 0) {
            return already;
        }
        int existing = adapter.core.OhTokenRegistry.getMainSessionId(activityToken);
        if (existing > 0) {
            try {
                nativeShowWindow(existing);
            } catch (Throwable ignored) { }
            return existing;
        }
        int pid = persistentIdForOhToken(ohTokenAddr);
        if (pid <= 0) {
            Object signal = sSessionInfoSignals.computeIfAbsent(ohTokenAddr, k -> new Object());
            adapter.activity.AppSchedulerBridge.beginSessionInfoWait();
            try {
                long deadline = android.os.SystemClock.uptimeMillis() + PRECONNECT_SESSION_WAIT_MS;
                synchronized (signal) {
                    while ((pid = persistentIdForOhToken(ohTokenAddr)) <= 0) {
                        long rem = deadline - android.os.SystemClock.uptimeMillis();
                        if (rem <= 0L) break;
                        try {
                            signal.wait(rem);
                        } catch (InterruptedException ie) {
                            Thread.currentThread().interrupt();
                            break;
                        }
                    }
                }
            } finally {
                adapter.activity.AppSchedulerBridge.endSessionInfoWait();
                sSessionInfoSignals.remove(ohTokenAddr, signal);
            }
        }
        if (pid <= 0) {
            AdapterLog.d(TAG, "ensureSessionForegroundForStart: no SessionInfo for ohToken=0x"
                    + Long.toHexString(ohTokenAddr));
            return 0;
        }
        synchronized (sMainConnectLock) {
            // Re-check under sMainConnectLock in case main-thread addToDisplay connected
            // or the Activity started destroying while we waited for SessionInfo.
            if (adapter.core.OhTokenRegistry.isDestroying(activityToken)) {
                return 0;
            }
            WindowSessionAdapter liveSelf = sInstance;
            if (liveSelf != null && liveSelf.mainWindowRecordOf(activityToken) != null) {
                return 0;
            }
            adapter.activity.AdapterTaskManager liveTasks = adapter.activity.AdapterTaskManager.getInstance();
            if (liveTasks != null && liveTasks.sessionIdOf(activityToken) > 0) {
                return 0;
            }
            Integer alreadyLocked = sPreconnectedSessions.get(ohTokenAddr);
            if (alreadyLocked != null && alreadyLocked > 0) {
                return alreadyLocked;
            }
            int existingLocked = adapter.core.OhTokenRegistry.getMainSessionId(activityToken);
            if (existingLocked > 0) {
                try {
                    nativeShowWindow(existingLocked);
                } catch (Throwable ignored) { }
                return existingLocked;
            }
            String pkg = android.app.ActivityThread.currentPackageName();
            String b = (pkg != null && !pkg.isEmpty()) ? pkg : "android";
            String a = "MainAbility";
            android.app.ActivityThread at = android.app.ActivityThread.currentActivityThread();
            if (at != null) {
                android.app.Activity act = at.getActivity(activityToken);
                if (act != null && act.getComponentName() != null
                        && act.getComponentName().getClassName() != null) {
                    a = act.getComponentName().getClassName();
                }
            }
            int orientation = android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED;
            try {
                orientation = resolveActivityOrientation(activityToken);
            } catch (Throwable ignored) { }
            int[] dispWH = liveSelf != null ? liveSelf.getDefaultDisplaySize() : new int[] { 1080, 2400 };
            WindowCallbackBridge.PreconnectPlaceholder placeholder =
                    new WindowCallbackBridge.PreconnectPlaceholder();
            try {
                int[] info = nativeCreateSession(placeholder, b, a, "entry", "PreConnectStart",
                        WindowManager.LayoutParams.TYPE_BASE_APPLICATION, 0, dispWH[0], dispWH[1],
                        orientation, 0, ohTokenAddr, -1);
                if (info == null || info.length < 6 || info[0] <= 0) {
                    AdapterLog.w(TAG, "ensureSessionForegroundForStart: connect failed ohToken=0x"
                            + Long.toHexString(ohTokenAddr) + " persistentId=" + pid);
                    return 0;
                }
                int sessionId = info[0];
                int showRc = nativeShowWindow(sessionId);
                sPreconnectedSessions.put(ohTokenAddr, sessionId);
                adapter.core.OhTokenRegistry.setMainSessionId(activityToken, sessionId);
                WindowCallbackBridge.rememberRebindOrigin(sessionId, placeholder);
                AdapterLog.i(TAG, "ensureSessionForegroundForStart: connected & foregrounded persistentId="
                        + sessionId + " ohToken=0x" + Long.toHexString(ohTokenAddr)
                        + " orientation=" + orientation + " showRc=" + showRc);
                return sessionId;
            } catch (Throwable t) {
                AdapterLog.w(TAG, "ensureSessionForegroundForStart failed for ohToken=0x"
                        + Long.toHexString(ohTokenAddr) + ": " + t);
                return 0;
            }
        }
    }

    public static int terminateUnconnectedSession(long ohTokenAddr, String bundleName,
            String abilityName, int resultCode) {
        return terminateUnconnectedSessionWithResult(ohTokenAddr, bundleName, abilityName,
                resultCode, null);
    }

    public static int terminateUnconnectedSessionWithResult(long ohTokenAddr, String bundleName,
            String abilityName, int resultCode, android.content.Intent resultData) {
        if (ohTokenAddr == 0L) return Integer.MIN_VALUE;
        Integer preId = sPreconnectedSessions.remove(ohTokenAddr);
        if (preId != null && preId > 0) {
            IBinder actToken = adapter.core.OhTokenRegistry.findByOhToken(ohTokenAddr);
            if (actToken != null && adapter.core.OhTokenRegistry.getMainSessionId(actToken) == preId) {
                adapter.core.OhTokenRegistry.setMainSessionId(actToken, -1);
            }
            WindowCallbackBridge.clearRebindForSession(preId);
            MainSessionForegroundResyncLogic.noteSessionClosed(preId);
            int rc = resultData != null
                    ? terminateSessionWithResult(preId, resultCode, resultData)
                    : nativeTerminateSession(preId, resultCode);
            AdapterLog.i(TAG, "terminateUnconnectedSession: terminated pre-connected persistentId="
                    + preId + " code=" + resultCode + " hasData=" + (resultData != null)
                    + " rc=" + rc);
            return rc;
        }
        IBinder existingActToken = adapter.core.OhTokenRegistry.findByOhToken(ohTokenAddr);
        int existingMainId = (existingActToken != null)
                ? adapter.core.OhTokenRegistry.getMainSessionId(existingActToken) : -1;
        if (existingMainId > 0) {
            adapter.core.OhTokenRegistry.setMainSessionId(existingActToken, -1);
            WindowCallbackBridge.clearRebindForSession(existingMainId);
            MainSessionForegroundResyncLogic.noteSessionClosed(existingMainId);
            int rc = resultData != null
                    ? terminateSessionWithResult(existingMainId, resultCode, resultData)
                    : nativeTerminateSession(existingMainId, resultCode);
            AdapterLog.i(TAG, "terminateUnconnectedSession: terminated already-connected persistentId="
                    + existingMainId + " code=" + resultCode + " hasData=" + (resultData != null)
                    + " rc=" + rc);
            return rc;
        }
        String b = (bundleName != null && !bundleName.isEmpty()) ? bundleName : "android";
        String a = (abilityName != null && !abilityName.isEmpty()) ? abilityName : "MainAbility";
        int pid = persistentIdForOhToken(ohTokenAddr);
        if (pid <= 0) {
            // RC-47/RC-52: A Theme.NoDisplay Activity calling finish() inside onCreate()
            // can beat OH AMS's first ScheduleAbilityTransaction (which delivers SessionInfo
            // to OhSessionRegistry). Falling back immediately to bare AMS TerminateAbility
            // leaves SceneBoard stuck without returning foreground focus to the caller.
            // Park until onScheduleAbilityTransaction registers SessionInfo, with a bounded
            // fallback to AMS TerminateAbility if SessionInfo never arrives.
            PendingHeadlessTerminate pending = new PendingHeadlessTerminate(
                    ohTokenAddr, b, a, resultCode, resultData);
            PendingHeadlessTerminate prev = sPendingHeadlessTerminates.put(ohTokenAddr, pending);
            android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
            if (prev != null && prev.fallbackTask != null) {
                main.removeCallbacks(prev.fallbackTask);
            }
            Runnable fallback = () -> {
                if (sPendingHeadlessTerminates.remove(ohTokenAddr, pending)) {
                    int latePid = persistentIdForOhToken(ohTokenAddr);
                    if (latePid > 0 && executeUnconnectedTerminate(ohTokenAddr, latePid, b, a,
                            resultCode, resultData) == 0) {
                        return;
                    }
                    AdapterLog.w(TAG, "terminateUnconnectedSession: SessionInfo wait timed out"
                            + " ohToken=0x" + Long.toHexString(ohTokenAddr)
                            + " -> AMS TerminateAbility fallback");
                    adapter.activity.ActivityClientControllerAdapter.terminateForTaskWithResult(
                            ohTokenAddr, resultCode, resultData);
                }
            };
            pending.fallbackTask = fallback;
            main.postDelayed(fallback, HEADLESS_SESSION_WAIT_MS);
            AdapterLog.i(TAG, "terminateUnconnectedSession: deferred waiting for SessionInfo"
                    + " ohToken=0x" + Long.toHexString(ohTokenAddr) + " code=" + resultCode
                    + " hasData=" + (resultData != null));
            return 0;
        }
        return executeUnconnectedTerminate(ohTokenAddr, pid, b, a, resultCode, resultData);
    }

    /**
     * Called from AbilitySchedulerBridge.onScheduleAbilityTransaction right after C++
     * registers SessionInfo in OhSessionRegistry (or removes it on INITIAL).
     */
    public static void flushPendingHeadlessTerminate(long ohTokenAddr, boolean isInitial) {
        if (ohTokenAddr == 0L) return;
        Object signal = sSessionInfoSignals.get(ohTokenAddr);
        if (signal != null) {
            synchronized (signal) {
                signal.notifyAll();
            }
        }
        if (isInitial) {
            Integer preId = sPreconnectedSessions.remove(ohTokenAddr);
            if (preId != null && preId > 0) {
                IBinder actToken = adapter.core.OhTokenRegistry.findByOhToken(ohTokenAddr);
                if (actToken != null && adapter.core.OhTokenRegistry.getMainSessionId(actToken) == preId) {
                    adapter.core.OhTokenRegistry.setMainSessionId(actToken, -1);
                }
                WindowCallbackBridge.clearRebindForSession(preId);
                try {
                    nativeDestroySession(preId);
                } catch (Throwable ignored) { }
            }
        }
        if (sPendingHeadlessTerminates.isEmpty()) return;
        PendingHeadlessTerminate pending = sPendingHeadlessTerminates.remove(ohTokenAddr);
        if (pending == null) return;
        android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
        if (pending.fallbackTask != null) {
            main.removeCallbacks(pending.fallbackTask);
        }
        if (isInitial) {
            AdapterLog.i(TAG, "flushPendingHeadlessTerminate: token 0x"
                    + Long.toHexString(ohTokenAddr) + " already INITIAL; cleared");
            return;
        }
        main.post(() -> {
            int pid = persistentIdForOhToken(ohTokenAddr);
            if (pid > 0 && executeUnconnectedTerminate(ohTokenAddr, pid, pending.bundleName,
                    pending.abilityName, pending.resultCode, pending.resultData) == 0) {
                return;
            }
            AdapterLog.w(TAG, "flushPendingHeadlessTerminate: connect/terminate failed ohToken=0x"
                    + Long.toHexString(ohTokenAddr) + " pid=" + pid
                    + " -> AMS TerminateAbility fallback");
            adapter.activity.ActivityClientControllerAdapter.terminateForTaskWithResult(
                    ohTokenAddr, pending.resultCode, pending.resultData);
        });
    }

    private static int executeUnconnectedTerminate(long ohTokenAddr, int pid, String b, String a,
            int resultCode, android.content.Intent resultData) {
        try {
            int[] info = nativeCreateSession(null, b, a, "entry", "HeadlessFinish",
                    WindowManager.LayoutParams.TYPE_BASE_APPLICATION, 0, 1, 1,
                    android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED,
                    0, ohTokenAddr, -1);
            if (info == null || info.length < 6 || info[0] <= 0) {
                AdapterLog.w(TAG, "terminateUnconnectedSession: connect failed ohToken=0x"
                        + Long.toHexString(ohTokenAddr) + " persistentId=" + pid);
                return Integer.MIN_VALUE;
            }
            int sessionId = info[0];
            MainSessionForegroundResyncLogic.noteSessionClosed(sessionId);
            int rc = resultData != null
                    ? terminateSessionWithResult(sessionId, resultCode, resultData)
                    : nativeTerminateSession(sessionId, resultCode);
            AdapterLog.i(TAG, "terminateUnconnectedSession: connected & terminated persistentId="
                    + sessionId + " code=" + resultCode + " hasData=" + (resultData != null)
                    + " rc=" + rc);
            return rc;
        } catch (Throwable t) {
            AdapterLog.e(TAG, "terminateUnconnectedSession failed for ohToken=0x"
                    + Long.toHexString(ohTokenAddr), t);
            return Integer.MIN_VALUE;
        }
    }

    public static int persistentIdForOhToken(long ohTokenAddr) {
        if (ohTokenAddr == 0L) return -1;
        try {
            return nativeGetPersistentIdForOhToken(ohTokenAddr);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeGetPersistentIdForOhToken unavailable", e);
            return -1;
        }
    }

    /**
     * The task was dropped after its root window had already been removed
     * (session kept for the rest of the stack): disconnect the session now.
     */
    public static void destroyTaskSession(int sessionId) {
        WindowSessionAdapter self = sInstance;
        if (self != null) {
            self.mTaskRootWindows.values().removeIf(v -> v.intValue() == sessionId);
            self.mNotifiedDrawingSessions.remove(sessionId);
        }
        if (sessionId <= 0) return;
        sPendingFocusSessions.remove(sessionId);
        nativeDestroySession(sessionId);
        AdapterLog.i(TAG, "task session destroyed: id=" + sessionId);
    }

    /** WindowCallbackBridge: is this root window's session an in-process task? */
    public boolean isInProcessTaskRootWindow(IBinder rootWindow) {
        Integer s = rootWindow == null ? null : mTaskRootWindows.get(rootWindow);
        return s != null
                && adapter.activity.AdapterTaskManager.getInstance().tokensOfSession(s) != null;
    }

    /**
     * WindowCallbackBridge fan-out targets: live windows of the in-process
     * task whose session this root window connected (visibleOnly: whose
     * Activity the stack marks visible).  null = not an in-process task.
     */
    public IBinder[] taskWindowBindersForRootWindow(IBinder rootWindow, boolean visibleOnly) {
        if (!isInProcessTaskRootWindow(rootWindow)) return null;
        int s = mTaskRootWindows.get(rootWindow);
        adapter.activity.AdapterTaskManager tasks = adapter.activity.AdapterTaskManager.getInstance();
        java.util.ArrayList<IBinder> out = new java.util.ArrayList<>();
        for (WindowSessionRecord r : taskWindowsFor(s)) {
            if (visibleOnly && !tasks.isActivityVisible(r.activityToken)) continue;
            out.add(r.windowBinder);
        }
        return out.toArray(new IBinder[0]);
    }

    /** WindowCallbackBridge focus target: the task top's window, or null. */
    public IBinder taskFocusWindowForRootWindow(IBinder rootWindow) {
        Integer s = rootWindow == null ? null : mTaskRootWindows.get(rootWindow);
        if (s == null) return null;
        IBinder top = adapter.activity.AdapterTaskManager.getInstance().topTokenOfSession(s);
        if (top == null) return null;
        for (WindowSessionRecord r : taskWindowsFor(s)) {
            if (r.activityToken == top) return r.windowBinder;
        }
        return null;
    }

    /** Publish a record under both keys.  The only place a session is indexed. */
    // ====================================================================
    // P2.4: windows added before their Activity's main window
    // ====================================================================

    /** What addToDisplay would have passed to nativeCreateSession. */
    private static final class PendingAdd {
        final IBinder activityToken;
        final String bundleName, abilityName, moduleName, windowName;
        final int windowType, layerStackId, width, height, orientation, flags;
        final long ohTokenAddr;

        PendingAdd(IBinder activityToken, String bundleName, String abilityName, String moduleName,
                String windowName, int windowType, int layerStackId, int width, int height,
                int orientation, int flags, long ohTokenAddr) {
            this.activityToken = activityToken;
            this.bundleName = bundleName;
            this.abilityName = abilityName;
            this.moduleName = moduleName;
            this.windowName = windowName;
            this.windowType = windowType;
            this.layerStackId = layerStackId;
            this.width = width;
            this.height = height;
            this.orientation = orientation;
            this.flags = flags;
            this.ohTokenAddr = ohTokenAddr;
        }
    }

    /** Pending windows by window binder; their records carry a provisional negative id. */
    private final java.util.LinkedHashMap<IBinder, PendingAdd> mPendingAdds = new java.util.LinkedHashMap<>();
    private int mNextProvisionalId = -1000;

    private boolean isPending(IBinder windowBinder) {
        synchronized (mPendingAdds) {
            return mPendingAdds.containsKey(windowBinder);
        }
    }

    /**
     * Add a window whose OH session cannot exist yet.  As WMS does for a
     * window of an Activity that is not client-visible: the window is added
     * (record, InputChannel) but ADD_FLAG_APP_VISIBLE is withheld, so
     * ViewRootImpl keeps it GONE -- no surface, nothing drawn -- until
     * dispatchAppVisibility(true) (attachPendingWindows).
     */
    private int addPendingWindow(IWindow window, WindowManager.LayoutParams attrs, PendingAdd p,
            int requestedVisibleTypes, InputChannel outInputChannel, WindowRelayoutResult outResult) {
        int provisionalId;
        synchronized (mPendingAdds) {
            provisionalId = mNextProvisionalId--;
            mPendingAdds.put(window.asBinder(), p);
        }
        int[] info = new int[] { provisionalId, -1, p.layerStackId, p.width, p.height, 0 };
        indexSession(new WindowSessionRecord(window.asBinder(), info));
        rememberAttrs(provisionalId, attrs);
        WindowSessionRecord rec = mBySession.get(provisionalId);
        if (rec != null) rec.requestedVisibleTypes = requestedVisibleTypes;
        if (outInputChannel != null) {
            InputEventBridge.getInstance()
                    .createInputChannelPair(window.asBinder(), provisionalId, p.windowName,
                            false /* routed once its sub session exists */)
                    .copyTo(outInputChannel);
        }
        if (outResult != null) {
            outResult.frames.compatScale = 1.0f;
            int[] wh = getDefaultDisplaySize();
            outResult.frames.attachedFrame = new Rect(0, 0, wh[0], wh[1]);
        }
        AdapterLog.i(TAG, "addToDisplay: " + p.windowName + " (type " + p.windowType
                + ") before its Activity's main window -> pending (id " + provisionalId
                + "), shown with the Activity");
        return buildAddDisplayFlags(attrs) & ~android.view.WindowManagerGlobal.ADD_FLAG_APP_VISIBLE;
    }

    /**
     * The main window of {@code activityToken} was added: connect each pending
     * window of that Activity as a sub session of it, move its record and
     * InputChannel to the real persistentId, and make it client-visible
     * (IWindow.dispatchAppVisibility(true), as ActivityRecord.commitVisibility
     * does for every window of a token that becomes visible).
     */
    private void attachPendingWindows(IBinder activityToken) {
        java.util.ArrayList<java.util.Map.Entry<IBinder, PendingAdd>> todo = new java.util.ArrayList<>();
        synchronized (mPendingAdds) {
            for (java.util.Map.Entry<IBinder, PendingAdd> e : mPendingAdds.entrySet()) {
                if (e.getValue().activityToken == activityToken) {
                    todo.add(new java.util.AbstractMap.SimpleImmutableEntry<>(e.getKey(), e.getValue()));
                }
            }
            for (java.util.Map.Entry<IBinder, PendingAdd> e : todo) mPendingAdds.remove(e.getKey());
        }
        if (todo.isEmpty()) return;
        WindowSessionRecord mainRec = mainWindowRecordOf(activityToken);
        if (mainRec == null) {
            AdapterLog.e(TAG, "attachPendingWindows: main window of " + activityToken
                    + " not indexed; " + todo.size() + " pending window(s) stay hidden");
            return;
        }
        for (java.util.Map.Entry<IBinder, PendingAdd> e : todo) {
            IBinder wb = e.getKey();
            PendingAdd p = e.getValue();
            WindowSessionRecord old = mByWindow.get(wb);
            if (old == null) continue;   // removed meanwhile
            int[] info = nativeCreateSession(wb, p.bundleName, p.abilityName, p.moduleName,
                    p.windowName, p.windowType, p.layerStackId, p.width, p.height,
                    p.orientation, p.flags, p.ohTokenAddr, mainRec.sessionId);
            if (info == null || info.length < 6 || info[0] < 0) {
                AdapterLog.e(TAG, "attachPendingWindows: " + p.windowName + " sub session failed wsErr="
                        + (info != null && info.length >= 6 ? info[5] : -1) + "; it stays hidden");
                continue;
            }
            WindowSessionRecord rec = new WindowSessionRecord(wb, info);
            rec.lastAttrs = old.lastAttrs;
            rec.requestedVisibleTypes = old.requestedVisibleTypes;
            rec.lastReqW = old.lastReqW;
            rec.lastReqH = old.lastReqH;
            rec.parentSessionId = mainRec.sessionId;
            mBySession.remove(old.sessionId, old);
            indexSession(rec);
            InputEventBridge.getInstance().rekeyInputChannel(wb, info[0]);
            applySystemBarRequest(info[0], p.windowType, rec.requestedVisibleTypes, "attach");
            updateInputTruth(info[0], android.view.WindowLayout.UNSPECIFIED_LENGTH,
                    android.view.WindowLayout.UNSPECIFIED_LENGTH);
            AdapterLog.i(TAG, "attachPendingWindows: " + p.windowName + " -> sub session "
                    + info[0] + " under main " + mainRec.sessionId);
            try {
                // AOSP 17 seqId: 0 under the legacy seq semantics (R-023).
                IWindow.Stub.asInterface(wb).dispatchAppVisibility(true, 0);
            } catch (RemoteException ex) {
                AdapterLog.e(TAG, "attachPendingWindows: dispatchAppVisibility failed for "
                        + p.windowName + ": " + ex);
            }
        }
    }

    // ====================================================================
    // P2.5: window-type permission (AOSP PhoneWindowManager.checkAddPermission)
    // ====================================================================

    /**
     * AOSP PhoneWindowManager.checkAddPermission for this app process (the
     * caller is always the app itself; isRoundedCornerOverlay is a SystemUI
     * flag, never held by an app).  Returns ADD_OKAY, ADD_INVALID_TYPE or
     * ADD_PERMISSION_DENIED.
     *
     * One OH-side rule follows the AOSP decision: a system-alert window that
     * AOSP would allow (SYSTEM_ALERT_WINDOW granted by the user) still cannot
     * exist here -- OH's WINDOW_TYPE_FLOAT needs the system_basic permission
     * ohos.permission.SYSTEM_FLOAT_WINDOW, which a normal app does not hold
     * (registered difference, P2.5).  It is answered ADD_PERMISSION_DENIED,
     * the code an app must already handle for this window type.
     */
    private int checkAddPermission(WindowManager.LayoutParams attrs) {
        final int type = attrs.type;
        if (!((type >= WindowManager.LayoutParams.FIRST_APPLICATION_WINDOW
                        && type <= WindowManager.LayoutParams.LAST_APPLICATION_WINDOW)
                || (type >= WindowManager.LayoutParams.FIRST_SUB_WINDOW
                        && type <= WindowManager.LayoutParams.LAST_SUB_WINDOW)
                || (type >= WindowManager.LayoutParams.FIRST_SYSTEM_WINDOW
                        && type <= WindowManager.LayoutParams.LAST_SYSTEM_WINDOW))) {
            return android.view.WindowManagerGlobal.ADD_INVALID_TYPE;
        }
        if (type < WindowManager.LayoutParams.FIRST_SYSTEM_WINDOW
                || type > WindowManager.LayoutParams.LAST_SYSTEM_WINDOW) {
            return android.view.WindowManagerGlobal.ADD_OKAY;
        }
        android.app.Application app = android.app.ActivityThread.currentApplication();
        if (!WindowManager.LayoutParams.isSystemAlertWindowType(type)) {
            switch (type) {
                case WindowManager.LayoutParams.TYPE_TOAST:
                case WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY:
                case WindowManager.LayoutParams.TYPE_INPUT_METHOD:
                case WindowManager.LayoutParams.TYPE_WALLPAPER:
                case WindowManager.LayoutParams.TYPE_PRESENTATION:
                case WindowManager.LayoutParams.TYPE_PRIVATE_PRESENTATION:
                case WindowManager.LayoutParams.TYPE_VOICE_INTERACTION:
                case WindowManager.LayoutParams.TYPE_QS_DIALOG:
                case WindowManager.LayoutParams.TYPE_NAVIGATION_BAR_PANEL:
                case WindowManager.LayoutParams.TYPE_STATUS_BAR:
                case WindowManager.LayoutParams.TYPE_NOTIFICATION_SHADE:
                case WindowManager.LayoutParams.TYPE_NAVIGATION_BAR:
                case WindowManager.LayoutParams.TYPE_STATUS_BAR_ADDITIONAL:
                case WindowManager.LayoutParams.TYPE_STATUS_BAR_SUB_PANEL:
                case WindowManager.LayoutParams.TYPE_VOICE_INTERACTION_STARTING:
                    // "The window manager will check these" (token checks, later).
                    return android.view.WindowManagerGlobal.ADD_OKAY;
            }
            return hasPermission(app, android.Manifest.permission.INTERNAL_SYSTEM_WINDOW)
                    ? android.view.WindowManagerGlobal.ADD_OKAY
                    : permissionDenied(type, "INTERNAL_SYSTEM_WINDOW not held");
        }
        // System-alert window types.
        android.content.pm.ApplicationInfo appInfo = app != null ? app.getApplicationInfo() : null;
        if (appInfo == null || (type != WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                && appInfo.targetSdkVersion >= android.os.Build.VERSION_CODES.O)) {
            return hasPermission(app, android.Manifest.permission.INTERNAL_SYSTEM_WINDOW)
                    ? android.view.WindowManagerGlobal.ADD_OKAY
                    : permissionDenied(type, "alert type other than APPLICATION_OVERLAY at targetSdk >= O");
        }
        boolean allowed;
        if (hasPermission(app, android.Manifest.permission.SYSTEM_APPLICATION_OVERLAY)) {
            allowed = true;
        } else {
            android.app.AppOpsManager aom = app.getSystemService(android.app.AppOpsManager.class);
            int mode = aom == null ? android.app.AppOpsManager.MODE_DEFAULT
                    : aom.noteOpNoThrow(android.app.AppOpsManager.OP_SYSTEM_ALERT_WINDOW,
                            android.os.Process.myUid(), app.getPackageName(), null, "check-add");
            switch (mode) {
                case android.app.AppOpsManager.MODE_ALLOWED:
                case android.app.AppOpsManager.MODE_IGNORED:
                    allowed = true;
                    break;
                case android.app.AppOpsManager.MODE_ERRORED:
                    allowed = appInfo.targetSdkVersion < android.os.Build.VERSION_CODES.M;
                    break;
                default:
                    allowed = hasPermission(app, android.Manifest.permission.SYSTEM_ALERT_WINDOW);
                    break;
            }
        }
        if (!allowed) {
            return permissionDenied(type, "SYSTEM_ALERT_WINDOW not allowed");
        }
        AdapterLog.w(TAG, "[NO-EQUIV] addToDisplay: system-alert window type " + type
                + " allowed by the Android policy, but OH WINDOW_TYPE_FLOAT needs"
                + " ohos.permission.SYSTEM_FLOAT_WINDOW (system_basic) -> ADD_PERMISSION_DENIED");
        return android.view.WindowManagerGlobal.ADD_PERMISSION_DENIED;
    }

    private static boolean hasPermission(android.content.Context ctx, String permission) {
        return ctx != null && ctx.checkSelfPermission(permission)
                == android.content.pm.PackageManager.PERMISSION_GRANTED;
    }

    private static int permissionDenied(int type, String why) {
        AdapterLog.w(TAG, "addToDisplay: window type " + type + " -> ADD_PERMISSION_DENIED (" + why + ")");
        return android.view.WindowManagerGlobal.ADD_PERMISSION_DENIED;
    }

    private void indexSession(WindowSessionRecord rec) {
        mByWindow.put(rec.windowBinder, rec);
        mBySession.put(rec.sessionId, rec);
    }

    // ====================================================================
    // Category 2: Window Layout
    // ====================================================================

    /**
     * [BRIDGED] relayout -> OH ISession.UpdateSessionRect + UpdateSizeChangeReason
     */
    /** Bar-related LayoutParams fields, for the Adapter_Probe timeline. */
    private static String describeBarAttrs(WindowManager.LayoutParams a) {
        if (a == null) return "attrs=null";
        return "type=" + a.type + " title=" + a.getTitle()
                + " flags=0x" + Integer.toHexString(a.flags)
                + " FULLSCREEN=" + ((a.flags & WindowManager.LayoutParams.FLAG_FULLSCREEN) != 0)
                + " sysUiVis=0x" + Integer.toHexString(a.systemUiVisibility)
                + " subtreeSysUiVis=0x" + Integer.toHexString(a.subtreeSystemUiVisibility)
                + " appearance=0x" + Integer.toHexString(a.insetsFlags.appearance)
                + " behavior=" + a.insetsFlags.behavior
                + " fit=0x" + Integer.toHexString(a.getFitInsetsTypes())
                + " fitIgnoringVis=" + a.isFitInsetsIgnoringVisibility()
                + " privateFlags=0x" + Integer.toHexString(a.privateFlags);
    }

    private void rememberAttrs(int sessionId, WindowManager.LayoutParams attrs) {
        if (attrs == null) return;
        WindowSessionRecord rec = mBySession.get(sessionId);
        if (rec == null) return;
        if (AdapterLog.probeOn()) {
            WindowManager.LayoutParams prev = rec.lastAttrs;
            boolean changed = prev == null
                    || prev.flags != attrs.flags
                    || prev.systemUiVisibility != attrs.systemUiVisibility
                    || prev.subtreeSystemUiVisibility != attrs.subtreeSystemUiVisibility
                    || prev.getFitInsetsTypes() != attrs.getFitInsetsTypes()
                    || prev.insetsFlags.appearance != attrs.insetsFlags.appearance
                    || prev.insetsFlags.behavior != attrs.insetsFlags.behavior;
            if (changed) {
                adapter.activity.AppSchedulerBridge.probeLog(TAG + " [OH_WSA-bars-probe] relayout session="
                        + sessionId + " " + describeBarAttrs(attrs)
                        + (prev == null ? "" : " prevFlags=0x" + Integer.toHexString(prev.flags)
                            + " prevSysUiVis=0x" + Integer.toHexString(prev.systemUiVisibility)));
            }
        }
        WindowManager.LayoutParams copy = new WindowManager.LayoutParams();
        copy.copyFrom(attrs);
        rec.lastAttrs = copy;
    }

    /** Per-session extra frame outputs of the last computeWindowFrame(). */
    /** Sessions whose OH window has already been switched to FLOATING. */
    /** Last rect pushed to OH per session (avoid redundant UpdateProperty). */

    private boolean isSubWindowSession(int sessionId) {
        WindowSessionRecord rec = mBySession.get(sessionId);
        WindowManager.LayoutParams a = rec == null ? null : rec.lastAttrs;
        if (a == null) return false;
        return (a.type >= WindowManager.LayoutParams.FIRST_SUB_WINDOW
                && a.type <= WindowManager.LayoutParams.LAST_SUB_WINDOW)
                || a.type == WindowManager.LayoutParams.TYPE_APPLICATION
                || a.type == WindowManager.LayoutParams.TYPE_APPLICATION_ATTACHED_DIALOG;
    }

    /** Parent window frame for a sub-window (AOSP: WindowState.java:3656-3659). */
    private Rect attachedFrameFor(int sessionId) {
        WindowSessionRecord rec = mBySession.get(sessionId);
        WindowManager.LayoutParams a = rec == null ? null : rec.lastAttrs;
        if (a == null || a.token == null) return null;
        WindowSessionRecord parent = mByWindow.get(a.token);
        if (parent == null) return null;
        Rect pf = parent.shadowFrame;
        return pf != null ? new Rect(pf) : null;
    }

    /**
     * The adapter's WMS layout step: AOSP's own WindowLayout.computeFrames with
     * the inputs DisplayPolicy.layoutWindowLw gives it, each taken from the App
     * or from OH -- nothing is filled in by the adapter:
     *   attrs                 App (this relayout's attrs, else the last remembered
     *                         ones), rotated view via attrs.forRotation(OH rotation)
     *   InsetsState           OH avoid areas (buildBarInsetsState, the same state
     *                         handed to the App) + OH display cutout
     *                         (DisplayManagerAdapter.nativeCutouts) with the
     *                         cutout insets sources DisplayFrames.update adds
     *   displayCutoutSafe     InsetsState.getDisplayCutoutSafe (as ViewRootImpl)
     *   windowBounds / mode   the WindowConfiguration handed to the App
     *                         (DisplayConfigurationBuilder, same as the launch
     *                         and merged configurations)
     *   requestedWidth/Height App (ViewRootImpl's measured size; <=0 means
     *                         UNSPECIFIED_LENGTH, first layout)
     *   requestedVisibleTypes App (addToDisplay param / updateRequestedVisibleTypes)
     *   compatScale           App (its Resources' CompatibilityInfo.applicationScale,
     *                         the source of WindowState.mGlobalScale)
     *   attachedFrame         App's attrs.token -> parent window's frame (sub-windows)
     * The result is the single geometry source for outFrames, IWindow.resized,
     * the OH window rect (UpdateProperty RECT), the RS node bounds (C-5) and the
     * input hot area.  Returns null when it cannot be computed.
     */
    private android.window.ClientWindowFrames computeWindowFrames(int sessionId,
            WindowManager.LayoutParams attrsIn, int requestedWidth, int requestedHeight,
            String caller) {
        try {
            WindowSessionRecord rec = mBySession.get(sessionId);
            WindowManager.LayoutParams a = attrsIn != null ? attrsIn
                    : (rec == null ? null : rec.lastAttrs);
            if (a == null || rec == null) return null;
            int rotation = currentDisplayRotation();
            a = a.forRotation(rotation);
            int[] d = getDefaultDisplaySize();
            Rect unrestricted = new Rect(0, 0, d[0], d[1]);

            // InsetsState: OH avoid areas + OH cutout (DisplayFrames.update mirror).
            InsetsState is = buildBarInsetsState(sessionId, caller);
            is.setDisplayFrame(unrestricted);
            DisplayCutout cutout = DisplayManagerAdapter.ohDisplayCutout(d[0], d[1]);
            is.setDisplayCutout(cutout);
            Rect cutoutSafe = new Rect();
            is.getDisplayCutoutSafe(cutoutSafe);
            if (cutoutSafe.left > unrestricted.left) {
                is.getOrCreateSource(InsetsSource.createId(null, 0,
                        android.view.WindowInsets.Type.displayCutout()),
                        android.view.WindowInsets.Type.displayCutout()).setFrame(
                        unrestricted.left, unrestricted.top, cutoutSafe.left, unrestricted.bottom);
            }
            if (cutoutSafe.top > unrestricted.top) {
                is.getOrCreateSource(InsetsSource.createId(null, 1,
                        android.view.WindowInsets.Type.displayCutout()),
                        android.view.WindowInsets.Type.displayCutout()).setFrame(
                        unrestricted.left, unrestricted.top, unrestricted.right, cutoutSafe.top);
            }
            if (cutoutSafe.right < unrestricted.right) {
                is.getOrCreateSource(InsetsSource.createId(null, 2,
                        android.view.WindowInsets.Type.displayCutout()),
                        android.view.WindowInsets.Type.displayCutout()).setFrame(
                        cutoutSafe.right, unrestricted.top, unrestricted.right, unrestricted.bottom);
            }
            if (cutoutSafe.bottom < unrestricted.bottom) {
                is.getOrCreateSource(InsetsSource.createId(null, 3,
                        android.view.WindowInsets.Type.displayCutout()),
                        android.view.WindowInsets.Type.displayCutout()).setFrame(
                        unrestricted.left, cutoutSafe.bottom, unrestricted.right, unrestricted.bottom);
            }

            // Task / display bounds and windowing mode: the configuration the App gets.
            Configuration winCfg = new Configuration(
                    android.content.res.Resources.getSystem().getConfiguration());
            DisplayConfigurationBuilder.apply(winCfg, d[0], d[1], winCfg.densityDpi, rotation);
            Rect windowBounds = new Rect(winCfg.windowConfiguration.getBounds());
            if (windowBounds.isEmpty()) windowBounds.set(unrestricted);
            int windowingMode = winCfg.windowConfiguration.getWindowingMode();

            // Compat scale: the App's own CompatibilityInfo (WindowState.mGlobalScale source).
            float compatScale = 1f;
            try {
                android.app.Application app = android.app.ActivityThread.currentApplication();
                if (app != null) {
                    compatScale = app.getResources().getCompatibilityInfo().applicationScale;
                }
            } catch (Throwable ignored) { }

            int rw = requestedWidth > 0 ? requestedWidth : android.view.WindowLayout.UNSPECIFIED_LENGTH;
            int rh = requestedHeight > 0 ? requestedHeight : android.view.WindowLayout.UNSPECIFIED_LENGTH;
            android.window.ClientWindowFrames f = new android.window.ClientWindowFrames();
            Rect att = attachedFrameFor(sessionId);
            if (att != null) f.attachedFrame = att;
            mShadowLayout.computeFrames(a, is, cutoutSafe, windowBounds, windowingMode,
                    rw, rh, rec.requestedVisibleTypes, compatScale, f);
            rec.shadowFrame = new Rect(f.frame);
            rec.parentFrame = new Rect(f.parentFrame);
            rec.displayFrame = new Rect(f.displayFrame);
            rec.frameX = f.frame.left;
            rec.frameY = f.frame.top;
            AdapterLog.d(TAG, "[OH_WSA-frame] " + caller + " session=" + sessionId + " type=" + a.type
                    + " flags=0x" + Integer.toHexString(a.flags)
                    + " req=" + requestedWidth + "x" + requestedHeight
                    + " attrs(w=" + a.width + ",h=" + a.height + ",x=" + a.x + ",y=" + a.y
                    + ",g=0x" + Integer.toHexString(a.gravity) + ",fit=0x"
                    + Integer.toHexString(a.getFitInsetsTypes()) + ")"
                    + " mode=" + windowingMode + " bounds=" + windowBounds.toShortString()
                    + " vis=0x" + Integer.toHexString(rec.requestedVisibleTypes)
                    + " scale=" + compatScale
                    + " -> frame=" + f.frame.toShortString()
                    + " display=" + f.displayFrame.toShortString()
                    + " parent=" + f.parentFrame.toShortString()
                    + (att != null ? " attached=" + att.toShortString() : ""));
            return f;
        } catch (Throwable t) {
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA-frame] " + caller + " session=" + sessionId + " compute failed: " + t);
            return null;
        }
    }

    /** Frame only (input truth layer); same computation as computeWindowFrames. */
    private Rect computeWindowFrame(int sessionId, int requestedWidth, int requestedHeight) {
        android.window.ClientWindowFrames f =
                computeWindowFrames(sessionId, null, requestedWidth, requestedHeight, "inputtruth");
        return f == null ? null : new Rect(f.frame);
    }

    /** Copy every field of a computed frames object into an out-parameter. */
    private static void copyFrames(android.window.ClientWindowFrames src,
            android.window.ClientWindowFrames dst) {
        dst.frame.set(src.frame);
        dst.displayFrame.set(src.displayFrame);
        dst.parentFrame.set(src.parentFrame);
        dst.attachedFrame = src.attachedFrame == null ? null : new Rect(src.attachedFrame);
        dst.isParentFrameClippedByDisplayCutout = src.isParentFrameClippedByDisplayCutout;
        dst.compatScale = src.compatScale;
    }

    // ------------------------------------------------------------------
    // Input truth layer (Input_Adapter_design_v2 ch8.7): make the OH-side
    // hittable area of every window equal Android WMS's touchableRegion, so
    // MMI (correct algorithm) stops running on wrong inputs.  Rules, in
    // order (LayoutParams.isModal / WindowState.getSurfaceTouchableRegion):
    //   1. modal (neither NOT_FOCUSABLE nor NOT_TOUCH_MODAL) -> whole-window
    //      hit area + touchable(true) == the OH defaults; nothing is sent
    //      until a previous non-modal expression must be reset (privacy
    //      dialogs stay exactly on the pre-layer path).
    //   2. non-modal -> hot area = the true frame from computeWindowFrame
    //      (WMS derives the region from the same inputs server-side; the
    //      frame DELIVERED to the app does not participate).
    //   3. empty frame (0-width/0-height, e.g. a keyboard-height-probe
    //      popup) or FLAG_NOT_TOUCHABLE -> SetTouchable(false) -> MMI skips
    //      the window and the tap reaches the window below it.
    // Failure line: on a native error the last expression is kept (never
    // half-applied); rolling the whole layer back = touchable(true) + no
    // hot areas, which is exactly the pre-layer state.

    /** Last expressed state per session ("touchable:[l, t, w, h]"); dedups IPC. */

    private static native int nativeUpdateInputTruth(int sessionId,
            boolean touchable, int[] hotRects);

    private void updateInputTruth(int sessionId, int requestedWidth, int requestedHeight) {
        try {
            WindowSessionRecord rec = mBySession.get(sessionId);
            WindowManager.LayoutParams a = rec == null ? null : rec.lastAttrs;
            if (a == null) return;
            // The session's hit-testing truth belongs to the task top (design 5.4).
            if (isTaskWindowNotTop(rec)) return;
            boolean modal = (a.flags
                    & (WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                       | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL)) == 0;
            boolean touchable = true;
            int[] rects = new int[0];   // empty == whole-window hit area
            if (!modal) {
                Rect frame = computeWindowFrame(sessionId, requestedWidth, requestedHeight);
                if (frame == null) return;  // cannot compute -> keep last expression
                boolean notTouchable = (a.flags
                        & WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE) != 0;
                // OH hot areas are window-relative; the OH window rect IS the
                // frame (updateSessionRect / C-5 carry frame.left/top), so
                // translate by the window origin and clip to the window.
                int l = 0, t = 0;
                int r = frame.width(), b = frame.height();
                if (notTouchable || r <= l || b <= t) {
                    touchable = false;             // rule 3: empty region
                } else {
                    rects = new int[] { l, t, r - l, b - t };  // rule 2
                }
            }
            String key = touchable + ":" + java.util.Arrays.toString(rects);
            String prev = rec.inputTruthExpressed;
            if (key.equals(prev)) return;
            if (modal && prev == null) {
                // Rule 1 short-circuit: the OH defaults already express this;
                // seed the cache without IPC.
                rec.inputTruthExpressed = key;
                return;
            }
            int rc = nativeUpdateInputTruth(sessionId, touchable, rects);
            AdapterLog.d(TAG, "[OH_WSA-inputtruth] session=" + sessionId
                    + " modal=" + modal + " -> " + key + " rc=" + rc);
            if (rc == 0) {
                rec.inputTruthExpressed = key;
            }
        } catch (Throwable t) {
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA-inputtruth] session=" + sessionId + " failed: " + t);
        }
    }

    // Adapter_Probe: sessions whose post-first-traversal insets probe is posted.
    private final java.util.Set<Integer> mInsetsProbePosted =
            java.util.Collections.synchronizedSet(new java.util.HashSet<Integer>());

    /**
     * Adapter_Probe (default off): right after the app's first traversal, read
     * back what ViewRootImpl / InsetsController / DecorView actually hold, so a
     * non-applied first-traversal insets delivery can be located layer by
     * layer (state received, frame used for the intersection, computed window
     * insets, DecorView padding).  Reflection only; nothing is modified.
     */
    private void scheduleInsetsProbe(final IWindow window, final int sessionId) {
        if (!AdapterLog.probeOn()) return;
        if (!mInsetsProbePosted.add(sessionId)) return;
        new android.os.Handler(android.os.Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                probeViewRootInsets(window, sessionId, "after-first-traversal");
            }
        });
    }

    private static Object reflectField(Object o, String name) {
        if (o == null) return null;
        for (Class<?> c = o.getClass(); c != null; c = c.getSuperclass()) {
            try {
                java.lang.reflect.Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                return f.get(o);
            } catch (NoSuchFieldException e) {
                // keep walking up the hierarchy
            } catch (Throwable t) {
                return null;
            }
        }
        return null;
    }

    private static void probeViewRootInsets(IWindow window, int sessionId, String when) {
        try {
            android.view.WindowManagerGlobal wmg = android.view.WindowManagerGlobal.getInstance();
            Object rootsObj = reflectField(wmg, "mRoots");
            if (!(rootsObj instanceof java.util.List)) {
                adapter.activity.AppSchedulerBridge.probeLog(TAG + " [OH_WSA-insets-probe] " + when + " session=" + sessionId
                        + " mRoots unavailable");
                return;
            }
            IBinder target = window.asBinder();
            Object[] roots = ((java.util.List<?>) rootsObj).toArray();
            for (Object vri : roots) {
                Object w = reflectField(vri, "mWindow");
                if (!(w instanceof IWindow) || ((IWindow) w).asBinder() != target) continue;
                Object ic = reflectField(vri, "mInsetsController");
                Object icFrame = reflectField(ic, "mFrame");
                Object icState = reflectField(ic, "mState");
                Object lastInsets = reflectField(vri, "mLastWindowInsets");
                Object winFrame = reflectField(vri, "mWinFrame");
                Object contentInsets = reflectField(reflectField(vri, "mAttachInfo"), "mContentInsets");
                Object decorObj = reflectField(vri, "mView");
                Object ctxObj = reflectField(vri, "mContext");
                String bounds = "?";
                if (ctxObj instanceof android.content.Context) {
                    bounds = String.valueOf(((android.content.Context) ctxObj).getResources()
                            .getConfiguration().windowConfiguration.getBounds());
                }
                StringBuilder st = new StringBuilder();
                if (icState instanceof InsetsState) {
                    InsetsState is = (InsetsState) icState;
                    for (int i = 0; i < is.sourceSize(); i++) {
                        InsetsSource src = is.sourceAt(i);
                        st.append(android.view.WindowInsets.Type.toString(src.getType()))
                          .append(src.getFrame()).append(src.isVisible() ? "v " : "h ");
                    }
                }
                String swi = lastInsets instanceof android.view.WindowInsets
                        ? String.valueOf(((android.view.WindowInsets) lastInsets).getSystemWindowInsets())
                        : "null";
                String decor = "-";
                String child0 = "-";
                if (decorObj instanceof android.view.View) {
                    android.view.View v = (android.view.View) decorObj;
                    decor = v.getPaddingLeft() + "," + v.getPaddingTop() + "," + v.getPaddingRight()
                            + "," + v.getPaddingBottom() + " fits=" + v.getFitsSystemWindows();
                    if (v instanceof android.view.ViewGroup
                            && ((android.view.ViewGroup) v).getChildCount() > 0) {
                        android.view.View c = ((android.view.ViewGroup) v).getChildAt(0);
                        android.view.ViewGroup.LayoutParams lp = c.getLayoutParams();
                        child0 = c.getClass().getSimpleName() + " pad=" + c.getPaddingTop()
                                + "/" + c.getPaddingBottom();
                        if (lp instanceof android.view.ViewGroup.MarginLayoutParams) {
                            android.view.ViewGroup.MarginLayoutParams m =
                                    (android.view.ViewGroup.MarginLayoutParams) lp;
                            child0 += " margin=" + m.topMargin + "/" + m.bottomMargin;
                        }
                    }
                }
                adapter.activity.AppSchedulerBridge.probeLog(TAG + " [OH_WSA-insets-probe] " + when + " session=" + sessionId
                        + " winFrame=" + winFrame + " icFrame=" + icFrame + " cfgBounds=" + bounds
                        + " state={" + st + "} lastSystemWindowInsets=" + swi
                        + " contentInsets=" + contentInsets + " decorPad=[" + decor
                        + "] child0=[" + child0 + "]");
                return;
            }
            adapter.activity.AppSchedulerBridge.probeLog(TAG + " [OH_WSA-insets-probe] " + when + " session=" + sessionId
                    + " no ViewRootImpl for this window (roots=" + roots.length + ")");
        } catch (Throwable t) {
            adapter.activity.AppSchedulerBridge.probeLog(TAG + " [OH_WSA-insets-probe] " + when + " session=" + sessionId
                    + " failed: " + t);
        }
    }

    /**
     * Post the empty->bars insets transition to run right after the current
     * traversal, delivered through IWindow.insetsControlChanged (steady-state
     * looper context, ViewRootImpl:5897 MSG_INSETS_CONTROL_CHANGED).  Retries
     * briefly while OH still answers an empty avoid area (early-add race).
     */
    private void scheduleInsetsPush(final IWindow window, final int sessionId) {
        final WindowSessionRecord rec = mBySession.get(sessionId);
        if (rec == null || !rec.markInsetsPushScheduled()) return;
        final android.os.Handler h =
                new android.os.Handler(android.os.Looper.getMainLooper());
        h.post(new Runnable() {
            private int mRetries = 10;
            @Override public void run() {
                InsetsState st = buildBarInsetsState(sessionId, "async-push");
                if (st.sourceSize() == 0 && mRetries-- > 0) {
                    h.postDelayed(this, 100);
                    return;
                }
                try {
                    window.insetsControlChanged(st, new InsetsSourceControl.Array());
                    rec.insetsPushDone = true;
                    AdapterLog.d(TAG, "[OH_WSA-async-push] delivered session=" + sessionId
                            + " sources=" + st.sourceSize());
                } catch (Throwable t) {
                    // Stop holding back; later relayouts deliver the bars.
                    rec.insetsPushDone = true;
                    AdapterLog.d(TAG, "[OH_WSA-async-push] failed session=" + sessionId
                            + ": " + t);
                }
            }
        });
    }

    /**
     * Build the InsetsState handed to the app (addToDisplay step4 and the
     * relayout out-param) from OH WMS GetAvoidAreaByType(TYPE_SYSTEM).
     * AOSP contract: real insets are already present in the addToDisplay
     * out-param; handing an empty state there left the app's only chance of
     * learning the bars to a one-shot mid-first-traversal state change, which
     * demonstrably fails to apply (gallery cold-start covered search bar,
     * A/B-verified 2026-09-01).  OH answers an empty avoid area for a hidden
     * window; delivering that would erase the app's correct state, so the last
     * non-empty rects are re-delivered instead (record.lastGoodBars).
     */
    // Package-visible: WindowManagerAdapter.getWindowInsets reports the same bars.
    InsetsState buildBarInsetsState(int sessionId, String caller) {
        InsetsState is = new InsetsState();
        try {
            int[] bars = nativeGetSystemBarInsets(sessionId);
            boolean any = bars != null && bars.length == 8
                    && ((bars[2] > bars[0] && bars[3] > bars[1])
                        || (bars[6] > bars[4] && bars[7] > bars[5]));
            WindowSessionRecord rec = mBySession.get(sessionId);
            // Per bar (design 5.12.3): OH answering an empty rect for a VISIBLE
            // window means that bar is hidden -> keep the last known frame and
            // mark the source invisible (AOSP's own representation: frame stays,
            // visible=false, insets read as 0).  For a window that is not
            // visible OH answers empty for every bar (5.10), so the cached rects
            // are re-delivered as visible.
            boolean windowShown = rec != null && rec.lastViewVis == android.view.View.VISIBLE;
            boolean statusNow = bars != null && bars.length == 8 && bars[2] > bars[0] && bars[3] > bars[1];
            boolean navNow = bars != null && bars.length == 8 && bars[6] > bars[4] && bars[7] > bars[5];
            if (any) {
                if (rec != null) {
                    int[] merged = rec.lastGoodBars == null ? bars.clone() : rec.lastGoodBars.clone();
                    if (statusNow) System.arraycopy(bars, 0, merged, 0, 4);
                    if (navNow) System.arraycopy(bars, 4, merged, 4, 4);
                    rec.lastGoodBars = merged;
                }
            } else {
                int[] cached = rec == null ? null : rec.lastGoodBars;
                if (cached != null && !windowShown) {
                    AdapterLog.d(TAG, "[OH_WSA-" + caller + "] OH answered empty avoid"
                            + " area for a hidden window, keeping last-known bars, session=" + sessionId);
                }
            }
            int[] cachedBars = rec == null ? null : rec.lastGoodBars;
            // The request is the source of the state (AOSP: WindowState
            // .setRequestedVisibleTypes -> InsetsStateController
            // .onRequestedVisibleTypesChanged -> InsetsSourceProvider
            // .updateClientVisibility flips the source's visibility for the
            // control target synchronously; SystemUI's bar window follows).  A
            // main window that asked for a bar to be hidden therefore gets
            // visible=false at once, not when OH has finished removing the bar
            // window -- the interim "visible with a new frame" delivery started
            // an InsetsController RESIZE animation whose notifyFinished silently
            // set the requested types back to visible (design 5.12.3).
            boolean mainWin = rec != null && rec.lastAttrs != null && isMainAppWindow(rec.lastAttrs.type);
            boolean statusReq = !mainWin
                    || (rec.requestedVisibleTypes & android.view.WindowInsets.Type.statusBars()) != 0;
            boolean navReq = !mainWin
                    || (rec.requestedVisibleTypes & android.view.WindowInsets.Type.navigationBars()) != 0;
            boolean statusVisible = statusReq && (statusNow || !windowShown);
            boolean navVisible = navReq && (navNow || !windowShown);
            int[] statusRect = statusNow ? bars : cachedBars;
            int[] navRect = navNow ? bars : cachedBars;
            if (statusRect != null && statusRect.length == 8
                    && statusRect[2] > statusRect[0] && statusRect[3] > statusRect[1]) {
                int id = InsetsSource.createId(null, 0,
                        android.view.WindowInsets.Type.statusBars());
                InsetsSource src = new InsetsSource(id,
                        android.view.WindowInsets.Type.statusBars());
                src.setFrame(statusRect[0], statusRect[1], statusRect[2], statusRect[3]);
                src.setVisible(statusVisible);
                is.addSource(src);
            }
            if (navRect != null && navRect.length == 8
                    && navRect[6] > navRect[4] && navRect[7] > navRect[5]) {
                int id = InsetsSource.createId(null, 1,
                        android.view.WindowInsets.Type.navigationBars());
                InsetsSource src = new InsetsSource(id,
                        android.view.WindowInsets.Type.navigationBars());
                src.setFrame(navRect[4], navRect[5], navRect[6], navRect[7]);
                src.setVisible(navVisible);
                is.addSource(src);
            }
            // ime() source (input_method_adapter_design_v2 5.7): present once
            // the keyboard has ever been reported for this window, with the
            // last overlap frame (display coords) and its visibility.  No
            // InsetsSourceControl is handed out (design I7): the state alone is
            // what SOFT_INPUT_ADJUST_RESIZE consumes through
            // InsetsState.calculateInsets.
            if (rec != null && rec.imeKnown) {
                int[] ir = rec.imeRect;
                InsetsSource ime = new InsetsSource(InsetsSource.ID_IME,
                        android.view.WindowInsets.Type.ime());
                if (ir != null && ir.length == 4) {
                    ime.setFrame(ir[0], ir[1], ir[2], ir[3]);
                } else {
                    ime.setFrame(0, 0, 0, 0);
                }
                ime.setVisible(rec.imeVisible);
                is.addSource(ime);
            }
            if (bars != null && bars.length == 8) {
                AdapterLog.d(TAG, "[OH_WSA-" + caller + "] insetsState session=" + sessionId
                        + " status=[" + bars[0] + "," + bars[1] + "," + bars[2] + "," + bars[3]
                        + "]" + (statusVisible ? "v" : "h")
                        + " nav=[" + bars[4] + "," + bars[5] + "," + bars[6] + "," + bars[7] + "]"
                        + (navVisible ? "v" : "h") + " shown=" + windowShown);
            }
        } catch (Throwable t) {
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA-" + caller + "] insetsState build failed: " + t);
        }
        return is;
    }

    @Override
    public int relayout(IWindow window, WindowManager.LayoutParams attrs,
            int requestedWidth, int requestedHeight, int viewVisibility,
            int flags, int seq, int lastSyncSeqId, WindowRelayoutResult outRelayoutResult,
            SurfaceControl outSurfaceControl) throws RemoteException {
        logBridged("relayout", "-> OH ISession.UpdateSessionRect");
        // AOSP 17: frames / merged configuration / insets state / active controls
        // / syncSeqId are fields of one (nullable) WindowRelayoutResult; the
        // surface is still an out-param because use_client_surface is DISABLED
        // for this product (R-023).  Aliases keep the body below unchanged.
        // ViewRootImpl reuses one result object across relayouts, so the fields
        // this adapter does not produce are reset explicitly: no controls
        // granted (non-null, required by handleInsetsControlChanged),
        // syncSeqId 0 = no BLAST sync, activityWindowInfo null = no update.
        ClientWindowFrames outFrames = null;
        MergedConfiguration outMergedConfiguration = null;
        InsetsState insetsState = null;
        if (outRelayoutResult != null) {
            outFrames = outRelayoutResult.frames;
            outMergedConfiguration = outRelayoutResult.mergedConfiguration;
            insetsState = outRelayoutResult.insetsState;
            if (outRelayoutResult.activeControls == null) {
                outRelayoutResult.activeControls = new InsetsSourceControl.Array();
            }
            outRelayoutResult.syncSeqId = 0;
            outRelayoutResult.activityWindowInfo = null;
        }

        WindowSessionRecord rec = mByWindow.get(window.asBinder());
        int[] sessionInfo = rec == null ? null
                : new int[] { rec.sessionId, rec.surfaceNodeId, rec.displayId,
                              rec.width, rec.height, rec.wsErr };
        if (sessionInfo == null) {
            AdapterLog.e(TAG, "relayout: no session found for window");
            return -1;
        }
        if (isPending(window.asBinder())) {
            // P2.4: not client-visible yet (ADD_FLAG_APP_VISIBLE withheld), so
            // ViewRootImpl relayouts GONE; as WMS for such a window: frames and
            // configuration, no surface.
            rememberAttrs(rec.sessionId, attrs);
            rec.lastReqW = requestedWidth;
            rec.lastReqH = requestedHeight;
            int[] wh = getDefaultDisplaySize();
            if (outFrames != null) {
                outFrames.frame.set(0, 0, wh[0], wh[1]);
                outFrames.displayFrame.set(0, 0, wh[0], wh[1]);
                outFrames.parentFrame.set(0, 0, wh[0], wh[1]);
                outFrames.compatScale = 1.0f;
            }
            if (outMergedConfiguration != null) {
                Configuration cfg = new Configuration(
                        android.content.res.Resources.getSystem().getConfiguration());
                DisplayConfigurationBuilder.apply(cfg, wh[0], wh[1], cfg.densityDpi,
                        currentDisplayRotation());
                cfg.seq = adapter.activity.AppSchedulerBridge.nextConfigSeq();
                outMergedConfiguration.setOverrideConfiguration(cfg);
                outMergedConfiguration.setGlobalConfiguration(new Configuration(cfg));
            }
            return 0;
        }

        int sessionId = sessionInfo[0];
        rememberAttrs(sessionId, attrs);
        rec.lastReqW = requestedWidth;
        rec.lastReqH = requestedHeight;
        int width = requestedWidth > 0 ? requestedWidth : sessionInfo[3];
        int height = requestedHeight > 0 ? requestedHeight : sessionInfo[4];
        // WMS layout step (AOSP WindowLayout.computeFrames, inputs from App/OH):
        // the frame decides size AND position for everything below.
        int frameX = rec.frameX, frameY = rec.frameY;
        android.window.ClientWindowFrames computed =
                computeWindowFrames(sessionId, attrs, requestedWidth, requestedHeight, "relayout");
        if (computed != null && !computed.frame.isEmpty()) {
            frameX = computed.frame.left;
            frameY = computed.frame.top;
            width = computed.frame.width();
            height = computed.frame.height();
        }
        // mirror WMS relayoutWindow result flags — RELAYOUT_RES_SURFACE_CHANGED is
        // set only on first surface creation (see the outSurfaceControl block below).
        int relayoutResult = 0;

        // G2.14as r3 — log actual width/height that relayout will use
        AdapterLog.d(TAG, "[OH_WSA-relayout] session=" + sessionId
                + " requestedWH=" + requestedWidth + "x" + requestedHeight
                + " sessionInfo[3,4]=" + sessionInfo[3] + "x" + sessionInfo[4]
                + " -> useWH=" + width + "x" + height
                + " visibility=" + viewVisibility);

        // SB-3 v2 (2026-08-18) probe — surfaceInsets are converted to an OH
        // window shadow: ViewRootImpl clears attrs.surfaceInsets (content draws
        // at the buffer origin) and keeps the original in attrs.ohSurfaceInsets,
        // which the bridge turns into an RS shadow (elevation = si/2).  Expect
        // surfaceInsets == [0,0][0,0] here and ohSurfaceInsets carrying the
        // original dialog insets (~48px).
        // AOSP passes attrs==null on relayouts where the window attributes did
        // not change, so this probe MUST null-guard (an unguarded attrs.type NPEs
        // the app's main thread).
        if (attrs != null) {
            AdapterLog.d(TAG, "[OH_WSA-surfins] session=" + sessionId
                    + " type=" + attrs.type
                    + " surfaceInsets=" + attrs.surfaceInsets
                    + " ohSurfaceInsets=" + attrs.ohSurfaceInsets
                    + " hasManualSurfaceInsets=" + attrs.hasManualSurfaceInsets);
        }

        // 2026-05-19: visibility transition — when AOSP signals INVISIBLE/GONE,
        // hide the WMS window so launcher can claim foreground; when VISIBLE
        // returns, re-show.  Idempotent at C++ layer (wmsShown cache on
        // SessionEntry), so calling every relayout is safe and 0 extra IPC.
        // Without this, helloworld stays z-order top after home-key press.
        // See android.view.View constants: VISIBLE=0, INVISIBLE=4, GONE=8.
        WindowManager.LayoutParams curAttrs = attrs != null ? attrs : rec.lastAttrs;
        final boolean isToastWindow = curAttrs != null
                && curAttrs.type == WindowManager.LayoutParams.TYPE_TOAST;
        // OH window rect = the computed frame.  A sub session (P2.2) gets it as
        // its request rect (UpdateSessionRect MOVE / RESIZE) before Show, as OH's
        // client does; for a main window the native side ignores it.
        nativeUpdateSessionRect(sessionId, frameX, frameY, width, height);
        if (rec.parentSessionId > 0 || (curAttrs != null && isAppSubSessionType(curAttrs.type))) {
            // P2.2: a Dialog / sub window shows and hides with its own view
            // visibility; it never covers or defers an Activity window.
            int rcVis = viewVisibility == android.view.View.VISIBLE
                    ? nativeShowWindow(sessionId) : nativeHideWindow(sessionId);
            if (rcVis != 0) {
                AdapterLog.w(TAG, "[OH_WSA-relayout] sub session=" + sessionId + " vis=" + viewVisibility
                        + " rc=" + rcVis);
            }
        } else if (isToastWindow) {
            // A toast is not part of any activity's window stack: it must not be
            // taken as the foreground activity's window, and showing or hiding it
            // must not flush the covered-window deferred hides below.
            if (viewVisibility == android.view.View.VISIBLE) {
                int rcShow = nativeShowWindow(sessionId);
                if (rcShow != 0) {
                    AdapterLog.d(TAG, "[OH_WSA-relayout] toast nativeShowWindow session="
                            + sessionId + " rc=" + rcShow);
                }
                armToastHideTimeout(rec, sessionId, curAttrs);
            } else {
                disarmToastHideTimeout(rec);
                int rcHide = nativeHideWindow(sessionId);
                if (rcHide != 0) {
                    AdapterLog.d(TAG, "[OH_WSA-relayout] toast nativeHideWindow session="
                            + sessionId + " rc=" + rcHide);
                }
            }
        } else if (isInProcessTaskWindow(rec)) {
            // Android task window (design 5.4): visibility comes from the task
            // stack, not from the covered / deferred-hide heuristic below.
            handleTaskWindowVisibility(rec, viewVisibility);
        } else if (viewVisibility == android.view.View.VISIBLE) {
            // A window only relayouts VISIBLE while its owning activity is
            // foreground (RESUMED), so the current foreground activity IS this
            // session's owner.  attrs.token is null in this path, so record the
            // mapping here for the covered-vs-minimized decision in the hide
            // branch below.
            android.os.IBinder owner = adapter.activity.LifecycleAdapter.getForegroundToken();
            if (owner != null) {
                rec.sessionOwner = owner;
            }
            // We are showing this window, so cancel any pending deferred hide of it.
            // r6c (RC-47/RC-52/RC-54/RC-72): if OH SceneBoard moved this main session
            // to STATE_BACKGROUND while a hide was deferred or coalesced, C++
            // OhSceneSessionClient still holds rec->visible=true and would silently
            // no-op nativeShowWindow without sending ISession::Foreground(). Resync
            // C++ rec->visible -> false via nativeHideWindow first so Foreground fires.
            boolean wasDeferredHide = rec.deferredHide;
            rec.deferredHide = false;
            if (shouldResyncForegroundBeforeShow(rec.sessionOwner, sessionId, wasDeferredHide)) {
                int rcResync = nativeHideWindow(sessionId);
                AdapterLog.i(TAG, "[OH_WSA-relayout] session=" + sessionId
                        + " resynced C++ visible cache before Foreground (wasDeferredHide="
                        + wasDeferredHide + " hideRc=" + rcResync + ")");
                if (rcResync == 0) {
                    MainSessionForegroundResyncLogic.noteClientHidden(sessionId);
                }
            }
            int rcShow = nativeShowWindow(sessionId);
            if (rcShow != 0) {
                AdapterLog.d(TAG, "[OH_WSA-relayout] nativeShowWindow session=" + sessionId
                        + " rc=" + rcShow);
            } else {
                MainSessionForegroundResyncLogic.noteClientShown(sessionId);
                replayPendingFocusAfterShow(sessionId);
            }
            // 2026-06-02 deterministic show-before-hide: the covering window is now
            // up, so flush any windows whose removal was deferred when they were
            // covered (see the GONE branch below).  Removing them now leaves no
            // launcher gap (the coverer already composites on top), AND — crucially
            // — it does NOT leave a covered window lingering in WMS.  The old "keep
            // forever" let a covered window (e.g. Main behind Second) survive into
            // home/back-to-desktop: WMS, after the top was removed, re-focused that
            // lingering window (UpdateActiveStatus isActive=1) and the desktop never
            // showed.  Event-driven (triggered by this show), so no timer/race.
            flushDeferredHides();
        } else {
            // 2026-06-02 back-stack fix (issue 1, flicker) — deferred hide.
            // If this window is being COVERED by a newer foreground sibling (e.g.
            // Main covered by Second in the same mission), do NOT RemoveWindow yet:
            // RemoveWindow before the covering window is added leaves a ~250ms gap
            // through which the launcher flickers.  Instead DEFER the removal — it
            // is flushed (RemoveWindow) the moment the covering window's relayout
            // VISIBLE shows it (above), so the covered window is removed with no gap
            // AND does not linger to be revealed on home/back-to-desktop.
            // Not covered (minimize-to-home / back-pop-of-top: foreground is itself
            // or an older sibling) -> remove immediately.
            android.os.IBinder actToken = rec.sessionOwner;
            if (adapter.activity.LifecycleAdapter.isCoveredByNewerForeground(actToken)) {
                rec.deferredHide = true;
                MainSessionForegroundResyncLogic.noteServerDeactivated(sessionId);
                AdapterLog.d(TAG, "[OH_WSA-relayout] session=" + sessionId
                        + " covered by newer sibling -> DEFER hide (flush on coverer show)");
            } else {
                rec.deferredHide = false;
                sPendingFocusSessions.remove(sessionId);
                int rcHide = nativeHideWindow(sessionId);
                if (rcHide == 0) {
                    MainSessionForegroundResyncLogic.noteClientHidden(sessionId);
                } else {
                    AdapterLog.d(TAG, "[OH_WSA-relayout] nativeHideWindow session=" + sessionId
                            + " rc=" + rcHide);
                }
                // This window is minimizing (not covered: home / back-pop-of-top).
                // Any window whose hide was deferred while covered must ALSO go now
                // — the mission is going to background, nothing covers them anymore,
                // so they must not linger to be revealed (home-to-desktop).  This
                // also closes the race where a coverer's VISIBLE relayout arrived
                // before the covered window's GONE-defer (so the show-path flush
                // missed it).
                flushDeferredHides();
            }
        }

        // Input truth layer (ch8.7): keep the OH hit-testing state equal to
        // Android's touchableRegion semantics.  A hidden->VISIBLE edge
        // re-expresses (showWindow's AddWindow rebuilt the server-side node);
        // the per-session cache dedups everything else.
        if (viewVisibility == android.view.View.VISIBLE) {
            Integer prevVisIT = rec.lastViewVis == WindowSessionRecord.VIS_UNSET
                    ? null : Integer.valueOf(rec.lastViewVis);
            if (prevVisIT != null && prevVisIT.intValue() != android.view.View.VISIBLE) {
                rec.inputTruthExpressed = null;
            }
            updateInputTruth(sessionId, requestedWidth, requestedHeight);
        }

        // Ensure OH surface bridge is created for this session
        String windowName = "OH_Surface_" + sessionId;
        int pixelFormat = (attrs != null) ? attrs.format : 1; // default RGBA_8888
        // SB-3 v2: original surfaceInsets (attrs.ohSurfaceInsets) drive the RS
        // window shadow (see the native decl).  attrs is null on relayouts where
        // attributes did not change, so null-guard like pixelFormat above.
        int siL = 0, siT = 0, siR = 0, siB = 0;
        if (attrs != null && attrs.ohSurfaceInsets != null) {
            siL = attrs.ohSurfaceInsets.left;  siT = attrs.ohSurfaceInsets.top;
            siR = attrs.ohSurfaceInsets.right; siB = attrs.ohSurfaceInsets.bottom;
        }
        nativeCreateOHSurface(sessionId, windowName, width, height, pixelFormat,
                siL, siT, siR, siB);

        // DIM (AOSP FLAG_DIM_BEHIND): the system (WMS + SurfaceFlinger via
        // Dimmer.java) draws a color layer behind a flagged window; we are the WMS
        // replacement and reproduce it by setting a semi-transparent black
        // BACKGROUND_COLOR on the flagged window's own APP_WINDOW_NODE — it draws
        // before the (translucent) buffer, so the color shows through the window's
        // transparent surround and is covered by the opaque dialog card.  Verified
        // 2026-08-18 on Toutiao.  Placed AFTER nativeCreateOHSurface so the RS node
        // exists.  Set/clear is idempotent and tracked in record.dimActive:
        //   - set (or update) while the window is VISIBLE and carries the flag;
        //   - clear (argb=0) exactly when a previously-dimmed window hides or, on an
        //     attrs-bearing relayout, explicitly drops the flag.  attrs==null means
        //     "attributes unchanged", so a still-visible dimmed window keeps its dim.
        applyDimState(rec, sessionId, attrs, viewVisibility);

        // Get (or create) the OHGraphicBufferProducer handle
        long surfaceHandle = nativeGetSurfaceHandle(sessionId, width, height, pixelFormat);
        if (surfaceHandle != 0) {
            AdapterLog.i(TAG, "relayout: OH surface handle=0x" + Long.toHexString(surfaceHandle)
                    + " for session " + sessionId);
        } else {
            AdapterLog.e(TAG, "relayout: Failed to get OH surface handle for session " + sessionId);
        }

        // RS geometry (C-5) = the computed frame; no-op when unchanged.
        nativeUpdateSurfaceSize(sessionId, frameX, frameY, width, height);
        rec.width = width;
        rec.height = height;

        // Populate output frames from the layout step (AOSP: WindowState.fillClientWindowFramesAndConfiguration)
        if (outFrames != null) {
            if (computed != null && !computed.frame.isEmpty()) {
                copyFrames(computed, outFrames);
            } else {
                Rect frame = new Rect(frameX, frameY, frameX + width, frameY + height);
                outFrames.frame.set(frame);
                outFrames.displayFrame.set(frame);
                outFrames.parentFrame.set(frame);
            }
            // G2.14as r3 — verify outFrames really populated
            AdapterLog.d(TAG, "[OH_WSA-relayout] outFrames populated: frame=" + outFrames.frame
                    + " displayFrame=" + outFrames.displayFrame
                    + " parentFrame=" + outFrames.parentFrame);
        } else {
            if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA-relayout] outFrames == null !!");
        }

        // 2026-05-25 (b) fix: build the window Configuration ONCE and share it
        // with BOTH the IWindow.resized reverse-push (below) and
        // outMergedConfiguration.  Previously the reverse-push passed an EMPTY
        // MergedConfiguration; ViewRootImpl.handleResized -> performConfigurationChange
        // then reset mLastReportedMergedConfiguration to winConfig.mBounds=0x0 every
        // frame, which perpetually mismatched the good mPendingMergedConfiguration
        // this same relayout sets -> mForceNextWindowRelayout stayed true ->
        // infinite relayout loop -> the activity never settled (gray translucent
        // window) -> 10s foreground timeout -> flicker back to launcher.
        // Reuse the framework's real global Configuration (correct densityDpi /
        // screenWidthDp / ...; DAYU200 = 240dpi) and override ONLY this window's
        // bounds, so the two configs are byte-identical with zero hardcoded
        // density/dp constants (no 160, no 320).  width/height come from the OH
        // session's real window rect, not a hardcode.
        Configuration winCfg = new Configuration(
                android.content.res.Resources.getSystem().getConfiguration());
        // A-1: WindowConfiguration bounds are the TASK/DISPLAY area, never the
        // window's own size.  ViewRootImpl feeds them straight into its local
        // WindowLayout.computeFrames (LOCAL_LAYOUT, ViewRootImpl.java:8237), so
        // a per-window value makes every non-fullscreen window lay itself out
        // inside a wrong parent area.
        // 2026-09-16: geometry through DisplayConfigurationBuilder, the same
        // source as AppSchedulerBridge.buildConfiguration, so the merged
        // configuration equals the launch configuration and the first relayout
        // no longer reads as a configuration change to ViewRootImpl.
        int[] dispWH = getDefaultDisplaySize();
        DisplayConfigurationBuilder.apply(winCfg, dispWH[0], dispWH[1],
                winCfg.densityDpi, currentDisplayRotation());
        // Fresh seq for the configuration reported back to ViewRootImpl (see
        // reversePushSize); the client drops a configuration whose seq is not
        // newer than the one it already holds.
        winCfg.seq = adapter.activity.AppSchedulerBridge.nextConfigSeq();

        // 2026-05-11 G2.14as r4 — reverse-push frame to ViewRootImpl via IWindow.resized.
        // AOSP WMS pushes frame to client via IWindow.resized (not just relayout
        // return).  ViewRootImpl in LOCAL_LAYOUT mode computeFrames(measuredWidth=0,
        // measuredHeight=0) → frame=(0,0,0,0) → relayoutAsync=true → outFrames
        // not returned by oneway path → mTmpFrames.frame stays (0,0,0,0) forever
        // (death spiral: 0 → measure 0 → relayout 0).  IWindow.resized breaks the
        // spiral by reverse-pushing the real frame, which ViewRootImpl.handleResized
        // calls setFrame(frame, false) → mWinFrame=(0,0,720,1280) → next measure
        // uses real size.  Adapter must mimic this path since OH server doesn't
        // know to call it.
        // 2026-05-26 Layer-1 fix — only reverse-push when the window size actually
        // changes (mirror AOSP WMS), and with forceLayout=false.  The previous
        // unconditional push with forceLayout=true re-armed mForceNextWindowRelayout
        // every frame → requestLayout → relayout → push → infinite relayout
        // oscillation (root cause B; see Window_Lifecycle design).  First call
        // (frame 0×0 → 720×1280 or new session) still pushes once so ViewRootImpl
        // gets the correct frame and escapes the LOCAL_LAYOUT computeFrames 0×0
        // death spiral; once size is stable we stop pushing and dispatchResized
        // takes its no-op return path (frame/config unchanged + forceLayout=false).
        long sizeKey = (((long) width) << 32) | (height & 0xffffffffL);
        Rect frameNow = new Rect(frameX, frameY, frameX + width, frameY + height);
        Rect lastFrame = rec.lastPushedFrame;
        if (lastFrame == null || !lastFrame.equals(frameNow)) {
            try {
                ClientWindowFrames pushedFrames = new ClientWindowFrames();
                if (computed != null && !computed.frame.isEmpty()) {
                    copyFrames(computed, pushedFrames);
                } else {
                    pushedFrames.frame.set(frameNow);
                    pushedFrames.displayFrame.set(frameNow);
                    pushedFrames.parentFrame.set(frameNow);
                }
                android.util.MergedConfiguration cfg = new android.util.MergedConfiguration();
                // 2026-05-25 (b): carry the SAME real config as outMergedConfiguration
                // (shared winCfg) so handleResized does not reset lastReported to 0x0.
                cfg.setOverrideConfiguration(winCfg);
                cfg.setGlobalConfiguration(new Configuration(winCfg));
                // AOSP contract (2026-09-16): resized carries the current real
                // InsetsState.  The former empty state wiped the bars delivered
                // by addToDisplay / relayout (InsetsController.onStateChanged
                // removes sources absent from the new state), which is what
                // made the DecorView drop its padding until the steady push.
                InsetsState pushedInsets = buildBarInsetsState(sessionId, "resized");
                // displayId for default display
                int displayId = 0;
                // AOSP 17: one WindowRelayoutResult (syncSeqId 0, R-023).
                window.resized(new WindowRelayoutResult(pushedFrames, cfg, pushedInsets,
                                null /* activeControls: not read by resized */),
                        false /* reportDraw */,
                        false /* forceLayout — was true; true caused the infinite relayout loop */,
                        displayId, false /* syncWithBuffers */, false /* dragResizing */);
                rec.lastPushedSize = sizeKey;
                rec.lastPushedFrame = frameNow;
                AdapterLog.d(TAG, "[OH_WSA-relayout] reverse-pushed via IWindow.resized (frame changed): "
                        + frameNow.toShortString());
            } catch (Throwable t) {
                if (AdapterLog.on(AdapterLog.DEBUG)) AdapterLog.d(TAG, "[OH_WSA-relayout] IWindow.resized reverse-push failed: " + t);
            }
        } else {
            // size unchanged — skip reverse-push (mirror WMS; breaks the relayout loop)
        }

        // Populate output MergedConfiguration by REUSING the shared winCfg built
        // above (G2.14as r6 winConfig.mBounds fix folded in).  winConfig.mBounds
        // (= real OH window rect) breaks the LOCAL_LAYOUT computeFrames 0x0 death
        // spiral; sharing the SAME winCfg as the reverse-push keeps pending ==
        // last-reported so there is no relayout loop.  No hardcoded density/dp.
        if (outMergedConfiguration != null) {
            outMergedConfiguration.setOverrideConfiguration(winCfg);
            outMergedConfiguration.setGlobalConfiguration(new Configuration(winCfg));
            AdapterLog.d(TAG, "[OH_WSA-relayout] outMergedConfiguration set: "
                    + DisplayConfigurationBuilder.describe(winCfg));
        }

        // Create a SurfaceControl backed by the OH RSSurfaceNode.  2026-05-02
        // G2.14r: outSurfaceControl is now stamped with sessionId via
        // nativeAttachSessionToSc so the downstream BLASTBufferQueue can resolve
        // it back to the OH RSSurfaceNode (via OHWindowManagerClient.getOhNativeWindow)
        // and produce a real OHNativeWindow* for hwui's eglCreateWindowSurface.
        // Without this step, BBQ_nativeGetSurface returns nullptr and the whole
        // hwui render path runs on an empty Surface (mNativeObject==0), causing
        // the post-activityResumed SIGABRT.  See doc/graphics_rendering_design
        // appendix G2.14r for the full causal chain.
        if (outSurfaceControl != null) {
            long surfaceNodeId = nativeGetSurfaceNodeId(sessionId);
            // 2026-05-25 (a) fix — mirror WMS createSurfaceControl() + createSurfaceLocked():
            // build the SurfaceControl ONCE per session and REUSE it on every
            // subsequent relayout, so the underlying surface handle stays stable.
            // AOSP WMS never rebuilds the SurfaceControl per relayout — it copies
            // the persistent winAnimator.mSurfaceController into outSurfaceControl.
            // A fresh SurfaceControl each relayout made ViewRootImpl's
            // BLASTBufferQueue.isSameSurfaceControl()==false → destroy+recreate BBQ
            // → new Surface → hwui re-ran eglCreateWindowSurface on the (already
            // EGLSurface-bound) SecondActivity window → EGL reject → skia ASSERT →
            // libhwui abort.
            SurfaceControl persistentSc = rec.surfaceControl;
            boolean firstCreate = (persistentSc == null || !persistentSc.isValid());
            if (firstCreate) {
                try {
                    persistentSc = new SurfaceControl.Builder()
                            .setName(windowName)
                            .setBufferSize(width, height)
                            .build();
                    rec.surfaceControl = persistentSc;
                    AdapterLog.i(TAG, "relayout: created persistent SurfaceControl session=" + sessionId
                            + " surfaceNodeId=" + surfaceNodeId
                            + " producerHandle=0x" + Long.toHexString(surfaceHandle));
                    // Stamp the authoritative session onto the SC BEFORE the
                    // copyFrom below: BBQ resolves the per-session OH native
                    // window from this stamp (nativeCopyFromSurfaceControl
                    // carries it into outSurfaceControl).  Guarded against
                    // UnsatisfiedLinkError so a stale liboh_adapter_bridge.so
                    // degrades to the old last-session guess instead of
                    // killing the main thread (jar/.so drift class of faults).
                    try {
                        nativeAttachSessionToSc(persistentSc.mNativeObject, sessionId);
                    } catch (Throwable t) {
                        AdapterLog.e(TAG, "nativeAttachSessionToSc unavailable", t);
                    }
                } catch (Exception e) {
                    AdapterLog.e(TAG, "Failed to create SurfaceControl", e);
                    persistentSc = null;
                }
            }
            // Session identity: stamped explicitly by nativeAttachSessionToSc
            // right after Builder.build() above; the copyFrom below carries it
            // into outSurfaceControl, and BBQ resolves the per-session OH
            // native window from that stamp (oh_anw_from_surface_control).
            if (persistentSc != null && persistentSc.isValid()) {
                // mirror WMS surfaceController.getSurfaceControl(outSurfaceControl):
                // copy the SAME persistent handle each relayout (stable handle).
                outSurfaceControl.copyFrom(persistentSc, "OH_relayout");
                // mirror WMS createSurfaceControl(): RELAYOUT_RES_SURFACE_CHANGED is
                // set when the surface did not exist before (first creation), OR on
                // the hidden→VISIBLE restore edge.  On restore the App's ViewRootImpl
                // destroyed its mBlastBufferQueue when the window went GONE
                // (renderer.pause()+destroySurface() on minimize); the persistent
                // SurfaceControl otherwise makes relayout look unchanged, so
                // ViewRootImpl would neither drain the RenderThread nor recreate the
                // BBQ → an in-flight RT frame hits the null BBQ (ViewRootImpl:4601).
                // Setting SURFACE_CHANGED here makes ViewRootImpl pause+drain the RT
                // and rebuild the BBQ.  Steady-state VISIBLE→VISIBLE must NOT set it
                // (that caused the 2026-05-25 EGL-recreate-on-bound-surface abort).
                Integer prevVis = rec.lastViewVis == WindowSessionRecord.VIS_UNSET
                        ? null : Integer.valueOf(rec.lastViewVis);
                boolean wasHidden = (prevVis != null
                        && prevVis.intValue() != android.view.View.VISIBLE);
                if (firstCreate
                        || (viewVisibility == android.view.View.VISIBLE && wasHidden)) {
                    relayoutResult |= android.view.WindowManagerGlobal.RELAYOUT_RES_SURFACE_CHANGED;
                    AdapterLog.d(TAG, "[OH_WSA-relayout] session=" + sessionId
                            + " SURFACE_CHANGED (firstCreate=" + firstCreate
                            + " wasHidden=" + wasHidden + ") -> ViewRootImpl drains RT + rebuilds BBQ");
                }
            }
        }

        // Populate InsetsState — P5-41 semantic alignment (2026-08-17).
        // AOSP's relayout contract hands the app the system-bar geometry via this
        // out-param; ViewRootImpl feeds it to mInsetsController.onStateChanged so
        // the DecorView pads correctly (edge-to-edge apps avoid the bars, plain
        // apps lay out below the status bar with no black band).  We source the
        // real bar rects from OH WMS (GetAvoidAreaByType TYPE_SYSTEM) rather than
        // handing the app an empty InsetsState (the old behavior, which made every
        // app think there were no system bars).
        if (insetsState != null) {
            // AOSP contract (2026-09-16): every relayout out-param carries the
            // real bars.  The 2026-09-01 hold-back (empty state until a
            // steady-state push) is removed; the push after the first traversal
            // is kept as the counterpart of WMS's post-add insetsControlChanged
            // (an identical state is refused harmlessly by InsetsController).
            insetsState.set(buildBarInsetsState(sessionId, "relayout"));
            if (!rec.insetsPushDone) {
                // Probe first, push second: both run on the main looper in
                // post order, so the probe samples the app's insets state as
                // produced by the first traversal alone.
                scheduleInsetsProbe(window, sessionId);
                scheduleInsetsPush(window, sessionId);
            }
        }

        // mirror WMS WindowState.relayoutVisibleWindow (AOSP 14 and 17 alike):
        //     result |= (!wasVisible || !isDrawn()) ? RELAYOUT_RES_FIRST_TIME : 0;
        // ViewRootImpl calls reportNextDraw("first_relayout") ONLY on this flag,
        // and only a reported draw reaches finishDrawing -> notifyFirstFrame ->
        // OH DrawingCompleted / RemoveStartingWindow.  Never setting it left the
        // SceneBoard starting window (app icon) over the app for good (device
        // 2026-11-11: no notifyFirstFrame at all).  Hiding clears isDrawn(), as
        // WMS's surface teardown does.
        if (viewVisibility == android.view.View.VISIBLE) {
            boolean wasVisible = rec.lastViewVis == android.view.View.VISIBLE;
            if (!wasVisible || !rec.drawn) {
                relayoutResult |= android.view.WindowManagerGlobal.RELAYOUT_RES_FIRST_TIME;
                if (AdapterLog.on(AdapterLog.INFO)) {
                    AdapterLog.i(TAG, "[OH_WSA-relayout] session=" + sessionId
                            + " FIRST_TIME (wasVisible=" + wasVisible + " drawn=" + rec.drawn
                            + ") -> ViewRootImpl reports its next draw");
                }
            }
        } else {
            rec.drawn = false;
        }

        // Record this relayout's viewVisibility so the NEXT relayout can detect a
        // hidden→VISIBLE restore edge (see the SURFACE_CHANGED block above).
        rec.lastViewVis = viewVisibility;

        // mirror WMS relayoutWindow: return the accumulated result flags (carries
        // RELAYOUT_RES_SURFACE_CHANGED on first creation or a hidden→visible restore).
        return relayoutResult;
    }

    /**
     * FLAG_DIM_BEHIND -> semi-transparent BACKGROUND_COLOR on the window's own RS
     * node (see the relayout comment above; verified 2026-08-18 on Toutiao).
     * Shared by relayout and relayoutAsync: an attribute-only update (dim flag
     * or dimAmount change) reaches the adapter through relayoutAsync when
     * ViewRootImpl runs with LOCAL_LAYOUT (the AOSP 14 default).
     * Set/clear is idempotent and tracked in rec.dimActive; attrs==null means
     * "attributes unchanged", so a still-visible dimmed window keeps its dim.
     */
    private void applyDimState(WindowSessionRecord rec, int sessionId,
            WindowManager.LayoutParams attrs, int viewVisibility) {
        // AOSP 17 WindowState.applyDims: a shown, not hidden window with
        // FLAG_DIM_BEHIND or FLAG_BLUR_BEHIND is a candidate of its Task's
        // Dimmer; whether a BLUR-only window dims is decided per evaluation
        // (blur enabled), as AOSP re-runs applyDims every surface pass.
        WindowManager.LayoutParams a = attrs != null ? attrs : rec.lastAttrs;
        boolean dimming = a != null && viewVisibility == android.view.View.VISIBLE
                && ((a.flags & WindowManager.LayoutParams.FLAG_DIM_BEHIND) != 0
                    || (a.flags & WindowManager.LayoutParams.FLAG_BLUR_BEHIND) != 0);
        int taskKey = dimTaskKeyOf(rec);
        synchronized (mDimmers) {
            java.util.ArrayList<Integer> list = mDimmers.get(taskKey);
            if (dimming) {
                if (list == null) {
                    list = new java.util.ArrayList<>();
                    mDimmers.put(taskKey, list);
                }
                // A window joins on top when it starts dimming; its place does
                // not change on later relayouts (z order is fixed while shown).
                if (!list.contains(sessionId)) list.add(sessionId);
                rec.dimActive = true;
            } else if (list != null) {
                list.remove(Integer.valueOf(sessionId));
                rec.dimActive = false;
            }
        }
        updateTaskDim(taskKey, sessionId);
    }

    /** P2.2: window id list (bottom -> top) of the dim candidates per task. */
    private final java.util.HashMap<Integer, java.util.ArrayList<Integer>> mDimmers =
            new java.util.HashMap<>();

    /**
     * The task (AOSP Task -> its Dimmer) a window belongs to: the main session
     * id reached through the sub-session parents; a task window's alias maps to
     * its task session.
     */
    private int dimTaskKeyOf(WindowSessionRecord rec) {
        WindowSessionRecord r = rec;
        for (int hops = 0; r != null && r.parentSessionId > 0 && hops < 16; hops++) {
            WindowSessionRecord p = mBySession.get(r.parentSessionId);
            if (p == null) break;
            r = p;
        }
        if (r == null) return rec.sessionId;
        return r.taskSessionId > 0 ? r.taskSessionId : r.sessionId;
    }

    /**
     * Drive the task's dim from its top candidate (AOSP Dimmer: one DimState
     * per Task following the highest dimming window).  The appearance is
     * Dimmer.adjustAppearance's: alpha = dimAmount with FLAG_DIM_BEHIND else 0,
     * color = dimColor (opaque) with FLAG_DIM_BEHIND else black, blur radius =
     * getBlurBehindRadius() with FLAG_BLUR_BEHIND while blur is enabled else 0.
     */
    private void updateTaskDim(int taskKey, int anyWindowId) {
        Integer top = null;
        synchronized (mDimmers) {
            java.util.ArrayList<Integer> list = mDimmers.get(taskKey);
            if (list != null) {
                for (int i = list.size() - 1; i >= 0 && top == null; i--) {
                    WindowSessionRecord c = mBySession.get(list.get(i));
                    WindowManager.LayoutParams ca = c != null ? c.lastAttrs : null;
                    if (ca != null && ((ca.flags & WindowManager.LayoutParams.FLAG_DIM_BEHIND) != 0
                            || BlurEnabledController.isEnabled())) {
                        top = list.get(i);
                    }
                }
            }
            if (list != null && list.isEmpty()) mDimmers.remove(taskKey);
        }
        DimAnimator.Look look;
        int windowId = anyWindowId;
        WindowSessionRecord topRec = top != null ? mBySession.get(top) : null;
        WindowManager.LayoutParams a = topRec != null ? topRec.lastAttrs : null;
        if (a == null) {
            // No dimming window left: fade out in place, then removed.
            look = new DimAnimator.Look(0f, 0, 0xFF000000);
            windowId = -1;
        } else {
            windowId = top;
            boolean dimFlag = (a.flags & WindowManager.LayoutParams.FLAG_DIM_BEHIND) != 0;
            boolean blurFlag = (a.flags & WindowManager.LayoutParams.FLAG_BLUR_BEHIND) != 0
                    && BlurEnabledController.isEnabled();
            float alpha = dimFlag ? a.dimAmount : 0f;
            int rgb = dimFlag ? android.graphics.Color.toArgb(a.dimColor) : 0xFF000000;
            int blur = blurFlag ? a.getBlurBehindRadius() : 0;
            look = new DimAnimator.Look(alpha, blur, rgb);
        }
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, "[OH_WSA-dim] task=" + taskKey + " top=" + top + " alpha=" + look.alpha
                    + " blur=" + look.blurRadius + " color=0x" + Integer.toHexString(look.color));
        }
        DimAnimator.getInstance().animateTo(taskKey, windowId, look);
    }

    /** A window left (remove): drop it from its task's dim candidates. */
    private void dimWindowGone(WindowSessionRecord rec) {
        int taskKey = dimTaskKeyOf(rec);
        boolean was;
        synchronized (mDimmers) {
            java.util.ArrayList<Integer> list = mDimmers.get(taskKey);
            was = list != null && list.remove(Integer.valueOf(rec.sessionId));
        }
        if (was) {
            updateTaskDim(taskKey, taskKey);
        }
        if (rec.sessionId == taskKey && rec.parentSessionId <= 0) {
            // The task's main session goes away with its dim layer.
            synchronized (mDimmers) {
                mDimmers.remove(taskKey);
            }
            DimAnimator.getInstance().forget(taskKey);
        }
    }

    /** BlurEnabledController: blur on/off changes every task's dim look. */
    void onBlurEnabledChanged() {
        new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
            java.util.ArrayList<Integer> tasks;
            synchronized (mDimmers) {
                tasks = new java.util.ArrayList<>(mDimmers.keySet());
            }
            for (Integer t : tasks) updateTaskDim(t, t);
        });
    }

    /**
     * [BRIDGED] relayoutAsync -> OH IWindowManager.UpdateProperty(ACTION_UPDATE_RECT)
     *           + RS geometry (C-5) + input truth + dim.
     *
     * ViewRootImpl.relayoutWindow with LOCAL_LAYOUT (persist.debug.local_layout,
     * default true on AOSP 14) computes the window frame client-side and, when
     * position and size do not BOTH change, calls this oneway method instead of
     * relayout(): every post-first-frame size change (Window.setLayout,
     * updateViewLayout, PopupWindow.update) and every attribute-only change
     * (FLAG_DIM_BEHIND, dimAmount, touchable region) arrives here.  Until
     * 2026-09-20 this was an empty stub, so hwui resized its buffers (BBQ) while
     * the OH window rect and the RS node bounds stayed at the first-frame size
     * (surface design G9, report PI-84).
     *
     * AOSP WMS.relayoutWindow(async) applies the new attrs and requested size
     * and lets layout run; the client already has its frames.  Mirror of that:
     * no outFrames / config / surface control to return, no visibility
     * transition (a visibility change makes ViewRootImpl take the sync path),
     * no reverse push (the client computed the frame itself).
     * Position stays at the session origin (0,0): the frame position ViewRootImpl
     * computed (gravity / centering) is not applied yet -- surface design G10.
     */
    @Override
    public void relayoutAsync(IWindow window, WindowManager.LayoutParams attrs,
            int requestedWidth, int requestedHeight, int viewVisibility,
            int flags, int seq, int lastSyncSeqId) throws RemoteException {
        logBridged("relayoutAsync", "-> OH UpdateProperty(ACTION_UPDATE_RECT) + RS bounds");
        WindowSessionRecord rec = mByWindow.get(window.asBinder());
        if (rec == null) {
            AdapterLog.e(TAG, "relayoutAsync: no session found for window");
            return;
        }
        int sessionId = rec.sessionId;
        rememberAttrs(sessionId, attrs);
        int width = requestedWidth > 0 ? requestedWidth : rec.width;
        int height = requestedHeight > 0 ? requestedHeight : rec.height;
        int frameX = rec.frameX, frameY = rec.frameY;
        // Same layout step as relayout (ViewRootImpl computed the same frame
        // client-side before choosing the async path; WMS recomputes it too).
        android.window.ClientWindowFrames computed =
                computeWindowFrames(sessionId, attrs, requestedWidth, requestedHeight, "relayoutAsync");
        if (computed != null && !computed.frame.isEmpty()) {
            frameX = computed.frame.left;
            frameY = computed.frame.top;
            width = computed.frame.width();
            height = computed.frame.height();
        }
        boolean sizeChanged = (width != rec.width || height != rec.height);
        AdapterLog.d(TAG, "[OH_WSA-relayoutAsync] session=" + sessionId
                + " requestedWH=" + requestedWidth + "x" + requestedHeight
                + " rec=" + rec.width + "x" + rec.height
                + " -> frame=[" + frameX + "," + frameY + " " + width + "x" + height + "]"
                + " sizeChanged=" + sizeChanged + " visibility=" + viewVisibility
                + " attrs=" + (attrs == null ? "unchanged" : ("flags=0x" + Integer.toHexString(attrs.flags))));
        if (sizeChanged) {
            // Record first: the OH server answers UpdateProperty(RECT) with an
            // UpdateWindowRect callback carrying this same size, and
            // onOhWindowRectChanged must see it as "no change" (a reverse push
            // for a size the client itself requested would re-run layout).
            rec.width = width;
            rec.height = height;
            rec.lastPushedSize = (((long) width) << 32) | (height & 0xffffffffL);
        }
        rec.lastPushedFrame = new Rect(frameX, frameY, frameX + width, frameY + height);
        if (viewVisibility == android.view.View.VISIBLE) {
            updateInputTruth(sessionId, requestedWidth, requestedHeight);
        }
        // OH WMS window rect = the frame (server relayouts the window and its RS
        // node bounds; only FLOATING windows are resizable on OH -- the native
        // side skips FULLSCREEN main windows whose rect is unchanged).
        int rcRect = nativeUpdateSessionRect(sessionId, frameX, frameY, width, height);
        if (rcRect != 0) {
            AdapterLog.w(TAG, "[OH_WSA-relayoutAsync] session=" + sessionId
                    + " updateSessionRect [" + frameX + "," + frameY + " " + width + "x" + height
                    + "] rc=" + rcRect);
        }
        // Client-side RS geometry through the same C-5 channel as first assembly
        // (no-op when the frame did not change).
        nativeUpdateSurfaceSize(sessionId, frameX, frameY, width, height);
        applyDimState(rec, sessionId, attrs, viewVisibility);
    }

    /**
     * [BRIDGED] outOfMemory -> OH memory pressure notification
     */
    @Override
    public boolean outOfMemory(IWindow window) throws RemoteException {
        logBridged("outOfMemory", "-> OH memory management");
        return false;
    }

    // ====================================================================
    // Category 3: Insets and Drawing
    // ====================================================================

    /**
     * [BRIDGED] setInsets -> OH ISession.SetAvoidArea
     */
    @Override
    public void setInsets(IWindow window, int touchableInsets, Rect contentInsets,
            Rect visibleInsets, Region touchableRegion) throws RemoteException {
        logBridged("setInsets", "-> OH ISession.SetAvoidArea");
        // TODO: Phase 2 - call native bridge to set avoid area
    }

    /**
     * [BRIDGED] finishDrawing -> OH ISessionStage.NotifyDrawingCompleted
     */
    @Override
    public void finishDrawing(IWindow window, SurfaceControl.Transaction postDrawTransaction,
            int seqId) throws RemoteException {
        logBridged("finishDrawing", "-> OH ISessionStage.NotifyDrawingCompleted");

        WindowSessionRecord fdRec = mByWindow.get(window.asBinder());
        // mirror WMS finishDrawing: the post-draw transaction carries what the
        // app merged into this draw (AOSP 17 SurfaceSyncGroup); WMS applies it
        // together with the drawn frame.  It is an adapter Transaction here, so
        // apply() goes to RS through the SurfaceControl bridge.
        if (postDrawTransaction != null) {
            postDrawTransaction.apply();
        }
        int[] sessionInfo = fdRec == null ? null : new int[] { fdRec.sessionId };
        if (sessionInfo != null) {
            int sessionId = sessionInfo[0];
            // WindowState.isDrawn() for the FIRST_TIME rule in relayout.
            fdRec.drawn = true;
            if (AdapterLog.on(AdapterLog.INFO)) {
                AdapterLog.i(TAG, "finishDrawing session=" + sessionId + " seqId=" + seqId
                        + " postDrawTransaction=" + (postDrawTransaction != null));
            }
            // Flush RSUIDirector::SendMessages() to commit render instructions to RenderService
            nativeNotifySurfaceDrawingCompleted(sessionId);
            if (fdRec.taskSessionId > 0 && !fdRec.taskRootWindow) {
                // RC-54: Extra task window.  Normally the root window's first frame
                // dismisses SceneBoard's starting window, but a trampoline root
                // Activity (e.g. SplashActivity launching Login/Auth/Signup in
                // onCreate) may never draw its own first frame.  Notify the root
                // OH session once on the first drawn task window so the starting
                // window is dismissed cleanly.
                if (mNotifiedDrawingSessions.add(fdRec.taskSessionId)) {
                    AdapterLog.i(TAG, "finishDrawing: extra task window " + sessionId
                            + " dismissing starting window on root session=" + fdRec.taskSessionId);
                    nativeNotifyDrawingCompleted(fdRec.taskSessionId);
                }
            } else {
                mNotifiedDrawingSessions.add(sessionId);
                // Notify OH ISession that drawing is completed
                nativeNotifyDrawingCompleted(sessionId);
            }
            if (fdRec.activityToken != null) {
                adapter.activity.AdapterTaskManager.getInstance().onWindowDrawn(fdRec.activityToken);
            }
        } else {
            AdapterLog.w(TAG, "finishDrawing: no session found for window");
        }
    }

    /**
     * [STUB] clearTouchableRegion - no direct OH equivalent
     */
    @Override
    public void clearTouchableRegion(IWindow window) throws RemoteException {
        logStub("clearTouchableRegion", "no direct OH equivalent");
    }

    /**
     * cancelDraw: false = do not cancel.  WMS returns true only while a BLAST
     * sync wants the client to skip a stale frame; the adapter runs no BLAST
     * sync (seqId is always 0, R-023), so false is the WMS answer, not a default.
     */
    @Override
    public boolean cancelDraw(IWindow window, int seqId) throws RemoteException {
        return false;
    }

    // Haptic feedback moved out of IWindowSession in AOSP 17
    // (performHapticFeedback / performHapticFeedbackAsync removed).

    // ====================================================================
    // Category 5: Drag and Drop
    // ====================================================================

    /**
     * [DEFERRED] performDrag - no OH drag-and-drop bridge.  Returns null, the AOSP
     * "drag could not be started" result (View.startDragAndDrop then returns
     * false); registered gap, Window_Lifecycle design AOSP 17 section.
     */
    @Override
    public IBinder performDrag(IWindow window, int flags, SurfaceControl surface,
            int touchSource, int touchDeviceId, int touchPointerId, float touchX,
            float touchY, float thumbCenterX, float thumbCenterY, ClipData data)
            throws RemoteException {
        AdapterLog.deferred(TAG, "performDrag - OH drag framework not bridged -> drag not started");
        return null;
    }

    /**
     * [STUB] dropForAccessibility - no OH equivalent
     */
    @Override
    public boolean dropForAccessibility(IWindow window, int x, int y) throws RemoteException {
        logStub("dropForAccessibility", "no OH equivalent");
        return false;
    }

    /**
     * [BRIDGED] reportDropResult -> OH drag result notification (oneway)
     */
    @Override
    public void reportDropResult(IWindow window, boolean consumed) throws RemoteException {
        logBridged("reportDropResult", "-> OH drag result notification");
        // TODO: Phase 2 - call native report drop result
    }

    /**
     * [BRIDGED] cancelDragAndDrop -> OH cancel drag (oneway)
     */
    @Override
    public void cancelDragAndDrop(IBinder dragToken, boolean skipAnimation) throws RemoteException {
        logBridged("cancelDragAndDrop", "-> OH cancel drag");
        // TODO: Phase 2 - call native cancel drag
    }

    /**
     * [BRIDGED] dragRecipientEntered -> OH drag recipient notification (oneway)
     */
    @Override
    public void dragRecipientEntered(IWindow window) throws RemoteException {
        logBridged("dragRecipientEntered", "-> OH drag recipient entered");
    }

    /**
     * [BRIDGED] dragRecipientExited -> OH drag recipient notification (oneway)
     */
    @Override
    public void dragRecipientExited(IWindow window) throws RemoteException {
        logBridged("dragRecipientExited", "-> OH drag recipient exited");
    }

    // ====================================================================
    // Category 6: Wallpaper
    // ====================================================================

    /**
     * [STUB] setWallpaperPosition - OH wallpaper system differs (oneway)
     */
    @Override
    public void setWallpaperPosition(IBinder windowToken, float x, float y,
            float xstep, float ystep) throws RemoteException {
        logStub("setWallpaperPosition", "OH wallpaper position not mapped");
    }

    /**
     * [STUB] setWallpaperZoomOut - OH wallpaper system differs (oneway)
     */
    @Override
    public void setWallpaperZoomOut(IBinder windowToken, float scale) throws RemoteException {
        logStub("setWallpaperZoomOut", "OH wallpaper zoom not mapped");
    }

    /**
     * [STUB] setShouldZoomOutWallpaper - OH wallpaper system differs (oneway)
     */
    @Override
    public void setShouldZoomOutWallpaper(IBinder windowToken, boolean shouldZoom)
            throws RemoteException {
        logStub("setShouldZoomOutWallpaper", "OH wallpaper zoom not mapped");
    }


    /**
     * [STUB] setWallpaperDisplayOffset - OH wallpaper system differs (oneway)
     */
    @Override
    public void setWallpaperDisplayOffset(IBinder windowToken, int x, int y)
            throws RemoteException {
        logStub("setWallpaperDisplayOffset", "OH wallpaper not mapped");
    }

    /**
     * [NO-EQUIV] sendWallpaperCommand (AOSP 17: oneway, no result) - no Android
     * wallpaper window exists under the adapter, so there is no receiver; WMS
     * likewise drops a command whose target is not a wallpaper.  Registered gap.
     */
    @Override
    public void sendWallpaperCommand(IBinder window, String action, int x, int y,
            int z, Bundle extras) throws RemoteException {
        AdapterLog.noEquiv(TAG, "sendWallpaperCommand - no wallpaper window -> dropped");
    }

    // ====================================================================
    // Category 7: Input and Pointer
    // ====================================================================


    /**
     * [BRIDGED] updateTapExcludeRegion -> OH ISession tap exclude (oneway)
     */
    @Override
    public void updateTapExcludeRegion(IWindow window, Region region) throws RemoteException {
        logBridged("updateTapExcludeRegion", "-> OH ISession tap exclude");
        // TODO: Phase 2 - call native tap exclude update
    }

    /**
     * [BRIDGED] updateRequestedVisibleTypes -> OH ISession visible types (oneway)
     */
    @Override
    public void updateRequestedVisibleTypes(IWindow window, int requestedVisibleTypes,
            ImeTracker.Token statsToken) throws RemoteException {
        // statsToken (AOSP 17): IME request tracking for ImeTracker; the adapter
        // has no IME insets control, nothing to report against it.
        logBridged("updateRequestedVisibleTypes", "-> recorded per session (WindowState.setRequestedVisibleTypes)");
        // AOSP: WindowState.setRequestedVisibleTypes; the value feeds the next
        // layout (WindowLayout.computeFrames) and the insets policy.  Recorded
        // here; the frame is recomputed on the next relayout / relayoutAsync.
        // The statusBars / navigationBars bits also drive the OH system bars
        // (design 5.12): AOSP's InsetsPolicy lets the top fullscreen window
        // decide, OH's GetExpectImmersiveProperty does the same, so the request
        // is written to this window's SystemBarProperty and OH decides.
        WindowSessionRecord rec = mByWindow.get(window.asBinder());
        if (rec == null) return;
        if (AdapterLog.probeOn()) {
            adapter.activity.AppSchedulerBridge.probeLog(TAG + " [OH_WSA-bars-probe] updateRequestedVisibleTypes session="
                    + rec.sessionId + " 0x" + Integer.toHexString(rec.requestedVisibleTypes)
                    + " -> 0x" + Integer.toHexString(requestedVisibleTypes));
        }
        if (rec.requestedVisibleTypes != requestedVisibleTypes) {
            AdapterLog.d(TAG, "[OH_WSA] requestedVisibleTypes session=" + rec.sessionId
                    + " 0x" + Integer.toHexString(rec.requestedVisibleTypes)
                    + " -> 0x" + Integer.toHexString(requestedVisibleTypes));
            final int ime = android.view.WindowInsets.Type.ime();
            final boolean imeChanged = ((rec.requestedVisibleTypes ^ requestedVisibleTypes) & ime) != 0;
            rec.requestedVisibleTypes = requestedVisibleTypes;
            WindowManager.LayoutParams a = rec.lastAttrs;
            applySystemBarRequest(rec.sessionId, a == null ? -1 : a.type, requestedVisibleTypes, "update");
            // AOSP 17 (R-031): InputMethodManager.showSoftInput / hideSoftInput
            // now go through the InsetsController, so the ime() bit of this
            // report is the show / hide request WMS would forward to IMMS.
            if (imeChanged) {
                InputMethodManagerAdapter.getInstance().onImeRequestedVisibilityChanged(
                        window.asBinder(), (requestedVisibleTypes & ime) != 0);
            }
        }
    }

    /**
     * Main windows only (type 1..3): a sub-window / PopupWindow carrying the
     * default "all visible" request would otherwise undo the immersive state
     * its main window just asked for, since OH takes the property of the
     * topmost fullscreen window.  AOSP likewise does not let non-focusable
     * sub-windows steer the bars.
     */
    private void applySystemBarRequest(int sessionId, int windowType, int requestedVisibleTypes, String when) {
        if (!isMainAppWindow(windowType)) return;
        // Session system bars follow the task top; others keep their request
        // recorded for applyTaskTop (design 5.4).
        WindowSessionRecord rec = mBySession.get(sessionId);
        if (isTaskWindowNotTop(rec)) return;
        // r5k: When reusing a pre-connected main session (connected by OH-FgWatchdog
        // while Application.onCreate() was still running, before ActivityClientRecord
        // existed), apply the Activity's resolved manifest/runtime orientation now so
        // landscape games rotate cleanly instead of staying portrait.
        if ("add-reuse".equals(when) && rec != null && rec.activityToken != null) {
            int reusedOrient = resolveActivityOrientation(rec.activityToken);
            if (reusedOrient != android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED) {
                try {
                    int orc = nativeUpdateSessionOrientation(sessionId, reusedOrient);
                    AdapterLog.i(TAG, "[OH_WSA] orientation(add-reuse) session=" + sessionId
                            + " orientation=" + reusedOrient + " rc=" + orc);
                } catch (UnsatisfiedLinkError e) {
                    AdapterLog.e(TAG, "applySystemBarRequest(add-reuse orientation): native unavailable", e);
                }
            }
        }
        boolean status = (requestedVisibleTypes & android.view.WindowInsets.Type.statusBars()) != 0;
        boolean nav = (requestedVisibleTypes & android.view.WindowInsets.Type.navigationBars()) != 0;
        try {
            int rc = nativeSetSystemBarEnable(sessionId, status, nav);
            AdapterLog.i(TAG, "[OH_WSA] systemBars(" + when + ") session=" + sessionId
                    + " status=" + status + " nav=" + nav + " rc=" + rc);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "applySystemBarRequest: native unavailable", e);
        }
    }

    /**
     * OH pushed a new avoid area for this window (WindowCallbackBridge
     * .onUpdateAvoidArea): a system bar was hidden / shown, or its geometry
     * changed.  Rebuild the InsetsState and hand it to ViewRootImpl the way WMS
     * does on a bar visibility change -- IWindow.insetsControlChanged -- but
     * only when it differs from what this window last received here.
     */
    public void onOhAvoidAreaChanged(IWindow window) {
        if (window == null) return;
        WindowSessionRecord rec = mByWindow.get(window.asBinder());
        if (rec == null) return;
        try {
            InsetsState st = buildBarInsetsState(rec.sessionId, "avoid-area");
            String sig = insetsSignature(st);
            if (sig.equals(rec.lastPushedInsets)) return;
            rec.lastPushedInsets = sig;
            window.insetsControlChanged(st, new InsetsSourceControl.Array());
            AdapterLog.i(TAG, "[OH_WSA] avoid area changed -> insetsControlChanged session="
                    + rec.sessionId + " " + sig);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "onOhAvoidAreaChanged session=" + rec.sessionId + ": " + t);
        }
    }

    // ------------------------------------------------------------------
    // ime() insets (input_method_adapter_design_v2 5.7)
    // ------------------------------------------------------------------

    /**
     * Legacy WMS reported the keyboard/window overlap for this window
     * (WindowCallbackBridge.onUpdateOccupiedAreaChangeInfo), in the window's
     * LOCAL coordinates; a zero rect means the keyboard is gone.  Convert to
     * display coordinates with the window origin, record, and push the state.
     */
    public void setImeInsets(IWindow window, int x, int y, int width, int height) {
        if (window == null) return;
        WindowSessionRecord rec = mByWindow.get(window.asBinder());
        if (rec == null) {
            AdapterLog.w(TAG, "[OH_WSA-ime] occupied area for unknown window, dropped");
            return;
        }
        final boolean visible = width > 0 && height > 0;
        final int l = rec.frameX + x, t = rec.frameY + y;
        rec.imeRect = visible ? new int[] { l, t, l + width, t + height } : new int[] { 0, 0, 0, 0 };
        rec.imeVisible = visible;
        rec.imeKnown = true;
        pushImeInsets(window, rec, "occupied-area");
    }

    /**
     * The IME side says the keyboard left (hideSoftInput done, finishInput,
     * OH SendKeyboardStatus(HIDE), OnDetach): mark the ime() source hidden
     * without waiting for WMS's zero-rect pass, which follows and is then a
     * no-op.  Looked up by OH windowId (== session id).
     */
    public void setImeVisible(int sessionId, boolean visible) {
        WindowSessionRecord rec = mBySession.get(sessionId);
        if (rec == null || !rec.imeKnown || rec.imeVisible == visible) return;
        rec.imeVisible = visible;
        if (!visible) rec.imeRect = new int[] { 0, 0, 0, 0 };
        IWindow window = resolveWindow(rec);
        if (window == null) return;
        pushImeInsets(window, rec, visible ? "ime-show" : "ime-hide");
    }

    private IWindow resolveWindow(WindowSessionRecord rec) {
        if (rec.windowBinder instanceof IWindow) return (IWindow) rec.windowBinder;
        try {
            return IWindow.Stub.asInterface(rec.windowBinder);
        } catch (Throwable t) {
            return null;
        }
    }

    private void pushImeInsets(IWindow window, WindowSessionRecord rec, String why) {
        try {
            InsetsState st = buildBarInsetsState(rec.sessionId, "ime-" + why);
            String sig = insetsSignature(st);
            if (sig.equals(rec.lastPushedInsets)) return;
            rec.lastPushedInsets = sig;
            window.insetsControlChanged(st, new InsetsSourceControl.Array());
            AdapterLog.i(TAG, "[OH_WSA-ime-push] " + why + " -> insetsControlChanged session="
                    + rec.sessionId + " " + sig);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "[OH_WSA-ime-push] " + why + " failed session=" + rec.sessionId + ": " + t);
        }
    }

    /**
     * AOSP WMS applies an activity's visibility to every WindowState under its
     * ActivityRecord (DecorView, dialogs, PopupWindows) via
     * IWindow.dispatchAppVisibility.  LifecycleAdapter.setAppVisibility drives
     * the DecorView's window; this covers the rest: sub-windows attach with
     * attrs.token == the parent IWindow binder, dialogs share the activity
     * token.  A stopped activity's PopupWindow otherwise keeps laying itself
     * out (and rebuilding its TextureViews) on every insets change while
     * another activity is on top (2026-09-22, Toutiao feed player popup).
     */
    public static void propagateAppVisibility(IBinder activityToken, IBinder decorWindow, boolean visible) {
        WindowSessionAdapter self = sInstance;
        if (self == null || decorWindow == null) return;
        for (WindowSessionRecord rec : self.mByWindow.values()) {
            WindowManager.LayoutParams a = rec.lastAttrs;
            if (a == null || rec.windowBinder == decorWindow) continue;
            boolean subWindow = a.token == decorWindow;
            boolean sameActivity = activityToken != null && a.token == activityToken;
            if (!subWindow && !sameActivity) continue;
            // P2.4: a pending window becomes client-visible only once its OH
            // session exists (attachPendingWindows).
            if (self.isPending(rec.windowBinder)) continue;
            try {
                IWindow w = IWindow.Stub.asInterface(rec.windowBinder);
                if (w == null) continue;
                // AOSP 17 seqId: 0 under the legacy seq semantics (R-023).
                w.dispatchAppVisibility(visible, 0);
                AdapterLog.i(TAG, "[OH_WSA] appVisibility(" + visible + ") session=" + rec.sessionId
                        + " type=" + a.type + (subWindow ? " (sub-window)" : " (same activity)"));
            } catch (Throwable t) {
                AdapterLog.w(TAG, "propagateAppVisibility session=" + rec.sessionId + ": " + t);
            }
        }
    }

    private static String insetsSignature(InsetsState st) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < st.sourceSize(); i++) {
            InsetsSource src = st.sourceAt(i);
            sb.append(android.view.WindowInsets.Type.toString(src.getType()))
              .append(src.getFrame().toShortString()).append(src.isVisible() ? "v;" : "h;");
        }
        return sb.toString();
    }

    // ====================================================================
    // AOSP 17 additions, one explicit method each (Window_Lifecycle design 4.5)
    // ====================================================================

    /**
     * [DEFERRED] grantInputChannel - SurfaceControlViewHost embedded window.  No OH
     * input channel exists for embedded (windowless) hierarchies; returns null
     * (no channel granted).  Registered gap: embedded-window design.
     */
    @Override
    public InputChannel grantInputChannel(android.view.WindowInputChannelParams params)
            throws RemoteException {
        AdapterLog.deferred(TAG, "grantInputChannel - embedded window input not bridged -> no channel");
        return null;
    }

    /** [DEFERRED] updateInputChannel (oneway) - embedded window, see grantInputChannel. */
    @Override
    public void updateInputChannel(android.view.WindowInputChannelParams params)
            throws RemoteException {
        AdapterLog.deferred(TAG, "updateInputChannel - embedded window input not bridged");
    }

    /** [DEFERRED] grantEmbeddedWindowFocus - embedded window focus, see grantInputChannel. */
    @Override
    public void grantEmbeddedWindowFocus(IWindow window,
            android.window.InputTransferToken inputToken, boolean grantFocus)
            throws RemoteException {
        AdapterLog.deferred(TAG, "grantEmbeddedWindowFocus - embedded window focus not bridged");
    }

    /** [DEFERRED] setOnBackInvokedCallbackInfoToEmbedded - embedded window back callback. */
    @Override
    public void setOnBackInvokedCallbackInfoToEmbedded(
            android.window.InputTransferToken inputToken,
            OnBackInvokedCallbackInfo callbackInfo) throws RemoteException {
        AdapterLog.deferred(TAG, "setOnBackInvokedCallbackInfoToEmbedded - embedded window back not bridged");
    }

    /**
     * updateAnimatingTypes (oneway) - InsetsController reports which insets types
     * it is animating each time an insets animation starts or ends (IME, system
     * bars).  WMS feeds this into its own insets policy; the adapter's insets come
     * from OH avoid areas, so nothing here consumes it.  Accepted and logged.
     */
    @Override
    public void updateAnimatingTypes(IWindow window, int animatingTypes,
            ImeTracker.Token imeStatsToken) throws RemoteException {
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            WindowSessionRecord rec = mByWindow.get(window.asBinder());
            AdapterLog.d(TAG, "[OH_WSA] updateAnimatingTypes session="
                    + (rec == null ? -1 : rec.sessionId)
                    + " types=0x" + Integer.toHexString(animatingTypes));
        }
    }

    /**
     * notifyImeWindowVisibilityChangedFromClient - sent from an input-method
     * process (InputMethodService) when its IME window shows / hides.  WMS uses
     * it for the IME insets source; the adapter's IME insets come from the OH
     * avoid area (pushImeInsets), so it is accepted and logged.
     */
    @Override
    public void notifyImeWindowVisibilityChangedFromClient(IWindow window, boolean visible,
            ImeTracker.Token statsToken) throws RemoteException {
        WindowSessionRecord rec = mByWindow.get(window.asBinder());
        AdapterLog.i(TAG, "[OH_WSA] IME window visibility from client: session="
                + (rec == null ? -1 : rec.sessionId) + " visible=" + visible);
    }

    /**
     * [NO-EQUIV] moveFocusToAdjacentWindow - ViewRootImpl calls it only in
     * multi-window / freeform modes, which the adapter does not provide;
     * false = no adjacent window, the WMS answer for a fullscreen window.
     */
    @Override
    public boolean moveFocusToAdjacentWindow(IWindow fromWindow, int direction)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "moveFocusToAdjacentWindow - no multi-window -> no adjacent window");
        return false;
    }

    /**
     * [NO-EQUIV] reportDecorViewGestureInterceptionChanged - only Wear's DecorView
     * gesture detector sends it (DecorView mWearGestureInterceptionDetector).
     */
    @Override
    public void reportDecorViewGestureInterceptionChanged(IWindow window, boolean intercepted)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "reportDecorViewGestureInterceptionChanged - Wear only");
    }

    /**
     * relayout2 - client-created surface path, used by ViewRootImpl only when
     * use_client_surface is enabled.  This product disables it (R-023), so a
     * call here means the flag override did not take effect: fail loudly
     * instead of running a window without the adapter-owned surface.
     */
    @Override
    public int relayout2(IWindow window, WindowManager.LayoutParams attrs,
            int requestedWidth, int requestedHeight, int viewVisibility, int flags,
            int seq, int lastSyncSeqId, SurfaceControl surface,
            WindowRelayoutResult outRelayoutResult) throws RemoteException {
        AdapterLog.e(TAG, "relayout2 called: use_client_surface is not DISABLED (R-023)");
        throw new IllegalStateException(
                "relayout2: com.android.window.flags.use_client_surface must be DISABLED (R-023)");
    }

    /** relayoutAsync2 - same guard as relayout2. */
    @Override
    public void relayoutAsync2(IWindow window, WindowManager.LayoutParams attrs,
            int requestedWidth, int requestedHeight, int viewVisibility, int flags,
            int seq, int lastSyncSeqId, SurfaceControl surface) throws RemoteException {
        AdapterLog.e(TAG, "relayoutAsync2 called: use_client_surface is not DISABLED (R-023)");
        throw new IllegalStateException(
                "relayoutAsync2: com.android.window.flags.use_client_surface must be DISABLED (R-023)");
    }

    // ====================================================================
    // Category 9: Task / Window Movement
    // ====================================================================

    /**
     * [STUB] startMovingTask - OH task management differs
     */
    @Override
    public boolean startMovingTask(IWindow window, float startX, float startY)
            throws RemoteException {
        logStub("startMovingTask", "OH task movement not mapped");
        return false;
    }

    /**
     * [STUB] finishMovingTask - OH task management differs (oneway)
     */
    @Override
    public void finishMovingTask(IWindow window) throws RemoteException {
        logStub("finishMovingTask", "OH task movement not mapped");
    }

    // ====================================================================
    // Category 10: System Gesture and Keep-Clear Areas
    // ====================================================================

    /**
     * [STUB] reportSystemGestureExclusionChanged - OH gesture exclusion not mapped (oneway)
     */
    @Override
    public void reportSystemGestureExclusionChanged(IWindow window, List<Rect> exclusionRects)
            throws RemoteException {
        logStub("reportSystemGestureExclusionChanged", "OH gesture exclusion not mapped");
    }

    /**
     * [STUB] reportKeepClearAreasChanged - OH keep-clear areas not mapped (oneway)
     */
    @Override
    public void reportKeepClearAreasChanged(IWindow window, List<Rect> restricted,
            List<Rect> unrestricted) throws RemoteException {
        logStub("reportKeepClearAreasChanged", "OH keep-clear areas not mapped");
    }

    // ====================================================================
    // Category 11: Display Hash and Back Navigation
    // ====================================================================

    /**
     * [STUB] generateDisplayHash - no OH equivalent (oneway)
     */
    @Override
    public void generateDisplayHash(IWindow window, Rect boundsInWindow,
            String hashAlgorithm, RemoteCallback callback) throws RemoteException {
        logStub("generateDisplayHash", "no OH equivalent");
    }

    /**
     * [BRIDGED] setOnBackInvokedCallbackInfo -> OH back navigation (oneway)
     */
    @Override
    public void setOnBackInvokedCallbackInfo(IWindow window,
            OnBackInvokedCallbackInfo callbackInfo) throws RemoteException {
        logBridged("setOnBackInvokedCallbackInfo", "-> OH back navigation callback");
        // TODO: Phase 2 - call native back invocation registration
    }

    // ====================================================================
    // Category 12: Accessibility and Misc
    // ====================================================================

    /**
     * [DEFERRED] onRectangleOnScreenRequested (oneway) - in AOSP the request feeds
     * accessibility (magnification follows the rectangle); no OH accessibility
     * bridge exists, so it is dropped.  Registered gap.
     */
    @Override
    public void onRectangleOnScreenRequested(IBinder token, Rect rectangle, int source)
            throws RemoteException {
        AdapterLog.deferred(TAG, "onRectangleOnScreenRequested - no OH accessibility bridge -> dropped");
    }

    private static final class WindowIdImpl extends IWindowId.Stub {
        private final java.util.concurrent.CopyOnWriteArrayList<android.view.IWindowFocusObserver> mObservers =
                new java.util.concurrent.CopyOnWriteArrayList<>();
        private volatile boolean mFocused = true;
        private volatile boolean mRemoved = false;

        @Override
        public void registerFocusObserver(android.view.IWindowFocusObserver observer) {
            if (observer == null || mRemoved) return;
            IBinder target = observer.asBinder();
            for (android.view.IWindowFocusObserver existing : mObservers) {
                if (existing.asBinder() == target) return;
            }
            mObservers.add(observer);
        }

        @Override
        public void unregisterFocusObserver(android.view.IWindowFocusObserver observer) {
            if (observer == null) return;
            IBinder target = observer.asBinder();
            for (android.view.IWindowFocusObserver existing : mObservers) {
                if (existing.asBinder() == target) {
                    mObservers.remove(existing);
                }
            }
        }

        @Override
        public boolean isFocused() {
            return !mRemoved && mFocused;
        }

        void setFocused(boolean focused, IBinder windowToken) {
            if (mRemoved) return;
            boolean prev = mFocused;
            mFocused = focused;
            if (prev == focused || mObservers.isEmpty()) return;
            for (android.view.IWindowFocusObserver observer : mObservers) {
                try {
                    if (focused) {
                        observer.focusGained(windowToken);
                    } else {
                        observer.focusLost(windowToken);
                    }
                } catch (Throwable ignored) { }
            }
        }

        void onRemoved() {
            mRemoved = true;
            mFocused = false;
            mObservers.clear();
        }
    }

    /**
     * r6c (83ac0c1 parity): propagate window focus transitions latched by
     * WindowCallbackBridge to the window's WindowIdImpl & IWindowFocusObservers.
     */
    void notifyWindowIdFocusChanged(IBinder windowBinder, boolean focused) {
        if (windowBinder == null) return;
        WindowIdImpl wid = mWindowIds.get(windowBinder);
        if (wid != null) {
            wid.setFocused(focused, windowBinder);
        }
    }

    /**
     * r6c (RC-47/RC-52/RC-54/RC-72 + multi-activity BG->FG): record OH SceneBoard deactivation
     * on a main or in-process task session so relayout(VISIBLE) / applyTaskTop knows to resync
     * C++ OhSceneSessionClient::rec->visible before nativeShowWindow().
     */
    void onOhMainWindowDeactivated(IBinder windowBinder) {
        if (windowBinder == null) return;
        WindowSessionRecord rec = mByWindow.get(windowBinder);
        if (rec != null && rec.parentSessionId <= 0) {
            int ohSessionId = rec.taskSessionId > 0 ? rec.taskSessionId : rec.sessionId;
            if (ohSessionId > 0) {
                MainSessionForegroundResyncLogic.noteServerDeactivated(ohSessionId);
            }
        }
    }

    /**
     * r6c: Clear server-deactivated resync state when OH SceneBoard reports the main or task
     * window active again (e.g. after a same-token dialog dismisses without backgrounding).
     */
    void onOhMainWindowActivated(IBinder windowBinder) {
        if (windowBinder == null) return;
        WindowSessionRecord rec = mByWindow.get(windowBinder);
        if (rec != null && rec.parentSessionId <= 0) {
            int ohSessionId = rec.taskSessionId > 0 ? rec.taskSessionId : rec.sessionId;
            if (ohSessionId > 0) {
                MainSessionForegroundResyncLogic.noteClientShown(ohSessionId);
            }
        }
    }

    /**
     * r6c: True iff relayout(VISIBLE) must clear a stale C++ rec->visible=true cache via
     * nativeHideWindow before nativeShowWindow so ISession::Foreground() actually fires.
     */
    private static boolean shouldResyncForegroundBeforeShow(IBinder actToken,
            int sessionId, boolean wasDeferredHide) {
        boolean ohFg = false;
        if (actToken != null) {
            adapter.activity.AdapterTaskManager tasks =
                    adapter.activity.AdapterTaskManager.getInstance();
            ohFg = tasks != null && tasks.isOhForeground(actToken);
        }
        return MainSessionForegroundResyncLogic.needsHideBeforeShow(
                wasDeferredHide, sessionId, ohFg);
    }

    /**
     * [BRIDGED] getWindowId - stable per-window IWindowId token.
     * View.getWindowId() wraps this binder; androidx.transition.WindowIdApi18.equals()
     * relies on a non-null WindowId whose token equality matches window identity.
     * Returns null for un-added window tokens (83ac0c1 / AOSP WMS parity).
     */
    @Override
    public IWindowId getWindowId(IBinder window) throws RemoteException {
        if (window == null || !mByWindow.containsKey(window)) return null;
        return mWindowIds.computeIfAbsent(window, k -> new WindowIdImpl());
    }

    /**
     * [STUB] pokeDrawLock - OH does not use draw locks
     */
    @Override
    public void pokeDrawLock(IBinder window) throws RemoteException {
        logStub("pokeDrawLock", "OH does not use draw locks");
    }

    // ====================================================================
    // Helper Methods
    // ====================================================================

    /**
     * Logs a bridged method call with its OH target mapping.
     */
    private void logBridged(String method, String target) {
        AdapterLog.bridged(TAG, method + " " + target);
    }

    /**
     * Logs a stub method call with the reason it is not bridged.
     */
    private void logStub(String method, String reason) {
        AdapterLog.stub(TAG, method + " - " + reason);
    }

    /**
     * 2026-05-11 G2.14ak — resolve MATCH_PARENT / FILL_PARENT (-1) / WRAP_CONTENT
     * (-2) attrs.width|height to actual display pixels.
     *
     * Why this method exists at this architectural layer:
     *   - AOSP IWindowSession.addToDisplay carries `attrs.width = -1` over binder
     *     (server-side resolves; client never pre-resolves)
     *   - WindowSessionAdapter extends IWindowSession.Stub — IS the binder server
     *     in our adapter scope (no system_server WMS exists between us and OH)
     *   - OH IWindowManager::CreateWindow/AddWindow take rect IN, no out param for
     *     resolved rect (verified oh_window_manager_client.cpp lines 302-320 +
     *     OH 7.0.0.18 IWindowManager.h headers — no GetWindowRect(windowId,&) API)
     *
     * Data source = DisplayManagerGlobal → OH_DisplayMgrAdapter → OH NDM, which
     * already correctly returns 720×1280 on DAYU200 (per existing hilog
     * `OH_DisplayMgrAdapter getDisplayInfo(0) -> 720x1280@69Hz`).
     *
     * Baseline fallback uses DAYU200 (the project's only target board per
     * CLAUDE.md).  An earlier dayu210 hardcode (1080×2340) caused TextViews /
     * Buttons to render outside the HWC-composited 720×1280 visible region.
     */
    /** Current default-display rotation (Surface.ROTATION_*), 0 when unknown. */
    private static int currentDisplayRotation() {
        try {
            android.view.DisplayInfo info =
                    DisplayManagerAdapter.getInstance().getDisplayInfo(0);
            return info != null ? info.rotation : 0;
        } catch (Throwable t) {
            return 0;
        }
    }

    private static int[] getDefaultDisplaySize() {
        try {
            android.view.Display d = android.hardware.display.DisplayManagerGlobal
                    .getInstance()
                    .getRealDisplay(android.view.Display.DEFAULT_DISPLAY);
            if (d != null) {
                android.util.DisplayMetrics dm = new android.util.DisplayMetrics();
                d.getRealMetrics(dm);
                if (dm.widthPixels > 0 && dm.heightPixels > 0) {
                    return new int[]{dm.widthPixels, dm.heightPixels};
                }
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "getDefaultDisplaySize: DisplayManagerGlobal lookup failed,"
                    + " using DAYU200 baseline 720x1280", t);
        }
        // DAYU200 native resolution (per CLAUDE.md target hardware).
        return new int[]{720, 1280};
    }
}
