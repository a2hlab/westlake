/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioTrackCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioTrackCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IAudioTrackCallback.h>
#include <android/media/BnAudioTrackCallback.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnAudioTrackCallback : public ::android::BnInterface<IAudioTrackCallback> {
public:
  static constexpr uint32_t TRANSACTION_onCodecFormatChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  explicit BnAudioTrackCallback();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnAudioTrackCallback

class LIBBINDER_EXPORTED IAudioTrackCallbackDelegator : public BnAudioTrackCallback {
public:
  explicit IAudioTrackCallbackDelegator(const ::android::sp<IAudioTrackCallback> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IAudioTrackCallback> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onCodecFormatChanged(const ::std::vector<uint8_t>& audioMetadata) override {
    return _aidl_delegate->onCodecFormatChanged(audioMetadata);
  }
private:
  ::android::sp<IAudioTrackCallback> _aidl_delegate;
};  // class IAudioTrackCallbackDelegator
}  // namespace media
}  // namespace android
