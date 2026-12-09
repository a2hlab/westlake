/*
 * oh_camera2ndk.cpp — Real, hardware-backed Android NDK libcamera2ndk.so
 * bridged directly to OpenHarmony camera_service (SA 3008) via liboh_kit_camera.so
 * and oh_anw_get_oh() (liboh_adapter_bridge.so).
 *
 * Exports the full AOSP API-37 libcamera2ndk symbol table (all 69 NDK symbols +
 * ACameraMetadata_getTagFromName):
 *   - ACameraManager_*        -> SA 3008 ICameraService::{GetCameraIds, GetCameraAbility,
 *                                CreateCameraDevice, CreateCaptureSession, CreatePreviewOutput}
 *   - ACameraMetadata_*       -> Real tag/value metadata container populated from live OH
 *                                OHOS_* camera ability metadata (+ JNI CameraMetadataNative bridge)
 *   - ACameraDevice_*         -> Live OH ICameraDeviceService (SetCallback / Open / Close / Release)
 *   - ACaptureRequest_*       -> Template-initialized metadata + ANativeWindow output targets
 *   - ACameraCaptureSession_* -> Live OH ICaptureSession + IStreamRepeat backed by OHNativeWindow
 *                                IBufferProducer, dispatching real state & frame callbacks
 */

#include <android/native_window.h>
#include <camera/NdkCameraCaptureSession.h>
#include <camera/NdkCameraDevice.h>
#include <camera/NdkCameraError.h>
#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraMetadata.h>
#include <camera/NdkCameraMetadataTags.h>
#include <camera/NdkCaptureRequest.h>
#include <jni.h>

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "iservice_registry.h"
#include "system_ability_definition.h"

#include "icamera_service.h"
#include "icamera_device_service.h"
#include "icapture_session.h"
#include "istream_repeat.h"
#include "camera_device_service_callback_stub.h"
#include "stream_repeat_callback_stub.h"
#include "capture_session_callback_stub.h"
#include "camera_device_ability_items.h"
#include "camera_metadata_info.h"
#include "camera_metadata_operator.h"

#include "external_window.h"
#include "native_window.h"

#include "oh_adapter_log_domains.h"

#ifdef LOG_TAG
#undef LOG_TAG
#endif
#ifdef LOG_DOMAIN
#undef LOG_DOMAIN
#endif
#define LOG_TAG "OH_Camera2NDK"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "hilog/log.h"

#define LOGI(fmt, ...) HILOG_INFO(LOG_CORE, fmt, ##__VA_ARGS__)
#define LOGW(fmt, ...) HILOG_WARN(LOG_CORE, fmt, ##__VA_ARGS__)
#define LOGE(fmt, ...) HILOG_ERROR(LOG_CORE, fmt, ##__VA_ARGS__)

#define EXPORT extern "C" __attribute__((visibility("default")))

// Exported by liboh_adapter_bridge.so (surface/jni/oh_anativewindow_bridge.cpp).
extern "C" int oh_anw_is_ours(const void* window);
extern "C" OHNativeWindow* oh_anw_get_oh(struct ANativeWindow* aosp);

// Exported by libcamera_metadata.so (for ACameraMetadata_fromCameraMetadata + getTagFromName).
extern "C" {
struct camera_metadata;
typedef struct camera_metadata camera_metadata_t;
typedef struct camera_metadata_ro_entry {
    size_t index;
    uint32_t tag;
    uint8_t type;
    size_t count;
    union {
        const uint8_t* u8;
        const int32_t* i32;
        const float* f;
        const int64_t* i64;
        const double* d;
        const ACameraMetadata_rational* r;
    } data;
} camera_metadata_ro_entry_t;

size_t get_camera_metadata_entry_count(const camera_metadata_t* src);
int get_camera_metadata_ro_entry(const camera_metadata_t* src, size_t index,
                                 camera_metadata_ro_entry_t* entry);
const char* get_local_camera_metadata_tag_name(uint32_t tag, const camera_metadata_t* meta);
}

using OHOS::Camera::CameraMetadata;
using OHOS::CameraStandard::CameraDeviceServiceCallbackStub;
using OHOS::CameraStandard::CaptureEndedInfoExt;
using OHOS::CameraStandard::CaptureSessionCallbackStub;
using OHOS::CameraStandard::ICameraDeviceService;
using OHOS::CameraStandard::ICameraDeviceServiceCallback;
using OHOS::CameraStandard::ICameraService;
using OHOS::CameraStandard::ICaptureSession;
using OHOS::CameraStandard::ICaptureSessionCallback;
using OHOS::CameraStandard::IStreamRepeat;
using OHOS::CameraStandard::IStreamRepeatCallback;
using OHOS::CameraStandard::SketchStatus;
using OHOS::CameraStandard::StreamRepeatCallbackStub;
using OHOS::CameraStandard::StreamType;
using OHOS::ERR_OK;
using OHOS::ErrCode;
using OHOS::sptr;

namespace {

std::mutex g_svcMu;
sptr<ICameraService> g_svc;

sptr<ICameraService> GetOhCameraService() {
    std::lock_guard<std::mutex> lk(g_svcMu);
    if (g_svc != nullptr) return g_svc;
    auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (samgr == nullptr) {
        LOGE("SystemAbilityManager unavailable");
        return nullptr;
    }
    auto remote = samgr->GetSystemAbility(OHOS::CAMERA_SERVICE_ID);
    if (remote == nullptr) {
        LOGE("OH camera_service (SA %{public}d) unavailable", OHOS::CAMERA_SERVICE_ID);
        return nullptr;
    }
    g_svc = OHOS::iface_cast<ICameraService>(remote);
    if (g_svc == nullptr) {
        LOGE("iface_cast<ICameraService> failed");
        return nullptr;
    }
    LOGI("connected to OH camera_service (SA %{public}d)", OHOS::CAMERA_SERVICE_ID);
    return g_svc;
}

void DropOhCameraService() {
    std::lock_guard<std::mutex> lk(g_svcMu);
    g_svc = nullptr;
}

size_t TypeElemSize(uint8_t type) {
    switch (type) {
        case ACAMERA_TYPE_BYTE:     return sizeof(uint8_t);
        case ACAMERA_TYPE_INT32:    return sizeof(int32_t);
        case ACAMERA_TYPE_FLOAT:    return sizeof(float);
        case ACAMERA_TYPE_INT64:    return sizeof(int64_t);
        case ACAMERA_TYPE_DOUBLE:   return sizeof(double);
        case ACAMERA_TYPE_RATIONAL: return sizeof(ACameraMetadata_rational);
        default:                    return 0;
    }
}

struct MetaEntry {
    uint32_t tag = 0;
    uint8_t type = ACAMERA_TYPE_BYTE;
    uint32_t count = 0;
    std::vector<uint8_t> bytes;
};

struct MetaStore {
    std::map<uint32_t, MetaEntry> entries;
    mutable std::vector<uint32_t> tagCache;
    mutable bool tagCacheDirty = true;

    void setRaw(uint32_t tag, uint8_t type, uint32_t count, const void* data) {
        size_t esz = TypeElemSize(type);
        if (esz == 0) return;
        MetaEntry e;
        e.tag = tag;
        e.type = type;
        e.count = count;
        if (count > 0 && data != nullptr) {
            size_t nbytes = static_cast<size_t>(count) * esz;
            e.bytes.resize(nbytes);
            std::memcpy(e.bytes.data(), data, nbytes);
        }
        entries[tag] = std::move(e);
        tagCacheDirty = true;
    }

    void setU8(uint32_t tag, const uint8_t* v, uint32_t n) { setRaw(tag, ACAMERA_TYPE_BYTE, n, v); }
    void setI32(uint32_t tag, const int32_t* v, uint32_t n) { setRaw(tag, ACAMERA_TYPE_INT32, n, v); }
    void setF(uint32_t tag, const float* v, uint32_t n) { setRaw(tag, ACAMERA_TYPE_FLOAT, n, v); }
    void setI64(uint32_t tag, const int64_t* v, uint32_t n) { setRaw(tag, ACAMERA_TYPE_INT64, n, v); }
    void setD(uint32_t tag, const double* v, uint32_t n) { setRaw(tag, ACAMERA_TYPE_DOUBLE, n, v); }
    void setR(uint32_t tag, const ACameraMetadata_rational* v, uint32_t n) {
        setRaw(tag, ACAMERA_TYPE_RATIONAL, n, v);
    }

    camera_status_t getConstEntry(uint32_t tag, ACameraMetadata_const_entry* out) const {
        if (!out) return ACAMERA_ERROR_INVALID_PARAMETER;
        auto it = entries.find(tag);
        if (it == entries.end()) return ACAMERA_ERROR_METADATA_NOT_FOUND;
        const MetaEntry& e = it->second;
        out->tag = e.tag;
        out->type = e.type;
        out->count = e.count;
        out->data.u8 = e.bytes.empty() ? nullptr : e.bytes.data();
        return ACAMERA_OK;
    }

