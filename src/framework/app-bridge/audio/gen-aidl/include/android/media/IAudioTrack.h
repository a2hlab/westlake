/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioTrack.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioTrack.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/AudioTimestampInternal.h>
#include <android/media/SharedFileRegion.h>
#include <android/media/VolumeShaperConfiguration.h>
#include <android/media/VolumeShaperOperation.h>
#include <android/media/VolumeShaperState.h>
#include <android/media/audio/common/AudioDualMonoMode.h>
#include <android/media/audio/common/AudioPlaybackRate.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <optional>
#include <string>
#include <utils/StrongPointer.h>

namespace android::media {
class AudioTimestampInternal;
class SharedFileRegion;
class VolumeShaperConfiguration;
class VolumeShaperOperation;
class VolumeShaperState;
}  // namespace android::media
namespace android::media::audio::common {
class AudioPlaybackRate;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED IAudioTrackDelegator;

class LIBBINDER_EXPORTED IAudioTrack : public ::android::IInterface {
public:
  typedef IAudioTrackDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(AudioTrack)
  virtual ::android::binder::Status getCblk(::std::optional<::android::media::SharedFileRegion>* _aidl_return) = 0;
  virtual ::android::binder::Status start(int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status stop() = 0;
  virtual ::android::binder::Status flush() = 0;
  virtual ::android::binder::Status pause() = 0;
  virtual ::android::binder::Status attachAuxEffect(int32_t effectId, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status setParameters(const ::std::string& keyValuePairs, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status selectPresentation(int32_t presentationId, int32_t programId, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getTimestamp(::android::media::AudioTimestampInternal* timestamp, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status signal() = 0;
  virtual ::android::binder::Status applyVolumeShaper(const ::android::media::VolumeShaperConfiguration& configuration, const ::android::media::VolumeShaperOperation& operation, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getVolumeShaperState(int32_t id, ::std::optional<::android::media::VolumeShaperState>* _aidl_return) = 0;
  virtual ::android::binder::Status getDualMonoMode(::android::media::audio::common::AudioDualMonoMode* _aidl_return) = 0;
  virtual ::android::binder::Status setDualMonoMode(::android::media::audio::common::AudioDualMonoMode mode) = 0;
  virtual ::android::binder::Status getAudioDescriptionMixLevel(float* _aidl_return) = 0;
  virtual ::android::binder::Status setAudioDescriptionMixLevel(float leveldB) = 0;
  virtual ::android::binder::Status getPlaybackRateParameters(::android::media::audio::common::AudioPlaybackRate* _aidl_return) = 0;
  virtual ::android::binder::Status setPlaybackRateParameters(const ::android::media::audio::common::AudioPlaybackRate& playbackRate) = 0;
};  // class IAudioTrack

class LIBBINDER_EXPORTED IAudioTrackDefault : public IAudioTrack {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status getCblk(::std::optional<::android::media::SharedFileRegion>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status start(int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status stop() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status flush() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status pause() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status attachAuxEffect(int32_t /*effectId*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setParameters(const ::std::string& /*keyValuePairs*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status selectPresentation(int32_t /*presentationId*/, int32_t /*programId*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getTimestamp(::android::media::AudioTimestampInternal* /*timestamp*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status signal() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status applyVolumeShaper(const ::android::media::VolumeShaperConfiguration& /*configuration*/, const ::android::media::VolumeShaperOperation& /*operation*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getVolumeShaperState(int32_t /*id*/, ::std::optional<::android::media::VolumeShaperState>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getDualMonoMode(::android::media::audio::common::AudioDualMonoMode* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setDualMonoMode(::android::media::audio::common::AudioDualMonoMode /*mode*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getAudioDescriptionMixLevel(float* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setAudioDescriptionMixLevel(float /*leveldB*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getPlaybackRateParameters(::android::media::audio::common::AudioPlaybackRate* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setPlaybackRateParameters(const ::android::media::audio::common::AudioPlaybackRate& /*playbackRate*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IAudioTrackDefault
}  // namespace media
}  // namespace android
