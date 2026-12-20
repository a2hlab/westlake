#!/usr/bin/env python3
"""Host test: WL-1121-B1 -- aanw_perform and aanw_dequeueBuffer never leave a caller's out-params as they were.

What is compiled for real, cut by name from oh_anativewindow_bridge.cpp: anw_write_nothing (the "nothing" answer per
op), aanw_perform, aanw_dequeueBuffer, wrap_oh_buffer and anw_now_ns, with the file's removed-op constants, against a
fake AdapterAnw and stub OH / pixel-format calls.  The NATIVE_WINDOW_* perform op values are AOSP 17 window.h's, pinned
below together with whether the op has out-params (the three ANATIVEWINDOW_PERFORM_* aliases resolved through
apex/window.h); when the AOSP tree is present (AOSP_ROOT, default ~/aosp) the pins are checked
against it and every perform op of that window.h must be classified here (a new op, GET_ or not, fails until it is).

Every out-param is passed inside a guard: 16 canary bytes before and after it, so a write of the wrong width (an int
through a bool*, an int32 through an int64*) or past the end is seen, and poisoned (fence 12345, buffer 0xdead, every
other byte 0x5a).  The compile adds -fsanitize=address,undefined (no recovery) when the toolchain links it.
  (1) Normal path, each out-param op: the op's "nothing" (no buffer, fence -1, empty crop, transform 0, the identity
      matrix, 0, bool true for throttling / false for the removed 28 / 29, an empty LOCK buffer with the caller's dirty
      bounds left as given), the canaries intact, -ENOSYS still, exactly one DEBUG line with the op (the gap list);
      the ops answered before (NEXT_FRAME_ID, LAST_DEQUEUE_START, LAST_QUEUE_DURATION, FRAME_TIMESTAMPS) unchanged
      (rc 0, their values); null out-pointers skipped; an unknown op -ENOSYS.
  (2) Early exits (review B1): a window that is not ours (-EINVAL) and an abandoned B-4 layer window (-ENODEV) answer
      every out-param op the same "nothing" way (the answered ones too: frame id 0, durations 0, timestamps PENDING),
      rc unchanged -- the PixelCopy-on-an-abandoned-layer shape: hwui's unique_fd would close -1.
  (1)+(2) Ops WITHOUT out-params, with the arguments window.h really sends (size_t, uint64_t, int64_t, bool, double;
      review r3 N-B) and, for the pointer-argument ones (damage rects, HDR metadata, additional options, sideband
      handle, acquired-callback data), canary objects that must come back untouched: on the early exits rc is the
      exit's (review r2 SF-2), on the live window 0 or -ENOSYS (review r3 SF-3) -- a stray pointer va_arg in either
      dispatch would take an integer argument as a pointer and write through it.
  (3) aanw_query (review r2 SF-1): a window that is not ours answers *value = 0 with -EINVAL; a null value -EINVAL.
  (4) aanw_dequeueBuffer (review S2): not ours, abandoned, OH RequestBuffer refused (-EIO) and wrap failure (-ENOMEM,
      the fence OH handed over closed) write *outBuf = nullptr and *outFenceFd = -1 (a null outFenceFd skipped); the
      success path hands over the wrapped buffer and OH's fence.
Static: every out-param op has a case in anw_write_nothing and in aanw_perform's switch; no op without out-params has a
case in anw_write_nothing; the early exit calls the writer before va_end and returns after it, with -EINVAL and -ENODEV
as its two answers in either order (review r3 NIT-2R: no pinned local name or spacing); the QUERY pins equal AOSP 17's
query enum, the ANATIVEWINDOW_QUERY_* aliases resolved from vndk/window.h (review r3 N-C).

--selftest-mutations [--json OUT] applies source mutations (value, order, width, rc, early exit, dequeue exits, stray
live cases), table mutations of the pinned values, and behaviour-identical edits that must NOT fail (respacing,
renaming); each mutation must fail a check, each identical edit must pass.
  Needs clang++ or g++ (exit 3 with --require-cxx when there is none, else SKIP).
Run: python3 tool/tests/host_anw_perform_outparams_test.py [--selftest-mutations] [--require-cxx]
"""
import contextlib
import io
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
ANW = 'src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp'
AOSP = Path(os.environ.get('AOSP_ROOT', str(Path.home() / 'aosp')))
WINDOW_H = 'frameworks/native/libs/nativewindow/include/system/window.h'

