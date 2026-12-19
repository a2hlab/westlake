/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging/android/media/IEffect.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IEffect.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/IEffect.h>
#include <android/media/BnEffect.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnEffect : public ::android::BnInterface<IEffect> {
public:
  static constexpr uint32_t TRANSACTION_enable = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_disable = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_command = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_disconnect = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_getCblk = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_getConfig = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  explicit BnEffect();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnEffect

class LIBBINDER_EXPORTED IEffectDelegator : public BnEffect {
public:
  explicit IEffectDelegator(const ::android::sp<IEffect> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IEffect> getImpl() { return _aidl_delegate; }
  ::android::binder::Status enable(int32_t* _aidl_return) override {
    return _aidl_delegate->enable(_aidl_return);
  }
  ::android::binder::Status disable(int32_t* _aidl_return) override {
    return _aidl_delegate->disable(_aidl_return);
  }
  ::android::binder::Status command(int32_t cmdCode, const ::std::vector<uint8_t>& cmdData, int32_t maxResponseSize, ::std::vector<uint8_t>* response, int32_t* _aidl_return) override {
    return _aidl_delegate->command(cmdCode, cmdData, maxResponseSize, response, _aidl_return);
  }
  ::android::binder::Status disconnect() override {
    return _aidl_delegate->disconnect();
  }
  ::android::binder::Status getCblk(::android::media::SharedFileRegion* _aidl_return) override {
    return _aidl_delegate->getCblk(_aidl_return);
  }
  ::android::binder::Status getConfig(::android::media::EffectConfig* config, int32_t* _aidl_return) override {
    return _aidl_delegate->getConfig(config, _aidl_return);
  }
private:
  ::android::sp<IEffect> _aidl_delegate;
};  // class IEffectDelegator
}  // namespace media
}  // namespace android