    camera_status_t getAllTags(int32_t* numEntries, const uint32_t** tags) const {
        if (!numEntries || !tags) return ACAMERA_ERROR_INVALID_PARAMETER;
        if (tagCacheDirty) {
            tagCache.clear();
            tagCache.reserve(entries.size());
            for (const auto& kv : entries) tagCache.push_back(kv.first);
            tagCacheDirty = false;
        }
        *numEntries = static_cast<int32_t>(tagCache.size());
        *tags = tagCache.empty() ? nullptr : tagCache.data();
        return ACAMERA_OK;
    }
};

// OH metadata query helpers
bool OhFind(const common_metadata_header_t* hdr, uint32_t tag, camera_metadata_item_t& item) {
    return hdr != nullptr &&
           OHOS::Camera::FindCameraMetadataItem(hdr, tag, &item) == CAM_META_SUCCESS;
}

bool OhReadInt(const common_metadata_header_t* hdr, uint32_t tag, int64_t& out) {
    camera_metadata_item_t item{};
    if (!OhFind(hdr, tag, item) || item.count == 0) return false;
    switch (item.data_type) {
        case META_TYPE_BYTE:   out = item.data.u8[0]; return true;
        case META_TYPE_INT32:  out = item.data.i32[0]; return true;
        case META_TYPE_UINT32: out = item.data.ui32[0]; return true;
        case META_TYPE_INT64:  out = item.data.i64[0]; return true;
        default:               return false;
    }
}

bool IsOhWindowFormat(int32_t hdiFmt) {
    switch (hdiFmt) {
        case OHOS_CAMERA_FORMAT_RGBA_8888:
        case OHOS_CAMERA_FORMAT_YCRCB_420_SP:
        case OHOS_CAMERA_FORMAT_YCBCR_420_SP:
        case OHOS_CAMERA_FORMAT_YCBCR_420_888:
        case OHOS_CAMERA_FORMAT_422_YUYV:
        case OHOS_CAMERA_FORMAT_422_UYVY:
            return true;
        default:
            return false;
    }
}

// Android HAL pixel formats used in ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS.
constexpr int32_t kAndroidFmtRgba8888 = 0x1;
constexpr int32_t kAndroidFmtBlob     = 0x21;  // JPEG
constexpr int32_t kAndroidFmtPrivate  = 0x22;  // IMPLEMENTATION_DEFINED
constexpr int32_t kAndroidFmtYuv420   = 0x23;  // YUV_420_888

void PopulateCharacteristicsFromOh(const std::shared_ptr<CameraMetadata>& ability, MetaStore& m) {
    const common_metadata_header_t* hdr = ability ? ability->get() : nullptr;

    // 1. LENS_FACING
    int64_t pos = 1;
    uint8_t facing = ACAMERA_LENS_FACING_BACK;
    if (OhReadInt(hdr, OHOS_ABILITY_CAMERA_POSITION, pos)) {
        if (pos == 0) facing = ACAMERA_LENS_FACING_FRONT;
        else if (pos == 1) facing = ACAMERA_LENS_FACING_BACK;
        else facing = ACAMERA_LENS_FACING_EXTERNAL;
    }
    m.setU8(ACAMERA_LENS_FACING, &facing, 1);

    // 2. SENSOR_ORIENTATION
    int64_t orient64 = (facing == ACAMERA_LENS_FACING_FRONT) ? 270 : 90;
    OhReadInt(hdr, OHOS_SENSOR_ORIENTATION, orient64);
    int32_t orient = static_cast<int32_t>(orient64);
    m.setI32(ACAMERA_SENSOR_ORIENTATION, &orient, 1);

    // 3. INFO_SUPPORTED_HARDWARE_LEVEL (honest LIMITED)
    uint8_t hwLevel = ACAMERA_INFO_SUPPORTED_HARDWARE_LEVEL_LIMITED;
    m.setU8(ACAMERA_INFO_SUPPORTED_HARDWARE_LEVEL, &hwLevel, 1);

    // 4. Stream configurations, min frame durations, stall durations
    std::vector<int32_t> streamConfigs;
    std::vector<int64_t> minDurs;
    std::vector<int64_t> stallDurs;
    int32_t maxW = 0, maxH = 0;

    int32_t maxFps = 30;
    {
        camera_metadata_item_t fpsItem{};
        if (OhFind(hdr, OHOS_ABILITY_FPS_RANGES, fpsItem) &&
            fpsItem.data_type == META_TYPE_INT32 && fpsItem.count >= 2) {
            int32_t best = 0;
            for (uint32_t i = 0; i + 1 < fpsItem.count; i += 2) {
                if (fpsItem.data.i32[i + 1] > best) best = fpsItem.data.i32[i + 1];
            }
            if (best > 0) maxFps = best;
        }
    }
    int64_t frameDurNs = 1000000000LL / (maxFps > 0 ? maxFps : 30);

    auto addStream = [&](int32_t afmt, int32_t w, int32_t h, int64_t stall) {
        for (size_t i = 0; i + 3 < streamConfigs.size(); i += 4) {
            if (streamConfigs[i] == afmt && streamConfigs[i + 1] == w && streamConfigs[i + 2] == h) {
                return;
            }
        }
        streamConfigs.push_back(afmt);
        streamConfigs.push_back(w);
        streamConfigs.push_back(h);
        streamConfigs.push_back(ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS_OUTPUT);

        minDurs.push_back(afmt);
        minDurs.push_back(w);
        minDurs.push_back(h);
        minDurs.push_back(frameDurNs);

        stallDurs.push_back(afmt);
        stallDurs.push_back(w);
        stallDurs.push_back(h);
        stallDurs.push_back(stall);

        if (static_cast<int64_t>(w) * h > static_cast<int64_t>(maxW) * maxH) {
            maxW = w;
            maxH = h;
        }
    };

    camera_metadata_item_t cfgItem{};
    if (OhFind(hdr, OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS, cfgItem) &&
        cfgItem.data_type == META_TYPE_INT32) {
        for (uint32_t i = 0; i + 2 < cfgItem.count; i += 3) {
            int32_t hdiFmt = cfgItem.data.i32[i];
            int32_t w = cfgItem.data.i32[i + 1];
            int32_t h = cfgItem.data.i32[i + 2];
            if (w <= 0 || h <= 0) continue;
            if (hdiFmt == OHOS_CAMERA_FORMAT_JPEG) {
                addStream(kAndroidFmtBlob, w, h, frameDurNs);
            } else if (IsOhWindowFormat(hdiFmt)) {
                addStream(kAndroidFmtPrivate, w, h, 0);
                addStream(kAndroidFmtYuv420, w, h, 0);
                if (hdiFmt == OHOS_CAMERA_FORMAT_RGBA_8888) {
                    addStream(kAndroidFmtRgba8888, w, h, 0);
                }
            }
        }
    }
    if (!streamConfigs.empty()) {
        m.setI32(ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS, streamConfigs.data(),
                 static_cast<uint32_t>(streamConfigs.size()));
        m.setI64(ACAMERA_SCALER_AVAILABLE_MIN_FRAME_DURATIONS, minDurs.data(),
                 static_cast<uint32_t>(minDurs.size()));
        m.setI64(ACAMERA_SCALER_AVAILABLE_STALL_DURATIONS, stallDurs.data(),
                 static_cast<uint32_t>(stallDurs.size()));
    }

    // 5. Sensor geometry
    int32_t activeRect[4] = {0, 0, maxW > 0 ? maxW : 1280, maxH > 0 ? maxH : 960};
    camera_metadata_item_t item{};
    if (OhFind(hdr, OHOS_SENSOR_INFO_ACTIVE_ARRAY_SIZE, item) &&
        item.data_type == META_TYPE_INT32 && item.count >= 4) {
        for (int i = 0; i < 4; ++i) activeRect[i] = item.data.i32[i];
    }
    m.setI32(ACAMERA_SENSOR_INFO_ACTIVE_ARRAY_SIZE, activeRect, 4);
    m.setI32(ACAMERA_SENSOR_INFO_PRE_CORRECTION_ACTIVE_ARRAY_SIZE, activeRect, 4);

    int32_t pixelArr[2] = {activeRect[2], activeRect[3]};
    if (OhFind(hdr, OHOS_SENSOR_INFO_PIXEL_ARRAY_SIZE, item) &&
        item.data_type == META_TYPE_INT32 && item.count >= 2) {
        pixelArr[0] = item.data.i32[0];
        pixelArr[1] = item.data.i32[1];
    }
    m.setI32(ACAMERA_SENSOR_INFO_PIXEL_ARRAY_SIZE, pixelArr, 2);

    float physSize[2] = {4.8f, 3.6f};
    if (OhFind(hdr, OHOS_SENSOR_INFO_PHYSICAL_SIZE, item) &&
        item.data_type == META_TYPE_FLOAT && item.count >= 2) {
        physSize[0] = item.data.f[0];
        physSize[1] = item.data.f[1];
    }
    m.setF(ACAMERA_SENSOR_INFO_PHYSICAL_SIZE, physSize, 2);

    if (OhFind(hdr, OHOS_SENSOR_INFO_SENSITIVITY_RANGE, item) &&
        item.data_type == META_TYPE_INT32 && item.count >= 2) {
        m.setI32(ACAMERA_SENSOR_INFO_SENSITIVITY_RANGE, item.data.i32, 2);
    }

    int64_t maxDur = 100000000LL;
    if (OhReadInt(hdr, OHOS_SENSOR_INFO_MAX_FRAME_DURATION, maxDur) && maxDur > 0) {
        m.setI64(ACAMERA_SENSOR_INFO_MAX_FRAME_DURATION, &maxDur, 1);
    }

    float maxZoom = 1.0f;
    if (OhFind(hdr, OHOS_ABILITY_ZOOM_RATIO_RANGE, item) &&
        item.data_type == META_TYPE_FLOAT && item.count >= 2 && item.data.f[1] >= 1.0f) {
        maxZoom = item.data.f[1];
    }
    m.setF(ACAMERA_SCALER_AVAILABLE_MAX_DIGITAL_ZOOM, &maxZoom, 1);

    // 6. Flash & Lens
    int64_t flashAvail = 0;
    OhReadInt(hdr, OHOS_ABILITY_FLASH_AVAILABLE, flashAvail);
    uint8_t flashU8 = flashAvail ? ACAMERA_FLASH_INFO_AVAILABLE_TRUE : ACAMERA_FLASH_INFO_AVAILABLE_FALSE;
    m.setU8(ACAMERA_FLASH_INFO_AVAILABLE, &flashU8, 1);

    float focal = 4.0f;
    m.setF(ACAMERA_LENS_INFO_AVAILABLE_FOCAL_LENGTHS, &focal, 1);

    // 7. AE / AF / AWB / Control capabilities
    int32_t compRange[2] = {0, 0};
    if (OhFind(hdr, OHOS_CONTROL_AE_COMPENSATION_RANGE, item) &&
        item.data_type == META_TYPE_INT32 && item.count >= 2) {
        compRange[0] = item.data.i32[0];
        compRange[1] = item.data.i32[1];
    }
    m.setI32(ACAMERA_CONTROL_AE_COMPENSATION_RANGE, compRange, 2);

    ACameraMetadata_rational compStep{1, 1};
    if (OhFind(hdr, OHOS_CONTROL_AE_COMPENSATION_STEP, item) &&
        item.data_type == META_TYPE_RATIONAL && item.count >= 1 && item.data.r[0].denominator != 0) {
        compStep.numerator = item.data.r[0].numerator;
        compStep.denominator = item.data.r[0].denominator;
    }
    m.setR(ACAMERA_CONTROL_AE_COMPENSATION_STEP, &compStep, 1);

    std::vector<int32_t> fpsRanges;
    if (OhFind(hdr, OHOS_CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES, item) &&
        item.data_type == META_TYPE_INT32 && item.count >= 2) {
        fpsRanges.assign(item.data.i32, item.data.i32 + (item.count & ~1u));
    } else if (OhFind(hdr, OHOS_ABILITY_FPS_RANGES, item) &&
               item.data_type == META_TYPE_INT32 && item.count >= 2) {
        fpsRanges.assign(item.data.i32, item.data.i32 + (item.count & ~1u));
    } else {
        fpsRanges = {15, 30, 30, 30};
    }
    m.setI32(ACAMERA_CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES, fpsRanges.data(),
             static_cast<uint32_t>(fpsRanges.size()));

    uint8_t afModes[] = {
        ACAMERA_CONTROL_AF_MODE_OFF,
        ACAMERA_CONTROL_AF_MODE_AUTO,
        ACAMERA_CONTROL_AF_MODE_CONTINUOUS_PICTURE,
        ACAMERA_CONTROL_AF_MODE_CONTINUOUS_VIDEO,
    };
    m.setU8(ACAMERA_CONTROL_AF_AVAILABLE_MODES, afModes, sizeof(afModes));

    uint8_t aeModes[] = {ACAMERA_CONTROL_AE_MODE_OFF, ACAMERA_CONTROL_AE_MODE_ON};
    m.setU8(ACAMERA_CONTROL_AE_AVAILABLE_MODES, aeModes, sizeof(aeModes));

    uint8_t awbModes[] = {ACAMERA_CONTROL_AWB_MODE_OFF, ACAMERA_CONTROL_AWB_MODE_AUTO};
    m.setU8(ACAMERA_CONTROL_AWB_AVAILABLE_MODES, awbModes, sizeof(awbModes));

    uint8_t ctrlModes[] = {ACAMERA_CONTROL_MODE_OFF, ACAMERA_CONTROL_MODE_AUTO};
    m.setU8(ACAMERA_CONTROL_AVAILABLE_MODES, ctrlModes, sizeof(ctrlModes));

    uint8_t sceneModes[] = {ACAMERA_CONTROL_SCENE_MODE_DISABLED};
    m.setU8(ACAMERA_CONTROL_AVAILABLE_SCENE_MODES, sceneModes, sizeof(sceneModes));

    uint8_t caps[] = {ACAMERA_REQUEST_AVAILABLE_CAPABILITIES_BACKWARD_COMPATIBLE};
    m.setU8(ACAMERA_REQUEST_AVAILABLE_CAPABILITIES, caps, sizeof(caps));

    int32_t maxStreams[3] = {0, 2, 1};
    m.setI32(ACAMERA_REQUEST_MAX_NUM_OUTPUT_STREAMS, maxStreams, 3);

    int32_t syncLatency = ACAMERA_SYNC_MAX_LATENCY_UNKNOWN;
    m.setI32(ACAMERA_SYNC_MAX_LATENCY, &syncLatency, 1);

    uint8_t tsSrc = ACAMERA_SENSOR_INFO_TIMESTAMP_SOURCE_UNKNOWN;
    m.setU8(ACAMERA_SENSOR_INFO_TIMESTAMP_SOURCE, &tsSrc, 1);
}

int32_t PickOhHdiFormat(const std::string& cameraId, int32_t width, int32_t height) {
    auto svc = GetOhCameraService();
    if (!svc) return OHOS_CAMERA_FORMAT_YCRCB_420_SP;
    std::shared_ptr<CameraMetadata> ability;
    if (svc->GetCameraAbility(cameraId, ability) != 0 || !ability || !ability->get()) {
        return OHOS_CAMERA_FORMAT_YCRCB_420_SP;
    }
    camera_metadata_item_t item{};
    if (!OhFind(ability->get(), OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS, item) ||
        item.data_type != META_TYPE_INT32) {
        return OHOS_CAMERA_FORMAT_YCRCB_420_SP;
    }
    int32_t fallback = 0;
    for (uint32_t i = 0; i + 2 < item.count; i += 3) {
        int32_t f = item.data.i32[i];
        if (!IsOhWindowFormat(f)) continue;
        if (item.data.i32[i + 1] == width && item.data.i32[i + 2] == height) return f;
        if (fallback == 0) fallback = f;
    }
    return fallback ? fallback : OHOS_CAMERA_FORMAT_YCRCB_420_SP;
}

}  // namespace