# AOSP 17 window.h perform ops: name -> (value, has out-params).  Pointer arguments that are inputs (damage rects,
# metadata, interceptors, listeners, options) are not out-params.
OPS = {
    'NATIVE_WINDOW_SET_USAGE': (0, False), 'NATIVE_WINDOW_CONNECT': (1, False), 'NATIVE_WINDOW_DISCONNECT': (2, False),
    'NATIVE_WINDOW_SET_CROP': (3, False), 'NATIVE_WINDOW_SET_BUFFER_COUNT': (4, False),
    'NATIVE_WINDOW_SET_BUFFERS_GEOMETRY': (5, False), 'NATIVE_WINDOW_SET_BUFFERS_TRANSFORM': (6, False),
    'NATIVE_WINDOW_SET_BUFFERS_TIMESTAMP': (7, False), 'NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS': (8, False),
    'NATIVE_WINDOW_SET_BUFFERS_FORMAT': (9, False), 'NATIVE_WINDOW_SET_SCALING_MODE': (10, False),
    'NATIVE_WINDOW_LOCK': (11, True), 'NATIVE_WINDOW_UNLOCK_AND_POST': (12, False),
    'NATIVE_WINDOW_API_CONNECT': (13, False), 'NATIVE_WINDOW_API_DISCONNECT': (14, False),
    'NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS': (15, False), 'NATIVE_WINDOW_SET_POST_TRANSFORM_CROP': (16, False),
    'NATIVE_WINDOW_SET_BUFFERS_STICKY_TRANSFORM': (17, False), 'NATIVE_WINDOW_SET_SIDEBAND_STREAM': (18, False),
    'NATIVE_WINDOW_SET_BUFFERS_DATASPACE': (19, False), 'NATIVE_WINDOW_SET_SURFACE_DAMAGE': (20, False),
    'NATIVE_WINDOW_SET_SHARED_BUFFER_MODE': (21, False), 'NATIVE_WINDOW_SET_AUTO_REFRESH': (22, False),
    'NATIVE_WINDOW_GET_REFRESH_CYCLE_DURATION': (23, True), 'NATIVE_WINDOW_GET_NEXT_FRAME_ID': (24, True),
    'NATIVE_WINDOW_ENABLE_FRAME_TIMESTAMPS': (25, False), 'NATIVE_WINDOW_GET_COMPOSITOR_TIMING': (26, True),
    'NATIVE_WINDOW_GET_FRAME_TIMESTAMPS': (27, True), 'NATIVE_WINDOW_SET_USAGE64': (30, False),
    'NATIVE_WINDOW_GET_CONSUMER_USAGE64': (31, True), 'NATIVE_WINDOW_SET_BUFFERS_SMPTE2086_METADATA': (32, False),
    'NATIVE_WINDOW_SET_BUFFERS_CTA861_3_METADATA': (33, False),
    'NATIVE_WINDOW_SET_BUFFERS_HDR10_PLUS_METADATA': (34, False), 'NATIVE_WINDOW_SET_AUTO_PREROTATION': (35, False),
    'NATIVE_WINDOW_GET_LAST_DEQUEUE_START': (36, True), 'NATIVE_WINDOW_SET_DEQUEUE_TIMEOUT': (37, False),
    'NATIVE_WINDOW_GET_LAST_DEQUEUE_DURATION': (38, True), 'NATIVE_WINDOW_GET_LAST_QUEUE_DURATION': (39, True),
    'NATIVE_WINDOW_SET_FRAME_RATE': (40, False), 'NATIVE_WINDOW_SET_CANCEL_INTERCEPTOR': (41, False),
    'NATIVE_WINDOW_SET_DEQUEUE_INTERCEPTOR': (42, False), 'NATIVE_WINDOW_SET_PERFORM_INTERCEPTOR': (43, False),
    'NATIVE_WINDOW_SET_QUEUE_INTERCEPTOR': (44, False), 'NATIVE_WINDOW_ALLOCATE_BUFFERS': (45, False),
    'NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER': (46, True), 'NATIVE_WINDOW_SET_QUERY_INTERCEPTOR': (47, False),
    'NATIVE_WINDOW_SET_FRAME_TIMELINE_INFO': (48, False), 'NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER2': (49, True),
    'NATIVE_WINDOW_SET_BUFFERS_ADDITIONAL_OPTIONS': (50, False),
    'NATIVE_WINDOW_SET_PRODUCER_THROTTLING_ENABLED': (51, False),
    'NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED': (52, True), 'NATIVE_WINDOW_SET_PRESENT_MODE': (53, False),
    'NATIVE_WINDOW_GET_LAST_REPLACED_FRAME_ID': (54, True), 'NATIVE_WINDOW_API_SET_ON_ACQUIRED_CALLBACK': (55, False),
    'NATIVE_WINDOW_API_SET_ON_DROPPED_CALLBACK': (56, False), 'NATIVE_WINDOW_API_CONNECT_WITH_LISTENER': (57, False),
}
OUT_OPS = sorted(k for k, (_, out) in OPS.items() if out)
NO_OUT_OPS = sorted(k for k, (_, out) in OPS.items() if not out)
# AOSP 17 window.h query keys aanw_query names (a separate enum; the ANATIVEWINDOW_QUERY_* aliases from vndk/window.h)
QUERY = {
    'NATIVE_WINDOW_WIDTH': 0, 'NATIVE_WINDOW_HEIGHT': 1, 'NATIVE_WINDOW_FORMAT': 2, 'NATIVE_WINDOW_MIN_UNDEQUEUED_BUFFERS': 3,
    'NATIVE_WINDOW_QUEUES_TO_WINDOW_COMPOSER': 4, 'NATIVE_WINDOW_CONCRETE_TYPE': 5, 'NATIVE_WINDOW_DEFAULT_WIDTH': 6,
    'NATIVE_WINDOW_DEFAULT_HEIGHT': 7, 'NATIVE_WINDOW_TRANSFORM_HINT': 8, 'NATIVE_WINDOW_CONSUMER_USAGE_BITS': 10,
    'NATIVE_WINDOW_DEFAULT_DATASPACE': 12, 'NATIVE_WINDOW_BUFFER_AGE': 13,
    'NATIVE_WINDOW_LAYER_COUNT': 16, 'NATIVE_WINDOW_IS_VALID': 17, 'NATIVE_WINDOW_DATASPACE': 20,
    'NATIVE_WINDOW_MAX_BUFFER_COUNT': 21,
}
REMOVED = ('kNativeWindowGetWideColorSupportRemoved', 'kNativeWindowGetHdrSupportRemoved')   # 28 / 29, bool*
ANSWERED_BEFORE = ('NATIVE_WINDOW_GET_NEXT_FRAME_ID', 'NATIVE_WINDOW_GET_LAST_DEQUEUE_START',
                   'NATIVE_WINDOW_GET_LAST_QUEUE_DURATION', 'NATIVE_WINDOW_GET_FRAME_TIMESTAMPS',
                   'NATIVE_WINDOW_GET_CONSUMER_USAGE64', 'NATIVE_WINDOW_LOCK')

PRE = r'''
#include <atomic>
#include <cerrno>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <mutex>
#include <unistd.h>
#include <unordered_map>
struct android_native_base_t { int magic; int version; void* reserved[4]; void (*incRef)(void*); void (*decRef)(void*); };
struct ANativeWindow { struct android_native_base_t common; };
struct ANativeWindowBuffer { struct android_native_base_t common; int width, height, stride, format; void* reserved[2]; };
struct ARect { int32_t left, top, right, bottom; };
struct ANativeWindow_Buffer { int32_t width, height, stride, format; void* bits; uint32_t reserved[6]; };
struct AHardwareBuffer;
struct OHNativeWindow;
struct NativeWindowBuffer;
typedef struct NativeWindowBuffer OHNativeWindowBuffer;
constexpr int ANDROID_NATIVE_BUFFER_MAGIC = 0x5f626672;
@@ENUM@@
enum { OH_OP_SET_USAGE = 1, OH_OP_SET_BUFFER_GEOMETRY, OH_OP_SET_FORMAT, OH_OP_SET_TRANSFORM, OH_OP_SET_COLOR_GAMUT,
       OH_OP_GET_BUFFER_GEOMETRY, OH_OP_GET_FORMAT, OH_OP_GET_USAGE, OH_OP_GET_COLOR_GAMUT };
@@CONSTS@@
static int g_alogd = 0;
#define ALOGD(...) (++g_alogd)
#define ALOGI(...) ((void)0)
#define ALOGW(...) ((void)0)
#define ALOGE(...) ((void)0)
static int g_reqRc = 0, g_reqFence = -1;
static OHNativeWindowBuffer* g_reqBuf = nullptr;
extern "C" int32_t OH_NativeWindow_NativeWindowHandleOpt(OHNativeWindow*, int, ...) { return 0; }
extern "C" int32_t NativeWindowDisconnect(OHNativeWindow*) { return 0; }
extern "C" int32_t OH_NativeWindow_GetSurfaceId(OHNativeWindow*, uint64_t* id) { *id = 0; return 0; }
extern "C" int32_t OH_NativeWindow_NativeWindowRequestBuffer(OHNativeWindow*, OHNativeWindowBuffer** b, int* f) {
    if (g_reqRc == 0) { *b = g_reqBuf; *f = g_reqFence; }
    return g_reqRc;
}
// T25: the bridge's CPU lock lives in oh_window_owner.cpp (host_anw_cpu_lock_test.py tests it).  Here it is a refusing
// stub -- what a lock that cannot be served answers -- so LOCK's out-param contract is the one this test pins: the
// out-buffer zeroed, the dirty bounds as given, an error rc.
namespace oh_cpu {
struct Out { int32_t width, height, stride, format; void* bits; };
int opBegin(void*) { return 0; }
void opEnd(void*) {}
void setRequestedFormat(void*, int32_t) {}
void onConnect(void*) {}
void onDisconnect(void*) {}
int lock(const void*, void*, int32_t, Out* o, int32_t*) { if (o) memset(o, 0, sizeof(*o)); return -ENOSYS; }
int unlockAndPost(const void*, void*) { return -ENOSYS; }
int claimEgl(void*) { return 0; }
void releaseEgl(void*) {}
}
// window.h's connect API value the T25 connect / disconnect branches read (AOSP 17: NATIVE_WINDOW_API_EGL = 1)
constexpr int NATIVE_WINDOW_API_EGL = 1;
namespace oh_adapter {
constexpr uint64_t ANDROID_USAGE_HW_TEXTURE = 0x00000100ULL;
constexpr uint64_t ANDROID_USAGE_HW_COMPOSER = 0x00000800ULL;
uint64_t androidToOHUsage(uint64_t u) { return u; }
uint64_t ohToAndroidUsage(uint64_t u) { return u; }
int32_t androidToOHPixelFormat(int32_t f) { return f; }
int32_t androidToOHTransform(int32_t t) { return t; }
int32_t ohToAndroidPixelFormat(int32_t f) { return f; }
}
namespace {
constexpr uint32_t kAdapterAnwMagic = 0x414E5731u;
constexpr uint32_t kAdapterAnwBufMagic = 0x414E4231u;
struct AdapterAnwBuffer { struct ANativeWindowBuffer aosp; OHNativeWindowBuffer* oh; uint32_t magic; };
struct AdapterAnw {
    struct ANativeWindow aosp; OHNativeWindow* oh; uint32_t magic;
    std::atomic<int32_t> nDequeue, nQueue, nCancel;
    std::atomic<bool> abandoned; std::mutex eglLock; bool eglConnected; std::atomic<uint64_t> nextFrameId;
    std::atomic<int64_t> lastDequeueStart; std::atomic<int64_t> lastQueueDuration;
    std::mutex bufCacheLock; std::unordered_map<OHNativeWindowBuffer*, AdapterAnwBuffer*> bufCache;
    std::mutex geomLock; int32_t defaultWidth = 0, defaultHeight = 0, userWidth = 0, userHeight = 0;
};
inline AdapterAnw* as_adapter(struct ANativeWindow* w) {
    auto* a = reinterpret_cast<AdapterAnw*>(w);
    return (a && a->magic == kAdapterAnwMagic) ? a : nullptr;
}
inline AdapterAnw* as_adapter_const(const struct ANativeWindow* w) {
    return as_adapter(const_cast<struct ANativeWindow*>(w));
}
@@REMOVED@@
@@FUNCS@@
}  // namespace
'''

