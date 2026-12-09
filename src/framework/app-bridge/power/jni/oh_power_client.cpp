/*
 * oh_power_client.cpp
 *
 * JNI backend for adapter.power.PowerManagerAdapter (liboh_adapter_bridge.so).
 * Runs IN THE APP PROCESS with the app's uid, so every IPC to the OH power
 * system ability (SA POWER_MANAGER_SERVICE_ID = 3301) carries the app identity
 * and is subject to the same permission gates a native OH app would hit.
 *
 * Bridges to OHOS::PowerMgr::PowerMgrClient / RunningLock
 * (base/powermgr/power_manager/interfaces/inner_api/native/include/
 *  power_mgr_client.h, running_lock.h) via liboh_kit_power.so.
 *
 *   nativeAcquireRunningLock(name,type,ms) -> CreateRunningLock + Lock
 *   nativeReleaseRunningLock(handle)       -> UnLock (dtor issues Release)
 *   nativeIsScreenOn / nativeGetPowerState -> IsScreenOn / GetState
 *   nativeIsStandby / nativeGetDeviceMode  -> IsStandby / GetDeviceMode
 *   nativeWakeupDevice / SuspendDevice / RebootDevice / ShutDownDevice /
 *   nativeRefreshActivity                  -> the matching PowerMgrClient call
 *
 * Honest-boundary policy for the last group: they are REAL calls, not throws.
 * The OH server decides, and its PowerErrors value is handed back verbatim so
 * the Java side can distinguish "permission denied by OH" (201/202) from
 * "connection failed" (4900101) from success.  A blanket SecurityException in
 * native code would have hidden which of the three actually happened.
 *
 * See doc/design/sub-service/power_manager_adapter_design_v2.html (ch4-ch6).
 */

#include <jni.h>

#include <map>
#include <memory>
#include <string>
#include <vector>

#include "hilog/log.h"

#include "power_errors.h"
#include "power_mgr_client.h"
#include "power_mode_info.h"
#include "power_state_machine_info.h"
#include "running_lock.h"
#include "running_lock_info.h"

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_PowerJni"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
namespace {


using OHOS::PowerMgr::PowerErrors;
using OHOS::PowerMgr::PowerMgrClient;
using OHOS::PowerMgr::PowerMode;
using OHOS::PowerMgr::RunningLock;
using OHOS::PowerMgr::RunningLockInfo;
using OHOS::PowerMgr::RunningLockType;
using OHOS::PowerMgr::SuspendDeviceType;
using OHOS::PowerMgr::UserActivityType;
using OHOS::PowerMgr::WakeupDeviceType;

// Java-visible sentinel for "the OH call could not even be attempted".
// Distinct from every PowerErrors value (which are all >= 0).
constexpr jint kNotAttempted = -1;

std::string JStr(JNIEnv* env, jstring s) {
    if (s == nullptr) return std::string();
    const char* c = env->GetStringUTFChars(s, nullptr);
    std::string out = (c != nullptr) ? std::string(c) : std::string();
    if (c != nullptr) env->ReleaseStringUTFChars(s, c);
    return out;
}

PowerMgrClient& Client() {
    return PowerMgrClient::GetInstance();
}

// The handle handed to Java is a heap-allocated shared_ptr<RunningLock>.  The
// shared_ptr (not the raw RunningLock*) is what must survive: PowerMgrClient
// keeps only a weak_ptr in runningLocks_, so dropping the last strong reference
// destroys the lock — and ~RunningLock() issues ReleaseRunningLockIpc().  That
// is exactly the release semantics we want on nativeReleaseRunningLock().
using LockHandle = std::shared_ptr<RunningLock>;

RunningLockType ToRunningLockType(jint ohType) {
    switch (ohType) {
        case 0:  return RunningLockType::RUNNINGLOCK_SCREEN;
        case 2:  return RunningLockType::RUNNINGLOCK_PROXIMITY_SCREEN_CONTROL;
        case 1:
        default: return RunningLockType::RUNNINGLOCK_BACKGROUND;
    }
}
}  // namespace

