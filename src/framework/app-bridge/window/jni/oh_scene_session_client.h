/*
 * oh_scene_session_client.h
 *
 * SceneBoard main-window client: connects an Android Activity main window to
 * the main SceneSession that SceneBoard created for its OH ability, and owns
 * the adapter's SELF_DRAWING child node that carries the hwui buffers.
 *
 * Design: SceneBoard_Window_Bridge_design.html 5.2 (client), 8.1 (surface
 * child node), 4.3 (threading), 5.3 (ISession calls).  Replaces the legacy
 * IWindowManager client (oh_window_manager_client.*), which targets a service
 * that does not exist on a SceneBoard device.
 *
 * Call sequence mirrors OH's own client for a main window (7.0.0.39
 * WindowSessionImpl::Connect / WindowSceneSessionImpl::Show / Hide / Destroy):
 *   Connect(stage, channel, nodeId, systemConfig, renderSession, surfaceNode,
 *           property, abilityToken, identityToken)  -> wait first UpdateRect
 *   Foreground(property, true, identityToken) / Background(true, identityToken)
 *   Disconnect(true, identityToken)
 * The ISession remote and identityToken come from the AMS SessionInfo
 * (OhSessionRegistry, design 5.1); the window node is created server-side from
 * OUR nodeId (Session::ConnectInner -> CreateSurfaceNode(nodeId)), so its id
 * carries this process's pid and the adapter may attach a child to it.
 *
 * Threading (design 4.3): connect/show/hide/... run on the Java main thread;
 * the on* entry points run on binder threads (OhSessionStage) and only update
 * the record - they never call into Java and never wait for the main thread.
 *
 * Sub windows (P2.2, design 7.4): Android Dialog / PopupWindow / attached
 * dialog become SceneBoard sub sessions, mirroring OH's own client
 * (WindowSceneSessionImpl::Create / Show / Hide / MoveTo / Resize / Destroy):
 *   ISceneSessionManager::CreateAndConnectSpecificSession(stage, channel, nodeId,
 *       property{APP_SUB_WINDOW, parentPersistentId}, ..., parent ability token)
 *   ISession::Show(property) / Hide()        (not Foreground / Background)
 *   ISession::UpdateSessionRect(rect, MOVE | RESIZE)
 *   ISceneSessionManager::DestroyAndDisconnectSpecificSession(persistentId)
 * The ISceneSessionManager proxy comes through SA 4606:
 * IMockSessionManagerInterface::GetSessionManagerService ->
 * ISessionManagerService::GetSceneSessionManager (OH session_manager.cpp).
 * Toast (P2.3) and system / float windows (P2.5) are not connected yet; the
 * JNI layer rejects them with an error that names the real cause.
 *
 * Android task in-process (stage T1): one Android task = one OH session.  The
 * task's root Activity owns the session (window id == persistentId); every
 * other Activity of the same task gets its main window as an EXTRA
 * SELF_DRAWING child node under the SAME session's RSRootNode, appended last
 * (= topmost).  Such a window is addressed by an adapter-allocated window id
 * (alias, >= 0x40000000, increasing, never reused).  Every per-window face
 * (producer / child node / ANativeWindow / buffer geometry) resolves an alias
 * to its own child node; every session-level face resolves it to its session.
 */
#ifndef OH_SCENE_SESSION_CLIENT_H
#define OH_SCENE_SESSION_CLIENT_H

#include <jni.h>

#include <atomic>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "iremote_object.h"
#include "refbase.h"
#include "session_interface.h"           // OHOS::Rosen::ISession (wm .39)
#include "window_session_property.h"     // OHOS::Rosen::WindowSessionProperty
#include "scene_session_manager_interface.h"   // OHOS::Rosen::ISceneSessionManager (P2.2)
#include "root_child_order.h"              // B-4 root child order model
#include "b4_layer_switch.h"               // B-4 switch (D-4)

namespace OHOS { class Surface; }

namespace oh_adapter {

class OhSessionStage;
class OhWindowEventChannel;

// Result of connectMainSession / attachTaskWindow, surfaced to Java.
// persistentId carries the window id: the session's persistentId for the root
// window, the alias window id for a task window.
struct OhMainSessionResult {
    int32_t persistentId = -1;
    int32_t displayId = 0;
    int32_t x = 0;
    int32_t y = 0;
    int32_t width = 0;
    int32_t height = 0;
    bool valid = false;
    int32_t wsErr = 0;   // raw OH WSError on failure, 0 on success
};

class OhSceneSessionClient {
public:
    static OhSceneSessionClient& getInstance();

