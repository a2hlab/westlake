/*
 * oh_net_conn_client.cpp — adapter.connectivity native half.
 *
 * Bridges Android's IConnectivityManager (via ConnectivityManagerAdapter) to
 * OpenHarmony NetConnClient (netmanager_base inner_api, SA 1151):
 *
 *   forward   NetConnClient::GetInstance()->GetDefaultNet / GetAllNets /
 *             GetNetCapabilities / GetConnectionProperties /
 *             IsDefaultNetMetered / RegisterNetConnCallback /
 *             RequestNetConnection / UnregisterNetConnCallback /
 *             Get|SetGlobalHttpProxy / GetDefaultHttpProxy / BindSocket /
 *             Set|GetAppNet / SetAirplaneMode / FactoryResetNetwork /
 *             NetDetection
 *   reverse   AdapterNetConnCallback : NetConnCallbackStub  ->  static Java
 *             methods on ConnectivityManagerAdapter
 *
 * Registration follows the project convention (framework/core/jni/
 * oh_environment.cpp:122-155, adapter_bridge.cpp:308-346): short static
 * <Name>_impl functions in an anonymous namespace plus a JNINativeMethod
 * table handed to RegisterNatives from register_ConnectivityManagerAdapter().
 * The auto-dlsym alternative (Java_<pkg>_<Class>_<method> mangling) is not
 * used here -- it forces unwieldy 60-character symbol names and relies on the
 * class being reachable by the boot classloader at dlsym time.
 *
 * Design: doc/design/sub-service/ConnectivityManager_Adapter_design.html
 */

#include <jni.h>
#include <netdb.h>
#include <pthread.h>

#include <algorithm>
#include <atomic>
#include <cstdlib>
#include <cstdint>
#include <list>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "hilog/log.h"
#include "refbase.h"

#include "dns_server_filter.h"
#include "netsys_dns_source.h"
#include "net_conn_client.h"
#include "net_all_capabilities.h"
#include "net_handle.h"
#include "net_link_info.h"
#include "net_specifier.h"
#include "http_proxy.h"
#include "inet_addr.h"
#include "route.h"
#include "net_manager_constants.h"
#include "proxy/net_conn_callback_stub.h"
#include <dlfcn.h>

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_ConnJni"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
namespace {


using OHOS::NetManagerStandard::NetConnClient;
using OHOS::NetManagerStandard::NetHandle;
using OHOS::NetManagerStandard::NetAllCapabilities;
using OHOS::NetManagerStandard::NetLinkInfo;
using OHOS::NetManagerStandard::NetSpecifier;
using OHOS::NetManagerStandard::NetCap;
using OHOS::NetManagerStandard::NetBearType;
using OHOS::NetManagerStandard::HttpProxy;
using OHOS::NetManagerStandard::INetAddr;
using OHOS::NetManagerStandard::Route;
using OHOS::NetManagerStandard::NetConnCallbackStub;

constexpr const char* kAdapterClass = "adapter/connectivity/ConnectivityManagerAdapter";

// ---------------------------------------------------------------------------
// JavaVM + cached callback method IDs
// ---------------------------------------------------------------------------
JavaVM* g_vm = nullptr;
jclass  g_adapterClass = nullptr;          // global ref
jmethodID g_mAvailable = nullptr;
jmethodID g_mCapChanged = nullptr;
jmethodID g_mPropChanged = nullptr;

jobjectArray PackProxy(JNIEnv* env, const HttpProxy& p);
void AppendProxy(std::vector<std::string>& out, const HttpProxy& p);
jmethodID g_mLost = nullptr;
jmethodID g_mUnavailable = nullptr;
jmethodID g_mBlockChanged = nullptr;
std::mutex g_initMu;
bool g_inited = false;

std::string JStr(JNIEnv* env, jstring s)
{
    if (s == nullptr) {
        return std::string();
    }
    const char* c = env->GetStringUTFChars(s, nullptr);
    std::string out = (c != nullptr) ? std::string(c) : std::string();
    if (c != nullptr) {
        env->ReleaseStringUTFChars(s, c);
    }
    return out;
}

/**
 * RAII attach for the OH IPC threads that deliver INetConnCallback.  Those
 * threads are created by the OH IPC runtime and are not known to the JVM, so
 * every callback must attach and (if it attached) detach.
 */
class ScopedAttach {
public:
    ScopedAttach()
    {
        if (g_vm == nullptr) {
            return;
        }
        jint r = g_vm->GetEnv(reinterpret_cast<void**>(&env_), JNI_VERSION_1_6);
        if (r == JNI_EDETACHED) {
            if (g_vm->AttachCurrentThread(&env_, nullptr) == JNI_OK) {
                attached_ = true;
            } else {
                env_ = nullptr;
            }
        } else if (r != JNI_OK) {
            env_ = nullptr;
        }
    }
    ~ScopedAttach()
    {
        if (attached_ && g_vm != nullptr) {
            g_vm->DetachCurrentThread();
        }
    }
    JNIEnv* env() const { return env_; }

private:
    JNIEnv* env_ = nullptr;
    bool attached_ = false;
};

// ---------------------------------------------------------------------------
// Bionic DNS injection.  OH's Bionic res_init ignores /etc/resolv.conf and
// starts each process with an EMPTY per-netid nameserver cache; that cache is
// only filled by libc's _resolv_set_nameservers_for_net (netd does this on
// stock Android, nothing does on OH) -> nscount=0 -> every getaddrinfo fails
// -> Cronet ERR_NAME_NOT_RESOLVED -> App sees "no network".  Inject OH's DNS
// servers into netid 0 (NETID_UNSET, the key a plain getaddrinfo() uses).
// Verified 2026-08-14 against bionic res_init.c / res_cache.c / getaddrinfo.c.
// ---------------------------------------------------------------------------
// Validate the complete scoped literal with Bionic's numeric-only parser so
// an unknown interface cannot invalidate other servers in the same call.
bool HasUsableDnsScope(const std::string& address)
{
    const auto zone = address.find('%');
    if (zone == std::string::npos) {
        return true;
    }
    if (zone + 1 == address.size()) {
        return false;
    }
    addrinfo hints{};
    hints.ai_family = AF_INET6;
    hints.ai_socktype = SOCK_DGRAM;
    hints.ai_flags = AI_NUMERICHOST;
    addrinfo* result = nullptr;
    if (getaddrinfo(address.c_str(), "53", &hints, &result) != 0) {
        return false;
    }
    freeaddrinfo(result);
    return true;
}

// Writes |kept|, already filtered (FilterDnsForBionic), to netid 0 and, when
// known, to the OH netId; nothing here filters again.  Returns whether netid 0
// was written.
bool WriteDnsToBionic(const std::vector<std::string>& kept, const std::string& domains, int ohNetId)
{
    if (kept.empty()) {
        return false;
    }
    std::vector<const char*> servers;
    for (const auto& address : kept) {
        servers.push_back(address.c_str());
    }

    using SetFn = int (*)(unsigned, const char**, unsigned, const char*, const void*);
    static SetFn setDns =
        reinterpret_cast<SetFn>(dlsym(RTLD_DEFAULT, "_resolv_set_nameservers_for_net"));
    if (setDns == nullptr) {
        LOGE("[DNS] dlsym _resolv_set_nameservers_for_net failed");
        return false;
    }
    // res_cache.c strlcpy(defdname, domains, ...) has no NULL check; netd always
    // passes a non-NULL string, so must we ("" when OH reports no search domain).
    const char* dm = domains.c_str();
    const unsigned n = static_cast<unsigned>(servers.size());

    // Inject for netid 0 (NETID_UNSET -- the key a plain, unbound getaddrinfo
    // uses; getaddrinfo.c falls back to explore_fqdn(netcontext->app_netid))
    // and, when known, the OH default netId (covers Cronet binding a network so
    // that app_netid != 0).  Design compat §9.1 double-netid.  The cache these
    // calls create only gets a usable max_entries because seedEnvironment set
    // ANDROID_DNS_MODE=local (zygote-x); see oh_zygote_bootstrap.cpp.
    const auto injectForNet = [&](unsigned netId) {
        const int rc = setDns(netId, servers.data(), n, dm, nullptr);
        if (rc != 0) {
            LOGW("[DNS] setDns failed (netid %{public}u) rc=%{public}d", netId, rc);
        } else {
            LOGI("[DNS] injected %{public}u OH DNS into Bionic resolver (netid %{public}u) rc=0 first=%{public}s",
                 n, netId, servers.front());
        }
        return rc == 0;
    };
    const bool seeded = injectForNet(0u);
    if (ohNetId > 0) {
        injectForNet(static_cast<unsigned>(ohNetId));
    }
    return seeded;
}


// Returns whether netid 0 (plain getaddrinfo) was written.
bool InjectDnsToBionic(const NetLinkInfo& info, int ohNetId = -1)
{
    std::vector<oh_adapter::DnsServerCandidate> candidates;
    for (const auto& dns : info.dnsList_) {
        candidates.push_back({dns.address_, HasUsableDnsScope(dns.address_)});
    }
    const auto filtered = oh_adapter::FilterDnsForBionic(candidates);
    if (!filtered.dropped.empty()) {
        LOGW("[DNS] dropped %{public}zu DNS server(s)", filtered.dropped.size());
        for (const auto& address : filtered.dropped) {
            LOGW("[DNS] dropped server '%{public}s'", address.c_str());
        }
    }
    for (const auto& address : filtered.truncated) {
        LOGI("[DNS] truncated server '%{public}s' at MAXNS", address.c_str());
    }
    if (filtered.kept.empty()) {
        LOGW("[DNS] no usable OH DNS servers; nothing to inject");
        return false;
    }
    return WriteDnsToBionic(filtered.kept, info.domain_, ohNetId);
}

// A NetConnService list (properties callback, or the fallback refresher's
// retry): written to Bionic, and, once written, it ends the netsys fallback.
// |expectGeneration|: the retry passes the NetConnService write generation it
// saw before fetching; a newer write (a callback meanwhile) wins and the retry
// writes nothing.  Defined with the fallback below.  Returns whether it wrote.
constexpr uint64_t kAnyGeneration = UINT64_MAX;
bool SeedFromNetConnServiceList(const NetLinkInfo& info, int ohNetId, uint64_t expectGeneration = kAnyGeneration);

// ---------------------------------------------------------------------------
// Reverse callback: OH INetConnCallback -> Java static methods
// ---------------------------------------------------------------------------
class AdapterNetConnCallback : public NetConnCallbackStub {
public:
    explicit AdapterNetConnCallback(int32_t requestId) : requestId_(requestId) {}

