/*
 * IntentWantConverter.java
 *
 * Bidirectional converter between Android Intent and OpenHarmony Want.
 *
 * Android Intent fields: action / category / data(URI) / extras(Bundle) / component(pkg/cls)
 * OH Want fields:        bundleName / abilityName / action / entities / parameters(json)
 */
package adapter.activity;

import android.app.ActivityThread;
import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.IIntentSender;
import android.content.Intent;
import android.content.IntentSender;
import android.net.Uri;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Parcel;
import android.os.Parcelable;
import adapter.core.AdapterLog;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

public class IntentWantConverter {

    private static final String TAG = "OH_IntentWantConverter";

    /**
     * Extracted key fields from Android Intent, ready for JNI layer to construct OH Want.
     */
    public static class WantParams {
        public String bundleName;     // Maps to OH Want.bundleName
        public String abilityName;    // Maps to OH Want.abilityName
        public String action;         // Maps to OH Want.action
        public String uri;            // Maps to OH Want.uri
        public String type;           // Intent MIME type -> OH Want.type (BMS skills uri.type match)
        public String[] entities;     // Intent categories -> OH Want.entities (may be null)
        public String extrasJson;     // Extras serialized as JSON, maps to OH Want.parameters
        /**
         * OH-facing top-level Want parameters as alternating key, value pairs
         * (string values), e.g. what an OH system ability reads from
         * want.parameters.  Kept apart from the app's extras, which travel
         * packed in android_extras_json.  May be null.
         */
        public String[] ohParams;
    }

    /**
     * Convert Android Intent to WantParams.
     *
     * Mapping rules:
     * - Intent.component.packageName  -> Want.bundleName
     * - Intent.component.className    -> Want.abilityName
     * - Intent.action                 -> Want.action (requires action mapping table)
     * - Intent.data (URI)             -> Want.uri
     * - Intent.extras (Bundle)        -> Want.parameters (JSON)
     */
    public static WantParams intentToWant(Intent intent) {
        return intentToWant(intent, true);
    }

    /** Target-only conversion without serializing extras (avoids wasted Parcel/D2 work). */
    public static WantParams intentToWantTargetOnly(Intent intent) {
        return intentToWant(intent, false);
    }

    private static WantParams intentToWant(Intent intent, boolean includeExtras) {
        WantParams params = new WantParams();

        // 1. Component mapping
        ComponentName component = intent.getComponent();
        if (component != null) {
            params.bundleName = mapPackageToBundleName(component.getPackageName());
            params.abilityName = mapClassToAbilityName(component.getClassName());
        }

        // 2. Action mapping (explicit table; an Android action with no OH
        //    equivalent yields null and the caller reports
        //    START_INTENT_NOT_RESOLVED instead of sending a fabricated action)
        params.type = intent.getType();
        params.action = mapAction(intent.getAction(), params.type);

        // 2b. Settings-family actions that OH exposes only as explicit abilities
        if (component == null && params.bundleName == null) {
            applyExplicitTarget(intent, params);
        }

        // Report [NO-EQUIV] only when neither ACTION_MAP (2) nor an explicit
        // OH target (2b) resolved the implicit Android action.
        if (params.action == null && params.bundleName == null
                && intent.getAction() != null && component == null) {
            AdapterLog.noEquiv(TAG, "Intent action " + intent.getAction()
                    + " has no OH Want action equivalent (implicit start will not resolve)");
        }

        // 2c. Categories -> entities
        params.entities = mapCategories(intent.getCategories());

        // 3. URI mapping
        Uri data = intent.getData();
        if (data != null && params.uri == null) {
            // An explicit OH target (2b) may already have set an OH entry uri.
            params.uri = data.toString();
        }

        // 4. Extras -> JSON
        if (includeExtras) {
            Bundle extras = intent.getExtras();
            if (extras != null) {
                params.extrasJson = bundleToJson(extras, params.bundleName);
            }
        }

        AdapterLog.d(TAG, "Intent -> Want: bundle=" + params.bundleName
                + ", ability=" + params.abilityName
                + ", action=" + params.action
                + ", type=" + params.type
                + ", entities=" + (params.entities == null ? 0 : params.entities.length));

        return params;
    }

