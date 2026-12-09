/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging/android/media/AudioOffloadMode.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/AudioOffloadMode.aidl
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
enum class AudioOffloadMode : int32_t {
  NOT_SUPPORTED = 0,
  SUPPORTED = 1,
  GAPLESS_SUPPORTED = 2,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(AudioOffloadMode val) {
  switch(val) {
  case AudioOffloadMode::NOT_SUPPORTED:
    return "NOT_SUPPORTED";
  case AudioOffloadMode::SUPPORTED:
    return "SUPPORTED";
  case AudioOffloadMode::GAPLESS_SUPPORTED:
    return "GAPLESS_SUPPORTED";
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
constexpr inline std::array<::android::media::AudioOffloadMode, 3> enum_values<::android::media::AudioOffloadMode> = {
  ::android::media::AudioOffloadMode::NOT_SUPPORTED,
  ::android::media::AudioOffloadMode::SUPPORTED,
  ::android::media::AudioOffloadMode::GAPLESS_SUPPORTED,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
