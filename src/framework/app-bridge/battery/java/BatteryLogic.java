/*
 * BatteryLogic.java
 *
 * The battery as an app sees it on AOSP 17, from OH's battery state (R-ADP-073): the BATTERY_CHANGED extras, the
 * battery properties (IBatteryPropertiesRegistrar) and the app-facing answers of IBatteryStats.  No Android types:
 * tool/tests/host_battery_test.py drives it.
 *
 * Before this, "batterystats" / "batteryproperties" were unrouted, so getSystemService(BATTERY_SERVICE) was null
 * (SystemServiceRegistry :606 needs both: inDriver MainApplication.onCreate NPE, tencent.mm), and the BATTERY_CHANGED
 * intent an app got (sticky or live) carried no extras (EXTRA_LEVEL read back -1).
 *
 * The state comes from OH's BatteryService on demand and from OH's battery events (BatteryState).  When neither has
 * answered nothing is known: status / health UNKNOWN, and EXTRA_LEVEL / EXTRA_SCALE / EXTRA_PRESENT are left out
 * (getIntExtra(..., -1) reads -1) rather than 0 % -- which apps treat as critically low -- or "no battery" -- which
 * some take for a TV / desktop; CAPACITY / STATUS are unsupported (BatteryManager.getIntProperty: Integer.MIN_VALUE).
 *
 * OH source: base/powermgr/battery_manager oh 7.0.0.39 -- battery_notify.cpp :222-235 publishes
 * usual.event.BATTERY_CHANGED (not sticky) with "soc" (capacity %), "chargeState", "healthState", "pluggedType", "voltage" (µV),
 * "temperature" (0.1 °C), "technology", "present", "capacityLevel"; battery_info.h :33-160 the enums.  BatteryService
 * answers an app the same values on demand plus "nowCurrent" / "currentAverage" (µA, the sysfs power_supply values
 * as read -- what AOSP's health HAL reports too; battery_srv_wire.h).  Current,
 * max current / voltage and the charge counter go only on the inner event (:267-270), which an app cannot read.
 * Measured on a D600 (OH 7.0 reference board): soc 87, chargeState 1, healthState 1, pluggedType 2 (USB),
 * voltage 4186000 µV, temperature 200, technology Li-poly, present true.
 *
 * AOSP source: frameworks/base android-17.0.0_r1
 *   core/java/android/os/BatteryManager.java (constants, queryProperty :645, getIntProperty :693)
 *   services/core/java/com/android/server/BatteryService.java sendBatteryChangedIntentLocked (the extras),
 *     getIconLocked :1242, shouldSendBatteryLowLocked :598, BatteryPropertiesRegistrar.getProperty
 *   services/core/java/com/android/server/health/HealthServiceWrapperAidl.java getProperty (-1 unsupported)
 *   core/java/com/android/internal/app/IBatteryStats.aidl (@EnforcePermission), core/java/android/os/
 *     PermissionEnforcer.java ("Access denied, requires: "), services/core/.../am/BatteryStatsService.java
 *   hardware/interfaces/health/aidl HealthInfo.aidl (fields OH does not report keep their default, 0)
 */
package adapter.battery;

import java.util.LinkedHashMap;
import java.util.Map;

public final class BatteryLogic {

