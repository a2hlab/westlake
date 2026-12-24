// ============================================================================
// glue_image.c -- EGLImageKHR native-buffer translation for the Mali/Mesa EGL
// glue (r5e: EGL_NATIVE_BUFFER_ANDROID -> EGL_LINUX_DMA_BUF_EXT).
//
// AOSP apps and middleware (libpag/tgfx, Skia HardwareBitmapUploader, CameraX,
// ExoPlayer, Flutter) allocate AHardwareBuffer via our Gralloc5 adapter
// (oh_allocator_service.cpp, backed by an OH SurfaceBuffer dmabuf fd in the
// 'OHGB' native_handle encoding) and bind it to GL via:
//   EGLClientBuffer cb = eglGetNativeClientBufferANDROID(ahb);
//   EGLImageKHR img = eglCreateImageKHR(dpy, EGL_NO_CONTEXT,
//                                       EGL_NATIVE_BUFFER_ANDROID, cb, attrs);
//
// OH's libEGL_mesa.so implements EGL_EXT_image_dma_buf_import and
// EGL_OHOS_image_native_buffer, not EGL_NATIVE_BUFFER_ANDROID (0x3140), so
// forwarding 0x3140 raw fails with EGL_BAD_PARAMETER and causes tgfx/libpag
// (NetShort) to fail render-target creation and crash.
//
// Here we intercept eglCreateImageKHR when target == EGL_NATIVE_BUFFER_ANDROID:
//   - Verify buffer is an AOSP ANativeWindowBuffer (magic '_bfr', version ==
//     sizeof(ANativeWindowBuffer)) carrying our 'OHGB' dmabuf native_handle.
//   - Translate the OH pixel format + stride + plane layout to
//     EGL_LINUX_DMA_BUF_EXT attributes and invoke the underlying driver's
//     eglCreateImageKHR(dpy, EGL_NO_CONTEXT, EGL_LINUX_DMA_BUF_EXT, NULL, ...).
//   - Per EGL_EXT_image_dma_buf_import, the driver dups the dmabuf fd and does
//     not take ownership of the caller's fd.
//   - Any other target (e.g., EGL_NATIVE_BUFFER_OHOS, EGL_LINUX_DMA_BUF_EXT,
//     EGL_GL_TEXTURE_2D_KHR) is forwarded untouched to the driver slot.
// ============================================================================
#define EGL_EGLEXT_PROTOTYPES

#include <EGL/egl.h>
#include <EGL/eglext.h>

#include <stddef.h>
#include <stdint.h>

#include <cutils/native_handle.h>
#include <nativebase/nativebase.h>

#include "glue_slots.h"
#include "glue_diag.h"

#define GLUE_LOGI(...) glue_log(GLUE_LV_INFO, __VA_ARGS__)
#define GLUE_LOGW(...) glue_log(GLUE_LV_WARN, __VA_ARGS__)
#define GLUE_LOGE(...) glue_log(GLUE_LV_ERROR, __VA_ARGS__)

#ifndef EGL_NATIVE_BUFFER_ANDROID
#define EGL_NATIVE_BUFFER_ANDROID 0x3140
#endif
#ifndef EGL_IMAGE_PRESERVED_KHR
#define EGL_IMAGE_PRESERVED_KHR 0x30D2
#endif
#ifndef EGL_LINUX_DMA_BUF_EXT
#define EGL_LINUX_DMA_BUF_EXT 0x3270
#endif
#ifndef EGL_LINUX_DRM_FOURCC_EXT
#define EGL_LINUX_DRM_FOURCC_EXT 0x3271
#endif
#ifndef EGL_DMA_BUF_PLANE0_FD_EXT
#define EGL_DMA_BUF_PLANE0_FD_EXT 0x3272
#endif
#ifndef EGL_DMA_BUF_PLANE0_OFFSET_EXT
#define EGL_DMA_BUF_PLANE0_OFFSET_EXT 0x3273
#endif
#ifndef EGL_DMA_BUF_PLANE0_PITCH_EXT
#define EGL_DMA_BUF_PLANE0_PITCH_EXT 0x3274
#endif
#ifndef EGL_DMA_BUF_PLANE1_FD_EXT
#define EGL_DMA_BUF_PLANE1_FD_EXT 0x3275
#endif
#ifndef EGL_DMA_BUF_PLANE1_OFFSET_EXT
#define EGL_DMA_BUF_PLANE1_OFFSET_EXT 0x3276
#endif
#ifndef EGL_DMA_BUF_PLANE1_PITCH_EXT
#define EGL_DMA_BUF_PLANE1_PITCH_EXT 0x3277
#endif
#ifndef EGL_DMA_BUF_PLANE2_FD_EXT
#define EGL_DMA_BUF_PLANE2_FD_EXT 0x3278
#endif
#ifndef EGL_DMA_BUF_PLANE2_OFFSET_EXT
#define EGL_DMA_BUF_PLANE2_OFFSET_EXT 0x3279
#endif
#ifndef EGL_DMA_BUF_PLANE2_PITCH_EXT
#define EGL_DMA_BUF_PLANE2_PITCH_EXT 0x327A
#endif
#ifndef EGL_PROTECTED_CONTENT_EXT
#define EGL_PROTECTED_CONTENT_EXT 0x32C0
#endif

