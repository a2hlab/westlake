/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging/android/media/IAudioManagerNative.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/android/media/IAudioManagerNative.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IAudioManagerNative.h>
#include <android/media/BnAudioManagerNative.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnAudioManagerNative : public ::android::BnInterface<IAudioManagerNative> {
public:
  static constexpr uint32_t TRANSACTION_playbackHardeningEvent = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_permissionUpdateBarrier = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_portMuteEvent = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  explicit BnAudioManagerNative();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnAudioManagerNative

class LIBBINDER_EXPORTED IAudioManagerNativeDelegator : public BnAudioManagerNative {
public:
  explicit IAudioManagerNativeDelegator(const ::android::sp<IAudioManagerNative> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IAudioManagerNative> getImpl() { return _aidl_delegate; }
  ::android::binder::Status playbackHardeningEvent(int32_t uid, ::android::media::IAudioManagerNative::HardeningType type, bool bypassed, ::android::media::IAudioManagerNative::HardeningExemptionReason reason, int32_t usage) override {
    return _aidl_delegate->playbackHardeningEvent(uid, type, bypassed, reason, usage);
  }
  ::android::binder::Status permissionUpdateBarrier(bool forRecord) override {
    return _aidl_delegate->permissionUpdateBarrier(forRecord);
  }
  ::android::binder::Status portMuteEvent(int32_t portId, int32_t event) override {
    return _aidl_delegate->portMuteEvent(portId, event);
  }
private:
  ::android::sp<IAudioManagerNative> _aidl_delegate;
};  // class IAudioManagerNativeDelegator
}  // namespace media
}  // namespace android
