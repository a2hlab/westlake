/*
 * oh_anativewindow_bridge.cpp — AOSP ANativeWindow ABI <- OH NDK (direction 2).
 *
 * Rationale + design: doc/design/core-service/graphics_rendering_design_v2.html
 * ch.7 (ANativeWindow bidirectional wrapping), and
 * doc/design/oh_interface_bionic_impl_design_v2.html §5.1.1 for why BOTH
 * directions are needed and neither supersedes the other.
 *
 * Lifetime model:
 *   - Each oh_anw_wrap allocates one AdapterAnw on heap.
 *   - hwui sees the embedded ANativeWindow first field; all 10 function
 *     pointers route to static wrappers in this file.
 *   - Wrappers reinterpret_cast the ANativeWindow* arg back to AdapterAnw*
 *     using offsetof identity (anw struct is the first field).
 *   - Buffer cache: dequeueBuffer creates AdapterAnwBuffer wrapping OH
 *     OHNativeWindowBuffer; queue/cancel/release look up the cached
 *     wrapper by AOSP buffer pointer identity. Cache is per-shim.
 *
 * NDK constants referenced:
 *   AOSP NATIVE_WINDOW_*           — system/window.h
 *   OH NativeWindowOperation       — external_window.h
 */

#include "oh_anativewindow_bridge.h"

// AOSP and OH number the same concepts differently on this boundary: pixel
// format (AOSP RGBA_8888=1 vs OH CLUT1=1 / RGBA_8888=12), buffer usage bits,
// and window transform (AOSP bitmask vs OH sequential enum).  The mapper has
// existed since direction 1 but had exactly one user -- the
// IGraphicBufferProducer path (oh_graphic_buffer_producer.cpp).  This
// ANativeWindow path, which is the one hwui drives, forwarded raw AOSP values
// straight into OH_OP_SET_*.
#include "pixel_format_mapper.h"
// T25 (evidence/T25-lockcanvas/DESIGN.md v3.1): CPU lock / unlockAndPost and the per-OH-window producer ownership.
#include "oh_window_owner.h"

#include <errno.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>       // clock_gettime for the frame-timeline answers
#include <unistd.h>     // close()
#include <atomic>
#include <mutex>
#include <new>          // std::nothrow
#include <unordered_map>
#include <unordered_set>

// ---- AOSP ANativeWindow ABI: the REAL header (direction-2 change) --------
//
// Direction 1 embedded a hand-copied duplicate of AOSP ANativeWindow /
// ANativeWindowBuffer / android_native_base_t here, because the musl
// cross-compile had no AOSP include path.  A hand-copied ABI declaration is
// a silent-corruption hazard: if AOSP ever changes a field, the copy does
// not follow and the mismatch shows up as random crashes, never as a
// compile error.
//
// The direction-2 bridge compiles against the AOSP sysroot (SHIM_AOSP), so
// it uses the real declarations.  See design 5.1.1.
#include <system/window.h>
// HAL_DATASPACE_* (standard / transfer bitfields) — real AOSP header rather
// than transcribed constants; graphics.h pulls in graphics-base-v1.0.h.
#include <system/graphics.h>
// OH_NativeBuffer_ColorGamut — real OH header, same -I as external_window.h.
#include <native_buffer.h>

// OH NDK forward decls — copied minimal subset to avoid -I cross-namespace.
// Source: ~/oh/foundation/graphic/graphic_surface/interfaces/inner_api/surface/external_window.h
extern "C" {
struct OHNativeWindow;
// OHNativeWindowBuffer is NOT forward-declared here: native_buffer.h above
// defines it as `typedef struct NativeWindowBuffer OHNativeWindowBuffer`, and a
// same-named `struct` declaration is a different type -- the two collide.  Use
// the real header's spelling; we only ever hold pointers to it.
struct BufferHandle;

// NativeWindowOperation enum codes (subset we use)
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

// Region forward decl (used by FlushBuffer)
struct Region {
    int32_t reserved;
};

int32_t OH_NativeWindow_NativeWindowRequestBuffer(OHNativeWindow* window,
                                                   OHNativeWindowBuffer** buffer,
                                                   int* fenceFd);
// Inner-api spelling (no OH_NativeWindow_ prefix), declared in
// graphic_surface/interfaces/inner_api/surface/window.h:79.  This is the OH
// counterpart of AOSP's native_window_api_disconnect: it returns every buffer
// the producer still holds before dropping the connection.
int32_t NativeWindowDisconnect(OHNativeWindow* window);
int32_t OH_NativeWindow_NativeWindowFlushBuffer(OHNativeWindow* window,
                                                 OHNativeWindowBuffer* buffer,
                                                 int fenceFd, struct Region region);
int32_t OH_NativeWindow_NativeWindowAbortBuffer(OHNativeWindow* window,
                                                 OHNativeWindowBuffer* buffer);
int32_t OH_NativeWindow_NativeWindowHandleOpt(OHNativeWindow* window, int code, ...);
int32_t OH_NativeObjectReference(void* obj);    // generic for OH NativeObject
int32_t OH_NativeObjectUnreference(void* obj);
// external_window.h; OH_NativeWindow_DestroyNativeWindow is this unreference
// (native_window.cpp DestoryNativeWindow) -- the counterpart of the one reference
// CreateNativeWindowFromSurface takes.  oh_surface_texture.cpp links it too.
int32_t OH_NativeWindow_NativeObjectUnreference(void* obj);
// 2026-05-12 G2.14aw probe A.2: read producer uniqueId — used to verify
// hwui's NativeWindow is the same producer ID as the one created in
// OhSceneSessionClient::getOhNativeWindow.
int32_t OH_NativeWindow_GetSurfaceId(OHNativeWindow* window, uint64_t* surfaceId);

}  // extern "C"

#define LOG_TAG "OH_AnwShim"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define ALOGD(...) LOGD(__VA_ARGS__)
#define ALOGI(...) LOGI(__VA_ARGS__)
#define ALOGW(...) LOGW(__VA_ARGS__)
#define ALOGE(...) LOGE(__VA_ARGS__)

