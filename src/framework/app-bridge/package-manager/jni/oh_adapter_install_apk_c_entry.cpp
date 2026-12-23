/*
 * oh_adapter_install_apk_c_entry.cpp
 *
 * Stable C ABI entry point that libbms (Route C) dlsym()s after detecting a
 * .apk path in BundleInstaller::Install. Bridges to ApkInstaller::DeployApk.
 *
 * Why a separate translation unit:
 *   The C++ class methods on ApkInstaller / ApkManifestParser are mangled
 *   (clang Itanium ABI). Across toolchain refreshes the mangled names can
 *   shift; libbms can't safely dlsym a mangled name. This one C entry stays
 *   stable forever:
 *     extern "C" int oh_adapter_install_apk(const char* apkPath, int userId);
 *
 * Why not in apk_installer.cpp directly:
 *   Keeps the C bridge surface clean and isolated from the C++ implementation
 *   so future swaps of the implementation class don't risk touching ABI.
 */

#include "apk_installer.h"
#include "apk_manifest_parser.h"
#include "apk_page_process.h"
#include "apk_read_view.h"
#include "apk_xuser_grant.h"
#include "arsc_resolver.h"   // ResolveSplashSpec (starting window theme rules)
#include "axml_parser.h"
#include "json_utf8.h"         // JsonFindInvalidUtf8 (a manifest string dump() would refuse)
#include "permission_mapper.h"

#include <dirent.h>
#include <sys/stat.h>
#include <hilog/log.h>
#include <nlohmann/json.hpp>
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#undef LOG_DOMAIN
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#undef LOG_TAG
#define LOG_TAG "OH_AdapterApkEntry"

#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define ENTRY_LOGI(...) LOGI(__VA_ARGS__)
#define ENTRY_LOGW(...) LOGW(__VA_ARGS__)
#define ENTRY_LOGE(...) LOGE(__VA_ARGS__)

// Retain the old ABI for older clients, but never deploy outside BMS.
extern "C" int oh_adapter_install_apk(const char *, int)
{
    return -1;
}

// ============================================================================
// V2 entry: same as v1 but writes manifest+deploy info as JSON to caller buffer
// for libbms to use when registering the bundle in BMS BundleDataMgr.
// ============================================================================
//
// outJsonBuf must be a writable buffer of at least 8KB. On success, JSON is
// written NUL-terminated. Returns the same status codes as v1 (0=success,
// negative=failure); -5 = the APK zip could not be scanned.  -4
// (INSTALL_FAILED_NO_MATCHING_ABIS: native libs present, none for a device ABI)
// only when no JSON buffer is given: on the libbms path (#131) every member
// reports nativeAbis / nativeAbiScan / supportedAbis and AdapterCheckApkSet takes
// the NO_MATCHING_ABIS decision for the whole APK set.
//
// #131 fields (base and split members): splitName ("" for the base),
// configForSplit / isFeatureSplit (split), isolatedSplits (base),
// versionCodeMajor, nativeAbis, nativeAbiScan (none|matched|no_match),
// supportedAbis.  A split member's JSON carries only the identity, version,
// path and ABI fields (see the split branch below), plus abilities for feature splits.
//
// JSON schema (minimum viable for BMS to register a launchable app):
// {
//   "bundleName": "com.example.helloworld",
//   "versionCode": 1,
//   "versionName": "1.0",
//   "appLabel": "Hello World",
//   "appClassName": "com.example.helloworld.HelloApp",
//   "deployedApkPath": "/data/app/android/<pkg>/base.apk",
//   "deployedDir": "/data/app/android/<pkg>",
//   "uid": 13736,
//   "gid": 13736,
//   "minSdkVersion": 21,
//   "targetSdkVersion": 33,
//   "abilities": [
//     { "name":"com.example.helloworld.MainActivity",
//       "label":"...", "isMainAbility":true,
//       "actions":["android.intent.action.MAIN"],
//       "categories":["android.intent.category.LAUNCHER"] },
//     ...
//   ]
// }

// 2026-07-01: Android ActivityInfo.screenOrientation -> OH DisplayOrientation (int).
// Mapping lives here (installAPK / adapter side); the JSON carries the pre-mapped
// OH value so base_bundle_installer only needs a plain read (no mapping logic).
//   LANDSCAPE(0)->1, PORTRAIT(1)->2, REVERSE_LANDSCAPE(8)->4(LANDSCAPE_INVERTED),
//   REVERSE_PORTRAIT(9)->5, SENSOR(4)/FULL_SENSOR(10)->6(AUTO_ROTATION),
//   SENSOR_LANDSCAPE(6)->7, SENSOR_PORTRAIT(7)->8, else->0(UNSPECIFIED).
// See doc/design/core-service/apk_installation_design.html §4.16.
// OH AbilityInfo.launchMode for an Android <activity> (OH LaunchMode: 0 SINGLETON,
// 1 STANDARD, 2 SPECIFIED).  The Android launch modes are applied by the adapter
// from the manifest (InProcessActivityStarter / AppSchedulerBridge
// computeAcceptWantFlag); this value only tells OH how to reuse sessions of the
// ability when it becomes a task root.  AOSP ties a task root to one task per
// component (findTask by root component / single instance) for every mode
// except the document ones, which OH SINGLETON expresses -- including reuse on a
// cold start and across reboot.  Document modes need several sessions of one
// component, keyed by the adapter's task key: SPECIFIED.
//   documentLaunchMode intoExisting(1) / always(2)          -> SPECIFIED
//   singleInstancePerTask(4) with documentLaunchMode always -> SPECIFIED (covered above)
//   everything else (standard, singleTop, singleTask, singleInstance,
//   singleInstancePerTask)                                  -> SINGLETON
// Runtime-only flags (NEW_TASK|MULTIPLE_TASK, NEW_DOCUMENT on a non-document
// activity) cannot be known here; registered as known differences A/B.
static int MapAndroidLaunchModeToOh(int launchMode, int documentLaunchMode) {
    (void)launchMode;
    constexpr int kOhSingleton = 0;
    constexpr int kOhSpecified = 2;
    if (documentLaunchMode == 1 || documentLaunchMode == 2) {
        return kOhSpecified;
    }
    return kOhSingleton;
}

