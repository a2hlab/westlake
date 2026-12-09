/*
 * blast_buffer_queue_bridge.cpp -- OhBlastQueue: the adapter's
 * android.graphics.BLASTBufferQueue.
 * Design: doc/design/core-service/blast_buffer_queue_adapter_design_v3.html
 *         (ch.7 design, ch.8 per-gap plans, ch.9 stages).  Stage B-1.
 *
 * Why it exists: AOSP 17 ViewRootImpl builds a BLASTBufferQueue for every
 * window unconditionally (the AOSP 14 useBLAST()/ADD_FLAG_USE_BLAST gate is
 * gone).  The real BBQ is an in-process BufferQueue CONSUMER that packs each
 * frame into a SurfaceFlinger transaction: its initialize() already asks
 * SurfaceFlinger for getMaxAcquiredBufferCount and dies on the null
 * ISurfaceComposer (device 2026-11-11, main thread, BLASTBufferQueue.cpp:207).
 * There is no SurfaceFlinger here, and holding a consumer in the app process
 * would break the surface invariant I6, so the whole class is re-registered:
 * no real BLASTBufferQueue is ever created in this process.
 *
 * What OhBlastQueue is: the holder of the window session's producer.  It binds
 * to the session through the adapter SurfaceControl (oh_sc_session_id), hands
 * out the session's AdapterAnw as the Java Surface (ViewRootImpl then
 * transferFrom()s it into mSurface and gives it to the renderer), and forwards
 * the default-buffer-size role of BBQ.update to setProducerBufferGeometry.
 *
 * Stage boundary (approved 2026-11-11): the BLAST sync family and the four
 * callback setters get their real OH-backed behaviour in B-2 (design 8.2, 8.3,
 * 8.6).  Until then each such call is reported with a "[PARTIAL] B-2 pending"
 * line instead of being silently accepted.
 *
 * HardwareRenderer side: libhwui's android_graphics_HardwareRenderer.cpp patch
 * hands hwui nullptr for adapter SurfaceControl / BBQ handles and routes adapter
 * Transactions of nMergeWithNextTransaction / nGatherPendingTransactions here
 * (oh_bbq_* exports at the end of this file).
 */
#include <jni.h>

#include <atomic>
#include <cstdint>
#include <mutex>
#include <string>
#include <unordered_map>
#include <unordered_set>

#include "oh_scene_session_client.h"   // setProducerBufferGeometry (session producer)

#include "hilog/log.h"
#undef  LOG_DOMAIN
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#undef  LOG_TAG
#define LOG_TAG "OH_BBQBridge"
#define BBQ_TAG "OH_BBQBridge"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// Per-call trace of every OhBlastQueue native.  Diagnostic switch (engineering
// rule 2): 0 = off.  Errors, [PARTIAL] lines and the override proof are not gated.
#ifndef OH_BBQ_DIAG
#define OH_BBQ_DIAG 0
#endif
#if OH_BBQ_DIAG
#define BBQ_TRACE(...) LOGI(__VA_ARGS__)
#else
#define BBQ_TRACE(...) ((void)0)
#endif

// ---- adapter exports used here (same .so) -----------------------------------
extern "C" int       oh_sc_is_ours(long long handle);                 // surfacecontrol_bridge.cpp
extern "C" int       oh_sc_is_unbacked_child(long long handle);       // surfacecontrol_bridge.cpp
extern "C" int32_t   oh_sc_session_id(long long handle);              // surfacecontrol_bridge.cpp
extern "C" int       oh_tx_is_ours(long long handle);                 // surfacecontrol_bridge.cpp
extern "C" int       oh_tx_apply(long long handle);                   // surfacecontrol_bridge.cpp
extern "C" long long oh_tx_new();                                     // surfacecontrol_bridge.cpp
extern "C" void*     oh_anw_from_surface_control(long long scHandle); // oh_anativewindow_bridge.cpp
extern "C" int       oh_sc_is_layer_blast(long long handle);          // surfacecontrol_bridge.cpp
extern "C" int32_t   oh_sc_owner_window(long long handle);            // surfacecontrol_bridge.cpp
extern "C" int32_t   oh_sc_layer_sublayer(long long handle);          // surfacecontrol_bridge.cpp
extern "C" int32_t   oh_sc_layer_alias(long long handle);             // surfacecontrol_bridge.cpp
extern "C" int32_t   oh_sc_layer_alias_for(long long handle, uint64_t identity); // surfacecontrol_bridge.cpp
extern "C" int       oh_sc_attach_layer(long long handle, uint64_t identity, int32_t alias); // surfacecontrol_bridge.cpp
extern "C" uint64_t  oh_sc_identity(long long handle);                // surfacecontrol_bridge.cpp
extern "C" int32_t   oh_wm_attach_layer_surface(int32_t owner, const char* name, int32_t w, int32_t h, int32_t subLayer); // oh_scene_session_client.cpp
extern "C" void      oh_wm_detach_layer_surface_async(int32_t alias); // oh_scene_session_client.cpp
extern "C" uint64_t  oh_anw_last_frame_id(const void* window);        // oh_anativewindow_bridge.cpp
extern "C" void      oh_anw_ref_counted(void* window);   /* B-4 Part 5 */ // oh_anativewindow_bridge.cpp
extern "C" void      oh_anw_unref_counted(void* window); /* B-4 Part 5 */ // oh_anativewindow_bridge.cpp