namespace {

constexpr uint32_t kAdapterAnwMagic    = 0x414E5731u; /* 'ANW1' */
constexpr uint32_t kAdapterAnwBufMagic = 0x414E4231u; /* 'ANB1' */

struct AdapterAnwBuffer {
    struct ANativeWindowBuffer aosp;       // AOSP ABI face — must be first
    OHNativeWindowBuffer*      oh;          // OH side handle
    uint32_t                   magic;
};

// adapter ANativeWindow bound to an OH window
struct AdapterAnw {
    struct ANativeWindow aosp;              // AOSP ABI face — must be first
    OHNativeWindow*      oh;                 // OH side handle
    uint32_t             magic;
    std::atomic<int32_t> refCount;          // android_native_base_t refcount
    // Producer-side buffer accounting.  OH refuses RequestBuffer with
    // "all buffer are using" (buffer_queue.cpp:329) once nothing is free, and
    // the server-side line does not say WHO holds them.  These three make the
    // producer's own tally readable at the moment of refusal:
    //   outstanding = nDequeue - nQueue - nCancel
    // outstanding growing across hide/show cycles => we leak dequeued buffers
    // (candidate 1: Mali not returning them on eglDestroySurface).
    // outstanding small while OH still reports exhaustion => the holder is the
    // consumer side (candidate 3: RS keeps a buffer of a removed window).
    // Declared without initialisers on purpose: AdapterAnw is calloc'd and its
    // C++ members are placement-new'd in oh_anw_wrap, like refCount above.
    std::atomic<int32_t> nDequeue;
    std::atomic<int32_t> nQueue;
    std::atomic<int32_t> nCancel;
    // Frame-timeline bookkeeping (AOSP NATIVE_WINDOW_GET_* family).  OH has no
    // frame-timeline service, so the shim answers from its own producer-side
    // record instead of refusing: a GET_* that returns an error without writing
    // its out-params hands the caller uninitialised memory, which is how a
    // compositor that does not check the return code ends up dereferencing
    // garbage (2026-09-10, chromium ThreadPoolForeground SIGSEGV).
    // Same calloc + placement-new lifetime as the counters above.
    std::atomic<uint64_t> nextFrameId;       // GET_NEXT_FRAME_ID
    std::atomic<int64_t>  lastDequeueStart;  // GET_LAST_DEQUEUE_START (CLOCK_MONOTONIC ns)
    std::atomic<int64_t>  lastQueueDuration; // GET_LAST_QUEUE_DURATION (ns)
    std::atomic<int64_t>  lastQueueStart;    // internal: start of the current queue call
    std::mutex                                 bufCacheLock;
    std::unordered_map<OHNativeWindowBuffer*,
                       AdapterAnwBuffer*>      bufCache;  // OH buf → wrapper
    // B-4 layer surface detached (oh_anw_abandon): the producer is disconnected
    // and dequeueBuffer answers -ENODEV (AOSP NO_INIT, an abandoned
    // BufferQueue).  Same calloc + placement-new lifetime as above.
    std::atomic<bool>                          abandoned;
    std::atomic<bool>                          disconnected;   // oh_anw_abandon's disconnect, once
    // B-4 Part 5: the window of a layer surface (set once, by oh_anw_mark_layer, for
    // the window of a ChildWindow that attachLayerSurface made).  Such a shim is
    // counted: every Java Surface holding it took one reference (oh_anw_ref_counted),
    // Surface.release() gives it back (oh_anw_release), the session's own reference
    // goes after the producer disconnect (oh_anw_unref_counted), and the last decRef
    // releases the OH window too (oh_anw_destroy).  Session and SurfaceTexture
    // windows never carry it.  Same calloc + placement-new lifetime as above.
    std::atomic<bool>                          layerCounted;
    // T25: this wrapper connected the window for EGL (perform API_CONNECT, NATIVE_WINDOW_API_EGL -- AOSP libEGL's
    // eglCreateWindowSurface) and holds one EGL claim for it, given back by its EGL disconnect or its destroy.
    // eglLock guards eglConnected together with the claim / release, so the flag always says whether this wrapper holds
    // a claim (r3 Codex 2: a CAS rollback could overwrite a newer claim's flag).  Lock order: eglLock -> the owner
    // registry -> its entry; the registry never calls back into the bridge.  Same calloc + placement-new lifetime.
    std::mutex                                 eglLock;
    bool                                       eglConnected;
    // RC-76: tracked default (window/surface) vs user-overridden buffer dimensions
    // (ANativeWindow_setBuffersGeometry -> NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS).
    // geomLock serializes geometry state with OH_OP_{GET,SET}_BUFFER_GEOMETRY so
    // concurrent window resizes (SET_BUFFERS_DIMENSIONS) and user render-scale
    // overrides (SET_BUFFERS_USER_DIMENSIONS) stay consistent.  Lock order:
    // oh_cpu::opBegin/opEnd releases owner locks before the switch body, and
    // geomLock is released before oh_cpu::setRequestedFormat, so geomLock is a
    // leaf lock relative to the live-shim registry lock, eglLock, bufCacheLock and oh_cpu.
    // Same calloc + placement-new lifetime as eglLock above.
    std::mutex                                 geomLock;
    int32_t                                    defaultWidth;
    int32_t                                    defaultHeight;
    int32_t                                    userWidth;
    int32_t                                    userHeight;
};

// CLOCK_MONOTONIC in nanoseconds -- the clock AOSP expresses frame-timeline
// values in (systemTime(SYSTEM_TIME_MONOTONIC)).
inline int64_t anw_now_ns() {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

// window.h ops 28 / 29: removed from AOSP 17's enum ("28, removed:
// NATIVE_WINDOW_GET_WIDE_COLOR_SUPPORT", "29, removed: ..._GET_HDR_SUPPORT"),
// both (bool* outSupport) when they existed.  aanw_perform still answers them.
constexpr int kNativeWindowGetWideColorSupportRemoved = 28;
constexpr int kNativeWindowGetHdrSupportRemoved = 29;

inline AdapterAnw* as_adapter(struct ANativeWindow* w) {
    auto* a = reinterpret_cast<AdapterAnw*>(w);
    return (a && a->magic == kAdapterAnwMagic) ? a : nullptr;
}
inline AdapterAnw* as_adapter_const(const struct ANativeWindow* w) {
    return as_adapter(const_cast<struct ANativeWindow*>(w));
}
inline AdapterAnwBuffer* as_adapter_buf(struct ANativeWindowBuffer* b) {
    auto* x = reinterpret_cast<AdapterAnwBuffer*>(b);
    return (x && x->magic == kAdapterAnwBufMagic) ? x : nullptr;
}

// Recover the AdapterAnw* containing a given android_native_base_t*.
// Two hops: base→ANativeWindow (subtract offsetof(ANativeWindow, common))
// then ANativeWindow→AdapterAnw (zero, since aosp is the first field).
inline AdapterAnw* base_to_adapter(struct android_native_base_t* base) {
    auto* anw = reinterpret_cast<struct ANativeWindow*>(
        reinterpret_cast<char*>(base) - offsetof(struct ANativeWindow, common));
    return as_adapter(anw);
}

// T150: the live-shim registry.  as_adapter reads AdapterAnw::magic at offsetof(AdapterAnw, magic) -- 0xc8 on arm64 --
// before anything says the pointer is a shim, and an external caller may hand any window: the Mali EGL glue asks
// oh_anw_get_oh about every window given to eglCreateWindowSurface, an OH NativeWindow among them (0x90 bytes), so the
// magic was read past the end of a shorter object.  Every external entry (oh_anw_* taking a caller's window) now
// answers "is it a shim" from this registry, by pointer value: a foreign pointer is never dereferenced.  as_adapter is
// kept for internal paths only (our own function pointers, base_to_adapter), where the pointer is a shim by
// construction.  A shim is registered by oh_anw_wrap once fully built and unregistered first thing in oh_anw_destroy,
// before its magic is cleared and its memory freed.  g_anwLiveLock is a leaf: held only for the set operation (and
// oh_anw_get_oh's copy of a->oh), never across a call out of this block.  The registry answers the type question
// only; using a shim after the lookup still relies on the caller's reference, as before.
std::mutex g_anwLiveLock;
std::unordered_set<const void*> g_anwLive;

void anw_register(AdapterAnw* a) {
    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    g_anwLive.insert(a);
}

// Removes `w`: the shim it was, or nullptr when `w` is not a live shim.
AdapterAnw* anw_unregister(const void* w) {
    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    return g_anwLive.erase(w) ? static_cast<AdapterAnw*>(const_cast<void*>(w)) : nullptr;
}

// The shim `w` is, or nullptr when it is not a live one (`w` is not read).
AdapterAnw* anw_live(const void* w) {
    if (w == nullptr) return nullptr;
    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    return g_anwLive.count(w) ? static_cast<AdapterAnw*>(const_cast<void*>(w)) : nullptr;
}

// android_native_base_t hooks (object refcount)
void anw_base_incRef(struct android_native_base_t* base) {
    auto* a = base_to_adapter(base);
    if (a) a->refCount.fetch_add(1, std::memory_order_acq_rel);
}
void anw_base_decRef(struct android_native_base_t* base) {
    auto* a = base_to_adapter(base);
    if (!a) return;
    int32_t prev = a->refCount.fetch_sub(1, std::memory_order_acq_rel);
    if (prev <= 1) {
        // Final release. We don't own the OH handle, so just delete shim.
        oh_anw_destroy(reinterpret_cast<struct ANativeWindow*>(a));
    }
}

// Buffer wrapping helpers
AdapterAnwBuffer* wrap_oh_buffer(AdapterAnw* a, OHNativeWindowBuffer* ohBuf) {
    if (!a || !ohBuf) return nullptr;
    std::lock_guard<std::mutex> lock(a->bufCacheLock);
    auto it = a->bufCache.find(ohBuf);
    if (it != a->bufCache.end()) return it->second;

    auto* w = new AdapterAnwBuffer();
    memset(&w->aosp, 0, sizeof(w->aosp));
    w->aosp.common.magic   = ANDROID_NATIVE_BUFFER_MAGIC;
    w->aosp.common.version = sizeof(struct ANativeWindowBuffer);
    // incRef/decRef intentionally null — hwui doesn't refcount buffers
    // returned from dequeueBuffer (the window is the owner); we only need
    // the magic + handle to round-trip.
    w->oh    = ohBuf;
    w->magic = kAdapterAnwBufMagic;
    a->bufCache[ohBuf] = w;
    return w;
}

OHNativeWindowBuffer* unwrap_aosp_buffer(AdapterAnw* a, ANativeWindowBuffer* aospBuf) {
    auto* w = as_adapter_buf(aospBuf);
    return (w && w->oh) ? w->oh : nullptr;
}

// 2026-05-11 G2.14aj phase-1: per-slot probe trampolines.
// Replaces the single G2.14ae oh_anw_noop_hook that masked all four
// common.reserved[N] slots with the same opaque no-op.  Each slot now
// has its own probe that logs:
//   - which slot fired (0/1/3 — slot 2 is `aanw_query` directly, see
//     oh_anw_wrap init below; objdump of CanvasContext::setupPipeline
//     Surface at 0x1160b0..0x1160b6 confirmed `ldr r3,[r6,#16]; blx r3`
//     with r1=NATIVE_WINDOW_MIN_UNDEQUEUED_BUFFERS — slot 2 = query)
//   - caller LR (feed into `llvm-addr2line -e libhwui.so 0x<LR>` to
//     map back to the AOSP source line that invoked the slot)
//   - first four argv-register values (covers the common 1- to 3-arg
//     hook signatures used across AOSP ANativeWindow hooks)
// Phase 1 keeps each probe non-fatal: it heuristically zero-writes a
// memory location pointed by a2 when a2 looks like a writable in-
// process address.  That mimics enough of a successful "query value-
// out" or "perform args" to keep the caller from immediately faulting
// on uninitialised stack memory (the original "window->query failed
// value=-166522112" symptom that masked rendering).
// Phase 2 (next iteration): replace each probe with the real handler
// once LR-trace pins down the AOSP function each slot maps to.

static int oh_anw_slot_probe_impl(int slot,
                                  unsigned a0, unsigned a1, unsigned a2,
                                  unsigned a3) {
    void* lr = __builtin_return_address(1);
    static std::atomic<int> s_called[4]{{0}, {0}, {0}, {0}};
    int n = s_called[slot & 3].fetch_add(1, std::memory_order_relaxed);
    if (n < 16) {
        ALOGW("[ANW slot %{public}d call #%{public}d] LR=%{public}p args={%{public}#x,%{public}#x,%{public}#x,%{public}#x}",
              slot, n + 1, lr, a0, a1, a2, a3);
    }
    if (a2 >= 0x10000000u && a2 < 0xF0000000u) {
        *reinterpret_cast<int*>(static_cast<uintptr_t>(a2)) = 0;
    }
    return 0;
}
extern "C" int oh_anw_slot0_probe(unsigned a0, unsigned a1,
                                  unsigned a2, unsigned a3) {
    return oh_anw_slot_probe_impl(0, a0, a1, a2, a3);
}
extern "C" int oh_anw_slot1_probe(unsigned a0, unsigned a1,
                                  unsigned a2, unsigned a3) {
    return oh_anw_slot_probe_impl(1, a0, a1, a2, a3);
}
extern "C" int oh_anw_slot3_probe(unsigned a0, unsigned a1,
                                  unsigned a2, unsigned a3) {
    return oh_anw_slot_probe_impl(3, a0, a1, a2, a3);
}

// =========================================================================
// 10 AOSP function pointer hooks
// =========================================================================

int aanw_setSwapInterval(struct ANativeWindow* w, int interval) {
    auto* a = as_adapter(w);
    if (!a) return -EINVAL;
    if (a->abandoned.load(std::memory_order_acquire)) return -ENODEV;
    int32_t v = interval;
    return OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_SET_SWAP_INTERVAL, v);
}

int aanw_dequeueBuffer(struct ANativeWindow* w,
                       struct ANativeWindowBuffer** outBuf, int* outFenceFd) {
    // Every error exit answers "no buffer, no fence" (WL-1121-B1 review S2): a
    // caller that ignores the return code (AOSP 17 hwui SkiaCpuPipeline.cpp:107-121
    // dereferences its uninitialised buffer pointer unchecked) or closes the fence
    // regardless then sees nullptr / -1, not its own stale stack.
    auto fail = [outBuf, outFenceFd](int err) {
        if (outBuf != nullptr) *outBuf = nullptr;
        if (outFenceFd != nullptr) *outFenceFd = -1;
        return err;
    };
    auto* a = as_adapter(w);
    if (!a) return fail(-EINVAL);
    if (a->abandoned.load(std::memory_order_acquire)) return fail(-ENODEV);
    // A CPU buffer is locked on this OH window (T25, design §1): no second producer.
    if (oh_cpu::opBegin(a->oh) != 0) return fail(-EBUSY);
    // Frame-timeline bookkeeping: GET_LAST_DEQUEUE_START answers from here.
    a->lastDequeueStart.store(anw_now_ns(), std::memory_order_relaxed);
    OHNativeWindowBuffer* ohBuf = nullptr;
    int fence = -1;
    int32_t rc = OH_NativeWindow_NativeWindowRequestBuffer(a->oh, &ohBuf, &fence);
    oh_cpu::opEnd(a->oh);
    if (rc != 0) {
        // Read back what OH holds for this window.  A RequestBuffer failure is
        // a server-side allocation refusal and OH never logs the config that
        // was refused, so this is the only place it can be observed.
        // NB: GET_BUFFER_GEOMETRY yields (height, width) -- the reverse of SET.
        int32_t gh = -1, gw = -1, gfmt = -1, ggamut = -1;
        uint64_t gusage = 0;
        OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_BUFFER_GEOMETRY, &gh, &gw);
        OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_FORMAT, &gfmt);
        OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_USAGE, &gusage);
        OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_COLOR_GAMUT, &ggamut);
        uint64_t uid = 0;
        OH_NativeWindow_GetSurfaceId(a->oh, &uid);
        ALOGE("dequeueBuffer FAILED rc=%{public}d; window config was "
              "%{public}dx%{public}d fmt=%{public}d usage=0x%{public}llx gamut=%{public}d",
              rc, gw, gh, gfmt, (unsigned long long)gusage, ggamut);
        // The discriminator: our own producer tally at the moment OH refused.
        ALOGE("dequeueBuffer FAILED tally: anw=%{public}p uniqueId=0x%{public}llx "
              "deq=%{public}d que=%{public}d can=%{public}d outstanding=%{public}d",
              (void*)a, (unsigned long long)uid,
              a->nDequeue.load(std::memory_order_relaxed),
              a->nQueue.load(std::memory_order_relaxed),
              a->nCancel.load(std::memory_order_relaxed),
              a->nDequeue.load(std::memory_order_relaxed)
                  - a->nQueue.load(std::memory_order_relaxed)
                  - a->nCancel.load(std::memory_order_relaxed));
        // OH hands over a buffer and a fence only with rc == 0, so on a refusal
        // there is nothing of OH's to give back (unlike -ENOMEM below, where OH
        // did answer and only the wrap failed).
        return fail(-EIO);
    }
    AdapterAnwBuffer* wb = wrap_oh_buffer(a, ohBuf);
    if (!wb) {
        // wrap_oh_buffer fails only for a null ohBuf (its `new` throws rather than
        // returning null), so there is no OH buffer to give back here; a fence OH
        // handed over with it is not passed on, so it is closed.
        if (fence >= 0) close(fence);
        return fail(-ENOMEM);
    }
    int32_t outstanding = a->nDequeue.fetch_add(1, std::memory_order_relaxed) + 1
                          - a->nQueue.load(std::memory_order_relaxed)
                          - a->nCancel.load(std::memory_order_relaxed);
    // Steady state for a swapping producer is 1 (occasionally 2 while a frame
    // is in flight).  A value that keeps climbing across hide/show cycles is
    // the leak this instrumentation exists to catch, so report from 2 up.
    if (outstanding >= 2) {
        ALOGW("dequeueBuffer: anw=%{public}p outstanding=%{public}d "
              "(deq=%{public}d que=%{public}d can=%{public}d)",
              (void*)a, outstanding,
              a->nDequeue.load(std::memory_order_relaxed),
              a->nQueue.load(std::memory_order_relaxed),
              a->nCancel.load(std::memory_order_relaxed));
    }
    if (outBuf != nullptr) *outBuf = &wb->aosp;
    if (outFenceFd) *outFenceFd = fence;
    return 0;
}

