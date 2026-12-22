/*
 * appops_op_map.h
 *
 * Pure C++17 Android AppOp <-> Android permission <-> OpenHarmony permission
 * mapping and gating logic for the native Tier-A "appops" service.
 *
 * Kept header-only with zero AOSP/OH header dependencies so both
 * AppOpsServiceAdapter (device) and host C++ unit/mutation tests execute the
 * exact same gating code.
 *
 * Parity with:
 *   - frameworks/base/core/java/android/app/AppOpsManager.java (sAppOpInfos)
 *   - adapter.packagemanager.PermissionMapper.mapToOHAll
 *   - adapter.appops.AppOpsManagerAdapter.gate (No-Stub fail-closed rule:
 *     GRANTED -> MODE_ALLOWED, DENIED -> MODE_IGNORED, token unknown/error ->
 *     MODE_ERRORED; ops without a backing permission -> MODE_ALLOWED).
 */
#ifndef ADAPTER_APPOPS_APPOPS_OP_MAP_H
#define ADAPTER_APPOPS_APPOPS_OP_MAP_H

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace adapter {
namespace appops {

constexpr int32_t kAppOpNone = -1;
constexpr int32_t kModeAllowed = 0;
constexpr int32_t kModeIgnored = 1;
constexpr int32_t kModeErrored = 2;

// Map an Android AppOp code to its backing Android permission, or nullptr when
// the op has no Android permission gate (e.g. OP_PLAY_AUDIO=28,
// OP_TAKE_AUDIO_FOCUS=32, OP_AUDIO_*_VOLUME=33..39/64, OP_MUTE_MICROPHONE=44).
inline const char* AndroidPermissionForOp(int32_t code) {
    switch (code) {
        case 0:   return "android.permission.ACCESS_COARSE_LOCATION";
        case 1:   return "android.permission.ACCESS_FINE_LOCATION";
        case 3:   return "android.permission.VIBRATE";
        case 4:   return "android.permission.READ_CONTACTS";
        case 5:   return "android.permission.WRITE_CONTACTS";
        case 6:   return "android.permission.READ_CALL_LOG";
        case 7:   return "android.permission.WRITE_CALL_LOG";
        case 8:   return "android.permission.READ_CALENDAR";
        case 9:   return "android.permission.WRITE_CALENDAR";
        case 10:  return "android.permission.ACCESS_WIFI_STATE";
        case 11:  return "android.permission.POST_NOTIFICATIONS";
        case 13:  return "android.permission.CALL_PHONE";
        case 14:  return "android.permission.READ_SMS";
        case 16:  return "android.permission.RECEIVE_SMS";
        case 17:  return "android.permission.RECEIVE_EMERGENCY_BROADCAST";
        case 18:  return "android.permission.RECEIVE_MMS";
        case 19:  return "android.permission.RECEIVE_WAP_PUSH";
        case 20:  return "android.permission.SEND_SMS";
        case 21:  return "android.permission.READ_SMS";
        case 23:  return "android.permission.WRITE_SETTINGS";
        case 24:  return "android.permission.SYSTEM_ALERT_WINDOW";
        case 25:  return "android.permission.ACCESS_NOTIFICATIONS";
        case 26:  return "android.permission.CAMERA";
        case 27:  return "android.permission.RECORD_AUDIO";
        case 40:  return "android.permission.WAKE_LOCK";
        case 43:  return "android.permission.PACKAGE_USAGE_STATS";
        case 51:  return "android.permission.READ_PHONE_STATE";
        case 52:  return "android.permission.ADD_VOICEMAIL";
        case 53:  return "android.permission.USE_SIP";
        case 54:  return "android.permission.PROCESS_OUTGOING_CALLS";
        case 55:  return "android.permission.USE_FINGERPRINT";
        case 56:  return "android.permission.BODY_SENSORS";
        case 57:  return "android.permission.READ_CELL_BROADCASTS";
        case 59:  return "android.permission.READ_EXTERNAL_STORAGE";
        case 60:  return "android.permission.WRITE_EXTERNAL_STORAGE";
        case 61:  return "android.permission.TURN_SCREEN_ON";
        case 62:  return "android.permission.GET_ACCOUNTS";
        case 65:  return "android.permission.READ_PHONE_NUMBERS";
        case 66:  return "android.permission.REQUEST_INSTALL_PACKAGES";
        case 68:  return "android.permission.INSTANT_APP_FOREGROUND_SERVICE";
        case 69:  return "android.permission.ANSWER_PHONE_CALLS";
        case 71:  return "android.permission.CHANGE_WIFI_STATE";
        case 72:  return "android.permission.REQUEST_DELETE_PACKAGES";
        case 73:  return "android.permission.BIND_ACCESSIBILITY_SERVICE";
        case 74:  return "android.permission.ACCEPT_HANDOVER";
        case 75:  return "android.permission.MANAGE_IPSEC_TUNNELS";
        case 76:  return "android.permission.FOREGROUND_SERVICE";
        case 77:  return "android.permission.BLUETOOTH_SCAN";
        case 78:  return "android.permission.USE_BIOMETRIC";
        case 79:  return "android.permission.ACTIVITY_RECOGNITION";
        case 80:  return "android.permission.SMS_FINANCIAL_TRANSACTIONS";
        case 81:  return "android.permission.READ_MEDIA_AUDIO";
        case 83:  return "android.permission.READ_MEDIA_VIDEO";
        case 85:  return "android.permission.READ_MEDIA_IMAGES";
        case 90:  return "android.permission.ACCESS_MEDIA_LOCATION";
        case 92:  return "android.permission.MANAGE_EXTERNAL_STORAGE";
        case 93:  return "android.permission.INTERACT_ACROSS_PROFILES";
        case 95:  return "android.permission.LOADER_USAGE_STATS";
        case 103: return "android.permission.MANAGE_ONGOING_CALLS";
        case 105: return "android.permission.USE_ICC_AUTH_WITH_DEVICE_IDENTIFIER";
        case 107: return "android.permission.SCHEDULE_EXACT_ALARM";
        case 110: return "android.permission.MANAGE_MEDIA";
        case 111: return "android.permission.BLUETOOTH_CONNECT";
        case 112: return "android.permission.UWB_RANGING";
        case 114: return "android.permission.BLUETOOTH_ADVERTISE";
        case 116: return "android.permission.NEARBY_WIFI_DEVICES";
        case 123: return "android.permission.READ_MEDIA_VISUAL_USER_SELECTED";
        case 127: return "android.permission.FOREGROUND_SERVICE_SPECIAL_USE";
        case 131: return "android.permission.CAPTURE_CONSENTLESS_BUGREPORT_ON_USERDEBUG_BUILD";
        case 133: return "android.permission.USE_FULL_SCREEN_INTENT";
        case 136: return "android.permission.RECEIVE_SANDBOX_TRIGGER_AUDIO";
        case 139: return "android.permission.MEDIA_ROUTING_CONTROL";
        case 143: return "android.permission.READ_SYSTEM_GRAMMATICAL_GENDER";
        case 147: return "android.permission.LOCATION_BYPASS";
        default:  return nullptr;
    }
}

// Mirror PermissionMapper.mapToOHAll(androidPerm).
inline std::vector<std::string> MapAndroidPermissionToOhAll(const std::string& androidPerm) {
    if (androidPerm.empty()) return {};

    // Multi-OH-permission mapping (legacy READ_EXTERNAL_STORAGE requires BOTH).
    if (androidPerm == "android.permission.READ_EXTERNAL_STORAGE") {
        return {"ohos.permission.READ_IMAGEVIDEO", "ohos.permission.READ_AUDIO"};
    }

    struct Mapping {
        const char* android;
        const char* oh;
    };
    static constexpr Mapping kMap[] = {
        {"android.permission.INTERNET",                       "ohos.permission.INTERNET"},
        {"android.permission.ACCESS_NETWORK_STATE",           "ohos.permission.GET_NETWORK_INFO"},
        {"android.permission.ACCESS_WIFI_STATE",              "ohos.permission.GET_WIFI_INFO"},
        {"android.permission.CHANGE_WIFI_STATE",              "ohos.permission.SET_WIFI_INFO"},
        {"android.permission.CHANGE_NETWORK_STATE",           "ohos.permission.SET_NETWORK_INFO"},
        {"android.permission.CAMERA",                         "ohos.permission.CAMERA"},
        {"android.permission.RECORD_AUDIO",                   "ohos.permission.MICROPHONE"},
        {"android.permission.READ_MEDIA_IMAGES",              "ohos.permission.READ_IMAGEVIDEO"},
        {"android.permission.READ_MEDIA_VIDEO",               "ohos.permission.READ_IMAGEVIDEO"},
        {"android.permission.READ_MEDIA_AUDIO",               "ohos.permission.READ_AUDIO"},
        {"android.permission.READ_MEDIA_VISUAL_USER_SELECTED","ohos.permission.READ_IMAGEVIDEO"},
        {"android.permission.ACCESS_MEDIA_LOCATION",          "ohos.permission.MEDIA_LOCATION"},
        {"android.permission.WRITE_EXTERNAL_STORAGE",         "ohos.permission.WRITE_MEDIA"},
        {"android.permission.MANAGE_EXTERNAL_STORAGE",        "ohos.permission.FILE_ACCESS_MANAGER"},
        {"android.permission.ACCESS_FINE_LOCATION",           "ohos.permission.APPROXIMATELY_LOCATION"},
        {"android.permission.ACCESS_COARSE_LOCATION",         "ohos.permission.APPROXIMATELY_LOCATION"},
        {"android.permission.ACCESS_BACKGROUND_LOCATION",     "ohos.permission.LOCATION_IN_BACKGROUND"},
        {"android.permission.READ_CONTACTS",                  "ohos.permission.READ_CONTACTS"},
        {"android.permission.WRITE_CONTACTS",                 "ohos.permission.WRITE_CONTACTS"},
        {"android.permission.READ_PHONE_STATE",               "ohos.permission.GET_TELEPHONY_STATE"},
        {"android.permission.CALL_PHONE",                     "ohos.permission.PLACE_CALL"},
        {"android.permission.READ_CALL_LOG",                  "ohos.permission.READ_CALL_LOG"},
        {"android.permission.WRITE_CALL_LOG",                 "ohos.permission.WRITE_CALL_LOG"},
        {"android.permission.READ_PHONE_NUMBERS",             "ohos.permission.GET_TELEPHONY_STATE"},
        {"android.permission.SEND_SMS",                       "ohos.permission.SEND_MESSAGES"},
        {"android.permission.READ_SMS",                       "ohos.permission.READ_MESSAGES"},
        {"android.permission.RECEIVE_SMS",                    "ohos.permission.RECEIVE_SMS"},
        {"android.permission.READ_CALENDAR",                  "ohos.permission.READ_CALENDAR"},
        {"android.permission.WRITE_CALENDAR",                 "ohos.permission.WRITE_CALENDAR"},
        {"android.permission.BODY_SENSORS",                   "ohos.permission.READ_HEALTH_DATA"},
        {"android.permission.BLUETOOTH",                      "ohos.permission.USE_BLUETOOTH"},
        {"android.permission.BLUETOOTH_ADMIN",                "ohos.permission.MANAGE_BLUETOOTH"},
        {"android.permission.BLUETOOTH_CONNECT",              "ohos.permission.USE_BLUETOOTH"},
        {"android.permission.BLUETOOTH_SCAN",                 "ohos.permission.USE_BLUETOOTH"},
        {"android.permission.VIBRATE",                        "ohos.permission.VIBRATE"},
        {"android.permission.WAKE_LOCK",                      "ohos.permission.RUNNING_LOCK"},
        {"android.permission.RECEIVE_BOOT_COMPLETED",         "ohos.permission.RUNNING_LOCK"},
        {"android.permission.SET_ALARM",                      "ohos.permission.PUBLISH_AGENT_REMINDER"},
        {"android.permission.REQUEST_INSTALL_PACKAGES",       "ohos.permission.INSTALL_BUNDLE"},
        {"android.permission.FOREGROUND_SERVICE",             "ohos.permission.KEEP_BACKGROUND_RUNNING"},
        {"android.permission.POST_NOTIFICATIONS",             "ohos.permission.NOTIFICATION_CONTROLLER"},
        {"android.permission.NFC",                            "ohos.permission.NFC_TAG"},
    };
    for (const auto& entry : kMap) {
        if (androidPerm == entry.android) {
            return {entry.oh};
        }
    }
    static constexpr const char kAndroidPrefix[] = "android.permission.";
    static constexpr size_t kAndroidPrefixLen = sizeof(kAndroidPrefix) - 1;
    if (androidPerm.compare(0, kAndroidPrefixLen, kAndroidPrefix) == 0) {
        return {std::string("ohos.permission.android.") + androidPerm.substr(kAndroidPrefixLen)};
    }
    return {std::string("ohos.permission.android.") + androidPerm};
}

inline std::vector<std::string> OhPermissionsForOp(int32_t code) {
    const char* androidPerm = AndroidPermissionForOp(code);
    if (androidPerm == nullptr) return {};
    return MapAndroidPermissionToOhAll(androidPerm);
}

// Mirror AOSP AppOpsManager.permissionToOpCode for known op-backed permissions.
inline int32_t PermissionToOpCode(const std::string& permission) {
    if (permission.empty()) return kAppOpNone;
    // Scan canonical codes (lowest op wins, matching AppOpsManager.sPermToOp).
    static constexpr int32_t kKnownOps[] = {
        0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14, 16, 17, 18, 19, 20,
        23, 24, 25, 26, 27, 40, 43, 51, 52, 53, 54, 55, 56, 57, 59, 60,
        61, 62, 65, 66, 68, 69, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80,
        81, 83, 85, 90, 92, 93, 95, 103, 105, 107, 110, 111, 112, 114,
        116, 123, 127, 131, 133, 136, 139, 143, 147,
    };
    for (int32_t code : kKnownOps) {
        const char* p = AndroidPermissionForOp(code);
        if (p != nullptr && permission == p) return code;
    }
    return kAppOpNone;
}

// Fail-closed gating matching AppOpsManagerAdapter.gate:
//   - Negative op codes -> kModeErrored (invalid op never silently allowed).
//   - Ops without a backing permission -> kModeAllowed (no OH op-level gate).
//   - Every backing OH permission must return 0 (GRANTED):
//       -1 (DENIED) -> kModeIgnored
//       any other value (token unknown / transport failure) -> kModeErrored.
template <typename VerifyFn>
inline int32_t GateAppOp(int32_t code, int32_t uid, const std::string& packageName,
                         VerifyFn&& verifyFn) {
    if (code < 0) return kModeErrored;
    const std::vector<std::string> ohPerms = OhPermissionsForOp(code);
    if (ohPerms.empty()) return kModeAllowed;
    for (const std::string& ohPerm : ohPerms) {
        const int r = verifyFn(uid, packageName, ohPerm);
        if (r == 0) continue;
        if (r == -1) return kModeIgnored;
        return kModeErrored;
    }
    return kModeAllowed;
}

}  // namespace appops
}  // namespace adapter

#endif  // ADAPTER_APPOPS_APPOPS_OP_MAP_H
