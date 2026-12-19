// Platform boundaries for the APK branch of the OH installer. The harness runs
// the production branch from path expansion through journal recovery and commit.
#include "apk_manifest_parser.h"
#include "apk_read_view.h"

#include <array>
#include <cstdarg>
#include <atomic>
#include <chrono>
#include <cstring>
#include <functional>
#include <memory>
#include <sys/mman.h>
#include <sys/sendfile.h>

// Synthetic marker proof for installer admission tests.
constexpr char FIXTURE_RESTORE_PROOF[] = "sha256:0123456789abcdef0123456789abcdef";

#define LOG_E(...)
#define LOG_W(...)
#define LOG_NOFUNC_I(...)
#define LOG_NOFUNC_E(...)
#define LOG_NOFUNC_W(...)
#define LOG_I(...)
#define LOG_D(...)
#define APP_LOGD(...)
#define APP_LOGI(...)
#define APP_LOGE(...)
#define APP_LOGE_NOFUNC(...)
#define APP_LOGW_NOFUNC(...)
#define APP_LOGI_NOFUNC(...)
#define APP_LOGW_NOFUNC(...)
#define APP_LOGD_NOFUNC(...)
#define CHECK_RESULT(rc, ...) do { if ((rc) != ERR_OK) return rc; } while (0)
#define HITRACE_METER_NAME_EX(...)
#define HITRACE_METER(...)
#define GetTickCount() 0

constexpr int ERR_APPEXECFWK_UPDATE_BUNDLE_ERROR = 9901;
constexpr int ERR_APPEXECFWK_DB_DO_NOT_RESPOND = 9902;
constexpr int ERR_APPEXECFWK_UNINSTALL_PERMISSION_DENIED = 9903;
namespace EventReport {
void ReportDataPartitionUsageEvent() {}
template<class... Args> void SendDesktopShortcutEvent(Args &&...) {}
}

struct ScopeGuard {
    explicit ScopeGuard(std::function<void()> fn) : fn_(std::move(fn)) {}
    ~ScopeGuard() { if (active_) fn_(); }
    void Dismiss() { active_ = false; }
    std::function<void()> fn_;
    bool active_ = true;
};

namespace ServiceConstants {
constexpr char INSTALL_FILE_SUFFIX[] = ".hap", HSP_FILE_SUFFIX[] = ".hsp", QUICK_FIX_FILE_SUFFIX[] = ".hqf",
    CODE_SIGNATURE_FILE_SUFFIX[] = ".sig", PATH_SEPARATOR[] = "/";
constexpr char FILE_SEPARATOR_CHAR = '/';
constexpr size_t MAX_HAP_NUMBER = 128, PATH_MAX_SIZE = 4096;
constexpr int BMS_GID = 0;
}
namespace Constants {
enum class AppType { THIRD_PARTY };
constexpr int DEFAULT_USERID = 100;
constexpr int INVALID_USERID = -1, UNSPECIFIED_USERID = -2, FOUNDATION_UID = 0;
}
constexpr int64_t MAX_HAP_SIZE = 4LL * 1024 * 1024 * 1024;
enum : int {
    ERR_APPEXECFWK_APP_NOT_EXIST = 10,
    ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR,
    ERR_APPEXECFWK_INSTALLD_PERMISSION_DENIED,
    ERR_APPEXECFWK_INSTALLD_PARAM_ERROR,
    ERR_APPEXECFWK_INSTALL_ZERO_USER_WITH_NO_SINGLETON,
    ERR_APPEXECFWK_INSTALL_FILE_PATH_INVALID,
    ERR_APPEXECFWK_INSTALL_FILE_PATH_EMPTY,
    ERR_APPEXECFWK_INSTALL_COPY_HAP_FAILED,
    ERR_APPEXECFWK_INSTALL_INVALID_HAP_NAME,
    ERR_APPEXECFWK_INSTALL_ACCESS_FILE_FAILED,
    ERR_APPEXECFWK_INSTALL_FILE_PATH_IS_NOT_REAL,
    ERR_APPEXECFWK_INSTALL_INVALID_FILE_NAME_SIZE,
    ERR_APPEXECFWK_INSTALL_INVALID_HAP_SIZE,
    ERR_APPEXECFWK_INSTALL_STAT_FILE_FAILED,
    ERR_APPEXECFWK_INSTALL_OPENDIR_FAILED,
    ERR_APPEXECFWK_INSTALL_HAP_NUMBER_EXCEED_MAX_NUMBER,
    ERR_APPEXECFWK_INSTALL_GRANT_REQUEST_PERMISSIONS_FAILED,
    ERR_APPEXECFWK_INSTALL_RENAME_INSTALL_FILE_PATH_NOT_START_WITH_APP_INSTALL_SANDBOX,
    ERR_APPEXECFWK_UNINSTALL_BUNDLE_MGR_SERVICE_ERROR,
    ERR_APPEXECFWK_UNINSTALL_INVALID_NAME,
    ERR_APPEXECFWK_INSTALL_PARAM_ERROR,
    ERR_APPEXECFWK_USER_NOT_EXIST,
    ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE,
    ERR_APPEXECFWK_UPDATE_BUNDLE_INSTALL_STATUS_ERROR,
    ERR_APPEXECFWK_USER_NOT_INSTALL_HAP,
    ERR_APPEXECFWK_UNINSTALL_SYSTEM_APP_ERROR,
    ERR_APPEXECFWK_UNINSTALL_STATE_NOT_ALLOW,
    ERR_BUNDLE_MANAGER_APP_CONTROL_DISALLOWED_UNINSTALL,
    ERR_APPEXECFWK_UNINSTALL_CONTROLLED,
    ERR_APPEXECFWK_UNINSTALL_DISPOSED_RULE_FAILED,
    ERR_APPEXECFWK_INSTALL_BUNDLEID_EXCEED_MAX_NUMBER
};
int namedCopies = 0, anonymousFiles = 0, frozenViews = 0, sourceChanges = 0;
int testMemfdCreate(const char *name, unsigned int flags)
{
    ++anonymousFiles;
    return memfd_create(name, flags);
}
void *testMmap(void *address, size_t size, int prot, int flags, int fd, off_t offset)
{
    if ((flags & MAP_ANONYMOUS) != 0) ++frozenViews;
    return mmap(address, size, prot, flags, fd, offset);
}

