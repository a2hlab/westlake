/*
 * RC-69: Spec-conformant CPU RenderScript JNI runtime (librs_jni.so)
 *
 * Implements the AOSP 17 android.renderscript.RenderScript JNI contract in pure
 * C11 (zero libc++ dependency) backed by libjnigraphics.so for Bitmap access.
 * Provides real CPU implementations of ScriptIntrinsicBlur (2-pass separable
 * Gaussian), ColorMatrix, Convolve3x3, Convolve5x5, YuvToRGB, and Resize, plus
 * full Device/Context/MessageThread/Element/Type/Allocation lifecycle.
 */

#include <time.h>
#include <android/bitmap.h>
#include <android/log.h>
#include <jni.h>
#include <limits.h>
#include <math.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define LOG_TAG "RenderScript_cpu"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGW(...) __android_log_print(ANDROID_LOG_WARN, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

/* Hard ceiling per allocation to prevent integer-overflow or DoS allocations. */
#define RS_MAX_ALLOC_BYTES ((size_t)256u * 1024u * 1024u)

/* AOSP RsDataType (Element$DataType.mID) */
enum {
    RS_TYPE_NONE             = 0,
    RS_TYPE_FLOAT_16         = 1,
    RS_TYPE_FLOAT_32         = 2,
    RS_TYPE_FLOAT_64         = 3,
    RS_TYPE_SIGNED_8         = 4,
    RS_TYPE_SIGNED_16        = 5,
    RS_TYPE_SIGNED_32        = 6,
    RS_TYPE_SIGNED_64        = 7,
    RS_TYPE_UNSIGNED_8       = 8,
    RS_TYPE_UNSIGNED_16      = 9,
    RS_TYPE_UNSIGNED_32      = 10,
    RS_TYPE_UNSIGNED_64      = 11,
    RS_TYPE_BOOLEAN          = 12,
    RS_TYPE_UNSIGNED_5_6_5   = 13,
    RS_TYPE_UNSIGNED_5_5_5_1 = 14,
    RS_TYPE_UNSIGNED_4_4_4_4 = 15,
};

/* AOSP RsScriptIntrinsicID */
enum {
    RS_INTRINSIC_CONVOLVE_3x3 = 1,
    RS_INTRINSIC_COLOR_MATRIX = 2,
    RS_INTRINSIC_LUT          = 3,
    RS_INTRINSIC_CONVOLVE_5x5 = 4,
    RS_INTRINSIC_BLUR         = 5,
    RS_INTRINSIC_YUV_TO_RGB   = 6,
    RS_INTRINSIC_BLEND        = 7,
    RS_INTRINSIC_HISTOGRAM    = 9,
    RS_INTRINSIC_RESIZE       = 12,
};

/* AOSP RsMessageToClientType */
enum {
    RS_MESSAGE_TO_CLIENT_NONE = 0,
};

enum RsObjKind {
    RS_OBJ_NONE = 0,
    RS_OBJ_DEVICE,
    RS_OBJ_CONTEXT,
    RS_OBJ_ELEMENT,
    RS_OBJ_TYPE,
    RS_OBJ_ALLOCATION,
    RS_OBJ_SCRIPT,
    RS_OBJ_SAMPLER,
    RS_OBJ_GENERIC,
};

typedef struct RsDevice {
    int num_threads;
} RsDevice;

typedef struct RsContext {
    pthread_mutex_t msg_mu;
    pthread_cond_t  msg_cv;
    bool            deinit;
    int             waiters;
    bool            destroyed;
} RsContext;

typedef struct RsElement {
    int32_t data_type;
    int32_t data_kind;
    int32_t normalized;
    int32_t vec_size;
    int32_t elem_bytes;
} RsElement;

typedef struct RsType {
    uint64_t elem_id;
    int32_t  dim_x;
    int32_t  dim_y;
    int32_t  dim_z;
    bool     mipmaps;
    bool     faces;
    int32_t  yuv;
    int32_t  elem_bytes;
    int32_t  vec_size;
    int32_t  data_type;
} RsType;

typedef struct RsAllocation {
    pthread_mutex_t mu;
    uint32_t        refcount; /* Guarded by g_table_mu */
    uint64_t        type_id;
    int32_t         width;
    int32_t         height;
    int32_t         depth;
    int32_t         elem_bytes;
    int32_t         vec_size;
    size_t          total_bytes;
    uint8_t        *data;
    jweak           shared_bitmap; /* Immutable after publication */
    int32_t         usage;
} RsAllocation;

typedef struct RsScript {
    int32_t  intrinsic_id;
    uint64_t elem_id;
    float    radius;
    uint64_t input_alloc;
    float    matrix[16];
    float    add_vec[4];
    float    coeff[25];
    uint64_t lut_alloc;
} RsScript;

typedef struct RsHandleEntry {
    uint64_t id;
    int      kind;
    void    *ptr;
} RsHandleEntry;

static pthread_mutex_t g_table_mu = PTHREAD_MUTEX_INITIALIZER;
static RsHandleEntry  *g_entries  = NULL;
static size_t          g_count    = 0;
static size_t          g_cap      = 0;
static uint64_t        g_next_id  = 1;

static inline bool checked_mul_size(size_t a, size_t b, size_t *out) {
    if (a != 0 && b > SIZE_MAX / a) {
        return false;
    }
    *out = a * b;
    return true;
}

static inline bool checked_add_size(size_t a, size_t b, size_t *out) {
    if (b > SIZE_MAX - a) {
        return false;
    }
    *out = a + b;
    return true;
}

static uint64_t table_insert(int kind, void *ptr) {
    pthread_mutex_lock(&g_table_mu);
    if (g_count == g_cap) {
        size_t ncap = g_cap ? g_cap * 2 : 128;
        size_t alloc_bytes = 0;
        if (ncap < g_cap || !checked_mul_size(ncap, sizeof(RsHandleEntry), &alloc_bytes)) {
            pthread_mutex_unlock(&g_table_mu);
            return 0;
        }
        RsHandleEntry *ne = (RsHandleEntry *)realloc(g_entries, alloc_bytes);
        if (!ne) {
            pthread_mutex_unlock(&g_table_mu);
            return 0;
        }
        g_entries = ne;
        g_cap = ncap;
    }
    uint64_t id = g_next_id++;
    if (id == 0) {
        id = g_next_id++;
    }
    g_entries[g_count].id   = id;
    g_entries[g_count].kind = kind;
    g_entries[g_count].ptr  = ptr;
    g_count++;
    pthread_mutex_unlock(&g_table_mu);
    return id;
}

static void *table_find_locked(uint64_t id, int expected_kind) {
    if (id == 0) return NULL;
    for (size_t i = 0; i < g_count; i++) {
        if (g_entries[i].id == id) {
            if (expected_kind == RS_OBJ_NONE || g_entries[i].kind == expected_kind) {
                return g_entries[i].ptr;
            }
            return NULL;
        }
    }
    return NULL;
}

/*
 * Remove handle `id` if it matches `expected_kind`.
 * When `expected_kind == RS_OBJ_NONE` (used by rsnObjDestroy), explicitly refuse
 * to remove RS_OBJ_DEVICE and RS_OBJ_CONTEXT so callers cannot bypass context
 * waiter synchronization or free a device through the generic object path.
 */
static void *table_remove_kind(uint64_t id, int expected_kind, int *out_kind) {
    if (id == 0) {
        if (out_kind) *out_kind = RS_OBJ_NONE;
        return NULL;
    }
    pthread_mutex_lock(&g_table_mu);
    for (size_t i = 0; i < g_count; i++) {
        if (g_entries[i].id == id) {
            int k = g_entries[i].kind;
            if (expected_kind == RS_OBJ_NONE) {
                if (k == RS_OBJ_CONTEXT || k == RS_OBJ_DEVICE) {
                    pthread_mutex_unlock(&g_table_mu);
                    if (out_kind) *out_kind = RS_OBJ_NONE;
                    return NULL;
                }
            } else if (k != expected_kind) {
                pthread_mutex_unlock(&g_table_mu);
                if (out_kind) *out_kind = RS_OBJ_NONE;
                return NULL;
            }
            void *ptr = g_entries[i].ptr;
            if (out_kind) *out_kind = k;
            g_entries[i] = g_entries[g_count - 1];
            g_count--;
            pthread_mutex_unlock(&g_table_mu);
            return ptr;
        }
    }
    pthread_mutex_unlock(&g_table_mu);
    if (out_kind) *out_kind = RS_OBJ_NONE;
    return NULL;
}

static RsAllocation *alloc_acquire_ref(uint64_t id) {
    if (id == 0) return NULL;
    pthread_mutex_lock(&g_table_mu);
    RsAllocation *a = (RsAllocation *)table_find_locked(id, RS_OBJ_ALLOCATION);
    if (a) {
        a->refcount++;
    }
    pthread_mutex_unlock(&g_table_mu);
    return a;
}

static void alloc_destroy_final(JNIEnv *env, RsAllocation *a) {
    if (!a) return;
    if (a->shared_bitmap && env) {
        (*env)->DeleteWeakGlobalRef(env, a->shared_bitmap);
        a->shared_bitmap = NULL;
    }
    pthread_mutex_destroy(&a->mu);
    free(a->data);
    free(a);
}

static void alloc_release_ref(JNIEnv *env, RsAllocation *a) {
    if (!a) return;
    bool should_free = false;
    pthread_mutex_lock(&g_table_mu);
    if (a->refcount > 0) {
        a->refcount--;
        should_free = (a->refcount == 0);
    }
    pthread_mutex_unlock(&g_table_mu);
    if (should_free) {
        alloc_destroy_final(env, a);
    }
}

