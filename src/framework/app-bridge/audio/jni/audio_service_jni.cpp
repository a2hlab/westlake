/*
 * audio_service_jni.cpp — natives behind adapter.audio.AudioServiceAdapter
 * (the in-process IAudioService, design 5.4) and the OH interrupt -> Java
 * audio-focus hook used by OhAudioTrack.
 *
 * Every native is a thin call into oh_audio_port.h (OH AudioSystemManager /
 * AudioStreamManager, oh-kit audio_policy + audio_renderer).  Enum mapping
 * Android <-> OH lives on the Java side (AudioServiceAdapter), except the
 * device list which is flattened here.
 *
 * Names follow feedback_short_function_names: Java `nativeXxx`, C++ `as_xxx`,
 * bound with RegisterNatives.
 */
#include <jni.h>

// Log macros come from oh_adapter_log.h alone: a direct hilog/log.h include here
// would expand OH log_c.h before its Bionic <syslog.h> guard (LOG_DEBUG /
// LOG_INFO clash), and this file uses no HiLog C++ API (2026-11-05).
#undef LOG_TAG
#define LOG_TAG "OH_AudioSvcJni"
#include "oh_adapter_log.h"

#include "oh_audio_port.h"

namespace adapter {
namespace audio {
extern void (*g_ohAudioInterruptSink)(int32_t forceType, int32_t hint, int32_t portId);
}
}

namespace {

using adapter::audio::oh_audio_sys::OhDeviceInfo;
namespace sys = adapter::audio::oh_audio_sys;

JavaVM* g_vm = nullptr;
jclass g_cls = nullptr;
jmethodID g_onInterrupt = nullptr;   // static void onOhInterrupt(int forceType, int hint, int portId)

class ScopedEnv {
public:
    ScopedEnv() {
        if (g_vm == nullptr) return;
        if (g_vm->GetEnv(reinterpret_cast<void**>(&env_), JNI_VERSION_1_6) == JNI_OK) return;
        JavaVMAttachArgs args = { JNI_VERSION_1_6, const_cast<char*>("oh_audio_cb"), nullptr };
        if (g_vm->AttachCurrentThread(&env_, &args) == JNI_OK) attached_ = true;
        else env_ = nullptr;
    }
    ~ScopedEnv() { if (attached_ && g_vm != nullptr) g_vm->DetachCurrentThread(); }
    JNIEnv* get() const { return env_; }
private:
    JNIEnv* env_ = nullptr;
    bool attached_ = false;
};

void InterruptSink(int32_t forceType, int32_t hint, int32_t portId) {
    ScopedEnv se;
    JNIEnv* env = se.get();
    if (env == nullptr || g_cls == nullptr || g_onInterrupt == nullptr) {
        LOGW("InterruptSink: no JNI env, dropping force=%{public}d hint=%{public}d port=%{public}d", forceType, hint, portId);
        return;
    }
    env->CallStaticVoidMethod(g_cls, g_onInterrupt, static_cast<jint>(forceType), static_cast<jint>(hint), static_cast<jint>(portId));
    if (env->ExceptionCheck()) {
        env->ExceptionDescribe();
        env->ExceptionClear();
    }
}

jint as_vol_get(JNIEnv*, jclass, jint ohStream)               { return sys::GetVolume(ohStream); }
jint as_vol_set(JNIEnv*, jclass, jint ohStream, jint level)   { return sys::SetVolume(ohStream, level); }
jint as_vol_max(JNIEnv*, jclass, jint ohStream)               { return sys::GetMaxVolume(ohStream); }
jint as_vol_min(JNIEnv*, jclass, jint ohStream)               { return sys::GetMinVolume(ohStream); }
jboolean as_mute(JNIEnv*, jclass, jint ohStream)              { return sys::IsStreamMute(ohStream) ? JNI_TRUE : JNI_FALSE; }
jint as_set_mute(JNIEnv*, jclass, jint ohStream, jboolean m)  { return sys::SetStreamMute(ohStream, m == JNI_TRUE); }
jint as_ringer_get(JNIEnv*, jclass)                           { return sys::GetRingerMode(); }
jint as_ringer_set(JNIEnv*, jclass, jint mode)                { return sys::SetRingerMode(mode); }
jint as_scene_get(JNIEnv*, jclass)                            { return sys::GetAudioScene(); }
jint as_scene_set(JNIEnv*, jclass, jint scene)                { return sys::SetAudioScene(scene); }
jboolean as_dev_active(JNIEnv*, jclass, jint ohDev)           { return sys::IsDeviceActive(ohDev) ? JNI_TRUE : JNI_FALSE; }
jint as_dev_set_active(JNIEnv*, jclass, jint ohDev, jboolean on) { return sys::SetDeviceActive(ohDev, on == JNI_TRUE); }
jint as_out_dev(JNIEnv*, jclass)                              { return sys::GetActiveOutputDevice(); }
jboolean as_mic_mute(JNIEnv*, jclass)                         { return sys::IsMicrophoneMute() ? JNI_TRUE : JNI_FALSE; }
jint as_mic_set_mute(JNIEnv*, jclass, jboolean mute)          { return sys::SetMicrophoneMute(mute == JNI_TRUE); }
jboolean as_stream_active(JNIEnv*, jclass, jint ohStream)     { return sys::IsStreamActive(ohStream) ? JNI_TRUE : JNI_FALSE; }

// Flattened device list: int[] {type, role, id, sampleRate0, channelCount0, ...}
// is awkward, so return one String per device: "type|role|id|name|address|rates|channels"
jobjectArray as_devices(JNIEnv* env, jclass, jint flag) {
    std::vector<OhDeviceInfo> devs = sys::GetDevices(flag);
    jclass strCls = env->FindClass("java/lang/String");
    jobjectArray arr = env->NewObjectArray(static_cast<jsize>(devs.size()), strCls, nullptr);
    for (size_t i = 0; i < devs.size(); i++) {
        const OhDeviceInfo& d = devs[i];
        std::string rates, chans;
        for (size_t k = 0; k < d.sampleRates.size(); k++) rates += (k ? "," : "") + std::to_string(d.sampleRates[k]);
        for (size_t k = 0; k < d.channelCounts.size(); k++) chans += (k ? "," : "") + std::to_string(d.channelCounts[k]);
        std::string line = std::to_string(d.deviceType) + "|" + std::to_string(d.deviceRole) + "|" +
                           std::to_string(d.deviceId) + "|" + d.name + "|" + d.address + "|" + rates + "|" + chans;
        jstring js = env->NewStringUTF(line.c_str());
        env->SetObjectArrayElement(arr, static_cast<jsize>(i), js);
        env->DeleteLocalRef(js);
    }
    env->DeleteLocalRef(strCls);
    return arr;
}

}  // namespace

