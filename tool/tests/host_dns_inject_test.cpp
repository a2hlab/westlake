// Host fixture for the production filter and InjectDnsToBionic.
#include "dns_server_filter.h"
#include <algorithm>
#include <cstdarg>
#include <netdb.h>
#include <cstdio>
#include <cstdlib>

using Strings = std::vector<std::string>;

static void Check(bool condition, const char* name)
{
    if (!condition) {
        std::fprintf(stderr, "FAIL %s\n", name);
        std::exit(1);
    }
}

struct DnsEntry {
    std::string address_;
};
struct NetLinkInfo {
    std::vector<DnsEntry> dnsList_;
    std::string domain_;
};
struct Injection {
    unsigned netId;
    Strings servers;
    std::string domain;
};

static std::vector<Injection> calls;
static Strings logs;
static int defaultRc;
static int networkRc;

static int NumericHostRc(const std::string& address, int family)
{
    addrinfo hints{};
    hints.ai_family = family;
    hints.ai_socktype = SOCK_DGRAM;
    hints.ai_flags = AI_NUMERICHOST;
    addrinfo* result = nullptr;
    const int rc = getaddrinfo(address.c_str(), "53", &hints, &result);
    if (rc == 0) {
        freeaddrinfo(result);
    }
    return rc;
}

static void CheckResolverInput(const Strings& servers)
{
    Check(servers.size() <= oh_adapter::kBionicMaxNs, "resolver accepts at most four servers");
    for (const auto& address : servers) {
        const int rc = NumericHostRc(address, AF_UNSPEC);  // bionic res_cache.c
        if (rc != 0) {
            std::fprintf(stderr, "FAIL retained '%s' getaddrinfo(AI_NUMERICHOST) rc=%d\n", address.c_str(), rc);
            std::exit(1);
        }
    }
}

static int SetDns(unsigned netId, const char** servers, unsigned count, const char* domains, const void*)
{
    calls.push_back({netId, Strings(servers, servers + count), domains});
    CheckResolverInput(calls.back().servers);
    return netId == 0 ? defaultRc : networkRc;
}

static void Log(const char* level, const char* format, ...)
{
    std::string fmt(format);
    for (auto pos = fmt.find("{public}"); pos != std::string::npos; pos = fmt.find("{public}")) {
        fmt.erase(pos, 8);
    }
    char message[512];
    va_list args;
    va_start(args, format);
    std::vsnprintf(message, sizeof(message), fmt.c_str(), args);
    va_end(args);
    logs.push_back(std::string(level) + message);
}

#define LOGI(...) Log("I ", __VA_ARGS__)
#define LOGW(...) Log("W ", __VA_ARGS__)
#define LOGE(...) Log("E ", __VA_ARGS__)
#define dlsym(handle, symbol) (&SetDns)
#include "inject_dns.inc"

static void CheckFilter(const Strings& input, const Strings& kept, const Strings& dropped, const char* name,
                        const Strings& truncated = {})
{
    std::vector<oh_adapter::DnsServerCandidate> candidates;
    for (const auto& address : input) {
        candidates.push_back({address, HasUsableDnsScope(address)});
    }
    const auto result = oh_adapter::FilterDnsForBionic(candidates);
    CheckResolverInput(result.kept);
    Check(result.kept == kept && result.dropped == dropped && result.truncated == truncated, name);
}

static bool Logged(const char* level, const char* text)
{
    return std::any_of(logs.begin(), logs.end(), [&](const std::string& line) {
        return line.compare(0, 2, level) == 0 && line.find(text) != std::string::npos;
    });
}

