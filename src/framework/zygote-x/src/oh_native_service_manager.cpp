/*
 * oh_native_service_manager.cpp — see oh_native_service_manager.h for why this
 * exists.  Design: service_manager_adapter_design_v2.html chapters 5 and 6.
 */

// LOG_TAG must be defined BEFORE any header that pulls in the logging macros.
// A missing tag makes hilogd drop every line of the translation unit, which
// has cost this project two whole TUs of silence before.
#undef LOG_TAG
#define LOG_TAG "OhNativeSM"

#include "oh_native_service_manager.h"

#include <binder/IServiceManager.h>
#include <log/log.h>
#include <utils/String8.h>

#include <dlfcn.h>

#include <mutex>

namespace oh_adapter {

using android::IBinder;
using android::sp;
using android::status_t;
using android::String16;
using android::String8;
using android::Vector;

namespace {

// ---------------------------------------------------------------------------
// Tier A roster (design 5.4).  A name qualifies only when all three hold:
//   (1) the AOSP caller really sends transactions on what it gets back,
//   (2) OpenHarmony has a semantically equivalent capability, and
//   (3) the call actually happens in a scenario we are trying to bring up.
// Exactly one name qualifies today.  Everything absent from this list is
// tier C -- answered with nullptr, immediately.
//
// Tier B (pass an OH remote handle straight through) is empty and stays empty:
// OH's IPCProcessSkeleton and AOSP's ProcessState each open /dev/binder on
// their own, so a handle number from one is meaningless -- or worse, points at
// a different object -- in the other.
// ---------------------------------------------------------------------------
const char* const kTierANames[] = {
        "appops",
        // Audio (audio_adapter_design_v2.html ch4/ch6): libaudioclient's
        // get_audio_policy_service()/get_audio_flinger() (AudioSystem.cpp:875/136)
        // usleep-loop forever on a null lookup. Serving a working Bn object here
        // breaks that loop — the fix for the main-thread freeze on getDevices().
        // First real consumers of the L2 factory (OhNativeSmCreateService).
        "media.audio_policy",
        "media.audio_flinger",
        // Sensor (sensor_adapter_design_v2.html ch4/ch5): SensorManager::
        // waitForSensorService (SensorManager.cpp:116-137) retries getService
        // at 1 Hz for 60 rounds, then assertStateLocked aborts the process via
        // LOG_ALWAYS_FATAL (SensorManager.cpp:162).  Serving an in-process
        // BnSensorServer breaks the loop and prevents the abort — the
        // main-thread hang + crash behind Toutiao's feed refresh (2026-08-18).
        "sensorservice",
        // Media (video_decode_adapter_design.html ch5): MediaCodec::init()
        // (MediaCodec.cpp, ResourceManagerServiceProxy::init) waits for
        // "media.resource_manager" before touching any codec backend and
        // returns UNKNOWN_ERROR when the lookup yields nothing -- the wall
        // every Java/NDK MediaCodec hit on 2026-09-20.  Served by the
        // in-process MediaResourceManagerAdapter (MEDIA module).
        "media.resource_manager",
        // Gralloc (gralloc_adapter_design.html ch2/ch6): AOSP 17 libui
        // (GraphicBufferMapper / GraphicBufferAllocator, Gralloc5.cpp) uses
        // Gralloc5 only when this AIDL allocator is declared and answers
        // getInterfaceVersion() >= 2; every other mapper version is
        // unreachable here (no HIDL service manager), so the constructor ends
        // in LOG_ALWAYS_FATAL("gralloc-mapper is missing") -- measured
        // 2026-11-10 on hwuiTask0 via ViewRootImpl.preInitBufferAllocator.
        // OH equivalent: SurfaceBuffer::Alloc (allocator_host IPC), the path
        // OH_NativeBuffer_Alloc uses.  Served by the in-process
        // OhAllocatorService (GRALLOC module).
        "android.hardware.graphics.allocator.IAllocator/default",
        // Thermal (thermal_native_route_design_v1.html S1/S2.1): libandroid's NDK
        // AThermal_* path resolves "thermalservice" through checkService.  While
        // it was tier C the lookup returned nullptr, createAThermalManager
        // returned nullptr, and AThermal_getThermalHeadroom dereferenced a null
        // manager at offset 0 -> SIGSEGV (r11 Genshin, integration-r11-c7f2edba,
        // UnityMain, AThermal_getThermalHeadroom+40 / libmiHoYoAndroidADPF Init).
        // Served by the in-process ThermalServiceAdapter (THERMAL module).
        "thermalservice",
};

// ---------------------------------------------------------------------------
// Declared passthrough HALs (gralloc_adapter_design.html 6.2).  Not binder
// services: AServiceManager_openDeclaredPassthroughHal(interface, instance)
// asks isDeclared("<interface>/<instance>") before it loads
// <interface>.<instance>.so through android_load_sphal_library.  There is no
// VINTF manifest in this process, so the declaration is this list.  These
// names are never served by checkService (they are libraries, not objects).
//   mapper/oh -> mapper.oh.so, the stable-C AIMapper whose suffix
//                OhAllocatorService::getIMapperLibrarySuffix() reports.
// ---------------------------------------------------------------------------
const char* const kDeclaredPassthroughNames[] = {
        "mapper/oh",
};

bool IsTierA(const char* name) {
    for (const char* candidate : kTierANames) {
        if (strcmp(candidate, name) == 0) {
            return true;
        }
    }
    return false;
}

bool IsDeclaredPassthrough(const char* name) {
    for (const char* candidate : kDeclaredPassthroughNames) {
        if (strcmp(candidate, name) == 0) {
            return true;
        }
    }
    return false;
}

// ---------------------------------------------------------------------------
// L2 factory, resolved lazily.
//
// Lazily, because this router is installed at the very first statement of
// app_process's main() (design 6.2) -- liboh_adapter_bridge.so and the oh-kit
// libraries it depends on are not in the process yet, and reaching for them
// there would keep the zygote from starting at all (invariant I-2).
//
// RTLD_NOW so that a missing dependency surfaces here, as a dlopen failure we
// log, instead of as a lazy-binding crash at some unrelated later moment.
// ---------------------------------------------------------------------------
using CreateServiceFn = void* (*)(const char*);

std::once_flag g_factory_once;
CreateServiceFn g_factory = nullptr;

void ResolveFactoryOnce() {
    std::call_once(g_factory_once, [] {
        void* handle = dlopen("liboh_adapter_bridge.so", RTLD_NOW);
        if (handle == nullptr) {
            ALOGE("tier A unavailable: dlopen(liboh_adapter_bridge.so) failed: %s", dlerror());
            return;
        }
        g_factory = reinterpret_cast<CreateServiceFn>(dlsym(handle, "OhNativeSmCreateService"));
        if (g_factory == nullptr) {
            ALOGE("tier A unavailable: dlsym(OhNativeSmCreateService) failed: %s", dlerror());
            return;
        }
        ALOGI("tier A factory resolved");
    });
}

}  // namespace

// ---------------------------------------------------------------------------
// checkService is the single place routing happens; getService and
// waitForService both funnel here (invariant I-6).
// ---------------------------------------------------------------------------
sp<IBinder> OhNativeServiceManager::checkService(const String16& name) const {
    const String8 name8(name);

    if (!IsTierA(name8.c_str())) {
        // Tier C.  Deliberately not a warning: for most of these names the
        // upstream caller already has a "service absent" path and takes it
        // quietly -- memtrackproxy is the clearest example, where AOSP's own
        // comment says not to log so as to avoid flooding.
        ALOGI("checkService(\"%s\") -> nullptr (tier C)", name8.c_str());
        return nullptr;
    }

    ResolveFactoryOnce();
    if (g_factory == nullptr) {
        ALOGE("checkService(\"%s\") -> nullptr (tier A, factory unavailable)", name8.c_str());
        return nullptr;
    }

    // Contract with L2: the factory hands back a raw IBinder* on which it has
    // already taken one strong reference.  We add our own and drop theirs, so
    // ownership ends up entirely in the returned sp<> without depending on the
    // exact semantics of any adopt-style helper.
    IBinder* raw = static_cast<IBinder*>(g_factory(name8.c_str()));
    if (raw == nullptr) {
        ALOGE("checkService(\"%s\") -> nullptr (tier A, factory declined)", name8.c_str());
        return nullptr;
    }
    sp<IBinder> service(raw);
    raw->decStrong(nullptr);

    ALOGI("checkService(\"%s\") -> tier A object", name8.c_str());
    return service;
}

sp<IBinder> OhNativeServiceManager::getService(const String16& name) const {
    // Upstream's getService retries for 5 seconds.  We do not: a blocked
    // thread is unattributable, an immediate null sends the caller down its
    // own error path and leaves the fault at the layer that actually lacks
    // the capability (invariant I-6).
    return checkService(name);
}

sp<IBinder> OhNativeServiceManager::waitForService(const String16& name) {
    // Upstream's waitForService is an unbounded while(true).  Same reasoning.
    // This also closes the Java-side hole where ServiceManager.waitForService
    // bypasses our injected sServiceManager and lands here through JNI.
    return checkService(name);
}

status_t OhNativeServiceManager::addService(const String16& name, const sp<IBinder>& /*service*/,
                                            bool /*allowIsolated*/, int /*dumpsysPriority*/) {
    // Nothing in the app process publishes a service to a service manager that
    // does not exist.  Report failure rather than pretending it was recorded.
    const String8 name8(name);
    ALOGW("addService(\"%s\") refused: this process has no service registry", name8.c_str());
    return android::INVALID_OPERATION;
}

Vector<String16> OhNativeServiceManager::listServices(int /*dumpsysPriority*/) {
    return Vector<String16>();
}

bool OhNativeServiceManager::isDeclared(const String16& name) {
    const String8 name8(name);
    const bool declared = IsTierA(name8.c_str()) || IsDeclaredPassthrough(name8.c_str());
    ALOGI("isDeclared(\"%s\") -> %s", name8.c_str(), declared ? "true" : "false");
    return declared;
}

Vector<String16> OhNativeServiceManager::getDeclaredInstances(const String16& /*interface*/) {
    return Vector<String16>();
}

std::optional<String16> OhNativeServiceManager::updatableViaApex(const String16& /*name*/) {
    return std::nullopt;
}

Vector<String16> OhNativeServiceManager::getUpdatableNames(const String16& /*apexName*/) {
    return Vector<String16>();
}

std::optional<android::IServiceManager::ConnectionInfo> OhNativeServiceManager::getConnectionInfo(
        const String16& /*name*/) {
    return std::nullopt;
}

status_t OhNativeServiceManager::registerForNotifications(
        const String16& name, const sp<LocalRegistrationCallback>& /*callback*/) {
    // No registry means no registration events will ever fire.  Saying so is
    // better than accepting the callback and never calling it.
    const String8 name8(name);
    ALOGW("registerForNotifications(\"%s\") refused: no service registry", name8.c_str());
    return android::INVALID_OPERATION;
}

status_t OhNativeServiceManager::unregisterForNotifications(
        const String16& /*name*/, const sp<LocalRegistrationCallback>& /*callback*/) {
    return android::INVALID_OPERATION;
}

std::vector<android::IServiceManager::ServiceDebugInfo>
OhNativeServiceManager::getServiceDebugInfo() {
    return {};
}

// AOSP 17: toggles the binder cache libbinder keeps for addService() (the
// header documents it as test-only, enabled by default).  addService() here
// refuses every registration, so there is never an entry to cache; the switch
// is still recorded so that a later reader sees the value the caller asked for.
void OhNativeServiceManager::enableAddServiceCache(bool value) {
    add_service_cache_enabled_.store(value, std::memory_order_relaxed);
    ALOGI("enableAddServiceCache(%s): recorded; this router caches nothing because "
          "addService() refuses every registration",
          value ? "true" : "false");
}

// AOSP 17: "does callerSid have <permission> on service <name>", where
// permission is servicemanager's SELinux verb: "find", "list" or "add".  There
// is no servicemanager and no service_contexts in this process, so the answer
// is what THIS router would actually do for that verb -- the same facts
// checkService(), listServices() and addService() act on:
//   find  -> granted exactly for tier A names (the only names checkService serves)
//   list  -> granted (listServices is callable; it returns an empty list)
//   add   -> denied  (addService refuses every registration)
// Any other verb is not a servicemanager permission: denied, and logged.
bool OhNativeServiceManager::checkServiceAccess(const String16& callerSid, pid_t callerDebugPid,
                                                uid_t callerUid, const String16& name,
                                                const String16& permission) {
    const String8 name8(name);
    const String8 perm8(permission);
    const String8 sid8(callerSid);
    bool allowed;
    if (strcmp(perm8.c_str(), "find") == 0) {
        allowed = IsTierA(name8.c_str());
    } else if (strcmp(perm8.c_str(), "list") == 0) {
        allowed = true;
    } else if (strcmp(perm8.c_str(), "add") == 0) {
        allowed = false;
    } else {
        ALOGW("checkServiceAccess(\"%s\", \"%s\"): unknown permission verb, denied",
              name8.c_str(), perm8.c_str());
        return false;
    }
    ALOGI("checkServiceAccess(sid=%s pid=%d uid=%u, \"%s\", %s) -> %s", sid8.c_str(),
          static_cast<int>(callerDebugPid), static_cast<unsigned>(callerUid), name8.c_str(),
          perm8.c_str(), allowed ? "allowed" : "denied");
    return allowed;
}

void InstallOhNativeServiceManager() {
    // Unconditional, so that "no OhNativeSM lines in the log" can be read as
    // "the install point never ran" rather than "the channel is dead".
    ALOGI("installing native ServiceManager router");
    android::setDefaultServiceManager(android::sp<OhNativeServiceManager>::make());
    ALOGI("native ServiceManager router installed");
}

}  // namespace oh_adapter
