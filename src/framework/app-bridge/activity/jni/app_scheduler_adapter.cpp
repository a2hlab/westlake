/*
 * app_scheduler_adapter.cpp
 *
 * Reverse callback adapter implementation.
 * Receives OH AppMgrService callbacks via Binder and bridges them
 * to the Android IApplicationThread via JNI.
 *
 * Thread safety: All callbacks arrive on OH Binder threads.
 * JNIEnv is obtained via JavaVM->AttachCurrentThread for each call.
 */

#include "app_scheduler_adapter.h"

#include <android/log.h>
#include <cstdarg>
#include <map>
#include <mutex>
#include <atomic>
#include <chrono>
#include <nlohmann/json.hpp>

// G2.2 (2026-04-30): missing ⑨ AttachAbilityThread reverse callback.
// We instantiate one AbilitySchedulerAdapter per launched ability and
// register it with OH AMS, so OH AMS has a per-ability IAbilityScheduler
// callback target.  Without this, OH AMS triggers LIFECYCLE_HALF_TIMEOUT
// ~1s after ScheduleLaunchAbility and kills the app.
#include "ability_scheduler_adapter.h"
#include "oh_ability_manager_client.h"
#include "oh_app_mgr_client.h"  // G2.14i: ApplicationForegrounded reverse callback
#include "oh_session_registry.h"  // P1.3: drop the SCB session record on token death
#include <iremote_object.h>

// 2026-08-14 merge: AppSchedulerBridge is back in the BCP
// oh-adapter-framework.jar — adapter_bridge_load_class (adapter_bridge.cpp) is
// now a plain FindClass wrapper; BCP classes resolve from any attached thread.
extern "C" jclass adapter_bridge_load_class(JNIEnv* env, const char* binaryName);

#define LOG_TAG "OH_AppSchedulerAdapter"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
// B.37 (2026-04-29 EOD+2): direct HiLogPrint bypass for child diagnostics.
// __android_log_print → liblog → hilog bridge is broken in fork child (per
// feedback.txt P3 backlog), so logs from this adapter (which runs in child
// after fork) silently disappear.  Use HiLogPrint direct.  Domain 0xD000F00
// + tag "OH_AppSchedulerAdapter" appears as "C00f00/OH_AppSchedulerAdapter"
// in hilog.
#define ALOGD LOGD
#define ALOGI LOGI
#define ALOGW LOGW
#define ALOGE LOGE

// Android process state constants
static constexpr int PROCESS_STATE_TOP = 2;
static constexpr int PROCESS_STATE_CACHED_EMPTY = 16;

namespace {

// OH Configuration keys handed to the Java side, shared by the launch path
// (ScheduleLaunchApplication) and the runtime path (ScheduleConfigurationUpdated),
// so both produce the same flat {k0,v0,k1,v1,...} format.  Field mapping:
// AppSchedulerBridge.buildConfiguration; runtime design:
// Runtime_Configuration_Change_design.html 4.2.
const char* const kOhConfigKeys[] = {
    "ohos.system.locale",
    "ohos.system.language",
    "ohos.system.colorMode",
    "ohos.system.hour",
    "ohos.system.fontSizeScale",
    "ohos.system.fontWeightScale",
    "ohos.system.mcc",
    "ohos.system.mnc",
    "const.build.characteristics",
    "input.pointer.device",
};
constexpr size_t kOhConfigKeyCount = sizeof(kOhConfigKeys) / sizeof(kOhConfigKeys[0]);

// GetItem returns "" for a key the configuration does not carry (a runtime
// push is a diff), which the Java side reads as "unchanged".
jobjectArray MakeOhConfigKvArray(JNIEnv* env, const OHOS::AppExecFwk::Configuration& config)
{
    jclass stringClass = env->FindClass("java/lang/String");
    jobjectArray arr = env->NewObjectArray(static_cast<jsize>(kOhConfigKeyCount * 2),
                                           stringClass, nullptr);
    for (size_t i = 0; i < kOhConfigKeyCount; ++i) {
        const char* key = kOhConfigKeys[i];
        std::string val = config.GetItem(key);
        jstring jKey = env->NewStringUTF(key);
        jstring jVal = env->NewStringUTF(val.c_str());
        env->SetObjectArrayElement(arr, static_cast<jsize>(i * 2), jKey);
        env->SetObjectArrayElement(arr, static_cast<jsize>(i * 2 + 1), jVal);
        env->DeleteLocalRef(jKey);
        env->DeleteLocalRef(jVal);
    }
    env->DeleteLocalRef(stringClass);
    return arr;
}

}  // namespace

namespace oh_adapter {

// ================================================================
// Construction / Destruction
// ================================================================

AppSchedulerAdapter::AppSchedulerAdapter(JavaVM* vm, jobject appThread)
    : jvm_(vm)
{
    ALOGI("AppSchedulerAdapter created");
    if (jvm_ == nullptr) {
        ALOGE("JavaVM is null, JNI bridging will not work");
        return;
    }
    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env == nullptr) {
        ALOGE("Failed to obtain JNIEnv in constructor");
        return;
    }

    // Create global references so they survive across threads
    app_thread_ = env->NewGlobalRef(appThread);
    if (app_thread_ == nullptr) {
        ALOGE("Failed to create global ref for IApplicationThread");
    } else {
        jclass clazz = env->GetObjectClass(app_thread_);
        app_thread_class_ = static_cast<jclass>(env->NewGlobalRef(clazz));
        env->DeleteLocalRef(clazz);
        ALOGI("IApplicationThread global ref created successfully");
    }

    if (needDetach) {
        jvm_->DetachCurrentThread();
    }
}

AppSchedulerAdapter::~AppSchedulerAdapter()
{
    ALOGI("AppSchedulerAdapter destroyed");
    if (jvm_ == nullptr) {
        return;
    }
    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env != nullptr) {
        if (app_thread_ != nullptr) {
            env->DeleteGlobalRef(app_thread_);
            app_thread_ = nullptr;
        }
        if (app_thread_class_ != nullptr) {
            env->DeleteGlobalRef(app_thread_class_);
            app_thread_class_ = nullptr;
        }
    }
    if (needDetach) {
        jvm_->DetachCurrentThread();
    }
}

// ================================================================
// JNI Helpers
// ================================================================

bool AppSchedulerAdapter::getJNIEnv(JNIEnv** env)
{
    *env = nullptr;
    if (jvm_ == nullptr) {
        return false;
    }

    // Check if current thread is already attached
    jint result = jvm_->GetEnv(reinterpret_cast<void**>(env), JNI_VERSION_1_6);
    if (result == JNI_OK) {
        return false; // Already attached, no need to detach
    }

    // Attach current thread (OH Binder thread) to JVM
    JavaVMAttachArgs args;
    args.version = JNI_VERSION_1_6;
    args.name = "OH_BinderThread";
    args.group = nullptr;

    result = jvm_->AttachCurrentThread(env, &args);
    if (result != JNI_OK) {
        ALOGE("AttachCurrentThread failed with error %{public}d", result);
        *env = nullptr;
        return false;
    }
    return true; // Newly attached, caller should detach
}

void AppSchedulerAdapter::callJavaMethod(const char* methodName, const char* signature, ...)
{
    std::lock_guard<std::mutex> lock(jni_mutex_);

    if (app_thread_ == nullptr || app_thread_class_ == nullptr) {
        ALOGW("callJavaMethod(%{public}s): IApplicationThread ref is null, skipping", methodName);
        return;
    }

    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env == nullptr) {
        ALOGE("callJavaMethod(%{public}s): Failed to obtain JNIEnv", methodName);
        return;
    }

    jmethodID method = env->GetMethodID(app_thread_class_, methodName, signature);
    if (method == nullptr) {
        ALOGW("callJavaMethod(%{public}s): Method not found with signature %{public}s", methodName, signature);
        env->ExceptionClear();
        if (needDetach) jvm_->DetachCurrentThread();
        return;
    }

    va_list args;
    va_start(args, signature);
    env->CallVoidMethodV(app_thread_, method, args);
    va_end(args);

    if (env->ExceptionCheck()) {
        ALOGE("callJavaMethod(%{public}s): Java exception occurred", methodName);
        env->ExceptionDescribe();
        env->ExceptionClear();
    }

    if (needDetach) {
        jvm_->DetachCurrentThread();
    }
}

