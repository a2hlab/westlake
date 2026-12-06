#!/usr/bin/env python3
"""Host test of the Surface JNI adapter guards (evidence/r11-c624-classify-20261122): the seven android.view.Surface natives
that AOSP 17 writes as `Surface* surface = reinterpret_cast<Surface*>(nativeObject); ANativeWindow* anw =
static_cast<ANativeWindow*>(surface);` must not take that cast for an adapter-owned window.

Why: android::Surface is ANativeObjectBase<ANativeWindow, Surface, RefBase>; RefBase is its polymorphic primary base, so
static_cast<ANativeWindow*>(Surface*) adds the RefBase size.  An adapter window is an ANativeWindow at offset 0, so every
slot read through the cast is two slots off: perform() lands in dequeueBuffer(), which takes the op code as its
ANativeWindowBuffer** and stores through it (Yandex Navigator / Royal Kingdom on r11: SIGSEGV at 0x28 from
Surface.setFrameRate).

What is compiled for real: AOSP 17's frameworks/base/core/jni/android_view_Surface.cpp with this tree's
src/aosp_patches/.../android_view_Surface.cpp.patch applied (`patch -p1`, as build/inner/apply_aosp_native_patches.sh
does); from the result, the patch's oh-adapter helper block, ohAcceptUnsupported and the seven natives are cut out by
name and compiled, with AOSP 17's own android::ValidateFrameRate (frameworks/native libs/gui/FrameRateUtils.cpp),
against AOSP 17's own system/window.h (the real ANativeWindow slot order and NATIVE_WINDOW_* op codes) with: a fake
android::Surface with the real base order (ANativeWindow, RefBase -- the compiler makes RefBase primary, the test asserts
the offset is non-zero), a fake adapter window (an ANativeWindow at offset 0) whose every slot records (slot, window, op,
args) and returns a scripted rc, and dlopen / dlsym stand-ins that hand the patch the bridge's oh_anw_is_ours.
Checks, per native: an adapter window reaches the right slot (query / perform) on the window itself with the right op and
arguments; getters return what query wrote (0 when it writes nothing, as AOSP's body); setFrameRate runs AOSP's
ValidateFrameRate first (-EINVAL, window untouched); after that every window answer -- -ENOSYS (no OH counterpart),
-ENODEV (layer detached), anything else -- is accepted as AOSP's in-process BufferQueueProducer would (NO_ERROR whatever
the queue's state): rc 0 for setFrameRate / clearFrameRate and the three mode setters, BufferQueue's default true for
isProducerThrottlingEnabled, with one [PARTIAL] log line per mode; an android::Surface still takes AOSP's own
path through its ANativeWindow base;
with the bridge hook absent nothing changes for an android::Surface.  The fake records any other slot of the adapter window
(dequeueBuffer etc.) as a wrong call.
A static audit of the whole patched file: every cast of the receiver (jlong nativeObject) to android::Surface, in every
native, sits behind ohOwnsSurface(nativeObject) (receiver_audit); every log-once flag is a std::atomic<bool> set by
one exchange(true) (flag_audit: the natives run on any app thread).
--selftest-mutations applies MUTATIONS to the patch text, one at a time; each must make the probe fail (AssertionError /
FAIL line).  Exit 3 when no C++ compiler or no AOSP tree is available (never counted as a pass).
Run: python3 tool/tests/host_surface_jni_guards_test.py [--selftest-mutations]   (AOSP_ROOT, default ~/aosp)"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / 'src/aosp_patches/frameworks/base/core/jni/android_view_Surface.cpp.patch'
AOSP = Path(os.environ.get('AOSP_ROOT', Path.home() / 'aosp'))
SRC = 'frameworks/base/core/jni/android_view_Surface.cpp'
INCLUDES = ['frameworks/native/libs/nativewindow/include', 'frameworks/native/libs/nativebase/include',
            'frameworks/native/libs/arect/include', 'system/core/libcutils/include', 'system/core/libsystem/include']
NATIVES = ['nativeGetWidth', 'nativeGetHeight', 'nativeSetSharedBufferModeEnabled', 'nativeSetAutoRefreshEnabled',
           'nativeSetFrameRate', 'nativeSetProducerThrottlingEnabled', 'nativeIsProducerThrottlingEnabled']

PRELUDE = r'''
#include <atomic>    // the patch's log-once flags (the device build has it through utils/RefBase.h)
#include <cmath>     // FrameRateUtils.cpp uses std::fpclassify / FP_NAN (its own <cmath> include is not cut out)
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <dlfcn.h>
#include <system/window.h>
typedef void JNIEnv; typedef void* jclass; typedef int64_t jlong; typedef int32_t jint; typedef float jfloat;
typedef uint8_t jboolean;
// ---- dlopen / dlsym stand-ins: the patch resolves the bridge's hooks this way --------------------------------------
static bool g_bridgeLoaded = true;
static std::vector<const void*> g_ours;
extern "C" int fake_oh_anw_is_ours(const void* w) {
    for (const void* o : g_ours) if (o == w) return 1;
    return 0;
}
static void* test_dlopen(const char* name, int) {
    return (g_bridgeLoaded && strcmp(name, "liboh_adapter_bridge.so") == 0) ? (void*)1 : nullptr;
}
static void* test_dlsym(void*, const char* name) {
    return strcmp(name, "oh_anw_is_ours") == 0 ? (void*)&fake_oh_anw_is_ours : nullptr;
}
#define dlopen test_dlopen
#define dlsym test_dlsym
static std::vector<std::string> g_warn, g_err;
#define ALOGW(...) do { char b_[512]; snprintf(b_, sizeof b_, __VA_ARGS__); g_warn.push_back(b_); } while (0)
#define ALOGE(...) do { char b_[512]; snprintf(b_, sizeof b_, __VA_ARGS__); g_err.push_back(b_); } while (0)
#define __builtin_available(...) 1   // ValidateFrameRate's API-31 gate: true on the device (API 37)
// ---- recording windows ------------------------------------------------------------------------------------------
struct Call { std::string slot; const void* window; int op; double d; long a1, a2; };
static std::vector<Call> g_calls;
static int g_rc = 0;            // what the next slot returns
static int g_queryValue = 0;    // what query writes
static bool g_queryWrites = true;
static bool g_outBool = false;  // what GET_PRODUCER_THROTTLING_ENABLED writes
static bool g_performWrites = true;
static int s_perform(ANativeWindow* w, int op, ...) {
    va_list ap; va_start(ap, op); Call c{"perform", w, op, 0, 0, 0};
    switch (op) {
        case NATIVE_WINDOW_SET_FRAME_RATE: c.d = va_arg(ap, double); c.a1 = va_arg(ap, int); c.a2 = va_arg(ap, int); break;
        case NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED: { bool* o = va_arg(ap, bool*); if (o && g_performWrites) *o = g_outBool; break; }
        default: c.a1 = va_arg(ap, int); break;
    }
    va_end(ap); g_calls.push_back(c); return g_rc;
}
static int s_query(const ANativeWindow* w, int what, int* value) {
    g_calls.push_back(Call{"query", w, what, 0, 0, 0}); if (value && g_queryWrites) *value = g_queryValue; return g_rc;
}
static int s_other(const char* slot, const void* w) { g_calls.push_back(Call{slot, w, -1, 0, 0, 0}); return 0; }
static int s_swap(ANativeWindow* w, int) { return s_other("setSwapInterval", w); }
static int s_deq(ANativeWindow* w, ANativeWindowBuffer**, int*) { return s_other("dequeueBuffer", w); }
static int s_q(ANativeWindow* w, ANativeWindowBuffer*, int) { return s_other("queueBuffer", w); }
static int s_c(ANativeWindow* w, ANativeWindowBuffer*, int) { return s_other("cancelBuffer", w); }
static int s_deqD(ANativeWindow* w, ANativeWindowBuffer**) { return s_other("dequeueBuffer_DEPRECATED", w); }
static int s_lockD(ANativeWindow* w, ANativeWindowBuffer*) { return s_other("lockBuffer_DEPRECATED", w); }
static int s_qD(ANativeWindow* w, ANativeWindowBuffer*) { return s_other("queueBuffer_DEPRECATED", w); }
static int s_cD(ANativeWindow* w, ANativeWindowBuffer*) { return s_other("cancelBuffer_DEPRECATED", w); }
static void fill(ANativeWindow* w) {
    memset(w, 0, sizeof(*w));
    w->setSwapInterval = s_swap; w->dequeueBuffer_DEPRECATED = s_deqD; w->lockBuffer_DEPRECATED = s_lockD;
    w->queueBuffer_DEPRECATED = s_qD; w->query = s_query; w->perform = s_perform; w->cancelBuffer_DEPRECATED = s_cD;
    w->dequeueBuffer = s_deq; w->queueBuffer = s_q; w->cancelBuffer = s_c;
}
// An adapter window: an ANativeWindow at offset 0, followed by adapter state (as AdapterAnw in the bridge).
struct AdapterWindow { ANativeWindow anw; ANativeWindow decoy; char state[64]; };
namespace android {
// android::Surface's real base order: ANativeObjectBase<ANativeWindow, Surface, RefBase> : public ANativeWindow, public RefBase.
struct RefBase { virtual ~RefBase() {} void* mRefs = nullptr; };
struct Surface : public ANativeWindow, public RefBase {};
}
'''

HARNESS = r'''
static int passed = 0, failed = 0;
#define CHECK(c, ...) do { if (c) passed++; else { failed++; printf("FAIL "); printf(__VA_ARGS__); printf("\n"); } } while (0)
static void reset(int rc) { g_calls.clear(); g_rc = rc; }
static bool one(const char* slot, const void* w, int op) {
    return g_calls.size() == 1 && g_calls[0].slot == slot && g_calls[0].window == w && g_calls[0].op == op;
}
static void dump(const char* what) {
    printf("  %s:", what);
    for (auto& c : g_calls) printf(" [%s w=%p op=%d]", c.slot.c_str(), c.window, c.op);
    printf("\n");
}
int main() {
    using namespace android;
    AdapterWindow* aw = new AdapterWindow(); fill(&aw->anw); fill(&aw->decoy);   // decoy: what a shifted read would hit
    for (char& b : aw->state) b = 0;
    g_ours.push_back(aw);
    Surface* sf = new Surface(); fill(static_cast<ANativeWindow*>(sf));
    ANativeWindow* sfAnw = static_cast<ANativeWindow*>(sf);
    const long shift = (long)((char*)sfAnw - (char*)sf);
    CHECK(shift != 0, "android::Surface's ANativeWindow is at offset %ld; the hazard this test guards needs it non-zero", shift);
    jlong A = (jlong)(intptr_t)aw, S = (jlong)(intptr_t)sf;

    // getters: query on the window itself, the written value returned
    g_queryValue = 1080; reset(0);
    jint wv = nativeGetWidth(nullptr, nullptr, A);
    CHECK(one("query", &aw->anw, NATIVE_WINDOW_WIDTH) && wv == 1080, "nativeGetWidth adapter -> query(WIDTH) on the window, 1080 (got %d)", wv);
    if (!one("query", &aw->anw, NATIVE_WINDOW_WIDTH)) dump("nativeGetWidth");
    g_queryValue = 1920; reset(0);
    jint hv = nativeGetHeight(nullptr, nullptr, A);
    CHECK(one("query", &aw->anw, NATIVE_WINDOW_HEIGHT) && hv == 1920, "nativeGetHeight adapter -> query(HEIGHT) on the window, 1920 (got %d)", hv);
    if (!one("query", &aw->anw, NATIVE_WINDOW_HEIGHT)) dump("nativeGetHeight");
    g_queryValue = 720; reset(0);
    jint sw = nativeGetWidth(nullptr, nullptr, S);
    CHECK(one("query", sfAnw, NATIVE_WINDOW_WIDTH) && sw == 720, "nativeGetWidth android::Surface -> AOSP path on its ANativeWindow base");

    // getters when the query fails before writing: AOSP's body returns its initialised 0 too (it ignores query's rc)
    g_queryWrites = false; g_queryValue = 777; reset(-19);
    jint fv = nativeGetWidth(nullptr, nullptr, A);
    CHECK(one("query", &aw->anw, NATIVE_WINDOW_WIDTH) && fv == 0, "nativeGetWidth adapter, query fails unwritten -> 0 as AOSP (got %d)", fv);
    reset(-19); fv = nativeGetHeight(nullptr, nullptr, A);
    CHECK(fv == 0, "nativeGetHeight adapter, query fails unwritten -> 0 as AOSP (got %d)", fv);
    g_queryWrites = true;

    // the three producer modes: the right op and argument on the window; every window answer accepted (0), as AOSP's
    // in-process BufferQueueProducer answers NO_ERROR whatever the queue's state -- -ENOSYS (no OH counterpart) and
    // -ENODEV (layer detached) alike -- with ONE [PARTIAL] line per mode
    struct Mode { const char* name; int op; const char* word; jint (*fn)(JNIEnv*, jclass, jlong, jboolean); } modes[] = {
        {"nativeSetSharedBufferModeEnabled", NATIVE_WINDOW_SET_SHARED_BUFFER_MODE, "shared buffer mode", nativeSetSharedBufferModeEnabled},
        {"nativeSetAutoRefreshEnabled", NATIVE_WINDOW_SET_AUTO_REFRESH, "auto refresh", nativeSetAutoRefreshEnabled},
        {"nativeSetProducerThrottlingEnabled", NATIVE_WINDOW_SET_PRODUCER_THROTTLING_ENABLED, "producer throttling", nativeSetProducerThrottlingEnabled}};
    for (auto& m : modes) {
        size_t w0 = g_warn.size();
        reset(0); jint r = m.fn(nullptr, nullptr, A, 1);
        CHECK(one("perform", &aw->anw, m.op) && g_calls[0].a1 == 1 && r == 0, "%s adapter rc 0 (got %d)", m.name, r);
        if (!one("perform", &aw->anw, m.op)) dump(m.name);
        reset(-ENOSYS); r = m.fn(nullptr, nullptr, A, 1);
        CHECK(one("perform", &aw->anw, m.op) && r == 0, "%s adapter: -ENOSYS accepted as AOSP's BufferQueue would (got %d)", m.name, r);
        reset(-ENOSYS); r = m.fn(nullptr, nullptr, A, 0);
        CHECK(r == 0, "%s adapter: -ENOSYS accepted again (got %d)", m.name, r);
        CHECK(g_warn.size() == w0 + 1 && g_warn.back().find("[PARTIAL]") != std::string::npos
              && g_warn.back().find(m.word) != std::string::npos, "%s: exactly one [PARTIAL] line naming '%s' (%zu new)", m.name, m.word, g_warn.size() - w0);
        reset(-ENODEV); r = m.fn(nullptr, nullptr, A, 1);
        CHECK(r == 0, "%s adapter, layer detached (-ENODEV): accepted as AOSP's BufferQueue would (got %d)", m.name, r);
        CHECK(g_warn.size() == w0 + 1, "%s: still one [PARTIAL] line (%zu new)", m.name, g_warn.size() - w0);
    }
    // setFrameRate: AOSP's ValidateFrameRate first (-EINVAL, the window untouched); a valid hint reaches the window with
    // (double rate, int compatibility, int strategy); then every window answer is accepted with one [PARTIAL] line, as
    // BufferQueueProducer::setFrameRate answers NO_ERROR once validated (its consumer listener may be gone)
    struct Bad { float rate; int compat; int strategy; const char* what; } bads[] = {
        {-1.0f, 0, 0, "negative rate"}, {__builtin_nanf(""), 0, 0, "NaN rate"}, {__builtin_inff(), 0, 0, "infinite rate"},
        {60.0f, 7, 0, "unknown compatibility"}, {60.0f, 0, 9, "unknown strategy"}};
    for (auto& b : bads) {
        size_t e0 = g_err.size();
        reset(0); jint r = nativeSetFrameRate(nullptr, nullptr, A, b.rate, b.compat, b.strategy);
        CHECK(r == -EINVAL && g_calls.empty() && g_err.size() == e0 + 1, "nativeSetFrameRate adapter %s -> -EINVAL before the window (got %d, %zu calls)", b.what, r, g_calls.size());
    }
    size_t w1 = g_warn.size();
    for (int rc : {0, -ENOSYS, -ENOSYS}) {
        reset(rc); jint r = nativeSetFrameRate(nullptr, nullptr, A, 60.0f, 1, 1);
        bool ok = one("perform", &aw->anw, NATIVE_WINDOW_SET_FRAME_RATE);
        CHECK(ok && g_calls[0].d == 60.0 && g_calls[0].a1 == 1 && g_calls[0].a2 == 1 && r == 0,
              "nativeSetFrameRate adapter -> perform(SET_FRAME_RATE, 60.0, 1, 1) on the window, window rc %d -> 0 (got %d)", rc, r);
        if (!ok) dump("nativeSetFrameRate");
    }
    reset(-ENOSYS); jint cr = nativeSetFrameRate(nullptr, nullptr, A, 0.0f, 0, 0);   // Surface.clearFrameRate()
    CHECK(cr == 0, "clearFrameRate on an adapter window succeeds (got %d)", cr);
    CHECK(g_warn.size() == w1 + 1 && g_warn.back().find("frame rate") != std::string::npos, "one [PARTIAL] frame-rate line (%zu new)", g_warn.size() - w1);
    for (int rc : {-EINVAL, -ENODEV}) {
        reset(rc); jint r = nativeSetFrameRate(nullptr, nullptr, A, 30.0f, 0, 0);
        CHECK(r == 0, "nativeSetFrameRate adapter: a valid hint, window rc %d -> 0 (got %d)", rc, r);
    }
    // Codex r2: a Java Surface kept past its adapter layer's detach; the bridge answers -ENODEV, AOSP's abandoned queue
    // still accepts -- clearFrameRate must not throw
    reset(-ENODEV); cr = nativeSetFrameRate(nullptr, nullptr, A, 0.0f, 0, 0);
    CHECK(one("perform", &aw->anw, NATIVE_WINDOW_SET_FRAME_RATE) && cr == 0, "clearFrameRate on a detached adapter window (-ENODEV) -> 0 (got %d)", cr);
    CHECK(g_warn.size() == w1 + 1, "still one [PARTIAL] frame-rate line (%zu new)", g_warn.size() - w1);
    reset(0); jint fr = nativeSetFrameRate(nullptr, nullptr, S, 30.0f, 0, 1);
    CHECK(one("perform", sfAnw, NATIVE_WINDOW_SET_FRAME_RATE) && g_calls[0].d == 30.0 && fr == 0,
          "nativeSetFrameRate android::Surface -> AOSP path");
    // isProducerThrottlingEnabled: the window's bool; any window error -> BufferQueue's default true (AOSP answers
    // NO_ERROR with the stored value whatever the queue's state), also when the window wrote something first
    g_outBool = true; reset(0); jint it = nativeIsProducerThrottlingEnabled(nullptr, nullptr, A);
    CHECK(one("perform", &aw->anw, NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED) && it == 1, "nativeIsProducerThrottlingEnabled adapter true (got %d)", it);
    if (!one("perform", &aw->anw, NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED)) dump("nativeIsProducerThrottlingEnabled");
    g_outBool = false; reset(0); it = nativeIsProducerThrottlingEnabled(nullptr, nullptr, A);
    CHECK(it == 0, "nativeIsProducerThrottlingEnabled adapter false (got %d)", it);
    g_performWrites = false; reset(-ENOSYS); it = nativeIsProducerThrottlingEnabled(nullptr, nullptr, A);
    CHECK(it == 1, "nativeIsProducerThrottlingEnabled adapter -ENOSYS, nothing written -> BufferQueue default true (got %d)", it);
    g_performWrites = true; g_outBool = true; reset(-ENOSYS); it = nativeIsProducerThrottlingEnabled(nullptr, nullptr, A);
    CHECK(it == 1, "nativeIsProducerThrottlingEnabled adapter -ENOSYS -> true (got %d)", it);
    g_outBool = false; reset(-ENODEV); it = nativeIsProducerThrottlingEnabled(nullptr, nullptr, A);
    CHECK(it == 1, "nativeIsProducerThrottlingEnabled adapter -ENODEV after writing false -> true (got %d)", it);
    g_performWrites = false; reset(0); it = nativeIsProducerThrottlingEnabled(nullptr, nullptr, A);
    CHECK(it == 1, "nativeIsProducerThrottlingEnabled adapter rc 0, nothing written -> BufferQueue default true (got %d)", it);
    g_performWrites = true; g_outBool = true;
    // android::Surface paths unchanged for the rest
    reset(0); nativeSetSharedBufferModeEnabled(nullptr, nullptr, S, 0);
    CHECK(one("perform", sfAnw, NATIVE_WINDOW_SET_SHARED_BUFFER_MODE), "nativeSetSharedBufferModeEnabled android::Surface -> AOSP path");
    reset(0); nativeSetAutoRefreshEnabled(nullptr, nullptr, S, 0);
    CHECK(one("perform", sfAnw, NATIVE_WINDOW_SET_AUTO_REFRESH), "nativeSetAutoRefreshEnabled android::Surface -> AOSP path");
    reset(0); nativeSetProducerThrottlingEnabled(nullptr, nullptr, S, 0);
    CHECK(one("perform", sfAnw, NATIVE_WINDOW_SET_PRODUCER_THROTTLING_ENABLED), "nativeSetProducerThrottlingEnabled android::Surface -> AOSP path");
    reset(0); nativeIsProducerThrottlingEnabled(nullptr, nullptr, S);
    CHECK(one("perform", sfAnw, NATIVE_WINDOW_GET_PRODUCER_THROTTLING_ENABLED), "nativeIsProducerThrottlingEnabled android::Surface -> AOSP path");
    g_queryValue = 480; reset(0); jint sh = nativeGetHeight(nullptr, nullptr, S);
    CHECK(one("query", sfAnw, NATIVE_WINDOW_HEIGHT) && sh == 480, "nativeGetHeight android::Surface -> AOSP path");
    // no adapter window ever reached through a shifted slot
    printf("passed=%d failed=%d (android::Surface ANativeWindow offset %ld)\n", passed, failed, shift);
    return failed ? 1 : 0;
}
'''

# Each guard is disabled in place (`if (false) {`): the AOSP path then runs for an adapter window, exactly as with the guard
# removed, and every hunk keeps its shape (GNU patch treats a hunk whose leading and trailing context differ as anchored at the
# file's end, so cutting the block out would not apply).
MUTANTS = [(f'remove the {n} guard', n) for n in NATIVES] + [
    ('setFrameRate through the AOSP cast',
     '+        ANativeWindow* anw = ohWindow(nativeObject);\n+        static std::atomic<bool> logged{false};\n+        return ohAcceptLikeBufferQueue(anw->perform(anw, NATIVE_WINDOW_SET_FRAME_RATE',
     '+        ANativeWindow* anw = static_cast<ANativeWindow*>(reinterpret_cast<Surface*>(nativeObject));\n+        static std::atomic<bool> logged{false};\n+        return ohAcceptLikeBufferQueue(anw->perform(anw, NATIVE_WINDOW_SET_FRAME_RATE'),
    ('setFrameRate skips AOSP validation', 'if (!ValidateFrameRate(frameRate, compatibility, changeFrameRateStrategy, "Surface::setFrameRate", false)) {',
     'if (false && !ValidateFrameRate(frameRate, compatibility, changeFrameRateStrategy, "Surface::setFrameRate", false)) {'),
    ('setFrameRate drops the strategy', 'double(frameRate), compatibility,\n+                                                    int(changeFrameRateStrategy)), "frame rate", &logged);',
     'double(frameRate), compatibility,\n+                                                    0), "frame rate", &logged);'),
    ('only -ENOSYS accepted (a detached window throws)', '+    if (rc == 0) return 0;', '+    if (rc != -ENOSYS) return rc;'),
    ('no window answer accepted', '+    if (rc == 0) return 0;', '+    return rc;'),
    ('accepted without the [PARTIAL] line', '+        ALOGW("oh-adapter: [PARTIAL] %s not applied', '+        if (0) ALOGW("oh-adapter: [PARTIAL] %s not applied'),
    ('[PARTIAL] logged on every call', '+    if (!logged->exchange(true)) {', '+    if (!logged->load()) {'),
    ('log-once flag checked then set (two steps, racy)', '+    if (!logged->exchange(true)) {', '+    if (!logged->load() && !logged->exchange(true)) {'),
    ('a plain static bool log-once flag (data race)',
     '+        static std::atomic<bool> logged{false};\n+        return ohAcceptLikeBufferQueue(anw->perform(anw, NATIVE_WINDOW_SET_FRAME_RATE',
     '+        static bool logged = false;\n+        return ohAcceptLikeBufferQueue(anw->perform(anw, NATIVE_WINDOW_SET_FRAME_RATE'),
    ('getWidth queries the height', 'anw->query(anw, NATIVE_WINDOW_WIDTH, &value);\n+        return value;',
     'anw->query(anw, NATIVE_WINDOW_HEIGHT, &value);\n+        return value;'),
    ('isProducerThrottling keeps what the window wrote before failing', '+        return rc == 0 ? outEnabled : true;', '+        return outEnabled;'),
    ('isProducerThrottling answers false on a window error', '+        return rc == 0 ? outEnabled : true;', '+        return rc == 0 ? outEnabled : false;'),
    ('the existing surface cast unguarded in nativeGetFromSurfaceControl',
     '+    Surface* self(ohOwnsSurface(nativeObject) ? nullptr : reinterpret_cast<Surface *>(nativeObject));',
     '+    Surface* self(reinterpret_cast<Surface *>(nativeObject));'),
    ('a receiver bool not taken from ohOwnsSurface (nativeReadFromParcel)', '+    const bool selfIsAdapter = ohOwnsSurface(nativeObject);',
     '+    const bool selfIsAdapter = false;'),
    ('isProducerThrottling defaults to false', '+        bool outEnabled = true;', '+        bool outEnabled = false;'),
    ('autoRefresh sends the shared-buffer op', 'return ohAcceptLikeBufferQueue(anw->perform(anw, NATIVE_WINDOW_SET_AUTO_REFRESH, int(enabled)),',
     'return ohAcceptLikeBufferQueue(anw->perform(anw, NATIVE_WINDOW_SET_SHARED_BUFFER_MODE, int(enabled)),'),
]


def remove_guard(patch, native):
    """The patch with NATIVE's guard disabled: its `+    if (ohOwnsSurface(nativeObject)) {` line becomes `if (false) {`.
    None unless NATIVE is defined exactly once and holds exactly one such guard (T194 K37 rule-18: with two, disabling
    one leaves the other -- not the fault the mutant stands for)."""
    lines = patch.split('\n')
    heads = [i for i, l in enumerate(lines) if re.match(rf'^[ +]static \w+ {native}\(', l)]
    if len(heads) != 1:
        return None
    guards = []
    for j in range(heads[0], len(lines)):
        if lines[j].startswith('+    if (ohOwnsSurface(nativeObject)) {'):
            guards.append(j)
        # the function ends at its closing brace, or where the patch's view of it ends: the next hunk, or the next
        # function (a body whose brace is outside the hunk's context)
        if lines[j].startswith(' }') or lines[j].startswith('+}') or lines[j].startswith('@@') \
                or (j > heads[0] and re.match(r'^[ +]static ', lines[j])):
            break
    if len(guards) != 1:
        return None
    lines[guards[0]] = '+    if (false) {'
    return '\n'.join(lines)


def rehunk(patch):
    """Recompute every hunk's line counts after a mutation changed the number of '+' lines (patch(1) needs them exact)."""
    out, lines, i = [], patch.split('\n'), 0
    while i < len(lines):
        m = re.match(r'@@ -(\d+),(\d+) \+(\d+),(\d+) @@(.*)', lines[i])
        if not m:
            out.append(lines[i]); i += 1; continue
        j = i + 1; old = new = 0
        while j < len(lines) and not lines[j].startswith('@@') and not lines[j].startswith('--- '):
            l = lines[j]
            if l.startswith('+'): new += 1
            elif l.startswith('-'): old += 1
            elif l.startswith(' ') or l == '': old += 1; new += 1
            j += 1
        while j > i + 1 and lines[j - 1] == '' and j == len(lines):
            j -= 1; old -= 1; new -= 1
        body = lines[i + 1:j]
        # a hunk the mutation left without any change is dropped: GNU patch calls it malformed
        if any(l.startswith(('+', '-')) for l in body):
            out.append('@@ -%s,%d +%s,%d @@%s' % (m.group(1), old, m.group(3), new, m.group(5)))
            out.extend(body)
        i = j
    return '\n'.join(out)


