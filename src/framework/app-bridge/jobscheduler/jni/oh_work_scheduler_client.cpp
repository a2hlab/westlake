/*
 * oh_work_scheduler_client.cpp
 *
 * JNI backend for adapter.jobscheduler.JobSchedulerAdapter (liboh_adapter_bridge.so).
 * Runs IN THE APP PROCESS with the app's uid, so the IPC to the OH WorkScheduler
 * system ability (SA WORK_SCHEDULE_SERVICE_ID = 1904) carries the app identity.
 *
 * Bridges to OHOS::WorkScheduler::WorkSchedulerSrvClient
 * (foundation/resourceschedule/work_scheduler/frameworks/include/
 *  workscheduler_srv_client.h):
 *
 *   nativeStartWork(...)      -> WorkInfo(...) + StartWork(work)
 *   nativeStopWork(id,...)    -> StopAndCancelWork(work) / StopWork(work)
 *   nativeObtainAllWorks()    -> ObtainAllWorks(list) -> String[] "idability"
 *
 * The networkType parameter is the ANDROID JobInfo.NETWORK_TYPE_* value; it is
 * mapped here to OH WorkCondition::Network.  See
 * doc/design/sub-service/JobScheduler_Adapter_design.html (§3/§4).
 *
 * No-Stub: these are real IPC bridges to OH WorkScheduler, not stubs.  The
 * execution-model gap (OH WorkSchedulerExtensionAbility vs Android JobService)
 * is out of scope here and documented in the design doc §5 (Phase 2).
 */

#include <jni.h>

#include <list>
#include <memory>
#include <string>

#include "hilog/log.h"
#include "singleton.h"
#include "errors.h"

#include "work_info.h"
#include "work_condition.h"
#include "workscheduler_srv_client.h"

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_JobSchedJni"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
namespace {


// Token separator between workId and abilityName in nativeObtainAllWorks();
// must match JobSchedulerAdapter.TOKEN_SEP ('').
constexpr char kTokenSep = '\x01';

using OHOS::WorkScheduler::WorkInfo;
using OHOS::WorkScheduler::WorkCondition;
using OHOS::WorkScheduler::WorkSchedulerSrvClient;

std::string JStr(JNIEnv* env, jstring s) {
    if (s == nullptr) return std::string();
    const char* c = env->GetStringUTFChars(s, nullptr);
    std::string out = (c != nullptr) ? std::string(c) : std::string();
    if (c != nullptr) env->ReleaseStringUTFChars(s, c);
    return out;
}

WorkSchedulerSrvClient& Client() {
    return OHOS::DelayedRefSingleton<WorkSchedulerSrvClient>::GetInstance();
}

// Android JobInfo.NETWORK_TYPE_* -> OH WorkCondition::Network.
//   NONE(0)      -> (caller skips: no network requirement)
//   ANY(1)       -> NETWORK_TYPE_ANY
//   UNMETERED(2) -> NETWORK_TYPE_WIFI
//   NOT_ROAMING(3) -> NETWORK_TYPE_ANY (best effort; OH has no roaming class)
//   CELLULAR(4)  -> NETWORK_TYPE_MOBILE
WorkCondition::Network MapNetwork(jint androidNet) {
    switch (androidNet) {
        case 2:  return WorkCondition::Network::NETWORK_TYPE_WIFI;
        case 4:  return WorkCondition::Network::NETWORK_TYPE_MOBILE;
        case 1:
        case 3:
        default: return WorkCondition::Network::NETWORK_TYPE_ANY;
    }
}
}  // namespace

