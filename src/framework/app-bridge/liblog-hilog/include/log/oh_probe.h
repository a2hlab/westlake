/*
 * log/oh_probe.h -- bring-up probes behind the T-7 Adapter_Probe switch.
 *
 * COPY'd into system/logging/liblog/include/log/ by apply_aosp_native_patches.sh,
 * so every Bionic library that links liblog (ART, hwui, libcutils, the
 * adapter bridge) can use it.  Design: debug_bridge_design_v2.html 3.6.
 *
 *     OH_PROBE("[RTPROBE] enter #%d tid=%d", entry, gettid());
 *
 * Off by default: nothing is formatted and nothing is written until
 * "hdc shell hilog -b D -T Adapter_Probe" (close again with -b X).  The line
 * then reaches hilogd as DEBUG, tag OH_Probe, domain 0xD000F06
 * ("hilog -x -D 0xd000f06" to view).  Cost while off: one call into liblog
 * and one atomic parameter read.  Always off inside the zygote and during
 * the first 25 s of uptime (oh_hilog_transport.cpp); ART's boot-image
 * checkpoints therefore stay silent unless the compile-time default changes.
 *
 * These replace the fprintf(stderr, ...) probes from the days when hwui's and
 * ART's liblog output did not reach hilogd; the liblog transport carries it now.
 *
 * Entry point: __android_log_write_log_message, NOT __android_log_print.
 * The head-line app's bytehook takes over __android_log_print /
 * __android_log_buf_write in every library of the process once it initialises
 * and no such line reaches hilog again at any level (measured 2026-09-20:
 * OhCodec / MediaCodec-JNI probes 0 lines), whereas liblog's structured entry
 * -- the one libbase LOG() and ART use -- keeps flowing.  Inside liblog both
 * end in the same transport (oh_hilog_transport.cpp: tag OH_Probe -> domain
 * 0xD000F06, Adapter_Probe threshold, zygote rule), so nothing else changes.
 */
#pragma once

#include <stdarg.h>
#include <stdio.h>

#include <android/log.h>
#include <sys/cdefs.h>

__BEGIN_DECLS
/* oh_hilog_transport.cpp (liblog): 1 while the Adapter_Probe item is at DEBUG. */
int oh_adapter_probe_on(void);
/* oh_hilog_transport.cpp (liblog): zygote marker.  mark is called once by
 * zygote-x's OhZygoteBootstrap(); is returns 1 only in the zygote itself, never
 * in a forked child.  Code that must not create OH clients (parameter handles,
 * hilog sockets) inside the zygote asks this instead of guessing from cmdline. */
void oh_log_mark_zygote(void);
int oh_log_is_zygote(void);
__END_DECLS

static inline void oh_probe_emit(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
static inline void oh_probe_emit(const char* fmt, ...) {
    char buf[1024];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    struct __android_log_message msg = {sizeof(struct __android_log_message), LOG_ID_MAIN,
                                        ANDROID_LOG_DEBUG, "OH_Probe", NULL, 0, buf};
    __android_log_write_log_message(&msg);
}

#if defined(__ANDROID__) || defined(__OHOS__)
/* On-device target (Android/bionic or OHOS/musl): the real probe.
 * oh_adapter_probe_on() is exported only by the on-device (patched) liblog. */
#define OH_PROBE(...)                              \
    do {                                           \
        if (oh_adapter_probe_on()) {               \
            oh_probe_emit(__VA_ARGS__);            \
        }                                          \
    } while (0)
#else
/* Host build (Linux/Darwin host toolchain: neither __ANDROID__ nor __OHOS__).
 * The stock host liblog does not export oh_adapter_probe_on, so a host build --
 * e.g. the host dex2oat tool's libart -- must not reference it; the probe is a
 * compile-time no-op.  The device branch above is textually unchanged, so every
 * on-device TU that includes this header yields the same preprocessed token
 * stream as before (CR-6).  (Only the preprocessed tokens are identical: a
 * header edit still changes the DWARF-5 source-file checksum Clang records, so
 * the debug sections of an unrelated recompile may differ.)
 *
 * The no-op must still name every argument, or probe-only locals at a call site
 * become unused and an -Wall -Werror host build (e.g. AOSP 14) fails.  sizeof is
 * an unevaluated context, so the arguments are odr-named but nothing runs and no
 * symbol (oh_adapter_probe_on, oh_probe_emit) is referenced. */
#define OH_PROBE(...)                   \
    do {                                \
        (void)sizeof((__VA_ARGS__, 0)); \
    } while (0)
#endif