    int32_t NetAvailable(OHOS::sptr<NetHandle>& netHandle) override
    {
        ScopedAttach a;
        if (a.env() == nullptr || g_mAvailable == nullptr) {
            return 0;
        }
        a.env()->CallStaticVoidMethod(g_adapterClass, g_mAvailable,
            static_cast<jint>(requestId_),
            static_cast<jint>(netHandle != nullptr ? netHandle->GetNetId() : -1));
        ClearPendingException(a.env());
        return 0;
    }

    int32_t NetCapabilitiesChange(OHOS::sptr<NetHandle>& netHandle,
                                  const OHOS::sptr<NetAllCapabilities>& netAllCap) override
    {
        ScopedAttach a;
        JNIEnv* env = a.env();
        if (env == nullptr || g_mCapChanged == nullptr) {
            return 0;
        }
        jintArray bearers = nullptr;
        jintArray caps = nullptr;
        jint up = 0;
        jint down = 0;
        if (netAllCap != nullptr) {
            bearers = ToIntArray(env, netAllCap->bearerTypes_);
            caps = ToIntArray(env, netAllCap->netCaps_);
            up = static_cast<jint>(netAllCap->linkUpBandwidthKbps_);
            down = static_cast<jint>(netAllCap->linkDownBandwidthKbps_);
        }
        env->CallStaticVoidMethod(g_adapterClass, g_mCapChanged,
            static_cast<jint>(requestId_),
            static_cast<jint>(netHandle != nullptr ? netHandle->GetNetId() : -1),
            bearers, caps, up, down);
        ClearPendingException(env);
        if (bearers != nullptr) env->DeleteLocalRef(bearers);
        if (caps != nullptr) env->DeleteLocalRef(caps);
        return 0;
    }

