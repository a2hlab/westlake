#!/usr/bin/env python3
"""Host test: B-4 Phase 1 Part 5 -- the reference-counted layer window (PR-B).

What is compiled for real: from oh_anativewindow_bridge.cpp the AdapterAnw layout and its refcount (anw_base_incRef /
anw_base_decRef), oh_anw_destroy, oh_anw_try_release, oh_anw_is_ours, oh_anw_mark_layer, oh_anw_is_counted,
oh_anw_ref_counted, oh_anw_unref_counted and oh_anw_release; from android_view_Surface.cpp.patch the oh-adapter blocks of
nativeCreateFromSurfaceControl, nativeGetFromSurfaceControl and nativeGetFromBlastBufferQueue, twice: as they are in
the tree (NEW) and as main 0f86f550 had them (OLD, embedded below; their hunk sha256 is pinned), plus NEW once more with
the bridge's new hooks absent (a new libandroid_runtime with an older bridge).  Contract (PR-B review B1): the bridge
hands a counted window over with one reference (getOhNativeWindow takes it under the record's lock), the getters keep
it for a different window and give it back for the same one; the fake hooks of a NEW bridge do the same.  The Java side is modelled after AOSP 17
android.view.Surface: updateNativeObject (same pointer: kept; different: the old one nativeRelease'd once),
copyFrom(SurfaceControl / BLASTBufferQueue), transferFrom, release, Surface(SurfaceControl); BBQ_nativeGetSurface's
reference (static check below) is modelled as oh_anw_ref_counted + a new Surface; the session's detach as abandon,
disconnect, then oh_anw_unref_counted (host_layer_surface_test checks that order in the session client itself).
Freed shims are quarantined (never reused) and poisoned, and any later use of one is logged as UAF.

(1) Windows that are not counted (Copilot, #157 PR-B conditions).  Session windows: copyFrom same / different from a
BLASTBufferQueue and from a SurfaceControl, transferFrom, release, Surface(SurfaceControl), getSurface give identical
event logs (every Java nativeRelease, every patch-side release, the refcount of every shim after every step, every
destroy / OH unreference) under OLD, NEW and NEW-without-hooks.  SurfaceTexture windows (PR-B review SF2): main's
nativeGetFromSurfaceControl released the caller's window itself and Java's updateNativeObject released it again -- a
SurfaceTexture window switched to a session window lost its owner's reference and was destroyed (OLD's log shows it);
NEW releases it once (Java), under both bridges: the window lives, with its owner's reference, and nothing touches a
freed shim.
(2) Counted layer windows (NEW): exact counts through getSurface, copyFrom same / different, a session -> layer switch,
Surface(SurfaceControl), transferFrom, release before and after the detach; the shim is destroyed exactly once, only on
the last reference and never before the disconnect, and its OH window is unreferenced exactly once, at that destroy;
oh_anw_mark_layer refuses a SurfaceTexture window.
(3) PR-B review B1: android_view_Surface_getNativeWindow's oh-adapter block (NEW and main's) under a Java Surface
whose release + the layer's detach run right after MonitorExit: NEW took the caller's reference under mLock (the window
lives until the caller's sp goes, then is destroyed once); main's read the freed window (the control).
(4) Static: every hunk of android_view_Surface.cpp.patch other than getNativeWindow's, nativeGetFromSurfaceControl's and
nativeGetFromBlastBufferQueue's is byte-identical to main 0f86f550's (pinned sha256 per hunk) and no hunk was added or
removed; BBQ_nativeGetSurface takes no second reference (the handed one is the Surface's) and gives it back when no
Surface is made; the queue caches its window through CacheWindowLocked; oh_anw_wrap starts a shim uncounted with one
reference.
--selftest-mutations applies source mutations; each must fail a check.  Needs clang++ or g++ (exit 3 with
--require-cxx when there is none, else SKIP).
Run: python3 tool/tests/host_anw_lifetime_test.py [--selftest-mutations] [--require-cxx]
"""
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JNI = 'src/framework/app-bridge/surface/jni/'
ANW, BBQ = JNI + 'oh_anativewindow_bridge.cpp', JNI + 'blast_buffer_queue_bridge.cpp'
SCB = JNI + 'surfacecontrol_bridge.cpp'


def lock_scope(fn_text):
    """The text of the block that opens the first `std::lock_guard<std::mutex> lock(g_liveLock);` of fn_text."""
    i = fn_text.index('std::lock_guard<std::mutex> lock(g_liveLock);')
    o = fn_text.rindex('{', 0, i)
    depth = 0
    for j in range(o, len(fn_text)):
        depth += {'{': 1, '}': -1}.get(fn_text[j], 0)
        if depth == 0:
            return fn_text[o:j + 1], fn_text[j + 1:]
    raise SystemExit('unbalanced lock scope')
PATCH = 'src/aosp_patches/frameworks/base/core/jni/android_view_Surface.cpp.patch'
GETTERS = {8: 'nativeCreateFromSurfaceControl', 9: 'nativeGetFromSurfaceControl', 10: 'nativeGetFromBlastBufferQueue'}
GETNW = 1           # android_view_Surface_getNativeWindow's hunk (PR-B review B1)
CHANGED = (GETNW, 9, 10)   # the hunks this PR changes; 8 is compiled (it takes a handed reference) but must stay main's
# T25 (software lockCanvas, evidence/T25-lockcanvas/DESIGN.md v3.1) changes three more hunks on purpose: 0 (the oh_anw_acquire
# hook next to ohReleaseWindow), 5 (nativeLockCanvas) and 6 (nativeUnlockCanvasAndPost).  They are pinned to T25's bytes
# instead of main 0f86f550's, so they cannot drift unseen either; every other hunk stays main's.
T25_PINNED = {0: '513b264cf24ac05bcbcd00587de7db1b34e12809ff6b84342d5223709412395c', 5: '408148bf7dc35098670501b764fdacdd106a3e064dd0ba3c6d0a03bd43391e21', 6: '628cff2d298fb6d5bdf27b26d0d30aee09b9f50ba14dcf96d5c41d7d7a7c3cd5'}
# R-ADP-099 (fix/surface-jni-adapter-guards, evidence/r11-c624-classify-20261122) adds the ohOwnsSurface() guard to seven
# natives in six new hunks (nativeSetProducerThrottlingEnabled's hunk also covers nativeIsProducerThrottlingEnabled;
# nativeSetSharedBufferModeEnabled's also carries the ohAcceptUnsupported helper).  They are set aside by the first guarded
# native whose definition the hunk body adds or keeps (not the @@ header: diff names the preceding function there) and
# pinned to that PR's bytes; every other hunk keeps its index and pin above / below, so nothing else can drift unseen.
# host_surface_jni_guards_test compiles and mutates these six.
SG_PINNED = {
    'nativeGetWidth': 'e5550b87a92a751e58446fc4f0c445bd264c68f973acc8b0a50c43f66e16295b',
    'nativeGetHeight': '16b5f536d5adcbec0b1f6b4735841e51ff54773c9d9285e199e0e940d784fc1b',
    'nativeSetSharedBufferModeEnabled': '90a5d99a299ee2f64baee578fb8120fead65add50edb9f18d132f109bc023305',
    'nativeSetAutoRefreshEnabled': '8d4c82dd2e01629262d23cd737054af408f020e3ba78aaced2a5bb5c7cbe58ac',
    'nativeSetFrameRate': '03acab33f2ad991aff192981a7f19b041fe07a86ce4852add0a9ea3ba529c00d',
    'nativeSetProducerThrottlingEnabled': 'ee0638efd5bed71846f20dacbb3a8e6ac1902d6bcdd676c746e354b89d013c5b',
}


