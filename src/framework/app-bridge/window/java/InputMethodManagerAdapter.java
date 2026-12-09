/*
 * InputMethodManagerAdapter.java
 *
 * Adapter implementation of IInputMethodManager for the OH environment:
 * the App-process stand-in for BOTH AOSP roles the client-side
 * InputMethodManager talks to -- IMMS (this Stub) and the IME session
 * (OhImeSession) -- backed by the OH input method framework through
 * liboh_kit_imf (InputMethodController) in window/jni/oh_ime_client.cpp.
 *
 * Design: doc/design/core-service/input_method_adapter_design_v2.html
 *   ch4 invariants I1..I8, ch5 (this class: 5.1 .. 5.4, 5.8),
 *   OhImeSession 5.5, ImeTextListenerBridge 5.6.
 *
 * Model (5.1): one binding record per process, a four-state machine
 *   IDLE -> BOUND (Android session only, OH not attached)
 *        -> ATTACHED_HIDDEN / ATTACHED_SHOWN (OH Attach done)
 *        -> IDLE (finishInput / other window / OnDetach).
 * OH IPC never runs on the caller's thread: every native* call is posted to
 * the "OhImeClient" HandlerThread (I4).  startInputOrWindowGainedFocus
 * computes the in-process session (SUCCESS_WITH_IME_SESSION) and, since AOSP
 * 17, hands it back through IInputMethodClient.onStartInputResult(res, seq);
 * InputBindResult.channel is always null so keys bypass the IME (I6).
 *
 * AOSP 17 (R-031): show / hide no longer reach IMMS (showSoftInput /
 * hideSoftInput were removed).  InputMethodManager drives the IME through the
 * InsetsController, whose requested-visible-types change arrives at
 * WindowSessionAdapter.updateRequestedVisibleTypes; that calls
 * onImeRequestedVisibilityChanged() below, which runs the former show / hide
 * logic unchanged.
 *
 * Authoritative spec for the NO_IME predecessor of this class:
 * doc/window_manager_ipc_adapter_design.html section 5 (2026-04-30); that
 * behaviour is replaced here (design 4.3).
 */
package adapter.window;

import adapter.core.AdapterLog;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.Bundle;
import android.os.ResultReceiver;
import android.os.SystemClock;
import android.text.InputType;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.ImeTracker;
import android.view.inputmethod.InputMethodInfo;
import android.view.inputmethod.InputMethodManager;
import android.view.inputmethod.InputMethodSubtype;