int AppSchedulerAdapter::mapMemoryLevel(int ohLevel)
{
    // OH memory levels -> Android TRIM_MEMORY_* constants
    // OH: 0=normal, 1=low, 2=critical
    switch (ohLevel) {
        case 0:  return 5;   // TRIM_MEMORY_RUNNING_MODERATE
        case 1:  return 10;  // TRIM_MEMORY_RUNNING_LOW
        case 2:  return 15;  // TRIM_MEMORY_RUNNING_CRITICAL
        default: return 5;   // Default to moderate
    }
}

// ================================================================
// Category 1: App Lifecycle
// ================================================================

bool AppSchedulerAdapter::ScheduleForegroundApplication()
{
    ALOGI("[BRIDGED] ScheduleForegroundApplication -> setProcessState(PROCESS_STATE_TOP)");
    callJavaMethod("setProcessState", "(I)V", static_cast<jint>(PROCESS_STATE_TOP));

    // G2.14i (2026-05-01): mirror OH MainThread::HandleForegroundApplication.
    // OH 标准客户端协议（见 main_thread.cpp:2826 HandleForegroundApplication）：
    //   IAppScheduler::ScheduleForegroundApplication IPC handler 把工作 PostTask 到
    //   main looper；handler 立即返回让 AppMS::ScheduleForegroundRunning 同步 IPC
    //   完成（这样 AppMS 接下来执行 foregroundingAbilityTokens_.insert(token)）。
    //   下一轮 main looper iter 跑 PerformForeground()，**然后**才调
    //   appMgr_->ApplicationForegrounded(recordId) 给 AppMS 反向回调。
    //
    // adapter 等价：调 Java 端 AppSchedulerBridge.notifyForegroundDeferred(recordId)
    // 它内部用 ActivityThread main Handler.post(Runnable) 把反向回调入队。当前 IPC
    // 同步返回后，AppMS::AbilityForeground 完成 insert，main looper 下一轮 iter 处理
    // queue 中的 Runnable，调 native notifyApplicationForegrounded(recordId) 反向 IPC。
    // 整链路用 looper 做同步，不依赖任何时间窗口。
    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env != nullptr) {
        jclass bridgeCls = adapter_bridge_load_class(env, "adapter.activity.AppSchedulerBridge");
        if (bridgeCls != nullptr) {
            jmethodID mid = env->GetStaticMethodID(bridgeCls, "notifyForegroundDeferred", "(I)V");
            if (mid != nullptr) {
                jint recordId = static_cast<jint>(OHAppMgrClient::getInstance().getRecordId());
                env->CallStaticVoidMethod(bridgeCls, mid, recordId);
                if (env->ExceptionCheck()) {
                    env->ExceptionDescribe();
                    env->ExceptionClear();
                    ALOGE("[G2.14i] notifyForegroundDeferred threw");
                } else {
                    ALOGI("[G2.14i] notifyForegroundDeferred(recordId=%{public}d) posted to main looper",
                          recordId);
                }
            } else {
                ALOGE("[G2.14i] notifyForegroundDeferred method not found on AppSchedulerBridge");
                if (env->ExceptionCheck()) env->ExceptionClear();
            }
            env->DeleteLocalRef(bridgeCls);
        } else {
            ALOGE("[G2.14i] adapter_bridge_load_class(AppSchedulerBridge) returned null");
        }
        if (needDetach) jvm_->DetachCurrentThread();
    } else {
        ALOGE("[G2.14i] getJNIEnv failed; ApplicationForegrounded callback skipped");
    }

    return true;
}

void AppSchedulerAdapter::ScheduleBackgroundApplication()
{
    ALOGI("[BRIDGED] ScheduleBackgroundApplication -> setProcessState(PROCESS_STATE_CACHED_EMPTY)");
    callJavaMethod("setProcessState", "(I)V", static_cast<jint>(PROCESS_STATE_CACHED_EMPTY));
    OHAppMgrClient::getInstance().notifyAppState(static_cast<int>(AppState::STATE_BACKGROUND));
}

void AppSchedulerAdapter::stopD2Listener()
{
    JNIEnv* env = nullptr;
    bool detach = getJNIEnv(&env);
    if (env != nullptr) {
        jclass type = adapter_bridge_load_class(env, "adapter/activity/D2RemoteServiceBindings");
        if (type != nullptr) {
            jmethodID stop = env->GetStaticMethodID(type, "stop", "()V");
            if (stop != nullptr) env->CallStaticVoidMethod(type, stop);
            env->DeleteLocalRef(type);
        }
        if (env->ExceptionCheck()) {
            ALOGW("D2 listener shutdown failed; process exit continues");
            env->ExceptionClear();
        }
        jclass subProcType = adapter_bridge_load_class(env, "adapter/activity/SameAppSubProcessManager");
        if (subProcType != nullptr) {
            jmethodID stopChildren = env->GetStaticMethodID(subProcType, "terminateAllChildren", "()V");
            if (stopChildren != nullptr) env->CallStaticVoidMethod(subProcType, stopChildren);
            env->DeleteLocalRef(subProcType);
        }
        if (env->ExceptionCheck()) {
            ALOGW("Same-app sub-process shutdown failed; process exit continues");
            env->ExceptionClear();
        }
    }
    if (detach) jvm_->DetachCurrentThread();
}

void AppSchedulerAdapter::ScheduleTerminateApplication(bool isLastProcess)
{
    stopD2Listener();
    // r5p: AOSP 17's main Looper is created with quitAllowed=false, so calling
    // IApplicationThread.scheduleExit() unconditionally crashes with
    // IllegalStateException("Main thread not allowed to quit.") (#443 HKeMobility,
    // #259 Holy Quran, #588 VICQ). Always route OHOS process termination to
    // scheduleSuicide() after D2/subprocess cleanup so the process exits cleanly.
    ALOGI("[BRIDGED] ScheduleTerminateApplication(isLastProcess=%{public}d) -> scheduleSuicide",
          isLastProcess);
    (void)isLastProcess;
    callJavaMethod("scheduleSuicide", "()V");
}

void AppSchedulerAdapter::ScheduleProcessSecurityExit()
{
    stopD2Listener();
    ALOGI("[BRIDGED] ScheduleProcessSecurityExit -> scheduleSuicide");
    callJavaMethod("scheduleSuicide", "()V");
}

// ================================================================
// Category 2: Memory Management
// ================================================================

void AppSchedulerAdapter::ScheduleLowMemory()
{
    ALOGI("[BRIDGED] ScheduleLowMemory -> scheduleLowMemory");
    callJavaMethod("scheduleLowMemory", "()V");
}

void AppSchedulerAdapter::ScheduleShrinkMemory(const int level)
{
    int androidLevel = mapMemoryLevel(level);
    ALOGI("[BRIDGED] ScheduleShrinkMemory(oh=%{public}d) -> scheduleTrimMemory(%{public}d)", level, androidLevel);
    callJavaMethod("scheduleTrimMemory", "(I)V", static_cast<jint>(androidLevel));
}

void AppSchedulerAdapter::ScheduleMemoryLevel(int32_t level, bool isShellCall)
{
    int androidLevel = mapMemoryLevel(level);
    ALOGI("[BRIDGED] ScheduleMemoryLevel(oh=%{public}d, shell=%{public}d) -> scheduleTrimMemory(%{public}d)",
          level, isShellCall, androidLevel);
    callJavaMethod("scheduleTrimMemory", "(I)V", static_cast<jint>(androidLevel));
}

void AppSchedulerAdapter::ScheduleHeapMemory(const int32_t pid,
                                              OHOS::AppExecFwk::MallocInfo &mallocInfo)
{
    ALOGD("[OH_ONLY] ScheduleHeapMemory(pid=%{public}d) - OH malloc diagnostics, no direct Android equivalent",
          pid);
    // No Android equivalent - OH expects MallocInfo struct output
}

