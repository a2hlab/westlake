// ============================================================================
// glue_display.c -- the display / query / proc-address entries of the Mali EGL
// glue that cannot be a blind thunk.
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v2.html section 7.4.
//
// M1 measurement this file is built on (data/mali_dynsym_def.txt):
//   * the blob exports eglGetDisplay and eglQueryString;
//   * it exports NEITHER eglGetPlatformDisplay NOR eglGetPlatformDisplayEXT --
//     nor any other EGL 1.5 core entry (no eglCreateImage / eglCreateSync /
//     eglCreatePlatformWindowSurface ...).  It is an EGL 1.4 driver with KHR
//     extension spellings (eglCreateImageKHR, eglCreateSyncKHR, ...);
//   * its client-extension string nevertheless advertises EGL_EXT_platform_base.
//
// Two consequences:
//
// 1. The platform-display entries are SYNTHESISED here and routed to the only
//    display path the blob has, eglGetDisplay.  AOSP tolerates a driver with
//    no eglGetPlatformDisplay (egl_display.cpp:204-217 falls back to
//    eglGetDisplay), so this is not needed to make the loader work -- it is
//    needed so that the extension string we pass through is TRUE.
//
// 2. eglQueryString is passed through unchanged.  This is the design's
//    "either/or" (section 7.4, extension-string handling) resolved in favour of
//    pass-through, and it is only honest because this file plus glue_window.c
//    supply all three EGL_EXT_platform_base entry points.  If a future blob
//    revision advertises an extension whose entries we cannot supply, the
//    choice has to be revisited here -- an advertised-but-absent entry point is
//    the classic trap the design calls out.
//
// RTLD_DEFAULT is never used anywhere in the glue: this library exports the
// same names as the blob, so RTLD_DEFAULT would resolve straight back into our
// own thunks.  Everything goes through g_mali_slots[], filled from the blob
// handle in glue_init.c.
// ============================================================================
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#define EGL_EGLEXT_PROTOTYPES

#include <EGL/egl.h>
#include <EGL/eglext.h>

#include <pthread.h>
#include <string.h>

#include "glue_slots.h"
#include "glue_diag.h"
#include "glue_mesa_cache_guard.h"

// Diagnostics go through glue_diag.h (hilog), NEVER through __android_log_* or
// async_safe_*: those transports are dead on this device and a message sent
// down them disappears without trace.  See glue_diag.h for the precedent.
#define GLUE_LOGI(...) glue_log(GLUE_LV_INFO, __VA_ARGS__)
#define GLUE_LOGW(...) glue_log(GLUE_LV_WARN, __VA_ARGS__)
#define GLUE_LOGE(...) glue_log(GLUE_LV_ERROR, __VA_ARGS__)

// ---- blob entry types (only the ones this file calls through) --------------
typedef EGLDisplay (*fn_getDisplay_t)(EGLNativeDisplayType);
typedef const char *(*fn_queryString_t)(EGLDisplay, EGLint);
typedef __eglMustCastToProperFunctionPointerType (*fn_getProcAddress_t)(const char *);
typedef EGLBoolean (*fn_chooseConfig_t)(EGLDisplay, const EGLint *, EGLConfig *, EGLint, EGLint *);
typedef EGLBoolean (*fn_getConfigs_t)(EGLDisplay, EGLConfig *, EGLint, EGLint *);
typedef EGLBoolean (*fn_getConfigAttrib_t)(EGLDisplay, EGLConfig, EGLint, EGLint *);
typedef EGLContext (*fn_createContext_t)(EGLDisplay, EGLConfig, EGLContext, const EGLint *);
typedef EGLBoolean (*fn_destroyContext_t)(EGLDisplay, EGLContext);
typedef EGLBoolean (*fn_queryContext_t)(EGLDisplay, EGLContext, EGLint, EGLint *);
typedef EGLSurface (*fn_createPbufferSurface_t)(EGLDisplay, EGLConfig, const EGLint *);
typedef EGLBoolean (*fn_querySurface_t)(EGLDisplay, EGLSurface, EGLint, EGLint *);

