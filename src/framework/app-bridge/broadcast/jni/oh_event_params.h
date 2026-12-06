/*
 * oh_event_params.h -- the parameters of OH's own common events that the Java side maps to Android extras
 * (R-ADP-073).  OH publishes usual.event.BATTERY_CHANGED with its battery state as want params
 * (base/powermgr/battery_manager battery_notify.cpp :222-235), not as the adapter's android_extras_json, so the
 * delivery (AdapterEventSubscriber::OnReceiveEvent) passes them on as a flat JSON object of the known keys;
 * adapter.battery.BatteryState keeps the newest, BatteryLogic maps them to the BATTERY_CHANGED extras.
 * Header-only and templated on the Want type: tool/tests/host_battery_test.py drives it with a fake Want.
 */
#ifndef OH_ADAPTER_OH_EVENT_PARAMS_H
#define OH_ADAPTER_OH_EVENT_PARAMS_H

#include <cstdio>
#include <string>

namespace oh_adapter {

constexpr const char* kOhBatteryChangedEvent = "usual.event.BATTERY_CHANGED";

/** A JSON string literal (quotes, backslashes and control characters escaped). */
inline std::string JsonString(const std::string& s) {
    std::string out = "\"";
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out += static_cast<char>(c);
                }
        }
    }
    return out + "\"";
}

/**
 * The OH params of `action` as a flat JSON object, or "" for an event that has none we map.  Only keys the want
 * carries appear (an absent key stays absent: the Java side keeps AOSP's default for it).
 */
template <typename Want>
std::string OhEventParamsJson(const std::string& action, const Want& want) {
    if (action != kOhBatteryChangedEvent) return "";
    static const char* const kInts[] = {"soc", "chargeState", "healthState", "pluggedType", "voltage", "temperature",
                                        "capacityLevel"};
    std::string json = "{";
    bool first = true;
    auto add = [&](const char* key, const std::string& value) {
        if (!first) json += ",";
        first = false;
        json += JsonString(key) + ":" + value;
    };
    for (const char* k : kInts) {
        if (want.HasParameter(k)) add(k, std::to_string(want.GetIntParam(k, 0)));
    }
    if (want.HasParameter("present")) add("present", want.GetBoolParam("present", false) ? "true" : "false");
    if (want.HasParameter("technology")) add("technology", JsonString(want.GetStringParam("technology")));
    return json + "}";
}

}  // namespace oh_adapter

#endif  // OH_ADAPTER_OH_EVENT_PARAMS_H
