/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalStatusListener.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalStatusListener.aidl ./out ./out/android/os/IThermalStatusListener.cpp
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
class LIBBINDER_EXPORTED IThermalStatusListenerDelegator;

class LIBBINDER_EXPORTED IThermalStatusListener : public ::android::IInterface {
public:
  typedef IThermalStatusListenerDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(ThermalStatusListener)
  virtual ::android::binder::Status onStatusChange(int32_t status) = 0;
};  // class IThermalStatusListener

class LIBBINDER_EXPORTED IThermalStatusListenerDefault : public IThermalStatusListener {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status onStatusChange(int32_t /*status*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IThermalStatusListenerDefault
}  // namespace os
}  // namespace android
