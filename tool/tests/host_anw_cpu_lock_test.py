#!/usr/bin/env python3
"""Host test of T25: CPU drawing on an OH window (oh_window_owner.cpp, evidence/T25-lockcanvas/DESIGN.md v3.1).

The WHOLE of src/framework/app-bridge/surface/jni/oh_window_owner.cpp is compiled (with -DOH_WINDOW_OWNER_HOST_TEST, which
leaves out only its real OH / kernel ops) against a fake Ops table: a heap buffer with a chosen width / height / byte stride /
size / format, an injectable rc per call, and a call log.  The build adds -fsanitize=address,undefined (no recovery) when the
toolchain links it.  What it checks (design section in brackets):
  (1) LOCK / UNLOCK on both map paths [2, 2.3a, 3]: OH_NativeBuffer_Map (path 1: Unmap before Flush) and, when it fails, the
      dma-buf (path 2: mmap of the handle's size, SYNC START before the writes; SYNC END, then munmap, then Flush); one Flush
      with full damage; the out-buffer (stride in pixels, the asked Android format, bits) and the whole-buffer dirty rect;
      the map path logged when it changes.
  (2) Every failure fails closed [2, 2.3a, 3]: RequestBuffer, acquire fence, a handle that does not match (format, stride
      < w*bpp, stride % bpp, stride*h > size), no usable dma-buf (fd < 0, size 0, size < stride*h), mmap EACCES, SYNC START,
      SYNC END (-> munmap, Abort, never Flush), Unmap, Flush: the buffer is aborted exactly once, never flushed, the
      out-buffer zeroed, the lock released.
  (3) Formats [2.4a]: RGBA / BGRA pass through; RGBX allocates RGBA_8888, reports RGBX, and UNLOCK forces byte 3 to 0xFF
      row by row by stride over the w pixels only (the row padding untouched); RGB_565 and others refused before any
      request; a failed SET_FORMAT -> -EINVAL; the RGBX stickiness logged once.
  (4) Ownership [1]: two-way exclusion (producer ops and an EGL claim -EBUSY while a buffer is locked; LOCK -EBUSY while EGL
      owns the window, an op is in flight, or the caller has buffers dequeued); a double LOCK; UNLOCK by another holder or
      without a lock touches nothing; two wrappers of one window share the entry, two windows are independent; usage 0xb
      set once per CPU claim; EGL release never clears a CPU lock and a release without a claim is harmless.
  (5) Lifecycle [3]: disconnect / holder destroyed while locked unwind in order (path 2: SYNC END, munmap, Abort; path 1:
      Unmap, Abort), LOCK after a disconnect -ENOTCONN until a connect; the registry entry goes when the last holder detaches.
      While a destroyed holder's buffer is still being aborted (outside the locks) the window stays busy: the fake Abort
      calls back into the module mid-undo and LOCK / a producer op answer -EBUSY, the entry is not erased, and it is
      freed (or erased) once the Abort returned (r3 Codex 1).  An EGL claim made from another thread mid-undo waits
      instead: it is still blocked when the Abort returns and then succeeds (also when the drained entry was erased
      and has to be made again), and gives up with -EBUSY only after kDrainMs (r4 Codex 2).
  (6) Cost line [5]: with a fake clock (each fake OH / kernel call costs a fixed number of microseconds, every clock read
      one more), one INFO line per kCostEvery posted frames per window with avg / max per phase -- LOCK (request ..
      mapped), the app's redraw, the RGBX alpha pass (0 unless RGBX), the unmap, the Flush -- and the map path (mixed
      when both were used); a frame that failed to post does not count; the count starts again after each line.
Static: the bridge's NATIVE_WINDOW_LOCK / UNLOCK_AND_POST cases call oh_cpu::lock / unlockAndPost; the producer entries call
oh_cpu::opBegin; the EGL connect / disconnect / destroy claim and release under the wrapper's eglLock, which the owner module
never takes (lock order eglLock -> g_regLock -> entry; r3 Codex 2); the glue's eglCreateWindowSurface claims through oh_anw_owner_claim_egl and refuses when it does not resolve
(GLM r4 B1); the Surface JNI patch's adapter branch locks through the window's perform(NATIVE_WINDOW_LOCK), takes the Java reference
nativeRelease gives back (oh_anw_acquire), and keeps the IllegalArgumentException for a refused lock.
--selftest-mutations applies source mutations to oh_window_owner.cpp and to the bridge's EGL claim paths; each must fail a check.
  Needs clang++ or g++ (exit 3 with --require-cxx when there is none, else SKIP).
Run: python3 tool/tests/host_anw_cpu_lock_test.py [--selftest-mutations] [--require-cxx]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
JNI = ROOT / 'src/framework/app-bridge/surface/jni'
OWNER = JNI / 'oh_window_owner.cpp'
BRIDGE = JNI / 'oh_anativewindow_bridge.cpp'
GLUE = ROOT / 'src/framework/gpu-mali/egl-glue/glue_window.c'
EGLAD = JNI / 'oh_egl_surface_adapter.cpp'
SURFACE_PATCH = ROOT / 'src/aosp_patches/frameworks/base/core/jni/android_view_Surface.cpp.patch'

DRIVER = r'''
#include "oh_window_owner.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <atomic>
#include <chrono>
#include <string>
#include <thread>
#include <vector>
using namespace oh_cpu;

struct NativeWindowBuffer { int id; };
struct OHNativeWindow { int id; };

// ---- the fake OH / kernel ----
static std::vector<std::string> calls;
static std::vector<std::string> logs;
static NativeWindowBuffer fakeBuf = {7};
static HandleInfo hinfo;
static std::vector<uint8_t> mem;
static int rcRequest, rcFlush, rcAbort, rcSetUsage, rcSetFormat, rcOhMap, rcOhUnmap, rcMmapErr, rcSyncStart, rcSyncEnd,
           rcFence, rcMunmap;
static int curFormat;
static uint64_t lastUsage;
static bool requestHandsFence;
static void (*abortHook)();
// The fake clock (design §5 cost line): every read costs 1 us, and each fake call below adds its own cost.
static uint64_t fakeNow;
static uint64_t fNow() { return fakeNow += 1; }   // runs once inside the next Abort: the module holds no lock then (r3 Codex 1)

static void reset() {
    calls.clear(); logs.clear();
    rcRequest = rcFlush = rcAbort = rcSetUsage = rcSetFormat = rcOhMap = rcOhUnmap = rcMmapErr = rcSyncStart = rcSyncEnd = 0;
    rcFence = 0; rcMunmap = 0; curFormat = 12; lastUsage = 0; requestHandsFence = true; abortHook = nullptr;
    hinfo = HandleInfo{9, 8, 4, 40, 160, 12};   // w 8, h 4, stride 40 bytes (8 px + 2 px padding), size 160
    mem.assign(160, 0x11);
}
static std::string joined() { std::string s; for (auto& c : calls) { s += c; s += ' '; } return s; }
static int count(const char* c) { int n = 0; for (auto& x : calls) if (x == c) n++; return n; }
static int idx(const char* c) { for (size_t i = 0; i < calls.size(); i++) if (calls[i] == c) return (int)i; return -1; }

static int32_t fRequest(void*, void** b, int* fence) {
    calls.push_back("request"); fakeNow += 100;
    if (rcRequest) { *b = nullptr; *fence = -1; return rcRequest; }
    *b = &fakeBuf; *fence = requestHandsFence ? 33 : -1; return 0; }
static int32_t fFlush(void*, void*) { calls.push_back("flush"); fakeNow += 7; return rcFlush; }
static int32_t fAbort(void*, void*) {
    calls.push_back("abort");
    if (abortHook) { void (*h)() = abortHook; abortHook = nullptr; h(); }
    return rcAbort; }
static int32_t fSetUsage(void*, uint64_t u) { calls.push_back("setUsage"); lastUsage = u; return rcSetUsage; }
static int32_t fSetFormat(void*, int32_t f) { calls.push_back("setFormat"); if (!rcSetFormat) { curFormat = f; hinfo.format = f; } return rcSetFormat; }
static int32_t fGetFormat(void*, int32_t* f) { *f = curFormat; return 0; }
static bool fHandle(void*, HandleInfo* o) { calls.push_back("handle"); *o = hinfo; return true; }
static int32_t fOhMap(void*, void** va) { calls.push_back("ohMap"); fakeNow += 10; if (rcOhMap) { *va = nullptr; return rcOhMap; } *va = mem.data(); return 0; }
static int32_t fOhUnmap(void*) { calls.push_back("ohUnmap"); fakeNow += 3; return rcOhUnmap; }
static void* fMmap(int fd, size_t len, int* err) {
    calls.push_back("mmap"); fakeNow += 20;
    if (rcMmapErr) { *err = rcMmapErr; return nullptr; }
    if (fd != hinfo.fd || len != (size_t)hinfo.size) { *err = EINVAL; return nullptr; }
    return mem.data(); }
static int fMunmap(void*, size_t) { calls.push_back("munmap"); fakeNow += 4; return rcMunmap; }
static int fSync(int, uint64_t flags) {
    bool end = (flags & kSyncEnd) != 0;
    calls.push_back(end ? "syncEnd" : "syncStart"); fakeNow += end ? 2 : 5;
    if ((flags & kSyncRw) != kSyncRw) return -EINVAL;
    return end ? rcSyncEnd : rcSyncStart; }
static int fFence(int fd, int ms) { calls.push_back(ms == 0 ? "closeFence" : "waitFence"); (void)fd; return ms == 0 ? 0 : rcFence; }
static void fLog(int, const char* m) { logs.push_back(m); }
static bool fSurfaceId(void* wv, uint64_t* id) { OHNativeWindow* w = static_cast<OHNativeWindow*>(wv); if (w->id == 0) return false; *id = (uint64_t)(w->id == 3 ? 1 : w->id) * 1000; return true; }
static bool logged(const char* s) { for (auto& l : logs) if (l.find(s) != std::string::npos) return true; return false; }
static int loggedCount(const char* s) { int n = 0; for (auto& l : logs) if (l.find(s) != std::string::npos) n++; return n; }

namespace oh_cpu { Ops g_ops = {fRequest, fFlush, fAbort, fSetUsage, fSetFormat, fGetFormat, fHandle, fOhMap, fOhUnmap,
                                fMmap, fMunmap, fSync, fFence, fLog, fSurfaceId, fNow}; }

static int pass = 0, fail = 0;
static void check(const char* what, bool ok) {
    if (ok) pass++; else { fail++; printf("FAIL %s   [calls: %s]\n", what, joined().c_str()); }
}
static bool zeroOut(const Out& o) { return o.width == 0 && o.height == 0 && o.stride == 0 && o.format == 0 && o.bits == nullptr; }

static OHNativeWindow W1 = {1}, W2 = {2}, W3 = {3}, W0 = {0};   // W3: another OH window object over W1's producer; W0: no id
static const int A = 0xA, B = 0xB;   // two AdapterAnw holders
static void check(const char* what, bool ok);
// What another wrapper sees while A's buffer is being aborted after A's destroy (r3 Codex 1).
static int midLock, midOp, midEntries;
static void probeMidUndo() {
    Out m; int32_t d[4];
    midLock = lock(&B, &W1, 0, &m, d);
    midOp = opBegin(&W1); if (midOp == 0) opEnd(&W1);
    midEntries = (int)entryCount();
}
// r4 Codex 2: an EGL claim from another thread mid-undo waits for the Abort instead of failing eglCreateWindowSurface.
static std::thread claimer;
static std::atomic<int> claimRc;
static std::atomic<bool> claimDone, claimBlockedDuringUndo;
static long claimWaitedMs;
static std::chrono::steady_clock::time_point claimDoneAt;
static void claimFromThread() {
    claimDone = false; claimRc = 12345;
    claimer = std::thread([] { claimRc = claimEgl(&W1); claimDoneAt = std::chrono::steady_clock::now(); claimDone = true; });
}
static void claimDuringUndo() {   // the Abort lasts 50 ms; the claim must still be blocked when it returns
    claimFromThread();
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
    claimBlockedDuringUndo = !claimDone;
}
// After the undo the claim is woken, not left to its kDrainMs deadline (~450 ms after the Abort here).
static long claimLagMs(std::chrono::steady_clock::time_point undone) {
    return (long)std::chrono::duration_cast<std::chrono::milliseconds>(claimDoneAt - undone).count();
}
static void claimOutlastsUndo() {   // the Abort outlasts kDrainMs: the claim gives up with -EBUSY
    auto t0 = std::chrono::steady_clock::now();
    claimFromThread();
    claimer.join();
    claimWaitedMs = (long)std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - t0).count();
}
// A clean registry for the next case; bounded, so a mutant that keeps entries alive fails instead of hanging.
static void fresh(OHNativeWindow* w) {
    reset();
    for (int i = 0; i < 8 && entryCount(); i++) {
        detach(&A, &W1); detach(&A, &W2); detach(&A, &W3); detach(nullptr, &W1); detach(nullptr, &W2); detach(nullptr, &W3);
    }
    if (entryCount()) { check("registry cleared between cases", false); return; }
    attach(w);
}

// a failure: aborted exactly once, never flushed, out zeroed, nothing locked
static void failsClosed(const char* name, int rc, int want, const Out& o) {
    std::string n = name;
    check((n + ": rc").c_str(), rc == want);
    check((n + ": aborted once").c_str(), count("abort") == 1);
    check((n + ": never flushed").c_str(), count("flush") == 0);
    check((n + ": out zeroed").c_str(), zeroOut(o));
    check((n + ": not locked").c_str(), !isLocked(&W1));
}

int main() {
    Out o; int32_t dirty[4];
    // ---- (1) path 1: OH_NativeBuffer_Map ----
    fresh(&W1);
    dirty[0] = 3; dirty[1] = 3; dirty[2] = 4; dirty[3] = 4;
    int rc = lock(&A, &W1, 0, &o, dirty);
    check("path1: lock rc 0", rc == 0);
    check("path1: out = 8x4, stride 10 px (40 bytes / 4), RGBA, bits", o.width == 8 && o.height == 4 && o.stride == 10 && o.format == 1 && o.bits == mem.data());
    check("path1: dirty = whole buffer", dirty[0] == 0 && dirty[1] == 0 && dirty[2] == 8 && dirty[3] == 4);
    check("path1: usage 0xb set once", lastUsage == 0xb && count("setUsage") == 1);
    check("path1: fence waited", count("waitFence") == 1);
    check("path1: no dma-buf", count("mmap") == 0 && count("syncStart") == 0);
    check("path1: locked", isLocked(&W1));
    check("path1: path logged", logged("path=oh_map"));
    calls.clear();
    rc = unlockAndPost(&A, &W1);
    check("path1: unlock rc 0", rc == 0);
    check("path1: Unmap before one Flush, no abort", idx("ohUnmap") >= 0 && idx("ohUnmap") < idx("flush") && count("flush") == 1 && count("abort") == 0);
    check("path1: unlocked", !isLocked(&W1));
    calls.clear();
    rc = lock(&A, &W1, 0, &o, nullptr);
    check("path1: second lock (null dirty ok), usage not set again", rc == 0 && count("setUsage") == 0);
    unlockAndPost(&A, &W1);

    // ---- (1) path 2: the dma-buf ----
    fresh(&W1); rcOhMap = -1;
    rc = lock(&A, &W1, 0, &o, dirty);
    check("path2: lock rc 0", rc == 0 && o.bits == mem.data() && o.stride == 10);
    check("path2: mmap then SYNC START", idx("mmap") >= 0 && idx("mmap") < idx("syncStart"));
    check("path2: path logged", logged("path=dmabuf"));
    calls.clear();
    rc = unlockAndPost(&A, &W1);
    check("path2: unlock rc 0", rc == 0);
    check("path2: SYNC END, then munmap, then Flush", idx("syncEnd") >= 0 && idx("syncEnd") < idx("munmap") && idx("munmap") < idx("flush") && count("abort") == 0);
    // path change logged again (GLM r4)
    rcOhMap = 0; lock(&A, &W1, 0, &o, nullptr); unlockAndPost(&A, &W1);
    check("path logged again when it changes back", loggedCount("path=oh_map") == 1 && loggedCount("path=dmabuf") == 1);

    // ---- (2) failures ----
    fresh(&W1); rcRequest = -5; rc = lock(&A, &W1, 0, &o, dirty);
    check("request fails: -EIO, no abort, no flush, out zeroed", rc == -EIO && count("abort") == 0 && count("flush") == 0 && zeroOut(o) && !isLocked(&W1));
    fresh(&W1); rcFence = -ETIMEDOUT; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("fence timeout", rc, -ETIMEDOUT, o);
    fresh(&W1); rcFence = -EIO; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("fence error", rc, -EIO, o);
    fresh(&W1); hinfo.format = 20; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("handle format != set format", rc, -EINVAL, o);
    fresh(&W1); hinfo.stride = 28; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("stride < w*bpp", rc, -EINVAL, o);
    fresh(&W1); hinfo.stride = 42; hinfo.size = 168; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("stride % bpp != 0", rc, -EINVAL, o);
    fresh(&W1); hinfo.size = 120; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("stride*h > size", rc, -EINVAL, o);
    fresh(&W1); hinfo.size = 0; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("path1: a handle without a size (no write bound)", rc, -EINVAL, o);
    check("path1: size 0 refused before any map", count("ohMap") == 0);
    fresh(&W1); rcOhMap = -1; hinfo.fd = -1; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("path2: no fd", rc, -EINVAL, o);
    check("path2: no fd -> no mmap", count("mmap") == 0);
    fresh(&W1); rcOhMap = -1; hinfo.size = 0; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("path2: size 0", rc, -EINVAL, o);
    fresh(&W1); rcOhMap = -1; rcMmapErr = EACCES; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("path2: mmap EACCES", rc, -EACCES, o);
    check("path2: EACCES logged as SELinux", logged("avc denial"));
    fresh(&W1); rcOhMap = -1; rcMmapErr = ENOMEM; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("path2: mmap ENOMEM", rc, -EIO, o);
    fresh(&W1); rcOhMap = -1; rcSyncStart = -EIO; rc = lock(&A, &W1, 0, &o, dirty); failsClosed("path2: SYNC START fails", rc, -EIO, o);
    check("path2: SYNC START fails -> munmap before abort", idx("munmap") >= 0 && idx("munmap") < idx("abort"));
    fresh(&W1); rcOhMap = -1; lock(&A, &W1, 0, &o, dirty); calls.clear(); rcSyncEnd = -EIO;
    rc = unlockAndPost(&A, &W1);
    check("path2: SYNC END fails -> -EIO", rc == -EIO);
    check("path2: SYNC END fails -> munmap, Abort, NEVER Flush", idx("munmap") >= 0 && idx("munmap") < idx("abort") && count("flush") == 0 && count("abort") == 1);
    check("path2: SYNC END fails -> unlocked", !isLocked(&W1));
    fresh(&W1); lock(&A, &W1, 0, &o, dirty); calls.clear(); rcOhUnmap = -1;
    rc = unlockAndPost(&A, &W1);
    check("path1: Unmap fails -> -EIO, abort, no flush", rc == -EIO && count("abort") == 1 && count("flush") == 0 && !isLocked(&W1));
    fresh(&W1); lock(&A, &W1, 0, &o, dirty); calls.clear(); rcFlush = -3;
    rc = unlockAndPost(&A, &W1);
    check("Flush fails -> -EIO, abort once, unlocked", rc == -EIO && count("abort") == 1 && !isLocked(&W1));
    fresh(&W1); rcOhMap = -1; lock(&A, &W1, 0, &o, dirty); calls.clear(); rcMunmap = -EINVAL;
    rc = unlockAndPost(&A, &W1);
    check("path2: munmap fails -> -EIO, abort, no flush", rc == -EIO && count("abort") == 1 && count("flush") == 0);

    // ---- (3) formats ----
    fresh(&W1); setRequestedFormat(&W1, 2); curFormat = 11; hinfo.format = 11;   // RGBX, as perform passed it to OH
    rc = lock(&A, &W1, 0, &o, dirty);
    check("RGBX: served as RGBA_8888 (SET_FORMAT 12), reported RGBX", rc == 0 && curFormat == 12 && o.format == 2);
    for (int y = 0; y < 4; y++) for (int x = 0; x < 10; x++) { uint32_t* px = (uint32_t*)(mem.data() + y * 40) + x; *px = 0x00112233u; }
    unlockAndPost(&A, &W1);
    bool alphaOk = true, padOk = true;
    for (int y = 0; y < 4; y++) for (int x = 0; x < 10; x++) {
        uint32_t px = *((uint32_t*)(mem.data() + y * 40) + x);
        if (x < 8 && px != 0xFF112233u) alphaOk = false;
        if (x >= 8 && px != 0x00112233u) padOk = false;
    }
    check("RGBX: byte 3 forced to 0xFF on every written pixel", alphaOk);
    check("RGBX: the row padding is untouched (stride, not width)", padOk);
    check("RGBX: stickiness logged", logged("stays RGBA"));
    lock(&A, &W1, 0, &o, dirty); unlockAndPost(&A, &W1);
    check("RGBX: stickiness logged once", loggedCount("stays RGBA") == 1);
    fresh(&W1); setRequestedFormat(&W1, 1); lock(&A, &W1, 0, &o, dirty);
    for (int i = 0; i < 160; i += 4) *(uint32_t*)(mem.data() + i) = 0x00112233u;
    unlockAndPost(&A, &W1);
    check("RGBA: alpha not touched", *(uint32_t*)mem.data() == 0x00112233u);
    fresh(&W1); setRequestedFormat(&W1, 5);
    rc = lock(&A, &W1, 0, &o, dirty);
    check("BGRA: SET_FORMAT 20, reported BGRA", rc == 0 && curFormat == 20 && o.format == 5);
    unlockAndPost(&A, &W1);
    // YV12 (0x32315659): allocated as RGBA_8888, served with 16-aligned Y/V/U scratch, converted on unlock.
    fresh(&W1); setRequestedFormat(&W1, 0x32315659);
    for (int i = 0; i < 160; i += 4) *(uint32_t*)(mem.data() + i) = 0x11223344u;
    rc = lock(&A, &W1, 0, &o, dirty);
    check("YV12: lock ok, 16-aligned stride, format YV12", rc == 0 && curFormat == 12 && o.format == 0x32315659 && o.stride == 16 && o.bits != nullptr && o.bits != mem.data());
    {
        // Fill Y=81, V=240, U=90 (BT.601 red) in Android YV12 layout: Y [16*4], V [16*2], U [16*2].
        uint8_t* yv = static_cast<uint8_t*>(o.bits);
        memset(yv, 81, 16 * 4);
        memset(yv + 16 * 4, 240, 16 * 2);
        memset(yv + 16 * 4 + 16 * 2, 90, 16 * 2);
    }
    unlockAndPost(&A, &W1);
    {
        bool yvRedOk = true, yvPadOk = true;
        for (int y = 0; y < 4; y++) for (int x = 0; x < 10; x++) {
            uint32_t px = *((uint32_t*)(mem.data() + y * 40) + x);
            if (x < 8) {
                uint8_t r = px & 0xFFu, g = (px >> 8) & 0xFFu, b = (px >> 16) & 0xFFu, a = (px >> 24) & 0xFFu;
                if (r < 220 || g > 30 || b > 30 || a != 0xFFu) yvRedOk = false;
            } else if (px != 0x11223344u) {
                yvPadOk = false;
            }
        }
        check("YV12: converted BT.601 red into RGBA pixels with alpha 0xFF", yvRedOk);
        check("YV12: row padding untouched", yvPadOk);
    }
    fresh(&W1); setRequestedFormat(&W1, 4);   // RGB_565
    rc = lock(&A, &W1, 0, &o, dirty);
    check("RGB_565 refused before any request", rc == -EINVAL && count("request") == 0 && zeroOut(o));
    fresh(&W1); setRequestedFormat(&W1, 2); curFormat = 11; rcSetFormat = -1;
    rc = lock(&A, &W1, 0, &o, dirty);
    check("SET_FORMAT fails -> -EINVAL, no request", rc == -EINVAL && count("request") == 0);
    fresh(&W1); rcSetUsage = -1;
    rc = lock(&A, &W1, 0, &o, dirty);
    check("SET_USAGE fails -> -EIO, no request", rc == -EIO && count("request") == 0);

    // ---- (4) ownership ----
    fresh(&W1); lock(&A, &W1, 0, &o, dirty);
    check("locked: double lock -EBUSY", lock(&A, &W1, 0, &o, dirty) == -EBUSY);
    check("locked: a producer op -EBUSY", opBegin(&W1) == -EBUSY);
    check("locked: an EGL claim -EBUSY", claimEgl(&W1) == -EBUSY);
    calls.clear();
    check("locked: unlock by another holder -EINVAL, no OH call", unlockAndPost(&B, &W1) == -EINVAL && calls.empty());
    attach(&W1);   // a second wrapper of the same window
    check("second wrapper of the same window sees the lock", isLocked(&W1) && opBegin(&W1) == -EBUSY);
    attach(&W2);
    check("another window is independent", !isLocked(&W2) && opBegin(&W2) == 0);
    opEnd(&W2);
    check("another OH window object over the same producer shares the entry (surface id)", isLocked(&W3) && claimEgl(&W3) == -EBUSY);
    attach(&W0);
    check("a window without a surface id gets its own entry (pointer key)", !isLocked(&W0) && opBegin(&W0) == 0);
    opEnd(&W0); detach(&A, &W0);
    releaseEgl(&W1);   // a release without a claim
    check("EGL release without a claim leaves the CPU lock", isLocked(&W1));
    unlockAndPost(&A, &W1);
    fresh(&W1);
    check("unlock without a lock -EINVAL, no OH call", unlockAndPost(&A, &W1) == -EINVAL && calls.empty());
    check("EGL claim on a free window", claimEgl(&W1) == 0);
    check("EGL owns: lock -EBUSY, nothing requested", lock(&A, &W1, 0, &o, dirty) == -EBUSY && count("request") == 0 && zeroOut(o));
    releaseEgl(&W1);
    check("EGL released: lock ok", lock(&A, &W1, 0, &o, dirty) == 0);
    unlockAndPost(&A, &W1);
    check("op in flight: ok to begin on a free window", opBegin(&W1) == 0);
    check("op in flight: lock -EBUSY", lock(&A, &W1, 0, &o, dirty) == -EBUSY);
    opEnd(&W1);
    check("dequeued buffers outstanding: lock -EBUSY", lock(&A, &W1, 1, &o, dirty) == -EBUSY);
    check("op ended, none outstanding: lock ok", lock(&A, &W1, 0, &o, dirty) == 0);
    unlockAndPost(&A, &W1);

    // ---- (5) lifecycle ----
    fresh(&W1); lock(&A, &W1, 0, &o, dirty); calls.clear();
    onDisconnect(&W1);
    check("disconnect while locked (path 1): Unmap, then Abort, no Flush", idx("ohUnmap") >= 0 && idx("ohUnmap") < idx("abort") && count("flush") == 0 && !isLocked(&W1));
    check("after disconnect: lock -ENOTCONN", lock(&A, &W1, 0, &o, dirty) == -ENOTCONN);
    onConnect(&W1);
    calls.clear();
    rc = lock(&A, &W1, 0, &o, dirty);
    check("after connect: lock ok, usage set again (new CPU claim)", rc == 0 && count("setUsage") == 1);
    unlockAndPost(&A, &W1);
    fresh(&W1); rcOhMap = -1; lock(&A, &W1, 0, &o, dirty); calls.clear();
    onDisconnect(&W1);
    check("disconnect while locked (path 2): SYNC END, munmap, Abort", idx("syncEnd") >= 0 && idx("syncEnd") < idx("munmap") && idx("munmap") < idx("abort") && count("flush") == 0);
    fresh(&W1); lock(&A, &W1, 0, &o, dirty); calls.clear();
    detach(&A, &W1);
    check("holder destroyed while locked: unwound, entry gone", count("abort") == 1 && count("flush") == 0 && entryCount() == 0);
    // r3 Codex 1: the window stays busy until the departing holder's buffer is aborted
    fresh(&W1); attach(&W1); lock(&A, &W1, 0, &o, dirty); calls.clear();
    midLock = midOp = 0; midEntries = -1; abortHook = probeMidUndo;
    detach(&A, &W1);
    check("mid-undo: the other wrapper's LOCK -EBUSY (nothing requested)", midLock == -EBUSY && count("request") == 0);
    check("mid-undo: a producer op -EBUSY", midOp == -EBUSY);
    check("mid-undo: the entry is kept", midEntries == 1);
    check("after the undo: the window is free for the other wrapper", count("abort") == 1 && lock(&B, &W1, 0, &o, dirty) == 0);
    unlockAndPost(&B, &W1);
    fresh(&W1); lock(&A, &W1, 0, &o, dirty);
    midEntries = -1; abortHook = probeMidUndo;
    detach(&A, &W1);
    check("mid-undo of the last holder: the entry is not erased before the Abort returned", midEntries == 1);
    check("after the last holder's undo: the entry is erased", entryCount() == 0);
    // r4 Codex 2: an EGL claim mid-undo waits, then claims
    fresh(&W1); attach(&W1); lock(&A, &W1, 0, &o, dirty);
    claimBlockedDuringUndo = false; abortHook = claimDuringUndo;
    detach(&A, &W1);
    auto undone = std::chrono::steady_clock::now();
    claimer.join();
    check("mid-undo EGL claim: still waiting when the Abort returned", claimBlockedDuringUndo);
    check("mid-undo EGL claim: woken by the undo (well before kDrainMs)", claimLagMs(undone) < 250);
    check("mid-undo EGL claim: claimed once the undo is done", claimRc == 0 && entryCount() == 1);
    check("mid-undo EGL claim: the claim holds (LOCK -EBUSY under EGL)", lock(&B, &W1, 0, &o, dirty) == -EBUSY);
    releaseEgl(&W1);
    // ... also when the departing holder was the last: the drained entry is erased and the claim makes a new one
    fresh(&W1); lock(&A, &W1, 0, &o, dirty);
    claimBlockedDuringUndo = false; abortHook = claimDuringUndo;
    detach(&A, &W1);
    claimer.join();
    check("mid-undo EGL claim on the last holder's entry: waited, then claimed on a live entry",
          claimBlockedDuringUndo && claimRc == 0 && entryCount() == 1 && lock(&B, &W1, 0, &o, dirty) == -EBUSY);
    releaseEgl(&W1);
    check("... and released: entry gone", entryCount() == 0);
    // ... bounded: an undo that outlasts kDrainMs refuses the claim
    fresh(&W1); attach(&W1); lock(&A, &W1, 0, &o, dirty);
    claimWaitedMs = 0; abortHook = claimOutlastsUndo;
    detach(&A, &W1);
    check("an undo outlasting kDrainMs: the claim -EBUSY after waiting about kDrainMs",
          claimRc == -EBUSY && claimWaitedMs >= kDrainMs - 50 && claimWaitedMs < kDrainMs + 2000);
    check("an undo outlasting kDrainMs: logged", logged("still being undone"));
    check("after it: the window is claimable again", claimEgl(&W1) == 0);
    releaseEgl(&W1);
    detach(&B, &W1);   // the second wrapper's hold
    check("timeout case cleaned up", entryCount() == 0);
    reset(); attach(&W1); attach(&W1); detach(&A, &W1);
    check("entry stays while a holder remains", entryCount() == 1);
    detach(&A, &W1);
    check("entry goes with the last holder", entryCount() == 0);
    reset(); claimEgl(&W1); releaseEgl(&W1); releaseEgl(&W1);
    check("EGL claim/release attach and detach (double release harmless)", entryCount() == 0);
    reset(); attach(&W1); releaseEgl(&W1);
    check("an EGL release without a claim does not drop a wrapper's hold (r1 GLM 7)", entryCount() == 1);
    claimEgl(&W1); detach(&A, &W1);
    check("the wrapper gone, the EGL claim still holds the entry", entryCount() == 1 && lock(&A, &W1, 0, &o, dirty) == -EBUSY);
    releaseEgl(&W1);
    check("the last claim released: entry gone", entryCount() == 0);

    // ---- (6) the cost line (design §5) ----
    // path 1, RGBA, a 1000 us redraw: lock = request 100 + Map 10 + 1 clock read = 111; draw = 1000 + 1 = 1001;
    // alpha 0 (no pass); unmap = Unmap 3 + 1 = 4; flush = 7 + 1 = 8.  One frame redraws for 7000 us.
    fresh(&W1);
    auto frames = [&](int n, int drawUs, int slowAt) {
        for (int i = 0; i < n; i++) {
            lock(&A, &W1, 0, &o, dirty);
            fakeNow += (i == slowAt) ? 7000 : drawUs;
            unlockAndPost(&A, &W1);
        }
    };
    frames(kCostEvery - 1, 1000, 10);
    check("cost: no line before kCostEvery frames", loggedCount("cpu lock cost") == 0);
    frames(1, 1000, -1);
    check("cost: one line at kCostEvery frames", loggedCount("cpu lock cost") == 1);
    check("cost: path 1 avg / max per phase (draw avg (59*1001 + 7001) / 60 = 1101, max 7001)",
          logged("cpu lock cost path=oh_map frames=60 us avg/max: lock=111/111 draw=1101/7001 alpha=0/0 unmap=4/4 flush=8/8"));
    frames(kCostEvery, 1000, -1);
    check("cost: the count starts again after a line (max reset too)",
          loggedCount("cpu lock cost") == 2 && logged("lock=111/111 draw=1001/1001 alpha=0/0 unmap=4/4 flush=8/8"));
    // path 2: lock = request 100 + Map 10 (fails) + mmap 20 + SYNC START 5 + 1 = 136; unmap = SYNC END 2 + munmap 4 + 1 = 7
    fresh(&W1); rcOhMap = -1;
    frames(kCostEvery, 1000, -1);
    check("cost: path 2 line", logged("cpu lock cost path=dmabuf frames=60 us avg/max: lock=136/136 draw=1001/1001 alpha=0/0 unmap=7/7 flush=8/8"));
    // RGBX: the alpha pass is timed (1 clock read in the fake), the unmap still starts after it
    fresh(&W1); setRequestedFormat(&W1, 2); curFormat = 11; hinfo.format = 11;
    frames(kCostEvery, 1000, -1);
    check("cost: RGBX times the alpha pass, unmap measured after it", logged("alpha=1/1 unmap=4/4 flush=8/8"));
    // both paths in one window of frames
    fresh(&W1);
    frames(kCostEvery / 2, 1000, -1);
    rcOhMap = -1;
    frames(kCostEvery - kCostEvery / 2, 1000, -1);
    check("cost: both paths -> path=mixed, max over both", logged("cpu lock cost path=mixed frames=60 us avg/max: lock=123/136"));
    // a frame that fails to post does not count
    fresh(&W1);
    frames(kCostEvery - 1, 1000, -1);
    lock(&A, &W1, 0, &o, dirty); rcFlush = -3; unlockAndPost(&A, &W1); rcFlush = 0;
    check("cost: a failed Flush is not a posted frame", loggedCount("cpu lock cost") == 0);
    frames(1, 1000, -1);
    check("cost: the 60th posted frame logs", loggedCount("cpu lock cost") == 1);
    // per window: two windows count apart
    fresh(&W1); attach(&W2);
    frames(kCostEvery - 1, 1000, -1);
    lock(&A, &W2, 0, &o, dirty); unlockAndPost(&A, &W2);
    check("cost: counted per window", loggedCount("cpu lock cost") == 0);
    detach(&A, &W2);

    printf("passed=%d failed=%d\n", pass, fail);
    return fail == 0 ? 0 : 1;
}
'''


def blank_c_comments_and_literals(src):
    """src with every // and /* */ comment, and the contents of every string / char literal, replaced by spaces
    (newlines, quotes and lengths kept): only code is left for a scanner to see."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in '"\'':
            j = i + 1
            while j < n and src[j] != c and src[j] != '\n':
                j += 2 if src[j] == '\\' else 1
            j = min(j, n - 1)
            out.append(c + ''.join(ch if ch == '\n' else ' ' for ch in src[i + 1:j]) + src[j])
            i = j + 1
        elif src.startswith('//', i):
            j = src.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i))
            i = j
        elif src.startswith('/*', i):
            j = src.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(''.join(ch if ch == '\n' else ' ' for ch in src[i:j]))
            i = j
        else:
            out.append(c)
            i += 1
    return ''.join(out)