    int32_t NetConnectionPropertiesChange(OHOS::sptr<NetHandle>& netHandle,
                                          const OHOS::sptr<NetLinkInfo>& info) override
    {
        // Re-seed the Bionic resolver on every properties change: covers the case
        // where OH DNS was not up yet at nativeInitialize, plus runtime DNS changes.
        if (info != nullptr) {
            SeedFromNetConnServiceList(*info, netHandle != nullptr ? netHandle->GetNetId() : -1);
        }

        ScopedAttach a;
        JNIEnv* env = a.env();
        if (env == nullptr || g_mPropChanged == nullptr) {
            return 0;
        }
        jstring iface = nullptr;
        jstring domains = nullptr;
        jstring tcpBuf = nullptr;
        jobjectArray proxy = nullptr;
        jobjectArray addrs = nullptr;
        jobjectArray dnses = nullptr;
        jobjectArray routes = nullptr;
        jint mtu = 0;
        if (info != nullptr) {
            iface = env->NewStringUTF(info->ifaceName_.c_str());
            domains = env->NewStringUTF(info->domain_.c_str());
            tcpBuf = env->NewStringUTF(info->tcpBufferSizes_.c_str());
            proxy = PackProxy(env, info->httpProxy_);
            mtu = static_cast<jint>(info->mtu_);
            addrs = ToAddrArray(env, info->netAddrList_);
            dnses = ToDnsArray(env, info->dnsList_);
            routes = ToRouteArray(env, info->routeList_);
        }
        env->CallStaticVoidMethod(g_adapterClass, g_mPropChanged,
            static_cast<jint>(requestId_),
            static_cast<jint>(netHandle != nullptr ? netHandle->GetNetId() : -1),
            iface, domains, addrs, dnses, routes, mtu, tcpBuf, proxy);
        ClearPendingException(env);
        if (iface != nullptr) env->DeleteLocalRef(iface);
        if (domains != nullptr) env->DeleteLocalRef(domains);
        if (tcpBuf != nullptr) env->DeleteLocalRef(tcpBuf);
        if (proxy != nullptr) env->DeleteLocalRef(proxy);
        if (addrs != nullptr) env->DeleteLocalRef(addrs);
        if (dnses != nullptr) env->DeleteLocalRef(dnses);
        if (routes != nullptr) env->DeleteLocalRef(routes);
        return 0;
    }

    int32_t NetLost(OHOS::sptr<NetHandle>& netHandle) override
    {
        ScopedAttach a;
        if (a.env() == nullptr || g_mLost == nullptr) {
            return 0;
        }
        a.env()->CallStaticVoidMethod(g_adapterClass, g_mLost,
            static_cast<jint>(requestId_),
            static_cast<jint>(netHandle != nullptr ? netHandle->GetNetId() : -1));
        ClearPendingException(a.env());
        return 0;
    }

    int32_t NetUnavailable() override
    {
        ScopedAttach a;
        if (a.env() == nullptr || g_mUnavailable == nullptr) {
            return 0;
        }
        a.env()->CallStaticVoidMethod(g_adapterClass, g_mUnavailable,
            static_cast<jint>(requestId_));
        ClearPendingException(a.env());
        return 0;
    }

    int32_t NetBlockStatusChange(OHOS::sptr<NetHandle>& netHandle, bool blocked) override
    {
        ScopedAttach a;
        if (a.env() == nullptr || g_mBlockChanged == nullptr) {
            return 0;
        }
        a.env()->CallStaticVoidMethod(g_adapterClass, g_mBlockChanged,
            static_cast<jint>(requestId_),
            static_cast<jint>(netHandle != nullptr ? netHandle->GetNetId() : -1),
            blocked ? JNI_TRUE : JNI_FALSE);
        ClearPendingException(a.env());
        return 0;
    }

private:
    /**
     * A Java-side exception here must not propagate into the OH IPC stack: OH
     * has no idea about pending JNI exceptions and the next JNI call would
     * abort.  Log and clear.
     */
    static void ClearPendingException(JNIEnv* env)
    {
        if (env != nullptr && env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
            LOGE("callback into Java threw; exception cleared");
        }
    }

    template <typename T>
    static jintArray ToIntArray(JNIEnv* env, const std::set<T>& s)
    {
        std::vector<jint> tmp;
        tmp.reserve(s.size());
        for (const auto& v : s) {
            tmp.push_back(static_cast<jint>(v));
        }
        jintArray arr = env->NewIntArray(static_cast<jsize>(tmp.size()));
        if (arr != nullptr && !tmp.empty()) {
            env->SetIntArrayRegion(arr, 0, static_cast<jsize>(tmp.size()), tmp.data());
        }
        return arr;
    }

    static jobjectArray NewStringArray(JNIEnv* env, const std::vector<std::string>& v)
    {
        jclass strCls = env->FindClass("java/lang/String");
        jobjectArray arr = env->NewObjectArray(static_cast<jsize>(v.size()), strCls, nullptr);
        for (size_t i = 0; i < v.size(); ++i) {
            jstring js = env->NewStringUTF(v[i].c_str());
            env->SetObjectArrayElement(arr, static_cast<jsize>(i), js);
            env->DeleteLocalRef(js);
        }
        env->DeleteLocalRef(strCls);
        return arr;
    }

    static jobjectArray ToAddrArray(JNIEnv* env, const std::list<INetAddr>& l)
    {
        std::vector<std::string> v;
        for (const auto& a : l) {
            v.push_back(a.address_ + "/" + std::to_string(a.prefixlen_));
        }
        return NewStringArray(env, v);
    }

    static jobjectArray ToDnsArray(JNIEnv* env, const std::list<INetAddr>& l)
    {
        std::vector<std::string> v;
        for (const auto& a : l) {
            v.push_back(a.address_);
        }
        return NewStringArray(env, v);
    }

    static jobjectArray ToRouteArray(JNIEnv* env, const std::list<Route>& l)
    {
        std::vector<std::string> v;
        for (const auto& r : l) {
            // "destination/prefix,gateway,iface" -- parsed by
            // NetTypeConverter.parseRoute on the Java side.
            v.push_back(r.destination_.address_ + "/"
                        + std::to_string(r.destination_.prefixlen_) + ","
                        + r.gateway_.address_ + "," + r.iface_);
        }
        return NewStringArray(env, v);
    }

