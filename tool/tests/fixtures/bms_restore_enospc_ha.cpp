// Included in the sealed r6 witness's NativeRdb compatibility layer.
static bool failReplicaOpen;
static bool failFailureMarker;
static bool holdReplicaRead;
static bool denyReplicaIntegrity;
static unsigned haReplicaIntegrityDenials;
static unsigned haReplicaEio, haMarkerEnospc, haPrimaryOnlySuccesses, haReplicaOpens, haCacheHits;
static std::vector<std::string> haReceiptNames;

enum class SlaveOpenPolicy { OPEN_IF_DB_VALID };
struct DebugInfo {
    off_t size_ = 0;
};
std::map<std::string, DebugInfo> Connection::Collect(const RdbStoreConfig &) { return {}; }

struct RdbFaultType {
    static constexpr int FT_WAL_OVER_LIMIT = 0;
    static constexpr int FT_OPEN = 1;
};
struct RdbFaultEvent {
    RdbFaultEvent(int, int, const std::string &, const char *) {}
};
struct RdbFaultDbFileEvent {
    RdbFaultDbFileEvent(int, int, const RdbStoreConfig &, const std::string &, bool) {}
};
struct SQLiteError {
    static int ErrNo(int rc) { return rc; }
};
constexpr int E_SQLITE_ERROR = SQLITE_ERROR;
constexpr int E_SQLITE_CANTOPEN = SQLITE_CANTOPEN, E_SQLITE_NOT_DB = SQLITE_NOTADB;
constexpr size_t WAL_INDEX = 0, SLAVE_WAL_SIZE_LIMIT = 1024;
static constexpr struct { const char *debug_; } FILE_SUFFIXES[] = {{"wal"}};
using ScalarFunction = RdbStoreConfig::Scalar;
using RdbDebugInfo = DistributedRdb::RdbDebugInfo;

static constexpr char BMS_PRIMARY_OPEN[] = "/data/service/el1/public/bms/bundle_manager_service/bmsdb.db";
static constexpr char BMS_REPLICA_OPEN[] = "/data/service/el1/public/bms/bundle_manager_service/bmsdb_slave.db";
static std::string privatePrimaryOpen, privateReplicaOpen;

static int OpenWitnessBmsFile(const char *name, sqlite3 **db, int flags, const char *vfs)
{
    const std::string_view path(name);
    assert(path == BMS_PRIMARY_OPEN || path == BMS_REPLICA_OPEN);
    // Only the filesystem path is redirected. OpenDatabase sees the actual production path.
    const auto &file = path == BMS_PRIMARY_OPEN ? privatePrimaryOpen : privateReplicaOpen;
    assert(!file.empty());
    return sqlite3_open_v2(file.c_str(), db, flags, vfs);
}

class SqliteConnection {
public:
    SqliteConnection(const RdbStoreConfig &config, bool, bool slave = false)
        : config_(config), isSlave_(slave) {}
    ~SqliteConnection() { sqlite3_close(dbHandle_); }

    static std::pair<int32_t, std::shared_ptr<SqliteConnection>> InnerCreate(
        const RdbStoreConfig &, bool, bool = false);
    std::pair<int32_t, std::shared_ptr<SqliteConnection>> CreateSlaveConnection(
        const RdbStoreConfig &, SlaveOpenPolicy);
    int SetCustomFunctions(const RdbStoreConfig &);
    int SetCustomScalarFunction(const std::string &, int, ScalarFunction *);
    int32_t OpenDatabase(const std::string &dbPath, int openFileFlags);

    int InnerOpen(const RdbStoreConfig &cfg)
    {
        if (isSlave_ && failReplicaOpen) {
            ++haReplicaEio;
            errno = EIO;
            return E_SQLITE_IOERR;
        }
        dbHandle_ = Open(cfg.path, SQLITE_OPEN_READWRITE | (cfg.createNecessary ? SQLITE_OPEN_CREATE : 0));
        if (dbHandle_ == nullptr) {
            return E_SQLITE_IOERR;
        }
        if (!isSlave_ && cfg.expectedPrimary && BmsNativePrimaryIdentity(dbHandle_) != cfg.expectedPrimary({})) {
            return E_DATABASE_BUSY;
        }
        if (isSlave_) {
            ++haReplicaOpens;
            if (denyReplicaIntegrity) {
                const auto authorize = [](void *, int action, const char *name, const char *,
                                           const char *, const char *) {
                    if (action == SQLITE_PRAGMA && name != nullptr && std::string_view(name) == "integrity_check") {
                        ++haReplicaIntegrityDenials;
                        return SQLITE_DENY;
                    }
                    return SQLITE_OK;
                };
                assert(sqlite3_set_authorizer(dbHandle_, authorize, nullptr) == SQLITE_OK);
            }
        }
        return E_OK;
    }

    RdbStoreConfig GetSlaveRdbStoreConfig(const RdbStoreConfig &cfg)
    {
        auto replica = cfg;
        replica.path = SqliteUtils::GetSlavePath(cfg.path);
        return replica;
    }
    void SetIsSupportBinlog(bool) {}
    static bool IsSupportBinlog(const RdbStoreConfig &) { return false; }
    int SetBinlog() { return E_OK; }
    static std::string GetBinlogFolderPath(const std::string &path) { return path + "-binlog"; }
    static void Delete(const std::string &path) { fs::remove(path); }
    static void DeleteCorruptSlave(const std::string &path) { Delete(path); }

    std::pair<int32_t, std::string> ExecuteForValue(const std::string &sql)
    {
        sqlite3_stmt *stmt = nullptr;
        const auto prepared = sqlite3_prepare_v2(dbHandle_, sql.c_str(), -1, &stmt, nullptr);
        if (prepared != SQLITE_OK) {
            return {prepared, {}};
        }
        std::string value;
        const auto step = sqlite3_step(stmt);
        if (step == SQLITE_ROW) {
            const auto *column = sqlite3_column_text(stmt, 0);
            if (column != nullptr) {
                value.assign(reinterpret_cast<const char *>(column));
            }
        }
        const auto rc = sqlite3_finalize(stmt);
        return {step == SQLITE_ROW ? rc : step, value};
    }

    sqlite3 *dbHandle_ = nullptr;
    std::shared_ptr<SqliteConnection> slaveConnection_;

private:
    RdbStoreConfig config_;
    bool isSlave_;
    bool isSupportBinlog_ = false;
    std::map<std::string, RdbStoreConfig::ScalarInfo> customScalarFunctions_;
};

#define sqlite3_open_v2 OpenWitnessBmsFile
#include "ha-open-production.inc"
#undef sqlite3_open_v2
#include "ha-production.inc"

static bool HasReplicaReceipt(const RdbStoreConfig &cfg)
{
    const auto receipt = cfg.functions.lower_bound("bms_restore_replica_opened.");
    return receipt != cfg.functions.end() && receipt->first.rfind("bms_restore_replica_opened.", 0) == 0;
}

static std::pair<int32_t, std::shared_ptr<SqliteConnection>> OpenRestoreHa(const RdbStoreConfig &cfg)
{
    auto result = SqliteConnection::InnerCreate(cfg, true);
    if (result.first == E_OK && result.second != nullptr && result.second->slaveConnection_ == nullptr) {
        ++haPrimaryOnlySuccesses;
    }
    if (holdReplicaRead) {
        assert(result.first == E_OK && result.second->slaveConnection_ != nullptr);
        Exec(result.second->slaveConnection_->dbHandle_,
            "BEGIN; SELECT KEY FROM installed_bundle");
    }
    return result;
}
