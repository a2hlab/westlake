/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioTrack.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioTrack.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IAudioTrack.h>
#include <android/media/BnAudioTrack.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnAudioTrack : public ::android::BnInterface<IAudioTrack> {
public:
  static constexpr uint32_t TRANSACTION_getCblk = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_start = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_stop = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_flush = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_pause = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_attachAuxEffect = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_setParameters = ::android::IBinder::FIRST_CALL_TRANSACTION + 6;
  static constexpr uint32_t TRANSACTION_selectPresentation = ::android::IBinder::FIRST_CALL_TRANSACTION + 7;
  static constexpr uint32_t TRANSACTION_getTimestamp = ::android::IBinder::FIRST_CALL_TRANSACTION + 8;
  static constexpr uint32_t TRANSACTION_signal = ::android::IBinder::FIRST_CALL_TRANSACTION + 9;
  static constexpr uint32_t TRANSACTION_applyVolumeShaper = ::android::IBinder::FIRST_CALL_TRANSACTION + 10;
  static constexpr uint32_t TRANSACTION_getVolumeShaperState = ::android::IBinder::FIRST_CALL_TRANSACTION + 11;
  static constexpr uint32_t TRANSACTION_getDualMonoMode = ::android::IBinder::FIRST_CALL_TRANSACTION + 12;
  static constexpr uint32_t TRANSACTION_setDualMonoMode = ::android::IBinder::FIRST_CALL_TRANSACTION + 13;
  static constexpr uint32_t TRANSACTION_getAudioDescriptionMixLevel = ::android::IBinder::FIRST_CALL_TRANSACTION + 14;
  static constexpr uint32_t TRANSACTION_setAudioDescriptionMixLevel = ::android::IBinder::FIRST_CALL_TRANSACTION + 15;
  static constexpr uint32_t TRANSACTION_getPlaybackRateParameters = ::android::IBinder::FIRST_CALL_TRANSACTION + 16;
  static constexpr uint32_t TRANSACTION_setPlaybackRateParameters = ::android::IBinder::FIRST_CALL_TRANSACTION + 17;
  explicit BnAudioTrack();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnAudioTrack

class LIBBINDER_EXPORTED IAudioTrackDelegator : public BnAudioTrack {
public:
  explicit IAudioTrackDelegator(const ::android::sp<IAudioTrack> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IAudioTrack> getImpl() { return _aidl_delegate; }
  ::android::binder::Status getCblk(::std::optional<::android::media::SharedFileRegion>* _aidl_return) override {
    return _aidl_delegate->getCblk(_aidl_return);
  }
  ::android::binder::Status start(int32_t* _aidl_return) override {
    return _aidl_delegate->start(_aidl_return);
  }
  ::android::binder::Status stop() override {
    return _aidl_delegate->stop();
  }
  ::android::binder::Status flush() override {
    return _aidl_delegate->flush();
  }
  ::android::binder::Status pause() override {
    return _aidl_delegate->pause();
  }
  ::android::binder::Status attachAuxEffect(int32_t effectId, int32_t* _aidl_return) override {
    return _aidl_delegate->attachAuxEffect(effectId, _aidl_return);
  }
  ::android::binder::Status setParameters(const ::std::string& keyValuePairs, int32_t* _aidl_return) override {
    return _aidl_delegate->setParameters(keyValuePairs, _aidl_return);
  }
  ::android::binder::Status selectPresentation(int32_t presentationId, int32_t programId, int32_t* _aidl_return) override {
    return _aidl_delegate->selectPresentation(presentationId, programId, _aidl_return);
  }
  ::android::binder::Status getTimestamp(::android::media::AudioTimestampInternal* timestamp, int32_t* _aidl_return) override {
    return _aidl_delegate->getTimestamp(timestamp, _aidl_return);
  }
  ::android::binder::Status signal() override {
    return _aidl_delegate->signal();
  }
  ::android::binder::Status applyVolumeShaper(const ::android::media::VolumeShaperConfiguration& configuration, const ::android::media::VolumeShaperOperation& operation, int32_t* _aidl_return) override {
    return _aidl_delegate->applyVolumeShaper(configuration, operation, _aidl_return);
  }
  ::android::binder::Status getVolumeShaperState(int32_t id, ::std::optional<::android::media::VolumeShaperState>* _aidl_return) override {
    return _aidl_delegate->getVolumeShaperState(id, _aidl_return);
  }
  ::android::binder::Status getDualMonoMode(::android::media::audio::common::AudioDualMonoMode* _aidl_return) override {
    return _aidl_delegate->getDualMonoMode(_aidl_return);
  }
  ::android::binder::Status setDualMonoMode(::android::media::audio::common::AudioDualMonoMode mode) override {
    return _aidl_delegate->setDualMonoMode(mode);
  }
  ::android::binder::Status getAudioDescriptionMixLevel(float* _aidl_return) override {
    return _aidl_delegate->getAudioDescriptionMixLevel(_aidl_return);
  }
  ::android::binder::Status setAudioDescriptionMixLevel(float leveldB) override {
    return _aidl_delegate->setAudioDescriptionMixLevel(leveldB);
  }
  ::android::binder::Status getPlaybackRateParameters(::android::media::audio::common::AudioPlaybackRate* _aidl_return) override {
    return _aidl_delegate->getPlaybackRateParameters(_aidl_return);
  }
  ::android::binder::Status setPlaybackRateParameters(const ::android::media::audio::common::AudioPlaybackRate& playbackRate) override {
    return _aidl_delegate->setPlaybackRateParameters(playbackRate);
  }
private:
  ::android::sp<IAudioTrack> _aidl_delegate;
};  // class IAudioTrackDelegator
}  // namespace media
}  // namespace android