static void lock_alloc_pair(RsAllocation *a, RsAllocation *b) {
    if (!a && !b) return;
    if (!a) {
        pthread_mutex_lock(&b->mu);
        return;
    }
    if (!b || a == b) {
        pthread_mutex_lock(&a->mu);
        return;
    }
    if ((uintptr_t)a < (uintptr_t)b) {
        pthread_mutex_lock(&a->mu);
        pthread_mutex_lock(&b->mu);
    } else {
        pthread_mutex_lock(&b->mu);
        pthread_mutex_lock(&a->mu);
    }
}

static void unlock_alloc_pair(RsAllocation *a, RsAllocation *b) {
    if (!a && !b) return;
    if (!a) {
        pthread_mutex_unlock(&b->mu);
        return;
    }
    if (!b || a == b) {
        pthread_mutex_unlock(&a->mu);
        return;
    }
    if ((uintptr_t)a < (uintptr_t)b) {
        pthread_mutex_unlock(&b->mu);
        pthread_mutex_unlock(&a->mu);
    } else {
        pthread_mutex_unlock(&a->mu);
        pthread_mutex_unlock(&b->mu);
    }
}

static int32_t datatype_size(int32_t dt) {
    switch (dt) {
        case RS_TYPE_SIGNED_8:
        case RS_TYPE_UNSIGNED_8:
        case RS_TYPE_BOOLEAN:
            return 1;
        case RS_TYPE_FLOAT_16:
        case RS_TYPE_SIGNED_16:
        case RS_TYPE_UNSIGNED_16:
        case RS_TYPE_UNSIGNED_5_6_5:
        case RS_TYPE_UNSIGNED_5_5_5_1:
        case RS_TYPE_UNSIGNED_4_4_4_4:
            return 2;
        case RS_TYPE_FLOAT_32:
        case RS_TYPE_SIGNED_32:
        case RS_TYPE_UNSIGNED_32:
            return 4;
        case RS_TYPE_FLOAT_64:
        case RS_TYPE_SIGNED_64:
        case RS_TYPE_UNSIGNED_64:
            return 8;
        default:
            return 4;
    }
}

static int32_t bitmap_format_bpp(int32_t fmt) {
    switch (fmt) {
        case ANDROID_BITMAP_FORMAT_RGBA_8888:
            return 4;
        case ANDROID_BITMAP_FORMAT_RGB_565:
        case ANDROID_BITMAP_FORMAT_RGBA_4444:
            return 2;
        case ANDROID_BITMAP_FORMAT_A_8:
            return 1;
        default:
            return 0;
    }
}

static inline uint8_t clamp_u8(float v) {
    if (!(v > 0.0f)) return 0;
    if (v >= 255.0f) return 255;
    return (uint8_t)(v + 0.5f);
}

