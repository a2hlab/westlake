/*
 * activity_manager_adapter.cpp
 *
 * JNI registration for adapter.activity.ActivityManagerAdapter via RegisterNatives.
 * Replaces the legacy Java_adapter_bridge_ActivityManagerAdapter_* exports
 * (and their adapter_activity_ forwarder shims) that previously lived in
 * framework/core/jni/adapter_bridge.cpp.
 *
 * Class:  adapter/activity/ActivityManagerAdapter  (BCP - oh-adapter-framework.jar)
 * Registered from adapter_bridge.cpp's JNI_OnLoad via
 *   register_ActivityManagerAdapter(env).
 *
 * 10 natives: 5 ability + 5 broadcast/CommonEvent.
 */

#include "oh_ability_manager_client.h"
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_CES)
#include "oh_common_event_client.h"
#endif

#include <android/log.h>
#include <jni.h>
#include <string>
#include <vector>

#define TAG "OH_AMJNI"
#define LOG_TAG TAG
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

using namespace oh_adapter;

namespace {

std::string jstr(JNIEnv* env, jstring s) {
    if (!s) return "";
    const char* raw = env->GetStringUTFChars(s, nullptr);
    std::string result(raw);
    env->ReleaseStringUTFChars(s, raw);
    return result;
}

std::vector<std::string> jstrs(JNIEnv* env, jobjectArray arr) {
    std::vector<std::string> out;
    if (!arr) return out;
    jsize n = env->GetArrayLength(arr);
    for (jsize i = 0; i < n; ++i) {
        jstring js = static_cast<jstring>(env->GetObjectArrayElement(arr, i));
        out.push_back(jstr(env, js));
        env->DeleteLocalRef(js);
    }
    return out;
}

// -------- ability (5) --------

jlong nativeGetOHAbilityManagerService_impl(JNIEnv*, jclass) {
    return (jlong)&OHAbilityManagerClient::getInstance();
}

// 2026-05-19 caller-aware signature: callerOhTokenAddr=0 means system caller;
// non-zero is an OH ability token addr resolved via OhTokenRegistry for
// App-initiated calls (avoids ABMS1361 caller-invalid for normal-apl APKs).
jint nativeStartAbility_impl(JNIEnv* env, jclass,
                             jstring bundleName, jstring abilityName,
                             jstring action, jstring uri, jstring type,
                             jobjectArray entities, jstring extraJson,
                             jlong callerOhTokenAddr) {
    WantParams want;
    want.bundleName = jstr(env, bundleName);
    want.abilityName = jstr(env, abilityName);
    want.action = jstr(env, action);
    want.uri = jstr(env, uri);
    want.type = jstr(env, type);
    want.entities = jstrs(env, entities);
    want.parametersJson = jstr(env, extraJson);

    LOGI("nativeStartAbility: bundle=%{public}s, ability=%{public}s, action=%{public}s, type=%{public}s, entities=%{public}zu, callerOhToken=0x%{public}llx",
         want.bundleName.c_str(), want.abilityName.c_str(), want.action.c_str(),
         want.type.c_str(), want.entities.size(),
         static_cast<unsigned long long>(callerOhTokenAddr));

    return OHAbilityManagerClient::getInstance().startAbilityWithCaller(
            want, callerOhTokenAddr);
}

jint nativeConnectAbility_impl(JNIEnv* env, jclass,
                               jstring bundleName, jstring abilityName,
                               jint connectionId) {
    WantParams want;
    want.bundleName = jstr(env, bundleName);
    want.abilityName = jstr(env, abilityName);
    LOGI("nativeConnectAbility: bundle=%{public}s, ability=%{public}s, connId=%{public}d",
         want.bundleName.c_str(), want.abilityName.c_str(), connectionId);
    return OHAbilityManagerClient::getInstance().connectAbility(want, connectionId);
}

jint nativeDisconnectAbility_impl(JNIEnv*, jclass, jint connectionId) {
    LOGI("nativeDisconnectAbility: connectionId=%{public}d", connectionId);
    return OHAbilityManagerClient::getInstance().disconnectAbility(connectionId);
}

jint nativeStopServiceAbility_impl(JNIEnv* env, jclass,
                                   jstring bundleName, jstring abilityName) {
    WantParams want;
    want.bundleName = jstr(env, bundleName);
    want.abilityName = jstr(env, abilityName);
    LOGI("nativeStopServiceAbility: bundle=%{public}s, ability=%{public}s",
         want.bundleName.c_str(), want.abilityName.c_str());
    return OHAbilityManagerClient::getInstance().stopServiceAbility(want);
}

// -------- broadcast / CommonEvent (5) --------
// Staged source sets (impl plan 5.6 / design 4.5): the CES client shim is
// stage 6.8 scope. Without OH_BRIDGE_MOD_CES the five natives stay REGISTERED
// (so the Java side keeps its expected method table) but fail loudly with an
// ERROR log instead of pretending success — No-Stub discipline.
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_CES)


std::vector<std::string> jstrArr(JNIEnv* env, jobjectArray arr) {
    std::vector<std::string> out;
    if (!arr) return out;
    int count = env->GetArrayLength(arr);
    for (int i = 0; i < count; ++i) {
        jstring s = (jstring)env->GetObjectArrayElement(arr, i);
        out.push_back(jstr(env, s));
        if (s) env->DeleteLocalRef(s);
    }
    return out;
}

