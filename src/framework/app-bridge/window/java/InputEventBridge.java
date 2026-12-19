/*
 * InputEventBridge.java
 *
 * Bridges OH input events to Android InputChannel.
 *
 * When OH's MMI framework delivers touch/key events to an adapter window,
 * this class receives them (via JNI from the native layer) and publishes
 * them to the Android InputChannel's server end. ViewRootImpl's
 * WindowInputEventReceiver reads from the client end, completing the pipeline:
 *
 *   OH MMI -> OH Input Channel fd -> Native InputEventBridge
 *   -> InputPublisher -> Android InputChannel (server)
 *   -> Android InputChannel (client) -> ViewRootImpl -> View hierarchy
 */
package adapter.window;

import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import adapter.core.AdapterLog;
import android.view.InputChannel;
import android.view.InputEvent;
import android.view.InputEventReceiver;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

public class InputEventBridge {

    private static final String TAG = "OH_InputEventBridge";
    private static volatile InputEventBridge sInstance;

    // Maps window token -> session ID for input routing
    private final Map<IBinder, Integer> mWindowSessionMap = new ConcurrentHashMap<>();

    // Maps session ID -> server-side InputChannel
    private final Map<Integer, InputChannel> mServerChannels = new ConcurrentHashMap<>();
    /**
     * Session ids whose server channel is registered with the native
     * publisher.  Registering hands the native channel over (the Java object is
     * empty afterwards), so a channel is registered exactly once, under the id
     * that routes it (P2.4: a pending window's channel waits for its real id).
     */
    private final java.util.Set<Integer> mNativeRegistered = ConcurrentHashMap.newKeySet();

    // Lazily-initialized handler bound to the main looper, used to post
    // InputEventReceiver.dispatchInputEvent calls onto the UI thread. See
    // dispatchOnMainThread below for full rationale.
    private static volatile Handler sMainHandler;

    private static Handler getMainHandler() {
        if (sMainHandler == null) {
            synchronized (InputEventBridge.class) {
                if (sMainHandler == null) {
                    sMainHandler = new Handler(Looper.getMainLooper());
                }
            }
        }
        return sMainHandler;
    }

    // Cached reflection handle for InputEventReceiver.dispatchInputEvent(int, InputEvent),
    // which is declared private — direct Java invocation would fail with
    // IllegalAccessException, so we use setAccessible(true) once at first use.
    // (Native JNI bypasses Java access control and could call it directly, but
    // we want to keep the post-to-main-looper logic on the Java side where
    // Handler/Looper/Runnable are first-class — JNI roundtripping a Runnable
    // back into native is heavier than this one-time reflection setup.)
    private static volatile java.lang.reflect.Method sDispatchMethod;

    private static java.lang.reflect.Method resolveDispatchMethod() {
        java.lang.reflect.Method m = sDispatchMethod;
        if (m == null) {
            synchronized (InputEventBridge.class) {
                m = sDispatchMethod;
                if (m == null) {
                    try {
                        m = InputEventReceiver.class.getDeclaredMethod(
                                "dispatchInputEvent", int.class, InputEvent.class);
                        m.setAccessible(true);
                        sDispatchMethod = m;
                    } catch (Throwable t) {
                        AdapterLog.e(TAG, "resolveDispatchMethod failed: " + t);
                    }
                }
            }
        }
        return m;
    }