def sg_name(body):
    if not re.search(r'^\+\s*if \(ohOwnsSurface\(nativeObject\)\) \{', body, re.M):
        return None
    m = re.search(r'^[ +]static \w+ (%s)\(' % '|'.join(SG_PINNED), body, re.M)
    return m[1] if m else None


# main 0f86f550's android_view_Surface.cpp.patch, sha256 of each hunk body (the lines after its @@ header)
PINNED = [
    '932d066a39a357b9e76a7bb32d5ca93952ca7e7a2df27ce2c42416140a5db28e', '01658bc1f27016c55cf2634538d959dfc612047d5ec30460c9127d8cf232e243',
    'fde3fbd948b3b960822aa266731aecd6ce0f8566e5f7ebfeb3e06d1a440c1f17', '119ee42f626f9968307813ad53655f71884c23ca728ed5ead83fb1318a3af1c3',
    'b66c09e85e4496c743ccb66bca1c4a950cc56a3837e5be2061371ab8b64a4fdc', '239f248462268202a2cc80754434e2b5930cfbb35c45ed6962fb94dc50162ef8',
    '7ceb12e26b2c229593e4eba6b1de78aa04c44321d9a36090d4d4ee8e8f6c70be', '4ded5ecf16c13b583a01e3d4ed62e95f5b5fd5015e1aefed263b153c55cf8584',
    '0462d5ba4ef5a5aaa98d1760e6d6921b6b8a686b9e7ad5fca8f3e6cf08ad40a5', '2951758952a7792dd79c5a98dbc0c582bcc07fea1582708395be57c4c5ae5008',
    'adfaabecf8fd4e39bce86d00b7c8d418ea9bd16abb69c3e404feff7bfda78ba2', '45f6bedfc7337dbe01d29ea7e8e67c09af1c8283a71ea5cd45849bef571f64e5',
    'a2b14394bd57318c3bcb1b2b25f66825c2c32388b7f5dfe23fc39a14c9832a9c', 'e8a247c484fd572ebd3f8257a1a78bb04bd546a3fbb2c57ab2a5fff541de4bb0',
    'b920c8fa83f25df9e70f94bbd2ad68ffad93be2539e1a99edb94a4018e3aa1f8', '164d58a06c927ba8a9069bef9c07548e10a007ac7ae777f76a4d1ec0e6a3ab91',
    '3d3d0bae850f0290f079f467ef6c38d54bf26885bd771f1dbb4f554399ba3108',
]

# main 0f86f550's three getter hunks (their sha256 is PINNED[8..10])
OLD_HUNK_8 = r''' #ifdef __ANDROID__
 static jlong nativeCreateFromSurfaceControl(JNIEnv* env, jclass clazz,
         jlong surfaceControlNativeObj) {
+    {
+        static OhAnwFromScFn fromSc = ohHook<OhAnwFromScFn>("oh_anw_from_surface_control");
+        if (fromSc != nullptr) {
+            void* w = fromSc(static_cast<long long>(surfaceControlNativeObj));
+            if (w != nullptr) return reinterpret_cast<jlong>(w);
+        }
+        // An adapter SurfaceControl without a window (no session yet, or a child
+        // layer without an OH surface) has no Surface; it is not an
+        // android::SurfaceControl either, so the AOSP body below must not see it.
+        if (ohOwnsSurfaceControl(surfaceControlNativeObj)) return 0;
+    }
     sp<SurfaceControl> ctrl(reinterpret_cast<SurfaceControl *>(surfaceControlNativeObj));
     sp<Surface> surface(ctrl->createSurface());
     if (surface != NULL) {'''
OLD_HUNK_9 = r''' static jlong nativeGetFromSurfaceControl(JNIEnv* env, jclass clazz,
         jlong nativeObject,
         jlong surfaceControlNativeObj) {
+    {
+        static OhAnwFromScFn fromSc = ohHook<OhAnwFromScFn>("oh_anw_from_surface_control");
+        if (fromSc != nullptr) {
+            void* w = fromSc(static_cast<long long>(surfaceControlNativeObj));
+            if (w != nullptr) {
+                if (ohOwnsSurface(nativeObject)) {
+                    ohReleaseWindow(nativeObject);
+                }
+                return reinterpret_cast<jlong>(w);
+            }
+        }
+        // As in nativeCreateFromSurfaceControl: no window, and not for the AOSP body.
+        if (ohOwnsSurfaceControl(surfaceControlNativeObj)) return 0;
+    }
     Surface* self(reinterpret_cast<Surface *>(nativeObject));
     sp<SurfaceControl> ctrl(reinterpret_cast<SurfaceControl *>(surfaceControlNativeObj));
 '''
OLD_HUNK_10 = r''' 
 static jlong nativeGetFromBlastBufferQueue(JNIEnv* env, jclass clazz, jlong nativeObject,
                                            jlong blastBufferQueueNativeObj) {
-    Surface* self(reinterpret_cast<Surface*>(nativeObject));
+    // oh-adapter: every BLASTBufferQueue in this process is the adapter's
+    // OhBlastQueue (blast_buffer_queue_bridge.cpp re-registers nativeCreate).
+    // The sp<BLASTBufferQueue> below took a RefBase reference on it: SIGBUS in
+    // RefBase::incStrong, at the queue name string's capacity word + 4
+    // (native-crash cluster C1, 2026-11-17: 25 apps, all via
+    // SurfaceView.copySurface).  The bridge answers instead: the queue's window,
+    // or 0 when it has none -- a SurfaceView's child layer has no OH surface of
+    // its own yet (graphics design X3, B-4), and 0 leaves the Java Surface
+    // invalid, so SurfaceView dispatches no surfaceCreated.  Surface.copyFrom
+    // releases the previous object itself when the answer differs.
+    if (ohOwnsBlastBufferQueue(blastBufferQueueNativeObj)) {
+        static OhBbqGetWindowFn getWindow = ohHook<OhBbqGetWindowFn>("oh_bbq_get_window");
+        void* w = getWindow != nullptr
+                ? getWindow(static_cast<long long>(blastBufferQueueNativeObj)) : nullptr;
+        return reinterpret_cast<jlong>(w);
+    }
+    Surface* self(ohOwnsSurface(nativeObject) ? nullptr : reinterpret_cast<Surface*>(nativeObject));
     sp<BLASTBufferQueue> queue = reinterpret_cast<BLASTBufferQueue*>(blastBufferQueueNativeObj);
     const sp<IGraphicBufferProducer>& bufferProducer = queue->getIGraphicBufferProducer();
     // If the underlying IGBP's are the same, we don't need to do anything.'''
