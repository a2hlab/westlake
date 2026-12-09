#include "apk_page_process.h"
#ifdef OH_ADAPTER_APK_READ_VIEWS
#include "apk_read_view.h"
#endif
#include "../../../zygote-x/native/oh_page_apk_generation.h"

#include <array>
#include <cerrno>
#include <memory>
#include <string>
#include <fcntl.h>
#include <openssl/evp.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
constexpr off_t kGsaSize = 299762710;
// SDK apksigner verified V3 and V3.1 on this exact APK, version 301834466.
constexpr char kGsaSha256[] = "a8d69ccc6ed38619c78d6337241c59b7c026350c897aeed6c5f1f71d410d371e";

class ScopedReadFd {
public:
    explicit ScopedReadFd(const char* path) : fd_(open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)) {}
    ~ScopedReadFd() { if (fd_ >= 0) close(fd_); }
    ScopedReadFd(const ScopedReadFd&) = delete;
    ScopedReadFd& operator=(const ScopedReadFd&) = delete;
    int get() const { return fd_; }
private:
    int fd_;
};

bool SameApk(const struct stat& a, const struct stat& b)
{
    return a.st_dev == b.st_dev && a.st_ino == b.st_ino && a.st_size == b.st_size
        && a.st_mode == b.st_mode && a.st_nlink == b.st_nlink && a.st_uid == b.st_uid
        && a.st_mtim.tv_sec == b.st_mtim.tv_sec && a.st_mtim.tv_nsec == b.st_mtim.tv_nsec
        && a.st_ctim.tv_sec == b.st_ctim.tv_sec && a.st_ctim.tv_nsec == b.st_ctim.tv_nsec;
}

int CheckPinnedDigest(int fd)
{
    auto ctx = std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)>(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    if (!ctx || EVP_DigestInit_ex(ctx.get(), EVP_sha256(), nullptr) != 1) return oh_adapter::kPageApkUnproven;
    std::array<unsigned char, 64 * 1024> buffer;
    off_t total = 0;
    while (true) {
        const ssize_t got = pread(fd, buffer.data(), buffer.size(), total);
        if (got < 0 && errno == EINTR) continue;
        if (got < 0 || got > kGsaSize - total) return oh_adapter::kPageApkUnproven;
        if (got == 0) break;
        if (EVP_DigestUpdate(ctx.get(), buffer.data(), static_cast<size_t>(got)) != 1) return oh_adapter::kPageApkUnproven;
        total += got;
    }
    std::array<unsigned char, 32> digest;
    unsigned len = 0;
    if (total != kGsaSize || EVP_DigestFinal_ex(ctx.get(), digest.data(), &len) != 1 ||
        len != digest.size()) return oh_adapter::kPageApkUnproven;
    constexpr char kHex[] = "0123456789abcdef";
    for (size_t i = 0; i < digest.size(); ++i) {
        if (kHex[digest[i] >> 4] != kGsaSha256[2 * i] || kHex[digest[i] & 15] != kGsaSha256[2 * i + 1]) {
            return oh_adapter::kPageApkNotAdmitted;
        }
    }
    return 0;
}

int ProbePageFd(int fd, struct stat& after)
{
    struct stat before {};
    if (fd < 0 || fstat(fd, &before) != 0 || !S_ISREG(before.st_mode) ||
        before.st_nlink != 1 || (before.st_mode & (S_IWGRP | S_IWOTH))) {
        return oh_adapter::kPageApkUnproven;
    }
    const int result = before.st_size == kGsaSize ? CheckPinnedDigest(fd) : oh_adapter::kPageApkNotAdmitted;
    if (fstat(fd, &after) != 0 || !SameApk(before, after)) return oh_adapter::kPageApkUnproven;
    return result;
}
}

