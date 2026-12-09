/*
 * oh_image_reader.cpp
 *
 * OH_ConsumerSurface / OH_NativeImage-backed android.media.ImageReader and
 * ImageReader$SurfaceImage JNI bridge.
 *
 * Replaces stock AOSP libgui BufferQueue (which requires SurfaceFlinger / IGBP)
 * with OH_ConsumerSurface_Create() + oh_anw_wrap(), so OH_VideoDecoder
 * (MediaCodec.configure(..., reader.getSurface(), ...)) and EGL/GLES producers
 * deliver real DMA frames straight to ImageReader.acquireLatestImage() /
 * acquireNextImage() with mapped YUV_420_888 / RGBA_8888 ByteBuffer planes.
 */

#include "oh_media_bridge_common.h"

#include <dlfcn.h>
#include <poll.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <mutex>
#include <vector>

static const char* kTag = "OH_ImageReader";

namespace oh_media {

namespace {

// --- Minimal OH ABI types (exact layout from OH graphic_surface / graphic_2d headers) ---
struct OH_NativeImage;
struct OHNativeWindow;
struct OHNativeWindowBuffer;
struct OH_NativeBuffer;

typedef void (*OH_OnFrameAvailableFn)(void* context);
struct OH_OnFrameAvailableListener {
    void* context;
    OH_OnFrameAvailableFn onFrameAvailable;
};

struct OH_NativeBuffer_Config {
    int32_t width;
    int32_t height;
    int32_t format;
    int32_t usage;
    int32_t stride;
};

struct OH_NativeBuffer_Plane {
    uint64_t offset;
    uint32_t rowStride;
    uint32_t columnStride;
};

struct OH_NativeBuffer_Planes {
    uint32_t planeCount;
    OH_NativeBuffer_Plane planes[4];
};

struct OhBufferHandle {
    int32_t fd;
    int32_t width;
    int32_t stride;
    int32_t height;
    int32_t size;
    int32_t format;
    uint64_t usage;
    void* virAddr;
    uint64_t phyAddr;
    uint32_t reserveFds;
    uint32_t reserveInts;
};

// OH NativeWindowHandleOpt opcodes (from external_window.h).
constexpr int kNwSetBufferGeometry = 0;  // int32_t w, int32_t h
constexpr int kNwSetFormat         = 3;  // int32_t format
constexpr int kNwSetUsage          = 5;  // uint64_t usage
constexpr int kNwSetTimeout        = 10; // int32_t timeoutMs

// OH GraphicPixelFormat values (display_type.h).
constexpr int32_t kOhFmtRgb565     = 3;
constexpr int32_t kOhFmtRgbx8888   = 11;
constexpr int32_t kOhFmtRgba8888   = 12;
constexpr int32_t kOhFmtRgb888     = 13;
constexpr int32_t kOhFmtBgra8888   = 20;
constexpr int32_t kOhFmtYuv420Sp   = 24;  // NV12
constexpr int32_t kOhFmtYvu420Sp   = 25;  // NV21
constexpr int32_t kOhFmtYuv420P    = 28;  // I420
constexpr int32_t kOhFmtYvu420P    = 29;  // YV12

// Minimal AOSP AHardwareBuffer / native_handle ABI types (avoids extra DT_NEEDED).
struct AHardwareBuffer;
struct AHardwareBuffer_Desc {
    uint32_t width;
    uint32_t height;
    uint32_t layers;
    uint32_t format;
    uint64_t usage;
    uint32_t stride;
    uint32_t rfu0;
    uint32_t rfu1;
};
struct OhGrallocNativeHandle {
    int version;
    int numFds;
    int numInts;
    int data[1 + 50];  // 1 dmabuf fd + 50 oh_gralloc::kHeaderInts
};
constexpr int32_t kOhgbHandleMagic = 0x4F484742;  // 'OHGB' (oh_gralloc_format.h)
constexpr int32_t kOhgbHandleVersion = 1;
constexpr int32_t kOhgbHeaderInts = 50;           // 18 header ints + 32 name ints
constexpr int32_t kAhbCreateFromHandleClone = 3;  // GraphicBuffer::CLONE_HANDLE
constexpr uint64_t kAospVideoCameraUsage =
    (1ULL << 16) | (1ULL << 17) | (1ULL << 18) | (1ULL << 22);  // VIDEO_ENC|CAM_OUT|CAM_IN|VIDEO_DEC
constexpr uint64_t kAospSupportedUsageMask = 0x0000000000476FFFULL;

// OH NativeBuffer usage flags (native_buffer.h).
constexpr uint64_t kOhUsageCpuRead      = (1ULL << 0);
constexpr uint64_t kOhUsageCpuWrite     = (1ULL << 1);
constexpr uint64_t kOhUsageMemDma       = (1ULL << 3);
constexpr uint64_t kOhUsageHwRender     = (1ULL << 8);
constexpr uint64_t kOhUsageHwTexture    = (1ULL << 9);
constexpr uint64_t kOhUsageCpuReadOften = (1ULL << 16);

// Android ImageReader acquire return codes.
constexpr jint kAcquireSuccess   = 0;
constexpr jint kAcquireNoBufs    = 1;
constexpr jint kAcquireMaxImages = 2;

// Dynamic OH + Adapter Bridge API table.
struct OhImgApi {
    OH_NativeImage* (*ConsumerSurface_Create)() = nullptr;
    int32_t (*ConsumerSurface_SetDefaultSize)(OH_NativeImage*, int32_t, int32_t) = nullptr;
    int32_t (*ConsumerSurface_SetDefaultUsage)(OH_NativeImage*, uint64_t) = nullptr;
    OHNativeWindow* (*NativeImage_AcquireNativeWindow)(OH_NativeImage*) = nullptr;
    int32_t (*NativeImage_SetOnFrameAvailableListener)(OH_NativeImage*, OH_OnFrameAvailableListener) = nullptr;
    int32_t (*NativeImage_UnsetOnFrameAvailableListener)(OH_NativeImage*) = nullptr;
    int32_t (*NativeImage_AcquireNativeWindowBuffer)(OH_NativeImage*, OHNativeWindowBuffer**, int*) = nullptr;
    int32_t (*NativeImage_ReleaseNativeWindowBuffer)(OH_NativeImage*, OHNativeWindowBuffer*, int) = nullptr;
    int64_t (*NativeImage_GetTimestamp)(OH_NativeImage*) = nullptr;
    void (*NativeImage_Destroy)(OH_NativeImage**) = nullptr;

    int32_t (*NativeWindow_HandleOpt)(OHNativeWindow*, int, ...) = nullptr;
    OhBufferHandle* (*NativeWindow_GetBufferHandleFromNative)(OHNativeWindowBuffer*) = nullptr;
    int32_t (*NativeBuffer_FromNativeWindowBuffer)(OHNativeWindowBuffer*, OH_NativeBuffer**) = nullptr;
    int32_t (*NativeBuffer_MapPlanes)(OH_NativeBuffer*, void**, OH_NativeBuffer_Planes*) = nullptr;
    int32_t (*NativeBuffer_Map)(OH_NativeBuffer*, void**) = nullptr;
    int32_t (*NativeBuffer_Unmap)(OH_NativeBuffer*) = nullptr;
    void (*NativeBuffer_GetConfig)(OH_NativeBuffer*, OH_NativeBuffer_Config*) = nullptr;

