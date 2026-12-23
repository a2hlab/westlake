/*
 * adapter_bridge.cpp
 *
 * JNI Bridge entry point.  Connects Android Java layer with OpenHarmony C++
 * IPC framework.  Per-adapter native methods now live in dedicated cpp files
 * registered via RegisterNatives — see register_* functions below.
 *
 * This file's responsibilities (post 2026-05-19 startReg refactor):
 *   - AdapterBridge singleton (LifecycleAdapter JNI cache, DataShare init)
 *   - JNI_OnLoad: register_* dispatch for every staged module
 *   - adapter_bridge_load_class (FindClass wrapper) + explicit RegisterNatives
 *     for AppSchedulerBridge / PackageManagerAdapter (merged-jar era 2026-08-14:
 *     the D2-CL PathClassLoader over oh-adapter-runtime.jar is retired — all
 *     adapter classes live in BCP oh-adapter-framework.jar again)
 *
 * Staged source-set gates (Direction 2, impl plan 5.6 / design §8):
 *   Without OH_BRIDGE_STAGED defined every module is compiled in — the
 *   musl-era full build keeps byte-identical behavior. A staged (Bionic)
 *   build defines OH_BRIDGE_STAGED plus one OH_BRIDGE_MOD_<X> per module
 *   whose jni source set and shim library are linked this round:
 *     ABILITY (6.1) / WM (6.3) / MMI (6.6) / CES,CONNECTIVITY,DATASHARE (6.8)
 *   Two musl-era mechanisms are additionally OFF in every staged build and
 *   retire with direction 2 (no OH_BRIDGE_MOD_* will re-enable them):
 *     - preload_libmali_global (G2.14x RTLD_GLOBAL workaround; direction 2
 *       loads Mali via the EGL glue namespace, impl plan 6.7)
 *     - adapter::RegisterAllSkiaCodecs (OH libskia_canvaskit coexistence;
 *       direction 2 uses AOSP-native skia, impl plan 4.3 retirement)
 *
 * Per-class native impls and JNINativeMethod tables:
 *   - adapter/core/OHEnvironment              → oh_environment.cpp
 *   - adapter/activity/ActivityManagerAdapter → activity_manager_adapter.cpp
 *   - adapter/activity/ActivityTaskManagerAdapter
 *                                             → activity_task_manager_adapter.cpp
 *   - adapter/window/WindowManagerAdapter     → window_manager_adapter.cpp
 *   - adapter/window/WindowSessionAdapter     → window_session_adapter.cpp
 *   - adapter/window/InputEventBridge         → input_event_bridge.cpp
 *
 * Historical context (kept for grep traceability):
 *   - 2026-04-22 B.1: original Java_adapter_OHEnvironment_* /
 *     Java_adapter_bridge_* / Java_adapter_client_* exports were patched
 *     with adapter_activity_/adapter_window_/adapter_core_ forwarder shims
 *     after the Java package rename to adapter.{core,activity,window}.
 *   - 2026-05-19 startReg refactor: every Java native is now registered via
 *     RegisterNatives + JNINativeMethod tables in sibling cpp files, mirroring
 *     liboh_android_runtime.so's startReg() dispatch model.  All Java_* dlsym
 *     long-name exports retired in this file.  The "OAT cache" rationale cited
 *     by the original forwarder shims was a 2026-04 misjudgment (ART JNI is
 *     lazy resolve, OAT does not cache dlsym).
 */
#include "adapter_bridge.h"
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
#include "oh_callback_handler.h"
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_DATASHARE)
#include "oh_datashare_client.h"
#endif

#include <android/log.h>
#include <jni.h>
#include <string>
#include <unistd.h>
#include <dlfcn.h>

#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_DATASHARE)
// initDataShareJniCache lives in framework/contentprovider/jni/oh_datashare_client.cpp
// inside `namespace oh_adapter {}`. Must declare extern in matching namespace
// so the C++ mangled name matches the definition:
//   defined:  _ZN10oh_adapter21initDataShareJniCacheEP7_JNIEnv
//   (global extern would look for _Z21initDataShareJniCacheP7_JNIEnv → mismatch)
namespace oh_adapter { extern bool initDataShareJniCache(JNIEnv* env); }
#endif

#define LOG_TAG "OH_JNI_Bridge"
// B.37 (2026-04-29 EOD+2): direct HiLogPrint bypass for child diagnostics.
// __android_log_print → liblog → hilog bridge is broken in fork child, so
// LOGI/LOGE silently drop in child.  Route to HiLogPrint directly.
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

