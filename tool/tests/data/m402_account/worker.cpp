#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <functional>
#include <future>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <new>
#include <shared_mutex>
#include <set>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#define APP_LOGD(...)
#define APP_LOGE(...)
#define APP_LOGE_NOFUNC(...)
#define APP_LOGI(...)
#define APP_LOGI_NOFUNC(...)
#define APP_LOGW(...)
#define BUNDLE_MANAGER_HITRACE_CHAIN_NAME(...)
#define HITRACE_METER(...)
#define LOG_D(...)
#define LOG_E(...)
#define LOG_I(...)
#define LOG_W(...)
#define HITRACE_METER_NAME_EX(...)

using ErrCode = int32_t;
constexpr ErrCode ERR_OK = 0;
constexpr ErrCode ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE = 70;
constexpr ErrCode ERR_APPEXECFWK_USER_NOT_INSTALL_HAP = 71;
constexpr ErrCode ERR_APPEXECFWK_RMV_USERINFO_ERROR = 72;
constexpr ErrCode ERR_APPEXECFWK_UNINSTALL_STATE_NOT_ALLOW = 73;
constexpr ErrCode ERR_APPEXECFWK_UNINSTALL_DISPOSED_RULE_FAILED = 74;
constexpr ErrCode ERR_APPEXECFWK_UNINSTALL_BUNDLE_MGR_SERVICE_ERROR = 75;
constexpr ErrCode ERR_APPEXECFWK_USER_NOT_EXIST = 76;
constexpr ErrCode ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR = 77;
constexpr ErrCode ERR_BUNDLE_MANAGER_INTERNAL_ERROR = 78;
constexpr ErrCode ERR_APPEXECFWK_DB_DO_NOT_RESPOND = 79;
constexpr ErrCode ERR_APPEXECFWK_INSTALL_PARAM_ERROR = 80;
constexpr ErrCode ERR_APPEXECFWK_INSTALL_ZERO_USER_WITH_NO_SINGLETON = 81;
constexpr ErrCode INJECTED_WRITE_FAILURE = 82;
constexpr ErrCode ERR_APPEXECFWK_CLONE_UNINSTALL_INTERNAL_ERROR = 83;
constexpr ErrCode ERR_APPEXECFWK_CLONE_UNINSTALL_INVALID_BUNDLE_NAME = 84;
constexpr ErrCode ERR_APPEXECFWK_CLONE_UNINSTALL_USER_NOT_EXIST = 85;
constexpr ErrCode ERR_APPEXECFWK_CLONE_UNINSTALL_APP_NOT_EXISTED = 86;
constexpr ErrCode ERR_APPEXECFWK_CLONE_UNINSTALL_NOT_INSTALLED_AT_SPECIFIED_USERID = 87;
constexpr ErrCode ERR_APPEXECFWK_CLONE_UNINSTALL_INVALID_APP_INDEX = 88;
constexpr ErrCode ERR_APPEXECFWK_CLONE_UNINSTALL_APP_NOT_CLONED = 89;
constexpr ErrCode ERR_APPEXECFWK_CLONE_INSTALL_INTERNAL_ERROR = 90;
constexpr ErrCode ERR_APPEXECFWK_CLONE_INSTALL_USER_NOT_EXIST = 91;
constexpr ErrCode ERR_APPEXECFWK_CLONE_INSTALL_INVALID_APP_INDEX = 92;
constexpr ErrCode ERR_BUNDLE_MANAGER_BUNDLE_NOT_EXIST = 93;
constexpr ErrCode ERR_APPEXECFWK_SERVICE_INTERNAL_ERROR = 94;
constexpr ErrCode ERR_APPEXECFWK_UNINSTALL_PERMISSION_DENIED = 95;
constexpr ErrCode ERR_ACCOUNT_COMMON_ACCOUNT_NOT_EXIST_ERROR = 96;
constexpr int32_t USER = 101;

namespace Constants {
constexpr int32_t INVALID_UID = -1;
constexpr int32_t UNSPECIFIED_USERID = -2;
constexpr int32_t ALL_USERID = -3;
constexpr int32_t DEFAULT_USERID = 0;
constexpr int32_t U1 = 1;
constexpr int32_t START_USERID = 100;
constexpr char EMPTY_STRING[] = "";
}
namespace ServiceConstants {
constexpr char META_KEEP_TOKEN_ID_KEY[] = "keep-token";
constexpr int32_t CLONE_APP_INDEX_MIN = 1;
constexpr char BMS_PARA_CLONE_IS_KEEP_DATA[] = "clone-keep-data";
constexpr char BMS_TRUE[] = "true";
}
constexpr char BMS_TRUE[] = "true";
constexpr char BMS_FALSE[] = "false";
enum class BundleFlag { GET_BUNDLE_DEFAULT };
enum class BundleType { APP, APP_ANDROID, SHARED, SKILL };
enum class InstallExceptionStatus { INSTALL_FINISH, UNKNOWN_STATUS, UNINSTALL_START };
enum class BundleEventType { UNINSTALL };
enum class NotifyType { UNINSTALL_BUNDLE };
enum class UserEventType { REMOVE_START, REMOVE_END };
constexpr char ACCESSTOKEN_PROCESS_NAME[] = "accesstoken_service";
enum class InstallFlag { NORMAL };
enum class InstallScene { NORMAL };
enum class DesktopShortcutOperation { DELETE };

struct BundleFileUtil {
    static int32_t GetCloneMaxCount() { return 10; }
};

template<class T> using sptr = std::shared_ptr<T>;

struct ScopeGuard {
    explicit ScopeGuard(std::function<void()> finish) : finish_(std::move(finish)) {}
    ~ScopeGuard() { finish_(); }
    std::function<void()> finish_;
};

struct BundleInstallRestoreGuard {
    explicit operator bool() const { return true; }
};

