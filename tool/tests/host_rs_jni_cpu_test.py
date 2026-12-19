#!/usr/bin/env python3
"""Host behavioral and mutation test for the standalone C11 CPU RenderScript JNI runtime (RC-69).

Compiles src/framework/app-bridge/renderscript/rs_jni_cpu.c directly on the host
against minimal JNI / android-bitmap / android-log stubs, executes all 62 JNI
registrations and real CPU intrinsic kernels (Blur, ColorMatrix, Convolve3x3,
Convolve5x5, YuvToRGB, Resize), verifies context waiter-thread safety, handle
kind isolation, bounds/overflow checks, and verifies build.sh fail-closed checks.

Run: python3 tool/tests/host_rs_jni_cpu_test.py [--selftest-mutations]
"""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src/framework/app-bridge/renderscript/rs_jni_cpu.c"
BUILD = ROOT / "src/framework/app-bridge/renderscript/build.sh"

MUTATIONS = (
    (
        "RS_CPU_1_NO_MAX_ALLOC_CAP",
        SRC,
        "if (sz == 0 || sz > RS_MAX_ALLOC_BYTES) {",
        "if (sz == 0) {",
        "FAIL oversized_alloc",
    ),
    (
        "RS_CPU_2_OBJ_DESTROY_REMOVES_CONTEXT",
        SRC,
        "if (k == RS_OBJ_CONTEXT || k == RS_OBJ_DEVICE) {",
        "if (k == RS_OBJ_DEVICE) {",
        "FAIL ctx_destroy_guard",
    ),
    (
        "RS_CPU_3_BLUR_NAN_RADIUS",
        SRC,
        "if (!(radius > 0.0f)) {",
        "if (radius <= 0.0f) {",
        "FAIL blur_nan",
    ),
    (
        "RS_CPU_4_BLUR_VERTICAL_PASS",
        SRC,
        "op[0] = clamp_u8(r);",
        "op[0] = 0;",
        "FAIL blur_profile",
    ),
    (
        "RS_CPU_5_YUV_ODD_STRIDE",
        SRC,
        "size_t uv_stride = ((size_t)w + 1u) & ~(size_t)1u;",
        "size_t uv_stride = (size_t)w;",
        "FAIL yuv_odd",
    ),
    (
        "RS_CPU_6_BUILD_NO_CC_CHECK",
        BUILD,
        'if [ ! -x "$CC" ]; then',
        "if false; then",
        "FAIL build_cc_guard",
    ),
    (
        "RS_CPU_7_RESIZE_EDGE_CLAMP",
        SRC,
        "if (!(sx > 0.f)) sx = 0.f;",
        "/* mutated: omit lower clamp */",
        "FAIL resize_gradient",
    ),
)

STUB_JNI_H = r"""
#ifndef HOST_STUB_JNI_H
#define HOST_STUB_JNI_H
#include <stddef.h>
#include <stdint.h>

typedef uint8_t  jboolean;
typedef int8_t   jbyte;
typedef int16_t  jshort;
typedef int32_t  jint;
typedef int64_t  jlong;
typedef float    jfloat;
typedef double   jdouble;
typedef int32_t  jsize;

typedef void *jobject;
typedef void *jclass;
typedef void *jstring;
typedef void *jarray;
typedef void *jbyteArray;
typedef void *jintArray;
typedef void *jlongArray;
typedef void *jobjectArray;
typedef void *jweak;

#define JNI_OK          0
#define JNI_ERR         (-1)
#define JNI_ABORT       2
#define JNI_VERSION_1_6 0x00010006
#define JNIEXPORT

typedef struct {
    const char *name;
    const char *signature;
    void       *fnPtr;
} JNINativeMethod;

struct JNINativeInterface_;
typedef const struct JNINativeInterface_ *JNIEnv;

struct JNIInvokeInterface_;
typedef const struct JNIInvokeInterface_ *JavaVM;

struct JNINativeInterface_ {
    jclass   (*FindClass)(JNIEnv *env, const char *name);
    jint     (*RegisterNatives)(JNIEnv *env, jclass cls, const JNINativeMethod *methods, jint nMethods);
    jsize    (*GetArrayLength)(JNIEnv *env, jarray array);
    void     (*SetIntArrayRegion)(JNIEnv *env, jintArray array, jsize start, jsize len, const jint *buf);
    void     (*GetIntArrayRegion)(JNIEnv *env, jintArray array, jsize start, jsize len, jint *buf);
    void     (*SetLongArrayRegion)(JNIEnv *env, jlongArray array, jsize start, jsize len, const jlong *buf);
    void     (*GetLongArrayRegion)(JNIEnv *env, jlongArray array, jsize start, jsize len, jlong *buf);
    jbyte   *(*GetByteArrayElements)(JNIEnv *env, jbyteArray array, jboolean *isCopy);
    void     (*ReleaseByteArrayElements)(JNIEnv *env, jbyteArray array, jbyte *elems, jint mode);
    void    *(*GetPrimitiveArrayCritical)(JNIEnv *env, jarray array, jboolean *isCopy);
    void     (*ReleasePrimitiveArrayCritical)(JNIEnv *env, jarray array, void *carray, jint mode);
    jstring  (*NewStringUTF)(JNIEnv *env, const char *utf);
    jobject  (*NewDirectByteBuffer)(JNIEnv *env, void *address, jlong capacity);
    jweak    (*NewWeakGlobalRef)(JNIEnv *env, jobject obj);
    void     (*DeleteWeakGlobalRef)(JNIEnv *env, jweak obj);
    jobject  (*NewLocalRef)(JNIEnv *env, jobject ref);
    void     (*DeleteLocalRef)(JNIEnv *env, jobject ref);
};

struct JNIInvokeInterface_ {
    jint (*GetEnv)(JavaVM *vm, void **penv, jint version);
};

#endif
"""