void AppSchedulerAdapter::ScheduleJsHeapMemory(OHOS::AppExecFwk::JsHeapDumpInfo &info)
{
    ALOGD("[OH_ONLY] ScheduleJsHeapMemory - ArkTS JS engine specific, no Android equivalent");
}

void AppSchedulerAdapter::ScheduleCjHeapMemory(OHOS::AppExecFwk::CjHeapDumpInfo &info)
{
    ALOGD("[OH_ONLY] ScheduleCjHeapMemory - CJ language specific, no Android equivalent");
}

void AppSchedulerAdapter::ScheduleJsHandleMap(OHOS::AppExecFwk::JsHandleMapInfo &info)
{
    (void)info;
    ALOGD("[NO-EQUIV] ScheduleJsHandleMap - ArkTS JS engine handle map, no Android equivalent");
}

// 7.0.0.39 memory dump request.  OH's own app process answers it in
// DumpRuntimeHelper::DumpMem: NATIVE uses the musl memleak library / a
// faultloggerd snapshot fd, JSVM / KMP_KOTLIN / ARKWEB_JS dump OH runtimes;
// every path ends in AppMgrClient::ReportDumpMemResult(callback, result), with
// an empty result for the types that write no text.  None of those sources
// exists in this Bionic process, so the adapter reports an empty result over
// the same channel (AppMgr is not left waiting) and says why.
void AppSchedulerAdapter::ScheduleMem(OHOS::AppExecFwk::MemDumpInfo &info,
                                      OHOS::sptr<OHOS::AppExecFwk::IMemDumpCallback> callback)
{
    const uint32_t type = static_cast<uint32_t>(info.dumpType);
    ALOGI("[DEFERRED] ScheduleMem(type=%{public}u pid=%{public}u needLeakobj=%{public}d): no OH native "
          "snapshot / memleak library or OH runtime heap in a Bionic process; reporting an empty result",
          type, info.pid, info.needLeakobj ? 1 : 0);
    if (callback == nullptr) {
        ALOGW("ScheduleMem: no callback from AppMgr, nothing to report");
        return;
    }
    OHAppMgrClient::getInstance().reportDumpMemResult(callback, std::string());
}

// ================================================================
// Category 3: Application Launch
// ================================================================

void AppSchedulerAdapter::ScheduleLaunchApplication(const OHOS::AppExecFwk::AppLaunchData &data,
                                                     const OHOS::AppExecFwk::Configuration &config)
{
    // 2026-04-30 方向 3 真适配: OH IPC ScheduleLaunchApplication 是 OH AppMgr 在
    // AttachApplication 后的反向 callback, 时机对应 AOSP IApplicationThread.bindApplication
    // → handleBindApplication。本入口路由到 Java AppSchedulerBridge.nativeOnScheduleLaunchApplication
    // 让 AOSP 自己跑完整 bind 流程 (LoadedApk / Application / Instrumentation / onCreate)。
    const std::string& bundleName = data.GetApplicationInfo().bundleName;
    const std::string& processName = data.GetProcessInfo().GetProcessName();
    pid_t pid = data.GetProcessInfo().GetPid();
    int32_t recordId = data.GetRecordId();
    ALOGI("[BRIDGED] ScheduleLaunchApplication -> bindApplication: bundle=%{public}s process=%{public}s pid=%{public}d recordId=%{public}d",
          bundleName.c_str(), processName.c_str(), pid, recordId);

    // G2.14i: cache recordId so async ApplicationForegrounded reverse callback
    // (from ScheduleForegroundApplication) reaches the right OH AppRunningRecord.
    OHAppMgrClient::getInstance().setRecordId(recordId);

    std::lock_guard<std::mutex> lock(jni_mutex_);

    if (app_thread_ == nullptr || app_thread_class_ == nullptr) {
        ALOGW("ScheduleLaunchApplication: IApplicationThread ref is null");
        return;
    }

    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env == nullptr) {
        ALOGE("ScheduleLaunchApplication: Failed to obtain JNIEnv");
        return;
    }

    // Set process state to TOP (existing OH state sync)
    jmethodID setProcessState = env->GetMethodID(app_thread_class_, "setProcessState", "(I)V");
    if (setProcessState != nullptr) {
        env->CallVoidMethod(app_thread_, setProcessState, static_cast<jint>(PROCESS_STATE_TOP));
        if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
    }

    // 2026-04-30 方向 3: route to AppSchedulerBridge.nativeOnScheduleLaunchApplication
    // for real handleBindApplication invocation (class is BCP since the
    // 2026-08-14 merge; adapter_bridge_load_class = FindClass wrapper).
    //
    // OH Configuration -> flat String[] {k0,v0,k1,v1,...} (MakeOhConfigKvArray,
    // the same key set as the runtime ScheduleConfigurationUpdated path); the
    // Java side builds the android.content.res.Configuration from it.
    jobjectArray jKvArr = MakeOhConfigKvArray(env, config);

    ALOGI("[B39-LA] routing to Java nativeOnScheduleLaunchApplication");
    jclass bridgeClass = adapter_bridge_load_class(env, "adapter.activity.AppSchedulerBridge");
    if (bridgeClass != nullptr) {
        jmethodID onLaunchApp = env->GetStaticMethodID(bridgeClass,
            "nativeOnScheduleLaunchApplication",
            "(Ljava/lang/Object;Ljava/lang/String;Ljava/lang/String;I[Ljava/lang/String;)V");
        if (onLaunchApp != nullptr) {
            jstring jBundle = env->NewStringUTF(bundleName.c_str());
            jstring jProc = env->NewStringUTF(processName.c_str());
            env->CallStaticVoidMethod(bridgeClass, onLaunchApp, app_thread_,
                                      jBundle, jProc, static_cast<jint>(pid), jKvArr);
            env->DeleteLocalRef(jBundle);
            env->DeleteLocalRef(jProc);
            if (env->ExceptionCheck()) {
                ALOGE("[B39-LA] Java exception thrown by nativeOnScheduleLaunchApplication");
                env->ExceptionDescribe();
                env->ExceptionClear();
            } else {
                ALOGI("[B39-LA] nativeOnScheduleLaunchApplication returned without exception");
            }
        } else {
            ALOGW("[B39-LA] nativeOnScheduleLaunchApplication method not found");
            if (env->ExceptionCheck()) env->ExceptionClear();
        }
        env->DeleteLocalRef(bridgeClass);
    } else {
        ALOGE("[B39-LA] AppSchedulerBridge class not loaded — cannot trigger bindApplication");
    }
    env->DeleteLocalRef(jKvArr);

    if (needDetach) {
        jvm_->DetachCurrentThread();
    }
}

void AppSchedulerAdapter::ScheduleUpdateApplicationInfoInstalled(
    const OHOS::AppExecFwk::ApplicationInfo &appInfo, const std::string &bundleName)
{
    ALOGD("[OH_ONLY] ScheduleUpdateApplicationInfoInstalled(bundle=%{public}s) "
          "- logged, no direct bridge in Phase 1", bundleName.c_str());
}

void AppSchedulerAdapter::ScheduleAbilityStage(const OHOS::AppExecFwk::HapModuleInfo &hapModuleInfo)
{
    answerAbilityStage(hapModuleInfo.moduleName);
}

void AppSchedulerAdapter::answerAbilityStage(const std::string &moduleName)
{
    // OH MainThread::HandleAbilityStage creates the module's AbilityStage and
    // answers IAppMgr::AddAbilityStageDone(recordId); AppMgr kills the process
    // when the answer does not arrive (ADD_ABILITY_STAGE_INFO_TIMEOUT).  Android
    // has no AbilityStage: the Application object was created by bindApplication,
    // which runs synchronously on the LaunchApplication IPC before this call, so
    // the stage is complete at once.
    ALOGI("ScheduleAbilityStage(module=%{public}s) -> AddAbilityStageDone", moduleName.c_str());
    OHAppMgrClient::getInstance().addAbilityStageDone();
}

