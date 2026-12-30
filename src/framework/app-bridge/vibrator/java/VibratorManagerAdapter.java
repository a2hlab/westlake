package adapter.vibrator;

import adapter.core.AdapterLog;
import android.app.ActivityThread;
import android.os.Binder;
import android.os.CombinedVibration;
import android.os.IBinder;
import android.os.ICancellationSignal;
import android.os.IVibratorManagerService;
import android.os.IVibratorStateListener;
import android.os.VibrationAttributes;
import android.os.VibratorInfo;
import android.os.vibrator.HapticGeneratorSession;
import android.os.vibrator.IHapticGeneratorSessionCallback;
import android.os.vibrator.IVibrationSessionCallback;

/**
 * In-process AOSP 17 {@link IVibratorManagerService} adapter for
 * {@code Context.VIBRATOR_MANAGER_SERVICE} ({@code "vibrator_manager"}).
 *
 * <p>Honest 0-vibrator baseline with fail-closed UID/package checks and
 * {@link AdapterLog#systemOnly} enforcement on all privileged state/session APIs.
 */
public final class VibratorManagerAdapter extends IVibratorManagerService.Stub {
    private static final String TAG = "VibratorManagerAdapter";
    private static volatile VibratorManagerAdapter sInstance;
    private static volatile boolean sLoggedNoFeature;

    public static VibratorManagerAdapter getInstance() {
        VibratorManagerAdapter inst = sInstance;
        if (inst == null) {
            synchronized (VibratorManagerAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new VibratorManagerAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private VibratorManagerAdapter() {}

    private static String ownPackage() {
        return ActivityThread.currentPackageName();
    }

    private static void logNoFeatureOnce(String op) {
        if (!sLoggedNoFeature) {
            sLoggedNoFeature = true;
            AdapterLog.deferred(TAG, op + ": 0-vibrator baseline (OH vibrator bridge deferred)");
        }
    }

    @Override
    public int[] getVibratorIds() {
        return VibratorManagerLogic.getVibratorIds();
    }

    @Override
    public int getCapabilities() {
        return VibratorManagerLogic.getCapabilities();
    }

    @Override
    public VibratorInfo getVibratorInfo(int vibratorId) {
        return null;
    }

    @Override
    public boolean isVibrating(int vibratorId) {
        throw AdapterLog.systemOnly(TAG, "isVibrating");
    }

    @Override
    public boolean registerVibratorStateListener(int vibratorId, IVibratorStateListener listener) {
        throw AdapterLog.systemOnly(TAG, "registerVibratorStateListener");
    }

    @Override
    public boolean unregisterVibratorStateListener(int vibratorId, IVibratorStateListener listener) {
        throw AdapterLog.systemOnly(TAG, "unregisterVibratorStateListener");
    }

    @Override
    public boolean setAlwaysOnEffect(int uid, String opPkg, int alwaysOnId,
            CombinedVibration vibration, VibrationAttributes attributes) {
        throw AdapterLog.systemOnly(TAG, "setAlwaysOnEffect");
    }

    @Override
    public void vibrate(int uid, int deviceId, String opPkg, CombinedVibration vibration,
            VibrationAttributes attributes, String reason, IBinder token) {
        VibratorManagerLogic.checkOwnCaller(uid, Binder.getCallingUid(), opPkg, ownPackage());
        logNoFeatureOnce("vibrate");
    }

    @Override
    public void cancelVibrate(int usageFilter, IBinder token) {
        logNoFeatureOnce("cancelVibrate");
    }

    @Override
    public void performHapticFeedback(int uid, int deviceId, String opPkg, int constant,
            int usage, String reason, int flags, int privFlags) {
        VibratorManagerLogic.checkOwnCaller(uid, Binder.getCallingUid(), opPkg, ownPackage());
        logNoFeatureOnce("performHapticFeedback");
    }

    @Override
    public void performHapticFeedbackForInputDevice(int uid, int deviceId, String opPkg,
            int constant, int inputDeviceId, int inputSource, String reason, int flags,
            int privFlags) {
        VibratorManagerLogic.checkOwnCaller(uid, Binder.getCallingUid(), opPkg, ownPackage());
        logNoFeatureOnce("performHapticFeedbackForInputDevice");
    }

    @Override
    public ICancellationSignal startVendorVibrationSession(int uid, int deviceId, String opPkg,
            int[] vibratorIds, VibrationAttributes attributes, String reason,
            IVibrationSessionCallback callback) {
        throw AdapterLog.systemOnly(TAG, "startVendorVibrationSession");
    }

    @Override
    public void startHapticGeneratorSession(int vibratorId, HapticGeneratorSession.Config config,
            IHapticGeneratorSessionCallback callback) {
        throw AdapterLog.systemOnly(TAG, "startHapticGeneratorSession");
    }
}
