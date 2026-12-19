/*
 * PointerIconType.h — FIXATED AOSP 17 BUILD-TREE HEADER (verbatim copy below this banner).
 *
 * Provenance
 * ----------
 *   Source         : frameworks/native/libs/input/android/os/PointerIconType.aidl
 *   Source of copy : ~/aosp/out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/include/android/os/PointerIconType.h
 *   Soong module   : inputconstants-cpp-source
 *   AOSP baseline  : AOSP 17 (~/aosp on ECS, product oh_adapter), the tree that
 *                    builds the libinput / libsensor / libandroid_runtime this
 *                    bridge links against.  Copy md5: b8bfb50b38aae9e4d5efa9e838c9d1d2 (2026-11-05)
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
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/staging/android/os/PointerIconType.cpp.d -h out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/staging -Nframeworks/native/libs/input frameworks/native/libs/input/android/os/PointerIconType.aidl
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
enum class PointerIconType : int32_t {
  CUSTOM = -1,
  TYPE_NULL = 0,
  NOT_SPECIFIED = 1,
  ARROW = 1000,
  CONTEXT_MENU = 1001,
  HAND = 1002,
  HELP = 1003,
  WAIT = 1004,
  CELL = 1006,
  CROSSHAIR = 1007,
  TEXT = 1008,
  VERTICAL_TEXT = 1009,
  ALIAS = 1010,
  COPY = 1011,
  NO_DROP = 1012,
  ALL_SCROLL = 1013,
  HORIZONTAL_DOUBLE_ARROW = 1014,
  VERTICAL_DOUBLE_ARROW = 1015,
  TOP_RIGHT_DOUBLE_ARROW = 1016,
  TOP_LEFT_DOUBLE_ARROW = 1017,
  ZOOM_IN = 1018,
  ZOOM_OUT = 1019,
  GRAB = 1020,
  GRABBING = 1021,
  HANDWRITING = 1022,
  SPOT_HOVER = 2000,
  SPOT_TOUCH = 2001,
  SPOT_ANCHOR = 2002,
};
}  // namespace os
}  // namespace android
namespace android {
namespace os {
[[nodiscard]] static inline std::string toString(PointerIconType val) {
  switch(val) {
  case PointerIconType::CUSTOM:
    return "CUSTOM";
  case PointerIconType::TYPE_NULL:
    return "TYPE_NULL";
  case PointerIconType::NOT_SPECIFIED:
    return "NOT_SPECIFIED";
  case PointerIconType::ARROW:
    return "ARROW";
  case PointerIconType::CONTEXT_MENU:
    return "CONTEXT_MENU";
  case PointerIconType::HAND:
    return "HAND";
  case PointerIconType::HELP:
    return "HELP";
  case PointerIconType::WAIT:
    return "WAIT";
  case PointerIconType::CELL:
    return "CELL";
  case PointerIconType::CROSSHAIR:
    return "CROSSHAIR";
  case PointerIconType::TEXT:
    return "TEXT";
  case PointerIconType::VERTICAL_TEXT:
    return "VERTICAL_TEXT";
  case PointerIconType::ALIAS:
    return "ALIAS";
  case PointerIconType::COPY:
    return "COPY";
  case PointerIconType::NO_DROP:
    return "NO_DROP";
  case PointerIconType::ALL_SCROLL:
    return "ALL_SCROLL";
  case PointerIconType::HORIZONTAL_DOUBLE_ARROW:
    return "HORIZONTAL_DOUBLE_ARROW";
  case PointerIconType::VERTICAL_DOUBLE_ARROW:
    return "VERTICAL_DOUBLE_ARROW";
  case PointerIconType::TOP_RIGHT_DOUBLE_ARROW:
    return "TOP_RIGHT_DOUBLE_ARROW";
  case PointerIconType::TOP_LEFT_DOUBLE_ARROW:
    return "TOP_LEFT_DOUBLE_ARROW";
  case PointerIconType::ZOOM_IN:
    return "ZOOM_IN";
  case PointerIconType::ZOOM_OUT:
    return "ZOOM_OUT";
  case PointerIconType::GRAB:
    return "GRAB";
  case PointerIconType::GRABBING:
    return "GRABBING";
  case PointerIconType::HANDWRITING:
    return "HANDWRITING";
  case PointerIconType::SPOT_HOVER:
    return "SPOT_HOVER";
  case PointerIconType::SPOT_TOUCH:
    return "SPOT_TOUCH";
  case PointerIconType::SPOT_ANCHOR:
    return "SPOT_ANCHOR";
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
constexpr inline std::array<::android::os::PointerIconType, 28> enum_values<::android::os::PointerIconType> = {
  ::android::os::PointerIconType::CUSTOM,
  ::android::os::PointerIconType::TYPE_NULL,
  ::android::os::PointerIconType::NOT_SPECIFIED,
  ::android::os::PointerIconType::ARROW,
  ::android::os::PointerIconType::CONTEXT_MENU,
  ::android::os::PointerIconType::HAND,
  ::android::os::PointerIconType::HELP,
  ::android::os::PointerIconType::WAIT,
  ::android::os::PointerIconType::CELL,
  ::android::os::PointerIconType::CROSSHAIR,
  ::android::os::PointerIconType::TEXT,
  ::android::os::PointerIconType::VERTICAL_TEXT,
  ::android::os::PointerIconType::ALIAS,
  ::android::os::PointerIconType::COPY,
  ::android::os::PointerIconType::NO_DROP,
  ::android::os::PointerIconType::ALL_SCROLL,
  ::android::os::PointerIconType::HORIZONTAL_DOUBLE_ARROW,
  ::android::os::PointerIconType::VERTICAL_DOUBLE_ARROW,
  ::android::os::PointerIconType::TOP_RIGHT_DOUBLE_ARROW,
  ::android::os::PointerIconType::TOP_LEFT_DOUBLE_ARROW,
  ::android::os::PointerIconType::ZOOM_IN,
  ::android::os::PointerIconType::ZOOM_OUT,
  ::android::os::PointerIconType::GRAB,
  ::android::os::PointerIconType::GRABBING,
  ::android::os::PointerIconType::HANDWRITING,
  ::android::os::PointerIconType::SPOT_HOVER,
  ::android::os::PointerIconType::SPOT_TOUCH,
  ::android::os::PointerIconType::SPOT_ANCHOR,
};
#pragma clang diagnostic pop
}  // namespace internal
}  // namespace android