#if !defined(OH_BRIDGE_STAGED)
// 2026-05-08 G2.14x: preload chipset Mali GPU driver into RTLD_GLOBAL scope so
// helloworld matches RS process loading: RS DT_NEEDED libmali.so.0 (eager link,
// global by default); App side OH wrapper EglWrapperLoader::Load uses RTLD_LOCAL
// for libEGL_impl.so (= libmali symlink), which keeps mali symbols private.
// This mismatch was identified as a candidate root cause for the EGLDisplay
// invalid issue seen in helloworld but not in RS. Pre-loading libmali.so.0 into
// the global scope before any hwui PLT resolution puts mali's eglXxx symbols
// into the global lookup chain, matching RS behavior.
// Direction 2: OFF in every staged build — Mali loading belongs to the EGL
// glue namespace (impl plan 6.7); this constructor retires with musl.
__attribute__((constructor))
static void preload_libmali_global() {
    void* h = dlopen("libmali.so.0", RTLD_NOW | RTLD_GLOBAL);
    if (h == nullptr) {
        LOGE("preload libmali.so.0 failed: %{public}s", dlerror());
    } else {
        LOGI("preload libmali.so.0 -> RTLD_GLOBAL OK (handle=%{public}p)", h);
    }
}
#endif

using namespace oh_adapter;

// ==================== AdapterBridge Implementation ====================

AdapterBridge& AdapterBridge::getInstance() {
    static AdapterBridge instance;
    return instance;
}

bool AdapterBridge::initialize(JNIEnv* env) {
    LOGI("AdapterBridge::initialize()");

    // Cache LifecycleAdapter JNI method IDs.  The class moved from
    // adapter.* to adapter.activity.*; FindClass on the legacy path returns
    // null (which propagated as a bare NoClassDefFoundError to the caller).
    jclass clazz = env->FindClass("adapter/activity/LifecycleAdapter");
    if (clazz == nullptr) {
        // Legacy path fallback in case some build still ships the old package
        if (env->ExceptionCheck()) env->ExceptionClear();
        clazz = env->FindClass("adapter/LifecycleAdapter");
    }
    if (clazz == nullptr) {
        LOGE("Failed to find adapter/activity/LifecycleAdapter class");
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    lifecycle_adapter_class_ = (jclass)env->NewGlobalRef(clazz);
    on_oh_lifecycle_callback_ = env->GetMethodID(clazz, "onOHLifecycleCallback", "(II)V");
    if (on_oh_lifecycle_callback_ == nullptr) {
        LOGE("Failed to find onOHLifecycleCallback method");
        return false;
    }

#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_DATASHARE)
    // Initialize DataShare JNI cache (MatrixCursor class/method IDs)
    if (!initDataShareJniCache(env)) {
        LOGE("Failed to initialize DataShare JNI cache");
        // Non-fatal: ContentProvider bridge won't work, but other bridges are fine
    }
#else
    LOGI("DataShare JNI cache staged out (OH_BRIDGE_MOD_DATASHARE off)");
#endif

    return true;
}

void AdapterBridge::shutdown() {
    LOGI("AdapterBridge::shutdown()");
    JNIEnv* env = getEnv();
    if (env && lifecycle_adapter_ref_) {
        env->DeleteGlobalRef(lifecycle_adapter_ref_);
        lifecycle_adapter_ref_ = nullptr;
    }
    if (env && lifecycle_adapter_class_) {
        env->DeleteGlobalRef(lifecycle_adapter_class_);
        lifecycle_adapter_class_ = nullptr;
    }
}

void AdapterBridge::setLifecycleAdapterRef(JNIEnv* env, jobject obj) {
    if (lifecycle_adapter_ref_) {
        env->DeleteGlobalRef(lifecycle_adapter_ref_);
    }
    lifecycle_adapter_ref_ = env->NewGlobalRef(obj);
}

JNIEnv* AdapterBridge::getEnv() {
    JNIEnv* env = nullptr;
    if (jvm_) {
        int status = jvm_->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6);
        if (status == JNI_EDETACHED) {
            jvm_->AttachCurrentThread(&env, nullptr);
        }
    }
    return env;
}

void AdapterBridge::callbackLifecycleChange(int abilityToken, int ohState) {
    JNIEnv* env = getEnv();
    if (!env || !lifecycle_adapter_ref_) {
        LOGE("Cannot callback: JNI env or LifecycleAdapter ref is null");
        return;
    }

    // Call LifecycleAdapter directly using the stored singleton reference
    env->CallVoidMethod(lifecycle_adapter_ref_, on_oh_lifecycle_callback_,
                        abilityToken, ohState);
}

#if !defined(OH_BRIDGE_STAGED)
// Forward decl outside extern "C" so the C++ mangled name matches the
// definition in skia_codec_register.cpp.
// Direction 2: OFF in every staged build — AOSP-native skia carries its own
// codec registration; the OH libskia_canvaskit bridge retires (plan 4.3).
namespace adapter { void RegisterAllSkiaCodecs(); }
#endif

