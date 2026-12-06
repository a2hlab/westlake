// MediaResourceManagerAdapter — in-process "media.resource_manager"
// (video_decode_adapter_design.html ch5).
//
// android::MediaCodec::init() hard-depends on this service: its first step is
// ResourceManagerServiceProxy::init(), which waits for "media.resource_manager"
// and returns UNKNOWN_ERROR when the lookup yields nothing — before any codec
// backend is even considered (measured 2026-09-20: "Fatal error: failed to
// initialize ResourceManager (err=-2147483648)").
//
// Subclasses the real AOSP NDK-AIDL BnResourceManagerService; the Bn/Bp bodies
// ship exported in libmedia.so, the generated headers are vendored under
// media/gen-aidl (origin.txt).  Those headers MUST come from the same AOSP
// release as libmedia.so: the headers fix this class's vtable and the
// parcelable layouts, libmedia.so's onTransact dispatches by them (AOSP 17
// inserted updateResource at slot 2 and dropped ClientConfigParcel.isHardware).
//
// Semantics: the full IResourceManagerService contract (AOSP 17, 17 methods),
// bookkept for THIS process.  Android's service arbitrates across processes by
// ActivityManager priority; here every Android app is its own process and there
// is no cross-process media arbiter on OpenHarmony — the av_codec service
// enforces instance limits itself and refuses creation when exceeded.  So:
//   * addResource / updateResource / removeResource / removeClient keep the
//     per-client resource table exactly as the AOSP service does (merge /
//     replace by type/subType/id);
//   * reclaimResource() follows the AOSP rule that a caller can never reclaim
//     from a process of equal or higher priority: every client here is the
//     caller's own process, so it answers false (nothing lower-priority);
//   * markClientForPendingRemoval + reclaimResourcesFromClientsPendingRemoval
//     really reclaim: the marked clients' IResourceManagerClient::reclaimResource
//     is invoked and, on success, their resources are dropped — this is the
//     path MediaCodec::init() takes on every new codec to free codecs whose
//     asynchronous release is still pending;
//   * getMediaResourceUsageReport / registerSystemResource /
//     checkResourceAvailability follow AOSP 17 ResourceManagerServiceNew
//     (ResourceTracker + DefaultResourceModel): usage summed by type, the
//     global pool as registered by MediaCodec, availability = pool - hardware
//     usage >= needed;
//   * config / overridePid / overrideProcessInfo / notifyClient* record state
//     and have no cross-process effect.
// One instance per process (all MediaCodec objects share the same table).
#pragma once

#include <aidl/android/media/BnResourceManagerService.h>
#include <binder/IBinder.h>
#include <utils/StrongPointer.h>

#include <map>
#include <mutex>
#include <string>
#include <vector>

namespace adapter {
namespace media {

class MediaResourceManagerAdapter : public ::aidl::android::media::BnResourceManagerService {
public:
    using ClientInfoParcel = ::aidl::android::media::ClientInfoParcel;
    using ClientConfigParcel = ::aidl::android::media::ClientConfigParcel;
    using MediaResourceParcel = ::aidl::android::media::MediaResourceParcel;
    using MediaResourcePolicyParcel = ::aidl::android::media::MediaResourcePolicyParcel;
    using IResourceManagerClient = ::aidl::android::media::IResourceManagerClient;

    // Process-wide instance as a libbinder IBinder (what OhNativeServiceManager
    // hands to AServiceManager_waitForService callers).  The returned sp keeps
    // both the ABBinder and the service object alive.
    static ::android::sp<::android::IBinder> platformBinder();

    MediaResourceManagerAdapter();

