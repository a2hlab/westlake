/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/OpenOutputResponse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/OpenOutputResponse.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioConfig.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android::media::audio::common {
class AudioConfig;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED OpenOutputResponse : public ::android::Parcelable {
public:
  int32_t output = 0;
  ::android::media::audio::common::AudioConfig config;
  int32_t latencyMs = 0;
  int32_t flags = 0;
  inline bool operator==(const OpenOutputResponse& _rhs) const {
    return std::tie(output, config, latencyMs, flags) == std::tie(_rhs.output, _rhs.config, _rhs.latencyMs, _rhs.flags);
  }
  inline bool operator<(const OpenOutputResponse& _rhs) const {
    return std::tie(output, config, latencyMs, flags) < std::tie(_rhs.output, _rhs.config, _rhs.latencyMs, _rhs.flags);
  }
  inline bool operator!=(const OpenOutputResponse& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const OpenOutputResponse& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const OpenOutputResponse& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const OpenOutputResponse& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.OpenOutputResponse");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "OpenOutputResponse{";
    _aidl_os << "output: " << ::android::internal::ToString(output);
    _aidl_os << ", config: " << ::android::internal::ToString(config);
    _aidl_os << ", latencyMs: " << ::android::internal::ToString(latencyMs);
    _aidl_os << ", flags: " << ::android::internal::ToString(flags);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class OpenOutputResponse
}  // namespace media
}  // namespace android
