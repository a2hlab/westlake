#!/usr/bin/env python3
# host-suite: covers tool/tests/host_gms_shared_uid_test.py tool/tests/host_apk_set_test.py
# host-suite: covers tool/tests/data/gms_uid/** src/framework/app-bridge/package-manager/**
# host-suite: covers src/ohos_patches/foundation/bundlemanager/**
"""Replay OH patches and execute the APK install, uninstall and restart paths.

The C++ fixture substitutes IPC endpoints and the native-only HAP branch. The
APK branch, directory walk, GMS journal and state JSON run together, with a
real SQLite table behind a stepped RDB result set. Each A/B case starts fresh.
"""
import argparse
import os
import signal
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
from host_apk_set_test import APP, LOG_STUB, axml  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

PATCHES = Path("src/ohos_patches/foundation/bundlemanager/bundle_framework/services/bundlemgr")

CPP = r"""
#include <algorithm>
#include <array>
#include <functional>
#include <memory>
#include <optional>
#include <sqlite3.h>
#include <cassert>
#include <chrono>
#include <climits>
#include <cerrno>
#include <csignal>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <set>
#include <shared_mutex>
#include <string>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <utility>
#include <vector>
#include <nlohmann/json.hpp>

using ErrCode = int;
constexpr int ERR_OK = 0;
static bool Fault(const char *);
bool modelDestructiveBundleDir = false;
bool recordPageState = false;
static std::chrono::system_clock::time_point InstallClockNow()
{
    if (!recordPageState) return std::chrono::system_clock::now();
    static int64_t tick = 1700000000000;
    return std::chrono::system_clock::time_point(std::chrono::milliseconds(tick++));
}
extern bool sharedUidEnabled;
static bool d2ParameterPresent = true;
static bool d2ParameterDenied = false;
static bool d2ParameterMalformed = false;
static bool flipD2AfterRead = false;
static unsigned d2Reads = 0;
static std::optional<bool> legacySharedUidEnabled;
constexpr int PARAM_CODE_SUCCESS = 0, PARAM_CODE_NOT_FOUND = 106, PARAM_CODE_PERMISSION_DENIED = 116;
constexpr int PARAM_VALUE_LEN_MAX = 96;
int SystemReadParam(const char *name, char *value, uint32_t *size)
{
    if (std::string(name) != "persist.oh.adapter.gms_d2" || !d2ParameterPresent) {
        return PARAM_CODE_NOT_FOUND;
    }
    if (d2ParameterDenied) {
        return PARAM_CODE_PERMISSION_DENIED;
    }
    ++d2Reads;
    const char *setting = d2ParameterMalformed ? "garbage" : (sharedUidEnabled ? "true" : "false");
    if (flipD2AfterRead) {
        sharedUidEnabled = !sharedUidEnabled;
        flipD2AfterRead = false;
    }
    const size_t length = std::strlen(setting);
    assert(*size > length);
    std::memcpy(value, setting, length + 1);
    *size = length;
    return PARAM_CODE_SUCCESS;
}
struct ExtractParam;
struct CreateDirParam;
constexpr int ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE = 1;
constexpr int INVALID_BUNDLEID = -1;
constexpr int MAX_APP_UID = 20000;
constexpr char ADAPTER_GMS_METADATA[] = "__nanhaiplus_gms_uid_v2";
constexpr char ADAPTER_GMS_GROUP[] = "com.google.uid.shared";
#define APP_LOGW(...)
namespace Constants {
    constexpr int BASE_USER_RANGE = 200000;
    constexpr int INVALID_UID = -1;
    constexpr char BUNDLE_CODE_DIR[] = "packages";
    constexpr char EMPTY_STRING[] = "";

    constexpr char APP_PROVISION_TYPE_FILE_NAME[] = "type", FILE_UNDERLINE[] = "_";
    constexpr int ALL_USERID = -3, DUMP_INDENT = 2, ALL_VERSIONCODE = -1;
}
namespace ServiceConstants {
constexpr const char *BUNDLE_RDB_NAME = "/bmsdb.db";
    constexpr char HMDFS_CONFIG_PATH[] = "hmdfs";
    constexpr char SHAREFS_CONFIG_PATH[] = "sharefs";
    constexpr char HAP_COPY_PATH[] = "journal";
    constexpr char STREAM_INSTALL_PATH[] = "stream";
    constexpr char BUNDLE_MANAGER_SERVICE_PATH[] = "journal";
}
namespace fs = std::filesystem;
namespace BundleUtil {
    void MakeFsConfig(const std::string &name, int, const std::string &root) {
        fs::create_directories(root + "/" + name);
    }
    void MakeFsConfig(const std::string &, const std::string &, const std::string &, const std::string &) {}
    void RemoveFsConfig(const std::string &name, const std::string &root) { fs::remove(root + "/" + name); }
    bool DeleteDir(const std::string &path) { std::error_code e; fs::remove_all(path, e); return !e; }
}
namespace OHOS::system {
    bool GetBoolParameter(const char *name, bool fallback) {
        if (std::string(name) == "persist.oh.adapter.gms_d2") {
            ++d2Reads;
            return d2ParameterPresent ? sharedUidEnabled : fallback;
        }
        if (std::string(name) == "persist.nanhaiplus.bms.gms_shared_uid") {
            return legacySharedUidEnabled.value_or(fallback || sharedUidEnabled);
        }
        return fallback;
    }
}
namespace BundleCloneCommonHelper {
    std::string GetCloneBundleIdKey(const std::string &name, int i) { return name + "." + std::to_string(i); }
}
namespace AbilityManagerHelper {
    int calls = 0;
    bool fail = false;
    bool UninstallApplicationProcesses(const std::string &, int, bool) { ++calls; return !fail; }
}
namespace Security::AccessToken {
    constexpr int ERR_TOKENID_NOT_EXIST = 4;
    using AccessTokenID = uint32_t;
    constexpr AccessTokenID INVALID_TOKENID = 0;
    constexpr int RET_SUCCESS = 0;
    struct AccessTokenError {
        static constexpr int ERR_SERVICE_ABNORMAL = 45, ERR_PARAM_INVALID = 46;
        static constexpr int ERR_DATABASE_OPERATE_FAILED = 47, ERR_PERMISSION_DENIED = 48;
    };
    struct DataValidator {
        static bool IsUserIdValid(int user) { return user >= 0; }
        static bool IsBundleNameValid(const std::string &name) { return !name.empty(); }
    };
    int32_t ConvertResult(int32_t status) { return status; }
    union AccessTokenIDEx { uint64_t tokenIDEx; struct { uint32_t tokenID; } tokenIdExStruct; };
    struct HapInfoParams {
        int userID, instIndex, dlpType, apiVersion;
        bool isSystemApp;
        std::string bundleName, appIDDesc, appDistributionType, appProvisionType;
    };
    struct UpdateHapInfoParams : HapInfoParams { bool isAtomicService, dataRefresh; };
    struct HapInfoCheckResult {};
    struct PermissionStateFull {
        std::string permissionName;
        bool isGeneral;
        std::vector<std::string> resDeviceID;
        std::vector<int> grantStatus, grantFlags;
    };
    struct HapPolicyParams {
        int apl;
        std::string domain;
        std::vector<PermissionStateFull> permStateList;
        std::vector<std::string> aclRequestedList;
    };
    enum { APL_NORMAL, PERMISSION_GRANTED, PERMISSION_DENIED, PERMISSION_SYSTEM_FIXED, PERMISSION_DEFAULT_FLAG };
    struct AccessTokenKit {
        static inline std::map<std::string, int> tokens;
        static inline bool fail = false;
        static inline bool unavailable = false;
        static inline int versionCalls = 0, failedQueries = 0;
        static inline bool failReadback = false;
        static int GetVersion(uint32_t &v) { ++versionCalls; v = 1; return unavailable ? 1 : 0; }
        static int ReadTokenFromService(const std::string &name, AccessTokenID &out) {
            out = 0;
            if (unavailable) return AccessTokenError::ERR_SERVICE_ABNORMAL;
            if (failedQueries > 0) { --failedQueries; return AccessTokenError::ERR_SERVICE_ABNORMAL; }
            auto token = tokens.find(name);
            if (token != tokens.end()) {
                out = token->second;
            } else {
                std::ifstream("tokens/" + name) >> out;
            }
            return 0;
        }
        static int32_t QueryHapTokenID(int, const std::string &, int, AccessTokenID &);
        static AccessTokenID GetHapTokenID(int, const std::string &, int);
        static AccessTokenIDEx AllocHapToken(const HapInfoParams &info, const HapPolicyParams &) {
            if (Fault("token-before")) return {};
            static AccessTokenID next = 400;
            const auto id = ++next;
            fs::create_directories("tokens");
            std::ofstream("tokens/" + info.bundleName) << id;
            Fault("token-after");
            return {id};
        }
        static int UpdateHapToken(AccessTokenIDEx &, const UpdateHapInfoParams &, const HapPolicyParams &,
            HapInfoCheckResult &) { return 0; }
        static inline std::function<int(int)> deleteOrdinaryForTest;
        static int DeleteGmsTokenTransactional(int id) { return DeleteToken(id); }
        static int DeleteToken(int id) {
            if (deleteOrdinaryForTest) return deleteOrdinaryForTest(id);
            if (fail) return 1;
            for (auto it = tokens.begin(); it != tokens.end(); ++it) {
                if (it->second == id) { tokens.erase(it); return 0; }
            }
            if (fs::exists("tokens")) {
                for (const auto &file : fs::directory_iterator("tokens")) {
                    int value = 0;
                    std::ifstream(file.path()) >> value;
                    if (value == id) {
                        if (failReadback) ++failedQueries;
                        return fs::remove(file.path()) ? 0 : 1;
                    }
                }
            }
            return ERR_TOKENID_NOT_EXIST;
        }
    };
    struct TokenServiceProxy {
        int32_t GetHapTokenID(int, const std::string &name, int, uint64_t &fullTokenId) {
            AccessTokenID token;
            const int32_t result = AccessTokenKit::ReadTokenFromService(name, token);
            if (result == RET_SUCCESS) fullTokenId = token;
            return result;
        }
    };
    struct AccessTokenManagerClient {
        static AccessTokenManagerClient &GetInstance() { static AccessTokenManagerClient client; return client; }
        AccessTokenIDEx GetHapTokenID(int32_t, const std::string &, int32_t);
        int32_t QueryHapTokenID(int32_t, const std::string &, int32_t, AccessTokenIDEx &);
        TokenServiceProxy *GetProxy() { return &proxy; }
        TokenServiceProxy proxy;
    };
}
bool sparseCopy = false;
std::string mutableDeployPath, mutableDeployBytes;
enum class BundleDirScene {
    REMOVE_BUNDLE_CODE_DIR, ADAPTER_REMOVE_ART_PROFILE_DIR, BUNDLE_CODE_DIR, MODULE_DIR,
    ADAPTER_COPY_APK_TO_INSTALL_PATH, ADAPTER_COPY_PAGE_APK_TO_INSTALL_PATH, SERVICE_BMS_DIR
};
struct InstalldClient {
    bool fail = false;
    std::function<void(const std::string &)> observeCodeDir;
    static InstalldClient *GetInstance() { static InstalldClient instance; return &instance; }
    int RemoveDir(const std::string &path, BundleDirScene scene, const std::string &) {
        if (fail) return 1;
        if (scene == BundleDirScene::ADAPTER_REMOVE_ART_PROFILE_DIR) return !BundleUtil::DeleteDir("." + path);
        if (scene == BundleDirScene::REMOVE_BUNDLE_CODE_DIR) return !BundleUtil::DeleteDir(path);
        return 1;
    }
    int RemoveBundleDataDir(const std::string &name, int) {
        return fail || !BundleUtil::DeleteDir("data/" + name);
    }
    int CreateBundleDir(const std::string &, BundleDirScene scene, const std::string &path) {
        if (Fault("create-code")) return 1;
        if (scene == BundleDirScene::BUNDLE_CODE_DIR && observeCodeDir) observeCodeDir(path);
        if (modelDestructiveBundleDir && scene == BundleDirScene::BUNDLE_CODE_DIR) {
            fs::remove_all(path); // Production Installd removes the old directory before recreating it.
        }
        fs::create_directories(path);
        return ERR_OK;
    }
    int CopyFile(const std::string &source, const std::string &path, BundleDirScene) {
        if (!mutableDeployPath.empty()) {
            std::ofstream(mutableDeployPath) << mutableDeployBytes;
            mutableDeployPath.clear();
        }
        if (sparseCopy) {
            std::ofstream(path).close();
            return truncate(path.c_str(), fs::file_size(source)) == 0 ? ERR_OK : 1;
        }
        std::error_code error;
        fs::copy_file(source, path, fs::copy_options::overwrite_existing, error);
        return error ? 1 : 0;
    }
    int CreateBundleDataDir(const CreateDirParam &);
    int OpenGalleryInstallFile(const std::string &, int32_t, int32_t &);
    int ExtractFiles(const ExtractParam &);
    ErrCode Mkdir(const std::string &path, mode_t, uid_t, gid_t, const CreateDirParam &) {
        fs::create_directories(path);
        return ERR_OK;
    }
};

struct InnerBundleCloneInfo {
    int uid = -1, userId = 100, appIndex = 1;
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(InnerBundleCloneInfo, uid, userId, appIndex)
};
struct BundleUserInfo {
    int userId = 100;
    bool enabled = true;
    std::set<std::string> disabledAbilities;
    std::string setEnabledCaller;
    bool IsInitialState() const { return enabled && disabledAbilities.empty(); }
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(BundleUserInfo, userId, enabled, disabledAbilities, setEnabledCaller)
};
struct InnerBundleUserInfo {
    BundleUserInfo bundleUserInfo;
    std::string bundleName;
    int uid = -1;
    std::vector<int> gids;
    std::map<std::string, InnerBundleCloneInfo> cloneInfos, sandboxInfos;
    bool canUninstall = true;
    int accessTokenId = 0;
    uint64_t accessTokenIdEx = 0;
    int64_t installTime = 0, updateTime = 0;
};
enum class BundleType { APP_ANDROID, SHARED, ATOMIC_SERVICE };
struct Metadata {
    std::string name, value, resource;
    Metadata(std::string n = {}, std::string v = {}, std::string r = {})
        : name(std::move(n)), value(std::move(v)), resource(std::move(r)) {}
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(Metadata, name, value, resource)
};
struct ApplicationInfo {
    std::map<std::string, std::vector<Metadata>> metadata;
    std::string name, bundleName, label, codePath, dataDir, deviceId, iconPath, icon, fingerprint;
    int uid = -1, gid = -1, iconId = 0, labelId = 0, apiCompatibleVersion = 0, accessTokenId = 0;
    uint64_t accessTokenIdEx = 0;
    bool debug = false;
    BundleType bundleType = BundleType::APP_ANDROID;
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(ApplicationInfo, metadata, name, bundleName, label, codePath, dataDir, deviceId,
        iconPath, icon, fingerprint, uid, gid, iconId, labelId, apiCompatibleVersion, accessTokenId, accessTokenIdEx,
        debug, bundleType)
};
struct BundleInfo {
    std::string name, vendor, versionName;
    int versionCode = 0, minSdkVersion = 0, targetVersion = 0;
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(BundleInfo, name, vendor, versionName, versionCode, minSdkVersion, targetVersion)
};
struct RequestPermission {
    std::string name, moduleName;
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(RequestPermission, name, moduleName)
};
using BundlePermissions = std::vector<RequestPermission>;
BundlePermissions ToBundlePermissions(const std::vector<RequestPermission> &value) { return value; }
enum class LaunchMode { DEFAULT };
enum class DisplayOrientation { DEFAULT };
enum class AbilityType { PAGE };
struct Skill {
    std::vector<std::string> actions, entities;
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(Skill, actions, entities)
};
struct InnerAbilityInfo {
    std::string name, bundleName, moduleName, package, applicationName, label, kind, codePath, deviceId, iconPath,
        hapPath, resourcePath;
    LaunchMode launchMode{};
    DisplayOrientation orientation{};
    AbilityType type{};
    bool visible = false, enabled = false, isLauncherAbility = false, isStageBasedModel = false;
    std::string process;
    uint32_t iconId = 0, labelId = 0, startWindowBackgroundId = 0, startWindowIconId = 0;
    std::vector<Metadata> metadata;
    std::vector<Skill> skills;
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(InnerAbilityInfo, name, bundleName, moduleName, package, applicationName, label,
        kind, codePath, deviceId, iconPath, hapPath, resourcePath, launchMode, orientation, type, visible, enabled,
        isLauncherAbility, isStageBasedModel, process, iconId, labelId, startWindowBackgroundId,
        startWindowIconId, metadata, skills)
};
struct InnerModuleInfo {
    std::string name, modulePackage, moduleName, modulePath, hapPath, moduleResPath, mainAbility, entryAbilityKey;
    bool isEntry = false, installationFree = false;
    struct Distro {
        std::string moduleType, moduleName;
        bool installationFree = false, deliveryWithInstall = false;
        NLOHMANN_DEFINE_TYPE_INTRUSIVE(Distro, moduleType, moduleName, installationFree, deliveryWithInstall)
    } distro;
    BundlePermissions bundlePermissions;
    NLOHMANN_DEFINE_TYPE_INTRUSIVE(InnerModuleInfo, name, modulePackage, moduleName, modulePath, hapPath, moduleResPath,
        mainAbility, entryAbilityKey, isEntry, installationFree, distro, bundlePermissions)
};
struct InnerBundleInfo {
    ApplicationInfo app;
    enum class BundleStatus { ENABLED, DISABLED };
    BundleStatus status = BundleStatus::ENABLED;
    std::map<int, InnerBundleUserInfo> users;
    std::string name;
    int revision = 1;
    std::string GetBundleName() const { return name; }
    ErrCode FromJson(const nlohmann::json &json) {
        if (!json.is_object() || !json.contains("bundleName") || !json["bundleName"].is_string()) {
            return 1;
        }
        name = json["bundleName"].get<std::string>();
        if (json.contains("version")) {
            revision = json.at("version").get<int>();
            const auto &application = json.at("baseApplicationInfo");
            app.codePath = application.at("codePath").get<std::string>();
            app.fingerprint = application.value("fingerprint", std::string());
            app.metadata = application.value("metadata", decltype(app.metadata){});
            InnerBundleUserInfo user;
            user.bundleName = name;
            user.uid = json.at("uid").get<int>();
            user.bundleUserInfo.userId = user.uid / Constants::BASE_USER_RANGE;
            user.accessTokenIdEx = json.at("token").get<uint64_t>();
            AddInnerBundleUserInfo(user);
        }
        return ERR_OK;
    }
    std::string ToString() const {
        const auto &user = users.begin()->second;
        const auto application = nlohmann::json{{"codePath", app.codePath},
            {"fingerprint", app.fingerprint}, {"metadata", app.metadata}};
        nlohmann::json record = {{"bundleName", name}, {"version", revision},
            {"baseApplicationInfo", application}, {"uid", user.uid}, {"token", user.accessTokenIdEx}};
        if (recordPageState) {
            record["baseApplicationInfo"] = app;
            record["baseBundleInfo"] = bundle;
            record["bundleStatus"] = status;
            auto pageUsers = nlohmann::json::object();
            for (const auto &[id, entry] : users) {
                pageUsers[std::to_string(id)] = {{"bundleUserInfo", entry.bundleUserInfo}, {"bundleName", entry.bundleName},
                    {"uid", entry.uid}, {"gids", entry.gids}, {"canUninstall", entry.canUninstall},
                    {"cloneInfos", entry.cloneInfos}, {"sandboxInfos", entry.sandboxInfos},
                    {"accessTokenId", entry.accessTokenId}, {"accessTokenIdEx", entry.accessTokenIdEx},
                    {"installTime", entry.installTime}, {"updateTime", entry.updateTime}};
            }
            record["users"] = pageUsers;
            record["abilities"] = abilities;
            record["modules"] = modules;
        }
        return record.dump();
    }
    void DeleteHspModuleByVersion(int32_t version) {
        hspVersions.erase(std::remove(hspVersions.begin(), hspVersions.end(), version), hspVersions.end());
        ++revision;
    }
    void ResetPrivilegeCapability() {}
    const ApplicationInfo &GetBaseApplicationInfo() const { return app; }
    const auto &GetInnerBundleUserInfos() const { return users; }
    std::string GetAppCodePath() const { return app.codePath; }
    struct { int status = 0; } installMark;
    const auto &GetInstallMark() const { return installMark; }
    BundleType GetApplicationBundleType() const { return app.bundleType; }
    bool HasInnerBundleUserInfo(int32_t user) const { return users.count(user) != 0; }
    uint32_t GetAccessTokenId(int32_t user) const { return GetAccessTokenIdEx(user); }
    bool HasKeepTokenIdMetadata() const { return false; }
    std::vector<uint32_t> hspVersions;
    const std::vector<uint32_t> &GetAllHspVersion() const { return hspVersions; }
    void ResetAOTFlags() {}
    std::string GetAppProvisionType() const { return {}; }
    bool GetUninstallState() const { return true; }
    bool IsRemovable() const { return true; }
    std::string GetAppId() const { return name; }
    std::string GetAppIdentifier() const { return name; }
    uint32_t GetVersionCode() const { return revision; }
    uint64_t GetAccessTokenIdEx(int user) const {
        const auto it = users.find(user);
        return it == users.end() ? 0 : it->second.accessTokenIdEx;
    }
    void SetAccessTokenIdEx(Security::AccessToken::AccessTokenIDEx value, int user) {
        users.at(user).accessTokenIdEx = value.tokenIDEx;
    }
    BundleInfo bundle;
    void SetBaseBundleInfo(const BundleInfo &value) {
        bundle = value;
        name = value.name;
        revision = value.versionCode;
    }
    void SetBaseApplicationInfo(const ApplicationInfo &value) { app = value; }
    void SetCertificateFingerprint(const std::string &fingerprint) { app.fingerprint = fingerprint; }
    const std::string &GetCertificateFingerprint() const { return app.fingerprint; }
    void SetApplicationBundleType(BundleType value) { app.bundleType = value; }
    std::map<std::string, InnerAbilityInfo> abilities;
    auto &FetchAbilityInfos() { return abilities; }
    void InsertAbilitiesInfo(const std::string &name, const InnerAbilityInfo &info) { abilities[name] = info; }
    std::map<std::string, InnerModuleInfo> modules;
    void InsertInnerModuleInfo(const std::string &key, const InnerModuleInfo &info) {
        if (recordPageState) modules[key] = info;
    }
    void ResetBundleState(int) { for (auto &[_, user] : users) user.bundleUserInfo = {}; }
    ErrCode SetApplicationEnabled(bool enabled, const std::string &, int user) {
        users.at(user).bundleUserInfo.enabled = enabled;
        return ERR_OK;
    }
    void SetAbilityEnabled(const std::string &, const std::string &ability, bool enabled, int user) {
        auto &disabled = users.at(user).bundleUserInfo.disabledAbilities;
        if (enabled) disabled.erase(ability); else disabled.insert(ability);
    }
    int GetUid(int user) const {
        const auto v = users.find(user);
        return v == users.end() ? -1 : v->second.uid;
    }
    bool GetInnerBundleUserInfo(int user, InnerBundleUserInfo &out) const {
        const auto v = users.find(user);
        if (v == users.end()) return false;
        out = v->second;
        return true;
    }
    void RemoveInnerBundleUserInfo(int user) { users.erase(user); }
    void AddInnerBundleUserInfo(const InnerBundleUserInfo &value) { users[value.bundleUserInfo.userId] = value; }
    void SetBundleStatus(BundleStatus value) { status = value; }
    BundleStatus GetBundleStatus() const { return status; }
};
struct UninstallBundleInfo {};
enum class DesktopShortcutOperation { DELETE };
enum class NotifyType { INSTALL, UPDATE, UNINSTALL_BUNDLE, UNINSTALL_MODULE };
enum class InstallState { INSTALL_SUCCESS, UPDATING_SUCCESS, INSTALL_START, UPDATING_START, UPDATING_FAIL, INSTALL_FAIL, UNINSTALL_START, UNINSTALL_SUCCESS, UNINSTALL_FAIL, ROLL_BACK, USER_CHANGE };

namespace NativeRdb {
constexpr int E_OK = 0, E_ROW_OUT_RANGE = 1, E_ERROR = 2, E_SQLITE_IOERR = SQLITE_IOERR;
struct ValuesBucket {
    std::map<std::string, std::string> values;
    void PutString(const std::string &key, const std::string &value) { values[key] = value; }
};
struct AbsRdbPredicates {
    explicit AbsRdbPredicates(const std::string &) {}
    void EqualTo(const std::string &, const std::string &value) { key = value; }
    std::string key;
};
struct ResultSet {
    explicit ResultSet(sqlite3_stmt *query) : rows(query) {}
    int GoToFirstRow() { return GoToNextRow(); }
    int GoToNextRow() {
        const int status = sqlite3_step(rows);
        return status == SQLITE_ROW ? E_OK : status == SQLITE_DONE ? E_ROW_OUT_RANGE : E_ERROR;
    }
    int GetString(int index, std::string &value) {
        auto *bytes = sqlite3_column_text(rows, index);
        value = bytes ? reinterpret_cast<const char *>(bytes) : "";
        return E_OK;
    }
    void Close() { sqlite3_finalize(rows); }
    sqlite3_stmt *rows;
};
}
struct Db {
    Db() {
        assert(sqlite3_open("installed.sqlite", &db) == SQLITE_OK);
        assert(sqlite3_exec(db, "CREATE TABLE IF NOT EXISTS installed_bundle (KEY TEXT NOT NULL PRIMARY KEY, VALUE TEXT NOT NULL)",
            nullptr, nullptr, nullptr) == SQLITE_OK);
    }
    ~Db() { sqlite3_close(db); }
    std::shared_ptr<NativeRdb::ResultSet> QueryByStep(const NativeRdb::AbsRdbPredicates &,
        const std::vector<std::string> &) {
        sqlite3_stmt *statement;
        if (sqlite3_prepare_v2(db, "SELECT KEY, VALUE FROM installed_bundle", -1, &statement, nullptr) != SQLITE_OK) {
            return nullptr;
        }
        return std::make_shared<NativeRdb::ResultSet>(statement);
    }
    int Delete(int32_t &, const NativeRdb::AbsRdbPredicates &predicates)
    {
        ++writeAttempts;
        if (injectIoError) return NativeRdb::E_SQLITE_IOERR;
        sqlite3_stmt *statement = nullptr;
        assert(sqlite3_prepare_v2(db, "DELETE FROM installed_bundle WHERE KEY = ?", -1, &statement, nullptr) == SQLITE_OK);
        assert(sqlite3_bind_text(statement, 1, predicates.key.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
        const auto status = sqlite3_step(statement);
        sqlite3_finalize(statement);
        return status == SQLITE_DONE ? NativeRdb::E_OK : NativeRdb::E_ERROR;
    }
    using Values = std::vector<std::string>;
    // The separate restore suite exercises bound-object queries on real SQLite.
    std::shared_ptr<NativeRdb::ResultSet> QueryByStep(const std::string &, const Values &, bool) { return nullptr; }
    sqlite3 *db;
    size_t writeAttempts = 0;
    bool injectIoError = false;
};
namespace NativeRdb { using RdbStore = Db; }
class BundleRestoreGate;
static bool VerifyOpenedBundleIdentity(const std::shared_ptr<Db> &, const struct stat &) { return false; }
static std::string BundleIdentityPredicate(const struct stat &) { return {}; }
bool armRestoreOnWrite = false, restoreStarted = false;
size_t blockedRestoreWrites = 0, restoreInjections = 0;
struct RdbDataManager {
    bool readFail = false;
    std::shared_ptr<Db> database = std::make_shared<Db>();
    std::map<std::string, int> *saved = nullptr;
    bool *fail = nullptr;
    struct {
        std::string tableName = "installed_bundle";
        std::string dbName = ServiceConstants::BUNDLE_RDB_NAME;
        std::string dbPath = ".";
    } bmsRdbConfig_;
    bool QueryAllData(std::map<std::string, std::string> &);
    bool QueryAllData(std::map<std::string, std::string> &, bool acceptEmpty);
    std::shared_ptr<Db> GetRdbStore(ErrCode &) { return readFail ? nullptr : database; }
    std::shared_ptr<NativeRdb::RdbStore> GetRdbStoreForWrite(ErrCode &, BundleRestoreGate &);
    bool InsertData(const std::string &key, const std::string &value);
    bool DeleteData(const std::string &key);
    int InsertWithRetry(const std::shared_ptr<Db> &store, int64_t &, const NativeRdb::ValuesBucket &bucket)
    {
        const auto &name = bucket.values.at("KEY");
        const auto &record = bucket.values.at("VALUE");
        Fault("commit-before");
        ++store->writeAttempts;
        if (store->injectIoError) return NativeRdb::E_SQLITE_IOERR;
        if (*fail || Fault("commit")) return NativeRdb::E_ERROR;
        sqlite3_stmt *statement = nullptr;
        assert(sqlite3_prepare_v2(store->db, "INSERT OR REPLACE INTO installed_bundle VALUES (?, ?)",
            -1, &statement, nullptr) == SQLITE_OK);
        assert(sqlite3_bind_text(statement, 1, name.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
        assert(sqlite3_bind_text(statement, 2, record.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
        const auto status = sqlite3_step(statement);
        sqlite3_finalize(statement);
        if (status != SQLITE_DONE) return NativeRdb::E_ERROR;
        (*saved)[name] = nlohmann::json::parse(record).at("version").get<int>();
        Fault("commit-after");
        return NativeRdb::E_OK;
    }
};
constexpr int BMS_KEY_INDEX = 0, BMS_VALUE_INDEX = 1;
namespace InstallExceptionStatus {
constexpr int UNKNOWN_STATUS = 0, INSTALL_FINISH = 1;
}
struct PartialRows {
    std::map<std::string, InnerBundleInfo> validInfos;
};
static void PublishPartialRows(std::vector<PartialRows> &, std::map<std::string, InnerBundleInfo> &);
enum class InstallIdentityStatus { ABSENT, PRESENT, UNKNOWN };
struct BundleDataStorageRdb {
    std::map<std::string, int> saved;
    bool fail = false;
    std::unique_ptr<RdbDataManager> rdbDataManager_ = std::make_unique<RdbDataManager>();
    BundleDataStorageRdb() {
        rdbDataManager_->saved = &saved;
        rdbDataManager_->fail = &fail;
    }
    bool LoadAllData(std::map<std::string, InnerBundleInfo> &);
    bool TransformStrToInfo(const std::map<std::string, std::string> &data,
        std::map<std::string, InnerBundleInfo> &infos) {
        bool complete = true;
        std::vector<PartialRows> threadResults(1);
        for (const auto &[name, encoded] : data) {
            auto record = nlohmann::json::parse(encoded, nullptr, false);
            InnerBundleInfo info;
            if (record.is_discarded() || info.FromJson(record) != ERR_OK) {
                complete = false;
                continue;
            }
            threadResults.front().validInfos.emplace(name, std::move(info));
        }
        if (!complete) {
            PublishPartialRows(threadResults, infos);
            return false;
        }
        infos.merge(threadResults.front().validInfos);
        return true;
    }
    bool SaveStorageBundleInfo(const InnerBundleInfo &info);
    InstallIdentityStatus ReadInstallIdentity(const std::string &name, InnerBundleInfo &info);
    bool VerifyStorageBundleAbsent(const std::string &name);
    bool DeleteStorageBundleInfo(const InnerBundleInfo &info) {
        if (fail || !DeleteStorageBundleRow(info)) return false;
        saved.erase(info.name);
        return true;
    }
    bool DeleteStorageBundleRow(const InnerBundleInfo &info);
};
struct BundleStateStorage {
    bool HasBundleUserInfoJsonDb();
    bool LoadAllBundleStateData(std::map<std::string, std::map<int32_t, BundleUserInfo>> &);
    bool LoadAllBundleStateDataFromJson(nlohmann::json &, std::map<std::string, std::map<int32_t, BundleUserInfo>> &);
    bool SaveBundleStateStorage(const std::string, int32_t, const BundleUserInfo &);
    bool GetBundleStateStorage(const std::string, int32_t, BundleUserInfo &);
    bool DeleteBundleState(const std::string, int32_t);
    bool GetBundleStateJson(nlohmann::json &);
    std::mutex bundleStateMutex_;
};
class BundleDataMgr {
public:
    static bool IsGmsPackage(const std::string &);
    static bool GmsSharedUidEnabled();
    static bool GmsSharedUidEnabled(bool *readable);
    InstallIdentityStatus ReadInstallIdentity(const std::string &name, InnerBundleInfo &info);
    bool IsGmsUidMember(const std::string &) const;
    bool HasGmsUidMembers() const;
    ErrCode ReserveGmsUid(InnerBundleUserInfo &, bool);
    bool CommitAdapterBundle(const InnerBundleInfo &, bool);
    bool CommitGmsBundle(InnerBundleInfo &, bool);
    void FinishGmsUidReservation(const std::string &, bool);
    void RemoveGmsUidMemberLocked(const std::string &);
    void RestoreGmsUidMemberLocked(const InnerBundleInfo &, const InnerBundleUserInfo &, int);
    void SetGmsCanonicalLocked(int);
    bool GetGmsUidMembers(int uid, std::vector<std::string> &) const;
    int32_t GetGmsSharedUid(int user) const;
    bool BeginGmsTransaction(const std::string &, int32_t, const std::string &, const std::string &, const std::string &);
    void RestoreGmsTransactions();
    bool RecoverPendingGmsUninstall(const std::string &, int32_t user);
    bool RecoverGmsTransaction(const std::string &, int32_t user = -1);
    bool FinalizeGmsUninstall(const std::string &);
    bool FinalizeGmsUninstall(const std::string &, int32_t);
    void RecoverGmsTransactionsOnStartup(std::unique_lock<std::shared_mutex> &);
    static bool RemoveAndroidProfiles(const std::string &, int32_t);
    bool LoadDataFromPersistentStorage();
    void CompatibleOldBundleStateInKvDb();
    void LoadAllBundleStateDataFromJsonDb();
    void ResetBundleStateData();
    void SetInitialUserFlag(bool) {}
    void AddAppHspBundleName(BundleType, const std::string &) {}
    void RestoreSandboxUidAndGid(std::map<int32_t, std::string> &) {}
    std::mutex &GetBundleMutex(const std::string &name) { return packageLocks[name]; }
    bool HasUserId(int u) { return u == 100 || u == 101; }
    bool IsBundleExist(const std::string &name) { return bundleInfos_.count(name) != 0; }
    std::vector<std::string> GetAllBundleName() const
    {
        std::vector<std::string> names;
        for (const auto &entry : bundleInfos_) names.push_back(entry.first);
        return names;
    }
    bool QueryInnerBundleInfo(const std::string &name, InnerBundleInfo &info) { return FetchInnerBundleInfo(name, info); }
    bool FetchInnerBundleInfo(const std::string &name, InnerBundleInfo &record) {
        const auto it = bundleInfos_.find(name);
        if (it == bundleInfos_.end()) return false;
        record = it->second;
        return true;
    }
    bool UpdateBundleInstallState(const std::string &, InstallState, bool isKeepData = false);
    bool DeleteBundleInfo(const std::string &, InstallState, bool);
    bool IsDeleteDataState(InstallState state) const;
    void InitStateTransferMap();
    bool RemoveHspModuleByVersionCode(int32_t, InnerBundleInfo &);
    bool RemoveInnerBundleUserInfo(const std::string &, int32_t);
    bool EnableBundle(const std::string &name) {
        auto found = bundleInfos_.find(name);
        if (found == bundleInfos_.end()) return false;
        found->second.SetBundleStatus(InnerBundleInfo::BundleStatus::ENABLED);
        return true;
    }
    bool DeleteRouterInfo(const std::string &) { return true; }
    bool CheckHspVersionIsRelied(int32_t, const InnerBundleInfo &) { return false; }
    bool DeleteRouterInfoForSharedBundle(const InnerBundleInfo &, int32_t) { return true; }
    ErrCode DeleteShortcutEnabledInfo(const std::string &) { return ERR_OK; }
    ErrCode DeleteDesktopShortcutInfo(const std::string &) { return ERR_OK; }
    std::mutex hspBundleNameMutex_;
    std::set<std::string> appServiceHspBundleName_;
    std::multimap<InstallState, InstallState> transferStates_;
    BundleDataMgr() { InitStateTransferMap(); }
    bool AddInnerBundleInfo(const std::string &name, InnerBundleInfo &record, bool) {
        return bundleInfos_.emplace(name, record).second;
    }
    std::function<void(InnerBundleInfo &)> observeBundleUpdate;
    bool UpdateInnerBundleInfo(InnerBundleInfo &record, bool save) {
        if (save && !SaveInnerBundleInfo(record)) return false;
        bundleInfos_.at(record.name) = record;
        if (observeBundleUpdate) observeBundleUpdate(record);
        return true;
    }
    bool SaveInnerBundleInfo(const InnerBundleInfo &record) const;
    bool IsBundleIdAllocationAllowed() const;
    ErrCode GenerateUidAndGid(InnerBundleUserInfo &info) {
        int id = -1;
        const ErrCode rc = GenerateBundleId(info.bundleName, id);
        if (rc != ERR_OK) return rc;
        info.uid = info.bundleUserInfo.userId * Constants::BASE_USER_RANGE + id;
        info.gids = {info.uid};
        return ERR_OK;
    }
    void RecycleUidAndGid(const InnerBundleInfo &);
    bool GetBundlesForUid(int, std::vector<std::string> &) { return false; }
    int32_t GetUidByBundleName(const std::string &, int32_t, int32_t) { return Constants::INVALID_UID; }
    bool RestoreUidAndGid();
    void RestoreUidAndGidFromUninstallInfo() {}
    void AddUserId(int) {}
    bool DisableBundle(const std::string &name) {
        auto bundle = bundleInfos_.find(name);
        if (bundle == bundleInfos_.end()) return false;
        bundle->second.SetBundleStatus(InnerBundleInfo::BundleStatus::DISABLED);
        return true;
    }
    int GenerateBundleId(const std::string &, int &);
    int GenerateBundleIdLocked(const std::string &, int &, bool installFsConfig = true);
    bool GetUninstallBundleInfo(const std::string &name, UninstallBundleInfo &) const {
        return kept.count(name) != 0;
    }
    struct GmsUidMember { int uid; bool committed; };
    std::map<std::string, GmsUidMember> gmsUidMembers_;
    std::map<int, std::string> bundleIdMap_;
    std::map<std::string, InnerBundleInfo> bundleInfos_;
    std::map<std::string, InstallState> installStates_;
    bool gmsUidRecordsValid_ = true;
    bool gmsJournalReadable_ = true;
    std::set<std::string> kept;
    mutable std::shared_mutex bundleIdMapMutex_, bundleInfoMutex_;
    std::mutex stateMutex_;
    std::map<std::string, std::mutex> packageLocks;
    BundleDataStorageRdb store;
    BundleDataStorageRdb *dataStorage_ = &store;
    BundleStateStorage stateStorage;
    BundleStateStorage *bundleStateStorage_ = &stateStorage;
    const int baseAppUid_ = 10000;
};
"""

