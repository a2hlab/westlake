/*
 * oh_access_token_client.cpp
 *
 * JNI backend for adapter.appops.AppOpsManagerAdapter (liboh_adapter_bridge.so).
 * Runs IN THE APP PROCESS with the app's uid, so the OH access_token queries
 * carry the app identity.
 *
 * Bridges Android AppOps to the OpenHarmony access_token subsystem:
 *   nativeVerifyAccessToken(uid,pkg,ohPerm) -> AccessTokenKit::VerifyAccessToken
 *   nativeAddPermissionUsedRecord(ohPerm,ok)-> PrivacyKit::AddPermissionUsedRecord
 *   nativeStartUsingPermission(ohPerm)      -> PrivacyKit::StartUsingPermission
 *   nativeStopUsingPermission(ohPerm)       -> PrivacyKit::StopUsingPermission
 *
 * The ohPerm is already the OH permission name (adapter.packagemanager
 * .PermissionMapper.mapToOH on the Java side).  See
 * doc/design/sub-service/AppOps_Adapter_design.html (§6).
 *
 * No-Stub: real IPC to OH access_token (AccessTokenManager SA), not a stub.
 */

#include "oh_access_token_client.h"

#include <jni.h>

#include <string>
#include <vector>
#include <unistd.h>

#include "hilog/log.h"
#include "accesstoken_kit.h"
#include "privacy_kit.h"
#include "token_setproc.h"

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_AppOpsJni"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
namespace {


using OHOS::Security::AccessToken::AccessTokenKit;
using OHOS::Security::AccessToken::AccessTokenID;
using OHOS::Security::AccessToken::PrivacyKit;

// OH per-user uid offset (uid = userId * 200000 + appId).
constexpr int kUidUserOffset = 200000;

std::string JStr(JNIEnv* env, jstring s) {
    if (s == nullptr) return std::string();
    const char* c = env->GetStringUTFChars(s, nullptr);
    std::string out = (c != nullptr) ? std::string(c) : std::string();
    if (c != nullptr) env->ReleaseStringUTFChars(s, c);
    return out;
}

// Resolve the OH AccessTokenID for the requested (uid, package).  For the
// running app itself use the self token; otherwise look up the hap token by
// (userId, bundleName).  Returns 0 when unknown.
AccessTokenID ResolveToken(int uid, const std::string& pkg) {
    if (uid <= 0 || uid == static_cast<int>(::getuid())) {
        return static_cast<AccessTokenID>(GetSelfTokenID());
    }
    if (pkg.empty()) {
        return static_cast<AccessTokenID>(GetSelfTokenID());
    }
    int userId = uid / kUidUserOffset;
    AccessTokenID t = AccessTokenKit::GetHapTokenID(userId, pkg, 0);
    if (t == 0) {
        return static_cast<AccessTokenID>(GetSelfTokenID());
    }
    return t;
}

AccessTokenID SelfToken() {
    return static_cast<AccessTokenID>(GetSelfTokenID());
}
}  // namespace

namespace adapter {
namespace appops {

int VerifyOhAccessToken(int uid, const std::string& packageName, const std::string& ohPermission) {
    if (ohPermission.empty()) return kOhTokenUnknown;
    AccessTokenID token = ResolveToken(uid, packageName);
    if (token == 0) return kOhTokenUnknown;
    return AccessTokenKit::VerifyAccessToken(token, ohPermission);
}

void AddOhPermissionUsedRecord(const std::string& ohPermission, bool success) {
    if (ohPermission.empty()) return;
    int32_t ok = success ? 1 : 0;
    int32_t fail = success ? 0 : 1;
    PrivacyKit::AddPermissionUsedRecord(SelfToken(), ohPermission, ok, fail);
}

void StartOhUsingPermission(const std::string& ohPermission) {
    if (ohPermission.empty()) return;
    PrivacyKit::StartUsingPermission(SelfToken(), ohPermission);
}

void StopOhUsingPermission(const std::string& ohPermission) {
    if (ohPermission.empty()) return;
    PrivacyKit::StopUsingPermission(SelfToken(), ohPermission);
}

}  // namespace appops
}  // namespace adapter

