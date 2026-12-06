/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging/android/media/VolumeShaperConfigurationOptionFlag.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/android/media/VolumeShaperConfigurationOptionFlag.aidl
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
enum class VolumeShaperConfigurationOptionFlag : int32_t {
  VOLUME_IN_DBFS = 0,
  CLOCK_TIME = 1,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(VolumeShaperConfigurationOptionFlag val) {
  switch(val) {
  case VolumeShaperConfigurationOptionFlag::VOLUME_IN_DBFS:
    return "VOLUME_IN_DBFS";
  case VolumeShaperConfigurationOptionFlag::CLOCK_TIME:
    return "CLOCK_TIME";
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
constexpr inline std::array<::android::media::VolumeShaperConfigurationOptionFlag, 2> enum_values<::android::media::VolumeShaperConfigurationOptionFlag> = {
  ::android::media::VolumeShaperConfigurationOptionFlag::VOLUME_IN_DBFS,
  ::android::media::VolumeShaperConfigurationOptionFlag::CLOCK_TIME,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