int aanw_queueBuffer(struct ANativeWindow* w,
                     struct ANativeWindowBuffer* buf, int fenceFd) {
    auto* a = as_adapter(w);
    if (!a) return -EINVAL;
    if (a->abandoned.load(std::memory_order_acquire)) return -ENODEV;
    OHNativeWindowBuffer* ohBuf = unwrap_aosp_buffer(a, buf);
    if (!ohBuf) return -EINVAL;
    if (oh_cpu::opBegin(a->oh) != 0) return -EBUSY;   // T25: a CPU buffer is locked on this OH window
    const int64_t qStartNs = anw_now_ns();
    // 2026-05-12 G2.14aw probe A.2: log uniqueId on first frames + every 60th.
    // Compare with createSession-time uniqueId to confirm hwui swap path is on
    // the same producer ID. Counter avoids log flood at 60Hz.
    static std::atomic<uint32_t> s_qbCount{0};
    uint32_t n = s_qbCount.fetch_add(1, std::memory_order_relaxed);
    if (n < 5 || (n % 60) == 0) {
        uint64_t uid = 0;
        int32_t qrc = OH_NativeWindow_GetSurfaceId(a->oh, &uid);
        // Every specifier is {public}: the previous form used bare %p/%llx/%d,
        // which hilog masks as <private> -- the probe printed nothing readable.
        ALOGI("aanw_queueBuffer[probe #%{public}u]: AdapterAnw=%{public}p oh=%{public}p "
              "ohBuf=%{public}p fence=%{public}d uniqueId=0x%{public}llx (rc=%{public}d)",
              n, (void*) a, (void*) a->oh, (void*) ohBuf, fenceFd,
              (unsigned long long) uid, qrc);
    }
    struct Region region = {0};  // empty region = full surface
    int32_t rc = OH_NativeWindow_NativeWindowFlushBuffer(a->oh, ohBuf, fenceFd, region);
    oh_cpu::opEnd(a->oh);
    if (rc != 0) {
        ALOGW("queueBuffer rc=%{public}d", rc);
        return -EIO;
    }
    a->nQueue.fetch_add(1, std::memory_order_relaxed);
    // GET_LAST_QUEUE_DURATION answers from here: the producer-visible cost of
    // this queue call.  OH has no frame-timeline service to ask.
    a->lastQueueDuration.store(anw_now_ns() - qStartNs, std::memory_order_relaxed);
    return 0;
}

int aanw_cancelBuffer(struct ANativeWindow* w,
                      struct ANativeWindowBuffer* buf, int /*fenceFd*/) {
    auto* a = as_adapter(w);
    if (!a) return -EINVAL;
    if (a->abandoned.load(std::memory_order_acquire)) return -ENODEV;
    OHNativeWindowBuffer* ohBuf = unwrap_aosp_buffer(a, buf);
    if (!ohBuf) return -EINVAL;
    if (oh_cpu::opBegin(a->oh) != 0) return -EBUSY;   // T25: a CPU buffer is locked on this OH window
    int32_t rc = OH_NativeWindow_NativeWindowAbortBuffer(a->oh, ohBuf);
    oh_cpu::opEnd(a->oh);
    if (rc == 0) {
        a->nCancel.fetch_add(1, std::memory_order_relaxed);
    }
    // Cancels are rare compared to queues, so every one is logged: their
    // absence around eglDestroySurface is itself the evidence for candidate 1
    // (Mali dropping dequeued buffers instead of returning them).
    ALOGI("cancelBuffer: anw=%{public}p ohBuf=%{public}p rc=%{public}d "
          "(deq=%{public}d que=%{public}d can=%{public}d)",
          (void*)a, (void*)ohBuf, rc,
          a->nDequeue.load(std::memory_order_relaxed),
          a->nQueue.load(std::memory_order_relaxed),
          a->nCancel.load(std::memory_order_relaxed));
    return rc;
}

// Deprecated variants — hwui rarely calls these but provide non-crashing
// stubs that delegate to non-deprecated versions where possible.
int aanw_dequeueBuffer_DEPRECATED(struct ANativeWindow* w,
                                   struct ANativeWindowBuffer** buf) {
    int fence = -1;
    int rc = aanw_dequeueBuffer(w, buf, &fence);
    if (rc == 0 && fence >= 0) close(fence);
    return rc;
}
int aanw_lockBuffer_DEPRECATED(struct ANativeWindow* /*w*/,
                                struct ANativeWindowBuffer* /*buf*/) {
    // AOSP doc: this is a no-op for binary compat.
    return 0;
}
int aanw_queueBuffer_DEPRECATED(struct ANativeWindow* w,
                                 struct ANativeWindowBuffer* buf) {
    return aanw_queueBuffer(w, buf, -1);
}
int aanw_cancelBuffer_DEPRECATED(struct ANativeWindow* w,
                                  struct ANativeWindowBuffer* buf) {
    return aanw_cancelBuffer(w, buf, -1);
}

// query: what (NATIVE_WINDOW_*) → out value
int aanw_query(const struct ANativeWindow* w, int what, int* value) {
    auto* a = as_adapter_const(w);
    // Not ours: still answer 0, like the default branch below (WL-1121-B1 review
    // r2 SF-1) -- hwui SkiaCpuPipeline.cpp:117-118 queries WIDTH / HEIGHT into
    // uninitialised ints and ignores the rc.
    if (!a) {
        if (value != nullptr) *value = 0;
        return -EINVAL;
    }
    if (!value) return -EINVAL;
    switch (what) {
        case NATIVE_WINDOW_WIDTH: {
            int32_t hw = 0, ww = 0;
            std::lock_guard<std::mutex> gl(a->geomLock);
            OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_BUFFER_GEOMETRY, &hw, &ww);
            *value = ww;
            return 0;
        }
        case NATIVE_WINDOW_DEFAULT_WIDTH: {
            int32_t defW = 0;
            {
                std::lock_guard<std::mutex> gl(a->geomLock);
                defW = a->defaultWidth;
                if (defW <= 0) {
                    int32_t hw = 0, ww = 0;
                    OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_BUFFER_GEOMETRY, &hw, &ww);
                    defW = ww;
                }
            }
            *value = defW;
            return 0;
        }
        case NATIVE_WINDOW_HEIGHT: {
            int32_t hw = 0, ww = 0;
            std::lock_guard<std::mutex> gl(a->geomLock);
            OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_BUFFER_GEOMETRY, &hw, &ww);
            *value = hw;
            return 0;
        }
        case NATIVE_WINDOW_DEFAULT_HEIGHT: {
            int32_t defH = 0;
            {
                std::lock_guard<std::mutex> gl(a->geomLock);
                defH = a->defaultHeight;
                if (defH <= 0) {
                    int32_t hw = 0, ww = 0;
                    OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_BUFFER_GEOMETRY, &hw, &ww);
                    defH = hw;
                }
            }
            *value = defH;
            return 0;
        }
        case NATIVE_WINDOW_FORMAT: {
            // Default is stated in the OH domain because that is what
            // GET_FORMAT yields; the caller is AOSP, so convert on the way out.
            int32_t ohFmt = 12; // GRAPHIC_PIXEL_FMT_RGBA_8888
            OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_FORMAT, &ohFmt);
            *value = oh_adapter::ohToAndroidPixelFormat(ohFmt);
            return 0;
        }
        case NATIVE_WINDOW_MIN_UNDEQUEUED_BUFFERS:
            *value = 1;     // safe default for triple-buffered queue
            return 0;
        case NATIVE_WINDOW_QUEUES_TO_WINDOW_COMPOSER:
            *value = 1;     // OH RS is the composer
            return 0;
        case NATIVE_WINDOW_CONCRETE_TYPE:
            *value = 0;     // unspecified type
            return 0;
        case NATIVE_WINDOW_TRANSFORM_HINT:
            *value = 0;     // no transform on RK3568 baseline
            return 0;
        case NATIVE_WINDOW_BUFFER_AGE:
            *value = 0;     // age tracking not supported via OH NDK; force redraw
            return 0;
        case NATIVE_WINDOW_LAYER_COUNT:
            *value = 1;
            return 0;
        case NATIVE_WINDOW_IS_VALID:
            *value = a->abandoned.load(std::memory_order_acquire) ? 0 : 1;   // B-4 layer detached
            return 0;
        case NATIVE_WINDOW_DATASPACE:
            *value = 142671872; // ADATASPACE_SRGB (matches §7.9 ADisplay shim)
            return 0;
        case 12 /* NATIVE_WINDOW_DEFAULT_DATASPACE */:
            *value = 0;         // HAL_DATASPACE_UNKNOWN (lets Camera2 SurfaceUtils detect dataspace cleanly)
            return 0;
        case NATIVE_WINDOW_MAX_BUFFER_COUNT:
            *value = 3;     // OH BufferQueue triple-buffer
            return 0;
        case 10 /* NATIVE_WINDOW_CONSUMER_USAGE_BITS */: {
            uint64_t ohUsage = 0;
            int32_t grc = OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_USAGE, &ohUsage);
            uint64_t mapped = 0;
            if (grc == 0 && ohUsage != 0) {
                if (ohUsage & (1ULL << 0))  mapped |= 0x00000003ULL;  // SW_READ_OFTEN
                if (ohUsage & (1ULL << 1))  mapped |= 0x00000030ULL;  // SW_WRITE_OFTEN
                if (ohUsage & (1ULL << 9))  mapped |= 0x00000100ULL;  // HW_TEXTURE
                if (ohUsage & (1ULL << 8))  mapped |= 0x00000200ULL;  // HW_RENDER
                if (ohUsage & (1ULL << 10)) mapped |= 0x00000800ULL;  // HW_COMPOSER
            }
            if (mapped == 0) mapped = 0x00000900ULL;  // HW_TEXTURE | HW_COMPOSER
            *value = static_cast<int>(mapped & 0xffffffffULL);
            return 0;
        }
        default:
            ALOGW("query unsupported what=%{public}d", what);
            *value = 0;
            return -ENOSYS;
    }
}

