/*
 * FingerprintServiceAdapter.java
 *
 * Route B in-process adapter for Context.FINGERPRINT_SERVICE ("fingerprint").
 * Matches NoHardwareAuthServiceAdapter / BiometricServiceAdapter with an honest
 * 0-sensor baseline: safe queries report no hardware / no enrolled fingerprints,
 * authenticate/detect immediately report FINGERPRINT_ERROR_HW_UNAVAILABLE (1)
 * instead of hanging, and all 29 privileged/system-only APIs fail closed.
 */
package adapter.biometrics;

import android.app.ActivityThread;
import android.hardware.biometrics.AuthenticationStateListener;
import android.hardware.biometrics.IBiometricSensorReceiver;
import android.hardware.biometrics.IBiometricServiceLockoutResetCallback;
import android.hardware.biometrics.IBiometricStateListener;
import android.hardware.biometrics.IInvalidationCallback;
import android.hardware.biometrics.ITestSession;
import android.hardware.biometrics.ITestSessionCallback;
import android.hardware.biometrics.fingerprint.PointerContext;
import android.hardware.fingerprint.Fingerprint;
import android.hardware.fingerprint.FingerprintAuthenticateOptions;
import android.hardware.fingerprint.FingerprintEnrollOptions;
import android.hardware.fingerprint.FingerprintSensorConfigurations;
import android.hardware.fingerprint.FingerprintSensorPropertiesInternal;
import android.hardware.fingerprint.IFingerprintAuthenticatorsRegisteredCallback;
import android.hardware.fingerprint.IFingerprintClientActiveCallback;
import android.hardware.fingerprint.IFingerprintService;
import android.hardware.fingerprint.IFingerprintServiceReceiver;
import android.hardware.fingerprint.IUdfpsOverlayController;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class FingerprintServiceAdapter extends IFingerprintService.Stub {
    private static final String TAG = "OH_Fingerprint";
    private static final FingerprintServiceAdapter INSTANCE = new FingerprintServiceAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private FingerprintServiceAdapter() {}

    public static FingerprintServiceAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "fingerprint: honest 0-sensor baseline (biometric HAL bridge deferred)");
        }
    }

    private static String myPackage() {
        return ActivityThread.currentPackageName();
    }

    private static int myUserId() {
        return UserHandle.myUserId();
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("FingerprintService." + method + " requires system privilege");
    }

    // --- Safe ordinary-app query surface (honest 0-sensor baseline) ---

    @Override
    public List<FingerprintSensorPropertiesInternal> getSensorPropertiesInternal(String opPackageName)
            throws RemoteException {
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return new ArrayList<>();
    }

    @Override
    public FingerprintSensorPropertiesInternal getSensorProperties(
            int sensorId, String opPackageName) throws RemoteException {
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return null;
    }

    @Override
    public boolean isHardwareDetectedDeprecated(String opPackageName, String attributionTag)
            throws RemoteException {
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return FingerprintLogic.isHardwareDetected();
    }

    @Override
    public boolean isHardwareDetected(int sensorId, String opPackageName) throws RemoteException {
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return FingerprintLogic.isHardwareDetected();
    }

    @Override
    public boolean hasEnrolledFingerprintsDeprecated(
            int userId, String opPackageName, String attributionTag) throws RemoteException {
        FingerprintLogic.checkOwnUser(userId, myUserId());
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return FingerprintLogic.hasEnrolledFingerprints();
    }

    @Override
    public boolean hasEnrolledFingerprints(int sensorId, int userId, String opPackageName)
            throws RemoteException {
        FingerprintLogic.checkOwnUser(userId, myUserId());
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return FingerprintLogic.hasEnrolledFingerprints();
    }

    @Override
    public List<Fingerprint> getEnrolledFingerprints(
            int userId, String opPackageName, String attributionTag) throws RemoteException {
        FingerprintLogic.checkOwnUser(userId, myUserId());
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return new ArrayList<>();
    }

    @Override
    public int getLockoutModeForUser(int sensorId, int userId) throws RemoteException {
        FingerprintLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        return FingerprintLogic.getLockoutMode();
    }

    @Override
    public long getAuthenticatorId(int sensorId, int userId) throws RemoteException {
        FingerprintLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        return FingerprintLogic.getAuthenticatorId();
    }

    @Override
    public boolean isClientActive() throws RemoteException {
        return false;
    }

    // --- Non-blocking auth / detect (honestly replies ERROR_HW_UNAVAILABLE) ---

    @Override
    public long authenticate(
            IBinder token,
            long operationId,
            IFingerprintServiceReceiver receiver,
            FingerprintAuthenticateOptions options) throws RemoteException {
        FingerprintLogic.checkNonNullReceiver(receiver);
        if (options != null) {
            FingerprintLogic.checkOwnUser(options.getUserId(), myUserId());
            FingerprintLogic.checkOwnPackage(options.getOpPackageName(), myPackage());
        }
        logDeferredOnce();
        receiver.onError(FingerprintLogic.ERROR_HW_UNAVAILABLE, 0);
        return -1L;
    }

    @Override
    public long detectFingerprint(
            IBinder token,
            IFingerprintServiceReceiver receiver,
            FingerprintAuthenticateOptions options) throws RemoteException {
        FingerprintLogic.checkNonNullReceiver(receiver);
        if (options != null) {
            FingerprintLogic.checkOwnUser(options.getUserId(), myUserId());
            FingerprintLogic.checkOwnPackage(options.getOpPackageName(), myPackage());
        }
        logDeferredOnce();
        receiver.onError(FingerprintLogic.ERROR_HW_UNAVAILABLE, 0);
        return -1L;
    }

    @Override
    public void cancelAuthentication(
            IBinder token, String opPackageName, String attributionTag, long requestId)
            throws RemoteException {
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
    }

    @Override
    public void cancelFingerprintDetect(IBinder token, String opPackageName, long requestId)
            throws RemoteException {
        FingerprintLogic.checkOwnPackage(opPackageName, myPackage());
    }

    // --- Privileged / system-only surface (fail closed) ---

    @Override
    public ITestSession createTestSession(
            int sensorId, ITestSessionCallback callback, String opPackageName)
            throws RemoteException {
        throw denySystemOnly("createTestSession");
    }

    @Override
    public byte[] dumpSensorServiceStateProto(int sensorId, boolean clearSchedulerBuffer)
            throws RemoteException {
        throw denySystemOnly("dumpSensorServiceStateProto");
    }

    @Override
    public void prepareForAuthentication(
            IBinder token,
            long operationId,
            IBiometricSensorReceiver sensorReceiver,
            FingerprintAuthenticateOptions options,
            long requestId,
            int cookie,
            boolean allowBackgroundAuthentication,
            boolean isForLegacyFingerprintManager) throws RemoteException {
        throw denySystemOnly("prepareForAuthentication");
    }

    @Override
    public void startPreparedClient(int sensorId, int cookie) throws RemoteException {
        throw denySystemOnly("startPreparedClient");
    }

    @Override
    public void cancelAuthenticationFromService(
            int sensorId, IBinder token, String opPackageName, long requestId)
            throws RemoteException {
        throw denySystemOnly("cancelAuthenticationFromService");
    }

    @Override
    public long enroll(
            IBinder token,
            byte[] hardwareAuthToken,
            int userId,
            IFingerprintServiceReceiver receiver,
            String opPackageName,
            int enrollReason,
            FingerprintEnrollOptions options) throws RemoteException {
        throw denySystemOnly("enroll");
    }

    @Override
    public void cancelEnrollment(IBinder token, long requestId) throws RemoteException {
        throw denySystemOnly("cancelEnrollment");
    }

    @Override
    public void remove(
            IBinder token,
            int fingerId,
            int userId,
            IFingerprintServiceReceiver receiver,
            String opPackageName) throws RemoteException {
        throw denySystemOnly("remove");
    }

    @Override
    public void removeAll(
            IBinder token,
            int userId,
            IFingerprintServiceReceiver receiver,
            String opPackageName) throws RemoteException {
        throw denySystemOnly("removeAll");
    }

    @Override
    public void rename(int fingerId, int userId, String name) throws RemoteException {
        throw denySystemOnly("rename");
    }

    @Override
    public void generateChallenge(
            IBinder token,
            int sensorId,
            int userId,
            IFingerprintServiceReceiver receiver,
            String opPackageName) throws RemoteException {
        throw denySystemOnly("generateChallenge");
    }

    @Override
    public void revokeChallenge(
            IBinder token, int sensorId, int userId, String opPackageName, long challenge)
            throws RemoteException {
        throw denySystemOnly("revokeChallenge");
    }

    @Override
    public void invalidateAuthenticatorId(
            int sensorId, int userId, IInvalidationCallback callback) throws RemoteException {
        throw denySystemOnly("invalidateAuthenticatorId");
    }

    @Override
    public void resetLockout(
            IBinder token,
            int sensorId,
            int userId,
            byte[] hardwareAuthToken,
            String opPackageName) throws RemoteException {
        throw denySystemOnly("resetLockout");
    }

    @Override
    public void addLockoutResetCallback(
            IBiometricServiceLockoutResetCallback callback, String opPackageName)
            throws RemoteException {
        throw denySystemOnly("addLockoutResetCallback");
    }

    @Override
    public void addClientActiveCallback(IFingerprintClientActiveCallback callback)
            throws RemoteException {
        throw denySystemOnly("addClientActiveCallback");
    }

    @Override
    public void removeClientActiveCallback(IFingerprintClientActiveCallback callback)
            throws RemoteException {
        throw denySystemOnly("removeClientActiveCallback");
    }

    @Override
    public void registerAuthenticators(FingerprintSensorConfigurations configurations)
            throws RemoteException {
        throw denySystemOnly("registerAuthenticators");
    }

    @Override
    public void addAuthenticatorsRegisteredCallback(
            IFingerprintAuthenticatorsRegisteredCallback callback) throws RemoteException {
        throw denySystemOnly("addAuthenticatorsRegisteredCallback");
    }

    @Override
    public void onPointerDown(long requestId, int sensorId, PointerContext pc)
            throws RemoteException {
        throw denySystemOnly("onPointerDown");
    }

    @Override
    public void onPointerUp(long requestId, int sensorId, PointerContext pc)
            throws RemoteException {
        throw denySystemOnly("onPointerUp");
    }

    @Override
    public void onUdfpsUiEvent(int event, long requestId, int sensorId) throws RemoteException {
        throw denySystemOnly("onUdfpsUiEvent");
    }

    @Override
    public void setIgnoreDisplayTouches(long requestId, int sensorId, boolean ignoreTouch)
            throws RemoteException {
        throw denySystemOnly("setIgnoreDisplayTouches");
    }

    @Override
    public void setUdfpsOverlayController(IUdfpsOverlayController controller)
            throws RemoteException {
        throw denySystemOnly("setUdfpsOverlayController");
    }

    @Override
    public void registerAuthenticationStateListener(AuthenticationStateListener listener)
            throws RemoteException {
        throw denySystemOnly("registerAuthenticationStateListener");
    }

    @Override
    public void unregisterAuthenticationStateListener(AuthenticationStateListener listener)
            throws RemoteException {
        throw denySystemOnly("unregisterAuthenticationStateListener");
    }

    @Override
    public void registerBiometricStateListener(IBiometricStateListener listener)
            throws RemoteException {
        throw denySystemOnly("registerBiometricStateListener");
    }

    @Override
    public void onPowerPressed() throws RemoteException {
        throw denySystemOnly("onPowerPressed");
    }

    @Override
    public void scheduleWatchdog() throws RemoteException {
        throw denySystemOnly("scheduleWatchdog");
    }
}
