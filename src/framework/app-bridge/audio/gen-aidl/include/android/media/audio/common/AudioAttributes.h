/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioAttributes.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioAttributes.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioContentType.h>
#include <android/media/audio/common/AudioFlag.h>
#include <android/media/audio/common/AudioSource.h>
#include <android/media/audio/common/AudioUsage.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <string>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioAttributes : public ::android::Parcelable {
public:
  ::android::media::audio::common::AudioContentType contentType = ::android::media::audio::common::AudioContentType::UNKNOWN;
  ::android::media::audio::common::AudioUsage usage = ::android::media::audio::common::AudioUsage::UNKNOWN;
  ::android::media::audio::common::AudioSource source = ::android::media::audio::common::AudioSource::DEFAULT;
  int32_t flags = 0;
  ::std::vector<::std::string> tags;
  inline bool operator==(const AudioAttributes& _rhs) const {
    return std::tie(contentType, usage, source, flags, tags) == std::tie(_rhs.contentType, _rhs.usage, _rhs.source, _rhs.flags, _rhs.tags);
  }
  inline bool operator<(const AudioAttributes& _rhs) const {
    return std::tie(contentType, usage, source, flags, tags) < std::tie(_rhs.contentType, _rhs.usage, _rhs.source, _rhs.flags, _rhs.tags);
  }
  inline bool operator!=(const AudioAttributes& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioAttributes& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioAttributes& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioAttributes& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioAttributes");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioAttributes{";
    _aidl_os << "contentType: " << ::android::internal::ToString(contentType);
    _aidl_os << ", usage: " << ::android::internal::ToString(usage);
    _aidl_os << ", source: " << ::android::internal::ToString(source);
    _aidl_os << ", flags: " << ::android::internal::ToString(flags);
    _aidl_os << ", tags: " << ::android::internal::ToString(tags);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioAttributes
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