def extract(src, name):
    m = re.search(rf'\nstatic [^\n(]*\b{name}\(', src)
    if not m:
        raise SystemExit(f'FAIL {name} not found in the patched source')
    i = src.index('{', m.end()); d = 0; j = i
    while True:
        d += {'{': 1, '}': -1}.get(src[j], 0)
        if d == 0:
            break
        j += 1
    return src[m.start() + 1:j + 1]


def compiler():
    for c in (os.environ.get('CXX'), 'clang++', 'g++', 'c++'):
        if c and shutil.which(c):
            return shutil.which(c)
    return None


MARKER = '// ---- oh-adapter: Surface objects in this process are not android::Surface ----'


def pristine():
    """AOSP 17's own android_view_Surface.cpp.  A build that ran in this tree applies the adapter patch to the working file
    (build_aosp_lib.sh, the build overlay), so the committed blob is read first; a patched working file is refused."""
    r = subprocess.run(['git', '-C', str(AOSP / 'frameworks/base'), 'show', 'HEAD:core/jni/android_view_Surface.cpp'],
                       capture_output=True, text=True)
    if r.returncode == 0 and MARKER not in r.stdout:
        return r.stdout, 'git HEAD of frameworks/base'
    text = (AOSP / SRC).read_text()
    return (None, 'working file already carries the adapter patch') if MARKER in text else (text, 'working file')