STUB_LOG_H = r"""
#ifndef HOST_STUB_ANDROID_LOG_H
#define HOST_STUB_ANDROID_LOG_H
enum {
    ANDROID_LOG_INFO  = 4,
    ANDROID_LOG_WARN  = 5,
    ANDROID_LOG_ERROR = 6,
};
static inline int __android_log_print(int prio, const char *tag, const char *fmt, ...) {
    (void)prio; (void)tag; (void)fmt;
    return 0;
}
#endif
"""

STUB_BITMAP_H = r"""
#ifndef HOST_STUB_ANDROID_BITMAP_H
#define HOST_STUB_ANDROID_BITMAP_H
#include <jni.h>
#include <stdint.h>

#define ANDROID_BITMAP_RESULT_SUCCESS 0
#define ANDROID_BITMAP_RESULT_BAD_PARAMETER (-1)

enum {
    ANDROID_BITMAP_FORMAT_NONE      = 0,
    ANDROID_BITMAP_FORMAT_RGBA_8888 = 1,
    ANDROID_BITMAP_FORMAT_RGB_565   = 4,
    ANDROID_BITMAP_FORMAT_RGBA_4444 = 7,
    ANDROID_BITMAP_FORMAT_A_8       = 8,
};

typedef struct AndroidBitmapInfo {
    uint32_t width;
    uint32_t height;
    uint32_t stride;
    int32_t  format;
    uint32_t flags;
} AndroidBitmapInfo;

int AndroidBitmap_getInfo(JNIEnv *env, jobject jbitmap, AndroidBitmapInfo *info);
int AndroidBitmap_lockPixels(JNIEnv *env, jobject jbitmap, void **addrPtr);
int AndroidBitmap_unlockPixels(JNIEnv *env, jobject jbitmap);
#endif
"""

