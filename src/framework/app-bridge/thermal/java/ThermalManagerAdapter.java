/*
 * ThermalManagerAdapter.java
 *
 * IThermalService adapter: routes Android "thermalservice" calls to the
 * OpenHarmony thermal_manager service via the liboh_adapter_bridge.so JNI
 * backend (oh_thermal_client.cpp -> ThermalMgrClient).
 *
 * Why this domain exists: AOSP's SystemServiceRegistry builds PowerManager from
 * BOTH the "power" and the "thermalservice" binders (two getServiceOrThrow calls
 * in one fetcher).  Before this adapter existed, the second one threw
 * ServiceNotFoundException, the fetcher swallowed it, and every app saw
 * getSystemService(POWER_SERVICE) == null -- with no hint that thermal was the
 * missing half.  Routing thermalservice is therefore the precondition for the
 * whole power domain, not a separate nice-to-have.
 *
 * Design: doc/design/sub-service/thermal_service_adapter_design.html
 *
 * Method classification (design doc ch5):
 *   A  real bridge  -- thermal status, status listeners, temperatures,
 *                      temperature listeners (8 methods)
 *   B2 honest gap   -- cooling devices (x2) and thermal headroom (3 methods):
 *                      OH keeps cooling actions inside the server's policy and
 *                      exposes no device-level readings and no headroom
 *                      forecast.  Empty array / NaN are the values a real
 *                      Android device without those sources returns, and NaN is
 *                      explicitly part of getThermalHeadroom's public contract.
 *
 * No-Stub: nothing here fabricates a measurement.  In particular OH's
 * GetThermalSensorTemp gives the client no way to separate "query failed" from
 * "really 0 mC" (it drops the private helper's success flag), so a zero reading
 * is DROPPED rather than reported as 0 C -- see readSensor().
 */
package adapter.thermal;

import android.os.CoolingDevice;
import android.os.Handler;
import android.os.Looper;
import android.os.IThermalEventListener;
import android.os.IThermalService;
import android.os.IThermalStatusListener;
import android.os.PowerManager;
import android.os.RemoteException;
import android.os.Temperature;