    void* (*oh_anw_wrap)(OHNativeWindow*) = nullptr;
    void (*oh_anw_acquire)(void*) = nullptr;
    void (*oh_anw_release)(void*) = nullptr;
    void (*oh_anw_abandon)(void*) = nullptr;

    // RC-48: AHardwareBuffer + HardwareBuffer JNI bindings (resolved dynamically).
    int (*AHardwareBuffer_createFromHandle)(const AHardwareBuffer_Desc*, const void*, int32_t, AHardwareBuffer**) = nullptr;
    int (*AHardwareBuffer_allocate)(const AHardwareBuffer_Desc*, AHardwareBuffer**) = nullptr;
    int (*AHardwareBuffer_lock)(AHardwareBuffer*, uint64_t, int32_t, const void*, void**) = nullptr;
    int (*AHardwareBuffer_unlock)(AHardwareBuffer*, int32_t*) = nullptr;
    void (*AHardwareBuffer_release)(AHardwareBuffer*) = nullptr;
    jobject (*HardwareBuffer_createFromAHB)(JNIEnv*, AHardwareBuffer*) = nullptr;

    bool ok = false;
};

OhImgApi& ohImgApi() {
    static OhImgApi api;
    static std::once_flag once;
    std::call_once(once, [] {
        void* hNi = dlopen("liboh_kit_native_image.so", RTLD_NOW);
        void* hSf = dlopen("liboh_kit_surface.so", RTLD_NOW);
        void* hBr = dlopen("liboh_adapter_bridge.so", RTLD_NOW | RTLD_NOLOAD);
        if (!hBr) hBr = dlopen("liboh_adapter_bridge.so", RTLD_NOW);

        if (!hNi || !hSf || !hBr) {
            MBLOGE(kTag, "dlopen failed: ni=%p sf=%p br=%p err=%s", hNi, hSf, hBr, dlerror());
            return;
        }
        auto bind = [](void* h, const char* sym) -> void* { return dlsym(h, sym); };

        api.ConsumerSurface_Create = reinterpret_cast<decltype(api.ConsumerSurface_Create)>(
            bind(hNi, "OH_ConsumerSurface_Create"));
        api.ConsumerSurface_SetDefaultSize = reinterpret_cast<decltype(api.ConsumerSurface_SetDefaultSize)>(
            bind(hNi, "OH_ConsumerSurface_SetDefaultSize"));
        api.ConsumerSurface_SetDefaultUsage = reinterpret_cast<decltype(api.ConsumerSurface_SetDefaultUsage)>(
            bind(hNi, "OH_ConsumerSurface_SetDefaultUsage"));
        api.NativeImage_AcquireNativeWindow = reinterpret_cast<decltype(api.NativeImage_AcquireNativeWindow)>(
            bind(hNi, "OH_NativeImage_AcquireNativeWindow"));
        api.NativeImage_SetOnFrameAvailableListener = reinterpret_cast<decltype(api.NativeImage_SetOnFrameAvailableListener)>(
            bind(hNi, "OH_NativeImage_SetOnFrameAvailableListener"));
        api.NativeImage_UnsetOnFrameAvailableListener = reinterpret_cast<decltype(api.NativeImage_UnsetOnFrameAvailableListener)>(
            bind(hNi, "OH_NativeImage_UnsetOnFrameAvailableListener"));
        api.NativeImage_AcquireNativeWindowBuffer = reinterpret_cast<decltype(api.NativeImage_AcquireNativeWindowBuffer)>(
            bind(hNi, "OH_NativeImage_AcquireNativeWindowBuffer"));
        api.NativeImage_ReleaseNativeWindowBuffer = reinterpret_cast<decltype(api.NativeImage_ReleaseNativeWindowBuffer)>(
            bind(hNi, "OH_NativeImage_ReleaseNativeWindowBuffer"));
        api.NativeImage_GetTimestamp = reinterpret_cast<decltype(api.NativeImage_GetTimestamp)>(
            bind(hNi, "OH_NativeImage_GetTimestamp"));
        api.NativeImage_Destroy = reinterpret_cast<decltype(api.NativeImage_Destroy)>(
            bind(hNi, "OH_NativeImage_Destroy"));

        api.NativeWindow_HandleOpt = reinterpret_cast<decltype(api.NativeWindow_HandleOpt)>(
            bind(hSf, "OH_NativeWindow_NativeWindowHandleOpt"));
        api.NativeWindow_GetBufferHandleFromNative = reinterpret_cast<decltype(api.NativeWindow_GetBufferHandleFromNative)>(
            bind(hSf, "OH_NativeWindow_GetBufferHandleFromNative"));
        api.NativeBuffer_FromNativeWindowBuffer = reinterpret_cast<decltype(api.NativeBuffer_FromNativeWindowBuffer)>(
            bind(hSf, "OH_NativeBuffer_FromNativeWindowBuffer"));
        api.NativeBuffer_MapPlanes = reinterpret_cast<decltype(api.NativeBuffer_MapPlanes)>(
            bind(hSf, "OH_NativeBuffer_MapPlanes"));
        api.NativeBuffer_Map = reinterpret_cast<decltype(api.NativeBuffer_Map)>(
            bind(hSf, "OH_NativeBuffer_Map"));
        api.NativeBuffer_Unmap = reinterpret_cast<decltype(api.NativeBuffer_Unmap)>(
            bind(hSf, "OH_NativeBuffer_Unmap"));
        api.NativeBuffer_GetConfig = reinterpret_cast<decltype(api.NativeBuffer_GetConfig)>(
            bind(hSf, "OH_NativeBuffer_GetConfig"));

        api.oh_anw_wrap = reinterpret_cast<decltype(api.oh_anw_wrap)>(bind(hBr, "oh_anw_wrap"));
        api.oh_anw_acquire = reinterpret_cast<decltype(api.oh_anw_acquire)>(bind(hBr, "oh_anw_acquire"));
        api.oh_anw_release = reinterpret_cast<decltype(api.oh_anw_release)>(bind(hBr, "oh_anw_release"));
        api.oh_anw_abandon = reinterpret_cast<decltype(api.oh_anw_abandon)>(bind(hBr, "oh_anw_abandon"));

        // RC-48: Bind libnativewindow & libandroid_runtime for HardwareBuffer export.
        void* hNw = dlopen("libnativewindow.so", RTLD_NOW | RTLD_NOLOAD);
        if (!hNw) hNw = dlopen("libnativewindow.so", RTLD_NOW);
        if (hNw) {
            api.AHardwareBuffer_createFromHandle = reinterpret_cast<decltype(api.AHardwareBuffer_createFromHandle)>(
                bind(hNw, "AHardwareBuffer_createFromHandle"));
            api.AHardwareBuffer_allocate = reinterpret_cast<decltype(api.AHardwareBuffer_allocate)>(
                bind(hNw, "AHardwareBuffer_allocate"));
            api.AHardwareBuffer_lock = reinterpret_cast<decltype(api.AHardwareBuffer_lock)>(
                bind(hNw, "AHardwareBuffer_lock"));
            api.AHardwareBuffer_unlock = reinterpret_cast<decltype(api.AHardwareBuffer_unlock)>(
                bind(hNw, "AHardwareBuffer_unlock"));
            api.AHardwareBuffer_release = reinterpret_cast<decltype(api.AHardwareBuffer_release)>(
                bind(hNw, "AHardwareBuffer_release"));
        }
        void* hAr = dlopen("libandroid_runtime.so", RTLD_NOW | RTLD_NOLOAD);
        if (!hAr) hAr = dlopen("libandroid_runtime.so", RTLD_NOW);
        if (hAr) {
            api.HardwareBuffer_createFromAHB = reinterpret_cast<decltype(api.HardwareBuffer_createFromAHB)>(
                bind(hAr, "_ZN7android57android_hardware_HardwareBuffer_createFromAHardwareBufferEP7_JNIEnvP15AHardwareBuffer"));
        }

        api.ok = (api.ConsumerSurface_Create && api.NativeImage_AcquireNativeWindow &&
                  api.NativeImage_AcquireNativeWindowBuffer &&
                  api.NativeImage_ReleaseNativeWindowBuffer &&
                  api.NativeImage_Destroy && api.oh_anw_wrap && api.oh_anw_acquire &&
                  api.oh_anw_release);
        if (!api.ok) {
            MBLOGE(kTag, "Incomplete OH ImageReader API bindings");
        }
    });
    return api;
}

int32_t androidFmtToOhFmt(int32_t halFmt, uint64_t aospUsage = 0) {
    switch (halFmt) {
        case 0x1:  return kOhFmtRgba8888;   // RGBA_8888
        case 0x2:  return kOhFmtRgbx8888;   // RGBX_8888
        case 0x3:  return kOhFmtRgb888;     // RGB_888
        case 0x4:  return kOhFmtRgb565;     // RGB_565
        case 0x5:  return kOhFmtBgra8888;   // BGRA_8888
        case 0x11: return kOhFmtYvu420Sp;   // NV21
        case 0x22: // HAL_PIXEL_FORMAT_IMPLEMENTATION_DEFINED (ImageFormat.PRIVATE)
            return (aospUsage & kAospVideoCameraUsage) ? kOhFmtYuv420Sp : kOhFmtRgba8888;
        case 0x23: return kOhFmtYuv420Sp;   // YUV_420_888 -> NV12
        case 0x32315659: return kOhFmtYvu420P;  // YV12
        default:   return kOhFmtRgba8888;
    }
}

void ohFmtToAospFmtAndBpp(int32_t ohFmt, uint32_t& aospFmt, uint32_t& bpp) {
    switch (ohFmt) {
        case kOhFmtRgba8888: aospFmt = 0x1; bpp = 4; return;
        case kOhFmtRgbx8888: aospFmt = 0x2; bpp = 4; return;
        case kOhFmtRgb888:   aospFmt = 0x3; bpp = 3; return;
        case kOhFmtRgb565:   aospFmt = 0x4; bpp = 2; return;
        case kOhFmtBgra8888: aospFmt = 0x5; bpp = 4; return;
        case kOhFmtYuv420Sp: aospFmt = 0x23; bpp = 1; return;
        case kOhFmtYvu420Sp: aospFmt = 0x11; bpp = 1; return;
        case kOhFmtYvu420P:  aospFmt = 0x32315659; bpp = 1; return;
        default:             aospFmt = 0x1; bpp = 4; return;
    }
}

uint64_t nextOhgbBufferId() {
    static std::atomic<uint64_t> counter{0x100000ULL};
    const uint64_t pidPart = (static_cast<uint64_t>(getpid()) & 0xFFFFu) << 48;
    return pidPart | (1ULL << 47) | (++counter & ((1ULL << 47) - 1));
}

struct ImageReaderCtx;

struct AcquiredBuffer {
    ImageReaderCtx* owner = nullptr;
    OHNativeWindowBuffer* nwBuf = nullptr;
    OH_NativeBuffer* nb = nullptr;
    OhBufferHandle* bh = nullptr;
    AHardwareBuffer* cachedAhb = nullptr;