// ---------------------------------------------------------------------------
// eglGetDisplay -- the one real display path.
//
// Typed rather than thunked because eglGetProcAddress (below) has to be able
// to hand out THIS address for the platform-display synthesis, and because it
// is the anchor the synthesised entries route to.
// ---------------------------------------------------------------------------
static void glue_mesa_cache_log(const char *msg)
{
    GLUE_LOGI("%s", msg);
}

EGLAPI EGLDisplay EGLAPIENTRY eglGetDisplay(EGLNativeDisplayType display_id)
{
    struct glue_mesa_cache_saved cache_saved;
    glue_mesa_cache_save(&cache_saved);
    EGLDisplay dpy = ((fn_getDisplay_t)g_mali_slots[GLUE_SLOT_eglGetDisplay])(display_id);
    (void)glue_mesa_cache_restore(&cache_saved, glue_mesa_cache_log);
    GLUE_LOGI("eglGetDisplay(%p) -> %p", (void *)display_id, dpy);
    return dpy;
}

// ---------------------------------------------------------------------------
// Synthesised platform-display entries.
//
// Both ignore attrib_list, because the blob has no way to consume one: its
// only display entry is eglGetDisplay.  An attribute list is therefore
// reported and dropped rather than silently accepted -- the same thing AOSP's
// own wrapper does when it takes this fallback (egl_display.cpp:213).
//
// An unrecognised platform is a hard EGL_NO_DISPLAY, not a guess: pretending
// that some other platform's native_display is an EGLNativeDisplayType would
// hand the blob a pointer of the wrong kind.
// ---------------------------------------------------------------------------
static EGLDisplay glue_platform_display(EGLenum platform, void *native_display,
                                        int have_attribs, const char *who)
{
    if (platform != EGL_PLATFORM_ANDROID_KHR) {
        GLUE_LOGE("%s: platform 0x%x is not EGL_PLATFORM_ANDROID_KHR (0x%x); the "
                  "Mali blob exposes no platform-display entry, so there is no "
                  "path for it -> EGL_NO_DISPLAY",
                  who, (unsigned)platform, (unsigned)EGL_PLATFORM_ANDROID_KHR);
        return EGL_NO_DISPLAY;
    }
    if (have_attribs) {
        GLUE_LOGW("%s: attribute list ignored (blob has only eglGetDisplay)", who);
    }
    {
        struct glue_mesa_cache_saved cache_saved;
        glue_mesa_cache_save(&cache_saved);
        EGLDisplay dpy = ((fn_getDisplay_t)g_mali_slots[GLUE_SLOT_eglGetDisplay])(
                (EGLNativeDisplayType)native_display);
        (void)glue_mesa_cache_restore(&cache_saved, glue_mesa_cache_log);
        return dpy;
    }
}

EGLAPI EGLDisplay EGLAPIENTRY eglGetPlatformDisplay(EGLenum platform, void *native_display,
                                                    const EGLAttrib *attrib_list)
{
    int have = (attrib_list != NULL && attrib_list[0] != EGL_NONE);
    return glue_platform_display(platform, native_display, have, "eglGetPlatformDisplay");
}

EGLAPI EGLDisplay EGLAPIENTRY eglGetPlatformDisplayEXT(EGLenum platform, void *native_display,
                                                       const EGLint *attrib_list)
{
    int have = (attrib_list != NULL && attrib_list[0] != EGL_NONE);
    return glue_platform_display(platform, native_display, have, "eglGetPlatformDisplayEXT");
}

