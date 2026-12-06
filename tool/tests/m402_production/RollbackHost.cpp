#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <string>
#include <sys/stat.h>
#include <utility>
#include <vector>

namespace fs = std::filesystem;
#define HITRACE_METER_NAME_EX(...)
#define LOG_D(...)
#define LOG_W(...)
#define LOG_E(...)
#define LOG_I(...)
#define LOG_NOFUNC_I(...)
#define APP_LOGD(...)
#define APP_LOGE(...)
#define APP_LOGW(...)
#define BMS_TRUE "true"
#define BMS_FALSE "false"

using ErrCode = int;
constexpr int ERR_OK = 0;
constexpr int ERR_APPEXECFWK_INSTALL_COPY_HAP_FAILED = 1;
constexpr int ERR_APPEXECFWK_INSTALL_DISK_MEM_INSUFFICIENT = 2;
constexpr int ERR_APPEXECFWK_INSTALL_FILE_PATH_INVALID = 3;
constexpr int ERR_APPEXECFWK_INSTALL_ZERO_USER_WITH_NO_SINGLETON = 4;
constexpr int POST_STAGE_FAILURE = 5;
constexpr const char *APP_INSTALL_PATH = "/data/app/el1/bundle";
constexpr const char *APP_INSTALL_SANDBOX_PATH = "/sandbox/";

