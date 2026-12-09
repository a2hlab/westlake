/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=ndk -Weverything -Wno-missing-permission-annotation -t --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging/android/media/ClientConfigParcel.cpp.d -h out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging -Nframeworks/av/services/mediaresourcemanager/aidl frameworks/av/services/mediaresourcemanager/aidl/android/media/ClientConfigParcel.aidl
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
#include <aidl/android/media/ClientInfoParcel.h>
#include <aidl/android/media/MediaResourceSubType.h>
#ifdef BINDER_STABILITY_SUPPORT
#include <android/binder_stability.h>
#endif  // BINDER_STABILITY_SUPPORT

namespace aidl::android::media {
class ClientInfoParcel;
}  // namespace aidl::android::media
namespace aidl {
namespace android {
namespace media {
class ClientConfigParcel {
public:
  typedef std::false_type fixed_size;
  static const char* descriptor;

  ::aidl::android::media::ClientInfoParcel clientInfo;
  ::aidl::android::media::MediaResourceSubType codecType = ::aidl::android::media::MediaResourceSubType::kUnspecifiedSubType;
  bool isEncoder = false;
  int32_t width = 0;
  int32_t height = 0;
  int64_t timeStamp = 0L;
  int64_t id = 0L;

  binder_status_t readFromParcel(const AParcel* parcel);
  binder_status_t writeToParcel(AParcel* parcel) const;

  inline bool operator==(const ClientConfigParcel& _rhs) const {
    return std::tie(clientInfo, codecType, isEncoder, width, height, timeStamp, id) == std::tie(_rhs.clientInfo, _rhs.codecType, _rhs.isEncoder, _rhs.width, _rhs.height, _rhs.timeStamp, _rhs.id);
  }
  inline bool operator<(const ClientConfigParcel& _rhs) const {
    return std::tie(clientInfo, codecType, isEncoder, width, height, timeStamp, id) < std::tie(_rhs.clientInfo, _rhs.codecType, _rhs.isEncoder, _rhs.width, _rhs.height, _rhs.timeStamp, _rhs.id);
  }
  inline bool operator!=(const ClientConfigParcel& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const ClientConfigParcel& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const ClientConfigParcel& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const ClientConfigParcel& _rhs) const {
    return !(_rhs < *this);
  }

  static const ::ndk::parcelable_stability_t _aidl_stability = ::ndk::STABILITY_LOCAL;
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "ClientConfigParcel{";
    _aidl_os << "clientInfo: " << ::android::internal::ToString(clientInfo);
    _aidl_os << ", codecType: " << ::android::internal::ToString(codecType);
    _aidl_os << ", isEncoder: " << ::android::internal::ToString(isEncoder);
    _aidl_os << ", width: " << ::android::internal::ToString(width);
    _aidl_os << ", height: " << ::android::internal::ToString(height);
    _aidl_os << ", timeStamp: " << ::android::internal::ToString(timeStamp);
    _aidl_os << ", id: " << ::android::internal::ToString(id);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};
}  // namespace media
}  // namespace android
}  // namespace aidl
