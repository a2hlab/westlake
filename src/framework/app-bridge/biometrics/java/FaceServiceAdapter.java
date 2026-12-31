/*
 * FaceServiceAdapter.java
 *
 * Route B in-process adapter for Context.FACE_SERVICE ("face").
 * Matches FingerprintServiceAdapter with an honest 0-sensor baseline: safe queries
 * report no face hardware / no enrolled faces, authenticate/detectFace immediately
 * report FACE_ERROR_HW_UNAVAILABLE (1) instead of hanging, and all 23 privileged
 * system/enrollment/HAL APIs fail closed via AdapterLog.systemOnly.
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
import android.hardware.face.Face;
import android.hardware.face.FaceAuthenticateOptions;
import android.hardware.face.FaceEnrollOptions;
import android.hardware.face.FaceSensorConfigurations;
import android.hardware.face.FaceSensorPropertiesInternal;
import android.hardware.face.IFaceAuthenticatorsRegisteredCallback;
import android.hardware.face.IFaceService;
import android.hardware.face.IFaceServiceReceiver;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.UserHandle;
import android.view.Surface;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class FaceServiceAdapter extends IFaceService.Stub {
    private static final String TAG = "OH_Face";
    private static final FaceServiceAdapter INSTANCE = new FaceServiceAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private FaceServiceAdapter() {}

    public static FaceServiceAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "face: honest 0-sensor baseline (biometric face HAL bridge deferred)");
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
        return new SecurityException("FaceService." + method + " requires system privilege");
    }

    // --- Safe ordinary-app query & non-blocking auth surface ---

    @Override
    public List<FaceSensorPropertiesInternal> getSensorPropertiesInternal(String opPackageName)
            throws RemoteException {
        FaceLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return new ArrayList<>();
    }

    @Override
    public FaceSensorPropertiesInternal getSensorProperties(int sensorId, String opPackageName)
            throws RemoteException {
        FaceLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return null;
    }

    @Override
    public boolean isHardwareDetected(int sensorId, String opPackageName) throws RemoteException {
        FaceLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return FaceLogic.isHardwareDetected();
    }

    @Override
    public boolean hasEnrolledFaces(int sensorId, int userId, String opPackageName)
            throws RemoteException {
        FaceLogic.checkOwnUser(userId, myUserId());
        FaceLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return FaceLogic.hasEnrolledFaces();
    }

    @Override
    public List<Face> getEnrolledFaces(int sensorId, int userId, String opPackageName)
            throws RemoteException {
        FaceLogic.checkOwnUser(userId, myUserId());
        FaceLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
        return new ArrayList<>();
    }

    @Override
    public int getLockoutModeForUser(int sensorId, int userId) throws RemoteException {
        FaceLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        return FaceLogic.lockoutModeForUser();
    }

    @Override
    public long getAuthenticatorId(int sensorId, int userId) throws RemoteException {
        FaceLogic.checkOwnUser(userId, myUserId());
        logDeferredOnce();
        return FaceLogic.authenticatorId();
    }

    @Override
    public long authenticate(
            IBinder token, long operationId, IFaceServiceReceiver receiver,
            FaceAuthenticateOptions options) throws RemoteException {
        if (options != null) {
            FaceLogic.checkOwnUser(options.getUserId(), myUserId());
            FaceLogic.checkOwnPackage(options.getOpPackageName(), myPackage());
        }
        logDeferredOnce();
        if (receiver != null) {
            receiver.onError(FaceLogic.ERROR_HW_UNAVAILABLE, 0);
        }
        return FaceLogic.INVALID_OP_ID;
    }

    @Override
    public long detectFace(
            IBinder token, IFaceServiceReceiver receiver, FaceAuthenticateOptions options)
            throws RemoteException {
        if (options != null) {
            FaceLogic.checkOwnUser(options.getUserId(), myUserId());
            FaceLogic.checkOwnPackage(options.getOpPackageName(), myPackage());
        }
        logDeferredOnce();
        if (receiver != null) {
            receiver.onError(FaceLogic.ERROR_HW_UNAVAILABLE, 0);
        }
        return FaceLogic.INVALID_OP_ID;
    }

    @Override
    public void cancelAuthentication(IBinder token, String opPackageName, long requestId)
            throws RemoteException {
        FaceLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
    }

    @Override
    public void cancelFaceDetect(IBinder token, String opPackageName, long requestId)
            throws RemoteException {
        FaceLogic.checkOwnPackage(opPackageName, myPackage());
        logDeferredOnce();
    }

    // --- Privileged / system-only APIs (fail closed) ---

    @Override
    public ITestSession createTestSession(
            int sensorId, ITestSessionCallback callback, String opPackageName) {
        throw denySystemOnly("createTestSession");
    }

    @Override
    public byte[] dumpSensorServiceStateProto(int sensorId, boolean clearSchedulerBuffer) {
        throw denySystemOnly("dumpSensorServiceStateProto");
    }

    @Override
    public void prepareForAuthentication(
            boolean requireConfirmation, IBinder token, long operationId,
            IBiometricSensorReceiver sensorReceiver, FaceAuthenticateOptions options,
            long requestId, int cookie, boolean allowBackgroundAuthentication) {
        throw denySystemOnly("prepareForAuthentication");
    }

    @Override
    public void startPreparedClient(int sensorId, int cookie) {
        throw denySystemOnly("startPreparedClient");
    }

    @Override
    public void cancelAuthenticationFromService(
            int sensorId, IBinder token, String opPackageName, long requestId) {
        throw denySystemOnly("cancelAuthenticationFromService");
    }

    @Override
    public long enroll(
            int userId, IBinder token, byte[] hardwareAuthToken, IFaceServiceReceiver receiver,
            String opPackageName, int[] disabledFeatures, Surface previewSurface,
            boolean debugConsent, FaceEnrollOptions options) {
        throw denySystemOnly("enroll");
    }

    @Override
    public long enrollRemotely(
            int userId, IBinder token, byte[] hardwareAuthToken, IFaceServiceReceiver receiver,
            String opPackageName, int[] disabledFeatures) {
        throw denySystemOnly("enrollRemotely");
    }

    @Override
    public void cancelEnrollment(IBinder token, long requestId) {
        throw denySystemOnly("cancelEnrollment");
    }

    @Override
    public void remove(
            IBinder token, int faceId, int userId, IFaceServiceReceiver receiver,
            String opPackageName) {
        throw denySystemOnly("remove");
    }

    @Override
    public void removeAll(
            IBinder token, int userId, IFaceServiceReceiver receiver, String opPackageName) {
        throw denySystemOnly("removeAll");
    }

    @Override
    public void generateChallenge(
            IBinder token, int sensorId, int userId, IFaceServiceReceiver receiver,
            String opPackageName) {
        throw denySystemOnly("generateChallenge");
    }

    @Override
    public void revokeChallenge(
            IBinder token, int sensorId, int userId, String opPackageName, long challenge) {
        throw denySystemOnly("revokeChallenge");
    }

    @Override
    public void invalidateAuthenticatorId(
            int sensorId, int userId, IInvalidationCallback callback) {
        throw denySystemOnly("invalidateAuthenticatorId");
    }

    @Override
    public void resetLockout(
            IBinder token, int sensorId, int userId, byte[] hardwareAuthToken,
            String opPackageName) {
        throw denySystemOnly("resetLockout");
    }

    @Override
    public void addLockoutResetCallback(
            IBiometricServiceLockoutResetCallback callback, String opPackageName) {
        throw denySystemOnly("addLockoutResetCallback");
    }

    @Override
    public void setFeature(
            IBinder token, int userId, int feature, boolean enabled, byte[] hardwareAuthToken,
            IFaceServiceReceiver receiver, String opPackageName) {
        throw denySystemOnly("setFeature");
    }

    @Override
    public void getFeature(
            IBinder token, int userId, int feature, IFaceServiceReceiver receiver,
            String opPackageName) {
        throw denySystemOnly("getFeature");
    }

    @Override
    public void registerAuthenticators(FaceSensorConfigurations configurations) {
        throw denySystemOnly("registerAuthenticators");
    }

    @Override
    public void addAuthenticatorsRegisteredCallback(
            IFaceAuthenticatorsRegisteredCallback callback) {
        throw denySystemOnly("addAuthenticatorsRegisteredCallback");
    }

    @Override
    public void registerAuthenticationStateListener(AuthenticationStateListener listener) {
        throw denySystemOnly("registerAuthenticationStateListener");
    }

    @Override
    public void unregisterAuthenticationStateListener(AuthenticationStateListener listener) {
        throw denySystemOnly("unregisterAuthenticationStateListener");
    }

    @Override
    public void registerBiometricStateListener(IBiometricStateListener listener) {
        throw denySystemOnly("registerBiometricStateListener");
    }

    @Override
    public void scheduleWatchdog() {
        throw denySystemOnly("scheduleWatchdog");
    }
}