    /**
     * Construct an Android Intent from OH callback parameters (reverse conversion).
     */
    public static Intent wantToIntent(String bundleName, String abilityName,
                                      String action, String uri, String paramsJson) {
        Intent intent = new Intent();

        // 1. Reverse component mapping
        if (bundleName != null && abilityName != null) {
            String packageName = mapBundleToPackageName(bundleName);
            String className = mapAbilityToClassName(abilityName);
            intent.setComponent(new ComponentName(packageName, className));
        }

        // 2. Reverse action mapping
        if (action != null) {
            intent.setAction(reverseMapAction(action));
        }

        // 3. URI
        if (uri != null) {
            intent.setData(Uri.parse(uri));
        }

        // 4. JSON -> Extras
        if (paramsJson != null) {
            Bundle extras = jsonToBundle(paramsJson);
            if (extras != null) {
                intent.putExtras(extras);
            }
        }

        return intent;
    }

    // ==================== Mapping Rules ====================

    /**
     * Android packageName -> OH bundleName mapping.
     * Phase 1: direct passthrough (configurable mapping table in later phases).
     */
    private static String mapPackageToBundleName(String packageName) {
        return packageName;
    }

    private static String mapBundleToPackageName(String bundleName) {
        return bundleName;
    }

    /**
     * Android Activity className <-> OH abilityName mapping.
     *
     * 2026-05-19: identity transform.  adapter's apk_installer registers
     * each AndroidManifest activity into OH BMS with its fully-qualified
     * Java class name (e.g., com.example.helloworld.SecondActivity);
     * OH AMS looks up abilities in BMS by that same name.  Earlier
     * implementations used the OH ArkUI naming convention
     * "{simpleName}Ability" which (a) drops the package prefix and (b)
     * appends an "Ability" suffix — mismatching BMS registration and
     * causing OH AMS to fall through to its StartAbilityByFreeInstall
     * path (ABMS796, error 2097152) when an App calls startActivity()
     * to a non-main activity.  Direct verification via
     *   bm dump -n com.example.helloworld | grep \"name\"
     * confirms BMS stores the full class name unchanged.
     *
     * Reverse path (mapAbilityToClassName) is also identity now — OH
     * never sends us a "{simpleName}Ability" form for Android apps, so
     * the previous "strip Ability suffix" branch was unreachable for
     * the adapter use case anyway.  Keeping both methods as a single-
     * line identity preserves call sites and makes the semantic obvious.
     */
    private static String mapClassToAbilityName(String className) {
        return className;
    }

    private static String mapAbilityToClassName(String abilityName) {
        return abilityName;
    }

    /**
     * Public API: convert OH abilityName to Android className.
     * Used by reverse callback bridges (e.g., AppSchedulerBridge) when
     * OH system launches an ability and we need the Android Activity class name.
     */
    public static String abilityNameToClassName(String abilityName) {
        return mapAbilityToClassName(abilityName);
    }

    /**
     * Public API: convert OH abilityName to fully-qualified Android className.
     * @param packageName Android package name (used as prefix if className is simple)
     * @param abilityName OH ability name
     */
    public static String abilityNameToClassName(String packageName, String abilityName) {
        String simpleName = mapAbilityToClassName(abilityName);
        if (simpleName.contains(".")) {
            return simpleName;
        }
        return packageName + "." + simpleName;
    }

    /**
     * Parse a Want JSON string (from C++ Want::ToString()) and construct an Android Intent.
     * JSON format: {"bundleName":"...","abilityName":"...","action":"...","uri":"...","params":{...}}
     */
    public static Intent wantJsonToIntent(String wantJson) {
        Intent intent = new Intent();
        if (wantJson == null || wantJson.isEmpty()) {
            return intent;
        }
        try {
            org.json.JSONObject json = new org.json.JSONObject(wantJson);
            String bundleName = json.optString("bundleName", null);
            String abilityName = json.optString("abilityName", null);

            if (bundleName == null) {
                // Try nested element format from Want::ToString()
                org.json.JSONObject element = json.optJSONObject("element");
                if (element != null) {
                    bundleName = element.optString("bundleName", null);
                    abilityName = element.optString("abilityName", null);
                }
            }

            if (bundleName != null && abilityName != null) {
                String packageName = mapBundleToPackageName(bundleName);
                String className = mapAbilityToClassName(abilityName);
                intent.setComponent(new ComponentName(packageName, className));
            }

            String action = json.optString("action", null);
            if (action != null) {
                intent.setAction(reverseMapAction(action));
            }

            String uri = json.optString("uri", null);
            if (uri != null && !uri.isEmpty()) {
                intent.setData(Uri.parse(uri));
            }

            String paramsJson = json.optString("params", null);
            if (paramsJson == null) {
                paramsJson = json.optString("android_extras_json", null);
            }
            if (paramsJson != null) {
                Bundle extras = jsonToBundle(paramsJson);
                if (extras != null) {
                    intent.putExtras(extras);
                }
            }
        } catch (org.json.JSONException e) {
            AdapterLog.w(TAG, "Failed to parse Want JSON: " + e.getMessage());
        }
        return intent;
    }

