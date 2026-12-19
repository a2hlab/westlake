/*
 * oh_surface_texture.cpp — android.graphics.SurfaceTexture over OH_NativeImage.
 *
 * See oh_surface_texture.h for the contract and the design reference.  The
 * object keeps the AOSP shape the JNI patches expect (one native handle in
 * mSurfaceTexture, a producer window in mProducer, a frame listener that posts
 * SurfaceTexture.postEventFromNative) and maps every operation onto the OH
 * NativeImage C API; the GL texture binding itself lives inside OH's
 * SurfaceImage (glEGLImageTargetTexture2DOES on the caller's texture).
 *
 * Threading follows AOSP: attach / detach / updateTexImage on the thread that
 * owns the GL context; the frame listener fires on the producer's flushing
 * thread and only posts to Java.  OH_NativeImage is not thread-safe across
 * these, and neither was GLConsumer -- the Java class serializes them.
 */

#include "oh_surface_texture.h"

#include <atomic>
#include <mutex>
#include <unordered_set>

#include <native_image.h>   // OH_NativeImage_* (oh-kit native_image staging)

#define LOG_TAG "OH_SurfaceTexture"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// AOSP ANativeWindow layout: only the refcount slots are touched here.  The
// real header is on the bridge include path (compile_oh_bridge.sh, nativewindow).
#include <system/window.h>

extern "C" {
// OH producer-window operations (external_window.h spelling; declared by hand
// like oh_anativewindow_bridge.cpp does, to keep this TU off the OH header web).
int32_t OH_NativeWindow_NativeWindowHandleOpt(OHNativeWindow* window, int code, ...);
int32_t OH_NativeWindow_NativeObjectReference(void* obj);
int32_t OH_NativeWindow_NativeObjectUnreference(void* obj);
// oh_anativewindow_bridge.cpp.  Its header forward-declares `struct
// OHNativeWindow`, which collides with native_image.h's typedef, so the two
// entry points are declared here with the typedef spelling (C linkage, same ABI).
struct ANativeWindow* oh_anw_wrap(OHNativeWindow* oh);
int32_t oh_anw_strong_count(struct ANativeWindow* aosp);
}

namespace {

constexpr uint32_t kMagic = 0x4F485354u;         // 'OHST'
constexpr uint32_t kTextureExternalOes = 0x8D65u; // GL_TEXTURE_EXTERNAL_OES

// OH NativeWindowOperation codes used here (external_window.h enum order).
constexpr int kOpSetBufferGeometry = 0;   // SET_BUFFER_GEOMETRY: [in] int32_t width, [in] int32_t height
constexpr int kOpGetBufferGeometry = 1;   // GET_BUFFER_GEOMETRY: [out] int32_t *height, [out] int32_t *width
constexpr int kOpSetTimeout = 10;         // SET_TIMEOUT: [in] int32_t timeoutMs
constexpr int kOpGetTransform = 15;

// OH graphic_common_c.h codes the JNI contract needs by value.
constexpr int32_t kSurfaceErrorOk = 0;
constexpr int32_t kSurfaceErrorNoBuffer = 40601000;      // GSERROR_NO_BUFFER
constexpr int32_t kSurfaceErrorEglState = 60001000;      // GSERROR_EGL_STATE_UNKOWN

// OH GraphicTransformType (surface_type.h) -> AOSP NATIVE_WINDOW_TRANSFORM_* bits.
constexpr uint32_t kFlipH = 0x01, kFlipV = 0x02, kRot90 = 0x04;
constexpr uint32_t kOhToAospTransform[] = {
    0,                       // GRAPHIC_ROTATE_NONE
    kRot90,                  // GRAPHIC_ROTATE_90
    kFlipH | kFlipV,         // GRAPHIC_ROTATE_180
    kFlipH | kFlipV | kRot90,// GRAPHIC_ROTATE_270
    kFlipH,                  // GRAPHIC_FLIP_H
    kFlipV,                  // GRAPHIC_FLIP_V
    kFlipH | kRot90,         // GRAPHIC_FLIP_H_ROT90
    kFlipV | kRot90,         // GRAPHIC_FLIP_V_ROT90
    kFlipV,                  // GRAPHIC_FLIP_H_ROT180 (== flip V)
    kFlipH,                  // GRAPHIC_FLIP_V_ROT180 (== flip H)
    kFlipV | kRot90,         // GRAPHIC_FLIP_H_ROT270
    kFlipH | kRot90,         // GRAPHIC_FLIP_V_ROT270
};

// android_dataspace compositions (system/graphics-base.h bit layout):
// STANDARD << 16 | TRANSFER << 22 | RANGE << 27.
constexpr int32_t ds(uint32_t standard, uint32_t transfer, uint32_t range) {
    return static_cast<int32_t>((standard << 16) | (transfer << 22) | (range << 27));
}
constexpr uint32_t kStdBt709 = 1, kStdBt601_625 = 2, kStdBt601_525 = 4;
constexpr uint32_t kTrSrgb = 2, kTrSmpte170m = 3;
constexpr uint32_t kRangeFull = 1, kRangeLimited = 2;

}  // namespace

