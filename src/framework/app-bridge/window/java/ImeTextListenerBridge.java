/*
 * ImeTextListenerBridge.java
 *
 * IME -> App direction (design input_method_adapter_design_v2 5.6): the Java
 * target of window/jni/oh_ime_client.cpp's OhTextListener.  Every OH
 * OnTextChangedListener callback lands on one of the static methods below
 * (called on an OH IPC thread, design invariant I5) and is translated into
 * the AOSP IRemoteInputConnection call the editor understands.  The
 * IRemoteInputConnection object is the App's own RemoteInputConnectionImpl
 * (same process, no binder), which posts to the editor's handler by itself;
 * only the synchronous Get* calls wait here, on an AndroidFuture, with the
 * same 2000 ms bound AOSP's IME-side RemoteInputConnection uses.
 *
 * Every call carries an InputConnectionCommandHeader built from the
 * binding's current sessionId (design 2.5); a stale sessionId is dropped by
 * the editor, which is exactly the AOSP contract.
 */
package adapter.window;

import adapter.core.AdapterLog;
import android.os.Bundle;
import android.os.RemoteException;
import android.os.SystemClock;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.view.inputmethod.SurroundingText;

import com.android.internal.infra.AndroidFuture;
import com.android.internal.inputmethod.IRemoteInputConnection;
import com.android.internal.inputmethod.InputConnectionCommandHeader;

import java.util.concurrent.TimeUnit;

public final class ImeTextListenerBridge {

    private static final String TAG = "OH_IMMAdapter";

    /** android.inputmethodservice.RemoteInputConnection.MAX_WAIT_TIME_MILLIS. */
    private static final long MAX_WAIT_MS = 2000;
    /** Bound for the text pulled on selection sync (design 5.5). */
    private static final int SYNC_TEXT_BOUND = 4096;

    // OH EnterKeyType (input_method_utils.h)
    private static final int ENTER_UNSPECIFIED = 0;
    private static final int ENTER_NONE = 1;
    private static final int ENTER_PREVIOUS = 7;
    private static final int ENTER_NEW_LINE = 8;
    // OH Direction (input_method_utils.h)
    private static final int DIR_UP = 1;
    private static final int DIR_DOWN = 2;
    private static final int DIR_LEFT = 3;
    private static final int DIR_RIGHT = 4;
    // OH ExtendAction
    private static final int EXT_SELECT_ALL = 0;
    private static final int EXT_CUT = 3;
    private static final int EXT_COPY = 4;
    private static final int EXT_PASTE = 5;
    // OH KeyboardStatus
    private static final int KBD_HIDE = 1;
    private static final int KBD_SHOW = 2;
    // OH MMI KeyEvent::KEYCODE_DPAD_* (key_event.cpp); HandleSelect's keyCode
    // is CURSOR_DIRECTION_BASE_VALUE(2011) + Direction, i.e. these four.
    private static final int OH_KEYCODE_DPAD_UP = 2012;
    private static final int OH_KEYCODE_DPAD_DOWN = 2013;
    private static final int OH_KEYCODE_DPAD_LEFT = 2014;
    private static final int OH_KEYCODE_DPAD_RIGHT = 2015;

    private static final int NO_ERROR = 0;
    private static final int ERROR_NOT_EDITABLE = -1;

    private ImeTextListenerBridge() {}

    interface SelectionSink {
        void onText(String text, int selStart, int selEnd);
    }

    private static InputMethodManagerAdapter.Binding binding(String what) {
        InputMethodManagerAdapter.Binding b = InputMethodManagerAdapter.getInstance().currentBinding();
        if (b == null) {
            AdapterLog.w(TAG, "IME->App " + what + " with no live binding, dropped");
        }
        return b;
    }

    private static InputConnectionCommandHeader header(InputMethodManagerAdapter.Binding b) {
        return new InputConnectionCommandHeader(b.sessionId);
    }

    // ------------------------------------------------------------------
    // Helpers used by the adapter / session (App -> IME support)
    // ------------------------------------------------------------------

