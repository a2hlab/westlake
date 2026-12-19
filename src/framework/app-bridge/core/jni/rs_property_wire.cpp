/*
 * rs_property_wire.cpp — hand-written ModifierNG property wire encoder (C-5).
 * Design + full byte layout: oh_interface_bionic_impl_design_v2.html §2.8.1.
 *
 * Every field below is written through RSMarshallingHelper::Marshalling, the
 * header-only generic that calls parcel.WriteUnpadBuffer(&val, sizeof(T))
 * (rs_marshalling_helper.h:119-123) and pads each write to 4 bytes
 * (c_utils parcel.cpp:408-431). Writing the SAME fields in the SAME order as
 * upstream is what makes the bytes match - the padding takes care of itself
 * on both sides.
 */

#include "rs_property_wire.h"

#include <map>
#include <mutex>
#include <set>
#include <utility>
#include <vector>

#include "command/rs_command.h"
#include "common/rs_color.h"
#include "property/rs_properties_def.h"   // OHOS::Rosen::Gravity (FRAME_GRAVITY)
#include "platform/common/rs_log.h"
#include "sandbox_utils.h"
#include "transaction/rs_marshalling_helper.h"
#include "transaction/rs_transaction_proxy.h"

namespace oh_shim {
namespace {

using OHOS::Parcel;
using OHOS::Rosen::NodeId;
using OHOS::Rosen::RSCommand;
using OHOS::Rosen::RSCommandPermissionType;
using OHOS::Rosen::RSContext;
using OHOS::Rosen::RSMarshallingHelper;
using OHOS::Rosen::RSTransactionProxy;

constexpr uint16_t CMD_TYPE_RS_NODE = 1;              // RSCommandType::RS_NODE, rs_command.h:37
constexpr uint16_t SUB_ADD_MODIFIER_NG = 0x0b00;      // rs_node_command.h:110
constexpr uint16_t SUB_UPDATE_BOOL = 0x0100;          // rs_node_command.h:33
constexpr uint16_t SUB_UPDATE_FLOAT = 0x0101;         // :34
constexpr uint16_t SUB_UPDATE_COLOR = 0x0103;         // :36
constexpr uint16_t SUB_UPDATE_VECTOR4F = 0x0114;      // :53
constexpr uint16_t SUB_UPDATE_GRAVITY = 0x0104;       // :37

// ModifierNG::RSModifierType (rs_modifier_ng_type.h:24-45)
constexpr uint16_t MOD_BOUNDS = 1;
constexpr uint16_t MOD_FRAME = 2;
constexpr uint16_t MOD_ALPHA = 4;
constexpr uint16_t MOD_VISIBILITY = 13;
constexpr uint16_t MOD_SHADOW = 15;                   // rs_modifier_ng_type.h:44
constexpr uint16_t MOD_BACKGROUND_COLOR = 6;          // rs_modifier_ng_type.h:33
constexpr uint16_t MOD_BACKGROUND_FILTER = 23;        // rs_modifier_ng_type.h:54
constexpr uint16_t MOD_CLIP_TO_FRAME = 12;            // rs_modifier_ng_type.h:41 (RSFrameClipModifier)

// ModifierNG::RSPropertyType slot (X-macro ordinals in rs_property_ng_type.in)
constexpr uint16_t SLOT_BOUNDS = 1;
constexpr uint16_t SLOT_FRAME = 2;
constexpr uint16_t SLOT_ALPHA = 20;
constexpr uint16_t SLOT_VISIBLE = 57;
constexpr uint16_t SLOT_SHADOW_COLOR = 58;            // rs_property_ng_type.in:74
constexpr uint16_t SLOT_SHADOW_OFFSET_X = 59;         // :75
constexpr uint16_t SLOT_SHADOW_OFFSET_Y = 60;         // :76
// 61 = SHADOW_ALPHA: NO server-side applier (rs_shadow_render_modifier.cpp:21-38),
// would be dropped silently - alpha rides in SHADOW_COLOR's A channel instead.
constexpr uint16_t SLOT_SHADOW_ELEVATION = 62;        // :78
constexpr uint16_t SLOT_BACKGROUND_COLOR = 23;        // rs_property_ng_type.in:39 (X-macro ordinal)
constexpr uint16_t SLOT_BACKGROUND_BLUR_RADIUS = 116; // rs_property_ng_type.in:132 (ordinal = line - 16)
constexpr uint16_t SLOT_FRAME_GRAVITY = 52;           // rs_property_ng_type.in:68 (ordinal = line - 16)

// Value-type tag carried by RSRenderProperty::Marshalling
// (rs_render_property.h:77-122). uint8_t on the wire.
constexpr uint8_t VT_BOOL = 1;
constexpr uint8_t VT_FLOAT = 3;
constexpr uint8_t VT_RS_COLOR = 5;
constexpr uint8_t VT_VECTOR4F = 10;
constexpr uint8_t VT_GRAVITY = 19;                     // RSPropertyType::GRAVITY, rs_render_property.h:73-92

// RSPropertyUnit (rs_render_property.h:126-132). The server overwrites this at
// attach time via UpdatePropertyUnitNG, so UNKNOWN is safe for all properties.
constexpr uint8_t UNIT_UNKNOWN = 0;

// PropertyUpdateType (rs_render_property.h:69-75). OVERWRITE only:
// INCREMENTAL means "add to current value" and would drift.
constexpr uint8_t UPDATE_TYPE_OVERWRITE = 0;

constexpr int PID_SHIFT = 32;

// ---- per-property static description ---------------------------------------

struct PropDesc {
    uint16_t modifierType;
    uint16_t slot;
    uint8_t valueTag;
    bool animatable;   // decides the wire shape: animatable adds a trailing unit
    bool hasDedup;     // ONLY BOUNDS and FRAME override DeduplicationMarshalling
    uint16_t updateSubType;
};

PropDesc DescOf(RsProp p)
{
    switch (p) {
        case RsProp::BOUNDS:
            return { MOD_BOUNDS, SLOT_BOUNDS, VT_VECTOR4F, true, true, SUB_UPDATE_VECTOR4F };
        case RsProp::FRAME:
            return { MOD_FRAME, SLOT_FRAME, VT_VECTOR4F, true, true, SUB_UPDATE_VECTOR4F };
        case RsProp::ALPHA:
            return { MOD_ALPHA, SLOT_ALPHA, VT_FLOAT, true, false, SUB_UPDATE_FLOAT };
        // SB-3 v2 shadow properties: all four are animatable on the wire -
        // the upstream client Setter defaults to RSAnimatableProperty
        // (rs_modifier_ng.h:113-124) and RSShadowModifier uses that default
        // (rs_shadow_modifier.cpp:22-70).
        case RsProp::SHADOW_COLOR:
            return { MOD_SHADOW, SLOT_SHADOW_COLOR, VT_RS_COLOR, true, false, SUB_UPDATE_COLOR };
        case RsProp::SHADOW_OFFSET_X:
            return { MOD_SHADOW, SLOT_SHADOW_OFFSET_X, VT_FLOAT, true, false, SUB_UPDATE_FLOAT };
        case RsProp::SHADOW_OFFSET_Y:
            return { MOD_SHADOW, SLOT_SHADOW_OFFSET_Y, VT_FLOAT, true, false, SUB_UPDATE_FLOAT };
        case RsProp::SHADOW_ELEVATION:
            return { MOD_SHADOW, SLOT_SHADOW_ELEVATION, VT_FLOAT, true, false, SUB_UPDATE_FLOAT };
        // DIM: single COLOR property on modifier BACKGROUND_COLOR (type 6).
        // Animatable like SHADOW_COLOR - the client Setter defaults to
        // RSAnimatableProperty (rs_modifier_ng.h:113) and Color has an
        // animatable variant.
        case RsProp::BACKGROUND_COLOR:
            return { MOD_BACKGROUND_COLOR, SLOT_BACKGROUND_COLOR, VT_RS_COLOR, true, false, SUB_UPDATE_COLOR };
        // P2.2: animatable float, the client RSBackgroundFilterModifier Setter
        // default (rs_background_filter_modifier.cpp SetBackgroundBlurRadius).
        case RsProp::BACKGROUND_BLUR_RADIUS:
            return { MOD_BACKGROUND_FILTER, SLOT_BACKGROUND_BLUR_RADIUS, VT_FLOAT, true, false, SUB_UPDATE_FLOAT };
        // B-4 Part 2: NOT animatable -- RSFrameClipModifier::SetFrameGravity uses
        // Setter<RSProperty, Gravity> (rs_frame_clip_modifier.cpp:31); no dedup
        // byte (only BOUNDS / FRAME override DeduplicationMarshalling).
        case RsProp::FRAME_GRAVITY:
            return { MOD_CLIP_TO_FRAME, SLOT_FRAME_GRAVITY, VT_GRAVITY, false, false, SUB_UPDATE_GRAVITY };
        case RsProp::VISIBLE:
        default:
            // VISIBLE is deliberately NOT animatable: rs_visibility_modifier.cpp:19-22
            // asks for RSProperty explicitly and bool has no animatable variant
            // (rs_property_def.in:54-69). Marking it animatable makes the server
            // miss its decode key (isAnimatable<<8 | type) and drop the command.
            return { MOD_VISIBILITY, SLOT_VISIBLE, VT_BOOL, false, false, SUB_UPDATE_BOOL };
    }
}

// The value carried by one property, in the shapes the wire knows.
struct PropValue {
    OHOS::Rosen::Vector4f v4;
    // RSColor: "Color" is only a global alias (rs_color.h:136), not a member
    // of OHOS::Rosen - use the real name.
    OHOS::Rosen::RSColor color;
    float f = 0.0f;
    bool b = false;
    // The upstream enum type itself, so the same RSMarshallingHelper overload as
    // RSRenderProperty<Gravity> is used (the POD template: 4 unpadded bytes).
    OHOS::Rosen::Gravity gravity = OHOS::Rosen::Gravity::DEFAULT;
};

bool MarshalValue(Parcel& parcel, uint8_t valueTag, const PropValue& val)
{
    switch (valueTag) {
        case VT_VECTOR4F:
            return RSMarshallingHelper::Marshalling(parcel, val.v4);
        case VT_RS_COLOR:
            // Color (RSColor, rs_color.h:136) is POD-shaped and goes through the
            // same WriteUnpadBuffer generic as upstream RSRenderProperty<Color>.
            return RSMarshallingHelper::Marshalling(parcel, val.color);
        case VT_FLOAT:
            return RSMarshallingHelper::Marshalling(parcel, val.f);
        case VT_BOOL:
            return RSMarshallingHelper::Marshalling(parcel, val.b);
        case VT_GRAVITY:
            return RSMarshallingHelper::Marshalling(parcel, val.gravity);
        default:
            return false;
    }
}

// 2026-11-05 (P1.2): rs_color.cpp is compiled into liboh_kit_rs (the 7.0.0.39
// default ctor initializes headroom_ through the non-inline Float32ToFloat16),
// so use the upstream factory instead of the former byte-wise fill.  The .39
// layout (4 x int16 channels | int8 colorSpace | uint8 placeholder | float16
// headroom, 12 bytes) is then filled by upstream code itself.
OHOS::Rosen::RSColor MakeColorFromArgb(uint32_t argb)
{
    return OHOS::Rosen::RSColor::FromArgbInt(argb);
}
// ---- command 1: RSAddModifierNG --------------------------------------------
//
// Wire shape (§2.8.1 C-5.3), all through the padding Marshalling:
//   u16 type | u16 subType | u64 nodeId
//   u16 modifierType | u64 modifierId | [bool dedup - BOUNDS/FRAME only]
//   u32 mapSize(WriteUint32, unpadded)
//   per entry (ascending slot order, mirroring upstream std::map):
//     u16 slot | u8 valueTag | bool isAnimatable | u64 propertyId | value
//     [u8 unit - animatable only]
struct AddEntry {
    uint16_t slot;
    uint8_t valueTag;
    bool animatable;
    uint64_t propertyId;
    PropValue value;
};

class RsAddModifierNgCmd : public RSCommand {
public:
    RsAddModifierNgCmd(NodeId nodeId, uint16_t modifierType, bool hasDedup, uint64_t modifierId,
        std::vector<AddEntry> entries)
        : nodeId_(nodeId), modifierType_(modifierType), hasDedup_(hasDedup),
          modifierId_(modifierId), entries_(std::move(entries))
    {}