namespace ServiceConstants {
constexpr const char *BUNDLE_MANAGER_SERVICE_PATH = "gallery";
constexpr const char *GALLERY_DOWNLOAD_PATH = "/";
constexpr const char *GALLERY_CLONE_PATH = "/clone/";
constexpr const char *APP_CLONE_SANDBOX_PATH = "/clone/";
constexpr const char *PATH_SEPARATOR = "/";
constexpr const char *HAP_COPY_PATH = "staging";
constexpr const char *SECURITY_STREAM_INSTALL_PATH = "secure";
constexpr const char *STREAM_INSTALL_PATH = "incoming";
constexpr const char *SIGNATURE_FILE_PATH = "sig";
constexpr const char *SECURITY_SIGNATURE_FILE_PATH = "secure_sig";
constexpr const char *META_KEEP_TOKEN_ID_KEY = "keepToken";
constexpr const char *BMS_DATA_PRELOAD = "preload";
constexpr int BMS_GID = 0;
}
namespace Constants {
enum class AppType { THIRD_PARTY };
constexpr int INVALID_UID = -1;
constexpr int DEFAULT_USERID = 0;
constexpr int FOUNDATION_UID = 0;
}
namespace OHOS::system {
void SetParameter(const char *, const char *) {}
}
enum class DirType { STREAM_INSTALL_DIR, SIG_FILE_DIR };
enum class BundleDirScene { SERVICE_BMS_SECURITY_STREAM_INSTALL_DIR };
struct CreateDirParam { BundleDirScene bundleDirScene; };
struct InstalldClient {
    static InstalldClient *GetInstance() { static InstalldClient client; return &client; }
    ErrCode Mkdir(const std::string &path, mode_t, int, int, const CreateDirParam &)
    {
        fs::create_directories(path);
        return ERR_OK;
    }
};
namespace BundleUtil {
int64_t GetCurrentTimeMs() { return 0; }
int64_t GetCurrentTimeNs() { static int64_t tick = 0; return ++tick; }
bool CheckSystemSize(const std::string &, const std::string &) { return true; }
std::string GetAppInstallPrefix(const std::string &, bool) { return {}; }
std::string CreateTempDir(const std::string &path)
{
    fs::create_directories(path);
    return path;
}
bool DeleteDir(const std::string &path)
{
    std::error_code error;
    fs::remove_all(path, error);
    return !error;
}
bool CopyFileFast(const std::string &source, const std::string &target, bool)
{
    std::error_code error;
    return fs::copy_file(source, target, error);
}
bool RenameFile(const std::string &, const std::string &);
std::string CopyFileToSecurityDir(const std::string &, const DirType &, std::vector<std::string> &, bool);
void DeleteTempDirs(const std::vector<std::string> &);
}
struct DataCloneInstallHelper {
    static std::string RenameDirToSecurityDir(const std::string &, const std::vector<std::string> &,
                                              std::vector<std::string> &, int) { std::abort(); }
};
namespace BundleFileUtil {
bool GetHapFilesFromCloneDir(const std::string &, std::vector<std::string> &) { std::abort(); }
}
struct InstallParam {
    int userId = 100;
    bool withCopyHaps = true;
    bool rename = true;
    bool isDataPreloadHap = false, needSendEvent = false, allUser = false;
    bool IsRenameInstall() const { return rename; }
    bool IsSupportDataCloneInstall() const { return false; }
    bool GetKillProcess() const { return true; }
};
struct PerfProfile {
    static PerfProfile &GetInstance() { static PerfProfile profile; return profile; }
    void SetBundleInstallStartTime(int) {}
    void SetBundleInstallEndTime(int) {}
};
int GetTickCount() { return 0; }
enum class BundleEventType { INSTALL, UPDATE };
enum class NotifyType { INSTALL, UPDATE };
struct NotifyBundleEvents {
    bool isModuleUpdate;
    NotifyType type;
    int resultCode, accessTokenId, uid, bundleType;
    bool atomicServiceModuleUpgrade;
    std::string bundleName, modulePackage, abilityName, appIdentifier, appDistributionType;
    bool crossAppSharedConfig;
    void SetMetadataConfigInfos(const std::map<std::string, std::string> &) {}
};
struct BaseBundleInstaller {
    ~BaseBundleInstaller();
    ErrCode InstallBundle(const std::vector<std::string> &, const InstallParam &, Constants::AppType);
    ErrCode ProcessBundleInstall(const std::vector<std::string> &, const InstallParam &, Constants::AppType,
                                 int32_t &, bool);
    void RestoreHaps(const std::vector<std::string> &, const InstallParam &);
    ErrCode CopyHapsToSecurityDir(const InstallParam &, std::vector<std::string> &);
    int GetUserId(int uid) { return uid; }
    void AddInstallingBundleName(const InstallParam &) {}
    void DeleteInstallingBundleName(const InstallParam &) {}
    void CheckPreBundleRecoverResult(int) {}
    NotifyType GetNotifyType() { return NotifyType::INSTALL; }
    bool IsDriverForAllUser(const std::string &) { return false; }
    bool IsEnterpriseForAllUser(const InstallParam &, const std::string &) { return false; }
    void AddBundleStatus(const NotifyBundleEvents &) {}
    void OnSingletonChange(bool) {}
    int NotifyBundleStatus(const NotifyBundleEvents &) { return 0; }
    void NotifyAppSkillStatus(const std::string &, const std::string &, const std::string &, int) {}
    void NotifyBundleCallback(NotifyType, int) {}
    void SendBundleSystemEvent(const std::string &, BundleEventType, const InstallParam &, int, int) {}
    std::vector<std::string> bundlePaths_, toDeleteTempHapPath_;
    std::vector<std::pair<std::string, std::string>> renamedHaps_;
    std::map<std::string, std::string> signatureFileTmpMap_;
    bool isKeepTokenId_ = false, isModuleUpdate_ = false, isAppExist_ = false, hasInstalledInUser_ = false;
    bool atomicServiceModuleUpgrade_ = false, isBundleCrossAppSharedConfig_ = false, supportDataCloneInstall_ = false;
    int userId_ = 100, accessTokenId_ = 0, bundleType_ = 0, appSkillNotifyUserId_ = 0;
    void *dataMgr_ = nullptr;
    std::string bundleName_, moduleName_, mainAbility_, bundleAppIdentifier_, appDistributionType_;
    std::string appSkillNotifyBundleName_, oldAppSkillNotifyItems_, newAppSkillNotifyItems_;
    struct { int64_t startTime = 0; int preBundleScene = 0; } sysEventInfo_;
};