    int32_t requestId_;
};

// ---------------------------------------------------------------------------
// Live callback objects.  The sptr must outlive the OH registration, so it is
// held here keyed by the handle we hand back to Java.  Mirrors the
// g_schedulerMap pattern in framework/activity/jni/app_scheduler_adapter.cpp.
// ---------------------------------------------------------------------------
std::mutex g_cbMu;
std::map<jlong, OHOS::sptr<AdapterNetConnCallback>> g_callbacks;
jlong g_nextHandle = 1;

NetConnClient& Client()
{
    return NetConnClient::GetInstance();
}

/** Pack a NetAllCapabilities into [nB, b..., nC, c..., up, down]. */
jintArray PackCaps(JNIEnv* env, const NetAllCapabilities& cap)
{
    std::vector<jint> out;
    out.push_back(static_cast<jint>(cap.bearerTypes_.size()));
    for (const auto& b : cap.bearerTypes_) {
        out.push_back(static_cast<jint>(b));
    }
    out.push_back(static_cast<jint>(cap.netCaps_.size()));
    for (const auto& c : cap.netCaps_) {
        out.push_back(static_cast<jint>(c));
    }
    out.push_back(static_cast<jint>(cap.linkUpBandwidthKbps_));
    out.push_back(static_cast<jint>(cap.linkDownBandwidthKbps_));

    jintArray arr = env->NewIntArray(static_cast<jsize>(out.size()));
    if (arr != nullptr) {
        env->SetIntArrayRegion(arr, 0, static_cast<jsize>(out.size()), out.data());
    }
    return arr;
}

jobjectArray PackStrings(JNIEnv* env, const std::vector<std::string>& v)
{
    jclass strCls = env->FindClass("java/lang/String");
    jobjectArray arr = env->NewObjectArray(static_cast<jsize>(v.size()), strCls, nullptr);
    for (size_t i = 0; i < v.size(); ++i) {
        jstring js = env->NewStringUTF(v[i].c_str());
        env->SetObjectArrayElement(arr, static_cast<jsize>(i), js);
        env->DeleteLocalRef(js);
    }
    env->DeleteLocalRef(strCls);
    return arr;
}

// ---------------------------------------------------------------------------
// Native method implementations.  Short names + a JNINativeMethod table below,
// per the project convention (framework/core/jni/oh_environment.cpp:122-155):
// RegisterNatives, not auto-dlsym Java_<pkg>_<Class>_<method> mangling.
// ---------------------------------------------------------------------------

jboolean Init_impl(JNIEnv* env, jclass clazz)
{
    std::lock_guard<std::mutex> lk(g_initMu);
    if (g_inited) {
        return JNI_TRUE;
    }
    if (env->GetJavaVM(&g_vm) != JNI_OK || g_vm == nullptr) {
        LOGE("nativeInit: GetJavaVM failed");
        return JNI_FALSE;
    }
    // clazz is a local ref to the adapter class; promote it so the OH IPC
    // callback threads can use it after this call returns.
    jclass local = (clazz != nullptr) ? clazz : env->FindClass(kAdapterClass);
    if (local == nullptr) {
        LOGE("nativeInit: adapter class not found");
        env->ExceptionClear();
        return JNI_FALSE;
    }
    g_adapterClass = static_cast<jclass>(env->NewGlobalRef(local));

    g_mAvailable = env->GetStaticMethodID(g_adapterClass, "onNetAvailable", "(II)V");
    g_mCapChanged = env->GetStaticMethodID(g_adapterClass, "onNetCapabilitiesChange", "(II[I[III)V");
    g_mPropChanged = env->GetStaticMethodID(g_adapterClass, "onNetConnectionPropertiesChange",
        "(IILjava/lang/String;Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;"
        "[Ljava/lang/String;ILjava/lang/String;[Ljava/lang/String;)V");
    g_mLost = env->GetStaticMethodID(g_adapterClass, "onNetLost", "(II)V");
    g_mUnavailable = env->GetStaticMethodID(g_adapterClass, "onNetUnavailable", "(I)V");
    g_mBlockChanged = env->GetStaticMethodID(g_adapterClass, "onNetBlockStatusChange", "(IIZ)V");

    if (env->ExceptionCheck()) {
        env->ExceptionDescribe();
        env->ExceptionClear();
    }
    if (g_mAvailable == nullptr || g_mCapChanged == nullptr || g_mPropChanged == nullptr ||
        g_mLost == nullptr || g_mUnavailable == nullptr || g_mBlockChanged == nullptr) {
        // Fail loudly rather than registering OH callbacks that can never be
        // delivered -- a silent half-working state is exactly what the
        // No-Stub rule exists to prevent.
        LOGE("nativeInit: one or more callback method IDs missing");
        return JNI_FALSE;
    }
    g_inited = true;
    LOGI("nativeInit OK");
    return JNI_TRUE;
}

jint GetDefaultNet_impl(JNIEnv*, jclass)
{
    NetHandle handle;
    int32_t ret = Client().GetDefaultNet(handle);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("GetDefaultNet ret=%{public}d", ret);
        return -1;
    }
    return static_cast<jint>(handle.GetNetId());
}

jboolean HasDefaultNet_impl(JNIEnv*, jclass)
{
    bool flag = false;
    int32_t ret = Client().HasDefaultNet(flag);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        return JNI_FALSE;
    }
    return flag ? JNI_TRUE : JNI_FALSE;
}

jintArray GetAllNets_impl(JNIEnv* env, jclass)
{
    std::list<OHOS::sptr<NetHandle>> nets;
    int32_t ret = Client().GetAllNets(nets);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("GetAllNets ret=%{public}d", ret);
        return env->NewIntArray(0);
    }
    std::vector<jint> ids;
    ids.reserve(nets.size());
    for (const auto& n : nets) {
        if (n != nullptr) {
            ids.push_back(static_cast<jint>(n->GetNetId()));
        }
    }
    jintArray arr = env->NewIntArray(static_cast<jsize>(ids.size()));
    if (arr != nullptr && !ids.empty()) {
        env->SetIntArrayRegion(arr, 0, static_cast<jsize>(ids.size()), ids.data());
    }
    return arr;
}

jintArray GetNetCapabilities_impl(
        JNIEnv* env, jclass, jint netId)
{
    NetHandle handle(static_cast<int32_t>(netId));
    NetAllCapabilities cap;
    int32_t ret = Client().GetNetCapabilities(handle, cap);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("GetNetCapabilities(netId=%{public}d) ret=%{public}d", netId, ret);
        return nullptr;
    }
    // [DIAG 2026-08-14] dump OH caps to see whether INTERNET(12)/VALIDATED(16)
    // are present for the active network (Toutiao "network unavailable" debug).
    {
        std::string capStr, bearStr;
        for (auto c : cap.netCaps_) capStr += std::to_string(static_cast<int>(c)) + ",";
        for (auto b : cap.bearerTypes_) bearStr += std::to_string(static_cast<int>(b)) + ",";
        LOGI("[DIAG] GetNetCapabilities netId=%{public}d bearers=[%{public}s] caps=[%{public}s]",
             netId, bearStr.c_str(), capStr.c_str());
    }
    return PackCaps(env, cap);
}

