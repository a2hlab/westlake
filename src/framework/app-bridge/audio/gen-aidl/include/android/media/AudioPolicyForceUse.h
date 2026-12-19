/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl -pout/soong/.intermediates/frameworks/av/media/libaudioclient/audioclient-types-aidl_interface/preprocessed.aidl -pout/soong/.intermediates/frameworks/native/libs/permission/framework-permission-aidl_interface/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging/android/media/AudioPolicyForceUse.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/audiopolicy-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/AudioPolicyForceUse.aidl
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
enum class AudioPolicyForceUse : int32_t {
  COMMUNICATION = 0,
  MEDIA = 1,
  RECORD = 2,
  DOCK = 3,
  SYSTEM = 4,
  HDMI_SYSTEM_AUDIO = 5,
  ENCODED_SURROUND = 6,
  VIBRATE_RINGING = 7,
};
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(AudioPolicyForceUse val) {
  switch(val) {
  case AudioPolicyForceUse::COMMUNICATION:
    return "COMMUNICATION";
  case AudioPolicyForceUse::MEDIA:
    return "MEDIA";
  case AudioPolicyForceUse::RECORD:
    return "RECORD";
  case AudioPolicyForceUse::DOCK:
    return "DOCK";
  case AudioPolicyForceUse::SYSTEM:
    return "SYSTEM";
  case AudioPolicyForceUse::HDMI_SYSTEM_AUDIO:
    return "HDMI_SYSTEM_AUDIO";
  case AudioPolicyForceUse::ENCODED_SURROUND:
    return "ENCODED_SURROUND";
  case AudioPolicyForceUse::VIBRATE_RINGING:
    return "VIBRATE_RINGING";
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
constexpr inline std::array<::android::media::AudioPolicyForceUse, 8> enum_values<::android::media::AudioPolicyForceUse> = {
  ::android::media::AudioPolicyForceUse::COMMUNICATION,
  ::android::media::AudioPolicyForceUse::MEDIA,
  ::android::media::AudioPolicyForceUse::RECORD,
  ::android::media::AudioPolicyForceUse::DOCK,
  ::android::media::AudioPolicyForceUse::SYSTEM,
  ::android::media::AudioPolicyForceUse::HDMI_SYSTEM_AUDIO,
  ::android::media::AudioPolicyForceUse::ENCODED_SURROUND,
  ::android::media::AudioPolicyForceUse::VIBRATE_RINGING,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
