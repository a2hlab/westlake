// T174: re-route android.os.ServiceManagerProxy.getNativeServiceManager to the
// app process's one Java service-manager router, OHServiceManager.
//
// Why.  AOSP 17 ServiceManagerProxy's constructor (ServiceManagerNative.java,
// reached through ServiceManagerNative.asInterface -- @UnsupportedAppUsage,
// called by reflection from packers and hooking SDKs) calls the private native
// getNativeServiceManager().  libandroid_runtime binds it to
// android_os_ServiceManagerNative.cpp, which returns
// impl::getJavaServicemanagerImplPrivate...() -> libbinder's
// getBackendUnifiedServiceManager().  That entry does not go through
// setDefaultServiceManager (its own call_once), and on Bionic it loops
// WaitForProperty("servicemanager.ready") forever: no such property here
// (C855, r12.3: BabyBus x2, 360 Jiagu, the main thread blocked, no window).
// Answering it with a null backend instead is not an option either: AOSP's
// BackendUnifiedServiceManager::isDeclared then reads an uninitialised out
// parameter.
//
// What.  The bridge re-registers that one native (the last RegisterNatives
// wins; this library's JNI_OnLoad runs in the app child after
// AndroidRuntime::startReg and before ActivityThread, adapter_bridge.cpp
// kRegJNI).  The new native returns the OHServiceManager installed as
// ServiceManager.sServiceManager (OhZygoteConnection).  OHServiceManager is an
// IServiceManager.Stub, so ServiceManagerProxy's
// IServiceManager.Stub.asInterface(...) resolves it in-process to the router
// itself: a reflected proxy answers exactly as the ServiceManager statics do
// (design service_manager_adapter_design_v3 3.5), with no libbinder entry, no
// wait and no native out-parameter.
#include <jni.h>

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#define LOG_TAG "OH_SMProxyBridge"
#include "oh_adapter_log.h"

// Times register_ServiceManagerProxyBridge refused (each one also logged by hookNotInstalled).
int oh_sm_proxy_hook_failures = 0;

namespace {

const char kProxyClass[] = "android/os/ServiceManagerProxy";
const char kProxyMethod[] = "getNativeServiceManager";
const char kProxySig[] = "()Landroid/os/IBinder;";
const char kServiceManagerClass[] = "android/os/ServiceManager";
const char kRouterField[] = "sServiceManager";
const char kRouterFieldSig[] = "Landroid/os/IServiceManager;";
const char kRouterClass[] = "adapter/core/OHServiceManager";

const char kInterfaceClass[] = "android/os/IInterface";

// Global references taken at registration (JNI_OnLoad, boot class loader in
// scope); the native itself may run on any thread.
jclass g_serviceManager = nullptr;
jclass g_router = nullptr;
jclass g_stockProxy = nullptr;
jfieldID g_routerField = nullptr;
jmethodID g_routerCtor = nullptr;
jmethodID g_asBinder = nullptr;

bool clearPending(JNIEnv* env) {
    if (!env->ExceptionCheck()) return false;
    env->ExceptionClear();
    return true;
}

// A JNI lookup failed when it returned null or left an exception; the exception is cleared either way (both operands
// are always evaluated -- a short-circuit would leave a pending exception behind a null result).
bool lookupFailed(JNIEnv* env, const void* result) {
    const bool pending = clearPending(env);
    return result == nullptr || pending;
}

// What the reflected proxy is backed by, from ServiceManager.sServiceManager:
//   OHServiceManager             -> it (the router OhZygoteConnection installs)
//   null, or AOSP's own          -> a new OHServiceManager, said: libbinder's
//     ServiceManagerProxy           backend is exactly what must not be reached
//   any other IServiceManager    -> kept: its own binder (a test double or a
//                                   custom manager someone installed on purpose)
jobject ServiceManagerProxy_getNativeServiceManager(JNIEnv* env, jobject /*thiz*/) {
    jobject installed = env->GetStaticObjectField(g_serviceManager, g_routerField);
    if (installed != nullptr && env->IsInstanceOf(installed, g_router)) {
        return installed;   // an IServiceManager.Stub, i.e. an android.os.Binder
    }
    if (installed != nullptr && !env->IsInstanceOf(installed, g_stockProxy)) {
        jobject binder = env->CallObjectMethod(installed, g_asBinder);
        const bool threw = clearPending(env);
        env->DeleteLocalRef(installed);
        if (!threw && binder != nullptr) {
            LOGW("ServiceManagerProxy.getNativeServiceManager: keeping the installed non-OH IServiceManager");
            return binder;
        }
        LOGE("ServiceManagerProxy.getNativeServiceManager: the installed IServiceManager has no binder; "
             "answering with a new OHServiceManager");
        return env->NewObject(g_router, g_routerCtor);
    }
    // Not installed (yet) or AOSP's own proxy: OhZygoteConnection installs the
    // router before ActivityThread, so this is a start-up order fault -- said
    // loudly.  The answer is still the router, never libbinder's backend.
    LOGE("ServiceManagerProxy.getNativeServiceManager: ServiceManager.sServiceManager is %{public}s; "
         "answering with a new OHServiceManager",
         installed == nullptr ? "null" : "AOSP's libbinder-backed ServiceManagerProxy");
    if (installed != nullptr) env->DeleteLocalRef(installed);
    return env->NewObject(g_router, g_routerCtor);
}

jclass globalClass(JNIEnv* env, const char* name) {
    jclass local = env->FindClass(name);
    if (lookupFailed(env, local)) {
        LOGE("register_ServiceManagerProxyBridge: class %{public}s not found", name);
        return nullptr;
    }
    jclass global = static_cast<jclass>(env->NewGlobalRef(local));
    env->DeleteLocalRef(local);
    if (lookupFailed(env, global)) {   // out of global references (OOM pending): cleared, then refused
        LOGE("register_ServiceManagerProxyBridge: NewGlobalRef(%{public}s) failed", name);
        return nullptr;
    }
    return global;
}

// Every refusal of this registration ends here: one line that says the hook is
// not in place -- and so that a reflected ServiceManagerProxy would hang in
// libbinder -- whatever the cause, plus a count a test (or a crash dump) can read.
int hookNotInstalled(const char* why) {
    ++oh_sm_proxy_hook_failures;
    LOGE("ServiceManagerProxy hook NOT installed (%{public}s): a reflected ServiceManagerProxy would block in "
         "libbinder's servicemanager.ready wait", why);
    return JNI_ERR;
}

}  // namespace