struct InstallParam {
    int32_t userId = USER;
    InstallFlag installFlag = InstallFlag::NORMAL;
    bool concentrateSendEvent = false;
    bool isPreInstallApp = false;
    bool isRemoveUser = false;
    bool isKeepData = false;
    bool isAgingUninstall = false;
    bool needSendEvent = true;
    void SetForceExecuted(bool) {}
    void SetKillProcess(bool) {}
};

struct BundleInfo {
    std::string name;
    bool isPreInstallApp = false;
    int32_t appIndex = 0;
};

struct InnerBundleCloneInfo {
    int appIndex = 0;
    int uid = 0;
    uint32_t accessTokenId = 0;
    uint64_t accessTokenIdEx = 0;
    std::vector<int32_t> gids;
};

struct InnerBundleUserInfo {
    std::map<std::string, InnerBundleCloneInfo> cloneInfos;
    static std::string AppIndexToKey(int32_t index) { return std::to_string(index); }
};

struct InnerBundleInfo {
    std::map<std::string, InnerBundleUserInfo> innerBundleUserInfos_ = {{std::to_string(USER), {}}};
    bool installedForUser = true;
    std::string name;
    BundleType type = BundleType::APP;
    InstallExceptionStatus mark = InstallExceptionStatus::INSTALL_FINISH;
    bool disabled = false;
    bool preInstall = false;
    bool leaveRegistration = false;
    bool cloneIdentityChanges = false;
    ErrCode storageError = ERR_OK;

    enum class BundleStatus { ENABLED, DISABLED };
    BundleStatus GetBundleStatus() const { return disabled ? BundleStatus::DISABLED : BundleStatus::ENABLED; }
    void SetBundleStatus(BundleStatus status) { disabled = status == BundleStatus::DISABLED; }
    bool HasInnerBundleUserInfo(int32_t user) const { return user == USER && installedForUser; }
    const std::string &GetBundleName() const { return name; }
    BundleType GetApplicationBundleType() const { return type; }
    bool IsPreInstallApp() const { return preInstall; }
    struct InstallMark { InstallExceptionStatus status; };
    InstallMark GetInstallMark() const { return {mark}; }

    InnerBundleUserInfo &UserInfo() { return innerBundleUserInfos_.at(std::to_string(USER)); }
    const InnerBundleUserInfo &UserInfo() const { return innerBundleUserInfos_.at(std::to_string(USER)); }
    static std::string NameAndUserIdToKey(const std::string &, int32_t user) { return std::to_string(user); }
    ErrCode RemoveCloneBundle(int32_t userId, int32_t appIndex);
    bool GetInnerBundleUserInfo(int32_t user, const InnerBundleUserInfo *&out) const
    {
        if (!HasInnerBundleUserInfo(user)) {
            return false;
        }
        out = &UserInfo();
        return true;
    }
    bool GetInnerBundleUserInfo(int32_t user, InnerBundleUserInfo &out) const
    {
        const InnerBundleUserInfo *info = nullptr;
        if (!GetInnerBundleUserInfo(user, info)) {
            return false;
        }
        out = *info;
        return true;
    }
    bool IsBundleCrossAppSharedConfig() const { return false; }
    std::string GetAppDistributionType() const { return {}; }
    std::string GetAppId() const { return {}; }
    std::string GetAppIdentifier() const { return {}; }
    int GetVersionCode() const { return 1; }
    std::string GetAppProvisionType() const { return {}; }
    void GetModuleNames(std::vector<std::string> &) const {}
    std::set<int32_t> GetCloneBundleAppIndexes() const
    {
        std::set<int32_t> indexes;
        for (const auto &entry : UserInfo().cloneInfos) {
            indexes.insert(entry.second.appIndex);
        }
        return indexes;
    }
};

using Package = InnerBundleInfo;

struct RdbDataManager {
    bool complete = true;
    std::map<std::string, std::string> rows;
    bool QueryAllData(std::map<std::string, std::string> &out, bool allowEmpty) const
    {
        out = rows;
        return complete && (allowEmpty || !out.empty());
    }
};
std::map<std::string, InnerBundleInfo> decodedRecords;

struct ThreadResult {
    std::vector<std::string> errorKeys;
    std::map<std::string, InnerBundleInfo> validInfos;
};
void TransResult(const std::string &key, const std::string &value, ThreadResult &result)
{
    const auto row = decodedRecords.find(value);
    if (row == decodedRecords.end()) {
        result.errorKeys.push_back(key);
        return;
    }
    result.validInfos.emplace(row->second.name, row->second);
}

using AccountBundleInventory = std::map<std::string, std::set<int32_t>>;
struct BundleDataStorageRdb {
    bool ReadAccountBundleNames(int32_t, std::set<std::string> &);
    bool ReadAccountBundleInventory(int32_t, AccountBundleInventory &);
    bool rejectCloneWrite = false;
    std::shared_ptr<RdbDataManager> rdbDataManager_ = std::make_shared<RdbDataManager>();

    bool SaveStorageBundleInfo(const InnerBundleInfo &info)
    {
        if (rejectCloneWrite) {
            return false;
        }
        decodedRecords[info.name] = info;
        rdbDataManager_->rows[info.name] = info.name;
        return true;
    }
};

#include "account-removal-decls.inc"

struct BundleDataMgr {
    std::vector<BundleInfo> rows;
    std::map<std::string, Package> bundleInfos_;
    mutable std::shared_mutex bundleInfoMutex_;
    std::mutex stateMutex_;
    std::shared_ptr<BundleDataStorageRdb> dataStorage_ = std::make_shared<BundleDataStorageRdb>();
    std::mutex packageMutex;
    std::atomic_bool userPresent = true;