    void* mappedAddr = nullptr;
    size_t mmapLen = 0;
    bool mappedViaOh = false;
    bool mappedViaMmap = false;

    int32_t width = 0;
    int32_t height = 0;
    int32_t stride = 0;
    int32_t ohFormat = 0;
    int32_t bufSize = 0;

    void unmap() {
        if (mappedViaOh && nb && ohImgApi().NativeBuffer_Unmap) {
            ohImgApi().NativeBuffer_Unmap(nb);
        }
        if (mappedViaMmap && mappedAddr && mmapLen > 0) {
            munmap(mappedAddr, mmapLen);
        }
        mappedAddr = nullptr;
        mmapLen = 0;
        mappedViaOh = false;
        mappedViaMmap = false;
    }
};

struct ImageReaderCtx {
    std::mutex mu;
    OH_NativeImage* nativeImage = nullptr;
    OHNativeWindow* ohWindow = nullptr;
    void* anw = nullptr;
    jobject weakThis = nullptr;  // GlobalRef to WeakReference<ImageReader>
    int32_t width = 0;
    int32_t height = 0;
    int32_t maxImages = 1;
    int32_t halFormat = 0x23;
    int32_t dataSpace = 0;
    uint64_t aospUsage = 0;
    int32_t acquiredCount = 0;
    std::atomic<bool> closed{false};
    bool loggedFirstBuffer = false;
};

// Cached JNI IDs for ImageReader / SurfaceImage / SurfacePlane / Surface.
struct ImgJni {
    jclass readerCls = nullptr;
    jfieldID readerNativeCtx = nullptr;
    jfieldID readerFormat = nullptr;
    jmethodID readerPostEvent = nullptr;

    jclass siCls = nullptr;
    jfieldID siNativeBuf = nullptr;
    jfieldID siTimestamp = nullptr;
    jfieldID siDataSpace = nullptr;
    jfieldID siFormat = nullptr;
    jfieldID siHalFormat = nullptr;
    jfieldID siTransform = nullptr;
    jfieldID siScalingMode = nullptr;

    jclass planeCls = nullptr;
    jmethodID planeInit = nullptr;

    jclass surfaceCls = nullptr;
    jmethodID surfaceInit = nullptr;
    jfieldID surfaceNativeObj = nullptr;