    // Server-side execution never happens in this process.
    void Process(RSContext& /*context*/) override {}

    // MUST be overridden: the base class defaults to PERMISSION_SYSTEM
    // (rs_command.h:76-79) and the server drops system commands from an app.
    RSCommandPermissionType GetAccessPermission() const override
    {
        return RSCommandPermissionType::PERMISSION_APP;
    }

    uint16_t GetType() const override { return CMD_TYPE_RS_NODE; }
    uint16_t GetSubType() const override { return SUB_ADD_MODIFIER_NG; }
    // The permission gate extracts the pid from THIS id.
    NodeId GetNodeId() const override { return nodeId_; }

    bool Marshalling(Parcel& parcel) const override
    {
        uint16_t type = CMD_TYPE_RS_NODE;
        uint16_t subType = SUB_ADD_MODIFIER_NG;
        bool ok = RSMarshallingHelper::Marshalling(parcel, type) &&
                  RSMarshallingHelper::Marshalling(parcel, subType) &&
                  RSMarshallingHelper::Marshalling(parcel, nodeId_);
        // ---- RSRenderModifier::Marshalling (rs_render_modifier_ng.cpp:235-248)
        ok = ok && RSMarshallingHelper::Marshalling(parcel, modifierType_) &&
             RSMarshallingHelper::Marshalling(parcel, modifierId_);
        if (ok && hasDedup_) {
            // Only RSBoundsRenderModifier / RSFrameRenderModifier write this
            // (rs_bounds_render_modifier.cpp:35-38, rs_frame_render_modifier.cpp:25-28).
            bool enableDeduplication = false;
            ok = RSMarshallingHelper::Marshalling(parcel, enableDeduplication);
        }
        // ---- properties_ map. std::map size goes out as a plain
        // ---- WriteUint32 (rs_marshalling_helper.h:320-333), NOT padded.
        ok = ok && parcel.WriteUint32(static_cast<uint32_t>(entries_.size()));
        for (const auto& e : entries_) {
            if (!ok) {
                break;
            }
            ok = RSMarshallingHelper::Marshalling(parcel, e.slot) &&
                 // ---- RSRenderProperty::Marshalling (rs_render_property.h:369-381 /
                 // ---- :475-487 for the animatable variant)
                 RSMarshallingHelper::Marshalling(parcel, e.valueTag) &&
                 RSMarshallingHelper::Marshalling(parcel, e.animatable) &&
                 RSMarshallingHelper::Marshalling(parcel, e.propertyId) &&
                 MarshalValue(parcel, e.valueTag, e.value);
            if (ok && e.animatable) {
                uint8_t unit = UNIT_UNKNOWN;
                ok = RSMarshallingHelper::Marshalling(parcel, unit);
            }
        }
        if (!ok) {
            ROSEN_LOGE("oh-shim RsAddModifierNgCmd::Marshalling failed, node %{public}" PRIu64
                       " modifierType %{public}u", nodeId_, modifierType_);
        }
        return ok;
    }

private:
    NodeId nodeId_;
    uint16_t modifierType_;
    bool hasDedup_;
    uint64_t modifierId_;
    std::vector<AddEntry> entries_;
};

// ---- command 2: RSUpdatePropertyXxx ----------------------------------------
//
// Wire shape: u16 type | u16 subType | u64 nodeId | value | u64 propertyId
//             | u8 updateType   (rs_node_command.h:195-200, rs_property.cpp:446)
class RsUpdatePropertyCmd : public RSCommand {
public:
    RsUpdatePropertyCmd(NodeId nodeId, uint16_t subType, uint8_t valueTag, uint64_t propertyId,
        const PropValue& value)
        : nodeId_(nodeId), subType_(subType), valueTag_(valueTag), propertyId_(propertyId), value_(value)
    {}