    bool HasUserId(int32_t userId) const { return userId == USER && userPresent.load(); }
    bool GetBundleInfos(BundleFlag, std::vector<BundleInfo> &out, int32_t) const
    {
        for (const auto &row : rows) {
            const auto entry = bundleInfos_.find(row.name);
            if (entry == bundleInfos_.end() || !entry->second.disabled) {
                out.push_back(row);
            }
        }
        return !out.empty();
    }
#ifdef GUARDED_ACCOUNT_REMOVE
    ErrCode GetAccountUninstallBundleInfos(int32_t, std::vector<BundleInfo> &,
        const AccountBundleInventory * = nullptr) const;
#else
    ErrCode GetAccountUninstallBundleInfos(int32_t, std::vector<BundleInfo> &) const;
#endif
    ErrCode RemoveCloneBundle(const std::string &, int32_t, int32_t);
    ErrCode DeleteDesktopShortcutInfo(const std::string &, int32_t, int32_t) { return ERR_OK; }
    ErrCode DeleteShortcutVisibleInfo(const std::string &, int32_t, int32_t) { return ERR_OK; }
    template<class Info> bool UpdateUninstallBundleInfo(const std::string &, const Info &) { return true; }

    void SnapshotRows()
    {
        for (auto &[name, package] : bundleInfos_) {
            package.name = name;
            dataStorage_->rdbDataManager_->rows.emplace(name, name);
            decodedRecords.emplace(name, package);
        }
    }

    bool GetInnerBundleUserInfoByUserId(const std::string &name, int32_t userId, InnerBundleUserInfo &out) const
    {
        auto package = bundleInfos_.find(name);
        if (userId != USER || package == bundleInfos_.end() || !package->second.installedForUser) {
            return false;
        }
        out = package->second.UserInfo();
        return true;
    }

    bool FetchInnerBundleInfo(const std::string &name, InnerBundleInfo &out) const
    {
        auto package = bundleInfos_.find(name);
        if (package == bundleInfos_.end()) {
            return false;
        }
        out = package->second;
        return true;
    }
    std::vector<int32_t> GetCloneAppIndexes(const std::string &name, int32_t user) const
    {
        InnerBundleUserInfo info;
        if (!GetInnerBundleUserInfoByUserId(name, user, info)) {
            return {};
        }
        std::vector<int32_t> indexes;
        for (const auto &[key, clone] : info.cloneInfos) {
            indexes.push_back(clone.appIndex);
        }
        return indexes;
    }

    void RemoveUserId(int32_t) { userPresent = false; }
    void AddUserId(int32_t user) { userPresent = user == USER; }
    std::set<int32_t> GetAllUser() const { return userPresent ? std::set<int32_t>{USER} : std::set<int32_t>{}; }
    void RemoveAppInstallDir(int32_t) {}
    void DeleteFirstInstallBundleInfo(int32_t) {}
    void RemoveUninstalledBundleinfos(int32_t) {}
    static bool IsGmsPackage(const std::string &) { return false; }
    bool IsGmsUidMember(const std::string &) const { return false; }
    static bool RemoveAndroidProfiles(const std::string &, int32_t) { return true; }
};

std::shared_ptr<BundleDataMgr> db;
std::atomic_int successfulPackageEvents;
std::atomic_int accountEndEvents;
std::atomic_int accountStartEvents;
std::atomic_int cleanupCalls;
std::atomic_int extensionAttempts;
std::atomic_int retainedAttempts;
bool retainedData = false;
bool extensionData = false;
int receiverAllocationsBeforeFailure = -1;

void *operator new(std::size_t size, const std::nothrow_t &) noexcept
{
    if (receiverAllocationsBeforeFailure == 0) {
        return nullptr;
    }
    if (receiverAllocationsBeforeFailure > 0) {
        --receiverAllocationsBeforeFailure;
    }
    try {
        return ::operator new(size);
    } catch (const std::bad_alloc &) {
        return nullptr;
    }
}

namespace IPCSkeleton {
int32_t GetCallingUid() { return 0; }
std::string ResetCallingIdentity() { return "caller"; }
void SetCallingIdentity(const std::string &) {}
}
namespace EventReport {
void SendUserSysEvent(UserEventType event, int32_t)
{
    if (event == UserEventType::REMOVE_END) {
        ++accountEndEvents;
    } else if (event == UserEventType::REMOVE_START) {
        ++accountStartEvents;
    }
}
void SendCpuSceneEvent(const char *, int) {}
void SendDesktopShortcutEvent(DesktopShortcutOperation, int32_t, const std::string &, int32_t,
    const std::string &, int32_t, ErrCode) {}
}
struct BmsUpdateSelinuxMgr {
    void DeleteBundle(const std::string &, int32_t, int32_t) {}
    void DeleteBundleForUser(int32_t) {}
};
struct NewBundleDataDirMgr {
    void DeleteUserId(int32_t) {}
};
struct BundleResourceHelper {
    static void AddUninstallBundleResource(const std::string &, int32_t, int32_t) {}
    static void DeleteCloneBundleResourceInfo(const std::string &, int32_t, int32_t, bool) {}
    static void DeleteUninstallBundleResourceForUser(int32_t) {}
};
struct PreInstallExceptionMgr {
    void SavePreInstallExceptionBundleName(const std::string &) {}
};
struct BundleUserMgrHostImpl;
struct BundleMgrService {
    PreInstallExceptionMgr *GetPreInstallExceptionMgr() { return nullptr; }
    void CheckAllUser();
    std::shared_ptr<BundleDataMgr> GetDataMgr() { return db; }

    std::shared_ptr<BundleDataMgr> dataMgr_;
    BundleUserMgrHostImpl *userMgrHost_ = nullptr;
};
namespace AccountSA {
struct OsAccountInfo {
    int32_t GetLocalId() const { return USER; }
};
struct OsAccountManager {
    static bool completed;
    static ErrCode IsOsAccountCompleted(int32_t, bool &out)
    {
        out = completed;
        return ERR_OK;
    }
    static ErrCode GetOsAccountLocalIds(std::vector<int32_t> &out)
    {
        if (completed) {
            out.push_back(USER);
        }
        return ERR_OK;
    }
    static ErrCode QueryAllCreatedOsAccounts(std::vector<OsAccountInfo> &out)
    {
        if (completed) {
            out.emplace_back();
        }
        return ERR_OK;
    }
};
bool OsAccountManager::completed = false;
}
struct AccountHelper {
    static int32_t IsOsAccountExists(int32_t id, bool &isOsAccountExists);
#ifdef GUARDED_ACCOUNT_REMOVE
    static StartupAccountState ReadStartupAccountState(int32_t userId);
#endif
    static void QueryAllCreatedOsAccounts(std::set<int32_t> &userIds);
};
template<class T> struct DelayedSingleton {
    static T *GetInstance()
    {
        static T instance;
        return &instance;
    }
};
struct BmsKeyEventMgr {
    static void ProcessMainBundleInstallFailed(const std::string &, int32_t) {}
};
struct StatusReceiverHost {
    virtual ~StatusReceiverHost() = default;
    virtual void OnStatusNotify(int) = 0;
    virtual void OnFinished(int32_t, const std::string &) = 0;
};
std::atomic_uint g_installedHapNum = 0;