OLD_HUNK_1 = r''' }
 
 sp<ANativeWindow> android_view_Surface_getNativeWindow(JNIEnv* env, jobject surfaceObj) {
+    // An adapter-owned Surface carries an ANativeWindow-layout object, not an
+    // android::Surface, so android_view_Surface_getSurface() below deliberately
+    // hands back an empty sp for it.  Falling through to that here would give
+    // ANativeWindow_fromSurface() a null window while nativeIsValid() reports
+    // the very same handle as usable.  hwui then never reaches
+    // requireGlContext(), mMaxTextureSize stays at its -1 initial value, and
+    // the first frame aborts in fitsOnLayer() on LOG_ALWAYS_FATAL_IF.  Whether
+    // a handle is usable and which window it denotes must therefore come from
+    // one predicate: ohOwnsSurface(), called by both nativeIsValid() and here.
+    //
+    // sp<ANativeWindow> over a non-RefBase object is safe: ANativeWindow's
+    // incStrong/decStrong forward to common.incRef/decRef, which the adapter
+    // fills in when it builds the window.  This sp plus the caller's own
+    // ANativeWindow_acquire() leave the net +1 reference AOSP's path leaves,
+    // balanced by the caller's ANativeWindow_release().
+    {
+        jobject lock = env->GetObjectField(surfaceObj, gSurfaceClassInfo.mLock);
+        jlong nativeObject = 0;
+        if (env->MonitorEnter(lock) == JNI_OK) {
+            nativeObject = env->GetLongField(surfaceObj, gSurfaceClassInfo.mNativeObject);
+            env->MonitorExit(lock);
+        }
+        env->DeleteLocalRef(lock);
+        if (ohOwnsSurface(nativeObject)) {
+            return sp<ANativeWindow>(reinterpret_cast<ANativeWindow*>(nativeObject));
+        }
+    }
     return android_view_Surface_getSurface(env, surfaceObj);
 }
 '''
OLD = {GETNW: OLD_HUNK_1, 8: OLD_HUNK_8, 9: OLD_HUNK_9, 10: OLD_HUNK_10}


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


def hunks(patch):
    out, cur = [], None
    for l in patch.split('\n'):
        m = re.match(r'^@@ -\d+,\d+ \+\d+,\d+ @@(.*)$', l)
        if m:
            cur = [m.group(1), []]
            out.append(cur)
        elif cur is not None:
            cur[1].append(l)
    return [(c, '\n'.join(b)) for c, b in out]


def adapter_block(body, name):
    """The '+' lines of a getter hunk: the oh-adapter block at the top of `name` (AOSP lines dropped)."""
    added = [l[1:] for l in body.split('\n') if l.startswith('+') and 'Surface* self(' not in l]
    if not added:
        raise SystemExit('no oh-adapter block in the %s hunk' % name)
    return '\n'.join(added) + '\n'


SIG = {
    'nativeCreateFromSurfaceControl': 'jlong %s(JNIEnv* env, jclass clazz, jlong surfaceControlNativeObj)',
    'nativeGetFromSurfaceControl': 'jlong %s(JNIEnv* env, jclass clazz, jlong nativeObject, jlong surfaceControlNativeObj)',
    'nativeGetFromBlastBufferQueue': 'jlong %s(JNIEnv* env, jclass clazz, jlong nativeObject, jlong blastBufferQueueNativeObj)',
}


def getters(hs, ns, hook):
    code = 'namespace %s {\n#define ohHook %s\n' % (ns, hook)
    for i, name in GETTERS.items():
        code += (SIG[name] % name) + ' {\n' + adapter_block(hs[i], name) + '    return kAospPath;   // the AOSP body: never for an adapter handle\n}\n'
    # B1: android_view_Surface_getNativeWindow's oh-adapter block; its AOSP tail is android_view_Surface_getSurface
    code += ('sp<ANativeWindow> getNativeWindow(JNIEnv* env, jobject surfaceObj) {\n'
             + adapter_block(hs[GETNW], 'android_view_Surface_getNativeWindow')
             + '    g_ev.push_back("aosp-getSurface");\n    return sp<ANativeWindow>();\n}\n')
    return code + '#undef ohHook\n}  // namespace %s\n' % ns


PRE = r'''
#include <atomic>
// T25: oh_anw_destroy detaches from the CPU-lock ownership registry (oh_window_owner.cpp, tested by
// host_anw_cpu_lock_test.py); a no-op here.
namespace oh_cpu { inline void detach(const void*, void*) {} inline void releaseEgl(void*) {} }
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <algorithm>
#include <map>
#include <mutex>
#include <new>
#include <set>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>
struct android_native_base_t {
    int magic; int version; void* reserved[4];
    void (*incRef)(struct android_native_base_t*);
    void (*decRef)(struct android_native_base_t*);
};
struct ANativeWindow { struct android_native_base_t common; };
struct ANativeWindowBuffer { int dummy; };
struct NativeWindowBuffer;
typedef struct NativeWindowBuffer OHNativeWindowBuffer;
struct OHNativeWindow;
#define ALOGI(...) ((void)0)
#define ALOGW(...) ((void)0)
#define ALOGE(...) ((void)0)
std::vector<std::string> g_ev;
std::map<const void*, std::string> g_name;
std::set<void*> g_quarantine;
std::map<const void*, int> g_ohUnref;
std::set<const void*> g_st;   // SurfaceTexture-owned windows
extern "C" int32_t OH_NativeWindow_NativeObjectUnreference(void* oh) {
    g_ohUnref[oh]++; g_ev.push_back("ohunref " + g_name[oh]); return 0;
}
extern "C" int oh_st_owns_window(const struct ANativeWindow* w) {
    // a freed (quarantined) shim is no SurfaceTexture's any more: a release that reaches it is the UAF the log shows
    if (g_quarantine.count(const_cast<struct ANativeWindow*>(w))) return 0;
    return g_st.count(w) ? 1 : 0;
}
extern "C" void oh_anw_destroy(struct ANativeWindow* aosp);
namespace {
@@META@@
}  // namespace
namespace std { inline void quarantine_free(void* p) { g_quarantine.insert(p); std::memset(p, 0xA5, sizeof(AdapterAnw)); } }
#define free quarantine_free
@@FUNCS@@
#undef free
'''

