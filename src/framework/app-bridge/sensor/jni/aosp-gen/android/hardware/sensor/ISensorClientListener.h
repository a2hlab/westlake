/*
 * ISensorClientListener.h — FIXATED AOSP 17 BUILD-TREE HEADER (verbatim copy below this banner).
 *
 * Provenance
 * ----------
 *   Source         : frameworks/native/libs/sensor/include/android/hardware/sensor/ISensorClientListener.aidl
 *   Source of copy : ~/aosp/out/soong/.intermediates/frameworks/native/libs/sensor/libsensor_aidl-cpp-source/gen/include/android/hardware/sensor/ISensorClientListener.h
 *   Soong module   : libsensor_aidl-cpp-source
 *   AOSP baseline  : AOSP 17 (~/aosp on ECS, product oh_adapter), the tree that
 *                    builds the libinput / libsensor / libandroid_runtime this
 *                    bridge links against.  Copy md5: 36fbab060957632e03c7e52d200bb8ca (2026-11-05)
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
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/native/libs/sensor/libsensor_aidl-cpp-source/gen/staging/android/hardware/sensor/ISensorClientListener.cpp.d -h out/soong/.intermediates/frameworks/native/libs/sensor/libsensor_aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/native/libs/sensor/libsensor_aidl-cpp-source/gen/staging -Nframeworks/native/libs/sensor/include frameworks/native/libs/sensor/include/android/hardware/sensor/ISensorClientListener.aidl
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
#include <utils/StrongPointer.h>

namespace android {
namespace hardware {
namespace sensor {
class LIBBINDER_EXPORTED ISensorClientListenerDelegator;

class LIBBINDER_EXPORTED ISensorClientListener : public ::android::IInterface {
public:
  typedef ISensorClientListenerDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(SensorClientListener)
};  // class ISensorClientListener

class LIBBINDER_EXPORTED ISensorClientListenerDefault : public ISensorClientListener {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
};  // class ISensorClientListenerDefault
}  // namespace sensor
}  // namespace hardware
}  // namespace android
