/*
 * oh_hilog_transport.cpp — impersonating-liblog transport (direction 2 / Bionic)
 *
 * Compiled INTO the real AOSP liblog.so (added to liblog_target_sources by
 * aosp_patches/system/logging/liblog/Android.bp.patch; the file itself is
 * COPY'd next to the AOSP sources by apply_bionic_runtime_patches).  Every
 * text log of the Bionic world is delivered to the OpenHarmony hilogd daemon
 * instead of the (absent) Android logd, making liblog.so the single log gate
 * of that world (app_fwk_bionic_design_v2.html §3.2.2 日志总闸;
 * aosp_lib_adapter_design_v2.html R3 delivers it at stage 3 instead of stage 5).
 *
 * TWO entries reach the one write end below, because liblog has two doors:
 *   1. The dispatcher door.  A load-time constructor calls
 *      __android_log_set_logger(OhHilogLogger), so everything funnelling
 *      through logger_write.cpp::__android_log_write_log_message — ALOG*
 *      macros, Java Log.* via android_util_Log, libbase LOG() on its
 *      pre-API-30 fallback — lands here.
 *   2. __oh_hilog_write_log_message(), called by the patched
 *      logger_write.cpp::__android_log_logd_logger (see
 *      logger_write.cpp.patch).  That function is NOT routed through the
 *      dispatcher, so __android_log_set_logger cannot cover it — yet it is
 *      exactly what libbase invokes directly (system/libbase/logging.cpp
 *      LogdLogChunk) and therefore what ART's own logger ends up calling
 *      (art/libartbase/base/logging.cc LogdLoggerLocked wraps
 *      android::base::LogdLogger; art/runtime/runtime.cc installs it via
 *      InitLogging(nullptr, Abort)).  Without entry 2 every ART
 *      LOG()/CHECK()/LOG(FATAL) message is dropped silently on OH, which is
 *      why an ART abort used to leave no message at all.
 * Both entries share the single socket client in this file: there is exactly
 * one hilogd write end and one copy of the protocol in this library.
 *
 * The write end speaks the hilogd input-socket protocol directly with raw
 * syscalls — an OH musl library can NOT be linked from Bionic code, so the
 * socket client is ported, not linked.  Protocol source of truth (OH
 * weekly_20260302 tree, verified 2026-08-05):
 *   base/hiviewdfx/hilog/frameworks/libhilog/include/hilog_base.h
 *     - SOCKET_FILE_DIR "/dev/unix/socket/"  INPUT_SOCKET_NAME "hilogInput"
 *     - packed HilogMsg{len, u16 bits{version:3,type:4,level:3,tagLen:6},
 *       tv_sec, tv_nsec, mono_sec, pid, tid, domain, tag[]}
 *   .../socket/hilog_input_socket_client.cpp
 *     - writev [header][tag incl '\0'][content incl '\0'], reconnect-once on
 *       failure; SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC
 *   .../hilog_printf.cpp  (header field fill: version 0, both clocks)
 *
 * Failure policy: every error path drops the message silently.  liblog must
 * never crash or block its caller; there is no stderr to complain to
 * (init cfg console:0), and hilogd being briefly absent is a normal boot
 * window.  Event logs (__android_log_bwrite family) are NOT bridged: they
 * keep the logd writer, whose /dev/socket/logdw open fails silently on OH.
 *
 * Fork note: the connected DGRAM fd is inherited by zygote children; datagrams
 * are atomic and pid/tid are stamped per message, so no reinit hook is needed.
 */

#include <stdlib.h>
#include <android/log.h>

#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#include <dlfcn.h>

// OH param/sys_param.h, COPY'd next to this file by apply_aosp_native_patches.sh;
// only the static inline CachedParameterGetChanged half is used directly,
// CachedParameterCreate is dlsym'd (liblog must not DT_NEED begetutil).
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wunused-parameter"
#include "oh_sys_param.h"
#pragma clang diagnostic pop