    void Process(RSContext& /*context*/) override {}

    RSCommandPermissionType GetAccessPermission() const override
    {
        return RSCommandPermissionType::PERMISSION_APP;
    }

    uint16_t GetType() const override { return CMD_TYPE_RS_NODE; }
    uint16_t GetSubType() const override { return subType_; }
    NodeId GetNodeId() const override { return nodeId_; }

    bool Marshalling(Parcel& parcel) const override
    {
        uint16_t type = CMD_TYPE_RS_NODE;
        uint8_t updateType = UPDATE_TYPE_OVERWRITE;
        bool ok = RSMarshallingHelper::Marshalling(parcel, type) &&
                  RSMarshallingHelper::Marshalling(parcel, subType_) &&
                  RSMarshallingHelper::Marshalling(parcel, nodeId_) &&
                  MarshalValue(parcel, valueTag_, value_) &&
                  RSMarshallingHelper::Marshalling(parcel, propertyId_) &&
                  RSMarshallingHelper::Marshalling(parcel, updateType);
        if (!ok) {
            ROSEN_LOGE("oh-shim RsUpdatePropertyCmd::Marshalling failed, node %{public}" PRIu64
                       " subType 0x%{public}x", nodeId_, subType_);
        }
        return ok;
    }

private:
    NodeId nodeId_;
    uint16_t subType_;
    uint8_t valueTag_;
    uint64_t propertyId_;
    PropValue value_;
};

// ---- command 3: RSBaseNode{Destroy,AddChild,RemoveChild} -------------------
//
// 7.0.0.39 rs_base_node_command.h: RSBaseNodeCommandType BASE_NODE_DESTROY = 0,
// BASE_NODE_ADD_CHILD = 1, BASE_NODE_REMOVE_CHILD = 4; all PERMISSION_APP;
// params (NodeId) / (NodeId, NodeId, int32_t) / (NodeId, NodeId).
// Wire = RSCommandTemplate::Marshalling: u16 type | u16 subType | params..., each
// through the padding RSMarshallingHelper::Marshalling.
constexpr uint16_t CMD_TYPE_BASE_NODE = 0;            // RSCommandType::BASE_NODE, rs_command.h
constexpr uint16_t SUB_BASE_NODE_DESTROY = 0;
constexpr uint16_t SUB_BASE_NODE_ADD_CHILD = 1;
constexpr uint16_t SUB_BASE_NODE_REMOVE_CHILD = 4;

class RsBaseNodeCmd : public RSCommand {
public:
    RsBaseNodeCmd(uint16_t subType, NodeId node, NodeId child = 0, int32_t index = 0)
        : subType_(subType), node_(node), child_(child), index_(index)
    {}

