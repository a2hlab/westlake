/*
 * oh_display_event_source.cpp -- adapter event source for libgui's DisplayEventReceiver.
 *
 * WHY (C2, native-crash CLUSTERS.md, 16 apps: Flutter 14, Swappy, UE4):
 * AChoreographer_getInstance -> libnativedisplay -> Choreographer::getForThread()
 * -> DisplayEventDispatcher -> DisplayEventReceiver, whose constructor asks
 * SurfaceFlinger for an event connection.  There is no SurfaceFlinger in this
 * system, so initCheck() LOG_ALWAYS_FATALs "dead surfaceflinger" on the
 * caller's thread.  The Java frame clock (display_event_receiver_bridge.cpp)
 * and hwui (RenderThread.cpp.patch, DummyVsyncSource) already avoid this
 * receiver; the NDK AChoreographer is the path that still reaches it.
 *
 * WHAT: when liboh_adapter_bridge.so is loaded (RTLD_NOLOAD -- this must never
 * be what pulls it in), the receiver's data channel is a BitTube of our own and
 * its events come from the OH hardware vsync through the bridge's four-function
 * C ABI (oh_ndk_vsync_source.cpp).  The Event is built HERE, against the
 * libgui headers, so its layout never crosses into the bridge.  Choreographer,
 * DisplayEventDispatcher and AChoreographer stay upstream code: Looper delivery
 * on the caller's thread, delayed callbacks, input-before-animation, the
 * inCallback()-checked frame data, refresh-rate callbacks and
 * AChoreographer_create / getFd / handlePendingEvents all keep working as on
 * Android.
 *
 * Semantics kept from SurfaceFlinger's EventThread:
 *   - requestNextVsync(): one-shot, coalesced -- one event for the next pulse.
 *   - setVsyncRate(n): 0 stops continuous delivery, n >= 1 delivers every n-th pulse.
 *   - one frame timeline per event (OH has no SF choice list): vsyncId is a
 *     per-receiver counter, deadline = expected presentation = pulse + period.
 *
 * Fail-safe: if the bridge is loaded but cannot open or request OH vsync, the
 * source pulses from a timer at the last known period (60 Hz before any), the
 * same substitute hwui's DummyVsyncSource uses.  Frames get coarser; the app
 * does not abort.  DisplayEventDispatcher's own 300 ms "Vsync time out" only
 * fires from handleEvent(), i.e. it needs SOME event, so it is no fail-safe
 * for a source that goes silent.
 */
#define LOG_TAG "OhDisplayEventSource"

#include "oh_display_event_source.h"

#include <dlfcn.h>
#include <string.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cinttypes>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <unordered_map>

#include <log/log.h>
#include <utils/Timers.h>

