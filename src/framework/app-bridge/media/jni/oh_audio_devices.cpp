/*
 * oh_audio_devices.cpp
 *
 * Wave-4 runtime fixes bridged inside liboh_media_bridge.so:
 *   1. RC-07: android.media.AudioSystem.listAudioPorts() & listAudioPatches()
 *      backed by real OH SA 3009 AudioSystemManager::GetDevices() via
 *      adapter::audio::oh_audio_sys::GetDevices() in liboh_adapter_bridge.so.
 *   2. RC-23: android.media.MediaDrm.isCryptoSchemeSupportedNative() &
 *      getSupportedCryptoSchemesNative() returning truthful false / empty
 *      instead of throwing IllegalArgumentException when no IDrmFactory HAL
 *      is registered.
 *   3. RC-28: Refresh DisplayEventReceiver.sNativeAllocationRegistry after
 *      liboh_adapter_bridge.so registers DER_nativeGetDisplayEventReceiverFinalizer,
 *      preventing ReferenceQueueDaemon from passing OhDisplayEventReceiver* to
 *      AOSP libandroid_runtime DisplayEventDispatcher::dispose().
 */

#include "oh_media_bridge_common.h"

#include <dlfcn.h>
#include <stdint.h>

#include <string>
#include <vector>

static const char* kTag = "OH_MediaBridgeW4";

namespace adapter {
namespace audio {
namespace oh_audio_sys {

// Exact ABI match with src/framework/app-bridge/audio/jni/oh_audio_port.h.
struct OhDeviceInfo {
    int32_t deviceType;
    int32_t deviceRole;   // INPUT_DEVICE = 1, OUTPUT_DEVICE = 2
    int32_t deviceId;
    std::string name;
    std::string address;
    std::vector<int32_t> sampleRates;
    std::vector<int32_t> channelCounts;
};

}  // namespace oh_audio_sys
}  // namespace audio
}  // namespace adapter

