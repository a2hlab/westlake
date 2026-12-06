/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/staging/android/media/INativeAudioVolumeGroupCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/INativeAudioVolumeGroupCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/INativeAudioVolumeGroupCallback.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpNativeAudioVolumeGroupCallback : public ::android::BpInterface<INativeAudioVolumeGroupCallback> {
public:
  explicit BpNativeAudioVolumeGroupCallback(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpNativeAudioVolumeGroupCallback() = default;
  ::android::binder::Status onAudioVolumeGroupChanged(const ::android::media::audio::common::AudioVolumeGroupChangeEvent& volumeChangeEvent) override;
};  // class BpNativeAudioVolumeGroupCallback
}  // namespace media
}  // namespace android
