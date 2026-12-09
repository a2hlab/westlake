/*
 * oh_thermal_bridge.cpp
 *
 * Plain-C++ core for the hotfix-C minimal thermal route.  See oh_thermal_bridge.h for
 * the contract.  PR #219 (Copilot ruling 2026-11-23): match AOSP, no liveness machinery.
 *
 * Acquires the OH thermal system-ability proxy per call (samgr CheckSystemAbility +
 * iface_cast<IThermalSrv>), holds it as a LOCAL strong ref across the OH IPC (so a
 * concurrent SA death cannot null it mid-call), holds NO lock across the IPC, and keeps
 * NO cache / death recipient / generation.  A failure (absent SA or any ErrCode) maps to
 * "not ready" (false); the adapter returns AOSP's HAL-not-ready result for the API.
 */

#include "oh_thermal_bridge.h"

#include <cstdint>

#include <iremote_object.h>

#include "iservice_registry.h"          // OHOS::SystemAbilityManagerClient
#include "system_ability_definition.h"  // POWER_MANAGER_THERMAL_SERVICE_ID
#include "ithermal_srv.h"               // OHOS::PowerMgr::IThermalSrv + iface_cast

// Log macros come from oh_adapter_log.h alone (see audio_policy_service_adapter.cpp for
// why a direct hilog/log.h include is avoided).
#undef LOG_TAG
#undef LOG_DOMAIN
#define LOG_TAG "OH_ThermalBridge"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace adapter {
namespace thermal {

namespace {

using OHOS::IRemoteObject;
using OHOS::sptr;
using OHOS::PowerMgr::IThermalSrv;

// Acquire a strong ref to the thermal SA proxy right now, or nullptr if the SA is absent.
// Per call: NO cache, NO death recipient, NO lock.  The returned sptr is held by the
// caller across the OH IPC, so a concurrent SA death cannot free the proxy under the call
// (null-safe).  This is the whole "liveness" check -- CheckSystemAbility returns the SA
// iff it is loaded and alive, so there is no stale "connected" latch to invalidate.
sptr<IThermalSrv> acquire() {
    sptr<OHOS::ISystemAbilityManager> sam =
            OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (sam == nullptr) {
        LOGW("acquire: no system ability manager");
        return nullptr;
    }
    sptr<IRemoteObject> remote = sam->CheckSystemAbility(OHOS::POWER_MANAGER_THERMAL_SERVICE_ID);
    if (remote == nullptr) {
        LOGW("acquire: thermal SA (%{public}d) not present", OHOS::POWER_MANAGER_THERMAL_SERVICE_ID);
        return nullptr;   // absent -> adapter returns AOSP HAL-not-ready (OK + NONE)
    }
    sptr<IThermalSrv> proxy = OHOS::iface_cast<IThermalSrv>(remote);
    if (proxy == nullptr) {
        LOGW("acquire: iface_cast<IThermalSrv> failed");
    }
    return proxy;
}

}  // namespace

bool OhThermalBridge::getThermalLevel(int* outLevel) {
    sptr<IThermalSrv> p = acquire();   // strong local ref held across the IPC (null-safe)
    if (p == nullptr) return false;    // SA absent -> adapter: AOSP HAL-not-ready (OK+NONE)
    int32_t level = 0;
    OHOS::ErrCode ec = p->GetThermalLevel(level);
    if (ec != OHOS::ERR_OK) {
        // Any failure -- including a transport death mid-call -- is "not ready"; the
        // adapter maps it to AOSP's HAL-not-ready result, never a crash.
        LOGW("GetThermalLevel failed ec=%{public}d -> OH thermal SA not ready", ec);
        return false;
    }
    if (outLevel != nullptr) *outLevel = static_cast<int>(level);
    return true;
}

}  // namespace thermal
}  // namespace adapter