def validate_frame_rate():
    """AOSP 17's own android::ValidateFrameRate (frameworks/native libs/gui/FrameRateUtils.cpp), cut out by name: the patch
    calls it for adapter windows exactly as BufferQueueProducer::setFrameRate does."""
    r = subprocess.run(['git', '-C', str(AOSP / 'frameworks/native'), 'show', 'HEAD:libs/gui/FrameRateUtils.cpp'],
                       capture_output=True, text=True)
    text = r.stdout if r.returncode == 0 else ((AOSP / 'frameworks/native/libs/gui/FrameRateUtils.cpp').read_text()
                                              if (AOSP / 'frameworks/native/libs/gui/FrameRateUtils.cpp').is_file() else '')
    m = re.search(r'\nbool ValidateFrameRate\(', text)
    if not m:
        return None, 'ValidateFrameRate not found'
    i = text.index('{', m.end()); d = 0; j = i
    while True:
        d += {'{': 1, '}': -1}.get(text[j], 0)
        if d == 0:
            break
        j += 1
    return text[m.start() + 1:j + 1], 'frameworks/native git HEAD'


RECEIVER_CAST = re.compile(r'reinterpret_cast<Surface ?\*>\(nativeObject\)')
RECEIVER_CASTS = 22   # AOSP 17's android_view_Surface.cpp casts the receiver handle to android::Surface in 22 natives


