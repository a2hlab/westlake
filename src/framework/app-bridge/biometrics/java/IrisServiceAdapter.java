/*
 * IrisServiceAdapter.java
 *
 * Route B in-process adapter for Context.IRIS_SERVICE ("iris").
 * Completes the Biometric triad (fingerprint + face + iris): IIrisService only exposes
 * the privileged registerAuthenticators() HAL registration method, which fails closed.
 */
package adapter.biometrics;

import android.hardware.biometrics.SensorPropertiesInternal;
import android.hardware.iris.IIrisService;

import adapter.core.AdapterLog;

import java.util.List;

public final class IrisServiceAdapter extends IIrisService.Stub {
    private static final String TAG = "OH_Iris";
    private static final IrisServiceAdapter INSTANCE = new IrisServiceAdapter();

    private IrisServiceAdapter() {}

    public static IrisServiceAdapter getInstance() {
        return INSTANCE;
    }

    @Override
    public void registerAuthenticators(List<SensorPropertiesInternal> hidlSensors) {
        if (!IrisLogic.canRegisterAuthenticators()) {
            AdapterLog.systemOnly(TAG, "registerAuthenticators");
            throw new SecurityException("IrisService.registerAuthenticators requires system privilege");
        }
    }
}
