/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalService.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalService.aidl ./out ./out/android/os/IThermalService.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/os/IThermalService.h>
#include <android/os/BnThermalEventListener.h>
#include <android/os/BnThermalHeadroomListener.h>
#include <android/os/BnThermalService.h>
#include <android/os/BnThermalStatusListener.h>
#include <binder/Delegate.h>


namespace android {
namespace os {
class LIBBINDER_EXPORTED BnThermalService : public ::android::BnInterface<IThermalService> {
public:
  static constexpr uint32_t TRANSACTION_registerThermalEventListener = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  static constexpr uint32_t TRANSACTION_registerThermalEventListenerWithType = ::android::IBinder::FIRST_CALL_TRANSACTION + 1;
  static constexpr uint32_t TRANSACTION_unregisterThermalEventListener = ::android::IBinder::FIRST_CALL_TRANSACTION + 2;
  static constexpr uint32_t TRANSACTION_getCurrentTemperatures = ::android::IBinder::FIRST_CALL_TRANSACTION + 3;
  static constexpr uint32_t TRANSACTION_getCurrentTemperaturesWithType = ::android::IBinder::FIRST_CALL_TRANSACTION + 4;
  static constexpr uint32_t TRANSACTION_registerThermalStatusListener = ::android::IBinder::FIRST_CALL_TRANSACTION + 5;
  static constexpr uint32_t TRANSACTION_registerThermalStatusListenerForDevice = ::android::IBinder::FIRST_CALL_TRANSACTION + 6;
  static constexpr uint32_t TRANSACTION_unregisterThermalStatusListener = ::android::IBinder::FIRST_CALL_TRANSACTION + 7;
  static constexpr uint32_t TRANSACTION_getCurrentThermalStatus = ::android::IBinder::FIRST_CALL_TRANSACTION + 8;
  static constexpr uint32_t TRANSACTION_getCurrentThermalStatusForDevice = ::android::IBinder::FIRST_CALL_TRANSACTION + 9;
  static constexpr uint32_t TRANSACTION_getCurrentCoolingDevices = ::android::IBinder::FIRST_CALL_TRANSACTION + 10;
  static constexpr uint32_t TRANSACTION_getCurrentCoolingDevicesWithType = ::android::IBinder::FIRST_CALL_TRANSACTION + 11;
  static constexpr uint32_t TRANSACTION_getThermalHeadroom = ::android::IBinder::FIRST_CALL_TRANSACTION + 12;
  static constexpr uint32_t TRANSACTION_getThermalHeadroomThresholds = ::android::IBinder::FIRST_CALL_TRANSACTION + 13;
  static constexpr uint32_t TRANSACTION_registerThermalHeadroomListener = ::android::IBinder::FIRST_CALL_TRANSACTION + 14;
  static constexpr uint32_t TRANSACTION_unregisterThermalHeadroomListener = ::android::IBinder::FIRST_CALL_TRANSACTION + 15;
  explicit BnThermalService();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnThermalService

class LIBBINDER_EXPORTED IThermalServiceDelegator : public BnThermalService {
public:
  explicit IThermalServiceDelegator(const ::android::sp<IThermalService> &impl) : _aidl_delegate(impl) {}

  ::android::sp<IThermalService> getImpl() { return _aidl_delegate; }
  ::android::binder::Status registerThermalEventListener(const ::android::sp<::android::os::IThermalEventListener>& listener, bool* _aidl_return) override {
    ::android::sp<::android::os::IThermalEventListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::os::IThermalEventListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->registerThermalEventListener(_listener, _aidl_return);
  }
  ::android::binder::Status registerThermalEventListenerWithType(const ::android::sp<::android::os::IThermalEventListener>& listener, int32_t type, bool* _aidl_return) override {
    ::android::sp<::android::os::IThermalEventListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::os::IThermalEventListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->registerThermalEventListenerWithType(_listener, type, _aidl_return);
  }
  ::android::binder::Status unregisterThermalEventListener(const ::android::sp<::android::os::IThermalEventListener>& listener, bool* _aidl_return) override {
    ::android::sp<::android::os::IThermalEventListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::os::IThermalEventListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->unregisterThermalEventListener(_listener, _aidl_return);
  }
  ::android::binder::Status getCurrentTemperatures(::std::vector<::android::os::Temperature>* _aidl_return) override {
    return _aidl_delegate->getCurrentTemperatures(_aidl_return);
  }
  ::android::binder::Status getCurrentTemperaturesWithType(int32_t type, ::std::vector<::android::os::Temperature>* _aidl_return) override {
    return _aidl_delegate->getCurrentTemperaturesWithType(type, _aidl_return);
  }
  ::android::binder::Status registerThermalStatusListener(const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) override {
    ::android::sp<::android::os::IThermalStatusListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::os::IThermalStatusListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->registerThermalStatusListener(_listener, _aidl_return);
  }
  ::android::binder::Status registerThermalStatusListenerForDevice(int32_t deviceId, const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) override {
    ::android::sp<::android::os::IThermalStatusListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::os::IThermalStatusListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->registerThermalStatusListenerForDevice(deviceId, _listener, _aidl_return);
  }
  ::android::binder::Status unregisterThermalStatusListener(const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) override {
    ::android::sp<::android::os::IThermalStatusListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::os::IThermalStatusListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->unregisterThermalStatusListener(_listener, _aidl_return);
  }
  ::android::binder::Status getCurrentThermalStatus(int32_t* _aidl_return) override {
    return _aidl_delegate->getCurrentThermalStatus(_aidl_return);
  }
  ::android::binder::Status getCurrentThermalStatusForDevice(int32_t deviceId, int32_t* _aidl_return) override {
    return _aidl_delegate->getCurrentThermalStatusForDevice(deviceId, _aidl_return);
  }
  ::android::binder::Status getCurrentCoolingDevices(::std::vector<::android::os::CoolingDevice>* _aidl_return) override {
    return _aidl_delegate->getCurrentCoolingDevices(_aidl_return);
  }
  ::android::binder::Status getCurrentCoolingDevicesWithType(int32_t type, ::std::vector<::android::os::CoolingDevice>* _aidl_return) override {
    return _aidl_delegate->getCurrentCoolingDevicesWithType(type, _aidl_return);
  }
  ::android::binder::Status getThermalHeadroom(int32_t forecastSeconds, float* _aidl_return) override {
    return _aidl_delegate->getThermalHeadroom(forecastSeconds, _aidl_return);
  }
  ::android::binder::Status getThermalHeadroomThresholds(::std::vector<float>* _aidl_return) override {
    return _aidl_delegate->getThermalHeadroomThresholds(_aidl_return);
  }
  ::android::binder::Status registerThermalHeadroomListener(const ::android::sp<::android::os::IThermalHeadroomListener>& listener, bool* _aidl_return) override {
    ::android::sp<::android::os::IThermalHeadroomListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::os::IThermalHeadroomListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->registerThermalHeadroomListener(_listener, _aidl_return);
  }
  ::android::binder::Status unregisterThermalHeadroomListener(const ::android::sp<::android::os::IThermalHeadroomListener>& listener, bool* _aidl_return) override {
    ::android::sp<::android::os::IThermalHeadroomListenerDelegator> _listener;
    if (listener) {
      _listener = ::android::sp<::android::os::IThermalHeadroomListenerDelegator>::cast(delegate(listener));
    }
    return _aidl_delegate->unregisterThermalHeadroomListener(_listener, _aidl_return);
  }
private:
  ::android::sp<IThermalService> _aidl_delegate;
};  // class IThermalServiceDelegator
}  // namespace os
}  // namespace android