// ==================== Hilog logging helpers for AppSpawnX side ====================

#define ZYG_LOG_INFO(fmt, ...)  HiLogPrint(LOG_CORE, LOG_INFO, 0xD000F00u, "AppSpawnX", fmt, ##__VA_ARGS__)
#define ZYG_LOG_ERR(fmt, ...)   HiLogPrint(LOG_CORE, LOG_ERROR, 0xD000F00u, "AppSpawnX", fmt, ##__VA_ARGS__)

#define B32_LOG_TYPE_CORE  3       // OH LOG_CORE
#define B32_LOG_INFO       4       // OH LOG_INFO
#define B32_LOG_DOMAIN     0xD000F00u  // matches APPSPAWNX_LOG_DOMAIN in spawn_msg.h

// ==================== Adapter class resolution ====================
//
// Merged-jar era (2026-08-14): all adapter classes live in the BCP
// oh-adapter-framework.jar again — the direction-2 PathClassLoader over
// oh-adapter-runtime.jar and its cross-thread cache
// (adapter_bridge_set_class_loader) are retired.  BCP classes are visible to
// FindClass from any attached thread, so this is a thin binary-name →
// JNI-name wrapper kept under its original symbol because sibling TUs
// (app_scheduler_adapter.cpp, ability_scheduler_adapter.cpp) call it.

extern "C" jclass adapter_bridge_load_class(JNIEnv* env, const char* binaryName) {
    if (!env || !binaryName) return nullptr;
    std::string jniName(binaryName);
    for (char& c : jniName) if (c == '.') c = '/';
    jclass cls = env->FindClass(jniName.c_str());
    if (env->ExceptionCheck()) env->ExceptionClear();
    return cls;
}

// Defined in package-manager/jni/apk_manifest_jni.cpp (compiled into this
// library by the ABILITY stage source set).  Registered explicitly below.
// Gated: these symbols only exist when the ABILITY module is staged in —
// referencing them unguarded would break the link of any roster without
// ABILITY (latent until 2026-08-07 because ABILITY was always on).
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeParseManifestJson(
        JNIEnv* env, jclass clazz, jstring jPackageName);
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeGetSysProp(
        JNIEnv* env, jclass clazz, jstring jKey, jstring jDefValue);
// Defined in activity/jni (same ABILITY stage source set).  These two were
// MISSING from the registration table until 2026-08-07: AppSchedulerBridge is
// a PathClassLoader class, so ART's auto-dlsym is classloader-scoped and never
// finds their long-name exports in this bootstrap-bound library — every call
// raised UnsatisfiedLinkError ("[B47-SLA] nativeAttachAbilityThread failed",
// device evidence).  Registration is the only mechanism that works here.
extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeAttachAbilityThread(
        JNIEnv* env, jclass clazz, jlong ohTokenAddr);
extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeNotifyApplicationForegrounded(
        JNIEnv* env, jclass clazz, jint recordId);
extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeFailedLaunchTransitionDone(
        JNIEnv* env, jclass clazz, jlong tokenAddr, jint wireState);
extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeAbilityCleaned(
        JNIEnv* env, jclass clazz, jlong tokenAddr);
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeParseApkManifestJson(
        JNIEnv* env, jclass clazz, jstring jPackageName);
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetOhSystemProperty(
        JNIEnv* env, jclass clazz, jstring jKey, jstring jDefValue);
#endif

// Defined in package-manager/jni/oh_bundle_mgr_client.cpp (BMS stage source
// set, 6.2): the six IBundleMgr query natives of PackageManagerAdapter.
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_BMS)
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetBundleInfo(
        JNIEnv* env, jclass clazz, jstring bundleName, jint flags);
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetApplicationInfo(
        JNIEnv* env, jclass clazz, jstring bundleName, jint flags);
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetAllBundleInfos(
        JNIEnv* env, jclass clazz, jint flags);
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeQueryAbilityInfos(
        JNIEnv* env, jclass clazz, jstring wantJson, jint flags);
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetGmsPackagesForUid(JNIEnv*, jclass, jint);
extern "C" JNIEXPORT jint JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeGetUidByBundleName(
        JNIEnv* env, jclass clazz, jstring bundleName);
extern "C" JNIEXPORT jint JNICALL
Java_adapter_packagemanager_PackageManagerAdapter_nativeCheckPermission(
        JNIEnv* env, jclass clazz, jstring bundleName, jstring permission);
extern "C" JNIEXPORT jboolean JNICALL pm_has_sa(JNIEnv* env, jclass clazz, jint said);
extern "C" JNIEXPORT jstring JNICALL
Java_adapter_packagemanager_PackageInstallerAdapter_nativeCommitStagedApks(
        JNIEnv* env, jclass clazz, jobjectArray apkPaths, jobjectArray streamNames, jint userId);