jobjectArray GetConnectionProperties_impl(
        JNIEnv* env, jclass, jint netId)
{
    NetHandle handle(static_cast<int32_t>(netId));
    NetLinkInfo info;
    int32_t ret = Client().GetConnectionProperties(handle, info);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("GetConnectionProperties(netId=%{public}d) ret=%{public}d", netId, ret);
        return nullptr;
    }
    // Layout must match ConnectivityManagerAdapter.fetchLinkProperties():
    //   [0]iface [1]domains [2]mtu [3]tcpBufferSizes
    //   [4]nAddr  addr...   nDns  dns...   nRoute  route...
    std::vector<std::string> out;
    out.push_back(info.ifaceName_);
    out.push_back(info.domain_);
    out.push_back(std::to_string(info.mtu_));
    out.push_back(info.tcpBufferSizes_);

    out.push_back(std::to_string(info.netAddrList_.size()));
    for (const auto& a : info.netAddrList_) {
        out.push_back(a.address_ + "/" + std::to_string(a.prefixlen_));
    }
    out.push_back(std::to_string(info.dnsList_.size()));
    // [DIAG 2026-08-14] Cronet's async resolver takes DNS from getLinkProperties,
    // not resolv.conf; log what OH's NetLinkInfo actually carries.
    {
        std::string dnsStr;
        for (const auto& d : info.dnsList_) dnsStr += d.address_ + ",";
        LOGI("[DIAG] GetConnectionProperties dnsList size=%{public}zu dns=[%{public}s] iface=%{public}s",
             info.dnsList_.size(), dnsStr.c_str(), info.ifaceName_.c_str());
    }
    for (const auto& d : info.dnsList_) {
        out.push_back(d.address_);
    }
    out.push_back(std::to_string(info.routeList_.size()));
    for (const auto& r : info.routeList_) {
        out.push_back(r.destination_.address_ + "/"
                      + std::to_string(r.destination_.prefixlen_) + ","
                      + r.gateway_.address_ + "," + r.iface_);
    }
    AppendProxy(out, info.httpProxy_);
    return PackStrings(env, out);
}

jint IsDefaultNetMetered_impl(JNIEnv*, jclass)
{
    bool metered = false;
    int32_t ret = Client().IsDefaultNetMetered(metered);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        return -1;
    }
    return metered ? 1 : 0;
}

jlong RegisterNetConnCallback_impl(
        JNIEnv* env, jclass, jint requestId, jintArray ohBearers, jintArray ohCaps,
        jint timeoutMs, jboolean request)
{
    OHOS::sptr<AdapterNetConnCallback> cb =
        new (std::nothrow) AdapterNetConnCallback(static_cast<int32_t>(requestId));
    if (cb == nullptr) {
        LOGE("RegisterNetConnCallback: OOM");
        return 0;
    }

    OHOS::sptr<NetSpecifier> spec = new (std::nothrow) NetSpecifier();
    if (spec == nullptr) {
        LOGE("RegisterNetConnCallback: NetSpecifier OOM");
        return 0;
    }
    if (ohBearers != nullptr) {
        jsize n = env->GetArrayLength(ohBearers);
        std::vector<jint> tmp(static_cast<size_t>(n));
        if (n > 0) {
            env->GetIntArrayRegion(ohBearers, 0, n, tmp.data());
        }
        for (jint b : tmp) {
            spec->netCapabilities_.bearerTypes_.insert(static_cast<NetBearType>(b));
        }
    }
    if (ohCaps != nullptr) {
        jsize n = env->GetArrayLength(ohCaps);
        std::vector<jint> tmp(static_cast<size_t>(n));
        if (n > 0) {
            env->GetIntArrayRegion(ohCaps, 0, n, tmp.data());
        }
        for (jint c : tmp) {
            spec->netCapabilities_.netCaps_.insert(static_cast<NetCap>(c));
        }
    }

    // [DIAG 2026-08-14] dump the caps the App asks for, to compare against the
    // active network's real caps (why onAvailable never fires / net unavailable).
    {
        std::string reqCap, reqBear;
        for (auto c : spec->netCapabilities_.netCaps_) reqCap += std::to_string(static_cast<int>(c)) + ",";
        for (auto b : spec->netCapabilities_.bearerTypes_) reqBear += std::to_string(static_cast<int>(b)) + ",";
        LOGI("[DIAG] %{public}s reqId=%{public}d reqBearers=[%{public}s] reqCaps=[%{public}s]",
             request == JNI_TRUE ? "RequestNetConnection" : "RegisterNetConnCallback",
             requestId, reqBear.c_str(), reqCap.c_str());
    }

    int32_t ret;
    const bool emptySpec = spec->netCapabilities_.bearerTypes_.empty() &&
                           spec->netCapabilities_.netCaps_.empty();
    if (emptySpec) {
        // Android TRACK_DEFAULT / registerDefaultNetworkCallback: no constraints,
        // "follow the default network".  An empty specifier is rejected client-side
        // by OH (SpecifierIsValid()==false -> 401, net_conn_client.cpp:294/326) so
        // it never reaches IPC.  OH's semantic equivalent is the no-specifier
        // overload RegisterNetConnCallback(callback) (net_conn_client.h:161).
        ret = Client().RegisterNetConnCallback(cb);
    } else if (request == JNI_TRUE) {
        ret = Client().RequestNetConnection(spec, cb, static_cast<uint32_t>(timeoutMs));
    } else {
        ret = Client().RegisterNetConnCallback(spec, cb, static_cast<uint32_t>(timeoutMs));
    }
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("%{public}s(reqId=%{public}d) ret=%{public}d",
             request == JNI_TRUE ? "RequestNetConnection" : "RegisterNetConnCallback",
             requestId, ret);
        return 0;
    }

    jlong handle;
    {
        std::lock_guard<std::mutex> lk(g_cbMu);
        handle = g_nextHandle++;
        g_callbacks[handle] = cb;
    }
    LOGI("registered reqId=%{public}d handle=%{public}lld", requestId,
         static_cast<long long>(handle));
    return handle;
}

jint UnregisterNetConnCallback_impl(
        JNIEnv*, jclass, jlong handle)
{
    OHOS::sptr<AdapterNetConnCallback> cb;
    {
        std::lock_guard<std::mutex> lk(g_cbMu);
        auto it = g_callbacks.find(handle);
        if (it == g_callbacks.end()) {
            LOGW("Unregister: unknown handle %{public}lld", static_cast<long long>(handle));
            return -1;
        }
        cb = it->second;
        g_callbacks.erase(it);
    }
    int32_t ret = Client().UnregisterNetConnCallback(cb);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("UnregisterNetConnCallback ret=%{public}d", ret);
    }
    return static_cast<jint>(ret);
}

// ---------------------------------------------------------------------------
// Proxy
// ---------------------------------------------------------------------------

void AppendProxy(std::vector<std::string>& out, const HttpProxy& p)
{
    std::string excl;
    for (const auto& e : p.GetExclusionList()) {
        if (!excl.empty()) {
            excl += ",";
        }
        excl += e;
    }
    out.push_back(p.GetHost());
    out.push_back(std::to_string(p.GetPort()));
    out.push_back(excl);
    // OH's HttpProxy has no PAC URL concept; the slot exists so the Java side
    // keeps one stable layout for both getters.
    out.emplace_back();
}

jobjectArray PackProxy(JNIEnv* env, const HttpProxy& p)
{
    std::vector<std::string> out;
    AppendProxy(out, p);
    return PackStrings(env, out);
}

jobjectArray GetGlobalHttpProxy_impl(
        JNIEnv* env, jclass)
{
    HttpProxy proxy;
    int32_t ret = Client().GetGlobalHttpProxy(proxy);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        return nullptr;
    }
    return PackProxy(env, proxy);
}

