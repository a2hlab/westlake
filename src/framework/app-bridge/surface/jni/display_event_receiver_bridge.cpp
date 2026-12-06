/*
 * display_event_receiver_bridge.cpp
 *
 * AOSP android.view.DisplayEventReceiver JNI override — the frame clock.
 *
 * WHY (device evidence, 2026-08-07 LIFECYCLE_TIMEOUT hunt): AOSP's own
 * nativeInit builds a SurfaceFlinger DisplayEventDispatcher
 * (core/jni/android_view_DisplayEventReceiver.cpp:291 -> DisplayEventReceiver
 * .cpp:39 ComposerServiceAIDL::getComposerService()), which blocks forever on
 * a service OH does not have.  Three watchdog samples 1.5 s apart showed the
 * identical frame, state RUNNABLE, inside ViewRootImpl.<init> ->
 * Choreographer.getInstance(); AMS then killed the app with APP_FREEZE.
 *
 * WHAT: the OH frame clock replaces it — REAL hardware vsync, not a timer:
 *   RS CREATE_VSYNC_CONNECTION (raw wire call, liboh_kit_rs patch 0021)
 *     -> IVSyncConnection
 *     -> OHOS::Rosen::VSyncReceiver (liboh_kit_vsync)
 *     -> RequestNextVSync(FrameCallback)
 *     -> Java DisplayEventReceiver.dispatchVsync(ts, displayId, frame)
 *
 * Semantics deliberately mirrored from AOSP:
 *   - nativeScheduleVsync is ONE-SHOT (AOSP: "if called multiple times in one
 *     frame only the last callback fires"); OH RequestNextVSync is one-shot
 *     too, so the mapping is 1:1.
 *   - DisplayEventReceiver treats a zero nativeInit result as failure.
 *   - the receiver is created on the caller's Looper thread and its callback
 *     is delivered on that same thread by the OH EventHandler, matching what
 *     Choreographer expects (AOSP delivers on the MessageQueue's thread).
 */

#include <jni.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <ctime>
#include <memory>
#include <mutex>
#include <pthread.h>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

#include "event_handler.h"
#include "event_runner.h"
#include "oh_vsync_connection.h"   // RS token + CREATE_VSYNC_CONNECTION, shared with the NDK clock
#include "vsync_receiver.h"

#include "hilog/log.h"

#undef LOG_DOMAIN
#undef LOG_TAG
static constexpr const char* DER_TAG = "OH_DisplayEventBridge";
#define LOG_TAG "OH_DisplayEventBridge"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define DER_LOGI(...) LOGI(__VA_ARGS__)
#define DER_LOGW(...) LOGW(__VA_ARGS__)
#define DER_LOGE(...) LOGE(__VA_ARGS__)

namespace oh_adapter {
bool oh_nar_free_guard_installed();
bool oh_der_free_if_ours(void* ptr);

namespace {

constexpr int64_t kDefaultPeriodNs = 16666667;  // 60 Hz fallback for the period

JavaVM* g_vm = nullptr;

struct OhDisplayEventReceiver {
    ~OhDisplayEventReceiver()
    {
        if (receiverWeak == nullptr || g_vm == nullptr) return;
        JNIEnv* env = nullptr;
        const jint status = g_vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6);
        const bool attachedHere = status == JNI_EDETACHED;
        if (attachedHere && g_vm->AttachCurrentThread(&env, nullptr) != JNI_OK) {
            DER_LOGE("could not attach to release DisplayEventReceiver global ref");
            return;
        }
        if (status != JNI_OK && !attachedHere) return;
        env->DeleteGlobalRef(receiverWeak);
        receiverWeak = nullptr;
        if (attachedHere) g_vm->DetachCurrentThread();
    }

