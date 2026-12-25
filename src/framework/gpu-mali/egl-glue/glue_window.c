// ============================================================================
// glue_window.c -- window-handle translation for the Mali EGL glue.
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v2.html section 7.5.
//
// This is the one place in stage 6.7 that carries real semantics.  Everything
// above it speaks the AOSP ANativeWindow ABI; the blob speaks OH's
// OHNativeWindow.  The object that crosses is an "AdapterAnw" -- an AOSP-layout
// ANativeWindow produced by oh_anw_wrap() with the OH handle stored inside it
// (framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp).  Unwrapping it is
// the AOSP->OH direction, which oh_interface_bionic_impl_design section 5.2
// assigns to this glue (the reverse direction stays with the bridge).
//
// Pass-through rule (technique 3 inherited from the direction-1 EGL shim,
// framework/retired/egl-shim/jni/oh_egl_shim.c:93-96): if oh_anw_get_oh does
// not recognise the pointer, the caller already holds an OHNativeWindow and it
// is forwarded unchanged.  A wrong guess here would be a silent wrong-pointer
// crash inside the blob, so recognition is by the bridge's own magic check --
// never by "it looks like one".
//
// One exception (T37): a window the bridge does not recognise but that IS an
// AOSP ANativeWindow (magic '_wnd' and version sizeof(ANativeWindow)) -- an
// in-process libgui Surface such as ImageReader's producer -- is not an
// OHNativeWindow either, and the blob dereferences null on it.  It is refused
// by the glue (EGL_NO_SURFACE, eglGetError EGL_BAD_NATIVE_WINDOW, the blob not
// called) with an ERROR line, instead of being forwarded.
//
// WHAT THIS FILE DOES *NOT* DO, AND WHY (deviation from the design draft)
// Design 7.5 sketched "complete the three properties SET_FORMAT / SET_USAGE /
// SET_BUFFER_GEOMETRY" from the direction-1 adapter.  Two of the three turn out
// to be wrong here, because in direction 2 we are NOT the one creating the
// window -- the AOSP wrapper has already negotiated with it before the driver
// is ever called (AOSP eglCreateWindowSurfaceTmpl: it reads EGL_NATIVE_VISUAL_ID
// off the chosen EGLConfig and pushes it through native_window_set_buffers_format,
// which AdapterAnw forwards to OH SET_FORMAT):
//   * FORMAT is therefore already set, and set from the CONFIG.  Re-asserting a
//     constant RGBA_8888 would override a correct RGB565/RGBA1010102 choice.
//     So this file never touches the format.
//   * GEOMETRY is only asserted when OH reports none (0 or negative), and then
//     from the window's own reported size -- not from an invented default.
//   * USAGE is the one genuine gap, and is OR-ed rather than replaced (below).
// ============================================================================
#define EGL_EGLEXT_PROTOTYPES

#include <EGL/egl.h>
#include <EGL/eglext.h>

#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>


// The real AOSP header: the ANativeWindow layout and the NATIVE_WINDOW_* query
// codes must come from the source of truth, never from a transcription.
#include <system/window.h>

// The real OH header: NativeWindowHandleOpt + the NativeWindowOperation codes.
// Reached through the surface kit's staged pristine tree (see
// build/inner/gpu/compile_egl_glue.sh).
#include "surface/window.h"

#include "glue_slots.h"
#include "glue_diag.h"

// Diagnostics go through glue_diag.h (hilog), NEVER through __android_log_* or
// async_safe_*: those transports are dead on this device and a message sent
// down them disappears without trace.  See glue_diag.h for the precedent.
#define GLUE_LOGI(...) glue_log(GLUE_LV_INFO, __VA_ARGS__)
#define GLUE_LOGW(...) glue_log(GLUE_LV_WARN, __VA_ARGS__)
#define GLUE_LOGE(...) glue_log(GLUE_LV_ERROR, __VA_ARGS__)

typedef EGLBoolean (*fn_destroySurface_t)(EGLDisplay, EGLSurface);
typedef EGLint (*fn_getError_t)(void);
typedef EGLBoolean (*fn_getConfigAttrib_t)(EGLDisplay, EGLConfig, EGLint, EGLint *);
__attribute__((visibility("hidden"))) extern EGLConfig glue_promote_config(EGLDisplay dpy, EGLConfig cfg);
__attribute__((visibility("hidden"))) extern void glue_record_promoted_config_id(
        EGLDisplay dpy, void *handle, int is_ctx, EGLConfig orig_cfg, EGLConfig use_cfg);
__attribute__((visibility("hidden"))) extern void glue_forget_promoted_handle(
        EGLDisplay dpy, void *handle, int is_ctx);