// Defined in package-manager/jni/package_cache_invalidator.cpp (BMS set): the
// package-change upcall PackageManagerAdapter.onPackageChanged must be bound
// here, where the PathClassLoader class object is at hand — a binder thread's
// FindClass cannot see runtime-jar classes (same reason as the registration).
namespace oh_adapter { void PackageCacheBindJava(JNIEnv* env, jclass pmClass); }
#endif

// Java probe log sink — see the RegisterNatives call below.  Adapter_Probe
// item (T-7, default off): the Java side already checked AdapterLog.probeOn(),
// the gate here is the second half for callers that reach nativeLog directly.
static void adapter_bridge_java_probe_log(JNIEnv* env, jclass, jstring jmsg) {
    if (!OhAdapterLogOn(OH_ADAPTER_DOMAIN_PROBE, LOG_DEBUG, "OH_JavaProbe")) {
        return;
    }
    const char* msg = (jmsg != nullptr) ? env->GetStringUTFChars(jmsg, nullptr)
                                        : nullptr;
    HiLogPrint(LOG_CORE, LOG_DEBUG, OH_ADAPTER_DOMAIN_PROBE, "OH_JavaProbe", "%{public}s",
               (msg != nullptr) ? msg : "(null)");
    if (msg != nullptr) {
        env->ReleaseStringUTFChars(jmsg, msg);
    }
}