// ---------------------------------------------------------------------------
// RC-53: Promote uncompositable low-bit-depth (< 8-8-8, e.g. RGB_565) window
// EGLConfigs cleanly for BOTH:
//   (a) apps picking configs[0] from eglChooseConfig/eglGetConfigs (Unity,
//       Pikmin, NDK): reorder compositable >= 8-8-8 configs BEFORE < 8-8-8
//       window configs while keeping < 8-8-8 configs in the tail so callers
//       like Android's GLSurfaceView$ComponentSizeChooser(5,6,5,0,...) that
//       assert exact r==5&&g==6&&b==5 still find a matching config instead of
//       throwing IllegalArgumentException("No config chosen").
//   (b) apps that explicitly select a < 8-8-8 window config and pass it to
//       eglCreateContext / eglCreateWindowSurface / eglCreatePbufferSurface:
//       deterministically remap it via glue_promote_config() to a matching
//       compositable 8-8-8 EGLConfig (same depth/stencil/samples/renderable)
//       so Mesa allocates RGBA_8888/RGBX_8888 buffers that GbmAllocMem and
//       render_service Mesa EGL composite cleanly (zero format_0xe drops).
// ---------------------------------------------------------------------------
#define GLUE_MAX_CONFIGS 256
#define GLUE_MAX_ATTRIB_INTS 256

#ifndef EGL_RECORDABLE_ANDROID
#define EGL_RECORDABLE_ANDROID 0x3142
#endif
#ifndef EGL_FRAMEBUFFER_TARGET_ANDROID
#define EGL_FRAMEBUFFER_TARGET_ANDROID 0x3147
#endif

static int glue_is_android_bool_config_attrib(EGLint attr)
{
    return attr == EGL_RECORDABLE_ANDROID || attr == EGL_FRAMEBUFFER_TARGET_ANDROID;
}

static int glue_is_valid_egl_bool_or_dont_care(EGLint val)
{
    return val == EGL_TRUE || val == EGL_FALSE || val == EGL_DONT_CARE;
}

// r5q: Android callers (MediaCodec surface encoders, video editors such as
// Alight Motion) pass EGL_RECORDABLE_ANDROID (0x3142) or
// EGL_FRAMEBUFFER_TARGET_ANDROID (0x3147) to eglChooseConfig.  The OH Mali/Mesa
// EGL driver does not advertise those Android-specific config attributes and
// returns EGL_BAD_ATTRIBUTE (0x3004).  Strip them ONLY when their values are
// legal (EGL_TRUE / EGL_FALSE / EGL_DONT_CARE) so genuinely invalid attribute
// values still surface EGL_BAD_ATTRIBUTE.
static const EGLint *glue_filter_android_config_attribs(const EGLint *attrib_list,
                                                        EGLint *scratch,
                                                        size_t scratch_cap)
{
    size_t i;
    size_t out = 0;
    int stripped = 0;

    if (attrib_list == NULL || scratch == NULL || scratch_cap < 2) {
        return attrib_list;
    }

    for (i = 0; i + 1 < scratch_cap; i += 2) {
        EGLint attr = attrib_list[i];
        EGLint val;
        if (attr == EGL_NONE) {
            break;
        }
        val = attrib_list[i + 1];
        if (glue_is_android_bool_config_attrib(attr)) {
            if (!glue_is_valid_egl_bool_or_dont_care(val)) {
                return attrib_list;
            }
            stripped++;
        }
    }
    if (stripped == 0 || i + 1 >= scratch_cap || attrib_list[i] != EGL_NONE) {
        return attrib_list;
    }

    for (i = 0; attrib_list[i] != EGL_NONE; i += 2) {
        EGLint attr = attrib_list[i];
        EGLint val = attrib_list[i + 1];
        if (glue_is_android_bool_config_attrib(attr)) {
            continue;
        }
        scratch[out++] = attr;
        scratch[out++] = val;
    }
    scratch[out] = EGL_NONE;
    GLUE_LOGI("r5q: stripped %d Android EGL config attrib(s) in eglChooseConfig", stripped);
    return scratch;
}