// The glue's own EGL error, per thread (T37; see eglGetError below).  ELF TLS: every thread starts from the
// initialiser, EGL_SUCCESS, whether or not the glue ever ran on it, so a thread with no refusal is transparent.  The
// glue is dlopen'd by libEGL's Loader; Bionic resolves dynamic TLS for dlopen'd libraries (API 29+), no pthread key
// or constructor is involved.
static __thread EGLint g_glue_error = EGL_SUCCESS;
typedef EGLSurface (*fn_createWindowSurface_t)(EGLDisplay, EGLConfig, void *, const EGLint *);
typedef EGLSurface (*fn_createPixmapSurface_t)(EGLDisplay, EGLConfig, EGLNativePixmapType,
                                               const EGLint *);
typedef OHNativeWindow *(*anw_get_oh_t)(struct ANativeWindow *);

// ---------------------------------------------------------------------------
// GPU usage bits the Mali blob needs on every buffer it renders into.
//
// Three of the four come from the real OH header (native_buffer.h,
// OH_NativeBuffer_Usage); nothing there is a transcribed literal.
//
// The fourth, HW_COMPOSER, is genuinely absent from native_buffer.h: OH declares
// it only in surface_type.h, as a member of `using SurfaceBufferUsage = enum
// {...}` inside namespace OHOS, so this C TU cannot include it.  It is therefore
// declared below as a bit NUMBER, and build/inner/gpu/compile_egl_glue.sh gate 8
// machine-compares that number against the authoritative places on every build.
//
// WHY IT IS NOT OPTIONAL.  An earlier revision of this file left the bit out on
// the reasoning that the constant was not obtainable and the worst case was
// "losing an HWC fast path".  Both halves are wrong:
//   * The constant IS obtainable, and we already hold a verified copy:
//     framework/app-bridge/surface/jni/pixel_format_mapper.h defines
//     OH_USAGE_HW_COMPOSER = (1ULL << 10), checked there against OH's own
//     out/<product>/innerkits/ohos-arm64/graphic_surface/surface/include/surface_type.h
//     (lines 324-353).  Declaring it here is REUSE of a checked constant, not a
//     fresh transcription.
//   * The cost is not a fast path.  OH treats this usage bit as MANDATORY --
//     unlike Android, where SurfaceFlinger still composites a buffer that did
//     not ask for it.  A buffer without the bit is refused by OH HWC and the
//     frame falls back to CLIENT composition, i.e. RS re-renders the whole frame
//     on the GPU.  That is an entire extra frame of work (order 10-50%) traded
//     against the well-under-1% this thunk layer costs.
//
// AND WHY THE BUILD CHECKS IT.  This exact bit was once written as (1<<12) in
// one of the adapter copies -- (1<<12) is OH's BUFFER_USAGE_CAMERA_READ.  OH RS
// then saw CAMERA_READ, OH HWC refused the composition ("Apply:250 gfx
// composition can not surpport the type 0"), the buffer was released underneath
// the app, and the app died in its fence/buffer wait path with SIGABRT
// (2026-05-02 G2.14r).  The note on that fix records that the two adapter places
// "had drifted apart" -- so agreement between copies is proven by the build, not
// by anyone remembering.
//
// The next line is parsed by compile_egl_glue.sh gate 8; keep its shape.
#define GLUE_USAGE_HW_COMPOSER_BIT 10
#define GLUE_USAGE_HW_COMPOSER ((uint64_t)1 << GLUE_USAGE_HW_COMPOSER_BIT)

#define GLUE_GPU_USAGE \
    ((uint64_t)NATIVEBUFFER_USAGE_HW_RENDER | \
     (uint64_t)NATIVEBUFFER_USAGE_HW_TEXTURE | \
     (uint64_t)NATIVEBUFFER_USAGE_MEM_DMA | \
     GLUE_USAGE_HW_COMPOSER)