GLUE_CACHE_START = 'static pthread_mutex_t g_bridge_lock = PTHREAD_MUTEX_INITIALIZER;'
GLUE_CACHE_LAST = 'static void glue_owner_release(void *ohwin)'
GLUE_CACHED = ('g_anw_get_oh', 'g_owner_claim', 'g_owner_release')
_LOCK_EVENT = re.compile(r'pthread_mutex_(lock|unlock)\s*\(\s*&\s*g_bridge_lock\s*\)|\b[A-Za-z_]\w*\b')
_LOCK_STMT = re.compile(r'^\s*pthread_mutex_(?:lock|unlock)\s*\(\s*&\s*g_bridge_lock\s*\)\s*;\s*$')


def glue_cache_problems(g):
    """r1 Codex 3 for the #277 lookups (retried until they resolve, published under g_bridge_lock): from the
    g_bridge_lock definition through glue_owner_release (the claim / release wrappers included), comments and literal
    contents blanked, every touch of a file-scope static declared there -- the three cached pointers, the kept handle,
    any flag of any type -- lies between a g_bridge_lock lock and the next unlock, or in a *_locked helper, whose every
    call is itself under the lock.  Each cached pointer is touched at least once.  A lock / unlock is a statement of its
    own at the function body's top level (never conditional, never in a nested block), and the section has no goto.
    Returns the problems found (empty: none).

    Known limits (static and line-oriented, by design): statics are discovered by `static ... name;` lines at column 0,
    functions by a signature line followed by `{` / `}` at column 0 (the glue's brace style); code that leaves that
    shape is reported or missed rather than parsed."""
    g = blank_c_comments_and_literals(g)
    a = g.find(GLUE_CACHE_START)
    last = g.find(GLUE_CACHE_LAST)
    if a < 0 or last < a:
        return ['section markers not found (%r .. %r)' % (GLUE_CACHE_START, GLUE_CACHE_LAST)]
    end = g.find('\n}\n', last)
    if end < 0:
        return ['end of glue_owner_release not found']
    sec = g[a:end + 3]
    statics = set()
    for m in re.finditer(r'^static\s+[^;(){}=]*?\b([A-Za-z_]\w*)\s*(?:=[^;]*)?;', sec, re.M):
        if m.group(1) != 'g_bridge_lock':
            statics.add(m.group(1))
    problems = ['%s is not a file-scope static of this section' % c for c in GLUE_CACHED if c not in statics]
    if re.search(r'\bgoto\b', sec):
        problems.append('goto in the lookup section')
    locked_fns = set(re.findall(r'^static\b[^;{]*\b(\w+_locked)\s*\(', sec, re.M))
    touches = dict.fromkeys(statics, 0)
    held, sig_locked, depth, prev = False, False, 0, ''
    for ln in sec.splitlines():
        st = ln.strip()
        if st:
            before, prev = prev, st
        if depth == 0:
            if re.match(r'^static\s+[^;=]*\b[A-Za-z_]\w*\s*\([^;]*\)\s*$', ln):
                sig_locked = re.search(r'\b\w+_locked\s*\(', ln) is not None
                continue
            if re.match(r'^static\b', ln):
                continue            # a declaration
            if ln == '{':
                depth, held = 1, sig_locked
            continue
        if ln == '}' and depth == 1:
            if held and not sig_locked:
                problems.append('g_bridge_lock still held at the end of a function')
            depth, held, sig_locked = 0, False, False
            continue
        for m in _LOCK_EVENT.finditer(ln):
            if m.group(1):
                # the line before ends a statement or a block: no unbraced if / else / while / for governs this one
                if depth != 1 or not _LOCK_STMT.match(ln) or not before.endswith((';', '{', '}')):
                    problems.append('g_bridge_lock %s is not a top-level statement of its own: %s' % (m.group(1), st))
                if m.group(1) == 'lock':
                    if held:
                        problems.append('g_bridge_lock taken twice: %s' % st)
                    held = True
                else:
                    if not held:
                        problems.append('g_bridge_lock released while not held: %s' % st)
                    held = False
            elif m.group(0) in touches:
                touches[m.group(0)] += 1
                if not held:
                    problems.append('%s touched without g_bridge_lock: %s' % (m.group(0), st))
            elif m.group(0) in locked_fns and not held:
                problems.append('%s called without g_bridge_lock: %s' % (m.group(0), st))
        depth += ln.count('{') - ln.count('}')
        if depth < 1:
            problems.append('unbalanced braces in a function body: %s' % st)
            depth = 1
    problems += ['%s is never touched' % c for c in GLUE_CACHED if c in touches and touches[c] == 0]
    if 'glue_keep_handle_locked' not in locked_fns:
        problems.append('glue_keep_handle_locked not found')
    return problems


