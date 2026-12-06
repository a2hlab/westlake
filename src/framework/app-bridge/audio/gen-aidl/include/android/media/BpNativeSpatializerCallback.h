/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging/android/media/INativeSpatializerCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/INativeSpatializerCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/INativeSpatializerCallback.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpNativeSpatializerCallback : public ::android::BpInterface<INativeSpatializerCallback> {
public:
  explicit BpNativeSpatializerCallback(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpNativeSpatializerCallback() = default;
  ::android::binder::Status onLevelChanged(::android::media::audio::common::Spatialization::Level level) override;
  ::android::binder::Status onOutputChanged(int32_t output) override;
};  // class BpNativeSpatializerCallback
}  // namespace media
}  // namespace android
