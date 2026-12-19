/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging/android/media/INativeSpatializerCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/INativeSpatializerCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/INativeSpatializerCallback.h>
#include <android/media/BnNativeSpatializerCallback.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnNativeSpatializerCallback : public ::android::BnInterface<INativeSpatializerCallback> {
public:
  static constexpr uint32_t TRANSACTION_onLevelChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_onOutputChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  explicit BnNativeSpatializerCallback();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnNativeSpatializerCallback

class LIBBINDER_EXPORTED INativeSpatializerCallbackDelegator : public BnNativeSpatializerCallback {
public:
  explicit INativeSpatializerCallbackDelegator(const ::android::sp<INativeSpatializerCallback> &impl) : _aidl_delegate(impl) {}

  ::android::sp<INativeSpatializerCallback> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onLevelChanged(::android::media::audio::common::Spatialization::Level level) override {
    return _aidl_delegate->onLevelChanged(level);
  }
  ::android::binder::Status onOutputChanged(int32_t output) override {
    return _aidl_delegate->onOutputChanged(output);
  }
private:
  ::android::sp<INativeSpatializerCallback> _aidl_delegate;
};  // class INativeSpatializerCallbackDelegator
}  // namespace media
}  // namespace android