    /**
     * Post an InputEventReceiver.dispatchInputEvent invocation onto the main
     * Looper thread.
     *
     * Called from native (android_view_InputEventReceiver.cpp's
     * dispatchMotionFromWorker) after a MotionEvent has been constructed in
     * the InputChannel-polling worker thread.  Worker-thread invocation is NOT
     * safe: ViewRootImpl.enqueueInputEvent runs with processImmediately=true,
     * synchronously dispatching the event through View.dispatchPointerEvent on
     * the calling thread.  Material Theme Buttons use RippleDrawable as
     * background; pressed-state transition calls
     * RippleDrawable.onStateChange -> setBackgroundActive ->
     * exitPatternedBackgroundAnimation -> ValueAnimator.cancel, which enforces
     * Looper-thread-only via "Animators may only be run on Looper threads"
     * AndroidRuntimeException.  Posting via this helper ensures the entire
     * dispatch chain runs on the main looper, matching AOSP's native model
     * where InputEventReceiver registers its fd via Looper.addFd and so
     * dispatchInputEvent is naturally invoked on the main thread.
     *
     * Pattern matches existing adapter Java helpers in WindowCallbackBridge,
     * LifecycleAdapter, AppSchedulerBridge etc. that post OH-callback-thread
     * work back onto the main looper.
     */
    public static void dispatchOnMainThread(final InputEventReceiver receiver,
                                            final int seq,
                                            final InputEvent event) {
        if (receiver == null || event == null) {
            return;
        }
        final java.lang.reflect.Method m = resolveDispatchMethod();
        if (m == null) {
            AdapterLog.w(TAG, "dispatchOnMainThread: dispatchInputEvent method not resolved, dropping event");
            return;
        }
        Handler h = getMainHandler();
        // Fast path: already on main thread (defensive — current native path
        // always calls from worker, but stays correct if invoked from main).
        if (Looper.myLooper() == h.getLooper()) {
            try {
                // 2026-06-01 [KEY-RT] back-key blocker probe — see runMainThreadDispatch.
                runMainThreadDispatch(m, receiver, seq, event, "inline");
            } catch (Throwable t) {
                AdapterLog.w(TAG, "dispatchOnMainThread inline: " + t);
            }
            return;
        }
        h.post(new Runnable() {
            @Override
            public void run() {
                try {
                    runMainThreadDispatch(m, receiver, seq, event, "post");
                } catch (Throwable t) {
                    AdapterLog.w(TAG, "dispatchOnMainThread post: " + t);
                }
            }
        });
    }

    /**
     * 2026-06-01 [KEY-RT] back-key blocker probe.
     *
     * WindowInputEventReceiver.onInputEvent → enqueueInputEvent(processImmediately
     * =true) runs the ENTIRE ViewRootImpl key input-stage pipeline (up to
     * Activity.onKeyUp/onBackPressed) SYNCHRONOUSLY inside this single
     * dispatchInputEvent invocation.  The pair of before/after logs therefore
     * brackets the whole synchronous dispatch and splits the failure space:
     *   - "before" with no "after"  → invoke threw/hung inside VRI dispatch
     *   - both logged, app unaffected → key traversed VRI but onBackPressed
     *     conditions not met (back-tracking / a stage consumed it)
     *   - neither logged            → this Runnable never ran (wrong looper /
     *     dead Handler) → drop is on the adapter post side, before VRI
     * KeyEvents get full detail; MotionEvents a one-word tag to avoid flooding.
     * Log-only; no behavioral change.  Remove once the drop point is localized.
     */
    private static void runMainThreadDispatch(java.lang.reflect.Method m,
                                              InputEventReceiver receiver,
                                              int seq, InputEvent event,
                                              String via) throws Exception {
        boolean isKey = event instanceof android.view.KeyEvent;
        String desc;
        if (isKey) {
            android.view.KeyEvent k = (android.view.KeyEvent) event;
            desc = "Key action=" + k.getAction() + " keyCode=" + k.getKeyCode()
                    + " repeat=" + k.getRepeatCount() + " flags=0x"
                    + Integer.toHexString(k.getFlags()) + " src=0x"
                    + Integer.toHexString(k.getSource());
        } else {
            desc = "Motion";
        }
        if (isKey) {
            AdapterLog.i(TAG, "[KEY-RT] before invoke: " + desc + " seq=" + seq
                    + " onThread=" + Thread.currentThread().getName()
                    + " isMainLooper=" + (Looper.myLooper() == Looper.getMainLooper())
                    + " via=" + via);
        }
        m.invoke(receiver, Integer.valueOf(seq), event);
        if (isKey) {
            AdapterLog.i(TAG, "[KEY-RT] after invoke (synchronous dispatch complete): "
                    + desc + " seq=" + seq);
        }
    }

