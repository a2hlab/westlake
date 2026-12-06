/*
 * OhImeSession.java
 *
 * In-process IInputMethodSession handed to AOSP InputMethodManager inside
 * InputBindResult.method (design input_method_adapter_design_v2 5.5).
 * AOSP's InputMethodManager calls these on the App main thread while holding
 * its own lock, so nothing here may touch OH IPC directly: every call is
 * turned into a post on InputMethodManagerAdapter's "OhImeClient" thread
 * (design invariant I4).
 *
 * One instance per binding; the generation number lets the adapter ignore
 * calls from a session that has already been replaced.
 */
package adapter.window;

import adapter.core.AdapterLog;
import android.graphics.Matrix;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.RemoteException;
import android.view.inputmethod.CompletionInfo;
import android.view.inputmethod.CursorAnchorInfo;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.ExtractedText;

import com.android.internal.inputmethod.IInputMethodSession;
import com.android.internal.inputmethod.IRemoteInputConnection;

public final class OhImeSession extends IInputMethodSession.Stub {

    private static final String TAG = "OH_IMMAdapter";

    private final InputMethodManagerAdapter mAdapter;
    private final int mGeneration;
    private volatile boolean mFinished;

    OhImeSession(InputMethodManagerAdapter adapter, int generation) {
        mAdapter = adapter;
        mGeneration = generation;
    }

    int generation() {
        return mGeneration;
    }

    private boolean live() {
        return !mFinished && mAdapter.isCurrentGeneration(mGeneration);
    }

    // ------------------------------------------------------------------
    // Text / selection sync: App -> OH IME
    // ------------------------------------------------------------------

    @Override
    public void updateSelection(int oldSelStart, int oldSelEnd, int newSelStart, int newSelEnd,
            int candidatesStart, int candidatesEnd) throws RemoteException {
        if (!live()) return;
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, "session.updateSelection " + oldSelStart + "," + oldSelEnd + " -> "
                    + newSelStart + "," + newSelEnd + " cand=" + candidatesStart + "," + candidatesEnd);
        }
        // OH OnSelectionChange wants the text too (design 3.1 D3): pull it
        // asynchronously from the editor, then forward on the IME thread.
        final InputMethodManagerAdapter.Binding b = mAdapter.currentBinding();
        if (b == null || b.generation != mGeneration) return;
        ImeTextListenerBridge.fetchSurroundingText(b, (text, selStart, selEnd) ->
                mAdapter.onSelectionChanged(mGeneration, text,
                        newSelStart >= 0 ? newSelStart : selStart,
                        newSelEnd >= 0 ? newSelEnd : selEnd));
    }

    @Override
    public void updateCursorAnchorInfo(CursorAnchorInfo info) throws RemoteException {
        if (!live() || info == null) return;
        final float x = info.getInsertionMarkerHorizontal();
        final float top = info.getInsertionMarkerTop();
        final float bottom = info.getInsertionMarkerBottom();
        if (Float.isNaN(x) || Float.isNaN(top) || Float.isNaN(bottom)) return;
        // Insertion marker is in local coordinates; the matrix maps it to
        // screen space, which is what OH CursorInfo carries.
        final Matrix m = info.getMatrix();
        final float[] pts = { x, top, x, bottom };
        if (m != null) m.mapPoints(pts);
        final double left = pts[0];
        final double t = Math.min(pts[1], pts[3]);
        final double h = Math.abs(pts[3] - pts[1]);
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, "session.updateCursorAnchorInfo -> OnCursorUpdate(" + left + "," + t
                    + ",2," + h + ")");
        }
        mAdapter.onCursorChanged(mGeneration, left, t, 2.0, h);
    }

    @Override
    public void updateCursor(Rect newCursor) throws RemoteException {
        if (!live() || newCursor == null) return;
        mAdapter.onCursorChanged(mGeneration, newCursor.left, newCursor.top,
                Math.max(1, newCursor.width()), newCursor.height());
    }

    // ------------------------------------------------------------------
    // Session lifecycle
    // ------------------------------------------------------------------

    @Override
    public void finishInput() throws RemoteException {
        if (!live()) return;
        AdapterLog.bridged(TAG, "session.finishInput -> Close");
        mAdapter.onFinishInput(mGeneration, "finishInput");
    }

    @Override
    public void finishSession() throws RemoteException {
        if (mFinished) return;
        mFinished = true;
        AdapterLog.bridged(TAG, "session.finishSession -> Close");
        mAdapter.onFinishInput(mGeneration, "finishSession");
    }

    @Override
    public void invalidateInput(EditorInfo editorInfo, IRemoteInputConnection inputConnection,
            int sessionId) throws RemoteException {
        if (!live()) return;
        mAdapter.onInvalidateInput(mGeneration, editorInfo, inputConnection, sessionId);
    }

    // ------------------------------------------------------------------
    // Faces OH has no counterpart for (design 5.5 / 5.8)
    // ------------------------------------------------------------------

    @Override
    public void appPrivateCommand(String action, Bundle data) throws RemoteException {
        if (!live()) return;
        mAdapter.onAppPrivateCommand(mGeneration, action, data);
    }

    @Override
    public void viewClicked(boolean focusChanged) throws RemoteException {
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, "session.viewClicked(focusChanged=" + focusChanged + "): no OH counterpart");
        }
    }

    @Override
    public void displayCompletions(CompletionInfo[] completions) throws RemoteException {
        AdapterLog.noEquiv(TAG, "session.displayCompletions: OH IME panel takes no host-provided candidates");
    }

    @Override
    public void updateExtractedText(int token, ExtractedText text) throws RemoteException {
        AdapterLog.noEquiv(TAG, "session.updateExtractedText: OH has no full-screen extract mode");
    }

    @Override
    public void removeImeSurface() throws RemoteException {
        if (AdapterLog.on(AdapterLog.DEBUG)) {
            AdapterLog.d(TAG, "session.removeImeSurface: OH panel surface is the IME's, no-op");
        }
    }
}
