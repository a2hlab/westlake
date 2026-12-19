/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/IAudioRecord.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/IAudioRecord.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/MicrophoneInfoFw.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <string>
#include <utils/StrongPointer.h>
#include <vector>

namespace android::media {
class MicrophoneInfoFw;
}  // namespace android::media
namespace android {
namespace media {
class LIBBINDER_EXPORTED IAudioRecordDelegator;

class LIBBINDER_EXPORTED IAudioRecord : public ::android::IInterface {
public:
  typedef IAudioRecordDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(AudioRecord)
  virtual ::android::binder::Status start(int32_t event, int32_t triggerSession) = 0;
  virtual ::android::binder::Status stop() = 0;
  virtual ::android::binder::Status getActiveMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* activeMicrophones) = 0;
  virtual ::android::binder::Status setPreferredMicrophoneDirection(int32_t direction) = 0;
  virtual ::android::binder::Status setPreferredMicrophoneFieldDimension(float zoom) = 0;
  virtual ::android::binder::Status shareAudioHistory(const ::std::string& sharedAudioPackageName, int64_t sharedAudioStartMs) = 0;
  virtual ::android::binder::Status setParameters(const ::std::string& keyValuePairs) = 0;
};  // class IAudioRecord

class LIBBINDER_EXPORTED IAudioRecordDefault : public IAudioRecord {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status start(int32_t /*event*/, int32_t /*triggerSession*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status stop() override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getActiveMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* /*activeMicrophones*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setPreferredMicrophoneDirection(int32_t /*direction*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setPreferredMicrophoneFieldDimension(float /*zoom*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status shareAudioHistory(const ::std::string& /*sharedAudioPackageName*/, int64_t /*sharedAudioStartMs*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status setParameters(const ::std::string& /*keyValuePairs*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IAudioRecordDefault
}  // namespace media
}  // namespace android
