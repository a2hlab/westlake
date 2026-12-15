#!/usr/bin/env python3
# host-suite: covers tool/tests/host_ndk_choreographer_test.py src/framework/app-bridge/gui-vsync/**
# host-suite: covers src/framework/app-bridge/surface/** src/aosp_patches/frameworks/native/libs/gui/**
# host-suite: covers build/inner/apply_aosp_native_patches.sh
"""Host test of the C2 fix (native-crash CLUSTERS.md C2, 2026-11-17): the NDK AChoreographer gets an OH vsync source.

AChoreographer_getInstance -> libnativedisplay -> libgui Choreographer::getForThread() -> DisplayEventDispatcher ->
DisplayEventReceiver asked SurfaceFlinger for an event connection, found none, and initCheck() aborted the caller's
thread ("dead surfaceflinger": Flutter 1.ui, Swappy, UE4).  The fix keeps AOSP's Choreographer and gives libgui's
DisplayEventReceiver an adapter event source:
  - src/framework/app-bridge/surface/jni/oh_ndk_vsync_source.cpp (bridge): OhAdapter_VsyncOpen / Request / Period /
    Close over OHOS::Rosen::VSyncReceiver on one shared EventRunner;
  - src/framework/app-bridge/gui-vsync/oh_display_event_source.cpp (compiled into libgui): builds the
    DisplayEventReceiver::Event from each pulse and writes it into the receiver's BitTube;
  - src/aosp_patches/frameworks/native/libs/gui/{DisplayEventReceiver.cpp,Android.bp}.patch.

Parts A and B run twice: plain, and under ThreadSanitizer where the compiler has its runtime (a lock-discipline slip,
e.g. a counter moved out of its lock, is a TSan report even when no timing test would see it).  Where `setarch -R`
works (Linux), the TSan binaries run with ASLR off for that process only: under high-entropy mmap randomisation TSan
either dies at start ("unexpected memory mapping") or runs, and which one flips between runs (#246, T79).
Part A, the bridge source as it is in the tree, compiled against mock VSyncReceiver / EventRunner / EventHandler and
a stub OhCreateVsyncConnection: one-shot delivery, last request wins, re-arm from inside the callback, Close waits for
an in-flight callback, Close from inside the callback returns, the receiver is released and the handle freed on the
runner thread, one shared runner for every handle, Open fails cleanly when RS or Init fails, the period is reported.
Part B, the libgui source as it is in the tree, against stub DisplayEventReceiver / BitTube (socketpair) headers and
a fake bridge reached through dlopen/dlsym shims: no bridge -> upstream path; a bridge without the full ABI ->
upstream path; RTLD_NOLOAD; the Event fields; one-shot coalescing; setVsyncRate 0/1/2; getLatestVsyncEventData;
timer fallback when Open or Request fails; detach waits for an in-flight request and nothing is written after it.
Part C, the audit: the patch attaches before any SurfaceFlinger call, detaches in the destructor, routes the three
connection methods, adds no member; Android.bp lists the new source; apply_aosp_native_patches.sh copies both files
and applies both patches; the bridge exports exactly the four names libgui looks up; the Java frame clock opens its
connection through the shared helper.

--selftest-mutations applies source mutations; each must fail a check.  Needs clang++ or g++ (Parts A and B skip with
a SKIP line otherwise; --require-cxx makes that exit 3).  The patch's fit to the AOSP 17 file is checked by
`git apply --check` in the cross-compile build (apply_aosp_native_patches.sh), not here: the host has no AOSP tree.
Run: python3 tool/tests/host_ndk_choreographer_test.py [--selftest-mutations] [--require-cxx]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = 'src/framework/app-bridge/surface/jni/oh_ndk_vsync_source.cpp'
CONN_H = 'src/framework/app-bridge/surface/jni/oh_vsync_connection.h'
CONN_CPP = 'src/framework/app-bridge/surface/jni/oh_vsync_connection.cpp'
DER = 'src/framework/app-bridge/surface/jni/display_event_receiver_bridge.cpp'
GUI_SRC = 'src/framework/app-bridge/gui-vsync/oh_display_event_source.cpp'
GUI_H = 'src/framework/app-bridge/gui-vsync/oh_display_event_source.h'
PATCH = 'src/aosp_patches/frameworks/native/libs/gui/DisplayEventReceiver.cpp.patch'
BP_PATCH = 'src/aosp_patches/frameworks/native/libs/gui/Android.bp.patch'
APPLY = 'build/inner/apply_aosp_native_patches.sh'
FILES = [BRIDGE, CONN_H, CONN_CPP, DER, GUI_SRC, GUI_H, PATCH, BP_PATCH, APPLY]

# ----------------------------------------------------------------------------------------------------------------
# Part A mocks
A_MOCKS = {
    'event_runner.h': r'''#pragma once
#include <atomic>
#include <condition_variable>
#include <deque>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
namespace OHOS { namespace AppExecFwk {
class EventRunner {
public:
    static std::atomic<int> createCount;
    static std::shared_ptr<EventRunner> Create(const std::string&) {
        ++createCount; return std::make_shared<EventRunner>();
    }
    int Run() {
        std::thread([this]() {
            { std::lock_guard<std::mutex> l(m); tid = std::this_thread::get_id(); }
            for (;;) {
                std::function<void()> f;
                { std::unique_lock<std::mutex> l(m); cv.wait(l, [&] { return !q.empty(); });
                  f = std::move(q.front()); q.pop_front(); }
                f();
            }
        }).detach();
        return 0;
    }
    void Post(std::function<void()> f) { std::lock_guard<std::mutex> l(m); q.push_back(std::move(f)); cv.notify_all(); }
    std::thread::id Tid() { std::lock_guard<std::mutex> l(m); return tid; }
    std::mutex m; std::condition_variable cv; std::deque<std::function<void()>> q; std::thread::id tid;
};
}}
''',
    'event_handler.h': r'''#pragma once
#include "event_runner.h"
namespace OHOS { namespace AppExecFwk {
class EventHandler {
public:
    explicit EventHandler(std::shared_ptr<EventRunner> r) : runner_(r) {}
    bool PostTask(const std::function<void()>& f) { runner_->Post(f); return true; }
    std::shared_ptr<EventRunner> runner_;
};
}}
''',
    'vsync_receiver.h': r'''#pragma once
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include "event_handler.h"
namespace OHOS {
enum VsyncError { VSYNC_ERROR_OK = 0, VSYNC_ERROR_API_FAILED = 1, VSYNC_ERROR_NULLPTR = 2 };
template <class T> class sptr {
public:
    sptr() = default; sptr(std::nullptr_t) {} sptr(T* p) : p_(p) {}
    sptr& operator=(T* p) { p_.reset(p); return *this; }
    sptr& operator=(std::nullptr_t) { p_.reset(); return *this; }
    T* operator->() const { return p_.get(); }
    T* GetRefPtr() const { return p_.get(); }
    bool operator==(std::nullptr_t) const { return !p_; }
    bool operator!=(std::nullptr_t) const { return (bool)p_; }
private:
    std::shared_ptr<T> p_;
};
namespace Rosen {
class IVSyncConnection { public: virtual ~IVSyncConnection() = default; };
using VSyncCallback = void (*)(int64_t, void*);
struct MockState {
    std::mutex m; int initResult = 0; int requestResult = 0; int64_t period = 8333333;
    int alive = 0; int requests = 0; std::vector<std::thread::id> dtorThreads;
};
MockState& Mock();
class VSyncReceiver {
public:
    struct FrameCallback { void* userData_ = nullptr; VSyncCallback callback_ = nullptr; };
    VSyncReceiver(const sptr<IVSyncConnection>&, const void*, std::shared_ptr<AppExecFwk::EventHandler> h,
                  const std::string&) : handler_(h) { std::lock_guard<std::mutex> l(Mock().m); ++Mock().alive; all().push_back(this); }
    ~VSyncReceiver() { std::lock_guard<std::mutex> l(Mock().m); --Mock().alive; Mock().dtorThreads.push_back(std::this_thread::get_id());
                       for (auto& r : all()) if (r == this) r = nullptr; }
    VsyncError Init() { return (VsyncError)Mock().initResult; }
    VsyncError RequestNextVSync(FrameCallback cb) {
        std::lock_guard<std::mutex> l(Mock().m); ++Mock().requests;
        if (Mock().requestResult != 0) return (VsyncError)Mock().requestResult;
        pending_ = cb; return VSYNC_ERROR_OK;
    }
    VsyncError GetVSyncPeriod(int64_t& p) { p = Mock().period; return VSYNC_ERROR_OK; }
    // test driver: a vsync reaches the receiver's listener on the handler's runner thread.  Like OH's
    // VSyncCallBackListener the listener KEEPS the last callback -- one-shot delivery is the bridge's job.
    void Pulse(int64_t ts) {
        handler_->PostTask([this, ts]() {
            FrameCallback cb;
            { std::lock_guard<std::mutex> l(Mock().m); cb = pending_; }
            if (cb.callback_ != nullptr) cb.callback_(ts, cb.userData_);
        });
    }
    static std::vector<VSyncReceiver*>& all() { static std::vector<VSyncReceiver*>* v = new std::vector<VSyncReceiver*>; return *v; }
    std::shared_ptr<AppExecFwk::EventHandler> handler_;
    FrameCallback pending_;
};
}}
''',
    'hilog/log.h': '#pragma once\n',
    'oh_adapter_log.h': r'''#pragma once
void oh_test_log(char lvl, const char* fmt);
#define LOGD(fmt, ...) oh_test_log('D', fmt)
#define LOGI(fmt, ...) oh_test_log('I', fmt)
#define LOGW(fmt, ...) oh_test_log('W', fmt)
#define LOGE(fmt, ...) oh_test_log('E', fmt)
''',
}

A_DRIVER = r'''
#include <chrono>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#include "vsync_receiver.h"
#include "oh_vsync_connection.h"
using namespace OHOS; using namespace OHOS::Rosen;
std::atomic<int> OHOS::AppExecFwk::EventRunner::createCount{0};
// never destroyed: the runner thread may still be finishing a posted Close while main returns
MockState& OHOS::Rosen::Mock() { static MockState* s = new MockState; return *s; }
static std::mutex& gLogM = *new std::mutex; static std::string& gLog = *new std::string;
void oh_test_log(char lvl, const char* fmt) { std::lock_guard<std::mutex> l(gLogM); gLog += lvl; gLog += ':'; gLog += fmt; gLog += '\n'; }
static bool gConnFail = false;
OHOS::sptr<IVSyncConnection> oh_adapter::OhCreateVsyncConnection(const char*) {
    if (gConnFail) return nullptr; return new IVSyncConnection();
}
extern "C" void* OhAdapter_VsyncOpen(const char*);
extern "C" int OhAdapter_VsyncRequest(void*, void (*)(int64_t, int64_t, void*), void*);
extern "C" int64_t OhAdapter_VsyncPeriod(void*);
extern "C" void OhAdapter_VsyncClose(void*);

static int fails = 0;
#define CHECK(c, msg) do { if (c) printf("PASS %s\n", msg); else { printf("FAIL %s\n", msg); ++fails; } } while (0)
static void sleepMs(int ms) { std::this_thread::sleep_for(std::chrono::milliseconds(ms)); }
static VSyncReceiver* lastReceiver() { std::lock_guard<std::mutex> l(Mock().m); auto& v = VSyncReceiver::all(); for (auto it = v.rbegin(); it != v.rend(); ++it) if (*it) return *it; return nullptr; }
static VSyncReceiver* firstReceiver() { std::lock_guard<std::mutex> l(Mock().m); return VSyncReceiver::all()[0]; }
extern "C" int OhAdapter_VsyncAbiVersion();

struct Rec { std::mutex m; int n = 0; int64_t ts = 0, period = 0; void* ctx = nullptr; std::thread::id tid;
             int N() { std::lock_guard<std::mutex> l(m); return n; } int64_t TS() { std::lock_guard<std::mutex> l(m); return ts; }
             int64_t P() { std::lock_guard<std::mutex> l(m); return period; } std::thread::id TID() { std::lock_guard<std::mutex> l(m); return tid; } };
static void recCb(int64_t ts, int64_t p, void* ctx) { auto* r = (Rec*)ctx; std::lock_guard<std::mutex> l(r->m); ++r->n; r->ts = ts; r->period = p; r->ctx = ctx; r->tid = std::this_thread::get_id(); }

static void* gH = nullptr; static std::atomic<int> gRearmLeft{0}; static Rec gRearm;
static void rearmCb(int64_t ts, int64_t p, void* ctx) { recCb(ts, p, ctx); if (--gRearmLeft > 0) OhAdapter_VsyncRequest(gH, rearmCb, ctx); }
static std::atomic<bool> slowDone{false};
static void slowCb(int64_t ts, int64_t p, void* ctx) { sleepMs(200); slowDone = true; recCb(ts, p, ctx); }
static std::atomic<bool> selfClosed{false};
static void closeSelfCb(int64_t, int64_t, void* h) { OhAdapter_VsyncClose(h); selfClosed = true; }

int main() {
    // A1 open: a handle, the period from the receiver, one shared runner for several handles
    void* h = OhAdapter_VsyncOpen("t1");
    CHECK(h != nullptr, "A1 open returns a handle");
    CHECK(OhAdapter_VsyncPeriod(h) == 8333333, "A1 period from the receiver");
    void* h2 = OhAdapter_VsyncOpen("t2");
    CHECK(h2 != nullptr && OHOS::AppExecFwk::EventRunner::createCount == 1, "A1 one shared EventRunner for every handle");
    CHECK(OhAdapter_VsyncAbiVersion() == 1, "A1 the ABI version libgui checks is 1");
    VSyncReceiver* r2 = lastReceiver();

    // A2 one-shot: a request, one pulse -> one callback on the runner thread; the next pulse without a request -> none
    VSyncReceiver* r1 = firstReceiver();
    Rec a; OhAdapter_VsyncRequest(h, recCb, &a);
    r1->Pulse(1000); sleepMs(50);
    CHECK(a.N() == 1 && a.TS() == 1000 && a.P() == 8333333, "A2 pulse delivers ts + period once");
    std::thread::id runnerTid = a.TID();
    CHECK(runnerTid != std::this_thread::get_id(), "A2 delivered on the runner thread");
    r1->Pulse(2000); sleepMs(50);
    CHECK(a.N() == 1, "A2 one-shot: no callback without a new request");

    // A3 last request wins
    Rec b1, b2; OhAdapter_VsyncRequest(h, recCb, &b1); OhAdapter_VsyncRequest(h, recCb, &b2);
    r1->Pulse(3000); sleepMs(50);
    CHECK(b1.N() == 0 && b2.N() == 1, "A3 two requests in one frame: only the last fires");

    // A4 re-arm from inside the callback (no self-deadlock)
    gH = h; gRearmLeft = 3; OhAdapter_VsyncRequest(h, rearmCb, &gRearm);
    for (int i = 0; i < 3; ++i) { r1->Pulse(4000 + i); sleepMs(40); }
    CHECK(gRearm.N() == 3, "A4 re-arm from inside the callback works");

    // A5 close waits for an in-flight callback, nothing after it, receiver released + handle freed on the runner
    Rec c; OhAdapter_VsyncRequest(h2, slowCb, &c);
    r2->Pulse(5000); sleepMs(30);
    OhAdapter_VsyncClose(h2);
    CHECK(slowDone.load(), "A5 close returned only after the in-flight callback finished");
    sleepMs(50);
    bool onRunner = false; { std::lock_guard<std::mutex> l(Mock().m); for (auto t : Mock().dtorThreads) if (t == runnerTid) onRunner = true; }
    CHECK(onRunner, "A5 the receiver is released on the runner thread");

    // A6 close from inside the callback returns (no wait on itself)
    void* h3 = OhAdapter_VsyncOpen("t3"); VSyncReceiver* r3 = lastReceiver();
    OhAdapter_VsyncRequest(h3, closeSelfCb, h3); r3->Pulse(6000); sleepMs(100);
    CHECK(selfClosed.load(), "A6 close from inside the callback returns");

    // A7 a request after close is refused
    void* h4 = OhAdapter_VsyncOpen("t4"); OhAdapter_VsyncClose(h4); sleepMs(30);
    // (h4 is freed now; the contract is that libgui never uses a closed handle -- only check the live one)
    Rec d; CHECK(OhAdapter_VsyncRequest(h, recCb, &d) == 0, "A7 the live handle still takes requests");

    // A8 failures: no RS connection, Init failure, request failure
    gConnFail = true; CHECK(OhAdapter_VsyncOpen("t5") == nullptr, "A8 no RS connection -> Open returns nullptr"); gConnFail = false;
    int before; { std::lock_guard<std::mutex> l(Mock().m); before = Mock().alive; Mock().initResult = 1; }
    CHECK(OhAdapter_VsyncOpen("t6") == nullptr, "A8 Init failure -> Open returns nullptr");
    { std::lock_guard<std::mutex> l(Mock().m); Mock().initResult = 0; CHECK(Mock().alive == before, "A8 Init failure releases the receiver"); }
    { std::lock_guard<std::mutex> l(Mock().m); Mock().requestResult = 1; }
    Rec e; CHECK(OhAdapter_VsyncRequest(h, recCb, &e) < 0, "A8 RequestNextVSync failure -> negative return");
    { std::lock_guard<std::mutex> l(Mock().m); Mock().requestResult = 0; }
    CHECK(OhAdapter_VsyncRequest(nullptr, recCb, &e) < 0, "A8 a null handle is refused");
    // A11 a failed request leaves no callback behind: the receiver's listener keeps its last callback (as OH's does),
    // so a late pulse must find nothing to call -- the caller is serving that frame from its timer already
    Rec z;
    { std::lock_guard<std::mutex> l(Mock().m); Mock().requestResult = 1; }
    OhAdapter_VsyncRequest(h, recCb, &z);
    { std::lock_guard<std::mutex> l(Mock().m); Mock().requestResult = 0; }
    r1->Pulse(12000); sleepMs(50);
    CHECK(z.N() == 0, "A11 a failed request leaves no callback: a late pulse calls nothing");
    // A9 the period is clamped to 4..100 ms (a bogus tiny period must not make anything spin)
    { std::lock_guard<std::mutex> l(Mock().m); Mock().period = 1000; }
    void* h9 = OhAdapter_VsyncOpen("t9");
    CHECK(h9 != nullptr && OhAdapter_VsyncPeriod(h9) == 4000000, "A9 a 1 us period is clamped to 4 ms at open");
    { std::lock_guard<std::mutex> l(Mock().m); Mock().period = 500000000; }
    Rec g9; OhAdapter_VsyncRequest(h9, recCb, &g9); lastReceiver()->Pulse(9000); sleepMs(50);
    CHECK(g9.N() == 1 && g9.P() == 100000000, "A9 a 500 ms period is clamped to 100 ms on a pulse");
    { std::lock_guard<std::mutex> l(Mock().m); Mock().period = 8333333; }
    OhAdapter_VsyncClose(h9);
    sleepMs(100);   // let the runner finish the posted releases before the process exits
    printf("A fails=%d\n", fails);
    return fails ? 1 : 0;
}
'''

# ----------------------------------------------------------------------------------------------------------------
# Part B mocks: just enough of the libgui headers the source includes, with the AOSP 17 field names
B_MOCKS = {
    'utils/Errors.h': r'''#pragma once
#include <cstdint>
namespace android { typedef int32_t status_t; enum { OK = 0, NO_ERROR = 0, UNKNOWN_ERROR = -2147483647 - 1, NO_INIT = -19, BAD_VALUE = -22 }; }
''',
    'utils/Timers.h': r'''#pragma once
#include <cstdint>
#include <time.h>
typedef int64_t nsecs_t;
enum { SYSTEM_TIME_MONOTONIC = 1 };
#include <atomic>
inline std::atomic<long>& systemTimeCalls() { static std::atomic<long> n{0}; return n; }
// Only the R18/R19 calling thread overrides time for the open/reopen decisions.
inline thread_local nsecs_t testReopenClockNs = -1;
inline nsecs_t systemTime(int) {
    ++systemTimeCalls();
    if (testReopenClockNs >= 0) return testReopenClockNs;
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (nsecs_t)t.tv_sec * 1000000000LL + t.tv_nsec;
}
''',
    'log/log.h': r'''#pragma once
void oh_test_alog(char lvl, const char* fmt);
#define ALOGE(fmt, ...) oh_test_alog('E', fmt)
#define ALOGW(fmt, ...) oh_test_alog('W', fmt)
#define ALOGI(fmt, ...) oh_test_alog('I', fmt)
#define ALOGV(fmt, ...) do {} while (0)
''',
    'gui/DisplayEventReceiver.h': r'''#pragma once
#include <cstdint>
#include <utils/Errors.h>
namespace android {
struct PhysicalDisplayId { uint64_t value; static PhysicalDisplayId fromPort(uint8_t p) { return {p}; } };
enum class DisplayEventType : uint32_t { DISPLAY_EVENT_VSYNC = 0x7673796e, DISPLAY_EVENT_NULL = 0x6e756c6c };
namespace gui {
struct VsyncEventData {
    static constexpr int64_t kFrameTimelinesCapacity = 7;
    int64_t frameInterval; uint32_t preferredFrameTimelineIndex; uint32_t frameTimelinesLength; uint32_t numberQueuedBuffers;
    struct alignas(8) FrameTimeline { int64_t vsyncId; int64_t deadlineTimestamp; int64_t expectedPresentationTime; } frameTimelines[kFrameTimelinesCapacity];
};
struct ParcelableVsyncEventData { VsyncEventData vsync; };
}
using gui::ParcelableVsyncEventData;
class DisplayEventReceiver {
public:
    struct Event {
        struct Header { DisplayEventType type; PhysicalDisplayId displayId __attribute__((aligned(8))); int64_t timestamp __attribute__((aligned(8))); };
        struct VSync { uint32_t count; gui::VsyncEventData vsyncData; };
        Header header;
        union { VSync vsync; char pad[200]; };
    };
};
}
''',
    'private/gui/BitTube.h': r'''#pragma once
#include <atomic>
#include <cstddef>
#include <fcntl.h>
#include <sys/socket.h>
#include <unistd.h>
#include <utils/Errors.h>
namespace android { namespace gui {
class BitTube {
public:
    struct DefaultSizeType {};
    static constexpr DefaultSizeType DefaultSize{};
    explicit BitTube(DefaultSizeType) {
        int s[2];
        // SOCK_DGRAM keeps the message boundaries SEQPACKET gives on Android, and exists on macOS too
        if (socketpair(AF_UNIX, SOCK_DGRAM, 0, s) == 0) { rfd = s[0]; wfd = s[1]; fcntl(rfd, F_SETFL, O_NONBLOCK); fcntl(wfd, F_SETFL, O_NONBLOCK); }
    }
    ~BitTube() { if (rfd >= 0) close(rfd); if (wfd >= 0) close(wfd); }
    status_t initCheck() const { return rfd >= 0 ? NO_ERROR : NO_INIT; }
    int getFd() const { return rfd; }
    static std::atomic<int>& nullWrites() { static std::atomic<int> n{0}; return n; }
    template <typename T> static ssize_t sendObjects(BitTube* tube, T const* events, size_t count) {
        if (tube == nullptr) { ++nullWrites(); return -1; }   // the real BitTube would dereference it
        ssize_t n = ::send(tube->wfd, events, count * sizeof(T), 0);
        return n < 0 ? n : n / (ssize_t)sizeof(T);
    }
    int rfd = -1, wfd = -1;
};
}}
''',
    # <dlfcn.h> is parsed first (glibc declares dlopen __THROW, i.e. noexcept): the source's own later #include is then
    # a guarded no-op and its dlopen/dlsym calls reach the shims
    'test_dl.h': r'''#pragma once
#include <dlfcn.h>
#ifdef __cplusplus
extern "C" {
#endif
void* test_dlopen(const char* name, int flags);
void* test_dlsym(void* h, const char* name);
#ifdef __cplusplus
}
#endif
#define dlopen test_dlopen
#define dlsym test_dlsym
''',
}

B_DRIVER = r'''
#include "test_dl.h"
#include <dlfcn.h>
#include <atomic>
#include <chrono>
#include <cerrno>
#include <poll.h>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <algorithm>
#include <thread>
#include <vector>
#include <utils/Timers.h>
#include "oh_display_event_source.h"
using namespace android;
namespace src = android::oh_display_event_source;
static std::mutex gLogM; static std::string gLog;
void oh_test_alog(char lvl, const char* fmt) { std::lock_guard<std::mutex> l(gLogM); gLog += lvl; gLog += ':'; gLog += fmt; gLog += '\n'; }

// ---- fake bridge -------------------------------------------------------------------------------------------
typedef void (*Cb)(int64_t, int64_t, void*);
struct Fake { std::mutex m; int opens = 0, requests = 0, closes = 0; bool openNull = false, requestFail = false; int requestDelayMs = 0, openDelayMs = 0;
              Cb cb = nullptr; void* ctx = nullptr; int64_t period = 11111111; std::vector<std::string> order; } F;
static int gHandle = 42;
extern "C" void* f_open(const char*) { int d; { std::lock_guard<std::mutex> l(F.m); d = F.openDelayMs; } if (d) std::this_thread::sleep_for(std::chrono::milliseconds(d)); std::lock_guard<std::mutex> l(F.m); ++F.opens; F.order.push_back("open"); return F.openNull ? nullptr : &gHandle; }
extern "C" int f_request(void*, Cb cb, void* ctx) {
    int delay; { std::lock_guard<std::mutex> l(F.m); ++F.requests; delay = F.requestDelayMs; }
    if (delay) std::this_thread::sleep_for(std::chrono::milliseconds(delay));
    std::lock_guard<std::mutex> l(F.m); F.order.push_back("request-return");
    if (F.requestFail) return -1;
    F.cb = cb; F.ctx = ctx; return 0;
}
extern "C" int64_t f_period(void*) { return F.period; }
extern "C" void f_close(void*) { std::lock_guard<std::mutex> l(F.m); ++F.closes; F.order.push_back("close"); F.cb = nullptr; }
extern "C" int f_version1() { return 1; }
extern "C" int f_version2() { return 2; }
static void pulse(int64_t ts) {   // OH delivers the pending one-shot callback on its own thread
    Cb cb; void* ctx; { std::lock_guard<std::mutex> l(F.m); cb = F.cb; ctx = F.ctx; F.cb = nullptr; }
    if (cb) std::thread([=]() { cb(ts, F.period, ctx); }).join();
}
static int gBridgeMode = 2;   // 0 = not loaded, 1 = ABI v1 without close, 2 = ABI v1, 3 = ABI v2, 4 = no version export
static int gLastFlags = -1;
extern "C" void* test_dlopen(const char* name, int flags) {
    gLastFlags = flags;
    if (strcmp(name, "liboh_adapter_bridge.so") != 0) return nullptr;
    return gBridgeMode ? (void*)&gBridgeMode : nullptr;
}
extern "C" void* test_dlsym(void*, const char* n) {
    if (!strcmp(n, "OhAdapter_VsyncAbiVersion"))
        return gBridgeMode == 4 ? nullptr : (gBridgeMode == 3 ? (void*)f_version2 : (void*)f_version1);
    if (gBridgeMode == 1 && strcmp(n, "OhAdapter_VsyncClose") == 0) return nullptr;
    if (!strcmp(n, "OhAdapter_VsyncOpen")) return (void*)f_open;
    if (!strcmp(n, "OhAdapter_VsyncRequest")) return (void*)f_request;
    if (!strcmp(n, "OhAdapter_VsyncPeriod")) return (void*)f_period;
    if (!strcmp(n, "OhAdapter_VsyncClose")) return (void*)f_close;
    return nullptr;
}

static int fails = 0;
#define CHECK(c, msg) do { if (c) printf("PASS %s\n", msg); else { printf("FAIL %s\n", msg); ++fails; } } while (0)
static void sleepMs(int ms) { std::this_thread::sleep_for(std::chrono::milliseconds(ms)); }
static int readEvents(gui::BitTube* t, std::vector<DisplayEventReceiver::Event>& out) {
    DisplayEventReceiver::Event ev; int n = 0;
    while (::recv(t->getFd(), &ev, sizeof(ev), 0) == (ssize_t)sizeof(ev)) { out.push_back(ev); ++n; }
    return n;
}
// Wait for readiness, with one watchdog for the whole set of requests.
static bool waitForFrame(gui::BitTube& tube, std::chrono::steady_clock::time_point deadline) {
    pollfd fd{tube.getFd(), POLLIN, 0};
    for (;;) {
        const auto left = deadline - std::chrono::steady_clock::now();
        if (left <= std::chrono::steady_clock::duration::zero()) return false;
        const auto ms = std::chrono::ceil<std::chrono::milliseconds>(left).count();
        const int rc = poll(&fd, 1, static_cast<int>(ms));
        if (rc < 0 && errno == EINTR) continue;
        return rc == 1 && (fd.revents & POLLIN) != 0;
    }
}
static int fakeReceivers[16];
static const DisplayEventReceiver* R(int i) { return reinterpret_cast<const DisplayEventReceiver*>(&fakeReceivers[i]); }

int main(int argc, char** argv) {
    // the bridge lookup is resolved once per process: argv[1] picks the mode for this run
    gBridgeMode = argc > 1 ? atoi(argv[1]) : 2;
    std::unique_ptr<gui::BitTube> tube;
    if (gBridgeMode == 0) {
        CHECK(!src::attach(R(0), &tube) && tube == nullptr, "B1 bridge not loaded -> upstream path (not attached)");
        CHECK(!src::attached(R(0)) && src::requestNextVsync(R(0)) == NO_INIT, "B1 nothing routed when not attached");
        CHECK((gLastFlags & RTLD_NOLOAD) != 0, "B1 the bridge is looked up with RTLD_NOLOAD");
        printf("B fails=%d\n", fails); return fails ? 1 : 0;
    }
    if (gBridgeMode == 1) {
        CHECK(!src::attach(R(0), &tube), "B2 bridge without the full ABI -> upstream path");
        CHECK(gLog.find("lacks the OhAdapter_Vsync") != std::string::npos, "B2 says which ABI is missing");
        printf("B fails=%d\n", fails); return fails ? 1 : 0;
    }
    if (gBridgeMode == 3 || gBridgeMode == 4) {
        CHECK(!src::attach(R(0), &tube) && F.opens == 0, gBridgeMode == 3 ? "B2 bridge ABI version 2 -> upstream path, nothing called"
                                                                          : "B2 bridge without OhAdapter_VsyncAbiVersion -> upstream path");
        printf("B fails=%d\n", fails); return fails ? 1 : 0;
    }
    // B3 attach + one request + one pulse -> one Event with the AOSP fields
    CHECK(src::attach(R(1), &tube) && tube != nullptr && src::attached(R(1)), "B3 attach gives the receiver a BitTube");
    gui::BitTube* t = tube.get();
    CHECK(src::requestNextVsync(R(1)) == NO_ERROR && F.requests == 1, "B3 requestNextVsync -> one bridge request");
    pulse(1000000);
    std::vector<DisplayEventReceiver::Event> evs; readEvents(t, evs);
    bool ok = evs.size() == 1;
    if (ok) {
        const auto& e = evs[0]; const auto& d = e.vsync.vsyncData;
        ok = e.header.type == DisplayEventType::DISPLAY_EVENT_VSYNC && e.header.timestamp == 1000000 && e.vsync.count == 1 &&
             d.frameTimelinesLength == 1 && d.preferredFrameTimelineIndex == 0 && d.frameInterval == 11111111 &&
             d.frameTimelines[0].vsyncId == 1 && d.frameTimelines[0].deadlineTimestamp == 1000000 + 11111111 &&
             d.frameTimelines[0].expectedPresentationTime == 1000000 + 11111111;
    }
    CHECK(ok, "B3 event: VSYNC, timestamp, count 1, one timeline (vsyncId 1, deadline = ts + period), interval = period");
    pulse(2000000); evs.clear(); readEvents(t, evs);
    CHECK(evs.empty(), "B3 one-shot: no event without a request");

    // B4 coalescing: two requests before the pulse -> one bridge request, one event
    int req0 = F.requests;
    src::requestNextVsync(R(1)); src::requestNextVsync(R(1));
    CHECK(F.requests == req0 + 1, "B4 a second request in the same frame does not re-request");
    pulse(3000000); evs.clear(); readEvents(t, evs);
    CHECK(evs.size() == 1 && evs[0].vsync.count == 2 && evs[0].vsync.vsyncData.frameTimelines[0].vsyncId == 2, "B4 one event, count and vsyncId advance");

    // B5 setVsyncRate: 1 -> every pulse and re-armed; 2 -> every second pulse; 0 -> stops
    src::setVsyncRate(R(1), 1);
    for (int i = 0; i < 3; ++i) pulse(4000000 + i);
    evs.clear(); readEvents(t, evs);
    CHECK(evs.size() == 3, "B5 rate 1: an event on every pulse, re-armed each time");
    src::setVsyncRate(R(1), 2);
    for (int i = 0; i < 4; ++i) pulse(5000000 + i);
    evs.clear(); readEvents(t, evs);
    CHECK(evs.size() == 2, "B5 rate 2: every second pulse");
    int64_t lastId = evs.empty() ? -1 : evs.back().vsync.vsyncData.frameTimelines[0].vsyncId;
    src::setVsyncRate(R(1), 0); pulse(6000000);   // the armed pulse still arrives once
    int reqAfter = F.requests; pulse(6100000);
    evs.clear(); readEvents(t, evs);
    CHECK(F.requests == reqAfter && F.cb == nullptr, "B5 rate 0: no re-arm after the pulse");

    // B6 getLatestVsyncEventData
    gui::ParcelableVsyncEventData pv; memset(&pv, 0, sizeof(pv));
    const int64_t nowB6 = systemTime(SYSTEM_TIME_MONOTONIC);
    CHECK(src::getLatestVsyncEventData(R(1), &pv) == NO_ERROR && pv.vsync.frameTimelinesLength == 1 &&
          pv.vsync.frameInterval == 11111111, "B6 latest: one timeline, interval = period");
    CHECK(pv.vsync.frameTimelines[0].vsyncId == lastId, "B6 latest: vsyncId of the last delivered frame");
    CHECK(pv.vsync.frameTimelines[0].deadlineTimestamp >= nowB6 &&
          (pv.vsync.frameTimelines[0].deadlineTimestamp - 6000000) % 11111111 == 0,
          "B6 latest: an idle receiver's timeline is projected forward on the pulse grid");


    // B7 detach: close called, nothing written after it
    src::detach(R(1));
    CHECK(F.closes == 1 && !src::attached(R(1)), "B7 detach closes the bridge handle");

    // B8 Open fails -> timer stands in (no abort, no SF); OH vsync is tried again after the reopen interval
    { std::lock_guard<std::mutex> l(F.m); F.openNull = true; }
    std::unique_ptr<gui::BitTube> tube2;
    CHECK(src::attach(R(2), &tube2) && tube2 != nullptr, "B8 no OH vsync -> still attached (timer clock)");
    src::requestNextVsync(R(2)); sleepMs(120);
    evs.clear(); if (tube2) readEvents(tube2.get(), evs);
    CHECK(evs.size() == 1 && evs[0].vsync.vsyncData.frameTimelinesLength == 1, "B8 timer clock delivers the requested frame");
    int opens0, reqs0; { std::lock_guard<std::mutex> l(F.m); F.openNull = false; opens0 = F.opens; reqs0 = F.requests; }
    sleepMs(1100);
    src::requestNextVsync(R(2));
    { std::lock_guard<std::mutex> l(F.m); CHECK(F.opens == opens0 + 1 && F.requests == reqs0 + 1, "B11 open retried after the interval, then the request goes to OH vsync"); }
    pulse(7000000); evs.clear(); if (tube2) readEvents(tube2.get(), evs);
    CHECK(evs.size() == 1 && evs[0].header.timestamp == 7000000, "B11 the frame now comes from the OH pulse");
    src::detach(R(2));

    // B9 Request fails -> this one frame from the timer; the next request goes to OH vsync again
    std::unique_ptr<gui::BitTube> tube3; src::attach(R(3), &tube3);
    { std::lock_guard<std::mutex> l(F.m); F.requestFail = true; }
    src::requestNextVsync(R(3)); sleepMs(120);
    evs.clear(); readEvents(tube3.get(), evs);
    CHECK(evs.size() == 1, "B9 request failure -> the timer delivers this frame");
    int reqs1; { std::lock_guard<std::mutex> l(F.m); F.requestFail = false; reqs1 = F.requests; }
    src::requestNextVsync(R(3));
    { std::lock_guard<std::mutex> l(F.m); CHECK(F.requests == reqs1 + 1, "B12 after a failed request the next one goes to OH vsync again"); }
    pulse(8000000); evs.clear(); readEvents(tube3.get(), evs);
    CHECK(evs.size() == 1 && evs[0].header.timestamp == 8000000, "B12 recovered: the frame comes from the OH pulse");
    src::detach(R(3));

    // B13 a timer pulse that lands after detach writes nothing (the channel is gone)
    { std::lock_guard<std::mutex> l(F.m); F.openNull = true; }
    std::unique_ptr<gui::BitTube> tube5; src::attach(R(5), &tube5);
    src::requestNextVsync(R(5));
    sleepMs(5);                    // the timer thread is now inside its one-period (16.7 ms) sleep
    src::detach(R(5)); tube5.reset();
    sleepMs(80);
    CHECK(gui::BitTube::nullWrites() == 0, "B13 a pulse after detach does not write through the closed channel");

    // B14 an idle timer never ticks (no request, no rate)
    std::unique_ptr<gui::BitTube> tube6; src::attach(R(6), &tube6);
    src::requestNextVsync(R(6)); sleepMs(60);   // the timer thread exists and has run once
    const long st0 = systemTimeCalls().load();
    sleepMs(120);
    CHECK(systemTimeCalls().load() == st0, "B14 an idle timer stays quiet (no pulses without a request)");
    src::detach(R(6));
    { std::lock_guard<std::mutex> l(F.m); F.openNull = false; }

    // B15 vsyncId is process-wide: two receivers never hand out the same id
    std::unique_ptr<gui::BitTube> t7, t8; src::attach(R(7), &t7); src::attach(R(8), &t8);
    std::vector<int64_t> ids;
    for (int i = 0; i < 3; ++i) {
        src::requestNextVsync(R(7)); pulse(9000000 + i);
        src::requestNextVsync(R(8)); pulse(9100000 + i);
    }
    evs.clear(); readEvents(t7.get(), evs); for (auto& e : evs) ids.push_back(e.vsync.vsyncData.frameTimelines[0].vsyncId);
    evs.clear(); readEvents(t8.get(), evs); for (auto& e : evs) ids.push_back(e.vsync.vsyncData.frameTimelines[0].vsyncId);
    std::vector<int64_t> sorted = ids; std::sort(sorted.begin(), sorted.end());
    CHECK(ids.size() == 6 && std::adjacent_find(sorted.begin(), sorted.end()) == sorted.end(), "B15 vsyncIds are unique across receivers");
    src::detach(R(7)); src::detach(R(8));

    // B17 the period is clamped to 4..100 ms
    { std::lock_guard<std::mutex> l(F.m); F.period = 1000; }
    std::unique_ptr<gui::BitTube> t9; src::attach(R(9), &t9);
    src::requestNextVsync(R(9)); pulse(10000000);
    evs.clear(); readEvents(t9.get(), evs);
    CHECK(evs.size() == 1 && evs[0].vsync.vsyncData.frameInterval == 4000000, "B17 a 1 us period is clamped to 4 ms");
    src::detach(R(9));
    { std::lock_guard<std::mutex> l(F.m); F.period = 11111111; }

    // R18: issue the next request only after the real fallback event arrived.
    constexpr int64_t reopenNs = 1'000'000'000;
    constexpr int64_t attachNs = 10 * reopenNs;
    testReopenClockNs = attachNs;
    { std::lock_guard<std::mutex> l(F.m); F.openNull = true; }
    std::unique_ptr<gui::BitTube> t10;
    if (!src::attach(R(10), &t10) || !t10) {
        CHECK(false, "R18 fallback receiver attaches");
        return 1;
    }
    int o18, q18;
    { std::lock_guard<std::mutex> l(F.m); o18 = F.opens; q18 = F.requests; }
    testReopenClockNs = attachNs + reopenNs - 1;
    const auto frameDeadline = std::chrono::steady_clock::now() + std::chrono::seconds(8);
    evs.clear();
    bool onePerRequest = true;
    for (int i = 0; i < 6; ++i) {
        if (src::requestNextVsync(R(10)) != NO_ERROR || !waitForFrame(*t10, frameDeadline)
                || readEvents(t10.get(), evs) != 1) {
            onePerRequest = false;
            break;
        }
    }
    CHECK(onePerRequest && evs.size() == 6, "R18 six requests deliver six timer frames");
    {
        std::lock_guard<std::mutex> l(F.m);
        CHECK(F.opens == o18, "R18 no extra open before the retry boundary");
        CHECK(F.requests == q18, "R18 no OH request while using the timer");
        F.openNull = false;
    }

    // R19: an open is eligible at the exact boundary and its handle is reused.
    testReopenClockNs = attachNs + reopenNs;
    src::requestNextVsync(R(10));
    testReopenClockNs = -1;
    {
        std::lock_guard<std::mutex> l(F.m);
        CHECK(F.opens == o18 + 1 && F.requests == q18 + 1, "R19 OH reopens at the retry boundary");
    }
    pulse(11000000);
    int o19, q19; { std::lock_guard<std::mutex> l(F.m); o19 = F.opens; q19 = F.requests; }
    src::requestNextVsync(R(10)); sleepMs(80);
    evs.clear(); readEvents(t10.get(), evs);
    { std::lock_guard<std::mutex> l(F.m); CHECK(F.opens == o19 && F.requests == q19 + 1, "R19 recovered handle reused (no reopen)"); }
    CHECK(evs.size() == 1, "R19 timer silent while the OH pulse is armed (only the first frame)");
    pulse(11100000); src::detach(R(10));
    // R20 handle opened while detach runs is closed exactly once by arm
    { std::lock_guard<std::mutex> l(F.m); F.openNull = true; }
    std::unique_ptr<gui::BitTube> t11; src::attach(R(11), &t11);
    { std::lock_guard<std::mutex> l(F.m); F.openNull = false; }
    sleepMs(1100);
    int c20, q20; { std::lock_guard<std::mutex> l(F.m); c20 = F.closes; q20 = F.requests; F.openDelayMs = 200; F.order.clear(); }
    std::thread rq20([]() { src::requestNextVsync(R(11)); });
    sleepMs(50); src::detach(R(11)); rq20.join();
    { std::lock_guard<std::mutex> l(F.m); F.openDelayMs = 0;
      CHECK(F.closes == c20 + 1 && F.requests == q20 && F.order.size() == 2 && F.order[0] == "open" && F.order[1] == "close", "R20 handle opened during detach closed once, never requested"); }

    // B18 a handle whose requests keep failing is closed after 3 in a row; the reopen path takes over
    std::unique_ptr<gui::BitTube> t12; src::attach(R(12), &t12);
    int c18, o18b; { std::lock_guard<std::mutex> l(F.m); F.requestFail = true; c18 = F.closes; o18b = F.opens; }
    for (int i = 0; i < 3; ++i) { src::requestNextVsync(R(12)); sleepMs(40); }
    { std::lock_guard<std::mutex> l(F.m); CHECK(F.closes == c18 + 1, "B18 after 3 failed requests in a row the handle is closed"); F.requestFail = false; }
    sleepMs(1100);
    src::requestNextVsync(R(12));
    { std::lock_guard<std::mutex> l(F.m); CHECK(F.opens == o18b + 1, "B18 then OH vsync is reopened (at most once a second)"); }
    pulse(13000000); evs.clear(); readEvents(t12.get(), evs);
    CHECK(!evs.empty() && evs.back().header.timestamp == 13000000, "B18 and the frames come from OH vsync again");
    src::detach(R(12));

    // B10 detach waits for an in-flight request before closing the handle
    std::unique_ptr<gui::BitTube> tube4; src::attach(R(4), &tube4);
    { std::lock_guard<std::mutex> l(F.m); F.requestDelayMs = 200; F.order.clear(); }
    std::thread rq([]() { src::requestNextVsync(R(4)); });
    sleepMs(50); src::detach(R(4)); rq.join();
    { std::lock_guard<std::mutex> l(F.m); F.requestDelayMs = 0;
      CHECK(F.order.size() >= 2 && F.order[0] == "request-return" && F.order.back() == "close", "B10 close only after the in-flight request returned"); }
    printf("B fails=%d\n", fails);
    return fails ? 1 : 0;
}
'''


def write_tree(base, files):
    for rel, text in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def compile_run(cxx, td, name, srcs, incs, extra=(), args_list=((),)):
    exe = td / name
    cmd = [cxx, '-std=c++17', '-w', '-pthread'] + list(extra) + ['-I' + str(i) for i in incs] + [str(s) for s in srcs] + ['-o', str(exe)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        return ['FAIL %s does not compile: %s' % (name, (r.stderr or r.stdout).strip().splitlines()[:6])]
    out = []
    wrap = TSAN_WRAP if '-fsanitize=thread' in extra else []   # every TSan binary runs under the probe's wrapper
    if wrap:
        out.append('NOTE %s runs under %r' % (name, wrap))
    for args in args_list:
        try:
            r = subprocess.run(list(wrap) + [str(exe)] + list(args), capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            out.append('FAIL %s %s timed out (deadlock?)' % (name, ' '.join(args)))
            continue
        got = [l for l in r.stdout.splitlines() if l.startswith(('PASS', 'FAIL'))]
        if not got:   # a run that reported no check ran nothing (e.g. a wrapper that never started the binary)
            out.append('FAIL %s %s reported no checks (rc %d)' % (name, ' '.join(args), r.returncode))
        out += got
        if 'ThreadSanitizer' in r.stderr:
            m = re.search(r'WARNING: ThreadSanitizer: ([^\n]*)', r.stderr)
            out.append('FAIL %s %s ThreadSanitizer: %s' % (name, ' '.join(args), m.group(1) if m else 'report'))
        elif r.returncode != 0 and not any(l.startswith('FAIL') for l in r.stdout.splitlines()):
            out.append('FAIL %s %s exited %d: %s' % (name, ' '.join(args), r.returncode, r.stderr.strip()[-300:]))
    return out


def tsan_wrap():
    """['setarch', <machine>, '-R'] when it runs here (ASLR off for the TSan process only, no sysctl), else []."""
    sa = shutil.which('setarch')
    if not sa:
        return []
    wrap = [sa, os.uname().machine, '-R']
    try:
        r = subprocess.run(wrap + ['true'], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return wrap if r.returncode == 0 else []


TSAN_WRAP = []   # set by tsan_unusable: the wrapper the probe ran under, used by compile_run for every TSan binary


def tsan_unusable(cxx, d):
    """None when an empty program builds and RUNS under -fsanitize=thread; otherwise why not (no runtime, or a kernel
    whose mmap randomisation TSan cannot live with: "FATAL: ThreadSanitizer: unexpected memory mapping").  The probe
    runs under tsan_wrap() first and plain second; the first that works becomes TSAN_WRAP."""
    global TSAN_WRAP
    exe = d / 'tsan-probe'
    r = subprocess.run([cxx, '-fsanitize=thread', '-x', 'c++', '-', '-o', str(exe)],
                       input='#include <cstdio>\nint main(){std::puts("TSAN_PROBE_RAN");}', capture_output=True, text=True)
    if r.returncode != 0:
        return '%s has no TSan runtime here' % cxx
    why, w = None, tsan_wrap()
    for wrap in ([w] if w else []) + [[]]:
        try:
            r = subprocess.run(wrap + [str(exe)], capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            why = why or 'TSan probe timed out under %r' % (wrap,)
            continue
        if r.returncode == 0 and 'TSAN_PROBE_RAN' in r.stdout:   # the probe itself ran, not only its wrapper
            TSAN_WRAP = wrap
            return None
        why = why or 'TSan cannot run on this host (%s)' % ((r.stderr.strip().splitlines() or ['rc %d' % r.returncode])[0][:90])
    return why


def part_a(root, cxx, td):
    d = td / 'a'
    write_tree(d / 'inc', A_MOCKS)
    shutil.copy(root / CONN_H, d / 'inc' / 'oh_vsync_connection.h')
    (d / 'driver.cpp').write_text(A_DRIVER)
    out = compile_run(cxx, d, 'a.out', [root / BRIDGE, d / 'driver.cpp'], [d / 'inc'])
    # the same scenarios under ThreadSanitizer: the lock discipline (inCallback, closed, cb) is what keeps Close
    # from returning under a running callback, and a timing test alone cannot see a counter moved out of its lock
    why = tsan_unusable(cxx, d)
    if why:
        out.append('SKIP part A under ThreadSanitizer: %s' % why)
    else:
        tsan = compile_run(cxx, d, 'a-tsan.out', [root / BRIDGE, d / 'driver.cpp'], [d / 'inc'], extra=['-fsanitize=thread', '-g', '-O1'])
        out += [l.replace('PASS ', 'PASS [tsan] ', 1) if l.startswith('PASS') else l for l in tsan]
    return out


def part_b(root, cxx, td):
    d = td / 'b'
    write_tree(d / 'inc', B_MOCKS)
    shutil.copy(root / GUI_H, d / 'inc' / 'oh_display_event_source.h')
    (d / 'driver.cpp').write_text(B_DRIVER)
    modes = (('0',), ('1',), ('2',), ('3',), ('4',))
    inc = ['-include', str(d / 'inc' / 'test_dl.h')]
    out = compile_run(cxx, d, 'b.out', [root / GUI_SRC, d / 'driver.cpp'], [d / 'inc'], extra=inc, args_list=modes)
    why = tsan_unusable(cxx, d)
    if why:
        out.append('SKIP part B under ThreadSanitizer: %s' % why)
    else:
        tsan = compile_run(cxx, d, 'b-tsan.out', [root / GUI_SRC, d / 'driver.cpp'], [d / 'inc'],
                           extra=inc + ['-fsanitize=thread', '-g', '-O1'], args_list=modes)
        out += [l.replace('PASS ', 'PASS [tsan] ', 1) if l.startswith('PASS') else l for l in tsan]
    return out


def part_c(root):
    out = []

    def check(cond, msg):
        out.append(('PASS ' if cond else 'FAIL ') + msg)

    patch = (root / PATCH).read_text()
    added = '\n'.join(l[1:] for l in patch.splitlines() if l.startswith('+') and not l.startswith('+++'))
    check('#include "oh_display_event_source.h"' in added, 'C1 the patch includes the source header')
    # ctor hunk: attach is added before the context line that asks SurfaceFlinger
    m = re.search(r'^@@[^\n]*\n(?:[ +-][^\n]*\n)*?\+\s*if \(oh_display_event_source::attach\(this, &mDataChannel\)\)'
                  r'(?:[ +-][^\n]*\n)*?[ ]\s*sp<gui::ISurfaceComposer> sf\(ComposerServiceAIDL::getComposerService\(\)\);', patch, re.M)
    check(m is not None, 'C2 the constructor attaches before ComposerServiceAIDL::getComposerService()')
    ctor = re.search(r'\+\s*if \(oh_display_event_source::attach\(this, &mDataChannel\)\) \{\n(\+[^\n]*\n)*?\+\s*return;', patch)
    check(ctor is not None and 'mInitError = NO_ERROR' in ctor.group(0), 'C2 the attached constructor returns with mInitError = NO_ERROR')
    check(re.search(r'~DisplayEventReceiver\(\) \{\n\+[^\n]*\n\+\s*oh_display_event_source::detach\(this\);', patch) is not None,
          'C3 the destructor detaches')
    hunks = re.split(r'^(?=@@)', patch, flags=re.M)
    for fn, call in (('setVsyncRate', 'setVsyncRate(this, count)'), ('requestNextVsync', 'requestNextVsync(this)'),
                     ('getLatestVsyncEventData', 'getLatestVsyncEventData(this, outVsyncEventData)')):
        # the hunk holding the routed call; inside it the guard comes before the first use of mEventConnection
        hunk = next((h for h in hunks if 'oh_display_event_source::' + call in h), '')
        i_route = hunk.find('oh_display_event_source::attached(this)')
        i_call = hunk.find('oh_display_event_source::' + call)
        i_conn = hunk.find('mEventConnection')
        check(hunk != '' and 0 <= i_route < i_call and (i_conn < 0 or i_call < i_conn),
              'C4 %s routes to the source before mEventConnection' % fn)
    check(not re.search(r'^\+\s*(std::|sp<|bool |int |void\* )\w+ m\w+;', patch, re.M) and 'DisplayEventReceiver.h' not in patch,
          'C5 no member added (DisplayEventReceiver is embedded in DisplayEventDispatcher)')
    bp = (root / BP_PATCH).read_text()
    check(re.search(r'^ +"DisplayEventReceiver\.cpp",\n(\+[^\n]*\n)*?\+\s*"oh_display_event_source\.cpp",', bp, re.M) is not None,
          'C6 Android.bp adds oh_display_event_source.cpp to libgui-sources')
    apply_sh = (root / APPLY).read_text()
    a2c_copies = apply_sh.split('local A2C_COPIES=(', 1)[1].split('\n    )', 1)[0] if 'local A2C_COPIES=(' in apply_sh else ''
    a2c_patches = apply_sh.split('local A2C_PATCHES=(', 1)[1].split('\n    )', 1)[0] if 'local A2C_PATCHES=(' in apply_sh else ''
    check('"src/framework/app-bridge/gui-vsync/oh_display_event_source.cpp|frameworks/native/libs/gui/oh_display_event_source.cpp"' in a2c_copies and
          '"src/framework/app-bridge/gui-vsync/oh_display_event_source.h|frameworks/native/libs/gui/oh_display_event_source.h"' in a2c_copies,
          'C7 A2C_COPIES copies the source and header into libgui')
    check('"frameworks/native/libs/gui/DisplayEventReceiver.cpp.patch"' in a2c_patches and
          '"frameworks/native/libs/gui/Android.bp.patch"' in a2c_patches, 'C7 A2C_PATCHES applies both libgui patches')
    gui = (root / GUI_SRC).read_text()
    looked = set(re.findall(r'dlsym\(h, "(OhAdapter_Vsync\w+)"\)', gui))
    bridge = (root / BRIDGE).read_text()
    exported = set(re.findall(r'extern "C" __attribute__\(\(visibility\("default"\)\)\)\s*\n[\w\s\*]*?\b(OhAdapter_Vsync\w+)\(', bridge))
    check(looked == {'OhAdapter_VsyncAbiVersion', 'OhAdapter_VsyncOpen', 'OhAdapter_VsyncRequest', 'OhAdapter_VsyncPeriod',
                     'OhAdapter_VsyncClose'} and looked == exported,
          'C8 the bridge exports exactly the five names libgui looks up (%s)' % ','.join(sorted(exported)))
    lv = re.search(r'constexpr int kBridgeAbiVersion = (\d+);', gui)
    bv = re.search(r'constexpr int kAbiVersion = (\d+);', bridge)
    check(lv is not None and bv is not None and lv.group(1) == bv.group(1), 'C8 libgui and the bridge speak the same ABI version')
    check(re.search(r'dlopen\("liboh_adapter_bridge\.so",[^)]*RTLD_NOLOAD', gui) is not None, 'C9 libgui never pulls the bridge in (RTLD_NOLOAD)')
    der = (root / DER).read_text()
    check('OhCreateVsyncConnection("AdapterFrameClock")' in der and 'oh_rs_create_vsync_connection(' not in der and
          'AdapterVSyncToken' not in der, 'C10 the Java frame clock opens its connection through the shared helper')
    check('OhCreateVsyncConnection(n)' in bridge, 'C10 the NDK clock uses the same helper')
    return out


MUTATIONS = [
    ('A one-shot lost', BRIDGE, '        v->cb = nullptr;\n        v->ctx = nullptr;\n        periodNs', '        periodNs'),
    ('A close does not wait for the callback', BRIDGE, 'v->idle.wait(lk, [v]() { return v->inCallback == 0; });', '(void)0;'),
    ('A handle freed off the runner', BRIDGE, '    auto handler = oh_adapter::SharedHandler();\n    if (handler == nullptr ||',
     '    v->receiver = nullptr;\n    auto handler = oh_adapter::SharedHandler();\n    if (handler == nullptr ||'),
    ('A runner per handle', BRIDGE, 'static std::once_flag once;', 'std::once_flag once;'),
    ('A inCallback outside its lock', BRIDGE, '        ++v->inCallback;\n        v->callbackThread = std::this_thread::get_id();\n    }\n',
     '        v->callbackThread = std::this_thread::get_id();\n    }\n    ++v->inCallback;\n'),
    ('A no period clamp', BRIDGE, '    return p < kMinPeriodNs ? kMinPeriodNs : (p > kMaxPeriodNs ? kMaxPeriodNs : p);', '    return p;'),
    ('A version export renamed', BRIDGE, 'int OhAdapter_VsyncAbiVersion()', 'int OhAdapter_VsyncAbiVersionX()'),
    ('B timeline length 0', GUI_SRC, 'd->frameTimelinesLength = 1;', 'd->frameTimelinesLength = 0;'),
    ('B rate ignored', GUI_SRC, 'if (rate > 0 && pulses % rate == 0) deliver = true;', ''),
    ('B no coalescing', GUI_SRC, 'if (closed || armed) return;   // coalesce', 'if (closed) return;   // coalesce'),
    ('B detach does not wait for a request', GUI_SRC, 's->requestDone.wait(lk, [&]() { return s->requesting == 0; });', ''),
    ('B no timer fallback', GUI_SRC, '    useTimerLocked();\n    if (drop != nullptr) {', '    if (drop != nullptr) {'),
    ('B without RTLD_NOLOAD', GUI_SRC, 'RTLD_NOW | RTLD_NOLOAD', 'RTLD_NOW'),
    ('B pulse after detach writes', GUI_SRC, '        if (closed) return;\n        armed = false;', '        armed = false;'),
    ('B timer ticks while idle', GUI_SRC, 'return self->closed || self->timerArmed; });', 'return true; });'),
    ('B latest vsyncId off by one', GUI_SRC, 'fillVsyncEventData(&out->vsync, s->vsyncId, base, s->periodNs);',
     'fillVsyncEventData(&out->vsync, s->vsyncId + 1, base, s->periodNs);'),
    ('B fallback never recovers', GUI_SRC, '              h != nullptr ? "request" : "open", periodNs);\n    }\n    void* drop = nullptr;',
     '              h != nullptr ? "request" : "open", periodNs);\n    }\n    handle = nullptr;\n    lastOpenAttempt = INT64_MAX / 2;\n    void* drop = nullptr;'),
    ('B open never retried', GUI_SRC, 'if (now - lastOpenAttempt < kReopenIntervalNs) {', 'if (true) {'),
    ('B ABI version ignored', GUI_SRC, 'if (v != kBridgeAbiVersion) {', 'if (false) {'),
    ('B no period clamp', GUI_SRC, '    return std::clamp(p, kMinPeriodNs, kMaxPeriodNs);', '    return p;'),
    ('B vsyncId per receiver', GUI_SRC, 'vsyncId = ++gNextVsyncId;', 'vsyncId = vsyncId + 1;'),
    ('B latest not projected', GUI_SRC, '        base += (now - base) / s->periodNs * s->periodNs;', ''),
    ('B dead handle never dropped', GUI_SRC, 'constexpr int kDropAfterFailures = 3;', 'constexpr int kDropAfterFailures = 1000000;'),
    ('A failed request keeps its callback', BRIDGE, '        if (v->cb == cb && v->ctx == ctx) {\n            v->cb = nullptr;', '        if (false) {\n            v->cb = nullptr;'),
    ('C attach after SurfaceFlinger', PATCH, None, None),
    ('C destructor without detach', PATCH, '+    oh_display_event_source::detach(this);\n', ''),
    ('C requestNextVsync not routed', PATCH, '+    if (oh_display_event_source::attached(this)) {  // oh-adapter\n+        return oh_display_event_source::requestNextVsync(this);\n+    }\n', ''),
    ('C bp without the source', BP_PATCH, '"oh_display_event_source.cpp",', '"x.cpp",'),
    ('C A2C copy missing', APPLY, '"src/framework/app-bridge/gui-vsync/oh_display_event_source.cpp|', '"src/framework/app-bridge/gui-vsync/oh_display_event_source_X.cpp|'),
    ('C bridge export renamed', BRIDGE, 'int64_t OhAdapter_VsyncPeriod(void* h)', 'int64_t OhAdapter_VsyncPeriodX(void* h)'),
    ('C ABI versions differ', BRIDGE, 'constexpr int kAbiVersion = 1;', 'constexpr int kAbiVersion = 2;'),
]


def mutate_attach_after_sf(text):
    """Move the attach block below the SurfaceFlinger lookup line.  The block and the line must each be there exactly
    once (ValueError otherwise): with no lookup line the edit would only delete the block -- another fault (K37 C522)."""
    blks = re.findall(r'(\+    // oh-adapter: before any SurfaceFlinger lookup[^\n]*\n(?:\+[^\n]*\n)*?\+    \}\n)', text)
    sfl = '     sp<gui::ISurfaceComposer> sf(ComposerServiceAIDL::getComposerService());\n'
    if len(blks) != 1:
        raise ValueError('attach block found %d times (want exactly 1)' % len(blks))
    text = text.replace(blks[0], '', 1)
    mutanchors.once(text, sfl, 'the SurfaceFlinger lookup line')   # the insertion site
    return text.replace(sfl, sfl + blks[0], 1)


def run(root, cxx, quiet=False):
    with tempfile.TemporaryDirectory() as t:
        td = Path(t)
        out = []
        if cxx:
            out += part_a(root, cxx, td)
            out += part_b(root, cxx, td)
        else:
            out.append('SKIP parts A and B: no clang++ / g++')
        out += part_c(root)
    return out


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor on ROOT/rel, as below
        for name, rel, old, new in MUTATIONS:
            text = (ROOT / rel).read_text()
            if old is None:
                mutanchors.call(name, mutate_attach_after_sf, text)
            else:
                mutanchors.check(name, text, old)
        mutanchors.done(len(MUTATIONS))
    cxx = shutil.which('clang++') or shutil.which('g++')
    if '--require-cxx' in sys.argv and not cxx:
        print('no C++ compiler')
        return 3
    out = run(ROOT, cxx)
    for l in out:
        print(l)
    n_fail = sum(1 for l in out if l.startswith('FAIL'))
    n_pass = sum(1 for l in out if l.startswith('PASS'))
    print('%d/%d PASS' % (n_pass, n_pass + n_fail))
    rc = 1 if n_fail else 0
    if '--selftest-mutations' in sys.argv:
        caught = 0
        for name, rel, old, new in MUTATIONS:
            with tempfile.TemporaryDirectory() as t:
                mroot = Path(t)
                for f in FILES:
                    (mroot / f).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / f, mroot / f)
                text = (mroot / rel).read_text()
                if old is None:
                    new_text = mutate_attach_after_sf(text)
                else:
                    if text.count(old) != 1:
                        print('MUTATION %-40s NOT APPLICABLE (pattern count %d)' % (name, text.count(old)))
                        rc = 1
                        continue
                    new_text = text.replace(old, new)
                (mroot / rel).write_text(new_text)
                mout = run(mroot, cxx)
                bad = [l for l in mout if l.startswith('FAIL')]
                if bad:
                    caught += 1
                    print('MUTATION %-40s caught by: %s' % (name, bad[0][5:90]))
                else:
                    print('MUTATION %-40s NOT CAUGHT' % name)
                    rc = 1
        print('mutations caught: %d/%d' % (caught, len(MUTATIONS)))
    return rc


if __name__ == '__main__':
    sys.exit(main())
