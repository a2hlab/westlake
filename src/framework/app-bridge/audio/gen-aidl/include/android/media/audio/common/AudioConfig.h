/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioConfig.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioConfig.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioConfigBase.h>
#include <android/media/audio/common/AudioOffloadInfo.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android::media::audio::common {
class AudioConfigBase;
class AudioOffloadInfo;
}  // namespace android::media::audio::common
namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioConfig : public ::android::Parcelable {
public:
  ::android::media::audio::common::AudioConfigBase base;
  ::android::media::audio::common::AudioOffloadInfo offloadInfo;
  int64_t frameCount = 0L;
  inline bool operator==(const AudioConfig& _rhs) const {
    return std::tie(base, offloadInfo, frameCount) == std::tie(_rhs.base, _rhs.offloadInfo, _rhs.frameCount);
  }
  inline bool operator<(const AudioConfig& _rhs) const {
    return std::tie(base, offloadInfo, frameCount) < std::tie(_rhs.base, _rhs.offloadInfo, _rhs.frameCount);
  }
  inline bool operator!=(const AudioConfig& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioConfig& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioConfig& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioConfig& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioConfig");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioConfig{";
    _aidl_os << "base: " << ::android::internal::ToString(base);
    _aidl_os << ", offloadInfo: " << ::android::internal::ToString(offloadInfo);
    _aidl_os << ", frameCount: " << ::android::internal::ToString(frameCount);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioConfig
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
