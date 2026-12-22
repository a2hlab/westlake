/*
 * appops_service_adapter.cpp
 *
 * See appops_service_adapter.h. Native Tier-A "appops" (::android::BnAppOpsService)
 * backed by OpenHarmony AccessTokenKit + PrivacyKit via oh_access_token_client.h.
 */

#include "appops_service_adapter.h"

#include "appops_op_map.h"
#include "oh_access_token_client.h"

// Log macros come from oh_adapter_log.h alone (direct hilog/log.h would expand OH
// log_c.h before the Bionic <syslog.h> guard; see thermal_service_adapter.cpp).
#undef LOG_TAG
#undef LOG_DOMAIN
#define LOG_TAG "OH_AppOpsSvcAdapter"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"

#include <utils/String8.h>

#include <algorithm>
#include <mutex>

namespace adapter {
namespace appops {

namespace {

std::string ToUtf8(const ::android::String16& s) {
    if (s.empty()) return std::string();
    ::android::String8 s8(s);
    return std::string(s8.c_str(), s8.size());
}

}  // namespace

::android::sp<::android::IBinder> AppOpsServiceAdapter::platformBinder() {
    static std::mutex sInitMu;
    static ::android::sp<AppOpsServiceAdapter>* sSingleton = nullptr;
    std::lock_guard<std::mutex> lk(sInitMu);
    if (sSingleton == nullptr) {
        // Intentionally leaked process-wide singleton (same pattern as
        // ThermalServiceAdapter::platformBinder).
        sSingleton = new ::android::sp<AppOpsServiceAdapter>(new AppOpsServiceAdapter());
    }
    return *sSingleton;
}

AppOpsServiceAdapter::AppOpsServiceAdapter() {
    LOGI("AppOpsServiceAdapter instantiated (native tier-A \"appops\" -> OH AccessTokenKit/PrivacyKit)");
}

AppOpsServiceAdapter::~AppOpsServiceAdapter() = default;

int32_t AppOpsServiceAdapter::gate(int32_t code, int32_t uid,
                                   const std::string& packageName) const {
    const int32_t mode = GateAppOp(code, uid, packageName,
            [](int32_t u, const std::string& pkg, const std::string& ohPerm) {
                return VerifyOhAccessToken(u, pkg, ohPerm);
            });
    if (mode == kModeErrored) {
        LOGW("gate(op=%{public}d, uid=%{public}d, pkg=%{public}s) -> MODE_ERRORED (fail-closed)",
             code, uid, packageName.c_str());
    }
    return mode;
}

int32_t AppOpsServiceAdapter::checkOperation(int32_t code, int32_t uid,
                                             const ::android::String16& packageName) {
    return gate(code, uid, ToUtf8(packageName));
}

int32_t AppOpsServiceAdapter::checkOperationForDevice(
        int32_t code, int32_t uid, const ::android::String16& packageName,
        const std::optional<::android::String16>& /*attributionTag*/, int32_t deviceId) {
    if (deviceId != 0) {
        LOGD("[PARTIAL] checkOperationForDevice(op=%{public}d, deviceId=%{public}d) answered as default device",
             code, deviceId);
    }
    return gate(code, uid, ToUtf8(packageName));
}

int32_t AppOpsServiceAdapter::noteOperation(
        int32_t code, int32_t uid, const ::android::String16& packageName,
        const std::optional<::android::String16>& /*attributionTag*/,
        bool /*shouldCollectAsyncNotedOp*/, const ::android::String16& /*message*/,
        bool /*shouldCollectMessage*/) {
    const int32_t mode = gate(code, uid, ToUtf8(packageName));
    if (mode == kModeAllowed) {
        for (const std::string& ohPerm : OhPermissionsForOp(code)) {
            AddOhPermissionUsedRecord(ohPerm, true);
        }
    }
    return mode;
}

int32_t AppOpsServiceAdapter::startOperation(
        const ::android::sp<::android::IBinder>& /*token*/, int32_t code, int32_t uid,
        const ::android::String16& packageName,
        const std::optional<::android::String16>& /*attributionTag*/,
        bool /*startIfModeDefault*/, bool /*shouldCollectAsyncNotedOp*/,
        const ::android::String16& /*message*/, bool /*shouldCollectMessage*/) {
    const int32_t mode = gate(code, uid, ToUtf8(packageName));
    if (mode == kModeAllowed) {
        for (const std::string& ohPerm : OhPermissionsForOp(code)) {
            StartOhUsingPermission(ohPerm);
        }
    }
    return mode;
}

void AppOpsServiceAdapter::finishOperation(
        const ::android::sp<::android::IBinder>& /*token*/, int32_t code, int32_t /*uid*/,
        const ::android::String16& /*packageName*/,
        const std::optional<::android::String16>& /*attributionTag*/) {
    for (const std::string& ohPerm : OhPermissionsForOp(code)) {
        StopOhUsingPermission(ohPerm);
    }
}

void AppOpsServiceAdapter::startWatchingMode(
        int32_t op, const ::android::String16& packageName,
        const ::android::sp<::com::android::internal::app::IAppOpsCallback>& callback) {
    startWatchingModeWithFlags(op, packageName, 0, callback);
}

void AppOpsServiceAdapter::startWatchingModeWithFlags(
        int32_t op, const ::android::String16& packageName, int32_t flags,
        const ::android::sp<::com::android::internal::app::IAppOpsCallback>& callback) {
    if (callback == nullptr) return;
    std::lock_guard<std::mutex> lk(watchersMu_);
    // Bound registry size to avoid unbounded growth from leaky callers.
    if (watchers_.size() >= 256) {
        LOGW("[PARTIAL] startWatchingModeWithFlags: watcher registry full (256), ignoring");
        return;
    }
    watchers_.push_back(WatcherEntry{op, ToUtf8(packageName), flags, callback});
}

void AppOpsServiceAdapter::stopWatchingMode(
        const ::android::sp<::com::android::internal::app::IAppOpsCallback>& callback) {
    if (callback == nullptr) return;
    ::android::IBinder* target = ::android::IInterface::asBinder(callback).get();
    std::lock_guard<std::mutex> lk(watchersMu_);
    watchers_.erase(
            std::remove_if(watchers_.begin(), watchers_.end(),
                           [target](const WatcherEntry& e) {
                               return ::android::IInterface::asBinder(e.callback).get() == target;
                           }),
            watchers_.end());
}

int32_t AppOpsServiceAdapter::permissionToOpCode(const ::android::String16& permission) {
    return PermissionToOpCode(ToUtf8(permission));
}

int32_t AppOpsServiceAdapter::checkAudioOperation(int32_t code, int32_t /*usage*/, int32_t uid,
                                                  const ::android::String16& packageName) {
    return gate(code, uid, ToUtf8(packageName));
}

void AppOpsServiceAdapter::setCameraAudioRestriction(int32_t mode) {
    cameraAudioRestriction_.store(mode, std::memory_order_relaxed);
    LOGD("[PARTIAL] setCameraAudioRestriction(mode=%{public}d)", mode);
}

bool AppOpsServiceAdapter::shouldCollectNotes(int32_t /*opCode*/) {
    return false;
}

}  // namespace appops
}  // namespace adapter