MAIN = r'''
static int g_pass = 0, g_fail = 0;
#define CHECK(c, m) do { if (c) { g_pass++; } else { g_fail++; std::printf("FAIL %s\n", m); } } while (0)
typedef int64_t jlong;
struct jclassStub; typedef jclassStub* jclass;
// B1: the Java Surface's mLock / mNativeObject as getNativeWindow reads them; g_atMonitorExit runs at MonitorExit (another
// thread's Surface.release + the session's detach, scheduled into the window after the lock is given up)
typedef void* jobject;
constexpr int JNI_OK = 0;
struct { int mLock = 1, mNativeObject = 2; } gSurfaceClassInfo;
static jlong g_javaObj = 0;
static int g_locked = 0;
static void (*g_atMonitorExit)() = nullptr;
struct JNIEnvStub {
    jobject GetObjectField(jobject, int) { return nullptr; }
    int MonitorEnter(jobject) { ++g_locked; return JNI_OK; }
    jlong GetLongField(jobject, int) { return g_javaObj; }
    int MonitorExit(jobject) { --g_locked; if (g_atMonitorExit) { auto f = g_atMonitorExit; g_atMonitorExit = nullptr; f(); } return JNI_OK; }
    void DeleteLocalRef(jobject) {}
};
typedef JNIEnvStub JNIEnv;
template <class T> struct sp {   // android::sp over an ANativeWindow: incStrong / decStrong are common.incRef / decRef
    T* p = nullptr;
    sp() {}
    explicit sp(T* n) : p(n) { if (p) p->common.incRef(&p->common); }
    sp(const sp& o) : p(o.p) { if (p) p->common.incRef(&p->common); }
    sp& operator=(T* n) { if (n) n->common.incRef(&n->common); if (p) p->common.decRef(&p->common); p = n; return *this; }
    ~sp() { if (p) p->common.decRef(&p->common); }
    T* get() const { return p; }
};
static const jlong kAospPath = -77;
typedef void* (*OhAnwFromScFn)(long long);
typedef void* (*OhBbqGetWindowFn)(long long);
std::map<long long, void*> g_scWin, g_bbqWin;
extern "C" void* fake_from_sc(long long sc) { return g_scWin.count(sc) ? g_scWin[sc] : nullptr; }
extern "C" void* fake_bbq_get_window(long long q) { return g_bbqWin.count(q) ? g_bbqWin[q] : nullptr; }
// a Part 5 bridge: a counted window comes with the caller's reference (getOhNativeWindow under rec->m)
static void noteUafEarly(void* w);
extern "C" void* fake_from_sc_ref(long long sc) { void* w = fake_from_sc(sc); if (w) { noteUafEarly(w); oh_anw_ref_counted(w); } return w; }
extern "C" void* fake_bbq_get_window_ref(long long q) { void* w = fake_bbq_get_window(q); if (w) { noteUafEarly(w); oh_anw_ref_counted(w); } return w; }
template <class T> T hookByName(const char* n, bool withNew) {
    std::string s(n);
    if (s == "oh_anw_from_surface_control") return reinterpret_cast<T>(withNew ? &fake_from_sc_ref : &fake_from_sc);
    if (s == "oh_bbq_get_window") return reinterpret_cast<T>(withNew ? &fake_bbq_get_window_ref : &fake_bbq_get_window);
    if (!withNew) return nullptr;   // an older bridge: the Part 5 hooks are not exported
    if (s == "oh_anw_ref_counted") return reinterpret_cast<T>(&oh_anw_ref_counted);
    if (s == "oh_anw_unref_counted") return reinterpret_cast<T>(&oh_anw_unref_counted);
    if (s == "oh_anw_is_counted") return reinterpret_cast<T>(&oh_anw_is_counted);
    return nullptr;
}
template <class T> T ohHookAll(const char* n) { return hookByName<T>(n, true); }
template <class T> T ohHookOld(const char* n) { return hookByName<T>(n, false); }
static void noteUaf(void* w);
static bool ohOwnsSurface(jlong o) {   // a read of a freed (quarantined) shim is the UAF of PR-B review B1
    if (o != 0) noteUaf(reinterpret_cast<void*>(o));
    return o != 0 && oh_anw_is_ours(reinterpret_cast<const void*>(o)) != 0;
}
static bool ohOwnsSurfaceControl(jlong sc) { return sc != 0; }
static bool ohOwnsBlastBufferQueue(jlong q) { return q != 0; }
static void noteUaf(void* w) { if (g_quarantine.count(w)) g_ev.push_back("UAF " + g_name[w]); }
static void noteUafEarly(void* w) { noteUaf(w); }
static void ohReleaseWindow(jlong o) {   // the patch's own release of the caller's window
    g_ev.push_back("patch-release " + g_name[reinterpret_cast<void*>(o)]);
    noteUaf(reinterpret_cast<void*>(o));
    oh_anw_release(reinterpret_cast<void*>(o));
}
@@GETTERS@@
struct Getters {
    jlong (*createFromSc)(JNIEnv*, jclass, jlong);
    jlong (*getFromSc)(JNIEnv*, jclass, jlong, jlong);
    jlong (*getFromBbq)(JNIEnv*, jclass, jlong, jlong);
};
static Getters G_OLD{&oldg::nativeCreateFromSurfaceControl, &oldg::nativeGetFromSurfaceControl, &oldg::nativeGetFromBlastBufferQueue};
static Getters G_NEW{&newg::nativeCreateFromSurfaceControl, &newg::nativeGetFromSurfaceControl, &newg::nativeGetFromBlastBufferQueue};
static Getters G_NOHOOK{&nohook::nativeCreateFromSurfaceControl, &nohook::nativeGetFromSurfaceControl, &nohook::nativeGetFromBlastBufferQueue};

// ---- shims ----
static std::map<void*, void*> g_ohOf;   // shim -> its OH window (oh_anw_destroy clears a->oh)
static AdapterAnw* A(void* w) { return reinterpret_cast<AdapterAnw*>(w); }
static void* make_shim(const char* name, bool st = false) {   // as oh_anw_wrap (static check below): one reference, uncounted
    auto* a = reinterpret_cast<AdapterAnw*>(std::calloc(1, sizeof(AdapterAnw)));
    a->aosp.common.incRef = anw_base_incRef;
    a->aosp.common.decRef = anw_base_decRef;
    new (&a->refCount) std::atomic<int32_t>(1);
    new (&a->nDequeue) std::atomic<int32_t>(0);
    new (&a->nQueue) std::atomic<int32_t>(0);
    new (&a->nCancel) std::atomic<int32_t>(0);
    new (&a->abandoned) std::atomic<bool>(false);
    new (&a->disconnected) std::atomic<bool>(false);
    new (&a->layerCounted) std::atomic<bool>(false);
    new (&a->bufCacheLock) std::mutex();
    new (&a->eglLock) std::mutex();   // T25 r3 Codex 2: the wrapper's EGL claim lock
    new (&a->geomLock) std::mutex();  // RC-76: tracked default/user geometry lock
    new (&a->bufCache) std::unordered_map<OHNativeWindowBuffer*, AdapterAnwBuffer*>();
    void* oh = std::malloc(8);
    a->oh = reinterpret_cast<OHNativeWindow*>(oh);
    g_ohOf[a] = oh;
    a->magic = kAdapterAnwMagic;
    anw_register(a);                   // T150: as oh_anw_wrap, once built
    g_name[a] = name; g_name[oh] = name;
    if (st) g_st.insert(a);
    return a;
}
static bool destroyed(void* w) { return g_quarantine.count(w) != 0; }
static int rc(void* w) { return destroyed(w) ? -1 : A(w)->refCount.load(); }
static void snap(const char* step, std::vector<void*> ws) {
    std::string s = std::string("step ") + step + ":";
    for (void* w : ws) s += " " + g_name[w] + "=" + std::to_string(rc(w));
    g_ev.push_back(s);
}

// ---- the Java side (AOSP 17 android.view.Surface) ----
struct JS { jlong obj = 0; };
static void nativeRelease(jlong o) {   // the patch's nativeRelease (unchanged hunk): adapter window -> oh_anw_release
    g_ev.push_back("java-release " + g_name[reinterpret_cast<void*>(o)]);
    noteUaf(reinterpret_cast<void*>(o));
    if (ohOwnsSurface(o)) oh_anw_release(reinterpret_cast<void*>(o));
}
static void updateNativeObject(JS& s, jlong n) {
    if (n == s.obj) return;
    if (s.obj != 0) nativeRelease(s.obj);
    s.obj = n;
}
static void copyFromSc(const Getters& g, JS& s, long long sc) { updateNativeObject(s, g.getFromSc(nullptr, nullptr, s.obj, sc)); }
static void copyFromBbq(const Getters& g, JS& s, long long q) { updateNativeObject(s, g.getFromBbq(nullptr, nullptr, s.obj, q)); }
static JS createFromSc(const Getters& g, long long sc) { JS s; s.obj = g.createFromSc(nullptr, nullptr, sc); return s; }
static void transferFrom(JS& s, JS& other) {
    if (&s == &other) return;
    jlong n = other.obj; other.obj = 0;
    if (s.obj != 0) nativeRelease(s.obj);
    s.obj = n;
}
static void release(JS& s) { if (s.obj != 0) { nativeRelease(s.obj); s.obj = 0; } }
static JS getSurface(void* w) { noteUaf(w); oh_anw_ref_counted(w); JS s; s.obj = reinterpret_cast<jlong>(w); return s; }   // BBQ_nativeGetSurface
static JS fromSurfaceTexture(void* w) {   // nativeCreateFromSurfaceTexture (unchanged hunk): one real reference
    noteUaf(w);
    if (w && !g_quarantine.count(w)) A(w)->aosp.common.incRef(&A(w)->aosp.common);
    JS s; s.obj = reinterpret_cast<jlong>(w); return s; }
static void detach(void* w) {   // the session client: abandon, disconnect, then the session's reference
    g_ev.push_back("disconnect " + g_name[w]);
    noteUaf(w);
    oh_anw_unref_counted(w);
}

// (1) windows that are not counted
static std::vector<std::string> sessionRun(const Getters& g) {
    g_ev.clear(); g_scWin.clear(); g_bbqWin.clear();
    void* S1 = make_shim("S1"); void* S2 = make_shim("S2");
    std::vector<void*> all{S1, S2};
    g_scWin[101] = S1; g_scWin[102] = S2; g_bbqWin[201] = S1; g_bbqWin[202] = S2;
    { JS s; copyFromBbq(g, s, 201); snap("bbq S1", all); copyFromBbq(g, s, 201); snap("bbq S1 again", all);
      copyFromBbq(g, s, 202); snap("bbq S2", all); release(s); snap("release", all); }
    { JS s = createFromSc(g, 101); snap("create S1", all); copyFromSc(g, s, 101); snap("sc S1 again", all);
      copyFromSc(g, s, 102); snap("sc S2", all); release(s); snap("release", all); }
    { JS a = createFromSc(g, 101); JS b = createFromSc(g, 102); transferFrom(b, a); snap("transfer S1 over S2", all);
      release(b); release(a); snap("release both", all); }
    { JS s = getSurface(S2); snap("getSurface S2", all); copyFromBbq(g, s, 202); snap("then bbq S2", all); release(s); snap("release", all); }
    for (void* w : all) g_ev.push_back("end " + g_name[w] + "=" + std::to_string(rc(w)));
    return g_ev;
}
static std::vector<std::string> stRun(const Getters& g, void** t1Out) {
    g_ev.clear(); g_scWin.clear(); g_bbqWin.clear();
    void* S1 = make_shim("S1");
    void* T1 = make_shim("T1", true);   // a SurfaceTexture's producer window: the SurfaceTexture holds 1
    *t1Out = T1;
    std::vector<void*> all{S1, T1};
    g_scWin[101] = S1; g_bbqWin[201] = S1;
    { JS s = fromSurfaceTexture(T1); snap("st T1", all); copyFromSc(g, s, 101); snap("st -> sc S1", all); release(s); snap("release", all); }
    { JS s = fromSurfaceTexture(T1); copyFromBbq(g, s, 201); snap("st -> bbq S1", all); release(s); snap("release", all); }
    g_bbqWin[203] = T1;   // a queue whose window is the SurfaceTexture's own (same window: kept, nothing released)
    { JS s = fromSurfaceTexture(T1); copyFromBbq(g, s, 203); snap("st -> bbq T1 (same)", all); release(s); snap("release", all); }
    { JS a = createFromSc(g, 101); JS b = fromSurfaceTexture(T1); transferFrom(b, a); snap("transfer S1 over T1", all);
      release(b); release(a); snap("release both", all); }
    for (void* w : all) g_ev.push_back("end " + g_name[w] + "=" + std::to_string(rc(w)));
    return g_ev;
}
static bool has(const std::vector<std::string>& ev, const std::string& p) {
    for (const auto& e : ev) if (e.rfind(p, 0) == 0) return true;
    return false;
}

int main() {
    // ---- (1) windows that are not counted ----
    // main's getter also released the caller's session window itself (patch-release): a no-op for a session window
    // (oh_anw_release -> oh_anw_try_release), and the release that counts is Java's updateNativeObject, in both.  So
    // the logs must be identical once those no-op lines are taken out -- every refcount snapshot, every Java release,
    // every destroy -- and NEW must have none of them.
    auto withoutPatchRelease = [](std::vector<std::string> v) {
        v.erase(std::remove_if(v.begin(), v.end(), [](const std::string& e) { return e.rfind("patch-release ", 0) == 0; }), v.end());
        return v;
    };
    const auto evOldAll = sessionRun(G_OLD);
    const auto evOld = withoutPatchRelease(evOldAll);
    const auto evNew = sessionRun(G_NEW);
    const auto evNoHook = sessionRun(G_NOHOOK);
    int oldPatchRel = 0;
    for (const auto& e : evOldAll) if (e.rfind("patch-release ", 0) == 0) oldPatchRel++;
    CHECK(oldPatchRel > 0 && !has(evNew, "patch-release") && !has(evNoHook, "patch-release"),
          "(1) session windows: main's getter released them itself, NEW does not");
    CHECK(evOld == evNew, "(1) session windows: otherwise the same Java releases and refcounts as main's, step by step");
    CHECK(evOld == evNoHook, "(1) session windows: NEW getters with an older bridge (no Part 5 hooks) behave as main's");
    if (evOld != evNew) {
        for (size_t i = 0; i < std::max(evOld.size(), evNew.size()); ++i) {
            const std::string a = i < evOld.size() ? evOld[i] : "-", b = i < evNew.size() ? evNew[i] : "-";
            if (a != b) { std::printf("  first difference at %zu: OLD [%s] NEW [%s]\n", i, a.c_str(), b.c_str()); break; }
        }
    }
    bool aosp = false;
    for (const auto& e : evNew) if (e.find("-77") != std::string::npos) aosp = true;
    CHECK(!aosp, "(1) no adapter handle reaches an AOSP body");
    void* t1 = nullptr;
    const auto stOld = stRun(G_OLD, &t1);
    const bool oldLost = destroyed(t1) || has(stOld, "UAF");
    const auto stNew = stRun(G_NEW, &t1);
    const bool newAlive = !destroyed(t1) && rc(t1) == 1;
    const auto stNoHook = stRun(G_NOHOOK, &t1);
    const bool noHookAlive = !destroyed(t1) && rc(t1) == 1;
    CHECK(oldLost, "(1) main's getter released a SurfaceTexture window twice (switched to a session window): it was destroyed");
    CHECK(newAlive && !has(stNew, "UAF") && !has(stNew, "patch-release"),
          "(1) NEW: a SurfaceTexture window is released once (Java), keeps its owner's reference, no freed shim is touched");
    CHECK(noHookAlive && stNoHook == stNew, "(1) the same with an older bridge");
    std::printf("  session log: %zu events; SurfaceTexture: main lost T1=%d, NEW alive=%d\n", evNew.size(), (int)oldLost, (int)newAlive);

    // ---- (2) counted layer windows ----
    const Getters& g = G_NEW;
    g_ev.clear(); g_scWin.clear(); g_bbqWin.clear();
    auto layer = [](const char* n) { void* w = make_shim(n); oh_anw_mark_layer(reinterpret_cast<ANativeWindow*>(w)); return w; };
    auto ohUnrefs = [](void* w) { return g_ohUnref[g_ohOf[w]]; };
    g_quarantine.clear();   // (1)'s shims are left as they are
    g_ev.clear();
    {   // getSurface, copyFrom the same queue twice, detach, then release
        void* L = layer("L1"); void* oh = A(L)->oh; g_bbqWin[301] = L;
        CHECK(oh_anw_is_counted(L) == 1 && rc(L) == 1, "(2) a layer window is counted, holding the session's reference");
        JS s = getSurface(L); CHECK(rc(L) == 2, "(2) getSurface: +1");
        copyFromBbq(g, s, 301); copyFromBbq(g, s, 301); CHECK(rc(L) == 2, "(2) copyFrom the same queue: no new reference");
        JS t; copyFromBbq(g, t, 301); CHECK(rc(L) == 3, "(2) a second Surface copyFrom the queue: +1");
        release(t); CHECK(rc(L) == 2, "(2) its release: -1");
        detach(L); CHECK(rc(L) == 1 && !destroyed(L) && g_ohUnref[oh] == 0, "(2) detach while a Surface holds it: alive, OH window kept");
        release(s); CHECK(destroyed(L) && g_ohUnref[oh] == 1, "(2) the last release destroys it and unreferences its OH window once");
        CHECK(!g_ev.empty() && g_ev.back() == "ohunref L1", "(2) the OH unreference happens at that destroy");
    }
    {   // release before the detach: destroyed at the detach, after the disconnect
        void* L = layer("L2"); void* oh = A(L)->oh; g_bbqWin[302] = L; g_ev.clear();
        JS s; copyFromBbq(g, s, 302); CHECK(rc(L) == 2, "(2) copyFrom an empty Surface: +1");
        release(s); CHECK(rc(L) == 1 && !destroyed(L), "(2) release before the detach: the session's reference keeps it");
        detach(L); CHECK(destroyed(L) && g_ohUnref[oh] == 1, "(2) the detach then destroys it, OH window unreferenced once");
        CHECK(g_ev.size() >= 2 && g_ev[g_ev.size() - 2] == "disconnect L2", "(2) never before the disconnect");
    }
    {   // a different queue: the old window gets its reference back once
        void* L3 = layer("L3"); void* L4 = layer("L4"); g_bbqWin[303] = L3; g_bbqWin[304] = L4;
        JS s; copyFromBbq(g, s, 303); copyFromBbq(g, s, 304);
        CHECK(rc(L3) == 1 && rc(L4) == 2, "(2) copyFrom a different queue: the new +1, the old -1 (once)");
        detach(L3); CHECK(destroyed(L3), "(2) the replaced window goes with its detach");
        release(s); detach(L4); CHECK(destroyed(L4) && ohUnrefs(L4) == 1 && ohUnrefs(L3) == 1, "(2) and the other with its release + detach");
    }
    {   // session window -> layer window through a SurfaceControl; Surface(SurfaceControl); transferFrom
        void* S = make_shim("S9"); void* L = layer("L5"); g_scWin[401] = S; g_scWin[402] = L;
        JS s = createFromSc(g, 401); CHECK(rc(S) == 1, "(2) Surface(SurfaceControl) of a session window: no reference (as before)");
        copyFromSc(g, s, 402); CHECK(rc(L) == 2 && rc(S) == 1, "(2) session -> layer by copyFrom(SurfaceControl): layer +1, session untouched");
        copyFromSc(g, s, 402); CHECK(rc(L) == 2, "(2) the same layer again: no new reference");
        JS c = createFromSc(g, 402); CHECK(rc(L) == 3, "(2) Surface(SurfaceControl) of a layer: +1");
        JS d; transferFrom(d, c); CHECK(rc(L) == 3 && c.obj == 0, "(2) transferFrom moves the reference");
        release(d); release(s); CHECK(rc(L) == 1, "(2) both releases give their references back");
        detach(L); CHECK(destroyed(L), "(2) the detach destroys it");
        copyFromSc(g, s, 401); CHECK(rc(S) == 1, "(2) a session window stays uncounted");
    }
    {   // counted old -> session new (PR-B review SF3): the layer window is released once, by Java
        void* L = layer("L6"); void* S = make_shim("S6"); g_bbqWin[501] = L; g_scWin[502] = S;
        JS s; copyFromBbq(g, s, 501); CHECK(rc(L) == 2, "(2) a layer window copyFrom'd: +1");
        copyFromSc(g, s, 502); CHECK(rc(L) == 1 && rc(S) == 1 && !has(g_ev, "UAF"),
                                     "(2) layer -> session by copyFrom(SurfaceControl): the layer's reference back once, session untouched");
        copyFromBbq(g, s, 501); copyFromBbq(g, s, 501); CHECK(rc(L) == 2, "(2) and back to the layer: +1, the same queue again: no more");
        release(s); detach(L); CHECK(destroyed(L), "(2) then released and detached: destroyed");
    }
    {   // a SurfaceTexture window is never counted
        void* T = make_shim("T9", true);
        oh_anw_mark_layer(reinterpret_cast<ANativeWindow*>(T));
        CHECK(oh_anw_is_counted(T) == 0, "(2) oh_anw_mark_layer refuses a SurfaceTexture window");
        JS s = getSurface(T); CHECK(rc(T) == 1, "(2) and it takes no counted reference");
    }
    int destroyedUncounted = 0;
    for (void* q : g_quarantine) if (g_ohUnref[g_ohOf[q]] != 1) destroyedUncounted++;
    CHECK(destroyedUncounted == 0 && g_quarantine.size() == 6 && !has(g_ev, "UAF"),
          "(2) the six layer shims are destroyed, each with its OH window unreferenced exactly once, none used after");

    // ---- (3) PR-B review B1: getNativeWindow (ANativeWindow_fromSurface) against Surface.release + detach ----
    {   // another thread releases the Java Surface and the session detaches the layer right after MonitorExit
        static JS s; static void* L;
        L = layer("L7"); void* oh = A(L)->oh; s = getSurface(L); g_javaObj = s.obj; g_ev.clear();
        g_atMonitorExit = [] { release(s); detach(L); };
        {
            sp<ANativeWindow> w = newg::getNativeWindow(nullptr, nullptr);
            CHECK(w.get() == reinterpret_cast<ANativeWindow*>(L) && !destroyed(L) && rc(L) == 1 && !has(g_ev, "UAF"),
                  "(3) B1: the window's reference is taken under mLock: release + detach at MonitorExit leave it to the caller");
            CHECK(g_ohUnref[oh] == 0, "(3) B1: its OH window is kept while the caller holds it");
        }
        CHECK(destroyed(L) && g_ohUnref[oh] == 1 && !has(g_ev, "UAF"), "(3) B1: the caller's release then destroys it, once");
        CHECK(g_locked == 0, "(3) B1: the monitor is left");
    }
    {   // the positive control: main's hunk reads the window after MonitorExit
        static JS s; static void* L;
        L = layer("L8"); s = getSurface(L); g_javaObj = s.obj; g_ev.clear();
        g_atMonitorExit = [] { release(s); detach(L); };
        sp<ANativeWindow> w = oldg::getNativeWindow(nullptr, nullptr);
        CHECK(has(g_ev, "UAF L8") && w.get() == nullptr, "(3) B1 control: main's getter reads the freed window after MonitorExit");
    }
    {   // no race: +1 for the caller, the Java Surface's reference untouched; a non-adapter handle goes to AOSP
        void* L = layer("L9"); JS s = getSurface(L); g_javaObj = s.obj; g_ev.clear();
        { sp<ANativeWindow> w = newg::getNativeWindow(nullptr, nullptr); CHECK(rc(L) == 3, "(3) B1: the caller's sp holds +1"); }
        CHECK(rc(L) == 2 && !has(g_ev, "aosp-getSurface"), "(3) B1: and gives it back; an adapter window never reaches getSurface");
        g_javaObj = 0;
        { sp<ANativeWindow> w = newg::getNativeWindow(nullptr, nullptr); CHECK(w.get() == nullptr && has(g_ev, "aosp-getSurface"),
              "(3) B1: a Surface without an adapter window takes AOSP's path"); }
        release(s); detach(L); CHECK(destroyed(L), "(3) B1: released and detached: destroyed");
    }
    printf("passed=%d failed=%d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
'''

