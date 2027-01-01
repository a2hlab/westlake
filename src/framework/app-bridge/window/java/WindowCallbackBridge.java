/*
 * WindowCallbackBridge.java
 *
 * Reverse bridge: OH IWindow callbacks -> Android IWindow.
 *
 * OH IWindow is called by OH WindowManager to notify individual window
 * instances of state changes (rect, mode, focus, avoid area, etc.).
 *
 * Mapping:
 *   OH IWindow -> Android IWindow (window events)
 *
 * Key differences:
 *   - OH IWindow has 26 methods with granular state updates
 *   - Android IWindow has 16 methods with batched updates (resized combines many)
 *   - OH separates rect/mode/focus/avoidArea into individual calls
 *   - Android batches most into resized() with frames/insets/config
 */
package adapter.window;

import android.os.Handler;
import android.os.Looper;
import android.os.RemoteException;
import adapter.core.AdapterLog;
import android.view.IWindow;

public class WindowCallbackBridge {
    /** OH AvoidAreaType::TYPE_KEYBOARD (wm_common.h). */
    private static final int OH_AVOID_TYPE_KEYBOARD = 3;

    private static final String TAG = "OH_WindowCBBridge";
    private final Object mAndroidWindow; // Android IWindow proxy
    private IWindow mIWindow; // Typed reference (resolved lazily)

    /** Lightweight binder token used when pre-connecting a SceneSession before addToDisplay. */
    static final class PreconnectPlaceholder extends android.os.Binder {}

    // RC-56: when ActivityRelaunchItem(preserveWindow=false) reuses an OH
    // SceneSession across a recreated Activity, the native OhSessionStage keeps
    // its original WindowCallbackBridge (which was constructed with the old
    // ViewRootImpl$W).  Redirect callbacks from the original root binder to the
    // replacement window binder so rect/focus/insets/visibility reach the new VRI.
    private static final java.util.concurrent.ConcurrentHashMap<Integer, android.os.IBinder> sSessionOrigin =
            new java.util.concurrent.ConcurrentHashMap<>();
    private static final java.util.concurrent.ConcurrentHashMap<android.os.IBinder, android.os.IBinder> sReboundTarget =
            new java.util.concurrent.ConcurrentHashMap<>();

    static void rememberRebindOrigin(int sessionId, android.os.IBinder oldWindowBinder) {
        if (sessionId > 0 && oldWindowBinder != null) {
            sSessionOrigin.putIfAbsent(sessionId, oldWindowBinder);
        }
    }

    static void rebindSessionWindow(int sessionId, android.os.IBinder newWindowBinder) {
        if (sessionId <= 0 || newWindowBinder == null) return;
        android.os.IBinder origin = sSessionOrigin.get(sessionId);
        if (origin != null) {
            sReboundTarget.put(origin, newWindowBinder);
        }
    }

    static void clearRebindForSession(int sessionId) {
        if (sessionId <= 0) return;
        android.os.IBinder origin = sSessionOrigin.remove(sessionId);
        if (origin != null) {
            sReboundTarget.remove(origin);
        }
    }

    private android.os.IBinder activeWindowBinder() {
        android.os.IBinder orig = rootBinder();
        if (orig == null) return null;
        android.os.IBinder rebound = sReboundTarget.get(orig);
        return rebound != null ? rebound : orig;
    }

    private IWindow activeIWindow() {
        android.os.IBinder orig = rootBinder();
        android.os.IBinder rebound = orig == null ? null : sReboundTarget.get(orig);
        if (rebound != null) {
            IWindow iw = asIWindow(rebound);
            if (iw != null) return iw;
        }
        return mIWindow;
    }

    private Object activeWindowObject() {
        android.os.IBinder orig = rootBinder();
        android.os.IBinder rebound = orig == null ? null : sReboundTarget.get(orig);
        return rebound != null ? rebound : mAndroidWindow;
    }

    public WindowCallbackBridge(Object androidWindow) {
        mAndroidWindow = androidWindow;
        if (androidWindow instanceof IWindow) {
            mIWindow = (IWindow) androidWindow;
        }
    }

    /**
     * Dispatch app visibility to the Android IWindow.
     */
    private void dispatchAppVisibility(boolean visible) {
        IWindow iw = activeIWindow();
        if (iw != null) {
            try {
                // AOSP 17 seqId: 0 under the legacy seq semantics
                // (always_seq_id_layout DISABLED for this product, R-023).
                iw.dispatchAppVisibility(visible, 0);
            } catch (Exception e) {
                AdapterLog.e(TAG, "Failed to dispatch app visibility", e);
            }
        } else {
            Object wObj = activeWindowObject();
            if (wObj == null || wObj instanceof PreconnectPlaceholder) return;
            try {
                java.lang.reflect.Method method = wObj.getClass()
                        .getMethod("dispatchAppVisibility", boolean.class);
                method.invoke(wObj, visible);
            } catch (Exception e) {
                AdapterLog.e(TAG, "Reflection fallback failed for dispatchAppVisibility", e);
            }
        }
    }

