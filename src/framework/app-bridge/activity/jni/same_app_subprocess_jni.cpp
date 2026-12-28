/*
 * same_app_subprocess_jni.cpp
 *
 * POSIX process-spawning, reaping, and child-lifecycle natives for
 * adapter.activity.SameAppSubProcessManager (same-APK multi-process services).
 *
 * Uses posix_spawn() (async-signal-safe from a multithreaded ART process) to
 * launch /system/android/bin/app_process64 under the caller's exact same UID,
 * GIDs, OH AccessToken, SELinux domain, and data directory.
 */

#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <jni.h>
#include <spawn.h>
#include <string>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

#if defined(__linux__)
#include <sys/prctl.h>
#endif

extern char** environ;

namespace {

void ThrowIOException(JNIEnv* env, const char* prefix, int err) {
    char buf[256];
    std::snprintf(buf, sizeof(buf), "%s: %s (errno=%d)", prefix, std::strerror(err), err);
    jclass ex = env->FindClass("java/io/IOException");
    if (ex != nullptr) {
        env->ThrowNew(ex, buf);
    }
}

bool CopyJString(JNIEnv* env, jstring s, std::string* out) {
    if (s == nullptr) {
        out->clear();
        return false;
    }
    const char* raw = env->GetStringUTFChars(s, nullptr);
    if (raw == nullptr) {
        out->clear();
        return false;
    }
    out->assign(raw);
    env->ReleaseStringUTFChars(s, raw);
    return true;
}

bool StartsWith(const char* str, const char* prefix) {
    return std::strncmp(str, prefix, std::strlen(prefix)) == 0;
}

std::string EnvKey(const std::string& entry) {
    size_t eq = entry.find('=');
    return eq == std::string::npos ? entry : entry.substr(0, eq);
}

bool ShouldStripInheritedEnv(const char* entry) {
    // Strip zygote/init socket descriptors and any caller CLASSPATH override so
    // the spawned app_process64 starts cleanly against BOOTCLASSPATH.
    return StartsWith(entry, "OHOS_SOCKET_")
            || StartsWith(entry, "ANDROID_SOCKET_")
            || StartsWith(entry, "CLASSPATH=");
}

}  // namespace

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_SameAppSubProcessManager_nativeSpawnSubProcess(
        JNIEnv* env, jclass, jstring jBinary, jobjectArray jArgv, jobjectArray jExtraEnv) {
    std::string binary;
    if (!CopyJString(env, jBinary, &binary) || binary.empty()) {
        ThrowIOException(env, "nativeSpawnSubProcess invalid binary", EINVAL);
        return -1;
    }
    if (jArgv == nullptr) {
        ThrowIOException(env, "nativeSpawnSubProcess null argv", EINVAL);
        return -1;
    }
    const jsize argc = env->GetArrayLength(jArgv);
    if (argc < 1 || argc > 128) {
        ThrowIOException(env, "nativeSpawnSubProcess invalid argv length", EINVAL);
        return -1;
    }

    std::vector<std::string> argvStorage;
    argvStorage.reserve(static_cast<size_t>(argc));
    for (jsize i = 0; i < argc; ++i) {
        jstring item = static_cast<jstring>(env->GetObjectArrayElement(jArgv, i));
        std::string arg;
        bool ok = CopyJString(env, item, &arg);
        if (item != nullptr) env->DeleteLocalRef(item);
        if (!ok) {
            ThrowIOException(env, "nativeSpawnSubProcess null argv entry", EINVAL);
            return -1;
        }
        argvStorage.push_back(std::move(arg));
    }
    std::vector<char*> argvPtrs;
    argvPtrs.reserve(argvStorage.size() + 1);
    for (std::string& s : argvStorage) {
        argvPtrs.push_back(const_cast<char*>(s.c_str()));
    }
    argvPtrs.push_back(nullptr);

    std::vector<std::string> extraEnv;
    std::vector<std::string> extraKeys;
    if (jExtraEnv != nullptr) {
        const jsize extraCount = env->GetArrayLength(jExtraEnv);
        if (extraCount < 0 || extraCount > 128) {
            ThrowIOException(env, "nativeSpawnSubProcess invalid extraEnv length", EINVAL);
            return -1;
        }
        extraEnv.reserve(static_cast<size_t>(extraCount));
        extraKeys.reserve(static_cast<size_t>(extraCount));
        for (jsize i = 0; i < extraCount; ++i) {
            jstring item = static_cast<jstring>(env->GetObjectArrayElement(jExtraEnv, i));
            std::string entry;
            bool ok = CopyJString(env, item, &entry);
            if (item != nullptr) env->DeleteLocalRef(item);
            if (!ok || entry.find('=') == std::string::npos) continue;
            extraKeys.push_back(EnvKey(entry));
            extraEnv.push_back(std::move(entry));
        }
    }

    std::vector<std::string> envStorage;
    if (environ != nullptr) {
        for (char** ep = environ; *ep != nullptr; ++ep) {
            const char* entry = *ep;
            if (ShouldStripInheritedEnv(entry)) continue;
            std::string cur(entry);
            std::string key = EnvKey(cur);
            bool overridden = false;
            for (const std::string& ek : extraKeys) {
                if (ek == key) {
                    overridden = true;
                    break;
                }
            }
            if (!overridden) {
                envStorage.push_back(std::move(cur));
            }
        }
    }
    for (std::string& e : extraEnv) {
        envStorage.push_back(std::move(e));
    }

    std::vector<char*> envPtrs;
    envPtrs.reserve(envStorage.size() + 1);
    for (std::string& s : envStorage) {
        envPtrs.push_back(const_cast<char*>(s.c_str()));
    }
    envPtrs.push_back(nullptr);

    posix_spawnattr_t attr;
    int rc = posix_spawnattr_init(&attr);
    if (rc != 0) {
        ThrowIOException(env, "posix_spawnattr_init failed", rc);
        return -1;
    }

    sigset_t emptyMask;
    sigemptyset(&emptyMask);

    // Use POSIX_SPAWN_SETSIGMASK only (never POSIX_SPAWN_SETSIGDEF): Bionic's
    // posix_spawn runs ApplyAttrs inside vfork(), where sigaction64 routes
    // through ART's libsigchain in the parent's shared address space.
    // execve() resets caught handlers to SIG_DFL per POSIX automatically.
    short flags = POSIX_SPAWN_SETSIGMASK;
    rc = posix_spawnattr_setflags(&attr, flags);
    if (rc == 0) rc = posix_spawnattr_setsigmask(&attr, &emptyMask);
    if (rc != 0) {
        posix_spawnattr_destroy(&attr);
        ThrowIOException(env, "posix_spawnattr configuration failed", rc);
        return -1;
    }

    posix_spawn_file_actions_t actions;
    rc = posix_spawn_file_actions_init(&actions);
    if (rc != 0) {
        posix_spawnattr_destroy(&attr);
        ThrowIOException(env, "posix_spawn_file_actions_init failed", rc);
        return -1;
    }
    // Detach child stdin cleanly so it never competes with parent fd 0.
    rc = posix_spawn_file_actions_addopen(&actions, STDIN_FILENO, "/dev/null", O_RDONLY, 0);
    if (rc != 0) {
        posix_spawn_file_actions_destroy(&actions);
        posix_spawnattr_destroy(&attr);
        ThrowIOException(env, "posix_spawn_file_actions_addopen failed", rc);
        return -1;
    }

    pid_t pid = -1;
    rc = posix_spawn(&pid, binary.c_str(), &actions, &attr, argvPtrs.data(), envPtrs.data());

    posix_spawn_file_actions_destroy(&actions);
    posix_spawnattr_destroy(&attr);

    if (rc != 0 || pid <= 0) {
        ThrowIOException(env, "posix_spawn failed", rc != 0 ? rc : ECHILD);
        return -1;
    }
    return static_cast<jint>(pid);
}

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_SameAppSubProcessManager_nativeWaitPid(
        JNIEnv*, jclass, jint pid, jboolean noHang) {
    if (pid <= 1) return -1;
    int status = 0;
    const int options = noHang ? WNOHANG : 0;
    pid_t rc;
    do {
        rc = waitpid(static_cast<pid_t>(pid), &status, options);
    } while (rc < 0 && errno == EINTR);
    if (rc == 0) return -2;  // Still running (WNOHANG).
    if (rc < 0) return -1;
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    if (WIFSIGNALED(status)) return 128 + WTERMSIG(status);
    return 0;
}

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_SameAppSubProcessManager_nativeKillProcess(
        JNIEnv*, jclass, jint pid, jint sig) {
    // Refuse pid <= 1 so callers can never signal process groups (0, -1) or init (1).
    if (pid <= 1 || sig < 0 || sig >= NSIG) return -EINVAL;
    if (kill(static_cast<pid_t>(pid), sig) != 0) {
        return -errno;
    }
    return 0;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_adapter_activity_SameAppSubProcessManager_nativeInitChildProcess(
        JNIEnv* env, jclass, jstring jProcessName, jint expectedParentPid) {
#if defined(__linux__)
    // Arm unmaskable parent-death signal BEFORE checking getppid() to close the
    // race where the parent died before execve() completed. Use SIGKILL (r5m) so
    // third-party SDKs/RASP blocking or catching SIGTERM can never keep a
    // same-app child alive as an orphan after parent termination.
    (void)prctl(PR_SET_PDEATHSIG, SIGKILL);
    if (expectedParentPid > 1 && getppid() != static_cast<pid_t>(expectedParentPid)) {
        return JNI_FALSE;
    }
    std::string procName;
    if (CopyJString(env, jProcessName, &procName) && !procName.empty()) {
        // Linux PR_SET_NAME keeps at most 15 bytes + NUL; keep the suffix so
        // ":push" / ":remote" remains visible in ps / /proc/<pid>/comm.
        const char* comm = procName.c_str();
        if (procName.size() > 15) {
            comm = procName.c_str() + (procName.size() - 15);
        }
        (void)prctl(PR_SET_NAME, comm, 0, 0, 0);
    }
    return JNI_TRUE;
#else
    (void)env;
    (void)jProcessName;
    if (expectedParentPid > 1 && getppid() != static_cast<pid_t>(expectedParentPid)) {
        return JNI_FALSE;
    }
    return JNI_TRUE;
#endif
}

int register_SameAppSubProcessManager(JNIEnv* env) {
    jclass clazz = env->FindClass("adapter/activity/SameAppSubProcessManager");
    if (clazz == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        return JNI_ERR;
    }
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeSpawnSubProcess"),
          const_cast<char*>("(Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;)I"),
          reinterpret_cast<void*>(
                  Java_adapter_activity_SameAppSubProcessManager_nativeSpawnSubProcess) },
        { const_cast<char*>("nativeWaitPid"),
          const_cast<char*>("(IZ)I"),
          reinterpret_cast<void*>(
                  Java_adapter_activity_SameAppSubProcessManager_nativeWaitPid) },
        { const_cast<char*>("nativeKillProcess"),
          const_cast<char*>("(II)I"),
          reinterpret_cast<void*>(
                  Java_adapter_activity_SameAppSubProcessManager_nativeKillProcess) },
        { const_cast<char*>("nativeInitChildProcess"),
          const_cast<char*>("(Ljava/lang/String;I)Z"),
          reinterpret_cast<void*>(
                  Java_adapter_activity_SameAppSubProcessManager_nativeInitChildProcess) },
    };
    jint rc = env->RegisterNatives(
            clazz, kMethods, static_cast<jint>(sizeof(kMethods) / sizeof(kMethods[0])));
    env->DeleteLocalRef(clazz);
    return rc;
}