jint nativeSubscribeCommonEvent_impl(JNIEnv* env, jclass,
                                     jint subscriptionId, jobjectArray ohEventNames,
                                     jint priority, jstring permission) {
    auto events = jstrArr(env, ohEventNames);
    std::string perm = jstr(env, permission);
    return OHCommonEventClient::getInstance().subscribe(
            subscriptionId, events, priority, perm);
}

jint nativeUnsubscribeCommonEvent_impl(JNIEnv*, jclass, jint subscriptionId) {
    return OHCommonEventClient::getInstance().unsubscribe(subscriptionId);
}

jint nativePublishCommonEvent_impl(JNIEnv* env, jclass,
                                   jstring ohAction, jstring extrasJson, jstring uri,
                                   jint code, jstring data,
                                   jboolean ordered, jboolean sticky,
                                   jobjectArray subscriberPermissions) {
    std::string action = jstr(env, ohAction);
    std::string extras = jstr(env, extrasJson);
    std::string uriStr = jstr(env, uri);
    std::string dataStr = jstr(env, data);
    auto permissions = jstrArr(env, subscriberPermissions);
    return OHCommonEventClient::getInstance().publish(
            action, extras, uriStr, code, dataStr, ordered, sticky, permissions);
}

jint nativeFinishCommonEvent_impl(JNIEnv* env, jclass,
                                  jint subscriptionId, jint resultCode,
                                  jstring resultData, jboolean abortEvent) {
    std::string data = jstr(env, resultData);
    return OHCommonEventClient::getInstance().finishReceiver(
            subscriptionId, resultCode, data, abortEvent);
}

jstring nativeGetStickyCommonEvent_impl(JNIEnv* env, jclass, jstring ohEventName) {
    std::string event = jstr(env, ohEventName);
    std::string result = OHCommonEventClient::getInstance().getStickyEvent(event);
    if (result.empty()) return nullptr;
    return env->NewStringUTF(result.c_str());
}

#else

static jint cesStagedOut(const char* fn) {
    LOGE("%{public}s: CommonEvent staged out (OH_BRIDGE_MOD_CES off, shim is stage 6.8)", fn);
    return -1;
}

jint nativeSubscribeCommonEvent_impl(JNIEnv*, jclass, jint, jobjectArray, jint, jstring) {
    return cesStagedOut("nativeSubscribeCommonEvent");
}

jint nativeUnsubscribeCommonEvent_impl(JNIEnv*, jclass, jint) {
    return cesStagedOut("nativeUnsubscribeCommonEvent");
}

jint nativePublishCommonEvent_impl(JNIEnv*, jclass, jstring, jstring, jstring,
                                   jint, jstring, jboolean, jboolean, jobjectArray) {
    return cesStagedOut("nativePublishCommonEvent");
}

jint nativeFinishCommonEvent_impl(JNIEnv*, jclass, jint, jint, jstring, jboolean) {
    return cesStagedOut("nativeFinishCommonEvent");
}

jstring nativeGetStickyCommonEvent_impl(JNIEnv*, jclass, jstring) {
    (void)cesStagedOut("nativeGetStickyCommonEvent");
    return nullptr;
}

#endif  // OH_BRIDGE_MOD_CES

const JNINativeMethod kMethods[] = {
    // ability
    {"nativeGetOHAbilityManagerService", "()J",
        (void*)nativeGetOHAbilityManagerService_impl},
    {"nativeStartAbility",
        "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;"
        "Ljava/lang/String;Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;J)I",
        (void*)nativeStartAbility_impl},
    {"nativeConnectAbility",
        "(Ljava/lang/String;Ljava/lang/String;I)I",
        (void*)nativeConnectAbility_impl},
    {"nativeDisconnectAbility", "(I)I",
        (void*)nativeDisconnectAbility_impl},
    {"nativeStopServiceAbility",
        "(Ljava/lang/String;Ljava/lang/String;)I",
        (void*)nativeStopServiceAbility_impl},

    // broadcast
    {"nativeSubscribeCommonEvent",
        "(I[Ljava/lang/String;ILjava/lang/String;)I",
        (void*)nativeSubscribeCommonEvent_impl},
    {"nativeUnsubscribeCommonEvent", "(I)I",
        (void*)nativeUnsubscribeCommonEvent_impl},
    {"nativePublishCommonEvent",
        "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;"
        "ILjava/lang/String;ZZ[Ljava/lang/String;)I",
        (void*)nativePublishCommonEvent_impl},
    {"nativeFinishCommonEvent",
        "(IILjava/lang/String;Z)I",
        (void*)nativeFinishCommonEvent_impl},
    {"nativeGetStickyCommonEvent",
        "(Ljava/lang/String;)Ljava/lang/String;",
        (void*)nativeGetStickyCommonEvent_impl},
};

}  // namespace

int register_ActivityManagerAdapter(JNIEnv* env) {
    jclass clazz = env->FindClass("adapter/activity/ActivityManagerAdapter");
    if (!clazz) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("register_ActivityManagerAdapter: FindClass returned null");
        return JNI_ERR;
    }
    jint rc = env->RegisterNatives(clazz, kMethods,
                                   sizeof(kMethods) / sizeof(kMethods[0]));
    env->DeleteLocalRef(clazz);
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        LOGE("register_ActivityManagerAdapter: RegisterNatives failed rc=%{public}d", (int)rc);
    } else {
        LOGI("register_ActivityManagerAdapter: OK 10 methods");
    }
    return rc;
}
