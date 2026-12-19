/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging/android/media/VolumeShaperConfigurationType.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/android/media/VolumeShaperConfigurationType.aidl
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
enum class VolumeShaperConfigurationType : int32_t {
  ID = 0,
  SCALE = 1,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(VolumeShaperConfigurationType val) {
  switch(val) {
  case VolumeShaperConfigurationType::ID:
    return "ID";
  case VolumeShaperConfigurationType::SCALE:
    return "SCALE";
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
constexpr inline std::array<::android::media::VolumeShaperConfigurationType, 2> enum_values<::android::media::VolumeShaperConfigurationType> = {
  ::android::media::VolumeShaperConfigurationType::ID,
  ::android::media::VolumeShaperConfigurationType::SCALE,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
