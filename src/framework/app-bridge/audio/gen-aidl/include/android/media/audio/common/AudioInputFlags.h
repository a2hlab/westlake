/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioInputFlags.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioInputFlags.aidl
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
enum class AudioInputFlags : int32_t {
  FAST = 0,
  HW_HOTWORD = 1,
  RAW = 2,
  SYNC = 3,
  MMAP_NOIRQ = 4,
  VOIP_TX = 5,
  HW_AV_SYNC = 6,
  DIRECT = 7,
  ULTRASOUND = 8,
  HOTWORD_TAP = 9,
  HW_LOOKBACK = 10,
};
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioInputFlags val) {
  switch(val) {
  case AudioInputFlags::FAST:
    return "FAST";
  case AudioInputFlags::HW_HOTWORD:
    return "HW_HOTWORD";
  case AudioInputFlags::RAW:
    return "RAW";
  case AudioInputFlags::SYNC:
    return "SYNC";
  case AudioInputFlags::MMAP_NOIRQ:
    return "MMAP_NOIRQ";
  case AudioInputFlags::VOIP_TX:
    return "VOIP_TX";
  case AudioInputFlags::HW_AV_SYNC:
    return "HW_AV_SYNC";
  case AudioInputFlags::DIRECT:
    return "DIRECT";
  case AudioInputFlags::ULTRASOUND:
    return "ULTRASOUND";
  case AudioInputFlags::HOTWORD_TAP:
    return "HOTWORD_TAP";
  case AudioInputFlags::HW_LOOKBACK:
    return "HW_LOOKBACK";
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
constexpr inline std::array<::android::media::audio::common::AudioInputFlags, 11> enum_values<::android::media::audio::common::AudioInputFlags> = {
  ::android::media::audio::common::AudioInputFlags::FAST,
  ::android::media::audio::common::AudioInputFlags::HW_HOTWORD,
  ::android::media::audio::common::AudioInputFlags::RAW,
  ::android::media::audio::common::AudioInputFlags::SYNC,
  ::android::media::audio::common::AudioInputFlags::MMAP_NOIRQ,
  ::android::media::audio::common::AudioInputFlags::VOIP_TX,
  ::android::media::audio::common::AudioInputFlags::HW_AV_SYNC,
  ::android::media::audio::common::AudioInputFlags::DIRECT,
  ::android::media::audio::common::AudioInputFlags::ULTRASOUND,
  ::android::media::audio::common::AudioInputFlags::HOTWORD_TAP,
  ::android::media::audio::common::AudioInputFlags::HW_LOOKBACK,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
