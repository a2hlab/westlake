#include "apk_isolated_facts.h"
#include "apk_manifest_parser.h"

#include <array>
#include <iostream>
#include <map>
#include <set>
#include <type_traits>
#include <vector>
#include <nlohmann/json.hpp>

static bool isolatedSwitch;

namespace OHOS::system {
bool GetBoolParameter(const std::string &, bool fallback)
{
    return isolatedSwitch || fallback;
}
}

#include "oh_adapter_log.h"
#define BMS_TAG_INSTALLER 0
#define LOG_E LOGE
#define LOG_I LOGI
#define LOG_W LOGW
#include "checkset.inc"

template <typename Check>
static bool CheckWithPolicy(Check check, const std::vector<AdapterApkMember> &members,
    std::vector<const AdapterApkMember *> &splits, std::string &abi, AdapterFactsFn facts, bool enabled)
{
    if constexpr (std::is_invocable_v<Check, decltype(members), decltype(splits), decltype(abi), AdapterFactsFn, bool>) {
        return check(members, splits, abi, facts, enabled);
    } else {
        // Historical source trees sample their independent property through the test stub.
        isolatedSwitch = enabled;
        return check(members, splits, abi, facts);
    }
}

int main(int argc, char **argv)
{
    using nlohmann::json;
    std::map<std::string, std::vector<AdapterApkMember>> packages;
    for (int i = 1; i < argc; ++i) {
        std::array<char, 4096> output {};
        oh_adapter::ApkManifestParser::ManifestData manifest;
        if (oh_adapter_apk_isolated_facts(argv[i], output.data(), output.size()) != 0 ||
            !oh_adapter::ApkManifestParser::Parse(argv[i], manifest)) {
            std::cerr << "manifest read failed: " << argv[i] << '\n';
            return 1;
        }
        auto facts = json::parse(output.data());
        facts["package"] = manifest.packageName;
        facts["versionCode"] = manifest.versionCode;
        facts["versionCodeMajor"] = manifest.versionCodeMajor;
        facts["ordinaryIsolatedSplits"] = manifest.isolatedSplits;
        facts["ordinarySplitName"] = manifest.splitName;
        packages[manifest.packageName].emplace_back(argv[i], json{
            {"bundleName", manifest.packageName}, {"splitName", manifest.splitName},
            {"configForSplit", manifest.configForSplit}, {"isolatedSplits", manifest.isolatedSplits},
            {"versionCode", manifest.versionCode}, {"versionCodeMajor", manifest.versionCodeMajor},
        });
        std::cout << facts.dump() << '\n';
    }
    for (const auto &[package, members] : packages) {
        std::vector<const AdapterApkMember *> splits;
        std::string abi;
        json decisions;
        for (bool on : {false, true}) {
            splits.clear();
            decisions[on ? "on" : "off"] = CheckWithPolicy(
                AdapterCheckApkSet, members, splits, abi, oh_adapter_apk_isolated_facts, on);
        }
        splits.clear();
        decisions["on_mismatched_installer"] = CheckWithPolicy(AdapterCheckApkSet, members, splits, abi, nullptr, true);
        const json gate{{"gate_package", package}, {"decisions", decisions}};
        std::cout << gate.dump() << '\n';
    }
}
