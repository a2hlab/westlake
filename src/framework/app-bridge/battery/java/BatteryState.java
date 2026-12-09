/*
 * BatteryState.java
 *
 * OH's battery state for this process (R-ADP-073).  Two sources, one shape (the keys of oh_event_params.h):
 *   - on demand, BatteryService's getters as @ohos.batteryInfo reads them (nativeGetBatteryInfo,
 *     battery/jni/oh_battery_client.cpp), at most once per CACHE_MS;
 *   - every usual.event.BATTERY_CHANGED an app receiver gets (CommonEventReceiverBridge).
 * OH's battery event is not sticky and CES hands sticky events to system apps only, so the on-demand read is what
 * makes the first answer right.  The rules -- caching, failed-read throttle, concurrent readers, events during a
 * read, merging, the currents -- are BatteryStateMachine's (host-tested); this class adds the clock, the JNI read
 * and the logging.
 *
 * When BatteryService cannot be reached and no event came, the state is unknown (Snapshot.NONE): status / health
 * UNKNOWN, and BatteryLogic leaves level, scale and present out rather than report 0 % (apps react to "critically
 * low") or "no battery" (some take it for a TV / desktop).  [PARTIAL] once.
 */
package adapter.battery;

import adapter.core.AdapterLog;

import android.os.SystemClock;

import org.json.JSONObject;

import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public final class BatteryState {
    private static final String TAG = "OH_BatteryState";
    static final String OH_BATTERY_CHANGED = "usual.event.BATTERY_CHANGED";
    static final long CACHE_MS = BatteryStateMachine.CACHE_MS;

    private static final BatteryStateMachine sMachine = new BatteryStateMachine(SystemClock::elapsedRealtime);
    private static final Set<String> sPartials = ConcurrentHashMap.newKeySet();

    private BatteryState() {}

    /** BatteryService's state as JSON (battery_srv_wire.h), null when it could not be reached. */
    private static native String nativeGetBatteryInfo();

    /** The state, read from BatteryService unless an update is younger than CACHE_MS. */
    public static BatteryLogic.Snapshot current() {
        return get(false);
    }

    /** The state with the currents, which only a read younger than CACHE_MS gives. */
    public static BatteryLogic.Snapshot currentWithCurrents() {
        return get(true);
    }

    private static BatteryLogic.Snapshot get(boolean currents) {
        long ticket = sMachine.begin(currents);
        if (ticket != Long.MIN_VALUE) {
            String json = null;
            try {
                json = nativeGetBatteryInfo();
            } catch (Throwable t) {   // UnsatisfiedLinkError: a bridge without the BATTERY module
                partialOnce("noNative", "nativeGetBatteryInfo unavailable (" + t + "): battery state from OH's events only");
            }
            sMachine.finish(ticket, parse(json));
        }
        BatteryLogic.Snapshot s = sMachine.snapshot(currents);
        if (!s.known()) {
            partialOnce("unknown", "OH BatteryService unreachable and no " + OH_BATTERY_CHANGED + " yet: status /"
                    + " health UNKNOWN, level / scale / present left out, CAPACITY / STATUS unsupported");
        }
        return s;
    }

    /** A delivered battery event's params (CommonEventReceiverBridge): merged over the last state, the newest. */
    public static BatteryLogic.Snapshot onEvent(String ohParamsJson) {
        Map<String, Object> event = parse(ohParamsJson);
        if (event == null) return sMachine.snapshot(false);
        return sMachine.event(event);
    }

    /** EXTRA_SEQUENCE: one more for every change of the reported state (BatteryService's mSequence counts updates). */
    public static int sequence() {
        return sMachine.sequence();
    }

    private static Map<String, Object> parse(String json) {
        if (json == null || json.isEmpty()) return null;
        try {
            JSONObject o = new JSONObject(json);
            Map<String, Object> m = new LinkedHashMap<>();
            for (Iterator<String> it = o.keys(); it.hasNext(); ) {
                String k = it.next();
                m.put(k, o.opt(k));
            }
            return m;
        } catch (Exception e) {
            AdapterLog.w(TAG, "battery state unparsable: " + e);
            return null;
        }
    }

    /** One [PARTIAL] line per process per gap. */
    static void partialOnce(String key, String message) {
        if (sPartials.add(key)) AdapterLog.partial(TAG, "R-ADP-073 " + message);
    }
}
