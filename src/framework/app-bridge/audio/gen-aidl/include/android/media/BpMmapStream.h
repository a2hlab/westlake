/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IMmapStream.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IMmapStream.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IMmapStream.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpMmapStream : public ::android::BpInterface<IMmapStream> {
public:
  explicit BpMmapStream(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpMmapStream() = default;
  ::android::binder::Status createMmapBuffer(int32_t minSizeFrames, ::android::media::MmapBufferInfo* _aidl_return) override;
  ::android::binder::Status getMmapPosition(::android::media::IMmapStream::MmapStreamPosition* _aidl_return) override;
  ::android::binder::Status getObservablePosition(::android::media::IMmapStream::MmapObservablePosition* _aidl_return) override;
  ::android::binder::Status createTrack(const ::android::media::AudioClient& client, const ::android::media::audio::common::AudioAttributes& attr, ::android::media::IMmapStream::MmapCreateTrackResponse* _aidl_return) override;
  ::android::binder::Status startTrack(int32_t portId) override;
  ::android::binder::Status stopTrack(int32_t portHandle) override;
  ::android::binder::Status releaseTrack(int32_t portId) override;
  ::android::binder::Status standby() override;
  ::android::binder::Status reportData(const ::std::vector<uint8_t>& buffer) override;
  ::android::binder::Status drain(int64_t wakeUpNanos, bool allowSoftWakeUp, ::android::media::TimerQueueHandle* handle) override;
  ::android::binder::Status activate(const ::android::media::TimerQueueHandle& handle) override;
  ::android::binder::Status setPlaybackParameters(const ::android::media::audio::common::AudioPlaybackRate& rate) override;
  ::android::binder::Status getPlaybackParameters(::android::media::audio::common::AudioPlaybackRate* rate) override;
};  // class BpMmapStream
}  // namespace media
}  // namespace android
