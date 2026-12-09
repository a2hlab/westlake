/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging/android/media/ISpatializer.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/ISpatializer.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/ISpatializer.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpSpatializer : public ::android::BpInterface<ISpatializer> {
public:
  explicit BpSpatializer(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpSpatializer() = default;
  ::android::binder::Status release() override;
  ::android::binder::Status getSupportedLevels(::std::vector<::android::media::audio::common::Spatialization::Level>* _aidl_return) override;
  ::android::binder::Status setLevel(::android::media::audio::common::Spatialization::Level level) override;
  ::android::binder::Status getLevel(::android::media::audio::common::Spatialization::Level* _aidl_return) override;
  ::android::binder::Status isHeadTrackingSupported(bool* _aidl_return) override;
  ::android::binder::Status getSupportedHeadTrackingModes(::std::vector<::android::media::audio::common::HeadTracking::Mode>* _aidl_return) override;
  ::android::binder::Status setDesiredHeadTrackingMode(::android::media::audio::common::HeadTracking::Mode mode) override;
  ::android::binder::Status getActualHeadTrackingMode(::android::media::audio::common::HeadTracking::Mode* _aidl_return) override;
  ::android::binder::Status recenterHeadTracker() override;
  ::android::binder::Status setGlobalTransform(const ::std::vector<float>& screenToStage) override;
  ::android::binder::Status setHeadSensor(int32_t sensorHandle) override;
  ::android::binder::Status setScreenSensor(int32_t sensorHandle) override;
  ::android::binder::Status setDisplayOrientation(float physicalToLogicalAngle) override;
  ::android::binder::Status setHingeAngle(float hingeAngle) override;
  ::android::binder::Status setFoldState(bool folded) override;
  ::android::binder::Status getSupportedModes(::std::vector<::android::media::audio::common::Spatialization::Mode>* _aidl_return) override;
  ::android::binder::Status registerHeadTrackingCallback(const ::android::sp<::android::media::ISpatializerHeadTrackingCallback>& callback) override;
  ::android::binder::Status setParameter(int32_t key, const ::std::vector<uint8_t>& value) override;
  ::android::binder::Status getParameter(int32_t key, ::std::vector<uint8_t>* value) override;
  ::android::binder::Status getOutput(int32_t* _aidl_return) override;
  ::android::binder::Status getSpatializedChannelMasks(::std::vector<int32_t>* _aidl_return) override;
};  // class BpSpatializer
}  // namespace media
}  // namespace android
