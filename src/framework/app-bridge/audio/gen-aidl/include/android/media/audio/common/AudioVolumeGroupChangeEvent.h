/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioVolumeGroupChangeEvent.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioVolumeGroupChangeEvent.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <cstdint>
#include <tuple>
#include <utils/String16.h>

namespace android {
namespace media {
namespace audio {
namespace common {
class LIBBINDER_EXPORTED AudioVolumeGroupChangeEvent : public ::android::Parcelable {
public:
  int32_t groupId = 0;
  int32_t volumeIndex = 0;
  bool muted = false;
  int32_t flags = 0;
  inline bool operator==(const AudioVolumeGroupChangeEvent& _rhs) const {
    return std::tie(groupId, volumeIndex, muted, flags) == std::tie(_rhs.groupId, _rhs.volumeIndex, _rhs.muted, _rhs.flags);
  }
  inline bool operator<(const AudioVolumeGroupChangeEvent& _rhs) const {
    return std::tie(groupId, volumeIndex, muted, flags) < std::tie(_rhs.groupId, _rhs.volumeIndex, _rhs.muted, _rhs.flags);
  }
  inline bool operator!=(const AudioVolumeGroupChangeEvent& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const AudioVolumeGroupChangeEvent& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const AudioVolumeGroupChangeEvent& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const AudioVolumeGroupChangeEvent& _rhs) const {
    return !(_rhs < *this);
  }

  enum : int32_t { VOLUME_FLAG_SHOW_UI = 1 };
  enum : int32_t { VOLUME_FLAG_ALLOW_RINGER_MODES = 2 };
  enum : int32_t { VOLUME_FLAG_PLAY_SOUND = 4 };
  enum : int32_t { VOLUME_FLAG_REMOVE_SOUND_AND_VIBRATE = 8 };
  enum : int32_t { VOLUME_FLAG_VIBRATE = 16 };
  enum : int32_t { VOLUME_FLAG_FIXED_VOLUME = 32 };
  enum : int32_t { VOLUME_FLAG_BLUETOOTH_ABS_VOLUME = 64 };
  enum : int32_t { VOLUME_FLAG_SHOW_SILENT_HINT = 128 };
  enum : int32_t { VOLUME_FLAG_HDMI_SYSTEM_AUDIO_VOLUME = 256 };
  enum : int32_t { VOLUME_FLAG_ACTIVE_MEDIA_ONLY = 512 };
  enum : int32_t { VOLUME_FLAG_SHOW_UI_WARNINGS = 1024 };
  enum : int32_t { VOLUME_FLAG_SHOW_VIBRATE_HINT = 2048 };
  enum : int32_t { VOLUME_FLAG_FROM_KEY = 4096 };
  enum : int32_t { VOLUME_FLAG_ABSOLUTE_VOLUME = 8192 };
  ::android::Parcelable::Stability getStability() const override { return ::android::Parcelable::Stability::STABILITY_VINTF; }
  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.media.audio.common.AudioVolumeGroupChangeEvent");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "AudioVolumeGroupChangeEvent{";
    _aidl_os << "groupId: " << ::android::internal::ToString(groupId);
    _aidl_os << ", volumeIndex: " << ::android::internal::ToString(volumeIndex);
    _aidl_os << ", muted: " << ::android::internal::ToString(muted);
    _aidl_os << ", flags: " << ::android::internal::ToString(flags);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class AudioVolumeGroupChangeEvent
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
