/*
 * package_cache_invalidator.cpp
 *
 * Change sources for the three package caches of an app process (native BMS
 * JSON cache, AndroidPackageResolver tables, AOSP PropertyInvalidatedCache
 * nonce).  See the header for the contract this restores.
 */
#include "package_cache_invalidator.h"
#include "oh_bundle_mgr_client.h"
#include "parameters.h"  // OHOS::system::GetParameter (time zone)

#include <cstdlib>
#include <dlfcn.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <sys/random.h>
#include <sys/system_properties.h>   // PROP_VALUE_MAX
#include <time.h>
#include <unistd.h>

#include <memory>
#include <mutex>
#include <string>
#include <vector>

// OH CES (package events published by BMS)
#include "common_event_data.h"
#include "common_event_manager.h"
#include "common_event_subscribe_info.h"
#include "common_event_subscriber.h"
#include "matching_skills.h"
#include "want.h"

// OH AccessToken (own-token permission state changes)
#include "accesstoken_kit.h"
#include "perm_state_change_callback_customize.h"
#include "token_setproc.h"

#include "hilog/log.h"
#include "adapter_bridge.h"

namespace oh_adapter { void DataShareNotifySettingChanged(const std::string& name); }  // oh_datashare_client.cpp

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OHPkgCacheInval"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

struct prop_info;