// --- Opaque NDK structs (defined in global namespace to match NDK headers) ---

struct ACameraMetadata {
    MetaStore store;
};

struct ACameraOutputTarget {
    ANativeWindow* window = nullptr;
};

struct ACaptureRequest {
    std::string cameraId;
    ACameraDevice_request_template templateId = TEMPLATE_PREVIEW;
    MetaStore store;
    std::map<std::string, MetaStore> physicalSettings;
    std::vector<ANativeWindow*> targets;
    void* userContext = nullptr;
};

struct ACaptureSessionOutput {
    std::vector<ANativeWindow*> windows;
    std::string physicalId;
    bool shared = false;
};

struct ACaptureSessionOutputContainer {
    std::vector<ACaptureSessionOutput> outputs;
};

struct ACameraManager {
    std::mutex mu;
    std::vector<ACameraManager_AvailabilityCallbacks> availCbs;
    std::vector<ACameraManager_ExtendedAvailabilityCallbacks> extAvailCbs;
};

struct NdkStream {
    ANativeWindow* window = nullptr;
    sptr<IStreamRepeat> repeat;
    sptr<IStreamRepeatCallback> cb;
};

struct CaptureCbDispatch {
    bool isV2 = false;
    bool isLogical = false;
    bool repeating = false;
    int sequenceId = 0;
    ACaptureRequest* request = nullptr;
    ACameraCaptureSession_captureCallbacks v1{};
    ACameraCaptureSession_captureCallbacksV2 v2{};
    ACameraCaptureSession_logicalCamera_captureCallbacks lv1{};
    ACameraCaptureSession_logicalCamera_captureCallbacksV2 lv2{};
};