    std::mutex receiverMutex;
    OHOS::sptr<OHOS::Rosen::VSyncReceiver> receiver;
    jobject receiverWeak = nullptr;     // WeakReference<DisplayEventReceiver>
    std::atomic<int32_t> frameCount{0};
    uint64_t vsyncId = 0;
    int64_t periodNs = kDefaultPeriodNs;
    std::mutex stateMutex;
    std::condition_variable stateCv;
    bool disposed = false;
    std::vector<std::thread::id> activeThreads;
};

using Handle = uint64_t;
static_assert(sizeof(uintptr_t) >= sizeof(Handle));
std::mutex g_receiversMutex;
std::unordered_map<void*, std::shared_ptr<OhDisplayEventReceiver>> g_byPtr;
std::unordered_map<Handle, std::shared_ptr<OhDisplayEventReceiver>> g_byVsyncId;
std::atomic<Handle> g_nextVsyncId{1};

std::shared_ptr<OhDisplayEventReceiver> FindReceiver(Handle handle)
{
    std::lock_guard<std::mutex> lock(g_receiversMutex);
    const auto it = g_byVsyncId.find(handle);
    return it == g_byVsyncId.end() ? nullptr : it->second;
}

std::shared_ptr<OhDisplayEventReceiver> FindReceiverByPtr(void* ptr)
{
    std::lock_guard<std::mutex> lock(g_receiversMutex);
    const auto it = g_byPtr.find(ptr);
    return it == g_byPtr.end() ? nullptr : it->second;
}

}  // namespace

bool oh_der_free_if_ours(void* ptr)
{
    if (ptr == nullptr) return false;
    std::shared_ptr<OhDisplayEventReceiver> der;
    {
        std::lock_guard<std::mutex> lock(g_receiversMutex);
        const auto it = g_byPtr.find(ptr);
        if (it == g_byPtr.end()) return false;
        der = it->second;
        g_byPtr.erase(it);
        g_byVsyncId.erase(der->vsyncId);
    }
    OHOS::sptr<OHOS::Rosen::VSyncReceiver> receiver;
    {
        std::lock_guard<std::mutex> lock(der->receiverMutex);
        receiver = der->receiver;
        der->receiver = nullptr;
    }
    {
        std::unique_lock<std::mutex> lock(der->stateMutex);
        der->disposed = true;
        const auto self = std::this_thread::get_id();
        der->stateCv.wait(lock, [&] {
            return std::all_of(der->activeThreads.begin(), der->activeThreads.end(),
                               [&](std::thread::id tid) { return tid == self; });
        });
    }
    // OH teardown and JNI ref release are both outside the registry lock.
    return true;
}

namespace {

void OhDisplayEventReceiverFinalizer(void* ptr)
{
    (void)oh_der_free_if_ours(ptr);
}

// ----------------------------------------------------------------------------
// ART attach discipline for the OH vsync callback thread.
//
// The callback runs on OH's own long-lived vsync thread (OS_VSyncThread), not
// on a thread we create.  Attaching and detaching around every pulse is what
// the Direction-1 implementation started with, and sustained load turned it
// into an ART CheckJNI fatal abort -- so the thread is attached ONCE, named so
// it is identifiable in traces, and left attached for the process lifetime.
//
// The safety net for "OH tears its vsync thread down" is a pthread_key
// destructor: it fires on thread exit and detaches, which is the only moment
// a detach is actually correct.  Without it a destroyed-but-still-attached
// thread leaves a dangling ART thread record.
// ----------------------------------------------------------------------------
pthread_key_t g_detachKey;
std::once_flag g_detachKeyOnce;

void DetachOnThreadExit(void* /*value*/)
{
    if (g_vm != nullptr) g_vm->DetachCurrentThread();
}

JNIEnv* EnsureAttachedForVsync()
{
    if (g_vm == nullptr) return nullptr;
    JNIEnv* env = nullptr;
    jint rc = g_vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6);
    if (rc == JNI_OK) return env;             // already attached - the steady state
    if (rc != JNI_EDETACHED) return nullptr;  // JNI_EVERSION or worse: do not guess

    JavaVMAttachArgs args;
    args.version = JNI_VERSION_1_6;
    args.name    = const_cast<char*>("DER-vsync-oh");
    args.group   = nullptr;
    if (g_vm->AttachCurrentThread(&env, &args) != JNI_OK) return nullptr;

