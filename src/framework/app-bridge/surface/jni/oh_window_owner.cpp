/*
 * oh_window_owner.cpp -- see oh_window_owner.h.  T25, evidence/T25-lockcanvas/DESIGN.md v3.1.
 *
 * This TU includes no AOSP header, so it uses OH's own declarations (external_window.h, native_buffer.h,
 * buffer_handle.h) instead of forward declarations: FlushBuffer takes OH's real Region by value.
 */
#include "oh_window_owner.h"

#ifndef OH_WINDOW_OWNER_HOST_TEST
#include <errno.h>
#include <poll.h>
#include <time.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <linux/dma-buf.h>
#include "buffer_handle.h"
#include "external_window.h"
#include "native_buffer.h"
#define LOG_TAG "OH_AnwCpu"
#include "oh_adapter_log.h"
#endif

#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <chrono>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <unordered_map>
#include <vector>

namespace oh_cpu {

namespace {

// Android / OH pixel formats LOCK serves (design §2.4a, probe rows 1-4, 7; plus YV12 video blit).
constexpr int32_t kAndroidRgba = 1;
constexpr int32_t kAndroidRgbx = 2;
constexpr int32_t kAndroidBgra = 5;
constexpr int32_t kAndroidYv12 = 0x32315659;   // HAL_PIXEL_FORMAT_YV12 (842094169)
constexpr int32_t kOhRgba = 12;
constexpr int32_t kOhBgra = 20;

enum Api { API_NONE = 0, API_EGL = 1, API_CPU = 2 };
enum Path { PATH_NONE = 0, PATH_OH_MAP = 1, PATH_DMABUF = 2 };

struct Held {
    const void*         who = nullptr;
    void*               buf = nullptr;
    void*               va = nullptr;
    int                 path = PATH_NONE;
    int                 fd = -1;
    size_t              mapLen = 0;
    bool                syncStarted = false;
    int32_t             width = 0, height = 0, stride = 0;   // stride in bytes
    bool                forceAlpha = false;
    bool                isYv12 = false;
    int32_t             yv12Stride = 0;
    uint64_t            lockUs = 0;     // RequestBuffer .. mapped (cost line)
    uint64_t            lockedAt = 0;   // when LOCK handed the buffer out: the app's redraw runs from here to UNLOCK
};

// Design §5: per window, the cost of the software frames it posted, logged once per kCostEvery frames as avg / max
// microseconds per phase -- LOCK (request, fence, map), the app's redraw, the RGBX alpha pass, the unmap (path 1
// Unmap; path 2 SYNC END + munmap) and the Flush -- with the map path.  Only frames that were posted count.
enum CostPhase { COST_LOCK, COST_DRAW, COST_ALPHA, COST_UNMAP, COST_FLUSH, COST_PHASES };
struct Cost {
    int      n = 0;
    int      path = PATH_NONE;   // -1: both paths in this window of frames
    uint64_t sum[COST_PHASES] = {};
    uint64_t max[COST_PHASES] = {};
};

struct Entry {
    std::mutex m;
    int        api = API_NONE;
    int        eglClaims = 0;
    int        opsInFlight = 0;
    int        attached = 0;
    bool       disconnected = false;
    int32_t    reqFormat = 0;         // Android format asked by perform (0: none)
    int        lastPath = PATH_NONE;   // the map path last logged (logged again when it changes, GLM r4)
    bool       loggedSticky = false;
    bool       hasHeld = false;
    Held       held;
    Cost       cost;
    std::vector<uint8_t> yv12Scratch;
    // A departing holder's buffer taken out of the entry and not yet aborted (dropHolder undoes it outside the locks):
    // the window stays busy and the entry is not erased until the abort completed (r3 Codex 1).  LOCK and producer
    // ops answer -EBUSY (a software lockCanvas skips the frame and draws the next); an EGL claim waits for it, bounded
    // by kDrainMs, on drained -- libEGL does not retry a failed eglCreateWindowSurface (r4 Codex 2).
    int        draining = 0;
    std::condition_variable drained;   // notified when draining drops to 0
};

std::mutex g_regLock;
std::unordered_map<uint64_t, std::shared_ptr<Entry>> g_reg;

// The registry key: the producer's unique id (two OHNativeWindow objects over one producer -- an AdapterAnw's and
// OHEglSurfaceAdapter's -- share it), else the pointer.  Bit 63 marks a pointer key so the two spaces never meet.
uint64_t keyOf(void* w) {
    uint64_t id = 0;
    if (g_ops.surfaceId && g_ops.surfaceId(w, &id) && id != 0) return id & ~(1ull << 63);
    return reinterpret_cast<uintptr_t>(w) | (1ull << 63);
}

std::shared_ptr<Entry> find(void* w) {
    const uint64_t k = keyOf(w);
    std::lock_guard<std::mutex> l(g_regLock);
    auto it = g_reg.find(k);
    return it == g_reg.end() ? nullptr : it->second;
}

void logf(int level, const char* fmt, ...) __attribute__((format(printf, 2, 3)));
void logf(int level, const char* fmt, ...) {
    char buf[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    if (g_ops.log) g_ops.log(level, buf);
}

// Undo a locked buffer, under e->m: path 2 SYNC END (if START succeeded) -> munmap, path 1 Unmap, then Abort; clear.
// Undo a locked buffer taken out of its entry: path 2 SYNC END (if START succeeded) -> munmap, path 1 Unmap, then Abort.
// Needs no lock: the buffer is no longer reachable from the entry.
void unwindBuffer(void* w, const Held& h, const char* why) {
    int endRc = 0, unRc = 0;
    if (h.path == PATH_DMABUF) {
        if (h.syncStarted) endRc = g_ops.dmaSync(h.fd, kSyncEnd | kSyncRw);
        if (h.va) unRc = g_ops.munmapFd(h.va, h.mapLen);
    } else if (h.path == PATH_OH_MAP) {
        unRc = g_ops.ohUnmap(h.buf);
    }
    int abRc = g_ops.abortBuffer(w, h.buf);
    logf(1, "cpu lock unwound (%s): path=%d syncEnd=%d unmap=%d abort=%d", why, h.path, endRc, unRc, abRc);
}

// Take the locked buffer out of the entry (under e->m) and undo it.
void unwindHeld(void* w, Entry* e, const char* why) {
    if (!e->hasHeld) return;
    Held h = e->held;
    e->held = Held();
    e->hasHeld = false;
    unwindBuffer(w, h, why);
}

// Android format asked -> OH format LOCK allocates; RGBX is served as RGBA (design §2.4a).  -1: refused.
int32_t ohFormatFor(int32_t android, bool* forceAlpha) {
    *forceAlpha = false;
    switch (android) {
        case kAndroidRgba: return kOhRgba;
        case kAndroidRgbx: *forceAlpha = true; return kOhRgba;
        case kAndroidBgra: return kOhBgra;
        case kAndroidYv12: return kOhRgba;
        default:           return -1;
    }
}

// Convert Android HAL_PIXEL_FORMAT_YV12 (16-byte-aligned Y, V, U planes) into
// OH RGBA_8888 (little-endian R,G,B,0xFF) row by row, touching only [0..width).
void convertYv12ToRgba(const uint8_t* src, int32_t yStride, void* dstVa,
                       int32_t width, int32_t height, int32_t dstStrideBytes) {
    const int32_t cStride = ((yStride / 2) + 15) & ~15;
    const int32_t cHeight = (height + 1) / 2;
    const uint8_t* yPlane = src;
    const uint8_t* vPlane = yPlane + static_cast<size_t>(yStride) * static_cast<size_t>(height);
    const uint8_t* uPlane = vPlane + static_cast<size_t>(cStride) * static_cast<size_t>(cHeight);
    uint8_t* dstRow = static_cast<uint8_t*>(dstVa);
    for (int32_t y = 0; y < height; ++y, dstRow += dstStrideBytes) {
        const uint8_t* yRow = yPlane + static_cast<size_t>(y) * static_cast<size_t>(yStride);
        const uint8_t* vRow = vPlane + static_cast<size_t>(y >> 1) * static_cast<size_t>(cStride);
        const uint8_t* uRow = uPlane + static_cast<size_t>(y >> 1) * static_cast<size_t>(cStride);
        uint32_t* px = reinterpret_cast<uint32_t*>(dstRow);
        for (int32_t x = 0; x < width; ++x) {
            const int c = static_cast<int>(yRow[x]) - 16;
            const int d = static_cast<int>(uRow[x >> 1]) - 128;
            const int e = static_cast<int>(vRow[x >> 1]) - 128;
            const int y298 = 298 * c + 128;
            int r = (y298 + 409 * e) >> 8;
            int g = (y298 - 100 * d - 208 * e) >> 8;
            int b = (y298 + 516 * d) >> 8;
            if (r < 0) r = 0; else if (r > 255) r = 255;
            if (g < 0) g = 0; else if (g > 255) g = 255;
            if (b < 0) b = 0; else if (b > 255) b = 255;
            px[x] = 0xFF000000u | (static_cast<uint32_t>(b) << 16) |
                    (static_cast<uint32_t>(g) << 8) | static_cast<uint32_t>(r);
        }
    }
}

int32_t androidFormatOf(int32_t oh) {
    return oh == kOhRgba ? kAndroidRgba : oh == kOhBgra ? kAndroidBgra : 0;
}

// Byte 3 (alpha for RGBA in memory) forced to 0xFF, row by row by stride, only the w pixels of each row: the row
// padding is never written (GLM r3 1).  Little-endian: byte 3 is the top byte of the 32-bit word.
void forceOpaque(void* va, int32_t width, int32_t height, int32_t strideBytes) {
    uint8_t* row = static_cast<uint8_t*>(va);
    for (int32_t y = 0; y < height; ++y, row += strideBytes) {
        uint32_t* px = reinterpret_cast<uint32_t*>(row);
        for (int32_t x = 0; x < width; ++x) px[x] |= 0xFF000000u;
    }
}

// Map the dequeued buffer for the CPU (design §2.3a): OH_NativeBuffer_Map, else the dma-buf directly with a SYNC
// START.  Fills h->va / path / fd / mapLen / syncStarted; returns 0, -EINVAL (bad handle) or -EIO / -EACCES.
int mapBuffer(Entry* e, const HandleInfo& hi, Held* h) {
    void* va = nullptr;
    int mrc = g_ops.ohMap(h->buf, &va);
    if (mrc == 0 && va != nullptr) {
        h->va = va;
        h->path = PATH_OH_MAP;
        if (e->lastPath != PATH_OH_MAP) { e->lastPath = PATH_OH_MAP; logf(0, "cpu lock map path=oh_map"); }
        return 0;
    }
    // A known size >= stride * height is checked for every buffer before mapping (lock); here the fd must exist.
    if (hi.fd < 0) {
        logf(2, "cpu lock: oh_map rc=%d and no usable dma-buf (fd=%d size=%d stride=%d h=%d)", mrc, hi.fd, hi.size,
             hi.stride, hi.height);
        return -EINVAL;
    }
    // The handle's virAddr is never used: after IPC it is another process's address (GLM r4).  size is a positive
    // int32 here, so it fits size_t.
    const size_t len = static_cast<size_t>(hi.size);
    int err = 0;
    void* mv = g_ops.mmapFd(hi.fd, len, &err);
    if (mv == nullptr) {
        logf(2, "cpu lock: oh_map rc=%d, dma-buf mmap failed errno=%d%s", mrc, err,
             err == EACCES ? " (SELinux? look for an avc denial on the dma-buf)" : "");
        return err == EACCES ? -EACCES : -EIO;
    }
    int src = g_ops.dmaSync(hi.fd, kSyncStart | kSyncRw);
    if (src != 0) {
        g_ops.munmapFd(mv, len);
        logf(2, "cpu lock: dma-buf SYNC START failed rc=%d", src);
        return -EIO;
    }
    h->va = mv;
    h->path = PATH_DMABUF;
    h->fd = hi.fd;
    h->mapLen = len;
    h->syncStarted = true;
    if (e->lastPath != PATH_DMABUF) { e->lastPath = PATH_DMABUF; logf(0, "cpu lock map path=dmabuf (oh_map rc=%d)", mrc); }
    return 0;
}

}  // namespace

// Lock order: g_regLock, then the entry's m.  attach / claimEgl count a holder while still holding g_regLock, and
// detach decides and erases under both, so a holder is never counted on an entry that is being erased -- which would
// leave, say, the EGL owner on an orphaned entry while find() hands a new wrapper a fresh one (r1 GLM 2).
void attach(void* w) {
    if (!w) return;
    const uint64_t k = keyOf(w);
    std::lock_guard<std::mutex> rl(g_regLock);
    auto& slot = g_reg[k];
    if (!slot) slot = std::make_shared<Entry>();
    std::lock_guard<std::mutex> l(slot->m);
    slot->attached++;
}

// Gives back one holder count (a wrapper's attach, or with egl an EGL claim) and erases the entry when nothing holds it.
// The decision (counts, the erase) is made under both locks, atomically with attach / claimEgl's find-or-make (r1 GLM 2).
// A buffer the departing holder still has locked is taken out of the entry there and undone only after both locks are
// released: its Unmap / SYNC END / munmap / Abort must not hold the registry lock, which every other window's
// entry points take (r2 Codex 2).
static void dropHolder(const void* who, void* w, bool egl) {
    const uint64_t k = keyOf(w);
    Held toUndo;
    bool undo = false;
    {
        std::lock_guard<std::mutex> rl(g_regLock);
        auto it = g_reg.find(k);
        if (it == g_reg.end()) return;
        std::shared_ptr<Entry> e = it->second;
        std::lock_guard<std::mutex> l(e->m);
        if (egl) {
            if (e->eglClaims == 0) return;   // nothing claimed: nothing to give back (r1 GLM 7)
            e->eglClaims--;
            if (e->eglClaims == 0 && e->api == API_EGL) e->api = API_NONE;
        } else if (e->hasHeld && e->held.who == who) {
            toUndo = e->held;
            e->held = Held();
            e->hasHeld = false;
            e->draining++;
            undo = true;
        }
        if (e->attached > 0) e->attached--;
        if (e->attached == 0 && e->eglClaims == 0 && !e->hasHeld && e->draining == 0) g_reg.erase(it);
    }   // both locks released
    if (!undo) return;
    unwindBuffer(w, toUndo, "holder destroyed");
    // The abort is done: the window is free again, and the erase decision is made again under both locks.
    std::lock_guard<std::mutex> rl(g_regLock);
    auto it = g_reg.find(k);
    if (it == g_reg.end()) return;
    std::shared_ptr<Entry> e = it->second;
    std::lock_guard<std::mutex> l(e->m);
    if (e->draining > 0) e->draining--;
    if (e->draining == 0) e->drained.notify_all();   // a waiting EGL claim retries from the registry (r4 Codex 2)
    if (e->attached == 0 && e->eglClaims == 0 && !e->hasHeld && e->draining == 0) g_reg.erase(it);
}

void detach(const void* who, void* w) {
    dropHolder(who, w, false);
}

void setRequestedFormat(void* w, int32_t androidFormat) {
    auto e = find(w);
    if (!e) return;
    std::lock_guard<std::mutex> l(e->m);
    e->reqFormat = androidFormat;
}

int opBegin(void* w) {
    auto e = find(w);
    if (!e) return 0;
    std::lock_guard<std::mutex> l(e->m);
    if (e->hasHeld || e->draining > 0) return -EBUSY;
    e->opsInFlight++;
    return 0;
}

void opEnd(void* w) {
    auto e = find(w);
    if (!e) return;
    std::lock_guard<std::mutex> l(e->m);
    if (e->opsInFlight > 0) e->opsInFlight--;
}

// A CPU holder refuses the claim at once.  A buffer still being undone after its holder was destroyed only delays it:
// the claim waits for the undo (bounded by kDrainMs) holding the entry's m alone, never g_regLock, then starts again
// from the registry -- the drained entry may have been erased, and another made, meanwhile (r4 Codex 2).
int claimEgl(void* w) {
    if (!w) return -EINVAL;
    const uint64_t k = keyOf(w);
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(kDrainMs);
    for (;;) {
        std::shared_ptr<Entry> e;
        {
            std::lock_guard<std::mutex> rl(g_regLock);
            auto& slot = g_reg[k];
            if (!slot) slot = std::make_shared<Entry>();
            e = slot;
            std::lock_guard<std::mutex> l(e->m);
            if (e->hasHeld) {
                logf(1, "EGL claim refused: a CPU buffer is locked on this window");
                return -EBUSY;
            }
            if (e->draining == 0) {
                e->eglClaims++;
                e->attached++;
                e->api = API_EGL;
                return 0;
            }
        }   // both locks released: the wait holds the entry's m only
        std::unique_lock<std::mutex> l(e->m);
        if (!e->drained.wait_until(l, deadline, [&e] { return e->draining == 0; })) {
            logf(1, "EGL claim refused: a destroyed holder's CPU buffer still being undone after %d ms", kDrainMs);
            return -EBUSY;
        }
    }
}

void releaseEgl(void* w) {
    dropHolder(nullptr, w, true);
}

void onConnect(void* w) {
    auto e = find(w);
    if (!e) return;
    std::lock_guard<std::mutex> l(e->m);
    e->disconnected = false;
}

void onDisconnect(void* w) {
    auto e = find(w);
    if (!e) return;
    std::lock_guard<std::mutex> l(e->m);
    unwindHeld(w, e.get(), "disconnect");
    if (e->api == API_CPU) e->api = API_NONE;
    e->disconnected = true;
}

int lock(const void* who, void* w, int32_t outstanding, Out* out, int32_t* dirty) {
    if (out) memset(out, 0, sizeof(*out));
    if (!w || !out) return -EINVAL;
    auto e = find(w);
    if (!e) return -EINVAL;
    std::lock_guard<std::mutex> l(e->m);   // held for the whole LOCK (design §1)
    if (e->disconnected) return -ENOTCONN;
    if (e->hasHeld || e->draining > 0) return -EBUSY;
    if (e->eglClaims > 0 || e->api == API_EGL || e->opsInFlight > 0 || outstanding > 0) {
        logf(1, "cpu lock refused: GL owner or producer op active (egl=%d inFlight=%d outstanding=%d)",
             e->eglClaims, e->opsInFlight, outstanding);
        return -EBUSY;
    }
    // The format: the one perform asked for, else the window's current OH format (OH's default RGBA_8888).
    int32_t req = e->reqFormat;
    if (req == 0) {
        int32_t cur = kOhRgba;
        g_ops.getFormat(w, &cur);
        req = androidFormatOf(cur);
    }
    bool forceAlpha = false;
    int32_t ohFmt = ohFormatFor(req, &forceAlpha);
    if (ohFmt < 0) {
        logf(1, "cpu lock refused: format %d not served (RGBA / RGBX / BGRA only)", req);
        return -EINVAL;
    }
    int32_t cur = -1;
    g_ops.getFormat(w, &cur);
    if (cur != ohFmt) {
        int frc = g_ops.setFormat(w, ohFmt);
        if (frc != 0) {
            logf(2, "cpu lock: SET_FORMAT %d failed rc=%d", ohFmt, frc);
            return -EINVAL;
        }
        if (forceAlpha && !e->loggedSticky) {
            e->loggedSticky = true;
            logf(0, "cpu lock: RGBX served as RGBA_8888; the OH format stays RGBA after the CPU claim (design §2.4a)");
        }
    }
    if (e->api != API_CPU) {
        int urc = g_ops.setUsage(w, kLockUsage);
        if (urc != 0) {
            logf(2, "cpu lock: SET_USAGE 0x%llx failed rc=%d", (unsigned long long)kLockUsage, urc);
            return -EIO;
        }
        e->api = API_CPU;
    }
    Held h;
    h.who = who;
    const uint64_t t0 = g_ops.nowUs();
    int fence = -1;
    int rrc = g_ops.requestBuffer(w, &h.buf, &fence);
    if (rrc != 0 || h.buf == nullptr) {
        if (fence >= 0) g_ops.waitFence(fence, 0);   // closes it
        logf(2, "cpu lock: RequestBuffer failed rc=%d", rrc);
        return -EIO;
    }
    int wrc = g_ops.waitFence(fence, kFenceMs);
    if (wrc != 0) {
        g_ops.abortBuffer(w, h.buf);
        logf(2, "cpu lock: acquire fence wait rc=%d -> buffer aborted", wrc);
        return wrc == -ETIMEDOUT ? -ETIMEDOUT : -EIO;
    }
    HandleInfo hi = {-1, 0, 0, 0, 0, -1};
    int bpp = 4;
    bool ok = g_ops.handleInfo(h.buf, &hi) && hi.format == ohFmt && hi.width > 0 && hi.height > 0
              && (int64_t)hi.stride >= (int64_t)hi.width * bpp && hi.stride % bpp == 0
              && hi.size > 0 && (int64_t)hi.stride * hi.height <= (int64_t)hi.size;   // the write bound, every path (r1 Codex 1)
    if (!ok) {
        g_ops.abortBuffer(w, h.buf);
        logf(2, "cpu lock: buffer refused (format=%d want=%d w=%d h=%d stride=%d size=%d)", hi.format, ohFmt,
             hi.width, hi.height, hi.stride, hi.size);
        return -EINVAL;
    }
    int mrc = mapBuffer(e.get(), hi, &h);
    if (mrc != 0) {
        g_ops.abortBuffer(w, h.buf);
        return mrc;
    }
    h.width = hi.width;
    h.height = hi.height;
    h.stride = hi.stride;
    h.forceAlpha = forceAlpha;
    h.lockedAt = g_ops.nowUs();
    h.lockUs = h.lockedAt - t0;
    out->width = hi.width;
    out->height = hi.height;
    out->stride = hi.stride / bpp;
    out->format = req;
    out->bits = h.va;
    if (req == kAndroidYv12) {
        const int32_t yStride = (hi.width + 15) & ~15;
        const int32_t cStride = ((yStride / 2) + 15) & ~15;
        const int32_t cHeight = (hi.height + 1) / 2;
        const size_t need = static_cast<size_t>(yStride) * static_cast<size_t>(hi.height) +
                            static_cast<size_t>(cStride) * static_cast<size_t>(cHeight) * 2u;
        if (e->yv12Scratch.size() < need) e->yv12Scratch.resize(need);
        h.isYv12 = true;
        h.yv12Stride = yStride;
        out->stride = yStride;
        out->bits = e->yv12Scratch.data();
    }
    if (dirty) { dirty[0] = 0; dirty[1] = 0; dirty[2] = hi.width; dirty[3] = hi.height; }
    e->held = h;
    e->hasHeld = true;
    return 0;
}

static const char* pathName(int path) {
    return path == PATH_OH_MAP ? "oh_map" : path == PATH_DMABUF ? "dmabuf" : path < 0 ? "mixed" : "none";
}

// One posted frame into the window's cost; the line and a fresh count every kCostEvery frames (design §5).
static void addCost(Entry* e, int path, const uint64_t (&us)[COST_PHASES]) {
    Cost& c = e->cost;
    if (c.n == 0) c.path = path;
    else if (c.path != path) c.path = -1;
    for (int i = 0; i < COST_PHASES; i++) {
        c.sum[i] += us[i];
        if (us[i] > c.max[i]) c.max[i] = us[i];
    }
    if (++c.n < kCostEvery) return;
    auto avg = [&c](int i) { return (unsigned long long)(c.sum[i] / (uint64_t)c.n); };
    auto mx = [&c](int i) { return (unsigned long long)c.max[i]; };
    logf(0, "cpu lock cost path=%s frames=%d us avg/max: lock=%llu/%llu draw=%llu/%llu alpha=%llu/%llu unmap=%llu/%llu "
         "flush=%llu/%llu", pathName(c.path), c.n, avg(COST_LOCK), mx(COST_LOCK), avg(COST_DRAW), mx(COST_DRAW),
         avg(COST_ALPHA), mx(COST_ALPHA), avg(COST_UNMAP), mx(COST_UNMAP), avg(COST_FLUSH), mx(COST_FLUSH));
    c = Cost();
}

int unlockAndPost(const void* who, void* w) {
    auto e = find(w);
    if (!e) return -EINVAL;
    std::lock_guard<std::mutex> l(e->m);
    if (!e->hasHeld || e->held.who != who) return -EINVAL;
    Held& h = e->held;
    const int path = h.path;
    const uint64_t u0 = g_ops.nowUs();
    uint64_t alphaUs = 0;
    if (h.forceAlpha) {
        forceOpaque(h.va, h.width, h.height, h.stride);
        alphaUs = g_ops.nowUs() - u0;
    } else if (h.isYv12 && !e->yv12Scratch.empty()) {
        convertYv12ToRgba(e->yv12Scratch.data(), h.yv12Stride,
                          h.va, h.width, h.height, h.stride);
        alphaUs = (g_ops.nowUs() - u0);
    }
    if (h.path == PATH_DMABUF) {
        int erc = g_ops.dmaSync(h.fd, kSyncEnd | kSyncRw);
        h.syncStarted = false;
        if (erc != 0) {
            // No cache clean = stale pixels for the device: never flush it (design §2.3a).
            g_ops.munmapFd(h.va, h.mapLen);
            h.va = nullptr;
            h.path = PATH_NONE;
            unwindHeld(w, e.get(), "SYNC END failed");
            return -EIO;
        }
        int urc = g_ops.munmapFd(h.va, h.mapLen);
        h.va = nullptr;
        h.path = PATH_NONE;
        if (urc != 0) {
            unwindHeld(w, e.get(), "munmap failed");
            return -EIO;
        }
    } else if (h.path == PATH_OH_MAP) {
        int urc = g_ops.ohUnmap(h.buf);
        h.path = PATH_NONE;
        if (urc != 0) {
            unwindHeld(w, e.get(), "Unmap failed");
            return -EIO;
        }
    }
    const uint64_t u2 = g_ops.nowUs();
    int frc = g_ops.flushFull(w, h.buf);
    if (frc != 0) {
        unwindHeld(w, e.get(), "Flush failed");
        return -EIO;
    }
    const uint64_t u3 = g_ops.nowUs();
    const uint64_t us[COST_PHASES] = {h.lockUs, u0 - h.lockedAt, alphaUs, u2 - (u0 + alphaUs), u3 - u2};
    addCost(e.get(), path, us);
    e->held = Held();
    e->hasHeld = false;
    return 0;
}

bool isLocked(void* w) {
    auto e = find(w);
    if (!e) return false;
    std::lock_guard<std::mutex> l(e->m);
    return e->hasHeld;
}

size_t entryCount() {
    std::lock_guard<std::mutex> l(g_regLock);
    return g_reg.size();
}

// ---- real ops ----
#ifndef OH_WINDOW_OWNER_HOST_TEST
namespace {

// The BufferHandle fields read here, at the offsets DESIGN §0 pins (OH 7.0.0.39 buffer_handle.h, LP64).
static_assert(offsetof(BufferHandle, fd) == 0 && offsetof(BufferHandle, width) == 4 && offsetof(BufferHandle, stride) == 8
              && offsetof(BufferHandle, height) == 12 && offsetof(BufferHandle, size) == 16
              && offsetof(BufferHandle, format) == 20 && offsetof(BufferHandle, usage) == 24,
              "BufferHandle layout drift");

int32_t realRequest(void* w, void** b, int* fence) {
    return OH_NativeWindow_NativeWindowRequestBuffer(static_cast<OHNativeWindow*>(w),
                                                      reinterpret_cast<OHNativeWindowBuffer**>(b), fence);
}
int32_t realFlushFull(void* w, void* b) {
    Region region = {nullptr, 0};   // rects == nullptr: the whole buffer (external_window.h)
    return OH_NativeWindow_NativeWindowFlushBuffer(static_cast<OHNativeWindow*>(w), static_cast<OHNativeWindowBuffer*>(b), -1,
                                                    region);
}
int32_t realAbort(void* w, void* b) {
    return OH_NativeWindow_NativeWindowAbortBuffer(static_cast<OHNativeWindow*>(w), static_cast<OHNativeWindowBuffer*>(b));
}
int32_t realSetUsage(void* w, uint64_t usage) {
    return OH_NativeWindow_NativeWindowHandleOpt(static_cast<OHNativeWindow*>(w), SET_USAGE, usage);
}
int32_t realSetFormat(void* w, int32_t fmt) {
    return OH_NativeWindow_NativeWindowHandleOpt(static_cast<OHNativeWindow*>(w), SET_FORMAT, fmt);
}
int32_t realGetFormat(void* w, int32_t* fmt) {
    return OH_NativeWindow_NativeWindowHandleOpt(static_cast<OHNativeWindow*>(w), GET_FORMAT, fmt);
}
bool realHandleInfo(void* b, HandleInfo* out) {
    BufferHandle* bh = OH_NativeWindow_GetBufferHandleFromNative(static_cast<OHNativeWindowBuffer*>(b));
    if (bh == nullptr) return false;
    *out = HandleInfo{bh->fd, bh->width, bh->height, bh->stride, bh->size, bh->format};
    return true;
}
int32_t realOhMap(void* b, void** va) {
    OH_NativeBuffer* nb = nullptr;
    if (OH_NativeBuffer_FromNativeWindowBuffer(static_cast<OHNativeWindowBuffer*>(b), &nb) != 0 || nb == nullptr) return -1;
    return OH_NativeBuffer_Map(nb, va);
}
int32_t realOhUnmap(void* b) {
    OH_NativeBuffer* nb = nullptr;
    if (OH_NativeBuffer_FromNativeWindowBuffer(static_cast<OHNativeWindowBuffer*>(b), &nb) != 0 || nb == nullptr) return -1;
    return OH_NativeBuffer_Unmap(nb);
}
void* realMmapFd(int fd, size_t len, int* err) {
    void* p = mmap(nullptr, len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED) { *err = errno; return nullptr; }
    return p;
}
int realMunmap(void* va, size_t len) {
    return munmap(va, len) == 0 ? 0 : -errno;
}
int realDmaSync(int fd, uint64_t flags) {
    struct dma_buf_sync s = {flags};
    for (;;) {
        if (ioctl(fd, DMA_BUF_IOCTL_SYNC, &s) == 0) return 0;
        if (errno != EINTR) return -errno;
    }
}
int realWaitFence(int fd, int ms) {
    if (fd < 0) return 0;
    int r;
    for (;;) {
        struct pollfd p = {fd, POLLIN, 0};
        int n = poll(&p, 1, ms);
        if (n > 0) { r = (p.revents & (POLLERR | POLLNVAL)) || !(p.revents & POLLIN) ? -EIO : 0; break; }
        if (n == 0) { r = -ETIMEDOUT; break; }
        if (errno != EINTR) { r = -EIO; break; }
    }
    close(fd);
    return r;
}
bool realSurfaceId(void* w, uint64_t* id) {
    return OH_NativeWindow_GetSurfaceId(static_cast<OHNativeWindow*>(w), id) == 0;
}
uint64_t realNowUs() {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000u + (uint64_t)ts.tv_nsec / 1000u;
}
void realLog(int level, const char* msg) {
    if (level >= 2) LOGE("%{public}s", msg);
    else if (level == 1) LOGW("%{public}s", msg);
    else LOGI("%{public}s", msg);
}

}  // namespace

Ops g_ops = {realRequest, realFlushFull, realAbort, realSetUsage, realSetFormat, realGetFormat, realHandleInfo,
             realOhMap, realOhUnmap, realMmapFd, realMunmap, realDmaSync, realWaitFence, realLog, realSurfaceId,
             realNowUs};
#endif

}  // namespace oh_cpu
