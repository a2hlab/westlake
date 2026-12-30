/*
 * AutofillManagerAdapter.java
 *
 * Routes Context.AUTOFILL_MANAGER_SERVICE ("autofill") -> IAutoFillManager.
 *
 * Implements all 32 AOSP 17 IAutoFillManager methods with honest 0-service
 * semantics. Crucially, every method taking an IResultReceiver invokes
 * receiver.send(...) immediately so AutofillManager's SyncResultReceiver never
 * blocks the UI thread waiting for a 5-second timeout.
 */
package adapter.autofill;

import android.content.ComponentName;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.UserHandle;
import android.service.autofill.Dataset;
import android.service.autofill.UserData;
import android.view.autofill.AutofillId;
import android.view.autofill.AutofillValue;
import android.view.autofill.IAutoFillManager;
import android.view.autofill.IAutoFillManagerClient;

import com.android.internal.os.IResultReceiver;

import adapter.core.AdapterLog;

import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class AutofillManagerAdapter
        extends IAutoFillManager.Stub
        implements IAutoFillManager {

    private static final String TAG = "OH_Autofill";

    private static volatile AutofillManagerAdapter sInstance;

    public static AutofillManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (AutofillManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new AutofillManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private final AutofillLogic mLogic = new AutofillLogic(new AutofillLogic.Host() {
        @Override
        public int myUserId() {
            return UserHandle.myUserId();
        }

        @Override
        public SecurityException systemOnly(String method) {
            return AdapterLog.systemOnly(TAG, method);
        }
    });

    private AutofillManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"autofill\"; honest 0-service AOSP 17 baseline)");
    }

    private static void reply(IResultReceiver receiver, int resultCode, Bundle data)
            throws RemoteException {
        if (receiver != null) {
            receiver.send(resultCode, data);
        }
    }

    @Override
    public void addClient(IAutoFillManagerClient client, ComponentName componentName,
            int userId, IResultReceiver result, boolean forAugmentedAutofillOnly)
            throws RemoteException {
        int flags = mLogic.addClientFlags(userId);
        reply(result, flags, null);
    }

    @Override
    public void removeClient(IAutoFillManagerClient client, int userId) throws RemoteException {
        mLogic.removeClient(userId);
    }

    @Override
    public void startSession(IBinder activityToken, IBinder clientCallback, AutofillId id,
            Rect bounds, AutofillValue value, int userId, boolean hasCallback, int flags,
            ComponentName componentName, boolean compatMode, IResultReceiver result)
            throws RemoteException {
        int sessionId = mLogic.startSessionResult(userId);
        reply(result, sessionId, null);
    }

    @Override
    public void getFillEventHistory(IResultReceiver result) throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }

    @Override
    public void restoreSession(int sessionId, IBinder activityToken, IBinder appCallback,
            IResultReceiver result) throws RemoteException {
        reply(result, mLogic.restoreSessionResult(), null);
    }

    @Override
    public void updateSession(int sessionId, AutofillId id, Rect bounds, AutofillValue value,
            int action, int flags, int userId) throws RemoteException {
        mLogic.enforceSessionUser(userId, "updateSession");
    }

    @Override
    public void setAutofillFailure(int sessionId, List<AutofillId> ids,
            boolean isRefill, int userId) throws RemoteException {
        mLogic.enforceSessionUser(userId, "setAutofillFailure");
    }

    @Override
    public void setViewAutofilled(int sessionId, AutofillId id, int userId)
            throws RemoteException {
        mLogic.enforceSessionUser(userId, "setViewAutofilled");
    }

    @Override
    public void finishSession(int sessionId, int userId, int commitReason)
            throws RemoteException {
        mLogic.enforceSessionUser(userId, "finishSession");
    }

    @Override
    public void cancelSession(int sessionId, int userId) throws RemoteException {
        mLogic.enforceSessionUser(userId, "cancelSession");
    }

    @Override
    public void setAuthenticationResult(Bundle data, int sessionId, int authenticationId,
            int userId) throws RemoteException {
        mLogic.enforceSessionUser(userId, "setAuthenticationResult");
    }

    @Override
    public void setHasCallback(int sessionId, int userId, boolean hasIt) throws RemoteException {
        mLogic.enforceSessionUser(userId, "setHasCallback");
    }

    @Override
    public void disableOwnedAutofillServices(int userId) throws RemoteException {
        mLogic.enforceOwnUser(userId, "disableOwnedAutofillServices");
        // Caller owns no active autofill service -> safe AOSP no-op.
    }

    @Override
    public void isServiceSupported(int userId, IResultReceiver result) throws RemoteException {
        reply(result, mLogic.isServiceSupportedResult(userId), null);
    }

    @Override
    public void isServiceEnabled(int userId, String packageName, IResultReceiver result)
            throws RemoteException {
        reply(result, mLogic.isServiceEnabledResult(userId, packageName), null);
    }

    @Override
    public void onPendingSaveUi(int operation, IBinder token) throws RemoteException {
        // No pending save UI when no autofill service is active.
    }

    @Override
    public void getUserData(IResultReceiver result) throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }

    @Override
    public void getUserDataId(IResultReceiver result) throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }

    @Override
    public void setUserData(UserData userData) throws RemoteException {
        // AOSP ignores setUserData when caller is not the active autofill service; fail closed.
        mLogic.rejectPrivilegedMutator("setUserData");
    }

    @Override
    public void isFieldClassificationEnabled(IResultReceiver result) throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }

    @Override
    public void getAutofillServiceComponentName(IResultReceiver result) throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }

    @Override
    public void getAvailableFieldClassificationAlgorithms(IResultReceiver result)
            throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }

    @Override
    public void getDefaultFieldClassificationAlgorithm(IResultReceiver result)
            throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }

    @Override
    public void setAugmentedAutofillWhitelist(List<String> packages,
            List<ComponentName> activities, IResultReceiver result) throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }

    @Override
    public void notifyImeAnimationStart(int sessionId, long startTimeMs, int userId)
            throws RemoteException {
        mLogic.enforceSessionUser(userId, "notifyImeAnimationStart");
    }

    @Override
    public void notifyImeAnimationEnd(int sessionId, long endTimeMs, int userId)
            throws RemoteException {
        mLogic.enforceSessionUser(userId, "notifyImeAnimationEnd");
    }

    @Override
    public void notifyViewEnteredIgnoredDuringAuthCount(int sessionId, int userId)
            throws RemoteException {
        mLogic.enforceSessionUser(userId, "notifyViewEnteredIgnoredDuringAuthCount");
    }

    @Override
    public void notifyNotExpiringResponseDuringAuth(int sessionId, int userId)
            throws RemoteException {
        mLogic.enforceSessionUser(userId, "notifyNotExpiringResponseDuringAuth");
    }

    @Override
    public void setAutofillIdsAttemptedForRefill(int sessionId, List<AutofillId> ids, int userId)
            throws RemoteException {
        mLogic.enforceSessionUser(userId, "setAutofillIdsAttemptedForRefill");
    }

    @Override
    public void autofillRemoteApp(IBinder activityToken, int sessionId, AutofillId id,
            AutofillValue value, int userId) throws RemoteException {
        mLogic.rejectPrivilegedMutator("autofillRemoteApp");
    }

    @Override
    public void notifySystemInlineSuggestions(int sessionId, List<Dataset> datasets, int userId)
            throws RemoteException {
        mLogic.enforceSessionUser(userId, "notifySystemInlineSuggestions");
    }

    @Override
    public void getNoiseInjectionMasterSeed(IResultReceiver result) throws RemoteException {
        reply(result, AutofillLogic.RESULT_DISABLED, null);
    }
}
