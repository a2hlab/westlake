/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging/android/media/AudioMix.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/AudioMix.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/AudioMixMatchCriterion.h>
#include <android/media/AudioMixType.h>
#include <android/media/audio/common/AudioConfig.h>
#include <android/media/audio/common/AudioDevice.h>
#include <binder/IBinder.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android::media {
class AudioMixMatchCriterion;
}  // namespace android::media
namespace android::media::audio::common {
class AudioConfig;
class AudioDevice;
}  // namespace android::media::audio::common
namespace android {
namespace media {
class LIBBINDER_EXPORTED AudioMix : public ::android::Parcelable {
public:
  ::std::vector<::android::media::AudioMixMatchCriterion> criteria;
  ::android::media::AudioMixType mixType = ::android::media::AudioMixType(0);
  ::android::media::audio::common::AudioConfig format;
  int32_t routeFlags = 0;
  ::android::media::audio::common::AudioDevice device;
  int32_t cbFlags = 0;
  bool allowPrivilegedMediaPlaybackCapture = false;
  bool voiceCommunicationCaptureAllowed = false;
  ::android::sp<::android::IBinder> mToken;
  int32_t mVirtualDeviceId = 0;
  bool mIsPersistent = false;
  inline bool operator==(const AudioMix& _rhs) const {
    return std::tie(criteria, mixType, format, routeFlags, device, cbFlags, allowPrivilegedMediaPlaybackCapture, voiceCommunicationCaptureAllowed, mToken, mVirtualDeviceId, mIsPersistent) == std::tie(_rhs.criteria, _rhs.mixType, _rhs.format, _rhs.routeFlags, _rhs.device, _rhs.cbFlags, _rhs.allowPrivilegedMediaPlaybackCapture, _rhs.voiceCommunicationCaptureAllowed, _rhs.mToken, _rhs.mVirtualDeviceId, _rhs.mIsPersistent);
  }
  inline bool operator<(const AudioMix& _rhs) const {
    return std::tie(criteria, mixType, format, routeFlags, device, cbFlags, allowPrivilegedMediaPlaybackCapture, voiceCommunicationCaptureAllowed, mToken, mVirtualDeviceId, mIsPersistent) < std::tie(_rhs.criteria, _rhs.mixType, _rhs.format, _rhs.routeFlags, _rhs.device, _rhs.cbFlags, _rhs.allowPrivilegedMediaPlaybackCapture, _rhs.voiceCommunicationCaptureAllowed, _rhs.mToken, _rhs.mVirtualDeviceId, _rhs.mIsPersistent);
  }
  inline bool operator!=(const AudioMix& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioMix& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioMix& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioMix& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.AudioMix");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioMix{";
    _aidl_os << "criteria: " << ::android::internal::ToString(criteria);
    _aidl_os << ", mixType: " << ::android::internal::ToString(mixType);
    _aidl_os << ", format: " << ::android::internal::ToString(format);
    _aidl_os << ", routeFlags: " << ::android::internal::ToString(routeFlags);
    _aidl_os << ", device: " << ::android::internal::ToString(device);
    _aidl_os << ", cbFlags: " << ::android::internal::ToString(cbFlags);
    _aidl_os << ", allowPrivilegedMediaPlaybackCapture: " << ::android::internal::ToString(allowPrivilegedMediaPlaybackCapture);
    _aidl_os << ", voiceCommunicationCaptureAllowed: " << ::android::internal::ToString(voiceCommunicationCaptureAllowed);
    _aidl_os << ", mToken: " << ::android::internal::ToString(mToken);
    _aidl_os << ", mVirtualDeviceId: " << ::android::internal::ToString(mVirtualDeviceId);
    _aidl_os << ", mIsPersistent: " << ::android::internal::ToString(mIsPersistent);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioMix
}  // namespace media
}  // namespace android