CASES = r"""
int main()
{
    const std::string gsf = "com.google.android.gsf";
    const std::string gms = "com.google.android.gms";
    const std::string vending = "com.android.vending";
    const std::string untrusted = "com.example.other";
    const std::string a(64, 'a'), b(64, 'b'), c(64, 'c');
    using Json = nlohmann::json;
    using TokenKit = Security::AccessToken::AccessTokenKit;
    const Json pins = {
        {gsf, Json::array({Json::array({a})})},
        {gms, Json::array({Json::array({a, b}), Json::array({a, c})})},
        {vending, Json::array({Json::array({c})})},
    };
    assert(AdapterGmsSetAllowed(gms, {b,a}, pins));
    assert(AdapterGmsSetAllowed(gms, {c,a}, pins));
    assert(!AdapterGmsSetAllowed(vending, {c}, pins));
    assert(!AdapterGmsSetAllowed(gms, {a}, pins));
    assert(!AdapterGmsSetAllowed(gms, {b,c}, pins));
    assert(!AdapterGmsSetAllowed(gms, {a,a}, {{gms, Json::array({Json::array({a, a})})}}));
    assert(!AdapterGmsSetAllowed(gms, {a,c}, {{gms, Json::array({Json::array({a, 42})})}}));
    assert(!AdapterGmsSetAllowed(untrusted, {a}, {{untrusted, Json::array({Json::array({a})})}}));
    assert(!BundleDataMgr::GmsSharedUidEnabled());
    d2ParameterPresent = false;
    legacySharedUidEnabled = true;
    assert(!BundleDataMgr::GmsSharedUidEnabled());
    d2ParameterPresent = true;
    assert(!BundleDataMgr::GmsSharedUidEnabled());
    legacySharedUidEnabled.reset();
    assert(AdapterUniformApkRequest({"base.apk", "split.apk"}, false, false));
    assert(!AdapterUniformApkRequest({"base.apk", "unused.hap"}, false, false));
    assert(!AdapterUniformApkRequest({"base.apk"}, true, false));
    assert(!AdapterUniformApkRequest({"base.apk"}, false, true));
    assert(AdapterGmsAdmit(true, false, 100, 100, 0, true));
    assert(!AdapterGmsAdmit(false, false, 100, 100, 0, true));
    assert(!AdapterGmsAdmit(true, true, 100, 100, 0, true));
    assert(!AdapterGmsAdmit(true, false, 101, 100, 0, true));
    assert(!AdapterGmsAdmit(true, false, 100, 100, 1, true));
    assert(!AdapterGmsAdmit(true, false, 100, 100, 0, false));

    auto makeUser = [](const std::string &name) { InnerBundleUserInfo user; user.bundleName = name; return user; };
    auto makeBundle = [&](const InnerBundleUserInfo &user, const std::string &generation) {
        InnerBundleInfo info;
        info.name = user.bundleName;
        info.app.codePath = GmsRoot(info.name) + "/" + generation + "/android";
        info.app.metadata[ADAPTER_GMS_METADATA] = {{ADAPTER_GMS_GROUP}};
        info.AddInnerBundleUserInfo(user);
        return info;
    };
    std::error_code ignored;
    for (const auto &path : {"journal", "packages", "data", "hmdfs", "sharefs"}) fs::remove_all(path, ignored);
    fs::create_directories("journal/stream/bms_gms_stale");
    BundleDataMgr mgr;
    auto one = makeUser(gsf);
    auto two = makeUser(gms);
    auto three = makeUser(vending);
    auto illegal = makeUser(untrusted);
    assert(!mgr.HasGmsUidMembers());
    assert(mgr.ReserveGmsUid(illegal, false) != 0);
    assert(mgr.ReserveGmsUid(three, false) != 0);
    assert(mgr.ReserveGmsUid(one, false) == 0);
    const int uid = one.uid;
    const int appId = uid % Constants::BASE_USER_RANGE;

    two.bundleUserInfo.userId = 101;
    assert(mgr.ReserveGmsUid(two, false) != 0);
    two.bundleUserInfo.userId = 100;
    mgr.kept.insert(gms);
    assert(mgr.ReserveGmsUid(two, false) != 0);
    mgr.kept.erase(gms);
    assert(mgr.ReserveGmsUid(two, false) == 0 && two.uid == uid);
    assert(two.gids == std::vector<int>{uid});
    mgr.FinishGmsUidReservation(gsf, false);
    assert(mgr.bundleIdMap_.count(appId));
    assert(mgr.ReserveGmsUid(one, false) == 0 && one.uid == uid);
    auto info1 = makeBundle(one, "gms-1");
    auto info2 = makeBundle(two, "gms-2");
    assert(mgr.BeginGmsTransaction(gsf, uid, "install", "gms-1", ""));
    assert(fs::is_directory("hmdfs/" + gsf) && fs::is_directory("sharefs/" + gsf));
    assert(mgr.BeginGmsTransaction(gms, uid, "install", "gms-2", ""));
    assert(fs::is_directory("hmdfs/" + gms) && fs::is_directory("sharefs/" + gms));
    assert(mgr.CommitGmsBundle(info1, false) && mgr.CommitGmsBundle(info2, false));
    assert(mgr.RecoverGmsTransaction(gsf) && mgr.RecoverGmsTransaction(gms));
    assert(mgr.GetGmsSharedUid(100) == uid && mgr.GetGmsSharedUid(101) == -1);
    assert(mgr.ReserveGmsUid(two, true) == 0 && two.uid == uid);
    two.bundleUserInfo.userId = 101;
    assert(mgr.ReserveGmsUid(two, true) != 0);
    two.bundleUserInfo.userId = 100;
    std::vector<std::string> members;
    assert(mgr.GetGmsUidMembers(uid, members) && members == std::vector<std::string>({gms, gsf}));

    BundleDataMgr missingSlot;
    assert(missingSlot.ReserveGmsUid(one, false) == 0);
    missingSlot.bundleIdMap_.clear();
    missingSlot.FinishGmsUidReservation(gsf, true);
    assert(!missingSlot.gmsUidRecordsValid_);
    auto badClone = two;
    badClone.cloneInfos["1"] = {uid + 1, 100, 1};
    BundleDataMgr corrupted;
    corrupted.bundleInfos_[gms] = makeBundle(badClone, "gms-2");
    assert(corrupted.RestoreUidAndGid());
    assert(corrupted.ReserveGmsUid(one, false) != 0);
    BundleDataMgr collision;
    collision.bundleInfos_[gms] = info2;
    auto foreign = makeUser("other.stock");
    foreign.uid = uid;
    collision.bundleInfos_[foreign.bundleName] = makeBundle(foreign, "stock");
    assert(collision.RestoreUidAndGid());
    assert(!collision.gmsUidRecordsValid_ && collision.bundleIdMap_.count(appId) == 1);

    // Apply a user/ability write after the proposed update was captured.
    auto revision = makeBundle(two, "gms-3");
    revision.revision = 2;
    auto &current = mgr.bundleInfos_[gms].users[100];
    current.bundleUserInfo.enabled = false;
    current.bundleUserInfo.disabledAbilities.insert("Activity");
    assert(mgr.BeginGmsTransaction(gms, uid, "update", "gms-3", "gms-2"));
    fs::create_directories(GmsRoot(gms) + "/gms-2/android");
    fs::create_directories(GmsRoot(gms) + "/gms-3/android");
    mgr.store.fail = true;
    assert(!mgr.CommitGmsBundle(revision, true));
    assert(mgr.RecoverGmsTransaction(gms));
    assert(AbilityManagerHelper::calls == 0);
    assert(fs::exists(GmsRoot(gms) + "/gms-2/android"));
    assert(!fs::exists(GmsRoot(gms) + "/gms-3"));
    assert(mgr.bundleInfos_.at(gms).revision == 1);
    mgr.store.fail = false;
    assert(mgr.BeginGmsTransaction(gms, uid, "update", "gms-3", "gms-2"));
    fs::create_directories(GmsRoot(gms) + "/gms-3/android");
    assert(mgr.CommitGmsBundle(revision, true));
    assert(!mgr.bundleInfos_.at(gms).users.at(100).bundleUserInfo.enabled);
    assert(mgr.bundleInfos_.at(gms).users.at(100).bundleUserInfo.disabledAbilities.count("Activity"));
    // Re-run the real restore loop using the committed database view and the on-disk journal.
    BundleDataMgr restarted;
    restarted.bundleInfos_ = mgr.bundleInfos_;
    (void)restarted.bundleStateStorage_->HasBundleUserInfoJsonDb();
    assert(restarted.RestoreUidAndGid());
    restarted.RestoreGmsTransactions();
    assert(!fs::exists("journal/stream/bms_gms_stale"));
    assert(restarted.bundleIdMap_.at(appId) == gms);
    assert(restarted.RecoverGmsTransaction(gms));
    assert(AbilityManagerHelper::calls == 1);
    assert(!fs::exists(GmsRoot(gms) + "/gms-2"));
    assert(fs::exists(GmsRoot(gms) + "/gms-3/android"));

    TokenKit::tokens[gms] = 23;
    fs::create_directories("data/" + gms);
    assert(restarted.BeginGmsTransaction(gms, uid, "uninstall", "", ""));
    assert(!restarted.RecoverGmsTransaction(gms, 101));
    assert(fs::exists(GmsRoot(gms)));
    InstalldClient::GetInstance()->fail = true;
    assert(!restarted.RecoverGmsTransaction(gms, 100));
    assert(restarted.bundleIdMap_.count(appId));
    InstalldClient::GetInstance()->fail = false;
    TokenKit::fail = true;
    assert(!restarted.RecoverGmsTransaction(gms));
    assert(TokenKit::tokens.count(gms));
    TokenKit::fail = false;
    TokenKit::unavailable = true;
    assert(!restarted.RecoverGmsTransaction(gms));
    assert(TokenKit::tokens.count(gms) && restarted.bundleIdMap_.count(appId));
    TokenKit::unavailable = false;
    restarted.store.fail = true;
    assert(!restarted.RecoverGmsTransaction(gms));
    assert(restarted.bundleInfos_.count(gms) && restarted.bundleIdMap_.count(appId));
    assert(fs::exists(GmsJournalPath(gms)));
    assert(!TokenKit::tokens.count(gms) && !fs::exists(GmsRoot(gms)) && !fs::exists("data/" + gms));
    restarted.store.fail = false;
    assert(restarted.RecoverGmsTransaction(gms));
    assert(!restarted.bundleInfos_.count(gms) && restarted.bundleIdMap_.at(appId) == gsf);
    assert(restarted.BeginGmsTransaction(gsf, uid, "uninstall", "", ""));
    assert(restarted.RecoverGmsTransaction(gsf) && restarted.bundleIdMap_.count(appId) == 0);

    // A child exits after durable intent and side effects, before it can run any C++ guard.
    pid_t child = fork();
    assert(child >= 0);
    if (child == 0) {
        BundleDataMgr firstInstall;
        auto pending = makeUser(gms);
        assert(firstInstall.ReserveGmsUid(pending, false) == 0);
        assert(firstInstall.BeginGmsTransaction(gms, pending.uid, "install", "gms-9", ""));
        fs::create_directories(GmsRoot(gms) + "/gms-9/android");
        fs::create_directories("data/" + gms);
        _exit(0);
    }
    int rc = -1;
    assert(waitpid(child, &rc, 0) == child && WIFEXITED(rc) && WEXITSTATUS(rc) == 0);
    TokenKit::tokens[gms] = 99;
    BundleDataMgr retry;
    assert(retry.RestoreUidAndGid());
    retry.RestoreGmsTransactions();
    assert(retry.bundleIdMap_.count(appId));
    assert(retry.RecoverGmsTransaction(gms));
    assert(!retry.bundleIdMap_.count(appId) && !TokenKit::tokens.count(gms) && !fs::exists(GmsRoot(gms)));
    assert(!fs::exists("data/" + gms));
}
"""