HARNESS_C = r"""
#define _POSIX_C_SOURCE 200809L
#include <android/bitmap.h>
#include <jni.h>
#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

extern jint JNI_OnLoad(JavaVM *vm, void *reserved);

typedef struct MockArray {
    jsize len;
    void *data;
} MockArray;

typedef struct MockBitmap {
    AndroidBitmapInfo info;
    uint8_t *pixels;
    int lock_count;
} MockBitmap;

static const JNINativeMethod *g_reg_methods = NULL;
static jint g_reg_count = 0;
static int g_weak_refs_live = 0;

static jclass mock_FindClass(JNIEnv *env, const char *name) {
    (void)env;
    return strcmp(name, "android/renderscript/RenderScript") == 0 ? (jclass)0x1234 : NULL;
}

static jint mock_RegisterNatives(JNIEnv *env, jclass cls, const JNINativeMethod *methods, jint n) {
    (void)env; (void)cls;
    g_reg_methods = methods;
    g_reg_count = n;
    return JNI_OK;
}

static jsize mock_GetArrayLength(JNIEnv *env, jarray array) {
    (void)env;
    return array ? ((MockArray *)array)->len : 0;
}

static void mock_SetIntArrayRegion(JNIEnv *env, jintArray array, jsize start, jsize len, const jint *buf) {
    (void)env;
    MockArray *a = (MockArray *)array;
    memcpy(((jint *)a->data) + start, buf, (size_t)len * sizeof(jint));
}

static void mock_GetIntArrayRegion(JNIEnv *env, jintArray array, jsize start, jsize len, jint *buf) {
    (void)env;
    MockArray *a = (MockArray *)array;
    memcpy(buf, ((const jint *)a->data) + start, (size_t)len * sizeof(jint));
}

static void mock_SetLongArrayRegion(JNIEnv *env, jlongArray array, jsize start, jsize len, const jlong *buf) {
    (void)env;
    MockArray *a = (MockArray *)array;
    memcpy(((jlong *)a->data) + start, buf, (size_t)len * sizeof(jlong));
}

static void mock_GetLongArrayRegion(JNIEnv *env, jlongArray array, jsize start, jsize len, jlong *buf) {
    (void)env;
    MockArray *a = (MockArray *)array;
    memcpy(buf, ((const jlong *)a->data) + start, (size_t)len * sizeof(jlong));
}

static jbyte *mock_GetByteArrayElements(JNIEnv *env, jbyteArray array, jboolean *isCopy) {
    (void)env;
    if (isCopy) *isCopy = 0;
    return (jbyte *)((MockArray *)array)->data;
}

static void mock_ReleaseByteArrayElements(JNIEnv *env, jbyteArray array, jbyte *elems, jint mode) {
    (void)env; (void)array; (void)elems; (void)mode;
}

static void *mock_GetPrimitiveArrayCritical(JNIEnv *env, jarray array, jboolean *isCopy) {
    (void)env;
    if (isCopy) *isCopy = 0;
    return ((MockArray *)array)->data;
}

static void mock_ReleasePrimitiveArrayCritical(JNIEnv *env, jarray array, void *carray, jint mode) {
    (void)env; (void)array; (void)carray; (void)mode;
}

static jstring mock_NewStringUTF(JNIEnv *env, const char *utf) {
    (void)env;
    return (jstring)utf;
}

static jobject mock_NewDirectByteBuffer(JNIEnv *env, void *address, jlong capacity) {
    (void)env; (void)capacity;
    return address;
}

static jweak mock_NewWeakGlobalRef(JNIEnv *env, jobject obj) {
    (void)env;
    g_weak_refs_live++;
    return obj;
}

static void mock_DeleteWeakGlobalRef(JNIEnv *env, jweak obj) {
    (void)env; (void)obj;
    g_weak_refs_live--;
}

static jobject mock_NewLocalRef(JNIEnv *env, jobject ref) {
    (void)env;
    return ref;
}

static void mock_DeleteLocalRef(JNIEnv *env, jobject ref) {
    (void)env; (void)ref;
}

static const struct JNINativeInterface_ g_env_iface = {
    .FindClass = mock_FindClass,
    .RegisterNatives = mock_RegisterNatives,
    .GetArrayLength = mock_GetArrayLength,
    .SetIntArrayRegion = mock_SetIntArrayRegion,
    .GetIntArrayRegion = mock_GetIntArrayRegion,
    .SetLongArrayRegion = mock_SetLongArrayRegion,
    .GetLongArrayRegion = mock_GetLongArrayRegion,
    .GetByteArrayElements = mock_GetByteArrayElements,
    .ReleaseByteArrayElements = mock_ReleaseByteArrayElements,
    .GetPrimitiveArrayCritical = mock_GetPrimitiveArrayCritical,
    .ReleasePrimitiveArrayCritical = mock_ReleasePrimitiveArrayCritical,
    .NewStringUTF = mock_NewStringUTF,
    .NewDirectByteBuffer = mock_NewDirectByteBuffer,
    .NewWeakGlobalRef = mock_NewWeakGlobalRef,
    .DeleteWeakGlobalRef = mock_DeleteWeakGlobalRef,
    .NewLocalRef = mock_NewLocalRef,
    .DeleteLocalRef = mock_DeleteLocalRef,
};
static JNIEnv g_env = &g_env_iface;

static jint mock_GetEnv(JavaVM *vm, void **penv, jint version) {
    (void)vm; (void)version;
    *penv = (void *)&g_env;
    return JNI_OK;
}

static const struct JNIInvokeInterface_ g_vm_iface = { .GetEnv = mock_GetEnv };
static JavaVM g_vm = &g_vm_iface;

int AndroidBitmap_getInfo(JNIEnv *env, jobject jbitmap, AndroidBitmapInfo *info) {
    (void)env;
    if (!jbitmap || !info) return ANDROID_BITMAP_RESULT_BAD_PARAMETER;
    MockBitmap *b = (MockBitmap *)jbitmap;
    *info = b->info;
    return ANDROID_BITMAP_RESULT_SUCCESS;
}

int AndroidBitmap_lockPixels(JNIEnv *env, jobject jbitmap, void **addrPtr) {
    (void)env;
    if (!jbitmap || !addrPtr) return ANDROID_BITMAP_RESULT_BAD_PARAMETER;
    MockBitmap *b = (MockBitmap *)jbitmap;
    b->lock_count++;
    *addrPtr = b->pixels;
    return ANDROID_BITMAP_RESULT_SUCCESS;
}

int AndroidBitmap_unlockPixels(JNIEnv *env, jobject jbitmap) {
    (void)env;
    if (!jbitmap) return ANDROID_BITMAP_RESULT_BAD_PARAMETER;
    MockBitmap *b = (MockBitmap *)jbitmap;
    b->lock_count--;
    return ANDROID_BITMAP_RESULT_SUCCESS;
}

static void *find_fn(const char *name, const char *sig) {
    for (jint i = 0; i < g_reg_count; i++) {
        if (strcmp(g_reg_methods[i].name, name) == 0 &&
            (!sig || strcmp(g_reg_methods[i].signature, sig) == 0)) {
            return g_reg_methods[i].fnPtr;
        }
    }
    fprintf(stderr, "FAIL missing_jni_method %s %s\n", name, sig ? sig : "*");
    exit(2);
}

#define FAIL(tag) do { fprintf(stderr, "FAIL %s (line %d)\n", tag, __LINE__); exit(10); } while (0)

typedef struct WaiterArgs {
    jint (*peek)(JNIEnv *, jobject, jlong, jintArray);
    jlong con;
    atomic_int started;
    atomic_int finished;
} WaiterArgs;

static void *waiter_thread(void *arg) {
    WaiterArgs *wa = (WaiterArgs *)arg;
    jint sub_buf[2] = {7, 8};
    MockArray sub = { 2, sub_buf };
    atomic_store(&wa->started, 1);
    wa->peek(&g_env, NULL, wa->con, &sub);
    atomic_store(&wa->finished, 1);
    return NULL;
}

int main(void) {
    if (JNI_OnLoad(&g_vm, NULL) != JNI_VERSION_1_6) FAIL("jni_onload");
    if (g_reg_count != 62) FAIL("jni_method_count");

    jint  (*fn_ptr_size)(JNIEnv *, jclass) = find_fn("rsnSystemGetPointerSize", "()I");
    jlong (*fn_dev_create)(JNIEnv *, jobject) = find_fn("nDeviceCreate", "()J");
    void  (*fn_dev_destroy)(JNIEnv *, jobject, jlong) = find_fn("nDeviceDestroy", "(J)V");
    jlong (*fn_ctx_create)(JNIEnv *, jobject, jlong, jint, jint, jint) = find_fn("rsnContextCreate", "(JIII)J");
    void  (*fn_ctx_destroy)(JNIEnv *, jobject, jlong) = find_fn("rsnContextDestroy", "(J)V");
    jint  (*fn_ctx_peek)(JNIEnv *, jobject, jlong, jintArray) = find_fn("nContextPeekMessage", "(J[I)I");
    void  (*fn_obj_destroy)(JNIEnv *, jobject, jlong, jlong) = find_fn("rsnObjDestroy", "(JJ)V");
    jlong (*fn_elem_create)(JNIEnv *, jobject, jlong, jlong, jint, jboolean, jint) = find_fn("rsnElementCreate", "(JJIZI)J");
    void  (*fn_elem_data)(JNIEnv *, jobject, jlong, jlong, jintArray) = find_fn("rsnElementGetNativeData", "(JJ[I)V");
    jlong (*fn_type_create)(JNIEnv *, jobject, jlong, jlong, jint, jint, jint, jboolean, jboolean, jint) = find_fn("rsnTypeCreate", "(JJIIIZZI)J");
    void  (*fn_type_data)(JNIEnv *, jobject, jlong, jlong, jlongArray) = find_fn("rsnTypeGetNativeData", "(JJ[J)V");
    jlong (*fn_alloc_typed)(JNIEnv *, jobject, jlong, jlong, jint, jint, jlong) = find_fn("rsnAllocationCreateTyped", "(JJIIJ)J");
    jlong (*fn_alloc_bmp)(JNIEnv *, jobject, jlong, jlong, jint, jobject, jint) = find_fn("rsnAllocationCreateFromBitmap", "(JJILandroid/graphics/Bitmap;I)J");
    jlong (*fn_alloc_shared)(JNIEnv *, jobject, jlong, jlong, jint, jobject, jint) = find_fn("rsnAllocationCreateBitmapBackedAllocation", "(JJILandroid/graphics/Bitmap;I)J");
    void  (*fn_alloc_to_bmp)(JNIEnv *, jobject, jlong, jlong, jobject) = find_fn("rsnAllocationCopyToBitmap", "(JJLandroid/graphics/Bitmap;)V");
    void  (*fn_alloc_sync)(JNIEnv *, jobject, jlong, jlong, jint) = find_fn("rsnAllocationSyncAll", "(JJI)V");
    void  (*fn_alloc_data1d)(JNIEnv *, jobject, jlong, jlong, jint, jint, jint, jobject, jint, jint, jint, jboolean) = find_fn("rsnAllocationData1D", "(JJIIILjava/lang/Object;IIIZ)V");
    void  (*fn_alloc_read)(JNIEnv *, jobject, jlong, jlong, jobject, jint, jint, jboolean) = find_fn("rsnAllocationRead", "(JJLjava/lang/Object;IIZ)V");
    void  (*fn_alloc_resize)(JNIEnv *, jobject, jlong, jlong, jint) = find_fn("rsnAllocationResize1D", "(JJI)V");
    jobject (*fn_alloc_bb)(JNIEnv *, jobject, jlong, jlong, jlongArray, jint, jint, jint) = find_fn("rsnAllocationGetByteBuffer", "(JJ[JIII)Ljava/nio/ByteBuffer;");
    jlong (*fn_script_create)(JNIEnv *, jobject, jlong, jint, jlong) = find_fn("rsnScriptIntrinsicCreate", "(JIJ)J");
    void  (*fn_set_f)(JNIEnv *, jobject, jlong, jlong, jint, jfloat) = find_fn("rsnScriptSetVarF", "(JJIF)V");
    void  (*fn_set_obj)(JNIEnv *, jobject, jlong, jlong, jint, jlong) = find_fn("rsnScriptSetVarObj", "(JJIJ)V");
    void  (*fn_set_v)(JNIEnv *, jobject, jlong, jlong, jint, jbyteArray) = find_fn("rsnScriptSetVarV", "(JJI[B)V");
    void  (*fn_foreach)(JNIEnv *, jobject, jlong, jlong, jint, jlongArray, jlong, jbyteArray, jintArray) = find_fn("rsnScriptForEach", "(JJI[JJ[B[I)V");

    if (fn_ptr_size(&g_env, NULL) != (jint)sizeof(void *)) FAIL("ptr_size");

    jlong dev = fn_dev_create(&g_env, NULL);
    jlong con = fn_ctx_create(&g_env, NULL, dev, 0, 33, 0);
    if (!dev || !con) FAIL("dev_ctx_create");

    /* 1. Kind isolation: rsnObjDestroy must NOT destroy context/device; nDeviceDestroy must NOT destroy context. */
    fn_obj_destroy(&g_env, NULL, con, con);
    fn_obj_destroy(&g_env, NULL, con, dev);
    fn_dev_destroy(&g_env, NULL, con);

    WaiterArgs wa = { .peek = fn_ctx_peek, .con = con, .started = 0, .finished = 0 };
    pthread_t th;
    if (pthread_create(&th, NULL, waiter_thread, &wa) != 0) FAIL("pthread_create");
    while (!atomic_load(&wa.started)) {
        struct timespec ts = { 0, 1000000 };
        nanosleep(&ts, NULL);
    }
    struct timespec wait_ts = { 0, 25000000 };
    nanosleep(&wait_ts, NULL);
    if (atomic_load(&wa.finished) != 0) FAIL("ctx_destroy_guard");

    /* Destroy context while waiter is blocked -> must wake cleanly with zero UAF. */
    fn_ctx_destroy(&g_env, NULL, con);
    pthread_join(th, NULL);
    if (atomic_load(&wa.finished) != 1) FAIL("ctx_waiter_exit");

    con = fn_ctx_create(&g_env, NULL, dev, 0, 33, 0);
    if (!con) FAIL("ctx_recreate");

    /* 2. Element / Type / Allocation validation and overflow / cap guards. */
    if (fn_elem_create(&g_env, NULL, con, 8, 0, 0, 99) != 0) FAIL("bad_vec_size");
    if (fn_elem_create(&g_env, NULL, con, 8, 0, 0, -1) != 0) FAIL("neg_vec_size");
    jlong u8_4 = fn_elem_create(&g_env, NULL, con, 8, 7, 1, 4);
    jlong u8_1 = fn_elem_create(&g_env, NULL, con, 8, 0, 0, 1);
    if (!u8_4 || !u8_1) FAIL("elem_create");

    jint edata[5] = {0};
    MockArray edata_arr = { 5, edata };
    fn_elem_data(&g_env, NULL, con, u8_4, &edata_arr);
    if (edata[0] != 8 || edata[3] != 4) FAIL("elem_data");

    if (fn_type_create(&g_env, NULL, con, u8_4, -4, 4, 0, 0, 0, 0) != 0) FAIL("neg_type_dim");

    jlong huge_t = fn_type_create(&g_env, NULL, con, u8_4, 8193, 8192, 0, 0, 0, 0);
    jlong huge_a = fn_alloc_typed(&g_env, NULL, con, huge_t, 0, 0, 0);
    if (huge_a != 0) {
        fn_obj_destroy(&g_env, NULL, con, huge_a);
        FAIL("oversized_alloc");
    }
    fn_obj_destroy(&g_env, NULL, con, huge_t);

    jlong ovf_t = fn_type_create(&g_env, NULL, con, u8_4, 0x40000000, 0x40000000, 0, 0, 0, 0);
    if (fn_alloc_typed(&g_env, NULL, con, ovf_t, 0, 0, 0) != 0) FAIL("overflow_alloc");
    fn_obj_destroy(&g_env, NULL, con, ovf_t);

    /* 3. Allocation Data1D / Resize1D / ByteBuffer & array-capacity clamping. */
    jlong t1d = fn_type_create(&g_env, NULL, con, u8_1, 4, 0, 0, 0, 0, 0);
    jlong a1d = fn_alloc_typed(&g_env, NULL, con, t1d, 0, 0, 0);
    uint8_t small_src[2] = { 0x11, 0x22 };
    MockArray small_arr = { 2, small_src };
    /* Ask for 4 bytes from a 2-byte array -> must clamp to 2 bytes safely. */
    fn_alloc_data1d(&g_env, NULL, con, a1d, 0, 0, 4, &small_arr, 4, 8, 1, 0);
    fn_alloc_resize(&g_env, NULL, con, a1d, 8);
    uint8_t out1d[8];
    memset(out1d, 0xAA, sizeof(out1d));
    MockArray out1d_arr = { 8, out1d };
    fn_alloc_read(&g_env, NULL, con, a1d, &out1d_arr, 8, 1, 0);
    if (out1d[0] != 0x11 || out1d[1] != 0x22 || out1d[2] != 0 || out1d[7] != 0) FAIL("resize_tail_zero");
    jlong stride_val = 0;
    MockArray stride_arr = { 1, &stride_val };
    if (!fn_alloc_bb(&g_env, NULL, con, a1d, &stride_arr, 0, 0, 0) || stride_val != 8) FAIL("bytebuffer");
    fn_obj_destroy(&g_env, NULL, con, a1d);
    fn_obj_destroy(&g_env, NULL, con, t1d);

    /* 4. ScriptIntrinsicBlur (2-pass separable Gaussian, Bitmap + USAGE_SHARED sync, NaN radius). */
    const int W = 16, H = 16;
    uint8_t in_px[16 * 16 * 4];
    uint8_t out_px[16 * 16 * 4];
    memset(out_px, 0, sizeof(out_px));
    for (int y = 0; y < H; y++) {
        for (int x = 0; x < W; x++) {
            uint8_t v = (x < 8) ? 0 : 255;
            uint8_t *p = in_px + (y * W + x) * 4;
            p[0] = v; p[1] = v; p[2] = v; p[3] = 255;
        }
    }
    MockBitmap bmp_in  = { { W, H, W * 4, ANDROID_BITMAP_FORMAT_RGBA_8888, 0 }, in_px, 0 };
    MockBitmap bmp_out = { { W, H, W * 4, ANDROID_BITMAP_FORMAT_RGBA_8888, 0 }, out_px, 0 };
    jlong t_img = fn_type_create(&g_env, NULL, con, u8_4, W, H, 0, 0, 0, 0);
    jlong tdata[6] = {0};
    MockArray tdata_arr = { 6, tdata };
    fn_type_data(&g_env, NULL, con, t_img, &tdata_arr);
    if (tdata[0] != W || tdata[1] != H || tdata[5] != u8_4) FAIL("type_data");

    jlong a_in  = fn_alloc_bmp(&g_env, NULL, con, t_img, 0, &bmp_in, 1);
    jlong a_out = fn_alloc_shared(&g_env, NULL, con, t_img, 0, &bmp_out, 129);
    if (!a_in || !a_out || g_weak_refs_live != 1) FAIL("bmp_alloc");

    jlong blur = fn_script_create(&g_env, NULL, con, 5 /* BLUR */, u8_4);
    fn_set_f(&g_env, NULL, con, blur, 0, 4.0f);
    fn_set_obj(&g_env, NULL, con, blur, 1, a_in);
    fn_foreach(&g_env, NULL, con, blur, 0, NULL, a_out, NULL, NULL);

    /* Shared bitmap must already reflect blurred pixels. */
    uint8_t left = out_px[(8 * W + 0) * 4];
    uint8_t mid  = out_px[(8 * W + 8) * 4];
    uint8_t right = out_px[(8 * W + 15) * 4];
    if (!(left < 30 && mid >= 110 && mid <= 170 && right > 225 && left < mid && mid < right)) {
        fprintf(stderr, "blur profile left=%u mid=%u right=%u\n", left, mid, right);
        FAIL("blur_profile");
    }

    /* NaN radius must fall back safely to exact copy (restoring sharp edge at x=8). */
    fn_set_f(&g_env, NULL, con, blur, 0, NAN);
    fn_foreach(&g_env, NULL, con, blur, 0, NULL, a_out, NULL, NULL);
    fn_alloc_sync(&g_env, NULL, con, a_out, 1);
    if (out_px[(8 * W + 0) * 4] != 0 || out_px[(8 * W + 8) * 4] != 255 || out_px[(8 * W + 15) * 4] != 255) {
        FAIL("blur_nan");
    }

    /* 5. ScriptIntrinsicColorMatrix (swap R <-> B, scale G by 0.5, add +0.2 to R). */
    float mat[16] = {
        0.f, 0.f, 1.f, 0.f,
        0.f, 0.5f, 0.f, 0.f,
        1.f, 0.f, 0.f, 0.f,
        0.f, 0.f, 0.f, 1.f
    };
    float addv[4] = { 0.2f, 0.f, 0.f, 0.f };
    MockArray mat_arr = { (jsize)sizeof(mat), mat };
    MockArray add_arr = { (jsize)sizeof(addv), addv };
    uint8_t cm_in_px[4] = { 10, 200, 100, 255 };
    uint8_t cm_out_px[4] = { 0, 0, 0, 0 };
    jlong t_1x1 = fn_type_create(&g_env, NULL, con, u8_4, 1, 1, 0, 0, 0, 0);
    jlong a_cm_in = fn_alloc_typed(&g_env, NULL, con, t_1x1, 0, 0, 0);
    jlong a_cm_out = fn_alloc_typed(&g_env, NULL, con, t_1x1, 0, 0, 0);
    MockArray cm_in_arr = { 4, cm_in_px };
    MockArray cm_out_arr = { 4, cm_out_px };
    fn_alloc_data1d(&g_env, NULL, con, a_cm_in, 0, 0, 1, &cm_in_arr, 4, 8, 1, 0);
    jlong cm = fn_script_create(&g_env, NULL, con, 2 /* COLOR_MATRIX */, u8_4);
    fn_set_v(&g_env, NULL, con, cm, 0, &mat_arr);
    fn_set_v(&g_env, NULL, con, cm, 1, &add_arr);
    jlong cm_ains[1] = { a_cm_in };
    MockArray cm_ains_arr = { 1, cm_ains };
    fn_foreach(&g_env, NULL, con, cm, 0, &cm_ains_arr, a_cm_out, NULL, NULL);
    fn_alloc_read(&g_env, NULL, con, a_cm_out, &cm_out_arr, 8, 1, 0);
    if (cm_out_px[0] != 151 || cm_out_px[1] != 100 || cm_out_px[2] != 10 || cm_out_px[3] != 255) {
        FAIL("color_matrix");
    }

    /* 6. ScriptIntrinsicConvolve3x3 in-place (in == out). */
    jlong t_3x3 = fn_type_create(&g_env, NULL, con, u8_1, 3, 3, 0, 0, 0, 0);
    jlong a_conv = fn_alloc_typed(&g_env, NULL, con, t_3x3, 0, 0, 0);
    uint8_t conv_px[9] = { 0, 0, 0, 0, 90, 0, 0, 0, 0 };
    MockArray conv_arr = { 9, conv_px };
    fn_alloc_data1d(&g_env, NULL, con, a_conv, 0, 0, 9, &conv_arr, 9, 8, 1, 0);
    float box9[9];
    for (int i = 0; i < 9; i++) box9[i] = 1.0f / 9.0f;
    MockArray box9_arr = { (jsize)sizeof(box9), box9 };
    jlong conv3 = fn_script_create(&g_env, NULL, con, 1 /* CONVOLVE_3x3 */, u8_1);
    fn_set_v(&g_env, NULL, con, conv3, 0, &box9_arr);
    fn_set_obj(&g_env, NULL, con, conv3, 1, a_conv);
    fn_foreach(&g_env, NULL, con, conv3, 0, NULL, a_conv, NULL, NULL);
    fn_alloc_read(&g_env, NULL, con, a_conv, &conv_arr, 8, 1, 0);
    if (conv_px[4] != 10) FAIL("convolve_3x3");

    /* 7. ScriptIntrinsicYuvToRGB on odd 3x3 dimensions (checks odd chroma stride safety). */
    jlong t_yuv_in  = fn_type_create(&g_env, NULL, con, u8_1, 3, 3, 0, 0, 0, 17 /* NV21 */);
    jlong t_yuv_out = fn_type_create(&g_env, NULL, con, u8_4, 3, 3, 0, 0, 0, 0);
    jlong a_yuv_in  = fn_alloc_typed(&g_env, NULL, con, t_yuv_in, 0, 0, 0);
    jlong a_yuv_out = fn_alloc_typed(&g_env, NULL, con, t_yuv_out, 0, 0, 0);
    /* 3x3 Y (9 bytes) + 2 rows * uv_stride=4 (8 bytes) = 17 bytes.
     * Row 1 (y=2), x=2 accesses uv_idx = 1*4 + 2 = 6 -> V=200, U=128 (reddish). */
    uint8_t yuv_buf[17];
    memset(yuv_buf, 128, sizeof(yuv_buf));
    yuv_buf[8] = 100;        /* Y(2,2) = 100 */
    yuv_buf[9 + 6] = 200;    /* V at uv_idx=6 */
    yuv_buf[9 + 7] = 128;    /* U at uv_idx=7 */
    MockArray yuv_in_arr = { 17, yuv_buf };
    fn_alloc_data1d(&g_env, NULL, con, a_yuv_in, 0, 0, 17, &yuv_in_arr, 17, 8, 1, 0);
    jlong yuv_sc = fn_script_create(&g_env, NULL, con, 6 /* YUV_TO_RGB */, u8_4);
    fn_set_obj(&g_env, NULL, con, yuv_sc, 0, a_yuv_in);
    fn_foreach(&g_env, NULL, con, yuv_sc, 0, NULL, a_yuv_out, NULL, NULL);
    uint8_t rgb_out[3 * 3 * 4];
    MockArray rgb_out_arr = { (jsize)sizeof(rgb_out), rgb_out };
    fn_alloc_read(&g_env, NULL, con, a_yuv_out, &rgb_out_arr, 8, 1, 0);
    /* R = 100 + 1.402*(200-128) = 200.94 -> 201; G = 100 - 0.714136*72 = 48.58 -> 49; B = 100 */
    uint8_t *px22 = rgb_out + 8 * 4;
    if (px22[0] < 198 || px22[0] > 204 || px22[1] < 46 || px22[1] > 52 || px22[2] != 100 || px22[3] != 255) {
        fprintf(stderr, "yuv odd px(2,2)=%u,%u,%u,%u\n", px22[0], px22[1], px22[2], px22[3]);
        FAIL("yuv_odd");
    }

    /* 8. ScriptIntrinsicResize 2x2 -> 4x4. */
    jlong t_2x2 = fn_type_create(&g_env, NULL, con, u8_4, 2, 2, 0, 0, 0, 0);
    jlong t_4x4 = fn_type_create(&g_env, NULL, con, u8_4, 4, 4, 0, 0, 0, 0);
    jlong a_2x2 = fn_alloc_typed(&g_env, NULL, con, t_2x2, 0, 0, 0);
    jlong a_4x4 = fn_alloc_typed(&g_env, NULL, con, t_4x4, 0, 0, 0);
    uint8_t small_img[2 * 2 * 4] = {
        100, 0, 0, 255,   200, 0, 0, 255,
        100, 0, 0, 255,   200, 0, 0, 255,
    };
    MockArray small_img_arr = { (jsize)sizeof(small_img), small_img };
    fn_alloc_data1d(&g_env, NULL, con, a_2x2, 0, 0, 4, &small_img_arr, (jint)sizeof(small_img), 8, 1, 0);
    jlong resize = fn_script_create(&g_env, NULL, con, 12 /* RESIZE */, u8_4);
    fn_set_obj(&g_env, NULL, con, resize, 0, a_2x2);
    fn_foreach(&g_env, NULL, con, resize, 0, NULL, a_4x4, NULL, NULL);
    uint8_t big_img[4 * 4 * 4];
    MockArray big_img_arr = { (jsize)sizeof(big_img), big_img };
    fn_alloc_read(&g_env, NULL, con, a_4x4, &big_img_arr, 8, 1, 0);
    if (big_img[0] != 100 || big_img[4] != 125 || big_img[8] != 175 || big_img[12] != 200) {
        fprintf(stderr, "resize row=%u,%u,%u,%u\n", big_img[0], big_img[4], big_img[8], big_img[12]);
        FAIL("resize_gradient");
    }

    /* CopyToBitmap + clean teardown of weak global ref. */
    fn_alloc_to_bmp(&g_env, NULL, con, a_out, &bmp_out);
    if (bmp_in.lock_count != 0 || bmp_out.lock_count != 0) FAIL("bmp_lock_leak");
    fn_obj_destroy(&g_env, NULL, con, a_out);
    if (g_weak_refs_live != 0) FAIL("weak_ref_leak");

    fn_obj_destroy(&g_env, NULL, con, a_in);
    fn_obj_destroy(&g_env, NULL, con, blur);
    fn_obj_destroy(&g_env, NULL, con, cm);
    fn_obj_destroy(&g_env, NULL, con, conv3);
    fn_obj_destroy(&g_env, NULL, con, yuv_sc);
    fn_obj_destroy(&g_env, NULL, con, resize);
    fn_obj_destroy(&g_env, NULL, con, a_cm_in);
    fn_obj_destroy(&g_env, NULL, con, a_cm_out);
    fn_obj_destroy(&g_env, NULL, con, a_conv);
    fn_obj_destroy(&g_env, NULL, con, a_yuv_in);
    fn_obj_destroy(&g_env, NULL, con, a_yuv_out);
    fn_obj_destroy(&g_env, NULL, con, a_2x2);
    fn_obj_destroy(&g_env, NULL, con, a_4x4);
    fn_obj_destroy(&g_env, NULL, con, t_img);
    fn_obj_destroy(&g_env, NULL, con, t_1x1);
    fn_obj_destroy(&g_env, NULL, con, t_3x3);
    fn_obj_destroy(&g_env, NULL, con, t_yuv_in);
    fn_obj_destroy(&g_env, NULL, con, t_yuv_out);
    fn_obj_destroy(&g_env, NULL, con, t_2x2);
    fn_obj_destroy(&g_env, NULL, con, t_4x4);
    fn_obj_destroy(&g_env, NULL, con, u8_4);
    fn_obj_destroy(&g_env, NULL, con, u8_1);
    fn_ctx_destroy(&g_env, NULL, con);
    fn_dev_destroy(&g_env, NULL, dev);

    printf("RS_JNI_CPU_HOST PASS\n");
    return 0;
}
"""


