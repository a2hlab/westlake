/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioHalCapCriterionV2.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioHalCapCriterionV2.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioDeviceAddress.h>
#include <android/media/audio/common/AudioDeviceDescription.h>
#include <android/media/audio/common/AudioHalCapCriterionV2.h>
#include <android/media/audio/common/AudioMode.h>
#include <android/media/audio/common/AudioPolicyForceUse.h>
#include <array>
#include <binder/Enums.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cassert>
#include <cstdint>
#include <string>
#include <tuple>
#include <type_traits>
#include <utility>
#include <utils/String16.h>
#include <variant>
#include <vector>

#ifndef __BIONIC__
#define __assert2(a,b,c,d) ((void)0)
#endif

namespace android::media::audio::common {
class AudioDeviceDescription;
}  // namespace android::media::audio::common
namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioHalCapCriterionV2 : public ::android::Parcelable {
public:
  enum class LogicalDisjunction : int8_t {
    EXCLUSIVE = 0,
    INCLUSIVE = 1,
  };
  class LIBBINDER_EXPORTED ForceConfigForUse : public ::android::Parcelable {
  public:
    ::std::vector<::android::media::audio::common::AudioPolicyForceUse> values;
    ::android::media::audio::common::AudioPolicyForceUse defaultValue;
    ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction logic = ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction::EXCLUSIVE;
    inline bool operator==(const ForceConfigForUse& _rhs) const {
      return std::tie(values, defaultValue, logic) == std::tie(_rhs.values, _rhs.defaultValue, _rhs.logic);
    }
    inline bool operator<(const ForceConfigForUse& _rhs) const {
      return std::tie(values, defaultValue, logic) < std::tie(_rhs.values, _rhs.defaultValue, _rhs.logic);
    }
    inline bool operator!=(const ForceConfigForUse& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const ForceConfigForUse& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const ForceConfigForUse& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const ForceConfigForUse& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalCapCriterionV2.ForceConfigForUse");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "ForceConfigForUse{";
      _aidl_os << "values: " << ::android::internal::ToString(values);
      _aidl_os << ", defaultValue: " << ::android::internal::ToString(defaultValue);
      _aidl_os << ", logic: " << ::android::internal::ToString(logic);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class ForceConfigForUse
  class LIBBINDER_EXPORTED TelephonyMode : public ::android::Parcelable {
  public:
    ::std::vector<::android::media::audio::common::AudioMode> values;
    ::android::media::audio::common::AudioMode defaultValue = ::android::media::audio::common::AudioMode::NORMAL;
    ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction logic = ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction::EXCLUSIVE;
    inline bool operator==(const TelephonyMode& _rhs) const {
      return std::tie(values, defaultValue, logic) == std::tie(_rhs.values, _rhs.defaultValue, _rhs.logic);
    }
    inline bool operator<(const TelephonyMode& _rhs) const {
      return std::tie(values, defaultValue, logic) < std::tie(_rhs.values, _rhs.defaultValue, _rhs.logic);
    }
    inline bool operator!=(const TelephonyMode& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const TelephonyMode& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const TelephonyMode& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const TelephonyMode& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalCapCriterionV2.TelephonyMode");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "TelephonyMode{";
      _aidl_os << "values: " << ::android::internal::ToString(values);
      _aidl_os << ", defaultValue: " << ::android::internal::ToString(defaultValue);
      _aidl_os << ", logic: " << ::android::internal::ToString(logic);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class TelephonyMode
  class LIBBINDER_EXPORTED AvailableDevices : public ::android::Parcelable {
  public:
    ::std::vector<::android::media::audio::common::AudioDeviceDescription> values;
    ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction logic = ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction::INCLUSIVE;
    inline bool operator==(const AvailableDevices& _rhs) const {
      return std::tie(values, logic) == std::tie(_rhs.values, _rhs.logic);
    }
    inline bool operator<(const AvailableDevices& _rhs) const {
      return std::tie(values, logic) < std::tie(_rhs.values, _rhs.logic);
    }
    inline bool operator!=(const AvailableDevices& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const AvailableDevices& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const AvailableDevices& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const AvailableDevices& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalCapCriterionV2.AvailableDevices");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "AvailableDevices{";
      _aidl_os << "values: " << ::android::internal::ToString(values);
      _aidl_os << ", logic: " << ::android::internal::ToString(logic);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class AvailableDevices
  class LIBBINDER_EXPORTED AvailableDevicesAddresses : public ::android::Parcelable {
  public:
    ::std::vector<::android::media::audio::common::AudioDeviceAddress> values;
    ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction logic = ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction::INCLUSIVE;
    inline bool operator==(const AvailableDevicesAddresses& _rhs) const {
      return std::tie(values, logic) == std::tie(_rhs.values, _rhs.logic);
    }
    inline bool operator<(const AvailableDevicesAddresses& _rhs) const {
      return std::tie(values, logic) < std::tie(_rhs.values, _rhs.logic);
    }
    inline bool operator!=(const AvailableDevicesAddresses& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const AvailableDevicesAddresses& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const AvailableDevicesAddresses& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const AvailableDevicesAddresses& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalCapCriterionV2.AvailableDevicesAddresses");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "AvailableDevicesAddresses{";
      _aidl_os << "values: " << ::android::internal::ToString(values);
      _aidl_os << ", logic: " << ::android::internal::ToString(logic);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class AvailableDevicesAddresses
  enum class Tag : int32_t {
    availableInputDevices = 0,
    availableOutputDevices = 1,
    availableInputDevicesAddresses = 2,
    availableOutputDevicesAddresses = 3,
    telephonyMode = 4,
    forceConfigForUse = 5,
  };
  // Expose tag symbols for legacy code
  static const inline Tag availableInputDevices = Tag::availableInputDevices;
  static const inline Tag availableOutputDevices = Tag::availableOutputDevices;
  static const inline Tag availableInputDevicesAddresses = Tag::availableInputDevicesAddresses;
  static const inline Tag availableOutputDevicesAddresses = Tag::availableOutputDevicesAddresses;
  static const inline Tag telephonyMode = Tag::telephonyMode;
  static const inline Tag forceConfigForUse = Tag::forceConfigForUse;

  template<typename _Tp>
  static constexpr bool _not_self = !std::is_same_v<std::remove_cv_t<std::remove_reference_t<_Tp>>, AudioHalCapCriterionV2>;

  AudioHalCapCriterionV2() : _value(std::in_place_index<static_cast<size_t>(availableInputDevices)>, ::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevices()) { }

  template <typename _Tp, typename = std::enable_if_t<
      _not_self<_Tp> &&
      std::is_constructible_v<std::variant<::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevices, ::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevices, ::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevicesAddresses, ::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevicesAddresses, ::android::media::audio::common::AudioHalCapCriterionV2::TelephonyMode, ::android::media::audio::common::AudioHalCapCriterionV2::ForceConfigForUse>, _Tp>
    >>
  // NOLINTNEXTLINE(google-explicit-constructor)
  constexpr AudioHalCapCriterionV2(_Tp&& _arg)
      : _value(std::forward<_Tp>(_arg)) {}

  template <size_t _Np, typename... _Tp>
  constexpr explicit AudioHalCapCriterionV2(std::in_place_index_t<_Np>, _Tp&&... _args)
      : _value(std::in_place_index<_Np>, std::forward<_Tp>(_args)...) {}

  template <Tag _tag, typename... _Tp>
  static AudioHalCapCriterionV2 make(_Tp&&... _args) {
    return AudioHalCapCriterionV2(std::in_place_index<static_cast<size_t>(_tag)>, std::forward<_Tp>(_args)...);
  }

  template <Tag _tag, typename _Tp, typename... _Up>
  static AudioHalCapCriterionV2 make(std::initializer_list<_Tp> _il, _Up&&... _args) {
    return AudioHalCapCriterionV2(std::in_place_index<static_cast<size_t>(_tag)>, std::move(_il), std::forward<_Up>(_args)...);
  }

  Tag getTag() const {
    return static_cast<Tag>(_value.index());
  }

  template <Tag _tag>
  const auto& get() const {
    if (getTag() != _tag) { __assert2(__FILE__, __LINE__, __PRETTY_FUNCTION__, "bad access: a wrong tag"); }
    return std::get<static_cast<size_t>(_tag)>(_value);
  }

  template <Tag _tag>
  auto& get() {
    if (getTag() != _tag) { __assert2(__FILE__, __LINE__, __PRETTY_FUNCTION__, "bad access: a wrong tag"); }
    return std::get<static_cast<size_t>(_tag)>(_value);
  }

  template <Tag _tag, typename... _Tp>
  void set(_Tp&&... _args) {
    _value.emplace<static_cast<size_t>(_tag)>(std::forward<_Tp>(_args)...);
  }

  inline bool operator==(const AudioHalCapCriterionV2& _rhs) const {
    return _value == _rhs._value;
  }
  inline bool operator<(const AudioHalCapCriterionV2& _rhs) const {
    return _value < _rhs._value;
  }
  inline bool operator!=(const AudioHalCapCriterionV2& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioHalCapCriterionV2& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioHalCapCriterionV2& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioHalCapCriterionV2& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalCapCriterionV2");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream os;
    os << "AudioHalCapCriterionV2{";
    switch (getTag()) {
    case availableInputDevices: os << "availableInputDevices: " << ::android::internal::ToString(get<availableInputDevices>()); break;
    case availableOutputDevices: os << "availableOutputDevices: " << ::android::internal::ToString(get<availableOutputDevices>()); break;
    case availableInputDevicesAddresses: os << "availableInputDevicesAddresses: " << ::android::internal::ToString(get<availableInputDevicesAddresses>()); break;
    case availableOutputDevicesAddresses: os << "availableOutputDevicesAddresses: " << ::android::internal::ToString(get<availableOutputDevicesAddresses>()); break;
    case telephonyMode: os << "telephonyMode: " << ::android::internal::ToString(get<telephonyMode>()); break;
    case forceConfigForUse: os << "forceConfigForUse: " << ::android::internal::ToString(get<forceConfigForUse>()); break;
    }
    os << "}";
    return os.str();
  }
private:
  std::variant<::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevices, ::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevices, ::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevicesAddresses, ::android::media::audio::common::AudioHalCapCriterionV2::AvailableDevicesAddresses, ::android::media::audio::common::AudioHalCapCriterionV2::TelephonyMode, ::android::media::audio::common::AudioHalCapCriterionV2::ForceConfigForUse> _value;
};  // class AudioHalCapCriterionV2
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioHalCapCriterionV2::LogicalDisjunction val) {
  switch(val) {
  case AudioHalCapCriterionV2::LogicalDisjunction::EXCLUSIVE:
    return "EXCLUSIVE";
  case AudioHalCapCriterionV2::LogicalDisjunction::INCLUSIVE:
    return "INCLUSIVE";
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
constexpr inline std::array<::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction, 2> enum_values<::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction> = {
  ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction::EXCLUSIVE,
  ::android::media::audio::common::AudioHalCapCriterionV2::LogicalDisjunction::INCLUSIVE,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioHalCapCriterionV2::Tag val) {
  switch(val) {
  case AudioHalCapCriterionV2::Tag::availableInputDevices:
    return "availableInputDevices";
  case AudioHalCapCriterionV2::Tag::availableOutputDevices:
    return "availableOutputDevices";
  case AudioHalCapCriterionV2::Tag::availableInputDevicesAddresses:
    return "availableInputDevicesAddresses";
  case AudioHalCapCriterionV2::Tag::availableOutputDevicesAddresses:
    return "availableOutputDevicesAddresses";
  case AudioHalCapCriterionV2::Tag::telephonyMode:
    return "telephonyMode";
  case AudioHalCapCriterionV2::Tag::forceConfigForUse:
    return "forceConfigForUse";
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
constexpr inline std::array<::android::media::audio::common::AudioHalCapCriterionV2::Tag, 6> enum_values<::android::media::audio::common::AudioHalCapCriterionV2::Tag> = {
  ::android::media::audio::common::AudioHalCapCriterionV2::Tag::availableInputDevices,
  ::android::media::audio::common::AudioHalCapCriterionV2::Tag::availableOutputDevices,
  ::android::media::audio::common::AudioHalCapCriterionV2::Tag::availableInputDevicesAddresses,
  ::android::media::audio::common::AudioHalCapCriterionV2::Tag::availableOutputDevicesAddresses,
  ::android::media::audio::common::AudioHalCapCriterionV2::Tag::telephonyMode,
  ::android::media::audio::common::AudioHalCapCriterionV2::Tag::forceConfigForUse,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
