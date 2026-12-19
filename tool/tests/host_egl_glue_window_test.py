#!/usr/bin/env python3
"""Host test of the Mali EGL glue's window translation (src/framework/gpu-mali/egl-glue/glue_window.c), T37.

The real glue_window.c is compiled against the real AOSP headers (system/window.h, EGL; from AOSP_ROOT, else
~/aosp) and OH's pristine surface headers in this repo.  Only what lives outside the file is faked: the blob's
eglCreateWindowSurface / eglDestroySurface (a slot table that records the window it was handed), glue_log, OH's
NativeWindowHandleOpt, and dlopen / dlsym, which hand the glue a fake bridge (oh_anw_get_oh recognises one pointer;
the EGL claim always succeeds).  What it checks:
  (1) An AOSP ANativeWindow the bridge does not own (magic '_wnd', version sizeof(ANativeWindow)) never reaches the
      blob: the blob's eglCreateWindowSurface is not called at all, the glue returns EGL_NO_SURFACE and its eglGetError
      reports EGL_BAD_NATIVE_WINDOW (0x300b) once, then the blob's own error again; a later successful window call
      clears the refusal.  A refused T25 EGL claim is refused the same way.  With no refusal pending eglGetError is
      exactly the blob's (each of several codes; the blob read exactly once, its error cleared), and the refusal is
      per thread: another thread, one the glue never made a window on, sees only the blob's error.  One ERROR line names the window as an
      AOSP ANativeWindow with its concrete type, default size and format from query() -- only queries a libgui Surface
      answers locally, never one that would reach its IGraphicBufferProducer -- and no binding is kept.  With the bridge
      not resolved yet (a second run, NO_BRIDGE=1) an AOSP-layout window is forwarded as before T37, with one WARN --
      it may be a live adapter window -- and once the bridge loads the lookup is retried and adapter windows unwrap
      (a failed lookup is never cached).  A pending refusal reports 0x300b once while the blob's own pending error is
      still read once and so cleared (the refusal wins that call; the blob's error is consumed, not kept for later).
      eglCreatePlatformWindowSurfaceEXT takes the same path.
  (2) An AdapterAnw (also '_wnd': the bridge's wrapper) is still unwrapped and its OH window handed to the blob.
  (3) Anything else -- an OH NativeWindow (a vtable pointer first), '_wnd' with another version -- is forwarded
      unchanged, as before.
--selftest-mutations applies source mutations to glue_window.c; each must fail a check.
Needs a C compiler and the AOSP tree (SKIP otherwise).
Run: python3 tool/tests/host_egl_glue_window_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

NAME = "host_egl_glue_window_test"
ROOT = Path(__file__).resolve().parents[2]
GLUE_DIR = ROOT / "src/framework/gpu-mali/egl-glue"
GLUE = GLUE_DIR / "glue_window.c"
OH_INC = ROOT / "src/framework/oh-kit/surface/pristine/foundation/graphic/graphic_surface/interfaces/inner_api"

SLOTS = r'''
#ifndef GLUE_SLOTS_H
#define GLUE_SLOTS_H
#define GLUE_SLOT_COUNT 5
extern void *g_mali_slots[GLUE_SLOT_COUNT];
#define GLUE_SLOT_eglCreateWindowSurface 0
#define GLUE_SLOT_eglDestroySurface 1
#define GLUE_SLOT_eglCreatePixmapSurface 2
#define GLUE_SLOT_eglGetError 3
#define GLUE_SLOT_eglGetConfigAttrib 4
#endif
'''

# dlopen / dlsym inside glue_window.c are renamed to the driver's fakes (the bridge is not a library here).
SHIM = r'''
#define dlopen test_dlopen
#define dlsym test_dlsym
#define dlclose test_dlclose
#define pthread_mutex_lock test_mutex_lock
#define pthread_mutex_unlock test_mutex_unlock
'''

DRIVER = r'''
#define EGL_EGLEXT_PROTOTYPES
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdint.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <system/window.h>
#include "surface/window.h"

void *test_dlopen(const char *name, int flags);
void *test_dlsym(void *h, const char *sym);
int test_dlclose(void *h);

/* every mutex the glue takes, counted per thread: the loader must never be entered with one held (#277 r2) */
#undef pthread_mutex_lock
#undef pthread_mutex_unlock
int pthread_mutex_lock(pthread_mutex_t *);      /* the real ones: the shim renamed pthread.h's declarations */
int pthread_mutex_unlock(pthread_mutex_t *);
static __thread int locks_held;
static int loader_under_lock, opens, closes;
int test_mutex_lock(pthread_mutex_t *m) { int r = pthread_mutex_lock(m); if (!r) locks_held++; return r; }
int test_mutex_unlock(pthread_mutex_t *m) { locks_held--; return pthread_mutex_unlock(m); }

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); \
    printf("\n"); } else { printf("ok: "); printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ---- glue_log ---- */
static char last_log[1024], last_warn[1024];
static int last_level, n_errors;
void glue_log(int level, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(last_log, sizeof(last_log), fmt, ap);
    va_end(ap);
    last_level = level;
    if (level == 5) memcpy(last_warn, last_log, sizeof(last_warn));
    if (level >= 6) n_errors++;
    printf("  log[%d] %s\n", level, last_log);
}

/* ---- RC-53 / RC-53b display glue stubs (tested in host_egl_query_config_id_test.py) ---- */
EGLConfig glue_promote_config(EGLDisplay d, EGLConfig c) { (void)d; return c; }
void glue_record_promoted_config_id(EGLDisplay d, void *h, int is_ctx, EGLConfig o, EGLConfig u)
{ (void)d; (void)h; (void)is_ctx; (void)o; (void)u; }
void glue_forget_promoted_handle(EGLDisplay d, void *h, int is_ctx)
{ (void)d; (void)h; (void)is_ctx; }

/* ---- the blob ---- */
static void *blob_win;
static int blob_calls;
static EGLSurface blob_create(EGLDisplay d, EGLConfig c, void *win, const EGLint *a)
{
    (void)d; (void)c; (void)a;
    blob_calls++;
    blob_win = win;
    return win ? (EGLSurface)(uintptr_t)0x5000 : EGL_NO_SURFACE;
}
static EGLBoolean blob_destroy(EGLDisplay d, EGLSurface s) { (void)d; (void)s; return EGL_TRUE; }
/* the blob's own EGL error: what it would report; read (and cleared) by its eglGetError */
static __thread EGLint blob_error = EGL_SUCCESS;      /* per thread, as the blob's EGL error is */
static __thread int blob_get_error_calls;
static EGLint blob_get_error(void) { EGLint e = blob_error; blob_error = EGL_SUCCESS; blob_get_error_calls++; return e; }
static EGLBoolean blob_get_config_attrib(EGLDisplay d, EGLConfig c, EGLint a, EGLint *v)
{ (void)d; (void)c; (void)a; if (v) *v = 8; return EGL_TRUE; }
void *g_mali_slots[5] = { (void *)blob_create, (void *)blob_destroy, 0, (void *)blob_get_error, (void *)blob_get_config_attrib };

/* ---- OH NativeWindowHandleOpt: geometry and usage already set ---- */
int32_t NativeWindowHandleOpt(OHNativeWindow *w, int code, ...)
{
    va_list ap;
    (void)w;
    va_start(ap, code);
    if (code == GET_USAGE) { *va_arg(ap, uint64_t *) = ~0ULL; }
    else if (code == GET_BUFFER_GEOMETRY) { *va_arg(ap, int32_t *) = 100; *va_arg(ap, int32_t *) = 100; }
    va_end(ap);
    return 0;
}

/* ---- the fake bridge ---- */
static struct ANativeWindow adapter_anw;     /* the AdapterAnw the bridge owns */
static char oh_window_of_adapter[64];        /* its OH window */
static OHNativeWindow *fake_get_oh(struct ANativeWindow *w)
{
    return w == &adapter_anw ? (OHNativeWindow *)oh_window_of_adapter : NULL;
}
static int claim_rc;
static int fake_claim(void *w) { (void)w; return claim_rc; }
static void fake_release(void *w) { (void)w; }
static int bridge_loaded = 1;
static int bridge_partial;                    /* loaded, but without oh_anw_get_oh (an older bridge) */                /* NO_BRIDGE: not loaded until the test says so */
int test_dlclose(void *h) { (void)h; if (locks_held) loader_under_lock++; closes++; return 0; }
void *test_dlopen(const char *name, int flags)
{
    (void)flags;
    if (locks_held) loader_under_lock++;
    if (bridge_loaded) opens++;
    return bridge_loaded && strstr(name, "oh_adapter_bridge") ? (void *)1 : 0;
}
void *test_dlsym(void *h, const char *sym)
{
    (void)h;
    if (locks_held) loader_under_lock++;
    if (!strcmp(sym, "oh_anw_get_oh")) return bridge_partial ? 0 : (void *)fake_get_oh;
    if (!strcmp(sym, "oh_anw_owner_claim_egl")) return (void *)fake_claim;
    if (!strcmp(sym, "oh_anw_owner_release_egl")) return (void *)fake_release;
    return 0;
}

/* ---- an in-process AOSP Surface, as libgui makes it ---- */
static int queries, remote_queries;
static int aosp_query(const struct ANativeWindow *w, int what, int *value)
{
    (void)w;
    queries++;
    switch (what) {
    case NATIVE_WINDOW_CONCRETE_TYPE: *value = NATIVE_WINDOW_SURFACE; return 0;
    case NATIVE_WINDOW_DEFAULT_WIDTH: *value = 1200; return 0;
    case NATIVE_WINDOW_DEFAULT_HEIGHT: *value = 1920; return 0;
    case NATIVE_WINDOW_FORMAT: *value = 22; return 0;
    }
    remote_queries++;                           /* would reach the IGraphicBufferProducer on a libgui Surface */
    return -22;
}

static void stamp_aosp(struct ANativeWindow *w)
{
    memset(w, 0, sizeof(*w));
    w->common.magic = ANDROID_NATIVE_WINDOW_MAGIC;
    w->common.version = sizeof(struct ANativeWindow);
    w->query = aosp_query;
}

/* a thread that never touched the glue: its eglGetError is the blob's, untouched by the main thread's refusal */
static void *other_thread(void *arg)
{
    (void)arg;
    blob_error = EGL_BAD_DISPLAY;
    EGLint e = eglGetError();
    return (void *)(intptr_t)(e == EGL_BAD_DISPLAY && blob_get_error_calls == 1 && eglGetError() == EGL_SUCCESS);
}

static void reset(void) { blob_win = (void *)-1; blob_calls = 0; blob_get_error_calls = 0; blob_error = EGL_SUCCESS; n_errors = 0; last_log[0] = 0; queries = 0; remote_queries = 0; }

int main(void)
{
    EGLDisplay dpy = (EGLDisplay)1;
    EGLConfig cfg = (EGLConfig)2;
    struct ANativeWindow aosp;
    EGLSurface s;

    stamp_aosp(&adapter_anw);
    stamp_aosp(&aosp);

    if (getenv("NO_BRIDGE")) {
        /* the bridge is not loaded yet: an adapter window cannot be told from a foreign AOSP one, so it is forwarded
           as before T37 (never refused), with a WARN */
        bridge_loaded = 0;
        reset();
        s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&adapter_anw, NULL);
        CHECK(blob_calls == 1 && blob_win == (void *)&adapter_anw && s != EGL_NO_SURFACE && n_errors == 0 &&
              eglGetError() == EGL_SUCCESS,
              "bridge not loaded: an AOSP-layout window is forwarded unchanged, nothing refused");
        CHECK(strstr(last_warn, "forwarded to the blob unchanged") != NULL, "bridge not loaded: the WARN says so");
        eglDestroySurface(dpy, s);
        /* a bridge without the entry: opened, not published, its handle closed again (no references pile up) */
        bridge_loaded = 1;
        bridge_partial = 1;
        reset();
        s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&adapter_anw, NULL);
        CHECK(blob_win == (void *)&adapter_anw && opens == 1 && closes == 1,
              "bridge without oh_anw_get_oh: forwarded, the handle closed again (%d opens, %d closes)", opens, closes);
        eglDestroySurface(dpy, s);
        bridge_partial = 0;
        /* the bridge loads later: the lookup is tried again and the adapter window unwraps */
        reset();
        s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&adapter_anw, NULL);
        CHECK(blob_win == (void *)oh_window_of_adapter && s != EGL_NO_SURFACE,
              "bridge loaded later: the adapter window is unwrapped (a failed lookup was not cached; got %p)", blob_win);
        eglDestroySurface(dpy, s);
        CHECK(loader_under_lock == 0, "the loader (dlopen / dlsym / dlclose) is never entered with a glue mutex held");
        CHECK(opens - closes == 1, "one bridge handle kept (%d opens, %d closes)", opens, closes);
        printf(fails ? "FAILED %d\n" : "PASS\n", fails);
        return fails ? 1 : 0;
    }

    /* (1) an AOSP window the bridge does not own */
    reset();
    s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&aosp, NULL);
    CHECK(blob_calls == 0, "AOSP window: the blob's eglCreateWindowSurface is never called (%d calls)", blob_calls);
    CHECK(s == EGL_NO_SURFACE, "AOSP window: no surface");
    {
        EGLint e1 = eglGetError(), e2 = eglGetError();
        CHECK(e1 == EGL_BAD_NATIVE_WINDOW && e2 == EGL_SUCCESS,
              "AOSP window: eglGetError reports 0x300b once, then EGL_SUCCESS (got 0x%x, 0x%x)", e1, e2);
    }
    CHECK(n_errors == 1 && last_level == 6, "AOSP window: one ERROR line (%d errors, level %d)", n_errors, last_level);
    CHECK(strstr(last_log, "AOSP ANativeWindow") && strstr(last_log, "that is not an adapter window") &&
          strstr(last_log, "concrete_type=1") && strstr(last_log, "default 1200x1920") && strstr(last_log, "format=22") &&
          strstr(last_log, "EGL_BAD_NATIVE_WINDOW"), "AOSP window: the line names the window and its features");
    CHECK(remote_queries == 0, "AOSP window: only locally answered queries are asked (%d others)", remote_queries);
    reset();
    s = eglCreatePlatformWindowSurfaceEXT(dpy, cfg, &aosp, NULL);
    CHECK(blob_calls == 0 && s == EGL_NO_SURFACE && n_errors == 1 && eglGetError() == EGL_BAD_NATIVE_WINDOW,
          "AOSP window via eglCreatePlatformWindowSurfaceEXT: refused the same way");

    /* (1b) a refusal is not reported by a later window call; the blob's own error still is */
    reset();
    s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&aosp, NULL);
    {
        static uint64_t oh_ok[8] = { 0x0000007c30d87000ULL, 0x1 };
        EGLSurface t = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)oh_ok, NULL);
        CHECK(t != EGL_NO_SURFACE && eglGetError() == EGL_SUCCESS, "a later successful window call clears the refusal");
        eglDestroySurface(dpy, t);
    }
    blob_error = EGL_BAD_ALLOC;
    CHECK(eglGetError() == EGL_BAD_ALLOC, "without a glue refusal, eglGetError is the blob's");
    CHECK(blob_get_error_calls >= 2, "eglGetError always reads (clears) the blob's error too");

    /* (1d) transparency: with no glue refusal pending, eglGetError is exactly the blob's -- read once, so the blob's
       pending error is cleared once, as one eglGetError of the blob would */
    {
        static const EGLint codes[] = { EGL_SUCCESS, EGL_BAD_ALLOC, EGL_BAD_DISPLAY, EGL_BAD_SURFACE, EGL_CONTEXT_LOST };
        unsigned i;
        int same = 1;
        for (i = 0; i < sizeof(codes) / sizeof(codes[0]); i++) {
            reset();
            blob_error = codes[i];
            EGLint got = eglGetError();
            if (got != codes[i] || blob_get_error_calls != 1 || blob_error != EGL_SUCCESS) {
                printf("  0x%x -> 0x%x, blob read %d times, blob error left 0x%x\n", codes[i], got,
                       blob_get_error_calls, blob_error);
                same = 0;
            }
        }
        CHECK(same, "no refusal pending: eglGetError returns the blob's value, reading the blob exactly once");
    }
    /* (1e) threads: a refusal is per thread; a thread the glue never made a window on is transparent */
    {
        pthread_t th;
        void *ret = NULL;
        reset();
        s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&aosp, NULL);   /* refusal on this thread */
        pthread_create(&th, NULL, other_thread, NULL);
        pthread_join(th, &ret);
        CHECK(ret == (void *)1, "another thread: sees the blob's error, not this thread's refusal");
        CHECK(eglGetError() == EGL_BAD_NATIVE_WINDOW, "this thread still has its refusal after the other thread ran");
    }

    /* (1f) a pending refusal and a pending blob error at once: the refusal is reported, and the blob's error is
       read once in the same call -- consumed, not left for later */
    reset();
    s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&aosp, NULL);
    blob_error = EGL_BAD_ALLOC;
    {
        EGLint e1 = eglGetError();
        int reads = blob_get_error_calls;
        EGLint left = blob_error;
        EGLint e2 = eglGetError();
        CHECK(e1 == EGL_BAD_NATIVE_WINDOW && reads == 1 && left == EGL_SUCCESS && e2 == EGL_SUCCESS,
              "refusal + blob error: 0x300b first, the blob read once (cleared), then EGL_SUCCESS "
              "(got 0x%x, %d reads, blob left 0x%x, then 0x%x)", e1, reads, left, e2);
    }

    /* (1c) T25: a refused EGL claim on an adapter window is refused by the glue too */
    reset();
    claim_rc = -16;
    s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&adapter_anw, NULL);
    claim_rc = 0;
    CHECK(blob_calls == 0 && s == EGL_NO_SURFACE && eglGetError() == EGL_BAD_NATIVE_WINDOW,
          "refused EGL claim: no surface, the blob not called, EGL_BAD_NATIVE_WINDOW");

    /* (2) the AdapterAnw is unwrapped as before */
    reset();
    s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&adapter_anw, NULL);
    CHECK(blob_win == (void *)oh_window_of_adapter && s != EGL_NO_SURFACE && n_errors == 0,
          "AdapterAnw: its OH window goes to the blob (got %p)", blob_win);
    eglDestroySurface(dpy, s);

    /* (3) anything else is forwarded unchanged */
    {
        static uint64_t oh_like[8] = { 0x0000007c30d87000ULL, 0x1 };   /* a vtable pointer first */
        reset();
        s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)oh_like, NULL);
        CHECK(blob_win == (void *)oh_like && n_errors == 0 && queries == 0, "OH window: forwarded unchanged");
        eglDestroySurface(dpy, s);
    }
    {
        struct ANativeWindow other;
        stamp_aosp(&other);
        other.common.version = 12;                                      /* '_wnd' but not an AOSP window's size */
        reset();
        s = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)&other, NULL);
        CHECK(blob_win == (void *)&other && n_errors == 0, "'_wnd' with another version: forwarded unchanged");
        eglDestroySurface(dpy, s);
    }
    CHECK(loader_under_lock == 0, "the loader (dlopen / dlsym / dlclose) is never entered with a glue mutex held");
    CHECK(opens - closes == 1, "one bridge handle kept (%d opens, %d closes)", opens, closes);
    printf(fails ? "FAILED %d\n" : "PASS\n", fails);
    return fails ? 1 : 0;
}
'''

MUTANTS = (
    ("guard_removed", "    } else if (get_oh != NULL && glue_is_aosp_anw(aospwin)) {", "    } else if (0) {"),
    ("guard_forwards", "        glue_report_aosp_anw(aospwin);\n        return glue_refuse(EGL_BAD_NATIVE_WINDOW);",
     "        glue_report_aosp_anw(aospwin);\n        return ((fn_createWindowSurface_t)g_mali_slots[GLUE_SLOT_eglCreateWindowSurface])(\n"
     "                dpy, config, (EGLNativeWindowType)0, attrib_list);"),
    ("claim_refusal_to_blob", "                      (void *)ohwin);\n            return glue_refuse(EGL_BAD_NATIVE_WINDOW);",
     "                      (void *)ohwin);\n            return ((fn_createWindowSurface_t)g_mali_slots[GLUE_SLOT_eglCreateWindowSurface])(\n"
     "                    dpy, config, (EGLNativeWindowType)0, attrib_list);"),
    ("no_error_recorded", "    g_glue_error = error;\n    return EGL_NO_SURFACE;", "    (void)error;\n    return EGL_NO_SURFACE;"),
    ("error_sticks", "    EGLint mine = g_glue_error;\n    g_glue_error = EGL_SUCCESS;", "    EGLint mine = g_glue_error;"),
    ("blob_error_hidden", "    return mine != EGL_SUCCESS ? mine : blob;", "    (void)blob;\n    return mine;"),
    ("blob_masked_success", "    return mine != EGL_SUCCESS ? mine : blob;", "    return mine != EGL_SUCCESS ? mine : EGL_SUCCESS;"),
    ("blob_not_read", "    EGLint blob = ((fn_getError_t)g_mali_slots[GLUE_SLOT_eglGetError])();",
     "    EGLint blob = EGL_SUCCESS;"),
    ("blob_read_twice", "    EGLint blob = ((fn_getError_t)g_mali_slots[GLUE_SLOT_eglGetError])();",
     "    EGLint blob = ((fn_getError_t)g_mali_slots[GLUE_SLOT_eglGetError])();\n"
     "    (void)((fn_getError_t)g_mali_slots[GLUE_SLOT_eglGetError])();"),
    ("error_global", "static __thread EGLint g_glue_error = EGL_SUCCESS;", "static EGLint g_glue_error = EGL_SUCCESS;"),
    ("no_clear_on_new_call", "    g_glue_error = EGL_SUCCESS;                  // a new glue call", "    // a new glue call"),
    ("magic_only", "w->common.magic == ANDROID_NATIVE_WINDOW_MAGIC &&\n           w->common.version == (int)sizeof(struct ANativeWindow)",
     "w->common.magic == ANDROID_NATIVE_WINDOW_MAGIC"),
    ("no_report", "        glue_report_aosp_anw(aospwin);\n", ""),
    ("refuse_without_bridge", "    } else if (get_oh != NULL && glue_is_aosp_anw(aospwin)) {",
     "    } else if (glue_is_aosp_anw(aospwin)) {"),
    ("loader_under_lock", "    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;\n    pthread_mutex_unlock(&g_bridge_lock);\n    if (fn != NULL) {\n        return fn;\n    }\n    h = dlopen(\"liboh_adapter_bridge.so\", RTLD_NOLOAD | RTLD_NOW);   // no lock held",
     "    pthread_mutex_lock(&g_bridge_lock);\n    fn = g_anw_get_oh;\n    if (fn != NULL) {\n        pthread_mutex_unlock(&g_bridge_lock);\n        return fn;\n    }\n    h = dlopen(\"liboh_adapter_bridge.so\", RTLD_NOLOAD | RTLD_NOW);\n    pthread_mutex_unlock(&g_bridge_lock);"),
    ("handles_pile_up", "    if (to_close != NULL) {\n        dlclose(to_close);\n    }\n    if (say) {\n        GLUE_LOGW(", "    if (say) {\n        GLUE_LOGW("),
    ("lookup_failure_cached", "    if (g_anw_get_oh == NULL && found != NULL) {", "    if (g_anw_get_oh == NULL && found != NULL && !g_anw_get_oh_said) {"),
    ("early_return_skips_blob", "    EGLint blob = ((fn_getError_t)g_mali_slots[GLUE_SLOT_eglGetError])();",
     "    if (g_glue_error != EGL_SUCCESS) {\n        EGLint m = g_glue_error;\n        g_glue_error = EGL_SUCCESS;\n"
     "        return m;\n    }\n    EGLint blob = ((fn_getError_t)g_mali_slots[GLUE_SLOT_eglGetError])();"),
    ("remote_query", "        if (w->query(w, NATIVE_WINDOW_DEFAULT_WIDTH, &width) != 0) width = -1;",
     "        if (w->query(w, NATIVE_WINDOW_WIDTH, &width) != 0) width = -1;"),
    ("report_warn", "    GLUE_LOGE(\"eglCreateWindowSurface: win=%p is an AOSP", "    GLUE_LOGW(\"eglCreateWindowSurface: win=%p is an AOSP"),
    ("guard_before_unwrap", "    if (ohwin != NULL) {\n        // T25", "    if (ohwin != NULL && !glue_is_aosp_anw(aospwin)) {\n        // T25"),
)


def aosp_root():
    for c in (os.environ.get("AOSP_ROOT"), os.path.expanduser("~/aosp"),
              os.path.expanduser("~/aosp")):
        if c and (Path(c) / "frameworks/native/libs/nativewindow/include/system/window.h").is_file():
            return Path(c)
    return None


class CompilerUnknown(Exception):
    pass


def is_clang(cc):
    """True for clang (Apple's included), False for anything else that answers --version; a probe that cannot run or
    exits non-zero is CompilerUnknown -- never a silent pick of the gcc path (#283 review)."""
    try:
        r = subprocess.run([cc, "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        raise CompilerUnknown("cannot identify compiler %s: %s" % (cc, e))
    if r.returncode != 0:
        raise CompilerUnknown("cannot identify compiler %s: rc=%d %s" % (cc, r.returncode, (r.stderr or r.stdout).strip()[:200]))
    return "clang" in (r.stdout + r.stderr).lower()


def probe_selfcheck():
    """The compiler probe refuses a compiler whose --version fails and one that cannot be run."""
    with tempfile.TemporaryDirectory() as td:
        bad = Path(td) / "cc"
        bad.write_text("#!/bin/sh\nexit 1\n")
        bad.chmod(0o755)
        for c in (str(bad), str(Path(td) / "absent-cc")):
            try:
                is_clang(c)
            except CompilerUnknown:
                continue
            return "compiler probe accepted %s" % c
    return None


def build_and_run(cc, aosp, td, glue_text):
    td = Path(td)
    (td / "glue_slots.h").write_text(SLOTS)
    (td / "shim.h").write_text(SHIM)
    (td / "driver.c").write_text(DRIVER)
    (td / "glue_window.c").write_text(glue_text)
    for h in ("glue_diag.h",):
        shutil.copy(GLUE_DIR / h, td / h)
    inc = ["-I", str(td)]
    for d in ("frameworks/native/opengl/include", "frameworks/native/libs/nativewindow/include",
              "frameworks/native/libs/nativebase/include", "frameworks/native/libs/arect/include",
              "system/core/libsystem/include", "system/core/libcutils/include"):
        inc += ["-I", str(aosp / d)]
    for d in ("", "surface", "buffer_handle", "utils", "common"):
        inc += ["-I", str(OH_INC / d) if d else str(OH_INC)]
    # Android-only availability annotations and API levels the AOSP headers use; nothing else is defined away
    defs = ["-D__INTRODUCED_IN(x)=", "-D__INTRODUCED_IN_LLNDK(x)=", "-D__ANDROID_API__=36", "-D__ANDROID__=1",
            "-D__REMOVED_IN(x)=", "-DANDROID_HOST_MUSL=0"]
    # T169: gcc (build-host's only host C compiler) does not know clang's nullability qualifiers, which the AOSP 17
    # native_window.h puts on every pointer parameter; they are annotations only, so gcc gets them defined away
    if not is_clang(cc):
        defs += ["-D_Nonnull=", "-D_Nullable=", "-D_Null_unspecified="]
    exe = td / "t"
    cmd = [cc, "-std=gnu11", "-g", "-w", "-pthread", "-include", str(td / "shim.h")] + defs + inc + \
          [str(td / "driver.c"), str(td / "glue_window.c"), "-o", str(exe)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        return None, "compile failed:\n" + r.stderr[-4000:]
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    r2 = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60, env=dict(os.environ, NO_BRIDGE="1"))
    return (r.returncode or r2.returncode), r.stdout + r.stderr + "-- no bridge --\n" + r2.stdout + r2.stderr


def main():
    mutate = "--selftest-mutations" in sys.argv
    cc = shutil.which("clang") or shutil.which("cc") or shutil.which("gcc")
    if not cc:
        hostreq.skip(NAME, "no C compiler")
    aosp = aosp_root()
    if aosp is None:
        hostreq.skip(NAME, "no AOSP tree (set AOSP_ROOT): system/window.h is taken from it, never transcribed")
    bad = probe_selfcheck()
    if bad:
        print("%s: FAIL (%s)" % (NAME, bad))
        return 1
    try:
        is_clang(cc)
    except CompilerUnknown as e:
        print("%s: FAIL (%s)" % (NAME, e))
        return 1
    text = GLUE.read_text()
    with tempfile.TemporaryDirectory() as td:
        rc, out = build_and_run(cc, aosp, td, text)
    print(out)
    if rc != 0:
        print("%s: FAIL" % NAME)
        return 1
    if mutate:
        killed = 0
        for name, old, new in MUTANTS:
            if text.count(old) != 1:
                print("MUTATION BADPAT %s" % name)
                continue
            with tempfile.TemporaryDirectory() as td:
                rc, out = build_and_run(cc, aosp, td, text.replace(old, new))
            if rc not in (0, None):
                killed += 1
                print("MUTATION KILLED %s" % name)
            else:
                print("MUTATION SURVIVED %s%s" % (name, " (did not compile)" if rc is None else ""))
        print("mutations: %d/%d killed" % (killed, len(MUTANTS)))
        if killed != len(MUTANTS):
            return 1
    print("%s: PASS" % NAME)
    return 0


if __name__ == "__main__":
    sys.exit(main())
