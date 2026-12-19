/*
 * oh_surface_bridge.cpp
 *
 * Implements OHSurfaceBridge: binds a SceneBoard main window's adapter child
 * node (SELF_DRAWING, created by OhSceneSessionClient) and wraps its producer
 * Surface as OHGraphicBufferProducer for Android.
 * Design: SceneBoard_Window_Bridge_design.html 8.1.
 *
 * Reference:
 *   OH: graphic_surface/surface/include/surface.h
 *
 * 2026-05-08 G2.14ad: removed RSUIDirector. helloworld uses hwui+EGL direct
 * buffer push; the ArkUI RSUIDirector view-tree manager is not needed and was
 * injecting an RSRootNode child that polluted the surface subtree (RS hilog
 * "Generator not registered for node type 1/129").
 */
#include "oh_surface_bridge.h"

// Route C (design 2.8.1 C-5): node properties are hand-written ModifierNG
// commands; no RSSurfaceNode object exists in this process.
#include "rs_property_wire.h"
#include "oh_graphic_buffer_producer.h"
#include "pixel_format_mapper.h"
#include "oh_scene_session_client.h"   // P1.3: nodes + producer live with the session

#include <android/log.h>

#include "surface.h"

#include "oh_br_trace.h"   // G2.14ac IPC trace+log macros

#define LOG_TAG "OH_SurfaceBridge"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {

// SB-3 v2 (2026-08-18): window shadow color (ARGB) for shadows converted from
// AOSP surfaceInsets.  Alpha rides in the color's A channel (RS has no
// SHADOW_ALPHA applier server-side - it would be dropped silently).  Tuned by
// eye on device.
constexpr uint32_t kDialogShadowArgb = 0x55000000;

OHSurfaceBridge& OHSurfaceBridge::getInstance() {
    static OHSurfaceBridge instance;
    return instance;
}

