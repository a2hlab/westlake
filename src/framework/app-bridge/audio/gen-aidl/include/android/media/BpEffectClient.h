/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging/android/media/IEffectClient.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IEffectClient.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IEffectClient.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpEffectClient : public ::android::BpInterface<IEffectClient> {
public:
  explicit BpEffectClient(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpEffectClient() = default;
  ::android::binder::Status controlStatusChanged(bool controlGranted) override;
  ::android::binder::Status enableStatusChanged(bool enabled) override;
  ::android::binder::Status commandExecuted(int32_t cmdCode, const ::std::vector<uint8_t>& cmdData, const ::std::vector<uint8_t>& replyData) override;
  ::android::binder::Status framesProcessed(int32_t frames) override;
};  // class BpEffectClient
}  // namespace media
}  // namespace android