import com.android.internal.inputmethod.IImeTracker;
import com.android.internal.inputmethod.IInputMethodClient;
import com.android.internal.inputmethod.IRemoteAccessibilityInputConnection;
import com.android.internal.inputmethod.IRemoteInputConnection;
import com.android.internal.inputmethod.InputBindResult;
import com.android.internal.inputmethod.StartInputFlags;
import com.android.internal.inputmethod.UnbindReason;
import com.android.internal.view.IInputMethodManager;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class InputMethodManagerAdapter extends IInputMethodManager.Stub
        implements IInputMethodManager {

    private static final String TAG = "OH_IMMAdapter";

    // ---- binding state machine (design 5.1) ----
    private static final int IDLE = 0;
    private static final int BOUND = 1;
    private static final int ATTACHED_HIDDEN = 2;
    private static final int ATTACHED_SHOWN = 3;

    private static final String[] STATE_NAMES = { "IDLE", "BOUND", "ATTACHED_HIDDEN", "ATTACHED_SHOWN" };

    // OH TextInputType (input_method_utils.h) -- inputPattern values.
    private static final int OH_TEXT = 0;
    private static final int OH_MULTILINE = 1;
    private static final int OH_NUMBER = 2;
    private static final int OH_PHONE = 3;
    private static final int OH_DATETIME = 4;
    private static final int OH_EMAIL_ADDRESS = 5;
    private static final int OH_URL = 6;
    private static final int OH_VISIBLE_PASSWORD = 7;
    private static final int OH_NUMBER_PASSWORD = 8;
    private static final int OH_USER_NAME = 10;
    private static final int OH_NUMBER_DECIMAL = 12;
    // OH EnterKeyType: 0..7 share the IME_ACTION_* ordinals (design 3.3.1).
    private static final int OH_ENTER_NEW_LINE = 8;

    /** Placeholder id until the first nativeCurrentIme() answer arrives. */
    private static final String DEFAULT_IME_ID = "ohos.imf/default";

    private static volatile InputMethodManagerAdapter sInstance;

    public static InputMethodManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (InputMethodManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new InputMethodManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    // ---- the single binding record (design 5.1) ----
    private final Object mLock = new Object();
    private IInputMethodClient mClient;
    private IBinder mWindowToken;
    private int mOhWindowId = -1;
    private IRemoteInputConnection mIc;
    private EditorInfo mEditorInfo;
    private int mSessionId;          // InputConnectionCommandHeader.mSessionId (2.5)
    private OhImeSession mSession;
    private int mState = IDLE;
    private int mSequence;
    private int mGeneration;         // bumps on every new binding; stale sessions are ignored
    private boolean mClientActive;
    private String mImeId = DEFAULT_IME_ID;
    private int mKeyboardHeight;
    // Last insertion-marker geometry (screen coords) from updateCursorAnchorInfo;
    // fed back as TextConfig.positionY / height on the next Attach (design 5.4).
    private double mCursorTop = 0;
    private double mCursorHeight = 0;
    // OH ErrorCode::ERROR_IMSA_IME_START_TIMEOUT (global.h): IMSA is still
    // cold-starting the IME.  Apps fire showSoftInput in bursts while that
    // happens; one Attach per window is enough, the rest is held back.
    private static final int OH_ERROR_IME_START_TIMEOUT = 80;
    private static final long ATTACH_HOLD_MS = 300;
    private long mAttachHoldUntil;
    private boolean mKeyboardShown;

    private final HandlerThread mThread;
    private final Handler mH;

    public InputMethodManagerAdapter() {
        mThread = new HandlerThread("OhImeClient");
        mThread.start();
        mH = new Handler(mThread.getLooper());
        AdapterLog.i(TAG, "[" + TAG + "] instantiated (OH IMF bridge; OH IPC on thread "
                + mThread.getName() + ")");
        // Learn the current IME id off the main thread; the placeholder is
        // used until this returns (5.3 step 6).
        mH.post(this::refreshImeIdLocked);
    }

    // ========================================================================
    // native face (window/jni/oh_ime_client.cpp, RegisterNatives)
    // ========================================================================

    private static native int nativeAttach(int windowId, int inputPattern, int enterKeyType,
            boolean preview, String placeholder, String bundle, String ability,
            int selStart, int selEnd, boolean show, double positionY, double height);
    private static native int nativeShow();
    private static native int nativeHide();
    private static native int nativeClose();
    private static native int nativeSelection(String text, int start, int end);
    private static native int nativeCursor(double left, double top, double width, double height);
    private static native int nativeConfig(int enterKeyType, int textInputType);
    private static native int nativePicker();
    private static native String[] nativeCurrentIme();
    private static native String[][] nativeListIme(boolean enabledOnly);
    private static native int nativeSetCallingWindow(int windowId);
    private static native String[] nativeCurrentSubtype();
    private static native String[][] nativeListSubtypes(String name, String id);
    private static native int nativePrivateCommand(String[] keys, String[] values);

    // ========================================================================
    // Snapshot handed to OhImeSession / ImeTextListenerBridge
    // ========================================================================

    /** Immutable view of the current binding for the two collaborators. */
    static final class Binding {
        final IRemoteInputConnection ic;
        final EditorInfo editorInfo;
        final int sessionId;
        final int generation;

        Binding(IRemoteInputConnection ic, EditorInfo editorInfo, int sessionId, int generation) {
            this.ic = ic;
            this.editorInfo = editorInfo;
            this.sessionId = sessionId;
            this.generation = generation;
        }
    }

    /** Null when nothing is bound. */
    Binding currentBinding() {
        synchronized (mLock) {
            if (mState == IDLE || mIc == null) return null;
            return new Binding(mIc, mEditorInfo, mSessionId, mGeneration);
        }
    }

    boolean isCurrentGeneration(int generation) {
        synchronized (mLock) {
            return generation == mGeneration && mState != IDLE;
        }
    }

    Handler imeHandler() {
        return mH;
    }

    private static String stateName(int s) {
        return (s >= 0 && s < STATE_NAMES.length) ? STATE_NAMES[s] : ("?" + s);
    }

    // ========================================================================
    // Client lifecycle
    // ========================================================================

    @Override
    public void addClient(IInputMethodClient client, IRemoteInputConnection inputmethod,
            int untrustedDisplayId) throws RemoteException {
        synchronized (mLock) {
            mClient = client;
        }
        AdapterLog.bridged(TAG, "addClient(displayId=" + untrustedDisplayId + ")");
    }

    // ========================================================================
    // Window/focus binding  (design 5.3)
    // ========================================================================

    /**
     * AOSP 17: void; the result goes back through
     * IInputMethodClient.onStartInputResult(res, startInputSeq) (the client posts
     * it to its own handler, so calling it in-process keeps the oneway shape).
     * imeBackCallbackReceiver: the OH IME handles Back itself, nothing to
     * register.  remoteComputerControlInputConnection: no OH counterpart.
     * imeRequestedVisible: the client's insets state already asks for the IME,
     * which counts as a show request (design 5.3, R-031).
     */
    @Override
    public void startInputOrWindowGainedFocus(
            int startInputReason, IInputMethodClient client, IBinder windowToken,
            int startInputFlags, int softInputMode, int windowFlags,
            EditorInfo editorInfo, IRemoteInputConnection inputConnection,
            IRemoteAccessibilityInputConnection remoteAccessibilityInputConnection,
            com.android.internal.inputmethod.IRemoteComputerControlInputConnection
                    remoteComputerControlInputConnection,
            int unverifiedTargetSdkVersion, int userId,
            ResultReceiver imeBackCallbackReceiver, boolean imeRequestedVisible,
            int startInputSeq) throws RemoteException {
        deliverStartInputResult(client, startInputInner(startInputReason, client, windowToken,
                startInputFlags, softInputMode, editorInfo, inputConnection,
                unverifiedTargetSdkVersion, imeRequestedVisible), startInputSeq);
    }

    private static void deliverStartInputResult(IInputMethodClient client, InputBindResult res,
            int startInputSeq) {
        if (client == null) return;
        try {
            client.onStartInputResult(res, startInputSeq);
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "onStartInputResult failed", e);
        }
    }

    private InputBindResult startInputInner(
            int startInputReason, IInputMethodClient client, IBinder windowToken,
            int startInputFlags, int softInputMode, EditorInfo editorInfo,
            IRemoteInputConnection inputConnection, int unverifiedTargetSdkVersion,
            boolean imeRequestedVisible) {
        // Step 1: the Android window token -> OH windowId.
        final int ohWindowId = resolveOhWindowId(windowToken);
        if (ohWindowId < 0) {
            AdapterLog.w(TAG, "startInput(reason=" + startInputReason
                    + "): window token is not an adapter window -> NOT_IME_TARGET_WINDOW");
            return InputBindResult.NOT_IME_TARGET_WINDOW;
        }

        // Step 2: window focus only, no editor.
        if (editorInfo == null) {
            final boolean closeOh;
            synchronized (mLock) {
                mClient = client;
                closeOh = (mWindowToken != null && mWindowToken != windowToken
                        && (mState == ATTACHED_HIDDEN || mState == ATTACHED_SHOWN));
                if (closeOh) {
                    resetBindingLocked("window focus moved to another window");
                }
            }
            if (closeOh) {
                mH.post(this::ohClose);
            }
            AdapterLog.bridged(TAG, "startInput(reason=" + startInputReason
                    + ") window-focus-only ohWindowId=" + ohWindowId);
            return new InputBindResult(InputBindResult.ResultCode.SUCCESS_REPORT_WINDOW_FOCUS_ONLY,
                    null, null, null, null, -1, false);
        }

        // Step 3: editor present -> new in-process session.
        final boolean autoShow = computeAutoShow(softInputMode, startInputFlags,
                unverifiedTargetSdkVersion) || imeRequestedVisible;
        final boolean hideRequested = computeHideRequested(softInputMode);
        final OhImeSession session;
        final int seq;
        final String imeId;
        final boolean setActive;
        final boolean windowChanged;
        final int prevState;
        synchronized (mLock) {
            windowChanged = (mWindowToken != null && mWindowToken != windowToken);
            prevState = mState;
            if (windowChanged && (mState == ATTACHED_HIDDEN || mState == ATTACHED_SHOWN)) {
                // Cross-window switch: the OH side must be closed before a
                // fresh Attach; the record is rebuilt below.
                mState = IDLE;
            }
            mClient = client;
            mWindowToken = windowToken;
            mOhWindowId = ohWindowId;
            mIc = inputConnection;
            mEditorInfo = editorInfo;
            mSessionId = 0;
            mGeneration++;
            mSession = new OhImeSession(this, mGeneration);
            session = mSession;
            seq = ++mSequence;
            imeId = mImeId;
            setActive = !mClientActive;
            mClientActive = true;
            if (mState == IDLE) mState = BOUND;
        }

        // Step 5: mirror IMMS startInputUncheckedLocked's setActive(true).
        if (setActive) {
            try {
                client.setActive(true, false);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "client.setActive failed", e);
            }
        }

        // Step 4: OH side.  Same window + already attached -> re-Attach
        // (editor switch); otherwise Attach only when the policy says show.
        final boolean attachedBefore = (prevState == ATTACHED_HIDDEN || prevState == ATTACHED_SHOWN)
                && !windowChanged;
        final int gen = session.generation();
        if (windowChanged && (prevState == ATTACHED_HIDDEN || prevState == ATTACHED_SHOWN)) {
            mH.post(this::ohClose);
        }
        if (attachedBefore || autoShow) {
            mH.post(() -> ohAttach(gen, autoShow || (attachedBefore && !hideRequested
                    && prevState == ATTACHED_SHOWN)));
        } else if (hideRequested && prevState == ATTACHED_SHOWN && !windowChanged) {
            mH.post(this::ohHide);
        }

        AdapterLog.bridged(TAG, "startInput(reason=" + startInputReason + ") ohWindowId="
                + ohWindowId + " inputType=0x" + Integer.toHexString(editorInfo.inputType)
                + " imeOptions=0x" + Integer.toHexString(editorInfo.imeOptions)
                + " softInputMode=0x" + Integer.toHexString(softInputMode)
                + " autoShow=" + autoShow + " prev=" + stateName(prevState)
                + " seq=" + seq + " gen=" + gen);
        // Step 6: SUCCESS_WITH_IME_SESSION; channel null on purpose (I6).
        return new InputBindResult(InputBindResult.ResultCode.SUCCESS_WITH_IME_SESSION,
                // isInputMethodSuppressingSpellChecker = true: OH IMEs carry their own
                // correction UI and OH has no spell-checker provider, so Editor skips
                // its SpellChecker exactly as for an Android IME declaring
                // suppressesSpellChecker (TextServices_Adapter_design_v2 1.4 / L1).
                session, null, null, imeId, seq, true /* suppress spell checker */);
    }

    /** IMMS ImeVisibilityStateComputer.computeState, show branches (design 2.7). */
    private static boolean computeAutoShow(int softInputMode, int startInputFlags, int targetSdk) {
        final boolean allowed = targetSdk < android.os.Build.VERSION_CODES.P
                || ((startInputFlags & StartInputFlags.VIEW_HAS_FOCUS) != 0
                    && (startInputFlags & StartInputFlags.IS_TEXT_EDITOR) != 0);
        final boolean forwardNav =
                (softInputMode & WindowManager.LayoutParams.SOFT_INPUT_IS_FORWARD_NAVIGATION) != 0;
        final boolean isTextEditor = (startInputFlags & StartInputFlags.IS_TEXT_EDITOR) != 0;
        final boolean adjustResize = (softInputMode & WindowManager.LayoutParams.SOFT_INPUT_MASK_ADJUST)
                == WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE;
        switch (softInputMode & WindowManager.LayoutParams.SOFT_INPUT_MASK_STATE) {
            case WindowManager.LayoutParams.SOFT_INPUT_STATE_UNSPECIFIED:
                // doAutoShow = ADJUST_RESIZE (the "large layout" branch never
                // applies to this device's configuration).
                return isTextEditor && adjustResize && forwardNav;
            case WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE:
                return forwardNav && allowed;
            case WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE:
                return allowed;
            default:
                return false;
        }
    }

    private static boolean computeHideRequested(int softInputMode) {
        final boolean forwardNav =
                (softInputMode & WindowManager.LayoutParams.SOFT_INPUT_IS_FORWARD_NAVIGATION) != 0;
        switch (softInputMode & WindowManager.LayoutParams.SOFT_INPUT_MASK_STATE) {
            case WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN:
                return forwardNav;
            case WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN:
                return true;
            default:
                return false;
        }
    }

    private static int resolveOhWindowId(IBinder windowToken) {
        if (windowToken == null) return -1;
        WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
        if (wsa == null) return -1;
        return wsa.sessionIdForWindow(windowToken);
    }

    // ========================================================================
    // Soft-input show / hide  (design 5.2)
    // ========================================================================

    /**
     * AOSP 17 show / hide entry (R-031): WindowSessionAdapter
     * .updateRequestedVisibleTypes calls this when the window's requested ime()
     * visibility flips.  The OH side is driven exactly as the former
     * showSoftInput / hideSoftInput did.
     */
    void onImeRequestedVisibilityChanged(IBinder windowToken, boolean visible) {
        if (visible) {
            requestShow(windowToken, null, "insets");
        } else {
            requestHide(null, "insets");
        }
    }

    private boolean requestShow(IBinder windowToken, ResultReceiver resultReceiver,
            String reason) {
        final int state;
        final int gen;
        synchronized (mLock) {
            if (mWindowToken == null || (windowToken != null && windowToken != mWindowToken)
                    || mState == IDLE) {
                AdapterLog.w(TAG, "showSoftInput(reason=" + reason + "): no binding for this window"
                        + " (state=" + stateName(mState) + ") -> false");
                return false;
            }
            state = mState;
            gen = mGeneration;
        }
        AdapterLog.bridged(TAG, "showSoftInput(reason=" + reason + ") state=" + stateName(state));
        if (state == BOUND) {
            mH.post(() -> {
                int rc = ohAttach(gen, true);
                sendResult(resultReceiver, rc == 0 ? InputMethodManager.RESULT_SHOWN
                        : InputMethodManager.RESULT_UNCHANGED_HIDDEN);
            });
        } else {
            final boolean wasShown = (state == ATTACHED_SHOWN);
            mH.post(() -> {
                int rc = ohShow();
                sendResult(resultReceiver, rc != 0 ? InputMethodManager.RESULT_UNCHANGED_HIDDEN
                        : (wasShown ? InputMethodManager.RESULT_UNCHANGED_SHOWN
                                    : InputMethodManager.RESULT_SHOWN));
            });
        }
        return true;
    }

    private boolean requestHide(ResultReceiver resultReceiver, String reason) {
        final int state;
        synchronized (mLock) {
            state = mState;
        }
        AdapterLog.bridged(TAG, "hideSoftInput(reason=" + reason + ") state=" + stateName(state));
        if (state != ATTACHED_SHOWN) {
            sendResult(resultReceiver, InputMethodManager.RESULT_UNCHANGED_HIDDEN);
            return false;
        }
        mH.post(() -> {
            int rc = ohHide();
            sendResult(resultReceiver, rc == 0 ? InputMethodManager.RESULT_HIDDEN
                    : InputMethodManager.RESULT_UNCHANGED_SHOWN);
        });
        return true;
    }

    private static void sendResult(ResultReceiver rr, int code) {
        if (rr != null) rr.send(code, null);
    }

    // ========================================================================
    // OH side (all on the OhImeClient thread)
    // ========================================================================

    /** Attach (or re-Attach) the current editor; returns the OH error code. */
    private int ohAttach(int generation, boolean show) {
        final EditorInfo ei;
        final int windowId;
        final double posY;
        final double posH;
        synchronized (mLock) {
            if (generation != mGeneration || mState == IDLE || mEditorInfo == null) {
                AdapterLog.d(TAG, "ohAttach: stale (gen=" + generation + " cur=" + mGeneration
                        + " state=" + stateName(mState) + ")");
                return -1;
            }
            if (SystemClock.uptimeMillis() < mAttachHoldUntil) {
                if (AdapterLog.on(AdapterLog.DEBUG)) {
                    AdapterLog.d(TAG, "ohAttach: held back, IME still starting (rc=80 hold)");
                }
                return OH_ERROR_IME_START_TIMEOUT;
            }
            ei = mEditorInfo;
            windowId = mOhWindowId;
            posY = mCursorTop;
            posH = mCursorHeight;
        }
        final int pattern = toOhInputPattern(ei.inputType);
        final int enter = toOhEnterKeyType(ei);
        final String hint = ei.hintText == null ? "" : ei.hintText.toString();
        final String bundle = ei.packageName == null ? "" : ei.packageName;
        int rc;
        try {
            rc = nativeAttach(windowId, pattern, enter, true /* preview */, hint, bundle,
                    "" /* ability: not carried by EditorInfo */,
                    ei.initialSelStart, ei.initialSelEnd, show, posY, posH);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "ohAttach: natives not registered (bridge built without IMF?)", e);
            return -1;
        }
        if (rc != 0) {
            // ERROR_CLIENT_NOT_FOCUSED (design 5.3 trap) and friends: stay
            // BOUND; the next showSoftInput / startInput retries.
            AdapterLog.w(TAG, "ohAttach: InputMethodController::Attach rc=" + rc
                    + " windowId=" + windowId + " pattern=" + pattern + " enter=" + enter
                    + " show=" + show + " (binding kept BOUND)");
            if (rc == OH_ERROR_IME_START_TIMEOUT) {
                synchronized (mLock) {
                    mAttachHoldUntil = SystemClock.uptimeMillis() + ATTACH_HOLD_MS;
                }
            }
            return rc;
        }
        synchronized (mLock) {
            if (generation == mGeneration && mState != IDLE) {
                mState = show ? ATTACHED_SHOWN : ATTACHED_HIDDEN;
                if (show) mKeyboardShown = true;
            }
        }
        AdapterLog.bridged(TAG, "ohAttach OK windowId=" + windowId + " pattern=" + pattern
                + " enter=" + enter + " show=" + show);
        // Ask the editor for cursor geometry so OnCursorUpdate can follow
        // (design 5.5); the editor answers through OhImeSession.
        final Binding b = currentBinding();
        if (b != null) {
            ImeTextListenerBridge.requestCursorUpdates(b);
        }
        return 0;
    }

    private int ohShow() {
        int rc;
        try {
            rc = nativeShow();
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "ohShow: natives not registered", e);
            return -1;
        }
        if (rc == 0) {
            synchronized (mLock) {
                if (mState == ATTACHED_HIDDEN) mState = ATTACHED_SHOWN;
                mKeyboardShown = true;
            }
        } else {
            AdapterLog.w(TAG, "ohShow: ShowTextInput rc=" + rc);
        }
        return rc;
    }

    private int ohHide() {
        int rc;
        try {
            rc = nativeHide();
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "ohHide: natives not registered", e);
            return -1;
        }
        if (rc == 0) {
            synchronized (mLock) {
                if (mState == ATTACHED_SHOWN) mState = ATTACHED_HIDDEN;
                mKeyboardShown = false;
            }
            markImeHidden("hideSoftInput");
        } else {
            AdapterLog.w(TAG, "ohHide: HideTextInput rc=" + rc);
        }
        return rc;
    }

    private void ohClose() {
        int rc;
        try {
            rc = nativeClose();
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "ohClose: natives not registered", e);
            return;
        }
        synchronized (mLock) {
            mKeyboardShown = false;
        }
        if (rc != 0) {
            AdapterLog.w(TAG, "ohClose: Close rc=" + rc);
        } else {
            AdapterLog.bridged(TAG, "ohClose OK");
        }
    }

    private void refreshImeIdLocked() {
        try {
            String[] cur = nativeCurrentIme();
            if (cur != null && cur.length >= 2 && cur[0] != null && !cur[0].isEmpty()) {
                synchronized (mLock) {
                    mImeId = cur[0] + "/" + cur[1];
                }
                AdapterLog.i(TAG, "current OH IME: " + cur[0] + "/" + cur[1]
                        + (cur.length > 2 ? " (" + cur[2] + ")" : ""));
            }
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "refreshImeId: natives not registered (bridge built without IMF?)", e);
        }
    }

    // ---- called by OhImeSession (App -> IME direction, design 5.5) ----

    void onSelectionChanged(int generation, String text, int start, int end) {
        if (!isCurrentGeneration(generation)) return;
        mH.post(() -> {
            if (!isCurrentGeneration(generation)) return;
            try {
                int rc = nativeSelection(text == null ? "" : text, start, end);
                if (rc != 0 && AdapterLog.on(AdapterLog.DEBUG)) {
                    AdapterLog.d(TAG, "OnSelectionChange rc=" + rc);
                }
            } catch (UnsatisfiedLinkError e) {
                AdapterLog.e(TAG, "nativeSelection: natives not registered", e);
            }
        });
    }

    void onCursorChanged(int generation, double left, double top, double width, double height) {
        if (!isCurrentGeneration(generation)) return;
        synchronized (mLock) {
            mCursorTop = top;
            mCursorHeight = height;
        }
        mH.post(() -> {
            if (!isCurrentGeneration(generation)) return;
            try {
                nativeCursor(left, top, width, height);
            } catch (UnsatisfiedLinkError e) {
                AdapterLog.e(TAG, "nativeCursor: natives not registered", e);
            }
        });
    }

    void onFinishInput(int generation, String why) {
        final boolean closeOh;
        synchronized (mLock) {
            if (generation != mGeneration || mState == IDLE) return;
            closeOh = (mState == ATTACHED_HIDDEN || mState == ATTACHED_SHOWN);
            resetBindingLocked(why);
        }
        markImeHidden(why);
        if (closeOh) {
            mH.post(this::ohClose);
        }
    }

    void onInvalidateInput(int generation, EditorInfo editorInfo,
            IRemoteInputConnection ic, int sessionId) {
        final EditorInfo ei;
        synchronized (mLock) {
            if (generation != mGeneration || mState == IDLE) return;
            if (editorInfo != null) mEditorInfo = editorInfo;
            if (ic != null) mIc = ic;
            mSessionId = sessionId;
            ei = mEditorInfo;
        }
        AdapterLog.bridged(TAG, "invalidateInput sessionId=" + sessionId);
        mH.post(() -> {
            if (!isCurrentGeneration(generation)) return;
            try {
                nativeConfig(toOhEnterKeyType(ei), toOhInputPattern(ei.inputType));
            } catch (UnsatisfiedLinkError e) {
                AdapterLog.e(TAG, "nativeConfig: natives not registered", e);
            }
        });
        final Binding b = currentBinding();
        if (b != null) {
            ImeTextListenerBridge.resyncSelection(b);
        }
    }

    // ---- called by ImeTextListenerBridge (IME -> App direction, design 5.6) ----

    /** OhImeSession.appPrivateCommand -> OH SendPrivateCommand (design 5.5). */
    void onAppPrivateCommand(int generation, String action, Bundle data) {
        if (!isCurrentGeneration(generation)) return;
        final java.util.ArrayList<String> keys = new java.util.ArrayList<>();
        final java.util.ArrayList<String> vals = new java.util.ArrayList<>();
        keys.add("action");
        vals.add(action == null ? "" : action);
        if (data != null) {
            for (String k : data.keySet()) {
                if (k == null) continue;
                Object v = data.get(k);
                keys.add(k);
                vals.add(v == null ? "" : String.valueOf(v));
            }
        }
        mH.post(() -> {
            if (!isCurrentGeneration(generation)) return;
            try {
                int rc = nativePrivateCommand(keys.toArray(new String[0]), vals.toArray(new String[0]));
                if (rc != 0) {
                    AdapterLog.w(TAG, "appPrivateCommand(" + action + "): SendPrivateCommand rc=" + rc);
                } else {
                    AdapterLog.bridged(TAG, "appPrivateCommand(" + action + ") -> SendPrivateCommand");
                }
            } catch (UnsatisfiedLinkError e) {
                AdapterLog.e(TAG, "nativePrivateCommand: natives not registered", e);
            }
        });
    }

    void onKeyboardStatus(boolean shown) {
        synchronized (mLock) {
            mKeyboardShown = shown;
            if (!shown && mState == ATTACHED_SHOWN) mState = ATTACHED_HIDDEN;
            else if (shown && mState == ATTACHED_HIDDEN) mState = ATTACHED_SHOWN;
        }
        AdapterLog.bridged(TAG, "OH keyboard status -> " + (shown ? "SHOW" : "HIDE"));
        if (!shown) markImeHidden("SendKeyboardStatus(HIDE)");
    }

    void onKeyboardHeight(int height) {
        synchronized (mLock) {
            mKeyboardHeight = height;
        }
    }

    void onImeDetached() {
        final IInputMethodClient client;
        final int seq;
        synchronized (mLock) {
            if (mState == IDLE) return;
            client = mClient;
            seq = mSequence;
            resetBindingLocked("OnDetach from IME");
        }
        markImeHidden("OnDetach");
        if (client != null) {
            try {
                client.onUnbindMethod(seq, UnbindReason.DISCONNECT_IME);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "onUnbindMethod failed", e);
            }
        }
    }

    /**
     * Tell the window side the keyboard left this window (design 5.7): the
     * ime() InsetsSource goes hidden right away instead of waiting for WMS's
     * zero-rect UpdateOccupiedAreaChangeInfo pass, which then dedups.
     */
    private void markImeHidden(String why) {
        final int windowId;
        synchronized (mLock) {
            windowId = mOhWindowId;
        }
        if (windowId < 0) return;
        WindowSessionAdapter wsa = WindowSessionAdapter.getInstance();
        if (wsa != null) wsa.setImeVisible(windowId, false);
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, "ime hidden (" + why + ") -> ime() insets off, windowId=" + windowId);
        }
    }

    private void resetBindingLocked(String why) {
        AdapterLog.bridged(TAG, "binding reset (" + why + ") from " + stateName(mState));
        mState = IDLE;
        mIc = null;
        mEditorInfo = null;
        mSession = null;
        mSessionId = 0;
        mKeyboardShown = false;
    }

    // ========================================================================
    // EditorInfo -> OH type mapping (design 3.3)
    // ========================================================================

    static int toOhInputPattern(int inputType) {
        final int cls = inputType & InputType.TYPE_MASK_CLASS;
        final int variation = inputType & InputType.TYPE_MASK_VARIATION;
        switch (cls) {
            case InputType.TYPE_CLASS_NUMBER:
                if (variation == InputType.TYPE_NUMBER_VARIATION_PASSWORD) return OH_NUMBER_PASSWORD;
                if ((inputType & InputType.TYPE_NUMBER_FLAG_DECIMAL) != 0) return OH_NUMBER_DECIMAL;
                return OH_NUMBER;
            case InputType.TYPE_CLASS_PHONE:
                return OH_PHONE;
            case InputType.TYPE_CLASS_DATETIME:
                return OH_DATETIME;
            case InputType.TYPE_CLASS_TEXT:
                switch (variation) {
                    case InputType.TYPE_TEXT_VARIATION_PASSWORD:
                    case InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD:
                    case InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD:
                        return OH_VISIBLE_PASSWORD;
                    case InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS:
                    case InputType.TYPE_TEXT_VARIATION_WEB_EMAIL_ADDRESS:
                        return OH_EMAIL_ADDRESS;
                    case InputType.TYPE_TEXT_VARIATION_URI:
                        return OH_URL;
                    case InputType.TYPE_TEXT_VARIATION_PERSON_NAME:
                        return OH_USER_NAME;
                    default:
                        break;
                }
                if ((inputType & InputType.TYPE_TEXT_FLAG_MULTI_LINE) != 0) return OH_MULTILINE;
                return OH_TEXT;
            default:
                // TYPE_NULL: IMM still starts input for it; OH needs a
                // keyboard-capable type.
                return OH_TEXT;
        }
    }

    static int toOhEnterKeyType(EditorInfo ei) {
        if (ei == null) return 0;
        if ((ei.imeOptions & EditorInfo.IME_FLAG_NO_ENTER_ACTION) != 0
                || (ei.inputType & InputType.TYPE_TEXT_FLAG_MULTI_LINE) != 0) {
            return OH_ENTER_NEW_LINE;
        }
        final int action = ei.imeOptions & EditorInfo.IME_MASK_ACTION;
        // IME_ACTION_UNSPECIFIED..PREVIOUS == EnterKeyType 0..7 (design 3.3.1).
        return (action >= 0 && action <= EditorInfo.IME_ACTION_PREVIOUS) ? action : 0;
    }

    // ========================================================================
    // IME enumeration  (design 5.2)
    // ========================================================================

    private static InputMethodInfo toInfo(String[] p) {
        if (p == null || p.length < 2 || p[0] == null || p[1] == null) return null;
        final String label = (p.length > 2 && p[2] != null && !p[2].isEmpty()) ? p[2] : p[0];
        return new InputMethodInfo(p[0], p[1], label, null);
    }

    @Override
    public InputMethodInfo getCurrentInputMethodInfoAsUser(int userId) throws RemoteException {
        try {
            InputMethodInfo info = toInfo(nativeCurrentIme());
            AdapterLog.bridged(TAG, "getCurrentInputMethodInfoAsUser -> "
                    + (info == null ? "null" : info.getId()));
            return info;
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "getCurrentInputMethodInfoAsUser: natives not registered", e);
            return null;
        }
    }

    private List<InputMethodInfo> listImes(boolean enabledOnly, String what) {
        try {
            String[][] props = nativeListIme(enabledOnly);
            List<InputMethodInfo> out = new ArrayList<>();
            if (props != null) {
                for (String[] p : props) {
                    InputMethodInfo info = toInfo(p);
                    if (info != null) out.add(info);
                }
            }
            AdapterLog.bridged(TAG, what + " -> " + out.size() + " IME(s)");
            return out;
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, what + ": natives not registered", e);
            return Collections.emptyList();
        }
    }

    // AOSP 17: the three list queries return Safe lists; content unchanged.
    @Override
    public com.android.internal.inputmethod.InputMethodInfoSafeList getInputMethodList(
            int userId, int directBootAwareness) throws RemoteException {
        return com.android.internal.inputmethod.InputMethodInfoSafeList.create(
                listImes(false, "getInputMethodList"));
    }

    @Override
    public com.android.internal.inputmethod.InputMethodInfoSafeList getEnabledInputMethodList(
            int userId) throws RemoteException {
        return com.android.internal.inputmethod.InputMethodInfoSafeList.create(
                listImes(true, "getEnabledInputMethodList"));
    }

    // ---- subtypes (design 5.2): OH SubProperty -> InputMethodSubtype ----

    /** OH SubProperty as {name, id, label, locale, language, mode}. */
    private static InputMethodSubtype toSubtype(String[] s) {
        if (s == null || s.length < 6 || s[1] == null) return null;
        final String locale = s[3] == null ? "" : s[3];
        final String language = (s[4] == null || s[4].isEmpty()) ? locale.replace('_', '-') : s[4];
        final String label = (s[2] == null || s[2].isEmpty()) ? s[1] : s[2];
        InputMethodSubtype.InputMethodSubtypeBuilder b = new InputMethodSubtype.InputMethodSubtypeBuilder()
                .setSubtypeId(s[1].hashCode())
                .setSubtypeLocale(locale)
                .setSubtypeMode("keyboard")
                .setSubtypeNameOverride(label);
        if (!language.isEmpty()) b.setLanguageTag(language);
        return b.build();
    }

    @Override
    public com.android.internal.inputmethod.InputMethodSubtypeSafeList getEnabledInputMethodSubtypeList(
            String imiId, boolean allowsImplicitlyEnabledSubtypes, int userId)
            throws RemoteException {
        return com.android.internal.inputmethod.InputMethodSubtypeSafeList.create(
                listSubtypes(imiId));
    }

    private List<InputMethodSubtype> listSubtypes(String imiId) {
        // imiId is InputMethodInfo.getId() == "<bundleName>/<extensionName>" as
        // synthesised by toInfo(); empty -> the current IME.
        String name = "", id = "";
        if (imiId != null && !imiId.isEmpty()) {
            int slash = imiId.indexOf('/');
            name = slash > 0 ? imiId.substring(0, slash) : imiId;
            id = slash > 0 ? imiId.substring(slash + 1) : "";
        }
        try {
            String[][] subs = nativeListSubtypes(name, id);
            List<InputMethodSubtype> out = new ArrayList<>();
            if (subs != null) {
                for (String[] s : subs) {
                    InputMethodSubtype st = toSubtype(s);
                    if (st != null) out.add(st);
                }
            }
            AdapterLog.bridged(TAG, "getEnabledInputMethodSubtypeList(" + imiId + ") -> " + out.size());
            return out;
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "getEnabledInputMethodSubtypeList: natives not registered", e);
            return Collections.emptyList();
        }
    }

    @Override
    public InputMethodSubtype getLastInputMethodSubtype(int userId) throws RemoteException {
        // OH keeps no "last used subtype"; the current one is the honest answer.
        return getCurrentInputMethodSubtype(userId);
    }

    @Override
    public InputMethodSubtype getCurrentInputMethodSubtype(int userId) throws RemoteException {
        try {
            InputMethodSubtype st = toSubtype(nativeCurrentSubtype());
            AdapterLog.bridged(TAG, "getCurrentInputMethodSubtype -> "
                    + (st == null ? "null" : st.getLocale() + "/" + st.hashCode()));
            return st;
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "getCurrentInputMethodSubtype: natives not registered", e);
            return null;
        }
    }

    // ========================================================================
    // IME picker / subtype management
    // ========================================================================

    @Override
    public void showInputMethodPickerFromClient(IInputMethodClient client,
            int auxiliarySubtypeMode) throws RemoteException {
        AdapterLog.bridged(TAG, "showInputMethodPickerFromClient -> DisplayOptionalInputMethod");
        mH.post(this::ohPicker);
    }

    @Override
    public void showInputMethodPickerFromSystem(int auxiliarySubtypeMode, int entryPoint,
            int displayId) throws RemoteException {
        AdapterLog.bridged(TAG, "showInputMethodPickerFromSystem -> DisplayOptionalInputMethod");
        mH.post(this::ohPicker);
    }

    private void ohPicker() {
        try {
            int rc = nativePicker();
            if (rc != 0) AdapterLog.w(TAG, "DisplayOptionalInputMethod rc=" + rc);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "nativePicker: natives not registered", e);
        }
    }

    @Override
    public boolean isInputMethodPickerShownForTest(int userId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "isInputMethodPickerShownForTest: OH exposes no picker-shown query -> false");
        return false;
    }

    @Override
    public void setAdditionalInputMethodSubtypes(String id, InputMethodSubtype[] subtypes,
            int userId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setAdditionalInputMethodSubtypes: IME-side API, this process is never the IME");
    }

    @Override
    public void setExplicitlyEnabledInputMethodSubtypes(String imeId, int[] subtypeHashCodes,
            int userId) throws RemoteException {
        AdapterLog.noEquiv(TAG, "setExplicitlyEnabledInputMethodSubtypes: IME-side API, this process is never the IME");
    }

    // ========================================================================
    // Display geometry / surface
    // ========================================================================

    @Override
    public int getInputMethodWindowVisibleHeight(IInputMethodClient client) throws RemoteException {
        synchronized (mLock) {
            return mKeyboardShown ? mKeyboardHeight : 0;
        }
    }

    // reportVirtualDisplayGeometryAsync / reportPerceptibleAsync / removeImeSurface /
    // removeImeSurfaceFromWindowAsync were removed in AOSP 17.

    /** reportPerceptible - InsetsSourceConsumer during IME animations; IMMS uses
     *  it for IME process priority, which is OH's (accepted, logged). */
    @Override
    public void reportPerceptible(IBinder windowToken, boolean perceptible)
            throws RemoteException {
        AdapterLog.d(TAG, "reportPerceptible(" + perceptible + "): IME process priority is OH's");
    }

    /** removeImeSurfaceFromWindow - InsetsController after the IME hide animation;
     *  same handling as the former removeImeSurface. */
    @Override
    public void removeImeSurfaceFromWindow(IBinder windowToken) throws RemoteException {
        removeImeSurfaceInner();
    }

    private void removeImeSurfaceInner() {
        final int state;
        synchronized (mLock) { state = mState; }
        if (state == ATTACHED_SHOWN) {
            AdapterLog.partial(TAG, "removeImeSurface while shown -> HideTextInput");
            mH.post(this::ohHide);
        } else {
            AdapterLog.partial(TAG, "removeImeSurface: OH panel surface is owned by the IME process, no-op");
        }
    }



    // ========================================================================
    // Tracing  (Android-only diagnostics infrastructure, design 5.8)
    // ========================================================================

    // startProtoDump was removed in AOSP 17.

    // ---- [SYSTEM]: test / system-UI entry points (TEST_INPUT_METHOD,
    //      WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL, STATUS_BAR_SERVICE) ----

    @Override
    public void hideSoftInputFromServerForTest() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "hideSoftInputFromServerForTest");  // AOSP requires TEST_INPUT_METHOD
    }

    @Override
    public void toggleInputMethodPickerFromSystem(int auxiliarySubtypeMode, int entryPoint,
            int displayId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "toggleInputMethodPickerFromSystem");  // AOSP requires WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public void hideInputMethodPickerFromSystem(int displayId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "hideInputMethodPickerFromSystem");  // AOSP requires WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public void onImeSwitchButtonClickFromSystem(int displayId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "onImeSwitchButtonClickFromSystem");  // AOSP requires WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public boolean shouldShowImeSwitcherButtonForTest() throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "shouldShowImeSwitcherButtonForTest");  // AOSP requires TEST_INPUT_METHOD
    }

    @Override
    public void registerImeSwitcherMenu(com.android.internal.inputmethod.IImeSwitcherMenu imeSwitcherMenu)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "registerImeSwitcherMenu");  // AOSP requires WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL + STATUS_BAR_SERVICE
    }

    @Override
    public void setAllowedImesByPolicyForTest(IInputMethodClient client, List<String> allowedPackages)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setAllowedImesByPolicyForTest");  // AOSP requires TEST_INPUT_METHOD
    }

    @Override
    public void setPreventImeStartupBypassedAppsForTest(List<String> packageNames)
            throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setPreventImeStartupBypassedAppsForTest");  // AOSP requires TEST_INPUT_METHOD
    }

    @Override
    public void resetInputMethodsForTesting(int userId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "resetInputMethodsForTesting");  // AOSP requires TEST_INPUT_METHOD + WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public boolean setInputMethodForTesting(String imeId, int userId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "setInputMethodForTesting");  // AOSP requires TEST_INPUT_METHOD + WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public boolean enableInputMethodForTesting(String imeId, int userId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "enableInputMethodForTesting");  // AOSP requires TEST_INPUT_METHOD + WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public boolean disableInputMethodForTesting(String imeId, int userId) throws RemoteException {
        throw AdapterLog.systemOnly(TAG, "disableInputMethodForTesting");  // AOSP requires TEST_INPUT_METHOD + WRITE_SECURE_SETTINGS + INTERACT_ACROSS_USERS_FULL
    }

    @Override
    public boolean isImeTraceEnabled() throws RemoteException {
        return false;
    }

    @Override
    public void startImeTrace() throws RemoteException {
        AdapterLog.noEquiv(TAG, "startImeTrace: ImeTracing has no OH counterpart");
    }

    @Override
    public void stopImeTrace() throws RemoteException {
        AdapterLog.noEquiv(TAG, "stopImeTrace: ImeTracing has no OH counterpart");
    }

    // ========================================================================
    // Stylus handwriting  (OH IMF has no handwriting delegation API, design 5.8)
    // ========================================================================

    @Override
    public void startStylusHandwriting(IInputMethodClient client) throws RemoteException {
        AdapterLog.noEquiv(TAG, "startStylusHandwriting: no OH IMF counterpart");
    }

    @Override
    public void prepareStylusHandwritingDelegation(IInputMethodClient client, int userId,
            String delegatePackageName, String delegatorPackageName) throws RemoteException {
        AdapterLog.noEquiv(TAG, "prepareStylusHandwritingDelegation: no OH IMF counterpart");
    }

    @Override
    public boolean acceptStylusHandwritingDelegation(IInputMethodClient client, int userId,
            String delegatePackageName, String delegatorPackageName, int flags)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "acceptStylusHandwritingDelegation: no OH IMF counterpart -> false");
        return false;
    }

    /** [NO-EQUIV] acceptStylusHandwritingDelegationAsync - answers false through
     *  the listener, as the synchronous variant does. */
    @Override
    public void acceptStylusHandwritingDelegationAsync(IInputMethodClient client, int userId,
            String delegatePackageName, String delegatorPackageName, int flags,
            com.android.internal.inputmethod.IBooleanListener callback) throws RemoteException {
        AdapterLog.noEquiv(TAG, "acceptStylusHandwritingDelegationAsync: no OH IMF counterpart -> false");
        if (callback != null) callback.onResult(false);
    }

    /** [NO-EQUIV] startConnectionlessStylusHandwriting - OH IMF has no stylus
     *  handwriting recognition entry: reported as UNSUPPORTED. */
    @Override
    public void startConnectionlessStylusHandwriting(IInputMethodClient client, int userId,
            android.view.inputmethod.CursorAnchorInfo cursorAnchorInfo,
            String delegatePackageName, String delegatorPackageName,
            com.android.internal.inputmethod.IConnectionlessHandwritingCallback callback)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "startConnectionlessStylusHandwriting: no OH IMF counterpart -> UNSUPPORTED");
        if (callback != null) {
            callback.onError(android.view.inputmethod.ConnectionlessHandwritingCallback
                    .CONNECTIONLESS_HANDWRITING_ERROR_UNSUPPORTED);
        }
    }

    @Override
    public boolean isStylusHandwritingAvailableAsUser(int userId, boolean connectionless)
            throws RemoteException {
        return false;
    }

    @Override
    public void addVirtualStylusIdForTestSession(IInputMethodClient client) throws RemoteException {
        AdapterLog.noEquiv(TAG, "addVirtualStylusIdForTestSession: no OH IMF counterpart");
    }

    @Override
    public void setStylusWindowIdleTimeoutForTest(IInputMethodClient client, long timeout)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "setStylusWindowIdleTimeoutForTest: no OH IMF counterpart");
    }

    // ========================================================================
    // ImeTracker service  (IMM falls back to ImeTracker.forLogging locally)
    // ========================================================================

    @Override
    public IImeTracker getImeTrackerService() throws RemoteException {
        return null;
    }
}