    void Process(RSContext& /*context*/) override {}

    RSCommandPermissionType GetAccessPermission() const override
    {
        return RSCommandPermissionType::PERMISSION_APP;
    }

    uint16_t GetType() const override { return CMD_TYPE_BASE_NODE; }
    uint16_t GetSubType() const override { return subType_; }
    // First parameter, as RSCommandTemplate::GetNodeId.
    NodeId GetNodeId() const override { return node_; }
    // .39 RSCommand::GetTargetNodeId: the template returns the SECOND NodeId
    // (the child) for tree commands; DESTROY has none -> base behaviour.
    NodeId GetTargetNodeId() const override
    {
        return (subType_ == SUB_BASE_NODE_DESTROY) ? node_ : child_;
    }

    bool Marshalling(Parcel& parcel) const override
    {
        uint16_t type = CMD_TYPE_BASE_NODE;
        bool ok = RSMarshallingHelper::Marshalling(parcel, type) &&
                  RSMarshallingHelper::Marshalling(parcel, subType_) &&
                  RSMarshallingHelper::Marshalling(parcel, node_);
        if (ok && subType_ != SUB_BASE_NODE_DESTROY) {
            ok = RSMarshallingHelper::Marshalling(parcel, child_);
        }
        if (ok && subType_ == SUB_BASE_NODE_ADD_CHILD) {
            ok = RSMarshallingHelper::Marshalling(parcel, index_);
        }
        if (!ok) {
            ROSEN_LOGE("oh-shim RsBaseNodeCmd::Marshalling failed, subType %{public}u node %{public}" PRIu64,
                       subType_, node_);
        }
        return ok;
    }

private:
    uint16_t subType_;
    NodeId node_;
    NodeId child_;
    int32_t index_;
};

void SendBaseNodeCommand(std::unique_ptr<RSCommand> command, NodeId nodeId)
{
    auto* proxy = RSTransactionProxy::GetInstance();
    if (proxy == nullptr) {
        ROSEN_LOGE("oh-shim SendBaseNodeCommand: no RSTransactionProxy");
        return;
    }
    if (nodeId == 0) {
        ROSEN_LOGE("oh-shim SendBaseNodeCommand: node id 0 (the server's pid gate would drop it)");
        return;
    }
    // isRenderServiceCommand = true: the nodes live in the RenderService process.
    proxy->AddCommand(command, true, OHOS::Rosen::FollowType::NONE, nodeId);
}

// ---- command 4: RSRootNode{Create,AttachToUniSurfaceNode,SetEnableRender} ---
//
// 7.0.0.39 rs_root_node_command.h: RSRootNodeCommandType ROOT_NODE_CREATE = 0,
// ATTACH_TO_UNI_SURFACENODE = 2, SET_ENABLE_RENDER = 3; all PERMISSION_APP;
// params (NodeId, bool) / (NodeId, NodeId) / (NodeId, bool).
constexpr uint16_t CMD_TYPE_ROOT_NODE = 5;            // RSCommandType::ROOT_NODE, rs_command.h
constexpr uint16_t SUB_ROOT_NODE_CREATE = 0;
constexpr uint16_t SUB_ROOT_NODE_ATTACH_TO_UNI_SURFACE = 2;
constexpr uint16_t SUB_ROOT_NODE_SET_ENABLE_RENDER = 3;

class RsRootNodeCmd : public RSCommand {
public:
    RsRootNodeCmd(uint16_t subType, NodeId root, NodeId surface, bool flag)
        : subType_(subType), root_(root), surface_(surface), flag_(flag)
    {}

