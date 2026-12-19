/*
 * oh_adapter_log_domains.h — single definition of the adapter log switch
 * table (direction 2 / Bionic).
 *
 * Design: doc/design/infra/debug_bridge_design_v2.html section 3.6.
 *
 * Every adapter log line belongs to exactly one of five switch items.  Each
 * item is identified two ways:
 *   - a TYPE TAG, used for CONTROL:  hdc shell "hilog -b <level> -T <typeTag>"
 *     writes hilog.loggable.tag.<typeTag>; the tag is virtual (no log line
 *     carries it), hilog does not require it to exist;
 *   - a DOMAIN, used for VIEWING:    hdc shell "hilog -x -D 0x<domain>"
 *     filters the lines, which still carry their real per-class tags.
 *
 * Threshold resolution (oh_adapter_log_gate.cpp OhAdapterLogThreshold):
 *   real tag level > type tag level > domain level > global level, each with
 *   its persist.sys. variant right behind it; when nothing is set the item's
 *   default below applies.  This inserts one layer (the type tag) into OH
 *   hilog's own order (tag > domain > global), so the native HiLogPrint check
 *   that runs afterwards never disagrees with the gate.
 *
 * Java: adapter.core.AdapterLog keeps mirror constants for the JAVA item; keep
 * the two in step when editing this table.
 */
#ifndef OH_ADAPTER_LOG_DOMAINS_H
#define OH_ADAPTER_LOG_DOMAINS_H

#include <stdint.h>

/* hilog LogLevel numbering (hilog/log_c.h): DEBUG 3, INFO 4, WARN 5, ERROR 6,
 * FATAL 7.  LOG_LEVEL_MAX (8) is what the hilog "X" setting maps to: every
 * level is below it, i.e. the item is off. */
#define OH_ADAPTER_LOG_LEVEL_DEBUG 3
#define OH_ADAPTER_LOG_LEVEL_INFO  4
#define OH_ADAPTER_LOG_LEVEL_WARN  5
#define OH_ADAPTER_LOG_LEVEL_ERROR 6
#define OH_ADAPTER_LOG_LEVEL_FATAL 7
#define OH_ADAPTER_LOG_LEVEL_OFF   8

/* Switch items.  Domain numbers stay inside the adapter's 0xD000F0x block. */
#define OH_ADAPTER_DOMAIN_JAVA    0xD000F00u  /* -T Adapter_Java   : AdapterLog + direct Log.*   default W */
#define OH_ADAPTER_DOMAIN_NATIVE  0xD000F01u  /* -T Adapter_Native : JNI LOGx / HiLogPrint      default W */
#define OH_ADAPTER_DOMAIN_IPC     0xD000F02u  /* -T Adapter_IPC    : OH_BR_IPC_* hilog half     default W */
#define OH_ADAPTER_DOMAIN_AOSP    0xD000F04u  /* -T AOSP           : AOSP ALOG via liblog       default I */
#define OH_ADAPTER_DOMAIN_ZYGOTE  0xD000F05u  /* -T Zygote         : zygote-x/OhNativeSM/Zygote/OhHilogFd  default I */
#define OH_ADAPTER_DOMAIN_PROBE   0xD000F06u  /* -T Adapter_Probe  : bring-up probes, OH_PROBE / probeLog  default X (off) */

#define OH_ADAPTER_TYPE_TAG_JAVA    "Adapter_Java"
#define OH_ADAPTER_TYPE_TAG_NATIVE  "Adapter_Native"
#define OH_ADAPTER_TYPE_TAG_IPC     "Adapter_IPC"
#define OH_ADAPTER_TYPE_TAG_AOSP    "AOSP"
#define OH_ADAPTER_TYPE_TAG_ZYGOTE  "Zygote"
#define OH_ADAPTER_TYPE_TAG_PROBE   "Adapter_Probe"

typedef struct {
    uint32_t domain;
    const char* typeTag;
    int defaultLevel;
} OhAdapterLogItem;

/* The table.  Order is not significant; lookups are by domain. */
#define OH_ADAPTER_LOG_ITEMS                                                   \
    {                                                                          \
        {OH_ADAPTER_DOMAIN_JAVA,   OH_ADAPTER_TYPE_TAG_JAVA,   OH_ADAPTER_LOG_LEVEL_WARN}, \
        {OH_ADAPTER_DOMAIN_NATIVE, OH_ADAPTER_TYPE_TAG_NATIVE, OH_ADAPTER_LOG_LEVEL_WARN}, \
        {OH_ADAPTER_DOMAIN_IPC,    OH_ADAPTER_TYPE_TAG_IPC,    OH_ADAPTER_LOG_LEVEL_WARN}, \
        {OH_ADAPTER_DOMAIN_AOSP,   OH_ADAPTER_TYPE_TAG_AOSP,   OH_ADAPTER_LOG_LEVEL_INFO}, \
        {OH_ADAPTER_DOMAIN_ZYGOTE, OH_ADAPTER_TYPE_TAG_ZYGOTE, OH_ADAPTER_LOG_LEVEL_INFO}, \
        {OH_ADAPTER_DOMAIN_PROBE,  OH_ADAPTER_TYPE_TAG_PROBE,  OH_ADAPTER_LOG_LEVEL_OFF},  \
    }
#define OH_ADAPTER_LOG_ITEM_COUNT 6

#endif /* OH_ADAPTER_LOG_DOMAINS_H */
