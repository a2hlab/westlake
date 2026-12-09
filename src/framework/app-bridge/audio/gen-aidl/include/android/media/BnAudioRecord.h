/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioRecord.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioRecord.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IAudioRecord.h>
#include <android/media/BnAudioRecord.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnAudioRecord : public ::android::BnInterface<IAudioRecord> {
public:
  static constexpr uint32_t TRANSACTION_start = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_stop = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_getActiveMicrophones = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_setPreferredMicrophoneDirection = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_setPreferredMicrophoneFieldDimension = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_shareAudioHistory = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_setParameters = ::android::IBinder::FIRST_CALL_TRANSACTION + 6;
  explicit BnAudioRecord();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnAudioRecord

class LIBBINDER_EXPORTED IAudioRecordDelegator : public BnAudioRecord {
public:
  explicit IAudioRecordDelegator(const ::android::sp<IAudioRecord> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IAudioRecord> getImpl() { return _aidl_delegate; }
  ::android::binder::Status start(int32_t event, int32_t triggerSession) override {
    return _aidl_delegate->start(event, triggerSession);
  }
  ::android::binder::Status stop() override {
    return _aidl_delegate->stop();
  }
  ::android::binder::Status getActiveMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* activeMicrophones) override {
    return _aidl_delegate->getActiveMicrophones(activeMicrophones);
  }
  ::android::binder::Status setPreferredMicrophoneDirection(int32_t direction) override {
    return _aidl_delegate->setPreferredMicrophoneDirection(direction);
  }
  ::android::binder::Status setPreferredMicrophoneFieldDimension(float zoom) override {
    return _aidl_delegate->setPreferredMicrophoneFieldDimension(zoom);
  }
  ::android::binder::Status shareAudioHistory(const ::std::string& sharedAudioPackageName, int64_t sharedAudioStartMs) override {
    return _aidl_delegate->shareAudioHistory(sharedAudioPackageName, sharedAudioStartMs);
  }
  ::android::binder::Status setParameters(const ::std::string& keyValuePairs) override {
    return _aidl_delegate->setParameters(keyValuePairs);
  }
private:
  ::android::sp<IAudioRecord> _aidl_delegate;
};  // class IAudioRecordDelegator
}  // namespace media
}  // namespace android
