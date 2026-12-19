/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioPlaybackRate.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioPlaybackRate.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioPlaybackRate.h>
#include <array>
#include <binder/Enums.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <string>
#include <tuple>
#include <utils/String16.h>

namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioPlaybackRate : public ::android::Parcelable {
public:
  enum class TimestretchMode : int32_t {
    DEFAULT = 0,
    VOICE = 1,
  };
  enum class TimestretchFallbackMode : int32_t {
    SYS_RESERVED_CUT_REPEAT = -1,
    SYS_RESERVED_DEFAULT = 0,
    MUTE = 1,
    FAIL = 2,
  };
  float speed = 0.000000f;
  float pitch = 0.000000f;
  ::android::media::audio::common::AudioPlaybackRate::TimestretchMode timestretchMode = ::android::media::audio::common::AudioPlaybackRate::TimestretchMode::DEFAULT;
  ::android::media::audio::common::AudioPlaybackRate::TimestretchFallbackMode fallbackMode = ::android::media::audio::common::AudioPlaybackRate::TimestretchFallbackMode::SYS_RESERVED_DEFAULT;
  inline bool operator==(const AudioPlaybackRate& _rhs) const {
    return std::tie(speed, pitch, timestretchMode, fallbackMode) == std::tie(_rhs.speed, _rhs.pitch, _rhs.timestretchMode, _rhs.fallbackMode);
  }
  inline bool operator<(const AudioPlaybackRate& _rhs) const {
    return std::tie(speed, pitch, timestretchMode, fallbackMode) < std::tie(_rhs.speed, _rhs.pitch, _rhs.timestretchMode, _rhs.fallbackMode);
  }
  inline bool operator!=(const AudioPlaybackRate& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioPlaybackRate& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioPlaybackRate& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioPlaybackRate& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioPlaybackRate");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioPlaybackRate{";
    _aidl_os << "speed: " << ::android::internal::ToString(speed);
    _aidl_os << ", pitch: " << ::android::internal::ToString(pitch);
    _aidl_os << ", timestretchMode: " << ::android::internal::ToString(timestretchMode);
    _aidl_os << ", fallbackMode: " << ::android::internal::ToString(fallbackMode);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioPlaybackRate
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioPlaybackRate::TimestretchMode val) {
  switch(val) {
  case AudioPlaybackRate::TimestretchMode::DEFAULT:
    return "DEFAULT";
  case AudioPlaybackRate::TimestretchMode::VOICE:
    return "VOICE";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::audio::common::AudioPlaybackRate::TimestretchMode, 2> enum_values<::android::media::audio::common::AudioPlaybackRate::TimestretchMode> = {
  ::android::media::audio::common::AudioPlaybackRate::TimestretchMode::DEFAULT,
  ::android::media::audio::common::AudioPlaybackRate::TimestretchMode::VOICE,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioPlaybackRate::TimestretchFallbackMode val) {
  switch(val) {
  case AudioPlaybackRate::TimestretchFallbackMode::SYS_RESERVED_CUT_REPEAT:
    return "SYS_RESERVED_CUT_REPEAT";
  case AudioPlaybackRate::TimestretchFallbackMode::SYS_RESERVED_DEFAULT:
    return "SYS_RESERVED_DEFAULT";
  case AudioPlaybackRate::TimestretchFallbackMode::MUTE:
    return "MUTE";
  case AudioPlaybackRate::TimestretchFallbackMode::FAIL:
    return "FAIL";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::audio::common::AudioPlaybackRate::TimestretchFallbackMode, 4> enum_values<::android::media::audio::common::AudioPlaybackRate::TimestretchFallbackMode> = {
  ::android::media::audio::common::AudioPlaybackRate::TimestretchFallbackMode::SYS_RESERVED_CUT_REPEAT,
  ::android::media::audio::common::AudioPlaybackRate::TimestretchFallbackMode::SYS_RESERVED_DEFAULT,
  ::android::media::audio::common::AudioPlaybackRate::TimestretchFallbackMode::MUTE,
  ::android::media::audio::common::AudioPlaybackRate::TimestretchFallbackMode::FAIL,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