#include "classes.inc"

struct NotifyBundleEvents {
    bool isAgingUninstall = false;
    bool isBmsExtensionUninstalled = false;
    NotifyType type = NotifyType::UNINSTALL_BUNDLE;
    ErrCode resultCode = ERR_OK;
    uint32_t accessTokenId = 0;
    int32_t uid = 0;
    int32_t appIndex = 0;
    int32_t bundleType = 0;
    std::string bundleName;
    std::string appId;
    std::string appIdentifier;
    std::string appDistributionType;
    std::string developerId;
    std::string assetAccessGroups;
    bool keepData = false;
    bool crossAppSharedConfig = false;
    std::vector<std::string> allowListenBundles;
    void SetMetadataConfigInfos(const std::map<std::string, std::string> &) {}
};
struct PerfProfile {
    static PerfProfile &GetInstance()
    {
        static PerfProfile instance;
        return instance;
    }
    void SetBundleUninstallStartTime(int) {}
    void SetBundleUninstallEndTime(int) {}
};
struct BundleUtil {
    static int GetCurrentTimeMs() { return 0; }
};
struct UtdHandler {
    static void UninstallUtdAsync(const std::string &, int32_t) {}
};
void AdapterPublishPackageEvent(const std::string &, const std::string &, int32_t) { ++successfulPackageEvents; }

struct DestroyAppCloneParam {
    std::map<std::string, std::string> parameters;
};
std::mutex gCloneInstallerMutex;
std::string failingCloneDirectory;
std::vector<std::pair<std::string, bool>> cloneDataCalls;
std::vector<ErrCode> cloneResults;

struct AbilityManagerHelper {
    static bool UninstallApplicationProcesses(const std::string &, int32_t, bool, int32_t) { return true; }
};
struct BundleCloneCommonHelper {
    static std::string GetCloneDataDir(const std::string &name, int32_t index)
    {
        return name + "_" + std::to_string(index);
    }
};
struct InstalldClient {
    static InstalldClient *GetInstance()
    {
        static InstalldClient instance;
        return &instance;
    }
    ErrCode RemoveBundleDataDir(const std::string &name, int32_t userId, bool, bool async)
    {
        cloneDataCalls.emplace_back(name, async);
        if (userId != USER || name == failingCloneDirectory) {
            return INJECTED_WRITE_FAILURE;
        }
        std::error_code error;
        std::filesystem::remove_all(name, error);
        return error ? INJECTED_WRITE_FAILURE : ERR_OK;
    }
};
namespace AccessToken {
enum class AccessTokenKitRet { RET_SUCCESS };
}
struct BundlePermissionMgr {
    static AccessToken::AccessTokenKitRet DeleteAccessTokenId(uint32_t) { return AccessToken::AccessTokenKitRet::RET_SUCCESS; }
};
struct UninstallBundleInfo {
    std::string appId, appIdentifier, appProvisionType;
    BundleType bundleType = BundleType::APP;
    std::vector<std::string> moduleNames;
    struct UserInfo {
        int32_t uid = 0;
        std::vector<int32_t> gids;
        uint32_t accessTokenId = 0;
        uint64_t accessTokenIdEx = 0;
    };
    std::map<std::string, UserInfo> userInfos;
};
struct BundleCommonEventMgr {
    void NotifyBundleStatus(const NotifyBundleEvents &event, const std::shared_ptr<BundleDataMgr> &)
    {
        std::lock_guard lock(eventsMutex);
        cloneResults.push_back(event.resultCode);
    }
    inline static std::mutex eventsMutex;
};
struct BundleCloneInstaller {
    ErrCode UninstallAllCloneApps(const std::string &, bool, bool, int32_t);
    ErrCode UninstallAllCloneApps(const std::string &, bool, bool, int32_t, const InnerBundleUserInfo *);
    ErrCode UninstallCloneApp(const std::string &, int32_t, int32_t, bool, const DestroyAppCloneParam &);
    ErrCode UninstallCloneApp(const std::string &, int32_t, int32_t, bool, const DestroyAppCloneParam &,
        const InnerBundleCloneInfo *);
    ErrCode ProcessCloneBundleUninstall(const std::string &, int32_t, int32_t, bool, const DestroyAppCloneParam &,
        const InnerBundleCloneInfo *);
    ErrCode RemoveCloneDataDir(std::string, int32_t, int32_t, bool);

    ErrCode GetDataMgr() { return ERR_OK; }
    static int GetTickCount() { return 0; }
    void HandleAppClonePreferenceOnUninstall(const std::string &, int32_t, int32_t) {}
    bool DeleteUninstalledCloneData(const std::string &, int32_t, int32_t) { return false; }
    std::string GetDeveloperId(const std::string &) { return {}; }
    std::string GetAssetAccessGroups(const std::string &) { return {}; }
    void SendBundleSystemEvent(const std::string &, BundleEventType, int32_t, int32_t, bool, bool, InstallScene, ErrCode) {}
    void ResetInstallProperties() { isKeepData_ = false; }
    void RemoveEl5Dir(InnerBundleUserInfo &, int32_t, int32_t) {}
    void UninstallDebugAppSandbox(const std::string &, int32_t, int32_t, const InnerBundleInfo &) {}
    void StopRelable(const InnerBundleInfo &, int32_t) {}

