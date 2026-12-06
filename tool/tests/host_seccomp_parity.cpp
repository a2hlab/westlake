// Linux host. Link the production reader and installer. Redirect only the fixed
// file names and the final prctl, so this test never installs a seccomp filter.
#include "oh_os_Zygote.h"
#include <linux/audit.h>
#include <linux/filter.h>
#include <sys/prctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <dirent.h>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include "param_common.h"
#include "seccomp_bpfs.h"

using namespace android::zygote_oh;
static int backing, journal;
static int openError, preadError, installError;
static int readCalls, failCall;
static off_t raceAt = -1;
static bool denyJournal;
static std::vector<sock_filter> installed;

static void check(bool ok, const char* name) {
    if (!ok) {
        std::fprintf(stderr, "FAIL %s\n", name);
        std::exit(1);
    }
}

extern "C" int __wrap_open(const char* path, int flags, ...) {
    if (strcmp(path, "/dev/kmsg") == 0) {
        if (!denyJournal) return dup(journal);
        errno = EACCES;
        return -1;
    }
    check(strcmp(path, "/dev/__parameters__/u:object_r:persist_param:s0") == 0, "workspace path");
    check((flags & O_ACCMODE) == O_RDONLY && (flags & O_CLOEXEC), "read-only workspace");
    if (!openError) return dup(backing);
    errno = openError;
    return -1;
}

extern "C" ssize_t __real_pread(int, void*, size_t, off_t);
extern "C" ssize_t __wrap_pread(int fd, void* dst, size_t n, off_t off) {
    ++readCalls;
    if (preadError || (failCall && readCalls == failCall)) {
        errno = preadError ? preadError : EIO;
        return -1;
    }
    if (raceAt == off && n == sizeof(uint32_t)) {
        raceAt = -1;
        const uint32_t nextCommit = 1;
        const char nextValue[] = "off";
        const off_t value = off + offsetof(ParamNode, data) + sizeof("persist.oh_adapter.seccomp_mode");
        check(pwrite(backing, nextValue, sizeof(nextValue), value) == sizeof(nextValue),
              "publish new value");
        check(pwrite(backing, &nextCommit, sizeof(nextCommit), off) == sizeof(nextCommit), "advance generation");
    }
    return __real_pread(fd, dst, n, off);
}

extern "C" int __wrap_prctl(int option, ...) {
    va_list args;
    va_start(args, option);
    check(option == PR_SET_SECCOMP && va_arg(args, int) == SECCOMP_MODE_FILTER, "install mode");
    auto* p = va_arg(args, sock_fprog*);
    installed.assign(p->filter, p->filter + p->len);
    va_end(args);
    if (!installError) return 0;
    errno = installError;
    return -1;
}

static constexpr char key[] = "persist.oh_adapter.seccomp_mode";
static constexpr size_t base = offsetof(ParamTrieHeader, data);
extern "C" int makeParamImage(char* dest, uint32_t size, const char* key, const char* value,
                              uint32_t* leaf, uint32_t* entry);

struct Image {
    std::vector<char> data;
    uint32_t entry, leaf;
    explicit Image(const char* value, uint32_t commit = 0) : data(2048) {
        check(makeParamImage(data.data(), data.size(), key, value, &leaf, &entry) == 0,
              "OH parameter writer");
        if (commit) put(entry + offsetof(ParamNode, commitId), commit);
    }

    void put(uint32_t offset, uint32_t word) {
        memcpy(data.data() + base + offset, &word, sizeof(word));
    }
    void save() const {
        check(ftruncate(backing, data.size()) == 0, "resize fixture");
        check(pwrite(backing, data.data(), data.size(), 0) == static_cast<ssize_t>(data.size()), "write fixture");
    }
};

static size_t countEntries(const char* name) {
    DIR* dir = opendir(name);
    check(dir != nullptr, "proc directory");
    size_t n = 0;
    while (readdir(dir)) ++n;
    closedir(dir);
    return n;
}

static void sample(OhSeccompMode mode, const char* reason, int error = 0) {
    check(ftruncate(journal, 0) == 0 && lseek(journal, 0, SEEK_SET) == 0, "reset journal");
    const size_t fds = countEntries("/proc/self/fd"), threads = countEntries("/proc/self/task");
    const auto selected = OhReadSeccompMode();
    check(selected == mode, reason);
    check(fds == countEntries("/proc/self/fd") && threads == countEntries("/proc/self/task"), "resource cleanup");
    char line[160]{};
    const auto bytes = __real_pread(journal, line, sizeof(line) - 1, 0);
    const char* name = mode == OhSeccompMode::Off ? "off" : mode == OhSeccompMode::Log ? "log" : "enforce";
    const std::string expected = std::string("zygote seccomp mode=") + name + " reason=" + reason +
                                 " errno=" + std::to_string(error) + "\n";
    check(bytes == static_cast<ssize_t>(expected.size()) && line == expected, "selection reason logged");
}