// The "nothing" answer for every out-param of `op` (WL-1121-B1): what a caller
// reads after an error is a deterministic value, never its own stale stack.
// hwui's Readback::copySurfaceInto is the sharp case: it hands
// GET_LAST_QUEUED_BUFFER2 an UNINITIALISED int fence and wraps it in a
// base::unique_fd before it checks the return code (AOSP 17
// frameworks/base/libs/hwui/Readback.cpp:61-67), so every return path close()s
// that stale value -- another thread's live fd, an fdsan abort (probably
// GAPS-INDEX "Readback::copySurfaceInto SIGABRT fdsan (PixelCopy): octopus
// energy").  westlake f46ae1b answers the same op the same way.
// Signatures are the ones Surface::perform reads (frameworks/native/libs/gui/
// Surface.cpp dispatchGet* / dispatchLock); null out-pointers are skipped.
// Covers every AOSP 17 window.h op with out-params, the ones aanw_perform
// answers itself included: its early exits (not ours, abandoned) use it too.
// Returns false, reading nothing, for an op without out-params.  CONSUMES ap:
// it is taken by reference (on x86_64 va_list is an array type and a by-value
// parameter would advance the caller's list anyway), so a caller must not
// va_arg it, or call this again, afterwards -- only va_end it.
bool anw_write_nothing(int op, va_list& ap) {
    switch (op) {
        case NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER: {
            // (AHardwareBuffer** buffer, int* fence, float* matrix -- 16 floats):
            // no buffer, no fence, the identity transform.
            AHardwareBuffer** buffer = va_arg(ap, AHardwareBuffer**);
            int* fence = va_arg(ap, int*);
            float* matrix = va_arg(ap, float*);
            if (buffer != nullptr) *buffer = nullptr;
            if (fence != nullptr) *fence = -1;
            if (matrix != nullptr) {
                for (int i = 0; i < 16; ++i) matrix[i] = (i % 5 == 0) ? 1.0f : 0.0f;
            }
            return true;
        }
        case NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER2: {
            // (AHardwareBuffer** buffer, int* fence, ARect* crop, uint32_t*
            // transform): no buffer, no fence (-1: what unique_fd treats as
            // empty), an empty crop, no transform.
            AHardwareBuffer** buffer = va_arg(ap, AHardwareBuffer**);
            int* fence = va_arg(ap, int*);
            ARect* crop = va_arg(ap, ARect*);
            uint32_t* transform = va_arg(ap, uint32_t*);
            if (buffer != nullptr) *buffer = nullptr;
            if (fence != nullptr) *fence = -1;
            if (crop != nullptr) *crop = ARect{0, 0, 0, 0};
            if (transform != nullptr) *transform = 0;
            return true;
        }
        case NATIVE_WINDOW_GET_REFRESH_CYCLE_DURATION:     // (int64_t* ns)
        case NATIVE_WINDOW_GET_LAST_DEQUEUE_DURATION:      // (int64_t* ns)
        case NATIVE_WINDOW_GET_LAST_DEQUEUE_START:         // (int64_t* ns)
        case NATIVE_WINDOW_GET_LAST_QUEUE_DURATION: {      // (int64_t* ns)
            int64_t* out = va_arg(ap, int64_t*);
            if (out != nullptr) *out = 0;
            return true;
        }
        case NATIVE_WINDOW_GET_COMPOSITOR_TIMING: {
            // (int64_t* deadline, int64_t* interval, int64_t* latency)
            for (int i = 0; i < 3; ++i) {
                int64_t* out = va_arg(ap, int64_t*);
                if (out != nullptr) *out = 0;
            }
            return true;
        }
        case NATIVE_WINDOW_GET_FRAME_TIMESTAMPS: {
            // (uint64_t frameId, then 9 int64_t*): every value PENDING.
            (void) va_arg(ap, uint64_t);
            for (int i = 0; i < 9; ++i) {
                int64_t* out = va_arg(ap, int64_t*);
                if (out != nullptr) *out = NATIVE_WINDOW_TIMESTAMP_PENDING;
            }
            return true;
        }
        case NATIVE_WINDOW_GET_NEXT_FRAME_ID:               // (uint64_t* frameId)
        case NATIVE_WINDOW_GET_CONSUMER_USAGE64:            // (uint64_t* usage)
        case NATIVE_WINDOW_GET_LAST_REPLACED_FRAME_ID: {   // (uint64_t* frameId)
            uint64_t* out = va_arg(ap, uint64_t*);
            if (out != nullptr) *out = 0;
            return true;
        }
        case NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED: {
            // (bool* enabled): BufferQueue's own default, throttling on.
            bool* out = va_arg(ap, bool*);
            if (out != nullptr) *out = true;
            return true;
        }
        case kNativeWindowGetWideColorSupportRemoved:   // 28 (bool* support)
        case kNativeWindowGetHdrSupportRemoved: {       // 29 (bool* support)
            // Removed from window.h (AOSP 17 keeps only the numbers) but a
            // binary built against an older header may still send them, with
            // the old signature.  No wide colour / HDR claimed.
            bool* out = va_arg(ap, bool*);
            if (out != nullptr) *out = false;
            return true;
        }
        case NATIVE_WINDOW_LOCK: {
            // (ANativeWindow_Buffer* out, ARect* inOutDirtyBounds): an empty
            // buffer (bits = nullptr, 0x0); the dirty bounds are an in/out the
            // caller filled, left as given.
            ANativeWindow_Buffer* out = va_arg(ap, ANativeWindow_Buffer*);
            (void) va_arg(ap, ARect*);
            if (out != nullptr) memset(out, 0, sizeof(*out));
            return true;
        }
        default:
            return false;
    }
}

