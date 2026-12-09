/*
 * oh_surface_texture.h — the adapter's SurfaceTexture: android.graphics.SurfaceTexture
 * backed by OH_NativeImage instead of libgui BufferQueue + GLConsumer.
 *
 * Why: AOSP's SurfaceTexture is an in-process buffer consumer that turns queued
 * gralloc buffers into a GL_TEXTURE_EXTERNAL_OES texture (AHardwareBuffer ->
 * EGLImage).  This process has no gralloc; the first dequeue is a
 * LOG_ALWAYS_FATAL in GraphicBufferMapper (media_playback_adapter_design 2.2).
 * OH's OH_NativeImage is the same object: a ConsumerSurface over an in-process
 * BufferQueue whose latest buffer is bound to a caller-owned GL texture through
 * EGL_NATIVE_BUFFER_OHOS (poc/poc9_native_image, 2026-09-16).
 *
 * The C face below is what the AOSP-side patches call (through dlsym on
 * liboh_adapter_bridge.so, same as android_view_Surface.cpp.patch):
 *   - android_graphics_SurfaceTexture.cpp   (all natives)
 *   - android_view_Surface.cpp / android_view_TextureView.cpp / EGL14 / EGLImpl
 *     (producer window for the SurfaceTexture)
 *   - hwui DeferredLayerUpdater / android_graphics_TextureLayer.cpp
 *     (RenderThread consumer path)
 *
 * Design: doc/design/core-service/surface_texture_adapter_design.html ch5 / ch6.
 */

#ifndef OH_SURFACE_TEXTURE_H
#define OH_SURFACE_TEXTURE_H

#include <stdint.h>
#include <jni.h>

struct ANativeWindow;

#ifdef __cplusplus
extern "C" {
#endif

// Opaque handle.  Reference counted: oh_st_create returns it with one reference
// (owned by the Java object; SurfaceTexture.nativeFinalize drops it).  Any other
// holder (hwui's DeferredLayerUpdater) takes its own with oh_st_ref.
struct OhSurfaceTexture;

// Create over OH_NativeImage.  texName is bound now unless detached (then
// oh_st_attach later, from the thread holding the GL context).  weakThiz is the
// WeakReference<SurfaceTexture> the frame listener posts back through
// SurfaceTexture.postEventFromNative(clazz).  Returns nullptr on failure.
struct OhSurfaceTexture* oh_st_create(JNIEnv* env, int detached, uint32_t texName,
                                      int singleBufferMode, jobject weakThiz, jclass clazz);

// 1 if `p` is an OhSurfaceTexture built here (magic check), else 0.
int oh_st_is_ours(const void* p);

void oh_st_ref(struct OhSurfaceTexture* st);
void oh_st_unref(struct OhSurfaceTexture* st);

// The producer window: an AOSP-ABI ANativeWindow (oh_anw_wrap over
// OH_NativeImage_AcquireNativeWindow).  Owned by the SurfaceTexture; callers
// that keep it take a reference through window->common.incRef.
struct ANativeWindow* oh_st_window(struct OhSurfaceTexture* st);
// 1 if `anw` is the producer window of a live OhSurfaceTexture.  Used by
// oh_anw_release so Surface.release() drops a real reference on these windows.
int oh_st_owns_window(const struct ANativeWindow* anw);

// GL-context bound operations (caller's thread must hold the EGL context).
int oh_st_attach(struct OhSurfaceTexture* st, uint32_t texName);
int oh_st_detach(struct OhSurfaceTexture* st);
// 0 on success.  "No new frame" is success (AOSP updateTexImage keeps the
// previous frame); the texture keeps its last binding.
int oh_st_update_tex_image(struct OhSurfaceTexture* st);
int oh_st_release_tex_image(struct OhSurfaceTexture* st);
// Column-major 4x4 texture-coordinate matrix (OH_NativeImage_GetTransformMatrixV2).
void oh_st_get_transform_matrix(struct OhSurfaceTexture* st, float mtx[16]);
int64_t oh_st_get_timestamp(struct OhSurfaceTexture* st);
// android_dataspace value for the current buffer (HAL_DATASPACE_UNKNOWN when
// OH reports a color space the table does not cover).
int32_t oh_st_get_dataspace(struct OhSurfaceTexture* st);

void oh_st_set_default_buffer_size(struct OhSurfaceTexture* st, int32_t w, int32_t h);

// SurfaceTexture.release(): unset the frame listener, drop the buffer cache and
// the GL binding; the object stays allocated until the last oh_st_unref.
void oh_st_release(struct OhSurfaceTexture* st);
int oh_st_is_released(struct OhSurfaceTexture* st);

// hwui took the consumer over (AOSP takeConsumerOwnership): Java
// updateTexImage must fail with IllegalStateException until cleared.
void oh_st_set_hwui_owned(struct OhSurfaceTexture* st, int owned);
int oh_st_is_hwui_owned(struct OhSurfaceTexture* st);

// Producer-window facts hwui needs to size and orient the layer image:
// buffer geometry the producer configured (0,0 if it never did) and the
// AOSP NATIVE_WINDOW_TRANSFORM_* flags derived from the OH transform type.
void oh_st_get_buffer_geometry(struct OhSurfaceTexture* st, int32_t* w, int32_t* h);
uint32_t oh_st_get_window_transform(struct OhSurfaceTexture* st);

#ifdef __cplusplus
}  // extern "C"
#endif

#endif  // OH_SURFACE_TEXTURE_H
