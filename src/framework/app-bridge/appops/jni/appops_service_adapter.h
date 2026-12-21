/*
 * appops_service_adapter.h
 *
 * In-process native Tier-A "appops" service: subclasses AOSP libpermission's
 * ::android::BnAppOpsService and routes native C++ AppOpsManager checks and
 * accounting (used by libaudioclient, libmedia, libcamera_client, and NDK
 * multimedia stacks) to the OpenHarmony access_token subsystem
 * (AccessTokenKit + PrivacyKit).
 *
 * Why this exists: OhNativeServiceManager already lists "appops" in
 * kTierANames[], but OhNativeSmCreateService previously had no "appops" branch
 * and returned nullptr. AOSP libpermission's AppOpsManager::getService()
 * responds to a null checkService("appops") by looping sleep(1) for >10s on
 * the calling thread ("Waiting for app ops service ... giving up"), stalling
 * app startup and triggering OHOS AMS 10s LIFECYCLE_TIMEOUT kills.
 *
 * No-Stub contract: real AccessTokenKit gating (PERMISSION_GRANTED ->
 * MODE_ALLOWED, PERMISSION_DENIED -> MODE_IGNORED, unresolved token/error ->
 * MODE_ERRORED fail-closed) + real PrivacyKit accounting, in exact parity with
 * adapter.appops.AppOpsManagerAdapter.
 */
#ifndef ADAPTER_APPOPS_APPOPS_SERVICE_ADAPTER_H
#define ADAPTER_APPOPS_APPOPS_SERVICE_ADAPTER_H

#include <binder/IAppOpsService.h>
#include <binder/IBinder.h>
#include <utils/StrongPointer.h>

#include <atomic>
#include <cstdint>
#include <mutex>
#include <optional>
#include <string>
#include <vector>

namespace adapter {
namespace appops {

class AppOpsServiceAdapter : public ::android::BnAppOpsService {
public:
    // Process-wide singleton as a libbinder IBinder (intentionally leaked like
    // ThermalServiceAdapter::platformBinder so exit teardown cannot race).
    static ::android::sp<::android::IBinder> platformBinder();

    AppOpsServiceAdapter();
    ~AppOpsServiceAdapter() override;

    int32_t checkOperation(int32_t code, int32_t uid,
                           const ::android::String16& packageName) override;
    int32_t checkOperationForDevice(int32_t code, int32_t uid,
                                    const ::android::String16& packageName,
                                    const std::optional<::android::String16>& attributionTag,
                                    int32_t deviceId) override;
    int32_t noteOperation(int32_t code, int32_t uid,
                          const ::android::String16& packageName,
                          const std::optional<::android::String16>& attributionTag,
                          bool shouldCollectAsyncNotedOp,
                          const ::android::String16& message,
                          bool shouldCollectMessage) override;
    int32_t startOperation(const ::android::sp<::android::IBinder>& token, int32_t code,
                           int32_t uid, const ::android::String16& packageName,
                           const std::optional<::android::String16>& attributionTag,
                           bool startIfModeDefault, bool shouldCollectAsyncNotedOp,
                           const ::android::String16& message,
                           bool shouldCollectMessage) override;
    void finishOperation(const ::android::sp<::android::IBinder>& token, int32_t code,
                         int32_t uid, const ::android::String16& packageName,
                         const std::optional<::android::String16>& attributionTag) override;
    void startWatchingMode(int32_t op, const ::android::String16& packageName,
                           const ::android::sp<::com::android::internal::app::IAppOpsCallback>& callback) override;
    void stopWatchingMode(
            const ::android::sp<::com::android::internal::app::IAppOpsCallback>& callback) override;
    int32_t permissionToOpCode(const ::android::String16& permission) override;
    int32_t checkAudioOperation(int32_t code, int32_t usage, int32_t uid,
                                const ::android::String16& packageName) override;
    void setCameraAudioRestriction(int32_t mode) override;
    bool shouldCollectNotes(int32_t opCode) override;
    void startWatchingModeWithFlags(
            int32_t op, const ::android::String16& packageName, int32_t flags,
            const ::android::sp<::com::android::internal::app::IAppOpsCallback>& callback) override;

private:
    struct WatcherEntry {
        int32_t op;
        std::string packageName;
        int32_t flags;
        ::android::sp<::com::android::internal::app::IAppOpsCallback> callback;
    };

    int32_t gate(int32_t code, int32_t uid, const std::string& packageName) const;

    mutable std::mutex watchersMu_;
    std::vector<WatcherEntry> watchers_;
    std::atomic<int32_t> cameraAudioRestriction_{0};
};

}  // namespace appops
}  // namespace adapter

#endif  // ADAPTER_APPOPS_APPOPS_SERVICE_ADAPTER_H