    std::shared_ptr<BundleDataMgr> dataMgr_ = db;
    int startTime_ = 0;
    int32_t uid_ = 0;
    uint32_t accessTokenId_ = 0;
    int versionCode_ = 0;
    std::string appId_, appIdentifier_, appDistributionType_;
    bool isKeepData_ = false;
    bool isBundleCrossAppSharedConfig_ = false;
};

#include "verify.inc"

struct BaseBundleInstaller {
    ErrCode UninstallBundle(const std::string &, const InstallParam &);
    ErrCode ProcessBundleUninstall(const std::string &, const InstallParam &, int32_t &);
    void CheckSystemFreeSizeAndClean() {}
    int GetTickCount() { return 0; }
    std::string GetDeveloperId(const std::string &) { return {}; }
    std::string GetAssetAccessGroups(const std::string &) { return {}; }
    void UninstallAllSandboxApps(const std::string &, int32_t) {}
    bool InitDataMgr() { return true; }
    void CheckBundleNameAndStratAbility(const std::string &, const std::string &) {}
    ErrCode UninstallBundleFromBmsExtension(const std::string &)
    {
        ++extensionAttempts;
        return extensionData ? ERR_OK : ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE;
    }
    bool DeleteUninstallBundleInfoFromDb(const std::string &)
    {
        ++retainedAttempts;
        return retainedData;
    }
    void SendBundleSystemEvent(const std::string &, BundleEventType, const InstallParam &, int, ErrCode) {}
    void AddNotifyBundleEvents(const NotifyBundleEvents &) {}
    ErrCode NotifyBundleStatus(const NotifyBundleEvents &) { return ERR_OK; }
    void NotifyAppSkillStatus(const std::string &, int, int, int32_t) {}
    void NotifyBundleCallback(NotifyType, int32_t) {}

    std::shared_ptr<BundleDataMgr> dataMgr_ = db;
    int32_t userId_ = USER;
    struct {
        int startTime = 0;
        int preBundleScene = 0;
    } sysEventInfo_;
    std::string appIdentifier_, uninstallBundleAppId_, appDistributionType_, appSkillNotifyBundleName_;
    std::vector<std::string> allowListenBundles_;
    bool isKeepTokenId_ = false;
    bool isBundleCrossAppSharedConfig_ = false;
    int bundleType_ = 0;
    int oldAppSkillNotifyItems_ = 0;
    int newAppSkillNotifyItems_ = 0;
    int32_t appSkillNotifyUserId_ = 0;
    uint32_t accessTokenId_ = 0;
};

ErrCode BaseBundleInstaller::ProcessBundleUninstall(const std::string &bundleName, const InstallParam &installParam,
    int32_t &uid)
{
    std::lock_guard guard(dataMgr_->packageMutex);
    auto package = dataMgr_->bundleInfos_.find(bundleName);
    if (package == dataMgr_->bundleInfos_.end()) {
        return ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE;
    }
    auto &state = package->second;
    if (!state.HasInnerBundleUserInfo(installParam.userId)) {
        return ERR_APPEXECFWK_USER_NOT_INSTALL_HAP;
    }
    [[maybe_unused]] const InnerBundleUserInfo curInnerBundleUserInfo = state.UserInfo();
    if (state.cloneIdentityChanges) {
        ++state.UserInfo().cloneInfos.at("1").accessTokenId;
    }
#include "process-clones.inc"
    if (state.storageError != ERR_OK) {
        return state.storageError;
    }
    uid = 200101;
    if (state.leaveRegistration) {
#ifdef VERIFY_ACCOUNT_REMOVAL
        return VerifyAccountBundleRemoval(*dataMgr_, bundleName, userId_);
#else
        return ERR_OK;
#endif
    }
    dataMgr_->bundleInfos_.erase(package);
    dataMgr_->dataStorage_->rdbDataManager_->rows.erase(bundleName);
    decodedRecords.erase(bundleName);
#ifdef VERIFY_ACCOUNT_REMOVAL
    if (installParam.isRemoveUser) {
        return VerifyAccountBundleRemoval(*dataMgr_, bundleName, userId_);
    }
#endif
    return ERR_OK;
}

struct BundleInstaller : BaseBundleInstaller {
    explicit BundleInstaller(sptr<StatusReceiverHost> receiver) : statusReceiver_(std::move(receiver)) {}
    void Uninstall(const std::string &, const InstallParam &);
    bool IsDriverForAllUser(const std::string &name) { return name == "driver"; }
    int32_t GetDriverInstallUser(const std::string &) { return Constants::DEFAULT_USERID; }
    std::vector<int32_t> GetExistsCommonUserIds() { return {USER}; }
    void ResetInstallProperties() {}
    sptr<StatusReceiverHost> statusReceiver_;
};

struct WorkerQueue {
    std::vector<std::string> dispatches;
    std::vector<std::thread> workers;
    std::promise<void> firstCompleted;
    std::shared_future<void> releaseFailure;
    bool threaded = false;
    bool reject = false;
    bool rejectionCallback = false;

    ~WorkerQueue()
    {
        for (auto &worker : workers) {
            worker.join();
        }
    }

    bool Uninstall(const std::string &name, const InstallParam &param, sptr<StatusReceiverHost> receiver)
    {
        dispatches.push_back(name);
        if (reject) {
            if (rejectionCallback) {
                receiver->OnFinished(INJECTED_WRITE_FAILURE, "");
            }
            return false;
        }
        if (!threaded) {
            BundleInstaller(std::move(receiver)).Uninstall(name, param);
            return true;
        }
        workers.emplace_back([=, this] {
            if (name == "failure") {
                releaseFailure.wait();
            }
            BundleInstaller(receiver).Uninstall(name, param);
            if (name == "success") {
                firstCompleted.set_value();
            }
        });
        return true;
    }
};

