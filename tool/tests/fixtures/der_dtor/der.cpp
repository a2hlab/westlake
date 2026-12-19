#include <jni.h>
#include <atomic>
#include <condition_variable>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

#define LOGI(...) ((void)0)
#define LOGW(...) ((void)0)
#define LOGE(...) ((void)0)
static bool failConnection = false, failInit = false;
namespace OHOS {
template<class T> struct sptr : std::shared_ptr<T> {
    sptr() = default;
    sptr(std::nullptr_t) {}
    sptr& operator=(T* p) { this->reset(p); return *this; }
};
constexpr int VSYNC_ERROR_OK = 0;
using VsyncError = int;
namespace AppExecFwk {
struct EventRunner { static EventRunner* Current() { return nullptr; } };
struct EventHandler { explicit EventHandler(EventRunner*) {} };
}
namespace Rosen {
struct IVSyncConnection {};
struct VSyncReceiver {
    struct FrameCallback { void* userData_; void (*callback_)(int64_t, void*); };
    VSyncReceiver(sptr<IVSyncConnection>, void*, std::shared_ptr<AppExecFwk::EventHandler>, const char*) {}
    int Init() { return failInit ? -1 : 0; }
    int GetVSyncPeriod(int64_t& ns) { ns = 16000000; return 0; }
    int RequestNextVSync(FrameCallback cb) { scheduled = cb; return 0; }
    static thread_local FrameCallback scheduled;
};
thread_local VSyncReceiver::FrameCallback VSyncReceiver::scheduled{};
}
}
static auto OhCreateVsyncConnection(const char*) {
    OHOS::sptr<OHOS::Rosen::IVSyncConnection> out;
    if (failConnection) return out;
    out = new OHOS::Rosen::IVSyncConnection;
    return out;
}

// A failing assertion can leave another thread blocked on the test gate.
[[noreturn]] static void fail(const char* tag) {
    std::fprintf(stderr, "DER_ASSERT %s\n", tag);
    std::fflush(stderr);
    std::_Exit(21);
}
#define CHECK(x, tag) do { if (!(x)) fail(tag); } while (false)
namespace oh_adapter { bool oh_sc_free_if_ours(void*) { return false; } }
using Init = jlong (*)(JNIEnv*, jclass, jobject, jobject, jobject, jint, jlong);
using Getter = jlong (*)(JNIEnv*, jclass);
using Schedule = void (*)(JNIEnv*, jclass, jlong);
using Finalizer = void (*)(void*);
using Apply = void (*)(JNIEnv*, jclass, jlong, jlong);
static std::atomic<int> refs{0}, deletes{0}, javaCalls{0}, javaReturns{0};
static std::atomic<int> fieldRounds{0}, javaRounds{0};
static std::atomic<int> vedWrites{0};
static thread_local bool attached = true;
static thread_local bool pending;
static thread_local std::string attachTrace;
static bool failGlobal;
static std::string resolvedExceptionClass, thrownClass, thrownMessage;
static int throws;
static jlong reentrantHandle;
static bool reentered;
enum class Pause { None, FieldLookup, JavaCallback, AfterFindReceiver };
static struct {
    Pause at;
    bool paused, resume, waiting, returned;
    int writesAtReturn, callsAtReturn, javaReturnsAtReturn;
} interleaving;
static thread_local int writesBeforeVsyncData;
static std::mutex gate;
static std::condition_variable wake;
static void pauseCallback(Pause point) {
    std::unique_lock<std::mutex> lock(gate);
    if (interleaving.at == point) {
        interleaving.paused = true;
        wake.notify_all();
        wake.wait(lock, [] { return interleaving.resume; });
    }
}
static int fault, derRegistrations, aospCalls;
static void* aospPointer;
static _jobject original, weak, strong, ved, timelines, timeline;
static _jclass clazz, narClass, exceptionClass;
static std::map<std::string, void*> natives;
static JNIEnv env;
static JavaVM vm;
static void apply(jlong ptr, Finalizer finalizer);