// Diagnostic switch: inside the zygote's pre-fork quiet window, still send
// ERROR+ lines over a one-shot socket so an fd-audit abort leaves a trace.
// 1 = on, 0 = compiled out.  Override with -DOH_HILOG_QUIET_WINDOW_DIAG=0.
// Diagnostics stay in the source after use; turn them off here, never delete.
#ifndef OH_HILOG_QUIET_WINDOW_DIAG
#define OH_HILOG_QUIET_WINDOW_DIAG 1
#endif

namespace {

// ---- hilog protocol (ported from hilog_base.h, layout must match bit-exact) --

constexpr const char* kHilogSocketPath = "/dev/unix/socket/hilogInput";
constexpr size_t kMaxLogLen = 4096;  // MAX_LOG_LEN, includes '\0'
constexpr size_t kMaxTagLen = 32;    // MAX_TAG_LEN, includes '\0'

// LogType LOG_CORE / OS-range domain: this transport carries framework/ART
// logs, which are system logs by OH convention (domain 0xD000000-0xD0FFFFF).
// 0xD000F00 matches the domain the adapter already uses for AndroidRuntime
// probes (framework/android-runtime/src/AndroidRuntime.cpp).
constexpr uint32_t kLogTypeCore = 3;

// ---- adapter log switch, transport half (debug_bridge_design_v2.html 3.6) --
//
// Every line through this transport belongs to one of three switch items,
// chosen by its Android tag; the item selects the hilog domain written into
// the header (so "hilog -x -D 0x<domain>" filters by item) and the threshold
// the line must reach (so "hilog -b <level> -T <typeTag>" controls it):
//
//   tag "OH*"                                    -> 0xD000F00  -T Adapter_Java  default W
//   tag zygote-x / OhNativeSM / Zygote / OhHilogFd / OhZygote
//                                                -> 0xD000F05  -T Zygote        default I
//   tag OH_Probe (log/oh_probe.h OH_PROBE lines)   -> 0xD000F06  -T Adapter_Probe default X (off)
//   anything else (hwui, ART, libc, DEBUG, app)  -> 0xD000F04  -T AOSP          default I
//
// Threshold resolution mirrors oh_adapter_log_gate.cpp exactly (the two must
// be kept in step; liblog cannot link the bridge): real tag level > type tag
// level > domain level, each with its persist.sys. variant, then the stricter
// of the global level and the item default.  Values come from OH's hilog
// level parameters through CachedParameterCreate / CachedParameterGetChanged
// (one atomic read of the parameter area per line).  CachedParameterCreate is
// dlsym'd from liboh_kit_begetutil.so on first use; the inline half lives in
// oh_sys_param.h, OH's param/sys_param.h COPY'd next to this file.
//
// Zygote: nothing is created in the zygote itself -- the begetutil path makes
// OH's hilog client open an unnamed socket that the zygote fork audit rejects
// (report PI-61).  The zygote is the process whose parent is init (ppid 1)
// AND whose cmdline is "zygote"; a forked child has ppid == zygote, so it is
// recognised on its very first line, before setArgV0 renames it, and creates
// its handles right there (a cmdline-only test left the child on the defaults
// for up to 2 s, measured 2026-09-14).  The zygote and the first 25 s of
// uptime run on the compile-time defaults above.
constexpr uint32_t kDomainAdapterJava = 0xD000F00u;
constexpr uint32_t kDomainAosp = 0xD000F04u;
constexpr uint32_t kDomainZygote = 0xD000F05u;
constexpr uint32_t kDomainProbe = 0xD000F06u;
constexpr int kSwitchItemCount = 4;
constexpr int kLevelInfo = 4;
constexpr int kLevelWarn = 5;
constexpr int kLevelOff = 8;
constexpr time_t kSwitchWarmupSeconds = 25;
constexpr time_t kSwitchRetrySeconds = 1;
constexpr int kRealTagSlots = 96;

typedef CachedHandle (*CachedParameterCreateFn)(const char* name, const char* defValue);

struct SwitchKeyPair {
    CachedHandle live;
    CachedHandle persist;
};

struct SwitchItem {
    uint32_t domain;
    const char* typeTag;
    int defaultLevel;
    SwitchKeyPair type;
    SwitchKeyPair dom;
};

struct RealTagSlot {
    char tag[kMaxTagLen];
    SwitchKeyPair keys;
};

pthread_mutex_t g_switch_lock = PTHREAD_MUTEX_INITIALIZER;
atomic_bool g_switch_ready = false;
time_t g_switch_next_try = 0;                       // guarded by g_switch_lock
CachedParameterCreateFn g_switch_create = nullptr;  // guarded by g_switch_lock
SwitchItem g_switch_items[kSwitchItemCount] = {
    {kDomainAdapterJava, "Adapter_Java", kLevelWarn, {nullptr, nullptr}, {nullptr, nullptr}},
    {kDomainAosp,        "AOSP",         kLevelInfo, {nullptr, nullptr}, {nullptr, nullptr}},
    {kDomainZygote,      "Zygote",       kLevelInfo, {nullptr, nullptr}, {nullptr, nullptr}},
    {kDomainProbe,       "Adapter_Probe", kLevelOff, {nullptr, nullptr}, {nullptr, nullptr}},
};
SwitchKeyPair g_switch_global = {nullptr, nullptr};
SwitchKeyPair g_switch_probe_tag = {nullptr, nullptr};   // real tag "OH_Probe", read lock-free
RealTagSlot g_real_tags[kRealTagSlots];             // guarded by g_switch_lock
int g_real_tag_count = 0;                           // guarded by g_switch_lock

uint32_t ClassifyDomain(const char* tag) {
    if (strcmp(tag, "OH_Probe") == 0) {
        return kDomainProbe;
    }
    if (tag[0] == 'O' && tag[1] == 'H') {
        return kDomainAdapterJava;
    }
    if (strcmp(tag, "zygote-x") == 0 || strcmp(tag, "OhNativeSM") == 0 ||
        strcmp(tag, "Zygote") == 0 || strcmp(tag, "OhHilogFd") == 0 ||
        strcmp(tag, "OhZygote") == 0) {
        return kDomainZygote;
    }
    return kDomainAosp;
}

SwitchItem* ItemFor(uint32_t domain) {
    for (int i = 0; i < kSwitchItemCount; i++) {
        if (g_switch_items[i].domain == domain) {
            return &g_switch_items[i];
        }
    }
    return &g_switch_items[1];  // unreachable: ClassifyDomain only yields the three
}

#if !defined(OH_HILOG_STATIC_RUNTIME)
// Explicit zygote marker, set by oh_log_mark_zygote() at the very start of
// OhZygoteBootstrap() and cleared in AfterForkChild().  The cmdline test below
// alone is not enough: AOSP 17 app_main calls OhZygoteBootstrap() BEFORE
// setArgv0("zygote"), so the bootstrap's first log lines see the cmdline
// "/system/bin/zygote", the test answers "not the zygote", begetutil gets
// dlopen'd and OH's hilog client leaves an unnamed socket in the zygote that the
// fork-time fd audit rejects (2026-11-10, every spawn aborted).
atomic_bool g_is_zygote = false;
#endif

bool SwitchIsZygote() {
#if !defined(OH_HILOG_STATIC_RUNTIME)
    if (atomic_load(&g_is_zygote)) {
        return true;
    }
#endif
    if (getppid() != 1) {
        return false;  // forked from the zygote (or anything else): not it
    }
    char cmdline[64] = {0};
    int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        return true;
    }
    ssize_t n = read(fd, cmdline, sizeof(cmdline) - 1);
    close(fd);
    if (n <= 0) {
        return true;
    }
    cmdline[n] = '\0';
    return strcmp(cmdline, "zygote") == 0;
}

