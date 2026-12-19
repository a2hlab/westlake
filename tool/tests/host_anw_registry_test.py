#!/usr/bin/env python3
"""Host test of T150: the bridge's live-shim registry (oh_anativewindow_bridge.cpp).

Before T150 every exported oh_anw_* that takes a caller's window decided "is it a shim" with as_adapter, which reads
AdapterAnw::magic at offsetof(AdapterAnw, magic) -- 0xc8 on arm64 -- before anything says the pointer is a shim.  The Mali
EGL glue asks oh_anw_get_oh about every window given to eglCreateWindowSurface, an OH NativeWindow (0x90 bytes) among
them: a read past the end of a shorter object.  T150 answers from a registry of live shims, by pointer value.

What is compiled for real, cut out of oh_anativewindow_bridge.cpp: the AdapterAnw block (layout, as_adapter, the registry,
anw_base_incRef / decRef) and the external entries in FUNCS; the shim is built by the placement-new lines of the real
oh_anw_wrap, then registered as oh_anw_wrap does.  OH, the T25 owner registry and the SurfaceTexture lookup are fakes
that record every call out.  g_anwLiveLock is swapped for a mutex that knows its owner, so a call out while the registry
lock is held is seen.  Built with -fsanitize=address,undefined when the toolchain links it.

(1) A foreign window is never read: a PROT_NONE page (any read faults) and a 0x90-byte heap object (ASan) handed to every
    external entry -> 0 / nullptr / -1 / -EINVAL, no call out.  Control: in a forked child, as_adapter on the same page
    dies by a signal (the probe does detect a read).
(2) A shim: every entry answers from it (get_oh, is_ours, strong_count, try_acquire / release, last_frame_id,
    mark_layer + is_counted, mark_abandoned, set_buffers_dimensions -> perform, abandon); after oh_anw_destroy, and after
    the last decRef, it is no longer one.
(3) The registry lock is never held across a call out (OH, the owner registry, the SurfaceTexture lookup, perform).
(4) Destroy race: oh_anw_get_oh in a tight loop against a concurrent oh_anw_destroy, 2000 rounds; freed memory is
    poisoned before free.  Every answer is the shim's OH window or nullptr.  The overlap is forced, not hoped for
    (T179: a start barrier alone let the destroy win every round under ASan): each round's destroy
    starts only once the reader has answered once, and the fake detach -- inside oh_anw_destroy, after the unregister
    and before the free -- waits (2 s at most) until a get_oh has started there; the reader's last read follows the
    destroy.  Checked every round: OH window seen, then nullptr; a get_oh inside the destroy, answering nullptr --
    seen both by the hook (a late reader cannot count a round) and by the reader (a hook that never waits cannot).
(5) Cost: ns per oh_anw_is_ours / oh_anw_last_frame_id with 64 live shims, 1 thread and 4 threads (printed; a loose bound).
(6) Static: oh_anw_wrap registers once built; oh_anw_destroy unregisters first; get_oh copies a->oh inside the registry
    lock; the registry lock scopes call nothing but the set; every exported entry that takes a window uses the registry
    (the set of such entries is pinned, so a new one must be listed here).
--selftest-mutations applies source mutations to the bridge; each must fail a check.  Needs clang++ or g++ (exit 3 with
--require-cxx when there is none, else SKIP).
Run: python3 tool/tests/host_anw_registry_test.py [--selftest-mutations] [--require-cxx]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANW = ROOT / 'src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp'

# Every exported entry that takes a caller's window (T150's list).  oh_anw_wrap takes an OH window; the T25
# oh_anw_owner_claim_egl / release_egl take an OH window and key the owner registry by its value.
ENTRIES = ['oh_anw_set_buffers_dimensions', 'oh_anw_destroy', 'oh_anw_get_oh', 'oh_anw_try_acquire', 'oh_anw_try_release',
           'oh_anw_is_ours', 'oh_anw_last_frame_id', 'oh_anw_mark_abandoned', 'oh_anw_abandon', 'oh_anw_strong_count',
           'oh_anw_mark_layer', 'oh_anw_is_counted', 'oh_anw_ref_counted', 'oh_anw_unref_counted', 'oh_anw_acquire',
           'oh_anw_release']
# ... of which these decide through another entry (is_counted); acquire / release ask the registry first (T150 r1)
DELEGATING = {'oh_anw_ref_counted', 'oh_anw_unref_counted'}
FUNCS = ENTRIES


def block(text, start):
    """The text from regex `start` to the brace that closes the first { after it."""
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


def fn(src, name):
    if name == 'oh_anw_wrap':
        return block(src, r'^extern "C" struct ANativeWindow\* oh_anw_wrap\(')
    return block(src, r'^(?:extern "C" )?\w+\*? ?%s\(' % name)


PRE = r'''
#include <atomic>
#include <cerrno>
#include <chrono>
#include <csignal>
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
#include <vector>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
// the real AOSP layout: AdapterAnw::magic lands at sizeof(ANativeWindow) + 8 (0xc8 on a 64-bit host), as on the board
#include <system/window.h>
struct NativeWindowBuffer;
typedef struct NativeWindowBuffer OHNativeWindowBuffer;
struct OHNativeWindow;
#define ALOGI(...) ((void)0)
#define ALOGW(...) ((void)0)
#define ALOGE(...) ((void)0)
// g_anwLiveLock's stand-in: a mutex that knows its owner, so a call out under it is seen
struct TrackedMutex {
    std::mutex m;
    std::atomic<std::thread::id> owner{};
    void lock() { m.lock(); owner.store(std::this_thread::get_id()); }
    void unlock() { owner.store(std::thread::id()); m.unlock(); }
    bool heldByMe() const { return owner.load() == std::this_thread::get_id(); }
};
static TrackedMutex* g_regLock = nullptr;
static std::atomic<int> g_out{0}, g_outUnderLock{0};
static void callOut() { g_out++; if (g_regLock && g_regLock->heldByMe()) g_outUnderLock++; }
// (4): set while a destroy race runs; oh_anw_destroy calls detach after its unregister and before the free.
static void (*g_onDetach)() = nullptr;
namespace oh_cpu {
inline void attach(void*) {}
inline void detach(const void*, void*) { callOut(); if (g_onDetach) g_onDetach(); }
inline void releaseEgl(void*) { callOut(); }
inline void onDisconnect(void*) { callOut(); }
}
extern "C" int32_t OH_NativeWindow_NativeObjectUnreference(void*) { callOut(); return 0; }
extern "C" int32_t NativeWindowDisconnect(OHNativeWindow*) { callOut(); return 0; }
extern "C" int32_t OH_NativeWindow_GetSurfaceId(OHNativeWindow*, uint64_t* id) { *id = 7; return 0; }   // wrap's probe
// oh_st_owns_window is a pointer compare against oh_surface_texture's own set (never a read of the window): not a call
// out for the foreign-window count, but the registry lock must not be held across it either
static std::atomic<int> g_stAsked{0};
static const void* g_stOwned[4];   // the windows the fake SurfaceTexture set holds (a pointer set, as the real one)
extern "C" int oh_st_owns_window(const struct ANativeWindow* w) {
    g_stAsked++;
    if (g_regLock && g_regLock->heldByMe()) g_outUnderLock++;
    for (const void* o : g_stOwned) if (o == w) return 1;
    return 0;
}
extern "C" void oh_anw_destroy(struct ANativeWindow* aosp);
static void test_free(void* p, size_t n) { std::memset(p, 0xA5, n); std::free(p); }   // poisoned, then freed
namespace {
@@META@@
}  // namespace
// get_oh's reads of a->oh go through here (build() rewrites them): a read without the registry lock is counted
static std::atomic<int> g_ohReads{0}, g_ohReadsUnlocked{0};
template <class T> static OHNativeWindow* oh_read(T* a) {
    g_ohReads++;
    if (!g_regLock || !g_regLock->heldByMe()) g_ohReadsUnlocked++;
    return a->oh;
}
@@FUNCS@@
'''

MAIN = r'''
static int g_pass = 0, g_fail = 0;
#define CHECK(c, m) do { if (c) { g_pass++; } else { g_fail++; std::printf("FAIL %s\n", m); } } while (0)
static int g_perform = 0;
static int fake_perform(struct ANativeWindow*, int op, ...) { callOut(); g_perform += (op == NATIVE_WINDOW_SET_BUFFERS_DIMENSIONS); return 0; }
static OHNativeWindow* fakeOh(int i) { return reinterpret_cast<OHNativeWindow*>(static_cast<uintptr_t>(0x1000 + 16 * i)); }
static ANativeWindow* make_shim(OHNativeWindow* oh) {   // oh_anw_wrap's own lines: placement-new .. registration
    auto* a = reinterpret_cast<AdapterAnw*>(std::calloc(1, sizeof(AdapterAnw)));
    a->aosp.common.incRef = anw_base_incRef;
    a->aosp.common.decRef = anw_base_decRef;
    a->aosp.perform = fake_perform;
@@WRAP@@
}
static void foreign(void* p, const char* what) {
    char m[160];
    auto* w = reinterpret_cast<ANativeWindow*>(p);
    const int out0 = g_out.load();
#define F(c, s) do { std::snprintf(m, sizeof m, "%s: %s", what, s); CHECK(c, m); } while (0)
    F(oh_anw_get_oh(w) == nullptr, "get_oh -> nullptr");
    F(oh_anw_is_ours(p) == 0, "is_ours -> 0");
    F(oh_anw_last_frame_id(p) == 0, "last_frame_id -> 0");
    F(oh_anw_try_acquire(w) == 0, "try_acquire -> 0");
    F(oh_anw_try_release(w) == 0, "try_release -> 0");
    F(oh_anw_strong_count(w) == -1, "strong_count -> -1");
    F(oh_anw_is_counted(p) == 0, "is_counted -> 0");
    F(oh_anw_set_buffers_dimensions(w, 64, 64) == -EINVAL, "set_buffers_dimensions -> -EINVAL");
    oh_anw_mark_abandoned(w);
    oh_anw_mark_layer(w);
    oh_anw_abandon(w);
    oh_anw_ref_counted(p);
    oh_anw_unref_counted(p);
    oh_anw_acquire(p);
    oh_anw_release(p);
    oh_anw_destroy(w);
    F(g_out.load() == out0, "no call out for a foreign window");
#undef F
}
int main() {
    g_regLock = &g_anwLiveLock;
    // (1) foreign windows
    void* page = mmap(nullptr, 4096, PROT_NONE, MAP_PRIVATE | MAP_ANON, -1, 0);
    CHECK(page != MAP_FAILED, "mmap PROT_NONE");
    pid_t pid = fork();
    if (pid == 0) {   // control: the page faults on a read (as_adapter is the pre-T150 check)
        volatile bool r = as_adapter(reinterpret_cast<ANativeWindow*>(page)) != nullptr;
        (void)r;
        _exit(0);
    }
    int st = 0;
    waitpid(pid, &st, 0);
    // a signal, or ASan's SEGV report (exitcode 23): either way the read was seen
    CHECK(WIFSIGNALED(st) || (WIFEXITED(st) && WEXITSTATUS(st) != 0), "control: as_adapter on the PROT_NONE page faults (the probe sees a read)");
    foreign(page, "PROT_NONE page");
    // a 0x90-byte OH NativeWindow that ends exactly at a PROT_NONE guard page: as_adapter's read at 0xc8 (and perform at
    // 0x98) falls on the guard page, as it would for an object at a heap page end on the board
    const size_t pg = static_cast<size_t>(sysconf(_SC_PAGESIZE));   // 16 KiB on Apple silicon
    char* two = static_cast<char*>(mmap(nullptr, 2 * pg, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0));
    CHECK(two != MAP_FAILED && mprotect(two + pg, pg, PROT_NONE) == 0, "mmap + guard page");
    void* oh90 = two + pg - 0x90;
    std::memset(oh90, 0, 0x90);
    pid = fork();
    if (pid == 0) {
        volatile bool r = as_adapter(reinterpret_cast<ANativeWindow*>(oh90)) != nullptr;
        (void)r;
        _exit(0);
    }
    waitpid(pid, &st, 0);
    CHECK(WIFSIGNALED(st) || (WIFEXITED(st) && WEXITSTATUS(st) != 0), "control: as_adapter on the 0x90 object before the guard page faults");
    foreign(oh90, "0x90-byte OH NativeWindow before a guard page");
    // the SurfaceTexture arm of acquire / release: a foreign window the SurfaceTexture set (wrongly) names is still not
    // touched -- its common.incRef / decRef would be read from the guard page
    g_stOwned[0] = oh90;
    oh_anw_acquire(oh90);
    oh_anw_release(oh90);
    g_stOwned[0] = nullptr;
    CHECK(true, "SurfaceTexture arm: a foreign window named by the set is not dereferenced");
    foreign(reinterpret_cast<char*>(page) + 8, "inside the page");
    CHECK(oh_anw_get_oh(nullptr) == nullptr && oh_anw_is_ours(nullptr) == 0 && oh_anw_last_frame_id(nullptr) == 0, "nullptr");

    // (2) a shim
    const int out0 = g_out.load();
    ANativeWindow* s = make_shim(fakeOh(1));
    CHECK(oh_anw_get_oh(s) == fakeOh(1), "shim: get_oh -> its OH window");
    CHECK(oh_anw_is_ours(s) == 1, "shim: is_ours -> 1");
    CHECK(oh_anw_strong_count(s) == 1, "shim: strong_count -> 1");
    CHECK(oh_anw_try_acquire(s) == 1 && oh_anw_try_release(s) == 1, "shim: try_acquire / try_release -> 1");
    CHECK(oh_anw_last_frame_id(s) == 0, "shim: last_frame_id -> 0 before a queue");
    reinterpret_cast<AdapterAnw*>(s)->nQueue.store(3);
    CHECK(oh_anw_last_frame_id(s) == 3, "shim: last_frame_id -> 3 after 3 queues");
    CHECK(oh_anw_set_buffers_dimensions(s, 64, 32) == 0 && g_perform == 1, "shim: set_buffers_dimensions -> perform");
    oh_anw_mark_layer(s);
    CHECK(oh_anw_is_counted(s) == 1, "shim: mark_layer -> is_counted 1");
    oh_anw_mark_abandoned(s);
    CHECK(reinterpret_cast<AdapterAnw*>(s)->abandoned.load(), "shim: mark_abandoned");
    oh_anw_abandon(s);
    CHECK(reinterpret_cast<AdapterAnw*>(s)->disconnected.load(), "shim: abandon disconnects");
    oh_anw_destroy(s);
    CHECK(oh_anw_is_ours(s) == 0 && oh_anw_get_oh(s) == nullptr, "after oh_anw_destroy: not a shim");
    ANativeWindow* s2 = make_shim(fakeOh(2));
    s2->common.incRef(&s2->common);
    s2->common.decRef(&s2->common);
    CHECK(oh_anw_is_ours(s2) == 1, "decRef 2 -> 1: still a shim");
    s2->common.decRef(&s2->common);
    CHECK(oh_anw_is_ours(s2) == 0, "the last decRef: not a shim");

    CHECK(g_ohReads.load() > 0, "get_oh read a shim's OH window (the instrumented path ran)");
    CHECK(g_ohReadsUnlocked.load() == 0, "get_oh reads a->oh only under the registry lock");
    // counted-shim delegation: ref / unref through is_counted
    ANativeWindow* s3 = make_shim(fakeOh(4));
    oh_anw_mark_layer(s3);
    oh_anw_ref_counted(s3);
    CHECK(oh_anw_strong_count(s3) == 2, "counted shim: ref_counted -> 2");
    oh_anw_acquire(s3);
    CHECK(oh_anw_strong_count(s3) == 3, "counted shim: acquire -> 3");
    oh_anw_release(s3);
    oh_anw_unref_counted(s3);
    CHECK(oh_anw_strong_count(s3) == 1, "counted shim: release + unref_counted -> 1");
    s3->common.decRef(&s3->common);
    CHECK(oh_anw_is_ours(s3) == 0, "counted shim: the last decRef destroys it");
    CHECK(g_stAsked.load() > 0, "oh_st_owns_window was asked (acquire / release / mark_layer ran)");
    ANativeWindow* stw = make_shim(fakeOh(5));   // a SurfaceTexture's producer window: an oh_anw_wrap shim
    g_stOwned[1] = stw;
    oh_anw_acquire(stw);
    CHECK(oh_anw_strong_count(stw) == 2, "SurfaceTexture shim: acquire -> common.incRef -> 2");
    oh_anw_release(stw);
    CHECK(oh_anw_strong_count(stw) == 1, "SurfaceTexture shim: release -> common.decRef -> 1");
    g_stOwned[1] = nullptr;
    stw->common.decRef(&stw->common);
    // (3) the registry lock is never held across a call out
    CHECK(g_out.load() > out0, "calls out happened (abandon, destroy, perform, mark_layer)");
    CHECK(g_outUnderLock.load() == 0, "no call out while g_anwLiveLock is held");

    // (4) get_oh against a concurrent destroy.  The reader calls oh_anw_get_oh in a tight loop.  The destroy starts
    // only after its first answer, and the fake detach -- inside oh_anw_destroy, after the unregister and before the
    // free -- holds the destroy until a get_oh has started in that window (bounded: 2 s a round).  So every round has
    // a get_oh concurrent with the destroy, at the point where only the registry keeps it off the shim, and the
    // reader's last read follows the destroy.
    static std::atomic<int> s_phase{0};      // 0 before the window, 1 in it (detach holding), 2 after
    static std::atomic<int> s_windowReads{0};
    static std::atomic<int> s_windowMissed{0};
    static std::atomic<bool> s_windowSeen{false};   // the hook itself saw a get_oh complete while it held the destroy
    int bad = 0, sawOh = 0, sawNull = 0, bothRounds = 0, windowRounds = 0, windowOh = 0;
    const int rounds = 2000;
    g_onDetach = [] {
        s_phase.store(1);
        const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(2);
        bool seen = false;
        for (;;) {
            if (s_windowReads.load() > 0) { seen = true; break; }
            if (std::chrono::steady_clock::now() > end) { s_windowMissed++; break; }
            std::this_thread::yield();
        }
        s_windowSeen.store(seen);
        s_phase.store(2);
    };
    for (int round = 0; round < rounds; round++) {
        ANativeWindow* w = make_shim(fakeOh(3));
        std::atomic<int> reads{0};
        std::atomic<bool> done{false};
        s_phase.store(0);
        s_windowReads.store(0);
        s_windowSeen.store(false);
        int roundOh = 0, roundNull = 0, roundWindowOh = 0, roundWindowReads = 0;   // reader side, read after join
        std::thread reader([&] {
            for (;;) {
                const bool last = done.load();
                const bool inWindow = s_phase.load() == 1;
                OHNativeWindow* r = oh_anw_get_oh(w);
                if (r == fakeOh(3)) roundOh++; else if (r == nullptr) roundNull++; else bad++;
                if (inWindow) {
                    if (r != nullptr) roundWindowOh++;
                    roundWindowReads++;
                    s_windowReads++;
                }
                reads++;
                if (last) break;
            }
        });
        while (reads.load() == 0) std::this_thread::yield();
        oh_anw_destroy(w);
        done.store(true);
        reader.join();
        sawOh += roundOh;
        sawNull += roundNull;
        windowOh += roundWindowOh;
        if (roundOh > 0 && roundNull > 0) bothRounds++;
        // A round counts only when both sides saw it: the hook (a late reader cannot count a round) and the reader
        // (a hook that never waits cannot).
        if (s_windowSeen.load() && roundWindowReads > 0) windowRounds++;
    }
    g_onDetach = nullptr;
    std::printf("race: %d rounds, %d answers OH window, %d nullptr, %d rounds with a get_oh inside the destroy, "
                "%d window waits timed out\n", rounds, sawOh, sawNull, windowRounds, s_windowMissed.load());
    CHECK(bad == 0, "race: every answer is the shim's OH window or nullptr (never freed memory)");
    CHECK(bothRounds == rounds, "race: every round saw the OH window before the destroy and nullptr after it");
    CHECK(windowRounds == rounds, "race: every round had a get_oh while oh_anw_destroy was between unregister and free");
    CHECK(s_windowMissed.load() == 0, "race: no round's wait for a get_oh inside the destroy timed out");
    CHECK(windowOh == 0, "race: a get_oh inside the destroy answers nullptr (the shim is already unregistered)");

    // (5) cost
    std::vector<ANativeWindow*> live;
    for (int i = 0; i < 64; i++) live.push_back(make_shim(fakeOh(100 + i)));
    const int N = 1000000;
    auto t0 = std::chrono::steady_clock::now();
    std::atomic<uint64_t> sink{0};
    for (int i = 0; i < N; i++) sink += oh_anw_is_ours(live[i & 63]) + oh_anw_last_frame_id(live[(i + 7) & 63]);
    const double ns1 = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - t0).count() / (2.0 * N);
    t0 = std::chrono::steady_clock::now();
    std::vector<std::thread> ts;
    for (int t = 0; t < 4; t++) ts.emplace_back([&, t] { uint64_t k = 0; for (int i = 0; i < N; i++) k += oh_anw_last_frame_id(live[(i + t) & 63]); sink += k; });
    for (auto& t : ts) t.join();
    const double ns4 = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - t0).count() / N;
    std::printf("cost: %.1f ns per lookup (1 thread), %.1f ns per lookup wall (4 threads contending), sink=%llu\n", ns1, ns4,
                (unsigned long long)(sink.load() & 1));
    CHECK(ns1 < 2000.0, "cost: a lookup under 2 us on one thread");
    for (auto* w : live) oh_anw_destroy(w);
    std::printf("passed=%d failed=%d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
'''


def aosp_root():
    for c in (os.environ.get('AOSP_ROOT'), os.path.expanduser('~/aosp'), os.path.expanduser('~/aosp')):
        if c and (Path(c) / 'frameworks/native/libs/nativewindow/include/system/window.h').is_file():
            return Path(c)
    return None


def aosp_flags(cxx, aosp):
    """-I for the AOSP window headers (taken from the tree, never transcribed) and the defines they need on a host."""
    inc = []
    for d in ('frameworks/native/libs/nativewindow/include', 'frameworks/native/libs/nativebase/include',
              'frameworks/native/libs/arect/include', 'system/core/libsystem/include', 'system/core/libcutils/include'):
        inc += ['-I', str(aosp / d)]
    defs = ['-D__INTRODUCED_IN(x)=', '-D__INTRODUCED_IN_LLNDK(x)=', '-D__ANDROID_API__=36', '-D__REMOVED_IN(x)=',
            '-DANDROID_HOST_MUSL=0']
    v = subprocess.run([cxx, '--version'], capture_output=True, text=True)
    if v.returncode != 0:
        raise SystemExit('cannot identify compiler %s: rc=%d' % (cxx, v.returncode))
    if 'clang' not in (v.stdout + v.stderr).lower():
        defs += ['-D_Nonnull=', '-D_Nullable=', '-D_Null_unspecified=']   # gcc: clang's nullability annotations (T169)
    return inc + defs


def build(src):
    m = re.search(r'constexpr uint32_t kAdapterAnwMagic.*?(?=\n// Buffer wrapping helpers)', src, re.S)
    if not m:
        raise SystemExit('AdapterAnw block not found')
    meta = m.group(0)
    funcs = ''.join(fn(src, f) for f in FUNCS)
    w = fn(src, 'oh_anw_wrap')
    # from the first placement-new through the wrap's own return (the probe block included): a registration that
    # moves, goes conditional, goes away or is undone before the return changes what the shims here are
    i, j = w.find('    new (&a->refCount)'), w.rfind('    return reinterpret_cast<struct ANativeWindow*>(a);')
    if i < 0 or j < i:
        raise SystemExit('oh_anw_wrap lines not found')
    wrap = w[i:j] + '    return reinterpret_cast<struct ANativeWindow*>(a);\n'
    g = fn(src, 'oh_anw_get_oh')
    gi = re.sub(r'(reinterpret_cast<AdapterAnw\*>\(\w+\)|\b[A-Za-z_]\w*)->oh\b', r'oh_read(\1)', g)
    if gi == g or funcs.count(g) != 1:
        raise SystemExit('oh_anw_get_oh: no ->oh read to instrument')
    funcs = funcs.replace(g, gi)
    code = PRE.replace('@@META@@', meta).replace('@@FUNCS@@', funcs) + MAIN.replace('@@WRAP@@', wrap)
    code = code.replace('std::mutex g_anwLiveLock;', 'TrackedMutex g_anwLiveLock;')
    code = re.sub(r'std::lock_guard<std::mutex> (\w+)\(g_anwLiveLock\)', r'std::lock_guard<TrackedMutex> \1(g_anwLiveLock)', code)
    code = code.replace('    std::free(a);\n}', '    test_free(a, sizeof(AdapterAnw));\n}')
    return code


def static_checks(src):
    fails = []

    def ok(c, what):
        if not c:
            fails.append(what)
    w = fn(src, 'oh_anw_wrap')
    reg = re.search(r'^    anw_register\(a\);', w, re.M)
    ok(reg is not None and 0 <= w.find('a->magic = kAdapterAnwMagic;') < reg.start() and w.count('anw_register(') == 1
       and w[:reg.start()].rstrip().splitlines()[-1].split('//')[0].rstrip().endswith(';'),
       'oh_anw_wrap registers the shim once, unconditionally (a statement of its own at the top level), after it is built')
    d = fn(src, 'oh_anw_destroy')
    body = d[d.index('{') + 1:].lstrip()
    ok(body.startswith('auto* a = anw_unregister(aosp);'), 'oh_anw_destroy unregisters first (before magic = 0 and the free)')
    ok('as_adapter' not in d, 'oh_anw_destroy does not decide through as_adapter')
    g = fn(src, 'oh_anw_get_oh')
    ok(re.search(r'std::lock_guard<std::mutex> \w+\(g_anwLiveLock\);\s*return [^;]*->oh[^;]*;\s*\}\s*$', g) is not None,
       'oh_anw_get_oh copies a->oh in the registry lock\'s scope (the guard, then the return)')
    for name in ('anw_register', 'anw_unregister', 'anw_live', 'oh_anw_get_oh'):
        b = block(src, r'^(?:extern "C" )?[\w:*<> ]+?\b%s\(' % name)
        mg = re.search(r'std::lock_guard<std::mutex> \w+\(g_anwLiveLock\);', b)
        scope = b[mg.start():] if mg else ''
        guard = re.search(r'> (\w+)\(', mg.group(0)).group(1) if mg else None
        calls = set(re.findall(r'\b([A-Za-z_][\w:]*)\s*\(', scope)) - {'if', 'return', guard}
        ok(mg is not None and all(m.start() > mg.end() for m in re.finditer(r'\bg_anwLive\b', b)),
           '%s: every g_anwLive access is after the registry lock is taken' % name)
        ok(b.count('g_anwLiveLock') == 1 and calls <= {'g_anwLive.insert', 'g_anwLive.erase', 'g_anwLive.count', 'static_cast',
                                                       'reinterpret_cast', 'const_cast'} | {'insert', 'erase', 'count'},
           '%s: the registry lock scope calls nothing but the set (%s)' % (name, sorted(calls)))
    ok(src.count('g_anwLiveLock') == 6, 'g_anwLiveLock: the definition and the 4 lock scopes only (got %d)' % (src.count('g_anwLiveLock') - 1))
    exported = set()
    for m in re.finditer(r'^extern "C"[^\n;{]*\n?[^\n;{]*\b(oh_anw_\w+)\(([^)]*)\)\s*\{', src, re.M):
        if re.search(r'\bANativeWindow\*|\bvoid\* window\b', m.group(2)):
            exported.add(m.group(1))
    ok(exported == set(ENTRIES), 'the exported entries taking a window are exactly ENTRIES (new: %s, gone: %s)'
       % (sorted(exported - set(ENTRIES)), sorted(set(ENTRIES) - exported)))
    for name in [e for e in ENTRIES if e not in DELEGATING]:
        b = fn(src, name)
        ok(not re.search(r'\bas_adapter(_const)?\(|\bbase_to_adapter\(', b), '%s does not decide through as_adapter' % name)
        ok(name in ('oh_anw_get_oh',) or re.search(r'\banw_(live|unregister)\(', b), '%s asks the registry' % name)
    for name in DELEGATING:
        b = fn(src, name)
        ok(not re.search(r'\bas_adapter(_const)?\(', b) and re.search(r'oh_anw_is_counted\(', b),
           '%s decides through a registry entry' % name)
    return 12 + 2 * len(FUNCS) + len(DELEGATING) + 4, fails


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


def run(src, cxx, aosp):
    """-> (passed, failed, lines)"""
    n, sf = static_checks(src)
    lines = ['FAIL static: ' + f for f in sf]
    p, f = n - len(sf), len(sf)
    if cxx is None:
        return p, f, lines + ['SKIP behaviour: no C++ compiler']
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / 't.cpp').write_text(build(src))
        r = subprocess.run([cxx, '-std=c++17', '-O1', '-g', '-pthread'] + aosp_flags(cxx, aosp) + sanitize_flags(cxx)
                           + [str(Path(td) / 't.cpp'), '-o', str(Path(td) / 't')], capture_output=True, text=True)
        if r.returncode != 0:
            return p, f + 1, lines + ['FAIL build: ' + r.stderr[-1500:]]
        env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=0:exitcode=23:handle_segv=1',
                   UBSAN_OPTIONS='print_stacktrace=1')
        try:
            r = subprocess.run([str(Path(td) / 't')], capture_output=True, text=True, timeout=180, env=env)
        except subprocess.TimeoutExpired:
            return p, f + 1, lines + ['FAIL behaviour binary timed out (a hang counts as a failure)']
    lines += [l for l in r.stdout.splitlines() if l.startswith(('FAIL', 'cost:', 'race:'))]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    bp, bf = (int(m.group(1)), int(m.group(2))) if m else (0, 1)
    if r.returncode not in (0, 1) or not m:
        bf += 1
        lines.append('FAIL behaviour binary rc=%d %s' % (r.returncode, (r.stderr.strip().splitlines() or [''])[-1][:200]))
    return p + bp, f + bf, lines


MUTATIONS = [
    ('get_oh decides through as_adapter (the T150 read)',
     '''    if (aosp == nullptr) return nullptr;
    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    return g_anwLive.count(aosp) ? reinterpret_cast<AdapterAnw*>(aosp)->oh : nullptr;''',
     '''    auto* a = as_adapter(aosp);
    return a ? a->oh : nullptr;'''),
    ('get_oh copies a->oh outside the registry lock',
     '''    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    return g_anwLive.count(aosp) ? reinterpret_cast<AdapterAnw*>(aosp)->oh : nullptr;''',
     '''    return anw_live(aosp) ? reinterpret_cast<AdapterAnw*>(aosp)->oh : nullptr;'''),
    ('is_ours decides through as_adapter', '    return anw_live(window) != nullptr ? 1 : 0;',
     '    return as_adapter(reinterpret_cast<struct ANativeWindow*>(const_cast<void*>(window))) != nullptr ? 1 : 0;'),
    ('try_acquire decides through as_adapter', 'extern "C" int oh_anw_try_acquire(struct ANativeWindow* aosp) {\n    auto* a = anw_live(aosp);',
     'extern "C" int oh_anw_try_acquire(struct ANativeWindow* aosp) {\n    auto* a = as_adapter(aosp);'),
    ('strong_count decides through as_adapter', 'extern "C" int32_t oh_anw_strong_count(struct ANativeWindow* aosp) {\n    auto* a = anw_live(aosp);',
     'extern "C" int32_t oh_anw_strong_count(struct ANativeWindow* aosp) {\n    auto* a = as_adapter(aosp);'),
    ('set_buffers_dimensions touches any window', '    if (!anw_live(anw) || !anw->perform) return -EINVAL;',
     '    if (!anw || !anw->perform) return -EINVAL;'),
    ('wrap never registers', '    anw_register(a);      // T150: fully built -- external entries may now see it\n', ''),
    ('destroy never unregisters', '    auto* a = anw_unregister(aosp);   // T150: first, so no external entry finds it while it is torn down',
     '    auto* a = as_adapter(aosp);'),
    ('destroy unregisters after the free', '    auto* a = anw_unregister(aosp);   // T150: first, so no external entry finds it while it is torn down',
     '    auto* a = as_adapter(aosp);\n    struct Late { void* p; ~Late() { anw_unregister(p); } } late{aosp};'),
    ('abandon calls out under the registry lock', '    oh_cpu::onDisconnect(a->oh);\n    int32_t rc = NativeWindowDisconnect(a->oh);',
     '    { std::lock_guard<std::mutex> hold(g_anwLiveLock); oh_cpu::onDisconnect(a->oh); }\n    int32_t rc = NativeWindowDisconnect(a->oh);'),
    ('wrap registers only conditionally', '    anw_register(a);      // T150: fully built -- external entries may now see it\n',
     '    if (!oh) anw_register(a);\n'),
    ('get_oh: guard scope ends before the a->oh copy',
     '''    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    return g_anwLive.count(aosp) ? reinterpret_cast<AdapterAnw*>(aosp)->oh : nullptr;''',
     '''    bool live;
    {
        std::lock_guard<std::mutex> lock(g_anwLiveLock);
        live = g_anwLive.count(aosp) != 0;
    }
    return live ? reinterpret_cast<AdapterAnw*>(aosp)->oh : nullptr;'''),
    ('acquire reads the window before deciding', '    if (!anw_live(window)) return;\n    auto* aosp = reinterpret_cast<struct ANativeWindow*>(window);\n    if (oh_st_owns_window(aosp)) {\n        aosp->common.incRef',
     '    if (!window || reinterpret_cast<struct ANativeWindow*>(window)->common.magic == 1) return;\n    auto* aosp = reinterpret_cast<struct ANativeWindow*>(window);\n    if (oh_st_owns_window(aosp)) {\n        aosp->common.incRef'),
    ('anw_live: the set lookup before the lock', '''    if (w == nullptr) return nullptr;
    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    return g_anwLive.count(w) ? static_cast<AdapterAnw*>(const_cast<void*>(w)) : nullptr;''',
     '''    if (w == nullptr) return nullptr;
    const bool live = g_anwLive.count(w) != 0;
    std::lock_guard<std::mutex> lock(g_anwLiveLock);
    return live ? static_cast<AdapterAnw*>(const_cast<void*>(w)) : nullptr;'''),
    ('wrap undoes the registration before its return', '    return reinterpret_cast<struct ANativeWindow*>(a);\n}\n\nextern "C" void oh_anw_destroy(',
     '    anw_unregister(a);\n    return reinterpret_cast<struct ANativeWindow*>(a);\n}\n\nextern "C" void oh_anw_destroy('),
    ('acquire: the SurfaceTexture arm before the registry', '''    if (!anw_live(window)) return;
    auto* aosp = reinterpret_cast<struct ANativeWindow*>(window);
    if (oh_st_owns_window(aosp)) {
        aosp->common.incRef(&aosp->common);''', '''    if (!window) return;
    auto* aosp = reinterpret_cast<struct ANativeWindow*>(window);
    if (oh_st_owns_window(aosp)) {
        aosp->common.incRef(&aosp->common);'''),
    ('release: the SurfaceTexture arm before the registry', '''    if (!anw_live(window)) return;   // T150: as oh_anw_acquire''', '''    if (!window) return;'''),
    ('destroy returns early while the shim is live (it stays registered)',
     '    auto* a = anw_unregister(aosp);   // T150: first, so no external entry finds it while it is torn down',
     '    if (anw_live(aosp)) return;\n    auto* a = anw_unregister(aosp);'),
    ('is_counted decides through as_adapter', '''    auto* a = anw_live(window);
    return (a && a->layerCounted''', '''    auto* a = window ? as_adapter(reinterpret_cast<struct ANativeWindow*>(const_cast<void*>(window))) : nullptr;
    return (a && a->layerCounted'''),
]


def main():
    cxx = shutil.which('clang++') or shutil.which('g++')
    if cxx is None and '--require-cxx' in sys.argv:
        print('no C++ compiler')
        sys.exit(3)
    aosp = aosp_root()
    if aosp is None:
        print('SKIP host_anw_registry_test: no AOSP tree (set AOSP_ROOT): system/window.h is taken from it, never transcribed')
        sys.exit(77)
    src = ANW.read_text()
    p, f, lines = run(src, cxx, aosp)
    for l in lines:
        print(l)
    print('passed=%d failed=%d' % (p, f))
    rc = 0 if f == 0 else 1
    if '--selftest-mutations' in sys.argv and rc == 0 and cxx:
        survived = 0
        for name, old, new in MUTATIONS:
            if src.count(old) != 1:
                print('MUTATION BROKEN   %s (text not unique: %d)' % (name, src.count(old)))
                survived += 1
                continue
            mp, mf, ml = run(src.replace(old, new), cxx, aosp)
            if mf:
                beh = [l for l in ml if l.startswith('FAIL') and not l.startswith('FAIL static')]
                print('MUTATION KILLED   %s  <- %s%s' % (name, next((l for l in ml if l.startswith('FAIL')), '?')[:200],
                                                         ('  [behaviour too: %s]' % beh[0][:120]) if beh else ''))
            else:
                survived += 1
                print('MUTATION SURVIVED %s' % name)
        print('mutations: %d of %d survived' % (survived, len(MUTATIONS)))
        rc = 1 if survived else rc
    print('host_anw_registry_test: %s' % ('PASS' if rc == 0 else 'FAIL'))
    sys.exit(rc)


if __name__ == '__main__':
    main()