// Mirror of oh_gralloc_format.h handle encoding (machine-verified against
// oh_gralloc_format.h/cpp in host_r5e_zoom_eglimage_installd_test.py).
#define OHGB_HANDLE_MAGIC        0x4F484742  // 'OHGB'
#define OHGB_HANDLE_VERSION      1
#define OHGB_INT_MAGIC           0
#define OHGB_INT_VERSION         1
#define OHGB_INT_WIDTH           2
#define OHGB_INT_HEIGHT          3
#define OHGB_INT_STRIDE_PIXELS   4
#define OHGB_INT_STRIDE_BYTES    5
#define OHGB_INT_SIZE            6
#define OHGB_INT_OH_FORMAT       7
#define OHGB_INT_OH_RESERVE_INTS 16
#define OHGB_INT_NAME_LEN        17
#define OHGB_NAME_MAX_BYTES      127
#define OHGB_HEADER_INTS         50          // 18 + 32

// OH GraphicPixelFormat values (matching oh_gralloc_format.h).
#define OHGB_FMT_RGB_565         3
#define OHGB_FMT_RGBX_8888       11
#define OHGB_FMT_RGBA_8888       12
#define OHGB_FMT_RGB_888         13
#define OHGB_FMT_BGRA_8888       20
#define OHGB_FMT_YCBCR_420_SP    24
#define OHGB_FMT_YCRCB_420_SP    25
#define OHGB_FMT_YCRCB_420_P     29
#define OHGB_FMT_RGBA_1010102    34
#define OHGB_FMT_YCBCR_P010      35
#define OHGB_FMT_BLOB            38
#define OHGB_FMT_RGBA16_FLOAT    39

#define OHGB_FOURCC(a, b, c, d) \
    ((uint32_t)(uint8_t)(a) | ((uint32_t)(uint8_t)(b) << 8) | \
     ((uint32_t)(uint8_t)(c) << 16) | ((uint32_t)(uint8_t)(d) << 24))

typedef EGLImageKHR (*fn_createImageKHR_t)(EGLDisplay, EGLContext, EGLenum,
                                           EGLClientBuffer, const EGLint *);
#ifdef GLUE_SLOT_eglCreateImage
typedef EGLImage (*fn_createImage_t)(EGLDisplay, EGLContext, EGLenum,
                                     EGLClientBuffer, const EGLAttrib *);
#endif

__attribute__((visibility("hidden"))) extern void glue_set_error(EGLint error);
__attribute__((visibility("hidden"))) extern void glue_clear_error(void);

struct ohgb_decoded {
    int fd;
    int32_t width;
    int32_t height;
    int32_t stride_bytes;
    int32_t size;
    int32_t oh_format;
};

static int glue_is_aosp_anwb(const struct ANativeWindowBuffer *buf)
{
    return buf != NULL &&
           buf->common.magic == (int)ANDROID_NATIVE_BUFFER_MAGIC &&
           buf->common.version == (int)sizeof(struct ANativeWindowBuffer);
}

