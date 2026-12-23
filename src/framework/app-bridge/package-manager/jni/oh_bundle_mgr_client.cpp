/*
 * oh_bundle_mgr_client.cpp
 *
 * OpenHarmony BundleManagerService IPC client implementation.
 * Connects to BMS via SystemAbilityManager and provides package query operations.
 */
#include "oh_bundle_mgr_client.h"
#include "package_cache_invalidator.h"

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <jni.h>
#include <map>       // query answer cache (see "Query answer cache" below)
#include <mutex>
#include <string>
#include <set>
#include <sys/stat.h>
#include <vector>    // BundleInfo / AbilityInfo query out-params
#include <unistd.h>  // getuid() — derive querying OS-account user from process uid

// OH IPC infrastructure
#include "iservice_registry.h"
#include "system_ability_definition.h"

// OH BMS interfaces
#include "bundle_mgr_interface.h"
#include "bundle_mgr_proxy.h"
#include "bundle_installer_interface.h"
#include "bundle_stream_installer_interface.h"
#include "status_receiver_host.h"
#include "install_param.h"
#include "appexecfwk_errors.h"
#include "bundle_info.h"
#include "application_info.h"
#include "ability_info.h"
#include "want.h"
#include "token_setproc.h"
#include "parameters.h"

// JSON serialization
#include "nlohmann/json.hpp"

#include "hilog/log.h"
#include "adapter_bridge.h"

// OH ninja-harvested defines inject project-wide LOG_DOMAIN / LOG_TAG macros
// (see compile_oh_adapter_bridge.sh harvest step). They collide with our
// per-file constexpr names, so undef them here before the local definitions.
#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OHBundleMgrClient"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#include "jni_utf.h"         // null-safe Java string arguments of the JNI entry points (uses LOGW)

