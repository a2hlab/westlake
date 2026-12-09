/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/staging/android/media/INativeAudioVolumeGroupCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/INativeAudioVolumeGroupCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/audio/common/AudioVolumeGroupChangeEvent.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <utils/StrongPointer.h>

namespace android::media::audio::common {
class AudioVolumeGroupChangeEvent;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED INativeAudioVolumeGroupCallbackDelegator;

class LIBBINDER_EXPORTED INativeAudioVolumeGroupCallback : public ::android::IInterface {
public:
  typedef INativeAudioVolumeGroupCallbackDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(NativeAudioVolumeGroupCallback)
  virtual ::android::binder::Status onAudioVolumeGroupChanged(const ::android::media::audio::common::AudioVolumeGroupChangeEvent& volumeChangeEvent) = 0;
};  // class INativeAudioVolumeGroupCallback

class LIBBINDER_EXPORTED INativeAudioVolumeGroupCallbackDefault : public INativeAudioVolumeGroupCallback {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status onAudioVolumeGroupChanged(const ::android::media::audio::common::AudioVolumeGroupChangeEvent& /*volumeChangeEvent*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class INativeAudioVolumeGroupCallbackDefault
}  // namespace media
}  // namespace android