// ---------------------------------------------------------------------------
// oh_anw_get_oh: lazily resolved, never a DT_NEEDED.
//
// A hard link on liboh_adapter_bridge.so would force the linker to resolve the
// bridge's entire closure at the moment the EGL Loader dlopen's this driver.
// By the time a window surface is actually created the bridge is long loaded,
// so a scoped dlsym is both cheap and correct (technique 2, design 7.3).
//
// RTLD_NOLOAD on purpose: if the bridge is not in the process, the window
// cannot be an AdapterAnw either, so there is nothing to gain by pulling it in.
// And never RTLD_DEFAULT -- this library exports the whole egl*/gl* face, so a
// global lookup risks resolving back into ourselves.
// ---------------------------------------------------------------------------
// Resolved on use, and retried until it resolves (#277 review r1): the bridge may not be loaded yet the first
// time a window surface is created, and a failure cached for the life of the process would then misclassify every
// later adapter window.
//
// The loader is never entered with g_bridge_lock held (#277 review r2): Bionic runs DSO constructors under its own
// loader mutex, and dlopen -- RTLD_NOLOAD included -- takes that mutex, so a constructor that creates a window
// surface while another thread resolved under g_bridge_lock would deadlock the two.  dlopen / dlsym run into locals
// with no lock held; g_bridge_lock only guards publishing the result (both-or-neither for the claim pair; a caller
// that lost the race drops its duplicate).  Exactly one bridge handle is kept: a lookup that opened the bridge but
// did not publish closes its handle again, so retries do not pile up loader references.  Logging happens after the
// lock is released.  A mutex, not __atomic builtins: on arm64 those compile to outline atomics and pull
// getauxval / __system_property_get into the glue's imports.  "Not resolved" is logged once per process.
static pthread_mutex_t g_bridge_lock = PTHREAD_MUTEX_INITIALIZER;
static void *g_bridge_handle;                   // the one handle kept, once anything resolved through it
static anw_get_oh_t g_anw_get_oh;
static int g_anw_get_oh_said;

// Publishes `h` as the kept handle unless one is kept already; returns the handle to close (or NULL).
// Call with g_bridge_lock held.
static void *glue_keep_handle_locked(void *h)
{
    if (g_bridge_handle == NULL) {
        g_bridge_handle = h;
        return NULL;
    }
    return h;
}

static anw_get_oh_t glue_anw_get_oh(void)
{
    anw_get_oh_t fn, found = NULL;
    void *h, *to_close = NULL;
    int say = 0;

    pthread_mutex_lock(&g_bridge_lock);
    fn = g_anw_get_oh;
    pthread_mutex_unlock(&g_bridge_lock);
    if (fn != NULL) {
        return fn;
    }
    h = dlopen("liboh_adapter_bridge.so", RTLD_NOLOAD | RTLD_NOW);   // no lock held
    if (h != NULL) {
        found = (anw_get_oh_t)dlsym(h, "oh_anw_get_oh");
    }
    pthread_mutex_lock(&g_bridge_lock);
    if (g_anw_get_oh == NULL && found != NULL) {
        g_anw_get_oh = found;
        to_close = h != NULL ? glue_keep_handle_locked(h) : NULL;
    } else {
        to_close = h;                               // not published (missed, or another thread won)
    }
    fn = g_anw_get_oh;
    if (fn == NULL && !g_anw_get_oh_said) {
        g_anw_get_oh_said = 1;
        say = 1;
    }
    pthread_mutex_unlock(&g_bridge_lock);
    if (to_close != NULL) {
        dlclose(to_close);
    }
    if (say) {
        GLUE_LOGW("oh_anw_get_oh not resolved yet (liboh_adapter_bridge.so handle=%p): AOSP-layout windows are "
                  "forwarded to the blob unchanged until it is; looked up again on every window", h);
    }
    return fn;
}

// ---------------------------------------------------------------------------
// T25 (evidence/T25-lockcanvas/DESIGN.md v3.1 §1): EGL ownership of the OH window.  Mali dequeues on the OH
// window directly, so the bridge's CPU lock (ANativeWindow_lock) only stays apart from the GL producer if every
// window surface created here holds an EGL claim on its OH window.  Resolved like oh_anw_get_oh (retried until it
// resolves, loader entered with no lock held, both-or-neither published under g_bridge_lock).  An unresolved entry
// (a bridge without T25: version skew) counts as a refused claim -- a surface is never created unclaimed
// (GLM r4 B1).
// ---------------------------------------------------------------------------
typedef int (*owner_claim_t)(void *ohWindow);
typedef void (*owner_release_t)(void *ohWindow);

static owner_claim_t g_owner_claim;
static owner_release_t g_owner_release;
static int g_owner_said;

