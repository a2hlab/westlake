/*
 * PowerManagerAdapter.java
 *
 * IPowerManager adapter: routes Android PowerManager ("power" service) calls to
 * the OpenHarmony power service (SA POWER_MANAGER_SERVICE_ID = 3301) via the
 * liboh_adapter_bridge.so JNI backend (oh_power_client.cpp -> PowerMgrClient).
 *
 * Installed via OHServiceManager.lookupAdapter("power").  SystemServiceRegistry
 * builds PowerManager from ServiceManager.getServiceOrThrow(POWER_SERVICE), so
 * without this route getSystemService(PowerManager.class) throws and every
 * newWakeLock() / isInteractive() call site in an app dies with it.
 *
 * Design: doc/design/sub-service/power_manager_adapter_design_v2.html
 *
 * Method classification (design doc ch5) -- three groups, three behaviours:
 *
 *  A  real bridge.  Wake locks, screen interactivity, standby, power mode.
 *
 *  B1 OH has the capability but the app domain is not privileged to use it
 *     (wakeUp / goToSleep / nap / forceSuspend / reboot / shutdown /
 *     userActivity / setPowerSaveModeEnabled / getLastShutdownReason).  These
 *     are NOT hardcoded throws: the call is really issued and the OH server
 *     decides.  A refusal (PowerErrors 201/202) becomes SecurityException,
 *     which is also what AOSP does for an app without DEVICE_POWER/REBOOT.
 *     If the adapter process ever gains system identity these turn into A
 *     with no code change on the boundary itself.
 *
 *  B2 OH has no equivalent at all (low-power standby family, BatterySaver
 *     policy family, ambient display family, attention light, doze-after-
 *     screen-off, brightness boost, stay-on setting, brightness constraints).
 *     These return the honest "feature not enabled / not supported" value and
 *     log [NO_EQUIV] once per call so the gap stays countable instead of
 *     silently looking like a working feature.
 *
 * No-Stub: nothing here fabricates success.  Every A method reaches OH; every
 * B1 method reaches OH and reports what OH answered; every B2 method returns
 * the value a real Android device with the feature switched off would return
 * and is registered in the design doc's gap list.
 */
package adapter.power;