FUNCS = ['oh_anw_destroy', 'oh_anw_try_release', 'oh_anw_is_ours', 'oh_anw_mark_layer', 'oh_anw_is_counted',
         'oh_anw_ref_counted', 'oh_anw_unref_counted', 'oh_anw_release']


def static_checks(root):
    fails = []

    def ok(c, what):
        if not c:
            fails.append(what)
    patch = (root / PATCH).read_text()
    hs_all = hunks(patch)
    sg = {}
    for ctx, body in hs_all:
        n = sg_name(body)
        if n is not None:
            ok(n not in sg, 'one R-ADP-099 hunk for %s' % n)
            sg[n] = body
    ok(sorted(sg) == sorted(SG_PINNED), 'the R-ADP-099 hunks are exactly %s (got %s)' % (sorted(SG_PINNED), sorted(sg)))
    for n, body in sg.items():
        ok(hashlib.sha256(body.encode()).hexdigest() == SG_PINNED.get(n), 'R-ADP-099 hunk %s byte-identical to its PR\'s' % n)
    hs = [(ctx, body) for ctx, body in hs_all if sg_name(body) is None]
    ok(len(hs) == len(PINNED), 'the patch has %d hunks (main 0f86f550: %d)' % (len(hs), len(PINNED)))
    for i, (ctx, body) in enumerate(hs[:len(PINNED)]):
        if i in GETTERS:
            ok(GETTERS[i] in ctx, 'hunk %d is the %s hunk' % (i, GETTERS[i]))
        if i == GETNW:
            ok('android_view_Surface_getNativeWindow' in ctx, 'hunk %d is the getNativeWindow hunk' % i)
        if i in CHANGED:
            continue
        if i in T25_PINNED:
            ok(hashlib.sha256(body.encode()).hexdigest() == T25_PINNED[i], 'hunk %d (%s) byte-identical to T25\'s' % (i, ctx.strip()[:40]))
            continue
        ok(hashlib.sha256(body.encode()).hexdigest() == PINNED[i], 'hunk %d (%s) byte-identical to main 0f86f550' % (i, ctx.strip()[:40]))
    for i, old in OLD.items():
        ok(hashlib.sha256(old.encode()).hexdigest() == PINNED[i], 'embedded OLD hunk %d = main 0f86f550' % i)
    bbq = (root / BBQ).read_text()
    gs = block(bbq, r'^jobject BBQ_nativeGetSurface\(')
    ok('oh_anw_ref_counted(' not in gs, 'BBQ_nativeGetSurface takes no second reference (the handed one is the new Surface\'s)')
    ok(re.search(r'if \(s == nullptr\) \{\s*oh_anw_unref_counted\(w\);', gs) is not None
       and gs.count('oh_anw_unref_counted(w);') == 2, 'BBQ_nativeGetSurface gives the reference back whenever no Surface is made')
    ok('CacheWindowLocked(q, w)' in gs and 'q->window = w' not in gs, 'BBQ_nativeGetSurface caches the window with the queue\'s own reference')
    scb = (root / SCB).read_text()
    for fn in ('void SC_release', 'bool oh_sc_free_if_ours'):
        inside, after = lock_scope(block(scb, r'^%s\(' % re.escape(fn)))
        ok('delete sc;' in inside and 'DetachReleasedLayer(' in after and 'DetachReleasedLayer(' not in inside,
           '%s: the SurfaceControl is deleted under g_liveLock, the detach after it (Part 4 review 3)' % fn.split()[-1])
    wrap = block((root / ANW).read_text(), r'^extern "C" struct ANativeWindow\* oh_anw_wrap\(')
    ok('new (&a->layerCounted)      std::atomic<bool>(false);' in wrap and 'new (&a->refCount) std::atomic<int32_t>(1);' in wrap
       and 'a->aosp.common.decRef = anw_base_decRef;' in wrap
       and re.search(r'a->magic = kAdapterAnwMagic;[^{}]*\n    anw_register\(a\);', wrap) is not None,
       'oh_anw_wrap: uncounted, one reference, decRef = anw_base_decRef, registered unconditionally once built (T150)')
    return 8 + len(PINNED) + len(OLD) + len(SG_PINNED), fails


