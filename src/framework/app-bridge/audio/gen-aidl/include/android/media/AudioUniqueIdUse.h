/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/staging/android/media/AudioUniqueIdUse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/AudioUniqueIdUse.aidl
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
enum class AudioUniqueIdUse : int32_t {
  UNSPECIFIED = 0,
  SESSION = 1,
  MODULE = 2,
  EFFECT = 3,
  PATCH = 4,
  OUTPUT = 5,
  INPUT = 6,
  CLIENT = 7,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(AudioUniqueIdUse val) {
  switch(val) {
  case AudioUniqueIdUse::UNSPECIFIED:
    return "UNSPECIFIED";
  case AudioUniqueIdUse::SESSION:
    return "SESSION";
  case AudioUniqueIdUse::MODULE:
    return "MODULE";
  case AudioUniqueIdUse::EFFECT:
    return "EFFECT";
  case AudioUniqueIdUse::PATCH:
    return "PATCH";
  case AudioUniqueIdUse::OUTPUT:
    return "OUTPUT";
  case AudioUniqueIdUse::INPUT:
    return "INPUT";
  case AudioUniqueIdUse::CLIENT:
    return "CLIENT";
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
constexpr inline std::array<::android::media::AudioUniqueIdUse, 8> enum_values<::android::media::AudioUniqueIdUse> = {
  ::android::media::AudioUniqueIdUse::UNSPECIFIED,
  ::android::media::AudioUniqueIdUse::SESSION,
  ::android::media::AudioUniqueIdUse::MODULE,
  ::android::media::AudioUniqueIdUse::EFFECT,
  ::android::media::AudioUniqueIdUse::PATCH,
  ::android::media::AudioUniqueIdUse::OUTPUT,
  ::android::media::AudioUniqueIdUse::INPUT,
  ::android::media::AudioUniqueIdUse::CLIENT,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
