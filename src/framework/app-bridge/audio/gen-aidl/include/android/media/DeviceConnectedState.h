/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/staging/android/media/DeviceConnectedState.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/DeviceConnectedState.aidl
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
enum class DeviceConnectedState : int32_t {
  CONNECTED = 0,
  DISCONNECTED = 1,
  PREPARE_TO_DISCONNECT = 2,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(DeviceConnectedState val) {
  switch(val) {
  case DeviceConnectedState::CONNECTED:
    return "CONNECTED";
  case DeviceConnectedState::DISCONNECTED:
    return "DISCONNECTED";
  case DeviceConnectedState::PREPARE_TO_DISCONNECT:
    return "PREPARE_TO_DISCONNECT";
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
constexpr inline std::array<::android::media::DeviceConnectedState, 3> enum_values<::android::media::DeviceConnectedState> = {
  ::android::media::DeviceConnectedState::CONNECTED,
  ::android::media::DeviceConnectedState::DISCONNECTED,
  ::android::media::DeviceConnectedState::PREPARE_TO_DISCONNECT,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
