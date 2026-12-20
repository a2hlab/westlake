#!/usr/bin/env python3
"""Host test of the C1 / C1b fix (native-crash clusters, 2026-11-17): adapter BLASTBufferQueue and window handles
must never reach AOSP's android::Surface / BLASTBufferQueue bodies, and a SurfaceView child layer must never be handed
the activity window's AdapterAnw.

Part A, behaviour: the bridge code as it is in the tree -- surfacecontrol_bridge.cpp (OhSurfaceControl, SC_nativeCreate,
SC_nativeCopyFromSurfaceControl, oh_sc_attach_session, oh_sc_is_unbacked_child, ApplyTransaction),
blast_buffer_queue_bridge.cpp (OhBlastQueue, BBQ_nativeCreate / Update / GetSurface, RefuseChildLayer, oh_bbq_is_ours,
oh_bbq_get_window) and oh_anativewindow_bridge.cpp (oh_anw_from_surface_control) -- is cut out by function, compiled
as three translation units against mock JNI / hilog / OH entry points and linked, so the SurfaceControl -> session ->
window path is the real one.  Scenarios: a window's own SurfaceControl (attached by relayout, and its copy) gets the
session window; a SurfaceView child layer (parent, guessed session) gets none from getFromBlastBufferQueue, getSurface
or oh_anw_from_surface_control, said once per layer name; the degraded relayout path (no parent, attach unavailable)
keeps its window; a queue before update() and a foreign handle get none; a transaction's child-layer geometry is not
applied to the window's node, the window's own is (R-ADP-050).  B-4 phase 0: every layer's owner window comes from the
parent chain (bounds -> container -> BLAST built while the last-session guess points at another window all resolve to
the attached window), copies keep it, and owner resolution fails closed: a parentless unattached layer, its children,
and children of a foreign, look-alike or released parent are unresolved (-1); the BLAST layer kind is read from the
Builder flags under FX_SURFACE_MASK, including SurfaceView's real flag mixes (HIDDEN / OPAQUE / SECURE + BLAST) and
unknown kinds.
R-ADP-066 (a SurfaceControl freed while a Transaction still holds its geometry): the setters, merge, apply and
both free paths (SC_release, oh_sc_free_if_ours) are the real ones, and the test binary quarantines and poisons every
freed block ('%' bytes), so a read of a freed layer is a garbage session / name or a crash rather than luck.  A layer
released after a setter (Transaction.remove) is not dereferenced, its geometry is dropped and counted; a released
window copy whose layer lives on in another copy still applies (layer-keyed like AOSP); merge carries the entry and
merges per field; a hint that is live but another layer's, or a look-alike, is not used.  Pending entries are keyed by
the layer (identity): a REAL address reuse (the test allocator hands a freed SurfaceControl's block to the next one)
inside one transaction, through a setter and through merge, keeps both layers' geometry.  Conflicting values: the
last setter wins -- the merge source over the destination (same object or two copies of one layer), and the later of
two setters on two copies of one layer within a transaction (one RS write).  The RS mock also records every value it
receives (g_rsFull: session, x, y, w, h, alpha, visible) and the R-ADP-066 checks assert on them.  Apply clears the entries,
skips a layer with no session, takes SetPosition's size from the layer, and runs against a concurrent free on a second
thread (1000 layers x 30 rounds) without reading freed memory.
PR-B review B2 / B4 / B5 (Master HOST RETURN on 071536f4), through the real setters, apply, trigger and stamp: SurfaceView's
z call setRelativeLayer (registered "(JJJI)V") -- the container relative to its owner window (under ViewRootImpl's
bounds layer, or the window itself) is the layer's z at creation, before the surface exists and on later changes; the
BLAST layer relative to its own container keeps nothing; relative to another window, a released layer, a sibling
layer or a look-alike is refused and said; a window's own is SceneBoard's.  setMatrix (registered "(JJFFFF)V"): the
layer node is the container's crop (the buffer size, setFixedSize) times the scale, through a resize, a merge and a
replay; a skew is refused; the buffer keeps its size.  The child layers' state is kept before the stamp and replayed
at it: a container z, place, size, alpha and the layer's own hide applied during the attach all land; a transaction
after the stamp that reaches the session first wins over the (older) replay, which is dropped whole.  The session's
setLayerState is modelled in the fake (seeded by the attach, versioned, only changed values recorded); its mask bits
must equal the session client's (static).  C478 (identity races, real address reuse in the test allocator): the BLAST
layer released during the attach and its address reused by another window's layer -- the stamp is bound to the
identity the update started with, refused, and the surface detached; released after the stamp and the address
reused by another window's stamped layer -- the queue's buffer size goes to no layer surface (oh_sc_layer_alias_for).
WESTLAKE-DAILY-20261121 card B3 (westlake 6b80c26): a SurfaceView with 0x0 container and BLAST sizes, given only a
setPosition sends no bounds -- unstamped, nothing reaches the window's node (R-ADP-050); stamped, its layer state
carries no rect (LayerStateLocked takes a container place only when it is not empty) and no bounds are sent.
Part B, the patch audit: every AOSP 17 android_view_Surface.cpp native that takes a Surface / SurfaceControl /
BLASTBufferQueue handle (list below, from frameworks/base core/jni/android_view_Surface.cpp at android-17.0.0_r1) is
guarded in src/aosp_patches/.../android_view_Surface.cpp.patch before its first android:: cast (R-ADP-099 retired the
"layout-safe" class: static_cast<ANativeWindow*>(Surface*) adds RefBase's size, see GUARDED below).
Part C: the adapter's perform(NATIVE_WINDOW_LOCK / UNLOCK_AND_POST) delegates to the CPU lock (oh_cpu::lock / unlockAndPost,
oh_window_owner.cpp, T25 -- it used to answer -ENOSYS, and before that 0 with no buffer), and a LOCK zeroes the out-buffer
before anything else, so a refused lock never hands back stale memory.  The lock itself: host_anw_cpu_lock_test.py.

--selftest-mutations applies source mutations; each must fail a check.  Needs clang++ or g++ (Part A skips with a SKIP
line otherwise; --require-cxx makes that exit 3).  The patched natives themselves are compiled in the libandroid_runtime
build, not here (they need the AOSP tree).
Run: python3 tool/tests/host_surface_blast_test.py [--selftest-mutations] [--require-cxx]
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JNI = 'src/framework/app-bridge/surface/jni/'
SC_SRC, BBQ_SRC, ANW_SRC = JNI + 'surfacecontrol_bridge.cpp', JNI + 'blast_buffer_queue_bridge.cpp', JNI + 'oh_anativewindow_bridge.cpp'
PATCH = 'src/aosp_patches/frameworks/base/core/jni/android_view_Surface.cpp.patch'
SESSION_H = 'src/framework/app-bridge/window/jni/oh_scene_session_client.h'
# the setLayerState mask bits: surfacecontrol_bridge.cpp's constants must be the session client's (static check)
LAYER_BITS = ['kLayerRect', 'kLayerContainerAlpha', 'kLayerContainerVisible', 'kLayerSubLayer', 'kLayerAlpha', 'kLayerVisible']


def block(text, start):
    """The text from regex `start` to the brace that closes the first { after it (and a following ';')."""
    m = re.search(start, text, re.M)
    if not m:
        raise SystemExit('not found in source: %s' % start)
    i = text.index('{', m.end() - 1 if text[m.end() - 1] == '{' else m.end())
    depth = 0
    for j in range(i, len(text)):
        depth += {'{': 1, '}': -1}.get(text[j], 0)
        if depth == 0:
            end = j + 1
            if text[end:end + 1] == ';':
                end += 1
            return text[m.start():end] + '\n'
    raise SystemExit('unbalanced: %s' % start)


def line(text, pat):
    m = re.search(pat, text, re.M)
    if not m:
        raise SystemExit('not found in source: %s' % pat)
    return m.group(0) + '\n'


COMMON = r'''
#include <atomic>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>
typedef void* jobject; typedef jobject jclass; typedef const char* jstring; typedef void* jmethodID;
typedef long long jlong; typedef int jint; typedef float jfloat; typedef unsigned char jboolean;
#define JNI_TRUE 1
#define JNI_FALSE 0
struct FakeSurface { jlong nativeObject; };
struct JNIEnv {
    const char* GetStringUTFChars(jstring s, void*) { return s; }
    void ReleaseStringUTFChars(jstring, const char*) {}
    void DeleteGlobalRef(jobject) {}
    jobject NewGlobalRef(jobject o) { return o; }
    jobject NewObject(jclass, jmethodID, jlong p) { return new FakeSurface{p}; }   // a Java Surface(long)
};
extern "C" void test_log(const char* lvl, const char* fmt, ...);
#define LOGI(...) test_log("I", __VA_ARGS__)
#define LOGW(...) test_log("W", __VA_ARGS__)
#define LOGE(...) test_log("E", __VA_ARGS__)
#define LOGD(...) test_log("D", __VA_ARGS__)
'''


def sources(sc, bbq, anw):
    sc_tu = COMMON + r'''
#define SCB_TAG "OH_SCBridge"
#define SCB_LOGI(...) LOGI(__VA_ARGS__)
#define SCB_LOGW(...) LOGW(__VA_ARGS__)
#define SCB_LOGE(...) LOGE(__VA_ARGS__)
extern "C" void oh_rs_set_layer_bounds(int32_t sessionId, float x, float y, float w, float h);
extern "C" void oh_rs_set_layer_alpha(int32_t sessionId, float alpha);
extern "C" void oh_rs_set_layer_visible(int32_t sessionId, int32_t visible);
extern "C" void oh_rs_flush_transaction();
extern "C" int32_t oh_wm_get_last_session();
extern "C" void oh_wm_detach_layer_surface_async(int32_t alias);
extern "C" int32_t oh_wm_attach_layer_surface(int32_t owner, const char* name, int32_t w, int32_t h, int32_t subLayer);
extern "C" int32_t oh_wm_set_layer_state(int32_t alias, uint64_t version, uint32_t mask, float x, float y, float w,
                                         float h, float containerAlpha, int32_t containerVisible, int32_t subLayer,
                                         float alpha, int32_t visible);
namespace oh_adapter {
namespace {
''' + line(sc, r'^constexpr uint32_t kScMagic.*$') + block(sc, r'^struct OhSurfaceControl \{') \
        + line(sc, r'^constexpr int32_t kFxSurfaceMask.*$') + line(sc, r'^constexpr int32_t kFxSurfaceEffect.*$') \
        + line(sc, r'^constexpr int32_t kFxSurfaceBlast.*$') + line(sc, r'^constexpr int32_t kFxSurfaceContainer.*$') \
        + line(sc, r'^enum LayerKind : uint8_t .*$') + block(sc, r'^LayerKind KindOf\(') \
        + block(sc, r'^bool IsUnbackedChild\(') + line(sc, r'^std::atomic<uint64_t> g_nextIdentity.*$') \
        + line(sc, r'^std::mutex g_liveLock;.*$') + line(sc, r'^std::unordered_set<OhSurfaceControl\*> g_live;.*$') \
        + line(sc, r'^struct OhTransaction;$') + line(sc, r'^std::unordered_set<OhTransaction\*> g_liveTx;$') \
        + block(sc, r'^struct LayerPlace \{') + line(sc, r'^std::unordered_map<uint64_t, LayerPlace> g_layerPlace;$') \
        + line(sc, r'^uint64_t g_layerVersion = 0;.*$') \
        + block(sc, r'^void ForgetLayerPlaceLocked\(') \
        + block(sc, r'^OhSurfaceControl\* LiveScLocked\(') \
        + block(sc, r'^int32_t LastLayerCopyLocked\(') + block(sc, r'^void DetachReleasedLayer\(') \
        + line(sc, r'^std::atomic<uint32_t> g_adaptedCalls.*$') \
        + block(sc, r'^OhSurfaceControl\* AsSc\(') + block(sc, r'^void NoteAdaptedCall\(') \
        + block(sc, r'^jlong SC_nativeCreate\(') + block(sc, r'^jlong SC_nativeCopyFromSurfaceControl\(') \
        + block(sc, r'^void SC_release\(') \
        + block(sc, r'^struct PendingGeometry \{') + block(sc, r'^struct OhTransaction \{') \
        + line(sc, r'^constexpr uint32_t kTxMagic.*$') + block(sc, r'^PendingGeometry& PendingFor\(') \
        + block(sc, r'^OhTransaction\* AsTx\(') + block(sc, r'^OhTransaction\* NewTransaction\(') \
        + block(sc, r'^void SC_nativeMergeTransaction\(') + block(sc, r'^void SC_nativeSetPosition\(') \
        + block(sc, r'^void SC_nativeSetWindowCrop\(') \
        + block(sc, r'^void SC_nativeSetAlpha\(') + block(sc, r'^void SC_nativeSetFlags\(') \
        + block(sc, r'^void SC_nativeSetLayer\(') + block(sc, r'^void SC_nativeSetRelativeLayer\(') \
        + block(sc, r'^void SC_nativeSetMatrix\(') + block(sc, r'^void SC_nativeReparent\(') \
        + block(sc, r'^void SC_nativeSetDestinationFrame\(') \
        + ''.join(line(sc, r'^constexpr uint32_t %s = .*$' % k) for k in LAYER_BITS) \
        + block(sc, r'^struct LayerStateUpdate \{') + block(sc, r'^void KeepLayerStateLocked\(') \
        + block(sc, r'^OhSurfaceControl\* FindLiveByIdentityLocked\(') \
        + block(sc, r'^const OhSurfaceControl\* StampedChildLocked\(') \
        + block(sc, r'^void CollectStampedDescendantsLocked\(') \
        + block(sc, r'^LayerStateUpdate LayerStateLocked\(') \
        + block(sc, r'^void SendLayerState\(') \
        + block(sc, r'^void SC_nativeSetDefaultBufferSize\(') \
        + block(sc, r'^void ApplyTransaction\(') + r'''
}  // namespace
}  // namespace oh_adapter
using namespace oh_adapter;
''' + block(sc, r'^bool oh_sc_free_if_ours\(') + block(sc, r'^extern "C" int oh_tx_is_ours\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int oh_tx_apply\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?long long oh_tx_new\(') \
        + block(sc, r'^extern "C" int32_t oh_sc_session_id\(') + block(sc, r'^extern "C" int oh_sc_attach_session\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int oh_sc_is_unbacked_child\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int32_t oh_sc_owner_window\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int oh_sc_is_layer_blast\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int oh_sc_attach_layer\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int32_t oh_sc_layer_alias\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int32_t oh_sc_layer_alias_for\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?uint64_t oh_sc_identity\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int32_t oh_sc_layer_sublayer\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int oh_sc_window_target\(') \
        + block(sc, r'^(extern "C" __attribute__\(\(visibility\("default"\)\)\)\n)?int oh_sc_ensure_standalone_blast\(') \
        + block(sc, r'^extern "C" int oh_sc_is_ours\(') + r'''
extern "C" long long test_sc_create(const char* name, long long parent) {
    JNIEnv env; return SC_nativeCreate(&env, nullptr, nullptr, name, 100, 100, 1, 0, parent, nullptr);
}
extern "C" long long test_sc_create_flags(const char* name, long long parent, int flags) {
    JNIEnv env; return SC_nativeCreate(&env, nullptr, nullptr, name, 100, 100, 1, flags, parent, nullptr);
}
extern "C" long long test_sc_create_sized(const char* name, long long parent, int flags, int w, int h) {
    JNIEnv env; return SC_nativeCreate(&env, nullptr, nullptr, name, w, h, 1, flags, parent, nullptr);
}
extern "C" void test_sc_release(long long h) { SC_release(h); }
// A look-alike: a real OhSurfaceControl with the magic, kind and a resolved owner, but never in g_live (a foreign
// or stale object that happens to look valid).  Every export and the parent read must ignore it.
extern "C" long long test_sc_lookalike(int kind, int owner) {
    auto* sc = new OhSurfaceControl();
    sc->magic = kScMagic; sc->layerKind = (uint8_t)kind; sc->ownerWindow = owner; sc->ownerResolved = true;
    sc->sessionId = owner; sc->sessionAttached = true;
    return reinterpret_cast<long long>(sc);
}
extern "C" long long test_sc_copy(long long h) { JNIEnv env; return SC_nativeCopyFromSurfaceControl(&env, nullptr, h); }
extern "C" void test_tx_crop(long long tx, long long sc, int w) { SC_nativeSetWindowCrop(nullptr, nullptr, tx, sc, 0, 0, w, 10); }
extern "C" void test_tx_hide(long long tx, long long sc) { SC_nativeSetFlags(nullptr, nullptr, tx, sc, 0x01, 0x01); }
extern "C" void test_tx_alpha(long long tx, long long sc) { SC_nativeSetAlpha(nullptr, nullptr, tx, sc, 0.5f); }
extern "C" void test_tx_merge(long long tx, long long other) { SC_nativeMergeTransaction(nullptr, nullptr, tx, other); }
extern "C" void test_tx_alpha_v(long long tx, long long sc, float a) { SC_nativeSetAlpha(nullptr, nullptr, tx, sc, a); }
extern "C" void test_tx_crop_at(long long tx, long long sc, int l, int t, int r, int b) { SC_nativeSetWindowCrop(nullptr, nullptr, tx, sc, l, t, r, b); }
extern "C" void test_tx_pos(long long tx, long long sc) { SC_nativeSetPosition(nullptr, nullptr, tx, sc, 5.0f, 6.0f); }
extern "C" void test_tx_layer(long long tx, long long sc, int z) { SC_nativeSetLayer(nullptr, nullptr, tx, sc, z); }
extern "C" void test_tx_relative(long long tx, long long sc, long long rel, int z) { SC_nativeSetRelativeLayer(nullptr, nullptr, tx, sc, rel, z); }
extern "C" void test_tx_matrix(long long tx, long long sc, float dsdx, float dtdx, float dtdy, float dsdy) {
    SC_nativeSetMatrix(nullptr, nullptr, tx, sc, dsdx, dtdx, dtdy, dsdy); }
extern "C" void test_tx_reparent(long long tx, long long sc, long long newParent) {
    SC_nativeReparent(nullptr, nullptr, tx, sc, newParent); }
extern "C" void test_sc_set_default_buf_size(long long sc, int w, int h) {
    SC_nativeSetDefaultBufferSize(nullptr, nullptr, sc, w, h); }
extern "C" unsigned long test_tx_pending(long long tx) { return reinterpret_cast<OhTransaction*>(tx)->pending.size(); }
extern "C" unsigned long test_sc_size() { return sizeof(OhSurfaceControl); }
// An entry for layer `identity` whose hint is `sc`: a freed layer's entry whose hint address another object now
// occupies (a live layer of another identity, or a look-alike).
extern "C" void test_tx_stale_entry(long long tx, long long sc, unsigned long long identity) {
    auto& g = reinterpret_cast<OhTransaction*>(tx)->pending[identity];
    g = PendingGeometry{}; g.hint = reinterpret_cast<OhSurfaceControl*>(sc); g.hasRect = true; g.w = 77; g.h = 10;
}
extern "C" void test_tx_apply(long long* scs, int n) {
    long long tx = oh_tx_new();
    for (int i = 0; i < n; ++i) { test_tx_crop(tx, scs[i], 10 * (i + 1)); test_tx_hide(tx, scs[i]); }
    oh_tx_apply(tx);
}
'''
    bbq_tu = COMMON + r'''
#define BBQ_TAG "OH_BBQBridge"
#define BBQ_TRACE(...) ((void)0)
extern "C" void test_note_geometry(int32_t target, int32_t w, int32_t h);
struct OhSceneSessionClient {
    static OhSceneSessionClient& getInstance() { static OhSceneSessionClient c; return c; }
    void setProducerBufferGeometry(int32_t s, int32_t w, int32_t h) { test_note_geometry(s, w, h); }
};
''' + ''.join(l + '\n' for l in re.findall(r'^extern "C" .*// (?:surfacecontrol_bridge|oh_anativewindow_bridge|oh_scene_session_client)\.cpp$', bbq, re.M)) + r'''
namespace oh_adapter {
namespace {
''' + line(bbq, r'^constexpr uint32_t kBbqMagic.*$') + block(bbq, r'^struct OhBlastQueue \{') \
        + line(bbq, r'^std::mutex g_lock;.*$') + line(bbq, r'^std::unordered_set<OhBlastQueue\*> g_live;.*$') \
        + line(bbq, r'^std::unordered_set<std::string> g_noWindowNoted;.*$') \
        + line(bbq, r'^jclass    g_surfaceClass.*$') + line(bbq, r'^jmethodID g_surfaceCtor.*$') \
        + line(bbq, r'^std::atomic<uint32_t> g_adaptedCalls.*$') \
        + block(bbq, r'^void NoteAdaptedCall\(') + block(bbq, r'^OhBlastQueue\* AsQueueLocked\(') \
        + block(bbq, r'^void\* CacheWindowLocked\([^;]*\)\n\{') \
        + block(bbq, r'^bool RefuseChildLayer\(') + block(bbq, r'^jlong BBQ_nativeCreate\(') \
        + block(bbq, r'^void BBQ_nativeUpdate\(') + block(bbq, r'^jobject BBQ_nativeGetSurface\(') + r'''
}  // namespace
}  // namespace oh_adapter
''' + block(bbq, r'^int oh_bbq_is_ours\(').replace('int oh_bbq_is_ours(', 'extern "C" int oh_bbq_is_ours(', 1) \
        + block(bbq, r'^void\* oh_bbq_get_window\(').replace('void* oh_bbq_get_window(', 'extern "C" void* oh_bbq_get_window(', 1) + r'''
extern "C" long long test_bbq_create(const char* name) { JNIEnv env; return oh_adapter::BBQ_nativeCreate(&env, nullptr, name, JNI_TRUE); }
extern "C" void test_bbq_update(long long q, long long sc) { JNIEnv env; oh_adapter::BBQ_nativeUpdate(&env, nullptr, q, sc, 100, 100, 1); }
extern "C" long long test_surface_handle(void* o) { return o ? reinterpret_cast<FakeSurface*>(o)->nativeObject : -1; }
// SF1: whether this thread can take g_lock (0) or it is held (1) -- the unref fake asks
extern "C" int test_bbq_lock_held() {
    if (oh_adapter::g_lock.try_lock()) { oh_adapter::g_lock.unlock(); return 0; }
    return 1;
}
extern "C" void* test_bbq_get_surface(long long q) {
    JNIEnv env;
    oh_adapter::g_surfaceClass = reinterpret_cast<jclass>(1); oh_adapter::g_surfaceCtor = reinterpret_cast<jmethodID>(1);
    return oh_adapter::BBQ_nativeGetSurface(&env, nullptr, q, JNI_TRUE);
}
'''
    anw_tu = COMMON + r'''
#define ALOGI(...) LOGI(__VA_ARGS__)
#define ALOGW(...) LOGW(__VA_ARGS__)
#define ALOGE(...) LOGE(__VA_ARGS__)
''' + ''.join(l + '\n' for l in re.findall(r'^extern "C" (?:int32_t|int|void\*) +oh_(?:sc_session_id|sc_is_unbacked_child|sc_layer_alias|sc_window_target|sc_ensure_standalone_blast|wm_get_native_window)\(.*$', anw, re.M)) \
        + block(anw, r'^extern "C" void\* oh_anw_from_surface_control\(')
    return sc_tu, bbq_tu, anw_tu


MAIN = r'''
#include <algorithm>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <new>
#include <atomic>
#include <mutex>
#include <string>
#include <thread>
#include <map>
#include <vector>
#ifdef __APPLE__
#include <malloc/malloc.h>
static size_t usable(void* p) { return malloc_size(p); }
#else
#include <malloc.h>
static size_t usable(void* p) { return malloc_usable_size(p); }
#endif
// Freed blocks are poisoned with '%' and never reused (R-ADP-066): reading a freed OhSurfaceControl gives session
// 0x25252525 and a garbage name instead of the old values, so a use after free shows up as a wrong RS call, a '%%%%'
// log line or a crash -- never as a silent pass.  Plain malloc underneath, so a block from or to the C++ runtime's
// own operator new / delete stays compatible.
// Real address reuse, on demand: test_reuse_arm(p, n) keeps the block p when it is freed (poisoned, as any), and
// after test_reuse_next() the next allocation of exactly n bytes gets that same block back.  Single-threaded use only.
static void* g_reuseArmed = nullptr;
static void* g_reuseStash = nullptr;
static size_t g_reuseSize = 0;
static bool g_reuseNext = false;
extern "C" void test_reuse_arm(void* p, size_t n) { g_reuseArmed = p; g_reuseSize = n; g_reuseStash = nullptr; }
extern "C" void test_reuse_next() { g_reuseNext = true; }
void* operator new(size_t n) {
    if (g_reuseNext && g_reuseStash != nullptr && n == g_reuseSize) {
        void* p = g_reuseStash; g_reuseStash = nullptr; g_reuseArmed = nullptr; g_reuseNext = false; return p;
    }
    void* p = malloc(n ? n : 1); if (!p) throw std::bad_alloc(); return p;
}
void* operator new[](size_t n) { return operator new(n); }
void* operator new(size_t n, const std::nothrow_t&) noexcept { return malloc(n ? n : 1); }
void* operator new[](size_t n, const std::nothrow_t&) noexcept { return malloc(n ? n : 1); }
void operator delete(void* p) noexcept {
    if (!p) return;
    memset(p, 0x25, usable(p));
    if (p == g_reuseArmed && g_reuseStash == nullptr) g_reuseStash = p;
}
void operator delete[](void* p) noexcept { operator delete(p); }
void operator delete(void* p, size_t) noexcept { operator delete(p); }
void operator delete[](void* p, size_t) noexcept { operator delete(p); }
void operator delete(void* p, const std::nothrow_t&) noexcept { operator delete(p); }
void operator delete[](void* p, const std::nothrow_t&) noexcept { operator delete(p); }
std::vector<std::string> g_log;
std::vector<std::string> g_rs;
int g_lastSession = 7;
static std::mutex g_testLock;          // logs and RS calls can come from two threads (the concurrency check)
static std::atomic<bool> g_quiet { false };
extern "C" void test_log(const char* lvl, const char* fmt, ...) {
    if (g_quiet) return;
    std::lock_guard<std::mutex> lk(g_testLock);
    std::string f(fmt); size_t p;
    while ((p = f.find("%{public}")) != std::string::npos) f.erase(p + 1, 8);
    char buf[1024]; va_list ap; va_start(ap, fmt); vsnprintf(buf, sizeof buf, f.c_str(), ap); va_end(ap);
    g_log.push_back(std::string(lvl) + " " + buf);
}
// g_rs: the short form most checks use; g_rsFull: every value received, two decimals.
std::vector<std::string> g_rsFull;
static void rs_full(const char* fmt, ...) {
    char buf[256]; va_list ap; va_start(ap, fmt); vsnprintf(buf, sizeof buf, fmt, ap); va_end(ap);
    g_rsFull.push_back(buf);
}
extern "C" void oh_rs_set_layer_bounds(int32_t s, float x, float y, float w, float h) {
    std::lock_guard<std::mutex> lk(g_testLock);
    g_rs.push_back("bounds " + std::to_string(s) + " w=" + std::to_string((int)w));
    rs_full("bounds s=%d x=%.2f y=%.2f w=%.2f h=%.2f", s, x, y, w, h);
}
extern "C" void oh_rs_set_layer_alpha(int32_t s, float a) {
    std::lock_guard<std::mutex> lk(g_testLock);
    g_rs.push_back("alpha " + std::to_string(s));
    rs_full("alpha s=%d a=%.2f", s, a);
}
extern "C" void oh_rs_set_layer_visible(int32_t s, int32_t v) {
    std::lock_guard<std::mutex> lk(g_testLock);
    g_rs.push_back("visible " + std::to_string(s) + "=" + std::to_string(v));
    rs_full("visible s=%d v=%d", s, v);
}
extern "C" void oh_rs_flush_transaction() { std::lock_guard<std::mutex> lk(g_testLock); g_rs.push_back("flush"); }
extern "C" int32_t oh_wm_get_last_session() { return g_lastSession; }
static char g_windows[100];
extern "C" void* oh_wm_get_native_window(int32_t s) { return (s > 0 && s < 100) ? &g_windows[s] : nullptr; }
extern "C" uint64_t oh_anw_last_frame_id(const void*) { return 0; }
// B-4 Part 5: session windows are never counted (host_anw_lifetime_test covers the counted ones); the fakes
// record every give-back of a window and whether it ran under the BBQ g_lock (SF1: never)
extern "C" int test_bbq_lock_held();
std::vector<void*> g_unrefs;
int g_unrefUnderLock = 0;
extern "C" void oh_anw_ref_counted(void*) {}
extern "C" void oh_anw_unref_counted(void* w) {
    if (w == nullptr) return;
    g_unrefs.push_back(w);
    if (test_bbq_lock_held()) ++g_unrefUnderLock;
}
extern "C" int oh_tx_apply(long long);
extern "C" long long oh_tx_new();
bool oh_sc_free_if_ours(void* ptr);
extern "C" void test_tx_crop(long long, long long, int);
extern "C" void test_tx_hide(long long, long long);
extern "C" void test_tx_alpha(long long, long long);
extern "C" void test_tx_merge(long long, long long);
extern "C" void test_tx_stale_entry(long long, long long, unsigned long long);
extern "C" void test_tx_pos(long long, long long);
extern "C" void test_tx_alpha_v(long long, long long, float);
extern "C" void test_tx_crop_at(long long, long long, int, int, int, int);
extern "C" void test_tx_reparent(long long, long long, long long);
extern "C" void test_sc_set_default_buf_size(long long, int, int);
extern "C" unsigned long test_sc_size();
static bool rs_has(const char* r) { for (auto& x : g_rs) if (x == r) return true; return false; }
static bool rsf(const char* r) { for (auto& x : g_rsFull) if (x == r) return true; return false; }
static void rs_clear() { g_rs.clear(); g_rsFull.clear(); }
static bool rs_only_session(int s) {
    std::string b = " " + std::to_string(s);
    for (auto& x : g_rs) if (x != "flush" && x.find(b + " ") == std::string::npos && x.find(b + "=") == std::string::npos
                              && x.compare(x.size() - b.size(), b.size(), b) != 0) return false;
    return true;
}
extern "C" long long test_sc_create(const char*, long long);
extern "C" long long test_sc_copy(long long);
extern "C" int oh_sc_attach_session(long long, int32_t);
extern "C" int oh_sc_is_unbacked_child(long long);
extern "C" long long test_sc_create_flags(const char*, long long, int);
extern "C" long long test_sc_create_sized(const char*, long long, int, int, int);
extern "C" void test_sc_release(long long);
extern "C" long long test_sc_lookalike(int, int);
extern "C" int32_t oh_sc_owner_window(long long);
extern "C" int oh_sc_is_layer_blast(long long);
extern "C" int oh_sc_attach_layer(long long, uint64_t, int32_t);
extern "C" uint64_t oh_sc_identity(long long);
extern "C" int32_t oh_sc_layer_alias(long long);
extern "C" void test_tx_alpha_v(long long, long long, float);
extern "C" void test_tx_crop_at(long long, long long, int, int, int, int);
extern "C" void test_tx_reparent(long long, long long, long long);
extern "C" void test_sc_set_default_buf_size(long long, int, int);
std::vector<int32_t> g_detached;   // B-4 Part 4: oh_wm_detach_layer_surface_async calls
// B-4 Part 3: the trigger's attach (its answer set by the test: an alias, or -1 = refused, e.g. the D-4 switch off)
struct AttachCall { int32_t owner; std::string name; int32_t w, h, subLayer; };
std::vector<AttachCall> g_attaches;
int32_t g_attachAnswer = -1;
long long g_stampDuringAttach = 0;   // another queue stamps this layer with alias 99 while our attach runs
int g_attachUnderLock = 0;          // review NIT 8: the trigger holds no BBQ lock across the attach
extern "C" int oh_sc_attach_layer(long long, uint64_t, int32_t);
extern "C" uint64_t oh_sc_identity(long long);
extern "C" int test_bbq_lock_held();
// The session client's layer state (setLayerState), modelled: seeded by the attach, versioned (an update not newer
// than the last applied is dropped whole and counted), only changed values recorded -- the rect as "bounds s=..." in
// g_rs / g_rsFull, the container factors in g_container, the z in g_sublayers, the layer's own alpha / visibility as
// the RS lines oh_rs_set_layer_alpha / _visible record.
// @@LAYER_BITS (run() replaces this block with the session client's kLayer* lines)
constexpr uint32_t kLayerRect = 1u << 0; constexpr uint32_t kLayerContainerAlpha = 1u << 1;
constexpr uint32_t kLayerContainerVisible = 1u << 2; constexpr uint32_t kLayerSubLayer = 1u << 3;
constexpr uint32_t kLayerAlpha = 1u << 4; constexpr uint32_t kLayerVisible = 1u << 5;
// LAYER_BITS@@
struct FakeLayer { uint64_t version = 0; bool hasRect = false; float x = 0, y = 0, w = 0, h = 0; bool hasZ = false; int32_t z = 0;
                   float cAlpha = 1, alpha = 1; bool cVisible = true, visible = true; };
std::map<int32_t, FakeLayer> g_layers;
void (*g_duringAttach)() = nullptr;      // review B4: runs inside the attach (the trigger has read the z already)
void (*g_beforeLayerState)() = nullptr;  // review B4: runs once, before the next layer-state update is applied
std::vector<std::vector<uint64_t>> g_layerStates;   // every call: alias, version, mask
int g_staleStates = 0;
std::vector<std::pair<int32_t, int32_t>> g_sublayers;   // a layer surface's z changes (alias, z)
std::vector<std::string> g_container;   // the container factor changes (Part 4 review): "alpha <alias> <a>" / "visible <alias> <v>"
extern "C" int32_t oh_wm_attach_layer_surface(int32_t owner, const char* name, int32_t w, int32_t h, int32_t subLayer) {
    g_attaches.push_back({owner, name ? name : "", w, h, subLayer});
    if (g_attachAnswer > 0) {
        FakeLayer& l = g_layers[g_attachAnswer];
        l = FakeLayer{}; l.hasRect = true; l.w = (float)w; l.h = (float)h; l.hasZ = true; l.z = subLayer;
    }
    if (g_duringAttach) { auto f = g_duringAttach; g_duringAttach = nullptr; f(); }
    if (test_bbq_lock_held()) ++g_attachUnderLock;
    if (g_stampDuringAttach != 0) { oh_sc_attach_layer(g_stampDuringAttach, oh_sc_identity(g_stampDuringAttach), 99); g_stampDuringAttach = 0; }
    return g_attachAnswer;
}
std::vector<std::vector<int32_t>> g_geometry;   // setProducerBufferGeometry (target, w, h)
extern "C" void test_note_geometry(int32_t s, int32_t w, int32_t h) { g_geometry.push_back({s, w, h}); }
extern "C" void test_tx_layer(long long, long long, int);
extern "C" void test_tx_relative(long long, long long, long long, int);
extern "C" void test_tx_matrix(long long, long long, float, float, float, float);
extern "C" int32_t oh_sc_layer_sublayer(long long);
extern "C" unsigned long test_tx_pending(long long);
extern "C" int32_t oh_wm_set_layer_state(int32_t a, uint64_t version, uint32_t mask, float x, float y, float w, float h,
                                         float cAlpha, int32_t cVisible, int32_t z, float alpha, int32_t visible) {
    if (g_beforeLayerState) { auto f = g_beforeLayerState; g_beforeLayerState = nullptr; f(); }
    g_layerStates.push_back({(uint64_t)a, version, mask});
    FakeLayer& l = g_layers[a];
    if (version <= l.version) { ++g_staleStates; return 1; }
    l.version = version;
    if ((mask & kLayerRect) && !(l.hasRect && l.x == x && l.y == y && l.w == w && l.h == h)) {
        l.hasRect = true; l.x = x; l.y = y; l.w = w; l.h = h;
        oh_rs_set_layer_bounds(a, x, y, w, h);   // the RS record of a layer node's bounds + frame
    }
    if ((mask & kLayerContainerAlpha) && l.cAlpha != cAlpha) {
        l.cAlpha = cAlpha; char b[64]; snprintf(b, sizeof b, "alpha %d %.2f", a, cAlpha); g_container.push_back(b); }
    if ((mask & kLayerContainerVisible) && l.cVisible != (cVisible != 0)) {
        l.cVisible = cVisible != 0; g_container.push_back("visible " + std::to_string(a) + " " + std::to_string(cVisible)); }
    if ((mask & kLayerSubLayer) && !(l.hasZ && l.z == z)) { l.hasZ = true; l.z = z; g_sublayers.push_back({a, z}); }
    if ((mask & kLayerAlpha) && l.alpha != alpha) { l.alpha = alpha; oh_rs_set_layer_alpha(a, alpha); }
    if ((mask & kLayerVisible) && l.visible != (visible != 0)) { l.visible = visible != 0; oh_rs_set_layer_visible(a, visible); }
    return 0;
}
extern "C" int oh_sc_window_target(long long, int32_t*, int32_t*);
extern "C" void oh_wm_detach_layer_surface_async(int32_t alias) { g_detached.push_back(alias); }
static bool rsFullHas(const std::string& s) { for (auto& x : g_rsFull) if (x == s) return true; return false; }
static int rsFullCount(const std::string& prefix) { int n = 0; for (auto& x : g_rsFull) if (x.rfind(prefix, 0) == 0) n++; return n; }
extern "C" void test_tx_apply(long long*, int);
extern "C" long long test_bbq_create(const char*);
extern "C" void test_bbq_update(long long, long long);
extern "C" void* test_bbq_get_surface(long long);
extern "C" long long test_surface_handle(void*);
extern "C" int oh_bbq_is_ours(long long);
extern "C" void* oh_bbq_get_window(long long);
extern "C" void* oh_anw_from_surface_control(long long);
static int fails = 0, passes = 0;
static void check(const char* name, bool ok) { if (ok) ++passes; else { ++fails; printf("FAIL %s\n", name); } }
static int count_log(const char* needle) { int n = 0; for (auto& l : g_log) if (l.find(needle) != std::string::npos) ++n; return n; }
int main() {
    void* W7 = oh_wm_get_native_window(7);
    // window SurfaceControl, as WindowSessionAdapter.relayout builds it: no parent, session attached; ViewRootImpl copies it
    g_lastSession = 3;   // the guess would be wrong: attach must decide
    long long win = test_sc_create("VRI[Main]", 0);
    oh_sc_attach_session(win, 7);
    long long winCopy = test_sc_copy(win);
    long long q1 = test_bbq_create("VRI[Main]");
    test_bbq_update(q1, winCopy);
    check("window queue: oh_bbq_is_ours", oh_bbq_is_ours(q1) == 1);
    check("window queue (copied SC): getFromBlastBufferQueue -> session window", oh_bbq_get_window(q1) == W7);
    check("window queue: getSurface -> Surface over the session window", test_surface_handle(test_bbq_get_surface(q1)) == (long long)W7);
    check("window SC: not an unbacked child", oh_sc_is_unbacked_child(winCopy) == 0);
    // SurfaceView: a child layer created with a parent, session only guessed (the window's)
    g_lastSession = 7;
    long long sv = test_sc_create("SurfaceView[Main]", win);
    long long svBlast = test_sc_create("SurfaceView[Main](BLAST)", sv);
    check("SurfaceView layer: unbacked child", oh_sc_is_unbacked_child(svBlast) == 1);
    long long q2 = test_bbq_create("54717d SurfaceView[Main]");
    test_bbq_update(q2, svBlast);
    check("SurfaceView queue: getFromBlastBufferQueue -> no window", oh_bbq_get_window(q2) == nullptr);
    long long qLegacy = test_bbq_create("legacy SurfaceView[Old]");   // createSurfaceWithHandle, targetSdk < O
    test_bbq_update(qLegacy, svBlast);
    check("SurfaceView queue: getSurface (legacy path) -> invalid Surface (handle 0), refused by the queue itself",
          test_surface_handle(test_bbq_get_surface(qLegacy)) == 0 && count_log("B-4 pending - getSurface('legacy SurfaceView[Old]')") == 1);
    check("SurfaceView layer: oh_anw_from_surface_control -> no window", oh_anw_from_surface_control(svBlast) == nullptr);
    long long q3 = test_bbq_create("54717d SurfaceView[Main]");   // re-created on the next traversal
    test_bbq_update(q3, svBlast);
    oh_bbq_get_window(q3); oh_bbq_get_window(q3);
    check("SurfaceView: B-4 line said once per layer name", count_log("[PARTIAL] B-4 pending - getFromBlastBufferQueue") == 1);
    check("SurfaceView: the window's queue still gets the window afterwards", oh_bbq_get_window(q1) == W7);
    // degraded relayout path: no parent, attach unavailable -> guessed session, keeps its window
    g_lastSession = 9;
    long long degraded = test_sc_create("VRI[Old]", 0);
    long long q4 = test_bbq_create("VRI[Old]");
    test_bbq_update(q4, degraded);
    check("degraded window SC (no parent, not attached): keeps its window", oh_bbq_get_window(q4) == oh_wm_get_native_window(9));
    // a child layer that relayout did attach (not a path today): its session is its own, so it gets that window
    long long attachedChild = test_sc_create("attached child", win);
    oh_sc_attach_session(attachedChild, 8);
    long long q6 = test_bbq_create("attached child");
    test_bbq_update(q6, attachedChild);
    check("child layer attached by relayout: gets its own session window", oh_bbq_get_window(q6) == oh_wm_get_native_window(8));
    // a queue before update(), a foreign handle
    long long q5 = test_bbq_create("early");
    check("queue before update(): no window", oh_bbq_get_window(q5) == nullptr);
    char foreign[64] = {0};
    check("foreign handle: not ours", oh_bbq_is_ours(reinterpret_cast<long long>(foreign)) == 0);
    check("foreign handle: get_window refuses it as a bad queue handle",
          oh_bbq_get_window(reinterpret_cast<long long>(foreign)) == nullptr && count_log("bad BLASTBufferQueue handle") >= 1);
    check("foreign handle: not an unbacked child", oh_sc_is_unbacked_child(reinterpret_cast<long long>(foreign)) == 0);
    // geometry (R-ADP-050): the child layer's crop / hide must not reach the window's node; the window's own does
    g_rs.clear();
    long long both[2] = { winCopy, svBlast };
    test_tx_apply(both, 2);
    bool windowApplied = false, childApplied = false;
    for (auto& r : g_rs) { if (r == "bounds 7 w=10") windowApplied = true; if (r == "bounds 7 w=20") childApplied = true; }
    check("transaction: window geometry applied", windowApplied);
    check("transaction: child-layer geometry not applied to the window's node", !childApplied);
    test_tx_apply(&svBlast, 1);
    check("transaction: child-layer line said once per layer", count_log("geometry of child layer 'SurfaceView[Main](BLAST)'") == 1);
    // B-4 phase 0: owner window through the parent chain, layer kind from the Builder flags
    const int kBlast = 0x00040000, kContainer = 0x00080000, kEffect = 0x00020000;
    g_lastSession = 5;
    long long win31 = test_sc_create("VRI[Game]", 0);
    oh_sc_attach_session(win31, 31);
    g_lastSession = 47;   // another window was created since: the guess is now wrong for this window's layers
    long long bounds = test_sc_create_flags("Bounds for - VRI[Game]", win31, kContainer);
    long long svc = test_sc_create_flags("SurfaceView[Game]", bounds, kContainer);
    long long svb = test_sc_create_flags("SurfaceView[Game](BLAST)", svc, kBlast);
    long long bg = test_sc_create_flags("Background for SurfaceView[Game]", svc, kEffect);
    check("owner: window SC attached to 31 -> 31", oh_sc_owner_window(win31) == 31);
    check("owner: bounds layer built while the guess is 47 -> 31", oh_sc_owner_window(bounds) == 31);
    check("owner: SurfaceView container (grandchild) -> 31", oh_sc_owner_window(svc) == 31);
    check("owner: SurfaceView BLAST layer (great-grandchild) -> 31", oh_sc_owner_window(svb) == 31);
    check("owner: SurfaceView background effect layer -> 31", oh_sc_owner_window(bg) == 31);
    check("owner: a copy keeps the owner", oh_sc_owner_window(test_sc_copy(svb)) == 31);
    long long lone = test_sc_create("unparented (not relayout)", 0);
    check("owner: a parentless, unattached layer is unresolved (fail closed, not the guess)", oh_sc_owner_window(lone) == -1);
    long long childOfLone = test_sc_create_flags("child of unparented", lone, kBlast);
    {   // WESTLAKE-DAILY-20261121 card B3 (westlake 6b80c26): a SurfaceView with 0x0 container and BLAST sizes, given only a
        // setPosition (hwui's position update) -- its 0x0 never reaches the window's node, nor its layer node's bounds
        long long win41 = test_sc_create("VRI[F3]", 0);
        oh_sc_attach_session(win41, 41);
        long long svc = test_sc_create_sized("SurfaceView[F3]", win41, kContainer, 0, 0);
        long long svb = test_sc_create_sized("SurfaceView[F3](BLAST)", svc, kBlast, 0, 0);
        g_rsFull.clear();
        long long tx = oh_tx_new();
        test_tx_pos(tx, svc);
        oh_tx_apply(tx);
        check("F3: an unstamped 0x0 container's setPosition sends no bounds at all (not to the window's node)",
              rsFullCount("bounds ") == 0);
        const size_t k = g_layerStates.size();
        check("F3: stamp the 0x0 container's BLAST layer", oh_sc_attach_layer(svb, oh_sc_identity(svb), 62) == 0);
        long long tx2 = oh_tx_new();
        test_tx_pos(tx2, svc);
        oh_tx_apply(tx2);
        bool sent = false, rect = false;
        for (size_t i = k; i < g_layerStates.size(); ++i) {
            if (g_layerStates[i][0] != 62) continue;
            sent = true;
            if (g_layerStates[i][2] & kLayerRect) rect = true;
        }
        check("F3: stamped -- the layer surface gets its state, with no rect when both sizes are 0x0", sent && !rect);
        check("F3: stamped -- no bounds reach the layer node or the window's node", rsFullCount("bounds ") == 0);
    }
    check("owner: a child of an unattached parent is unresolved", oh_sc_owner_window(childOfLone) == -1);
    char notOurs[64] = {0};
    long long fp = test_sc_create_flags("foreign-parented", reinterpret_cast<long long>(notOurs), kBlast);
    check("owner: a foreign parent is not read; unresolved", oh_sc_owner_window(fp) == -1);
    {   // B-4 Part 4: the stamp, its copies, the detach of the last live copy, the container's geometry
        // (its own window and layers: the phase-0 checks below keep theirs)
        long long win40 = test_sc_create("VRI[Part4]", 0);
        oh_sc_attach_session(win40, 40);
        long long svc4 = test_sc_create_flags("SurfaceView[Part4]", win40, kContainer);
        long long svb4 = test_sc_create_flags("SurfaceView[Part4](BLAST)", svc4, kBlast);
        long long bg4 = test_sc_create_flags("Background for SurfaceView[Part4]", svc4, kEffect);
        long long svbEarly = test_sc_copy(svb4);   // a copy made before the stamp
        check("Part 4: stamp the BLAST layer with its layer surface", oh_sc_attach_layer(svb4, oh_sc_identity(svb4), 60) == 0);
        check("Part 4: every live copy of the identity carries the stamp",
              oh_sc_layer_alias(svb4) == 60 && oh_sc_layer_alias(svbEarly) == 60);
        long long svbLate = test_sc_copy(svb4);
        check("Part 4: a later copy inherits it", oh_sc_layer_alias(svbLate) == 60);
        check("Part 4: the container and the background layer are not stamped",
              oh_sc_layer_alias(svc4) == 0 && oh_sc_layer_alias(bg4) == 0);
        check("Part 4: a stamped layer is not an unbacked child; its container still is",
              oh_sc_is_unbacked_child(svb4) == 0 && oh_sc_is_unbacked_child(svc4) == 1);
        check("Part 4: its window is the layer surface's, never the owner window's",
              oh_anw_from_surface_control(svb4) == &g_windows[60] && oh_anw_from_surface_control(svbLate) == &g_windows[60]
              && oh_anw_from_surface_control(svb4) != oh_anw_from_surface_control(win40));
        char foreign[64] = {0};
        check("Part 4: no stamp for alias 0 or a foreign handle",
              oh_sc_attach_layer(svb4, oh_sc_identity(svb4), 0) == -1 && oh_sc_attach_layer(reinterpret_cast<long long>(foreign), oh_sc_identity(reinterpret_cast<long long>(foreign)), 61) == -1
              && oh_sc_layer_alias(reinterpret_cast<long long>(foreign)) == -1);
        // geometry: the container's rect, alpha and visibility go to the layer node (alias 60); the BLAST layer's
        // own alpha / visibility do too, its rect does not (it sits at (0, 0) of its container)
        g_rsFull.clear();
        long long tx = oh_tx_new();
        test_tx_pos(tx, svc4);
        test_tx_crop_at(tx, svc4, 0, 0, 320, 180);
        test_tx_alpha_v(tx, svc4, 0.75f);
        test_tx_crop_at(tx, svb4, 0, 0, 640, 360);
        test_tx_hide(tx, svb4);
        oh_tx_apply(tx);
        check("Part 4: the container's position and window crop are the layer node's bounds",
              rsFullHas("bounds s=60 x=5.00 y=6.00 w=320.00 h=180.00"));
        check("Part 4: the BLAST layer's own rect is not applied (one bounds call, the container's)", rsFullCount("bounds s=60 ") == 1);
        check("Part 4: the container's alpha is the layer's container factor; the BLAST layer's visibility its own",
              std::find(g_container.begin(), g_container.end(), "alpha 60 0.75") != g_container.end()
              && rsFullHas("visible s=60 v=0") && rsFullCount("alpha s=60 ") == 0);
        g_rsFull.clear();
        long long tx2 = oh_tx_new();
        test_tx_crop_at(tx2, svc4, 0, 0, 200, 100);
        oh_tx_apply(tx2);
        check("Part 4: a later crop alone keeps the container's position (the place is the layer's state)",
              rsFullHas("bounds s=60 x=5.00 y=6.00 w=200.00 h=100.00"));
        check("Part 4: nothing of it lands on the owner window's node", rsFullCount("bounds s=40 ") == 0
              && rsFullCount("alpha s=40 ") == 0 && rsFullCount("visible s=40 ") == 0);
        // review 1: one transaction sets the container's and the BLAST layer's alpha / visibility -- two factors,
        // neither overwrites the other (the session client composes them)
        g_rsFull.clear(); g_container.clear();
        long long txB = oh_tx_new();
        test_tx_alpha_v(txB, svc4, 0.7f); test_tx_alpha_v(txB, svb4, 0.5f);
        test_tx_hide(txB, svc4);
        oh_tx_apply(txB);
        check("Part 4 review 1: the container's and the layer's alpha go to separate factors (both kept)",
              std::find(g_container.begin(), g_container.end(), "alpha 60 0.70") != g_container.end()
              && rsFullHas("alpha s=60 a=0.50") && g_layers[60].cAlpha == 0.7f && g_layers[60].alpha == 0.5f);
        check("Part 4 review 1: the container's hide is its factor, not the layer's own visibility",
              std::find(g_container.begin(), g_container.end(), "visible 60 0") != g_container.end()
              && rsFullCount("visible s=60 ") == 0);
        // review 2: the place is the identity's -- a copy made before the position carries the next crop
        long long svc4Early = test_sc_copy(svc4);
        g_rsFull.clear();
        long long txC = oh_tx_new();
        test_tx_crop_at(txC, svc4Early, 0, 0, 150, 90);
        oh_tx_apply(txC);
        check("Part 4 review 2: a crop through another copy keeps the identity's position (not (0, 0))",
              rsFullHas("bounds s=60 x=5.00 y=6.00 w=150.00 h=90.00"));
        // review 4: the stamp contract
        check("Part 4 review 4: a second alias for a stamped identity is refused (-2)", oh_sc_attach_layer(svb4, oh_sc_identity(svb4), 77) == -2
              && oh_sc_layer_alias(svb4) == 60);
        check("Part 4 review 4: a non-BLAST layer is not stamped (-1)", oh_sc_attach_layer(bg4, oh_sc_identity(bg4), 78) == -1 && oh_sc_layer_alias(bg4) == 0);
        // review 5: one read, fail closed
        long long look5 = test_sc_lookalike(2 /* kLayerBlast */, 40);
        int32_t s5 = -9, a5 = -9;
        check("Part 4 review 5: a handle that is not live has no alias (-1) and no window target",
              oh_sc_layer_alias(look5) == -1 && oh_sc_window_target(look5, &s5, &a5) == -1);
        check("Part 4 review 5: and no window -- never the owner's", oh_anw_from_surface_control(look5) == nullptr);
        check("Part 4 review 5: a live stamped layer's target is its layer surface",
              oh_sc_window_target(svb4, &s5, &a5) == 1 && a5 == 60);
        check("Part 4 review 3: a copy of a look-alike (not live) is refused", test_sc_copy(look5) == 0);
        long long txL = oh_tx_new();
        test_tx_alpha_v(txL, look5, 0.5f); test_tx_crop_at(txL, look5, 0, 0, 10, 10);
        check("Review SF2 (872cc324): a setter on a handle that is not live records nothing", test_tx_pending(txL) == 0);
        // the detach: a copy's release detaches nothing; the last live copy's does, once, on the async path
        g_detached.clear();
        test_sc_release(svbEarly);
        oh_sc_free_if_ours(reinterpret_cast<void*>(svbLate));
        check("Part 4: releasing copies of a stamped layer detaches nothing", g_detached.empty());
        test_sc_release(svb4);
        check("Part 4: the last live copy's release detaches the layer surface once (async path)",
              g_detached.size() == 1 && g_detached[0] == 60);
        long long sentinel = test_sc_lookalike(2 /* kLayerBlast */, 40);   // never live: membership refuses it unread
        test_sc_release(sentinel);
        check("Part 4: a release of a handle that is not live detaches nothing", g_detached.size() == 1);
        long long other = test_sc_create_flags("SurfaceView[Other](BLAST)", svc4, kBlast);
        oh_sc_attach_layer(other, oh_sc_identity(other), 62);
        long long otherCopy = test_sc_copy(other);
        oh_sc_free_if_ours(reinterpret_cast<void*>(other));
        check("Part 4: the GC free path detaches only at the last copy too", g_detached.size() == 1);
        oh_sc_free_if_ours(reinterpret_cast<void*>(otherCopy));
        check("Part 4: ... and then once", g_detached.size() == 2 && g_detached[1] == 62);
        check("Part 4: an unstamped layer's release detaches nothing", (test_sc_release(bg4), g_detached.size() == 2));
    }
    {   // SF1 (DeepSeek on 8218e844): the window a queue stops caching is given back after g_lock, never under it
        g_lastSession = 21;
        long long wa = test_sc_create("VRI[SF1a]", 0); oh_sc_attach_session(wa, 21);
        long long wb = test_sc_create("VRI[SF1b]", 0); oh_sc_attach_session(wb, 22);
        long long q = test_bbq_create("SF1");
        g_unrefs.clear(); g_unrefUnderLock = 0;
        test_bbq_update(q, wa); test_bbq_get_surface(q);
        test_bbq_update(q, wb); test_bbq_get_surface(q);
        oh_bbq_get_window(q);
        check("SF1: the replaced window is given back once", g_unrefs.size() == 1 && g_unrefs[0] == &g_windows[21]);
        check("SF1: never under g_lock", g_unrefUnderLock == 0);
    }
    {   // B-4 Part 3: the BBQ trigger -- one layer surface per BLAST layer identity with a resolved owner
        g_lastSession = 80;
        long long w80 = test_sc_create("VRI[Part3]", 0);
        oh_sc_attach_session(w80, 80);
        long long c80 = test_sc_create_flags("SurfaceView[Part3]", w80, kContainer);
        long long b80 = test_sc_create_flags("SurfaceView[Part3](BLAST)", c80, kBlast);
        // the D-4 switch off (or any refused attach): the C1 answer stays
        g_attaches.clear(); g_attachAnswer = -1;
        long long qa = test_bbq_create("SurfaceView[Part3]#off");
        test_bbq_update(qa, b80);
        check("Part 3: a resolved BLAST layer asks for a layer surface (owner, size, default z -2)",
              g_attaches.size() == 1 && g_attaches[0].owner == 80 && g_attaches[0].w == 100 && g_attaches[0].h == 100
              && g_attaches[0].subLayer == -2);
        check("Part 3: refused (switch off): not stamped, the C1 answer (Surface(0), no window)",
              oh_sc_layer_alias(b80) == 0 && test_surface_handle(test_bbq_get_surface(qa)) == 0 && oh_bbq_get_window(qa) == nullptr);
        test_bbq_update(qa, b80);
        check("Part 3: the same queue on the same layer does not ask again", g_attaches.size() == 1);
        // the switch on: a container z applied first, then the layer bound
        long long tx = oh_tx_new(); test_tx_layer(tx, c80, 1); oh_tx_apply(tx);
        g_attaches.clear(); g_attachAnswer = 81; g_geometry.clear();
        long long qb = test_bbq_create("SurfaceView[Part3]#on");
        test_bbq_update(qb, b80);
        check("Part 3: the layer surface is attached with the container's z (+1, setZOrderOnTop: above)",
              g_attaches.size() == 1 && g_attaches[0].subLayer == 1 && g_attaches[0].name == "SurfaceView[Part3]#on");
        check("Part 3: and stamped", oh_sc_layer_alias(b80) == 81 && oh_sc_is_unbacked_child(b80) == 0);
        check("Part 3: the buffer size goes to the layer surface, not the owner window",
              !g_geometry.empty() && g_geometry.back()[0] == 81 && g_geometry.back()[1] == 100);
        check("Part 3: the queue's Surface and window are the layer's",
              oh_bbq_get_window(qb) == &g_windows[81] && test_surface_handle(test_bbq_get_surface(qb)) == reinterpret_cast<long long>(&g_windows[81]));
        long long qc = test_bbq_create("SurfaceView[Part3]#recreated");
        g_geometry.clear();
        test_bbq_update(qc, b80);
        check("Part 3: a queue re-created on the same layer reuses the surface (no second attach)", g_attaches.size() == 1);
        check("Part 3 review SF1: and gives the layer surface its buffer size again (a fresh queue)",
              g_geometry.size() == 1 && g_geometry[0] == std::vector<int32_t>({81, 100, 100}));
        {   // a queue already bound at this size rebound to a new layer: the size re-send is the new binding's alone
            long long c87 = test_sc_create_flags("SurfaceView[Part3e]", w80, kContainer);   // one BLAST per container, as SurfaceView
            long long b87 = test_sc_create_flags("SurfaceView[Part3e](BLAST)", c87, kBlast);
            g_attachAnswer = 88; g_geometry.clear();
            test_bbq_update(qb, b87);
            check("Part 3 review SF1: a rebound queue (same size) gives the new layer surface its buffer size",
                  !g_geometry.empty() && g_geometry.back() == std::vector<int32_t>({88, 100, 100}));
            g_attachAnswer = 81;
        }
        check("Part 4 review SF1: the same alias again is idempotent (0, not refused)", oh_sc_attach_layer(b80, oh_sc_identity(b80), 81) == 0
              && oh_sc_layer_alias(b80) == 81);
        check("Part 3 review NIT: no BBQ lock held across the attach", g_attachUnderLock == 0);
        // D-2: a later container z moves the layer surface
        g_sublayers.clear();
        tx = oh_tx_new(); test_tx_layer(tx, c80, -1); oh_tx_apply(tx);
        check("Part 3: a later container setLayer re-places the layer surface (-1, media overlay: below)",
              g_sublayers.size() == 1 && g_sublayers[0].first == 81 && g_sublayers[0].second == -1);
        tx = oh_tx_new(); test_tx_layer(tx, w80, 5); test_tx_alpha_v(tx, w80, 0.5f); oh_tx_apply(tx);
        check("Part 3: a window's own z goes nowhere (SceneBoard's), also with other geometry in the transaction",
              g_sublayers.size() == 1);
        // a layer stamped by another queue first: the second attach is detached at once
        long long b82 = test_sc_create_flags("SurfaceView[Part3b](BLAST)", c80, kBlast);
        oh_sc_attach_layer(b82, oh_sc_identity(b82), 90);   // another queue won
        g_detached.clear();
        check("Part 3: an identity stamped already refuses a second stamp", oh_sc_attach_layer(b82, oh_sc_identity(b82), 91) == -2);
        // review SF1: our attach succeeds but another queue stamped the layer meanwhile -> our surface is detached
        long long b83 = test_sc_create_flags("SurfaceView[Part3c](BLAST)", c80, kBlast);
        g_detached.clear(); g_attachAnswer = 98; g_stampDuringAttach = b83;
        long long qr = test_bbq_create("SurfaceView[Part3c]"); test_bbq_update(qr, b83);
        check("Part 3 review SF1: a refused stamp detaches our own surface at once (the other stamp stays)",
              g_detached.size() == 1 && g_detached[0] == 98 && oh_sc_layer_alias(b83) == 99);
        // review SF3: the gate is the layer's identity, not the pointer -- a copy of a refused layer is not tried again
        long long b84 = test_sc_create_flags("SurfaceView[Part3d](BLAST)", c80, kBlast);
        g_attachAnswer = -1; g_attaches.clear();
        long long qi = test_bbq_create("SurfaceView[Part3d]");
        test_bbq_update(qi, b84);
        test_bbq_update(qi, test_sc_copy(b84));
        check("Part 3 review SF3: the same queue rebound to a copy of a refused layer does not ask again", g_attaches.size() == 1);
        // review NIT 5: a window's own z is not a child layer's sublayer
        long long b86 = test_sc_create_flags("BLAST under the window", w80, kBlast);
        tx = oh_tx_new(); test_tx_layer(tx, w80, 7); oh_tx_apply(tx);
        check("Part 3 review NIT: a window's z is not kept as its child's sublayer", oh_sc_layer_sublayer(b86) == -2);
        // not asked: an unresolved owner, a non-BLAST child
        g_attaches.clear(); g_attachAnswer = 95;
        long long lone = test_sc_create("unparented (Part 3)", 0);
        long long lb = test_sc_create_flags("SurfaceView[lone](BLAST)", lone, kBlast);
        long long qd = test_bbq_create("lone"); test_bbq_update(qd, lb);
        long long nb = test_sc_create_flags("not BLAST", c80, kContainer);
        long long qe = test_bbq_create("container"); test_bbq_update(qe, nb);
        check("Part 3: no attach for an unresolved owner or a non-BLAST child", g_attaches.empty());
        g_attachAnswer = -1;
    }

    {   // PR-B review B2: SurfaceView's actual z API -- setRelativeLayer (SurfaceView.updateRelativeZ), not setLayer
        g_lastSession = 90;
        long long w = test_sc_create("VRI[B2]", 0); oh_sc_attach_session(w, 90);
        long long w2 = test_sc_create("VRI[B2 other]", 0); oh_sc_attach_session(w2, 91);
        // SurfaceView's hierarchy: the container under ViewRootImpl's bounds layer, the BLAST layer under the container
        long long bl = test_sc_create_flags("Bounds for - VRI[B2]", w, kContainer);
        long long c = test_sc_create_flags("SurfaceView[B2]", bl, kContainer);
        long long b = test_sc_create_flags("SurfaceView[B2](BLAST)", c, kBlast);
        // creation (SurfaceView.createBlastSurfaceControls + updateRelativeZ): the BLAST inside its container, the
        // container relative to the window at mSubLayer
        long long tx = oh_tx_new();
        test_tx_relative(tx, b, c, -1); test_tx_relative(tx, c, w, -2); test_tx_pos(tx, c); test_tx_crop_at(tx, c, 0, 0, 100, 100);
        g_log.clear(); oh_tx_apply(tx);
        auto refused = [] { for (auto& l : g_log) if (l.find("setRelativeLayer") != std::string::npos) return true; return false; };
        check("B2: the container's z relative to its owner window is the layer's z (-2)", oh_sc_layer_sublayer(b) == -2);
        check("B2: the BLAST layer's z inside its own container is accepted silently (not a refusal)", !refused());
        tx = oh_tx_new(); test_tx_relative(tx, c, w, 1); oh_tx_apply(tx);   // setZOrderOnTop(true) before the surface
        check("B2: a later relative z before the surface exists is kept (+1)", oh_sc_layer_sublayer(b) == 1);
        g_attaches.clear(); g_attachAnswer = 92;
        long long q = test_bbq_create("SurfaceView[B2]"); test_bbq_update(q, b);
        check("B2: the layer surface is attached with it (+1, above)", g_attaches.size() == 1 && g_attaches[0].subLayer == 1
              && oh_sc_layer_alias(b) == 92 && g_layers[92].z == 1);
        g_sublayers.clear();
        tx = oh_tx_new(); test_tx_relative(tx, c, w, -1); oh_tx_apply(tx);   // setZOrderMediaOverlay
        check("B2: a later relative z re-places the layer surface (-1)", g_sublayers.size() == 1 && g_sublayers[0].first == 92
              && g_sublayers[0].second == -1 && g_layers[92].z == -1);
        g_sublayers.clear(); g_log.clear();
        tx = oh_tx_new(); test_tx_relative(tx, b, c, -1); oh_tx_apply(tx);
        check("B2: the BLAST's relative z inside its container moves nothing", g_sublayers.empty() && !refused());
        tx = oh_tx_new(); test_tx_relative(tx, c, w2, 5); oh_tx_apply(tx);
        check("B2: relative to another window: refused and said, not the owner's z", g_sublayers.empty()
              && oh_sc_layer_sublayer(b) == -1 && refused());
        long long dead = test_sc_create_flags("released (B2)", w, 0); test_sc_release(dead);
        g_log.clear();
        tx = oh_tx_new(); test_tx_relative(tx, c, dead, 7); oh_tx_apply(tx);
        check("B2: relative to a released layer: refused", g_sublayers.empty() && oh_sc_layer_sublayer(b) == -1 && refused());
        long long sib = test_sc_create_flags("SurfaceView[B2 sibling]", w, kContainer);
        g_log.clear();
        tx = oh_tx_new(); test_tx_relative(tx, c, sib, 3); oh_tx_apply(tx);
        check("B2: relative to a sibling layer of the same window: refused", g_sublayers.empty() && oh_sc_layer_sublayer(b) == -1
              && refused());
        long long same = test_sc_create("VRI[B2 same session]", 0); oh_sc_attach_session(same, 90);   // another window SC, session 90
        g_log.clear();
        tx = oh_tx_new(); test_tx_relative(tx, c, same, 6); oh_tx_apply(tx);
        check("B2 review: relative to another SurfaceControl of the owner's session (not the owner window): refused",
              g_sublayers.empty() && oh_sc_layer_sublayer(b) == -1 && refused());
        long long wcopy = test_sc_copy(w);
        tx = oh_tx_new(); test_tx_relative(tx, c, wcopy, -2); oh_tx_apply(tx);
        check("B2 review: relative to a copy of the owner window: the layer's z", oh_sc_layer_sublayer(b) == -2);
        tx = oh_tx_new(); test_tx_relative(tx, c, w, -1); oh_tx_apply(tx);
        long long look = test_sc_lookalike(3 /* kLayerContainer */, 90);
        tx = oh_tx_new(); test_tx_relative(tx, c, look, 4); oh_tx_apply(tx);
        check("B2: relative to a look-alike of the owner window (not live): refused", oh_sc_layer_sublayer(b) == -1);
        tx = oh_tx_new(); test_tx_relative(tx, w, w2, 9);
        check("B2: a window's own relative z goes nowhere (SceneBoard's)", test_tx_pending(tx) == 0);
        oh_tx_apply(tx);
        {   // a container parented to the window itself: relative to it is still the owner window's z
            long long cd = test_sc_create_flags("SurfaceView[B2 direct]", w, kContainer);
            long long bd = test_sc_create_flags("SurfaceView[B2 direct](BLAST)", cd, kBlast);
            tx = oh_tx_new(); test_tx_relative(tx, cd, w, 1); oh_tx_apply(tx);
            check("B2: relative to the owner window that is also its parent: the layer's z", oh_sc_layer_sublayer(bd) == 1);
        }
        g_attachAnswer = -1;
    }
    {   // PR-B review B4: a container transaction applied while the layer surface is created is replayed at the stamp
        g_lastSession = 93;
        long long w = test_sc_create("VRI[B4]", 0); oh_sc_attach_session(w, 93);
        long long c = test_sc_create_flags("SurfaceView[B4]", w, kContainer);
        long long b = test_sc_create_flags("SurfaceView[B4](BLAST)", c, kBlast);
        static long long rc; rc = c;
        static long long rb; rb = b;
        g_duringAttach = [] {   // the trigger read z -2; now the container gets +1, a place, a size, an alpha, and a hide
            long long t = oh_tx_new();
            test_tx_layer(t, rc, 1); test_tx_pos(t, rc); test_tx_crop_at(t, rc, 0, 0, 80, 60); test_tx_alpha_v(t, rc, 0.6f);
            test_tx_hide(t, rb);
            oh_tx_apply(t);
        };
        g_attaches.clear(); g_attachAnswer = 94; g_sublayers.clear(); g_layerStates.clear(); g_container.clear(); rs_clear();
        long long q = test_bbq_create("SurfaceView[B4]"); test_bbq_update(q, b);
        check("B4: the attach had read the earlier z (-2)", g_attaches.size() == 1 && g_attaches[0].subLayer == -2);
        check("B4: the stamp replays the z applied during the attach (+1)", g_layers[94].z == 1 && g_sublayers.size() == 1
              && g_sublayers[0] == std::make_pair(94, 1));
        check("B4: and the place, size, container alpha and the layer's own hide", rsFullHas("bounds s=94 x=5.00 y=6.00 w=80.00 h=60.00")
              && g_layers[94].cAlpha == 0.6f && !g_layers[94].visible && rsFullHas("visible s=94 v=0"));
        check("B4: one versioned update (the replay)", g_layerStates.size() == 1 && g_layerStates[0][0] == 94 && g_layerStates[0][1] > 0);
        // a later transaction lands before the replay: the replay is older and dropped whole (never overwrites it)
        long long c2 = test_sc_create_flags("SurfaceView[B4b]", w, kContainer);
        long long b2 = test_sc_create_flags("SurfaceView[B4b](BLAST)", c2, kBlast);
        rc = c2;
        g_duringAttach = [] { long long t = oh_tx_new(); test_tx_layer(t, rc, 1); oh_tx_apply(t); };   // kept, replayed
        g_beforeLayerState = [] { long long t = oh_tx_new(); test_tx_layer(t, rc, 3); oh_tx_apply(t); };   // after the stamp
        g_attachAnswer = 95; g_staleStates = 0; g_layerStates.clear();
        long long q2 = test_bbq_create("SurfaceView[B4b]"); test_bbq_update(q2, b2);
        check("B4: a transaction after the stamp that lands first wins; the replay (older) is dropped",
              g_layers[95].z == 3 && g_staleStates == 1 && g_layerStates.size() == 2 && g_layerStates[0][1] > g_layerStates[1][1]);
        // one update per layer surface and apply, holding everything (the container's and the BLAST layer's entries)
        g_layerStates.clear();
        long long tx = oh_tx_new(); test_tx_alpha_v(tx, c2, 0.5f); test_tx_alpha_v(tx, b2, 0.25f); oh_tx_apply(tx);
        check("B4: one layer-state update per layer surface and apply", g_layerStates.size() == 1
              && g_layers[95].cAlpha == 0.5f && g_layers[95].alpha == 0.25f);
        g_attachAnswer = -1;
    }
    {   // PR-B review (Master C478): the BLAST layer is released during the attach and its address reused by another
        // window's BLAST layer -- the stamp must not give that layer the first owner's surface
        g_lastSession = 100;
        long long w1 = test_sc_create("VRI[reuse owner]", 0); oh_sc_attach_session(w1, 100);
        g_lastSession = 102;   // the other window's guess
        long long w2 = test_sc_create("VRI[reuse other]", 0); oh_sc_attach_session(w2, 102);
        long long c1 = test_sc_create_flags("SurfaceView[reuse]", w1, kContainer);
        long long b1 = test_sc_create_flags("SurfaceView[reuse](BLAST)", c1, kBlast);
        static long long c2s; c2s = test_sc_create_flags("SurfaceView[reuse 2]", w2, kContainer);
        static long long b1s; b1s = b1;
        static long long b2s; b2s = 0;
        g_duringAttach = [] {
            test_reuse_arm(reinterpret_cast<void*>(b1s), test_sc_size());
            test_sc_release(b1s);   // the last copy: nothing stamped yet, nothing detached
            test_reuse_next();
            b2s = test_sc_create_flags("SurfaceView[reuse 2](BLAST)", c2s, kBlast);   // another window's layer, same address
        };
        g_attaches.clear(); g_attachAnswer = 101; g_detached.clear();
        long long q = test_bbq_create("SurfaceView[reuse]"); test_bbq_update(q, b1);
        check("C478 reuse: the other window's layer got the freed address (the race is real)", b2s == b1);
        check("C478 reuse: the attach was for the first owner (100)", g_attaches.size() == 1 && g_attaches[0].owner == 100);
        check("C478 reuse: the stamp is refused -- the other window's layer is not stamped with the first owner's surface",
              oh_sc_layer_alias(b2s) == 0);
        check("C478 reuse: and the surface made for the first owner is detached at once",
              g_detached.size() == 1 && g_detached[0] == 101);
        check("C478 reuse: a stamp for a stale identity at a live address is refused (-1)",
              oh_sc_attach_layer(b2s, oh_sc_identity(b2s) + 1000, 103) == -1 && oh_sc_layer_alias(b2s) == 0);
        // review SF1 on 991be57c: released AFTER the stamp, the address reused by another window's stamped layer --
        // this queue's buffer size must not go to that layer surface
        g_lastSession = 100;
        long long c3 = test_sc_create_flags("SurfaceView[reuse after]", w1, kContainer);
        long long b3 = test_sc_create_flags("SurfaceView[reuse after](BLAST)", c3, kBlast);
        long long t3 = oh_tx_new(); test_tx_crop_at(t3, c3, 0, 0, 100, 100); oh_tx_apply(t3);   // kept: the stamp replays it
        static long long b3s; b3s = b3;
        static long long c4s; c4s = test_sc_create_flags("SurfaceView[reuse after 2]", w2, kContainer);
        static long long b4s; b4s = 0;
        g_beforeLayerState = [] {   // runs inside the stamp's replay: our layer is stamped already
            test_reuse_arm(reinterpret_cast<void*>(b3s), test_sc_size());
            test_sc_release(b3s);
            test_reuse_next();
            b4s = test_sc_create_flags("SurfaceView[reuse after 2](BLAST)", c4s, kBlast);
            oh_sc_attach_layer(b4s, oh_sc_identity(b4s), 55);   // the other window's own layer surface
        };
        g_attachAnswer = 105; g_geometry.clear();
        long long q3 = test_bbq_create("SurfaceView[reuse after]"); test_bbq_update(q3, b3);
        check("C478 SF1: the other window's stamped layer got the freed address after our stamp (the race is real)",
              b4s == b3 && oh_sc_layer_alias(b4s) == 55);
        bool to55 = false; for (auto& g : g_geometry) if (!g.empty() && g[0] == 55) to55 = true;
        check("C478 SF1: this queue's buffer size never goes to the other window's layer surface", !to55);
        check("C478 SF1: nor to the owner window (the layer is gone: nothing is sized)", g_geometry.empty());
        g_attachAnswer = -1;
    }
    {   // PR-B review B5: setFixedSize -- the container is cropped to the buffer size and scaled to the view by setMatrix
        g_lastSession = 96;
        long long w = test_sc_create("VRI[B5]", 0); oh_sc_attach_session(w, 96);
        long long c = test_sc_create_flags("SurfaceView[B5]", w, kContainer);
        long long b = test_sc_create_flags("SurfaceView[B5](BLAST)", c, kBlast);
        g_attachAnswer = 97; g_geometry.clear();
        long long q = test_bbq_create("SurfaceView[B5]"); test_bbq_update(q, b);   // a 100x100 buffer
        rs_clear();
        long long tx = oh_tx_new(); test_tx_pos(tx, c); test_tx_crop_at(tx, c, 0, 0, 100, 100); test_tx_matrix(tx, c, 2, 0, 0, 2);
        oh_tx_apply(tx);
        check("B5: a 100x100 buffer in a 200x200 view: the node is the crop times the scale",
              rsFullHas("bounds s=97 x=5.00 y=6.00 w=200.00 h=200.00"));
        check("B5: the buffer stays 100x100 (scaled by the node, FrameGravity RESIZE)",
              !g_geometry.empty() && g_geometry.back() == std::vector<int32_t>({97, 100, 100}));
        rs_clear();
        tx = oh_tx_new(); test_tx_matrix(tx, c, 3, 0, 0, 1.5f); oh_tx_apply(tx);
        check("B5: the view resized (scale alone): the node follows, the place kept", rsFullHas("bounds s=97 x=5.00 y=6.00 w=300.00 h=150.00"));
        rs_clear();
        long long ta = oh_tx_new(); test_tx_matrix(ta, c, 1, 0, 0, 1);
        tx = oh_tx_new(); test_tx_merge(tx, ta); oh_tx_apply(tx);   // SurfaceView merges its position transaction
        check("B5: a merged matrix applies", rsFullHas("bounds s=97 x=5.00 y=6.00 w=100.00 h=100.00"));
        rs_clear(); g_log.clear();
        tx = oh_tx_new(); test_tx_matrix(tx, c, 1, 0.5f, 0, 1); oh_tx_apply(tx);
        bool said = false; for (auto& l : g_log) if (l.find("setMatrix") != std::string::npos) said = true;
        check("B5: a skew is not applied, and said", g_rsFull.empty() && said);
        tx = oh_tx_new(); test_tx_matrix(tx, w, 2, 0, 0, 2); test_tx_crop_at(tx, w, 0, 0, 50, 50); oh_tx_apply(tx);
        check("B5: a window's matrix is SceneBoard's (its crop alone goes to its node)", rsFullHas("bounds s=96 x=0.00 y=0.00 w=50.00 h=50.00"));
        // kept before the stamp, replayed at it
        long long c2 = test_sc_create_flags("SurfaceView[B5b]", w, kContainer);
        long long b2 = test_sc_create_flags("SurfaceView[B5b](BLAST)", c2, kBlast);
        tx = oh_tx_new(); test_tx_crop_at(tx, c2, 0, 0, 100, 100); test_tx_matrix(tx, c2, 2, 0, 0, 2); oh_tx_apply(tx);
        rs_clear(); g_attachAnswer = 98;
        long long q2 = test_bbq_create("SurfaceView[B5b]"); test_bbq_update(q2, b2);
        check("B5: a scale applied before the surface exists is replayed at the stamp", rsFullHas("bounds s=98 x=0.00 y=0.00 w=200.00 h=200.00"));
        g_attachAnswer = -1;
    }
    long long look = test_sc_lookalike(2 /* kLayerBlast */, 31);
    long long lp = test_sc_create_flags("look-alike-parented", look, kBlast);
    check("owner: a look-alike parent (magic, resolved, not live) is not read; unresolved", oh_sc_owner_window(lp) == -1);
    check("owner: a look-alike handle itself -> -1", oh_sc_owner_window(look) == -1);
    check("kind: a look-alike BLAST handle is not BLAST", oh_sc_is_layer_blast(look) == 0);
    long long win9 = test_sc_create("VRI[Gone]", 0);
    oh_sc_attach_session(win9, 9);
    test_sc_release(win9);
    long long orphan = test_sc_create_flags("child of a released window", win9, kBlast);
    check("owner: a child of a released parent is unresolved", oh_sc_owner_window(orphan) == -1);
    // SurfaceView's real Builder flags: setFlags(mSurfaceFlags) (HIDDEN 0x4, OPAQUE 0x400, SECURE 0x80) + BLAST
    long long svHidden = test_sc_create_flags("SurfaceView(BLAST) hidden", svc, kBlast | 0x4);
    long long svMix = test_sc_create_flags("SurfaceView(BLAST) opaque secure", svc, kBlast | 0x400 | 0x80 | 0x4);
    long long ctHidden = test_sc_create_flags("container hidden", svc, kContainer | 0x4);
    long long unk1 = test_sc_create_flags("unknown kind 0x10000", svc, 0x00010000 | 0x4);
    long long unk2 = test_sc_create_flags("unknown kind 0xC0000", svc, 0x000C0000);
    check("kind: HIDDEN + BLAST is BLAST", oh_sc_is_layer_blast(svHidden) == 1);
    check("kind: OPAQUE + SECURE + HIDDEN + BLAST is BLAST", oh_sc_is_layer_blast(svMix) == 1);
    check("kind: HIDDEN + CONTAINER is not BLAST", oh_sc_is_layer_blast(ctHidden) == 0);
    check("kind: unknown surface types are not BLAST", oh_sc_is_layer_blast(unk1) == 0 && oh_sc_is_layer_blast(unk2) == 0);
    check("owner: the flag-mixed layers still resolve through the chain",
          oh_sc_owner_window(svHidden) == 31 && oh_sc_owner_window(svMix) == 31);
    check("owner: a foreign handle -> -1", oh_sc_owner_window(reinterpret_cast<long long>(notOurs)) == -1);
    check("owner: handle 0 -> -1", oh_sc_owner_window(0) == -1);
    check("kind: BLAST layer is BLAST", oh_sc_is_layer_blast(svb) == 1);
    check("kind: container / effect / plain window are not BLAST",
          oh_sc_is_layer_blast(svc) == 0 && oh_sc_is_layer_blast(bg) == 0 && oh_sc_is_layer_blast(win31) == 0);
    check("kind: a copy of the BLAST layer is BLAST", oh_sc_is_layer_blast(test_sc_copy(svb)) == 1);
    check("kind: a foreign handle is not BLAST", oh_sc_is_layer_blast(reinterpret_cast<long long>(notOurs)) == 0);
    check("phase 0 changes nothing yet: the BLAST layer is still an unbacked child", oh_sc_is_unbacked_child(svb) == 1);
    // R-ADP-066: a layer freed while a Transaction still holds its geometry (surface layer teardown race
    // 2026-11-18: SIGSEGV in strlen <- HiLogPrint <- ApplyTransaction <- oh_tx_apply <- oh_bbq_merge_for_renderer)
    g_lastSession = 7;
    long long w7 = test_sc_create("VRI[Uaf]", 0);
    oh_sc_attach_session(w7, 7);
    long long w7copy = test_sc_copy(w7);
    long long svA = test_sc_create("UAF SurfaceView[Uaf]", w7);                 // unbacked child, guessed session 7
    long long bgA = test_sc_create("UAF Background for SurfaceView[Uaf]", w7);
    long long txU = oh_tx_new();
    test_tx_crop(txU, svA, 30); test_tx_hide(txU, svA);
    test_tx_crop(txU, bgA, 31);
    test_tx_crop(txU, w7copy, 40);
    test_sc_release(svA);                                                       // Transaction.remove -> release
    check("R-ADP-066: GC free path frees the second layer", oh_sc_free_if_ours(reinterpret_cast<void*>(bgA)));
    rs_clear();
    size_t logBefore = g_log.size();
    oh_tx_apply(txU);
    check("R-ADP-066: released layers: nothing but the live window reaches RS", rs_has("bounds 7 w=40") && rs_only_session(7)
          && rsf("bounds s=7 x=0.00 y=0.00 w=40.00 h=10.00"));
    check("R-ADP-066: released layers are counted, not logged by name",
          count_log("2 pending layer(s) released before apply") == 1 && count_log("geometry of child layer 'UAF") == 0
          && count_log("%%%%") == 0);
    bool newChildLine = false;
    for (size_t i = logBefore; i < g_log.size(); ++i) if (g_log[i].find("geometry of child layer") != std::string::npos) newChildLine = true;
    check("R-ADP-066: no child-layer line from a freed layer", !newChildLine);
    // the Java wrapper is released but the layer lives on in another copy: AOSP keys by the layer, so it applies
    long long w7copy2 = test_sc_copy(w7);
    long long txC = oh_tx_new();
    test_tx_crop(txC, w7copy2, 50);
    test_sc_release(w7copy2);
    g_rs.clear();
    oh_tx_apply(txC);
    check("R-ADP-066: a released copy of a live layer still applies (through the live copy)", rs_has("bounds 7 w=50"));
    // every copy gone: the layer is gone
    g_lastSession = 12;
    long long w12 = test_sc_create("VRI[Gone12]", 0);
    oh_sc_attach_session(w12, 12);
    long long w12copy = test_sc_copy(w12);
    long long txG = oh_tx_new();
    test_tx_crop(txG, w12copy, 60);
    test_sc_release(w12copy); test_sc_release(w12);
    g_rs.clear();
    oh_tx_apply(txG);
    check("R-ADP-066: a layer with no live copy is not applied", g_rs.empty());
    // merge carries the entry (HardwareRenderer / ViewRootImpl merge paths)
    long long txM1 = oh_tx_new(), txM2 = oh_tx_new();
    test_tx_crop(txM2, w7copy, 70);
    long long svM = test_sc_create("UAF merged SurfaceView", w7);
    test_tx_crop(txM2, svM, 71);
    test_sc_release(svM);
    test_tx_merge(txM1, txM2);
    g_rs.clear();
    oh_tx_apply(txM1);
    check("R-ADP-066: merged: the live layer applies, the released one does not",
          rs_has("bounds 7 w=70") && rs_only_session(7) && count_log("1 pending layer(s) released before apply") >= 1);
    // a hint that is live but another layer's (its address was reused): not used for this entry
    long long txR = oh_tx_new();
    test_tx_stale_entry(txR, w7copy, 999999);
    g_rs.clear();
    oh_tx_apply(txR);
    check("R-ADP-066: a dead layer's entry whose hint is now another layer is not applied to it", g_rs.empty());
    // a key that looks valid (magic, attached session) but is not live: never read, not applied
    long long txL = oh_tx_new();
    test_tx_stale_entry(txL, look, 0);
    g_rs.clear();
    oh_tx_apply(txL);
    check("R-ADP-066: a look-alike key (magic, not live) is not applied", g_rs.empty());
    long long txS = oh_tx_new();
    test_tx_stale_entry(txS, w7copy, 999999);
    test_tx_alpha(txS, w7copy);
    g_rs.clear();
    oh_tx_apply(txS);
    check("R-ADP-066: a setter on the hint's layer gets its own entry (the dead one's rect does not reach it)",
          rs_has("alpha 7") && !rs_has("bounds 7 w=77"));
    long long txT1 = oh_tx_new(), txT2 = oh_tx_new();
    test_tx_stale_entry(txT1, w7copy, 999999);
    test_tx_alpha(txT2, w7copy);
    test_tx_merge(txT1, txT2);
    g_rs.clear();
    oh_tx_apply(txT1);
    check("R-ADP-066: merge keeps a dead layer's entry apart from the hint layer's", rs_has("alpha 7") && !rs_has("bounds 7 w=77"));
    // REAL address reuse inside one transaction (review #95 nit 1): the freed copy's layer lives on (w7), the new
    // layer takes the freed block.  Setter: the new layer's alpha must not wipe the old layer's crop.
    long long ra = test_sc_copy(w7);
    test_reuse_arm(reinterpret_cast<void*>(ra), test_sc_size());
    long long txRU = oh_tx_new();
    test_tx_crop(txRU, ra, 80);
    test_sc_release(ra);
    g_lastSession = 13;
    test_reuse_next();
    long long rb = test_sc_create("VRI[Reuse13]", 0);
    oh_sc_attach_session(rb, 13);
    check("R-ADP-066: real reuse: the new layer got the freed layer's block", rb == ra);
    test_tx_alpha(txRU, rb);
    g_rs.clear();
    oh_tx_apply(txRU);
    check("R-ADP-066: real reuse, setter: both layers apply (old crop via its live copy, new alpha)",
          rs_has("bounds 7 w=80") && rs_has("alpha 13") && !rs_has("bounds 13 w=80"));
    // Merge: the SOURCE holds the freed layer's entry, the destination the new layer's (the "source is newer" case).
    long long ma = test_sc_copy(w7);
    test_reuse_arm(reinterpret_cast<void*>(ma), test_sc_size());
    long long txSrc = oh_tx_new();
    test_tx_crop(txSrc, ma, 81);
    test_sc_release(ma);
    g_lastSession = 14;
    test_reuse_next();
    long long mb = test_sc_create("VRI[Reuse14]", 0);
    oh_sc_attach_session(mb, 14);
    check("R-ADP-066: real reuse (merge): the new layer got the freed layer's block", mb == ma);
    long long txDst = oh_tx_new();
    test_tx_alpha(txDst, mb);
    test_tx_merge(txDst, txSrc);
    g_rs.clear();
    oh_tx_apply(txDst);
    check("R-ADP-066: real reuse, merge: both layers apply (source's old crop, destination's new alpha)",
          rs_has("bounds 7 w=81") && rs_has("alpha 14") && !rs_has("bounds 14 w=81"));
    // conflicting values, last setter wins (AOSP merge: what the source set wins; copies share the layer's state)
    long long cA = test_sc_copy(w7), cB = test_sc_copy(w7);
    long long txD1 = oh_tx_new(), txS1 = oh_tx_new();
    test_tx_crop(txD1, cA, 111);
    test_tx_crop(txS1, cA, 222);
    test_tx_merge(txD1, txS1);
    g_rs.clear();
    oh_tx_apply(txD1);
    check("R-ADP-066: merge conflict, same object: the source's value wins", rs_has("bounds 7 w=222") && !rs_has("bounds 7 w=111"));
    long long txD2 = oh_tx_new(), txS2 = oh_tx_new();
    test_tx_crop(txD2, cA, 211);
    test_tx_crop(txS2, cB, 212);
    test_tx_merge(txD2, txS2);
    g_rs.clear();
    oh_tx_apply(txD2);
    check("R-ADP-066: merge conflict, two copies of one layer: the source's value wins",
          rs_has("bounds 7 w=212") && !rs_has("bounds 7 w=211"));
    long long txK = oh_tx_new();
    test_tx_crop(txK, cA, 301);
    test_tx_crop(txK, cB, 302);
    g_rs.clear();
    oh_tx_apply(txK);
    int bounds7 = 0;
    for (auto& x : g_rs) if (x.rfind("bounds 7 ", 0) == 0) ++bounds7;
    check("R-ADP-066: two copies of one layer in one transaction: the later setter wins, one RS write",
          rs_has("bounds 7 w=302") && !rs_has("bounds 7 w=301") && bounds7 == 1);
    long long txD3 = oh_tx_new(), txS3 = oh_tx_new();
    test_tx_alpha_v(txD3, cA, 0.30f);
    test_tx_alpha_v(txS3, cB, 0.60f);
    test_tx_merge(txD3, txS3);
    rs_clear();
    oh_tx_apply(txD3);
    check("R-ADP-066: merge conflict on alpha: the source's value wins", rsf("alpha s=7 a=0.60") && !rsf("alpha s=7 a=0.30"));
    long long txK2 = oh_tx_new();
    test_tx_alpha_v(txK2, cA, 0.20f);
    test_tx_alpha_v(txK2, cB, 0.70f);
    rs_clear();
    oh_tx_apply(txK2);
    check("R-ADP-066: alpha on two copies of one layer: the later setter wins",
          rsf("alpha s=7 a=0.70") && !rsf("alpha s=7 a=0.20") && g_rsFull.size() == 1);
    // merge of one layer: per field (the source's alpha does not drop the destination's crop)
    long long txP1 = oh_tx_new(), txP2 = oh_tx_new();
    test_tx_crop_at(txP1, w7copy, 3, 4, 93, 24);
    test_tx_alpha_v(txP2, w7copy, 0.25f);
    test_tx_hide(txP2, w7copy);
    test_tx_merge(txP1, txP2);
    rs_clear();
    oh_tx_apply(txP1);
    check("R-ADP-066: merge of one layer is per field, values carried (rect, alpha, visible)",
          rsf("bounds s=7 x=3.00 y=4.00 w=90.00 h=20.00") && rsf("alpha s=7 a=0.25") && rsf("visible s=7 v=0"));
    // SetPosition (P1): through the same entry, size from the layer's create size
    long long txPos = oh_tx_new();
    test_tx_pos(txPos, w7copy);
    rs_clear();
    oh_tx_apply(txPos);
    check("R-ADP-066: setPosition applies x, y and the layer's size", rsf("bounds s=7 x=5.00 y=6.00 w=100.00 h=100.00"));
    // apply clears (P6): the same transaction applied again emits nothing
    g_rs.clear();
    oh_tx_apply(txPos);
    check("R-ADP-066: apply clears the pending entries", g_rs.empty());
    // no session (P7): a layer with sessionId <= 0 is skipped
    g_lastSession = -1;
    long long noSess = test_sc_create("VRI[NoSession]", 0);
    long long txN = oh_tx_new();
    test_tx_crop(txN, noSess, 91);
    g_rs.clear();
    oh_tx_apply(txN);
    check("R-ADP-066: a layer with no session (<= 0) is skipped", g_rs.empty());
    // concurrency (P5): apply on this thread, the GC free path on another, over the same layers
    g_lastSession = 7;
    g_quiet = true;
    bool raceOk = true;
    for (int round = 0; round < 30 && raceOk; ++round) {
        const int n = 1000;
        std::vector<long long> layers(n);
        long long txC2 = oh_tx_new();
        for (int i = 0; i < n; ++i) {
            layers[i] = test_sc_create("race", 0);
            oh_sc_attach_session(layers[i], 7);
            test_tx_crop(txC2, layers[i], 100 + i);
        }
        g_rs.clear();
        std::atomic<int> go { 0 };
        std::thread freer([&] {
            go = 1; while (go != 2) {}
            for (int i = n - 1; i >= 0; --i) oh_sc_free_if_ours(reinterpret_cast<void*>(layers[i]));
        });
        while (go != 1) {}
        go = 2;
        oh_tx_apply(txC2);
        freer.join();
        raceOk = rs_only_session(7);
    }
    g_quiet = false;
    check("R-ADP-066: apply racing a free on another thread reads no freed layer", raceOk);

    // Standalone FX_SURFACE_BLAST + Transaction.reparent() + nativeSetDefaultBufferSize (TikTok/ExoPlayer path)
    {
        g_lastSession = 7;
        long long svWin = test_sc_create("VRI[TikTok]", 0);
        oh_sc_attach_session(svWin, 7);
        long long svContainer = test_sc_create_flags("SurfaceView[TikTok]", svWin, 0x00080000 /* CONTAINER */);
        long long svOwnBlast = test_sc_create_sized("SurfaceView[TikTok](BLAST)", svContainer, kBlast, 1080, 1920);
        long long txInit = oh_tx_new();
        test_tx_pos(txInit, svContainer);
        test_tx_crop_at(txInit, svContainer, 0, 0, 1080, 1920);
        test_tx_relative(txInit, svContainer, svWin, -2);
        oh_tx_apply(txInit);
        // Unparented standalone BLAST created by player before reparent
        g_attachAnswer = 75;
        long long videoSc = test_sc_create_sized("ttmn_video", 0, kBlast, 576, 1024);
        void* videoAnw = oh_anw_from_surface_control(videoSc);
        check("standalone BLAST: gets its own dedicated B-4 layer window, never main window",
              videoAnw == &g_windows[75] && videoAnw != oh_wm_get_native_window(7));
        check("standalone BLAST: auto-hidden before reparent",
              !g_layers[75].visible);
        // Now reparent videoSc onto SurfaceView's BLAST layer (2-hop ancestor -> svContainer)
        long long txRep = oh_tx_new();
        test_tx_reparent(txRep, videoSc, svOwnBlast);
        oh_tx_apply(txRep);
        check("standalone BLAST reparent: resolves owner window and becomes visible with SurfaceView rect",
              oh_sc_owner_window(videoSc) == 7 && g_layers[75].visible && g_layers[75].w == 1080.0f
              && g_layers[75].h == 1920.0f && g_layers[75].z == -2);
        // Default buffer size update keeps layer valid and updates size
        test_sc_set_default_buf_size(videoSc, 720, 1280);
        // Reparent to null hides the detached video layer
        long long txDetach = oh_tx_new();
        test_tx_reparent(txDetach, videoSc, 0);
        oh_tx_apply(txDetach);
        check("standalone BLAST reparent(null): hides detached layer and clears owner",
              oh_sc_owner_window(videoSc) == -1 && !g_layers[75].visible);
        g_attachAnswer = -1;
        test_sc_release(videoSc);
        test_sc_release(svOwnBlast);
        test_sc_release(svContainer);
        test_sc_release(svWin);
    }

    printf("passed=%d failed=%d\n", passes, fails);
    return fails ? 1 : 0;
}
'''

# Part B: AOSP 17 android_view_Surface.cpp natives that take a handle.  guard: the patch must check ownership in the
# function before its first android:: cast.
# There is no "layout-safe" class any more (R-ADP-099): static_cast<ANativeWindow*>(Surface*) is NOT the identity.
# android::Surface is ANativeObjectBase<ANativeWindow, Surface, RefBase>; RefBase is polymorphic and so becomes the
# primary base, laid out first, and the cast adds its size (16 on arm64).  On an adapter window (an ANativeWindow at
# offset 0) every slot read through it is two off: perform -> dequeueBuffer (r11: SIGSEGV at 0x28 from
# Surface.setFrameRate, evidence/r11-c624-classify-20261122).  The seven natives once listed as layout-safe are guarded.
GUARDED = {
    'nativeRelease': 'ohOwnsSurface(nativeObject)', 'nativeIsValid': 'ohOwnsSurface(nativeObject)',
    'nativeIsConsumerRunningBehind': 'ohOwnsSurface(nativeObject)', 'nativeLockCanvas': 'ohOwnsSurface(nativeObject)',
    'nativeUnlockCanvasAndPost': 'ohOwnsSurface(nativeObject)', 'nativeAllocateBuffers': 'ohOwnsSurface(nativeObject)',
    'nativeCreateFromSurfaceControl': 'ohOwnsSurfaceControl(surfaceControlNativeObj)',
    'nativeGetFromSurfaceControl': 'ohOwnsSurfaceControl(surfaceControlNativeObj)',
    'nativeGetFromBlastBufferQueue': 'ohOwnsBlastBufferQueue(blastBufferQueueNativeObj)',
    'nativeReadFromParcel': 'ohOwnsSurface(nativeObject)', 'nativeWriteToParcel': 'ohOwnsSurface(nativeObject)',
    'nativeGetNextFrameNumber': 'ohOwnsSurface(nativeObject)', 'nativeSetScalingMode': 'ohOwnsSurface(nativeObject)',
    'nativeForceScopedDisconnect': 'ohOwnsSurface(nativeObject)',
    'nativeAttachAndQueueBufferWithColorSpace': 'ohOwnsSurface(nativeObject)', 'nativeDestroy': 'ohOwnsSurface(nativeObject)',
    'nativeGetWidth': 'ohOwnsSurface(nativeObject)', 'nativeGetHeight': 'ohOwnsSurface(nativeObject)',
    'nativeSetSharedBufferModeEnabled': 'ohOwnsSurface(nativeObject)', 'nativeSetAutoRefreshEnabled': 'ohOwnsSurface(nativeObject)',
    'nativeSetFrameRate': 'ohOwnsSurface(nativeObject)', 'nativeSetProducerThrottlingEnabled': 'ohOwnsSurface(nativeObject)',
    'nativeIsProducerThrottlingEnabled': 'ohOwnsSurface(nativeObject)',
}
LAYOUT_SAFE = ()   # see above: none (R-ADP-099)
NOT_A_HANDLE = ('nativeCreateFromSurfaceTexture',)   # takes a Java SurfaceTexture: covered by the SurfaceTexture patch hook
RECEIVER = re.compile(r'reinterpret_cast<Surface ?\*>\(nativeObject\)')
UNSAFE = re.compile(r'reinterpret_cast<(?:Surface|SurfaceControl|BLASTBufferQueue) ?\*>|sp<Surface> \w+\(reinterpret_cast')


def audit(patch_text):
    """{native: problem or ''} over the post-image of the patch hunks."""
    post, cur = [], None   # (the @@ header's function context, post-image text) per hunk (diff -p)
    for l in patch_text.splitlines():
        if l.startswith('@@'):
            if cur:
                post.append((cur[0], '\n'.join(cur[1])))
            cur = (l, [])
        elif cur is not None and l.startswith((' ', '+')) and not l.startswith('+++'):
            cur[1].append(l[1:])
    post.append((cur[0], '\n'.join(cur[1])))
    res = {}
    for name, guard in GUARDED.items():
        sig = re.compile(r'^static \w+ ?\*? ?%s\(' % name, re.M)
        hunk = [h for hdr, h in post if sig.search(h)] or [h for hdr, h in post if re.search(r'\b%s\(' % name, hdr)]
        if not hunk:
            res[name] = 'no hunk'
            continue
        body = hunk[0][sig.search(hunk[0]).start():] if sig.search(hunk[0]) else hunk[0]
        body = body[:m.start()] if (m := re.search(r'^\}', body, re.M)) else body
        g, u = body.find(guard), UNSAFE.search(body)
        res[name] = '' if g >= 0 and (u is None or g < u.start()) else ('guard missing' if g < 0 else 'guard after the cast')
        # the receiver too (R-ADP-099 review): a guard on the control / queue does not cover the jlong nativeObject the
        # same native casts -- copyFrom can pair an adapter window with an AOSP control.  Each receiver cast then needs
        # its own `ohOwnsSurface(nativeObject) ? nullptr :` (host_surface_jni_guards_test audits every cast in the file).
        if not res[name] and guard != 'ohOwnsSurface(nativeObject)':
            for c in RECEIVER.finditer(body):
                st = body[:c.start()]
                st = st[max(st.rfind(';'), st.rfind('{'), st.rfind('}')) + 1:]
                if not re.search(r'ohOwnsSurface\(nativeObject\) \? nullptr : $', st):
                    res[name] = 'receiver cast without ohOwnsSurface(nativeObject)'

    return res


def run(root, cxx):
    passed = failed = 0
    out = []
    sc, bbq, anw = ((root / p).read_text() for p in (SC_SRC, BBQ_SRC, ANW_SRC))
    # Part B
    res = audit((root / PATCH).read_text())
    for name, problem in res.items():
        if problem:
            failed += 1
            out.append('FAIL patch audit %s: %s' % (name, problem))
        else:
            passed += 1
    # Part C
    perf = anw[anw.find('int aanw_perform('):]   # (anw_write_nothing above has its own LOCK case: the "nothing" answer)
    lk = re.search(r'case NATIVE_WINDOW_LOCK: \{(.*?)\n        \}\n', perf, re.S)
    ul = re.search(r'case NATIVE_WINDOW_UNLOCK_AND_POST:(.*?)break;', perf, re.S)
    body = lk.group(1) if lk else ''
    z, c = body.find('if (out != nullptr) memset(out, 0, sizeof(*out));'), body.find('oh_cpu::lock(')
    if lk and 0 <= z < c and 'rc = 0;' not in body and ul and 'rc = oh_cpu::unlockAndPost(a, a->oh);' in ul.group(1):
        passed += 1
    else:
        failed += 1
        out.append('FAIL perform(LOCK / UNLOCK_AND_POST) must delegate to oh_cpu, LOCK zeroing the out-buffer first')
    # PR-B review B2 / B5: SurfaceControl.nativeSetRelativeLayer / nativeSetMatrix registered (AOSP 17 signatures)
    for name, sig in (('nativeSetRelativeLayer', '(JJJI)V'), ('nativeSetMatrix', '(JJFFFF)V')):
        if re.search(r'\{ "%s", "%s",\s*reinterpret_cast<void\*>\(SC_%s\) \}' % (name, re.escape(sig), name), sc):
            passed += 1
        else:
            failed += 1
            out.append('FAIL %s %s is not registered' % (name, sig))
    sess = (root / SESSION_H).read_text()
    for k in LAYER_BITS:
        a = re.search(r'^constexpr uint32_t %s = (.*);$' % k, sc, re.M)
        b = re.search(r'static constexpr uint32_t %s = (.*);$' % k, sess, re.M)
        if a and b and a.group(1) == b.group(1):
            passed += 1
        else:
            failed += 1
            out.append('FAIL the setLayerState bit %s differs between the SurfaceControl bridge and the session client' % k)
    # Part A
    if cxx is None:
        out.append('SKIP part A: no clang++ / g++')
        return passed, failed, out, True
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        objs = []
        bits = ''.join('constexpr uint32_t %s = %s;\n' % (k, re.search(r'static constexpr uint32_t %s = (.*);$' % k, sess, re.M).group(1))
                       for k in LAYER_BITS)
        main = re.sub(r'// @@LAYER_BITS.*?// LAYER_BITS@@\n', lambda _: bits, MAIN, flags=re.S)
        for n, text in zip(('sc', 'bbq', 'anw', 'main'), sources(sc, bbq, anw) + (main,)):
            (td / (n + '.cpp')).write_text(text)
            r = subprocess.run([cxx, '-std=c++17', '-c', '-w', str(td / (n + '.cpp')), '-o', str(td / (n + '.o'))],
                               capture_output=True, text=True)
            if r.returncode:
                out.append('FAIL compile %s:\n%s' % (n, r.stderr[-3000:]))
                return passed, failed + 1, out, False
            objs.append(str(td / (n + '.o')))
        r = subprocess.run([cxx] + objs + ['-o', str(td / 't'), '-lpthread'], capture_output=True, text=True)
        if r.returncode:
            out.append('FAIL link:\n' + r.stderr[-3000:])
            return passed, failed + 1, out, False
        r = subprocess.run([str(td / 't')], capture_output=True, text=True, timeout=60)
        for l in r.stdout.splitlines():
            if l.startswith('FAIL'):
                out.append(l)
            m2 = re.match(r'passed=(\d+) failed=(\d+)', l)
            if m2:
                passed += int(m2.group(1))
                failed += int(m2.group(2))
        if r.returncode and not any(l.startswith('FAIL') for l in r.stdout.splitlines()):
            failed += 1
            out.append('FAIL behaviour binary rc=%d %s' % (r.returncode, r.stderr[-500:]))
    return passed, failed, out, False


MUTATIONS = [
    ('F3: a 0x0 container place becomes a layer rect', SC_SRC, '        if ((p.hasCrop || p.hasPos) && effW > 0.0f && effH > 0.0f) {', '        if (true) {'),
    ('getFromBlastBufferQueue gives a child layer the window', BBQ_SRC,
     '    if (oh_adapter::RefuseChildLayer("getFromBlastBufferQueue", sc, name, session)) return nullptr;\n', ''),
    ('getSurface refusal returns null (transferFrom IAE)', BBQ_SRC,
     '        return env->NewObject(g_surfaceClass, g_surfaceCtor, static_cast<jlong>(0));\n', '        return nullptr;\n'),
    ('getSurface gives a child layer the window', BBQ_SRC,
     '    if (RefuseChildLayer("getSurface", sc, name, session)) {', '    if (false) {'),
    ('child predicate always false', SC_SRC, '    return sc->hasParent && !sc->sessionAttached && sc->layerAlias == 0;', '    return false;'),
    ('child predicate ignores the parent', SC_SRC, '    return sc->hasParent && !sc->sessionAttached && sc->layerAlias == 0;',
     '    return !sc->sessionAttached && sc->layerAlias == 0;'),
    ('Part 4: a stamped layer still counts as unbacked', SC_SRC, '    return sc->hasParent && !sc->sessionAttached && sc->layerAlias == 0;',
     '    return sc->hasParent && !sc->sessionAttached;'),
    ('Part 4: the stamp reaches only the given copy', SC_SRC, '        if (o->magic == kScMagic && o->identity == identity) o->layerAlias = alias;',
     '        if (o == sc) o->layerAlias = alias;'),
    ('Part 4: every copy release detaches', SC_SRC, '        if (o->magic == kScMagic && o->identity == sc->identity) return 0;', ''),
    ('Part 4: the GC free path never detaches', SC_SRC, '        DetachReleasedLayer(detachAlias, scName);\n        return true;', '        return true;'),
    ('Part 4 review 3: a copy of a non-live source', SC_SRC,
     '        if (g_live.count(src) == 0 || src->magic != kScMagic) {\n            SCB_LOGE(SCB_TAG ": copy of a SurfaceControl that is not live',
     '        if (src->magic != kScMagic) {\n            SCB_LOGE(SCB_TAG ": copy of a SurfaceControl that is not live'),
    ('Part 4 review 4: a second stamp overwrites', SC_SRC, '        if (o->magic == kScMagic && o->identity == identity && o->layerAlias > 0) return o->layerAlias == alias ? 0 : -2;\n', ''),
    ('Part 4 review 4: a non-BLAST layer stamped', SC_SRC, ' || sc->layerKind != kLayerBlast) return -1;', ') return -1;'),
    ('Part 4 review 5: the alias read without the liveness check', SC_SRC,
     '    return (g_live.count(sc) != 0 && sc->magic == kScMagic) ? sc->layerAlias : -1;', '    return (sc->magic == kScMagic) ? sc->layerAlias : -1;'),
    ('Part 4 review 5: the window target without the liveness check', SC_SRC,
     '    if (g_live.count(sc) == 0 || sc->magic != kScMagic) return -1;\n    if (session != nullptr) *session = sc->sessionId;',
     '    if (sc->magic != kScMagic) return -1;\n    if (session != nullptr) *session = sc->sessionId;'),
    ('Part 4: the parent identity not recorded', SC_SRC, '                sc->parentIdentity = p->identity;\n', ''),
    ('Part 3: no trigger', BBQ_SRC, '    if (tryLayer && width > 0 && height > 0 && oh_sc_is_unbacked_child(sc) && oh_sc_is_layer_blast(sc)) {', '    if (false) {'),
    ('Part 3: the trigger ignores the BLAST kind', BBQ_SRC, '&& oh_sc_is_unbacked_child(sc) && oh_sc_is_layer_blast(sc)) {',
     '&& oh_sc_is_unbacked_child(sc)) {'),
    ('Part 3: the trigger on every update', BBQ_SRC, '        tryLayer = identity != 0 && q->triedIdentity != identity;', '        tryLayer = identity != 0;'),
    ('Part 3: the default z ignores the container', SC_SRC, '    return (it != g_layerPlace.end() && it->second.hasZ) ? it->second.z : kApplicationMediaSublayer;',
     '    return kApplicationMediaSublayer;'),
    ('Part 3: the layer buffer size goes to the owner', BBQ_SRC, '    const int32_t geometryTarget = layerAlias > 0 ? layerAlias : session;',
     '    const int32_t geometryTarget = session;'),
    ('Part 3 review SF1: a refused stamp leaves our surface', BBQ_SRC, '                    oh_wm_detach_layer_surface_async(alias);\n', ''),
    ('Part 3 review SF1: a fresh queue does not re-send the size', BBQ_SRC, '    if ((sizeChanged || (layerAlias > 0 && newBinding)) && geometryTarget > 0',
     '    if (sizeChanged && geometryTarget > 0'),
    ('Part 3 review SF3: a tried layer tried again', BBQ_SRC, '                if (q != nullptr) q->triedIdentity = identity;\n', ''),
    ('Part 4 review SF1: the same alias refused', SC_SRC, 'return o->layerAlias == alias ? 0 : -2;', 'return -2;'),
    ('Part 4 review SF2: a setter reads a non-live layer', SC_SRC,
     '    return (sc != nullptr && g_live.count(sc) != 0 && sc->magic == kScMagic) ? sc : nullptr;',
     '    return (sc != nullptr && sc->magic == kScMagic) ? sc : nullptr;'),
    ('SF1: the replaced window given back under g_lock', BBQ_SRC,
     '        if (q != nullptr) replaced = CacheWindowLocked(q, w);\n    }\n    oh_anw_unref_counted(replaced);   // after g_lock',
     '        if (q != nullptr) { replaced = CacheWindowLocked(q, w); oh_anw_unref_counted(replaced); replaced = nullptr; }\n    }\n'
     '    oh_anw_unref_counted(replaced);   // after g_lock'),
    ('Part 4: the BLAST layer\'s own place used, not its container\'s', SC_SRC,
     '    auto box = layer->parentIdentity != 0 ? g_layerPlace.find(layer->parentIdentity) : g_layerPlace.end();',
     '    auto box = g_layerPlace.find(layer->identity);'),
    ('Part 4: the container geometry is not the layer\'s', SC_SRC,
     '                    : (IsUnbackedChild(sc) ? StampedChildLocked(sc->identity) : nullptr);', '                    : nullptr;'),
    ('Part 4: the container place is not kept', SC_SRC,
     '    if (g.hasPos) { p.hasPos = true; p.x = g.px; p.y = g.py; }\n', ''),
    ('Part 4 review 1: the container alpha written as the layer\'s own', SC_SRC,
     '        if (p.hasAlpha) { u.mask |= kLayerContainerAlpha; u.containerAlpha = p.alpha; }',
     '        if (p.hasAlpha) { u.mask |= kLayerAlpha; u.alpha = p.alpha; }'),
    ('Part 4 review 1: the container hide written as the layer\'s own', SC_SRC,
     '        if (p.hasVisible) { u.mask |= kLayerContainerVisible; u.containerVisible = p.visible; }',
     '        if (p.hasVisible) { u.mask |= kLayerVisible; u.visible = p.visible; }'),
    ('Part 4 review 2: the place kept per copy', SC_SRC,
     '            if (sc->hasParent && !sc->sessionAttached) KeepLayerStateLocked(sc->identity, g);',
     '            if (sc->hasParent && !sc->sessionAttached) KeepLayerStateLocked(reinterpret_cast<uint64_t>(sc), g);'),
    ('Part 3: a later container z is not applied', SC_SRC, '        if (p.hasZ) { u.mask |= kLayerSubLayer; u.subLayer = p.z; }\n', ''),
    ('Part 3 review NIT: a window z kept as a sublayer', SC_SRC,
     '            if (sc->hasParent && !sc->sessionAttached) KeepLayerStateLocked(sc->identity, g);',
     '            if (true) KeepLayerStateLocked(sc->identity, g);'),
    ('C478 (pre-991be57c): the stamp takes the identity it finds', SC_SRC,
     '        if (sc->identity != identity) return -1;   // another layer at the same address\n', '        identity = sc->identity;\n'),
    ('C478 SF1: the geometry target read by address', SC_SRC,
     '    return (g_live.count(sc) != 0 && sc->magic == kScMagic && sc->identity == identity) ? sc->layerAlias : -1;',
     '    return (g_live.count(sc) != 0 && sc->magic == kScMagic) ? sc->layerAlias : -1;'),
    ('C478 SF1: a gone layer sized as the owner window', BBQ_SRC, '    if (layerAlias < 0) return;\n', ''),
    ('C478: the stamp not bound to the identity the attach started for', SC_SRC,
     '        if (sc->identity != identity) return -1;   // another layer at the same address\n', ''),
    ('B2: a relative z to the owner window not kept', SC_SRC,
     '            auto& g = PendingFor(tx, sc);\n            g.hasLayer = true;\n            g.z = z;\n            return;\n', '            return;\n'),
    ('B2: relative to another window taken as the owner\'s', SC_SRC, '                && rel->identity == sc->ownerIdentity) {', ') {'),
    ('B2 review: the owner window matched by its session id', SC_SRC, '                && rel->identity == sc->ownerIdentity) {',
     '                && rel->sessionAttached && rel->sessionId == sc->ownerWindow) {'),
    ('B2: relative to its own parent refused', SC_SRC,
     '        if (rel != nullptr && sc->parentIdentity != 0 && rel->identity == sc->parentIdentity) return;\n', ''),
    ('B2: nativeSetRelativeLayer not registered', SC_SRC,
     '    { "nativeSetRelativeLayer", "(JJJI)V",\n      reinterpret_cast<void*>(SC_nativeSetRelativeLayer) },\n', ''),
    ('B5: nativeSetMatrix not registered', SC_SRC, '    { "nativeSetMatrix", "(JJFFFF)V",\n      reinterpret_cast<void*>(SC_nativeSetMatrix) },\n', ''),
    ('B5: the scale not applied', SC_SRC,
     '            u.w = effW * p.sx;\n            u.h = effH * p.sy;', '            u.w = effW;\n            u.h = effH;'),
    ('B5: a skew applied', SC_SRC, 'if (dtdx == 0.0f && dtdy == 0.0f && std::isfinite(dsdx)', 'if (std::isfinite(dsdx)'),
    ('B5: merge drops the matrix', SC_SRC, '        if (src.hasMatrix) {\n            dst.hasMatrix = true;', '        if (false) {\n            dst.hasMatrix = true;'),
    ('B4: no replay at the stamp', SC_SRC, '    if (replay.mask != 0) {', '    if (false) {'),
    ('B4: a container alpha before the stamp not kept', SC_SRC, '    if (g.hasAlpha) { p.hasAlpha = true; p.alpha = g.alpha; }\n', ''),
    ('B4: state kept only once stamped', SC_SRC, '            if (sc->hasParent && !sc->sessionAttached) KeepLayerStateLocked(sc->identity, g);',
     '            if (sc->layerAlias > 0) KeepLayerStateLocked(sc->identity, g);'),
    ('B4: two updates per layer surface and apply', SC_SRC,
     '                    if (c.layer && c.sessionId == lc.sessionId) { c.ls = lc.ls; merged = true; }', '                    (void)c;'),
    ('B4: the BLAST layer\'s own state not in its update', SC_SRC,
     '        if (own->second.hasVisible) { u.mask |= kLayerVisible; u.visible = own->second.visible; }\n', ''),
    ('B3/B4: a mask bit differs from the session client\'s', SC_SRC, 'constexpr uint32_t kLayerAlpha = 1u << 4;', 'constexpr uint32_t kLayerAlpha = 1u << 6;'),
    ('Part 4: a stamped layer gets the owner window', ANW_SRC, '    if (kind == 1) {\n        void* lw', '    if (false) {\n        void* lw'),
    ('attach does not record', SC_SRC, '    sc->sessionAttached = true;\n', ''),
    ('create does not record the parent', SC_SRC, '    sc->hasParent     = parent != 0;\n', ''),
    ('B-4 line every time', BBQ_SRC, '    if (first) {\n        LOGW(BBQ_TAG ": [PARTIAL] B-4', '    if (true) {\n        LOGW(BBQ_TAG ": [PARTIAL] B-4'),
    ('B-4 phase 0: owner from the guess', SC_SRC,
     '                sc->ownerWindow = p->ownerWindow;', '                sc->ownerWindow = sc->sessionId;'),
    ('B-4 phase 0: owner from the parent session (unattached parent: its guess)', SC_SRC,
     '                sc->ownerWindow = p->ownerWindow;', '                sc->ownerWindow = p->sessionId;'),
    ('B-4 phase 0: foreign parent read', SC_SRC,
     '            if (g_live.count(p) != 0 && p->magic == kScMagic) {', '            if (true) {'),
    ('B-4 phase 0: attach does not set the owner', SC_SRC, '    sc->ownerWindow = sessionId;\n', ''),
    ('B-4 phase 0: BLAST read as container', SC_SRC, '        case kFxSurfaceBlast: return kLayerBlast;', '        case kFxSurfaceBlast: return kLayerContainer;'),
    ('B-4 phase 0: kind ignores FX_SURFACE_MASK (R2)', SC_SRC, '    switch (flags & kFxSurfaceMask) {', '    switch (flags) {'),
    ('B-4 phase 0: unknown kind maps to BLAST (R9)', SC_SRC, '        default: return kLayerOther;', '        default: return kLayerBlast;'),
    ('B-4 phase 0: parent read without the live set (R4)', SC_SRC,
     '            if (g_live.count(p) != 0 && p->magic == kScMagic) {', '            if (p->magic == kScMagic) {'),
    ('B-4 phase 0: is_layer_blast skips the live set (R6)', SC_SRC,
     '    return (g_live.count(sc) != 0 && sc->magic == kScMagic && sc->layerKind == kLayerBlast) ? 1 : 0;',
     '    return (sc->magic == kScMagic && sc->layerKind == kLayerBlast) ? 1 : 0;'),
    ('B-4 phase 0: fails open (guess counted as resolved)', SC_SRC, '    sc->ownerResolved = false;\n', '    sc->ownerResolved = true;\n'),
    ('B-4 phase 0: resolved bit not inherited', SC_SRC, '                sc->ownerResolved = p->ownerResolved;', '                sc->ownerResolved = true;'),
    ('B-4 phase 0: attach does not resolve', SC_SRC, '    sc->ownerResolved = true;\n    sc->ownerIdentity = sc->identity;\n    return 0;', '    sc->ownerIdentity = sc->identity;\n    return 0;'),
    ('B-4 phase 0: export ignores the resolved bit', SC_SRC,
     '    return (g_live.count(sc) != 0 && sc->magic == kScMagic && sc->ownerResolved) ? sc->ownerWindow : -1;',
     '    return (g_live.count(sc) != 0 && sc->magic == kScMagic) ? sc->ownerWindow : -1;'),
    ('B-4 phase 0: owner of a foreign handle', SC_SRC,
     '    return (g_live.count(sc) != 0 && sc->magic == kScMagic && sc->ownerResolved) ? sc->ownerWindow : -1;', '    return sc->ownerResolved ? sc->ownerWindow : -1;'),
    ('R-ADP-066: apply dereferences a released key', SC_SRC,
     '            if (key != nullptr && g_live.count(key) != 0 && key->magic == kScMagic && key->identity == identity) {',
     '            if (key != nullptr) {'),
    ('R-ADP-066: liveness by magic only', SC_SRC,
     '            if (key != nullptr && g_live.count(key) != 0 && key->magic == kScMagic && key->identity == identity) {',
     '            if (key != nullptr && key->magic == kScMagic && key->identity == identity) {'),
    ('R-ADP-066: hint identity not checked (reused address)', SC_SRC,
     '            if (key != nullptr && g_live.count(key) != 0 && key->magic == kScMagic && key->identity == identity) {',
     '            if (key != nullptr && g_live.count(key) != 0 && key->magic == kScMagic) {'),
    ('R-ADP-066: no live-copy fallback', SC_SRC,
     '                for (OhSurfaceControl* o : g_live) {', '                for (OhSurfaceControl* o : std::unordered_set<OhSurfaceControl*>{}) {'),
    ('R-ADP-066: setters key by the pointer, not the layer', SC_SRC,
     '    auto& g = tx->pending[sc->identity];', '    auto& g = tx->pending[reinterpret_cast<uintptr_t>(sc)];'),
    ('R-ADP-066: merge replaces the destination entry wholesale', SC_SRC,
     '        if (src.hint != nullptr) dst.hint = src.hint;   // a hint only: apply re-checks it\n',
     '        dst = src;\n        continue;\n'),
    ('R-ADP-066: merge drops the source entries', SC_SRC,
     '        auto& dst = tx->pending[entry.first];   // same layer (identity), R-ADP-066',
     '        PendingGeometry scratch; auto& dst = scratch;'),
    ('R-ADP-066: apply without the lock (P5)', SC_SRC,
     '        std::lock_guard<std::mutex> lock(g_liveLock);\n        commits.reserve', '        commits.reserve'),
    ('R-ADP-066: apply does not clear (P6)', SC_SRC, '        tx->pending.clear();\n    }\n    for (const auto& note', '    }\n    for (const auto& note'),
    ('R-ADP-066: no-session layer not skipped (P7)', SC_SRC, '            if (sc->sessionId <= 0) continue;\n', ''),
    ('R-ADP-066: merge conflict, the destination wins (review #96 N5)', SC_SRC,
     '        if (src.hasRect) {', '        if (src.hasRect && !dst.hasRect) {'),
    ('R-ADP-066: merge drops alpha (review #96 N3)', SC_SRC, '            dst.alpha = src.alpha;\n', ''),
    ('R-ADP-066: merge drops visibility', SC_SRC, '            dst.visible = src.visible;\n', ''),
    ('R-ADP-066: merge conflict on alpha, the destination wins', SC_SRC, '        if (src.hasAlpha) {', '        if (src.hasAlpha && !dst.hasAlpha) {'),
    ('R-ADP-066: setPosition drops x (review #96 P1b)', SC_SRC,
     '    g.hasRect = true;\n    g.x = x;\n    g.y = y;', '    g.hasRect = true;\n    g.y = y;'),
    ('R-ADP-066: crop drops y', SC_SRC, '    g.y = static_cast<float>(t);\n', ''),
    ('R-ADP-066: setPosition without the layer size (P1)', SC_SRC,
     '        g.w = static_cast<float>(sc->width);\n', ''),
    ('child geometry applied to the window', SC_SRC, '            if (IsUnbackedChild(sc)) {\n                if (!sc->geometryNoted) {',
     '            if (false) {\n                if (!sc->geometryNoted) {'),
    ('child geometry line every time', SC_SRC, '            if (!sc->geometryNoted) {', '            if (true) {'),
    ('anw from SC ignores child layers', ANW_SRC, '    if (kind == 2) {', '    if (false) {'),
    ('get_window skips the queue check', BBQ_SRC,
     '        oh_adapter::OhBlastQueue* q = oh_adapter::AsQueueLocked(bbq);\n        if (q == nullptr) return nullptr;\n        sc = q->sc;',
     '        auto* q = reinterpret_cast<oh_adapter::OhBlastQueue*>(bbq);\n        sc = q->sc;'),
    ('patch: nativeDestroy unguarded', PATCH, '+    if (ohOwnsSurface(nativeObject)) return;\n     sp<Surface> surface(reinterpret_cast<Surface*>(nativeObject));\n     surface->destroy();',
     '     sp<Surface> surface(reinterpret_cast<Surface*>(nativeObject));\n     surface->destroy();'),
    ('patch: nativeSetFrameRate unguarded (R-ADP-099)', PATCH,
     '+    if (ohOwnsSurface(nativeObject)) {\n+        if (!ValidateFrameRate(frameRate,',
     '+    if (ohOwnsSurfaceX(nativeObject)) {\n+        if (!ValidateFrameRate(frameRate,'),
    ('patch: nativeGetFromSurfaceControl casts an adapter receiver (R-ADP-099)', PATCH,
     '+    Surface* self(ohOwnsSurface(nativeObject) ? nullptr : reinterpret_cast<Surface *>(nativeObject));',
     '+    Surface* self(reinterpret_cast<Surface *>(nativeObject));'),
    ('patch: BBQ guard after the cast', PATCH,
     '+    if (ohOwnsBlastBufferQueue(blastBufferQueueNativeObj)) {', '+    if (ohOwnsBlastBufferQueueX(blastBufferQueueNativeObj)) {'),
    ('perform LOCK no longer zeroes the out-buffer first', ANW_SRC, '            if (out != nullptr) memset(out, 0, sizeof(*out));\n            const int32_t outstanding', '            const int32_t outstanding'),
    ('perform UNLOCK_AND_POST back to 0', ANW_SRC, '            rc = oh_cpu::unlockAndPost(a, a->oh);', '            rc = 0;'),
]


def main():
    cxx = shutil.which('clang++') or shutil.which('g++')
    if '--require-cxx' in sys.argv and cxx is None:
        print('host_surface_blast_test: no C++ compiler')
        return 3
    passed, failed, out, skipped = run(ROOT, cxx)
    for l in out:
        print(l)
    print('passed=%d failed=%d' % (passed, failed))
    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (SC_SRC, BBQ_SRC, ANW_SRC, PATCH, SESSION_H):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                p2, f2, o2, _ = run(td, cxx)
                killed = f2 > 0
                survived += 0 if killed else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if killed else 'SURVIVED', name,
                                            ('  <- ' + o2[0].splitlines()[0][:100]) if o2 else ''))
        print('mutations: %d survived' % survived)
        failed += survived
    print('host_surface_blast_test:', 'PASS' if failed == 0 else 'FAIL', '(part A skipped)' if skipped else '')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
