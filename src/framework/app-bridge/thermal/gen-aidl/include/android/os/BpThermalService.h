/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/IThermalService.cpp.d --ninja -Iframeworks/native/services/powermanager/include -Iframeworks/base/core/java/android/os -t --min_sdk_version=platform_apis -Iframeworks/base/core/java/ frameworks/base/core/java/android/os/IThermalService.aidl ./out ./out/android/os/IThermalService.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <utils/Errors.h>
#include <android/os/IThermalService.h>

namespace android {
namespace os {
class LIBBINDER_EXPORTED BpThermalService : public ::android::BpInterface<IThermalService> {
public:
  explicit BpThermalService(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpThermalService() = default;
  ::android::binder::Status registerThermalEventListener(const ::android::sp<::android::os::IThermalEventListener>& listener, bool* _aidl_return) override;
  ::android::binder::Status registerThermalEventListenerWithType(const ::android::sp<::android::os::IThermalEventListener>& listener, int32_t type, bool* _aidl_return) override;
  ::android::binder::Status unregisterThermalEventListener(const ::android::sp<::android::os::IThermalEventListener>& listener, bool* _aidl_return) override;
  ::android::binder::Status getCurrentTemperatures(::std::vector<::android::os::Temperature>* _aidl_return) override;
  ::android::binder::Status getCurrentTemperaturesWithType(int32_t type, ::std::vector<::android::os::Temperature>* _aidl_return) override;
  ::android::binder::Status registerThermalStatusListener(const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) override;
  ::android::binder::Status registerThermalStatusListenerForDevice(int32_t deviceId, const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) override;
  ::android::binder::Status unregisterThermalStatusListener(const ::android::sp<::android::os::IThermalStatusListener>& listener, bool* _aidl_return) override;
  ::android::binder::Status getCurrentThermalStatus(int32_t* _aidl_return) override;
  ::android::binder::Status getCurrentThermalStatusForDevice(int32_t deviceId, int32_t* _aidl_return) override;
  ::android::binder::Status getCurrentCoolingDevices(::std::vector<::android::os::CoolingDevice>* _aidl_return) override;
  ::android::binder::Status getCurrentCoolingDevicesWithType(int32_t type, ::std::vector<::android::os::CoolingDevice>* _aidl_return) override;
  ::android::binder::Status getThermalHeadroom(int32_t forecastSeconds, float* _aidl_return) override;
  ::android::binder::Status getThermalHeadroomThresholds(::std::vector<float>* _aidl_return) override;
  ::android::binder::Status registerThermalHeadroomListener(const ::android::sp<::android::os::IThermalHeadroomListener>& listener, bool* _aidl_return) override;
  ::android::binder::Status unregisterThermalHeadroomListener(const ::android::sp<::android::os::IThermalHeadroomListener>& listener, bool* _aidl_return) override;
};  // class BpThermalService
}  // namespace os
}  // namespace android
