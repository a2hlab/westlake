#pragma once

#include <arpa/inet.h>
#include <string>
#include <vector>

#if defined(__BIONIC__) && __has_include(<resolv_params.h>)
#include <resolv_params.h>
#endif

namespace oh_adapter {

// bionic/libc/dns/include/resolv_params.h is private and absent from the NDK.
constexpr size_t kBionicMaxNs = 4;
#if defined(__BIONIC__) && __has_include(<resolv_params.h>)
static_assert(kBionicMaxNs == MAXNS, "DNS filter must match bionic's MAXNS");
#endif

// Scope names depend on the host's interface table. Supply their validation
// result with the literal so the filter itself depends only on its input.
struct DnsServerCandidate {
    std::string address;
    bool usableScope;
};

struct FilteredDnsServers {
    std::vector<std::string> kept;
    std::vector<std::string> dropped;
    std::vector<std::string> truncated;
};

inline bool IsNumericDnsServer(const std::string& address)
{
    if (address.find('\0') != std::string::npos) {
        return false;
    }
    in_addr v4{};
    if (inet_pton(AF_INET, address.c_str(), &v4) == 1) {
        return v4.s_addr != INADDR_ANY;
    }

    const auto zone = address.find('%');
    in6_addr v6{};
    return inet_pton(AF_INET6, address.substr(0, zone).c_str(), &v6) == 1 &&
           !IN6_IS_ADDR_UNSPECIFIED(&v6);
}

// 127.0.0.0/8, ::1 and ::ffff:127.0.0.0/104: a server only this host answers.
// Used by the netsys fallback, which never installs a loopback-only list.
inline bool IsLoopbackDnsServer(const std::string& address)
{
    in_addr v4{};
    if (inet_pton(AF_INET, address.c_str(), &v4) == 1) {
        return (ntohl(v4.s_addr) >> 24) == 127;
    }
    in6_addr v6{};
    if (inet_pton(AF_INET6, address.substr(0, address.find('%')).c_str(), &v6) != 1) {
        return false;
    }
    return IN6_IS_ADDR_LOOPBACK(&v6) || (IN6_IS_ADDR_V4MAPPED(&v6) && v6.s6_addr[12] == 127);
}

inline FilteredDnsServers FilterDnsForBionic(const std::vector<DnsServerCandidate>& candidates)
{
    FilteredDnsServers result;
    for (const auto& candidate : candidates) {
        if (!candidate.usableScope || !IsNumericDnsServer(candidate.address)) {
            result.dropped.push_back(candidate.address);
        } else if (result.kept.size() >= kBionicMaxNs) {
            result.truncated.push_back(candidate.address);
        } else {
            result.kept.push_back(candidate.address);
        }
    }
    return result;
}

}  // namespace oh_adapter
