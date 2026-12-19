/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioOffloadInfo.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioOffloadInfo.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <android/media/audio/common/AudioEncapsulationMode.h>
#include <android/media/audio/common/AudioStreamType.h>
#include <android/media/audio/common/AudioUsage.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android::media::audio::common {
class AudioConfigBase;
}  // namespace android::media::audio::common
namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioOffloadInfo : public ::android::Parcelable {
public:
  ::android::media::audio::common::AudioConfigBase base;
  ::android::media::audio::common::AudioStreamType streamType = ::android::media::audio::common::AudioStreamType::INVALID;
  int32_t bitRatePerSecond = 0;
  int64_t durationUs = 0L;
  bool hasVideo = false;
  bool isStreaming = false;
  int32_t bitWidth = 16;
  int32_t offloadBufferSize = 0;
  ::android::media::audio::common::AudioUsage usage = ::android::media::audio::common::AudioUsage::INVALID;
  ::android::media::audio::common::AudioEncapsulationMode encapsulationMode = ::android::media::audio::common::AudioEncapsulationMode::INVALID;
  int32_t contentId = 0;
  int32_t syncId = 0;
  inline bool operator==(const AudioOffloadInfo& _rhs) const {
    return std::tie(base, streamType, bitRatePerSecond, durationUs, hasVideo, isStreaming, bitWidth, offloadBufferSize, usage, encapsulationMode, contentId, syncId) == std::tie(_rhs.base, _rhs.streamType, _rhs.bitRatePerSecond, _rhs.durationUs, _rhs.hasVideo, _rhs.isStreaming, _rhs.bitWidth, _rhs.offloadBufferSize, _rhs.usage, _rhs.encapsulationMode, _rhs.contentId, _rhs.syncId);
  }
  inline bool operator<(const AudioOffloadInfo& _rhs) const {
    return std::tie(base, streamType, bitRatePerSecond, durationUs, hasVideo, isStreaming, bitWidth, offloadBufferSize, usage, encapsulationMode, contentId, syncId) < std::tie(_rhs.base, _rhs.streamType, _rhs.bitRatePerSecond, _rhs.durationUs, _rhs.hasVideo, _rhs.isStreaming, _rhs.bitWidth, _rhs.offloadBufferSize, _rhs.usage, _rhs.encapsulationMode, _rhs.contentId, _rhs.syncId);
  }
  inline bool operator!=(const AudioOffloadInfo& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioOffloadInfo& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioOffloadInfo& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioOffloadInfo& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioOffloadInfo");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioOffloadInfo{";
    _aidl_os << "base: " << ::android::internal::ToString(base);
    _aidl_os << ", streamType: " << ::android::internal::ToString(streamType);
    _aidl_os << ", bitRatePerSecond: " << ::android::internal::ToString(bitRatePerSecond);
    _aidl_os << ", durationUs: " << ::android::internal::ToString(durationUs);
    _aidl_os << ", hasVideo: " << ::android::internal::ToString(hasVideo);
    _aidl_os << ", isStreaming: " << ::android::internal::ToString(isStreaming);
    _aidl_os << ", bitWidth: " << ::android::internal::ToString(bitWidth);
    _aidl_os << ", offloadBufferSize: " << ::android::internal::ToString(offloadBufferSize);
    _aidl_os << ", usage: " << ::android::internal::ToString(usage);
    _aidl_os << ", encapsulationMode: " << ::android::internal::ToString(encapsulationMode);
    _aidl_os << ", contentId: " << ::android::internal::ToString(contentId);
    _aidl_os << ", syncId: " << ::android::internal::ToString(syncId);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioOffloadInfo
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
