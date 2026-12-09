/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp --structured --version 5 --hash 65ce17da33245aaa09abd506174f551debd63a03 --stability vintf --min_sdk_version 29 --ninja -d out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging/android/media/audio/common/AudioProductStrategyType.cpp.d -h out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/include/staging -o out/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types-V5-cpp-source/gen/staging -Nsystem/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5 system/hardware/interfaces/media/aidl_api/android.media.audio.common.types/5/android/media/audio/common/AudioProductStrategyType.aidl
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
enum class AudioProductStrategyType : int8_t {
  SYS_RESERVED_NONE = -1,
  MEDIA = 0,
  PHONE = 1,
  SONIFICATION = 2,
  SONIFICATION_RESPECTFUL = 3,
  DTMF = 4,
  ENFORCED_AUDIBLE = 5,
  TRANSMITTED_THROUGH_SPEAKER = 6,
  ACCESSIBILITY = 7,
  SYS_RESERVED_REROUTING = 8,
  SYS_RESERVED_CALL_ASSISTANT = 9,
  CALL_ASSISTANT = 9,
  SYS_RESERVED_PATCH = 10,
  ASSISTANT = 11,
};
}  // namespace common
}  // namespace audio
}  // namespace media
}  // namespace android
namespace android {
namespace media {
namespace audio {
namespace common {
[[nodiscard]] static inline std::string toString(AudioProductStrategyType val) {
  switch(val) {
  case AudioProductStrategyType::SYS_RESERVED_NONE:
    return "SYS_RESERVED_NONE";
  case AudioProductStrategyType::MEDIA:
    return "MEDIA";
  case AudioProductStrategyType::PHONE:
    return "PHONE";
  case AudioProductStrategyType::SONIFICATION:
    return "SONIFICATION";
  case AudioProductStrategyType::SONIFICATION_RESPECTFUL:
    return "SONIFICATION_RESPECTFUL";
  case AudioProductStrategyType::DTMF:
    return "DTMF";
  case AudioProductStrategyType::ENFORCED_AUDIBLE:
    return "ENFORCED_AUDIBLE";
  case AudioProductStrategyType::TRANSMITTED_THROUGH_SPEAKER:
    return "TRANSMITTED_THROUGH_SPEAKER";
  case AudioProductStrategyType::ACCESSIBILITY:
    return "ACCESSIBILITY";
  case AudioProductStrategyType::SYS_RESERVED_REROUTING:
    return "SYS_RESERVED_REROUTING";
  case AudioProductStrategyType::SYS_RESERVED_CALL_ASSISTANT:
    return "SYS_RESERVED_CALL_ASSISTANT";
  case AudioProductStrategyType::SYS_RESERVED_PATCH:
    return "SYS_RESERVED_PATCH";
  case AudioProductStrategyType::ASSISTANT:
    return "ASSISTANT";
  default:
    return std::to_string(static_cast<int8_t>(val));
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
constexpr inline std::array<::android::media::audio::common::AudioProductStrategyType, 14> enum_values<::android::media::audio::common::AudioProductStrategyType> = {
  ::android::media::audio::common::AudioProductStrategyType::SYS_RESERVED_NONE,
  ::android::media::audio::common::AudioProductStrategyType::MEDIA,
  ::android::media::audio::common::AudioProductStrategyType::PHONE,
  ::android::media::audio::common::AudioProductStrategyType::SONIFICATION,
  ::android::media::audio::common::AudioProductStrategyType::SONIFICATION_RESPECTFUL,
  ::android::media::audio::common::AudioProductStrategyType::DTMF,
  ::android::media::audio::common::AudioProductStrategyType::ENFORCED_AUDIBLE,
  ::android::media::audio::common::AudioProductStrategyType::TRANSMITTED_THROUGH_SPEAKER,
  ::android::media::audio::common::AudioProductStrategyType::ACCESSIBILITY,
  ::android::media::audio::common::AudioProductStrategyType::SYS_RESERVED_REROUTING,
  ::android::media::audio::common::AudioProductStrategyType::SYS_RESERVED_CALL_ASSISTANT,
  ::android::media::audio::common::AudioProductStrategyType::CALL_ASSISTANT,
  ::android::media::audio::common::AudioProductStrategyType::SYS_RESERVED_PATCH,
  ::android::media::audio::common::AudioProductStrategyType::ASSISTANT,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
