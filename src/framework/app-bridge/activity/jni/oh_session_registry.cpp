/*
 * oh_session_registry.cpp
 *
 * See oh_session_registry.h.  Design: SceneBoard_Window_Bridge_design.html 5.1.
 */
#include "oh_session_registry.h"

#define LOG_TAG "OH_SessionRegistry"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {

OhSessionRegistry& OhSessionRegistry::GetInstance()
{
    static OhSessionRegistry instance;
    return instance;
}

void OhSessionRegistry::Register(uint64_t tokenAddr, const OHOS::sptr<OHOS::IRemoteObject>& sessionToken,
                                 const std::string& identityToken, int32_t persistentId)
{
    if (persistentId <= 0 || sessionToken == nullptr) {
        LOGW("Register: token=0x%{public}llx rejected (persistentId=%{public}d sessionToken=%{public}p)",
             static_cast<unsigned long long>(tokenAddr), persistentId, sessionToken.GetRefPtr());
        return;
    }
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = records_.find(tokenAddr);
    if (it == records_.end()) {
        OhAbilitySessionRecord rec;
        rec.sessionToken = sessionToken;
        rec.identityToken = identityToken;
        rec.persistentId = persistentId;
        records_.emplace(tokenAddr, std::move(rec));
        LOGI("Register: token=0x%{public}llx persistentId=%{public}d identityTokenLen=%{public}zu (new)",
             static_cast<unsigned long long>(tokenAddr), persistentId, identityToken.size());
        return;
    }
    OhAbilitySessionRecord& rec = it->second;
    if (rec.persistentId != persistentId) {
        // A different main session for the same ability: the old one is gone.
        LOGI("Register: token=0x%{public}llx persistentId %{public}d -> %{public}d, record replaced "
             "(identityTokenLen=%{public}zu)",
             static_cast<unsigned long long>(tokenAddr), rec.persistentId, persistentId,
             identityToken.size());
        rec.sessionToken = sessionToken;
        rec.identityToken = identityToken;
        rec.persistentId = persistentId;
        return;
    }
    if (rec.sessionToken != sessionToken) {
        // Same session, refreshed ISession remote.  identityToken stays the
        // first one, as UIAbility keeps it (set once at Init).
        LOGI("Register: token=0x%{public}llx persistentId=%{public}d sessionToken refreshed",
             static_cast<unsigned long long>(tokenAddr), persistentId);
        rec.sessionToken = sessionToken;
    }
}

void OhSessionRegistry::UpdateSessionToken(uint64_t tokenAddr, const OHOS::sptr<OHOS::IRemoteObject>& sessionToken)
{
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = records_.find(tokenAddr);
    if (it == records_.end()) {
        LOGW("UpdateSessionToken: token=0x%{public}llx has no session record, ignored",
             static_cast<unsigned long long>(tokenAddr));
        return;
    }
    if (sessionToken == nullptr) {
        LOGW("UpdateSessionToken: token=0x%{public}llx null sessionToken, record kept",
             static_cast<unsigned long long>(tokenAddr));
        return;
    }
    it->second.sessionToken = sessionToken;
    LOGI("UpdateSessionToken: token=0x%{public}llx persistentId=%{public}d sessionToken updated",
         static_cast<unsigned long long>(tokenAddr), it->second.persistentId);
}

void OhSessionRegistry::Remove(uint64_t tokenAddr)
{
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = records_.find(tokenAddr);
    if (it == records_.end()) {
        return;
    }
    LOGI("Remove: token=0x%{public}llx persistentId=%{public}d",
         static_cast<unsigned long long>(tokenAddr), it->second.persistentId);
    records_.erase(it);
}

bool OhSessionRegistry::Find(uint64_t tokenAddr, OhAbilitySessionRecord& out) const
{
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = records_.find(tokenAddr);
    if (it == records_.end()) {
        return false;
    }
    out = it->second;
    return true;
}

}  // namespace oh_adapter
