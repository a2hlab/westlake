/*
 * oh_adapter_log.h — the one native log macro set for adapter code
 * (direction 2 / Bionic).  Design: debug_bridge_design_v2.html section 3.6.
 *
 * Usage (per translation unit, before the include):
 *
 *     #define LOG_TAG "OH_SomeClient"            // required
 *     #define OH_ADAPTER_LOG_DOMAIN OH_ADAPTER_DOMAIN_IPC   // optional,
 *                                                  // default Adapter_Native
 *     #include "oh_adapter_log.h"
 *
 *     LOGI("fmt %{public}s", s);   LOGD / LOGW / LOGE likewise
 *
 * Every macro first asks the switch gate (oh_adapter_log_gate.cpp,
 * OhAdapterLogOn) and only then formats and writes through HiLogPrint, so a
 * line below the item's threshold costs one cached parameter read and no
 * formatting.  The item is selected by the domain:
 *   OH_ADAPTER_DOMAIN_NATIVE  -> hilog -b <level> -T Adapter_Native   (default W)
 *   OH_ADAPTER_DOMAIN_IPC     -> hilog -b <level> -T Adapter_IPC      (default W)
 * Format strings follow hilog rules: a value is printed only with
 * %{public}; a bare %s / %d comes out as <private> on this device.
 *
 * This header replaces the per-file "#define LOGI(...) ..." blocks that
 * used to point at three different back ends (__android_log_print,
 * HiLogPrint, HiLog::Info) with borrowed OH domain numbers; see report PI-63.
 */
#ifndef OH_ADAPTER_LOG_H
#define OH_ADAPTER_LOG_H

#include <stdbool.h>
#include <stdint.h>

/* Checked BEFORE hilog/log_c.h: that header defines LOG_TAG as NULL (and
 * LOG_DOMAIN as 0) when the TU has not, and hilogd drops NULL-tag lines, so a
 * guard placed after the include would never fire (see nar_free_guard.cpp). */
#ifndef LOG_TAG
#error "define LOG_TAG before including oh_adapter_log.h"
#endif

/* AOSP 17 NDK binder headers (android/binder_internal_logging.h) pull in Bionic
 * <syslog.h>, whose LOG_DEBUG / LOG_INFO macros would rewrite the identically
 * named LogLevel enumerators of OH hilog/log_c.h ("expected identifier").
 * AOSP headers included earlier have already been expanded, so dropping the two
 * syslog macros here only affects what follows; no adapter code calls syslog()
 * (grep, 2026-11-05).  media_resource_manager_adapter.cpp did the same locally. */
#ifdef LOG_DEBUG
#undef LOG_DEBUG
#endif
#ifdef LOG_INFO
#undef LOG_INFO
#endif

#include "hilog/log_c.h"

#include "oh_adapter_log_domains.h"

#ifndef OH_ADAPTER_LOG_DOMAIN
#define OH_ADAPTER_LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#endif

#ifdef __cplusplus
extern "C" {
#endif
/* oh_adapter_log_gate.cpp: level >= resolved threshold for (domain, tag). */
bool OhAdapterLogOn(uint32_t domain, int level, const char* tag);
#ifdef __cplusplus
}
#endif

#define OH_ADAPTER_LOG(level, fmt, ...)                                        \
    do {                                                                       \
        if (OhAdapterLogOn(OH_ADAPTER_LOG_DOMAIN, (level), LOG_TAG)) {         \
            HiLogPrint(LOG_CORE, (LogLevel)(level), OH_ADAPTER_LOG_DOMAIN,     \
                       LOG_TAG, fmt, ##__VA_ARGS__);                           \
        }                                                                      \
    } while (0)

#undef LOGD
#undef LOGI
#undef LOGW
#undef LOGE
#define LOGD(fmt, ...) OH_ADAPTER_LOG(LOG_DEBUG, fmt, ##__VA_ARGS__)
#define LOGI(fmt, ...) OH_ADAPTER_LOG(LOG_INFO, fmt, ##__VA_ARGS__)
#define LOGW(fmt, ...) OH_ADAPTER_LOG(LOG_WARN, fmt, ##__VA_ARGS__)
#define LOGE(fmt, ...) OH_ADAPTER_LOG(LOG_ERROR, fmt, ##__VA_ARGS__)

#endif /* OH_ADAPTER_LOG_H */
