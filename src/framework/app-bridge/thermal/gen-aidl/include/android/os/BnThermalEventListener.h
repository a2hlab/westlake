/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalEventListener.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalEventListener.aidl ./out ./out/android/os/IThermalEventListener.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/os/IThermalEventListener.h>
#include <android/os/BnThermalEventListener.h>
#include <binder/Delegate.h>


namespace android {
namespace os {
class LIBBINDER_EXPORTED BnThermalEventListener : public ::android::BnInterface<IThermalEventListener> {
public:
  static constexpr uint32_t TRANSACTION_notifyThrottling = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  explicit BnThermalEventListener();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnThermalEventListener

class LIBBINDER_EXPORTED IThermalEventListenerDelegator : public BnThermalEventListener {
public:
  explicit IThermalEventListenerDelegator(const ::android::sp<IThermalEventListener> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IThermalEventListener> getImpl() { return _aidl_delegate; }
  ::android::binder::Status notifyThrottling(const ::android::os::Temperature& temperature) override {
    return _aidl_delegate->notifyThrottling(temperature);
  }
private:
  ::android::sp<IThermalEventListener> _aidl_delegate;
};  // class IThermalEventListenerDelegator
}  // namespace os
}  // namespace android