int AppSchedulerAdapter::OnRemoteRequest(uint32_t code, OHOS::MessageParcel &data,
                                         OHOS::MessageParcel &reply, OHOS::MessageOption &option)
{
    if (code == static_cast<uint32_t>(OHOS::AppExecFwk::IAppScheduler::Message::SCHEDULE_ABILITY_STAGE_INFO)) {
        return HandleAbilityStageRequest(data, option);
    }
    return AppSchedulerHost::OnRemoteRequest(code, data, reply, option);
}

// #132: on D600 AppSchedulerHost::HandleScheduleAbilityStage returned within
// ~60us without reaching ScheduleAbilityStage, so AddAbilityStageDone never went
// out and AppMgr killed SPECIFIED launches at ADD_ABILITY_STAGE_INFO_TIMEOUT.  Its
// only exit that skips the handler is ReadParcelable<HapModuleInfo>() == null, and
// that error is logged in the AAFwk domain, which this process does not show.  The
// adapter needs nothing from HapModuleInfo but its name (Android has no
// AbilityStage), so the answer no longer depends on the parse; a failed parse is
// logged at WARN with the parcel geometry so its byte-level cause is on record.
int32_t AppSchedulerAdapter::HandleAbilityStageRequest(OHOS::MessageParcel &data,
                                                       OHOS::MessageOption &option)
{
    const size_t dataSize = data.GetDataSize();
    const size_t startPos = data.GetReadPosition();
    if (data.ReadInterfaceToken() != AppSchedulerHost::GetDescriptor()) {
        ALOGE("ScheduleAbilityStage: interface token mismatch (dataSize=%{public}zu readPos=%{public}zu) "
              "-> rejected", dataSize, startPos);
        return OHOS::ERR_INVALID_STATE;
    }
    const size_t tokenEnd = data.GetReadPosition();
    const size_t readable = data.GetReadableBytes();
    const int32_t marker = data.ReadInt32();   // Parcel::WriteParcelable writes 1 before a non-null object
    data.RewindRead(tokenEnd);
    std::unique_ptr<OHOS::AppExecFwk::HapModuleInfo> info(
        data.ReadParcelable<OHOS::AppExecFwk::HapModuleInfo>());
    if (info != nullptr) {
        ALOGI("ScheduleAbilityStage: HapModuleInfo parsed (module=%{public}s abilities=%{public}zu "
              "dataSize=%{public}zu tokenEnd=%{public}zu parseEnd=%{public}zu)",
              info->moduleName.c_str(), info->abilityInfos.size(), dataSize, tokenEnd, data.GetReadPosition());
        answerAbilityStage(info->moduleName);
    } else {
        ALOGW("ScheduleAbilityStage: HapModuleInfo not parsed (dataSize=%{public}zu startPos=%{public}zu "
              "tokenEnd=%{public}zu readable=%{public}zu marker=%{public}d stopPos=%{public}zu "
              "flags=0x%{public}x) -> AddAbilityStageDone anyway",
              dataSize, startPos, tokenEnd, readable, marker, data.GetReadPosition(), option.GetFlags());
        answerAbilityStage("<unparsed>");
    }
    return OHOS::NO_ERROR;
}

// ================================================================
// Category 4: Ability Lifecycle
// ================================================================

// Per-token OH IAbilityScheduler stubs. File scope (not function-local statics)
// because nativeAttachAbilityThread, called back from the Java main looper once
// the bind has finished, has to reach the same entries. The sptrs keep the local
// stubs alive while OH AMS holds remote refs to them; the DeathRecipient sptrs
// share their lifetime (§3.1.5.6.4).
static std::mutex g_schedulerMapMu;
static std::map<jlong, OHOS::sptr<AbilitySchedulerAdapter>> g_schedulerMap;
// Held as the base type: TokenDeathRecipient is a function-local class inside
// ScheduleLaunchAbility and is not nameable here.
static std::map<jlong, OHOS::sptr<OHOS::IRemoteObject::DeathRecipient>> g_deathRecipientMap;
static std::map<jlong, OHOS::sptr<OHOS::IRemoteObject>> g_tokenMap;

// OH MainThread::UpdateWorkProcessInfo (7.0.0.39): for a reused / work process
// AppMgr hands the record id once; OH applies it only if not yet updated.  The
// adapter's consumer of the record id is ApplicationForegrounded/Backgrounded
// (OHAppMgrClient).  appRunningUniqueId has no consumer here (OH feeds it to
// the app context and DFX).
void AppSchedulerAdapter::applyWorkProcessInfo(
    const std::shared_ptr<OHOS::AppExecFwk::AppUpdateInfo>& updateInfo, const char* from)
{
    if (updateInfo == nullptr) {
        return;
    }
    if (workProcessInfoApplied_.exchange(true)) {
        ALOGI("[BRIDGED] %{public}s: work-process info already applied, recordId=%{public}d ignored",
              from, updateInfo->appRecordId);
        return;
    }
    if (updateInfo->appRecordId >= 0) {
        OHAppMgrClient::getInstance().setRecordId(updateInfo->appRecordId);
    }
    ALOGI("[BRIDGED] %{public}s: work-process recordId=%{public}d uniqueIdLen=%{public}zu",
          from, updateInfo->appRecordId, updateInfo->appRunningUniqueId.size());
}

void AppSchedulerAdapter::ScheduleUpdateWorkProcessInfo(std::shared_ptr<OHOS::AppExecFwk::AppUpdateInfo> updateInfo)
{
    applyWorkProcessInfo(updateInfo, "ScheduleUpdateWorkProcessInfo");
}