jobjectArray GetDefaultHttpProxy_impl(
        JNIEnv* env, jclass)
{
    HttpProxy proxy;
    int32_t ret = Client().GetDefaultHttpProxy(proxy);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        return nullptr;
    }
    return PackProxy(env, proxy);
}

jobjectArray GetBoundHttpProxy_impl(JNIEnv* env, jclass, jint netId)
{
    if (netId <= 0) return nullptr;
    jclass utils = env->FindClass("android/net/NetworkUtils");
    if (utils == nullptr) return nullptr;
    jmethodID getBound = env->GetStaticMethodID(utils, "getBoundNetworkForProcess", "()I");
    auto isBound = [&]() {
        if (getBound == nullptr) return false;
        jint bound = env->CallStaticIntMethod(utils, getBound);
        return !env->ExceptionCheck() && bound == netId;
    };
    auto canReadBoundProxy = [&]() {
        std::list<OHOS::sptr<NetHandle>> nets;
        int32_t status = Client().GetAllNets(nets);
        return status == OHOS::NetManagerStandard::NETMANAGER_SUCCESS
            && std::any_of(nets.begin(), nets.end(), [netId](const auto& net) {
                return net != nullptr && net->GetNetId() == netId;
            });
    };
    HttpProxy proxy;
    // OH falls back to the default network if the requested network disconnects.
    // Prove the binding and connection on both sides of the query.
    bool valid = isBound() && canReadBoundProxy()
        && Client().GetDefaultHttpProxyForNetwork(netId, proxy) == OHOS::NetManagerStandard::NETMANAGER_SUCCESS
        && canReadBoundProxy() && isBound();
    env->DeleteLocalRef(utils);
    return valid ? PackProxy(env, proxy) : nullptr;
}

jint SetGlobalHttpProxy_impl(
        JNIEnv* env, jclass, jstring host, jint port, jstring exclusionList, jstring /*pacUrl*/)
{
    HttpProxy proxy;
    proxy.SetHost(JStr(env, host));
    proxy.SetPort(static_cast<uint16_t>(port));
    std::string excl = JStr(env, exclusionList);
    if (!excl.empty()) {
        std::list<std::string> list;
        size_t start = 0;
        while (start <= excl.size()) {
            size_t comma = excl.find(',', start);
            std::string item = (comma == std::string::npos)
                ? excl.substr(start) : excl.substr(start, comma - start);
            if (!item.empty()) {
                list.push_back(item);
            }
            if (comma == std::string::npos) {
                break;
            }
            start = comma + 1;
        }
        proxy.SetExclusionList(list);
    }
    int32_t ret = Client().SetGlobalHttpProxy(proxy);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("SetGlobalHttpProxy ret=%{public}d", ret);
    }
    return static_cast<jint>(ret);
}

// ---------------------------------------------------------------------------
// Socket / process binding, airplane mode, factory reset, detection
// ---------------------------------------------------------------------------

jint BindSocket_impl(
        JNIEnv*, jclass, jint fd, jint netId)
{
    return static_cast<jint>(Client().BindSocket(static_cast<int32_t>(fd),
                                                 static_cast<int32_t>(netId)));
}

jint SetAppNet_impl(
        JNIEnv*, jclass, jint netId)
{
    return static_cast<jint>(Client().SetAppNet(static_cast<int32_t>(netId)));
}

jint GetAppNet_impl(JNIEnv*, jclass)
{
    int32_t netId = -1;
    int32_t ret = Client().GetAppNet(netId);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        return -1;
    }
    return static_cast<jint>(netId);
}

jint SetAirplaneMode_impl(
        JNIEnv*, jclass, jboolean enable)
{
    return static_cast<jint>(Client().SetAirplaneMode(enable == JNI_TRUE));
}

jint FactoryResetNetwork_impl(JNIEnv*, jclass)
{
    return static_cast<jint>(Client().FactoryResetNetwork());
}

jint NetDetection_impl(
        JNIEnv*, jclass, jint netId)
{
    NetHandle handle(static_cast<int32_t>(netId));
    return static_cast<jint>(Client().NetDetection(handle));
}


// ---------------------------------------------------------------------------
// JNINativeMethod table.  Signatures must match the `native` declarations in
// ConnectivityManagerAdapter exactly; RegisterNatives fails the whole table on
// any mismatch, which is the point -- a typo cannot degrade into one silently
// unresolved method.
// ---------------------------------------------------------------------------
const JNINativeMethod kMethods[] = {
    {"nativeInit",                       "()Z",     (void*)Init_impl},
    {"nativeGetDefaultNet",              "()I",     (void*)GetDefaultNet_impl},
    {"nativeHasDefaultNet",              "()Z",     (void*)HasDefaultNet_impl},
    {"nativeGetAllNets",                 "()[I",    (void*)GetAllNets_impl},
    {"nativeGetNetCapabilities",         "(I)[I",   (void*)GetNetCapabilities_impl},
    {"nativeGetConnectionProperties",    "(I)[Ljava/lang/String;",
                                                    (void*)GetConnectionProperties_impl},
    {"nativeIsDefaultNetMetered",        "()I",     (void*)IsDefaultNetMetered_impl},
    {"nativeRegisterNetConnCallback",    "(I[I[IIZ)J",
                                                    (void*)RegisterNetConnCallback_impl},
    {"nativeUnregisterNetConnCallback",  "(J)I",    (void*)UnregisterNetConnCallback_impl},
    {"nativeGetGlobalHttpProxy",         "()[Ljava/lang/String;",
                                                    (void*)GetGlobalHttpProxy_impl},
    {"nativeGetDefaultHttpProxy",        "()[Ljava/lang/String;",
                                                    (void*)GetDefaultHttpProxy_impl},
    {"nativeGetBoundHttpProxy",          "(I)[Ljava/lang/String;", (void*)GetBoundHttpProxy_impl},
    {"nativeSetGlobalHttpProxy",
        "(Ljava/lang/String;ILjava/lang/String;Ljava/lang/String;)I",
                                                    (void*)SetGlobalHttpProxy_impl},
    {"nativeBindSocket",                 "(II)I",   (void*)BindSocket_impl},
    {"nativeSetAppNet",                  "(I)I",    (void*)SetAppNet_impl},
    {"nativeGetAppNet",                  "()I",     (void*)GetAppNet_impl},
    {"nativeSetAirplaneMode",            "(Z)I",    (void*)SetAirplaneMode_impl},
    {"nativeFactoryResetNetwork",        "()I",     (void*)FactoryResetNetwork_impl},
    {"nativeNetDetection",               "(I)I",    (void*)NetDetection_impl},
};

}  // namespace