int directoryFault = 0;
bool sharedUidEnabled = false;
std::string stopAt;
std::string failAt;
std::string failedNativeAbi;
std::map<std::string, std::string> switchedInputs;
std::string changeAfterPreflight;
bool denyLocalOpen = false;
int galleryReadOpens = 0;
namespace InstalldPermissionMgr {
bool authorized = true;
bool VerifyCallingPermission(int) { return authorized; }
}
struct InstalldHostImpl {
    ErrCode OpenGalleryInstallFile(const std::string &, int32_t, int32_t &);
};

int testInputStat(const char *path, struct stat *info)
{
    if (denyLocalOpen && sourceChanges == 0 && std::strstr(path, "journal/gallery/") != nullptr) {
        errno = EACCES;
        return -1;
    }
    return stat(path, info);
}

int testOpen(const char *path, int flags, ...)
{
    if (denyLocalOpen && (flags & O_NONBLOCK) && (flags & O_ACCMODE) == O_RDONLY &&
        std::strstr(path, "journal/gallery/") != nullptr) {
        errno = EACCES;
        return -1;
    }
    if (!(flags & O_CREAT)) return open(path, flags);
    va_list args;
    va_start(args, flags);
    const mode_t mode = va_arg(args, int);
    va_end(args);
    return open(path, flags, mode);
}
int InstalldClient::OpenGalleryInstallFile(const std::string &path, int32_t user, int32_t &fd)
{
    ++galleryReadOpens;
    return InstalldHostImpl().OpenGalleryInstallFile(path, user, fd);
}

static bool Fault(const char *point)
{
    if (stopAt == point) {
        _exit(88);
    }
    return failAt == point;
}
ssize_t testSendfile(int dest, int source, off_t *offset, size_t count)
{
    ++namedCopies;
    if (Fault("short-copy")) {
        if (*offset == 0) return sendfile(dest, source, offset, 1);
        return 0;
    }
    if (!sparseCopy) return sendfile(dest, source, offset, count);
    // Copy the manifest prefix and preserve the sparse tail for the size case.
    const off_t end = *offset + count;
    const size_t prefix = std::min<size_t>(count, 4096);
    if (sendfile(dest, source, offset, prefix) != static_cast<ssize_t>(prefix) ||
        ftruncate(dest, end) != 0) return -1;
    *offset = end;
    return static_cast<ssize_t>(count);
}
namespace OHOS {
namespace system { void SetParameter(const char *, const char *) {} }
bool ForceCreateDirectory(const std::string &p)
{
    std::error_code error;
    fs::create_directories(p, error);
    return !error;
}
bool ChangeModeFile(const std::string &p, mode_t m) { return directoryFault != 2 && chmod(p.c_str(), m) == 0; }
}
int testChown(const char *, uid_t, gid_t)
{
    errno = EPERM;
    return directoryFault == 1 ? -1 : 0;
}
namespace BundleUtil {
ErrCode CheckFileName(const std::string &);
ErrCode CheckFileSize(const std::string &, int64_t);
bool CheckFileType(const std::string &, const std::string &);
ErrCode CheckFilePath(const std::string &, std::string &);
ErrCode CheckFilePath(const std::vector<std::string> &, std::vector<std::string> &);
ErrCode GetHapFilesFromBundlePath(const std::string &, std::vector<std::string> &);
std::string CreateTempDir(const std::string &);
bool IsExistFile(const std::string &p) { return fs::is_regular_file(p); }
bool IsExistDir(const std::string &p) { return fs::is_directory(p); }
int64_t GetCurrentTimeMs() { return 0; }
int64_t GetCurrentTimeNs() { static std::atomic<int64_t> seq{0}; return ++seq; }
bool CopyApkFile(int sourceFd, const std::string &destPath);
bool RenameFile(const std::string &, const std::string &) { ++sourceChanges; return false; }
bool CopyFileFast(const std::string &p, const std::string &to, bool)
{
    ++namedCopies;
    std::ifstream in(p, std::ios::binary);
    std::ofstream out(to, std::ios::binary);
    out << in.rdbuf();
    return in.is_open() && out.good();
}
}
std::string LowerStr(std::string v)
{
    std::transform(v.begin(), v.end(), v.begin(), [](unsigned char ch) { return std::tolower(ch); });
    return v;
}
bool PathToRealPath(const std::string &path, std::string &out)
{
    std::array<char, PATH_MAX> real{};
    if (realpath(path.c_str(), real.data()) == nullptr) return false;
    out = real.data();
    return true;
}