static void glue_owner_fns(owner_claim_t *claim, owner_release_t *release)
{
    owner_claim_t c = NULL;
    owner_release_t r = NULL;
    void *h, *to_close = NULL;
    int say = 0;

    pthread_mutex_lock(&g_bridge_lock);
    *claim = g_owner_claim;
    *release = g_owner_release;
    pthread_mutex_unlock(&g_bridge_lock);
    if (*claim != NULL && *release != NULL) {
        return;
    }
    h = dlopen("liboh_adapter_bridge.so", RTLD_NOLOAD | RTLD_NOW);   // no lock held
    if (h != NULL) {
        c = (owner_claim_t)dlsym(h, "oh_anw_owner_claim_egl");
        r = (owner_release_t)dlsym(h, "oh_anw_owner_release_egl");
    }
    pthread_mutex_lock(&g_bridge_lock);
    if ((g_owner_claim == NULL || g_owner_release == NULL) && c != NULL && r != NULL) {
        g_owner_claim = c;
        g_owner_release = r;
        to_close = glue_keep_handle_locked(h);
    } else {
        to_close = h;
    }
    *claim = g_owner_claim;
    *release = g_owner_release;
    if ((*claim == NULL || *release == NULL) && !g_owner_said) {
        g_owner_said = 1;
        say = 1;
    }
    pthread_mutex_unlock(&g_bridge_lock);
    if (to_close != NULL) {
        dlclose(to_close);
    }
    if (say) {
        GLUE_LOGE("oh_anw_owner_claim_egl / release not resolved (bridge handle=%p): window surfaces on "
                  "adapter windows are refused until they are (unresolved -> refused)", h);
    }
}

// 0 when the claim was taken; -1 when refused or unresolvable.
static int glue_owner_claim(void *ohwin)
{
    owner_claim_t claim;
    owner_release_t release;
    glue_owner_fns(&claim, &release);
    if (claim == NULL || release == NULL) return -1;
    return claim(ohwin) == 0 ? 0 : -1;
}

static void glue_owner_release(void *ohwin)
{
    owner_claim_t claim;
    owner_release_t release;
    glue_owner_fns(&claim, &release);
    if (release != NULL) release(ohwin);
}

// ---------------------------------------------------------------------------
// Complete the properties the blob needs but the AOSP path does not supply.
// ---------------------------------------------------------------------------
static void glue_prepare_window(OHNativeWindow *ohwin, struct ANativeWindow *aospwin,
                                EGLDisplay dpy, EGLConfig config)
{
    uint64_t usage = 0;
    int32_t oh_fmt = 0;
    int32_t oh_w = 0, oh_h = 0;
    int rc;

    // ---- RC-53: promote uncompositable 565/RGB888 OHNativeWindow format -----
    // Apps (Cocos2d-x / Unity / SurfaceView) may call SurfaceHolder.setFormat(RGB_565)
    // before eglCreateWindowSurface.  OH display_buffer_vendor rejects RGB_565 (3)
    // and render_service Mesa EGL rejects fallback BGR_565 (14=0xe), producing
    // permanently black or blurred frames.  Promote to RGBA_8888 (12) or
    // RGBX_8888 (11) matching the chosen 8-8-8 EGLConfig's alpha presence.
    rc = NativeWindowHandleOpt(ohwin, GET_FORMAT, &oh_fmt);
    if (rc == 0 && (oh_fmt == 3 /* RGB_565 */ || oh_fmt == 14 /* BGR_565 */ || oh_fmt == 13 /* RGB_888 */)) {
        EGLint alpha_size = 8;
        EGLint visual_id = 0;
        fn_getConfigAttrib_t get_attr =
                (fn_getConfigAttrib_t)g_mali_slots[GLUE_SLOT_eglGetConfigAttrib];
        if (get_attr != NULL && dpy != EGL_NO_DISPLAY && config != NULL) {
            (void)get_attr(dpy, config, EGL_ALPHA_SIZE, &alpha_size);
            (void)get_attr(dpy, config, EGL_NATIVE_VISUAL_ID, &visual_id);
        }
        int32_t promoted = (visual_id == 11 || visual_id == 12 || visual_id == 20)
                ? (int32_t)visual_id
                : ((alpha_size > 0) ? 12 /* OH_PIXEL_FMT_RGBA_8888 */
                                    : 11 /* OH_PIXEL_FMT_RGBX_8888 */);
        int frc = NativeWindowHandleOpt(ohwin, SET_FORMAT, promoted);
        GLUE_LOGW("RC-53: promoted uncompositable OH window format %d -> %d (vis=%d alpha=%d rc=%d)",
                  oh_fmt, promoted, (int)visual_id, (int)alpha_size, frc);
    }

    // ---- usage: OR the GPU bits in, never replace ---------------------------
    // SET_USAGE overwrites, so read-modify-write is the only way to add the GPU
    // bits without dropping whatever the producer already needs (CPU_READ /
    // MEM_DMA set by OH's own surface defaults, plus whatever AdapterAnw
    // forwarded from AOSP's native_window_set_usage).
    rc = NativeWindowHandleOpt(ohwin, GET_USAGE, &usage);
    if (rc != 0) {
        GLUE_LOGW("GET_USAGE failed rc=%d; setting GPU usage bits alone", rc);
        usage = 0;
    }
    if ((usage & GLUE_GPU_USAGE) != GLUE_GPU_USAGE) {
        uint64_t want = usage | GLUE_GPU_USAGE;
        rc = NativeWindowHandleOpt(ohwin, SET_USAGE, want);
        if (rc != 0) {
            GLUE_LOGE("SET_USAGE(0x%llx) failed rc=%d -- Mali may not be able to "
                      "render into this window's buffers",
                      (unsigned long long)want, rc);
        } else {
            GLUE_LOGI("usage 0x%llx -> 0x%llx (GPU bits added)",
                      (unsigned long long)usage, (unsigned long long)want);
        }
    }

    // ---- geometry: assert only when OH reports none -------------------------
    // Note the OH argument order for GET_BUFFER_GEOMETRY is (height, width) --
    // it is the reverse of SET_BUFFER_GEOMETRY(width, height).  That asymmetry
    // is in the header's own doc comment, and AdapterAnw's query path relies on
    // it too (oh_anativewindow_bridge.cpp aanw_query).
    rc = NativeWindowHandleOpt(ohwin, GET_BUFFER_GEOMETRY, &oh_h, &oh_w);
    if (rc == 0 && oh_w > 0 && oh_h > 0) {
        return;  // producer already sized; leave it alone
    }
    if (aospwin != NULL) {
        int w = 0, h = 0;
        if (aospwin->query(aospwin, NATIVE_WINDOW_WIDTH, &w) == 0 &&
            aospwin->query(aospwin, NATIVE_WINDOW_HEIGHT, &h) == 0 && w > 0 && h > 0) {
            rc = NativeWindowHandleOpt(ohwin, SET_BUFFER_GEOMETRY, w, h);
            GLUE_LOGI("geometry was unset (rc=%d %dx%d); set to %dx%d from the "
                      "window (rc=%d)", rc, oh_w, oh_h, w, h, rc);
            return;
        }
    }
    GLUE_LOGW("window reports no usable geometry (OH rc=%d %dx%d) and none could "
              "be read back from the ANativeWindow; leaving it to the blob",
              rc, oh_w, oh_h);
}