int register_ConnectivityManagerAdapter(JNIEnv* env)
{
    jclass clazz = env->FindClass(kAdapterClass);
    if (clazz == nullptr) {
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
        }
        // Not fatal for the process: the adapter jar may not be on this
        // classloader (e.g. a native-only OH process loading the bridge).
        // OHServiceManager will then fail to produce the binder and log it.
        LOGE("register_ConnectivityManagerAdapter: FindClass(%{public}s) null", kAdapterClass);
        return JNI_ERR;
    }
    jint rc = env->RegisterNatives(clazz, kMethods, sizeof(kMethods) / sizeof(kMethods[0]));
    env->DeleteLocalRef(clazz);
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        LOGE("register_ConnectivityManagerAdapter: RegisterNatives failed rc=%{public}d", (int)rc);
    } else {
        LOGI("register_ConnectivityManagerAdapter: OK 18 methods");
    }
    return rc;
}

namespace {

// Where the server list comes from when NetConnService does not give it: an
// app without ACCESS_NETWORK_STATE has no GET_NETWORK_INFO (201), or the
// default network is not valid yet.  One function, so another source (a
// privileged hand-over, if app uids cannot reach dnsproxyd: T86 F1/F3) replaces
// only this body.  See netsys_dns_source.h.
oh_adapter::NetsysDnsRead ReadFallbackDnsServers()
{
    return oh_adapter::ReadNetsysDnsServers(oh_adapter::NetsysDnsSocketPath());
}

// Who owns netid 0, guarded by g_seedMutex:
//   g_netConnSeeded   NetConnService wrote it after start (properties
//                     callback, or the refresher's retry): the fallback never
//                     writes again and the refresher ends;
//   g_netsysInstalled the filtered netsys list the fallback wrote (empty:
//                     none), compared against before every fallback write;
//   g_netConnGeneration counts NetConnService writes (stale-retry guard).
// Heap objects that are never destroyed: the detached refresher may still
// use them while the process runs its exit-time destructors.
std::mutex& g_seedMutex = *new std::mutex();
std::vector<std::string>& g_netsysInstalled = *new std::vector<std::string>();
bool g_netConnSeeded = false;
uint64_t g_netConnGeneration = 0;  // bumped by every NetConnService write
// Set by an atexit handler: the detached refresher must not call into the
// NetConnClient singleton (a static shared_ptr) while exit destroys it.
std::atomic<bool>& g_processExiting = *new std::atomic<bool>(false);

// netsys's list as the injector would write it (FilterDnsForBionic), or
// empty when nothing in it reaches beyond this host: a loopback-only list
// would make every lookup fail, so it counts as no servers and the current
// seed stays.  NetConnService's own lists are not judged here.
std::vector<std::string> UsableNetsysServers(const std::vector<std::string>& raw)
{
    std::vector<oh_adapter::DnsServerCandidate> candidates;
    for (const auto& address : raw) {
        candidates.push_back({address, HasUsableDnsScope(address)});
    }
    const auto filtered = oh_adapter::FilterDnsForBionic(candidates);
    const bool remote = std::any_of(filtered.kept.begin(), filtered.kept.end(),
                                    [](const std::string& a) { return !oh_adapter::IsLoopbackDnsServer(a); });
    return remote ? filtered.kept : std::vector<std::string>{};
}

// Caller holds g_seedMutex.  Bionic keeps cached answers when the
// nameservers of a netid change (res_cache.c _resolv_set_nameservers_for_net),
// so a switch to another list flushes netid 0's answers first.
void FlushNetid0Answers()
{
    using FlushFn = void (*)(unsigned);
    static FlushFn flushCache = reinterpret_cast<FlushFn>(dlsym(RTLD_DEFAULT, "_resolv_flush_cache_for_net"));
    if (flushCache == nullptr) {
        LOGE("[DNS] dlsym _resolv_flush_cache_for_net failed; netid 0 may answer from the previous network's cache");
        return;
    }
    flushCache(0u);
}

// Caller holds g_seedMutex.  netsys answered -ENOENT: it has no default
// network any more, so the departed network's servers must not stay in
// netid 0 (AOSP destroys a removed network's resolver cache).
void DropNetsysServers()
{
    using DeleteFn = void (*)(unsigned);
    static DeleteFn deleteCache = reinterpret_cast<DeleteFn>(dlsym(RTLD_DEFAULT, "_resolv_delete_cache_for_net"));
    if (deleteCache == nullptr) {
        LOGE("[DNS] dlsym _resolv_delete_cache_for_net failed; netid 0 keeps the departed network's servers");
        return;
    }
    deleteCache(0u);
    g_netsysInstalled.clear();
    LOGW("[DNS] netsys has no default network; netid 0 servers dropped");
}

// The one place the fallback writes netid 0.  Returns whether netid 0 now
// holds |raw|'s usable list (true also when it already did).
bool InstallNetsysServers(const std::vector<std::string>& raw)
{
    std::lock_guard<std::mutex> lock(g_seedMutex);
    if (g_netConnSeeded) {
        return false;  // NetConnService owns netid 0
    }
    const std::vector<std::string> usable = UsableNetsysServers(raw);
    if (usable.empty()) {
        LOGW("[DNS] netsys dnsproxyd list has no usable non-loopback server; netid 0 unchanged");
        return false;
    }
    if (usable == g_netsysInstalled) {
        return true;
    }
    if (!g_netsysInstalled.empty()) {
        FlushNetid0Answers();
        LOGW("[DNS] netsys dnsproxyd list changed: %{public}zu server(s), re-seeding", usable.size());
    }
    // Exactly the list judged above is written and recorded.  netsys answered
    // for its default network; its OH netId is unknown here, so only netid 0
    // (plain getaddrinfo) is seeded.
    if (!WriteDnsToBionic(usable, "", -1)) {
        return false;  // a failed write is retried by the next refresh round
    }
    g_netsysInstalled = usable;
    return true;
}

// NetConnService's list (properties callback, or the refresher's retry).  A
// hand-over from a netsys seed flushes netid 0's answers first; only a real
// write ends the fallback.
bool SeedFromNetConnServiceList(const NetLinkInfo& info, int ohNetId, uint64_t expectGeneration)
{
    std::lock_guard<std::mutex> lock(g_seedMutex);
    if (expectGeneration != kAnyGeneration && expectGeneration != g_netConnGeneration) {
        return false;  // a newer NetConnService write landed while this snapshot was fetched
    }
    std::vector<oh_adapter::DnsServerCandidate> candidates;
    for (const auto& dns : info.dnsList_) {
        candidates.push_back({dns.address_, HasUsableDnsScope(dns.address_)});
    }
    if (!g_netsysInstalled.empty() && !oh_adapter::FilterDnsForBionic(candidates).kept.empty()) {
        FlushNetid0Answers();  // only for a list that will replace the netsys seed
    }
    if (!InjectDnsToBionic(info, ohNetId)) {
        return false;
    }
    g_netConnSeeded = true;
    ++g_netConnGeneration;
    g_netsysInstalled.clear();
    return true;
}

#ifndef OH_DNS_FALLBACK_REFRESH_MS
#define OH_DNS_FALLBACK_REFRESH_MS 30000
#endif
#ifndef OH_DNS_PTHREAD_CREATE
#define OH_DNS_PTHREAD_CREATE pthread_create
#endif
constexpr int kFallbackRefreshMs = OH_DNS_FALLBACK_REFRESH_MS;
constexpr int kFallbackRefreshMaxMs = 8 * OH_DNS_FALLBACK_REFRESH_MS;  // backoff cap: 4 min

bool NetConnServiceSeeded()
{
    std::lock_guard<std::mutex> lock(g_seedMutex);
    return g_netConnSeeded;
}

// NetConnService again, from the refresher: only when the first failure was
// not a permission refusal (that one does not change within a process).
// |generation| was read together with the "not seeded" decision, before any
// NetConnService call: a callback landing after that point makes this write
// fail SeedFromNetConnServiceList's generation check.
void RetryNetConnService(uint64_t generation)
{
    NetHandle handle;
    auto& client = Client();
    if (client.GetDefaultNet(handle) != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        return;
    }
    NetLinkInfo info;
    if (client.GetConnectionProperties(handle, info) != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        return;
    }
    if (g_processExiting.load()) {
        return;
    }
    if (SeedFromNetConnServiceList(info, handle.GetNetId(), generation)) {
        LOGW("[DNS] NetConnService answered after start (netid %{public}d); fallback refresh stops", handle.GetNetId());
    }
}

bool g_refreshRetryNetConn = false;  // set once, before the refresher thread exists

void* RunFallbackRefresh(void*)
{
    const bool retryNetConn = g_refreshRetryNetConn;
    int delayMs = kFallbackRefreshMs;
    for (;;) {
        std::this_thread::sleep_for(std::chrono::milliseconds(delayMs));
        if (g_processExiting.load()) {
            return nullptr;
        }
        uint64_t generation;
        bool seeded;
        {
            std::lock_guard<std::mutex> lock(g_seedMutex);
            generation = g_netConnGeneration;  // read with the decision below, before any NetConnService call
            seeded = g_netConnSeeded;
        }
        if (seeded) {
            return nullptr;
        }
        if (retryNetConn) {
            RetryNetConnService(generation);
        }
        if (NetConnServiceSeeded()) {
            return nullptr;
        }
        const oh_adapter::NetsysDnsRead read = ReadFallbackDnsServers();
        if (!read.ok) {
            if (read.error == -ENOENT) {
                std::lock_guard<std::mutex> lock(g_seedMutex);
                if (!g_netConnSeeded && !g_netsysInstalled.empty()) {
                    DropNetsysServers();
                }
            }
            delayMs = std::min(delayMs * 2, kFallbackRefreshMaxMs);
            continue;
        }
        delayMs = kFallbackRefreshMs;
        InstallNetsysServers(read.servers);
    }
}

// A process on the fallback gets no NetConnCallback when it lacks the
// permission, so nothing would follow a network change or a default network
// that comes up after start.  Bounds:
//   - at most one refresher per process, started only by the fallback path;
//   - a detached thread: it never blocks process exit; if it cannot be
//     created the process keeps its first seed and an E line says so;
//   - every 30 s; after a failed read the wait doubles up to 4 min, and a
//     successful read resets it; a failed read keeps the last list, except
//     netsys's -ENOENT (no default network), which drops it;
//   - netid 0 is written only when netsys's filtered list differs from the
//     one installed (InstallNetsysServers); a failed write is retried;
//   - it ends for good once NetConnService writes netid 0.
void StartFallbackRefresh(bool retryNetConn)
{
    static std::once_flag once;
    std::call_once(once, [retryNetConn] {
        atexit([] { g_processExiting.store(true); });  // runs before the NetConnClient singleton is destroyed
        pthread_attr_t attr;
        pthread_attr_init(&attr);
        pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
        pthread_t thread;
        g_refreshRetryNetConn = retryNetConn;
        const int rc = OH_DNS_PTHREAD_CREATE(&thread, &attr, RunFallbackRefresh, nullptr);
        pthread_attr_destroy(&attr);
        if (rc != 0) {
            LOGE("[DNS] fallback refresh not started: pthread_create rc=%{public}d", rc);
        }
    });
}

void InjectFallbackDns(int32_t netConnRet)
{
    const bool retryNetConn = netConnRet != OHOS::NetManagerStandard::NETMANAGER_ERR_PERMISSION_DENIED;
    const oh_adapter::NetsysDnsRead read = ReadFallbackDnsServers();
    if (!read.ok) {
        LOGE("[DNS] no DNS servers for this process: NetConnService ret=%{public}d, "
             "netsys dnsproxyd %{public}s failed err=%{public}d", netConnRet, read.stage, read.error);
    } else {
        LOGW("[DNS] source=netsys dnsproxyd (NetConnService ret=%{public}d): %{public}zu server(s)",
             netConnRet, read.servers.size());
        InstallNetsysServers(read.servers);
    }
    StartFallbackRefresh(retryNetConn);
}

}  // namespace