struct BundleUserMgrHostImpl {
    ErrCode RemoveUser(int32_t);
#ifdef GUARDED_ACCOUNT_REMOVE
    ErrCode RemoveUser(const AccountRemovalRequest &);
    ErrCode InnerRemoveUser(int32_t, bool, const AccountRemovalRequest * = nullptr);
    ErrCode ProcessRemoveUser(int32_t, const AccountRemovalRequest * = nullptr);
    std::shared_ptr<AccountRemovalAuthority> accountRemovalAuthority_;
#else
    ErrCode InnerRemoveUser(int32_t, bool);
    ErrCode ProcessRemoveUser(int32_t);
#endif
    ErrCode InnerUninstallBundle(int32_t, const std::vector<BundleInfo> &);
    std::shared_ptr<BundleDataMgr> GetDataMgrFromService() { return db; }
    WorkerQueue *GetBundleInstaller() { return &queue; }
    void DeleteAllDisposedRulesForUser(int32_t) {}
    void RemoveArkProfile(int32_t) { ++cleanupCalls; }
    void RemoveAsanLogDirectory(int32_t) { ++cleanupCalls; }
    void RemoveSystemOptimizeDir(int32_t) { ++cleanupCalls; }
    void ClearBundleEvents() { ++cleanupCalls; }
    bool ProcessUninstallSkills(int32_t)
    {
        ++cleanupCalls;
        return true;
    }
    void HandleNotifyBundleEventsAsync() {}
    void DeleteReSignCert(int32_t) {}
    WorkerQueue queue;
    std::mutex bundleUserMgrMutex_;
};

struct RecordingReceiver final : StatusReceiverHost {
    void OnStatusNotify(int) override {}
    void OnFinished(int32_t code, const std::string &) override
    {
        ++calls;
        result = code;
    }
    int calls = 0;
    ErrCode result = -1;
};

#include "methods.inc"

#ifdef GUARDED_ACCOUNT_REMOVE
class FixtureApproval final : public AccountRemovalAuthority {
public:
    AccountRemovalRequest accepted {USER, 1000, 1700000000, 5, std::string(32, 'a')};
    std::optional<AccountBundleInventory> inventory = AccountBundleInventory {};
    bool started = true;
    bool prepared = true;
    size_t queries = 0;

    std::unique_ptr<const AccountRemovalApproval> VerifyAndHold(const AccountRemovalRequest &) override
    {
        ++queries;
        auto proof = std::make_unique<AccountRemovalApproval>();
        proof->request = accepted;
        proof->started = started;
        proof->preparationCommitted = prepared;
        proof->inventory = inventory;
        return proof;
    }

    void SetSyntheticAdmissionPlan()
    {
        AccountBundleInventory scope;
        if (db->dataStorage_->ReadAccountBundleInventory(USER, scope)) {
            inventory = std::move(scope);
        }
    }
};
#endif

