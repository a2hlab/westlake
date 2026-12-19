/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging/android/media/ISpatializerHeadTrackingCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/ISpatializerHeadTrackingCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/ISpatializerHeadTrackingCallback.h>
#include <android/media/BnSpatializerHeadTrackingCallback.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnSpatializerHeadTrackingCallback : public ::android::BnInterface<ISpatializerHeadTrackingCallback> {
public:
  static constexpr uint32_t TRANSACTION_onHeadTrackingModeChanged = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_onHeadToSoundStagePoseUpdated = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  explicit BnSpatializerHeadTrackingCallback();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnSpatializerHeadTrackingCallback

class LIBBINDER_EXPORTED ISpatializerHeadTrackingCallbackDelegator : public BnSpatializerHeadTrackingCallback {
public:
  explicit ISpatializerHeadTrackingCallbackDelegator(const ::android::sp<ISpatializerHeadTrackingCallback> &impl) : _aidl_delegate(impl) {}

  ::android::sp<ISpatializerHeadTrackingCallback> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onHeadTrackingModeChanged(::android::media::audio::common::HeadTracking::Mode mode) override {
    return _aidl_delegate->onHeadTrackingModeChanged(mode);
  }
  ::android::binder::Status onHeadToSoundStagePoseUpdated(const ::std::vector<float>& headToStage) override {
    return _aidl_delegate->onHeadToSoundStagePoseUpdated(headToStage);
  }
private:
  ::android::sp<ISpatializerHeadTrackingCallback> _aidl_delegate;
};  // class ISpatializerHeadTrackingCallbackDelegator
}  // namespace media
}  // namespace android