def build(root):
    anw = (root / ANW).read_text()
    m = re.search(r'constexpr uint32_t kAdapterAnwMagic.*?(?=\n// Buffer wrapping helpers)', anw, re.S)
    if not m:
        raise SystemExit('AdapterAnw block not found')
    funcs = ''.join(block(anw, r'^(?:extern "C" )?\w+\*? ?%s\([^;\n]*\)\s*\{' % f) for f in FUNCS)
    pre = PRE.replace('@@META@@', m.group(0)).replace('@@FUNCS@@', funcs)
    new = hunks((root / PATCH).read_text())
    newh = {i: new[i][1] for i in list(GETTERS) + [GETNW]}
    code = getters(OLD, 'oldg', 'ohHookOld') + getters(newh, 'newg', 'ohHookAll') + getters(newh, 'nohook', 'ohHookOld')
    return pre + MAIN.replace('@@GETTERS@@', code)


def run(root, cxx):
    n_static, sfails = static_checks(root)
    for f in sfails:
        print('FAIL ' + f)
    if cxx is None:
        print('SKIP behaviour: no C++ compiler')
        return n_static - len(sfails), len(sfails), True
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / 't.cpp'
        src.write_text(build(root))
        r = subprocess.run([cxx, '-std=c++17', '-w', str(src), '-o', str(Path(td) / 't')], capture_output=True, text=True)
        if r.returncode != 0:
            print('BUILD FAILED\n' + r.stderr[-3000:])
            return n_static - len(sfails), len(sfails) + 1, False
        r = subprocess.run([str(Path(td) / 't')], capture_output=True, text=True, timeout=60)
    print(r.stdout.rstrip())
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    p, f = (int(m.group(1)), int(m.group(2))) if m else (0, 1)
    if r.returncode not in (0, 1):
        f += 1
        print('behaviour binary rc=%d' % r.returncode)
    return n_static - len(sfails) + p, len(sfails) + f, False


