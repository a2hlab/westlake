#pragma once

#include <cerrno>
#include <fcntl.h>
#include <sys/socket.h>
#include <unistd.h>

namespace d2_accept_fault {

inline int accepted = -1;
inline bool injected = false;

inline int Accept(int listener, sockaddr* address, socklen_t* length)
{
    accepted = ::accept(listener, address, length);
    return accepted;
}

template <typename... Args>
int Fcntl(int fd, int command, Args... args)
{
    if (!injected && fd >= 0 && fd == accepted && command == F_SETFL) {
        injected = true;
        constexpr char marker[] = "INJECT accepted F_SETFL EINVAL\n";
        (void)write(STDERR_FILENO, marker, sizeof(marker) - 1);
        errno = EINVAL;
        return -1;
    }
    return ::fcntl(fd, command, args...);
}

} // namespace d2_accept_fault

#define accept(...) d2_accept_fault::Accept(__VA_ARGS__)
#define fcntl(...) d2_accept_fault::Fcntl(__VA_ARGS__)