bool OHSurfaceBridge::createSurface(int32_t sessionId, const std::string& windowName,
                                     int32_t width, int32_t height, int32_t format,
                                     int32_t siL, int32_t siT, int32_t siR, int32_t siB)
{
    OH_BR_IPC_SCOPE("SurfaceBridge.createSurface",
                    "session=%{public}d name=%{public}s w=%{public}d h=%{public}d fmt=%{public}d",
                    sessionId, windowName.c_str(), width, height, format);
    std::lock_guard<std::mutex> lock(mutex_);

    // 2026-06-01 (surface churn / multi-cycle crash fix): IDEMPOTENT.
    // WindowSessionAdapter.relayout calls nativeCreateOHSurface on EVERY
    // relayout; tearing the producer down under a live ViewRootImpl churned the
    // OH surface and crashed the framework after a few minimize/restore cycles.
    // The binding is created once per session and reused; size changes go
    // through updateSurfaceSize.
    {
        auto existingIt = sessions_.find(sessionId);
        if (existingIt != sessions_.end()) {
            auto& existing = existingIt->second;
            LOGI("createSurface: session %{public}d exists, reuse (requested %{public}dx%{public}d, "
                 "current %{public}dx%{public}d)", sessionId, width, height, existing->width, existing->height);
            // SB-3 v2: refresh the insets-derived shadow on reuse.  The first
            // relayout can run before updateViewLayout delivered the surfaceInsets
            // (OhRsSetShadow is add-once / update-after internally).
            existing->siL = siL; existing->siT = siT;
            existing->siR = siR; existing->siB = siB;
            if (existing->childNodeId != 0 && (siL > 0 || siT > 0)) {
                const float elevation = 0.5f * static_cast<float>(siL > siT ? siL : siT);
                oh_shim::OhRsSetShadow(existing->childNodeId, elevation, kDialogShadowArgb, 0.0f, 0.0f);
            }
            return true;
        }
    }

    OhSceneSessionClient& client = OhSceneSessionClient::getInstance();
    const uint64_t childNodeId = client.getChildNodeId(sessionId);
    const uint64_t windowNodeId = client.getWindowNodeId(sessionId);
    OHOS::sptr<OHOS::Surface> ohSurface = client.getProducerSurface(sessionId);
    if (childNodeId == 0 || windowNodeId == 0 || ohSurface == nullptr) {
        LOGE("createSurface: session %{public}d has no child node / producer (child=%{public}llu "
             "window=%{public}llu producer=%{public}p) - connectMainSession must succeed first",
             sessionId, (unsigned long long)childNodeId, (unsigned long long)windowNodeId,
             (void*)ohSurface.GetRefPtr());
        return false;
    }

    auto session = std::make_unique<SurfaceSession>();
    session->sessionId = sessionId;
    session->windowNodeId = windowNodeId;
    session->childNodeId = childNodeId;
    session->ohSurface = ohSurface;
    session->width = width;
    session->height = height;
    session->format = format;
    session->siL = siL; session->siT = siT; session->siR = siR; session->siB = siB;

    // Child-node geometry (bounds + frame, window-local) is written by the
    // client from UpdateRect only - one writer.  The bridge handles the
    // producer half: AOSP's BLASTBufferQueue is constructed with the window
    // size; the producer keeps its creation-time default size otherwise
    // (Surface::SetDefaultWidthAndHeight is consumer-only), so the first
    // relayout size goes out as SET_BUFFERS_DIMENSIONS (applied when the
    // native window exists).
    if (width > 0 && height > 0) {
        client.setProducerBufferGeometry(sessionId, width, height);
    }

    // SB-3 v2: AOSP surfaceInsets -> OH window shadow on the buffer node
    // (elevation = si/2 px, inverse of WindowManager.java setSurfaceInsets
    // ceil(z*2)); RS draws an elevation shadow OUTSIDE bounds - no buffer /
    // bounds expansion, no input impact.  Monotonic, like AOSP insets.
    if (siL > 0 || siT > 0) {
        const float elevation = 0.5f * static_cast<float>(siL > siT ? siL : siT);
        oh_shim::OhRsSetShadow(childNodeId, elevation, kDialogShadowArgb, 0.0f, 0.0f);
    }

    const uint64_t uniqueId = ohSurface->GetUniqueId();
    sessions_[sessionId] = std::move(session);
    LOGI("createSurface: session=%{public}d name=%{public}s size=%{public}dx%{public}d window=%{public}llu "
         "child=%{public}llu producer uniqueId=0x%{public}llx", sessionId, windowName.c_str(), width, height,
         (unsigned long long)windowNodeId, (unsigned long long)childNodeId, (unsigned long long)uniqueId);
    return true;
}

int64_t OHSurfaceBridge::getSurfaceHandle(int32_t sessionId,
                                           int32_t width, int32_t height,
                                           int32_t format)
{
    OH_BR_IPC_SCOPE("SurfaceBridge.getSurfaceHandle",
                    "session=%{public}d w=%{public}d h=%{public}d fmt=%{public}d",
                    sessionId, width, height, format);
    std::lock_guard<std::mutex> lock(mutex_);

    auto it = sessions_.find(sessionId);
    if (it == sessions_.end()) {
        LOGE("getSurfaceHandle: Session %{public}d not found", sessionId);
        return 0;
    }

    auto& session = it->second;

    // Create OHGraphicBufferProducer if not already created
    if (session->producerAdapter == nullptr) {
        if (!session->ohSurface) {
            LOGE("getSurfaceHandle: OH Surface is null for session %{public}d", sessionId);
            return 0;
        }

        // Set buffer queue size for triple buffering
        session->ohSurface->SetQueueSize(3);

        auto* producer = new OHGraphicBufferProducer(session->ohSurface);
        producer->connect();
        session->producerAdapter = producer;

        LOGI("getSurfaceHandle: Created OHGraphicBufferProducer for session %{public}d", sessionId);
    }

    // No resize here (design 9.1 item 8 / G9): the handle lookup is not a
    // geometry channel; Java calls updateSurfaceSize right after this.

    // Return the OHGraphicBufferProducer pointer as opaque handle
    // Android side casts this to create a SurfaceControl that delegates to it
    return reinterpret_cast<int64_t>(session->producerAdapter);
}

