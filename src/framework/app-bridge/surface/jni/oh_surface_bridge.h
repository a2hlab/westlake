/*
 * oh_surface_bridge.h
 *
 * Surface bridging between the Android framework and OH RenderService for a
 * SceneBoard main window (SceneBoard_Window_Bridge_design.html 8.1).
 *
 * Node layout: SceneBoard creates the WINDOW node from the adapter's nodeId at
 * ISession::Connect; the adapter attaches its own SELF_DRAWING CHILD node that
 * carries the hwui buffers.  Both nodes and the child's producer Surface are
 * owned by OhSceneSessionClient (oh_scene_session_client.h); this bridge only
 * wraps the producer as an Android-compatible IGraphicBufferProducer so that
 * BLASTBufferQueue / hwui render straight into OH's BufferQueue (zero-copy).
 *
 * Lifecycle per window (key: persistentId):
 *   1. createSurface()          — bind to the session's child node + producer
 *   2. getSurfaceHandle()       — OHGraphicBufferProducer for SurfaceControl
 *   3. notifyDrawingCompleted() — flush the implicit RS transaction (OhRsFlush)
 *   4. updateSurfaceSize()      — producer half of a resize (buffer geometry)
 *   5. destroySurface()         — release the producer adapter
 * Child-node geometry follows UpdateRect inside the client (single writer).
 *
 * 2026-05-08 G2.14ad: no RSUIDirector - hwui + EGL push buffers directly; the
 * ArkUI view-tree manager would inject an RSRootNode into the subtree.
 */
#ifndef OH_SURFACE_BRIDGE_H
#define OH_SURFACE_BRIDGE_H
#include <refbase.h>

#include <cstdint>
#include <memory>
#include <unordered_map>
#include <mutex>
#include <string>

// Forward declarations for OH types to avoid header dependency in this header.
// Actual includes are in the .cpp file.
namespace OHOS {
    template<typename T> class sptr;
    class Surface;
    class SurfaceBuffer;
    class SyncFence;
}

namespace oh_adapter {

/**
 * Per-window surface state managed by OHSurfaceBridge.
 */
struct SurfaceSession {
    int32_t sessionId = -1;                // persistentId

    // RS nodes of the session (owned by OhSceneSessionClient).
    uint64_t windowNodeId = 0;             // SceneBoard window node (our nodeId)
    uint64_t childNodeId = 0;              // adapter SELF_DRAWING buffer node
    OHOS::sptr<OHOS::Surface> ohSurface;   // child-node producer

    // Android-side adapter (opaque pointer; actual type is OHGraphicBufferProducer)
    // Prevent circular include; the .cpp manages the real type.
    void* producerAdapter = nullptr;
    void* surfaceControlNative = nullptr;

    // Last frame handed in by Java relayout / relayoutAsync (display
    // coordinates); the size drives the producer buffer geometry.
    int32_t x = 0;
    int32_t y = 0;
    int32_t width = 0;
    int32_t height = 0;
    int32_t format = 0;

    // SB-3 (2026-08-17): WindowManager.LayoutParams.surfaceInsets for this window,
    // converted into an RS window shadow (0 for non-shadowed windows).
    int32_t siL = 0;
    int32_t siT = 0;
    int32_t siR = 0;
    int32_t siB = 0;
};

/**
 * Singleton bridge managing OH surfaces for all window sessions.
 */
class OHSurfaceBridge {
public:
    static OHSurfaceBridge& getInstance();

    /**
     * Bind to the child node and producer of a connected main session.
     * Idempotent: a second call for the same session reuses the binding.
     *
     * @param sessionId       persistentId (OhSceneSessionClient::connectMainSession).
     * @param windowName      Window name (informational only).
     * @param width           Initial width (producer buffer size).
     * @param height          Initial height.
     * @param format          Pixel format (Android PixelFormat value).
     * @return true on success.
     */
    bool createSurface(int32_t sessionId, const std::string& windowName,
                       int32_t width, int32_t height, int32_t format,
                       int32_t siL = 0, int32_t siT = 0,
                       int32_t siR = 0, int32_t siB = 0);

    /**
     * Get (or create) the native pointer that can back an Android SurfaceControl.
     * Internally creates OHGraphicBufferProducer wrapping the OH Surface.
     *
     * @param sessionId   Session ID.
     * @param width       Requested width (informational; no resize here).
     * @param height      Requested height.
     * @param format      Pixel format.
     * @return Opaque native pointer for SurfaceControl creation, or 0 on failure.
     */
    int64_t getSurfaceHandle(int32_t sessionId,
                             int32_t width, int32_t height, int32_t format);

    /**
     * Drawing completed — flush the implicit RS transaction.
     */
    void notifyDrawingCompleted(int32_t sessionId);

    /**
     * Record the relayout frame; on a size change, resize the producer buffers.
     * No-op when nothing changed.
     */
    void updateSurfaceSize(int32_t sessionId, int32_t x, int32_t y, int32_t width, int32_t height);

    /**
     * Release the producer adapter of a session (nodes stay with the client).
     */
    void destroySurface(int32_t sessionId);

    // (P2.2: the dim / blur-behind layer moved to OhSceneSessionClient::setDim,
    // a per-Task layer under the main session's root node - coloring the
    // flagged window's own node only dimmed that window's bounds.)

private:
    OHSurfaceBridge() = default;
    ~OHSurfaceBridge() = default;

    std::mutex mutex_;
    std::unordered_map<int32_t, std::unique_ptr<SurfaceSession>> sessions_;
};

}  // namespace oh_adapter

#endif  // OH_SURFACE_BRIDGE_H