namespace oh_adapter {
namespace {

constexpr uint32_t kBbqMagic = 0x4F424251u;  // 'OBBQ'

struct OhBlastQueue {
    uint32_t    magic = kBbqMagic;
    std::string name;
    bool        updateDestinationFrame = true;
    // Binding (nativeUpdate).  The SurfaceControl is NOT owned: the window
    // session keeps one persistent SurfaceControl per session (design 7.5).
    long long   sc = 0;
    int32_t     sessionId = -1;
    int64_t     width = 0;
    int64_t     height = 0;
    int32_t     format = 0;
    void*       window = nullptr;   // last AdapterAnw handed out; the queue's own reference on a counted one (B-4 Part 5)
    // B-4 Part 3: the bound layer's identity (copies share it; a new layer at a freed one's address does not), and
    // the identity whose layer surface this queue already asked for (once per layer, switch or refusal included).
    uint64_t    scIdentity = 0;
    uint64_t    triedIdentity = 0;
    // Saved Java callbacks (GlobalRef); they fire from B-2 on (design 8.3 / 8.6).
    jobject     hangCallback = nullptr;
    jobject     applyToken = nullptr;
    jobject     waitReleaseCallback = nullptr;
    jobject     cornerRadiiCallback = nullptr;
};

std::mutex g_lock;                                  // guards every OhBlastQueue + g_live
std::unordered_set<OhBlastQueue*> g_live;
std::unordered_set<std::string> g_noWindowNoted;    // layer names told "no window" (under g_lock)
std::mutex g_rendererLock;                          // guards g_byRenderer only
std::unordered_map<long long, OhBlastQueue*> g_byRenderer;   // RenderProxy* -> queue

jclass    g_surfaceClass = nullptr;      // android/view/Surface
jmethodID g_surfaceCtor = nullptr;       // private Surface(long nativeObject)
jclass    g_transactionClass = nullptr;  // android/view/SurfaceControl$Transaction
jmethodID g_transactionCtor = nullptr;   // private Transaction(long nativeObject)

std::atomic<uint32_t> g_adaptedCalls { 0 };

void NoteAdaptedCall(const char* what)
{
    if (g_adaptedCalls.fetch_add(1, std::memory_order_relaxed) == 0) {
        LOGI(BBQ_TAG ": OVERRIDE CONFIRMED - first adapted call is %{public}s "
             "(our BLASTBufferQueue, not libandroid_runtime's)", what);
    }
}

void Partial(const char* what, const OhBlastQueue* q)
{
    LOGW(BBQ_TAG ": [PARTIAL] B-2 pending - %{public}s on '%{public}s' (session %{public}d): "
         "BLAST sync / callback behaviour arrives in stage B-2 (design 8.2/8.3/8.6)",
         what, q ? q->name.c_str() : "?", q ? q->sessionId : -1);
}

// The queue's window (B-4 Part 5): it holds its own reference on a counted layer
// window while it caches it (BBQ_nativeGetLastAcquiredFrameNum reads it later); none
// for a session window.  Caller holds g_lock.  Returns the window it replaced, whose
// reference the caller gives back (oh_anw_unref_counted) only after g_lock is
// released: a last reference runs oh_anw_destroy, which must not run under g_lock
// (PR-B review, DeepSeek on 8218e844).
void* CacheWindowLocked(OhBlastQueue* q, void* w);

// Caller holds g_lock.
OhBlastQueue* AsQueueLocked(jlong ptr)
{
    auto* q = reinterpret_cast<OhBlastQueue*>(ptr);
    if (q == nullptr || g_live.count(q) == 0 || q->magic != kBbqMagic) {
        LOGE(BBQ_TAG ": bad BLASTBufferQueue handle 0x%{public}llx", static_cast<unsigned long long>(ptr));
        return nullptr;
    }
    return q;
}

void* CacheWindowLocked(OhBlastQueue* q, void* w)
{
    if (q->window == w) return nullptr;
    oh_anw_ref_counted(w);
    void* old = q->window;
    q->window = w;
    return old;
}

void ReplaceGlobal(JNIEnv* env, jobject* slot, jobject value)
{
    if (*slot != nullptr) env->DeleteGlobalRef(*slot);
    *slot = (value != nullptr) ? env->NewGlobalRef(value) : nullptr;
}

jobject NewJavaTransaction(JNIEnv* env, long long tx)
{
    if (tx == 0 || g_transactionClass == nullptr || g_transactionCtor == nullptr) return nullptr;
    return env->NewObject(g_transactionClass, g_transactionCtor, static_cast<jlong>(tx));
}

// A queue bound to a child layer with only a guessed session (a SurfaceView's)
// gets no window: that layer has no OH surface of its own (graphics design X3,
// stage B-4) and its session is the activity window's, so the session's
// AdapterAnw is the WINDOW's.  Handing it out would put a second producer on the
// window (the Toutiao failure: a second eglCreateWindowSurface on one
// OHNativeWindow rejected by Mali, hwui abort) and let SurfaceView's
// forceScopedDisconnect / destroy act on the window's own producer.  Said once
// per layer name: SurfaceView re-creates its queue on every traversal while it
// has no surface.  Returns true when the caller must give no window.
bool RefuseChildLayer(const char* who, long long sc, const std::string& name, int32_t session)
{
    if (!oh_sc_is_unbacked_child(sc)) return false;
    bool first = false;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        first = g_noWindowNoted.insert(name).second;
    }
    if (first) {
        LOGW(BBQ_TAG ": [PARTIAL] B-4 pending - %{public}s('%{public}s'): a child layer has no OH "
             "surface of its own (graphics design X3); its session %{public}d is the window's - "
             "no Surface given, so no surfaceCreated for this view", who, name.c_str(), session);
    }
    return true;
}

// ---- natives ------------------------------------------------------------------

jlong BBQ_nativeCreate(JNIEnv* env, jclass /*clazz*/, jstring nameStr, jboolean updateDestinationFrame)
{
    NoteAdaptedCall("nativeCreate");
    auto* q = new OhBlastQueue();
    if (nameStr != nullptr) {
        const char* n = env->GetStringUTFChars(nameStr, nullptr);
        if (n != nullptr) {
            q->name = n;
            env->ReleaseStringUTFChars(nameStr, n);
        }
    }
    q->updateDestinationFrame = updateDestinationFrame == JNI_TRUE;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_live.insert(q);
    }
    LOGI(BBQ_TAG ": create '%{public}s' (no BufferQueue: OH producer is the session's)", q->name.c_str());
    return reinterpret_cast<jlong>(q);
}