static int glue_decode_ohgb(const native_handle_t *h, struct ohgb_decoded *out)
{
    const int32_t *ints;
    int32_t reserve_ints;
    int32_t name_len;

    if (h == NULL || h->numFds < 1 || h->numInts < OHGB_HEADER_INTS) {
        return 0;
    }
    if (h->data[0] < 0) {
        return 0;
    }
    ints = &h->data[h->numFds];
    if (ints[OHGB_INT_MAGIC] != OHGB_HANDLE_MAGIC ||
        ints[OHGB_INT_VERSION] != OHGB_HANDLE_VERSION) {
        return 0;
    }
    reserve_ints = ints[OHGB_INT_OH_RESERVE_INTS];
    if (reserve_ints < 0 || h->numInts != OHGB_HEADER_INTS + reserve_ints) {
        return 0;
    }
    name_len = ints[OHGB_INT_NAME_LEN];
    if (name_len < 0 || name_len > OHGB_NAME_MAX_BYTES) {
        return 0;
    }
    out->fd = h->data[0];
    out->width = ints[OHGB_INT_WIDTH];
    out->height = ints[OHGB_INT_HEIGHT];
    out->stride_bytes = ints[OHGB_INT_STRIDE_BYTES];
    out->size = ints[OHGB_INT_SIZE];
    out->oh_format = ints[OHGB_INT_OH_FORMAT];
    return out->width > 0 && out->height > 0 && out->stride_bytes > 0 && out->size > 0;
}

static uint32_t glue_oh_format_to_fourcc(int32_t oh_format, int *out_planes)
{
    switch (oh_format) {
    case OHGB_FMT_RGBA_8888:    *out_planes = 1; return OHGB_FOURCC('A', 'B', '2', '4');
    case OHGB_FMT_RGBX_8888:    *out_planes = 1; return OHGB_FOURCC('X', 'B', '2', '4');
    case OHGB_FMT_RGB_888:      *out_planes = 1; return OHGB_FOURCC('B', 'G', '2', '4');
    case OHGB_FMT_RGB_565:      *out_planes = 1; return OHGB_FOURCC('R', 'G', '1', '6');
    case OHGB_FMT_BGRA_8888:    *out_planes = 1; return OHGB_FOURCC('A', 'R', '2', '4');
    case OHGB_FMT_RGBA16_FLOAT: *out_planes = 1; return OHGB_FOURCC('A', 'B', '4', 'H');
    case OHGB_FMT_RGBA_1010102: *out_planes = 1; return OHGB_FOURCC('A', 'B', '3', '0');
    case OHGB_FMT_BLOB:         *out_planes = 1; return OHGB_FOURCC('R', '8', ' ', ' ');
    case OHGB_FMT_YCBCR_420_SP: *out_planes = 2; return OHGB_FOURCC('N', 'V', '1', '2');
    case OHGB_FMT_YCRCB_420_SP: *out_planes = 2; return OHGB_FOURCC('N', 'V', '2', '1');
    case OHGB_FMT_YCBCR_P010:   *out_planes = 2; return OHGB_FOURCC('P', '0', '1', '0');
    case OHGB_FMT_YCRCB_420_P:  *out_planes = 3; return OHGB_FOURCC('Y', 'V', '1', '2');
    default:                    *out_planes = 0; return 0;
    }
}

static int64_t glue_align_up(int64_t v, int64_t a)
{
    return ((v + a - 1) / a) * a;
}

// Recover YUV luma row alignment using the exact same rules as oh_mapper.cpp.
static int glue_recover_yuv_luma_rows(const struct ohgb_decoded *d, int planar,
                                      int64_t *out_luma_rows, int64_t *out_chroma_stride)
{
    static const int64_t kAligns[] = { 1, 2, 16, 32, 64 };
    const int64_t page = 4096;
    const int64_t s = d->stride_bytes;
    const int64_t h = d->height;
    const int64_t size_rounded = glue_align_up(d->size, page);
    const int64_t chroma_stride = planar ? glue_align_up(s / 2, 16) : s;
    int found = 0;
    int64_t matched = 0;
    size_t i;

    for (i = 0; i < sizeof(kAligns) / sizeof(kAligns[0]); i++) {
        const int64_t rows = glue_align_up(h, kAligns[i]);
        const int64_t chroma_rows = (rows + 1) / 2;
        const int64_t total = s * rows + (planar ? 2 * chroma_stride * chroma_rows
                                                 : s * chroma_rows);
        if (total == d->size || glue_align_up(total, page) == size_rounded) {
            if (found && matched != rows) {
                return 0;  // ambiguous
            }
            found = 1;
            matched = rows;
        }
    }
    if (!found) {
        return 0;
    }
    *out_luma_rows = matched;
    *out_chroma_stride = chroma_stride;
    return 1;
}

static int g_dmabuf_image_logged;