// perform: variadic dispatch on operation code
int aanw_perform(struct ANativeWindow* w, int op, ...) {
    va_list ap;
    va_start(ap, op);
    auto* a = as_adapter(w);
    if (a == nullptr || a->abandoned.load(std::memory_order_acquire)) {
        // Not ours (-EINVAL) or a detached B-4 layer window (-ENODEV): still
        // answer every out-param (WL-1121-B1 review B1).  A PixelCopy posted to
        // RenderThread can land on a layer window abandoned meanwhile; hwui's
        // Readback then wraps the fence it never initialised in a unique_fd
        // whatever the rc is.  Writing the caller's memory touches no OH window,
        // so the -ENODEV contract (oh_anativewindow_bridge.h) holds.
        const int early = (a == nullptr) ? -EINVAL : -ENODEV;
        anw_write_nothing(op, ap);
        va_end(ap);
        return early;
    }
    int rc = 0;
    // T25 (design §1): while a CPU buffer is locked on this OH window, the producer configuration ops answer -EBUSY
    // (a geometry / usage change would reallocate the queue under the mapped buffer).
    const bool producerOp = op == NATIVE_WINDOW_SET_USAGE || op == NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS
            || op == NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS
            || op == NATIVE_WINDOW_SET_BUFFERS_GEOMETRY || op == NATIVE_WINDOW_SET_BUFFERS_FORMAT
            || op == NATIVE_WINDOW_API_CONNECT || op == NATIVE_WINDOW_CONNECT;
    if (producerOp && oh_cpu::opBegin(a->oh) != 0) {
        va_end(ap);
        return -EBUSY;
    }
    switch (op) {
        case NATIVE_WINDOW_SET_USAGE: {
            int usage = va_arg(ap, int);
            uint64_t u64 = (uint32_t) usage;
            uint64_t ohUsage = oh_adapter::androidToOHUsage(u64);
            rc = OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_SET_USAGE, ohUsage);
            ALOGI("perform SET_USAGE 0x%{public}llx->oh0x%{public}llx rc=%{public}d",
                  (unsigned long long)u64, (unsigned long long)ohUsage, rc);
            break;
        }
        case NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS: {
            int32_t width  = va_arg(ap, int);
            int32_t height = va_arg(ap, int);
            std::lock_guard<std::mutex> gl(a->geomLock);
            if (width > 0 && height > 0) {
                if (a->userWidth > 0 && a->userHeight > 0) {
                    // User override (ANativeWindow_setBuffersGeometry) takes precedence over
                    // default window dimensions until reset to (0, 0).  Record the updated
                    // default so a later reset restores the latest window size.
                    a->defaultWidth  = width;
                    a->defaultHeight = height;
                    rc = 0;
                    ALOGI("perform SET_BUFFERS_DIMENSIONS %{public}dx%{public}d "
                          "deferred (user override %{public}dx%{public}d active)",
                          width, height, a->userWidth, a->userHeight);
                } else {
                    rc = OH_NativeWindow_NativeWindowHandleOpt(
                        a->oh, OH_OP_SET_BUFFER_GEOMETRY, width, height);
                    if (rc == 0) {
                        a->defaultWidth  = width;
                        a->defaultHeight = height;
                    }
                    ALOGI("perform SET_BUFFERS_DIMENSIONS %{public}dx%{public}d rc=%{public}d",
                          width, height, rc);
                }
            } else {
                // Non-positive dimensions: preserve existing pass-through behavior.
                rc = OH_NativeWindow_NativeWindowHandleOpt(
                    a->oh, OH_OP_SET_BUFFER_GEOMETRY, width, height);
                ALOGI("perform SET_BUFFERS_DIMENSIONS %{public}dx%{public}d rc=%{public}d",
                      width, height, rc);
            }
            break;
        }
        case NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS:
        case NATIVE_WINDOW_SET_BUFFERS_GEOMETRY: {
            // AOSP libnativewindow ANativeWindow_setBuffersGeometry(w, width, height, fmt)
            // issues SET_BUFFERS_FORMAT + SET_BUFFERS_USER_DIMENSIONS + SET_SCALING_MODE.
            // Legacy callers may also invoke SET_BUFFERS_GEOMETRY (width, height, format).
            int32_t width  = va_arg(ap, int);
            int32_t height = va_arg(ap, int);
            int32_t format = -1;
            if (op == NATIVE_WINDOW_SET_BUFFERS_GEOMETRY) {
                format = va_arg(ap, int);
            }
            if (width < 0 || height < 0 || ((width == 0) != (height == 0))) {
                rc = -EINVAL;
                break;
            }
            int32_t defW = 0, defH = 0;
            {
                std::lock_guard<std::mutex> gl(a->geomLock);
                if (width == 0 && height == 0) {
                    // Reset user override (e.g. eglDestroySurface calls setBuffersGeometry(0,0,0)).
                    // Never send 0x0 to OH_OP_SET_BUFFER_GEOMETRY (ProducerSurface overwrites
                    // windowConfig_ to 0x0); restore tracked default dimensions when known.
                    if (a->defaultWidth > 0 && a->defaultHeight > 0) {
                        rc = OH_NativeWindow_NativeWindowHandleOpt(
                            a->oh, OH_OP_SET_BUFFER_GEOMETRY, a->defaultWidth, a->defaultHeight);
                    } else {
                        rc = 0;
                    }
                    if (rc == 0) {
                        a->userWidth  = 0;
                        a->userHeight = 0;
                    }
                } else {
                    int32_t snapW = a->defaultWidth;
                    int32_t snapH = a->defaultHeight;
                    if ((snapW <= 0 || snapH <= 0) && a->userWidth <= 0 && a->userHeight <= 0) {
                        // Snapshot pre-override OH geometry so a later (0, 0) reset can restore it.
                        // Only snapshot when no user override is active (otherwise OH holds the
                        // prior user override, not the window default).
                        // NB: OH_OP_GET_BUFFER_GEOMETRY yields (height, width) -- reverse of SET.
                        int32_t curH = 0, curW = 0;
                        int32_t grc = OH_NativeWindow_NativeWindowHandleOpt(
                            a->oh, OH_OP_GET_BUFFER_GEOMETRY, &curH, &curW);
                        if (grc == 0 && curW > 0 && curH > 0) {
                            snapW = curW;
                            snapH = curH;
                        }
                    }
                    rc = OH_NativeWindow_NativeWindowHandleOpt(
                        a->oh, OH_OP_SET_BUFFER_GEOMETRY, width, height);
                    if (rc == 0) {
                        if (a->defaultWidth <= 0 || a->defaultHeight <= 0) {
                            a->defaultWidth  = snapW;
                            a->defaultHeight = snapH;
                        }
                        a->userWidth  = width;
                        a->userHeight = height;
                    }
                }
                defW = a->defaultWidth;
                defH = a->defaultHeight;
            }
            int fmtRc = 0;
            int32_t ohFormat = -1;
            if (rc == 0 && format > 0) {
                oh_cpu::setRequestedFormat(a->oh, format);   // T25: the format a CPU lock serves (design §2.4a)
                ohFormat = oh_adapter::androidToOHPixelFormat(format);
                fmtRc = OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_SET_FORMAT, ohFormat);
                if (fmtRc != 0) rc = fmtRc;
            }
            ALOGI("perform %{public}s %{public}dx%{public}d (default %{public}dx%{public}d) "
                  "fmt=%{public}d->oh%{public}d rc=%{public}d fmtRc=%{public}d",
                  op == NATIVE_WINDOW_SET_BUFFERS_USER_DIMENSIONS
                      ? "SET_BUFFERS_USER_DIMENSIONS" : "SET_BUFFERS_GEOMETRY",
                  width, height, defW, defH, format, ohFormat, rc, fmtRc);
            break;
        }
        case NATIVE_WINDOW_SET_BUFFERS_FORMAT: {
            int32_t format = va_arg(ap, int);
            oh_cpu::setRequestedFormat(a->oh, format);   // T25: the format a CPU lock serves (design §2.4a)
            int32_t ohFormat = oh_adapter::androidToOHPixelFormat(format);
            rc = OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_SET_FORMAT, ohFormat);
            ALOGI("perform SET_BUFFERS_FORMAT fmt=%{public}d->oh%{public}d rc=%{public}d",
                  format, ohFormat, rc);
            break;
        }
        case NATIVE_WINDOW_SET_BUFFERS_TRANSFORM: {
            int32_t transform = va_arg(ap, int);
            int32_t ohTransform = oh_adapter::androidToOHTransform(transform);
            rc = OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_SET_TRANSFORM, ohTransform);
            ALOGI("perform SET_TRANSFORM 0x%{public}x->oh%{public}d rc=%{public}d",
                  transform, ohTransform, rc);
            break;
        }
        case NATIVE_WINDOW_SET_BUFFERS_TIMESTAMP:
            // OH 没有等价 op；hwui 用此设置 buffer presentation timestamp。
            // 忽略让 OH RS 用默认（vsync-aligned）时序。
            rc = 0;
            break;
        case NATIVE_WINDOW_API_CONNECT:
        case NATIVE_WINDOW_CONNECT: {      // deprecated alias
            // AOSP's connect only records which API owns the producer; OH keeps
            // that association on the RS side.  T25 (review r1 Codex 5): AOSP libEGL's eglCreateWindowSurface
            // connects with NATIVE_WINDOW_API_EGL (egl_platform_entries.cpp:701) -- that takes this wrapper's EGL
            // claim (refused, -EBUSY, while a CPU buffer is locked; once per wrapper).  Any connect ends the
            // disconnected state, in which a CPU lock answers -ENOTCONN (design §2).
            const int api = va_arg(ap, int);
            rc = 0;
            if (api == NATIVE_WINDOW_API_EGL) {
                // Under eglLock: one claim per wrapper however connects interleave (r2 / r3 Codex).
                std::lock_guard<std::mutex> el(a->eglLock);
                if (!a->eglConnected) {
                    rc = oh_cpu::claimEgl(a->oh);
                    if (rc == 0) a->eglConnected = true;
                }
            }
            if (rc == 0) oh_cpu::onConnect(a->oh);
            break;
        }
        case NATIVE_WINDOW_API_DISCONNECT:
        case NATIVE_WINDOW_DISCONNECT:     // deprecated alias
            // AOSP Surface::disconnect() frees every dequeued buffer before it
            // drops the producer connection.  This branch used to be a no-op on
            // the grounds that "OH needs no connect/disconnect protocol" -- OH
            // does have one (window.h:79 NativeWindowDisconnect, backed by
            // IBufferProducer::Disconnect), and skipping it is what stranded the
            // buffers: hwui tears the EGLSurface down on every GONE relayout
            // (ViewRootImpl renderer.pause() + destroySurface()), and the
            // buffers Mali had dequeued were never returned to the queue.
            //
            // Measured 2026-08-10: one buffer stranded per Activity in/out
            // cycle; with a queue depth of 3, the 3rd cycle left
            // "all buffer are using, Released: 0 Requested: 3 Flushed: 0
            // Acquired: 0", RequestBuffer blocked 3000 ms and the RenderThread
            // aborted with EGL_BAD_ALLOC.
            // T25: an EGL disconnect (AOSP libEGL, egl_object.cpp:89) gives back this wrapper's EGL claim and nothing
            // else -- it must not mark the window disconnected for the CPU, whose lock never connects (review r1
            // Codex 5).  Any other disconnect unwinds a CPU buffer still locked (Unmap / SYNC END + munmap, then Abort)
            // and releases the CPU claim (design §3).
            {
                const int api = va_arg(ap, int);
                if (api == NATIVE_WINDOW_API_EGL) {
                    std::lock_guard<std::mutex> el(a->eglLock);
                    if (a->eglConnected) {
                        oh_cpu::releaseEgl(a->oh);
                        a->eglConnected = false;
                    }
                } else {
                    oh_cpu::onDisconnect(a->oh);
                }
            }
            rc = NativeWindowDisconnect(a->oh);
            {
                // r5m: OH NativeWindowDisconnect returns GSERROR_CONSUMER_DISCONNECTED
                // (41211000, graphic_common_c.h) when the surface was already disconnected
                // (e.g. eglDestroySurface disconnected immediately before
                // SurfaceView.notifySurfaceDestroyed -> Surface.forceScopedDisconnect).
                // Match AOSP BufferQueueProducer::disconnect() idempotence (NO_ERROR = 0)
                // instead of leaking 41211000 into Surface.java:910.
                constexpr int32_t kOhGsErrorConsumerDisconnected = 41211000;
                if (rc == kOhGsErrorConsumerDisconnected) {
                    ALOGI("perform API_DISCONNECT: already disconnected (OH rc=%{public}d) -> 0 anw=%{public}p",
                          rc, (void*)a);
                    rc = 0;
                } else {
                    ALOGI("perform API_DISCONNECT: NativeWindowDisconnect rc=%{public}d anw=%{public}p",
                          rc, (void*)a);
                }
            }
            break;
        case NATIVE_WINDOW_SET_BUFFER_COUNT: {
            // OH BufferQueue 的 queue size 通过 SetQueueSize 在 RS 端配置；
            // hwui 这边的请求当成 advisory，不实际改 OH。返 0 success。
            (void) va_arg(ap, int);
            rc = 0;
            break;
        }
        case NATIVE_WINDOW_SET_SCALING_MODE: {
            // 跟 OH NativeWindow 的 SCALING_MODE 概念基本一致，但 OH NDK
            // 暴露 OH_NativeWindow_NativeWindowSetScalingMode 是 per-buffer
            // 的，跟 AOSP perform 的 surface-wide 语义不完全对应。先 no-op
            // 让 hwui 默认 freeze 行为生效（OH 默认就是 freeze 等同效果）。
            (void) va_arg(ap, int);
            rc = 0;
            break;
        }
        case NATIVE_WINDOW_SET_POST_TRANSFORM_CROP:
        case NATIVE_WINDOW_SET_BUFFERS_STICKY_TRANSFORM:
        case NATIVE_WINDOW_SET_CROP:
            // Private / deprecated ops — hwui 通常不调；安全忽略。
            rc = 0;
            break;
        case NATIVE_WINDOW_LOCK: {
            // Software lock (ANativeWindow_lock, the CPU drawing path behind Surface.lockCanvas): a dequeued OH buffer
            // mapped for the CPU (T25, oh_window_owner.cpp; design v3.1).  (ANativeWindow_Buffer* out, ARect*
            // inOutDirtyBounds): on success the dirty bounds become the whole buffer (no copy-back); on any failure the
            // out-buffer is zeroed (bits = nullptr, 0x0; WL-1121-B1) and the dirty bounds are left as given.
            ANativeWindow_Buffer* out = va_arg(ap, ANativeWindow_Buffer*);
            ARect* dirtyIo = va_arg(ap, ARect*);
            if (out != nullptr) memset(out, 0, sizeof(*out));
            const int32_t outstanding = a->nDequeue.load(std::memory_order_relaxed)
                    - a->nQueue.load(std::memory_order_relaxed) - a->nCancel.load(std::memory_order_relaxed);
            oh_cpu::Out o = {};
            int32_t d[4];
            // No out-buffer: nothing to hand the pixels to -- refused before any buffer is taken.
            rc = out == nullptr ? -EINVAL : oh_cpu::lock(a, a->oh, outstanding, &o, dirtyIo != nullptr ? d : nullptr);
            if (rc == 0) {
                out->width  = o.width;
                out->height = o.height;
                out->stride = o.stride;
                out->format = o.format;
                out->bits   = o.bits;
                if (dirtyIo != nullptr) {
                    dirtyIo->left = d[0];
                    dirtyIo->top = d[1];
                    dirtyIo->right = d[2];
                    dirtyIo->bottom = d[3];
                }
            }
            if (rc != 0) {
                ALOGW("perform LOCK anw=%{public}p rc=%{public}d (software lockCanvas refused)", (void*)a, rc);
            }
            break;
        }
        case NATIVE_WINDOW_UNLOCK_AND_POST:
            rc = oh_cpu::unlockAndPost(a, a->oh);
            if (rc != 0) {
                ALOGW("perform UNLOCK_AND_POST anw=%{public}p rc=%{public}d", (void*)a, rc);
            }
            break;
        case NATIVE_WINDOW_SET_BUFFERS_DATASPACE: {
            const int32_t dataSpace = va_arg(ap, int);
            int32_t gamut = -1;

            // AOSP's libEGL calls this from eglCreateWindowSurface and treats
            // ANY non-zero return as EGL_BAD_NATIVE_WINDOW, so leaving it to
            // the default -ENOSYS below makes every window surface fail.
            //
            // The two sides are not the same concept: a dataSpace packs
            // {standard, transfer, range}; OH's SET_COLOR_GAMUT carries a
            // gamut alone.  BT2100_PQ / BT2100_HLG are the only OH values that
            // also pin a transfer function, so test transfer first and fall
            // back to the standard bits.
            switch (dataSpace & HAL_DATASPACE_TRANSFER_MASK) {
                case HAL_DATASPACE_TRANSFER_ST2084:
                    gamut = NATIVEBUFFER_COLOR_GAMUT_BT2100_PQ;
                    break;
                case HAL_DATASPACE_TRANSFER_HLG:
                    gamut = NATIVEBUFFER_COLOR_GAMUT_BT2100_HLG;
                    break;
                default:
                    break;
            }
            if (gamut < 0) {
                switch (dataSpace & HAL_DATASPACE_STANDARD_MASK) {
                    case HAL_DATASPACE_STANDARD_BT709:
                        gamut = NATIVEBUFFER_COLOR_GAMUT_STANDARD_BT709;
                        break;
                    case HAL_DATASPACE_STANDARD_BT601_625:
                    case HAL_DATASPACE_STANDARD_BT601_525:
                        gamut = NATIVEBUFFER_COLOR_GAMUT_STANDARD_BT601;
                        break;
                    case HAL_DATASPACE_STANDARD_DCI_P3:
                        gamut = NATIVEBUFFER_COLOR_GAMUT_DCI_P3;
                        break;
                    case HAL_DATASPACE_STANDARD_BT2020:
                        gamut = NATIVEBUFFER_COLOR_GAMUT_BT2020;
                        break;
                    case HAL_DATASPACE_STANDARD_ADOBE_RGB:
                        gamut = NATIVEBUFFER_COLOR_GAMUT_ADOBE_RGB;
                        break;
                    case HAL_DATASPACE_STANDARD_UNSPECIFIED:
                        // Legacy composite values predate the bitfield layout
                        // and carry no standard bits of their own.
                        if (dataSpace == HAL_DATASPACE_SRGB ||
                            dataSpace == HAL_DATASPACE_SRGB_LINEAR ||
                            dataSpace == HAL_DATASPACE_UNKNOWN) {
                            gamut = NATIVEBUFFER_COLOR_GAMUT_SRGB;
                        }
                        break;
                    default:
                        break;
                }
            }
            if (gamut < 0) {
                // Report the gap instead of accepting it.  Silently returning 0
                // would hand the compositor a buffer tagged with a colour space
                // we never set -- wrong pixels are harder to trace than a
                // named failure at the call that asked for them.
                ALOGW("SET_BUFFERS_DATASPACE 0x%{public}x has no OH colour-gamut equivalent",
                      dataSpace);
                rc = -ENOTSUP;
                break;
            }
            rc = OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_SET_COLOR_GAMUT, gamut);
            break;
        }
        // ---- Frame-timeline family (AOSP window.h ops 20/24/27/36/39/48) ----
        //
        // OH has no frame-timeline service, but refusing these is worse than
        // answering honestly: the GET_* ops take out-params, and returning an
        // error WITHOUT writing them leaves the caller reading uninitialised
        // stack.  A compositor that does not check the return code (chromium
        // does not, for several of these) then works on garbage -- observed
        // 2026-09-10 as a null dereference on chromium's ThreadPoolForeground.
        // So: every GET_* below fills every out-param before it returns.
        case NATIVE_WINDOW_GET_NEXT_FRAME_ID: {
            uint64_t* out = va_arg(ap, uint64_t*);
            if (out == nullptr) { rc = -EINVAL; break; }
            *out = a->nextFrameId.fetch_add(1, std::memory_order_relaxed);
            rc = 0;
            break;
        }
        case NATIVE_WINDOW_GET_LAST_DEQUEUE_START: {
            int64_t* out = va_arg(ap, int64_t*);
            if (out == nullptr) { rc = -EINVAL; break; }
            *out = a->lastDequeueStart.load(std::memory_order_relaxed);
            rc = 0;
            break;
        }
        case NATIVE_WINDOW_GET_LAST_QUEUE_DURATION: {
            int64_t* out = va_arg(ap, int64_t*);
            if (out == nullptr) { rc = -EINVAL; break; }
            *out = a->lastQueueDuration.load(std::memory_order_relaxed);
            rc = 0;
            break;
        }
        case NATIVE_WINDOW_GET_FRAME_TIMESTAMPS: {
            // (uint64_t frameId, then 9 int64_t* out-params).  We have no
            // per-frame display timeline, so every value is reported as
            // PENDING -- AOSP's own sentinel for "not known yet", which callers
            // are required to handle.  frameId is consumed and ignored.
            (void) va_arg(ap, uint64_t);
            for (int i = 0; i < 9; ++i) {
                int64_t* out = va_arg(ap, int64_t*);
                if (out != nullptr) *out = NATIVE_WINDOW_TIMESTAMP_PENDING;
            }
            rc = 0;
            break;
        }
        case NATIVE_WINDOW_SET_FRAME_TIMELINE_INFO: {
            // (frameNumber, frameTimelineVsyncId, inputEventId, startTimeNanos,
            //  useForRefreshRateSelection).  OH schedules its own vsync; the
            // hint has no consumer here.  Accepted and dropped, not refused:
            // the caller only uses this to annotate frames it already queued.
            (void) va_arg(ap, uint64_t);
            (void) va_arg(ap, int64_t);
            (void) va_arg(ap, int);
            (void) va_arg(ap, int64_t);
            (void) va_arg(ap, int);
            rc = 0;
            break;
        }
        case NATIVE_WINDOW_GET_CONSUMER_USAGE64: {
            uint64_t* out = va_arg(ap, uint64_t*);
            if (out == nullptr) { rc = -EINVAL; break; }
            uint64_t ohUsage = 0;
            int32_t grc = OH_NativeWindow_NativeWindowHandleOpt(a->oh, OH_OP_GET_USAGE, &ohUsage);
            uint64_t mapped = 0;
            if (grc == 0 && ohUsage != 0) {
                if (ohUsage & (1ULL << 0))  mapped |= 0x00000003ULL;  // SW_READ_OFTEN
                if (ohUsage & (1ULL << 1))  mapped |= 0x00000030ULL;  // SW_WRITE_OFTEN
                if (ohUsage & (1ULL << 9))  mapped |= 0x00000100ULL;  // HW_TEXTURE
                if (ohUsage & (1ULL << 8))  mapped |= 0x00000200ULL;  // HW_RENDER
                if (ohUsage & (1ULL << 10)) mapped |= 0x00000800ULL;  // HW_COMPOSER
            }
            if (mapped == 0) mapped = 0x00000900ULL;  // HW_TEXTURE | HW_COMPOSER
            *out = mapped;
            rc = 0;
            break;
        }
        case NATIVE_WINDOW_SET_SURFACE_DAMAGE: {
            // (const android_native_rect_t* rects, size_t numRects).  Damage is
            // a pure optimisation: the consumer may repaint more than asked,
            // never less, so dropping it is correct-but-slower.  OH's flush
            // takes its damage region per-frame in queueBuffer, where this shim
            // already passes the empty (= full surface) region.
            (void) va_arg(ap, void*);
            (void) va_arg(ap, size_t);
            rc = 0;
            break;
        }
        // ---- Unsupported GET_* ops: still answer every out-param (WL-1121-B1) ----
        // The default branch below cannot write anything (it does not know the
        // op's signature).  These ops have out-params, so anw_write_nothing
        // answers them; the op stays reported unsupported (-ENOSYS), and the
        // DEBUG line keeps the gap list readable, as the default branch's does.
        case NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER:
        case NATIVE_WINDOW_GET_LAST_QUEUED_BUFFER2:
        case NATIVE_WINDOW_GET_REFRESH_CYCLE_DURATION:
        case NATIVE_WINDOW_GET_LAST_DEQUEUE_DURATION:
        case NATIVE_WINDOW_GET_COMPOSITOR_TIMING:
        case NATIVE_WINDOW_GET_LAST_REPLACED_FRAME_ID:
        case NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED:
        case kNativeWindowGetWideColorSupportRemoved:
        case kNativeWindowGetHdrSupportRemoved:
            ALOGD("perform unsupported op=%{public}d (out-params answered 'nothing') anw=%{public}p",
                  op, (void*)a);
            anw_write_nothing(op, ap);
            rc = -ENOSYS;
            break;
        default:
            // {public}: the bare %d printed <private>, which hid exactly the
            // one fact this branch exists to report -- WHICH op Mali asked for.
            // DEBUG: Mali re-asks the same unsupported ops for every window,
            // and the gap list is recorded in the design; open with
            // "hilog -b D -T Adapter_Native" (or -T OH_AnwShim) when needed.
            ALOGD("perform unsupported op=%{public}d anw=%{public}p", op, (void*)a);
            rc = -ENOSYS;
            break;
    }
    if (producerOp) oh_cpu::opEnd(a->oh);
    va_end(ap);
    return rc;
}

}  // anonymous namespace

