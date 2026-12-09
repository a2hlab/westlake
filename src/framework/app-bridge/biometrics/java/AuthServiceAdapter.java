/*
 * AuthServiceAdapter.java
 *
 * Adapter implementation of IAuthService (Context.AUTH_SERVICE = "auth").
 *
 * SystemServiceRegistry's BIOMETRIC_SERVICE fetcher resolves "auth" via
 * ServiceManager.getServiceOrThrow("auth") and passes the resulting
 * IAuthService into BiometricManager.  Without an "auth" route,
 * getSystemService(BiometricManager.class) returns null instead of an
 * honest BiometricManager reporting BIOMETRIC_ERROR_NO_HARDWARE (12).
 */
package adapter.biometrics;

import android.hardware.biometrics.AuthenticationStateListener;
import android.hardware.biometrics.BiometricEnrollmentStatusInternal;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.IAuthService;
import android.hardware.biometrics.IBiometricEnabledOnKeyguardCallback;
import android.hardware.biometrics.IBiometricServiceReceiver;
import android.hardware.biometrics.IIdentityCheckStateListener;
import android.hardware.biometrics.IInvalidationCallback;
import android.hardware.biometrics.ITestSession;
import android.hardware.biometrics.ITestSessionCallback;
import android.hardware.biometrics.IdentityCheckStatus;
import android.hardware.biometrics.PromptInfo;
import android.hardware.biometrics.SensorPropertiesInternal;
import android.hardware.biometrics.StrongSensorStrengthInternal;
import android.os.IBinder;
import android.os.RemoteException;

import java.util.Collections;
import java.util.List;

public final class AuthServiceAdapter extends IAuthService.Stub {

    private static volatile AuthServiceAdapter sInstance;

    public static AuthServiceAdapter getInstance() {
        if (sInstance == null) {
            synchronized (AuthServiceAdapter.class) {
                if (sInstance == null) {
                    sInstance = new AuthServiceAdapter();
                }
            }
        }
        return sInstance;
    }

    private AuthServiceAdapter() {
    }

    @Override
    public ITestSession createTestSession(int sensorId, ITestSessionCallback callback,
            String opPackageName) {
        return null;
    }

    @Override
    public List<SensorPropertiesInternal> getSensorProperties(String opPackageName) {
        return Collections.emptyList();
    }

    @Override
    public String getUiPackage() {
        return "";
    }

    @Override
    public long authenticate(IBinder token, long sessionId, int userId,
            IBiometricServiceReceiver receiver, String opPackageName, PromptInfo promptInfo)
            throws RemoteException {
        if (receiver != null) {
            try {
                receiver.onError(0, BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE, 0);
            } catch (Throwable ignored) {
            }
        }
        return -1L;
    }

    @Override
    public void cancelAuthentication(IBinder token, String opPackageName, long requestId) {
    }

    @Override
    public int canAuthenticate(String opPackageName, int userId, int authenticators,
            int callingUserId) {
        return BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE;
    }

    @Override
    public long getLastAuthenticationTime(int userId, int authenticators) {
        return BiometricManager.BIOMETRIC_NO_AUTHENTICATION;
    }

    @Override
    public boolean hasEnrolledBiometrics(int userId, String opPackageName) {
        return false;
    }

    @Override
    public void registerEnabledOnKeyguardCallback(IBiometricEnabledOnKeyguardCallback callback) {
        if (callback != null) {
            try {
                callback.onChanged(false, 0, 0);
            } catch (Throwable ignored) {
            }
        }
    }

    @Override
    public void registerAuthenticationStateListener(AuthenticationStateListener listener) {
    }

    @Override
    public void unregisterAuthenticationStateListener(AuthenticationStateListener listener) {
    }

    @Override
    public void invalidateAuthenticatorIds(int userId, int fromSensorId,
            IInvalidationCallback callback) {
        if (callback != null) {
            try {
                callback.onCompleted();
            } catch (Throwable ignored) {
            }
        }
    }

    @Override
    public long[] getAuthenticatorIds(int userId) {
        return new long[0];
    }

    @Override
    public void resetLockoutTimeBound(IBinder token, String opPackageName, int fromSensorId,
            int userId, byte[] hardwareAuthToken) {
    }

    @Override
    public void resetLockout(int userId, byte[] hardwareAuthToken) {
    }

    @Override
    public CharSequence getButtonLabel(int userId, String opPackageName, int authenticators,
            int callingUserId) {
        return null;
    }

    @Override
    public CharSequence getPromptMessage(int userId, String opPackageName, int authenticators,
            int callingUserId) {
        return null;
    }

    @Override
    public CharSequence getSettingName(int userId, String opPackageName, int authenticators) {
        return null;
    }

    @Override
    public List<StrongSensorStrengthInternal> getBiometricSensorStrengths(String opPackageName) {
        return Collections.emptyList();
    }

    @Override
    public List<BiometricEnrollmentStatusInternal> getEnrollmentStatusList(int userId,
            String opPackageName) {
        return Collections.emptyList();
    }

    @Override
    public void registerIdentityCheckStateListener(IIdentityCheckStateListener listener) {
    }

    @Override
    public void unregisterIdentityCheckStateListener(IIdentityCheckStateListener listener) {
    }

    @Override
    public void setIdentityCheckTestStatus(IdentityCheckStatus status) {
    }
}