void BBQ_nativeDestroy(JNIEnv* env, jclass /*clazz*/, jlong ptr)
{
    NoteAdaptedCall("nativeDestroy");
    OhBlastQueue* q = nullptr;
    void* cached = nullptr;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        q = AsQueueLocked(ptr);
        if (q == nullptr) return;
        g_live.erase(q);
        cached = CacheWindowLocked(q, nullptr);   // the queue's reference on a counted window (B-4 Part 5)
    }
    oh_anw_unref_counted(cached);   // after g_lock
    {
        std::lock_guard<std::mutex> lock(g_rendererLock);
        for (auto it = g_byRenderer.begin(); it != g_byRenderer.end();) {
            if (it->second == q) {
                LOGW(BBQ_TAG ": destroy '%{public}s' while renderer 0x%{public}llx still bound - unbinding",
                     q->name.c_str(), static_cast<unsigned long long>(it->first));
                it = g_byRenderer.erase(it);
            } else {
                ++it;
            }
        }
    }
    ReplaceGlobal(env, &q->hangCallback, nullptr);
    ReplaceGlobal(env, &q->applyToken, nullptr);
    ReplaceGlobal(env, &q->waitReleaseCallback, nullptr);
    ReplaceGlobal(env, &q->cornerRadiiCallback, nullptr);
    LOGI(BBQ_TAG ": destroy '%{public}s' (session %{public}d)", q->name.c_str(), q->sessionId);
    q->magic = 0;
    delete q;
}