    // First alias window id; aliases never collide with SceneBoard persistentIds.
    static constexpr int32_t kFirstTaskWindowId = 0x40000000;

    // ---- JNI face (window_session_adapter.cpp) --------------------------------

    // Connect the Activity main window of OH ability token ohTokenAddr.
    // jvm / javaWindow: the Java WindowCallbackBridge target handed to the
    // session stage (global ref owned by the stage).  Blocks until the Connect
    // reply and the first UpdateRect (<= WINDOW_CONNECT_TIMEOUT), then creates
    // the SELF_DRAWING child node.  Any failure leaves no record behind.
    OhMainSessionResult connectMainSession(uint64_t ohTokenAddr,
                                           const std::string& bundleName,
                                           const std::string& moduleName,
                                           const std::string& abilityName,
                                           const std::string& windowName,
                                           int32_t displayId,
                                           int32_t requestedWidth, int32_t requestedHeight,
                                           JavaVM* jvm, jobject javaWindow);

    // Task window (stage T1): create an extra SELF_DRAWING child appended on top
    // under sessionId's root node, sized like the session.  Returns the new
    // alias window id (also in out->persistentId, with the session's display and
    // rect), or -1 with out->wsErr set when the session is unknown, has no root
    // node, or the node cannot be created.  The alias becomes the process-global
    // "last attached session" hint.
    int32_t attachTaskWindow(int32_t sessionId, const std::string& windowName, OhMainSessionResult* out);
    // Remove + destroy a task window's child node and its layer surfaces, release
    // their ANativeWindows and forget the aliases.  Never touches the session
    // itself.  Unknown id or a layer-surface alias: warning, nothing done.
    void detachTaskWindow(int32_t windowId);
    // Child-node visibility of one window (root id or alias); the window's layer
    // surfaces follow it.  On a layer alias: that layer only (shown only while
    // its owner is).  Session Foreground/Background state is not affected.
    // Returns 0 / -1.
    int32_t setTaskWindowVisible(int32_t windowId, bool visible);
    // B-4 Part 4: a SurfaceControl transaction's visibility / alpha for a window or a layer surface
    // (oh_rs_set_layer_visible / _alpha).  No flush (the transaction flushes once).  A layer is shown only
    // while its owner is, and its alpha is its own times its owner's; a window's change reaches its layers.
    int32_t setWindowVisible(int32_t windowId, bool visible, bool flush);
    int32_t setWindowAlpha(int32_t windowId, float alpha);
    // B-4 (PR-B review B3 / B4): a SurfaceView layer surface's state from the SurfaceControl side, as one ordered,
    // versioned operation.  Each field only when its bit is set in `mask`: kLayerRect its container's place and
    // size (node bounds + frame); kLayerContainerAlpha / kLayerContainerVisible its container's factors and
    // kLayerAlpha / kLayerVisible the layer's own (composed with each other and the owner window's: the node shows
    // only while all are shown, its alpha is their product); kLayerSubLayer its z relative to the owner window
    // (D-2: < 0 below its hwui node, >= 0 above; re-placed in the owner's group when it changes).  `version`
    // orders the writers (transactions, the replay at the stamp): an update not newer than the last one applied is
    // dropped whole, so a stale replay never overwrites a later transaction.  Runs under rsOrder with the layer
    // resolved again, so nothing is sent once the layer is detached.  Only changed values reach RS.  Returns 0
    // applied, 1 stale (dropped), -1 not a layer surface.  No flush.
    struct LayerState {
        uint32_t mask = 0;
        float x = 0.0f, y = 0.0f, w = 0.0f, h = 0.0f;
        float containerAlpha = 1.0f;
        bool containerVisible = true;
        int32_t subLayer = 0;
        float alpha = 1.0f;
        bool visible = true;
    };
    static constexpr uint32_t kLayerRect = 1u << 0;
    static constexpr uint32_t kLayerContainerAlpha = 1u << 1;
    static constexpr uint32_t kLayerContainerVisible = 1u << 2;
    static constexpr uint32_t kLayerSubLayer = 1u << 3;
    static constexpr uint32_t kLayerAlpha = 1u << 4;
    static constexpr uint32_t kLayerVisible = 1u << 5;
    int32_t setLayerState(int32_t alias, uint64_t version, const LayerState& s);
    // A transaction's bounds + frame for a window's node (or a layer surface's), oh_rs_set_layer_bounds: under
    // rsOrder with the window resolved again, so never after the node is destroyed (PR-B review B3).  No flush.
    // An empty rect (RefuseEmptyRectLocked) is refused: -2, nothing recorded or sent, said once per window (Surface
    // design F3 invariant; westlake 6b80c26).  A window without a node answers -1 first.
    int32_t setWindowBounds(int32_t windowId, float x, float y, float w, float h);
    // REORDER_TO_FRONT (Android_Task_InProcess T2): move one window's child node
    // (root id or alias) and its layer surfaces to the top of the session's
    // RSRootNode.  RS has no move command, so the nodes are removed and added
    // again; 0 / -1 (also for a layer alias).
    int32_t moveTaskWindowToTop(int32_t windowId);

