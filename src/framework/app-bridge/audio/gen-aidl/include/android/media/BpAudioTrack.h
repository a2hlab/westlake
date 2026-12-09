/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioTrack.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioTrack.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IAudioTrack.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpAudioTrack : public ::android::BpInterface<IAudioTrack> {
public:
  explicit BpAudioTrack(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpAudioTrack() = default;
  ::android::binder::Status getCblk(::std::optional<::android::media::SharedFileRegion>* _aidl_return) override;
  ::android::binder::Status start(int32_t* _aidl_return) override;
  ::android::binder::Status stop() override;
  ::android::binder::Status flush() override;
  ::android::binder::Status pause() override;
  ::android::binder::Status attachAuxEffect(int32_t effectId, int32_t* _aidl_return) override;
  ::android::binder::Status setParameters(const ::std::string& keyValuePairs, int32_t* _aidl_return) override;
  ::android::binder::Status selectPresentation(int32_t presentationId, int32_t programId, int32_t* _aidl_return) override;
  ::android::binder::Status getTimestamp(::android::media::AudioTimestampInternal* timestamp, int32_t* _aidl_return) override;
  ::android::binder::Status signal() override;
  ::android::binder::Status applyVolumeShaper(const ::android::media::VolumeShaperConfiguration& configuration, const ::android::media::VolumeShaperOperation& operation, int32_t* _aidl_return) override;
  ::android::binder::Status getVolumeShaperState(int32_t id, ::std::optional<::android::media::VolumeShaperState>* _aidl_return) override;
  ::android::binder::Status getDualMonoMode(::android::media::audio::common::AudioDualMonoMode* _aidl_return) override;
  ::android::binder::Status setDualMonoMode(::android::media::audio::common::AudioDualMonoMode mode) override;
  ::android::binder::Status getAudioDescriptionMixLevel(float* _aidl_return) override;
  ::android::binder::Status setAudioDescriptionMixLevel(float leveldB) override;
  ::android::binder::Status getPlaybackRateParameters(::android::media::audio::common::AudioPlaybackRate* _aidl_return) override;
  ::android::binder::Status setPlaybackRateParameters(const ::android::media::audio::common::AudioPlaybackRate& playbackRate) override;
};  // class BpAudioTrack
}  // namespace media
}  // namespace android
