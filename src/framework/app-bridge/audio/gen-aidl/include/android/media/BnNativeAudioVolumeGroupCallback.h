/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/staging/android/media/INativeAudioVolumeGroupCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/INativeAudioVolumeGroupCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/INativeAudioVolumeGroupCallback.h>
#include <android/media/BnNativeAudioVolumeGroupCallback.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnNativeAudioVolumeGroupCallback : public ::android::BnInterface<INativeAudioVolumeGroupCallback> {
public:
  static constexpr uint32_t TRANSACTION_onAudioVolumeGroupChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  explicit BnNativeAudioVolumeGroupCallback();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnNativeAudioVolumeGroupCallback

class LIBBINDER_EXPORTED INativeAudioVolumeGroupCallbackDelegator : public BnNativeAudioVolumeGroupCallback {
public:
  explicit INativeAudioVolumeGroupCallbackDelegator(const ::android::sp<INativeAudioVolumeGroupCallback> &impl) : _aidl_delegate(impl) {}

  ::android::sp<INativeAudioVolumeGroupCallback> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onAudioVolumeGroupChanged(const ::android::media::audio::common::AudioVolumeGroupChangeEvent& volumeChangeEvent) override {
    return _aidl_delegate->onAudioVolumeGroupChanged(volumeChangeEvent);
  }
private:
  ::android::sp<INativeAudioVolumeGroupCallback> _aidl_delegate;
};  // class INativeAudioVolumeGroupCallbackDelegator
}  // namespace media
}  // namespace android
