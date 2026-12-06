/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/OpenOutputRequest.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/OpenOutputRequest.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/AudioPortFw.h>
#include <android/media/audio/common/AudioAttributes.h>
#include <android/media/audio/common/AudioConfig.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android::media {
class AudioPortFw;
}  // namespace android::media
namespace android::media::audio::common {
class AudioAttributes;
class AudioConfig;
class AudioConfigBase;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED OpenOutputRequest : public ::android::Parcelable {
public:
  int32_t module = 0;
  ::android::media::audio::common::AudioConfig halConfig;
  ::android::media::audio::common::AudioConfigBase mixerConfig;
  ::android::media::AudioPortFw device;
  int32_t flags = 0;
  ::android::media::audio::common::AudioAttributes attributes;
  int32_t mixPortHalId = 0;
  inline bool operator==(const OpenOutputRequest& _rhs) const {
    return std::tie(module, halConfig, mixerConfig, device, flags, attributes, mixPortHalId) == std::tie(_rhs.module, _rhs.halConfig, _rhs.mixerConfig, _rhs.device, _rhs.flags, _rhs.attributes, _rhs.mixPortHalId);
  }
  inline bool operator<(const OpenOutputRequest& _rhs) const {
    return std::tie(module, halConfig, mixerConfig, device, flags, attributes, mixPortHalId) < std::tie(_rhs.module, _rhs.halConfig, _rhs.mixerConfig, _rhs.device, _rhs.flags, _rhs.attributes, _rhs.mixPortHalId);
  }
  inline bool operator!=(const OpenOutputRequest& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const OpenOutputRequest& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const OpenOutputRequest& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const OpenOutputRequest& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.OpenOutputRequest");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "OpenOutputRequest{";
    _aidl_os << "module: " << ::android::internal::ToString(module);
    _aidl_os << ", halConfig: " << ::android::internal::ToString(halConfig);
    _aidl_os << ", mixerConfig: " << ::android::internal::ToString(mixerConfig);
    _aidl_os << ", device: " << ::android::internal::ToString(device);
    _aidl_os << ", flags: " << ::android::internal::ToString(flags);
    _aidl_os << ", attributes: " << ::android::internal::ToString(attributes);
    _aidl_os << ", mixPortHalId: " << ::android::internal::ToString(mixPortHalId);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class OpenOutputRequest
}  // namespace media
}  // namespace android