    void Process(RSContext& /*context*/) override {}

    RSCommandPermissionType GetAccessPermission() const override
    {
        return RSCommandPermissionType::PERMISSION_APP;
    }

    uint16_t GetType() const override { return CMD_TYPE_ROOT_NODE; }
    uint16_t GetSubType() const override { return subType_; }
    NodeId GetNodeId() const override { return root_; }
    // As RsBaseNodeCmd: the template reports the second NodeId parameter when
    // there is one (the attach target), otherwise the first.
    NodeId GetTargetNodeId() const override
    {
        return (subType_ == SUB_ROOT_NODE_ATTACH_TO_UNI_SURFACE) ? surface_ : root_;
    }

    bool Marshalling(Parcel& parcel) const override
    {
        uint16_t type = CMD_TYPE_ROOT_NODE;
        bool ok = RSMarshallingHelper::Marshalling(parcel, type) &&
                  RSMarshallingHelper::Marshalling(parcel, subType_) &&
                  RSMarshallingHelper::Marshalling(parcel, root_);
        if (ok) {
            if (subType_ == SUB_ROOT_NODE_ATTACH_TO_UNI_SURFACE) {
                ok = RSMarshallingHelper::Marshalling(parcel, surface_);
            } else {
                ok = RSMarshallingHelper::Marshalling(parcel, flag_);
            }
        }
        if (!ok) {
            ROSEN_LOGE("oh-shim RsRootNodeCmd::Marshalling failed, subType %{public}u root %{public}" PRIu64,
                       subType_, root_);
        }
        return ok;
    }

private:
    uint16_t subType_;
    NodeId root_;
    NodeId surface_;
    bool flag_;
};
// ---- command 5: RSCanvasNodeCreate (P2.2) ----------------------------------
//
// 7.0.0.39 rs_canvas_node_command.h: CANVAS_NODE_CREATE = 0, PERMISSION_APP,
// params (NodeId id, bool isTextureExportNode); wire as RSCommandTemplate:
// u16 type | u16 subType | id | bool.
constexpr uint16_t CMD_TYPE_CANVAS_NODE = 2;          // RSCommandType::CANVAS_NODE, rs_command.h
constexpr uint16_t SUB_CANVAS_NODE_CREATE = 0;

class RsCanvasNodeCreateCmd : public RSCommand {
public:
    explicit RsCanvasNodeCreateCmd(NodeId node) : node_(node) {}