def receiver_audit(src):
    """Every cast of the receiver handle (jlong nativeObject) to android::Surface in the patched file, in every native, not
    only the seven compiled above: it must sit behind an ownership check of that same handle -- an earlier
    `if (ohOwnsSurface(nativeObject)) {` block that returns (or `if (ohOwnsSurface(nativeObject)) return ...;`), or `ohOwnsSurface(nativeObject) ? nullptr : <cast>` in the
    statement itself (directly or through a bool initialised from it).  A guard on another handle (the SurfaceControl,
    the BLASTBufferQueue) does not cover the receiver: copyFrom can pair an adapter window with an AOSP control."""
    out, n = [], 0
    for m in re.finditer(r'^static [\w<>]+ ?\*? ?(\w+)\(([^)]*)\)\s*\{', src, re.M):
        if not re.search(r'\bjlong nativeObject\b', m[2]):
            continue
        i = m.end() - 1; d = 0; j = i
        while True:
            d += {'{': 1, '}': -1}.get(src[j], 0)
            if d == 0:
                break
            j += 1
        body = src[i:j + 1]
        for c in RECEIVER_CAST.finditer(body):
            n += 1
            pre = body[:c.start()]
            stmt = pre[max(pre.rfind(';'), pre.rfind('{'), pre.rfind('}')) + 1:]
            ok = False
            for g in re.finditer(r'\bif \(ohOwnsSurface\(nativeObject\)\) \{', pre):
                k = g.end() - 1; d = 0; e = k
                while True:
                    d += {'{': 1, '}': -1}.get(body[e], 0)
                    if d == 0:
                        break
                    e += 1
                ok = ok or (e < c.start() and re.search(r'\breturn\b', body[k:e]) is not None)
            if re.search(r'\bif \(ohOwnsSurface\(nativeObject\)\) return\b[^;{}]*;', pre):
                ok = True
            t = re.search(r'\b(\w+) \? nullptr : $', stmt)
            if re.search(r'ohOwnsSurface\(nativeObject\) \? nullptr : $', stmt) or (
                    t and re.search(r'\b%s = ohOwnsSurface\(nativeObject\);' % t[1], pre)):
                ok = True
            line = body[body.rfind('\n', 0, c.start()) + 1:body.find('\n', c.end())].strip()
            out.append(('PASS' if ok else 'FAIL') + f' receiver cast in {m[1]} behind ohOwnsSurface(nativeObject): {line}')
    out.append(('PASS' if n == RECEIVER_CASTS else 'FAIL') + f' receiver casts audited: {n} (AOSP 17: {RECEIVER_CASTS})')
    return out