int LetterToLevel(const char* v) {
    if (v == nullptr || v[0] == '\0') {
        return 0;
    }
    switch (v[0]) {
        case 'D': case 'd': return 3;
        case 'I': case 'i': return 4;
        case 'W': case 'w': return 5;
        case 'E': case 'e': return 6;
        case 'F': case 'f': return 7;
        case 'X': case 'x': return kLevelOff;
        default: return 0;
    }
}

int ReadPair(const SwitchKeyPair& p) {
    int changed = 0;
    if (p.live != nullptr) {
        int lv = LetterToLevel(CachedParameterGetChanged(p.live, &changed));
        if (lv != 0) {
            return lv;
        }
    }
    if (p.persist != nullptr) {
        int lv = LetterToLevel(CachedParameterGetChanged(p.persist, &changed));
        if (lv != 0) {
            return lv;
        }
    }
    return 0;
}

SwitchKeyPair MakePair(const char* livePrefix, const char* persistPrefix, const char* suffix) {
    SwitchKeyPair p = {nullptr, nullptr};
    char key[128];
    snprintf(key, sizeof(key), "%s%s", livePrefix, suffix);
    p.live = g_switch_create(key, "");
    snprintf(key, sizeof(key), "%s%s", persistPrefix, suffix);
    p.persist = g_switch_create(key, "");
    return p;
}