void AppSchedulerAdapter::ScheduleLaunchAbility(const OHOS::AppExecFwk::AbilityInfo &info,
                                                 const OHOS::sptr<OHOS::IRemoteObject> &token,
                                                 const std::shared_ptr<OHOS::AAFwk::Want> &want,
                                                 int32_t abilityRecordId,
                                                 std::shared_ptr<OHOS::AppExecFwk::AppUpdateInfo> updateInfo)
{
    applyWorkProcessInfo(updateInfo, "ScheduleLaunchAbility");
    ALOGI("[BRIDGED] ScheduleLaunchAbility(recordId=%{public}d) "
          "-> scheduleTransaction(LaunchActivityItem)", abilityRecordId);

    // Bridge to Android IApplicationThread.scheduleTransaction with LaunchActivityItem.
    // The actual Activity launch transaction construction requires Android-side
    // ClientTransaction building which is done in the Java bridge layer.
    std::lock_guard<std::mutex> lock(jni_mutex_);

    if (app_thread_ == nullptr || app_thread_class_ == nullptr) {
        ALOGW("ScheduleLaunchAbility: IApplicationThread ref is null");
        return;
    }

    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env == nullptr) {
        ALOGE("ScheduleLaunchAbility: Failed to obtain JNIEnv");
        return;
    }

    // 2026-04-30 (B.47, P2 §1.2): pass full AbilityInfo + Want as JSON, plus
    // OH IRemoteObject token address (for reverse-callback map). Java side
    // OhAbilityInfoConverter / OhWantConverter parse the JSON and build a
    // complete LaunchActivityItem for any Android App.
    // Want::ToJson is private — compose JSON manually from public getters.
    nlohmann::json wantJson;
    if (want != nullptr) {
        wantJson["bundleName"]  = want->GetElement().GetBundleName();
        wantJson["abilityName"] = want->GetElement().GetAbilityName();
        wantJson["moduleName"]  = want->GetElement().GetModuleName();
        wantJson["deviceId"]    = want->GetElement().GetDeviceID();
        wantJson["action"]      = want->GetAction();
        wantJson["uri"]         = want->GetUriString();
        wantJson["type"]        = want->GetType();
        wantJson["flags"]       = static_cast<int>(want->GetFlags());
        nlohmann::json entitiesJson = nlohmann::json::array();
        for (const auto& e : want->GetEntities()) entitiesJson.push_back(e);
        wantJson["entities"]    = entitiesJson;
        nlohmann::json paramsJson;
        // 7.0.0.39 removed WantParams::ToJson; its public to_json (ToString ->
        // parse) is the replacement with the same output.
        OHOS::AAFwk::to_json(paramsJson, want->GetParams());
        wantJson["parameters"]  = paramsJson;
    }
    nlohmann::json abilityJson;
    abilityJson["name"]              = info.name;
    abilityJson["bundleName"]        = info.bundleName;
    abilityJson["moduleName"]        = info.moduleName;
    abilityJson["className"]         = info.className;
    abilityJson["process"]           = info.process;
    abilityJson["label"]             = info.label;
    abilityJson["labelId"]           = info.labelId;
    abilityJson["description"]       = info.description;
    abilityJson["descriptionId"]     = info.descriptionId;
    abilityJson["iconPath"]          = info.iconPath;
    abilityJson["iconId"]            = info.iconId;
    abilityJson["theme"]             = info.theme;
    abilityJson["launchMode"]        = static_cast<int>(info.launchMode);
    abilityJson["orientation"]       = static_cast<int>(info.orientation);
    abilityJson["visible"]           = info.visible;
    abilityJson["enabled"]           = info.enabled;
    abilityJson["uri"]               = info.uri;
    abilityJson["readPermission"]    = info.readPermission;
    abilityJson["writePermission"]   = info.writePermission;
    abilityJson["maxWindowRatio"]    = info.maxWindowRatio;
    abilityJson["minWindowRatio"]    = info.minWindowRatio;
    abilityJson["maxWindowWidth"]    = info.maxWindowWidth;
    abilityJson["minWindowWidth"]    = info.minWindowWidth;
    abilityJson["maxWindowHeight"]   = info.maxWindowHeight;
    abilityJson["minWindowHeight"]   = info.minWindowHeight;
    abilityJson["removeMissionAfterTerminate"] = info.removeMissionAfterTerminate;
    abilityJson["excludeFromMissions"] = info.excludeFromMissions;
    abilityJson["allowSelfRedirect"] = info.allowSelfRedirect;
    abilityJson["continuable"]       = info.continuable;
    abilityJson["type"]              = static_cast<int>(info.type);
    nlohmann::json permsJson = nlohmann::json::array();
    for (const auto& p : info.permissions) permsJson.push_back(p);
    abilityJson["permissions"] = permsJson;
    nlohmann::json configChangesJson = nlohmann::json::array();
    for (const auto& c : info.configChanges) configChangesJson.push_back(c);
    abilityJson["configChanges"] = configChangesJson;
    nlohmann::json windowModesJson = nlohmann::json::array();
    for (const auto& m : info.windowModes) windowModesJson.push_back(static_cast<int>(m));
    abilityJson["windowModes"] = windowModesJson;
    std::string abilityJsonStr = abilityJson.dump();
    std::string wantJsonStr = wantJson.dump();
    // OH IRemoteObject pointer encoded as long for token map (reverse callback).
    // Java side stores in OhTokenRegistry; LifecycleAdapter uses for finishActivity → OH TerminateAbility.
    jlong tokenAddr = reinterpret_cast<jlong>(token.GetRefPtr());

    ALOGI("[B47-SLA] ScheduleLaunchAbility: ability=%{public}s want.action=%{public}s abilityJsonLen=%{public}zu wantJsonLen=%{public}zu tokenAddr=0x%{public}llx",
        info.name.c_str(),
        (want ? want->GetAction().c_str() : ""),
        abilityJsonStr.size(), wantJsonStr.size(),
        static_cast<unsigned long long>(tokenAddr));

    // §3.1.5.6.4 P2 — DeathRecipient on OH AbilityRecord token.
    // When OH AMS terminates the ability and releases the token, this fires
    // on a binder thread; we then notify Java OhTokenRegistry to drop the
    // mapping so adapter doesn't hold a stale token + so subsequent
    // sub-window CreateAndConnect attempts don't reference a dead parent.
    class TokenDeathRecipient : public OHOS::IRemoteObject::DeathRecipient {
    public:
        TokenDeathRecipient(JavaVM* jvm, jlong addr) : jvm_(jvm), tokenAddr_(addr) {}
        void OnRemoteDied(const OHOS::wptr<OHOS::IRemoteObject>& /*remote*/) override {
            ALOGI("[B47-SLA] TokenDeathRecipient: OH token 0x%{public}llx died — clean up registry",
                  static_cast<unsigned long long>(tokenAddr_));
            // P1.3 (SceneBoard_Window_Bridge_design 5.1): a dead ability token need not be preceded by
            // a Terminate transaction; drop its SCB session record so no stale
            // ISession is handed to a later Connect.
            OhSessionRegistry::GetInstance().Remove(static_cast<uint64_t>(tokenAddr_));
            JNIEnv* env = nullptr;
            bool needDetach = false;
            if (jvm_->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6) != JNI_OK) {
                if (jvm_->AttachCurrentThread(&env, nullptr) != JNI_OK) {
                    ALOGE("[B47-SLA] TokenDeathRecipient: AttachCurrentThread failed");
                    return;
                }
                needDetach = true;
            }
            // adapter.core.OhTokenRegistry lives in BCP — reachable via
            // FindClass on the system class loader (no PathClassLoader needed).
            jclass regClass = env->FindClass("adapter/core/OhTokenRegistry");
            if (regClass != nullptr) {
                jmethodID m = env->GetStaticMethodID(regClass, "removeByOhToken", "(J)V");
                if (m != nullptr) {
                    env->CallStaticVoidMethod(regClass, m, tokenAddr_);
                    if (env->ExceptionCheck()) {
                        env->ExceptionDescribe();
                        env->ExceptionClear();
                    }
                } else {
                    if (env->ExceptionCheck()) env->ExceptionClear();
                }
                env->DeleteLocalRef(regClass);
            } else {
                if (env->ExceptionCheck()) env->ExceptionClear();
            }
            if (needDetach) jvm_->DetachCurrentThread();
        }
    private:
        JavaVM* jvm_;
        jlong tokenAddr_;
    };

    // G2.2 (2026-04-30): ⑨ AttachAbilityThread reverse callback.
    // OH AMS expects each per-ability IAbilityScheduler stub to be registered
    // via this IPC before processing lifecycle states.  Without it, OH AMS
    // triggers LIFECYCLE_HALF_TIMEOUT (~1s) and killProcessByPid the app.
    //
    // We instantiate one AbilitySchedulerAdapter per launched token and store
    // the sptr in a static map (keyed by raw IRemoteObject ptr) to keep the
    // local stub alive while OH AMS holds a remote ref to it.  Released on
    // ScheduleCleanAbility for the same token (best-effort).
    {
        std::lock_guard<std::mutex> lk(g_schedulerMapMu);
        if (g_schedulerMap.find(tokenAddr) == g_schedulerMap.end()) {
            OHOS::sptr<AbilitySchedulerAdapter> scheduler =
                new AbilitySchedulerAdapter(jvm_, app_thread_, tokenAddr);
            g_schedulerMap[tokenAddr] = scheduler;
            g_tokenMap[tokenAddr] = token;
            // §3.1.5.6.4 — register DeathRecipient so when OH AMS releases
            // this token (ability terminate / process die), Java OhTokenRegistry
            // gets cleaned up.
            OHOS::sptr<TokenDeathRecipient> recipient =
                OHOS::sptr<TokenDeathRecipient>::MakeSptr(jvm_, tokenAddr);
            if (token != nullptr && token->IsProxyObject()) {
                if (token->AddDeathRecipient(recipient)) {
                    g_deathRecipientMap[tokenAddr] = recipient;
                    ALOGI("[B47-SLA] TokenDeathRecipient registered for token=0x%{public}llx",
                          static_cast<unsigned long long>(tokenAddr));
                } else {
                    ALOGW("[B47-SLA] AddDeathRecipient failed for token=0x%{public}llx",
                          static_cast<unsigned long long>(tokenAddr));
                }
            } else {
                // Local IRemoteObject (in-process token, e.g. tests) — no death.
                g_deathRecipientMap[tokenAddr] = recipient;
            }
            // 2026-07-23: AttachAbilityThread is NOT sent from here any more.
            //
            // OH arms the FOREGROUND timeout the moment it processes
            // AttachAbilityThread (mission_list_manager.cpp: RemoveLoadTimeoutTask
            // -> SetScheduler -> PostForegroundTimeoutTask -> MoveToForeground).
            // In OH's own ordering the application bind has already finished by
            // then, because ScheduleLaunchApplication completes before
            // ScheduleLaunchAbility is dispatched, so that budget only has to
            // cover "ability created -> foreground"; the bind is covered by the
            // LOAD budget instead.
            //
            // Sending it here would report attach while the Android bind is still
            // queued on the main looper, which starts OH's foreground clock too
            // early and forces that budget to cover the bind as well. The IPC is
            // therefore issued from the main-looper task, after the bind, via
            // nativeAttachAbilityThread below.
            ALOGI("[G2.2] scheduler registered for token=0x%{public}llx; AttachAbilityThread "
                  "deferred to main looper (after bind)",
                  static_cast<unsigned long long>(tokenAddr));
        } else {
            ALOGI("[G2.2] scheduler already registered for token=0x%{public}llx",
                  static_cast<unsigned long long>(tokenAddr));
        }

        // G2.14m (2026-05-01): RETIRED proactive INACTIVE echo.
        // Earlier G2.3 hack synthesized AbilityTransitionDone(INACTIVE=1) right after
        // AttachAbilityThread to stop AMS LIFECYCLE_HALF_TIMEOUT. That worked but
        // collapsed OH's two-phase lifecycle (Application.foreground vs Activity.resume)
        // into one Android LaunchActivityItem+ResumeActivityItem transaction, which
        // raced AMS state machine and made AbilityTransitionDone(FG) hit rc=22.
        //
        // Correct two-phase flow (now active):
        //   1. AttachAbilityThread (above) → AMS::SetScheduler → isReady_=true →
        //      AppMS::MoveToForeground → AppMS::ScheduleForegroundRunning IPC →
        //      adapter ScheduleForegroundApplication → notifyForegroundDeferred →
        //      next main-looper iter → ApplicationForegrounded → AMS state→FOREGROUNDING
        //   2. AMS::ScheduleAbilityTransaction(FOREGROUND_NEW) IPC → adapter
        //      AbilitySchedulerAdapter::ScheduleAbilityTransaction →
        //      Java onScheduleAbilityTransaction → ResumeActivityItem transaction →
        //      Activity.onResume → activityResumed → AbilityTransitionDone(FG) rc=0
        //
        // No INACTIVE needs to be synthesized — AMS doesn't require it for the
        // launch→foreground path. INACTIVE only appears when foregrounded ability
        // is later paused (Activity.onPause), which is naturally driven by
        // Android lifecycle then.
    }

    jclass bridgeClass = adapter_bridge_load_class(env, "adapter.activity.AppSchedulerBridge");
    if (bridgeClass != nullptr) {
        // New signature (B.47): nativeOnScheduleLaunchAbility(Object, String, String, int, String, String, long)
        // params: appThread, bundleName, abilityName, abilityRecordId, abilityJson, wantJson, ohTokenAddr
        jmethodID onLaunch = env->GetStaticMethodID(bridgeClass,
            "nativeOnScheduleLaunchAbility",
            "(Ljava/lang/Object;Ljava/lang/String;Ljava/lang/String;ILjava/lang/String;Ljava/lang/String;J)V");
        if (onLaunch != nullptr) {
            jstring jBundle  = env->NewStringUTF(info.bundleName.c_str());
            jstring jAbility = env->NewStringUTF(info.name.c_str());
            jstring jAbJson  = env->NewStringUTF(abilityJsonStr.c_str());
            jstring jWantJson = env->NewStringUTF(wantJsonStr.c_str());
            env->CallStaticVoidMethod(bridgeClass, onLaunch, app_thread_,
                                      jBundle, jAbility,
                                      static_cast<jint>(abilityRecordId),
                                      jAbJson, jWantJson, tokenAddr);
            env->DeleteLocalRef(jBundle);
            env->DeleteLocalRef(jAbility);
            env->DeleteLocalRef(jAbJson);
            env->DeleteLocalRef(jWantJson);
            if (env->ExceptionCheck()) {
                ALOGE("[B47-SLA] Java exception thrown by nativeOnScheduleLaunchAbility");
                env->ExceptionDescribe();
                env->ExceptionClear();
            }
        } else {
            ALOGW("[B47-SLA] nativeOnScheduleLaunchAbility (new sig) not found");
            if (env->ExceptionCheck()) env->ExceptionClear();
        }
        env->DeleteLocalRef(bridgeClass);
    } else {
        ALOGW("[B47-SLA] AppSchedulerBridge class not found");
        if (env->ExceptionCheck()) env->ExceptionClear();
    }

    if (needDetach) {
        jvm_->DetachCurrentThread();
    }
}

