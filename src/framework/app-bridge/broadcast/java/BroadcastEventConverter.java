/*
 * BroadcastEventConverter.java
 *
 * Bidirectional converter between Android broadcast Actions and OH CommonEvent names.
 * Handles Action name mapping + Intent extras <-> Want params conversion.
 *
 * Mapping rules:
 *   - Known system broadcast Actions: hardcoded bidirectional table
 *   - Custom Actions: prefixed with "adapter.custom." for OH event names
 *   - OH-only events with no Android equivalent: passed through as-is
 */
package adapter.broadcast;

import android.content.Intent;
import android.content.IntentFilter;
import android.net.Uri;
import android.os.Bundle;
import android.os.Parcel;
import android.util.Base64;
import adapter.core.AdapterLog;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;

public class BroadcastEventConverter {

    private static final String TAG = "OH_BroadcastConverter";

    // Prefix for custom (non-system) Android broadcast Actions mapped to OH events
    private static final String CUSTOM_EVENT_PREFIX = "adapter.custom.";

    // Android Action -> OH Event Name
    private static final Map<String, String> ANDROID_TO_OH = new HashMap<>();
    // OH Event Name -> Android Action
    private static final Map<String, String> OH_TO_ANDROID = new HashMap<>();

    static {
        // Boot & shutdown
        mapAction("android.intent.action.BOOT_COMPLETED",         "usual.event.BOOT_COMPLETED");
        mapAction("android.intent.action.LOCKED_BOOT_COMPLETED",  "usual.event.LOCKED_BOOT_COMPLETED");
        mapAction("android.intent.action.ACTION_SHUTDOWN",        "usual.event.SHUTDOWN");

        // Battery & power
        mapAction("android.intent.action.BATTERY_CHANGED",        "usual.event.BATTERY_CHANGED");
        mapAction("android.intent.action.BATTERY_LOW",            "usual.event.BATTERY_LOW");
        mapAction("android.intent.action.BATTERY_OKAY",           "usual.event.BATTERY_OKAY");
        mapAction("android.intent.action.ACTION_POWER_CONNECTED", "usual.event.POWER_CONNECTED");
        mapAction("android.intent.action.ACTION_POWER_DISCONNECTED","usual.event.POWER_DISCONNECTED");
        // PowerManager.ACTION_POWER_SAVE_MODE_CHANGED: OH PowerModeModule publishes
        // this on every power-mode change; receivers re-read isPowerSaveMode()
        // (AOSP BlurController / apps).  P2.2.
        mapAction("android.os.action.POWER_SAVE_MODE_CHANGED",    "usual.event.POWER_SAVE_MODE_CHANGED");

        // Screen
        mapAction("android.intent.action.SCREEN_ON",              "usual.event.SCREEN_ON");
        mapAction("android.intent.action.SCREEN_OFF",             "usual.event.SCREEN_OFF");
        mapAction("android.intent.action.USER_PRESENT",           "usual.event.USER_PRESENT");

        // Time
        mapAction("android.intent.action.TIME_TICK",              "usual.event.TIME_TICK");
        mapAction("android.intent.action.TIME_SET",               "usual.event.TIME_CHANGED");
        mapAction("android.intent.action.TIMEZONE_CHANGED",       "usual.event.TIMEZONE_CHANGED");
        mapAction("android.intent.action.DATE_CHANGED",           "usual.event.DATE_CHANGED");

        // Network
        mapAction("android.net.conn.CONNECTIVITY_CHANGE",         "usual.event.CONNECTIVITY_CHANGE");
        mapAction("android.net.wifi.STATE_CHANGE",                "usual.event.WIFI_CONN_STATE");
        mapAction("android.net.wifi.WIFI_STATE_CHANGED",          "usual.event.WIFI_POWER_STATE");

        // Bluetooth
        mapAction("android.bluetooth.adapter.action.STATE_CHANGED",
                  "usual.event.BLUETOOTH_HOST_STATE_UPDATE");

        // Airplane mode
        mapAction("android.intent.action.AIRPLANE_MODE",          "usual.event.AIRPLANE_MODE_CHANGED");

        // Package events
        mapAction("android.intent.action.PACKAGE_ADDED",          "usual.event.PACKAGE_ADDED");
        mapAction("android.intent.action.PACKAGE_REMOVED",        "usual.event.PACKAGE_REMOVED");
        mapAction("android.intent.action.PACKAGE_REPLACED",       "usual.event.PACKAGE_REPLACED");
        mapAction("android.intent.action.PACKAGE_CHANGED",        "usual.event.PACKAGE_CHANGED");
        mapAction("android.intent.action.PACKAGE_RESTARTED",      "usual.event.PACKAGE_RESTARTED");
        mapAction("android.intent.action.PACKAGE_DATA_CLEARED",   "usual.event.PACKAGE_DATA_CLEARED");
        mapAction("android.intent.action.MY_PACKAGE_REPLACED",    "usual.event.MY_PACKAGE_REPLACED");

        // Configuration & locale
        mapAction("android.intent.action.LOCALE_CHANGED",         "usual.event.LOCALE_CHANGED");
        mapAction("android.intent.action.CONFIGURATION_CHANGED",  "usual.event.CONFIGURATION_CHANGED");

        // UI events
        mapAction("android.intent.action.CLOSE_SYSTEM_DIALOGS",   "usual.event.CLOSE_SYSTEM_DIALOGS");

        // User events
        mapAction("android.intent.action.USER_SWITCHED",          "usual.event.USER_SWITCHED");
        mapAction("android.intent.action.USER_ADDED",             "usual.event.USER_ADDED");
        mapAction("android.intent.action.USER_REMOVED",           "usual.event.USER_REMOVED");

        // Storage
        mapAction("android.intent.action.DEVICE_STORAGE_LOW",     "usual.event.DEVICE_STORAGE_LOW");
        mapAction("android.intent.action.DEVICE_STORAGE_OK",      "usual.event.DEVICE_STORAGE_OK");

        // USB
        mapAction("android.hardware.usb.action.USB_STATE",        "usual.event.USB_STATE");
        mapAction("android.hardware.usb.action.USB_DEVICE_ATTACHED","usual.event.USB_DEVICE_ATTACHED");
        mapAction("android.hardware.usb.action.USB_DEVICE_DETACHED","usual.event.USB_DEVICE_DETACHED");

        // NFC
        mapAction("android.nfc.action.ADAPTER_STATE_CHANGED",
                  "usual.event.NFC_ACTION_ADAPTER_STATE_CHANGED");

        // Telephony
        mapAction("android.intent.action.PHONE_STATE",            "usual.event.CALL_STATE_CHANGED");
        mapAction("android.provider.Telephony.SMS_RECEIVED",      "usual.event.SMS_RECEIVE_COMPLETED");
    }