static int glue_is_uncompositable_lowbit_window_config(EGLDisplay dpy, EGLConfig cfg)
{
    fn_getConfigAttrib_t get_attr =
            (fn_getConfigAttrib_t)g_mali_slots[GLUE_SLOT_eglGetConfigAttrib];
    EGLint r = 0, g = 0, b = 0, st = 0;
    if (get_attr == NULL || dpy == EGL_NO_DISPLAY || cfg == NULL) {
        return 0;
    }
    if (!get_attr(dpy, cfg, EGL_SURFACE_TYPE, &st)) {
        return 0;
    }
    if ((st & EGL_WINDOW_BIT) == 0) {
        return 0;
    }
    if (!get_attr(dpy, cfg, EGL_RED_SIZE, &r) ||
        !get_attr(dpy, cfg, EGL_GREEN_SIZE, &g) ||
        !get_attr(dpy, cfg, EGL_BLUE_SIZE, &b)) {
        return 0;
    }
    return (r > 0 && r < 8 && g > 0 && g < 8 && b > 0 && b < 8);
}

// Hidden helper shared with glue_window.c: deterministically remaps a < 8-8-8
// window EGLConfig to a matching compositable 8-8-8 EGLConfig on the same display.
__attribute__((visibility("hidden")))
EGLConfig glue_promote_config(EGLDisplay dpy, EGLConfig cfg)
{
    fn_getConfigAttrib_t get_attr =
            (fn_getConfigAttrib_t)g_mali_slots[GLUE_SLOT_eglGetConfigAttrib];
    fn_chooseConfig_t choose =
            (fn_chooseConfig_t)g_mali_slots[GLUE_SLOT_eglChooseConfig];
    EGLint a = 0, depth = 0, stencil = 0, samples = 0, sb = 0, rt = 0, st = 0;
    EGLConfig out = NULL;
    EGLint n = 0;

    if (!glue_is_uncompositable_lowbit_window_config(dpy, cfg) || choose == NULL) {
        return cfg;
    }
    (void)get_attr(dpy, cfg, EGL_ALPHA_SIZE, &a);
    (void)get_attr(dpy, cfg, EGL_DEPTH_SIZE, &depth);
    (void)get_attr(dpy, cfg, EGL_STENCIL_SIZE, &stencil);
    (void)get_attr(dpy, cfg, EGL_SAMPLES, &samples);
    (void)get_attr(dpy, cfg, EGL_SAMPLE_BUFFERS, &sb);
    (void)get_attr(dpy, cfg, EGL_RENDERABLE_TYPE, &rt);
    (void)get_attr(dpy, cfg, EGL_SURFACE_TYPE, &st);

    // Prefer exact alpha class (RGBX_8888 if a==0, RGBA_8888 if a>0), then relax alpha/samples.
    {
        const EGLint attribs_strict[] = {
            EGL_RED_SIZE, 8,
            EGL_GREEN_SIZE, 8,
            EGL_BLUE_SIZE, 8,
            EGL_ALPHA_SIZE, (a > 0) ? 8 : 0,
            EGL_DEPTH_SIZE, depth,
            EGL_STENCIL_SIZE, stencil,
            EGL_SAMPLE_BUFFERS, sb,
            EGL_SAMPLES, samples,
            EGL_RENDERABLE_TYPE, rt,
            EGL_SURFACE_TYPE, st,
            EGL_NONE
        };
        if (choose(dpy, attribs_strict, &out, 1, &n) && n > 0 && out != NULL) {
            GLUE_LOGW("RC-53: promoted low-bit config %p -> %p (d=%d s=%d a=%d)",
                      cfg, out, (int)depth, (int)stencil, (int)a);
            return out;
        }
    }
    {
        const EGLint attribs_rgba[] = {
            EGL_RED_SIZE, 8,
            EGL_GREEN_SIZE, 8,
            EGL_BLUE_SIZE, 8,
            EGL_ALPHA_SIZE, 8,
            EGL_DEPTH_SIZE, depth,
            EGL_STENCIL_SIZE, stencil,
            EGL_RENDERABLE_TYPE, rt,
            EGL_SURFACE_TYPE, EGL_WINDOW_BIT,
            EGL_NONE
        };
        if (choose(dpy, attribs_rgba, &out, 1, &n) && n > 0 && out != NULL) {
            GLUE_LOGW("RC-53: promoted low-bit config %p -> %p (fallback RGBA8888 d=%d s=%d)",
                      cfg, out, (int)depth, (int)stencil);
            return out;
        }
    }
    return cfg;
}

