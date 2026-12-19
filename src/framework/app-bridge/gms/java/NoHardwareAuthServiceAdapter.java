package adapter.gms;

import android.hardware.biometrics.AuthenticationStateListener;
import android.hardware.biometrics.BiometricAuthenticator;
import android.hardware.biometrics.BiometricConstants;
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
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.util.Collections;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/**
 * In-process IAuthService.Stub adapter for Context.AUTH_SERVICE (BiometricManager / BiometricPrompt).
 * Enforces AOSP-equivalent biometric, internal, advanced, and role permissions fail-closed before
 * reporting no biometric hardware; dispatches authenticate() error callbacks asynchronously so
 * BiometricPrompt.mIsPromptShowing is cleared strictly after authenticate() returns.
 */
public final class NoHardwareAuthServiceAdapter extends IAuthService.Stub {

    private static final String TAG = "OH_AuthAdapter";
    private static final String USE_BIOMETRIC = "android.permission.USE_BIOMETRIC";
    private static final String USE_FINGERPRINT = "android.permission.USE_FINGERPRINT";
    private static final String USE_BIOMETRIC_INTERNAL =
            "android.permission.USE_BIOMETRIC_INTERNAL";
    private static final String SET_BIOMETRIC_DIALOG_ADVANCED =
            "android.permission.SET_BIOMETRIC_DIALOG_ADVANCED";
    private static final String ACCESS_BIOMETRIC_SENSOR_STRENGTHS =
            "android.permission.ACCESS_BIOMETRIC_SENSOR_STRENGTHS";
    private static final long ASYNC_ERROR_DELAY_MS = 5L;
    private static final ScheduledExecutorService CALLBACKS =
            Executors.newSingleThreadScheduledExecutor(task -> {
                Thread thread = new Thread(task, "OH_AuthCallbacks");
                thread.setDaemon(true);
                return thread;
            });
    private static volatile NoHardwareAuthServiceAdapter sInstance;

    private NoHardwareAuthServiceAdapter() {}