// Explicit RegisterNatives for adapter bridge classes (was the D2-CL init,
// G4 2026-08-06).  Merged-jar era (2026-08-14): the PathClassLoader
// construction over oh-adapter-runtime.jar is retired — AppSchedulerBridge is
// back in BCP oh-adapter-framework.jar and FindClass resolves it from any
// attached thread.  The explicit registration payload below stays: ART's
// auto-dlsym never resolved these long-name exports in this library
// (2026-08-07 device evidence, "[B47-SLA] nativeAttachAbilityThread failed"),
// so registration remains the only working mechanism regardless of
// classloader.  Idempotent; called from nativeInitialize on the main thread.
extern "C" void adapter_bridge_register_adapter_natives(JNIEnv* env) {
    static bool s_registered = false;
    if (s_registered) {
        return;
    }

    jclass probe = adapter_bridge_load_class(env, "adapter.activity.AppSchedulerBridge");
    if (probe != nullptr) {
        s_registered = true;
        LOGI("[D2-CL] AppSchedulerBridge probe-load OK (BCP, merged jar)");
        // Register the java probe channel (G4): once the child enters
        // ActivityThread every managed-side log sink goes dark, so
        // AppSchedulerBridge routes its diagnostics through this native,
        // which is plain HiLogPrint — the one proven in-process channel
        // (tool/debug.md §10.1).
        // JNI auto-resolution is classloader-scoped: this library is bound to
        // the bootstrap loader while AppSchedulerBridge comes from the
        // PathClassLoader above, so its Java_adapter_activity_* long-name
        // exports are never found by dlsym and every call raises
        // UnsatisfiedLinkError.  Direction 1 hit and solved the same thing
        // (appspawnx_runtime.cpp:651-720).  Register explicitly.
        static const JNINativeMethod kBridgeMethods[] = {
            { const_cast<char*>("nativeLog"),
              const_cast<char*>("(Ljava/lang/String;)V"),
              reinterpret_cast<void*>(adapter_bridge_java_probe_log) },
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
            { const_cast<char*>("nativeParseManifestJson"),
              const_cast<char*>("(Ljava/lang/String;)Ljava/lang/String;"),
              reinterpret_cast<void*>(
                  Java_adapter_activity_AppSchedulerBridge_nativeParseManifestJson) },
            { const_cast<char*>("nativeGetSysProp"),
              const_cast<char*>("(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;"),
              reinterpret_cast<void*>(
                  Java_adapter_activity_AppSchedulerBridge_nativeGetSysProp) },
            { const_cast<char*>("nativeAttachAbilityThread"),
              const_cast<char*>("(J)V"),
              reinterpret_cast<void*>(
                  Java_adapter_activity_AppSchedulerBridge_nativeAttachAbilityThread) },
            { const_cast<char*>("nativeNotifyApplicationForegrounded"),
              const_cast<char*>("(I)V"),
              reinterpret_cast<void*>(
                  Java_adapter_activity_AppSchedulerBridge_nativeNotifyApplicationForegrounded) },
            { const_cast<char*>("nativeFailedLaunchTransitionDone"),
              const_cast<char*>("(JI)I"),
              reinterpret_cast<void*>(
                  Java_adapter_activity_AppSchedulerBridge_nativeFailedLaunchTransitionDone) },
            { const_cast<char*>("nativeAbilityCleaned"),
              const_cast<char*>("(J)V"),
              reinterpret_cast<void*>(
                  Java_adapter_activity_AppSchedulerBridge_nativeAbilityCleaned) },
#endif
        };
        if (env->RegisterNatives(probe, kBridgeMethods,
                                 sizeof(kBridgeMethods) / sizeof(kBridgeMethods[0]))
                != JNI_OK) {
            if (env->ExceptionCheck()) env->ExceptionClear();
            LOGE("[D2-CL] RegisterNatives(AppSchedulerBridge) failed");
        } else {
            LOGI("[D2-CL] AppSchedulerBridge natives registered "
                 "(%{public}d methods: log/manifest/sysprop + attach/foregrounded)",
                 static_cast<int>(sizeof(kBridgeMethods) / sizeof(kBridgeMethods[0])));
        }
        env->DeleteLocalRef(probe);

        // PackageManagerAdapter is the L5-injected IPackageManager for the whole
        // app process (BCP class); its natives need the same explicit
        // registration for the same auto-dlsym reason.  manifest/sysprop come from
        // apk_manifest_jni.cpp (ABILITY set); the six IBundleMgr query natives
        // come from oh_bundle_mgr_client.cpp (BMS set, 6.2) backed by
        // liboh_kit_bms.so.  Each group registers only when its module is
        // staged in — no stubs for a staged-out group (No-Stub rule): the
        // methods stay unregistered and fail loudly as UnsatisfiedLinkError.
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY) || defined(OH_BRIDGE_MOD_BMS)
        jclass pmCls = adapter_bridge_load_class(
                env, "adapter.packagemanager.PackageManagerAdapter");
        if (pmCls != nullptr) {
            static const JNINativeMethod kPmMethods[] = {
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
                { const_cast<char*>("nativeParseApkManifestJson"),
                  const_cast<char*>("(Ljava/lang/String;)Ljava/lang/String;"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeParseApkManifestJson) },
                { const_cast<char*>("nativeGetOhSystemProperty"),
                  const_cast<char*>("(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeGetOhSystemProperty) },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_BMS)
                { const_cast<char*>("nativeGetBundleInfo"),
                  const_cast<char*>("(Ljava/lang/String;I)Ljava/lang/String;"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeGetBundleInfo) },
                { const_cast<char*>("nativeGetApplicationInfo"),
                  const_cast<char*>("(Ljava/lang/String;I)Ljava/lang/String;"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeGetApplicationInfo) },
                { const_cast<char*>("nativeGetAllBundleInfos"),
                  const_cast<char*>("(I)Ljava/lang/String;"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeGetAllBundleInfos) },
                { const_cast<char*>("nativeQueryAbilityInfos"),
                  const_cast<char*>("(Ljava/lang/String;I)Ljava/lang/String;"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeQueryAbilityInfos) },
                { const_cast<char*>("nativeGetGmsPackagesForUid"),
                  const_cast<char*>("(I)Ljava/lang/String;"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeGetGmsPackagesForUid) },
                { const_cast<char*>("nativeGetUidByBundleName"),
                  const_cast<char*>("(Ljava/lang/String;)I"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeGetUidByBundleName) },
                { const_cast<char*>("nativeCheckPermission"),
                  const_cast<char*>("(Ljava/lang/String;Ljava/lang/String;)I"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageManagerAdapter_nativeCheckPermission) },
                { const_cast<char*>("nativeHasSa"), const_cast<char*>("(I)Z"),
                  reinterpret_cast<void*>(pm_has_sa) },
#endif
            };
            if (env->RegisterNatives(pmCls, kPmMethods,
                                     sizeof(kPmMethods) / sizeof(kPmMethods[0])) != JNI_OK) {
                if (env->ExceptionCheck()) env->ExceptionClear();
                LOGE("[D2-CL] RegisterNatives(PackageManagerAdapter) failed");
            } else {
                LOGI("[D2-CL] PackageManagerAdapter natives registered "
                     "(%{public}d methods: manifest/sysprop + BMS six when staged)",
                     static_cast<int>(sizeof(kPmMethods) / sizeof(kPmMethods[0])));
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_BMS)
                oh_adapter::PackageCacheBindJava(env, pmCls);
#endif
            }
            env->DeleteLocalRef(pmCls);
        } else {
            LOGE("[D2-CL] PackageManagerAdapter load failed — PM natives unregistered");
        }
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_BMS)
        jclass piCls = adapter_bridge_load_class(env, "adapter/packagemanager/PackageInstallerAdapter");
        if (piCls != nullptr) {
            static const JNINativeMethod kPiMethods[] = {
                { const_cast<char*>("nativeCommitStagedApks"),
                  const_cast<char*>("([Ljava/lang/String;[Ljava/lang/String;I)Ljava/lang/String;"),
                  reinterpret_cast<void*>(
                      Java_adapter_packagemanager_PackageInstallerAdapter_nativeCommitStagedApks) },
            };
            if (env->RegisterNatives(piCls, kPiMethods, 1) != JNI_OK) {
                if (env->ExceptionCheck()) env->ExceptionClear();
                LOGE("[D2-CL] RegisterNatives(PackageInstallerAdapter) failed");
            } else {
                LOGI("[D2-CL] PackageInstallerAdapter nativeCommitStagedApks registered");
            }
            env->DeleteLocalRef(piCls);
        }
#endif
#endif  // ABILITY || BMS
    } else {
        LOGE("[D2-CL] AppSchedulerBridge probe-load FAILED "
             "(class missing from BCP oh-adapter-framework.jar?)");
    }
}