MAIN = r'''
static int g_pass = 0, g_fail = 0;
#define CHECK(c, m) do { if (c) { g_pass++; } else { g_fail++; std::printf("FAIL %s\n", m); } } while (0)
// An out-param between 16 canary bytes on each side: a write of the wrong width, or past the end, shows.
template <class T> struct G {
    unsigned char pre[16]; T v; unsigned char post[16];
    G() { std::memset(this, 0x5a, sizeof *this); std::memset(pre, 0xc3, 16); std::memset(post, 0xc3, 16); }
    bool intact() const { for (int i = 0; i < 16; ++i) if (pre[i] != 0xc3 || post[i] != 0xc3) return false; return true; }
};
static bool isNothing(const G<unsigned char>& b, unsigned char want) { return b.v == want && b.intact(); }
static void noCallback(void*) {}   // a callback argument; never called
#define DEAD reinterpret_cast<AHardwareBuffer*>(0xdead)
static char msg[200];
#define M(...) (std::snprintf(msg, sizeof msg, __VA_ARGS__), msg)

// every out-param op, poisoned and guarded; `answered` = the window is ours and live (the ops answered before keep
// their values); else the early-exit "nothing" for them too
static void allOps(ANativeWindow* w, int want, bool answered, const char* path) {
    {
        G<AHardwareBuffer*> buf; buf.v = DEAD; G<int> fence; fence.v = 12345; G<ARect> crop; G<uint32_t> tr;
        int rc = aanw_perform(w, NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER2, &buf.v, &fence.v, &crop.v, &tr.v);
        CHECK(rc == want, M("%s BUFFER2: rc %d, want %d", path, rc, want));
        CHECK(fence.v == -1 && fence.intact(), M("%s BUFFER2: fence -1 (what hwui's unique_fd would close), canaries", path));
        CHECK(buf.v == nullptr && buf.intact(), M("%s BUFFER2: buffer null", path));
        CHECK(crop.v.left == 0 && crop.v.top == 0 && crop.v.right == 0 && crop.v.bottom == 0 && crop.intact(), M("%s BUFFER2: crop empty", path));
        CHECK(tr.v == 0 && tr.intact(), M("%s BUFFER2: transform 0", path));
    }
    {
        G<AHardwareBuffer*> buf; buf.v = DEAD; G<int> fence; fence.v = 12345; G<float[16]> m;
        int rc = aanw_perform(w, NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER, &buf.v, &fence.v, m.v);
        bool ident = true; for (int i = 0; i < 16; ++i) ident = ident && m.v[i] == ((i % 5 == 0) ? 1.0f : 0.0f);
        CHECK(rc == want && buf.v == nullptr && fence.v == -1 && buf.intact() && fence.intact(), M("%s BUFFER: rc, buffer null, fence -1", path));
        CHECK(ident && m.intact(), M("%s BUFFER: the identity matrix, canaries", path));
    }
    const int i64[] = { NATIVE_WINDOW_GET_REFRESH_CYCLE_DURATION, NATIVE_WINDOW_GET_LAST_DEQUEUE_DURATION };
    for (int op : i64) {
        G<int64_t> v; int rc = aanw_perform(w, op, &v.v);
        CHECK(rc == want && v.v == 0 && v.intact(), M("%s op %d (int64_t*): 0, canaries, rc", path, op));
    }
    {
        G<int64_t> d, i, l;
        int rc = aanw_perform(w, NATIVE_WINDOW_GET_COMPOSITOR_TIMING, &d.v, &i.v, &l.v);
        CHECK(rc == want && d.v == 0 && i.v == 0 && l.v == 0 && d.intact() && i.intact() && l.intact(),
              M("%s COMPOSITOR_TIMING: all three 0 (poisoned 0x5a..), canaries", path));
    }
    const int u64[] = { NATIVE_WINDOW_GET_LAST_REPLACED_FRAME_ID };
    for (int op : u64) {
        G<uint64_t> v; int rc = aanw_perform(w, op, &v.v);
        CHECK(rc == want && v.v == 0 && v.intact(), M("%s op %d (uint64_t*): 0, canaries", path, op));
    }
    {   // bool out-params: through an unsigned char guard, so the stored byte and its neighbours are both seen
        G<unsigned char> b; int rc = aanw_perform(w, NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED, reinterpret_cast<bool*>(&b.v));
        CHECK(rc == want && isNothing(b, 1), M("%s PRODUCER_THROTTLING_ENABLED: true, one byte, canaries", path));
        const int removed[] = { 28, 29 };
        for (int op : removed) {
            G<unsigned char> r; int rc2 = aanw_perform(w, op, reinterpret_cast<bool*>(&r.v));
            CHECK(rc2 == want && isNothing(r, 0), M("%s removed op %d (bool*): false, one byte, canaries", path, op));
        }
    }
    {   // LOCK: (ANativeWindow_Buffer* out, ARect* inOutDirtyBounds)
        G<ANativeWindow_Buffer> b; G<ARect> dirty; dirty.v = ARect{1, 2, 3, 4};
        int rc = aanw_perform(w, NATIVE_WINDOW_LOCK, &b.v, &dirty.v);
        bool zero = b.v.bits == nullptr && b.v.width == 0 && b.v.height == 0 && b.v.stride == 0 && b.v.format == 0;
        CHECK(rc == want && zero && b.intact(), M("%s LOCK: an empty buffer (bits null), canaries", path));
        CHECK(dirty.v.left == 1 && dirty.v.top == 2 && dirty.v.right == 3 && dirty.v.bottom == 4 && dirty.intact(), M("%s LOCK: dirty bounds as given", path));
    }
    {   // the ops aanw_perform answers itself
        G<uint64_t> f, cu; G<int64_t> s, q;
        int r1 = aanw_perform(w, NATIVE_WINDOW_GET_NEXT_FRAME_ID, &f.v);
        int r2 = aanw_perform(w, NATIVE_WINDOW_GET_LAST_DEQUEUE_START, &s.v);
        int r3 = aanw_perform(w, NATIVE_WINDOW_GET_LAST_QUEUE_DURATION, &q.v);
        int r5 = aanw_perform(w, NATIVE_WINDOW_GET_CONSUMER_USAGE64, &cu.v);
        G<int64_t> t[9];
        int r4 = aanw_perform(w, NATIVE_WINDOW_GET_FRAME_TIMESTAMPS, (uint64_t)1, &t[0].v, &t[1].v, &t[2].v, &t[3].v, &t[4].v, &t[5].v, &t[6].v, &t[7].v, &t[8].v);
        bool pend = true; for (auto& x : t) pend = pend && x.v == -2 && x.intact();
        if (answered) {
            CHECK(r1 == 0 && f.v == 7 && r2 == 0 && s.v == 11 && r3 == 0 && q.v == 13, M("%s NEXT_FRAME_ID / LAST_DEQUEUE_START / LAST_QUEUE_DURATION unchanged", path));
            CHECK(r5 == 0 && cu.v == (oh_adapter::ANDROID_USAGE_HW_TEXTURE | oh_adapter::ANDROID_USAGE_HW_COMPOSER) && cu.intact(), M("%s GET_CONSUMER_USAGE64 answered with mapped usage", path));
        } else {
            CHECK(r1 == want && f.v == 0 && r2 == want && s.v == 0 && r3 == want && q.v == 0 && r5 == want && cu.v == 0 && f.intact() && s.intact() && q.intact() && cu.intact(),
                  M("%s NEXT_FRAME_ID / LAST_DEQUEUE_START / LAST_QUEUE_DURATION / CONSUMER_USAGE64: 0, rc %d", path, want));
        }
        CHECK(r4 == (answered ? 0 : want) && pend, M("%s FRAME_TIMESTAMPS: every value PENDING", path));
    }
    {   // ops WITHOUT out-params, with the arguments window.h sends (review r2 SF-2, r3 SF-3 / N-B): nothing read as a
        // pointer -- on the early exits the exit's rc, on the live window 0 or -ENOSYS (what each op answers there)
        auto rcOk = [&](int r) { return answered ? (r == 0 || r == -ENOSYS) : r == want; };
        const int savedDebug = g_alogd;   // the default branch's own DEBUG lines are not the moved ops' gap-list count
        struct { const char* op; int rc; } r[] = {
            { "SET_USAGE64", aanw_perform(w, NATIVE_WINDOW_SET_USAGE64, (uint64_t)0x300) },
            { "SET_USAGE", aanw_perform(w, NATIVE_WINDOW_SET_USAGE, 0x300) },   // deprecated; an older binary's int
            { "SET_BUFFER_COUNT", aanw_perform(w, NATIVE_WINDOW_SET_BUFFER_COUNT, (size_t)3) },
            { "ENABLE_FRAME_TIMESTAMPS", aanw_perform(w, NATIVE_WINDOW_ENABLE_FRAME_TIMESTAMPS, (bool)true) },
            { "SET_PRESENT_MODE", aanw_perform(w, NATIVE_WINDOW_SET_PRESENT_MODE, (int32_t)2) },
            { "SET_AUTO_REFRESH", aanw_perform(w, NATIVE_WINDOW_SET_AUTO_REFRESH, (bool)true) },
            { "SET_DEQUEUE_TIMEOUT", aanw_perform(w, NATIVE_WINDOW_SET_DEQUEUE_TIMEOUT, (int64_t)5) },
            { "SET_FRAME_RATE", aanw_perform(w, NATIVE_WINDOW_SET_FRAME_RATE, (double)60.0f, (int)0, (int)0) },
            { "SET_SCALING_MODE", aanw_perform(w, NATIVE_WINDOW_SET_SCALING_MODE, 1) },
            { "SET_PRODUCER_THROTTLING_ENABLED", aanw_perform(w, NATIVE_WINDOW_SET_PRODUCER_THROTTLING_ENABLED, (bool)true) },
            { "SET_AUTO_PREROTATION", aanw_perform(w, NATIVE_WINDOW_SET_AUTO_PREROTATION, (bool)true) },
            { "SET_SHARED_BUFFER_MODE", aanw_perform(w, NATIVE_WINDOW_SET_SHARED_BUFFER_MODE, (bool)false) },
            { "SET_BUFFERS_TIMESTAMP", aanw_perform(w, NATIVE_WINDOW_SET_BUFFERS_TIMESTAMP, (int64_t)123) },
            { "SET_BUFFERS_STICKY_TRANSFORM", aanw_perform(w, NATIVE_WINDOW_SET_BUFFERS_STICKY_TRANSFORM, 0) },
            { "API_CONNECT_WITH_LISTENER", aanw_perform(w, NATIVE_WINDOW_API_CONNECT_WITH_LISTENER, 1, (bool)false, (bool)false, (bool)false) },
        };
        for (auto& x : r) CHECK(rcOk(x.rc), M("%s no-out op %s (real arguments): rc %d", path, x.op, x.rc));
        // pointer arguments that are inputs: canary objects, untouched afterwards
        G<unsigned char[64]> damage, smpte, cta, hdr10, opts, band, cbdata;
        struct { const char* op; int rc; G<unsigned char[64]>* g; } q[] = {
            { "SET_SURFACE_DAMAGE", aanw_perform(w, NATIVE_WINDOW_SET_SURFACE_DAMAGE, (void*)damage.v, (size_t)2), &damage },
            { "SET_BUFFERS_SMPTE2086_METADATA", aanw_perform(w, NATIVE_WINDOW_SET_BUFFERS_SMPTE2086_METADATA, (const void*)smpte.v), &smpte },
            { "SET_BUFFERS_CTA861_3_METADATA", aanw_perform(w, NATIVE_WINDOW_SET_BUFFERS_CTA861_3_METADATA, (const void*)cta.v), &cta },
            { "SET_BUFFERS_HDR10_PLUS_METADATA", aanw_perform(w, NATIVE_WINDOW_SET_BUFFERS_HDR10_PLUS_METADATA, (size_t)64, (const void*)hdr10.v), &hdr10 },
            { "SET_BUFFERS_ADDITIONAL_OPTIONS", aanw_perform(w, NATIVE_WINDOW_SET_BUFFERS_ADDITIONAL_OPTIONS, (const void*)opts.v, (size_t)1), &opts },
            { "SET_SIDEBAND_STREAM", aanw_perform(w, NATIVE_WINDOW_SET_SIDEBAND_STREAM, (void*)band.v), &band },
            { "API_SET_ON_ACQUIRED_CALLBACK", aanw_perform(w, NATIVE_WINDOW_API_SET_ON_ACQUIRED_CALLBACK, (void*)&noCallback, (void*)cbdata.v), &cbdata },
        };
        for (auto& x : q) {
            bool same = x.g->intact(); for (unsigned char c : x.g->v) same = same && c == 0x5a;
            CHECK(rcOk(x.rc) && same, M("%s no-out op %s (input pointer): rc %d, the caller's object untouched", path, x.op, x.rc));
        }
        g_alogd = savedDebug;
    }
    {   // null out-pointers skipped on every op
        int r = aanw_perform(w, NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER2, nullptr, nullptr, nullptr, nullptr)
              | aanw_perform(w, NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER, nullptr, nullptr, nullptr)
              | aanw_perform(w, NATIVE_WINDOW_GET_COMPOSITOR_TIMING, nullptr, nullptr, nullptr)
              | aanw_perform(w, NATIVE_WINDOW_LOCK, nullptr, nullptr)
              | aanw_perform(w, NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED, nullptr);
        CHECK(r != 0, M("%s null out-pointers skipped (no crash)", path));
    }
}

int main() {
    static AdapterAnw a;
    a.magic = kAdapterAnwMagic; a.oh = nullptr; a.abandoned = false; a.nextFrameId = 7;
    a.lastDequeueStart = 11; a.lastQueueDuration = 13;
    ANativeWindow* w = &a.aosp;
    // (1) the normal path
    int before = g_alogd;
    allOps(w, -ENOSYS, true, "live");
    // the moved ops log the op once per call (the gap list): BUFFER2, BUFFER, 2 x int64, COMPOSITOR, 1 x uint64, THROTTLING, 28, 29
    // and the null-pointer calls of BUFFER2, BUFFER, COMPOSITOR, THROTTLING -> 13; LOCK has its own W line
    CHECK(g_alogd - before == 13, M("live: one DEBUG line per call of a moved op (%d, want 13)", g_alogd - before));
    CHECK(aanw_perform(w, NATIVE_WINDOW_UNLOCK_AND_POST) == -ENOSYS, "live UNLOCK_AND_POST: -ENOSYS");
    CHECK(aanw_perform(w, 1000) == -ENOSYS, "live: an unknown op -ENOSYS");
    // (2) early exits: not ours, abandoned
    static AdapterAnw foreign; foreign.magic = 0x12345678;
    allOps(&foreign.aosp, -EINVAL, false, "foreign");
    a.abandoned = true;
    allOps(w, -ENODEV, false, "abandoned");
    CHECK(aanw_perform(w, 1000) == -ENODEV, "abandoned: an unknown op -ENODEV (nothing read)");
    a.abandoned = false;
    // (3) aanw_query (review r2 SF-1): not ours answers 0 (a null value -EINVAL); ours answers as before
    {
        G<int> v; v.v = 0x5a5a5a5a;
        int rc = aanw_query(&foreign.aosp, NATIVE_WINDOW_WIDTH, &v.v);
        CHECK(rc == -EINVAL && v.v == 0 && v.intact(), "query foreign: -EINVAL, *value 0, canaries");
        CHECK(aanw_query(&foreign.aosp, NATIVE_WINDOW_WIDTH, nullptr) == -EINVAL, "query foreign: a null value -EINVAL");
        CHECK(aanw_query(w, NATIVE_WINDOW_WIDTH, nullptr) == -EINVAL, "query ours: a null value -EINVAL");
        G<int> m; m.v = 0x5a5a5a5a;
        CHECK(aanw_query(w, NATIVE_WINDOW_MIN_UNDEQUEUED_BUFFERS, &m.v) == 0 && m.v == 1 && m.intact(), "query ours: MIN_UNDEQUEUED_BUFFERS 1 (unchanged)");
        G<int> u; u.v = 0x5a5a5a5a;
        CHECK(aanw_query(w, 999, &u.v) == -ENOSYS && u.v == 0 && u.intact(), "query ours: an unknown key -ENOSYS, *value 0 (unchanged)");
    }
    // (4) aanw_dequeueBuffer's exits
    struct Case { const char* name; ANativeWindow* win; bool abandon; int reqRc; bool nullBuf; int want; };
    const Case cases[] = {
        { "dequeue foreign", &foreign.aosp, false, 0, false, -EINVAL },
        { "dequeue abandoned", w, true, 0, false, -ENODEV },
        { "dequeue RequestBuffer refused", w, false, 7, false, -EIO },
        { "dequeue wrap failure", w, false, 0, true, -ENOMEM },
    };
    for (const Case& c : cases) {
        a.abandoned = c.abandon; g_reqRc = c.reqRc; g_reqBuf = c.nullBuf ? nullptr : reinterpret_cast<OHNativeWindowBuffer*>(0x4000);
        int p[2] = {-1, -1}; if (pipe(p) != 0) p[0] = p[1] = -1;
        g_reqFence = p[0];
        G<ANativeWindowBuffer*> ob; ob.v = reinterpret_cast<ANativeWindowBuffer*>(0xdead); G<int> of; of.v = 12345;
        int rc = aanw_dequeueBuffer(c.win, &ob.v, &of.v);
        CHECK(rc == c.want, M("%s: rc %d, want %d", c.name, rc, c.want));
        CHECK(ob.v == nullptr && ob.intact(), M("%s: *outBuf null", c.name));
        CHECK(of.v == -1 && of.intact(), M("%s: *outFenceFd -1", c.name));
        G<ANativeWindowBuffer*> ob2; ob2.v = reinterpret_cast<ANativeWindowBuffer*>(0xdead);
        int rc2 = aanw_dequeueBuffer(c.win, &ob2.v, nullptr);
        CHECK(rc2 == c.want && ob2.v == nullptr, M("%s: a null outFenceFd skipped", c.name));
        if (c.nullBuf) {
            errno = 0; bool closed = fcntl(p[0], F_GETFD) == -1 && errno == EBADF;
            CHECK(closed, M("%s: the fence OH handed over is closed, not leaked", c.name));
        } else if (p[0] >= 0) close(p[0]);
        if (p[1] >= 0) close(p[1]);
    }
    {   // success: the wrapped buffer and OH's fence are handed over
        a.abandoned = false; g_reqRc = 0; g_reqBuf = reinterpret_cast<OHNativeWindowBuffer*>(0x5000); g_reqFence = 77;
        ANativeWindowBuffer* ob = nullptr; int of = -5;
        int rc = aanw_dequeueBuffer(w, &ob, &of);
        CHECK(rc == 0 && ob != nullptr && of == 77, "dequeue success: the wrapped buffer and OH's fence");
        int of2 = -5;
        CHECK(aanw_dequeueBuffer(w, nullptr, &of2) == 0 && of2 == 77, "dequeue success: a null outBuf skipped (review r2 NIT-4)");
    }
    std::printf("passed=%d failed=%d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
'''