namespace oh_adapter {

namespace {

// ---------------------------------------------------------------------------
// cache_key.package_info nonce (PermissionManager.CACHE_KEY_PACKAGE_INFO)
//
// PropertyInvalidatedCache treats 0..3 as reserved: UNSET / DISABLED / CORKED
// / BYPASS all mean "recompute, store nothing" (PropertyInvalidatedCache.java
// isReservedNonce / query).  Any other value enables the caches; a value
// different from the one a process last saw clears them.  PMS writes a fresh
// random value on every change; this hub does the same.
// ---------------------------------------------------------------------------
constexpr const char* kPackageInfoNonceKey = "cache_key.package_info";
constexpr uint64_t kNonceDisabled = 1;   // PropertyInvalidatedCache.NONCE_DISABLED
constexpr uint64_t kNonceReservedMax = 3;

using SysPropFindFn = const prop_info* (*)(const char*);
using SysPropUpdateFn = int (*)(prop_info*, const char*, unsigned int);
using SysPropGetFn = int (*)(const char*, char*);

std::mutex g_nonceMu;
SysPropFindFn g_propFind = nullptr;
SysPropUpdateFn g_propUpdate = nullptr;
SysPropGetFn g_propGet = nullptr;
bool g_nonceSymbolsResolved = false;

// __system_property_update is LIBC_PLATFORM, like the __system_property_add
// zygote-x already dlsym's (oh_zygote_bootstrap.cpp): the deployed libc is the
// platform build.  Resolved lazily and once; a miss is reported, not retried.
bool ResolveNonceSymbols() {
    if (g_nonceSymbolsResolved) return g_propFind && g_propUpdate && g_propGet;
    g_nonceSymbolsResolved = true;
    // A freshly exec'd same-APK sub-process maps /dev/__properties__ read-only
    // (only zygote-forked processes inherit the RW MAP_SHARED mapping). Calling
    // __system_property_update there faults with SIGSEGV (SEGV_ACCERR); the
    // parent process already drives shared property area updates.
    if (std::getenv("WESTLAKE_SUBPROCESS") != nullptr) {
        LOGI("nonce: read-only property area in same-app sub-process; skipping __system_property_update");
        return false;
    }
    g_propFind = reinterpret_cast<SysPropFindFn>(dlsym(RTLD_DEFAULT, "__system_property_find"));
    g_propUpdate = reinterpret_cast<SysPropUpdateFn>(dlsym(RTLD_DEFAULT, "__system_property_update"));
    g_propGet = reinterpret_cast<SysPropGetFn>(dlsym(RTLD_DEFAULT, "__system_property_get"));
    if (!g_propFind || !g_propUpdate || !g_propGet) {
        LOGE("nonce: libc platform symbols unavailable (find=%{public}p update=%{public}p "
             "get=%{public}p): %{public}s -- AOSP package caches cannot be invalidated "
             "from this process", reinterpret_cast<void*>(g_propFind),
             reinterpret_cast<void*>(g_propUpdate), reinterpret_cast<void*>(g_propGet),
             dlerror());
        return false;
    }
    return true;
}

uint64_t FreshNonce() {
    uint64_t v = 0;
    if (getrandom(&v, sizeof(v), 0) != static_cast<ssize_t>(sizeof(v))) {
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        v = (static_cast<uint64_t>(ts.tv_sec) << 32) ^ static_cast<uint64_t>(ts.tv_nsec)
            ^ (static_cast<uint64_t>(getpid()) << 48);
    }
    // Java reads it with Long.parseLong: keep it positive and non-reserved.
    v &= 0x7fffffffffffffffULL;
    if (v <= kNonceReservedMax) v += kNonceReservedMax + 1;
    return v;
}

// Write `value` into a cache_key.* property.  The property lives in the
// zygote-owned area, seeded at boot (oh_zygote_bootstrap.cpp) and mapped RW /
// MAP_SHARED into every forked app process, so one update is visible to all.
bool WriteNonce(const char* key, uint64_t value, const char* why) {
    std::lock_guard<std::mutex> lk(g_nonceMu);
    if (!ResolveNonceSymbols()) return false;
    const prop_info* pi = g_propFind(key);
    if (pi == nullptr) {
        LOGW("nonce: %{public}s not seeded by zygote -- that AOSP cache stays in "
             "NONCE_UNSET bypass (%{public}s)", key, why);
        return false;
    }
    char before[PROP_VALUE_MAX] = {0};
    g_propGet(key, before);
    char after[PROP_VALUE_MAX];
    const int n = snprintf(after, sizeof(after), "%" PRIu64, value);
    if (n <= 0 || n >= static_cast<int>(sizeof(after))) return false;
    const int rc = g_propUpdate(const_cast<prop_info*>(pi), after, static_cast<unsigned int>(n));
    if (rc != 0) {
        LOGE("nonce %{public}s: __system_property_update rc=%{public}d (%{public}s)", key, rc, why);
        return false;
    }
    LOGI("nonce %{public}s %{public}s -> %{public}s (%{public}s)", key, before, after, why);
    return true;
}

// Package changes invalidate both keys PMS bumps together on the same events:
// package_info (PackageManager / PermissionManager caches) and
// get_packages_for_uid (ApplicationPackageManager.getPackagesForUid).
constexpr const char* kPackagesForUidNonceKey = "cache_key.get_packages_for_uid";

void BumpNonce(const char* why) {
    WriteNonce(kPackageInfoNonceKey, FreshNonce(), why);
    WriteNonce(kPackagesForUidNonceKey, FreshNonce(), why);
}

// ---------------------------------------------------------------------------
// Java upcall: PackageManagerAdapter.onPackageChanged(String action, String pkg)
// ---------------------------------------------------------------------------
jclass g_pmClass = nullptr;
jmethodID g_onPackageChanged = nullptr;

void NotifyJava(const std::string& action, const std::string& bundleName) {
    if (!g_pmClass || !g_onPackageChanged) {
        LOGW("onPackageChanged upcall not bound; AndroidPackageResolver keeps its entries "
             "for %{public}s", bundleName.c_str());
        return;
    }
    JNIEnv* env = AdapterBridge::getInstance().getEnv();
    if (!env) {
        LOGE("onPackageChanged: no JNIEnv on this thread");
        return;
    }
    jstring jAction = env->NewStringUTF(action.c_str());
    jstring jPkg = env->NewStringUTF(bundleName.c_str());
    env->CallStaticVoidMethod(g_pmClass, g_onPackageChanged, jAction, jPkg);
    if (env->ExceptionCheck()) {
        LOGE("onPackageChanged: Java exception");
        env->ExceptionClear();
    }
    if (jAction) env->DeleteLocalRef(jAction);
    if (jPkg) env->DeleteLocalRef(jPkg);
}

// ---------------------------------------------------------------------------
// Source 1: package events over CES.
//
// BMS's own usual.event.PACKAGE_ADDED / REMOVED / CHANGED are published with
// SYSTEM_SUBSCRIBER_TYPE + LISTEN_BUNDLE_CHANGE (bundle_common_event_mgr.cpp
// PublishCommonEvent) and CES delivers them only to a subscriber that is a
// system app / subsystem, holds that (system_basic) permission, or IS the
// bundle the event is about (common_event_subscriber_manager.cpp
// CheckSubscriberWhetherMatched).  An Android app process is a normal HAP, so
// from usual.event.* it only ever hears about itself -- measured 2026-09-16:
// subscription accepted, PACKAGE_ADDED for another bundle never delivered.
//
// The announcement other processes need is therefore made by the adapter's
// privileged foothold inside BMS, libapk_installer
// (oh_adapter_publish_package_event, called from
// base_bundle_installer.cpp.patch after an APK install / update and after any
// uninstall), under the adapter namespace with no subscriber restriction.
// Both sets are subscribed: adapter.event.* for other packages, usual.event.*
// for the self case, which BMS still delivers directly.
// ---------------------------------------------------------------------------
// adapter.event.SETTING_CHANGED rides the same subscription: the Settings
// write announcement (content_provider_datashare_design_v2 ch.10, D) -- a
// normal HAP cannot observe settingsdata itself, so each writer publishes.
constexpr const char* kSettingChangedEvent = "adapter.event.SETTING_CHANGED";
// OH's time-zone change also rides it (2026-11-13): AOSP's time-zone owner
// writes persist.sys.timezone and calls IApplicationThread.updateTimeZone in
// every process; here each app process syncs the property from OH's
// persist.time.timezone and resets its java.util.TimeZone default.
constexpr const char* kTimeZoneChangedEvent = "usual.event.TIMEZONE_CHANGED";

const char* const kPackageEvents[] = {
    "adapter.event.PACKAGE_ADDED",
    "adapter.event.PACKAGE_REMOVED",
    "adapter.event.PACKAGE_CHANGED",
    "usual.event.PACKAGE_ADDED",
    "usual.event.PACKAGE_REMOVED",
    "usual.event.PACKAGE_CHANGED",
    kSettingChangedEvent,
    kTimeZoneChangedEvent,
};

// ---------------------------------------------------------------------------
// Time zone (2026-11-13).  zygote seeds persist.sys.timezone from OH's
// persist.time.timezone at boot (zygote.cfg + seedDerivedProperties); the
// value changes at runtime, so:
//   - SyncTimeZoneProperty: OH persist.time.timezone -> persist.sys.timezone
//     in the shared property area (bionic's localtime re-reads it per call);
//   - ResetJavaTimeZone: java.util.TimeZone.setDefault(null), exactly AOSP's
//     ApplicationThread.updateTimeZone, so the next getDefault() re-reads it.
// Done on every TIMEZONE_CHANGED and once at process start (a change while no
// app process ran would otherwise leave the seeded value stale).
// ---------------------------------------------------------------------------
constexpr const char* kTimeZoneProp = "persist.sys.timezone";

bool SyncTimeZoneProperty(const char* why) {
    const std::string tz = OHOS::system::GetParameter("persist.time.timezone", "");
    if (tz.empty()) {
        LOGW("timezone: OH persist.time.timezone unset (%{public}s)", why);
        return false;
    }
    std::lock_guard<std::mutex> lk(g_nonceMu);
    if (!ResolveNonceSymbols()) return false;
    const prop_info* pi = g_propFind(kTimeZoneProp);
    if (pi == nullptr) {
        LOGE("timezone: %{public}s not seeded by zygote -- cannot follow OH %{public}s (%{public}s)",
             kTimeZoneProp, tz.c_str(), why);
        return false;
    }
    char cur[PROP_VALUE_MAX] = {0};
    g_propGet(kTimeZoneProp, cur);
    if (tz == cur) return true;
    const int rc = g_propUpdate(const_cast<prop_info*>(pi), tz.c_str(), static_cast<unsigned int>(tz.size()));
    if (rc != 0) {
        LOGE("timezone: __system_property_update(%{public}s=%{public}s) rc=%{public}d (%{public}s)",
             kTimeZoneProp, tz.c_str(), rc, why);
        return false;
    }
    LOGI("timezone: %{public}s %{public}s -> %{public}s (%{public}s)", kTimeZoneProp, cur, tz.c_str(), why);
    return true;
}

void ResetJavaTimeZone() {
    JNIEnv* env = AdapterBridge::getInstance().getEnv();
    if (!env) {
        LOGE("timezone: no JNIEnv on this thread; java.util.TimeZone default not reset");
        return;
    }
    jclass tzClass = env->FindClass("java/util/TimeZone");
    jmethodID setDefault = tzClass ? env->GetStaticMethodID(tzClass, "setDefault", "(Ljava/util/TimeZone;)V")
                                   : nullptr;
    if (setDefault == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("timezone: java.util.TimeZone.setDefault not found");
        if (tzClass) env->DeleteLocalRef(tzClass);
        return;
    }
    env->CallStaticVoidMethod(tzClass, setDefault, static_cast<jobject>(nullptr));
    if (env->ExceptionCheck()) {
        LOGE("timezone: TimeZone.setDefault(null) threw");
        env->ExceptionClear();
    }
    env->DeleteLocalRef(tzClass);
}

class PackageEventSubscriber : public OHOS::EventFwk::CommonEventSubscriber {
public:
    explicit PackageEventSubscriber(const OHOS::EventFwk::CommonEventSubscribeInfo& info)
        : OHOS::EventFwk::CommonEventSubscriber(info) {}