// =========================================================================
// Public API
// =========================================================================

// Forward decls for slot probes defined above with extern "C" linkage —
// re-declared at namespace scope so they're addressable from oh_anw_wrap.
extern "C" int oh_anw_slot0_probe(unsigned, unsigned, unsigned, unsigned);
extern "C" int oh_anw_slot1_probe(unsigned, unsigned, unsigned, unsigned);
extern "C" int oh_anw_slot3_probe(unsigned, unsigned, unsigned, unsigned);

// G9/G10 (2026-09-20): the producer half of a window resize, for callers that
// hold the hwui-facing wrapper (OhSceneSessionClient::setProducerBufferGeometry).
// Same op AOSP's BLASTBufferQueue / Surface::setBuffersDimensions issue; it
// goes through aanw_perform -> OH SET_BUFFER_GEOMETRY, so the next dequeue
// allocates at the window's new size instead of its creation size.
// T150: only a live shim is touched (anw->perform sits at 0x98, past the end of an OH NativeWindow).
extern "C" int oh_anw_set_buffers_dimensions(struct ANativeWindow* anw, int width, int height) {
    if (!anw_live(anw) || !anw->perform) return -EINVAL;
    return anw->perform(anw, NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS, width, height);
}

extern "C" struct ANativeWindow* oh_anw_wrap(OHNativeWindow* oh) {
    if (!oh) {
        ALOGE("oh_anw_wrap: oh handle is null");
        return nullptr;
    }
    // AdapterAnw embeds AOSP ANativeWindow with const fields (flags / xdpi /
    // ...) and trailing C++ metadata (atomic / mutex / unordered_map). The
    // const fields delete the implicit default ctor, so we cannot use
    // `new AdapterAnw()`. Instead: calloc raw memory (zero-init all bytes),
    // then placement-new the C++ metadata members and write the const fields
    // through const_cast. Memory layout matches a real AdapterAnw and
    // destructors run via oh_anw_destroy.
    void* mem = std::calloc(1, sizeof(AdapterAnw));
    if (!mem) return nullptr;
    auto* a = reinterpret_cast<AdapterAnw*>(mem);

    // Initialize AOSP face — common.magic/version/reserved/incRef/decRef
    a->aosp.common.magic   = ANDROID_NATIVE_WINDOW_MAGIC;
    a->aosp.common.version = sizeof(struct ANativeWindow);
    // 2026-05-11 G2.14aj — slot 2 is confirmed `query`.
    // Objdump of libhwui.so CanvasContext::setupPipelineSurface at
    // 0x1160b0..0x1160b6 shows `ldr r3,[r6,#16]; blx r3` with r1=
    // NATIVE_WINDOW_MIN_UNDEQUEUED_BUFFERS (=3) and r2=&query_value,
    // matching the inlined setBufferCount path (CanvasContext.cpp:172).
    // Install `aanw_query` directly at common.reserved[2] so hwui's
    // query call succeeds and writes a real value (was: noop returned 0
    // without writing *value → stack-garbage triggered "window->query
    // failed value=-166522112" and stalled the RT pipeline).
    // Slots 0/1/3 get individual LR-tracing probes (phase 1 of G2.14aj).
    // Phase 2 will swap them for real handlers once we know what AOSP
    // function each slot maps to.
    a->aosp.common.reserved[0] = (void*) &oh_anw_slot0_probe;
    a->aosp.common.reserved[1] = (void*) &oh_anw_slot1_probe;
    a->aosp.common.reserved[2] = (void*) &aanw_query;
    a->aosp.common.reserved[3] = (void*) &oh_anw_slot3_probe;
    a->aosp.common.incRef = anw_base_incRef;
    a->aosp.common.decRef = anw_base_decRef;

    // Hardcode some readonly fields to plausible defaults; hwui mostly
    // ignores them or overwrites via perform.
    *((uint32_t*) &a->aosp.flags)            = 0;
    *((int*)      &a->aosp.minSwapInterval)  = 0;
    *((int*)      &a->aosp.maxSwapInterval)  = 1;
    *((float*)    &a->aosp.xdpi)             = 240.f;
    *((float*)    &a->aosp.ydpi)             = 240.f;

    // 10 function pointers
    a->aosp.setSwapInterval         = aanw_setSwapInterval;
    a->aosp.dequeueBuffer_DEPRECATED = aanw_dequeueBuffer_DEPRECATED;
    a->aosp.lockBuffer_DEPRECATED   = aanw_lockBuffer_DEPRECATED;
    a->aosp.queueBuffer_DEPRECATED  = aanw_queueBuffer_DEPRECATED;
    a->aosp.query                    = aanw_query;
    a->aosp.perform                  = aanw_perform;
    a->aosp.cancelBuffer_DEPRECATED = aanw_cancelBuffer_DEPRECATED;
    a->aosp.dequeueBuffer            = aanw_dequeueBuffer;
    a->aosp.queueBuffer              = aanw_queueBuffer;
    a->aosp.cancelBuffer             = aanw_cancelBuffer;

    // Adapter face — placement-new the C++ metadata members on the
    // calloc'd memory (their default ctors run; std::atomic gets value 0,
    // std::mutex gets unlocked, unordered_map gets empty).
    new (&a->refCount) std::atomic<int32_t>(1);
    new (&a->nDequeue) std::atomic<int32_t>(0);
    new (&a->nQueue)   std::atomic<int32_t>(0);
    new (&a->nCancel)  std::atomic<int32_t>(0);
    new (&a->nextFrameId)       std::atomic<uint64_t>(1);   // 0 is 'no frame' for callers
    new (&a->lastDequeueStart)  std::atomic<int64_t>(0);
    new (&a->lastQueueDuration) std::atomic<int64_t>(0);
    new (&a->lastQueueStart)    std::atomic<int64_t>(0);
    new (&a->abandoned)         std::atomic<bool>(false);
    new (&a->disconnected)      std::atomic<bool>(false);
    new (&a->layerCounted)      std::atomic<bool>(false);
    new (&a->eglLock)           std::mutex();
    a->eglConnected = false;
    new (&a->geomLock)          std::mutex();
    a->defaultWidth  = 0;
    a->defaultHeight = 0;
    a->userWidth     = 0;
    a->userHeight    = 0;
    new (&a->bufCacheLock) std::mutex();
    new (&a->bufCache) std::unordered_map<OHNativeWindowBuffer*, AdapterAnwBuffer*>();
    a->oh    = oh;
    a->magic = kAdapterAnwMagic;
    oh_cpu::attach(oh);   // T25: this wrapper shares the OH window's producer ownership entry
    anw_register(a);      // T150: fully built -- external entries may now see it

    // 2026-05-12 G2.14aw probe A.2: verify wrap didn't swap backing surface.
    // Expectation: uniqueId here == uniqueId logged in
    // OhSceneSessionClient::getOhNativeWindow (retired legacy client probe-postCreate).
    {
        uint64_t uid = 0;
        int32_t qrc = OH_NativeWindow_GetSurfaceId(oh, &uid);
        ALOGI("oh_anw_wrap[probe]: oh=%{public}p -> aosp_anw=%{public}p (magic=ANW1) uniqueId=0x%{public}llx (rc=%{public}d)",
              (void*) oh, (void*) a, (unsigned long long) uid, qrc);
    }
    return reinterpret_cast<struct ANativeWindow*>(a);
}