    jclass byteBufferCls = nullptr;
    jmethodID bbOrder = nullptr;
    jclass byteOrderCls = nullptr;
    jmethodID boNativeOrder = nullptr;
};

ImgJni gImg;

void onOhFrameAvailable(void* context) {
    auto* ctx = static_cast<ImageReaderCtx*>(context);
    if (!ctx || ctx->closed.load(std::memory_order_acquire)) return;
    jobject weak = ctx->weakThis;
    if (!weak || !gImg.readerCls || !gImg.readerPostEvent) return;

    JniEnvGuard guard;
    if (!guard.valid()) return;
    JNIEnv* env = guard.env();
    env->CallStaticVoidMethod(gImg.readerCls, gImg.readerPostEvent, weak);
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
    }
}

ImageReaderCtx* getReaderCtx(JNIEnv* env, jobject thiz) {
    if (!gImg.readerNativeCtx) return nullptr;
    return reinterpret_cast<ImageReaderCtx*>(static_cast<uintptr_t>(
        env->GetLongField(thiz, gImg.readerNativeCtx)));
}

void setReaderCtx(JNIEnv* env, jobject thiz, ImageReaderCtx* ctx) {
    if (gImg.readerNativeCtx) {
        env->SetLongField(thiz, gImg.readerNativeCtx,
                          static_cast<jlong>(reinterpret_cast<uintptr_t>(ctx)));
    }
}

AcquiredBuffer* getSurfaceImageBuf(JNIEnv* env, jobject siObj) {
    if (!gImg.siNativeBuf || !siObj) return nullptr;
    return reinterpret_cast<AcquiredBuffer*>(static_cast<uintptr_t>(
        env->GetLongField(siObj, gImg.siNativeBuf)));
}

jobject makeDirectView(JNIEnv* env, void* ptr, size_t len) {
    jobject bb = env->NewDirectByteBuffer(ptr, static_cast<jlong>(len));
    if (!bb || env->ExceptionCheck()) return nullptr;
    jobject order = env->CallStaticObjectMethod(gImg.byteOrderCls, gImg.boNativeOrder);
    if (order) {
        jobject ordered = env->CallObjectMethod(bb, gImg.bbOrder, order);
        if (ordered) env->DeleteLocalRef(ordered);
        env->DeleteLocalRef(order);
    }
    return bb;
}

// --- ImageReader JNI methods ---

void JniNativeClassInit(JNIEnv*, jclass) {}

void JniNativeInit(JNIEnv* env, jobject thiz, jobject weakThis,
                   jint width, jint height, jint maxImages,
                   jlong usage, jint hardwareBufferFormat, jint dataSpace) {
    auto& api = ohImgApi();
    if (!api.ok) {
        throwRuntimeException(env, "OH ImageReader native APIs unavailable");
        return;
    }

    OH_NativeImage* img = api.ConsumerSurface_Create();
    if (!img) {
        throwRuntimeException(env, "OH_ConsumerSurface_Create failed");
        return;
    }

    const uint64_t aospUsage = static_cast<uint64_t>(usage);
    int32_t ohFmt = androidFmtToOhFmt(hardwareBufferFormat, aospUsage);
    uint64_t ohUsage = kOhUsageCpuRead | kOhUsageCpuWrite | kOhUsageCpuReadOften |
                       kOhUsageHwRender | kOhUsageHwTexture | kOhUsageMemDma;

    if (api.ConsumerSurface_SetDefaultSize) {
        api.ConsumerSurface_SetDefaultSize(img, width, height);
    }
    if (api.ConsumerSurface_SetDefaultUsage) {
        api.ConsumerSurface_SetDefaultUsage(img, ohUsage);
    }

    OHNativeWindow* ohWin = api.NativeImage_AcquireNativeWindow(img);
    if (!ohWin) {
        api.NativeImage_Destroy(&img);
        throwRuntimeException(env, "OH_NativeImage_AcquireNativeWindow failed");
        return;
    }

    if (api.NativeWindow_HandleOpt) {
        api.NativeWindow_HandleOpt(ohWin, kNwSetBufferGeometry, width, height);
        api.NativeWindow_HandleOpt(ohWin, kNwSetFormat, ohFmt);
        api.NativeWindow_HandleOpt(ohWin, kNwSetUsage, ohUsage);
        api.NativeWindow_HandleOpt(ohWin, kNwSetTimeout, 60000);
    }

    void* anw = api.oh_anw_wrap(ohWin);
    if (!anw) {
        api.NativeImage_Destroy(&img);
        throwRuntimeException(env, "oh_anw_wrap failed for ImageReader");
        return;
    }

    auto* ctx = new ImageReaderCtx();
    ctx->nativeImage = img;
    ctx->ohWindow = ohWin;
    ctx->anw = anw;
    ctx->weakThis = weakThis ? env->NewGlobalRef(weakThis) : nullptr;
    ctx->width = width;
    ctx->height = height;
    ctx->maxImages = std::max<int32_t>(1, maxImages);
    ctx->halFormat = hardwareBufferFormat;
    ctx->dataSpace = dataSpace;
    ctx->aospUsage = aospUsage;

    if (api.NativeImage_SetOnFrameAvailableListener) {
        OH_OnFrameAvailableListener listener{};
        listener.context = ctx;
        listener.onFrameAvailable = onOhFrameAvailable;
        api.NativeImage_SetOnFrameAvailableListener(img, listener);
    }

    setReaderCtx(env, thiz, ctx);
    MBLOGI(kTag, "ImageReader init ok: %dx%d maxImages=%d halFmt=0x%x ohFmt=%d anw=%p",
           width, height, maxImages, hardwareBufferFormat, ohFmt, anw);
}

jobject JniNativeGetSurface(JNIEnv* env, jobject thiz) {
    ImageReaderCtx* ctx = getReaderCtx(env, thiz);
    if (!ctx || !ctx->anw || !gImg.surfaceCls || !gImg.surfaceInit || !gImg.surfaceNativeObj) {
        return nullptr;
    }
    jobject surface = env->NewObject(gImg.surfaceCls, gImg.surfaceInit);
    if (!surface || env->ExceptionCheck()) return nullptr;
    // Acquire one ref owned by the Java Surface (Surface.nativeRelease calls oh_anw_release).
    ohImgApi().oh_anw_acquire(ctx->anw);
    env->SetLongField(surface, gImg.surfaceNativeObj,
                      static_cast<jlong>(reinterpret_cast<uintptr_t>(ctx->anw)));
    return surface;
}

jint JniNativeImageSetup(JNIEnv* env, jobject thiz, jobject imageObj) {
    ImageReaderCtx* ctx = getReaderCtx(env, thiz);
    if (!ctx || !imageObj || ctx->closed.load()) return kAcquireNoBufs;

    std::lock_guard<std::mutex> lk(ctx->mu);
    if (!ctx->nativeImage) return kAcquireNoBufs;
    if (ctx->acquiredCount >= ctx->maxImages) {
        return kAcquireMaxImages;
    }

    OHNativeWindowBuffer* nwBuf = nullptr;
    int fenceFd = -1;
    int32_t rc = ohImgApi().NativeImage_AcquireNativeWindowBuffer(
        ctx->nativeImage, &nwBuf, &fenceFd);
    if (rc != 0 || !nwBuf) {
        if (fenceFd >= 0) close(fenceFd);
        return kAcquireNoBufs;
    }

    if (fenceFd >= 0) {
        struct pollfd pfd{fenceFd, POLLIN, 0};
        poll(&pfd, 1, 3000);
        close(fenceFd);
    }

    auto* buf = new AcquiredBuffer();
    buf->owner = ctx;
    buf->nwBuf = nwBuf;
    if (ohImgApi().NativeBuffer_FromNativeWindowBuffer) {
        ohImgApi().NativeBuffer_FromNativeWindowBuffer(nwBuf, &buf->nb);
    }
    if (ohImgApi().NativeWindow_GetBufferHandleFromNative) {
        buf->bh = ohImgApi().NativeWindow_GetBufferHandleFromNative(nwBuf);
    }
    if (buf->bh) {
        buf->width = buf->bh->width;
        buf->height = buf->bh->height;
        buf->stride = buf->bh->stride;
        buf->ohFormat = buf->bh->format;
        buf->bufSize = buf->bh->size;
    } else if (buf->nb && ohImgApi().NativeBuffer_GetConfig) {
        OH_NativeBuffer_Config cfg{};
        ohImgApi().NativeBuffer_GetConfig(buf->nb, &cfg);
        buf->width = cfg.width;
        buf->height = cfg.height;
        buf->stride = cfg.stride;
        buf->ohFormat = cfg.format;
    } else {
        buf->width = ctx->width;
        buf->height = ctx->height;
        buf->stride = ctx->width;
        buf->ohFormat = androidFmtToOhFmt(ctx->halFormat);
    }

    int64_t ts = 0;
    if (ohImgApi().NativeImage_GetTimestamp) {
        ts = ohImgApi().NativeImage_GetTimestamp(ctx->nativeImage);
    }
    if (ts <= 0) {
        struct timespec now{};
        clock_gettime(CLOCK_MONOTONIC, &now);
        ts = static_cast<int64_t>(now.tv_sec) * 1000000000LL + now.tv_nsec;
    }

    jint readerFmt = gImg.readerFormat ? env->GetIntField(thiz, gImg.readerFormat) : ctx->halFormat;

    env->SetLongField(imageObj, gImg.siNativeBuf,
                      static_cast<jlong>(reinterpret_cast<uintptr_t>(buf)));
    env->SetLongField(imageObj, gImg.siTimestamp, ts);
    if (gImg.siDataSpace)   env->SetIntField(imageObj, gImg.siDataSpace, ctx->dataSpace);
    if (gImg.siFormat)      env->SetIntField(imageObj, gImg.siFormat, readerFmt);
    if (gImg.siHalFormat)   env->SetIntField(imageObj, gImg.siHalFormat, ctx->halFormat);
    if (gImg.siTransform)   env->SetIntField(imageObj, gImg.siTransform, 0);
    if (gImg.siScalingMode) env->SetIntField(imageObj, gImg.siScalingMode, 0);

    ctx->acquiredCount++;
    if (!ctx->loggedFirstBuffer) {
        ctx->loggedFirstBuffer = true;
        MBLOGI(kTag, "First ImageReader buffer acquired: %dx%d stride=%d size=%d ohFmt=%d fd=%d ts=%lld",
               buf->width, buf->height, buf->stride, buf->bufSize, buf->ohFormat,
               buf->bh ? buf->bh->fd : -1, (long long)ts);
    }
    return kAcquireSuccess;
}

void JniNativeReleaseImage(JNIEnv* env, jobject thiz, jobject imageObj) {
    ImageReaderCtx* ctx = getReaderCtx(env, thiz);
    AcquiredBuffer* buf = getSurfaceImageBuf(env, imageObj);
    if (!buf) return;
    env->SetLongField(imageObj, gImg.siNativeBuf, 0);

    buf->unmap();
    if (buf->cachedAhb && ohImgApi().AHardwareBuffer_release) {
        ohImgApi().AHardwareBuffer_release(buf->cachedAhb);
        buf->cachedAhb = nullptr;
    }
    if (ctx) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        if (ctx->nativeImage && buf->nwBuf) {
            ohImgApi().NativeImage_ReleaseNativeWindowBuffer(ctx->nativeImage, buf->nwBuf, -1);
        }
        if (ctx->acquiredCount > 0) ctx->acquiredCount--;
    }
    delete buf;
}