static std::string scenario;
static unsigned stagingMoves;
static unsigned failedMoves;
static int InjectStagingRename(const char *from, const char *to)
{
    if (std::string(to).find("staging/secure/") == 0) {
        if (scenario == "second-rename-fails" && stagingMoves == 1) {
            ++failedMoves;
            errno = EIO;
            return -1;
        }
        ++stagingMoves;
    }
    return std::rename(from, to);
}

#include "production.inc"

ErrCode BaseBundleInstaller::ProcessBundleInstall(const std::vector<std::string> &in, const InstallParam &param,
                                                  Constants::AppType, int32_t &, bool)
{
    std::vector<std::string> canonical;
    for (const auto &path : in) canonical.push_back("gallery/100/" + path.substr(std::strlen(APP_INSTALL_SANDBOX_PATH)));
    const ErrCode stage = CopyHapsToSecurityDir(param, canonical);
    if (stage != ERR_OK) return stage;
    if (scenario == "success" || scenario == "ordinary-copy-failure") {
        return scenario == "success" ? ERR_OK : POST_STAGE_FAILURE;
    }
    if (scenario == "restore-blocked") fs::create_directory("gallery/100/first/a.hap");
    return POST_STAGE_FAILURE;
}

static std::string Read(const fs::path &path)
{
    if (!fs::is_regular_file(path)) return {};
    std::ifstream in(path, std::ios::binary);
    return std::string(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    scenario = argv[1];
    const std::string secondDir = scenario == "second-rename-fails" ? "first" : "second";
    const std::string first = "gallery/100/first/a.hap", second = "gallery/100/" + secondDir + "/b.hap";
    fs::create_directories(fs::path(first).parent_path());
    fs::create_directories(fs::path(second).parent_path());
    std::ofstream(first) << "first HAP bytes";
    std::ofstream(second) << "second HAP bytes";
    InstallParam param;
    param.rename = scenario != "ordinary-copy-failure";
    ErrCode result;
    {
        BaseBundleInstaller installer;
        result = installer.InstallBundle({"/sandbox/first/a.hap", "/sandbox/" + secondDir + "/b.hap"}, param,
                                         Constants::AppType::THIRD_PARTY);
    }
    std::vector<std::string> retained;
    for (const auto &entry : fs::recursive_directory_iterator("staging")) {
        if (entry.is_regular_file()) retained.push_back(Read(entry.path()));
    }
    const bool firstIntact = Read(first) == "first HAP bytes";
    const bool secondIntact = Read(second) == "second HAP bytes";
    std::printf("install rc=%d, stage moves=%u, injected failures=%u, first intact=%d, second intact=%d, retained files=%zu\n",
        result, stagingMoves, failedMoves, firstIntact, secondIntact, retained.size());
    bool pass = false;
    if (scenario == "second-rename-fails") {
        pass = result == ERR_APPEXECFWK_INSTALL_COPY_HAP_FAILED && stagingMoves == 1 && failedMoves == 1 &&
               firstIntact && secondIntact && retained.empty();
    } else if (scenario == "later-failure") {
        pass = result == POST_STAGE_FAILURE && stagingMoves == 2 && firstIntact && secondIntact && retained.empty();
    } else if (scenario == "restore-blocked") {
        pass = result == POST_STAGE_FAILURE && !firstIntact && secondIntact &&
               retained == std::vector<std::string>{"first HAP bytes"};
    } else if (scenario == "success") {
        pass = result == ERR_OK && stagingMoves == 2 && !fs::exists(first) && !fs::exists(second) && retained.empty();
    } else if (scenario == "ordinary-copy-failure") {
        pass = result == POST_STAGE_FAILURE && stagingMoves == 0 && firstIntact && secondIntact && retained.empty();
    }
    return pass ? 0 : 1;
}
