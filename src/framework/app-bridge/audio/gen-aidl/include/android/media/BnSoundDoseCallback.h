/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/ISoundDoseCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/ISoundDoseCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/ISoundDoseCallback.h>
#include <android/media/BnSoundDoseCallback.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnSoundDoseCallback : public ::android::BnInterface<ISoundDoseCallback> {
public:
  static constexpr uint32_t TRANSACTION_onMomentaryExposure = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_onNewCsdValue = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  explicit BnSoundDoseCallback();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnSoundDoseCallback

class LIBBINDER_EXPORTED ISoundDoseCallbackDelegator : public BnSoundDoseCallback {
public:
  explicit ISoundDoseCallbackDelegator(const ::android::sp<ISoundDoseCallback> &impl) : _aidl_delegate(impl) {}

  ::android::sp<ISoundDoseCallback> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onMomentaryExposure(float currentMel, int32_t deviceId) override {
    return _aidl_delegate->onMomentaryExposure(currentMel, deviceId);
  }
  ::android::binder::Status onNewCsdValue(float currentCsd, const ::std::vector<::android::media::SoundDoseRecord>& records) override {
    return _aidl_delegate->onNewCsdValue(currentCsd, records);
  }
private:
  ::android::sp<ISoundDoseCallback> _aidl_delegate;
};  // class ISoundDoseCallbackDelegator
}  // namespace media
}  // namespace android
