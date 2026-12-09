/*
 * oh_screenlock_client.cpp
 *
 * JNI backend for adapter.trust.TrustManagerAdapter (liboh_adapter_bridge.so,
 * stage module TRUST).  Runs IN THE APP PROCESS with the app's token and asks
 * the OH ScreenLock system ability (SA SCREENLOCK_SERVICE_ID = 3704, process
 * foundation, run-on-create) two questions:
 *
 *   nativeIsScreenLocked -> IS_SCREEN_LOCKED (code 0): is the lock screen up
 *   nativeIsSecureMode   -> IS_SECURE_MODE   (code 1): does the user have a PIN
 *                                                      credential (GetSecure)
 *
 * These are the two codes ScreenLockManagerStub serves with no system-app and
 * no permission check (OnIsScreenLocked / OnGetSecure call IsScreenLocked() /
 * GetSecure() directly; the API-9 codes IS_LOCKED / IS_DEVICE_LOCKED /
 * IS_USER_SCREEN_LOCKED reject a non-system HAP).  An Android app here is a
 * normal HAP (APL normal, isSystemApp false), so only these two can answer.
 *
 * Wire format: a port of ScreenLockManagerProxy::IsScreenLockedInner +
 * IsScreenLocked / GetSecure (base/theme/screenlock_mgr/frameworks/native/src/
 * screenlock_manager_proxy.cpp): interface token
 * u"ohos.screenlock.ScreenLockManagerInterface" (ScreenLockManagerInterface
 * DECLARE_INTERFACE_DESCRIPTOR), synchronous SendRequest, reply = one bool.
 * Only the core ipc + samgr kits are used, so no screenlock oh-kit module is
 * needed.  Unlike the proxy (which turns a failed request into "false"), the
 * failures are handed back as negative codes, so Java can tell "not locked"
 * from "could not ask".
 *
 * See doc/design/sub-service/trust_adapter_design_v3.html (ch3).
 */

#include <jni.h>

#include <mutex>
#include <string>

#include "iremote_object.h"
#include "iservice_registry.h"
#include "message_option.h"
#include "message_parcel.h"
#include "system_ability_definition.h"

#define LOG_TAG "OH_ScreenLockJni"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace {

// ScreenLockServerIpcInterfaceCode (services/include/screenlock_server_ipc_interface_code.h)
constexpr uint32_t kIsScreenLocked = 0;   // IS_SCREEN_LOCKED
constexpr uint32_t kIsSecureMode = 1;     // IS_SECURE_MODE

// Java-visible failure codes (all < 0; 0 / 1 are the answers).
constexpr jint kNoSamgr = -1;
constexpr jint kNoService = -2;
constexpr jint kWriteFailed = -3;
constexpr jint kSendFailed = -4;
constexpr jint kReadFailed = -5;

const std::u16string kDescriptor = u"ohos.screenlock.ScreenLockManagerInterface";

std::mutex gRemoteLock;
OHOS::sptr<OHOS::IRemoteObject> gRemote;

jint Remote(OHOS::sptr<OHOS::IRemoteObject>& out) {
    std::lock_guard<std::mutex> lock(gRemoteLock);
    if (gRemote == nullptr) {
        auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
        if (samgr == nullptr) {
            LOGW("screenlock: no SystemAbilityManager");
            return kNoSamgr;
        }
        // CheckSystemAbility: no wait / load; the SA is run-on-create in foundation.
        gRemote = samgr->CheckSystemAbility(OHOS::SCREENLOCK_SERVICE_ID);
        if (gRemote == nullptr) {
            LOGW("screenlock: SA %{public}d not available", OHOS::SCREENLOCK_SERVICE_ID);
            return kNoService;
        }
    }
    out = gRemote;
    return 0;
}

void DropRemote() {
    std::lock_guard<std::mutex> lock(gRemoteLock);
    gRemote = nullptr;
}

jint QueryBool(uint32_t code) {
    OHOS::sptr<OHOS::IRemoteObject> remote;
    jint rc = Remote(remote);
    if (rc != 0) return rc;
    OHOS::MessageParcel data;
    OHOS::MessageParcel reply;
    OHOS::MessageOption option;
    if (!data.WriteInterfaceToken(kDescriptor)) {
        LOGW("screenlock: WriteInterfaceToken failed (code %{public}u)", code);
        return kWriteFailed;
    }
    int32_t ret = remote->SendRequest(code, data, reply, option);
    if (ret != OHOS::ERR_NONE) {
        LOGW("screenlock: SendRequest(%{public}u) failed ret=%{public}d", code, ret);
        DropRemote();   // the SA may have restarted: look it up again next time
        return kSendFailed;
    }
    bool value = false;
    if (!reply.ReadBool(value)) {
        LOGW("screenlock: reply of %{public}u has no bool", code);
        return kReadFailed;
    }
    return value ? 1 : 0;
}

}  // namespace

extern "C" {

JNIEXPORT jint JNICALL
Java_adapter_trust_TrustManagerAdapter_nativeIsScreenLocked(JNIEnv*, jclass) {
    return QueryBool(kIsScreenLocked);
}

JNIEXPORT jint JNICALL
Java_adapter_trust_TrustManagerAdapter_nativeIsSecureMode(JNIEnv*, jclass) {
    return QueryBool(kIsSecureMode);
}

}  // extern "C"
