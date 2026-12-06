/*
 * oh_session_registry.h
 *
 * Per-ability SceneBoard session record, filled from the AAFwk::SessionInfo that
 * OH AMS hands to IAbilityScheduler::ScheduleAbilityTransaction.
 *
 * Design: SceneBoard_Window_Bridge_design.html 5.1 (sessionInfo registration).
 *
 * Under SceneBoard the main window of an ability is NOT created by the client:
 * SCB creates the main SceneSession when the ability starts and AMS forwards it
 * to the ability's process as SessionInfo{sessionToken (ISession), identityToken,
 * persistentId}.  The window bridge (OhSceneSessionClient) later connects the
 * Android main window to that session with ISession::Connect.
 *
 * Update rules mirror OH's own client (UIAbility, 7.0.0.39):
 *   - identityToken is taken once, from the first SessionInfo of the ability
 *     (UIAbility::Init -> SetIdentityToken); SCB sets clientIdentityToken_ only on
 *     cold start and checks it on Foreground / Background / Disconnect.
 *   - sessionToken is refreshed by IAbilityScheduler::UpdateSessionToken
 *     (AbilityRecord::UpdateSessionInfo).
 *   - a different persistentId for the same ability token is a new session and
 *     replaces the record.
 *
 * Keyed by the OH ability token's raw address (the same key OhTokenRegistry uses
 * on the Java side).  Thread-safe: writers are AMS binder threads, readers are
 * the window bridge on the Java main thread.
 *
 * This header deliberately depends on ipc only, so window/jni can include it
 * without pulling the ability headers.
 */
#ifndef OH_ADAPTER_OH_SESSION_REGISTRY_H
#define OH_ADAPTER_OH_SESSION_REGISTRY_H

#include <cstdint>
#include <map>
#include <mutex>
#include <string>

#include "iremote_object.h"
#include "refbase.h"

namespace oh_adapter {

struct OhAbilitySessionRecord {
    OHOS::sptr<OHOS::IRemoteObject> sessionToken;  // ISession remote of the main SceneSession
    std::string identityToken;                     // passed back on Connect / Foreground / Background / Disconnect
    int32_t persistentId = 0;                      // SCB window id of the main session
};

class OhSessionRegistry {
public:
    static OhSessionRegistry& GetInstance();

    // Record the SessionInfo of one ScheduleAbilityTransaction.  Rejected (WARN,
    // nothing stored) when persistentId <= 0 or sessionToken is null.
    void Register(uint64_t tokenAddr, const OHOS::sptr<OHOS::IRemoteObject>& sessionToken,
                  const std::string& identityToken, int32_t persistentId);

    // IAbilityScheduler::UpdateSessionToken.  No-op (WARN) for an unknown token.
    void UpdateSessionToken(uint64_t tokenAddr, const OHOS::sptr<OHOS::IRemoteObject>& sessionToken);

    // Terminate transaction or ability token death.
    void Remove(uint64_t tokenAddr);

    // Copy of the record; false when the ability has no SessionInfo yet.
    bool Find(uint64_t tokenAddr, OhAbilitySessionRecord& out) const;

private:
    OhSessionRegistry() = default;
    OhSessionRegistry(const OhSessionRegistry&) = delete;
    OhSessionRegistry& operator=(const OhSessionRegistry&) = delete;

    mutable std::mutex mutex_;
    std::map<uint64_t, OhAbilitySessionRecord> records_;
};

}  // namespace oh_adapter

#endif  // OH_ADAPTER_OH_SESSION_REGISTRY_H