    // BatteryManager
    public static final int BATTERY_STATUS_UNKNOWN = 1, BATTERY_STATUS_CHARGING = 2, BATTERY_STATUS_DISCHARGING = 3,
            BATTERY_STATUS_NOT_CHARGING = 4, BATTERY_STATUS_FULL = 5;
    public static final int BATTERY_HEALTH_UNKNOWN = 1, BATTERY_HEALTH_GOOD = 2, BATTERY_HEALTH_OVERHEAT = 3,
            BATTERY_HEALTH_DEAD = 4, BATTERY_HEALTH_OVER_VOLTAGE = 5, BATTERY_HEALTH_COLD = 7;
    public static final int BATTERY_PLUGGED_AC = 1, BATTERY_PLUGGED_USB = 2, BATTERY_PLUGGED_WIRELESS = 4;
    public static final int BATTERY_CAPACITY_LEVEL_UNKNOWN = 0,
            BATTERY_CAPACITY_LEVEL_CRITICAL = 1, BATTERY_CAPACITY_LEVEL_LOW = 2, BATTERY_CAPACITY_LEVEL_NORMAL = 3,
            BATTERY_CAPACITY_LEVEL_HIGH = 4, BATTERY_CAPACITY_LEVEL_FULL = 5;
    public static final int BATTERY_PROPERTY_CHARGE_COUNTER = 1, BATTERY_PROPERTY_CURRENT_NOW = 2,
            BATTERY_PROPERTY_CURRENT_AVERAGE = 3, BATTERY_PROPERTY_CAPACITY = 4, BATTERY_PROPERTY_ENERGY_COUNTER = 5,
            BATTERY_PROPERTY_STATUS = 6, BATTERY_PROPERTY_MANUFACTURING_DATE = 7, BATTERY_PROPERTY_FIRST_USAGE_DATE = 8,
            BATTERY_PROPERTY_CHARGING_POLICY = 9, BATTERY_PROPERTY_STATE_OF_HEALTH = 10,
            BATTERY_PROPERTY_SERIAL_NUMBER = 11, BATTERY_PROPERTY_PART_STATUS = 12, BATTERY_PROPERTY_MANUFACTURER = 13,
            BATTERY_PROPERTY_MODEL_NAME = 14, BATTERY_PROPERTY_VOLTAGE_MIN_DESIGN = 15;
    static final int BATTERY_SCALE = 100;                        // BatteryService.BATTERY_SCALE
    static final int LOW_BATTERY_WARNING_LEVEL = 20;             // config_lowBatteryWarningLevel
    static final int CHARGING_STATE_INVALID = 0, CHARGING_STATE_NORMAL = 1;   // health BatteryChargingState

    // OH (battery_info.h)
    static final int OH_CHARGE_NONE = 0, OH_CHARGE_ENABLE = 1, OH_CHARGE_DISABLE = 2, OH_CHARGE_FULL = 3;
    static final int OH_HEALTH_GOOD = 1, OH_HEALTH_OVERHEAT = 2, OH_HEALTH_OVERVOLTAGE = 3, OH_HEALTH_COLD = 4,
            OH_HEALTH_DEAD = 5;
    static final int OH_PLUGGED_AC = 1, OH_PLUGGED_USB = 2, OH_PLUGGED_WIRELESS = 3;
    static final int OH_INVALID = -1;   // INVALID_BATT_INT_VALUE

    /** The icon BatteryService.getIconLocked picks (the adapter maps it to com.android.internal.R.drawable). */
    public enum Icon { CHARGE, NORMAL, UNKNOWN }

    private BatteryLogic() {}

    /**
     * One OH battery state: the params of a usual.event.BATTERY_CHANGED or BatteryService's answers (same keys).  A
     * key OH did not send is null (Map values: Number, Boolean, String); no snapshot at all is {@link #NONE}.
     */
    public static final class Snapshot {
        public static final Snapshot NONE = new Snapshot(new LinkedHashMap<>());
        final Integer soc, chargeState, healthState, pluggedType, voltageUv, temperature, capacityLevel;
        final Integer nowCurrentUa, currentAverageUa;
        final Boolean present;
        final String technology;

        public Snapshot(Map<String, ?> p) {
            Integer c = integer(p.get("soc"));
            soc = c == null || c == OH_INVALID ? null : c;   // OH -1: invalid (INVALID_BATT_INT_VALUE) -> unknown
            chargeState = integer(p.get("chargeState"));
            healthState = integer(p.get("healthState"));
            pluggedType = integer(p.get("pluggedType"));
            voltageUv = integer(p.get("voltage"));
            temperature = integer(p.get("temperature"));
            capacityLevel = integer(p.get("capacityLevel"));
            nowCurrentUa = integer(p.get("nowCurrent"));
            currentAverageUa = integer(p.get("currentAverage"));
            Object pr = p.get("present");
            present = pr instanceof Boolean ? (Boolean) pr : pr instanceof Number ? ((Number) pr).intValue() != 0 : null;
            Object t = p.get("technology");
            technology = t instanceof String ? (String) t : null;
        }