    public static NoHardwareAuthServiceAdapter getInstance() {
        NoHardwareAuthServiceAdapter inst = sInstance;
        if (inst == null) {
            synchronized (NoHardwareAuthServiceAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new NoHardwareAuthServiceAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private static SecurityException unsupported(String op) {
        return new SecurityException("AuthService." + op + " unsupported in OH adapter");
    }

    private static void enforceSameUser(int userId) {
        if (userId != UserHandle.getCallingUserId()) {
            throw new SecurityException("AuthService cross-user access denied");
        }
    }

    private static void enforceUseBiometric(String op) {
        GmsStubPermissions.enforceAnyPermission(op, USE_BIOMETRIC, USE_FINGERPRINT);
    }

    @Override
    public ITestSession createTestSession(int sensorId, ITestSessionCallback callback,
            String opPackageName) {
        throw unsupported("createTestSession");
    }

    @Override
    public void setIdentityCheckTestStatus(IdentityCheckStatus identityCheckStatus) {
        throw unsupported("setIdentityCheckTestStatus");
    }

    // AOSP 17 IAuthService.aidl:49-54 annotates both getSensorProperties and getUiPackage
    // with @EnforcePermission("TEST_BIOMETRIC") (privileged test-only; AuthService.java:271-297).
    @Override
    public List<SensorPropertiesInternal> getSensorProperties(String opPackageName) {
        throw unsupported("getSensorProperties");
    }

    @Override
    public String getUiPackage() {
        throw unsupported("getUiPackage");
    }

    @Override
    public long authenticate(IBinder token, long sessionId, int userId,
            IBiometricServiceReceiver receiver, String opPackageName, PromptInfo promptInfo) {
        enforceSameUser(userId);
        enforceUseBiometric("authenticate");
        if (receiver != null) {
            CALLBACKS.schedule(() -> {
                try {
                    receiver.onError(BiometricAuthenticator.TYPE_NONE,
                            BiometricConstants.BIOMETRIC_ERROR_HW_NOT_PRESENT, 0);
                } catch (RemoteException | RuntimeException e) {
                    AdapterLog.w(TAG, "authenticate fast-fail receiver.onError failed: " + e);
                }
            }, ASYNC_ERROR_DELAY_MS, TimeUnit.MILLISECONDS);
        }
        return -1L;
    }

    @Override
    public void cancelAuthentication(IBinder token, String opPackageName, long requestId) {
    }

    @Override
    public int canAuthenticate(String opPackageName, int userId, int authenticators,
            int displayId) {
        enforceSameUser(userId);
        enforceUseBiometric("canAuthenticate");
        return BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE;
    }

    @Override
    public long getLastAuthenticationTime(int userId, int authenticators) {
        enforceSameUser(userId);
        enforceUseBiometric("getLastAuthenticationTime");
        return BiometricManager.BIOMETRIC_NO_AUTHENTICATION;
    }

    @Override
    public boolean hasEnrolledBiometrics(int userId, String opPackageName) {
        GmsStubPermissions.enforcePermission("hasEnrolledBiometrics", USE_BIOMETRIC_INTERNAL);
        enforceSameUser(userId);
        return false;
    }

    @Override
    public List<BiometricEnrollmentStatusInternal> getEnrollmentStatusList(int userId,
            String opPackageName) {
        GmsStubPermissions.enforcePermission("getEnrollmentStatusList",
                SET_BIOMETRIC_DIALOG_ADVANCED);
        enforceSameUser(userId);
        return Collections.emptyList();
    }

    @Override
    public List<StrongSensorStrengthInternal> getBiometricSensorStrengths(String opPackageName) {
        enforceUseBiometric("getBiometricSensorStrengths");
        GmsStubPermissions.enforcePermission("getBiometricSensorStrengths",
                ACCESS_BIOMETRIC_SENSOR_STRENGTHS);
        return Collections.emptyList();
    }

    @Override
    public void registerEnabledOnKeyguardCallback(IBiometricEnabledOnKeyguardCallback callback) {
        throw unsupported("registerEnabledOnKeyguardCallback");
    }

    @Override
    public void registerAuthenticationStateListener(AuthenticationStateListener listener) {
        throw unsupported("registerAuthenticationStateListener");
    }

    @Override
    public void unregisterAuthenticationStateListener(AuthenticationStateListener listener) {
        throw unsupported("unregisterAuthenticationStateListener");
    }

    @Override
    public void registerIdentityCheckStateListener(IIdentityCheckStateListener listener) {
        throw unsupported("registerIdentityCheckStateListener");
    }

    @Override
    public void unregisterIdentityCheckStateListener(IIdentityCheckStateListener listener) {
        throw unsupported("unregisterIdentityCheckStateListener");
    }

    @Override
    public void invalidateAuthenticatorIds(int userId, int fromSensorId,
            IInvalidationCallback callback) {
        throw unsupported("invalidateAuthenticatorIds");
    }

    @Override
    public long[] getAuthenticatorIds(int userId) {
        enforceSameUser(userId);
        return new long[0];
    }

    @Override
    public void resetLockoutTimeBound(IBinder token, String opPackageName, int fromSensorId,
            int userId, byte[] hardwareAuthToken) {
        throw unsupported("resetLockoutTimeBound");
    }

    @Override
    public void resetLockout(int userId, byte[] hardwareAuthToken) {
        throw unsupported("resetLockout");
    }

    @Override
    public CharSequence getButtonLabel(int userId, String opPackageName, int authenticators,
            int displayId) {
        enforceSameUser(userId);
        enforceUseBiometric("getButtonLabel");
        return null;
    }

    @Override
    public CharSequence getPromptMessage(int userId, String opPackageName, int authenticators,
            int displayId) {
        enforceSameUser(userId);
        enforceUseBiometric("getPromptMessage");
        return null;
    }

    @Override
    public CharSequence getSettingName(int userId, String opPackageName, int authenticators) {
        enforceSameUser(userId);
        enforceUseBiometric("getSettingName");
        return null;
    }
}
