/*
 * SettingsConfigBridge.java
 *
 * AOSP 17 Settings.Config (DeviceConfig) call() handler for ContentProviderBridge.
 *
 * Every Android app process queries DeviceConfig namespaces during cold start
 * (Settings.NameValueCache.getStringsForPrefixStripPrefix -> call("settings",
 * "LIST_config", null, {_prefix, _track_generation})).  OH settingsdata has no
 * Stage-model Call extension and Westlake runs no DeviceConfig server, so
 * letting LIST_config fall through to nativeCall() logged thousands of
 * "nativeCall: not supported in Stage model DataShare" warnings and returned
 * null -- preventing NameValueCache from caching the empty namespace and
 * causing apps to re-invoke LIST_config dozens of times per startup.
 *
 * AOSP 17 contract (frameworks/base/core/java/android/provider/Settings.java
 * & SettingsProvider.java):
 *   - LIST_config: Bundle with Settings.NameValueTable.VALUE = HashMap<String, String>
 *     (empty here: no DeviceConfig overrides), plus SettingsGenerationRegistry
 *     tracker keys (_track_generation / _generation_index / _generation) when
 *     requested so NameValueCache caches the empty prefix map in-process.
 *   - LIST_namespaces_config: Bundle with Settings.NameValueTable.VALUE = HashSet<String>.
 *   - GET_SYNC_DISABLED_MODE_config: Bundle with "config_get_sync_disabled_mode_return" = 0
 *     (Settings.Config.SYNC_DISABLED_MODE_NONE).
 *   - Privileged write/reset/monitor calls (SET_ALL_config, SET_SYNC_DISABLED_MODE_config,
 *     DELETE_config, RESET_config, REGISTER_MONITOR_CALLBACK_config,
 *     UNREGISTER_MONITOR_CALLBACK_config): fail closed with SecurityException,
 *     matching AOSP SettingsProvider's WRITE_DEVICE_CONFIG / MONITOR_DEVICE_CONFIG_ACCESS
 *     enforcement for ordinary app callers.
 */
package adapter.contentprovider;

import android.os.Bundle;
import android.provider.Settings;

import java.util.HashMap;
import java.util.HashSet;
import java.util.function.Supplier;

final class SettingsConfigBridge {

    static final String CALL_METHOD_LIST_CONFIG = "LIST_config";
    static final String CALL_METHOD_LIST_NAMESPACES_CONFIG = "LIST_namespaces_config";
    static final String CALL_METHOD_GET_SYNC_DISABLED_MODE_CONFIG = "GET_SYNC_DISABLED_MODE_config";
    static final String CALL_METHOD_SET_ALL_CONFIG = "SET_ALL_config";
    static final String CALL_METHOD_SET_SYNC_DISABLED_MODE_CONFIG = "SET_SYNC_DISABLED_MODE_config";
    static final String CALL_METHOD_DELETE_CONFIG = "DELETE_config";
    static final String CALL_METHOD_RESET_CONFIG = "RESET_config";
    static final String CALL_METHOD_REGISTER_MONITOR_CALLBACK_CONFIG = "REGISTER_MONITOR_CALLBACK_config";
    static final String CALL_METHOD_UNREGISTER_MONITOR_CALLBACK_CONFIG = "UNREGISTER_MONITOR_CALLBACK_config";

    static final String EXTRA_PREFIX = "_prefix";
    static final String KEY_GET_SYNC_DISABLED_MODE_RETURN = "config_get_sync_disabled_mode_return";
    static final int SYNC_DISABLED_MODE_NONE = 0;

    private SettingsConfigBridge() {}

    /**
     * Handle an AOSP Settings.Config call method on the settings authority.
     *
     * @param method     Settings call method name (e.g. "LIST_config")
     * @param extras     Call extras Bundle (may be null)
     * @param registryFn Lazy supplier for the "config" SettingsGenerationRegistry (may return null)
     * @return reply Bundle for handled read methods, or null if method is not a Settings.Config method
     * @throws SecurityException for privileged DeviceConfig write/reset/monitor methods
     */
    static Bundle call(String method, Bundle extras, Supplier<SettingsGenerationRegistry> registryFn) {
        if (method == null) return null;
        switch (method) {
            case CALL_METHOD_LIST_CONFIG: {
                Bundle reply = new Bundle();
                reply.putSerializable(Settings.NameValueTable.VALUE, new HashMap<String, String>());
                if (extras != null && extras.containsKey(Settings.CALL_METHOD_TRACK_GENERATION_KEY)
                        && registryFn != null) {
                    SettingsGenerationRegistry reg = registryFn.get();
                    if (reg != null) {
                        String prefix = extras.getString(EXTRA_PREFIX);
                        reg.addGenerationData(reply, prefix != null ? prefix : "");
                    }
                }
                return reply;
            }
            case CALL_METHOD_LIST_NAMESPACES_CONFIG: {
                Bundle reply = new Bundle();
                reply.putSerializable(Settings.NameValueTable.VALUE, new HashSet<String>());
                return reply;
            }
            case CALL_METHOD_GET_SYNC_DISABLED_MODE_CONFIG: {
                Bundle reply = new Bundle();
                reply.putInt(KEY_GET_SYNC_DISABLED_MODE_RETURN, SYNC_DISABLED_MODE_NONE);
                return reply;
            }
            case CALL_METHOD_SET_ALL_CONFIG:
            case CALL_METHOD_SET_SYNC_DISABLED_MODE_CONFIG:
            case CALL_METHOD_DELETE_CONFIG:
            case CALL_METHOD_RESET_CONFIG:
                throw new SecurityException("Permission denial: writing to settings requires: "
                        + "android.permission.WRITE_DEVICE_CONFIG");
            case CALL_METHOD_REGISTER_MONITOR_CALLBACK_CONFIG:
            case CALL_METHOD_UNREGISTER_MONITOR_CALLBACK_CONFIG:
                throw new SecurityException("Permission denial: monitoring device config requires: "
                        + "android.permission.MONITOR_DEVICE_CONFIG_ACCESS");
            default:
                return null;
        }
    }
}
