/*
 * thermal_service_adapter.cpp
 *
 * See thermal_service_adapter.h.  Hotfix-C minimal surface: tier-A "thermalservice"
 * serving getCurrentThermalStatus (via OhThermalBridge) + getThermalHeadroom (NaN);
 * temperature and cooling-device queries DEVICE_POWER-denied (EX_SECURITY, AOSP parity);
 * per-virtual-device + headroom-thresholds unsupported; ALL listener registration an
 * honest non-crashing "unsupported" failure.  The full listener dispatcher is PR #213.
 */

#include "thermal_service_adapter.h"

// Log macros come from oh_adapter_log.h alone (direct hilog/log.h would expand OH
// log_c.h before the Bionic <syslog.h> guard; see audio_policy_service_adapter.cpp).
#undef LOG_TAG
#undef LOG_DOMAIN
#define LOG_TAG "OH_ThermalSvcAdapter"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

#include <android/CoolingDevice.h>
#include <android/Temperature.h>
#include <android/os/IThermalEventListener.h>
#include <android/os/IThermalHeadroomListener.h>
#include <android/os/IThermalStatusListener.h>
#include <utils/String8.h>

#include <cstdint>
#include <limits>
#include <vector>

namespace adapter {
namespace thermal {

using ::android::String8;
using ::android::binder::Status;
using ::android::os::CoolingDevice;
using ::android::os::IThermalEventListener;
using ::android::os::IThermalHeadroomListener;
using ::android::os::IThermalStatusListener;
using ::android::os::Temperature;

namespace {

// ---- OH ThermalLevel (thermal_level_info.h), mirrors ThermalManagerAdapter.java ----
constexpr int OH_COOL = 0;
constexpr int OH_NORMAL = 1;
constexpr int OH_WARM = 2;
constexpr int OH_HOT = 3;
constexpr int OH_OVERHEATED = 4;
constexpr int OH_WARNING = 5;
constexpr int OH_EMERGENCY = 6;
constexpr int OH_ESCAPE = 7;

// Android PowerManager.THERMAL_STATUS_* values (public API, stable): there is no C++
// PowerManager header, so they are defined here exactly as android.os.PowerManager
// declares them (NONE=0 .. SHUTDOWN=6); ThermalManagerAdapter.java uses the same.
constexpr int STATUS_NONE = 0;
constexpr int STATUS_LIGHT = 1;
constexpr int STATUS_MODERATE = 2;
constexpr int STATUS_SEVERE = 3;
constexpr int STATUS_CRITICAL = 4;
constexpr int STATUS_EMERGENCY = 5;
constexpr int STATUS_SHUTDOWN = 6;

float nanF() { return std::numeric_limits<float>::quiet_NaN(); }

// OH ThermalLevel -> Android THERMAL_STATUS_*.  Monotone non-decreasing; COOL and
// NORMAL both mean "no throttling" = Android NONE (ThermalManagerAdapter.java).
int toAndroidStatus(int ohLevel) {
    switch (ohLevel) {
        case OH_COOL:
        case OH_NORMAL:     return STATUS_NONE;
        case OH_WARM:       return STATUS_LIGHT;
        case OH_HOT:        return STATUS_MODERATE;
        case OH_OVERHEATED: return STATUS_SEVERE;
        case OH_WARNING:    return STATUS_CRITICAL;
        case OH_EMERGENCY:  return STATUS_EMERGENCY;
        case OH_ESCAPE:     return STATUS_SHUTDOWN;
        default:            return STATUS_NONE;   // unknown OH level: a documented gap, not claimed "safe"
    }
}

// AOSP ThermalManagerService gates the temperature and cooling-device queries on
// DEVICE_POWER (signature|privileged) via enforceCallingOrSelfPermission, so a
// third-party app gets a SecurityException (ThermalManagerService.getCurrentTemperatures,
// getCurrentTemperaturesWithType, getCurrentCoolingDevices, getCurrentCoolingDevicesWithType).
// The in-process adapter's caller is ALWAYS the unprivileged app, which never holds
// DEVICE_POWER, so the faithful answer is denial with AOSP's SecurityException.  Status,
// headroom and the (unsupported) listeners stay ungated, exactly as AOSP leaves them;
// Genshin's ADPF path uses only status + headroom, so this is invisible to the crash fix.
Status devicePowerDenied(const char* method) {
    LOGW("%{public}s: requires android.permission.DEVICE_POWER (AOSP signature|privileged); "
         "in-process app caller is unprivileged -> EX_SECURITY", method);
    return Status::fromExceptionCode(
            Status::EX_SECURITY,
            String8("Permission Denial: requires android.permission.DEVICE_POWER"));
}

}  // namespace

// ---------------------------------------------------------------------------
// Process-wide instance
// ---------------------------------------------------------------------------
::android::sp<::android::IBinder> ThermalServiceAdapter::platformBinder() {
    // One object serves every checkService("thermalservice") caller; intentionally
    // LEAKED (new, never deleted) so there is no exit-time teardown to race.
    static ThermalServiceAdapter* sService = [] {
        ThermalServiceAdapter* s = new ThermalServiceAdapter();
        s->incStrong(reinterpret_cast<void*>(&platformBinder));  // held forever (leak)
        return s;
    }();
    return ::android::sp<::android::IBinder>(sService);
}

ThermalServiceAdapter::ThermalServiceAdapter() {
    LOGI("ThermalServiceAdapter constructed (native \"thermalservice\" query route -> OH "
         "thermal SA; listeners unsupported -- see follow-up PR #213)");
}

ThermalServiceAdapter::~ThermalServiceAdapter() = default;

// ------------------------------------------------------------------ A: status

Status ThermalServiceAdapter::getCurrentThermalStatus(int32_t* _aidl_return) {
    // Per call: getThermalLevel() acquires the OH thermal SA proxy afresh (no cache), so
    // a service that is absent or has died returns false.  AOSP's
    // ThermalManagerService.getCurrentThermalStatus returns mStatus (default
    // THERMAL_STATUS_NONE) + OK when the HAL is not ready; match that parity for an API
    // apps call rather than surfacing an error (surfacing OH-absent as an error is
    // deferred to the dispatcher follow-up PR #213 / a T-card, R-ADP-100).
    int ohLevel = 0;
    int status;
    if (OhThermalBridge::getThermalLevel(&ohLevel)) {
        status = toAndroidStatus(ohLevel);
        LOGI("getCurrentThermalStatus -> %{public}d (OH level=%{public}d)", status, ohLevel);
    } else {
        status = STATUS_NONE;
        LOGW("getCurrentThermalStatus: OH thermal SA not ready -> NONE + OK "
             "(AOSP HAL-not-ready parity)");
    }
    if (_aidl_return != nullptr) *_aidl_return = status;
    return Status::ok();
}

Status ThermalServiceAdapter::getCurrentThermalStatusForDevice(int32_t deviceId,
                                                               int32_t* _aidl_return) {
    // AOSP gates the per-virtual-device path on the deviceAwareThermalStatus flag and
    // throws UnsupportedOperationException when it is off (its default).  This adapter
    // serves one physical device, so the faithful answer is the flag-off behaviour.
    if (_aidl_return != nullptr) *_aidl_return = STATUS_NONE;
    LOGW("getCurrentThermalStatusForDevice(deviceId=%{public}d): per-device thermal state "
         "unsupported (AOSP flag off) -> EX_UNSUPPORTED_OPERATION", deviceId);
    return Status::fromExceptionCode(Status::EX_UNSUPPORTED_OPERATION);
}

// ------------------------------------------- A: temperatures (DEVICE_POWER-gated)

Status ThermalServiceAdapter::getCurrentTemperatures(::std::vector<Temperature>* _aidl_return) {
    if (_aidl_return != nullptr) _aidl_return->clear();
    return devicePowerDenied("getCurrentTemperatures");
}

Status ThermalServiceAdapter::getCurrentTemperaturesWithType(
        int32_t /*type*/, ::std::vector<Temperature>* _aidl_return) {
    if (_aidl_return != nullptr) _aidl_return->clear();
    return devicePowerDenied("getCurrentTemperaturesWithType");
}

// ------------------------------------------------- B: headroom + cooling

Status ThermalServiceAdapter::getThermalHeadroom(int32_t forecastSeconds, float* _aidl_return) {
    // NaN is part of getThermalHeadroom's published contract for "no forecast
    // available", so callers already handle it; OH has no headroom forecast.  This is
    // the method whose null-manager deref crashed r11 Genshin; a real Bn returning NaN
    // removes the SEGV.  No OH query, no permission gate (AOSP does not gate headroom).
    if (_aidl_return != nullptr) *_aidl_return = nanF();
    LOGW("getThermalHeadroom forecast=%{public}ds (OH has no headroom forecast) -> NaN",
         forecastSeconds);
    return Status::ok();
}

Status ThermalServiceAdapter::getThermalHeadroomThresholds(::std::vector<float>* _aidl_return) {
    // [PARTIAL] OH has no headroom model AT ALL, so the honest answer is permanently
    // EX_UNSUPPORTED_OPERATION (AOSP maps UnsupportedOperationException -> ENOSYS when the
    // thresholds flag is off).  This DIVERGES from AOSP's HAL-readiness path (which throws
    // IllegalStateException -> EPIPE when the HAL is merely not-ready): OH's thresholds are
    // not HAL-not-ready, they do not exist.  Genshin uses getThermalHeadroom (NaN), not
    // thresholds, so this is invisible to the crash fix; full HAL-readiness parity is a
    // follow-up (PR #213 / T-card).
    if (_aidl_return != nullptr) _aidl_return->clear();
    LOGW("getThermalHeadroomThresholds (OH has no headroom model) -> EX_UNSUPPORTED_OPERATION");
    return Status::fromExceptionCode(Status::EX_UNSUPPORTED_OPERATION);
}

Status ThermalServiceAdapter::getCurrentCoolingDevices(
        ::std::vector<CoolingDevice>* _aidl_return) {
    if (_aidl_return != nullptr) _aidl_return->clear();
    return devicePowerDenied("getCurrentCoolingDevices");
}

Status ThermalServiceAdapter::getCurrentCoolingDevicesWithType(
        int32_t /*type*/, ::std::vector<CoolingDevice>* _aidl_return) {
    if (_aidl_return != nullptr) _aidl_return->clear();
    return devicePowerDenied("getCurrentCoolingDevicesWithType");
}

// ------------------------------------------------- listeners: honest unsupported
//
// Hotfix-C minimal surface (R-ADP-100 [PARTIAL]): the full status/temperature listener
// dispatcher is the follow-up PR #213.  Here every listener entry point returns an
// honest "unsupported" failure -- register -> false, unregister -> false.  This is
// NON-crashing and contract-clean: AThermal_registerThermalStatusListener =
// manager->addStatusListener, which maps our !success to EPIPE, while
// AThermal_acquireManager still returns a valid manager (the tier-A object is non-null),
// so only the listener call fails -- exactly as on an AOSP device whose thermal service
// rejects listeners.  Genshin's ADPF path never registers a thermal listener (impact-scan:
// acquireManager + getCurrentThermalStatus + getThermalHeadroom + releaseManager only).

Status ThermalServiceAdapter::registerThermalStatusListener(
        const ::android::sp<IThermalStatusListener>& /*listener*/, bool* _aidl_return) {
    if (_aidl_return != nullptr) *_aidl_return = false;
    LOGW("[PARTIAL] registerThermalStatusListener unsupported in the hotfix-C minimal route "
         "(listener dispatcher is follow-up PR #213) -> false");
    return Status::ok();
}

Status ThermalServiceAdapter::registerThermalStatusListenerForDevice(
        int32_t deviceId, const ::android::sp<IThermalStatusListener>& /*listener*/,
        bool* _aidl_return) {
    if (_aidl_return != nullptr) *_aidl_return = false;
    LOGW("registerThermalStatusListenerForDevice(deviceId=%{public}d): per-device thermal state "
         "unsupported (AOSP flag off) -> EX_UNSUPPORTED_OPERATION", deviceId);
    return Status::fromExceptionCode(Status::EX_UNSUPPORTED_OPERATION);
}

Status ThermalServiceAdapter::unregisterThermalStatusListener(
        const ::android::sp<IThermalStatusListener>& /*listener*/, bool* _aidl_return) {
    if (_aidl_return != nullptr) *_aidl_return = false;
    LOGI("[PARTIAL] unregisterThermalStatusListener (none were registered) -> false");
    return Status::ok();
}

// Thermal EVENT listeners deliver TEMPERATURES, which AOSP gates on DEVICE_POWER exactly like the
// temperature queries (ThermalManagerService.registerThermalEventListener* enforce DEVICE_POWER);
// the in-process app caller never holds it, so the faithful result is denial (EX_SECURITY) -- not
// the "unsupported" of the (ungated) status/headroom listeners.  Genshin registers no listeners.
Status ThermalServiceAdapter::registerThermalEventListener(
        const ::android::sp<IThermalEventListener>& /*listener*/, bool* _aidl_return) {
    if (_aidl_return != nullptr) *_aidl_return = false;
    return devicePowerDenied("registerThermalEventListener");
}

Status ThermalServiceAdapter::registerThermalEventListenerWithType(
        const ::android::sp<IThermalEventListener>& /*listener*/, int32_t /*type*/,
        bool* _aidl_return) {
    if (_aidl_return != nullptr) *_aidl_return = false;
    return devicePowerDenied("registerThermalEventListenerWithType");
}

Status ThermalServiceAdapter::unregisterThermalEventListener(
        const ::android::sp<IThermalEventListener>& /*listener*/, bool* _aidl_return) {
    if (_aidl_return != nullptr) *_aidl_return = false;
    return devicePowerDenied("unregisterThermalEventListener");
}

Status ThermalServiceAdapter::registerThermalHeadroomListener(
        const ::android::sp<IThermalHeadroomListener>& /*listener*/, bool* _aidl_return) {
    // OH has no headroom source, so there is never a change to report; the minimal
    // route does not track headroom listeners (follow-up PR #213).
    if (_aidl_return != nullptr) *_aidl_return = false;
    LOGW("[PARTIAL] registerThermalHeadroomListener unsupported (OH has no headroom source; "
         "follow-up PR #213) -> false");
    return Status::ok();
}

Status ThermalServiceAdapter::unregisterThermalHeadroomListener(
        const ::android::sp<IThermalHeadroomListener>& /*listener*/, bool* _aidl_return) {
    if (_aidl_return != nullptr) *_aidl_return = false;
    LOGI("[PARTIAL] unregisterThermalHeadroomListener (none were registered) -> false");
    return Status::ok();
}

}  // namespace thermal
}  // namespace adapter
