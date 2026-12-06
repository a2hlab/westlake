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
#define EGL_EGLEXT_PROTOTYPES

#include <EGL/egl.h>
#include <EGL/eglext.h>

#include <string.h>

#include "glue_slots.h"
#include "glue_diag.h"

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

// ---------------------------------------------------------------------------
// eglGetDisplay -- the one real display path.
//
// Typed rather than thunked because eglGetProcAddress (below) has to be able
// to hand out THIS address for the platform-display synthesis, and because it
// is the anchor the synthesised entries route to.
// ---------------------------------------------------------------------------
EGLAPI EGLDisplay EGLAPIENTRY eglGetDisplay(EGLNativeDisplayType display_id)
{
    EGLDisplay dpy = ((fn_getDisplay_t)g_mali_slots[GLUE_SLOT_eglGetDisplay])(display_id);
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
    return ((fn_getDisplay_t)g_mali_slots[GLUE_SLOT_eglGetDisplay])(
            (EGLNativeDisplayType)native_display);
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
    { "eglCreateWindowSurface",           (__eglMustCastToProperFunctionPointerType)eglCreateWindowSurface },
    { "eglDestroySurface",                (__eglMustCastToProperFunctionPointerType)eglDestroySurface },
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
