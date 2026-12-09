/*
 * oh_thermal_client.cpp
 *
 * JNI backend for adapter.thermal.ThermalManagerAdapter (liboh_adapter_bridge.so).
 * Runs IN THE APP PROCESS, so the IPC to the OH thermal_manager system ability
 * carries the app identity.
 *
 * Bridges to OHOS::PowerMgr::ThermalMgrClient
 * (base/powermgr/thermal_manager/interfaces/inner_api/native/include/
 *  thermal_mgr_client.h) via liboh_kit_thermal.so.
 *
 *   nativeGetThermalLevel()          -> GetThermalLevel()
 *   nativeGetSensorTemp(ohSensorType) -> GetThermalSensorTemp(SensorType)
 *   nativeStartLevelWatch/Stop       -> Subscribe/UnSubscribeThermalLevelCallback
 *   nativeStartTempWatch/Stop        -> Subscribe/UnSubscribeThermalTempCallback
 *
 * Why this domain exists: AOSP's SystemServiceRegistry builds PowerManager from
 * BOTH the "power" and the "thermalservice" binders, so without a thermalservice
 * route getSystemService(POWER_SERVICE) returns null and the whole power domain
 * is unreachable from an app.
 *
 * Threading: OH callbacks arrive on an IPC binder thread.  This file does value
 * marshalling only and calls straight back into a static Java method; the
 * registry, the fan-out snapshot and the Android-side listener contract all live
 * in ThermalManagerAdapter.java.  Nothing here touches the main looper, because
 * IThermalStatusListener / IThermalEventListener are oneway on the Android side
 * and their callers do not require a particular thread.
 *
 * Failure honesty: OH's GetThermalSensorTemp swallows the underlying success
 * flag -- it calls the PRIVATE GetThermalSrvSensorInfo, ignores its bool, and
 * returns the default-constructed temperature on failure.  There is therefore
 * NO client-side signal that separates "query failed" from "really 0 mC", and
 * this file does not invent one: it returns the raw reading and the Java side
 * drops zero readings, with the reason logged once.  Dropping a genuine 0.000 C
 * reading is a known, documented inaccuracy (see the design doc gap list); a
 * fabricated success flag would be worse, because it would make a failed query
 * look like a measurement.
 *
 * See doc/design/sub-service/thermal_service_adapter_design.html (ch3-ch6).
 */

#include <jni.h>

#include <map>
#include <mutex>
#include <string>
#include <vector>

#include "hilog/log.h"

#include "thermal_level_info.h"
#include "thermal_mgr_client.h"
#include "thermal_srv_sensor_info.h"

#include "thermal_level_callback_stub.h"
#include "thermal_temp_callback_stub.h"

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_ThermalJni"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
namespace {


using OHOS::PowerMgr::SensorType;
using OHOS::PowerMgr::ThermalLevel;
using OHOS::PowerMgr::ThermalLevelCallbackStub;
using OHOS::PowerMgr::ThermalMgrClient;
using OHOS::PowerMgr::ThermalTempCallbackStub;

// Cached so the binder threads can attach and reach the Java side.
JavaVM* g_vm = nullptr;
jclass g_adapterCls = nullptr;        // global ref to adapter/thermal/ThermalManagerAdapter
jmethodID g_onLevel = nullptr;        // static void onOhThermalLevel(int)
jmethodID g_onTemp = nullptr;         // static void onOhThermalTemp(String[], int[])

std::mutex g_watchMutex;
OHOS::sptr<ThermalLevelCallbackStub> g_levelCb;
OHOS::sptr<ThermalTempCallbackStub> g_tempCb;

ThermalMgrClient& Client() {
    return ThermalMgrClient::GetInstance();
}

// RAII attach for the OH binder thread that delivers a callback.
//
// This stays on the binder thread deliberately: the JNI upcall is cheap and the
// looper hop happens once, on the Java side (ThermalManagerAdapter.onOhThermalLevel
// / onOhThermalTemp post to the main looper before any listener fan-out).
// Doing it here as well would mean two hops for the same event and two places to
// keep in sync; doing it in NEITHER place is what let an OH binder thread run an
// app's listener directly (2026-09-10 -- chromium hands such an event to its own
// thread pool, and the foreign-thread access ends in a null dereference).
class ScopedEnv {
public:
    ScopedEnv() {
        if (g_vm == nullptr) return;
        if (g_vm->GetEnv(reinterpret_cast<void**>(&env_), JNI_VERSION_1_6) == JNI_OK) return;
        JavaVMAttachArgs args = { JNI_VERSION_1_6, const_cast<char*>("oh_thermal_cb"), nullptr };
        if (g_vm->AttachCurrentThread(&env_, &args) == JNI_OK) {
            attached_ = true;
        } else {
            env_ = nullptr;
        }
    }
    ~ScopedEnv() {
        if (attached_ && g_vm != nullptr) g_vm->DetachCurrentThread();
    }
    JNIEnv* get() const { return env_; }

private:
    JNIEnv* env_ = nullptr;
    bool attached_ = false;
};

class LevelCallback : public ThermalLevelCallbackStub {
public:
    bool OnThermalLevelChanged(ThermalLevel level) override {
        Deliver(level);
        return true;
    }
    bool OnAsyncThermalLevelChanged(ThermalLevel level) override {
        Deliver(level);
        return true;
    }

private:
    static void Deliver(ThermalLevel level) {
        ScopedEnv se;
        JNIEnv* env = se.get();
        if (env == nullptr || g_adapterCls == nullptr || g_onLevel == nullptr) {
            LOGW("LevelCallback: no JNI env, dropping level=%{public}d", static_cast<int>(level));
            return;
        }
        env->CallStaticVoidMethod(g_adapterCls, g_onLevel, static_cast<jint>(level));
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
    }
};

class TempCallback : public ThermalTempCallbackStub {
public:
    bool OnThermalTempChanged(OHOS::PowerMgr::IThermalTempCallback::TempCallbackMap& map) override {
        ScopedEnv se;
        JNIEnv* env = se.get();
        if (env == nullptr || g_adapterCls == nullptr || g_onTemp == nullptr) {
            LOGW("TempCallback: no JNI env, dropping %{public}zu readings", map.size());
            return true;
        }
        const jsize n = static_cast<jsize>(map.size());
        jclass strCls = env->FindClass("java/lang/String");
        if (strCls == nullptr) { env->ExceptionClear(); return true; }
        jobjectArray names = env->NewObjectArray(n, strCls, nullptr);
        jintArray temps = env->NewIntArray(n);
        if (names == nullptr || temps == nullptr) {
            env->ExceptionClear();
            env->DeleteLocalRef(strCls);
            return true;
        }
        std::vector<jint> buf;
        buf.reserve(map.size());
        jsize i = 0;
        for (const auto& kv : map) {
            jstring s = env->NewStringUTF(kv.first.c_str());
            env->SetObjectArrayElement(names, i, s);
            env->DeleteLocalRef(s);
            buf.push_back(static_cast<jint>(kv.second));
            ++i;
        }
        env->SetIntArrayRegion(temps, 0, n, buf.data());
        env->CallStaticVoidMethod(g_adapterCls, g_onTemp, names, temps);
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        env->DeleteLocalRef(names);
        env->DeleteLocalRef(temps);
        env->DeleteLocalRef(strCls);
        return true;
    }
};
}  // namespace

