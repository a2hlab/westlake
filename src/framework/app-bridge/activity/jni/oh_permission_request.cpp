/*
 * oh_permission_request.cpp
 *
 * Native half of adapter.activity.PermissionRequestBridge
 * (implicit_intent_bridge_design.html 6.4, stage 2-a).
 *
 * Mirrors the Stage-model request path of access_token's
 * napi_request_permission.cpp:
 *   1. AccessTokenKit::GetSelfPermissionsState -> per-permission state plus the
 *      grant dialog component (PermissionGrantInfo);
 *   2. only when the overall answer is DYNAMIC_OPER, AMS RequestDialogService
 *      with the grant Want (permission list, states, caller token, callback);
 *   3. the dialog answers through an ITokenCallback remote object.  GrantResultStub
 *      below implements that wire (token_callback_stub.cpp) without pulling in
 *      the accesstoken TokenCallbackStub sources.
 *
 * Contract with Java: nativeRequest returns 0 when it has taken ownership of
 * the request, and then PermissionRequestBridge.onResult(id, int[]) is called
 * exactly once (synchronously when no dialog is needed, otherwise from an OH
 * binder thread).  A non-zero return means no callback will follow.
 */
#if !defined(OH_BRIDGE_STAGED) || (defined(OH_BRIDGE_MOD_ABILITY) && defined(OH_BRIDGE_MOD_APPOPS))

#include <jni.h>

#include <mutex>
#include <string>
#include <vector>

#include "ipc_object_stub.h"
#include "iremote_object.h"
#include "message_option.h"
#include "message_parcel.h"
#include "string_ex.h"
#include "want.h"
#include "ability_manager_interface.h"

#include "accesstoken_kit.h"
#include "permission_grant_info.h"
#include "permission_list_state.h"

#include "oh_ability_manager_client.h"
#include "adapter_bridge.h"

#include "hilog/log.h"
#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_PermReq"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

using OHOS::Security::AccessToken::AccessTokenKit;
using OHOS::Security::AccessToken::PermissionGrantInfo;
using OHOS::Security::AccessToken::PermissionListState;
using OHOS::Security::AccessToken::PermissionOper;

namespace {

// napi_request_permission.cpp Want keys
constexpr const char* kPermissionKey = "ohos.user.grant.permission";
constexpr const char* kStateKey = "ohos.user.grant.permission.state";
constexpr const char* kTokenKey = "ohos.ability.params.token";
constexpr const char* kCallbackKey = "ohos.ability.params.callback";
constexpr const char* kRequestTokenKey = "ohos.ability.params.request.token";

// ITokenCallback (i_token_callback.h)
constexpr const char16_t* kTokenCallbackDescriptor = u"ohos.security.accesstoken.tokencallback";
constexpr uint32_t kGrantResultCallback = 0;
constexpr uint32_t kWindowDestroyCallback = 1;
constexpr uint32_t kListSizeMax = 1024;

constexpr int kGranted = 0;
constexpr int kDenied = -1;

jclass g_bridgeClass = nullptr;      // global ref, adapter/activity/PermissionRequestBridge
jmethodID g_onResult = nullptr;      // static void onResult(int, int[])

void PostResult(int id, const std::vector<int>& results) {
    JavaVM* vm = oh_adapter::AdapterBridge::getInstance().getJavaVM();
    if (vm == nullptr || g_bridgeClass == nullptr || g_onResult == nullptr) {
        LOGE("PostResult id=%{public}d: JNI not ready", id);
        return;
    }
    JNIEnv* env = nullptr;
    bool attached = false;
    jint r = vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6);
    if (r == JNI_EDETACHED) {
        if (vm->AttachCurrentThread(&env, nullptr) != JNI_OK) {
            LOGE("PostResult id=%{public}d: attach failed", id);
            return;
        }
        attached = true;
    } else if (r != JNI_OK) {
        LOGE("PostResult id=%{public}d: GetEnv rc=%{public}d", id, r);
        return;
    }
    jintArray arr = env->NewIntArray(static_cast<jsize>(results.size()));
    if (arr != nullptr) {
        if (!results.empty()) {
            env->SetIntArrayRegion(arr, 0, static_cast<jsize>(results.size()), results.data());
        }
        env->CallStaticVoidMethod(g_bridgeClass, g_onResult, static_cast<jint>(id), arr);
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        env->DeleteLocalRef(arr);
    }
    if (attached) {
        vm->DetachCurrentThread();
    }
}

/**
 * ITokenCallback server side for one request.  results_ starts as the state
 * pre-check answer; GRANT_RESULT_CALLBACK overrides the dialog entries by name
 * and is the only thing that produces the result.
 *
 * WINDOW_DESTORY_CALLBACK carries no result.  GrantDialogModel.terminateWithResult
 * sends code 0 and code 1 back to back as two async sendMessageRequest calls,
 * so they reach us on different binder threads in either order; OH's own
 * receiver (napi AuthorizationResult::WindowShownCallback) likewise only
 * releases the next queued request on code 1.  Code 1 alone comes from the
 * bindDialogTarget callback, i.e. the caller's window is gone; the request is
 * then left unanswered exactly as in OH (the Activity is gone, so Java would
 * drop the result anyway).
 */