    std::call_once(g_detachKeyOnce, []() {
        pthread_key_create(&g_detachKey, DetachOnThreadExit);
    });
    // Any non-null value: the destructor only cares that a value is set.
    pthread_setspecific(g_detachKey, reinterpret_cast<void*>(1));
    return env;
}

// Mirror of AOSP android_view_DisplayEventReceiver.cpp:172-207.  The Java
// dispatchVsync(J,J,I) overload (DisplayEventReceiver.java:331) does not carry
// its payload as an argument -- it reads the receiver's own mVsyncEventData
// field, which native is expected to have filled in immediately beforehand.
// Choreographer$FrameData.update (Choreographer.java:1170) throws
// IllegalArgumentException when frameTimelinesLength is 0, so a pulse
// delivered without this step kills the frame loop.
//
// OH has no SurfaceFlinger frame-timeline choice list: the RS vsync callback
// carries one timestamp and one period, nothing more.  We therefore publish
// exactly one timeline (length 1, preferred index 0) derived from that pulse
// rather than fabricating the 7-deep choice array AOSP receives from SF --
// the data is real, just narrower than on Android.
bool PopulateVsyncEventData(JNIEnv* env, jobject vedObj, int64_t timestampNs,
                            int64_t periodNs, int64_t vsyncId)
{
    if (vedObj == nullptr) return false;
    jclass vedCls = env->GetObjectClass(vedObj);
    if (vedCls == nullptr) return false;

    jfieldID fPreferred = env->GetFieldID(vedCls, "preferredFrameTimelineIndex", "I");
    jfieldID fLength    = env->GetFieldID(vedCls, "frameTimelinesLength", "I");
    jfieldID fInterval  = env->GetFieldID(vedCls, "frameInterval", "J");
    jfieldID fTimelines = env->GetFieldID(
        vedCls, "frameTimelines",
        "[Landroid/view/DisplayEventReceiver$VsyncEventData$FrameTimeline;");
    if (fPreferred == nullptr || fLength == nullptr || fInterval == nullptr ||
        fTimelines == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        env->DeleteLocalRef(vedCls);
        DER_LOGE("VsyncEventData layout mismatch - frame loop cannot be fed");
        return false;
    }

    env->SetIntField(vedObj, fPreferred, 0);
    env->SetIntField(vedObj, fLength, 1);
    env->SetLongField(vedObj, fInterval, static_cast<jlong>(periodNs));

    bool ok = false;
    auto arr = reinterpret_cast<jobjectArray>(env->GetObjectField(vedObj, fTimelines));
    if (arr != nullptr && env->GetArrayLength(arr) > 0) {
        jobject ft = env->GetObjectArrayElement(arr, 0);
        if (ft != nullptr) {
            jclass ftCls = env->GetObjectClass(ft);
            jfieldID fVsyncId  = env->GetFieldID(ftCls, "vsyncId", "J");
            jfieldID fExpected = env->GetFieldID(ftCls, "expectedPresentationTime", "J");
            jfieldID fDeadline = env->GetFieldID(ftCls, "deadline", "J");
            if (fVsyncId != nullptr && fExpected != nullptr && fDeadline != nullptr) {
                env->SetLongField(ft, fVsyncId, static_cast<jlong>(vsyncId));
                env->SetLongField(ft, fExpected, static_cast<jlong>(timestampNs + periodNs));
                env->SetLongField(ft, fDeadline, static_cast<jlong>(timestampNs + periodNs));
                ok = true;
            } else if (env->ExceptionCheck()) {
                env->ExceptionClear();
            }
            env->DeleteLocalRef(ftCls);
            env->DeleteLocalRef(ft);
        }
    }
    if (arr != nullptr) env->DeleteLocalRef(arr);
    env->DeleteLocalRef(vedCls);
    if (!ok) DER_LOGE("VsyncEventData frameTimelines[0] not writable");
    return ok;
}

