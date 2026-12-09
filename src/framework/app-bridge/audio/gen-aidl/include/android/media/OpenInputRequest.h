/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/OpenInputRequest.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/OpenInputRequest.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioConfig.h>
#include <android/media/audio/common/AudioDevice.h>
#include <android/media/audio/common/AudioSource.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android::media::audio::common {
class AudioConfig;
class AudioDevice;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED OpenInputRequest : public ::android::Parcelable {
public:
  int32_t module = 0;
  int32_t input = 0;
  ::android::media::audio::common::AudioConfig config;
  ::android::media::audio::common::AudioDevice device;
  ::android::media::audio::common::AudioSource source = ::android::media::audio::common::AudioSource(0);
  int32_t flags = 0;
  int32_t mixPortHalId = 0;
  inline bool operator==(const OpenInputRequest& _rhs) const {
    return std::tie(module, input, config, device, source, flags, mixPortHalId) == std::tie(_rhs.module, _rhs.input, _rhs.config, _rhs.device, _rhs.source, _rhs.flags, _rhs.mixPortHalId);
  }
  inline bool operator<(const OpenInputRequest& _rhs) const {
    return std::tie(module, input, config, device, source, flags, mixPortHalId) < std::tie(_rhs.module, _rhs.input, _rhs.config, _rhs.device, _rhs.source, _rhs.flags, _rhs.mixPortHalId);
  }
  inline bool operator!=(const OpenInputRequest& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const OpenInputRequest& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const OpenInputRequest& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const OpenInputRequest& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.OpenInputRequest");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "OpenInputRequest{";
    _aidl_os << "module: " << ::android::internal::ToString(module);
    _aidl_os << ", input: " << ::android::internal::ToString(input);
    _aidl_os << ", config: " << ::android::internal::ToString(config);
    _aidl_os << ", device: " << ::android::internal::ToString(device);
    _aidl_os << ", source: " << ::android::internal::ToString(source);
    _aidl_os << ", flags: " << ::android::internal::ToString(flags);
    _aidl_os << ", mixPortHalId: " << ::android::internal::ToString(mixPortHalId);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class OpenInputRequest
}  // namespace media
}  // namespace android