def section(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin)]


def method(text, signature):
    return section(text, signature, "\n}\n") + "\n}\n"


def production(root, oh_root, temp, recount_installer=False, ordinary_uninstall=False):
    def applied(relative, component=PATCHES.relative_to("src/ohos_patches") / "src"):
        relative = component / relative
        source = temp / relative
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes((oh_root / relative).read_bytes())
        patch = root / "src/ohos_patches" / f"{relative}.patch"
        if patch.is_file():
            # SIG r1's installer patch has stale hunk lengths. The replay
            # materializes its exact body with recomputed hunk lengths.
            argv = ["git", "apply", "--recount", "--whitespace=nowarn", str(patch)] if (
                recount_installer and relative.name == "base_bundle_installer.cpp") else (
                ["patch", "-F0", "--batch", "-p1", "-i", str(patch)])
            subprocess.run(argv, cwd=temp, check=True, stdout=subprocess.DEVNULL)
        return source.read_text()

    dexopt = (root / "src/framework/app-bridge/package-manager/bms/android_dexopt_scheduler.cpp").read_text()
    mgr = applied("bundle_data_mgr.cpp")
    state = applied("bundle_state_storage.cpp")
    util = applied("bundle_util.cpp")
    installer = applied("base_bundle_installer.cpp")
    rdb = applied("rdb/rdb_data_manager.cpp")
    store = applied("bundle_data_storage_rdb.cpp")
    host = applied("bundle_mgr_host_impl.cpp")
    sdk = Path("base/security/access_token/interfaces/innerkits/accesstoken/src")
    token_client = applied("accesstoken_manager_client.cpp", sdk)
    token_kit = applied("accesstoken_kit.cpp", sdk).replace(' __attribute__((no_sanitize("cfi")))', "")
    # Keep the full adapter branch and its entry. Supply the stock HAP path
    # and the stock uninstall continuation at the OH boundary.
    install_entry = section(installer, "ErrCode BaseBundleInstaller::ProcessBundleInstall(",
                            "    // copy the haps to the dir")
    install_entry = install_entry.replace(
        "const std::string root = std::string(ServiceConstants::BUNDLE_MANAGER_SERVICE_PATH)",
        "const std::string root = fs::absolute(ServiceConstants::BUNDLE_MANAGER_SERVICE_PATH).string()")
    install_entry = install_entry.replace(
        "const std::string streamRoot = std::string(ServiceConstants::HAP_COPY_PATH)",
        "const std::string streamRoot = fs::absolute(ServiceConstants::HAP_COPY_PATH).string()")
    install_entry = install_entry.replace("std::chrono::system_clock::now()", "InstallClockNow()")
    uninstall_entry = section(installer, "ErrCode BaseBundleInstaller::ProcessBundleUninstall(",
                              "    InnerBundleInfo oldInfo;")
    adapter_helpers = section(installer, "enum class AdapterJsonType", "#endif")
    if "static bool AdapterPageProcessAllowed(" in adapter_helpers:
        # Keep #381 exercising the original entry with the real install-only
        # guard; the projected PAGE helpers share this fixture's fake loader.
        adapter_helpers = """
constexpr int RTLD_LOCAL = 0;
int testDlclose(void *) { return 0; }
#define dlopen testDlopen
#define dlsym testDlsym
#define dlclose testDlclose
""" + adapter_helpers + "\n#undef dlopen\n#undef dlsym\n#undef dlclose\n"
    adapter_gms_helpers = section(installer, "using AdapterSha256Fn", "#endif")
    adapter_gms_helpers = adapter_gms_helpers.replace("/system/etc/nanhaiplus-gms-uid-pins.json", "seal.json")
    events = applied("bundle_mgr_service_event_handler.cpp")
    worker = applied("bundle_installer.cpp")
    user_manager = applied("bundle_user_mgr_host_impl.cpp")
    installd = applied("installd/installd_host_impl.cpp")
    gallery_opener = ""
    if "ErrCode InstalldHostImpl::OpenGalleryInstallFile(" in installd:
        gallery_opener = section(installd, "ErrCode InstalldHostImpl::OpenGalleryInstallFile(",
                                 "ErrCode InstalldHostImpl::GetFileStat(")
        gallery_opener = gallery_opener.replace("std::string(ServiceConstants::BUNDLE_MANAGER_SERVICE_PATH)",
                                               "fs::absolute(ServiceConstants::BUNDLE_MANAGER_SERVICE_PATH).string()")
    else:
        gallery_opener = """
ErrCode InstalldHostImpl::OpenGalleryInstallFile(const std::string &, int32_t, int32_t &)
{
    return ERR_APPEXECFWK_INSTALLD_PARAM_ERROR;
}
"""
    atm_root = Path("base/security/access_token/services/accesstokenmanager/main/cpp/src")
    atm_info = applied("permission/accesstoken_info_manager.cpp", atm_root)
    atm_db = applied("database/access_token_db.cpp", atm_root)
    atm_service = applied("service/accesstoken_manager_service.cpp", atm_root)
    atm_query = ""
    if "int32_t AccessTokenInfoManager::QueryHapTokenID(" in atm_info:
        atm_query = section(atm_info, "int32_t AccessTokenInfoManager::QueryHapTokenID(",
                            "AccessTokenIDEx AccessTokenInfoManager::GetHapTokenID(")
    atm_remove = "int32_t AccessTokenInfoManager::RemoveHapTokenInfoInner("
    if "static bool IsGmsHapPackage(" in atm_info:
        atm_remove = "static bool IsGmsHapPackage("
    atm = """namespace Security::AccessToken {
#define LOGD(...)
#define LOGE(...)
""" + section(atm_info, atm_remove, "int AccessTokenInfoManager::RemoveNativeTokenInfo(") + atm_query + section(
        atm_service, "int32_t AccessTokenManagerService::GetHapTokenID(",
        "int32_t AccessTokenManagerService::AllocLocalTokenID(") + section(
        atm_service, "int AccessTokenManagerService::DeleteToken(",
        "int AccessTokenManagerService::GetTokenType(AccessTokenID tokenID, int32_t& tokenType)") + section(
        atm_db, "int32_t AccessTokenDb::QueryByPredicates(", "int32_t AccessTokenDb::DeleteAndInsertValues(") + """
#undef LOGD
#undef LOGE
#undef LOGI
#undef LOGC
}
"""
    install_public = section(installer, "ErrCode BaseBundleInstaller::InstallBundle(",
                             "void BaseBundleInstaller::SendStartInstallNotify(")
    install_public += section(installer, "ErrCode BaseBundleInstaller::InstallBundle(\n    const std::vector",
                              "ErrCode BaseBundleInstaller::InstallBundleByBundleName(")
    transform = ("bool " if "bool BundleDataStorageRdb::TransformStrToInfo(" in store else "void ")
    partial_rows = "    infos.merge(threadResults.front().validInfos);\n"
    if "Bundle records could not all be decoded" in store:
        partial = section(store, 'APP_LOGE_NOFUNC("Bundle records could not all be decoded")',
                          "        return false;\n    }\n#endif")
        partial_rows = partial[partial.index("        for (auto &result : threadResults) {"):]
    partial_rows = ("static void PublishPartialRows(std::vector<PartialRows> &threadResults, "
                    "std::map<std::string, InnerBundleInfo> &infos) {\n" + partial_rows + "}\n")
    verify_absent = ""
    if "bool BundleDataStorageRdb::VerifyStorageBundleAbsent(" in store:
        verify_absent = method(store, "bool BundleDataStorageRdb::VerifyStorageBundleAbsent(")
        if "TransResult(key, value, decoded)" in verify_absent:
            verify_absent = section(store, "struct ThreadResult {", "void ProcessRsult(") + (
                method(store, "InstallIdentityStatus BundleDataStorageRdb::ReadInstallIdentity(")
                if "InstallIdentityStatus BundleDataStorageRdb::ReadInstallIdentity(" in store else ""
            ) + verify_absent
    strict_copy = ""
    if "bool BundleUtil::CopyApkFile(" in util:
        strict_copy = section(util, "bool BundleUtil::CopyApkFile(", "bool BundleUtil::CopyFileFast(")
    permit = "class BundleInstallRestoreGuard { public: explicit operator bool() const { return true; } };"
    if "BundleInstallRestoreGuard::Current" in rdb:
        include = applied("rdb/rdb_data_manager.h", PATCHES.relative_to("src/ohos_patches") / "include")
        permit = section(include, "class BundleInstallRestoreGuard {", "#endif").replace(
            "ServiceConstants::BUNDLE_MANAGER_SERVICE_PATH", '"."')
        permit = 'constexpr char BUNDLE_RESTORE_GATE[] = "bmsdb.db.adapter-restore-gate";\n' + permit
        permit_definitions = section(rdb, "namespace {\nthread_local const BundleInstallRestoreGuard",
                                     "#endif")
    else:
        permit_definitions = ""
    restore_gate = ""
    if "class BundleRestoreGate {" in rdb:
        restore_gate = (
            permit + section(rdb, "class BundleRestoreGate {", "#endif") +
            section(rdb, "constexpr const char* BUNDLE_RESTORE_PENDING", "std::shared_ptr<NativeRdb::RdbStore> OpenBundleRestoreEvidence(") +
            ("static bool VerifyBundlePrimaryForInstall(int dir, const std::string &) "
             "{ return BundlePrimaryAvailableForInstall(dir); }\n" if
             "bool VerifyBundlePrimaryForInstall(" in rdb else "") +
            permit_definitions +
            section(rdb, "std::shared_ptr<NativeRdb::RdbStore> RdbDataManager::GetRdbStoreForWrite(", "#endif")
        )
    else:
        restore_gate = """
class BundleRestoreGate {};
static bool MarkBundleRestorePending(int, const std::string &) { return false; }
std::shared_ptr<NativeRdb::RdbStore> RdbDataManager::GetRdbStoreForWrite(ErrCode &result, BundleRestoreGate &)
{
    return GetRdbStore(result);
}
"""
    insert = section(rdb, "bool RdbDataManager::InsertData(const std::string &key", "\nbool RdbDataManager::InsertData(const NativeRdb::ValuesBucket")
    if "ErrCode RdbDataManager::InsertDataWithCode(" in insert:
        insert = insert[:insert.index("ErrCode RdbDataManager::InsertDataWithCode(")]
    if not permit_definitions:
        restore_gate += "\nbool InstallRestoreHeld() { return false; }\n"
    else:
        restore_gate += "\nbool InstallRestoreHeld() { return BundleInstallRestoreGuard::Current() != nullptr; }\n"
    # Inject the recovery marker at the InsertData call boundary, after
    # the verifier and the installer have produced the final record.
    if "bool BundleRestoreClear(" in restore_gate:
        before = '    APP_LOGD("InsertData start");'
        assert insert.count(before) == 1
        insert = insert.replace(before, """
    if (armRestoreOnWrite) {
        assert(realSignatureSuccesses > 0);
        const int dir = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        assert(dir >= 0);
        restoreStarted = MarkBundleRestorePending(dir, FIXTURE_RESTORE_PROOF);
        assert(restoreStarted != InstallRestoreHeld());
        close(dir);
        ++restoreInjections;
        armRestoreOnWrite = false;
    }
""" + before)
        before = '    if (rdbStore == nullptr) {'
        assert insert.count(before) == 1
        insert = insert.replace(before, before + """
        if (fs::exists(BUNDLE_RESTORE_PENDING)) ++blockedRestoreWrites;
""")
    user_removal = section(installer, "ErrCode BaseBundleInstaller::RemoveBundleUserData(",
                           "ErrCode BaseBundleInstaller::CheckInstallationFree(")
    # Platform quota and post-removal cleanup have dedicated stubs. Keep the
    # production access-token and per-user BMS commit sequence intact.
    quota = user_removal.index("    if (innerBundleInfo.GetApplicationBundleType()")
    remove = user_removal.index("    innerBundleInfo.RemoveInnerBundleUserInfo", quota)
    user_removal = user_removal[:quota] + user_removal[remove:]
    cleanup = user_removal.index("    result = DeleteArkProfile")
    user_removal = user_removal[:cleanup] + "    return ERR_OK;\n}\n"
    account_declarations = ""
    account_removal = method(user_manager, "ErrCode BundleUserMgrHostImpl::InnerRemoveUser(")
    if "const AccountRemovalRequest *request" in account_removal:
        include_dir = PATCHES.relative_to("src/ohos_patches") / "include"
        account_header = applied("bundle_user_mgr_host_impl.h", include_dir)
        storage_header = applied("bundle_data_storage_interface.h", include_dir)
        declarations = section(storage_header, "using AccountBundleInventory", ";") + ";\n"
        declarations += section(account_header, "struct AccountRemovalRequest {", "\n#endif")
        process = section(
            user_manager,
            "ErrCode BundleUserMgrHostImpl::ProcessRemoveUser(int32_t userId, const AccountRemovalRequest *request)",
            "\n#else",
        )
        # The shared-UID fixture observes the aggregate recovery guard. The
        # account-uninstall fixture separately exercises the BMS continuation.
        account_declarations = (
            "#define GMS_UID_GUARDED_ACCOUNT_REMOVE\n" + declarations +
            "\n// GMS_UID_AFTER_ACCOUNT_DECLARATIONS\n"
        )
        account_removal += process + "\n    return ContinueAccountRemoval(userId);\n}\n"
    ordinary_remove = (
        method(installer, "ErrCode BaseBundleInstaller::RemoveBundle(")
        if ordinary_uninstall else ""
    )
    sources = [
        ordinary_remove,
        "namespace Security::AccessToken {\n#define LOGD(...)\n#define LOGE(...)\n" +
        section(token_client, "AccessTokenIDEx AccessTokenManagerClient::GetHapTokenID(",
                "FullTokenID AccessTokenManagerClient::AllocLocalTokenID(") +
        section(token_kit, "AccessTokenID AccessTokenKit::GetHapTokenID(",
                "AccessTokenIDEx AccessTokenKit::GetHapTokenIDEx(") +
        "#undef LOGE\n#undef LOGD\n}\n",
        'constexpr const char *BMS_KEY = "KEY", *BMS_VALUE = "VALUE";',
        restore_gate, insert,
        section(rdb, "bool RdbDataManager::DeleteData(const std::string &key",
                "bool RdbDataManager::DeleteData(const NativeRdb::AbsRdbPredicates"),
        method(store, "bool BundleDataStorageRdb::DeleteStorageBundleInfo(")
            .replace("BundleDataStorageRdb::DeleteStorageBundleInfo(", "BundleDataStorageRdb::DeleteStorageBundleRow("),
        section(mgr, "bool BundleDataMgr::UpdateBundleInstallState(", "bool BundleDataMgr::AddInnerBundleInfo("),
        section(mgr, "void BundleDataMgr::InitStateTransferMap(", "bool BundleDataMgr::IsDisableState("),
        method(mgr, "bool BundleDataMgr::DeleteBundleInfo("),
        method(mgr, "bool BundleDataMgr::RemoveHspModuleByVersionCode("),
        method(mgr, "bool BundleDataMgr::RemoveInnerBundleUserInfo("),
        section(store, "bool BundleDataStorageRdb::SaveStorageBundleInfo(", "ErrCode BundleDataStorageRdb::SaveStorageBundleInfoWithCode("),
        section(mgr, "bool BundleDataMgr::SaveInnerBundleInfo(", "bool BundleDataMgr::GetInnerBundleUserInfoByUserId("),
        section(rdb, "bool RdbDataManager::QueryAllData(", "bool RdbDataManager::CreateTable("),
        section(store, "bool BundleDataStorageRdb::LoadAllData(", transform + "BundleDataStorageRdb::TransformStrToInfo("),
        section(state, "namespace {", "}  // namespace AppExecFwk").replace(
            "/data/service/el1/public/bms/bundle_manager_service/bundle_user_info.json", "journal/bundle_user_info.json"),
        section(mgr, "bool BundleDataMgr::LoadDataFromPersistentStorage(", "bool BundleDataMgr::IsBopdModeEnabled("),
        section(mgr, "void BundleDataMgr::CompatibleOldBundleStateInKvDb(", "bool BundleDataMgr::UpdateBundleInstallState("),
        section(mgr, "ErrCode BundleDataMgr::GenerateBundleId(", "#ifdef OH_ADAPTER_ANDROID\nbool BundleDataMgr::IsGmsPackage"),
        section(mgr, "bool BundleDataMgr::IsGmsPackage", "#endif\n\nErrCode BundleDataMgr::SetModuleUpgradeFlag"),
        section(mgr, "void BundleDataMgr::RecycleUidAndGid(", "void BundleDataMgr::RestoreSandboxUidAndGid("),
        "#define stat(path, info) testInputStat(path, info)\n" +
        section(util, "ErrCode BundleUtil::CheckFilePath(const std::string", "ErrCode BundleUtil::CheckAppFilePath(") +
        section(util, "ErrCode BundleUtil::CheckFilePath(const std::vector", "bool BundleUtil::CheckSystemSize(") +
        section(util, "ErrCode BundleUtil::GetHapFilesFromBundlePath(", "int64_t BundleUtil::GetCurrentTime(") +
        "#undef stat\n#define chown testChown\n" +
        section(util, "std::string BundleUtil::CreateTempDir(", "std::string BundleUtil::CreateInstallTempDir(") +
        "#undef chown\n",
        "#define sendfile testSendfile\n" + strict_copy + "#undef sendfile\n",
        adapter_helpers,
        "#define memfd_create testMemfdCreate\n#define mmap testMmap\n#define open testOpen\n"
        "#define dlsym testDlsym\n" + adapter_gms_helpers +
        "#undef memfd_create\n#undef mmap\n#undef open\n#undef dlsym\n",
        install_public, atm, gallery_opener, partial_rows, verify_absent,
        method(worker, "void BundleInstaller::Uninstall(const UninstallParam &uninstallParam)"),
        account_removal,
        method(user_manager, "ErrCode BundleUserMgrHostImpl::CreateNewUser(")
            .replace("system::GetBoolParameter", "OHOS::system::GetBoolParameter"),
        "#define DEVICE_USAGE_STATISTICS_ENABLED\n#define PERIOD_ANNUALLY 0\n" +
        section(dexopt, "bool AndroidDexoptScheduler::CollectCandidates(", "ErrCode AndroidDexoptScheduler::RunRound(") +
        "#undef PERIOD_ANNUALLY\n#undef DEVICE_USAGE_STATISTICS_ENABLED\n",
        section(events, "void BMSEventHandler::ScanInstallDir(", "void BMSEventHandler::GetPreInstallRootDirList("),
        section(installer, "void BaseBundleInstaller::RestoreHaps(", "void BaseBundleInstaller::SendBundleSystemEvent("),
        "#define dlopen testDlopen\n#define dlsym testDlsym\n" + install_entry +
        "    return ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR;\n}\n#undef dlopen\n#undef dlsym\n",
        uninstall_entry + """    InnerBundleInfo oldInfo;
    if (!InitTempBundleFromCache(oldInfo, isBundleExist_, bundleName) || !isBundleExist_) {
        return ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE;
    }
    if (oldInfo.GetInnerBundleUserInfos().size() > 1) {
        return RemoveBundleUserData(oldInfo, installParam, !installParam.isRemoveUser);
    }
    return stockUninstall(*this, *dataMgr_, bundleName, userId_, uid, installParam);
}
""",
        section(installer, "ErrCode BaseBundleInstaller::UninstallBundle(", "bool BaseBundleInstaller::IsAllowEnterPrise("),
        section(installer, "ErrCode BaseBundleInstaller::UninstallBundleByUninstallParam(",
                "bool BaseBundleInstaller::UninstallAppControl("),
        user_removal,
        section(installer, "ErrCode BaseBundleInstaller::ParseHapPaths(", "void BaseBundleInstaller::ChangeFileStatByParsedPaths("),
        section(host, "bool BundleMgrHostImpl::GetBundlesForUid(", "ErrCode BundleMgrHostImpl::GetNameForUid("),
        section(host, "int32_t BundleMgrHostImpl::GetUidByBundleName(", "int BundleMgrHostImpl::GetUidByDebugBundleName("),
    ]
    return account_declarations + "\n".join(sources)