struct OhSurfaceTexture {
    uint32_t magic = kMagic;
    std::atomic<int32_t> refs{1};
    OH_NativeImage* image = nullptr;
    OHNativeWindow* ohWindow = nullptr;   // image's producer window, +1 held here
    struct ANativeWindow* window = nullptr; // oh_anw_wrap(ohWindow), creator reference held here
    JavaVM* vm = nullptr;
    jobject weakThiz = nullptr;           // global ref to WeakReference<SurfaceTexture>
    jclass clazz = nullptr;               // global ref to android.graphics.SurfaceTexture
    jmethodID postEvent = nullptr;
    std::atomic<bool> released{false};
    std::atomic<bool> hwuiOwned{false};
    std::atomic<bool> listenerSet{false};
    bool singleBuffer = false;
    uint32_t texName = 0;
    std::atomic<int32_t> lastWidth{0};
    std::atomic<int32_t> lastHeight{0};
};

namespace {

std::mutex gLiveLock;
std::unordered_set<OhSurfaceTexture*> gLive;

OhSurfaceTexture* asSt(const void* p) {
    if (!p) return nullptr;
    std::lock_guard<std::mutex> g(gLiveLock);
    auto* st = static_cast<OhSurfaceTexture*>(const_cast<void*>(p));
    return gLive.count(st) && st->magic == kMagic ? st : nullptr;
}

JNIEnv* envFor(OhSurfaceTexture* st) {
    JNIEnv* env = nullptr;
    if (st->vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6) == JNI_OK && env) return env;
    JavaVMAttachArgs args = { JNI_VERSION_1_6, "OhSurfaceTexture", nullptr };
    if (st->vm->AttachCurrentThreadAsDaemon(&env, &args) != JNI_OK) {
        LOGE("frame listener: AttachCurrentThreadAsDaemon failed");
        return nullptr;
    }
    return env;
}

// OH invokes this on the thread that flushed the buffer (in-process queue).
// Same as JNISurfaceTextureContext::onFrameAvailable: only post to Java.
void onFrameAvailable(void* ctx) {
    auto* st = static_cast<OhSurfaceTexture*>(ctx);
    if (!st || st->released.load()) return;
    JNIEnv* env = envFor(st);
    if (!env) return;
    env->CallStaticVoidMethod(st->clazz, st->postEvent, st->weakThiz);
    if (env->ExceptionCheck()) {
        LOGE("postEventFromNative threw; clearing");
        env->ExceptionClear();
    }
}

void unsetListener(OhSurfaceTexture* st) {
    if (st->listenerSet.exchange(false) && st->image) {
        OH_NativeImage_UnsetOnFrameAvailableListener(st->image);
    }
}

void destroy(OhSurfaceTexture* st) {
    {
        std::lock_guard<std::mutex> g(gLiveLock);
        gLive.erase(st);
    }
    unsetListener(st);
    if (st->window) {
        // The shim started with the creator's reference (ours).  If nobody
        // else still holds it, the OH window can go with the image; otherwise
        // (a Java Surface outliving its SurfaceTexture) the shim keeps pointing
        // at an OHNativeWindow we deliberately leave referenced -- registered
        // limitation, one window object per such case.
        int32_t others = oh_anw_strong_count(st->window) - 1;
        if (others <= 0) {
            OH_NativeWindow_NativeObjectUnreference(st->ohWindow);
        } else {
            LOGW("destroy: producer window still held %{public}d time(s); OHNativeWindow kept alive",
                 others);
        }
        st->window->common.decRef(&st->window->common);
        st->window = nullptr;
        st->ohWindow = nullptr;
    }
    if (st->image) {
        OH_NativeImage_Destroy(&st->image);
        st->image = nullptr;
    }
    if (st->vm) {
        JNIEnv* env = envFor(st);
        if (env) {
            if (st->weakThiz) env->DeleteGlobalRef(st->weakThiz);
            if (st->clazz) env->DeleteGlobalRef(st->clazz);
        } else {
            LOGW("destroy: leaking JNI global refs (no env)");
        }
    }
    st->magic = 0;
    delete st;
}

}  // namespace

