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
#include <utils/Errors.h>
#include <android/os/IThermalStatusListener.h>

namespace android {
namespace os {
class LIBBINDER_EXPORTED BpThermalStatusListener : public ::android::BpInterface<IThermalStatusListener> {
public:
  explicit BpThermalStatusListener(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpThermalStatusListener() = default;
  ::android::binder::Status onStatusChange(int32_t status) override;
};  // class BpThermalStatusListener
}  // namespace os
}  // namespace android
