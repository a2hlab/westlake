// SensorServerAdapter — in-process "sensorservice" backed by OH SA 3601.
// Subclasses the real AOSP BnSensorServer (libsensor.so) and bridges live
// hardware sensors (getSensorList + createSensorEventConnection over BitTube)
// via oh_sensor_port (OH SA 3601 SensorService).
#pragma once

#include <sensor/ISensorServer.h>

#include <mutex>
#include <vector>

#include "oh_sensor_port.h"

namespace adapter {
namespace sensor {

class SensorServerAdapter : public ::android::BnSensorServer {
public:
    struct MappedSensor {
        int32_t handle = 0;
        int32_t androidType = 0;
        OhSensorInfo oh;
    };

    SensorServerAdapter();

    ::android::Vector<::android::Sensor> getSensorList(
            const ::android::String16& opPackageName) override;
    ::android::Vector<::android::Sensor> getDynamicSensorList(
            const ::android::String16& opPackageName) override;
    ::android::Vector<::android::Sensor> getRuntimeSensorList(
            const ::android::String16& opPackageName, int deviceId) override;
    int32_t isDataInjectionEnabled() override;
    int32_t isReplayDataInjectionEnabled() override;
    int32_t isHalBypassReplayDataInjectionEnabled() override;
    ::android::status_t registerClientListener(
            const ::android::sp<::android::hardware::sensor::ISensorClientListener>& listener) override;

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

    bool lookupByHandle(int32_t handle, MappedSensor* out) const;
    bool lookupByOhKey(int32_t deviceId, int32_t ohTypeId, int32_t ohSensorId,
                       MappedSensor* out) const;

private:
    void ensureSensorsLoadedLocked() const;

    mutable std::mutex mLock;
    mutable bool mLoaded = false;
    mutable std::vector<MappedSensor> mMapped;
};

}  // namespace sensor
}  // namespace adapter