// ---------------------------------------------------------------------------
// OHNativeWindow -> EGLSurface binding table (OBSERVATION ONLY for now).
//
// EGL allows one native window to back exactly one EGLSurface at a time.
// Direction 1 recorded the violation of that rule as an open problem
// (Ability_Lifecycle_Manangent_design 16.8: "hwui repeatedly calls
// eglCreateWindowSurface on the same OHNativeWindow; the 1st succeeds, the
// 2nd/3rd fail"), and direction 2 reproduces it: on the third Activity cycle
// the blob refuses to hand out a buffer --
//   winsysp_window_buffer_get: EGL_BAD_ALLOC; window_buffer:00000000
// -- and hwui turns that into an abort.
//
// The refusal happens inside the blob, against the OHNativeWindow this glue
// unwrapped for it: the adapter's own ANativeWindow::dequeueBuffer is not in
// that path and never reported a failure (measured -- zero
// "dequeueBuffer FAILED" lines at crash time).  So the question this table
// answers is precisely: was the window's PREVIOUS EGLSurface ever destroyed?
//
// This revision only observes and reports.  Enforcing the invariant (destroying
// or reusing the stale surface) is a behaviour change and waits until the log
// says a stale binding is actually there.
// ---------------------------------------------------------------------------
#define GLUE_MAX_WIN_BINDINGS 16

struct glue_win_binding {
    void *win;          // the OHNativeWindow handed to the blob
    EGLSurface surface; // what the blob returned for it
    int claimed;        // T25: this surface's create took an EGL claim on win (released once, by its destroy)
};

static struct glue_win_binding g_win_bindings[GLUE_MAX_WIN_BINDINGS];
static pthread_mutex_t g_win_bind_lock = PTHREAD_MUTEX_INITIALIZER;

// Returns the live surface previously bound to `win`, or EGL_NO_SURFACE.
static EGLSurface glue_find_binding(void *win)
{
    int i;
    EGLSurface found = EGL_NO_SURFACE;
    pthread_mutex_lock(&g_win_bind_lock);
    for (i = 0; i < GLUE_MAX_WIN_BINDINGS; i++) {
        if (g_win_bindings[i].win == win) {
            found = g_win_bindings[i].surface;
            break;
        }
    }
    pthread_mutex_unlock(&g_win_bind_lock);
    return found;
}

