#ifndef ADAPTER_D2_PEER_CREDENTIALS_H
#define ADAPTER_D2_PEER_CREDENTIALS_H

#include <sys/types.h>

namespace adapter::d2 {

struct PeerCredentials {
    uid_t uid;
    gid_t gid;
    pid_t pid;
};

// fd must be an established Unix-domain connection. On failure credentials are unchanged.
bool ReadPeerCredentials(int fd, PeerCredentials& credentials);

} // namespace adapter::d2

#endif