bool SwitchEnsureReady() {
    if (atomic_load(&g_switch_ready)) {
        return true;
    }
    struct timespec ts = {};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    if (ts.tv_sec < kSwitchWarmupSeconds) {
        return false;
    }
    pthread_mutex_lock(&g_switch_lock);
    if (atomic_load(&g_switch_ready)) {
        pthread_mutex_unlock(&g_switch_lock);
        return true;
    }
    // Zygote test first and unthrottled: the throttle only covers a failed
    // dlopen / create below, and a child must not inherit a wait from its
    // parent's last attempt.
    if (SwitchIsZygote()) {
        pthread_mutex_unlock(&g_switch_lock);
        return false;
    }
    if (ts.tv_sec < g_switch_next_try) {
        pthread_mutex_unlock(&g_switch_lock);
        return false;
    }
    g_switch_next_try = ts.tv_sec + kSwitchRetrySeconds;
    if (g_switch_create == nullptr) {
#if defined(OH_HILOG_STATIC_RUNTIME)
        // The runtime-apex static variant is linked into the dynamic linker
        // itself, before libdl or any oh-kit library can be loaded. Keep the
        // socket transport and built-in thresholds; dynamic liblog retains
        // the parameter-backed switches below.
        pthread_mutex_unlock(&g_switch_lock);
        return false;
#else
        void* lib = dlopen("liboh_kit_begetutil.so", RTLD_NOW | RTLD_LOCAL);
        if (lib != nullptr) {
            g_switch_create = reinterpret_cast<CachedParameterCreateFn>(dlsym(lib, "CachedParameterCreate"));
        }
        if (g_switch_create == nullptr) {
            pthread_mutex_unlock(&g_switch_lock);
            return false;  // retried once per second; defaults apply meanwhile
        }
#endif
    }
    bool ok = true;
    for (int i = 0; i < kSwitchItemCount; i++) {
        char hex[16];
        snprintf(hex, sizeof(hex), "%x", g_switch_items[i].domain);
        g_switch_items[i].type = MakePair("hilog.loggable.tag.", "persist.sys.hilog.loggable.tag.",
                                          g_switch_items[i].typeTag);
        g_switch_items[i].dom = MakePair("hilog.loggable.domain.", "persist.sys.hilog.loggable.domain.", hex);
        ok = ok && g_switch_items[i].type.live != nullptr && g_switch_items[i].dom.live != nullptr;
    }
    g_switch_global = MakePair("hilog.loggable.global", "persist.sys.hilog.loggable.global", "");
    ok = ok && g_switch_global.live != nullptr;
    g_switch_probe_tag = MakePair("hilog.loggable.tag.", "persist.sys.hilog.loggable.tag.", "OH_Probe");
    if (ok) {
        atomic_store(&g_switch_ready, true);
    }
    pthread_mutex_unlock(&g_switch_lock);
    return ok;
}