    // Layer surface (B-4 Phase 1, PHASE1-DESIGN.md Part 1): a SurfaceView BLAST
    // layer's own SELF_DRAWING node and producer under the session's root node,
    // in the z band of its owner window (root id or task-window alias):
    // subLayer < 0 below the owner's hwui node, >= 0 above it (root_child_order.h;
    // D-2: the caller passes the BLAST layer's relative z, only its sign picks the
    // side, its value orders an owner's layers on one side).  D-1: no ability bg
    // alpha is sent -- RS starts every surface node at 0 (rs_surface_render_node.h
    // abilityBgAlpha_), i.e. already "transparent" for occlusion, and the board
    // dumps show OcclusionBg 0 on the hwui node with no command (PR #142 review).
    // Node bounds and frame (0, 0, width, height).  Returns the layer's alias
    // window id -- the per-window surface faces (getOhNativeWindow,
    // setProducerBufferGeometry, getChildNodeId, ...) resolve it to the layer --
    // or -1 when the switch keeps the app on the C1 answer (b4_layer_switch.h), the
    // owner is unknown, has no root node, or RS refuses the node.  One W line per
    // decision: "[B-4] attachLayerSurface <pkg> <name> placement=... switch=...".
    // A layer is not a task window: no last-session hint, no first frame, not
    // resized with the session, gone with its owner.  The attach is one operation
    // under rsOrder, so a returned alias was live and placed when returned; it can
    // die with its owner at any time after (detachTaskWindow / destroyChildNode),
    // and a later detachLayerSurface of it is a logged no-op.
    int32_t attachLayerSurface(int32_t ownerWindowId, const std::string& name, int32_t width, int32_t height,
                               int32_t subLayer);
    // The producer window is flagged abandoned, then RemoveChild + Destroy +
    // flush, then (rsOrder released) its producer is disconnected.  Unknown
    // alias: warning.
    void detachLayerSurface(int32_t alias);

    // Session lifecycle.  Called with an alias they log an error and do the
    // safe per-window equivalent instead (show/hide -> setTaskWindowVisible,
    // disconnect -> detachTaskWindow); the session is never touched.
    int32_t show(int32_t persistentId);                 // Foreground
    int32_t hide(int32_t persistentId);                 // Background
    void disconnect(int32_t persistentId);              // Background (if shown) + child teardown + Disconnect
                                                        // (sub session: Hide + teardown + DestroyAndDisconnectSpecificSession)

    // ---- sub windows (P2.2, design 7.4) ----------------------------------------