static int MapAndroidScreenOrientationToOh(int a) {
    switch (a) {
        case 0:  return 1;   case 1:  return 2;   case 8:  return 4;   case 9:  return 5;
        case 4:  return 6;   case 10: return 6;   case 6:  return 7;   case 7:  return 8;
        default: return 0;
    }
}

static std::string PageProcess(const oh_adapter::ApkManifestParser::ManifestData& manifest,
    const oh_adapter::ApkManifestParser::ActivityData& activity)
{
    const auto* target = &activity;
    if (activity.isAlias) {
        target = nullptr;
        for (const auto& candidate : manifest.activities) {
            if (!candidate.isAlias && candidate.name == activity.targetActivity) {
                target = &candidate;
                break;
            }
        }
        if (!target) {
            ENTRY_LOGW("PAGE alias target absent: %{public}s", activity.name.c_str());
            return {};
        }
    }
    const auto& package = manifest.packageName;
    const auto& raw = target->hasProcessName ? target->processName : manifest.appProcessName;
    if (raw.empty() || raw == package) return package;
    const auto process = raw.front() == ':' ? package + raw : raw;
    if (process == package + ":googleapp") return process;
    ENTRY_LOGI("PAGE process outside pilot scope for %{public}s", activity.name.c_str());
    return {};
}