    void Process(RSContext& /*context*/) override {}

    RSCommandPermissionType GetAccessPermission() const override
    {
        return RSCommandPermissionType::PERMISSION_APP;
    }

    uint16_t GetType() const override { return CMD_TYPE_CANVAS_NODE; }
    uint16_t GetSubType() const override { return SUB_CANVAS_NODE_CREATE; }
    NodeId GetNodeId() const override { return node_; }

    bool Marshalling(Parcel& parcel) const override
    {
        uint16_t type = CMD_TYPE_CANVAS_NODE;
        uint16_t subType = SUB_CANVAS_NODE_CREATE;
        bool isTextureExportNode = false;
        bool ok = RSMarshallingHelper::Marshalling(parcel, type) &&
                  RSMarshallingHelper::Marshalling(parcel, subType) &&
                  RSMarshallingHelper::Marshalling(parcel, node_) &&
                  RSMarshallingHelper::Marshalling(parcel, isTextureExportNode);
        if (!ok) {
            ROSEN_LOGE("oh-shim RsCanvasNodeCreateCmd::Marshalling failed, node %{public}" PRIu64, node_);
        }
        return ok;
    }

private:
    NodeId node_;
};

// ---- per-node bookkeeping ---------------------------------------------------
//
// The server registers a property only when it sees RSAddModifierNG; an update
// for an unregistered property is dropped in silence (rs_node_command.h:136-138).
// So the first Set for a (node, property) must carry the modifier, and every
// later one must carry the property id chosen back then.
struct AttachedProp {
    uint64_t propertyId;
};

std::mutex g_mutex;
std::map<std::pair<NodeId, RsProp>, AttachedProp> g_attached;

void SendProperty(NodeId nodeId, RsProp prop, const PropValue& value)
{
    auto* proxy = RSTransactionProxy::GetInstance();
    if (proxy == nullptr) {
        ROSEN_LOGE("oh-shim SendProperty: no RSTransactionProxy");
        return;
    }
    if (nodeId == 0) {
        ROSEN_LOGE("oh-shim SendProperty: node id 0 (the server's pid gate would drop it)");
        return;
    }

    const PropDesc desc = DescOf(prop);
    std::unique_ptr<RSCommand> command;
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        auto key = std::make_pair(nodeId, prop);
        auto it = g_attached.find(key);
        if (it == g_attached.end()) {
            const uint64_t propertyId = GeneratePropertyId();
            const uint64_t modifierId = GenerateModifierId();
            g_attached.emplace(key, AttachedProp { propertyId });
            std::vector<AddEntry> entries;
            entries.push_back(AddEntry { desc.slot, desc.valueTag, desc.animatable, propertyId, value });
            command = std::make_unique<RsAddModifierNgCmd>(
                nodeId, desc.modifierType, desc.hasDedup, modifierId, std::move(entries));
        } else {
            command = std::make_unique<RsUpdatePropertyCmd>(
                nodeId, desc.updateSubType, desc.valueTag, it->second.propertyId, value);
        }
    }
    // isRenderServiceCommand = true: these nodes live in the RenderService
    // process (there is no in-process render thread here).
    proxy->AddCommand(command, true, OHOS::Rosen::FollowType::NONE, nodeId);
}

} // namespace

