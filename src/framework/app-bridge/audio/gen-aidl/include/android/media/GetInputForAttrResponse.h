/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/spatializer-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/volumegroupcallback-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging/android/media/GetInputForAttrResponse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/GetInputForAttrResponse.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <android/media/audio/common/AudioSource.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android::media::audio::common {
class AudioConfigBase;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED GetInputForAttrResponse : public ::android::Parcelable {
public:
  int32_t input = 0;
  int32_t selectedDeviceId = 0;
  int32_t portId = 0;
  int32_t virtualDeviceId = 0;
  ::android::media::audio::common::AudioConfigBase config;
  ::android::media::audio::common::AudioSource source = ::android::media::audio::common::AudioSource(0);
  inline bool operator==(const GetInputForAttrResponse& _rhs) const {
    return std::tie(input, selectedDeviceId, portId, virtualDeviceId, config, source) == std::tie(_rhs.input, _rhs.selectedDeviceId, _rhs.portId, _rhs.virtualDeviceId, _rhs.config, _rhs.source);
  }
  inline bool operator<(const GetInputForAttrResponse& _rhs) const {
    return std::tie(input, selectedDeviceId, portId, virtualDeviceId, config, source) < std::tie(_rhs.input, _rhs.selectedDeviceId, _rhs.portId, _rhs.virtualDeviceId, _rhs.config, _rhs.source);
  }
  inline bool operator!=(const GetInputForAttrResponse& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const GetInputForAttrResponse& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const GetInputForAttrResponse& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const GetInputForAttrResponse& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.GetInputForAttrResponse");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "GetInputForAttrResponse{";
    _aidl_os << "input: " << ::android::internal::ToString(input);
    _aidl_os << ", selectedDeviceId: " << ::android::internal::ToString(selectedDeviceId);
    _aidl_os << ", portId: " << ::android::internal::ToString(portId);
    _aidl_os << ", virtualDeviceId: " << ::android::internal::ToString(virtualDeviceId);
    _aidl_os << ", config: " << ::android::internal::ToString(config);
    _aidl_os << ", source: " << ::android::internal::ToString(source);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class GetInputForAttrResponse
}  // namespace media
}  // namespace android
