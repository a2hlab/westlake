/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/CreateTrackRequest.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/CreateTrackRequest.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/AudioClient.h>
#include <android/media/IAudioTrackCallback.h>
#include <android/media/SharedFileRegion.h>
#include <android/media/audio/common/AudioAttributes.h>
#include <android/media/audio/common/AudioConfig.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <optional>
#include <string>
#include <tuple>
#include <utils/String16.h>

namespace android::media {
class AudioClient;
class IAudioTrackCallback;
class SharedFileRegion;
}  // namespace android::media
namespace android::media::audio::common {
class AudioAttributes;
class AudioConfig;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED CreateTrackRequest : public ::android::Parcelable {
public:
  ::android::media::audio::common::AudioAttributes attr;
  ::android::media::audio::common::AudioConfig config;
  ::android::media::AudioClient clientInfo;
  ::std::optional<::android::media::SharedFileRegion> sharedBuffer;
  int32_t notificationsPerBuffer = 0;
  float speed = 0.000000f;
  ::android::sp<::android::media::IAudioTrackCallback> audioTrackCallback;
  ::std::string opPackageName;
  int32_t flags = 0;
  int64_t frameCount = 0L;
  int64_t notificationFrameCount = 0L;
  int32_t selectedDeviceId = 0;
  int32_t sessionId = 0;
  ::std::string codecProvenance;
  inline bool operator==(const CreateTrackRequest& _rhs) const {
    return std::tie(attr, config, clientInfo, sharedBuffer, notificationsPerBuffer, speed, audioTrackCallback, opPackageName, flags, frameCount, notificationFrameCount, selectedDeviceId, sessionId, codecProvenance) == std::tie(_rhs.attr, _rhs.config, _rhs.clientInfo, _rhs.sharedBuffer, _rhs.notificationsPerBuffer, _rhs.speed, _rhs.audioTrackCallback, _rhs.opPackageName, _rhs.flags, _rhs.frameCount, _rhs.notificationFrameCount, _rhs.selectedDeviceId, _rhs.sessionId, _rhs.codecProvenance);
  }
  inline bool operator<(const CreateTrackRequest& _rhs) const {
    return std::tie(attr, config, clientInfo, sharedBuffer, notificationsPerBuffer, speed, audioTrackCallback, opPackageName, flags, frameCount, notificationFrameCount, selectedDeviceId, sessionId, codecProvenance) < std::tie(_rhs.attr, _rhs.config, _rhs.clientInfo, _rhs.sharedBuffer, _rhs.notificationsPerBuffer, _rhs.speed, _rhs.audioTrackCallback, _rhs.opPackageName, _rhs.flags, _rhs.frameCount, _rhs.notificationFrameCount, _rhs.selectedDeviceId, _rhs.sessionId, _rhs.codecProvenance);
  }
  inline bool operator!=(const CreateTrackRequest& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const CreateTrackRequest& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const CreateTrackRequest& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const CreateTrackRequest& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.CreateTrackRequest");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "CreateTrackRequest{";
    _aidl_os << "attr: " << ::android::internal::ToString(attr);
    _aidl_os << ", config: " << ::android::internal::ToString(config);
    _aidl_os << ", clientInfo: " << ::android::internal::ToString(clientInfo);
    _aidl_os << ", sharedBuffer: " << ::android::internal::ToString(sharedBuffer);
    _aidl_os << ", notificationsPerBuffer: " << ::android::internal::ToString(notificationsPerBuffer);
    _aidl_os << ", speed: " << ::android::internal::ToString(speed);
    _aidl_os << ", audioTrackCallback: " << ::android::internal::ToString(audioTrackCallback);
    _aidl_os << ", opPackageName: " << ::android::internal::ToString(opPackageName);
    _aidl_os << ", flags: " << ::android::internal::ToString(flags);
    _aidl_os << ", frameCount: " << ::android::internal::ToString(frameCount);
    _aidl_os << ", notificationFrameCount: " << ::android::internal::ToString(notificationFrameCount);
    _aidl_os << ", selectedDeviceId: " << ::android::internal::ToString(selectedDeviceId);
    _aidl_os << ", sessionId: " << ::android::internal::ToString(sessionId);
    _aidl_os << ", codecProvenance: " << ::android::internal::ToString(codecProvenance);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class CreateTrackRequest
}  // namespace media
}  // namespace android
