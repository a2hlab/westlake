/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging/android/media/GetSpatializerResponse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/GetSpatializerResponse.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/ISpatializer.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <optional>
#include <tuple>
#include <utils/String16.h>

namespace android::media {
class ISpatializer;
}  // namespace android::media
namespace android {
namespace media {
class LIBBINDER_EXPORTED GetSpatializerResponse : public ::android::Parcelable {
public:
  ::android::sp<::android::media::ISpatializer> spatializer;
  inline bool operator==(const GetSpatializerResponse& _rhs) const {
    return std::tie(spatializer) == std::tie(_rhs.spatializer);
  }
  inline bool operator<(const GetSpatializerResponse& _rhs) const {
    return std::tie(spatializer) < std::tie(_rhs.spatializer);
  }
  inline bool operator!=(const GetSpatializerResponse& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const GetSpatializerResponse& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const GetSpatializerResponse& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const GetSpatializerResponse& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.GetSpatializerResponse");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "GetSpatializerResponse{";
    _aidl_os << "spatializer: " << ::android::internal::ToString(spatializer);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class GetSpatializerResponse
}  // namespace media
}  // namespace android
