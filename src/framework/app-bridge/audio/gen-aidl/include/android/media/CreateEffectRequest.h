/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/effect-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libshmem/shared-file-region-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging/android/media/CreateEffectRequest.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioflinger-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/CreateEffectRequest.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/content/AttributionSourceState.h>
#include <android/media/EffectDescriptor.h>
#include <android/media/IEffectClient.h>
#include <android/media/audio/common/AudioDevice.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <optional>
#include <tuple>
#include <utils/String16.h>

namespace android::content {
class AttributionSourceState;
}  // namespace android::content
namespace android::media {
class EffectDescriptor;
class IEffectClient;
}  // namespace android::media
namespace android::media::audio::common {
class AudioDevice;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED CreateEffectRequest : public ::android::Parcelable {
public:
  ::android::media::EffectDescriptor desc;
  ::android::sp<::android::media::IEffectClient> client;
  int32_t priority = 0;
  int32_t output = 0;
  int32_t sessionId = 0;
  ::android::media::audio::common::AudioDevice device;
  ::android::content::AttributionSourceState attributionSource;
  bool probe = false;
  bool notifyFramesProcessed = false;
  inline bool operator==(const CreateEffectRequest& _rhs) const {
    return std::tie(desc, client, priority, output, sessionId, device, attributionSource, probe, notifyFramesProcessed) == std::tie(_rhs.desc, _rhs.client, _rhs.priority, _rhs.output, _rhs.sessionId, _rhs.device, _rhs.attributionSource, _rhs.probe, _rhs.notifyFramesProcessed);
  }
  inline bool operator<(const CreateEffectRequest& _rhs) const {
    return std::tie(desc, client, priority, output, sessionId, device, attributionSource, probe, notifyFramesProcessed) < std::tie(_rhs.desc, _rhs.client, _rhs.priority, _rhs.output, _rhs.sessionId, _rhs.device, _rhs.attributionSource, _rhs.probe, _rhs.notifyFramesProcessed);
  }
  inline bool operator!=(const CreateEffectRequest& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const CreateEffectRequest& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const CreateEffectRequest& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const CreateEffectRequest& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.CreateEffectRequest");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "CreateEffectRequest{";
    _aidl_os << "desc: " << ::android::internal::ToString(desc);
    _aidl_os << ", client: " << ::android::internal::ToString(client);
    _aidl_os << ", priority: " << ::android::internal::ToString(priority);
    _aidl_os << ", output: " << ::android::internal::ToString(output);
    _aidl_os << ", sessionId: " << ::android::internal::ToString(sessionId);
    _aidl_os << ", device: " << ::android::internal::ToString(device);
    _aidl_os << ", attributionSource: " << ::android::internal::ToString(attributionSource);
    _aidl_os << ", probe: " << ::android::internal::ToString(probe);
    _aidl_os << ", notifyFramesProcessed: " << ::android::internal::ToString(notifyFramesProcessed);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class CreateEffectRequest
}  // namespace media
}  // namespace android