static nlohmann::json BuildAbilities(const std::string &path,
    const oh_adapter::ApkManifestParser::ManifestData &manifest, bool pageEnabled = false)
{
    // entry.hap materializes only the base APK's starting-window resources.
    oh_adapter::SplashPlan splashPlan;
    if (manifest.splitName.empty()) {
        try {
            oh_adapter::ApkInstaller::BuildSplashPlan(path, manifest, splashPlan);
        } catch (...) {
            splashPlan = oh_adapter::SplashPlan();
            ENTRY_LOGW("[Splash] BuildSplashPlan threw; abilities get no splash ids");
        }
    }
    size_t splashIdx = 0;
    nlohmann::json abilitiesJson = nlohmann::json::array();
    for (const auto& ability : manifest.activities) {
        nlohmann::json a;
        a["name"]          = ability.name;
        if (!ability.targetActivity.empty()) {
            a["targetActivity"] = ability.targetActivity;
        }
        if (ability.callerPermissionRequired) {
            a["callerPermissionRequired"] = *ability.callerPermissionRequired;
        }
        a["label"]         = ability.label.empty() ? manifest.appLabel : ability.label;
        if (pageEnabled) a["process"] = PageProcess(manifest, ability);
        // An <activity-alias> launches its target, so the target's modes decide.
        int aliasLaunchMode = ability.launchMode;
        int aliasDocMode = ability.documentLaunchMode;
        if (!ability.targetActivity.empty()) {
            for (const auto& t : manifest.activities) {
                if (t.targetActivity.empty() && t.name == ability.targetActivity) {
                    aliasLaunchMode = t.launchMode;
                    aliasDocMode = t.documentLaunchMode;
                    break;
                }
            }
        }
        a["launchMode"]    = MapAndroidLaunchModeToOh(aliasLaunchMode, aliasDocMode);
        ENTRY_LOGI("[LaunchMode] %{public}s android launchMode=%{public}d "
                   "documentLaunchMode=%{public}d -> OH %{public}d",
                   ability.name.c_str(), aliasLaunchMode, aliasDocMode,
                   a["launchMode"].get<int>());
        a["screenOrientation"] = ability.screenOrientation;
        // 2026-07-01: pre-mapped OH DisplayOrientation value (see helper above).
        // base_bundle_installer reads this key directly into InnerAbilityInfo.orientation.
        a["orientation"]   = MapAndroidScreenOrientationToOh(ability.screenOrientation);
        a["exported"]      = ability.exported;
        if (!manifest.splitName.empty()) {
            a["enabled"] = ability.enabled;
            if (ability.targetUnresolved) a["targetUnresolved"] = true;
            a["exportedDeclared"] = ability.exportedDeclared;
            a["hasIntentFilters"] = std::any_of(ability.intentFilters.begin(), ability.intentFilters.end(),
                [](const auto &filter) {
                    return std::any_of(filter.actions.begin(), filter.actions.end(),
                        [](const auto &action) { return !action.empty(); });
                });
        }
        nlohmann::json actions = nlohmann::json::array();
        nlohmann::json categories = nlohmann::json::array();
        // A launcher entry requires ACTION_MAIN and CATEGORY_LAUNCHER to appear
        // together in the SAME intent-filter -- matching Android's own rule.
        // Testing the union of all filters would mis-flag an activity that has
        // MAIN in one filter and LAUNCHER in another, and testing ACTION_MAIN
        // alone mis-flags every activity that merely declares MAIN (splash
        // trampolines, settings entries).  Both mistakes make BMS pick the
        // wrong mainAbility and publish spurious launcher icons.
        //
        // `actions` / `categories` are still accumulated across all filters:
        // the OH side turns them into a single Skill, which is unaffected.
        bool isMain = false;
        for (const auto& filter : ability.intentFilters) {
            bool hasMain = false;
            bool hasLauncher = false;
            for (const auto& act : filter.actions) {
                actions.push_back(act);
                if (act == "android.intent.action.MAIN") hasMain = true;
            }
            for (const auto& cat : filter.categories) {
                categories.push_back(cat);
                if (cat == "android.intent.category.LAUNCHER") hasLauncher = true;
            }
            // Android's home intent has neither an URI scheme nor a MIME type.
            if (hasMain && hasLauncher && (manifest.splitName.empty() || !filter.hasUriOrMimeConstraint)) {
                isMain = true;
            }
        }
        // android:enabled="false" entries are inert until the app flips them at
        // runtime; they must never be published as the launcher entry.
        isMain = isMain && ability.enabled && (manifest.splitName.empty() || ability.exported);
        a["actions"]       = actions;
        a["categories"]    = categories;
        a["isMainAbility"] = isMain;
        // Starting window (splash) rules, evaluated per Activity from its theme
        // the way ActivityRecord/SplashscreenContentDrawer do at launch time
        // (starting_window_adapter_design.html ch6).  Purely additive: the
        // keys are ignored by a BMS that does not know them, and any failure
        // inside the resolver leaves the Android defaults (show, #FFFFFF, app
        // icon) -- it can never change whether or how the APK installs.
        {
            const uint32_t themeId = static_cast<uint32_t>(
                ability.theme != 0 ? ability.theme : manifest.appTheme);
            const bool havePlan = splashIdx < splashPlan.specs.size();
            const oh_adapter::SplashSpec splash =
                havePlan ? splashPlan.specs[splashIdx] : oh_adapter::SplashSpec();
            const uint32_t bgId = havePlan ? splashPlan.bgIds[splashIdx] : 0u;
            const uint32_t iconId = havePlan ? splashPlan.iconIds[splashIdx] : 0u;
            ++splashIdx;
            char bgHex[16];
            snprintf(bgHex, sizeof(bgHex), "#%08X", splash.bgColor);
            a["splashShow"]          = splash.show;
            a["splashBgColor"]       = std::string(bgHex);
            a["splashIconPreferred"] = splash.iconPreferred;
            a["splashIconPath"]      = splash.iconEntryPath;
            a["splashBgColorId"]     = bgId;     // -> InnerAbilityInfo.startWindowBackgroundId
            a["splashIconId"]        = iconId;   // -> InnerAbilityInfo.startWindowIconId
            // OH ability metadata, decided HERE (adapter policy) and copied
            // verbatim into InnerAbilityInfo.metadata by the BMS patch, which
            // carries no metadata names of its own (2026-11-11 split).
            //   ohAdapter.startingWindow / ohAdapter.splashIconPreferred: the
            //     resolved splash rules above, read by the adapter AMS path.
            //   enable.remove.starting.window: Android removes the starting
            //     window when the app reports its first draw, and the adapter
            //     does exactly that (OhSceneSessionClient::notifyFirstFrame ->
            //     RemoveStartingWindow).  ArkUI WindowScene::
            //     OnAppRemoveStartingWindow honours that request only with this
            //     metadata; otherwise it waits for a buffer on the session's own
            //     surface node, which the adapter never fills (content is on its
            //     SELF_DRAWING child node) -- the starting window then never goes.
            a["metadata"] = nlohmann::json::array({
                nlohmann::json{{"name", "ohAdapter.startingWindow"},
                               {"value", splash.show ? "normal" : "none"}},
                nlohmann::json{{"name", "ohAdapter.splashIconPreferred"},
                               {"value", splash.iconPreferred ? "1" : "0"}},
                nlohmann::json{{"name", "enable.remove.starting.window"}, {"value", "true"}},
            });
            ENTRY_LOGI("[Splash] %{public}s theme=0x%{public}08x show=%{public}d bg=%{public}s "
                       "iconPreferred=%{public}d icon=%{public}s resolved=%{public}d "
                       "bgId=0x%{public}08x iconId=0x%{public}08x",
                       ability.name.c_str(), themeId, splash.show ? 1 : 0, bgHex,
                       splash.iconPreferred ? 1 : 0,
                       splash.iconEntryPath.empty() ? "<app-icon>" : splash.iconEntryPath.c_str(),
                       splash.resolved ? 1 : 0, bgId, iconId);
        }
        abilitiesJson.push_back(a);
    }
    return abilitiesJson;
}