// ---- id generators (formula from rs_property.cpp:41-53 / rs_modifier_ng.cpp:195-206)

uint64_t GeneratePropertyId()
{
    static pid_t pid = OHOS::GetRealPid();
    static std::atomic<uint32_t> currentId { 1 };
    uint32_t id = currentId.fetch_add(1, std::memory_order_relaxed);
    if (id == UINT32_MAX) {
        ROSEN_LOGE("oh-shim property id overflow");
    }
    return (static_cast<uint64_t>(pid) << PID_SHIFT) | id;
}

uint64_t GenerateModifierId()
{
    static pid_t pid = OHOS::GetRealPid();
    static std::atomic<uint32_t> currentId { 1 };
    uint32_t id = currentId.fetch_add(1, std::memory_order_relaxed);
    if (id == UINT32_MAX) {
        ROSEN_LOGE("oh-shim modifier id overflow");
    }
    return (static_cast<uint64_t>(pid) << PID_SHIFT) | id;
}

// RSNode::GenerateId reproduced (7.0.0.39 rs_node.cpp:3987-4000): the counter
// starts at 1; the server permission gate checks ExtractPid(nodeId) == caller pid.
uint64_t GenerateNodeId()
{
    static pid_t pid = OHOS::GetRealPid();
    static std::atomic<uint32_t> currentId { 1 };
    uint32_t id = currentId.fetch_add(1, std::memory_order_relaxed);
    if (id == UINT32_MAX) {
        ROSEN_LOGE("oh-shim node id overflow");
    }
    return (static_cast<uint64_t>(pid) << PID_SHIFT) | id;
}

// ---- use face ---------------------------------------------------------------

void OhRsSetBounds(NodeId nodeId, float x, float y, float w, float h)
{
    PropValue v;
    v.v4 = OHOS::Rosen::Vector4f(x, y, w, h);
    SendProperty(nodeId, RsProp::BOUNDS, v);
}

void OhRsSetFrame(NodeId nodeId, float x, float y, float w, float h)
{
    PropValue v;
    v.v4 = OHOS::Rosen::Vector4f(x, y, w, h);
    SendProperty(nodeId, RsProp::FRAME, v);
}


void OhRsSetAlpha(NodeId nodeId, float alpha)
{
    PropValue v;
    v.f = alpha;
    SendProperty(nodeId, RsProp::ALPHA, v);
}

void OhRsSetVisible(NodeId nodeId, bool visible)
{
    PropValue v;
    v.b = visible;
    SendProperty(nodeId, RsProp::VISIBLE, v);
}

void OhRsSetBackgroundColor(NodeId nodeId, uint32_t argb)
{
    PropValue v;
    v.color = MakeColorFromArgb(argb);
    SendProperty(nodeId, RsProp::BACKGROUND_COLOR, v);
}

void OhRsSetBackgroundBlurRadius(NodeId nodeId, float radius)
{
    PropValue v;
    v.f = radius;
    SendProperty(nodeId, RsProp::BACKGROUND_BLUR_RADIUS, v);
}

void OhRsSetFrameGravity(NodeId nodeId, int32_t gravity)
{
    PropValue v;
    v.gravity = static_cast<OHOS::Rosen::Gravity>(gravity);
    SendProperty(nodeId, RsProp::FRAME_GRAVITY, v);
}

