/*
 * oh_adapter_log_gate.cpp — threshold gate for the adapter log switch
 * (direction 2 / Bionic).  Design: debug_bridge_design_v2.html section 3.6.
 *
 * The switch is OpenHarmony's own hilog level parameter family; this gate
 * only adds one layer to hilog's resolution order so that a whole switch item
 * can be driven by one virtual "type tag":
 *
 *   hilog.loggable.tag.<realTag>            (then persist.sys.hilog.loggable.tag.<realTag>)
 *   hilog.loggable.tag.<typeTag>            (then persist variant)      <- the added layer
 *   hilog.loggable.domain.<hex>             (then persist variant)
 *   max(hilog.loggable.global (then persist variant), item default)
 *
 * The global level only tightens: OH ships persist.sys.hilog.loggable.global=I
 * and letting it win outright would lift every adapter item from its W
 * default back to I.  "hilog -b X" (global off) still silences everything.
 *
 * A value is a single letter D/I/W/E/F/X (case-insensitive; the long names
 * DEBUG/INFO/... start with the same letter), as written by
 * "hilog -b <level> -T <tag>" / "-D <domain>" / no scope.  X means off.
 *
 * Reading: one CachedParameterCreate handle per key, CachedParameterGetChanged
 * per query (one atomic read of the parameter area's commit id, the same
 * thing hitrace_meter does per trace call).  Handles for real tags are
 * created lazily and kept in a small table; adapter tags number a few dozen.
 *
 * Zygote: no handle is created in the zygote -- the process whose parent is
 * init (ppid 1) AND whose cmdline is "zygote" (the begetutil handle path makes
 * OH hilog write a socket the zygote fork audit rejects -- report PI-61).  The
 * zygote gets the compile-time defaults; a forked child has ppid == zygote and
 * reads parameters from its first call on.
 *
 * This file must never log: it sits underneath every adapter log macro.
 */
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <atomic>
#include <string>
#include <unordered_map>

#include "param/sys_param.h"

#include "oh_adapter_log_domains.h"
// liblog (oh_hilog_transport.cpp): the zygote marker set by zygote-x's
// OhZygoteBootstrap().  Weak, the way oh_environment.cpp takes
// oh_adapter_probe_on: an older liblog without it leaves the cmdline test alone.
extern "C" int oh_log_is_zygote(void) __attribute__((weak));

namespace {

constexpr time_t kRetrySeconds = 1;
constexpr const char kTagPrefix[] = "hilog.loggable.tag.";
constexpr const char kPersistTagPrefix[] = "persist.sys.hilog.loggable.tag.";
constexpr const char kDomainPrefix[] = "hilog.loggable.domain.";
constexpr const char kPersistDomainPrefix[] = "persist.sys.hilog.loggable.domain.";
constexpr const char kGlobalKey[] = "hilog.loggable.global";
constexpr const char kPersistGlobalKey[] = "persist.sys.hilog.loggable.global";

const OhAdapterLogItem kItems[OH_ADAPTER_LOG_ITEM_COUNT] = OH_ADAPTER_LOG_ITEMS;

// A pair of handles (runtime key, persist key) resolving to one level, or 0
// when neither is set.
struct KeyPair {
    CachedHandle live = nullptr;
    CachedHandle persist = nullptr;
};

struct ItemState {
    const OhAdapterLogItem* item = nullptr;
    KeyPair typeTag;
    KeyPair domain;
};

pthread_mutex_t gLock = PTHREAD_MUTEX_INITIALIZER;
std::atomic<bool> gReady{false};          // handles exist (set once, in the app)
time_t gNextTry = 0;                       // guarded by gLock
ItemState gItems[OH_ADAPTER_LOG_ITEM_COUNT];
KeyPair gGlobal;
std::unordered_map<std::string, KeyPair>* gRealTags = nullptr;  // guarded by gLock

time_t uptimeSeconds() {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return 0;
    }
    return ts.tv_sec;
}