// BBQ.update(sc, w, h, format): bind the session; a size change is the
// default-buffer-size role (AOSP setDefaultBufferSize), which on OH is the
// producer window's buffer geometry.
void BBQ_nativeUpdate(JNIEnv* /*env*/, jclass /*clazz*/, jlong ptr, jlong sc, jlong width,
                      jlong height, jint format)
{
    NoteAdaptedCall("nativeUpdate");
    int32_t session = -1;
    bool sizeChanged = false;
    bool newBinding = false;
    bool tryLayer = false;
    uint64_t identity = 0;
    std::string name;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        OhBlastQueue* q = AsQueueLocked(ptr);
        if (q == nullptr) return;
        if (!oh_sc_is_ours(sc)) {
            LOGE(BBQ_TAG ": update '%{public}s': SurfaceControl 0x%{public}llx is not adapter-owned - not bound",
                 q->name.c_str(), static_cast<unsigned long long>(sc));
            return;
        }
        session = oh_sc_session_id(sc);
        if (q->sc != sc || q->sessionId != session) {
            LOGI(BBQ_TAG ": update '%{public}s': bind sc=0x%{public}llx session=%{public}d",
                 q->name.c_str(), static_cast<unsigned long long>(sc), session);
        }
        sizeChanged = (q->width != width || q->height != height);
        identity = oh_sc_identity(sc);   // g_lock -> g_liveLock, as oh_sc_is_ours above
        newBinding = q->scIdentity != identity;
        tryLayer = identity != 0 && q->triedIdentity != identity;
        q->scIdentity = identity;
        name = q->name;
        q->sc = sc;
        q->sessionId = session;
        q->width = width;
        q->height = height;
        q->format = format;
        BBQ_TRACE(BBQ_TAG ": update '%{public}s' %{public}lldx%{public}lld fmt %{public}d",
                  q->name.c_str(), static_cast<long long>(width), static_cast<long long>(height), format);
    }
    // B-4 Phase 1 Part 3: a SurfaceView's BLAST layer whose owner window is resolved gets its own layer surface,
    // once per layer identity: a queue re-created on the same layer finds it stamped (no longer an unbacked child).
    // Tried when the queue binds a layer, so a D-4 switch change applies at the next surface creation.  A refused
    // attach -- the switch off (D-4), no root node, RS refused -- keeps the C1 answer: RefuseChildLayer gives no
    // window and says "[PARTIAL]" once per layer name.  No BBQ lock is held here.
    if (tryLayer && width > 0 && height > 0 && oh_sc_is_unbacked_child(sc) && oh_sc_is_layer_blast(sc)) {
        const int32_t owner = oh_sc_owner_window(sc);
        if (owner > 0) {
            {   // tried once per layer identity on this queue (a switch-off / refused attach is not repeated)
                std::lock_guard<std::mutex> lock(g_lock);
                OhBlastQueue* q = AsQueueLocked(ptr);
                if (q != nullptr) q->triedIdentity = identity;
            }
            const int32_t alias = oh_wm_attach_layer_surface(owner, name.c_str(), static_cast<int32_t>(width),
                                                             static_cast<int32_t>(height), oh_sc_layer_sublayer(sc));
            if (alias > 0) {
                const int rc = oh_sc_attach_layer(sc, identity, alias);   // only the layer this update started with
                if (rc != 0) {
                    // the layer was released meanwhile (its address possibly another layer's now), or another queue
                    // stamped it first: this surface is no one's
                    LOGW(BBQ_TAG ": update '%{public}s': layer surface alias=%{public}d not stamped (rc %{public}d) - "
                         "detaching it", name.c_str(), alias, rc);
                    oh_wm_detach_layer_surface_async(alias);
                }
            }
        }
    }
    // A stamped layer's buffer size is its layer surface's (B-4 Part 3), never the owner window's.  Read for the layer
    // this update started with: released since and its address another layer's now -> nothing is sized (review SF1).
    const int32_t layerAlias = oh_sc_layer_alias_for(sc, identity);
    if (layerAlias < 0) return;
    const int32_t geometryTarget = layerAlias > 0 ? layerAlias : session;
    if ((sizeChanged || (layerAlias > 0 && newBinding)) && geometryTarget > 0 && width > 0 && height > 0) {
        OhSceneSessionClient::getInstance().setProducerBufferGeometry(
                geometryTarget, static_cast<int32_t>(width), static_cast<int32_t>(height));
    }
}