namespace oh_media {

namespace {

using OhDeviceInfo = adapter::audio::oh_audio_sys::OhDeviceInfo;
using GetDevicesFn = std::vector<OhDeviceInfo>(*)(int32_t);

GetDevicesFn resolveOhGetDevices() {
    static GetDevicesFn fn = []() -> GetDevicesFn {
        void* h = dlopen("liboh_adapter_bridge.so", RTLD_NOW | RTLD_NOLOAD);
        if (!h) h = dlopen("liboh_adapter_bridge.so", RTLD_NOW);
        if (!h) {
            MBLOGW(kTag, "dlopen(liboh_adapter_bridge.so) failed: %s", dlerror());
            return nullptr;
        }
        auto sym = reinterpret_cast<GetDevicesFn>(
            dlsym(h, "_ZN7adapter5audio12oh_audio_sys10GetDevicesEi"));
        if (!sym) {
            MBLOGW(kTag, "dlsym(oh_audio_sys::GetDevices) not found");
        }
        return sym;
    }();
    return fn;
}

// Map OH AudioStandard::DeviceType + DeviceRole -> Android internal audio_devices_t.
// Reference: system/media/audio/include/system/audio-hal-enums.h & audio_device_info.h.
int32_t mapOhDeviceToAndroidInternal(int32_t ohType, int32_t ohRole) {
    const bool isInput = (ohRole == 1);  // OH INPUT_DEVICE = 1, OUTPUT_DEVICE = 2
    constexpr int32_t kInBit = static_cast<int32_t>(0x80000000U);

    if (!isInput) {
        switch (ohType) {
            case 1:  return 0x1;        // DEVICE_TYPE_EARPIECE -> AUDIO_DEVICE_OUT_EARPIECE
            case 2:  return 0x2;        // DEVICE_TYPE_SPEAKER -> AUDIO_DEVICE_OUT_SPEAKER
            case 3:  return 0x4;        // DEVICE_TYPE_WIRED_HEADSET -> OUT_WIRED_HEADSET
            case 4:  return 0x8;        // DEVICE_TYPE_WIRED_HEADPHONES -> OUT_WIRED_HEADPHONE
            case 7:  return 0x10;       // DEVICE_TYPE_BLUETOOTH_SCO -> OUT_BLUETOOTH_SCO
            case 8:  return 0x80;       // DEVICE_TYPE_BLUETOOTH_A2DP -> OUT_BLUETOOTH_A2DP
            case 22:                    // DEVICE_TYPE_USB_HEADSET
            case 23:                    // DEVICE_TYPE_USB_ARM_HEADSET
                     return 0x4000000;  // AUDIO_DEVICE_OUT_USB_HEADSET
            case 25: return 0x400;      // DEVICE_TYPE_HDMI -> AUDIO_DEVICE_OUT_HDMI
            case 26: return 0x20000;    // DEVICE_TYPE_LINE_DIGITAL -> OUT_LINE
            case 30: return 0x20000000; // DEVICE_TYPE_BLE_HEADSET -> OUT_BLE_HEADSET
            default: return 0x2;        // Safe output fallback: SPEAKER
        }
    } else {
        switch (ohType) {
            case 3:  return kInBit | 0x10;       // WIRED_HEADSET -> IN_WIRED_HEADSET
            case 7:  return kInBit | 0x8;        // BLUETOOTH_SCO -> IN_BLUETOOTH_SCO_HEADSET
            case 15: return kInBit | 0x4;        // DEVICE_TYPE_MIC -> IN_BUILTIN_MIC
            case 22:
            case 23: return kInBit | 0x2000000;  // USB_HEADSET -> IN_USB_HEADSET
            case 30: return kInBit | 0x10000000; // BLE_HEADSET -> IN_BLE_HEADSET
            default: return kInBit | 0x4;        // Safe input fallback: BUILTIN_MIC
        }
    }
}

struct AudioJni {
    jclass handleCls = nullptr;
    jmethodID handleInit = nullptr;
    jclass devPortCls = nullptr;
    jmethodID devPortInit = nullptr;
    jclass gainCls = nullptr;
    jclass arrayListCls = nullptr;
    jmethodID arrayListAdd = nullptr;
    jmethodID arrayListClear = nullptr;
};

AudioJni gAudio;

jintArray makeIntArray(JNIEnv* env, const std::vector<int32_t>& vals) {
    jintArray arr = env->NewIntArray(static_cast<jsize>(vals.size()));
    if (arr && !vals.empty()) {
        env->SetIntArrayRegion(arr, 0, static_cast<jsize>(vals.size()), vals.data());
    }
    return arr;
}

// android.media.AudioSystem.listAudioPorts(ArrayList<AudioPort> ports, int[] generation)
jint JniListAudioPorts(JNIEnv* env, jclass, jobject portsList, jintArray generationArr) {
    if (!portsList) return -2;  // BAD_VALUE

    env->CallVoidMethod(portsList, gAudio.arrayListClear);

    std::vector<OhDeviceInfo> ohDevs;
    GetDevicesFn getDevs = resolveOhGetDevices();
    if (getDevs) {
        // OH DeviceFlag::ALL_DEVICES_FLAG = 3 (OUTPUT_DEVICES_FLAG | INPUT_DEVICES_FLAG).
        ohDevs = getDevs(3);
    }

    int32_t nextHandleId = 1;
    for (const auto& d : ohDevs) {
        if (d.deviceType <= 0) continue;
        int32_t androidType = mapOhDeviceToAndroidInternal(d.deviceType, d.deviceRole);
        bool isInput = (d.deviceRole == 1);
        int32_t handleId = (d.deviceId > 0) ? d.deviceId : nextHandleId;
        nextHandleId++;

        std::vector<int32_t> rates = d.sampleRates;
        if (rates.empty()) rates = {48000, 44100};

        std::vector<int32_t> chMasks;
        if (!isInput) {
            // AudioFormat.CHANNEL_OUT_STEREO (0xC), CHANNEL_OUT_MONO (0x4)
            chMasks = {12, 4};
        } else {
            // AudioFormat.CHANNEL_IN_MONO (0x10), CHANNEL_IN_STEREO (0xC)
            chMasks = {16, 12};
        }
        std::vector<int32_t> emptyInts;
        // AudioFormat.ENCODING_PCM_16BIT = 2
        std::vector<int32_t> fmts = {2};

        jobject jHandle = env->NewObject(gAudio.handleCls, gAudio.handleInit, handleId);
        std::string devName = d.name.empty() ? (isInput ? "Microphone" : "Speaker") : d.name;
        jstring jName = env->NewStringUTF(devName.c_str());
        jstring jAddr = env->NewStringUTF(d.address.c_str());
        jintArray jRates = makeIntArray(env, rates);
        jintArray jChMasks = makeIntArray(env, chMasks);
        jintArray jChIdx = makeIntArray(env, emptyInts);
        jintArray jFmts = makeIntArray(env, fmts);
        jobjectArray jGains = env->NewObjectArray(0, gAudio.gainCls, nullptr);
        jintArray jEncModes = makeIntArray(env, emptyInts);
        jintArray jEncMeta = makeIntArray(env, emptyInts);

        jobject port = env->NewObject(
            gAudio.devPortCls, gAudio.devPortInit,
            jHandle, jName, jRates, jChMasks, jChIdx, jFmts, jGains,
            androidType, jAddr, jEncModes, jEncMeta);

        if (port && !env->ExceptionCheck()) {
            env->CallBooleanMethod(portsList, gAudio.arrayListAdd, port);
        }
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }

        if (port) env->DeleteLocalRef(port);
        if (jEncMeta) env->DeleteLocalRef(jEncMeta);
        if (jEncModes) env->DeleteLocalRef(jEncModes);
        if (jGains) env->DeleteLocalRef(jGains);
        if (jFmts) env->DeleteLocalRef(jFmts);
        if (jChIdx) env->DeleteLocalRef(jChIdx);
        if (jChMasks) env->DeleteLocalRef(jChMasks);
        if (jRates) env->DeleteLocalRef(jRates);
        if (jAddr) env->DeleteLocalRef(jAddr);
        if (jName) env->DeleteLocalRef(jName);
        if (jHandle) env->DeleteLocalRef(jHandle);
    }

