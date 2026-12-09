// ============================================================================
// glue_diag.h -- the diagnostic channel of the Mali EGL glue.
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v2.html section 7.1
//         (the silent-abort precedent) + M3 diagnostics D1 / D2 / D4.
//
// WHY THIS EXISTS AT ALL, AND WHY IT DOES NOT USE THE OBVIOUS APIS
// The design records a precedent that governs everything here: when AOSP's EGL
// Loader fails to find a driver it calls async_safe_fatal, which writes STRAIGHT
// to /dev/socket/logdw.  That socket does not exist on OpenHarmony, so the
// message is thrown away and the process dies with NO OUTPUT WHATSOEVER.  The
// failure was only diagnosable after fd 1/2 were wired to hilog in the App
// process (framework/app-bridge/core/jni/oh_environment.cpp).
//
//   ==> HARD RULE for this whole bring-up path: no diagnostic may depend on
//       AOSP's async_safe_* or __android_log_* family.  Their transports are
//       dead on this device.
//
// So the channel here is HiLogPrint -- OH's own C logging entry point, reached
// through liboh_kit_hilog (already in the glue's dependency closure via
// liboh_kit_surface).  It is the same channel oh_anativewindow_bridge.cpp uses
// on this exact rendering path, under the same domain, so glue output
// interleaves with the window-bridge output in one hilog stream.
//
// DUAL CHANNEL FOR MARKERS (D4, positive control)
// glue_mark() writes to hilog AND to fd 2.  Project rule
// feedback_silence_needs_positive_control: "the probe printed nothing" proves
// nothing until the channel has been shown to make noise.  Two independent
// transports mean a missing marker is real evidence of a missing step rather
// than evidence of a dead pipe.  Ordinary glue_log() traffic stays on hilog
// alone so the fd-2 stream holds only the milestones.
// ============================================================================
#ifndef GLUE_DIAG_H
#define GLUE_DIAG_H

#include <stdarg.h>

#ifdef __cplusplus
extern "C" {
#endif

// hilog levels (OH LogLevel): DEBUG 3, INFO 4, WARN 5, ERROR 6, FATAL 7.
#define GLUE_LV_INFO  4
#define GLUE_LV_WARN  5
#define GLUE_LV_ERROR 6

// OH's C logging entry point.  Declared here rather than pulled from the OH
// hilog header because that header is C++-flavoured; this is a plain C variadic
// function whose signature is fixed by the OH ABI, and the same declaration is
// already used by framework/app-bridge/surface/jni/oh_anativewindow_bridge.cpp.
int HiLogPrint(int type, int level, unsigned int domain, const char *tag,
               const char *fmt, ...);

// 0xD000F01 is the Adapter_Native item of the T-7 log switch
// (debug_bridge_design_v2.html 3.6): "hilog -b I -T Adapter_Native" opens the
// whole native bring-up including this glue, "hilog -b I -T OH_MaliGlue" just
// the glue.  The gate itself (OhAdapterLogOn in liboh_adapter_bridge.so) is
// resolved with dlsym at first use -- the glue must not add a DT_NEEDED
// (compile_egl_glue.sh gate 2); until the bridge is loaded, or in a
// standalone binary, the item's compile-time default (WARN) applies.
#define GLUE_LOG_DOMAIN 0xD000F01u
#define GLUE_LOG_TAG    "OH_MaliGlue"

// hilog only.
void glue_log(int level, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
// hilog + fd 2. Use for step markers and anything a post-mortem must not miss.
void glue_mark(int level, const char *fmt, ...) __attribute__((format(printf, 2, 3)));

// ---------------------------------------------------------------------------
// D1: step progress + watchdog.
//
// The failure mode this is built for is the project's worst: a silent hang that
// ends in a kill a few seconds later, with no indication of which step was
// running.  Every bootstrap step announces itself BEFORE it starts and again
// after it finishes with its result, and a watchdog thread reports "still in
// step K" every few seconds without disturbing the step itself.
// ---------------------------------------------------------------------------
void glue_step_begin(int step, const char *what);
void glue_step_end(int step, const char *what, long rc);
// Stops the watchdog thread. Safe to call when it was never started.
void glue_wd_stop(void);

// ---------------------------------------------------------------------------
// D2: blob load base + PC attribution.
//
// The blob is a 40 MB binary with no source.  A crash inside it yields a bare
// PC and nothing else; with the load base and the export table that PC becomes
// "base + offset, just past <nearest exported symbol>", which is the difference
// between a usable bug report and a shrug.
// ---------------------------------------------------------------------------
void *glue_blob_base(void);
// Writes "<file>+0x<off> (<nearest symbol>+0x<delta>)" into buf. Always NUL
// terminates. Returns buf.
char *glue_attribute_pc(void *pc, char *buf, unsigned long buflen);

#ifdef __cplusplus
}
#endif

#endif  // GLUE_DIAG_H
