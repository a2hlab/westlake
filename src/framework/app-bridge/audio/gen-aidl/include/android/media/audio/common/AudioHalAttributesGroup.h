/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioHalAttributesGroup.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioHalAttributesGroup.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioAttributes.h>
#include <android/media/audio/common/AudioStreamType.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <string>
#include <tuple>
#include <utils/String16.h>
#include <vector>

namespace android::media::audio::common {
class AudioAttributes;
}  // namespace android::media::audio::common
namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioHalAttributesGroup : public ::android::Parcelable {
public:
  ::android::media::audio::common::AudioStreamType streamType = ::android::media::audio::common::AudioStreamType::INVALID;
  ::std::string volumeGroupName;
  ::std::vector<::android::media::audio::common::AudioAttributes> attributes;
  inline bool operator==(const AudioHalAttributesGroup& _rhs) const {
    return std::tie(streamType, volumeGroupName, attributes) == std::tie(_rhs.streamType, _rhs.volumeGroupName, _rhs.attributes);
  }
  inline bool operator<(const AudioHalAttributesGroup& _rhs) const {
    return std::tie(streamType, volumeGroupName, attributes) < std::tie(_rhs.streamType, _rhs.volumeGroupName, _rhs.attributes);
  }
  inline bool operator!=(const AudioHalAttributesGroup& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioHalAttributesGroup& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioHalAttributesGroup& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioHalAttributesGroup& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioHalAttributesGroup");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioHalAttributesGroup{";
    _aidl_os << "streamType: " << ::android::internal::ToString(streamType);
    _aidl_os << ", volumeGroupName: " << ::android::internal::ToString(volumeGroupName);
    _aidl_os << ", attributes: " << ::android::internal::ToString(attributes);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioHalAttributesGroup
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
