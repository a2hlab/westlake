#!/usr/bin/env python3
"""Host test: RC-76 -- NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS (ANativeWindow_setBuffersGeometry)
in oh_anativewindow_bridge.cpp, user-vs-default dimension semantics, T25 CPU-lock safety, and
query(WIDTH/HEIGHT vs DEFAULT_WIDTH/DEFAULT_HEIGHT).

What is compiled for real, cut directly from src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp:
  - The AdapterAnw struct, live-shim registry, and refcount hooks (kAdapterAnwMagic .. anw_base_decRef)
  - anw_write_nothing, aanw_query, aanw_perform
  - oh_anw_set_buffers_dimensions, oh_anw_wrap, oh_anw_destroy, oh_anw_mark_abandoned

Built with -std=c++17 -Wall -Wextra -Wno-unused-parameter -pthread and
-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer when the toolchain supports it.

Coverage:
  (1) Default -> user override: SET_BUFFERS_DIMENSIONS(2400, 1080) -> SET_BUFFERS_USER_DIMENSIONS(1600, 720)
      forwards 1600x720 to OH; query(WIDTH/HEIGHT) returns 1600x720; query(DEFAULT_WIDTH/DEFAULT_HEIGHT)
      returns 2400x1080.
  (2) Reset (0, 0) (eglDestroySurface): SET_BUFFERS_USER_DIMENSIONS(0, 0) restores 2400x1080 on OH (NEVER
      sends 0x0 to OH_OP_SET_BUFFER_GEOMETRY); query(WIDTH/HEIGHT) returns 2400x1080.
  (3) Window resize while user override is active: SET_BUFFERS_DIMENSIONS(2340, 1080) keeps OH at 1600x720,
      updates DEFAULT_WIDTH/DEFAULT_HEIGHT to 2340x1080, and a subsequent USER_DIMENSIONS(0, 0) restores
      2340x1080; later SET_BUFFERS_DIMENSIONS forwards to OH again once user override is cleared.
  (4) Pre-existing OH geometry snapshot: USER_DIMENSIONS(1600, 720) called before any SET_BUFFERS_DIMENSIONS
      snapshots OH_OP_GET_BUFFER_GEOMETRY (asymmetric 1080x2400 catches reversed height/width arg order),
      sets OH to 1600x720, preserves 1080x2400 across chained user overrides (8x8 probe -> 1280x720), and
      restores 1080x2400 on (0, 0).
  (5) Fresh window with 0x0 OH geometry: USER_DIMENSIONS(0, 0) never calls OH_OP_SET_BUFFER_GEOMETRY(0, 0);
      chained USER_DIMENSIONS(8, 8) -> (1600, 720) never snapshots the earlier 8x8 user override as default.
  (6) Validation errors: (-1, 720), (1600, -1), (-5, -5), (INT32_MIN, 720), (1600, 0), (0, 720) all return
      -EINVAL and leave OH geometry and tracked state untouched.
  (7) Legacy SET_BUFFERS_GEOMETRY(w, h, fmt): applies user override + format, (0, 0, fmt) restores default
      (never 0x0) while still applying format > 0, (0, 0, 0) skips format, invalid dims return -EINVAL without
      touching geometry or format, and OH format errors propagate.
  (8) T25 CPU-lock safety: SET_BUFFERS_USER_DIMENSIONS (override & reset), SET_BUFFERS_DIMENSIONS, and
      SET_BUFFERS_GEOMETRY all return -EBUSY while CPU buffer is locked and leave OH & tracked state untouched;
      opBegin/opEnd calls stay balanced across success, -EINVAL, and OH error paths.
  (9) Abandoned & foreign/null windows: null/non-adapter returns -EINVAL; abandoned window returns -ENODEV
      without touching OH.
 (10) OH error propagation: when OH_OP_SET_BUFFER_GEOMETRY fails, tracked userWidth/userHeight and
      defaultWidth/defaultHeight are not corrupted (for override, reset, dimensions, and geometry).
 (11) Multithreaded stress under ASan/UBSan: concurrent DIMENSIONS, USER_DIMENSIONS, GEOMETRY, and queries
      complete cleanly with zero deadlocks and zero 0x0 writes to OH.
 (12) Static checks: geomLock placement-new in oh_anw_wrap and destructor in oh_anw_destroy;
      NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS present in producerOp and absent from the no-op group.

--selftest-mutations [--json OUT] applies source mutations to oh_anativewindow_bridge.cpp; every mutant
must fail at least one check.  Supports NH_MUT_ANCHORS_ONLY=1 (T194).
Run: python3 tool/tests/host_anw_user_dimensions_test.py [--selftest-mutations] [--require-cxx] [--json OUT]
"""
import contextlib
import io
import json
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
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
ANW = 'src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp'

