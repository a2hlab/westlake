#ifndef ADAPTER_D2_PEER_CREDENTIALS_H
#define ADAPTER_D2_PEER_CREDENTIALS_H

#include <sys/types.h>

namespace adapter::d2 {

struct PeerCredentials {
    uid_t uid;
    gid_t gid;
    pid_t pid;
};

inline bool MatchesFrameSender(const PeerCredentials& sender, const PeerCredentials& peer)
{
    return sender.pid > 0 && sender.pid == peer.pid
            && sender.uid == peer.uid && sender.gid == peer.gid;
}

// fd must be an established Unix-domain connection. On failure credentials are unchanged.
bool ReadPeerCredentials(int fd, PeerCredentials& credentials);

} // namespace adapter::d2

#endif
