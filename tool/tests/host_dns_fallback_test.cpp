// Host fixture for OH_SyncBionicDnsFromOH's source choice (T86 F1): the
// production sync / fallback functions and netsys_dns_source.h, against a fake
// NetConnService and a fake netsys dnsproxyd on a real AF_UNIX socket.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdarg>
#include <memory>
#include <mutex>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

#include <pthread.h>
#include <sys/stat.h>

static std::string g_socketPath;
#define OH_NETSYS_DNS_SOCKET_PATH g_socketPath.c_str()
#include "netsys_dns_source.h"
#include "dns_server_filter.h"

using Strings = std::vector<std::string>;

static void Check(bool condition, const char* name)
{
    if (!condition) {
        std::fprintf(stderr, "FAIL %s\n", name);
        std::exit(1);
    }
}

// ---- fake OH NetManager types and client ---------------------------------
static std::atomic<int> g_defaultNetCalls{0};
static std::atomic<bool> g_lateNetwork{false};  // the refresh scenario's default network comes up after start
static void (*g_propertiesHook)() = nullptr;     // runs inside GetConnectionProperties (a callback mid-fetch)
static void (*g_defaultNetHook)() = nullptr;     // runs inside GetDefaultNet (a callback right after the decision)
namespace OHOS::NetManagerStandard {
constexpr int32_t NETMANAGER_SUCCESS = 0;
constexpr int32_t NETMANAGER_ERR_PERMISSION_DENIED = 201;
struct INetAddr {
    std::string address_;
};
struct NetLinkInfo {
    std::vector<INetAddr> dnsList_;
    std::string domain_;
};
struct NetHandle {
    int32_t netId = 0;
    int32_t GetNetId() const { return netId; }
};
struct FakeClient {
    int32_t defaultRc = NETMANAGER_SUCCESS;
    int32_t propertiesRc = NETMANAGER_SUCCESS;
    int32_t netId = 101;
    Strings dns = {"10.1.1.1", "10.1.1.2"};
    int32_t GetDefaultNet(NetHandle& handle)
    {
        ++g_defaultNetCalls;
        handle.netId = netId;
        if (g_lateNetwork.load() && g_defaultNetHook != nullptr) {
            auto hook = g_defaultNetHook;
            g_defaultNetHook = nullptr;
            hook();
        }
        if (g_lateNetwork.load()) {
            return NETMANAGER_SUCCESS;
        }
        return defaultRc;
    }
    int32_t GetConnectionProperties(const NetHandle& handle, NetLinkInfo& info)
    {
        if (handle.netId != netId) {
            return 2101013;  // as OH: a handle GetDefaultNet did not fill names no valid network
        }
        if (g_lateNetwork.load() && g_propertiesHook != nullptr) {
            auto hook = g_propertiesHook;
            g_propertiesHook = nullptr;
            hook();
        }
        for (const auto& address : dns) {
            info.dnsList_.push_back({address});
        }
        info.domain_ = "netconn.test";
        return g_lateNetwork.load() ? NETMANAGER_SUCCESS : propertiesRc;
    }
};
}  // namespace OHOS::NetManagerStandard

using OHOS::NetManagerStandard::INetAddr;
using OHOS::NetManagerStandard::NetHandle;
using OHOS::NetManagerStandard::NetLinkInfo;

static OHOS::NetManagerStandard::FakeClient g_client;
static OHOS::NetManagerStandard::FakeClient& Client()
{
    return g_client;
}