template <typename Predicate>
static void observeDisposeWait(std::condition_variable& cv, std::unique_lock<std::mutex>& lock,
                               Predicate ready) {
    cv.wait(lock, [&] {
        const bool canReturn = ready();
        if (!canReturn) {
            std::lock_guard<std::mutex> observe(gate);
            interleaving.waiting = true;
            wake.notify_all();
        }
        return canReturn;
    });
}

#ifdef DER_OLD_STATIC_REGISTRY
static bool rejectOldRegistration;
static auto registryField = reinterpret_cast<jfieldID>(3);
static int fakeRegistrar(JNIEnv*) { return JNI_OK; }
static void* openRuntime(const char* name, int flags) {
    CHECK(std::strcmp(name, "libandroid_runtime.so") == 0 &&
          flags == (RTLD_NOW | RTLD_NOLOAD), "DER_OLD_DLOPEN");
    return &original;
}
static void* findRegistrar(void* handle, const char* name) {
    CHECK(handle == &original &&
          std::strcmp(name, "_ZN7android42register_android_view_DisplayEventReceiverEP7_JNIEnv") == 0,
          "DER_OLD_DLSYM");
    return reinterpret_cast<void*>(&fakeRegistrar);
}
static int closeRuntime(void* handle) {
    CHECK(handle == &original, "DER_OLD_DLCLOSE");
    return 0;
}
#define dlopen openRuntime
#define dlsym findRegistrar
#define dlclose closeRuntime
#endif

namespace oh_adapter {
int register_NarFreeGuard(JNIEnv*);
int register_DisplayEventReceiverBridge(JNIEnv*);
bool oh_nar_free_guard_installed();
bool oh_der_free_if_ours(void*);
}

static std::atomic<bool> der_test_observe_find_pause{false};
static std::atomic<int> disposedCallbackRegistrations{0};
static void observeActiveCallbackRegistration() {
    if (der_test_observe_find_pause) ++disposedCallbackRegistrations;
}
#include "der_under_test.cpp"

#ifdef DER_OLD_STATIC_REGISTRY
#undef dlopen
#undef dlsym
#undef dlclose
#else
static const char* failedRegistration;
static void noteRegistrationError(const char*, const char* name) {
    CHECK(failedRegistration == nullptr, "DER5A_MULTIPLE_REGISTRATION_FAILURES");
    failedRegistration = name;
}
#include "registration_under_test.cpp"
#endif

static void sentinel(void*) {
    std::fputs("DER_OLD_AOSP_FINALIZER\n", stderr);
    std::raise(SIGSEGV);
}

static void aospFree(void* ptr) {
    ++aospCalls;
    aospPointer = ptr;
}