    /** Pull surrounding text asynchronously; sink gets absolute selection indices. */
    static void fetchSurroundingText(InputMethodManagerAdapter.Binding b, SelectionSink sink) {
        try {
            AndroidFuture<SurroundingText> f = new AndroidFuture<>();
            b.ic.getSurroundingText(header(b), SYNC_TEXT_BOUND, SYNC_TEXT_BOUND, 0, f);
            f.whenComplete((st, err) -> {
                if (err != null || st == null) {
                    if (AdapterLog.on(AdapterLog.DEBUG)) {
                        AdapterLog.d(TAG, "getSurroundingText failed: " + err);
                    }
                    return;
                }
                CharSequence t = st.getText();
                int off = st.getOffset();
                sink.onText(t == null ? "" : t.toString(),
                        off + st.getSelectionStart(), off + st.getSelectionEnd());
            });
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "getSurroundingText threw", e);
        }
    }

    static void resyncSelection(InputMethodManagerAdapter.Binding b) {
        fetchSurroundingText(b, (text, s, e) ->
                InputMethodManagerAdapter.getInstance().onSelectionChanged(b.generation, text, s, e));
    }

    /** Standard AOSP-IME opening move so the editor reports CursorAnchorInfo. */
    static void requestCursorUpdates(InputMethodManagerAdapter.Binding b) {
        try {
            AndroidFuture<Boolean> f = new AndroidFuture<>();
            b.ic.requestCursorUpdates(header(b),
                    InputConnection.CURSOR_UPDATE_IMMEDIATE | InputConnection.CURSOR_UPDATE_MONITOR,
                    0 /* imeDisplayId */, f);
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "requestCursorUpdates threw", e);
        }
        resyncSelection(b);
    }

    // ------------------------------------------------------------------
    // OnTextChangedListener -> IRemoteInputConnection (called from JNI)
    // ------------------------------------------------------------------

    static void insertText(String text) {
        InputMethodManagerAdapter.Binding b = binding("InsertText");
        if (b == null) return;
        try {
            b.ic.commitText(header(b), text, 1);
            if (AdapterLog.on(AdapterLog.DEBUG)) {
                AdapterLog.d(TAG, "InsertText(" + text.length() + " chars) -> commitText");
            }
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "commitText threw", e);
        }
    }

    static void deleteBackward(int length) {
        InputMethodManagerAdapter.Binding b = binding("DeleteBackward");
        if (b == null) return;
        try {
            b.ic.deleteSurroundingText(header(b), Math.max(0, length), 0);
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "deleteSurroundingText threw", e);
        }
    }

    static void deleteForward(int length) {
        InputMethodManagerAdapter.Binding b = binding("DeleteForward");
        if (b == null) return;
        try {
            b.ic.deleteSurroundingText(header(b), 0, Math.max(0, length));
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "deleteSurroundingText threw", e);
        }
    }

    /**
     * Mirrors InputMethodService.sendDefaultEditorAction: an explicit actionId
     * wins, then the imeOptions action, else the Enter key.  OH NEW_LINE is
     * always the Enter key.
     */
    static void sendFunctionKey(int enterKeyType) {
        InputMethodManagerAdapter.Binding b = binding("SendFunctionKey");
        if (b == null) return;
        final EditorInfo ei = b.editorInfo;
        try {
            if (enterKeyType != ENTER_NEW_LINE && ei != null) {
                if (ei.actionId != 0) {
                    AdapterLog.bridged(TAG, "SendFunctionKey(" + enterKeyType
                            + ") -> performEditorAction(actionId=" + ei.actionId + ")");
                    b.ic.performEditorAction(header(b), ei.actionId);
                    return;
                }
                final int action = ei.imeOptions & EditorInfo.IME_MASK_ACTION;
                if (action != EditorInfo.IME_ACTION_UNSPECIFIED && action != EditorInfo.IME_ACTION_NONE
                        && (ei.imeOptions & EditorInfo.IME_FLAG_NO_ENTER_ACTION) == 0) {
                    AdapterLog.bridged(TAG, "SendFunctionKey(" + enterKeyType
                            + ") -> performEditorAction(" + action + ")");
                    b.ic.performEditorAction(header(b), action);
                    return;
                }
            }
            AdapterLog.bridged(TAG, "SendFunctionKey(" + enterKeyType + ") -> KEYCODE_ENTER");
            sendDownUp(b, KeyEvent.KEYCODE_ENTER, 0);
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "SendFunctionKey threw", e);
        }
    }

    static void moveCursor(int direction) {
        InputMethodManagerAdapter.Binding b = binding("MoveCursor");
        if (b == null) return;
        int code = dpadFor(direction);
        if (code == 0) return;
        try {
            sendDownUp(b, code, 0);
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "MoveCursor threw", e);
        }
    }

    private static int dpadFor(int direction) {
        switch (direction) {
            case DIR_UP: return KeyEvent.KEYCODE_DPAD_UP;
            case DIR_DOWN: return KeyEvent.KEYCODE_DPAD_DOWN;
            case DIR_LEFT: return KeyEvent.KEYCODE_DPAD_LEFT;
            case DIR_RIGHT: return KeyEvent.KEYCODE_DPAD_RIGHT;
            default: return 0;
        }
    }

    static void setSelection(int start, int end) {
        InputMethodManagerAdapter.Binding b = binding("HandleSetSelection");
        if (b == null) return;
        try {
            b.ic.setSelection(header(b), start, end);
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "setSelection threw", e);
        }
    }

    /** OH SelectByMovement: extend the selection by cursorMoveSkip steps in a direction. */
    static void select(int ohKeyCode, int cursorMoveSkip) {
        InputMethodManagerAdapter.Binding b = binding("HandleSelect");
        if (b == null) return;
        int code;
        switch (ohKeyCode) {
            case OH_KEYCODE_DPAD_UP: code = KeyEvent.KEYCODE_DPAD_UP; break;
            case OH_KEYCODE_DPAD_DOWN: code = KeyEvent.KEYCODE_DPAD_DOWN; break;
            case OH_KEYCODE_DPAD_LEFT: code = KeyEvent.KEYCODE_DPAD_LEFT; break;
            case OH_KEYCODE_DPAD_RIGHT: code = KeyEvent.KEYCODE_DPAD_RIGHT; break;
            default:
                AdapterLog.w(TAG, "HandleSelect: unknown OH keyCode " + ohKeyCode);
                return;
        }
        final int steps = Math.max(1, cursorMoveSkip);
        try {
            for (int i = 0; i < steps; i++) {
                sendDownUp(b, code, KeyEvent.META_SHIFT_ON | KeyEvent.META_SHIFT_LEFT_ON);
            }
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "HandleSelect threw", e);
        }
    }

    static void extendAction(int action) {
        InputMethodManagerAdapter.Binding b = binding("HandleExtendAction");
        if (b == null) return;
        int id;
        switch (action) {
            case EXT_SELECT_ALL: id = android.R.id.selectAll; break;
            case EXT_CUT: id = android.R.id.cut; break;
            case EXT_COPY: id = android.R.id.copy; break;
            case EXT_PASTE: id = android.R.id.paste; break;
            default:
                AdapterLog.w(TAG, "HandleExtendAction: unknown action " + action);
                return;
        }
        try {
            b.ic.performContextMenuAction(header(b), id);
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "performContextMenuAction threw", e);
        }
    }

    static String leftText(int length) {
        InputMethodManagerAdapter.Binding b = binding("GetLeftTextOfCursor");
        if (b == null) return "";
        try {
            AndroidFuture<CharSequence> f = new AndroidFuture<>();
            b.ic.getTextBeforeCursor(header(b), Math.max(0, length), 0, f);
            CharSequence t = f.get(MAX_WAIT_MS, TimeUnit.MILLISECONDS);
            return t == null ? "" : t.toString();
        } catch (Exception e) {
            AdapterLog.w(TAG, "getTextBeforeCursor failed/timed out: " + e);
            return "";
        }
    }

    static String rightText(int length) {
        InputMethodManagerAdapter.Binding b = binding("GetRightTextOfCursor");
        if (b == null) return "";
        try {
            AndroidFuture<CharSequence> f = new AndroidFuture<>();
            b.ic.getTextAfterCursor(header(b), Math.max(0, length), 0, f);
            CharSequence t = f.get(MAX_WAIT_MS, TimeUnit.MILLISECONDS);
            return t == null ? "" : t.toString();
        } catch (Exception e) {
            AdapterLog.w(TAG, "getTextAfterCursor failed/timed out: " + e);
            return "";
        }
    }

    static int textIndexAtCursor() {
        InputMethodManagerAdapter.Binding b = binding("GetTextIndexAtCursor");
        if (b == null) return 0;
        try {
            AndroidFuture<SurroundingText> f = new AndroidFuture<>();
            b.ic.getSurroundingText(header(b), 0, 0, 0, f);
            SurroundingText st = f.get(MAX_WAIT_MS, TimeUnit.MILLISECONDS);
            return st == null ? 0 : st.getOffset() + st.getSelectionStart();
        } catch (Exception e) {
            AdapterLog.w(TAG, "getSurroundingText failed/timed out: " + e);
            return 0;
        }
    }

    static int setPreviewText(String text, int start, int end) {
        InputMethodManagerAdapter.Binding b = binding("SetPreviewText");
        if (b == null) return ERROR_NOT_EDITABLE;
        try {
            if (start >= 0 && end >= start) {
                b.ic.setComposingRegion(header(b), start, end);
            }
            b.ic.setComposingText(header(b), text, 1);
            return NO_ERROR;
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "setComposingText threw", e);
            return ERROR_NOT_EDITABLE;
        }
    }

    static void finishTextPreview() {
        // OH IMC calls FinishTextPreview on the listener from its own
        // OnInputStop teardown, i.e. AFTER the binding was reset by
        // finishInput/Close (design 1.2).  Reaching here with no binding is
        // the expected order, not a lost event -- DEBUG, not the WARN that
        // binding() gives every other callback.
        InputMethodManagerAdapter.Binding b = InputMethodManagerAdapter.getInstance().currentBinding();
        if (b == null) {
            if (AdapterLog.on(AdapterLog.DEBUG)) {
                AdapterLog.d(TAG, "FinishTextPreview after unbind (OH OnInputStop teardown), nothing to do");
            }
            return;
        }
        try {
            b.ic.finishComposingText(header(b));
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "finishComposingText threw", e);
        }
    }

    static void keyboardStatus(int status) {
        if (status == KBD_SHOW || status == KBD_HIDE) {
            InputMethodManagerAdapter.getInstance().onKeyboardStatus(status == KBD_SHOW);
        }
    }

    static void keyboardHeight(int height) {
        InputMethodManagerAdapter.getInstance().onKeyboardHeight(height);
    }

    static void onDetach() {
        AdapterLog.bridged(TAG, "OnDetach from IME -> unbind");
        InputMethodManagerAdapter.getInstance().onImeDetached();
    }

    static int privateCommand(String[] keys, String[] values) {
        InputMethodManagerAdapter.Binding b = binding("ReceivePrivateCommand");
        if (b == null) return ERROR_NOT_EDITABLE;
        Bundle data = new Bundle();
        if (keys != null && values != null) {
            for (int i = 0; i < keys.length && i < values.length; i++) {
                if (keys[i] != null) data.putString(keys[i], values[i]);
            }
        }
        try {
            b.ic.performPrivateCommand(header(b), "ohos.imf.privateCommand", data);
            return NO_ERROR;
        } catch (RemoteException | RuntimeException e) {
            AdapterLog.w(TAG, "performPrivateCommand threw", e);
            return ERROR_NOT_EDITABLE;
        }
    }

    // ------------------------------------------------------------------
    // Key synthesis (InputMethodService.sendDownUpKeyEvents shape)
    // ------------------------------------------------------------------

    private static void sendDownUp(InputMethodManagerAdapter.Binding b, int keyCode, int metaState)
            throws RemoteException {
        final long now = SystemClock.uptimeMillis();
        final int flags = KeyEvent.FLAG_SOFT_KEYBOARD | KeyEvent.FLAG_KEEP_TOUCH_MODE;
        b.ic.sendKeyEvent(header(b), new KeyEvent(now, now, KeyEvent.ACTION_DOWN, keyCode, 0,
                metaState, KeyCharacterMap.VIRTUAL_KEYBOARD, 0, flags));
        b.ic.sendKeyEvent(header(b), new KeyEvent(now, SystemClock.uptimeMillis(),
                KeyEvent.ACTION_UP, keyCode, 0, metaState, KeyCharacterMap.VIRTUAL_KEYBOARD, 0, flags));
    }
}
