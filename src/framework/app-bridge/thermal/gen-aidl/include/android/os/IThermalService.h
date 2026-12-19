/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalService.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalService.aidl ./out ./out/android/os/IThermalService.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/CoolingDevice.h>
#include <android/Temperature.h>
#include <android/os/IThermalEventListener.h>
#include <android/os/IThermalHeadroomListener.h>
#include <android/os/IThermalStatusListener.h>
#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <cstdint>
#include <utils/StrongPointer.h>
#include <vector>

namespace android::os {
class IThermalEventListener;
class IThermalHeadroomListener;
class IThermalStatusListener;
}  // namespace android::os
namespace android {
namespace os {
class LIBBINDER_EXPORTED IThermalServiceDelegator;

class LIBBINDER_EXPORTED IThermalService : public ::android::IInterface {
public:
  typedef IThermalServiceDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(ThermalService)
  virtual ::android::binder::Status registerThermalEventListener(const ::android::sp<::android::os::IThermalEventListener>& listener, bool* _aidl_return) = 0;
  virtual ::android::binder::Status registerThermalEventListenerWithType(const ::android::sp<::android::os::IThermalEventListener>& listener, int32_t type, bool* _aidl_return) = 0;
  virtual ::android::binder::Status unregisterThermalEventListener(const ::android::sp<::android::os::IThermalEventListener>& listener, bool* _aidl_return) = 0;
  virtual ::android::binder::Status getCurrentTemperatures(::std::vector<::android::os::Temperature>* _aidl_return) = 0;
  virtual ::android::binder::Status getCurrentTemperaturesWithType(int32_t type, ::std::vector<::android::os::Temperature>* _aidl_return) = 0;
  virtual ::android::binder::Status registerThermalStatusListener(const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) = 0;
  virtual ::android::binder::Status registerThermalStatusListenerForDevice(int32_t deviceId, const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) = 0;
  virtual ::android::binder::Status unregisterThermalStatusListener(const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) = 0;
  virtual ::android::binder::Status getCurrentThermalStatus(int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getCurrentThermalStatusForDevice(int32_t deviceId, int32_t* _aidl_return) = 0;
  virtual ::android::binder::Status getCurrentCoolingDevices(::std::vector<::android::os::CoolingDevice>* _aidl_return) = 0;
  virtual ::android::binder::Status getCurrentCoolingDevicesWithType(int32_t type, ::std::vector<::android::os::CoolingDevice>* _aidl_return) = 0;
  virtual ::android::binder::Status getThermalHeadroom(int32_t forecastSeconds, float* _aidl_return) = 0;
  virtual ::android::binder::Status getThermalHeadroomThresholds(::std::vector<float>* _aidl_return) = 0;
  virtual ::android::binder::Status registerThermalHeadroomListener(const ::android::sp<::android::os::IThermalHeadroomListener>& listener, bool* _aidl_return) = 0;
  virtual ::android::binder::Status unregisterThermalHeadroomListener(const ::android::sp<::android::os::IThermalHeadroomListener>& listener, bool* _aidl_return) = 0;
};  // class IThermalService

class LIBBINDER_EXPORTED IThermalServiceDefault : public IThermalService {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status registerThermalEventListener(const ::android::sp<::android::os::IThermalEventListener>& /*listener*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerThermalEventListenerWithType(const ::android::sp<::android::os::IThermalEventListener>& /*listener*/, int32_t /*type*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status unregisterThermalEventListener(const ::android::sp<::android::os::IThermalEventListener>& /*listener*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getCurrentTemperatures(::std::vector<::android::os::Temperature>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getCurrentTemperaturesWithType(int32_t /*type*/, ::std::vector<::android::os::Temperature>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerThermalStatusListener(const ::android::sp<::android::os::IThermalStatusListener>& /*listener*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerThermalStatusListenerForDevice(int32_t /*deviceId*/, const ::android::sp<::android::os::IThermalStatusListener>& /*listener*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status unregisterThermalStatusListener(const ::android::sp<::android::os::IThermalStatusListener>& /*listener*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getCurrentThermalStatus(int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getCurrentThermalStatusForDevice(int32_t /*deviceId*/, int32_t* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getCurrentCoolingDevices(::std::vector<::android::os::CoolingDevice>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getCurrentCoolingDevicesWithType(int32_t /*type*/, ::std::vector<::android::os::CoolingDevice>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getThermalHeadroom(int32_t /*forecastSeconds*/, float* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status getThermalHeadroomThresholds(::std::vector<float>* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status registerThermalHeadroomListener(const ::android::sp<::android::os::IThermalHeadroomListener>& /*listener*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
  ::android::binder::Status unregisterThermalHeadroomListener(const ::android::sp<::android::os::IThermalHeadroomListener>& /*listener*/, bool* /*_aidl_return*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class IThermalServiceDefault
}  // namespace os
}  // namespace android