static void setup() {
    static JNINativeInterface jni{};
    static JNIInvokeInterface invoke{};
    natives["nativeInit"] = &original;
    env.functions = &jni;
    vm.functions = &invoke;
    invoke.GetEnv = [](JavaVM*, void** p, jint) -> jint { *p = attached ? &env : nullptr; return attached ? JNI_OK : JNI_EDETACHED; };
    invoke.AttachCurrentThread = [](JavaVM*, JNIEnv** p, void*) -> jint { attached = true; attachTrace += 'A'; *p = &env; return JNI_OK; };
    invoke.DetachCurrentThread = [](JavaVM*) -> jint { attached = false; attachTrace += 'T'; return JNI_OK; };
    jni.GetJavaVM = [](JNIEnv*, JavaVM** p) -> jint { *p = &vm; return JNI_OK; };
    jni.PushLocalFrame = [](JNIEnv*, jint) -> jint { return JNI_OK; };
    jni.PopLocalFrame = [](JNIEnv*, jobject obj) { return obj; };
    jni.FindClass = [](JNIEnv*, const char* name) -> jclass {
        if (std::strcmp(name, "libcore/util/NativeAllocationRegistry") == 0) return &narClass;
        if (std::strncmp(name, "java/lang/", 10) == 0 && std::strcmp(name, "java/lang/Class") != 0) {
            resolvedExceptionClass = name;
            return &exceptionClass;
        }
        return &clazz;
    };
    jni.SetStaticObjectField = [](JNIEnv*, jclass target, jfieldID field, jobject value) {
#ifdef DER_OLD_STATIC_REGISTRY
        CHECK(target == &clazz && field == registryField && value == &strong, "DER_OLD_WRONG_SETTER");
        std::fputs("DER_OLD_ART17_STATIC_FINAL_SETTER_REACHED\n", stderr);
        std::fflush(stderr);
        std::_Exit(22);
#else
        (void)target; (void)field; (void)value;
        fail("DER_UNEXPECTED_STATIC_WRITE");
#endif
    };
    jni.GetStaticFieldID = [](JNIEnv*, jclass, const char* name, const char* signature) -> jfieldID {
#ifdef DER_OLD_STATIC_REGISTRY
        CHECK(std::strcmp(name, "sNativeAllocationRegistry") == 0 &&
              std::strcmp(signature, "Llibcore/util/NativeAllocationRegistry;") == 0,
              "DER_OLD_WRONG_FIELD");
        return rejectOldRegistration ? nullptr : registryField;
#else
        (void)name; (void)signature;
        return reinterpret_cast<jfieldID>(1);
#endif
    };
    jni.GetStaticObjectField = [](JNIEnv*, jclass, jfieldID) -> jobject { return &original; };
    jni.CallStaticObjectMethodV = [](JNIEnv*, jclass, jmethodID, va_list) -> jobject { return &strong; };
    jni.GetObjectClass = [](JNIEnv*, jobject obj) -> jclass {
        CHECK(obj == &strong || obj == &ved || obj == &timeline, "DER4_JAVA_OBJECT");
        return &clazz;
    };
    jni.GetFieldID = [](JNIEnv*, jclass, const char* name, const char*) -> jfieldID {
        if (std::strcmp(name, "mVsyncEventData") == 0) {
            writesBeforeVsyncData = vedWrites;
            pauseCallback(Pause::FieldLookup);
        }
        return reinterpret_cast<jfieldID>(std::strcmp(name, "frameTimelines") == 0 ? 2 : 1);
    };
    jni.GetObjectField = [](JNIEnv*, jobject, jfieldID field) -> jobject { return field == reinterpret_cast<jfieldID>(2) ? &timelines : &ved; };
    jni.GetArrayLength = [](JNIEnv*, jarray) -> jsize { return 1; };
    jni.GetObjectArrayElement = [](JNIEnv*, jobjectArray, jsize) -> jobject { return &timeline; };
    jni.SetIntField = [](JNIEnv*, jobject, jfieldID, jint) { ++vedWrites; };
    jni.SetLongField = [](JNIEnv*, jobject, jfieldID, jlong) { ++vedWrites; };
    jni.GetMethodID = [](JNIEnv*, jclass, const char* name, const char*) -> jmethodID {
        if (std::strcmp(name, "dispatchVsync") == 0) return reinterpret_cast<jmethodID>(2);
        return reinterpret_cast<jmethodID>(1);
    };
    jni.CallObjectMethodV = [](JNIEnv*, jobject obj, jmethodID method, va_list) -> jobject {
        if (obj == &clazz) return nullptr;  // Boot class loader for the r2 negative control.
        CHECK(obj == &weak && method == reinterpret_cast<jmethodID>(1), "DER4_WEAK_GET");
        return &strong;
    };
    jni.CallVoidMethodV = [](JNIEnv*, jobject obj, jmethodID method, va_list) {
        CHECK(obj == &strong && method == reinterpret_cast<jmethodID>(2), "DER4_JAVA_DISPATCH");
        CHECK(vedWrites > writesBeforeVsyncData, "DER4_VSYNC_DATA_BEFORE_JAVA");
        ++javaCalls;
        pauseCallback(Pause::JavaCallback);
        if (reentrantHandle) {
            apply(reentrantHandle, sentinel);
            reentered = true;
        }
        ++javaReturns;
    };
    jni.GetStaticMethodID = [](JNIEnv*, jclass, const char* method, const char*) -> jmethodID {
        if (fault == 2 && std::strcmp(method, "nativeInit") == 0) { pending = true; return nullptr; }
        return reinterpret_cast<jmethodID>(1);
    };
    jni.ExceptionCheck = [](JNIEnv*) -> jboolean { return pending; };
    jni.ExceptionClear = [](JNIEnv*) { pending = false; };
    jni.ExceptionDescribe = [](JNIEnv*) {};
    jni.ThrowNew = [](JNIEnv*, jclass type, const char* message) -> jint {
        thrownClass = type == &exceptionClass ? resolvedExceptionClass : "";
        thrownMessage = message ? message : "";
        ++throws;
        pending = true;
        return JNI_OK;
    };
    jni.RegisterNatives = [](JNIEnv*, jclass target, const JNINativeMethod* methods, jint count) -> jint {
        if (target == &narClass && fault == 1) { pending = true; return JNI_ERR; }
        if (target == &narClass && fault == 3) { pending = true; return JNI_OK; }
        if (target == &clazz) {
            ++derRegistrations;
            CHECK(count == 4 && std::strcmp(methods[count - 1].name, "nativeInit") == 0,
                  "DER2_ALLOCATOR_LAST");
        }
        for (int i = 0; i < count; ++i) natives[methods[i].name] = methods[i].fnPtr;
        return JNI_OK;
    };
    jni.NewGlobalRef = [](JNIEnv*, jobject obj) -> jobject {
        if (failGlobal) return nullptr;
        ++refs;
        return obj;
    };
    jni.DeleteGlobalRef = [](JNIEnv*, jobject obj) {
        CHECK(obj == &weak && attached && refs.fetch_sub(1) > 0, "DER3_GLOBAL_REF");
        attachTrace += 'D';
        ++deletes;
    };
    jni.NewLocalRef = [](JNIEnv*, jobject obj) -> jobject {
        CHECK(obj == &weak && refs.load() == 1, "DER4_USE_AFTER_FREE");
        return obj;
    };
    jni.DeleteLocalRef = [](JNIEnv*, jobject) {};
}