static int glue_attribs_exclude_window(const EGLint *attrib_list)
{
    size_t i;
    if (attrib_list == NULL) {
        return 0;
    }
    for (i = 0; i < 128 && attrib_list[i] != EGL_NONE; i += 2) {
        if (attrib_list[i] == EGL_SURFACE_TYPE) {
            EGLint val = attrib_list[i + 1];
            if (val != EGL_DONT_CARE && (val & EGL_WINDOW_BIT) == 0) {
                return 1;
            }
            return 0;
        }
    }
    return 0;
}

static EGLBoolean glue_reorder_configs_out(EGLDisplay dpy, const EGLConfig *all, EGLint total,
                                           EGLConfig *configs, EGLint config_size,
                                           EGLint *num_config)
{
    EGLConfig ordered[GLUE_MAX_CONFIGS];
    EGLint n_hi = 0;
    EGLint n_tot = 0;
    EGLint i;

    if (total > GLUE_MAX_CONFIGS) {
        total = GLUE_MAX_CONFIGS;
    }
    // Pass 1: all compositable (>= 8-8-8 or non-window) configs in original EGL order.
    for (i = 0; i < total; i++) {
        if (!glue_is_uncompositable_lowbit_window_config(dpy, all[i])) {
            ordered[n_tot++] = all[i];
        }
    }
    n_hi = n_tot;
    // Pass 2: keep < 8-8-8 configs at the tail so exact-match choosers (GLSurfaceView
    // ComponentSizeChooser(5,6,5,0,...)) still find a match instead of throwing.
    // Any use of those configs is promoted cleanly in eglCreateContext/Surface.
    for (i = 0; i < total; i++) {
        if (glue_is_uncompositable_lowbit_window_config(dpy, all[i])) {
            ordered[n_tot++] = all[i];
        }
    }
    (void)n_hi;
    if (configs == NULL) {
        *num_config = n_tot;
        return EGL_TRUE;
    }
    if (config_size <= 0) {
        *num_config = 0;
        return EGL_TRUE;
    }
    if (n_tot > config_size) {
        n_tot = config_size;
    }
    memcpy(configs, ordered, (size_t)n_tot * sizeof(EGLConfig));
    *num_config = n_tot;
    return EGL_TRUE;
}

EGLAPI EGLBoolean EGLAPIENTRY eglChooseConfig(EGLDisplay dpy, const EGLint *attrib_list,
                                              EGLConfig *configs, EGLint config_size,
                                              EGLint *num_config)
{
    fn_chooseConfig_t fn = (fn_chooseConfig_t)g_mali_slots[GLUE_SLOT_eglChooseConfig];
    EGLConfig all[GLUE_MAX_CONFIGS];
    EGLint filtered[GLUE_MAX_ATTRIB_INTS];
    const EGLint *eff_attribs = glue_filter_android_config_attribs(
            attrib_list, filtered, sizeof(filtered) / sizeof(filtered[0]));
    EGLint total = 0;

    if (num_config == NULL || glue_attribs_exclude_window(eff_attribs)) {
        return fn(dpy, eff_attribs, configs, config_size, num_config);
    }
    if (!fn(dpy, eff_attribs, all, GLUE_MAX_CONFIGS, &total)) {
        return EGL_FALSE;
    }
    if (total <= 0) {
        *num_config = 0;
        return EGL_TRUE;
    }
    return glue_reorder_configs_out(dpy, all, total, configs, config_size, num_config);
}

EGLAPI EGLBoolean EGLAPIENTRY eglGetConfigs(EGLDisplay dpy, EGLConfig *configs,
                                            EGLint config_size, EGLint *num_config)
{
    fn_getConfigs_t fn = (fn_getConfigs_t)g_mali_slots[GLUE_SLOT_eglGetConfigs];
    EGLConfig all[GLUE_MAX_CONFIGS];
    EGLint total = 0;

    if (num_config == NULL) {
        return fn(dpy, configs, config_size, num_config);
    }
    if (!fn(dpy, all, GLUE_MAX_CONFIGS, &total)) {
        return EGL_FALSE;
    }
    if (total <= 0) {
        *num_config = 0;
        return EGL_TRUE;
    }
    return glue_reorder_configs_out(dpy, all, total, configs, config_size, num_config);
}