    // ---- Android action -> OH Want action (explicit table) ----
    //
    // Only OH public Want action constants appear on the right-hand side
    // (ability_base want/include/action.h + ohos.want.action.* used by the
    // system HAPs' skills).  An Android action absent from this table maps to
    // null: the start is then reported as START_INTENT_NOT_RESOLVED by the
    // caller, which is what an Android device does when nothing resolves it.
    private static final Map<String, String> ACTION_MAP = new HashMap<>();
    private static final Map<String, String> REVERSE_ACTION_MAP = new HashMap<>();
    private static final String OH_PHOTO_PICKER = "ohos.want.action.photoPicker";
    private static final String OH_OPEN_FILE = "ohos.want.action.OPEN_FILE";
    private static final String OH_SETTINGS_BUNDLE = "com.ohos.settings";
    private static final String OH_SETTINGS_APP_INFO_URI = "application_info_entry";

    private static void map(String android, String oh) {
        ACTION_MAP.put(android, oh);
        if (!REVERSE_ACTION_MAP.containsKey(oh)) REVERSE_ACTION_MAP.put(oh, android);
    }

    static {
        map(Intent.ACTION_MAIN, "ohos.want.action.home");
        map(Intent.ACTION_VIEW, "ohos.want.action.viewData");
        map(Intent.ACTION_SEND, "ohos.want.action.sendData");
        map(Intent.ACTION_SEND_MULTIPLE, "ohos.want.action.sendMultipleData");
        map(Intent.ACTION_EDIT, "ohos.want.action.editData");
        map(Intent.ACTION_DIAL, "ohos.want.action.dial");
        map(Intent.ACTION_CALL, "ohos.want.action.dial");
        map(Intent.ACTION_SENDTO, "ohos.want.action.sendSms");
        map(Intent.ACTION_SEARCH, "ohos.want.action.search");
        map(Intent.ACTION_WEB_SEARCH, "ohos.want.action.search");
        map(Intent.ACTION_CREATE_DOCUMENT, "ohos.want.action.CREATE_FILE");
        map(Intent.ACTION_OPEN_DOCUMENT, OH_OPEN_FILE);
        // Camera family (android.provider.MediaStore constants, spelled out to
        // keep this class free of a provider dependency)
        map("android.media.action.STILL_IMAGE_CAMERA", "ohos.want.action.imageCapture");
        map("android.media.action.STILL_IMAGE_CAMERA_SECURE", "ohos.want.action.imageCapture");
        map("android.media.action.IMAGE_CAPTURE", "ohos.want.action.imageCapture");
        map("android.media.action.IMAGE_CAPTURE_SECURE", "ohos.want.action.imageCapture");
        map("android.media.action.VIDEO_CAMERA", "ohos.want.action.videoCapture");
        map("android.media.action.VIDEO_CAPTURE", "ohos.want.action.videoCapture");
        // Alarm family (android.provider.AlarmClock)
        map("android.intent.action.SET_ALARM", "ohos.want.action.setAlarm");
        map("android.intent.action.SHOW_ALARMS", "ohos.want.action.showAlarms");
        map("android.intent.action.SNOOZE_ALARM", "ohos.want.action.snoozeAlarm");
        map("android.intent.action.DISMISS_ALARM", "ohos.want.action.dismissAlarm");
        map("android.intent.action.DISMISS_TIMER", "ohos.want.action.dismissTimer");
        // Settings family (android.provider.Settings)
        map("android.settings.APPLICATION_DETAILS_SETTINGS", "action.settings.app.info");
        map("android.settings.WIRELESS_SETTINGS", "ohos.settings.wireless");
        map("android.settings.WIFI_SETTINGS", "ohos.settings.wireless");
        map("android.settings.MANAGE_APPLICATIONS_SETTINGS", "ohos.settings.manage.applications");
    }

    /**
     * Android Action -> OH Action.  {@code null} when Android has no action or
     * when the action has no OH equivalent.  PICK / GET_CONTENT depend on the
     * MIME type: image/video go to the photo picker, everything else to the
     * file picker.
     */
    private static String mapAction(String androidAction, String mimeType) {
        if (androidAction == null) return null;
        if (Intent.ACTION_PICK.equals(androidAction) || Intent.ACTION_GET_CONTENT.equals(androidAction)) {
            if (mimeType != null && (mimeType.startsWith("image/") || mimeType.startsWith("video/"))) {
                return OH_PHOTO_PICKER;
            }
            return Intent.ACTION_PICK.equals(androidAction) ? OH_PHOTO_PICKER : OH_OPEN_FILE;
        }
        return ACTION_MAP.get(androidAction);
    }