namespace oh_adapter {

namespace {


// V7 HiLogLabel is {LogType type, unsigned int domain, const char* tag}.

// APP_ANDROID is a server wire value absent from the vendored Bionic enum.
constexpr int32_t kAndroidBundleType = 10;
// Single runtime master switch (aligned with GmsD2Feature.java & BMS/AppMgr host IsGmsD2Enabled).
static inline bool IsGmsD2Enabled() { return OHOS::system::GetBoolParameter("persist.oh.adapter.gms_d2", false); }

std::mutex sMutex;

// Only the BMS-owned metadata namespace can assert the group. Keep its
// internal token-policy record out of the Android application meta-data.
static bool HasGmsSharedUid(const OHOS::AppExecFwk::ApplicationInfo &app)
{
    // The kit's IPC headers predate the adapter's APP_ANDROID enum member.
    if (static_cast<int32_t>(app.bundleType) != 10 ||
        (app.bundleName != "com.google.android.gsf" && app.bundleName != "com.google.android.gms")) {
        return false;
    }
    const auto record = app.metadata.find("__nanhaiplus_gms_uid_v2");
    return record != app.metadata.end() && record->second.size() == 1 &&
        record->second.front().name == "com.google.uid.shared";
}

// Serialize BundleInfo to JSON string
std::string BundleInfoToJson(const OHOS::AppExecFwk::BundleInfo& info) {
    nlohmann::json j;
    j["name"] = info.name;
    j["versionCode"] = info.versionCode;
    j["versionName"] = info.versionName;
    j["uid"] = info.uid;
    j["maxSdkVersion"] = info.maxSdkVersion;

    // ApplicationInfo — full set per ability_manager_ipc_adapter_design §1.1.4
    nlohmann::json appInfoJson;
    appInfoJson["name"] = info.applicationInfo.name;
    appInfoJson["bundleName"] = info.applicationInfo.bundleName;
    appInfoJson["process"] = info.applicationInfo.process;
    appInfoJson["codePath"] = info.applicationInfo.codePath;
    appInfoJson["dataDir"] = info.applicationInfo.dataDir;
    appInfoJson["nativeLibraryPath"] = info.applicationInfo.nativeLibraryPath;
    appInfoJson["cpuAbi"] = info.applicationInfo.cpuAbi;
    appInfoJson["installSource"] = info.applicationInfo.installSource;
    appInfoJson["uid"] = info.uid;
    appInfoJson["iconId"] = info.applicationInfo.iconId;
    appInfoJson["labelId"] = info.applicationInfo.labelId;
    appInfoJson["descriptionId"] = info.applicationInfo.descriptionId;
    appInfoJson["debug"] = info.applicationInfo.debug;
    appInfoJson["systemApp"] = info.applicationInfo.isSystemApp;
    appInfoJson["enabled"] = info.applicationInfo.enabled;
    appInfoJson["accessTokenId"] = info.applicationInfo.accessTokenId;
    appInfoJson["apiCompatibleVersion"] = info.applicationInfo.apiCompatibleVersion;
    appInfoJson["apiTargetVersion"] = info.applicationInfo.apiTargetVersion;
    // BundleType (application_info.h): APP_ANDROID (10) is the APK installer's mark of an Android app.
    appInfoJson["bundleType"] = static_cast<int32_t>(info.applicationInfo.bundleType);
    // metaData: serialise as array of {name,value} for adapter PARSE path
    nlohmann::json metaArr = nlohmann::json::array();
    const bool gmsSharedUid = HasGmsSharedUid(info.applicationInfo);
    if (gmsSharedUid) {
        appInfoJson["gmsSharedUid"] = true;
    }
    for (const auto& mod : info.applicationInfo.metadata) {
        if (gmsSharedUid && mod.first == "__nanhaiplus_gms_uid_v2") {
            continue;
        }
        for (const auto& md : mod.second) {
            nlohmann::json kv;
            kv["name"] = md.name;
            kv["value"] = md.value;
            metaArr.push_back(kv);
        }
    }
    appInfoJson["metaData"] = metaArr;
    j["applicationInfo"] = appInfoJson;

    // AbilityInfos
    nlohmann::json abilitiesJson = nlohmann::json::array();
    for (const auto& ability : info.abilityInfos) {
        nlohmann::json ab;
        ab["name"] = ability.name;
        ab["bundleName"] = ability.bundleName;
        ab["moduleName"] = ability.moduleName;
        ab["visible"] = ability.visible;
        ab["launchMode"] = static_cast<int>(ability.launchMode);
        ab["orientation"] = static_cast<int>(ability.orientation);
        ab["srcLanguage"] = ability.srcLanguage;
        abilitiesJson.push_back(ab);
    }
    j["abilityInfos"] = abilitiesJson;

    // ExtensionAbilityInfos
    nlohmann::json extensionsJson = nlohmann::json::array();
    for (const auto& ext : info.extensionInfos) {
        nlohmann::json e;
        e["name"] = ext.name;
        e["bundleName"] = ext.bundleName;
        e["type"] = static_cast<int>(ext.type);
        e["visible"] = ext.visible;
        if (!ext.uri.empty()) {
            e["uri"] = ext.uri;
        }
        extensionsJson.push_back(e);
    }
    j["extensionAbilityInfos"] = extensionsJson;

    // Requested permissions
    nlohmann::json permsJson = nlohmann::json::array();
    for (const auto& perm : info.reqPermissions) {
        permsJson.push_back(perm);
    }
    j["reqPermissions"] = permsJson;

    return j.dump();
}

// Serialize AbilityInfo to JSON string
std::string AbilityInfoToJson(const OHOS::AppExecFwk::AbilityInfo& ability) {
    nlohmann::json ab;
    ab["name"] = ability.name;
    ab["bundleName"] = ability.bundleName;
    ab["moduleName"] = ability.moduleName;
    ab["visible"] = ability.visible;
    ab["launchMode"] = static_cast<int>(ability.launchMode);
    ab["orientation"] = static_cast<int>(ability.orientation);
    ab["srcLanguage"] = ability.srcLanguage;
    ab["codePath"] = ability.codePath;
    return ab.dump();
}

}  // namespace

OHBundleMgrClient& OHBundleMgrClient::getInstance() {
    static OHBundleMgrClient instance;
    return instance;
}

bool OHBundleMgrClient::connect() {
    bool justConnected = false;
    {
        std::lock_guard<std::mutex> lock(sMutex);

        if (connected_ && bundleMgr_ != nullptr) {
            return true;
        }

        auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
        if (samgr == nullptr) {
            LOGE("Failed to get SystemAbilityManager");
            return false;
        }

        auto remoteObject = samgr->GetSystemAbility(OHOS::BUNDLE_MGR_SERVICE_SYS_ABILITY_ID);
        if (remoteObject == nullptr) {
            LOGE("Failed to get BundleManagerService");
            return false;
        }

        bundleMgr_ = OHOS::iface_cast<OHOS::AppExecFwk::IBundleMgr>(remoteObject);
        if (bundleMgr_ == nullptr) {
            LOGE("Failed to cast to IBundleMgr");
            return false;
        }

        connected_ = true;
        justConnected = true;
        LOGI("Connected to BundleManagerService");
    }
    // The change sources are brought up outside sMutex: subscribing is itself
    // an IPC, and the event callbacks re-enter this client's cache lock.
    if (justConnected) {
        PackageCacheInvalidatorStart();
    }
    return true;
}

void OHBundleMgrClient::disconnect() {
    std::lock_guard<std::mutex> lock(sMutex);
    bundleMgr_ = nullptr;
    connected_ = false;
    LOGI("Disconnected from BundleManagerService");
}


// Android apps are installed under the foreground OS account (user 100 on
// DAYU200), NOT DEFAULT_USERID (0). Querying BMS with user 0 fails for every
// installed app, which previously fell through to a hardcoded synthetic-bundle
// allowlist and crashed any package not on it (null ApplicationInfo ->
// LoadedApk.makePaths NPE on sourceDir). Derive the user from the process uid
// (OH convention: userId = uid / BASE_USER_RANGE(200000); app uid 2001xxxx ->
// 100); fall back to 100 when uid maps to user 0 since installs target 100.
static int32_t ActiveUserId() {
    int32_t userId = static_cast<int32_t>(getuid()) / 200000;
    return userId > 0 ? userId : 100;
}

// ---------------------------------------------------------------------------
// Android PackageManager.GET_* -> OH flags (2026-07-30)
//
// These are two DIFFERENT, overlapping flag spaces and the values collide, so
// passing the Android bits straight into BMS — which is what this file did
// until now — both asks for the wrong things and drops what was asked for:
//
//   Android (PackageManager.java:896-1166)   OH would read it as
//   GET_ACTIVITIES              0x00000001   GET_BUNDLE_WITH_ABILITIES  (agrees, by luck)
//   GET_INSTRUMENTATION         0x00000010   GET_BUNDLE_WITH_REQUESTED_PERMISSION
//   GET_INTENT_FILTERS          0x00000020   GET_BUNDLE_WITH_EXTENSION_INFO
//   GET_SIGNATURES              0x00000040   GET_BUNDLE_WITH_MENU
//   GET_META_DATA               0x00000080   GET_BUNDLE_WITH_ROUTER_MAP
//   GET_URI_PERMISSION_PATTERNS 0x00000800   GET_BUNDLE_WITH_SKILL  <-- worst case
//   GET_PERMISSIONS             0x00001000   (undefined in OH -> ignored)
//   GET_SIGNING_CERTIFICATES    0x08000000   (undefined in OH -> ignored)
//
// Cost, measured by hitrace on 2026-07-30: 12 BundleMgrProxy::GetBundleInfo
// calls at 0.92-1.16 s each = 10.77 s of a 31.96 s cold start. This bundle has
// 1055 ability entries and a 4.73 MB `bm dump`, so every query that sets the
// abilities bit makes BMS assemble and Parcel megabytes. GET_BUNDLE_WITH_SKILL
// is worse still: the skills of all 1055 abilities.
//
// OH values: bundle_info.h (BundleFlag) / application_info.h (ApplicationFlag).
// ---------------------------------------------------------------------------
namespace {

constexpr int32_t kAndroidGetActivities        = 0x00000001;
constexpr int32_t kAndroidGetReceivers         = 0x00000002;
constexpr int32_t kAndroidGetServices          = 0x00000004;
constexpr int32_t kAndroidGetProviders         = 0x00000008;
constexpr int32_t kAndroidGetIntentFilters     = 0x00000020;
constexpr int32_t kAndroidGetMetaData          = 0x00000080;
constexpr int32_t kAndroidGetDisabledComponents= 0x00000200;
constexpr int32_t kAndroidGetPermissions       = 0x00001000;
constexpr int32_t kAndroidGetSigningCerts      = 0x08000000;
constexpr int32_t kAndroidMatchSystemOnly      = 0x00100000;

int32_t MapAndroidToOhBundleFlags(int32_t androidFlags) {
    int32_t oh = static_cast<int32_t>(OHOS::AppExecFwk::BundleFlag::GET_BUNDLE_DEFAULT);
    // OH has no per-component-kind flag: activities, receivers, services and
    // providers all live in abilityInfos / extensionAbilityInfos.
    if (androidFlags & (kAndroidGetActivities | kAndroidGetReceivers |
                        kAndroidGetServices | kAndroidGetProviders)) {
        oh |= static_cast<int32_t>(OHOS::AppExecFwk::BundleFlag::GET_BUNDLE_WITH_ABILITIES);
    }
    // Android services/providers are modelled as OH ExtensionAbility.
    if (androidFlags & (kAndroidGetServices | kAndroidGetProviders)) {
        oh |= static_cast<int32_t>(OHOS::AppExecFwk::BundleFlag::GET_BUNDLE_WITH_EXTENSION_INFO);
    }
    // A "skill" is OH's intent filter.
    if (androidFlags & kAndroidGetIntentFilters) {
        oh |= static_cast<int32_t>(OHOS::AppExecFwk::BundleFlag::GET_BUNDLE_WITH_SKILL);
    }
    if (androidFlags & kAndroidGetPermissions) {
        oh |= static_cast<int32_t>(
            OHOS::AppExecFwk::BundleFlag::GET_BUNDLE_WITH_REQUESTED_PERMISSION);
    }
    // Deliberately NOT mapped: GET_META_DATA is an ApplicationFlag concern (see
    // below) and BundleInfo.applicationInfo.metadata is serialised regardless;
    // GET_INSTRUMENTATION and GET_SIGNATURES have no OH counterpart.
    return oh;
}

int32_t MapAndroidToOhAppFlags(int32_t androidFlags) {
    int32_t oh = static_cast<int32_t>(
        OHOS::AppExecFwk::ApplicationFlag::GET_BASIC_APPLICATION_INFO);
    if (androidFlags & kAndroidGetMetaData) {
        oh |= static_cast<int32_t>(
            OHOS::AppExecFwk::ApplicationFlag::GET_APPLICATION_INFO_WITH_METADATA);
    }
    if (androidFlags & kAndroidGetPermissions) {
        oh |= static_cast<int32_t>(
            OHOS::AppExecFwk::ApplicationFlag::GET_APPLICATION_INFO_WITH_PERMISSION);
    }
    if (androidFlags & kAndroidGetSigningCerts) {
        oh |= static_cast<int32_t>(
            OHOS::AppExecFwk::ApplicationFlag::GET_APPLICATION_INFO_WITH_CERTIFICATE_FINGERPRINT);
    }
    if (androidFlags & kAndroidGetDisabledComponents) {
        oh |= static_cast<int32_t>(
            OHOS::AppExecFwk::ApplicationFlag::GET_APPLICATION_INFO_WITH_DISABLE);
    }
    return oh;
}

// Android ResolveInfo / ComponentInfo flags -> OH AbilityInfoFlag (ability_info.h)
// for QueryAbilityInfos.  Passed raw they collide: Android GET_META_DATA (0x80)
// is OH GET_ABILITY_INFO_SYSTEMAPP_ONLY, so BMS dropped every non-system bundle
// (BundleDataMgr::GetMatchAbilityInfos); GET_SHARED_LIBRARY_FILES (0x400) is
// GET_ABILITY_INFO_WITH_SKILL, and MATCH_DIRECT_BOOT_UNAWARE (0x40000), which
// the client adds to most queries, is GET_ABILITY_INFO_WITH_FUSION.  Only the
// three Android flags with an OH counterpart are carried over.
int32_t MapAndroidToOhAbilityFlags(int32_t androidFlags) {
    int32_t oh = static_cast<int32_t>(OHOS::AppExecFwk::GET_ABILITY_INFO_DEFAULT);
    if (androidFlags & kAndroidGetMetaData) {
        oh |= static_cast<int32_t>(OHOS::AppExecFwk::GET_ABILITY_INFO_WITH_METADATA);
    }
    // MATCH_DISABLED_COMPONENTS admits disabled components and disabled
    // applications (PackageUserStateUtils.isEnabled).  OH tests two bits:
    // the ability one in GetMatchAbilityInfos / QueryAbilityInfoWithFlags, and
    // ApplicationFlag::GET_APPLICATION_INFO_WITH_DISABLE (0x200) for the
    // application in GetInnerBundleInfoWithFlags.
    if (androidFlags & kAndroidGetDisabledComponents) {
        oh |= static_cast<int32_t>(OHOS::AppExecFwk::GET_ABILITY_INFO_WITH_DISABLE);
        oh |= static_cast<int32_t>(OHOS::AppExecFwk::ApplicationFlag::GET_APPLICATION_INFO_WITH_DISABLE);
    }
    if (androidFlags & kAndroidMatchSystemOnly) {
        oh |= static_cast<int32_t>(OHOS::AppExecFwk::GET_ABILITY_INFO_SYSTEMAPP_ONLY);
    }
    return oh;
}

// ---------------------------------------------------------------------------
// Query answer cache
//
// One entry per (kind, bundle name, MAPPED flags) for GetBundleInfo ("bi"),
// GetApplicationInfo ("ai") and GetUidByBundleName ("uid"), and per (want,
// flags) for QueryAbilityInfos ("qa").  Two Android flag sets that reduce to
// the same BMS query share one round trip.
//
// Negative answers are cached too.  This is what the 2026-09-14 Toutiao cold
// start measured as the "BMS IPC storm": 584 BundleMgrProxy round trips (289
// in the first 18 s) at 1-2 ms each, nearly all of them BMS saying "no such
// bundle" for third-party packages the app probes, each probe amplified 3-4x
// by the canResolve -> getApplicationInfo -> getBundleInfo fallback chain and
// repeated on every thread that asked.  PMS answers the same "not found" from
// its in-memory snapshot for free; here the only way to make it free is to
// remember it.  A transport failure (connect() false) is not an answer and is
// never cached.
//
// The cache serves only while the change sources are up
// (PackageCacheInvalidatorReady): the same rule PropertyInvalidatedCache
// applies when its nonce is unset.  Anything BMS would answer differently
// after — install, uninstall, enable, disable — arrives as a CES package event
// and evicts that bundle (evictBundle); permission changes do not alter these
// answers and are handled by the nonce alone.
//
// Bounded and cleared whole when full: negative entries are one short string
// each, positive ones are bounded by the bundles on the device.
// ---------------------------------------------------------------------------
constexpr size_t kInfoCacheMax = 512;
constexpr size_t kMissLogPeriod = 100;

struct CacheEntry {
    std::string kind;     // "bi" / "ai" / "uid" / "qa"
    std::string bundle;   // bundle name for bi/ai/uid, empty for qa
    std::string value;    // JSON, "" (negative), decimal uid, or "[]"
};

struct CacheEpoch {
    bool valid = false;
    bool cacheable = false;
    uint64_t global = 0;
    uint64_t bundle = 0;
    uint64_t qa = 0;
};

struct PendingKeyDigest {
    uint64_t h1 = 0;
    uint64_t h2 = 0;
    size_t len = 0;
    bool operator<(const PendingKeyDigest& o) const {
        if (h1 != o.h1) return h1 < o.h1;
        if (h2 != o.h2) return h2 < o.h2;
        return len < o.len;
    }
};

PendingKeyDigest DigestPendingKey(const std::string& key) {
    uint64_t h1 = 14695981039346656037ULL;
    uint64_t h2 = 1099511628211ULL ^ 0x9e3779b97f4a7c15ULL;
    for (unsigned char c : key) {
        h1 ^= c;
        h1 *= 1099511628211ULL;
        h2 = (h2 * 1315423911ULL) ^ (static_cast<uint64_t>(c) + 0x9e3779b97f4a7c15ULL + (h2 << 6) + (h2 >> 2));
    }
    return PendingKeyDigest{h1, h2, key.size()};
}

std::mutex g_infoCacheMu;
std::map<std::string, CacheEntry> g_infoCache;
uint64_t g_globalEvictEpoch = 0;
uint64_t g_qaEvictEpoch = 0;
std::map<std::string, uint64_t> g_bundleEvictEpoch;
thread_local std::vector<std::pair<PendingKeyDigest, CacheEpoch>> t_pendingCacheEpoch;
thread_local bool t_lastPutInvalidated = false;
size_t g_cacheHits = 0;
size_t g_cacheMisses = 0;
size_t g_startAttempts = 0;

void ErasePendingCacheEpoch(const PendingKeyDigest& kd) {
    for (auto it = t_pendingCacheEpoch.begin(); it != t_pendingCacheEpoch.end();) {
        if (it->first.h1 == kd.h1 && it->first.h2 == kd.h2 && it->first.len == kd.len) {
            it = t_pendingCacheEpoch.erase(it);
        } else {
            ++it;
        }
    }
}

void RecordPendingCacheEpoch(const PendingKeyDigest& kd, const CacheEpoch& snap) {
    ErasePendingCacheEpoch(kd);
    if (t_pendingCacheEpoch.size() >= 64) {
        t_pendingCacheEpoch.erase(t_pendingCacheEpoch.begin());
    }
    t_pendingCacheEpoch.push_back(std::make_pair(kd, snap));
}

bool TakePendingCacheEpoch(const PendingKeyDigest& kd, CacheEpoch* out) {
    for (size_t i = t_pendingCacheEpoch.size(); i > 0; --i) {
        const auto& k = t_pendingCacheEpoch[i - 1].first;
        if (k.h1 == kd.h1 && k.h2 == kd.h2 && k.len == kd.len) {
            *out = t_pendingCacheEpoch[i - 1].second;
            t_pendingCacheEpoch.erase(t_pendingCacheEpoch.begin() + static_cast<ptrdiff_t>(i - 1));
            return true;
        }
    }
    return false;
}

std::string InfoCacheKey(const char* kind, const std::string& bundleName, int32_t ohFlags) {
    return std::string(kind) + "|" + bundleName + "|" + std::to_string(ohFlags);
}

std::string BundleNameFromCacheKey(const std::string& key) {
    const size_t first = key.find('|');
    if (first == std::string::npos) return "";
    const size_t second = key.find('|', first + 1);
    if (second == std::string::npos) return "";
    return key.substr(first + 1, second - first - 1);
}

uint64_t BundleEpochLocked(const std::string& bundleName) {
    auto it = g_bundleEvictEpoch.find(bundleName);
    return it == g_bundleEvictEpoch.end() ? 0 : it->second;
}

// True when answers may be served from / stored into the cache.  While the
// change sources are down, retry bringing them up on a slow cadence: the
// failure is systemic when it happens, and a retry per query would be a
// second IPC storm.
bool CacheEnabled() {
    if (PackageCacheInvalidatorReady()) return true;
    size_t attempt;
    {
        std::lock_guard<std::mutex> lk(g_infoCacheMu);
        attempt = ++g_startAttempts;
    }
    if (attempt % 32 == 1) {
        return PackageCacheInvalidatorStart();
    }
    return false;
}

bool InfoCacheGet(const std::string& key, std::string* out) {
    const PendingKeyDigest kd = DigestPendingKey(key);
    const bool enabled = CacheEnabled();
    std::lock_guard<std::mutex> lk(g_infoCacheMu);
    if (!enabled) {
        RecordPendingCacheEpoch(kd, CacheEpoch{
            true, false, g_globalEvictEpoch, BundleEpochLocked(BundleNameFromCacheKey(key)), g_qaEvictEpoch
        });
        return false;
    }
    auto it = g_infoCache.find(key);
    if (it == g_infoCache.end()) {
        RecordPendingCacheEpoch(kd, CacheEpoch{
            true, true, g_globalEvictEpoch, BundleEpochLocked(BundleNameFromCacheKey(key)), g_qaEvictEpoch
        });
        if (++g_cacheMisses % kMissLogPeriod == 0) {
            LOGI("cache: %{public}zu misses / %{public}zu hits / %{public}zu entries",
                 g_cacheMisses, g_cacheHits, g_infoCache.size());
        }
        return false;
    }
    ErasePendingCacheEpoch(kd);
    ++g_cacheHits;
    *out = it->second.value;
    return true;
}

bool InfoCacheLastPutInvalidated() {
    return t_lastPutInvalidated;
}

void InfoCachePut(const std::string& key, const char* kind, const std::string& bundleName,
                  const std::string& value) {
    t_lastPutInvalidated = false;
    const PendingKeyDigest kd = DigestPendingKey(key);
    const bool enabled = CacheEnabled();
    CacheEpoch snap{};
    const bool hasSnap = TakePendingCacheEpoch(kd, &snap);
    std::lock_guard<std::mutex> lk(g_infoCacheMu);
    const bool isQa = (kind != nullptr && strcmp(kind, "qa") == 0);
    if (!hasSnap || !snap.valid || (enabled && !snap.cacheable)
            || snap.global != g_globalEvictEpoch
            || (isQa ? (snap.qa != g_qaEvictEpoch) : (snap.bundle != BundleEpochLocked(bundleName)))) {
        t_lastPutInvalidated = true;
        return;
    }
    if (!enabled) return;
    if (g_infoCache.size() >= kInfoCacheMax) {
        LOGI("cache: full (%{public}zu), clearing", g_infoCache.size());
        g_infoCache.clear();
    }
    g_infoCache[key] = CacheEntry{kind, bundleName, value};
}

}  // namespace

size_t OHBundleMgrClient::clearBundleInfoCache() {
    std::lock_guard<std::mutex> lk(g_infoCacheMu);
    ++g_globalEvictEpoch;
    ++g_qaEvictEpoch;
    g_bundleEvictEpoch.clear();
    const size_t n = g_infoCache.size();
    g_infoCache.clear();
    return n;
}

size_t OHBundleMgrClient::evictBundle(const std::string& bundleName) {
    std::lock_guard<std::mutex> lk(g_infoCacheMu);
    ++g_qaEvictEpoch;
    if (g_bundleEvictEpoch.size() >= kInfoCacheMax * 4
            && g_bundleEvictEpoch.find(bundleName) == g_bundleEvictEpoch.end()) {
        ++g_globalEvictEpoch;
        g_bundleEvictEpoch.clear();
    }
    ++g_bundleEvictEpoch[bundleName];
    size_t n = 0;
    for (auto it = g_infoCache.begin(); it != g_infoCache.end();) {
        // An ability query can match any bundle (implicit want), so every "qa"
        // entry goes with any package change; the per-bundle kinds go by name.
        const bool drop = it->second.kind == "qa" || it->second.bundle == bundleName;
        if (drop) {
            it = g_infoCache.erase(it);
            ++n;
        } else {
            ++it;
        }
    }
    return n;
}

bool OHBundleMgrClient::readCommittedSelf(OHOS::AppExecFwk::BundleInfo& info) {
    if (!connect()) return false;
    const int32_t uid = static_cast<int32_t>(getuid());
    const int32_t user = ActiveUserId();
    if (uid < 0 || uid / 200000 != user) return false;

    // This transaction carries only a selector. No requested package crosses IPC.
    constexpr int32_t committedSelf = 0x20000001;
    constexpr int32_t committedSelfReply = -1;
    if (bundleMgr_->GetBundleInfoForSelf(committedSelf, info) != OHOS::ERR_OK
            || info.appIndex != committedSelfReply || info.uid != uid || info.name.empty()
            || info.applicationInfo.bundleName != info.name || info.applicationInfo.uid != info.uid
            || info.applicationInfo.appIndex != 0
            || static_cast<int32_t>(info.applicationInfo.bundleType) != kAndroidBundleType
            || info.signatureInfo.fingerprint.empty()
            || info.installTime <= 0 || info.updateTime < info.installTime || info.applicationInfo.codePath.empty()) {
        return false;
    }
    const bool sharedGms = info.name == "com.google.android.gsf" || info.name == "com.google.android.gms";
    if (sharedGms) {
        const auto selfToken = static_cast<uint32_t>(GetSelfTokenID());
        const auto &app = info.applicationInfo;
        if (selfToken == 0 || selfToken == static_cast<uint32_t>(uid) || app.accessTokenId != selfToken
                || app.appIndex != 0 || static_cast<int32_t>(app.bundleType) != kAndroidBundleType) return false;
    }
    return true;
}

std::string OHBundleMgrClient::getCommittedInstallation(const std::string& bundleName) {
    OHOS::AppExecFwk::BundleInfo info;
    if (!readCommittedSelf(info) || (!bundleName.empty() && info.name != bundleName)) return "";
    // OH BundleInfo stores the 32-bit unsigned versionCode; BMS admits versionCodeMajor == 0
    // so the committed full 64-bit Android longVersionCode equals uint64_t(info.versionCode).
    const uint64_t longVersionCode = static_cast<uint64_t>(info.versionCode);
    if (info.name == "com.google.android.gsf" || info.name == "com.google.android.gms") {
        const auto &app = info.applicationInfo;
        return nlohmann::json{
            {"name", info.name}, {"uid", info.uid}, {"versionCode", info.versionCode},
            {"longVersionCode", longVersionCode},
            {"fingerprint", info.signatureInfo.fingerprint},
            {"installTime", info.installTime}, {"updateTime", info.updateTime}, {"codePath", app.codePath},
            {"applicationInfo", {{"uid", app.uid}, {"codePath", app.codePath}, {"enabled", app.enabled},
                {"bundleType", static_cast<int32_t>(app.bundleType)}, {"installSource", app.installSource},
                {"dataDir", app.dataDir}, {"nativeLibraryPath", app.nativeLibraryPath}, {"cpuAbi", app.cpuAbi}}}
        }.dump();
    }
    nlohmann::json j = nlohmann::json::parse(BundleInfoToJson(info));
    j["name"] = info.name;
    j["uid"] = info.uid;
    j["longVersionCode"] = longVersionCode;
    j["installTime"] = info.installTime;
    j["updateTime"] = info.updateTime;
    j["codePath"] = info.applicationInfo.codePath;
    j["fingerprint"] = info.signatureInfo.fingerprint;
    return j.dump();
}

std::string OHBundleMgrClient::getAdmittedPackageMinimalRecord(const std::string& name) {
    if (!IsGmsD2Enabled())
        return R"({"status":"DISABLED"})";
    if (name.empty() || !connect()) return R"({"status":"READ_FAILED"})";
    const int32_t user = static_cast<int32_t>(getuid()) / 200000;
    OHOS::AppExecFwk::BundleInfo record;
    const auto rc = bundleMgr_->GetBundleInfoV9(name, 0x20000081, record, user);
    if (rc == 8521220) return R"({"status":"ABSENT"})";
    if (rc == 8521226 || rc == 8521238) return R"({"status":"DENIED"})";
    const auto &application = record.applicationInfo;
    if (rc != OHOS::ERR_OK || record.name != name || record.uid < 0 || record.uid / 200000 != user ||
        record.appIndex != 0 || application.appIndex != 0 || application.uid != record.uid || application.bundleName != name ||
        static_cast<int32_t>(application.bundleType) != kAndroidBundleType || application.accessTokenId != 0 ||
        application.codePath.empty() || record.signatureInfo.fingerprint.empty() ||
        record.installTime <= 0 || record.updateTime < record.installTime)
        return R"({"status":"READ_FAILED"})";
    return nlohmann::json{{"status", "PRESENT"}, {"name", name}, {"uid", record.uid}, {"user", user},
        {"appIndex", record.appIndex}, {"bundleType", static_cast<int32_t>(application.bundleType)},
        {"codePath", application.codePath}, {"fingerprint", record.signatureInfo.fingerprint}, {"enabled", application.enabled},
        {"installTime", record.installTime}, {"updateTime", record.updateTime}, {"versionCode", record.versionCode}}.dump();
}

std::string OHBundleMgrClient::getBundleInfo(const std::string& bundleName, int32_t flags) {
    int attempt = 0;
retry:
    const int32_t ohFlags = MapAndroidToOhBundleFlags(flags);
    const std::string key = InfoCacheKey("bi", bundleName, ohFlags);
    std::string cached;
    if (InfoCacheGet(key, &cached)) return cached;

    if (!connect()) {
        // Transport failure, not an answer: nothing to report, uncached.
        LOGW("BMS connect failed — no bundle info for: %{public}s", bundleName.c_str());
        return "";
    }

    OHOS::AppExecFwk::BundleInfo bundleInfo;
    bool result = bundleMgr_->GetBundleInfo(bundleName, ohFlags, bundleInfo,
                                              ActiveUserId());
    // BundleMgrHostImpl::GetBundleInfo answers true and leaves the record
    // untouched for a non-system caller whose API version is 9 or later
    // ("non-system app calling system api"), so true alone is not a record:
    // only one that names this very bundle is.
    if (!result || bundleInfo.name.empty() || bundleInfo.name != bundleName) {
        // No such bundle, or one this caller may not see (BMS refuses another
        // bundle without ohos.permission.GET_BUNDLE_INFO, the peer of
        // QUERY_ALL_PACKAGES): either way there is no record, and the Java side
        // answers null, which ApplicationPackageManager turns into
        // NameNotFoundException as AOSP does for an absent package.  Never a
        // made-up record.  BMS answered, so "no record" is the answer until a
        // package event says otherwise.
        LOGW("GetBundleInfo: no record for: %{public}s", bundleName.c_str());
        InfoCachePut(key, "bi", bundleName, "");
        return "";
    }

    const std::string json = BundleInfoToJson(bundleInfo);
    InfoCachePut(key, "bi", bundleName, json);
    if (InfoCacheLastPutInvalidated()) {
        if (++attempt < 4) goto retry;
        return "";
    }
    return json;
}

// ApplicationInfo-only JSON, in the SAME nested shape BundleInfoToJson emits so
// PackageInfoBuilder.fromBundleInfo keeps parsing it unchanged — it just has no
// "abilities" array. Field-for-field identical to the applicationInfo block of
// BundleInfoToJson, except uid comes from the ApplicationInfo (there is no
// enclosing BundleInfo here).
static std::string ApplicationInfoOnlyToJson(const OHOS::AppExecFwk::ApplicationInfo& app) {
    nlohmann::json j;
    j["name"] = app.bundleName;
    j["versionCode"] = 0;
    j["versionName"] = "";
    j["uid"] = app.uid;
    j["maxSdkVersion"] = 0;

    nlohmann::json a;
    a["name"] = app.name;
    a["bundleName"] = app.bundleName;
    a["process"] = app.process;
    a["codePath"] = app.codePath;
    a["dataDir"] = app.dataDir;
    a["nativeLibraryPath"] = app.nativeLibraryPath;
    a["cpuAbi"] = app.cpuAbi;
    a["installSource"] = app.installSource;
    a["uid"] = app.uid;
    a["iconId"] = app.iconId;
    a["labelId"] = app.labelId;
    a["descriptionId"] = app.descriptionId;
    a["debug"] = app.debug;
    a["systemApp"] = app.isSystemApp;
    a["enabled"] = app.enabled;
    a["accessTokenId"] = app.accessTokenId;
    a["apiCompatibleVersion"] = app.apiCompatibleVersion;
    a["apiTargetVersion"] = app.apiTargetVersion;
    a["bundleType"] = static_cast<int32_t>(app.bundleType);
    nlohmann::json metaArr = nlohmann::json::array();
    const bool gmsSharedUid = HasGmsSharedUid(app);
    if (gmsSharedUid) {
        a["gmsSharedUid"] = true;
    }
    for (const auto& mod : app.metadata) {
        if (gmsSharedUid && mod.first == "__nanhaiplus_gms_uid_v2") {
            continue;
        }
        for (const auto& md : mod.second) {
            nlohmann::json kv;
            kv["name"] = md.name;
            kv["value"] = md.value;
            metaArr.push_back(kv);
        }
    }
    a["metaData"] = metaArr;
    j["applicationInfo"] = a;
    return j.dump();
}

std::string OHBundleMgrClient::getApplicationInfo(const std::string& bundleName, int32_t flags) {
    // Used to be `return getBundleInfo(bundleName, flags)`, which paid for all
    // 1055 ability entries of this bundle and then threw them away — the Java
    // caller only keeps PackageInfo.applicationInfo. Ask BMS for the
    // ApplicationInfo alone instead.
    int attempt = 0;
retry:
    const int32_t appFlags = MapAndroidToOhAppFlags(flags);
    const std::string key = InfoCacheKey("ai", bundleName, appFlags);
    std::string cached;
    if (InfoCacheGet(key, &cached)) return cached;

    if (!connect()) {
        // Transport failure, not an answer: fall through uncached.
        return getBundleInfo(bundleName, flags);
    }
    OHOS::AppExecFwk::ApplicationInfo appInfo;
    // As GetBundleInfo: true with an untouched record is no record.
    if (bundleMgr_->GetApplicationInfo(bundleName, appFlags, ActiveUserId(), appInfo)
            && !appInfo.bundleName.empty() && appInfo.bundleName == bundleName) {
        const std::string json = ApplicationInfoOnlyToJson(appInfo);
        InfoCachePut(key, "ai", bundleName, json);
        if (InfoCacheLastPutInvalidated()) {
            if (++attempt < 4) goto retry;
            return "";
        }
        return json;
    }
    LOGW("GetApplicationInfo: no record for: %{public}s — asking GetBundleInfo",
         bundleName.c_str());
    // Fall back to the old path so this can only ever be faster, never a
    // regression in coverage.  The fallback only ever returns BMS's own record
    // of an installed bundle, or "" (no such bundle) -- never a made-up one.
    // It has its own cache entry, and its answer is remembered under this key
    // too, so a probed-and-absent bundle costs one GetApplicationInfo + one
    // GetBundleInfo per process lifetime, not per call.
    const std::string fallback = getBundleInfo(bundleName, flags);
    InfoCachePut(key, "ai", bundleName, fallback);
    if (InfoCacheLastPutInvalidated()) {
        if (++attempt < 4) goto retry;
        return "";
    }
    return fallback;
}

std::string OHBundleMgrClient::getAndroidCatalogue(const std::string& selfPackage) {
    // Never reuse legacy bool/empty or the normal query cache as a completeness witness.
    if (!connect() || selfPackage.empty()) return "";
    OHOS::AppExecFwk::BundleInfo self;
    const int32_t user = ActiveUserId();
    if (!readCommittedSelf(self) || self.name != selfPackage) return "";
    std::vector<OHOS::AppExecFwk::BundleInfo> rows;
    if (bundleMgr_->GetBundleInfosV9(0x81, rows, user) != OHOS::ERR_OK || rows.empty()) return "";
    nlohmann::json array = nlohmann::json::array();
    std::set<std::string> seen;
    bool foundSelf = false;
    for (const auto& info : rows) {
        const auto& app = info.applicationInfo;
        if (info.name.empty() || !seen.insert(info.name).second || info.uid < 0
                || info.uid / 200000 != user || app.uid != info.uid || app.bundleName != info.name
                || static_cast<int32_t>(app.bundleType) != kAndroidBundleType
                || info.appIndex != 0 || app.appIndex != 0 || app.accessTokenId != 0
                || info.installTime <= 0 || info.updateTime < info.installTime || app.codePath.empty()) return "";
        if (info.name == selfPackage) {
            if (info.uid != self.uid || info.installTime != self.installTime || info.updateTime != self.updateTime
                    || app.codePath != self.applicationInfo.codePath
                    || info.signatureInfo.fingerprint != self.signatureInfo.fingerprint) return "";
            foundSelf = true;
        }
        nlohmann::json row;
        row["name"] = info.name; row["uid"] = info.uid;
        row["installTime"] = info.installTime; row["updateTime"] = info.updateTime;
        row["codePath"] = app.codePath; row["enabled"] = app.enabled;
        row["versionCode"] = info.versionCode; row["fingerprint"] = info.signatureInfo.fingerprint;
        array.push_back(std::move(row));
    }
    if (!foundSelf) return "";
    // Bind the result to a second real self observation; a concurrent replacement is UNKNOWN.
    OHOS::AppExecFwk::BundleInfo after;
    if (!readCommittedSelf(after)
            || after.name != self.name || after.uid != self.uid || after.installTime != self.installTime
            || after.updateTime != self.updateTime || after.applicationInfo.codePath != self.applicationInfo.codePath
            || after.signatureInfo.fingerprint != self.signatureInfo.fingerprint) return "";
    nlohmann::json result;
    result["status"] = "COMPLETE_CATALOGUE"; result["packages"] = std::move(array);
    return result.dump();
}

std::string OHBundleMgrClient::getAllBundleInfos(int32_t flags) {
    if (!connect()) return "[]";

    std::vector<OHOS::AppExecFwk::BundleInfo> bundleInfos;
    bool result = bundleMgr_->GetBundleInfos(flags, bundleInfos,
                                               ActiveUserId());
    if (!result) {
        LOGW("GetBundleInfos failed");
        return "[]";
    }

    nlohmann::json array = nlohmann::json::array();
    for (const auto& info : bundleInfos) {
        // BundleInfoToJson already returns a dumped JSON string; parse it back
        // to an object before push_back so the array holds objects ([{...}]),
        // not escaped strings (["{...}"]).  The latter makes the Java side's
        // JSONArray.getJSONObject(i) throw (element is a String), which silently
        // empties the result list.
        array.push_back(nlohmann::json::parse(BundleInfoToJson(info)));
    }

    return array.dump();
}

std::string OHBundleMgrClient::queryAbilityInfos(const std::string& wantJson, int32_t androidFlags) {
    int attempt = 0;
retry:
    const int32_t flags = MapAndroidToOhAbilityFlags(androidFlags);
    const std::string key = InfoCacheKey("qa", wantJson, flags);
    std::string cached;
    if (InfoCacheGet(key, &cached)) return cached;

    // "" is no answer (nothing reached BMS, or BMS's answer cannot be told from a failed transaction), never cached;
    // "[]" or a list is BMS's answer.  Callers that only list read "" as empty.
    if (!connect()) {
        LOGW("queryAbilityInfos: BMS connect failed -- no answer");
        return "";
    }

    // Parse Want from JSON
    OHOS::AAFwk::Want want;
    try {
        nlohmann::json j = nlohmann::json::parse(wantJson);
        // A bundle name with an ability name is an explicit query; a bundle
        // name alone scopes an implicit query to that bundle
        // (BundleDataMgr::ImplicitQueryAbilityInfos: ImplicitQueryCurAbilityInfos),
        // which is what an Android intent naming a package asks for.
        if (j.contains("bundleName")) {
            OHOS::AppExecFwk::ElementName element("",
                j["bundleName"].get<std::string>(),
                j.contains("abilityName") ? j["abilityName"].get<std::string>() : std::string());
            want.SetElement(element);
        }
        if (j.contains("action")) {
            want.SetAction(j["action"].get<std::string>());
        }
        if (j.contains("uri")) {
            want.SetUri(j["uri"].get<std::string>());
        }
        if (j.contains("type")) {
            want.SetType(j["type"].get<std::string>());
        }
        if (j.contains("entities") && j["entities"].is_array()) {
            for (const auto& e : j["entities"]) {
                want.AddEntity(e.get<std::string>());
            }
        }
    } catch (const nlohmann::json::exception& e) {
        LOGE("queryAbilityInfos: JSON parse error: %{public}s", e.what());
        return "";
    }

    std::vector<OHOS::AppExecFwk::AbilityInfo> abilityInfos;
    // V7 signature: QueryAbilityInfos(want, flags, userId, abilityInfos)
    bool result = bundleMgr_->QueryAbilityInfos(want, flags,
                                                  ActiveUserId(),
                                                  abilityInfos);
    if (!result) {
        // BundleMgrProxy::QueryAbilityInfos answers false for a failed transaction (SendTransactCmd: no remote, or
        // SendRequest not NO_ERROR) and for BMS's own false (BundleMgrHostImpl::QueryAbilityInfos: permission refused,
        // no DataMgr, nothing matched); the bool cannot tell them apart.  So a false is no answer and is not cached:
        // the next query asks BMS again.  A true with no ability (a non-system API-9+ caller) is an answer.
        LOGW("queryAbilityInfos: BMS answered false (refused, no match or failed transaction) -- not cached");
        return "";
    }

    nlohmann::json array = nlohmann::json::array();
    for (const auto& ability : abilityInfos) {
        // Parse the dumped ability JSON back to an object (see BundleInfoToJson
        // note above): push_back of the raw string would produce ["{...}"], and
        // queryIntentActivities' JSONArray.getJSONObject(i) would then throw and
        // return an empty list (root cause of Toutiao PermissionMaskActivity
        // onCreate ArrayIndexOutOfBounds, 2026-08-14).
        array.push_back(nlohmann::json::parse(AbilityInfoToJson(ability)));
    }

    const std::string json = array.dump();
    InfoCachePut(key, "qa", "", json);
    if (InfoCacheLastPutInvalidated()) {
        if (++attempt < 4) goto retry;
        return "";
    }
    return json;
}

std::string OHBundleMgrClient::getGmsPackagesForUid(int32_t uid)
{
    if (uid < 0 || !connect() || getUidByBundleName("@android:com.google.uid.shared") != uid) {
        return {};
    }
    std::vector<std::string> names;
    if (!bundleMgr_->GetBundlesForUid(uid, names) || names.empty() ||
        getUidByBundleName("@android:com.google.uid.shared") != uid) {
        return {};
    }
    for (const auto &name : names) {
        if (name != "com.google.android.gsf" && name != "com.google.android.gms") {
            return {};
        }
    }
    return nlohmann::json(names).dump();
}

int32_t OHBundleMgrClient::getUidByBundleName(const std::string& bundleName) {
    // A membership change does not invalidate a cache keyed by the synthetic group name.
    if (bundleName == "@android:com.google.uid.shared") {
        return connect() ? bundleMgr_->GetUidByBundleName(bundleName, ActiveUserId()) : -1;
    }
    const std::string key = InfoCacheKey("uid", bundleName, 0);
    std::string cached;
    if (InfoCacheGet(key, &cached)) return static_cast<int32_t>(std::stol(cached));

    if (!connect()) return -1;
    // Constants::INVALID_UID (-1) for an unknown bundle is BMS's answer and is
    // cached like any other; getPackageUid has no AOSP-side cache at all, and
    // one app thread was measured re-asking the same list of names five times.
    const int32_t uid = bundleMgr_->GetUidByBundleName(bundleName, ActiveUserId());
    InfoCachePut(key, "uid", bundleName, std::to_string(uid));
    return uid;
}

std::string OHBundleMgrClient::getD2Installation(int32_t peerUid, const std::string& bundle) {
    constexpr int32_t userRange = 200000;  // OH Constants::BASE_USER_RANGE
    constexpr int32_t flags = 0x81;  // WITH_APPLICATION | WITH_SIGNATURE_INFO
    // The vendored Bionic proxy uses the stock enum declaration. APP_ANDROID
    // is the adapter's added OH wire value in application_info.h.patch.
    constexpr int32_t androidBundleType = 10;
    const int32_t user = static_cast<int32_t>(getuid()) / userRange;
    // -1 is used by the resolver to discover a target UID before connecting.
    // A socket authentication query always supplies and matches the kernel UID.
    if (peerUid < -1 || (peerUid >= 0 && peerUid / userRange != user)
            || bundle.empty() || !connect()) {
        return "";
    }
    OHOS::sptr<OHOS::AppExecFwk::IBundleMgr> mgr;
    {
        std::lock_guard<std::mutex> lock(sMutex);
        mgr = bundleMgr_;
    }
    std::vector<std::string> members;
    auto containsBundle = [&](int32_t uid) {
        return mgr->GetBundlesForUid(uid, members)
                && std::find(members.begin(), members.end(), bundle) != members.end();
    };
    if (!mgr || (peerUid >= 0 && !containsBundle(peerUid))) return "";
    OHOS::AppExecFwk::BundleInfo info;
    if (mgr->GetBundleInfoV9(bundle, flags, info, user) != 0 || info.name != bundle
            || info.uid < 0 || info.uid / userRange != user || (peerUid >= 0 && info.uid != peerUid)
            || info.appIndex != 0 || info.applicationInfo.uid != info.uid
            || static_cast<int32_t>(info.applicationInfo.bundleType) != androidBundleType
            || !info.applicationInfo.enabled || info.applicationInfo.appIndex != 0
            || info.applicationInfo.accessTokenId == 0 || info.applicationInfo.codePath.empty()
            || info.installTime <= 0 || info.updateTime < info.installTime) {
        return "";
    }
    if (peerUid == -1 && !containsBundle(info.uid)) return "";
    std::sort(members.begin(), members.end());
    members.erase(std::unique(members.begin(), members.end()), members.end());
    const nlohmann::json identity = {
        {"bundle", info.name}, {"uid", info.uid}, {"user", user},
        {"token", info.applicationInfo.accessTokenId}, {"path", info.applicationInfo.codePath},
        {"fingerprint", info.signatureInfo.fingerprint}, {"installTime", info.installTime},
        {"updateTime", info.updateTime}, {"version", info.versionCode}, {"members", members},
    };
    return identity.dump();
}

std::string OHBundleMgrClient::getD2PermissionPackages() {
    constexpr int32_t userRange = 200000;  // OH Constants::BASE_USER_RANGE
    constexpr int32_t catalogueWithSignatures = 0x81;  // M4-03: WITH_APPLICATION | WITH_SIGNATURE_INFO
    constexpr int32_t androidBundleType = 10;
    const int32_t uid = static_cast<int32_t>(getuid());
    const int32_t user = uid / userRange;
    if (!connect()) return "";
    OHOS::sptr<OHOS::AppExecFwk::IBundleMgr> mgr;
    {
        std::lock_guard<std::mutex> lock(sMutex);
        mgr = bundleMgr_;
    }
    std::vector<OHOS::AppExecFwk::BundleInfo> records;
    // M4-03 includes user-disabled definitions internally and returns a
    // same-user Android catalogue without AccessToken IDs.
    if (!mgr) return "";
    const auto status = mgr->GetBundleInfosV9(catalogueWithSignatures, records, user);
    // OH 7 appexecfwk_errors.h. Only an explicit BMS admission rejection is
    // definitive; an IPC error or an incomplete reply gives no authority result.
    constexpr int32_t permissionDenied = 8521226;
    constexpr int32_t systemApiDenied = 8521238;
    if (status == permissionDenied || status == systemApiDenied) return "null";
    if (status != 0 || records.empty()) return "";
    nlohmann::json result = nlohmann::json::array();
    bool hasSelf = false;
    for (const auto& record : records) {
        if (record.name.empty() || record.uid < 0 || record.uid / userRange != user ||
            record.appIndex != 0 || record.applicationInfo.appIndex != 0 ||
            record.applicationInfo.bundleName != record.name ||
            record.applicationInfo.accessTokenId != 0 ||
            record.applicationInfo.uid != record.uid ||
            static_cast<int32_t>(record.applicationInfo.bundleType) != androidBundleType ||
            record.applicationInfo.codePath.empty() ||
            record.installTime <= 0 || record.updateTime < record.installTime) return "";
        hasSelf |= record.uid == uid && record.applicationInfo.enabled;
        result.push_back({
            {"bundle", record.name}, {"uid", record.uid}, {"path", record.applicationInfo.codePath},
            {"fingerprint", record.signatureInfo.fingerprint}, {"installTime", record.installTime},
            {"updateTime", record.updateTime}, {"version", record.versionCode},
        });
    }
    return hasSelf ? result.dump() : "";
}

bool OHBundleMgrClient::attestAndroidSettingsAbsent() {
    constexpr int32_t userRange = 200000;  // OH Constants::BASE_USER_RANGE
    constexpr int32_t kAttestSettingsAbsentFlag = 0x40000000;
    const int32_t uid = static_cast<int32_t>(getuid());
    const int32_t user = uid / userRange;
    if (uid < 0 || !connect()) return false;
    OHOS::sptr<OHOS::AppExecFwk::IBundleMgr> mgr;
    {
        std::lock_guard<std::mutex> lock(sMutex);
        mgr = bundleMgr_;
    }
    if (!mgr) return false;
    std::vector<OHOS::AppExecFwk::BundleInfo> records;
    const auto status = mgr->GetBundleInfosV9(kAttestSettingsAbsentFlag, records, user);
    return status == 0 && records.empty();
}

int32_t OHBundleMgrClient::checkPermission(const std::string& bundleName,
                                             const std::string& permission) {
    if (!connect()) return -1;

    // Use AccessTokenKit for permission verification
    // OH permission check is through AccessTokenKit, not directly through BMS
    int32_t uid = getUidByBundleName(bundleName);
    if (uid < 0) return -1;

    // V7 removed IBundleMgr::VerifyPermission — permission checks are now done
    // exclusively through Security::AccessToken::AccessTokenKit::VerifyAccessToken
    // against the app's HAP token. Adding that dependency here would pull in a
    // sizable security_subsystem chain; for Phase 1 BRIDGED methods we return
    // "granted" (0) since the upstream Android caller has already done its own
    // permission check before reaching the adapter. Tracked as follow-up to
    // wire AccessTokenKit when AppSpawn-X attaches a real HAP token to spawned
    // processes (today they run in adapter token).
    (void)bundleName;
    (void)permission;
    return 0;
}

// ============================================================================
// JNI Registration
// ============================================================================

extern "C" {

// Every string argument goes through jni_utf.h: a null (or unreadable) one gets the client's own "unknown bundle"
// answer -- "" for bundle / application info and for an ability query (no answer), -1 for a uid or a permission --
// without a BMS call, instead of std::string(nullptr) (SIGSEGV, round-3 N6) or a null jstring into GetStringUTFChars.
JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetD2Installation(
        JNIEnv* env, jclass, jint peerUid, jstring bundle) {
    return JniStringCall(env, bundle, "getD2Installation", "", [peerUid](const char* name) {
        return OHBundleMgrClient::getInstance().getD2Installation(peerUid, name);
    });
}

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetD2PermissionPackages(JNIEnv* env, jclass) {
    std::string result = OHBundleMgrClient::getInstance().getD2PermissionPackages();
    return env->NewStringUTF(result.c_str());
}

JNIEXPORT jboolean JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeAttestSettingsAbsent(JNIEnv*, jclass) {
    return OHBundleMgrClient::getInstance().attestAndroidSettingsAbsent() ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetBundleInfo(
        JNIEnv* env, jclass clazz, jstring bundleName, jint flags) {
    return JniStringCall(env, bundleName, "nativeGetBundleInfo", "", [flags](const char* name) {
        return OHBundleMgrClient::getInstance().getBundleInfo(name, flags);
    });
}

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetAndroidCatalogue(
        JNIEnv* env, jclass clazz, jstring selfPackage) {
    return JniStringCall(env, selfPackage, "nativeGetAndroidCatalogue", "", [](const char* name) {
        return OHBundleMgrClient::getInstance().getAndroidCatalogue(name);
    });
}

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetAdmittedPackageMinimalRecord(
        JNIEnv* env, jclass clazz, jstring bundleName) {
    return JniStringCall(env, bundleName, "nativeGetAdmittedPackageMinimalRecord", "", [](const char* name) {
        return OHBundleMgrClient::getInstance().getAdmittedPackageMinimalRecord(name);
    });
}

// Lazy JNI symbol resolution, only when the opt-in identity route is called.
// No unconditional RegisterNatives entry or new link dependency is added.
JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetInstalledIdentity(
        JNIEnv* env, jclass clazz) {
    const auto result = OHBundleMgrClient::getInstance().getCommittedInstallation();
    return env->NewStringUTF(result.c_str());
}

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetApplicationInfo(
        JNIEnv* env, jclass clazz, jstring bundleName, jint flags) {
    return JniStringCall(env, bundleName, "nativeGetApplicationInfo", "", [flags](const char* name) {
        return OHBundleMgrClient::getInstance().getApplicationInfo(name, flags);
    });
}

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetAllBundleInfos(
        JNIEnv* env, jclass clazz, jint flags) {
    std::string result = OHBundleMgrClient::getInstance().getAllBundleInfos(flags);
    return env->NewStringUTF(result.c_str());
}

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeQueryAbilityInfos(
        JNIEnv* env, jclass clazz, jstring wantJson, jint flags) {
    return JniStringCall(env, wantJson, "nativeQueryAbilityInfos", "", [flags](const char* json) {
        return OHBundleMgrClient::getInstance().queryAbilityInfos(json, flags);
    });
}

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetGmsPackagesForUid(JNIEnv *env, jclass, jint uid)
{
    const auto names = OHBundleMgrClient::getInstance().getGmsPackagesForUid(uid);
    return env->NewStringUTF(names.c_str());
}

JNIEXPORT jint JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetUidByBundleName(
        JNIEnv* env, jclass clazz, jstring bundleName) {
    return JniIntCall(env, bundleName, "nativeGetUidByBundleName", -1, [](const char* name) {
        return static_cast<jint>(OHBundleMgrClient::getInstance().getUidByBundleName(name));
    });
}

JNIEXPORT jint JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeCheckPermission(
        JNIEnv* env, jclass clazz, jstring bundleName, jstring permission) {
    return JniIntCall2(env, bundleName, permission, "nativeCheckPermission", -1, [](const char* name, const char* perm) {
        return static_cast<jint>(OHBundleMgrClient::getInstance().checkPermission(name, perm));
    });
}

// PackageManagerAdapter.nativeHasSa: is this system ability registered?
// CheckSystemAbility does not start the SA (unlike GetSystemAbility's
// on-demand load), so a probe cannot bring up a service for a missing device.
JNIEXPORT jboolean JNICALL pm_has_sa(JNIEnv*, jclass, jint said) {
    auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (samgr == nullptr) {
        LOGW("pm_has_sa(%{public}d): no SystemAbilityManager", said);
        return JNI_FALSE;
    }
    bool present = samgr->CheckSystemAbility(said) != nullptr;
    LOGI("pm_has_sa(%{public}d) -> %{public}d", said, present ? 1 : 0);
    return present ? JNI_TRUE : JNI_FALSE;
}

}  // extern "C"

namespace {

class StreamInstallStatusReceiver final : public OHOS::AppExecFwk::StatusReceiverHost {
public:
    StreamInstallStatusReceiver() = default;
    ~StreamInstallStatusReceiver() override = default;

    void OnStatusNotify(const int progress) override {
        LOGI("StreamInstall progress=%{public}d", progress);
    }

    void OnFinished(const int32_t resultCode, const std::string& resultMsg) override {
        {
            std::lock_guard<std::mutex> lock(mu_);
            resultCode_ = resultCode;
            resultMsg_ = resultMsg;
            finished_ = true;
        }
        cv_.notify_all();
    }

    bool Wait(int32_t timeoutSeconds, int32_t& outCode, std::string& outMsg) {
        std::unique_lock<std::mutex> lock(mu_);
        const bool ok = cv_.wait_for(
            lock, std::chrono::seconds(timeoutSeconds), [this]() { return finished_; });
        if (!ok) {
            outCode = -ETIMEDOUT;
            outMsg = "timed out waiting for OH BMS StreamInstall";
            return false;
        }
        outCode = resultCode_;
        outMsg = resultMsg_;
        return true;
    }

private:
    std::mutex mu_;
    std::condition_variable cv_;
    bool finished_ = false;
    int32_t resultCode_ = -1;
    std::string resultMsg_;
};

bool IsSafeStreamApkName(const std::string& name) {
    if (name.size() <= 4 || name.size() > 128) return false;
    if (name.compare(name.size() - 4, 4, ".apk") != 0) return false;
    if (name.find("..") != std::string::npos) return false;
    for (char c : name) {
        if (c == '/' || c == '\\' || c == '\0') return false;
    }
    return true;
}

bool CopyFileToFd(const std::string& srcPath, int32_t dstFd, std::string& errOut) {
    int inFd = open(srcPath.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (inFd < 0) {
        errOut = std::string("open staged APK failed: ") + std::strerror(errno);
        return false;
    }
    struct stat st {};
    if (fstat(inFd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size <= 0) {
        close(inFd);
        errOut = "staged APK is not a non-empty regular file";
        return false;
    }
    std::vector<uint8_t> buf(64 * 1024);
    while (true) {
        ssize_t n = read(inFd, buf.data(), buf.size());
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) {
            errOut = std::string("read staged APK failed: ") + std::strerror(errno);
            close(inFd);
            return false;
        }
        if (n == 0) break;
        size_t off = 0;
        while (off < static_cast<size_t>(n)) {
            ssize_t w = write(dstFd, buf.data() + off, static_cast<size_t>(n) - off);
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) {
                errOut = std::string("write BMS stream FD failed: ") + std::strerror(errno);
                close(inFd);
                return false;
            }
            off += static_cast<size_t>(w);
        }
    }
    close(inFd);
    (void)fsync(dstFd);
    return true;
}

}  // namespace

int32_t OHBundleMgrClient::commitStagedApks(const std::vector<std::string>& apkPaths,
                                            const std::vector<std::string>& streamNames,
                                            int32_t userId,
                                            std::string& outMsg) {
    if (apkPaths.empty() || apkPaths.size() != streamNames.size()) {
        outMsg = "invalid staged APK list";
        return -EINVAL;
    }
    for (const auto& name : streamNames) {
        if (!IsSafeStreamApkName(name)) {
            outMsg = "invalid stream APK name: " + name;
            return -EINVAL;
        }
    }
    if (!connect()) {
        outMsg = "failed to connect to OH BMS";
        return -EIO;
    }

    OHOS::sptr<OHOS::AppExecFwk::IBundleMgr> mgr;
    {
        std::lock_guard<std::mutex> lock(sMutex);
        mgr = bundleMgr_;
    }
    if (mgr == nullptr) {
        outMsg = "BMS proxy unavailable";
        return -EIO;
    }

    auto installer = mgr->GetBundleInstaller();
    if (installer == nullptr) {
        outMsg = "GetBundleInstaller denied or unavailable";
        return -EACCES;
    }

    OHOS::AppExecFwk::InstallParam param;
    param.userId = userId > 0 ? userId : ActiveUserId();
    param.installFlag = OHOS::AppExecFwk::InstallFlag::REPLACE_EXISTING;
    param.isKeepData = false;

    OHOS::sptr<StreamInstallStatusReceiver> receiver = new (std::nothrow) StreamInstallStatusReceiver();
    if (receiver == nullptr) {
        outMsg = "OOM creating StatusReceiver";
        return -ENOMEM;
    }

    std::vector<std::string> emptyOrigin;
    auto streamInstaller = installer->CreateStreamInstaller(param, receiver, emptyOrigin);
    if (streamInstaller == nullptr) {
        int32_t rc = -EACCES;
        std::string msg;
        if (receiver->Wait(2, rc, msg) && rc != 0) {
            outMsg = msg.empty() ? "CreateStreamInstaller rejected" : msg;
            return rc;
        }
        outMsg = "CreateStreamInstaller returned null";
        return -EACCES;
    }

    const uint32_t streamId = streamInstaller->GetInstallerId();
    auto cleanup = [&]() {
        if (streamId > 0) {
            installer->DestoryBundleStreamInstaller(streamId);
        }
    };

    for (size_t i = 0; i < apkPaths.size(); ++i) {
        int32_t fd = streamInstaller->CreateStream(streamNames[i]);
        if (fd < 0) {
            cleanup();
            outMsg = "CreateStream failed for " + streamNames[i];
            return -EACCES;
        }
        std::string copyErr;
        const bool copied = CopyFileToFd(apkPaths[i], fd, copyErr);
        close(fd);
        if (!copied) {
            cleanup();
            outMsg = copyErr;
            return -EIO;
        }
    }

    if (!streamInstaller->Install()) {
        int32_t rc = -EIO;
        std::string msg;
        if (receiver->Wait(2, rc, msg) && rc != 0) {
            cleanup();
            outMsg = msg.empty() ? "StreamInstaller::Install failed" : msg;
            return rc;
        }
        cleanup();
        outMsg = "StreamInstaller::Install returned false";
        return -EIO;
    }

    int32_t finalCode = -1;
    std::string finalMsg;
    receiver->Wait(180, finalCode, finalMsg);
    cleanup();
    if (finalCode == 0) {
        clearBundleInfoCache();
    }
    outMsg = finalMsg;
    return finalCode;
}

extern "C" {

JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageInstallerAdapter_nativeCommitStagedApks(
        JNIEnv* env, jclass, jobjectArray jApkPaths, jobjectArray jStreamNames, jint userId) {
    if (jApkPaths == nullptr || jStreamNames == nullptr) {
        return env->NewStringUTF("ERR:-22:null staged APK arrays");
    }
    const jsize n = env->GetArrayLength(jApkPaths);
    const jsize m = env->GetArrayLength(jStreamNames);
    if (n <= 0 || n != m || n > 128) {
        return env->NewStringUTF("ERR:-22:invalid staged APK array length");
    }
    std::vector<std::string> paths;
    std::vector<std::string> names;
    paths.reserve(static_cast<size_t>(n));
    names.reserve(static_cast<size_t>(n));
    for (jsize i = 0; i < n; ++i) {
        jstring jp = static_cast<jstring>(env->GetObjectArrayElement(jApkPaths, i));
        jstring jn = static_cast<jstring>(env->GetObjectArrayElement(jStreamNames, i));
        if (jp == nullptr || jn == nullptr) {
            if (jp) env->DeleteLocalRef(jp);
            if (jn) env->DeleteLocalRef(jn);
            return env->NewStringUTF("ERR:-22:null path or stream name");
        }
        const char* ps = env->GetStringUTFChars(jp, nullptr);
        const char* ns = env->GetStringUTFChars(jn, nullptr);
        if (ps == nullptr || ns == nullptr) {
            if (ps) env->ReleaseStringUTFChars(jp, ps);
            if (ns) env->ReleaseStringUTFChars(jn, ns);
            env->DeleteLocalRef(jp);
            env->DeleteLocalRef(jn);
            return env->NewStringUTF("ERR:-12:GetStringUTFChars failed");
        }
        paths.emplace_back(ps);
        names.emplace_back(ns);
        env->ReleaseStringUTFChars(jp, ps);
        env->ReleaseStringUTFChars(jn, ns);
        env->DeleteLocalRef(jp);
        env->DeleteLocalRef(jn);
    }
    std::string msg;
    const int32_t rc = OHBundleMgrClient::getInstance().commitStagedApks(
        paths, names, static_cast<int32_t>(userId), msg);
    if (rc == 0) {
        return env->NewStringUTF("OK");
    }
    std::string out = "ERR:" + std::to_string(rc) + ":" + msg;
    return env->NewStringUTF(out.c_str());
}

}  // extern "C"

}  // namespace oh_adapter