static void checkReads() {
    Image missing("log");
    missing.put(missing.leaf + offsetof(ParamTrieNode, dataIndex), 0);
    missing.save();
    sample(OhSeccompMode::Off, "unset");
    Image("off").save();
    sample(OhSeccompMode::Off, "explicit-off");
    Image("log").save();
    sample(OhSeccompMode::Log, "configured");
    Image("enforce").save();
    readCalls = 0;
    sample(OhSeccompMode::Enforce, "configured");
    const int successfulReads = readCalls;
    for (failCall = 1; failCall <= successfulReads; ++failCall) {
        readCalls = 0;
        sample(OhSeccompMode::Off, "read-error", EIO);
    }
    failCall = 0;
    for (auto raw : {"", "LOG", "enforce ", "log\n"}) {
        Image(raw).save();
        sample(OhSeccompMode::Off, "unrecognized");
    }
    for (int error : {EACCES, EPERM, ENOENT, EIO}) {
        openError = error;
        sample(OhSeccompMode::Off, error == EACCES || error == EPERM ? "permission-denied" : "read-error", error);
    }
    openError = 0;
    preadError = EIO;
    sample(OhSeccompMode::Off, "read-error", EIO);
    preadError = 0;
    Image busy("log", PARAM_FLAGS_MODIFY);
    busy.save();
    sample(OhSeccompMode::Off, "timeout", ETIMEDOUT);
    Image racing("log");
    racing.save();
    raceAt = base + racing.entry;
    sample(OhSeccompMode::Off, "explicit-off");
    racing.put(racing.leaf + offsetof(ParamTrieNode, dataIndex), UINT32_MAX);
    racing.save();
    sample(OhSeccompMode::Off, "read-error", EBADMSG);
    Image wrongKey("log");
    wrongKey.data[base + wrongKey.entry + offsetof(ParamNode, data)] = 'x';
    wrongKey.save();
    sample(OhSeccompMode::Off, "read-error", EBADMSG);
    Image noTerminator("log");
    noTerminator.data[base + noTerminator.entry + offsetof(ParamNode, data) + sizeof(key) + 3] = '!';
    noTerminator.save();
    sample(OhSeccompMode::Off, "read-error", EBADMSG);
    Image cycle("log");
    cycle.put(offsetof(ParamTrieNode, child), cycle.leaf);
    cycle.put(cycle.leaf + offsetof(ParamTrieNode, left), cycle.leaf);
    cycle.save();
    sample(OhSeccompMode::Off, "read-error", EBADMSG);
    check(ftruncate(backing, 1) == 0, "truncate");
    sample(OhSeccompMode::Off, "read-error", EIO);

    int saved = dup(STDERR_FILENO);
    check(saved >= 0 && dup2(journal, STDERR_FILENO) >= 0, "capture stderr");
    denyJournal = true;
    sample(OhSeccompMode::Off, "read-error", EIO);
    denyJournal = false;
    check(dup2(saved, STDERR_FILENO) >= 0, "restore stderr");
    close(saved);
}

static void checkFilter() {
    OhSetAppSeccompFilterLog();
    const size_t secondaryStart = 6 + arm64_app_filter_size;
    const sock_filter arch[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, arch)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_AARCH64, 2, 0),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_ARM, static_cast<uint8_t>(secondaryStart - 3), 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP),
    };
    check(installed.size() == arm64_app_filter_size + arm_app_filter_size + 8, "BPF length");
    check(memcmp(installed.data(), arch, sizeof(arch)) == 0, "wrong arch traps");
    auto abi = [&](size_t start, const sock_filter* generated, size_t n) {
        sock_filter load = BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, nr));
        sock_filter tail = BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_LOG);
        check(memcmp(&installed[start], &load, sizeof(load)) == 0, "syscall load");
        check(memcmp(&installed[start + 1], generated, n * sizeof(load)) == 0, "exact AOSP generated table");
        check(memcmp(&installed[start + 1 + n], &tail, sizeof(tail)) == 0, "ABI miss logs");
    };
    abi(4, arm64_app_filter, arm64_app_filter_size);
    abi(secondaryStart, arm_app_filter, arm_app_filter_size);
    installError = EPERM;
    OhSetAppSeccompFilterLog(); // nonfatal
}

int main() {
    FILE* area = tmpfile();
    FILE* log = tmpfile();
    check(area && log, "fixture files");
    backing = fileno(area);
    journal = fileno(log);
    checkReads();
    checkFilter();
    fclose(area);
    fclose(log);
}