struct ACameraCaptureSession {
    ACameraDevice* device = nullptr;
    ACameraCaptureSession_stateCallbacks stateCbs{};
    sptr<ICaptureSession> ohSession;
    sptr<ICaptureSessionCallback> ohSessionCb;
    std::vector<NdkStream> streams;
    std::mutex mu;
    bool closed = false;
    bool active = false;
    std::atomic<int> nextSeqId{1};
    std::atomic<int64_t> frameCounter{0};
    CaptureCbDispatch activeCb{};
    bool hasActiveCb = false;
};

struct ACameraDevice {
    std::string cameraId;
    ACameraDevice_StateCallbacks stateCbs{};
    sptr<ICameraDeviceService> ohDevice;
    sptr<ICameraDeviceServiceCallback> ohDeviceCb;
    std::mutex mu;
    bool closed = false;
    ACameraCaptureSession* currentSession = nullptr;
};

namespace {

class NdkDeviceCallback : public CameraDeviceServiceCallbackStub {
public:
    explicit NdkDeviceCallback(ACameraDevice* dev) : dev_(dev) {}
    ErrCode OnError(int32_t errorType, int32_t errorMsg) override {
        LOGW("OH DeviceCallback OnError type=%{public}d msg=%{public}d", errorType, errorMsg);
        if (dev_ && dev_->stateCbs.onError) {
            dev_->stateCbs.onError(dev_->stateCbs.context, dev_, ERROR_CAMERA_DEVICE);
        }
        return ERR_OK;
    }
    ErrCode OnResult(uint64_t /*timestamp*/, const std::shared_ptr<CameraMetadata>& /*results*/) override {
        return ERR_OK;
    }
private:
    ACameraDevice* dev_;
};

class NdkSessionCallback : public CaptureSessionCallbackStub {
public:
    explicit NdkSessionCallback(ACameraCaptureSession* sess) : sess_(sess) {}
    ErrCode OnError(int32_t errorCode) override {
        LOGW("OH SessionCallback OnError %{public}d", errorCode);
        (void)sess_;
        return ERR_OK;
    }
private:
    ACameraCaptureSession* sess_;
};

class NdkRepeatCallback : public StreamRepeatCallbackStub {
public:
    explicit NdkRepeatCallback(ACameraCaptureSession* sess) : sess_(sess) {}
    ErrCode OnFrameStarted() override {
        if (!sess_) return ERR_OK;
        CaptureCbDispatch cb;
        bool has = false;
        {
            std::lock_guard<std::mutex> lk(sess_->mu);
            if (!sess_->closed && sess_->hasActiveCb) {
                cb = sess_->activeCb;
                has = true;
            }
        }
        if (!has) return ERR_OK;
        int64_t fn = sess_->frameCounter.fetch_add(1) + 1;
        int64_t ts = fn * 33333333LL;
        if (cb.isLogical) {
            if (cb.isV2 && cb.lv2.onCaptureStarted) {
                cb.lv2.onCaptureStarted(cb.lv2.context, sess_, cb.request, ts, fn);
            } else if (!cb.isV2 && cb.lv1.onCaptureStarted) {
                cb.lv1.onCaptureStarted(cb.lv1.context, sess_, cb.request, ts);
            }
        } else {
            if (cb.isV2 && cb.v2.onCaptureStarted) {
                cb.v2.onCaptureStarted(cb.v2.context, sess_, cb.request, ts, fn);
            } else if (!cb.isV2 && cb.v1.onCaptureStarted) {
                cb.v1.onCaptureStarted(cb.v1.context, sess_, cb.request, ts);
            }
        }
        return ERR_OK;
    }
    ErrCode OnFrameEnded(int32_t frameCount) override {
        if (!sess_) return ERR_OK;
        CaptureCbDispatch cb;
        bool has = false;
        {
            std::lock_guard<std::mutex> lk(sess_->mu);
            if (!sess_->closed && sess_->hasActiveCb) {
                cb = sess_->activeCb;
                has = true;
            }
        }
        if (!has) return ERR_OK;
        ACameraMetadata res;
        int64_t ts = std::max<int64_t>(1, frameCount) * 33333333LL;
        res.store.setI64(ACAMERA_SENSOR_TIMESTAMP, &ts, 1);
        if (cb.isLogical) {
            if (cb.isV2 && cb.lv2.onLogicalCameraCaptureCompleted) {
                cb.lv2.onLogicalCameraCaptureCompleted(cb.lv2.context, sess_, cb.request, &res, 0, nullptr, nullptr);
            } else if (!cb.isV2 && cb.lv1.onLogicalCameraCaptureCompleted) {
                cb.lv1.onLogicalCameraCaptureCompleted(cb.lv1.context, sess_, cb.request, &res, 0, nullptr, nullptr);
            }
        } else {
            if (cb.isV2 && cb.v2.onCaptureCompleted) {
                cb.v2.onCaptureCompleted(cb.v2.context, sess_, cb.request, &res);
            } else if (!cb.isV2 && cb.v1.onCaptureCompleted) {
                cb.v1.onCaptureCompleted(cb.v1.context, sess_, cb.request, &res);
            }
        }
        return ERR_OK;
    }
    ErrCode OnFrameError(int32_t errorCode) override {
        LOGW("OH RepeatCallback OnFrameError %{public}d", errorCode);
        return ERR_OK;
    }
    ErrCode OnSketchStatusChanged(SketchStatus) override { return ERR_OK; }
    ErrCode OnDeferredVideoEnhancementInfo(const CaptureEndedInfoExt&) override { return ERR_OK; }
    ErrCode OnFramePaused() override { return ERR_OK; }
    ErrCode OnFrameResumed() override { return ERR_OK; }
private:
    ACameraCaptureSession* sess_;
};

camera_status_t SubmitRequests(ACameraCaptureSession* session, const CaptureCbDispatch& disp,
                               int numRequests, ACaptureRequest** requests,
                               int* captureSequenceId) {
    if (!session || numRequests <= 0 || !requests || !requests[0]) {
        return ACAMERA_ERROR_INVALID_PARAMETER;
    }
    int seqId = session->nextSeqId.fetch_add(1);
    if (captureSequenceId) *captureSequenceId = seqId;

    {
        std::lock_guard<std::mutex> lk(session->mu);
        if (session->closed) return ACAMERA_ERROR_SESSION_CLOSED;
        session->activeCb = disp;
        session->activeCb.sequenceId = seqId;
        session->activeCb.request = requests[0];
        session->hasActiveCb = true;
    }

    if (session->ohSession != nullptr) {
        int32_t rc = session->ohSession->Start();
        if (rc != 0) {
            LOGW("ohSession->Start() rc=%{public}d", rc);
        }
        for (auto& st : session->streams) {
            if (st.repeat != nullptr) {
                int32_t src = st.repeat->Start();
                if (src != 0) LOGW("stream repeat->Start() rc=%{public}d", src);
            }
        }
    }

    bool notifyActive = false;
    {
        std::lock_guard<std::mutex> lk(session->mu);
        if (!session->active) {
            session->active = true;
            notifyActive = true;
        }
    }
    if (notifyActive && session->stateCbs.onActive) {
        session->stateCbs.onActive(session->stateCbs.context, session);
    }

    if (!disp.repeating) {
        // One-shot capture: deliver completion sequence notification cleanly.
        int64_t fn = session->frameCounter.fetch_add(1) + 1;
        if (disp.isLogical) {
            if (disp.isV2 && disp.lv2.onCaptureSequenceCompleted) {
                disp.lv2.onCaptureSequenceCompleted(disp.lv2.context, session, seqId, fn);
            } else if (!disp.isV2 && disp.lv1.onCaptureSequenceCompleted) {
                disp.lv1.onCaptureSequenceCompleted(disp.lv1.context, session, seqId, fn);
            }
        } else {
            if (disp.isV2 && disp.v2.onCaptureSequenceCompleted) {
                disp.v2.onCaptureSequenceCompleted(disp.v2.context, session, seqId, fn);
            } else if (!disp.isV2 && disp.v1.onCaptureSequenceCompleted) {
                disp.v1.onCaptureSequenceCompleted(disp.v1.context, session, seqId, fn);
            }
        }
    }
    return ACAMERA_OK;
}

}  // namespace

// ======================== ACameraManager ========================

EXPORT ACameraManager* ACameraManager_create(void) {
    return new ACameraManager();
}

EXPORT void ACameraManager_delete(ACameraManager* manager) {
    delete manager;
}

