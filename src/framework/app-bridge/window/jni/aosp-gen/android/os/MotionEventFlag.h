/*
 * MotionEventFlag.h — FIXATED AOSP 17 BUILD-TREE HEADER (verbatim copy below this banner).
 *
 * Provenance
 * ----------
 *   Source         : frameworks/native/libs/input/android/os/MotionEventFlag.aidl
 *   Source of copy : ~/aosp/out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/include/android/os/MotionEventFlag.h
 *   Soong module   : inputconstants-cpp-source
 *   AOSP baseline  : AOSP 17 (~/aosp on ECS, product oh_adapter), the tree that
 *                    builds the libinput / libsensor / libandroid_runtime this
 *                    bridge links against.  Copy md5: 5546701b5dfbf3558a579dc16ae27b14 (2026-11-05)
 *   Regenerate by  : building the module above in ~/aosp, then copying the file
 *                    over this one (keep this banner, update the md5).
 *
 * Why a copy instead of -I into out/: out/ is wiped by clean / repo sync, which
 * would break single-command recovery (memory feedback_no_out_gen_include).
 *
 * DO NOT EDIT BY HAND — replace wholesale from a regenerated copy.
 * ------------------------------------------------------------------------- */
/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/staging/android/os/MotionEventFlag.cpp.d -h out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/staging -Nframeworks/native/libs/input frameworks/native/libs/input/android/os/MotionEventFlag.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/os/IInputConstants.h>
#include <array>
#include <binder/Enums.h>
#include <cstdint>
#include <string>

namespace android::os {
class IInputConstants;
}  // namespace android::os
namespace android {
namespace os {
enum class MotionEventFlag : int32_t {
  WINDOW_IS_OBSCURED = 1,
  WINDOW_IS_PARTIALLY_OBSCURED = 2,
  HOVER_EXIT_PENDING = 4,
  IS_GENERATED_GESTURE = 8,
  CANCELED = 32,
  NO_FOCUS_CHANGE = 64,
  PRIVATE_FLAG_SUPPORTS_ORIENTATION = 128,
  PRIVATE_FLAG_SUPPORTS_DIRECTIONAL_ORIENTATION = 256,
  IS_ACCESSIBILITY_EVENT = 2048,
  INJECTED_FROM_ACCESSIBILITY_TOOL = 4096,
  TAINTED = -2147483648,
  TARGET_ACCESSIBILITY_FOCUS = 1073741824,
};
}  // namespace os
}  // namespace android
namespace android {
namespace os {
[[nodiscard]] static inline std::string toString(MotionEventFlag val) {
  switch(val) {
  case MotionEventFlag::WINDOW_IS_OBSCURED:
    return "WINDOW_IS_OBSCURED";
  case MotionEventFlag::WINDOW_IS_PARTIALLY_OBSCURED:
    return "WINDOW_IS_PARTIALLY_OBSCURED";
  case MotionEventFlag::HOVER_EXIT_PENDING:
    return "HOVER_EXIT_PENDING";
  case MotionEventFlag::IS_GENERATED_GESTURE:
    return "IS_GENERATED_GESTURE";
  case MotionEventFlag::CANCELED:
    return "CANCELED";
  case MotionEventFlag::NO_FOCUS_CHANGE:
    return "NO_FOCUS_CHANGE";
  case MotionEventFlag::PRIVATE_FLAG_SUPPORTS_ORIENTATION:
    return "PRIVATE_FLAG_SUPPORTS_ORIENTATION";
  case MotionEventFlag::PRIVATE_FLAG_SUPPORTS_DIRECTIONAL_ORIENTATION:
    return "PRIVATE_FLAG_SUPPORTS_DIRECTIONAL_ORIENTATION";
  case MotionEventFlag::IS_ACCESSIBILITY_EVENT:
    return "IS_ACCESSIBILITY_EVENT";
  case MotionEventFlag::INJECTED_FROM_ACCESSIBILITY_TOOL:
    return "INJECTED_FROM_ACCESSIBILITY_TOOL";
  case MotionEventFlag::TAINTED:
    return "TAINTED";
  case MotionEventFlag::TARGET_ACCESSIBILITY_FOCUS:
    return "TARGET_ACCESSIBILITY_FOCUS";
  default:
    return std::to_string(static_cast<int32_t>(val));
  }
}
}  // namespace os
}  // namespace android
namespace android {
namespace internal {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc++17-extensions"
template <>
constexpr inline std::array<::android::os::MotionEventFlag, 12> enum_values<::android::os::MotionEventFlag> = {
  ::android::os::MotionEventFlag::WINDOW_IS_OBSCURED,
  ::android::os::MotionEventFlag::WINDOW_IS_PARTIALLY_OBSCURED,
  ::android::os::MotionEventFlag::HOVER_EXIT_PENDING,
  ::android::os::MotionEventFlag::IS_GENERATED_GESTURE,
  ::android::os::MotionEventFlag::CANCELED,
  ::android::os::MotionEventFlag::NO_FOCUS_CHANGE,
  ::android::os::MotionEventFlag::PRIVATE_FLAG_SUPPORTS_ORIENTATION,
  ::android::os::MotionEventFlag::PRIVATE_FLAG_SUPPORTS_DIRECTIONAL_ORIENTATION,
  ::android::os::MotionEventFlag::IS_ACCESSIBILITY_EVENT,
  ::android::os::MotionEventFlag::INJECTED_FROM_ACCESSIBILITY_TOOL,
  ::android::os::MotionEventFlag::TAINTED,
  ::android::os::MotionEventFlag::TARGET_ACCESSIBILITY_FOCUS,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