static jlong create() {
    return reinterpret_cast<Init>(natives.at("nativeInit"))(&env, &clazz, &weak, nullptr, nullptr, 0, 0);
}

static void apply(jlong ptr, Finalizer finalizer = sentinel) {
    const auto method = reinterpret_cast<Apply>(natives.at("applyFreeFunction"));
    method(&env, &narClass, reinterpret_cast<jlong>(finalizer), ptr);
}

static auto schedule(jlong ptr) {
    OHOS::Rosen::VSyncReceiver::scheduled = {};
    reinterpret_cast<Schedule>(natives.at("nativeScheduleVsync"))(&env, &clazz, ptr);
    const auto cb = OHOS::Rosen::VSyncReceiver::scheduled;
    CHECK(cb.callback_ && cb.userData_, "DER4_CALLBACK_ID");
    return cb;
}

#ifndef DER_OLD_STATIC_REGISTRY
static bool tablesEmpty() {
    return oh_adapter::g_byPtr.empty() && oh_adapter::g_byVsyncId.empty();
}

static void disposedBeforeLock() {
    interleaving = {};
    const auto ptr = create();
    const auto cb = schedule(ptr);
    const auto beforeWrites = vedWrites.load();
    const auto beforeCalls = javaCalls.load();
    const auto beforeReturns = javaReturns.load();
    const auto beforeDeletes = deletes.load();
    auto receiver = oh_adapter::FindReceiverByPtr(
        reinterpret_cast<void*>(static_cast<uintptr_t>(ptr)));
    CHECK(receiver != nullptr, "DER4_RECEIVER_PRESENT");
    disposedCallbackRegistrations = 0;
    der_test_observe_find_pause = true;
    interleaving.at = Pause::AfterFindReceiver;
    std::thread vsync([&] { cb.callback_(8, cb.userData_); });
    {
        std::unique_lock<std::mutex> lock(gate);
        wake.wait(lock, [] { return interleaving.paused; });
    }
    apply(ptr);
    CHECK(oh_adapter::g_byPtr.empty() && oh_adapter::g_byVsyncId.empty(), "DER4_DISPOSED_BEFORE_LOCK_APPLIED");
    {
        std::lock_guard<std::mutex> lock(gate);
        interleaving.resume = true;
        wake.notify_all();
    }
    vsync.join();
    der_test_observe_find_pause = false;
    interleaving.at = Pause::None;
    {
        std::lock_guard<std::mutex> lock(receiver->stateMutex);
        CHECK(receiver->disposed && receiver->activeThreads.empty(),
              "DER4_DISPOSED_BEFORE_LOCK_STATE");
    }
    receiver.reset();
    CHECK(refs == 0 && deletes == beforeDeletes + 1 && tablesEmpty(),
          "DER4_DISPOSED_BEFORE_LOCK_CLEAN");
    if (vedWrites != beforeWrites || javaCalls != beforeCalls || javaReturns != beforeReturns) {
        std::fprintf(stderr, "DER4_AFTER_DISPOSE vedWrites=%d javaCalls=%d javaReturns=%d\n",
                     vedWrites.load() - beforeWrites, javaCalls.load() - beforeCalls,
                     javaReturns.load() - beforeReturns);
        fail("DER4_DISPOSED_BEFORE_LOCK");
    }
    CHECK(disposedCallbackRegistrations == 0, "DER4_DISPOSED_CALLBACK_REGISTERED");
    std::puts("DER4 disposed-before-state-lock rejected callback; activeThreads registrations=0");
}