// Deliver one vsync pulse into Java: DisplayEventReceiver.dispatchVsync is
// private, so resolve it once per call on the concrete class of the referent
// (AOSP's own JNI does the same through a cached method id).
void DispatchVsyncToJava(OhDisplayEventReceiver& der, int64_t timestampNs)
{
    if (der.receiverWeak == nullptr) return;
    JNIEnv* env = EnsureAttachedForVsync();
    if (env == nullptr) {
        DER_LOGE("vsync pulse dropped: no JNIEnv");
        return;
    }
    jobject receiverObj = env->NewLocalRef(der.receiverWeak);
    if (receiverObj != nullptr) {
        // WeakReference.get()
        jclass weakRefCls = env->FindClass("java/lang/ref/WeakReference");
        jmethodID getM = (weakRefCls != nullptr)
            ? env->GetMethodID(weakRefCls, "get", "()Ljava/lang/Object;") : nullptr;
        jobject strongRef = (getM != nullptr) ? env->CallObjectMethod(receiverObj, getM) : nullptr;
        if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
        if (strongRef != nullptr) {
            jclass cls = env->GetObjectClass(strongRef);
            const int32_t frameNo = der.frameCount.fetch_add(1) + 1;

            // Fill mVsyncEventData before the call - dispatchVsync(J,J,I)
            // reads it straight out of the field.  GetFieldID walks the
            // superclass chain, so the concrete FrameDisplayEventReceiver
            // subclass resolves the field declared on DisplayEventReceiver.
            jfieldID fVed = env->GetFieldID(
                cls, "mVsyncEventData",
                "Landroid/view/DisplayEventReceiver$VsyncEventData;");
            if (fVed != nullptr) {
                jobject ved = env->GetObjectField(strongRef, fVed);
                PopulateVsyncEventData(env, ved, timestampNs, der.periodNs, frameNo);
                if (ved != nullptr) env->DeleteLocalRef(ved);
            } else {
                if (env->ExceptionCheck()) env->ExceptionClear();
                DER_LOGE("mVsyncEventData field not found - Choreographer will "
                         "reject this pulse");
            }

            jmethodID dispatch = env->GetMethodID(cls, "dispatchVsync", "(JJI)V");
            if (dispatch != nullptr) {
                env->CallVoidMethod(strongRef, dispatch,
                                    static_cast<jlong>(timestampNs),
                                    static_cast<jlong>(0),  // physicalDisplayId
                                    static_cast<jint>(frameNo));
                if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
            } else {
                if (env->ExceptionCheck()) env->ExceptionClear();
                DER_LOGE("dispatchVsync(JJI) not found on the receiver class");
            }
            env->DeleteLocalRef(cls);
            env->DeleteLocalRef(strongRef);
        }
        if (weakRefCls != nullptr) env->DeleteLocalRef(weakRefCls);
        env->DeleteLocalRef(receiverObj);
    }
    // No detach here by design: the OH vsync thread stays attached for the
    // process lifetime; DetachOnThreadExit handles the teardown case.
}

void DispatchVsyncByHandle(Handle handle, int64_t timestampNs)
{
    const auto der = FindReceiver(handle);
    if (!der) return;
    const auto self = std::this_thread::get_id();
    {
        std::lock_guard<std::mutex> lock(der->stateMutex);
        if (der->disposed) return;
        der->activeThreads.push_back(self);
    }
    struct ActiveCallback {
        OhDisplayEventReceiver& der;
        std::thread::id thread;
        ~ActiveCallback()
        {
            {
                std::lock_guard<std::mutex> lock(der.stateMutex);
                auto it = std::find(der.activeThreads.begin(), der.activeThreads.end(), thread);
                der.activeThreads.erase(it);
            }
            der.stateCv.notify_all();
        }
    } active{*der, self};
    DispatchVsyncToJava(*der, timestampNs);
}

