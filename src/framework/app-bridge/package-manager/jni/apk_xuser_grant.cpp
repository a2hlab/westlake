#include "apk_xuser_grant.h"

#include <algorithm>
#include <array>
#include <cerrno>
#include <dirent.h>
#include <fcntl.h>
#include <iterator>
#include <memory>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>

#include <openssl/evp.h>

namespace oh_adapter {
namespace {

constexpr std::string_view kStreamRoot = "/data/service/el1/public/bms/bundle_manager_service/stream_install";
constexpr std::string_view kAcrossUsers = "android.permission.INTERACT_ACROSS_USERS";
constexpr std::string_view kAcrossUsersFull = "android.permission.INTERACT_ACROSS_USERS_FULL";

struct Pin {
    std::string_view split; // Empty means the base APK.
    std::string_view sha256;
    off_t size;
};

struct ApkSet {
    std::string_view package;
    const Pin* pins;
    size_t size;

    const Pin* end() const { return pins + size; }
};

#include "apk_xuser_pins.inc"

class Fd {
public:
    explicit Fd(int fd) : fd_(fd) {}
    ~Fd() { if (fd_ >= 0) close(fd_); }
    Fd(const Fd&) = delete;
    Fd& operator=(const Fd&) = delete;
    int get() const { return fd_; }
private:
    int fd_;
};

struct Measurement {
    std::array<char, 64> sha256;
    struct stat identity;
};

bool Owned(const struct stat& st)
{
    return st.st_uid == geteuid() && (st.st_mode & (S_IWGRP | S_IWOTH)) == 0;
}

bool SameFile(const struct stat& before, const struct stat& after)
{
    return before.st_dev == after.st_dev && before.st_ino == after.st_ino
        && before.st_mode == after.st_mode && before.st_uid == after.st_uid
        && before.st_nlink == after.st_nlink && before.st_size == after.st_size
        && before.st_mtim.tv_sec == after.st_mtim.tv_sec && before.st_mtim.tv_nsec == after.st_mtim.tv_nsec
        && before.st_ctim.tv_sec == after.st_ctim.tv_sec && before.st_ctim.tv_nsec == after.st_ctim.tv_nsec;
}

enum class DigestStatus { Measured, SizeMismatch, Unknown };

DigestStatus ReadDigest(int dir, const char* name, const ApkSet& set, Measurement& result)
{
    Fd fd(openat(dir, name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK));
    if (fd.get() < 0 || fstat(fd.get(), &result.identity) != 0
        || !S_ISREG(result.identity.st_mode) || result.identity.st_nlink != 1 || !Owned(result.identity)) {
        return DigestStatus::Unknown;
    }
    off_t size = result.identity.st_size;
    if (std::none_of(set.pins, set.end(), [size](const Pin& pin) { return pin.size == size; })) {
        return DigestStatus::SizeMismatch;
    }
    std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> digest(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    if (!digest || EVP_DigestInit_ex(digest.get(), EVP_sha256(), nullptr) != 1) {
        return DigestStatus::Unknown;
    }
    std::array<unsigned char, 64 * 1024> buffer;
    off_t measured = 0;
    while (true) {
        const ssize_t bytes = read(fd.get(), buffer.data(), buffer.size());
        if (bytes < 0 && errno == EINTR) continue;
        if (bytes < 0 || bytes > size - measured) return DigestStatus::Unknown;
        if (bytes == 0) break;
        if (EVP_DigestUpdate(digest.get(), buffer.data(), static_cast<size_t>(bytes)) != 1) return DigestStatus::Unknown;
        measured += bytes;
    }
    std::array<unsigned char, 32> bytes;
    unsigned count = 0;
    struct stat after;
    if (measured != size || EVP_DigestFinal_ex(digest.get(), bytes.data(), &count) != 1 || count != bytes.size()
        || fstat(fd.get(), &after) != 0 || !SameFile(result.identity, after)) {
        return DigestStatus::Unknown;
    }
    constexpr char hex[] = "0123456789abcdef";
    for (size_t i = 0; i < bytes.size(); ++i) {
        result.sha256[2 * i] = hex[bytes[i] >> 4];
        result.sha256[2 * i + 1] = hex[bytes[i] & 15];
    }
    return DigestStatus::Measured;
}

bool MatchDigest(const Measurement& measurement, const Pin& pin)
{
    return measurement.identity.st_size == pin.size
        && std::string_view(measurement.sha256.data(), measurement.sha256.size()) == pin.sha256;
}

// Extract the layout produced by BundleUtil::CreateInstallTempDir for the
// normal bm install stream. Other producer/layouts cannot authorize an ACL.
bool ParseStagingPath(std::string_view path, std::string& session, std::string& file)
{
    if (path.compare(0, kStreamRoot.size(), kStreamRoot) != 0
        || path.size() <= kStreamRoot.size() || path[kStreamRoot.size()] != '/') {
        return false;
    }
    path.remove_prefix(kStreamRoot.size() + 1);
    const size_t slash = path.find('/');
    if (slash == std::string_view::npos || slash == 0) return false;
    session = path.substr(0, slash);
    file = path.substr(slash + 1);
    return std::all_of(session.begin(), session.end(), [](char c) { return c >= '0' && c <= '9'; })
        && file.find('/') == std::string::npos && file.size() > 4 && file.compare(file.size() - 4, 4, ".apk") == 0;
}

using MeasuredPaths = std::vector<std::pair<std::string, struct stat>>;

bool SamePath(int dir, const char* path, const struct stat& identity)
{
    struct stat now;
    return fstatat(dir, path, &now, AT_SYMLINK_NOFOLLOW) == 0 && SameFile(identity, now);
}

// Look ahead in the stream directory before returning base permissions.
// Otherwise BMS can save the base JSON before it calls us for a bad split.
const char* CheckStagedSplits(int dir, const ApkSet& set, const std::string& base, MeasuredPaths& paths)
{
    const int scanFd = openat(dir, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (scanFd < 0) return "staging-enumeration-failed";
    DIR* entries = fdopendir(scanFd);
    if (!entries) {
        close(scanFd);
        return "staging-enumeration-failed";
    }
    std::unique_ptr<DIR, decltype(&closedir)> owned(entries, closedir);
    std::vector<const Pin*> seen;
    for (;;) {
        errno = 0;
        const dirent* entry = readdir(entries);
        if (!entry) {
            if (errno != 0) return "staging-enumeration-failed";
            break;
        }
        const std::string_view name(entry->d_name);
        if (name == base || name.size() <= 4 || name.substr(name.size() - 4) != ".apk") continue;
        if (seen.size() >= set.size - 1) return "unexpected-split-count";

        Measurement member;
        const auto status = ReadDigest(dir, entry->d_name, set, member);
        if (status == DigestStatus::Unknown) return "UNKNOWN-split-byte-evidence";
        if (status == DigestStatus::SizeMismatch) return "split-digest-not-pinned";
        auto pin = std::find_if(set.pins + 1, set.end(), [&](const Pin& p) { return MatchDigest(member, p); });
        if (pin == set.end()) return "split-digest-not-pinned";
        if (std::find(seen.begin(), seen.end(), pin) != seen.end()) return "duplicate-split";
        seen.push_back(pin);
        paths.emplace_back(name, member.identity);
    }
    return seen.size() == set.size - 1 ? nullptr : "missing-pinned-split";
}

} // namespace

ApkXuserDecision CheckApkXuserGrant(const std::string& path, const std::string& package,
    const std::string& split, const std::vector<std::string>& declarations)
{
    const bool declaredCrossUsers = std::any_of(declarations.begin(), declarations.end(),
        [](const std::string& declared) { return declared == kAcrossUsers || declared == kAcrossUsersFull; });
    auto set = std::find_if(std::begin(kSets), std::end(kSets), [&](const ApkSet& entry) {
        return entry.package == package;
    });
    if (set == std::end(kSets)) return {false, declaredCrossUsers ? "package-not-pinned" : nullptr};

    const bool base = split.empty();
    if (base && !declaredCrossUsers) return {false, "permission-not-declared"};

    std::string session, file;
    if (!ParseStagingPath(path, session, file)) return {false, "unproven-stream-staging-path"};
    Fd root(open(kStreamRoot.data(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW));
    Fd dir(root.get() < 0 ? -1 : openat(root.get(), session.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW));
    struct stat rootIdentity, dirIdentity;
    if (dir.get() < 0 || fstat(root.get(), &rootIdentity) != 0 || !Owned(rootIdentity)
        || fstat(dir.get(), &dirIdentity) != 0 || !Owned(dirIdentity)) {
        return {false, "unproven-stream-staging-owner"};
    }

    Measurement current;
    auto expected = std::find_if(set->pins, set->end(), [&](const Pin& pin) { return pin.split == split; });
    const char* notPinned = base ? "base-digest-not-pinned" : "split-digest-not-pinned";
    if (expected == set->end()) return {false, notPinned};
    const auto status = ReadDigest(dir.get(), file.c_str(), *set, current);
    if (status == DigestStatus::Unknown) {
        return {false, base ? "UNKNOWN-base-byte-evidence" : "UNKNOWN-split-byte-evidence"};
    }
    if (status == DigestStatus::SizeMismatch || !MatchDigest(current, *expected)) return {false, notPinned};
    MeasuredPaths paths{{file, current.identity}};
    if (base) {
        if (const char* reason = CheckStagedSplits(dir.get(), *set, file, paths)) return {false, reason};
    }
    if (!SamePath(root.get(), session.c_str(), dirIdentity)
        || std::any_of(paths.begin(), paths.end(), [&](const auto& member) {
            return !SamePath(dir.get(), member.first.c_str(), member.second);
        })) {
        return {false, "stream-staging-changed"};
    }
    return {base, nullptr};
}

} // namespace oh_adapter