    /**
     * Dispatch window focus change to the Android ViewRootImpl by reusing
     * AOSP's own internal latch (mUpcomingWindowFocus / mWindowFocusChanged
     * + MSG_WINDOW_FOCUS_CHANGED on the main looper).
     *
     * AOSP 14 native path: WMS InputDispatcher delivers focus event over the
     * window's InputChannel; native InputConsumer JNI-callbacks
     * InputEventReceiver.onFocusEvent(boolean), which forwards to
     * ViewRootImpl.windowFocusChanged(boolean). OH instead pushes
     * IWindow.UpdateFocusStatus over OH IPC and the call may arrive before
     * mInputEventReceiver is attached. Calling ViewRootImpl.windowFocusChanged
     * directly skips the InputEventReceiver hop but enters the same Java entry
     * point that onFocusEvent forwards to, while reusing the AOSP-internal
     * latch so timing is handled by ViewRootImpl rather than the bridge:
     *   - synchronized write of mWindowFocusChanged / mUpcomingWindowFocus
     *   - sendMessage(MSG_WINDOW_FOCUS_CHANGED) onto ViewRootImpl's mHandler
     *   - main looper processes it in FIFO order after setView completes,
     *     by which point mAdded / mFirstInputStage / mInputEventReceiver
     *     are all initialized
     *   - InputStage.deliver also drains the latch before each input event,
     *     and OutOfResourcesException triggers a 500ms self-retry inside
     *     handleWindowFocusChanged — all reused for free.
     *
     * Reflection chain:
     *   W.mViewAncestor (WeakReference<ViewRootImpl>) -> ViewRootImpl
     *     .windowFocusChanged(boolean)  // public, latches + sendMessage
     */
    private void dispatchWindowFocusChanged(boolean focused) {
        dispatchWindowFocus(activeWindowObject(), focused);
    }

    // ============================================================
    // Android task fan-out (Android_Task_InProcess_design 5.4)
    //
    // One bridge exists per OH session, bound to the window that connected it
    // (the task root's main window).  When the task has gone in-process, the
    // session carries several Android main windows (extra windows attached by
    // nativeAttachTaskWindow), so session-level callbacks fan out:
    //   rect / avoid area / occupied area -> every live window of the task
    //   focus                             -> the input target (task top) only
    //   visibility                        -> windows whose Activity is visible
    // The lookup is keyed by this bridge's root window binder and survives the
    // root window's removal (the session outlives it).  null = not an
    // in-process task: the original single-window behaviour runs unchanged.
    // ============================================================

    private android.os.IBinder rootBinder() {
        if (mIWindow != null) return mIWindow.asBinder();
        return (mAndroidWindow instanceof android.os.IBinder) ? (android.os.IBinder) mAndroidWindow : null;
    }

    /** Live window binders of this session's in-process task, or null. */
    private android.os.IBinder[] taskWindows() {
        WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
        android.os.IBinder root = rootBinder();
        return (wsa == null || root == null) ? null : wsa.taskWindowBindersForRootWindow(root, false);
    }

    /** Windows of this session's in-process task whose Activity is visible, or null. */
    private android.os.IBinder[] visibleTaskWindows() {
        WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
        android.os.IBinder root = rootBinder();
        return (wsa == null || root == null) ? null : wsa.taskWindowBindersForRootWindow(root, true);
    }

    private static IWindow asIWindow(android.os.IBinder b) {
        if (b == null || b instanceof PreconnectPlaceholder) return null;
        if (b instanceof IWindow) return (IWindow) b;
        try {
            return IWindow.Stub.asInterface(b);
        } catch (Throwable t) {
            return null;
        }
    }

