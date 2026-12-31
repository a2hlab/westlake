/*
 * AdvancedProtectionServiceAdapter.java
 *
 * Route B in-process adapter for Context.ADVANCED_PROTECTION_SERVICE
 * ("advanced_protection"). Exposes an honest disabled baseline to ordinary apps
 * and fails closed on all @SystemApi / privileged control operations.
 */
package adapter.security;

import android.os.RemoteException;
import android.security.advancedprotection.AdvancedProtectionFeature;
import android.security.advancedprotection.IAdvancedProtectionCallback;
import android.security.advancedprotection.IAdvancedProtectionFeatureCallback;
import android.security.advancedprotection.IAdvancedProtectionService;

import adapter.core.AdapterLog;

import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class AdvancedProtectionServiceAdapter extends IAdvancedProtectionService.Stub {
    private static final String TAG = "OH_AdvProtection";
    private static final AdvancedProtectionServiceAdapter INSTANCE =
            new AdvancedProtectionServiceAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private final AdvancedProtectionLogic mLogic = new AdvancedProtectionLogic();

    private AdvancedProtectionServiceAdapter() {}

    public static AdvancedProtectionServiceAdapter getInstance() {
        return INSTANCE;
    }

    private static void logNoEquivOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.noEquiv(TAG, "advanced_protection: honest disabled baseline on OHOS");
        }
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("AdvancedProtectionService." + method + " requires system privilege");
    }

    @Override
    public boolean isAdvancedProtectionEnabled() throws RemoteException {
        logNoEquivOnce();
        return AdvancedProtectionLogic.isAdvancedProtectionEnabled();
    }

    @Override
    public void registerAdvancedProtectionCallback(IAdvancedProtectionCallback callback)
            throws RemoteException {
        AdvancedProtectionLogic.validateNonNull(callback, "callback");
        logNoEquivOnce();
        mLogic.registerCallback(callback.asBinder() != null ? callback.asBinder() : callback);
    }

    @Override
    public void unregisterAdvancedProtectionCallback(IAdvancedProtectionCallback callback)
            throws RemoteException {
        AdvancedProtectionLogic.validateNonNull(callback, "callback");
        mLogic.unregisterCallback(callback.asBinder() != null ? callback.asBinder() : callback);
    }

    @Override
    public void setAdvancedProtectionEnabled(boolean enabled) throws RemoteException {
        throw denySystemOnly("setAdvancedProtectionEnabled");
    }

    @Override
    public List<AdvancedProtectionFeature> getAdvancedProtectionFeatures(int[] featureIds)
            throws RemoteException {
        throw denySystemOnly("getAdvancedProtectionFeatures");
    }

    @Override
    public List<AdvancedProtectionFeature> updateAdvancedProtectionFeaturesProvisioning(
            int[] featureIds, int[] states) throws RemoteException {
        throw denySystemOnly("updateAdvancedProtectionFeaturesProvisioning");
    }

    @Override
    public void registerAdvancedProtectionFeatureCallback(
            int[] featureIds, IAdvancedProtectionFeatureCallback callback) throws RemoteException {
        throw denySystemOnly("registerAdvancedProtectionFeatureCallback");
    }

    @Override
    public void unregisterAdvancedProtectionFeatureCallback(
            IAdvancedProtectionFeatureCallback callback) throws RemoteException {
        throw denySystemOnly("unregisterAdvancedProtectionFeatureCallback");
    }

    @Override
    public void logDialogShown(int featureId, int dialogType, boolean learnMoreClicked)
            throws RemoteException {
        throw denySystemOnly("logDialogShown");
    }
}