struct Injection {
    Strings servers;
    std::string domain;
    int ohNetId;
    bool written;
};
static std::mutex g_mutex;  // the refresher thread injects and logs too
static std::vector<Injection> g_injections;  // every attempt, written or not
static Strings g_events;                      // resolver effects in order: W0:<list>, WN:<netid>, F0, D0
static std::atomic<int> g_failWrites{0};      // the next N Bionic writes fail
static bool RecordWrite(Injection call, int ohNetId)
{
    if (std::none_of(call.servers.begin(), call.servers.end(), oh_adapter::IsNumericDnsServer)) {
        call.written = false;  // as the real filter: nothing usable, nothing written
    } else if (g_failWrites.load() > 0) {
        --g_failWrites;
        call.written = false;
    }
    std::lock_guard<std::mutex> lock(g_mutex);
    g_injections.push_back(call);
    if (call.written) {
        std::string list;
        for (const auto& address : call.servers) {
            list += (list.empty() ? "" : ",") + address;
        }
        g_events.push_back("W0:" + list);
        if (ohNetId > 0) {
            g_events.push_back("WN:" + std::to_string(ohNetId));
        }
    }
    return call.written;
}
static bool InjectDnsToBionic(const NetLinkInfo& info, int ohNetId = -1)  // NetConnService path: filters
{
    Injection call{{}, info.domain_, ohNetId, true};
    for (const auto& dns : info.dnsList_) {
        call.servers.push_back(dns.address_);
    }
    return RecordWrite(call, ohNetId);
}
static bool WriteDnsToBionic(const Strings& kept, const std::string& domains, int ohNetId)  // writes as given
{
    return RecordWrite(Injection{kept, domains, ohNetId, true}, ohNetId);
}
static std::atomic<int> g_cacheDeletes{0};
static std::atomic<int> g_cacheFlushes{0};
static void FakeDeleteCache(unsigned netid)
{
    if (netid == 0) {
        ++g_cacheDeletes;
        std::lock_guard<std::mutex> lock(g_mutex);
        g_events.push_back("D0");
    }
}
static void FakeFlushCache(unsigned netid)
{
    if (netid == 0) {
        ++g_cacheFlushes;
        std::lock_guard<std::mutex> lock(g_mutex);
        g_events.push_back("F0");
    }
}
static bool HasUsableDnsScope(const std::string& address)  // the real one is tested by host_dns_inject_test
{
    return address.find('%') == std::string::npos;
}
static void* FakeDlsym(const char* symbol)
{
    if (std::strcmp(symbol, "_resolv_delete_cache_for_net") == 0) {
        return reinterpret_cast<void*>(&FakeDeleteCache);
    }
    if (std::strcmp(symbol, "_resolv_flush_cache_for_net") == 0) {
        return reinterpret_cast<void*>(&FakeFlushCache);
    }
    return nullptr;
}
#define dlsym(handle, symbol) FakeDlsym(symbol)
static int FailingPthreadCreate(pthread_t*, const pthread_attr_t*, void* (*)(void*), void*)
{
    return EAGAIN;  // the process task limit
}

static Strings g_logs;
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
    std::lock_guard<std::mutex> lock(g_mutex);
    g_logs.push_back(std::string(level) + message);
}
#define LOGI(...) Log("I ", __VA_ARGS__)
#define LOGW(...) Log("W ", __VA_ARGS__)
#define LOGE(...) Log("E ", __VA_ARGS__)

// Declared before the slice in production (with the properties callback that calls it).
namespace {
constexpr uint64_t kAnyGeneration = UINT64_MAX;
bool SeedFromNetConnServiceList(const NetLinkInfo& info, int ohNetId, uint64_t expectGeneration = kAnyGeneration);
}  // namespace

#include "sync_dns.inc"

// ---- fake netsys dnsproxyd ------------------------------------------------
#ifdef MSG_NOSIGNAL
constexpr int kNoSignal = MSG_NOSIGNAL;
#else
constexpr int kNoSignal = 0;
#endif
enum class Reply { Servers, ConfigError, Empty, Short, Silent, Trickle };
struct FakeNetsys {
    Reply reply = Reply::Servers;
    std::vector<std::string> slots;  // written into nameservers[i]; "" leaves a slot empty
    std::vector<std::pair<Reply, std::vector<std::string>>> script;  // per connection; the last entry repeats
    bool unterminated = false;       // fill slot 0 with all 51 bytes, no NUL
    std::atomic<int> connections{0};
    std::mutex connMutex;
    std::condition_variable connCv;
    oh_adapter::NetsysRequestInfo request{};
    int listener = -1;
    std::thread thread;

