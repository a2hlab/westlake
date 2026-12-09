#include "oh_os_Zygote.h"

#include <android-base/unique_fd.h>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <log/log.h>
#include <stddef.h>
#include <stdint.h>
#include <string_view>
#include <sys/prctl.h>
#include <time.h>
#include <unistd.h>
#include <vector>

#include "seccomp_bpfs.h"
// Only the OH 7 file layout is used. The fallback atomic helpers in the
// original OH header have unused parameters under AOSP's warning flags.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#include "param_common.h"
#pragma GCC diagnostic pop

namespace android::zygote_oh {
namespace {

constexpr char kWorkspace[] = "/dev/__parameters__/u:object_r:persist_param:s0";
constexpr std::string_view kKey = "persist.oh_adapter.seccomp_mode";
using Clock = std::chrono::steady_clock;

struct Selection {
    OhSeccompMode mode;
    const char* reason;
    int error = 0;
};

Selection readError(int error) {
    const char* reason = "read-error";
    if (error == EACCES || error == EPERM) reason = "permission-denied";
    if (error == ETIMEDOUT) reason = "timeout";
    return {kOhDefaultSeccompMode, reason, error};
}

// This tmpfs file can be updated by init. A short read is not a partial value.
int readAt(int fd, off_t offset, void* dest, size_t size) {
    const ssize_t n = TEMP_FAILURE_RETRY(pread(fd, dest, size, offset));
    if (n < 0) return errno;
    return static_cast<size_t>(n) == size ? 0 : EIO;
}

struct Area {
    int fd;
    uint32_t used;

    int read(uint64_t offset, void* dest, size_t size) const {
        if (offset > used || size > used - offset) return EBADMSG;
        // OH offsets are relative to the flexible array (before trailing struct padding).
        return readAt(fd, offsetof(ParamTrieHeader, data) + offset, dest, size);
    }
};

// OH FindSubTrie orders siblings by descending component length, then memcmp.
// Children and sibling links are published after their nodes are appended.
int findEntry(const Area& area, uint32_t offset, uint32_t* entryOffset, Clock::time_point deadline) {
    std::string_view remaining = kKey;
    std::string_view component = "#";
    while (true) {
        if (Clock::now() >= deadline) return ETIMEDOUT;
        ParamTrieNode node;
        if (offset % alignof(ParamTrieNode) != 0) return EBADMSG;
        int error = area.read(offset, &node, sizeof(node));
        if (error) return error;
        int order = node.length > component.size() ? -1 : 1;
        if (node.length == component.size()) {
            char name[kKey.size() + 1];
            error = area.read(uint64_t{offset} + offsetof(ParamTrieNode, key), name, node.length + 1);
            if (error) return error;
            if (name[node.length] != '\0') return EBADMSG;
            order = memcmp(name, component.data(), node.length);
        }
        if (component == "#" && order != 0) return EBADMSG;
        uint32_t next;
        if (order == 0) {
            if (remaining.empty()) {
                *entryOffset = node.dataIndex;
                return 0;
            }
            const size_t dot = remaining.find('.');
            component = remaining.substr(0, dot);
            remaining.remove_prefix(dot == std::string_view::npos ? remaining.size() : dot + 1);
            next = node.child;
        } else {
            next = order < 0 ? node.left : node.right;
        }
        if (next == 0) {
            *entryOffset = 0;
            return 0;
        }
        if (next <= offset) return EBADMSG;
        offset = next;
    }
}

Selection readEntry(const Area& area, uint32_t offset) {
    ParamNode node;
    if (offset % alignof(ParamNode) != 0) return readError(EBADMSG);
    int error = area.read(offset, &node, sizeof(node));
    if (error) return readError(error);
    if (node.commitId & PARAM_FLAGS_MODIFY) return readError(EAGAIN);
    if (node.keyLength != kKey.size()) return readError(EBADMSG);

    // OH AddParamNode uses "full.name=value" followed by NUL. Validate the full
    // name even after a trie match; never accept bytes belonging to a different key.
    const uint64_t data = uint64_t{offset} + offsetof(ParamNode, data);
    char key[kKey.size() + 1];
    error = area.read(data, key, sizeof(key));
    if (error) return readError(error);
    if (memcmp(key, kKey.data(), kKey.size()) != 0 || key[kKey.size()] != '=') return readError(EBADMSG);

    char value[sizeof("enforce")];
    Selection result{kOhDefaultSeccompMode, "unrecognized"};
    if (node.valueLength < sizeof(value)) {
        error = area.read(data + sizeof(key), value, node.valueLength + 1);
        if (error) return readError(error);
        const std::string_view raw(value, node.valueLength);
        if (value[node.valueLength] != '\0') result = readError(EBADMSG);
        else if (raw == "off") result = {OhSeccompMode::Off, "explicit-off"};
        else if (raw == "log") result = {OhSeccompMode::Log, "configured"};
        else if (raw == "enforce") result = {OhSeccompMode::Enforce, "configured"};
    }
    uint32_t commit;
    error = area.read(offset + uint64_t{offsetof(ParamNode, commitId)}, &commit, sizeof(commit));
    if (error) return readError(error);
    return commit == node.commitId ? result : readError(EAGAIN);
}

Selection selectMode() {
    android::base::unique_fd fd(open(kWorkspace, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK));
    if (fd.get() < 0) return readError(errno);
    const auto deadline = Clock::now() + std::chrono::milliseconds(100);
    do {
        ParamTrieHeader header;
        int error = readAt(fd.get(), 0, &header, sizeof(header));
        if (error) return readError(error);
        if (header.currOffset > header.dataSize) return readError(EBADMSG);
        const Area area{fd.get(), header.currOffset};
        uint32_t entry = 0;
        error = findEntry(area, header.firstNode, &entry, deadline);
        Selection result{kOhDefaultSeccompMode, "unset"};
        if (error) result = readError(error);
        else if (entry != 0) result = readEntry(area, entry);

        // Re-read the workspace generation as well: an insertion can change a
        // trie link between reads. Retry a racing writer, including a busy entry.
        decltype(header.commitId) generation;
        error = readAt(fd.get(), offsetof(ParamTrieHeader, commitId), &generation, sizeof(generation));
        if (error) return readError(error);
        if (generation == header.commitId && result.error != EAGAIN) return result;
        const timespec delay{0, 1000000};
        nanosleep(&delay, nullptr);
    } while (Clock::now() < deadline);
    return readError(ETIMEDOUT);
}

// Mirrors bionic's _set_seccomp_filter(APP). Each generated table ends in
// ALLOW. Its out-of-range jumps land on the *following* return instruction.
static std::vector<sock_filter> OhBuildAppLogFilter(const sock_filter* arm64, size_t n64,
                                                    const sock_filter* arm, size_t n32) {
    // From the secondary JEQ, skip the arch trap, load nr, table and LOG.
    constexpr size_t fixedInstructions = 8;
    if (n64 == 0 || n64 > UINT8_MAX - 3 || n32 == 0 ||
        n32 > BPF_MAXINSNS - fixedInstructions - n64) return {};
    std::vector<sock_filter> program = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, arch)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_AARCH64, 2, 0),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_ARM, static_cast<uint8_t>(n64 + 3), 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP),
    };
    program.reserve(fixedInstructions + n64 + n32);
    auto appendTable = [&](const sock_filter* table, size_t count) {
        program.push_back(BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, nr)));
        program.insert(program.end(), table, table + count);
        program.push_back(BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_LOG));
    };
    appendTable(arm64, n64);
    appendTable(arm, n32);
    return program;
}

}  // namespace