    // Runs on an OH IPC thread.
    void OnReceiveEvent(const OHOS::EventFwk::CommonEventData& data) override {
        const OHOS::AAFwk::Want& want = data.GetWant();
        const std::string action = want.GetAction();
        if (action == kSettingChangedEvent) {
            // Not a package change: hand the key name to the DataShare bridge.
            DataShareNotifySettingChanged(data.GetData());
            return;
        }
        if (action == kTimeZoneChangedEvent) {
            SyncTimeZoneProperty(kTimeZoneChangedEvent);
            ResetJavaTimeZone();
            return;
        }
        const std::string bundleName = want.GetElement().GetBundleName();
        size_t evicted;
        if (bundleName.empty()) {
            evicted = OHBundleMgrClient::getInstance().clearBundleInfoCache();
        } else {
            evicted = OHBundleMgrClient::getInstance().evictBundle(bundleName);
        }
        LOGI("evict %{public}s on %{public}s (%{public}zu native entries)",
             bundleName.empty() ? "<all>" : bundleName.c_str(), action.c_str(), evicted);
        NotifyJava(action, bundleName);
        BumpNonce(action.c_str());
    }
};

// ---------------------------------------------------------------------------
// Source 2: permission state of our own HAP token.  RegisterSelf... is the
// non-system-app face (accesstoken_manager_service.cpp: only checks the scope
// names the caller's own token); the token itself was installed by zygote-x
// SetSelfTokenID(accessTokenIdEx) before any app code ran (oh_os_Zygote.cpp).
// An empty permList means every permission (callback_manager.cpp
// CalledAccordingToPermLlist).
// ---------------------------------------------------------------------------
class SelfPermStateCallback
    : public OHOS::Security::AccessToken::PermStateChangeCallbackCustomize {
public:
    explicit SelfPermStateCallback(const OHOS::Security::AccessToken::PermStateChangeScope& scope)
        : PermStateChangeCallbackCustomize(scope) {}

    void PermStateChangeCallback(OHOS::Security::AccessToken::PermStateChangeInfo& result) override {
        LOGI("permission %{public}s changed (type=%{public}d, token=%{public}u)",
             result.permissionName.c_str(), result.permStateChangeType, result.tokenID);
        BumpNonce(result.permissionName.c_str());
    }
};

std::mutex g_startMu;
std::shared_ptr<PackageEventSubscriber> g_pkgSubscriber;
std::shared_ptr<SelfPermStateCallback> g_permCallback;
bool g_cesUp = false;
bool g_permUp = false;
bool g_nonceForcedDisabled = false;

bool SubscribePackageEvents() {
    OHOS::EventFwk::MatchingSkills skills;
    for (const char* ev : kPackageEvents) skills.AddEvent(ev);
    OHOS::EventFwk::CommonEventSubscribeInfo info(skills);
    auto sub = std::make_shared<PackageEventSubscriber>(info);
    if (!OHOS::EventFwk::CommonEventManager::SubscribeCommonEvent(sub)) {
        LOGE("CES subscribe failed (adapter.event/usual.event PACKAGE_ADDED/REMOVED/CHANGED)");
        return false;
    }
    g_pkgSubscriber = sub;
    LOGI("subscribed adapter.event/usual.event PACKAGE_ADDED/REMOVED/CHANGED");
    return true;
}

bool RegisterSelfPermCallback() {
    using namespace OHOS::Security::AccessToken;
    const AccessTokenID self = static_cast<AccessTokenID>(GetSelfTokenID());
    if (self == 0) {
        LOGE("self token id is 0 -- zygote did not SetSelfTokenID; no permission source");
        return false;
    }
    PermStateChangeScope scope;
    scope.tokenIDs.push_back(self);
    // scope.permList left empty: all permissions.
    auto cb = std::make_shared<SelfPermStateCallback>(scope);
    const int32_t rc = AccessTokenKit::RegisterSelfPermStateChangeCallback(cb);
    if (rc != 0) {
        LOGE("RegisterSelfPermStateChangeCallback(token=%{public}u) rc=%{public}d", self, rc);
        return false;
    }
    g_permCallback = cb;
    LOGI("registered self permission-state callback (token=%{public}u)", self);
    return true;
}

}  // namespace

void AdapterNonceBump(const char* key, const char* why) { WriteNonce(key, FreshNonce(), why); }

void AdapterNonceDisable(const char* key, const char* why) { WriteNonce(key, kNonceDisabled, why); }

bool PackageCacheInvalidatorStart() {
    std::lock_guard<std::mutex> lk(g_startMu);
    const bool wasComplete = g_cesUp && g_permUp;
    if (!g_cesUp) {
        g_cesUp = SubscribePackageEvents();
        // Once per process: catch a time-zone change made while no app ran.
        if (SyncTimeZoneProperty("process start")) ResetJavaTimeZone();
    }
    if (!g_permUp) g_permUp = RegisterSelfPermCallback();
    if (g_cesUp && g_permUp) {
        // Both PMS duties are covered: publish a fresh nonce so this process
        // (and any process that saw a stale one) starts from a clean cache.
        // Once, on the transition -- Start is reached from both connect() and
        // the cache's retry path, and a second bump for the same event is
        // just a wasted invalidation (measured 2026-09-16: two bumps per
        // process start).
        if (!wasComplete) BumpNonce("change sources up");
        g_nonceForcedDisabled = false;
    } else if (!g_nonceForcedDisabled) {
        // A source is missing, so nothing can promise invalidation: park the
        // AOSP caches system-wide, the state disableSystemWide writes.  It is
        // systemic (every app process registers the same way), hence loud.
        LOGE("change sources incomplete (ces=%{public}d perm=%{public}d): forcing "
             "%{public}s to NONCE_DISABLED", g_cesUp, g_permUp, kPackageInfoNonceKey);
        g_nonceForcedDisabled = WriteNonce(kPackageInfoNonceKey, kNonceDisabled, "change sources incomplete");
        WriteNonce(kPackagesForUidNonceKey, kNonceDisabled, "change sources incomplete");
    }
    return g_cesUp;
}

bool PackageCacheInvalidatorReady() {
    std::lock_guard<std::mutex> lk(g_startMu);
    return g_cesUp;
}

void PackageCacheBindJava(JNIEnv* env, jclass pmClass) {
    if (!env || !pmClass) return;
    jmethodID m = env->GetStaticMethodID(pmClass, "onPackageChanged",
                                         "(Ljava/lang/String;Ljava/lang/String;)V");
    if (m == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGW("PackageManagerAdapter.onPackageChanged not found -- runtime jar predates "
             "the package cache invalidator; resolver tables will not be evicted");
        return;
    }
    g_pmClass = static_cast<jclass>(env->NewGlobalRef(pmClass));
    g_onPackageChanged = m;
    LOGI("bound PackageManagerAdapter.onPackageChanged");
}

}  // namespace oh_adapter
