#include "d2_peer_credentials.h"

#include <cerrno>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

namespace adapter::d2 {

bool ReadPeerCredentials(int fd, PeerCredentials& credentials)
{
    sockaddr_storage remote{};
    socklen_t remoteSize = sizeof(remote);
    if (getpeername(fd, reinterpret_cast<sockaddr*>(&remote), &remoteSize) != 0) {
        return false;
    }
    if (remote.ss_family != AF_UNIX) {
        errno = EAFNOSUPPORT;
        return false;
    }

    PeerCredentials peer{};
#if defined(__linux__)
    ucred value{};
    socklen_t length = sizeof(value);
    if (getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &value, &length) != 0) {
        return false;
    }
    if (length != sizeof(value)) {
        errno = EPROTO;
        return false;
    }
    peer = {value.uid, value.gid, value.pid};
#elif defined(__APPLE__)
    if (getpeereid(fd, &peer.uid, &peer.gid) != 0) {
        return false;
    }
    socklen_t length = sizeof(peer.pid);
    if (getsockopt(fd, SOL_LOCAL, LOCAL_PEERPID, &peer.pid, &length) != 0) {
        return false;
    }
    if (length != sizeof(peer.pid)) {
        errno = EPROTO;
        return false;
    }
#else
    errno = ENOTSUP;
    return false;
#endif
    if (peer.pid <= 0 || peer.uid == static_cast<uid_t>(-1)
            || peer.gid == static_cast<gid_t>(-1)) {
        errno = EPROTO;
        return false;
    }
    credentials = peer;
    return true;
}

} // namespace adapter::d2