jint JniNativeDetachImage(JNIEnv* env, jobject thiz, jobject imageObj, jboolean /*throwIse*/) {
    JniNativeReleaseImage(env, thiz, imageObj);
    return 0;
}

void JniNativeDiscardFreeBuffers(JNIEnv*, jobject) {}

void JniNativeClose(JNIEnv* env, jobject thiz) {
    ImageReaderCtx* ctx = getReaderCtx(env, thiz);
    if (!ctx) return;
    setReaderCtx(env, thiz, nullptr);
    ctx->closed.store(true, std::memory_order_release);

    {
        std::lock_guard<std::mutex> lk(ctx->mu);
        if (ctx->nativeImage) {
            if (ohImgApi().NativeImage_UnsetOnFrameAvailableListener) {
                ohImgApi().NativeImage_UnsetOnFrameAvailableListener(ctx->nativeImage);
            }
            if (ctx->anw && ohImgApi().oh_anw_abandon) {
                ohImgApi().oh_anw_abandon(ctx->anw);
            }
            if (ctx->anw) {
                ohImgApi().oh_anw_release(ctx->anw);
                ctx->anw = nullptr;
            }
            ohImgApi().NativeImage_Destroy(&ctx->nativeImage);
            ctx->nativeImage = nullptr;
        }
        if (ctx->weakThis) {
            env->DeleteGlobalRef(ctx->weakThis);
            ctx->weakThis = nullptr;
        }
    }
    delete ctx;
}

// --- ImageReader$SurfaceImage JNI methods ---