// The window's Surface: the session's AdapterAnw, wrapped by the same private
// Surface(long) constructor AOSP's android_view_Surface_createFromSurface uses.
// A session-owned AdapterAnw comes with no reference (oh_anw_release is a no-op for
// it); a B-4 layer window is counted (Part 5): oh_anw_from_surface_control hands it
// over with one reference, which the new Java Surface keeps and its
// Surface.release() gives back.
jobject BBQ_nativeGetSurface(JNIEnv* env, jclass /*clazz*/, jlong ptr, jboolean includeSurfaceControlHandle)
{
    NoteAdaptedCall("nativeGetSurface");
    long long sc = 0;
    int32_t session = -1;
    std::string name;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        OhBlastQueue* q = AsQueueLocked(ptr);
        if (q == nullptr) return nullptr;
        sc = q->sc;
        session = q->sessionId;
        name = q->name;
    }
    if (sc == 0) {
        LOGE(BBQ_TAG ": getSurface '%{public}s' before update() bound a SurfaceControl", name.c_str());
        return nullptr;
    }
    // SurfaceView's legacy path (targetSdk < O, size change: SurfaceView.java:1782
    // transferFrom(createSurfaceWithHandle())) and SurfaceControlViewHost /
    // WindowlessWindowManager (ViewRootImpl.java:3092 transferFrom) reach here with
    // a child layer.  They get an invalid Surface (native handle 0), as AOSP's
    // nativeGetSurface always returns a Surface object: a null would make their
    // transferFrom throw IllegalArgumentException ("other must not be null").
    if (RefuseChildLayer("getSurface", sc, name, session)) {
        if (g_surfaceClass == nullptr || g_surfaceCtor == nullptr) return nullptr;
        return env->NewObject(g_surfaceClass, g_surfaceCtor, static_cast<jlong>(0));
    }
    void* w = oh_anw_from_surface_control(sc);
    if (w == nullptr) return nullptr;   // oh_anw_from_surface_control logged why
    if (includeSurfaceControlHandle == JNI_TRUE) {
        // B-4 records the parent layer on the window (design 8.4).
        LOGW(BBQ_TAG ": [PARTIAL] B-4 pending - getSurface('%{public}s', includeSurfaceControlHandle): "
             "the Surface carries no parent layer yet", name.c_str());
    }
    void* replaced = nullptr;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        OhBlastQueue* q = AsQueueLocked(ptr);
        if (q != nullptr) replaced = CacheWindowLocked(q, w);
    }
    oh_anw_unref_counted(replaced);   // after g_lock
    if (g_surfaceClass == nullptr || g_surfaceCtor == nullptr) {
        LOGE(BBQ_TAG ": getSurface: android.view.Surface(long) not resolved at registration");
        oh_anw_unref_counted(w);   // no Surface holds it
        return nullptr;
    }
    LOGI(BBQ_TAG ": getSurface '%{public}s' -> AdapterAnw %{public}p", name.c_str(), w);
    jobject s = env->NewObject(g_surfaceClass, g_surfaceCtor, reinterpret_cast<jlong>(w));
    if (s == nullptr) {
        oh_anw_unref_counted(w);   // no Surface holds it
    }
    return s;
}

jboolean BBQ_nativeIsSameSurfaceControl(JNIEnv* /*env*/, jclass /*clazz*/, jlong ptr, jlong sc)
{
    NoteAdaptedCall("nativeIsSameSurfaceControl");
    std::lock_guard<std::mutex> lock(g_lock);
    OhBlastQueue* q = AsQueueLocked(ptr);
    if (q == nullptr) return JNI_FALSE;
    // The session keeps ONE persistent SurfaceControl, so identity is the
    // pointer; the session id must agree as well (design 7.2).
    const bool same = sc != 0 && q->sc == sc && oh_sc_is_ours(sc) && oh_sc_session_id(sc) == q->sessionId;
    return same ? JNI_TRUE : JNI_FALSE;
}

// B-1 merge semantics (decision E2): apply now -- what AOSP's SkiaPipeline does
// when it has no BBQ.  B-2 holds it until that frame is flushed.
void MergeNow(const char* who, long long tx, long long frame)
{
    if (!oh_tx_is_ours(tx)) {
        LOGE(BBQ_TAG ": %{public}s: Transaction 0x%{public}llx is not adapter-owned - not applied",
             who, static_cast<unsigned long long>(tx));
        return;
    }
    BBQ_TRACE(BBQ_TAG ": %{public}s: apply tx 0x%{public}llx now (frame %{public}lld)",
              who, static_cast<unsigned long long>(tx), frame);
    oh_tx_apply(tx);
}

void BBQ_nativeMergeWithNextTransaction(JNIEnv* /*env*/, jclass /*clazz*/, jlong ptr, jlong tx, jlong frame)
{
    NoteAdaptedCall("nativeMergeWithNextTransaction");
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (AsQueueLocked(ptr) == nullptr) return;
    }
    MergeNow("mergeWithNextTransaction", tx, frame);
}

// Nothing is ever held back in B-1 (merge applies immediately), so there is
// nothing pending to apply.
void BBQ_nativeApplyPendingTransactions(JNIEnv* /*env*/, jclass /*clazz*/, jlong ptr, jlong frame)
{
    NoteAdaptedCall("nativeApplyPendingTransactions");
    std::lock_guard<std::mutex> lock(g_lock);
    if (AsQueueLocked(ptr) == nullptr) return;
    BBQ_TRACE(BBQ_TAG ": applyPendingTransactions(frame %{public}lld): none pending", static_cast<long long>(frame));
}

// An adapter Transaction (so a later apply() goes to RS); empty in B-1 for the
// same reason as above.
jobject BBQ_nativeGatherPendingTransactions(JNIEnv* env, jclass /*clazz*/, jlong ptr, jlong /*frame*/)
{
    NoteAdaptedCall("nativeGatherPendingTransactions");
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (AsQueueLocked(ptr) == nullptr) return nullptr;
    }
    return NewJavaTransaction(env, oh_tx_new());
}

