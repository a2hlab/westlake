/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IMmapStream.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IMmapStream.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IMmapStream.h>
#include <android/media/BnMmapStream.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnMmapStream : public ::android::BnInterface<IMmapStream> {
public:
  static constexpr uint32_t TRANSACTION_createMmapBuffer = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_getMmapPosition = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_getObservablePosition = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_createTrack = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_startTrack = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_stopTrack = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_releaseTrack = ::android::IBinder::FIRST_CALL_TRANSACTION + 6;
  static constexpr uint32_t TRANSACTION_standby = ::android::IBinder::FIRST_CALL_TRANSACTION + 7;
  static constexpr uint32_t TRANSACTION_reportData = ::android::IBinder::FIRST_CALL_TRANSACTION + 8;
  static constexpr uint32_t TRANSACTION_drain = ::android::IBinder::FIRST_CALL_TRANSACTION + 9;
  static constexpr uint32_t TRANSACTION_activate = ::android::IBinder::FIRST_CALL_TRANSACTION + 10;
  static constexpr uint32_t TRANSACTION_setPlaybackParameters = ::android::IBinder::FIRST_CALL_TRANSACTION + 11;
  static constexpr uint32_t TRANSACTION_getPlaybackParameters = ::android::IBinder::FIRST_CALL_TRANSACTION + 12;
  explicit BnMmapStream();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnMmapStream

class LIBBINDER_EXPORTED IMmapStreamDelegator : public BnMmapStream {
public:
  explicit IMmapStreamDelegator(const ::android::sp<IMmapStream> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IMmapStream> getImpl() { return _aidl_delegate; }
  ::android::binder::Status createMmapBuffer(int32_t minSizeFrames, ::android::media::MmapBufferInfo* _aidl_return) override {
    return _aidl_delegate->createMmapBuffer(minSizeFrames, _aidl_return);
  }
  ::android::binder::Status getMmapPosition(::android::media::IMmapStream::MmapStreamPosition* _aidl_return) override {
    return _aidl_delegate->getMmapPosition(_aidl_return);
  }
  ::android::binder::Status getObservablePosition(::android::media::IMmapStream::MmapObservablePosition* _aidl_return) override {
    return _aidl_delegate->getObservablePosition(_aidl_return);
  }
  ::android::binder::Status createTrack(const ::android::media::AudioClient& client, const ::android::media::audio::common::AudioAttributes& attr, ::android::media::IMmapStream::MmapCreateTrackResponse* _aidl_return) override {
    return _aidl_delegate->createTrack(client, attr, _aidl_return);
  }
  ::android::binder::Status startTrack(int32_t portId) override {
    return _aidl_delegate->startTrack(portId);
  }
  ::android::binder::Status stopTrack(int32_t portHandle) override {
    return _aidl_delegate->stopTrack(portHandle);
  }
  ::android::binder::Status releaseTrack(int32_t portId) override {
    return _aidl_delegate->releaseTrack(portId);
  }
  ::android::binder::Status standby() override {
    return _aidl_delegate->standby();
  }
  ::android::binder::Status reportData(const ::std::vector<uint8_t>& buffer) override {
    return _aidl_delegate->reportData(buffer);
  }
  ::android::binder::Status drain(int64_t wakeUpNanos, bool allowSoftWakeUp, ::android::media::TimerQueueHandle* handle) override {
    return _aidl_delegate->drain(wakeUpNanos, allowSoftWakeUp, handle);
  }
  ::android::binder::Status activate(const ::android::media::TimerQueueHandle& handle) override {
    return _aidl_delegate->activate(handle);
  }
  ::android::binder::Status setPlaybackParameters(const ::android::media::audio::common::AudioPlaybackRate& rate) override {
    return _aidl_delegate->setPlaybackParameters(rate);
  }
  ::android::binder::Status getPlaybackParameters(::android::media::audio::common::AudioPlaybackRate* rate) override {
    return _aidl_delegate->getPlaybackParameters(rate);
  }
private:
  ::android::sp<IMmapStream> _aidl_delegate;
};  // class IMmapStreamDelegator
}  // namespace media
}  // namespace android
