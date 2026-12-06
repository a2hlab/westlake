/*
 * rs_property_wire.h — hand-written ModifierNG property wire encoder (route C, C-5)
 *
 * Design: oh_interface_bionic_impl_design_v2.html §2.8.1 (C-5). This is OUR code,
 * not ported OH source: RSNode's property setters reach the render-side
 * implementation through member-function-pointer template arguments (the
 * 967-symbol root cause), so the properties the adapter needs are encoded
 * by hand against the upstream wire format instead.
 *
 * Use face (what the adapter's SurfaceControl wrappers need):
 *   OhRsSetBounds / OhRsSetFrame / OhRsSetAlpha / OhRsSetVisible / OhRsSetShadow
 * Each call emits RSAddModifierNG the first time it sees a (nodeId, property)
 * pair and RSUpdatePropertyXxx afterwards, matching upstream's sequence.
 *
 * Node tree face (SceneBoard main window, SceneBoard_Window_Bridge_design 8.1 / 8.3):
 *   OhRsAddChild / OhRsRemoveChild / OhRsDestroyNode
 *
 * HARD CONSTRAINTS (re-verified against OH 7.0.0.39, 2026-11-05; wire layouts and
 * every constant below are unchanged from weekly_20260302):
 *   - nodeId MUST come from GenerateNodeId() in THIS process: the server
 *     permission gate compares ExtractPid(nodeId) with the calling pid
 *     (rs_transaction_data.cpp:382-391).
 *   - Bounds and frame MUST be set as a pair: RSObjGeometry defaults width and
 *     height to -INFINITY (rs_obj_geometry.h:54) and the surface-node draw path
 *     uses FrameRect, not BoundsRect, for background/content/children/foreground
 *     (render_service/core/drawable/rs_surface_render_node_drawable.cpp:213-252).
 *     NOTE (SB-3 v2): the self-drawing BUFFER is mapped by Bounds + FrameGravity,
 *     NOT by Frame (rs_uni_render_util.cpp:685 dstRect = bounds) - Frame governs
 *     canvas content only.
 *   - An update command for a property the server never registered is dropped
 *     SILENTLY - no log, no error, transaction still commits
 *     (rs_node_command.h:136-138). Verify with the screen, never with logs.
 */
#ifndef OH_SHIM_CORE_RS_PROPERTY_WIRE_H
#define OH_SHIM_CORE_RS_PROPERTY_WIRE_H

#include <cstdint>

#include "common/rs_common_def.h"
#include "common/rs_vector4.h"

