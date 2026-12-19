/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=ndk -Weverything -Wno-missing-permission-annotation -t --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging/android/media/MediaResourceType.cpp.d -h out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging -Nframeworks/av/services/mediaresourcemanager/aidl frameworks/av/services/mediaresourcemanager/aidl/android/media/MediaResourceType.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <vector>
#include <android/binder_enums.h>
#ifdef BINDER_STABILITY_SUPPORT
#include <android/binder_stability.h>
#endif  // BINDER_STABILITY_SUPPORT

namespace aidl {
namespace android {
namespace media {
enum class MediaResourceType : int32_t {
  kUnspecified = 0,
  kSecureCodec = 1,
  kNonSecureCodec = 2,
  kGraphicMemory = 3,
  kCpuBoost = 4,
  kBattery = 5,
  kDrmSession = 6,
  kSwResourceTypeMin = 1280,
  kSwResourceTypeMax = 4095,
  kHwResourceTypeMin = 4096,
  kHwResourceTypeMax = 12287,
};

}  // namespace media
}  // namespace android
}  // namespace aidl
namespace aidl {
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(MediaResourceType val) {
  switch(val) {
  case MediaResourceType::kUnspecified:
    return "kUnspecified";
  case MediaResourceType::kSecureCodec:
    return "kSecureCodec";
  case MediaResourceType::kNonSecureCodec:
    return "kNonSecureCodec";
  case MediaResourceType::kGraphicMemory:
    return "kGraphicMemory";
  case MediaResourceType::kCpuBoost:
    return "kCpuBoost";
  case MediaResourceType::kBattery:
    return "kBattery";
  case MediaResourceType::kDrmSession:
    return "kDrmSession";
  case MediaResourceType::kSwResourceTypeMin:
    return "kSwResourceTypeMin";
  case MediaResourceType::kSwResourceTypeMax:
    return "kSwResourceTypeMax";
  case MediaResourceType::kHwResourceTypeMin:
    return "kHwResourceTypeMin";
  case MediaResourceType::kHwResourceTypeMax:
    return "kHwResourceTypeMax";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace media
}  // namespace android
}  // namespace aidl
namespace ndk {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<aidl::android::media::MediaResourceType, 11> enum_values<aidl::android::media::MediaResourceType> = {
  aidl::android::media::MediaResourceType::kUnspecified,
  aidl::android::media::MediaResourceType::kSecureCodec,
  aidl::android::media::MediaResourceType::kNonSecureCodec,
  aidl::android::media::MediaResourceType::kGraphicMemory,
  aidl::android::media::MediaResourceType::kCpuBoost,
  aidl::android::media::MediaResourceType::kBattery,
  aidl::android::media::MediaResourceType::kDrmSession,
  aidl::android::media::MediaResourceType::kSwResourceTypeMin,
  aidl::android::media::MediaResourceType::kSwResourceTypeMax,
  aidl::android::media::MediaResourceType::kHwResourceTypeMin,
  aidl::android::media::MediaResourceType::kHwResourceTypeMax,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace ndk
