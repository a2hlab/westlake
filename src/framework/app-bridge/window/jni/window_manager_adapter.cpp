/*
 * window_manager_adapter.cpp
 *
 * JNI registration for adapter.window.WindowManagerAdapter via RegisterNatives.
 * Replaces the legacy Java_adapter_bridge_WindowManagerAdapter_* export
 * (and the adapter_window_ forwarder) previously in
 * framework/core/jni/adapter_bridge.cpp.
 *
 * Class:  adapter/window/WindowManagerAdapter  (BCP - oh-adapter-framework.jar)
 * Registered from adapter_bridge.cpp's JNI_OnLoad via
 *   register_WindowManagerAdapter(env).
 */

#include "oh_scene_session_client.h"   // P1.3: SceneBoard main-window client

#include <android/log.h>
#include <jni.h>

#define TAG "OH_WMJNI"
#define LOG_TAG TAG
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

using namespace oh_adapter;

namespace {

jlong nativeGetOHWindowManagerService_impl(JNIEnv*, jclass) {
    return (jlong)&OhSceneSessionClient::getInstance();
}

jboolean nativeHasNavigationBar_impl(JNIEnv*, jclass, jint displayId) {
    // Window-scoped measurement (TYPE_SYSTEM avoid area); false = absent or
    // cannot tell yet (no connected session) - see OhSceneSessionClient.
    return OhSceneSessionClient::getInstance().hasNavigationBar((int32_t)displayId)
               ? JNI_TRUE
               : JNI_FALSE;
}

const JNINativeMethod kMethods[] = {
    {"nativeGetOHWindowManagerService", "()J",
        (void*)nativeGetOHWindowManagerService_impl},
    {"nativeHasNavigationBar", "(I)Z",
        (void*)nativeHasNavigationBar_impl},
};

}  // namespace

int register_WindowManagerAdapter(JNIEnv* env) {
    jclass clazz = env->FindClass("adapter/window/WindowManagerAdapter");
    if (!clazz) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("register_WindowManagerAdapter: FindClass returned null");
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
        LOGE("register_WindowManagerAdapter: RegisterNatives failed rc=%{public}d", (int)rc);
    } else {
        LOGI("register_WindowManagerAdapter: OK %{public}d methods",
             (int)(sizeof(kMethods) / sizeof(kMethods[0])));
    }
    return rc;
}