jboolean BBQ_nativeSyncNextTransaction(JNIEnv* /*env*/, jclass /*clazz*/, jlong ptr, jobject /*callback*/,
                                       jboolean /*acquireSingleBuffer*/)
{
    NoteAdaptedCall("nativeSyncNextTransaction");
    std::lock_guard<std::mutex> lock(g_lock);
    Partial("syncNextTransaction (returns false)", AsQueueLocked(ptr));
    return JNI_FALSE;
}

void BBQ_nativeStopContinuousSyncTransaction(JNIEnv* /*env*/, jclass /*clazz*/, jlong ptr)
{
    NoteAdaptedCall("nativeStopContinuousSyncTransaction");
    std::lock_guard<std::mutex> lock(g_lock);
    Partial("stopContinuousSyncTransaction", AsQueueLocked(ptr));
}

void BBQ_nativeClearSyncTransaction(JNIEnv* /*env*/, jclass /*clazz*/, jlong ptr)
{
    NoteAdaptedCall("nativeClearSyncTransaction");
    std::lock_guard<std::mutex> lock(g_lock);
    Partial("clearSyncTransaction", AsQueueLocked(ptr));
}

jlong BBQ_nativeGetLastAcquiredFrameNum(JNIEnv* /*env*/, jclass /*clazz*/, jlong ptr)
{
    NoteAdaptedCall("nativeGetLastAcquiredFrameNum");
    void* w = nullptr;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        OhBlastQueue* q = AsQueueLocked(ptr);
        if (q == nullptr) return 0;
        w = q->window;
        oh_anw_ref_counted(w);   // scoped: a counted window may lose the queue's reference meanwhile (B-4 Part 5)
    }
    // B-1: last queued frame on the session window; B-2: last frame RS consumed.
    const uint64_t frame = oh_anw_last_frame_id(w);
    oh_anw_unref_counted(w);
    return static_cast<jlong>(frame);
}

void SaveCallback(JNIEnv* env, jlong ptr, jobject cb, jobject OhBlastQueue::*slot, const char* what)
{
    std::lock_guard<std::mutex> lock(g_lock);
    OhBlastQueue* q = AsQueueLocked(ptr);
    if (q == nullptr) return;
    ReplaceGlobal(env, &(q->*slot), cb);
    Partial(what, q);
}

void BBQ_nativeSetTransactionHangCallback(JNIEnv* env, jclass /*clazz*/, jlong ptr, jobject cb)
{
    NoteAdaptedCall("nativeSetTransactionHangCallback");
    SaveCallback(env, ptr, cb, &OhBlastQueue::hangCallback, "setTransactionHangCallback (saved)");
}

void BBQ_nativeSetApplyToken(JNIEnv* env, jclass /*clazz*/, jlong ptr, jobject token)
{
    NoteAdaptedCall("nativeSetApplyToken");
    SaveCallback(env, ptr, token, &OhBlastQueue::applyToken, "setApplyToken (saved)");
}

void BBQ_nativeSetWaitForBufferReleaseCallback(JNIEnv* env, jclass /*clazz*/, jlong ptr, jobject cb)
{
    NoteAdaptedCall("nativeSetWaitForBufferReleaseCallback");
    SaveCallback(env, ptr, cb, &OhBlastQueue::waitReleaseCallback, "setWaitForBufferReleaseCallback (saved)");
}

void BBQ_nativeSetCornerRadiiCallback(JNIEnv* env, jclass /*clazz*/, jlong ptr, jobject cb)
{
    NoteAdaptedCall("nativeSetCornerRadiiCallback");
    SaveCallback(env, ptr, cb, &OhBlastQueue::cornerRadiiCallback, "setCornerRadiiCallback (saved)");
}