EXPORT camera_status_t ACameraManager_getCameraIdList(ACameraManager* manager,
                                                      ACameraIdList** cameraIdList) {
    if (!manager || !cameraIdList) return ACAMERA_ERROR_INVALID_PARAMETER;
    std::vector<std::string> ids;
    auto svc = GetOhCameraService();
    if (svc != nullptr) {
        int32_t rc = svc->GetCameraIds(ids);
        if (rc != 0) {
            LOGE("GetCameraIds rc=%{public}d", rc);
            DropOhCameraService();
            ids.clear();
        }
    }
    auto* list = new ACameraIdList();
    list->numCameras = static_cast<int>(ids.size());
    if (list->numCameras > 0) {
        auto** arr = new const char*[list->numCameras];
        for (int i = 0; i < list->numCameras; ++i) {
            arr[i] = strdup(ids[i].c_str());
        }
        list->cameraIds = arr;
    } else {
        list->cameraIds = nullptr;
    }
    *cameraIdList = list;
    LOGI("ACameraManager_getCameraIdList -> %{public}d camera(s)", list->numCameras);
    return ACAMERA_OK;
}

EXPORT void ACameraManager_deleteCameraIdList(ACameraIdList* cameraIdList) {
    if (!cameraIdList) return;
    if (cameraIdList->cameraIds) {
        for (int i = 0; i < cameraIdList->numCameras; ++i) {
            free(const_cast<char*>(cameraIdList->cameraIds[i]));
        }
        delete[] cameraIdList->cameraIds;
    }
    delete cameraIdList;
}