import adapter.core.AdapterLog;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class ThermalManagerAdapter extends IThermalService.Stub implements IThermalService {

    private static final String TAG = "OH_ThermalAdapter";

    // ------------------------------------------------------------------
    // Singleton -- OHServiceManager.getAdapterBinder() instantiates adapters
    // through a static getInstance(), and the listener registries must be one
    // process-wide set.
    // ------------------------------------------------------------------
    private static volatile ThermalManagerAdapter sInstance;

    public static ThermalManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (ThermalManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new ThermalManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private static void logBridged(String m) { AdapterLog.bridged(TAG, m); }
    private static void logPartial(String m) { AdapterLog.partial(TAG, m); }
    private static void logNoEquiv(String m) { AdapterLog.noEquiv(TAG, m); }

    // ---- OH ThermalLevel (thermal_level_info.h) ----
    private static final int OH_COOL = 0;
    private static final int OH_NORMAL = 1;
    private static final int OH_WARM = 2;
    private static final int OH_HOT = 3;
    private static final int OH_OVERHEATED = 4;
    private static final int OH_WARNING = 5;
    private static final int OH_EMERGENCY = 6;
    private static final int OH_ESCAPE = 7;

    // ---- OH SensorType (thermal_srv_sensor_info.h) ----
    private static final int OH_SENSOR_SOC = 0;
    private static final int OH_SENSOR_BATTERY = 1;
    private static final int OH_SENSOR_SHELL = 2;

    /**
     * The three OH sensors whose Android counterpart is unambiguous.  Column
     * order: OH SensorType, OH sensor name as used by the temperature callback
     * and by thermal_service_config.xml, Android Temperature type.
     *
     * The remaining product sensors (cpu / charger / ambient / ap / pa) land in
     * OH's SENSOR1..SENSOR7 slots and have no Android Temperature category that
     * is certainly equivalent, so they are deliberately not mapped rather than
     * guessed.  See the design doc gap list.
     */
    private static final int[][] SENSOR_MAP = {
        { OH_SENSOR_SOC,     Temperature.TYPE_CPU },
        { OH_SENSOR_BATTERY, Temperature.TYPE_BATTERY },
        { OH_SENSOR_SHELL,   Temperature.TYPE_SKIN },
    };
    private static final String[] SENSOR_NAMES = { "soc", "battery", "shell" };

    // OH reports millidegree Celsius; Android Temperature carries degrees C.
    private static final float MILLI_PER_DEGREE = 1000.0f;

    // Warn once past this many concurrently registered listeners: the adapter
    // shares the app's lifetime, so a listener the app forgets to unregister is
    // invisible to both sides.  Same treatment as the wake lock and content
    // observer registries.
    private static final int LEAK_WARN_THRESHOLD = 32;

    // Registries.  LinkedHashMap keyed by the listener's binder gives
    // RemoteCallbackList's identity semantics (one entry per binder) plus a
    // stable fan-out order.
    private final Map<android.os.IBinder, IThermalStatusListener> mStatusListeners =
            new LinkedHashMap<>();
    private final Map<android.os.IBinder, Integer> mEventListenerTypes = new LinkedHashMap<>();
    private final Map<android.os.IBinder, IThermalEventListener> mEventListeners =
            new LinkedHashMap<>();

    // Type filter sentinel for listeners registered without a type.
    private static final int TYPE_ANY = Integer.MIN_VALUE;

    private boolean mStatusLeakWarned = false;
    private boolean mEventLeakWarned = false;
    private boolean mZeroReadingExplained = false;

    public ThermalManagerAdapter() {
        AdapterLog.i(TAG, "instantiated (routes \"thermalservice\" -> OH ThermalMgrClient)");
    }

    // ------------------------------------------------------------------
    // Mapping (design doc ch6)
    // ------------------------------------------------------------------

    /**
     * OH ThermalLevel -> Android THERMAL_STATUS_*.  Monotone non-decreasing:
     * a higher OH level never maps to a lower Android status, so an app's
     * "status >= MODERATE -> reduce work" test cannot be un-tripped by the
     * mapping itself.  COOL and NORMAL both mean "no throttling in progress",
     * which is exactly Android's NONE.
     */
    private static int toAndroidStatus(int ohLevel) {
        switch (ohLevel) {
            case OH_COOL:
            case OH_NORMAL:     return PowerManager.THERMAL_STATUS_NONE;
            case OH_WARM:       return PowerManager.THERMAL_STATUS_LIGHT;
            case OH_HOT:        return PowerManager.THERMAL_STATUS_MODERATE;
            case OH_OVERHEATED: return PowerManager.THERMAL_STATUS_SEVERE;
            case OH_WARNING:    return PowerManager.THERMAL_STATUS_CRITICAL;
            case OH_EMERGENCY:  return PowerManager.THERMAL_STATUS_EMERGENCY;
            case OH_ESCAPE:     return PowerManager.THERMAL_STATUS_SHUTDOWN;
            default:            return PowerManager.THERMAL_STATUS_NONE;
        }
    }

    private static int androidTypeToOhSensor(int androidType) {
        for (int[] row : SENSOR_MAP) {
            if (row[1] == androidType) return row[0];
        }
        return -1;
    }

    private static int ohSensorNameToAndroidType(String name) {
        if (name == null) return Temperature.TYPE_UNKNOWN;
        for (int i = 0; i < SENSOR_NAMES.length; i++) {
            if (SENSOR_NAMES[i].equals(name)) return SENSOR_MAP[i][1];
        }
        return Temperature.TYPE_UNKNOWN;
    }

    // ------------------------------------------------------------------
    // A -- thermal status
    // ------------------------------------------------------------------

    @Override
    public int getCurrentThermalStatus() throws RemoteException {
        int ohLevel = nativeGetThermalLevel();
        int status = toAndroidStatus(ohLevel);
        logBridged("getCurrentThermalStatus -> " + status + " (OH level=" + ohLevel + ")");
        return status;
    }

    @Override
    public boolean registerThermalStatusListener(IThermalStatusListener listener)
            throws RemoteException {
        if (listener == null) return false;
        final android.os.IBinder key = listener.asBinder();
        boolean needSubscribe;
        int size;
        synchronized (mStatusListeners) {
            if (mStatusListeners.containsKey(key)) {
                logBridged("registerThermalStatusListener (already registered, idempotent)");
                return true;
            }
            needSubscribe = mStatusListeners.isEmpty();
            mStatusListeners.put(key, listener);
            size = mStatusListeners.size();
            if (!mStatusLeakWarned && size > LEAK_WARN_THRESHOLD) {
                mStatusLeakWarned = true;
                AdapterLog.w(TAG, "thermal status listener leak suspected: " + size
                        + " listeners registered in this process");
            }
        }
        if (needSubscribe && !nativeStartLevelWatch()) {
            logPartial("registerThermalStatusListener: OH SubscribeThermalLevelCallback refused;"
                    + " the listener is registered but will only see the initial value");
        }
        // AOSP's ThermalService pushes the current status right after a
        // successful registration; apps rely on it for their first frame.
        try {
            listener.onStatusChange(getCurrentThermalStatus());
        } catch (RemoteException e) {
            // oneway on a same-process binder: nothing to recover, just record.
            AdapterLog.w(TAG, "registerThermalStatusListener: initial push failed: " + e);
        }
        logBridged("registerThermalStatusListener -> registered=" + size);
        return true;
    }

    @Override
    public boolean unregisterThermalStatusListener(IThermalStatusListener listener)
            throws RemoteException {
        if (listener == null) return false;
        final android.os.IBinder key = listener.asBinder();
        boolean removed;
        boolean nowEmpty;
        synchronized (mStatusListeners) {
            removed = mStatusListeners.remove(key) != null;
            nowEmpty = mStatusListeners.isEmpty();
        }
        if (removed && nowEmpty) {
            nativeStopLevelWatch();
        }
        logBridged("unregisterThermalStatusListener -> removed=" + removed);
        return removed;
    }

    // ------------------------------------------------------------------
    // A -- temperatures
    // ------------------------------------------------------------------

    /**
     * Reads one OH sensor.  Returns null when there is no usable reading.
     *
     * OH's GetThermalSensorTemp drops the success flag of the private
     * GetThermalSrvSensorInfo, so a failed query is returned as the
     * default-constructed 0.  A 0.000 C reading for the SoC, the battery or the
     * shell is not physically plausible on this board, so 0 is treated as "no
     * reading" and the sensor is omitted from the result.  The alternative --
     * reporting 0 C -- would hand the caller a fabricated measurement.
     */
    private Temperature readSensor(int ohSensorType, int androidType, int status) {
        int milli = nativeGetSensorTemp(ohSensorType);
        if (milli == 0) {
            if (!mZeroReadingExplained) {
                mZeroReadingExplained = true;
                logPartial("sensor ohType=" + ohSensorType + " read 0 mC; OH's client API cannot"
                        + " separate a failed query from a real 0 C, so such readings are omitted"
                        + " rather than reported as 0 C");
            }
            return null;
        }
        return new Temperature(milli / MILLI_PER_DEGREE, androidType,
                SENSOR_NAMES[indexOfOhSensor(ohSensorType)], status);
    }

    private static int indexOfOhSensor(int ohSensorType) {
        for (int i = 0; i < SENSOR_MAP.length; i++) {
            if (SENSOR_MAP[i][0] == ohSensorType) return i;
        }
        return 0;
    }

    @Override
    public Temperature[] getCurrentTemperatures() throws RemoteException {
        final int status = getCurrentThermalStatus();
        List<Temperature> out = new ArrayList<>(SENSOR_MAP.length);
        for (int[] row : SENSOR_MAP) {
            Temperature t = readSensor(row[0], row[1], status);
            if (t != null) out.add(t);
        }
        logBridged("getCurrentTemperatures -> " + out.size() + " of " + SENSOR_MAP.length
                + " mapped sensors readable");
        return out.toArray(new Temperature[0]);
    }

    @Override
    public Temperature[] getCurrentTemperaturesWithType(int type) throws RemoteException {
        int ohSensor = androidTypeToOhSensor(type);
        if (ohSensor < 0) {
            logPartial("getCurrentTemperaturesWithType type=" + type
                    + " has no OH sensor with a certain equivalent; returning empty");
            return new Temperature[0];
        }
        Temperature t = readSensor(ohSensor, type, getCurrentThermalStatus());
        logBridged("getCurrentTemperaturesWithType type=" + type
                + " -> " + (t != null ? "1 reading" : "no usable reading"));
        return (t != null) ? new Temperature[] { t } : new Temperature[0];
    }

    // ------------------------------------------------------------------
    // A -- temperature (thermal event) listeners
    // ------------------------------------------------------------------

    @Override
    public boolean registerThermalEventListener(IThermalEventListener listener)
            throws RemoteException {
        return registerEventListener(listener, TYPE_ANY);
    }

    @Override
    public boolean registerThermalEventListenerWithType(IThermalEventListener listener, int type)
            throws RemoteException {
        return registerEventListener(listener, type);
    }

    private boolean registerEventListener(IThermalEventListener listener, int type) {
        if (listener == null) return false;
        final android.os.IBinder key = listener.asBinder();
        boolean needSubscribe;
        int size;
        synchronized (mEventListeners) {
            if (mEventListeners.containsKey(key)) {
                mEventListenerTypes.put(key, Integer.valueOf(type));
                logBridged("registerThermalEventListener (already registered, type updated)");
                return true;
            }
            needSubscribe = mEventListeners.isEmpty();
            mEventListeners.put(key, listener);
            mEventListenerTypes.put(key, Integer.valueOf(type));
            size = mEventListeners.size();
            if (!mEventLeakWarned && size > LEAK_WARN_THRESHOLD) {
                mEventLeakWarned = true;
                AdapterLog.w(TAG, "thermal event listener leak suspected: " + size
                        + " listeners registered in this process");
            }
        }
        if (needSubscribe && !nativeStartTempWatch(SENSOR_NAMES)) {
            logPartial("registerThermalEventListener: OH SubscribeThermalTempCallback refused;"
                    + " the listener is registered but will receive no updates");
        }
        logBridged("registerThermalEventListener type="
                + (type == TYPE_ANY ? "any" : String.valueOf(type)) + " -> registered=" + size);
        return true;
    }

    @Override
    public boolean unregisterThermalEventListener(IThermalEventListener listener)
            throws RemoteException {
        if (listener == null) return false;
        final android.os.IBinder key = listener.asBinder();
        boolean removed;
        boolean nowEmpty;
        synchronized (mEventListeners) {
            removed = mEventListeners.remove(key) != null;
            mEventListenerTypes.remove(key);
            nowEmpty = mEventListeners.isEmpty();
        }
        if (removed && nowEmpty) {
            nativeStopTempWatch();
        }
        logBridged("unregisterThermalEventListener -> removed=" + removed);
        return removed;
    }

    // ------------------------------------------------------------------
    // Callbacks from OH (oh_thermal_client.cpp, on an IPC binder thread)
    //
    // Both entries below are invoked on an OH IPC binder thread.  They do NOT
    // fan out there: every dispatch hops to the main looper first.
    //
    // Why (2026-09-10): an app-side IThermalStatusListener / IThermalEventListener
    // is written against AOSP, where ThermalService delivers on the app's main
    // thread.  Chromium's listener takes the callback and hands the event to its
    // own thread pool; running the fan-out on a foreign OH binder thread means
    // the listener touches app objects from a thread the app never expected,
    // which is how a thread-affine object graph turns into a null dereference.
    // Same rule the rest of this project follows for every OH-originated
    // callback (OH binder thread -> post to the main looper).
    // ------------------------------------------------------------------

    // Lazily obtained, NEVER in <clinit>.  register_ThermalManagerAdapter runs in
    // the ZYGOTE process while JNI_OnLoad wires this class up, and a zygote has no
    // prepared main looper: a static initialiser calling Looper.getMainLooper()
    // returns null there, new Handler(null) throws, the class fails to initialise,
    // JNI registration fails, and the zygote itself dies -- taking every app with
    // it (2026-09-10, measured: ExceptionInInitializerError at OHEnvironment.<clinit>
    // -> register_ThermalManagerAdapter).  By the time a callback can arrive the
    // process is a real app with a live main looper.
    private static volatile Handler sMainHandler;

    private static Handler mainHandler() {
        Handler h = sMainHandler;
        if (h == null) {
            Looper l = Looper.getMainLooper();
            if (l == null) {
                return null;
            }
            h = new Handler(l);
            sMainHandler = h;
        }
        return h;
    }

    /** OH thermal level changed.  Called from a binder thread; hops to main. */
    public static void onOhThermalLevel(int ohLevel) {
        final ThermalManagerAdapter self = sInstance;
        if (self == null) return;
        final int status = toAndroidStatus(ohLevel);
        Handler h = mainHandler();
        if (h == null) {
            // No main looper (should not happen once an app is running).  Falling
            // back to the binder thread is the old behaviour: worse, but a dropped
            // thermal event is worse still.
            AdapterLog.w(TAG, "onOhThermalLevel: no main looper, dispatching on binder thread");
            self.dispatchStatus(status);
            return;
        }
        h.post(new Runnable() {
            @Override public void run() { self.dispatchStatus(status); }
        });
    }

    private void dispatchStatus(int status) {
        // Snapshot under the lock, call out without it: a listener that
        // registers or unregisters from inside its own callback would otherwise
        // deadlock against this fan-out.
        List<IThermalStatusListener> snapshot;
        synchronized (mStatusListeners) {
            snapshot = new ArrayList<>(mStatusListeners.values());
        }
        logBridged("OH level changed -> status=" + status + " fanout=" + snapshot.size());
        for (IThermalStatusListener l : snapshot) {
            try {
                l.onStatusChange(status);
            } catch (RemoteException e) {
                AdapterLog.w(TAG, "dispatchStatus: listener threw: " + e);
            }
        }
    }

    /** OH temperature readings changed.  Called from a binder thread; hops to main. */
    public static void onOhThermalTemp(String[] names, int[] millis) {
        final ThermalManagerAdapter self = sInstance;
        if (self == null || names == null || millis == null) return;
        // Copy before the hop: the arrays come from JNI-built locals whose
        // lifetime ends when this binder call returns.
        final String[] fNames = names.clone();
        final int[] fMillis = millis.clone();
        Handler h = mainHandler();
        if (h == null) {
            AdapterLog.w(TAG, "onOhThermalTemp: no main looper, dispatching on binder thread");
            self.dispatchTemps(fNames, fMillis);
            return;
        }
        h.post(new Runnable() {
            @Override public void run() { self.dispatchTemps(fNames, fMillis); }
        });
    }

    private void dispatchTemps(String[] names, int[] millis) {
        final int status;
        try {
            status = getCurrentThermalStatus();
        } catch (RemoteException e) {
            return;
        }
        List<IThermalEventListener> snapshot;
        List<Integer> types;
        synchronized (mEventListeners) {
            snapshot = new ArrayList<>(mEventListeners.values());
            types = new ArrayList<>();
            for (android.os.IBinder k : mEventListeners.keySet()) {
                Integer t = mEventListenerTypes.get(k);
                types.add(t == null ? Integer.valueOf(TYPE_ANY) : t);
            }
        }
        if (snapshot.isEmpty()) return;

        final int n = Math.min(names.length, millis.length);
        for (int i = 0; i < n; i++) {
            int androidType = ohSensorNameToAndroidType(names[i]);
            if (androidType == Temperature.TYPE_UNKNOWN) continue;   // unmapped OH sensor
            if (millis[i] == 0) continue;                            // see readSensor()
            Temperature t = new Temperature(millis[i] / MILLI_PER_DEGREE, androidType,
                    names[i], status);
            for (int j = 0; j < snapshot.size(); j++) {
                int want = types.get(j).intValue();
                if (want != TYPE_ANY && want != androidType) continue;
                try {
                    snapshot.get(j).notifyThrottling(t);
                } catch (RemoteException e) {
                    AdapterLog.w(TAG, "dispatchTemps: listener threw: " + e);
                }
            }
        }
    }

    // ------------------------------------------------------------------
    // B2 -- no OH equivalent
    // ------------------------------------------------------------------

    @Override
    public CoolingDevice[] getCurrentCoolingDevices() throws RemoteException {
        // OH executes cooling actions inside the thermal service's policy
        // (cpu_big / cpu_lit / gpu / lcd levels in its action log) and exposes
        // no per-device readings to clients.  An empty array is the true answer
        // for "this device reports no cooling devices to apps".
        logNoEquiv("getCurrentCoolingDevices (OH keeps cooling actions server-side)");
        return new CoolingDevice[0];
    }

    @Override
    public CoolingDevice[] getCurrentCoolingDevicesWithType(int type) throws RemoteException {
        logNoEquiv("getCurrentCoolingDevicesWithType type=" + type
                + " (OH keeps cooling actions server-side)");
        return new CoolingDevice[0];
    }

    @Override
    public float getThermalHeadroom(int forecastSeconds) throws RemoteException {
        // NaN is part of getThermalHeadroom's published contract for "no
        // forecast available", so callers already handle it.  Returning 0.0f
        // would read as "throttling is imminent" and 1.0f as "plenty of room" --
        // both fabricated.
        logNoEquiv("getThermalHeadroom forecast=" + forecastSeconds
                + "s (OH has no headroom forecast) -> NaN");
        return Float.NaN;
    }

    // ------------------------------------------------------------------
    // AOSP 17 additions (R-036)
    // ------------------------------------------------------------------

    /** A: per-device form used by PowerManager; this process has one device. */
    @Override
    public int getCurrentThermalStatusForDevice(int deviceId) throws RemoteException {
        return getCurrentThermalStatus();
    }

    /** A: per-device form of registerThermalStatusListener; one device. */
    @Override
    public boolean registerThermalStatusListenerForDevice(int deviceId,
            IThermalStatusListener listener) throws RemoteException {
        return registerThermalStatusListener(listener);
    }

    /** android.os.Temperature.THROTTLING_SHUTDOWN + 1: one threshold per status. */
    private static final int THERMAL_STATUS_COUNT = 7;

    /**
     * B2: PowerManager.getThermalHeadroomThresholds skips NaN entries; OH has
     * no headroom model, so every threshold is NaN, consistent with
     * getThermalHeadroom.
     */
    @Override
    public float[] getThermalHeadroomThresholds() throws RemoteException {
        logNoEquiv("getThermalHeadroomThresholds (OH has no headroom model) -> all NaN");
        float[] t = new float[THERMAL_STATUS_COUNT];
        java.util.Arrays.fill(t, Float.NaN);
        return t;
    }

    /**
     * B2 headroom listeners.  The registration is kept so unregister answers
     * truthfully, but with no headroom source there is never a change to
     * report.  Registration must not fail for a new listener: PowerManager
     * treats false as "already registered" and throws.
     */
    private final Map<android.os.IBinder, android.os.IThermalHeadroomListener>
            mHeadroomListeners = new LinkedHashMap<>();

    @Override
    public boolean registerThermalHeadroomListener(android.os.IThermalHeadroomListener listener)
            throws RemoteException {
        if (listener == null) return false;
        boolean added;
        synchronized (mHeadroomListeners) {
            added = mHeadroomListeners.putIfAbsent(listener.asBinder(), listener) == null;
        }
        logNoEquiv("registerThermalHeadroomListener -> " + added
                + " (OH has no headroom source; no callbacks will follow)");
        return added;
    }

    @Override
    public boolean unregisterThermalHeadroomListener(
            android.os.IThermalHeadroomListener listener) throws RemoteException {
        if (listener == null) return false;
        synchronized (mHeadroomListeners) {
            return mHeadroomListeners.remove(listener.asBinder()) != null;
        }
    }

    // ------------------------------------------------------------------
    // Native backend (oh_thermal_client.cpp)
    // ------------------------------------------------------------------

    private static native int nativeGetThermalLevel();
    private static native int nativeGetSensorTemp(int ohSensorType);
    private static native boolean nativeStartLevelWatch();
    private static native boolean nativeStopLevelWatch();
    private static native boolean nativeStartTempWatch(String[] sensorNames);
    private static native boolean nativeStopTempWatch();
}
