/*
 * oh_display_event_source.h -- adapter event source for libgui's DisplayEventReceiver.
 *
 * Compiled INTO libgui (A2C_COPIES to frameworks/native/libs/gui/, listed in
 * libgui-sources by Android.bp.patch); called only from the
 * DisplayEventReceiver.cpp.patch hunks.  See oh_display_event_source.cpp.
 *
 * Keyed by the receiver object, so DisplayEventReceiver keeps its upstream
 * layout: it is embedded in DisplayEventDispatcher / Choreographer, and other
 * libraries (libandroid_runtime's NativeDisplayEventReceiver) are compiled
 * against that size.
 */
#pragma once

#include <memory>

#include <gui/DisplayEventReceiver.h>
#include <private/gui/BitTube.h>
#include <utils/Errors.h>

namespace android::oh_display_event_source {

// When liboh_adapter_bridge.so is loaded in this process: attach an adapter
// frame clock to `owner`, store a fresh BitTube in *outTube and return true.
// Otherwise return false and leave the upstream (SurfaceFlinger) path alone.
bool attach(const DisplayEventReceiver* owner, std::unique_ptr<gui::BitTube>* outTube);

bool attached(const DisplayEventReceiver* owner);
status_t requestNextVsync(const DisplayEventReceiver* owner);
status_t setVsyncRate(const DisplayEventReceiver* owner, uint32_t count);
status_t getLatestVsyncEventData(const DisplayEventReceiver* owner,
                                 gui::ParcelableVsyncEventData* out);

// After it returns, nothing is written into the owner's BitTube any more.
void detach(const DisplayEventReceiver* owner);

}  // namespace android::oh_display_event_source
