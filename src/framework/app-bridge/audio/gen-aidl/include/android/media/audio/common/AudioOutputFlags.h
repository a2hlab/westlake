/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioOutputFlags.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioOutputFlags.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <array>
#include <binder/Enums.h>
#include <cstdint>
#include <string>

namespace android {
namespace media {
namespace audio {
namespace common {
enum class AudioOutputFlags : int32_t {
  DIRECT = 0,
  PRIMARY = 1,
  FAST = 2,
  DEEP_BUFFER = 3,
  COMPRESS_OFFLOAD = 4,
  NON_BLOCKING = 5,
  HW_AV_SYNC = 6,
  TTS = 7,
  RAW = 8,
  SYNC = 9,
  IEC958_NONAUDIO = 10,
  DIRECT_PCM = 11,
  MMAP_NOIRQ = 12,
  VOIP_RX = 13,
  INCALL_MUSIC = 14,
  GAPLESS_OFFLOAD = 15,
  SPATIALIZER = 16,
  ULTRASOUND = 17,
  BIT_PERFECT = 18,
};
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioOutputFlags val) {
  switch(val) {
  case AudioOutputFlags::DIRECT:
    return "DIRECT";
  case AudioOutputFlags::PRIMARY:
    return "PRIMARY";
  case AudioOutputFlags::FAST:
    return "FAST";
  case AudioOutputFlags::DEEP_BUFFER:
    return "DEEP_BUFFER";
  case AudioOutputFlags::COMPRESS_OFFLOAD:
    return "COMPRESS_OFFLOAD";
  case AudioOutputFlags::NON_BLOCKING:
    return "NON_BLOCKING";
  case AudioOutputFlags::HW_AV_SYNC:
    return "HW_AV_SYNC";
  case AudioOutputFlags::TTS:
    return "TTS";
  case AudioOutputFlags::RAW:
    return "RAW";
  case AudioOutputFlags::SYNC:
    return "SYNC";
  case AudioOutputFlags::IEC958_NONAUDIO:
    return "IEC958_NONAUDIO";
  case AudioOutputFlags::DIRECT_PCM:
    return "DIRECT_PCM";
  case AudioOutputFlags::MMAP_NOIRQ:
    return "MMAP_NOIRQ";
  case AudioOutputFlags::VOIP_RX:
    return "VOIP_RX";
  case AudioOutputFlags::INCALL_MUSIC:
    return "INCALL_MUSIC";
  case AudioOutputFlags::GAPLESS_OFFLOAD:
    return "GAPLESS_OFFLOAD";
  case AudioOutputFlags::SPATIALIZER:
    return "SPATIALIZER";
  case AudioOutputFlags::ULTRASOUND:
    return "ULTRASOUND";
  case AudioOutputFlags::BIT_PERFECT:
    return "BIT_PERFECT";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::audio::common::AudioOutputFlags, 19> enum_values<::android::media::audio::common::AudioOutputFlags> = {
  ::android::media::audio::common::AudioOutputFlags::DIRECT,
  ::android::media::audio::common::AudioOutputFlags::PRIMARY,
  ::android::media::audio::common::AudioOutputFlags::FAST,
  ::android::media::audio::common::AudioOutputFlags::DEEP_BUFFER,
  ::android::media::audio::common::AudioOutputFlags::COMPRESS_OFFLOAD,
  ::android::media::audio::common::AudioOutputFlags::NON_BLOCKING,
  ::android::media::audio::common::AudioOutputFlags::HW_AV_SYNC,
  ::android::media::audio::common::AudioOutputFlags::TTS,
  ::android::media::audio::common::AudioOutputFlags::RAW,
  ::android::media::audio::common::AudioOutputFlags::SYNC,
  ::android::media::audio::common::AudioOutputFlags::IEC958_NONAUDIO,
  ::android::media::audio::common::AudioOutputFlags::DIRECT_PCM,
  ::android::media::audio::common::AudioOutputFlags::MMAP_NOIRQ,
  ::android::media::audio::common::AudioOutputFlags::VOIP_RX,
  ::android::media::audio::common::AudioOutputFlags::INCALL_MUSIC,
  ::android::media::audio::common::AudioOutputFlags::GAPLESS_OFFLOAD,
  ::android::media::audio::common::AudioOutputFlags::SPATIALIZER,
  ::android::media::audio::common::AudioOutputFlags::ULTRASOUND,
  ::android::media::audio::common::AudioOutputFlags::BIT_PERFECT,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