    public static InputEventBridge getInstance() {
        if (sInstance == null) {
            synchronized (InputEventBridge.class) {
                if (sInstance == null) {
                    sInstance = new InputEventBridge();
                }
            }
        }
        return sInstance;
    }

    private InputEventBridge() {
    }

    /**
     * Create an InputChannel pair for a window.
     * Returns the client-side InputChannel (for ViewRootImpl).
     * The server-side channel is retained and registered with the native layer.
     *
     * @param windowToken Android IWindow binder token
     * @param sessionId   OH window session ID
     * @param windowName  Window name for debugging
     * @return Client-side InputChannel to be given to ViewRootImpl
     */
    public InputChannel createInputChannelPair(IBinder windowToken, int sessionId,
                                                String windowName) {
        return createInputChannelPair(windowToken, sessionId, windowName, true);
    }

    /**
     * As above; registerNow=false (P2.4) keeps the server channel on the Java
     * side only -- the window has no OH session yet -- until
     * rekeyInputChannel registers it under the real session id.
     */
    public InputChannel createInputChannelPair(IBinder windowToken, int sessionId,
                                                String windowName, boolean registerNow) {
        String channelName = windowName + " (OH session " + sessionId + ")";
        InputChannel[] channels = InputChannel.openInputChannelPair(channelName);

        // channels[0] = server (we write to this)
        // channels[1] = client (ViewRootImpl reads from this)
        InputChannel serverChannel = channels[0];
        InputChannel clientChannel = channels[1];

        mServerChannels.put(sessionId, serverChannel);
        mWindowSessionMap.put(windowToken, sessionId);
        if (!registerNow) {
            AdapterLog.i(TAG, "InputChannel pair created: session=" + sessionId
                    + " (provisional, not routed until its session exists), name=" + channelName);
            return clientChannel;
        }

        // Register the server channel's fd with the native InputPublisher.
        // The MMI natives are staged out of the direction-2 bridge build until
        // stage 6.6 (OH_BRIDGE_MOD_MMI off), so this can throw
        // UnsatisfiedLinkError on the live addToDisplay path.  Mirror the C++
        // loud-fail gate (oh_window_manager_client.cpp MMI guard): log loudly,
        // keep the window flow alive; input delivery stays dead until 6.6.
        try {
            nativeRegisterInputChannel(sessionId, serverChannel);
            mNativeRegistered.add(sessionId);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeRegisterInputChannel unavailable (MMI staged out"
                    + " until stage 6.6): session=" + sessionId
                    + ", no input will be delivered to " + channelName, e);
        }

        AdapterLog.i(TAG, "InputChannel pair created: session=" + sessionId
                + ", name=" + channelName);

        return clientChannel;
    }

    /**
     * Route a provisional InputChannel by its window's real session id (P2.4):
     * a window added before its OH session could exist got its channel pair
     * under a provisional id, unregistered (createInputChannelPair
     * registerNow=false); now the server channel is registered, once, under
     * the real persistentId.  The client channel ViewRootImpl holds is unchanged.
     */
    public void rekeyInputChannel(IBinder windowToken, int newSessionId) {
        Integer oldId = mWindowSessionMap.get(windowToken);
        if (oldId == null || oldId == newSessionId) return;
        if (mNativeRegistered.contains(oldId)) {
            // Its native channel already went to the publisher under oldId and
            // cannot be registered a second time.
            AdapterLog.e(TAG, "rekeyInputChannel: session " + oldId + " is already routed;"
                    + " not moved to " + newSessionId);
            return;
        }
        InputChannel serverChannel = mServerChannels.remove(oldId);
        if (serverChannel == null) return;
        mServerChannels.put(newSessionId, serverChannel);
        mWindowSessionMap.put(windowToken, newSessionId);
        try {
            nativeRegisterInputChannel(newSessionId, serverChannel);
            mNativeRegistered.add(newSessionId);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeRegisterInputChannel unavailable: session=" + newSessionId, e);
        }
        AdapterLog.i(TAG, "InputChannel routed: provisional " + oldId + " -> session " + newSessionId);
    }

