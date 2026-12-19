/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging/android/media/ISpatializer.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/ISpatializer.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/ISpatializer.h>
#include <android/media/BnSpatializer.h>
#include <android/media/BnSpatializerHeadTrackingCallback.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnSpatializer : public ::android::BnInterface<ISpatializer> {
public:
  static constexpr uint32_t TRANSACTION_release = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_getSupportedLevels = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_setLevel = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_getLevel = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_isHeadTrackingSupported = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_getSupportedHeadTrackingModes = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_setDesiredHeadTrackingMode = ::android::IBinder::FIRST_CALL_TRANSACTION + 6;
  static constexpr uint32_t TRANSACTION_getActualHeadTrackingMode = ::android::IBinder::FIRST_CALL_TRANSACTION + 7;
  static constexpr uint32_t TRANSACTION_recenterHeadTracker = ::android::IBinder::FIRST_CALL_TRANSACTION + 8;
  static constexpr uint32_t TRANSACTION_setGlobalTransform = ::android::IBinder::FIRST_CALL_TRANSACTION + 9;
  static constexpr uint32_t TRANSACTION_setHeadSensor = ::android::IBinder::FIRST_CALL_TRANSACTION + 10;
  static constexpr uint32_t TRANSACTION_setScreenSensor = ::android::IBinder::FIRST_CALL_TRANSACTION + 11;
  static constexpr uint32_t TRANSACTION_setDisplayOrientation = ::android::IBinder::FIRST_CALL_TRANSACTION + 12;
  static constexpr uint32_t TRANSACTION_setHingeAngle = ::android::IBinder::FIRST_CALL_TRANSACTION + 13;
  static constexpr uint32_t TRANSACTION_setFoldState = ::android::IBinder::FIRST_CALL_TRANSACTION + 14;
  static constexpr uint32_t TRANSACTION_getSupportedModes = ::android::IBinder::FIRST_CALL_TRANSACTION + 15;
  static constexpr uint32_t TRANSACTION_registerHeadTrackingCallback = ::android::IBinder::FIRST_CALL_TRANSACTION + 16;
  static constexpr uint32_t TRANSACTION_setParameter = ::android::IBinder::FIRST_CALL_TRANSACTION + 17;
  static constexpr uint32_t TRANSACTION_getParameter = ::android::IBinder::FIRST_CALL_TRANSACTION + 18;
  static constexpr uint32_t TRANSACTION_getOutput = ::android::IBinder::FIRST_CALL_TRANSACTION + 19;
  static constexpr uint32_t TRANSACTION_getSpatializedChannelMasks = ::android::IBinder::FIRST_CALL_TRANSACTION + 20;
  explicit BnSpatializer();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnSpatializer

class LIBBINDER_EXPORTED ISpatializerDelegator : public BnSpatializer {
public:
  explicit ISpatializerDelegator(const ::android::sp<ISpatializer> &impl) : _aidl_delegate(impl) {}

  ::android::sp<ISpatializer> getImpl() { return _aidl_delegate; }
  ::android::binder::Status release() override {
    return _aidl_delegate->release();
  }
  ::android::binder::Status getSupportedLevels(::std::vector<::android::media::audio::common::Spatialization::Level>* _aidl_return) override {
    return _aidl_delegate->getSupportedLevels(_aidl_return);
  }
  ::android::binder::Status setLevel(::android::media::audio::common::Spatialization::Level level) override {
    return _aidl_delegate->setLevel(level);
  }
  ::android::binder::Status getLevel(::android::media::audio::common::Spatialization::Level* _aidl_return) override {
    return _aidl_delegate->getLevel(_aidl_return);
  }
  ::android::binder::Status isHeadTrackingSupported(bool* _aidl_return) override {
    return _aidl_delegate->isHeadTrackingSupported(_aidl_return);
  }
  ::android::binder::Status getSupportedHeadTrackingModes(::std::vector<::android::media::audio::common::HeadTracking::Mode>* _aidl_return) override {
    return _aidl_delegate->getSupportedHeadTrackingModes(_aidl_return);
  }
  ::android::binder::Status setDesiredHeadTrackingMode(::android::media::audio::common::HeadTracking::Mode mode) override {
    return _aidl_delegate->setDesiredHeadTrackingMode(mode);
  }
  ::android::binder::Status getActualHeadTrackingMode(::android::media::audio::common::HeadTracking::Mode* _aidl_return) override {
    return _aidl_delegate->getActualHeadTrackingMode(_aidl_return);
  }
  ::android::binder::Status recenterHeadTracker() override {
    return _aidl_delegate->recenterHeadTracker();
  }
  ::android::binder::Status setGlobalTransform(const ::std::vector<float>& screenToStage) override {
    return _aidl_delegate->setGlobalTransform(screenToStage);
  }
  ::android::binder::Status setHeadSensor(int32_t sensorHandle) override {
    return _aidl_delegate->setHeadSensor(sensorHandle);
  }
  ::android::binder::Status setScreenSensor(int32_t sensorHandle) override {
    return _aidl_delegate->setScreenSensor(sensorHandle);
  }
  ::android::binder::Status setDisplayOrientation(float physicalToLogicalAngle) override {
    return _aidl_delegate->setDisplayOrientation(physicalToLogicalAngle);
  }
  ::android::binder::Status setHingeAngle(float hingeAngle) override {
    return _aidl_delegate->setHingeAngle(hingeAngle);
  }
  ::android::binder::Status setFoldState(bool folded) override {
    return _aidl_delegate->setFoldState(folded);
  }
  ::android::binder::Status getSupportedModes(::std::vector<::android::media::audio::common::Spatialization::Mode>* _aidl_return) override {
    return _aidl_delegate->getSupportedModes(_aidl_return);
  }
  ::android::binder::Status registerHeadTrackingCallback(const ::android::sp<::android::media::ISpatializerHeadTrackingCallback>& callback) override {
    ::android::sp<::android::media::ISpatializerHeadTrackingCallbackDelegator> _callback;
    if (callback) {
      _callback = ::android::sp<::android::media::ISpatializerHeadTrackingCallbackDelegator>::cast(delegate(callback));
    }
    return _aidl_delegate->registerHeadTrackingCallback(_callback);
  }
  ::android::binder::Status setParameter(int32_t key, const ::std::vector<uint8_t>& value) override {
    return _aidl_delegate->setParameter(key, value);
  }
  ::android::binder::Status getParameter(int32_t key, ::std::vector<uint8_t>* value) override {
    return _aidl_delegate->getParameter(key, value);
  }
  ::android::binder::Status getOutput(int32_t* _aidl_return) override {
    return _aidl_delegate->getOutput(_aidl_return);
  }
  ::android::binder::Status getSpatializedChannelMasks(::std::vector<int32_t>* _aidl_return) override {
    return _aidl_delegate->getSpatializedChannelMasks(_aidl_return);
  }
private:
  ::android::sp<ISpatializer> _aidl_delegate;
};  // class ISpatializerDelegator
}  // namespace media
}  // namespace android
