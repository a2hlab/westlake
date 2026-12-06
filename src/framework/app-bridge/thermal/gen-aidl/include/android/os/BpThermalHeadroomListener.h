/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalHeadroomListener.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalHeadroomListener.aidl ./out ./out/android/os/IThermalHeadroomListener.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/os/IThermalHeadroomListener.h>

namespace android {
namespace os {
class LIBBINDER_EXPORTED BpThermalHeadroomListener : public ::android::BpInterface<IThermalHeadroomListener> {
public:
  explicit BpThermalHeadroomListener(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpThermalHeadroomListener() = default;
  ::android::binder::Status onHeadroomChange(float headroom, float forecastHeadroom, int32_t forecastSeconds, const ::std::vector<float>& thresholds) override;
};  // class BpThermalHeadroomListener
}  // namespace os
}  // namespace android
