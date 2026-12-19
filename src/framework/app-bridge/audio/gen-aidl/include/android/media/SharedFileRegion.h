/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl-cpp-source/gen/staging/android/media/SharedFileRegion.cpp.d -h out/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl-cpp-source/gen/staging -Nframeworks/av/media/libshmem/aidl frameworks/av/media/libshmem/aidl/android/media/SharedFileRegion.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <binder/Parcel.h>
#include <binder/ParcelFileDescriptor.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED SharedFileRegion : public ::android::Parcelable {
public:
  ::android::os::ParcelFileDescriptor fd;
  int64_t offset = 0L;
  int64_t size = 0L;
  bool writeable = false;
  inline bool operator==(const SharedFileRegion& _rhs) const {
    return std::tie(fd, offset, size, writeable) == std::tie(_rhs.fd, _rhs.offset, _rhs.size, _rhs.writeable);
  }
  inline bool operator<(const SharedFileRegion& _rhs) const {
    return std::tie(fd, offset, size, writeable) < std::tie(_rhs.fd, _rhs.offset, _rhs.size, _rhs.writeable);
  }
  inline bool operator!=(const SharedFileRegion& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const SharedFileRegion& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const SharedFileRegion& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const SharedFileRegion& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.SharedFileRegion");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "SharedFileRegion{";
    _aidl_os << "fd: " << ::android::internal::ToString(fd);
    _aidl_os << ", offset: " << ::android::internal::ToString(offset);
    _aidl_os << ", size: " << ::android::internal::ToString(size);
    _aidl_os << ", writeable: " << ::android::internal::ToString(writeable);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class SharedFileRegion
}  // namespace media
}  // namespace android