jobjectArray JniSurfaceImageCreatePlanes(JNIEnv* env, jobject thiz,
                                         jint numPlanes, jint readerFormat, jlong /*usage*/) {
    AcquiredBuffer* buf = getSurfaceImageBuf(env, thiz);
    if (!buf) {
        throwIllegalState(env, "Image is already closed");
        return nullptr;
    }

    OH_NativeBuffer_Planes ohPlanes{};
    bool haveOhPlanes = false;

    if (!buf->mappedAddr) {
        void* addr = nullptr;
        if (buf->nb && ohImgApi().NativeBuffer_MapPlanes) {
            int32_t rc = ohImgApi().NativeBuffer_MapPlanes(buf->nb, &addr, &ohPlanes);
            if (rc == 0 && addr && ohPlanes.planeCount > 0) {
                buf->mappedAddr = addr;
                buf->mappedViaOh = true;
                haveOhPlanes = true;
                MBLOGI(kTag, "MapPlanes ok: count=%u p0=(off=%llu rs=%u cs=%u) p1=(off=%llu rs=%u cs=%u)",
                       ohPlanes.planeCount,
                       (unsigned long long)ohPlanes.planes[0].offset,
                       ohPlanes.planes[0].rowStride, ohPlanes.planes[0].columnStride,
                       ohPlanes.planeCount > 1 ? (unsigned long long)ohPlanes.planes[1].offset : 0ULL,
                       ohPlanes.planeCount > 1 ? ohPlanes.planes[1].rowStride : 0U,
                       ohPlanes.planeCount > 1 ? ohPlanes.planes[1].columnStride : 0U);
            }
        }
        if (!buf->mappedAddr && buf->nb && ohImgApi().NativeBuffer_Map) {
            int32_t rc = ohImgApi().NativeBuffer_Map(buf->nb, &addr);
            if (rc == 0 && addr) {
                buf->mappedAddr = addr;
                buf->mappedViaOh = true;
            }
        }
        if (!buf->mappedAddr && buf->bh && buf->bh->fd >= 0 && buf->bh->size > 0) {
            void* m = mmap(nullptr, static_cast<size_t>(buf->bh->size), PROT_READ,
                           MAP_SHARED, buf->bh->fd, 0);
            if (m != MAP_FAILED && m != nullptr) {
                buf->mappedAddr = m;
                buf->mmapLen = static_cast<size_t>(buf->bh->size);
                buf->mappedViaMmap = true;
            }
        }
        if (!buf->mappedAddr && buf->bh && buf->bh->virAddr) {
            buf->mappedAddr = buf->bh->virAddr;
        }
    }

    if (!buf->mappedAddr) {
        throwRuntimeException(env, "Failed to map OH NativeBuffer for ImageReader");
        return nullptr;
    }

    auto* base = static_cast<uint8_t*>(buf->mappedAddr);
    int32_t w = buf->width > 0 ? buf->width : 1;
    int32_t h = buf->height > 0 ? buf->height : 1;
    int32_t stride = buf->stride > 0 ? buf->stride : w;
    size_t totalSize = (buf->bufSize > 0) ? static_cast<size_t>(buf->bufSize)
                                          : static_cast<size_t>(stride) * h * 4;

    int count = std::max<int>(1, numPlanes);
    jobjectArray arr = env->NewObjectArray(count, gImg.planeCls, nullptr);
    if (!arr) return nullptr;

    auto setPlane = [&](int idx, uint8_t* ptr, size_t len, int rowStride, int pixelStride) {
        if (idx >= count) return;
        jobject bb = makeDirectView(env, ptr, len);
        jobject plane = env->NewObject(gImg.planeCls, gImg.planeInit,
                                       thiz, rowStride, pixelStride, bb);
        env->SetObjectArrayElement(arr, idx, plane);
        if (bb) env->DeleteLocalRef(bb);
        if (plane) env->DeleteLocalRef(plane);
    };

    if (count == 3 || readerFormat == 0x23 || buf->ohFormat == kOhFmtYuv420Sp ||
        buf->ohFormat == kOhFmtYvu420Sp || buf->ohFormat == kOhFmtYuv420P ||
        buf->ohFormat == kOhFmtYvu420P) {
        // YUV 4:2:0 3-plane view (Y, U, V).
        if (haveOhPlanes && ohPlanes.planeCount >= 3) {
            for (int i = 0; i < 3; ++i) {
                uint64_t off = ohPlanes.planes[i].offset;
                int rs = static_cast<int>(ohPlanes.planes[i].rowStride);
                int ps = std::max(1, static_cast<int>(ohPlanes.planes[i].columnStride));
                int ph = (i == 0) ? h : (h + 1) / 2;
                size_t len = std::min<size_t>(static_cast<size_t>(rs) * ph,
                                              (off < totalSize) ? (totalSize - off) : 0);
                setPlane(i, base + off, len, rs, ps);
            }
        } else if (haveOhPlanes && ohPlanes.planeCount == 2) {
            // Semi-planar (NV12 / NV21) reported as 2 OH planes.
            bool isNv21 = (buf->ohFormat == kOhFmtYvu420Sp);
            uint64_t yOff = ohPlanes.planes[0].offset;
            int yRs = static_cast<int>(ohPlanes.planes[0].rowStride);
            size_t yLen = std::min<size_t>(static_cast<size_t>(yRs) * h, totalSize - yOff);

            uint64_t uvOff = ohPlanes.planes[1].offset;
            int uvRs = static_cast<int>(ohPlanes.planes[1].rowStride);
            int uvH = (h + 1) / 2;
            size_t uvLen = std::min<size_t>(static_cast<size_t>(uvRs) * uvH,
                                            (uvOff < totalSize) ? (totalSize - uvOff) : 0);
            setPlane(0, base + yOff, yLen, yRs, 1);
            if (!isNv21) {
                setPlane(1, base + uvOff, uvLen, uvRs, 2);
                setPlane(2, base + uvOff + (uvLen > 1 ? 1 : 0),
                         uvLen > 1 ? uvLen - 1 : uvLen, uvRs, 2);
            } else {
                setPlane(1, base + uvOff + (uvLen > 1 ? 1 : 0),
                         uvLen > 1 ? uvLen - 1 : uvLen, uvRs, 2);
                setPlane(2, base + uvOff, uvLen, uvRs, 2);
            }
        } else if (buf->ohFormat == kOhFmtYuv420P || buf->ohFormat == kOhFmtYvu420P) {
            // Planar I420 / YV12.
            bool isYv12 = (buf->ohFormat == kOhFmtYvu420P);
            size_t yLen = static_cast<size_t>(stride) * h;
            int cStride = (stride + 1) / 2;
            size_t cLen = static_cast<size_t>(cStride) * ((h + 1) / 2);
            uint8_t* p1 = base + std::min(yLen, totalSize);
            uint8_t* p2 = base + std::min(yLen + cLen, totalSize);
            setPlane(0, base, std::min(yLen, totalSize), stride, 1);
            setPlane(isYv12 ? 2 : 1, p1, cLen, cStride, 1);
            setPlane(isYv12 ? 1 : 2, p2, cLen, cStride, 1);
        } else {
            // Semi-planar NV12 (default) / NV21 fallback calculation.
            bool isNv21 = (buf->ohFormat == kOhFmtYvu420Sp);
            size_t yLen = static_cast<size_t>(stride) * h;
            size_t uvOff = yLen;
            int uvH = (h + 1) / 2;
            size_t uvLen = std::min<size_t>(static_cast<size_t>(stride) * uvH,
                                            (uvOff < totalSize) ? (totalSize - uvOff) : 0);
            setPlane(0, base, std::min(yLen, totalSize), stride, 1);
            if (!isNv21) {
                setPlane(1, base + uvOff, uvLen, stride, 2);
                setPlane(2, base + uvOff + (uvLen > 1 ? 1 : 0),
                         uvLen > 1 ? uvLen - 1 : uvLen, stride, 2);
            } else {
                setPlane(1, base + uvOff + (uvLen > 1 ? 1 : 0),
                         uvLen > 1 ? uvLen - 1 : uvLen, stride, 2);
                setPlane(2, base + uvOff, uvLen, stride, 2);
            }
        }
    } else {
        // Single-plane packed format (RGBA_8888 / RGBX_8888 / RGB_565).
        int bpp = (buf->ohFormat == kOhFmtRgb565 || readerFormat == 4) ? 2 : 4;
        int rowStride = (stride >= w * bpp) ? stride : (w * bpp);
        size_t len = std::min<size_t>(static_cast<size_t>(rowStride) * h, totalSize);
        setPlane(0, base, len, rowStride, bpp);
    }

    return arr;
}