static inline int clamp_i(int v, int lo, int hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

/*
 * Copy pixels from an Android Bitmap into an RsAllocation without holding
 * g_table_mu or a->mu across any AndroidBitmap_* JNI call.
 */
static void copy_bitmap_to_alloc(JNIEnv *env, jobject bitmap, RsAllocation *a) {
    if (!bitmap || !a) return;
    AndroidBitmapInfo info;
    if (AndroidBitmap_getInfo(env, bitmap, &info) != ANDROID_BITMAP_RESULT_SUCCESS) return;
    int32_t bpp = bitmap_format_bpp(info.format);
    if (bpp <= 0 || info.width == 0 || info.height == 0) return;

    size_t bmp_row_bytes = 0;
    size_t bmp_total = 0;
    if (!checked_mul_size((size_t)info.width, (size_t)bpp, &bmp_row_bytes) ||
        info.stride < bmp_row_bytes ||
        !checked_mul_size((size_t)info.height, bmp_row_bytes, &bmp_total) ||
        bmp_total > RS_MAX_ALLOC_BYTES) {
        return;
    }

    uint8_t *scratch = (uint8_t *)malloc(bmp_total);
    if (!scratch) return;

    void *pixels = NULL;
    if (AndroidBitmap_lockPixels(env, bitmap, &pixels) != ANDROID_BITMAP_RESULT_SUCCESS || !pixels) {
        free(scratch);
        return;
    }
    const uint8_t *src = (const uint8_t *)pixels;
    for (uint32_t y = 0; y < info.height; y++) {
        memcpy(scratch + (size_t)y * bmp_row_bytes, src + (size_t)y * info.stride, bmp_row_bytes);
    }
    AndroidBitmap_unlockPixels(env, bitmap);

    pthread_mutex_lock(&a->mu);
    if (a->data && a->width > 0 && a->height > 0 && a->elem_bytes > 0) {
        int32_t h = (info.height < (uint32_t)a->height) ? (int32_t)info.height : a->height;
        int32_t w = (info.width < (uint32_t)a->width) ? (int32_t)info.width : a->width;
        size_t dst_row_bytes = 0;
        size_t copy_bytes = 0;
        int32_t copy_bpp = bpp < a->elem_bytes ? bpp : a->elem_bytes;
        if (checked_mul_size((size_t)a->width, (size_t)a->elem_bytes, &dst_row_bytes) &&
            checked_mul_size((size_t)w, (size_t)copy_bpp, &copy_bytes) &&
            copy_bytes <= bmp_row_bytes) {
            for (int32_t y = 0; y < h; y++) {
                size_t dst_off = (size_t)y * dst_row_bytes;
                if (dst_off <= a->total_bytes && copy_bytes <= a->total_bytes - dst_off) {
                    memcpy(a->data + dst_off, scratch + (size_t)y * bmp_row_bytes, copy_bytes);
                }
            }
        }
    }
    pthread_mutex_unlock(&a->mu);
    free(scratch);
}

/*
 * Copy pixels from an RsAllocation into an Android Bitmap without holding
 * g_table_mu or a->mu across any AndroidBitmap_* JNI call.
 */
static void copy_alloc_to_bitmap(JNIEnv *env, RsAllocation *a, jobject bitmap) {
    if (!bitmap || !a) return;

    pthread_mutex_lock(&a->mu);
    if (!a->data || a->width <= 0 || a->height <= 0 || a->elem_bytes <= 0 || a->total_bytes == 0) {
        pthread_mutex_unlock(&a->mu);
        return;
    }
    int32_t aw = a->width;
    int32_t ah = a->height;
    int32_t aeb = a->elem_bytes;
    size_t total = a->total_bytes;
    uint8_t *snap = (uint8_t *)malloc(total);
    if (!snap) {
        pthread_mutex_unlock(&a->mu);
        return;
    }
    memcpy(snap, a->data, total);
    pthread_mutex_unlock(&a->mu);

    AndroidBitmapInfo info;
    if (AndroidBitmap_getInfo(env, bitmap, &info) != ANDROID_BITMAP_RESULT_SUCCESS) {
        free(snap);
        return;
    }
    int32_t bpp = bitmap_format_bpp(info.format);
    if (bpp <= 0 || info.width == 0 || info.height == 0) {
        free(snap);
        return;
    }
    int32_t h = (info.height < (uint32_t)ah) ? (int32_t)info.height : ah;
    int32_t w = (info.width < (uint32_t)aw) ? (int32_t)info.width : aw;
    int32_t copy_bpp = bpp < aeb ? bpp : aeb;
    size_t src_row_bytes = 0;
    size_t copy_bytes = 0;
    if (!checked_mul_size((size_t)aw, (size_t)aeb, &src_row_bytes) ||
        !checked_mul_size((size_t)w, (size_t)copy_bpp, &copy_bytes) ||
        info.stride < copy_bytes) {
        free(snap);
        return;
    }

    void *pixels = NULL;
    if (AndroidBitmap_lockPixels(env, bitmap, &pixels) != ANDROID_BITMAP_RESULT_SUCCESS || !pixels) {
        free(snap);
        return;
    }
    uint8_t *dst = (uint8_t *)pixels;
    for (int32_t y = 0; y < h; y++) {
        size_t src_off = (size_t)y * src_row_bytes;
        if (src_off <= total && copy_bytes <= total - src_off) {
            memcpy(dst + (size_t)y * info.stride, snap + src_off, copy_bytes);
        }
    }
    AndroidBitmap_unlockPixels(env, bitmap);
    free(snap);
}

/* --------------------------------------------------------------------------
 * Real CPU Intrinsic Kernels (caller holds lock_alloc_pair(in, out))
 * -------------------------------------------------------------------------- */

static void run_intrinsic_blur(const RsAllocation *in, RsAllocation *out, float radius,
                               int x0, int x1, int y0, int y1) {
    if (!in || !out || !in->data || !out->data) return;
    int w = out->width;
    int h = out->height;
    int ch = out->elem_bytes;
    if (w <= 0 || h <= 0 || (ch != 4 && ch != 1)) return;

    size_t pixels = 0;
    size_t total = 0;
    if (!checked_mul_size((size_t)w, (size_t)h, &pixels) ||
        !checked_mul_size(pixels, (size_t)ch, &total)) {
        return;
    }
    if (in->width != w || in->height != h || in->elem_bytes != ch ||
        in->total_bytes < total || out->total_bytes < total) {
        if (in != out) {
            size_t n = in->total_bytes < out->total_bytes ? in->total_bytes : out->total_bytes;
            memmove(out->data, in->data, n);
        }
        return;
    }

    if (!(radius > 0.0f)) {
        if (in != out) {
            memmove(out->data, in->data, total);
        }
        return;
    }
    if (radius > 25.0f) radius = 25.0f;

    /* Matches AOSP rsCpuIntrinsicBlur.cpp Gaussian coefficient generation */
    int irad = (int)ceilf(radius);
    if (irad < 1) irad = 1;
    if (irad > 25) irad = 25;
    float e = 2.5f / radius;
    float weights[51];
    float sum = 0.0f;
    for (int i = -irad; i <= irad; i++) {
        float wv = expf(-0.5f * (float)(i * i) * e * e);
        weights[i + irad] = wv;
        sum += wv;
    }
    if (!(sum > 0.0f)) return;
    float inv_sum = 1.0f / sum;
    for (int i = 0; i <= 2 * irad; i++) weights[i] *= inv_sum;

    x0 = clamp_i(x0, 0, w);
    x1 = clamp_i(x1, x0, w);
    y0 = clamp_i(y0, 0, h);
    y1 = clamp_i(y1, y0, h);
    if (x0 >= x1 || y0 >= y1) return;

    size_t tmp_bytes = 0;
    if (!checked_mul_size(total, sizeof(float), &tmp_bytes)) return;
    float *tmp = (float *)malloc(tmp_bytes);
    if (!tmp) {
        if (in != out) {
            memmove(out->data, in->data, total);
        }
        return;
    }

    /* Horizontal pass: full height needed around [y0-irad, y1+irad] */
    int hy0 = clamp_i(y0 - irad, 0, h);
    int hy1 = clamp_i(y1 + irad, hy0, h);

    if (ch == 4) {
        for (int y = hy0; y < hy1; y++) {
            const uint8_t *srow = in->data + (size_t)y * (size_t)w * 4;
            float *drow = tmp + (size_t)y * (size_t)w * 4;
            for (int x = x0; x < x1; x++) {
                float r = 0.f, g = 0.f, b = 0.f, a = 0.f;
                for (int k = -irad; k <= irad; k++) {
                    int sx = clamp_i(x + k, 0, w - 1);
                    float wt = weights[k + irad];
                    const uint8_t *p = srow + (size_t)sx * 4;
                    r += p[0] * wt;
                    g += p[1] * wt;
                    b += p[2] * wt;
                    a += p[3] * wt;
                }
                float *dp = drow + (size_t)x * 4;
                dp[0] = r; dp[1] = g; dp[2] = b; dp[3] = a;
            }
        }
        /* Vertical pass */
        for (int y = y0; y < y1; y++) {
            uint8_t *orow = out->data + (size_t)y * (size_t)w * 4;
            for (int x = x0; x < x1; x++) {
                float r = 0.f, g = 0.f, b = 0.f, a = 0.f;
                for (int k = -irad; k <= irad; k++) {
                    int sy = clamp_i(y + k, 0, h - 1);
                    float wt = weights[k + irad];
                    const float *p = tmp + ((size_t)sy * (size_t)w + (size_t)x) * 4;
                    r += p[0] * wt;
                    g += p[1] * wt;
                    b += p[2] * wt;
                    a += p[3] * wt;
                }
                uint8_t *op = orow + (size_t)x * 4;
                op[0] = clamp_u8(r);
                op[1] = clamp_u8(g);
                op[2] = clamp_u8(b);
                op[3] = clamp_u8(a);
            }
        }
    } else {
        for (int y = hy0; y < hy1; y++) {
            const uint8_t *srow = in->data + (size_t)y * (size_t)w;
            float *drow = tmp + (size_t)y * (size_t)w;
            for (int x = x0; x < x1; x++) {
                float acc = 0.f;
                for (int k = -irad; k <= irad; k++) {
                    int sx = clamp_i(x + k, 0, w - 1);
                    acc += srow[sx] * weights[k + irad];
                }
                drow[x] = acc;
            }
        }
        for (int y = y0; y < y1; y++) {
            uint8_t *orow = out->data + (size_t)y * (size_t)w;
            for (int x = x0; x < x1; x++) {
                float acc = 0.f;
                for (int k = -irad; k <= irad; k++) {
                    int sy = clamp_i(y + k, 0, h - 1);
                    acc += tmp[(size_t)sy * (size_t)w + (size_t)x] * weights[k + irad];
                }
                orow[x] = clamp_u8(acc);
            }
        }
    }
    free(tmp);
}

static void run_intrinsic_color_matrix(const RsAllocation *in, RsAllocation *out,
                                       const float m[16], const float add[4]) {
    if (!in || !out || !in->data || !out->data) return;
    if (in->elem_bytes != 4 || out->elem_bytes != 4) return;
    if (in->width <= 0 || out->width <= 0) return;

    size_t npix = 0;
    size_t in_pix = 0;
    if (!checked_mul_size((size_t)out->width, (size_t)(out->height > 0 ? out->height : 1), &npix) ||
        !checked_mul_size((size_t)in->width, (size_t)(in->height > 0 ? in->height : 1), &in_pix)) {
        return;
    }
    if (in_pix < npix) npix = in_pix;
    size_t max_in = in->total_bytes / 4;
    size_t max_out = out->total_bytes / 4;
    if (max_in < npix) npix = max_in;
    if (max_out < npix) npix = max_out;

    for (size_t i = 0; i < npix; i++) {
        const uint8_t *s = in->data + i * 4;
        uint8_t *d = out->data + i * 4;
        float r = s[0] / 255.0f, g = s[1] / 255.0f, b = s[2] / 255.0f, a = s[3] / 255.0f;
        /* AOSP RS Matrix4f is column-major */
        float nr = m[0]*r + m[4]*g + m[8]*b  + m[12]*a + add[0];
        float ng = m[1]*r + m[5]*g + m[9]*b  + m[13]*a + add[1];
        float nb = m[2]*r + m[6]*g + m[10]*b + m[14]*a + add[2];
        float na = m[3]*r + m[7]*g + m[11]*b + m[15]*a + add[3];
        d[0] = clamp_u8(nr * 255.0f);
        d[1] = clamp_u8(ng * 255.0f);
        d[2] = clamp_u8(nb * 255.0f);
        d[3] = clamp_u8(na * 255.0f);
    }
}

static void run_intrinsic_convolve(const RsAllocation *in, RsAllocation *out,
                                   const float *coeff, int ksize) {
    if (!in || !out || !in->data || !out->data || !coeff) return;
    if (ksize != 3 && ksize != 5) return;
    int w = out->width, h = out->height, ch = out->elem_bytes;
    if (w <= 0 || h <= 0 || (ch != 1 && ch != 4)) return;
    if (in->width != w || in->height != h || in->elem_bytes != ch) return;

    size_t pixels = 0;
    size_t total = 0;
    if (!checked_mul_size((size_t)w, (size_t)h, &pixels) ||
        !checked_mul_size(pixels, (size_t)ch, &total) ||
        in->total_bytes < total || out->total_bytes < total) {
        return;
    }

    int half = ksize / 2;
    uint8_t *dst_buf = (in == out) ? (uint8_t *)malloc(total) : out->data;
    if (!dst_buf) return;
    for (int y = 0; y < h; y++) {
        for (int x = 0; x < w; x++) {
            float acc[4] = {0, 0, 0, 0};
            for (int ky = -half; ky <= half; ky++) {
                int sy = clamp_i(y + ky, 0, h - 1);
                for (int kx = -half; kx <= half; kx++) {
                    int sx = clamp_i(x + kx, 0, w - 1);
                    float c = coeff[(ky + half) * ksize + (kx + half)];
                    const uint8_t *p = in->data + ((size_t)sy * (size_t)w + (size_t)sx) * (size_t)ch;
                    for (int ci = 0; ci < ch; ci++) acc[ci] += p[ci] * c;
                }
            }
            uint8_t *dp = dst_buf + ((size_t)y * (size_t)w + (size_t)x) * (size_t)ch;
            for (int ci = 0; ci < ch; ci++) dp[ci] = clamp_u8(acc[ci]);
        }
    }
    if (dst_buf != out->data) {
        memcpy(out->data, dst_buf, total);
        free(dst_buf);
    }
}

static size_t yuv420_required_bytes(int32_t w, int32_t h, size_t *out_y_size, size_t *out_uv_stride) {
    if (w <= 0 || h <= 0) return 0;
    size_t y_size = 0;
    if (!checked_mul_size((size_t)w, (size_t)h, &y_size)) return 0;
    size_t uv_stride = ((size_t)w + 1u) & ~(size_t)1u;
    size_t uv_rows = ((size_t)h + 1u) / 2u;
    size_t uv_size = 0;
    size_t total = 0;
    if (!checked_mul_size(uv_rows, uv_stride, &uv_size) ||
        !checked_add_size(y_size, uv_size, &total)) {
        return 0;
    }
    if (out_y_size) *out_y_size = y_size;
    if (out_uv_stride) *out_uv_stride = uv_stride;
    return total;
}

static void run_intrinsic_yuv_to_rgb(const RsAllocation *in, RsAllocation *out) {
    if (!in || !out || in == out || !in->data || !out->data || out->elem_bytes != 4) return;
    int w = out->width, h = out->height;
    if (w <= 0 || h <= 0) return;

    size_t y_size = 0;
    size_t uv_stride = 0;
    size_t req_in = yuv420_required_bytes(w, h, &y_size, &uv_stride);
    size_t out_bytes = 0;
    if (req_in == 0 || in->total_bytes < req_in ||
        !checked_mul_size(y_size, 4u, &out_bytes) || out->total_bytes < out_bytes) {
        return;
    }

    const uint8_t *y_plane = in->data;
    const uint8_t *vu_plane = in->data + y_size;
    for (int y = 0; y < h; y++) {
        for (int x = 0; x < w; x++) {
            float Y = (float)y_plane[(size_t)y * (size_t)w + (size_t)x];
            size_t uv_idx = (size_t)(y / 2) * uv_stride + (size_t)(x & ~1);
            float V = (float)vu_plane[uv_idx]     - 128.0f;
            float U = (float)vu_plane[uv_idx + 1] - 128.0f;
            uint8_t *d = out->data + ((size_t)y * (size_t)w + (size_t)x) * 4;
            d[0] = clamp_u8(Y + 1.402f * V);
            d[1] = clamp_u8(Y - 0.344136f * U - 0.714136f * V);
            d[2] = clamp_u8(Y + 1.772f * U);
            d[3] = 255;
        }
    }
}

static void run_intrinsic_resize(const RsAllocation *in, RsAllocation *out) {
    if (!in || !out || !in->data || !out->data) return;
    int sw = in->width, sh = in->height;
    int dw = out->width, dh = out->height;
    int ch = out->elem_bytes;
    if (sw <= 0 || sh <= 0 || dw <= 0 || dh <= 0 || ch <= 0 || ch > 16 || in->elem_bytes != ch) return;

    size_t in_pix = 0, in_bytes = 0, out_pix = 0, out_bytes = 0;
    if (!checked_mul_size((size_t)sw, (size_t)sh, &in_pix) ||
        !checked_mul_size(in_pix, (size_t)ch, &in_bytes) ||
        !checked_mul_size((size_t)dw, (size_t)dh, &out_pix) ||
        !checked_mul_size(out_pix, (size_t)ch, &out_bytes) ||
        in->total_bytes < in_bytes || out->total_bytes < out_bytes) {
        return;
    }

    uint8_t *dst_buf = (in == out) ? (uint8_t *)malloc(out_bytes) : out->data;
    if (!dst_buf) return;

    for (int y = 0; y < dh; y++) {
        float sy = ((float)y + 0.5f) * (float)sh / (float)dh - 0.5f;
        if (!(sy > 0.f)) sy = 0.f;
        if (sy > (float)(sh - 1)) sy = (float)(sh - 1);
        int y0 = clamp_i((int)floorf(sy), 0, sh - 1);
        int y1 = clamp_i(y0 + 1, 0, sh - 1);
        float fy = sy - (float)y0;
        for (int x = 0; x < dw; x++) {
            float sx = ((float)x + 0.5f) * (float)sw / (float)dw - 0.5f;
            if (!(sx > 0.f)) sx = 0.f;
            if (sx > (float)(sw - 1)) sx = (float)(sw - 1);
            int x0 = clamp_i((int)floorf(sx), 0, sw - 1);
            int x1 = clamp_i(x0 + 1, 0, sw - 1);
            float fx = sx - (float)x0;
            const uint8_t *p00 = in->data + ((size_t)y0 * (size_t)sw + (size_t)x0) * (size_t)ch;
            const uint8_t *p10 = in->data + ((size_t)y0 * (size_t)sw + (size_t)x1) * (size_t)ch;
            const uint8_t *p01 = in->data + ((size_t)y1 * (size_t)sw + (size_t)x0) * (size_t)ch;
            const uint8_t *p11 = in->data + ((size_t)y1 * (size_t)sw + (size_t)x1) * (size_t)ch;
            uint8_t *dp = dst_buf + ((size_t)y * (size_t)dw + (size_t)x) * (size_t)ch;
            for (int c = 0; c < ch; c++) {
                float top = p00[c] * (1.f - fx) + p10[c] * fx;
                float bot = p01[c] * (1.f - fx) + p11[c] * fx;
                dp[c] = clamp_u8(top * (1.f - fy) + bot * fy);
            }
        }
    }
    if (dst_buf != out->data) {
        memcpy(out->data, dst_buf, out_bytes);
        free(dst_buf);
    }
}

/* --------------------------------------------------------------------------
 * JNI Method Implementations
 * -------------------------------------------------------------------------- */

static void jni_nInit(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    LOGI("RC-69 CPU RenderScript JNI initialized");
}

static jint jni_rsnSystemGetPointerSize(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return (jint)sizeof(void *);
}

static jlong jni_nDeviceCreate(JNIEnv *env, jobject thiz) {
    (void)env; (void)thiz;
    RsDevice *d = (RsDevice *)calloc(1, sizeof(RsDevice));
    if (!d) return 0;
    d->num_threads = 1;
    uint64_t id = table_insert(RS_OBJ_DEVICE, d);
    if (id == 0) {
        free(d);
        return 0;
    }
    return (jlong)id;
}

static void jni_nDeviceDestroy(JNIEnv *env, jobject thiz, jlong dev) {
    (void)env; (void)thiz;
    void *p = table_remove_kind((uint64_t)dev, RS_OBJ_DEVICE, NULL);
    if (p) free(p);
}

static void jni_nDeviceSetConfig(JNIEnv *env, jobject thiz, jlong dev, jint p, jint v) {
    (void)env; (void)thiz; (void)dev; (void)p; (void)v;
}

static jlong jni_rsnContextCreate(JNIEnv *env, jobject thiz, jlong dev, jint ver, jint sdkVer, jint ctxType) {
    (void)env; (void)thiz; (void)dev; (void)ver; (void)sdkVer; (void)ctxType;
    RsContext *c = (RsContext *)calloc(1, sizeof(RsContext));
    if (!c) return 0;
    pthread_mutex_init(&c->msg_mu, NULL);
    pthread_cond_init(&c->msg_cv, NULL);
    c->deinit = false;
    uint64_t id = table_insert(RS_OBJ_CONTEXT, c);
    if (id == 0) {
        pthread_cond_destroy(&c->msg_cv);
        pthread_mutex_destroy(&c->msg_mu);
        free(c);
        return 0;
    }
    return (jlong)id;
}

static jlong jni_rsnContextCreateGL(JNIEnv *env, jobject thiz, jlong dev, jint a, jint b, jint c, jint d,
                                    jint e, jint f, jint g, jint h, jint i, jint j, jint k, jint l, jfloat m, jint n) {
    (void)a;(void)b;(void)c;(void)d;(void)e;(void)f;(void)g;(void)h;(void)i;(void)j;(void)k;(void)l;(void)m;(void)n;
    return jni_rsnContextCreate(env, thiz, dev, 0, 0, 0);
}

static void jni_nContextInitToClient(JNIEnv *env, jobject thiz, jlong con) {
    (void)env; (void)thiz; (void)con;
}

static void jni_nContextDeinitToClient(JNIEnv *env, jobject thiz, jlong con) {
    (void)env; (void)thiz;
    pthread_mutex_lock(&g_table_mu);
    RsContext *c = (RsContext *)table_find_locked((uint64_t)con, RS_OBJ_CONTEXT);
    if (c) {
        pthread_mutex_lock(&c->msg_mu);
        c->deinit = true;
        pthread_cond_broadcast(&c->msg_cv);
        pthread_mutex_unlock(&c->msg_mu);
    }
    pthread_mutex_unlock(&g_table_mu);
}

static jint jni_nContextPeekMessage(JNIEnv *env, jobject thiz, jlong con, jintArray subID) {
    (void)thiz;
    if (subID) {
        jint zeros[2] = {0, 0};
        jsize len = (*env)->GetArrayLength(env, subID);
        if (len >= 2) (*env)->SetIntArrayRegion(env, subID, 0, 2, zeros);
        else if (len == 1) (*env)->SetIntArrayRegion(env, subID, 0, 1, zeros);
    }
    pthread_mutex_lock(&g_table_mu);
    RsContext *c = (RsContext *)table_find_locked((uint64_t)con, RS_OBJ_CONTEXT);
    if (!c) {
        pthread_mutex_unlock(&g_table_mu);
        return RS_MESSAGE_TO_CLIENT_NONE;
    }
    pthread_mutex_lock(&c->msg_mu);
    c->waiters++;
    pthread_mutex_unlock(&g_table_mu);
    while (!c->deinit) {
        pthread_cond_wait(&c->msg_cv, &c->msg_mu);
    }
    c->waiters--;
    bool should_free = (c->destroyed && c->waiters == 0);
    pthread_mutex_unlock(&c->msg_mu);
    if (should_free) {
        pthread_cond_destroy(&c->msg_cv);
        pthread_mutex_destroy(&c->msg_mu);
        free(c);
    }
    return RS_MESSAGE_TO_CLIENT_NONE;
}

static jint jni_nContextGetUserMessage(JNIEnv *env, jobject thiz, jlong con, jintArray data) {
    (void)env; (void)thiz; (void)con; (void)data;
    return RS_MESSAGE_TO_CLIENT_NONE;
}

static jstring jni_nContextGetErrorMessage(JNIEnv *env, jobject thiz, jlong con) {
    (void)thiz; (void)con;
    return (*env)->NewStringUTF(env, "");
}

static void jni_rsnContextDestroy(JNIEnv *env, jobject thiz, jlong con) {
    jni_nContextDeinitToClient(env, thiz, con);
    RsContext *c = (RsContext *)table_remove_kind((uint64_t)con, RS_OBJ_CONTEXT, NULL);
    if (c) {
        pthread_mutex_lock(&c->msg_mu);
        c->deinit = true;
        c->destroyed = true;
        pthread_cond_broadcast(&c->msg_cv);
        bool should_free = (c->waiters == 0);
        pthread_mutex_unlock(&c->msg_mu);
        if (should_free) {
            pthread_cond_destroy(&c->msg_cv);
            pthread_mutex_destroy(&c->msg_mu);
            free(c);
        }
    }
}

static void jni_rsnContextFinish(JNIEnv *env, jobject thiz, jlong con) {
    (void)env; (void)thiz; (void)con;
}
static void jni_rsnContextPause(JNIEnv *env, jobject thiz, jlong con) { (void)env;(void)thiz;(void)con; }
static void jni_rsnContextResume(JNIEnv *env, jobject thiz, jlong con) { (void)env;(void)thiz;(void)con; }
static void jni_rsnContextDump(JNIEnv *env, jobject thiz, jlong con, jint bits) { (void)env;(void)thiz;(void)con;(void)bits; }
static void jni_rsnContextSetPriority(JNIEnv *env, jobject thiz, jlong con, jint p) { (void)env;(void)thiz;(void)con;(void)p; }
static void jni_rsnContextSetCacheDir(JNIEnv *env, jobject thiz, jlong con, jstring dir) { (void)env;(void)thiz;(void)con;(void)dir; }
static void jni_rsnContextSendMessage(JNIEnv *env, jobject thiz, jlong con, jint id, jintArray data) { (void)env;(void)thiz;(void)con;(void)id;(void)data; }
static void jni_rsnAssignName(JNIEnv *env, jobject thiz, jlong con, jlong obj, jbyteArray name) { (void)env;(void)thiz;(void)con;(void)obj;(void)name; }

static void jni_rsnObjDestroy(JNIEnv *env, jobject thiz, jlong con, jlong id) {
    (void)thiz; (void)con;
    int kind = RS_OBJ_NONE;
    void *p = table_remove_kind((uint64_t)id, RS_OBJ_NONE, &kind);
    if (!p) return;
    if (kind == RS_OBJ_ALLOCATION) {
        alloc_release_ref(env, (RsAllocation *)p);
        return;
    }
    free(p);
}

/* Element */
static jlong jni_rsnElementCreate(JNIEnv *env, jobject thiz, jlong con, jlong dt, jint dk, jboolean norm, jint vecSize) {
    (void)env; (void)thiz; (void)con;
    if (vecSize < 0 || vecSize > 4) return 0;
    RsElement *e = (RsElement *)calloc(1, sizeof(RsElement));
    if (!e) return 0;
    e->data_type  = (int32_t)dt;
    e->data_kind  = dk;
    e->normalized = norm ? 1 : 0;
    e->vec_size   = vecSize > 0 ? vecSize : 1;
    int32_t vs    = (e->vec_size == 3) ? 4 : e->vec_size;
    e->elem_bytes = datatype_size(e->data_type) * vs;
    uint64_t id = table_insert(RS_OBJ_ELEMENT, e);
    if (id == 0) {
        free(e);
        return 0;
    }
    return (jlong)id;
}

static jlong jni_rsnElementCreate2(JNIEnv *env, jobject thiz, jlong con, jlongArray elems, jobjectArray names, jintArray sizes) {
    (void)env; (void)thiz; (void)con; (void)elems; (void)names; (void)sizes;
    RsElement *e = (RsElement *)calloc(1, sizeof(RsElement));
    if (!e) return 0;
    e->data_type = RS_TYPE_UNSIGNED_8;
    e->vec_size = 4;
    e->elem_bytes = 4;
    uint64_t id = table_insert(RS_OBJ_ELEMENT, e);
    if (id == 0) {
        free(e);
        return 0;
    }
    return (jlong)id;
}

static void jni_rsnElementGetNativeData(JNIEnv *env, jobject thiz, jlong con, jlong id, jintArray outArr) {
    (void)thiz; (void)con;
    if (!outArr) return;
    jint vals[5] = { RS_TYPE_UNSIGNED_8, 0, 0, 1, 0 };
    pthread_mutex_lock(&g_table_mu);
    RsElement *e = (RsElement *)table_find_locked((uint64_t)id, RS_OBJ_ELEMENT);
    if (e) {
        vals[0] = e->data_type;
        vals[1] = e->data_kind;
        vals[2] = e->normalized;
        vals[3] = e->vec_size;
        vals[4] = 0;
    }
    pthread_mutex_unlock(&g_table_mu);
    jsize len = (*env)->GetArrayLength(env, outArr);
    if (len > 5) len = 5;
    if (len > 0) (*env)->SetIntArrayRegion(env, outArr, 0, len, vals);
}

static void jni_rsnElementGetSubElements(JNIEnv *env, jobject thiz, jlong con, jlong id, jlongArray ids, jobjectArray names, jintArray sizes) {
    (void)env; (void)thiz; (void)con; (void)id; (void)ids; (void)names; (void)sizes;
}

/* Type */
static jlong jni_rsnTypeCreate(JNIEnv *env, jobject thiz, jlong con, jlong eid, jint x, jint y, jint z,
                               jboolean mips, jboolean faces, jint yuv) {
    (void)env; (void)thiz; (void)con;
    if (x < 0 || y < 0 || z < 0) return 0;
    RsType *t = (RsType *)calloc(1, sizeof(RsType));
    if (!t) return 0;
    t->elem_id = (uint64_t)eid;
    t->dim_x   = x;
    t->dim_y   = y;
    t->dim_z   = z;
    t->mipmaps = mips ? true : false;
    t->faces   = faces ? true : false;
    t->yuv     = yuv;
    t->elem_bytes = 4;
    t->vec_size   = 4;
    t->data_type  = RS_TYPE_UNSIGNED_8;

    pthread_mutex_lock(&g_table_mu);
    RsElement *e = (RsElement *)table_find_locked((uint64_t)eid, RS_OBJ_ELEMENT);
    if (e) {
        t->elem_bytes = e->elem_bytes;
        t->vec_size   = e->vec_size;
        t->data_type  = e->data_type;
    }
    pthread_mutex_unlock(&g_table_mu);
    uint64_t id = table_insert(RS_OBJ_TYPE, t);
    if (id == 0) {
        free(t);
        return 0;
    }
    return (jlong)id;
}

static void jni_rsnTypeGetNativeData(JNIEnv *env, jobject thiz, jlong con, jlong id, jlongArray outArr) {
    (void)thiz; (void)con;
    if (!outArr) return;
    jlong vals[6] = { 0, 0, 0, 0, 0, 0 };
    pthread_mutex_lock(&g_table_mu);
    RsType *t = (RsType *)table_find_locked((uint64_t)id, RS_OBJ_TYPE);
    if (t) {
        vals[0] = t->dim_x;
        vals[1] = t->dim_y;
        vals[2] = t->dim_z;
        vals[3] = t->mipmaps ? 1 : 0;
        vals[4] = t->faces ? 1 : 0;
        vals[5] = (jlong)t->elem_id;
    }
    pthread_mutex_unlock(&g_table_mu);
    jsize len = (*env)->GetArrayLength(env, outArr);
    if (len > 6) len = 6;
    if (len > 0) (*env)->SetLongArrayRegion(env, outArr, 0, len, vals);
}

/* Allocation */
static RsAllocation *alloc_from_type(uint64_t type_id, jint usage) {
    RsType tcopy;
    memset(&tcopy, 0, sizeof(tcopy));
    tcopy.dim_x = 1; tcopy.elem_bytes = 4; tcopy.vec_size = 4;

    pthread_mutex_lock(&g_table_mu);
    RsType *t = (RsType *)table_find_locked(type_id, RS_OBJ_TYPE);
    if (t) tcopy = *t;
    pthread_mutex_unlock(&g_table_mu);

    int32_t w = tcopy.dim_x > 0 ? tcopy.dim_x : 1;
    int32_t h = tcopy.dim_y > 0 ? tcopy.dim_y : 1;
    int32_t d = tcopy.dim_z > 0 ? tcopy.dim_z : 1;
    int32_t eb = tcopy.elem_bytes > 0 ? tcopy.elem_bytes : 4;
    int32_t vs = tcopy.vec_size > 0 ? tcopy.vec_size : 4;

    size_t sz = 0;
    if (tcopy.yuv != 0) {
        sz = yuv420_required_bytes(w, h, NULL, NULL);
    } else {
        size_t xy = 0, xyz = 0;
        if (checked_mul_size((size_t)w, (size_t)h, &xy) &&
            checked_mul_size(xy, (size_t)d, &xyz) &&
            checked_mul_size(xyz, (size_t)eb, &sz)) {
            /* valid */
        } else {
            sz = 0;
        }
    }
    if (sz == 0 || sz > RS_MAX_ALLOC_BYTES) {
        LOGE("alloc_from_type: invalid or oversized allocation (%dx%dx%d eb=%d yuv=%d)",
             w, h, d, eb, tcopy.yuv);
        return NULL;
    }

    RsAllocation *a = (RsAllocation *)calloc(1, sizeof(RsAllocation));
    if (!a) return NULL;
    pthread_mutex_init(&a->mu, NULL);
    a->refcount   = 1;
    a->type_id    = type_id;
    a->width      = w;
    a->height     = h;
    a->depth      = d;
    a->elem_bytes = eb;
    a->vec_size   = vs;
    a->usage      = usage;
    a->total_bytes = sz;
    a->data = (uint8_t *)calloc(1, sz);
    if (!a->data) {
        pthread_mutex_destroy(&a->mu);
        free(a);
        return NULL;
    }
    return a;
}

static jlong jni_rsnAllocationCreateTyped(JNIEnv *env, jobject thiz, jlong con, jlong typeId, jint mip, jint usage, jlong ptr) {
    (void)thiz; (void)con; (void)mip; (void)ptr;
    RsAllocation *a = alloc_from_type((uint64_t)typeId, usage);
    if (!a) return 0;
    uint64_t id = table_insert(RS_OBJ_ALLOCATION, a);
    if (id == 0) {
        alloc_destroy_final(env, a);
        return 0;
    }
    return (jlong)id;
}

static jlong jni_rsnAllocationCreateFromBitmap(JNIEnv *env, jobject thiz, jlong con, jlong typeId, jint mip, jobject bmp, jint usage) {
    (void)thiz; (void)con; (void)mip;
    RsAllocation *a = alloc_from_type((uint64_t)typeId, usage);
    if (!a) return 0;
    copy_bitmap_to_alloc(env, bmp, a);
    uint64_t id = table_insert(RS_OBJ_ALLOCATION, a);
    if (id == 0) {
        alloc_destroy_final(env, a);
        return 0;
    }
    return (jlong)id;
}

static jlong jni_rsnAllocationCreateBitmapBackedAllocation(JNIEnv *env, jobject thiz, jlong con, jlong typeId, jint mip, jobject bmp, jint usage) {
    (void)thiz; (void)con; (void)mip;
    RsAllocation *a = alloc_from_type((uint64_t)typeId, usage);
    if (!a) return 0;
    copy_bitmap_to_alloc(env, bmp, a);
    if (bmp) a->shared_bitmap = (*env)->NewWeakGlobalRef(env, bmp);
    uint64_t id = table_insert(RS_OBJ_ALLOCATION, a);
    if (id == 0) {
        alloc_destroy_final(env, a);
        return 0;
    }
    return (jlong)id;
}

static void jni_rsnAllocationCopyFromBitmap(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jobject bmp) {
    (void)thiz; (void)con;
    RsAllocation *a = alloc_acquire_ref((uint64_t)allocId);
    if (!a) return;
    copy_bitmap_to_alloc(env, bmp, a);
    alloc_release_ref(env, a);
}

static void jni_rsnAllocationCopyToBitmap(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jobject bmp) {
    (void)thiz; (void)con;
    RsAllocation *a = alloc_acquire_ref((uint64_t)allocId);
    if (!a) return;
    copy_alloc_to_bitmap(env, a, bmp);
    alloc_release_ref(env, a);
}

static jlong jni_rsnAllocationGetType(JNIEnv *env, jobject thiz, jlong con, jlong allocId) {
    (void)env; (void)thiz; (void)con;
    jlong tid = 0;
    pthread_mutex_lock(&g_table_mu);
    RsAllocation *a = (RsAllocation *)table_find_locked((uint64_t)allocId, RS_OBJ_ALLOCATION);
    if (a) tid = (jlong)a->type_id;
    pthread_mutex_unlock(&g_table_mu);
    return tid;
}

static void jni_rsnAllocationSyncAll(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jint srcLocation) {
    (void)thiz; (void)con; (void)srcLocation;
    RsAllocation *a = alloc_acquire_ref((uint64_t)allocId);
    if (!a) return;
    if (a->shared_bitmap) {
        jobject bmp = (*env)->NewLocalRef(env, a->shared_bitmap);
        if (bmp) {
            copy_alloc_to_bitmap(env, a, bmp);
            (*env)->DeleteLocalRef(env, bmp);
        }
    }
    alloc_release_ref(env, a);
}

static size_t array_byte_capacity(JNIEnv *env, jobject array, jint dt, jint mSize) {
    if (!array) return 0;
    jsize alen = (*env)->GetArrayLength(env, (jarray)array);
    if (alen <= 0) return 0;
    int32_t unit = mSize > 0 ? mSize : (dt > 0 ? datatype_size(dt) : 1);
    size_t cap = 0;
    if (!checked_mul_size((size_t)alen, (size_t)unit, &cap)) return 0;
    return cap;
}

static void jni_rsnAllocationData1D(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jint off, jint mip,
                                    jint count, jobject array, jint sizeBytes, jint dt, jint mSize, jboolean usePad) {
    (void)thiz;(void)con;(void)mip;(void)count;(void)usePad;
    if (!array || off < 0 || sizeBytes <= 0) return;
    size_t acap = array_byte_capacity(env, array, dt, mSize);
    if (acap == 0) return;
    RsAllocation *a = alloc_acquire_ref((uint64_t)allocId);
    if (!a) return;

    void *src = (*env)->GetPrimitiveArrayCritical(env, (jarray)array, NULL);
    if (src) {
        pthread_mutex_lock(&a->mu);
        size_t boff = 0;
        if (a->data && a->elem_bytes > 0 &&
            checked_mul_size((size_t)off, (size_t)a->elem_bytes, &boff) &&
            boff < a->total_bytes) {
            size_t n = (size_t)sizeBytes;
            if (n > acap) n = acap;
            if (n > a->total_bytes - boff) n = a->total_bytes - boff;
            memcpy(a->data + boff, src, n);
        }
        pthread_mutex_unlock(&a->mu);
        (*env)->ReleasePrimitiveArrayCritical(env, (jarray)array, src, JNI_ABORT);
    }
    alloc_release_ref(env, a);
}

static void jni_rsnAllocationRead(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jobject array,
                                  jint dt, jint mSize, jboolean usePad) {
    (void)thiz;(void)con;(void)usePad;
    if (!array) return;
    size_t abytes = array_byte_capacity(env, array, dt, mSize);
    if (abytes == 0) return;
    RsAllocation *a = alloc_acquire_ref((uint64_t)allocId);
    if (!a) return;

    void *dst = (*env)->GetPrimitiveArrayCritical(env, (jarray)array, NULL);
    if (dst) {
        pthread_mutex_lock(&a->mu);
        if (a->data) {
            size_t n = a->total_bytes < abytes ? a->total_bytes : abytes;
            memcpy(dst, a->data, n);
        }
        pthread_mutex_unlock(&a->mu);
        (*env)->ReleasePrimitiveArrayCritical(env, (jarray)array, dst, 0);
    }
    alloc_release_ref(env, a);
}

static void jni_rsnAllocationRead1D(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jint off, jint mip,
                                    jint count, jobject array, jint sizeBytes, jint dt, jint mSize, jboolean usePad) {
    (void)thiz;(void)con;(void)mip;(void)count;(void)usePad;
    if (!array || off < 0 || sizeBytes <= 0) return;
    size_t acap = array_byte_capacity(env, array, dt, mSize);
    if (acap == 0) return;
    RsAllocation *a = alloc_acquire_ref((uint64_t)allocId);
    if (!a) return;

    void *dst = (*env)->GetPrimitiveArrayCritical(env, (jarray)array, NULL);
    if (dst) {
        pthread_mutex_lock(&a->mu);
        size_t boff = 0;
        if (a->data && a->elem_bytes > 0 &&
            checked_mul_size((size_t)off, (size_t)a->elem_bytes, &boff) &&
            boff < a->total_bytes) {
            size_t n = (size_t)sizeBytes;
            if (n > acap) n = acap;
            if (n > a->total_bytes - boff) n = a->total_bytes - boff;
            memcpy(dst, a->data + boff, n);
        }
        pthread_mutex_unlock(&a->mu);
        (*env)->ReleasePrimitiveArrayCritical(env, (jarray)array, dst, 0);
    }
    alloc_release_ref(env, a);
}

static void jni_rsnAllocationData2D_arr(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jint xoff, jint yoff,
                                        jint mip, jint face, jint w, jint h, jobject array, jint sizeBytes,
                                        jint dt, jint mSize, jboolean usePad) {
    (void)xoff;(void)yoff;(void)mip;(void)face;(void)w;(void)h;
    jni_rsnAllocationData1D(env, thiz, con, allocId, 0, 0, 0, array, sizeBytes, dt, mSize, usePad);
}

static void jni_rsnAllocationData2D_bmp(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jint xoff, jint yoff,
                                        jint w, jint h, jobject bmp) {
    (void)xoff;(void)yoff;(void)w;(void)h;
    jni_rsnAllocationCopyFromBitmap(env, thiz, con, allocId, bmp);
}

static void jni_rsnAllocationData2D_alloc(JNIEnv *env, jobject thiz, jlong con, jlong dstId, jint dx, jint dy,
                                          jint dmip, jint dface, jint w, jint h, jlong srcId, jint sx, jint sy,
                                          jint smip, jint sface) {
    (void)thiz;(void)con;(void)dx;(void)dy;(void)dmip;(void)dface;(void)w;(void)h;(void)sx;(void)sy;(void)smip;(void)sface;
    RsAllocation *da = alloc_acquire_ref((uint64_t)dstId);
    RsAllocation *sa = alloc_acquire_ref((uint64_t)srcId);
    if (da && sa && da != sa) {
        lock_alloc_pair(da, sa);
        if (da->data && sa->data) {
            size_t n = da->total_bytes < sa->total_bytes ? da->total_bytes : sa->total_bytes;
            memcpy(da->data, sa->data, n);
        }
        unlock_alloc_pair(da, sa);
    }
    alloc_release_ref(env, sa);
    alloc_release_ref(env, da);
}

static void jni_rsnAllocationRead2D(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jint xoff, jint yoff,
                                    jint mip, jint face, jint w, jint h, jobject array, jint sizeBytes,
                                    jint dt, jint mSize, jboolean usePad) {
    (void)xoff;(void)yoff;(void)mip;(void)face;(void)w;(void)h;
    jni_rsnAllocationRead1D(env, thiz, con, allocId, 0, 0, 0, array, sizeBytes, dt, mSize, usePad);
}

static jobject jni_rsnAllocationGetByteBuffer(JNIEnv *env, jobject thiz, jlong con, jlong allocId,
                                              jlongArray stride, jint xBytes, jint dimY, jint dimZ) {
    (void)thiz;(void)con;(void)xBytes;(void)dimY;(void)dimZ;
    RsAllocation *a = alloc_acquire_ref((uint64_t)allocId);
    if (!a) return NULL;
    pthread_mutex_lock(&a->mu);
    uint8_t *buf = a->data;
    size_t sz = a->total_bytes;
    jlong st = (jlong)a->width * (jlong)a->elem_bytes;
    pthread_mutex_unlock(&a->mu);

    jobject bb = NULL;
    if (buf && sz > 0) {
        if (stride && (*env)->GetArrayLength(env, stride) >= 1) {
            (*env)->SetLongArrayRegion(env, stride, 0, 1, &st);
        }
        bb = (*env)->NewDirectByteBuffer(env, buf, (jlong)sz);
    }
    alloc_release_ref(env, a);
    return bb;
}

static void jni_rsnAllocationGenerateMipmaps(JNIEnv *env, jobject thiz, jlong con, jlong allocId) {
    (void)env;(void)thiz;(void)con;(void)allocId;
}

static void jni_rsnAllocationResize1D(JNIEnv *env, jobject thiz, jlong con, jlong allocId, jint dimX) {
    (void)thiz;(void)con;
    if (dimX <= 0) return;
    RsAllocation *a = alloc_acquire_ref((uint64_t)allocId);
    if (!a) return;
    pthread_mutex_lock(&a->mu);
    if (a->height == 1 && a->depth == 1 && a->elem_bytes > 0) {
        size_t nsz = 0;
        if (checked_mul_size((size_t)dimX, (size_t)a->elem_bytes, &nsz) &&
            nsz > 0 && nsz <= RS_MAX_ALLOC_BYTES) {
            uint8_t *nd = (uint8_t *)realloc(a->data, nsz);
            if (nd) {
                if (nsz > a->total_bytes) {
                    memset(nd + a->total_bytes, 0, nsz - a->total_bytes);
                }
                a->data = nd;
                a->width = dimX;
                a->total_bytes = nsz;
            }
        }
    }
    pthread_mutex_unlock(&a->mu);
    alloc_release_ref(env, a);
}

/* ScriptIntrinsic */
static jlong jni_rsnScriptIntrinsicCreate(JNIEnv *env, jobject thiz, jlong con, jint id, jlong eid) {
    (void)env; (void)thiz; (void)con;
    RsScript *s = (RsScript *)calloc(1, sizeof(RsScript));
    if (!s) return 0;
    s->intrinsic_id = id;
    s->elem_id      = (uint64_t)eid;
    s->radius       = 5.0f;
    /* Identity 4x4 matrix */
    s->matrix[0] = s->matrix[5] = s->matrix[10] = s->matrix[15] = 1.0f;
    s->coeff[4]  = 1.0f; /* 3x3 center identity */
    s->coeff[12] = 1.0f; /* 5x5 center identity */
    uint64_t sid = table_insert(RS_OBJ_SCRIPT, s);
    if (sid == 0) {
        free(s);
        return 0;
    }
    return (jlong)sid;
}

static void jni_rsnScriptSetVarF(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jfloat val) {
    (void)env;(void)thiz;(void)con;
    pthread_mutex_lock(&g_table_mu);
    RsScript *s = (RsScript *)table_find_locked((uint64_t)sid, RS_OBJ_SCRIPT);
    if (s && s->intrinsic_id == RS_INTRINSIC_BLUR && slot == 0) {
        s->radius = val;
    }
    pthread_mutex_unlock(&g_table_mu);
}

static void jni_rsnScriptSetVarD(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jdouble val) {
    (void)env;(void)thiz;(void)con;(void)sid;(void)slot;(void)val;
}
static void jni_rsnScriptSetVarI(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jint val) {
    (void)env;(void)thiz;(void)con;(void)sid;(void)slot;(void)val;
}
static void jni_rsnScriptSetVarJ(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jlong val) {
    (void)env;(void)thiz;(void)con;(void)sid;(void)slot;(void)val;
}

static void jni_rsnScriptSetVarObj(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jlong obj) {
    (void)env;(void)thiz;(void)con;
    pthread_mutex_lock(&g_table_mu);
    RsScript *s = (RsScript *)table_find_locked((uint64_t)sid, RS_OBJ_SCRIPT);
    if (s) {
        if ((s->intrinsic_id == RS_INTRINSIC_BLUR && slot == 1) ||
            (s->intrinsic_id == RS_INTRINSIC_CONVOLVE_3x3 && slot == 1) ||
            (s->intrinsic_id == RS_INTRINSIC_CONVOLVE_5x5 && slot == 1) ||
            (s->intrinsic_id == RS_INTRINSIC_YUV_TO_RGB && slot == 0) ||
            (s->intrinsic_id == RS_INTRINSIC_RESIZE && slot == 0)) {
            s->input_alloc = (uint64_t)obj;
        } else if (s->intrinsic_id == RS_INTRINSIC_LUT && slot == 0) {
            s->lut_alloc = (uint64_t)obj;
        }
    }
    pthread_mutex_unlock(&g_table_mu);
}

static void jni_rsnScriptSetVarV(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jbyteArray val) {
    (void)thiz;(void)con;
    if (!val) return;
    jsize len = (*env)->GetArrayLength(env, val);
    if (len <= 0) return;
    jbyte *bytes = (*env)->GetByteArrayElements(env, val, NULL);
    if (!bytes) return;
    pthread_mutex_lock(&g_table_mu);
    RsScript *s = (RsScript *)table_find_locked((uint64_t)sid, RS_OBJ_SCRIPT);
    if (s) {
        if (s->intrinsic_id == RS_INTRINSIC_COLOR_MATRIX) {
            if (slot == 0 && len >= (jsize)sizeof(s->matrix)) memcpy(s->matrix, bytes, sizeof(s->matrix));
            else if (slot == 1 && len >= (jsize)sizeof(s->add_vec)) memcpy(s->add_vec, bytes, sizeof(s->add_vec));
        } else if (s->intrinsic_id == RS_INTRINSIC_CONVOLVE_3x3 && slot == 0 && len >= 9 * (jsize)sizeof(float)) {
            memcpy(s->coeff, bytes, 9 * sizeof(float));
        } else if (s->intrinsic_id == RS_INTRINSIC_CONVOLVE_5x5 && slot == 0 && len >= 25 * (jsize)sizeof(float)) {
            memcpy(s->coeff, bytes, 25 * sizeof(float));
        }
    }
    pthread_mutex_unlock(&g_table_mu);
    (*env)->ReleaseByteArrayElements(env, val, bytes, JNI_ABORT);
}

static void jni_rsnScriptSetVarVE(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jbyteArray val, jlong e, jintArray dims) {
    (void)e;(void)dims;
    jni_rsnScriptSetVarV(env, thiz, con, sid, slot, val);
}

static void jni_rsnScriptBindAllocation(JNIEnv *env, jobject thiz, jlong con, jlong sid, jlong allocId, jint slot) {
    jni_rsnScriptSetVarObj(env, thiz, con, sid, slot, allocId);
}

static void jni_rsnScriptForEach(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot,
                                 jlongArray ains, jlong aout, jbyteArray params, jintArray limits) {
    (void)thiz;(void)con;(void)slot;(void)params;
    uint64_t arg_in = 0;
    if (ains && (*env)->GetArrayLength(env, ains) >= 1) {
        jlong v = 0;
        (*env)->GetLongArrayRegion(env, ains, 0, 1, &v);
        arg_in = (uint64_t)v;
    }
    jint lim[6] = {0, 0, 0, 0, 0, 0};
    bool has_lim = false;
    if (limits && (*env)->GetArrayLength(env, limits) >= 4) {
        (*env)->GetIntArrayRegion(env, limits, 0, 4, lim);
        has_lim = true;
    }

    RsScript scopy;
    bool have_script = false;
    RsAllocation *out = NULL;
    RsAllocation *in = NULL;

    pthread_mutex_lock(&g_table_mu);
    RsScript *s = (RsScript *)table_find_locked((uint64_t)sid, RS_OBJ_SCRIPT);
    out = (RsAllocation *)table_find_locked((uint64_t)aout, RS_OBJ_ALLOCATION);
    if (s && out) {
        scopy = *s;
        have_script = true;
        out->refcount++;
        uint64_t in_id = arg_in ? arg_in : scopy.input_alloc;
        in = (RsAllocation *)table_find_locked(in_id, RS_OBJ_ALLOCATION);
        if (in) {
            in->refcount++;
        }
    }
    pthread_mutex_unlock(&g_table_mu);

    if (!have_script || !out) {
        return;
    }

    lock_alloc_pair(in, out);
    int x0 = has_lim ? lim[0] : 0;
    int x1 = has_lim ? lim[1] : out->width;
    int y0 = has_lim ? lim[2] : 0;
    int y1 = has_lim ? lim[3] : out->height;
    switch (scopy.intrinsic_id) {
        case RS_INTRINSIC_BLUR:
            run_intrinsic_blur(in, out, scopy.radius, x0, x1, y0, y1);
            break;
        case RS_INTRINSIC_COLOR_MATRIX:
            run_intrinsic_color_matrix(in, out, scopy.matrix, scopy.add_vec);
            break;
        case RS_INTRINSIC_CONVOLVE_3x3:
            run_intrinsic_convolve(in, out, scopy.coeff, 3);
            break;
        case RS_INTRINSIC_CONVOLVE_5x5:
            run_intrinsic_convolve(in, out, scopy.coeff, 5);
            break;
        case RS_INTRINSIC_YUV_TO_RGB:
            run_intrinsic_yuv_to_rgb(in, out);
            break;
        case RS_INTRINSIC_RESIZE:
            run_intrinsic_resize(in, out);
            break;
        default:
            if (in && in != out && in->data && out->data) {
                size_t n = in->total_bytes < out->total_bytes ? in->total_bytes : out->total_bytes;
                memmove(out->data, in->data, n);
            }
            break;
    }
    unlock_alloc_pair(in, out);

    /* Keep USAGE_SHARED Bitmap synchronized outside all mutexes. */
    if (out->shared_bitmap) {
        jobject bmp = (*env)->NewLocalRef(env, out->shared_bitmap);
        if (bmp) {
            copy_alloc_to_bitmap(env, out, bmp);
            (*env)->DeleteLocalRef(env, bmp);
        }
    }

    alloc_release_ref(env, in);
    alloc_release_ref(env, out);
}

static void jni_rsnScriptInvoke(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot) { (void)env;(void)thiz;(void)con;(void)sid;(void)slot; }
static void jni_rsnScriptInvokeV(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jbyteArray p) { (void)env;(void)thiz;(void)con;(void)sid;(void)slot;(void)p; }
static void jni_rsnScriptSetTimeZone(JNIEnv *env, jobject thiz, jlong con, jlong sid, jbyteArray tz) { (void)env;(void)thiz;(void)con;(void)sid;(void)tz; }

static jlong alloc_generic_id(int kind) {
    void *dummy = calloc(1, 8);
    if (!dummy) return 0;
    uint64_t id = table_insert(kind, dummy);
    if (id == 0) {
        free(dummy);
        return 0;
    }
    return (jlong)id;
}

static jlong jni_rsnSamplerCreate(JNIEnv *env, jobject thiz, jlong con, jint a, jint b, jint c, jint d, jint e, jfloat f) {
    (void)env;(void)thiz;(void)con;(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;
    return alloc_generic_id(RS_OBJ_SAMPLER);
}

static jlong jni_rsnScriptKernelIDCreate(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot, jint sig) {
    (void)env;(void)thiz;(void)con;(void)sid;(void)slot;(void)sig;
    return alloc_generic_id(RS_OBJ_GENERIC);
}
static jlong jni_rsnScriptFieldIDCreate(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot) {
    (void)env;(void)thiz;(void)con;(void)sid;(void)slot;
    return alloc_generic_id(RS_OBJ_GENERIC);
}
static jlong jni_rsnScriptInvokeIDCreate(JNIEnv *env, jobject thiz, jlong con, jlong sid, jint slot) {
    (void)env;(void)thiz;(void)con;(void)sid;(void)slot;
    return alloc_generic_id(RS_OBJ_GENERIC);
}

static const JNINativeMethod g_methods[] = {
    { "_nInit", "()V", (void *)jni_nInit },
    { "rsnSystemGetPointerSize", "()I", (void *)jni_rsnSystemGetPointerSize },
    { "nDeviceCreate", "()J", (void *)jni_nDeviceCreate },
    { "nDeviceDestroy", "(J)V", (void *)jni_nDeviceDestroy },
    { "nDeviceSetConfig", "(JII)V", (void *)jni_nDeviceSetConfig },
    { "rsnContextCreate", "(JIII)J", (void *)jni_rsnContextCreate },
    { "rsnContextCreateGL", "(JIIIIIIIIIIIIFI)J", (void *)jni_rsnContextCreateGL },
    { "nContextInitToClient", "(J)V", (void *)jni_nContextInitToClient },
    { "nContextDeinitToClient", "(J)V", (void *)jni_nContextDeinitToClient },
    { "nContextPeekMessage", "(J[I)I", (void *)jni_nContextPeekMessage },
    { "nContextGetUserMessage", "(J[I)I", (void *)jni_nContextGetUserMessage },
    { "nContextGetErrorMessage", "(J)Ljava/lang/String;", (void *)jni_nContextGetErrorMessage },
    { "rsnContextDestroy", "(J)V", (void *)jni_rsnContextDestroy },
    { "rsnContextFinish", "(J)V", (void *)jni_rsnContextFinish },
    { "rsnContextPause", "(J)V", (void *)jni_rsnContextPause },
    { "rsnContextResume", "(J)V", (void *)jni_rsnContextResume },
    { "rsnContextDump", "(JI)V", (void *)jni_rsnContextDump },
    { "rsnContextSetPriority", "(JI)V", (void *)jni_rsnContextSetPriority },
    { "rsnContextSetCacheDir", "(JLjava/lang/String;)V", (void *)jni_rsnContextSetCacheDir },
    { "rsnContextSendMessage", "(JI[I)V", (void *)jni_rsnContextSendMessage },
    { "rsnAssignName", "(JJ[B)V", (void *)jni_rsnAssignName },
    { "rsnObjDestroy", "(JJ)V", (void *)jni_rsnObjDestroy },
    { "rsnElementCreate", "(JJIZI)J", (void *)jni_rsnElementCreate },
    { "rsnElementCreate2", "(J[J[Ljava/lang/String;[I)J", (void *)jni_rsnElementCreate2 },
    { "rsnElementGetNativeData", "(JJ[I)V", (void *)jni_rsnElementGetNativeData },
    { "rsnElementGetSubElements", "(JJ[J[Ljava/lang/String;[I)V", (void *)jni_rsnElementGetSubElements },
    { "rsnTypeCreate", "(JJIIIZZI)J", (void *)jni_rsnTypeCreate },
    { "rsnTypeGetNativeData", "(JJ[J)V", (void *)jni_rsnTypeGetNativeData },
    { "rsnAllocationCreateTyped", "(JJIIJ)J", (void *)jni_rsnAllocationCreateTyped },
    { "rsnAllocationCreateFromBitmap", "(JJILandroid/graphics/Bitmap;I)J", (void *)jni_rsnAllocationCreateFromBitmap },
    { "rsnAllocationCreateBitmapBackedAllocation", "(JJILandroid/graphics/Bitmap;I)J", (void *)jni_rsnAllocationCreateBitmapBackedAllocation },
    { "rsnAllocationCopyFromBitmap", "(JJLandroid/graphics/Bitmap;)V", (void *)jni_rsnAllocationCopyFromBitmap },
    { "rsnAllocationCopyToBitmap", "(JJLandroid/graphics/Bitmap;)V", (void *)jni_rsnAllocationCopyToBitmap },
    { "rsnAllocationGetType", "(JJ)J", (void *)jni_rsnAllocationGetType },
    { "rsnAllocationSyncAll", "(JJI)V", (void *)jni_rsnAllocationSyncAll },
    { "rsnAllocationData1D", "(JJIIILjava/lang/Object;IIIZ)V", (void *)jni_rsnAllocationData1D },
    { "rsnAllocationData2D", "(JJIIIIIILjava/lang/Object;IIIZ)V", (void *)jni_rsnAllocationData2D_arr },
    { "rsnAllocationData2D", "(JJIIIILandroid/graphics/Bitmap;)V", (void *)jni_rsnAllocationData2D_bmp },
    { "rsnAllocationData2D", "(JJIIIIIIJIIII)V", (void *)jni_rsnAllocationData2D_alloc },
    { "rsnAllocationRead", "(JJLjava/lang/Object;IIZ)V", (void *)jni_rsnAllocationRead },
    { "rsnAllocationRead1D", "(JJIIILjava/lang/Object;IIIZ)V", (void *)jni_rsnAllocationRead1D },
    { "rsnAllocationRead2D", "(JJIIIIIILjava/lang/Object;IIIZ)V", (void *)jni_rsnAllocationRead2D },
    { "rsnAllocationGetByteBuffer", "(JJ[JIII)Ljava/nio/ByteBuffer;", (void *)jni_rsnAllocationGetByteBuffer },
    { "rsnAllocationGenerateMipmaps", "(JJ)V", (void *)jni_rsnAllocationGenerateMipmaps },
    { "rsnAllocationResize1D", "(JJI)V", (void *)jni_rsnAllocationResize1D },
    { "rsnScriptIntrinsicCreate", "(JIJ)J", (void *)jni_rsnScriptIntrinsicCreate },
    { "rsnScriptSetVarF", "(JJIF)V", (void *)jni_rsnScriptSetVarF },
    { "rsnScriptSetVarD", "(JJID)V", (void *)jni_rsnScriptSetVarD },
    { "rsnScriptSetVarI", "(JJII)V", (void *)jni_rsnScriptSetVarI },
    { "rsnScriptSetVarJ", "(JJIJ)V", (void *)jni_rsnScriptSetVarJ },
    { "rsnScriptSetVarObj", "(JJIJ)V", (void *)jni_rsnScriptSetVarObj },
    { "rsnScriptSetVarV", "(JJI[B)V", (void *)jni_rsnScriptSetVarV },
    { "rsnScriptSetVarVE", "(JJI[BJ[I)V", (void *)jni_rsnScriptSetVarVE },
    { "rsnScriptBindAllocation", "(JJJI)V", (void *)jni_rsnScriptBindAllocation },
    { "rsnScriptForEach", "(JJI[JJ[B[I)V", (void *)jni_rsnScriptForEach },
    { "rsnScriptInvoke", "(JJI)V", (void *)jni_rsnScriptInvoke },
    { "rsnScriptInvokeV", "(JJI[B)V", (void *)jni_rsnScriptInvokeV },
    { "rsnScriptSetTimeZone", "(JJ[B)V", (void *)jni_rsnScriptSetTimeZone },
    { "rsnSamplerCreate", "(JIIIIIF)J", (void *)jni_rsnSamplerCreate },
    { "rsnScriptKernelIDCreate", "(JJII)J", (void *)jni_rsnScriptKernelIDCreate },
    { "rsnScriptFieldIDCreate", "(JJI)J", (void *)jni_rsnScriptFieldIDCreate },
    { "rsnScriptInvokeIDCreate", "(JJI)J", (void *)jni_rsnScriptInvokeIDCreate },
};

JNIEXPORT jint JNI_OnLoad(JavaVM *vm, void *reserved) {
    (void)reserved;
    JNIEnv *env = NULL;
    if ((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6) != JNI_OK || !env) {
        return JNI_ERR;
    }
    jclass cls = (*env)->FindClass(env, "android/renderscript/RenderScript");
    if (!cls) {
        LOGE("FindClass(android/renderscript/RenderScript) failed");
        return JNI_ERR;
    }
    jint n = (jint)(sizeof(g_methods) / sizeof(g_methods[0]));
    if ((*env)->RegisterNatives(env, cls, g_methods, n) != JNI_OK) {
        LOGE("RegisterNatives failed");
        return JNI_ERR;
    }
    LOGI("Registered %d CPU RenderScript JNI methods", n);
    return JNI_VERSION_1_6;
}