    if (generationArr && env->GetArrayLength(generationArr) > 0) {
        jint gen = 1;
        env->SetIntArrayRegion(generationArr, 0, 1, &gen);
    }
    MBLOGI(kTag, "AudioSystem.listAudioPorts -> %zu OH audio device ports", ohDevs.size());
    return 0;  // AudioSystem.SUCCESS
}

jint JniListAudioPatches(JNIEnv* env, jclass, jobject patchesList, jintArray generationArr) {
    if (patchesList) {
        env->CallVoidMethod(patchesList, gAudio.arrayListClear);
    }
    if (generationArr && env->GetArrayLength(generationArr) > 0) {
        jint gen = 1;
        env->SetIntArrayRegion(generationArr, 0, 1, &gen);
    }
    return 0;
}

// --- RC-23: MediaDrm truthful scheme query without throwing IllegalArgumentException ---

jboolean JniMediaDrmIsCryptoSchemeSupported(JNIEnv*, jclass, jbyteArray, jstring, jint) {
    return JNI_FALSE;
}

jbyteArray JniMediaDrmGetSupportedCryptoSchemes(JNIEnv* env, jclass) {
    return env->NewByteArray(0);
}

const JNINativeMethod kAudioSystemMethods[] = {
    {"listAudioPorts", "(Ljava/util/ArrayList;[I)I",
     reinterpret_cast<void*>(JniListAudioPorts)},
    {"listAudioPatches", "(Ljava/util/ArrayList;[I)I",
     reinterpret_cast<void*>(JniListAudioPatches)},
};

const JNINativeMethod kMediaDrmMethods[] = {
    {"isCryptoSchemeSupportedNative", "([BLjava/lang/String;I)Z",
     reinterpret_cast<void*>(JniMediaDrmIsCryptoSchemeSupported)},
    {"getSupportedCryptoSchemesNative", "()[B",
     reinterpret_cast<void*>(JniMediaDrmGetSupportedCryptoSchemes)},
};

}  // namespace

bool registerAudioDevices(JNIEnv* env) {
    auto cacheGlobal = [&](const char* name) -> jclass {
        jclass local = env->FindClass(name);
        if (!local) {
            if (env->ExceptionCheck()) env->ExceptionClear();
            MBLOGE(kTag, "FindClass(%s) failed", name);
            return nullptr;
        }
        if (env->ExceptionCheck()) env->ExceptionClear();
        jclass g = static_cast<jclass>(env->NewGlobalRef(local));
        env->DeleteLocalRef(local);
        return g;
    };

    gAudio.handleCls = cacheGlobal("android/media/AudioHandle");
    gAudio.devPortCls = cacheGlobal("android/media/AudioDevicePort");
    gAudio.gainCls = cacheGlobal("android/media/AudioGain");
    gAudio.arrayListCls = cacheGlobal("java/util/ArrayList");

    jclass asCls = env->FindClass("android/media/AudioSystem");
    if (!asCls || !gAudio.handleCls || !gAudio.devPortCls || !gAudio.gainCls || !gAudio.arrayListCls) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        if (asCls) env->DeleteLocalRef(asCls);
        return false;
    }

    gAudio.handleInit = env->GetMethodID(gAudio.handleCls, "<init>", "(I)V");
    gAudio.devPortInit = env->GetMethodID(
        gAudio.devPortCls, "<init>",
        "(Landroid/media/AudioHandle;Ljava/lang/String;[I[I[I[I[Landroid/media/AudioGain;ILjava/lang/String;[I[I)V");
    gAudio.arrayListAdd = env->GetMethodID(gAudio.arrayListCls, "add", "(Ljava/lang/Object;)Z");
    gAudio.arrayListClear = env->GetMethodID(gAudio.arrayListCls, "clear", "()V");
    if (env->ExceptionCheck()) env->ExceptionClear();

    jint rc = env->RegisterNatives(
        asCls, kAudioSystemMethods,
        static_cast<jint>(sizeof(kAudioSystemMethods) / sizeof(kAudioSystemMethods[0])));
    env->DeleteLocalRef(asCls);
    if (rc != JNI_OK) {
        MBLOGE(kTag, "RegisterNatives(AudioSystem) failed: %d", rc);
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    return true;
}

