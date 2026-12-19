/*
 * PointerCaptureMode.h — FIXATED AOSP 17 BUILD-TREE HEADER (verbatim copy below this banner).
 *
 * Provenance
 * ----------
 *   Source         : frameworks/native/libs/input/android/os/PointerCaptureMode.aidl
 *   Source of copy : ~/aosp/out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/include/android/os/PointerCaptureMode.h
 *   Soong module   : inputconstants-cpp-source
 *   AOSP baseline  : AOSP 17 (~/aosp on ECS, product oh_adapter), the tree that
 *                    builds the libinput / libsensor / libandroid_runtime this
 *                    bridge links against.  Copy md5: f7cd0e5b6a8cedd0f299d0ee77b20064 (2026-11-05)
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
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/staging/android/os/PointerCaptureMode.cpp.d -h out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/staging -Nframeworks/native/libs/input frameworks/native/libs/input/android/os/PointerCaptureMode.aidl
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
namespace os {
enum class PointerCaptureMode : int32_t {
  UNCAPTURED = 0,
  ABSOLUTE = 1,
  RELATIVE = 2,
};
}  // namespace os
}  // namespace android
namespace android {
namespace os {
[[nodiscard]] static inline std::string toString(PointerCaptureMode val) {
  switch(val) {
  case PointerCaptureMode::UNCAPTURED:
    return "UNCAPTURED";
  case PointerCaptureMode::ABSOLUTE:
    return "ABSOLUTE";
  case PointerCaptureMode::RELATIVE:
    return "RELATIVE";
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
constexpr inline std::array<::android::os::PointerCaptureMode, 3> enum_values<::android::os::PointerCaptureMode> = {
  ::android::os::PointerCaptureMode::UNCAPTURED,
  ::android::os::PointerCaptureMode::ABSOLUTE,
  ::android::os::PointerCaptureMode::RELATIVE,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