def block(text, start):
    m = re.search(start, text, re.M)
    if not m:
        raise SystemExit('not found in source: %s' % start)
    i = text.index('{', m.start())
    depth = 0
    for j in range(i, len(text)):
        depth += {'{': 1, '}': -1}.get(text[j], 0)
        if depth == 0:
            return text[m.start():j + 1] + '\n'
    raise SystemExit('unbalanced: %s' % start)


def build(root):
    src = (root / ANW).read_text()
    funcs = ''.join(block(src, r'^%s' % s) for s in (
        r'inline int64_t anw_now_ns\(', r'AdapterAnwBuffer\* wrap_oh_buffer\(', r'bool anw_write_nothing\(',
        r'int aanw_query\(', r'int aanw_dequeueBuffer\(', r'int aanw_perform\('))
    removed = ''.join(re.findall(r'^constexpr int kNativeWindow\w+Removed = \d+;\n', src, re.M))
    names = sorted(set(re.findall(r'\bNATIVE_WINDOW_[A-Z0-9_]+\b', funcs)))
    unknown = [n for n in names if n not in OPS and n not in QUERY and n not in ('NATIVE_WINDOW_TIMESTAMP_PENDING', 'NATIVE_WINDOW_API_EGL')]
    if unknown:
        raise SystemExit('the cut functions name ops this test has no pinned value for: %s' % unknown)
    enum = 'enum {\n' + ''.join('    %s = %d,\n' % (n, OPS[n][0]) for n in sorted(OPS)) + '};\nconstexpr int64_t NATIVE_WINDOW_TIMESTAMP_PENDING = -2;\n' \
        + 'enum {\n' + ''.join('    %s = %d,\n' % (n, v) for n, v in sorted(QUERY.items())) + '};\n'
    consts = sorted(set(re.findall(r'\b(?:HAL_DATASPACE_\w+|NATIVEBUFFER_COLOR_GAMUT_\w+)\b', funcs)))
    cdefs = ''.join('constexpr int %s = %d;\n' % (c, 0x1000 + i) for i, c in enumerate(consts))
    return PRE.replace('@@ENUM@@', enum).replace('@@CONSTS@@', cdefs).replace('@@REMOVED@@', removed) \
        .replace('@@FUNCS@@', funcs) + MAIN