int oh_adapter::BuildApkManifestJson(const char* apkPath, const char* readPath, int userId,
    char* outJsonBuf, int outJsonBufSize, bool pageEnabled, const char* pageGeneration)
{
    if (apkPath == nullptr || apkPath[0] == '\0') {
        ENTRY_LOGE("oh_adapter_install_apk_with_manifest: null/empty apkPath");
        return -1;
    }
    std::string path(apkPath);
    ENTRY_LOGI("oh_adapter_install_apk_with_manifest: path=%{public}s userId=%{public}d",
        path.c_str(), userId);

    oh_adapter::ApkManifestParser::ManifestData manifest;
    if (!oh_adapter::ApkManifestParser::Parse(readPath, manifest)) {
        ENTRY_LOGE("ApkManifestParser::Parse failed for %{public}s", path.c_str());
        return -2;
    }
    if (manifest.packageName.empty()) {
        ENTRY_LOGE("empty packageName from manifest");
        return -3;
    }

    auto hashUid = [](const std::string& s) -> int32_t {
        uint32_t h = 5381;
        for (char c : s) h = ((h << 5) + h) + static_cast<unsigned char>(c);
        return 10000 + static_cast<int32_t>(h % 10000);
    };
    int32_t uid = hashUid(manifest.packageName);
    int32_t gid = uid;

    // Deployment of base.apk + native libs + resources HAP is done by libbms
    // register patch via InstalldClient IPC (installd runs in installs SELinux
    // domain which has write perms on data_app_el*_file). This C entry only
    // parses the APK manifest and reports paths in the JSON that libbms then
    // uses to drive InstalldClient::{CreateBundleDir, Mkdir, CopyFile,
    // ExtractFiles(APK_RESOURCES_HAP)}.
    //
    // Moved out of BMS (foundation domain) because foundation.te grants no
    // write perms on data_app_el1_file / data_app_file — the previous
    // design relied on setenforce 0 which was never a real solution.
    std::string bundleRoot = std::string("/data/app/el1/bundle/public/") + manifest.packageName;
    std::string deployedDir = bundleRoot + "/android";
    std::string deployedApk = deployedDir + "/base.apk";

    // Select primary ABI from the source APK (read-only, safe in foundation).
    // AOSP refuses an APK whose native libs match no device ABI
    // (INSTALL_FAILED_NO_MATCHING_ABIS); installing it anyway only defers the
    // failure to System.loadLibrary in the app process.  #131: the decision is
    // taken for the whole APK set, as AOSP's NativeLibraryHelper.findSupportedAbi
    // does over all code paths -- every member reports the ABIs it carries and
    // libbms (AdapterCheckApkSet) refuses the set when some member has native
    // code but no member has it for a supported ABI.  A caller without the JSON
    // path (no set check behind it) still gets -4, which libbms maps to an error.
    std::string primaryAbi;
    std::vector<std::string> apkAbis;       // lib/<abi>/ directories present in this APK
    std::string nativeAbiScan = "none";     // none | matched | no_match
    {
        using Scan = oh_adapter::ApkInstaller::NativeAbiScan;
        const Scan scan = oh_adapter::ApkInstaller::ScanNativeAbis(readPath, primaryAbi, apkAbis);
        auto joinAbis = [](const std::vector<std::string>& v) {
            std::string s;
            for (const auto& a : v) { if (!s.empty()) s += ","; s += a; }
            return s;
        };
        if (scan == Scan::MATCHED) {
            nativeAbiScan = "matched";
        } else if (scan == Scan::NO_MATCHING_ABIS) {
            nativeAbiScan = "no_match";
            primaryAbi.clear();
            if (outJsonBuf == nullptr || outJsonBufSize <= 0) {
                ENTRY_LOGE("INSTALL_FAILED_NO_MATCHING_ABIS: %{public}s found=[%{public}s] supported=[%{public}s]",
                    manifest.packageName.c_str(), joinAbis(apkAbis).c_str(),
                    joinAbis(oh_adapter::ApkInstaller::GetSupportedAbis()).c_str());
                return -4;
            }
            ENTRY_LOGI("%{public}s%{public}s%{public}s has native libs only for [%{public}s]: decided for the whole set",
                manifest.packageName.c_str(), manifest.splitName.empty() ? "" : " split ",
                manifest.splitName.c_str(), joinAbis(apkAbis).c_str());
        }
        if (scan == Scan::ERROR) {
            ENTRY_LOGE("native ABI scan failed for %{public}s", path.c_str());
            return -5;
        }
        // #131 review R3-5: no_match also leaves primaryAbi empty; it is not pure-Java.
        ENTRY_LOGI("native ABI: %{public}s (apk has [%{public}s])",
            !primaryAbi.empty() ? primaryAbi.c_str()
                : (nativeAbiScan == "no_match" ? "<none for this device>" : "<none, pure-Java>"),
            joinAbis(apkAbis).c_str());
    }

    // Build JSON for libbms to register InnerBundleInfo.
    if (outJsonBuf == nullptr || outJsonBufSize <= 0) {
        ENTRY_LOGI("Skipping JSON serialization (outJsonBuf nullptr)");
        (void)userId;
        return 0;
    }

    // #131: a split member (<manifest split="...">) is not a package of its own.  Report only
    // what libbms needs to place it next to its base (identity for the consistency checks,
    // its native ABI for library extraction) and nothing that would register it as a bundle.
    const auto xuser = oh_adapter::CheckApkXuserGrant(path, manifest.packageName,
        manifest.splitName, manifest.usesPermissions);
    if (xuser.deniedReason != nullptr) {
        ENTRY_LOGW("XUSER_ACL_WITHHELD bundle=%{public}s split=%{public}s reason=%{public}s",
            manifest.packageName.c_str(), manifest.splitName.c_str(), xuser.deniedReason);
    }
    if (!manifest.splitName.empty()) {
        nlohmann::json s;
        s["bundleName"]     = manifest.packageName;
        s["versionCode"]    = manifest.versionCode;
        s["versionCodeMajor"] = manifest.versionCodeMajor;
        s["versionName"]    = manifest.versionName;
        s["splitName"]      = manifest.splitName;
        s["configForSplit"] = manifest.configForSplit;
        s["isFeatureSplit"] = manifest.isFeatureSplit;
        s["srcApkPath"]     = path;
        s["deployedDir"]    = deployedDir;
        s["bundleRoot"]     = bundleRoot;
        s["primaryAbi"]     = primaryAbi;
        s["nativeAbis"]     = apkAbis;          // #131: the set-level ABI decision (AdapterCheckApkSet)
        s["nativeAbiScan"]  = nativeAbiScan;
        s["supportedAbis"]  = oh_adapter::ApkInstaller::GetSupportedAbis();
        if (manifest.isFeatureSplit && manifest.configForSplit.empty()) {
            s["abilities"] = BuildAbilities(readPath, manifest);
            if (manifest.filteredComponentMissingExported) s["filteredComponentMissingExported"] = true;
        }
        std::string bad;
        if (oh_adapter::JsonFindInvalidUtf8(s, bad)) {
            ENTRY_LOGE("MANIFEST_STRING_NOT_UTF8: %{public}s split member, %{public}s is not valid UTF-8",
                path.c_str(), bad.c_str());
            return -7;
        }
        std::string splitStr = s.dump();
        if (static_cast<int>(splitStr.size()) + 1 > outJsonBufSize) {
            return static_cast<int>(splitStr.size()) + 1;  // same resize contract as below
        }
        memcpy(outJsonBuf, splitStr.c_str(), splitStr.size() + 1);
        ENTRY_LOGI("oh_adapter_install_apk_with_manifest: split member pkg=%{public}s split=%{public}s "
                   "configForSplit=%{public}s abi=%{public}s",
            manifest.packageName.c_str(), manifest.splitName.c_str(), manifest.configForSplit.c_str(),
            primaryAbi.empty() ? "<none>" : primaryAbi.c_str());
        return 0;
    }

    nlohmann::json j;
    j["splitName"]        = "";  // #131: base member
    j["isolatedSplits"]   = manifest.isolatedSplits;
    j["bundleName"]       = manifest.packageName;
    if (pageGeneration) j["pageGeneration"] = pageGeneration;
    j["versionCode"]      = manifest.versionCode;
    j["versionCodeMajor"] = manifest.versionCodeMajor;
    j["versionName"]      = manifest.versionName;
    j["appLabel"]         = manifest.appLabel.empty() ? manifest.packageName : manifest.appLabel;
    j["appClassName"]     = manifest.appClassName;
    j["srcApkPath"]       = path;            // caller uses this for InstalldClient::CopyFile src
    j["deployedApkPath"]  = deployedApk;
    j["deployedDir"]      = deployedDir;
    j["bundleRoot"]       = bundleRoot;
    j["entryHapPath"]     = bundleRoot + "/entry.hap";  // synth via ExtractFiles(APK_RESOURCES_HAP)
    j["primaryAbi"]       = primaryAbi;
    j["nativeAbis"]       = apkAbis;        // #131: the set-level ABI decision (AdapterCheckApkSet)
    j["nativeAbiScan"]    = nativeAbiScan;
    j["supportedAbis"]    = oh_adapter::ApkInstaller::GetSupportedAbis();
    // Install-time dexopt ISA: the device runtime's, independent of whether the
    // APK carries native libs (a pure-Java APK still runs in the 64-bit VM).
    j["dexIsa"]           = oh_adapter::ApkInstaller::GetRuntimeIsa();
    j["uid"]              = uid;
    j["gid"]              = gid;
    j["minSdkVersion"]    = manifest.minSdkVersion;
    j["targetSdkVersion"] = manifest.targetSdkVersion;
    if (!manifest.appEnabled) j["applicationEnabled"] = false;
    if (manifest.appCallerPermissionRequired) j["applicationPermissionRequired"] = true;
    if (manifest.splitRequired) j["splitRequired"] = true;
    if (manifest.filteredComponentMissingExported) j["filteredComponentMissingExported"] = true;
    j["debuggable"]       = manifest.debuggable;
    j["useEmbeddedDex"]   = manifest.useEmbeddedDex;

    // Permissions the APK can actually hold, for base_bundle_installer's patched
    // APK branch. BMS needs them at TWO points and had neither:
    //   * AccessTokenKit::AllocHapToken's HapPolicyParams.permStateList — this is
    //     what AMS later checks with VerifyAccessToken(token, INTERNET) before
    //     deciding whether to hand the process supplementary GID 1097. An empty
    //     token means no network, whatever module.json says.
    //   * InnerModuleInfo.requestPermissions — what `bm dump` reports.
    // Writing them into the synthesized entry.hap's module.json is NOT enough:
    // BMS parses that file before installd rewrites it, so it never sees them.
    //
    // systemGrant distinguishes install-time grants from user_grant ones, which
    // must be declared but start denied until a runtime grant.
    {
        oh_adapter::MapDeclaredStats st;
        const auto mapped = oh_adapter::PermissionMapper::MapDeclared(manifest.usesPermissions, &st);
        nlohmann::json permsJson = nlohmann::json::array();
        for (const auto& m : mapped) {
            // "acl": the BMS patch also puts the name into the token's
            // aclRequestedList (declarable, still DENIED until a runtime grant).
            permsJson.push_back(nlohmann::json{{"name", m.name}, {"systemGrant", m.systemGrant},
                                               {"acl", m.acl}});
        }
        if (xuser.grant) {
            permsJson.push_back(nlohmann::json{{"name", oh_adapter::kCrossLocalAccounts},
                {"systemGrant", true}, {"acl", true}});
        }
        j["ohPermissions"] = permsJson;
        ENTRY_LOGI("ohPermissions=%{public}zu (declared=%{public}zu, unmapped=%{public}zu, "
                   "above-normal=%{public}zu, acl=%{public}zu, dup=%{public}zu, levelSource=%{public}s, "
                   "disagreements=%{public}zu)",
                   permsJson.size(), st.declared, st.unmapped, st.aboveNormal, st.acl + xuser.grant, st.duplicates,
                   st.usedDeviceDefs ? "device" : "compiled-in-fallback", st.disagreements);
    }

    j["abilities"] = BuildAbilities(readPath, manifest, pageEnabled);

    // T65: a manifest string that is not valid UTF-8 (a lone UTF-16 surrogate, raw UTF-8 pool bytes) would make
    // dump() throw and end foundation; refuse the APK with -7 instead (libbms: install fails, nothing written).
    std::string bad;
    if (oh_adapter::JsonFindInvalidUtf8(j, bad)) {
        ENTRY_LOGE("MANIFEST_STRING_NOT_UTF8: %{public}s, %{public}s is not valid UTF-8", path.c_str(), bad.c_str());
        return -7;
    }
    std::string jsonStr = j.dump();
    if (static_cast<int>(jsonStr.size()) + 1 > outJsonBufSize) {
        // Buffer too small: return the REQUIRED size (positive) so the caller
        // can resize and call again. No fixed cap; mirrors OH's own dynamic
        // sizing (InnerBundleInfo::ToString -> std::string; ashmem for IPC).
        // Contract: 0 = success, >0 = need this many bytes, <0 = hard error.
        ENTRY_LOGI("JSON output (%{public}zu bytes) exceeds buffer (%{public}d bytes); "
            "requesting resize", jsonStr.size(), outJsonBufSize);
        return static_cast<int>(jsonStr.size()) + 1;
    }
    memcpy(outJsonBuf, jsonStr.c_str(), jsonStr.size() + 1);
    ENTRY_LOGI("oh_adapter_install_apk_with_manifest: deployed pkg=%{public}s uid=%{public}d, "
               "json=%{public}zu bytes, abilities=%{public}zu",
        manifest.packageName.c_str(), uid, jsonStr.size(), manifest.activities.size());
    return 0;
}