static void race(int startBranch) {
    for (int i = 0; i < 2000; ++i) {
        interleaving = {};
        const auto ptr = create();
        const auto cb = schedule(ptr);
        auto receiver = oh_adapter::FindReceiverByPtr(
            reinterpret_cast<void*>(static_cast<uintptr_t>(ptr)));
        CHECK(receiver != nullptr, "DER4_RECEIVER_PRESENT");
        cb.callback_(1, cb.userData_);
        const auto beforeWrites = vedWrites.load();
        const auto beforeCalls = javaCalls.load();
        const auto beforeReturns = javaReturns.load();
        interleaving.at = (i + startBranch) % 2 == 0 ? Pause::FieldLookup : Pause::JavaCallback;
        std::thread vsync([&] { cb.callback_(2, cb.userData_); });
        {
            std::unique_lock<std::mutex> lock(gate);
            wake.wait(lock, [] { return interleaving.paused; });
        }
        std::thread disposer([&] {
            apply(ptr);
            const int writesAtReturn = vedWrites.load();
            const int callsAtReturn = javaCalls.load();
            const int javaReturnsAtReturn = javaReturns.load();
            std::lock_guard<std::mutex> lock(gate);
            interleaving.writesAtReturn = writesAtReturn;
            interleaving.callsAtReturn = callsAtReturn;
            interleaving.javaReturnsAtReturn = javaReturnsAtReturn;
            interleaving.returned = true;
            wake.notify_all();
        });
        bool sawWait;
        {
            std::unique_lock<std::mutex> lock(gate);
            // A false production predicate means dispose has entered its CV wait.
            // The no-wait mutant takes the other branch and returns before we release JNI.
            wake.wait(lock, [] { return interleaving.waiting || interleaving.returned; });
            CHECK(refs == 1, "DER4_PIN_IN_FLIGHT");
            CHECK(javaReturns == beforeReturns, "DER4_CALLBACK_PAUSED");
            if (interleaving.at == Pause::FieldLookup) {
                ++fieldRounds;
                CHECK(vedWrites == beforeWrites && javaCalls == beforeCalls, "DER4_PAUSE_BEFORE_JNI");
            } else {
                ++javaRounds;
                CHECK(vedWrites > beforeWrites && javaCalls == beforeCalls + 1, "DER4_PAUSE_IN_JAVA");
            }
            sawWait = interleaving.waiting && !interleaving.returned;
        }
        if (sawWait) {
            // The false-predicate hook runs under stateMutex. Acquire it here
            // while the callback is paused to prove wait() actually released it.
            std::lock_guard<std::mutex> lock(receiver->stateMutex);
            CHECK(receiver->disposed && !receiver->activeThreads.empty(),
                  "DER4_STATE_WHILE_WAITING");
        }
        receiver.reset();
        {
            std::lock_guard<std::mutex> lock(gate);
            interleaving.resume = true;
            wake.notify_all();
        }
        vsync.join();
        disposer.join();
        CHECK(vedWrites > beforeWrites && javaCalls == beforeCalls + 1, "DER4_CALLBACK_RAN");
        const int lateWrites = vedWrites - interleaving.writesAtReturn;
        const int lateCalls = javaCalls - interleaving.callsAtReturn;
        const int lateReturns = javaReturns - interleaving.javaReturnsAtReturn;
        if (lateWrites || lateCalls || lateReturns) {
            std::fprintf(stderr, "DER4_AFTER_DISPOSE vedWrites=%d javaCalls=%d javaReturns=%d\n",
                         lateWrites, lateCalls, lateReturns);
            fail("DER4_DISPOSE_EARLY");
        }
        CHECK(interleaving.javaReturnsAtReturn == beforeReturns + 1, "DER4_JAVA_RETURNED_AFTER_DISPOSE");
        CHECK(sawWait, "DER4_WAIT_NOT_OBSERVED");
        CHECK(refs == 0 && tablesEmpty(), "DER4_RELEASE_AFTER_CALLBACK");

        interleaving.at = Pause::None;
        const auto next = create();
        const auto current = schedule(next);
        CHECK(current.userData_ != cb.userData_, "DER4_CALLBACK_ID_REUSED");
        const auto beforeLateWrites = vedWrites.load();
        const auto beforeLateCalls = javaCalls.load();
        cb.callback_(3, cb.userData_);
        CHECK(vedWrites == beforeLateWrites && javaCalls == beforeLateCalls, "DER4_STALE_CALLBACK");
        apply(next);
    }
    CHECK(refs == 0 && deletes == 4000, "DER4_FINAL_REFS");
    std::printf("DER4 observed wait branches field=%d java=%d; post-dispose vedWrites=0 javaCalls=0 javaReturns=0\n", fieldRounds.load(), javaRounds.load());
}

