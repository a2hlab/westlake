/*
 * oh_camera_session.h
 *
 * Stage C-2a: the OH side of one opened camera — device, capture session,
 * preview stream, and the three reverse callback stubs.
 *
 * Serves adapter.camera.CameraDeviceUserAdapter, which is the Android
 * ICameraDeviceUser face.  The split is deliberate: Android's session state
 * machine (configure / submit / idle) lives in Java where CameraDeviceImpl's
 * contract is, and this file owns the OH objects and their lifetime.
 *
 * Design: doc/design/core-service/camera_adapter_design.html §5.3 / §6.2 / §6.4.
 */

#ifndef OH_CAMERA_SESSION_H
#define OH_CAMERA_SESSION_H

#include <jni.h>

namespace oh_adapter {

/** Register the natives of adapter.camera.CameraDeviceUserAdapter. */
int RegisterCameraDeviceNatives(JNIEnv* env);

}  // namespace oh_adapter

#endif  // OH_CAMERA_SESSION_H
