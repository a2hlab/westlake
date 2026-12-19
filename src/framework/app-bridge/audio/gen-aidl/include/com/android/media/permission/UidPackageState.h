/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/staging/com/android/media/permission/UidPackageState.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/com/android/media/permission/UidPackageState.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <com/android/media/permission/UidPackageState.h>
#include <cstdint>
#include <string>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace com {
namespace android {
namespace media {
namespace permission {
class LIBBINDER_EXPORTED UidPackageState : public ::android::Parcelable {
public:
  class LIBBINDER_EXPORTED PackageState : public ::android::Parcelable {
  public:
    ::std::string packageName;
    int32_t targetSdk = 0;
    bool isPlaybackCaptureAllowed = false;
    int32_t pccId = 0;
    inline bool operator==(const PackageState& _rhs) const {
      return std::tie(packageName, targetSdk, isPlaybackCaptureAllowed, pccId) == std::tie(_rhs.packageName, _rhs.targetSdk, _rhs.isPlaybackCaptureAllowed, _rhs.pccId);
    }
    inline bool operator<(const PackageState& _rhs) const {
      return std::tie(packageName, targetSdk, isPlaybackCaptureAllowed, pccId) < std::tie(_rhs.packageName, _rhs.targetSdk, _rhs.isPlaybackCaptureAllowed, _rhs.pccId);
    }
    inline bool operator!=(const PackageState& _rhs) const {
      return !(*this == _rhs);
    }
    inline bool operator>(const PackageState& _rhs) const {
      return _rhs < *this;
    }
    inline bool operator>=(const PackageState& _rhs) const {
      return !(*this < _rhs);
    }
    inline bool operator<=(const PackageState& _rhs) const {
      return !(_rhs < *this);
    }

    ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
    ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
    static const ::android::String16& getParcelableDescriptor() {
      [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"com.android.media.permission.UidPackageState.PackageState");
      return DESCRIPTOR;
    }
    inline std::string toString() const {
      std::ostringstream _aidl_os;
      _aidl_os << "PackageState{";
      _aidl_os << "packageName: " << ::android::internal::ToString(packageName);
      _aidl_os << ", targetSdk: " << ::android::internal::ToString(targetSdk);
      _aidl_os << ", isPlaybackCaptureAllowed: " << ::android::internal::ToString(isPlaybackCaptureAllowed);
      _aidl_os << ", pccId: " << ::android::internal::ToString(pccId);
      _aidl_os << "}";
      return _aidl_os.str();
    }
  };  // class PackageState
  int32_t uid = 0;
  ::std::vector<::com::android::media::permission::UidPackageState::PackageState> packageStates;
  inline bool operator==(const UidPackageState& _rhs) const {
    return std::tie(uid, packageStates) == std::tie(_rhs.uid, _rhs.packageStates);
  }
  inline bool operator<(const UidPackageState& _rhs) const {
    return std::tie(uid, packageStates) < std::tie(_rhs.uid, _rhs.packageStates);
  }
  inline bool operator!=(const UidPackageState& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const UidPackageState& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const UidPackageState& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const UidPackageState& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"com.android.media.permission.UidPackageState");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "UidPackageState{";
    _aidl_os << "uid: " << ::android::internal::ToString(uid);
    _aidl_os << ", packageStates: " << ::android::internal::ToString(packageStates);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class UidPackageState
}  // namespace permission
}  // namespace media
}  // namespace android
}  // namespace com