void AppSchedulerAdapter::ScheduleCleanAbility(const OHOS::sptr<OHOS::IRemoteObject> &token,
                                                bool isCacheProcess)
{
    ALOGI("[BRIDGED] ScheduleCleanAbility(cache=%{public}d) "
          "-> scheduleTransaction(DestroyActivityItem)", isCacheProcess);

    // Bridge to Android IApplicationThread.scheduleTransaction with DestroyActivityItem.
    // Similar to ScheduleLaunchAbility, the actual transaction construction is
    // delegated to the Java bridge layer.
    std::lock_guard<std::mutex> lock(jni_mutex_);

    if (app_thread_ == nullptr || app_thread_class_ == nullptr) {
        ALOGW("ScheduleCleanAbility: IApplicationThread ref is null");
        return;
    }

    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env == nullptr) {
        ALOGE("ScheduleCleanAbility: Failed to obtain JNIEnv");
        return;
    }

    jclass bridgeClass = adapter_bridge_load_class(env, "adapter.activity.AppSchedulerBridge");
    if (bridgeClass != nullptr) {
        jmethodID onClean = env->GetStaticMethodID(bridgeClass,
            "nativeOnScheduleCleanAbility", "(Ljava/lang/Object;JZ)V");
        if (onClean != nullptr) {
            // 2026-05-26 Layer 2: thread the OH AbilityRecord token addr so the
            // Java bridge resolves the exact AOSP Activity via OhTokenRegistry and
            // schedules its DestroyActivityItem (see mission_group_design.html §15).
            jlong tokenAddr = (token != nullptr)
                ? reinterpret_cast<jlong>(token.GetRefPtr()) : 0;
            env->CallStaticVoidMethod(bridgeClass, onClean, app_thread_,
                                      tokenAddr, static_cast<jboolean>(isCacheProcess));
            if (env->ExceptionCheck()) {
                ALOGE("ScheduleCleanAbility: Java exception");
                env->ExceptionDescribe();
                env->ExceptionClear();
            }
        } else {
            ALOGW("ScheduleCleanAbility: nativeOnScheduleCleanAbility not found");
            env->ExceptionClear();
        }
        env->DeleteLocalRef(bridgeClass);
    } else {
        ALOGW("ScheduleCleanAbility: AppSchedulerBridge class not found");
        env->ExceptionClear();
    }

    if (needDetach) {
        jvm_->DetachCurrentThread();
    }
}

// ================================================================
// Category 5: Configuration / Profile
// ================================================================