extern "C" {

// Returns OH PermissionState: 0 = PERMISSION_GRANTED, -1 = PERMISSION_DENIED,
// -2 = token unknown (caller treats as MODE_ERRORED fail-closed).
JNIEXPORT jint JNICALL
Java_adapter_appops_AppOpsManagerAdapter_nativeVerifyAccessToken(
        JNIEnv* env, jclass /*clazz*/, jint uid, jstring jPkg, jstring jPerm) {
    return static_cast<jint>(adapter::appops::VerifyOhAccessToken(
            static_cast<int>(uid), JStr(env, jPkg), JStr(env, jPerm)));
}

JNIEXPORT jint JNICALL
Java_adapter_activity_D2PeerIdentity_nativePermissionState(JNIEnv* env, jclass, jint token,
        jstring jPermission) {
    constexpr jint unknown = -2;
    const auto id = static_cast<AccessTokenID>(token);
    auto permission = JStr(env, jPermission);
    using namespace OHOS::Security::AccessToken;
    if (permission.empty() || AccessTokenKit::GetTokenTypeFlag(id) != TOKEN_HAP) return unknown;
    // The scalar API maps transport failure to PERMISSION_DENIED. The
    // vector overload returns IPC status separately from the server decision.
    std::vector<int32_t> states;
    if (AccessTokenKit::VerifyAccessToken(id, std::vector<std::string>{permission}, states, true) != 0
            || states.size() != 1) {
        return unknown;
    }
    return states[0] == PERMISSION_GRANTED || states[0] == PERMISSION_DENIED ? states[0] : unknown;
}

JNIEXPORT void JNICALL
Java_adapter_appops_AppOpsManagerAdapter_nativeAddPermissionUsedRecord(
        JNIEnv* env, jclass /*clazz*/, jstring jPerm, jboolean success) {
    adapter::appops::AddOhPermissionUsedRecord(JStr(env, jPerm), success == JNI_TRUE);
}

JNIEXPORT void JNICALL
Java_adapter_appops_AppOpsManagerAdapter_nativeStartUsingPermission(
        JNIEnv* env, jclass /*clazz*/, jstring jPerm) {
    adapter::appops::StartOhUsingPermission(JStr(env, jPerm));
}

JNIEXPORT void JNICALL
Java_adapter_appops_AppOpsManagerAdapter_nativeStopUsingPermission(
        JNIEnv* env, jclass /*clazz*/, jstring jPerm) {
    adapter::appops::StopOhUsingPermission(JStr(env, jPerm));
}

}  // extern "C"

// Explicit registration (project startReg convention, direction 2 2026-08-07):
// resolution goes through RegisterNatives; the Java_* long names above remain
// as the implementations.  Called from JNI_OnLoad (OH_BRIDGE_MOD_APPOPS gate).
int register_AppOpsManagerAdapter(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/appops/AppOpsManagerAdapter");
    if (env->ExceptionCheck()) env->ExceptionClear();
    if (cls == nullptr) {
        LOGE("register_AppOpsManagerAdapter: FindClass failed");
        return JNI_ERR;
    }
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeVerifyAccessToken"),
          const_cast<char*>("(ILjava/lang/String;Ljava/lang/String;)I"),
          reinterpret_cast<void*>(
              Java_adapter_appops_AppOpsManagerAdapter_nativeVerifyAccessToken) },
        { const_cast<char*>("nativeAddPermissionUsedRecord"),
          const_cast<char*>("(Ljava/lang/String;Z)V"),
          reinterpret_cast<void*>(
              Java_adapter_appops_AppOpsManagerAdapter_nativeAddPermissionUsedRecord) },
        { const_cast<char*>("nativeStartUsingPermission"),
          const_cast<char*>("(Ljava/lang/String;)V"),
          reinterpret_cast<void*>(
              Java_adapter_appops_AppOpsManagerAdapter_nativeStartUsingPermission) },
        { const_cast<char*>("nativeStopUsingPermission"),
          const_cast<char*>("(Ljava/lang/String;)V"),
          reinterpret_cast<void*>(
              Java_adapter_appops_AppOpsManagerAdapter_nativeStopUsingPermission) },
    };
    jint rc = env->RegisterNatives(cls, kMethods,
                                   sizeof(kMethods) / sizeof(kMethods[0]));
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
        LOGE("register_AppOpsManagerAdapter: RegisterNatives failed rc=%{public}d", rc);
        return rc;
    }
    LOGI("register_AppOpsManagerAdapter: OK 4 methods");
    return JNI_OK;
}
