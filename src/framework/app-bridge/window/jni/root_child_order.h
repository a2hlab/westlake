/*
 * Root-node child order of one main session (B-4 Phase 1, PHASE1-DESIGN.md Part 1).
 *
 * The session's RSRootNode holds, bottom -> top, one group per window in window
 * z order (the root window and its task windows), each group being
 *   1. the ROOT dim blur node, if the dim sits below this window (P2.2, AOSP
 *      Dimmer.adjustPosition: relative layer -1 of the window layer; a
 *      SurfaceView's layers are children of the window layer, so they are
 *      above the dim);
 *   2. the window's layer surfaces with subLayer < 0, by (subLayer, seq);
 *   3. the window's hwui node;
 *   4. its layer surfaces with subLayer >= 0, by (subLayer, seq).
 * Every insert or reorder under the root takes its index from this one model
 * instead of counting children by hand.  Plain data, no OH types: the host test
 * (tool/tests/host_layer_surface_test.py) compiles it as is.
 */
#ifndef OH_ADAPTER_ROOT_CHILD_ORDER_H
#define OH_ADAPTER_ROOT_CHILD_ORDER_H

#include <algorithm>
#include <cstdint>
#include <utility>
#include <vector>

namespace oh_adapter {

struct RootOrderInput {
    struct Window {
        int32_t windowId;
        uint64_t node;          // the window's hwui node; 0 = none yet (skipped)
    };
    struct Layer {
        int32_t owner;          // owning window id
        int32_t subLayer;       // < 0 below the owner's hwui node, >= 0 above it
        uint64_t seq;           // creation order: tie-break within one owner and sub layer
        uint64_t node;
    };
    std::vector<Window> windows;    // bottom -> top
    std::vector<Layer> layers;
    uint64_t dimNode = 0;           // the ROOT dim blur node; 0 = none
    int32_t dimBelowWindow = 0;     // the window it sits right below
};

// Bottom -> top.  A dim or a layer whose window is not in the list goes to the
// top, so that a node RS still holds is never left out of the count (the client
// retargets the dim before its window goes, so this is a fallback only).
inline std::vector<uint64_t> BuildRootOrder(const RootOrderInput& in)
{
    std::vector<RootOrderInput::Layer> layers(in.layers);
    std::stable_sort(layers.begin(), layers.end(),
                     [](const RootOrderInput::Layer& a, const RootOrderInput::Layer& b) {
                         return a.subLayer != b.subLayer ? a.subLayer < b.subLayer : a.seq < b.seq;
                     });
    bool dimPlaced = (in.dimNode == 0);
    std::vector<uint64_t> order;
    std::vector<bool> used(layers.size(), false);
    for (const RootOrderInput::Window& w : in.windows) {
        if (!dimPlaced && w.windowId == in.dimBelowWindow) {
            order.push_back(in.dimNode);
            dimPlaced = true;
        }
        for (size_t i = 0; i < layers.size(); ++i) {
            if (layers[i].owner == w.windowId && layers[i].subLayer < 0) {
                order.push_back(layers[i].node);
                used[i] = true;
            }
        }
        if (w.node != 0) {
            order.push_back(w.node);
        }
        for (size_t i = 0; i < layers.size(); ++i) {
            if (layers[i].owner == w.windowId && layers[i].subLayer >= 0) {
                order.push_back(layers[i].node);
                used[i] = true;
            }
        }
    }
    if (!dimPlaced) {
        order.push_back(in.dimNode);
    }
    for (size_t i = 0; i < layers.size(); ++i) {
        if (!used[i]) {
            order.push_back(layers[i].node);
        }
    }
    return order;
}

inline int32_t RootOrderIndex(const std::vector<uint64_t>& order, uint64_t node)
{
    for (size_t i = 0; i < order.size(); ++i) {
        if (order[i] == node) {
            return static_cast<int32_t>(i);
        }
    }
    return -1;
}

// RS AddChild / RemoveChild steps that put `nodes` at their places in `order`,
// every other node of `order` being under the root in model order already.
// removeFirst: the nodes are under the root now (a reorder) and are taken out
// first; otherwise they are new.  The adds go bottom -> top, so each index
// counts only nodes that are present when it is applied.  A node that is not
// in `order` is skipped.
struct RootOrderStep {
    bool add;
    uint64_t node;
    int32_t index;      // add only
};

inline std::vector<RootOrderStep> PlaceInRootOrder(const std::vector<uint64_t>& order,
                                                   const std::vector<uint64_t>& nodes, bool removeFirst)
{
    std::vector<std::pair<int32_t, uint64_t>> placed;
    for (uint64_t n : nodes) {
        const int32_t idx = RootOrderIndex(order, n);
        if (n != 0 && idx >= 0) {
            placed.emplace_back(idx, n);
        }
    }
    std::sort(placed.begin(), placed.end());
    std::vector<RootOrderStep> steps;
    if (removeFirst) {
        for (const auto& p : placed) {
            steps.push_back({false, p.second, 0});
        }
    }
    for (const auto& p : placed) {
        steps.push_back({true, p.second, p.first});
    }
    return steps;
}

}  // namespace oh_adapter

#endif  // OH_ADAPTER_ROOT_CHILD_ORDER_H