int RealTagLevel(const char* tag) {
    pthread_mutex_lock(&g_switch_lock);
    int idx = -1;
    for (int i = 0; i < g_real_tag_count; i++) {
        if (strcmp(g_real_tags[i].tag, tag) == 0) {
            idx = i;
            break;
        }
    }
    if (idx < 0 && g_real_tag_count < kRealTagSlots) {
        idx = g_real_tag_count++;
        strncpy(g_real_tags[idx].tag, tag, kMaxTagLen - 1);
        g_real_tags[idx].tag[kMaxTagLen - 1] = '\0';
        g_real_tags[idx].keys = MakePair("hilog.loggable.tag.", "persist.sys.hilog.loggable.tag.", tag);
    }
    SwitchKeyPair keys = (idx >= 0) ? g_real_tags[idx].keys : SwitchKeyPair{nullptr, nullptr};
    pthread_mutex_unlock(&g_switch_lock);
    return ReadPair(keys);
}

// The threshold a line with (domain, tag) must reach to be written.
int SwitchThreshold(uint32_t domain, const char* tag) {
    SwitchItem* item = ItemFor(domain);
    if (!SwitchEnsureReady()) {
        return item->defaultLevel;
    }
    int lv = RealTagLevel(tag);
    if (lv != 0) {
        return lv;
    }
    lv = ReadPair(item->type);
    if (lv != 0) {
        return lv;
    }
    lv = ReadPair(item->dom);
    if (lv != 0) {
        return lv;
    }
    lv = ReadPair(g_switch_global);
    return (lv > item->defaultLevel) ? lv : item->defaultLevel;
}

// Same resolution for the Adapter_Probe item, without the real-tag table walk:
// called from OH_PROBE on per-frame paths, so it is one atomic read per key.
int ProbeThreshold() {
    SwitchItem* item = ItemFor(kDomainProbe);
    if (!SwitchEnsureReady()) {
        return item->defaultLevel;
    }
    int lv = ReadPair(g_switch_probe_tag);
    if (lv != 0) {
        return lv;
    }
    lv = ReadPair(item->type);
    if (lv != 0) {
        return lv;
    }
    lv = ReadPair(item->dom);
    if (lv != 0) {
        return lv;
    }
    lv = ReadPair(g_switch_global);
    return (lv > item->defaultLevel) ? lv : item->defaultLevel;
}

struct __attribute__((__packed__)) HilogMsg {
    uint16_t len;
    uint16_t version : 3;
    uint16_t type : 4;
    uint16_t level : 3;
    uint16_t tagLen : 6;  // includes '\0'
    uint32_t tv_sec;
    uint32_t tv_nsec;
    uint32_t mono_sec;
    uint32_t pid;
    uint32_t tid;
    uint32_t domain;
    // char tag[] + char content[] follow in the datagram via iovec
};

// Android priority -> hilog LogLevel (DEBUG 3 INFO 4 WARN 5 ERROR 6 FATAL 7).
// VERBOSE maps to DEBUG: OH has no VERBOSE level.
uint32_t ToHilogLevel(int32_t prio) {
    switch (prio) {
        case ANDROID_LOG_VERBOSE:
        case ANDROID_LOG_DEBUG:
            return 3;
        case ANDROID_LOG_INFO:
            return 4;
        case ANDROID_LOG_WARN:
            return 5;
        case ANDROID_LOG_ERROR:
            return 6;
        case ANDROID_LOG_FATAL:
            return 7;
        default:
            return 4;
    }
}

// ---- socket management (ported from DgramSocketClient/SocketClient) ---------

atomic_int g_hilog_fd = -1;

// Set while the process is between __android_log_close() and the fork that
// follows it.  AOSP closes every logging fd before ForkCommon enumerates
// /proc/self/fd (com_android_internal_os_Zygote.cpp:2276) so that no log
// socket is present when the descriptor table is built and validated; a fd
// re-created inside that window would either fail validation (hilogInput is
// not on AOSP's socket allowlist) or, worse, be inherited by the child.
// While quiet, writes are dropped rather than re-opening the socket.
atomic_bool g_hilog_quiet = false;

// Set once this process has come out of a fork as the child.  It is the only
// reliable way to tell "I am a spawned app" from "I am the zygote": the zygote's
// environment (OHOS_SOCKET_Zygote et al) is inherited across fork, so an env
// probe answers true in both -- measured 2026-08-07, the app process still
// latched the quiet flag with such a probe in place.  A child never enumerates
// its own descriptor table, so nothing it does afterwards needs suppression.
atomic_bool g_forked_child = false;

