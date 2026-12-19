/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging/android/media/IEffectClient.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IEffectClient.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IEffectClient.h>
#include <android/media/BnEffectClient.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnEffectClient : public ::android::BnInterface<IEffectClient> {
public:
  static constexpr uint32_t TRANSACTION_controlStatusChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_enableStatusChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_commandExecuted = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_framesProcessed = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  explicit BnEffectClient();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnEffectClient

class LIBBINDER_EXPORTED IEffectClientDelegator : public BnEffectClient {
public:
  explicit IEffectClientDelegator(const ::android::sp<IEffectClient> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IEffectClient> getImpl() { return _aidl_delegate; }
  ::android::binder::Status controlStatusChanged(bool controlGranted) override {
    return _aidl_delegate->controlStatusChanged(controlGranted);
  }
  ::android::binder::Status enableStatusChanged(bool enabled) override {
    return _aidl_delegate->enableStatusChanged(enabled);
  }
  ::android::binder::Status commandExecuted(int32_t cmdCode, const ::std::vector<uint8_t>& cmdData, const ::std::vector<uint8_t>& replyData) override {
    return _aidl_delegate->commandExecuted(cmdCode, cmdData, replyData);
  }
  ::android::binder::Status framesProcessed(int32_t frames) override {
    return _aidl_delegate->framesProcessed(frames);
  }
private:
  ::android::sp<IEffectClient> _aidl_delegate;
};  // class IEffectClientDelegator
}  // namespace media
}  // namespace android
