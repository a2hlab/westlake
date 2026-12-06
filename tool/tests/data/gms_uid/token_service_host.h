// Platform boundaries for the production AccessToken lookup and removal bodies.
namespace Security::AccessToken {
#define LOGI(...)
#define LOGC(domain, tag, message, ...) RecordCriticalLog(message)
constexpr int ERR_TOKEN_INVALID = 2, ERR_IDENTITY_CHECK_FAILED = 3;
constexpr int ERR_PARAM_INVALID = 6, TOKEN_HAP = 1, STATE_CHANGE_REVOKED = 0;
using ATokenTypeEnum = int;

struct HapTokenInfoInner {
    bool IsRemote() const { return false; }
    int GetUserID() const { return 100; }
    std::string GetBundleName() const { return name; }
    std::string name = "com.google.android.gms";
    int GetInstIndex() const { return 0; }
    static void GetGrantedPermList(AccessTokenID, std::vector<std::string> &) {}
};
struct AccessTokenInfoUtils {
    static std::string GetHapUniqueStr(const std::shared_ptr<HapTokenInfoInner> &info)
    {
        return info->GetBundleName();
    }
};
inline std::vector<std::string> tokenDeleteOrder;
inline void RecordCriticalLog(const std::string &message)
{
    if (message.find("Remove info from db failed") == 0) tokenDeleteOrder.push_back("db-failure-log");
}
struct PermissionKernelUtils {
    static inline unsigned removals = 0;
    static void RemovePermFromKernel(AccessTokenID)
    {
        tokenDeleteOrder.push_back("kernel");
        ++removals;
    }
};
struct AccessTokenIDManager {
    static AccessTokenIDManager &GetInstance() { static AccessTokenIDManager manager; return manager; }
    int GetTokenIdType(AccessTokenID) { return TOKEN_HAP; }
    void ReleaseTokenId(AccessTokenID)
    {
        tokenDeleteOrder.push_back("token");
        ++releases;
    }
    unsigned releases = 0;
};
struct PermissionChangeNotifier {
    static PermissionChangeNotifier &GetInstance() { static PermissionChangeNotifier notifier; return notifier; }
    void ParamUpdate(const std::string &, int, bool) {}
};
struct CallbackManager {
    static CallbackManager &GetInstance() { static CallbackManager manager; return manager; }
    void ExecuteCallbackAsync(AccessTokenID, const std::string &, int) {}
};
struct GenericValues {
    template<class T> void Put(const char *, const T &) {}
    std::vector<int> GetAllKeys() const { return {1}; }
};
struct AtmCursor {
    int GetRowCount(int32_t &count) { count = 2; return NativeRdb::E_OK; }
    int GoToNextRow() { return received++ == 0 ? NativeRdb::E_OK : NativeRdb::E_ERROR; }
    int received = 0;
};
} // namespace Security::AccessToken
namespace NativeRdb { struct RdbPredicates {}; }
namespace Security::AccessToken {
struct AtmRdb {
    std::shared_ptr<AtmCursor> Query(const NativeRdb::RdbPredicates &, const std::vector<std::string> &)
    {
        return std::make_shared<AtmCursor>();
    }
};
struct AccessTokenDbUtil {
    static void ResultToGenericValues(const std::shared_ptr<AtmCursor> &, GenericValues &) {}
};
struct TimeUtil { static int64_t GetCurrentTimestamp() { return 0; } };
struct AccessTokenDb {
    int32_t QueryByPredicates(const std::string &, const NativeRdb::RdbPredicates &, std::vector<GenericValues> &);
    AtmRdb *GetRdb() { return &db; }
    int32_t RestoreAndQueryIfCorrupt(const NativeRdb::RdbPredicates &, const std::vector<std::string> &,
        std::shared_ptr<AtmCursor> &, AtmRdb *) { return RET_SUCCESS; }
    std::shared_mutex rwLock_;
    AtmRdb db;
};
struct TokenFiledConst {
    static constexpr char FIELD_USER_ID[] = "user", FIELD_BUNDLE_NAME[] = "bundle", FIELD_INST_INDEX[] = "index";
};
enum class AtmDataType { ACCESSTOKEN_HAP_TOKEN_INFO };
struct AccessTokenDbOperator {
    static inline bool row = true, failRead = false, failDelete = false, cursorError = false;
    static int Find(AtmDataType, const GenericValues &, std::vector<GenericValues> &out)
    {
        if (cursorError) return AccessTokenDb().QueryByPredicates("tokens", {}, out);
        if (failRead) return AccessTokenError::ERR_DATABASE_OPERATE_FAILED;
        if (row) out.emplace_back();
        return RET_SUCCESS;
    }
};
struct HapTokenInfo {
    int userID = 100, instIndex = 0;
    std::string bundleName;
};
struct AccessTokenInfoManager {
    static AccessTokenInfoManager &GetInstance() { static AccessTokenInfoManager manager; return manager; }
    AccessTokenIDEx GetHapTokenID(int, const std::string &name, int)
    {
        std::shared_lock lock(hapTokenInfoLock_);
        auto it = hapTokenIdMap_.find(name);
        return {it == hapTokenIdMap_.end() ? 0 : it->second};
    }
    int GetHapTokenInfo(AccessTokenID token, HapTokenInfo &out)
    {
        if (!hapTokenInfoMap_.count(token)) return ERR_TOKENID_NOT_EXIST;
        out.bundleName = hapTokenInfoMap_.at(token)->name;
        return RET_SUCCESS;
    }
    int32_t QueryHapTokenID(int32_t, const std::string &, int32_t, AccessTokenIDEx &);
#ifdef HAS_TRANSACTIONAL_TOKEN_DELETE
    int32_t RemoveHapTokenInfoInner(std::shared_ptr<HapTokenInfoInner> &, AccessTokenID, bool, bool);
    int RemoveHapTokenInfo(AccessTokenID, bool, bool transactional = false);
#else
    int32_t RemoveHapTokenInfoInner(std::shared_ptr<HapTokenInfoInner> &, AccessTokenID, bool);
    int RemoveHapTokenInfo(AccessTokenID, bool);
#endif
    int RemoveHapTokenInfoFromDb(const std::shared_ptr<HapTokenInfoInner> &, bool, AccessTokenID id)
    {
        tokenDeleteOrder.push_back(hapTokenInfoMap_.count(id) ? "db-with-cache" : "db-after-cache");
        if (AccessTokenDbOperator::failDelete) return AccessTokenError::ERR_DATABASE_OPERATE_FAILED;
        AccessTokenDbOperator::row = false;
        return RET_SUCCESS;
    }
    void AddReservedHapTokenId(int, const std::string &, int, AccessTokenID) {}
    std::shared_mutex hapTokenInfoLock_;
    std::map<AccessTokenID, std::shared_ptr<HapTokenInfoInner>> hapTokenInfoMap_;
    std::map<std::string, AccessTokenID> hapTokenIdMap_;
};
struct HapDfxInfo {
    AccessTokenID tokenId;
    int32_t ipcCode, userID, instIndex;
    int64_t duration;
    std::string bundleName;
};
enum class IAccessTokenManagerIpcCode {
    COMMAND_DELETE_TOKEN = 9, COMMAND_DELETE_GMS_TOKEN_TRANSACTIONAL = 211
};
constexpr int AT_DELETE_KEEP_TOKEN_FINISH = 1, AT_COMMON_FINISH = 0;
const std::string MANAGE_HAP_TOKENID_PERMISSION = "ohos.permission.MANAGE_HAP_TOKENID";
namespace IPCSkeleton {
inline int GetCallingPid() { return getpid(); }
inline AccessTokenID GetCallingTokenID() { return 123; }
}
struct UserPolicyManager {
    static UserPolicyManager &GetInstance() { static UserPolicyManager mgr; return mgr; }
    int RemoveTokenFromPolicyWhiteList(AccessTokenID) { return RET_SUCCESS; }
};
struct AccessTokenManagerService {
    int DeleteToken(AccessTokenID, bool);
    int DeleteGmsTokenTransactional(AccessTokenID);
    int DeleteHapToken(AccessTokenID, bool, bool);
    int GetTokenType(AccessTokenID);
    int VerifyAccessToken(AccessTokenID, const std::string &) const
    {
        return authorized ? PERMISSION_GRANTED : PERMISSION_DENIED;
    }
    void ReportSysEventDelHap(int, int, const HapDfxInfo &) {}
    bool authorized = false;
    bool IsNativeProcessCalling() const { return authorized; }
    bool IsPrivilegedCalling() const { return false; }
    int32_t GetHapTokenID(int32_t, const std::string &, int32_t, uint64_t &);
};
} // namespace Security::AccessToken