// ---------------------------------------------------------------------------
// RC-53b: Preserve caller's requested EGL_CONFIG_ID on promoted contexts and
// surfaces so eglQueryContext(..., EGL_CONFIG_ID) and eglQuerySurface(...,
// EGL_CONFIG_ID) return the exact config ID the caller passed (fixes Khronos
// dEQP-EGL.functional.query_context.query_context.rgb565_{pbuffer,window}).
// ---------------------------------------------------------------------------
#define GLUE_MAX_PROMOTED_HANDLES 64

struct glue_promoted_handle {
    EGLDisplay dpy;
    void *handle;
    int is_ctx;
    EGLint orig_config_id;
};

static struct glue_promoted_handle g_promoted_handles[GLUE_MAX_PROMOTED_HANDLES];
static pthread_mutex_t g_promoted_lock = PTHREAD_MUTEX_INITIALIZER;

__attribute__((visibility("hidden")))
void glue_record_promoted_config_id(EGLDisplay dpy, void *handle, int is_ctx,
                                    EGLConfig orig_cfg, EGLConfig use_cfg)
{
    fn_getConfigAttrib_t get_attr =
            (fn_getConfigAttrib_t)g_mali_slots[GLUE_SLOT_eglGetConfigAttrib];
    EGLint orig_id = 0;
    int i, free_slot = -1;

    if (handle == NULL || orig_cfg == use_cfg || get_attr == NULL) {
        return;
    }
    if (!get_attr(dpy, orig_cfg, EGL_CONFIG_ID, &orig_id) || orig_id <= 0) {
        return;
    }
    pthread_mutex_lock(&g_promoted_lock);
    for (i = 0; i < GLUE_MAX_PROMOTED_HANDLES; i++) {
        if (g_promoted_handles[i].handle == handle &&
            g_promoted_handles[i].dpy == dpy &&
            g_promoted_handles[i].is_ctx == is_ctx) {
            g_promoted_handles[i].orig_config_id = orig_id;
            pthread_mutex_unlock(&g_promoted_lock);
            return;
        }
        if (free_slot < 0 && g_promoted_handles[i].handle == NULL) {
            free_slot = i;
        }
    }
    if (free_slot >= 0) {
        g_promoted_handles[free_slot].dpy = dpy;
        g_promoted_handles[free_slot].handle = handle;
        g_promoted_handles[free_slot].is_ctx = is_ctx;
        g_promoted_handles[free_slot].orig_config_id = orig_id;
    }
    pthread_mutex_unlock(&g_promoted_lock);
}

static int glue_lookup_promoted_config_id(EGLDisplay dpy, void *handle, int is_ctx,
                                          EGLint *out_id)
{
    int i;
    if (handle == NULL || out_id == NULL) {
        return 0;
    }
    pthread_mutex_lock(&g_promoted_lock);
    for (i = 0; i < GLUE_MAX_PROMOTED_HANDLES; i++) {
        if (g_promoted_handles[i].handle == handle &&
            g_promoted_handles[i].dpy == dpy &&
            g_promoted_handles[i].is_ctx == is_ctx) {
            *out_id = g_promoted_handles[i].orig_config_id;
            pthread_mutex_unlock(&g_promoted_lock);
            return 1;
        }
    }
    pthread_mutex_unlock(&g_promoted_lock);
    return 0;
}

__attribute__((visibility("hidden")))
void glue_forget_promoted_handle(EGLDisplay dpy, void *handle, int is_ctx)
{
    int i;
    if (handle == NULL) {
        return;
    }
    pthread_mutex_lock(&g_promoted_lock);
    for (i = 0; i < GLUE_MAX_PROMOTED_HANDLES; i++) {
        if (g_promoted_handles[i].handle == handle &&
            g_promoted_handles[i].dpy == dpy &&
            g_promoted_handles[i].is_ctx == is_ctx) {
            g_promoted_handles[i].dpy = EGL_NO_DISPLAY;
            g_promoted_handles[i].handle = NULL;
            g_promoted_handles[i].is_ctx = 0;
            g_promoted_handles[i].orig_config_id = 0;
        }
    }
    pthread_mutex_unlock(&g_promoted_lock);
}

