// MediaResourceManagerAdapter — in-process "media.resource_manager"; see the
// header for the contract and its single-process semantic boundary.
#include "media_resource_manager_adapter.h"

#include <android/binder_ibinder.h>
#include <android/binder_libbinder.h>
#include <android/binder_status.h>

#include <algorithm>
#include <climits>
#include <cstdint>
#include <sstream>

// The NDK binder headers above pull in Bionic <syslog.h> (via
// android/binder_internal_logging.h), whose LOG_DEBUG / LOG_INFO macros would
// otherwise rewrite the identically named enumerators of OH hilog's LogLevel.
#undef LOG_DEBUG
#undef LOG_INFO
#include "hilog/log.h"
#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#define LOG_TAG "OH_MediaResMgr"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace adapter {
namespace media {

using ::aidl::android::media::MediaResourceSubType;
using ::aidl::android::media::MediaResourceType;
using ::ndk::ScopedAStatus;

namespace {

const char* typeName(MediaResourceType t) {
    switch (t) {
        case MediaResourceType::kSecureCodec:    return "secure-codec";
        case MediaResourceType::kNonSecureCodec: return "non-secure-codec";
        case MediaResourceType::kGraphicMemory:  return "graphic-memory";
        case MediaResourceType::kCpuBoost:       return "cpu-boost";
        case MediaResourceType::kBattery:        return "battery";
        case MediaResourceType::kDrmSession:     return "drm-session";
        default: break;
    }
    // AOSP 17 codec-availability resource ranges (MediaResourceType.aidl).
    if (t >= MediaResourceType::kHwResourceTypeMin && t <= MediaResourceType::kHwResourceTypeMax) return "hw-resource";
    if (t >= MediaResourceType::kSwResourceTypeMin && t <= MediaResourceType::kSwResourceTypeMax) return "sw-resource";
    return "unspecified";
}

// AOSP 17 MediaResourceSubType splits each codec domain into hardware and
// software (AOSP 14 had kAudioCodec / kVideoCodec / kImageCodec = 1 / 2 / 3).
const char* subTypeName(MediaResourceSubType s) {
    switch (s) {
        case MediaResourceSubType::kHwAudioCodec: return "audio";
        case MediaResourceSubType::kSwAudioCodec: return "audio";
        case MediaResourceSubType::kHwVideoCodec: return "video";
        case MediaResourceSubType::kSwVideoCodec: return "video";
        case MediaResourceSubType::kHwImageCodec: return "image";
        case MediaResourceSubType::kSwImageCodec: return "image";
        default:                                  return "-";
    }
}

// ClientConfigParcel lost its isHardware field in AOSP 17; the codec subtype
// carries it (MediaCodec.cpp toMediaResourceSubType(isHardware, domain)).
const char* hwSwName(MediaResourceSubType s) {
    switch (s) {
        case MediaResourceSubType::kHwAudioCodec:
        case MediaResourceSubType::kHwVideoCodec:
        case MediaResourceSubType::kHwImageCodec: return "hw";
        case MediaResourceSubType::kSwAudioCodec:
        case MediaResourceSubType::kSwVideoCodec:
        case MediaResourceSubType::kSwImageCodec: return "sw";
        default:                                  return "-";
    }
}

bool sameResource(const ::aidl::android::media::MediaResourceParcel& a,
                  const ::aidl::android::media::MediaResourceParcel& b) {
    return a.type == b.type && a.subType == b.subType && a.id == b.id;
}

}  // namespace

// ---------------------------------------------------------------------------
// Process-wide instance
// ---------------------------------------------------------------------------
::android::sp<::android::IBinder> MediaResourceManagerAdapter::platformBinder() {
    // Both statics live for the process: the service object and one strong
    // AIBinder over it (BnCInterface::asBinder() only keeps a weak reference,
    // so without this holder each lookup would mint a fresh ABBinder).
    static std::shared_ptr<MediaResourceManagerAdapter> sService =
            ::ndk::SharedRefBase::make<MediaResourceManagerAdapter>();
    static ::ndk::SpAIBinder sBinder = sService->asBinder();
    return AIBinder_toPlatformBinder(sBinder.get());
}

MediaResourceManagerAdapter::MediaResourceManagerAdapter() {
    LOGI("media.resource_manager: in-process instance created (pid %{public}d)", getpid());
}

// ---------------------------------------------------------------------------
// Resource list arithmetic — same rules as AOSP ResourceManagerService
// (merge clamps to [0, INT64_MAX]; an entry whose value reaches 0 is dropped).
// ---------------------------------------------------------------------------
void MediaResourceManagerAdapter::mergeResources(std::vector<MediaResourceParcel>& into,
                                                 const std::vector<MediaResourceParcel>& add) {
    for (const MediaResourceParcel& r : add) {
        bool found = false;
        for (MediaResourceParcel& have : into) {
            if (!sameResource(have, r)) continue;
            if (r.value < LLONG_MAX - have.value) {
                have.value += r.value;
                if (have.value < 0) have.value = 0;
            } else {
                have.value = LLONG_MAX;
            }
            found = true;
            break;
        }
        if (!found) into.push_back(r);
    }
}

void MediaResourceManagerAdapter::subtractResources(std::vector<MediaResourceParcel>& from,
                                                    const std::vector<MediaResourceParcel>& sub) {
    for (const MediaResourceParcel& r : sub) {
        for (auto it = from.begin(); it != from.end(); ++it) {
            if (!sameResource(*it, r)) continue;
            if (it->value > r.value) {
                it->value -= r.value;
            } else {
                from.erase(it);
            }
            break;
        }
    }
}

// AOSP 17 ResourceTracker::updateResource + ResourceList::update: negative
// values are ignored; a matching entry takes the new value, or is removed when
// the new value is 0; an unmatched entry is appended.
void MediaResourceManagerAdapter::updateResources(std::vector<MediaResourceParcel>& into,
                                                  const std::vector<MediaResourceParcel>& upd) {
    for (const MediaResourceParcel& r : upd) {
        if (r.value < 0) continue;
        bool found = false;
        for (auto it = into.begin(); it != into.end(); ++it) {
            if (!sameResource(*it, r)) continue;
            if (r.value == 0) {
                into.erase(it);
            } else {
                it->value = r.value;
            }
            found = true;
            break;
        }
        if (!found) into.push_back(r);
    }
}

// AOSP 17 ResourceManagerServiceUtils calculateResourceDifference: keyed by
// type only, ascending type order.
std::vector<MediaResourceManagerAdapter::MediaResourceParcel> MediaResourceManagerAdapter::resourceDifference(
        const std::vector<MediaResourceParcel>& from, const std::vector<MediaResourceParcel>& what) {
    std::map<MediaResourceType, MediaResourceParcel> diff;
    for (const MediaResourceParcel& r : from) diff[r.type] = r;
    for (const MediaResourceParcel& r : what) {
        diff[r.type].type = r.type;
        diff[r.type].value -= r.value;
    }
    std::vector<MediaResourceParcel> out;
    out.reserve(diff.size());
    for (const auto& kv : diff) out.push_back(kv.second);
    return out;
}

// AOSP 17 ResourceTracker::getMediaResourceUsageReport: every client's
// resources summed by type (saturating at INT64_MAX, never below 0).
std::vector<MediaResourceManagerAdapter::MediaResourceParcel> MediaResourceManagerAdapter::usageReport_l() const {
    std::map<MediaResourceType, MediaResourceParcel> usage;
    for (const auto& kv : mClients) {
        for (const MediaResourceParcel& r : kv.second.resources) {
            MediaResourceParcel& u = usage[r.type];
            u.type = r.type;
            int64_t value = u.value;
            if (r.value < INT64_MAX - value) {
                value += r.value;
                if (value < 0) value = 0;
            } else {
                value = INT64_MAX;
            }
            u.value = value;
        }
    }
    std::vector<MediaResourceParcel> out;
    out.reserve(usage.size());
    for (const auto& kv : usage) out.push_back(kv.second);
    return out;
}

std::string MediaResourceManagerAdapter::describe(const std::vector<MediaResourceParcel>& resources) {
    std::ostringstream os;
    for (size_t i = 0; i < resources.size(); ++i) {
        if (i) os << ", ";
        os << typeName(resources[i].type) << "/" << subTypeName(resources[i].subType)
           << "=" << resources[i].value;
    }
    return os.str();
}

// ---------------------------------------------------------------------------
// IResourceManagerService
// ---------------------------------------------------------------------------
ScopedAStatus MediaResourceManagerAdapter::config(const std::vector<MediaResourcePolicyParcel>& policies) {
    std::lock_guard<std::mutex> lock(mLock);
    for (const MediaResourcePolicyParcel& p : policies) {
        mPolicies[p.type] = p.value;
        LOGI("config %{public}s=%{public}s", p.type.c_str(), p.value.c_str());
    }
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::addResource(const ClientInfoParcel& clientInfo,
                                                       const std::shared_ptr<IResourceManagerClient>& client,
                                                       const std::vector<MediaResourceParcel>& resources) {
    std::lock_guard<std::mutex> lock(mLock);
    ClientEntry& e = mClients[ClientKey(clientInfo.pid, clientInfo.id)];
    e.info = clientInfo;
    if (client != nullptr) e.client = client;
    mergeResources(e.resources, resources);
    LOGI("addResource pid %{public}d client %{public}lld '%{public}s': +[%{public}s] -> [%{public}s]",
         clientInfo.pid, (long long)clientInfo.id, clientInfo.name.c_str(),
         describe(resources).c_str(), describe(e.resources).c_str());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::updateResource(const ClientInfoParcel& clientInfo,
                                                          const std::vector<MediaResourceParcel>& resources) {
    // Caller: MediaCodec::updateResourceUsage (resource needs re-queried after
    // configure / start / format change).  Unknown client = no-op, as in AOSP.
    std::lock_guard<std::mutex> lock(mLock);
    auto it = mClients.find(ClientKey(clientInfo.pid, clientInfo.id));
    if (it == mClients.end()) {
        LOGW("updateResource: unknown client pid %{public}d id %{public}lld",
             clientInfo.pid, (long long)clientInfo.id);
        return ScopedAStatus::ok();
    }
    updateResources(it->second.resources, resources);
    LOGI("updateResource pid %{public}d client %{public}lld: =[%{public}s] -> [%{public}s]",
         clientInfo.pid, (long long)clientInfo.id, describe(resources).c_str(),
         describe(it->second.resources).c_str());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::removeResource(const ClientInfoParcel& clientInfo,
                                                          const std::vector<MediaResourceParcel>& resources) {
    std::lock_guard<std::mutex> lock(mLock);
    auto it = mClients.find(ClientKey(clientInfo.pid, clientInfo.id));
    if (it == mClients.end()) {
        LOGW("removeResource: unknown client pid %{public}d id %{public}lld",
             clientInfo.pid, (long long)clientInfo.id);
        return ScopedAStatus::ok();
    }
    subtractResources(it->second.resources, resources);
    LOGI("removeResource pid %{public}d client %{public}lld: -[%{public}s] -> [%{public}s]",
         clientInfo.pid, (long long)clientInfo.id, describe(resources).c_str(),
         describe(it->second.resources).c_str());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::removeClient(const ClientInfoParcel& clientInfo) {
    std::lock_guard<std::mutex> lock(mLock);
    size_t n = mClients.erase(ClientKey(clientInfo.pid, clientInfo.id));
    LOGI("removeClient pid %{public}d client %{public}lld -> %{public}s (%{public}zu left)",
         clientInfo.pid, (long long)clientInfo.id, n ? "removed" : "unknown", mClients.size());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::reclaimResource(const ClientInfoParcel& clientInfo,
                                                           const std::vector<MediaResourceParcel>& resources,
                                                           bool* reclaimed) {
    // AOSP rule (ResourceManagerService::getAllClients_l /
    // getLowestPriorityBiggestClient_l): resources are only reclaimed from
    // processes of strictly lower priority than the caller.  Every client on
    // this table is the caller's own process, so there is never a candidate.
    // The av_codec service's own instance limit is the real cross-process gate;
    // MediaCodec surfaces its refusal as ERROR_INSUFFICIENT_RESOURCE after its
    // built-in retries, exactly as on Android when nothing can be reclaimed.
    std::lock_guard<std::mutex> lock(mLock);
    *reclaimed = false;
    LOGW("reclaimResource pid %{public}d client %{public}lld [%{public}s]: no lower-priority "
         "holder in this process (%{public}zu clients) -> false",
         clientInfo.pid, (long long)clientInfo.id, describe(resources).c_str(), mClients.size());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::overridePid(int32_t originalPid, int32_t newPid) {
    std::lock_guard<std::mutex> lock(mLock);
    if (newPid < 0) {
        mPidOverrides.erase(originalPid);
    } else {
        mPidOverrides[originalPid] = newPid;
    }
    LOGI("overridePid %{public}d -> %{public}d", originalPid, newPid);
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::overrideProcessInfo(
        const std::shared_ptr<IResourceManagerClient>& /*client*/, int32_t pid, int32_t procState,
        int32_t oomScore) {
    std::lock_guard<std::mutex> lock(mLock);
    mProcessInfoOverrides[pid] = ProcessInfo{procState, oomScore};
    LOGI("overrideProcessInfo pid %{public}d procState %{public}d oomScore %{public}d",
         pid, procState, oomScore);
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::markClientForPendingRemoval(const ClientInfoParcel& clientInfo) {
    std::lock_guard<std::mutex> lock(mLock);
    auto it = mClients.find(ClientKey(clientInfo.pid, clientInfo.id));
    if (it == mClients.end()) {
        LOGW("markClientForPendingRemoval: unknown client pid %{public}d id %{public}lld",
             clientInfo.pid, (long long)clientInfo.id);
        return ScopedAStatus::ok();
    }
    it->second.pendingRemoval = true;
    LOGI("markClientForPendingRemoval pid %{public}d client %{public}lld [%{public}s]",
         clientInfo.pid, (long long)clientInfo.id, describe(it->second.resources).c_str());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::reclaimResourcesFromClientsPendingRemoval(int32_t pid) {
    // Collect under the lock, call out without it: IResourceManagerClient::
    // reclaimResource() runs MediaCodec::reclaim(), which may block up to
    // 0.5 s and re-enters removeClient()/removeResource() on this object.
    std::vector<std::pair<ClientKey, std::shared_ptr<IResourceManagerClient>>> victims;
    {
        std::lock_guard<std::mutex> lock(mLock);
        for (const auto& kv : mClients) {
            if (kv.first.first == pid && kv.second.pendingRemoval && kv.second.client != nullptr) {
                victims.emplace_back(kv.first, kv.second.client);
            }
        }
    }
    LOGI("reclaimResourcesFromClientsPendingRemoval pid %{public}d: %{public}zu candidate(s)",
         pid, victims.size());
    for (const auto& v : victims) {
        bool ok = false;
        ScopedAStatus st = v.second->reclaimResource(&ok);
        LOGI("  client %{public}lld reclaim -> %{public}s%{public}s", (long long)v.first.second,
             ok ? "released" : "kept", st.isOk() ? "" : " (call failed)");
        if (ok) {
            std::lock_guard<std::mutex> lock(mLock);
            mClients.erase(v.first);
        }
    }
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::notifyClientCreated(const ClientInfoParcel& clientInfo) {
    std::lock_guard<std::mutex> lock(mLock);
    ClientEntry& e = mClients[ClientKey(clientInfo.pid, clientInfo.id)];
    e.info = clientInfo;
    LOGI("notifyClientCreated pid %{public}d client %{public}lld '%{public}s'",
         clientInfo.pid, (long long)clientInfo.id, clientInfo.name.c_str());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::notifyClientStarted(const ClientConfigParcel& cfg) {
    std::lock_guard<std::mutex> lock(mLock);
    auto it = mClients.find(ClientKey(cfg.clientInfo.pid, cfg.clientInfo.id));
    if (it != mClients.end()) it->second.started = true;
    LOGI("notifyClientStarted client %{public}lld %{public}s %{public}s %{public}s %{public}dx%{public}d",
         (long long)cfg.clientInfo.id, subTypeName(cfg.codecType), hwSwName(cfg.codecType),
         cfg.isEncoder ? "encoder" : "decoder", cfg.width, cfg.height);
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::notifyClientStopped(const ClientConfigParcel& cfg) {
    std::lock_guard<std::mutex> lock(mLock);
    auto it = mClients.find(ClientKey(cfg.clientInfo.pid, cfg.clientInfo.id));
    if (it != mClients.end()) it->second.started = false;
    LOGI("notifyClientStopped client %{public}lld", (long long)cfg.clientInfo.id);
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::notifyClientConfigChanged(const ClientConfigParcel& cfg) {
    LOGI("notifyClientConfigChanged client %{public}lld %{public}dx%{public}d",
         (long long)cfg.clientInfo.id, cfg.width, cfg.height);
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::getMediaResourceUsageReport(
        std::vector<MediaResourceParcel>* resources) {
    // AOSP 17 ResourceManagerServiceNew: null out-param is INVALID_OPERATION.
    // Caller: MediaCodec::getGloballyAvailableResources.
    if (resources == nullptr) return ScopedAStatus::fromStatus(STATUS_INVALID_OPERATION);
    std::lock_guard<std::mutex> lock(mLock);
    *resources = usageReport_l();
    LOGI("getMediaResourceUsageReport -> [%{public}s]", describe(*resources).c_str());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::registerSystemResource(
        const std::vector<MediaResourceParcel>& resources) {
    // DefaultResourceModel::registerSystemResource: the pool is replaced.
    // Caller: MediaCodec::ResourceManagerServiceProxy::registerGlobalResources_l,
    // only when CCodec::GetGloballyAvailableResources() is non-empty.
    std::lock_guard<std::mutex> lock(mLock);
    mSystemResources = resources;
    LOGI("registerSystemResource [%{public}s]", describe(resources).c_str());
    return ScopedAStatus::ok();
}

ScopedAStatus MediaResourceManagerAdapter::checkResourceAvailability(
        const std::vector<MediaResourceParcel>& resourcesNeeded, bool* available) {
    // DefaultResourceModel::checkResourceAvailability:
    //   available = pool - (current usage of hardware resource types)
    //   answer    = no type of (available - needed) is negative.
    // With nothing registered the pool is empty, so any need answers false.
    std::lock_guard<std::mutex> lock(mLock);
    std::vector<MediaResourceParcel> hwUsage;
    for (const MediaResourceParcel& r : usageReport_l()) {
        if (r.type >= MediaResourceType::kHwResourceTypeMin) hwUsage.push_back(r);
    }
    const std::vector<MediaResourceParcel> avail = resourceDifference(mSystemResources, hwUsage);
    const std::vector<MediaResourceParcel> left = resourceDifference(avail, resourcesNeeded);
    const bool ok = std::none_of(left.begin(), left.end(),
                                 [](const MediaResourceParcel& r) { return r.value < 0; });
    if (available) *available = ok;
    LOGI("checkResourceAvailability need [%{public}s] avail [%{public}s] -> %{public}s",
         describe(resourcesNeeded).c_str(), describe(avail).c_str(), ok ? "true" : "false");
    return ScopedAStatus::ok();
}

}  // namespace media
}  // namespace adapter