int ConnectFd(int fd) {
    sockaddr_un addr = {};
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, kHilogSocketPath, sizeof(addr.sun_path) - 1);
    return TEMP_FAILURE_RETRY(connect(fd, reinterpret_cast<sockaddr*>(&addr),
                                      sizeof(addr)));
}

int ConnectHilogSocket() {
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (fd < 0) {
        return -1;
    }
    if (ConnectFd(fd) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

int GetHilogFd() {
    // Quiet-window suppression: while g_hilog_quiet is set (zygote fork fd-table
    // window) no socket may be (re)built — an unnamed socket fd created here
    // would fail the fork fd audit in fd_utils.cpp.  The [DIAG 2026-08-06]
    // "false &&" short-circuit was rolled back 2026-08-07 (G3 done).
    if (atomic_load(&g_hilog_quiet)) {
        return -1;
    }
    int fd = atomic_load(&g_hilog_fd);
    if (fd >= 0) {
        return fd;
    }
    fd = ConnectHilogSocket();
    if (fd < 0) {
        return -1;
    }
    int expected = -1;
    if (!atomic_compare_exchange_strong(&g_hilog_fd, &expected, fd)) {
        close(fd);          // lost the race; use the winner's fd
        return expected;
    }
    return fd;
}

// ---- the single hilogd write end (shared by both entries, see file header) --

void OhHilogLogger(const struct __android_log_message* msg);

void MarkQuietWindow(const char* text) {
    struct __android_log_message m = {};
    m.struct_size = sizeof(m);
    m.buffer_id = LOG_ID_MAIN;
    m.priority = ANDROID_LOG_INFO;
    m.tag = "OhHilogFd";
    m.file = nullptr;
    m.line = 0;
    m.message = text;
    OhHilogLogger(&m);
}

void OhHilogLogger(const struct __android_log_message* msg) {
    if (msg == nullptr || msg->message == nullptr) {
        return;
    }

    char tag[kMaxTagLen];
    const char* in_tag = (msg->tag != nullptr) ? msg->tag : "unknown";
    strncpy(tag, in_tag, sizeof(tag) - 1);
    tag[sizeof(tag) - 1] = '\0';
    uint16_t tag_len = static_cast<uint16_t>(strlen(tag) + 1);

    // Switch item by tag; drop below the item threshold before formatting
    // anything (design 3.6: real tag > type tag > domain > global/default).
    const uint32_t domain = ClassifyDomain(tag);
    const uint32_t level = ToHilogLevel(msg->priority);
    if (static_cast<int>(level) < SwitchThreshold(domain, tag)) {
        return;
    }

    size_t content_len = strlen(msg->message) + 1;  // include '\0'
    if (content_len > kMaxLogLen) {
        content_len = kMaxLogLen;
    }

    HilogMsg header = {};
    header.version = 0;
    header.type = kLogTypeCore;
    header.level = level;
    header.tagLen = tag_len;
    struct timespec ts = {};
    clock_gettime(CLOCK_REALTIME, &ts);
    header.tv_sec = static_cast<uint32_t>(ts.tv_sec);
    header.tv_nsec = static_cast<uint32_t>(ts.tv_nsec);
    struct timespec ts_mono = {};
    clock_gettime(CLOCK_MONOTONIC, &ts_mono);
    header.mono_sec = static_cast<uint32_t>(ts_mono.tv_sec);
    header.pid = static_cast<uint32_t>(getpid());
    header.tid = static_cast<uint32_t>(gettid());
    header.domain = domain;
    header.len = static_cast<uint16_t>(sizeof(HilogMsg) + tag_len + content_len);

    // The datagram must end with '\0' even when the message was truncated:
    // hilogd's CONTENT_PTR/CONTENT_LEN treat the tail as a C string.
    char bounded[kMaxLogLen];
    const char* content = msg->message;
    if (content_len == kMaxLogLen) {
        memcpy(bounded, msg->message, kMaxLogLen - 1);
        bounded[kMaxLogLen - 1] = '\0';
        content = bounded;
    }

    iovec vec[3];
    vec[0].iov_base = &header;
    vec[0].iov_len = sizeof(HilogMsg);
    vec[1].iov_base = tag;
    vec[1].iov_len = tag_len;
    vec[2].iov_base = const_cast<char*>(content);
    vec[2].iov_len = content_len;

    int fd = GetHilogFd();
    if (fd < 0) {
#if !defined(OH_HILOG_STATIC_RUNTIME) && OH_HILOG_QUIET_WINDOW_DIAG
        // Inside the zygote's pre-fork quiet window, ERROR and above still go out
        // over a one-shot socket closed right after the write.  ForkCommon's fd
        // audit works on a snapshot of /proc/self/fd taken before it starts, so a
        // descriptor opened and closed while it runs is neither audited nor
        // inherited.  Without this, an audit failure (fd_utils "Unsupported AF_UNIX
        // socket (fd=N)", the ZygoteFailure FatalError text) aborted the zygote
        // with no trace at all.
        if (atomic_load(&g_hilog_quiet) && level >= 6) {
            int once = ConnectHilogSocket();
            if (once >= 0) {
                TEMP_FAILURE_RETRY(writev(once, vec, 3));
                close(once);
            }
        }
#endif
        return;
    }
    if (TEMP_FAILURE_RETRY(writev(fd, vec, 3)) < 0) {
        // Mirror HilogInputSocketClient::WriteLogMessage:59-63 -- re-connect the
        // SAME fd and retry once.  Never close and re-create here: the fd number
        // must stay stable, see the note above ConnectFd.
        ConnectFd(fd);
        TEMP_FAILURE_RETRY(writev(fd, vec, 3));
    }
}

// ---- entry 1: the dispatcher door ------------------------------------------

// Re-arm logging in the parent once the fork is done.  The fd stays as
// __oh_hilog_close() left it (-1), so the next write lazily reconnects.
void AfterForkParent() {
    atomic_store(&g_hilog_quiet, false);
    MarkQuietWindow("quiet window closed (parent) -- logging resumed");
}

// The child must not keep the parent's connection.  SOCK_CLOEXEC only covers
// exec(), not fork(), so an inherited fd would have two writers on one
// datagram socket.  OH's own libhilog_base does exactly this
// (base/hilog_base.c:52-55 registers a child-side CloseSocket handler); the C++
// client has no atfork at all, which is why this transport carries its own.
void AfterForkChild() {
    int fd = atomic_exchange(&g_hilog_fd, -1);
    if (fd >= 0) {
        close(fd);
    }
    atomic_store(&g_forked_child, true);
#if !defined(OH_HILOG_STATIC_RUNTIME)
    atomic_store(&g_is_zygote, false);
#endif
    atomic_store(&g_hilog_quiet, false);
    MarkQuietWindow("quiet window closed (child) -- logging resumed");
}

__attribute__((constructor)) void InstallOhHilogLogger() {
    __android_log_set_logger(OhHilogLogger);
    pthread_atfork(nullptr, AfterForkParent, AfterForkChild);
}

}  // namespace

// T-7 Adapter_Probe switch, C ABI for every Bionic library (log/oh_probe.h):
// true while "hilog -b D -T Adapter_Probe" (or the real tag OH_Probe, or the
// domain 0xD000F06) is at DEBUG.  Off by default, off in the zygote, off
// during the first 25 s of uptime.  Exported through liblog.map.txt.
#if !defined(OH_HILOG_STATIC_RUNTIME)
// Zygote marker, C ABI (log/oh_probe.h), exported through liblog.map.txt.
// oh_log_mark_zygote(): called once by OhZygoteBootstrap() before its first log
// line.  oh_log_is_zygote(): 1 in the zygote, 0 everywhere else -- including
// every forked child (AfterForkChild clears the marker).  The atrace and
// adapter log gates ask this before creating parameter handles.
extern "C" __attribute__((visibility("default"))) void oh_log_mark_zygote(void) {
    atomic_store(&g_is_zygote, true);
}

extern "C" __attribute__((visibility("default"))) int oh_log_is_zygote(void) {
    return (atomic_load(&g_is_zygote) && !atomic_load(&g_forked_child)) ? 1 : 0;
}
#endif

extern "C" __attribute__((visibility("default"))) int oh_adapter_probe_on(void) {
    return ProbeThreshold() <= 3;   // LOG_DEBUG
}

// ---- entry 2: the non-dispatcher door (see file header) ---------------------
//
// Called by logger_write.cpp::__android_log_logd_logger, whose body is replaced
// by aosp_patches/system/logging/liblog/logger_write.cpp.patch.  This is the
// door libbase — and through it ART — walks in by; it bypasses
// __android_log_write_log_message, so the __android_log_set_logger() above
// cannot reach it.  It forwards into the very same socket client: no second
// write end, no second copy of the hilog protocol.
//
// Deliberately absent from liblog.map.txt: the version script applied to the
// target variant (system/logging/liblog/Android.bp) therefore binds this local,
// keeping it an intra-liblog.so detail that adds nothing to the public ABI.
extern "C" void __oh_hilog_write_log_message(
        const struct __android_log_message* msg) {
    OhHilogLogger(msg);
}

// ---- entry 3: the close door -----------------------------------------------
//
// Called by logger_write.cpp::__android_log_close alongside LogdClose() and
// PmsgClose(), which know nothing about hilog.  AOSP's contract for that
// function is "close any logging related FDs before we start evaluating the
// list of file descriptors" (com_android_internal_os_Zygote.cpp:2274-2276) --
// honouring it is what keeps the hilog socket out of the zygote's descriptor
// table.  The quiet flag holds until the fork completes (see the atfork
// handlers), so a log line emitted while the table is being built cannot
// resurrect the socket.
//
// Like entry 2, absent from liblog.map.txt on purpose: an intra-liblog.so
// detail, not public ABI.
// Going quiet is only correct in the process that is about to enumerate its
// descriptor table.  ForkCommon calls __android_log_close() precisely so that
// no logging fd shows up in that enumeration
// (com_android_internal_os_Zygote.cpp:2274-2276), and the pthread_atfork
// handlers below clear the flag once the fork lands.
//
// An app process reaches this same close along the zygote code path but never
// forks afterwards, so no atfork handler ever runs and the flag stays set for
// the life of the process.  Measured 2026-08-07: the app logged "quiet window
// opened" 3 ms after start and never logged a matching "closed" -- every AOSP
// liblog line (hwui ALOGE, skia, ART) was dropped from then on.  Only messages
// taking liblog's stderr fallback (__android_log_assert) stayed visible, which
// is why hwui's LOG_ALWAYS_FATAL text showed up while the ALOGE diagnostic
// that explained it did not.
//
// So: always drop the fd (the caller needs it gone either way), but only latch
// the quiet flag where a fd-table audit is actually coming.  Direction 1 had no
// such window at all and its AOSP logs were visible (retired build_patch_log
// appendix E), so suppression is a cost this transport introduced, not an
// inherent limit.
//
// The fd is left as close() set it (-1): the next write reconnects lazily,
// exactly as AfterForkParent relies on.
extern "C" void __oh_hilog_close() {
    // Emitted BEFORE going quiet, so the pair of markers brackets the blind
    // spot: seeing only this one means the process died inside the window.
    // getpid() == gettid() alone does not identify the zygote (an app's main
    // thread satisfies it too), so ask whether this process is the one that
    // spawns: the zygote holds the spawn socket fd handed over by init.
    // Not an env probe: those values are inherited, so they cannot separate the
    // zygote from its children (see g_forked_child).  The app process reaches
    // this close while still running the child-side tail of the zygote code,
    // after AfterForkChild has already run -- which is exactly the signal.
    const bool willFork = !atomic_load(&g_forked_child);
    if (willFork) {
        // Emitted BEFORE going quiet, so the pair of markers brackets the blind
        // spot: seeing only this one means the process died inside the window.
        MarkQuietWindow("quiet window opened -- logging suppressed until fork completes");
        atomic_store(&g_hilog_quiet, true);
    }
    int fd = atomic_exchange(&g_hilog_fd, -1);
    if (fd >= 0) {
        close(fd);
    }
}
