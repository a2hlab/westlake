/*
 * oh_camera_client.h
 *
 * Native client for OH camera_service (SA 3008), stage C-1: camera enumeration
 * and per-camera ability.  The Java side (adapter.camera.CameraServiceAdapter)
 * is the Android ICameraService face; this file is the OH side of the same
 * call.
 *
 * Only the pieces stage C-1 needs are here.  Device open, capture session and
 * the stream operators (with their reverse callback stubs) arrive with C-2/C-3
 * in oh_camera_session.cpp, sharing this file's service handle.
 *
 * Design: doc/design/core-service/camera_adapter_design.html §6.1 / §6.2.
 */

#ifndef OH_CAMERA_CLIENT_H
#define OH_CAMERA_CLIENT_H

#include <jni.h>

namespace oh_adapter {

/**
 * Register the camera natives on adapter.camera.CameraServiceAdapter.
 * Called from the bridge's JNI registration table (core/jni/adapter_bridge.cpp).
 */
int RegisterCameraNatives(JNIEnv* env);

}  // namespace oh_adapter

#endif  // OH_CAMERA_CLIENT_H