extern "C" int oh_adapter_install_apk_with_manifest(
    const char* apkPath, int userId, char* outJsonBuf, int outJsonBufSize)
{
    return oh_adapter::BuildApkManifestJson(apkPath, apkPath, userId, outJsonBuf, outJsonBufSize, false);
}

// ============================================================================
// V3 entry — installd-side resources HAP synthesis (no BMS fs writes required)
// ============================================================================
//
// Called from installd (installs SELinux domain) via InstalldOperator::
// BuildApkResourcesHap after BMS invokes InstalldClient::ExtractFiles with
// extractFileType=APK_RESOURCES_HAP. Runs in installs process context which
// has SELinux write perms on data_app_el*_file and data_app_file, so the
// synthesized HAP can land directly at the caller-specified outHapPath.
//
// Pure transform: APK launcher icon → template merge → output HAP at outHapPath.
// Returns 0 on success, non-zero on failure.
extern "C" int oh_adapter_build_resources_hap(const char* apkPath, const char* outHapPath)
{
    if (apkPath == nullptr || apkPath[0] == '\0') {
        ENTRY_LOGE("oh_adapter_build_resources_hap: null/empty apkPath");
        return -1;
    }
    if (outHapPath == nullptr || outHapPath[0] == '\0') {
        ENTRY_LOGE("oh_adapter_build_resources_hap: null/empty outHapPath");
        return -2;
    }
    ENTRY_LOGI("oh_adapter_build_resources_hap: apk=%{public}s out=%{public}s",
        apkPath, outHapPath);
    if (!oh_adapter::ApkInstaller::ExtractAndPackResourceHap(
            std::string(apkPath), std::string(outHapPath))) {
        ENTRY_LOGE("oh_adapter_build_resources_hap: ExtractAndPackResourceHap failed");
        return -3;
    }
    return 0;
}