    // Create + connect a SceneBoard sub session (WINDOW_TYPE_APP_SUB_WINDOW,
    // FLOATING) under parentWindowId: a session persistentId, a task-window alias
    // (resolved to its session) or another sub session.  The parent must have been
    // connected by this process (SceneBoard CheckSubWindowCallingProcess compares
    // pids); the parent's OH ability token is the creation token, as in OH's
    // client.  x / y / width / height: the AOSP-computed frame in display
    // coordinates, sent as the request rect.  Creates the SELF_DRAWING child node
    // like a main window.  Any failure leaves no record behind; wsErr carries the
    // raw WSError (WS_ERROR_INVALID_PARENT when the parent is unknown here).
    // Sibling sub sessions of one parent get subWindowZLevel zBand + 2, 4, 6, ...
    // in creation order within their band (AOSP: sorted by sub layer, a later
    // window above an earlier one of the same layer), odd levels being left for
    // the dim layer.  zBand comes from the Android window type (P2.4,
    // window_session_adapter.cpp).  internalDim: the adapter's own dim session (no Android
    // window: no Java callbacks, not focusable / touchable) at forcedZLevel.
    // ohWindowFlags: OH WindowFlag bits set on the property before connecting
    // (P2.3: WINDOW_FLAG_IS_TOAST for an Android TYPE_TOAST window, as ArkUI's
    // SubwindowOhos::SetToastWindowOption does for an app toast).
    OhMainSessionResult connectSubSession(int32_t parentWindowId, bool focusable, bool touchable,
                                          const std::string& windowName,
                                          int32_t x, int32_t y, int32_t width, int32_t height,
                                          JavaVM* jvm, jobject javaWindow,
                                          bool internalDim = false, int32_t forcedZLevel = 0,
                                          uint32_t ohWindowFlags = 0, int32_t zBand = 0);
    // Sub session move / resize request (OH MoveTo / Resize): UpdateSessionRect
    // with MOVE when only the origin changed, RESIZE otherwise; a repeat of the
    // last request is not sent.  Returns 1 for a main window or alias (its
    // geometry is SceneBoard's; nothing is sent), 0 on success, else the WSError.
    int32_t updateSessionRect(int32_t persistentId, int32_t x, int32_t y, int32_t width, int32_t height);

    // Dim / blur-behind layer (P2.2, AOSP Dimmer): one per MAIN session (the
    // AOSP Task), sized like it, placed DIRECTLY BELOW windowId -- the top
    // dimming window (AOSP Dimmer.adjustPosition: relative layer -1):
    //   - a sub session: an adapter dim sub session under the window's parent
    //     at subWindowZLevel(window) - 1 (RS clips every node to its window,
    //     so only a separate window can sit between two sub sessions);
    //   - a task window (alias): dim nodes under the root node right below
    //     the window's node;
    //   - the task root window: dim nodes at index 0 of the root node.
    // Two CanvasNodes, matching SurfaceFlinger's order (blur of what is behind
    // at full strength, then the color at alpha on top): a blur node (alpha 1,
    // BACKGROUND_BLUR_RADIUS) whose child carries BACKGROUND_COLOR =
    // (alpha * 255) << 24 | rgb.  A new place moves the layer; alpha <= 0 and
    // blurRadius <= 0 removes it.  Flushes.  0 / -1.
    // taskKey: the task's main session.  windowId < 0: no dimming window is
    // left -- the layer keeps its place and only its look changes (AOSP: the
    // dim animates out where it is).
    int32_t setDim(int32_t taskKey, int32_t windowId, uint32_t rgb, float alpha, float blurRadius);
    bool isSubSession(int32_t persistentId);

    // ---- session-level faces: an alias resolves to its session ----------------

    // Input truth (Input_Adapter_design_v2 8.7): TOUCHABLE + TOUCH_HOT_AREA.
    // hotRects: flat window-relative {x, y, w, h} tuples, rectCount a multiple of 4.
    int32_t updateInputTruth(int32_t persistentId, bool touchable,
                             const int32_t* hotRects, int32_t rectCount);
    // ActivityInfo.SCREEN_ORIENTATION_* -> ACTION_UPDATE_ORIENTATION.
    int32_t updateOrientation(int32_t persistentId, int32_t androidOrientation);
    // requestedVisibleTypes status / navigation bits -> STATUS_PROPS / NAVIGATION_PROPS.
    int32_t setSystemBarEnable(int32_t persistentId, bool statusEnable, bool navEnable);
    // TYPE_SYSTEM avoid area -> [statusL,T,R,B, navL,T,R,B] in display coordinates.
    bool getSystemBarInsets(int32_t persistentId, int32_t out[8]);
    // Display-scoped nav-bar presence; false = absent or cannot tell yet.
    bool hasNavigationBar(int32_t displayId);
    int32_t requestFocus(int32_t persistentId);
    // OH-native main-window back (WindowSceneSessionImpl::PerformBack):
    // ISession::RequestSessionBack(moveToBackground).  SceneBoard runs its own
    // back handling; moveToBackground=true sends the session to the background
    // (desktop), the counterpart of Android moveTaskToBack.  An alias id
    // resolves to its session.
    int32_t requestSessionBack(int32_t persistentId, bool moveToBackground);
    // OH-native UIAbility terminateSelf under SceneBoard
    // (AbilityContextImpl::TerminateSelf): ISession::TerminateSession with an
    // AAFwk::SessionInfo carrying the result code.  SceneBoard runs its exit
    // transition and then closes the ability through AMS.  An alias id
    // resolves to its session.
    int32_t terminateSession(int32_t persistentId, int32_t resultCode);
    int32_t terminateSessionWithResult(int32_t persistentId, int32_t resultCode,
            const std::string& action, const std::string& uri, const std::string& type,
            const std::string& extrasJson, bool hasData);
    int32_t requestFocusByOhToken(uint64_t ohTokenAddr);
    // First drawn frame, once per SESSION whichever of its windows (root id or
    // alias) reports it first: root node frame, layout report
    // (NotifyFrameLayoutFinishFromApp), then RemoveStartingWindow.
    int32_t notifyFirstFrame(int32_t persistentId);

