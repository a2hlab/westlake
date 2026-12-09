// SensorServerAdapter — in-process "sensorservice" (sensor_adapter_design_v2.html ch5).
// Subclasses the real AOSP BnSensorServer: ISensorServer is a hand-written
// binder interface whose Bn/onTransact and vtables are compiled into
// libsensor.so with a public header (<sensor/ISensorServer.h>) — so unlike
// the audio adapters there is no gen-aidl vendoring here.
// S1 scope: publish a live binder so SensorManager::waitForSensorService
// (SensorManager.cpp:116-137) returns instead of timing out into the
// LOG_ALWAYS_FATAL abort (SensorManager.cpp:162), and answer getSensorList
// with an empty-but-safe vector (nativeGetSensorAtIndex returns false at
// count==0, android_hardware_SensorManager.cpp:223).  Real OH-backed sensor
// enumeration is S1.5 (SA 3601 via libsensor_agent).  All other methods:
// honest 规范报错, never fake success.
#pragma once

#include <sensor/ISensorServer.h>

namespace adapter {
namespace sensor {

class SensorServerAdapter : public ::android::BnSensorServer {
public:
    SensorServerAdapter();

    // ---- S1 real subset (empty-but-convergent) ----
    ::android::Vector<::android::Sensor> getSensorList(
            const ::android::String16& opPackageName) override;
    ::android::Vector<::android::Sensor> getDynamicSensorList(
            const ::android::String16& opPackageName) override;
    ::android::Vector<::android::Sensor> getRuntimeSensorList(
            const ::android::String16& opPackageName, int deviceId) override;
    int32_t isDataInjectionEnabled() override;
    // AOSP 17: replay / HAL-bypass replay injection modes (never entered here)
    int32_t isReplayDataInjectionEnabled() override;
    int32_t isHalBypassReplayDataInjectionEnabled() override;
    // AOSP 17: frozen-pid event-suspension listener (no such mechanism here)
    ::android::status_t registerClientListener(
            const ::android::sp<::android::hardware::sensor::ISensorClientListener>& listener) override;

    // ---- honest 规范报错 ----
    ::android::sp<::android::ISensorEventConnection> createSensorEventConnection(
            const ::android::String8& packageName, int mode,
            const ::android::String16& opPackageName,
            const ::android::String16& attributionTag) override;
    ::android::sp<::android::ISensorEventConnection> createSensorDirectConnection(
            const ::android::String16& opPackageName, int deviceId, uint32_t size,
            int32_t type, int32_t format, const native_handle_t* resource) override;
    int setOperationParameter(int32_t handle, int32_t type,
            const ::android::Vector<float>& floats,
            const ::android::Vector<int32_t>& ints) override;
    ::android::status_t shellCommand(int in, int out, int err,
            ::android::Vector<::android::String16>& args) override;
};

}  // namespace sensor
}  // namespace adapter