// ============================================================================
// V4 entry — installd-side APK native .so extraction
// ============================================================================
//
// Called from installd (installs SELinux domain, write perm on data_app_el*_file)
// via InstalldOperator::ExtractApkNativeLibs after BMS invokes
// InstalldClient::ExtractFiles with extractFileType=APK_NATIVE_LIBS.
//
// Extracts every lib/<abi>/*.so from the APK into outLibDir byte-identical.
// (Direction 2, 2026-08-07: the libdl.so->libbc.so DT_NEEDED rewrite is
// retired — the app process is single-Bionic, libbc.so does not exist.)
// This is the install-time scheme's real landing point — the legacy DeployApk
// path (oh_adapter_install_apk) is never reached under the libbms->installd
// IPC flow.
//
// Returns 0 on success, non-zero on failure.
// =============================================================================
// Install-time dexopt, called from installd (installs domain) after BMS has
// copied base.apk into <bundle>/android/.  Mirrors what AOSP's installd does at
// install time, with the filter AOSP actually ends up using for a first install
// with no profile: "verify".
//
// apkPath must be the DEPLOYED apk (the one ART loads), not the staging copy;
// oatDir must be its sibling oat/<isa>/, or the artifacts are never looked at.
// Failure is non-fatal for the install: the app then runs without the
// verification cache, exactly as it does today.
// =============================================================================
// uid: the bundle uid -- installd used it for the profile directories, the
// engine uses it to find the app's current profiles.  reason: "install" / "bg-dexopt" / "cmdline", the
// AOSP dexopt reason that selects the compiler filter (design 6.4.1).
extern "C" int oh_adapter_dexopt_apk(const char* apkPath, const char* oatDir,
    const char* isa, int uid, const char* reason)
{
    if (apkPath == nullptr || apkPath[0] == '\0' ||
        oatDir == nullptr || oatDir[0] == '\0' ||
        isa == nullptr || isa[0] == '\0') {
        ENTRY_LOGE("oh_adapter_dexopt_apk: null/empty arg");
        return -1;
    }
    const std::string reasonStr = (reason != nullptr && reason[0] != '\0') ? reason : "install";
    ENTRY_LOGI("oh_adapter_dexopt_apk: apk=%{public}s oat=%{public}s isa=%{public}s uid=%{public}d reason=%{public}s",
        apkPath, oatDir, isa, uid, reasonStr.c_str());
    oh_adapter::ApkInstaller installer;
    if (!installer.DexOptDeployedApk(std::string(apkPath), std::string(oatDir),
            std::string(isa), reasonStr, uid)) {
        ENTRY_LOGE("oh_adapter_dexopt_apk: DexOptDeployedApk failed");
        return -2;
    }
    return 0;
}