    // ---- surface face (surface/jni) -------------------------------------------
    // Per-window: the id is the root window's persistentId or a task-window alias.

    OHOS::sptr<OHOS::Surface> getProducerSurface(int32_t persistentId);
    uint64_t getChildNodeId(int32_t persistentId);      // 0 = unknown window
    // Session-level: the SceneBoard window node (an alias yields its session's).
    uint64_t getWindowNodeId(int32_t persistentId);     // 0 = unknown session
    // AOSP-ABI ANativeWindow wrapping the window's child-node producer
    // (oh_anw_wrap), created on first use and cached for the window's lifetime.
    // A B-4 layer window comes with one reference for the caller (Part 5), which
    // the caller gives back; a session window with none.
    void* getOhNativeWindow(int32_t persistentId);
    // Producer half of a resize (SET_BUFFERS_DIMENSIONS), deferred until the
    // native window exists.  Returns 0 on success.  Layout reporting to the
    // session follows the root window only.
    int setProducerBufferGeometry(int32_t persistentId, int32_t width, int32_t height);

    // ---- session stage face (OhSessionStage, binder threads) -------------------

    // Also resizes every task window of the session when the size changes.
    void onUpdateRect(int32_t persistentId, int32_t x, int32_t y, int32_t width, int32_t height,
                      uint32_t reason);
    void onForeground(int32_t persistentId);
    void onBackground(int32_t persistentId);
    // Server-side destroy (NotifyDestroy): drop the child nodes (task windows
    // included) and the record; no Disconnect is sent back.
    void onDestroy(int32_t persistentId);

private:
    OhSceneSessionClient() = default;
    OhSceneSessionClient(const OhSceneSessionClient&) = delete;
    OhSceneSessionClient& operator=(const OhSceneSessionClient&) = delete;

    // One task window (stage T1): an extra SELF_DRAWING child under the
    // session's root node.  Guarded by the owning SessionRecord::m.
    // Surface design F3 (invariant, westlake 6b80c26): the one rule both writers of a node's bounds from the
    // transaction side apply (setWindowBounds, setLayerState) -- an empty rectangle never overwrites a window /
    // content node or a layer node.  Empty = not (finite and > 0) in either dimension: 0, negative, NaN, inf.
    static bool RectEmpty(float w, float h)
    {
        return !(std::isfinite(w) && std::isfinite(h) && w > 0.0f && h > 0.0f);
    }
    // Under the record's m: true when the rect is refused; `say` true only the first time for `noted`'s window.
    static bool RefuseEmptyRectLocked(float w, float h, bool& noted, bool& say)
    {
        if (!RectEmpty(w, h)) {
            return false;
        }
        say = !noted;
        noted = true;
        return true;
    }

