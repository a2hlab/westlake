/*
 * oh_battery_client.cpp
 *
 * JNI backend for adapter.battery.BatteryState (liboh_adapter_bridge.so, stage module BATTERY; R-ADP-073 part B).
 * Runs IN THE APP PROCESS with the app's token and reads OH's battery state from BatteryService (SA
 * POWER_MANAGER_BATT_SERVICE_ID = 3302, process powermgr, run-on-create) on demand:
 *
 *   nativeGetBatteryInfo -> GetCapacity / GetChargingStatus / GetHealthStatus / GetPluggedType / GetVoltage /
 *                           GetPresent / GetBatteryTemperature / GetTechnology / GetCapacityLevel / GetNowCurrent /
 *                           GetCurrentAverage, as one JSON object (battery_srv_wire.h)
 *
 * These are the getters BatteryService serves a normal HAP; an Android app here is one (APL normal, not a system
 * app).  OH's usual.event.BATTERY_CHANGED is not sticky and CES hands sticky events to system apps only, so this is
 * the only way an app learns the state before OH's next battery change.
 *
 * Wire format: battery_srv_wire.h, a port of the generated BatterySrvProxy.  Only the core ipc + samgr kits are
 * used, so no battery oh-kit module is needed (as TRUST, oh_screenlock_client.cpp).
 */

#include <jni.h>

#include <mutex>
#include <string>

#include "iremote_object.h"
#include "iservice_registry.h"
#include "message_option.h"
#include "message_parcel.h"
#include "system_ability_definition.h"

#include "battery_srv_wire.h"

#define LOG_TAG "OH_BatteryJni"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace {

std::mutex gRemoteLock;
OHOS::sptr<OHOS::IRemoteObject> gRemote;

OHOS::sptr<OHOS::IRemoteObject> Remote() {
    std::lock_guard<std::mutex> lock(gRemoteLock);
    if (gRemote == nullptr) {
        auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
        if (samgr == nullptr) {
            LOGW("battery: no SystemAbilityManager");
            return nullptr;
        }
        // CheckSystemAbility: no wait / load; the SA is run-on-create in powermgr.
        gRemote = samgr->CheckSystemAbility(OHOS::POWER_MANAGER_BATT_SERVICE_ID);
        if (gRemote == nullptr) {
            LOGW("battery: SA %{public}d not available", OHOS::POWER_MANAGER_BATT_SERVICE_ID);
        }
    }
    return gRemote;
}

void DropRemote() {
    std::lock_guard<std::mutex> lock(gRemoteLock);
    gRemote = nullptr;
}

}  // namespace

extern "C" {

/** The battery state as JSON (battery_srv_wire.h), or null when BatteryService could not be reached at all. */
JNIEXPORT jstring JNICALL
Java_adapter_battery_BatteryState_nativeGetBatteryInfo(JNIEnv* env, jclass) {
    OHOS::sptr<OHOS::IRemoteObject> remote = Remote();
    if (remote == nullptr) return nullptr;
    bool sendFailed = false;
    auto send = [&](uint32_t code, OHOS::MessageParcel& reply) -> int32_t {
        OHOS::MessageParcel data;
        OHOS::MessageOption option(OHOS::MessageOption::TF_SYNC);
        if (!data.WriteInterfaceToken(std::u16string(oh_adapter::kBatterySrvDescriptor))) {
            LOGW("battery: WriteInterfaceToken failed (code %{public}u)", code);
            return -1;
        }
        int32_t ret = remote->SendRequest(code, data, reply, option);
        if (ret != OHOS::ERR_NONE) {
            LOGW("battery: SendRequest(%{public}u) failed ret=%{public}d", code, ret);
            sendFailed = true;
        }
        return ret;
    };
    int failures = 0;
    std::string json = oh_adapter::BatteryInfoJson<OHOS::MessageParcel>(send, &failures);
    if (sendFailed) DropRemote();   // the SA may have restarted: look it up again next time
    if (failures > 0) LOGW("battery: %{public}d of 11 getters did not answer", failures);
    return env->NewStringUTF(json.c_str());
}

}  // extern "C"
