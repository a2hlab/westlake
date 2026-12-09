/*
 * BatteryPropertiesAdapter.java
 *
 * IBatteryPropertiesRegistrar for the "batteryproperties" service (R-ADP-073), served in the app process: what
 * BatteryManager.getIntProperty / getLongProperty query (queryProperty :645: 0 -> the value, otherwise
 * Long.MIN_VALUE).  BatteryService.BatteryPropertiesRegistrar.getProperty then the health HAL, from OH's battery
 * state (BatteryLogic.getProperty): capacity, status and the currents reported (the currents always from a
 * BatteryService answer at most BatteryState.CACHE_MS old: OH's battery event does not carry them); charge counter
 * and energy are not reported to an app -> unsupported (-1, [PARTIAL] once); the diagnostic ids require BATTERY_STATS
 * (enforceCallingPermission: an app is refused).  scheduleUpdate is oneway and has nothing to refresh.
 */
package adapter.battery;

import android.os.BatteryProperty;
import android.os.Binder;
import android.os.IBatteryPropertiesRegistrar;
import android.os.RemoteException;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class BatteryPropertiesAdapter extends IBatteryPropertiesRegistrar.Stub implements IBatteryPropertiesRegistrar {

    private static volatile BatteryPropertiesAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract (it calls getInstance() reflectively). */
    public static BatteryPropertiesAdapter getInstance() {
        if (sInstance == null) {
            synchronized (BatteryPropertiesAdapter.class) {
                if (sInstance == null) {
                    sInstance = new BatteryPropertiesAdapter();
                }
            }
        }
        return sInstance;
    }

    @Override
    public int getProperty(int id, BatteryProperty prop) throws RemoteException {
        BatteryLogic.Property p = BatteryLogic.getProperty(id,
                BatteryLogic.needsCurrents(id) ? BatteryState.currentWithCurrents() : BatteryState.current());
        if (p.requiredPermission != null && !BatteryStatsAdapter.granted(p.requiredPermission)) {
            // ContextImpl.enforceCallingPermission(permission, null): "uid <uid> does not have <permission>."
            throw new SecurityException("uid " + Binder.getCallingUid() + " does not have " + p.requiredPermission + ".");
        }
        if (BatteryLogic.notFromOh(id)) {
            BatteryState.partialOnce("property" + id, "BatteryManager property " + id + " (charge counter / energy)"
                    + " is not reported to an app by OH's BatteryService: unsupported (BatteryManager: MIN_VALUE)");
        }
        if (p.result == 0) prop.setLong(p.value);
        return p.result;
    }

    @Override
    public void scheduleUpdate() throws RemoteException {
    }
}
