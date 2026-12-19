/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioPortMixExt.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioPortMixExt.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <android/media/audio/common/AudioPortMixExtUseCase.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioPortMixExt : public ::android::Parcelable {
public:
  int32_t handle = 0;
  ::android::media::audio::common::AudioPortMixExtUseCase usecase;
  int32_t maxOpenStreamCount = 0;
  int32_t maxActiveStreamCount = 0;
  int32_t recommendedMuteDurationMs = 0;
  inline bool operator==(const AudioPortMixExt& _rhs) const {
    return std::tie(handle, usecase, maxOpenStreamCount, maxActiveStreamCount, recommendedMuteDurationMs) == std::tie(_rhs.handle, _rhs.usecase, _rhs.maxOpenStreamCount, _rhs.maxActiveStreamCount, _rhs.recommendedMuteDurationMs);
  }
  inline bool operator<(const AudioPortMixExt& _rhs) const {
    return std::tie(handle, usecase, maxOpenStreamCount, maxActiveStreamCount, recommendedMuteDurationMs) < std::tie(_rhs.handle, _rhs.usecase, _rhs.maxOpenStreamCount, _rhs.maxActiveStreamCount, _rhs.recommendedMuteDurationMs);
  }
  inline bool operator!=(const AudioPortMixExt& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioPortMixExt& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioPortMixExt& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioPortMixExt& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioPortMixExt");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioPortMixExt{";
    _aidl_os << "handle: " << ::android::internal::ToString(handle);
    _aidl_os << ", usecase: " << ::android::internal::ToString(usecase);
    _aidl_os << ", maxOpenStreamCount: " << ::android::internal::ToString(maxOpenStreamCount);
    _aidl_os << ", maxActiveStreamCount: " << ::android::internal::ToString(maxActiveStreamCount);
    _aidl_os << ", recommendedMuteDurationMs: " << ::android::internal::ToString(recommendedMuteDurationMs);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioPortMixExt
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