def static_checks(root):
    fails, n = [], 0
    src = (root / ANW).read_text()
    nothing = block(src, r'^bool anw_write_nothing\(')
    perform = block(src, r'^int aanw_perform\(')
    for op in OUT_OPS + list(REMOVED):
        n += 1
        if not re.search(r'case %s\s*:' % op, nothing):
            fails.append('anw_write_nothing has no case for the out-param op %s' % op)
        n += 1
        if not re.search(r'case %s\s*:' % op, perform):
            fails.append('aanw_perform has no case of its own for the out-param op %s' % op)
    for op in NO_OUT_OPS:   # the converse (review r2 SF-2): an op without out-params has no case there
        n += 1
        if re.search(r'case %s\s*:' % op, nothing):
            fails.append('anw_write_nothing has a case for %s, which has no out-params' % op)
    n += 1   # the early exit (review r2 NIT-2, r3 NIT-2R): the writer runs before va_end, a return after it, and the two
    # answers are -EINVAL and -ENODEV (either order, any spacing; the local's name is not pinned)
    i = perform.find('if (a == nullptr || a->abandoned')
    blk = perform[i:perform.find('int rc = 0;', i)] if i >= 0 else ''
    w_, e_ = blk.find('anw_write_nothing(op, ap)'), blk.find('va_end(ap)')
    r_ = blk.find('return', e_) if e_ >= 0 else -1
    if not (0 <= w_ < e_ < r_) or not re.search(r'-EINVAL\s*:\s*-ENODEV|-ENODEV\s*:\s*-EINVAL', blk):
        fails.append('aanw_perform\'s early exits (not ours / abandoned) do not answer the out-params before their rc')
    wh = AOSP / WINDOW_H
    if wh.exists():
        text = wh.read_text(errors='replace')
        apex = AOSP / WINDOW_H.replace('system/window.h', 'apex/window.h')
        atext = apex.read_text(errors='replace') if apex.exists() else ''
        m = re.search(r'enum \{\s*// clang-format off\s*NATIVE_WINDOW_SET_USAGE.*?\};', text, re.S) \
            or re.search(r'NATIVE_WINDOW_SET_USAGE\s*=.*?NATIVE_WINDOW_API_CONNECT_WITH_LISTENER\s*=\s*\d+', text, re.S)
        perf = m.group(0) if m else ''
        found = {}
        for name, val in re.findall(r'^\s*(NATIVE_WINDOW_\w+)\s*=\s*(\w+)', perf, re.M):
            if not val.isdigit():
                m2 = re.search(r'^\s*%s\s*=\s*(\d+)' % val, atext, re.M)
                val = m2.group(1) if m2 else val
            found[name] = val
        n += 1
        if not found:
            fails.append('could not read the perform op enum of AOSP window.h')
        for name, val in found.items():
            n += 1
            if name not in OPS:
                fails.append('AOSP window.h perform op %s = %s is not classified here (out-params or not)' % (name, val))
            elif not val.isdigit() or int(val) != OPS[name][0]:
                fails.append('pinned %s = %d is not AOSP window.h\'s (%s)' % (name, OPS[name][0], val))
        for name in OPS:
            n += 1
            if name not in found:
                fails.append('pinned op %s is not in AOSP window.h\'s perform enum' % name)
        n += 1
        if not re.search(r'28, removed: NATIVE_WINDOW_GET_WIDE_COLOR_SUPPORT', text) or not re.search(r'29, removed: NATIVE_WINDOW_GET_HDR_SUPPORT', text):
            fails.append('AOSP window.h no longer marks 28 / 29 as the removed wide-colour / HDR ops')
        # the QUERY pins (review r3 N-C): window.h's query enum, its ANATIVEWINDOW_QUERY_* aliases resolved from
        # vndk/window.h (apex/window.h carries only the perform aliases)
        vndk = AOSP / WINDOW_H.replace('system/window.h', 'vndk/window.h')
        vtext = vndk.read_text(errors='replace') if vndk.exists() else ''
        mq = re.search(r'NATIVE_WINDOW_WIDTH\s*=\s*0,.*?NATIVE_WINDOW_MAX_BUFFER_COUNT\s*=\s*\d+', text, re.S)
        qfound = {}
        for name, val in re.findall(r'^\s*(NATIVE_WINDOW_\w+)\s*=\s*(\w+)', mq.group(0) if mq else '', re.M):
            if not val.isdigit():
                m3 = re.search(r'^\s*%s\s*=\s*(\d+)' % val, vtext, re.M)
                val = m3.group(1) if m3 else val
            qfound[name] = val
        n += 1
        if not qfound:
            fails.append('could not read the query enum of AOSP window.h')
        for name, val in sorted(QUERY.items()):
            n += 1
            got = qfound.get(name)
            if got is None or not got.isdigit() or int(got) != val:
                fails.append('pinned query key %s = %d is not AOSP window.h\'s (%s)' % (name, val, got or 'absent'))
    else:
        print('SKIP AOSP window.h pin check: %s absent' % wh)
    return n, fails