class GrantResultStub : public OHOS::IPCObjectStub {
public:
    GrantResultStub(int id, std::vector<std::string> perms, std::vector<int> results,
                    std::vector<bool> inDialog)
        : OHOS::IPCObjectStub(std::u16string(kTokenCallbackDescriptor)),
          id_(id), perms_(std::move(perms)), results_(std::move(results)),
          inDialog_(std::move(inDialog)) {}

    int OnRemoteRequest(uint32_t code, OHOS::MessageParcel& data, OHOS::MessageParcel& reply,
                        OHOS::MessageOption& option) override {
        if (code != kGrantResultCallback && code != kWindowDestroyCallback) {
            return OHOS::IPCObjectStub::OnRemoteRequest(code, data, reply, option);
        }
        if (data.ReadInterfaceToken() != std::u16string(kTokenCallbackDescriptor)) {
            LOGE("id=%{public}d: unexpected descriptor", id_);
            return -1;
        }
        if (code == kGrantResultCallback) {
            std::vector<std::string> names;
            std::vector<int32_t> grants;
            if (!ReadGrantResult(data, names, grants)) {
                LOGE("id=%{public}d: malformed grant result", id_);
                Finish("malformed");
                return -1;
            }
            {
                std::lock_guard<std::mutex> lk(mu_);
                for (size_t i = 0; i < names.size(); ++i) {
                    for (size_t j = 0; j < perms_.size(); ++j) {
                        if (inDialog_[j] && perms_[j] == names[i]) {
                            results_[j] = grants[i] == kGranted ? kGranted : kDenied;
                        }
                    }
                }
            }
            Finish("grant result");
        } else {
            LOGI("id=%{public}d dialog window closed (no result carried)", id_);
        }
        return 0;
    }

    bool done() {
        std::lock_guard<std::mutex> lk(mu_);
        return done_;
    }

private:
    static bool ReadGrantResult(OHOS::MessageParcel& data, std::vector<std::string>& names,
                                std::vector<int32_t>& grants) {
        uint32_t n = 0;
        if (!data.ReadUint32(n) || n > kListSizeMax) return false;
        for (uint32_t i = 0; i < n; ++i) {
            std::u16string s;
            if (!data.ReadString16(s)) return false;
            names.push_back(OHOS::Str16ToStr8(s));
        }
        uint32_t m = 0;
        if (!data.ReadUint32(m) || m != n) return false;
        for (uint32_t i = 0; i < m; ++i) {
            int32_t v = 0;
            if (!data.ReadInt32(v)) return false;
            grants.push_back(v);
        }
        return true;
    }

    void Finish(const char* why) {
        std::vector<int> out;
        {
            std::lock_guard<std::mutex> lk(mu_);
            if (done_) return;
            done_ = true;
            out = results_;
        }
        LOGI("id=%{public}d finished (%{public}s)", id_, why);
        PostResult(id_, out);
    }

    const int id_;
    const std::vector<std::string> perms_;
    std::mutex mu_;
    std::vector<int> results_;
    const std::vector<bool> inDialog_;
    bool done_ = false;
};

// Live callback stubs.  The dialog process holds only a proxy; keeping our own
// strong ref until the request is answered guarantees the stub outlives every
// incoming transaction.  Finished stubs are reaped on the next request, never
// from inside their own OnRemoteRequest.
std::mutex g_liveMu;
std::vector<OHOS::sptr<GrantResultStub>> g_live;

void ReapFinishedLocked() {
    for (auto it = g_live.begin(); it != g_live.end();) {
        if ((*it)->done()) {
            it = g_live.erase(it);
        } else {
            ++it;
        }
    }
}

std::vector<std::string> ToStrings(JNIEnv* env, jobjectArray arr) {
    std::vector<std::string> out;
    if (arr == nullptr) return out;
    jsize n = env->GetArrayLength(arr);
    for (jsize i = 0; i < n; ++i) {
        auto js = static_cast<jstring>(env->GetObjectArrayElement(arr, i));
        std::string s;
        if (js != nullptr) {
            const char* c = env->GetStringUTFChars(js, nullptr);
            if (c != nullptr) {
                s = c;
                env->ReleaseStringUTFChars(js, c);
            }
            env->DeleteLocalRef(js);
        }
        out.push_back(s);
    }
    return out;
}