    ::ndk::ScopedAStatus config(const std::vector<MediaResourcePolicyParcel>& policies) override;
    ::ndk::ScopedAStatus addResource(const ClientInfoParcel& clientInfo,
                                     const std::shared_ptr<IResourceManagerClient>& client,
                                     const std::vector<MediaResourceParcel>& resources) override;
    ::ndk::ScopedAStatus updateResource(const ClientInfoParcel& clientInfo,
                                        const std::vector<MediaResourceParcel>& resources) override;
    ::ndk::ScopedAStatus removeResource(const ClientInfoParcel& clientInfo,
                                        const std::vector<MediaResourceParcel>& resources) override;
    ::ndk::ScopedAStatus removeClient(const ClientInfoParcel& clientInfo) override;
    ::ndk::ScopedAStatus reclaimResource(const ClientInfoParcel& clientInfo,
                                         const std::vector<MediaResourceParcel>& resources,
                                         bool* reclaimed) override;
    ::ndk::ScopedAStatus overridePid(int32_t originalPid, int32_t newPid) override;
    ::ndk::ScopedAStatus overrideProcessInfo(const std::shared_ptr<IResourceManagerClient>& client,
                                             int32_t pid, int32_t procState, int32_t oomScore) override;
    ::ndk::ScopedAStatus markClientForPendingRemoval(const ClientInfoParcel& clientInfo) override;
    ::ndk::ScopedAStatus reclaimResourcesFromClientsPendingRemoval(int32_t pid) override;
    ::ndk::ScopedAStatus notifyClientCreated(const ClientInfoParcel& clientInfo) override;
    ::ndk::ScopedAStatus notifyClientStarted(const ClientConfigParcel& clientConfig) override;
    ::ndk::ScopedAStatus notifyClientStopped(const ClientConfigParcel& clientConfig) override;
    ::ndk::ScopedAStatus notifyClientConfigChanged(const ClientConfigParcel& clientConfig) override;
    ::ndk::ScopedAStatus getMediaResourceUsageReport(std::vector<MediaResourceParcel>* resources) override;
    ::ndk::ScopedAStatus registerSystemResource(const std::vector<MediaResourceParcel>& resources) override;
    ::ndk::ScopedAStatus checkResourceAvailability(const std::vector<MediaResourceParcel>& resourcesNeeded,
                                                   bool* available) override;

private:
    struct ClientEntry {
        ClientInfoParcel info;
        std::shared_ptr<IResourceManagerClient> client;
        std::vector<MediaResourceParcel> resources;   // merged by (type, subType, id)
        bool pendingRemoval = false;
        bool started = false;
    };

    // Key: (pid, clientId) — clientId is MediaCodec's ResourceManagerClient
    // address, unique within a process (MediaCodec.cpp getId()).
    using ClientKey = std::pair<int32_t, int64_t>;

    static void mergeResources(std::vector<MediaResourceParcel>& into,
                               const std::vector<MediaResourceParcel>& add);
    static void subtractResources(std::vector<MediaResourceParcel>& from,
                                  const std::vector<MediaResourceParcel>& sub);
    // ResourceList::update: replace the value of a matching entry (value 0
    // removes it), append unmatched entries.
    static void updateResources(std::vector<MediaResourceParcel>& into,
                                const std::vector<MediaResourceParcel>& upd);
    // calculateResourceDifference: per type, from - what (types only in
    // "what" come out negative).
    static std::vector<MediaResourceParcel> resourceDifference(
            const std::vector<MediaResourceParcel>& from,
            const std::vector<MediaResourceParcel>& what);
    std::vector<MediaResourceParcel> usageReport_l() const;
    static std::string describe(const std::vector<MediaResourceParcel>& resources);

    mutable std::mutex mLock;
    std::map<ClientKey, ClientEntry> mClients;
    std::map<std::string, std::string> mPolicies;
    std::map<int32_t, int32_t> mPidOverrides;                       // originalPid -> newPid
    struct ProcessInfo { int32_t procState; int32_t oomScore; };
    std::map<int32_t, ProcessInfo> mProcessInfoOverrides;            // pid -> info
    std::vector<MediaResourceParcel> mSystemResources;               // registerSystemResource pool
};

}  // namespace media
}  // namespace adapter