// Signatures verbatim from AOSP 17 android_graphics_BLASTBufferQueue.cpp gMethods.
const JNINativeMethod kMethods[] = {
    { "nativeCreate", "(Ljava/lang/String;Z)J", reinterpret_cast<void*>(BBQ_nativeCreate) },
    { "nativeGetSurface", "(JZ)Landroid/view/Surface;", reinterpret_cast<void*>(BBQ_nativeGetSurface) },
    { "nativeDestroy", "(J)V", reinterpret_cast<void*>(BBQ_nativeDestroy) },
    { "nativeSyncNextTransaction", "(JLjava/util/function/Consumer;Z)Z",
      reinterpret_cast<void*>(BBQ_nativeSyncNextTransaction) },
    { "nativeStopContinuousSyncTransaction", "(J)V",
      reinterpret_cast<void*>(BBQ_nativeStopContinuousSyncTransaction) },
    { "nativeClearSyncTransaction", "(J)V", reinterpret_cast<void*>(BBQ_nativeClearSyncTransaction) },
    { "nativeUpdate", "(JJJJI)V", reinterpret_cast<void*>(BBQ_nativeUpdate) },
    { "nativeMergeWithNextTransaction", "(JJJ)V", reinterpret_cast<void*>(BBQ_nativeMergeWithNextTransaction) },
    { "nativeGetLastAcquiredFrameNum", "(J)J", reinterpret_cast<void*>(BBQ_nativeGetLastAcquiredFrameNum) },
    { "nativeApplyPendingTransactions", "(JJ)V", reinterpret_cast<void*>(BBQ_nativeApplyPendingTransactions) },
    { "nativeIsSameSurfaceControl", "(JJ)Z", reinterpret_cast<void*>(BBQ_nativeIsSameSurfaceControl) },
    { "nativeGatherPendingTransactions", "(JJ)Landroid/view/SurfaceControl$Transaction;",
      reinterpret_cast<void*>(BBQ_nativeGatherPendingTransactions) },
    { "nativeSetTransactionHangCallback",
      "(JLandroid/graphics/BLASTBufferQueue$TransactionHangCallback;)V",
      reinterpret_cast<void*>(BBQ_nativeSetTransactionHangCallback) },
    { "nativeSetApplyToken", "(JLandroid/os/IBinder;)V", reinterpret_cast<void*>(BBQ_nativeSetApplyToken) },
    { "nativeSetWaitForBufferReleaseCallback",
      "(JLandroid/graphics/BLASTBufferQueue$WaitForBufferReleaseCallback;)V",
      reinterpret_cast<void*>(BBQ_nativeSetWaitForBufferReleaseCallback) },
    { "nativeSetCornerRadiiCallback",
      "(JLandroid/graphics/BLASTBufferQueue$CornerRadiiCallback;)V",
      reinterpret_cast<void*>(BBQ_nativeSetCornerRadiiCallback) },
};

bool ResolveCtor(JNIEnv* env, const char* cls, jclass* outClass, jmethodID* outCtor)
{
    jclass c = env->FindClass(cls);
    if (c == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE(BBQ_TAG ": FindClass(%{public}s) failed", cls);
        return false;
    }
    jmethodID ctor = env->GetMethodID(c, "<init>", "(J)V");
    if (ctor == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE(BBQ_TAG ": %{public}s(long) constructor not found", cls);
        env->DeleteLocalRef(c);
        return false;
    }
    *outClass = reinterpret_cast<jclass>(env->NewGlobalRef(c));
    *outCtor = ctor;
    env->DeleteLocalRef(c);
    return true;
}

}  // namespace

int register_BlastBufferQueueBridge(JNIEnv* env)
{
    ResolveCtor(env, "android/view/Surface", &g_surfaceClass, &g_surfaceCtor);
    ResolveCtor(env, "android/view/SurfaceControl$Transaction", &g_transactionClass, &g_transactionCtor);

    jclass clazz = env->FindClass("android/graphics/BLASTBufferQueue");
    if (clazz == nullptr) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        LOGE(BBQ_TAG ": FindClass(android/graphics/BLASTBufferQueue) failed - "
             "BLASTBufferQueue natives keep the AOSP implementation (SurfaceFlinger-bound)");
        return -1;
    }
    // One method at a time (same discipline as register_SurfaceControlBridge):
    // a drifted signature costs exactly that method, and says which.
    constexpr size_t kCount = sizeof(kMethods) / sizeof(kMethods[0]);
    int ok = 0;
    for (size_t i = 0; i < kCount; ++i) {
        if (env->RegisterNatives(clazz, &kMethods[i], 1) == JNI_OK) {
            ++ok;
        } else {
            if (env->ExceptionCheck()) env->ExceptionClear();
            LOGW(BBQ_TAG ": override failed for %{public}s%{public}s - this method keeps the AOSP implementation",
                 kMethods[i].name, kMethods[i].signature);
        }
    }
    env->DeleteLocalRef(clazz);
    LOGI(BBQ_TAG ": overrode %{public}d/%{public}zu BLASTBufferQueue natives", ok, kCount);
    return 0;
}

}  // namespace oh_adapter

// ---- hooks for the libhwui android_graphics_HardwareRenderer.cpp patch -------
// Resolved there with dlopen(RTLD_NOLOAD) + dlsym; "not ours" answers keep the
// AOSP code path.  Design 7.3.

extern "C" __attribute__((visibility("default")))
int oh_bbq_is_ours(long long bbq)
{
    if (bbq == 0) return 0;
    std::lock_guard<std::mutex> lock(oh_adapter::g_lock);
    auto* q = reinterpret_cast<oh_adapter::OhBlastQueue*>(bbq);
    return (oh_adapter::g_live.count(q) != 0 && q->magic == oh_adapter::kBbqMagic) ? 1 : 0;
}

