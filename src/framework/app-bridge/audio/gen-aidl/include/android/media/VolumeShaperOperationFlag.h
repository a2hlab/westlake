/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging/android/media/VolumeShaperOperationFlag.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/android/media/VolumeShaperOperationFlag.aidl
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
enum class VolumeShaperOperationFlag : int32_t {
  REVERSE = 0,
  TERMINATE = 1,
  JOIN = 2,
  DELAY = 3,
  CREATE_IF_NECESSARY = 4,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(VolumeShaperOperationFlag val) {
  switch(val) {
  case VolumeShaperOperationFlag::REVERSE:
    return "REVERSE";
  case VolumeShaperOperationFlag::TERMINATE:
    return "TERMINATE";
  case VolumeShaperOperationFlag::JOIN:
    return "JOIN";
  case VolumeShaperOperationFlag::DELAY:
    return "DELAY";
  case VolumeShaperOperationFlag::CREATE_IF_NECESSARY:
    return "CREATE_IF_NECESSARY";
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
constexpr inline std::array<::android::media::VolumeShaperOperationFlag, 5> enum_values<::android::media::VolumeShaperOperationFlag> = {
  ::android::media::VolumeShaperOperationFlag::REVERSE,
  ::android::media::VolumeShaperOperationFlag::TERMINATE,
  ::android::media::VolumeShaperOperationFlag::JOIN,
  ::android::media::VolumeShaperOperationFlag::DELAY,
  ::android::media::VolumeShaperOperationFlag::CREATE_IF_NECESSARY,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