enum class ExtractFileType { APK_RESOURCES_HAP, APK_NATIVE_LIBS, APK_DEXOPT };
struct ExtractParam {
    std::string bundleName, srcPath, targetPath, cpuAbi, reason;
    ExtractFileType extractFileType;
    int uid = -1;
};
struct CreateDirParam {
    std::string bundleName, apl;
    int uid = -1, gid = -1, userId = -1;
    bool isPreInstallApp = false, debug = false;
    BundleDirScene bundleDirScene{};
};
struct NotifyBundleEvents {
    bool isAgingUninstall = false, isBmsExtensionUninstalled = false;
    bool isModuleUpdate = false;
    NotifyType type{};
    int resultCode = 0, accessTokenId = 0, uid = -1, bundleType = 0;
    bool atomicServiceModuleUpgrade = false;
    std::string bundleName, modulePackage, appId, abilityName, appIdentifier, appDistributionType;
    std::string developerId, assetAccessGroups;
    bool keepData = false, isBundleExist = false, crossAppSharedConfig = false;
    std::vector<std::string> allowListenBundles;
    int userId = -1;
    bool isAppUpdate = false;
    void SetMetadataConfigInfos(const std::map<std::string, std::string> &) {}
};
struct UtdHandler { static void UninstallUtdAsync(const std::string &, int) {} };
struct PerfProfile {
    static PerfProfile &GetInstance() { static PerfProfile instance; return instance; }
    void SetBundleInstallStartTime(int) {}
    void SetBundleInstallEndTime(int) {}
    void SetBundleUninstallStartTime(int) {}
    void SetBundleUninstallEndTime(int) {}
};
struct BmsUpdateSelinuxMgr { void DeleteBundle(const std::string &, int, int) {} };
struct ResourceInfo {
    std::string bundleName_, moduleName_, abilityName_, label_, icon_;
    bool iconNeedParse_, labelNeedParse_;
    std::vector<uint8_t> foreground_;
};
struct BundleResourceRdb { bool AddResourceInfo(const ResourceInfo &) { return true; } };

struct InstallParam {
    int userId = 100;
    bool allUser = false, isKeepData = false, isRemoveUser = false, concentrateSendEvent = false;
    bool dataClone = false, killProcess = true, isAgingUninstall = false, needSendEvent = false;
    std::vector<std::string> sharedBundleDirPaths;
    bool IsSupportDataCloneInstall() const { return dataClone; }
    bool GetKillProcess() const { return killProcess; }
    bool GetIsUninstallAndRecover() const { return false; }
    bool IsForcedUninstall() const { return false; }
    bool GetForceExecuted() const { return false; }
    bool rename = false, isDataPreloadHap = false;
    bool IsRenameInstall() const { return rename; }
};
struct SharedBundleInstaller {
    SharedBundleInstaller(const InstallParam &, Constants::AppType) {}
    int ParseFiles() { return ERR_OK; }
    bool NeedToInstall() { return false; }
    template<class T> int Install(T &) { return ERR_OK; }
};
struct BundleMgrService {
    BundleDataMgr *manager = nullptr;
    BundleDataMgr *GetDataMgr() { return manager; }
};
template<class T> struct DelayedSingleton {
    static T *GetInstance() { static T instance; return &instance; }
};
struct AccountHelper { static int GetCurrentActiveUserId() { return 100; } };
struct DataCloneInstallHelper {
    static bool AreAllCloneInstallPaths(const std::vector<std::string> &) { return true; }
};
enum class InstallerState { INSTALL_BUNDLE_CHECKED };
enum class BundleEventType { INSTALL, UPDATE, UNINSTALL };
size_t ohSuccessEvents = 0, androidSuccessEvents = 0, operationEvents = 0;
struct UninstallParam {
    std::string bundleName;
    int32_t versionCode = Constants::ALL_VERSIONCODE;
};
constexpr size_t SINGLE_HSP_VERSION = 1;
constexpr char HSP_VERSION_PREFIX[] = "version_";
struct AOTHandler {
    static void DeleteHostPrivateSharedHspAOT(const std::string &, uint32_t = 0) {}
};
struct AppProvisionInfoManager {
    bool DeleteAppProvisionInfo(const std::string &) { return true; }
};
namespace BundlePermissionMgr {
int DeleteAccessTokenId(uint32_t token, bool) {
    return Security::AccessToken::AccessTokenKit::DeleteToken(token);
}
}
namespace AccessToken {
namespace AccessTokenKitRet { constexpr int RET_SUCCESS = 0; }
}
constexpr ErrCode ERR_APPEXECFWK_NULL_PTR = 91001,
    ERR_APPEXECFWK_UNINSTALL_SHARE_APP_LIBRARY_IS_NOT_EXIST = 91002,
    ERR_APPEXECFWK_UNINSTALL_SHARE_APP_LIBRARY_IS_RELIED = 91003,
    ERR_APPEXECFWK_RMV_HSP_BY_VERSION_ERROR = 91004,
    ERR_APPEXECFWK_RMV_USERINFO_ERROR = 91005;

