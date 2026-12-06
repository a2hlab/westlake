/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/OpenMmapRequest.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/OpenMmapRequest.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/AudioClient.h>
#include <android/media/IMmapStreamCallback.h>
#include <android/media/audio/common/AudioAttributes.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <android/media/audio/common/AudioOffloadInfo.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android::media {
class AudioClient;
class IMmapStreamCallback;
}  // namespace android::media
namespace android::media::audio::common {
class AudioAttributes;
class AudioConfigBase;
class AudioOffloadInfo;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED OpenMmapRequest : public ::android::Parcelable {
public:
  bool isOutput = false;
  ::android::media::audio::common::AudioAttributes attr;
  ::android::media::audio::common::AudioConfigBase config;
  ::android::media::AudioClient client;
  ::std::vector<int32_t> deviceIds;
  int32_t sessionId = 0;
  ::android::sp<::android::media::IMmapStreamCallback> callback;
  ::android::media::audio::common::AudioOffloadInfo offloadInfo;
  inline bool operator==(const OpenMmapRequest& _rhs) const {
    return std::tie(isOutput, attr, config, client, deviceIds, sessionId, callback, offloadInfo) == std::tie(_rhs.isOutput, _rhs.attr, _rhs.config, _rhs.client, _rhs.deviceIds, _rhs.sessionId, _rhs.callback, _rhs.offloadInfo);
  }
  inline bool operator<(const OpenMmapRequest& _rhs) const {
    return std::tie(isOutput, attr, config, client, deviceIds, sessionId, callback, offloadInfo) < std::tie(_rhs.isOutput, _rhs.attr, _rhs.config, _rhs.client, _rhs.deviceIds, _rhs.sessionId, _rhs.callback, _rhs.offloadInfo);
  }
  inline bool operator!=(const OpenMmapRequest& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const OpenMmapRequest& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const OpenMmapRequest& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const OpenMmapRequest& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.OpenMmapRequest");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "OpenMmapRequest{";
    _aidl_os << "isOutput: " << ::android::internal::ToString(isOutput);
    _aidl_os << ", attr: " << ::android::internal::ToString(attr);
    _aidl_os << ", config: " << ::android::internal::ToString(config);
    _aidl_os << ", client: " << ::android::internal::ToString(client);
    _aidl_os << ", deviceIds: " << ::android::internal::ToString(deviceIds);
    _aidl_os << ", sessionId: " << ::android::internal::ToString(sessionId);
    _aidl_os << ", callback: " << ::android::internal::ToString(callback);
    _aidl_os << ", offloadInfo: " << ::android::internal::ToString(offloadInfo);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class OpenMmapRequest
}  // namespace media
}  // namespace android
