/*
 * TranslationManagerAdapter.java
 *
 * Route B in-process adapter for Context.TRANSLATION_MANAGER_SERVICE ("translation").
 * Immediately resolves synchronous capability/session/settings ResultReceiver calls
 * with honest unavailable status (preventing SYNC_CALLS_TIMEOUT_MS hangs), tracks
 * capability & UI-state callbacks in bounded LRU maps with own-user isolation, and
 * fails closed on privileged updateUiTranslationState.
 */
package adapter.translation;

import android.content.ComponentName;
import android.os.IBinder;
import android.os.IRemoteCallback;
import android.os.RemoteException;
import android.os.ResultReceiver;
import android.os.UserHandle;
import android.view.autofill.AutofillId;
import android.view.translation.ITranslationManager;
import android.view.translation.TranslationContext;
import android.view.translation.TranslationSpec;
import android.view.translation.UiTranslationSpec;

import com.android.internal.os.IResultReceiver;

import adapter.core.AdapterLog;

import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class TranslationManagerAdapter extends ITranslationManager.Stub {
    private static final String TAG = "OH_Translation";
    private static final TranslationManagerAdapter INSTANCE = new TranslationManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private final TranslationLogic<IRemoteCallback> mLogic = new TranslationLogic<>();

    private TranslationManagerAdapter() {}

    public static TranslationManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "translation: no on-device translation service; returning honest unavailable baseline");
        }
    }

    private static int myUserId() {
        return UserHandle.myUserId();
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException(
                "TranslationManager." + method + " requires MANAGE_UI_TRANSLATION privilege");
    }

    private static Object callbackKey(IRemoteCallback callback) {
        return callback == null ? null : callback.asBinder();
    }

    @Override
    public void onTranslationCapabilitiesRequest(
            int sourceFormat, int targetFormat, ResultReceiver receiver, int userId)
            throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        if (receiver != null) {
            receiver.send(TranslationLogic.STATUS_SYNC_CALL_FAIL, null);
        }
    }

    @Override
    public void registerTranslationCapabilityCallback(IRemoteCallback callback, int userId)
            throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        mLogic.registerCapabilityCallback(callbackKey(callback), callback);
    }

    @Override
    public void unregisterTranslationCapabilityCallback(IRemoteCallback callback, int userId)
            throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        mLogic.unregisterCapabilityCallback(callbackKey(callback));
    }

    @Override
    public void onSessionCreated(
            TranslationContext translationContext,
            int sessionId,
            IResultReceiver receiver,
            int userId) throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        if (receiver != null) {
            try {
                receiver.send(TranslationLogic.STATUS_SYNC_CALL_FAIL, null);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "onSessionCreated receiver.send failed: " + e);
            }
        }
    }

    @Override
    public void updateUiTranslationState(
            int state,
            TranslationSpec sourceSpec,
            TranslationSpec targetSpec,
            List<AutofillId> viewIds,
            IBinder token,
            int taskId,
            UiTranslationSpec uiTranslationSpec,
            int userId) throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        throw denySystemOnly("updateUiTranslationState");
    }

    @Override
    public void registerUiTranslationStateCallback(IRemoteCallback callback, int userId)
            throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        mLogic.registerUiStateCallback(callbackKey(callback), callback);
    }

    @Override
    public void unregisterUiTranslationStateCallback(IRemoteCallback callback, int userId)
            throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        mLogic.unregisterUiStateCallback(callbackKey(callback));
    }

    @Override
    public void getServiceSettingsActivity(IResultReceiver result, int userId)
            throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        if (result != null) {
            try {
                result.send(0, null);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "getServiceSettingsActivity result.send failed: " + e);
            }
        }
    }

    @Override
    public void onTranslationFinished(
            boolean activityDestroyed, IBinder token, ComponentName componentName, int userId)
            throws RemoteException {
        TranslationLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
    }
}