    struct ChildWindow {
        int32_t windowId;
        uint64_t nodeId;
        OHOS::sptr<OHOS::Surface> producer;
        void* ohNativeWindow = nullptr;            // AOSP-ABI wrapper (oh_anw_wrap), lazy
        bool hasPendingGeometry = false;
        int32_t pendingWidth = 0, pendingHeight = 0;
        bool visible = true;
        float alpha = 1.0f;                        // its own (a layer: times its owner's on the node, Part 4)
        float containerAlpha = 1.0f;               // a layer: its SurfaceView container's (Part 4 review)
        bool containerVisible = true;              // a layer: its SurfaceView container's (Part 4 review)
        // Layer surface (B-4): its owner window; 0 = a task window.  subLayer and
        // layerSeq place it in the owner's group (root_child_order.h).
        int32_t layerOwner = 0;
        int32_t subLayer = 0;
        uint64_t layerSeq = 0;
        // A layer: the last setLayerState version applied (PR-B review B4), and its node's bounds / frame as last
        // sent (attach: (0, 0, width, height)).
        uint64_t stateVersion = 0;
        bool hasRect = false;
        float rectX = 0.0f, rectY = 0.0f, rectW = 0.0f, rectH = 0.0f;
        bool emptyRectNoted = false;               // setWindowBounds' empty-rect refusal said (F3, once)
        bool stateEmptyRectNoted = false;          // setLayerState's empty-rect refusal said (F3, once)
    };
    using ChildPtr = std::shared_ptr<ChildWindow>;

    struct SessionRecord {
        int32_t persistentId = 0;
        uint64_t ohTokenAddr = 0;
        OHOS::sptr<OHOS::Rosen::ISession> session;
        std::string identityToken;
        OHOS::sptr<OHOS::Rosen::WindowSessionProperty> property;   // client-side mirror
        OHOS::sptr<OhSessionStage> stage;
        OHOS::sptr<OhWindowEventChannel> channel;
        OHOS::sptr<OHOS::IRemoteObject> renderSession;
        std::string bundleName;                    // the app's package (B-4 switch, D-4)
        uint64_t windowNodeId = 0;
        // RSRootNode between the window node and the child (OH ArkUI topology:
        // window -> root -> ... -> SELF_DRAWING).  Its frame is set at the first
        // drawn frame; RS treats the window's first frame as ready only then.
        uint64_t rootNodeId = 0;
        bool rootFrameSet = false;
        uint64_t childNodeId = 0;
        OHOS::sptr<OHOS::Surface> producer;        // child node producer, lives with the record
        void* ohNativeWindow = nullptr;            // AOSP-ABI wrapper (oh_anw_wrap), lazy
        bool hasPendingGeometry = false;
        int32_t pendingWidth = 0;
        int32_t pendingHeight = 0;
        bool rootChildVisible = true;              // setTaskWindowVisible on the root window id
        float rootChildAlpha = 1.0f;               // setWindowAlpha on the root window id (B-4 Part 4)
        int32_t displayId = 0;
        int32_t x = 0, y = 0, width = 0, height = 0;
        bool rectArrived = false;                  // first UpdateRect seen
        bool visible = false;                      // Foreground acknowledged
        bool foregroundAcked = false;              // NotifySessionForeground since last show()
        bool firstFrameSent = false;
        bool emptyRectNoted = false;               // setWindowBounds' empty-rect refusal said for the content node (F3, once)
        // OH WindowSessionImpl::FlushLayoutSize counterpart: the window size last
        // reported through ISession::NotifyFrameLayoutFinishFromApp (sets the
        // server's layoutRect_, which ArkUI WindowScene compares before it removes
        // the starting window).
        bool layoutReported = false;
        int32_t reportedLayoutW = 0, reportedLayoutH = 0;
        // Task windows (stage T1), bottom -> top.  The root window sits among
        // them at rootWindowPos (0 = below every task window; moveTaskWindowToTop
        // on the root id puts it on top).
        std::vector<ChildPtr> extraWindows;
        size_t rootWindowPos = 0;
        // Layer surfaces (B-4), any owner window; not in extraWindows.
        std::vector<ChildPtr> layerSurfaces;
        uint64_t nextLayerSeq = 0;
        // Sub session (P2.2): created by CreateAndConnectSpecificSession under
        // parentPersistentId (a SceneBoard session id); shown with Show / Hide,
        // destroyed with DestroyAndDisconnectSpecificSession.
        bool isSub = false;
        int32_t parentPersistentId = 0;
        bool rectRequested = false;                // a request rect was sent (UpdateSessionRect)
        // Sub session z order (P2.2): this session's subWindowZLevel, and per
        // z band (P2.4, AOSP sub layer; see connectSubSession) the next offset
        // handed to a sub session created under this one (2, 4, 6, ...).
        int32_t subZLevel = 0;
        std::map<int32_t, int32_t> nextSubZOffset;
        // Dim / blur-behind layer (P2.2), main sessions only: blur node and its
        // color child, under this session's root (dimPlace ROOT) or under the
        // root of the dim sub session dimSubSession (dimPlace SUB).
        enum class DimPlace { NONE, ROOT, SUB };
        DimPlace dimPlace = DimPlace::NONE;
        uint64_t dimBlurNodeId = 0;
        uint64_t dimColorNodeId = 0;
        int32_t dimBelowWindow = 0;     // ROOT: the window id the layer sits below
        int32_t dimSubSession = 0;      // SUB: the dim sub session
        std::weak_ptr<SessionRecord> dimSubRecord;   // SUB: that session's record as placed (identity)
        int32_t dimSubParent = 0;       //      its parent session
        int32_t dimSubZLevel = 0;       //      its subWindowZLevel
        int32_t reqX = 0, reqY = 0, reqW = 0, reqH = 0;
        // Operation order (B-4, PR #142 review): every add, remove and reorder of
        // the root node's children -- the record change and its RS commands --
        // runs under rsOrder, after re-validating the record, so RS receives them
        // in the order the record changed and nothing is sent to a torn-down root.
        // setDim decides again under the main session's rsOrder before it places
        // a dim layer (session still live, no layer placed meanwhile, the holder
        // root -- the main's for ROOT, the live dim sub session's for SUB --
        // unchanged; for SUB it holds the sub's rsOrder from that validation through
        // the placement, as removeDim does while the dim leaves the sub's root) and
        // sends the blur /
        // colour properties and their flush under it; onUpdateRect's record update
        // and RS bounds / frames run under it too (B-4 PR-A, the pre-caller gate).
        // Outside: only the SceneBoard calls (connect / show / disconnect of the dim
        // sub session, its rect, z level) and the producer disconnects.  Lock order
        // rsOrder -> tableMutex_
        // -> m; a main session's rsOrder before its dim sub session's (setDim /
        // removeDim, SUB) -- no path takes a sub's and then its main's, and no other
        // path holds two.  Never held across a
        // SceneBoard / WMS call (connect, show, disconnect): SceneBoard calls
        // back into this client on binder threads (onDestroy); nor across a
        // producer disconnect (it can wait on the producer's mutex).
        std::mutex rsOrder;
        std::mutex m;                              // guards the fields above after insertion
        std::condition_variable cv;                // first UpdateRect / foreground ack
    };
    using RecordPtr = std::shared_ptr<SessionRecord>;

