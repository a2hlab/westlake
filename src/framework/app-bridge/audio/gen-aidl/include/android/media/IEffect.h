/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging/android/media/IEffect.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IEffect.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/EffectConfig.h>
#include <android/media/SharedFileRegion.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <utils/StrongPointer.h>
#include <vector>

namespace android::media {
class EffectConfig;
class SharedFileRegion;
}  // namespace android::media
namespace android {
namespace media {
class LIBBINDER_EXPORTED IEffectDelegator;

class LIBBINDER_EXPORTED IEffect : public ::android::IInterface {
public:
  typedef IEffectDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(Effect)
  virtual ::android::binder::Status enable(int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status disable(int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status command(int32_t cmdCode, const ::std::vector<uint8_t>& cmdData, int32_t maxResponseSize, ::std::vector<uint8_t>* response, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status disconnect() = 0;
  virtual ::android::binder::Status getCblk(::android::media::SharedFileRegion* _aidl_return) = 0;
  virtual ::android::binder::Status getConfig(::android::media::EffectConfig* config, int32_t* _aidl_return) = 0;
};  // class IEffect

class LIBBINDER_EXPORTED IEffectDefault : public IEffect {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status enable(int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status disable(int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status command(int32_t /*cmdCode*/, const ::std::vector<uint8_t>& /*cmdData*/, int32_t /*maxResponseSize*/, ::std::vector<uint8_t>* /*response*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status disconnect() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getCblk(::android::media::SharedFileRegion* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getConfig(::android::media::EffectConfig* /*config*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IEffectDefault
}  // namespace media
}  // namespace android
