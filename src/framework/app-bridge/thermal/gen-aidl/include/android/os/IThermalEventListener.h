/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalEventListener.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalEventListener.aidl ./out ./out/android/os/IThermalEventListener.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/Temperature.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <utils/StrongPointer.h>

namespace android {
namespace os {
class LIBBINDER_EXPORTED IThermalEventListenerDelegator;

class LIBBINDER_EXPORTED IThermalEventListener : public ::android::IInterface {
public:
  typedef IThermalEventListenerDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(ThermalEventListener)
  virtual ::android::binder::Status notifyThrottling(const ::android::os::Temperature& temperature) = 0;
};  // class IThermalEventListener

class LIBBINDER_EXPORTED IThermalEventListenerDefault : public IThermalEventListener {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status notifyThrottling(const ::android::os::Temperature& /*temperature*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IThermalEventListenerDefault
}  // namespace os
}  // namespace android
