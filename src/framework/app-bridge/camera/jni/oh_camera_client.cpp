/*
 * oh_camera_client.cpp — OH camera_service (SA 3008) client, stage C-1.
 *
 * Serves two natives of adapter.camera.CameraServiceAdapter:
 *   nativeCamList    -> ICameraService::GetCameraIds
 *   nativeCamAbility -> ICameraService::GetCameraAbility, flattened to JSON by
 *                       oh_camera_metadata.cpp
 *
 * The proxy is OH's own generated CameraServiceProxy (liboh_kit_camera), so the
 * wire format is OH's, not our reading of it.
 *
 * Design: doc/design/core-service/camera_adapter_design.html §5.2 / §6.1 / §6.2.
 */

#include "oh_camera_client.h"

#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "iservice_registry.h"
#include "system_ability_definition.h"

#include "icamera_service.h"

#include "oh_camera_metadata.h"
#include "oh_camera_session.h"

// LOG_DOMAIN is mandatory for an adapter JNI TU: it is what the
// "-T Adapter_Native" switch selects on.  Leaving it at 0 made the first camera
// build log nothing at all (measured 2026-09-23).
#include "oh_adapter_log_domains.h"

#ifdef LOG_TAG
#undef LOG_TAG
#endif
#ifdef LOG_DOMAIN
#undef LOG_DOMAIN
#endif
#define LOG_TAG "OH_CameraClient"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "hilog/log.h"

#define LOGI(fmt, ...) HILOG_INFO(LOG_CORE, fmt, ##__VA_ARGS__)
#define LOGW(fmt, ...) HILOG_WARN(LOG_CORE, fmt, ##__VA_ARGS__)
#define LOGE(fmt, ...) HILOG_ERROR(LOG_CORE, fmt, ##__VA_ARGS__)

namespace oh_adapter {
namespace {

using OHOS::CameraStandard::ICameraService;

std::mutex g_serviceLock;
OHOS::sptr<ICameraService> g_service;

/**
 * Resolve SA 3008.  GetSystemAbility (not CheckSystemAbility) is deliberate:
 * camera_service is an on-demand SA, and enumeration is exactly the call that
 * should be allowed to start it.  The handle is cached; a dead service is
 * dropped on the next failing call rather than tracked with a death recipient,
 * which is enough for stage C-1 (read-only queries).  C-2 adds the recipient
 * because an open device has state to invalidate.
 */
OHOS::sptr<ICameraService> Service()
{
    std::lock_guard<std::mutex> lock(g_serviceLock);
    if (g_service != nullptr) {
        return g_service;
    }
    auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (samgr == nullptr) {
        LOGE("no SystemAbilityManager");
        return nullptr;
    }
    auto remote = samgr->GetSystemAbility(OHOS::CAMERA_SERVICE_ID);
    if (remote == nullptr) {
        LOGE("camera_service (SA %{public}d) not available", OHOS::CAMERA_SERVICE_ID);
        return nullptr;
    }
    g_service = OHOS::iface_cast<ICameraService>(remote);
    if (g_service == nullptr) {
        LOGE("iface_cast<ICameraService> failed");
        return nullptr;
    }
    LOGI("connected to camera_service (SA %{public}d)", OHOS::CAMERA_SERVICE_ID);
    return g_service;
}

}  // namespace

// Exposed to oh_camera_session.cpp: both TUs talk to the same ICameraService
// handle, so the session side never opens a second connection.
OHOS::sptr<ICameraService> CameraService()
{
    return Service();
}

namespace {

void DropService()
{
    std::lock_guard<std::mutex> lock(g_serviceLock);
    g_service = nullptr;
}

// --- natives ---------------------------------------------------------------

jobjectArray cam_list(JNIEnv* env, jclass)
{
    auto svc = Service();
    if (svc == nullptr) {
        return nullptr;
    }
    std::vector<std::string> ids;
    int32_t rc = svc->GetCameraIds(ids);
    if (rc != 0) {
        LOGE("GetCameraIds rc=%{public}d", rc);
        DropService();
        return nullptr;
    }
    LOGW("GetCameraIds -> %{public}zu camera(s)", ids.size());

    jclass strCls = env->FindClass("java/lang/String");
    if (strCls == nullptr) {
        return nullptr;
    }
    jobjectArray out = env->NewObjectArray(static_cast<jsize>(ids.size()), strCls, nullptr);
    if (out == nullptr) {
        return nullptr;
    }
    for (size_t i = 0; i < ids.size(); ++i) {
        jstring s = env->NewStringUTF(ids[i].c_str());
        if (s == nullptr) {
            return nullptr;
        }
        env->SetObjectArrayElement(out, static_cast<jsize>(i), s);
        env->DeleteLocalRef(s);
    }
    return out;
}

jstring cam_ability(JNIEnv* env, jclass, jstring jCameraId)
{
    if (jCameraId == nullptr) {
        return nullptr;
    }
    auto svc = Service();
    if (svc == nullptr) {
        return nullptr;
    }
    const char* idChars = env->GetStringUTFChars(jCameraId, nullptr);
    if (idChars == nullptr) {
        return nullptr;
    }
    std::string cameraId(idChars);
    env->ReleaseStringUTFChars(jCameraId, idChars);

    std::shared_ptr<OHOS::Camera::CameraMetadata> ability;
    int32_t rc = svc->GetCameraAbility(cameraId, ability);
    if (rc != 0 || ability == nullptr) {
        LOGE("GetCameraAbility(%{public}s) rc=%{public}d ability=%{public}d",
             cameraId.c_str(), rc, ability != nullptr);
        if (rc != 0) {
            DropService();
        }
        return nullptr;
    }
    std::string json = CameraAbilityToJson(ability);
    LOGW("GetCameraAbility(%{public}s) -> %{public}zu bytes of JSON",
         cameraId.c_str(), json.size());
    return env->NewStringUTF(json.c_str());
}

const JNINativeMethod kCameraMethods[] = {
    { "nativeCamList",    "()[Ljava/lang/String;",              reinterpret_cast<void*>(cam_list) },
    { "nativeCamAbility", "(Ljava/lang/String;)Ljava/lang/String;",
                                                                reinterpret_cast<void*>(cam_ability) },
};

}  // namespace

int RegisterCameraNatives(JNIEnv* env)
{
    jclass cls = env->FindClass("adapter/camera/CameraServiceAdapter");
    if (cls == nullptr) {
        // Not fatal for the rest of the bridge, but the camera route will then
        // hit UnsatisfiedLinkError at its first call, so say so loudly here.
        LOGE("FindClass(adapter/camera/CameraServiceAdapter) failed");
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
        }
        return -1;
    }
    int n = static_cast<int>(sizeof(kCameraMethods) / sizeof(kCameraMethods[0]));
    if (env->RegisterNatives(cls, kCameraMethods, n) != JNI_OK) {
        LOGE("RegisterNatives(CameraServiceAdapter) failed");
        env->DeleteLocalRef(cls);
        return -1;
    }
    env->DeleteLocalRef(cls);
    LOGI("registered %{public}d camera natives", n);

    // The device face (stage C-2a) registers on its own class; a failure there
    // means openCamera would hit UnsatisfiedLinkError, so it fails this module
    // rather than being logged and forgotten.
    if (RegisterCameraDeviceNatives(env) != 0) {
        return -1;
    }
    return 0;
}

}  // namespace oh_adapter