// Read the staged APK before BMS mutates the installed package. The deployed
// copy must still match the exact pin before BMS publishes PAGE metadata.
extern "C" int oh_adapter_probe_page_apk(const char* apkPath)
{
    if (!apkPath || !apkPath[0]) return oh_adapter::kPageApkUnproven;
    struct stat after {};
#ifdef OH_ADAPTER_APK_READ_VIEWS
    if (!oh_adapter::apkReadViews.empty()) {
        // BMS may only be able to read a Gallery APK through a brokered FD.
        // The current binding is authoritative while processing this request.
        const auto* view = oh_adapter::FindApkReadView(apkPath);
        if (view == nullptr || view->bytes != nullptr) return oh_adapter::kPageApkUnproven;
        return ProbePageFd(view->fd, after);
    }
#endif
    ScopedReadFd fd(apkPath);
    const int result = ProbePageFd(fd.get(), after);
    if (result == oh_adapter::kPageApkUnproven) return result;
    struct stat named {};
    if (lstat(apkPath, &named) != 0 || !SameApk(after, named)) {
        return oh_adapter::kPageApkUnproven;
    }
    return result;
}

// BMS calls this only on the installed APK under the bundle install mutex.
// The protected deployed file, rather than a second read of the staging
// pathname, supplies both the admitted bytes and the persisted PAGE metadata.
extern "C" int oh_adapter_install_apk_page_manifest(const char* apkPath, int userId,
    char* outJsonBuf, int outJsonBufSize, bool pageEnabled, uid_t expectedOwner)
{
    if (!pageEnabled) {
        return oh_adapter::BuildApkManifestJson(apkPath, apkPath, userId, outJsonBuf, outJsonBufSize, false);
    }
    using oh_adapter::kPageApkNotAdmitted;
    if (!apkPath || !apkPath[0]) return oh_adapter::kPageApkUnproven;
    ScopedReadFd fd(apkPath);
    struct stat opened {};
    if (fd.get() < 0 || fstat(fd.get(), &opened) != 0 || !S_ISREG(opened.st_mode)
        || opened.st_uid != expectedOwner || opened.st_nlink != 1
        || (opened.st_mode & (S_IWGRP | S_IWOTH))) {
        return oh_adapter::kPageApkUnproven;
    }
    if (opened.st_size != kGsaSize) return kPageApkNotAdmitted;
    const int admission = CheckPinnedDigest(fd.get());
    if (admission != 0) return admission;
    const std::string path(apkPath);
    const auto slash = path.rfind('/');
    if (slash == std::string::npos) return oh_adapter::kPageApkUnproven;
    const auto marker = path.substr(0, slash + 1) + oh_page::kLeaseName;
    struct stat lease {};
    if (lstat(marker.c_str(), &lease) != 0 || !S_ISREG(lease.st_mode) || lease.st_size != 0
        || lease.st_uid != expectedOwner || lease.st_nlink != 1 || (lease.st_mode & (S_IWGRP | S_IWOTH))) {
        return oh_adapter::kPageApkUnproven;
    }
    const auto view = "/proc/self/fd/" + std::to_string(fd.get());
    const auto generation = oh_page::Generation(lease) + "/" + oh_page::Generation(opened);
    const int result = oh_adapter::BuildApkManifestJson(apkPath, view.c_str(), userId, outJsonBuf, outJsonBufSize, true,
        generation.c_str());
    struct stat committed {};
    if (lstat(apkPath, &committed) != 0 || !SameApk(opened, committed)
        || lstat(marker.c_str(), &committed) != 0 || !SameApk(lease, committed)) {
        return oh_adapter::kPageApkUnproven;
    }
    return result;
}

// The expected stamp identifies both objects in the previously published PAGE
// installation. Checking only the currently named marker could lock a replacement.
extern "C" int oh_adapter_lock_page_generation_for_replacement(
    const char* marker, const char* apk, const char* expected)
{
    if (!marker || !apk || !expected) return -EINVAL;
    const std::string generation(expected);
    const auto slash = generation.find('/');
    if (slash == std::string::npos || slash == 0 || slash + 1 == generation.size()) {
        return -EINVAL;
    }
    const int fd = oh_page::OpenLease(marker, LOCK_EX, generation.substr(0, slash));
    if (fd < 0) return fd;
    struct stat openedApk {};
    if (lstat(apk, &openedApk) != 0 || !S_ISREG(openedApk.st_mode) ||
        oh_page::Generation(openedApk) != generation.substr(slash + 1)) {
        close(fd);
        return -ESTALE;
    }
    return fd;
}