// (2026-08-07: the AppSpawnXInit.nativeHiLog block — adapter_appspawnx_native_
// hilog + register_AppSpawnXInit — is REMOVED.  Its consumer, AppSpawnXInit
// (direction-1 preload orchestrator), is retired with appspawn-x and has no
// direction-2 loader; the register call only produced a misleading ERROR on
// every JNI_OnLoad.  Java-side diagnostics go through AppSchedulerBridge.
// nativeLog, registered on the D2-CL path above.)

// Forward decl for the BCP-class register functions defined in sibling cpp
// files. Each belongs to a staged module source set; the decl and its
// JNI_OnLoad call are gated together with that set.
extern int register_OHEnvironment(JNIEnv*);
extern int register_ServiceManagerProxyBridge(JNIEnv*);   // core/jni/service_manager_proxy_bridge.cpp (T174)
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
extern int register_ActivityManagerAdapter(JNIEnv*);
extern int register_ActivityTaskManagerAdapter(JNIEnv*);
extern int register_SameAppSubProcessManager(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_WM)
extern int register_WindowManagerAdapter(JNIEnv*);
extern int register_DisplayManagerAdapter(JNIEnv*);   // window/jni/display_manager_adapter_jni.cpp
extern int register_WindowSessionAdapter(JNIEnv*);
// AOSP JNI adaptation bridge (design core-service/aosp_jni_bridge_to_oh_design_v2.html
// 领域 A): overrides the SurfaceControl natives that the REAL
// libandroid_runtime points at SurfaceFlinger, which OH does not have.
namespace oh_adapter { int register_SurfaceControlBridge(JNIEnv*); }
// 2026-11-11 BLASTBufferQueue (blast_buffer_queue_adapter_design_v3): AOSP 17
// ViewRootImpl builds a BBQ for every window; the real one is SurfaceFlinger-
// bound.  OhBlastQueue holds the session producer instead.
namespace oh_adapter { int register_BlastBufferQueueBridge(JNIEnv*); }
// 2026-08-07: the frame clock.  AOSP's DisplayEventReceiver natives connect to
// SurfaceFlinger and block forever; this override drives Choreographer from
// the OH vsync (liboh_kit_vsync + rs patch 0021).
namespace oh_adapter { int register_DisplayEventReceiverBridge(JNIEnv*); }
// GC-time free dispatch: SurfaceControl captured libandroid_runtime's finalizer
// pointer at class-init, before this library existed, so re-registering the
// getter cannot help.  The guard corrects it where the pointer is used
// (nar_free_guard.cpp).
namespace oh_adapter { int register_NarFreeGuard(JNIEnv*); }
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_MMI)
extern int register_InputEventBridge(JNIEnv*);
extern int register_InputManagerBridge(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_IMF)
// window/jni/oh_ime_client.cpp — OH IMF client (input_method_adapter_design_v2 ch6)
extern int register_InputMethodManagerAdapter(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_CONNECTIVITY)
// 2026-07-23: connectivity bridge (IConnectivityManager -> OH NetConnClient).
extern int register_ConnectivityManagerAdapter(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_DATASHARE)
// 2026-08-07: ContentProviderBridge natives (oh_datashare_client.cpp) —
// converted from dlsym long-name resolution to the startReg model.
int register_ContentProviderBridge(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_STORAGE)
// 2026-08-07: StorageManagerAdapter natives (oh_storage_manager_client.cpp,
// pure POSIX + hilog — no kit library needed).
int register_StorageManagerAdapter(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_APPOPS)
// 2026-08-07: AppOpsManagerAdapter natives (oh_access_token_client.cpp) —
// AccessTokenKit gate + PrivacyKit accounting via liboh_kit_accesstoken.
int register_AppOpsManagerAdapter(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || (defined(OH_BRIDGE_MOD_ABILITY) && defined(OH_BRIDGE_MOD_APPOPS))
// 2026-09-23: PermissionRequestBridge natives (activity/jni/oh_permission_request.cpp)
// — Activity.requestPermissions -> OH user-grant dialog (implicit_intent_bridge 6.4).
int register_PermissionRequestBridge(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_JOBSCHED)
// 2026-08-07: JobSchedulerAdapter natives (oh_work_scheduler_client.cpp) —
// OH WorkScheduler (SA 1904) via liboh_kit_workschedclient.
int register_JobSchedulerAdapter(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_POWER)
// 2026-09-08: PowerManagerAdapter natives (oh_power_client.cpp) — OH
// PowerMgrClient / RunningLock (SA 3301) via liboh_kit_power.
int register_PowerManagerAdapter(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_THERMAL)
// 2026-09-08: ThermalManagerAdapter natives (oh_thermal_client.cpp) — OH
// ThermalMgrClient via liboh_kit_thermal.  Hard prerequisite of the power
// domain: AOSP builds PowerManager from the power AND thermalservice binders.
int register_ThermalManagerAdapter(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_AUDIO)
// 2026-09-18: AudioServiceAdapter natives (audio/jni/audio_service_jni.cpp) —
// OH AudioSystemManager (volume / ringer / scene / devices) via oh-kit
// audio_policy + audio_renderer, and the OH interrupt -> audio focus hook
// (audio_adapter_design_v2.html 5.4, A2).
int register_AudioServiceAdapter(JNIEnv*);
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_FORM)
// 2026-08-19: AppWidgetServiceAdapter.nativeGetAppWidgetIds (oh_form_mgr_client.cpp)
// — appwidget -> OH Form: FormMgr (SA 403) GetRunningFormInfosByBundleName via
// liboh_kit_form.  See appwidget_adapter_design_v2.html.
namespace oh_adapter { int register_FormMgrClient(JNIEnv*); }
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_CAMERA)
// 2026-09-23 camera C-1: CameraServiceAdapter natives (camera/jni/
// oh_camera_client.cpp) — OH camera_service (SA 3008) enumeration + per-camera
// ability via liboh_kit_camera.  See camera_adapter_design.html §6.
namespace oh_adapter { int RegisterCameraNatives(JNIEnv*); }
#endif