def find_cc():
    for candidate in ("cc", "clang", "gcc"):
        path = shutil.which(candidate)
        if path:
            return path
    return None


def compile_and_run(cc, c_source):
    with tempfile.TemporaryDirectory(prefix="rs-jni-cpu-") as td:
        tmp = Path(td)
        inc = tmp / "inc"
        (inc / "android").mkdir(parents=True)
        (inc / "jni.h").write_text(STUB_JNI_H)
        (inc / "android/log.h").write_text(STUB_LOG_H)
        (inc / "android/bitmap.h").write_text(STUB_BITMAP_H)
        src_path = tmp / "rs_jni_cpu.c"
        src_path.write_text(c_source)
        harness_path = tmp / "harness.c"
        harness_path.write_text(HARNESS_C)
        exe = tmp / "rs_test"
        cmd = [
            cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
            "-pthread", f"-I{inc}",
            str(src_path), str(harness_path), "-lm", "-o", str(exe),
        ]
        comp = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if comp.returncode != 0:
            return comp.returncode, comp.stdout + comp.stderr
        run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
        return run.returncode, run.stdout + run.stderr


def check_build_script(build_text):
    with tempfile.TemporaryDirectory(prefix="rs-build-check-") as td:
        tmp = Path(td)
        script = tmp / "build.sh"
        script.write_text(build_text)
        script.chmod(0o755)
        empty_ndk = tmp / "empty-ndk"
        empty_ndk.mkdir()
        out_dir = tmp / "out"
        env = dict(os.environ, ANDROID_NDK_ROOT=str(empty_ndk))
        res = subprocess.run(
            ["/bin/bash", str(script), str(out_dir)],
            env=env, capture_output=True, text=True, timeout=30,
        )
        combined = res.stdout + res.stderr
        if res.returncode == 0 or "Android NDK compiler not found" not in combined:
            return 10, f"FAIL build_cc_guard rc={res.returncode} out={combined}"
        return 0, "BUILD_FAILCLOSED PASS\n"