struct BaseBundleInstaller {
    BundleDataMgr *dataMgr_ = nullptr;
    int userId_ = -1, versionCode_ = 0, accessTokenId_ = 0;
    bool isKeepTokenId_ = false;
    int appSkillNotifyUserId_ = 0;
    std::string appSkillNotifyBundleName_, oldAppSkillNotifyItems_, newAppSkillNotifyItems_;
    bool supportDataCloneInstall_ = false, isBundleCrossAppSharedConfig_ = false;
    std::string appId_, appIdentifier_, uninstallBundleAppId_, appDistributionType_, bundleName_;
    std::vector<std::string> toDeleteTempHapPath_, allowListenBundles_;
    BundleType bundleType_ = BundleType::APP_ANDROID;
    struct { int startTime = 0, callingUid = 0, preBundleScene = 0; } sysEventInfo_;
    bool InitDataMgr() { dataMgr_ = DelayedSingleton<BundleMgrService>::GetInstance()->GetDataMgr(); return dataMgr_; }
    int GetUserId(int id) { return id == Constants::UNSPECIFIED_USERID ? 100 : id; }
    int CheckUserId(int id) { return id >= 0 ? ERR_OK : ERR_APPEXECFWK_USER_NOT_EXIST; }
    void UpdateInstallerState(InstallerState) {}
    int ProcessBundleInstall(const std::vector<std::string> &, const InstallParam &, Constants::AppType, int32_t &, bool);
    int ProcessBundleUninstall(const std::string &, const InstallParam &, int32_t &);
#ifdef ASP_REAL_VERIFY
    int RemoveBundle(InnerBundleInfo &, const InstallParam &, bool);
    int RemoveBundleAndDataDir(const InnerBundleInfo &, bool, bool);
    template<class... Args> void PrepareBundleDirQuota(Args &&...) {}
    void PrepareAppSkillStatus(const InnerBundleInfo &, const InnerBundleInfo &) {}
#endif
    int UninstallBundle(const std::string &, const InstallParam &);
    int UninstallBundle(const std::string &, const std::string &, const InstallParam &);
    int UninstallBundleByUninstallParam(const UninstallParam &);
    int UninstallHspBundle(std::string &, const std::string &);
    int UninstallHspVersion(std::string &, int32_t, InnerBundleInfo &);
    int UninstallHspAndBundle(InnerBundleInfo &, int32_t &, std::string &);
    bool InitTempBundleFromCache(InnerBundleInfo &info, bool &exists, const std::string &name) {
        exists = dataMgr_->FetchInnerBundleInfo(name, info);
        return true;
    }
    int CheckUninstallInnerBundleInfo(const InnerBundleInfo &info, const std::string &) {
        return info.GetApplicationBundleType() == BundleType::SHARED ? ERR_OK
            : ERR_APPEXECFWK_UNINSTALL_SHARE_APP_LIBRARY_IS_NOT_EXIST;
    }
    void RemoveProfileFromCodeSign(const std::string &) {}
    void GetModuleNames(const std::string &, std::vector<std::string> &) {}
    bool isBundleExist_ = false;
    int ProcessBundleUninstall(const std::string &, const std::string &, const InstallParam &, int32_t &);
    int RemoveBundleUserData(InnerBundleInfo &, const InstallParam &, bool);
    int RemoveBundleDataDir(const InnerBundleInfo &info, bool, bool) {
        return !BundleUtil::DeleteDir("data/" + info.GetBundleName() + "/" + std::to_string(userId_));
    }
    int ParseHapPaths(const InstallParam &, const std::vector<std::string> &, std::vector<std::string> &);
    int InstallBundle(const std::string &, const InstallParam &, Constants::AppType);
    int InstallBundle(const std::vector<std::string> &, const InstallParam &, Constants::AppType);
    void ChangeFileStatByParsedPaths(const std::vector<std::string> &) { ++sourceChanges; }
    void AddInstallingBundleName(const InstallParam &) {}
    void DeleteInstallingBundleName(const InstallParam &) {}
    void CheckPreBundleRecoverResult(int) {}
    NotifyType GetNotifyType() { return NotifyType::INSTALL; }
    bool IsDriverForAllUser(const std::string &) { return false; }
    bool IsEnterpriseForAllUser(const InstallParam &, const std::string &) { return false; }
    void AddBundleStatus(const NotifyBundleEvents &) {}
    void OnSingletonChange(bool) {}
    void RestoreHaps(const std::vector<std::string> &, const InstallParam &);
    bool isModuleUpdate_ = false, atomicServiceModuleUpgrade_ = false, isAppExist_ = false,
         hasInstalledInUser_ = false;
    std::string moduleName_, mainAbility_, bundleAppIdentifier_;
    std::vector<std::string> bundlePaths_;
    std::vector<std::pair<std::string, std::string>> renamedHaps_;