_SAN = {}


def sanitize_flags(cxx):
    """-fsanitize=address,undefined (no recovery) when this toolchain compiles, links and runs it; else none."""
    if cxx in _SAN:
        return _SAN[cxx]
    flags = ['-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-fno-omit-frame-pointer']
    ok = False
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / 'a.cpp'
        p.write_text('int main() { return 0; }\n')
        r = subprocess.run([cxx] + flags + [str(p), '-o', str(Path(td) / 'a')], capture_output=True, text=True)
        if r.returncode == 0:
            ok = subprocess.run([str(Path(td) / 'a')], capture_output=True).returncode == 0
    _SAN[cxx] = flags if ok else []
    print('sanitizers: %s' % (' '.join(flags) if ok else 'not available (plain build)'))
    return _SAN[cxx]


def run(root, cxx):
    n_static, sfails = static_checks(root)
    for f in sfails:
        print('FAIL ' + f)
    if cxx is None:
        print('SKIP behaviour: no C++ compiler')
        return n_static - len(sfails), len(sfails), True
    san = sanitize_flags(cxx)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / 't.cpp'
        src.write_text(build(root))
        r = subprocess.run([cxx, '-std=c++17', '-w', '-g'] + san + [str(src), '-o', str(Path(td) / 't')], capture_output=True, text=True)
        if r.returncode != 0:
            print('BUILD FAILED\n' + r.stderr[-3000:])
            return n_static - len(sfails), len(sfails) + 1, False
        env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=0:exitcode=23', UBSAN_OPTIONS='print_stacktrace=1')
        r = subprocess.run([str(Path(td) / 't')], capture_output=True, text=True, timeout=120, env=env)
    print(r.stdout.rstrip())
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    p, f = (int(m.group(1)), int(m.group(2))) if m else (0, 1)
    if r.returncode not in (0, 1):
        f += 1
        print('behaviour binary rc=%d %s' % (r.returncode, r.stderr.strip().split('\n')[0][:160] if r.stderr.strip() else ''))
    return n_static - len(sfails) + p, len(sfails) + f, False


