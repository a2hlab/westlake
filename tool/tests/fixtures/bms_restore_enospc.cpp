// Included immediately before the materialized production body in the r6 fixture.
enum class Fault { NONE, WRITE, SYNC_SPACE, SYNC_IO, SIZE };
static Fault fault;
static bool swapBound;
static fs::path stagedReplica;
static unsigned replicaArrivals;
static bool failPendingPublishSync;
static const char *failLockOpen;
static bool observeSecurityReset;
static unsigned lockOpenFailures, securityResets;
static bool gateFreeAtSecurityReset;

static void ObserveSecurityReset()
{
    if (!observeSecurityReset) {
        return;
    }
    ++securityResets;
    const auto path = witnessPrimaryPath + ".adapter-restore-gate";
    const int fd = open(path.c_str(), O_RDONLY | O_CLOEXEC);
    gateFreeAtSecurityReset = fd < 0 || flock(fd, LOCK_EX | LOCK_NB) == 0;
    if (fd >= 0) {
        assert(close(fd) == 0);
    }
}
static bool repeatDirectorySyncFailure;
static const char *absentBeforeSync;
static int retirementReady = -1;
static int retirementResume = -1;
static off_t sizeAtMarkerSync = -1;
static unsigned injected, tempOpens, nativeOpens, boundOpens, emptyReports, recoveredReports;
static const char *tempName = "bmsdb.db.adapter-restore-temp";
static const char *pendingName = "bmsdb.db.adapter-restore-pending";
static const char *boundName = "bmsdb.db.adapter-restore-bound";

static bool FdNames(int fd, const char *name)
{
    char path[4096];
    const auto link = "/proc/self/fd/" + std::to_string(fd);
    const auto size = readlink(link.c_str(), path, sizeof(path));
    return size > 0 && fs::path(std::string(path, size)).filename() == name;
}

static ssize_t FaultWrite(int fd, const void *data, size_t size)
{
    if (fault == Fault::WRITE && FdNames(fd, tempName)) {
        ++injected;
        errno = ENOSPC;
        return -1;
    }
    return write(fd, data, size);
}

static int FaultSync(int fd)
{
    struct stat entry {};
    if (FdNames(fd, tempName)) {
        assert(fstat(fd, &entry) == 0);
        sizeAtMarkerSync = entry.st_size;
        if (fault == Fault::SYNC_SPACE || fault == Fault::SYNC_IO) {
            ++injected;
            errno = fault == Fault::SYNC_SPACE ? ENOSPC : EIO;
            return -1;
        }
    }
    if (failPendingPublishSync && fstat(fd, &entry) == 0 && S_ISDIR(entry.st_mode) &&
        fs::exists(fs::path(witnessPrimaryPath).parent_path() / pendingName)) {
        failPendingPublishSync = false;
        ++injected;
        errno = EIO;
        return -1;
    }
    if (absentBeforeSync && fstat(fd, &entry) == 0 && S_ISDIR(entry.st_mode) &&
        !fs::exists(std::filesystem::path(witnessPrimaryPath).parent_path() / absentBeforeSync)) {
        if (!repeatDirectorySyncFailure) {
            absentBeforeSync = nullptr;
        }
        ++injected;
        errno = EIO;
        return -1;
    }
    if (retirementReady >= 0 && fstat(fd, &entry) == 0 && S_ISDIR(entry.st_mode) &&
        !fs::exists(fs::path(witnessPrimaryPath).parent_path() / pendingName)) {
        char signal = 'R';
        assert(write(retirementReady, &signal, 1) == 1);
        assert(read(retirementResume, &signal, 1) == 1 && signal == 'C');
        retirementReady = -1;
    }
    const int rc = TestFsync(fd);
    if (rc == 0 && !stagedReplica.empty() && fstat(fd, &entry) == 0 && S_ISDIR(entry.st_mode)) {
        // The completed binding forces a directory sync after the first shared-gate replica check.
        const auto replica = NativeRdb::SqliteUtils::GetSlavePath(witnessPrimaryPath);
        assert(!fs::exists(replica));
        fs::rename(stagedReplica, replica);
        stagedReplica.clear();
        ++replicaArrivals;
    }
    if (rc == 0 && swapBound && FdNames(fd, "bmsdb.db")) {
        const fs::path bound = fs::path(witnessPrimaryPath).parent_path() / boundName;
        fs::rename(bound.string() + ".replacement", bound);
        swapBound = false;
    }
    return rc;
}

static int FaultStat(int fd, struct stat *entry)
{
    const int rc = fstat(fd, entry);
    if (rc == 0 && fault == Fault::SIZE && FdNames(fd, tempName)) {
        ++injected;
        assert(entry->st_size > 1);
        --entry->st_size;
    }
    return rc;
}

static int ObserveOpenAt(int dir, const char *name, int flags, mode_t mode = 0)
{
    if (failLockOpen && std::string(name) == failLockOpen) {
        ++lockOpenFailures;
        errno = EIO;
        return -1;
    }
    tempOpens += std::string(name) == tempName && (flags & O_CREAT);
    nativeOpens += std::string(name) == "bmsdb.db-restoring";
    boundOpens += std::string(name) == boundName;
    return openat(dir, name, flags, mode);
}

static void ObserveLog(const char *line)
{
    emptyReports += std::string(line) == "EMPTY_RESTORE_PENDING_MARKER";
    recoveredReports += std::string(line) == "RECOVERED_EMPTY_PENDING_WITH_BOUND_PROOF";
}

struct EventReport {
    static void SendDbErrorEvent(const std::string &, int, int code) { assert(code == NativeRdb::E_SQLITE_IOERR); }
};

#define fsync FaultSync
#define fstat FaultStat
#define write FaultWrite
#define openat ObserveOpenAt
#undef APP_LOGE
#undef APP_LOGI
#define APP_LOGE(line, ...) ObserveLog(line)
#define APP_LOGI(line, ...) ObserveLog(line)