// ==================== JNI registration table ====================
//
// Shape taken from direction 1 verbatim (framework/retired/android-runtime/src/
// AndroidRuntime.cpp:186-192 `kRegJNI` + `startReg`), which in turn is AOSP's
// own `gRegJNI` pattern: ONE flat table, every entry carrying its own name,
// iterated once, module count logged at startup.
//
// Why a table instead of a sequence of #if-guarded calls.  With the calls
// scattered behind their guards there is no single place that enumerates what
// must be registered, and a missing register_* is then completely silent:
//   - no link error, because the extern decl is gated away together with the
//     call, so nothing is left undefined;
//   - no startup error, because nobody counts what should have run;
//   - the only symptom is an UnsatisfiedLinkError later, at a Java call site
//     far from the cause.
// Auditing that shape needs three separate places read together (the Java
// `native` decls, the source-set exclusions in compile_oh_bridge.sh, and these
// guards); missing any one of them yields a confident "no gaps" that is wrong.
//
// The table is the contract: audit this array, not the call sites.  Staged
// gating stays INSIDE the table so a gated-out module is still visible while
// reading it, exactly as direction 1 kept `ADAPTER_ENABLE_PROP_SHAREDMEM`
// inside `kRegJNI` rather than around the call.

struct RegJNIRec {
    const char* name;
    int (*proc)(JNIEnv*);
};

static const RegJNIRec kRegJNI[] = {
    { "register_OHEnvironment",              register_OHEnvironment },
    // T174: ServiceManagerProxy.getNativeServiceManager -> OHServiceManager.  Overrides
    // libandroid_runtime's binding (the last RegisterNatives wins, see below); ungated:
    // the reflected proxy must never reach libbinder's servicemanager.ready wait.
    { "register_ServiceManagerProxyBridge",  register_ServiceManagerProxyBridge },
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_ABILITY)
    { "register_ActivityManagerAdapter",     register_ActivityManagerAdapter },
    { "register_ActivityTaskManagerAdapter", register_ActivityTaskManagerAdapter },
    { "register_SameAppSubProcessManager",   register_SameAppSubProcessManager },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_WM)
    { "register_WindowManagerAdapter",       register_WindowManagerAdapter },
    { "register_DisplayManagerAdapter",      register_DisplayManagerAdapter },
    { "register_WindowSessionAdapter",       register_WindowSessionAdapter },
    // These two MUST run after libandroid_runtime registered its own natives —
    // the last RegisterNatives wins.  JNI_OnLoad of this library happens well
    // after AndroidRuntime::startReg, so the ordering holds; the bridge logs
    // "OVERRIDE CONFIRMED" on its first adapted call, which is the measurement
    // rather than the argument (design A.3).  Table order preserves it.
    { "register_NarFreeGuard",               oh_adapter::register_NarFreeGuard },
    { "register_SurfaceControlBridge",       oh_adapter::register_SurfaceControlBridge },
    { "register_BlastBufferQueueBridge",     oh_adapter::register_BlastBufferQueueBridge },
    { "register_DisplayEventReceiverBridge", oh_adapter::register_DisplayEventReceiverBridge },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_MMI)
    { "register_InputEventBridge",           register_InputEventBridge },
    { "register_InputManagerBridge",         register_InputManagerBridge },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_IMF)
    // After WM: the IMF bridge resolves window tokens through WindowSessionAdapter.
    { "register_InputMethodManagerAdapter",  register_InputMethodManagerAdapter },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_CONNECTIVITY)
    { "register_ConnectivityManagerAdapter", register_ConnectivityManagerAdapter },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_DATASHARE)
    { "register_ContentProviderBridge",      register_ContentProviderBridge },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_STORAGE)
    { "register_StorageManagerAdapter",      register_StorageManagerAdapter },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_APPOPS)
    { "register_AppOpsManagerAdapter",       register_AppOpsManagerAdapter },
