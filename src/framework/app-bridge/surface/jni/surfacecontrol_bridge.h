/*
 * surfacecontrol_bridge.h — AOSP SurfaceControl JNI -> OH RenderService bridge.
 *
 * Design: mechanism in doc/design/core-service/aosp_jni_bridge_to_oh_design_v2.html;
 *          mapping  in doc/design/core-service/graphics_rendering_design_v2.html ch.8.
 *
 * WHY THIS EXISTS: direction 2 links the REAL AOSP libandroid_runtime.so, whose
 * android_view_SurfaceControl JNI talks to SurfaceComposerClient -> binder ->
 * SurfaceFlinger.  There is no SurfaceFlinger on OpenHarmony.  Upstream will
 * never provide this adaptation (AOSP does not know OH exists), so it can never
 * be "superseded by a newer libandroid_runtime".
 *
 * MECHANISM: JNI re-registration override (design ch.1.1 last-wins).  The real
 * libandroid_runtime registers its natives during AndroidRuntime::startReg;
 * we register the same names LATER, and the last RegisterNatives wins.  The
 * real library needs no patch and no rebuild.
 */
#ifndef OH_APP_BRIDGE_SURFACECONTROL_BRIDGE_H
#define OH_APP_BRIDGE_SURFACECONTROL_BRIDGE_H

#include <jni.h>

namespace oh_adapter {

/**
 * Override the SurfaceControl natives we adapt.  Call AFTER the real
 * libandroid_runtime has registered its own (see design ch.1.4 for the ordering
 * argument and the measurement that must confirm it).
 *
 * Returns the number of methods successfully overridden, or -1 if the class
 * itself could not be found.
 */
int register_SurfaceControlBridge(JNIEnv* env);

} // namespace oh_adapter

#endif // OH_APP_BRIDGE_SURFACECONTROL_BRIDGE_H