MUTANTS = {
    "switch-default-on": ('*readable = rc == PARAM_CODE_NOT_FOUND;\n        }\n        return false;',
                          '*readable = rc == PARAM_CODE_NOT_FOUND;\n        }\n        return rc == PARAM_CODE_NOT_FOUND;'),
    "vending-admitted": (
        'bool BundleDataMgr::IsGmsPackage(const std::string &name)\n{\n'
        '    return name == "com.google.android.gsf" || name == "com.google.android.gms";',
        'bool BundleDataMgr::IsGmsPackage(const std::string &name)\n{\n'
        '    return name == "com.google.android.gsf" || name == "com.google.android.gms" || name == "com.android.vending";'),
    "unverified-set-admitted": ('if (expected == hashes)', 'if (!expected.empty())'),
    "duplicate-split-admitted": ('if (std::adjacent_find(hashes.begin(), hashes.end()) != hashes.end())',
                                 'if (false)'),
    "mixed-apk-hap": ('return !paths.empty() && !allUsers && !hasSharedBundles &&',
                      'return !paths.empty() && !allUsers && !hasSharedBundles ||'),
    "staging-not-required": ('return privateSnapshot && !dataClone', 'return !dataClone'),
    "multiuser-apk-request": ('!paths.empty() && !allUsers && !hasSharedBundles', '!paths.empty() && !hasSharedBundles'),
    "clone-apk": ('privateSnapshot && !dataClone &&', 'privateSnapshot &&'),
    "wrong-user-apk": ('requestedUser == activeUser &&', 'true &&'),
    "major-apk": ('&& major == 0 && pinned', '&& pinned'),
    "unpinned-apk": ('&& major == 0 && pinned', '&& major == 0'),
    "cross-user-join": ('if (userInfo.uid / Constants::BASE_USER_RANGE != user)', 'if (false)'),
    "cross-user-update": ('member->second.uid / Constants::BASE_USER_RANGE != user', 'false'),
    "commit-after-storage-failure": (
        'info.SetBundleStatus(bundle->second.GetBundleStatus());\n    }\n    if (!dataStorage_->SaveStorageBundleInfo(info))',
        'info.SetBundleStatus(bundle->second.GetBundleStatus());\n    }\n    if (!dataStorage_->SaveStorageBundleInfo(info) && false)'),
    "lost-concurrent-state": ('info.AddInnerBundleUserInfo(latest);', 'info.AddInnerBundleUserInfo(proposed);'),
    "early-uid-release": ('if (!CleanupGmsInstall(name, record.uid, installed) || !FinalizeGmsUninstall(name, user)) {',
                          'FinishGmsUidReservation(name, false);\n        if (!CleanupGmsInstall(name, record.uid, installed) || !FinalizeGmsUninstall(name, user)) {'),
    "uninstall-ignores-storage-failure": ('|| !FinalizeGmsUninstall(name, user)', '|| (!FinalizeGmsUninstall(name, user) && false)'),
    "restore-accepts-clone": ('info.GetInnerBundleUserInfos().size() != 1 || !user.cloneInfos.empty() ||',
                              'info.GetInnerBundleUserInfos().size() != 1 ||'),
    "missing-slot-is-silently-ignored": ('const auto slot = bundleIdMap_.find(id);\n    if (slot == bundleIdMap_.end()) {\n        gmsUidRecordsValid_ = false;',
                                         'const auto slot = bundleIdMap_.find(id);\n    if (slot == bundleIdMap_.end()) {'),
    "cleanup-deletes-committed-generation": ('deployed ? record.previous : record.generation',
                                             'deployed ? record.generation : record.previous'),
    "founder-filesystem-missing": ('if (operation == "install") {\n        const int32_t id',
                                    'if (false) {\n        const int32_t id'),
    "crash-loses-journal": ('auto slot = bundleIdMap_.try_emplace(id, name).first;',
                            'continue;\n        auto slot = bundleIdMap_.try_emplace(id, name).first;'),
}


