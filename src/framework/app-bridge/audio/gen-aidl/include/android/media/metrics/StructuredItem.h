/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --structured --version 1 --hash notfrozen --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging/android/media/metrics/StructuredItem.cpp.d -h out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libmediametrics/mediametricsservice-aidl-V1-cpp-source/gen/staging -Nframeworks/av/media/libmediametrics/aidl frameworks/av/media/libmediametrics/aidl/android/media/metrics/StructuredItem.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/metrics/StructuredItem.h>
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

namespace android {
namespace media {
namespace metrics {
class LIBBINDER_EXPORTED StructuredItem : public ::android::Parcelable {
public:
  class LIBBINDER_EXPORTED Rate : public ::android::Parcelable {
  public:
    int64_t numerator = 0L;
    int64_t denominator = 0L;
    inline bool operator==(const Rate& _rhs) const {
      return std::tie(numerator, denominator) == std::tie(_rhs.numerator, _rhs.denominator);
    }
    inline bool operator<(const Rate& _rhs) const {
      return std::tie(numerator, denominator) < std::tie(_rhs.numerator, _rhs.denominator);
    }
    inline bool operator!=(const Rate& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const Rate& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const Rate& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const Rate& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.metrics.StructuredItem.Rate");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "Rate{";
      _aidl_os << "numerator: " << ::android::internal::ToString(numerator);
      _aidl_os << ", denominator: " << ::android::internal::ToString(denominator);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class Rate
  class LIBBINDER_EXPORTED Value : public ::android::Parcelable {
  public:
    enum class Tag : int32_t {
      mInt32 = 0,
      mInt64 = 1,
      mDouble = 2,
      mString = 3,
      mRate = 4,
    };
    // Expose tag symbols for legacy code
    static const inline Tag mInt32 = Tag::mInt32;
    static const inline Tag mInt64 = Tag::mInt64;
    static const inline Tag mDouble = Tag::mDouble;
    static const inline Tag mString = Tag::mString;
    static const inline Tag mRate = Tag::mRate;

    template<typename _Tp>
    static constexpr bool _not_self = !std::is_same_v<std::remove_cv_t<std::remove_reference_t<_Tp>>, Value>;

    Value() : _value(std::in_place_index<static_cast<size_t>(mInt32)>, int32_t(0)) { }

    template <typename _Tp, typename = std::enable_if_t<
        _not_self<_Tp> &&
        std::is_constructible_v<std::variant<int32_t, int64_t, double, ::std::string, ::android::media::metrics::StructuredItem::Rate>, _Tp>
      >>
    // NOLINTNEXTLINE(google-explicit-constructor)
    constexpr Value(_Tp&& _arg)
        : _value(std::forward<_Tp>(_arg)) {}

    template <size_t _Np, typename... _Tp>
    constexpr explicit Value(std::in_place_index_t<_Np>, _Tp&&... _args)
        : _value(std::in_place_index<_Np>, std::forward<_Tp>(_args)...) {}

    template <Tag _tag, typename... _Tp>
    static Value make(_Tp&&... _args) {
      return Value(std::in_place_index<static_cast<size_t>(_tag)>, std::forward<_Tp>(_args)...);
    }

    template <Tag _tag, typename _Tp, typename... _Up>
    static Value make(std::initializer_list<_Tp> _il, _Up&&... _args) {
      return Value(std::in_place_index<static_cast<size_t>(_tag)>, std::move(_il), std::forward<_Up>(_args)...);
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

    inline bool operator==(const Value& _rhs) const {
      return _value == _rhs._value;
    }
    inline bool operator<(const Value& _rhs) const {
      return _value < _rhs._value;
    }
    inline bool operator!=(const Value& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const Value& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const Value& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const Value& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.metrics.StructuredItem.Value");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream os;
      os << "Value{";
      switch (getTag()) {
      case mInt32: os << "mInt32: " << ::android::internal::ToString(get<mInt32>()); break;
      case mInt64: os << "mInt64: " << ::android::internal::ToString(get<mInt64>()); break;
      case mDouble: os << "mDouble: " << ::android::internal::ToString(get<mDouble>()); break;
      case mString: os << "mString: " << ::android::internal::ToString(get<mString>()); break;
      case mRate: os << "mRate: " << ::android::internal::ToString(get<mRate>()); break;
      }
      os << "}";
      return os.str();
    }
  private:
    std::variant<int32_t, int64_t, double, ::std::string, ::android::media::metrics::StructuredItem::Rate> _value;
  };  // class Value
  class LIBBINDER_EXPORTED Property : public ::android::Parcelable {
  public:
    ::std::string mName;
    ::android::media::metrics::StructuredItem::Value mValue;
    inline bool operator==(const Property& _rhs) const {
      return std::tie(mName, mValue) == std::tie(_rhs.mName, _rhs.mValue);
    }
    inline bool operator<(const Property& _rhs) const {
      return std::tie(mName, mValue) < std::tie(_rhs.mName, _rhs.mValue);
    }
    inline bool operator!=(const Property& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const Property& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const Property& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const Property& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.metrics.StructuredItem.Property");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "Property{";
      _aidl_os << "mName: " << ::android::internal::ToString(mName);
      _aidl_os << ", mValue: " << ::android::internal::ToString(mValue);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class Property
  ::std::string key;
  int32_t debugPid = 0;
  int32_t uid = 0;
  int64_t timestampNs = 0L;
  ::std::vector<::android::media::metrics::StructuredItem::Property> properties;
  inline bool operator==(const StructuredItem& _rhs) const {
    return std::tie(key, debugPid, uid, timestampNs, properties) == std::tie(_rhs.key, _rhs.debugPid, _rhs.uid, _rhs.timestampNs, _rhs.properties);
  }
  inline bool operator<(const StructuredItem& _rhs) const {
    return std::tie(key, debugPid, uid, timestampNs, properties) < std::tie(_rhs.key, _rhs.debugPid, _rhs.uid, _rhs.timestampNs, _rhs.properties);
  }
  inline bool operator!=(const StructuredItem& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const StructuredItem& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const StructuredItem& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const StructuredItem& _rhs) const {
    return !(_rhs < *this);
  }

  static const ::std::string& KEY_AUDIOPOLICY();
  static const ::std::string& KEY_AUDIORECORD();
  static const ::std::string& KEY_AUDIOTHREAD();
  static const ::std::string& KEY_AUDIOTRACK();
  static const ::std::string& KEY_CODEC();
  static const ::std::string& KEY_DRMMANAGER();
  static const ::std::string& KEY_EXTRACTOR();
  static const ::std::string& KEY_MEDIADRM();
  static const ::std::string& KEY_MEDIADRM_CREATED();
  static const ::std::string& KEY_MEDIADRM_ERRORED();
  static const ::std::string& KEY_MEDIADRM_SESSION();
  static const ::std::string& KEY_MEDIAPARSER();
  static const ::std::string& KEY_NUPLAYER();
  static const ::std::string& KEY_NUPLAYER2();
  static const ::std::string& KEY_RECORDER();
  static const ::std::string& KEY_VIDEO_FREEZE_EVENT();
  static const ::std::string& KEY_VIDEO_JUDDER_EVENT();
  static const ::std::string& KEY_AUDIO_PREFIX();
  static const ::std::string& KEY_MEDIADRM_VENDOR_PREFIX();
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.metrics.StructuredItem");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "StructuredItem{";
    _aidl_os << "key: " << ::android::internal::ToString(key);
    _aidl_os << ", debugPid: " << ::android::internal::ToString(debugPid);
    _aidl_os << ", uid: " << ::android::internal::ToString(uid);
    _aidl_os << ", timestampNs: " << ::android::internal::ToString(timestampNs);
    _aidl_os << ", properties: " << ::android::internal::ToString(properties);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class StructuredItem
}  // namespace metrics
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace metrics {
[[nodiscard]] static inline std::string toString(StructuredItem::Value::Tag val) {
  switch(val) {
  case StructuredItem::Value::Tag::mInt32:
    return "mInt32";
  case StructuredItem::Value::Tag::mInt64:
    return "mInt64";
  case StructuredItem::Value::Tag::mDouble:
    return "mDouble";
  case StructuredItem::Value::Tag::mString:
    return "mString";
  case StructuredItem::Value::Tag::mRate:
    return "mRate";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace metrics
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::metrics::StructuredItem::Value::Tag, 5> enum_values<::android::media::metrics::StructuredItem::Value::Tag> = {
  ::android::media::metrics::StructuredItem::Value::Tag::mInt32,
  ::android::media::metrics::StructuredItem::Value::Tag::mInt64,
  ::android::media::metrics::StructuredItem::Value::Tag::mDouble,
  ::android::media::metrics::StructuredItem::Value::Tag::mString,
  ::android::media::metrics::StructuredItem::Value::Tag::mRate,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
