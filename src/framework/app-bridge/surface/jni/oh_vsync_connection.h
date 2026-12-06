/*
 * oh_vsync_connection.h
 *
 * One RenderService vsync connection (raw CREATE_VSYNC_CONNECTION wire call,
 * liboh_kit_rs patch 0021) behind an IVSyncConnection.  Shared by the two
 * frame clocks of the process:
 *   - display_event_receiver_bridge.cpp: Java android.view.DisplayEventReceiver
 *   - oh_ndk_vsync_source.cpp: libgui DisplayEventReceiver, i.e. the NDK
 *     AChoreographer (C2, native-crash CLUSTERS.md)
 */
#ifndef OH_VSYNC_CONNECTION_H
#define OH_VSYNC_CONNECTION_H

#include "vsync_receiver.h"

namespace oh_adapter {

// nullptr on any failure, already logged with `name`.
OHOS::sptr<OHOS::Rosen::IVSyncConnection> OhCreateVsyncConnection(const char* name);

}  // namespace oh_adapter

#endif  // OH_VSYNC_CONNECTION_H