LOG_ONCE_FLAGS = 5   # setFrameRate, the three mode setters and the throttling query each keep one


def flag_audit(src):
    """The log-once flags are touched from any app thread (Codex r2): each is a std::atomic<bool> set with one
    exchange(true) -- no plain static bool, no load-then-store -- in ohAcceptLikeBufferQueue and the seven natives."""
    code = extract(src, 'ohAcceptLikeBufferQueue') + '\n' + '\n'.join(extract(src, n) for n in NATIVES)
    helper = extract(src, 'ohAcceptLikeBufferQueue')
    out = []
    plain = re.findall(r'^\s*static (?:volatile )?bool \w+.*$', code, re.M)
    out.append(('FAIL' if plain else 'PASS') + f' no plain static bool flag in the adapter natives ({[l.strip() for l in plain]})')
    n = len(re.findall(r'^\s*static std::atomic<bool> logged\{false\};$', code, re.M))
    out.append(('PASS' if n == LOG_ONCE_FLAGS else 'FAIL') + f' {n} std::atomic<bool> log-once flags (expected {LOG_ONCE_FLAGS})')
    ok = helper.count('logged->exchange(true)') == 1 and not re.search(r'logged->(?:load|store)\(', helper)
    out.append(('PASS' if ok else 'FAIL') + ' ohAcceptLikeBufferQueue sets its flag with one exchange(true), no load / store')
    return out