int register_AudioServiceAdapter(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/audio/AudioServiceAdapter");
    if (cls == nullptr) {
        env->ExceptionClear();
        LOGW("register_AudioServiceAdapter: FindClass failed");
        return -1;
    }
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeVolGet"),        const_cast<char*>("(I)I"),   reinterpret_cast<void*>(as_vol_get) },
        { const_cast<char*>("nativeVolSet"),        const_cast<char*>("(II)I"),  reinterpret_cast<void*>(as_vol_set) },
        { const_cast<char*>("nativeVolMax"),        const_cast<char*>("(I)I"),   reinterpret_cast<void*>(as_vol_max) },
        { const_cast<char*>("nativeVolMin"),        const_cast<char*>("(I)I"),   reinterpret_cast<void*>(as_vol_min) },
        { const_cast<char*>("nativeMute"),          const_cast<char*>("(I)Z"),   reinterpret_cast<void*>(as_mute) },
        { const_cast<char*>("nativeSetMute"),       const_cast<char*>("(IZ)I"),  reinterpret_cast<void*>(as_set_mute) },
        { const_cast<char*>("nativeRingerGet"),     const_cast<char*>("()I"),    reinterpret_cast<void*>(as_ringer_get) },
        { const_cast<char*>("nativeRingerSet"),     const_cast<char*>("(I)I"),   reinterpret_cast<void*>(as_ringer_set) },
        { const_cast<char*>("nativeSceneGet"),      const_cast<char*>("()I"),    reinterpret_cast<void*>(as_scene_get) },
        { const_cast<char*>("nativeSceneSet"),      const_cast<char*>("(I)I"),   reinterpret_cast<void*>(as_scene_set) },
        { const_cast<char*>("nativeDevActive"),     const_cast<char*>("(I)Z"),   reinterpret_cast<void*>(as_dev_active) },
        { const_cast<char*>("nativeDevSetActive"),  const_cast<char*>("(IZ)I"),  reinterpret_cast<void*>(as_dev_set_active) },
        { const_cast<char*>("nativeOutDev"),        const_cast<char*>("()I"),    reinterpret_cast<void*>(as_out_dev) },
        { const_cast<char*>("nativeMicMute"),       const_cast<char*>("()Z"),    reinterpret_cast<void*>(as_mic_mute) },
        { const_cast<char*>("nativeMicSetMute"),    const_cast<char*>("(Z)I"),   reinterpret_cast<void*>(as_mic_set_mute) },
        { const_cast<char*>("nativeStreamActive"),  const_cast<char*>("(I)Z"),   reinterpret_cast<void*>(as_stream_active) },
        { const_cast<char*>("nativeDevices"),       const_cast<char*>("(I)[Ljava/lang/String;"), reinterpret_cast<void*>(as_devices) },
    };
    jint rc = env->RegisterNatives(cls, kMethods, static_cast<jint>(sizeof(kMethods) / sizeof(kMethods[0])));
    if (rc != JNI_OK) {
        env->ExceptionClear();
        env->DeleteLocalRef(cls);
        LOGW("register_AudioServiceAdapter: RegisterNatives failed rc=%{public}d", rc);
        return -1;
    }
    env->GetJavaVM(&g_vm);
    g_cls = static_cast<jclass>(env->NewGlobalRef(cls));
    g_onInterrupt = env->GetStaticMethodID(g_cls, "onOhInterrupt", "(III)V");
    if (g_onInterrupt == nullptr) {
        env->ExceptionClear();
        LOGW("register_AudioServiceAdapter: onOhInterrupt not found — OH interrupts will not reach audio focus listeners");
    } else {
        adapter::audio::g_ohAudioInterruptSink = InterruptSink;
    }
    env->DeleteLocalRef(cls);
    LOGI("register_AudioServiceAdapter: OK %{public}zu methods", sizeof(kMethods) / sizeof(kMethods[0]));
    return 0;
}
