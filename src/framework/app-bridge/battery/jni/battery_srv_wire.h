/*
 * battery_srv_wire.h -- OH's battery state read the way @ohos.batteryInfo reads it (R-ADP-073, part B), as the flat
 * JSON object oh_event_params.h makes of usual.event.BATTERY_CHANGED (same keys), so adapter.battery.BatteryState
 * takes one shape from both.
 *
 * Wire format: a port of the idl_tool proxy of base/powermgr/battery_manager/services/zidl/IBatterySrv.idl
 * (battery_srv_proxy.cpp, generated from that file, md5 bb3a2d0124be52f5f818cc2e3dc746f6): interface token
 * u"OHOS.PowerMgr.IBatterySrv", synchronous SendRequest of the IBatterySrvIpcCode, reply = ErrCode (int32) then the
 * value (int32 / uint32 / bool written as int32 / String16).  Only the getters BatteryService answers a normal app
 * are asked; total / remain energy and the remaining charge time answer -1 to a non-system caller, and the config
 * calls are system-only (battery_service.cpp).
 *
 * Unlike BatterySrvClient, which folds a failed call into an in-range value (present true, temperature 10.0 °C,
 * technology "Invalid"), a key whose call failed is left out, and so is OH's -1 "invalid" answer
 * (INVALID_BATT_INT_VALUE: the service's own fallback when the HDI read fails) for voltage and the currents -- a
 * genuine -1 µA reads as unsupported.  A capacity of -1 is passed on: it is what the battery event carries too, and
 * BatteryLogic reads soc -1 as "level unknown" on both paths (a read and an event must agree).  Units are the HDI's: the sysfs power_supply values as read
 * (voltage µV, current µA, temperature 0.1 °C), which is what AOSP's health HAL reports as well.
 * Header-only and templated on the reply type: tool/tests/host_battery_test.py drives it with a fake reply.
 */
#ifndef OH_ADAPTER_BATTERY_SRV_WIRE_H
#define OH_ADAPTER_BATTERY_SRV_WIRE_H

#include <cstdint>
#include <string>

#include "oh_event_params.h"   // JsonString

namespace oh_adapter {

// IBatterySrvIpcCode (ibattery_srv.h, generated)
enum BatterySrvCode : uint32_t {
    kGetCapacity = 0,
    kGetChargingStatus = 1,
    kGetHealthStatus = 2,
    kGetPluggedType = 3,
    kGetVoltage = 4,
    kGetPresent = 5,
    kGetBatteryTemperature = 6,
    kGetTechnology = 7,
    kGetCapacityLevel = 8,
    kGetCurrentAverage = 11,
    kGetNowCurrent = 12,
};

constexpr const char16_t* kBatterySrvDescriptor = u"OHOS.PowerMgr.IBatterySrv";
constexpr int32_t kInvalidBattInt = -1;   // battery_info.h INVALID_BATT_INT_VALUE

/** UTF-16 -> UTF-8 (unpaired surrogates become U+FFFD). */
inline std::string Utf16ToUtf8(const std::u16string& s) {
    std::string out;
    for (size_t i = 0; i < s.size(); ++i) {
        uint32_t c = s[i];
        if (c >= 0xD800 && c <= 0xDBFF && i + 1 < s.size() && s[i + 1] >= 0xDC00 && s[i + 1] <= 0xDFFF) {
            c = 0x10000 + ((c - 0xD800) << 10) + (s[++i] - 0xDC00);
        } else if (c >= 0xD800 && c <= 0xDFFF) {
            c = 0xFFFD;
        }
        if (c < 0x80) {
            out += static_cast<char>(c);
        } else if (c < 0x800) {
            out += static_cast<char>(0xC0 | (c >> 6));
            out += static_cast<char>(0x80 | (c & 0x3F));
        } else if (c < 0x10000) {
            out += static_cast<char>(0xE0 | (c >> 12));
            out += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
            out += static_cast<char>(0x80 | (c & 0x3F));
        } else {
            out += static_cast<char>(0xF0 | (c >> 18));
            out += static_cast<char>(0x80 | ((c >> 12) & 0x3F));
            out += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
            out += static_cast<char>(0x80 | (c & 0x3F));
        }
    }
    return out;
}

/**
 * The battery state as a flat JSON object ("{}" when nothing could be read).  `send(code, reply)` does one
 * synchronous request with the interface token and returns SendRequest's result (0 = sent); `failures` counts the
 * calls that did not answer.
 */
template <typename Reply, typename Send>
std::string BatteryInfoJson(Send send, int* failures) {
    std::string json = "{";
    bool first = true;
    int failed = 0;
    auto add = [&](const char* key, const std::string& value) {
        if (!first) json += ",";
        first = false;
        json += JsonString(key) + ":" + value;
    };
    // One request; true when it was sent and the service answered ERR_OK (the value follows in `reply`).
    auto ask = [&](uint32_t code, Reply& reply) {
        if (send(code, reply) != 0 || reply.ReadInt32() != 0) {
            ++failed;
            return false;
        }
        return true;
    };
    struct IntKey { uint32_t code; const char* key; bool isUnsigned; bool invalidIsUnset; };
    static const IntKey kInts[] = {
        {kGetCapacity, "soc", false, false},   // -1 passed on: unknown level, as the event says it
        {kGetChargingStatus, "chargeState", true, false},
        {kGetHealthStatus, "healthState", true, false},
        {kGetPluggedType, "pluggedType", true, false},
        {kGetVoltage, "voltage", false, true},
        {kGetBatteryTemperature, "temperature", false, false},
        {kGetCapacityLevel, "capacityLevel", true, false},
        {kGetNowCurrent, "nowCurrent", false, true},
        {kGetCurrentAverage, "currentAverage", false, true},
    };
    for (const IntKey& k : kInts) {
        Reply reply;
        if (!ask(k.code, reply)) continue;
        int64_t v = k.isUnsigned ? static_cast<int64_t>(reply.ReadUint32()) : static_cast<int64_t>(reply.ReadInt32());
        if (k.invalidIsUnset && v == kInvalidBattInt) continue;
        add(k.key, std::to_string(v));
    }
    {
        Reply reply;
        if (ask(kGetPresent, reply)) add("present", reply.ReadInt32() == 1 ? "true" : "false");
    }
    {
        Reply reply;
        if (ask(kGetTechnology, reply)) add("technology", JsonString(Utf16ToUtf8(reply.ReadString16())));
    }
    if (failures != nullptr) *failures = failed;
    return json + "}";
}

}  // namespace oh_adapter

#endif  // OH_ADAPTER_BATTERY_SRV_WIRE_H
