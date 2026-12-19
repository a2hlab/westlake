/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/Spatialization.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/Spatialization.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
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
class LIBBINDER_EXPORTED Spatialization : public ::android::Parcelable {
public:
  enum class Level : int8_t {
    NONE = 0,
    MULTICHANNEL = 1,
    BED_PLUS_OBJECTS = 2,
  };
  enum class Mode : int8_t {
    BINAURAL = 0,
    TRANSAURAL = 1,
  };
  inline bool operator==(const Spatialization&) const {
    return std::tie() == std::tie();
  }
  inline bool operator<(const Spatialization&) const {
    return std::tie() < std::tie();
  }
  inline bool operator!=(const Spatialization& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const Spatialization& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const Spatialization& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const Spatialization& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.Spatialization");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "Spatialization{";
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class Spatialization
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(Spatialization::Level val) {
  switch(val) {
  case Spatialization::Level::NONE:
    return "NONE";
  case Spatialization::Level::MULTICHANNEL:
    return "MULTICHANNEL";
  case Spatialization::Level::BED_PLUS_OBJECTS:
    return "BED_PLUS_OBJECTS";
  default:
    return std::to_string(static_cast<int8_t>(val));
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
constexpr inline std::array<::android::media::audio::common::Spatialization::Level, 3> enum_values<::android::media::audio::common::Spatialization::Level> = {
  ::android::media::audio::common::Spatialization::Level::NONE,
  ::android::media::audio::common::Spatialization::Level::MULTICHANNEL,
  ::android::media::audio::common::Spatialization::Level::BED_PLUS_OBJECTS,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(Spatialization::Mode val) {
  switch(val) {
  case Spatialization::Mode::BINAURAL:
    return "BINAURAL";
  case Spatialization::Mode::TRANSAURAL:
    return "TRANSAURAL";
  default:
    return std::to_string(static_cast<int8_t>(val));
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
constexpr inline std::array<::android::media::audio::common::Spatialization::Mode, 2> enum_values<::android::media::audio::common::Spatialization::Mode> = {
  ::android::media::audio::common::Spatialization::Mode::BINAURAL,
  ::android::media::audio::common::Spatialization::Mode::TRANSAURAL,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
