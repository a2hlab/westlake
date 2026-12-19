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
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <utils/StrongPointer.h>
#include <vector>

namespace android {
namespace os {
class LIBBINDER_EXPORTED IThermalHeadroomListenerDelegator;

class LIBBINDER_EXPORTED IThermalHeadroomListener : public ::android::IInterface {
public:
  typedef IThermalHeadroomListenerDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(ThermalHeadroomListener)
  virtual ::android::binder::Status onHeadroomChange(float headroom, float forecastHeadroom, int32_t forecastSeconds, const ::std::vector<float>& thresholds) = 0;
};  // class IThermalHeadroomListener

class LIBBINDER_EXPORTED IThermalHeadroomListenerDefault : public IThermalHeadroomListener {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status onHeadroomChange(float /*headroom*/, float /*forecastHeadroom*/, int32_t /*forecastSeconds*/, const ::std::vector<float>& /*thresholds*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IThermalHeadroomListenerDefault
}  // namespace os
}  // namespace android