CASES_R2_FAIL = (
    "empty-rdb-token", "empty-rdb-data", "empty-rdb-commit", "token-ipc", "profiles-on", "profiles-off",
    "pin", "major", "clone", "cross-user", "chown", "chmod", "directory", "enabled-state",
    "state-write-retry", "uid-collision",
)
CASES_BOTH_PASS = ("failed-rdb", "commit-failure", "token-failure", "data-failure", "update", "committed-restart",
                   "group-identity")
CASES_R3_ONLY = ("sealed-bytes",)
CASES_FOLLOWUP = ("rename-pin", "sealed-splits", "ordinary-large-set", "failed-rdb-no-journal",
                  "corrupt-rdb-row", "fallback-generation", "copy-short", "token-delete-readback",
                  "token-service-permission", "token-service-persistent-write", "token-service-cache-miss",
                  "dexopt-partial-stats", "rdb-delete-readback", "invalid-caller-uid", "ordinary-stream-protection",
                  "token-service-cursor-error", "token-service-stock-revocation",
                  "signature-gms", "signature-vending", "signature-off", "signature-off-ordinary", "signature-reject",
                  "signature-missing-library", "signature-off-update", "signature-wrong-vending-signer",
                  "signature-wrong-vending-update", "signature-group-off-update", "signature-vending-untrusted-update",
                  "signature-vending-wrong-cached-leaf")

