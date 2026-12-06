#include "apk_isolated_facts.h"
#include "apk_manifest_parser.h"

#include <array>
#include <iostream>
#include <map>
#include <set>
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
            isolatedSwitch = on;
            splits.clear();
            decisions[on ? "on" : "off"] = AdapterCheckApkSet(members, splits, abi, oh_adapter_apk_isolated_facts);
        }
        splits.clear();
        decisions["on_mismatched_installer"] = AdapterCheckApkSet(members, splits, abi, nullptr);
        const json gate{{"gate_package", package}, {"decisions", decisions}};
        std::cout << gate.dump() << '\n';
    }
}
