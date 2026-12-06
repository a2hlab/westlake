/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=ndk --structured --version 2 --hash 9499fec09c544e9de5be3c87125721600f8ade66 -t --stability vintf --min_sdk_version 29 -pout/soong/.intermediates/hardware/interfaces/common/aidl/android.hardware.common_interface/2/preprocessed.aidl -pout/soong/.intermediates/hardware/interfaces/graphics/common/aidl/android.hardware.graphics.common_interface/7/preprocessed.aidl --ninja -d out/soong/.intermediates/hardware/interfaces/graphics/allocator/aidl/android.hardware.graphics.allocator-V2-ndk-source/gen/staging/android/hardware/graphics/allocator/AllocationError.cpp.d -h out/soong/.intermediates/hardware/interfaces/graphics/allocator/aidl/android.hardware.graphics.allocator-V2-ndk-source/gen/include/staging -o out/soong/.intermediates/hardware/interfaces/graphics/allocator/aidl/android.hardware.graphics.allocator-V2-ndk-source/gen/staging -Nhardware/interfaces/graphics/allocator/aidl/aidl_api/android.hardware.graphics.allocator/2 hardware/interfaces/graphics/allocator/aidl/aidl_api/android.hardware.graphics.allocator/2/android/hardware/graphics/allocator/AllocationError.aidl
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
namespace hardware {
namespace graphics {
namespace allocator {
enum class AllocationError : int32_t {
  BAD_DESCRIPTOR = 0,
  NO_RESOURCES = 1,
  UNSUPPORTED = 2,
};

}  // namespace allocator
}  // namespace graphics
}  // namespace hardware
}  // namespace android
}  // namespace aidl
namespace aidl {
namespace android {
namespace hardware {
namespace graphics {
namespace allocator {
[[nodiscard]] static inline std::string toString(AllocationError val) {
  switch(val) {
  case AllocationError::BAD_DESCRIPTOR:
    return "BAD_DESCRIPTOR";
  case AllocationError::NO_RESOURCES:
    return "NO_RESOURCES";
  case AllocationError::UNSUPPORTED:
    return "UNSUPPORTED";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace allocator
}  // namespace graphics
}  // namespace hardware
}  // namespace android
}  // namespace aidl
namespace ndk {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<aidl::android::hardware::graphics::allocator::AllocationError, 3> enum_values<aidl::android::hardware::graphics::allocator::AllocationError> = {
  aidl::android::hardware::graphics::allocator::AllocationError::BAD_DESCRIPTOR,
  aidl::android::hardware::graphics::allocator::AllocationError::NO_RESOURCES,
  aidl::android::hardware::graphics::allocator::AllocationError::UNSUPPORTED,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace ndk