        private static Integer integer(Object o) {
            return o instanceof Number ? Integer.valueOf(((Number) o).intValue()) : null;
        }

        /** The same state as BatteryService reports it in BATTERY_CHANGED (the currents are not part of it). */
        public boolean sameState(Snapshot o) {
            return java.util.Objects.equals(soc, o.soc) && java.util.Objects.equals(chargeState, o.chargeState)
                    && java.util.Objects.equals(healthState, o.healthState)
                    && java.util.Objects.equals(pluggedType, o.pluggedType)
                    && java.util.Objects.equals(voltageUv, o.voltageUv)
                    && java.util.Objects.equals(temperature, o.temperature)
                    && java.util.Objects.equals(capacityLevel, o.capacityLevel)
                    && java.util.Objects.equals(present, o.present)
                    && java.util.Objects.equals(technology, o.technology);
        }

        /** True when OH reported the level (the state is known). */
        public boolean known() {
            return soc != null;
        }
    }

    // ---------------------------------------------------------------- OH -> AOSP

    /** OH chargeState -> BATTERY_STATUS_*: none (not charging, unplugged) DISCHARGING; anything else UNKNOWN. */
    public static int status(Snapshot s) {
        if (s.chargeState == null) return BATTERY_STATUS_UNKNOWN;
        switch (s.chargeState) {
            case OH_CHARGE_NONE: return BATTERY_STATUS_DISCHARGING;
            case OH_CHARGE_ENABLE: return BATTERY_STATUS_CHARGING;
            case OH_CHARGE_DISABLE: return BATTERY_STATUS_NOT_CHARGING;
            case OH_CHARGE_FULL: return BATTERY_STATUS_FULL;
            default: return BATTERY_STATUS_UNKNOWN;
        }
    }

    public static int health(Snapshot s) {
        if (s.healthState == null) return BATTERY_HEALTH_UNKNOWN;
        switch (s.healthState) {
            case OH_HEALTH_GOOD: return BATTERY_HEALTH_GOOD;
            case OH_HEALTH_OVERHEAT: return BATTERY_HEALTH_OVERHEAT;
            case OH_HEALTH_OVERVOLTAGE: return BATTERY_HEALTH_OVER_VOLTAGE;
            case OH_HEALTH_COLD: return BATTERY_HEALTH_COLD;
            case OH_HEALTH_DEAD: return BATTERY_HEALTH_DEAD;
            default: return BATTERY_HEALTH_UNKNOWN;
        }
    }

    /** OH pluggedType -> BATTERY_PLUGGED_* (0 = on battery; an unknown type counts as not plugged). */
    public static int plugged(Snapshot s) {
        if (s.pluggedType == null) return 0;
        switch (s.pluggedType) {
            case OH_PLUGGED_AC: return BATTERY_PLUGGED_AC;
            case OH_PLUGGED_USB: return BATTERY_PLUGGED_USB;
            case OH_PLUGGED_WIRELESS: return BATTERY_PLUGGED_WIRELESS;
            default: return 0;
        }
    }

    /** OH BatteryCapacityLevel -> BATTERY_CAPACITY_LEVEL_*; not reported (yet) -> UNKNOWN. */
    public static int capacityLevel(Snapshot s) {
        if (s.capacityLevel == null) return BATTERY_CAPACITY_LEVEL_UNKNOWN;
        switch (s.capacityLevel) {
            case 1: return BATTERY_CAPACITY_LEVEL_FULL;        // LEVEL_FULL
            case 2: return BATTERY_CAPACITY_LEVEL_HIGH;        // LEVEL_HIGH
            case 3: return BATTERY_CAPACITY_LEVEL_NORMAL;      // LEVEL_NORMAL
            case 4: case 5: return BATTERY_CAPACITY_LEVEL_LOW; // LEVEL_LOW, LEVEL_WARNING
            case 6: case 7: return BATTERY_CAPACITY_LEVEL_CRITICAL;   // LEVEL_CRITICAL, LEVEL_SHUTDOWN
            default: return BATTERY_CAPACITY_LEVEL_UNKNOWN;    // LEVEL_NONE / reserved
        }
    }