LIFECYCLE_MUTANTS = {
    "d2-native-extraction-uses-plain-abi": (
        "epLibs.cpuAbi = AdapterLibsAbiArg(primaryAbi, adapterStrictLibs);",
        "epLibs.cpuAbi = primaryAbi;",
        "d2-native-extract-on",
    ),
    "d2-staged-recheck-rereads-property": (
        "if (!AdapterParseMembers(deploymentPaths, installParam.userId, fn, adapterMembers) ||\n"
        "                    !AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn, gmsSwitch)) {",
        "if (!AdapterParseMembers(deploymentPaths, installParam.userId, fn, adapterMembers) ||\n"
        "                    !AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn, "
        'OHOS::system::GetBoolParameter("persist.oh.adapter.gms_d2", false))) {',
        "d2-install-snapshot-staged",
    ),
    "d2-native-extraction-ignores-snapshot": (
        "const bool adapterStrictLibs = AdapterStrictLibs(adapterFactsFn, gmsSwitch);",
        "const bool adapterStrictLibs = false;",
        "d2-native-extract-on",
    ),
    "d2-denial-uses-off-path": ("if (!d2Readable) {", "if (false && !d2Readable) {", "d2-install:denied:mismatch"),
    "d2-malformed-uses-off-path": (
        '*readable = enabled || setting == "false" || setting == "0" || setting == "n" ||\n'
        '            setting == "no" || setting == "off";',
        "*readable = true;",
        "d2-install:malformed:mismatch",
    ),
    "d2-split-check-rereads-property": (
        "if (!AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn, gmsSwitch)) {",
        "if (!AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn, "
        'OHOS::system::GetBoolParameter("persist.oh.adapter.gms_d2", false))) {',
        "d2-install-snapshot",
    ),
    "d2-signed-recheck-rereads-property": (
        "if (!AdapterParseMembers(bundlePaths, installParam.userId, fn, adapterMembers) ||\n"
        "                    !AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn, gmsSwitch)) {",
        "if (!AdapterParseMembers(bundlePaths, installParam.userId, fn, adapterMembers) ||\n"
        "                    !AdapterCheckApkSet(adapterMembers, adapterSplits, adapterPackageAbi, adapterFactsFn, "
        'OHOS::system::GetBoolParameter("persist.oh.adapter.gms_d2", false))) {',
        "d2-install-snapshot-on",
    ),
    "vending-skips-pinned-signer": (
        "if (verifyVending && std::strcmp(verifiedFingerprint.data(), ADAPTER_VENDING_SIGNER) != 0)",
        "if (false && verifyVending && std::strcmp(verifiedFingerprint.data(), ADAPTER_VENDING_SIGNER) != 0)",
        "signature-wrong-vending-update"),
    "verified-vending-loses-verifier-when-off": (
        "verifyVending = gmsSwitch || trusted;",
        "verifyVending = gmsSwitch;",
        "signature-off-update"),
    "legacy-vending-can-gain-fingerprint-in-place": (
        "if (update && !trusted)",
        "if (false && update && !trusted)",
        "signature-vending-wrong-cached-leaf"),
    "install-skips-invalid-uid-gate": (
        "if (!verifySignatures) {\n                if (!dataMgr->IsBundleIdAllocationAllowed())",
        "if (!verifySignatures) {\n                if (false && !dataMgr->IsBundleIdAllocationAllowed())",
        "uid-collision"),
    "split-deploys-mutable-input": ('const std::string &splitSrc = deploymentPaths[sp - adapterMembers.data()]',
                                     'const std::string &splitSrc = sp->first', "sealed-splits"),
    "allocate-view-before-admission": (
        "if (protectedRequest && !AdapterGmsAdmit(true, supportDataCloneInstall_, userId_, adapterUserId,",
        "AdapterApkReadView premature {}; size_t budget = 65536; AdapterReadApk(bundlePaths[0], sources[0], budget, premature);\n"
        "                if (!AdapterGmsAdmit(true, supportDataCloneInstall_, userId_, adapterUserId,", "pin"),
    "ignore-unreadable-db-without-journal": (
        "std::unique_lock<std::shared_mutex> uidLock(bundleIdMapMutex_);\n"
        "            gmsJournalReadable_ = false;\n            gmsUidRecordsValid_ = false;",
        "std::unique_lock<std::shared_mutex> uidLock(bundleIdMapMutex_);\n"
        "            if (!gmsUidMembers_.empty()) { gmsJournalReadable_ = false; gmsUidRecordsValid_ = false; }",
        "failed-rdb-no-journal"),
    "install-bypasses-restore-permit": (
        "    const std::vector<std::string> &bundlePaths, const InstallParam &installParam, const Constants::AppType appType)\n"
        "{\n#ifdef OH_ADAPTER_ANDROID\n    const BundleInstallRestoreGuard restoreGuard;\n",
        "    const std::vector<std::string> &bundlePaths, const InstallParam &installParam, const Constants::AppType appType)\n"
        "{\n#ifdef OH_ADAPTER_ANDROID\n    const TestAlwaysAdmitted restoreGuard;\n",
        "install-admission-frozen"),
    "install-bypasses-admission": ("if (protectedRequest && !AdapterGmsAdmit(true, supportDataCloneInstall_, userId_, adapterUserId,",
                                  "if (false && protectedRequest && !AdapterGmsAdmit(true, supportDataCloneInstall_, userId_, adapterUserId,",
                                  "pin"),
    "storage-delete-skips-readback": ("if (!dataStorage_->VerifyStorageBundleAbsent(name))",
                                      "if (false && !dataStorage_->VerifyStorageBundleAbsent(name))",
                                      "rdb-delete-readback"),
    "invalid-caller-becomes-user-zero": ("if (appIndex != 0 || callingUid < 0 || userId !=",
                                        "if (appIndex != 0 || userId !=", "invalid-caller-uid"),
    "stream-bypasses-staging-with-switch-on": ("if (!stageStream && original.compare(0, streamRoot.size(), streamRoot) == 0)",
                                              "if (original.compare(0, streamRoot.size(), streamRoot) == 0)",
                                              "ordinary-stream-protection"),
    "install-misses-journal": ('!dataMgr->BeginGmsTransaction(pkg, gmsUser.uid, gmsUpdate ? "update" : "install",',
                              'false && !dataMgr->BeginGmsTransaction(pkg, gmsUser.uid, gmsUpdate ? "update" : "install",',
                              "empty-rdb-token"),
    "update-kills-before-commit": ("const bool committed = gmsMember",
                                   "if (gmsUpdate) AbilityManagerHelper::UninstallApplicationProcesses(pkg, gmsUser.uid, true);\n"
                                   "                    const bool committed = gmsMember", "update"),
}