// Returns 1 when recorded, 0 when not (table full / nothing to record).
static int glue_record_binding(void *win, EGLSurface surface, int claimed)
{
    int i, slot = -1;
    if (win == NULL || surface == EGL_NO_SURFACE) return 0;
    pthread_mutex_lock(&g_win_bind_lock);
    for (i = 0; i < GLUE_MAX_WIN_BINDINGS; i++) {
        if (g_win_bindings[i].win == win) { slot = i; break; }
        if (slot < 0 && g_win_bindings[i].win == NULL) slot = i;
    }
    if (slot >= 0) {
        if (g_win_bindings[slot].win == win && g_win_bindings[slot].claimed) {
            // A stale binding on the same window keeps its own claim: it is that surface's, released by its destroy
            // (GLM r4 B2).  Move it to another free slot rather than lose it.
            int j, free_slot = -1;
            for (j = 0; j < GLUE_MAX_WIN_BINDINGS; j++) {
                if (g_win_bindings[j].win == NULL) { free_slot = j; break; }
            }
            slot = free_slot;
        }
    }
    if (slot >= 0) {
        g_win_bindings[slot].win = win;
        g_win_bindings[slot].surface = surface;
        g_win_bindings[slot].claimed = claimed;
    }
    pthread_mutex_unlock(&g_win_bind_lock);
    if (slot < 0) {
        // Table full: say so rather than silently losing track, since every
        // later verdict from this table would then be unreliable.
        GLUE_LOGI("binding table full (%d entries) — win=%p not tracked",
                  GLUE_MAX_WIN_BINDINGS, win);
        return 0;
    }
    return 1;
}

// Clears by surface: eglDestroySurface only gets the surface back.  Writes the windows whose EGL claims the cleared
// records held into claimed[] (one entry per claimed record, so a surface value the blob reused releases every claim
// it carried -- T25 review r1 Codex 6) and returns how many.  A surface never recorded, recorded without a claim, or
// already cleared (a double destroy) releases nothing (GLM r4 B2).
static int glue_clear_binding_by_surface(EGLSurface surface, void *claimed[GLUE_MAX_WIN_BINDINGS])
{
    int i, n = 0;
    pthread_mutex_lock(&g_win_bind_lock);
    for (i = 0; i < GLUE_MAX_WIN_BINDINGS; i++) {
        if (g_win_bindings[i].surface == surface && g_win_bindings[i].win != NULL) {
            if (g_win_bindings[i].claimed) claimed[n++] = g_win_bindings[i].win;
            g_win_bindings[i].win = NULL;
            g_win_bindings[i].surface = EGL_NO_SURFACE;
            g_win_bindings[i].claimed = 0;
        }
    }
    pthread_mutex_unlock(&g_win_bind_lock);
    return n;
}

// ---------------------------------------------------------------------------
// eglDestroySurface -- intercepted only to keep the binding table honest.
// Behaviour is unchanged: forward, then forget the binding.
// ---------------------------------------------------------------------------
EGLAPI EGLBoolean EGLAPIENTRY eglDestroySurface(EGLDisplay dpy, EGLSurface surface)
{
    g_glue_error = EGL_SUCCESS;
    EGLBoolean ok = ((fn_destroySurface_t)g_mali_slots[GLUE_SLOT_eglDestroySurface])(
            dpy, surface);
    GLUE_LOGI("eglDestroySurface: surface=%p ok=%d", (void *)surface, (int)ok);
    if (ok) {
        void *claimed[GLUE_MAX_WIN_BINDINGS];
        int i, n = glue_clear_binding_by_surface(surface, claimed);
        for (i = 0; i < n; i++) glue_owner_release(claimed[i]);
        glue_forget_promoted_handle(dpy, surface, 0);
    }
    return ok;
}

// ---------------------------------------------------------------------------
// T37: recognising an AOSP ANativeWindow the bridge does not own.
//
// The AOSP constructor stamps common.magic = ANDROID_NATIVE_WINDOW_MAGIC ('_wnd') and common.version =
// sizeof(ANativeWindow) (system/window.h).  An OH NativeWindow starts with a C++ vtable pointer (NativeWindowMagic
// derives from OHOS::RefBase), so it matches both words only if a vtable address happened to equal them: the low
// half '_wnd' and the high half the struct size -- not an address a 64-bit process maps.  Both words are read; they
// are the first 8 bytes of any object the caller can legitimately pass here.
// ---------------------------------------------------------------------------
static int glue_is_aosp_anw(const struct ANativeWindow *w)
{
    return w != NULL && w->common.magic == ANDROID_NATIVE_WINDOW_MAGIC &&
           w->common.version == (int)sizeof(struct ANativeWindow);
}

