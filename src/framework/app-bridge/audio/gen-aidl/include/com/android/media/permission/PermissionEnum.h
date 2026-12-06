/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/staging/com/android/media/permission/PermissionEnum.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/audio-permission-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/com/android/media/permission/PermissionEnum.aidl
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

namespace com {
namespace android {
namespace media {
namespace permission {
enum class PermissionEnum : int8_t {
  RECORD_AUDIO = 0,
  MODIFY_AUDIO_ROUTING = 1,
  MODIFY_AUDIO_SETTINGS = 2,
  MODIFY_PHONE_STATE = 3,
  MODIFY_DEFAULT_AUDIO_EFFECTS = 4,
  WRITE_SECURE_SETTINGS = 5,
  CALL_AUDIO_INTERCEPTION = 6,
  ACCESS_ULTRASOUND = 7,
  CAPTURE_AUDIO_OUTPUT = 8,
  CAPTURE_MEDIA_OUTPUT = 9,
  CAPTURE_AUDIO_HOTWORD = 10,
  CAPTURE_TUNER_AUDIO_INPUT = 11,
  CAPTURE_VOICE_COMMUNICATION_OUTPUT = 12,
  BLUETOOTH_CONNECT = 13,
  BYPASS_CONCURRENT_RECORD_AUDIO_RESTRICTION = 14,
  MODIFY_AUDIO_SETTINGS_PRIVILEGED = 15,
  SCHEDULE_EXACT_ALARM = 16,
  USE_EXACT_ALARM = 17,
  ENUM_SIZE = 18,
};
}  // namespace permission
}  // namespace media
}  // namespace android
}  // namespace com
namespace com {
namespace android {
namespace media {
namespace permission {
[[nodiscard]] static inline std::string toString(PermissionEnum val) {
  switch(val) {
  case PermissionEnum::RECORD_AUDIO:
    return "RECORD_AUDIO";
  case PermissionEnum::MODIFY_AUDIO_ROUTING:
    return "MODIFY_AUDIO_ROUTING";
  case PermissionEnum::MODIFY_AUDIO_SETTINGS:
    return "MODIFY_AUDIO_SETTINGS";
  case PermissionEnum::MODIFY_PHONE_STATE:
    return "MODIFY_PHONE_STATE";
  case PermissionEnum::MODIFY_DEFAULT_AUDIO_EFFECTS:
    return "MODIFY_DEFAULT_AUDIO_EFFECTS";
  case PermissionEnum::WRITE_SECURE_SETTINGS:
    return "WRITE_SECURE_SETTINGS";
  case PermissionEnum::CALL_AUDIO_INTERCEPTION:
    return "CALL_AUDIO_INTERCEPTION";
  case PermissionEnum::ACCESS_ULTRASOUND:
    return "ACCESS_ULTRASOUND";
  case PermissionEnum::CAPTURE_AUDIO_OUTPUT:
    return "CAPTURE_AUDIO_OUTPUT";
  case PermissionEnum::CAPTURE_MEDIA_OUTPUT:
    return "CAPTURE_MEDIA_OUTPUT";
  case PermissionEnum::CAPTURE_AUDIO_HOTWORD:
    return "CAPTURE_AUDIO_HOTWORD";
  case PermissionEnum::CAPTURE_TUNER_AUDIO_INPUT:
    return "CAPTURE_TUNER_AUDIO_INPUT";
  case PermissionEnum::CAPTURE_VOICE_COMMUNICATION_OUTPUT:
    return "CAPTURE_VOICE_COMMUNICATION_OUTPUT";
  case PermissionEnum::BLUETOOTH_CONNECT:
    return "BLUETOOTH_CONNECT";
  case PermissionEnum::BYPASS_CONCURRENT_RECORD_AUDIO_RESTRICTION:
    return "BYPASS_CONCURRENT_RECORD_AUDIO_RESTRICTION";
  case PermissionEnum::MODIFY_AUDIO_SETTINGS_PRIVILEGED:
    return "MODIFY_AUDIO_SETTINGS_PRIVILEGED";
  case PermissionEnum::SCHEDULE_EXACT_ALARM:
    return "SCHEDULE_EXACT_ALARM";
  case PermissionEnum::USE_EXACT_ALARM:
    return "USE_EXACT_ALARM";
  case PermissionEnum::ENUM_SIZE:
    return "ENUM_SIZE";
  default:
    return std::to_string(static_cast<int8_t>(val));
  }
}
}  // namespace permission
}  // namespace media
}  // namespace android
}  // namespace com
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::com::android::media::permission::PermissionEnum, 19> enum_values<::com::android::media::permission::PermissionEnum> = {
  ::com::android::media::permission::PermissionEnum::RECORD_AUDIO,
  ::com::android::media::permission::PermissionEnum::MODIFY_AUDIO_ROUTING,
  ::com::android::media::permission::PermissionEnum::MODIFY_AUDIO_SETTINGS,
  ::com::android::media::permission::PermissionEnum::MODIFY_PHONE_STATE,
  ::com::android::media::permission::PermissionEnum::MODIFY_DEFAULT_AUDIO_EFFECTS,
  ::com::android::media::permission::PermissionEnum::WRITE_SECURE_SETTINGS,
  ::com::android::media::permission::PermissionEnum::CALL_AUDIO_INTERCEPTION,
  ::com::android::media::permission::PermissionEnum::ACCESS_ULTRASOUND,
  ::com::android::media::permission::PermissionEnum::CAPTURE_AUDIO_OUTPUT,
  ::com::android::media::permission::PermissionEnum::CAPTURE_MEDIA_OUTPUT,
  ::com::android::media::permission::PermissionEnum::CAPTURE_AUDIO_HOTWORD,
  ::com::android::media::permission::PermissionEnum::CAPTURE_TUNER_AUDIO_INPUT,
  ::com::android::media::permission::PermissionEnum::CAPTURE_VOICE_COMMUNICATION_OUTPUT,
  ::com::android::media::permission::PermissionEnum::BLUETOOTH_CONNECT,
  ::com::android::media::permission::PermissionEnum::BYPASS_CONCURRENT_RECORD_AUDIO_RESTRICTION,
  ::com::android::media::permission::PermissionEnum::MODIFY_AUDIO_SETTINGS_PRIVILEGED,
  ::com::android::media::permission::PermissionEnum::SCHEDULE_EXACT_ALARM,
  ::com::android::media::permission::PermissionEnum::USE_EXACT_ALARM,
  ::com::android::media::permission::PermissionEnum::ENUM_SIZE,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