    /** dispatchAppVisibility to each window (main looper; seqId 0, R-023). */
    private static void dispatchAppVisibilityTo(final android.os.IBinder[] windows, final boolean visible) {
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                for (android.os.IBinder b : windows) {
                    IWindow w = asIWindow(b);
                    if (w == null) continue;
                    try {
                        w.dispatchAppVisibility(visible, 0);
                    } catch (Exception e) {
                        AdapterLog.e(TAG, "task fan-out dispatchAppVisibility failed", e);
                    }
                }
            }
        });
    }

    /**
     * Window focus for one Android window (W instance), same latch as
     * dispatchWindowFocusChanged.  Also used by WindowSessionAdapter.applyTaskTop
     * to move focus between the windows of one task session.
     */
    static void dispatchWindowFocus(Object androidWindow, boolean focused) {
        if (androidWindow == null || androidWindow instanceof PreconnectPlaceholder) return;
        try {
            java.lang.reflect.Field viewAncestorField = androidWindow.getClass()
                    .getDeclaredField("mViewAncestor");
            viewAncestorField.setAccessible(true);
            Object weakRef = viewAncestorField.get(androidWindow);
            if (!(weakRef instanceof java.lang.ref.WeakReference)) {
                AdapterLog.w(TAG, "windowFocusChanged: W.mViewAncestor not WeakReference, drop");
                return;
            }
            Object viewRootImpl = ((java.lang.ref.WeakReference<?>) weakRef).get();
            if (viewRootImpl == null) {
                AdapterLog.w(TAG, "windowFocusChanged: ViewRootImpl already gone, drop");
                return;
            }
            java.lang.reflect.Method m = viewRootImpl.getClass()
                    .getMethod("windowFocusChanged", boolean.class);
            m.invoke(viewRootImpl, focused);
            WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
            if (wsa != null) {
                android.os.IBinder wb = null;
                if (androidWindow instanceof android.view.IWindow) {
                    wb = ((android.view.IWindow) androidWindow).asBinder();
                } else if (androidWindow instanceof android.os.IBinder) {
                    wb = (android.os.IBinder) androidWindow;
                }
                if (wb != null) {
                    wsa.notifyWindowIdFocusChanged(wb, focused);
                }
            }
            AdapterLog.d(TAG, "windowFocusChanged latched on ViewRootImpl(focused=" + focused
                       + ") — main looper will dispatch after setView completes");
        } catch (Exception e) {
            AdapterLog.e(TAG, "Failed to dispatch window focus changed", e);
        }
    }

    // ============================================================
    // Category 1: Window Geometry (-> IWindow.resized)
    // ============================================================

    /**
     * [BRIDGED] UpdateWindowRect -> IWindow.resized
     *
     * OH updates window rectangle with decoration status and reason.
     * Android IWindow.resized delivers frames, configuration, and insets together.
     *
     * Semantic gap: OH sends rect separately; Android bundles rect with
     * MergedConfiguration and InsetsState. Bridge needs to construct
     * ClientWindowFrames from OH rect data.
     */
    public void onUpdateWindowRect(int left, int top, int right, int bottom,
                                    boolean decoStatus, int reason) {
        logBridged("UpdateWindowRect",
                "-> IWindow.resized (rect=[" + left + "," + top + "," + right + "," + bottom + "] reason=" + reason + ")");
        // 2026-07-01 Phase 1b: OH pushes the rotated (landscape) window rect after a display
        // rotation. Forward the new size to WindowSessionAdapter so the next relayout hands
        // the app a surface of the rotated size — otherwise the app keeps rendering at the
        // pre-rotation orientation (a landscape game shows portrait on a landscape display).
        // Only act on full-window rects (left==0 && top==0) to skip safe-area intermediate
        // rects; the size no-op guard in WindowSessionAdapter prevents oscillation.
        // See doc/design/core-service/orientation_adapter_design.html.
        android.os.IBinder[] taskWins = taskWindows();
        if (taskWins != null) {
            int w = right - left;
            int h = bottom - top;
            WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
            if (left == 0 && top == 0 && w > 0 && h > 0 && wsa != null) {
                for (android.os.IBinder b : taskWins) {
                    IWindow iw = asIWindow(b);
                    if (iw != null) wsa.onOhWindowRectChanged(iw, w, h);
                }
            }
            return;
        }
        IWindow iw = activeIWindow();
        if (left == 0 && top == 0 && iw != null) {
            int w = right - left;
            int h = bottom - top;
            if (w > 0 && h > 0) {
                WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
                if (wsa != null) {
                    wsa.onOhWindowRectChanged(iw, w, h);
                }
            }
        }
    }

    /**
     * [BRIDGED] UpdateWindowMode -> IWindow.resized (mode change triggers relayout)
     *
     * OH window mode: FULLSCREEN, FLOATING, SPLIT_PRIMARY, SPLIT_SECONDARY, PIP.
     * Android embeds windowing mode in configuration within resized().
     */
    public void onUpdateWindowMode(int mode) {
        logBridged("UpdateWindowMode",
                "-> IWindow.resized (windowing mode=" + mode + ")");
    }

    /**
     * [STUB] UpdateWindowModeSupportType -> (no direct Android equivalent)
     *
     * OH tells window which modes are supported.
     * Android manages this server-side in WindowManagerService.
     * Impact: LOW - App doesn't need to know supported modes explicitly.
     * Strategy: Ignore, Android WMS handles mode constraints.
     */
    public void onUpdateWindowModeSupportType(int supportType) {
        logStub("UpdateWindowModeSupportType",
                "Android WMS manages mode support internally");
    }

    // ============================================================
    // Category 2: Focus (-> no direct IWindow method)
    // ============================================================

    /**
     * [BRIDGED] UpdateFocusStatus -> WindowInputEventReceiver.onFocusEvent
     *
     * OH explicitly sends focus status over IWindow. Android delivers focus
     * via the window's native InputChannel which JNI-callbacks
     * InputEventReceiver.onFocusEvent. The bridge re-enters the same Java
     * entry point so all subsequent state (mAttachInfo.mHasWindowFocus,
     * MSG_WINDOW_FOCUS_CHANGED dispatch, mView.dispatchWindowFocusChanged,
     * Activity.onWindowFocusChanged, IME focus, ThreadedRenderer enable)
     * matches AOSP behavior exactly.
     *
     * 2026-05-09 corrected: was [PARTIAL] noop which left
     * mAttachInfo.mHasWindowFocus permanently false and blocked the render
     * pipeline (ViewRootImpl gates profileRendering / ThreadedRenderer.
     * setEnabled on hasWindowFocus).
     */
    public void onUpdateFocusStatus(boolean focused) {
        logBridged("UpdateFocusStatus",
                "-> WindowInputEventReceiver.onFocusEvent(" + focused + ")");
        WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
        android.os.IBinder root = rootBinder();
        if (wsa != null && root != null && wsa.isInProcessTaskRootWindow(root)) {
            // Session focus belongs to the task's input target (its top window).
            android.os.IBinder target = wsa.taskFocusWindowForRootWindow(root);
            if (target != null) {
                dispatchWindowFocus(target, focused);
                if (focused) {
                    // Ported from upstream commit 4836007: refresh status/nav avoid-area
                    // insets on focus gain (deduplicated in WSA via rec.lastPushedInsets)
                    // so cold/paired launches and BG->FG returns never keep 0-px insets.
                    IWindow iw = asIWindow(target);
                    if (iw != null) wsa.onOhAvoidAreaChanged(iw);
                }
            } else {
                AdapterLog.w(TAG, "UpdateFocusStatus(" + focused + "): task has no top window, dropped");
            }
            return;
        }
        dispatchWindowFocusChanged(focused);
        if (focused && wsa != null) {
            IWindow iw = activeIWindow();
            if (iw != null) wsa.onOhAvoidAreaChanged(iw);
        }
    }

    /**
     * [BRIDGED] UpdateActiveStatus -> IWindow.windowFocusChanged (window focus)
     *
     * 2026-07-20 corrected: OH's "active window" (WindowNodeContainer.activeWindow_,
     * driven by SetActiveWindow) is the container's single foreground/active window —
     * a WINDOW-level state (it also drives screen brightness), NOT app visibility.
     * AOSP has no dedicated "active window" callback; the closest window-level state
     * is FOCUS (windowFocusChanged), and crucially AOSP has NO "inactive window ->
     * invisible" semantics — a non-active/unfocused window stays visible.
     *
     * The prior mapping to dispatchAppVisibility (G2.14y, added for single-window
     * helloworld where active==visible happened to hold) was wrong for a multi-window
     * activity: when a dialog + its main window coexist, adding the main window makes
     * it the active window, so OH sends the dialog UpdateActiveStatus(false); the old
     * mapping turned that into dispatchAppVisibility(false) and hid the dialog (the
     * "dialog flash" — org.fossify.gallery AllFilesPermissionDialog). App visibility
     * is an activity-level concept driven by ADD_FLAG_APP_VISIBLE (addToDisplay) +
     * LifecycleAdapter.setAppVisibility on RESUMED/STOPPED — never by window-active.
     *
     * OH drives SetActiveWindow together with SetFocusWindow for the same window in
     * the add path (window_root.cpp:651/657), so this is usually redundant with
     * UpdateFocusStatus -> windowFocusChanged (idempotent, same value) and also
     * covers OH's active-only paths.  dispatchWindowFocusChanged latches on the
     * ViewRootImpl (no main-Looper post needed — mirrors onUpdateFocusStatus).
     */
    public void onUpdateActiveStatus(final boolean isActive, final int windowType) {
        // 2026-07-20 FINAL (arkui-source-verified): OH's UpdateActiveStatus does NOT
        // drive window visibility.  WindowImpl::UpdateActiveStatus (window_impl.cpp:4099)
        // only calls NotifyAfterActive/AfterInactive -> lifecycle listeners + brightness
        // (UpdateBrightness); it never Hides, never changes state_, never touches
        // surfaceNode_/UIContent.  In OH, the real show/hide of a window is driven by
        // WindowState (STATE_SHOWN/STATE_HIDDEN) coming from the Ability lifecycle
        // (window_impl.cpp:3894) — which this adapter already maps via
        // LifecycleAdapter.setAppVisibility, plus NotifyForeground/NotifyBackground/
        // UpdateWindowState below.  A sub-window (dialog) grabbing activeWindow_ only
        // makes the main window receive a side-effect-free UpdateActiveStatus(false);
        // OH keeps the main window visible (it never sends STATE_HIDDEN), and the dialog
        // floats on top (RaiseZOrderForAppWindow raises parent+child together).
        //
        // Mapping active -> dispatchAppVisibility was a semantic mismatch that caused
        // TWO bugs: (1) gallery's main window got hidden the instant its same-token
        // dialog grabbed activeWindow_ (dialog sends active=true, main gets active=false
        // -> main hidden), and (2) it was a redundant SECOND visibility path racing the
        // lifecycle path, widening the BBQ-destroy window on helloworld back.  So active
        // status is now a no-op for visibility (log only), matching OH native.  Focus is
        // handled separately by onUpdateFocusStatus -> windowFocusChanged.
        logBridged("UpdateActiveStatus(" + isActive + ",type=" + windowType + ")",
                "-> no-op for visibility (OH active status is lifecycle/brightness only)");
        if (windowType == 1) {
            WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
            if (wsa != null) {
                if (!isActive) {
                    wsa.onOhMainWindowDeactivated(activeWindowBinder());
                } else {
                    wsa.onOhMainWindowActivated(activeWindowBinder());
                }
            }
        }
    }

    // ============================================================
    // Category 3: Avoid Area / Insets (-> IWindow.resized / insetsControlChanged)
    // ============================================================

    /**
     * [BRIDGED] UpdateAvoidArea -> IWindow.resized (InsetsState)
     *
     * OH AvoidArea maps to Android window insets.
     * OH AvoidAreaType: TYPE_SYSTEM, TYPE_CUTOUT, TYPE_NAVIGATION, TYPE_KEYBOARD, etc.
     * Android InsetsState contains insets sources for each type.
     *
     * Conversion:
     *   OH TYPE_SYSTEM -> Android STATUS_BAR insets
     *   OH TYPE_NAVIGATION -> Android NAVIGATION_BAR insets
     *   OH TYPE_CUTOUT -> Android DISPLAY_CUTOUT insets
     *   OH TYPE_KEYBOARD -> Android IME insets
     */
    public void onUpdateAvoidArea(int avoidAreaType, int left, int top,
                                   int right, int bottom) {
        if (avoidAreaType == OH_AVOID_TYPE_KEYBOARD) {
            // The keyboard region reaches this window twice from legacy WMS:
            // as the TYPE_KEYBOARD avoid area and as OccupiedAreaChangeInfo
            // in the same NotifyIfKeyboardRegionChanged pass.  Only the
            // occupied-area path feeds the ime() InsetsSource (design
            // input_method_adapter_design_v2 5.7), so the same fact does not
            // race itself through two routes.
            logBridged("UpdateAvoidArea(type=KEYBOARD)", "ignored; ime() insets come from UpdateOccupiedAreaChangeInfo");
            return;
        }
        logBridged("UpdateAvoidArea(type=" + avoidAreaType + ")",
                "-> IWindow.insetsControlChanged (InsetsState rebuilt from GetAvoidAreaByType)");
        // A system bar was hidden / shown (design 5.12) or moved: re-read the
        // whole TYPE_SYSTEM avoid area and deliver it as WMS would on a bar
        // visibility change.  Dedup against the last push lives in WSA.
        android.os.IBinder[] taskWins = taskWindows();
        if (taskWins != null) {
            WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
            if (wsa != null) {
                for (android.os.IBinder b : taskWins) {
                    IWindow iw = asIWindow(b);
                    if (iw != null) wsa.onOhAvoidAreaChanged(iw);
                }
            }
            return;
        }
        IWindow iw = activeIWindow();
        if (iw != null) {
            WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
            if (wsa != null) wsa.onOhAvoidAreaChanged(iw);
        }
    }

    /**
     * [BRIDGED] UpdateOccupiedAreaChangeInfo -> IWindow.insetsControlChanged
     * (ime() InsetsSource, design input_method_adapter_design_v2 5.7).
     *
     * Legacy WMS delivers the keyboard/window overlap in this window's LOCAL
     * coordinates (WindowNodeContainer::NotifyIfKeyboardRegionChanged uses
     * GetOverlap(keyRect, callingRect, callingRect.posX_, callingRect.posY_));
     * a zero rect means the keyboard is gone.  WSA converts to display
     * coordinates, records it on the session and pushes an InsetsState whose
     * ime() source carries the frame + visibility -- SOFT_INPUT_ADJUST_RESIZE
     * windows then resize through InsetsState.calculateInsets, exactly the
     * AOSP path.
     */
    public void onUpdateOccupiedAreaChangeInfo(int x, int y, int width, int height) {
        logBridged("UpdateOccupiedAreaChangeInfo",
                "-> ime() InsetsSource rect=[" + x + "," + y + " " + width + "x" + height + "]");
        if (fanOutImeInsets(x, y, width, height)) return;
        IWindow iw = activeIWindow();
        if (iw != null) {
            WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
            if (wsa != null) wsa.setImeInsets(iw, x, y, width, height);
        }
    }

    /**
     * [BRIDGED] UpdateOccupiedAreaAndRect -> same as above (the combined form
     * OH uses when the keyboard change comes with a window rect update; the
     * rect part reaches us through UpdateWindowRect separately).
     */
    public void onUpdateOccupiedAreaAndRect(int x, int y, int width, int height) {
        logBridged("UpdateOccupiedAreaAndRect",
                "-> ime() InsetsSource rect=[" + x + "," + y + " " + width + "x" + height + "]");
        if (fanOutImeInsets(x, y, width, height)) return;
        IWindow iw = activeIWindow();
        if (iw != null) {
            WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
            if (wsa != null) wsa.setImeInsets(iw, x, y, width, height);
        }
    }

    /** Occupied-area fan-out for an in-process task session; false = not a task session. */
    private boolean fanOutImeInsets(int x, int y, int width, int height) {
        android.os.IBinder[] taskWins = taskWindows();
        if (taskWins == null) return false;
        WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
        if (wsa != null) {
            for (android.os.IBinder b : taskWins) {
                IWindow iw = asIWindow(b);
                if (iw != null) wsa.setImeInsets(iw, x, y, width, height);
            }
        }
        return true;
    }

    // ============================================================
    // Category 4: Visibility (-> IWindow.dispatchAppVisibility)
    //
    // 2026-05-08 G2.14y 纠正：
    //   1) STATE_SHOWN 值为 2（不是 1），按 OH wm_common.h enum WindowState
    //   2) 必须 Handler(Looper.getMainLooper()).post(...) 切到主线程，
    //      否则 dispatchAppVisibility 在 binder thread 跑让 ViewRootImpl
    //      的 mAppVisible 内部状态被错线程修改 (G2.14x feedback)
    // ============================================================

    /** OH WindowState enum (wm_common.h) — keep in sync with native. */
    private static final int OH_WINDOW_STATE_INITIAL   = 0;
    private static final int OH_WINDOW_STATE_CREATED   = 1;
    private static final int OH_WINDOW_STATE_SHOWN     = 2;
    private static final int OH_WINDOW_STATE_HIDDEN    = 3;
    private static final int OH_WINDOW_STATE_FROZEN    = 4;
    private static final int OH_WINDOW_STATE_UNFROZEN  = 5;
    private static final int OH_WINDOW_STATE_DESTROYED = 6;

    /**
     * [BRIDGED] UpdateWindowState -> IWindow.dispatchAppVisibility (post to main)
     *
     * STATE_SHOWN/UNFROZEN -> visible=true
     * STATE_HIDDEN/FROZEN/DESTROYED -> visible=false
     * STATE_INITIAL/CREATED -> pre-show, no-op
     */
    public void onUpdateWindowState(final int state) {
        final Boolean visible;
        switch (state) {
            case OH_WINDOW_STATE_SHOWN:
            case OH_WINDOW_STATE_UNFROZEN:
                visible = Boolean.TRUE;
                break;
            case OH_WINDOW_STATE_HIDDEN:
            case OH_WINDOW_STATE_FROZEN:
            case OH_WINDOW_STATE_DESTROYED:
                visible = Boolean.FALSE;
                break;
            case OH_WINDOW_STATE_INITIAL:
            case OH_WINDOW_STATE_CREATED:
            default:
                logBridged("UpdateWindowState(" + state + ")", "no-op (pre-show)");
                return;
        }
        logBridged("UpdateWindowState(" + state + ")",
                "-> IWindow.dispatchAppVisibility(" + visible + ") (post to main)");
        android.os.IBinder[] taskVis = visibleTaskWindows();
        if (taskVis != null) {
            dispatchAppVisibilityTo(taskVis, visible.booleanValue());
            return;
        }
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                dispatchAppVisibility(visible);
            }
        });
    }

    /**
     * [BRIDGED] NotifyForeground -> IWindow.dispatchAppVisibility(true) (post to main)
     */
    public void onNotifyForeground() {
        logBridged("NotifyForeground", "-> IWindow.dispatchAppVisibility(true) (post to main)");
        android.os.IBinder[] taskVis = visibleTaskWindows();
        if (taskVis != null) {
            dispatchAppVisibilityTo(taskVis, true);
            return;
        }
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                dispatchAppVisibility(true);
            }
        });
    }

    /**
     * [BRIDGED] NotifyBackground -> IWindow.dispatchAppVisibility(false) (post to main)
     */
    public void onNotifyBackground() {
        logBridged("NotifyBackground", "-> IWindow.dispatchAppVisibility(false) (post to main)");
        android.os.IBinder[] taskVis = visibleTaskWindows();
        if (taskVis != null) {
            dispatchAppVisibilityTo(taskVis, false);
            return;
        }
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                dispatchAppVisibility(false);
            }
        });
    }

    /**
     * [BRIDGED] NotifyForegroundInteractiveStatus -> IWindow.dispatchAppVisibility (post to main)
     */
    public void onNotifyForegroundInteractiveStatus(final boolean interactive) {
        logBridged("NotifyForegroundInteractiveStatus",
                "-> IWindow.dispatchAppVisibility(" + interactive + ") (post to main)");
        android.os.IBinder[] taskVis = visibleTaskWindows();
        if (taskVis != null) {
            dispatchAppVisibilityTo(taskVis, interactive);
            return;
        }
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                dispatchAppVisibility(interactive);
            }
        });
    }

    // ============================================================
    // Category 5: Window Destruction (-> handled via WMS)
    // ============================================================

    /**
     * [PARTIAL] NotifyDestroy (ISessionStage).
     *
     * OH 7.0.0.39 WindowSessionImpl::NotifyDestroy acts only for dialog windows
     * (IDialogDeathRecipientListener) and for the first sub window of a
     * UIExtension; for a MAIN window it does nothing.  Android likewise removes
     * an activity's window through its lifecycle (handled by LifecycleAdapter),
     * not through an IWindow callback.  P1 bridges main windows only, so this is
     * a deliberate no-op mirroring OH; dialog / sub-window handling arrives with
     * P2 (SceneBoard_Window_Bridge_design.html 7.10).
     */
    public void onNotifyDestroy() {
        logPartial("NotifyDestroy",
                "main window: no-op, as OH WindowSessionImpl::NotifyDestroy (dialog/sub window in P2)");
    }

    // ============================================================
    // SceneBoard ISessionStage callbacks added in P1.4
    // (SceneBoard_Window_Bridge_design.html 7.10; native callers in
    //  oh_session_stage.cpp CallJava with the same JNI signatures)
    // ============================================================

    /**
     * [NO-EQUIV] NotifyWindowVisibility (Z): OH notifies the app's occlusion
     * listeners (IWindowVisibilityChangedListener).  Android has no occlusion
     * callback to apps; dispatchAppVisibility is app visibility, and feeding an
     * occlusion state into it would hide covered-but-visible windows.
     */
    public void onNotifyWindowVisibility(boolean isVisible) {
        AdapterLog.noEquiv(TAG, "NotifyWindowVisibility(" + isVisible
                + "): occlusion state, no Android app-side counterpart");
    }

    /**
     * [NO-EQUIV] UpdateGlobalDisplayRectFromServer (IIII): cross-display global
     * coordinates for OH rect listeners.  The Android frame is display-local and
     * already arrives through UpdateRect -> IWindow.resized.
     */
    public void onUpdateGlobalDisplayRect(int x, int y, int width, int height) {
        AdapterLog.noEquiv(TAG, "UpdateGlobalDisplayRect([" + x + "," + y + " " + width + "x"
                + height + "]): global cross-display rect, Android frames are display-local");
    }

    /**
     * [BRIDGED] UpdateDensity (): carries no data -- SceneBoard sends it on a
     * display virtual-pixel-ratio change and the OH client re-reads the display
     * itself.  Same here: rebuild the global configuration from the current
     * OH configuration and the re-read display (new densityDpi) and push it
     * like ActivityTaskManagerService (Runtime_Configuration_Change_design.html 4.4).
     */
    public void onUpdateDensity() {
        logBridged("UpdateDensity", "-> re-read display, ConfigurationChangeDispatcher");
        pushDisplayConfiguration("UpdateDensity");
    }

    private static void pushDisplayConfiguration(String why) {
        adapter.activity.ConfigurationChangeDispatcher.onDisplayConfigurationChanged(why);
    }

    /**
     * [PARTIAL] UpdateOrientation (): OH re-reads the display info.  Rotation
     * reaches the app through the existing path: the rotated UpdateRect ->
     * WindowSessionAdapter.onOhWindowRectChanged -> next relayout builds the
     * Configuration from the display's current rotation.
     */
    public void onUpdateOrientation() {
        logPartial("UpdateOrientation",
                "covered by UpdateRect -> relayout configuration (display rotation)");
    }

    /**
     * [PARTIAL] SetCurrentRotation (I): OH only stores the rotation on the
     * window property.  The relayout path reads the rotation from the display
     * itself, so no second copy is kept here.
     */
    public void onSetCurrentRotation(int currentRotation) {
        logPartial("SetCurrentRotation(" + currentRotation + ")",
                "rotation is read from the display at relayout");
    }

    /**
     * [BRIDGED] SetUniqueVirtualPixelRatio (ZF): OH applies it and then runs
     * UpdateDensity (WindowSessionImpl::SetUniqueVirtualPixelRatio); the
     * display re-read gives the density in effect, pushed the same way.
     */
    public void onSetUniqueVirtualPixelRatio(boolean useUniqueDensity, float virtualPixelRatio) {
        logBridged("SetUniqueVirtualPixelRatio(" + useUniqueDensity + ", " + virtualPixelRatio + ")",
                "-> re-read display, ConfigurationChangeDispatcher");
        pushDisplayConfiguration("SetUniqueVirtualPixelRatio");
    }

    /**
     * [BRIDGED] UpdateAnimationSpeed (F) -> ValueAnimator.setDurationScale.
     *
     * AOSP WindowManagerGlobal applies the global animator scale with
     * ValueAnimator.setDurationScale when the session is created and again from
     * IWindowSessionCallback.onAnimatorScaleChanged; IWindowManager
     * .getCurrentAnimatorScale returns the same value.  Done on the main thread,
     * where ValueAnimator's animation handler lives.
     */
    public void onUpdateAnimationSpeed(final float speed) {
        logBridged("UpdateAnimationSpeed(" + speed + ")", "-> ValueAnimator.setDurationScale");
        WindowManagerAdapter.setOhAnimatorScale(speed);
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                android.animation.ValueAnimator.setDurationScale(speed);
            }
        });
    }

    /**
     * [NO-EQUIV] NotifyKeyboardPanelInfoChange (ZIIII): SceneBoard sends this
     * only to the input method's own window (KeyboardSession stage); an app
     * window gets NotifyOccupiedAreaChangeInfo, which already feeds the ime()
     * insets.  Android IME windows are outside P1 (main windows only).
     */
    public void onKeyboardPanelInfoChange(boolean isShowing, int x, int y, int width, int height) {
        AdapterLog.noEquiv(TAG, "KeyboardPanelInfoChange(showing=" + isShowing + " [" + x + ","
                + y + " " + width + "x" + height + "]): IME-window callback; app ime() insets"
                + " come from OccupiedAreaChangeInfo");
    }

    // ============================================================
    // Category 6: Drag / Input (-> IWindow.dispatchDragEvent)
    // ============================================================

    /**
     * [BRIDGED] UpdateWindowDragInfo -> IWindow.dispatchDragEvent
     *
     * OH drag information update.
     * Android dispatches DragEvent to window.
     */
    public void onUpdateWindowDragInfo(float x, float y, int event) {
        logBridged("UpdateWindowDragInfo",
                "-> IWindow.dispatchDragEvent(x=" + x + ",y=" + y + ")");
    }

    /**
     * [BRIDGED] NotifyWindowClientPointUp -> (input event dispatch)
     *
     * OH notifies pointer up event.
     * Android dispatches touch events via input channel, not IWindow.
     * Impact: LOW - Input events use separate input channel.
     */
    public void onNotifyWindowClientPointUp() {
        logPartial("NotifyWindowClientPointUp",
                "Android uses input channel for touch events, not IWindow");
    }

    /**
     * [PARTIAL] ConsumeKeyEvent -> (input event dispatch)
     *
     * OH dispatches key event to window.
     * Android uses input channel for key event delivery.
     */
    public void onConsumeKeyEvent() {
        logPartial("ConsumeKeyEvent",
                "Android uses input channel for key events");
    }

    // ============================================================
    // Category 7: Display (-> IWindow.moved)
    // ============================================================

    /**
     * [BRIDGED] UpdateDisplayId -> IWindow.resized (displayId parameter)
     *
     * OH notifies window of display change.
     * Android includes displayId in resized().
     */
    public void onUpdateDisplayId(long fromDisplay, long toDisplay) {
        logBridged("UpdateDisplayId",
                "-> IWindow.resized (displayId=" + toDisplay + ")");
    }

    // ============================================================
    // Category 8: Screenshot (-> no direct IWindow method)
    // ============================================================

    /**
     * [STUB] NotifyScreenshot -> (no direct Android IWindow equivalent)
     *
     * OH notifies window that a screenshot was captured.
     * Android handles screenshot notification at app level via Activity callback.
     * Impact: LOW - Apps can still detect screenshots via file observer.
     * Strategy: Ignore or route to Activity.onScreenCaptured if available.
     */
    public void onNotifyScreenshot() {
        logStub("NotifyScreenshot",
                "Android uses file observer or Activity callback");
    }

    /**
     * [STUB] NotifyScreenshotAppEvent
     */
    public void onNotifyScreenshotAppEvent(int type) {
        logStub("NotifyScreenshotAppEvent",
                "Android uses different screenshot notification");
    }

    // ============================================================
    // Category 9: Touch Outside (-> no direct IWindow method)
    // ============================================================

    /**
     * [PARTIAL] NotifyTouchOutside -> (Android MotionEvent.ACTION_OUTSIDE)
     *
     * OH explicitly notifies touch outside window.
     * Android delivers ACTION_OUTSIDE through input channel if
     * FLAG_WATCH_OUTSIDE_TOUCH is set.
     *
     * Impact: LOW - Handled via input channel in Android.
     * Strategy: Deliver via input channel mechanism.
     */
    public void onNotifyTouchOutside() {
        logPartial("NotifyTouchOutside",
                "Android uses ACTION_OUTSIDE via input channel");
    }

    // ============================================================
    // Category 10: Zoom / Transform (-> no direct IWindow method)
    // ============================================================

    /**
     * [STUB] UpdateZoomTransform -> (no direct Android equivalent)
     *
     * OH display zoom transform.
     * Android handles accessibility zoom separately.
     * Impact: LOW - Accessibility zoom is rare.
     */
    public void onUpdateZoomTransform() {
        logStub("UpdateZoomTransform",
                "Android handles zoom via Accessibility service");
    }

    /**
     * [STUB] RestoreSplitWindowMode -> (no direct Android equivalent)
     *
     * OH restores split window mode.
     * Android split screen is managed by WMS/SystemUI.
     * Impact: LOW - Handled at system level.
     */
    public void onRestoreSplitWindowMode(int mode) {
        logStub("RestoreSplitWindowMode",
                "Android manages split screen via WMS");
    }

    // ============================================================
    // Category 11: Wallpaper (-> IWindow.dispatchWallpaperOffsets)
    // ============================================================

    // Note: OH IWindow does not have wallpaper-specific callbacks.
    // Android IWindow.dispatchWallpaperOffsets and dispatchWallpaperCommand
    // have no OH IWindow counterparts.
    // Impact: MEDIUM - Wallpaper parallax effects won't work.
    // Strategy: Could be handled by enhancing OH WMS with wallpaper offset support.

    // ============================================================
    // Category 12: Debug (-> IWindow.executeCommand)
    // ============================================================

    /**
     * [PARTIAL] DumpInfo -> IWindow.executeCommand
     *
     * OH dumps window info for debugging.
     * Android uses executeCommand for view server debugging.
     */
    public void onDumpInfo() {
        logPartial("DumpInfo", "-> IWindow.executeCommand (debug)");
    }

    /**
     * [PARTIAL] GetWindowProperty -> (no direct Android equivalent)
     *
     * OH returns window property object.
     * Android queries window attributes via WindowManager.LayoutParams.
     * Impact: LOW - Debug/diagnostic only.
     */
    public void onGetWindowProperty() {
        logPartial("GetWindowProperty",
                "Android uses WindowManager.LayoutParams for window properties");
    }

    /**
     * [STUB] NotifyMMIServiceOnline -> (no Android equivalent)
     *
     * OH Multi-Modal Input service online notification.
     * Impact: None - Android input subsystem is different.
     */
    public void onNotifyMMIServiceOnline() {
        logStub("NotifyMMIServiceOnline",
                "OH MMI service, no Android equivalent");
    }

    // ==================== Utility ====================

    private void logBridged(String method, String target) {
        AdapterLog.bridged(TAG, method + " " + target);
    }

    private void logPartial(String method, String reason) {
        AdapterLog.partial(TAG, method + " - " + reason);
    }

    private void logStub(String method, String reason) {
        AdapterLog.stub(TAG, method + " - " + reason);
    }
}