namespace android::oh_display_event_source {
namespace {

using VsyncCallback = void (*)(int64_t timestampNs, int64_t periodNs, void* ctx);

// The bridge ABI this file is written against.  The bridge exports
// OhAdapter_VsyncAbiVersion(); any other answer -- or none -- means a bridge
// whose functions may have other signatures, so libgui keeps the upstream path.
constexpr int kBridgeAbiVersion = 1;

struct BridgeApi {
    void* (*open)(const char* name);
    int (*request)(void* h, VsyncCallback cb, void* ctx);
    int64_t (*period)(void* h);
    void (*close)(void* h);
};

constexpr int64_t kDefaultPeriodNs = 16666667;  // 60 Hz until a pulse reports one
constexpr int64_t kMinPeriodNs = 4000000;       // 250 Hz: a smaller report is bogus (timer spin)
constexpr int64_t kMaxPeriodNs = 100000000;     // 10 Hz
constexpr int64_t kReopenIntervalNs = 1000000000;  // retry OhAdapter_VsyncOpen at most once a second
// A handle whose requests keep failing (e.g. its RenderService connection died) is closed after this many failures
// in a row, so the reopen path above takes over instead of the timer standing in for good.
constexpr int kDropAfterFailures = 3;

// Panels slower than 10 Hz are reported as 100 ms: a deliberate floor on the frame clock, not a measurement.
int64_t clampPeriod(int64_t p, int64_t current) {
    if (p <= 0) return current;  // "no report": keep what we have
    return std::clamp(p, kMinPeriodNs, kMaxPeriodNs);
}

// Process-wide, like the vsyncIds SurfaceFlinger hands out: Choreographer keys
// its frame-start table (getStartTimeNanosForVsyncId) by vsyncId across every
// receiver in the process, so two receivers must never report the same id.
std::atomic<int64_t> gNextVsyncId{0};

// nullptr when the bridge is not in this process (the upstream path stays).
const BridgeApi* bridge() {
    static const BridgeApi* api = []() -> const BridgeApi* {
        void* h = dlopen("liboh_adapter_bridge.so", RTLD_NOW | RTLD_NOLOAD);
        if (h == nullptr) return nullptr;
        auto version = reinterpret_cast<int (*)()>(dlsym(h, "OhAdapter_VsyncAbiVersion"));
        const int v = version != nullptr ? version() : -1;
        if (v != kBridgeAbiVersion) {
            ALOGW("liboh_adapter_bridge.so OhAdapter_Vsync ABI %d, libgui speaks %d: "
                  "keeping the upstream DisplayEventReceiver", v, kBridgeAbiVersion);
            return nullptr;
        }
        static BridgeApi b;
        b.open = reinterpret_cast<decltype(b.open)>(dlsym(h, "OhAdapter_VsyncOpen"));
        b.request = reinterpret_cast<decltype(b.request)>(dlsym(h, "OhAdapter_VsyncRequest"));
        b.period = reinterpret_cast<decltype(b.period)>(dlsym(h, "OhAdapter_VsyncPeriod"));
        b.close = reinterpret_cast<decltype(b.close)>(dlsym(h, "OhAdapter_VsyncClose"));
        if (b.open == nullptr || b.request == nullptr || b.period == nullptr ||
            b.close == nullptr) {
            // A bridge without the NDK clock: say so once and let libgui go the
            // upstream way rather than half-attach.
            ALOGW("liboh_adapter_bridge.so lacks the OhAdapter_Vsync* ABI "
                  "(open=%p request=%p period=%p close=%p)",
                  b.open, b.request, b.period, b.close);
            return nullptr;
        }
        return &b;
    }();
    return api;
}

struct Source : std::enable_shared_from_this<Source> {
    const BridgeApi* api = nullptr;
    gui::BitTube* tube = nullptr;     // the receiver's mDataChannel, valid until detach()

    // Guards everything below.  Never held across a bridge call: close waits
    // for a pulse that takes it, request re-enters from the pulse, open is IPC.
    std::mutex lock;
    std::condition_variable timerWake;
    std::condition_variable requestDone;
    void* handle = nullptr;           // bridge handle; nullptr while OH vsync could not be opened
    int requesting = 0;               // bridge open/request calls in flight; detach waits for 0
    bool closed = false;
    bool oneShot = false;             // requestNextVsync() outstanding
    uint32_t rate = 0;                // setVsyncRate()
    bool armed = false;               // a pulse has been asked for (OH or timer)
    bool timerArmed = false;          // ... and the timer is the one to deliver it
    bool timerRunning = false;
    int failures = 0;                 // consecutive OH open/request failures (for the log)
    int64_t lastOpenAttempt = 0;
    uint32_t pulses = 0;
    uint32_t count = 0;               // Event.vsync.count of the last delivered event
    int64_t vsyncId = 0;              // the last delivered id (process-wide counter)
    int64_t lastTimestamp = 0;
    int64_t periodNs = kDefaultPeriodNs;