// One ERROR line per refused window, with what the window says about itself, so the refusal can be matched to the
// producer that made it (an ImageReader logs "ImageReader-<w>x<h>f<format>m<max>"; the default size matches it, the
// format does not: libEGL has set the EGL config's format on the window by now).  Only queries a libgui Surface
// answers from its own fields under its own mutex are asked (Surface::query: CONCRETE_TYPE, DEFAULT_WIDTH /
// DEFAULT_HEIGHT, FORMAT once libEGL set it, which eglCreateWindowSurfaceTmpl does just before calling the driver);
// WIDTH / HEIGHT / CONSUMER_USAGE_BITS would go to the IGraphicBufferProducer and are not asked here.  A query that
// fails is printed as -1.
static void glue_report_aosp_anw(struct ANativeWindow *w)
{
    int type = -1, width = -1, height = -1, format = -1;
    if (w->query != NULL) {
        if (w->query(w, NATIVE_WINDOW_CONCRETE_TYPE, &type) != 0) type = -1;
        if (w->query(w, NATIVE_WINDOW_DEFAULT_WIDTH, &width) != 0) width = -1;
        if (w->query(w, NATIVE_WINDOW_DEFAULT_HEIGHT, &height) != 0) height = -1;
        if (w->query(w, NATIVE_WINDOW_FORMAT, &format) != 0) format = -1;
    }
    GLUE_LOGE("eglCreateWindowSurface: win=%p is an AOSP ANativeWindow (magic '_wnd', version %d) that is not an "
              "adapter window: "
              "concrete_type=%d default %dx%d format=%d -> EGL_BAD_NATIVE_WINDOW "
              "(the Mali blob needs an OHNativeWindow; T37)",
              (void *)w, w->common.version, type, width, height, format);
}

// ---------------------------------------------------------------------------
// The glue's own EGL error (T37 / T25 refusals).
//
// A window the glue refuses is never handed to the blob, not even as a NULL window: what the blob does with one is
// unspecified, and AOSP libEGL's eglCreateWindowSurfaceTmpl only disconnects the window on EGL_NO_SURFACE, it sets no
// error of its own.  So the refusal records EGL_BAD_NATIVE_WINDOW here, per thread as EGL errors are, and
// eglGetError -- which libEGL's eglGetErrorImpl asks the driver for first -- reports it once.
//
// Limit: only the glue's own entries (window creation and destruction) clear it.  An EGL call that goes straight
// to the blob between the refusal and the eglGetError does not, so that eglGetError still reports the refusal.
// ---------------------------------------------------------------------------
static EGLSurface glue_refuse(EGLint error)
{
    g_glue_error = error;
    return EGL_NO_SURFACE;
}

__attribute__((visibility("hidden")))
void glue_set_error(EGLint error)
{
    g_glue_error = error;
}

__attribute__((visibility("hidden")))
void glue_clear_error(void)
{
    g_glue_error = EGL_SUCCESS;
}

// Re-entrancy: the refusal's diagnostics call the window's query(); an app-installed query interceptor that calls
// eglGetError from there would see the blob's pending error before the refusal is recorded.  Accepted (#277
// review r1, minor): query interceptors are rare and the refusal itself is still reported afterwards.
EGLAPI EGLint EGLAPIENTRY eglGetError(void)
{
    // the blob's error is always read, so that its own pending error is cleared as one eglGetError would
    EGLint blob = ((fn_getError_t)g_mali_slots[GLUE_SLOT_eglGetError])();
    EGLint mine = g_glue_error;
    g_glue_error = EGL_SUCCESS;
    return mine != EGL_SUCCESS ? mine : blob;
}

