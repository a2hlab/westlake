/*
 * permission_mapper.cpp
 *
 * Bidirectional permission name mapping between Android and OpenHarmony.
 */
#include "permission_mapper.h"

#include <fstream>
#include <map>
#include <set>
#include <unordered_map>

#include <nlohmann/json.hpp>  // read the device's permission_definitions.json

namespace oh_adapter {

namespace {

// Android -> OH permission mapping table (primary OH permission per name)
const std::unordered_map<std::string, std::string>& GetAndroidToOHMap() {
    static const std::unordered_map<std::string, std::string> sMap = {
        // Network
        {"android.permission.INTERNET",                 "ohos.permission.INTERNET"},
        {"android.permission.ACCESS_NETWORK_STATE",     "ohos.permission.GET_NETWORK_INFO"},
        {"android.permission.ACCESS_WIFI_STATE",        "ohos.permission.GET_WIFI_INFO"},
        {"android.permission.CHANGE_WIFI_STATE",        "ohos.permission.SET_WIFI_INFO"},
        {"android.permission.CHANGE_NETWORK_STATE",     "ohos.permission.SET_NETWORK_INFO"},

        // Package visibility: an APK that declares QUERY_ALL_PACKAGES may see
        // every installed package (AOSP AppsFilter); OH lets an app query other
        // bundles' abilities with GET_BUNDLE_INFO (normal, system_grant).  The
        // adapter also needs it to resolve another app's Activity before
        // pausing the caller (ATMS order), so only such APKs get that order.
        {"android.permission.QUERY_ALL_PACKAGES",       "ohos.permission.GET_BUNDLE_INFO"},

        // Camera & Media
        {"android.permission.CAMERA",                   "ohos.permission.CAMERA"},
        {"android.permission.RECORD_AUDIO",             "ohos.permission.MICROPHONE"},

        // Storage / media reads.  The OH peers of the Android "dangerous" media
        // permissions are READ_IMAGEVIDEO / READ_AUDIO (user_grant, system_basic,
        // provisionEnable): a normal-APL token may declare them only through the
        // ACL allow-list below, and they stay DENIED until the app requests them
        // and the user allows (mediastore_bridge_design 5.7).  The legacy
        // READ_EXTERNAL_STORAGE covers images/videos AND audio, so it needs both
        // (second one in GetAndroidToOHExtraMap).  Must match PermissionMapper.java.
        {"android.permission.READ_EXTERNAL_STORAGE",    "ohos.permission.READ_IMAGEVIDEO"},
        {"android.permission.READ_MEDIA_IMAGES",        "ohos.permission.READ_IMAGEVIDEO"},
        {"android.permission.READ_MEDIA_VIDEO",         "ohos.permission.READ_IMAGEVIDEO"},
        {"android.permission.READ_MEDIA_AUDIO",         "ohos.permission.READ_AUDIO"},
        // Android 14 partial-access companion: granted together with IMAGES/VIDEO
        // on a full grant.  OH has no "selected photos only" grant, so it follows
        // READ_IMAGEVIDEO (partial access is an honest boundary, design 5.7).
        {"android.permission.READ_MEDIA_VISUAL_USER_SELECTED", "ohos.permission.READ_IMAGEVIDEO"},
        // Media geo-tag access; OH MEDIA_LOCATION is normal + user_grant.
        {"android.permission.ACCESS_MEDIA_LOCATION",    "ohos.permission.MEDIA_LOCATION"},
        {"android.permission.WRITE_EXTERNAL_STORAGE",   "ohos.permission.WRITE_MEDIA"},
        {"android.permission.MANAGE_EXTERNAL_STORAGE",  "ohos.permission.FILE_ACCESS_MANAGER"},

        // Location
        {"android.permission.ACCESS_FINE_LOCATION",     "ohos.permission.APPROXIMATELY_LOCATION"},
        {"android.permission.ACCESS_COARSE_LOCATION",   "ohos.permission.APPROXIMATELY_LOCATION"},
        {"android.permission.ACCESS_BACKGROUND_LOCATION", "ohos.permission.LOCATION_IN_BACKGROUND"},

        // Contacts
        {"android.permission.READ_CONTACTS",            "ohos.permission.READ_CONTACTS"},
        {"android.permission.WRITE_CONTACTS",           "ohos.permission.WRITE_CONTACTS"},

        // Phone
        {"android.permission.READ_PHONE_STATE",         "ohos.permission.GET_TELEPHONY_STATE"},
        {"android.permission.CALL_PHONE",               "ohos.permission.PLACE_CALL"},
        {"android.permission.READ_CALL_LOG",            "ohos.permission.READ_CALL_LOG"},
        {"android.permission.WRITE_CALL_LOG",           "ohos.permission.WRITE_CALL_LOG"},
        {"android.permission.READ_PHONE_NUMBERS",       "ohos.permission.GET_TELEPHONY_STATE"},

        // SMS
        {"android.permission.SEND_SMS",                 "ohos.permission.SEND_MESSAGES"},
        {"android.permission.READ_SMS",                 "ohos.permission.READ_MESSAGES"},
        {"android.permission.RECEIVE_SMS",              "ohos.permission.RECEIVE_SMS"},

        // Calendar
        {"android.permission.READ_CALENDAR",            "ohos.permission.READ_CALENDAR"},
        {"android.permission.WRITE_CALENDAR",           "ohos.permission.WRITE_CALENDAR"},

        // Sensors
        {"android.permission.BODY_SENSORS",             "ohos.permission.READ_HEALTH_DATA"},

        // Bluetooth
        {"android.permission.BLUETOOTH",                "ohos.permission.USE_BLUETOOTH"},
        {"android.permission.BLUETOOTH_ADMIN",          "ohos.permission.MANAGE_BLUETOOTH"},
        {"android.permission.BLUETOOTH_CONNECT",        "ohos.permission.USE_BLUETOOTH"},
        {"android.permission.BLUETOOTH_SCAN",           "ohos.permission.USE_BLUETOOTH"},

        // System
        {"android.permission.INTERACT_ACROSS_USERS",     kCrossLocalAccounts},
        {"android.permission.INTERACT_ACROSS_USERS_FULL", kCrossLocalAccounts},
        {"android.permission.VIBRATE",                  "ohos.permission.VIBRATE"},
        {"android.permission.WAKE_LOCK",                "ohos.permission.RUNNING_LOCK"},
        {"android.permission.RECEIVE_BOOT_COMPLETED",   "ohos.permission.RUNNING_LOCK"},
        {"android.permission.SET_ALARM",                "ohos.permission.PUBLISH_AGENT_REMINDER"},
        {"android.permission.REQUEST_INSTALL_PACKAGES", "ohos.permission.INSTALL_BUNDLE"},
        {"android.permission.FOREGROUND_SERVICE",       "ohos.permission.KEEP_BACKGROUND_RUNNING"},
        // Package visibility: QUERY_ALL_PACKAGES (cross-package PackageManager
        // queries) is the semantic peer of OH GET_BUNDLE_INFO (system_grant,
        // availableLevel normal); BMS QueryAbilityInfos/GetApplicationInfo/
        // GetBundleInfo on another bundle are refused without it.
        {"android.permission.QUERY_ALL_PACKAGES",       "ohos.permission.GET_BUNDLE_INFO"},

        // Notifications
        {"android.permission.POST_NOTIFICATIONS",       "ohos.permission.NOTIFICATION_CONTROLLER"},

        // NFC
        {"android.permission.NFC",                      "ohos.permission.NFC_TAG"},
    };
    return sMap;
}

// Additional OH permissions an Android permission needs beyond its primary one.
// The Android permission is granted only when ALL of them are.  Must match
// PermissionMapper.java.
const std::unordered_map<std::string, std::vector<std::string>>& GetAndroidToOHExtraMap() {
    static const std::unordered_map<std::string, std::vector<std::string>> sMap = {
        {"android.permission.READ_EXTERNAL_STORAGE",    {"ohos.permission.READ_AUDIO"}},
    };
    return sMap;
}

// OH -> Android permission mapping table (reverse)
const std::unordered_map<std::string, std::string>& GetOHToAndroidMap() {
    static const std::unordered_map<std::string, std::string> sMap = {
        {kCrossLocalAccounts,                        "android.permission.INTERACT_ACROSS_USERS"},
        {"ohos.permission.INTERNET",                "android.permission.INTERNET"},
        {"ohos.permission.GET_NETWORK_INFO",        "android.permission.ACCESS_NETWORK_STATE"},
        {"ohos.permission.GET_WIFI_INFO",           "android.permission.ACCESS_WIFI_STATE"},
        {"ohos.permission.SET_WIFI_INFO",           "android.permission.CHANGE_WIFI_STATE"},
        {"ohos.permission.SET_NETWORK_INFO",        "android.permission.CHANGE_NETWORK_STATE"},
        {"ohos.permission.CAMERA",                  "android.permission.CAMERA"},
        {"ohos.permission.MICROPHONE",              "android.permission.RECORD_AUDIO"},
        {"ohos.permission.READ_MEDIA",              "android.permission.READ_EXTERNAL_STORAGE"},
        {"ohos.permission.READ_IMAGEVIDEO",         "android.permission.READ_MEDIA_IMAGES"},
        {"ohos.permission.READ_AUDIO",              "android.permission.READ_MEDIA_AUDIO"},
        {"ohos.permission.WRITE_MEDIA",             "android.permission.WRITE_EXTERNAL_STORAGE"},
        {"ohos.permission.FILE_ACCESS_MANAGER",     "android.permission.MANAGE_EXTERNAL_STORAGE"},
        {"ohos.permission.APPROXIMATELY_LOCATION",  "android.permission.ACCESS_FINE_LOCATION"},
        {"ohos.permission.LOCATION_IN_BACKGROUND",  "android.permission.ACCESS_BACKGROUND_LOCATION"},
        {"ohos.permission.MEDIA_LOCATION",          "android.permission.ACCESS_MEDIA_LOCATION"},
        {"ohos.permission.READ_CONTACTS",           "android.permission.READ_CONTACTS"},
        {"ohos.permission.WRITE_CONTACTS",          "android.permission.WRITE_CONTACTS"},
        {"ohos.permission.GET_TELEPHONY_STATE",     "android.permission.READ_PHONE_STATE"},
        {"ohos.permission.PLACE_CALL",              "android.permission.CALL_PHONE"},
        {"ohos.permission.READ_CALL_LOG",           "android.permission.READ_CALL_LOG"},
        {"ohos.permission.WRITE_CALL_LOG",          "android.permission.WRITE_CALL_LOG"},
        {"ohos.permission.SEND_MESSAGES",           "android.permission.SEND_SMS"},
        {"ohos.permission.READ_MESSAGES",           "android.permission.READ_SMS"},
        {"ohos.permission.RECEIVE_SMS",             "android.permission.RECEIVE_SMS"},
        {"ohos.permission.READ_CALENDAR",           "android.permission.READ_CALENDAR"},
        {"ohos.permission.WRITE_CALENDAR",          "android.permission.WRITE_CALENDAR"},
        {"ohos.permission.READ_HEALTH_DATA",        "android.permission.BODY_SENSORS"},
        {"ohos.permission.USE_BLUETOOTH",           "android.permission.BLUETOOTH"},
        {"ohos.permission.MANAGE_BLUETOOTH",        "android.permission.BLUETOOTH_ADMIN"},
        {"ohos.permission.VIBRATE",                 "android.permission.VIBRATE"},
        {"ohos.permission.RUNNING_LOCK",            "android.permission.WAKE_LOCK"},
        {"ohos.permission.PUBLISH_AGENT_REMINDER",  "android.permission.SET_ALARM"},
        {"ohos.permission.INSTALL_BUNDLE",          "android.permission.REQUEST_INSTALL_PACKAGES"},
        {"ohos.permission.KEEP_BACKGROUND_RUNNING", "android.permission.FOREGROUND_SERVICE"},
        {"ohos.permission.GET_BUNDLE_INFO",         "android.permission.QUERY_ALL_PACKAGES"},
        {"ohos.permission.NOTIFICATION_CONTROLLER", "android.permission.POST_NOTIFICATIONS"},
        {"ohos.permission.NFC_TAG",                 "android.permission.NFC"},
    };
    return sMap;
}

const std::string kAndroidPrefix = "android.permission.";
const std::string kOHPrefix = "ohos.permission.";
const std::string kOHAndroidPrefix = "ohos.permission.android.";

}  // namespace

std::string PermissionMapper::MapToOH(const std::string& androidPermission) {
    const auto& map = GetAndroidToOHMap();
    auto it = map.find(androidPermission);
    if (it != map.end()) {
        return it->second;
    }
    // Unknown: strip "android.permission." and add "ohos.permission.android." prefix
    if (androidPermission.compare(0, kAndroidPrefix.size(), kAndroidPrefix) == 0) {
        return kOHAndroidPrefix + androidPermission.substr(kAndroidPrefix.size());
    }
    return kOHAndroidPrefix + androidPermission;
}

std::vector<std::string> PermissionMapper::MapToOHAll(const std::string& androidPermission) {
    std::vector<std::string> out{MapToOH(androidPermission)};
    const auto& extra = GetAndroidToOHExtraMap();
    auto it = extra.find(androidPermission);
    if (it != extra.end()) {
        out.insert(out.end(), it->second.begin(), it->second.end());
    }
    return out;
}

namespace {

// name -> {availableLevel, grantMode} from the device's definition file.
struct OhPermDef { std::string level; std::string grantMode; };

const std::map<std::string, OhPermDef>& DevicePermissionDefs(bool* loaded) {
    static std::map<std::string, OhPermDef> defs;
    static bool done = false;
    static bool ok = false;
    if (!done) {
        done = true;
        std::ifstream f("/system/etc/access_token/permission_definitions.json", std::ios::binary);
        if (f) {
            nlohmann::json j = nlohmann::json::parse(f, nullptr, /*allow_exceptions=*/false);
            if (!j.is_discarded() && j.contains("definePermissions") &&
                j["definePermissions"].is_array()) {
                for (const auto& d : j["definePermissions"]) {
                    if (!d.is_object() || !d.contains("name")) continue;
                    OhPermDef def;
                    def.level = d.value("availableLevel", std::string());
                    def.grantMode = d.value("grantMode", std::string());
                    defs[d["name"].get<std::string>()] = def;
                }
                ok = !defs.empty();
            }
        }
    }
    if (loaded != nullptr) *loaded = ok;
    return defs;
}

// The 12 permissions this table can produce that are user_grant, i.e. declared
// at install but NOT granted until the user allows them at runtime.
// Fallback only; the device definition file is the authority.
bool IsSystemGrantFallback(const std::string& ohPermission) {
    static const std::set<std::string> kUserGrant = {
        "ohos.permission.APPROXIMATELY_LOCATION",
        "ohos.permission.CAMERA",
        "ohos.permission.LOCATION_IN_BACKGROUND",
        "ohos.permission.MEDIA_LOCATION",
        "ohos.permission.MICROPHONE",
        "ohos.permission.READ_AUDIO",
        "ohos.permission.READ_CALENDAR",
        "ohos.permission.READ_HEALTH_DATA",
        "ohos.permission.READ_IMAGEVIDEO",
        "ohos.permission.READ_MEDIA",
        "ohos.permission.WRITE_CALENDAR",
        "ohos.permission.WRITE_MEDIA",
    };
    return kUserGrant.find(ohPermission) == kUserGrant.end();
}

}  // namespace

std::vector<MappedPermission> PermissionMapper::MapDeclared(
    const std::vector<std::string>& androidPermissions, MapDeclaredStats* stats) {
    MapDeclaredStats local;
    MapDeclaredStats& st = (stats != nullptr) ? *stats : local;
    st = MapDeclaredStats();
    st.declared = androidPermissions.size();

    bool deviceOk = false;
    const auto& defs = DevicePermissionDefs(&deviceOk);
    st.usedDeviceDefs = deviceOk;

    std::vector<MappedPermission> out;
    std::set<std::string> seen;
    for (const auto& androidPerm : androidPermissions) {
        if (!IsKnown(androidPerm)) { ++st.unmapped; continue; }
        for (const auto& ohPerm : MapToOHAll(androidPerm)) {
            if (!seen.insert(ohPerm).second) { ++st.duplicates; continue; }

            // Only the complete install transaction can authorize this ACL.
            // A device definition must not enable it through the generic grant path.
            if (ohPerm == kCrossLocalAccounts) {
                ++st.aboveNormal;
                continue;
            }

            const bool fbNormal = IsNormalLevelFallback(ohPerm);
            bool isNormal = fbNormal;
            bool systemGrant = IsSystemGrantFallback(ohPerm);
            auto it = defs.find(ohPerm);
            if (it != defs.end()) {
                isNormal = (it->second.level == "normal");
                systemGrant = (it->second.grantMode == "system_grant");
                if (isNormal != fbNormal) ++st.disagreements;
            }
            bool acl = false;
            if (!isNormal) {
                // Declarable only through the token ACL.  Never for a system_grant
                // permission: an ACL must not turn into an install-time grant.
                if (!IsAclAllowed(ohPerm) || systemGrant) { ++st.aboveNormal; continue; }
                acl = true;
                ++st.acl;
            }
            MappedPermission m{ohPerm, systemGrant};
            m.acl = acl;
            out.push_back(m);
        }
    }
    return out;
}

bool PermissionMapper::IsNormalLevelFallback(const std::string& ohPermission) {
    // The 15 OH names this table can produce that a "normal" APL app can NOT get
    // without an ACL. Everything else the table produces is availableLevel
    // "normal". Authority is the device's permission_definitions.json — see the
    // header comment.
    static const std::set<std::string> kNotNormal = {
        kCrossLocalAccounts,                         // system_basic
        "ohos.permission.FILE_ACCESS_MANAGER",      // system_basic
        "ohos.permission.GET_TELEPHONY_STATE",      // system_basic
        "ohos.permission.INSTALL_BUNDLE",           // system_core
        "ohos.permission.MANAGE_BLUETOOTH",         // system_basic
        "ohos.permission.NOTIFICATION_CONTROLLER",  // system_core
        "ohos.permission.PLACE_CALL",               // system_basic
        "ohos.permission.READ_AUDIO",               // system_basic (ACL allow-listed)
        "ohos.permission.READ_CALL_LOG",            // system_basic
        "ohos.permission.READ_CONTACTS",            // system_basic
        "ohos.permission.READ_IMAGEVIDEO",          // system_basic (ACL allow-listed)
        "ohos.permission.READ_MESSAGES",            // system_basic
        "ohos.permission.RECEIVE_SMS",              // system_basic
        "ohos.permission.SEND_MESSAGES",            // system_basic
        "ohos.permission.WRITE_CALL_LOG",           // system_basic
        "ohos.permission.WRITE_CONTACTS",           // system_basic
    };
    return kNotNormal.find(ohPermission) == kNotNormal.end();
}

bool PermissionMapper::IsAclAllowed(const std::string& ohPermission) {
    // OH peers of Android "dangerous" media reads.  Both are user_grant,
    // system_basic, provisionEnable=true, availableType NORMAL
    // (permission_definitions.json), so AccessTokenKit's IsAclSatisfied accepts
    // them from aclRequestedList.  Keep this list minimal and explicit.
    static const std::set<std::string> kAcl = {
        "ohos.permission.READ_AUDIO",
        "ohos.permission.READ_IMAGEVIDEO",
    };
    return kAcl.find(ohPermission) != kAcl.end();
}

bool PermissionMapper::IsKnown(const std::string& androidPermission) {
    const auto& map = GetAndroidToOHMap();
    return map.find(androidPermission) != map.end();
}

std::string PermissionMapper::MapToAndroid(const std::string& ohPermission) {
    const auto& map = GetOHToAndroidMap();
    auto it = map.find(ohPermission);
    if (it != map.end()) {
        return it->second;
    }
    // Reverse passthrough: strip "ohos.permission.android." prefix
    if (ohPermission.compare(0, kOHAndroidPrefix.size(), kOHAndroidPrefix) == 0) {
        return kAndroidPrefix + ohPermission.substr(kOHAndroidPrefix.size());
    }
    return ohPermission;
}

}  // namespace oh_adapter