bool isZygoteProcess() {
    // The marker is authoritative: AOSP 17 app_main runs the zygote's bootstrap
    // (and its first log lines) before setArgv0("zygote"), so the cmdline below
    // still reads "/system/bin/zygote" there and would answer "not the zygote".
    if (oh_log_is_zygote != nullptr && oh_log_is_zygote() != 0) {
        return true;
    }
    if (getppid() != 1) {
        return false;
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

// "D"/"I"/"W"/"E"/"F"/"X" or the long names -> level; unset/unknown -> 0.
int letterToLevel(const char* v) {
    if (v == nullptr || v[0] == '\0') {
        return 0;
    }
    switch (v[0]) {
        case 'D': case 'd': return OH_ADAPTER_LOG_LEVEL_DEBUG;
        case 'I': case 'i': return OH_ADAPTER_LOG_LEVEL_INFO;
        case 'W': case 'w': return OH_ADAPTER_LOG_LEVEL_WARN;
        case 'E': case 'e': return OH_ADAPTER_LOG_LEVEL_ERROR;
        case 'F': case 'f': return OH_ADAPTER_LOG_LEVEL_FATAL;
        case 'X': case 'x': return OH_ADAPTER_LOG_LEVEL_OFF;
        default: return 0;
    }
}

int readPair(const KeyPair& p) {
    int changed = 0;
    if (p.live != nullptr) {
        int lv = letterToLevel(CachedParameterGetChanged(p.live, &changed));
        if (lv != 0) {
            return lv;
        }
    }
    if (p.persist != nullptr) {
        int lv = letterToLevel(CachedParameterGetChanged(p.persist, &changed));
        if (lv != 0) {
            return lv;
        }
    }
    return 0;
}

KeyPair makePair(const char* livePrefix, const char* persistPrefix, const char* suffix) {
    KeyPair p;
    std::string k1 = std::string(livePrefix) + suffix;
    std::string k2 = std::string(persistPrefix) + suffix;
    p.live = CachedParameterCreate(k1.c_str(), "");
    p.persist = CachedParameterCreate(k2.c_str(), "");
    return p;
}

// Creates every fixed handle once, in the app process.  Returns gReady.
bool ensureReady() {
    if (gReady.load(std::memory_order_acquire)) {
        return true;
    }
    time_t now = uptimeSeconds();
    pthread_mutex_lock(&gLock);
    if (gReady.load(std::memory_order_relaxed)) {
        pthread_mutex_unlock(&gLock);
        return true;
    }
    // Zygote test first and unthrottled: the throttle only covers a failed
    // create below, and a child must not inherit a wait from its parent's
    // last attempt.
    if (isZygoteProcess()) {
        pthread_mutex_unlock(&gLock);
        return false;
    }
    if (now < gNextTry) {
        pthread_mutex_unlock(&gLock);
        return false;
    }
    gNextTry = now + kRetrySeconds;
    bool ok = true;
    for (int i = 0; i < OH_ADAPTER_LOG_ITEM_COUNT; i++) {
        gItems[i].item = &kItems[i];
        gItems[i].typeTag = makePair(kTagPrefix, kPersistTagPrefix, kItems[i].typeTag);
        char hex[16];
        snprintf(hex, sizeof(hex), "%x", kItems[i].domain);
        gItems[i].domain = makePair(kDomainPrefix, kPersistDomainPrefix, hex);
        ok = ok && gItems[i].typeTag.live != nullptr && gItems[i].domain.live != nullptr;
    }
    gGlobal.live = CachedParameterCreate(kGlobalKey, "");
    gGlobal.persist = CachedParameterCreate(kPersistGlobalKey, "");
    ok = ok && gGlobal.live != nullptr;
    if (gRealTags == nullptr) {
        gRealTags = new std::unordered_map<std::string, KeyPair>();
    }
    if (ok) {
        gReady.store(true, std::memory_order_release);
    }
    pthread_mutex_unlock(&gLock);
    return ok;
}

const ItemState* findItem(uint32_t domain) {
    for (int i = 0; i < OH_ADAPTER_LOG_ITEM_COUNT; i++) {
        if (gItems[i].item != nullptr && gItems[i].item->domain == domain) {
            return &gItems[i];
        }
    }
    return nullptr;
}

int defaultFor(uint32_t domain) {
    for (int i = 0; i < OH_ADAPTER_LOG_ITEM_COUNT; i++) {
        if (kItems[i].domain == domain) {
            return kItems[i].defaultLevel;
        }
    }
    return OH_ADAPTER_LOG_LEVEL_WARN;  // unknown domain: treat as an adapter item
}

int realTagLevel(const char* tag) {
    if (tag == nullptr || tag[0] == '\0') {
        return 0;
    }
    pthread_mutex_lock(&gLock);
    auto it = gRealTags->find(tag);
    if (it == gRealTags->end()) {
        KeyPair p = makePair(kTagPrefix, kPersistTagPrefix, tag);
        it = gRealTags->emplace(tag, p).first;
    }
    KeyPair p = it->second;
    pthread_mutex_unlock(&gLock);
    return readPair(p);
}

}  // namespace

extern "C" int OhAdapterLogThreshold(uint32_t domain, const char* tag) {
    if (!ensureReady()) {
        return defaultFor(domain);
    }
    int lv = realTagLevel(tag);
    if (lv != 0) {
        return lv;
    }
    const ItemState* st = findItem(domain);
    if (st != nullptr) {
        lv = readPair(st->typeTag);
        if (lv != 0) {
            return lv;
        }
        lv = readPair(st->domain);
        if (lv != 0) {
            return lv;
        }
    }
    // Global level: OH ships persist.sys.hilog.loggable.global=I, which would
    // lift every adapter item from its W default back to I if it simply won
    // here.  So the global level can only TIGHTEN an item, never loosen it
    // below the item default ("hilog -b X" still silences everything).
    int def = defaultFor(domain);
    lv = readPair(gGlobal);
    return (lv > def) ? lv : def;
}

extern "C" bool OhAdapterLogOn(uint32_t domain, int level, const char* tag) {
    return level >= OhAdapterLogThreshold(domain, tag);
}