extern "C" void oh_anw_destroy(struct ANativeWindow* aosp) {
    auto* a = anw_unregister(aosp);   // T150: first, so no external entry finds it while it is torn down
    if (!a) return;
    // T25: a CPU buffer this wrapper still has locked is unwound (never posted); an EGL claim its connect took is given
    // back; the entry goes with its last holder.
    if (a->oh != nullptr) {
        {
            std::lock_guard<std::mutex> el(a->eglLock);
            if (a->eglConnected) {
                oh_cpu::releaseEgl(a->oh);
                a->eglConnected = false;
            }
        }
        oh_cpu::detach(a, a->oh);
    }
    {
        std::lock_guard<std::mutex> lock(a->bufCacheLock);
        for (auto& kv : a->bufCache) {
            delete kv.second;
        }
        a->bufCache.clear();
    }
    // A layer window's OH window: its creator reference (CreateNativeWindowFromSurface)
    // is released here, exactly once -- this runs only on the last decRef
    // (anw_base_decRef) -- and never for a session / SurfaceTexture window, whose OH
    // window has another owner (B-4 Part 5).
    // The engine side (PR-B review SF5): hwui holds the shim through
    // sp<ANativeWindow> (common.incRef / decRef -- counted here); the NDK
    // ANativeWindow_acquire / release do not count (oh_anw_try_acquire).  When the
    // shim's last reference goes while an EGL surface still exists (SkiaOpenGLPipeline
    // ::setSurface drops mNativeWindow before EGLManager::destroySurface), that EGL
    // surface is on the OH window, not on the shim: glue_window.c hands the Mali blob
    // a->oh (oh_anw_get_oh); the blob takes its own reference through
    // ANativeWindow_acquire / ANativeWindow_release (gpu-mali/data/mali_dynsym_und.txt),
    // which the island libnativewindow.z.so implements with NativeObjectReference /
    // NativeObjectUnreference (gpu-mali/data/oh_platform_syms.txt).  So the OH window
    // lives until the EGL surface is destroyed and only this, the creator's, reference
    // goes here.  liboh_adapter_bridge.so and libandroid_runtime.so (the
    // android_view_Surface.cpp patch's getters) implement one contract and ship
    // together: a counted window is handed over with one reference.  The buffer wrappers deleted above serve only the shim's own
    // dequeue / queue path, which no holder can reach once the count is 0.
    if (a->layerCounted.load(std::memory_order_acquire) && a->oh != nullptr) {
        OH_NativeWindow_NativeObjectUnreference(a->oh);
        a->oh = nullptr;
    }
    a->magic = 0;
    // Run dtors on placement-new'd metadata members, then free raw memory.
    a->bufCache.~unordered_map();
    a->bufCacheLock.~mutex();
    a->eglLock.~mutex();
    a->geomLock.~mutex();
    a->refCount.~atomic();
    std::free(a);
}

// T150: a->oh is copied under the registry lock, so a concurrent oh_anw_destroy (which unregisters first) yields either
// this shim's OH window or nullptr, never a read of freed memory.
extern "C" OHNativeWindow* oh_anw_get_oh(struct ANativeWindow* aosp) {
    if (aosp == nullptr) return nullptr;
    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    return g_anwLive.count(aosp) ? reinterpret_cast<AdapterAnw*>(aosp)->oh : nullptr;
}

// G2.14ag: refcount probes for AOSP NDK compat shims (see header for
// rationale).
//
// Pre-G2.14ag the compat shims forwarded ANativeWindow_acquire/release to
// OH NativeObjectReference / NativeObjectUnreference, which silently FAILED
// the magic check (offset 0 of AdapterAnw is AOSP '_wnd', not OH WINDOW
// magic) — effectively a no-op. hwui's actual refcount lifecycle is driven
// by the AOSP function pointer table at common.incRef/decRef (already wired
// to anw_base_incRef/decRef on the same atomic). So the shim was kept alive
// by the function-pointer path; the magic illegal was only a noisy warning.
//
// G2.14ag's first attempt added independent refcount mutation in these
// probes, but hwui's call pattern doesn't pair NDK acquire/release
// symmetrically with common.incRef/decRef — two independent refcount paths
// over-decrement and destroy the shim while OH BufferQueue still holds the
// buffer ("buffer is released" errors, no CreateBufferLayer follow-through).
//
// Final design: keep the probes as literal no-ops on the AdapterAnw refcount.
// They only "consume" the call (return 1) so the compat shim doesn't forward
// to OH NativeObjectReference (which would re-trigger the magic illegal
// warning). The shim's refcount continues to be managed by anw_base_incRef
// / anw_base_decRef via the AOSP common function pointer slots — the path
// that worked in G2.14af.
extern "C" int oh_anw_try_acquire(struct ANativeWindow* aosp) {
    auto* a = anw_live(aosp);
    if (!a) return 0;
    return 1;  // consumed — no refcount mutation (see comment above)
}

extern "C" int oh_anw_try_release(struct ANativeWindow* aosp) {
    auto* a = anw_live(aosp);
    if (!a) return 0;
    return 1;  // consumed — no refcount mutation (see comment above)
}

// ---- C hooks for aosp_patches/.../android_view_Surface.cpp.patch ------------
//
// Reached by dlsym, not by linking: libandroid_runtime is relocated before
// liboh_adapter_bridge.so is dlopen'd, so a weak reference on the patch side
// would already have bound to 0.
//
// They live here, next to oh_anw_wrap, because they all speak about the same
// object.  They previously sat in a second window implementation (OhAnw, now
// retired to framework/retired/surface-jni/oh_native_window.cpp) that built its
// own AOSP-layout object straight from an OHGraphicBufferProducer.  That object
// carried only the AOSP face, so it had no OHNativeWindow to give the Mali blob,
// which the EGL glue requires (framework/gpu-mali/egl-glue/glue_window.c:14-19).
// AdapterAnw carries both faces, which is why it is the one that ever put a
// frame on the screen.
extern "C" int32_t oh_sc_session_id(long long handle);          // surfacecontrol_bridge.cpp
extern "C" int     oh_sc_is_unbacked_child(long long handle);   // surfacecontrol_bridge.cpp
extern "C" void*   oh_wm_get_native_window(int32_t sessionId);  // oh_scene_session_client.cpp
extern "C" int     oh_sc_window_target(long long handle, int32_t* session, int32_t* alias);  // surfacecontrol_bridge.cpp
extern "C" int     oh_sc_ensure_standalone_blast(long long handle, int32_t* outAlias);       // surfacecontrol_bridge.cpp

