#!/usr/bin/env python3
"""Host test of the battery (R-ADP-073): adapter.battery.BatteryLogic, the bridge's OH event params
(broadcast/jni/oh_event_params.h) and the wiring.

1. BatteryLogic with OH snapshots, first the one measured on a D600 (OH 7.0 reference board: soc 87, chargeState 1,
   healthState 1, pluggedType 2 = USB, voltage 4186000 µV, temperature 200, technology Li-poly, present):
   status / health / plugged / capacity-level mappings for every OH enum value and an unknown one (-> the AOSP
   UNKNOWN constants), the unknown state before OH's first event (status / health UNKNOWN; level, scale and present
   left out, not 0 / false; CAPACITY / STATUS unsupported), not present / unplugged, level clamping, µV -> mV, the
   BATTERY_CHANGED extras in BatteryService's order with their types, battery_low (unplugged, status known, <= 20), the icon rule, getProperty
   (capacity / status reported, charge counter / currents / energy unsupported -1, the BATTERY_STATS ids), the
   PermissionEnforcer / ContextImpl messages, onlyCaller, timeRemaining.
2. oh_event_params.h against a fake Want: only BATTERY_CHANGED, only present keys, ints / bool / escaped string.
3. Source audits: BatteryStatsAdapter overrides every IBatteryStats method of the AOSP 17 AIDL with its
   @EnforcePermission (one or anyOf, oneway dropped, two-way thrown) and the seven others as BatteryStatsService;
   the getProperty BATTERY_STATS ids match BatteryService; the extras list matches sendBatteryChangedIntentLocked;
   the routes; the JNI callback signature agrees on both sides; the delivery passes the helper's params; the process's
   BatteryState reads BatteryService on demand (at most once per CACHE_MS, failures throttled too, an event that
   arrived during the read wins) and merges each event over the last state (OH sends capacityLevel only on change);
   the currents come from a read; the adapters' reflective getInstance(); ACTION_BATTERY_CHANGED is always sticky,
   from BatteryState, registerReceiver's null receiver returns it and a new receiver gets it at once when the state
   is known; the BATTERY bridge module (JNI name, SA 3302, roster).
2b. battery_srv_wire.h (the BatterySrvProxy port) against a fake reply: codes, ErrCode first, uint32 / int32 / bool as
   int32 / String16 (UTF-16 -> UTF-8), a failed call or OH's -1 invalid leaves the key out.
--selftest-mutations: each mutation must make the test fail (a mutant that does not compile counts as a survivor).
Needs a JDK, a C++ compiler and the AOSP 17 source (AOSP_ROOT or the usual places).
Run: python3 tool/tests/host_battery_test.py [--selftest-mutations]
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
D = 'src/framework/app-bridge/battery/java/'
LOGIC = D + 'BatteryLogic.java'
STATS = D + 'BatteryStatsAdapter.java'
PROPS = D + 'BatteryPropertiesAdapter.java'
STATE = D + 'BatteryState.java'
MACHINE = D + 'BatteryStateMachine.java'
INTENTS = D + 'BatteryIntents.java'
HDR = 'src/framework/app-bridge/broadcast/jni/oh_event_params.h'
WIRE = 'src/framework/app-bridge/battery/jni/battery_srv_wire.h'
JNI = 'src/framework/app-bridge/battery/jni/oh_battery_client.cpp'
BUILD = 'build/inner/app-bridge/compile_oh_bridge.sh'
SUB = 'src/framework/app-bridge/broadcast/jni/common_event_subscriber_adapter.cpp'
CLI = 'src/framework/app-bridge/broadcast/jni/oh_common_event_client.cpp'
BRIDGE = 'src/framework/app-bridge/broadcast/java/CommonEventReceiverBridge.java'
AMA = 'src/framework/app-bridge/activity/java/ActivityManagerAdapter.java'
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
A_AIDL = 'frameworks/base/core/java/com/android/internal/app/IBatteryStats.aidl'
A_BS = 'frameworks/base/services/core/java/com/android/server/BatteryService.java'
A_BM = 'frameworks/base/core/java/android/os/BatteryManager.java'


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              '~/aosp'):
        if p and (Path(p) / A_AIDL).exists():
            return Path(p)
    return None


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_battery_test.py')   # a JDK that runs here, else SKIP (T121)


DRIVER = r'''
package adapter.battery;

import java.util.*;

public class BatteryTest {
    static int n = 0, fails = 0;
    static void check(boolean ok, String what) { n++; if (!ok) { fails++; System.out.println("FAIL  " + what); } }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    static Map<String, Object> map(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) m.put((String) kv[i], kv[i + 1]);
        return m;
    }
    static BatteryLogic.Snapshot snap(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) m.put((String) kv[i], kv[i + 1]);
        return new BatteryLogic.Snapshot(m);
    }

    public static void main(String[] a) {
        // the D600 measured (oh70-board): charging over USB
        BatteryLogic.Snapshot d600 = snap("soc", 87, "chargeState", 1, "healthState", 1, "pluggedType", 2,
            "voltage", 4186000, "temperature", 200, "technology", "Li-poly", "present", true, "capacityLevel", 3);
        Map<String, Object> e = BatteryLogic.batteryChangedExtras(d600, 5);
        eq(new ArrayList<>(e.keySet()), Arrays.asList("seq", "status", "health", "present", "level", "battery_low", "scale",
            "plugged", "voltage", "temperature", "technology", "invalid_charger", "max_charging_current", "max_charging_voltage",
            "charge_counter", "android.os.extra.CYCLE_COUNT", "android.os.extra.CHARGING_STATUS", "android.os.extra.CAPACITY_LEVEL"),
            "extras: BatteryService's keys and order (icon-small added by BatteryIntents)");
        eq(e.get("status"), 2, "D600: charging (OH chargeState 1 ENABLE)");
        eq(e.get("health"), 2, "D600: health GOOD");
        eq(e.get("plugged"), 2, "D600: plugged USB (OH 2)");
        eq(e.get("level"), 87, "D600: level 87");
        eq(e.get("scale"), 100, "scale 100");
        eq(e.get("voltage"), 4186, "D600: voltage in mV (4186000 µV)");
        eq(e.get("temperature"), 200, "D600: temperature 0.1 °C as is");
        eq(e.get("technology"), "Li-poly", "D600: technology");
        eq(e.get("present"), true, "D600: present");
        eq(e.get("battery_low"), false, "D600: not low (plugged, 87)");
        eq(e.get("seq"), 5, "seq: the sequence given");
        eq(e.get("android.os.extra.CHARGING_STATUS"), 1, "charging -> charging status NORMAL");
        eq(e.get("android.os.extra.CAPACITY_LEVEL"), 3, "OH LEVEL_NORMAL -> NORMAL");
        eq(e.get("charge_counter") + "|" + e.get("max_charging_current") + "|" + e.get("invalid_charger"), "0|0|0",
           "what OH does not report: the HealthInfo default 0");
        check(e.get("present") instanceof Boolean && e.get("battery_low") instanceof Boolean
              && e.get("level") instanceof Integer && e.get("technology") instanceof String, "extras: BatteryService's types");
        eq(BatteryLogic.icon(d600), BatteryLogic.Icon.CHARGE, "icon: charging");
        check(BatteryLogic.isCharging(d600), "isCharging: D600 charging");
        for (int cs : new int[] {0, 2, 3, 4, 99}) {
            check(!BatteryLogic.isCharging(snap("chargeState", cs, "pluggedType", 2)), "isCharging: OH chargeState " + cs + " is not charging");
        }
        check(!BatteryLogic.isCharging(BatteryLogic.Snapshot.NONE), "isCharging: unknown is not charging");

        // OH -1 capacity (INVALID_BATT_INT_VALUE): unknown, not 0 %
        Map<String, Object> inv = BatteryLogic.batteryChangedExtras(snap("soc", -1, "chargeState", 0, "pluggedType", 0, "present", true), 0);
        check(!inv.containsKey("level") && !inv.containsKey("scale"), "OH soc -1: level / scale left out");
        eq(inv.get("battery_low"), false, "OH soc -1: not low");
        eq(BatteryLogic.getProperty(4, snap("soc", -1)).result, -1, "OH soc -1: CAPACITY unsupported");

        // sameState: what BATTERY_CHANGED reports
        check(d600.sameState(snap("soc", 87, "chargeState", 1, "healthState", 1, "pluggedType", 2, "voltage", 4186000,
              "temperature", 200, "technology", "Li-poly", "present", true, "capacityLevel", 3)), "sameState: equal");
        for (String k : new String[] {"soc", "chargeState", "healthState", "pluggedType", "voltage", "temperature", "capacityLevel"}) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("soc", 87); m.put("chargeState", 1); m.put("healthState", 1); m.put("pluggedType", 2); m.put("voltage", 4186000);
            m.put("temperature", 200); m.put("technology", "Li-poly"); m.put("present", true); m.put("capacityLevel", 3);
            m.put(k, 0);
            check(!d600.sameState(new BatteryLogic.Snapshot(m)), "sameState: " + k + " differs");
        }
        check(!d600.sameState(snap("soc", 87, "chargeState", 1, "healthState", 1, "pluggedType", 2, "voltage", 4186000,
              "temperature", 200, "technology", "Li-ion", "present", true, "capacityLevel", 3)), "sameState: technology differs");
        check(!d600.sameState(snap("soc", 87, "chargeState", 1, "healthState", 1, "pluggedType", 2, "voltage", 4186000,
              "temperature", 200, "technology", "Li-poly", "present", false, "capacityLevel", 3)), "sameState: present differs");

        // enums, unknown values
        int[][] st = {{0, 3}, {1, 2}, {2, 4}, {3, 5}, {4, 1}, {99, 1}};
        for (int[] x : st) eq(BatteryLogic.status(snap("chargeState", x[0])), x[1], "status OH " + x[0]);
        int[][] he = {{0, 1}, {1, 2}, {2, 3}, {3, 5}, {4, 7}, {5, 4}, {6, 1}, {-1, 1}};
        for (int[] x : he) eq(BatteryLogic.health(snap("healthState", x[0])), x[1], "health OH " + x[0]);
        int[][] pl = {{0, 0}, {1, 1}, {2, 2}, {3, 4}, {4, 0}, {7, 0}};
        for (int[] x : pl) eq(BatteryLogic.plugged(snap("pluggedType", x[0])), x[1], "plugged OH " + x[0]);
        int[][] cl = {{0, 0}, {1, 5}, {2, 4}, {3, 3}, {4, 2}, {5, 2}, {6, 1}, {7, 1}, {8, 0}};
        for (int[] x : cl) eq(BatteryLogic.capacityLevel(snap("capacityLevel", x[0])), x[1], "capacity level OH " + x[0]);
        eq(BatteryLogic.capacityLevel(snap()), 0, "capacity level not reported: UNKNOWN");

        // no snapshot / not present / unplugged low
        Map<String, Object> none = BatteryLogic.batteryChangedExtras(BatteryLogic.Snapshot.NONE, 0);
        eq(none.get("status") + "|" + none.get("health") + "|" + none.get("plugged"), "1|1|0", "no snapshot: UNKNOWN status / health, unplugged");
        check(!none.containsKey("level") && !none.containsKey("scale"), "no snapshot: level / scale left out (getIntExtra -> -1), not 0 %");
        check(!none.containsKey("present"), "no snapshot: present left out, not \"no battery\"");
        eq(none.get("battery_low"), false, "no snapshot: not low");
        eq(none.get("android.os.extra.CAPACITY_LEVEL"), 0, "no snapshot: capacity level UNKNOWN");
        Map<String, Object> noPresent = BatteryLogic.batteryChangedExtras(snap("soc", 50, "chargeState", 0), 0);
        check(!noPresent.containsKey("present") && Objects.equals(noPresent.get("level"), 50) && Objects.equals(noPresent.get("scale"), 100),
              "presence unreported, level reported: present out, level / scale in");
        Map<String, Object> noLevel = BatteryLogic.batteryChangedExtras(snap("chargeState", 0, "pluggedType", 0, "present", true), 0);
        check(!noLevel.containsKey("level") && !noLevel.containsKey("scale") && Objects.equals(noLevel.get("present"), true),
              "level unreported, presence reported: level / scale out, present in");
        eq(BatteryLogic.batteryLow(snap("chargeState", 0, "pluggedType", 0)), false, "unplugged, discharging, level unknown: not low");
        eq(BatteryLogic.icon(BatteryLogic.Snapshot.NONE), BatteryLogic.Icon.UNKNOWN, "icon: unknown status");
        BatteryLogic.Snapshot gone = snap("present", false, "soc", 0, "chargeState", 0);
        eq(BatteryLogic.batteryChangedExtras(gone, 0).get("present"), false, "not present reported as such");
        BatteryLogic.Snapshot low = snap("soc", 20, "chargeState", 0, "pluggedType", 0);
        eq(BatteryLogic.batteryLow(low), true, "unplugged at 20%: low");
        eq(BatteryLogic.batteryLow(snap("soc", 21, "chargeState", 0, "pluggedType", 0)), false, "unplugged at 21%: not low");
        eq(BatteryLogic.batteryLow(snap("soc", 5, "chargeState", 1, "pluggedType", 1)), false, "plugged at 5%: not low");
        eq(BatteryLogic.batteryLow(snap("soc", 5, "pluggedType", 0)), false, "status unknown: not low");
        eq(BatteryLogic.level(snap("soc", 150)) + "|" + BatteryLogic.level(snap("soc", -3)), "100|0", "level clamped to 0..100");
        eq(BatteryLogic.icon(low), BatteryLogic.Icon.NORMAL, "icon: discharging");
        eq(BatteryLogic.icon(snap("chargeState", 3, "soc", 100, "pluggedType", 1)), BatteryLogic.Icon.CHARGE, "icon: full, plugged, 100");
        eq(BatteryLogic.icon(snap("chargeState", 3, "soc", 100, "pluggedType", 0)), BatteryLogic.Icon.NORMAL, "icon: full, unplugged");
        eq(BatteryLogic.icon(snap("chargeState", 2, "soc", 99, "pluggedType", 2)), BatteryLogic.Icon.NORMAL, "icon: not charging below 100");
        eq(BatteryLogic.batteryChangedExtras(snap("present", 1), 0).get("present"), true, "present given as a number");
        eq(BatteryLogic.batteryChangedExtras(low, 0).get("android.os.extra.CHARGING_STATUS"), 0, "not charging: charging status INVALID");

        // getProperty
        BatteryLogic.Property p = BatteryLogic.getProperty(4, d600);
        eq(p.result + "|" + p.value, "0|87", "CAPACITY: 87");
        p = BatteryLogic.getProperty(6, d600);
        eq(p.result + "|" + p.value, "0|2", "STATUS: charging");
        eq(BatteryLogic.getProperty(4, BatteryLogic.Snapshot.NONE).result, -1, "CAPACITY without OH state: unsupported");
        eq(BatteryLogic.getProperty(6, BatteryLogic.Snapshot.NONE).result, -1, "STATUS without OH state: unsupported");
        for (int id : new int[] {1, 2, 3, 5, 99}) {
            p = BatteryLogic.getProperty(id, d600);
            check(p.result == -1 && p.requiredPermission == null, "property " + id + ": unsupported, no permission");
        }
        for (int id = 7; id <= 15; id++) {
            eq(BatteryLogic.getProperty(id, d600).requiredPermission, "android.permission.BATTERY_STATS", "property " + id + ": BATTERY_STATS");
        }
        check(BatteryLogic.notFromOh(1) && BatteryLogic.notFromOh(5) && !BatteryLogic.notFromOh(2) && !BatteryLogic.notFromOh(3)
              && !BatteryLogic.notFromOh(4) && !BatteryLogic.notFromOh(6), "notFromOh: charge counter / energy only");
        check(BatteryLogic.needsCurrents(2) && BatteryLogic.needsCurrents(3) && !BatteryLogic.needsCurrents(4)
              && !BatteryLogic.needsCurrents(1), "needsCurrents: CURRENT_NOW / CURRENT_AVERAGE");
        BatteryLogic.Snapshot cur = snap("soc", 50, "nowCurrent", -1500, "currentAverage", 300);
        p = BatteryLogic.getProperty(2, cur);
        eq(p.result + "|" + p.value, "0|-1500", "CURRENT_NOW: OH's µA as is (sign kept)");
        p = BatteryLogic.getProperty(3, cur);
        eq(p.result + "|" + p.value, "0|300", "CURRENT_AVERAGE: OH's µA as is");
        check(cur.sameState(snap("soc", 50)), "sameState: the currents are not part of the reported state");
        check(cur.known() && !BatteryLogic.Snapshot.NONE.known() && !snap("soc", -1).known(), "known: a level reported");

        // messages, helpers
        eq(BatteryLogic.accessDenied("android.permission.UPDATE_DEVICE_STATS"), "Access denied, requires: android.permission.UPDATE_DEVICE_STATS", "PermissionEnforcer message");
        eq(BatteryLogic.accessDeniedAnyOf("a", "b"), "Access denied, requires: anyOf={a, b}", "anyOf message");
        eq(BatteryLogic.neitherUserNorProcess(10123, "android.permission.BATTERY_STATS"),
           "Neither user 10123 nor current process has android.permission.BATTERY_STATS.", "ContextImpl selfToo message");
        check(BatteryLogic.onlyCaller(new int[] {10123, 10123}, 10123) && !BatteryLogic.onlyCaller(new int[] {10123, 1000}, 10123)
              && BatteryLogic.onlyCaller(new int[0], 10123), "onlyCaller");
        eq(BatteryLogic.timeRemaining(), -1L, "time remaining: unknown");

        // ---------------- BatteryStateMachine (fake clock; reads as maps; interleavings by hand)
        final long MIN = Long.MIN_VALUE;
        final long[] clk = {0};
        BatteryStateMachine m = new BatteryStateMachine(() -> clk[0]);
        long t1 = m.begin(0, false);
        check(t1 != MIN, "M1 nothing known: read now");
        m.finish(t1, map("soc", 75, "chargeState", 1, "nowCurrent", -100));
        eq(BatteryLogic.level(m.snapshot(0, false)), 75, "M1 the read is the state");
        eq(m.sequence(), 1, "M1 sequence 1");
        eq(m.begin(999, false), MIN, "M2 an update younger than 1 s answers");
        check(m.begin(1000, false) != MIN, "M2 at 1 s: read again");
        m = new BatteryStateMachine(() -> clk[0]);
        m.finish(m.begin(0, false), null);
        eq(m.begin(999, false), MIN, "M3 a failed read throttles the next for 1 s");
        long t3 = m.begin(1000, false);
        check(t3 != MIN, "M3 then reads again");
        check(!m.snapshot(1000, false).known(), "M3 nothing known after a failed read");
        m.finish(t3, new LinkedHashMap<>());
        eq(m.begin(1500, false), MIN, "M3 an empty read counts as failed");
        m.finish(424242, map("soc", 9));
        check(!m.snapshot(1500, false).known(), "M3 a ticket that is not in flight changes nothing");
        m = new BatteryStateMachine(() -> clk[0]);
        long tt = m.begin(0, false);
        m.finish(tt, map("soc", 40));
        m.finish(tt, map("soc", 41));
        eq(BatteryLogic.level(m.snapshot(0, false)), 40, "M3 a ticket finishes once: a second finish is ignored");

        // M4 Copilot's case: an old event, then two cache-miss readers; the later-started one finishes first
        m = new BatteryStateMachine(() -> clk[0]);
        m.event(-300_000, map("soc", 80, "chargeState", 0));
        long ra = m.begin(0, false), rb = m.begin(10, false);
        check(ra != MIN && rb != MIN && rb > ra, "M4 both readers miss the cache, the later one has the newer ticket");
        m.finish(rb, map("soc", 75, "chargeState", 0));
        eq(BatteryLogic.level(m.snapshot(20, false)), 75, "M4 the newer read applies; a 5-minute-old event is not laid over it");
        m.finish(ra, map("soc", 81, "chargeState", 0));
        eq(BatteryLogic.level(m.snapshot(20, false)), 75, "M4 the older read finishing later is dropped");
        eq(m.sequence(), 2, "M4 sequence: the event, then 80 -> 75 (once)");
        eq(m.begin(1009, true), MIN, "M4 the read time stays the newer read's (no going backwards)");
        check(m.begin(1010, true) != MIN, "M4 1 s after the newer read: read again");

        // M5 events during a read are newer than it: all of them, in order
        m = new BatteryStateMachine(() -> clk[0]);
        ra = m.begin(0, false);
        m.event(5, map("soc", 74));
        m.event(7, map("capacityLevel", 4));
        m.finish(ra, map("soc", 76, "capacityLevel", 3, "chargeState", 1));
        eq(BatteryLogic.level(m.snapshot(8, false)), 74, "M5 an event during the read wins over it");
        eq(BatteryLogic.capacityLevel(m.snapshot(8, false)), 2, "M5 and so does the second event (capacityLevel 4 -> LOW)");
        eq(BatteryLogic.status(m.snapshot(8, false)), 2, "M5 what no event carried comes from the read");
        // M6 an event before the read started is older than it
        m = new BatteryStateMachine(() -> clk[0]);
        m.event(100, map("soc", 50));
        ra = m.begin(1200, false);
        m.finish(ra, map("soc", 60));
        eq(BatteryLogic.level(m.snapshot(1200, false)), 60, "M6 an event before the read is not laid over it");
        // M7 a read is merged over the known state
        m = new BatteryStateMachine(() -> clk[0]);
        m.finish(m.begin(0, false), map("soc", 40, "chargeState", 1, "pluggedType", 2));
        m.finish(m.begin(1000, false), map("soc", 41));
        eq(BatteryLogic.status(m.snapshot(1000, false)) + "|" + BatteryLogic.plugged(m.snapshot(1000, false)), "2|2",
           "M7 a getter that did not answer keeps its last value");
        // M8 the currents: only from a read younger than 1 s
        m = new BatteryStateMachine(() -> clk[0]);
        m.finish(m.begin(0, true), map("soc", 40, "nowCurrent", -100, "currentAverage", 50));
        eq(BatteryLogic.getProperty(2, m.snapshot(999, true)).value, -100L, "M8 a fresh read's current");
        ra = m.begin(1500, true);
        check(ra != MIN, "M8 currents older than 1 s: read");
        m.finish(ra, null);
        eq(BatteryLogic.getProperty(2, m.snapshot(1500, true)).result, -1, "M8 the read failed: CURRENT_NOW unsupported, not stale");
        eq(BatteryLogic.getProperty(3, m.snapshot(1500, true)).result, -1, "M8 the same for CURRENT_AVERAGE");
        eq(BatteryLogic.level(m.snapshot(1500, true)), 40, "M8 the rest of the state stays");
        m.event(1600, map("soc", 39));
        eq(m.begin(1700, false), MIN, "M8 an event is an update: the state is fresh");
        rb = m.begin(2500, true);
        check(rb != MIN, "M8 but the currents still need a read");
        m.finish(rb, map("soc", 39));
        eq(BatteryLogic.getProperty(2, m.snapshot(2500, true)).result, -1, "M8 a read without the currents drops the old ones");
        // M8b an event freshens the state by itself (no failed read in the way)
        m = new BatteryStateMachine(() -> clk[0]);
        m.finish(m.begin(0, false), map("soc", 40));
        m.event(1600, map("soc", 39));
        eq(m.begin(1700, false), MIN, "M8b an event 100 ms ago answers without a read");
        check(m.begin(2600, false) != MIN, "M8b 1 s after the event: read");
        // M9 an event without capacityLevel keeps the last one
        m = new BatteryStateMachine(() -> clk[0]);
        m.event(0, map("soc", 50, "capacityLevel", 3));
        m.event(10, map("soc", 49));
        eq(BatteryLogic.capacityLevel(m.snapshot(10, false)), 3, "M9 capacityLevel kept across events");
        // M10 the sequence moves only on a change
        m = new BatteryStateMachine(() -> clk[0]);
        m.finish(m.begin(0, false), map("soc", 50));
        m.finish(m.begin(1000, false), map("soc", 50, "nowCurrent", 7));
        m.event(1001, map("soc", 50));
        eq(m.sequence(), 1, "M10 the same state again: no new sequence (the currents are not part of it)");
        m.event(1002, map("soc", 51));
        eq(m.sequence(), 2, "M10 a change: one more");
        // M11 the event log stays bounded
        m = new BatteryStateMachine(() -> clk[0]);
        for (int i = 0; i < 100; i++) m.event(i, map("soc", i % 100));
        check(m.eventLogSize() <= BatteryStateMachine.EVENT_LOG_MAX, "M11 at most 64 events kept");
        m.event(200_000, map("soc", 5));
        eq(m.eventLogSize(), 1, "M11 events older than 60 s dropped");
        // M13 the same millisecond: tickets, not the clock, decide (#120 review nit)
        m = new BatteryStateMachine(() -> clk[0]);
        m.event(100, map("soc", 50));
        ra = m.begin(1200, false);
        m.event(1200, map("soc", 61));
        m.finish(ra, map("soc", 60));
        eq(BatteryLogic.level(m.snapshot(1200, false)), 61, "M13 an event in the read's millisecond but after begin() wins");
        m = new BatteryStateMachine(() -> clk[0]);
        m.event(1200, map("soc", 59));
        ra = m.begin(1200 + 1000, false);   // a read 1 s later; the next case reuses its millisecond
        m.finish(ra, map("soc", 60));
        eq(BatteryLogic.level(m.snapshot(2200, false)), 60, "M13 an event before begin() is older, whatever the clock says");
        m = new BatteryStateMachine(() -> clk[0]);
        ra = m.begin(3000, false);
        rb = m.begin(3000, false);   // two readers in one millisecond
        m.finish(rb, map("soc", 70));
        m.finish(ra, map("soc", 71));
        eq(BatteryLogic.level(m.snapshot(3000, false)), 70, "M13 two reads in one millisecond: the older ticket is dropped");
        // M14 the clock is read inside the machine (begin / event / snapshot without a time)
        clk[0] = 5000;
        m = new BatteryStateMachine(() -> clk[0]);
        long tc = m.begin(false);
        check(tc != MIN, "M14 begin() at the clock's now");
        m.finish(tc, map("soc", 33));
        clk[0] = 5500;
        eq(m.begin(false), MIN, "M14 500 ms later on the clock: cached");
        m.event(map("soc", 32));
        clk[0] = 6400;
        eq(m.begin(false), MIN, "M14 the event took the clock's time (5500): still fresh at 6400");
        clk[0] = 6500;
        check(m.begin(false) != MIN, "M14 1 s after the event: read");
        eq(BatteryLogic.level(m.snapshot(false)), 32, "M14 snapshot() at the clock's now");
        // M15 capacity -1 means "level unknown" on both paths (the wire passes it on, the event carries it)
        m = new BatteryStateMachine(() -> clk[0]);
        m.finish(m.begin(0, false), map("soc", 80));
        m.finish(m.begin(1000, false), map("soc", -1));
        check(!m.snapshot(1000, false).known(), "M15 a read with capacity -1: level unknown");
        m = new BatteryStateMachine(() -> clk[0]);
        m.event(0, map("soc", 80));
        m.event(10, map("soc", -1));
        check(!m.snapshot(10, false).known(), "M15 an event with capacity -1: level unknown (same answer)");
        // M12 the sticky gate (ActivityManagerAdapter delivers to a new receiver only when EXTRA_LEVEL is present)
        check(BatteryLogic.batteryChangedExtras(d600, 1).containsKey("level"), "M12 known state: the sticky carries level -> delivered");
        check(!BatteryLogic.batteryChangedExtras(BatteryLogic.Snapshot.NONE, 1).containsKey("level"), "M12 unknown: no level -> not delivered");
        check(!BatteryLogic.batteryChangedExtras(snap("chargeState", 1, "present", true), 1).containsKey("level"),
              "M12 status known but level not: not delivered");
        System.out.println("passed=" + (n - fails) + " failed=" + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''

CXX_DRIVER = r'''
#include "oh_event_params.h"
#include "battery_srv_wire.h"
#include <cstdio>
#include <deque>
#include <map>
#include <string>
// A reply: the values the service wrote, read back in order.
struct FakeReply {
    std::deque<int64_t> nums; std::u16string str;
    int32_t ReadInt32() { int64_t v = nums.empty() ? 0 : nums.front(); if (!nums.empty()) nums.pop_front(); return (int32_t)v; }
    uint32_t ReadUint32() { int64_t v = nums.empty() ? 0 : nums.front(); if (!nums.empty()) nums.pop_front(); return (uint32_t)v; }
    std::u16string ReadString16() { if (!nums.empty()) nums.pop_front(); return str; }
};
struct FakeService {
    std::map<uint32_t, int64_t> values; std::map<uint32_t, int32_t> errs; std::map<uint32_t, int32_t> sendErrs;
    std::u16string tech = u"Li-poly"; std::deque<uint32_t> asked;
    int32_t operator()(uint32_t code, FakeReply& r) {
        asked.push_back(code);
        if (sendErrs.count(code)) return sendErrs[code];
        int32_t e = errs.count(code) ? errs[code] : 0;
        r.nums.push_back(e);
        if (e == 0) { r.nums.push_back(values.count(code) ? values[code] : 0); if (code == 7) r.str = tech; }
        return 0;
    }
};
struct FakeWant {
    std::map<std::string, int> ints; std::map<std::string, bool> bools; std::map<std::string, std::string> strs;
    bool HasParameter(const std::string& k) const { return ints.count(k) || bools.count(k) || strs.count(k); }
    int GetIntParam(const std::string& k, int d) const { auto i = ints.find(k); return i == ints.end() ? d : i->second; }
    bool GetBoolParam(const std::string& k, bool d) const { auto i = bools.find(k); return i == bools.end() ? d : i->second; }
    std::string GetStringParam(const std::string& k) const { auto i = strs.find(k); return i == strs.end() ? "" : i->second; }
};
static int n = 0, fails = 0;
static void eq(const std::string& got, const std::string& want, const char* what) {
    ++n; if (got != want) { ++fails; std::printf("FAIL  %s  got=%s want=%s\n", what, got.c_str(), want.c_str()); }
}
int main() {
    FakeWant w;
    w.ints = {{"soc", 87}, {"chargeState", 1}, {"healthState", 1}, {"pluggedType", 2}, {"voltage", 4186000}, {"temperature", 200}, {"capacityLevel", 3}};
    w.bools = {{"present", true}}; w.strs = {{"technology", "Li-poly"}};
    eq(oh_adapter::OhEventParamsJson("usual.event.BATTERY_CHANGED", w),
       "{\"soc\":87,\"chargeState\":1,\"healthState\":1,\"pluggedType\":2,\"voltage\":4186000,\"temperature\":200,\"capacityLevel\":3,\"present\":true,\"technology\":\"Li-poly\"}",
       "D600 params, in key order");
    eq(oh_adapter::OhEventParamsJson("usual.event.SCREEN_ON", w), "", "another event: nothing");
    FakeWant part; part.ints = {{"soc", 5}};
    eq(oh_adapter::OhEventParamsJson("usual.event.BATTERY_CHANGED", part), "{\"soc\":5}", "only present keys");
    FakeWant empty;
    eq(oh_adapter::OhEventParamsJson("usual.event.BATTERY_CHANGED", empty), "{}", "no params: empty object");
    FakeWant q; q.strs = {{"technology", "a\"b\\c\n\x01"}}; q.bools = {{"present", false}};
    eq(oh_adapter::OhEventParamsJson("usual.event.BATTERY_CHANGED", q), "{\"present\":false,\"technology\":\"a\\\"b\\\\c\\n\\u0001\"}", "string escaped, false bool");
    eq(oh_adapter::JsonString("x"), "\"x\"", "JsonString");

    // battery_srv_wire.h: the D600 as BatteryService answers it
    FakeService d;
    d.values = {{0, 87}, {1, 1}, {2, 1}, {3, 2}, {4, 4186000}, {5, 1}, {6, 200}, {8, 3}, {11, -1}, {12, 0}};
    int failures = -1;
    eq(oh_adapter::BatteryInfoJson<FakeReply>(std::ref(d), &failures),
       "{\"soc\":87,\"chargeState\":1,\"healthState\":1,\"pluggedType\":2,\"voltage\":4186000,\"temperature\":200,\"capacityLevel\":3,\"nowCurrent\":0,\"present\":true,\"technology\":\"Li-poly\"}",
       "wire: D600 (currentAverage -1 = invalid: left out; nowCurrent 0 kept)");
    eq(std::to_string(failures), "0", "wire: no failures");
    std::string codes; for (uint32_t c : d.asked) codes += std::to_string(c) + ",";
    eq(codes, "0,1,2,3,4,6,8,12,11,5,7,", "wire: the IBatterySrvIpcCode of each getter, no system-only code");
    FakeService f;
    f.values = {{0, -1}, {1, 3}, {4, -1}, {5, 0}, {6, -1}, {12, -1500}};
    f.errs = {{2, 5}, {8, -1}}; f.sendErrs = {{3, 29189}, {7, 1}}; f.tech = u"x";
    eq(oh_adapter::BatteryInfoJson<FakeReply>(std::ref(f), &failures),
       "{\"soc\":-1,\"chargeState\":3,\"temperature\":-1,\"nowCurrent\":-1500,\"currentAverage\":0,\"present\":false}",
       "wire: ErrCode != 0 / send failure / -1 voltage: left out; capacity -1 passed on (unknown level, as the event); temperature -1 kept; negative current kept");
    eq(std::to_string(failures), "4", "wire: four calls failed");
    FakeService u; u.tech = u"Li-\u00f6n\U0001F50B"; u.values = {{1, 0xFFFFFFFFu}};
    eq(oh_adapter::BatteryInfoJson<FakeReply>(std::ref(u), nullptr).find("\"technology\":\"Li-\xc3\xb6n\xf0\x9f\x94\x8b\"") != std::string::npos ? "y" : "n",
       "y", "wire: String16 -> UTF-8 (BMP + surrogate pair)");
    eq(oh_adapter::BatteryInfoJson<FakeReply>(std::ref(u), nullptr).find("\"chargeState\":4294967295") != std::string::npos ? "y" : "n",
       "y", "wire: uint32 read unsigned");
    FakeService two; two.values = {{5, 2}};
    eq(oh_adapter::BatteryInfoJson<FakeReply>(std::ref(two), nullptr).find("\"present\":false") != std::string::npos ? "y" : "n",
       "y", "wire: present is the int32 1 only (the proxy's == 1)");
    eq(oh_adapter::Utf16ToUtf8(std::u16string(1, (char16_t)0xD800)), "\xef\xbf\xbd", "wire: lone surrogate -> U+FFFD");
    FakeService none; none.sendErrs = {{0,1},{1,1},{2,1},{3,1},{4,1},{5,1},{6,1},{7,1},{8,1},{11,1},{12,1}};
    eq(oh_adapter::BatteryInfoJson<FakeReply>(std::ref(none), &failures), "{}", "wire: nothing answered: {}");
    std::printf("passed=%d failed=%d\n", n - fails, fails);
    return fails ? 1 : 0;
}
'''


def aidl_methods(aosp):
    t = (aosp / A_AIDL).read_text()
    body = t[t.index('interface IBatteryStats'):]
    body = re.sub(r'/\*.*?\*/', '', body, flags=re.S)
    body = re.sub(r'//[^\n]*', '', body)
    body = body[body.index('{') + 1:body.rindex('}')]
    out = []
    for s in body.split(';'):
        s = ' '.join(s.split())
        if not s or s.startswith('const '):
            continue
        pm = re.search(r'@EnforcePermission\((.*?)\)', s)
        s2 = re.sub(r'@\w+(\((?:[^()]|\([^()]*\))*\))?\s*', '', s).strip()
        m = re.match(r'^(oneway\s+)?([\w<>\[\]., ]+?)\s+(\w+)\s*\((.*)\)$', s2)
        out.append((m.group(3), bool(m.group(1)), pm.group(1) if pm else None))
    return out


def perm_list(p):
    m = re.match(r'anyOf\s*=\s*\{(.*)\}', p.strip())
    items = [x.strip().strip('"') for x in (m.group(1).split(',') if m else [p])]
    return bool(m), [x if '.' in x else 'android.permission.' + x for x in items]


def audit(root, aosp):
    out = []
    stats = (root / STATS).read_text()
    meths = aidl_methods(aosp)
    special = {'noteWakeupSensorEvent', 'isCharging', 'computeBatteryTimeRemaining', 'computeChargeTimeRemaining',
               'takeUidSnapshot', 'takeUidSnapshots', 'takeUidSnapshotsAsync'}
    if len(re.findall(r'@Override\s*\n\s*public ', stats)) != len(meths):
        out.append('FAIL audit: BatteryStatsAdapter overrides %d methods, the AIDL has %d'
                   % (len(re.findall(r'@Override\s*\n\s*public ', stats)), len(meths)))
    for name, oneway, perm in meths:
        m = re.search(r'public [\w<>\[\]., ]+ %s\(([^)]*)\) throws RemoteException \{(.*?)\n    \}' % name, stats, re.S)
        if not m:
            out.append('FAIL audit: %s not overridden' % name)
            continue
        body = m.group(2)
        if name in special:
            if perm:
                out.append('FAIL audit: %s is special but annotated in the AIDL' % name)
            continue
        anyof, items = perm_list(perm)
        want = '%s("%s", %s, %s);' % ('enforceAnyOf' if anyof else 'enforce', name, 'true' if oneway else 'false',
                                     ', '.join('"%s"' % x for x in items))
        if want not in body:
            out.append('FAIL audit: %s does not %s' % (name, want))
    for name in special:
        if name not in [m[0] for m in meths]:
            out.append('FAIL audit: special %s not in the AIDL' % name)
    bs = (aosp / A_BS).read_text()
    for pid in ('STATE_OF_HEALTH', 'MANUFACTURING_DATE', 'FIRST_USAGE_DATE', 'SERIAL_NUMBER', 'PART_STATUS', 'CHARGING_POLICY',
                'MANUFACTURER', 'MODEL_NAME', 'VOLTAGE_MIN_DESIGN'):
        if 'BatteryManager.BATTERY_PROPERTY_%s:' % pid not in bs:
            out.append('FAIL audit: AOSP getProperty no longer gates %s' % pid)
    ex = re.findall(r'intent\.putExtra\(\s*BatteryManager\.(EXTRA_\w+)', bs)
    bm = (aosp / A_BM).read_text()
    keys = [re.search(r'public static final String %s = "([^"]+)";' % k, bm).group(1) for k in ex]
    logic_keys = re.findall(r'e\.put\("([^"]+)"', (root / LOGIC).read_text()) + ['icon-small']
    if sorted(set(keys)) != sorted(set(logic_keys)):
        out.append('FAIL audit: extras differ from sendBatteryChangedIntentLocked: AOSP-only %s, ours-only %s'
                   % (sorted(set(keys) - set(logic_keys)), sorted(set(logic_keys) - set(keys))))
    checks = [
        ('routes', SM, r'case "batterystats":\s*return getAdapterBinder\("adapter\.battery\.BatteryStatsAdapter"\);\s*case "batteryproperties":\s*return getAdapterBinder\("adapter\.battery\.BatteryPropertiesAdapter"\);'),
        ('JNI signature (C++)', SUB, r'"onCommonEventReceived",\s*"\(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;ILjava/lang/String;Ljava/lang/String;ZZ\)V"'),
        ('JNI signature (Java)', BRIDGE, r'public static void onCommonEventReceived\(\s*int subscriptionId,\s*String ohAction,\s*String extrasJson,\s*String uri,\s*int code,\s*String data,\s*String ohParamsJson,\s*boolean ordered,\s*boolean sticky\)'),
        ('delivery passes the OH params', SUB, r'std::string ohParams = OhEventParamsJson\(action, want\);.*code, jData, jOhParams,'),
        ('sticky JSON strings escaped', CLI, r'"\{\\"action\\":" \+ JsonString\(action\);.*",\\"extrasJson\\":" \+ JsonString\(extrasJson\);'),
        ('every delivery updates the state', BRIDGE, r'adapter\.battery\.BatteryLogic\.Snapshot battery = ohParamsJson == null \? null\s*: adapter\.battery\.BatteryState\.onEvent\(ohParamsJson\);\s*IIntentReceiver receiver = sReceiverMap\.get\(subscriptionId\);'),
        ('live battery extras', BRIDGE, r'if \(battery != null && Intent\.ACTION_BATTERY_CHANGED\.equals\(intent\.getAction\(\)\)\) \{\s*adapter\.battery\.BatteryIntents\.fill\(intent, battery\);'),
        ('battery always sticky, from BatteryState', AMA, r'String action = filter\.getAction\(i\);\s*if \(Intent\.ACTION_BATTERY_CHANGED\.equals\(action\)\) \{\s*return adapter\.battery\.BatteryIntents\.fill\(new Intent\(action\), adapter\.battery\.BatteryState\.current\(\)\);'),
        ('a new receiver gets the known battery sticky at once', AMA, r'Intent sticky = stickyIntentFor\(filter\);\s*if \(sticky != null && Intent\.ACTION_BATTERY_CHANGED\.equals\(sticky\.getAction\(\)\)\s*&& sticky\.hasExtra\(android\.os\.BatteryManager\.EXTRA_LEVEL\)\) \{.*?receiver\.performReceive\(new Intent\(sticky\), 0, null, null, false, true, 0 /\* sendingUser \*/\);.*?return sticky;'),
        ('no own subscription left', AMA, r'^(?![\s\S]*subscribeOwnCommonEvent)'),
        ('JNI: the native the Java side declares', JNI, r'Java_adapter_battery_BatteryState_nativeGetBatteryInfo\(JNIEnv\* env, jclass\)'),
        ('JNI: SA 3302 by CheckSystemAbility', JNI, r'samgr->CheckSystemAbility\(OHOS::POWER_MANAGER_BATT_SERVICE_ID\)'),
        ('JNI: the wire port with the interface token, synchronous', JNI, r'data\.WriteInterfaceToken\(std::u16string\(oh_adapter::kBatterySrvDescriptor\)\).*?MessageOption::TF_SYNC|MessageOption::TF_SYNC.*?data\.WriteInterfaceToken\(std::u16string\(oh_adapter::kBatterySrvDescriptor\)\)'),
        ('JNI: a failed send drops the cached remote', JNI, r'if \(sendFailed\) DropRemote\(\);'),
        ('wire: the generated descriptor', WIRE, r'kBatterySrvDescriptor = u"OHOS\.PowerMgr\.IBatterySrv";'),
        ('build: BATTERY in the stage roster', BUILD, r'STAGE_MODULES=\([^)]*\bBATTERY\b[^)]*\)'),
        ('build: BATTERY compiles the TU with its includes', BUILD, r'BATTERY\)\s*(#[^\n]*\n\s*)*SRCS\+=\("\$ADAPTER_ROOT/src/framework/app-bridge/battery/jni/oh_battery_client\.cpp"\)\s*STAGE_INC\+=\(\s*-I"\$ADAPTER_ROOT/src/framework/app-bridge/battery/jni"\s*-I"\$ADAPTER_ROOT/src/framework/app-bridge/broadcast/jni"'),
        ('properties: currents from a read', PROPS, r'BatteryLogic\.needsCurrents\(id\) \? BatteryState\.currentWithCurrents\(\) : BatteryState\.current\(\)'),
        ('properties: BATTERY_STATS refusal message', PROPS, r'throw new SecurityException\("uid " \+ Binder\.getCallingUid\(\) \+ " does not have " \+ p\.requiredPermission \+ "\."\);'),
        ('properties: value only on success', PROPS, r'if \(p\.result == 0\) prop\.setLong\(p\.value\);\s*return p\.result;'),
        ('stats: oneway denial dropped, two-way thrown', STATS, r'if \(oneway\) \{.*?return false;\s*\}\s*throw new SecurityException\(message\);'),
        ('stats: noteWakeupSensorEvent system uid only', STATS, r'if \(callingUid != Process\.SYSTEM_UID\) \{\s*throw new SecurityException\("Calling uid " \+ callingUid \+ " is not system uid"\);'),
        ('stats: takeUidSnapshot self without permission', STATS, r'if \(requestUid != Binder\.getCallingUid\(\)\) enforceBatteryStatsCallingOrSelf\(\);'),
        ('stats: async refusal through the receiver', STATS, r'resultReceiver\.send\(IBatteryStats\.RESULT_SECURITY_EXCEPTION,\s*Bundle\.forPair\(IBatteryStats\.KEY_EXCEPTION_MESSAGE, ex\.getMessage\(\)\)\);\s*return;'),
        ('state: cache 1 s', MACHINE, r'static final long CACHE_MS = 1000;'),
        ('state: the read around the machine, a missing module tolerated', STATE, r'long ticket = sMachine\.begin\(currents\);\s*if \(ticket != Long\.MIN_VALUE\) \{\s*String json = null;\s*try \{\s*json = nativeGetBatteryInfo\(\);\s*\} catch \(Throwable t\) \{.*?partialOnce\("noNative".*?sMachine\.finish\(ticket, parse\(json\)\);'),
        ('state: events go through the machine', STATE, r'return sMachine\.event\(event\);'),
        ('state: the currents gate of the machine', STATE, r'sMachine\.snapshot\(currents\);'),
        ('state: the machine reads the boot clock itself', STATE, r'new BatteryStateMachine\(SystemClock::elapsedRealtime\);'),
        ('stats: the reflective getInstance()', STATS, r'public static BatteryStatsAdapter getInstance\(\) \{'),
        ('properties: the reflective getInstance()', PROPS, r'public static BatteryPropertiesAdapter getInstance\(\) \{'),
        ('icon resources as BatteryService', INTENTS, r'case CHARGE: return com\.android\.internal\.R\.drawable\.stat_sys_battery_charge;\s*case NORMAL: return com\.android\.internal\.R\.drawable\.stat_sys_battery;\s*default: return com\.android\.internal\.R\.drawable\.stat_sys_battery_unknown;'),
    ]
    for what, f, pat in checks:
        if not re.search(pat, (root / f).read_text(), re.S):
            out.append('FAIL audit: %s' % what)
    registration = re.search(
        r"^    public Intent registerReceiverWithFeature\([^{}]*\{(.*?)^    }",
        (root / AMA).read_text(), re.M | re.S,
    )
    body = registration[1] if registration else ""
    null_receiver = re.search(r"^        if \(receiver == null\) \{(.*?)^        }", body, re.M | re.S)
    registration_effects = (
        "D2DynamicBroadcasts.prepare(", "D2DynamicBroadcasts.add(",
        "mNextSubscriptionId.getAndIncrement(", "nativeSubscribeCommonEvent(",
        "mReceiverToSubscription.put(", "mSubscriptionFilters.put(", "CommonEventReceiverBridge.addReceiver(",
    )
    if (null_receiver is None
            or re.sub(r"(?m)^\s*//[^\n]*", "", null_receiver[1]).strip() != "return stickyIntentFor(filter);"
            or any(effect in re.sub(r"/\*.*?\*/|//[^\r\n]*|\s+", "", body[:null_receiver.start()], flags=re.S)
                   for effect in registration_effects)):
        out.append("FAIL audit: null receiver must return the sticky intent before registration side effects")
    return out, len(meths) + 1 + 9 + 1 + len(checks) + 1


def behaviour(root, td):
    fails, passed = [], 0
    pk = td / 'adapter/battery'
    pk.mkdir(parents=True)
    shutil.copy(root / LOGIC, pk / 'BatteryLogic.java')
    shutil.copy(root / MACHINE, pk / 'BatteryStateMachine.java')
    (pk / 'BatteryTest.java').write_text(DRIVER)
    jb = jdk_bin()
    r = subprocess.run([str(jb / 'javac'), '-nowarn', '-d', str(td / 'cls'), str(pk / 'BatteryLogic.java'), str(pk / 'BatteryStateMachine.java'), str(pk / 'BatteryTest.java')],
                       capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile:\n' + r.stderr[-2000:]], 0
    r = subprocess.run([str(jb / 'java'), '-cp', str(td / 'cls'), 'adapter.battery.BatteryTest'], capture_output=True, text=True, timeout=60)
    fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    if r.returncode and not m:
        fails.append('FAIL java driver rc=%d %s %s' % (r.returncode, r.stdout[-400:], r.stderr[-600:]))
    passed += int(m.group(1)) if m else 0
    cxx = shutil.which('clang++') or shutil.which('g++')
    if not cxx:
        return fails + ['FAIL no C++ compiler'], passed
    (td / 'p.cpp').write_text(CXX_DRIVER)
    r = subprocess.run([cxx, '-std=c++17', '-Wall', '-Werror', '-I', str((root / HDR).parent), '-I', str((root / WIRE).parent),
                        '-include', 'functional', str(td / 'p.cpp'), '-o', str(td / 'p')],
                       capture_output=True, text=True)
    if r.returncode:
        return fails + ['FAIL compile (C++):\n' + r.stderr[-1500:]], passed
    r = subprocess.run([str(td / 'p')], capture_output=True, text=True, timeout=30)
    fails += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    passed += int(m.group(1)) if m else 0
    return fails, passed


def run(root):
    aosp = aosp_root()
    if aosp is None:
        return ['FAIL no AOSP 17 source (set AOSP_ROOT)'], 0
    fails, n = audit(root, aosp)
    passed = n - len(fails)
    with tempfile.TemporaryDirectory() as td:
        f, p = behaviour(root, Path(td))
    return fails + f, passed + p


MUTATIONS = [
    ('none counts as charging', LOGIC, '            case OH_CHARGE_NONE: return BATTERY_STATUS_DISCHARGING;', '            case OH_CHARGE_NONE: return BATTERY_STATUS_CHARGING;'),
    ('full as charging', LOGIC, '            case OH_CHARGE_FULL: return BATTERY_STATUS_FULL;', '            case OH_CHARGE_FULL: return BATTERY_STATUS_CHARGING;'),
    ('unknown charge state guessed', LOGIC, '            default: return BATTERY_STATUS_UNKNOWN;\n        }\n    }\n\n    public static int health', '            default: return BATTERY_STATUS_DISCHARGING;\n        }\n    }\n\n    public static int health'),
    ('overvoltage as overheat', LOGIC, '            case OH_HEALTH_OVERVOLTAGE: return BATTERY_HEALTH_OVER_VOLTAGE;', '            case OH_HEALTH_OVERVOLTAGE: return BATTERY_HEALTH_OVERHEAT;'),
    ('cold / dead swapped', LOGIC, '            case OH_HEALTH_COLD: return BATTERY_HEALTH_COLD;', '            case OH_HEALTH_COLD: return BATTERY_HEALTH_DEAD;'),
    ('wireless as 3', LOGIC, '            case OH_PLUGGED_WIRELESS: return BATTERY_PLUGGED_WIRELESS;', '            case OH_PLUGGED_WIRELESS: return 3;'),
    ('unknown plug as AC', LOGIC, '            default: return 0;\n        }\n    }\n\n    /** OH BatteryCapacityLevel', '            default: return BATTERY_PLUGGED_AC;\n        }\n    }\n\n    /** OH BatteryCapacityLevel'),
    ('capacity level absent as unsupported', LOGIC, '        if (s.capacityLevel == null) return BATTERY_CAPACITY_LEVEL_UNKNOWN;', '        if (s.capacityLevel == null) return -1;'),
    ('unknown level reported as 0 %', LOGIC, '        if (s.soc != null) e.put("level", level(s));', '        e.put("level", level(s));'),
    ('scale without a level', LOGIC, '        if (s.soc != null) e.put("scale", BATTERY_SCALE);', '        e.put("scale", BATTERY_SCALE);'),
    ('unknown presence reported as no battery', LOGIC, '        if (s.present != null) e.put("present", s.present);', '        e.put("present", s.present != null && s.present);'),
    ('unknown level counts as low', LOGIC, '        return s.soc != null && plugged(s) == 0', '        return plugged(s) == 0'),
    ('warning level as normal', LOGIC, '            case 4: case 5: return BATTERY_CAPACITY_LEVEL_LOW; // LEVEL_LOW, LEVEL_WARNING', '            case 4: return BATTERY_CAPACITY_LEVEL_LOW;\n            case 5: return BATTERY_CAPACITY_LEVEL_NORMAL;'),
    ('level not clamped', LOGIC, '        return s.soc == null ? 0 : Math.max(0, Math.min(BATTERY_SCALE, s.soc));', '        return s.soc == null ? 0 : s.soc;'),
    ('voltage left in µV', LOGIC, '        e.put("voltage", s.voltageUv == null ? 0 : s.voltageUv / 1000);   // µV -> mV', '        e.put("voltage", s.voltageUv == null ? 0 : s.voltageUv);'),
    ('low ignores the plug', LOGIC, '        return s.soc != null && plugged(s) == 0 && status(s)', '        return s.soc != null && status(s)'),
    ('low at < 20', LOGIC, '&& level(s) <= LOW_BATTERY_WARNING_LEVEL;', '&& level(s) < LOW_BATTERY_WARNING_LEVEL;'),
    ('icon: full plugged as normal', LOGIC, '            return plugged(s) != 0 && level(s) >= 100 ? Icon.CHARGE : Icon.NORMAL;', '            return Icon.NORMAL;'),
    ('capacity without OH state reported 0', LOGIC, '                return s.soc == null ? new Property(-1, 0, null) : new Property(0, level(s), null);', '                return new Property(0, level(s), null);'),
    ('charge counter reported as supported', LOGIC, '            default:   // CHARGE_COUNTER, ENERGY_COUNTER, anything else\n                return new Property(-1, 0, null);', '            default:   // CHARGE_COUNTER, ENERGY_COUNTER, anything else\n                return new Property(0, 0, null);'),
    ('diagnostic id ungated', LOGIC, '            case BATTERY_PROPERTY_MODEL_NAME:\n', ''),
    ('anyOf message wrong', LOGIC, '"Access denied, requires: anyOf={" + String.join(", ", permissions) + "}"', '"Access denied, requires: " + String.join(", ", permissions)'),
    ('onlyCaller always', LOGIC, '            if (u != callingUid) return false;', '            if (u != callingUid) continue;'),
    ('header: other events too', HDR, '    if (action != kOhBatteryChangedEvent) return "";', ''),
    ('header: absent keys emitted', HDR, '        if (want.HasParameter(k)) add(k, std::to_string(want.GetIntParam(k, 0)));', '        add(k, std::to_string(want.GetIntParam(k, 0)));'),
    ('header: quotes not escaped', HDR, '''            case '"': out += "\\\\\\""; break;\n''', ''),
    ('stats: a oneway denial thrown', STATS, '        if (oneway) {   // AOSP: thrown in system_server, never seen by the oneway caller', '        if (false) {   // AOSP: thrown in system_server, never seen by the oneway caller'),
    ('stats: enforcement dropped', STATS, 'enforce("noteStartSensor", false, "android.permission.UPDATE_DEVICE_STATS");', 'granted("x");'),
    ('stats: snapshot of another uid allowed', STATS, '        if (requestUid != Binder.getCallingUid()) enforceBatteryStatsCallingOrSelf();\n', ''),
    ('route dropped', SM, '            case "batteryproperties":\n                return getAdapterBinder("adapter.battery.BatteryPropertiesAdapter");', ''),
    ('JNI: Java signature without the params', BRIDGE, '            String ohParamsJson,\n', ''),
    ('live: battery extras not filled', BRIDGE, '            adapter.battery.BatteryIntents.fill(intent, battery);   // BatteryService\'s extras', ''),
    ('machine: an event replaces the state (capacityLevel lost)', MACHINE, '        Map<String, Object> m = new LinkedHashMap<>(params);\n        m.putAll(event);', '        Map<String, Object> m = new LinkedHashMap<>(event);'),
    ('machine: a read replaces the state', MACHINE, '        Map<String, Object> m = new LinkedHashMap<>(params);\n        m.putAll(read);', '        Map<String, Object> m = new LinkedHashMap<>(read);'),
    ('machine: sequence on every update', MACHINE, '        if (!s.sameState(snapshot)) sequence++;', '        sequence++;'),
    ('machine: cache 10 s', MACHINE, 'static final long CACHE_MS = 1000;', 'static final long CACHE_MS = 10000;'),
    ('machine: a failed read retried at once', MACHINE, '        if (failedAt != Long.MIN_VALUE && now - failedAt < CACHE_MS) return Long.MIN_VALUE;\n', ''),
    ('machine: an older read applied after a newer one', MACHINE, '        if (ticket < readTicket) return;   // a newer read already applied\n', ''),
    ('machine: events during a read ignored', MACHINE, '            if (e.ticket > ticket) m.putAll(e.params);', '            if (false) m.putAll(e.params);'),
    ('machine: every logged event laid over a read', MACHINE, '            if (e.ticket > ticket) m.putAll(e.params);', '            m.putAll(e.params);'),
    ('machine: events ordered by the clock again', MACHINE, '            if (e.ticket > ticket) m.putAll(e.params);', '            if (e.at > start) m.putAll(e.params);'),
    ('machine: a read ticket not unique', MACHINE, '        long ticket = ++order;', '        long ticket = order;'),
    ('machine: the clock read outside', MACHINE, '        return event(clock.getAsLong(), event);', '        return event(0, event);'),
    ('machine: a finished ticket finishes again', MACHINE, '        Long started = inFlight.remove(ticket);', '        Long started = inFlight.get(ticket);'),
    ('machine: stale currents served', MACHINE, '        if (!currents || (readAt != Long.MIN_VALUE && now - readAt < CACHE_MS)) return snapshot;', '        if (true) return snapshot;'),
    ('machine: old currents kept by a read without them', MACHINE, '        if (!read.containsKey(NOW_CURRENT)) m.remove(NOW_CURRENT);       // the currents are this read\'s or none\n', ''),
    ('machine: an event does not freshen the state', MACHINE, '        apply(m, Math.max(now, at));', '        apply(m, at);'),
    ('machine: the event log unbounded', MACHINE, '        while (events.size() > EVENT_LOG_MAX || (!events.isEmpty() && now - events.peekFirst().at > EVENT_LOG_MS)) {', '        while (events.size() > 100000) {'),
    ('machine: the currents read not counted', MACHINE, '        readTicket = ticket;\n        readAt = start;\n', '        readTicket = ticket;\n'),
    ('properties: currents from the cache', PROPS, 'BatteryLogic.needsCurrents(id) ? BatteryState.currentWithCurrents() : BatteryState.current()', 'BatteryState.current()'),
    ('current now unsupported', LOGIC, '                return s.nowCurrentUa == null ? new Property(-1, 0, null) : new Property(0, s.nowCurrentUa, null);', '                return new Property(-1, 0, null);'),
    ('current average as now', LOGIC, '                return s.currentAverageUa == null ? new Property(-1, 0, null) : new Property(0, s.currentAverageUa, null);', '                return s.nowCurrentUa == null ? new Property(-1, 0, null) : new Property(0, s.nowCurrentUa, null);'),
    ('sticky delivered with an unknown state', AMA, '                && sticky.hasExtra(android.os.BatteryManager.EXTRA_LEVEL)) {', '                ) {'),
    ('sticky not delivered to a new receiver', AMA, '                receiver.performReceive(new Intent(sticky), 0, null, null, false, true, 0 /* sendingUser */);', '                AdapterLog.i(TAG, "x");'),
    ('wire: ErrCode ignored', WIRE, '        if (send(code, reply) != 0 || reply.ReadInt32() != 0) {', '        if (send(code, reply) != 0 || reply.ReadInt32() == 12345) {'),
    ('wire: -1 capacity dropped (disagrees with the event)', WIRE, '        {kGetCapacity, "soc", false, false},   // -1 passed on: unknown level, as the event says it', '        {kGetCapacity, "soc", false, true},'),
    ('wire: status read signed', WIRE, '        {kGetChargingStatus, "chargeState", true, false},', '        {kGetChargingStatus, "chargeState", false, false},'),
    ('wire: present as ReadBool-style nonzero', WIRE, '"present", reply.ReadInt32() == 1 ? "true" : "false"', '"present", reply.ReadInt32() == 0 ? "false" : "true"'),
    ('wire: voltage code off by one', WIRE, '    kGetVoltage = 4,', '    kGetVoltage = 5,'),
    ('wire: surrogates not combined', WIRE, '            c = 0x10000 + ((c - 0xD800) << 10) + (s[++i] - 0xDC00);', '            c = 0xFFFD;'),
    ('build: BATTERY not in the roster', BUILD, 'POWER THERMAL BATTERY WM', 'POWER THERMAL WM'),
    ('JNI: stale remote kept', JNI, '    if (sendFailed) DropRemote();', '    (void)sendFailed;'),
    ('OH soc -1 as 0 %', LOGIC, '            soc = c == null || c == OH_INVALID ? null : c;', '            soc = c;'),
    ('sameState ignores capacity level', LOGIC, '                    && java.util.Objects.equals(capacityLevel, o.capacityLevel)\n', ''),
    ('isCharging on any known status', LOGIC, '        return status(s) == BATTERY_STATUS_CHARGING;', '        return status(s) != BATTERY_STATUS_UNKNOWN;'),
    ('stats getInstance missing', STATS, '    public static BatteryStatsAdapter getInstance() {', '    static BatteryStatsAdapter getInstance() {'),
    ('battery sticky from CES again', AMA, '            if (Intent.ACTION_BATTERY_CHANGED.equals(action)) {\n                return adapter.battery.BatteryIntents.fill(new Intent(action), adapter.battery.BatteryState.current());\n            }\n', ''),
    ('null receiver returns null again', AMA, '            return stickyIntentFor(filter);', '            return null;'),
    ('null receiver allocates a subscription ID', AMA,
     '        if (receiver == null) {\n            // AOSP ActivityManagerService.registerReceiverWithFeature:',
     '        mNextSubscriptionId.getAndIncrement/**/ ();\n'
     '        if (receiver == null) {\n            // AOSP ActivityManagerService.registerReceiverWithFeature:'),
]


def main():
    jb = jdk_bin()
    if subprocess.run([str(jb / 'javac'), '-version'], capture_output=True).returncode:
        print('host_battery_test: no JDK (javac at %s does not run); set JAVA_HOME' % jb)
        return 3
    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d' % (passed, len(fails)))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        files = (LOGIC, MACHINE, STATS, PROPS, STATE, INTENTS, HDR, WIRE, JNI, BUILD, SUB, CLI, BRIDGE, AMA, SM)
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in files:
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                if any(x.startswith('FAIL compile') for x in f2):
                    print('MUTATION COMPILE-ERROR %s (counted as a survivor)' % name)
                    survived += 1
                    continue
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived
    print('host_battery_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