MUTATIONS = [
    # values / order / rc
    ('BUFFER2: the fence not written (the westlake f46ae1b bug)', ANW,
     '            if (fence != nullptr) *fence = -1;\n            if (crop != nullptr) *crop = ARect{0, 0, 0, 0};',
     '            if (crop != nullptr) *crop = ARect{0, 0, 0, 0};'),
    ('BUFFER2: the buffer not written', ANW,
     '            if (buffer != nullptr) *buffer = nullptr;\n            if (fence != nullptr) *fence = -1;\n            if (crop',
     '            if (fence != nullptr) *fence = -1;\n            if (crop'),
    ('BUFFER2: the crop not written', ANW, '            if (crop != nullptr) *crop = ARect{0, 0, 0, 0};\n', ''),
    ('BUFFER2: buffer / fence va_arg order swapped', ANW,
     '            AHardwareBuffer** buffer = va_arg(ap, AHardwareBuffer**);\n            int* fence = va_arg(ap, int*);\n            ARect* crop',
     '            int* fence = va_arg(ap, int*);\n            AHardwareBuffer** buffer = va_arg(ap, AHardwareBuffer**);\n            ARect* crop'),
    ('moved ops reported supported (rc 0)', ANW,
     '            anw_write_nothing(op, ap);\n            rc = -ENOSYS;', '            anw_write_nothing(op, ap);\n            rc = 0;'),
    ('BUFFER2: no case in perform (falls to the default branch)', ANW,
     '        case NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER2:\n        case NATIVE_WINDOW_GET_REFRESH_CYCLE_DURATION:\n        case NATIVE_WINDOW_GET_LAST_DEQUEUE_DURATION:\n        case NATIVE_WINDOW_GET_COMPOSITOR_TIMING:\n        case NATIVE_WINDOW_GET_LAST_REPLACED_FRAME_ID:',
     '        case NATIVE_WINDOW_GET_REFRESH_CYCLE_DURATION:\n        case NATIVE_WINDOW_GET_LAST_DEQUEUE_DURATION:\n        case NATIVE_WINDOW_GET_COMPOSITOR_TIMING:\n        case NATIVE_WINDOW_GET_LAST_REPLACED_FRAME_ID:'),
    ('BUFFER: the matrix zeroed instead of the identity (review N2)', ANW,
     'matrix[i] = (i % 5 == 0) ? 1.0f : 0.0f;', 'matrix[i] = 0.0f;'),
    ('BUFFER: the fence not written', ANW,
     '            if (fence != nullptr) *fence = -1;\n            if (matrix', '            if (matrix'),
    ('COMPOSITOR_TIMING: one out-param left', ANW, '            for (int i = 0; i < 3; ++i) {', '            for (int i = 0; i < 2; ++i) {'),
    ('int64 ops: not written', ANW,
     '            int64_t* out = va_arg(ap, int64_t*);\n            if (out != nullptr) *out = 0;\n            return true;',
     '            int64_t* out = va_arg(ap, int64_t*);\n            (void) out;\n            return true;'),
    ('uint64 ops: not written', ANW,
     '            uint64_t* out = va_arg(ap, uint64_t*);\n            if (out != nullptr) *out = 0;\n            return true;',
     '            uint64_t* out = va_arg(ap, uint64_t*);\n            (void) out;\n            return true;'),
    ('THROTTLING: written false', ANW, '            if (out != nullptr) *out = true;', '            if (out != nullptr) *out = false;'),
    ('removed 28 / 29: no case in perform', ANW,
     '        case kNativeWindowGetWideColorSupportRemoved:\n        case kNativeWindowGetHdrSupportRemoved:\n            ALOGD(',
     '            ALOGD('),
    # anchored on anw_write_nothing's LOCK case (its ARect* is discarded): since 16a89207 (T25) aanw_perform's own
    # software-lock case zeroes the out-buffer with the same line, so the line alone matched twice (BADPAT, T194)
    ('LOCK: the out-buffer not zeroed', ANW,
     '            (void) va_arg(ap, ARect*);\n            if (out != nullptr) memset(out, 0, sizeof(*out));\n',
     '            (void) va_arg(ap, ARect*);\n'),
    ('a null out-pointer dereferenced (BUFFER2 fence)', ANW, '            if (fence != nullptr) *fence = -1;\n            if (crop', '            *fence = -1;\n            if (crop'),
    ('moved ops: the DEBUG gap-list line dropped (review N1)', ANW,
     '            ALOGD("perform unsupported op=%{public}d (out-params answered \'nothing\') anw=%{public}p",\n                  op, (void*)a);\n', ''),
    # widths (review S1)
    ('width: THROTTLING written through an int*', ANW,
     '            bool* out = va_arg(ap, bool*);\n            if (out != nullptr) *out = true;',
     '            int* out = va_arg(ap, int*);\n            if (out != nullptr) *out = 1;'),
    ('width: removed 28 / 29 written through an int*', ANW,
     '            bool* out = va_arg(ap, bool*);\n            if (out != nullptr) *out = false;',
     '            int* out = va_arg(ap, int*);\n            if (out != nullptr) *out = 0;'),
    ('width: COMPOSITOR_TIMING written as int32', ANW,
     '                int64_t* out = va_arg(ap, int64_t*);\n                if (out != nullptr) *out = 0;\n            }\n            return true;',
     '                int64_t* out = va_arg(ap, int64_t*);\n                if (out != nullptr) *reinterpret_cast<int32_t*>(out) = 0;\n            }\n            return true;'),
    ('width: BUFFER2 transform written as uint64', ANW,
     '            if (transform != nullptr) *transform = 0;', '            if (transform != nullptr) *reinterpret_cast<uint64_t*>(transform) = 0;'),
    # early exits (review B1)
    ('early exits: the out-params not answered (the review B1 hole)', ANW,
     '        anw_write_nothing(op, ap);\n        va_end(ap);\n        return early;', '        va_end(ap);\n        return early;'),
    ('early exits: -ENODEV and -EINVAL swapped', ANW,
     '(a == nullptr) ? -EINVAL : -ENODEV;', '(a == nullptr) ? -ENODEV : -EINVAL;'),
    # review r2
    ('r2 C1: a case for SET_BUFFER_COUNT in anw_write_nothing reading an int*', ANW,
     '        case NATIVE_WINDOW_LOCK: {\n            // (ANativeWindow_Buffer* out',
     '        case NATIVE_WINDOW_SET_BUFFER_COUNT: {\n            int* o = va_arg(ap, int*);\n            if (o != nullptr) *o = 0;\n            return true;\n        }\n        case NATIVE_WINDOW_LOCK: {\n            // (ANativeWindow_Buffer* out'),
    ('r2 SF-1: query on a foreign window leaves *value', ANW,
     '    if (!a) {\n        if (value != nullptr) *value = 0;\n        return -EINVAL;\n    }', '    if (!a) {\n        return -EINVAL;\n    }'),
    ('r2 SF-1: query writes through a null value', ANW,
     '    if (!a) {\n        if (value != nullptr) *value = 0;', '    if (!a) {\n        *value = 0;'),
    ('r2 NIT-4: dequeue success writes through a null outBuf', ANW,
     '    if (outBuf != nullptr) *outBuf = &wb->aosp;', '    *outBuf = &wb->aosp;'),
    # review r3
    ('r3 B: a live case for SET_AUTO_REFRESH reading an int* (SF-3)', ANW,
     '        case NATIVE_WINDOW_SET_BUFFER_COUNT: {',
     '        case NATIVE_WINDOW_SET_AUTO_REFRESH: {\n            int* o = va_arg(ap, int*);\n            if (o) *o = 0;\n            rc = 0;\n            break;\n        }\n        case NATIVE_WINDOW_SET_BUFFER_COUNT: {'),
    ('r3: a live case for SET_USAGE64 reading a uint64_t* (N-B: the real argument)', ANW,
     '        case NATIVE_WINDOW_SET_BUFFER_COUNT: {',
     '        case NATIVE_WINDOW_SET_USAGE64: {\n            uint64_t* o = va_arg(ap, uint64_t*);\n            if (o) *o = 0;\n            rc = 0;\n            break;\n        }\n        case NATIVE_WINDOW_SET_BUFFER_COUNT: {'),
    ('r3: the live SET_SURFACE_DAMAGE writes into the caller\'s rects (input pointer)', ANW,
     '            (void) va_arg(ap, void*);\n            (void) va_arg(ap, size_t);',
     '            { unsigned char* d = static_cast<unsigned char*>(va_arg(ap, void*)); if (d) d[0] = 0; }\n            (void) va_arg(ap, size_t);'),
    ('r3 NIT-2R: the early exit writes after va_end (static order check)', ANW,
     '        anw_write_nothing(op, ap);\n        va_end(ap);', '        va_end(ap);\n        anw_write_nothing(op, ap);'),
    ('r3 NIT-2R: the early exit loses -EINVAL (both answers -ENODEV)', ANW,
     '(a == nullptr) ? -EINVAL : -ENODEV;', '(a == nullptr) ? -ENODEV : -ENODEV;'),
    # dequeueBuffer (review S2)
    ('dequeue: not ours returns without writing', ANW, '    if (!a) return fail(-EINVAL);', '    if (!a) return -EINVAL;'),
    ('dequeue: abandoned returns without writing', ANW,
     # the line alone (16a89207 put the T25 CPU-lock check between it and the Frame-timeline comment, T194)
     '    if (a->abandoned.load(std::memory_order_acquire)) return fail(-ENODEV);\n',
     '    if (a->abandoned.load(std::memory_order_acquire)) return -ENODEV;\n'),
    ('dequeue: -EIO returns without writing', ANW, '        return fail(-EIO);', '        return -EIO;'),
    ('dequeue: -ENOMEM returns without writing', ANW, '        return fail(-ENOMEM);', '        return -ENOMEM;'),
    ('dequeue: -ENOMEM leaks the fence', ANW, '        if (fence >= 0) close(fence);\n', ''),
    ('dequeue: the fence not written on an error', ANW,
     '        if (outFenceFd != nullptr) *outFenceFd = -1;\n        return err;', '        return err;'),
    ('dequeue: a null outFenceFd dereferenced', ANW,
     '        if (outFenceFd != nullptr) *outFenceFd = -1;\n        return err;', '        *outFenceFd = -1;\n        return err;'),
]

