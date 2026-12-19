/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version 29 -pout/soong/.intermediates/system/hardware/interfaces/media/android.media.audio.common.types_interface/5/preprocessed.aidl --ninja -d out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging/android/media/IAudioManagerNative.cpp.d -h out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/aidl/av-types-aidl-cpp-source/gen/staging -Nframeworks/av/media/aidl frameworks/av/media/aidl/android/media/IAudioManagerNative.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/media/IAudioManagerNative.h>
#include <array>
#include <binder/Enums.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <string>
#include <utils/StrongPointer.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED IAudioManagerNativeDelegator;

class LIBBINDER_EXPORTED IAudioManagerNative : public ::android::IInterface {
public:
  typedef IAudioManagerNativeDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(AudioManagerNative)
  enum class HardeningType : int8_t {
    PARTIAL = 0,
    FULL = 1,
  };
  enum class HardeningExemptionReason : int8_t {
    NONE = 0,
    SYSTEM_USAGE = 1,
    PRIVILEGED_APP = 2,
    FLAG_DISABLED = 3,
    ALARM = 4,
    OVERRIDE = 5,
    TARGET_SDK = 6,
  };
  virtual ::android::binder::Status playbackHardeningEvent(int32_t uid, ::android::media::IAudioManagerNative::HardeningType type, bool bypassed, ::android::media::IAudioManagerNative::HardeningExemptionReason reason, int32_t usage) = 0;
  virtual ::android::binder::Status permissionUpdateBarrier(bool forRecord) = 0;
  virtual ::android::binder::Status portMuteEvent(int32_t portId, int32_t event) = 0;
};  // class IAudioManagerNative

class LIBBINDER_EXPORTED IAudioManagerNativeDefault : public IAudioManagerNative {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status playbackHardeningEvent(int32_t /*uid*/, ::android::media::IAudioManagerNative::HardeningType /*type*/, bool /*bypassed*/, ::android::media::IAudioManagerNative::HardeningExemptionReason /*reason*/, int32_t /*usage*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status permissionUpdateBarrier(bool /*forRecord*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status portMuteEvent(int32_t /*portId*/, int32_t /*event*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IAudioManagerNativeDefault
}  // namespace media
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(IAudioManagerNative::HardeningType val) {
  switch(val) {
  case IAudioManagerNative::HardeningType::PARTIAL:
    return "PARTIAL";
  case IAudioManagerNative::HardeningType::FULL:
    return "FULL";
  default:
    return std::to_string(static_cast<int8_t>(val));
  }
}
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::IAudioManagerNative::HardeningType, 2> enum_values<::android::media::IAudioManagerNative::HardeningType> = {
  ::android::media::IAudioManagerNative::HardeningType::PARTIAL,
  ::android::media::IAudioManagerNative::HardeningType::FULL,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
namespace android {
namespace media {
[[nodiscard]] static inline std::string toString(IAudioManagerNative::HardeningExemptionReason val) {
  switch(val) {
  case IAudioManagerNative::HardeningExemptionReason::NONE:
    return "NONE";
  case IAudioManagerNative::HardeningExemptionReason::SYSTEM_USAGE:
    return "SYSTEM_USAGE";
  case IAudioManagerNative::HardeningExemptionReason::PRIVILEGED_APP:
    return "PRIVILEGED_APP";
  case IAudioManagerNative::HardeningExemptionReason::FLAG_DISABLED:
    return "FLAG_DISABLED";
  case IAudioManagerNative::HardeningExemptionReason::ALARM:
    return "ALARM";
  case IAudioManagerNative::HardeningExemptionReason::OVERRIDE:
    return "OVERRIDE";
  case IAudioManagerNative::HardeningExemptionReason::TARGET_SDK:
    return "TARGET_SDK";
  default:
    return std::to_string(static_cast<int8_t>(val));
  }
}
}  // namespace media
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::media::IAudioManagerNative::HardeningExemptionReason, 7> enum_values<::android::media::IAudioManagerNative::HardeningExemptionReason> = {
  ::android::media::IAudioManagerNative::HardeningExemptionReason::NONE,
  ::android::media::IAudioManagerNative::HardeningExemptionReason::SYSTEM_USAGE,
  ::android::media::IAudioManagerNative::HardeningExemptionReason::PRIVILEGED_APP,
  ::android::media::IAudioManagerNative::HardeningExemptionReason::FLAG_DISABLED,
  ::android::media::IAudioManagerNative::HardeningExemptionReason::ALARM,
  ::android::media::IAudioManagerNative::HardeningExemptionReason::OVERRIDE,
  ::android::media::IAudioManagerNative::HardeningExemptionReason::TARGET_SDK,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