void AppSchedulerAdapter::ScheduleConfigurationUpdated(
    const OHOS::AppExecFwk::Configuration &config,
    OHOS::AppExecFwk::ConfigUpdateReason reason)
{
    ALOGI("[BRIDGED] ScheduleConfigurationUpdated(reason=%{public}d) "
          "-> scheduleConfigurationChanged", static_cast<int>(reason));

    // Bridge to IApplicationThread.scheduleConfigurationChanged.
    // OH Configuration fields are converted to Android Configuration in the Java layer.
    std::lock_guard<std::mutex> lock(jni_mutex_);

    if (app_thread_ == nullptr || app_thread_class_ == nullptr) {
        ALOGW("ScheduleConfigurationUpdated: IApplicationThread ref is null");
        return;
    }

    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env == nullptr) {
        ALOGE("ScheduleConfigurationUpdated: Failed to obtain JNIEnv");
        return;
    }

    jclass bridgeClass = adapter_bridge_load_class(env, "adapter.activity.AppSchedulerBridge");
    if (bridgeClass != nullptr) {
        jmethodID onConfig = env->GetStaticMethodID(bridgeClass,
            "nativeOnScheduleConfigurationUpdated", "(Ljava/lang/Object;[Ljava/lang/String;I)V");
        if (onConfig != nullptr) {
            // OH sends a DIFF (only the changed keys); GetItem returns "" for a
            // key that is not in it.  Same key set and format as the launch path
            // (Runtime_Configuration_Change_design.html 4.2) -- GetName() is a
            // display-prefixed JSON ("0#key") in a different format.
            jobjectArray jKvArr = MakeOhConfigKvArray(env, config);
            env->CallStaticVoidMethod(bridgeClass, onConfig, app_thread_, jKvArr,
                                      static_cast<jint>(reason));
            env->DeleteLocalRef(jKvArr);
            if (env->ExceptionCheck()) {
                ALOGE("ScheduleConfigurationUpdated: Java exception");
                env->ExceptionDescribe();
                env->ExceptionClear();
            }
        } else {
            ALOGW("ScheduleConfigurationUpdated: native method not found");
            env->ExceptionClear();
        }
        env->DeleteLocalRef(bridgeClass);
    } else {
        ALOGW("ScheduleConfigurationUpdated: AppSchedulerBridge class not found");
        env->ExceptionClear();
    }

    if (needDetach) {
        jvm_->DetachCurrentThread();
    }
}

void AppSchedulerAdapter::ScheduleProfileChanged(const OHOS::AppExecFwk::Profile &profile)
{
    ALOGD("[OH_ONLY] ScheduleProfileChanged - OH Profile, partial Configuration mapping");
}

// ================================================================
// Category 6: Service / Process
// ================================================================

void AppSchedulerAdapter::ScheduleAcceptWant(const OHOS::AAFwk::Want &want,
                                              const std::string &moduleName)
{
    // SPECIFIED launch: OH MainThread::HandleScheduleAcceptWant answers
    // IAppMgr::ScheduleAcceptWantDone(recordId, want, flag); OH reuses the
    // session whose flag matches, else creates one; AppMgr kills the process
    // when no answer arrives (START_SPECIFIED_ABILITY_TIMEOUT).  The flag is the
    // Android task key (AOSP ActivityStarter.resolveReusableTask), computed on
    // this IPC thread by AppSchedulerBridge.computeAcceptWantFlag -- never via
    // the main looper, which may be busy.  Any failure answers a unique flag
    // (a new instance) so the answer always goes out.
    std::string flag;
    nlohmann::json wantJson;
    wantJson["bundleName"]  = want.GetElement().GetBundleName();
    wantJson["abilityName"] = want.GetElement().GetAbilityName();
    wantJson["moduleName"]  = want.GetElement().GetModuleName();
    wantJson["action"]      = want.GetAction();
    wantJson["uri"]         = want.GetUriString();
    wantJson["type"]        = want.GetType();
    wantJson["flags"]       = static_cast<int>(want.GetFlags());
    nlohmann::json paramsJson;
    OHOS::AAFwk::to_json(paramsJson, want.GetParams());
    wantJson["parameters"]  = paramsJson;

    JNIEnv* env = nullptr;
    bool needDetach = getJNIEnv(&env);
    if (env != nullptr) {
        jclass cls = adapter_bridge_load_class(env, "adapter.activity.AppSchedulerBridge");
        jmethodID mid = (cls != nullptr)
                ? env->GetStaticMethodID(cls, "computeAcceptWantFlag",
                                         "(Ljava/lang/String;)Ljava/lang/String;")
                : nullptr;
        if (mid != nullptr) {
            jstring jWant = env->NewStringUTF(wantJson.dump().c_str());
            jstring jFlag = static_cast<jstring>(env->CallStaticObjectMethod(cls, mid, jWant));
            if (env->ExceptionCheck()) {
                env->ExceptionDescribe();
                env->ExceptionClear();
            } else if (jFlag != nullptr) {
                const char* c = env->GetStringUTFChars(jFlag, nullptr);
                if (c != nullptr) {
                    flag = c;
                    env->ReleaseStringUTFChars(jFlag, c);
                }
                env->DeleteLocalRef(jFlag);
            }
            if (jWant != nullptr) env->DeleteLocalRef(jWant);
        } else {
            env->ExceptionClear();
            ALOGE("ScheduleAcceptWant: AppSchedulerBridge.computeAcceptWantFlag not found");
        }
        if (needDetach) jvm_->DetachCurrentThread();
    }
    if (flag.empty()) {
        static std::atomic<uint64_t> seq{0};
        auto now = std::chrono::steady_clock::now().time_since_epoch();
        flag = "u:native:" + std::to_string(
                std::chrono::duration_cast<std::chrono::milliseconds>(now).count()) +
                ":" + std::to_string(++seq);
        ALOGW("ScheduleAcceptWant: no task key computed -> unique flag (new instance)");
    }
    ALOGI("ScheduleAcceptWant(module=%{public}s, ability=%{public}s) -> flag=%{public}s",
          moduleName.c_str(), want.GetElement().GetAbilityName().c_str(), flag.c_str());
    OHAppMgrClient::getInstance().scheduleAcceptWantDone(want, flag);
}

void AppSchedulerAdapter::SchedulePrepareTerminate(const std::string &moduleName)
{
    ALOGD("[OH_ONLY] SchedulePrepareTerminate(module=%{public}s) - "
          "OH module terminate, Android uses onDestroy", moduleName.c_str());
}

void AppSchedulerAdapter::ScheduleNewProcessRequest(const OHOS::AAFwk::Want &want,
                                                     const std::string &moduleName)
{
    ALOGD("[OH_ONLY] ScheduleNewProcessRequest(module=%{public}s) - "
          "OH new process request, logged only", moduleName.c_str());
}

// ================================================================
// Category 7: Hot Fix / Quick Fix (OH_ONLY)
// ================================================================

int32_t AppSchedulerAdapter::ScheduleNotifyLoadRepairPatch(
    const std::string &bundleName,
    const OHOS::sptr<OHOS::AppExecFwk::IQuickFixCallback> &callback,
    const int32_t recordId)
{
    ALOGD("[OH_ONLY] ScheduleNotifyLoadRepairPatch(bundle=%{public}s, record=%{public}d) - "
          "OH hot-fix, no Android equivalent", bundleName.c_str(), recordId);
    return 0;
}

int32_t AppSchedulerAdapter::ScheduleNotifyHotReloadPage(
    const OHOS::sptr<OHOS::AppExecFwk::IQuickFixCallback> &callback,
    const int32_t recordId)
{
    ALOGD("[OH_ONLY] ScheduleNotifyHotReloadPage(record=%{public}d) - "
          "OH hot reload, no Android equivalent", recordId);
    return 0;
}

int32_t AppSchedulerAdapter::ScheduleNotifyUnLoadRepairPatch(
    const std::string &bundleName,
    const OHOS::sptr<OHOS::AppExecFwk::IQuickFixCallback> &callback,
    const int32_t recordId)
{
    ALOGD("[OH_ONLY] ScheduleNotifyUnLoadRepairPatch(bundle=%{public}s, record=%{public}d) - "
          "OH hot-fix, no Android equivalent", bundleName.c_str(), recordId);
    return 0;
}

// ================================================================
// Category 8: Fault / Debug
// ================================================================

int32_t AppSchedulerAdapter::ScheduleNotifyAppFault(const OHOS::AppExecFwk::FaultData &faultData)
{
    ALOGD("[OH_ONLY] ScheduleNotifyAppFault - OH fault notification, logged only");
    return 0;
}

int32_t AppSchedulerAdapter::ScheduleChangeAppGcState(int32_t state, uint64_t tid)
{
    ALOGD("[OH_ONLY] ScheduleChangeAppGcState(state=%{public}d, tid=%{public}llu) - "
          "OH NativeEngine GC, Android uses ART GC",
          state, static_cast<unsigned long long>(tid));
    return 0;
}