void OHSurfaceBridge::notifyDrawingCompleted(int32_t sessionId) {
    OH_BR_IPC_SCOPE("SurfaceBridge.notifyDrawingCompleted", "session=%{public}d", sessionId);
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (sessions_.find(sessionId) == sessions_.end()) {
            LOGW("notifyDrawingCompleted: Session %{public}d not found", sessionId);
            return;
        }
    }
    // Commit the pending RS commands (property / node commands queued by the
    // C-5 encoder and the wm C-3 wrappers) through RSTransactionProxy.
    oh_shim::OhRsFlush();
}

void OHSurfaceBridge::updateSurfaceSize(int32_t sessionId, int32_t x, int32_t y,
                                        int32_t width, int32_t height) {
    OH_BR_IPC_SCOPE("SurfaceBridge.updateSurfaceSize",
                    "session=%{public}d x=%{public}d y=%{public}d w=%{public}d h=%{public}d",
                    sessionId, x, y, width, height);
    bool sizeChanged = false;
    {
        std::lock_guard<std::mutex> lock(mutex_);
        auto it = sessions_.find(sessionId);
        if (it == sessions_.end()) {
            LOGW("updateSurfaceSize: Session %{public}d not found", sessionId);
            return;
        }
        auto& session = it->second;
        if (width <= 0 || height <= 0) {
            LOGW("updateSurfaceSize: session=%{public}d ignoring empty size %{public}dx%{public}d",
                 sessionId, width, height);
            return;
        }
        if (session->x == x && session->y == y && session->width == width && session->height == height) {
            LOGD("updateSurfaceSize: session=%{public}d unchanged [%{public}d,%{public}d %{public}dx%{public}d]",
                 sessionId, x, y, width, height);
            return;
        }
        sizeChanged = (session->width != width || session->height != height);
        session->x = x;
        session->y = y;
        session->width = width;
        session->height = height;
    }
    // Producer half of the resize (AOSP: BLASTBufferQueue.update ->
    // setDefaultBufferSize): without it the OH native window keeps allocating
    // at its creation-time size and RS scales those buffers into the new bounds
    // (G10 forensics 2026-09-20).  The node half (child bounds / frame, window-
    // local) follows UpdateRect in the client; the display-coordinate x / y
    // received here are not node geometry and are only logged.
    if (sizeChanged) {
        OhSceneSessionClient::getInstance().setProducerBufferGeometry(sessionId, width, height);
    }
    LOGI("updateSurfaceSize: session=%{public}d frame=[%{public}d,%{public}d %{public}dx%{public}d] "
         "producer resize=%{public}d", sessionId, x, y, width, height, sizeChanged ? 1 : 0);
}

void OHSurfaceBridge::destroySurface(int32_t sessionId) {
    OH_BR_IPC_SCOPE("SurfaceBridge.destroySurface", "session=%{public}d", sessionId);
    std::lock_guard<std::mutex> lock(mutex_);

    auto it = sessions_.find(sessionId);
    if (it == sessions_.end()) {
        LOGW("destroySurface: Session %{public}d not found", sessionId);
        return;
    }

    auto& session = it->second;

    // Disconnect and delete the OHGraphicBufferProducer
    if (session->producerAdapter) {
        auto* producer = static_cast<OHGraphicBufferProducer*>(session->producerAdapter);
        producer->disconnect();
        delete producer;
        session->producerAdapter = nullptr;
    }

    // The producer Surface and both nodes belong to the session client, which
    // tears them down on disconnect / NotifyDestroy.
    session->ohSurface = nullptr;
    sessions_.erase(it);

    LOGI("destroySurface: session=%{public}d destroyed", sessionId);
}

}  // namespace oh_adapter
