/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalEventListener.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalEventListener.aidl ./out ./out/android/os/IThermalEventListener.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/os/IThermalEventListener.h>

namespace android {
namespace os {
class LIBBINDER_EXPORTED BpThermalEventListener : public ::android::BpInterface<IThermalEventListener> {
public:
  explicit BpThermalEventListener(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpThermalEventListener() = default;
  ::android::binder::Status notifyThrottling(const ::android::os::Temperature& temperature) override;
};  // class BpThermalEventListener
}  // namespace os
}  // namespace android