// AOSP 17 removed the vsyncSource parameter from DisplayEventReceiver.nativeInit:
// (WeakReference, WeakReference, MessageQueue, int eventRegistration,
// long layerHandle) -> "...MessageQueue;IJ)J".
jlong DER_nativeInit(JNIEnv* env, jclass /*clazz*/, jobject receiverWeak,
                     jobject /*vsyncEventDataWeak*/, jobject /*messageQueue*/,
                     jint /*eventRegistration*/, jlong /*layerHandle*/)
{
    auto der = std::make_shared<OhDisplayEventReceiver>();
    const auto failInit = [&](const char* message) -> jlong {
        der.reset();
        if (!env->ExceptionCheck()) {
            jclass runtime = env->FindClass("java/lang/RuntimeException");
            if (runtime != nullptr) {
                env->ThrowNew(runtime, message);
                env->DeleteLocalRef(runtime);
            }
        }
        return 0;
    };
    Handle handle;
    do {
        handle = g_nextVsyncId.fetch_add(1, std::memory_order_relaxed);
    } while (handle == 0);
    const auto publishHandle = [&]() -> jlong {
        std::lock_guard<std::mutex> lock(g_receiversMutex);
        der->vsyncId = handle;
        g_byPtr.emplace(der.get(), der);
        g_byVsyncId.emplace(handle, der);
        return reinterpret_cast<jlong>(der.get());
    };
    if (receiverWeak != nullptr) {
        der->receiverWeak = env->NewGlobalRef(receiverWeak);
        if (env->ExceptionCheck()) return 0;
        if (der->receiverWeak == nullptr) {
            DER_LOGE("nativeInit: could not retain receiver weak reference");
            return failInit("Could not retain DisplayEventReceiver reference");
        }
    }
    // 1. Ask RenderService for a vsync connection (raw wire call; the
    //    4966-line service-connection proxy stays unported — rs manifest B1).
    OHOS::sptr<OHOS::Rosen::IVSyncConnection> conn = OhCreateVsyncConnection("AdapterFrameClock");
    if (conn == nullptr) {
        DER_LOGE("nativeInit: no vsync connection — frames will not tick");
        return failInit("Failed to initialize display event receiver");
    }

    // 2. Build the receiver on the caller's looper (Choreographer's thread).
    auto runner = OHOS::AppExecFwk::EventRunner::Current();
    auto handler = (runner != nullptr)
        ? std::make_shared<OHOS::AppExecFwk::EventHandler>(runner) : nullptr;
    der->receiver = new OHOS::Rosen::VSyncReceiver(conn, nullptr, handler, "AdapterFrameClock");
    if (der->receiver->Init() != OHOS::VSYNC_ERROR_OK) {
        DER_LOGE("nativeInit: VSyncReceiver::Init failed");
        return failInit("Failed to initialize display event receiver");
    }
    int64_t period = 0;
    if (der->receiver->GetVSyncPeriod(period) == OHOS::VSYNC_ERROR_OK && period > 0) {
        der->periodNs = period;
    }
    DER_LOGI("nativeInit: OH frame clock ready (period=%{public}lld ns)",
             static_cast<long long>(der->periodNs));
    return publishHandle();
}

jlong DER_nativeGetDisplayEventReceiverFinalizer(JNIEnv* /*env*/, jclass /*clazz*/)
{
    return reinterpret_cast<jlong>(&OhDisplayEventReceiverFinalizer);
}

void DER_nativeScheduleVsync(JNIEnv* /*env*/, jclass /*clazz*/, jlong receiverPtr)
{
    const auto der = FindReceiverByPtr(reinterpret_cast<void*>(static_cast<uintptr_t>(receiverPtr)));
    if (!der) return;
    OHOS::sptr<OHOS::Rosen::VSyncReceiver> receiver;
    {
        std::lock_guard<std::mutex> lock(der->receiverMutex);
        receiver = der->receiver;
    }
    if (receiver == nullptr) {
        DER_LOGE("scheduleVsync: no OH frame clock — this frame will not arrive");
        return;
    }
    OHOS::Rosen::VSyncReceiver::FrameCallback cb;
    cb.userData_ = reinterpret_cast<void*>(static_cast<uintptr_t>(der->vsyncId));
    cb.callback_ = [](int64_t timestampNs, void* userData) {
        DispatchVsyncByHandle(reinterpret_cast<uintptr_t>(userData), timestampNs);
    };
    OHOS::VsyncError err = receiver->RequestNextVSync(cb);
    if (err != OHOS::VSYNC_ERROR_OK) {
        DER_LOGE("scheduleVsync: RequestNextVSync failed err=%{public}d", static_cast<int>(err));
    }
}

