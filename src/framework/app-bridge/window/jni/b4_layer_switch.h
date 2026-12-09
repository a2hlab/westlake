/*
 * B-4 layer-surface switch (PHASE1-DESIGN.md D-4): whether a SurfaceView BLAST
 * layer of this app gets its own OH layer surface, or keeps the C1 answer (no
 * surface, "[PARTIAL] B-4 pending").
 *
 * Two OH parameters, read at each attach, so a change applies at the next
 * surface creation without a reboot:
 *   persist.oh_adapter.b4layer      unset / "" / "default" / "on": the layer path
 *                                   (the default); "off": C1 for every app;
 *                                   anything else: the default, reported as
 *                                   unrecognised.  Case-insensitive ("OFF" is off:
 *                                   a kill switch must not fail open on case).  OH
 *                                   cannot delete a persist parameter, so
 *                                   "default" is the way back.
 *   persist.oh_adapter.b4layer.off  a comma-separated package list put back on C1
 *                                   (spaces around names ignored, empty entries
 *                                   skipped, exact and case-sensitive match, as
 *                                   package names are); unset / "" / "default":
 *                                   no package (so a package literally named
 *                                   "default" cannot be listed alone).  At most 95 bytes: about four
 *                                   typical package names.
 * A value of PARAM_VALUE_LEN_MAX (96, base/startup/init syspara/parameter.h:29)
 * bytes or more cannot have come through `param set` whole: it is refused and
 * the parameter counts as unset, and the decision says so.
 * Plain data, no OH types: tool/tests/host_b4_layer_switch_test.py compiles it.
 */
#ifndef OH_ADAPTER_B4_LAYER_SWITCH_H
#define OH_ADAPTER_B4_LAYER_SWITCH_H

#include <cstddef>
#include <string>

namespace oh_adapter {

constexpr const char kB4LayerParam[] = "persist.oh_adapter.b4layer";
constexpr const char kB4LayerOffParam[] = "persist.oh_adapter.b4layer.off";
constexpr size_t kOhParamValueLenMax = 96;   // PARAM_VALUE_LEN_MAX, the terminating NUL included

struct B4LayerDecision {
    bool layer;             // true: attach a layer surface; false: the C1 answer
    const char* why;        // for the attach log line
};

inline std::string B4Lower(std::string s)
{
    for (char& c : s) {
        if (c >= 'A' && c <= 'Z') {
            c = static_cast<char>(c - 'A' + 'a');
        }
    }
    return s;
}

inline std::string B4Trim(const std::string& s)
{
    size_t b = 0;
    size_t e = s.size();
    while (b < e && (s[b] == ' ' || s[b] == '\t')) {
        ++b;
    }
    while (e > b && (s[e - 1] == ' ' || s[e - 1] == '\t')) {
        --e;
    }
    return s.substr(b, e - b);
}

// True when `pkg` is one of the list's entries.
inline bool B4PackageListed(const std::string& list, const std::string& pkg)
{
    if (pkg.empty()) {
        return false;
    }
    size_t start = 0;
    while (start <= list.size()) {
        size_t comma = list.find(',', start);
        if (comma == std::string::npos) {
            comma = list.size();
        }
        if (B4Trim(list.substr(start, comma - start)) == pkg) {
            return true;
        }
        start = comma + 1;
    }
    return false;
}

inline B4LayerDecision DecideB4Layer(const std::string& mainRaw, const std::string& offRaw, const std::string& pkg)
{
    const bool mainTooLong = mainRaw.size() >= kOhParamValueLenMax;
    const std::string mainVal = mainTooLong ? std::string() : B4Lower(B4Trim(mainRaw));
    if (mainVal == "off") {
        return {false, "off (persist.oh_adapter.b4layer=off)"};
    }
    const bool offTooLong = offRaw.size() >= kOhParamValueLenMax;
    const std::string offVal = offTooLong ? std::string() : B4Trim(offRaw);
    if (B4Lower(offVal) != "default" && B4PackageListed(offVal, pkg)) {
        return {false, "off (package in persist.oh_adapter.b4layer.off)"};
    }
    if (mainTooLong || offTooLong) {
        return {true, "on (a b4layer parameter of 96+ bytes refused, counted as unset)"};
    }
    if (!mainVal.empty() && mainVal != "on" && mainVal != "default") {
        return {true, "on (persist.oh_adapter.b4layer unrecognised, default)"};
    }
    return {true, "on"};
}

}  // namespace oh_adapter

#endif  // OH_ADAPTER_B4_LAYER_SWITCH_H