extern "C" {

// ---------------------------------------------------------------- wake locks

JNIEXPORT jlong JNICALL
Java_adapter_power_PowerManagerAdapter_nativeAcquireRunningLock(
        JNIEnv* env, jclass, jstring jname, jint ohType, jint timeoutMs) {
    std::string name = JStr(env, jname);
    if (name.empty()) name = "android_wakelock";

    RunningLockType type = ToRunningLockType(ohType);
    std::shared_ptr<RunningLock> lock = Client().CreateRunningLock(name, type);
    if (lock == nullptr) {
        LOGE("nativeAcquireRunningLock: CreateRunningLock failed name=%{public}s type=%{public}d err=%{public}d",
             name.c_str(), static_cast<int>(type), static_cast<int>(Client().GetError()));
        return 0;
    }

    // timeoutMs <= 0 means "hold until released" — RunningLock::Lock() takes
    // -1 for that, so normalise anything non-positive to -1.
    int32_t ms = (timeoutMs > 0) ? static_cast<int32_t>(timeoutMs) : -1;
    OHOS::ErrCode ec = lock->Lock(ms);
    if (ec != OHOS::ERR_OK) {
        LOGE("nativeAcquireRunningLock: Lock failed name=%{public}s ec=%{public}d", name.c_str(), ec);
        return 0;
    }

    LOGI("nativeAcquireRunningLock: OK name=%{public}s type=%{public}d timeoutMs=%{public}d",
         name.c_str(), static_cast<int>(type), ms);
    return reinterpret_cast<jlong>(new LockHandle(lock));
}

JNIEXPORT jboolean JNICALL
Java_adapter_power_PowerManagerAdapter_nativeReleaseRunningLock(
        JNIEnv*, jclass, jlong handle) {
    if (handle == 0) return JNI_FALSE;
    LockHandle* holder = reinterpret_cast<LockHandle*>(handle);
    bool ok = true;
    if (*holder != nullptr) {
        OHOS::ErrCode ec = (*holder)->UnLock();
        if (ec != OHOS::ERR_OK) {
            LOGW("nativeReleaseRunningLock: UnLock ec=%{public}d (still dropping the reference)", ec);
            ok = false;
        }
    }
    // Dropping the last strong reference runs ~RunningLock() -> Release().
    delete holder;
    LOGI("nativeReleaseRunningLock: released unlockOk=%{public}d", ok ? 1 : 0);
    return ok ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jboolean JNICALL
Java_adapter_power_PowerManagerAdapter_nativeIsRunningLockTypeSupported(
        JNIEnv*, jclass, jint ohType) {
    bool supported = Client().IsRunningLockTypeSupported(ToRunningLockType(ohType));
    return supported ? JNI_TRUE : JNI_FALSE;
}

// Number of running locks the OH power service currently reports.  Returns
// kNotAttempted when the query itself failed (it is gated on the server side),
// which the Java side must NOT report as "zero locks held".
JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeQueryRunningLockCount(JNIEnv*, jclass) {
    std::map<std::string, RunningLockInfo> lists;
    if (!Client().QueryRunningLockLists(lists)) {
        LOGW("nativeQueryRunningLockCount: QueryRunningLockLists refused err=%{public}d",
             static_cast<int>(Client().GetError()));
        return kNotAttempted;
    }
    return static_cast<jint>(lists.size());
}

// ------------------------------------------------------------- screen / state

JNIEXPORT jboolean JNICALL
Java_adapter_power_PowerManagerAdapter_nativeIsScreenOn(JNIEnv*, jclass) {
    return Client().IsScreenOn() ? JNI_TRUE : JNI_FALSE;
}

// OH PowerState: AWAKE=0, FREEZE=1, INACTIVE=2, STAND_BY=3, DOZE=4, SLEEP=5,
// HIBERNATE=6, SHUTDOWN=7, UNKNOWN=0xFF.
JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeGetPowerState(JNIEnv*, jclass) {
    return static_cast<jint>(Client().GetState());
}

// -1 = the query failed (do not read as "not standby"); 0 = not standby; 1 = standby.
JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeIsStandby(JNIEnv*, jclass) {
    bool standby = false;
    PowerErrors err = Client().IsStandby(standby);
    if (err != PowerErrors::ERR_OK) {
        LOGW("nativeIsStandby: IsStandby err=%{public}d", static_cast<int>(err));
        return kNotAttempted;
    }
    return standby ? 1 : 0;
}

// OH PowerMode value, or kNotAttempted when the call was refused.
JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeGetDeviceMode(JNIEnv*, jclass) {
    PowerMode mode = Client().GetDeviceMode();
    PowerErrors err = Client().GetError();
    if (err == PowerErrors::ERR_PERMISSION_DENIED || err == PowerErrors::ERR_SYSTEM_API_DENIED ||
        err == PowerErrors::ERR_CONNECTION_FAIL) {
        LOGW("nativeGetDeviceMode: refused err=%{public}d", static_cast<int>(err));
        return kNotAttempted;
    }
    return static_cast<jint>(mode);
}

// ---------------------------------------------- privileged device transitions
//
// All five return the raw PowerErrors value.  201 = ERR_PERMISSION_DENIED,
// 202 = ERR_SYSTEM_API_DENIED, 4900101 = ERR_CONNECTION_FAIL, 0 = ERR_OK.

JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeWakeupDevice(
        JNIEnv* env, jclass, jstring jdetail) {
    std::string detail = JStr(env, jdetail);
    if (detail.empty()) detail = "android app call";
    PowerErrors err = Client().WakeupDevice(WakeupDeviceType::WAKEUP_DEVICE_APPLICATION, detail);
    LOGI("nativeWakeupDevice: detail=%{public}s err=%{public}d", detail.c_str(), static_cast<int>(err));
    return static_cast<jint>(err);
}

JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeSuspendDevice(JNIEnv*, jclass) {
    PowerErrors err = Client().SuspendDevice(SuspendDeviceType::SUSPEND_DEVICE_REASON_APPLICATION);
    LOGI("nativeSuspendDevice: err=%{public}d", static_cast<int>(err));
    return static_cast<jint>(err);
}

JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeRebootDevice(
        JNIEnv* env, jclass, jstring jreason) {
    std::string reason = JStr(env, jreason);
    PowerErrors err = Client().RebootDevice(reason);
    LOGI("nativeRebootDevice: reason=%{public}s err=%{public}d", reason.c_str(), static_cast<int>(err));
    return static_cast<jint>(err);
}

JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeShutDownDevice(
        JNIEnv* env, jclass, jstring jreason) {
    std::string reason = JStr(env, jreason);
    PowerErrors err = Client().ShutDownDevice(reason);
    LOGI("nativeShutDownDevice: reason=%{public}s err=%{public}d", reason.c_str(), static_cast<int>(err));
    return static_cast<jint>(err);
}

// Android userActivity() -> OH RefreshActivity.  The int is the OH
// UserActivityType (ATTENTION=0, BUTTON=1, TOUCH=2, ACCESSIBILITY=3,
// SOFTWARE=4, CABLE=5, OTHER=6).
JNIEXPORT jint JNICALL
Java_adapter_power_PowerManagerAdapter_nativeRefreshActivity(
        JNIEnv*, jclass, jint ohActivityType) {
    PowerErrors err = Client().RefreshActivity(
        static_cast<UserActivityType>(ohActivityType), std::string("android userActivity"));
    return static_cast<jint>(err);
}

}  // extern "C"

// ---------------------------------------------------------------------------
// RegisterNatives entry.  The Java_* long names above are kept so a missing
// registration still resolves by symbol lookup instead of failing silently.
// ---------------------------------------------------------------------------
int register_PowerManagerAdapter(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/power/PowerManagerAdapter");
    if (cls == nullptr) {
        env->ExceptionClear();
        LOGW("register_PowerManagerAdapter: FindClass failed");
        return -1;
    }

    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeAcquireRunningLock"),
          const_cast<char*>("(Ljava/lang/String;II)J"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeAcquireRunningLock) },
        { const_cast<char*>("nativeReleaseRunningLock"),
          const_cast<char*>("(J)Z"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeReleaseRunningLock) },
        { const_cast<char*>("nativeIsRunningLockTypeSupported"),
          const_cast<char*>("(I)Z"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeIsRunningLockTypeSupported) },
        { const_cast<char*>("nativeQueryRunningLockCount"),
          const_cast<char*>("()I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeQueryRunningLockCount) },
        { const_cast<char*>("nativeIsScreenOn"),
          const_cast<char*>("()Z"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeIsScreenOn) },
        { const_cast<char*>("nativeGetPowerState"),
          const_cast<char*>("()I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeGetPowerState) },
        { const_cast<char*>("nativeIsStandby"),
          const_cast<char*>("()I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeIsStandby) },
        { const_cast<char*>("nativeGetDeviceMode"),
          const_cast<char*>("()I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeGetDeviceMode) },
        { const_cast<char*>("nativeWakeupDevice"),
          const_cast<char*>("(Ljava/lang/String;)I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeWakeupDevice) },
        { const_cast<char*>("nativeSuspendDevice"),
          const_cast<char*>("()I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeSuspendDevice) },
        { const_cast<char*>("nativeRebootDevice"),
          const_cast<char*>("(Ljava/lang/String;)I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeRebootDevice) },
        { const_cast<char*>("nativeShutDownDevice"),
          const_cast<char*>("(Ljava/lang/String;)I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeShutDownDevice) },
        { const_cast<char*>("nativeRefreshActivity"),
          const_cast<char*>("(I)I"),
          reinterpret_cast<void*>(Java_adapter_power_PowerManagerAdapter_nativeRefreshActivity) },
    };

    jint rc = env->RegisterNatives(cls, kMethods,
                                   static_cast<jint>(sizeof(kMethods) / sizeof(kMethods[0])));
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        env->ExceptionClear();
        LOGW("register_PowerManagerAdapter: RegisterNatives failed rc=%{public}d", rc);
        return -1;
    }
    LOGI("register_PowerManagerAdapter: OK 13 methods");
    return 0;
}
