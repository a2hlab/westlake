/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/staging/android/media/AudioDirectMode.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/AudioDirectMode.aidl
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
enum class AudioDirectMode : int32_t {
  NONE = 0,
  OFFLOAD = 1,
  OFFLOAD_GAPLESS = 2,
  BITSTREAM = 4,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(AudioDirectMode val) {
  switch(val) {
  case AudioDirectMode::NONE:
    return "NONE";
  case AudioDirectMode::OFFLOAD:
    return "OFFLOAD";
  case AudioDirectMode::OFFLOAD_GAPLESS:
    return "OFFLOAD_GAPLESS";
  case AudioDirectMode::BITSTREAM:
    return "BITSTREAM";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::AudioDirectMode, 4> enum_values<::android::media::AudioDirectMode> = {
  ::android::media::AudioDirectMode::NONE,
  ::android::media::AudioDirectMode::OFFLOAD,
  ::android::media::AudioDirectMode::OFFLOAD_GAPLESS,
  ::android::media::AudioDirectMode::BITSTREAM,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