    // Lock order: tableMutex_ before SessionRecord::m (never the reverse).

    RecordPtr find(int32_t persistentId);          // root id or alias -> session record
    RecordPtr take(int32_t persistentId);          // remove from the table and return (root ids only)
    // take, only while the id still maps to `expected` (one table lock: match-and-take)
    RecordPtr takeIf(int32_t persistentId, const RecordPtr& expected);
    // disconnect of a record already taken from the table
    void disconnectTaken(int32_t persistentId, const RecordPtr& rec);
    // disconnect of a dim sub session: only the record bound at placement, never by bare id
    void disconnectDimSub(int32_t persistentId, const RecordPtr& expected);
    bool isAlias(int32_t windowId);
    // Window id -> (record, task window or layer surface); child is nullptr for
    // the root window.  False for an unknown id.
    bool resolveWindow(int32_t windowId, RecordPtr& rec, ChildPtr& child);
    // resolveWindow, then rec->rsOrder taken into `order`, then resolved again
    // under it (the window may have gone while waiting).  False: not resolved,
    // `order` not held.
    bool resolveWindowOrdered(int32_t windowId, RecordPtr& rec, ChildPtr& child,
                              std::unique_lock<std::mutex>& order);
    // The live record holding window alias `windowId`; nullptr if none.
    RecordPtr recordOfAlias(int32_t windowId);
    // The root node's children, bottom -> top, from the record (root_child_order.h).
    // Caller holds rec->m.
    static std::vector<uint64_t> rootOrderLocked(const RecordPtr& rec);
    // 1 / 0 = window (root id or task-window alias) shown / hidden by
    // setTaskWindowVisible; -1 = not a window of this record.  Caller holds rec->m.
    static int windowVisibilityLocked(const RecordPtr& rec, int32_t windowId);
    // A window's alpha (setWindowAlpha); 1 for an unknown window.  Caller holds rec->m.
    static float windowAlphaLocked(const RecordPtr& rec, int32_t windowId);
    // True while `child` is one of the record's task windows or layer surfaces.
    // Caller holds rec->m.
    static bool childListedLocked(const RecordPtr& rec, const ChildPtr& child);
    // OHOS::system::GetParameter(key, ""): the B-4 switch's parameters.
    static std::string readParam(const char* key);
    // Unlinks the layer surfaces of window `owner` from the record (all of
    // them for owner 0), moving their ANativeWindows to `anws`.  Caller holds rec->m.
    static std::vector<ChildPtr> takeLayersLocked(const RecordPtr& rec, int32_t owner, std::vector<void*>& anws);
    // RemoveChild (rootId != 0) + Destroy for each layer; not flushed.
    static void destroyLayerNodes(uint64_t rootId, const std::vector<ChildPtr>& layers);
    // Before the nodes go, under rsOrder: flag each layer's producer window
    // abandoned (no frame is queued to a node being destroyed; no IPC).
    static void markLayerWindowsAbandoned(const std::vector<void*>& anws);
    // After rsOrder is released: disconnect those producers strictly first (OH's
    // DisconnectStrictly: every later connect / flush is refused, so a GPU producer
    // that dequeues on the OH window directly cannot reconnect through
    // RequestBuffer -- PR #142 review SF1), then disconnect the windows.  Both can
    // block on the producer's mutex while a RequestBuffer waits.
    static void disconnectLayerWindows(const std::vector<void*>& anws,
                                       const std::vector<OHOS::sptr<OHOS::Surface>>& producers);
    // After the nodes are gone: forget the aliases, take the producers out of the
    // layers (returned: kept alive for disconnectLayerWindows).  No lock held.
    std::vector<OHOS::sptr<OHOS::Surface>> releaseLayers(const RecordPtr& rec, const std::vector<ChildPtr>& layers);
    bool createChildNode(const RecordPtr& rec, const std::string& windowName);
    // CREATE_NODE_AND_SURFACE (SELF_DRAWING) on the default RS connection.
    bool createSurfaceNode(int32_t windowId, const std::string& windowName,
                           uint64_t& outNodeId, OHOS::sptr<OHOS::Surface>& outProducer);
    // AddChild(parent, child, index) + child bounds/frame (0,0,w,h); not flushed.
    static void attachSurfaceNode(uint64_t parentId, uint64_t childId, int32_t index, int32_t w, int32_t h);
    void destroyChildNode(const RecordPtr& rec);   // task windows + child + root: RemoveChild + Destroy + flush, release ANW
    // NotifyFrameLayoutFinishFromApp on the first report and on size changes.
    void reportLayoutSize(const RecordPtr& rec, int32_t width, int32_t height);
    // Dim layer helpers (P2.2).  removeDim tears the layer down wherever it
    // is; reinsertRootDim puts a ROOT layer back right below dimBelowWindow's
    // group (its layer surfaces included) after dimBelowWindow changed (not
    // flushed; the caller holds main->rsOrder).
    void removeDim(const RecordPtr& main);
    void reinsertRootDim(const RecordPtr& main);
    // RS AddChild / RemoveChild for PlaceInRootOrder's steps; not flushed.
    static void applyRootSteps(uint64_t rootId, const std::vector<RootOrderStep>& steps);
    // ISceneSessionManager through SA 4606 (P2.2), cached; dropped when the
    // remote dies so the next call fetches it again.  nullptr on failure.
    OHOS::sptr<OHOS::Rosen::ISceneSessionManager> sceneSessionManager();

    std::mutex ssmMutex_;
    OHOS::sptr<OHOS::Rosen::ISceneSessionManager> ssm_;
    OHOS::sptr<OHOS::IRemoteObject::DeathRecipient> ssmDeath_;

    std::mutex tableMutex_;
    std::map<int32_t, RecordPtr> sessions_;
    // Task-window alias -> owning session persistentId (guarded by tableMutex_).
    std::map<int32_t, int32_t> windowAlias_;
    std::atomic<int32_t> nextWindowId_{kFirstTaskWindowId};

    // Nav-bar presence from the last TYPE_SYSTEM avoid-area measurement.
    std::atomic<bool> navBarKnown_{false};
    std::atomic<bool> navBarPresent_{false};
};

}  // namespace oh_adapter

#endif  // OH_SCENE_SESSION_CLIENT_H