    private static void mapAction(String android, String oh) {
        ANDROID_TO_OH.put(android, oh);
        OH_TO_ANDROID.put(oh, android);
    }

    /**
     * Map an Android broadcast Action to an OH CommonEvent name.
     * Known system actions are mapped directly; custom actions get "adapter.custom." prefix.
     */
    public static String androidActionToOH(String androidAction) {
        if (androidAction == null) return null;
        String mapped = ANDROID_TO_OH.get(androidAction);
        if (mapped != null) return mapped;
        // Custom action: prefix it
        return CUSTOM_EVENT_PREFIX + androidAction;
    }

    /**
     * Map an OH CommonEvent name to an Android broadcast Action.
     * Known system events are mapped back; custom events have prefix stripped.
     */
    public static String ohEventToAndroid(String ohEvent) {
        if (ohEvent == null) return null;
        String mapped = OH_TO_ANDROID.get(ohEvent);
        if (mapped != null) return mapped;
        // Custom event: strip prefix
        if (ohEvent.startsWith(CUSTOM_EVENT_PREFIX)) {
            return ohEvent.substring(CUSTOM_EVENT_PREFIX.length());
        }
        // Unknown OH event: pass through as-is
        return ohEvent;
    }

    /**
     * Convert all Actions in an Android IntentFilter to OH event name array.
     */
    public static String[] filterActionsToOH(IntentFilter filter) {
        int count = filter.countActions();
        String[] ohEvents = new String[count];
        for (int i = 0; i < count; i++) {
            ohEvents[i] = androidActionToOH(filter.getAction(i));
        }
        return ohEvents;
    }

    // Reserved metadata key carrying exact Android Bundle type tags for types
    // JSON cannot disambiguate natively (Long vs Integer, Float vs Double,
    // Short/Byte, primitive/String arrays, nested Bundles).
    private static final String TYPE_META_KEY = "__wl_types";
    // Reserved key carrying a base64-encoded Parcel snapshot of the Bundle so
    // Parcelable / Serializable broadcast extras (e.g. Play Store ProtoParsers
    // STATE_UPDATE_BROADCAST_ACTION between :background and main) survive OHOS
    // CES intact, matching IntentWantConverter's PARCEL_KEY mechanism.
    private static final String PARCEL_KEY = "__wl_parcel_b64";
    private static final int PARCEL_MAX_CHARS = 128 * 1024;