    /**
     * Settings actions that OH exposes only as explicit abilities (there is no
     * "open settings home" implicit action on OH).  APPLICATION_DETAILS_SETTINGS
     * carries the target as a "package:" data URI; OH's AppInfoAbility takes a
     * bundleName parameter, and our install convention keeps Android packageName
     * == OH bundleName.
     */
    private static void applyExplicitTarget(Intent intent, WantParams params) {
        String a = intent.getAction();
        if (a == null) return;
        if ("android.settings.SETTINGS".equals(a)) {
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
        } else if ("android.settings.APPLICATION_DETAILS_SETTINGS".equals(a)) {
            // OH Settings has no per-app ability: MainAbility routes the
            // uri "application_info_entry" (its declared skill) to the app
            // detail page, which takes the package from want.parameters
            // pushParams (PushParam.config), else settingsParamBundleName.
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = OH_SETTINGS_BUNDLE + ".MainAbility";
            params.action = null;
            params.uri = OH_SETTINGS_APP_INFO_URI;
            Uri data = intent.getData();
            if (data != null && "package".equals(data.getScheme())) {
                String bundle = mapPackageToBundleName(data.getSchemeSpecificPart());
                params.ohParams = new String[] {
                        "pushParams", bundle,
                        "settingsParamBundleName", bundle };
            } else {
                AdapterLog.w(TAG, "APPLICATION_DETAILS_SETTINGS without package: uri "
                        + data + " -> Settings app list");
            }
        } else if (Intent.ACTION_VIEW.equals(a) && intent.getPackage() == null) {
            // OH stock browser (ohos.samples.browser1/MainAbility) declares only
            // action.system.home in its skills, so implicit ohos.want.action.viewData
            // queries miss it and throw ActivityNotFoundException on web links (RC-25).
            Uri data = intent.getData();
            String scheme = data != null ? data.getScheme() : null;
            if (scheme != null && ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))) {
                params.bundleName = "ohos.samples.browser1";
                params.abilityName = "MainAbility";
                params.action = null;
                params.uri = data.toString();
            }
        } else if (Intent.ACTION_OPEN_DOCUMENT.equals(a) || Intent.ACTION_CREATE_DOCUMENT.equals(a)) {
            // OH system FilePicker (com.ohos.filepicker/MainAbility) declares
            // ohos.want.action.OPEN_FILE and ohos.want.action.CREATE_FILE.
            params.bundleName = "com.ohos.filepicker";
            params.abilityName = "MainAbility";
        } else if ("android.settings.MANAGE_DEFAULT_APPS_SETTINGS".equals(a)
                || "android.settings.MANAGE_APPLICATIONS_SETTINGS".equals(a)
                || "android.settings.MANAGE_ALL_APPLICATIONS_SETTINGS".equals(a)
                || "android.settings.APP_NOTIFICATION_SETTINGS".equals(a)
                || "android.settings.ACTION_MANAGE_OVERLAY_PERMISSION".equals(a)
                || "android.settings.LOCATION_SOURCE_SETTINGS".equals(a)
                || "android.settings.BLUETOOTH_SETTINGS".equals(a)
                || "android.settings.PRIVACY_SETTINGS".equals(a)
                || "android.settings.SECURITY_SETTINGS".equals(a)
                || "android.settings.APPLICATION_SETTINGS".equals(a)
                || "android.settings.DISPLAY_SETTINGS".equals(a)
                || "android.settings.DATE_SETTINGS".equals(a)
                || "android.settings.SOUND_SETTINGS".equals(a)
                || "android.settings.CHANNEL_NOTIFICATION_SETTINGS".equals(a)
                || "android.settings.IGNORE_BATTERY_OPTIMIZATION_SETTINGS".equals(a)
                || "android.settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS".equals(a)
                || "android.settings.ACCESSIBILITY_SETTINGS".equals(a)
                || "android.settings.ADD_ACCOUNT_SETTINGS".equals(a)
                || "android.settings.SYNC_SETTINGS".equals(a)) {
            // r5i/r5k: OH Settings exposes MainAbility explicitly without Android
            // settings sub-page implicit skills (prevents ActivityNotFoundException
            // on Whoscall, The Weather Channel & Android onboarding settings intents).
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
        } else if ("android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS".equals(a)
                || "android.settings.action.MANAGE_OVERLAY_PERMISSION".equals(a)
                || "android.settings.action.MANAGE_WRITE_SETTINGS".equals(a)
                || "android.settings.MANAGE_APP_ALL_FILES_ACCESS_PERMISSION".equals(a)
                || "android.settings.REQUEST_SCHEDULE_EXACT_ALARM".equals(a)
                || "android.settings.APP_LOCALE_SETTINGS".equals(a)
                || "android.settings.MANAGE_UNKNOWN_APP_SOURCES".equals(a)
                || "android.settings.APP_NOTIFICATION_BUBBLE_SETTINGS".equals(a)) {
            // r6f: per-app special-access settings actions (also fixes the two real
            // AOSP constant values where r5i/r5k had ACTION_* spellings:
            // REQUEST_IGNORE_BATTERY_OPTIMIZATIONS and action.MANAGE_OVERLAY_PERMISSION).
            // When the Intent carries a package:<pkg> URI, route to OH Settings'
            // application_info_entry with pushParams/settingsParamBundleName so the
            // user lands on the app's settings page instead of crashing with
            // ActivityNotFoundException (Godot v3, Fossify File Manager, Jigsaw,
            // Battery Monitor, Noice exact-alarm prompt, Minimal Calendar Widget).
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
            Uri data = intent.getData();
            if (data != null && "package".equals(data.getScheme())) {
                params.uri = OH_SETTINGS_APP_INFO_URI;
                String pkg = data.getSchemeSpecificPart();
                if (pkg != null && !pkg.isEmpty()) {
                    String bundle = mapPackageToBundleName(pkg);
                    params.ohParams = new String[] {
                            "pushParams", bundle,
                            "settingsParamBundleName", bundle };
                }
            }
        } else if ("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS".equals(a)
                || "android.settings.NOTIFICATION_POLICY_ACCESS_SETTINGS".equals(a)
                || "android.settings.ALL_APPS_NOTIFICATION_SETTINGS".equals(a)) {
            // r6f: notification-access settings -> OH Settings notification entry.
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
            params.uri = "systemui_notification_settings";
        } else if ("android.settings.REGIONAL_PREFERENCES_SETTINGS".equals(a)
                || "android.settings.LOCALE_SETTINGS".equals(a)
                || "android.settings.INPUT_METHOD_SETTINGS".equals(a)
                || "android.settings.APPLICATION_DEVELOPMENT_SETTINGS".equals(a)) {
            // r6f: locale / regional / input / dev settings -> OH Settings system entry.
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
            params.uri = "system_and_updates";
        } else if ("android.settings.USAGE_ACCESS_SETTINGS".equals(a)) {
            // r6f: usage-access settings -> OH Settings privacy entry.
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
            params.uri = "privacy_settings";
        } else if ("android.settings.VPN_SETTINGS".equals(a)
                || "android.settings.AIRPLANE_MODE_SETTINGS".equals(a)
                || "android.settings.DATA_ROAMING_SETTINGS".equals(a)
                || "android.settings.NETWORK_OPERATOR_SETTINGS".equals(a)) {
            // r6f: network settings -> OH Settings network_settings entry.
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
            params.uri = "network_settings";
        } else if ("android.settings.DEVICE_INFO_SETTINGS".equals(a)) {
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
            params.uri = "about_device";
        } else if ("android.settings.BIOMETRIC_ENROLL".equals(a)) {
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
            params.uri = "biometrics_and_password_settings";
        } else if ("android.settings.MANAGE_ALL_FILES_ACCESS_PERMISSION".equals(a)
                || "android.intent.action.POWER_USAGE_SUMMARY".equals(a)
                || "android.settings.BATTERY_SAVER_SETTINGS".equals(a)
                || "android.settings.INTERNAL_STORAGE_SETTINGS".equals(a)
                || "android.settings.NFC_SETTINGS".equals(a)
                || "android.settings.HOME_SETTINGS".equals(a)
                || "android.settings.ZEN_MODE_PRIORITY_SETTINGS".equals(a)) {
            // r6f: global special-access & system settings -> OH Settings MainAbility
            // (eliminates fatal ActivityNotFoundException on Godot v3, Fossify File
            // Manager, Jigsaw, and Battery Monitor).
            params.bundleName = OH_SETTINGS_BUNDLE;
            params.abilityName = "com.ohos.settings.MainAbility";
            params.action = null;
        }
    }

    /**
     * Android categories -> OH entities.  CATEGORY_DEFAULT and CATEGORY_LAUNCHER
     * are deliberately not mapped: OH implicit matching treats an empty
     * entities list as "any", and entity.system.default would exclude HAPs
     * whose skills declare only an action (the camera does).
     */
    private static String[] mapCategories(Set<String> categories) {
        if (categories == null || categories.isEmpty()) return null;
        List<String> out = new ArrayList<>();
        for (String c : categories) {
            if (Intent.CATEGORY_BROWSABLE.equals(c)) {
                out.add("entity.system.browsable");
            } else if (Intent.CATEGORY_HOME.equals(c)) {
                out.add("entity.system.home");
            } else if (!Intent.CATEGORY_DEFAULT.equals(c) && !Intent.CATEGORY_LAUNCHER.equals(c)) {
                AdapterLog.d(TAG, "category " + c + " not mapped to an OH entity");
            }
        }
        return out.isEmpty() ? null : out.toArray(new String[0]);
    }

    private static String mergeJson(String json, String key, String value) {
        try {
            JSONObject o = (json == null || json.isEmpty()) ? new JSONObject() : new JSONObject(json);
            o.put(key, value);
            return o.toString();
        } catch (JSONException e) {
            AdapterLog.w(TAG, "mergeJson failed for " + key + ": " + e);
            return json;
        }
    }

    private static String reverseMapAction(String ohAction) {
        if (ohAction == null) return null;
        String a = REVERSE_ACTION_MAP.get(ohAction);
        return a != null ? a : ohAction;
    }

    // ==================== Serialization Utilities ====================

    /** Reserved key carrying the losslessly encoded extras. */
    private static final String PARCEL_KEY = "__oh_extras_parcel";

    /** Reserved key carrying opaque creator-owned PendingIntent / local binder tokens (r4y). */
    private static final String PENDING_INTENT_KEY = "__oh_pending_intents";
    private static final int MAX_EXTRACT_DEPTH = 8;

    /** Base64 payload above this size is dropped rather than pushed into a Want. */
    private static final int PARCEL_MAX_CHARS = 512 * 1024;

    /**
     * Encode the whole Bundle through Parcel so it survives the round trip.
     *
     * The per-field JSON below can only carry five scalar types; everything else
     * (Parcelable, Serializable, nested Bundle, arrays) used to reach the other
     * side as its toString(), which makes getParcelableExtra() return null there.
     * Returns null when the extras cannot be marshalled -- a Bundle holding an
     * IBinder or a ParcelFileDescriptor cannot -- and the JSON path then stands on
     * its own exactly as before.
     */
    private static String marshalExtras(Bundle bundle) {
        Parcel p = null;
        try {
            p = Parcel.obtain();
            p.writeBundle(bundle);
            byte[] data = p.marshall();
            String encoded = android.util.Base64.encodeToString(
                    data, android.util.Base64.NO_WRAP);
            if (encoded.length() > PARCEL_MAX_CHARS) {
                AdapterLog.w(TAG, "[EXTRA-PARCEL] skipped, " + encoded.length()
                        + " chars exceeds limit " + PARCEL_MAX_CHARS);
                return null;
            }
            return encoded;
        } catch (Throwable t) {
            // Live binder objects and fds are the expected failures here.
            AdapterLog.w(TAG, "[EXTRA-PARCEL] marshall failed, JSON only: " + t);
            return null;
        } finally {
            if (p != null) p.recycle();
        }
    }

    /**
     * Rebuild the Bundle written by {@link #marshalExtras}.
     *
     * The class loader matters: this code runs in the boot classpath, whose loader
     * cannot see the app's own Parcelable classes, so readBundle() would fail with
     * ClassNotFound unless the application loader is installed first.
     */
    private static Bundle unmarshalExtras(String encoded) {
        Parcel p = null;
        try {
            byte[] data = android.util.Base64.decode(encoded, android.util.Base64.NO_WRAP);
            p = Parcel.obtain();
            p.unmarshall(data, 0, data.length);
            p.setDataPosition(0);
            ClassLoader cl = null;
            try {
                android.app.Application app =
                        android.app.ActivityThread.currentApplication();
                if (app != null) cl = app.getClassLoader();
            } catch (Throwable ignored) {
                // Fall through to the context loader.
            }
            if (cl == null) cl = Thread.currentThread().getContextClassLoader();
            Bundle b = p.readBundle(cl);
            if (b != null) b.setClassLoader(cl);
            return b;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "[EXTRA-PARCEL] unmarshall failed, falling back to JSON: " + t);
            return null;
        } finally {
            if (p != null) p.recycle();
        }
    }

    private static IIntentSender extractIntentSenderTarget(IntentSender is) {
        if (is == null) return null;
        try {
            java.lang.reflect.Method m = IntentSender.class.getMethod("getTarget");
            Object res = m.invoke(is);
            return (res instanceof IIntentSender) ? (IIntentSender) res : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static boolean canParcelMarshallValue(Object value) {
        Parcel p = null;
        try {
            p = Parcel.obtain();
            p.writeValue(value);
            p.marshall();
            return true;
        } catch (Throwable t) {
            return false;
        } finally {
            if (p != null) p.recycle();
        }
    }

    private static Bundle extractBinderExtras(Bundle src, String destBundleName,
            boolean sameProcess, List<String> path, JSONArray outTokens, int depth)
            throws JSONException {
        if (src == null || depth > MAX_EXTRACT_DEPTH) return src;
        Bundle copy = new Bundle(src);
        Set<String> keys = new java.util.LinkedHashSet<>(copy.keySet());
        for (String key : keys) {
            Object value = copy.get(key);
            if (value == null) continue;
            if (value instanceof PendingIntent) {
                IIntentSender target = ((PendingIntent) value).getTarget();
                String tok = PendingIntentController.getInstance()
                        .mintWantToken(target, destBundleName);
                if (tok != null) {
                    copy.remove(key);
                    outTokens.put(makeTokenEntry(path, key, "pi", tok));
                }
            } else if (value instanceof IntentSender) {
                IIntentSender target = extractIntentSenderTarget((IntentSender) value);
                String tok = PendingIntentController.getInstance()
                        .mintWantToken(target, destBundleName);
                if (tok != null) {
                    copy.remove(key);
                    outTokens.put(makeTokenEntry(path, key, "is", tok));
                }
            } else if (value instanceof Bundle) {
                List<String> childPath = new ArrayList<>(path);
                childPath.add(key);
                int before = outTokens.length();
                Bundle sanitizedChild = extractBinderExtras((Bundle) value, destBundleName,
                        sameProcess, childPath, outTokens, depth + 1);
                if (outTokens.length() > before) {
                    copy.putBundle(key, sanitizedChild);
                }
            } else if (sameProcess && !(value instanceof String) && !(value instanceof Integer)
                    && !(value instanceof Long) && !(value instanceof Boolean)
                    && !(value instanceof Double) && !canParcelMarshallValue(value)) {
                String tok = PendingIntentController.getInstance()
                        .mintLocalExtraToken(value, destBundleName);
                if (tok != null) {
                    copy.remove(key);
                    outTokens.put(makeTokenEntry(path, key, "loc", tok));
                }
            }
        }
        return copy;
    }

    private static JSONObject makeTokenEntry(List<String> parentPath, String key,
            String kind, String token) throws JSONException {
        JSONArray p = new JSONArray();
        for (String seg : parentPath) p.put(seg);
        p.put(key);
        JSONObject obj = new JSONObject();
        obj.put("p", p);
        obj.put("k", kind);
        obj.put("t", token);
        return obj;
    }

    private static void restorePendingIntents(JSONObject json, Bundle target) {
        JSONArray arr = json.optJSONArray(PENDING_INTENT_KEY);
        if (arr == null || arr.length() == 0) return;
        PendingIntentController pic = PendingIntentController.getInstance();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject entry = arr.optJSONObject(i);
            if (entry == null) continue;
            JSONArray path = entry.optJSONArray("p");
            String kind = entry.optString("k", "");
            String tok = entry.optString("t", "");
            if (path == null || path.length() == 0 || path.length() > MAX_EXTRACT_DEPTH + 1
                    || tok.isEmpty()) {
                continue;
            }
            Object restored = null;
            if ("pi".equals(kind) || "is".equals(kind)) {
                PendingIntentController.PendingIntentRecord rec = pic.redeemWantToken(tok);
                if (rec != null) {
                    PendingIntent pi = new PendingIntent(rec);
                    restored = "is".equals(kind) ? pi.getIntentSender() : pi;
                }
            } else if ("loc".equals(kind)) {
                restored = pic.redeemLocalExtraToken(tok);
            }
            if (restored == null) continue;
            Bundle cur = target;
            boolean ok = true;
            for (int d = 0; d < path.length() - 1; d++) {
                String seg = path.optString(d, null);
                if (seg == null) {
                    ok = false;
                    break;
                }
                Bundle next = cur.getBundle(seg);
                if (next == null) {
                    next = new Bundle();
                    cur.putBundle(seg, next);
                }
                cur = next;
            }
            if (!ok) continue;
            String leaf = path.optString(path.length() - 1, null);
            if (leaf == null) continue;
            if (restored instanceof Parcelable) {
                cur.putParcelable(leaf, (Parcelable) restored);
            } else if (restored instanceof IBinder) {
                cur.putBinder(leaf, (IBinder) restored);
            }
        }
    }

    private static String bundleToJson(Bundle bundle) {
        return bundleToJson(bundle, null);
    }

    private static String bundleToJson(Bundle bundle, String destBundleName) {
        JSONObject json = new JSONObject();
        try {
            Bundle effective = bundle;
            String parcel = marshalExtras(bundle);
            if (parcel == null && destBundleName != null && !destBundleName.isEmpty()) {
                String ownPkg = null;
                try {
                    ownPkg = ActivityThread.currentPackageName();
                } catch (Throwable ignored) { }
                boolean sameProcess = ownPkg != null && ownPkg.equals(destBundleName);
                JSONArray extracted = new JSONArray();
                Bundle sanitized = extractBinderExtras(bundle, destBundleName, sameProcess,
                        new ArrayList<>(), extracted, 0);
                if (extracted.length() > 0) {
                    json.put(PENDING_INTENT_KEY, extracted);
                    effective = sanitized;
                    parcel = marshalExtras(sanitized);
                    AdapterLog.i(TAG, "[EXTRA-PARCEL] preserved " + extracted.length()
                            + " binder/PendingIntent extra(s) for " + destBundleName
                            + " parcelOk=" + (parcel != null));
                }
            }
            if (parcel != null) json.put(PARCEL_KEY, parcel);
            Set<String> keys = effective.keySet();
            for (String key : keys) {
                Object value = effective.get(key);
                if (value instanceof String) {
                    json.put(key, (String) value);
                } else if (value instanceof Integer) {
                    json.put(key, (int) value);
                } else if (value instanceof Long) {
                    json.put(key, (long) value);
                } else if (value instanceof Boolean) {
                    json.put(key, (boolean) value);
                } else if (value instanceof Double) {
                    json.put(key, (double) value);
                } else if (value != null) {
                    // Not one of the five scalar types: it survives only as its
                    // toString().  The parcelled copy written above is what keeps
                    // such values intact for receivers that unpack it.
                    json.put(key, value.toString());
                }
            }
        } catch (JSONException e) {
            AdapterLog.e(TAG, "Failed to convert Bundle to JSON", e);
        }
        return json.toString();
    }

    /**
     * Decode the extras blob the JNI side stores under "android_extras_json".
     *
     * The whole Android extras Bundle travels as ONE Want parameter
     * (oh_ability_manager_client.cpp:146-148), so any receiver that walks the Want
     * parameters key by key ends up with a String named "android_extras_json" and
     * none of the app's own keys -- which is how the detail page's
     * getLongExtra("group_id", 0) returned 0.  Exposed so the launch path can
     * unpack it without growing a third copy of this logic.
     */
    public static String encodeExtrasJson(Bundle bundle) {
        if (bundle == null) return null;
        return bundleToJson(bundle, null);
    }

    public static String encodeExtrasJsonForTarget(Bundle bundle, String destBundleName) {
        if (bundle == null) return null;
        return bundleToJson(bundle, destBundleName);
    }

    public static Bundle decodeExtrasJson(String jsonStr) {
        return jsonToBundle(jsonStr);
    }

    private static Bundle jsonToBundle(String jsonStr) {
        Bundle bundle = new Bundle();
        try {
            JSONObject json = new JSONObject(jsonStr);
            String parcel = json.optString(PARCEL_KEY, null);
            Bundle result = null;
            if (parcel != null && parcel.length() > 0) {
                result = unmarshalExtras(parcel);
            }
            if (result == null) {
                result = bundle;
                java.util.Iterator<String> keys = json.keys();
                while (keys.hasNext()) {
                    String key = keys.next();
                    if (PARCEL_KEY.equals(key) || PENDING_INTENT_KEY.equals(key)) continue;
                    Object value = json.get(key);
                    // JSON does not preserve the numeric width: a long that fits in an
                    // int comes back as Integer, and Bundle.getLong() on an Integer
                    // returns the default instead of coercing -- which is how a group
                    // id can arrive as 0.  Log what each key is restored as.
                    if (value instanceof String) {
                        result.putString(key, (String) value);
                    } else if (value instanceof Integer) {
                        result.putInt(key, (int) value);
                    } else if (value instanceof Long) {
                        result.putLong(key, (long) value);
                    } else if (value instanceof Boolean) {
                        result.putBoolean(key, (boolean) value);
                    } else if (value instanceof Double) {
                        result.putDouble(key, (double) value);
                    }
                }
            }
            restorePendingIntents(json, result);
            return result;
        } catch (JSONException e) {
            AdapterLog.e(TAG, "Failed to convert JSON to Bundle", e);
            return null;
        }
    }
}