jint JniSurfaceImageGetWidth(JNIEnv* env, jobject thiz) {
    AcquiredBuffer* buf = getSurfaceImageBuf(env, thiz);
    return buf ? buf->width : 0;
}

jint JniSurfaceImageGetHeight(JNIEnv* env, jobject thiz) {
    AcquiredBuffer* buf = getSurfaceImageBuf(env, thiz);
    return buf ? buf->height : 0;
}

jint JniSurfaceImageGetFormat(JNIEnv* env, jobject thiz, jint readerFormat) {
    AcquiredBuffer* buf = getSurfaceImageBuf(env, thiz);
    if (!buf) return readerFormat;
    if (readerFormat != 0) return readerFormat;
    if (buf->ohFormat == kOhFmtRgba8888) return 1;
    return 0x23;
}

jint JniSurfaceImageGetFenceFd(JNIEnv*, jobject) {
    return -1;
}

jobject JniSurfaceImageGetHardwareBuffer(JNIEnv* env, jobject thiz) {
    AcquiredBuffer* buf = getSurfaceImageBuf(env, thiz);
    if (!buf) {
        return nullptr;
    }
    auto& api = ohImgApi();
    if (!api.HardwareBuffer_createFromAHB) {
        MBLOGE(kTag, "JniSurfaceImageGetHardwareBuffer: HardwareBuffer JNI bridge unavailable");
        return nullptr;
    }
    if (!buf->cachedAhb) {
        uint32_t aospFmt = 0x1;
        uint32_t bpp = 4;
        ohFmtToAospFmtAndBpp(buf->ohFormat, aospFmt, bpp);
        const int32_t w = buf->width > 0 ? buf->width : (buf->owner ? buf->owner->width : 1);
        const int32_t h = buf->height > 0 ? buf->height : (buf->owner ? buf->owner->height : 1);
        uint64_t reqUsage = buf->owner ? (buf->owner->aospUsage & kAospSupportedUsageMask) : 0ULL;
        if (reqUsage == 0ULL) {
            reqUsage = 0x103ULL;  // GPU_SAMPLED_IMAGE | CPU_READ_OFTEN
        }

        // RC-48 Fast zero-copy path: wrap the OH dmabuf BufferHandle in an 'OHGB'
        // native_handle_t understood by mapper.oh.so and clone it via
        // AHardwareBuffer_createFromHandle(CLONE_HANDLE).
        if (api.AHardwareBuffer_createFromHandle && buf->bh && buf->bh->fd >= 0 &&
            buf->bh->size > 0 && w > 0 && h > 0 && buf->stride > 0 &&
            (buf->stride % static_cast<int32_t>(bpp)) == 0) {
            const int32_t stridePixels = buf->stride / static_cast<int32_t>(bpp);
            const uint64_t ohUsage = buf->bh->usage ? buf->bh->usage
                : (kOhUsageCpuRead | kOhUsageCpuWrite | kOhUsageCpuReadOften |
                   kOhUsageHwRender | kOhUsageHwTexture | kOhUsageMemDma);
            const uint64_t bufId = nextOhgbBufferId();
            const int32_t dataSpace = buf->owner ? buf->owner->dataSpace : 0;

            OhGrallocNativeHandle nh{};
            nh.version = 12;  // sizeof(native_handle_t)
            nh.numFds = 1;
            nh.numInts = kOhgbHeaderInts;
            nh.data[0] = buf->bh->fd;
            int32_t* ints = &nh.data[1];
            ints[0]  = kOhgbHandleMagic;
            ints[1]  = kOhgbHandleVersion;
            ints[2]  = w;
            ints[3]  = h;
            ints[4]  = stridePixels;
            ints[5]  = buf->stride;
            ints[6]  = buf->bh->size;
            ints[7]  = buf->ohFormat;
            ints[8]  = static_cast<int32_t>(aospFmt);
            ints[9]  = static_cast<int32_t>(reqUsage & 0xFFFFFFFFu);
            ints[10] = static_cast<int32_t>(reqUsage >> 32);
            ints[11] = static_cast<int32_t>(ohUsage & 0xFFFFFFFFu);
            ints[12] = static_cast<int32_t>(ohUsage >> 32);
            ints[13] = static_cast<int32_t>(bufId & 0xFFFFFFFFu);
            ints[14] = static_cast<int32_t>(bufId >> 32);
            ints[15] = dataSpace;
            ints[16] = 0;  // ohReserveInts
            static const char kName[] = "OhImageReader";
            ints[17] = static_cast<int32_t>(sizeof(kName) - 1);
            memcpy(&ints[18], kName, sizeof(kName) - 1);

            AHardwareBuffer_Desc desc{};
            desc.width = static_cast<uint32_t>(w);
            desc.height = static_cast<uint32_t>(h);
            desc.layers = 1;
            desc.format = aospFmt;
            desc.usage = reqUsage;
            desc.stride = static_cast<uint32_t>(stridePixels);

            AHardwareBuffer* ahb = nullptr;
            int rc = api.AHardwareBuffer_createFromHandle(&desc, &nh, kAhbCreateFromHandleClone, &ahb);
            if (rc == 0 && ahb != nullptr) {
                buf->cachedAhb = ahb;
            } else {
                MBLOGW(kTag, "JniSurfaceImageGetHardwareBuffer: zero-copy createFromHandle rc=%d (%dx%d fmt=0x%x ohFmt=%d) -> alloc fallback",
                       rc, w, h, aospFmt, buf->ohFormat);
            }
        }

        // RC-48 Fallback path: allocate a gralloc AHardwareBuffer and copy mapped pixels.
        if (!buf->cachedAhb && api.AHardwareBuffer_allocate) {
            AHardwareBuffer_Desc desc{};
            desc.width = static_cast<uint32_t>(std::max<int32_t>(1, w));
            desc.height = static_cast<uint32_t>(std::max<int32_t>(1, h));
            desc.layers = 1;
            desc.format = 0x1;  // AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM
            desc.usage = 0x133ULL;  // GPU_SAMPLED_IMAGE | CPU_WRITE_OFTEN | CPU_READ_OFTEN
            AHardwareBuffer* ahb = nullptr;
            int rc = api.AHardwareBuffer_allocate(&desc, &ahb);
            if (rc == 0 && ahb != nullptr) {
                if (api.AHardwareBuffer_lock && api.AHardwareBuffer_unlock &&
                    buf->bh && buf->bh->fd >= 0 && buf->bh->size > 0 && bpp == 4) {
                    void* dst = nullptr;
                    if (api.AHardwareBuffer_lock(ahb, 0x30ULL, -1, nullptr, &dst) == 0 && dst) {
                        void* src = mmap(nullptr, static_cast<size_t>(buf->bh->size), PROT_READ,
                                         MAP_SHARED, buf->bh->fd, 0);
                        if (src != MAP_FAILED && src) {
                            const size_t copyBytes = std::min<size_t>(
                                static_cast<size_t>(buf->bh->size),
                                static_cast<size_t>(desc.width) * desc.height * 4);
                            memcpy(dst, src, copyBytes);
                            munmap(src, static_cast<size_t>(buf->bh->size));
                        }
                        int32_t fence = -1;
                        api.AHardwareBuffer_unlock(ahb, &fence);
                        if (fence >= 0) close(fence);
                    }
                }
                buf->cachedAhb = ahb;
            } else {
                MBLOGE(kTag, "JniSurfaceImageGetHardwareBuffer: AHardwareBuffer_allocate failed rc=%d (%dx%d)",
                       rc, w, h);
            }
        }
    }
    if (!buf->cachedAhb) {
        return nullptr;
    }
    return api.HardwareBuffer_createFromAHB(env, buf->cachedAhb);
}