EGLAPI EGLContext EGLAPIENTRY eglCreateContext(EGLDisplay dpy, EGLConfig config,
                                               EGLContext share_context,
                                               const EGLint *attrib_list)
{
    fn_createContext_t fn = (fn_createContext_t)g_mali_slots[GLUE_SLOT_eglCreateContext];
    EGLConfig use_cfg = glue_promote_config(dpy, config);
    EGLContext ctx = fn(dpy, use_cfg, share_context, attrib_list);
    if (ctx != EGL_NO_CONTEXT) {
        if (use_cfg != config) {
            glue_record_promoted_config_id(dpy, ctx, 1, config, use_cfg);
        } else {
            glue_forget_promoted_handle(dpy, ctx, 1);
        }
    }
    return ctx;
}

EGLAPI EGLBoolean EGLAPIENTRY eglDestroyContext(EGLDisplay dpy, EGLContext ctx)
{
    fn_destroyContext_t fn = (fn_destroyContext_t)g_mali_slots[GLUE_SLOT_eglDestroyContext];
    EGLBoolean ok = fn(dpy, ctx);
    if (ok) {
        glue_forget_promoted_handle(dpy, ctx, 1);
    }
    return ok;
}

EGLAPI EGLBoolean EGLAPIENTRY eglQueryContext(EGLDisplay dpy, EGLContext ctx,
                                              EGLint attribute, EGLint *value)
{
    fn_queryContext_t fn = (fn_queryContext_t)g_mali_slots[GLUE_SLOT_eglQueryContext];
    EGLBoolean ok = fn(dpy, ctx, attribute, value);
    if (ok && attribute == EGL_CONFIG_ID && value != NULL) {
        EGLint orig_id = 0;
        if (glue_lookup_promoted_config_id(dpy, ctx, 1, &orig_id)) {
            *value = orig_id;
        }
    }
    return ok;
}

EGLAPI EGLSurface EGLAPIENTRY eglCreatePbufferSurface(EGLDisplay dpy, EGLConfig config,
                                                      const EGLint *attrib_list)
{
    fn_createPbufferSurface_t fn =
            (fn_createPbufferSurface_t)g_mali_slots[GLUE_SLOT_eglCreatePbufferSurface];
    EGLConfig use_cfg = glue_promote_config(dpy, config);
    EGLSurface surf = fn(dpy, use_cfg, attrib_list);
    if (surf != EGL_NO_SURFACE) {
        if (use_cfg != config) {
            glue_record_promoted_config_id(dpy, surf, 0, config, use_cfg);
        } else {
            glue_forget_promoted_handle(dpy, surf, 0);
        }
    }
    return surf;
}

EGLAPI EGLBoolean EGLAPIENTRY eglQuerySurface(EGLDisplay dpy, EGLSurface surface,
                                              EGLint attribute, EGLint *value)
{
    fn_querySurface_t fn = (fn_querySurface_t)g_mali_slots[GLUE_SLOT_eglQuerySurface];
    EGLBoolean ok = fn(dpy, surface, attribute, value);
    if (ok && attribute == EGL_CONFIG_ID && value != NULL) {
        EGLint orig_id = 0;
        if (glue_lookup_promoted_config_id(dpy, surface, 0, &orig_id)) {
            *value = orig_id;
        }
    }
    return ok;
}

// ---------------------------------------------------------------------------
// eglQueryString -- pass-through (see the file header for why).
// ---------------------------------------------------------------------------
EGLAPI const char *EGLAPIENTRY eglQueryString(EGLDisplay dpy, EGLint name)
{
    return ((fn_queryString_t)g_mali_slots[GLUE_SLOT_eglQueryString])(dpy, name);
}