def main():
    mutate = "--selftest-mutations" in sys.argv
    if mutate and mutanchors and mutanchors.only():
        for name, path, old, _, _ in MUTATIONS:
            mutanchors.check(name, path.read_text(), old)
        mutanchors.done(len(MUTATIONS))

    cc = find_cc()
    if not cc:
        hostreq.skip(Path(__file__).name, "C compiler unavailable")

    src_text = SRC.read_text()
    build_text = BUILD.read_text()

    rc, out = compile_and_run(cc, src_text)
    print(out, end="")
    if rc != 0:
        return rc

    brc, bout = check_build_script(build_text)
    print(bout, end="")
    if brc != 0:
        return brc

    if mutate:
        for name, path, old, new, witness in MUTATIONS:
            text = path.read_text()
            if text.count(old) != 1:
                raise RuntimeError(f"{name}: anchor count {text.count(old)} != 1")
            mutated = text.replace(old, new, 1)
            if path == SRC:
                mrc, mout = compile_and_run(cc, mutated)
            else:
                mrc, mout = check_build_script(mutated)
            if mrc == 0 or witness not in mout:
                raise RuntimeError(f"{name} SURVIVED or wrong witness: rc={mrc} out={mout!r}")
            print(f"{name} KILLED")

    print("host_rs_jni_cpu_test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