    private static String marshalExtras(Bundle bundle) {
        Parcel p = null;
        try {
            p = Parcel.obtain();
            p.writeBundle(bundle);
            byte[] data = p.marshall();
            String encoded = Base64.encodeToString(data, Base64.NO_WRAP);
            if (encoded.length() > PARCEL_MAX_CHARS) {
                AdapterLog.w(TAG, "bundleToJson parcel skipped: " + encoded.length()
                        + " chars exceeds limit " + PARCEL_MAX_CHARS);
                return null;
            }
            return encoded;
        } catch (Throwable t) {
            return null;
        } finally {
            if (p != null) p.recycle();
        }
    }

    private static Bundle unmarshalExtras(String encoded) {
        Parcel p = null;
        try {
            byte[] data = Base64.decode(encoded, Base64.NO_WRAP);
            p = Parcel.obtain();
            p.unmarshall(data, 0, data.length);
            p.setDataPosition(0);
            ClassLoader cl = null;
            try {
                android.app.Application app = android.app.ActivityThread.currentApplication();
                if (app != null) cl = app.getClassLoader();
            } catch (Throwable ignored) {}
            if (cl == null) cl = Thread.currentThread().getContextClassLoader();
            Bundle b = p.readBundle(cl);
            if (b != null) b.setClassLoader(cl);
            return b;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "jsonToBundle parcel unmarshall failed, falling back to JSON: " + t);
            return null;
        } finally {
            if (p != null) p.recycle();
        }
    }

    /**
     * Serialize a Bundle to a JSON string for passing through JNI/IPC,
     * preserving Android Parcelable/Serializable extras (via base64 Parcel)
     * plus typed scalar, array, and nested Bundle values so Intent.getIntExtra,
     * getLongExtra, getBooleanExtra, and getParcelableExtra succeed on receipt.
     */
    public static String bundleToJson(Bundle extras) {
        if (extras == null) return null;
        JSONObject json = bundleToJsonObject(extras);
        String parcel = marshalExtras(extras);
        if (parcel != null) {
            try {
                json.put(PARCEL_KEY, parcel);
            } catch (JSONException ignored) {}
        }
        return json.toString();
    }

    private static JSONObject bundleToJsonObject(Bundle extras) {
        JSONObject json = new JSONObject();
        JSONObject types = new JSONObject();
        try {
            for (String key : extras.keySet()) {
                if (TYPE_META_KEY.equals(key) || PARCEL_KEY.equals(key)) continue;
                Object val = extras.get(key);
                if (val == null) continue;
                if (val instanceof String) {
                    json.put(key, (String) val);
                } else if (val instanceof Integer) {
                    json.put(key, ((Integer) val).intValue());
                } else if (val instanceof Boolean) {
                    json.put(key, ((Boolean) val).booleanValue());
                } else if (val instanceof Long) {
                    json.put(key, ((Long) val).longValue());
                    types.put(key, "J");
                } else if (val instanceof Float) {
                    json.put(key, ((Float) val).doubleValue());
                    types.put(key, "F");
                } else if (val instanceof Double) {
                    json.put(key, ((Double) val).doubleValue());
                } else if (val instanceof Short) {
                    json.put(key, ((Short) val).intValue());
                    types.put(key, "S");
                } else if (val instanceof Byte) {
                    json.put(key, ((Byte) val).intValue());
                    types.put(key, "B");
                } else if (val instanceof int[]) {
                    JSONArray arr = new JSONArray();
                    for (int v : (int[]) val) arr.put(v);
                    json.put(key, arr);
                    types.put(key, "I[");
                } else if (val instanceof long[]) {
                    JSONArray arr = new JSONArray();
                    for (long v : (long[]) val) arr.put(v);
                    json.put(key, arr);
                    types.put(key, "J[");
                } else if (val instanceof boolean[]) {
                    JSONArray arr = new JSONArray();
                    for (boolean v : (boolean[]) val) arr.put(v);
                    json.put(key, arr);
                    types.put(key, "Z[");
                } else if (val instanceof String[]) {
                    JSONArray arr = new JSONArray();
                    for (String v : (String[]) val) arr.put(v != null ? v : JSONObject.NULL);
                    json.put(key, arr);
                    types.put(key, "L[");
                } else if (val instanceof Bundle) {
                    json.put(key, bundleToJsonObject((Bundle) val));
                    types.put(key, "Bundle");
                } else {
                    json.put(key, val.toString());
                }
            }
            if (types.length() > 0) {
                json.put(TYPE_META_KEY, types);
            }
        } catch (JSONException e) {
            AdapterLog.w(TAG, "bundleToJson error: " + e.getMessage());
        }
        return json;
    }

    /**
     * Deserialize a JSON string back to a Bundle, restoring exact scalar,
     * array, and nested Bundle types.
     */
    public static Bundle jsonToBundle(String jsonStr) {
        Bundle bundle = new Bundle();
        if (jsonStr == null || jsonStr.isEmpty()) return bundle;
        try {
            JSONObject json = new JSONObject(jsonStr);
            String parcel = json.optString(PARCEL_KEY, null);
            if (parcel != null && !parcel.isEmpty()) {
                Bundle restored = unmarshalExtras(parcel);
                if (restored != null) {
                    return restored;
                }
            }
            return jsonObjectToBundle(json);
        } catch (JSONException e) {
            AdapterLog.w(TAG, "jsonToBundle error: " + e.getMessage());
            return bundle;
        }
    }

    private static Bundle jsonObjectToBundle(JSONObject json) throws JSONException {
        Bundle bundle = new Bundle();
        JSONObject types = json.optJSONObject(TYPE_META_KEY);
        Iterator<String> keys = json.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            if (TYPE_META_KEY.equals(key) || PARCEL_KEY.equals(key)) continue;
            Object raw = json.opt(key);
            if (raw == null || raw == JSONObject.NULL) continue;
            String tag = types != null ? types.optString(key, "") : "";
            switch (tag) {
                case "J":
                    bundle.putLong(key, json.getLong(key));
                    continue;
                case "F":
                    bundle.putFloat(key, (float) json.getDouble(key));
                    continue;
                case "S":
                    bundle.putShort(key, (short) json.getInt(key));
                    continue;
                case "B":
                    bundle.putByte(key, (byte) json.getInt(key));
                    continue;
                case "I[": {
                    JSONArray arr = json.getJSONArray(key);
                    int[] out = new int[arr.length()];
                    for (int i = 0; i < out.length; i++) out[i] = arr.getInt(i);
                    bundle.putIntArray(key, out);
                    continue;
                }
                case "J[": {
                    JSONArray arr = json.getJSONArray(key);
                    long[] out = new long[arr.length()];
                    for (int i = 0; i < out.length; i++) out[i] = arr.getLong(i);
                    bundle.putLongArray(key, out);
                    continue;
                }
                case "Z[": {
                    JSONArray arr = json.getJSONArray(key);
                    boolean[] out = new boolean[arr.length()];
                    for (int i = 0; i < out.length; i++) out[i] = arr.getBoolean(i);
                    bundle.putBooleanArray(key, out);
                    continue;
                }
                case "L[": {
                    JSONArray arr = json.getJSONArray(key);
                    String[] out = new String[arr.length()];
                    for (int i = 0; i < out.length; i++) {
                        out[i] = arr.isNull(i) ? null : arr.getString(i);
                    }
                    bundle.putStringArray(key, out);
                    continue;
                }
                case "Bundle":
                    if (raw instanceof JSONObject) {
                        bundle.putBundle(key, jsonObjectToBundle((JSONObject) raw));
                        continue;
                    }
                    break;
                default:
                    break;
            }
            if (raw instanceof Integer) {
                bundle.putInt(key, ((Integer) raw).intValue());
            } else if (raw instanceof Long) {
                bundle.putLong(key, ((Long) raw).longValue());
            } else if (raw instanceof Boolean) {
                bundle.putBoolean(key, ((Boolean) raw).booleanValue());
            } else if (raw instanceof Double) {
                bundle.putDouble(key, ((Double) raw).doubleValue());
            } else {
                bundle.putString(key, raw.toString());
            }
        }
        return bundle;
    }

    /**
     * Build an Android Intent from OH event callback data.
     */
    public static Intent ohEventToIntent(String ohAction, String extrasJson,
            String uri, int code) {
        String androidAction = ohEventToAndroid(ohAction);
        Intent intent = new Intent(androidAction);
        if (extrasJson != null && !extrasJson.isEmpty()) {
            intent.putExtras(jsonToBundle(extrasJson));
        }
        if (uri != null && !uri.isEmpty()) {
            intent.setData(Uri.parse(uri));
        }
        return intent;
    }
}