extern "C" {

JNIEXPORT jboolean JNICALL
Java_adapter_jobscheduler_JobSchedulerAdapter_nativeStartWork(
        JNIEnv* env, jclass /*clazz*/, jint jobId, jstring jBundle, jstring jAbility,
        jint networkType, jboolean requireCharging, jboolean batteryNotLow,
        jboolean storageNotLow, jboolean deviceIdle, jboolean periodic, jlong intervalMs,
        jboolean persisted) {
    std::string bundle = JStr(env, jBundle);
    std::string ability = JStr(env, jAbility);

    WorkInfo work;
    work.SetWorkId(static_cast<int32_t>(jobId));
    work.SetElement(bundle, ability);
    work.RequestPersisted(persisted == JNI_TRUE);
    if (networkType != 0 /* NETWORK_TYPE_NONE */) {
        work.RequestNetworkType(MapNetwork(networkType));
    }
    if (requireCharging == JNI_TRUE) {
        work.RequestChargerType(true, WorkCondition::Charger::CHARGING_PLUGGED_ANY);
    }
    if (batteryNotLow == JNI_TRUE) {
        work.RequestBatteryStatus(WorkCondition::BatteryStatus::BATTERY_STATUS_OKAY);
    }
    if (storageNotLow == JNI_TRUE) {
        work.RequestStorageLevel(WorkCondition::Storage::STORAGE_LEVEL_OKAY);
    }
    if (deviceIdle == JNI_TRUE) {
        work.RequestDeepIdle(true);
    }
    if (periodic == JNI_TRUE && intervalMs > 0) {
        work.RequestRepeatCycle(static_cast<uint32_t>(intervalMs));
    }

    OHOS::ErrCode ret = Client().StartWork(work);
    if (ret != OHOS::ERR_OK) {
        LOGW("StartWork(id=%{public}d) failed ret=%{public}d", jobId, ret);
        return JNI_FALSE;
    }
    LOGI("StartWork(id=%{public}d, %{public}s/%{public}s) ok", jobId, bundle.c_str(),
         ability.c_str());
    return JNI_TRUE;
}

JNIEXPORT jboolean JNICALL
Java_adapter_jobscheduler_JobSchedulerAdapter_nativeStopWork(
        JNIEnv* env, jclass /*clazz*/, jint jobId, jstring jBundle, jstring jAbility,
        jboolean needCancel) {
    WorkInfo work;
    work.SetWorkId(static_cast<int32_t>(jobId));
    work.SetElement(JStr(env, jBundle), JStr(env, jAbility));

    OHOS::ErrCode ret = (needCancel == JNI_TRUE) ? Client().StopAndCancelWork(work)
                                                 : Client().StopWork(work);
    if (ret != OHOS::ERR_OK) {
        LOGW("Stop%{public}s(id=%{public}d) failed ret=%{public}d",
             (needCancel == JNI_TRUE) ? "AndCancelWork" : "Work", jobId, ret);
        return JNI_FALSE;
    }
    return JNI_TRUE;
}

JNIEXPORT jobjectArray JNICALL
Java_adapter_jobscheduler_JobSchedulerAdapter_nativeObtainAllWorks(
        JNIEnv* env, jclass /*clazz*/) {
    std::list<std::shared_ptr<WorkInfo>> works;
    OHOS::ErrCode ret = Client().ObtainAllWorks(works);
    jclass strCls = env->FindClass("java/lang/String");
    if (ret != OHOS::ERR_OK) {
        LOGW("ObtainAllWorks failed ret=%{public}d", ret);
        return env->NewObjectArray(0, strCls, nullptr);
    }
    jobjectArray arr = env->NewObjectArray(static_cast<jsize>(works.size()), strCls, nullptr);
    jsize i = 0;
    for (const auto& w : works) {
        if (w == nullptr) { ++i; continue; }
        std::string tok = std::to_string(w->GetWorkId());
        tok.push_back(kTokenSep);
        tok += w->GetAbilityName();
        jstring js = env->NewStringUTF(tok.c_str());
        env->SetObjectArrayElement(arr, i, js);
        env->DeleteLocalRef(js);
        ++i;
    }
    return arr;
}

}  // extern "C"

// Explicit registration (project startReg convention, direction 2 2026-08-07):
// resolution goes through RegisterNatives; the Java_* long names above remain
// as the implementations.  Called from JNI_OnLoad (OH_BRIDGE_MOD_JOBSCHED gate).
int register_JobSchedulerAdapter(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/jobscheduler/JobSchedulerAdapter");
    if (env->ExceptionCheck()) env->ExceptionClear();
    if (cls == nullptr) {
        LOGW("register_JobSchedulerAdapter: FindClass failed");
        return JNI_ERR;
    }
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeStartWork"),
          const_cast<char*>("(ILjava/lang/String;Ljava/lang/String;IZZZZZJZ)Z"),
          reinterpret_cast<void*>(
              Java_adapter_jobscheduler_JobSchedulerAdapter_nativeStartWork) },
        { const_cast<char*>("nativeStopWork"),
          const_cast<char*>("(ILjava/lang/String;Ljava/lang/String;Z)Z"),
          reinterpret_cast<void*>(
              Java_adapter_jobscheduler_JobSchedulerAdapter_nativeStopWork) },
        { const_cast<char*>("nativeObtainAllWorks"),
          const_cast<char*>("()[Ljava/lang/String;"),
          reinterpret_cast<void*>(
              Java_adapter_jobscheduler_JobSchedulerAdapter_nativeObtainAllWorks) },
    };
    jint rc = env->RegisterNatives(cls, kMethods,
                                   sizeof(kMethods) / sizeof(kMethods[0]));
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
        LOGW("register_JobSchedulerAdapter: RegisterNatives failed rc=%{public}d", rc);
        return rc;
    }
    LOGI("register_JobSchedulerAdapter: OK 3 methods");
    return JNI_OK;
}
