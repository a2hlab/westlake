package adapter.contentprovider;

import android.os.Bundle;
import android.provider.Settings;

import adapter.core.AdapterLog;
import adapter.packagemanager.PackageManagerAdapter;

/** Backs the Android Global boot count with the OH counter maintained by init. */
final class BootCountSetting {
    private static final String TAG = "OH_CPBridge";
    private static final String OH_BOOT_COUNT = "persist.startup.bootcount";
    private static final AdapterLog.RoutedKey ROUTED_GET =
            AdapterLog.routedKey("settings", "boot_count", "GET");
    private static final AdapterLog.RoutedKey ROUTED_WRITE =
            AdapterLog.routedKey("settings", "boot_count", "WRITE");

    private BootCountSetting() {}

    /** Returns null for calls outside this key's Global settings contract. */
    static Bundle call(String authority, String method, String name) {
        if (!Settings.AUTHORITY.equals(authority) || !Settings.Global.BOOT_COUNT.equals(name)) {
            return null;
        }
        if (Settings.CALL_METHOD_PUT_GLOBAL.equals(method)
                || Settings.CALL_METHOD_DELETE_GLOBAL.equals(method)) {
            SecurityException denied =
                    new SecurityException("Only OpenHarmony init maintains the boot count");
            AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_WRITE);
            if (ev != null) ev.thrown(AdapterLog.RoutedField.RESULT, denied.getClass()).emit();
            throw denied;
        }
        if (!Settings.CALL_METHOD_GET_GLOBAL.equals(method)) {
            return null;
        }
        String raw = PackageManagerAdapter.getOhSystemProperty(OH_BOOT_COUNT, "");
        String value = null;
        int count = -1;
        try {
            count = Integer.parseInt(raw);
            if (count >= 0) {
                value = Integer.toString(count);
            }
        } catch (NumberFormatException e) {
            // Keep the setting absent on read failure or malformed data.
        }
        if (value == null) {
            AdapterLog.partial(TAG, "OpenHarmony boot count unavailable");
        }
        // Gate evidence: the value just returned, never a second read.
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_GET);
        if (ev != null) {
            if (value != null) {
                ev.num(AdapterLog.RoutedField.RESULT, count);
            } else {
                ev.isNull(AdapterLog.RoutedField.RESULT);
            }
            ev.token(AdapterLog.RoutedField.SOURCE, "OH_PERSIST_STARTUP_BOOTCOUNT").emit();
        }
        // No generation tracker: callers re-read the platform value on each request.
        Bundle reply = new Bundle();
        reply.putString("value", value);
        return reply;
    }
}
