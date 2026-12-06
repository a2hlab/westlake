#include <algorithm>
#include <map>
#include <set>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>
#include <nlohmann/json.hpp>

using nlohmann::json;

namespace {
constexpr char PAGE_GENERATION_METADATA[] = "ohAdapter.pageGeneration";
constexpr int ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR = 4;
#define LOG_E(...) ((void)0)
using AdapterApkMember = std::pair<std::string, json>;
#include "bms_ordering.inc"

// Shapes needed by the installed PAGE loop. The harness does not run libbms.
enum class LaunchMode { DEFAULT };
enum class DisplayOrientation { DEFAULT };
enum class AbilityType { PAGE };
struct Metadata {
    std::string name;
    std::string value;
};
struct Skill {
    std::vector<std::string> actions;
    std::vector<std::string> entities;
};
struct InnerAbilityInfo {
    std::string name, bundleName, moduleName, package, applicationName, label;
    LaunchMode launchMode;
    DisplayOrientation orientation;
    bool visible, enabled, isLauncherAbility;
    std::string kind;
    AbilityType type;
    std::string codePath, deviceId, iconPath;
    unsigned iconId, labelId, startWindowBackgroundId, startWindowIconId;
    std::vector<Metadata> metadata;
    std::string hapPath, resourcePath;
    std::vector<Skill> skills;
    std::string process;
};
struct FixtureBundleInfo {
    json entries = json::object();

    void InsertAbilitiesInfo(const std::string& key, const InnerAbilityInfo& ability)
    {
        if (entries.contains(key)) {
            throw std::runtime_error("duplicate ability key");
        }
        entries[key] = {{"bundle", ability.bundleName}, {"process", ability.process}};
        for (const auto& meta : ability.metadata) {
            if (meta.name == PAGE_GENERATION_METADATA) entries[key]["generation"] = meta.value;
        }
    }
};
}  // namespace

int projectBms(const char* inputPath, bool pageActive)
{
    std::ifstream input(inputPath);
    const auto j = json::parse(input);
    const auto pkg = j.at("bundleName").get<std::string>();
    const auto pageGeneration = j.value("pageGeneration", std::string());
    constexpr bool gmsMember = false; // GSA is outside the GMS/GSF shared UID.
    const auto deployedDir = j.at("deployedDir").get<std::string>();
    const std::string entryHapPath = "/host-fixture/entry.hap";
    const std::vector<const AdapterApkMember *> adapterSplits;
    struct { std::string mainAbility, entryAbilityKey; } moduleInfo;
    FixtureBundleInfo innerBundleInfo;
#include "bms_projection.inc"
    std::cout << innerBundleInfo.entries.dump() << std::endl;
    return 0;
}
