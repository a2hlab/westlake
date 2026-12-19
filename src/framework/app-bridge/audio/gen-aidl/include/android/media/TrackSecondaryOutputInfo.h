/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/staging/android/media/TrackSecondaryOutputInfo.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/TrackSecondaryOutputInfo.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android {
namespace media {
class LIBBINDER_EXPORTED TrackSecondaryOutputInfo : public ::android::Parcelable {
public:
  int32_t portId = 0;
  ::std::vector<int32_t> secondaryOutputIds;
  inline bool operator==(const TrackSecondaryOutputInfo& _rhs) const {
    return std::tie(portId, secondaryOutputIds) == std::tie(_rhs.portId, _rhs.secondaryOutputIds);
  }
  inline bool operator<(const TrackSecondaryOutputInfo& _rhs) const {
    return std::tie(portId, secondaryOutputIds) < std::tie(_rhs.portId, _rhs.secondaryOutputIds);
  }
  inline bool operator!=(const TrackSecondaryOutputInfo& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const TrackSecondaryOutputInfo& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const TrackSecondaryOutputInfo& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const TrackSecondaryOutputInfo& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.TrackSecondaryOutputInfo");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "TrackSecondaryOutputInfo{";
    _aidl_os << "portId: " << ::android::internal::ToString(portId);
    _aidl_os << ", secondaryOutputIds: " << ::android::internal::ToString(secondaryOutputIds);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class TrackSecondaryOutputInfo
}  // namespace media
}  // namespace android
