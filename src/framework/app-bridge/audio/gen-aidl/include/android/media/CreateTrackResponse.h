/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/CreateTrackResponse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/CreateTrackResponse.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/IAudioTrack.h>
#include <android/media/audio/common/AudioChannelLayout.h>
#include <android/media/audio/common/AudioFormatDescription.h>
#include <android/media/audio/common/AudioStreamType.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <optional>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android::media {
class IAudioTrack;
}  // namespace android::media
namespace android::media::audio::common {
class AudioFormatDescription;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED CreateTrackResponse : public ::android::Parcelable {
public:
  int32_t flags = 0;
  int64_t frameCount = 0L;
  int64_t notificationFrameCount = 0L;
  ::std::vector<int32_t> selectedDeviceIds;
  int32_t sessionId = 0;
  int32_t sampleRate = 0;
  ::android::media::audio::common::AudioStreamType streamType = ::android::media::audio::common::AudioStreamType(0);
  int64_t afFrameCount = 0L;
  int32_t afSampleRate = 0;
  ::android::media::audio::common::AudioChannelLayout afChannelMask;
  ::android::media::audio::common::AudioFormatDescription afFormat;
  int32_t afLatencyMs = 0;
  int32_t afTrackFlags = 0;
  int32_t outputId = 0;
  int32_t portId = 0;
  ::android::sp<::android::media::IAudioTrack> audioTrack;
  inline bool operator==(const CreateTrackResponse& _rhs) const {
    return std::tie(flags, frameCount, notificationFrameCount, selectedDeviceIds, sessionId, sampleRate, streamType, afFrameCount, afSampleRate, afChannelMask, afFormat, afLatencyMs, afTrackFlags, outputId, portId, audioTrack) == std::tie(_rhs.flags, _rhs.frameCount, _rhs.notificationFrameCount, _rhs.selectedDeviceIds, _rhs.sessionId, _rhs.sampleRate, _rhs.streamType, _rhs.afFrameCount, _rhs.afSampleRate, _rhs.afChannelMask, _rhs.afFormat, _rhs.afLatencyMs, _rhs.afTrackFlags, _rhs.outputId, _rhs.portId, _rhs.audioTrack);
  }
  inline bool operator<(const CreateTrackResponse& _rhs) const {
    return std::tie(flags, frameCount, notificationFrameCount, selectedDeviceIds, sessionId, sampleRate, streamType, afFrameCount, afSampleRate, afChannelMask, afFormat, afLatencyMs, afTrackFlags, outputId, portId, audioTrack) < std::tie(_rhs.flags, _rhs.frameCount, _rhs.notificationFrameCount, _rhs.selectedDeviceIds, _rhs.sessionId, _rhs.sampleRate, _rhs.streamType, _rhs.afFrameCount, _rhs.afSampleRate, _rhs.afChannelMask, _rhs.afFormat, _rhs.afLatencyMs, _rhs.afTrackFlags, _rhs.outputId, _rhs.portId, _rhs.audioTrack);
  }
  inline bool operator!=(const CreateTrackResponse& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const CreateTrackResponse& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const CreateTrackResponse& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const CreateTrackResponse& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.CreateTrackResponse");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "CreateTrackResponse{";
    _aidl_os << "flags: " << ::android::internal::ToString(flags);
    _aidl_os << ", frameCount: " << ::android::internal::ToString(frameCount);
    _aidl_os << ", notificationFrameCount: " << ::android::internal::ToString(notificationFrameCount);
    _aidl_os << ", selectedDeviceIds: " << ::android::internal::ToString(selectedDeviceIds);
    _aidl_os << ", sessionId: " << ::android::internal::ToString(sessionId);
    _aidl_os << ", sampleRate: " << ::android::internal::ToString(sampleRate);
    _aidl_os << ", streamType: " << ::android::internal::ToString(streamType);
    _aidl_os << ", afFrameCount: " << ::android::internal::ToString(afFrameCount);
    _aidl_os << ", afSampleRate: " << ::android::internal::ToString(afSampleRate);
    _aidl_os << ", afChannelMask: " << ::android::internal::ToString(afChannelMask);
    _aidl_os << ", afFormat: " << ::android::internal::ToString(afFormat);
    _aidl_os << ", afLatencyMs: " << ::android::internal::ToString(afLatencyMs);
    _aidl_os << ", afTrackFlags: " << ::android::internal::ToString(afTrackFlags);
    _aidl_os << ", outputId: " << ::android::internal::ToString(outputId);
    _aidl_os << ", portId: " << ::android::internal::ToString(portId);
    _aidl_os << ", audioTrack: " << ::android::internal::ToString(audioTrack);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class CreateTrackResponse
}  // namespace media
}  // namespace android