    /**
     * Remove an InputChannel pair when a window is destroyed.
     */
    public void destroyInputChannel(IBinder windowToken) {
        Integer sessionId = mWindowSessionMap.remove(windowToken);
        if (sessionId != null) {
            InputChannel serverChannel = mServerChannels.remove(sessionId);
            if (mNativeRegistered.remove(sessionId)) {
                try {
                    nativeUnregisterInputChannel(sessionId);
                } catch (UnsatisfiedLinkError e) {
                    AdapterLog.e(TAG, "nativeUnregisterInputChannel unavailable (MMI staged"
                            + " out until stage 6.6): session=" + sessionId, e);
                }
            }
            if (serverChannel != null) {
                serverChannel.dispose();
            }
            if (AdapterLog.on(AdapterLog.INFO)) AdapterLog.i(TAG, "InputChannel destroyed: session=" + sessionId);
        }
    }

    /**
     * Get session ID for a window token.
     */
    public int getSessionId(IBinder windowToken) {
        Integer sessionId = mWindowSessionMap.get(windowToken);
        return sessionId != null ? sessionId : -1;
    }

    // ==================== Native Methods ====================

    /**
     * Register a server-side InputChannel with the native InputPublisher.
     * The native layer creates an InputPublisher wrapping the channel's fd,
     * ready to receive OH input events and publish them as Android MotionEvents.
     */
    private static native void nativeRegisterInputChannel(int sessionId,
                                                           InputChannel serverChannel);

    /**
     * Unregister and clean up the native InputPublisher for a session.
     */
    private static native void nativeUnregisterInputChannel(int sessionId);

    /**
     * Route the session's input (one OH event channel per session) to one of
     * its windows: the Android task's top Activity window
     * (Android_Task_InProcess_design 5.4).  targetWindowId -1 clears the
     * route (input goes to the session's own window, the pre-task behaviour).
     */
    private static native void nativeSetInputRoute(int sessionId, int targetWindowId);

    /** Task top changed: send {@code sessionId}'s input to {@code windowId} (-1 = default). */
    public void setTaskInputTarget(int sessionId, int windowId) {
        try {
            nativeSetInputRoute(sessionId, windowId);
            AdapterLog.i(TAG, "task input route: session=" + sessionId + " -> window=" + windowId);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativeSetInputRoute unavailable: session=" + sessionId
                    + " window=" + windowId, e);
        }
    }

    /**
     * Called from native code when OH delivers a touch event.
     * This is a callback entry point from the C++ OH input monitoring thread.
     *
     * @param sessionId  OH window session ID
     * @param action     MotionEvent action (ACTION_DOWN=0, ACTION_UP=1, ACTION_MOVE=2)
     * @param x          Touch X coordinate
     * @param y          Touch Y coordinate
     * @param downTime   Time of the initial ACTION_DOWN (nanoseconds)
     * @param eventTime  Time of this event (nanoseconds)
     */
    public static void onOHTouchEvent(int sessionId, int action,
                                       float x, float y,
                                       long downTime, long eventTime) {
        AdapterLog.d(TAG, "OH touch event: session=" + sessionId
                + ", action=" + action + ", x=" + x + ", y=" + y);
        // The native layer has already published this event to the InputChannel
        // via InputPublisher. This callback is for logging/debugging only.
    }
}