def run(cxx, patch_text, tmp):
    work = Path(tempfile.mkdtemp(dir=tmp))
    (work / 'a' / Path(SRC).parent).mkdir(parents=True)
    (work / 'a' / SRC).write_text(PRISTINE[0])
    (work / 'p.patch').write_text(patch_text)
    r = subprocess.run(['patch', '-p1', '--no-backup-if-mismatch', '-s', '-i', str(work / 'p.patch')], cwd=work / 'a',
                       capture_output=True, text=True)
    if r.returncode:
        return 'PATCH', r.stdout + r.stderr
    src = (work / 'a' / SRC).read_text()
    audit = receiver_audit(src) + flag_audit(src)
    audit_text = ''.join(l + '\n' for l in audit if l.startswith('FAIL'))
    audit_text += f'source audit: {sum(l.startswith("PASS") for l in audit)}/{len(audit)}\n'
    bad = any(l.startswith('FAIL') for l in audit)
    if bad:   # a source-level defect: reported without compiling (a plain bool flag would not even compile here)
        return 'FAIL', audit_text
    a = src.index(MARKER)
    b = src.index('}  // namespace', a) + len('}  // namespace')
    helpers = src[a:b].replace('#include <dlfcn.h>', '')
    body = VALIDATE[0] + '\n' + extract(src, 'ohAcceptLikeBufferQueue') + '\n' + '\n'.join(extract(src, n) for n in NATIVES)
    (work / 't.cpp').write_text(PRELUDE + helpers + '\nnamespace android {\n' + body + '\n}  // namespace android\n'
                                + HARNESS)
    inc = [f'-I{AOSP / d}' for d in INCLUDES]
    # AOSP's NDK headers (android/hardware_buffer.h) carry clang's nullability qualifiers; GCC (the build-host suite's
    # c++) does not know them.  Define them away -- harmless under clang, where -w hides the keyword-macro warning.
    nullability = ['-D_Nullable=', '-D_Nonnull=', '-D_Null_unspecified=']
    r = subprocess.run([cxx, '-std=c++17', '-O0', '-w', *nullability, *inc, str(work / 't.cpp'), '-o', str(work / 't')],
                       capture_output=True, text=True)
    if r.returncode:
        return 'COMPILE', r.stdout + r.stderr
    r = subprocess.run([str(work / 't')], capture_output=True, text=True, timeout=60)
    return ('PASS' if r.returncode == 0 and not bad else 'FAIL'), audit_text + r.stdout + r.stderr


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each guard / anchor in the patch, as below
        patch = PATCH.read_text()
        for m in MUTANTS:
            if len(m) == 2:
                mutanchors.require(m[0], remove_guard(patch, m[1]) is not None, 'a guard line in %s' % m[1])
            else:
                mutanchors.check(m[0], patch, m[1])
        mutanchors.done(len(MUTANTS))
    cxx = compiler()
    if not cxx:
        print('host_surface_jni_guards_test: no C++ compiler'); return 3
    if not (AOSP / SRC).is_file() or not (AOSP / INCLUDES[0] / 'system/window.h').is_file():
        print(f'host_surface_jni_guards_test: no AOSP 17 tree at {AOSP} (set AOSP_ROOT)'); return 3
    global PRISTINE, VALIDATE
    PRISTINE = pristine()
    VALIDATE = validate_frame_rate()
    if VALIDATE[0] is None:
        print(f'host_surface_jni_guards_test: no AOSP FrameRateUtils.cpp ({VALIDATE[1]})'); return 3
    if PRISTINE[0] is None:
        print(f'host_surface_jni_guards_test: no pristine AOSP android_view_Surface.cpp ({PRISTINE[1]})'); return 3
    print(f'AOSP source: {PRISTINE[1]}')
    patch = PATCH.read_text()
    with tempfile.TemporaryDirectory() as tmp:
        verdict, out = run(cxx, patch, tmp)
        print(out, end='')
        if verdict != 'PASS':
            print(f'host_surface_jni_guards_test: {verdict}'); return 1
        if '--selftest-mutations' in sys.argv:
            killed = 0
            for m in MUTANTS:
                name = m[0]
                if len(m) == 2:
                    mutated = remove_guard(patch, m[1])
                else:
                    mutated = patch.replace(m[1], m[2]) if patch.count(m[1]) == 1 else None
                if mutated is None:
                    print(f'MUTATION BADPAT {name}'); continue
                v, o = run(cxx, rehunk(mutated), tmp)
                ok = v == 'FAIL' and 'FAIL ' in o
                killed += ok
                print(f'MUTATION {"KILLED" if ok else "SURVIVED"} {name}' + ('' if ok else f' ({v})'))
            print(f'mutations: {killed}/{len(MUTANTS)} killed')
            if killed != len(MUTANTS):
                return 1
    print('host_surface_jni_guards_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