// kRegJNI entry (adapter_bridge.cpp).  Every lookup the native needs is made
// here, so a missing class, field, constructor or method fails JNI_OnLoad's
// table loudly ("[JNIREG] FAILED") instead of at the first reflected call.
int register_ServiceManagerProxyBridge(JNIEnv* env) {
    g_serviceManager = globalClass(env, kServiceManagerClass);
    g_router = globalClass(env, kRouterClass);
    jclass proxy = globalClass(env, kProxyClass);
    g_stockProxy = proxy;   // the class we hook is AOSP's own proxy class: the stock manager to replace
    jclass iface = globalClass(env, kInterfaceClass);
    if (g_serviceManager == nullptr || g_router == nullptr || proxy == nullptr || iface == nullptr) {
        return hookNotInstalled("a class is missing");
    }
    g_asBinder = env->GetMethodID(iface, "asBinder", "()Landroid/os/IBinder;");
    if (lookupFailed(env, g_asBinder)) {
        LOGE("register_ServiceManagerProxyBridge: %{public}s.asBinder()Landroid/os/IBinder; not found", kInterfaceClass);
        return hookNotInstalled("IInterface.asBinder missing");
    }
    g_routerField = env->GetStaticFieldID(g_serviceManager, kRouterField, kRouterFieldSig);
    if (lookupFailed(env, g_routerField)) {
        LOGE("register_ServiceManagerProxyBridge: field %{public}s.%{public}s %{public}s not found",
             kServiceManagerClass, kRouterField, kRouterFieldSig);
        return hookNotInstalled("ServiceManager.sServiceManager missing");
    }
    g_routerCtor = env->GetMethodID(g_router, "<init>", "()V");
    if (lookupFailed(env, g_routerCtor)) {
        LOGE("register_ServiceManagerProxyBridge: %{public}s.<init>()V not found", kRouterClass);
        return hookNotInstalled("OHServiceManager() missing");
    }
    const JNINativeMethod methods[] = {
        {kProxyMethod, kProxySig, reinterpret_cast<void*>(ServiceManagerProxy_getNativeServiceManager)},
    };
    const jint rc = env->RegisterNatives(proxy, methods, 1);
    if (clearPending(env) || rc != JNI_OK) {
        LOGE("register_ServiceManagerProxyBridge: RegisterNatives %{public}s.%{public}s%{public}s failed",
             kProxyClass, kProxyMethod, kProxySig);
        return hookNotInstalled("RegisterNatives failed");
    }
    return JNI_OK;   // proxy stays referenced as g_stockProxy
}