void AppSchedulerAdapter::AttachAppDebug(bool isDebugFromLocal)
{
    ALOGD("[OH_ONLY] AttachAppDebug(local=%{public}d) - OH debug attach, mechanism differs from Android",
          isDebugFromLocal);
}

void AppSchedulerAdapter::DetachAppDebug()
{
    ALOGD("[OH_ONLY] DetachAppDebug - no Android detach equivalent");
}

// ================================================================
// Category 9: IPC / FFRT / ArkWeb Dump (OH_ONLY)
// ================================================================

int32_t AppSchedulerAdapter::ScheduleDumpIpcStart(std::string &result)
{
    ALOGD("[OH_ONLY] ScheduleDumpIpcStart - OH IPC diagnostics, no Android equivalent");
    result = "Not supported in adapter mode";
    return 0;
}

int32_t AppSchedulerAdapter::ScheduleDumpIpcStop(std::string &result)
{
    ALOGD("[OH_ONLY] ScheduleDumpIpcStop - OH IPC diagnostics, no Android equivalent");
    result = "Not supported in adapter mode";
    return 0;
}

int32_t AppSchedulerAdapter::ScheduleDumpIpcStat(std::string &result)
{
    ALOGD("[OH_ONLY] ScheduleDumpIpcStat - OH IPC diagnostics, no Android equivalent");
    result = "Not supported in adapter mode";
    return 0;
}

void AppSchedulerAdapter::ScheduleCacheProcess()
{
    ALOGD("[OH_ONLY] ScheduleCacheProcess - OH process cache, Android uses oom_adj");
}

int32_t AppSchedulerAdapter::ScheduleDumpFfrt(std::string &result)
{
    ALOGD("[OH_ONLY] ScheduleDumpFfrt - OH FFRT diagnostics, no Android equivalent");
    result = "Not supported in adapter mode";
    return 0;
}

int32_t AppSchedulerAdapter::ScheduleDumpArkWeb(const std::string &customArgs, std::string &result)
{
    ALOGD("[OH_ONLY] ScheduleDumpArkWeb - OH ArkWeb diagnostics, no Android equivalent");
    result = "Not supported in adapter mode";
    return 0;
}

void AppSchedulerAdapter::ScheduleClearPageStack()
{
    ALOGD("[OH_ONLY] ScheduleClearPageStack - OH recovery specific");
}

void AppSchedulerAdapter::SetWatchdogBackgroundStatus(bool status)
{
    ALOGD("[OH_ONLY] SetWatchdogBackgroundStatus(status=%{public}d) - "
          "OH watchdog, Android uses ANR mechanism", status);
}

void AppSchedulerAdapter::OnLoadAbilityFinished(uint64_t callbackId, int32_t pid)
{
    ALOGD("[OH_ONLY] OnLoadAbilityFinished(callbackId=%{public}llu, pid=%{public}d) - "
          "OH ability load completion callback",
          static_cast<unsigned long long>(callbackId), pid);
}

}  // namespace oh_adapter

// ---------------------------------------------------------------------------
// nativeAttachAbilityThread — issue the deferred AttachAbilityThread IPC.
//
// Called from AppSchedulerBridge.doScheduleLaunchAbility, i.e. from a main-looper
// Runnable that is queued after the bind Runnable, so by the time this runs the
// Android application really is bound. That matches OH's own ordering, where
// ScheduleLaunchApplication has completed before ScheduleLaunchAbility is
// dispatched, and it keeps OH's two budgets doing what they were sized for:
// LOAD covers the application bind, FOREGROUND covers ability create -> resume
// (mission_list_manager.cpp arms the foreground timer inside its
// AttachAbilityThread handling).
//
// Registered explicitly via RegisterNatives from appspawnx_runtime.cpp, because
// adapter.activity.AppSchedulerBridge lives in a PathClassLoader jar and JNI
// name resolution does not reach it.
// ---------------------------------------------------------------------------
extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeAttachAbilityThread(
        JNIEnv* /*env*/, jclass /*clazz*/, jlong tokenAddr) {
    OHOS::sptr<oh_adapter::AbilitySchedulerAdapter> scheduler;
    OHOS::sptr<OHOS::IRemoteObject> token;
    {
        std::lock_guard<std::mutex> lk(oh_adapter::g_schedulerMapMu);
        auto sit = oh_adapter::g_schedulerMap.find(tokenAddr);
        auto tit = oh_adapter::g_tokenMap.find(tokenAddr);
        if (sit == oh_adapter::g_schedulerMap.end() || tit == oh_adapter::g_tokenMap.end()) {
            ALOGW("[G2.2] nativeAttachAbilityThread: no scheduler for token=0x%{public}llx",
                  static_cast<unsigned long long>(tokenAddr));
            return;
        }
        scheduler = sit->second;
        token = tit->second;
    }
    auto proxy = oh_adapter::OHAbilityManagerClient::getInstance().getProxy();
    if (proxy == nullptr) {
        ALOGW("[G2.2] nativeAttachAbilityThread: AMS proxy not connected (token=0x%{public}llx)",
              static_cast<unsigned long long>(tokenAddr));
        return;
    }
    int rc = proxy->AttachAbilityThread(scheduler, token);
    ALOGI("[G2.2] AttachAbilityThread(token=0x%{public}llx) rc=%{public}d (deferred, post-bind)",
          static_cast<unsigned long long>(tokenAddr), rc);
}

// ---------------------------------------------------------------------------
// T112: answers for a launch that produced no Activity.  On AppSchedulerBridge
// itself (registered with nativeAttachAbilityThread, which the launch already
// used), not on ActivityClientControllerAdapter, so a launch that failed because
// that class could not link is still answered.  The token is the sptr held in
// g_tokenMap since ScheduleLaunchAbility (copied under g_schedulerMapMu, kept
// alive through the IPC), never the raw address.  g_tokenMap keeps the token
// after the clean: what keeps a stale answer from going out is the Java
// registry (OhTokenRegistry.answerFailedLaunch checks the session under its
// lock; a removed session is never answered).
// ---------------------------------------------------------------------------
static OHOS::sptr<OHOS::IRemoteObject> heldToken(jlong tokenAddr)
{
    std::lock_guard<std::mutex> lk(oh_adapter::g_schedulerMapMu);
    auto it = oh_adapter::g_tokenMap.find(tokenAddr);
    return it == oh_adapter::g_tokenMap.end() ? nullptr : it->second;
}

// AbilityTransitionDone(token, wireState): wireState is an AbilityLifeCycleState
// value as sent on the wire (FOREGROUND_FAILED 8, BACKGROUND_NEW 6, INITIAL 0).
extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeFailedLaunchTransitionDone(
        JNIEnv* /*env*/, jclass /*clazz*/, jlong tokenAddr, jint wireState) {
    OHOS::sptr<OHOS::IRemoteObject> token = heldToken(tokenAddr);
    auto proxy = oh_adapter::OHAbilityManagerClient::getInstance().getProxy();
    if (token == nullptr || proxy == nullptr) {
        ALOGW("[T112] failed launch: no token / AMS proxy for token=0x%{public}llx, state %{public}d not sent",
              static_cast<unsigned long long>(tokenAddr), static_cast<int>(wireState));
        return -1;
    }
    OHOS::AAFwk::PacMap saveData;
    int rc = proxy->AbilityTransitionDone(token, wireState, saveData);
    ALOGI("[T112] failed launch: AbilityTransitionDone(token=0x%{public}llx, %{public}d) rc=%{public}d",
          static_cast<unsigned long long>(tokenAddr), static_cast<int>(wireState), rc);
    return rc;
}

// AbilityCleaned(token), as OH MainThread::HandleCleanAbility answers a clean.
extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeAbilityCleaned(
        JNIEnv* /*env*/, jclass /*clazz*/, jlong tokenAddr) {
    OHOS::sptr<OHOS::IRemoteObject> token = heldToken(tokenAddr);
    if (token == nullptr) {
        ALOGW("[T112] AbilityCleaned: no token for 0x%{public}llx", static_cast<unsigned long long>(tokenAddr));
        return;
    }
    oh_adapter::OHAppMgrClient::getInstance().abilityCleaned(token);
}
