#pragma once

#include <cerrno>
#include <fcntl.h>
#include <string>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

namespace oh_page {

inline constexpr char kLeaseName[] = ".nh_page_lease";

inline std::string Generation(const struct stat& st)
{
    return std::to_string(st.st_dev) + "." + std::to_string(st.st_ino) + "."
        + std::to_string(st.st_size) + "." + std::to_string(st.st_ctim.tv_sec) + "."
        + std::to_string(st.st_ctim.tv_nsec);
}

// The caller owns the returned descriptor. A negative errno is a failed
// acquisition. On a reader, the expected identity is from the pinned APK.
inline int OpenLease(const char* path, int how, const std::string& expected = {})
{
    const int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return -errno;
    if (flock(fd, how | LOCK_NB) != 0) {
        const int error = errno;
        close(fd);
        return -error;
    }
    struct stat opened {}, named {};
    if (fstat(fd, &opened) != 0 || !S_ISREG(opened.st_mode) || opened.st_nlink != 1
        || lstat(path, &named) != 0 || !S_ISREG(named.st_mode) || Generation(opened) != Generation(named)
        || (!expected.empty() && expected != Generation(opened))) {
        close(fd);
        return -ESTALE;
    }
    return fd;
}

inline bool MatchesCode(int leaseFd, const char* apk, const std::string& expected)
{
    struct stat lease {}, code {};
    return fstat(leaseFd, &lease) == 0 && lstat(apk, &code) == 0 && S_ISREG(code.st_mode)
        && Generation(lease) + "/" + Generation(code) == expected;
}

}  // namespace oh_page
