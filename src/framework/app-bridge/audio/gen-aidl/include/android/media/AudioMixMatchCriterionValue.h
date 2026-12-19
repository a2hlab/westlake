/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging/android/media/AudioMixMatchCriterionValue.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/AudioMixMatchCriterionValue.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioSource.h>
#include <android/media/audio/common/AudioUsage.h>
#include <array>
#include <binder/Enums.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cassert>
#include <cstdint>
#include <string>
#include <type_traits>
#include <utility>
#include <utils/String16.h>
#include <variant>

#ifndef __BIONIC__
#define __assert2(a,b,c,d) ((void)0)
#endif

namespace android {
namespace media {
class LIBBINDER_EXPORTED AudioMixMatchCriterionValue : public ::android::Parcelable {
public:
  enum class Tag : int32_t {
    usage = 0,
    source = 1,
    uid = 2,
    userId = 3,
    audioSessionId = 4,
  };
  // Expose tag symbols for legacy code
  static const inline Tag usage = Tag::usage;
  static const inline Tag source = Tag::source;
  static const inline Tag uid = Tag::uid;
  static const inline Tag userId = Tag::userId;
  static const inline Tag audioSessionId = Tag::audioSessionId;

  template<typename _Tp>
  static constexpr bool _not_self = !std::is_same_v<std::remove_cv_t<std::remove_reference_t<_Tp>>, AudioMixMatchCriterionValue>;

  AudioMixMatchCriterionValue() : _value(std::in_place_index<static_cast<size_t>(usage)>, ::android::media::audio::common::AudioUsage(::android::media::audio::common::AudioUsage::UNKNOWN)) { }

  template <typename _Tp, typename = std::enable_if_t<
      _not_self<_Tp> &&
      std::is_constructible_v<std::variant<::android::media::audio::common::AudioUsage, ::android::media::audio::common::AudioSource, int32_t, int32_t, int32_t>, _Tp>
    >>
  // NOLINTNEXTLINE(google-explicit-constructor)
  constexpr AudioMixMatchCriterionValue(_Tp&& _arg)
      : _value(std::forward<_Tp>(_arg)) {}

  template <size_t _Np, typename... _Tp>
  constexpr explicit AudioMixMatchCriterionValue(std::in_place_index_t<_Np>, _Tp&&... _args)
      : _value(std::in_place_index<_Np>, std::forward<_Tp>(_args)...) {}

  template <Tag _tag, typename... _Tp>
  static AudioMixMatchCriterionValue make(_Tp&&... _args) {
    return AudioMixMatchCriterionValue(std::in_place_index<static_cast<size_t>(_tag)>, std::forward<_Tp>(_args)...);
  }

  template <Tag _tag, typename _Tp, typename... _Up>
  static AudioMixMatchCriterionValue make(std::initializer_list<_Tp> _il, _Up&&... _args) {
    return AudioMixMatchCriterionValue(std::in_place_index<static_cast<size_t>(_tag)>, std::move(_il), std::forward<_Up>(_args)...);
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

  inline bool operator==(const AudioMixMatchCriterionValue& _rhs) const {
    return _value == _rhs._value;
  }
  inline bool operator<(const AudioMixMatchCriterionValue& _rhs) const {
    return _value < _rhs._value;
  }
  inline bool operator!=(const AudioMixMatchCriterionValue& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioMixMatchCriterionValue& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioMixMatchCriterionValue& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioMixMatchCriterionValue& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.AudioMixMatchCriterionValue");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream os;
    os << "AudioMixMatchCriterionValue{";
    switch (getTag()) {
    case usage: os << "usage: " << ::android::internal::ToString(get<usage>()); break;
    case source: os << "source: " << ::android::internal::ToString(get<source>()); break;
    case uid: os << "uid: " << ::android::internal::ToString(get<uid>()); break;
    case userId: os << "userId: " << ::android::internal::ToString(get<userId>()); break;
    case audioSessionId: os << "audioSessionId: " << ::android::internal::ToString(get<audioSessionId>()); break;
    }
    os << "}";
    return os.str();
  }
private:
  std::variant<::android::media::audio::common::AudioUsage, ::android::media::audio::common::AudioSource, int32_t, int32_t, int32_t> _value;
};  // class AudioMixMatchCriterionValue
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(AudioMixMatchCriterionValue::Tag val) {
  switch(val) {
  case AudioMixMatchCriterionValue::Tag::usage:
    return "usage";
  case AudioMixMatchCriterionValue::Tag::source:
    return "source";
  case AudioMixMatchCriterionValue::Tag::uid:
    return "uid";
  case AudioMixMatchCriterionValue::Tag::userId:
    return "userId";
  case AudioMixMatchCriterionValue::Tag::audioSessionId:
    return "audioSessionId";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::AudioMixMatchCriterionValue::Tag, 5> enum_values<::android::media::AudioMixMatchCriterionValue::Tag> = {
  ::android::media::AudioMixMatchCriterionValue::Tag::usage,
  ::android::media::AudioMixMatchCriterionValue::Tag::source,
  ::android::media::AudioMixMatchCriterionValue::Tag::uid,
  ::android::media::AudioMixMatchCriterionValue::Tag::userId,
  ::android::media::AudioMixMatchCriterionValue::Tag::audioSessionId,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