jobject DER_nativeGetLatestVsyncEventData(JNIEnv* env, jclass /*clazz*/, jlong receiverPtr)
{
    // AOSP only does arithmetic on these fields; a well-formed record built
    // from the real OH period is honest data, not a fake success path.
    const auto der = FindReceiverByPtr(reinterpret_cast<void*>(static_cast<uintptr_t>(receiverPtr)));
    const int64_t period = der ? der->periodNs : kDefaultPeriodNs;

    jclass vedCls = env->FindClass("android/view/DisplayEventReceiver$VsyncEventData");
    if (vedCls == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        DER_LOGE("getLatestVsyncEventData: VsyncEventData class not found");
        return nullptr;
    }
    jmethodID ctor = env->GetMethodID(vedCls, "<init>", "()V");
    jobject ved = (ctor != nullptr) ? env->NewObject(vedCls, ctor) : nullptr;
    if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
    if (ved != nullptr) {
        // The no-arg ctor leaves frameTimelinesLength at 0, which every
        // consumer (Choreographer.getFrameData -> FrameData.update) rejects.
        // Publish the same single real timeline the pulse path publishes,
        // anchored at now since this is a "latest known" query.
        const int64_t nowNs = std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::steady_clock::now().time_since_epoch()).count();
        const int64_t vsyncId = der ? static_cast<int64_t>(der->frameCount.load()) : 0;
        PopulateVsyncEventData(env, ved, nowNs, period, vsyncId);
    }
    env->DeleteLocalRef(vedCls);
    return ved;
}

const JNINativeMethod kMethods[] = {
    { "nativeGetDisplayEventReceiverFinalizer", "()J",
      reinterpret_cast<void*>(DER_nativeGetDisplayEventReceiverFinalizer) },
    { "nativeScheduleVsync", "(J)V", reinterpret_cast<void*>(DER_nativeScheduleVsync) },
    { "nativeGetLatestVsyncEventData",
      "(J)Landroid/view/DisplayEventReceiver$VsyncEventData;",
      reinterpret_cast<void*>(DER_nativeGetLatestVsyncEventData) },
    // Install the allocator last. A failed registration must leave AOSP allocation intact.
    { "nativeInit",
      "(Ljava/lang/ref/WeakReference;Ljava/lang/ref/WeakReference;Landroid/os/MessageQueue;IJ)J",
      reinterpret_cast<void*>(DER_nativeInit) },
};

}  // namespace

int register_DisplayEventReceiverBridge(JNIEnv* env)
{
    if (!oh_nar_free_guard_installed()) {
        DER_LOGE("DisplayEventReceiver registration blocked: OH_NARGuard unavailable");
        return -1;
    }
    if (env->GetJavaVM(&g_vm) != JNI_OK || env->PushLocalFrame(12) != JNI_OK) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        DER_LOGE("cannot prepare DisplayEventReceiver JNI registration");
        return -1;
    }
    const auto fail = [&](const char* step) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        DER_LOGE("DisplayEventReceiver registration failed at %{public}s", step);
        env->PopLocalFrame(nullptr);
        return -1;
    };
    jclass clazz = env->FindClass("android/view/DisplayEventReceiver");
    if (!clazz || env->ExceptionCheck()) return fail("FindClass");
    for (const auto& method : kMethods) {
        if (env->GetStaticMethodID(clazz, method.name, method.signature) == nullptr ||
            env->ExceptionCheck()) {
            return fail(method.name);
        }
    }
    if (env->RegisterNatives(clazz, kMethods,
                             sizeof(kMethods) / sizeof(kMethods[0])) != JNI_OK ||
        env->ExceptionCheck()) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        return fail("native method group");
    }
    env->PopLocalFrame(nullptr);
    DER_LOGI("registered DisplayEventReceiver natives through OH_NARGuard");
    return 0;
}

}  // namespace oh_adapter