PRE = r'''
#include <atomic>
#include <cerrno>
#include <climits>
#include <cstdarg>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <mutex>
#include <new>
#include <thread>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

struct android_native_base_t {
    int magic;
    int version;
    void* reserved[4];
    void (*incRef)(struct android_native_base_t*);
    void (*decRef)(struct android_native_base_t*);
};
struct ANativeWindowBuffer {
    struct android_native_base_t common;
    int width, height, stride, format;
    void* reserved[2];
};
struct ANativeWindow {
    struct android_native_base_t common;
    const uint32_t flags;
    const int minSwapInterval;
    const int maxSwapInterval;
    const float xdpi;
    const float ydpi;
    intptr_t oem[4];
    int (*setSwapInterval)(struct ANativeWindow*, int);
    int (*dequeueBuffer_DEPRECATED)(struct ANativeWindow*, struct ANativeWindowBuffer**);
    int (*lockBuffer_DEPRECATED)(struct ANativeWindow*, struct ANativeWindowBuffer*);
    int (*queueBuffer_DEPRECATED)(struct ANativeWindow*, struct ANativeWindowBuffer*);
    int (*query)(const struct ANativeWindow*, int, int*);
    int (*perform)(struct ANativeWindow*, int, ...);
    int (*cancelBuffer_DEPRECATED)(struct ANativeWindow*, struct ANativeWindowBuffer*);
    int (*dequeueBuffer)(struct ANativeWindow*, struct ANativeWindowBuffer**, int*);
    int (*queueBuffer)(struct ANativeWindow*, struct ANativeWindowBuffer*, int);
    int (*cancelBuffer)(struct ANativeWindow*, struct ANativeWindowBuffer*, int);
};
struct ARect { int32_t left, top, right, bottom; };
struct ANativeWindow_Buffer { int32_t width, height, stride, format; void* bits; uint32_t reserved[6]; };
struct AHardwareBuffer;
struct NativeWindowBuffer;
typedef struct NativeWindowBuffer OHNativeWindowBuffer;

constexpr int ANDROID_NATIVE_WINDOW_MAGIC = 0x5f776e64;
constexpr int ANDROID_NATIVE_BUFFER_MAGIC = 0x5f626672;
constexpr int NATIVE_WINDOW_API_EGL = 1;
constexpr int64_t NATIVE_WINDOW_TIMESTAMP_PENDING = -2;

// AOSP 17 system/window.h perform ops
enum {
    NATIVE_WINDOW_SET_USAGE = 0,
    NATIVE_WINDOW_CONNECT = 1,
    NATIVE_WINDOW_DISCONNECT = 2,
    NATIVE_WINDOW_SET_CROP = 3,
    NATIVE_WINDOW_SET_BUFFER_COUNT = 4,
    NATIVE_WINDOW_SET_BUFFERS_GEOMETRY = 5,
    NATIVE_WINDOW_SET_BUFFERS_TRANSFORM = 6,
    NATIVE_WINDOW_SET_BUFFERS_TIMESTAMP = 7,
    NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS = 8,
    NATIVE_WINDOW_SET_BUFFERS_FORMAT = 9,
    NATIVE_WINDOW_SET_SCALING_MODE = 10,
    NATIVE_WINDOW_LOCK = 11,
    NATIVE_WINDOW_UNLOCK_AND_POST = 12,
    NATIVE_WINDOW_API_CONNECT = 13,
    NATIVE_WINDOW_API_DISCONNECT = 14,
    NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS = 15,
    NATIVE_WINDOW_SET_POST_TRANSFORM_CROP = 16,
    NATIVE_WINDOW_SET_BUFFERS_STICKY_TRANSFORM = 17,
    NATIVE_WINDOW_SET_BUFFERS_DATASPACE = 19,
    NATIVE_WINDOW_SET_SURFACE_DAMAGE = 20,
    NATIVE_WINDOW_GET_REFRESH_CYCLE_DURATION = 23,
    NATIVE_WINDOW_GET_NEXT_FRAME_ID = 24,
    NATIVE_WINDOW_GET_COMPOSITOR_TIMING = 26,
    NATIVE_WINDOW_GET_FRAME_TIMESTAMPS = 27,
    NATIVE_WINDOW_GET_CONSUMER_USAGE64 = 31,
    NATIVE_WINDOW_GET_LAST_DEQUEUE_START = 36,
    NATIVE_WINDOW_GET_LAST_DEQUEUE_DURATION = 38,
    NATIVE_WINDOW_GET_LAST_QUEUE_DURATION = 39,
    NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER = 46,
    NATIVE_WINDOW_SET_FRAME_TIMELINE_INFO = 48,
    NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER2 = 49,
    NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED = 52,
    NATIVE_WINDOW_GET_LAST_REPLACED_FRAME_ID = 54,
};

// AOSP 17 system/window.h query keys
enum {
    NATIVE_WINDOW_WIDTH = 0,
    NATIVE_WINDOW_HEIGHT = 1,
    NATIVE_WINDOW_FORMAT = 2,
    NATIVE_WINDOW_MIN_UNDEQUEUED_BUFFERS = 3,
    NATIVE_WINDOW_QUEUES_TO_WINDOW_COMPOSER = 4,
    NATIVE_WINDOW_CONCRETE_TYPE = 5,
    NATIVE_WINDOW_DEFAULT_WIDTH = 6,
    NATIVE_WINDOW_DEFAULT_HEIGHT = 7,
    NATIVE_WINDOW_TRANSFORM_HINT = 8,
    NATIVE_WINDOW_BUFFER_AGE = 13,
    NATIVE_WINDOW_LAYER_COUNT = 16,
    NATIVE_WINDOW_IS_VALID = 17,
    NATIVE_WINDOW_DATASPACE = 20,
    NATIVE_WINDOW_MAX_BUFFER_COUNT = 21,
};

// OH NativeWindowOperation codes (matching oh_anativewindow_bridge.cpp)
enum {
    OH_OP_SET_BUFFER_GEOMETRY = 0,
    OH_OP_GET_BUFFER_GEOMETRY = 1,
    OH_OP_GET_FORMAT          = 2,
    OH_OP_SET_FORMAT          = 3,
    OH_OP_GET_USAGE           = 4,
    OH_OP_SET_USAGE           = 5,
    OH_OP_SET_STRIDE          = 6,
    OH_OP_GET_STRIDE          = 7,
    OH_OP_SET_SWAP_INTERVAL   = 8,
    OH_OP_GET_SWAP_INTERVAL   = 9,
    OH_OP_SET_TIMEOUT         = 10,
    OH_OP_GET_TIMEOUT         = 11,
    OH_OP_SET_COLOR_GAMUT     = 12,
    OH_OP_GET_COLOR_GAMUT     = 13,
    OH_OP_SET_TRANSFORM       = 14,
    OH_OP_GET_TRANSFORM       = 15,
};

@@CONSTS@@

#define ALOGD(...) ((void)0)
#define ALOGI(...) ((void)0)
#define ALOGW(...) ((void)0)
#define ALOGE(...) ((void)0)

// Fake OHNativeWindow backing store with thread-safe call history & fault injection.
struct OHNativeWindow {
    std::mutex m;
    int32_t curW = 0;
    int32_t curH = 0;
    int32_t curOhFormat = 12;
    int32_t failSetGeomRc = 0;
    int32_t failGetGeomRc = 0;
    int32_t failSetFmtRc = 0;
    int32_t getGeomCalls = 0;
    bool everSawZeroGeom = false;
    std::vector<std::pair<int32_t, int32_t>> setGeomHistory;
    std::vector<int32_t> setFmtHistory;

    void reset(int32_t w = 0, int32_t h = 0) {
        std::lock_guard<std::mutex> lk(m);
        curW = w;
        curH = h;
        curOhFormat = 12;
        failSetGeomRc = 0;
        failGetGeomRc = 0;
        failSetFmtRc = 0;
        getGeomCalls = 0;
        everSawZeroGeom = false;
        setGeomHistory.clear();
        setFmtHistory.clear();
    }
};

extern "C" int32_t OH_NativeWindow_NativeWindowHandleOpt(OHNativeWindow* win, int code, ...) {
    if (!win) return -EINVAL;
    va_list ap;
    va_start(ap, code);
    int32_t rc = 0;
    std::lock_guard<std::mutex> lk(win->m);
    switch (code) {
        case OH_OP_SET_BUFFER_GEOMETRY: {
            int32_t w = va_arg(ap, int32_t);
            int32_t h = va_arg(ap, int32_t);
            win->setGeomHistory.emplace_back(w, h);
            if (w == 0 && h == 0) win->everSawZeroGeom = true;
            if (win->failSetGeomRc != 0) {
                rc = win->failSetGeomRc;
            } else {
                win->curW = w;
                win->curH = h;
                rc = 0;
            }
            break;
        }
        case OH_OP_GET_BUFFER_GEOMETRY: {
            // OH order is (&height, &width) -- reverse of SET!
            int32_t* outH = va_arg(ap, int32_t*);
            int32_t* outW = va_arg(ap, int32_t*);
            win->getGeomCalls++;
            if (win->failGetGeomRc != 0) {
                rc = win->failGetGeomRc;
            } else {
                if (outH) *outH = win->curH;
                if (outW) *outW = win->curW;
                rc = 0;
            }
            break;
        }
        case OH_OP_SET_FORMAT: {
            int32_t fmt = va_arg(ap, int32_t);
            win->setFmtHistory.push_back(fmt);
            if (win->failSetFmtRc != 0) {
                rc = win->failSetFmtRc;
            } else {
                win->curOhFormat = fmt;
                rc = 0;
            }
            break;
        }
        case OH_OP_GET_FORMAT: {
            int32_t* outFmt = va_arg(ap, int32_t*);
            if (outFmt) *outFmt = win->curOhFormat;
            rc = 0;
            break;
        }
        default:
            rc = 0;
            break;
    }
    va_end(ap);
    return rc;
}

extern "C" int32_t NativeWindowDisconnect(OHNativeWindow*) { return 0; }
extern "C" int32_t OH_NativeWindow_NativeObjectUnreference(void*) { return 0; }
extern "C" int32_t OH_NativeWindow_GetSurfaceId(OHNativeWindow*, uint64_t* id) {
    if (id) *id = 0x1001;
    return 0;
}

// Fake T25 CPU-lock owner module
static std::atomic<bool> g_cpuLocked{false};
static std::atomic<int> g_opBeginCalls{0};
static std::atomic<int> g_opEndCalls{0};
static std::atomic<int> g_setReqFmtCalls{0};
static std::atomic<int32_t> g_lastReqFmt{0};

namespace oh_cpu {
struct Out { int32_t width, height, stride, format; void* bits; };
void attach(void*) {}
void detach(const void*, void*) {}
int opBegin(void*) {
    if (g_cpuLocked.load(std::memory_order_acquire)) return -EBUSY;
    g_opBeginCalls.fetch_add(1, std::memory_order_relaxed);
    return 0;
}
void opEnd(void*) {
    g_opEndCalls.fetch_add(1, std::memory_order_relaxed);
}
void setRequestedFormat(void*, int32_t fmt) {
    g_setReqFmtCalls.fetch_add(1, std::memory_order_relaxed);
    g_lastReqFmt.store(fmt, std::memory_order_relaxed);
}
void onConnect(void*) {}
void onDisconnect(void*) {}
int lock(const void*, void*, int32_t, Out* o, int32_t*) {
    if (o) std::memset(o, 0, sizeof(*o));
    return -ENOSYS;
}
int unlockAndPost(const void*, void*) { return -ENOSYS; }
int claimEgl(void*) { return 0; }
void releaseEgl(void*) {}
}  // namespace oh_cpu

namespace oh_adapter {
uint64_t androidToOHUsage(uint64_t u) { return u; }
int32_t androidToOHPixelFormat(int32_t f) {
    // Match real OH mapping for RGBA_8888 (1 -> 12) and BGRA_8888 (5 -> 20)
    if (f == 1) return 12;
    if (f == 5) return 20;
    return f + 100;
}
int32_t androidToOHTransform(int32_t t) { return t; }
int32_t ohToAndroidPixelFormat(int32_t f) {
    if (f == 12) return 1;
    if (f == 20) return 5;
    return f;
}
}  // namespace oh_adapter

extern "C" void oh_anw_destroy(struct ANativeWindow* aosp);
extern "C" int oh_anw_slot0_probe(unsigned, unsigned, unsigned, unsigned) { return 0; }
extern "C" int oh_anw_slot1_probe(unsigned, unsigned, unsigned, unsigned) { return 0; }
extern "C" int oh_anw_slot3_probe(unsigned, unsigned, unsigned, unsigned) { return 0; }

namespace {
@@META@@
static int aanw_setSwapInterval(struct ANativeWindow*, int) { return 0; }
static int aanw_dequeueBuffer(struct ANativeWindow*, struct ANativeWindowBuffer**, int*) { return -ENOSYS; }
static int aanw_queueBuffer(struct ANativeWindow*, struct ANativeWindowBuffer*, int) { return -ENOSYS; }
static int aanw_cancelBuffer(struct ANativeWindow*, struct ANativeWindowBuffer*, int) { return -ENOSYS; }
static int aanw_dequeueBuffer_DEPRECATED(struct ANativeWindow*, struct ANativeWindowBuffer**) { return -ENOSYS; }
static int aanw_lockBuffer_DEPRECATED(struct ANativeWindow*, struct ANativeWindowBuffer*) { return 0; }
static int aanw_queueBuffer_DEPRECATED(struct ANativeWindow*, struct ANativeWindowBuffer*) { return -ENOSYS; }
static int aanw_cancelBuffer_DEPRECATED(struct ANativeWindow*, struct ANativeWindowBuffer*) { return -ENOSYS; }
@@ANON_FUNCS@@
}  // anonymous namespace

@@PUBLIC_FUNCS@@
'''

