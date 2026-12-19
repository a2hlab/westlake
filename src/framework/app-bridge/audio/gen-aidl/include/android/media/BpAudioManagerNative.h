/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging/android/media/IAudioManagerNative.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/android/media/IAudioManagerNative.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IAudioManagerNative.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpAudioManagerNative : public ::android::BpInterface<IAudioManagerNative> {
public:
  explicit BpAudioManagerNative(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpAudioManagerNative() = default;
  ::android::binder::Status playbackHardeningEvent(int32_t uid, ::android::media::IAudioManagerNative::HardeningType type, bool bypassed, ::android::media::IAudioManagerNative::HardeningExemptionReason reason, int32_t usage) override;
  ::android::binder::Status permissionUpdateBarrier(bool forRecord) override;
  ::android::binder::Status portMuteEvent(int32_t portId, int32_t event) override;
};  // class BpAudioManagerNative
}  // namespace media
}  // namespace android
