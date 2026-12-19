/*
 * oh_param_watcher.cpp - OH system-parameter change source for Settings keys.
 *
 * Some Android Settings keys have no row in OH settingsdata; their value is
 * synthesized from an OH system parameter (ContentProviderBridge
 * synthesizeAndroidOnlyKey, e.g. the three animation scales <- ArkUI's
 * persist.sys.arkui.animationscale).  AOSP SettingsProvider bumps the key's
 * generation and notifies its URI on every write; here the write happens in
 * OH, so the change source is OH's parameter watcher:
 *
 *   WatchParameter(param)  (liboh_kit_beget_proxy: param_watcher SA 3901,
 *                           IWatcher callback stub)
 *   -> OnParamChanged on an OH IPC thread
 *   -> ContentProviderBridge.onOhParameterChanged(param, value)
 *      (Java maps the parameter to its Settings keys and runs the write-side
 *       duties: generation bump + notifyChange per key URI)
 *
 * Registration is on demand: Java calls nativeWatchParameter the first time a
 * process reads or observes a key backed by that parameter.  param_watcher
 * admits an app (uid >= 20000000) only for its whitelist, which contains
 * persist.sys.arkui.animationscale (WatcherManager::CheckAppWatchPermission).
 */
#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OHParamWatcher"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"

#include <jni.h>

#include <string>

#include "adapter_bridge.h"
#include "parameter.h"   // WatchParameter (liboh_kit_beget_proxy)

using oh_adapter::AdapterBridge;

namespace {

jclass g_cls = nullptr;          // adapter/contentprovider/ContentProviderBridge
jmethodID g_onChanged = nullptr; // static onOhParameterChanged(String, String)

// ParameterChgPtr; runs on an OH IPC thread.
void OnParamChanged(const char* key, const char* value, void* /*context*/) {
    if (key == nullptr) return;
    if (g_cls == nullptr || g_onChanged == nullptr) {
        LOGW("parameter %{public}s changed: Java upcall not bound", key);
        return;
    }
    JNIEnv* env = AdapterBridge::getInstance().getEnv();
    if (env == nullptr) {
        LOGE("parameter %{public}s changed: no JNIEnv", key);
        return;
    }
    jstring jKey = env->NewStringUTF(key);
    jstring jValue = env->NewStringUTF(value != nullptr ? value : "");
    env->CallStaticVoidMethod(g_cls, g_onChanged, jKey, jValue);
    if (env->ExceptionCheck()) {
        LOGE("parameter %{public}s changed: Java exception", key);
        env->ExceptionClear();
    }
    if (jKey) env->DeleteLocalRef(jKey);
    if (jValue) env->DeleteLocalRef(jValue);
}

// static native boolean nativeWatchParameter(String ohParam)
jboolean pw_watchParameter(JNIEnv* env, jclass /*clazz*/, jstring jParam) {
    if (jParam == nullptr) return JNI_FALSE;
    const char* p = env->GetStringUTFChars(jParam, nullptr);
    if (p == nullptr) return JNI_FALSE;
    const std::string param(p);
    env->ReleaseStringUTFChars(jParam, p);
    const int rc = WatchParameter(param.c_str(), OnParamChanged, nullptr);
    if (rc != 0) {
        LOGE("WatchParameter(%{public}s) failed rc=%{public}d -- Settings keys backed by it "
             "get no change notification", param.c_str(), rc);
        return JNI_FALSE;
    }
    LOGI("watching OH parameter %{public}s", param.c_str());
    return JNI_TRUE;
}

}  // namespace

namespace oh_adapter {

// Called from register_ContentProviderBridge with the already-found class.
int register_ContentProviderParamWatch(JNIEnv* env, jclass cls) {
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeWatchParameter"),
          const_cast<char*>("(Ljava/lang/String;)Z"),
          reinterpret_cast<void*>(pw_watchParameter) },
    };
    jint rc = env->RegisterNatives(cls, kMethods, sizeof(kMethods) / sizeof(kMethods[0]));
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("register_ContentProviderParamWatch: RegisterNatives failed rc=%{public}d", rc);
        return rc;
    }
    jmethodID m = env->GetStaticMethodID(cls, "onOhParameterChanged",
                                         "(Ljava/lang/String;Ljava/lang/String;)V");
    if (m == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("register_ContentProviderParamWatch: onOhParameterChanged not found");
        return JNI_ERR;
    }
    g_cls = static_cast<jclass>(env->NewGlobalRef(cls));
    g_onChanged = m;
    return JNI_OK;
}

}  // namespace oh_adapter