PARSER_MUTANT = (
    "manifest-ignores-read-view",
    "unzFile zip = oh_adapter::OpenApkInput(zipPath.c_str());",
    "unzFile zip = unzOpen(zipPath.c_str());",
)


def check_tracked_anchors(root):
    # The anchors edit files generated by applying these OH diffs. Use the
    # postimage of each hunk in the source-only pass, with boundaries between
    # hunks. Full mutation runs also verify uniqueness in the applied code.
    patches = root / PATCHES / "src"
    text = "\n".join(
        "\n".join(line[1:] if line.startswith((" ", "+")) and not line.startswith("+++ ") else
                  "\0" if line.startswith("@@ ") else ""
                  for line in (patches / f"{name}.cpp.patch").read_text().splitlines()
                  if not line.startswith("-"))
        for name in ("bundle_data_mgr", "base_bundle_installer", "bundle_mgr_host_impl")
    )
    for name, (before, _) in MUTANTS.items():
        mutanchors.check(name, text, before)
    for name, (before, _, _) in LIFECYCLE_MUTANTS.items():
        mutanchors.check(name, text, before)
    name, before, _ = PARSER_MUTANT
    parser = root / "src/framework/app-bridge/package-manager/jni/apk_manifest_parser.cpp"
    mutanchors.check(name, parser.read_text(), before)
    mutanchors.done(len(MUTANTS) + len(LIFECYCLE_MUTANTS) + 1)


