// Host-side OH IPC stand-in with real PM JNI signatures and client methods.
#include <jni.h>
#include <map>
#include <string>
#include <vector>
#include <nlohmann/json.hpp>

#define LOGW(...)
#include "jni_utf.h"
using oh_adapter::JniIntCall;

static JavaVM *vm;
static std::map<std::string, std::string> cache;

static JNIEnv *Env()
{
    void *env = nullptr;
    return vm->GetEnv(&env, JNI_VERSION_1_6) == JNI_OK ? static_cast<JNIEnv *>(env) : nullptr;
}

struct HostBms {
    bool GetBundlesForUid(int32_t uid, std::vector<std::string> &names)
    {
        auto *env = Env();
        const auto bms = env->FindClass("adapter/packagemanager/Bms");
        const auto call = env->GetStaticMethodID(bms, "membersForUid", "(I)Ljava/lang/String;");
        const auto result = static_cast<jstring>(env->CallStaticObjectMethod(bms, call, uid));
        if (env->ExceptionCheck() || result == nullptr) return false;
        const oh_adapter::JniUtf utf(env, result);
        if (utf.c_str() == nullptr) return false;
        auto reply = nlohmann::json::parse(utf.c_str(), nullptr, false);
        if (!reply.is_array()) return false;
        for (const auto &member : reply) {
            if (!member.is_string()) return false;
            names.push_back(member.get<std::string>());
        }
        return !names.empty();
    }

    int32_t GetUidByBundleName(const std::string &name, int32_t userId)
    {
        if (userId != 100) return -1;
        auto *env = Env();
        const auto bms = env->FindClass("adapter/packagemanager/Bms");
        const auto call = env->GetStaticMethodID(bms, "uidOf", "(Ljava/lang/String;)I");
        return env->CallStaticIntMethod(bms, call, env->NewStringUTF(name.c_str()));
    }
};

static int32_t ActiveUserId() { return 100; }

static std::string InfoCacheKey(const char *kind, const std::string &name, int flags)
{
    return std::string(kind) + "/" + name + "/" + std::to_string(flags);
}

static bool InfoCacheGet(const std::string &key, std::string *value)
{
    const auto it = cache.find(key);
    if (it == cache.end()) return false;
    *value = it->second;
    return true;
}

static void InfoCachePut(const std::string &key, const char *, const std::string &, const std::string &value)
{
    cache[key] = value;
}

struct OHBundleMgrClient {
    static OHBundleMgrClient &getInstance()
    {
        static OHBundleMgrClient client;
        return client;
    }

    bool connect() { return true; }
    std::string getGmsPackagesForUid(int32_t uid);
    int32_t getUidByBundleName(const std::string &name);
    HostBms bms;
    HostBms *bundleMgr_ = &bms;
};

#include "pm_client.inc"

extern "C" {
#include "pm_endpoints.inc"
}

extern "C" JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *javaVm, void *)
{
    vm = javaVm;
    auto *env = Env();
    if (!env) return JNI_ERR;
    const auto pm = env->FindClass("adapter/packagemanager/PackageManagerAdapter");
    if (!pm) return JNI_ERR;
    JNINativeMethod methods[] = {
#include "pm_registration.inc"
    };
    return env->RegisterNatives(pm, methods, sizeof(methods) / sizeof(methods[0])) == 0 ? JNI_VERSION_1_6 : JNI_ERR;
}