MUTATIONS = [
    ('BBQ getter: the same window keeps the handed reference', PATCH,
     '+        if (w != nullptr && reinterpret_cast<jlong>(w) == nativeObject) {', '+        if (false) {'),
    ('SC getter: the same window keeps the handed reference', PATCH,
     '+                if (reinterpret_cast<jlong>(w) == nativeObject) {', '+                if (false) {'),
    ('SC getter: patch-side release of the old window (the SurfaceTexture double release)', PATCH,
     '+                if (reinterpret_cast<jlong>(w) == nativeObject) {',
     '+                if (ohOwnsSurface(nativeObject) && reinterpret_cast<jlong>(w) != nativeObject) ohReleaseWindow(nativeObject);\n'
     '+                if (reinterpret_cast<jlong>(w) == nativeObject) {'),
    ('oh_anw_ref_counted refs every shim', ANW, """void oh_anw_ref_counted(void* window) {
    if (!oh_anw_is_counted(window)) return;""", """void oh_anw_ref_counted(void* window) {"""),
    ('oh_anw_mark_layer counts a SurfaceTexture window', ANW, """    if (oh_st_owns_window(aosp)) {
        ALOGE("oh_anw_mark_layer""", """    if (false) {
        ALOGE("oh_anw_mark_layer"""),
    ('OH window released at the detach (owner hook early)', ANW, """void oh_anw_unref_counted(void* window) {
    if (!oh_anw_is_counted(window)) return;""", """void oh_anw_unref_counted(void* window) {
    if (!oh_anw_is_counted(window)) return;
    OH_NativeWindow_NativeObjectUnreference(reinterpret_cast<AdapterAnw*>(window)->oh);"""),
    ('OH window never released', ANW, '        OH_NativeWindow_NativeObjectUnreference(a->oh);\n        a->oh = nullptr;\n', ''),
    ('Surface.release ignores a counted window', ANW, """    if (oh_anw_is_counted(aosp)) {
        oh_anw_unref_counted(aosp);
        return;
    }
""", ''),
    ('getSurface takes a second reference', BBQ, '    jobject s = env->NewObject(', '    oh_anw_ref_counted(w);\n    jobject s = env->NewObject('),
    ('getSurface keeps the reference when no Surface class', BBQ,
     '        oh_anw_unref_counted(w);   // no Surface holds it\n        return nullptr;', '        return nullptr;'),
    ('the queue caches a window without its own reference', BBQ, '        if (q != nullptr) replaced = CacheWindowLocked(q, w);', '        if (q != nullptr) q->window = w;'),
    ('the create hunk changed', PATCH, '+            if (w != nullptr) return reinterpret_cast<jlong>(w);',
     '+            if (w != nullptr) return reinterpret_cast<jlong>(w);   // x'),
    ('Part 4 review 3: SC_release deletes after the lock', SCB,
     '        sc->magic = 0;\n        delete sc;\n    }\n    SCB_LOGI(SCB_TAG ": release',
     '    }\n    sc->magic = 0;\n    delete sc;\n    SCB_LOGI(SCB_TAG ": release'),
    ('B1: getNativeWindow takes the reference after MonitorExit', PATCH,
     '+            if (ohOwnsSurface(nativeObject)) {\n+                ohWin = reinterpret_cast<ANativeWindow*>(nativeObject);\n+            }\n+            env->MonitorExit(lock);\n',
     '+            env->MonitorExit(lock);\n+            if (ohOwnsSurface(nativeObject)) {\n+                ohWin = reinterpret_cast<ANativeWindow*>(nativeObject);\n+            }\n'),
    ('a non-getter patch hunk changed', PATCH, '+    if (ohOwnsSurface(nativeObject)) return JNI_TRUE;', '+    if (ohOwnsSurface(nativeObject)) return JNI_TRUE; // x'),
]


def main():
    cxx = shutil.which('clang++') or shutil.which('g++')
    if '--require-cxx' in sys.argv and cxx is None:
        print('no C++ compiler (--require-cxx)')
        return 3
    passed, failed, skipped = run(ROOT, cxx)
    print('passed=%d failed=%d' % (passed, failed))
    rc = 1 if failed else 0
    if '--selftest-mutations' in sys.argv and not skipped:
        survived = 0
        for name, rel, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for f in (ANW, BBQ, PATCH, SCB):
                    (td / f).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / f, td / f)
                src = (td / rel).read_text()
                if src.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, src.count(a)))
                    survived += 1
                    continue
                (td / rel).write_text(src.replace(a, b))
                import io
                import contextlib
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    try:
                        _, f2, _ = run(td, cxx)
                    except SystemExit as e:
                        f2 = 1
                        print('setup: %s' % e)
                first = next((l for l in buf.getvalue().split('\n') if l.startswith('FAIL') or l.startswith('BUILD')), '')
            survived += 0 if f2 else 1
            print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + first[:110]) if f2 else ''))
        print('mutations: %d survived' % survived)
        rc = rc or (1 if survived else 0)
    return rc


if __name__ == '__main__':
    sys.exit(main())
