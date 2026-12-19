/*
 * oh_ndk_vsync_source.cpp
 *
 * OH frame clock for libgui's DisplayEventReceiver, i.e. for the NDK
 * AChoreographer (C2, native-crash CLUSTERS.md; c2-achoreographer SCOPE).
 *
 * WHY: libandroid AChoreographer_* -> libnativedisplay -> libgui
 * Choreographer::getForThread() -> DisplayEventDispatcher -> DisplayEventReceiver,
 * whose constructor asks SurfaceFlinger for an event connection.  There is no
 * SurfaceFlinger here, so initCheck() LOG_ALWAYS_FATALs "dead surfaceflinger"
 * on the caller's thread (Flutter 1.ui, Swappy, UE4: 16 apps).
 *
 * WHAT: libgui's DisplayEventReceiver (DisplayEventReceiver.cpp.patch +
 * oh_display_event_source.cpp) takes its vsync from here instead.  AOSP's
 * Choreographer, DisplayEventDispatcher and AChoreographer stay as they are;
 * libgui builds the DisplayEventReceiver::Event itself, so the event layout
 * never crosses this boundary.  The C ABI is versioned (libgui keeps the
 * upstream path unless OhAdapter_VsyncAbiVersion() is the version it speaks):
 *
 *   OhAdapter_VsyncAbiVersion()        -> 1
 *   OhAdapter_VsyncOpen(name)          -> handle | nullptr
 *   OhAdapter_VsyncRequest(h, cb, ctx) -> 0 | <0   one-shot, the last request wins
 *   OhAdapter_VsyncPeriod(h)           -> ns
 *   OhAdapter_VsyncClose(h)            after it returns no cb runs or will run
 *
 * The pulse is the same real hardware vsync as the Java frame clock:
 * RS CREATE_VSYNC_CONNECTION (oh_vsync_connection.cpp) -> OHOS::Rosen::VSyncReceiver
 * -> RequestNextVSync(FrameCallback).  All NDK receivers share ONE OH EventRunner
 * ("OhNdkVsync") instead of VSyncReceiver's own OS_VSyncThread per receiver.
 */

#include <condition_variable>
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

#include "event_handler.h"
#include "event_runner.h"
#include "oh_vsync_connection.h"
#include "vsync_receiver.h"

#include "hilog/log.h"

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_NdkVsync"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {
namespace {

using OhVsyncCallback = void (*)(int64_t timestampNs, int64_t periodNs, void* ctx);

constexpr uint32_t kNdkVsyncMagic = 0x4F484E56u;  // 'OHNV'
constexpr int64_t kDefaultPeriodNs = 16666667;    // 60 Hz until RS reports a period
constexpr int64_t kMinPeriodNs = 4000000;         // 250 Hz: a smaller report is bogus
constexpr int64_t kMaxPeriodNs = 100000000;       // 10 Hz
constexpr int kAbiVersion = 1;                    // bump with any signature change below

int64_t ClampPeriod(int64_t p, int64_t current)
{
    if (p <= 0) return current;
    return p < kMinPeriodNs ? kMinPeriodNs : (p > kMaxPeriodNs ? kMaxPeriodNs : p);
}

struct NdkVsync {
    uint32_t magic = kNdkVsyncMagic;
    std::string name;
    // Guards everything below.  NOT held while the client callback runs: the
    // client re-arms from inside it (OhAdapter_VsyncRequest takes this lock).
    // Close instead waits on `idle` until no callback is in flight.
    std::mutex lock;
    std::condition_variable idle;
    int inCallback = 0;
    std::thread::id callbackThread;
    bool closed = false;
    OhVsyncCallback cb = nullptr;
    void* ctx = nullptr;
    int64_t periodNs = kDefaultPeriodNs;
    OHOS::sptr<OHOS::Rosen::VSyncReceiver> receiver;
};

std::shared_ptr<OHOS::AppExecFwk::EventHandler> SharedHandler()
{
    static std::once_flag once;
    static std::shared_ptr<OHOS::AppExecFwk::EventHandler> handler;
    std::call_once(once, []() {
        auto runner = OHOS::AppExecFwk::EventRunner::Create("OhNdkVsync");
        if (runner == nullptr) {
            LOGE("EventRunner::Create(OhNdkVsync) failed - no NDK frame clock");
            return;
        }
        handler = std::make_shared<OHOS::AppExecFwk::EventHandler>(runner);
        runner->Run();
    });
    return handler;
}

NdkVsync* FromHandle(void* h)
{
    auto* v = static_cast<NdkVsync*>(h);
    return (v != nullptr && v->magic == kNdkVsyncMagic) ? v : nullptr;
}

// Runs on the OhNdkVsync runner thread.
void OnPulse(int64_t timestampNs, void* userData)
{
    auto* v = static_cast<NdkVsync*>(userData);
    OhVsyncCallback cb = nullptr;
    void* ctx = nullptr;
    int64_t periodNs = 0;
    {
        std::lock_guard<std::mutex> lk(v->lock);
        if (v->closed || v->cb == nullptr) return;
        int64_t period = 0;   // local call on the receiver: the panel rate can change
        if (v->receiver != nullptr &&
            v->receiver->GetVSyncPeriod(period) == OHOS::VSYNC_ERROR_OK) {
            v->periodNs = ClampPeriod(period, v->periodNs);
        }
        cb = v->cb;   // one-shot: the next pulse needs a new request
        ctx = v->ctx;
        v->cb = nullptr;
        v->ctx = nullptr;
        periodNs = v->periodNs;
        ++v->inCallback;
        v->callbackThread = std::this_thread::get_id();
    }
    cb(timestampNs, periodNs, ctx);
    std::lock_guard<std::mutex> lk(v->lock);
    --v->inCallback;
    v->idle.notify_all();
}

}  // namespace
}  // namespace oh_adapter