    /** EXTRA_LEVEL, 0..100; 0 when not reported -- callers leave the extra out then. */
    public static int level(Snapshot s) {
        return s.soc == null ? 0 : Math.max(0, Math.min(BATTERY_SCALE, s.soc));
    }

    public static boolean isCharging(Snapshot s) {
        return status(s) == BATTERY_STATUS_CHARGING;
    }

    /** BatteryService.getIconLocked. */
    public static Icon icon(Snapshot s) {
        int st = status(s);
        if (st == BATTERY_STATUS_CHARGING) return Icon.CHARGE;
        if (st == BATTERY_STATUS_DISCHARGING) return Icon.NORMAL;
        if (st == BATTERY_STATUS_NOT_CHARGING || st == BATTERY_STATUS_FULL) {
            return plugged(s) != 0 && level(s) >= 100 ? Icon.CHARGE : Icon.NORMAL;
        }
        return Icon.UNKNOWN;
    }

    /**
     * EXTRA_BATTERY_LOW: AOSP sends it from shouldSendBatteryLowLocked's state (unplugged, status known, level at or
     * below config_lowBatteryWarningLevel); the steady-state value of that rule (no broadcast history here).  An
     * unreported level is not low.
     */
    public static boolean batteryLow(Snapshot s) {
        return s.soc != null && plugged(s) == 0 && status(s) != BATTERY_STATUS_UNKNOWN && level(s) <= LOW_BATTERY_WARNING_LEVEL;
    }

    /**
     * The extras of ACTION_BATTERY_CHANGED, in BatteryService.sendBatteryChangedIntentLocked's order and types
     * (Integer / Boolean / String; EXTRA_ICON_SMALL is the adapter's: it maps {@link #icon} to the resource).
     * What OH does not report keeps the HealthInfo default: max charging current / voltage, charge counter and
     * cycle count 0, charging status INVALID unless charging (NORMAL).  Level and scale are left out while the
     * level is unknown, present while presence is (see the class comment).
     */
    public static Map<String, Object> batteryChangedExtras(Snapshot s, int sequence) {
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("seq", sequence);                                       // EXTRA_SEQUENCE
        e.put("status", status(s));
        e.put("health", health(s));
        if (s.present != null) e.put("present", s.present);
        if (s.soc != null) e.put("level", level(s));
        e.put("battery_low", batteryLow(s));
        if (s.soc != null) e.put("scale", BATTERY_SCALE);
        e.put("plugged", plugged(s));
        e.put("voltage", s.voltageUv == null ? 0 : s.voltageUv / 1000);   // µV -> mV
        e.put("temperature", s.temperature == null ? 0 : s.temperature);  // 0.1 °C both sides
        e.put("technology", s.technology == null ? "" : s.technology);
        e.put("invalid_charger", 0);
        e.put("max_charging_current", 0);
        e.put("max_charging_voltage", 0);
        e.put("charge_counter", 0);
        e.put("android.os.extra.CYCLE_COUNT", 0);
        e.put("android.os.extra.CHARGING_STATUS", isCharging(s) ? CHARGING_STATE_NORMAL : CHARGING_STATE_INVALID);
        e.put("android.os.extra.CAPACITY_LEVEL", capacityLevel(s));
        return e;
    }

    // ---------------------------------------------------------------- IBatteryPropertiesRegistrar

    /** The answer of getProperty: the return code (0 / -1 unsupported) and the value set on BatteryProperty. */
    public static final class Property {
        public final int result;
        public final long value;
        /** non-null: the permission enforceCallingPermission demands first. */
        public final String requiredPermission;