EGLAPI EGLImageKHR EGLAPIENTRY eglCreateImageKHR(EGLDisplay dpy, EGLContext ctx,
                                                 EGLenum target, EGLClientBuffer buffer,
                                                 const EGLint *attrib_list)
{
    fn_createImageKHR_t fn = (fn_createImageKHR_t)g_mali_slots[GLUE_SLOT_eglCreateImageKHR];
    const struct ANativeWindowBuffer *anwb;
    struct ohgb_decoded d;
    int planes = 0;
    uint32_t fourcc;
    EGLint attribs[32];
    int n = 0;
    EGLint protected_val = -1;
    EGLImageKHR img;

    glue_clear_error();

    if (target != EGL_NATIVE_BUFFER_ANDROID) {
        return fn(dpy, ctx, target, buffer, attrib_list);
    }

    // Per EGL_ANDROID_image_native_buffer, ctx must be EGL_NO_CONTEXT.
    if (ctx != EGL_NO_CONTEXT) {
        glue_set_error(EGL_BAD_CONTEXT);
        return EGL_NO_IMAGE_KHR;
    }

    anwb = (const struct ANativeWindowBuffer *)buffer;
    if (!glue_is_aosp_anwb(anwb)) {
        GLUE_LOGE("eglCreateImageKHR(EGL_NATIVE_BUFFER_ANDROID): buffer=%p is not an AOSP "
                  "ANativeWindowBuffer -> EGL_BAD_PARAMETER", (const void *)buffer);
        glue_set_error(EGL_BAD_PARAMETER);
        return EGL_NO_IMAGE_KHR;
    }

    // Validate caller attributes: EGL_IMAGE_PRESERVED_KHR is inherent to dmabuf import
    // and rejected by Mesa on EGL_LINUX_DMA_BUF_EXT; forward EGL_PROTECTED_CONTENT_EXT.
    if (attrib_list != NULL) {
        int i;
        for (i = 0; i < 64 && attrib_list[i] != EGL_NONE; i += 2) {
            EGLint k = attrib_list[i];
            EGLint v = attrib_list[i + 1];
            if (k == EGL_IMAGE_PRESERVED_KHR) {
                if (v != EGL_TRUE && v != EGL_FALSE) {
                    glue_set_error(EGL_BAD_PARAMETER);
                    return EGL_NO_IMAGE_KHR;
                }
            } else if (k == EGL_PROTECTED_CONTENT_EXT) {
                if (v != EGL_TRUE && v != EGL_FALSE) {
                    glue_set_error(EGL_BAD_PARAMETER);
                    return EGL_NO_IMAGE_KHR;
                }
                protected_val = v;
            }
        }
    }

    if (!glue_decode_ohgb(anwb->handle, &d)) {
        GLUE_LOGE("eglCreateImageKHR(EGL_NATIVE_BUFFER_ANDROID): handle=%p is not an OHGB "
                  "dmabuf handle (w=%d h=%d fmt=%d) -> EGL_BAD_PARAMETER",
                  (const void *)anwb->handle, anwb->width, anwb->height, anwb->format);
        glue_set_error(EGL_BAD_PARAMETER);
        return EGL_NO_IMAGE_KHR;
    }

    fourcc = glue_oh_format_to_fourcc(d.oh_format, &planes);
    if (fourcc == 0 || planes <= 0) {
        GLUE_LOGE("eglCreateImageKHR(EGL_NATIVE_BUFFER_ANDROID): unsupported oh_format=%d "
                  "(%dx%d stride=%d) -> EGL_BAD_PARAMETER",
                  (int)d.oh_format, (int)d.width, (int)d.height, (int)d.stride_bytes);
        glue_set_error(EGL_BAD_PARAMETER);
        return EGL_NO_IMAGE_KHR;
    }

    attribs[n++] = EGL_WIDTH;
    attribs[n++] = (EGLint)d.width;
    attribs[n++] = EGL_HEIGHT;
    attribs[n++] = (EGLint)d.height;
    attribs[n++] = EGL_LINUX_DRM_FOURCC_EXT;
    attribs[n++] = (EGLint)fourcc;
    attribs[n++] = EGL_DMA_BUF_PLANE0_FD_EXT;
    attribs[n++] = (EGLint)d.fd;
    attribs[n++] = EGL_DMA_BUF_PLANE0_OFFSET_EXT;
    attribs[n++] = 0;
    attribs[n++] = EGL_DMA_BUF_PLANE0_PITCH_EXT;
    attribs[n++] = (EGLint)d.stride_bytes;

    if (planes >= 2) {
        int64_t luma_rows = 0;
        int64_t chroma_stride = 0;
        const int planar = (planes == 3);
        int64_t plane1_off;

        if (!glue_recover_yuv_luma_rows(&d, planar, &luma_rows, &chroma_stride)) {
            GLUE_LOGE("eglCreateImageKHR(EGL_NATIVE_BUFFER_ANDROID): cannot recover YUV "
                      "plane layout for oh_format=%d %dx%d stride=%d size=%d -> EGL_BAD_PARAMETER",
                      (int)d.oh_format, (int)d.width, (int)d.height, (int)d.stride_bytes,
                      (int)d.size);
            glue_set_error(EGL_BAD_PARAMETER);
            return EGL_NO_IMAGE_KHR;
        }
        plane1_off = (int64_t)d.stride_bytes * luma_rows;
        attribs[n++] = EGL_DMA_BUF_PLANE1_FD_EXT;
        attribs[n++] = (EGLint)d.fd;
        attribs[n++] = EGL_DMA_BUF_PLANE1_OFFSET_EXT;
        attribs[n++] = (EGLint)plane1_off;
        attribs[n++] = EGL_DMA_BUF_PLANE1_PITCH_EXT;
        attribs[n++] = (EGLint)chroma_stride;

        if (planes == 3) {
            int64_t chroma_rows = (luma_rows + 1) / 2;
            int64_t plane2_off = plane1_off + chroma_stride * chroma_rows;
            attribs[n++] = EGL_DMA_BUF_PLANE2_FD_EXT;
            attribs[n++] = (EGLint)d.fd;
            attribs[n++] = EGL_DMA_BUF_PLANE2_OFFSET_EXT;
            attribs[n++] = (EGLint)plane2_off;
            attribs[n++] = EGL_DMA_BUF_PLANE2_PITCH_EXT;
            attribs[n++] = (EGLint)chroma_stride;
        }
    }

    if (protected_val >= 0) {
        attribs[n++] = EGL_PROTECTED_CONTENT_EXT;
        attribs[n++] = protected_val;
    }
    attribs[n++] = EGL_NONE;

    img = fn(dpy, EGL_NO_CONTEXT, EGL_LINUX_DMA_BUF_EXT, (EGLClientBuffer)NULL, attribs);
    if (img == EGL_NO_IMAGE_KHR) {
        GLUE_LOGE("eglCreateImageKHR(EGL_NATIVE_BUFFER_ANDROID -> DMA_BUF): failed "
                  "(fd=%d %dx%d stride=%d oh_fmt=%d fourcc=0x%08x planes=%d)",
                  d.fd, (int)d.width, (int)d.height, (int)d.stride_bytes,
                  (int)d.oh_format, (unsigned)fourcc, planes);
    } else if (!g_dmabuf_image_logged) {
        g_dmabuf_image_logged = 1;
        GLUE_LOGI("r5e eglCreateImageKHR(EGL_NATIVE_BUFFER_ANDROID -> DMA_BUF): ok "
                  "(%dx%d stride=%d oh_fmt=%d fourcc=0x%08x planes=%d)",
                  (int)d.width, (int)d.height, (int)d.stride_bytes,
                  (int)d.oh_format, (unsigned)fourcc, planes);
    }
    return img;
}

#ifdef GLUE_SLOT_eglCreateImage
EGLAPI EGLImage EGLAPIENTRY eglCreateImage(EGLDisplay dpy, EGLContext ctx,
                                           EGLenum target, EGLClientBuffer buffer,
                                           const EGLAttrib *attrib_list)
{
    fn_createImage_t fn = (fn_createImage_t)g_mali_slots[GLUE_SLOT_eglCreateImage];
    EGLint int_attrs[66];
    int n = 0;

    if (target != EGL_NATIVE_BUFFER_ANDROID) {
        glue_clear_error();
        return fn(dpy, ctx, target, buffer, attrib_list);
    }
    if (attrib_list != NULL) {
        int i;
        for (i = 0; i < 64 && attrib_list[i] != EGL_NONE; i += 2) {
            int_attrs[n++] = (EGLint)attrib_list[i];
            int_attrs[n++] = (EGLint)attrib_list[i + 1];
        }
    }
    int_attrs[n++] = EGL_NONE;
    return (EGLImage)eglCreateImageKHR(dpy, ctx, target, buffer, int_attrs);
}
#endif
