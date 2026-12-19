/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioRecord.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioRecord.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/media/IAudioRecord.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpAudioRecord : public ::android::BpInterface<IAudioRecord> {
public:
  explicit BpAudioRecord(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpAudioRecord() = default;
  ::android::binder::Status start(int32_t event, int32_t triggerSession) override;
  ::android::binder::Status stop() override;
  ::android::binder::Status getActiveMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* activeMicrophones) override;
  ::android::binder::Status setPreferredMicrophoneDirection(int32_t direction) override;
  ::android::binder::Status setPreferredMicrophoneFieldDimension(float zoom) override;
  ::android::binder::Status shareAudioHistory(const ::std::string& sharedAudioPackageName, int64_t sharedAudioStartMs) override;
  ::android::binder::Status setParameters(const ::std::string& keyValuePairs) override;
};  // class BpAudioRecord
}  // namespace media
}  // namespace android
