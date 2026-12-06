/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalHeadroomListener.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalHeadroomListener.aidl ./out ./out/android/os/IThermalHeadroomListener.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/os/IThermalHeadroomListener.h>
#include <android/os/BnThermalHeadroomListener.h>
#include <binder/Delegate.h>


namespace android {
namespace os {
class LIBBINDER_EXPORTED BnThermalHeadroomListener : public ::android::BnInterface<IThermalHeadroomListener> {
public:
  static constexpr uint32_t TRANSACTION_onHeadroomChange = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  explicit BnThermalHeadroomListener();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnThermalHeadroomListener

class LIBBINDER_EXPORTED IThermalHeadroomListenerDelegator : public BnThermalHeadroomListener {
public:
  explicit IThermalHeadroomListenerDelegator(const ::android::sp<IThermalHeadroomListener> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IThermalHeadroomListener> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onHeadroomChange(float headroom, float forecastHeadroom, int32_t forecastSeconds, const ::std::vector<float>& thresholds) override {
    return _aidl_delegate->onHeadroomChange(headroom, forecastHeadroom, forecastSeconds, thresholds);
  }
private:
  ::android::sp<IThermalHeadroomListener> _aidl_delegate;
};  // class IThermalHeadroomListenerDelegator
}  // namespace os
}  // namespace android