MAIN = r'''
static int g_pass = 0, g_fail = 0;
#define CHECK(c, m) do { if (c) { g_pass++; } else { g_fail++; std::printf("FAIL %s\n", m); } } while (0)

static int queryVal(const ANativeWindow* w, int what) {
    int v = -99999;
    int rc = w->query(w, what, &v);
    return rc == 0 ? v : -88888;
}

static bool hasZeroCall(const OHNativeWindow& oh) {
    for (const auto& p : oh.setGeomHistory) {
        if (p.first == 0 && p.second == 0) return true;
    }
    return false;
}

int main() {
    // ---- (1) Default -> User override -> query WIDTH/HEIGHT vs DEFAULT_WIDTH/DEFAULT_HEIGHT ----
    {
        OHNativeWindow oh;
        ANativeWindow* w = oh_anw_wrap(&oh);
        CHECK(w != nullptr, "(1) oh_anw_wrap succeeds");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, 2400, 1080) == 0,
              "(1) SET_BUFFERS_DIMENSIONS(2400, 1080) succeeds");
        CHECK(oh.curW == 2400 && oh.curH == 1080, "(1) OH geometry is 2400x1080");
        CHECK(queryVal(w, NATIVE_WINDOW_WIDTH) == 2400 && queryVal(w, NATIVE_WINDOW_HEIGHT) == 1080,
              "(1) query WIDTH/HEIGHT is 2400x1080");
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 2400 && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 1080,
              "(1) query DEFAULT_WIDTH/DEFAULT_HEIGHT is 2400x1080");

        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == 0,
              "(1) SET_BUFFERS_USER_DIMENSIONS(1600, 720) succeeds");
        CHECK(oh.curW == 1600 && oh.curH == 720, "(1) OH receives 1600x720");
        CHECK(queryVal(w, NATIVE_WINDOW_WIDTH) == 1600 && queryVal(w, NATIVE_WINDOW_HEIGHT) == 720,
              "(1) query WIDTH/HEIGHT reflects user override 1600x720");
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 2400 && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 1080,
              "(1) query DEFAULT_WIDTH/DEFAULT_HEIGHT remains 2400x1080");

        // ---- (2) Reset (0, 0) as on eglDestroySurface ----
        const size_t beforeReset = oh.setGeomHistory.size();
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == 0,
              "(2) SET_BUFFERS_USER_DIMENSIONS(0, 0) reset succeeds");
        CHECK(oh.curW == 2400 && oh.curH == 1080, "(2) reset restores OH to 2400x1080");
        CHECK(oh.setGeomHistory.size() == beforeReset + 1
              && oh.setGeomHistory.back().first == 2400 && oh.setGeomHistory.back().second == 1080,
              "(2) reset issues exactly one OH SET_BUFFER_GEOMETRY(2400, 1080)");
        CHECK(!hasZeroCall(oh) && !oh.everSawZeroGeom, "(2) OH NEVER receives (0, 0)");
        CHECK(queryVal(w, NATIVE_WINDOW_WIDTH) == 2400 && queryVal(w, NATIVE_WINDOW_HEIGHT) == 1080,
              "(2) query WIDTH/HEIGHT back to 2400x1080 after reset");
        oh_anw_destroy(w);
    }

    // ---- (3) SET_BUFFERS_DIMENSIONS while user override is active ----
    {
        OHNativeWindow oh;
        ANativeWindow* w = oh_anw_wrap(&oh);
        CHECK(oh_anw_set_buffers_dimensions(w, 2400, 1080) == 0, "(3) initial default 2400x1080");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == 0,
              "(3) active user override 1600x720");
        const size_t callsBeforeResize = oh.setGeomHistory.size();

        CHECK(oh_anw_set_buffers_dimensions(w, 2340, 1080) == 0,
              "(3) SET_BUFFERS_DIMENSIONS(2340, 1080) during user override succeeds");
        CHECK(oh.setGeomHistory.size() == callsBeforeResize,
              "(3) OH SET_BUFFER_GEOMETRY not called while user override is active");
        CHECK(oh.curW == 1600 && oh.curH == 720, "(3) OH stays at 1600x720");
        CHECK(queryVal(w, NATIVE_WINDOW_WIDTH) == 1600 && queryVal(w, NATIVE_WINDOW_HEIGHT) == 720,
              "(3) query WIDTH/HEIGHT stays 1600x720");
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 2340 && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 1080,
              "(3) query DEFAULT_WIDTH/DEFAULT_HEIGHT updated to 2340x1080");

        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == 0,
              "(3) reset USER_DIMENSIONS(0, 0) succeeds");
        CHECK(oh.curW == 2340 && oh.curH == 1080,
              "(3) reset restores updated default 2340x1080 (not stale 2400x1080)");
        CHECK(!hasZeroCall(oh), "(3) OH never saw (0, 0)");

        // Once user override is cleared, subsequent SET_BUFFERS_DIMENSIONS forwards directly to OH again.
        CHECK(oh_anw_set_buffers_dimensions(w, 1920, 1080) == 0,
              "(3) SET_BUFFERS_DIMENSIONS after reset succeeds");
        CHECK(oh.curW == 1920 && oh.curH == 1080, "(3) OH updated to 1920x1080 after user override cleared");
        oh_anw_destroy(w);
    }

    // ---- (4) Pre-existing OH geometry snapshot before any SET_BUFFERS_DIMENSIONS ----
    {
        OHNativeWindow oh;
        oh.reset(1080, 2400);  // asymmetric W != H catches swapped GET_BUFFER_GEOMETRY(&h, &w) args
        ANativeWindow* w = oh_anw_wrap(&oh);
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 1080
              && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 2400,
              "(4) untracked DEFAULT_WIDTH/HEIGHT falls back to pre-existing OH 1080x2400");

        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == 0,
              "(4) USER_DIMENSIONS(1600, 720) before any DIMENSIONS succeeds");
        CHECK(oh.curW == 1600 && oh.curH == 720, "(4) OH set to 1600x720");
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 1080
              && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 2400,
              "(4) pre-existing OH geometry 1080x2400 snapshotted as default");

        // Chained user overrides (UE4 8x8 probe -> 1280x720) must NOT clobber snapshotted default.
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 8, 8) == 0, "(4) UE4 8x8 probe");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1280, 720) == 0, "(4) follow-up 1280x720");
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 1080
              && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 2400,
              "(4) snapshotted default 1080x2400 preserved across chained user overrides");

        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == 0, "(4) reset (0, 0)");
        CHECK(oh.curW == 1080 && oh.curH == 2400, "(4) reset restores snapshotted 1080x2400");
        CHECK(!hasZeroCall(oh), "(4) OH never saw (0, 0)");
        oh_anw_destroy(w);
    }

    // ---- (5) Fresh window with OH = 0x0 ----
    {
        OHNativeWindow oh;
        oh.reset(0, 0);
        ANativeWindow* w = oh_anw_wrap(&oh);
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == 0,
              "(5) USER_DIMENSIONS(0, 0) on unset window returns 0");
        CHECK(oh.setGeomHistory.empty(), "(5) zero OH SET_BUFFER_GEOMETRY calls when no default is known");

        // Chained overrides starting from OH=0x0 must NOT snapshot the 8x8 probe as default.
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 8, 8) == 0, "(5) 8x8 probe from 0x0");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == 0, "(5) 1600x720 after 8x8");
        const size_t callsBeforeReset = oh.setGeomHistory.size();
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == 0, "(5) reset after 0x0 start");
        CHECK(oh.setGeomHistory.size() == callsBeforeReset,
              "(5) reset does not restore bogus 8x8 probe or send 0x0");
        CHECK(oh.curW == 1600 && oh.curH == 720 && !hasZeroCall(oh),
              "(5) OH untouched (not reverted to 8x8 or 0x0)");
        oh_anw_destroy(w);
    }

    // ---- (6) Validation errors (AOSP Surface.cpp) ----
    {
        OHNativeWindow oh;
        ANativeWindow* w = oh_anw_wrap(&oh);
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, 2400, 1080) == 0, "(6) base 2400x1080");
        const size_t calls0 = oh.setGeomHistory.size();
        const struct { int32_t w; int32_t h; const char* tag; } bad[] = {
            {-1, 720, "(-1, 720)"},
            {1600, -1, "(1600, -1)"},
            {-5, -5, "(-5, -5)"},
            {INT32_MIN, 720, "(INT32_MIN, 720)"},
            {1600, 0, "(1600, 0)"},
            {0, 720, "(0, 720)"},
        };
        for (const auto& c : bad) {
            int rc = w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, c.w, c.h);
            CHECK(rc == -EINVAL, c.tag);
        }
        CHECK(oh.setGeomHistory.size() == calls0 && oh.curW == 2400 && oh.curH == 1080,
              "(6) invalid USER_DIMENSIONS left OH untouched");
        oh_anw_destroy(w);
    }

    // ---- (7) Legacy SET_BUFFERS_GEOMETRY(w, h, fmt) ----
    {
        OHNativeWindow oh;
        oh.reset(1080, 2400);
        ANativeWindow* w = oh_anw_wrap(&oh);
        g_setReqFmtCalls.store(0);
        g_lastReqFmt.store(0);

        // Positive dims + format > 0 snapshots pre-existing default 1080x2400, sets OH to 1600x720 + format 1->12.
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 1600, 720, 1) == 0,
              "(7) SET_BUFFERS_GEOMETRY(1600, 720, RGBA) succeeds");
        CHECK(oh.curW == 1600 && oh.curH == 720, "(7) OH geometry is 1600x720");
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 1080
              && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 2400,
              "(7) SET_BUFFERS_GEOMETRY snapshotted default 1080x2400");
        CHECK(g_setReqFmtCalls.load() == 1 && g_lastReqFmt.load() == 1 && oh.curOhFormat == 12,
              "(7) SET_BUFFERS_GEOMETRY applied requested format 1 -> OH 12");

        // Reset (0, 0, BGRA=5) restores 1080x2400 (never 0x0) AND still applies format 5->20!
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 0, 0, 5) == 0,
              "(7) SET_BUFFERS_GEOMETRY(0, 0, BGRA) reset + format succeeds");
        CHECK(oh.curW == 1080 && oh.curH == 2400 && !hasZeroCall(oh),
              "(7) SET_BUFFERS_GEOMETRY(0, 0, fmt) restored 1080x2400 and never sent 0x0");
        CHECK(g_setReqFmtCalls.load() == 2 && g_lastReqFmt.load() == 5 && oh.curOhFormat == 20,
              "(7) SET_BUFFERS_GEOMETRY(0, 0, fmt) still applied format 5 -> OH 20");

        // Reset (0, 0, 0) skips format update.
        const size_t fmtCallsBefore = oh.setFmtHistory.size();
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 0, 0, 0) == 0,
              "(7) SET_BUFFERS_GEOMETRY(0, 0, 0) succeeds");
        CHECK(oh.setFmtHistory.size() == fmtCallsBefore && g_setReqFmtCalls.load() == 2,
              "(7) SET_BUFFERS_GEOMETRY(0, 0, 0) does not call SET_FORMAT");

        // Invalid dims reject with -EINVAL without touching geometry or format.
        const size_t geomCallsBefore = oh.setGeomHistory.size();
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, -1, 720, 1) == -EINVAL,
              "(7) SET_BUFFERS_GEOMETRY(-1, 720, 1) -> -EINVAL");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 1600, -1, 1) == -EINVAL,
              "(7) SET_BUFFERS_GEOMETRY(1600, -1, 1) -> -EINVAL");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 1600, 0, 1) == -EINVAL,
              "(7) SET_BUFFERS_GEOMETRY(1600, 0, 1) -> -EINVAL");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 0, 720, 1) == -EINVAL,
              "(7) SET_BUFFERS_GEOMETRY(0, 720, 1) -> -EINVAL");
        CHECK(oh.setGeomHistory.size() == geomCallsBefore && oh.setFmtHistory.size() == fmtCallsBefore
              && g_setReqFmtCalls.load() == 2,
              "(7) invalid SET_BUFFERS_GEOMETRY touched neither geometry nor format");

        // Format error propagates.
        oh.failSetFmtRc = -EIO;
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 1280, 720, 1) == -EIO,
              "(7) SET_BUFFERS_GEOMETRY propagates OH_OP_SET_FORMAT error");
        oh.failSetFmtRc = 0;
        oh_anw_destroy(w);
    }

    // ---- (8) T25 CPU-lock safety ----
    {
        OHNativeWindow oh;
        ANativeWindow* w = oh_anw_wrap(&oh);
        g_opBeginCalls.store(0);
        g_opEndCalls.store(0);
        g_setReqFmtCalls.store(0);
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, 2400, 1080) == 0, "(8) setup default");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == 0, "(8) setup user");
        const size_t callsBeforeLock = oh.setGeomHistory.size();
        const int beginsBeforeLock = g_opBeginCalls.load();
        const int endsBeforeLock = g_opEndCalls.load();
        CHECK(beginsBeforeLock == 2 && endsBeforeLock == 2,
              "(8) opBegin/opEnd balanced before lock");

        g_cpuLocked.store(true, std::memory_order_release);
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1280, 720) == -EBUSY,
              "(8) USER_DIMENSIONS(1280, 720) while CPU locked -> -EBUSY");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == -EBUSY,
              "(8) USER_DIMENSIONS(0, 0) while CPU locked -> -EBUSY");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, 2340, 1080) == -EBUSY,
              "(8) DIMENSIONS(2340, 1080) while CPU locked -> -EBUSY");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 800, 600, 1) == -EBUSY,
              "(8) GEOMETRY(800, 600, 1) while CPU locked -> -EBUSY");
        CHECK(oh.setGeomHistory.size() == callsBeforeLock && oh.curW == 1600 && oh.curH == 720
              && g_setReqFmtCalls.load() == 0,
              "(8) CPU-locked calls left OH geometry and format untouched");
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 2400
              && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 1080,
              "(8) CPU-locked calls left tracked default untouched");
        g_cpuLocked.store(false, std::memory_order_release);

        // Balance check across -EINVAL and OH errors.
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 0) == -EINVAL,
              "(8) -EINVAL after unlock");
        oh.failSetGeomRc = -EIO;
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 800, 600) == -EIO,
              "(8) OH error after unlock");
        oh.failSetGeomRc = 0;
        CHECK(g_opBeginCalls.load() == g_opEndCalls.load(),
              "(8) opBegin/opEnd remain balanced across -EINVAL and OH error");
        oh_anw_destroy(w);
    }

    // ---- (9) Abandoned and foreign/null window guards ----
    {
        OHNativeWindow oh;
        ANativeWindow* w = oh_anw_wrap(&oh);
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, 2400, 1080) == 0, "(9) setup");
        const size_t callsBeforeAbandon = oh.setGeomHistory.size();

        CHECK(aanw_perform(nullptr, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == -EINVAL,
              "(9) null window -> -EINVAL");
        AdapterAnw foreign{};
        foreign.magic = 0xDEADBEEF;
        CHECK(aanw_perform(&foreign.aosp, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == -EINVAL,
              "(9) non-adapter window -> -EINVAL");

        oh_anw_mark_abandoned(w);
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == -ENODEV,
              "(9) abandoned USER_DIMENSIONS(1600, 720) -> -ENODEV");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == -ENODEV,
              "(9) abandoned USER_DIMENSIONS(0, 0) -> -ENODEV");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 1600, 720, 1) == -ENODEV,
              "(9) abandoned GEOMETRY -> -ENODEV");
        CHECK(oh.setGeomHistory.size() == callsBeforeAbandon,
              "(9) abandoned/foreign calls never touched OH");
        oh_anw_destroy(w);
    }

    // ---- (10) OH error propagation: no state corruption on OH failure ----
    {
        OHNativeWindow oh;
        oh.reset(1080, 2400);
        ANativeWindow* w = oh_anw_wrap(&oh);
        g_setReqFmtCalls.store(0);

        // Fail SET_BUFFERS_DIMENSIONS -> defaultWidth/Height NOT committed.
        oh.failSetGeomRc = -EIO;
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, 2000, 1000) == -EIO,
              "(10) failed DIMENSIONS returns -EIO");
        CHECK(queryVal(w, NATIVE_WINDOW_DEFAULT_WIDTH) == 1080
              && queryVal(w, NATIVE_WINDOW_DEFAULT_HEIGHT) == 2400,
              "(10) failed DIMENSIONS did not corrupt defaultWidth/Height");

        // Fail USER_DIMENSIONS -> neither userWidth/Height nor defaultWidth/Height committed.
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == -EIO,
              "(10) failed USER_DIMENSIONS returns -EIO");
        // Fail SET_BUFFERS_GEOMETRY -> returns -EIO and does NOT call SET_FORMAT or setRequestedFormat.
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 1600, 720, 1) == -EIO,
              "(10) failed GEOMETRY returns -EIO");
        CHECK(g_setReqFmtCalls.load() == 0 && oh.setFmtHistory.empty(),
              "(10) failed GEOMETRY skipped format update");

        // Prove userWidth/Height was NOT spuriously committed on failure: a normal DIMENSIONS now forwards to OH.
        oh.failSetGeomRc = 0;
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, 1920, 1080) == 0,
              "(10) DIMENSIONS after failed USER_DIMENSIONS succeeds");
        CHECK(oh.curW == 1920 && oh.curH == 1080,
              "(10) failed USER_DIMENSIONS did not stick as active override");

        // Now establish real override 1600x720, then fail reset (0, 0) -> user override MUST remain active!
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720) == 0,
              "(10) establish real user override 1600x720");
        oh.failSetGeomRc = -EIO;
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == -EIO,
              "(10) failed reset (0, 0) returns -EIO");
        oh.failSetGeomRc = 0;
        const size_t callsBeforeDim = oh.setGeomHistory.size();
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, 2340, 1080) == 0,
              "(10) DIMENSIONS after failed reset still sees user override active");
        CHECK(oh.setGeomHistory.size() == callsBeforeDim && oh.curW == 1600 && oh.curH == 720,
              "(10) failed reset kept user override active (OH stayed 1600x720)");
        CHECK(w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0) == 0,
              "(10) retry reset succeeds once OH recovers");
        CHECK(oh.curW == 2340 && oh.curH == 1080,
              "(10) retry reset restores latest default 2340x1080");
        oh_anw_destroy(w);
    }

    // ---- (11) Multithreaded stress (concurrency / lock safety under ASan+UBSan) ----
    {
        OHNativeWindow oh;
        oh.reset(2400, 1080);
        ANativeWindow* w = oh_anw_wrap(&oh);
        std::atomic<int> badRc{0};
        std::thread t1([&] {
            for (int i = 0; i < 1000; ++i) {
                int r1 = w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 1600, 720);
                int r2 = w->perform(w, NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS, 0, 0);
                if (r1 != 0 || r2 != 0) badRc.fetch_add(1);
            }
        });
        std::thread t2([&] {
            for (int i = 0; i < 1000; ++i) {
                int r = w->perform(w, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, (i & 1) ? 2400 : 2340, 1080);
                if (r != 0) badRc.fetch_add(1);
            }
        });
        std::thread t3([&] {
            for (int i = 0; i < 1000; ++i) {
                int r1 = w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 1280, 720, 1);
                int r2 = w->perform(w, NATIVE_WINDOW_SET_BUFFERS_GEOMETRY, 0, 0, 0);
                if (r1 != 0 || r2 != 0) badRc.fetch_add(1);
            }
        });
        std::thread t4([&] {
            for (int i = 0; i < 2000; ++i) {
                int vw = 0, vh = 0, dw = 0, dh = 0;
                if (w->query(w, NATIVE_WINDOW_WIDTH, &vw) != 0
                    || w->query(w, NATIVE_WINDOW_HEIGHT, &vh) != 0
                    || w->query(w, NATIVE_WINDOW_DEFAULT_WIDTH, &dw) != 0
                    || w->query(w, NATIVE_WINDOW_DEFAULT_HEIGHT, &dh) != 0) {
                    badRc.fetch_add(1);
                }
                if (dw != 2400 && dw != 2340) badRc.fetch_add(1);
                if (dh != 1080) badRc.fetch_add(1);
            }
        });
        t1.join(); t2.join(); t3.join(); t4.join();
        CHECK(badRc.load() == 0, "(11) concurrent perform+query had zero errors or torn defaults");
        CHECK(!oh.everSawZeroGeom, "(11) concurrent stress NEVER sent (0, 0) to OH");
        oh_anw_destroy(w);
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


def build(src):
    m = re.search(r'constexpr uint32_t kAdapterAnwMagic.*?(?=\n// Buffer wrapping helpers)', src, re.S)
    if not m:
        raise SystemExit('AdapterAnw block not found')
    meta = m.group(0)
    anon_funcs = ''.join(block(src, r'^%s' % s) for s in (
        r'bool anw_write_nothing\(',
        r'int aanw_query\(',
        r'int aanw_perform\(',
    ))
    public_funcs = ''.join(block(src, r'^%s' % s) for s in (
        r'extern "C" int oh_anw_set_buffers_dimensions\(',
        r'extern "C" struct ANativeWindow\* oh_anw_wrap\(',
        r'extern "C" void oh_anw_destroy\(',
        r'extern "C" void oh_anw_mark_abandoned\(',
    ))
    consts = sorted(set(re.findall(r'\b(?:HAL_DATASPACE_\w+|NATIVEBUFFER_COLOR_GAMUT_\w+)\b', anon_funcs)))
    cdefs = ''.join('constexpr int %s = %d;\n' % (c, 0x1000 + i) for i, c in enumerate(consts))
    return (PRE.replace('@@CONSTS@@', cdefs)
            .replace('@@META@@', meta)
            .replace('@@ANON_FUNCS@@', anon_funcs)
            .replace('@@PUBLIC_FUNCS@@', public_funcs) + MAIN)


def static_checks(src):
    fails, n = [], 0

    def chk(what, ok):
        nonlocal n
        n += 1
        if not ok:
            fails.append(what)

    wrap = block(src, r'^extern "C" struct ANativeWindow\* oh_anw_wrap\(')
    destroy = block(src, r'^extern "C" void oh_anw_destroy\(')
    perform = block(src, r'^int aanw_perform\(')
    chk('oh_anw_wrap does not placement-new a->geomLock',
        re.search(r'new\s*\(&a->geomLock\)\s+std::mutex\s*\(\)', wrap) is not None)
    chk('oh_anw_destroy does not destroy a->geomLock',
        'a->geomLock.~mutex();' in destroy)
    prod = perform[:perform.find('switch (op)')]
    chk('NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS missing from producerOp (T25 CPU lock guard)',
        'NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS' in prod)
    ignored = perform[perform.find('case NATIVE_WINDOW_SET_POST_TRANSFORM_CROP:'):][:400]
    chk('NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS must not fall through to ignored no-op group',
        'NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS' not in ignored)
    return n, fails


_SAN = {}


def sanitize_flags(cxx):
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


def run(src, cxx):
    n_static, sfails = static_checks(src)
    for f in sfails:
        print('FAIL static: ' + f)
    if cxx is None:
        print('SKIP behaviour: no C++ compiler')
        return n_static - len(sfails), len(sfails), True
    san = sanitize_flags(cxx)
    with tempfile.TemporaryDirectory() as td:
        cpp = Path(td) / 't.cpp'
        cpp.write_text(build(src))
        r = subprocess.run([cxx, '-std=c++17', '-g', '-Wall', '-Wextra', '-Wno-unused-parameter',
                            '-Wno-unused-function', '-Wno-unused-variable', '-pthread'] + san
                           + [str(cpp), '-o', str(Path(td) / 't')],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print('BUILD FAILED\n' + r.stderr[-3000:])
            return n_static - len(sfails), len(sfails) + 1, False
        env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=0:exitcode=23',
                   UBSAN_OPTIONS='print_stacktrace=1')
        try:
            r = subprocess.run([str(Path(td) / 't')], capture_output=True, text=True, timeout=120, env=env)
        except subprocess.TimeoutExpired:
            print('FAIL behaviour binary timed out')
            return n_static - len(sfails), len(sfails) + 1, False
    print(r.stdout.rstrip())
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    p, f = (int(m.group(1)), int(m.group(2))) if m else (0, 1)
    if r.returncode not in (0, 1):
        f += 1
        print('FAIL behaviour binary rc=%d %s' % (
            r.returncode, (r.stderr.strip().splitlines() or [''])[0][:200]))
    return n_static - len(sfails) + p, len(sfails) + f, False


MUTATIONS = [
    ('USER_DIMENSIONS dropped back to no-op',
     '        case NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS:\n'
     '        case NATIVE_WINDOW_SET_BUFFERS_GEOMETRY: {',
     '        case NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS:\n'
     '            rc = 0;\n'
     '            break;\n'
     '        case NATIVE_WINDOW_SET_BUFFERS_GEOMETRY: {'),
    ('USER_DIMENSIONS omitted from producerOp (T25 CPU lock bypass)',
     '            || op == NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS\n',
     ''),
    ('reset (0, 0) sends (0, 0) directly to OH_OP_SET_BUFFER_GEOMETRY',
     '                    if (a->defaultWidth > 0 && a->defaultHeight > 0) {\n'
     '                        rc = OH_NativeWindow_NativeWindowHandleOpt(\n'
     '                            a->oh, OH_OP_SET_BUFFER_GEOMETRY, a->defaultWidth, a->defaultHeight);\n'
     '                    } else {\n'
     '                        rc = 0;\n'
     '                    }',
     '                    rc = OH_NativeWindow_NativeWindowHandleOpt(\n'
     '                        a->oh, OH_OP_SET_BUFFER_GEOMETRY, 0, 0);'),
    ('validation fails to reject half-zero (w, 0) / (0, h) with -EINVAL',
     'if (width < 0 || height < 0 || ((width == 0) != (height == 0))) {',
     'if (width < 0 || height < 0) {'),
    ('validation fails to reject negative dimensions with -EINVAL',
     'if (width < 0 || height < 0 || ((width == 0) != (height == 0))) {',
     'if ((width == 0) != (height == 0)) {'),
    ('SET_BUFFERS_DIMENSIONS clobbers active user override on OH',
     '                if (a->userWidth > 0 && a->userHeight > 0) {\n'
     '                    // User override (ANativeWindow_setBuffersGeometry) takes precedence over',
     '                if (false && a->userWidth > 0 && a->userHeight > 0) {\n'
     '                    // User override (ANativeWindow_setBuffersGeometry) takes precedence over'),
    ('SET_BUFFERS_DIMENSIONS while user override active drops updated default',
     '                    a->defaultWidth  = width;\n'
     '                    a->defaultHeight = height;\n'
     '                    rc = 0;',
     '                    rc = 0;'),
    ('USER_DIMENSIONS skips pre-existing OH geometry snapshot',
     '                    if ((snapW <= 0 || snapH <= 0) && a->userWidth <= 0 && a->userHeight <= 0) {',
     '                    if (false && (snapW <= 0 || snapH <= 0) && a->userWidth <= 0 && a->userHeight <= 0) {'),
    ('USER_DIMENSIONS snapshots GET_BUFFER_GEOMETRY in swapped (width, height) order',
     '                        int32_t grc = OH_NativeWindow_NativeWindowHandleOpt(\n'
     '                            a->oh, OH_OP_GET_BUFFER_GEOMETRY, &curH, &curW);',
     '                        int32_t grc = OH_NativeWindow_NativeWindowHandleOpt(\n'
     '                            a->oh, OH_OP_GET_BUFFER_GEOMETRY, &curW, &curH);'),
    ('USER_DIMENSIONS snapshots prior user override as default when initial OH was 0x0',
     '                    if ((snapW <= 0 || snapH <= 0) && a->userWidth <= 0 && a->userHeight <= 0) {',
     '                    if (snapW <= 0 || snapH <= 0) {'),
    ('NATIVE_WINDOW_DEFAULT_WIDTH returns effective OH width instead of tracked defaultWidth',
     '                defW = a->defaultWidth;\n'
     '                if (defW <= 0) {',
     '                defW = 0;\n'
     '                if (defW <= 0) {'),
    ('NATIVE_WINDOW_DEFAULT_HEIGHT returns effective OH height instead of tracked defaultHeight',
     '                defH = a->defaultHeight;\n'
     '                if (defH <= 0) {',
     '                defH = 0;\n'
     '                if (defH <= 0) {'),
    ('USER_DIMENSIONS commits userWidth/userHeight even on OH error',
     '                    if (rc == 0) {\n'
     '                        if (a->defaultWidth <= 0 || a->defaultHeight <= 0) {\n'
     '                            a->defaultWidth  = snapW;\n'
     '                            a->defaultHeight = snapH;\n'
     '                        }\n'
     '                        a->userWidth  = width;\n'
     '                        a->userHeight = height;\n'
     '                    }',
     '                    if (a->defaultWidth <= 0 || a->defaultHeight <= 0) {\n'
     '                        a->defaultWidth  = snapW;\n'
     '                        a->defaultHeight = snapH;\n'
     '                    }\n'
     '                    a->userWidth  = width;\n'
     '                    a->userHeight = height;'),
    ('USER_DIMENSIONS reset clears userWidth/userHeight even when OH restore fails',
     '                    if (rc == 0) {\n'
     '                        a->userWidth  = 0;\n'
     '                        a->userHeight = 0;\n'
     '                    }',
     '                    a->userWidth  = 0;\n'
     '                    a->userHeight = 0;'),
    ('SET_BUFFERS_DIMENSIONS commits defaultWidth/defaultHeight even on OH error',
     '                    if (rc == 0) {\n'
     '                        a->defaultWidth  = width;\n'
     '                        a->defaultHeight = height;\n'
     '                    }',
     '                    a->defaultWidth  = width;\n'
     '                    a->defaultHeight = height;'),
    ('SET_BUFFERS_GEOMETRY skips format update when width/height reset to (0, 0)',
     '            if (rc == 0 && format > 0) {',
     '            if (rc == 0 && width > 0 && height > 0 && format > 0) {'),
    ('SET_BUFFERS_GEOMETRY drops OH_OP_SET_FORMAT error propagation',
     '                if (fmtRc != 0) rc = fmtRc;\n',
     ''),
    ('geomLock never constructed in oh_anw_wrap',
     '    new (&a->geomLock)          std::mutex();\n',
     ''),
    ('geomLock never destroyed in oh_anw_destroy',
     '    a->geomLock.~mutex();\n',
     ''),
]


def main():
    src = (ROOT / ANW).read_text()
    if '--selftest-mutations' in sys.argv and mutanchors is not None and mutanchors.only():
        for name, old, _ in MUTATIONS:
            mutanchors.check(name, src, old)
        mutanchors.done(len(MUTATIONS))

    cxx = shutil.which('clang++') or shutil.which('g++')
    if '--require-cxx' in sys.argv and cxx is None:
        print('no C++ compiler (--require-cxx)')
        return 3

    passed, failed, skipped = run(src, cxx)
    print('passed=%d failed=%d' % (passed, failed))
    rc = 1 if failed else 0

    if '--selftest-mutations' in sys.argv and rc == 0 and not skipped:
        survived, rows = 0, []
        for name, old, new in MUTATIONS:
            cnt = src.count(old)
            if cnt != 1:
                survived += 1
                rows.append({'name': name, 'status': 'BADPAT', 'first': 'count=%d' % cnt})
                print('MUTATION BADPAT   %s (count=%d)' % (name, cnt))
                continue
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                try:
                    _, f2, _ = run(src.replace(old, new, 1), cxx)
                except SystemExit as e:
                    f2 = 1
                    print('FAIL setup: %s' % e)
            first = next((l for l in buf.getvalue().splitlines()
                          if l.startswith('FAIL') or l.startswith('BUILD')), '')
            killed = f2 > 0
            survived += 0 if killed else 1
            rows.append({'name': name, 'status': 'KILLED' if killed else 'SURVIVED', 'first': first})
            print('MUTATION %s %s%s' % (
                'KILLED  ' if killed else 'SURVIVED', name,
                ('  <- ' + first[:120]) if first else ''))
        print('mutations: %d of %d survived' % (survived, len(MUTATIONS)))
        if '--json' in sys.argv:
            out_path = sys.argv[sys.argv.index('--json') + 1]
            with open(out_path, 'w') as fh:
                json.dump({'baseline': {'passed': passed, 'failed': failed, 'total': passed + failed},
                           'mutations': rows}, fh, indent=1)
        rc = rc or (1 if survived else 0)

    print('host_anw_user_dimensions_test: %s' % ('PASS' if rc == 0 else 'FAIL'))
    return rc


if __name__ == '__main__':
    sys.exit(main())
