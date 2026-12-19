/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=ndk -Weverything -Wno-missing-permission-annotation -t --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging/android/media/MediaResourcePolicyParcel.cpp.d -h out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging -Nframeworks/av/services/mediaresourcemanager/aidl frameworks/av/services/mediaresourcemanager/aidl/android/media/MediaResourcePolicyParcel.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <vector>
#include <android/binder_interface_utils.h>
#include <android/binder_parcelable_utils.h>
#include <android/binder_to_string.h>
#ifdef BINDER_STABILITY_SUPPORT
#include <android/binder_stability.h>
#endif  // BINDER_STABILITY_SUPPORT

namespace aidl {
namespace android {
namespace media {
class MediaResourcePolicyParcel {
public:
  typedef std::false_type fixed_size;
  static const char* descriptor;

  std::string type;
  std::string value;

  binder_status_t readFromParcel(const AParcel* parcel);
  binder_status_t writeToParcel(AParcel* parcel) const;

  inline bool operator==(const MediaResourcePolicyParcel& _rhs) const {
    return std::tie(type, value) == std::tie(_rhs.type, _rhs.value);
  }
  inline bool operator<(const MediaResourcePolicyParcel& _rhs) const {
    return std::tie(type, value) < std::tie(_rhs.type, _rhs.value);
  }
  inline bool operator!=(const MediaResourcePolicyParcel& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const MediaResourcePolicyParcel& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const MediaResourcePolicyParcel& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const MediaResourcePolicyParcel& _rhs) const {
    return !(_rhs < *this);
  }

  static const ::ndk::parcelable_stability_t _aidl_stability = ::ndk::STABILITY_LOCAL;
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "MediaResourcePolicyParcel{";
    _aidl_os << "type: " << ::android::internal::ToString(type);
    _aidl_os << ", value: " << ::android::internal::ToString(value);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};
}  // namespace media
}  // namespace android
}  // namespace aidl