// ---------------------------------------------------------------------------
// eglGetProcAddress
//
// Two jobs beyond forwarding:
//
//  (a) hand out the SYNTHESISED entries.  The blob cannot know about them --
//      asking it for "eglGetPlatformDisplayEXT" returns null, which is exactly
//      the "advertised but absent" trap that pass-through eglQueryString would
//      otherwise create.
//
//  (b) protect the entries that carry semantics.  If a caller asks the driver
//      for "eglCreateWindowSurface" by name and we forwarded, it would get the
//      blob's raw entry and bypass the ANativeWindow -> OHNativeWindow
//      translation in glue_window.c -- a silent wrong-handle crash.  Every
//      hand-written entry is therefore answered with OUR address.
//
// Everything else forwards to the blob's own eglGetProcAddress, which is the
// only thing that knows its extension entry points.
// ---------------------------------------------------------------------------
struct glue_named_entry {
    const char *name;
    __eglMustCastToProperFunctionPointerType fn;
};

static const struct glue_named_entry k_glue_entries[] = {
    // hand-written, semantics-carrying (must never be answered by the blob)
    { "eglGetDisplay",                    (__eglMustCastToProperFunctionPointerType)eglGetDisplay },
    { "eglQueryString",                   (__eglMustCastToProperFunctionPointerType)eglQueryString },
    { "eglGetProcAddress",                (__eglMustCastToProperFunctionPointerType)eglGetProcAddress },
    { "eglChooseConfig",                  (__eglMustCastToProperFunctionPointerType)eglChooseConfig },
    { "eglGetConfigs",                    (__eglMustCastToProperFunctionPointerType)eglGetConfigs },
    { "eglCreateContext",                 (__eglMustCastToProperFunctionPointerType)eglCreateContext },
    { "eglDestroyContext",                (__eglMustCastToProperFunctionPointerType)eglDestroyContext },
    { "eglQueryContext",                  (__eglMustCastToProperFunctionPointerType)eglQueryContext },
    { "eglCreateWindowSurface",           (__eglMustCastToProperFunctionPointerType)eglCreateWindowSurface },
    { "eglCreatePbufferSurface",          (__eglMustCastToProperFunctionPointerType)eglCreatePbufferSurface },
    { "eglQuerySurface",                  (__eglMustCastToProperFunctionPointerType)eglQuerySurface },
    { "eglDestroySurface",                (__eglMustCastToProperFunctionPointerType)eglDestroySurface },
    { "eglCreateImageKHR",                (__eglMustCastToProperFunctionPointerType)eglCreateImageKHR },
#ifdef GLUE_SLOT_eglCreateImage
    { "eglCreateImage",                   (__eglMustCastToProperFunctionPointerType)eglCreateImage },
#endif
    { "eglGetError",                      (__eglMustCastToProperFunctionPointerType)eglGetError },
    // synthesised: not exported by the blob at all
    { "eglGetPlatformDisplay",            (__eglMustCastToProperFunctionPointerType)eglGetPlatformDisplay },
    { "eglGetPlatformDisplayEXT",         (__eglMustCastToProperFunctionPointerType)eglGetPlatformDisplayEXT },
    { "eglCreatePlatformWindowSurfaceEXT",(__eglMustCastToProperFunctionPointerType)eglCreatePlatformWindowSurfaceEXT },
    { "eglCreatePlatformPixmapSurfaceEXT",(__eglMustCastToProperFunctionPointerType)eglCreatePlatformPixmapSurfaceEXT },
};

EGLAPI __eglMustCastToProperFunctionPointerType EGLAPIENTRY eglGetProcAddress(const char *procname)
{
    size_t i;

    if (procname == NULL) {
        return NULL;
    }
    for (i = 0; i < sizeof(k_glue_entries) / sizeof(k_glue_entries[0]); i++) {
        if (strcmp(procname, k_glue_entries[i].name) == 0) {
            return k_glue_entries[i].fn;
        }
    }
    return ((fn_getProcAddress_t)g_mali_slots[GLUE_SLOT_eglGetProcAddress])(procname);
}