extern "C" int oh_adapter_extract_native_libs(const char* apkPath,
    const char* outLibDir, const char* abi)
{
    if (apkPath == nullptr || apkPath[0] == '\0' ||
        outLibDir == nullptr || outLibDir[0] == '\0' ||
        abi == nullptr || abi[0] == '\0') {
        ENTRY_LOGE("oh_adapter_extract_native_libs: null/empty arg");
        return -1;
    }
    ENTRY_LOGI("oh_adapter_extract_native_libs: apk=%{public}s out=%{public}s abi=%{public}s",
        apkPath, outLibDir, abi);
    oh_adapter::ApkInstaller installer;
    if (!installer.ExtractNativeLibs(std::string(apkPath),
            std::string(outLibDir), std::string(abi))) {
        ENTRY_LOGE("oh_adapter_extract_native_libs: ExtractNativeLibs failed");
        return -2;
    }
    return 0;
}

namespace {

constexpr uint32_t kAttrAuthorities = 0x01010018;
constexpr size_t kMaxManifestBytes = 16u * 1024u * 1024u;

bool AuthorityListContains(const std::string& rawList, const std::string& target)
{
    size_t start = 0;
    while (start <= rawList.size()) {
        size_t semi = rawList.find(';', start);
        size_t end = (semi == std::string::npos) ? rawList.size() : semi;
        while (start < end && (rawList[start] == ' ' || rawList[start] == '\t' ||
                               rawList[start] == '\r' || rawList[start] == '\n')) {
            ++start;
        }
        while (end > start && (rawList[end - 1] == ' ' || rawList[end - 1] == '\t' ||
                               rawList[end - 1] == '\r' || rawList[end - 1] == '\n')) {
            --end;
        }
        if (end - start == target.size() && rawList.compare(start, end - start, target) == 0) {
            return true;
        }
        if (semi == std::string::npos) {
            break;
        }
        start = semi + 1;
    }
    return false;
}

// Returns: 0 = parsed cleanly and authority absent; 1 = authority present or
// non-string/unresolvable provider authority (fail-closed); -1 = ZIP/AXML error.
int ApkFileHasProviderAuthority(const std::string& apkPath,
    const std::vector<std::string>& allApks, const std::string& authority)
{
    unzFile zip = oh_adapter::OpenApkInput(apkPath.c_str());
    if (zip == nullptr) {
        return -1;
    }
    if (unzLocateFile(zip, "AndroidManifest.xml", 0) != UNZ_OK) {
        unzClose(zip);
        return -1;
    }
    unz_file_info fileInfo{};
    if (unzGetCurrentFileInfo(zip, &fileInfo, nullptr, 0, nullptr, 0, nullptr, 0) != UNZ_OK ||
        fileInfo.uncompressed_size == 0 || fileInfo.uncompressed_size > kMaxManifestBytes) {
        unzClose(zip);
        return -1;
    }
    if (unzOpenCurrentFile(zip) != UNZ_OK) {
        unzClose(zip);
        return -1;
    }
    std::vector<uint8_t> xml(fileInfo.uncompressed_size);
    int bytesRead = unzReadCurrentFile(zip, xml.data(), static_cast<unsigned int>(xml.size()));
    unzCloseCurrentFile(zip);
    unzClose(zip);
    if (bytesRead < 0 || static_cast<size_t>(bytesRead) != xml.size()) {
        return -1;
    }
    oh_adapter::AxmlParser parser;
    if (parser.setTo(xml.data(), xml.size()) != 0) {
        return -1;
    }
    int depth = 0;
    bool inManifest = false;
    bool inApplication = false;
    for (;;) {
        auto ev = parser.next();
        if (ev == oh_adapter::AxmlParser::EC_END_DOCUMENT) {
            break;
        }
        if (ev == oh_adapter::AxmlParser::EC_BAD_DOCUMENT) {
            return -1;
        }
        if (ev == oh_adapter::AxmlParser::EC_START_TAG) {
            ++depth;
            size_t len = 0;
            const char* rawName = parser.getElementName(&len);
            std::string name = (rawName != nullptr && len > 0) ? std::string(rawName, len) : std::string();
            if (depth == 1 && name == "manifest") {
                inManifest = true;
            } else if (depth == 2 && inManifest && name == "application") {
                inApplication = true;
            } else if (depth == 3 && inApplication && name == "provider") {
                const size_t nAttrs = parser.getAttributeCount();
                for (size_t i = 0; i < nAttrs; ++i) {
                    if (parser.getAttributeNameResID(i) != kAttrAuthorities) {
                        continue;
                    }
                    oh_adapter::ResValue val{};
                    if (parser.getAttributeValue(i, &val) < 0) {
                        return 1;
                    }
                    if (val.dataType == oh_adapter::ResValue::TYPE_NULL) {
                        continue;
                    }
                    if (val.dataType == oh_adapter::ResValue::TYPE_STRING) {
                        size_t sLen = 0;
                        const char* s = parser.getAttributeStringValue(i, &sLen);
                        if (s == nullptr) {
                            return 1;
                        }
                        if (AuthorityListContains(std::string(s, sLen), authority)) {
                            return 1;
                        }
                    } else if (val.dataType == oh_adapter::ResValue::TYPE_REFERENCE) {
                        const uint32_t resId = val.data;
                        if (resId == 0) {
                            return 1;
                        }
                        std::vector<std::string> resolvedValues;
                        const uint8_t pkgId = static_cast<uint8_t>((resId >> 24) & 0xff);
                        if (pkgId == 0x01) {
                            if (oh_adapter::ResolveAllResourceStringsForId(
                                    oh_adapter::kFrameworkResApkPath, resId, resolvedValues) !=
                                oh_adapter::ArscStringScanStatus::kResolvedAllStrings) {
                                return 1;
                            }
                        } else {
                            for (const auto& candApk : allApks) {
                                auto st = oh_adapter::ResolveAllResourceStringsForId(
                                    candApk, resId, resolvedValues);
                                if (st == oh_adapter::ArscStringScanStatus::kError) {
                                    return 1;
                                }
                            }
                        }
                        if (resolvedValues.empty()) {
                            return 1;
                        }
                        for (const auto& resolved : resolvedValues) {
                            if (AuthorityListContains(resolved, authority)) {
                                return 1;
                            }
                        }
                    } else {
                        // Non-string / non-reference authorities attribute: fail closed.
                        return 1;
                    }
                }
            }
        } else if (ev == oh_adapter::AxmlParser::EC_END_TAG) {
            if (depth == 2) {
                inApplication = false;
            } else if (depth == 1) {
                inManifest = false;
            }
            if (depth > 0) {
                --depth;
            }
        }
    }
    return 0;
}

}  // namespace

