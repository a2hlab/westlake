/*
 * oh_thermal_bridge.h
 *
 * Plain-C++ (NO JNI) reusable core for the hotfix-C minimal thermal route: the OH
 * thermal_manager thermal-level query only.  No watch / subscribe / sink lives here;
 * the listener-dispatcher is the follow-up PR #213.
 *
 * Model (PR #219, Copilot ruling 2026-11-23 -- match AOSP, no liveness machinery):
 * each call acquires the OH thermal system-ability proxy directly and per call
 * (samgr CheckSystemAbility(POWER_MANAGER_THERMAL_SERVICE_ID) + iface_cast<IThermalSrv>),
 * holds that sptr as a LOCAL strong ref across the OH IPC -- so a concurrent SA death
 * cannot null the proxy under the call (null-safe, no crash) -- and holds NO lock across
 * the IPC.  There is NO cached proxy, NO death recipient and NO generation: liveness is
 * simply "does CheckSystemAbility return the SA right now", re-evaluated every call.
 * ThermalMgrClient is deliberately NOT used (its private thermalSrv_ is deref'd unlocked
 * and can null between Connect() and the virtual call -- an in-kit crash we cannot fix
 * from outside the pinned prebuilt kit).
 *
 * getThermalLevel() returns false when the SA is absent or the call fails; the adapter
 * then returns AOSP's HAL-not-ready result (OK + THERMAL_STATUS_NONE), exactly as a real
 * AOSP device whose thermal HAL is not ready -- never a crash, never an error for an API
 * apps call.  Surfacing OH-absent as an explicit error is deferred to the dispatcher
 * follow-up PR #213 / a T-card.  getThermalHeadroom needs no OH query (always NaN); the
 * temperature / cooling query paths are DEVICE_POWER-gated in the adapter and never reach
 * OH, so the bridge only needs the level query.
 *
 * Design: thermal_native_route_design_v1.html §8 (minimal hotfix-C surface).
 */
#ifndef ADAPTER_THERMAL_OH_THERMAL_BRIDGE_H
#define ADAPTER_THERMAL_OH_THERMAL_BRIDGE_H

namespace adapter {
namespace thermal {

// Thin facade over the OH thermal system ability (level query only).  Stateless: every
// call re-acquires the SA proxy; no process-wide cache lives here.
class OhThermalBridge {
public:
    // OH ThermalLevel (COOL=0..ESCAPE=7) into *outLevel.  Acquires the thermal SA proxy
    // per call (samgr CheckSystemAbility + iface_cast<IThermalSrv>) and holds a strong
    // local ref across the OH IPC with NO lock held, so a concurrent SA death cannot null
    // the proxy mid-call.  Returns false when the SA is absent or the call fails (the
    // adapter then returns AOSP's HAL-not-ready result: OK + NONE, never a crash).
    static bool getThermalLevel(int* outLevel);
};

}  // namespace thermal
}  // namespace adapter

#endif  // ADAPTER_THERMAL_OH_THERMAL_BRIDGE_H