OhSeccompMode OhReadSeccompMode() {
    const Selection selected = selectMode();  // closes parameter fd before logging
    const char* mode = "off";
    if (selected.mode == OhSeccompMode::Log) mode = "log";
    if (selected.mode == OhSeccompMode::Enforce) mode = "enforce";
    char line[128];
    const int len = snprintf(line, sizeof(line), "zygote seccomp mode=%s reason=%s errno=%d\n",
                             mode, selected.reason, selected.error);
    // Pre-fork: appspawn.te grants dev_kmsg_file open/write. Do not initialize
    // liblog/hilog here. The already-open stderr is the fallback diagnostic sink.
    android::base::unique_fd log(open("/dev/kmsg", O_WRONLY | O_CLOEXEC | O_NONBLOCK));
    if (log.get() < 0 || TEMP_FAILURE_RETRY(write(log.get(), line, len)) != len) {
        (void)TEMP_FAILURE_RETRY(write(STDERR_FILENO, line, len));
    }
    return selected.mode;
}

void OhSetAppSeccompFilterLog() {
    auto program = OhBuildAppLogFilter(arm64_app_filter, arm64_app_filter_size,
                                       arm_app_filter, arm_app_filter_size);
    if (program.empty()) {
        ALOGE("seccomp log: app table exceeds cBPF bounds or is empty");
        return;
    }
    sock_fprog filter = {static_cast<unsigned short>(program.size()), program.data()};
    if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &filter, 0UL, 0UL) == -1) {
        ALOGE("seccomp log: PR_SET_SECCOMP failed: %s", strerror(errno));
    }
}

}  // namespace android::zygote_oh
