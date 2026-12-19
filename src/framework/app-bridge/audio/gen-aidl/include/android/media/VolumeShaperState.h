/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging/android/media/VolumeShaperState.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/android/media/VolumeShaperState.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <tuple>
#include <utils/String16.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED VolumeShaperState : public ::android::Parcelable {
public:
  float volume = 0.000000f;
  float xOffset = 0.000000f;
  inline bool operator==(const VolumeShaperState& _rhs) const {
    return std::tie(volume, xOffset) == std::tie(_rhs.volume, _rhs.xOffset);
  }
  inline bool operator<(const VolumeShaperState& _rhs) const {
    return std::tie(volume, xOffset) < std::tie(_rhs.volume, _rhs.xOffset);
  }
  inline bool operator!=(const VolumeShaperState& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const VolumeShaperState& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const VolumeShaperState& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const VolumeShaperState& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.VolumeShaperState");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "VolumeShaperState{";
    _aidl_os << "volume: " << ::android::internal::ToString(volume);
    _aidl_os << ", xOffset: " << ::android::internal::ToString(xOffset);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class VolumeShaperState
}  // namespace media
}  // namespace android
