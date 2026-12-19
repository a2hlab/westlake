/*
 * oh_window_owner.h -- CPU drawing (ANativeWindow_lock / unlockAndPost) on an OH window, and the per-OH-window
 * producer ownership that keeps it apart from the GL producer (T25, evidence/T25-lockcanvas/DESIGN.md v3.1).
 *
 * One registry entry per producer surface (keyed by OH_NativeWindow_GetSurfaceId, else the OHNativeWindow* itself), so it
 * is shared by every AdapterAnw wrapping it, by OHEglSurfaceAdapter (which makes its own OHNativeWindow object over the
 * same producer) and by the Mali EGL glue (gpu-mali/egl-glue/glue_window.c), which hands Mali the OH window directly:
 *   - the owner: none, EGL (counted claims) or CPU (LOCK claims it itself; ANativeWindow_lock issues no connect);
 *   - while a CPU buffer is locked, every other producer entry answers -EBUSY (two-way exclusion, design §1);
 *   - LOCK holds the entry for its whole run; producer entries only check and count under it (a blocking OH
 *     RequestBuffer never runs under the entry lock).
 * Every OH / kernel call goes through Ops, real by default (oh_window_owner.cpp) and faked by
 * tool/tests/host_anw_cpu_lock_test.py.  No AOSP header: the bridge copies Out into its ANativeWindow_Buffer.
 */
#ifndef OH_WINDOW_OWNER_H
#define OH_WINDOW_OWNER_H

#include <stddef.h>
#include <stdint.h>

// The OH window (OHNativeWindow*) and buffer (OHNativeWindowBuffer*) are passed as void*: OH's headers name the window
// `struct NativeWindow` while the bridge forward-declares `struct OHNativeWindow`, and these C++ functions must link
// from both translation units.

namespace oh_cpu {

// What OH reports for a dequeued buffer (BufferHandle fields); stride in bytes.
struct HandleInfo {
    int32_t fd;
    int32_t width;
    int32_t height;
    int32_t stride;
    int32_t size;
    int32_t format;     // OH pixel format
};

struct Ops {
    int32_t (*requestBuffer)(void* w, void** buf, int* fenceFd);
    int32_t (*flushFull)(void* w, void* buf);          // fence -1, full damage
    int32_t (*abortBuffer)(void* w, void* buf);
    int32_t (*setUsage)(void* w, uint64_t usage);
    int32_t (*setFormat)(void* w, int32_t ohFormat);
    int32_t (*getFormat)(void* w, int32_t* ohFormat);
    bool    (*handleInfo)(void* buf, HandleInfo* out);
    int32_t (*ohMap)(void* buf, void** va);                     // FromNativeWindowBuffer + Map
    int32_t (*ohUnmap)(void* buf);
    void*   (*mmapFd)(int fd, size_t len, int* err);                         // nullptr + *err on failure
    int     (*munmapFd)(void* va, size_t len);
    int     (*dmaSync)(int fd, uint64_t flags);                              // 0 or -errno (EINTR retried inside)
    int     (*waitFence)(int fd, int timeoutMs);                             // 0 / -ETIMEDOUT / -EIO; closes fd
    void    (*log)(int level, const char* msg);                              // 0 info, 1 warn, 2 error
    bool    (*surfaceId)(void* w, uint64_t* id);                   // the producer's unique id
    uint64_t (*nowUs)();                                                     // monotonic microseconds (cost line, design §5)
};
extern Ops g_ops;

// DMA_BUF_IOCTL_SYNC flags (linux/dma-buf.h), stated here so the host test needs no kernel header.
constexpr uint64_t kSyncRead  = 1u << 0;
constexpr uint64_t kSyncWrite = 2u << 0;
constexpr uint64_t kSyncRw    = kSyncRead | kSyncWrite;
constexpr uint64_t kSyncStart = 0u << 2;
constexpr uint64_t kSyncEnd   = 1u << 2;

constexpr uint64_t kLockUsage   = 0xb;   // CPU_READ | CPU_WRITE | MEM_DMA (probe rows 1-2, design §0.1)
constexpr int      kFenceMs     = 500;
constexpr int      kDrainMs     = 500;
constexpr int      kCostEvery   = 60;    // one cost line per this many posted frames per window (design §5)   // an EGL claim's wait for a destroyed holder's buffer undo (r4 Codex 2)

// The locked buffer as the caller sees it (copied into ANativeWindow_Buffer by the bridge); stride in pixels.
struct Out {
    int32_t width;
    int32_t height;
    int32_t stride;
    int32_t format;     // the Android format the window asked for (RGBX stays RGBX, design §2.4a)
    void*   bits;
};

// Registry lifetime: every AdapterAnw / EGL adapter holding the OH window attaches once and detaches once.
void attach(void* w);
void detach(const void* who, void* w);   // unwinds a buffer `who` still has locked

// The Android format a perform SET_BUFFERS_FORMAT / GEOMETRY asked for (0 = none asked).
void setRequestedFormat(void* w, int32_t androidFormat);

// Producer entries of the AdapterAnw (dequeue / queue / cancel / geometry / format / usage / connect): -EBUSY while
// a CPU buffer is locked, else 0 and the op is counted in flight until opEnd.
int  opBegin(void* w);
void opEnd(void* w);

// EGL ownership (glue_window.c eglCreateWindowSurface / eglDestroySurface, OHEglSurfaceAdapter): -EBUSY while a CPU
// buffer is locked.  A claim attaches, a release detaches.
int  claimEgl(void* w);
void releaseEgl(void* w);

// API_CONNECT clears the disconnected state; API_DISCONNECT / B-4 abandon unwind a locked buffer (Unmap / SYNC END +
// munmap, then Abort), release the CPU claim and mark the window disconnected (LOCK: -ENOTCONN until a connect).
void onConnect(void* w);
void onDisconnect(void* w);

// NATIVE_WINDOW_LOCK / UNLOCK_AND_POST.  `outstanding`: buffers the caller's AdapterAnw has dequeued and not returned.
// dirty: [left, top, right, bottom] in/out, may be null; set to the whole buffer (no copy-back, design §5).
int lock(const void* who, void* w, int32_t outstanding, Out* out, int32_t* dirty);
int unlockAndPost(const void* who, void* w);

// For tests and logs.
bool isLocked(void* w);
size_t entryCount();

}  // namespace oh_cpu

#endif  // OH_WINDOW_OWNER_H