static void reentrantDispose() {
    const auto beforeCalls = javaCalls.load();
    const auto beforeDeletes = deletes.load();
    reentered = false;
    reentrantHandle = create();
    const auto cb = schedule(reentrantHandle);
    cb.callback_(4, cb.userData_);
    CHECK(reentered && javaCalls == beforeCalls + 1, "DER4_REENTER_RETURNED");
    CHECK(refs == 0 && deletes == beforeDeletes + 1 && tablesEmpty(), "DER4_REENTER_RELEASED");
    reentrantHandle = 0;
    std::puts("DER4 same-thread disposal returned and released both registries");
}

static void expectInitFailure(const char* tag, const char* message) {
    pending = false;
    thrownClass.clear();
    thrownMessage.clear();
    throws = 0;
    const auto handle = create();
    CHECK(handle == 0 && refs == 0 && tablesEmpty() && pending && throws == 1 &&
          thrownClass == "java/lang/RuntimeException" && thrownMessage == message, tag);
    std::printf("%s handle=0 refs=0 byPtr=0 byVsyncId=0 class=%s message=%s\n",
                tag, thrownClass.c_str(), thrownMessage.c_str());
}
#endif

int main(int argc, char** argv) {
    setup();
#ifdef DER_OLD_STATIC_REGISTRY
    CHECK(argc == 2, "DER_OLD_USAGE");
    rejectOldRegistration = std::strcmp(argv[1], "reject") == 0;
    if (oh_adapter::register_DisplayEventReceiverBridge(&env) != JNI_OK) {
        std::fputs("DER_OLD_REGISTRATION_REJECTED\n", stderr);
        return 23;
    }
    fail("DER_OLD_SETTER_NOT_REACHED");
#else
    CHECK(argc == 2 || argc == 3, "usage");
    const int test = std::atoi(argv[1]);
    CHECK(argc == 2 || (test == 4 && (std::strcmp(argv[2], "0") == 0 || std::strcmp(argv[2], "1") == 0)),
          "DER4_START_BRANCH");
    if (test == 2) {
        const auto reject = [] {
            CHECK(oh_adapter::register_DisplayEventReceiverBridge(&env) == JNI_ERR &&
                  natives.at("nativeInit") == &original && derRegistrations == 0 && !pending,
                  "DER2_FAIL_CLOSED");
        };
        reject();
        for (int mode : {1, 3}) {
            fault = mode;
            CHECK(oh_adapter::register_NarFreeGuard(&env) == JNI_ERR &&
                  !oh_adapter::oh_nar_free_guard_installed() && !pending, "DER2_GUARD_FAILED");
            reject();
        }
        fault = 0;
        CHECK(oh_adapter::register_NarFreeGuard(&env) == JNI_OK, "DER2_GUARD_INSTALL");
        fault = 2;
        reject();
        return 0;
    }
    if (test == 7) {
        CHECK(JNI_OnLoad(&vm, nullptr) == JNI_VERSION_1_6, "DER5A_LOAD_RESULT");
        CHECK(oh_adapter::oh_nar_free_guard_installed(), "DER5A_NAR_NOT_RUN");
        if (failedRegistration && std::strcmp(failedRegistration, "register_DisplayEventReceiverBridge") == 0 &&
            natives.at("nativeInit") == &original && derRegistrations == 0) {
            fail("DER5A_REGISTRATION_ORDER");
        }
        CHECK(!failedRegistration && natives.at("nativeInit") != &original && derRegistrations == 1,
              "DER5A_REGISTRATION_RESULT");
        std::puts("DER5A registration installed NAR and DER in production table order");
        return 0;
    }
    CHECK(oh_adapter::register_NarFreeGuard(&env) == JNI_OK, "DER1_NAR_GUARD");
    CHECK(oh_adapter::register_DisplayEventReceiverBridge(&env) == JNI_OK, "DER1_REGISTER_DER");
    if (test == 4) {
        race(argc == 3 ? std::atoi(argv[2]) : 0);
        reentrantDispose();
        disposedBeforeLock();
        return 0;
    }
    if (test == 6) {
        failGlobal = true;
        expectInitFailure("DER6_NO_ZOMBIE", "Could not retain DisplayEventReceiver reference");
        failGlobal = false;
        failConnection = true;
        expectInitFailure("DER6_NO_CONNECTION", "Failed to initialize display event receiver");
        failConnection = false;
        failInit = true;
        expectInitFailure("DER6_INIT_FAILED", "Failed to initialize display event receiver");
        return 0;
    }
    const auto ptr = create();
    CHECK(ptr > 3, "DER1_HEAP_PTR");
    auto raw = reinterpret_cast<void*>(static_cast<uintptr_t>(ptr));
    if (test == 1) {
        std::thread cleaner([&] { apply(ptr); });
        cleaner.join();
        auto external = std::make_unique<int>(3);
        apply(reinterpret_cast<jlong>(external.get()), aospFree);
        CHECK(aospPointer == external.get() && aospCalls == 1, "DER1_AOSP_HEAP_PASSTHROUGH");
        apply(1, aospFree);
        CHECK(aospPointer == reinterpret_cast<void*>(1) && aospCalls == 2, "DER1_AOSP_SMALL_PASSTHROUGH");
    } else if (test == 5) {
        std::thread cleaner([&] {
            attached = false;
            apply(ptr);
            CHECK(!attached && attachTrace == "ADT" && refs == 0, "DER5_ATTACH_DELETE_DETACH");
        });
        cleaner.join();
    } else {
        const auto getter = reinterpret_cast<Getter>(natives.at("nativeGetDisplayEventReceiverFinalizer"));
        const auto finalizer = reinterpret_cast<Finalizer>(getter(&env, &clazz));
        CHECK(finalizer, "DER6_FINALIZER_POINTER");
        finalizer(raw);
        finalizer(raw);
        finalizer(nullptr);
        finalizer(reinterpret_cast<void*>(0xdeadbeef));
        CHECK(!oh_adapter::oh_der_free_if_ours(raw), "DER3_EXACTLY_ONCE");
    }
    CHECK(refs == 0 && deletes == 1, "DER3_EXACTLY_ONCE");
#endif
}