jint perm_request(JNIEnv* env, jclass, jlong callerTokenAddr, jobjectArray jPerms, jint id) {
    std::vector<std::string> perms = ToStrings(env, jPerms);

    std::vector<PermissionListState> states;
    for (const auto& p : perms) {
        PermissionListState st;
        st.permissionName = p;
        st.state = OHOS::Security::AccessToken::INVALID_OPER;
        st.errorReason = OHOS::Security::AccessToken::SERVICE_ABNORMAL;
        states.push_back(st);
    }
    PermissionGrantInfo info;
    PermissionOper oper = AccessTokenKit::GetSelfPermissionsState(states, info);
    if (states.size() != perms.size()) {
        LOGE("id=%{public}d: GetSelfPermissionsState returned %{public}zu of %{public}zu",
             id, states.size(), perms.size());
        return -1;
    }

    std::vector<int> results(perms.size(), kDenied);
    std::vector<bool> inDialog(perms.size(), false);
    std::vector<int> stateInts;
    for (size_t i = 0; i < states.size(); ++i) {
        LOGI("id=%{public}d %{public}s state=%{public}d reason=%{public}d", id,
             perms[i].c_str(), states[i].state, states[i].errorReason);
        stateInts.push_back(static_cast<int>(states[i].state));
        if (states[i].state == OHOS::Security::AccessToken::PASS_OPER) {
            results[i] = kGranted;
        } else if (states[i].state == OHOS::Security::AccessToken::DYNAMIC_OPER) {
            inDialog[i] = true;
        }
    }
    LOGI("id=%{public}d GetSelfPermissionsState -> %{public}d, dialog=%{public}s/%{public}s",
         id, oper, info.grantBundleName.c_str(), info.grantServiceAbilityName.c_str());

    if (oper != OHOS::Security::AccessToken::DYNAMIC_OPER) {
        PostResult(id, results);
        return 0;
    }

    if (callerTokenAddr == 0) {
        LOGE("id=%{public}d: dialog needed but no caller OH token", id);
        return -1;
    }
    auto proxy = oh_adapter::OHAbilityManagerClient::getInstance().getProxy();
    if (proxy == nullptr) {
        LOGE("id=%{public}d: AbilityManager proxy unavailable", id);
        return -1;
    }

    OHOS::sptr<GrantResultStub> stub = new (std::nothrow) GrantResultStub(id, perms, results, inDialog);
    if (stub == nullptr) {
        return -1;
    }
    OHOS::sptr<OHOS::IRemoteObject> callerToken(
        reinterpret_cast<OHOS::IRemoteObject*>(callerTokenAddr));
    OHOS::sptr<OHOS::IRemoteObject> callback(stub.GetRefPtr());

    OHOS::AAFwk::Want want;
    want.SetElementName(info.grantBundleName, info.grantServiceAbilityName);
    want.SetParam(kPermissionKey, perms);
    want.SetParam(kStateKey, stateInts);
    want.SetParam(kTokenKey, callerToken);
    want.SetParam(kCallbackKey, callback);
    // The four ohos.ability.params.request.{left,top,width,height} keys napi
    // also sets are not read by the consumer (ServiceExtAbility.onRequest sizes
    // the dialog from the default display), so they are not sent.
    want.SetParam(kRequestTokenKey, callerToken);

    {
        std::lock_guard<std::mutex> lk(g_liveMu);
        ReapFinishedLocked();
        g_live.push_back(stub);
    }
    int32_t rc = proxy->RequestDialogService(want, callerToken);
    LOGI("id=%{public}d RequestDialogService rc=%{public}d", id, rc);
    if (rc != 0) {
        // No dialog, so no callback: drop the stub and let Java answer.
        std::lock_guard<std::mutex> lk(g_liveMu);
        for (auto it = g_live.begin(); it != g_live.end(); ++it) {
            if (it->GetRefPtr() == stub.GetRefPtr()) {
                g_live.erase(it);
                break;
            }
        }
        return rc;
    }
    return 0;
}

}  // namespace

int register_PermissionRequestBridge(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/activity/PermissionRequestBridge");
    if (env->ExceptionCheck()) env->ExceptionClear();
    if (cls == nullptr) {
        LOGE("register_PermissionRequestBridge: FindClass failed");
        return JNI_ERR;
    }
    g_onResult = env->GetStaticMethodID(cls, "onResult", "(I[I)V");
    if (env->ExceptionCheck()) env->ExceptionClear();
    if (g_onResult == nullptr) {
        LOGE("register_PermissionRequestBridge: onResult(I[I)V not found");
        env->DeleteLocalRef(cls);
        return JNI_ERR;
    }
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeRequest"),
          const_cast<char*>("(J[Ljava/lang/String;I)I"),
          reinterpret_cast<void*>(perm_request) },
    };
    jint rc = env->RegisterNatives(cls, kMethods, sizeof(kMethods) / sizeof(kMethods[0]));
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
        LOGE("register_PermissionRequestBridge: RegisterNatives failed rc=%{public}d", rc);
        env->DeleteLocalRef(cls);
        return rc;
    }
    g_bridgeClass = static_cast<jclass>(env->NewGlobalRef(cls));
    env->DeleteLocalRef(cls);
    LOGI("register_PermissionRequestBridge: OK 1 method");
    return JNI_OK;
}

#endif  // OH_BRIDGE_MOD_ABILITY && OH_BRIDGE_MOD_APPOPS
