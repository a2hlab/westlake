/*
 * thermal_service_adapter.h
 *
 * In-process native tier-A "thermalservice": subclasses the AOSP-generated
 * ::android::os::BnThermalService and answers the QUERY surface of IThermalService
 * by routing to the OpenHarmony thermal_manager service via OhThermalBridge.
 *
 * Why this exists (thermal_native_route_design_v1.html §1): libandroid's NDK
 * AThermal_* path (used by libmiHoYoAndroidADPF) resolves "thermalservice" through
 * OhNativeServiceManager::checkService.  While that name was tier C the lookup
 * returned nullptr, createAThermalManager returned nullptr, and
 * AThermal_getThermalHeadroom dereferenced a null manager at offset 0 -> SIGSEGV
 * (r11 Genshin, UnityMain).  Promoting the name to tier A and serving this Bn object
 * (non-null checkService) removes the crash.
 *
 * SCOPE (hotfix-C minimal, PR split 2026-11-22): Genshin's ADPF path imports exactly
 * four AThermal_* symbols -- acquireManager + getCurrentThermalStatus + getThermalHeadroom
 * + releaseManager (impact-scan) -- so this adapter implements the status + headroom
 * queries and honestly reports the rest:
 *   - getCurrentThermalStatus -> OH thermal level mapped to THERMAL_STATUS_*; when the OH
 *     thermal SA is absent/not-ready, OK + NONE (AOSP ThermalManagerService HAL-not-ready
 *     parity), never a crash or an error for this API;
 *   - getThermalHeadroom -> NaN (OH has no headroom forecast; NaN is the published
 *     "no forecast" contract, and is the exact method whose null-manager deref
 *     crashed r11 -- a real Bn returning NaN removes the SEGV);
 *   - getThermalHeadroomThresholds / per-virtual-device methods -> EX_UNSUPPORTED_OPERATION;
 *   - getCurrentTemperatures* / getCurrentCoolingDevices* -> EX_SECURITY (AOSP gates these
 *     on DEVICE_POWER (signature|privileged); the in-process app caller never holds it);
 *   - ALL listener registration (status / event / headroom) returns an honest
 *     "unsupported" failure -- register -> false, unregister -> false.  This is
 *     contract-clean and NON-crashing: AThermal_registerThermalStatusListener returns
 *     addStatusListener's EPIPE, acquireManager still hands back a valid manager, and
 *     only the listener call fails, exactly as on an AOSP device whose thermal
 *     service rejects listeners.  Genshin never registers a thermal listener, so this
 *     is invisible to the crash fix ([PARTIAL], R-ADP-100).
 * The full listener dispatcher (status/temperature callbacks fanned out from OH
 * watches) is the follow-up PR #213 ("thermal: listener dispatcher").  There is NO
 * dispatcher, NO queue, NO OH watch, and NO stub here.
 *
 * OH liveness: OhThermalBridge acquires the thermal SA proxy per call (no cache, no
 * death recipient) and holds a strong local ref across the OH IPC (null-safe); an absent
 * SA or a failed call maps to AOSP's HAL-not-ready result (status -> NONE + OK).
 *
 * Design: thermal_native_route_design_v1.html §8 (minimal hotfix-C surface).
 */
#ifndef ADAPTER_THERMAL_THERMAL_SERVICE_ADAPTER_H
#define ADAPTER_THERMAL_THERMAL_SERVICE_ADAPTER_H

#include <android/os/BnThermalService.h>
#include <binder/IBinder.h>
#include <utils/StrongPointer.h>

#include "oh_thermal_bridge.h"

namespace adapter {
namespace thermal {

class ThermalServiceAdapter : public ::android::os::BnThermalService {
public:
    // Process-wide instance as a libbinder IBinder (what OhNativeServiceManager hands
    // to checkService("thermalservice") callers).  BnThermalService is a BBinder, so
    // the adapter IS an IBinder; the returned sp keeps the one process-wide object
    // alive.  The singleton is intentionally LEAKED (new, never deleted) so there is
    // no exit-time teardown to race.
    static ::android::sp<::android::IBinder> platformBinder();

    ThermalServiceAdapter();
    ~ThermalServiceAdapter() override;

    // -- IThermalService (16 methods, order follows the generated header) ------
    ::android::binder::Status registerThermalEventListener(
            const ::android::sp<::android::os::IThermalEventListener>& listener,
            bool* _aidl_return) override;
    ::android::binder::Status registerThermalEventListenerWithType(
            const ::android::sp<::android::os::IThermalEventListener>& listener, int32_t type,
            bool* _aidl_return) override;
    ::android::binder::Status unregisterThermalEventListener(
            const ::android::sp<::android::os::IThermalEventListener>& listener,
            bool* _aidl_return) override;
    ::android::binder::Status getCurrentTemperatures(
            ::std::vector<::android::os::Temperature>* _aidl_return) override;
    ::android::binder::Status getCurrentTemperaturesWithType(
            int32_t type, ::std::vector<::android::os::Temperature>* _aidl_return) override;
    ::android::binder::Status registerThermalStatusListener(
            const ::android::sp<::android::os::IThermalStatusListener>& listener,
            bool* _aidl_return) override;
    ::android::binder::Status registerThermalStatusListenerForDevice(
            int32_t deviceId, const ::android::sp<::android::os::IThermalStatusListener>& listener,
            bool* _aidl_return) override;
    ::android::binder::Status unregisterThermalStatusListener(
            const ::android::sp<::android::os::IThermalStatusListener>& listener,
            bool* _aidl_return) override;
    ::android::binder::Status getCurrentThermalStatus(int32_t* _aidl_return) override;
    ::android::binder::Status getCurrentThermalStatusForDevice(
            int32_t deviceId, int32_t* _aidl_return) override;
    ::android::binder::Status getCurrentCoolingDevices(
            ::std::vector<::android::os::CoolingDevice>* _aidl_return) override;
    ::android::binder::Status getCurrentCoolingDevicesWithType(
            int32_t type, ::std::vector<::android::os::CoolingDevice>* _aidl_return) override;
    ::android::binder::Status getThermalHeadroom(int32_t forecastSeconds,
                                                 float* _aidl_return) override;
    ::android::binder::Status getThermalHeadroomThresholds(
            ::std::vector<float>* _aidl_return) override;
    ::android::binder::Status registerThermalHeadroomListener(
            const ::android::sp<::android::os::IThermalHeadroomListener>& listener,
            bool* _aidl_return) override;
    ::android::binder::Status unregisterThermalHeadroomListener(
            const ::android::sp<::android::os::IThermalHeadroomListener>& listener,
            bool* _aidl_return) override;
};

}  // namespace thermal
}  // namespace adapter

#endif  // ADAPTER_THERMAL_THERMAL_SERVICE_ADAPTER_H