int main()
{
    CheckFilter({"1.1.1.1", "*"}, {"1.1.1.1"}, {"*"}, "placeholder beside valid IPv4");
    CheckFilter({}, {}, {}, "empty list");
    CheckFilter({"0.0.0.0"}, {}, {"0.0.0.0"}, "unspecified IPv4");
    CheckFilter({"::"}, {}, {"::"}, "unspecified IPv6");
    const Strings invalid = {"", "*", "0:0:0:0:0:0:0:0", "dns.example",
                             "300.1.2.3", "::%1", "1.2.3.4%1",
                             std::string("1.1.1.1\0bad", 11)};
    CheckFilter(invalid, {}, invalid, "invalid literals");
    CheckFilter({"fe80::1%"}, {}, {"fe80::1%"}, "empty scope rejected");
    CheckFilter({"fe80::1%1"}, {"fe80::1%1"}, {}, "IPv6 zone preserved");
    // Scope validity is checked separately. Even with a malformed scope the
    // numeric component is fe80::1. Darwin also accepts some scoped inet_pton inputs.
    Check(oh_adapter::IsNumericDnsServer("fe80::1%1%2"), "inet_pton parses only the IPv6 component");
    unsigned scopeSkips = 0;
    for (const std::string address : {"fe80::1%1%2", "fe80::1%nosuchif0", "2001:db8::1%lo"}) {
        if (NumericHostRc(address, AF_INET6) == 0) {  // HasUsableDnsScope uses AF_INET6.
            ++scopeSkips;
            std::printf("SKIP scope rejection for %s (host libc accepts it)\n", address.c_str());
            CheckFilter({address}, {address}, {}, "locally accepted scope preserved");
        } else {
            CheckFilter({address}, {}, {address}, "locally rejected scope dropped");
        }
    }
#ifdef __linux__
    constexpr unsigned expectedScopeSkips = 0;
#else
    constexpr unsigned expectedScopeSkips = 2;
#endif
    std::printf("Scope rejection skips: %u (expected %u)\n", scopeSkips, expectedScopeSkips);
    Check(scopeSkips == expectedScopeSkips, "unexpected scope rejection skip count");
    CheckFilter({"*", "2001:db8::53", "", "9.9.9.9", "::1", "9.9.9.9", "*", "1.0.0.1"},
                {"2001:db8::53", "9.9.9.9", "::1", "9.9.9.9"}, {"*", "", "*"},
                "first four valid entries in order, including duplicates", {"1.0.0.1"});

    const bool none = InjectDnsToBionic({{{""}, {"*"}, {"::"}}, ""}, 31);
    Check(calls.empty() && Logged("W ", "nothing to inject"), "all invalid skips resolver with warning");
    Check(Logged("W ", "dropped 3") && Logged("W ", "''") && Logged("W ", "'*'") && Logged("W ", "'::'"),
          "dropped count and values at W");

    const NetLinkInfo mixed = {{{"1.1.1.1"}, {"*"}, {"2001:db8::53"}}, "example.test"};
    defaultRc = 22;
    networkRc = 7;
    logs.clear();
    const bool failed = InjectDnsToBionic(mixed, 31);
    Check(calls.size() == 2 && calls[0].netId == 0 && calls[1].netId == 31, "both netids attempted");
    for (const auto& call : calls) {
        Check(call.servers == Strings({"1.1.1.1", "2001:db8::53"}) && call.domain == mixed.domain_,
              "resolver receives filtered literals and original domain");
    }
    Check(Logged("W ", "(netid 0) rc=22") && Logged("W ", "(netid 31) rc=7"), "per-netid error at W");
    logs.clear();
    calls.clear();
    defaultRc = 0;
    const bool written = InjectDnsToBionic(mixed);
    Check(calls.size() == 1 && calls.front().netId == 0 && Logged("I ", "(netid 0) rc=0"),
          "unknown network seeds only default netid and logs success at I");
    Check(!none && !failed && written, "returns whether netid 0 was written");

    logs.clear();
    InjectDnsToBionic({{{"::1"}, {"::2"}, {"::3"}, {"::4"}, {"::5"}, {"*"}}, ""});
    Check(Logged("I ", "truncated server '::5'") && !Logged("W ", "'::5'") &&
          Logged("W ", "dropped 1") && Logged("W ", "dropped server '*'"), "overflow logged separately at I");
}
