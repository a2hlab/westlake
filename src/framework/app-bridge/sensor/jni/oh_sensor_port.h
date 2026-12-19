/*
 * oh_sensor_port.h — plain-C++ facade over OpenHarmony SA 3601 (SensorService).
 *
 * Isolates OH IPC/SAMGR headers (OHOS::MessageParcel, OHOS::IRemoteObject,
 * OHOS::SystemAbilityManagerClient) from AOSP sensor headers (<sensor/Sensor.h>,
 * <sensor/BitTube.h>, <hardware/sensors.h>).
 */
#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace adapter {
namespace sensor {

// Wire-compatible subset of OHOS::Sensors::Sensor (base/sensors/sensor).
struct OhSensorInfo {
    int32_t sensorId = 0;
    int32_t sensorTypeId = 0;
    std::string name;
    std::string vendor;
    std::string firmwareVersion;
    std::string hardwareVersion;
    float maxRange = 0.0f;
    float resolution = 0.0f;
    float power = 0.0f;
    uint32_t flags = 0;
    int32_t fifoMaxEventCount = 0;
    int64_t minSamplePeriodNs = 0;
    int64_t maxSamplePeriodNs = 0;
    int32_t deviceId = 0;
    int32_t location = 0;
    bool isMockSensor = false;
};

// Binary-exact layout of OHOS::Sensors::SensorData (sensor_data_event.h)
// delivered by OH SensorService over the AF_UNIX SOCK_SEQPACKET channel.
constexpr uint32_t kOhSensorMaxDataLen = 64;
struct OhSensorData {
    int32_t sensorTypeId;
    int32_t version;
    int64_t timestamp;
    int32_t option;
    int32_t mode;
    uint8_t data[kOhSensorMaxDataLen];
    uint32_t dataLen;
    int32_t deviceId;
    int32_t sensorId;
    int32_t location;
};
static_assert(sizeof(OhSensorData) == 104, "OhSensorData must match OH 7.0 SensorData layout");

// Query all live hardware sensors registered with OH SA 3601 SensorService.
// Returns an empty vector if SA 3601 is unreachable or exposes zero sensors.
std::vector<OhSensorInfo> QueryOhSensorList();

// Active OH SA 3601 data channel (AF_UNIX SOCK_SEQPACKET socketpair) for one
// Android ISensorEventConnection.
class OhSensorChannel {
public:
    virtual ~OhSensorChannel() = default;

    // Allocates socketpair + registers with OH SA 3601 via TransferDataChannel.
    // Returns nullptr if SA 3601 is unavailable or refuses registration.
    static std::unique_ptr<OhSensorChannel> Create();

    virtual int GetReceiveFd() const = 0;
    virtual ssize_t ReceiveData(OhSensorData* out, size_t maxCount) = 0;
    virtual bool EnableSensor(int32_t deviceId, int32_t sensorTypeId, int32_t sensorId,
                              int32_t location, int64_t samplingPeriodNs,
                              int64_t maxReportDelayNs) = 0;
    virtual bool DisableSensor(int32_t deviceId, int32_t sensorTypeId, int32_t sensorId,
                               int32_t location) = 0;
    virtual void Destroy() = 0;
};

}  // namespace sensor
}  // namespace adapter