// Authoritative server-side scan for OH BMS (libbms.z.so): checks every *.apk
// in `apkDir` (requiring a readable base.apk) for any <application><provider>
// declaring `authority` in android:authorities.
// Returns:
//   0  -> every *.apk parsed cleanly and NONE declares `authority`
//   1  -> at least one *.apk declares `authority` (or non-string authorities)
//  -1  -> directory/file/ZIP/AXML error (fail closed)
extern "C" int oh_adapter_dir_has_provider_authority(const char* apkDir, const char* authority)
{
    if (apkDir == nullptr || apkDir[0] == '\0' || authority == nullptr || authority[0] == '\0') {
        return -1;
    }
    DIR* dir = opendir(apkDir);
    if (dir == nullptr) {
        return -1;
    }
    std::vector<std::string> apkFiles;
    bool hasBase = false;
    while (struct dirent* ent = readdir(dir)) {
        if (ent->d_name[0] == '.') {
            continue;
        }
        std::string name(ent->d_name);
        if (name.size() <= 4 || name.compare(name.size() - 4, 4, ".apk") != 0) {
            continue;
        }
        std::string full = std::string(apkDir) + "/" + name;
        struct stat st{};
        if (stat(full.c_str(), &st) != 0 || !S_ISREG(st.st_mode)) {
            closedir(dir);
            return -1;
        }
        if (name == "base.apk") {
            hasBase = true;
        }
        apkFiles.push_back(std::move(full));
    }
    closedir(dir);
    if (!hasBase || apkFiles.empty()) {
        return -1;
    }
    std::sort(apkFiles.begin(), apkFiles.end());
    const std::string target(authority);
    for (const auto& apk : apkFiles) {
        int rc = ApkFileHasProviderAuthority(apk, apkFiles, target);
        if (rc != 0) {
            return rc;
        }
    }
    return 0;
}
