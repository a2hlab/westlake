/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalStatusListener.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalStatusListener.aidl ./out ./out/android/os/IThermalStatusListener.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/os/IThermalStatusListener.h>
#include <android/os/BnThermalStatusListener.h>
#include <binder/Delegate.h>


namespace android {
namespace os {
class LIBBINDER_EXPORTED BnThermalStatusListener : public ::android::BnInterface<IThermalStatusListener> {
public:
  static constexpr uint32_t TRANSACTION_onStatusChange = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  explicit BnThermalStatusListener();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnThermalStatusListener

class LIBBINDER_EXPORTED IThermalStatusListenerDelegator : public BnThermalStatusListener {
public:
  explicit IThermalStatusListenerDelegator(const ::android::sp<IThermalStatusListener> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IThermalStatusListener> getImpl() { return _aidl_delegate; }
  ::android::binder::Status onStatusChange(int32_t status) override {
    return _aidl_delegate->onStatusChange(status);
  }
private:
  ::android::sp<IThermalStatusListener> _aidl_delegate;
};  // class IThermalStatusListenerDelegator
}  // namespace os
}  // namespace android
