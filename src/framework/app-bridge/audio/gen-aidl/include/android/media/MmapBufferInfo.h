/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/MmapBufferInfo.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/MmapBufferInfo.aidl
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
class LIBBINDER_EXPORTED MmapBufferInfo : public ::android::Parcelable {
public:
  ::android::os::ParcelFileDescriptor sharedFd;
  int32_t bufferSizeFrames = 0;
  int32_t burstSizeFrames = 0;
  int32_t flags = 0;
  inline bool operator==(const MmapBufferInfo& _rhs) const {
    return std::tie(sharedFd, bufferSizeFrames, burstSizeFrames, flags) == std::tie(_rhs.sharedFd, _rhs.bufferSizeFrames, _rhs.burstSizeFrames, _rhs.flags);
  }
  inline bool operator<(const MmapBufferInfo& _rhs) const {
    return std::tie(sharedFd, bufferSizeFrames, burstSizeFrames, flags) < std::tie(_rhs.sharedFd, _rhs.bufferSizeFrames, _rhs.burstSizeFrames, _rhs.flags);
  }
  inline bool operator!=(const MmapBufferInfo& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const MmapBufferInfo& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const MmapBufferInfo& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const MmapBufferInfo& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.MmapBufferInfo");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "MmapBufferInfo{";
    _aidl_os << "sharedFd: " << ::android::internal::ToString(sharedFd);
    _aidl_os << ", bufferSizeFrames: " << ::android::internal::ToString(bufferSizeFrames);
    _aidl_os << ", burstSizeFrames: " << ::android::internal::ToString(burstSizeFrames);
    _aidl_os << ", flags: " << ::android::internal::ToString(flags);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class MmapBufferInfo
}  // namespace media
}  // namespace android