// SurfaceControl -> the session's hwui-facing window, or a stamped layer's own
// window.  A counted (B-4 layer) window comes with one reference for the caller
// (getOhNativeWindow takes it under the record's lock, Part 5); a session window
// with none.  getOhNativeWindow caches
// one AdapterAnw per session (OhSceneSessionClient::getOhNativeWindow / destroyChildNode), so every
// call for a session yields the same object rather than a fresh wrapper.
extern "C" void* oh_anw_from_surface_control(long long surfaceControlHandle) {
    // One read of the SurfaceControl (B-4 Part 4 review): a release between two reads must not turn a stamped layer
    // into its owner window -- fail closed.
    int32_t session = -1;
    int32_t alias = 0;
    const int kind = oh_sc_window_target(surfaceControlHandle, &session, &alias);
    if (kind < 0 || session < 0) {
        ALOGE("oh_anw_from_surface_control: sc=0x%{public}llx is not a live adapter SurfaceControl",
              (unsigned long long)surfaceControlHandle);
        return nullptr;
    }
    // A stamped BLAST layer (B-4 Part 4) has its own layer surface: its window, never the owner's.
    if (kind == 1) {
        void* lw = oh_wm_get_native_window(alias);
        if (!lw) {
            ALOGE("oh_anw_from_surface_control: sc=0x%{public}llx layer alias %{public}d has no window",
                  (unsigned long long)surfaceControlHandle, alias);
        }
        return lw;
    }
    // A child layer (SurfaceView) carries only a guessed session -- the window's.
    // Its "window" would be the activity window's AdapterAnw: a second producer
    // on it.  For standalone/reparented FX_SURFACE_BLAST layers (e.g. TikTok/ExoPlayer
    // `new Surface(sc)`), lazily attach a dedicated B-4 layer surface so decoded frames
    // render into their own OH surface and never hijack the main Activity window.
    if (kind == 2) {
        int32_t standaloneAlias = 0;
        if (oh_sc_ensure_standalone_blast(surfaceControlHandle, &standaloneAlias) == 1 && standaloneAlias > 0) {
            void* lw = oh_wm_get_native_window(standaloneAlias);
            if (lw) {
                ALOGI("oh_anw_from_surface_control: sc=0x%{public}llx standalone BLAST -> alias=%{public}d anw=%{public}p",
                      (unsigned long long)surfaceControlHandle, standaloneAlias, lw);
                return lw;
            }
        }
        ALOGW("oh_anw_from_surface_control: sc=0x%{public}llx is a child layer without an OH surface "
              "(session %{public}d is the window's) - no window", (unsigned long long)surfaceControlHandle, session);
        return nullptr;
    }
    void* w = oh_wm_get_native_window(session);
    if (!w) {
        ALOGE("oh_anw_from_surface_control: session %{public}d has no native window", session);
        return nullptr;
    }
    ALOGI("oh_anw_from_surface_control: sc=0x%{public}llx -> session=%{public}d anw=%{public}p",
          (unsigned long long)surfaceControlHandle, session, w);
    return w;
}

// The single predicate behind both nativeIsValid and getNativeWindow in the
// patch: a handle either denotes a window we wrapped or it does not, and both
// call sites must answer from this one function.  as_adapter is the bridge's own
// magic check -- never "it looks like one".
extern "C" int oh_anw_is_ours(const void* window) {
    if (!window) return 0;
    return anw_live(window) != nullptr ? 1 : 0;
}

// Frame number of the most recent successful queueBuffer on a shim (AOSP frame
// numbers count queued buffers from 1), 0 when nothing was queued yet or when
// `window` is not a shim.  OhBlastQueue answers
// BLASTBufferQueue.nativeGetLastAcquiredFrameNum from it in stage B-1
// (blast_buffer_queue_adapter_design_v3 7.2 / 8.6).
extern "C" __attribute__((visibility("default")))
uint64_t oh_anw_last_frame_id(const void* window) {
    auto* a = anw_live(window);
    if (!a) return 0;
    const int32_t n = a->nQueue.load(std::memory_order_relaxed);
    return n > 0 ? static_cast<uint64_t>(n) : 0;
}

// B-4 Phase 1 (PHASE1-DESIGN.md Part 5): a layer surface's node is gone.  Like
// an abandoned AOSP BufferQueue: the producer is disconnected once (every
// dequeued buffer goes back, NativeWindowDisconnect) and every later
// dequeue / queue / cancel / perform / setSwapInterval fails with -ENODEV
// (AOSP NO_INIT), without touching the OH window.  The shim is NOT freed here: engines keep the ANativeWindow past
// surfaceDestroyed.  A layer window is counted (Part 5, oh_anw_mark_layer): each Java
// Surface holding it has a reference and the session holds one until after this
// disconnect (oh_scene_session_client.cpp disconnectLayerWindows), so the last of
// them destroys the shim, its buffer cache and the OH window (oh_anw_destroy).
// Mali dequeues on the OH window directly, and OH 7.0.0.39's RequestBuffer
// reconnects a producer that was only disconnected: this disconnect alone does
// NOT stop a GPU producer.  The caller (oh_scene_session_client.cpp
// disconnectLayerWindows) calls the layer producer's DisconnectStrictly first,
// so the queue refuses every later connect (PR #142 review SF1).
extern "C" void oh_anw_mark_abandoned(struct ANativeWindow* aosp) {
    auto* a = anw_live(aosp);
    if (!a) return;
    a->abandoned.store(true, std::memory_order_release);
}

extern "C" void oh_anw_abandon(struct ANativeWindow* aosp) {
    auto* a = anw_live(aosp);
    if (!a) return;
    a->abandoned.store(true, std::memory_order_release);
    if (a->disconnected.exchange(true, std::memory_order_acq_rel)) return;
    // T25 (design §3, §6): a CPU buffer locked on the layer window is unwound (Unmap / SYNC END + munmap, then
    // Abort) under the window's ownership lock before the producer is disconnected.
    oh_cpu::onDisconnect(a->oh);
    int32_t rc = NativeWindowDisconnect(a->oh);
    ALOGI("oh_anw_abandon: anw=%{public}p NativeWindowDisconnect rc=%{public}d outstanding=%{public}d",
          (void*)a, rc,
          a->nDequeue.load(std::memory_order_relaxed) - a->nQueue.load(std::memory_order_relaxed)
              - a->nCancel.load(std::memory_order_relaxed));
}

// Current strong count of a shim (the creator's reference included), or -1 if
// `aosp` is not a shim.  oh_surface_texture.cpp reads it when a SurfaceTexture
// dies, to decide whether the OHNativeWindow behind the shim can go too.
extern "C" int32_t oh_anw_strong_count(struct ANativeWindow* aosp) {
    auto* a = anw_live(aosp);
    if (!a) return -1;
    return a->refCount.load(std::memory_order_acquire);
}

// oh_surface_texture.cpp: 1 if `anw` is the producer window of a live
// SurfaceTexture (those windows are owned by the SurfaceTexture, not by the
// window-session cache).
extern "C" int oh_st_owns_window(const struct ANativeWindow* anw);

// B-4 Part 5: the counted layer window.  oh_anw_mark_layer is called once, by the
// session client, for the window of a layer surface (a ChildWindow attachLayerSurface
// made); it refuses a SurfaceTexture window.  oh_anw_ref_counted / unref_counted take
// / give back one reference on a counted shim and do nothing for any other window, so
// the Java Surface paths (BBQ_nativeGetSurface, the android_view_Surface.cpp patch's
// getters) keep today's behaviour for session and SurfaceTexture windows.
extern "C" __attribute__((visibility("default")))
void oh_anw_mark_layer(struct ANativeWindow* aosp) {
    auto* a = anw_live(aosp);
    if (!a) return;
    if (oh_st_owns_window(aosp)) {
        ALOGE("oh_anw_mark_layer: anw=%{public}p is a SurfaceTexture window - not a layer window, not counted",
              (void*)a);
        return;
    }
    a->layerCounted.store(true, std::memory_order_release);
}

extern "C" __attribute__((visibility("default")))
int oh_anw_is_counted(const void* window) {
    auto* a = anw_live(window);
    return (a && a->layerCounted.load(std::memory_order_acquire)) ? 1 : 0;
}

extern "C" __attribute__((visibility("default")))
void oh_anw_ref_counted(void* window) {
    if (!oh_anw_is_counted(window)) return;
    auto* aosp = reinterpret_cast<struct ANativeWindow*>(window);
    aosp->common.incRef(&aosp->common);
}

extern "C" __attribute__((visibility("default")))
void oh_anw_unref_counted(void* window) {
    if (!oh_anw_is_counted(window)) return;
    auto* aosp = reinterpret_cast<struct ANativeWindow*>(window);
    aosp->common.decRef(&aosp->common);
}

// Drop the patch's reference.
//
// Session windows: routed through oh_anw_try_release, whose refcount no-op is the
// behaviour established above: the AdapterAnw is owned by the window session
// cache, so destroying it from Surface.nativeRelease would leave that cache
// entry dangling for the next getOhNativeWindow.
//
// SurfaceTexture windows (2026-09-16): nativeCreateFromSurfaceTexture /
// TextureView.nCreateNativeWindow take a real common.incRef on the shim, so
// Surface.release() must give a real decRef back, or the shim (and the
// OHNativeWindow it keeps referenced) would outlive every holder.
// The counterpart of oh_anw_release, for a Java reference taken outside a getter: the android_view_Surface.cpp patch's
// nativeLockCanvas hands Surface.mLockedObject one reference, which unlockSwCanvasAndPost gives back through
// nativeRelease -> oh_anw_release (T25).  Same three kinds, same order: a SurfaceTexture window is refcounted, a counted
// layer window takes a counted reference, a session window is not counted.
extern "C" __attribute__((visibility("default")))
void oh_anw_acquire(void* window) {
    // T150: a window that is not a live shim is never touched -- not even through the SurfaceTexture arm's
    // common.incRef (a SurfaceTexture's window is an oh_anw_wrap shim, so it is registered); before T150 such a
    // window ended in oh_anw_try_acquire's no-op, so the answer for it is unchanged
    if (!anw_live(window)) return;
    auto* aosp = reinterpret_cast<struct ANativeWindow*>(window);
    if (oh_st_owns_window(aosp)) {
        aosp->common.incRef(&aosp->common);
        return;
    }
    if (oh_anw_is_counted(aosp)) {
        oh_anw_ref_counted(aosp);
        return;
    }
    oh_anw_try_acquire(aosp);
}

extern "C" void oh_anw_release(void* window) {
    if (!anw_live(window)) return;   // T150: as oh_anw_acquire
    auto* aosp = reinterpret_cast<struct ANativeWindow*>(window);
    if (oh_st_owns_window(aosp)) {
        aosp->common.decRef(&aosp->common);
        return;
    }
    // B-4 layer windows (Part 5): the Java Surface's reference (BBQ_nativeGetSurface,
    // the patch's getters).  After the SurfaceTexture check: a SurfaceTexture window
    // is never counted (oh_anw_mark_layer refuses it).
    if (oh_anw_is_counted(aosp)) {
        oh_anw_unref_counted(aosp);
        return;
    }
    oh_anw_try_release(aosp);
}

// T25 (design v3.1 §1): EGL ownership of an OH window, for the Mali EGL glue (gpu-mali/egl-glue/glue_window.c), which
// hands Mali the OH window directly and resolves these lazily (dlsym, never DT_NEEDED).  claim: 0, or -EBUSY while a
// CPU buffer is locked on the window (the glue then fails eglCreateWindowSurface with EGL_BAD_NATIVE_WINDOW).
extern "C" __attribute__((visibility("default")))
int oh_anw_owner_claim_egl(void* ohWindow) {
    return oh_cpu::claimEgl(ohWindow);
}

extern "C" __attribute__((visibility("default")))
void oh_anw_owner_release_egl(void* ohWindow) {
    oh_cpu::releaseEgl(ohWindow);
}
