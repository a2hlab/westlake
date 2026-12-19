/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=ndk -Weverything -Wno-missing-permission-annotation -t --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging/android/media/MediaResourceSubType.cpp.d -h out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/services/mediaresourcemanager/resourcemanager_aidl_interface-ndk-source/gen/staging -Nframeworks/av/services/mediaresourcemanager/aidl frameworks/av/services/mediaresourcemanager/aidl/android/media/MediaResourceSubType.aidl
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
enum class MediaResourceSubType : int32_t {
  kUnspecifiedSubType = 0,
  kHwAudioCodec = 1,
  kSwAudioCodec = 2,
  kHwVideoCodec = 3,
  kSwVideoCodec = 4,
  kHwImageCodec = 5,
  kSwImageCodec = 6,
};

}  // namespace media
}  // namespace android
}  // namespace aidl
namespace aidl {
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(MediaResourceSubType val) {
  switch(val) {
  case MediaResourceSubType::kUnspecifiedSubType:
    return "kUnspecifiedSubType";
  case MediaResourceSubType::kHwAudioCodec:
    return "kHwAudioCodec";
  case MediaResourceSubType::kSwAudioCodec:
    return "kSwAudioCodec";
  case MediaResourceSubType::kHwVideoCodec:
    return "kHwVideoCodec";
  case MediaResourceSubType::kSwVideoCodec:
    return "kSwVideoCodec";
  case MediaResourceSubType::kHwImageCodec:
    return "kHwImageCodec";
  case MediaResourceSubType::kSwImageCodec:
    return "kSwImageCodec";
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
constexpr inline std::array<aidl::android::media::MediaResourceSubType, 7> enum_values<aidl::android::media::MediaResourceSubType> = {
  aidl::android::media::MediaResourceSubType::kUnspecifiedSubType,
  aidl::android::media::MediaResourceSubType::kHwAudioCodec,
  aidl::android::media::MediaResourceSubType::kSwAudioCodec,
  aidl::android::media::MediaResourceSubType::kHwVideoCodec,
  aidl::android::media::MediaResourceSubType::kSwVideoCodec,
  aidl::android::media::MediaResourceSubType::kHwImageCodec,
  aidl::android::media::MediaResourceSubType::kSwImageCodec,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace ndk
