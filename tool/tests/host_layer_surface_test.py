#!/usr/bin/env python3
"""Host test of B-4 Phase 1 Part 1 (PHASE1-DESIGN.md): layer surfaces in OhSceneSessionClient and the one root-child
order model (root_child_order.h) that every insert / reorder under a session's RSRootNode takes its index from.

The client's functions are the real ones: oh_scene_session_client.h (its OH includes swapped for stubs) and the
functions below, cut by name from oh_scene_session_client.cpp, compiled against a simulated RS node tree that applies
every AddChild(parent, child, index) / RemoveChild / DestroyNode / SetVisible / SetBounds it receives.  After every
step the test checks the simulated root's children against the order it expects AND against rootOrderLocked(), so a
node placed by hand-counted indices or a model that drifts from RS both fail.

Scenarios: layers below (subLayer < 0, creation order) and above (>= 0) the root window's hwui node; a task window's
layer inside the task window's group; the ROOT dim right below a window's group (its layers included);
moveTaskWindowToTop of the root window and of a task window carries the layers and the dim; the root window in the
middle of the window order (rootWindowPos) followed by a detach below it; setTaskWindowVisible on a window hides its
layers, a layer alias is shown only while its owner is, a layer attached under a hidden owner starts hidden;
detachTaskWindow refuses a layer alias, takes the window's layers first (RemoveChild -> Destroy, then the window, one
flush, then the layers' windows abandoned) and retargets the dim to the window above; detachLayerSurface once (a
second call is a no-op); an unknown owner, a layer alias as owner, an empty size attach nothing; destroyChildNode
removes layers before the task windows, the hwui node and the root and abandons every layer window; onUpdateRect
leaves layer bounds alone; no layer touches the last-session hint; a layer's ANativeWindow is never its owner's; the
alias resolves through getChildNodeId; createSurfaceNode failure attaches nothing.
D-1: no ability bg alpha command is ever sent (RS starts every surface node at 0; PR #142 review), checked over the
whole run.  A layer's producer window is abandoned before its node is removed.
D-4 switch (b4_layer_switch.h, through the real readParam call sites): persist.oh_adapter.b4layer=off and the app's
package in persist.oh_adapter.b4layer.off give -1 with nothing sent to RS and one "[B-4] attachLayerSurface <pkg>
<name> placement=... switch=off ..." W line; another package attaches; the session's bundleName is the package.
Operation order (PR #142 review, Master B1 / Copilot S1): scheduled interleavings on real threads, a hook in the fake RS
transport starting the second operation in the middle of the first one's RS commands and giving it 1 s to finish:
(R1) a new attach during the detach of the owner's last below-layer -- the attach waits, the final state is one
below-layer in model order in RS; (R2) the owner window's detach during its last layer's detach -- it waits, and no command
reaches the owner's node after its destroy; (R3) the owner window's detach during an attach of its layer -- same.
(R5) a session teardown during attachTaskWindow -- the attach re-validates under rsOrder, refuses, and sends nothing
to the torn-down root; (R6) the same during createChildNode -- no root is created, the child node is destroyed.  A layer
window is flagged abandoned under rsOrder and its producer is disconnected only after rsOrder is released: the test
maps every rsOrder lock onto a TrackedMutex that keeps a thread-local held count, and the fake disconnect counts a call
made while its thread holds any rsOrder (checked after detachTaskWindow, detachLayerSurface and destroyChildNode).  childListedLocked is false for a detached layer
(getOhNativeWindow's orphan guard).
PR-A (B-4 pre-caller gate): a layer node gets FrameGravity RESIZE (9) at attach; every detach path calls the layer
producer's DisconnectStrictly before the window disconnect, both outside rsOrder.  setDim / removeDim are compiled
for real (connectSubSession / disconnect / show / updateInputTruth are test fakes that create / tear down sub
records): (D1) a ROOT dim is placed right below its window's group, its colour sent, and removed; (D2) a dim placed
by another setDim while a SUB setDim waits for SceneBoard -- the waiting one re-decides under rsOrder, places nothing
and disconnects its own sub; (D3) the dim sub session torn down before the placement -- refused, nothing added under
the dead root; (D4) a removeDim during setDim's properties waits, no property reaches a destroyed node; (D5) a
task-window detach during onUpdateRect's bounds waits, no bounds reach a destroyed node; (D9) the dim sub session's
id maps to a different record (as a main or as a sub of the same parent) -- setDim, and removeDim called directly,
clean only the record bound at placement: the replacement is neither disconnected nor touched.  Static: every shim operation that
touches the OH window after a layer is abandoned (dequeue, queue, cancel, perform, setSwapInterval) answers -ENODEV
first.
PR-B review B3 / B4: a layer surface's state from the SurfaceControl side is one ordered, versioned operation
(setLayerState, and its C face oh_wm_set_layer_state) -- bounds, the container factors, the z re-placed, the layer's own
alpha / visibility, only changed values sent; an update not newer than the last applied (a stale replay) is dropped
whole.  Transaction bounds (oh_rs_set_layer_bounds -> setWindowBounds) and setLayerState hold rsOrder with the window
resolved again: a layer's detach, and its owner's teardown, scheduled into the bounds call wait, and nothing reaches the
node after its destroy; afterwards both are refused.
Surface design F3 invariant (westlake 6b80c26, WESTLAKE-DAILY-20261121 card B3): setWindowBounds refuses an empty rect
(0, negative, NaN or inf in w or h) for a window's content node and a layer alike -- -2, no bounds and no frame command,
the layer's recorded rect unchanged, the refusal said once per window in the format the board check pairs with the
ENTER trace (pinned whole) -- and a non-empty rect still lands.  setLayerState (the other writer of a layer node's
bounds) drops an empty rect and applies the rest of the update, said once per layer.  A window without a node answers
-1 first and keeps its line; a content node made again by createChildNode gets a new one (PR #195 review S1, N1-N4).

--selftest-mutations applies source mutations; each must fail a check.  Needs clang++ or g++ (exit 3 with
--require-cxx when there is none, else SKIP).
Run: python3 tool/tests/host_layer_surface_test.py [--selftest-mutations] [--require-cxx]
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import os  # noqa: E402  (T194)
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
WIN = 'src/framework/app-bridge/window/jni/'
CPP, HDR, MODEL = WIN + 'oh_scene_session_client.cpp', WIN + 'oh_scene_session_client.h', WIN + 'root_child_order.h'
SWITCH = WIN + 'b4_layer_switch.h'
ANW = 'src/framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp'

FUNCS = ['getInstance', 'find', 'take', 'isAlias', 'resolveWindow', 'rootOrderLocked', 'windowVisibilityLocked',
         'takeLayersLocked', 'destroyLayerNodes', 'releaseLayers', 'applyRootSteps',
         'attachSurfaceNode',
         'destroyChildNode', 'attachTaskWindow', 'attachLayerSurface', 'detachLayerSurface', 'detachTaskWindow',
         'setTaskWindowVisible', 'moveTaskWindowToTop', 'reinsertRootDim', 'getChildNodeId', 'getOhNativeWindow',
         'onUpdateRect', 'resolveWindowOrdered', 'recordOfAlias',
         'childListedLocked', 'markLayerWindowsAbandoned', 'disconnectLayerWindows', 'createChildNode', 'setDim',
         'removeDim', 'takeIf', 'disconnectDimSub', 'setProducerBufferGeometry', 'setWindowVisible', 'setWindowAlpha',
         'windowAlphaLocked', 'setLayerState', 'setWindowBounds']


def block(text, start):
    """The text from regex `start` to the brace that closes the first { after it."""
    m = re.search(start, text, re.M)
    if not m:
        raise SystemExit('not found in source: %s' % start)
    i = text.index('{', m.end())
    depth = 0
    for j in range(i, len(text)):
        depth += {'{': 1, '}': -1}.get(text[j], 0)
        if depth == 0:
            return text[m.start():j + 1] + '\n'
    raise SystemExit('unbalanced: %s' % start)


PRELUDE = r'''
#include <condition_variable>
#include <deque>
#include <thread>
#include <cmath>
#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <cstdarg>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>
typedef void JavaVM; typedef void* jobject;
// rsOrder in the test: a std::mutex that counts, per thread, how many rsOrder this thread holds (the fake disconnect
// reads it; portable, unlike try_lock on a mutex the calling thread already owns)
extern thread_local int t_rsOrderHeld;
struct TrackedMutex {
    std::mutex mu;
    void lock() { mu.lock(); ++t_rsOrderHeld; }
    void unlock() { --t_rsOrderHeld; mu.unlock(); }
    bool try_lock() { if (mu.try_lock()) { ++t_rsOrderHeld; return true; } return false; }
};
namespace OHOS {
template <class T> struct sptr {
    T* p = nullptr;
    sptr() = default;
    sptr(std::nullptr_t) {}
    sptr(T* x) : p(x) {}
    T* operator->() const { return p; }
    T* GetRefPtr() const { return p; }
    bool operator==(std::nullptr_t) const { return p == nullptr; }
    bool operator!=(std::nullptr_t) const { return p != nullptr; }
};
struct IRemoteObject { struct DeathRecipient {}; };
struct Surface { uint64_t id; uint64_t GetUniqueId() const { return id; } int DisconnectStrictly(); };
namespace Rosen {
struct WindowSessionProperty { void SetSubWindowZLevel(int32_t) {} };
enum class WMError : int32_t { WM_OK = 0 };
enum class WSPropertyChangeAction : uint64_t { ACTION_UPDATE_SUB_WINDOW_Z_LEVEL = 1 };
struct ISession {
    WMError UpdateSessionPropertyByAction(const sptr<WindowSessionProperty>&, WSPropertyChangeAction) { return WMError::WM_OK; }
};
struct ISceneSessionManager {};
enum class Gravity : int32_t { DEFAULT = 0, RESIZE = 9 };
enum class WSError : int32_t { WS_OK = 0, WS_ERROR_INVALID_SESSION = 3, WS_ERROR_NULLPTR = 5 };
}
}
struct OHNativeWindow;
'''

GLUE = r'''
#include <set>
#include <functional>
extern "C" void test_log(const char* lvl, const char* fmt, ...);
std::string g_paramMain, g_paramOff;
// One-shot hook: runs at the start of the fake RS op `g_hookOp` on node `g_hookNode`.
std::function<void()> g_hook;
std::string g_hookOp;
uint64_t g_hookNode = 0;
static void fireHook(const char* op, uint64_t n) {   // g_hookNode 0: any node
    if (g_hook && (g_hookNode == 0 || g_hookNode == n) && g_hookOp == op) { auto h = std::move(g_hook); g_hook = nullptr; h(); }
}
std::map<uint64_t, int> g_gravity;
int32_t g_nextSubId = 5000, g_lastSubId = 0;
#define LOGI(...) test_log("I", __VA_ARGS__)
#define LOGW(...) test_log("W", __VA_ARGS__)
#define LOGE(...) test_log("E", __VA_ARGS__)
#define LOGD(...) test_log("D", __VA_ARGS__)
#define OH_BR_IPC_SCOPE(...) do {} while (0)
// ---- simulated RS ----
struct RsSim {
    std::map<uint64_t, std::vector<uint64_t>> kids;
    std::set<uint64_t> destroyed;
    std::map<uint64_t, bool> visible;
    std::map<uint64_t, int> boundsCalls;
    std::vector<std::string> ops;
    int flushes = 0;
    uint64_t nextId = 1000;
    std::map<uint64_t, int> bgAlpha;
    int bgAlphaCalls = 0;
    std::map<uint64_t, float> alpha;
    std::map<uint64_t, std::vector<float>> rect;   // the last bounds sent per node (x, y, w, h)
    std::map<uint64_t, int> frameCalls;            // F3 review N1: frames counted apart (not in ops)
};
RsSim g_rs;
std::vector<void*> g_abandoned;
std::vector<void*> g_released;
bool g_failCreate = false;
namespace oh_shim {
inline std::string N(uint64_t n) { return std::to_string(n); }
void OhRsAddChild(uint64_t p, uint64_t c, int32_t idx) {
    fireHook("add", c);
    auto& v = g_rs.kids[p];
    if (idx < 0 || static_cast<size_t>(idx) > v.size()) v.push_back(c); else v.insert(v.begin() + idx, c);
    g_rs.ops.push_back("add " + N(c) + "@" + std::to_string(idx));
}
void OhRsRemoveChild(uint64_t p, uint64_t c) {
    fireHook("remove", c);
    auto& v = g_rs.kids[p];
    auto it = std::find(v.begin(), v.end(), c);
    if (it != v.end()) v.erase(it); else g_rs.ops.push_back("BADREMOVE");
    g_rs.ops.push_back("remove " + N(c));
}
void OhRsDestroyNode(uint64_t n) { g_rs.destroyed.insert(n); g_rs.ops.push_back("destroy " + N(n)); }
void OhRsSetBounds(uint64_t n, float x, float y, float w, float h) {
    fireHook("bounds", n); g_rs.boundsCalls[n]++; g_rs.ops.push_back("bounds " + N(n)); g_rs.rect[n] = {x, y, w, h};
}
void OhRsSetFrame(uint64_t n, float, float, float, float) { fireHook("frame", n); g_rs.frameCalls[n]++; }
void OhRsSetFrameGravity(uint64_t n, int32_t g) { g_gravity[n] = g; g_rs.ops.push_back("gravity " + N(n) + "=" + std::to_string(g)); }
void OhRsCreateCanvasNode(uint64_t n) { fireHook("canvas", n); g_rs.ops.push_back("canvas " + N(n)); }
void OhRsSetBackgroundBlurRadius(uint64_t n, float) { fireHook("blur", n); g_rs.ops.push_back("blur " + N(n)); }
void OhRsSetBackgroundColor(uint64_t n, uint32_t) { g_rs.ops.push_back("color " + N(n)); }
void OhRsSetVisible(uint64_t n, bool v) { g_rs.visible[n] = v; g_rs.ops.push_back("visible " + N(n)); }
void OhRsSetAlpha(uint64_t n, float a) { g_rs.alpha[n] = a; g_rs.ops.push_back("alpha " + N(n)); }
void OhRsFlush() { g_rs.flushes++; g_rs.ops.push_back("flush"); }
uint64_t GenerateNodeId() { return ++g_rs.nextId; }
void OhRsCreateRootNode(uint64_t n) { g_rs.ops.push_back("createroot " + N(n)); }
void OhRsAttachRootToSurface(uint64_t root, uint64_t window) { g_rs.kids[window].push_back(root); }
void OhRsSetRootEnableRender(uint64_t, bool) {}
void OhRsSetAbilityBgAlpha(uint64_t n, uint8_t a) {
    g_rs.bgAlpha[n] = a; g_rs.bgAlphaCalls++; g_rs.ops.push_back("bgalpha " + N(n) + "=" + std::to_string(a));
}
}
extern "C" OHNativeWindow* CreateNativeWindowFromSurface(void* p) { return reinterpret_cast<OHNativeWindow*>(p); }
extern "C" int32_t OH_NativeWindow_NativeObjectUnreference(void*) { return 0; }
extern "C" struct ANativeWindow* oh_anw_wrap(OHNativeWindow*) { return reinterpret_cast<ANativeWindow*>(new int(7)); }
extern "C" int oh_anw_try_release(struct ANativeWindow* a) { g_released.push_back(a); return 1; }
std::function<void()> g_onSetDims;   // runs inside the resize, outside every lock (the client calls it unlocked)
extern "C" int oh_anw_set_buffers_dimensions(struct ANativeWindow*, int, int) { if (g_onSetDims) g_onSetDims(); return 0; }
extern "C" void oh_anw_mark_abandoned(struct ANativeWindow* a) { g_abandoned.push_back(a); g_rs.ops.push_back("abandon"); }
// The disconnect must not run under any rsOrder (it can wait on the producer's mutex).
thread_local int t_rsOrderHeld = 0;
int g_disconnectUnderOrder = 0;
std::vector<void*> g_disconnected;
extern "C" void oh_anw_abandon(struct ANativeWindow* a) {
    if (t_rsOrderHeld > 0) ++g_disconnectUnderOrder;
    g_disconnected.push_back(a);
    g_rs.ops.push_back("disconnect");
}
// B-4 Part 5: which windows are counted, and when the session's reference goes
std::vector<void*> g_marked;
std::vector<void*> g_unref;
int g_unrefUnderOrder = 0;
// a layer window's count as the shim keeps it (oh_anw_mark_layer: the session's reference)
std::map<void*, int> g_cnt;
std::set<void*> g_freed;
extern "C" void oh_anw_mark_layer(struct ANativeWindow* a) { g_marked.push_back(a); g_cnt[a] = 1; }
extern "C" void oh_anw_ref_counted(void* a) { if (g_cnt.count(a) && !g_freed.count(a)) g_cnt[a]++; }
extern "C" void oh_anw_unref_counted(void* a) {
    if (t_rsOrderHeld > 0) ++g_unrefUnderOrder;
    g_unref.push_back(a);
    g_rs.ops.push_back("unref");
    if (g_cnt.count(a) && !g_freed.count(a) && --g_cnt[a] == 0) g_freed.insert(a);
}
std::set<uint64_t> g_strictFail;   // producers whose strict disconnect is refused
std::mutex g_strictGate;          // B-4 Part 4: held by the test while a detach must block in the producer
std::atomic<bool> g_strictGated{false};
int OHOS::Surface::DisconnectStrictly() {
    if (g_strictGated.load()) { std::lock_guard<std::mutex> l(g_strictGate); }
    if (t_rsOrderHeld > 0) ++g_disconnectUnderOrder;
    g_rs.ops.push_back("strict " + std::to_string(id));
    return g_strictFail.count(id) ? -1 : 0;
}
namespace oh_adapter {
using OHOS::Rosen::WSError;
std::atomic<int32_t> g_lastAttachedSession{0};
bool OhSceneSessionClient::createSurfaceNode(int32_t, const std::string&, uint64_t& outNodeId,
                                             OHOS::sptr<OHOS::Surface>& outProducer) {
    if (g_failCreate) return false;
    fireHook("create", g_rs.nextId + 1);
    outNodeId = ++g_rs.nextId;
    outProducer = new OHOS::Surface{outNodeId};
    return true;
}
void OhSceneSessionClient::reportLayoutSize(const RecordPtr&, int32_t, int32_t) {}
std::string OhSceneSessionClient::readParam(const char* key) {
    return std::string(key) == kB4LayerParam ? g_paramMain : std::string(key) == kB4LayerOffParam ? g_paramOff : "?";
}
int32_t OhSceneSessionClient::updateSessionRect(int32_t, int32_t, int32_t, int32_t, int32_t) { return 0; }
using OHOS::Rosen::WMError;
using OHOS::Rosen::WSPropertyChangeAction;
// SceneBoard-facing calls of setDim / removeDim: fakes that create / tear down sub records like the real ones do
OhMainSessionResult OhSceneSessionClient::connectSubSession(int32_t parent, bool, bool, const std::string&, int32_t,
        int32_t, int32_t w, int32_t h, JavaVM*, jobject, bool, int32_t z, uint32_t, int32_t) {
    auto rec = std::make_shared<SessionRecord>();
    const int32_t pid = g_nextSubId++;
    rec->persistentId = pid; rec->isSub = true; rec->parentPersistentId = parent; rec->subZLevel = z;
    rec->width = w; rec->height = h;
    rec->windowNodeId = ++g_rs.nextId; rec->rootNodeId = ++g_rs.nextId; rec->childNodeId = ++g_rs.nextId;
    rec->producer = new OHOS::Surface{rec->childNodeId};
    g_rs.kids[rec->windowNodeId].push_back(rec->rootNodeId);
    g_rs.kids[rec->rootNodeId].push_back(rec->childNodeId);
    { std::lock_guard<std::mutex> l(tableMutex_); sessions_[pid] = rec; }
    g_lastSubId = pid;
    fireHook("connect", 0);
    OhMainSessionResult r; r.persistentId = pid; r.valid = true; return r;
}
void OhSceneSessionClient::disconnectTaken(int32_t pid, const RecordPtr& rec) {
    g_rs.ops.push_back("session-gone " + std::to_string(pid)); destroyChildNode(rec);
}
void OhSceneSessionClient::disconnect(int32_t pid) {
    RecordPtr rec = take(pid);
    if (rec != nullptr) { disconnectTaken(pid, rec); }
}
int32_t OhSceneSessionClient::show(int32_t) { return 0; }
int32_t OhSceneSessionClient::updateInputTruth(int32_t, bool, const int32_t*, int32_t) { fireHook("input", 0); return 0; }
'''

MAIN = r'''
#include <set>
using namespace oh_adapter;
#include <thread>
#include <functional>
#include <condition_variable>
#include <chrono>
static int g_pass = 0, g_fail = 0;
static std::vector<std::string> g_wlog;
extern std::function<void()> g_hook;
extern std::string g_hookOp;
extern uint64_t g_hookNode;
extern int g_disconnectUnderOrder;
extern std::vector<void*> g_marked;
extern std::map<void*, int> g_cnt;
extern std::set<void*> g_freed;
extern std::function<void()> g_onSetDims;
extern std::set<uint64_t> g_strictFail;
extern "C" void oh_anw_unref_counted(void* a);
extern std::mutex g_strictGate;
extern std::atomic<bool> g_strictGated;
extern "C" void oh_wm_detach_layer_surface_async(int32_t alias);
extern "C" void oh_rs_set_layer_visible(int32_t sessionId, int32_t visible);
extern "C" void oh_rs_set_layer_alpha(int32_t sessionId, float alpha);
extern "C" void oh_rs_set_layer_bounds(int32_t sessionId, float x, float y, float w, float h);
extern "C" int32_t oh_wm_set_layer_state(int32_t alias, uint64_t version, uint32_t mask, float x, float y, float w, float h,
                                         float containerAlpha, int32_t containerVisible, int32_t subLayer, float alpha,
                                         int32_t visible);
extern std::vector<void*> g_unref;
extern int g_unrefUnderOrder;
extern std::map<uint64_t, int> g_gravity;
extern int32_t g_lastSubId;
extern std::vector<void*> g_disconnected;
// At (op, node) the hook starts `second` on a thread and gives it up to 1 s;
// doneInHook says whether it finished while the first operation was paused there.
struct Interleave {
    std::thread th;
    std::mutex mu;
    std::condition_variable cv;
    bool done = false;
    bool doneInHook = false;
    bool fired = false;
    bool entered = false;
    void arm(const char* op, uint64_t node, std::function<void()> second) {
        g_hookOp = op; g_hookNode = node;
        g_hook = [this, second]() {
            fired = true;
            th = std::thread([this, second]() {
                { std::lock_guard<std::mutex> l(mu); entered = true; cv.notify_all(); }   // about to enter the op
                second();
                std::lock_guard<std::mutex> l(mu); done = true; cv.notify_all();
            });
            std::unique_lock<std::mutex> l(mu);
            cv.wait(l, [this] { return entered; });
            doneInHook = cv.wait_for(l, std::chrono::seconds(1), [this] { return done; });
        };
    }
    void join() { if (th.joinable()) th.join(); }
};
#include <cstdarg>
extern "C" void test_log(const char* lvl, const char* fmt, ...) {
    if (std::string(lvl) != "W") return;
    std::string f(fmt);
    for (size_t k; (k = f.find("{public}")) != std::string::npos;) f.erase(k, 8);
    char buf[1024];
    va_list ap; va_start(ap, fmt); std::vsnprintf(buf, sizeof buf, f.c_str(), ap); va_end(ap);
    g_wlog.push_back(buf);
}
extern std::string g_paramMain, g_paramOff;
static bool wlogHas(const std::string& a, const std::string& b) {
    for (const auto& l : g_wlog) if (l.find(a) != std::string::npos && l.find(b) != std::string::npos) return true;
    return false;
}
#define CHECK(c, what) do { if (c) ++g_pass; else { ++g_fail; std::printf("FAIL %s (line %d)\n", what, __LINE__); } } while (0)
extern RsSim g_rs;
extern std::vector<void*> g_abandoned;
extern bool g_failCreate;
namespace oh_adapter { extern std::atomic<int32_t> g_lastAttachedSession; }
using C = OhSceneSessionClient;
static std::string S(const std::vector<uint64_t>& v) {
    std::string s; for (uint64_t n : v) s += std::to_string(n) + " "; return s;
}
static C::RecordPtr newSession(int32_t pid) {
    C& c = C::getInstance();
    auto rec = std::make_shared<C::SessionRecord>();
    rec->persistentId = pid;
    rec->bundleName = "com.example.pkg" + std::to_string(pid);
    rec->width = 1000; rec->height = 2000;
    rec->windowNodeId = ++g_rs.nextId;
    rec->rootNodeId = ++g_rs.nextId;
    rec->childNodeId = ++g_rs.nextId;
    rec->producer = new OHOS::Surface{rec->childNodeId};
    g_rs.kids[rec->windowNodeId].push_back(rec->rootNodeId);
    g_rs.kids[rec->rootNodeId].push_back(rec->childNodeId);
    std::lock_guard<std::mutex> l(c.tableMutex_);
    c.sessions_[pid] = rec;
    return rec;
}
static uint64_t node(int32_t win) { return C::getInstance().getChildNodeId(win); }
static uint64_t g_ver = 0;   // setLayerState versions, increasing
static int32_t containerAlpha(int32_t L, float a) {
    C::LayerState s; s.mask = C::kLayerContainerAlpha; s.containerAlpha = a; return C::getInstance().setLayerState(L, ++g_ver, s); }
static int32_t containerVisible(int32_t L, bool v) {
    C::LayerState s; s.mask = C::kLayerContainerVisible; s.containerVisible = v; return C::getInstance().setLayerState(L, ++g_ver, s); }
static int32_t subLayer(int32_t L, int32_t z) {
    C::LayerState s; s.mask = C::kLayerSubLayer; s.subLayer = z; return C::getInstance().setLayerState(L, ++g_ver, s); }
// RS root children == expected == the model.
static void expectRoot(const C::RecordPtr& rec, const std::vector<uint64_t>& want, const char* what) {
    const auto& got = g_rs.kids[rec->rootNodeId];
    std::vector<uint64_t> model;
    { std::lock_guard<std::mutex> l(rec->m); model = C::rootOrderLocked(rec); }
    if (got != want) std::printf("  %s: rs=[%s] want=[%s]\n", what, S(got).c_str(), S(want).c_str());
    CHECK(got == want, what);
    if (model != got) std::printf("  %s: model=[%s] rs=[%s]\n", what, S(model).c_str(), S(got).c_str());
    CHECK(model == got, (std::string(what) + " (model == RS)").c_str());
}
static size_t opIndex(const std::string& op) {
    for (size_t i = 0; i < g_rs.ops.size(); ++i) if (g_rs.ops[i] == op) return i;
    return SIZE_MAX;
}
static std::string N(uint64_t n) { return std::to_string(n); }
// No op naming node n (as its node operand: "<op> n", "add n@i", "<op> n=v") after its "destroy n".
static size_t opIndexAfter(const std::string& op, size_t from) {
    if (from == SIZE_MAX) return SIZE_MAX;
    for (size_t i = from; i < g_rs.ops.size(); ++i) if (g_rs.ops[i] == op) return i;
    return SIZE_MAX;
}
static bool namesNode(const std::string& o, uint64_t n) {
    if (o.rfind("strict ", 0) == 0) return false;   // a producer call (the fake Surface id), not an RS node command
    size_t sp = o.find(' ');
    if (sp == std::string::npos) return false;
    std::string rest = o.substr(sp + 1), id = N(n);
    return rest == id || rest.rfind(id + "@", 0) == 0 || rest.rfind(id + "=", 0) == 0;
}
static bool nothingAfterDestroy(uint64_t n) {
    size_t d = opIndex("destroy " + N(n));
    if (d == SIZE_MAX) return false;
    for (size_t i = d + 1; i < g_rs.ops.size(); ++i) if (namesNode(g_rs.ops[i], n)) return false;
    return true;
}

int main() {
    C& c = C::getInstance();
    // ---------------- session 1: root window layers, task window, dim, reorders
    auto rec = newSession(11);
    const uint64_t H = rec->childNodeId;
    g_lastAttachedSession.store(11);
    int32_t L1 = c.attachLayerSurface(11, "sv1", 100, 200, -2);
    CHECK(L1 >= C::kFirstTaskWindowId, "layer alias in the alias space");
    uint64_t nL1 = node(L1);
    CHECK(nL1 != 0 && nL1 != H, "alias resolves to the layer node");
    CHECK(g_rs.boundsCalls[nL1] == 1, "layer bounds set at attach");
    CHECK(g_gravity.count(nL1) && g_gravity[nL1] == 9, "layer frame gravity RESIZE (9) at attach");
    expectRoot(rec, {nL1, H}, "below layer under the hwui node");
    CHECK(wlogHas("[B-4] attachLayerSurface com.example.pkg11 sv1 placement=below switch=on", "owner=11"),
          "attach decision W line: package, name, placement, switch");
    int32_t L2 = c.attachLayerSurface(11, "sv2", 100, 200, -2);
    uint64_t nL2 = node(L2);
    expectRoot(rec, {nL1, nL2, H}, "second below layer above the first (creation order)");
    int32_t L0 = c.attachLayerSurface(11, "sv0", 100, 200, -3);
    uint64_t nL0 = node(L0);
    expectRoot(rec, {nL0, nL1, nL2, H}, "lower sub layer goes lowest");
    int32_t L3 = c.attachLayerSurface(11, "sv3", 100, 200, 0);
    uint64_t nL3 = node(L3);
    expectRoot(rec, {nL0, nL1, nL2, H, nL3}, "subLayer 0 above the hwui node");
    CHECK(wlogHas("sv3 placement=above switch=on", "owner=11"), "above placement logged");
    CHECK(g_lastAttachedSession.load() == 11, "layers never become the last-session hint");

    OhMainSessionResult r;
    int32_t T1 = c.attachTaskWindow(11, "task1", &r);
    uint64_t nT1 = node(T1);
    expectRoot(rec, {nL0, nL1, nL2, H, nL3, nT1}, "task window on top");
    int32_t LT = c.attachLayerSurface(T1, "svT", 50, 50, -2);
    uint64_t nLT = node(LT);
    expectRoot(rec, {nL0, nL1, nL2, H, nL3, nLT, nT1}, "task window's layer in its group, below it");
    void* anwLT = c.getOhNativeWindow(LT);
    void* anwT1 = c.getOhNativeWindow(T1);
    void* anwRoot = c.getOhNativeWindow(11);
    void* anwL1 = c.getOhNativeWindow(L1);
    CHECK(anwLT != nullptr && anwLT != anwT1 && anwL1 != anwRoot && anwL1 != nullptr,
          "a layer's ANativeWindow is never its owner's");
    {
        auto marked = [](void* w) { return std::count(g_marked.begin(), g_marked.end(), w) == 1; };
        CHECK(marked(anwLT) && marked(anwL1) && !marked(anwT1) && !marked(anwRoot),
              "Part 5: only a layer surface's window is counted (oh_anw_mark_layer), once; task / root windows never");
        const size_t n = g_marked.size();
        CHECK(c.getOhNativeWindow(L1) == anwL1 && g_marked.size() == n, "Part 5: a cached layer window is not marked again");
    }

    // ROOT dim below T1 (what setDim does for a task window)
    const uint64_t D = ++g_rs.nextId;
    g_rs.kids[rec->rootNodeId].push_back(D);
    { std::lock_guard<std::mutex> l(rec->m);
      rec->dimPlace = C::SessionRecord::DimPlace::ROOT; rec->dimBlurNodeId = D; rec->dimBelowWindow = T1; }
    { std::lock_guard<TrackedMutex> o(rec->rsOrder); c.reinsertRootDim(rec); }
    expectRoot(rec, {nL0, nL1, nL2, H, nL3, D, nLT, nT1}, "dim right below the window's group (below its layers)");

    CHECK(c.moveTaskWindowToTop(11) == 0, "move root window to top");
    expectRoot(rec, {D, nLT, nT1, nL0, nL1, nL2, H, nL3}, "root window's group (layers included) moved on top");
    CHECK(c.moveTaskWindowToTop(T1) == 0, "move task window to top");
    expectRoot(rec, {nL0, nL1, nL2, H, nL3, D, nLT, nT1}, "task window's group and its dim moved on top");
    CHECK(c.moveTaskWindowToTop(LT) == -1, "a layer alias cannot be moved as a window");
    expectRoot(rec, {nL0, nL1, nL2, H, nL3, D, nLT, nT1}, "refused move changes nothing");

    // visibility
    c.setTaskWindowVisible(T1, false);
    CHECK(g_rs.visible[nT1] == false && g_rs.visible[nLT] == false, "hiding a window hides its layers");
    CHECK(g_rs.visible.count(nL1) == 0, "other windows' layers untouched");
    c.setTaskWindowVisible(LT, true);
    CHECK(g_rs.visible[nLT] == false, "a layer is shown only while its owner is");
    int32_t LT2 = c.attachLayerSurface(T1, "svT2", 50, 50, -1);
    uint64_t nLT2 = node(LT2);
    CHECK(g_rs.visible.count(nLT2) == 1 && g_rs.visible[nLT2] == false, "a layer attached under a hidden owner starts hidden");
    expectRoot(rec, {nL0, nL1, nL2, H, nL3, D, nLT, nLT2, nT1}, "-1 above -2 within the task window's group");
    c.setTaskWindowVisible(T1, true);
    CHECK(g_rs.visible[nT1] && g_rs.visible[nLT] && g_rs.visible[nLT2], "showing the window shows its layers");
    c.setTaskWindowVisible(LT2, false);
    c.setTaskWindowVisible(T1, false);
    c.setTaskWindowVisible(T1, true);
    CHECK(g_rs.visible[nLT2] == false && g_rs.visible[nLT], "a layer hidden on its own stays hidden when its owner returns");

    // detachTaskWindow refuses a layer alias
    size_t opsBefore = g_rs.ops.size();
    c.detachTaskWindow(LT);
    CHECK(g_rs.ops.size() == opsBefore && node(LT) == nLT, "detachTaskWindow leaves a layer alias alone");

    // detach T1: its layers go first, then T1; dim retargeted (T1 was the top window)
    g_abandoned.clear();
    g_disconnected.clear();
    g_unref.clear();
    g_rs.ops.clear();
    g_disconnectUnderOrder = 0;
    g_unrefUnderOrder = 0;
    c.detachTaskWindow(T1);
    CHECK(g_unref.size() == 1 && g_unref[0] == anwLT && opIndex("unref") > opIndex("disconnect")
          && opIndex("unref") > opIndex("strict " + N(nLT)) && g_unrefUnderOrder == 0,
          "Part 5: the session's reference on the layer window goes once, after the strict disconnect and the "
          "disconnect, outside rsOrder");
    CHECK(g_disconnectUnderOrder == 0, "detachTaskWindow: the producer disconnect runs outside rsOrder");
    CHECK(node(T1) == 0 && node(LT) == 0 && node(LT2) == 0, "task window's aliases and its layers' are gone");
    CHECK(g_rs.destroyed.count(nLT) && g_rs.destroyed.count(nLT2) && g_rs.destroyed.count(nT1), "nodes destroyed");
    CHECK(opIndex("destroy " + N(nLT)) < opIndex("remove " + N(nT1)), "layers go before their window");
    CHECK(opIndex("remove " + N(nLT)) < opIndex("destroy " + N(nLT)), "RemoveChild before Destroy");
    CHECK(opIndex("flush") > opIndex("destroy " + N(nT1)), "one flush after the nodes");
    CHECK(g_abandoned.size() == 1 && g_abandoned[0] == anwLT, "the layer's window is abandoned (LT2 had none)");
    CHECK(g_disconnected.size() == 1 && g_disconnected[0] == anwLT && opIndex("disconnect") > opIndex("flush"),
          "its producer is disconnected after the nodes and the flush");
    CHECK(opIndex("abandon") < opIndex("remove " + N(nLT)), "the layer's window is abandoned before its node goes");
    expectRoot(rec, {nL0, nL1, nL2, H, nL3, D}, "dim keeps its RS place on top after its window went");

    // detachLayerSurface
    g_abandoned.clear();
    g_disconnected.clear();
    g_unref.clear();
    g_disconnectUnderOrder = 0;
    c.detachLayerSurface(L1);
    CHECK(g_unref.size() == 1 && g_unref[0] == anwL1 && opIndexAfter("unref", opIndex("strict " + N(nL1))) != SIZE_MAX
          && opIndexAfter("unref", opIndexAfter("disconnect", opIndex("strict " + N(nL1)))) != SIZE_MAX,
          "Part 5: detachLayerSurface gives back the session's reference after the strict disconnect and the disconnect");
    CHECK(g_disconnected.size() == 1 && g_disconnected[0] == anwL1, "detached layer's producer disconnected");
    CHECK(opIndex("strict " + N(nL1)) != SIZE_MAX && opIndex("strict " + N(nL1)) < opIndexAfter("disconnect", opIndex("strict " + N(nL1))),
          "the layer producer is disconnected strictly before the window disconnect");
    CHECK(g_disconnectUnderOrder == 0, "detachLayerSurface: the producer disconnect runs outside rsOrder");
    CHECK(node(L1) == 0 && g_rs.destroyed.count(nL1), "detached layer gone");
    CHECK(g_abandoned.size() == 1 && g_abandoned[0] == anwL1, "detached layer's window abandoned");
    expectRoot(rec, {nL0, nL2, H, nL3, D}, "after detachLayerSurface");
    opsBefore = g_rs.ops.size();
    c.detachLayerSurface(L1);
    CHECK(g_rs.ops.size() == opsBefore && g_abandoned.size() == 1, "second detach is a no-op");

    // refused attaches
    opsBefore = g_rs.ops.size();
    CHECK(c.attachLayerSurface(777, "x", 10, 10, -2) == -1, "unknown owner refused");
    CHECK(c.attachLayerSurface(L2, "x", 10, 10, -2) == -1, "layer alias as owner refused");
    CHECK(c.attachLayerSurface(11, "x", 0, 10, -2) == -1, "empty size refused");
    g_failCreate = true;
    CHECK(c.attachLayerSurface(11, "x", 10, 10, -2) == -1, "createSurfaceNode failure refused");
    g_failCreate = false;
    CHECK(g_rs.ops.size() == opsBefore, "refused attaches send nothing to RS");

    // D-4 switch
    g_wlog.clear();
    g_paramMain = "off";
    CHECK(c.attachLayerSurface(11, "svOff", 10, 10, -2) == -1, "b4layer=off: C1 answer");
    CHECK(wlogHas("[B-4] attachLayerSurface com.example.pkg11 svOff placement=below switch=off", "C1"),
          "switch-off decision logged with the package");
    {   // Part 3 review SF2: said once per (package, layer name), not on every re-created layer
        CHECK(c.attachLayerSurface(11, "svOff", 10, 10, -2) == -1 && c.attachLayerSurface(11, "svOff", 10, 10, -2) == -1,
              "b4layer=off: still the C1 answer");
        int n = 0;
        for (const auto& l : g_wlog) if (l.find("svOff placement=below switch=off") != std::string::npos) ++n;
        CHECK(n == 1, "Part 3 review SF2: the switch-off line once per (package, layer name)");
    }
    g_paramMain = "default";
    g_paramOff = "com.other, com.example.pkg11 ,x";
    CHECK(c.attachLayerSurface(11, "svPkg", 10, 10, 0) == -1, "the app's package in b4layer.off: C1 answer");
    CHECK(wlogHas("com.example.pkg11 svPkg placement=above switch=off (package", "C1"), "package opt-out logged");
    CHECK(g_rs.ops.size() == opsBefore, "a switched-off attach sends nothing to RS");
    g_paramOff = "com.other";
    int32_t LS = c.attachLayerSurface(11, "svOn", 10, 10, 0);
    CHECK(LS >= C::kFirstTaskWindowId, "another package listed: the layer path");
    c.detachLayerSurface(LS);
    g_paramMain = ""; g_paramOff = "";

    // onUpdateRect leaves layers alone
    int b2 = g_rs.boundsCalls[nL2], bh = g_rs.boundsCalls[H];
    c.onUpdateRect(11, 0, 0, 1080, 2400, 0);
    CHECK(g_rs.boundsCalls[nL2] == b2 && g_rs.boundsCalls[H] > bh, "onUpdateRect resizes the window, not its layers");

    // the root window's remaining layers go
    void* anwL0 = c.getOhNativeWindow(L0);
    c.detachLayerSurface(L2);
    g_rs.ops.clear();
    c.detachLayerSurface(L0);
    CHECK(anwL0 != nullptr && opIndex("abandon") < opIndex("remove " + N(nL0)) &&
          opIndex("remove " + N(nL0)) < opIndex("flush"), "detach: abandon, then the node, then one flush");
    c.detachLayerSurface(L3);
    expectRoot(rec, {H, D}, "the root window's layers all gone");

    // ---------------- session 2: root window in the middle of the window order
    auto rec2 = newSession(22);
    const uint64_t H2 = rec2->childNodeId;
    int32_t A = c.attachTaskWindow(22, "A", &r);
    c.moveTaskWindowToTop(22);                      // A, root
    int32_t B = c.attachTaskWindow(22, "B", &r);    // A, root, B
    expectRoot(rec2, {node(A), H2, node(B)}, "root window between two task windows");
    const uint64_t D2 = ++g_rs.nextId;
    g_rs.kids[rec2->rootNodeId].insert(g_rs.kids[rec2->rootNodeId].begin(), D2);
    { std::lock_guard<std::mutex> l(rec2->m);
      rec2->dimPlace = C::SessionRecord::DimPlace::ROOT; rec2->dimBlurNodeId = D2; rec2->dimBelowWindow = A; }
    expectRoot(rec2, {D2, node(A), H2, node(B)}, "dim below the bottom window");
    uint64_t nA = node(A);
    c.detachTaskWindow(A);                          // root, B; dim now below the root window
    { std::lock_guard<std::mutex> l(rec2->m); CHECK(rec2->dimBelowWindow == 22, "dim retargeted to the root window above"); }
    expectRoot(rec2, {D2, H2, node(B)}, "detach below the root window");
    (void)nA;
    int32_t M = c.attachLayerSurface(22, "svM", 10, 10, -2);
    expectRoot(rec2, {D2, node(M), H2, node(B)}, "root's layer between the dim and the hwui node (root now at the bottom)");
    int32_t MB = c.attachLayerSurface(B, "svB", 10, 10, 1);
    expectRoot(rec2, {D2, node(M), H2, node(B), node(MB)}, "task window's above layer on top of it");

    // ---------------- teardown order
    g_abandoned.clear();
    g_disconnected.clear();
    g_rs.ops.clear();
    g_disconnectUnderOrder = 0;
    void* anwM = c.getOhNativeWindow(M);
    uint64_t nM = node(M), nMB = node(MB), nB = node(B), root2 = rec2->rootNodeId;
    c.destroyChildNode(rec2);
    CHECK(opIndex("destroy " + N(nM)) < opIndex("remove " + N(nB)) &&
          opIndex("destroy " + N(nMB)) < opIndex("remove " + N(nB)), "layers before task windows");
    CHECK(opIndex("remove " + N(nB)) < opIndex("remove " + N(H2)) && opIndex("remove " + N(H2)) < opIndex("destroy " + N(root2)),
          "task windows, then the hwui node, then the root");
    CHECK(g_abandoned.size() == 1 && g_abandoned[0] == anwM, "every layer window abandoned");
    CHECK(g_disconnected.size() == 1 && g_disconnected[0] == anwM, "every abandoned layer producer disconnected");
    CHECK(opIndex("strict " + N(nM)) != SIZE_MAX && opIndex("strict " + N(nMB)) != SIZE_MAX &&
          opIndex("strict " + N(nM)) < opIndex("disconnect"), "destroyChildNode: every layer producer strictly first");
    CHECK(g_disconnectUnderOrder == 0, "destroyChildNode: the producer disconnect runs outside rsOrder");
    CHECK(node(M) == 0 && node(MB) == 0 && c.isAlias(M) == false && c.isAlias(MB) == false, "layer aliases forgotten");
    CHECK(rec2->layerSurfaces.empty() && rec2->rootWindowPos == 0, "record cleared");
    CHECK(std::count(g_rs.ops.begin(), g_rs.ops.end(), std::string("BADREMOVE")) == 0, "no RemoveChild of an absent node");

    // ---------------- operation order (PR #142 review)
    {   // R1: a new attach during the detach of the owner's last below-layer
        auto r3 = newSession(33);
        const uint64_t H3 = r3->childNodeId;
        int32_t La = c.attachLayerSurface(33, "old", 10, 10, -2);
        const uint64_t nLa = node(La);
        int32_t Lb = -1;
        Interleave il;
        il.arm("remove", nLa, [&]() { Lb = c.attachLayerSurface(33, "new", 10, 10, -2); });
        c.detachLayerSurface(La);
        il.join();
        CHECK(il.fired, "R1 hook fired inside the detach");
        CHECK(!il.doneInHook, "R1 the attach waits for the detach to finish");
        CHECK(Lb >= C::kFirstTaskWindowId, "R1 the new layer attached");
        size_t layers;
        { std::lock_guard<std::mutex> l(r3->m); layers = r3->layerSurfaces.size(); }
        CHECK(layers == 1 && node(La) == 0, "R1 one layer left: the new one");
        expectRoot(r3, {node(Lb), H3}, "R1 RS order");
    }
    {   // R2: the owner window's detach during its last layer's detach
        auto r4 = newSession(44);
        OhMainSessionResult rr;
        int32_t T4 = c.attachTaskWindow(44, "t4", &rr);
        const uint64_t nT4 = node(T4);
        int32_t Lt = c.attachLayerSurface(T4, "lt", 10, 10, -2);
        const uint64_t nLt = node(Lt);
        g_rs.ops.clear();
        Interleave il;
        il.arm("remove", nLt, [&]() { c.detachTaskWindow(T4); });
        c.detachLayerSurface(Lt);
        il.join();
        CHECK(il.fired && !il.doneInHook, "R2 the owner's detach waits for the layer's detach");
        CHECK(node(T4) == 0 && g_rs.destroyed.count(nT4) && g_rs.destroyed.count(nLt), "R2 both gone");
        if (!nothingAfterDestroy(nT4)) { for (auto& o : g_rs.ops) std::printf("  R2 op %s\n", o.c_str()); }
        CHECK(nothingAfterDestroy(nT4), "R2 no command reaches the owner's node after its destroy");
        CHECK(std::count(g_rs.ops.begin(), g_rs.ops.end(), std::string("BADREMOVE")) == 0, "R2 no RemoveChild of an absent node");
        expectRoot(r4, {r4->childNodeId}, "R2 RS order");
    }
    {   // R3: the owner window's detach during an attach of its layer
        auto r5 = newSession(55);
        OhMainSessionResult rr;
        int32_t T5 = c.attachTaskWindow(55, "t5", &rr);
        const uint64_t nT5 = node(T5);
        const uint64_t nNew = g_rs.nextId + 1;     // the node createSurfaceNode hands out next
        g_rs.ops.clear();
        Interleave il;
        il.arm("add", nNew, [&]() { c.detachTaskWindow(T5); });
        int32_t Ln = c.attachLayerSurface(T5, "ln", 10, 10, -2);
        il.join();
        CHECK(il.fired && !il.doneInHook, "R3 the owner's detach waits for the attach");
        CHECK(Ln >= C::kFirstTaskWindowId && node(Ln) == 0 && node(T5) == 0, "R3 attached, then gone with its owner");
        if (!nothingAfterDestroy(nT5) || !nothingAfterDestroy(nNew)) { for (auto& o : g_rs.ops) std::printf("  R3 op %s\n", o.c_str()); }
        CHECK(nothingAfterDestroy(nT5) && nothingAfterDestroy(nNew), "R3 no command reaches a destroyed node");
        CHECK(std::count(g_rs.ops.begin(), g_rs.ops.end(), std::string("BADREMOVE")) == 0, "R3 no RemoveChild of an absent node");
        expectRoot(r5, {r5->childNodeId}, "R3 RS order");
    }
    {   // R4: a reorder resolves its window, waits for rsOrder, and the window leaves the record meanwhile
        auto r7 = newSession(77);
        OhMainSessionResult rr;
        int32_t T7 = c.attachTaskWindow(77, "t7", &rr);
        const uint64_t nT7 = node(T7);
        C::RecordPtr rr7; C::ChildPtr t7;
        c.resolveWindow(T7, rr7, t7);
        int32_t moved = 0;
        std::thread b;
        g_hookOp = "add"; g_hookNode = g_rs.nextId + 1;      // inside an attach of a root-window layer
        std::atomic<bool> started{false};
        g_hook = [&]() {
            b = std::thread([&]() { started = true; moved = c.moveTaskWindowToTop(T7); });
            while (!started) std::this_thread::yield();
            // b's first resolve needs only tableMutex_ / m (free); then it waits for rsOrder (this thread's)
            std::this_thread::sleep_for(std::chrono::milliseconds(200));
            // T7 leaves the record as a detach under rsOrder would (this thread holds rsOrder)
            std::lock_guard<std::mutex> l(c.tableMutex_);
            c.windowAlias_.erase(T7);
            std::lock_guard<std::mutex> lk(r7->m);
            r7->extraWindows.erase(std::find(r7->extraWindows.begin(), r7->extraWindows.end(), t7));
        };
        g_rs.ops.clear();
        c.attachLayerSurface(77, "lr", 10, 10, -2);
        b.join();
        CHECK(moved == -1, "R4 the reorder finds its window gone after waiting");
        bool added = false;
        for (auto& o : g_rs.ops) added = added || o.rfind("add " + N(nT7) + "@", 0) == 0;
        CHECK(!added, "R4 no command for the gone window");
        { std::lock_guard<std::mutex> l(r7->m); CHECK(r7->extraWindows.empty(), "R4 the window is not put back"); }
    }
    {   // R5: a session teardown (take + destroyChildNode) during attachTaskWindow
        auto r8 = newSession(88);
        const uint64_t root8 = r8->rootNodeId;
        OhMainSessionResult rr;
        int32_t T8 = 0;
        g_rs.ops.clear();
        const uint64_t n8 = g_rs.nextId + 1;       // the attach's own node
        Interleave il;
        il.arm("create", n8, [&]() { c.take(88); c.destroyChildNode(r8); });
        T8 = c.attachTaskWindow(88, "t8", &rr);
        il.join();
        CHECK(il.fired, "R5 hook fired inside attachTaskWindow");
        CHECK(T8 == -1, "R5 the attach finds its session gone and refuses");
        if (!g_rs.kids[root8].empty()) std::printf("  R5 root kids=[%s]\n", S(g_rs.kids[root8]).c_str());
        CHECK(g_rs.destroyed.count(root8) && g_rs.kids[root8].empty(), "R5 nothing added under the torn-down root");
        CHECK(g_rs.destroyed.count(n8), "R5 the refused attach destroys its own node");
        CHECK(std::count(g_rs.ops.begin(), g_rs.ops.end(), std::string("BADREMOVE")) == 0, "R5 no RemoveChild of an absent node");
    }
    {   // R6: createChildNode on a live record, then a teardown during createChildNode
        C& cc = C::getInstance();
        auto bare = [&](int32_t pid) {
            auto rr = std::make_shared<C::SessionRecord>();
            rr->persistentId = pid; rr->width = 100; rr->height = 100; rr->windowNodeId = ++g_rs.nextId;
            std::lock_guard<std::mutex> l(cc.tableMutex_); cc.sessions_[pid] = rr;
            return rr;
        };
        auto ok = bare(97);
        CHECK(cc.createChildNode(ok, "w97") && ok->rootNodeId != 0 && g_rs.kids[ok->rootNodeId].size() == 1,
              "R6 createChildNode on a live record places root and child");
        auto r9 = bare(99);
        const uint64_t childNext = g_rs.nextId + 1;
        g_rs.ops.clear();
        Interleave il;
        il.arm("create", childNext, [&]() { cc.take(99); cc.destroyChildNode(r9); });
        bool made = cc.createChildNode(r9, "w99");
        il.join();
        CHECK(il.fired && !made, "R6 createChildNode finds its record gone and refuses");
        bool rootMade = false;
        for (auto& o : g_rs.ops) rootMade = rootMade || o.rfind("createroot ", 0) == 0;
        CHECK(!rootMade && r9->rootNodeId == 0 && g_rs.destroyed.count(childNext), "R6 no root made, the child node destroyed");
    }
    {   // D1: a ROOT dim below a task window, its colour, then removed
        auto r = newSession(91);
        OhMainSessionResult rr;
        int32_t T = c.attachTaskWindow(91, "t91", &rr);
        const uint64_t nT = node(T);
        g_rs.ops.clear();
        CHECK(c.setDim(91, T, 0x000000, 0.6f, 0.0f) == 0, "D1 setDim ROOT");
        uint64_t B, Cn;
        { std::lock_guard<std::mutex> l(r->m); B = r->dimBlurNodeId; Cn = r->dimColorNodeId;
          CHECK(r->dimPlace == C::SessionRecord::DimPlace::ROOT && B != 0, "D1 dim recorded as ROOT"); }
        expectRoot(r, {r->childNodeId, B, nT}, "D1 the dim right below the task window's group");
        CHECK(opIndex("color " + N(Cn)) != SIZE_MAX, "D1 colour sent");
        CHECK(c.setDim(91, -1, 0, 0.0f, 0.0f) == 0 && g_rs.destroyed.count(B) && g_rs.destroyed.count(Cn), "D1 removed");
        expectRoot(r, {r->childNodeId, nT}, "D1 RS order after removal");
    }
    {   // D2: another setDim places a dim while a SUB setDim waits on SceneBoard (connectSubSession)
        auto r = newSession(92);
        OhMainSessionResult rr;
        int32_t T = c.attachTaskWindow(92, "t92", &rr);
        int32_t dlg = c.connectSubSession(92, true, true, "dialog", 0, 0, 100, 100, nullptr, nullptr, false, 10).persistentId;
        g_rs.ops.clear();
        int32_t rc2 = 99;
        Interleave il;
        il.arm("connect", 0, [&]() { rc2 = c.setDim(92, T, 0x000000, 0.5f, 0.0f); });
        int32_t rc1 = c.setDim(92, dlg, 0x000000, 0.5f, 0.0f);
        il.join();
        const int32_t dimSub = g_lastSubId;
        CHECK(il.fired && rc2 == 0, "D2 the other setDim placed its (ROOT) dim");
        CHECK(rc1 == -1, "D2 the waiting SUB setDim re-decides under rsOrder and places nothing");
        size_t canvases = 0;
        for (auto& o : g_rs.ops) canvases += o.rfind("canvas ", 0) == 0 ? 1 : 0;
        CHECK(canvases == 2, "D2 exactly one dim layer (blur + colour) created");
        { std::lock_guard<std::mutex> l(r->m); CHECK(r->dimPlace == C::SessionRecord::DimPlace::ROOT, "D2 the record keeps the placed dim"); }
        CHECK(c.find(dimSub) == nullptr, "D2 the refused setDim disconnected its own dim sub session");
        c.setDim(92, -1, 0, 0.0f, 0.0f);
    }
    {   // D3: the dim sub session torn down right after SceneBoard made it, before the validation
        auto r = newSession(93);
        int32_t dlg = c.connectSubSession(93, true, true, "dialog", 0, 0, 100, 100, nullptr, nullptr, false, 10).persistentId;
        uint64_t subRoot = 0;
        g_rs.ops.clear();
        Interleave il;
        il.arm("input", 0, [&]() {
            C::RecordPtr s = c.find(g_lastSubId);
            if (s) { std::lock_guard<std::mutex> l(s->m); subRoot = s->rootNodeId; }
            c.disconnect(g_lastSubId);
        });
        int32_t rc = c.setDim(93, dlg, 0x000000, 0.5f, 0.0f);
        il.join();
        CHECK(il.fired && rc == -1, "D3 refused: the dim sub session is gone");
        CHECK(subRoot != 0 && g_rs.destroyed.count(subRoot) && g_rs.kids[subRoot].empty(), "D3 nothing added under the dead sub root");
        size_t canvases = 0;
        for (auto& o : g_rs.ops) canvases += o.rfind("canvas ", 0) == 0 ? 1 : 0;
        CHECK(canvases == 0, "D3 no dim node created");
        { std::lock_guard<std::mutex> l(r->m); CHECK(r->dimPlace == C::SessionRecord::DimPlace::NONE, "D3 no dim recorded"); }
    }
    {   // D6 (PR #157 review B1): the dim sub session torn down AFTER the validation, at the first dim node --
        // the teardown (under the sub's rsOrder) waits for the placement; the dim goes under the live root
        auto r = newSession(96);
        int32_t dlg = c.connectSubSession(96, true, true, "dialog", 0, 0, 100, 100, nullptr, nullptr, false, 10).persistentId;
        uint64_t subRoot = 0;
        int32_t sub = 0;
        g_rs.ops.clear();
        Interleave il;
        il.arm("canvas", 0, [&]() {
            sub = g_lastSubId;
            C::RecordPtr s = c.find(sub);
            if (s) { std::lock_guard<std::mutex> l(s->m); subRoot = s->rootNodeId; }
            c.disconnect(sub);
        });
        int32_t rc = c.setDim(96, dlg, 0x000000, 0.5f, 0.0f);
        il.join();
        uint64_t B;
        { std::lock_guard<std::mutex> l(r->m); B = r->dimBlurNodeId; }
        CHECK(il.fired && !il.doneInHook, "D6 the sub teardown waits for the placement (the sub's rsOrder)");
        CHECK(rc == 0 && B != 0, "D6 the dim was placed");
        size_t add = SIZE_MAX;
        for (size_t i = 0; i < g_rs.ops.size(); ++i) if (g_rs.ops[i].rfind("add " + N(B) + "@", 0) == 0) { add = i; break; }
        CHECK(subRoot != 0 && add != SIZE_MAX && add < opIndex("destroy " + N(subRoot)),
              "D6 the dim is added under the sub root before that root is destroyed");
        c.setDim(96, -1, 0, 0.0f, 0.0f);
    }
    {   // D8 (PR #157 review B2): the dim sub session torn down on its own, then setDim again for the SAME live
        // dialog with no removeDim in between -- the dead SUB state is cleaned and a new, live dim placed
        auto r = newSession(98);
        int32_t dlg = c.connectSubSession(98, true, true, "dialog", 0, 0, 100, 100, nullptr, nullptr, false, 10).persistentId;
        CHECK(c.setDim(98, dlg, 0x000000, 0.5f, 0.0f) == 0, "D8 first SUB dim placed");
        const int32_t deadSub = g_lastSubId;
        uint64_t B1n;
        { std::lock_guard<std::mutex> l(r->m); B1n = r->dimBlurNodeId; }
        c.disconnect(deadSub);                               // the dim sub session goes on its own
        CHECK(c.find(dlg) != nullptr, "D8 the dialog itself is still live");
        g_rs.ops.clear();
        int32_t rc = c.setDim(98, dlg, 0x000000, 0.5f, 0.0f);   // same holder (the dialog's parent), no removeDim
        int32_t nowSub; uint64_t B2n; C::SessionRecord::DimPlace place;
        { std::lock_guard<std::mutex> l(r->m); nowSub = r->dimSubSession; B2n = r->dimBlurNodeId; place = r->dimPlace; }
        C::RecordPtr holder = c.find(nowSub);
        bool holderLive = false;
        if (holder) { std::lock_guard<std::mutex> l(holder->m); holderLive = holder->rootNodeId != 0; }
        if (!(rc == 0 && place == C::SessionRecord::DimPlace::SUB && nowSub != deadSub && holderLive))
            std::printf("  D8: rc=%d place=%d sub=%d dead=%d holderLive=%d\n", rc, (int)place, nowSub, deadSub, (int)holderLive);
        CHECK(rc == 0 && place == C::SessionRecord::DimPlace::SUB, "D8 setDim succeeds with a SUB dim");
        CHECK(nowSub != deadSub && holderLive, "D8 the recorded dim sub session is a new, live one");
        CHECK(B2n != B1n && g_rs.destroyed.count(B1n), "D8 the old dim nodes are destroyed, a new layer placed");
        c.setDim(98, -1, 0, 0.0f, 0.0f);
    }
    for (int variant = 0; variant < 3; ++variant) {
        // D9 (PR #157 review B2 follow-up): the dead dim sub session's id now maps to a DIFFERENT record --
        // cleanup goes to the record bound at placement only; 0/1: setDim (replacement a main / a sub of the same
        // parent), 2: removeDim called directly
        const int32_t mainId = 190 + variant;
        auto r = newSession(mainId);
        int32_t dlg = c.connectSubSession(mainId, true, true, "dialog", 0, 0, 100, 100, nullptr, nullptr, false, 10).persistentId;
        CHECK(c.setDim(mainId, dlg, 0x000000, 0.5f, 0.0f) == 0, "D9 first SUB dim placed");
        const int32_t oldId = g_lastSubId;
        uint64_t B1n;
        { std::lock_guard<std::mutex> l(r->m); B1n = r->dimBlurNodeId; }
        c.disconnect(oldId);
        auto repl = newSession(oldId);                       // the id reused by another record
        if (variant == 1) { repl->isSub = true; repl->parentPersistentId = mainId; }
        const uint64_t replRoot = repl->rootNodeId;
        const std::vector<uint64_t> replKids = g_rs.kids[replRoot];
        g_rs.ops.clear();
        int32_t rc = 0;
        if (variant == 2) {
            c.removeDim(r);
        } else {
            rc = c.setDim(mainId, dlg, 0x000000, 0.5f, 0.0f);
        }
        const bool replGone = std::count(g_rs.ops.begin(), g_rs.ops.end(), "session-gone " + std::to_string(oldId)) != 0;
        const bool untouched = c.find(oldId) == repl && !replGone && !g_rs.destroyed.count(replRoot)
                && g_rs.kids[replRoot] == replKids
                && std::count(g_rs.ops.begin(), g_rs.ops.end(), std::string("BADREMOVE")) == 0;
        int32_t nowSub; C::SessionRecord::DimPlace place;
        { std::lock_guard<std::mutex> l(r->m); nowSub = r->dimSubSession; place = r->dimPlace; }
        if (!untouched)
            std::printf("  D9.%d: rc=%d live=%d gone=%d rootDestroyed=%d\n", variant, rc, (int)(c.find(oldId) == repl),
                        (int)replGone, (int)g_rs.destroyed.count(replRoot));
        CHECK(untouched, "D9 the replacement record under the old dim sub id is untouched");
        CHECK(g_rs.destroyed.count(B1n), "D9 the old dim nodes are destroyed");
        if (variant == 2) {
            CHECK(place == C::SessionRecord::DimPlace::NONE, "D9 removeDim clears the dim");
        } else {
            CHECK(rc == 0 && place == C::SessionRecord::DimPlace::SUB && nowSub != oldId && c.find(nowSub) != nullptr,
                  "D9 setDim places a new, live dim sub session");
            c.setDim(mainId, -1, 0, 0.0f, 0.0f);
        }
        c.disconnect(oldId);
    }
    {   // D7 (PR #157 review B1): the dim sub session torn down while removeDim takes the dim off the sub's root
        // -- the teardown waits for removeDim (the sub's rsOrder)
        auto r = newSession(97);
        int32_t dlg = c.connectSubSession(97, true, true, "dialog", 0, 0, 100, 100, nullptr, nullptr, false, 10).persistentId;
        CHECK(c.setDim(97, dlg, 0x000000, 0.5f, 0.0f) == 0, "D7 SUB dim placed");
        const int32_t sub = g_lastSubId;
        uint64_t Cn;
        { std::lock_guard<std::mutex> l(r->m); Cn = r->dimColorNodeId; }
        g_rs.ops.clear();
        Interleave il;
        il.arm("remove", Cn, [&]() { c.disconnect(sub); });
        c.setDim(97, -1, 0, 0.0f, 0.0f);
        il.join();
        CHECK(il.fired && !il.doneInHook, "D7 the sub teardown waits for removeDim (the sub's rsOrder)");
        CHECK(std::count(g_rs.ops.begin(), g_rs.ops.end(), std::string("BADREMOVE")) == 0, "D7 no RemoveChild of an absent node");
    }
    {   // D4: a removeDim during setDim's properties waits; no property reaches a destroyed node
        auto r = newSession(94);
        OhMainSessionResult rr;
        int32_t T = c.attachTaskWindow(94, "t94", &rr);
        c.setDim(94, T, 0x000000, 0.6f, 0.0f);
        uint64_t B, Cn;
        { std::lock_guard<std::mutex> l(r->m); B = r->dimBlurNodeId; Cn = r->dimColorNodeId; }
        g_rs.ops.clear();
        Interleave il;
        il.arm("blur", B, [&]() { c.setDim(94, -1, 0, 0.0f, 0.0f); });
        c.setDim(94, T, 0x000000, 0.4f, 0.0f);    // same holder and window: properties only
        il.join();
        CHECK(il.fired && !il.doneInHook, "D4 the removeDim waits for setDim's properties");
        CHECK(nothingAfterDestroy(Cn) && nothingAfterDestroy(B), "D4 no property after the dim nodes are destroyed");
    }
    {   // D5: a task-window detach during onUpdateRect's bounds waits; no bounds reach a destroyed node
        auto r = newSession(95);
        OhMainSessionResult rr;
        int32_t T = c.attachTaskWindow(95, "t95", &rr);
        const uint64_t nT = node(T);
        g_rs.ops.clear();
        Interleave il;
        il.arm("bounds", r->rootNodeId, [&]() { c.detachTaskWindow(T); });
        c.onUpdateRect(95, 0, 0, 1500, 2500, 0);
        il.join();
        CHECK(il.fired && !il.doneInHook, "D5 the task-window detach waits for onUpdateRect");
        CHECK(nothingAfterDestroy(nT), "D5 no bounds after the task window's node is destroyed");
    }
    {   // getOhNativeWindow's orphan guard
        auto r6 = newSession(66);
        int32_t Lo = c.attachLayerSurface(66, "lo", 10, 10, -2);
        C::RecordPtr rr; C::ChildPtr ch;
        c.resolveWindow(Lo, rr, ch);
        { std::lock_guard<std::mutex> l(r6->m); CHECK(C::childListedLocked(r6, ch), "a live layer is listed"); }
        c.detachLayerSurface(Lo);
        { std::lock_guard<std::mutex> l(r6->m); CHECK(!C::childListedLocked(r6, ch), "a detached layer is not listed"); }
    }

    {   // B-4 Part 5 review B1 / SF4: a reference at every hand-off; a refused strict disconnect keeps the window
        auto r = newSession(150);
        const int32_t L = c.attachLayerSurface(150, "svR", 100, 100, -2);
        void* w = c.getOhNativeWindow(L);
        CHECK(w != nullptr && g_cnt[w] == 2, "Part 5 (B1): a layer window is handed over with the caller's reference (taken under rec->m)");
        void* again = c.getOhNativeWindow(L);
        CHECK(again == w && g_cnt[w] == 3, "Part 5 (B1): the cached window too");
        oh_anw_unref_counted(again);
        c.detachLayerSurface(L);   // a detach between the hand-off and the caller's use
        CHECK(!g_freed.count(w) && g_cnt[w] == 1, "Part 5 (B1): a detach after the hand-off cannot free it: the caller's reference holds");
        oh_anw_unref_counted(w);
        CHECK(g_freed.count(w) != 0, "Part 5 (B1): the caller's release then frees it");
        const int32_t L2 = c.attachLayerSurface(150, "svS", 100, 100, -2);
        void* w2 = c.getOhNativeWindow(L2);
        oh_anw_unref_counted(w2);   // the caller's reference back; the session's remains
        bool aliveDuring = false;
        g_onSetDims = [&]() { c.detachLayerSurface(L2); aliveDuring = !g_freed.count(w2); };
        c.setProducerBufferGeometry(L2, 50, 50);
        g_onSetDims = nullptr;
        CHECK(aliveDuring && g_freed.count(w2) != 0,
              "Part 5 (B1): a detach during a resize cannot free the window under it (scoped reference); freed after");
        const int32_t L3 = c.attachLayerSurface(150, "svT", 100, 100, -2);
        const uint64_t nL3 = node(L3);
        void* w3 = c.getOhNativeWindow(L3);
        oh_anw_unref_counted(w3);
        g_strictFail.insert(nL3);
        c.detachLayerSurface(L3);
        g_strictFail.clear();
        CHECK(!g_freed.count(w3) && g_cnt[w3] == 1 && g_rs.destroyed.count(nL3) != 0,
              "Part 5 (SF4): a refused strict disconnect keeps the window (leaked, logged) while the node goes");
        // two layers torn down together, only the second one's strict disconnect refused: the index is the layer's
        auto r2 = newSession(151);
        const int32_t La = c.attachLayerSurface(151, "svU", 100, 100, -2);
        const int32_t Lb = c.attachLayerSurface(151, "svV", 100, 100, -1);
        void* wa = c.getOhNativeWindow(La); oh_anw_unref_counted(wa);
        void* wb = c.getOhNativeWindow(Lb); oh_anw_unref_counted(wb);
        g_strictFail.insert(node(Lb));
        auto taken = c.take(151);
        c.destroyChildNode(taken);
        g_strictFail.clear();
        CHECK(g_freed.count(wa) != 0 && !g_freed.count(wb) && g_cnt[wb] == 1,
              "Part 5 (SF4): with two layers, only the refused one is kept; the other is freed (index alignment)");
    }
    {   // B-4 Part 4: a layer's alpha is its own times its owner's; visibility through the transaction path
        auto r = newSession(140);
        const int32_t L = c.attachLayerSurface(140, "svA", 100, 100, -2);
        const uint64_t nLA = node(L), nW = r->childNodeId;
        CHECK(c.setWindowAlpha(L, 0.5f) == 0 && std::abs(g_rs.alpha[nLA] - 0.5f) < 1e-6, "Part 4: a layer's own alpha");
        CHECK(c.setWindowAlpha(140, 0.5f) == 0 && std::abs(g_rs.alpha[nW] - 0.5f) < 1e-6 && std::abs(g_rs.alpha[nLA] - 0.25f) < 1e-6,
              "Part 4: the owner's alpha reaches its layer (0.5 x 0.5)");
        CHECK(c.setWindowAlpha(L, 1.0f) == 0 && std::abs(g_rs.alpha[nLA] - 0.5f) < 1e-6, "Part 4: the layer's own change keeps the owner's factor");
        const int32_t L2 = c.attachLayerSurface(140, "svB", 100, 100, -2);
        CHECK(std::abs(g_rs.alpha[node(L2)] - 0.5f) < 1e-6, "Part 4: a layer attached under a translucent owner starts with its alpha");
        const int flushes = g_rs.flushes;
        CHECK(c.setWindowVisible(140, false, false) == 0 && g_rs.visible[nW] == false && g_rs.visible[nLA] == false
              && g_rs.visible[node(L2)] == false && g_rs.flushes == flushes,
              "Part 4: the transaction path hides the owner and its layers, with no flush of its own");
        CHECK(c.setWindowVisible(L, true, false) == 0 && g_rs.visible[nLA] == false, "Part 4: a layer is shown only while its owner is");
        CHECK(c.setWindowVisible(140, true, false) == 0 && g_rs.visible[nLA] && g_rs.visible[node(L2)], "Part 4: and returns with it");
        CHECK(c.setWindowAlpha(999, 0.3f) == -1, "Part 4: an unknown window is refused");
        // the detach of a released layer runs on the worker, never on the caller (the UI thread): the caller
        // returns while the detach is blocked in the producer's mutex (PR #157 review, Part 3 gate)
        const uint64_t nL2 = node(L2);
        g_strictGate.lock();
        g_strictGated = true;
        std::atomic<bool> returned{false};
        std::thread ui([&]() { oh_wm_detach_layer_surface_async(L2); returned = true; });
        for (int i = 0; i < 100 && !returned.load(); ++i) std::this_thread::sleep_for(std::chrono::milliseconds(10));
        const bool callerReturned = returned.load();
        CHECK(callerReturned, "Part 4: the caller returns at once while the detach waits on the producer (worker, not the UI thread)");
        g_strictGate.unlock();
        ui.join();
        bool gone = false;
        for (int i = 0; i < 200 && !gone; ++i) {
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
            gone = node(L2) == 0 && g_rs.destroyed.count(nL2) != 0;
        }
        g_strictGated = false;
        CHECK(gone, "Part 4: the worker then detaches the layer");
    }
    {   // Part 4 review 1: the container factor composes with the layer's own and the owner window's
        auto r = newSession(170);
        const int32_t L = c.attachLayerSurface(170, "svC", 100, 100, -2);
        const uint64_t n = node(L);
        c.setWindowAlpha(L, 0.5f);
        CHECK(containerAlpha(L, 0.75f) == 0 && std::abs(g_rs.alpha[n] - 0.375f) < 1e-6,
              "Part 4 review 1: container 0.75 x own 0.5 (both kept)");
        c.setWindowAlpha(170, 0.5f);
        CHECK(std::abs(g_rs.alpha[n] - 0.1875f) < 1e-6, "Part 4 review 1: x the owner's 0.5");
        c.setWindowAlpha(L, 1.0f);
        CHECK(std::abs(g_rs.alpha[n] - 0.375f) < 1e-6, "Part 4 review 1: the layer's own change keeps the container's factor");
        containerVisible(L, false);
        CHECK(g_rs.visible[n] == false, "Part 4 review 1: the container hidden hides the layer");
        c.setWindowVisible(L, true, false);
        CHECK(g_rs.visible[n] == false, "Part 4 review 1: the layer's own show does not resurrect it while its container is hidden");
        c.setWindowVisible(170, false, false);
        c.setWindowVisible(170, true, false);
        CHECK(g_rs.visible[n] == false, "Part 4 review 1: nor does its owner returning");
        containerVisible(L, true);
        CHECK(g_rs.visible[n] == true, "Part 4 review 1: the container shown again shows it");
        CHECK(containerAlpha(170, 0.5f) == -1, "Part 4 review 1: a window is not a layer surface");
    }
    {   // Part 4 review NIT: a window without layers -- the transaction path sends the same RS commands, no flush
        auto r = newSession(171);
        const uint64_t W = r->childNodeId;
        const size_t before = g_rs.ops.size();
        const int flushes = g_rs.flushes;
        oh_rs_set_layer_visible(171, 0);
        oh_rs_set_layer_alpha(171, 0.5f);
        const std::vector<std::string> got(g_rs.ops.begin() + before, g_rs.ops.end());
        CHECK(got == std::vector<std::string>({"visible " + N(W), "alpha " + N(W)}) && g_rs.flushes == flushes,
              "Part 4: a window without layers: one SetVisible and one SetAlpha on its node, no flush");
    }
    {   // Part 4: the detach worker keeps the order of the releases
        auto r = newSession(172);
        const int32_t A1 = c.attachLayerSurface(172, "svO1", 100, 100, -2);
        const int32_t A2 = c.attachLayerSurface(172, "svO2", 100, 100, -2);
        const uint64_t n1 = node(A1), n2 = node(A2);
        g_strictGate.lock();
        g_strictGated = true;
        oh_wm_detach_layer_surface_async(A1);
        oh_wm_detach_layer_surface_async(A2);
        g_strictGate.unlock();
        bool both = false;
        for (int i = 0; i < 200 && !both; ++i) {
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
            both = g_rs.destroyed.count(n1) && g_rs.destroyed.count(n2);
        }
        g_strictGated = false;
        CHECK(both && opIndex("destroy " + N(n1)) < opIndex("destroy " + N(n2)), "Part 4: two queued detaches run in order");
    }
    {   // B-4 Part 3 (D-2): a layer's z re-places it in its owner's group
        auto r = newSession(160);
        const uint64_t H = r->childNodeId;
        const int32_t La = c.attachLayerSurface(160, "svZa", 100, 100, -2);
        const int32_t Lb = c.attachLayerSurface(160, "svZb", 100, 100, -2);
        expectRoot(r, {node(La), node(Lb), H}, "Part 3: two default layers below the window");
        CHECK(subLayer(Lb, 1) == 0, "Part 3: the z through setLayerState");
        expectRoot(r, {node(La), H, node(Lb)}, "Part 3: z +1 (setZOrderOnTop) moves the layer above the window's hwui node");
        CHECK(subLayer(Lb, -1) == 0, "Part 3: back below");
        expectRoot(r, {node(La), node(Lb), H}, "Part 3: z -1 (media overlay): below the window, above the -2 layer");
        const size_t ops = g_rs.ops.size();
        CHECK(subLayer(Lb, -1) == 0 && g_rs.ops.size() == ops, "Part 3: the same z changes nothing");
        CHECK(subLayer(160, 1) == -1, "Part 3: a window is not a layer surface");
    }
    {   // PR-B review B4: setLayerState is versioned -- an update not newer than the last applied is dropped whole
        auto r = newSession(173);
        const uint64_t H = r->childNodeId;
        const int32_t L = c.attachLayerSurface(173, "svV", 100, 100, -2);
        const uint64_t n = node(L);
        C::LayerState s;
        s.mask = C::kLayerRect | C::kLayerSubLayer | C::kLayerContainerAlpha | C::kLayerAlpha;
        s.x = 5; s.y = 6; s.w = 80; s.h = 60; s.subLayer = 1; s.containerAlpha = 0.5f; s.alpha = 0.5f;
        CHECK(c.setLayerState(L, 50, s) == 0 && g_rs.rect[n] == std::vector<float>({5, 6, 80, 60})
              && std::abs(g_rs.alpha[n] - 0.25f) < 1e-6, "B4: version 50 applied: bounds (5, 6, 80, 60), alpha 0.5 x 0.5");
        expectRoot(r, {H, n}, "B4: and its z (+1): above the window's hwui node");
        C::LayerState old;
        old.mask = C::kLayerRect | C::kLayerSubLayer | C::kLayerContainerAlpha;
        old.x = 0; old.y = 0; old.w = 100; old.h = 100; old.subLayer = -2; old.containerAlpha = 1.0f;
        size_t ops = g_rs.ops.size();
        CHECK(c.setLayerState(L, 49, old) == 1 && g_rs.ops.size() == ops && g_rs.rect[n] == std::vector<float>({5, 6, 80, 60}),
              "B4: an older version (a stale replay) is dropped whole: no RS command");
        expectRoot(r, {H, n}, "B4: the stale z is not applied");
        CHECK(c.setLayerState(L, 50, old) == 1 && g_rs.ops.size() == ops, "B4: the same version again is dropped too");
        CHECK(c.setLayerState(L, 51, s) == 0 && g_rs.ops.size() == ops, "B4: a newer update with the same values sends nothing");
        C::LayerState hide; hide.mask = C::kLayerContainerVisible; hide.containerVisible = false;
        CHECK(c.setLayerState(L, 52, hide) == 0 && g_rs.visible[n] == false, "B4: the container hidden: the node hidden");
        {   // review: a layer without a node refuses before anything changes -- its version is not used up
            C::RecordPtr rr; C::ChildPtr ch; c.resolveWindow(L, rr, ch);
            { std::lock_guard<std::mutex> l(rr->m); ch->nodeId = 0; }
            CHECK(c.setLayerState(L, 70, hide) == -1, "B4 review: no node: refused");
            { std::lock_guard<std::mutex> l(rr->m); ch->nodeId = n; }
            C::LayerState show; show.mask = C::kLayerContainerVisible; show.containerVisible = true;
            CHECK(c.setLayerState(L, 70, show) == 0 && g_rs.visible[n] == true, "B4 review: and version 70 was not used up");
        }
        CHECK(c.setLayerState(9999, 53, s) == -1, "B4: an unknown alias is refused");
        CHECK(c.setLayerState(173, 54, s) == -1, "B4: a window is not a layer surface");
        CHECK(oh_wm_set_layer_state(L, 75, C::kLayerRect, 1, 2, 30, 40, 1, 1, 0, 1, 1) == 0
              && g_rs.rect[n] == std::vector<float>({1, 2, 30, 40}), "B4: the C face reaches setLayerState");
    }
    {   // PR-B review B3: transaction bounds are ordered against the layer's and its owner's teardown
        auto r = newSession(174);
        const int32_t L = c.attachLayerSurface(174, "svB3", 100, 100, -2);
        const uint64_t n = node(L);
        g_rs.ops.clear();
        Interleave il;
        il.arm("bounds", n, [&]() { c.detachLayerSurface(L); });
        oh_rs_set_layer_bounds(L, 1, 2, 30, 40);
        il.join();
        CHECK(il.fired && !il.doneInHook, "B3: a detach cannot finish while the layer's bounds are being sent");
        CHECK(nothingAfterDestroy(n) && opIndex("bounds " + N(n)) < opIndex("destroy " + N(n)),
              "B3: the bounds reach the node before its destroy, nothing after");
        const size_t ops = g_rs.ops.size();
        oh_rs_set_layer_bounds(L, 1, 2, 30, 40);
        CHECK(g_rs.ops.size() == ops, "B3: bounds for a detached layer: refused, nothing sent");
        // the owner torn down while setLayerState sends the layer's rect
        auto r2 = newSession(175);
        const int32_t L2 = c.attachLayerSurface(175, "svB3o", 100, 100, -2);
        const uint64_t n2 = node(L2);
        Interleave il2;
        il2.arm("bounds", n2, [&]() { auto taken = c.take(175); c.destroyChildNode(taken); });
        C::LayerState s; s.mask = C::kLayerRect | C::kLayerAlpha; s.x = 3; s.y = 4; s.w = 50; s.h = 60; s.alpha = 0.5f;
        CHECK(c.setLayerState(L2, 60, s) == 0, "B3: setLayerState sent the layer's state");
        il2.join();
        CHECK(il2.fired && !il2.doneInHook, "B3: the owner's teardown cannot finish while the layer's state is being sent");
        CHECK(nothingAfterDestroy(n2) && opIndex("alpha " + N(n2)) < opIndex("destroy " + N(n2)),
              "B3: the whole state lands before the layer's destroy, nothing after");
        CHECK(c.setLayerState(L2, 61, s) == -1, "B3: and the layer is gone afterwards (refused)");
        // a window's own transaction bounds: the same ordered path, on its child node
        auto r3 = newSession(176);
        oh_rs_set_layer_bounds(176, 0, 0, 640, 480);
        CHECK(g_rs.rect[r3->childNodeId] == std::vector<float>({0, 0, 640, 480}), "B3: a window's bounds reach its child node");
    }
    {   // Surface design F3 invariant (westlake 6b80c26): an empty rect never overwrites a window / content node or a layer
        auto r = newSession(177);
        const int32_t L = c.attachLayerSurface(177, "svF3", 100, 100, -2);
        const uint64_t n = node(L), content = r->childNodeId;
        oh_rs_set_layer_bounds(L, 5, 6, 80, 60);
        oh_rs_set_layer_bounds(177, 0, 0, 640, 480);
        auto countF3 = [](const std::string& who, int32_t w) {
            int k = 0; const std::string a = who + "=" + std::to_string(w) + " empty rect [";
            for (const auto& l : g_wlog) if (l.find(a) != std::string::npos && l.find("] not written (") != std::string::npos) ++k;
            return k; };
        const int bc = g_rs.boundsCalls[content], bn = g_rs.boundsCalls[n];
        const int fc = g_rs.frameCalls[content], fn = g_rs.frameCalls[n];
        const size_t ops = g_rs.ops.size();
        const float nan = std::nanf(""), inf = INFINITY;
        const float bad[11][4] = { {0, 0, 0, 0}, {5, 6, 0, 10}, {5, 6, 10, 0}, {5, 6, nan, 10}, {5, 6, 10, nan},
                                   {5, 6, -10, 100}, {5, 6, 100, -10}, {5, 6, inf, 10}, {5, 6, 10, inf}, {5, 6, -inf, 10},
                                   {5, 6, nan, nan} };
        bool allRefused = true;
        for (const auto& b : bad) {
            allRefused = allRefused && c.setWindowBounds(177, b[0], b[1], b[2], b[3]) == -2 && c.setWindowBounds(L, b[0], b[1], b[2], b[3]) == -2;
            oh_rs_set_layer_bounds(177, b[0], b[1], b[2], b[3]);
            oh_rs_set_layer_bounds(L, b[0], b[1], b[2], b[3]);
        }
        CHECK(allRefused, "F3: setWindowBounds refuses 0, negative, NaN and inf in w or h (-2) for a window and a layer");
        CHECK(g_rs.boundsCalls[content] == bc && g_rs.boundsCalls[n] == bn && g_rs.ops.size() == ops,
              "F3: no bounds command reaches the content node or the layer node");
        CHECK(g_rs.frameCalls[content] == fc && g_rs.frameCalls[n] == fn, "F3 review N1: no frame command reaches either");
        CHECK(g_rs.rect[content] == std::vector<float>({0, 0, 640, 480}) && g_rs.rect[n] == std::vector<float>({5, 6, 80, 60}),
              "F3: both nodes keep their last rect");
        {
            C::RecordPtr rr; C::ChildPtr ch; c.resolveWindow(L, rr, ch);
            std::lock_guard<std::mutex> l(rr->m);
            CHECK(ch->hasRect && ch->rectX == 5 && ch->rectY == 6 && ch->rectW == 80 && ch->rectH == 60,
                  "F3: the layer's recorded rect is unchanged");
        }
        CHECK(countF3("setWindowBounds: window", 177) == 1 && countF3("setWindowBounds: window", L) == 1,
              "F3: the refusal said once per window (content node, layer)");
        // review N2: the line the board check (pb_strict w1) pairs with the zero-size ENTER trace, pinned whole
        CHECK(wlogHas("setWindowBounds: window=177 empty rect [0.0,0.0,0.0,0.0] not written (invariant: an empty rectangle "
                      "never overwrites a window / content node or a layer node; Android hides by visibility, not by a 0x0 "
                      "rect; westlake 6b80c26)", ""), "F3 review N2: the refusal line's format, whole");
        CHECK(wlogHas("setWindowBounds: window=" + std::to_string(L) + " empty rect [0.0,0.0,0.0,0.0] not written (", ""),
              "F3 review N2: the layer's refusal names the alias with [x,y,w,h] not written");
        oh_rs_set_layer_bounds(177, 1, 2, 300, 400);
        oh_rs_set_layer_bounds(L, 7, 8, 90, 70);
        CHECK(g_rs.rect[content] == std::vector<float>({1, 2, 300, 400}) && g_rs.rect[n] == std::vector<float>({7, 8, 90, 70})
              && g_rs.frameCalls[content] == fc + 1 && g_rs.frameCalls[n] == fn + 1,
              "F3: a non-empty rect still lands on both (bounds and frame)");
        // review S1: setLayerState, the other writer of a layer node's bounds -- the empty rect dropped, the rest applied
        const int bn2 = g_rs.boundsCalls[n], fn2 = g_rs.frameCalls[n];
        C::LayerState e; e.mask = C::kLayerRect | C::kLayerAlpha; e.x = 1; e.y = 1; e.w = 0; e.h = 0; e.alpha = 0.5f;
        CHECK(c.setLayerState(L, 900, e) == 0, "F3 review S1: setLayerState with an empty rect still applies (0)");
        CHECK(g_rs.boundsCalls[n] == bn2 && g_rs.frameCalls[n] == fn2 && g_rs.rect[n] == std::vector<float>({7, 8, 90, 70}),
              "F3 review S1: no bounds / frame from setLayerState's empty rect");
        CHECK(g_rs.alpha[n] == 0.5f, "F3 review S1: the rest of the update (alpha) applied");
        {
            C::RecordPtr rr; C::ChildPtr ch; c.resolveWindow(L, rr, ch);
            std::lock_guard<std::mutex> l(rr->m);
            CHECK(ch->rectW == 90 && ch->rectH == 70, "F3 review S1: the layer's recorded rect is unchanged");
        }
        e.w = nan; e.h = 10;
        CHECK(oh_wm_set_layer_state(L, 901, C::kLayerRect, 1, 1, nan, 10, 1, 1, 0, 0.5f, 1) == 0
              && g_rs.boundsCalls[n] == bn2, "F3 review S1: the C face with NaN: dropped too");
        CHECK(countF3("setLayerState: alias", L) == 1 && wlogHas("setLayerState: alias=" + std::to_string(L)
              + " empty rect [1.0,1.0,0.0,0.0] not written (", ""), "F3 review S1: said once per layer, [x,y,w,h] not written");
        C::LayerState g; g.mask = C::kLayerRect; g.x = 2; g.y = 3; g.w = 40; g.h = 50;
        CHECK(c.setLayerState(L, 902, g) == 0 && g_rs.rect[n] == std::vector<float>({2, 3, 40, 50}),
              "F3 review S1: a non-empty layer-state rect still lands");
    }
    {   // F3 review N3 / N4: a window without a node answers -1 first and keeps its line; a new content node gets a new one
        C& cc = C::getInstance();
        auto rr = std::make_shared<C::SessionRecord>();
        rr->persistentId = 179; rr->width = 100; rr->height = 100; rr->windowNodeId = ++g_rs.nextId;
        { std::lock_guard<std::mutex> l(cc.tableMutex_); cc.sessions_[179] = rr; }
        auto said = [] { int k = 0; for (const auto& l : g_wlog) if (l.find("setWindowBounds: window=179 empty rect") != std::string::npos) ++k; return k; };
        CHECK(cc.setWindowBounds(179, 0, 0, 0, 0) == -1 && said() == 0, "F3 review N3: no node: -1, the empty-rect line not spent");
        CHECK(cc.createChildNode(rr, "w179"), "F3 review N4: the content node made");
        CHECK(cc.setWindowBounds(179, 0, 0, 0, 0) == -2 && cc.setWindowBounds(179, 0, 0, 0, 0) == -2 && said() == 1,
              "F3 review N3: with a node: -2, said once");
        // N3 on its own (no createChildNode in between to reset the flag): the node gone, then back
        auto r180 = newSession(180);
        const uint64_t keep = r180->childNodeId;
        { std::lock_guard<std::mutex> l(r180->m); r180->childNodeId = 0; }
        auto said180 = [] { int k = 0; for (const auto& l : g_wlog) if (l.find("setWindowBounds: window=180 empty rect") != std::string::npos) ++k; return k; };
        CHECK(cc.setWindowBounds(180, 0, 0, 0, 0) == -1 && said180() == 0, "F3 review N3: node 0: -1 (has no child node)");
        { std::lock_guard<std::mutex> l(r180->m); r180->childNodeId = keep; }
        CHECK(cc.setWindowBounds(180, 0, 0, 0, 0) == -2 && said180() == 1, "F3 review N3: the line was not spent by the -1");
        cc.destroyChildNode(rr);
        CHECK(cc.createChildNode(rr, "w179b"), "F3 review N4: the content node made again");
        CHECK(cc.setWindowBounds(179, 0, 0, 0, 0) == -2 && said() == 2, "F3 review N4: the new node's first refusal is said");
    }
    CHECK(g_rs.bgAlphaCalls == 0, "D-1: no ability bg alpha command in the whole run");
    std::printf("passed=%d failed=%d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
'''


def sources(cpp, hdr):
    hdr = re.sub(r'^#include\s+"(?!root_child_order\.h|b4_layer_switch\.h)[^"]*".*$', '', hdr, flags=re.M)
    hdr = re.sub(r'^#include\s+<jni\.h>.*$', '', hdr, flags=re.M)
    cut = ''.join(block(cpp, r'^[^\n;{}]*\bOhSceneSessionClient::%s\(' % f) for f in FUNCS)
    nb = re.search(r'^namespace \{\nbool FirstB4Note.*?^\}  // namespace\n', cpp, re.M | re.S)
    if not nb:
        raise SystemExit('FirstB4Note not found')
    cut = nb.group(0) + cut
    # B-4 Part 4: the detach worker (its globals and the async export)
    w = re.search(r'^namespace \{\nstd::mutex& g_detachMutex = .*?^\}  // namespace\n', cpp, re.M | re.S)
    if not w:
        raise SystemExit('detach worker globals not found')
    worker = w.group(0) + block(cpp, r'^void oh_wm_detach_layer_surface_async\(').replace(
        'void oh_wm_detach_layer_surface_async(', 'extern "C" void oh_wm_detach_layer_surface_async(', 1)
    # the transaction entry points (Part 4 review NIT: a window without layers = the same RS commands, no flush)
    for f in ('oh_rs_set_layer_visible', 'oh_rs_set_layer_alpha', 'oh_rs_set_layer_bounds'):
        worker += block(cpp, r'^void %s\(' % f).replace('void %s(' % f, 'extern "C" void %s(' % f, 1)
    # PR-B review B3 / B4: the layer-state face of the SurfaceControl bridge
    worker += block(cpp, r'^int32_t oh_wm_set_layer_state\(').replace('int32_t oh_wm_set_layer_state(',
                                                                       'extern "C" int32_t oh_wm_set_layer_state(', 1)
    # make the private parts reachable from the driver
    hdr = hdr.replace('private:', 'public:')
    # rsOrder -> TrackedMutex (thread-local held count for the disconnect detector); every rsOrder lock is named order
    def tracked(s):
        s = s.replace('std::mutex rsOrder;', 'TrackedMutex rsOrder;')
        s = re.sub(r'std::(unique_lock|lock_guard)<std::mutex>(\s*&?\s*)(order|subOrder)\b', r'std::\1<TrackedMutex>\2\3', s)
        s = re.sub(r'std::unique_lock<std::mutex>\((\w+)->rsOrder\)', r'std::unique_lock<TrackedMutex>(\1->rsOrder)', s)
        return s
    hdr = tracked(hdr)
    cut = tracked(cut)
    client = PRELUDE + hdr + GLUE + cut + '}  // namespace oh_adapter\n' + worker
    driver = PRELUDE + hdr + 'struct RsSim { std::map<uint64_t, std::vector<uint64_t>> kids; std::set<uint64_t> destroyed; ' \
        'std::map<uint64_t, bool> visible; std::map<uint64_t, int> boundsCalls; std::vector<std::string> ops; ' \
        'int flushes = 0; uint64_t nextId = 1000; std::map<uint64_t, int> bgAlpha; int bgAlphaCalls = 0; ' \
        'std::map<uint64_t, float> alpha; std::map<uint64_t, std::vector<float>> rect; ' \
        'std::map<uint64_t, int> frameCalls; };\n'
    return client, driver


def run(root, cxx):
    cpp, hdr = (root / CPP).read_text(), (root / HDR).read_text()
    out = []
    if cxx is None:
        return 0, 0, ['SKIP: no clang++ / g++'], True
    client, driver = sources(cpp, hdr)
    # the detach worker's state is never destroyed: a waiter on a destroyed condition variable hangs exit() under glibc
    for decl in ('std::mutex& g_detachMutex = *new std::mutex();', 'std::condition_variable& g_detachCv = *new std::condition_variable();',
                 'std::deque<int32_t>& g_detachQueue = *new std::deque<int32_t>();'):
        if decl not in cpp:
            out.append('FAIL the detach worker state must never be destroyed: %s' % decl)
    static_failed = sum(1 for l in out if l.startswith('FAIL'))
    driver = '#include <set>\n' + driver + MAIN
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        shutil.copy(root / MODEL, td / 'root_child_order.h')
        shutil.copy(root / SWITCH, td / 'b4_layer_switch.h')
        objs = []
        for n, text in (('client', client), ('main', driver)):
            (td / (n + '.cpp')).write_text(text)
            r = subprocess.run([cxx, '-std=c++17', '-c', '-w', '-I', str(td), str(td / (n + '.cpp')),
                                '-o', str(td / (n + '.o'))], capture_output=True, text=True)
            if r.returncode:
                return 0, 1, ['FAIL compile %s:\n%s' % (n, r.stderr[-4000:])], False
            objs.append(str(td / (n + '.o')))
        r = subprocess.run([cxx] + objs + ['-o', str(td / 't'), '-lpthread'], capture_output=True, text=True)
        if r.returncode:
            return 0, 1, ['FAIL link:\n' + r.stderr[-4000:]], False
        try:
            r = subprocess.run([str(td / 't')], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            # a hang (a lock the run can never get) is a failed run, not a harness error
            return 0, 1, ['FAIL behaviour binary hung (no result within 60 s)'], False
        passed = failed = 0
        for l in r.stdout.splitlines():
            if l.startswith('FAIL') or l.startswith('  '):
                out.append(l)
            m = re.match(r'passed=(\d+) failed=(\d+)', l)
            if m:
                passed, failed = int(m.group(1)), int(m.group(2))
        if r.returncode and failed == 0:
            failed = 1
            out.append('FAIL behaviour binary rc=%d %s' % (r.returncode, r.stderr[-500:]))
    return passed, failed + static_failed, out, False


MUTATIONS = [
    ('F3: empty-rect guard removed', CPP,
     '            refused = RefuseEmptyRectLocked(w, h, (child != nullptr) ? child->emptyRectNoted : rec->emptyRectNoted, say);\n',
     ''),
    ('F3: the guard ahead of the node lookup (review N3)', CPP, '        if (nodeId != 0) {\n            refused = RefuseEmptyRectLocked',
     '        if (true) {\n            refused = RefuseEmptyRectLocked'),
    ('F3: the rule lets inf through', HDR, 'return !(std::isfinite(w) && std::isfinite(h) && w > 0.0f && h > 0.0f);',
     'return !(w > 0.0f && h > 0.0f);'),
    ('F3: setLayerState sends an empty rect (review S1)', CPP,
     '                && RefuseEmptyRectLocked(s.w, s.h, child->stateEmptyRectNoted, sayRect);', '                && false;'),
    ('F3: the once flag not reset for a new content node (review N4)', CPP,
     '        rec->emptyRectNoted = false;   // a new content node', '        // a new content node'),
    ('B4 review: no node checked after the version', CPP, '        if (child->nodeId == 0) {\n            return -1;   // nothing changed: no state, no version\n        }\n', ''),
    ('B4: a stale layer state applied', CPP, '        if (version <= child->stateVersion) {', '        if (false) {'),
    ('B4: the same version applied twice', CPP, '        if (version <= child->stateVersion) {', '        if (version < child->stateVersion) {'),
    ('B4: an unchanged rect sent again', CPP, '        if ((s.mask & kLayerRect) != 0 && !rectRefused && !(child->hasRect',
     '        if ((s.mask & kLayerRect) != 0 && !rectRefused && (true || child->hasRect'),
    ('B4: a layer z not re-placed', CPP, '            steps = PlaceInRootOrder(rootOrderLocked(rec), {child->nodeId}, true);\n        }\n    }\n    if (sendRect) {',
     '        }\n    }\n    if (sendRect) {'),
    ('B4: the container visibility ignored', CPP, '            child->containerVisible = s.containerVisible;\n', ''),
    ('B3: transaction bounds outside rsOrder', CPP, '    if (!resolveWindowOrdered(windowId, rec, child, order)) {\n        LOGE("setWindowBounds',
     '    if (!resolveWindow(windowId, rec, child)) {\n        LOGE("setWindowBounds'),
    ('B3: layer state outside rsOrder', CPP, '    if (!resolveWindowOrdered(alias, rec, child, order) || child == nullptr || child->layerOwner == 0) {\n        LOGE("setLayerState',
     '    if (!resolveWindow(alias, rec, child) || child == nullptr || child->layerOwner == 0) {\n        LOGE("setLayerState'),
    ('B3: oh_rs_set_layer_bounds unordered again', CPP,
     '    (void)oh_adapter::OhSceneSessionClient::getInstance().setWindowBounds(sessionId, x, y, w, h);',
     '    const uint64_t nid = oh_adapter::OhSceneSessionClient::getInstance().getChildNodeId(sessionId);\n    if (nid != 0) { oh_shim::OhRsSetBounds(nid, x, y, w, h); oh_shim::OhRsSetFrame(nid, x, y, w, h); }'),
    ('model: subLayer 0 counted below', MODEL, 'layers[i].subLayer < 0) {', 'layers[i].subLayer <= 0) {'),
    ('model: creation order reversed', MODEL, ': a.seq < b.seq;', ': a.seq > b.seq;'),
    ('model: dim above the window\'s layers', MODEL,
     '''        if (!dimPlaced && w.windowId == in.dimBelowWindow) {
            order.push_back(in.dimNode);
            dimPlaced = true;
        }
        for (size_t i = 0; i < layers.size(); ++i) {
            if (layers[i].owner == w.windowId && layers[i].subLayer < 0) {
                order.push_back(layers[i].node);
                used[i] = true;
            }
        }''',
     '''        for (size_t i = 0; i < layers.size(); ++i) {
            if (layers[i].owner == w.windowId && layers[i].subLayer < 0) {
                order.push_back(layers[i].node);
                used[i] = true;
            }
        }
        if (!dimPlaced && w.windowId == in.dimBelowWindow) {
            order.push_back(in.dimNode);
            dimPlaced = true;
        }'''),
    ('model: adds in caller order', MODEL, '    std::sort(placed.begin(), placed.end());\n', ''),
    ('root window ignored in the order', CPP, '            in.windows.push_back({rec->persistentId, rec->childNodeId});\n', ''),
    ('move leaves the layers behind', CPP,
     '''            for (const ChildPtr& l : rec->layerSurfaces) {
                if (l->layerOwner == windowId) {
                    group.push_back(l->nodeId);''',
     '''            for (const ChildPtr& l : rec->layerSurfaces) {
                if (l->layerOwner == -windowId) {
                    group.push_back(l->nodeId);'''),
    ('move of the root window not recorded', CPP, '                rec->rootWindowPos = rec->extraWindows.size();\n', ''),
    ('detach below the root does not shift rootWindowPos', CPP,
     '''            rec->extraWindows.erase(rec->extraWindows.begin() + static_cast<std::ptrdiff_t>(i));
            if (i < rec->rootWindowPos) {
                --rec->rootWindowPos;
            }''',
     '''            rec->extraWindows.erase(rec->extraWindows.begin() + static_cast<std::ptrdiff_t>(i));'''),
    ('dim not retargeted on detach', CPP, '                rec->dimBelowWindow = next;\n', ''),
    ('detach refusal of a layer alias dropped', CPP, '            } else if (isLayer) {', '            } else if (false) {'),
    ('task window detach keeps its layers', CPP, '            layers = takeLayersLocked(rec, windowId, layerAnws);\n', ''),
    ('destroyChildNode keeps the layers', CPP, '        destroyLayerNodes(rootId, layers);\n', ''),
    ('layer windows not abandoned', CPP, '            oh_anw_mark_abandoned(reinterpret_cast<struct ANativeWindow*>(anw));\n', ''),
    ('layer alias shown under a hidden owner', CPP,
     '            visible = visible && child->containerVisible && windowVisibilityLocked(rec, child->layerOwner) == 1;\n', ''),
    ('owner hide does not reach its layers', CPP, '                    layerNodes.emplace_back(l->nodeId, visible && l->visible && l->containerVisible);\n', ''),
    ('layer under a hidden owner starts shown', CPP, '    if (!ownerVisible) {\n        oh_shim::OhRsSetVisible(nodeId, false);\n    }\n', ''),
    ('layer appended instead of placed', CPP, '                    steps = PlaceInRootOrder(rootOrderLocked(rec), {nodeId}, false);\n',
     '                    steps = {{true, nodeId, -1}};\n'),
    ('resolveWindow misses layers', CPP, '{ &rec->extraWindows, &rec->layerSurfaces }) {\n        for (const ChildPtr& c : *list) {',
     '{ &rec->extraWindows }) {\n        for (const ChildPtr& c : *list) {'),
    ('attachTaskWindow does not re-validate under rsOrder', CPP,
     '''        if (it != sessions_.end() && it->second == rec) {
            std::lock_guard<std::mutex> lk(rec->m);
            if (rec->rootNodeId == rootId) {
                const int32_t id = nextWindowId_.fetch_add(1);
                if (id < kFirstTaskWindowId) {
                    idExhausted = true;   // wrapped past INT32_MAX: ids are never reused
                } else {
                    windowId = id;''', '''        {
            std::lock_guard<std::mutex> lk(rec->m);
            if (true) {
                const int32_t id = nextWindowId_.fetch_add(1);
                if (id < kFirstTaskWindowId) {
                    idExhausted = true;   // wrapped past INT32_MAX: ids are never reused
                } else {
                    windowId = id;'''),
    ('createChildNode publishes into a dead record', CPP,
     '        live = it != sessions_.end() && it->second == rec;\n', '        live = true;\n'),
    ('producer disconnected under rsOrder (detach)', CPP,
     '    const auto producers = releaseLayers(rec, {layer});\n    order.unlock();\n    disconnectLayerWindows(anws, producers);\n',
     '    const auto producers = releaseLayers(rec, {layer});\n    disconnectLayerWindows(anws, producers);\n    order.unlock();\n'),
    ('producer disconnected under rsOrder (destroyChildNode)', CPP,
     '    const auto layerProducers = releaseLayers(rec, layers);\n    order.unlock();\n    disconnectLayerWindows(layerAnws, layerProducers);\n    if (!layers.empty()) {',
     '    const auto layerProducers = releaseLayers(rec, layers);\n    disconnectLayerWindows(layerAnws, layerProducers);\n    order.unlock();\n    if (!layers.empty()) {'),
    ('layer producers never disconnected', CPP,
     '            oh_anw_abandon(reinterpret_cast<struct ANativeWindow*>(anw));\n', ''),
    ('layer frame gravity not set', CPP,
     '    oh_shim::OhRsSetFrameGravity(nodeId, static_cast<int32_t>(OHOS::Rosen::Gravity::RESIZE));\n', ''),
    ('Part 4 review 1: the container factor ignored in the layer alpha', CPP,
     '            nodeAlpha = alpha * child->containerAlpha * windowAlphaLocked(rec, child->layerOwner);',
     '            nodeAlpha = alpha * windowAlphaLocked(rec, child->layerOwner);'),
    ('Part 4 review 1: the container hide ignored by the layer\'s own show', CPP,
     '            visible = visible && child->containerVisible && windowVisibilityLocked(rec, child->layerOwner) == 1;',
     '            visible = visible && windowVisibilityLocked(rec, child->layerOwner) == 1;'),
    ('Part 4 review 1: the container hide ignored when the owner returns', CPP,
     '                    layerNodes.emplace_back(l->nodeId, visible && l->visible && l->containerVisible);',
     '                    layerNodes.emplace_back(l->nodeId, visible && l->visible);'),
    ('Part 4: the transaction path flushes', CPP, '    if (flush) {\n        oh_shim::OhRsFlush();', '    if (true) {\n        oh_shim::OhRsFlush();'),
    ('Part 4: a new layer ignores its owner\'s alpha', CPP, '    if (ownerAlpha != 1.0f) {', '    if (false) {'),
    ('Part 4 (glibc exit hang): the worker condition variable destroyed at exit', CPP,
     'std::condition_variable& g_detachCv = *new std::condition_variable();', 'std::condition_variable g_detachCv;'),
    ('Part 4: the worker reverses the order', CPP, '    g_detachQueue.push_back(alias);', '    g_detachQueue.push_front(alias);'),
    ('Part 3 review SF2: the switch-off line on every attempt', CPP, '        if (FirstB4Note(pkg, name, "switch"))', '        if (true)'),
    ('Part 4: the released layer is detached on the caller', CPP,
     '    std::unique_lock<std::mutex> lock(g_detachMutex);\n    g_detachQueue.push_back(alias);',
     '    oh_adapter::OhSceneSessionClient::getInstance().detachLayerSurface(alias);\n'
     '    std::unique_lock<std::mutex> lock(g_detachMutex);\n    if (alias != 0) return;\n    g_detachQueue.push_back(alias);'),
    ('Part 4: the owner alpha does not reach its layers', CPP, '                    layerNodes.emplace_back(l->nodeId, l->alpha * l->containerAlpha * alpha);',
     '                    layerNodes.emplace_back(l->nodeId, l->alpha * l->containerAlpha);'),
    ('Part 4: the layer alpha ignores its owner', CPP, '            nodeAlpha = alpha * child->containerAlpha * windowAlphaLocked(rec, child->layerOwner);',
     '            nodeAlpha = alpha * child->containerAlpha;'),
    ('Part 5: every window counted', CPP, '    if (child != nullptr && child->layerOwner != 0) {\n        // B-4 Part 5',
     '    if (true) {\n        // B-4 Part 5'),
    ('Part 5: session reference dropped before the strict disconnect', CPP,
     '    for (size_t i = 0; i < producers.size(); ++i) {\n        const OHOS::sptr<OHOS::Surface>& p = producers[i];\n        if (p != nullptr) {\n            const auto rc',
     '    for (void* anw : anws) { if (anw != nullptr) { oh_anw_unref_counted(anw); } }\n'
     '    for (size_t i = 0; i < producers.size(); ++i) {\n        const OHOS::sptr<OHOS::Surface>& p = producers[i];\n        if (p != nullptr) {\n            const auto rc'),
    ('Part 5: session reference never given back', CPP, '        oh_anw_unref_counted(anws[i]);\n', ''),
    ('Part 5: hand-off without the caller\'s reference', CPP, '    oh_anw_ref_counted(anw);\n    return anw;', '    return anw;'),
    ('Part 5: a cached hand-off without the caller\'s reference', CPP,
     '        oh_anw_ref_counted(nativeWindow);   // the caller', '        (void)0;   // the caller'),
    ('Part 5: resize without a scoped reference', CPP,
     '        oh_anw_ref_counted(anw);\n    }\n    int rc = oh_anw_set_buffers_dimensions', '    }\n    int rc = oh_anw_set_buffers_dimensions'),
    ('Part 5: a refused strict disconnect still drops the reference', CPP,
     '        if (i < strictRefused.size() && strictRefused[i]) {', '        if (false) {'),
    ('no strict disconnect', CPP, '            const auto rc = p->DisconnectStrictly();\n', '            const int rc = 0;\n'),
    ('strict disconnect after the window disconnect', CPP,
     '    for (size_t i = 0; i < producers.size(); ++i) {\n        const OHOS::sptr<OHOS::Surface>& p = producers[i];\n        if (p != nullptr) {\n            const auto rc',
     '    for (void* anw : anws) { if (anw != nullptr) { oh_anw_abandon(reinterpret_cast<struct ANativeWindow*>(anw)); } }\n'
     '    for (size_t i = 0; i < producers.size(); ++i) {\n        const OHOS::sptr<OHOS::Surface>& p = producers[i];\n        if (p != nullptr) {\n            const auto rc'),
    ('setDim does not re-decide (dimPlace)', CPP,
     '                if (main->dimPlace != SessionRecord::DimPlace::NONE) {\n                    stale = "another setDim placed a dim layer";',
     '                if (false) {\n                    stale = "another setDim placed a dim layer";'),
    ('setDim ignores every re-validation', CPP,
     '            if (stale != nullptr) {\n                if (subOrder.owns_lock()) {',
     '            if (false) {\n                if (subOrder.owns_lock()) {'),
    ('SUB placement not under the sub rsOrder', CPP,
     '                subOrder = std::unique_lock<std::mutex>(subRec->rsOrder);\n            }\n            const char* stale',
     '                static TrackedMutex notTheSubsLock;   // locked per call: no ordering with the sub\n'
     '                subOrder = std::unique_lock<TrackedMutex>(notTheSubsLock);\n            }\n            const char* stale'),
    ('removeDim SUB not under the sub rsOrder', CPP,
     '            subOrder = std::unique_lock<std::mutex>(sub->rsOrder);\n            std::lock_guard<std::mutex> lk(sub->m);\n            holderRoot = sub->rootNodeId;',
     '            std::lock_guard<std::mutex> lk(sub->m);\n            holderRoot = sub->rootNodeId;'),
    ('dim sub disconnect takes by bare id', CPP, '    RecordPtr rec = takeIf(persistentId, expected);',
     '    RecordPtr rec = take(persistentId);'),
    ('removeDim finds the dim holder by id', CPP, '        const RecordPtr& sub = bound;   // never find(dimSub)',
     '        RecordPtr sub = find(dimSub);   // never find(dimSub)'),
    ('removeDim disconnects by bare id', CPP, '        disconnectDimSub(dimSub, bound);', '        disconnect(dimSub);'),
    ('setDim reuses a dead SUB holder', CPP, '            if (!live) {\n                LOGW("setDim: session', '            if (false) {\n                LOGW("setDim: session'),
    ('setDim properties outside rsOrder', CPP,
     '    std::lock_guard<std::mutex> order(main->rsOrder);\n    uint64_t blurId = 0;',
     '    uint64_t blurId = 0;'),
    ('onUpdateRect outside rsOrder', CPP,
     '    std::unique_lock<std::mutex> order(rec->rsOrder);\n    bool sizeChanged = false;',
     '    static TrackedMutex notTheRecordsLock;\n    std::unique_lock<TrackedMutex> order(notTheRecordsLock);\n    bool sizeChanged = false;'),
    ('abandon after the node is gone', CPP,
     '''    markLayerWindowsAbandoned(anws);
    destroyLayerNodes(rootId, {layer});
    oh_shim::OhRsFlush();''', '''    destroyLayerNodes(rootId, {layer});
    oh_shim::OhRsFlush();
    markLayerWindowsAbandoned(anws);'''),
    ('switch ignored', CPP, '    if (!decision.layer) {\n        if (FirstB4Note(pkg, name, "switch"))', '    if (false) {\n        if (FirstB4Note(pkg, name, "switch"))'),
    ('switch sees no package', CPP, '        pkg = rec->bundleName;\n', ''),
    ('switch reads the main parameter twice', CPP, 'readParam(kB4LayerParam), readParam(kB4LayerOffParam)',
     'readParam(kB4LayerParam), readParam(kB4LayerParam)'),
    ('detach sends its RS commands after unlock (no rsOrder)', CPP,
     '    std::unique_lock<std::mutex> order(rec->rsOrder);\n    ChildPtr layer;\n',
     '    TrackedMutex notTheRecordsLock;\n    std::unique_lock<TrackedMutex> order(notTheRecordsLock);\n    ChildPtr layer;\n'),
    ('attach not ordered', CPP,
     '!resolveWindowOrdered(ownerWindowId, again, againChild, order) || again != rec) {',
     '!resolveWindow(ownerWindowId, again, againChild) || again != rec) {'),
    ('task window detach not ordered', CPP,
     '        order = std::unique_lock<std::mutex>(held->rsOrder);\n',
     '        static TrackedMutex notTheRecordsLock;   // locked and released per call: no ordering with the record\n'
     '        order = std::unique_lock<TrackedMutex>(notTheRecordsLock);\n'),
    ('producer disconnected under rsOrder (detachTaskWindow)', CPP,
     '        child->producer = nullptr;\n    }\n    order.unlock();\n    disconnectLayerWindows(layerAnws, layerProducers);\n',
     '        child->producer = nullptr;\n    }\n    disconnectLayerWindows(layerAnws, layerProducers);\n    order.unlock();\n'),
    ('ordered resolve does not re-check', CPP,
     '    if (!resolveWindow(windowId, again, child) || again != rec) {', '    if (false) {'),
    ('childListedLocked always true', CPP,
     'bool OhSceneSessionClient::childListedLocked(const RecordPtr& rec, const ChildPtr& child)\n{\n',
     'bool OhSceneSessionClient::childListedLocked(const RecordPtr& rec, const ChildPtr& child)\n{\n    return true;\n'),
    ('queueBuffer on an abandoned window', ANW,
     '    if (!a) return -EINVAL;\n    if (a->abandoned.load(std::memory_order_acquire)) return -ENODEV;\n'
     '    OHNativeWindowBuffer* ohBuf = unwrap_aosp_buffer(a, buf);\n    if (!ohBuf) return -EINVAL;\n'
     # 16a89207 (T25) put the CPU-lock check here; without it the first four lines also match cancelBuffer (T194)
     '    if (oh_cpu::opBegin(a->oh) != 0) return -EBUSY;   // T25: a CPU buffer is locked on this OH window\n'
     '    const int64_t qStartNs',
     '    if (!a) return -EINVAL;\n'
     '    OHNativeWindowBuffer* ohBuf = unwrap_aosp_buffer(a, buf);\n    if (!ohBuf) return -EINVAL;\n'
     '    if (oh_cpu::opBegin(a->oh) != 0) return -EBUSY;   // T25: a CPU buffer is locked on this OH window\n'
     '    const int64_t qStartNs'),
    ('IS_VALID stays 1 when abandoned', ANW,
     '            *value = a->abandoned.load(std::memory_order_acquire) ? 0 : 1;   // B-4 layer detached\n',
     '            *value = 1;\n'),
    ('perform on an abandoned window', ANW,
     '    if (a == nullptr || a->abandoned.load(std::memory_order_acquire)) {', '    if (a == nullptr) {'),
    ('perform: the early exit loses -EINVAL (review r3 NIT-2R regex)', ANW,
     '(a == nullptr) ? -EINVAL : -ENODEV;', '(a == nullptr) ? -ENODEV : -ENODEV;'),
]


ANW_OPS = ['aanw_dequeueBuffer', 'aanw_queueBuffer', 'aanw_cancelBuffer', 'aanw_perform', 'aanw_setSwapInterval']
# The abandoned-window refusal: plain, or (WL-1121-B1) dequeueBuffer's through its out-param writer and perform's early
# exit that answers the out-params and returns -ENODEV.
GUARDS = ('if (a->abandoned.load(std::memory_order_acquire)) return -ENODEV;',
          'if (a->abandoned.load(std::memory_order_acquire)) return fail(-ENODEV);',
          'if (a == nullptr || a->abandoned.load(std::memory_order_acquire)) {')


def anw_static(root):
    """Every shim op answers -ENODEV for an abandoned window before it touches a->oh."""
    src = (root / ANW).read_text()
    fails = []
    for f in ANW_OPS:
        body = block(src, r'^int %s\(' % f)
        g = min((body.find(x) for x in GUARDS if x in body), default=-1)
        o = body.find('a->oh')
        if g >= 0 and GUARDS[2] in body:
            # perform's early exit (up to the dispatch's `int rc = 0;`) must still answer -ENODEV for an abandoned window
            e = body.find(GUARDS[2])
            # -EINVAL and -ENODEV as its two answers, either order, any spacing (review r3 NIT-2R)
            if not re.search(r'-EINVAL\s*:\s*-ENODEV|-ENODEV\s*:\s*-EINVAL', body[e:body.find('int rc = 0;', e)]):
                g = -1
        if g < 0 or (0 <= o < g):
            fails.append('FAIL static: %s does not refuse an abandoned window first' % f)
    q = src[src.index('case NATIVE_WINDOW_IS_VALID:'):]
    q = q[:q.index('return 0;')]
    if 'abandoned' not in q or '? 0 : 1' not in q:
        fails.append('FAIL static: NATIVE_WINDOW_IS_VALID does not answer 0 for an abandoned window')
    return len(ANW_OPS) + 1 - len(fails), len(fails), fails


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor in the file its loop copies
        for name, f, a, b in MUTATIONS:
            mutanchors.check(name, (ROOT / f).read_text(), a)
        mutanchors.done(len(MUTATIONS))
    cxx = shutil.which('clang++') or shutil.which('g++')
    if '--require-cxx' in sys.argv and cxx is None:
        print('host_layer_surface_test: no C++ compiler')
        return 3
    passed, failed, out, skipped = run(ROOT, cxx)
    sp, sf, so = anw_static(ROOT)
    passed, failed, out = passed + sp, failed + sf, out + so
    for l in out:
        print(l)
    print('passed=%d failed=%d' % (passed, failed))
    rc = 1 if failed else 0
    if '--selftest-mutations' in sys.argv and not skipped:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in (CPP, HDR, MODEL, SWITCH, ANW):
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                p2, f2, o2, _ = run(td, cxx)
                sp2, sf2, so2 = anw_static(td)
                f2, o2 = f2 + sf2, o2 + so2
                killed = f2 > 0
                survived += 0 if killed else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if killed else 'SURVIVED', name,
                                            ('  <- ' + o2[0].splitlines()[0][:100]) if o2 else ''))
        print('mutations: %d survived' % survived)
        rc = rc or (1 if survived else 0)
    return rc


if __name__ == '__main__':
    sys.exit(main())