    bool IsAllowEnterPrise() { return false; }
    bool UninstallAppControl(const std::string &, const std::string &, int) { return true; }
    bool CheckWhetherCanBeUninstalled(const std::string &, const std::string &) { return true; }
    int NotifyBundleStatus(const NotifyBundleEvents &event) {
        ++operationEvents;
        if (event.resultCode == ERR_OK) ++ohSuccessEvents;
        return ERR_OK;
    }
    void AddNotifyBundleEvents(const NotifyBundleEvents &) {}
    void CheckSystemFreeSizeAndClean() {}
    std::string GetDeveloperId(const std::string &) { return {}; }
    std::string GetAssetAccessGroups(const std::string &) { return {}; }
    void UninstallAllSandboxApps(const std::string &, int) {}
    void CheckBundleNameAndStratAbility(const std::string &, const std::string &) {}
    int UninstallBundleFromBmsExtension(const std::string &) { return ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE; }
    bool DeleteUninstallBundleInfoFromDb(const std::string &) { return false; }
    int NotifyAppSkillStatus(const std::string &, const std::string &, const std::string &, int) { return 0; }
    void NotifyBundleCallback(NotifyType, int) {}
    void SendBundleSystemEvent(const std::string &, BundleEventType, const InstallParam &, int, int) { ++operationEvents; }
};
struct TestAlwaysAdmitted { explicit operator bool() const { return true; } };
struct StatusReceiver {
    int calls = 0;
    int result = -1;
    bool recoveryCanStart = false;
    void OnFinished(int code, const std::string &) {
        ++calls;
        result = code;
        const int fd = open("bmsdb.db.adapter-restore-gate", O_RDWR | O_CLOEXEC);
        assert(fd >= 0);
        recoveryCanStart = flock(fd, LOCK_EX | LOCK_NB) == 0;
        close(fd);
    }
};
struct BundleInstaller : BaseBundleInstaller {
    explicit BundleInstaller(std::shared_ptr<StatusReceiver> receiver) : statusReceiver_(std::move(receiver)) {}
    void Uninstall(const UninstallParam &);
    std::shared_ptr<StatusReceiver> statusReceiver_;
};
enum class UserEventType { REMOVE_START, CREATE_WITH_SKIP_PRE_INSTALL_START, CREATE_WITH_SKIP_PRE_INSTALL_END,
    CREATE_START, CREATE_END };
