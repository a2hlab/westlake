// See sensor_server_adapter.h for scope; design sensor_adapter_design_v2.html ch5.

#include "sensor_server_adapter.h"

#include <sensor/ISensorEventConnection.h>
#include <sensor/Sensor.h>
#include <utils/Errors.h>
#include <utils/String16.h>
#include <utils/String8.h>

#include "hilog/log.h"
#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#define LOG_TAG "OH_SensorServer"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define ALOGI(...) LOGI(__VA_ARGS__)
#define ALOGE(...) LOGE(__VA_ARGS__)

namespace adapter {
namespace sensor {

using ::android::ISensorEventConnection;
using ::android::Sensor;
using ::android::sp;
using ::android::status_t;
using ::android::String16;
using ::android::String8;
using ::android::Vector;

SensorServerAdapter::SensorServerAdapter() {
    ALOGI("SensorServerAdapter constructed (S1)");
}

// ============================ S1 real subset ============================

// Empty-but-convergent: assertStateLocked (SensorManager.cpp:177) accepts a
// 0-count list (malloc(0) is non-null on bionic) and nativeGetSensorAtIndex
// (android_hardware_SensorManager.cpp:223) returns false at index>=count, so
// SystemSensorManager ends up with an empty mFullSensorsList and
// registerListener returns false for every (null) sensor.  S1.5 populates
// this from OH SA 3601 GetAllSensors (DAYU200: one MXC6655XA accelerometer).
Vector<Sensor> SensorServerAdapter::getSensorList(const String16& /*opPackageName*/) {
    ALOGI("getSensorList: 0 sensors (S1 transitional; S1.5 -> OH SA 3601 GetAllSensors)");
    return Vector<Sensor>();
}

Vector<Sensor> SensorServerAdapter::getDynamicSensorList(const String16& /*opPackageName*/) {
    return Vector<Sensor>();
}

Vector<Sensor> SensorServerAdapter::getRuntimeSensorList(const String16& /*opPackageName*/,
                                                         int /*deviceId*/) {
    return Vector<Sensor>();
}

// Honest zero: data injection is genuinely not enabled here.
int32_t SensorServerAdapter::isDataInjectionEnabled() {
    return 0;
}
// AOSP SensorService answers "current operating mode == that injection mode"
// (SensorService::isReplayDataInjectionEnabled / ...HalBypass...); this adapter
// offers no injection mode, the same answer as isDataInjectionEnabled.
int32_t SensorServerAdapter::isReplayDataInjectionEnabled() {
    return 0;
}

int32_t SensorServerAdapter::isHalBypassReplayDataInjectionEnabled() {
    return 0;
}

// AOSP 17 ISensorClientListener: lets SensorService tell a client its event
// delivery is suspended while its pid is frozen.  SensorService itself answers
// INVALID_OPERATION when that feature is off; the adapter has no frozen-pid
// suspension, so it gives the same answer (no app-side caller in AOSP 17).
status_t SensorServerAdapter::registerClientListener(
        const sp<::android::hardware::sensor::ISensorClientListener>& listener) {
    if (listener == nullptr) {
        return ::android::BAD_VALUE;
    }
    ALOGI("[NO-EQUIV] registerClientListener: no frozen-pid event suspension in the sensor adapter");
    return ::android::INVALID_OPERATION;
}

// ==================== honest 规范报错 ====================
// Unreachable while getSensorList is empty (SensorManager::createEventQueue
// is only entered with a real Sensor in hand); if a caller gets here anyway
// the failure is visible, never a fake success.

sp<ISensorEventConnection> SensorServerAdapter::createSensorEventConnection(
        const String8& /*packageName*/, int /*mode*/, const String16& /*opPackageName*/,
        const String16& /*attributionTag*/) {
    ALOGE("createSensorEventConnection: unsupported in sensor adapter (honest 规范报错)");
    return nullptr;
}

sp<ISensorEventConnection> SensorServerAdapter::createSensorDirectConnection(
        const String16& /*opPackageName*/, int /*deviceId*/, uint32_t /*size*/,
        int32_t /*type*/, int32_t /*format*/, const native_handle_t* /*resource*/) {
    ALOGE("createSensorDirectConnection: unsupported in sensor adapter (honest 规范报错)");
    return nullptr;
}

int SensorServerAdapter::setOperationParameter(int32_t /*handle*/, int32_t /*type*/,
                                               const Vector<float>& /*floats*/,
                                               const Vector<int32_t>& /*ints*/) {
    ALOGE("setOperationParameter: unsupported in sensor adapter (honest 规范报错)");
    return ::android::INVALID_OPERATION;
}

status_t SensorServerAdapter::shellCommand(int /*in*/, int /*out*/, int /*err*/,
                                           Vector<String16>& /*args*/) {
    ALOGE("shellCommand: unsupported in sensor adapter (honest 规范报错)");
    return ::android::INVALID_OPERATION;
}

}  // namespace sensor
}  // namespace adapter