# pinned-table mutations (review r3 N-C): a wrong pin must fail the AOSP cross-check
TABLE_MUTATIONS = [
    ('r3 N-C: QUERY pin BUFFER_AGE wrong (an ANATIVEWINDOW_QUERY_* alias)', 'NATIVE_WINDOW_BUFFER_AGE', 12),
    ('r3 N-C: QUERY pin WIDTH wrong (a literal)', 'NATIVE_WINDOW_WIDTH', 1),
]
# behaviour-identical edits that must NOT fail (review r3 NIT-2R: no false alarm on respacing / renaming)
IDENTICAL_EDITS = [
    ('r3 NIT-2R: the early ternary respaced', ANW, '(a == nullptr) ? -EINVAL : -ENODEV;', '(a == nullptr) ? -EINVAL  :  -ENODEV;'),
    ('r3 NIT-2R: the early ternary swapped', ANW, '(a == nullptr) ? -EINVAL : -ENODEV;', '(a != nullptr) ? -ENODEV : -EINVAL;'),
    ('r3 NIT-2R: the early local renamed', ANW, '        const int early = (a == nullptr) ? -EINVAL : -ENODEV;\n        anw_write_nothing(op, ap);\n        va_end(ap);\n        return early;',
     '        const int rcEarly = (a == nullptr) ? -EINVAL : -ENODEV;\n        anw_write_nothing(op, ap);\n        va_end(ap);\n        return rcEarly;'),
]


def mutate_run(cxx, rel, a, b):
    """-> (failed checks, first failure line, applied) for one source edit on a copy."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, td / rel)
        src = (td / rel).read_text()
        if src.count(a) != 1:
            return 0, 'BADPAT (%d)' % src.count(a), False
        (td / rel).write_text(src.replace(a, b))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                _, f2, _ = run(td, cxx)
            except SystemExit as e:
                f2 = 1
                print('setup: %s' % e)
        first = next((l for l in buf.getvalue().split('\n') if l.startswith('FAIL') or l.startswith('BUILD')
                      or l.startswith('behaviour')), '')
    return f2, first, True


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor in the file mutate_run copies
        for name, rel, a, b in MUTATIONS + IDENTICAL_EDITS:
            mutanchors.check(name, (ROOT / rel).read_text(), a)
        for name, key, val in TABLE_MUTATIONS:
            mutanchors.require(name, key in QUERY, 'QUERY[%r]' % key)
        mutanchors.done(len(MUTATIONS) + len(IDENTICAL_EDITS) + len(TABLE_MUTATIONS))
    cxx = shutil.which('clang++') or shutil.which('g++')
    if '--require-cxx' in sys.argv and cxx is None:
        print('no C++ compiler (--require-cxx)')
        return 3
    passed, failed, skipped = run(ROOT, cxx)
    print('passed=%d failed=%d' % (passed, failed))
    rc = 1 if failed else 0
    if '--selftest-mutations' in sys.argv and not skipped:
        survived, rows = 0, []
        for name, rel, a, b in MUTATIONS:
            f2, first, applied = mutate_run(cxx, rel, a, b)
            killed = applied and f2 > 0
            survived += 0 if killed else 1
            rows.append({'name': name, 'kind': 'source', 'status': 'KILLED' if killed else ('BADPAT' if not applied else 'SURVIVED'), 'first': first})
            print('MUTATION %s %s%s' % ('KILLED  ' if killed else ('BADPAT  ' if not applied else 'SURVIVED'), name, ('  <- ' + first[:110]) if first else ''))
        for name, key, val in TABLE_MUTATIONS:
            old = QUERY[key]
            QUERY[key] = val
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    _, f2, _ = run(ROOT, cxx)
            finally:
                QUERY[key] = old
            first = next((l for l in buf.getvalue().split('\n') if l.startswith('FAIL')), '')
            survived += 0 if f2 else 1
            rows.append({'name': name, 'kind': 'table', 'status': 'KILLED' if f2 else 'SURVIVED', 'first': first})
            print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + first[:110]) if f2 else ''))
        false_alarms = 0
        for name, rel, a, b in IDENTICAL_EDITS:
            f2, first, applied = mutate_run(cxx, rel, a, b)
            ok = applied and f2 == 0
            false_alarms += 0 if ok else 1
            rows.append({'name': name, 'kind': 'identical-edit', 'status': 'PASSES' if ok else ('BADPAT' if not applied else 'FALSE-ALARM'), 'first': first})
            print('IDENTICAL %s %s%s' % ('PASSES  ' if ok else 'FAILED  ', name, ('  <- ' + first[:110]) if not ok else ''))
        n_mut = len(MUTATIONS) + len(TABLE_MUTATIONS)
        print('mutations: %d of %d survived; identical edits: %d of %d false alarms' % (survived, n_mut, false_alarms, len(IDENTICAL_EDITS)))
        if '--json' in sys.argv:
            import json
            with open(sys.argv[sys.argv.index('--json') + 1], 'w') as f:
                json.dump({'baseline': {'passed': passed, 'failed': failed, 'total': passed + failed}, 'mutations': rows}, f, indent=1)
        rc = rc or (1 if survived or false_alarms else 0)
    return rc


if __name__ == '__main__':
    sys.exit(main())
