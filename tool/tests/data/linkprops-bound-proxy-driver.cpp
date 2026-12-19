#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <list>
#include <memory>

namespace OHOS {
template<typename T> using sptr = std::shared_ptr<T>;
namespace NetManagerStandard {
constexpr int NETMANAGER_SUCCESS = 0;
constexpr int NETMANAGER_ERR_PERMISSION_DENIED = 201;
}
}

struct NetHandle {
    int32_t GetNetId() const { return 43; }
};
struct HttpProxy { int port = 0; };
using jint = int32_t;
using jclass = void*;
using jmethodID = void*;
using jobjectArray = void*;

static jint bound = 43;
static int witness;
static int calls;
static int proxyResult;
static int packedPort;
static bool disconnectOnRead;
static bool rebindOnRead;
static bool connected = true;

struct JNIEnv {
    jclass FindClass(const char*) { return this; }
    jmethodID GetStaticMethodID(jclass, const char*, const char*) { return this; }
    jint CallStaticIntMethod(jclass, jmethodID) { return bound; }
    bool ExceptionCheck() { return false; }
    void DeleteLocalRef(jclass) {}
};

struct TestNetConnClient {
    int32_t GetAllNets(std::list<OHOS::sptr<NetHandle>>& nets)
    {
        if (witness == 0 && connected) nets.push_back(std::make_shared<NetHandle>());
        return witness;
    }
    int32_t GetDefaultHttpProxyForNetwork(int32_t netId, HttpProxy& proxy)
    {
        if (netId != 43) std::exit(2);
        ++calls;
        proxy.port = 8086;
        if (disconnectOnRead) connected = false;
        if (rebindOnRead) bound = 42;
        return proxyResult;
    }
};

static TestNetConnClient& Client()
{
    static TestNetConnClient client;
    return client;
}

static jobjectArray PackProxy(JNIEnv* env, const HttpProxy& proxy)
{
    packedPort = proxy.port;
    return env;
}

// PRODUCTION_GET_BOUND_HTTP_PROXY

static void require(bool passes, const char* name)
{
    if (passes) return;
    std::cerr << "AssertionError: " << name << '\n';
    std::exit(1);
}

int main()
{
    JNIEnv env;
    require(GetBoundHttpProxy_impl(&env, nullptr, 43) != nullptr && calls == 1, "native-bound-proxy");
    require(packedPort == 8086, "native-proxy-payload");
    require(GetBoundHttpProxy_impl(&env, nullptr, 42) == nullptr && calls == 1, "native-foreign-bind");
    witness = OHOS::NetManagerStandard::NETMANAGER_ERR_PERMISSION_DENIED;
    require(GetBoundHttpProxy_impl(&env, nullptr, 43) == nullptr && calls == 1, "native-no-network-authority");
    witness = -1;
    require(GetBoundHttpProxy_impl(&env, nullptr, 43) == nullptr && calls == 1, "native-network-read-failure");
    witness = 0;
    proxyResult = -1;
    require(GetBoundHttpProxy_impl(&env, nullptr, 43) == nullptr && calls == 2, "native-effective-read-failure");
    proxyResult = 0;
    disconnectOnRead = true;
    require(GetBoundHttpProxy_impl(&env, nullptr, 43) == nullptr && calls == 3, "native-disconnected-during-read");
    disconnectOnRead = false;
    connected = true;
    rebindOnRead = true;
    require(GetBoundHttpProxy_impl(&env, nullptr, 43) == nullptr && calls == 4, "native-rebound-during-read");
    std::cout << "PASS native bound proxy authority and failure cases\n";
}