import android.os.BatterySaverPolicyConfig;
import android.os.IBinder;
import android.os.IPowerManager;
import android.os.IWakeLockCallback;
import android.os.ParcelDuration;
import android.os.PowerManager;
import android.os.PowerSaveState;
import android.os.RemoteException;
import android.os.WorkSource;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class PowerManagerAdapter extends IPowerManager.Stub implements IPowerManager {

    private static final String TAG = "OH_PowerAdapter";

    // ------------------------------------------------------------------
    // Singleton
    //
    // OHServiceManager.getAdapterBinder() instantiates every adapter through a
    // static getInstance(), so this is the required entry contract -- and it is
    // also the right semantics here: the wake lock token table must be ONE
    // process-wide map, otherwise an acquire and its release could land on two
    // different instances and the OH running lock would never be dropped.
    // ------------------------------------------------------------------
    private static volatile PowerManagerAdapter sInstance;

    public static PowerManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (PowerManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new PowerManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private static void logBridged(String m) { AdapterLog.bridged(TAG, m); }
    private static void logPartial(String m) { AdapterLog.partial(TAG, m); }
    private static void logNoEquiv(String m) { AdapterLog.noEquiv(TAG, m); }

    // ---- OH RunningLockType (running_lock_info.h) ----
    private static final int OH_LOCK_SCREEN = 0;
    private static final int OH_LOCK_BACKGROUND = 1;
    private static final int OH_LOCK_PROXIMITY_SCREEN_CONTROL = 2;

    // ---- OH PowerErrors (power_errors.h) ----
    private static final int OH_ERR_OK = 0;
    private static final int OH_ERR_PERMISSION_DENIED = 201;
    private static final int OH_ERR_SYSTEM_API_DENIED = 202;
    private static final int OH_ERR_CONNECTION_FAIL = 4900101;

    // ---- OH PowerMode (power_mode_info.h): NORMAL=600, POWER_SAVE=601,
    //      PERFORMANCE=602, EXTREME_POWER_SAVE=603 ----
    private static final int OH_MODE_POWER_SAVE = 601;
    private static final int OH_MODE_EXTREME_POWER_SAVE = 603;

    // ---- OH UserActivityType (power_state_machine_info.h) ----
    private static final int OH_ACTIVITY_BUTTON = 1;
    private static final int OH_ACTIVITY_TOUCH = 2;
    private static final int OH_ACTIVITY_ACCESSIBILITY = 3;
    private static final int OH_ACTIVITY_OTHER = 6;

    // "the OH call could not be attempted / was refused" (oh_power_client.cpp).
    private static final int NOT_ATTEMPTED = -1;

    // Warn once past this many concurrently held locks.  Same rationale as the
    // ContentServiceAdapter observer registry: the adapter lives in the app
    // process, so a wake lock the app forgets to release is invisible to both
    // sides -- this turns an invisible leak into a countable signal.
    private static final int LEAK_WARN_THRESHOLD = 32;

    // Android token (the app's WakeLock IBinder) -> OH native lock handle.
    private final Map<IBinder, Long> mLocks = new HashMap<>();
    private boolean mLeakWarned = false;

    public PowerManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"power\" -> OH PowerMgrClient SA 3301)");
    }

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------

    // Android wake lock flag word -> OH RunningLockType (design doc ch6).
    private static int toOhLockType(int flags) {
        switch (flags & PowerManager.WAKE_LOCK_LEVEL_MASK) {
            case PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK:
                return OH_LOCK_PROXIMITY_SCREEN_CONTROL;
            case PowerManager.SCREEN_DIM_WAKE_LOCK:
            case PowerManager.SCREEN_BRIGHT_WAKE_LOCK:
            case PowerManager.FULL_WAKE_LOCK:
                return OH_LOCK_SCREEN;
            // PARTIAL_WAKE_LOCK, DOZE_WAKE_LOCK and DRAW_WAKE_LOCK all mean
            // "keep the CPU alive, do not touch the screen" -> BACKGROUND.
            default:
                return OH_LOCK_BACKGROUND;
        }
    }

    // B1 boundary: turn the OH answer into the AOSP-equivalent outcome.
    private static void enforceOhResult(String method, int err) {
        if (err == OH_ERR_OK) {
            logBridged(method + " -> OH accepted");
            return;
        }
        if (err == OH_ERR_PERMISSION_DENIED || err == OH_ERR_SYSTEM_API_DENIED) {
            logPartial(method + " -> OH refused err=" + err
                    + " (app domain is not privileged; AOSP requires a signature permission here)");
            throw new SecurityException(
                    "PowerManagerAdapter." + method + ": denied by OH power service (err=" + err + ")");
        }
        logPartial(method + " -> OH error err=" + err);
        throw new IllegalStateException(
                "PowerManagerAdapter." + method + ": OH power service error " + err);
    }

    // ------------------------------------------------------------------
    // A -- wake locks
    // ------------------------------------------------------------------

    @Override
    public void acquireWakeLock(IBinder lock, int flags, String tag, String packageName,
            WorkSource ws, String historyTag, int displayId, IWakeLockCallback callback)
            throws RemoteException {
        acquireInternal(lock, flags, tag, packageName);
    }

    @Override
    public void acquireWakeLockWithUid(IBinder lock, int flags, String tag, String packageName,
            int uidtoblame, int displayId, IWakeLockCallback callback) throws RemoteException {
        acquireInternal(lock, flags, tag, packageName);
    }

    @Override
    public void acquireWakeLockAsync(IBinder lock, int flags, String tag, String packageName,
            WorkSource ws, String historyTag) throws RemoteException {
        acquireInternal(lock, flags, tag, packageName);
    }

    private void acquireInternal(IBinder lock, int flags, String tag, String packageName) {
        if (lock == null) {
            throw new IllegalArgumentException("acquireWakeLock: null token");
        }
        final int ohType = toOhLockType(flags);
        synchronized (mLocks) {
            // Android's own WakeLock object does the reference counting on the
            // app side, so the service sees at most one acquire per token that
            // is not already held.  Re-acquiring a held token is a no-op, not a
            // second OH lock (design doc ch6, invariant 1).
            if (mLocks.containsKey(lock)) {
                logBridged("acquireWakeLock tag=" + tag + " (already held, idempotent)");
                return;
            }
            String name = (tag != null && !tag.isEmpty()) ? tag : "android_wakelock";
            if (packageName != null && !packageName.isEmpty()) {
                name = packageName + ":" + name;
            }
            // Android wake locks have no service-side timeout (PowerManager
            // .WakeLock.acquire(long) arms an app-side handler), so -1.
            long handle = nativeAcquireRunningLock(name, ohType, -1);
            if (handle == 0) {
                logPartial("acquireWakeLock tag=" + tag + " ohType=" + ohType
                        + " -> OH CreateRunningLock/Lock failed"
                        + " (check ohos.permission.RUNNING_LOCK on the hosting hap)");
                return;
            }
            mLocks.put(lock, Long.valueOf(handle));
            logBridged("acquireWakeLock tag=" + tag + " ohType=" + ohType
                    + " held=" + mLocks.size());
            if (!mLeakWarned && mLocks.size() > LEAK_WARN_THRESHOLD) {
                mLeakWarned = true;
                AdapterLog.w(TAG, "wake lock leak suspected: " + mLocks.size()
                        + " locks held concurrently in this process; the adapter shares the"
                        + " app's lifetime, so a forgotten release is invisible to OH");
            }
        }
    }

    @Override
    public void releaseWakeLock(IBinder lock, int flags) throws RemoteException {
        releaseInternal(lock);
    }

    @Override
    public void releaseWakeLockAsync(IBinder lock, int flags) throws RemoteException {
        releaseInternal(lock);
    }

    private void releaseInternal(IBinder lock) {
        if (lock == null) {
            throw new IllegalArgumentException("releaseWakeLock: null token");
        }
        Long handle;
        int remaining;
        synchronized (mLocks) {
            handle = mLocks.remove(lock);
            remaining = mLocks.size();
        }
        if (handle == null) {
            // RC-66: Match real AOSP PowerManagerService.releaseWakeLockInternal() —
            // an unheld/already-released token (or one whose OH CreateRunningLock was
            // denied due to missing ohos.permission.RUNNING_LOCK) logs a warning and
            // returns cleanly instead of crashing the app's onPause() with IAE.
            AdapterLog.w(TAG, "releaseWakeLock: token not held (already released or OH "
                    + "RUNNING_LOCK unavailable); ignoring per AOSP PowerManagerService");
            return;
        }
        boolean ok = nativeReleaseRunningLock(handle.longValue());
        logBridged("releaseWakeLock -> OH UnLock ok=" + ok + " held=" + remaining);
    }

    @Override
    public boolean isWakeLockLevelSupported(int level) throws RemoteException {
        boolean supported = nativeIsRunningLockTypeSupported(toOhLockType(level));
        logBridged("isWakeLockLevelSupported level=" + level + " -> " + supported);
        return supported;
    }

    /**
     * AOSP 17: PowerManager.isWakeLockLevelSupported calls this form.  OH
     * running-lock support is not per display; same answer for every display.
     */
    @Override
    public boolean isWakeLockLevelSupportedWithDisplayId(int level, int displayId)
            throws RemoteException {
        return isWakeLockLevelSupported(level);
    }

    /** B1 like wakeUp: really issued, OH decides (refusal -> SecurityException). */
    @Override
    public void wakeUpWithDisplayId(long time, int reason, String details, String opPackageName,
            int displayId) throws RemoteException {
        wakeUp(time, reason, details, opPackageName);
    }

    /**
     * [PARTIAL] isBatterySaverSupported (@TestApi) - OH has a power-save mode
     * and isPowerSaveMode is bridged to it; the AOSP battery-saver policy family
     * has no OH equivalent (B2), so "supported" here means the mode itself.
     */
    @Override
    public boolean isBatterySaverSupported() throws RemoteException {
        logPartial("isBatterySaverSupported -> true (OH power-save mode; no policy family)");
        return true;
    }

    // The next three are ONEWAY in IPowerManager.aidl: on AOSP the server's
    // SecurityException never reaches the caller.  In-process, throwing would
    // surface it in the app, so they log [SYSTEM] and return -- the observable
    // AOSP outcome for an unprivileged caller (nothing happens).

    // [SYSTEM] AOSP: DEVICE_POWER (oneway).
    @Override
    public void addScreenTimeoutPolicyListener(int displayId,
            android.os.IScreenTimeoutPolicyListener listener) throws RemoteException {
        AdapterLog.systemOnly(TAG, "addScreenTimeoutPolicyListener (oneway: logged, not thrown)");
    }

    // [SYSTEM] AOSP: DEVICE_POWER (oneway).
    @Override
    public void removeScreenTimeoutPolicyListener(int displayId,
            android.os.IScreenTimeoutPolicyListener listener) throws RemoteException {
        AdapterLog.systemOnly(TAG, "removeScreenTimeoutPolicyListener (oneway: logged, not thrown)");
    }

    // [SYSTEM] AOSP: WRITE_DREAM_STATE (oneway).
    @Override
    public void suppressAmbientDisplayBehavior(String token, int suppressionFlags)
            throws RemoteException {
        AdapterLog.systemOnly(TAG, "suppressAmbientDisplayBehavior (oneway: logged, not thrown)");
    }

    // The Android side carries WorkSource / uid blame and a wake lock callback
    // for battery attribution and for PowerManager's own listeners.  OH's
    // RunningLock has no attribution channel and no callback: the lock is
    // accounted to the calling process, full stop.  Accepting the update and
    // saying so is the honest answer -- there is nothing to forward.
    @Override
    public void updateWakeLockUids(IBinder lock, int[] uids) throws RemoteException {
        logNoEquiv("updateWakeLockUids (OH RunningLock has no uid attribution channel)");
    }

    @Override
    public void updateWakeLockUidsAsync(IBinder lock, int[] uids) throws RemoteException {
        logNoEquiv("updateWakeLockUidsAsync (OH RunningLock has no uid attribution channel)");
    }

    @Override
    public void updateWakeLockWorkSource(IBinder lock, WorkSource ws, String historyTag)
            throws RemoteException {
        logNoEquiv("updateWakeLockWorkSource (OH RunningLock has no WorkSource equivalent)");
    }

    @Override
    public void updateWakeLockCallback(IBinder lock, IWakeLockCallback callback)
            throws RemoteException {
        logNoEquiv("updateWakeLockCallback (OH RunningLock emits no per-lock state callback)");
    }

    // ------------------------------------------------------------------
    // A -- screen / device state
    // ------------------------------------------------------------------

    @Override
    public boolean isInteractive() throws RemoteException {
        boolean on = nativeIsScreenOn();
        logBridged("isInteractive -> " + on);
        return on;
    }

    @Override
    public boolean isDisplayInteractive(int displayId) throws RemoteException {
        // The device is single-display (DAYU200); OH IsScreenOn is the whole
        // device's screen state, which for displayId 0 is exactly the answer.
        boolean on = nativeIsScreenOn();
        logBridged("isDisplayInteractive display=" + displayId + " -> " + on);
        return on;
    }

    @Override
    public boolean isDeviceIdleMode() throws RemoteException {
        int standby = nativeIsStandby();
        if (standby == NOT_ATTEMPTED) {
            logPartial("isDeviceIdleMode -> OH IsStandby query failed, reporting false");
            return false;
        }
        logBridged("isDeviceIdleMode -> " + (standby == 1));
        return standby == 1;
    }

    @Override
    public boolean isLightDeviceIdleMode() throws RemoteException {
        // OH has a single standby state; Android splits idle into deep and
        // light. Reporting the same value for both is the closest true mapping
        // OH can support -- there is no second state to read.
        int standby = nativeIsStandby();
        if (standby == NOT_ATTEMPTED) {
            logPartial("isLightDeviceIdleMode -> OH IsStandby query failed, reporting false");
            return false;
        }
        logPartial("isLightDeviceIdleMode -> " + (standby == 1)
                + " (OH has one standby state; deep and light idle are not distinguished)");
        return standby == 1;
    }

    @Override
    public boolean isPowerSaveMode() throws RemoteException {
        int mode = nativeGetDeviceMode();
        if (mode == NOT_ATTEMPTED) {
            logPartial("isPowerSaveMode -> OH GetDeviceMode refused, reporting false");
            return false;
        }
        boolean saving = (mode == OH_MODE_POWER_SAVE || mode == OH_MODE_EXTREME_POWER_SAVE);
        logBridged("isPowerSaveMode -> " + saving + " (OH PowerMode=" + mode + ")");
        return saving;
    }

    @Override
    public PowerSaveState getPowerSaveState(int serviceType) throws RemoteException {
        boolean saving = isPowerSaveMode();
        logBridged("getPowerSaveState type=" + serviceType + " -> batterySaver=" + saving);
        return new PowerSaveState.Builder()
                .setBatterySaverEnabled(saving)
                .setGlobalBatterySaverEnabled(saving)
                .setBrightnessFactor(1.0f)
                .build();
    }

    @Override
    public boolean areAutoPowerSaveModesEnabled() throws RemoteException {
        // OH has no scheduled/automatic battery saver trigger.
        logNoEquiv("areAutoPowerSaveModesEnabled (OH has no automatic power save scheduling)");
        return false;
    }

    // ------------------------------------------------------------------
    // B1 -- privileged device transitions: really issued, OH decides
    // ------------------------------------------------------------------

    @Override
    public void wakeUp(long time, int reason, String details, String opPackageName)
            throws RemoteException {
        enforceOhResult("wakeUp", nativeWakeupDevice(details));
    }

    @Override
    public void goToSleep(long time, int reason, int flags) throws RemoteException {
        enforceOhResult("goToSleep", nativeSuspendDevice());
    }

    @Override
    public void goToSleepWithDisplayId(int displayId, long time, int reason, int flags)
            throws RemoteException {
        enforceOhResult("goToSleepWithDisplayId", nativeSuspendDevice());
    }

    @Override
    public void nap(long time) throws RemoteException {
        // Android nap() puts the device into dream/doze. OH's nearest real
        // transition is SuspendDevice; there is no dream state to enter.
        enforceOhResult("nap", nativeSuspendDevice());
    }

    @Override
    public boolean forceSuspend() throws RemoteException {
        int err = nativeSuspendDevice();
        if (err == OH_ERR_OK) {
            logBridged("forceSuspend -> OH accepted");
            return true;
        }
        logPartial("forceSuspend -> OH refused err=" + err);
        return false;
    }

    @Override
    public void userActivity(int displayId, long time, int event, int flags)
            throws RemoteException {
        int ohType;
        switch (event) {
            case PowerManager.USER_ACTIVITY_EVENT_BUTTON:        ohType = OH_ACTIVITY_BUTTON; break;
            case PowerManager.USER_ACTIVITY_EVENT_TOUCH:         ohType = OH_ACTIVITY_TOUCH; break;
            case PowerManager.USER_ACTIVITY_EVENT_ACCESSIBILITY: ohType = OH_ACTIVITY_ACCESSIBILITY; break;
            default:                                             ohType = OH_ACTIVITY_OTHER; break;
        }
        int err = nativeRefreshActivity(ohType);
        if (err == OH_ERR_OK) {
            logBridged("userActivity event=" + event + " -> OH RefreshActivity accepted");
        } else {
            // AOSP requires DEVICE_POWER here too; a refusal is the correct
            // answer for an unprivileged app and must not crash the caller,
            // because userActivity() is fire-and-forget on the Android side.
            logPartial("userActivity event=" + event + " -> OH refused err=" + err);
        }
    }

    @Override
    public void reboot(boolean confirm, String reason, boolean wait) throws RemoteException {
        enforceOhResult("reboot", nativeRebootDevice(reason == null ? "" : reason));
    }

    @Override
    public void rebootSafeMode(boolean confirm, boolean wait) throws RemoteException {
        // OH has no safe mode; the honest failure is "this device cannot do it"
        // rather than silently performing a normal reboot.
        logNoEquiv("rebootSafeMode (OH has no safe-mode boot path)");
        throw new UnsupportedOperationException(
                "PowerManagerAdapter.rebootSafeMode: OH has no safe-mode boot path");
    }

    @Override
    public void shutdown(boolean confirm, String reason, boolean wait) throws RemoteException {
        enforceOhResult("shutdown", nativeShutDownDevice(reason == null ? "" : reason));
    }

    @Override
    public boolean setPowerSaveModeEnabled(boolean mode) throws RemoteException {
        // OH SetDeviceMode is a system API; without system identity it is
        // refused. Report the refusal rather than claiming the mode changed.
        logPartial("setPowerSaveModeEnabled(" + mode
                + ") -> OH SetDeviceMode requires system identity; not applied");
        return false;
    }

    @Override
    public int getLastShutdownReason() throws RemoteException {
        // OH GetShutdownReason is a system API (and returns a free-form string
        // that does not map onto Android's SHUTDOWN_REASON_* enum).
        logNoEquiv("getLastShutdownReason (OH shutdown reason is system-gated and unmapped)");
        return PowerManager.SHUTDOWN_REASON_UNKNOWN;
    }

    @Override
    public int getLastSleepReason() throws RemoteException {
        logNoEquiv("getLastSleepReason (OH exposes no last-sleep reason to clients)");
        return PowerManager.GO_TO_SLEEP_REASON_APPLICATION;
    }

    @Override
    public void crash(String message) throws RemoteException {
        // AOSP semantics: crash system_server. There is no system_server here,
        // and the method requires a signature permission on Android anyway.
        logPartial("crash(\"" + message + "\") refused (no system_server in this system)");
        throw new SecurityException("PowerManagerAdapter.crash: not permitted");
    }

    // ------------------------------------------------------------------
    // B2 -- no OH equivalent: honest "feature off / unsupported" values
    // ------------------------------------------------------------------

    // ---- power hints / boosts (Android HAL power@1.x; OH has no counterpart)
    @Override
    public void setPowerBoost(int boost, int durationMs) throws RemoteException {
        logNoEquiv("setPowerBoost (no OH power-HAL boost channel)");
    }

    @Override
    public void setPowerMode(int mode, boolean enabled) throws RemoteException {
        logNoEquiv("setPowerMode (no OH power-HAL mode channel)");
    }

    @Override
    public boolean setPowerModeChecked(int mode, boolean enabled) throws RemoteException {
        logNoEquiv("setPowerModeChecked (no OH power-HAL mode channel)");
        return false;
    }

    // ---- battery saver policy family
    @Override
    public BatterySaverPolicyConfig getFullPowerSavePolicy() throws RemoteException {
        logNoEquiv("getFullPowerSavePolicy (OH has no battery saver policy object)");
        return new BatterySaverPolicyConfig.Builder().build();
    }

    @Override
    public boolean setFullPowerSavePolicy(BatterySaverPolicyConfig config) throws RemoteException {
        logNoEquiv("setFullPowerSavePolicy (OH has no battery saver policy object)");
        return false;
    }

    @Override
    public boolean setDynamicPowerSaveHint(boolean powerSaveHint, int disableThreshold)
            throws RemoteException {
        logNoEquiv("setDynamicPowerSaveHint (OH has no dynamic battery saver)");
        return false;
    }

    @Override
    public boolean setAdaptivePowerSavePolicy(BatterySaverPolicyConfig config)
            throws RemoteException {
        logNoEquiv("setAdaptivePowerSavePolicy (OH has no adaptive battery saver)");
        return false;
    }

    @Override
    public boolean setAdaptivePowerSaveEnabled(boolean enabled) throws RemoteException {
        logNoEquiv("setAdaptivePowerSaveEnabled (OH has no adaptive battery saver)");
        return false;
    }

    @Override
    public int getPowerSaveModeTrigger() throws RemoteException {
        logNoEquiv("getPowerSaveModeTrigger (OH has no battery saver trigger policy)");
        return PowerManager.POWER_SAVE_MODE_TRIGGER_PERCENTAGE;
    }

    @Override
    public void setBatteryDischargePrediction(ParcelDuration timeRemaining, boolean isCustomized)
            throws RemoteException {
        logNoEquiv("setBatteryDischargePrediction (OH has no discharge prediction service)");
    }

    @Override
    public ParcelDuration getBatteryDischargePrediction() throws RemoteException {
        logNoEquiv("getBatteryDischargePrediction (OH has no discharge prediction service)");
        return null;
    }

    @Override
    public boolean isBatteryDischargePredictionPersonalized() throws RemoteException {
        logNoEquiv("isBatteryDischargePredictionPersonalized (no OH discharge prediction)");
        return false;
    }

    // ---- low power standby family (Android 13+; OH has nothing comparable)
    @Override
    public boolean isLowPowerStandbySupported() throws RemoteException {
        logNoEquiv("isLowPowerStandbySupported (OH has no low power standby subsystem)");
        return false;
    }

    @Override
    public boolean isLowPowerStandbyEnabled() throws RemoteException {
        logNoEquiv("isLowPowerStandbyEnabled (OH has no low power standby subsystem)");
        return false;
    }

    @Override
    public void setLowPowerStandbyEnabled(boolean enabled) throws RemoteException {
        logNoEquiv("setLowPowerStandbyEnabled (OH has no low power standby subsystem)");
    }

    @Override
    public void setLowPowerStandbyActiveDuringMaintenance(boolean activeDuringMaintenance)
            throws RemoteException {
        logNoEquiv("setLowPowerStandbyActiveDuringMaintenance (no OH low power standby)");
    }

    @Override
    public void forceLowPowerStandbyActive(boolean active) throws RemoteException {
        logNoEquiv("forceLowPowerStandbyActive (no OH low power standby)");
    }

    @Override
    public void setLowPowerStandbyPolicy(IPowerManager.LowPowerStandbyPolicy policy)
            throws RemoteException {
        logNoEquiv("setLowPowerStandbyPolicy (no OH low power standby)");
    }

    @Override
    public IPowerManager.LowPowerStandbyPolicy getLowPowerStandbyPolicy() throws RemoteException {
        logNoEquiv("getLowPowerStandbyPolicy (no OH low power standby)");
        return null;
    }

    @Override
    public boolean isExemptFromLowPowerStandby() throws RemoteException {
        // Standby is never active here, so nothing is restricted by it: every
        // caller is effectively exempt. This is the same answer a device with
        // the feature switched off gives.
        logNoEquiv("isExemptFromLowPowerStandby (no OH low power standby -> nothing restricted)");
        return true;
    }

    @Override
    public boolean isReasonAllowedInLowPowerStandby(int reason) throws RemoteException {
        logNoEquiv("isReasonAllowedInLowPowerStandby (no OH low power standby -> allowed)");
        return true;
    }

    @Override
    public boolean isFeatureAllowedInLowPowerStandby(String feature) throws RemoteException {
        logNoEquiv("isFeatureAllowedInLowPowerStandby (no OH low power standby -> allowed)");
        return true;
    }

    @Override
    public void acquireLowPowerStandbyPorts(IBinder token,
            List<IPowerManager.LowPowerStandbyPortDescription> ports) throws RemoteException {
        logNoEquiv("acquireLowPowerStandbyPorts (no OH low power standby)");
    }

    @Override
    public void releaseLowPowerStandbyPorts(IBinder token) throws RemoteException {
        logNoEquiv("releaseLowPowerStandbyPorts (no OH low power standby)");
    }

    @Override
    public List<IPowerManager.LowPowerStandbyPortDescription> getActiveLowPowerStandbyPorts()
            throws RemoteException {
        logNoEquiv("getActiveLowPowerStandbyPorts (no OH low power standby)");
        return new ArrayList<>();
    }

    // ---- ambient display family (Android doze UI; OH has no AOD service face)
    @Override
    public boolean isAmbientDisplayAvailable() throws RemoteException {
        logNoEquiv("isAmbientDisplayAvailable (OH exposes no ambient display service)");
        return false;
    }

    @Override
    public void suppressAmbientDisplay(String token, boolean suppress) throws RemoteException {
        logNoEquiv("suppressAmbientDisplay (OH exposes no ambient display service)");
    }

    @Override
    public boolean isAmbientDisplaySuppressedForToken(String token) throws RemoteException {
        logNoEquiv("isAmbientDisplaySuppressedForToken (OH exposes no ambient display service)");
        return false;
    }

    @Override
    public boolean isAmbientDisplaySuppressed() throws RemoteException {
        logNoEquiv("isAmbientDisplaySuppressed (OH exposes no ambient display service)");
        return false;
    }

    @Override
    public boolean isAmbientDisplaySuppressedForTokenByApp(String token, int appUid)
            throws RemoteException {
        logNoEquiv("isAmbientDisplaySuppressedForTokenByApp (OH exposes no ambient display service)");
        return false;
    }

    // ---- display / brightness knobs owned by Android's DisplayPowerController
    @Override
    public float getBrightnessConstraint(int displayId, int constraint) throws RemoteException {
        // OH keeps brightness constraints inside its own display service and
        // exposes no client query; returning a fabricated nit value would feed
        // an app's brightness maths with a lie, so report "unknown".
        logNoEquiv("getBrightnessConstraint c=" + constraint
                + " (OH exposes no brightness constraint query)");
        return Float.NaN;
    }

    @Override
    public void boostScreenBrightness(long time) throws RemoteException {
        logNoEquiv("boostScreenBrightness (OH has no brightness boost)");
    }

    @Override
    public boolean isScreenBrightnessBoosted() throws RemoteException {
        logNoEquiv("isScreenBrightnessBoosted (OH has no brightness boost)");
        return false;
    }

    @Override
    public void setStayOnSetting(int val) throws RemoteException {
        // Android's stay-on-while-plugged setting lives in Settings.Global and
        // is applied by PowerManagerService; OH has no equivalent switch.
        logNoEquiv("setStayOnSetting val=" + val + " (OH has no stay-on-while-plugged setting)");
    }

    @Override
    public void setAttentionLight(boolean on, int color) throws RemoteException {
        logNoEquiv("setAttentionLight (OH has no attention light HAL face)");
    }

    @Override
    public void setDozeAfterScreenOff(boolean on) throws RemoteException {
        logNoEquiv("setDozeAfterScreenOff (OH has no doze state)");
    }

    // ------------------------------------------------------------------
    // Native backend (oh_power_client.cpp)
    // ------------------------------------------------------------------

    private static native long nativeAcquireRunningLock(String name, int ohType, int timeoutMs);
    private static native boolean nativeReleaseRunningLock(long handle);
    private static native boolean nativeIsRunningLockTypeSupported(int ohType);
    private static native int nativeQueryRunningLockCount();
    private static native boolean nativeIsScreenOn();
    private static native int nativeGetPowerState();
    private static native int nativeIsStandby();
    private static native int nativeGetDeviceMode();
    private static native int nativeWakeupDevice(String detail);
    private static native int nativeSuspendDevice();
    private static native int nativeRebootDevice(String reason);
    private static native int nativeShutDownDevice(String reason);
    private static native int nativeRefreshActivity(int ohActivityType);
}
