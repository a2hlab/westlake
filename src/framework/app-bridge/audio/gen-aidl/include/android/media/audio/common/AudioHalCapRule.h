/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioHalCapRule.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioHalCapRule.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioHalCapCriterionV2.h>
#include <android/media/audio/common/AudioHalCapRule.h>
#include <array>
#include <binder/Enums.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <string>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android::media::audio::common {
class AudioHalCapRule;
}  // namespace android::media::audio::common
namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioHalCapRule : public ::android::Parcelable {
public:
  enum class CompoundRule : int8_t {
    INVALID = 0,
    ANY = 1,
    ALL = 2,
  };
  enum class MatchingRule : int8_t {
    INVALID = -1,
    IS = 0,
    IS_NOT = 1,
    INCLUDES = 2,
    EXCLUDES = 3,
  };
  class LIBBINDER_EXPORTED CriterionRule : public ::android::Parcelable {
  public:
    ::android::media::audio::common::AudioHalCapRule::MatchingRule matchingRule = ::android::media::audio::common::AudioHalCapRule::MatchingRule::INVALID;
    ::android::media::audio::common::AudioHalCapCriterionV2 criterionAndValue;
    inline bool operator==(const CriterionRule& _rhs) const {
      return std::tie(matchingRule, criterionAndValue) == std::tie(_rhs.matchingRule, _rhs.criterionAndValue);
    }
    inline bool operator<(const CriterionRule& _rhs) const {
      return std::tie(matchingRule, criterionAndValue) < std::tie(_rhs.matchingRule, _rhs.criterionAndValue);
    }
    inline bool operator!=(const CriterionRule& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const CriterionRule& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const CriterionRule& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const CriterionRule& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalCapRule.CriterionRule");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "CriterionRule{";
      _aidl_os << "matchingRule: " << ::android::internal::ToString(matchingRule);
      _aidl_os << ", criterionAndValue: " << ::android::internal::ToString(criterionAndValue);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class CriterionRule
  ::android::media::audio::common::AudioHalCapRule::CompoundRule compoundRule = ::android::media::audio::common::AudioHalCapRule::CompoundRule::INVALID;
  ::std::vector<::android::media::audio::common::AudioHalCapRule::CriterionRule> criterionRules;
  ::std::vector<::android::media::audio::common::AudioHalCapRule> nestedRules;
  inline bool operator==(const AudioHalCapRule& _rhs) const {
    return std::tie(compoundRule, criterionRules, nestedRules) == std::tie(_rhs.compoundRule, _rhs.criterionRules, _rhs.nestedRules);
  }
  inline bool operator<(const AudioHalCapRule& _rhs) const {
    return std::tie(compoundRule, criterionRules, nestedRules) < std::tie(_rhs.compoundRule, _rhs.criterionRules, _rhs.nestedRules);
  }
  inline bool operator!=(const AudioHalCapRule& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioHalCapRule& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioHalCapRule& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioHalCapRule& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalCapRule");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioHalCapRule{";
    _aidl_os << "compoundRule: " << ::android::internal::ToString(compoundRule);
    _aidl_os << ", criterionRules: " << ::android::internal::ToString(criterionRules);
    _aidl_os << ", nestedRules: " << ::android::internal::ToString(nestedRules);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioHalCapRule
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioHalCapRule::CompoundRule val) {
  switch(val) {
  case AudioHalCapRule::CompoundRule::INVALID:
    return "INVALID";
  case AudioHalCapRule::CompoundRule::ANY:
    return "ANY";
  case AudioHalCapRule::CompoundRule::ALL:
    return "ALL";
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
constexpr inline std::array<::android::media::audio::common::AudioHalCapRule::CompoundRule, 3> enum_values<::android::media::audio::common::AudioHalCapRule::CompoundRule> = {
  ::android::media::audio::common::AudioHalCapRule::CompoundRule::INVALID,
  ::android::media::audio::common::AudioHalCapRule::CompoundRule::ANY,
  ::android::media::audio::common::AudioHalCapRule::CompoundRule::ALL,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioHalCapRule::MatchingRule val) {
  switch(val) {
  case AudioHalCapRule::MatchingRule::INVALID:
    return "INVALID";
  case AudioHalCapRule::MatchingRule::IS:
    return "IS";
  case AudioHalCapRule::MatchingRule::IS_NOT:
    return "IS_NOT";
  case AudioHalCapRule::MatchingRule::INCLUDES:
    return "INCLUDES";
  case AudioHalCapRule::MatchingRule::EXCLUDES:
    return "EXCLUDES";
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
constexpr inline std::array<::android::media::audio::common::AudioHalCapRule::MatchingRule, 5> enum_values<::android::media::audio::common::AudioHalCapRule::MatchingRule> = {
  ::android::media::audio::common::AudioHalCapRule::MatchingRule::INVALID,
  ::android::media::audio::common::AudioHalCapRule::MatchingRule::IS,
  ::android::media::audio::common::AudioHalCapRule::MatchingRule::IS_NOT,
  ::android::media::audio::common::AudioHalCapRule::MatchingRule::INCLUDES,
  ::android::media::audio::common::AudioHalCapRule::MatchingRule::EXCLUDES,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