        Property(int result, long value, String requiredPermission) {
            this.result = result;
            this.value = value;
            this.requiredPermission = requiredPermission;
        }
    }

    static final String BATTERY_STATS = "android.permission.BATTERY_STATS";

    /**
     * BatteryService.BatteryPropertiesRegistrar.getProperty, then the health HAL (HealthServiceWrapperAidl: -1 for
     * an unsupported property, BatteryManager then answers Long.MIN_VALUE / Integer.MIN_VALUE): capacity, status and
     * the currents (µA, as the HAL reads them) from OH; the charge counter is not reported to an app and the energy
     * counter is system-only on OH: unsupported.  The diagnostic ids require BATTERY_STATS first (an app is refused);
     * with it they are unsupported here too.
     */
    public static Property getProperty(int id, Snapshot s) {
        switch (id) {
            case BATTERY_PROPERTY_CAPACITY:
                return s.soc == null ? new Property(-1, 0, null) : new Property(0, level(s), null);
            case BATTERY_PROPERTY_STATUS:
                return s.chargeState == null ? new Property(-1, 0, null) : new Property(0, status(s), null);
            case BATTERY_PROPERTY_CURRENT_NOW:
                return s.nowCurrentUa == null ? new Property(-1, 0, null) : new Property(0, s.nowCurrentUa, null);
            case BATTERY_PROPERTY_CURRENT_AVERAGE:
                return s.currentAverageUa == null ? new Property(-1, 0, null) : new Property(0, s.currentAverageUa, null);
            case BATTERY_PROPERTY_STATE_OF_HEALTH:
            case BATTERY_PROPERTY_MANUFACTURING_DATE:
            case BATTERY_PROPERTY_FIRST_USAGE_DATE:
            case BATTERY_PROPERTY_SERIAL_NUMBER:
            case BATTERY_PROPERTY_PART_STATUS:
            case BATTERY_PROPERTY_CHARGING_POLICY:
            case BATTERY_PROPERTY_MANUFACTURER:
            case BATTERY_PROPERTY_MODEL_NAME:
            case BATTERY_PROPERTY_VOLTAGE_MIN_DESIGN:
                return new Property(-1, 0, BATTERY_STATS);
            default:   // CHARGE_COUNTER, ENERGY_COUNTER, anything else
                return new Property(-1, 0, null);
        }
    }

    /** Whether a property is one OH does not report to an app (the caller logs a [PARTIAL] once for these). */
    public static boolean notFromOh(int id) {
        return id == BATTERY_PROPERTY_CHARGE_COUNTER || id == BATTERY_PROPERTY_ENERGY_COUNTER;
    }

    /** Whether a property needs OH's currents, which only BatteryService reports (not the battery event). */
    public static boolean needsCurrents(int id) {
        return id == BATTERY_PROPERTY_CURRENT_NOW || id == BATTERY_PROPERTY_CURRENT_AVERAGE;
    }

    // ---------------------------------------------------------------- IBatteryStats

    /** PermissionEnforcer's message for an @EnforcePermission method the caller lacks. */
    public static String accessDenied(String permission) {
        return "Access denied, requires: " + permission;
    }

    /** PermissionEnforcer.enforcePermissionAnyOf's message. */
    public static String accessDeniedAnyOf(String... permissions) {
        return "Access denied, requires: anyOf={" + String.join(", ", permissions) + "}";
    }

    /** ContextImpl.enforce's message for enforceCallingOrSelfPermission(permission, null) (selfToo). */
    public static String neitherUserNorProcess(int uid, String permission) {
        return "Neither user " + uid + " nor current process has " + permission + ".";
    }

    /** BatteryStatsService.onlyCaller: every requested uid is the caller's. */
    public static boolean onlyCaller(int[] uids, int callingUid) {
        for (int u : uids) {
            if (u != callingUid) return false;
        }
        return true;
    }

    /** computeBatteryTimeRemaining / computeChargeTimeRemaining: no discharge / charge history here -> -1 (unknown). */
    public static long timeRemaining() {
        return -1;
    }
}
