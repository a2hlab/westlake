/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioHalProductStrategy.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioHalProductStrategy.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioHalAttributesGroup.h>
#include <android/media/audio/common/AudioHalProductStrategy.h>
#include <android/media/audio/common/AudioProductStrategyType.h>
#include <array>
#include <binder/Enums.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <optional>
#include <string>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android::media::audio::common {
class AudioHalAttributesGroup;
}  // namespace android::media::audio::common
namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioHalProductStrategy : public ::android::Parcelable {
public:
  enum class ZoneId : int32_t {
    DEFAULT = 0,
  };
  int32_t id = -1;
  ::std::vector<::android::media::audio::common::AudioHalAttributesGroup> attributesGroups;
  ::std::optional<::std::string> name;
  int32_t zoneId = 0;
  inline bool operator==(const AudioHalProductStrategy& _rhs) const {
    return std::tie(id, attributesGroups, name, zoneId) == std::tie(_rhs.id, _rhs.attributesGroups, _rhs.name, _rhs.zoneId);
  }
  inline bool operator<(const AudioHalProductStrategy& _rhs) const {
    return std::tie(id, attributesGroups, name, zoneId) < std::tie(_rhs.id, _rhs.attributesGroups, _rhs.name, _rhs.zoneId);
  }
  inline bool operator!=(const AudioHalProductStrategy& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioHalProductStrategy& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioHalProductStrategy& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioHalProductStrategy& _rhs) const {
    return !(_rhs < *this);
  }

  enum : int32_t { VENDOR_STRATEGY_ID_START = 1000 };
  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalProductStrategy");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioHalProductStrategy{";
    _aidl_os << "id: " << ::android::internal::ToString(id);
    _aidl_os << ", attributesGroups: " << ::android::internal::ToString(attributesGroups);
    _aidl_os << ", name: " << ::android::internal::ToString(name);
    _aidl_os << ", zoneId: " << ::android::internal::ToString(zoneId);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioHalProductStrategy
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioHalProductStrategy::ZoneId val) {
  switch(val) {
  case AudioHalProductStrategy::ZoneId::DEFAULT:
    return "DEFAULT";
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
constexpr inline std::array<::android::media::audio::common::AudioHalProductStrategy::ZoneId, 1> enum_values<::android::media::audio::common::AudioHalProductStrategy::ZoneId> = {
  ::android::media::audio::common::AudioHalProductStrategy::ZoneId::DEFAULT,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
