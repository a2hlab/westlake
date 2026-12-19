/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging/android/media/INativeSpatializerCallback.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/INativeSpatializerCallback.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/audio/common/Spatialization.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <utils/StrongPointer.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED INativeSpatializerCallbackDelegator;

class LIBBINDER_EXPORTED INativeSpatializerCallback : public ::android::IInterface {
public:
  typedef INativeSpatializerCallbackDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(NativeSpatializerCallback)
  virtual ::android::binder::Status onLevelChanged(::android::media::audio::common::Spatialization::Level level) = 0;
  virtual ::android::binder::Status onOutputChanged(int32_t output) = 0;
};  // class INativeSpatializerCallback

class LIBBINDER_EXPORTED INativeSpatializerCallbackDefault : public INativeSpatializerCallback {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status onLevelChanged(::android::media::audio::common::Spatialization::Level /*level*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status onOutputChanged(int32_t /*output*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class INativeSpatializerCallbackDefault
}  // namespace media
}  // namespace android