    void onPulse(int64_t timestampNs, int64_t reportedPeriodNs);
    void arm();                       // called WITHOUT `lock`
    void useTimerLocked();            // this one pulse comes from the timer
    void startTimerLocked();
};

std::mutex gSourcesLock;
std::unordered_map<const DisplayEventReceiver*, std::shared_ptr<Source>> gSources;

std::shared_ptr<Source> find(const DisplayEventReceiver* owner) {
    std::lock_guard<std::mutex> _l(gSourcesLock);
    auto it = gSources.find(owner);
    return it == gSources.end() ? nullptr : it->second;
}

void fillVsyncEventData(gui::VsyncEventData* d, int64_t vsyncId, int64_t timestamp,
                        int64_t period) {
    memset(d, 0, sizeof(*d));
    d->frameInterval = period;
    d->preferredFrameTimelineIndex = 0;
    d->frameTimelinesLength = 1;
    d->frameTimelines[0].vsyncId = vsyncId;
    d->frameTimelines[0].deadlineTimestamp = timestamp + period;
    d->frameTimelines[0].expectedPresentationTime = timestamp + period;
}

void bridgePulse(int64_t timestampNs, int64_t periodNs, void* ctx) {
    static_cast<Source*>(ctx)->onPulse(timestampNs, periodNs);
}

void Source::onPulse(int64_t timestampNs, int64_t reportedPeriodNs) {
    bool rearm = false;
    {
        std::lock_guard<std::mutex> _l(lock);
        // After detach() the channel is gone (tube == nullptr): a timer that was
        // asleep, or any late pulse, must not write.
        if (closed) return;
        armed = false;
        timerArmed = false;
        periodNs = clampPeriod(reportedPeriodNs, periodNs);
        lastTimestamp = timestampNs;
        ++pulses;
        bool deliver = oneShot;
        oneShot = false;
        if (rate > 0 && pulses % rate == 0) deliver = true;
        if (deliver) {
            DisplayEventReceiver::Event ev;
            memset(&ev, 0, sizeof(ev));
            ev.header.type = DisplayEventType::DISPLAY_EVENT_VSYNC;
            ev.header.displayId = PhysicalDisplayId::fromPort(0);
            ev.header.timestamp = timestampNs;
            ev.vsync.count = ++count;
            vsyncId = ++gNextVsyncId;
            fillVsyncEventData(&ev.vsync.vsyncData, vsyncId, timestampNs, periodNs);
            if (gui::BitTube::sendObjects(tube, &ev, 1) < 0) {
                ALOGE("vsync event not written to the receiver's channel");
            }
        }
        rearm = rate > 0;
    }
    if (rearm) arm();
}

void Source::startTimerLocked() {
    if (timerRunning) return;
    timerRunning = true;
    // The thread keeps the Source alive; detach() only flips `closed`.
    std::thread([self = shared_from_this()]() {
        std::unique_lock<std::mutex> lk(self->lock);
        while (!self->closed) {
            // Only a pulse the timer was asked for: never tick while idle.
            self->timerWake.wait(lk, [&]() { return self->closed || self->timerArmed; });
            if (self->closed) break;
            const int64_t period = self->periodNs;
            lk.unlock();
            std::this_thread::sleep_for(std::chrono::nanoseconds(period));
            const int64_t now = systemTime(SYSTEM_TIME_MONOTONIC);
            self->onPulse(now, 0);
            lk.lock();
        }
        self->timerRunning = false;
    }).detach();
}

void Source::useTimerLocked() {
    timerArmed = true;
    startTimerLocked();
    timerWake.notify_all();
}

void Source::arm() {
    void* h = nullptr;
    bool reopen = false;
    {
        std::lock_guard<std::mutex> _l(lock);
        if (closed || armed) return;   // coalesce: one pulse is already coming
        armed = true;
        h = handle;
        if (h == nullptr) {
            const int64_t now = systemTime(SYSTEM_TIME_MONOTONIC);
            if (now - lastOpenAttempt < kReopenIntervalNs) {
                useTimerLocked();      // OH vsync still unavailable: this pulse from the timer
                return;
            }
            lastOpenAttempt = now;
            reopen = true;
        }
        ++requesting;   // keeps detach() from closing (and the bridge from freeing) the handle meanwhile
    }
    bool stored = !reopen;
    if (reopen) {
        h = api->open("NdkChoreographer");
        const int64_t reported = h != nullptr ? api->period(h) : 0;
        std::lock_guard<std::mutex> _l(lock);
        if (h != nullptr && !closed) {
            handle = h;
            stored = true;
            periodNs = clampPeriod(reported, periodNs);
            ALOGI("OH vsync available again for this receiver");
        }
    }
    // Never request on a handle detach() cannot see (opened while it closed us).
    const int rc = (h != nullptr && stored) ? api->request(h, bridgePulse, this) : -1;
    std::unique_lock<std::mutex> lk(lock);
    --requesting;
    requestDone.notify_all();
    if (closed) {
        // A stored handle is detach()'s to close (it waited for requesting == 0
        // before taking it); one opened after detach() closed us is ours.
        if (h != nullptr && !stored) {
            lk.unlock();
            api->close(h);
        }
        return;
    }
    if (rc == 0) {
        if (failures > 0) ALOGI("OH vsync recovered after %d failed attempt(s)", failures);
        failures = 0;
        return;
    }
    // This pulse comes from the timer; the next arm tries OH vsync again, so
    // one failed request does not leave the receiver on the timer for good.
    if (failures++ == 0) {
        ALOGE("OH vsync %s failed - the timer (%" PRId64 " ns) stands in until it works again",
              h != nullptr ? "request" : "open", periodNs);
    }
    void* drop = nullptr;
    if (h != nullptr && stored && handle == h && failures >= kDropAfterFailures) {
        // The handle itself looks dead: close it and let arm() reopen (at most once a second).
        drop = h;
        handle = nullptr;
        lastOpenAttempt = systemTime(SYSTEM_TIME_MONOTONIC);
        ALOGE("OH vsync request failed %d times in a row - handle dropped, reopening at most once a second",
              failures);
    }
    useTimerLocked();
    if (drop != nullptr) {
        lk.unlock();
        api->close(drop);   // no request is in flight on it: arm() is the only requester and coalesces
    }
}

}  // namespace

bool attach(const DisplayEventReceiver* owner, std::unique_ptr<gui::BitTube>* outTube) {
    const BridgeApi* api = bridge();
    if (api == nullptr) return false;

    auto source = std::make_shared<Source>();
    source->api = api;
    auto tube = std::make_unique<gui::BitTube>(gui::BitTube::DefaultSize);
    if (tube->initCheck() != NO_ERROR) {
        ALOGE("BitTube for the adapter vsync source failed: %d", tube->initCheck());
        return false;
    }
    source->tube = tube.get();
    void* h = api->open("NdkChoreographer");
    const int64_t reported = h != nullptr ? api->period(h) : 0;
    {
        std::lock_guard<std::mutex> _l(source->lock);
        source->lastOpenAttempt = systemTime(SYSTEM_TIME_MONOTONIC);
        source->handle = h;
        if (h == nullptr) {
            // The bridge said why.  A timer clock beats SurfaceFlinger's abort;
            // arm() retries the open at most once a second.
            ALOGE("no OH vsync for this receiver yet - the timer stands in");
            source->failures = 1;
        } else {
            source->periodNs = clampPeriod(reported, source->periodNs);
        }
    }
    {
        std::lock_guard<std::mutex> _l(gSourcesLock);
        gSources[owner] = source;
    }
    *outTube = std::move(tube);
    return true;
}

bool attached(const DisplayEventReceiver* owner) {
    return find(owner) != nullptr;
}

status_t requestNextVsync(const DisplayEventReceiver* owner) {
    auto s = find(owner);
    if (s == nullptr) return NO_INIT;
    {
        std::lock_guard<std::mutex> _l(s->lock);
        s->oneShot = true;
    }
    s->arm();
    return NO_ERROR;
}

status_t setVsyncRate(const DisplayEventReceiver* owner, uint32_t count) {
    auto s = find(owner);
    if (s == nullptr) return NO_INIT;
    {
        std::lock_guard<std::mutex> _l(s->lock);
        s->rate = count;
        s->pulses = 0;
    }
    if (count > 0) s->arm();
    return NO_ERROR;
}

status_t getLatestVsyncEventData(const DisplayEventReceiver* owner,
                                 gui::ParcelableVsyncEventData* out) {
    auto s = find(owner);
    if (s == nullptr) return NO_INIT;
    std::lock_guard<std::mutex> _l(s->lock);
    const int64_t now = systemTime(SYSTEM_TIME_MONOTONIC);
    int64_t base = s->lastTimestamp > 0 ? s->lastTimestamp : now;
    if (now - base > s->periodNs) {
        // Idle receiver: project the last pulse forward by whole periods so the
        // timeline is not in the past.  The vsyncId stays the last delivered one:
        // no frame was delivered for the projected slot, so it has no id of its own.
        base += (now - base) / s->periodNs * s->periodNs;
    }
    fillVsyncEventData(&out->vsync, s->vsyncId, base, s->periodNs);
    return NO_ERROR;
}

void detach(const DisplayEventReceiver* owner) {
    std::shared_ptr<Source> s;
    {
        std::lock_guard<std::mutex> _l(gSourcesLock);
        auto it = gSources.find(owner);
        if (it == gSources.end()) return;
        s = it->second;
        gSources.erase(it);
    }
    void* h = nullptr;
    {
        std::unique_lock<std::mutex> lk(s->lock);
        s->closed = true;
        s->tube = nullptr;
        s->timerWake.notify_all();
        // A request that already read the handle must return before it is
        // closed: the bridge frees the handle after close.
        s->requestDone.wait(lk, [&]() { return s->requesting == 0; });
        h = s->handle;
        s->handle = nullptr;
    }
    // No lock held: close waits for a pulse that may be inside onPulse, which
    // takes s->lock.  `closed` already makes that pulse a no-op.
    if (h != nullptr) s->api->close(h);
}

}  // namespace android::oh_display_event_source
