/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/ISoundDose.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/ISoundDose.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/ISoundDose.h>
#include <android/media/BnSoundDose.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnSoundDose : public ::android::BnInterface<ISoundDose> {
public:
  static constexpr uint32_t TRANSACTION_setOutputRs2UpperBound = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_resetCsd = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_updateAttenuation = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_setCsdEnabled = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_initCachedAudioDeviceCategories = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_setAudioDeviceCategory = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_getOutputRs2UpperBound = ::android::IBinder::FIRST_CALL_TRANSACTION + 6;
  static constexpr uint32_t TRANSACTION_getCsd = ::android::IBinder::FIRST_CALL_TRANSACTION + 7;
  static constexpr uint32_t TRANSACTION_isSoundDoseHalSupported = ::android::IBinder::FIRST_CALL_TRANSACTION + 8;
  static constexpr uint32_t TRANSACTION_forceUseFrameworkMel = ::android::IBinder::FIRST_CALL_TRANSACTION + 9;
  static constexpr uint32_t TRANSACTION_forceComputeCsdOnAllDevices = ::android::IBinder::FIRST_CALL_TRANSACTION + 10;
  explicit BnSoundDose();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnSoundDose

class LIBBINDER_EXPORTED ISoundDoseDelegator : public BnSoundDose {
public:
  explicit ISoundDoseDelegator(const ::android::sp<ISoundDose> &impl) : _aidl_delegate(impl) {}

  ::android::sp<ISoundDose> getImpl() { return _aidl_delegate; }
  ::android::binder::Status setOutputRs2UpperBound(float rs2Value) override {
    return _aidl_delegate->setOutputRs2UpperBound(rs2Value);
  }
  ::android::binder::Status resetCsd(float currentCsd, const ::std::vector<::android::media::SoundDoseRecord>& records) override {
    return _aidl_delegate->resetCsd(currentCsd, records);
  }
  ::android::binder::Status updateAttenuation(float attenuationDB, int32_t device) override {
    return _aidl_delegate->updateAttenuation(attenuationDB, device);
  }
  ::android::binder::Status setCsdEnabled(bool enabled) override {
    return _aidl_delegate->setCsdEnabled(enabled);
  }
  ::android::binder::Status initCachedAudioDeviceCategories(const ::std::vector<::android::media::ISoundDose::AudioDeviceCategory>& audioDevices) override {
    return _aidl_delegate->initCachedAudioDeviceCategories(audioDevices);
  }
  ::android::binder::Status setAudioDeviceCategory(const ::android::media::ISoundDose::AudioDeviceCategory& audioDevice) override {
    return _aidl_delegate->setAudioDeviceCategory(audioDevice);
  }
  ::android::binder::Status getOutputRs2UpperBound(float* _aidl_return) override {
    return _aidl_delegate->getOutputRs2UpperBound(_aidl_return);
  }
  ::android::binder::Status getCsd(float* _aidl_return) override {
    return _aidl_delegate->getCsd(_aidl_return);
  }
  ::android::binder::Status isSoundDoseHalSupported(bool* _aidl_return) override {
    return _aidl_delegate->isSoundDoseHalSupported(_aidl_return);
  }
  ::android::binder::Status forceUseFrameworkMel(bool useFrameworkMel) override {
    return _aidl_delegate->forceUseFrameworkMel(useFrameworkMel);
  }
  ::android::binder::Status forceComputeCsdOnAllDevices(bool computeCsdOnAllDevices) override {
    return _aidl_delegate->forceComputeCsdOnAllDevices(computeCsdOnAllDevices);
  }
private:
  ::android::sp<ISoundDose> _aidl_delegate;
};  // class ISoundDoseDelegator
}  // namespace media
}  // namespace android