    void Start()
    {
        unlink(g_socketPath.c_str());
        listener = socket(AF_UNIX, SOCK_STREAM, 0);
        sockaddr_un address{};
        address.sun_family = AF_UNIX;
        std::strncpy(address.sun_path, g_socketPath.c_str(), sizeof(address.sun_path) - 1);
        Check(bind(listener, reinterpret_cast<sockaddr*>(&address), sizeof(address)) == 0, "fixture bind");
        Check(listen(listener, 4) == 0, "fixture listen");
        thread = std::thread([this] { Serve(); });
    }
    void Serve()
    {
        for (;;) {
            const int fd = accept(listener, nullptr, nullptr);
            if (fd < 0) {
                return;  // Stop() closed the listener
            }
            int i = 0;
            {
                std::lock_guard<std::mutex> lock(connMutex);
                i = connections++;
            }
            connCv.notify_all();
            if (!script.empty()) {
                const auto& step = script[std::min<size_t>(i, script.size() - 1)];
                reply = step.first;
                slots = step.second;
            }
            Answer(fd);
        }
    }
    void Answer(int fd)
    {
        // The client may give up first (no reply, trickle): writes to it must not SIGPIPE the fixture.
#ifdef SO_NOSIGPIPE
        const int one = 1;
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif
        size_t got = 0;
        char* in = reinterpret_cast<char*>(&request);
        while (got < sizeof(request)) {
            const ssize_t n = recv(fd, in + got, sizeof(request) - got, 0);
            if (n <= 0) {
                break;
            }
            got += static_cast<size_t>(n);
        }
        oh_adapter::NetsysResolvConfig config{};
        if (reply == Reply::ConfigError) {
            config.error = -ENOENT;  // ProcGetConfigCommand: GetResolverConfig status < 0
        }
        for (size_t i = 0; i < slots.size() && i < oh_adapter::kNetsysMaxServers; ++i) {
            std::strncpy(config.nameservers[i], slots[i].c_str(), oh_adapter::kNetsysServerLength);
        }
        if (unterminated) {
            std::memset(config.nameservers[0], '9', sizeof(config.nameservers[0]));
        }
        const char* out = reinterpret_cast<const char*>(&config);
        if (reply == Reply::Silent) {
            usleep(3000 * 1000);  // well past kNetsysTimeoutMs; the client must give up first
        } else if (reply == Reply::Trickle) {
            for (int i = 0; i < 10; ++i) {  // one byte per 300 ms: each wait alone is short
                send(fd, out + i, 1, kNoSignal);
                usleep(300 * 1000);
            }
            usleep(2000 * 1000);
        } else {
            const size_t length = reply == Reply::Short ? 100 : sizeof(config);
            send(fd, out, length, kNoSignal);
        }
        close(fd);
    }
    bool WaitConnections(int target, std::chrono::milliseconds timeout)
    {
        std::unique_lock<std::mutex> lock(connMutex);
        return connCv.wait_for(lock, timeout, [&] { return connections.load() >= target; });
    }
    void Stop()
    {
        shutdown(listener, SHUT_RDWR);
        close(listener);
        if (thread.joinable()) {
            thread.join();
        }
        unlink(g_socketPath.c_str());
    }
};

static bool Logged(const char* level, const char* text)
{
    std::lock_guard<std::mutex> lock(g_mutex);
    return std::any_of(g_logs.begin(), g_logs.end(), [&](const std::string& line) {
        return line.compare(0, 2, level) == 0 && line.find(text) != std::string::npos;
    });
}

static void Reset(int32_t defaultRc, int32_t propertiesRc)
{
    g_client = {};
    g_client.defaultRc = defaultRc;
    g_client.propertiesRc = propertiesRc;
    g_injections.clear();
    g_logs.clear();
    g_events.clear();
    g_netsysInstalled.clear();
    g_netConnSeeded = false;
    g_netConnGeneration = 0;
}

// Runs one sync against a fake netsys configured by |setup|; returns its connection count.
static long g_syncMs;  // how long OH_SyncBionicDnsFromOH itself took
template <typename Setup>
static int SyncWithNetsys(Setup setup, oh_adapter::NetsysRequestInfo* seen = nullptr)
{
    FakeNetsys netsys;
    netsys.slots = {"192.0.2.53", "2001:db8::53"};
    setup(netsys);
    netsys.Start();
    const auto begin = std::chrono::steady_clock::now();
    OH_SyncBionicDnsFromOH();
    g_syncMs = static_cast<long>(std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - begin).count());
    netsys.Stop();
    if (seen != nullptr) {
        *seen = netsys.request;
    }
    return netsys.connections.load();
}

static Strings Injected(size_t i)
{
    std::lock_guard<std::mutex> lock(g_mutex);
    return i < g_injections.size() ? g_injections[i].servers : Strings{"<none>"};
}

static Strings Events()
{
    std::lock_guard<std::mutex> lock(g_mutex);
    return g_events;
}

static NetLinkInfo ListOf(const Strings& servers)
{
    NetLinkInfo info;
    for (const auto& address : servers) {
        info.dnsList_.push_back({address});
    }
    return info;
}