def static_checks(b=None, g=None):
    fails, n = [], 0
    b = BRIDGE.read_text() if b is None else b
    def chk(what, ok):
        nonlocal n
        n += 1
        if not ok:
            fails.append(what)
    perform = b[b.find('int aanw_perform('):]
    lock_case = perform[perform.find('case NATIVE_WINDOW_LOCK:', perform.find('switch (op)')):][:1500]
    chk('aanw_perform NATIVE_WINDOW_LOCK does not call oh_cpu::lock', 'oh_cpu::lock(' in lock_case)
    chk('aanw_perform UNLOCK_AND_POST does not call oh_cpu::unlockAndPost', 'oh_cpu::unlockAndPost(' in perform)
    chk('aanw_perform still answers LOCK with -ENOSYS somewhere', 'not implemented - returning -ENOSYS' not in perform)
    for fn in ('int aanw_dequeueBuffer(', 'int aanw_queueBuffer(', 'int aanw_cancelBuffer('):
        body = b[b.find(fn):b.find('\n}\n', b.find(fn))]
        chk('%s does not go through oh_cpu::opBegin' % fn, 'oh_cpu::opBegin(' in body and 'oh_cpu::opEnd(' in body)
    chk('oh_anw_wrap does not attach to the registry', 'oh_cpu::attach(' in b[b.find('struct ANativeWindow* oh_anw_wrap('):])
    chk('oh_anw_destroy does not detach from the registry', 'oh_cpu::detach(' in b[b.find('void oh_anw_destroy('):])
    chk('oh_anw_abandon does not unwind through the registry', 'oh_cpu::onDisconnect(' in b[b.find('void oh_anw_abandon('):])
    chk('the bridge does not export oh_anw_owner_claim_egl / release', 'oh_anw_owner_claim_egl' in b and 'oh_anw_owner_release_egl' in b)
    g = GLUE.read_text() if g is None else g
    create = g[g.find('eglCreateWindowSurface(EGLDisplay dpy'):]
    chk('glue eglCreateWindowSurface does not claim', 'oh_anw_owner_claim_egl' in g and 'glue_owner_claim' in create[:3000])
    chk('glue: an unresolved claim entry is not a refusal (GLM r4 B1)', re.search(r'if \(!?fn\b.*\)\s*\{?[^}]*return -1', g, re.S) is not None
        or 'unresolved -> refused' in g)
    chk('glue eglDestroySurface does not release', 'glue_owner_release' in g[g.find('eglDestroySurface(EGLDisplay dpy'):][:2000])
    o = OWNER.read_text()
    att = o[o.find('void attach(void* w) {'):o.find('static void dropHolder(')]
    clm = o[o.find('int claimEgl(void* w) {'):o.find('void releaseEgl(void* w) {')]
    drp = o[o.find('static void dropHolder('):o.find('void detach(const void* who, void* w) {')]
    for name, body in (('attach', att), ('claimEgl', clm), ('dropHolder', drp)):
        r, m = body.find('std::lock_guard<std::mutex> rl(g_regLock);'), body.find('->m);')
        chk('%s does not take g_regLock before the entry lock (r1 GLM 2: no count on an entry being erased)' % name, 0 <= r < m)
    released = drp.find('}   // both locks released')
    chk('dropHolder undoes a buffer while holding the registry lock (r2 Codex 2: unwind after both locks are released)',
        released > 0 and 'unwindHeld(' not in drp and drp.find('unwindBuffer(w, toUndo') > released)
    after = drp[drp.find('unwindBuffer(w, toUndo'):]
    chk('dropHolder does not re-take g_regLock -> entry after the undo to free the window and decide the erase again (r3 Codex 1)',
        0 <= after.find('std::lock_guard<std::mutex> rl(g_regLock);') < after.find('->m);') < after.find('e->draining--;')
        < after.find('g_reg.erase(it);'))
    chk('the owner module calls back into the bridge (would reverse eglLock -> g_regLock)', 'eglLock' not in o and 'oh_anw_' not in o)
    chk('dropHolder does not wake a waiting EGL claim when the undo is done (r4 Codex 2)',
        0 <= after.find('e->draining--;') < after.find('e->drained.notify_all();') < after.find('g_reg.erase(it);'))
    rel = clm.find('}   // both locks released: the wait holds the entry\'s m only')
    chk('claimEgl waits on drained while holding g_regLock, or does not start again from the registry (r4 Codex 2)',
        0 < rel < clm.find('e->drained.wait_until(') and 'for (;;) {' in clm and clm.find('for (;;) {') < clm.find('std::lock_guard<std::mutex> rl(g_regLock);'))
    chk('dropHolder does not erase under the entry lock', 'g_reg.erase(it);' in drp and drp.find('g_reg.erase(it);') > drp.find('->m);'))
    chk('a handle without a size is accepted (r1 Codex 1)', '&& hi.size > 0 && (int64_t)hi.stride * hi.height <= (int64_t)hi.size' in o)
    chk('the BufferHandle layout static_assert is missing (DESIGN §0)', 'static_assert(offsetof(BufferHandle, fd) == 0' in o)
    chk('the cost line has no real monotonic clock (design §5)', 'clock_gettime(CLOCK_MONOTONIC, &ts);' in o
        and re.search(r'realSurfaceId,\s*realNowUs\};', o) is not None)
    # r1 Codex 3: a lookup cache must not be an unsynchronised flag (see glue_cache_problems).
    gp = glue_cache_problems(g)
    chk('glue: a lookup cache is read or written outside g_bridge_lock (r1 Codex 3): %s' % '; '.join(gp), not gp)
    des = g[g.find('eglDestroySurface(EGLDisplay dpy'):][:1500]
    chk('glue: a destroy does not release once per cleared claimed record (r1 Codex 6)', 'for (i = 0; i < n; i++) glue_owner_release(claimed[i]);' in des)
    full = create[create.find('!glue_record_binding(pass, created, 1)'):][:600]
    chk('glue: a full table gives the claim back (r1 Codex 4: kept, fail closed)', 'glue_owner_release' not in full.split('}')[0])
    cn = b[b.find('case NATIVE_WINDOW_API_CONNECT:', b.find('int aanw_perform(')):][:1600]
    chk('bridge: an EGL connect does not take the wrapper\'s EGL claim (r1 Codex 5)', 'api == NATIVE_WINDOW_API_EGL' in cn and 'oh_cpu::claimEgl(a->oh)' in cn)
    # eglLock's lifetime (r4 Codex 1): it is taken only by perform(API_CONNECT / API_DISCONNECT, NATIVE_WINDOW_API_EGL)
    # and by oh_anw_destroy, which runs from the final decRef.  Every EGL connect / disconnect caller holds a reference
    # across the call (AOSP 17 r1): libEGL eglCreateWindowSurfaceTmpl (egl_platform_entries.cpp:701-760, the caller's
    # window), egl_surface_t::disconnect (egl_object.cpp:85-93, its incStrong :72, decStrong :79 after),
    # eglSwapBuffers (:1407, the surface's ref); libvulkan swapchain.cpp:788-845 / 1982-1990 (sp<ANativeWindow> :317);
    # hwui VulkanSurface.cpp:83 / 356 (sp mNativeWindow, VulkanSurface.h:130).  perform reads a->oh and the
    # counters as well, so a caller without a reference would be a use-after-free on every op; it is the
    # ANativeWindow contract, not something eglLock adds.  No incRef / decRef pair around the perform body.
    def under_egl_lock(body, call, flag):
        # the claim / release and the flag change sit inside one std::lock_guard on a->eglLock (r3 Codex 2)
        g = body.find('std::lock_guard<std::mutex> el(a->eglLock);')
        if g < 0:
            return False
        scope = body[g:]
        depth, end = 0, len(scope)
        for i, ch in enumerate(scope):
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth < 0:
                    end = i
                    break
        scope = scope[:end]
        return call in scope and flag in scope and scope.find(call) < scope.find(flag)
    chk('bridge: the wrapper\'s EGL flag is not a plain bool under a per-wrapper mutex (r3 Codex 2)',
        re.search(r'std::mutex\s+eglLock;\s*\n\s*bool\s+eglConnected;', b) is not None and 'eglConnected.' not in b
        and 'new (&a->eglLock)' in b and 'a->eglLock.~mutex();' in b)
    chk('bridge: an EGL connect does not claim and set the flag under eglLock, once per wrapper (r2 / r3 Codex)',
        under_egl_lock(cn, 'oh_cpu::claimEgl(a->oh)', 'if (rc == 0) a->eglConnected = true;') and 'if (!a->eglConnected) {' in cn)
    dc = b[b.find('case NATIVE_WINDOW_API_DISCONNECT:', b.find('int aanw_perform(')):][:2600]
    chk('bridge: an EGL disconnect does not give the claim back, or marks the CPU disconnected',
        'oh_cpu::releaseEgl(a->oh)' in dc and re.search(r'if \(api == NATIVE_WINDOW_API_EGL\) \{.*?\} else \{\s*oh_cpu::onDisconnect\(a->oh\);', dc, re.S))
    chk('bridge: an EGL disconnect does not release and clear the flag under eglLock (r3 Codex 2)',
        under_egl_lock(dc, 'oh_cpu::releaseEgl(a->oh)', 'a->eglConnected = false;'))
    ds = b[b.find('void oh_anw_destroy('):][:1200]
    chk('bridge: destroy does not give back an EGL connect claim under eglLock (r3 Codex 2)',
        under_egl_lock(ds, 'oh_cpu::releaseEgl(a->oh)', 'a->eglConnected = false;') and ds.find('eglLock') < ds.find('oh_cpu::detach('))
    e = EGLAD.read_text()
    chk('OHEglSurfaceAdapter does not claim / release', 'oh_cpu::claimEgl(' in e and 'oh_cpu::releaseEgl(' in e)
    p = SURFACE_PATCH.read_text()
    lk = p[p.find('static jlong nativeLockCanvas('):][:3500]
    chk('nativeLockCanvas adapter branch does not lock through perform(NATIVE_WINDOW_LOCK)', 'perform(anw, NATIVE_WINDOW_LOCK, &buffer' in lk)
    chk('nativeLockCanvas adapter branch does not take the Java reference nativeRelease gives back', 'ohAcquireWindow(nativeObject)' in lk)
    chk('the bridge does not export oh_anw_acquire (the counterpart of oh_anw_release)', 'void oh_anw_acquire(void* window)' in b)
    chk('nativeLockCanvas adapter branch lost its IllegalArgumentException', 'IllegalArgumentException' in lk)
    ul = p[p.find('static void nativeUnlockCanvasAndPost('):][:2500]
    chk('nativeUnlockCanvasAndPost adapter branch does not post through perform(NATIVE_WINDOW_UNLOCK_AND_POST)', 'perform(anw, NATIVE_WINDOW_UNLOCK_AND_POST)' in ul)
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


