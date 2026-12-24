#!/usr/bin/env python3
"""Host C test for RC-53b: EGL_CONFIG_ID preservation on promoted EGL configs.

Compiles the real src/framework/gpu-mali/egl-glue/glue_display.c against host EGL
headers with ASan + UBSan and a mock Mali/Mesa slot table, verifying:
  1. RGB_565 window-capable config (ID=25) is promoted to 8-8-8-8 (ID=1) on
     eglCreateContext and eglCreatePbufferSurface, while eglQueryContext(..., EGL_CONFIG_ID)
     and eglQuerySurface(..., EGL_CONFIG_ID) return the caller's original ID (25).
  2. Other attributes (EGL_CONTEXT_CLIENT_TYPE, EGL_WIDTH) pass through untouched.
  3. eglDestroyContext forgets the promoted handle; subsequent handle reuse with an
     unpromoted RGBA_8888 config returns ID=1 (not stale 25).
  4. Handle reuse without explicit destroy (e.g. after eglTerminate) also clears stale
     promoted state when the new config is not promoted.
  5. Blob errors (EGL_FALSE) propagate untouched without clobbering *value.
  6. Window-surface helpers (glue_record_promoted_config_id / glue_forget_promoted_handle)
     preserve and release EGL_CONFIG_ID for eglQuerySurface.
  7. eglGetProcAddress returns our typed wrappers for eglDestroyContext, eglQueryContext,
     and eglQuerySurface, and gen_thunks.sh lists all three in TYPED.

Run: PATH=/usr/bin:/bin python3 tool/tests/host_egl_query_config_id_test.py
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

NAME = "host_egl_query_config_id_test"
ROOT = Path(__file__).resolve().parents[2]
GLUE_DIR = ROOT / "src/framework/gpu-mali/egl-glue"
GLUE_DISPLAY = GLUE_DIR / "glue_display.c"
GEN_THUNKS = GLUE_DIR / "gen_thunks.sh"

SLOTS = r'''
#ifndef GLUE_SLOTS_H
#define GLUE_SLOTS_H
#define GLUE_SLOT_COUNT 16
extern void *g_mali_slots[GLUE_SLOT_COUNT];
#define GLUE_SLOT_eglGetDisplay 0
#define GLUE_SLOT_eglQueryString 1
#define GLUE_SLOT_eglGetProcAddress 2
#define GLUE_SLOT_eglChooseConfig 3
#define GLUE_SLOT_eglGetConfigs 4
#define GLUE_SLOT_eglGetConfigAttrib 5
#define GLUE_SLOT_eglCreateContext 6
#define GLUE_SLOT_eglDestroyContext 7
#define GLUE_SLOT_eglQueryContext 8
#define GLUE_SLOT_eglCreatePbufferSurface 9
#define GLUE_SLOT_eglQuerySurface 10
#endif
'''

DRIVER = r'''
#define EGL_EGLEXT_PROTOTYPES
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glue_slots.h"

extern void glue_record_promoted_config_id(EGLDisplay dpy, void *handle, int is_ctx,
                                           EGLConfig orig_cfg, EGLConfig use_cfg);
extern void glue_forget_promoted_handle(EGLDisplay dpy, void *handle, int is_ctx);

/* Symbols defined in glue_window.c referenced by k_glue_entries[] in glue_display.c */
EGLAPI EGLSurface EGLAPIENTRY eglCreateWindowSurface(EGLDisplay d, EGLConfig c,
                                                     EGLNativeWindowType w, const EGLint *a)
{ (void)d; (void)c; (void)w; (void)a; return EGL_NO_SURFACE; }
EGLAPI EGLBoolean EGLAPIENTRY eglDestroySurface(EGLDisplay d, EGLSurface s)
{ (void)d; (void)s; return EGL_TRUE; }
EGLAPI EGLImageKHR EGLAPIENTRY eglCreateImageKHR(EGLDisplay d, EGLContext c, EGLenum t,
                                                 EGLClientBuffer b, const EGLint *a)
{ (void)d; (void)c; (void)t; (void)b; (void)a; return EGL_NO_IMAGE_KHR; }
EGLAPI EGLint EGLAPIENTRY eglGetError(void) { return EGL_SUCCESS; }
EGLAPI EGLSurface EGLAPIENTRY eglCreatePlatformWindowSurfaceEXT(EGLDisplay d, EGLConfig c,
                                                                void *w, const EGLint *a)
{ (void)d; (void)c; (void)w; (void)a; return EGL_NO_SURFACE; }
EGLAPI EGLSurface EGLAPIENTRY eglCreatePlatformPixmapSurfaceEXT(EGLDisplay d, EGLConfig c,
                                                                void *p, const EGLint *a)
{ (void)d; (void)c; (void)p; (void)a; return EGL_NO_SURFACE; }

static int g_fails = 0;
#define CHECK(cond, ...) do { \
    if (!(cond)) { \
        g_fails++; \
        fprintf(stderr, "FAIL %s:%d: ", __FILE__, __LINE__); \
        fprintf(stderr, __VA_ARGS__); \
        fprintf(stderr, "\n"); \
    } else { \
        printf("ok: "); \
        printf(__VA_ARGS__); \
        printf("\n"); \
    } \
} while (0)

void glue_log(int level, const char *fmt, ...)
{
    (void)level;
    (void)fmt;
}

/* ---- Mock Mali/Mesa EGL configs & objects ---- */
struct mock_cfg {
    EGLint id, r, g, b, a, depth, stencil, samples, sb, rt, st;
};

static struct mock_cfg k_cfg_rgba8888 = {
    1, 8, 8, 8, 8, 24, 8, 0, 0,
    EGL_OPENGL_ES2_BIT | EGL_OPENGL_ES3_BIT,
    EGL_WINDOW_BIT | EGL_PBUFFER_BIT
};
static struct mock_cfg k_cfg_rgb565 = {
    25, 5, 6, 5, 0, 24, 8, 0, 0,
    EGL_OPENGL_ES2_BIT | EGL_OPENGL_ES3_BIT,
    EGL_WINDOW_BIT | EGL_PBUFFER_BIT
};

static EGLConfig g_last_ctx_cfg = NULL;
static EGLConfig g_last_surf_cfg = NULL;
static EGLContext g_fixed_ctx = (EGLContext)(uintptr_t)0x1001;
static EGLSurface g_fixed_pbuf = (EGLSurface)(uintptr_t)0x2001;
static EGLSurface g_fixed_win = (EGLSurface)(uintptr_t)0x3001;
static EGLint g_ctx_blob_cfg_id = 0;
static EGLint g_surf_blob_cfg_id = 0;
static int g_fail_next_query = 0;

static EGLDisplay mock_getDisplay(EGLNativeDisplayType id) { (void)id; return (EGLDisplay)(uintptr_t)0x1; }
static const char *mock_queryString(EGLDisplay d, EGLint n) { (void)d; (void)n; return ""; }
static __eglMustCastToProperFunctionPointerType mock_getProcAddress(const char *n) { (void)n; return NULL; }

static EGLBoolean mock_getConfigAttrib(EGLDisplay d, EGLConfig c, EGLint attr, EGLint *val)
{
    const struct mock_cfg *mc = (const struct mock_cfg *)c;
    (void)d;
    if (!mc || !val) return EGL_FALSE;
    switch (attr) {
    case EGL_CONFIG_ID: *val = mc->id; return EGL_TRUE;
    case EGL_RED_SIZE: *val = mc->r; return EGL_TRUE;
    case EGL_GREEN_SIZE: *val = mc->g; return EGL_TRUE;
    case EGL_BLUE_SIZE: *val = mc->b; return EGL_TRUE;
    case EGL_ALPHA_SIZE: *val = mc->a; return EGL_TRUE;
    case EGL_DEPTH_SIZE: *val = mc->depth; return EGL_TRUE;
    case EGL_STENCIL_SIZE: *val = mc->stencil; return EGL_TRUE;
    case EGL_SAMPLES: *val = mc->samples; return EGL_TRUE;
    case EGL_SAMPLE_BUFFERS: *val = mc->sb; return EGL_TRUE;
    case EGL_RENDERABLE_TYPE: *val = mc->rt; return EGL_TRUE;
    case EGL_SURFACE_TYPE: *val = mc->st; return EGL_TRUE;
    default: return EGL_FALSE;
    }
}

static EGLBoolean mock_chooseConfig(EGLDisplay d, const EGLint *attribs, EGLConfig *configs,
                                    EGLint config_size, EGLint *num_config)
{
    EGLint req_r = 0, req_a = -1;
    (void)d;
    if (attribs) {
        for (int i = 0; attribs[i] != EGL_NONE; i += 2) {
            if (attribs[i] == EGL_RED_SIZE) req_r = attribs[i + 1];
            if (attribs[i] == EGL_ALPHA_SIZE) req_a = attribs[i + 1];
        }
    }
    /* Simulate Adreno/Freedreno where RGBX_8888 (a==0) isn't matched strictly, forcing RGBA_8888 fallback */
    if (req_r == 8 && req_a == 0) {
        *num_config = 0;
        return EGL_TRUE;
    }
    if (configs && config_size >= 1) {
        configs[0] = (EGLConfig)&k_cfg_rgba8888;
        *num_config = 1;
        return EGL_TRUE;
    }
    *num_config = 1;
    return EGL_TRUE;
}

static EGLBoolean mock_getConfigs(EGLDisplay d, EGLConfig *configs, EGLint sz, EGLint *num)
{
    (void)d;
    if (configs && sz >= 2) {
        configs[0] = (EGLConfig)&k_cfg_rgb565;
        configs[1] = (EGLConfig)&k_cfg_rgba8888;
        *num = 2;
    } else {
        *num = 2;
    }
    return EGL_TRUE;
}

static EGLContext mock_createContext(EGLDisplay d, EGLConfig c, EGLContext share, const EGLint *a)
{
    const struct mock_cfg *mc = (const struct mock_cfg *)c;
    (void)d; (void)share; (void)a;
    g_last_ctx_cfg = c;
    g_ctx_blob_cfg_id = mc ? mc->id : -1;
    return g_fixed_ctx;
}

static EGLBoolean mock_destroyContext(EGLDisplay d, EGLContext c)
{
    (void)d; (void)c;
    return EGL_TRUE;
}

static EGLBoolean mock_queryContext(EGLDisplay d, EGLContext c, EGLint attr, EGLint *val)
{
    (void)d; (void)c;
    if (g_fail_next_query) {
        g_fail_next_query = 0;
        return EGL_FALSE;
    }
    if (attr == EGL_CONFIG_ID) {
        *val = g_ctx_blob_cfg_id;
        return EGL_TRUE;
    }
    if (attr == EGL_CONTEXT_CLIENT_TYPE) {
        *val = EGL_OPENGL_ES_API;
        return EGL_TRUE;
    }
    return EGL_FALSE;
}

static EGLSurface mock_createPbufferSurface(EGLDisplay d, EGLConfig c, const EGLint *a)
{
    const struct mock_cfg *mc = (const struct mock_cfg *)c;
    (void)d; (void)a;
    g_last_surf_cfg = c;
    g_surf_blob_cfg_id = mc ? mc->id : -1;
    return g_fixed_pbuf;
}

static EGLBoolean mock_querySurface(EGLDisplay d, EGLSurface s, EGLint attr, EGLint *val)
{
    (void)d; (void)s;
    if (g_fail_next_query) {
        g_fail_next_query = 0;
        return EGL_FALSE;
    }
    if (attr == EGL_CONFIG_ID) {
        *val = g_surf_blob_cfg_id;
        return EGL_TRUE;
    }
    if (attr == EGL_WIDTH) {
        *val = 128;
        return EGL_TRUE;
    }
    return EGL_FALSE;
}

void *g_mali_slots[GLUE_SLOT_COUNT] = {
    [GLUE_SLOT_eglGetDisplay] = (void *)mock_getDisplay,
    [GLUE_SLOT_eglQueryString] = (void *)mock_queryString,
    [GLUE_SLOT_eglGetProcAddress] = (void *)mock_getProcAddress,
    [GLUE_SLOT_eglChooseConfig] = (void *)mock_chooseConfig,
    [GLUE_SLOT_eglGetConfigs] = (void *)mock_getConfigs,
    [GLUE_SLOT_eglGetConfigAttrib] = (void *)mock_getConfigAttrib,
    [GLUE_SLOT_eglCreateContext] = (void *)mock_createContext,
    [GLUE_SLOT_eglDestroyContext] = (void *)mock_destroyContext,
    [GLUE_SLOT_eglQueryContext] = (void *)mock_queryContext,
    [GLUE_SLOT_eglCreatePbufferSurface] = (void *)mock_createPbufferSurface,
    [GLUE_SLOT_eglQuerySurface] = (void *)mock_querySurface,
};

int main(void)
{
    EGLDisplay dpy = (EGLDisplay)(uintptr_t)0x1;
    EGLConfig cfg565 = (EGLConfig)&k_cfg_rgb565;
    EGLConfig cfg8888 = (EGLConfig)&k_cfg_rgba8888;
    EGLint val = -1;

    /* 1. Promoted RGB565 context: blob receives RGBA8888, eglQueryContext reports ID=25 */
    EGLContext ctx = eglCreateContext(dpy, cfg565, EGL_NO_CONTEXT, NULL);
    CHECK(ctx == g_fixed_ctx, "eglCreateContext returned context");
    CHECK(g_last_ctx_cfg == cfg8888, "blob received promoted RGBA8888 config");
    CHECK(eglQueryContext(dpy, ctx, EGL_CONFIG_ID, &val) == EGL_TRUE && val == 25,
          "eglQueryContext(EGL_CONFIG_ID) returned caller RGB565 ID 25 (got %d)", val);
    val = -1;
    CHECK(eglQueryContext(dpy, ctx, EGL_CONTEXT_CLIENT_TYPE, &val) == EGL_TRUE && val == EGL_OPENGL_ES_API,
          "eglQueryContext(EGL_CONTEXT_CLIENT_TYPE) passed through untouched");

    /* 2. Promoted RGB565 pbuffer: blob receives RGBA8888, eglQuerySurface reports ID=25 */
    EGLSurface pbuf = eglCreatePbufferSurface(dpy, cfg565, NULL);
    CHECK(pbuf == g_fixed_pbuf, "eglCreatePbufferSurface returned surface");
    CHECK(g_last_surf_cfg == cfg8888, "pbuffer blob received promoted RGBA8888 config");
    val = -1;
    CHECK(eglQuerySurface(dpy, pbuf, EGL_CONFIG_ID, &val) == EGL_TRUE && val == 25,
          "eglQuerySurface(EGL_CONFIG_ID) returned caller RGB565 ID 25 (got %d)", val);
    val = -1;
    CHECK(eglQuerySurface(dpy, pbuf, EGL_WIDTH, &val) == EGL_TRUE && val == 128,
          "eglQuerySurface(EGL_WIDTH) passed through untouched");

    /* 3. Blob query failure must NOT clobber *value */
    val = 777;
    g_fail_next_query = 1;
    CHECK(eglQueryContext(dpy, ctx, EGL_CONFIG_ID, &val) == EGL_FALSE && val == 777,
          "eglQueryContext error propagates without touching *value");
    g_fail_next_query = 1;
    CHECK(eglQuerySurface(dpy, pbuf, EGL_CONFIG_ID, &val) == EGL_FALSE && val == 777,
          "eglQuerySurface error propagates without touching *value");

    /* 4. eglDestroyContext forgets handle; handle reuse with RGBA8888 reports ID=1 */
    CHECK(eglDestroyContext(dpy, ctx) == EGL_TRUE, "eglDestroyContext succeeded");
    ctx = eglCreateContext(dpy, cfg8888, EGL_NO_CONTEXT, NULL);
    val = -1;
    CHECK(eglQueryContext(dpy, ctx, EGL_CONFIG_ID, &val) == EGL_TRUE && val == 1,
          "reused context with RGBA8888 returns ID 1 (got %d)", val);

    /* 5. Handle reuse WITHOUT explicit destroy (e.g. post-eglTerminate) clears stale entry */
    ctx = eglCreateContext(dpy, cfg565, EGL_NO_CONTEXT, NULL);
    val = -1;
    CHECK(eglQueryContext(dpy, ctx, EGL_CONFIG_ID, &val) == EGL_TRUE && val == 25,
          "re-promoted context returns ID 25");
    ctx = eglCreateContext(dpy, cfg8888, EGL_NO_CONTEXT, NULL);
    val = -1;
    CHECK(eglQueryContext(dpy, ctx, EGL_CONFIG_ID, &val) == EGL_TRUE && val == 1,
          "unpromoted reuse without destroy clears stale promoted entry (got %d)", val);

    /* 6. Window-surface helpers (used by glue_window.c) */
    g_surf_blob_cfg_id = 1;
    glue_record_promoted_config_id(dpy, g_fixed_win, 0, cfg565, cfg8888);
    val = -1;
    CHECK(eglQuerySurface(dpy, g_fixed_win, EGL_CONFIG_ID, &val) == EGL_TRUE && val == 25,
          "window surface promoted ID returns 25 (got %d)", val);
    glue_forget_promoted_handle(dpy, g_fixed_win, 0);
    val = -1;
    CHECK(eglQuerySurface(dpy, g_fixed_win, EGL_CONFIG_ID, &val) == EGL_TRUE && val == 1,
          "forgotten window surface returns blob ID 1 (got %d)", val);

    /* 7. eglGetProcAddress returns our wrappers */
    CHECK(eglGetProcAddress("eglDestroyContext") == (__eglMustCastToProperFunctionPointerType)eglDestroyContext,
          "eglGetProcAddress(eglDestroyContext) returns glue wrapper");
    CHECK(eglGetProcAddress("eglQueryContext") == (__eglMustCastToProperFunctionPointerType)eglQueryContext,
          "eglGetProcAddress(eglQueryContext) returns glue wrapper");
    CHECK(eglGetProcAddress("eglQuerySurface") == (__eglMustCastToProperFunctionPointerType)eglQuerySurface,
          "eglGetProcAddress(eglQuerySurface) returns glue wrapper");

    printf(g_fails ? "FAILED %d\n" : "PASS\n", g_fails);
    return g_fails ? 1 : 0;
}
'''


def main():
    cc = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not cc:
        hostreq.skip(NAME, "no C compiler")
    if not Path("/usr/include/EGL/egl.h").is_file():
        hostreq.skip(NAME, "no host /usr/include/EGL/egl.h")

    thunks_text = GEN_THUNKS.read_text()
    for sym in ("eglDestroyContext", "eglQueryContext", "eglQuerySurface"):
        if sym not in thunks_text:
            print(f"{NAME}: FAIL ({sym} missing from gen_thunks.sh TYPED)")
            return 1

    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        (td_path / "glue_slots.h").write_text(SLOTS)
        (td_path / "driver.c").write_text(DRIVER)
        shutil.copy(GLUE_DIR / "glue_diag.h", td_path / "glue_diag.h")
        exe = td_path / "test_egl_query_config_id"
        cmd = [
            cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g", "-pthread",
            "-fsanitize=address,undefined",
            "-I", str(td_path),
            str(td_path / "driver.c"),
            str(GLUE_DISPLAY),
            "-o", str(exe),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"{NAME}: FAIL compile:\n{r.stderr}")
            return 1
        r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
        print(r.stdout, end="")
        if r.stderr:
            print(r.stderr, end="")
        if r.returncode != 0:
            print(f"{NAME}: FAIL (rc={r.returncode})")
            return 1

    print(f"{NAME}: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
