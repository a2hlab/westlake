/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IMmapStreamCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IMmapStreamCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IMmapStreamCallback.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpMmapStreamCallback : public ::android::BpInterface<IMmapStreamCallback> {
public:
  explicit BpMmapStreamCallback(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpMmapStreamCallback() = default;
  ::android::binder::Status onTearDown(int32_t portId) override;
  ::android::binder::Status onVolumeChanged(float volume) override;
  ::android::binder::Status onRoutingChanged(const ::std::vector<int32_t>& deviceIds) override;
  ::android::binder::Status onSoundDoseChanged(bool active) override;
  ::android::binder::Status onWakeUp(const ::android::media::TimerQueueHandle& handle) override;
};  // class BpMmapStreamCallback
}  // namespace media
}  // namespace android
