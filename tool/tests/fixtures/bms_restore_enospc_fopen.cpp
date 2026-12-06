// Fault at the file-creation boundary used by stock SqliteUtils::SetSlaveInvalid.
extern "C" FILE *fopen(const char *path, const char *mode)
{
    const std::string_view name(path);
    constexpr std::string_view suffix = "-slaveFailure";
    if (NativeRdb::failFailureMarker && NativeRdb::haReplicaEio > NativeRdb::haMarkerEnospc &&
        name.size() >= suffix.size() && name.substr(name.size() - suffix.size()) == suffix) {
        ++NativeRdb::haMarkerEnospc;
        errno = ENOSPC;
        return nullptr;
    }
    using OpenFile = FILE *(*)(const char *, const char *);
    static const auto realOpen = reinterpret_cast<OpenFile>(dlsym(RTLD_NEXT, "fopen"));
    assert(realOpen != nullptr);
    return realOpen(path, mode);
}
extern "C" FILE *fopen64(const char *path, const char *mode)
{
    return fopen(path, mode);
}

static bool failReplicaSync;
static dev_t replicaSyncDevice;
static ino_t replicaSyncInode;
static unsigned replicaSyncFailures;

// The frozen Linux SQLite build maps fdatasync to fsync in unixSync.
extern "C" int fsync(int fd)
{
    if (failReplicaSync) {
        struct stat entry {};
        if (fstat(fd, &entry) == 0 && entry.st_dev == replicaSyncDevice && entry.st_ino == replicaSyncInode) {
            ++replicaSyncFailures;
            errno = EIO;
            return -1;
        }
    }
    using Sync = int (*)(int);
    static const auto realSync = reinterpret_cast<Sync>(dlsym(RTLD_NEXT, "fsync"));
    assert(realSync != nullptr);
    return realSync(fd);
}