def fixture_source(header, program, cases):
    transactional = "#define HAS_TRANSACTIONAL_TOKEN_DELETE\n" if (
        "RemoveHapTokenInfo(AccessTokenID id, bool isTokenReserved, bool transactional)" in program
    ) else ""
    declarations, separator, body = program.partition("\n// GMS_UID_AFTER_ACCOUNT_DECLARATIONS\n")
    return transactional + CPP + (declarations + "\n" if separator else "") + header + (
        body if separator else program
    ) + cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oh-root", type=Path, default=os.environ.get("OH_ROOT"))
    parser.add_argument("--baseline", type=Path, help="checkout of the rejected R2 candidate")
    parser.add_argument("--selftest-mutations", action="store_true")
    parser.add_argument("--r3", type=Path, help="exact checkout of the sealed R3 candidate")
    parser.add_argument("--m402a-base", type=Path, help="exact be4a5b11 checkout for A fault-order controls")
    parser.add_argument("--m402sig-base", type=Path, help="pre-signature checkout for signature gate comparisons")
    parser.add_argument("--m402sig-r1", type=Path, help="SIG r1 checkout for installer identity regressions")
    parser.add_argument("--m402sig-r2", type=Path, help="SIG r2 checkout for missing identity fields and recovery")
    parser.add_argument("--m402sig-r3", type=Path, help="exact bb755017 checkout for all-default protected identity comparison")
    parser.add_argument("--sig-identity-only", action="store_true", help="run SIG identity and OFF controls only")
    parser.add_argument("--restore-entry-base", type=Path, help="exact a44d7a12 checkout")
    parser.add_argument("--restore-commit-base", type=Path, help="exact af1792f0 checkout")
    parser.add_argument("--restore-commit-apk", type=Path, help="frozen signed Vending base APK")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    if args.selftest_mutations and os.environ.get("NH_MUT_ANCHORS_ONLY") == "1":
        if mutanchors is None:
            raise RuntimeError("missing mutation anchor helper")
        check_tracked_anchors(root)
    hostreq.require_linux(Path(__file__).name, "OH memfd and Linux SQLite link options")
    if args.oh_root is None:
        args.oh_root = Path.home() / "os_source/oh.7.0.0.39"
        if not args.oh_root.is_dir():
            hostreq.skip(Path(__file__).name, "set OH_ROOT to the OH 7.0.0.39 source tree")
    fixture = root / "tool/tests/data/gms_uid"
    compiler = os.environ.get("CXX", "c++")
    shas = root / "src/framework/app-bridge/package-manager/jni/apk_sha256.cpp"
    with tempfile.TemporaryDirectory(prefix="gms-uid-") as work:
        work = Path(work)
        source = work / "harness.cpp"
        binary = work / "harness"
        header = (fixture / "installer_host.h").read_text() + (fixture / "token_service_host.h").read_text()

        minizip = args.oh_root / "third_party/zlib/contrib/minizip"
        objects = []
        for name in ("unzip", "ioapi"):
            output = work / (name + ".o")
            subprocess.run([os.environ.get("CC", "cc"), "-c", str(minizip / (name + ".c")), "-o", str(output)],
                           check=True)
            objects.append(str(output))
        includes = work / "stub"
        (includes / "hilog").mkdir(parents=True)
        (includes / "hilog/log.h").write_text("")
        (includes / "oh_adapter_log.h").write_text(LOG_STUB)
        manifest_source = shas.with_name("apk_manifest_parser.cpp")
        archive = work / "view.zip"
        replacement = work / "replacement.zip"
        for apk, package in ((archive, "org.example.pinned"), (replacement, "org.example.replacement")):
            manifest = apk.with_suffix(".axml")
            axml(manifest, package, None, APP)
            with zipfile.ZipFile(apk, "w", compression=zipfile.ZIP_DEFLATED) as output:
                output.write(manifest, "AndroidManifest.xml")

        def compile_program(program, cases, manifest=manifest_source):
            source.write_text(fixture_source(header, program, cases))
            args_cc = [compiler, "-std=c++17", "-pthread", "-DOH_ADAPTER_ANDROID", "-DOH_ADAPTER_APK_READ_VIEWS"]
            subprocess.run(args_cc + [
                "-I", str(args.oh_root / "third_party/json/single_include"),
                "-I", str(args.oh_root / "third_party/sqlite/include"),
                "-I", str(shas.parent),
                "-I", str(includes),
                "-I", str(minizip),
                str(source), str(shas), str(shas.with_name("apk_install_signature.cpp")), str(manifest), str(shas.with_name("axml_parser.cpp")), *objects, "-l:libsqlite3.so.0", "-lcrypto", "-lz", "-o", str(binary),
            ], check=True)

        def run(*scenario):
            with tempfile.TemporaryDirectory(prefix="scenario-", dir=work) as case:
                env = dict(os.environ, APK_VIEW_FIXTURE=str(archive), APK_VIEW_REPLACEMENT=str(replacement))
                if args.restore_commit_apk:
                    env["RESTORE_COMMIT_APK"] = str(args.restore_commit_apk.resolve())
                return subprocess.run([str(binary), *scenario], cwd=case, capture_output=True, text=True, env=env, timeout=90)

        def check_case(case, rc):
            result = run(case)
            print(f"{case}: rc={result.returncode}")
            print(result.stdout + result.stderr, end="")
            if result.returncode != rc or not (result.stdout if rc == 0 else result.stderr):
                raise RuntimeError(f"{case}: expected normal exit {rc}")
            return result.stdout

        code = production(root, args.oh_root.resolve(), work / "new")
        lifecycle = (fixture / "lifecycle_cases.cpp").read_text().replace(
            "int main(int argc, char **argv)", (fixture / "restore_entry_cases.h").read_text() +
            "\nint main(int argc, char **argv)")
        if args.restore_entry_base:
            if not args.restore_commit_apk:
                parser.error("--restore-entry-base requires --restore-commit-apk")
            operations = ("first", "update", "whole", "module", "hsp", "hsp-version", "user")
            rejected = production(args.restore_entry_base.resolve(), args.oh_root.resolve(), work / "restore-entry-base")
            normal_and_io = tuple("entry:" + op + ":ok" for op in operations) + ("entry:first:off",) + tuple(
                "entry:" + op + ":io" for op in operations)
            frozen = tuple("entry:" + op + ":frozen" for op in operations) + (
                "entry:first:during", "entry:update:during")
            print("Restore admission baseline")
            compile_program(rejected, lifecycle)
            for case in frozen + ("entry:first:exclusive", "entry:first:read-error", "account-removal-frozen", "account-creation-frozen"):
                check_case(case, 1)
            baseline = {case: check_case(case, 0) for case in normal_and_io}
            print("Restore admission candidate")
            compile_program(code, lifecycle)
            for case in frozen + ("entry:first:exclusive", "entry:first:read-error", "account-removal-frozen", "account-creation-frozen"):
                check_case(case, 0)
            check_case("account-removal-admitted", 0)
            check_case("account-creation-admitted", 0)
            check_case("entry:hsp:callback", 0)
            check_case("entry:hsp:callback-refused", 0)
            for case, previous in baseline.items():
                current = check_case(case, 0)
                if case.endswith(":io"):
                    assert previous == current, f"changed ordinary I/O failure: {case}"

        if args.restore_commit_base:
            if not args.restore_commit_apk:
                parser.error("--restore-commit-base requires --restore-commit-apk")
            controls = ("signature-restore-first", "signature-restore-update")
            old = production(args.restore_commit_base.resolve(), args.oh_root.resolve(), work / "restore-commit-base")
            compile_program(old, lifecycle)
            print("Restore commit baseline")
            for case in controls + ("signature-restore-uninstall", "signature-restore-hsp-uninstall"):
                check_case(case, 1)
            compile_program(code, lifecycle)
            print("Restore commit candidate")
            for case in controls + ("signature-restore-positive", "signature-restore-signature-negative",
                                    "signature-restore-uninstall", "signature-restore-hsp-uninstall"):
                check_case(case, 0)

        if args.baseline:
            rejected = production(args.baseline.resolve(), args.oh_root.resolve(), work / "old")
            compile_program(rejected, lifecycle)
            print("R2 rejected")
            for case in CASES_R2_FAIL:
                check_case(case, 1)
            for case in CASES_BOTH_PASS:
                check_case(case, 0)

        if args.r3:
            r3 = production(args.r3.resolve(), args.oh_root.resolve(), work / "r3")
            compile_program(r3, lifecycle)
            print("R3 rejected")
            for case in ("pin", "rename-pin", "ordinary-large-set",
                         "failed-rdb-no-journal", "corrupt-rdb-row", "fallback-generation", "copy-short",
                         "token-delete-readback", "token-service-permission", "token-service-persistent-write",
                         "token-service-cache-miss", "dexopt-partial-stats",
                         "rdb-delete-readback", "invalid-caller-uid", "token-service-cursor-error"):
                check_case(case, 1)
            check_case("sealed-splits", 0)
            check_case("regular-input-required", 0)

        a_controls = ("token-service-off-gsf", "token-service-off-gms")
        if args.m402a_base:
            old = production(args.m402a_base.resolve(), args.oh_root.resolve(), work / "m402a-base")
            compile_program(old, lifecycle)
            for case in a_controls:
                check_case(case, 1)
            check_case("token-service-persistent-write", 0)
        if args.m402sig_base:
            old = production(args.m402sig_base.resolve(), args.oh_root.resolve(), work / "m402sig-base")
            compile_program(old, lifecycle)
            for case in ("signature-off", "signature-off-ordinary-baseline"):
                check_case(case, 0)
            for case in ("signature-gms", "signature-vending", "signature-reject", "signature-missing-library",
                         "signature-wrong-vending-signer", "signature-wrong-vending-update",
                         "signature-group-off-update", "signature-vending-untrusted-update"):
                check_case(case, 1)
        sig_controls = ("signature-rdb-error", "signature-unreadable-member", "signature-unloaded-vending")
        if args.m402sig_r1:
            old = production(args.m402sig_r1.resolve(), args.oh_root.resolve(), work / "m402sig-r1",
                             recount_installer=True)
            compile_program(old, lifecycle)
            print("SIG r1 rejected")
            for case in sig_controls + a_controls:
                check_case(case, 1)
        sig_r3 = ("signature-vending-field-off", "signature-vending-field-on",
                  "signature-gms-field-off", "signature-gms-field-on", "signature-vending-default-off",
                  "signature-gms-default-off", "rdb-delete-retry-install")
        if args.m402sig_r2:
            old = production(args.m402sig_r2.resolve(), args.oh_root.resolve(), work / "m402sig-r2")
            compile_program(old, lifecycle)
            print("SIG r2 rejected")
            for case in sig_r3:
                check_case(case, 1)
        sig_r4 = ("signature-gms-all-defaults-off", "signature-gms-all-defaults-on")
        if args.m402sig_r3:
            old = production(args.m402sig_r3.resolve(), args.oh_root.resolve(), work / "m402sig-r3")
            compile_program(old, lifecycle)
            print("SIG r3 rejected all-default identity")
            for case in sig_r4:
                check_case(case, 1)
        compile_program(code, lifecycle)
        for case in sig_r4 + ("signature-identity-present-gms", "signature-identity-present-vending") + sig_r3 + sig_controls:
            check_case(case, 0)
        for case in a_controls:
            check_case(case, 0)
        if args.sig_identity_only:
            for case in CASES_FOLLOWUP:
                if case.startswith("signature-"):
                    check_case(case, 0)
            return 0
        print("R3 follow-up candidate")
        for state in ("true", "false", "absent"):
            for pin in ("match", "mismatch"):
                check_case(f"d2-install:{state}:{pin}", 0)
        check_case("d2-install:denied:mismatch", 0)
        check_case("d2-install:malformed:mismatch", 0)
        check_case("d2-install-snapshot", 0)
        check_case("d2-install-snapshot-on", 0)
        check_case("d2-install-snapshot-staged", 0)
        check_case("d2-native-extract-on", 0)
        check_case("d2-native-extract-off", 0)
        check_case("install-admission-frozen", 0)
        if code.startswith("#define GMS_UID_GUARDED_ACCOUNT_REMOVE\n"):
            check_case("account-removal-frozen", 0)
            check_case("account-removal-admitted", 0)
        for case in CASES_R2_FAIL + CASES_BOTH_PASS + CASES_R3_ONLY + CASES_FOLLOWUP + ("read-view-minizip", "regular-input-required",
                                                                       "ordinary-staged-manifest", "gallery-readonly"):
            check_case(case, 0)

        compile_program(code, CASES)
        result = run()
        if result.returncode != 0:
            raise RuntimeError(result.stderr)
        print("PASS: shared admission, data-manager contracts, rollback and retry")
        if args.selftest_mutations:
            for name, (before, after) in MUTANTS.items():
                if not mutanchors.check(name, code, before):
                    raise RuntimeError(f"invalid mutant anchor for {name}")
                compile_program(code.replace(before, after), CASES)
                result = run()
                if result.returncode == 0 or "assert" not in result.stderr.lower():
                    raise RuntimeError(f"mutant {name} did not fail a test assertion")
                print(f"KILLED: {name}")
            for name, (before, after, case) in LIFECYCLE_MUTANTS.items():
                if not mutanchors.check(name, code, before):
                    raise RuntimeError(f"invalid mutant anchor for {name}")
                compile_program(code.replace(before, after), lifecycle)
                result = run(case)
                rejected = result.returncode == 1 and "FAIL " in result.stderr
                assertion = result.returncode == -signal.SIGABRT and "assert" in result.stderr.lower()
                if not rejected and not assertion:
                    raise RuntimeError(f"mutant {name} did not fail a {case} behavior assertion")
                print(f"KILLED: {name} ({case})")
            name, before, after = PARSER_MUTANT
            manifest = manifest_source.read_text()
            if not mutanchors.check(name, manifest, before):
                raise RuntimeError(f"invalid mutant anchor for {name}")
            mutated = work / manifest_source.name
            mutated.write_text(manifest.replace(before, after))
            compile_program(code, lifecycle, mutated)
            check_case("read-view-minizip", 1)
            print(f"KILLED: {name} (read-view-minizip)")


if __name__ == "__main__":
    main()