// ---------------------------------------------------------------------------
// eglCreateWindowSurface -- the translation point.
// ---------------------------------------------------------------------------
EGLAPI EGLSurface EGLAPIENTRY eglCreateWindowSurface(EGLDisplay dpy, EGLConfig config,
                                                     EGLNativeWindowType win,
                                                     const EGLint *attrib_list)
{
    anw_get_oh_t get_oh = glue_anw_get_oh();
    struct ANativeWindow *aospwin = (struct ANativeWindow *)win;
    OHNativeWindow *ohwin = NULL;
    void *pass;

    g_glue_error = EGL_SUCCESS;                  // a new glue call: an older refusal is no longer the last error
    EGLConfig orig_config = config;
    config = glue_promote_config(dpy, config);
    if (get_oh != NULL && aospwin != NULL) {
        ohwin = get_oh(aospwin);
    }

    if (ohwin != NULL) {
        // T25: an adapter window's surface holds an EGL claim on its OH window for its lifetime.  Refused (a CPU
        // buffer is locked on it) or unresolvable: no surface, EGL_BAD_NATIVE_WINDOW from the glue (never the blob).
        if (glue_owner_claim((void *)ohwin) != 0) {
            GLUE_LOGE("eglCreateWindowSurface: win=%p -> EGL claim refused (CPU-locked or bridge without T25)",
                      (void *)ohwin);
            return glue_refuse(EGL_BAD_NATIVE_WINDOW);
        }
        glue_prepare_window(ohwin, aospwin, dpy, config);
        pass = (void *)ohwin;
    } else if (get_oh != NULL && glue_is_aosp_anw(aospwin)) {
        // T37: an AOSP ANativeWindow that is not an AdapterAnw -- an in-process libgui Surface (ImageReader's
        // producer, a BufferQueue the app made).  The blob reads it as an OHNativeWindow, finds magic 0 where OH
        // keeps NativeWindowMagic::magic (AOSP's common.reserved[]) and dereferences null (C634 SIGSEGV).  Refused
        // by the glue itself -- EGL_NO_SURFACE, eglGetError EGL_BAD_NATIVE_WINDOW, the blob never called -- and
        // logged at ERROR so it is visible by default.
        glue_report_aosp_anw(aospwin);
        return glue_refuse(EGL_BAD_NATIVE_WINDOW);
    } else {
        // Neither an AdapterAnw nor an AOSP ANativeWindow: the caller already holds an OHNativeWindow (or
        // something else the blob understands).  Forward unchanged.  With the bridge not resolved yet an adapter
        // window cannot be told from a foreign AOSP one, so the window is forwarded as before T37 -- the lookup's
        // one WARN says so (#277 review r1: never refuse what may be a live adapter window).
        pass = (void *)win;
    }
    {
        EGLSurface stale = glue_find_binding(pass);
        if (stale != EGL_NO_SURFACE) {
            // The measurement direction 1 could not make (16.8 left the
            // asymmetry unexplained): this window still carries a surface the
            // caller never destroyed.  Reported, not corrected, this round.
            GLUE_LOGI("eglCreateWindowSurface: STALE BINDING win=%p already bound to "
                      "surface=%p — creating a second one", pass, (void *)stale);
        }
    }

    GLUE_LOGI("eglCreateWindowSurface: win=%p -> %p (unwrapped=%d)",
              (void *)win, pass, ohwin != NULL);

    EGLSurface created =
            ((fn_createWindowSurface_t)g_mali_slots[GLUE_SLOT_eglCreateWindowSurface])(
                    dpy, config, pass, attrib_list);
    if (created != EGL_NO_SURFACE) {
        if (config != orig_config) {
            glue_record_promoted_config_id(dpy, created, 0, orig_config, config);
        } else {
            glue_forget_promoted_handle(dpy, created, 0);
        }
    }
    GLUE_LOGI("eglCreateWindowSurface: win=%p -> surface=%p", pass, (void *)created);
    if (ohwin != NULL) {
        // The claim belongs to this surface: kept if the surface exists and is tracked, given back otherwise (a
        // failed create, or a full table that could not record it -- logged, the exclusion then degrades).
        if (created == EGL_NO_SURFACE) {
            glue_owner_release((void *)ohwin);
        } else if (!glue_record_binding(pass, created, 1)) {
            // Table full: the surface exists but its destroy cannot find the claim.  The claim is kept, not given back
            // (T25 review r1 Codex 4): fail closed for the CPU lock on this window, which stays EGL-owned; GL itself is
            // unaffected.
            GLUE_LOGE("eglCreateWindowSurface: surface=%p untracked (table full) -> EGL claim kept: CPU lock on this "
                      "window refused from now on", (void *)created);
        }
    } else {
        glue_record_binding(pass, created, 0);
    }
    return created;
}

// ---------------------------------------------------------------------------
// EGL_EXT_platform_base surface entries.
//
// The blob advertises that extension in its client-extension string but exports
// none of its entry points (M1).  glue_display.c passes the string through, so
// these must exist and must be real -- see the note there.  Both are thin: the
// window one reuses the translation above; the pixmap one is exactly the EGL
// 1.4 call, since a "platform pixmap" on this platform is a native pixmap.
// ---------------------------------------------------------------------------
EGLAPI EGLSurface EGLAPIENTRY eglCreatePlatformWindowSurfaceEXT(EGLDisplay dpy, EGLConfig config,
                                                                void *native_window,
                                                                const EGLint *attrib_list)
{
    return eglCreateWindowSurface(dpy, config, (EGLNativeWindowType)native_window, attrib_list);
}

EGLAPI EGLSurface EGLAPIENTRY eglCreatePlatformPixmapSurfaceEXT(EGLDisplay dpy, EGLConfig config,
                                                                void *native_pixmap,
                                                                const EGLint *attrib_list)
{
    return ((fn_createPixmapSurface_t)g_mali_slots[GLUE_SLOT_eglCreatePixmapSurface])(
            dpy, config, (EGLNativePixmapType)native_pixmap, attrib_list);
}
