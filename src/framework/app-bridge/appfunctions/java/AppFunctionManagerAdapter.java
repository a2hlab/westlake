package adapter.appfunctions;

import adapter.core.AdapterLog;
import android.app.ActivityThread;
import android.app.appfunctions.AppFunctionActivityId;
import android.app.appfunctions.AppFunctionAidlSearchSpec;
import android.app.appfunctions.AppFunctionName;
import android.app.appfunctions.ExecuteAppFunctionAidlRequest;
import android.app.appfunctions.IAppFunctionExecutor;
import android.app.appfunctions.IAppFunctionManager;
import android.app.appfunctions.IExecuteAppFunctionCallback;
import android.app.appfunctions.IGetAppFunctionActivityStatesCallback;
import android.app.appfunctions.IGetAppFunctionStatesCallback;
import android.app.appfunctions.IIsAppFunctionEnabledCallback;
import android.app.appfunctions.IObserveAppFunctionChangesCallback;
import android.app.appfunctions.IOnAppFunctionAccessChangeListener;
import android.app.appfunctions.ISetAppFunctionEnabledCallback;
import android.content.Intent;
import android.os.Binder;
import android.os.IBinder;
import android.os.ICancellationSignal;
import android.os.ParcelableException;
import android.os.RemoteException;
import android.os.UserHandle;

import java.util.Collections;
import java.util.List;

/**
 * In-process AOSP 17 {@link IAppFunctionManager} adapter for
 * {@code Context.APP_FUNCTION_SERVICE} ({@code "app_function"}).
 */
public final class AppFunctionManagerAdapter extends IAppFunctionManager.Stub {
    private static final String TAG = "AppFunctionManagerAdapter";
    private static volatile AppFunctionManagerAdapter sInstance;

    public static AppFunctionManagerAdapter getInstance() {
        AppFunctionManagerAdapter inst = sInstance;
        if (inst == null) {
            synchronized (AppFunctionManagerAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new AppFunctionManagerAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private AppFunctionManagerAdapter() {}

    private static String ownPackage() {
        return ActivityThread.currentPackageName();
    }

    private static int ownUserId() {
        return UserHandle.getUserId(Binder.getCallingUid());
    }

    private static void requireUserHandle(UserHandle userHandle) {
        if (userHandle == null) {
            throw new IllegalArgumentException("userHandle must not be null");
        }
        AppFunctionLogic.requireOwnUser(userHandle.getIdentifier(), ownUserId());
    }

    @Override
    public ICancellationSignal executeAppFunction(ExecuteAppFunctionAidlRequest request,
            IExecuteAppFunctionCallback callback) {
        throw AdapterLog.systemOnly(TAG, "executeAppFunction");
    }

    @Override
    public void observeAppFunctions(AppFunctionAidlSearchSpec aidlSearchSpec,
            IObserveAppFunctionChangesCallback callback) {
        throw AdapterLog.systemOnly(TAG, "observeAppFunctions");
    }

    @Override
    public void unregisterAppFunctionObserver(String callingPackage, UserHandle userHandle,
            IObserveAppFunctionChangesCallback callback) {
        throw AdapterLog.systemOnly(TAG, "unregisterAppFunctionObserver");
    }

    @Override
    public void isAppFunctionEnabled(String callingPackage, String targetPackage,
            String functionIdentifier, UserHandle userHandle,
            IIsAppFunctionEnabledCallback callback) throws RemoteException {
        requireUserHandle(userHandle);
        boolean enabled = AppFunctionLogic.checkEnabledOwnOrThrow(
                callingPackage, targetPackage, ownPackage());
        if (callback != null) {
            callback.onSuccess(enabled);
        }
    }

    @Override
    public void setAppFunctionEnabled(String callingPackage, String functionIdentifier,
            UserHandle userHandle, int enabledState,
            ISetAppFunctionEnabledCallback callback) throws RemoteException {
        requireUserHandle(userHandle);
        AppFunctionLogic.requireOwnPackage(callingPackage, ownPackage());
        if (callback != null) {
            callback.onError(new ParcelableException(
                    new UnsupportedOperationException("AppFunction service unavailable on OHOS")));
        }
    }

    @Override
    public int getAccessRequestState(String agentPackageName, int agentUserId,
            String targetPackageName, int targetUserId) {
        int own = ownUserId();
        AppFunctionLogic.requireOwnUser(agentUserId, own);
        AppFunctionLogic.requireOwnUser(targetUserId, own);
        return AppFunctionLogic.ACCESS_REQUEST_STATE_UNREQUESTABLE;
    }

    @Override
    public int getAccessFlags(String agentPackageName, int agentUserId,
            String targetPackageName, int targetUserId) {
        int own = ownUserId();
        AppFunctionLogic.requireOwnUser(agentUserId, own);
        AppFunctionLogic.requireOwnUser(targetUserId, own);
        return 0;
    }

    @Override
    public boolean updateAccessFlags(String agentPackageName, int agentUserId,
            String targetPackageName, int targetUserId, int flagMask, int flags) {
        throw AdapterLog.systemOnly(TAG, "updateAccessFlags");
    }

    @Override
    public void registerAppFunctions(String packageName, List<String> functionIds,
            IAppFunctionExecutor executor, IBinder activityToken) {
        AppFunctionLogic.requireOwnPackage(packageName, ownPackage());
    }

    @Override
    public void unregisterAppFunctions(String packageName, List<String> functionIds,
            IAppFunctionExecutor executor) {
        AppFunctionLogic.requireOwnPackage(packageName, ownPackage());
    }

    @Override
    public void revokeSelfAccess(String targetPackageName) {
        AppFunctionLogic.requireNonEmptyTarget(targetPackageName);
    }

    @Override
    public List<String> getValidAgents(int userId) {
        AppFunctionLogic.requireOwnUser(userId, ownUserId());
        return Collections.emptyList();
    }

    @Override
    public List<String> getValidTargets(int targetUserId) {
        AppFunctionLogic.requireOwnUser(targetUserId, ownUserId());
        return Collections.emptyList();
    }

    @Override
    public Intent createRequestAccessIntent(String targetPackageName) {
        AppFunctionLogic.requireNonEmptyTarget(targetPackageName);
        return null;
    }

    @Override
    public void addOnAccessChangedListener(IOnAppFunctionAccessChangeListener listener, int userId) {
        throw AdapterLog.systemOnly(TAG, "addOnAccessChangedListener");
    }

    @Override
    public void removeOnAccessChangedListener(IOnAppFunctionAccessChangeListener listener,
            int userId) {
        throw AdapterLog.systemOnly(TAG, "removeOnAccessChangedListener");
    }

    @Override
    public void getAppFunctionStates(List<AppFunctionName> appFunctionNames,
            String callingPackageName, int targetUserId,
            IGetAppFunctionStatesCallback callback) {
        throw AdapterLog.systemOnly(TAG, "getAppFunctionStates");
    }

    @Override
    public void getAppFunctionActivityStates(List<AppFunctionActivityId> activityIds,
            String callingPackageName, int targetUserId,
            IGetAppFunctionActivityStatesCallback callback) {
        throw AdapterLog.systemOnly(TAG, "getAppFunctionActivityStates");
    }
}
