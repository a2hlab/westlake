// L2 provider for the native Tier-A service router (design
// service_manager_adapter_design_v2.html S6).  Exports the single C symbol
// OhNativeServiceManager dlsym's for.
// Relocated here from audio/jni (2026-08-18, sensor S1): the factory symbol is
// domain-neutral, so it lives in core/jni as the design originally placed it;
// each domain contributes a dispatch branch guarded by its module macro.
// Ownership contract (oh_native_service_manager.cpp:115-125): return a raw
// IBinder* with exactly one strong ref already taken.
#include <binder/IBinder.h>
#include <string.h>
#include "hilog/log.h"

#ifdef OH_BRIDGE_MOD_AUDIO
#include "audio_policy_service_adapter.h"
#include "audio_flinger_adapter.h"
#endif
#ifdef OH_BRIDGE_MOD_SENSOR
#include "sensor_server_adapter.h"
#endif
#ifdef OH_BRIDGE_MOD_MEDIA
#include "media_resource_manager_adapter.h"
#endif
#ifdef OH_BRIDGE_MOD_GRALLOC
#include "oh_allocator_service.h"
#endif
#ifdef OH_BRIDGE_MOD_THERMAL
#include "thermal_service_adapter.h"
#endif
#ifdef OH_BRIDGE_MOD_APPOPS
#include "appops_service_adapter.h"
#endif

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#define LOG_TAG "OH_NativeSMProvider"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define ALOGI(...) LOGI(__VA_ARGS__)

extern "C" void* OhNativeSmCreateService(const char* name) {
    if (name == nullptr) return nullptr;
    ::android::IBinder* raw = nullptr;
#ifdef OH_BRIDGE_MOD_AUDIO
    if (strcmp(name, "media.audio_policy") == 0) {
        auto* s = new adapter::audio::AudioPolicyServiceAdapter();
        s->incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService));
        raw = s;
    } else if (strcmp(name, "media.audio_flinger") == 0) {
        auto* s = new adapter::audio::AudioFlingerAdapter();
        s->incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService));
        raw = s;
    }
#endif
#ifdef OH_BRIDGE_MOD_SENSOR
    if (raw == nullptr && strcmp(name, "sensorservice") == 0) {
        auto* s = new adapter::sensor::SensorServerAdapter();
        s->incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService));
        raw = s;
    }
#endif
#ifdef OH_BRIDGE_MOD_MEDIA
    if (raw == nullptr && strcmp(name, "media.resource_manager") == 0) {
        // Process-wide singleton (video_decode_adapter_design ch5): every
        // MediaCodec must see the same resource table.  platformBinder() hands
        // back an sp<IBinder> over the one ABBinder; take the contract's extra
        // strong ref on it before the sp goes out of scope.
        ::android::sp<::android::IBinder> s = adapter::media::MediaResourceManagerAdapter::platformBinder();
        if (s != nullptr) {
            s->incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService));
            raw = s.get();
        }
    }
#endif
#ifdef OH_BRIDGE_MOD_GRALLOC
    if (raw == nullptr && strcmp(name, "android.hardware.graphics.allocator.IAllocator/default") == 0) {
        // Process-wide singleton (gralloc_adapter_design ch6): libui caches the
        // allocator it waited for; one object serves every lookup.  Same extra
        // strong-ref contract as the MEDIA branch above.
        ::android::sp<::android::IBinder> s = adapter::gralloc::OhAllocatorService::platformBinder();
        if (s != nullptr) {
            s->incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService));
            raw = s.get();
        }
    }
#endif
#ifdef OH_BRIDGE_MOD_THERMAL
    if (raw == nullptr && strcmp(name, "thermalservice") == 0) {
        // Process-wide singleton (thermal_native_route_design_v1 S2.1): one
        // listener registry per process, OH level/temp watches shared.  Same
        // extra strong-ref contract as the MEDIA/GRALLOC branches above.
        // ThermalServiceAdapter is a C++ (libbinder) BnThermalService, i.e.
        // already an ::android::IBinder, so platformBinder() returns the sp
        // directly (no AIBinder_toPlatformBinder, unlike the NDK-AIDL services).
        ::android::sp<::android::IBinder> s =
                adapter::thermal::ThermalServiceAdapter::platformBinder();
        if (s != nullptr) {
            s->incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService));
            raw = s.get();
        }
    }
#endif
#ifdef OH_BRIDGE_MOD_APPOPS
    if (raw == nullptr && strcmp(name, "appops") == 0) {
        // Process-wide singleton: native Tier-A "appops" (BnAppOpsService) backed
        // by OH AccessTokenKit + PrivacyKit. Prevents libpermission's 10s
        // AppOpsManager::getService() sleep(1) retry loop when checkService("appops")
        // previously returned nullptr.
        ::android::sp<::android::IBinder> s =
                adapter::appops::AppOpsServiceAdapter::platformBinder();
        if (s != nullptr) {
            s->incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService));
            raw = s.get();
        }
    }
#endif
    if (raw) ALOGI("OhNativeSmCreateService(%{public}s) -> object", name);
    return raw;
}