extern "C" {

// ------------------------------------------------------------------ queries

// OH ThermalLevel value.  A disconnected client yields COOL (GetThermalLevel
// seeds its local with COOL and GetLevel returns early on a failed Connect),
// so this value alone cannot prove the service was reached -- the Java side
// says so in its log rather than pretending the reading is authoritative.
JNIEXPORT jint JNICALL
Java_adapter_thermal_ThermalManagerAdapter_nativeGetThermalLevel(JNIEnv*, jclass) {
    ThermalLevel level = Client().GetThermalLevel();
    return static_cast<jint>(level);
}

// Returns the raw OH reading in millidegree Celsius.  See the "Failure honesty"
// note at the top of this file: OH gives the client no way to tell a failed
// query from a real 0, so no success flag is returned here.  Callers must treat
// 0 as "no usable reading".
JNIEXPORT jint JNICALL
Java_adapter_thermal_ThermalManagerAdapter_nativeGetSensorTemp(
        JNIEnv*, jclass, jint ohSensorType) {
    SensorType type = static_cast<SensorType>(ohSensorType);
    return static_cast<jint>(Client().GetThermalSensorTemp(type));
}

// ---------------------------------------------------------------- callbacks

JNIEXPORT jboolean JNICALL
Java_adapter_thermal_ThermalManagerAdapter_nativeStartLevelWatch(JNIEnv*, jclass) {
    std::lock_guard<std::mutex> lock(g_watchMutex);
    if (g_levelCb != nullptr) return JNI_TRUE;
    g_levelCb = new (std::nothrow) LevelCallback();
    if (g_levelCb == nullptr) return JNI_FALSE;
    bool ok = Client().SubscribeThermalLevelCallback(g_levelCb);
    if (!ok) {
        LOGW("nativeStartLevelWatch: SubscribeThermalLevelCallback refused");
        g_levelCb = nullptr;
        return JNI_FALSE;
    }
    LOGI("nativeStartLevelWatch: subscribed");
    return JNI_TRUE;
}

JNIEXPORT jboolean JNICALL
Java_adapter_thermal_ThermalManagerAdapter_nativeStopLevelWatch(JNIEnv*, jclass) {
    std::lock_guard<std::mutex> lock(g_watchMutex);
    if (g_levelCb == nullptr) return JNI_TRUE;
    bool ok = Client().UnSubscribeThermalLevelCallback(g_levelCb);
    g_levelCb = nullptr;
    LOGI("nativeStopLevelWatch: unsubscribed ok=%{public}d", ok ? 1 : 0);
    return ok ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jboolean JNICALL
Java_adapter_thermal_ThermalManagerAdapter_nativeStartTempWatch(
        JNIEnv* env, jclass, jobjectArray sensorNames) {
    std::vector<std::string> typeList;
    if (sensorNames != nullptr) {
        const jsize n = env->GetArrayLength(sensorNames);
        for (jsize i = 0; i < n; ++i) {
            jstring s = static_cast<jstring>(env->GetObjectArrayElement(sensorNames, i));
            if (s == nullptr) continue;
            const char* c = env->GetStringUTFChars(s, nullptr);
            if (c != nullptr) {
                typeList.emplace_back(c);
                env->ReleaseStringUTFChars(s, c);
            }
            env->DeleteLocalRef(s);
        }
    }
    if (typeList.empty()) {
        LOGW("nativeStartTempWatch: empty sensor list, nothing to subscribe");
        return JNI_FALSE;
    }

    std::lock_guard<std::mutex> lock(g_watchMutex);
    if (g_tempCb != nullptr) return JNI_TRUE;
    g_tempCb = new (std::nothrow) TempCallback();
    if (g_tempCb == nullptr) return JNI_FALSE;
    bool ok = Client().SubscribeThermalTempCallback(typeList, g_tempCb);
    if (!ok) {
        LOGW("nativeStartTempWatch: SubscribeThermalTempCallback refused");
        g_tempCb = nullptr;
        return JNI_FALSE;
    }
    LOGI("nativeStartTempWatch: subscribed to %{public}zu sensors", typeList.size());
    return JNI_TRUE;
}

JNIEXPORT jboolean JNICALL
Java_adapter_thermal_ThermalManagerAdapter_nativeStopTempWatch(JNIEnv*, jclass) {
    std::lock_guard<std::mutex> lock(g_watchMutex);
    if (g_tempCb == nullptr) return JNI_TRUE;
    bool ok = Client().UnSubscribeThermalTempCallback(g_tempCb);
    g_tempCb = nullptr;
    LOGI("nativeStopTempWatch: unsubscribed ok=%{public}d", ok ? 1 : 0);
    return ok ? JNI_TRUE : JNI_FALSE;
}

}  // extern "C"

// ---------------------------------------------------------------------------
// RegisterNatives entry.
// ---------------------------------------------------------------------------
int register_ThermalManagerAdapter(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/thermal/ThermalManagerAdapter");
    if (cls == nullptr) {
        env->ExceptionClear();
        LOGW("register_ThermalManagerAdapter: FindClass failed");
        return -1;
    }

    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeGetThermalLevel"), const_cast<char*>("()I"),
          reinterpret_cast<void*>(Java_adapter_thermal_ThermalManagerAdapter_nativeGetThermalLevel) },
        { const_cast<char*>("nativeGetSensorTemp"), const_cast<char*>("(I)I"),
          reinterpret_cast<void*>(Java_adapter_thermal_ThermalManagerAdapter_nativeGetSensorTemp) },
        { const_cast<char*>("nativeStartLevelWatch"), const_cast<char*>("()Z"),
          reinterpret_cast<void*>(Java_adapter_thermal_ThermalManagerAdapter_nativeStartLevelWatch) },
        { const_cast<char*>("nativeStopLevelWatch"), const_cast<char*>("()Z"),
          reinterpret_cast<void*>(Java_adapter_thermal_ThermalManagerAdapter_nativeStopLevelWatch) },
        { const_cast<char*>("nativeStartTempWatch"), const_cast<char*>("([Ljava/lang/String;)Z"),
          reinterpret_cast<void*>(Java_adapter_thermal_ThermalManagerAdapter_nativeStartTempWatch) },
        { const_cast<char*>("nativeStopTempWatch"), const_cast<char*>("()Z"),
          reinterpret_cast<void*>(Java_adapter_thermal_ThermalManagerAdapter_nativeStopTempWatch) },
    };

    jint rc = env->RegisterNatives(cls, kMethods,
                                   static_cast<jint>(sizeof(kMethods) / sizeof(kMethods[0])));
    if (rc != JNI_OK) {
        env->ExceptionClear();
        env->DeleteLocalRef(cls);
        LOGW("register_ThermalManagerAdapter: RegisterNatives failed rc=%{public}d", rc);
        return -1;
    }

    // The OH callbacks land on binder threads, so keep a global ref to the class
    // and the two static entry points; resolving them lazily from a binder
    // thread would need a class loader this process does not hand out there.
    env->GetJavaVM(&g_vm);
    g_adapterCls = static_cast<jclass>(env->NewGlobalRef(cls));
    g_onLevel = env->GetStaticMethodID(g_adapterCls, "onOhThermalLevel", "(I)V");
    g_onTemp = env->GetStaticMethodID(g_adapterCls, "onOhThermalTemp", "([Ljava/lang/String;[I)V");
    if (g_onLevel == nullptr || g_onTemp == nullptr) {
        env->ExceptionClear();
        LOGW("register_ThermalManagerAdapter: callback entry points not found — "
             "level/temp watches will drop their deliveries");
    }
    env->DeleteLocalRef(cls);

    LOGI("register_ThermalManagerAdapter: OK 6 methods");
    return 0;
}
