/*
 * HiLogPrint on top of the impersonating liblog (direction 2 / zygote-x G3).
 *
 * WHY THIS EXISTS
 * ---------------
 * The OH sources in this shim log through HiLogPrint (selinux_log.c ->
 * HILOG_ERROR -> HILOG_IMPL -> HiLogPrint, hilog/log_c.h:107,121,133).  The
 * obvious way to satisfy that is to link liboh_shim_hilog, and that is what
 * this shim did first -- but liboh_shim_hilog is a SECOND, independent hilogd
 * client with its own connected socket.
 *
 * A second write end is fatal here, not merely wasteful: the zygote closes all
 * log fds before building the fork fd table (__android_log_close, called from
 * ForkCommon), and the impersonating liblog's close hook only knows about its
 * own hilog fd.  The shim's socket therefore survived into the fd audit, which
 * rejects any unnamed socket (fd_utils.cpp GetSocketName), and every spawn died
 * with "Unable to stat 3 ... socket:[N]" (measured 2026-08-06).
 *
 * So the OH logging surface is served by the write end the process already has:
 * liblog.so is itself impersonated (its backend speaks the hilogd socket
 * protocol -- oh_interface_bionic_impl_design section 5.1), so forwarding to
 * __android_log_print puts these lines in hilog just the same, over one socket
 * instead of two.  This is the "两写端合流" item the design registered for
 * stage 5.3, arriving early because G3 needed it.
 *
 * Not a stub: the log really is delivered, with the level and tag preserved.
 */

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include <android/log.h>

/* Mirrors OH's LogType / LogLevel (hilog/log_c.h) without including it: this
 * file must not depend on the OH hilog headers it is replacing the client of. */
typedef enum {
    OH_LOG_TYPE_APP = 0,
    OH_LOG_TYPE_INIT = 1,
    OH_LOG_TYPE_CORE = 3,
    OH_LOG_TYPE_KMSG = 4,
} OhLogType;

typedef enum {
    OH_LOG_LEVEL_DEBUG = 3,
    OH_LOG_LEVEL_INFO = 4,
    OH_LOG_LEVEL_WARN = 5,
    OH_LOG_LEVEL_ERROR = 6,
    OH_LOG_LEVEL_FATAL = 7,
} OhLogLevel;

#define OH_LOG_BUF_LEN 1024

static int OhLevelToAndroid(int level) {
    switch (level) {
        case OH_LOG_LEVEL_DEBUG: return ANDROID_LOG_DEBUG;
        case OH_LOG_LEVEL_INFO:  return ANDROID_LOG_INFO;
        case OH_LOG_LEVEL_WARN:  return ANDROID_LOG_WARN;
        case OH_LOG_LEVEL_ERROR: return ANDROID_LOG_ERROR;
        case OH_LOG_LEVEL_FATAL: return ANDROID_LOG_FATAL;
        default:                 return ANDROID_LOG_INFO;
    }
}

/*
 * Strip hilog's privacy markers from a format string.
 *
 * OH writes "%{public}s" / "%{private}d" throughout its sources; hilog parses
 * those markers itself, but they are not printf syntax, so handing the string
 * to vsnprintf as-is loses the whole conversion -- the marker text is copied
 * literally and the argument is never consumed, which shifts every following
 * argument.  Rewriting "%{...}" back to "%" restores plain printf semantics.
 *
 * Returns fmt itself when there is nothing to rewrite or the result would not
 * fit, so the caller always has a usable string.
 */
static const char* OhStripPrivacyMarkers(const char* fmt, char* out, size_t out_len) {
    if (fmt == NULL || strchr(fmt, '{') == NULL) {
        return fmt;
    }
    size_t w = 0;
    for (const char* p = fmt; *p != '\0'; ++p) {
        if (p[0] == '%' && p[1] == '{') {
            const char* close = strchr(p + 2, '}');
            if (close != NULL) {
                if (w + 1 >= out_len) {
                    return fmt;
                }
                out[w++] = '%';
                p = close;  /* loop's ++p moves past '}' */
                continue;
            }
        }
        if (w + 1 >= out_len) {
            return fmt;
        }
        out[w++] = *p;
    }
    out[w] = '\0';
    return out;
}

/* Signature and return convention match OH's HiLogPrint: bytes written, or a
 * negative value on failure. */
int HiLogPrint(int type, int level, unsigned int domain, const char* tag,
               const char* fmt, ...) {
    (void)type;
    (void)domain;  /* hilog domain ids have no Android equivalent; the tag
                    * already identifies the source in the merged stream. */

    char fmt_buf[OH_LOG_BUF_LEN];
    const char* plain_fmt = OhStripPrivacyMarkers(fmt, fmt_buf, sizeof(fmt_buf));

    char buf[OH_LOG_BUF_LEN];
    va_list ap;
    va_start(ap, fmt);
    const int n = vsnprintf(buf, sizeof(buf), plain_fmt, ap);
    va_end(ap);
    if (n < 0) {
        return n;
    }

    __android_log_write(OhLevelToAndroid(level), (tag != NULL) ? tag : "OhShim", buf);
    return n;
}