bool registerMediaDrm(JNIEnv* env) {
    jclass cls = env->FindClass("android/media/MediaDrm");
    if (!cls) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    if (env->ExceptionCheck()) env->ExceptionClear();
    jint rc = env->RegisterNatives(
        cls, kMediaDrmMethods,
        static_cast<jint>(sizeof(kMediaDrmMethods) / sizeof(kMediaDrmMethods[0])));
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        MBLOGE(kTag, "RegisterNatives(MediaDrm) failed: %d", rc);
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    return true;
}

bool fixDisplayEventReceiverFinalizer(JNIEnv* env) {
    jclass derCls = env->FindClass("android/view/DisplayEventReceiver");
    jclass regCls = env->FindClass("libcore/util/NativeAllocationRegistry");
    jclass unsafeCls = env->FindClass("sun/misc/Unsafe");
    if (!derCls || !regCls || !unsafeCls) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        if (derCls) env->DeleteLocalRef(derCls);
        if (regCls) env->DeleteLocalRef(regCls);
        if (unsafeCls) env->DeleteLocalRef(unsafeCls);
        return false;
    }
    if (env->ExceptionCheck()) env->ExceptionClear();

    jfieldID fidReg = env->GetStaticFieldID(
        derCls, "sNativeAllocationRegistry",
        "Llibcore/util/NativeAllocationRegistry;");
    jmethodID midGetFin = env->GetStaticMethodID(
        derCls, "nativeGetDisplayEventReceiverFinalizer", "()J");
    jfieldID fidFreeFn = env->GetFieldID(regCls, "freeFunction", "J");
    jfieldID fidUnsafe = env->GetStaticFieldID(unsafeCls, "THE_ONE", "Lsun/misc/Unsafe;");
    jmethodID midOffset = env->GetMethodID(
        unsafeCls, "objectFieldOffset", "(Ljava/lang/reflect/Field;)J");
    jmethodID midGetLong = env->GetMethodID(
        unsafeCls, "getLong", "(Ljava/lang/Object;J)J");
    jmethodID midPutLong = env->GetMethodID(
        unsafeCls, "putLong", "(Ljava/lang/Object;JJ)V");

    bool ok = false;
    if (fidReg && midGetFin && fidFreeFn && fidUnsafe && midOffset && midGetLong && midPutLong) {
        jobject regObj = env->GetStaticObjectField(derCls, fidReg);
        jlong fnPtr = env->CallStaticLongMethod(derCls, midGetFin);
        jobject unsafeObj = env->GetStaticObjectField(unsafeCls, fidUnsafe);
        jobject fieldObj = env->ToReflectedField(regCls, fidFreeFn, JNI_FALSE);
        if (regObj && fnPtr != 0 && unsafeObj && fieldObj && !env->ExceptionCheck()) {
            jlong off = env->CallLongMethod(unsafeObj, midOffset, fieldObj);
            if (off > 0 && !env->ExceptionCheck()) {
                jlong oldFn = env->CallLongMethod(unsafeObj, midGetLong, regObj, off);
                env->CallVoidMethod(unsafeObj, midPutLong, regObj, off, fnPtr);
                jlong verifyFn = env->CallLongMethod(unsafeObj, midGetLong, regObj, off);
                ok = (!env->ExceptionCheck() && verifyFn == fnPtr);
                Dl_info dliOld{}, dliNew{};
                const char* oldOwner = (oldFn && dladdr(reinterpret_cast<void*>(static_cast<uintptr_t>(oldFn)), &dliOld) && dliOld.dli_fname)
                    ? dliOld.dli_fname : "unknown";
                const char* newOwner = (dladdr(reinterpret_cast<void*>(static_cast<uintptr_t>(fnPtr)), &dliNew) && dliNew.dli_fname)
                    ? dliNew.dli_fname : "unknown";
                MBLOGI(kTag,
                       "RC-28: updated DisplayEventReceiver.sNativeAllocationRegistry.freeFunction "
                       "0x%llx (%s) -> 0x%llx (%s) ok=%d",
                       static_cast<unsigned long long>(oldFn), oldOwner,
                       static_cast<unsigned long long>(fnPtr), newOwner, ok);
            }
        }
        if (fieldObj) env->DeleteLocalRef(fieldObj);
        if (unsafeObj) env->DeleteLocalRef(unsafeObj);
        if (regObj) env->DeleteLocalRef(regObj);
    }
    if (env->ExceptionCheck()) {
        env->ExceptionDescribe();
        env->ExceptionClear();
    }
    env->DeleteLocalRef(unsafeCls);
    env->DeleteLocalRef(regCls);
    env->DeleteLocalRef(derCls);
    return ok;
}

}  // namespace oh_media