void OhRsSetShadow(NodeId nodeId, float elevationPx, uint32_t argb,
                   float offsetX, float offsetY)
{
    auto* proxy = RSTransactionProxy::GetInstance();
    if (proxy == nullptr) {
        ROSEN_LOGE("oh-shim OhRsSetShadow: no RSTransactionProxy");
        return;
    }
    if (nodeId == 0) {
        ROSEN_LOGE("oh-shim OhRsSetShadow: node id 0 (the server's pid gate would drop it)");
        return;
    }

    PropValue colorVal;
    colorVal.color = MakeColorFromArgb(argb);
    PropValue offXVal;
    offXVal.f = offsetX;
    PropValue offYVal;
    offYVal.f = offsetY;
    PropValue elevVal;
    elevVal.f = elevationPx;

    // Ascending slot order (58, 59, 60, 62) to mirror the upstream
    // std::map<RSPropertyType, ...> marshalling of one SHADOW modifier.
    const std::pair<RsProp, const PropValue*> parts[] = {
        { RsProp::SHADOW_COLOR, &colorVal },
        { RsProp::SHADOW_OFFSET_X, &offXVal },
        { RsProp::SHADOW_OFFSET_Y, &offYVal },
        { RsProp::SHADOW_ELEVATION, &elevVal },
    };

    std::vector<std::unique_ptr<RSCommand>> commands;
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        const bool attached =
            g_attached.find(std::make_pair(nodeId, RsProp::SHADOW_ELEVATION)) != g_attached.end();
        if (!attached) {
            // First shadow for this node: ONE SHADOW modifier carrying all four
            // properties (upstream shape: one RSShadowModifier, multi-entry map).
            const uint64_t modifierId = GenerateModifierId();
            std::vector<AddEntry> entries;
            for (const auto& part : parts) {
                const PropDesc desc = DescOf(part.first);
                const uint64_t propertyId = GeneratePropertyId();
                g_attached.emplace(std::make_pair(nodeId, part.first), AttachedProp { propertyId });
                entries.push_back(AddEntry {
                    desc.slot, desc.valueTag, desc.animatable, propertyId, *part.second });
            }
            commands.push_back(std::make_unique<RsAddModifierNgCmd>(
                nodeId, MOD_SHADOW, false /*hasDedup*/, modifierId, std::move(entries)));
        } else {
            for (const auto& part : parts) {
                const PropDesc desc = DescOf(part.first);
                auto it = g_attached.find(std::make_pair(nodeId, part.first));
                if (it == g_attached.end()) {
                    continue;
                }
                commands.push_back(std::make_unique<RsUpdatePropertyCmd>(
                    nodeId, desc.updateSubType, desc.valueTag, it->second.propertyId, *part.second));
            }
        }
    }
    for (auto& command : commands) {
        proxy->AddCommand(command, true, OHOS::Rosen::FollowType::NONE, nodeId);
    }
}

void OhRsFlush()
{
    auto* proxy = RSTransactionProxy::GetInstance();
    if (proxy == nullptr) {
        ROSEN_LOGE("oh-shim OhRsFlush: no RSTransactionProxy");
        return;
    }
    proxy->FlushImplicitTransaction();
}

void OhRsForgetNode(NodeId nodeId)
{
    std::lock_guard<std::mutex> lock(g_mutex);
    for (auto it = g_attached.begin(); it != g_attached.end();) {
        it = (it->first.first == nodeId) ? g_attached.erase(it) : std::next(it);
    }
}

void OhRsAddChild(NodeId parent, NodeId child, int32_t index)
{
    if (child == 0) {
        ROSEN_LOGE("oh-shim OhRsAddChild: child id 0");
        return;
    }
    SendBaseNodeCommand(std::make_unique<RsBaseNodeCmd>(SUB_BASE_NODE_ADD_CHILD, parent, child, index), parent);
}

void OhRsRemoveChild(NodeId parent, NodeId child)
{
    if (child == 0) {
        ROSEN_LOGE("oh-shim OhRsRemoveChild: child id 0");
        return;
    }
    SendBaseNodeCommand(std::make_unique<RsBaseNodeCmd>(SUB_BASE_NODE_REMOVE_CHILD, parent, child), parent);
}

void OhRsDestroyNode(NodeId node)
{
    SendBaseNodeCommand(std::make_unique<RsBaseNodeCmd>(SUB_BASE_NODE_DESTROY, node), node);
    OhRsForgetNode(node);
}

void OhRsCreateRootNode(NodeId root)
{
    // isTextureExportNode = false, as ArkUI's window root (rosen_render_context.cpp).
    SendBaseNodeCommand(std::make_unique<RsRootNodeCmd>(SUB_ROOT_NODE_CREATE, root, 0, false), root);
}

void OhRsAttachRootToSurface(NodeId root, NodeId surfaceNode)
{
    if (surfaceNode == 0) {
        ROSEN_LOGE("oh-shim OhRsAttachRootToSurface: surface node id 0");
        return;
    }
    SendBaseNodeCommand(
        std::make_unique<RsRootNodeCmd>(SUB_ROOT_NODE_ATTACH_TO_UNI_SURFACE, root, surfaceNode, false), root);
}

void OhRsSetRootEnableRender(NodeId root, bool enable)
{
    SendBaseNodeCommand(std::make_unique<RsRootNodeCmd>(SUB_ROOT_NODE_SET_ENABLE_RENDER, root, 0, enable), root);
}

void OhRsCreateCanvasNode(NodeId node)
{
    SendBaseNodeCommand(std::make_unique<RsCanvasNodeCreateCmd>(node), node);
}
} // namespace oh_shim
