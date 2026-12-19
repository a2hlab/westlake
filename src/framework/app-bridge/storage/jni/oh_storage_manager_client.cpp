/*
 * oh_storage_manager_client.cpp
 *
 * JNI backend for adapter.storage.StorageManagerAdapter (liboh_adapter_bridge.so).
 * Runs IN THE APP PROCESS with the app's uid, so filesystem operations under the
 * app's own OH sandbox succeed with normal permissions.
 *
 * Provides:
 *   nativeResolveAppExternalRoot(bundleName, userId)
 *       -> resolves + creates the app's writable external-storage root inside the
 *          OH sandbox and returns its absolute path (or "" on failure).
 *   nativeMkdirs(path)
 *       -> recursive mkdir of an absolute path the app owns.
 *
 * OH sandbox layout (device-verified, hilog B43-BIND): the per-app data dir is
 *   /data/app/el2/<userId>/base/<bundleName>
 * (el1 fallback /data/app/el1/<bundleName> when el2 is not yet present/unlocked).
 * We hang a dedicated "ext" subdir off it so Android's
 *   {root}/Android/data/<pkg>/files   and   {root}/Android/obb/<pkg>
 * land inside the app's writable sandbox but stay isolated from the app's own
 * private files/.
 *
 * Design: doc/design/sub-service/Storage_Manager_Adapter_design.html (§5.1/§6).
 */

#include <jni.h>

#include <cerrno>
#include <cstring>
#include <string>
#include <sys/stat.h>
#include <sys/types.h>

#include "hilog/log.h"

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_StorageJni"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
namespace {


constexpr mode_t kDirMode = 0770;  // app-owned external data dir

bool IsDir(const std::string& p) {
    struct stat st;
    return ::stat(p.c_str(), &st) == 0 && S_ISDIR(st.st_mode);
}

// Recursive mkdir (like `mkdir -p`).  Returns true if the final dir exists
// afterwards.  Tolerates EEXIST; absolute paths only.
bool MakeDirs(const std::string& path, mode_t mode) {
    if (path.empty() || path[0] != '/') {
        LOGE("MakeDirs: not an absolute path: %{public}s", path.c_str());
        return false;
    }
    std::string acc;
    size_t i = 0;
    while (i < path.size()) {
        size_t slash = path.find('/', i + 1);
        if (slash == std::string::npos) slash = path.size();
        acc = path.substr(0, slash);
        if (!acc.empty() && acc != "/") {
            if (::mkdir(acc.c_str(), mode) != 0 && errno != EEXIST) {
                LOGW("MakeDirs: mkdir(%{public}s) failed errno=%{public}d", acc.c_str(), errno);
                // keep going — a parent may be owned by another uid yet the leaf
                // still creatable; only the final IsDir check decides success.
            }
        }
        i = slash;
    }
    return IsDir(path);
}

std::string JStr(JNIEnv* env, jstring s) {
    if (s == nullptr) return {};
    const char* c = env->GetStringUTFChars(s, nullptr);
    std::string out(c ? c : "");
    if (c) env->ReleaseStringUTFChars(s, c);
    return out;
}

}  // namespace

extern "C" {

JNIEXPORT jstring JNICALL
Java_adapter_storage_StorageManagerAdapter_nativeResolveAppExternalRoot(
        JNIEnv* env, jclass /*clazz*/, jstring jBundleName, jint userId) {
    std::string pkg = JStr(env, jBundleName);
    if (pkg.empty()) {
        LOGW("nativeResolveAppExternalRoot: empty bundleName");
        return env->NewStringUTF("");
    }

    // Primary: el2 per-user base dir (the app data dir; device-verified).
    std::string el2Base = "/data/app/el2/" + std::to_string(userId) + "/base/" + pkg;
    // Fallback: el1 (device-encrypted, available before user unlock).
    std::string el1Base = "/data/app/el1/" + pkg;

    std::string base;
    if (IsDir(el2Base)) {
        base = el2Base;
    } else if (IsDir(el1Base)) {
        base = el1Base;
        LOGW("nativeResolveAppExternalRoot: el2 base missing, using el1 for %{public}s", pkg.c_str());
    } else {
        // Neither present yet — best-effort under el2 (MakeDirs will create it
        // if the app owns the parent).  Honest: if this fails the Java side
        // returns an empty volume list rather than a faked path.
        base = el2Base;
        LOGW("nativeResolveAppExternalRoot: no base dir for %{public}s u%{public}d; trying %{public}s",
             pkg.c_str(), userId, base.c_str());
    }

    std::string ext = base + "/ext";
    if (!MakeDirs(ext, kDirMode)) {
        LOGE("nativeResolveAppExternalRoot: cannot create %{public}s", ext.c_str());
        return env->NewStringUTF("");
    }
    LOGI("nativeResolveAppExternalRoot: %{public}s u%{public}d -> %{public}s",
         pkg.c_str(), userId, ext.c_str());
    return env->NewStringUTF(ext.c_str());
}

JNIEXPORT jboolean JNICALL
Java_adapter_storage_StorageManagerAdapter_nativeMkdirs(
        JNIEnv* env, jclass /*clazz*/, jstring jPath) {
    std::string path = JStr(env, jPath);
    if (path.empty()) return JNI_FALSE;
    bool ok = MakeDirs(path, kDirMode);
    if (!ok) LOGW("nativeMkdirs: failed %{public}s", path.c_str());
    return ok ? JNI_TRUE : JNI_FALSE;
}

}  // extern "C"

// Explicit registration (project startReg convention, direction 2 2026-08-07):
// resolution goes through RegisterNatives; the Java_* long names above remain
// as the implementations.  Called from JNI_OnLoad (OH_BRIDGE_MOD_STORAGE gate).
int register_StorageManagerAdapter(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/storage/StorageManagerAdapter");
    if (env->ExceptionCheck()) env->ExceptionClear();
    if (cls == nullptr) {
        LOGE("register_StorageManagerAdapter: FindClass failed");
        return JNI_ERR;
    }
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeResolveAppExternalRoot"),
          const_cast<char*>("(Ljava/lang/String;I)Ljava/lang/String;"),
          reinterpret_cast<void*>(
              Java_adapter_storage_StorageManagerAdapter_nativeResolveAppExternalRoot) },
        { const_cast<char*>("nativeMkdirs"),
          const_cast<char*>("(Ljava/lang/String;)Z"),
          reinterpret_cast<void*>(
              Java_adapter_storage_StorageManagerAdapter_nativeMkdirs) },
    };
    jint rc = env->RegisterNatives(cls, kMethods,
                                   sizeof(kMethods) / sizeof(kMethods[0]));
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
        LOGE("register_StorageManagerAdapter: RegisterNatives failed rc=%{public}d", rc);
        return rc;
    }
    LOGI("register_StorageManagerAdapter: OK 2 methods");
    return JNI_OK;
}