extern "C" {

struct OhSurfaceTexture* oh_st_create(JNIEnv* env, int detached, uint32_t texName,
                                      int singleBufferMode, jobject weakThiz, jclass clazz) {
    if (!env || !weakThiz || !clazz) {
        LOGE("create: bad JNI arguments");
        return nullptr;
    }
    jmethodID postEvent = env->GetStaticMethodID(clazz, "postEventFromNative",
                                                 "(Ljava/lang/ref/WeakReference;)V");
    if (!postEvent) {
        LOGE("create: SurfaceTexture.postEventFromNative not found");
        return nullptr;
    }
    uint32_t boundTex = detached ? 0u : texName;
    OH_NativeImage* image = singleBufferMode
            ? OH_NativeImage_CreateWithSingleBufferMode(boundTex, kTextureExternalOes, true)
            : OH_NativeImage_Create(boundTex, kTextureExternalOes);
    if (!image) {
        LOGE("create: OH_NativeImage_Create failed (tex=%{public}u detached=%{public}d)",
             texName, detached);
        return nullptr;
    }
    if (!singleBufferMode) {
        // AOSP contract: a SurfaceTexture consumer and its Surface producer are
        // both app-controlled, so BufferQueueProducer::queueBuffer marks every
        // queued item droppable (mLegacyBufferDrop && mQueueBufferCanDrop): a
        // new frame replaces the not-yet-acquired one, the queue never holds
        // more than one pending frame and dequeueBuffer never blocks on it.
        // OH's BufferQueue appends instead, and UpdateSurfaceImage takes the
        // OLDEST dirty buffer, so a consumer that only drains on draw
        // (TextureView) deadlocks once the producer fills all slots before the
        // first draw: one draw frees one slot, no new flush -> no new
        // frame-available -> no new draw.  Drop-buffer mode makes
        // UpdateSurfaceImage acquire the newest frame and release the stale
        // ones, which restores the AOSP behaviour at the consumer side.
        int32_t dropRc = OH_NativeImage_SetDropBufferMode(image, true);
        if (dropRc != kSurfaceErrorOk) {
            LOGE("create: OH_NativeImage_SetDropBufferMode rc=%{public}d (stale frames will queue up)",
                 dropRc);
        }
    }
    OHNativeWindow* ohWindow = OH_NativeImage_AcquireNativeWindow(image);
    if (!ohWindow) {
        LOGE("create: OH_NativeImage_AcquireNativeWindow failed");
        OH_NativeImage_Destroy(&image);
        return nullptr;
    }
    struct ANativeWindow* window = oh_anw_wrap(ohWindow);
    if (!window) {
        LOGE("create: oh_anw_wrap failed");
        OH_NativeImage_Destroy(&image);
        return nullptr;
    }
    OH_NativeWindow_NativeObjectReference(ohWindow);
    // Align producer block-wait timeout with Android SurfaceTexture / BufferQueue
    // consumer stalls (e.g. multi-second UI thread stalls > OH's 3000 ms default).
    OH_NativeWindow_NativeWindowHandleOpt(ohWindow, kOpSetTimeout, 60000);

    auto* st = new OhSurfaceTexture();
    st->image = image;
    st->ohWindow = ohWindow;
    st->window = window;
    st->singleBuffer = singleBufferMode != 0;
    st->texName = boundTex;
    env->GetJavaVM(&st->vm);
    st->weakThiz = env->NewGlobalRef(weakThiz);
    st->clazz = static_cast<jclass>(env->NewGlobalRef(clazz));
    st->postEvent = postEvent;
    {
        std::lock_guard<std::mutex> g(gLiveLock);
        gLive.insert(st);
    }
    OH_OnFrameAvailableListener listener = { st, &onFrameAvailable };
    int32_t rc = OH_NativeImage_SetOnFrameAvailableListener(image, listener);
    if (rc != kSurfaceErrorOk) {
        LOGE("create: SetOnFrameAvailableListener rc=%{public}d (frames will not be posted)", rc);
    } else {
        st->listenerSet.store(true);
    }
    uint64_t surfaceId = 0;
    OH_NativeImage_GetSurfaceId(image, &surfaceId);
    LOGI("create: st=%{public}p image=%{public}p window=%{public}p surfaceId=%{public}llu "
         "tex=%{public}u detached=%{public}d single=%{public}d",
         st, image, window, static_cast<unsigned long long>(surfaceId), texName, detached,
         singleBufferMode);
    return st;
}

int oh_st_is_ours(const void* p) {
    return asSt(p) != nullptr ? 1 : 0;
}

void oh_st_ref(struct OhSurfaceTexture* st) {
    if (asSt(st)) st->refs.fetch_add(1, std::memory_order_acq_rel);
}

void oh_st_unref(struct OhSurfaceTexture* st) {
    if (!asSt(st)) return;
    if (st->refs.fetch_sub(1, std::memory_order_acq_rel) == 1) {
        LOGI("unref: last reference, destroying st=%{public}p", st);
        destroy(st);
    }
}

struct ANativeWindow* oh_st_window(struct OhSurfaceTexture* st) {
    return asSt(st) ? st->window : nullptr;
}

int oh_st_owns_window(const struct ANativeWindow* anw) {
    if (!anw) return 0;
    std::lock_guard<std::mutex> g(gLiveLock);
    for (auto* st : gLive) {
        if (st->window == anw) return 1;
    }
    return 0;
}

int oh_st_attach(struct OhSurfaceTexture* st, uint32_t texName) {
    if (!asSt(st) || !st->image) return -1;
    int32_t rc = OH_NativeImage_AttachContext(st->image, texName);
    if (rc != kSurfaceErrorOk) {
        LOGE("attach: rc=%{public}d tex=%{public}u", rc, texName);
        return -1;
    }
    st->texName = texName;
    LOGD("attach: st=%{public}p tex=%{public}u", st, texName);
    return 0;
}

int oh_st_detach(struct OhSurfaceTexture* st) {
    if (!asSt(st) || !st->image) return -1;
    int32_t rc = OH_NativeImage_DetachContext(st->image);
    if (rc != kSurfaceErrorOk) {
        LOGE("detach: rc=%{public}d", rc);
        return -1;
    }
    st->texName = 0;
    return 0;
}

int oh_st_update_tex_image(struct OhSurfaceTexture* st) {
    if (!asSt(st) || !st->image) return 1;
    if (st->released.load()) return 1;
    int32_t rc = OH_NativeImage_UpdateSurfaceImage(st->image);
    if (rc == kSurfaceErrorOk) return 0;
    if (rc == kSurfaceErrorNoBuffer) {
        // AOSP: no new frame is not an error; the texture keeps the last frame.
        return 0;
    }
    if (rc == kSurfaceErrorEglState) {
        LOGE("updateTexImage: no current EGL context on this thread");
        return 1;   // INVALID_OPERATION -> IllegalStateException in Java
    }
    LOGE("updateTexImage: rc=%{public}d", rc);
    return -1;
}

int oh_st_release_tex_image(struct OhSurfaceTexture* st) {
    if (!asSt(st) || !st->image) return 1;
    if (!st->singleBuffer) return 0;   // AOSP: only meaningful in single-buffer mode
    int32_t rc = OH_NativeImage_ReleaseTextImage(st->image);
    if (rc != kSurfaceErrorOk) {
        LOGE("releaseTexImage: rc=%{public}d", rc);
        return -1;
    }
    return 0;
}

void oh_st_get_transform_matrix(struct OhSurfaceTexture* st, float mtx[16]) {
    static const float kIdentity[16] = { 1, 0, 0, 0,  0, 1, 0, 0,  0, 0, 1, 0,  0, 0, 0, 1 };
    if (!mtx) return;
    if (!asSt(st) || !st->image ||
        OH_NativeImage_GetTransformMatrixV2(st->image, mtx) != kSurfaceErrorOk) {
        for (int i = 0; i < 16; ++i) mtx[i] = kIdentity[i];
    }
}

int64_t oh_st_get_timestamp(struct OhSurfaceTexture* st) {
    if (!asSt(st) || !st->image) return 0;
    return OH_NativeImage_GetTimestamp(st->image);
}

int32_t oh_st_get_dataspace(struct OhSurfaceTexture* st) {
    if (!asSt(st) || !st->image) return 0;
    OH_NativeBuffer_ColorSpace cs = OH_COLORSPACE_NONE;
    if (OH_NativeImage_GetColorSpace(st->image, &cs) != kSurfaceErrorOk) return 0;
    switch (cs) {
        case OH_COLORSPACE_SRGB_FULL:          return ds(kStdBt709, kTrSrgb, kRangeFull);
        case OH_COLORSPACE_SRGB_LIMIT:         return ds(kStdBt709, kTrSrgb, kRangeLimited);
        case OH_COLORSPACE_BT709_FULL:         return ds(kStdBt709, kTrSmpte170m, kRangeFull);
        case OH_COLORSPACE_BT709_LIMIT:        return ds(kStdBt709, kTrSmpte170m, kRangeLimited);
        case OH_COLORSPACE_BT601_EBU_FULL:     return ds(kStdBt601_625, kTrSmpte170m, kRangeFull);
        case OH_COLORSPACE_BT601_EBU_LIMIT:    return ds(kStdBt601_625, kTrSmpte170m, kRangeLimited);
        case OH_COLORSPACE_BT601_SMPTE_C_FULL: return ds(kStdBt601_525, kTrSmpte170m, kRangeFull);
        case OH_COLORSPACE_BT601_SMPTE_C_LIMIT:return ds(kStdBt601_525, kTrSmpte170m, kRangeLimited);
        default:                               return 0;   // HAL_DATASPACE_UNKNOWN
    }
}

void oh_st_set_default_buffer_size(struct OhSurfaceTexture* st, int32_t w, int32_t h) {
    if (!asSt(st) || w <= 0 || h <= 0) return;
    // Skip redundant calls when geometry has not changed to avoid unnecessary
    // ProducerSurface mutex contention with an active producer RequestBuffer.
    if (st->lastWidth.load(std::memory_order_acquire) == w &&
        st->lastHeight.load(std::memory_order_acquire) == h) {
        return;
    }
    // Two writes, because OH's producer RequestBuffer does NOT fall back to the
    // consumer default size (buffer_queue.cpp RequestBufferLocked copies the
    // config as-is; native_window.cpp caches the producer windowConfig from
    // GetDefaultWidth at window-creation time, when it was still 0x0).  So the
    // size the producer actually allocates with comes from SET_BUFFER_GEOMETRY
    // on the producer window (-> GetRequestWidth/Height, native_window.cpp:220).
    //   (1) consumer default for semantic completeness / any consumer-side reader,
    //   (2) producer window geometry -- the value RequestBuffer really reads.
    int rcConsumer = kSurfaceErrorOk;
    if (st->image) rcConsumer = OH_ConsumerSurface_SetDefaultSize(st->image, w, h);
    int rcWindow = kSurfaceErrorOk;
    if (st->ohWindow) {
        rcWindow = OH_NativeWindow_NativeWindowHandleOpt(st->ohWindow, kOpSetBufferGeometry, w, h);
    }
    st->lastWidth.store(w, std::memory_order_release);
    st->lastHeight.store(h, std::memory_order_release);
    LOGI("setDefaultBufferSize: st=%{public}p %{public}dx%{public}d consumerRc=%{public}d windowRc=%{public}d",
         st, w, h, rcConsumer, rcWindow);
}

void oh_st_release(struct OhSurfaceTexture* st) {
    if (!asSt(st)) return;
    if (st->released.exchange(true)) return;
    unsetListener(st);
    if (st->image) {
        // Producer buffer cache + GL detach; DetachContext needs a current
        // context, which Java release() does not promise -- the error is
        // informational, the texture dies with the context anyway.
        int32_t rc = OH_NativeImage_Release(st->image);
        if (rc != kSurfaceErrorOk) LOGD("release: OH_NativeImage_Release rc=%{public}d", rc);
    }
    LOGI("release: st=%{public}p", st);
}

int oh_st_is_released(struct OhSurfaceTexture* st) {
    return asSt(st) ? (st->released.load() ? 1 : 0) : 1;
}

void oh_st_set_hwui_owned(struct OhSurfaceTexture* st, int owned) {
    if (asSt(st)) st->hwuiOwned.store(owned != 0);
}

int oh_st_is_hwui_owned(struct OhSurfaceTexture* st) {
    return asSt(st) && st->hwuiOwned.load() ? 1 : 0;
}

void oh_st_get_buffer_geometry(struct OhSurfaceTexture* st, int32_t* w, int32_t* h) {
    if (w) *w = 0;
    if (h) *h = 0;
    if (!asSt(st) || !st->ohWindow) return;
    int32_t gh = 0, gw = 0;
    // OH order for GET_BUFFER_GEOMETRY is (height, width).
    if (OH_NativeWindow_NativeWindowHandleOpt(st->ohWindow, kOpGetBufferGeometry, &gh, &gw) ==
        kSurfaceErrorOk) {
        if (w) *w = gw;
        if (h) *h = gh;
    }
}

uint32_t oh_st_get_window_transform(struct OhSurfaceTexture* st) {
    if (!asSt(st) || !st->ohWindow) return 0;
    int32_t t = 0;
    if (OH_NativeWindow_NativeWindowHandleOpt(st->ohWindow, kOpGetTransform, &t) != kSurfaceErrorOk) {
        return 0;
    }
    if (t < 0 || static_cast<size_t>(t) >= sizeof(kOhToAospTransform) / sizeof(kOhToAospTransform[0])) {
        return 0;
    }
    return kOhToAospTransform[t];
}

}  // extern "C"