using oh_adapter::NdkVsync;

extern "C" __attribute__((visibility("default")))
int OhAdapter_VsyncAbiVersion()
{
    return oh_adapter::kAbiVersion;
}

extern "C" __attribute__((visibility("default")))
void* OhAdapter_VsyncOpen(const char* name)
{
    const char* n = (name != nullptr) ? name : "NdkChoreographer";
    auto handler = oh_adapter::SharedHandler();
    if (handler == nullptr) return nullptr;   // logged once in SharedHandler
    OHOS::sptr<OHOS::Rosen::IVSyncConnection> conn = oh_adapter::OhCreateVsyncConnection(n);
    if (conn == nullptr) return nullptr;      // logged in OhCreateVsyncConnection
    auto* v = new NdkVsync();
    v->name = n;
    v->receiver = new OHOS::Rosen::VSyncReceiver(conn, nullptr, handler, n);
    if (v->receiver->Init() != OHOS::VSYNC_ERROR_OK) {
        LOGE("%{public}s: VSyncReceiver::Init failed", n);
        v->receiver = nullptr;
        v->magic = 0;
        delete v;
        return nullptr;
    }
    int64_t period = 0;
    if (v->receiver->GetVSyncPeriod(period) == OHOS::VSYNC_ERROR_OK) {
        v->periodNs = oh_adapter::ClampPeriod(period, v->periodNs);
    }
    LOGI("%{public}s: NDK frame clock ready (period=%{public}lld ns)", n,
         static_cast<long long>(v->periodNs));
    return v;
}

extern "C" __attribute__((visibility("default")))
int OhAdapter_VsyncRequest(void* h, void (*cb)(int64_t, int64_t, void*), void* ctx)
{
    NdkVsync* v = oh_adapter::FromHandle(h);
    if (v == nullptr || cb == nullptr) return -1;
    OHOS::sptr<OHOS::Rosen::VSyncReceiver> receiver;
    {
        std::lock_guard<std::mutex> lk(v->lock);
        if (v->closed) return -1;
        v->cb = cb;      // AOSP: "if called multiple times in one frame only the last callback fires"
        v->ctx = ctx;
        receiver = v->receiver;
    }
    if (receiver == nullptr) return -1;
    OHOS::Rosen::VSyncReceiver::FrameCallback fc;
    fc.userData_ = v;
    fc.callback_ = oh_adapter::OnPulse;
    OHOS::VsyncError err = receiver->RequestNextVSync(fc);   // outside the lock: an IPC
    if (err != OHOS::VSYNC_ERROR_OK) {
        LOGE("%{public}s: RequestNextVSync failed err=%{public}d", v->name.c_str(),
             static_cast<int>(err));
        // The caller now serves this frame another way (libgui's timer): a late pulse
        // on the receiver's listener must not call it as well.
        std::lock_guard<std::mutex> lk(v->lock);
        if (v->cb == cb && v->ctx == ctx) {
            v->cb = nullptr;
            v->ctx = nullptr;
        }
        return -1;
    }
    return 0;
}

extern "C" __attribute__((visibility("default")))
int64_t OhAdapter_VsyncPeriod(void* h)
{
    NdkVsync* v = oh_adapter::FromHandle(h);
    if (v == nullptr) return oh_adapter::kDefaultPeriodNs;
    std::lock_guard<std::mutex> lk(v->lock);
    return v->periodNs;
}

extern "C" __attribute__((visibility("default")))
void OhAdapter_VsyncClose(void* h)
{
    NdkVsync* v = oh_adapter::FromHandle(h);
    if (v == nullptr) return;
    {
        std::unique_lock<std::mutex> lk(v->lock);
        v->closed = true;
        v->cb = nullptr;
        v->ctx = nullptr;
        // Wait for a pulse that is inside the client callback right now --
        // unless Close is that callback (same thread), which would never end.
        if (v->callbackThread != std::this_thread::get_id()) {
            v->idle.wait(lk, [v]() { return v->inCallback == 0; });
        }
    }
    // The VSyncReceiver delivers on the runner thread; releasing it (its
    // destructor removes the fd listener) and freeing the handle THERE means no
    // OnPulse can be running on, or arrive at, the freed object.
    auto handler = oh_adapter::SharedHandler();
    if (handler == nullptr ||
        !handler->PostTask([v]() {
            v->receiver = nullptr;
            v->magic = 0;
            delete v;
        })) {
        // Leak rather than free under a possible pulse: the handle is closed,
        // so it can never call back.
        LOGW("%{public}s: close not posted to the runner; handle kept (closed)",
             v->name.c_str());
    }
}
