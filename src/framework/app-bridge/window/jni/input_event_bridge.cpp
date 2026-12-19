/*
 * input_event_bridge.cpp
 *
 * JNI registration for adapter.window.InputEventBridge via RegisterNatives.
 * Replaces the legacy Java_adapter_window_InputEventBridge_* exports
 * previously in framework/core/jni/adapter_bridge.cpp.
 *
 * Class:  adapter/window/InputEventBridge  (BCP - oh-adapter-framework.jar)
 * Registered from adapter_bridge.cpp's JNI_OnLoad via
 *   register_InputEventBridge(env).
 *
 * 3 natives: RegisterInputChannel / UnregisterInputChannel / SetInputRoute
 * (stage T1: input of a session goes to one of its task windows).
 *
 * Hands the server-side AOSP InputChannel to OHInputBridge so MMI-sourced
 * PointerEvents / KeyEvents can be published into ViewRootImpl's event
 * pipeline.
 *
 * Direction 2 (design Input_Adapter_design_v2 6.6.3): android.view.InputChannel
 * is the REAL AOSP class, backed by a real android::InputChannel inside the
 * real libandroid_runtime.so.  The server end is obtained through AOSP's own
 * accessor (AOSP 17; the shared_ptr getter of AOSP 14 no longer exists):
 *
 *     std::unique_ptr<InputChannel>
 *     android::android_view_InputChannel_extractInputChannel(env, jChannelObj)
 *     (declared frameworks/base/core/jni/android_view_InputChannel.h)
 *
 * It moves the native channel out of the Java object: the adapter then owns
 * the server side natively, as AOSP's InputDispatcher does.  The Java
 * InputEventBridge keeps the emptied object only to dispose() it.
 *
 * It is resolved by dlsym rather than linked, so this library does not take a
 * DT_NEEDED on libandroid_runtime.so (which the bridge's closure gate rightly
 * refuses).  That is the only thing it has in common with the direction-1 code
 * it replaces: the old path dlsym'd `oh_input_channel_get_fd`, an ADAPTER-private
 * helper that lived in the now-retired liboh_android_runtime.so and does not
 * exist on the device at all, so registration silently never happened.
 *
 * No fd is handled here any more -- the InputChannel goes straight to
 * OHInputBridge, whose AOSP InputPublisher takes ownership of it.
 */

#include "oh_input_bridge.h"

#include <android/log.h>
#include <jni.h>
#include <dlfcn.h>
#include <unistd.h>
#include <cerrno>
#include <cstring>
#include <memory>

#include <input/InputTransport.h>

#define TAG "OH_InputJNI"
#define LOG_TAG TAG
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

using namespace oh_adapter;

namespace {

// AOSP's own accessor, resolved once.  Signature must match
// frameworks/base/core/jni/android_view_InputChannel.h exactly -- it is a C++
// symbol, so the mangled name encodes the parameters (the return type is not
// mangled for a plain function: it must be kept identical by hand).
using GetInputChannelFn = std::unique_ptr<android::InputChannel> (*)(JNIEnv*, jobject);

GetInputChannelFn resolveGetInputChannel() {
    static GetInputChannelFn fn = nullptr;
    static bool tried = false;
    if (tried) return fn;
    tried = true;

    // RTLD_NOLOAD: libandroid_runtime.so is already in this process (it is what
    // registered android.view.InputChannel's natives in the first place).  If
    // it is somehow absent, fall through to a normal dlopen so the failure is
    // reported as "symbol missing" rather than "library missing".
    void* h = dlopen("libandroid_runtime.so", RTLD_NOW | RTLD_NOLOAD);
    if (h == nullptr) h = dlopen("libandroid_runtime.so", RTLD_NOW);
    if (h == nullptr) {
        LOGE("resolveGetInputChannel: libandroid_runtime.so not loadable (%{public}s)",
             dlerror() ? dlerror() : "?");
        return nullptr;
    }
    fn = reinterpret_cast<GetInputChannelFn>(dlsym(h,
            "_ZN7android45android_view_InputChannel_extractInputChannelEP7_JNIEnvP8_jobject"));
    if (fn == nullptr) {
        LOGE("resolveGetInputChannel: android_view_InputChannel_extractInputChannel "
             "not exported by libandroid_runtime.so (%{public}s)", dlerror() ? dlerror() : "?");
    }
    return fn;
}

void nativeRegisterInputChannel_impl(JNIEnv* env, jclass,
                                     jint sessionId, jobject inputChannel) {
    if (inputChannel == nullptr) {
        LOGE("nativeRegisterInputChannel: null inputChannel");
        return;
    }

    GetInputChannelFn getChannel = resolveGetInputChannel();
    if (getChannel == nullptr) {
        // Loud and terminal for input: without the channel there is nothing to
        // publish into, and a silent return is exactly how the direction-1 path
        // stayed broken unnoticed.
        LOGE("nativeRegisterInputChannel: session=%{public}d cannot obtain AOSP accessor, "
             "no input will be delivered", sessionId);
        return;
    }

    std::unique_ptr<android::InputChannel> channel = getChannel(env, inputChannel);
    if (!channel) {
        LOGE("nativeRegisterInputChannel: session=%{public}d InputChannel is null "
             "(disposed, already extracted, or not an AOSP-backed channel)", sessionId);
        return;
    }

    LOGI("nativeRegisterInputChannel: session=%{public}d channel='%{public}s' fd=%{public}d",
         sessionId, channel->getName().c_str(), channel->getFd());
    OHInputBridge::getInstance().registerInputChannel(sessionId, std::move(channel));
}

void nativeUnregisterInputChannel_impl(JNIEnv*, jclass, jint sessionId) {
    LOGI("nativeUnregisterInputChannel: session=%{public}d", sessionId);
    OHInputBridge::getInstance().unregisterInputChannel(sessionId);
}

// Stage T1 (Android task in-process): input that OH delivers to sessionId goes
// to the channel registered for targetWindowId (a task-window alias of the
// same session); -1 or sessionId clears the route.
void nativeSetInputRoute_impl(JNIEnv*, jclass, jint sessionId, jint targetWindowId) {
    OHInputBridge::getInstance().setInputRoute(sessionId, targetWindowId);
}

const JNINativeMethod kMethods[] = {
    {"nativeRegisterInputChannel",
        "(ILandroid/view/InputChannel;)V",
        (void*)nativeRegisterInputChannel_impl},
    {"nativeUnregisterInputChannel",
        "(I)V",
        (void*)nativeUnregisterInputChannel_impl},
    {"nativeSetInputRoute",
        "(II)V",
        (void*)nativeSetInputRoute_impl},
};

}  // namespace

int register_InputEventBridge(JNIEnv* env) {
    jclass clazz = env->FindClass("adapter/window/InputEventBridge");
    if (!clazz) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE("register_InputEventBridge: FindClass returned null");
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
        LOGE("register_InputEventBridge: RegisterNatives failed rc=%{public}d", (int)rc);
    } else {
        LOGI("register_InputEventBridge: OK %{public}d methods",
             (int)(sizeof(kMethods) / sizeof(kMethods[0])));
    }
    return rc;
}
