#pragma once

// DNS servers from OH netsys, for a process that NetConnService refuses.
//
// OH_SyncBionicDnsFromOH reads the default network's DNS list through
// NetConnService, which requires ohos.permission.GET_NETWORK_INFO; an Android
// app gets that only by declaring ACCESS_NETWORK_STATE.  On Android, DNS needs
// INTERNET alone (netd resolves for the app), so an app without
// ACCESS_NETWORK_STATE resolved nothing here (T86, iLearn: GetDefaultNet 201).
// OH's own apps take their servers from netsys over the dnsproxyd socket with
// no such permission: libc's NetSysGetResolvConf
// (netmanager_base services/netmanagernative/src/netsys/netsys_client.c:176-264),
// answered by DnsResolvListenInternal::ProcGetConfigCommand
// (src/netsys/dnsresolv/dns_resolv_listen.cpp:180-227).  This is that client.

#include <cerrno>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

#include <fcntl.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#ifndef OH_NETSYS_DNS_SOCKET_PATH
#define OH_NETSYS_DNS_SOCKET_PATH "/dev/unix/socket/dnsproxyd"  // dns_config_client.h:32
#endif

namespace oh_adapter {

// Wire format, OH 7.0.0.39 services/netmanagernative/include/netsys/dns_config_client.h.
constexpr uint32_t kNetsysGetConfig = 1;     // CommandType GET_CONFIG (:70)
constexpr size_t kNetsysMaxServers = 5;      // MAX_SERVER_NUM (:29)
constexpr size_t kNetsysServerLength = 50;   // MAX_SERVER_LENGTH (:31)

struct NetsysRequestInfo {  // struct RequestInfo (:85-89)
    uint32_t uid;
    uint32_t command;
    uint32_t netId;
};

struct NetsysResolvConfig {  // struct ResolvConfig (:91-97)
    int32_t error;
    int32_t timeoutMs;
    uint32_t retryCount;
    uint32_t nonPublicNum;
    char nameservers[kNetsysMaxServers][kNetsysServerLength + 1];
};

static_assert(sizeof(NetsysRequestInfo) == 12, "RequestInfo is three uint32_t");
static_assert(offsetof(NetsysResolvConfig, nameservers) == 16, "ResolvConfig header is four 32-bit fields");
static_assert(sizeof(NetsysResolvConfig) == 272, "ResolvConfig: 16 + 5 * 51 bytes, padded to 4");

// netsys_client.c connects with a 1 s timeout (DEFAULT_CONNECT_TIMEOUT); the
// caller runs on the app's main thread during nativeInitialize, so the whole
// exchange (connect, send, receive) shares one 1 s deadline.
constexpr int kNetsysTimeoutMs = 1000;

struct NetsysDnsRead {
    bool ok = false;
    const char* stage = "";  // the step that failed: socket, connect, send, recv, config, empty
    int error = 0;           // errno, or ResolvConfig.error for stage "config"
    std::vector<std::string> servers;
};

inline const char* NetsysDnsSocketPath()
{
    return OH_NETSYS_DNS_SOCKET_PATH;
}

inline NetsysDnsRead NetsysDnsFail(const char* stage, int error)
{
    NetsysDnsRead result;
    result.stage = stage;
    result.error = error;
    return result;
}

// GET_CONFIG for netId 0, which netsys maps to its default network
// (DnsParamCache::GetResolverConfig, dns_param_cache.cpp).  Servers are
// returned as netsys sent them, empty slots skipped; the caller filters them.
inline NetsysDnsRead ReadNetsysDnsServers(const char* path, uint16_t netId = 0,
                                          int timeoutMs = kNetsysTimeoutMs)
{
    sockaddr_un address{};
    address.sun_family = AF_UNIX;
    if (std::strlen(path) >= sizeof(address.sun_path)) {
        return NetsysDnsFail("socket", ENAMETOOLONG);
    }
    std::strncpy(address.sun_path, path, sizeof(address.sun_path) - 1);

    const int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) {
        return NetsysDnsFail("socket", errno);
    }
    const auto fail = [fd](const char* stage, int error) {
        close(fd);
        return NetsysDnsFail(stage, error);
    };
    // Non-blocking, and every wait is a poll() against one deadline: a peer
    // that trickles bytes cannot stretch the exchange past timeoutMs.
    const int flags = fcntl(fd, F_GETFL);
    if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0 || fcntl(fd, F_SETFD, FD_CLOEXEC) < 0) {
        return fail("socket", errno);
    }
#ifdef SO_NOSIGPIPE
    const int one = 1;
    if (setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one)) < 0) {
        return fail("socket", errno);
    }
#endif
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(timeoutMs);
    const auto wait = [fd, deadline](short events) {  // 0 when ready, else an errno
        for (;;) {
            const auto left = std::chrono::duration_cast<std::chrono::milliseconds>(
                deadline - std::chrono::steady_clock::now()).count();
            if (left <= 0) {
                return ETIMEDOUT;
            }
            pollfd p{fd, events, 0};
            const int n = poll(&p, 1, static_cast<int>(left));
            if (n > 0) {
                return 0;
            }
            if (n == 0) {
                return ETIMEDOUT;
            }
            if (errno != EINTR) {
                return errno;
            }
        }
    };

    if (connect(fd, reinterpret_cast<const sockaddr*>(&address), sizeof(address)) < 0) {
        if (errno != EINPROGRESS && errno != EINTR) {
            return fail("connect", errno);  // incl. EAGAIN: netsys's backlog is full
        }
        int error = wait(POLLOUT);
        socklen_t length = sizeof(error);
        if (error == 0 && getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &length) < 0) {
            error = errno;
        }
        if (error != 0) {
            return fail("connect", error);
        }
    }

    const NetsysRequestInfo request{static_cast<uint32_t>(getuid()), kNetsysGetConfig, netId};
    const char* out = reinterpret_cast<const char*>(&request);
    size_t sent = 0;
    while (sent < sizeof(request)) {
#ifdef MSG_NOSIGNAL
        const ssize_t n = send(fd, out + sent, sizeof(request) - sent, MSG_NOSIGNAL);
#else
        const ssize_t n = send(fd, out + sent, sizeof(request) - sent, 0);
#endif
        if (n > 0) {
            sent += static_cast<size_t>(n);
            continue;
        }
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) {
            if (const int error = wait(POLLOUT)) {
                return fail("send", error);
            }
            continue;
        }
        return fail("send", n < 0 ? errno : EPIPE);
    }

    NetsysResolvConfig config{};
    char* in = reinterpret_cast<char*>(&config);
    size_t received = 0;
    while (received < sizeof(config)) {
        const ssize_t n = recv(fd, in + received, sizeof(config) - received, 0);
        if (n > 0) {
            received += static_cast<size_t>(n);
            continue;
        }
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) {
            if (const int error = wait(POLLIN)) {
                return fail("recv", error);
            }
            continue;
        }
        return fail("recv", n < 0 ? errno : ECONNRESET);  // 0: netsys closed before a whole reply
    }
    close(fd);

    if (config.error < 0) {
        return NetsysDnsFail("config", config.error);
    }
    NetsysDnsRead result;
    for (const auto& slot : config.nameservers) {
        const size_t length = strnlen(slot, sizeof(slot));  // netsys zero-fills, but do not trust it
        if (length > 0) {
            result.servers.emplace_back(slot, length);
        }
    }
    if (result.servers.empty()) {
        return NetsysDnsFail("empty", 0);
    }
    result.ok = true;
    return result;
}

}  // namespace oh_adapter
