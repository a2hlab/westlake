/*
 * BiometricServiceAdapter.java
 *
 * Truthful IBiometricService adapter ("biometric" service) for OpenHarmony
 * devices without bridged Android biometric HAL sensors.
 *
 * Android always exposes a non-null BiometricManager (even on devices without
 * biometric hardware) and reports BIOMETRIC_ERROR_NO_HARDWARE (12) from
 * canAuthenticate(). Without a registered "biometric" binder,
 * SystemServiceRegistry returns null from getSystemService(BiometricManager.class).
 */
package adapter.biometrics;

import android.hardware.biometrics.BiometricConstants;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.IBiometricAuthenticator;
import android.hardware.biometrics.IBiometricEnabledOnKeyguardCallback;
import android.hardware.biometrics.IBiometricService;
import android.hardware.biometrics.IBiometricServiceReceiver;
import android.hardware.biometrics.IIdentityCheckStateListener;
import android.hardware.biometrics.IInvalidationCallback;
import android.hardware.biometrics.ITestSession;
import android.hardware.biometrics.ITestSessionCallback;
import android.hardware.biometrics.IdentityCheckStatus;
import android.hardware.biometrics.PromptInfo;
import android.hardware.biometrics.SensorPropertiesInternal;
import android.os.IBinder;
import android.os.RemoteException;

import adapter.core.AdapterLog;

import java.util.Collections;
import java.util.List;

public final class BiometricServiceAdapter extends IBiometricService.Stub
        implements IBiometricService {

    private static final String TAG = "OH_BiometricAdapter";
    private static volatile BiometricServiceAdapter sInstance;

    public static BiometricServiceAdapter getInstance() {
        if (sInstance == null) {
            synchronized (BiometricServiceAdapter.class) {
                if (sInstance == null) {
                    sInstance = new BiometricServiceAdapter();
                }
            }
        }
        return sInstance;
    }

    private BiometricServiceAdapter() {
        AdapterLog.i(TAG, "instantiated (truthful NO_HARDWARE biometric service)");
    }

    @Override
    public ITestSession createTestSession(int sensorId, ITestSessionCallback callback,
            String opPackageName) throws RemoteException {
        return null;
    }

    @Override
    public List<SensorPropertiesInternal> getSensorProperties(String opPackageName)
            throws RemoteException {
        return Collections.emptyList();
    }

    @Override
    public long authenticate(IBinder token, long operationId, int userId,
            IBiometricServiceReceiver receiver, String opPackageName,
            PromptInfo promptInfo) throws RemoteException {
        if (receiver != null) {
            try {
                receiver.onError(0, BiometricConstants.BIOMETRIC_ERROR_HW_NOT_PRESENT, 0);
            } catch (Throwable ignored) {
            }
        }
        return -1L;
    }

    @Override
    public void cancelAuthentication(IBinder token, String opPackageName, long requestId)
            throws RemoteException {
    }

    @Override
    public int canAuthenticate(String opPackageName, int userId, int callingUserId,
            int authenticators, int modality) throws RemoteException {
        return BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE;
    }

    @Override
    public boolean hasEnrolledBiometrics(int userId, String opPackageName)
            throws RemoteException {
        return false;
    }

    @Override
    public void registerAuthenticator(int id, int modality, int strength,
            IBiometricAuthenticator authenticator) throws RemoteException {
    }

    @Override
    public void registerEnabledOnKeyguardCallback(
            IBiometricEnabledOnKeyguardCallback callback) throws RemoteException {
    }

    @Override
    public void invalidateAuthenticatorIds(int userId, int fromSensorId,
            IInvalidationCallback callback) throws RemoteException {
        if (callback != null) {
            try {
                callback.onCompleted();
            } catch (Throwable ignored) {
            }
        }
    }

    @Override
    public long[] getAuthenticatorIds(int callingUserId) throws RemoteException {
        return new long[0];
    }

    @Override
    public void resetLockoutTimeBound(IBinder token, String opPackageName, int fromSensorId,
            int userId, byte[] hardwareAuthToken) throws RemoteException {
    }

    @Override
    public void resetLockout(int userId, byte[] hardwareAuthToken) throws RemoteException {
    }

    @Override
    public int getCurrentStrength(int sensorId) throws RemoteException {
        return 0;
    }

    @Override
    public int getCurrentModality(String opPackageName, int userId, int callingUserId,
            int authenticators, int modality) throws RemoteException {
        return 0;
    }

    @Override
    public int getSupportedModalities(int authenticators) throws RemoteException {
        return 0;
    }

    @Override
    public void onReadyForAuthentication(long requestId, int cookie) throws RemoteException {
    }

    @Override
    public long getLastAuthenticationTime(int userId, int authenticators)
            throws RemoteException {
        return -1L;
    }

    @Override
    public void registerIdentityCheckStateListener(IIdentityCheckStateListener listener)
            throws RemoteException {
    }

    @Override
    public void unregisterIdentityCheckStateListener(IIdentityCheckStateListener listener)
            throws RemoteException {
    }

    @Override
    public void setIdentityCheckTestStatus(IdentityCheckStatus status)
            throws RemoteException {
    }
}
