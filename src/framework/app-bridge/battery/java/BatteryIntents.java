/*
 * BatteryIntents.java
 *
 * ACTION_BATTERY_CHANGED's extras on an Intent (R-ADP-073), for the sticky intent registerReceiver returns
 * (ActivityManagerAdapter) and for the live deliveries (CommonEventReceiverBridge): BatteryLogic's extras with
 * BatteryService's types, EXTRA_ICON_SMALL the resource BatteryService.getIconLocked names.
 */
package adapter.battery;

import android.content.Intent;

import java.util.Map;

public final class BatteryIntents {
    private BatteryIntents() {}

    public static Intent fill(Intent intent, BatteryLogic.Snapshot s) {
        for (Map.Entry<String, Object> e : BatteryLogic.batteryChangedExtras(s, BatteryState.sequence()).entrySet()) {
            Object v = e.getValue();
            if (v instanceof Boolean) {
                intent.putExtra(e.getKey(), (Boolean) v);
            } else if (v instanceof Integer) {
                intent.putExtra(e.getKey(), (Integer) v);
            } else {
                intent.putExtra(e.getKey(), String.valueOf(v));
            }
        }
        intent.putExtra("icon-small", icon(BatteryLogic.icon(s)));   // EXTRA_ICON_SMALL
        return intent;
    }

    static int icon(BatteryLogic.Icon icon) {
        switch (icon) {
            case CHARGE: return com.android.internal.R.drawable.stat_sys_battery_charge;
            case NORMAL: return com.android.internal.R.drawable.stat_sys_battery;
            default: return com.android.internal.R.drawable.stat_sys_battery_unknown;
        }
    }
}
