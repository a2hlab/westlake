/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging/android/media/InterpolatorType.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/android/media/InterpolatorType.aidl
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
enum class InterpolatorType : int32_t {
  STEP = 0,
  LINEAR = 1,
  CUBIC = 2,
  CUBIC_MONOTONIC = 3,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(InterpolatorType val) {
  switch(val) {
  case InterpolatorType::STEP:
    return "STEP";
  case InterpolatorType::LINEAR:
    return "LINEAR";
  case InterpolatorType::CUBIC:
    return "CUBIC";
  case InterpolatorType::CUBIC_MONOTONIC:
    return "CUBIC_MONOTONIC";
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
constexpr inline std::array<::android::media::InterpolatorType, 4> enum_values<::android::media::InterpolatorType> = {
  ::android::media::InterpolatorType::STEP,
  ::android::media::InterpolatorType::LINEAR,
  ::android::media::InterpolatorType::CUBIC,
  ::android::media::InterpolatorType::CUBIC_MONOTONIC,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
