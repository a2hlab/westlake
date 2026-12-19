/*
 * IInputConstants.h — FIXATED AOSP 17 BUILD-TREE HEADER (verbatim copy below this banner).
 *
 * Provenance
 * ----------
 *   Source         : frameworks/native/libs/input/android/os/IInputConstants.aidl
 *   Source of copy : ~/aosp/out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/include/android/os/IInputConstants.h
 *   Soong module   : inputconstants-cpp-source
 *   AOSP baseline  : AOSP 17 (~/aosp on ECS, product oh_adapter), the tree that
 *                    builds the libinput / libsensor / libandroid_runtime this
 *                    bridge links against.  Copy md5: 844502161c3c5771265404be4b955147 (2026-11-05)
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
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/staging/android/os/IInputConstants.cpp.d -h out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/input/inputconstants-cpp-source/gen/staging -Nframeworks/native/libs/input frameworks/native/libs/input/android/os/IInputConstants.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <utils/StrongPointer.h>

namespace android {
namespace os {
class LIBBINDER_EXPORTED IInputConstantsDelegator;

class LIBBINDER_EXPORTED IInputConstants : public ::android::IInterface {
public:
  typedef IInputConstantsDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(InputConstants)
  enum : int32_t { UNMULTIPLIED_DEFAULT_DISPATCHING_TIMEOUT_MILLIS = 5000 };
  enum : int32_t { UNMULTIPLIED_DEFAULT_PRE_ANR_TIMEOUT_WINDOW_MILLIS = 2000 };
  enum : int32_t { INVALID_BATTERY_CAPACITY = -1 };
  enum : int32_t { INVALID_INPUT_EVENT_ID = 0 };
  enum : int32_t { INVALID_INPUT_DEVICE_ID = -2 };
  enum : int32_t { POLICY_FLAG_INJECTED_FROM_ACCESSIBILITY = 131072 };
  enum : int32_t { POLICY_FLAG_KEY_GESTURE_TRIGGERED = 262144 };
  enum : int32_t { POLICY_FLAG_INJECTED_FROM_ACCESSIBILITY_TOOL = 524288 };
  enum : int32_t { INPUT_EVENT_FLAG_CANCELED = 32 };
  enum : int32_t { INPUT_EVENT_FLAG_IS_ACCESSIBILITY_EVENT = 2048 };
  enum : int32_t { INPUT_EVENT_FLAG_INJECTED_FROM_ACCESSIBILITY_TOOL = 4096 };
  enum : int32_t { INPUT_EVENT_FLAG_TAINTED = -2147483648 };
  enum : int32_t { DEFAULT_MOUSE_WHEEL_ACCELERATION = 4 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_DEFAULT = -1 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_IMPULSE = 0 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_LSQ1 = 1 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_LSQ2 = 2 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_LSQ3 = 3 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_WLSQ2_DELTA = 4 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_WLSQ2_CENTRAL = 5 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_WLSQ2_RECENT = 6 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_INT1 = 7 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_INT2 = 8 };
  enum : int32_t { VELOCITY_TRACKER_STRATEGY_LEGACY = 9 };
  enum : int32_t { DEVICE_CLASS_KEYBOARD = 1 };
  enum : int32_t { DEVICE_CLASS_ALPHAKEY = 2 };
  enum : int32_t { DEVICE_CLASS_TOUCH = 4 };
  enum : int32_t { DEVICE_CLASS_CURSOR = 8 };
  enum : int32_t { DEVICE_CLASS_TOUCH_MT = 16 };
  enum : int32_t { DEVICE_CLASS_DPAD = 32 };
  enum : int32_t { DEVICE_CLASS_GAMEPAD = 64 };
  enum : int32_t { DEVICE_CLASS_SWITCH = 128 };
  enum : int32_t { DEVICE_CLASS_JOYSTICK = 256 };
  enum : int32_t { DEVICE_CLASS_VIBRATOR = 512 };
  enum : int32_t { DEVICE_CLASS_MIC = 1024 };
  enum : int32_t { DEVICE_CLASS_EXTERNAL_STYLUS = 2048 };
  enum : int32_t { DEVICE_CLASS_ROTARY_ENCODER = 4096 };
  enum : int32_t { DEVICE_CLASS_SENSOR = 8192 };
  enum : int32_t { DEVICE_CLASS_BATTERY = 16384 };
  enum : int32_t { DEVICE_CLASS_LIGHT = 32768 };
  enum : int32_t { DEVICE_CLASS_TOUCHPAD = 65536 };
  enum : int32_t { DEVICE_CLASS_VIRTUAL = 536870912 };
  enum : int32_t { DEVICE_CLASS_EXTERNAL = 1073741824 };
};  // class IInputConstants

class LIBBINDER_EXPORTED IInputConstantsDefault : public IInputConstants {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
};  // class IInputConstantsDefault
}  // namespace os
}  // namespace android
