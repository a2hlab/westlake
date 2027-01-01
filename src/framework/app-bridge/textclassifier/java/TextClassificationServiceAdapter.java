/*
 * TextClassificationServiceAdapter.java
 *
 * Route B in-process adapter for Context.TEXT_CLASSIFICATION_SERVICE
 * ("textclassification"). Resolves SystemTextClassifier's getServiceOrThrow
 * lookup and immediately replies callback.onFailure() so BlockingCallback falls
 * back to TextClassifier.NO_OP without timing out, while tracking sessions in a
 * bounded LRU store.
 */
package adapter.textclassifier;

import android.os.RemoteException;
import android.service.textclassifier.ITextClassifierCallback;
import android.service.textclassifier.ITextClassifierService;
import android.view.textclassifier.ConversationActions;
import android.view.textclassifier.SelectionEvent;
import android.view.textclassifier.TextClassification;
import android.view.textclassifier.TextClassificationContext;
import android.view.textclassifier.TextClassificationSessionId;
import android.view.textclassifier.TextClassifierEvent;
import android.view.textclassifier.TextLanguage;
import android.view.textclassifier.TextLinks;
import android.view.textclassifier.TextSelection;

import adapter.core.AdapterLog;

import java.util.concurrent.atomic.AtomicBoolean;

public final class TextClassificationServiceAdapter extends ITextClassifierService.Stub {
    private static final String TAG = "OH_TextClassifier";
    private static final TextClassificationServiceAdapter INSTANCE =
            new TextClassificationServiceAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private final TextClassificationLogic mLogic = new TextClassificationLogic();

    private TextClassificationServiceAdapter() {}

    public static TextClassificationServiceAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "textclassification: no system text classifier service; fast-failing to NO_OP fallback");
        }
    }

    private static void failCallback(ITextClassifierCallback callback) {
        if (callback == null) {
            return;
        }
        try {
            callback.onFailure();
        } catch (RemoteException e) {
            AdapterLog.w(TAG, "textclassification callback.onFailure failed: " + e);
        }
    }

    private static String sessionKey(TextClassificationSessionId sessionId) {
        return sessionId == null ? null : sessionId.toString();
    }

    @Override
    public void onSuggestSelection(
            TextClassificationSessionId sessionId,
            TextSelection.Request request,
            ITextClassifierCallback callback) throws RemoteException {
        logDeferredOnce();
        failCallback(callback);
    }

    @Override
    public void onClassifyText(
            TextClassificationSessionId sessionId,
            TextClassification.Request request,
            ITextClassifierCallback callback) throws RemoteException {
        logDeferredOnce();
        failCallback(callback);
    }

    @Override
    public void onGenerateLinks(
            TextClassificationSessionId sessionId,
            TextLinks.Request request,
            ITextClassifierCallback callback) throws RemoteException {
        logDeferredOnce();
        failCallback(callback);
    }

    @Override
    public void onSelectionEvent(
            TextClassificationSessionId sessionId, SelectionEvent event) throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void onTextClassifierEvent(
            TextClassificationSessionId sessionId, TextClassifierEvent event)
            throws RemoteException {
        logDeferredOnce();
    }

    @Override
    public void onCreateTextClassificationSession(
            TextClassificationContext classificationContext,
            TextClassificationSessionId sessionId) throws RemoteException {
        logDeferredOnce();
        mLogic.onCreateSession(sessionKey(sessionId));
    }

    @Override
    public void onDestroyTextClassificationSession(
            TextClassificationSessionId sessionId) throws RemoteException {
        logDeferredOnce();
        mLogic.onDestroySession(sessionKey(sessionId));
    }

    @Override
    public void onDetectLanguage(
            TextClassificationSessionId sessionId,
            TextLanguage.Request request,
            ITextClassifierCallback callback) throws RemoteException {
        logDeferredOnce();
        failCallback(callback);
    }

    @Override
    public void onSuggestConversationActions(
            TextClassificationSessionId sessionId,
            ConversationActions.Request request,
            ITextClassifierCallback callback) throws RemoteException {
        logDeferredOnce();
        failCallback(callback);
    }

    @Override
    public void onConnectedStateChanged(int connected) throws RemoteException {
        logDeferredOnce();
    }
}