#endif
#if !defined(OH_BRIDGE_STAGED) || (defined(OH_BRIDGE_MOD_ABILITY) && defined(OH_BRIDGE_MOD_APPOPS))
    { "register_PermissionRequestBridge",    register_PermissionRequestBridge },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_JOBSCHED)
    { "register_JobSchedulerAdapter",        register_JobSchedulerAdapter },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_POWER)
    { "register_PowerManagerAdapter",        register_PowerManagerAdapter },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_THERMAL)
    { "register_ThermalManagerAdapter",      register_ThermalManagerAdapter },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_AUDIO)
    { "register_AudioServiceAdapter",        register_AudioServiceAdapter },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_FORM)
    { "register_FormMgrClient",              oh_adapter::register_FormMgrClient },
#endif
#if !defined(OH_BRIDGE_STAGED) || defined(OH_BRIDGE_MOD_CAMERA)
    { "RegisterCameraNatives",               oh_adapter::RegisterCameraNatives },
#endif
};

static const int kRegJNICount = static_cast<int>(sizeof(kRegJNI) / sizeof(kRegJNI[0]));

// Returns the number of modules that failed.  The count on both log lines is
// the audit signal: it changes the moment a module is added to or dropped from
// the table, which is what makes an omission visible at boot instead of at
// some later Java call.
static int registerNatives(JNIEnv* env) {
    // %{public} is mandatory: hilog redacts every unmarked argument to
    // "<private>", which would blank out exactly the count and the module name
    // this table exists to surface -- the diagnostic would go blind while
    // looking like it works.
    ZYG_LOG_INFO("[JNIREG] registering %{public}d modules", kRegJNICount);
    int failed = 0;
    for (int i = 0; i < kRegJNICount; ++i) {
        if (kRegJNI[i].proc(env) != JNI_OK) {
            // Named, so a failure points at one module rather than the set.
            ZYG_LOG_ERR("[JNIREG] FAILED: %{public}s", kRegJNI[i].name);
            ++failed;
        }
    }
    ZYG_LOG_INFO("[JNIREG] %{public}d/%{public}d modules registered",
                 kRegJNICount - failed, kRegJNICount);
    return failed;
}

// ==================== JNI_OnLoad ====================

extern "C" JNIEXPORT jint JNI_OnLoad(JavaVM* vm, void* /*reserved*/) {
    ZYG_LOG_INFO("[B34.1] JNI_OnLoad: oh_adapter_bridge entered");
    AdapterBridge::getInstance().setJavaVM(vm);

#if !defined(OH_BRIDGE_STAGED)
    // Bridge to OH libskia_canvaskit's SkCodecs::Register — without this the
    // 4-arg SkCodec::MakeFromStream wrapper sees an empty decoder list and
    // returns kUnimplemented for every PNG/JPEG/WEBP load (HelloWorld
    // setContentView -> ImageDecoder failure root cause).
    adapter::RegisterAllSkiaCodecs();
#endif

    JNIEnv* env = nullptr;
    if (vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6) != JNI_OK) {
        return JNI_ERR;
    }

    // BCP classes: all of these live in oh-adapter-framework.jar which is
    // loaded into the boot classpath before this library; FindClass must
    // succeed.  Any rc != JNI_OK is a programmer error (signature mismatch
    // most likely) and logged as ERROR inside each register_* function; the
    // table walk names the offender on top of that.
    registerNatives(env);

    ZYG_LOG_INFO("[B34.1] JNI_OnLoad: registrations complete, returning to Java");
    return JNI_VERSION_1_6;
}
