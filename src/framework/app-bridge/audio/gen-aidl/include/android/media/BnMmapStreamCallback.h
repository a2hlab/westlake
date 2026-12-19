/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IMmapStreamCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IMmapStreamCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IMmapStreamCallback.h>
#include <android/media/BnMmapStreamCallback.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnMmapStreamCallback : public ::android::BnInterface<IMmapStreamCallback> {
public:
  static constexpr uint32_t TRANSACTION_onTearDown = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_onVolumeChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_onRoutingChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_onSoundDoseChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_onWakeUp = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  explicit BnMmapStreamCallback();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnMmapStreamCallback

class LIBBINDER_EXPORTED IMmapStreamCallbackDelegator : public BnMmapStreamCallback {
public:
  explicit IMmapStreamCallbackDelegator(const ::android::sp<IMmapStreamCallback> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IMmapStreamCallback> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onTearDown(int32_t portId) override {
    return _aidl_delegate->onTearDown(portId);
  }
  ::android::binder::Status onVolumeChanged(float volume) override {
    return _aidl_delegate->onVolumeChanged(volume);
  }
  ::android::binder::Status onRoutingChanged(const ::std::vector<int32_t>& deviceIds) override {
    return _aidl_delegate->onRoutingChanged(deviceIds);
  }
  ::android::binder::Status onSoundDoseChanged(bool active) override {
    return _aidl_delegate->onSoundDoseChanged(active);
  }
  ::android::binder::Status onWakeUp(const ::android::media::TimerQueueHandle& handle) override {
    return _aidl_delegate->onWakeUp(handle);
  }
private:
  ::android::sp<IMmapStreamCallback> _aidl_delegate;
};  // class IMmapStreamCallbackDelegator
}  // namespace media
}  // namespace android