def run(owner_src, cxx, quiet=False):
    """-> (passed, failed, lines)"""
    lines = []
    if cxx is None:
        return 0, 0, ['SKIP behaviour: no C++ compiler']
    san = sanitize_flags(cxx)
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / 'oh_window_owner.h').write_text((JNI / 'oh_window_owner.h').read_text())
        (Path(td) / 'oh_window_owner.cpp').write_text(owner_src)
        (Path(td) / 'driver.cpp').write_text(DRIVER)
        r = subprocess.run([cxx, '-std=c++17', '-g', '-Wall', '-Wextra', '-Wno-unused-parameter', '-DOH_WINDOW_OWNER_HOST_TEST',
                            '-pthread', '-I', td] + san + [str(Path(td) / 'driver.cpp'), str(Path(td) / 'oh_window_owner.cpp'),
                                               '-o', str(Path(td) / 't')], capture_output=True, text=True)
        if r.returncode != 0:
            return 0, 1, ['FAIL build: ' + r.stderr[-1500:]]
        env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=0:exitcode=23', UBSAN_OPTIONS='print_stacktrace=1')
        try:
            r = subprocess.run([str(Path(td) / 't')], capture_output=True, text=True, timeout=60, env=env)
        except subprocess.TimeoutExpired:
            return 0, 1, ['FAIL behaviour binary timed out (a hang counts as a failure)']
    lines += [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    p, f = (int(m.group(1)), int(m.group(2))) if m else (0, 1)
    if r.returncode not in (0, 1):
        f += 1
        lines.append('FAIL behaviour binary rc=%d %s' % (r.returncode, (r.stderr.strip().splitlines() or [''])[0][:200]))
    return p, f, lines


MUTATIONS = [
    ('skip SYNC END on unlock', '        int erc = g_ops.dmaSync(h.fd, kSyncEnd | kSyncRw);\n        h.syncStarted = false;', '        int erc = 0;\n        h.syncStarted = false;'),
    ('flush after a failed SYNC END', '            unwindHeld(w, e.get(), "SYNC END failed");\n            return -EIO;', '            (void)0;'),
    ('munmap before SYNC END in the unwind', '        if (h.syncStarted) endRc = g_ops.dmaSync(h.fd, kSyncEnd | kSyncRw);\n        if (h.va) unRc = g_ops.munmapFd(h.va, h.mapLen);',
     '        if (h.va) unRc = g_ops.munmapFd(h.va, h.mapLen);\n        if (h.syncStarted) endRc = g_ops.dmaSync(h.fd, kSyncEnd | kSyncRw);'),
    ('path 2 maps a handle without an fd', '    if (hi.fd < 0) {', '    if (false) {'),
    ('no SYNC START', '    int src = g_ops.dmaSync(hi.fd, kSyncStart | kSyncRw);', '    int src = 0;'),
    ('alpha pass walks by width, not stride', 'for (int32_t y = 0; y < height; ++y, row += strideBytes) {', 'for (int32_t y = 0; y < height; ++y, row += width * 4) {'),
    ('alpha pass writes the padding too', '        for (int32_t x = 0; x < width; ++x) px[x] |= 0xFF000000u;', '        for (int32_t x = 0; x < strideBytes / 4; ++x) px[x] |= 0xFF000000u;'),
    ('RGBX not forced opaque', '        forceOpaque(h.va, h.width, h.height, h.stride);\n', ''),
    ('RGBX allocated as RGBX', '        case kAndroidRgbx: *forceAlpha = true; return kOhRgba;', '        case kAndroidRgbx: *forceAlpha = true; return 11;'),
    ('no abort when Flush fails', '        unwindHeld(w, e.get(), "Flush failed");', '        e->held = Held(); e->hasHeld = false;'),
    ('fence not waited', '    int wrc = g_ops.waitFence(fence, kFenceMs);', '    int wrc = 0;'),
    ('handle format not checked', ' && hi.format == ohFmt && hi.width > 0', ' && hi.width > 0'),
    ('byte stride reported as pixels', '    out->stride = hi.stride / bpp;', '    out->stride = hi.stride;'),
    ('stride divisibility not checked', ' && hi.stride % bpp == 0\n', '\n'),
    ('stride*h vs size not checked', ' && (int64_t)hi.stride * hi.height <= (int64_t)hi.size;   // the write bound', ';   // the write bound'),
    ('producer op not refused while locked', '    if (e->hasHeld || e->draining > 0) return -EBUSY;\n    e->opsInFlight++;', '    if (e->draining > 0) return -EBUSY;\n    e->opsInFlight++;'),
    ('EGL claim not refused while locked', '            if (e->hasHeld) {\n                logf(1, "EGL claim refused', '            if (false) {\n                logf(1, "EGL claim refused'),
    ('lock ignores the EGL owner', 'if (e->eglClaims > 0 || e->api == API_EGL || e->opsInFlight > 0 || outstanding > 0) {', 'if (e->opsInFlight > 0 || outstanding > 0) {'),
    ('lock ignores outstanding dequeues', ' || outstanding > 0) {', ') {'),
    ('lock after disconnect allowed', '    if (e->disconnected) return -ENOTCONN;\n', ''),
    ('disconnect does not unwind', '    unwindHeld(w, e.get(), "disconnect");\n', ''),
    ('holder destroyed: no unwind', '    unwindBuffer(w, toUndo, "holder destroyed");\n', ''),
    ('mid-undo: lock not refused (r3 Codex 1)', '    if (e->hasHeld || e->draining > 0) return -EBUSY;\n    if (e->eglClaims > 0', '    if (e->hasHeld) return -EBUSY;\n    if (e->eglClaims > 0'),
    ('mid-undo: producer op not refused (r3 Codex 1)', '    if (e->hasHeld || e->draining > 0) return -EBUSY;\n    e->opsInFlight++;', '    if (e->hasHeld) return -EBUSY;\n    e->opsInFlight++;'),
    ('mid-undo: EGL claim taken while the buffer is still being undone (r3 Codex 1)', '            if (e->draining == 0) {\n                e->eglClaims++;',
     '            if (true) {\n                e->eglClaims++;'),
    ('mid-undo: EGL claim refused at once, no wait (r4 Codex 2)', '        std::unique_lock<std::mutex> l(e->m);\n        if (!e->drained.wait_until(l, deadline, [&e] { return e->draining == 0; })) {',
     '        std::unique_lock<std::mutex> l(e->m);\n        if (true) {'),
    ('mid-undo: the waiting claim is never woken (r4 Codex 2)', '    if (e->draining == 0) e->drained.notify_all();', ''),
    ('mid-undo: the claim waits without a bound (r4 Codex 2)', '    const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(kDrainMs);',
     '    const auto deadline = std::chrono::steady_clock::now() + std::chrono::hours(1);'),
    ('mid-undo: after the wait the claim lands on the drained entry, not the mapped one (r4 Codex 2)',
     '            logf(1, "EGL claim refused: a destroyed holder\'s CPU buffer still being undone after %d ms", kDrainMs);\n            return -EBUSY;\n        }\n',
     '            logf(1, "EGL claim refused: a destroyed holder\'s CPU buffer still being undone after %d ms", kDrainMs);\n            return -EBUSY;\n        }\n        e->eglClaims++; e->attached++; e->api = API_EGL; return 0;\n'),
    ('mid-undo: the window is not marked (r3 Codex 1)', '            e->hasHeld = false;\n            e->draining++;\n', '            e->hasHeld = false;\n'),
    ('mid-undo: the entry is erased while draining (r3 Codex 1)', '        if (e->attached == 0 && e->eglClaims == 0 && !e->hasHeld && e->draining == 0) g_reg.erase(it);\n    }   // both locks released',
     '        if (e->attached == 0 && e->eglClaims == 0 && !e->hasHeld) g_reg.erase(it);\n    }   // both locks released'),
    ('after the undo: the mark is never cleared (r3 Codex 1)', '    if (e->draining > 0) e->draining--;\n', ''),
    ('after the undo: no second erase decision (r3 Codex 1)', '    if (e->draining == 0) e->drained.notify_all();   // a waiting EGL claim retries from the registry (r4 Codex 2)\n    if (e->attached == 0 && e->eglClaims == 0 && !e->hasHeld && e->draining == 0) g_reg.erase(it);',
     '    if (e->draining == 0) e->drained.notify_all();   // a waiting EGL claim retries from the registry (r4 Codex 2)'),
    ('holder destroyed: the buffer is undone under the locks but stays in the entry', '            toUndo = e->held;\n            e->held = Held();\n            e->hasHeld = false;\n',
     '            toUndo = e->held;\n'),
    ('unlock by another holder accepted', '    if (!e->hasHeld || e->held.who != who) return -EINVAL;', '    if (!e->hasHeld) return -EINVAL;'),
    ('usage not set', '        int urc = g_ops.setUsage(w, kLockUsage);', '        int urc = 0;'),
    ('dirty not set to the whole buffer', '    if (dirty) { dirty[0] = 0; dirty[1] = 0; dirty[2] = hi.width; dirty[3] = hi.height; }', ''),
    ('out not zeroed up front', '    if (out) memset(out, 0, sizeof(*out));\n', ''),
    ('a failed SET_FORMAT goes on', '            logf(2, "cpu lock: SET_FORMAT %d failed rc=%d", ohFmt, frc);\n            return -EINVAL;', '            logf(2, "cpu lock: SET_FORMAT %d failed rc=%d", ohFmt, frc);'),
    ('565 served', '        default:           return -1;', '        default:           return kOhRgba;'),
    ('path logged once only', '        if (e->lastPath != PATH_OH_MAP) { e->lastPath = PATH_OH_MAP; logf(0, "cpu lock map path=oh_map"); }',
     '        if (e->lastPath == PATH_NONE) { e->lastPath = PATH_OH_MAP; logf(0, "cpu lock map path=oh_map"); }'),
    ('a handle without a size passes on the Map path (r1 Codex 1)', '&& hi.size > 0 && (int64_t)hi.stride * hi.height <= (int64_t)hi.size;',
     '&& (hi.size <= 0 || (int64_t)hi.stride * hi.height <= (int64_t)hi.size);'),
    ('an EGL release without a claim drops a holder (r1 GLM 7)', '        if (e->eglClaims == 0) return;   // nothing claimed', '        // nothing claimed'),
    ('a released EGL claim keeps the entry forever', '        if (e->attached == 0 && e->eglClaims == 0 && !e->hasHeld && e->draining == 0) g_reg.erase(it);\n    }   // both locks released',
     '    }   // both locks released'),
    ('cost: never logged (design §5)', '    if (++c.n < kCostEvery) return;', '    if (++c.n < kCostEvery || true) return;'),
    ('cost: count not started again after a line', '         avg(COST_ALPHA), mx(COST_ALPHA), avg(COST_UNMAP), mx(COST_UNMAP), avg(COST_FLUSH), mx(COST_FLUSH));\n    c = Cost();',
     '         avg(COST_ALPHA), mx(COST_ALPHA), avg(COST_UNMAP), mx(COST_UNMAP), avg(COST_FLUSH), mx(COST_FLUSH));\n    c.n = 0;'),
    ('cost: max never kept', '        if (us[i] > c.max[i]) c.max[i] = us[i];', ''),
    ('cost: lock phase from after the request', '    h.lockUs = h.lockedAt - t0;', '    h.lockUs = h.lockedAt - t0 - 100;'),
    ('cost: alpha pass not timed', '        alphaUs = g_ops.nowUs() - u0;', '        g_ops.nowUs();'),
    ('cost: unmap includes the alpha pass', 'u2 - (u0 + alphaUs), u3 - u2};', 'u2 - u0, u3 - u2};'),
    ('cost: a failed Flush counts', '    const uint64_t u2 = g_ops.nowUs();\n    int frc = g_ops.flushFull(w, h.buf);\n    if (frc != 0) {\n        unwindHeld(w, e.get(), "Flush failed");\n        return -EIO;\n    }',
     '    const uint64_t u2 = g_ops.nowUs();\n    int frc = g_ops.flushFull(w, h.buf);\n    if (frc != 0) {\n        const uint64_t f[COST_PHASES] = {}; addCost(e.get(), path, f);\n        unwindHeld(w, e.get(), "Flush failed");\n        return -EIO;\n    }'),
    ('cost: mixed paths reported as the first', '    else if (c.path != path) c.path = -1;\n', ''),
    ('cost: path taken after the unmap cleared it', '    const int path = h.path;\n', '    const int path = PATH_NONE;\n'),
    # (r1: "EGL release clears the CPU lock" dropped -- unreachable: a release without a claim returns before it, and a
    # claim never coexists with a locked CPU buffer, since LOCK refuses under EGL ownership)
]

# Bridge EGL claim paths (r3 Codex 2): static only -- each must fail a static check.
BRIDGE_MUTATIONS = [
    ('connect: back to the CAS + rollback', '                std::lock_guard<std::mutex> el(a->eglLock);\n                if (!a->eglConnected) {',
     '                if (!a->eglConnected) {'),
    ('connect: flag set before the claim, cleared on refusal', '                    rc = oh_cpu::claimEgl(a->oh);\n                    if (rc == 0) a->eglConnected = true;',
     '                    a->eglConnected = true;\n                    rc = oh_cpu::claimEgl(a->oh);\n                    if (rc != 0) a->eglConnected = false;'),
    ('disconnect: release outside eglLock', '                    std::lock_guard<std::mutex> el(a->eglLock);\n                    if (a->eglConnected) {\n                        oh_cpu::releaseEgl',
     '                    if (a->eglConnected) {\n                        oh_cpu::releaseEgl'),
    ('destroy: release outside eglLock', '            std::lock_guard<std::mutex> el(a->eglLock);\n            if (a->eglConnected) {\n                oh_cpu::releaseEgl(a->oh);\n                a->eglConnected = false;\n            }\n        }\n        oh_cpu::detach',
     '            if (a->eglConnected) {\n                oh_cpu::releaseEgl(a->oh);\n                a->eglConnected = false;\n            }\n        }\n        oh_cpu::detach'),
    ('eglLock never constructed', '    new (&a->eglLock)           std::mutex();\n', ''),
    ('eglLock never destroyed', '    a->eglLock.~mutex();\n', ''),
]


# The T25 / #277 lookup caches (r1 Codex 3; Copilot's Codex delta at 27f89c29): static only -- each must fail
# glue_cache_problems.  (name, old, new[, old2, new2]): every pair is applied.
GLUE_MUTATIONS = [
    ('get_oh fast path: lock commented out', '    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;',
     '    // pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;'),
    ('get_oh fast path: lock in a block comment', '    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;',
     '    /* pthread_mutex_lock(&g_bridge_lock); */\n    fn = g_anw_get_oh;'),
    ('claim wrapper: unlocked fast path', '    owner_release_t release;\n    glue_owner_fns(&claim, &release);\n    if (claim == NULL',
     '    owner_release_t release;\n    if (g_owner_claim != NULL) return g_owner_claim(ohwin) == 0 ? 0 : -1;\n'
     '    glue_owner_fns(&claim, &release);\n    if (claim == NULL'),
    ('release wrapper: unlocked fast path', '    glue_owner_fns(&claim, &release);\n    if (release != NULL) release(ohwin);',
     '    if (g_owner_release != NULL) { g_owner_release(ohwin); return; }\n'
     '    glue_owner_fns(&claim, &release);\n    if (release != NULL) release(ohwin);'),
    ('a failed-lookup flag read before the lock', 'static int g_owner_said;\n',
     'static int g_owner_said;\nstatic volatile unsigned char g_owner_failed;\n',
     '    int say = 0;\n\n    pthread_mutex_lock(&g_bridge_lock);\n    *claim = g_owner_claim;',
     '    int say = 0;\n\n    if (g_owner_failed) return;\n    pthread_mutex_lock(&g_bridge_lock);\n    *claim = g_owner_claim;'),
    ('said flag set outside the lock', '    pthread_mutex_unlock(&g_bridge_lock);\n    if (to_close != NULL) {\n        dlclose(to_close);\n    }\n    if (say) {\n        GLUE_LOGE(',
     '    pthread_mutex_unlock(&g_bridge_lock);\n    g_owner_said = 1;\n    if (to_close != NULL) {\n        dlclose(to_close);\n    }\n    if (say) {\n        GLUE_LOGE('),
    ('keep-handle helper called without the lock', '        g_owner_release = r;\n        to_close = glue_keep_handle_locked(h);\n    } else {\n        to_close = h;\n    }\n',
     '        g_owner_release = r;\n    } else {\n        to_close = h;\n    }\n    pthread_mutex_unlock(&g_bridge_lock);\n'
     '    to_close = glue_keep_handle_locked(h);\n    pthread_mutex_lock(&g_bridge_lock);\n'),
    ('end marker renamed', 'static void glue_owner_release(void *ohwin)\n', 'static void glue_owner_drop(void *ohwin)\n'),
    ('owner publish outside the lock', '    pthread_mutex_lock(&g_bridge_lock);\n    if ((g_owner_claim == NULL',
     '    if ((g_owner_claim == NULL'),
    ('get_oh fast path: conditional lock', '    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;',
     '    if (say) pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;'),
    ('get_oh fast path: conditional lock, unbraced on the line before', '    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;',
     '    if (say)\n        pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;'),
    ('get_oh fast path: lock in a braced conditional', '    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;\n    pthread_mutex_unlock(&g_bridge_lock);',
     '    if (say) {\n        pthread_mutex_lock(&g_bridge_lock);\n    }\n    fn = g_anw_get_oh;\n    pthread_mutex_unlock(&g_bridge_lock);'),
    ('get_oh fast path: goto around the lock', '    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;',
     '    if (say) goto read;\n    pthread_mutex_lock(&g_bridge_lock);\nread:\n    fn = g_anw_get_oh;'),
    ('get_oh fast path: the lock only in a string', '    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;',
     '    GLUE_LOGI("pthread_mutex_lock(&g_bridge_lock);");\n    fn = g_anw_get_oh;'),
]


def main():
    cxx = shutil.which('clang++') or shutil.which('g++')
    if cxx is None and '--require-cxx' in sys.argv:
        print('no C++ compiler')
        sys.exit(3)
    n, sf = static_checks()
    for f in sf:
        print('FAIL static: ' + f)
    src = OWNER.read_text()
    p, f, lines = run(src, cxx)
    for l in lines:
        print(l)
    p += n - len(sf)
    f += len(sf)
    # The lookup-cache check proves it can fail on every run (static, cheap): each GLUE_MUTATIONS entry must fail it.
    gsrc = GLUE.read_text()
    for name, *edits in GLUE_MUTATIONS:
        mg, why = gsrc, None
        for old, new in zip(edits[::2], edits[1::2]):
            if mg.count(old) != 1:
                why = 'text not unique: %d' % mg.count(old)
                break
            mg = mg.replace(old, new)
        if why is None:
            gp = glue_cache_problems(mg)
            why = None if gp else 'not caught'
            if gp:
                print('glue mutant caught: %s  <- %s' % (name, gp[0][:160]))
        if why is None:
            p += 1
        else:
            f += 1
            print('FAIL static: glue mutant %s: %s' % (name, why))
    print('passed=%d failed=%d' % (p, f))
    rc = 0 if f == 0 else 1
    if '--selftest-mutations' in sys.argv and rc == 0 and cxx:
        survived = 0
        for name, old, new in MUTATIONS:
            if src.count(old) != 1:
                print('MUTATION BROKEN   %s (text not unique: %d)' % (name, src.count(old)))
                survived += 1
                continue
            mp, mf, ml = run(src.replace(old, new), cxx)
            if mf:
                print('MUTATION KILLED   %s  <- %s' % (name, ml[0][:200] if ml else '?'))
            else:
                survived += 1
                print('MUTATION SURVIVED %s' % name)
        bsrc = BRIDGE.read_text()
        for name, old, new in BRIDGE_MUTATIONS:
            if bsrc.count(old) != 1:
                print('MUTATION BROKEN   bridge: %s (text not unique: %d)' % (name, bsrc.count(old)))
                survived += 1
                continue
            _, bf = static_checks(bsrc.replace(old, new))
            if bf:
                print('MUTATION KILLED   bridge: %s  <- %s' % (name, bf[0][:200]))
            else:
                survived += 1
                print('MUTATION SURVIVED bridge: %s' % name)
        print('mutations: %d of %d survived' % (survived, len(MUTATIONS) + len(BRIDGE_MUTATIONS)))
        rc = 1 if survived else rc
    print('host_anw_cpu_lock_test: %s' % ('PASS' if rc == 0 else 'FAIL'))
    sys.exit(rc)


if __name__ == '__main__':
    main()