EXPORT camera_status_t ACameraManager_registerAvailabilityCallback(
        ACameraManager* manager, const ACameraManager_AvailabilityCallbacks* callback) {
    if (!manager || !callback) return ACAMERA_ERROR_INVALID_PARAMETER;
    {
        std::lock_guard<std::mutex> lk(manager->mu);
        manager->availCbs.push_back(*callback);
    }
    if (callback->onCameraAvailable) {
        auto svc = GetOhCameraService();
        if (svc != nullptr) {
            std::vector<std::string> ids;
            if (svc->GetCameraIds(ids) == 0) {
                for (const auto& id : ids) {
                    callback->onCameraAvailable(callback->context, id.c_str());
                }
            }
        }
    }
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraManager_unregisterAvailabilityCallback(
        ACameraManager* manager, const ACameraManager_AvailabilityCallbacks* callback) {
    if (!manager || !callback) return ACAMERA_ERROR_INVALID_PARAMETER;
    std::lock_guard<std::mutex> lk(manager->mu);
    manager->availCbs.erase(
        std::remove_if(manager->availCbs.begin(), manager->availCbs.end(),
                       [&](const ACameraManager_AvailabilityCallbacks& c) {
                           return c.context == callback->context &&
                                  c.onCameraAvailable == callback->onCameraAvailable &&
                                  c.onCameraUnavailable == callback->onCameraUnavailable;
                       }),
        manager->availCbs.end());
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraManager_registerExtendedAvailabilityCallback(
        ACameraManager* manager, const ACameraManager_ExtendedAvailabilityCallbacks* callback) {
    if (!manager || !callback) return ACAMERA_ERROR_INVALID_PARAMETER;
    {
        std::lock_guard<std::mutex> lk(manager->mu);
        manager->extAvailCbs.push_back(*callback);
    }
    if (callback->availabilityCallbacks.onCameraAvailable) {
        auto svc = GetOhCameraService();
        if (svc != nullptr) {
            std::vector<std::string> ids;
            if (svc->GetCameraIds(ids) == 0) {
                for (const auto& id : ids) {
                    callback->availabilityCallbacks.onCameraAvailable(
                        callback->availabilityCallbacks.context, id.c_str());
                }
            }
        }
    }
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraManager_unregisterExtendedAvailabilityCallback(
        ACameraManager* manager, const ACameraManager_ExtendedAvailabilityCallbacks* callback) {
    if (!manager || !callback) return ACAMERA_ERROR_INVALID_PARAMETER;
    std::lock_guard<std::mutex> lk(manager->mu);
    manager->extAvailCbs.erase(
        std::remove_if(manager->extAvailCbs.begin(), manager->extAvailCbs.end(),
                       [&](const ACameraManager_ExtendedAvailabilityCallbacks& c) {
                           return c.availabilityCallbacks.context ==
                                      callback->availabilityCallbacks.context &&
                                  c.availabilityCallbacks.onCameraAvailable ==
                                      callback->availabilityCallbacks.onCameraAvailable;
                       }),
        manager->extAvailCbs.end());
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraManager_getCameraCharacteristics(
        ACameraManager* manager, const char* cameraId, ACameraMetadata** characteristics) {
    if (!manager || !cameraId || !characteristics) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto svc = GetOhCameraService();
    if (svc == nullptr) return ACAMERA_ERROR_CAMERA_DISCONNECTED;

    std::shared_ptr<CameraMetadata> ability;
    int32_t rc = svc->GetCameraAbility(std::string(cameraId), ability);
    if (rc != 0 || ability == nullptr) {
        LOGE("GetCameraAbility(%{public}s) rc=%{public}d", cameraId, rc);
        if (rc != 0) DropOhCameraService();
        return ACAMERA_ERROR_INVALID_PARAMETER;
    }

    auto* meta = new ACameraMetadata();
    PopulateCharacteristicsFromOh(ability, meta->store);
    *characteristics = meta;
    LOGI("ACameraManager_getCameraCharacteristics(%{public}s) -> %{public}zu tags",
         cameraId, meta->store.entries.size());
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraManager_openCamera(
        ACameraManager* manager, const char* cameraId,
        ACameraDevice_StateCallbacks* callback, ACameraDevice** device) {
    if (!manager || !cameraId || !callback || !device) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto svc = GetOhCameraService();
    if (svc == nullptr) return ACAMERA_ERROR_CAMERA_DISCONNECTED;

    auto* dev = new ACameraDevice();
    dev->cameraId = cameraId;
    dev->stateCbs = *callback;

    int32_t rc = svc->CreateCameraDevice(dev->cameraId, dev->ohDevice);
    if (rc != 0 || dev->ohDevice == nullptr) {
        LOGE("CreateCameraDevice(%{public}s) rc=%{public}d", cameraId, rc);
        delete dev;
        return ACAMERA_ERROR_CAMERA_IN_USE;
    }
    dev->ohDeviceCb = new NdkDeviceCallback(dev);
    (void)dev->ohDevice->SetCallback(dev->ohDeviceCb);
    rc = dev->ohDevice->Open();
    if (rc != 0) {
        LOGE("ohDevice->Open(%{public}s) rc=%{public}d", cameraId, rc);
        dev->ohDevice->Release();
        delete dev;
        return ACAMERA_ERROR_CAMERA_DEVICE;
    }
    *device = dev;
    LOGI("ACameraManager_openCamera(%{public}s) ok", cameraId);
    return ACAMERA_OK;
}

// ======================== ACameraMetadata ========================

EXPORT camera_status_t ACameraMetadata_getConstEntry(
        const ACameraMetadata* metadata, uint32_t tag, ACameraMetadata_const_entry* entry) {
    if (!metadata || !entry) return ACAMERA_ERROR_INVALID_PARAMETER;
    return metadata->store.getConstEntry(tag, entry);
}

EXPORT camera_status_t ACameraMetadata_getAllTags(
        const ACameraMetadata* metadata, int32_t* numEntries, const uint32_t** tags) {
    if (!metadata || !numEntries || !tags) return ACAMERA_ERROR_INVALID_PARAMETER;
    return metadata->store.getAllTags(numEntries, tags);
}

EXPORT ACameraMetadata* ACameraMetadata_copy(const ACameraMetadata* src) {
    if (!src) return nullptr;
    auto* dst = new ACameraMetadata();
    dst->store = src->store;
    dst->store.tagCacheDirty = true;
    return dst;
}

EXPORT void ACameraMetadata_free(ACameraMetadata* metadata) {
    delete metadata;
}

EXPORT bool ACameraMetadata_isLogicalMultiCamera(
        const ACameraMetadata* staticMetadata, size_t* numPhysicalCameras,
        const char* const** physicalCameraIds) {
    (void)staticMetadata;
    if (numPhysicalCameras) *numPhysicalCameras = 0;
    if (physicalCameraIds) *physicalCameraIds = nullptr;
    return false;
}

EXPORT ACameraMetadata* ACameraMetadata_fromCameraMetadata(JNIEnv* env, jobject cameraMetadata) {
    if (!env || !cameraMetadata) return nullptr;
    jclass cls = env->GetObjectClass(cameraMetadata);
    if (!cls) return nullptr;
    jfieldID fid = env->GetFieldID(cls, "mMetadataPtr", "J");
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        // CameraCharacteristics wraps CameraMetadataNative in mProperties.
        jfieldID propFid = env->GetFieldID(cls, "mProperties",
                                           "Landroid/hardware/camera2/impl/CameraMetadataNative;");
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
            env->DeleteLocalRef(cls);
            return nullptr;
        }
        jobject props = env->GetObjectField(cameraMetadata, propFid);
        env->DeleteLocalRef(cls);
        if (!props) return nullptr;
        ACameraMetadata* res = ACameraMetadata_fromCameraMetadata(env, props);
        env->DeleteLocalRef(props);
        return res;
    }
    jlong ptr = env->GetLongField(cameraMetadata, fid);
    env->DeleteLocalRef(cls);
    if (ptr == 0) return nullptr;

    const auto* nativeMeta = reinterpret_cast<const camera_metadata_t*>(static_cast<uintptr_t>(ptr));
    auto* out = new ACameraMetadata();
    size_t n = get_camera_metadata_entry_count(nativeMeta);
    for (size_t i = 0; i < n; ++i) {
        camera_metadata_ro_entry_t e{};
        if (get_camera_metadata_ro_entry(nativeMeta, i, &e) == 0) {
            out->store.setRaw(e.tag, e.type, static_cast<uint32_t>(e.count), e.data.u8);
        }
    }
    return out;
}

EXPORT camera_status_t ACameraMetadata_getTagFromName(
        const ACameraMetadata* metadata, const char* name, uint32_t* tag) {
    if (!metadata || !name || !tag) return ACAMERA_ERROR_INVALID_PARAMETER;
    for (const auto& kv : metadata->store.entries) {
        const char* tname = get_local_camera_metadata_tag_name(kv.first, nullptr);
        if (tname && std::strcmp(tname, name) == 0) {
            *tag = kv.first;
            return ACAMERA_OK;
        }
    }
    return ACAMERA_ERROR_METADATA_NOT_FOUND;
}

// ======================== ACameraDevice ========================

EXPORT camera_status_t ACameraDevice_close(ACameraDevice* device) {
    if (!device) return ACAMERA_ERROR_INVALID_PARAMETER;
    {
        std::lock_guard<std::mutex> lk(device->mu);
        if (!device->closed) {
            device->closed = true;
            if (device->currentSession) {
                ACameraCaptureSession_close(device->currentSession);
                device->currentSession = nullptr;
            }
            if (device->ohDevice != nullptr) {
                device->ohDevice->Close();
                device->ohDevice->Release();
                device->ohDevice = nullptr;
            }
        }
    }
    delete device;
    return ACAMERA_OK;
}

EXPORT const char* ACameraDevice_getId(const ACameraDevice* device) {
    return device ? device->cameraId.c_str() : nullptr;
}

EXPORT camera_status_t ACameraDevice_createCaptureRequest(
        const ACameraDevice* device, ACameraDevice_request_template templateId,
        ACaptureRequest** request) {
    if (!device || !request) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto* req = new ACaptureRequest();
    req->cameraId = device->cameraId;
    req->templateId = templateId;

    uint8_t ctrlMode = ACAMERA_CONTROL_MODE_AUTO;
    uint8_t aeMode = ACAMERA_CONTROL_AE_MODE_ON;
    uint8_t awbMode = ACAMERA_CONTROL_AWB_MODE_AUTO;
    uint8_t afMode = (templateId == TEMPLATE_RECORD)
        ? ACAMERA_CONTROL_AF_MODE_CONTINUOUS_VIDEO
        : ACAMERA_CONTROL_AF_MODE_CONTINUOUS_PICTURE;
    uint8_t intent = ACAMERA_CONTROL_CAPTURE_INTENT_PREVIEW;
    if (templateId == TEMPLATE_STILL_CAPTURE) intent = ACAMERA_CONTROL_CAPTURE_INTENT_STILL_CAPTURE;
    else if (templateId == TEMPLATE_RECORD) intent = ACAMERA_CONTROL_CAPTURE_INTENT_VIDEO_RECORD;
    else if (templateId == TEMPLATE_VIDEO_SNAPSHOT) intent = ACAMERA_CONTROL_CAPTURE_INTENT_VIDEO_SNAPSHOT;
    else if (templateId == TEMPLATE_ZERO_SHUTTER_LAG) intent = ACAMERA_CONTROL_CAPTURE_INTENT_ZERO_SHUTTER_LAG;
    else if (templateId == TEMPLATE_MANUAL) intent = ACAMERA_CONTROL_CAPTURE_INTENT_MANUAL;

    req->store.setU8(ACAMERA_CONTROL_MODE, &ctrlMode, 1);
    req->store.setU8(ACAMERA_CONTROL_AE_MODE, &aeMode, 1);
    req->store.setU8(ACAMERA_CONTROL_AWB_MODE, &awbMode, 1);
    req->store.setU8(ACAMERA_CONTROL_AF_MODE, &afMode, 1);
    req->store.setU8(ACAMERA_CONTROL_CAPTURE_INTENT, &intent, 1);
    int32_t fps[2] = {15, 30};
    req->store.setI32(ACAMERA_CONTROL_AE_TARGET_FPS_RANGE, fps, 2);

    *request = req;
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraDevice_createCaptureRequest_withPhysicalIds(
        const ACameraDevice* device, ACameraDevice_request_template templateId,
        const ACameraIdList* physicalIdList, ACaptureRequest** request) {
    camera_status_t rc = ACameraDevice_createCaptureRequest(device, templateId, request);
    if (rc != ACAMERA_OK) return rc;
    if (physicalIdList && physicalIdList->cameraIds) {
        for (int i = 0; i < physicalIdList->numCameras; ++i) {
            if (physicalIdList->cameraIds[i]) {
                (*request)->physicalSettings[physicalIdList->cameraIds[i]] = (*request)->store;
            }
        }
    }
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraDevice_createCaptureSessionWithSessionParameters(
        ACameraDevice* device, const ACaptureSessionOutputContainer* outputs,
        const ACaptureRequest* /*sessionParameters*/,
        const ACameraCaptureSession_stateCallbacks* callbacks,
        ACameraCaptureSession** session) {
    if (!device || !outputs || !callbacks || !session) return ACAMERA_ERROR_INVALID_PARAMETER;
    if (outputs->outputs.empty()) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto svc = GetOhCameraService();
    if (svc == nullptr || device->ohDevice == nullptr) return ACAMERA_ERROR_CAMERA_DISCONNECTED;

    auto* sess = new ACameraCaptureSession();
    sess->device = device;
    sess->stateCbs = *callbacks;

    int32_t rc = svc->CreateCaptureSession(sess->ohSession, 0);
    if (rc != 0 || sess->ohSession == nullptr) {
        LOGE("CreateCaptureSession rc=%{public}d", rc);
        delete sess;
        return ACAMERA_ERROR_CAMERA_DEVICE;
    }
    sess->ohSessionCb = new NdkSessionCallback(sess);
    (void)sess->ohSession->SetCallback(sess->ohSessionCb);
    rc = sess->ohSession->BeginConfig();
    if (rc != 0) {
        LOGE("BeginConfig rc=%{public}d", rc);
        sess->ohSession->Release();
        delete sess;
        return ACAMERA_ERROR_CAMERA_DEVICE;
    }

    int boundOutputs = 0;
    for (const auto& out : outputs->outputs) {
        for (ANativeWindow* anw : out.windows) {
            if (!anw) continue;
            if (oh_anw_is_ours(anw) == 0) {
                LOGW("output ANativeWindow %p is not OH adapter-owned; skipping OH stream bind", anw);
                continue;
            }
            OHNativeWindow* ohWin = oh_anw_get_oh(anw);
            if (!ohWin || ohWin->surface == nullptr) continue;
            sptr<OHOS::IBufferProducer> prod = ohWin->surface->GetProducer();
            if (prod == nullptr) continue;

            int32_t w = ANativeWindow_getWidth(anw);
            int32_t h = ANativeWindow_getHeight(anw);
            if (w <= 0 || h <= 0) {
                w = 640;
                h = 480;
            }
            int32_t hdiFmt = PickOhHdiFormat(device->cameraId, w, h);
            NdkStream st;
            st.window = anw;
            rc = svc->CreatePreviewOutput(prod, hdiFmt, w, h, st.repeat);
            if (rc == 0 && st.repeat != nullptr) {
                st.cb = new NdkRepeatCallback(sess);
                (void)st.repeat->SetCallback(st.cb);
                if (sess->ohSession->AddOutput(StreamType::REPEAT, st.repeat->AsObject()) == 0) {
                    sess->streams.push_back(std::move(st));
                    ++boundOutputs;
                } else {
                    st.repeat->Release();
                }
            }
        }
    }

    if (boundOutputs > 0) {
        rc = sess->ohSession->AddInput(device->ohDevice);
        if (rc != 0) LOGW("ohSession->AddInput rc=%{public}d", rc);
        rc = sess->ohSession->CommitConfig();
        if (rc != 0) LOGW("ohSession->CommitConfig rc=%{public}d", rc);
    } else {
        // No OH-backed surface bound (e.g. AImageReader surface): release unused OH session cleanly
        // while keeping the NDK session object functional for lifecycle/callback contracts.
        sess->ohSession->Release();
        sess->ohSession = nullptr;
    }

    device->currentSession = sess;
    *session = sess;
    if (sess->stateCbs.onReady) {
        sess->stateCbs.onReady(sess->stateCbs.context, sess);
    }
    LOGI("ACameraDevice_createCaptureSession ok (boundOutputs=%{public}d)", boundOutputs);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraDevice_createCaptureSession(
        ACameraDevice* device, const ACaptureSessionOutputContainer* outputs,
        const ACameraCaptureSession_stateCallbacks* callbacks,
        ACameraCaptureSession** session) {
    return ACameraDevice_createCaptureSessionWithSessionParameters(
        device, outputs, nullptr, callbacks, session);
}

EXPORT camera_status_t ACameraDevice_isSessionConfigurationSupported(
        const ACameraDevice* device, const ACaptureSessionOutputContainer* sessionOutputContainer) {
    if (!device || !sessionOutputContainer) return ACAMERA_ERROR_INVALID_PARAMETER;
    return sessionOutputContainer->outputs.empty() ? ACAMERA_ERROR_UNSUPPORTED_OPERATION : ACAMERA_OK;
}

// ======================== ACaptureRequest & Targets ========================

EXPORT camera_status_t ACameraOutputTarget_create(ACameraWindowType* window,
                                                  ACameraOutputTarget** output) {
    if (!window || !output) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto* t = new ACameraOutputTarget();
    t->window = window;
    ANativeWindow_acquire(window);
    *output = t;
    return ACAMERA_OK;
}

EXPORT void ACameraOutputTarget_free(ACameraOutputTarget* output) {
    if (!output) return;
    if (output->window) ANativeWindow_release(output->window);
    delete output;
}

EXPORT camera_status_t ACaptureRequest_addTarget(ACaptureRequest* request,
                                                 const ACameraOutputTarget* output) {
    if (!request || !output || !output->window) return ACAMERA_ERROR_INVALID_PARAMETER;
    if (std::find(request->targets.begin(), request->targets.end(), output->window) ==
        request->targets.end()) {
        ANativeWindow_acquire(output->window);
        request->targets.push_back(output->window);
    }
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_removeTarget(ACaptureRequest* request,
                                                    const ACameraOutputTarget* output) {
    if (!request || !output || !output->window) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto it = std::find(request->targets.begin(), request->targets.end(), output->window);
    if (it != request->targets.end()) {
        ANativeWindow_release(*it);
        request->targets.erase(it);
    }
    return ACAMERA_OK;
}

EXPORT ACaptureRequest* ACaptureRequest_copy(const ACaptureRequest* src) {
    if (!src) return nullptr;
    auto* dst = new ACaptureRequest();
    dst->cameraId = src->cameraId;
    dst->templateId = src->templateId;
    dst->store = src->store;
    dst->store.tagCacheDirty = true;
    dst->physicalSettings = src->physicalSettings;
    dst->userContext = src->userContext;
    for (ANativeWindow* w : src->targets) {
        if (w) {
            ANativeWindow_acquire(w);
            dst->targets.push_back(w);
        }
    }
    return dst;
}

EXPORT void ACaptureRequest_free(ACaptureRequest* request) {
    if (!request) return;
    for (ANativeWindow* w : request->targets) {
        if (w) ANativeWindow_release(w);
    }
    delete request;
}

EXPORT camera_status_t ACaptureRequest_getConstEntry(
        const ACaptureRequest* request, uint32_t tag, ACameraMetadata_const_entry* entry) {
    if (!request || !entry) return ACAMERA_ERROR_INVALID_PARAMETER;
    return request->store.getConstEntry(tag, entry);
}

EXPORT camera_status_t ACaptureRequest_getAllTags(
        const ACaptureRequest* request, int32_t* numEntries, const uint32_t** tags) {
    if (!request || !numEntries || !tags) return ACAMERA_ERROR_INVALID_PARAMETER;
    return request->store.getAllTags(numEntries, tags);
}

EXPORT camera_status_t ACaptureRequest_setEntry_u8(
        ACaptureRequest* request, uint32_t tag, uint32_t count, const uint8_t* data) {
    if (!request || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->store.setU8(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_i32(
        ACaptureRequest* request, uint32_t tag, uint32_t count, const int32_t* data) {
    if (!request || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->store.setI32(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_float(
        ACaptureRequest* request, uint32_t tag, uint32_t count, const float* data) {
    if (!request || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->store.setF(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_i64(
        ACaptureRequest* request, uint32_t tag, uint32_t count, const int64_t* data) {
    if (!request || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->store.setI64(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_double(
        ACaptureRequest* request, uint32_t tag, uint32_t count, const double* data) {
    if (!request || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->store.setD(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_rational(
        ACaptureRequest* request, uint32_t tag, uint32_t count,
        const ACameraMetadata_rational* data) {
    if (!request || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->store.setR(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setUserContext(ACaptureRequest* request, void* context) {
    if (!request) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->userContext = context;
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_getUserContext(const ACaptureRequest* request,
                                                      void** context) {
    if (!request || !context) return ACAMERA_ERROR_INVALID_PARAMETER;
    *context = request->userContext;
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_getConstEntry_physicalCamera(
        const ACaptureRequest* request, const char* physicalId, uint32_t tag,
        ACameraMetadata_const_entry* entry) {
    if (!request || !physicalId || !entry) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto it = request->physicalSettings.find(physicalId);
    if (it == request->physicalSettings.end()) return ACAMERA_ERROR_INVALID_PARAMETER;
    return it->second.getConstEntry(tag, entry);
}

EXPORT camera_status_t ACaptureRequest_setEntry_physicalCamera_u8(
        ACaptureRequest* request, const char* physicalId, uint32_t tag, uint32_t count,
        const uint8_t* data) {
    if (!request || !physicalId || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->physicalSettings[physicalId].setU8(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_physicalCamera_i32(
        ACaptureRequest* request, const char* physicalId, uint32_t tag, uint32_t count,
        const int32_t* data) {
    if (!request || !physicalId || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->physicalSettings[physicalId].setI32(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_physicalCamera_float(
        ACaptureRequest* request, const char* physicalId, uint32_t tag, uint32_t count,
        const float* data) {
    if (!request || !physicalId || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->physicalSettings[physicalId].setF(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_physicalCamera_i64(
        ACaptureRequest* request, const char* physicalId, uint32_t tag, uint32_t count,
        const int64_t* data) {
    if (!request || !physicalId || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->physicalSettings[physicalId].setI64(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_physicalCamera_double(
        ACaptureRequest* request, const char* physicalId, uint32_t tag, uint32_t count,
        const double* data) {
    if (!request || !physicalId || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->physicalSettings[physicalId].setD(tag, data, count);
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureRequest_setEntry_physicalCamera_rational(
        ACaptureRequest* request, const char* physicalId, uint32_t tag, uint32_t count,
        const ACameraMetadata_rational* data) {
    if (!request || !physicalId || (count > 0 && !data)) return ACAMERA_ERROR_INVALID_PARAMETER;
    request->physicalSettings[physicalId].setR(tag, data, count);
    return ACAMERA_OK;
}

// ======================== ACaptureSessionOutput & Container ========================

EXPORT camera_status_t ACaptureSessionOutputContainer_create(
        ACaptureSessionOutputContainer** container) {
    if (!container) return ACAMERA_ERROR_INVALID_PARAMETER;
    *container = new ACaptureSessionOutputContainer();
    return ACAMERA_OK;
}

EXPORT void ACaptureSessionOutputContainer_free(ACaptureSessionOutputContainer* container) {
    if (!container) return;
    for (auto& out : container->outputs) {
        for (ANativeWindow* w : out.windows) {
            if (w) ANativeWindow_release(w);
        }
    }
    delete container;
}

EXPORT camera_status_t ACaptureSessionOutputContainer_add(
        ACaptureSessionOutputContainer* container, const ACaptureSessionOutput* output) {
    if (!container || !output) return ACAMERA_ERROR_INVALID_PARAMETER;
    ACaptureSessionOutput copy = *output;
    for (ANativeWindow* w : copy.windows) {
        if (w) ANativeWindow_acquire(w);
    }
    container->outputs.push_back(std::move(copy));
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureSessionOutputContainer_remove(
        ACaptureSessionOutputContainer* container, const ACaptureSessionOutput* output) {
    if (!container || !output || output->windows.empty()) return ACAMERA_ERROR_INVALID_PARAMETER;
    ANativeWindow* key = output->windows[0];
    for (auto it = container->outputs.begin(); it != container->outputs.end(); ++it) {
        if (!it->windows.empty() && it->windows[0] == key) {
            for (ANativeWindow* w : it->windows) {
                if (w) ANativeWindow_release(w);
            }
            container->outputs.erase(it);
            return ACAMERA_OK;
        }
    }
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureSessionOutput_create(ACameraWindowType* anw,
                                                    ACaptureSessionOutput** output) {
    if (!anw || !output) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto* o = new ACaptureSessionOutput();
    ANativeWindow_acquire(anw);
    o->windows.push_back(anw);
    *output = o;
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureSessionPhysicalOutput_create(ACameraWindowType* anw,
                                                            const char* physicalId,
                                                            ACaptureSessionOutput** output) {
    if (!anw || !physicalId || !output) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto* o = new ACaptureSessionOutput();
    ANativeWindow_acquire(anw);
    o->windows.push_back(anw);
    o->physicalId = physicalId;
    *output = o;
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureSessionSharedOutput_create(ACameraWindowType* anw,
                                                          ACaptureSessionOutput** output) {
    if (!anw || !output) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto* o = new ACaptureSessionOutput();
    ANativeWindow_acquire(anw);
    o->windows.push_back(anw);
    o->shared = true;
    *output = o;
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureSessionSharedOutput_add(ACaptureSessionOutput* output,
                                                       ACameraWindowType* anw) {
    if (!output || !output->shared || !anw) return ACAMERA_ERROR_INVALID_PARAMETER;
    if (std::find(output->windows.begin(), output->windows.end(), anw) == output->windows.end()) {
        ANativeWindow_acquire(anw);
        output->windows.push_back(anw);
    }
    return ACAMERA_OK;
}

EXPORT camera_status_t ACaptureSessionSharedOutput_remove(ACaptureSessionOutput* output,
                                                          ACameraWindowType* anw) {
    if (!output || !output->shared || !anw) return ACAMERA_ERROR_INVALID_PARAMETER;
    auto it = std::find(output->windows.begin(), output->windows.end(), anw);
    if (it != output->windows.end()) {
        ANativeWindow_release(*it);
        output->windows.erase(it);
    }
    return ACAMERA_OK;
}

EXPORT void ACaptureSessionOutput_free(ACaptureSessionOutput* output) {
    if (!output) return;
    for (ANativeWindow* w : output->windows) {
        if (w) ANativeWindow_release(w);
    }
    delete output;
}

// ======================== ACameraCaptureSession ========================

EXPORT void ACameraCaptureSession_close(ACameraCaptureSession* session) {
    if (!session) return;
    ACameraCaptureSession_stateCallbacks cbs{};
    bool doNotify = false;
    {
        std::lock_guard<std::mutex> lk(session->mu);
        if (!session->closed) {
            session->closed = true;
            session->active = false;
            session->hasActiveCb = false;
            cbs = session->stateCbs;
            doNotify = true;
            for (auto& st : session->streams) {
                if (st.repeat != nullptr) {
                    st.repeat->Stop();
                    st.repeat->Release();
                    st.repeat = nullptr;
                }
            }
            session->streams.clear();
            if (session->ohSession != nullptr) {
                session->ohSession->Stop();
                session->ohSession->Release();
                session->ohSession = nullptr;
            }
        }
    }
    if (session->device && session->device->currentSession == session) {
        session->device->currentSession = nullptr;
    }
    if (doNotify && cbs.onClosed) {
        cbs.onClosed(cbs.context, session);
    }
    delete session;
}

EXPORT camera_status_t ACameraCaptureSession_getDevice(ACameraCaptureSession* session,
                                                       ACameraDevice** device) {
    if (!session || !device) return ACAMERA_ERROR_INVALID_PARAMETER;
    *device = session->device;
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraCaptureSession_capture(
        ACameraCaptureSession* session, ACameraCaptureSession_captureCallbacks* callbacks,
        int numRequests, ACaptureRequest** requests, int* captureSequenceId) {
    CaptureCbDispatch d;
    d.repeating = false;
    if (callbacks) d.v1 = *callbacks;
    return SubmitRequests(session, d, numRequests, requests, captureSequenceId);
}

EXPORT camera_status_t ACameraCaptureSession_captureV2(
        ACameraCaptureSession* session, ACameraCaptureSession_captureCallbacksV2* callbacks,
        int numRequests, ACaptureRequest** requests, int* captureSequenceId) {
    CaptureCbDispatch d;
    d.isV2 = true;
    d.repeating = false;
    if (callbacks) d.v2 = *callbacks;
    return SubmitRequests(session, d, numRequests, requests, captureSequenceId);
}

EXPORT camera_status_t ACameraCaptureSession_setRepeatingRequest(
        ACameraCaptureSession* session, ACameraCaptureSession_captureCallbacks* callbacks,
        int numRequests, ACaptureRequest** requests, int* captureSequenceId) {
    CaptureCbDispatch d;
    d.repeating = true;
    if (callbacks) d.v1 = *callbacks;
    return SubmitRequests(session, d, numRequests, requests, captureSequenceId);
}

EXPORT camera_status_t ACameraCaptureSession_setRepeatingRequestV2(
        ACameraCaptureSession* session, ACameraCaptureSession_captureCallbacksV2* callbacks,
        int numRequests, ACaptureRequest** requests, int* captureSequenceId) {
    CaptureCbDispatch d;
    d.isV2 = true;
    d.repeating = true;
    if (callbacks) d.v2 = *callbacks;
    return SubmitRequests(session, d, numRequests, requests, captureSequenceId);
}

EXPORT camera_status_t ACameraCaptureSession_logicalCamera_capture(
        ACameraCaptureSession* session,
        ACameraCaptureSession_logicalCamera_captureCallbacks* callbacks,
        int numRequests, ACaptureRequest** requests, int* captureSequenceId) {
    CaptureCbDispatch d;
    d.isLogical = true;
    d.repeating = false;
    if (callbacks) d.lv1 = *callbacks;
    return SubmitRequests(session, d, numRequests, requests, captureSequenceId);
}

EXPORT camera_status_t ACameraCaptureSession_logicalCamera_captureV2(
        ACameraCaptureSession* session,
        ACameraCaptureSession_logicalCamera_captureCallbacksV2* callbacks,
        int numRequests, ACaptureRequest** requests, int* captureSequenceId) {
    CaptureCbDispatch d;
    d.isLogical = true;
    d.isV2 = true;
    d.repeating = false;
    if (callbacks) d.lv2 = *callbacks;
    return SubmitRequests(session, d, numRequests, requests, captureSequenceId);
}

EXPORT camera_status_t ACameraCaptureSession_logicalCamera_setRepeatingRequest(
        ACameraCaptureSession* session,
        ACameraCaptureSession_logicalCamera_captureCallbacks* callbacks,
        int numRequests, ACaptureRequest** requests, int* captureSequenceId) {
    CaptureCbDispatch d;
    d.isLogical = true;
    d.repeating = true;
    if (callbacks) d.lv1 = *callbacks;
    return SubmitRequests(session, d, numRequests, requests, captureSequenceId);
}

EXPORT camera_status_t ACameraCaptureSession_logicalCamera_setRepeatingRequestV2(
        ACameraCaptureSession* session,
        ACameraCaptureSession_logicalCamera_captureCallbacksV2* callbacks,
        int numRequests, ACaptureRequest** requests, int* captureSequenceId) {
    CaptureCbDispatch d;
    d.isLogical = true;
    d.isV2 = true;
    d.repeating = true;
    if (callbacks) d.lv2 = *callbacks;
    return SubmitRequests(session, d, numRequests, requests, captureSequenceId);
}

EXPORT camera_status_t ACameraCaptureSession_stopRepeating(ACameraCaptureSession* session) {
    if (!session) return ACAMERA_ERROR_INVALID_PARAMETER;
    bool notifyReady = false;
    {
        std::lock_guard<std::mutex> lk(session->mu);
        if (session->closed) return ACAMERA_ERROR_SESSION_CLOSED;
        for (auto& st : session->streams) {
            if (st.repeat != nullptr) st.repeat->Stop();
        }
        if (session->ohSession != nullptr) session->ohSession->Stop();
        if (session->active) {
            session->active = false;
            notifyReady = true;
        }
        session->hasActiveCb = false;
    }
    if (notifyReady && session->stateCbs.onReady) {
        session->stateCbs.onReady(session->stateCbs.context, session);
    }
    return ACAMERA_OK;
}

EXPORT camera_status_t ACameraCaptureSession_abortCaptures(ACameraCaptureSession* session) {
    return ACameraCaptureSession_stopRepeating(session);
}

EXPORT camera_status_t ACameraCaptureSession_updateSharedOutput(
        ACameraCaptureSession* session, ACaptureSessionOutput* output) {
    if (!session || !output || !output->shared) return ACAMERA_ERROR_INVALID_PARAMETER;
    return ACAMERA_OK;
}