int main(int argc, char *argv[])
{
    if (argc != 2) {
        return 2;
    }
    db = std::make_shared<BundleDataMgr>();
    BundleUserMgrHostImpl host;
    const std::string test = argv[1];
#ifdef GUARDED_ACCOUNT_REMOVE
    auto authority = std::make_shared<FixtureApproval>();
    host.accountRemovalAuthority_ = authority;
#endif
    auto removeUser = [&](bool direct = false) {
#ifdef GUARDED_ACCOUNT_REMOVE
        authority->SetSyntheticAdmissionPlan();
        return direct ? host.ProcessRemoveUser(USER, &authority->accepted) : host.RemoveUser(authority->accepted);
#else
        return direct ? host.ProcessRemoveUser(USER) : host.RemoveUser(USER);
#endif
    };
    bool passed = false;
    ErrCode result = -1;
    if (test == "legacy-no-id" || test == "no-id-no-lock" || test == "no-id-direct" ||
        test == "wrong-id" || test == "wrong-generation" || test == "wrong-phase" || test == "not-prepared" ||
        test == "inventory-unproved" || test == "admitted-inventory-mismatch" || test == "unconfigured-authority") {
        if (test == "no-id-no-lock") {
            result = host.InnerRemoveUser(USER, false);
        } else if (test == "no-id-direct") {
            result = host.ProcessRemoveUser(USER);
        } else if (test == "legacy-no-id") {
            result = host.RemoveUser(USER);
        } else {
#ifdef GUARDED_ACCOUNT_REMOVE
            auto request = authority->accepted;
            if (test == "unconfigured-authority") {
                host.accountRemovalAuthority_.reset();
            } else if (test == "wrong-id") {
                request.transactionId = std::string(32, 'b');
            } else if (test == "wrong-generation") {
                ++request.accountSerial;
            } else if (test == "wrong-phase") {
                authority->started = false;
            } else if (test == "not-prepared") {
                authority->prepared = false;
            } else if (test == "inventory-unproved") {
                authority->inventory.reset();
            } else {
                authority->inventory = AccountBundleInventory {{"expected", {}}};
            }
            result = host.RemoveUser(request);
#else
            result = host.RemoveUser(USER);
#endif
        }
        passed = result != ERR_OK && db->userPresent && host.queue.dispatches.empty() &&
            accountStartEvents == 0 && accountEndEvents == 0 && cleanupCalls == 0;
#ifdef GUARDED_ACCOUNT_REMOVE
        std::cout << "authorityQueries=" << authority->queries << '\n';
#endif
    } else if (test == "main-and-clones") {
        db->rows = {{"app"}, {"app", false, 1}, {"app", false, 2}, {"other"}};
        db->bundleInfos_["app"].UserInfo().cloneInfos = {{"1", {1, 200101, 31, 41}}, {"2", {2, 200102, 32, 42}}};
        db->bundleInfos_["other"] = Package{};
        db->SnapshotRows();
        result = host.InnerUninstallBundle(USER, db->rows);
        passed = result == ERR_OK && db->userPresent && db->bundleInfos_.empty() && successfulPackageEvents == 2 &&
            host.queue.dispatches == std::vector<std::string>{"app", "other"};
    } else if (test == "missing-package" || test == "missing-user-installation") {
        db->rows = {{"app"}, {"app", false, 1}};
        retainedData = true;
        extensionData = true;
        ErrCode expected = ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE;
        if (test == "missing-user-installation") {
            db->bundleInfos_["app"].installedForUser = false;
            expected = ERR_APPEXECFWK_USER_NOT_INSTALL_HAP;
        }
        result = host.InnerUninstallBundle(USER, db->rows);
        passed = result == expected && db->userPresent && successfulPackageEvents == 0 &&
            host.queue.dispatches.size() == 1 && extensionAttempts == 0 && retainedAttempts == 0;
    } else if (test == "remaining-registration") {
        db->rows = {{"app"}};
        db->bundleInfos_["app"].leaveRegistration = true;
        db->SnapshotRows();
        result = removeUser(true);
        passed = result == ERR_APPEXECFWK_RMV_USERINFO_ERROR && db->userPresent && db->bundleInfos_.count("app") == 1 &&
            successfulPackageEvents == 0;
    } else if (test == "clone-failure" || test == "clone-replaced-before-removal") {
        db->rows = {{"app"}, {"app", false, 1}};
        auto &package = db->bundleInfos_["app"];
        package.UserInfo().cloneInfos = {{"1", {1, 200101, 31, 41}}};
        db->dataStorage_->rejectCloneWrite = test == "clone-failure";
        package.cloneIdentityChanges = test == "clone-replaced-before-removal";
        db->SnapshotRows();
        result = removeUser(true);
        passed = result == ERR_APPEXECFWK_CLONE_UNINSTALL_INTERNAL_ERROR && db->userPresent &&
            db->bundleInfos_.count("app") == 1 && decodedRecords.at("app").UserInfo().cloneInfos.count("1") == 1 &&
            successfulPackageEvents == 0;
    } else if (test == "clone-cleanup-failure") {
        db->rows = {{"app"}, {"app", false, 1}, {"app", false, 2}};
        auto &app = db->bundleInfos_["app"];
        app.UserInfo().cloneInfos = {{"1", {1, 200101, 31, 41}}, {"2", {2, 200102, 32, 42}}};
        db->SnapshotRows();
        std::filesystem::create_directory("app_1");
        std::filesystem::create_directory("app_2");
        failingCloneDirectory = "app_2";

        result = removeUser();
        const auto cached = db->bundleInfos_.find("app");
        const auto durable = decodedRecords.find("app");
        const bool retained = cached != db->bundleInfos_.end() && durable != decodedRecords.end() &&
            cached->second.UserInfo().cloneInfos.size() == 1 && cached->second.UserInfo().cloneInfos.count("2") == 1 &&
            durable->second.UserInfo().cloneInfos.size() == 1 && durable->second.UserInfo().cloneInfos.count("2") == 1;
        const bool firstRefusal = result == ERR_APPEXECFWK_CLONE_UNINSTALL_INTERNAL_ERROR && db->userPresent &&
            retained && accountEndEvents == 0 && successfulPackageEvents == 0 &&
            cloneDataCalls == std::vector<std::pair<std::string, bool>>{{"app_1", false}, {"app_2", false}} &&
            cloneResults == std::vector<ErrCode>{ERR_OK, ERR_APPEXECFWK_CLONE_INSTALL_INTERNAL_ERROR} &&
            !std::filesystem::exists("app_1") && std::filesystem::exists("app_2");
        std::cout << "firstResult=" << result << " registered=" << db->userPresent << " retainedClone=" << retained
            << " firstDir=" << std::filesystem::exists("app_1") << " secondDir=" << std::filesystem::exists("app_2")
            << " accountEnd=" << accountEndEvents << '\n';
        if (firstRefusal) {
            const ErrCode repeated = removeUser();
            const bool refusedAgain = repeated == ERR_APPEXECFWK_CLONE_UNINSTALL_INTERNAL_ERROR &&
                db->userPresent && accountEndEvents == 0 && std::filesystem::exists("app_2");
            failingCloneDirectory.clear();
            const ErrCode retried = removeUser();
            std::cout << "repeatedResult=" << repeated << " retryResult=" << retried
                << " retryDir=" << std::filesystem::exists("app_2") << '\n';
            passed = refusedAgain && retried == ERR_OK && !db->userPresent && accountEndEvents == 1 &&
                !std::filesystem::exists("app_2");
        }
    } else if (test == "clone-inventory-write-failure" || test == "clone-inventory-same-count") {
        db->rows = {{"app"}, {"app", false, 1}, {"app", false, 2}};
        auto &app = db->bundleInfos_["app"];
        app.UserInfo().cloneInfos = {{"1", {1, 200101, 31, 41}}, {"2", {2, 200102, 32, 42}}};
        db->SnapshotRows();
        std::filesystem::create_directory("app_1");
        std::filesystem::create_directory("app_2");

        db->dataStorage_->rejectCloneWrite = true;
        const ErrCode ordinary = BundleCloneInstaller().UninstallCloneApp("app", USER, 2, false, {});
        db->dataStorage_->rejectCloneWrite = false;
        const bool split = ordinary == ERR_APPEXECFWK_CLONE_UNINSTALL_INTERNAL_ERROR &&
            app.UserInfo().cloneInfos.count("2") == 0 &&
            decodedRecords.at("app").UserInfo().cloneInfos.count("2") == 1 && cloneDataCalls.empty();
        if (test == "clone-inventory-same-count") {
            app.UserInfo().cloneInfos.emplace("3", InnerBundleCloneInfo{3, 200103, 33, 43});
            std::filesystem::create_directory("app_3");
        }
        std::cout << "ordinaryResult=" << ordinary << " cacheCount=" << app.UserInfo().cloneInfos.size()
            << " storageCount=" << decodedRecords.at("app").UserInfo().cloneInfos.size() << " split=" << split << '\n';

        result = removeUser();
        passed = split && result == ERR_APPEXECFWK_DB_DO_NOT_RESPOND && db->userPresent &&
            host.queue.dispatches.empty() && accountEndEvents == 0 && successfulPackageEvents == 0 &&
            cloneDataCalls.empty() && std::filesystem::exists("app_1") && std::filesystem::exists("app_2");
    } else if (test == "new-request-finds-missing") {
        const std::vector<BundleInfo> app = {{"app"}};
        db->bundleInfos_["app"] = Package{};
        const ErrCode first = host.InnerUninstallBundle(USER, app);
        retainedData = true;
        result = host.InnerUninstallBundle(USER, app);
        passed = first == ERR_OK && result == ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE &&
            db->userPresent && successfulPackageEvents == 1 && retainedAttempts == 0;
    } else if (test == "worker-failure") {
        db->rows = {{"success"}, {"failure"}};
        db->bundleInfos_["success"] = Package{};
        db->bundleInfos_["failure"].storageError = INJECTED_WRITE_FAILURE;
        db->SnapshotRows();
        host.queue.threaded = true;
        std::promise<void> permit;
        host.queue.releaseFailure = permit.get_future().share();
        auto first = host.queue.firstCompleted.get_future();
        auto remove = std::async(std::launch::async, [&] { return removeUser(true); });
        first.get();
        const bool waited = remove.wait_for(std::chrono::seconds(0)) == std::future_status::timeout &&
            db->userPresent && accountEndEvents == 0;
        permit.set_value();
        result = remove.get();
        passed = waited && result == INJECTED_WRITE_FAILURE && db->userPresent && db->bundleInfos_.count("failure") == 1 &&
            successfulPackageEvents == 1 && accountEndEvents == 0;
    } else if (test == "disabled-app") {
        db->rows = {{"app"}};
        db->bundleInfos_["app"].disabled = true;
        db->SnapshotRows();
        result = removeUser(true);
        passed = result == ERR_OK && !db->userPresent && db->bundleInfos_.empty() &&
            host.queue.dispatches == std::vector<std::string>{"app"} && successfulPackageEvents == 1;
    } else if (test == "driver-removal-keeps-user") {
        db->rows = {{"driver"}};
        db->bundleInfos_["driver"] = Package{};
        db->SnapshotRows();
        result = removeUser();
        passed = result == ERR_OK && !db->userPresent && db->bundleInfos_.empty() &&
            host.queue.dispatches == std::vector<std::string>{"driver"} && successfulPackageEvents == 1;
    } else if (test == "inventory-read-failed" || test == "inventory-cache-mismatch" ||
        test == "inventory-invalid-row" || test == "inventory-duplicate-name") {
        db->bundleInfos_["app"] = Package{};
        db->SnapshotRows();
        if (test == "inventory-read-failed") {
            db->dataStorage_->rdbDataManager_->complete = false;
        } else if (test == "inventory-cache-mismatch") {
            db->bundleInfos_.clear();
        } else if (test == "inventory-invalid-row") {
            db->dataStorage_->rdbDataManager_->rows["bad"] = "undecodable";
        } else {
            db->dataStorage_->rdbDataManager_->rows["alias"] = "app";
        }
        result = removeUser();
        passed = result == ERR_APPEXECFWK_DB_DO_NOT_RESPOND && db->userPresent &&
            host.queue.dispatches.empty() && accountEndEvents == 0;
    } else if (test == "proven-empty") {
        result = removeUser();
        passed = result == ERR_OK && !db->userPresent && host.queue.dispatches.empty();
    } else if (test == "startup-unproved-account" || test == "startup-restores-confirmed-user") {
        BundleMgrService service;
        service.dataMgr_ = db;
        service.userMgrHost_ = &host;
        if (test == "startup-restores-confirmed-user") {
            db->userPresent = false;
            AccountSA::OsAccountManager::completed = true;
        }
        // Boot received a successful but false completion indicator. The
        // package database is genuinely empty and cannot prove account absence.
        service.CheckAllUser();
        passed = db->userPresent && host.queue.dispatches.empty() && accountEndEvents == 0;
    } else if (test == "receiver-allocation-failed") {
        db->rows = {{"a"}, {"b"}};
        db->bundleInfos_["a"] = Package{};
        db->bundleInfos_["b"] = Package{};
        db->SnapshotRows();
        receiverAllocationsBeforeFailure = 1;
        result = removeUser(true);
        passed = result == ERR_APPEXECFWK_UNINSTALL_BUNDLE_MGR_SERVICE_ERROR && db->userPresent &&
            db->bundleInfos_.size() == 2 && host.queue.dispatches.empty() && accountEndEvents == 0;
    } else if (test == "dispatch-rejected-no-callback" || test == "dispatch-rejected-with-callback") {
        db->rows = {{"app"}};
        db->bundleInfos_["app"] = Package{};
        db->SnapshotRows();
        host.queue.reject = true;
        host.queue.rejectionCallback = test == "dispatch-rejected-with-callback";
        result = removeUser(true);
        const ErrCode expected = host.queue.rejectionCallback ? INJECTED_WRITE_FAILURE :
            ERR_APPEXECFWK_UNINSTALL_BUNDLE_MGR_SERVICE_ERROR;
        passed = result == expected && db->userPresent && db->bundleInfos_.count("app") == 1 &&
            host.queue.dispatches.size() == 1 && successfulPackageEvents == 0 && accountEndEvents == 0;
    } else if (test == "ordinary-retained-data") {
        retainedData = true;
        auto receiver = std::make_shared<RecordingReceiver>();
        BundleInstaller(receiver).Uninstall("app", InstallParam{});
        result = receiver->result;
        passed = result == ERR_OK && receiver->calls == 1 && retainedAttempts == 1;
    } else {
        return 2;
    }
    std::cout << "result=" << result << " dispatched=" << host.queue.dispatches.size()
        << " userPresent=" << db->userPresent << " packageSuccess=" << successfulPackageEvents
        << " accountStart=" << accountStartEvents << " accountEnd=" << accountEndEvents
        << " cleanup=" << cleanupCalls << " retainedAttempts=" << retainedAttempts
        << " extensionAttempts=" << extensionAttempts << '\n';
    return passed ? 0 : 1;
}