const JNINativeMethod kReaderMethods[] = {
    {"nativeClassInit", "()V", reinterpret_cast<void*>(JniNativeClassInit)},
    {"nativeInit", "(Ljava/lang/Object;IIIJII)V", reinterpret_cast<void*>(JniNativeInit)},
    {"nativeClose", "()V", reinterpret_cast<void*>(JniNativeClose)},
    {"nativeGetSurface", "()Landroid/view/Surface;", reinterpret_cast<void*>(JniNativeGetSurface)},
    {"nativeImageSetup", "(Landroid/media/Image;)I", reinterpret_cast<void*>(JniNativeImageSetup)},
    {"nativeReleaseImage", "(Landroid/media/Image;)V", reinterpret_cast<void*>(JniNativeReleaseImage)},
    {"nativeDetachImage", "(Landroid/media/Image;Z)I", reinterpret_cast<void*>(JniNativeDetachImage)},
    {"nativeDiscardFreeBuffers", "()V", reinterpret_cast<void*>(JniNativeDiscardFreeBuffers)},
};

const JNINativeMethod kSurfaceImageMethods[] = {
    {"nativeCreatePlanes", "(IIJ)[Landroid/media/ImageReader$SurfaceImage$SurfacePlane;",
     reinterpret_cast<void*>(JniSurfaceImageCreatePlanes)},
    {"nativeGetWidth", "()I", reinterpret_cast<void*>(JniSurfaceImageGetWidth)},
    {"nativeGetHeight", "()I", reinterpret_cast<void*>(JniSurfaceImageGetHeight)},
    {"nativeGetFormat", "(I)I", reinterpret_cast<void*>(JniSurfaceImageGetFormat)},
    {"nativeGetFenceFd", "()I", reinterpret_cast<void*>(JniSurfaceImageGetFenceFd)},
    {"nativeGetHardwareBuffer", "()Landroid/hardware/HardwareBuffer;",
     reinterpret_cast<void*>(JniSurfaceImageGetHardwareBuffer)},
};

}  // namespace

bool registerImageReader(JNIEnv* env) {
    auto cacheGlobal = [&](const char* name) -> jclass {
        jclass local = env->FindClass(name);
        if (!local) {
            if (env->ExceptionCheck()) env->ExceptionClear();
            MBLOGE(kTag, "FindClass(%s) failed", name);
            return nullptr;
        }
        if (env->ExceptionCheck()) env->ExceptionClear();
        jclass g = static_cast<jclass>(env->NewGlobalRef(local));
        env->DeleteLocalRef(local);
        return g;
    };

    gImg.readerCls = cacheGlobal("android/media/ImageReader");
    gImg.siCls = cacheGlobal("android/media/ImageReader$SurfaceImage");
    gImg.planeCls = cacheGlobal("android/media/ImageReader$SurfaceImage$SurfacePlane");
    gImg.surfaceCls = cacheGlobal("android/view/Surface");
    gImg.byteBufferCls = cacheGlobal("java/nio/ByteBuffer");
    gImg.byteOrderCls = cacheGlobal("java/nio/ByteOrder");

    if (!gImg.readerCls || !gImg.siCls || !gImg.planeCls || !gImg.surfaceCls) {
        return false;
    }

    gImg.readerNativeCtx = env->GetFieldID(gImg.readerCls, "mNativeContext", "J");
    gImg.readerFormat = env->GetFieldID(gImg.readerCls, "mFormat", "I");
    gImg.readerPostEvent = env->GetStaticMethodID(gImg.readerCls, "postEventFromNative",
                                                  "(Ljava/lang/Object;)V");

    gImg.siNativeBuf = env->GetFieldID(gImg.siCls, "mNativeBuffer", "J");
    gImg.siTimestamp = env->GetFieldID(gImg.siCls, "mTimestamp", "J");
    gImg.siDataSpace = env->GetFieldID(gImg.siCls, "mDataSpace", "I");
    gImg.siFormat = env->GetFieldID(gImg.siCls, "mFormat", "I");
    gImg.siHalFormat = env->GetFieldID(gImg.siCls, "mHardwareBufferFormat", "I");
    gImg.siTransform = env->GetFieldID(gImg.siCls, "mTransform", "I");
    gImg.siScalingMode = env->GetFieldID(gImg.siCls, "mScalingMode", "I");

    gImg.planeInit = env->GetMethodID(
        gImg.planeCls, "<init>",
        "(Landroid/media/ImageReader$SurfaceImage;IILjava/nio/ByteBuffer;)V");

    gImg.surfaceInit = env->GetMethodID(gImg.surfaceCls, "<init>", "()V");
    gImg.surfaceNativeObj = env->GetFieldID(gImg.surfaceCls, "mNativeObject", "J");

    gImg.bbOrder = env->GetMethodID(gImg.byteBufferCls, "order",
                                    "(Ljava/nio/ByteOrder;)Ljava/nio/ByteBuffer;");
    gImg.boNativeOrder = env->GetStaticMethodID(gImg.byteOrderCls, "nativeOrder",
                                                "()Ljava/nio/ByteOrder;");

    if (env->ExceptionCheck()) env->ExceptionClear();

    jint rc1 = env->RegisterNatives(gImg.readerCls, kReaderMethods,
                                    static_cast<jint>(sizeof(kReaderMethods) / sizeof(kReaderMethods[0])));
    jint rc2 = env->RegisterNatives(gImg.siCls, kSurfaceImageMethods,
                                    static_cast<jint>(sizeof(kSurfaceImageMethods) / sizeof(kSurfaceImageMethods[0])));
    if (rc1 != JNI_OK || rc2 != JNI_OK) {
        MBLOGE(kTag, "RegisterNatives(ImageReader) failed: rc1=%d rc2=%d", rc1, rc2);
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    return true;
}

}  // namespace oh_media