static size_t InjectionCount()
{
    std::lock_guard<std::mutex> lock(g_mutex);
    return g_injections.size();
}

// Built with OH_DNS_FALLBACK_REFRESH_MS=200; one scenario per process (one refresher per process).
static int RefreshScenario(const std::string& mode)
{
    const Strings a = {"192.0.2.53"}, b = {"198.51.100.53", "2001:db8::35"};
    FakeNetsys netsys;
    if (mode == "refresh-change") {  // 201: first read fails, then the list appears, stays, changes
        Reset(201, 0);
        netsys.script = {{Reply::Empty, {}}, {Reply::Servers, a}, {Reply::Servers, a}, {Reply::Servers, b}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        Check(InjectionCount() == 0 && Logged("E ", "dnsproxyd empty failed"), "refresh: first read fails, nothing yet");
        usleep(1500 * 1000);
        Check(InjectionCount() == 2 && Injected(0) == a && Injected(1) == b,
              "refresh: seeds when the list appears, again when it changes, not when unchanged");
        Check(Logged("W ", "netsys dnsproxyd list changed: 2 server(s)"), "refresh: change logged");
        Check(g_defaultNetCalls.load() == 1, "refresh: no NetConnService retry after a permission refusal");
        Check(Events() == Strings({"W0:192.0.2.53", "F0", "W0:198.51.100.53,2001:db8::35"}),
              "refresh: answers flushed before another list replaces a seeded one");
    } else if (mode == "refresh-backoff") {  // every read fails: 200, 400, 800 ms apart
        Reset(201, 0);
        netsys.script = {{Reply::Empty, {}}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        usleep(1700 * 1000);
        const int n = netsys.connections.load();
        Check(n >= 3 && n <= 5 && InjectionCount() == 0, "refresh: failed reads back off");
    } else if (mode == "refresh-permitted") {  // NetConnService answers: no refresher, netsys never asked
        Reset(0, 0);
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        usleep(1000 * 1000);
        Check(netsys.connections.load() == 0 && InjectionCount() == 1 && Injected(0) == Strings({"10.1.1.1", "10.1.1.2"}),
              "refresh: the permitted path never starts the refresher");
    } else if (mode == "refresh-late") {  // 2101013 at start; the default network comes up later
        Reset(0, 2101013);
        netsys.script = {{Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        usleep(300 * 1000);  // after the first round (200 ms): NetConnService retried, netsys unchanged
        g_lateNetwork.store(true);
        usleep(1000 * 1000);
        Check(Events() == Strings({"W0:192.0.2.53", "F0", "W0:10.1.1.1,10.1.1.2", "WN:101"}) &&
                  Logged("W ", "NetConnService answered after start (netid 101)"),
              "refresh: a late default network is seeded through NetConnService, answers flushed first");
        Check(netsys.connections.load() == 2, "refresh: stops after NetConnService answered");
    } else if (mode == "refresh-late-empty") {  // NetConnService answers with no usable server: keep refreshing
        Reset(0, 2101013);
        g_client.dns = {"*"};
        netsys.script = {{Reply::Empty, {}}, {Reply::Empty, {}}, {Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        usleep(300 * 1000);
        g_lateNetwork.store(true);
        usleep(1700 * 1000);
        bool wroteA = false;
        {
            std::lock_guard<std::mutex> lock(g_mutex);
            for (const auto& call : g_injections) {
                wroteA = wroteA || (call.servers == a && call.written);
            }
        }
        // each round retries NetConnService (its "*" list writes nothing), then reads netsys
        const Strings events = Events();
        Check(std::count(events.begin(), events.end(), "F0") == 0, "refresh: an unusable NetConnService list flushes nothing");
        Check(!Logged("W ", "NetConnService answered after start") && wroteA && netsys.connections.load() >= 4,
              "refresh: a NetConnService answer that writes nothing does not stop the refresh");
    } else if (mode == "refresh-callback") {  // a properties callback seeded Bionic: the refresher stops
        Reset(201, 0);
        netsys.script = {{Reply::Servers, a}, {Reply::Servers, b}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        SeedFromNetConnServiceList(ListOf({"203.0.113.53"}), 101);  // what NetConnectionPropertiesChange calls
        usleep(1000 * 1000);
        Check(Events() == Strings({"W0:192.0.2.53", "F0", "W0:203.0.113.53", "WN:101"}),
              "refresh: a callback hands over from netsys, answers flushed first");
        Check(netsys.connections.load() == 1, "refresh: stops once NetConnService seeded Bionic");
    } else if (mode == "refresh-stale") {  // a callback writes while the retry fetches: the retry's snapshot loses
        Reset(0, 2101013);
        netsys.script = {{Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        g_propertiesHook = [] { SeedFromNetConnServiceList(ListOf({"203.0.113.99"}), 102); };
        g_lateNetwork.store(true);
        usleep(1000 * 1000);
        Check(Events() == Strings({"W0:192.0.2.53", "F0", "W0:203.0.113.99", "WN:102"}),
              "refresh: a stale retry never overwrites a newer NetConnService write");
        Check(!Logged("W ", "NetConnService answered after start"), "refresh: success logged only for its own write");
    } else if (mode == "refresh-takeover") {  // a callback right after the retry decided: the retry writes nothing
        Reset(0, 2101013);
        netsys.script = {{Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        g_defaultNetHook = [] { SeedFromNetConnServiceList(ListOf({"203.0.113.77"}), 103); };
        g_lateNetwork.store(true);
        usleep(1000 * 1000);
        Check(Events() == Strings({"W0:192.0.2.53", "F0", "W0:203.0.113.77", "WN:103"}) &&
                  !Logged("W ", "NetConnService answered after start"),
              "refresh: a takeover after the retry's decision wins over the retry");
    } else if (mode == "refresh-exiting") {  // the process is exiting: the refresher stops calling NetConnService
        Reset(0, 2101013);
        netsys.script = {{Reply::Empty, {}}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        g_processExiting.store(true);
        usleep(1000 * 1000);
        Check(g_defaultNetCalls.load() == 1 && netsys.connections.load() == 1,
              "refresh: no NetConnService call or netsys read once the process is exiting");
    } else if (mode == "refresh-exiting-mid") {  // exit starts while the retry fetches: no write
        Reset(0, 2101013);
        netsys.script = {{Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        g_propertiesHook = [] { g_processExiting.store(true); };
        g_lateNetwork.store(true);
        usleep(1000 * 1000);
        Check(Events() == Strings({"W0:192.0.2.53"}), "refresh: a retry that sees the exit flag writes nothing");
    } else if (mode == "refresh-atexit") {  // a real exit: the production handler sets the flag before ours runs
        atexit([] {  // registered first, so it runs after the handler StartFallbackRefresh registers
            if (!g_processExiting.load()) {
                std::fprintf(stderr, "FAIL exit flag registered\n");
                _exit(1);
            }
            std::puts("PASS refresh-atexit");
            std::fflush(stdout);
        });
        Reset(201, 0);
        netsys.script = {{Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        netsys.Stop();
        std::exit(0);
    } else if (mode == "refresh-race") {  // NetConnService seeded before the fallback's write: the fallback skips
        Reset(201, 0);
        netsys.script = {{Reply::Servers, a}};
        netsys.Start();
        SeedFromNetConnServiceList(ListOf({"203.0.113.53"}), 101);
        OH_SyncBionicDnsFromOH();
        usleep(600 * 1000);
        Check(Events() == Strings({"W0:203.0.113.53", "WN:101"}), "refresh: the fallback never overwrites a NetConnService seed");
    } else if (mode == "refresh-star") {  // a later reply with nothing usable: no write, no flush
        Reset(201, 0);
        netsys.script = {{Reply::Servers, a}, {Reply::Servers, {"*"}}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        const bool reached = netsys.WaitConnections(4, std::chrono::milliseconds(10000));
        const int conns = netsys.connections.load();
        const Strings events = Events();
        auto failWithState = [&](const char* reason) {
            std::string joined;
            for (const auto& e : events) {
                joined += (joined.empty() ? "" : ",") + e;
            }
            std::fprintf(stderr, "FAIL %s (connections=%d events=[%s])\n", reason, conns, joined.c_str());
            std::exit(1);
        };
        if (!reached || conns < 4) {
            failWithState("refresh: an unusable reply kept refreshing (connections < 4)");
        }
        if (std::count(events.begin(), events.end(), "F0") != 0) {
            failWithState("refresh: an unusable reply neither flushes nor writes (unexpected flush)");
        }
        if (events != Strings({"W0:192.0.2.53"})) {
            failWithState("refresh: an unusable reply neither flushes nor writes (unexpected write)");
        }
    } else if (mode == "refresh-retry-initial") {  // the first Bionic write fails: the refresher writes again
        Reset(201, 0);
        netsys.script = {{Reply::Servers, a}};
        g_failWrites = 1;
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        usleep(1000 * 1000);
        Check(InjectionCount() == 2 && Injected(1) == a, "refresh: a failed first write is retried");
    } else if (mode == "refresh-retry-later") {  // a refresher write fails: retried on the next round
        Reset(201, 0);
        netsys.script = {{Reply::Empty, {}}, {Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        g_failWrites = 1;
        usleep(1000 * 1000);
        Check(InjectionCount() == 2 && Injected(0) == a && Injected(1) == a, "refresh: a failed refresher write is retried");
    } else if (mode == "refresh-enoent") {  // netsys loses its default network, then gets one again
        Reset(201, 0);
        netsys.script = {{Reply::Servers, a}, {Reply::ConfigError, {}}, {Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        usleep(1000 * 1000);
        Check(g_cacheDeletes.load() == 1 && Logged("W ", "netsys has no default network; netid 0 servers dropped"),
              "refresh: -ENOENT drops netid 0's servers");
        Check(InjectionCount() == 2 && Injected(1) == a, "refresh: the next default network is seeded again");
    } else if (mode == "refresh-nothread") {  // built with a failing pthread_create
        Reset(201, 0);
        netsys.script = {{Reply::Servers, a}};
        netsys.Start();
        OH_SyncBionicDnsFromOH();
        usleep(600 * 1000);
        Check(InjectionCount() == 1 && Injected(0) == a && netsys.connections.load() == 1 &&
                  Logged("E ", "fallback refresh not started: pthread_create rc="),
              "refresh: no thread keeps the first seed and says so");
    } else {
        Check(false, "unknown refresh scenario");
    }
    std::printf("PASS %s\n", mode.c_str());
    std::fflush(stdout);
    _exit(0);  // the refresher is detached and runs for the process's life
}

int main(int argc, char** argv)
{
    Check(argc == 3, "usage: test <socket path> main|refresh");
    g_socketPath = argv[1];
    if (std::string(argv[2]).rfind("refresh", 0) == 0) {
        return RefreshScenario(argv[2]);
    }
    constexpr int32_t kPermissionDenied = 201;    // NETMANAGER_ERR_PERMISSION_DENIED
    constexpr int32_t kInvalidNetwork = 2101013;  // NET_CONN_ERR_INVALID_NETWORK

    // 1. Permission present: NetConnService's list, its netid, netsys never asked.
    Reset(0, 0);
    int connections = SyncWithNetsys([](FakeNetsys&) {});
    Check(connections == 0, "permission present: netsys not contacted");
    Check(g_injections.size() == 1 && g_injections[0].servers == Strings({"10.1.1.1", "10.1.1.2"}) &&
              g_injections[0].domain == "netconn.test" && g_injections[0].ohNetId == 101,
          "permission present: NetConnService list injected with its netid");
    Check(Logged("I ", "source=NetConnService netid 101") && !Logged("W ", "source=netsys"),
          "permission present: one NetConnService source line");

    // 2. GetDefaultNet 201: netsys GET_CONFIG for netId 0 as this uid; its servers, netid 0 only.
    Reset(kPermissionDenied, 0);
    oh_adapter::NetsysRequestInfo request{};
    connections = SyncWithNetsys([](FakeNetsys& n) { n.slots = {"192.0.2.53", "", "2001:db8::53"}; }, &request);
    Check(connections == 1, "201: netsys contacted once");
    Check(request.command == 1u /* OH CommandType GET_CONFIG */ && request.netId == 0 &&
              request.uid == static_cast<uint32_t>(getuid()),
          "201: request is GET_CONFIG, netId 0, own uid");
    Check(g_injections.size() == 1 && g_injections[0].servers == Strings({"192.0.2.53", "2001:db8::53"}) &&
              g_injections[0].domain.empty() && g_injections[0].ohNetId == -1,
          "201: netsys servers injected for netid 0 only, empty slot skipped");
    Check(Logged("W ", "GetDefaultNet failed ret=201") &&
              Logged("W ", "source=netsys dnsproxyd (NetConnService ret=201): 2 server(s)"),
          "201: both lines logged");

    // 3. GetConnectionProperties fails (r11's 2101013): same fallback.
    Reset(0, kInvalidNetwork);
    connections = SyncWithNetsys([](FakeNetsys&) {});
    Check(connections == 1 && g_injections.size() == 1 &&
              g_injections[0].servers == Strings({"192.0.2.53", "2001:db8::53"}),
          "properties failure: netsys servers injected");
    Check(Logged("W ", "source=netsys dnsproxyd (NetConnService ret=2101013)"), "properties failure: source line");

    // 4. Both fail, each way netsys can fail: nothing injected, one error line naming the step.
    struct Failure {
        const char* name;
        Reply reply;
        std::vector<std::string> slots;
        const char* expect;
    };
    const Failure failures[] = {
        {"config error", Reply::ConfigError, {"192.0.2.53"}, "dnsproxyd config failed err=-2"},
        {"no servers", Reply::Empty, {"", ""}, "dnsproxyd empty failed err=0"},
        {"short reply", Reply::Short, {"192.0.2.53"}, "dnsproxyd recv failed"},
        {"no reply", Reply::Silent, {"192.0.2.53"}, "dnsproxyd recv failed"},
        {"trickled reply", Reply::Trickle, {"192.0.2.53"}, "dnsproxyd recv failed"},
    };
    for (const auto& failure : failures) {
        Reset(kPermissionDenied, 0);
        connections = SyncWithNetsys([&](FakeNetsys& n) {
            n.reply = failure.reply;
            n.slots = failure.slots;
        });
        std::string name = std::string("both fail (") + failure.name + ")";
        Check(connections == 1 && g_injections.empty(), (name + ": nothing injected").c_str());
        Check(Logged("E ", "no DNS servers for this process: NetConnService ret=201") &&
                  Logged("E ", failure.expect),
              (name + ": error line names the step").c_str());
        Check(g_syncMs < 1400, (name + ": returns within the netsys timeout").c_str());
    }
    Reset(kPermissionDenied, 0);
    unlink(g_socketPath.c_str());
    OH_SyncBionicDnsFromOH();
    Check(g_injections.empty() && Logged("E ", "dnsproxyd connect failed"), "both fail (no socket): connect step");

    // 5. A slot netsys did not terminate is read up to its 51 bytes, not into the next slot.
    {
        FakeNetsys netsys;
        netsys.slots = {"", "192.0.2.54"};
        netsys.unterminated = true;
        netsys.Start();
        const auto read = oh_adapter::ReadNetsysDnsServers(g_socketPath.c_str());
        netsys.Stop();
        Check(read.ok && read.servers.size() == 2 &&
                  read.servers[0] == std::string(oh_adapter::kNetsysServerLength + 1, '9') && read.servers[1] == "192.0.2.54",
              "unterminated slot bounded to its own 51 bytes");
    }

    // 6. A loopback-only list counts as no servers: netid 0 is not written.
    Check(oh_adapter::IsLoopbackDnsServer("127.0.0.1") && oh_adapter::IsLoopbackDnsServer("127.1.2.3") &&
              oh_adapter::IsLoopbackDnsServer("::1") && oh_adapter::IsLoopbackDnsServer("::ffff:127.0.0.53") &&
              !oh_adapter::IsLoopbackDnsServer("192.0.2.53") && !oh_adapter::IsLoopbackDnsServer("2001:db8::1") &&
              !oh_adapter::IsLoopbackDnsServer("*"),
          "loopback classification");
    Reset(kPermissionDenied, 0);
    SyncWithNetsys([](FakeNetsys& n) { n.slots = {"127.0.0.1", "::1"}; });
    Check(g_injections.empty() && Logged("W ", "no usable non-loopback server; netid 0 unchanged"),
          "loopback-only netsys list not written");
    Reset(kPermissionDenied, 0);
    SyncWithNetsys([](FakeNetsys& n) { n.slots = {"*", "192.0.2.53"}; });
    Check(g_events == Strings({"W0:192.0.2.53"}), "the filtered netsys list is what gets written");
    Reset(kPermissionDenied, 0);
    SyncWithNetsys([](FakeNetsys& n) { n.slots = {"127.0.0.1", "192.0.2.53"}; });
    Check(g_injections.size() == 1 && g_injections[0].servers == Strings({"127.0.0.1", "192.0.2.53"}),
          "a list with a remote server is written whole");

    std::puts("PASS");
    return 0;
}
