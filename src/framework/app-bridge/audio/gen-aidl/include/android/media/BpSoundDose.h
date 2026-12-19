/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/ISoundDose.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/ISoundDose.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/ISoundDose.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpSoundDose : public ::android::BpInterface<ISoundDose> {
public:
  explicit BpSoundDose(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpSoundDose() = default;
  ::android::binder::Status setOutputRs2UpperBound(float rs2Value) override;
  ::android::binder::Status resetCsd(float currentCsd, const ::std::vector<::android::media::SoundDoseRecord>& records) override;
  ::android::binder::Status updateAttenuation(float attenuationDB, int32_t device) override;
  ::android::binder::Status setCsdEnabled(bool enabled) override;
  ::android::binder::Status initCachedAudioDeviceCategories(const ::std::vector<::android::media::ISoundDose::AudioDeviceCategory>& audioDevices) override;
  ::android::binder::Status setAudioDeviceCategory(const ::android::media::ISoundDose::AudioDeviceCategory& audioDevice) override;
  ::android::binder::Status getOutputRs2UpperBound(float* _aidl_return) override;
  ::android::binder::Status getCsd(float* _aidl_return) override;
  ::android::binder::Status isSoundDoseHalSupported(bool* _aidl_return) override;
  ::android::binder::Status forceUseFrameworkMel(bool useFrameworkMel) override;
  ::android::binder::Status forceComputeCsdOnAllDevices(bool computeCsdOnAllDevices) override;
};  // class BpSoundDose
}  // namespace media
}  // namespace android