constexpr char ACCESSTOKEN_PROCESS_NAME[] = "accesstoken_service";
namespace EventReport {
void SendUserSysEvent(UserEventType, int) { ++operationEvents; }
void SendCpuSceneEvent(const char *, int) { ++operationEvents; }
}
namespace Constants { constexpr int START_USERID = 100; }
namespace ServiceConstants { constexpr char RETAIL_MODE_KEY[] = "retail"; }
constexpr ErrCode ERR_BUNDLE_MANAGER_INTERNAL_ERROR = 91006;
#define BUNDLE_MANAGER_HITRACE_CHAIN_NAME(...)
struct BmsExtensionDataMgr { bool IsNeedToSkipPreBundleInstall() { return false; } };
struct XCollieHelper {
    static void PauseFoundationWatchdog() {}
    static void ResumeFoundationWatchdog() {}
};
struct BundleUserMgrHostImpl {
    int CreateNewUser(int32_t, const std::vector<std::string> &, const std::optional<std::vector<std::string>> &);
    int CheckInitialUser() { return ERR_OK; }
    void BeforeCreateNewUser(int32_t) { created = true; }
    int OnCreateNewUser(int32_t, bool, const std::vector<std::string> &,
        const std::optional<std::vector<std::string>> &) {
        ObserveRecoveryGate();
        return ERR_OK;
    }
    void UninstallBackupUninstallList(int32_t, bool) {}
    void AfterCreateNewUser(int32_t) {}

#ifdef GMS_UID_GUARDED_ACCOUNT_REMOVE
    int InnerRemoveUser(int32_t userId, bool needLock, const AccountRemovalRequest *request = nullptr);
    int ProcessRemoveUser(int32_t userId, const AccountRemovalRequest *request);
    std::shared_ptr<AccountRemovalAuthority> accountRemovalAuthority_;
    int ContinueAccountRemoval(int32_t userId) {
        EventReport::SendUserSysEvent(UserEventType::REMOVE_START, userId);
        EventReport::SendCpuSceneEvent(ACCESSTOKEN_PROCESS_NAME, 1 << 1);
#else
    int InnerRemoveUser(int user, bool needLock);
    int ProcessRemoveUser(int) {
#endif
        removed = true;
        ObserveRecoveryGate();
        return ERR_OK;
    }
    void ObserveRecoveryGate() {
        const int fd = open("bmsdb.db.adapter-restore-gate", O_RDWR | O_CLOEXEC);
        assert(fd >= 0);
        exclusiveExcluded = flock(fd, LOCK_EX | LOCK_NB) != 0;
        close(fd);
    }
    std::mutex bundleUserMgrMutex_;
    bool created = false;
    bool removed = false;
    bool exclusiveExcluded = false;
};
#ifdef ASP_REAL_VERIFY
static std::vector<std::string> packageEvents;
void AdapterPublishPackageEvent(const char *event, const std::string &, int)
{
    ++androidSuccessEvents;
    packageEvents.emplace_back(event);
}
#else
void AdapterPublishPackageEvent(const char *, const std::string &, int) { ++androidSuccessEvents; }
#endif
constexpr char APP_INSTALL_SANDBOX_PATH[] = "/sandbox/", APP_INSTALL_ABSOLUTE_PATH[] = "/";
namespace ServiceConstants {
constexpr char GALLERY_DOWNLOAD_PATH[] = "/gallery/", APP_CLONE_SANDBOX_PATH[] = "/clone/",
    GALLERY_CLONE_PATH[] = "/clone/";
}

extern "C" void oh_adapter_bind_apk_read_views(const char *, const uint8_t *, size_t, int);
extern "C" int oh_adapter_apk_sha256(const char *, char *, int);

std::string frozenApkManifest;
size_t realSignatureSuccesses = 0;
extern "C" int oh_adapter_verify_apk_install_set(const char *const *, size_t, uint32_t, bool, char *, size_t);

#ifdef ASP_REAL_VERIFY
static bool signerFixtureActive;
extern "C" int oh_adapter_lock_page_generation_for_replacement(const char *, const char *, const char *);
#endif

int parseApkFixture(const char *path, int, char *buf, int len)
{
    if (!frozenApkManifest.empty()) {
        if (static_cast<size_t>(len) <= frozenApkManifest.size()) {
            return static_cast<int>(frozenApkManifest.size() + 1);
        }
        memcpy(buf, frozenApkManifest.c_str(), frozenApkManifest.size() + 1);
        return 0;
    }
#ifdef ASP_REAL_VERIFY
    if (signerFixtureActive) {
        oh_adapter::ApkManifestParser::ManifestData manifest;
        if (!oh_adapter::ApkManifestParser::Parse(path, manifest)) return -1;
        const auto root = "packages/" + manifest.packageName;
        const auto bytes = nlohmann::json{{"bundleName", manifest.packageName},
            {"bundleRoot", root}, {"deployedDir", root + "/android"},
            {"deployedApkPath", root + "/android/base.apk"}, {"entryHapPath", root + "/entry.hap"},
            {"dexIsa", "arm64"}, {"versionCode", manifest.versionCode},
            {"versionCodeMajor", manifest.versionCodeMajor}, {"splitName", manifest.splitName},
            {"targetSdkVersion", manifest.targetSdkVersion}, {"abilities", nlohmann::json::array()}}.dump();
        if (static_cast<size_t>(len) <= bytes.size()) return static_cast<int>(bytes.size() + 1);
        memcpy(buf, bytes.c_str(), bytes.size() + 1);
        return 0;
    }
#endif
    std::string bytes;
    if (const auto *view = oh_adapter::FindApkReadView(path)) {
        if (view->bytes != nullptr) {
            bytes.assign(reinterpret_cast<const char *>(view->bytes), view->size);
            if (auto changed = switchedInputs.find(path); changed != switchedInputs.end()) {
                std::ofstream(changed->second, std::ios::app) << "changed after reading";
            }
        } else {
            std::array<char, 65536> buffer{};
            const ssize_t got = pread(view->fd, buffer.data(), buffer.size(), 0);
            if (got <= 0) return -1;
            bytes.assign(buffer.data(), static_cast<size_t>(got));
            if (auto end = bytes.find('\n'); end != std::string::npos) bytes.resize(end);
            if (!changeAfterPreflight.empty() && std::strstr(path, "input/") != nullptr) {
                std::ofstream(path) << changeAfterPreflight;
                changeAfterPreflight.clear();
            }
        }
    } else {
        std::ifstream in(path, std::ios::binary);
        if (!in.is_open()) return -1;
        // Sparse fixtures keep their manifest in the first line.
        std::getline(in, bytes);
        if (!changeAfterPreflight.empty() && std::strstr(path, "input/") != nullptr) {
            std::ofstream(path) << changeAfterPreflight;
            changeAfterPreflight.clear();
        }
        if (std::strncmp(path, "/proc/self/fd/", 14) == 0) {
            const auto json = nlohmann::json::parse(bytes, nullptr, false);
            if (json.is_object()) {
                const char *original = json.value("splitName", std::string()).empty()
                    ? "input/base.apk" : "input/config.apk";
                if (switchedInputs.count(fs::absolute(original).string())) {
                    std::ofstream(original, std::ios::app) << "changed after reading";
                }
            }
        }
    }
    if (static_cast<size_t>(len) <= bytes.size()) return static_cast<int>(bytes.size() + 1);
    memcpy(buf, bytes.c_str(), bytes.size() + 1);
    return 0;
}
// The installer harness uses JSON manifest fixtures. Crypto is tested with
// the real libapk_installer verifier and signed APK inputs in its own suite.
bool rejectApkSignature = false;
bool useWrongApkSigner = false;
bool omitApkVerifier = false;
bool checkSignatureWriteBoundary = false;
size_t signatureChecks = 0, pageProbeLookups = 0;
constexpr char fixtureFingerprint[] = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";

static int VerifyApkFixture(const char *const *paths, size_t count, uint32_t sdk, bool requireRotation,
    char *digest, size_t capacity)
{
    ++signatureChecks;
#ifdef ASP_REAL_VERIFY
    if (signerFixtureActive) {
        return oh_adapter_verify_apk_install_set(paths, count, sdk, requireRotation, digest, capacity);
    }
#endif
    const bool ordinary = count > 0 && std::string(paths[0]).find("/apk-") != std::string::npos;
    if (checkSignatureWriteBoundary && (namedCopies != 0 || sourceChanges != 0 ||
        fs::exists("packages") || fs::exists("tokens") || fs::exists("data"))) {
        return -1;
    }
    if (rejectApkSignature || count == 0 || sdk != 37 || requireRotation == ordinary || capacity < sizeof(fixtureFingerprint)) {
        return -1;
    }
    for (size_t i = 0; i < count; ++i) {
        const auto *view = oh_adapter::FindApkReadView(paths[i]);
        if (view == nullptr || view->bytes == nullptr || view->size == 0) {
            return -1;
        }
    }
    if (!frozenApkManifest.empty()) {
        const int result = oh_adapter_verify_apk_install_set(paths, count, sdk, requireRotation, digest, capacity);
        if (result == 0) ++realSignatureSuccesses;
        return result;
    }
    memcpy(digest, fixtureFingerprint, sizeof(fixtureFingerprint));
    if (useWrongApkSigner) {
        digest[0] = 'a';
    }
    return 0;
}

void *testDlopen(const char *, int) { static int lib = 0; return &lib; }
static int ReadSplitFactsFixture(const char *path, char *buffer, int capacity)
{
    std::ifstream source(path);
    std::string line;
    if (!std::getline(source, line)) return -1;
    const auto manifest = nlohmann::json::parse(line, nullptr, false);
    if (!manifest.is_object()) return -3;
    const std::string facts = nlohmann::json{
        {"apkSetFacts", 1},
        {"split", manifest.value("splitName", std::string())},
        {"isolatedSplits", manifest.value("isolatedSplits", false)},
        {"isFeatureSplit", manifest.value("isFeatureSplit", false)},
    }.dump();
    const int bytes = static_cast<int>(facts.size() + 1);
    if (capacity < bytes) return bytes;
    memcpy(buffer, facts.c_str(), bytes);
    return 0;
}

void *testDlsym(void *, const char *symbol)
{
    if (std::strcmp(symbol, "oh_adapter_probe_page_apk") == 0) ++pageProbeLookups;
#ifdef ASP_REAL_VERIFY
    if (std::strcmp(symbol, "oh_adapter_lock_page_generation_for_replacement") == 0) {
        return reinterpret_cast<void *>(&oh_adapter_lock_page_generation_for_replacement);
    }
#endif
    if (std::strcmp(symbol, "oh_adapter_install_apk_with_manifest") == 0) {
        return reinterpret_cast<void *>(&parseApkFixture);
    }
    if (std::strcmp(symbol, "oh_adapter_apk_isolated_facts") == 0) {
        return reinterpret_cast<void *>(&ReadSplitFactsFixture);
    }
    if (std::strcmp(symbol, "oh_adapter_bind_apk_read_views") == 0) {
        return reinterpret_cast<void *>(&oh_adapter_bind_apk_read_views);
    }
    if (std::strcmp(symbol, "oh_adapter_apk_sha256") == 0) {
        return reinterpret_cast<void *>(&oh_adapter_apk_sha256);
    }
    if (std::strcmp(symbol, "oh_adapter_verify_apk_install_set") == 0 && !omitApkVerifier) {
        return reinterpret_cast<void *>(&VerifyApkFixture);
    }
    return nullptr;
}
constexpr int RTLD_NOW = 0, RTLD_GLOBAL = 0;

namespace ServiceConstants {
constexpr char META_KEEP_TOKEN_ID_KEY[] = "keepToken", BMS_DATA_PRELOAD[] = "dataPreload";
}
constexpr char BMS_TRUE[] = "true", BMS_FALSE[] = "false";

int InstalldClient::CreateBundleDataDir(const CreateDirParam &args)
{
    if (Fault("data-before")) return 1;
    fs::create_directories("data/" + args.bundleName);
    return Fault("data-after") ? 1 : ERR_OK;
}

int InstalldClient::ExtractFiles(const ExtractParam &args)
{
    if (args.extractFileType == ExtractFileType::APK_NATIVE_LIBS && Fault("native-extract")) {
        failedNativeAbi = args.cpuAbi;
        return EIO;
    }
    if (args.extractFileType == ExtractFileType::APK_DEXOPT) {
        // InstalldOperator::PrepareAndroidProfileDirs uses Android's UID range.
        for (auto user : {0, args.uid / 100000}) {
            const auto dir = "data/misc/profiles/cur/" + std::to_string(user) + "/" + args.bundleName;
            fs::create_directories(dir);
            std::ofstream(dir + "/primary.prof") << "profile";
        }
        fs::create_directories("data/misc/profiles/ref/" + args.bundleName);
    } else if (args.extractFileType == ExtractFileType::APK_RESOURCES_HAP) {
        std::ofstream(args.targetPath) << "resources";
    }
    return ERR_OK;
}

#ifdef ASP_REAL_VERIFY
namespace ServiceConstants {
const std::string BUNDLE_APP_DATA_BASE_DIR = "data/";
constexpr const char *BUNDLE_EL[] = {"el1", "el2"};
constexpr char BASE[] = "/base/";
}
struct SkillsDescriptionManager {
    static SkillsDescriptionManager *GetInstance() { return nullptr; }
    int DeleteSkillDescriptions(const std::string &) { return ERR_OK; }
};
int BaseBundleInstaller::RemoveBundleAndDataDir(const InnerBundleInfo &info, bool keepData, bool)
{
    BundleUtil::DeleteDir("packages/" + info.GetBundleName());
    if (!keepData) BundleUtil::DeleteDir("data/" + info.GetBundleName());
    return ERR_OK;
}
#endif

int stockUninstall(BaseBundleInstaller &installer, BundleDataMgr &mgr, const std::string &name, int user,
    int32_t &uid, const InstallParam &param)
{
    InnerBundleInfo oldInfo;
    if (!mgr.FetchInnerBundleInfo(name, oldInfo)) return ERR_APPEXECFWK_UNINSTALL_MISSING_INSTALLED_BUNDLE;
    uid = oldInfo.GetUid(user);
    if (uid < 0) return ERR_APPEXECFWK_USER_NOT_INSTALL_HAP;
#ifdef ASP_REAL_VERIFY
    if (!mgr.UpdateBundleInstallState(name, InstallState::UNINSTALL_START)) {
        return ERR_APPEXECFWK_UPDATE_BUNDLE_INSTALL_STATUS_ERROR;
    }
    return installer.RemoveBundle(oldInfo, param, !param.isRemoveUser);
#else
    mgr.RecycleUidAndGid(oldInfo);
    if (!mgr.dataStorage_->DeleteStorageBundleInfo(oldInfo)) return ERR_APPEXECFWK_UPDATE_BUNDLE_INSTALL_STATUS_ERROR;
    mgr.bundleInfos_.erase(name);
    mgr.installStates_.erase(name);
    BundleUtil::DeleteDir("packages/" + name);
    BundleUtil::DeleteDir("data/" + name);
    auto token = Security::AccessToken::AccessTokenKit::GetHapTokenID(user, name, 0);
    if (token) Security::AccessToken::AccessTokenKit::DeleteToken(token);
    return ERR_OK;
#endif
}

int BaseBundleInstaller::ProcessBundleUninstall(const std::string &name, const std::string &,
    const InstallParam &param, int32_t &uid)
{
    if (!InitDataMgr()) return ERR_APPEXECFWK_UNINSTALL_BUNDLE_MGR_SERVICE_ERROR;
    userId_ = param.userId;
    return stockUninstall(*this, *dataMgr_, name, userId_, uid, param);
}

namespace IPCSkeleton {
int callingUid = 20010050;
int GetCallingUid() { return callingUid; }
}
namespace Constants {
constexpr char PERMISSION_GET_BUNDLE_INFO_PRIVILEGED[] = "privileged";
constexpr char PERMISSION_GET_BUNDLE_INFO[] = "bundle";
}
namespace BundlePermissionMgr {
bool IsSystemApp() { return false; }
bool VerifyCallingPermissionsForAll(const std::vector<std::string> &) { return false; }
bool VerifyCallingPermissionForAll(const std::string &) { return false; }
bool IsBundleSelfCalling(const std::string &) { return false; }
}
struct BundleMgrHostImpl {
    explicit BundleMgrHostImpl(BundleDataMgr &mgr) : dataMgr_(&mgr) {}
    bool GetBundlesForUid(int uid, std::vector<std::string> &);
    int32_t GetUidByBundleName(const std::string &, int32_t);
    int32_t GetUidByBundleName(const std::string &, int32_t, int32_t);
    BundleDataMgr *GetDataMgrFromService() { return dataMgr_; }
    BundleDataMgr *dataMgr_;
};

enum class ScanMode { SUB_FILE_DIR, SUB_FILE_FILE };
enum class ResultMode { ABSOLUTE_PATH, RELATIVE_PATH };
struct BMSEventHandler {
    void ScanInstallDir(std::map<std::string, std::vector<std::string>> &);
    std::vector<std::string> CheckHapPaths(const std::vector<std::string> &);
    bool ScanDir(const std::string &path, ScanMode mode, ResultMode resultMode, std::vector<std::string> &paths)
    {
        for (const auto &entry : fs::directory_iterator(path)) {
            const bool wanted = mode == ScanMode::SUB_FILE_DIR ? entry.is_directory() : entry.is_regular_file();
            if (wanted) {
                paths.push_back(resultMode == ResultMode::ABSOLUTE_PATH ?
                    fs::absolute(entry.path()).string() : entry.path().filename().string());
            }
        }
        return true;
    }
};

namespace DeviceUsageStats {
struct BundleActivePackageStats {
    std::string bundleName_;
    int64_t lastTimeUsed_;
};
struct BundleActiveClient {
    static BundleActiveClient &GetInstance() { static BundleActiveClient client; return client; }
    ErrCode QueryBundleStatsInfoByInterval(std::vector<BundleActivePackageStats> &stats, int, int64_t, int64_t, int)
    {
        stats.push_back({"test.second", 15});
        return failed ? 1 : ERR_OK;
    }
    bool failed = false;
};
}
struct AndroidDexoptScheduler {
    struct Candidate {
        std::string bundleName, codePath;
        int uid = -1;
        int64_t lastTimeUsed = 0;
    };
    bool CollectCandidates(const std::string &, std::vector<Candidate> &) const;
    void SortByLastUse(std::vector<Candidate> &) const;
};
