/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging/android/media/IEffect.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IEffect.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IEffect.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpEffect : public ::android::BpInterface<IEffect> {
public:
  explicit BpEffect(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpEffect() = default;
  ::android::binder::Status enable(int32_t* _aidl_return) override;
  ::android::binder::Status disable(int32_t* _aidl_return) override;
  ::android::binder::Status command(int32_t cmdCode, const ::std::vector<uint8_t>& cmdData, int32_t maxResponseSize, ::std::vector<uint8_t>* response, int32_t* _aidl_return) override;
  ::android::binder::Status disconnect() override;
  ::android::binder::Status getCblk(::android::media::SharedFileRegion* _aidl_return) override;
  ::android::binder::Status getConfig(::android::media::EffectConfig* config, int32_t* _aidl_return) override;
};  // class BpEffect
}  // namespace media
}  // namespace android