// Exported for OHEnvironment.nativeInitialize (oh_environment.cpp): seed the
// Bionic resolver from OH's current default network before the first
// getaddrinfo / Cronet init in the App process.  Idempotent; safe to call
// even when OH DNS is not yet up (it just logs and returns).
extern "C" void OH_SyncBionicDnsFromOH()
{
    OHOS::NetManagerStandard::NetHandle handle;
    auto& client = Client();
    int32_t ret = client.GetDefaultNet(handle);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("[DNS] OH_SyncBionicDnsFromOH: GetDefaultNet failed ret=%{public}d "
             "(may lack ohos.permission.GET_NETWORK_INFO if app did not declare ACCESS_NETWORK_STATE, "
             "or default network is not ready)", ret);
        InjectFallbackDns(ret);
        return;
    }
    OHOS::NetManagerStandard::NetLinkInfo info;
    ret = client.GetConnectionProperties(handle, info);
    if (ret != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {
        LOGW("[DNS] OH_SyncBionicDnsFromOH: GetConnectionProperties failed ret=%{public}d", ret);
        InjectFallbackDns(ret);
        return;
    }
    LOGI("[DNS] source=NetConnService netid %{public}d", handle.GetNetId());
    InjectDnsToBionic(info, handle.GetNetId());
}
