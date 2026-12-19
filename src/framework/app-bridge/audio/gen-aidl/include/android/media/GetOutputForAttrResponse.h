/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging/android/media/GetOutputForAttrResponse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/GetOutputForAttrResponse.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioAttributes.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <android/media/audio/common/AudioStreamType.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android::media::audio::common {
class AudioAttributes;
class AudioConfigBase;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED GetOutputForAttrResponse : public ::android::Parcelable {
public:
  int32_t output = 0;
  ::android::media::audio::common::AudioStreamType stream = ::android::media::audio::common::AudioStreamType(0);
  ::std::vector<int32_t> selectedDeviceIds;
  int32_t portId = 0;
  ::std::vector<int32_t> secondaryOutputs;
  bool isSpatialized = false;
  ::android::media::audio::common::AudioConfigBase configBase;
  bool isBitPerfect = false;
  ::android::media::audio::common::AudioAttributes attr;
  inline bool operator==(const GetOutputForAttrResponse& _rhs) const {
    return std::tie(output, stream, selectedDeviceIds, portId, secondaryOutputs, isSpatialized, configBase, isBitPerfect, attr) == std::tie(_rhs.output, _rhs.stream, _rhs.selectedDeviceIds, _rhs.portId, _rhs.secondaryOutputs, _rhs.isSpatialized, _rhs.configBase, _rhs.isBitPerfect, _rhs.attr);
  }
  inline bool operator<(const GetOutputForAttrResponse& _rhs) const {
    return std::tie(output, stream, selectedDeviceIds, portId, secondaryOutputs, isSpatialized, configBase, isBitPerfect, attr) < std::tie(_rhs.output, _rhs.stream, _rhs.selectedDeviceIds, _rhs.portId, _rhs.secondaryOutputs, _rhs.isSpatialized, _rhs.configBase, _rhs.isBitPerfect, _rhs.attr);
  }
  inline bool operator!=(const GetOutputForAttrResponse& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const GetOutputForAttrResponse& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const GetOutputForAttrResponse& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const GetOutputForAttrResponse& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.GetOutputForAttrResponse");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "GetOutputForAttrResponse{";
    _aidl_os << "output: " << ::android::internal::ToString(output);
    _aidl_os << ", stream: " << ::android::internal::ToString(stream);
    _aidl_os << ", selectedDeviceIds: " << ::android::internal::ToString(selectedDeviceIds);
    _aidl_os << ", portId: " << ::android::internal::ToString(portId);
    _aidl_os << ", secondaryOutputs: " << ::android::internal::ToString(secondaryOutputs);
    _aidl_os << ", isSpatialized: " << ::android::internal::ToString(isSpatialized);
    _aidl_os << ", configBase: " << ::android::internal::ToString(configBase);
    _aidl_os << ", isBitPerfect: " << ::android::internal::ToString(isBitPerfect);
    _aidl_os << ", attr: " << ::android::internal::ToString(attr);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class GetOutputForAttrResponse
}  // namespace media
}  // namespace android