namespace oh_shim {

// The properties this encoder covers. Values are OUR enum, not OH's.
enum class RsProp {
    BOUNDS,
    FRAME,
    ALPHA,
    VISIBLE,
    // SB-3 v2: window shadow, converted from AOSP surfaceInsets.
    SHADOW_COLOR,
    SHADOW_OFFSET_X,
    SHADOW_OFFSET_Y,
    SHADOW_ELEVATION,
    // DIM: AOSP FLAG_DIM_BEHIND -> a semi-transparent black background color on
    // the flagged window's own APP_WINDOW_NODE.  The node draws its background
    // BEFORE its (translucent) buffer, so the color shows through the window's
    // transparent surround and is covered by the opaque dialog card.
    BACKGROUND_COLOR,
    // P2.2 dim / blur-behind (AOSP Dimmer): background blur radius of the dim
    // node (modifier BACKGROUND_FILTER).
    BACKGROUND_BLUR_RADIUS,
    // B-4 Phase 1 Part 2: how a SELF_DRAWING node maps a buffer whose size differs
    // from the node (modifier CLIP_TO_FRAME); a SurfaceView layer uses RESIZE.
    FRAME_GRAVITY,
};

// Id generators. Upstream keeps these in TUs that cannot be ported
// (rs_property.cpp / rs_modifier_ng.cpp), so the formula
// "(pid << 32) | monotonic counter starting at 1" is reproduced here
// (rs_property.cpp:41-53, rs_modifier_ng.cpp:195-206).
uint64_t GeneratePropertyId();
uint64_t GenerateModifierId();
// Node ids, same formula as RSNode::GenerateId (7.0.0.39 rs_node.cpp:3987-4000).
// rs_node.cpp is not in the rs shim source set (and patch 0018, which used to
// export GenerateId alone, retired with rs_surface_node.cpp), so nothing else
// in the process hands out node ids - this counter is the only one.
uint64_t GenerateNodeId();

// Property setters. First call for a given (nodeId, prop) emits
// RSAddModifierNG carrying the initial value; later calls emit the matching
// RSUpdatePropertyXxx. Commands are queued on RSTransactionProxy; the caller
// decides when to flush (see OhRsFlush below).
//
// SetBounds/SetFrame take the same (x, y, w, h) layout as Vector4f
// (rs_vector4.h:27-39) and must be used together - see the header note.
void OhRsSetBounds(OHOS::Rosen::NodeId nodeId, float x, float y, float w, float h);
void OhRsSetFrame(OHOS::Rosen::NodeId nodeId, float x, float y, float w, float h);
void OhRsSetAlpha(OHOS::Rosen::NodeId nodeId, float alpha);
void OhRsSetVisible(OHOS::Rosen::NodeId nodeId, bool visible);

// SB-3 v2: window shadow (converted from AOSP surfaceInsets; elevation is in
// px, = si/2 - the inverse of WindowManager.java setSurfaceInsets ceil(z*2)).
// First call for a node emits ONE RSAddModifierNG of type SHADOW (15,
// rs_modifier_ng_type.h:44) carrying a 4-entry property map (COLOR /
// OFFSET_X / OFFSET_Y / ELEVATION in ascending slot order, mirroring the
// upstream std::map marshalling); later calls emit the four matching updates.
// Alpha rides in argb's A channel: the server has NO SHADOW_ALPHA applier
// (rs_shadow_render_modifier.cpp:21-38) - a SHADOW_ALPHA update would be
// dropped silently.  Elevation mode draws a Skia-ShadowUtils-family shadow
// OUTSIDE bounds (rs_properties_painter.cpp:285-298) - no bounds/buffer
// expansion, no input impact.
void OhRsSetShadow(OHOS::Rosen::NodeId nodeId, float elevationPx, uint32_t argb,
                   float offsetX, float offsetY);

// Node background color, ARGB.  BACKGROUND_COLOR is ModifierNG type 6 / slot
// 23 with a real server-side applier (rs_background_color_render_modifier.cpp),
// unlike SHADOW_ALPHA.  A SELF_DRAWING_NODE with a buffer skips it
// (SKIP_BACKGROUND_COLOR); P2.2 uses it on the dim color CanvasNode.
void OhRsSetBackgroundColor(OHOS::Rosen::NodeId nodeId, uint32_t argb);
// Background blur radius (px) of a node: modifier BACKGROUND_FILTER (23),
// property BACKGROUND_BLUR_RADIUS (ordinal 116, float, animatable), as
// RSNode::SetBackgroundBlurRadius sends it.  The server builds the blur from
// the radius alone when it is > 0.9 (RSProperties::GenerateBackgroundMaterial-
// BlurFilter); the blur samples what is drawn below the node and is scaled by
// the node's own alpha, so the P2.2 dim keeps the blur node at alpha 1.
void OhRsSetBackgroundBlurRadius(OHOS::Rosen::NodeId nodeId, float radius);
// B-4 Phase 1 Part 2: FRAME_GRAVITY (modifier CLIP_TO_FRAME 12, property slot 52,
// value tag GRAVITY 19, not animatable -- the client RSFrameClipModifier uses
// Setter<RSProperty, Gravity>, rs_frame_clip_modifier.cpp:31).  `gravity` is an
// OHOS::Rosen::Gravity value (rs_properties_def.h: RESIZE = 9); a SurfaceView
// layer's buffer (BBQ size, possibly setFixedSize-smaller) is scaled to the node.
void OhRsSetFrameGravity(OHOS::Rosen::NodeId nodeId, int32_t gravity);

// Flush the implicit transaction (RSTransactionProxy::FlushImplicitTransaction).
// Separate from the setters so a bounds+frame pair goes out in ONE transaction.
void OhRsFlush();

// Drop the per-node modifier bookkeeping when a session/window goes away, so a
// recreated node with a fresh id does not inherit "already attached" state.
void OhRsForgetNode(OHOS::Rosen::NodeId nodeId);

// ---- node tree commands (7.0.0.39 rs_base_node_command.h) -------------------
// Hand-encoded for the same reason as the property commands: upstream's
// RSBaseNodeAddChild & co. are `extern template` RSCommandTemplate aliases whose
// instantiation would link the server-side BaseNodeCommandHelper.
// Wire: u16 type(BASE_NODE=0) | u16 subType | params..., every field through the
// padding RSMarshallingHelper::Marshalling, exactly as RSCommandTemplate::Marshalling.
// All three are PERMISSION_APP. Like the setters, the commands are queued on
// RSTransactionProxy's implicit transaction; call OhRsFlush to commit.
// Node ids: the server's permission gate checks ExtractPid(nodeId) against the
// calling pid, so parent and child must both carry this process's pid - true
// for the SceneBoard main-window node (SCB creates it from OUR client nodeId)
// and for the adapter-created SELF_DRAWING child (SceneBoard_Window_Bridge_design 8.1).

// BASE_NODE_ADD_CHILD (subType 1): params parent, child, index (-1 = append).
void OhRsAddChild(OHOS::Rosen::NodeId parent, OHOS::Rosen::NodeId child, int32_t index);
// BASE_NODE_REMOVE_CHILD (subType 4): params parent, child.
void OhRsRemoveChild(OHOS::Rosen::NodeId parent, OHOS::Rosen::NodeId child);
// BASE_NODE_DESTROY (subType 0): param node. Also forgets the node's modifier
// bookkeeping (OhRsForgetNode).
void OhRsDestroyNode(OHOS::Rosen::NodeId node);

// ---- root node commands (7.0.0.39 rs_root_node_command.h) -------------------
// The RSRootNode an ArkUI instance hangs under its window node.  RS decides an
// app window's "first frame ready" (RSSurfaceRenderNode::IsUIBufferAvailable ->
// IsFirstFrameReadyToDraw) ONLY from a child RSRootRenderNode with a non-empty
// frame and enableRender; without it the window node never gets
// NotifyUIBufferAvailable and SceneBoard never removes the starting window.
// Wire: u16 type(ROOT_NODE=5) | u16 subType | params..., as RSCommandTemplate.
// All PERMISSION_APP; queued on the implicit transaction like the others.

// ROOT_NODE_CREATE (subType 0): params id, isTextureExportNode(false).
void OhRsCreateRootNode(OHOS::Rosen::NodeId root);
// ATTACH_TO_UNI_SURFACENODE (subType 2): params root, surfaceNode.  The uni-render
// attach that RSRootNode::AttachRSSurfaceNode sends (AttachRootNodeCmdModifier).
void OhRsAttachRootToSurface(OHOS::Rosen::NodeId root, OHOS::Rosen::NodeId surfaceNode);
// SET_ENABLE_RENDER (subType 3): params root, flag (RSUIDirector sends true).
void OhRsSetRootEnableRender(OHOS::Rosen::NodeId root, bool enable);

// ---- canvas node commands (7.0.0.39 rs_canvas_node_command.h) --------------
// CANVAS_NODE_CREATE: type CANVAS_NODE (2), subType 0, params id,
// isTextureExportNode(false); PERMISSION_APP.  The only command
// RSCanvasNode::Create sends without an RSUIContext (rs_canvas_node.cpp).
// P2.2 uses canvas nodes for the dim / blur-behind layer.
void OhRsCreateCanvasNode(OHOS::Rosen::NodeId node);

} // namespace oh_shim

#endif // OH_SHIM_CORE_RS_PROPERTY_WIRE_H
