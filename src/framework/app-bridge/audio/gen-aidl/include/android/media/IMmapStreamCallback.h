/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IMmapStreamCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IMmapStreamCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/TimerQueueHandle.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <utils/StrongPointer.h>
#include <vector>

namespace android::media {
class TimerQueueHandle;
}  // namespace android::media
namespace android {
namespace media {
class LIBBINDER_EXPORTED IMmapStreamCallbackDelegator;

class LIBBINDER_EXPORTED IMmapStreamCallback : public ::android::IInterface {
public:
  typedef IMmapStreamCallbackDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(MmapStreamCallback)
  virtual ::android::binder::Status onTearDown(int32_t portId) = 0;
  virtual ::android::binder::Status onVolumeChanged(float volume) = 0;
  virtual ::android::binder::Status onRoutingChanged(const ::std::vector<int32_t>& deviceIds) = 0;
  virtual ::android::binder::Status onSoundDoseChanged(bool active) = 0;
  virtual ::android::binder::Status onWakeUp(const ::android::media::TimerQueueHandle& handle) = 0;
};  // class IMmapStreamCallback

class LIBBINDER_EXPORTED IMmapStreamCallbackDefault : public IMmapStreamCallback {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status onTearDown(int32_t /*portId*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status onVolumeChanged(float /*volume*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status onRoutingChanged(const ::std::vector<int32_t>& /*deviceIds*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status onSoundDoseChanged(bool /*active*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status onWakeUp(const ::android::media::TimerQueueHandle& /*handle*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IMmapStreamCallbackDefault
}  // namespace media
}  // namespace android