// bbq == 0 unbinds (ViewRootImpl.destroySurface -> setSurfaceControl(null, null)).
extern "C" __attribute__((visibility("default")))
void oh_bbq_bind_renderer(long long renderer, long long bbq)
{
    if (renderer == 0) return;
    if (bbq != 0 && !oh_bbq_is_ours(bbq)) {
        LOGE(BBQ_TAG ": bind_renderer: 0x%{public}llx is not an adapter BLASTBufferQueue",
             static_cast<unsigned long long>(bbq));
        return;
    }
    std::lock_guard<std::mutex> lock(oh_adapter::g_rendererLock);
    if (bbq == 0) {
        oh_adapter::g_byRenderer.erase(renderer);
    } else {
        oh_adapter::g_byRenderer[renderer] = reinterpret_cast<oh_adapter::OhBlastQueue*>(bbq);
    }
    LOGI(BBQ_TAG ": renderer 0x%{public}llx %{public}s 0x%{public}llx",
         static_cast<unsigned long long>(renderer), bbq ? "bound to" : "unbound",
         static_cast<unsigned long long>(bbq));
}

// HardwareRenderer.nMergeWithNextTransaction with an adapter Transaction.
// Returns 1 (handled).  B-1: applied now whether or not a queue is bound.
extern "C" __attribute__((visibility("default")))
int oh_bbq_merge_for_renderer(long long /*renderer*/, long long tx, long long frame)
{
    oh_adapter::MergeNow("HardwareRenderer.mergeWithNextTransaction", tx, frame);
    return 1;
}

// HardwareRenderer.nGatherPendingTransactions for a renderer bound to an adapter
// queue: a fresh adapter Transaction (empty in B-1), or 0 when the renderer has
// no adapter queue (the patch then keeps AOSP's path).
extern "C" __attribute__((visibility("default")))
long long oh_bbq_gather_for_renderer(long long renderer, long long /*frame*/)
{
    {
        std::lock_guard<std::mutex> lock(oh_adapter::g_rendererLock);
        if (oh_adapter::g_byRenderer.count(renderer) == 0) return 0;
    }
    return oh_tx_new();
}

// Surface.nativeGetFromBlastBufferQueue (android_view_Surface.cpp patch) with an
// adapter queue -- AOSP's body would take an sp<> on it as android::BLASTBufferQueue
// and fault in RefBase::incStrong (native-crash cluster C1, 2026-11-17: SIGBUS at
// the name string's capacity word + 4).  The only caller in AOSP 17 is
// SurfaceView.copySurface (SurfaceView.java:1771).
//
// Returns the window for the Java Surface, or nullptr: for a queue bound to a
// window's own SurfaceControl, the session's AdapterAnw, as BBQ_nativeGetSurface
// hands out, with no reference taken (session-owned; Surface.nativeRelease ->
// oh_anw_release is a no-op for it); a counted B-4 layer window with one reference,
// which the android_view_Surface.cpp patch keeps or gives back (Part 5).  A SurfaceView's queue -- in practice every
// queue that reaches here -- is bound to a child layer and gets nullptr
// (RefuseChildLayer): the Java Surface stays invalid and SurfaceView dispatches
// no surfaceCreated (SurfaceView.java:1587), so the app gets no surface for that
// view instead of a wrong one.
extern "C" __attribute__((visibility("default")))
void* oh_bbq_get_window(long long bbq)
{
    long long sc = 0;
    int32_t session = -1;
    std::string name;
    {
        std::lock_guard<std::mutex> lock(oh_adapter::g_lock);
        oh_adapter::OhBlastQueue* q = oh_adapter::AsQueueLocked(bbq);
        if (q == nullptr) return nullptr;
        sc = q->sc;
        session = q->sessionId;
        name = q->name;
    }
    if (sc == 0) {
        LOGE(BBQ_TAG ": getFromBlastBufferQueue '%{public}s' before update() bound a SurfaceControl", name.c_str());
        return nullptr;
    }
    if (oh_adapter::RefuseChildLayer("getFromBlastBufferQueue", sc, name, session)) return nullptr;
    void* w = oh_anw_from_surface_control(sc);
    if (w == nullptr) return nullptr;   // oh_anw_from_surface_control logged why
    void* replaced = nullptr;
    {
        std::lock_guard<std::mutex> lock(oh_adapter::g_lock);
        oh_adapter::OhBlastQueue* q = oh_adapter::AsQueueLocked(bbq);
        if (q != nullptr) replaced = oh_adapter::CacheWindowLocked(q, w);
    }
    oh_anw_unref_counted(replaced);   // after g_lock
    LOGI(BBQ_TAG ": getFromBlastBufferQueue '%{public}s' -> AdapterAnw %{public}p", name.c_str(), w);
    return w;
}
