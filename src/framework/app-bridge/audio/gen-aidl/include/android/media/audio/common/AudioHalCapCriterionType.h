/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioHalCapCriterionType.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioHalCapCriterionType.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <string>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioHalCapCriterionType : public ::android::Parcelable {
public:
  ::std::string name;
  bool isInclusive = false;
  ::std::vector<::std::string> values;
  inline bool operator==(const AudioHalCapCriterionType& _rhs) const {
    return std::tie(name, isInclusive, values) == std::tie(_rhs.name, _rhs.isInclusive, _rhs.values);
  }
  inline bool operator<(const AudioHalCapCriterionType& _rhs) const {
    return std::tie(name, isInclusive, values) < std::tie(_rhs.name, _rhs.isInclusive, _rhs.values);
  }
  inline bool operator!=(const AudioHalCapCriterionType& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioHalCapCriterionType& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioHalCapCriterionType& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioHalCapCriterionType& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalCapCriterionType");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioHalCapCriterionType{";
    _aidl_os << "name: " << ::android::internal::ToString(name);
    _aidl_os << ", isInclusive: " << ::android::internal::ToString(isInclusive);
    _aidl_os << ", values: " << ::android::internal::ToString(values);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioHalCapCriterionType
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
