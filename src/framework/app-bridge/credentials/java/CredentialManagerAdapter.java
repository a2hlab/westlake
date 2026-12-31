/*
 * CredentialManagerAdapter.java
 *
 * Route B in-process adapter for Context.CREDENTIAL_SERVICE ("credential").
 * Honest credential-provider-disabled baseline: safe queries return false, async
 * get/prepare/create requests immediately deliver canonical AOSP 17 TYPE_NO_CREDENTIAL /
 * TYPE_NO_CREATE_OPTIONS callbacks (never hanging callers), clearCredentialState succeeds
 * cleanly, and system provider configuration APIs fail closed.
 */
package adapter.credentials;

import android.app.ActivityThread;
import android.content.ComponentName;
import android.credentials.ClearCredentialStateRequest;
import android.credentials.CreateCredentialRequest;
import android.credentials.CredentialProviderInfo;
import android.credentials.GetCredentialRequest;
import android.credentials.IClearCredentialStateCallback;
import android.credentials.ICreateCredentialCallback;
import android.credentials.ICredentialManager;
import android.credentials.IGetCandidateCredentialsCallback;
import android.credentials.IGetCredentialCallback;
import android.credentials.IPrepareGetCredentialCallback;
import android.credentials.ISetEnabledProvidersCallback;
import android.credentials.RegisterCredentialDescriptionRequest;
import android.credentials.UnregisterCredentialDescriptionRequest;
import android.os.IBinder;
import android.os.ICancellationSignal;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class CredentialManagerAdapter extends ICredentialManager.Stub {
    private static final String TAG = "OH_Credential";
    private static final CredentialManagerAdapter INSTANCE = new CredentialManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private CredentialManagerAdapter() {}

    public static CredentialManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "credential: honest no-provider baseline (CredentialManager providers deferred)");
        }
    }

    private static String myPackage() {
        return ActivityThread.currentPackageName();
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("CredentialManager." + method + " requires system privilege");
    }

    // --- Safe ordinary-app surface (non-blocking immediate callbacks) ---

    @Override
    public boolean isServiceEnabled() throws RemoteException {
        logDeferredOnce();
        return CredentialLogic.isServiceEnabled();
    }

    @Override
    public boolean isEnabledCredentialProviderService(
            ComponentName componentName, String callingPackage) throws RemoteException {
        CredentialLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
        return CredentialLogic.isEnabledCredentialProviderService();
    }

    @Override
    public ICancellationSignal executeGetCredential(
            GetCredentialRequest request, IGetCredentialCallback callback, String callingPackage)
            throws RemoteException {
        CredentialLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
        if (callback != null) {
            callback.onError(CredentialLogic.ERR_NO_CREDENTIAL, CredentialLogic.ERR_MSG_UNAVAILABLE);
        }
        return null;
    }

    @Override
    public ICancellationSignal executePrepareGetCredential(
            GetCredentialRequest request,
            IPrepareGetCredentialCallback prepareGetCredentialCallback,
            IGetCredentialCallback getCredentialCallback,
            String callingPackage) throws RemoteException {
        CredentialLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
        if (prepareGetCredentialCallback != null) {
            prepareGetCredentialCallback.onError(
                    CredentialLogic.ERR_NO_CREDENTIAL, CredentialLogic.ERR_MSG_UNAVAILABLE);
        }
        return null;
    }

    @Override
    public ICancellationSignal executeCreateCredential(
            CreateCredentialRequest request, ICreateCredentialCallback callback,
            String callingPackage) throws RemoteException {
        CredentialLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
        if (callback != null) {
            callback.onError(
                    CredentialLogic.ERR_NO_CREATE_OPTIONS, CredentialLogic.ERR_MSG_UNAVAILABLE);
        }
        return null;
    }

    @Override
    public ICancellationSignal clearCredentialState(
            ClearCredentialStateRequest request, IClearCredentialStateCallback callback,
            String callingPackage) throws RemoteException {
        CredentialLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
        if (callback != null) {
            callback.onSuccess();
        }
        return null;
    }

    @Override
    public void registerCredentialDescription(
            RegisterCredentialDescriptionRequest request, String callingPackage)
            throws RemoteException {
        CredentialLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    @Override
    public void unregisterCredentialDescription(
            UnregisterCredentialDescriptionRequest request, String callingPackage)
            throws RemoteException {
        CredentialLogic.checkOwnPackage(callingPackage, myPackage());
        logDeferredOnce();
    }

    // --- Privileged / system-only APIs (fail closed) ---

    @Override
    public ICancellationSignal getCandidateCredentials(
            GetCredentialRequest request, IGetCandidateCredentialsCallback callback,
            IBinder clientBinder, String callingPackage) {
        throw denySystemOnly("getCandidateCredentials");
    }

    @Override
    public void setEnabledProviders(
            List<String> primaryProviders, List<String> providers, int userId,
            ISetEnabledProvidersCallback callback) {
        throw denySystemOnly("setEnabledProviders");
    }

    @Override
    public List<CredentialProviderInfo> getCredentialProviderServices(
            int userId, int providerFilter) {
        throw denySystemOnly("getCredentialProviderServices");
    }

    @Override
    public List<CredentialProviderInfo> getCredentialProviderServicesForTesting(
            int providerFilter) {
        throw denySystemOnly("getCredentialProviderServicesForTesting");
    }
}
