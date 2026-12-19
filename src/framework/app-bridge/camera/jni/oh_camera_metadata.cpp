/*
 * oh_camera_metadata.cpp — OH camera ability -> JSON for the Java bridge.
 *
 * Every tag read here was checked against
 * drivers/interface/camera/metadata/include/camera_device_ability_items.h, and
 * the stream-configuration layout against CameraManager::ParseBasicCapability
 * in the OH camera client: OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS
 * is a flat int32 array of (format, width, height) TRIPLES whose format field
 * is the HDI camera_format_t, not the framework CameraFormat.  The mapping
 * between the two is CameraManager::metaToFwCameraFormat_; this file applies
 * the same mapping so the Java side sees framework CameraFormat values and
 * needs no knowledge of the HDI enum.
 *
 * Design: doc/design/core-service/camera_adapter_design.html ch5.5.
 */

#include "oh_camera_metadata.h"

#include <cinttypes>
#include <cstdio>
#include <string>
#include <vector>

#include "camera_device_ability_items.h"
#include "camera_metadata_operator.h"

// Logging face: LOG_DOMAIN is not optional here.  Every adapter JNI TU logs
// under OH_ADAPTER_DOMAIN_NATIVE so that the "-T Adapter_Native" switch reaches
// it; a TU that leaves LOG_DOMAIN at 0 is simply not observable (measured
// 2026-09-23: the first camera build produced no camera log line at all).
#include "oh_adapter_log_domains.h"

#ifdef LOG_TAG
#undef LOG_TAG
#endif
#ifdef LOG_DOMAIN
#undef LOG_DOMAIN
#endif
#define LOG_TAG "OH_CameraMeta"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "hilog/log.h"

#define LOGI(fmt, ...) HILOG_INFO(LOG_CORE, fmt, ##__VA_ARGS__)
#define LOGW(fmt, ...) HILOG_WARN(LOG_CORE, fmt, ##__VA_ARGS__)

namespace oh_adapter {
namespace {

using OHOS::Camera::CameraMetadata;

// Framework CameraFormat values (camera_output_capability.h), complete enum.
// What Android calls each of them, and whether this stage advertises it, is the
// Java side's decision (CameraCharacteristicsBuilder.androidFormatOf /
// advertised) -- this file only speaks OH.
constexpr int32_t FW_FORMAT_YCBCR_420_888 = 2;
constexpr int32_t FW_FORMAT_RGBA_8888 = 3;
constexpr int32_t FW_FORMAT_DNG = 4;
constexpr int32_t FW_FORMAT_DNG_XDRAW = 5;
constexpr int32_t FW_FORMAT_YUV_420_SP = 1003;
constexpr int32_t FW_FORMAT_NV12 = 1004;
constexpr int32_t FW_FORMAT_YUV_422_YUYV = 1005;
constexpr int32_t FW_FORMAT_YUV_422_UYVY = 1006;
constexpr int32_t FW_FORMAT_JPEG = 2000;
constexpr int32_t FW_FORMAT_YCBCR_P010 = 2001;
constexpr int32_t FW_FORMAT_YCRCB_P010 = 2002;
constexpr int32_t FW_FORMAT_HEIC = 2003;
constexpr int32_t FW_FORMAT_DEPTH_16 = 3000;
constexpr int32_t FW_FORMAT_DEPTH_32 = 3001;
constexpr int32_t FW_FORMAT_MJPEG = 3002;

// HDI camera_format_t -> framework CameraFormat.  This is OH's OWN mapping,
// CameraManager::metaToFwCameraFormat_, carried over in full rather than
// trimmed to the formats one board reports: the Java side then decides, from
// the framework format alone, what Android calls it (and whether this stage can
// serve it).  Complete as of weekly_20260302 -- 14 entries.
int32_t FwFormatOf(int32_t hdiFormat)
{
    switch (hdiFormat) {
        case OHOS_CAMERA_FORMAT_YCRCB_420_SP: return FW_FORMAT_YUV_420_SP;
        case OHOS_CAMERA_FORMAT_YCBCR_420_SP: return FW_FORMAT_NV12;
        case OHOS_CAMERA_FORMAT_YCBCR_420_888: return FW_FORMAT_YCBCR_420_888;
        case OHOS_CAMERA_FORMAT_RGBA_8888: return FW_FORMAT_RGBA_8888;
        case OHOS_CAMERA_FORMAT_JPEG: return FW_FORMAT_JPEG;
        case OHOS_CAMERA_FORMAT_YCBCR_P010: return FW_FORMAT_YCBCR_P010;
        case OHOS_CAMERA_FORMAT_YCRCB_P010: return FW_FORMAT_YCRCB_P010;
        case OHOS_CAMERA_FORMAT_422_YUYV: return FW_FORMAT_YUV_422_YUYV;
        case OHOS_CAMERA_FORMAT_422_UYVY: return FW_FORMAT_YUV_422_UYVY;
        case OHOS_CAMERA_FORMAT_DNG: return FW_FORMAT_DNG;
        case OHOS_CAMERA_FORMAT_DNG_XDRAW: return FW_FORMAT_DNG_XDRAW;
        case OHOS_CAMERA_FORMAT_HEIC: return FW_FORMAT_HEIC;
        case OHOS_CAMERA_FORMAT_DEPTH_16: return FW_FORMAT_DEPTH_16;
        case OHOS_CAMERA_FORMAT_DEPTH_32: return FW_FORMAT_DEPTH_32;
        case OHOS_CAMERA_FORMAT_MJPEG: return FW_FORMAT_MJPEG;
        default: return 0;
    }
}

// --- a minimal JSON writer: output only, fixed shape, no dependency ---------
class Json {
public:
    void Key(const char* k)
    {
        Comma();
        out_ += '"';
        out_ += k;
        out_ += "\":";
        needComma_ = false;
    }
    // Every emitter calls Comma() first, scalars included.  Leaving it out of
    // the scalar three is what produced "focusModes":[0123] instead of
    // [0,1,2,3] -- multi-element arrays silently fused into one wrong number
    // (2026-09-23; it also made a wrong camera.flash answer look correct).
    void Int(int64_t v)
    {
        Comma();
        char buf[32];
        (void)snprintf(buf, sizeof(buf), "%" PRId64, v);
        out_ += buf;
        needComma_ = true;
    }
    void Float(double v)
    {
        Comma();
        char buf[48];
        (void)snprintf(buf, sizeof(buf), "%.6g", v);
        out_ += buf;
        needComma_ = true;
    }
    void Bool(bool v)
    {
        Comma();
        out_ += v ? "true" : "false";
        needComma_ = true;
    }
    void ArrayBegin()
    {
        Comma();
        out_ += '[';
        needComma_ = false;
    }
    void ArrayEnd()
    {
        out_ += ']';
        needComma_ = true;
    }
    void ObjectBegin()
    {
        Comma();
        out_ += '{';
        needComma_ = false;
    }
    void ObjectEnd()
    {
        out_ += '}';
        needComma_ = true;
    }
    const std::string& Str() const { return out_; }

private:
    void Comma()
    {
        if (needComma_) {
            out_ += ',';
        }
    }
    std::string out_;
    bool needComma_ = false;
};

// --- typed metadata reads --------------------------------------------------
bool Find(const common_metadata_header_t* header, uint32_t tag, camera_metadata_item_t& item)
{
    return header != nullptr &&
           OHOS::Camera::FindCameraMetadataItem(header, tag, &item) == CAM_META_SUCCESS;
}

/**
 * Same as Find, but says so when the tag is not in this ability.  "Absent" was
 * the last silent branch in this file, and silence is what made a missing
 * focusModes indistinguishable from an empty one (2026-09-23).
 */
bool FindLoud(const common_metadata_header_t* header, uint32_t tag, camera_metadata_item_t& item,
              const char* key)
{
    if (Find(header, tag, item)) {
        return true;
    }
    LOGW("tag 0x%{public}x (%{public}s) absent from this ability", tag, key);
    return false;
}

/** Read one integral scalar, whatever integral META_TYPE it is stored as. */
bool ReadInt(const common_metadata_header_t* header, uint32_t tag, int64_t& out)
{
    camera_metadata_item_t item {};
    if (!Find(header, tag, item) || item.count == 0) {
        return false;
    }
    switch (item.data_type) {
        case META_TYPE_BYTE:   out = item.data.u8[0]; return true;
        case META_TYPE_INT32:  out = item.data.i32[0]; return true;
        case META_TYPE_UINT32: out = item.data.ui32[0]; return true;
        case META_TYPE_INT64:  out = item.data.i64[0]; return true;
        default:
            LOGW("tag 0x%{public}x has unexpected type %{public}u", tag, item.data_type);
            return false;
    }
}

/** Emit "key":[i32, i32, ...] for an int32 tag, at most `limit` entries. */
bool WriteI32Array(Json& j, const common_metadata_header_t* header, uint32_t tag, const char* key,
                   uint32_t limit)
{
    camera_metadata_item_t item {};
    if (!FindLoud(header, tag, item, key) || item.count == 0) {
        return false;
    }
    if (item.data_type != META_TYPE_INT32) {
        LOGW("tag 0x%{public}x present but type=%{public}u (expected INT32), not emitted",
             tag, item.data_type);
        return false;
    }
    uint32_t n = (limit == 0 || item.count < limit) ? item.count : limit;
    j.Key(key);
    j.ArrayBegin();
    for (uint32_t i = 0; i < n; ++i) {
        j.Int(item.data.i32[i]);
    }
    j.ArrayEnd();
    return true;
}

/**
 * Emit "key":[i, i, ...] for a tag that holds a list of small enum values.
 * OH stores those as BYTE arrays by convention (camera_metadata_item_info.h:
 * focusSupportiveModes / flashSupportiveModes are META_TYPE_BYTE), so a reader
 * that insists on INT32 silently returns nothing -- which is exactly how
 * camera.autofocus / camera.flash came out false on a device whose ability
 * lists both (measured 2026-09-23).  Accepts every integral storage.
 */
bool WriteIntListArray(Json& j, const common_metadata_header_t* header, uint32_t tag,
                       const char* key)
{
    camera_metadata_item_t item {};
    if (!FindLoud(header, tag, item, key) || item.count == 0) {
        return false;
    }
    if (item.data_type != META_TYPE_BYTE && item.data_type != META_TYPE_INT32 &&
        item.data_type != META_TYPE_UINT32) {
        // Never silent: a present-but-unexpected type is the failure mode that
        // costs a whole build/deploy round to notice.
        LOGW("tag 0x%{public}x present but type=%{public}u (not an integral list), not emitted",
             tag, item.data_type);
        return false;
    }
    j.Key(key);
    j.ArrayBegin();
    for (uint32_t i = 0; i < item.count; ++i) {
        switch (item.data_type) {
            case META_TYPE_BYTE:   j.Int(item.data.u8[i]); break;
            case META_TYPE_INT32:  j.Int(item.data.i32[i]); break;
            default:               j.Int(item.data.ui32[i]); break;
        }
    }
    j.ArrayEnd();
    return true;
}

/** Emit "key":[f, f, ...] for a float tag. */
bool WriteFloatArray(Json& j, const common_metadata_header_t* header, uint32_t tag,
                     const char* key, uint32_t limit)
{
    camera_metadata_item_t item {};
    if (!FindLoud(header, tag, item, key) || item.count == 0) {
        return false;
    }
    if (item.data_type != META_TYPE_FLOAT) {
        LOGW("tag 0x%{public}x present but type=%{public}u (expected FLOAT), not emitted",
             tag, item.data_type);
        return false;
    }
    uint32_t n = (limit == 0 || item.count < limit) ? item.count : limit;
    j.Key(key);
    j.ArrayBegin();
    for (uint32_t i = 0; i < n; ++i) {
        j.Float(item.data.f[i]);
    }
    j.ArrayEnd();
    return true;
}

/** Emit "key":[[min,max], ...] for an int32 tag holding consecutive pairs. */
bool WriteI32Pairs(Json& j, const common_metadata_header_t* header, uint32_t tag, const char* key)
{
    camera_metadata_item_t item {};
    if (!FindLoud(header, tag, item, key) || item.count < 2 ||
        item.data_type != META_TYPE_INT32) {
        return false;
    }
    j.Key(key);
    j.ArrayBegin();
    for (uint32_t i = 0; i + 1 < item.count; i += 2) {
        j.ArrayBegin();
        j.Int(item.data.i32[i]);
        j.Int(item.data.i32[i + 1]);
        j.ArrayEnd();
    }
    j.ArrayEnd();
    return true;
}

/**
 * Highest maximum frame rate OH reports for this camera
 * (OHOS_ABILITY_FPS_RANGES is a flat int32 array of min/max pairs; the OH
 * client reads it the same way when it builds VideoProfiles).  0 when absent,
 * which the Java side turns into an explicit PARTIAL note.
 */
int32_t MaxFps(const common_metadata_header_t* header)
{
    camera_metadata_item_t item {};
    if (!Find(header, OHOS_ABILITY_FPS_RANGES, item) || item.data_type != META_TYPE_INT32) {
        return 0;
    }
    int32_t best = 0;
    for (uint32_t i = 0; i + 1 < item.count; i += 2) {
        if (item.data.i32[i + 1] > best) {
            best = item.data.i32[i + 1];
        }
    }
    return best;
}

/** Emit "streams":[{format,w,h,fps}, ...] from the basic configurations. */
void WriteStreams(Json& j, const common_metadata_header_t* header)
{
    camera_metadata_item_t item {};
    if (!Find(header, OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS, item) ||
        item.data_type != META_TYPE_INT32) {
        LOGW("no OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS");
        return;
    }
    const uint32_t unitStep = 3;   // (format, width, height), ParseBasicCapability
    const int32_t fps = MaxFps(header);
    int kept = 0;
    int dropped = 0;
    j.Key("streams");
    j.ArrayBegin();
    for (uint32_t i = 0; i + unitStep - 1 < item.count; i += unitStep) {
        int32_t hdi = item.data.i32[i];
        int32_t fw = FwFormatOf(hdi);
        int32_t w = item.data.i32[i + 1];
        int32_t h = item.data.i32[i + 2];
        // WARN, not INFO: this one line is the whole evidence for "which
        // configurations the camera offered and what we made of them", and the
        // Adapter_Native switch defaults to W.
        LOGW("basic config: hdiFormat=%{public}d -> fwFormat=%{public}d %{public}dx%{public}d",
             hdi, fw, w, h);
        if (fw == 0 || w <= 0 || h <= 0) {
            ++dropped;
            continue;
        }
        j.ObjectBegin();
        j.Key("format");
        j.Int(fw);
        j.Key("w");
        j.Int(w);
        j.Key("h");
        j.Int(h);
        if (fps > 0) {
            j.Key("fps");
            j.Int(fps);
        }
        j.ObjectEnd();
        ++kept;
    }
    j.ArrayEnd();
    LOGW("streams: kept=%{public}d dropped=%{public}d maxFps=%{public}d", kept, dropped, fps);
}

}  // namespace

std::string CameraAbilityToJson(const std::shared_ptr<CameraMetadata>& ability)
{
    if (ability == nullptr) {
        LOGW("CameraAbilityToJson: null ability");
        return "{}";
    }
    const common_metadata_header_t* header = ability->get();
    if (header == nullptr) {
        LOGW("CameraAbilityToJson: ability carries no metadata header");
        return "{}";
    }

    Json j;
    j.ObjectBegin();

    int64_t v = 0;
    if (ReadInt(header, OHOS_ABILITY_CAMERA_POSITION, v)) {
        j.Key("position");
        j.Int(v);
    }
    if (ReadInt(header, OHOS_SENSOR_ORIENTATION, v)) {
        j.Key("sensorOrientation");
        j.Int(v);
    }
    if (ReadInt(header, OHOS_SENSOR_INFO_MAX_FRAME_DURATION, v)) {
        j.Key("maxFrameDurationNs");
        j.Int(v);
    }
    if (ReadInt(header, OHOS_ABILITY_FLASH_AVAILABLE, v)) {
        j.Key("flashAvailable");
        j.Bool(v != 0);
    }

    if (ReadInt(header, OHOS_ABILITY_CAMERA_CONNECTION_TYPE, v)) {
        j.Key("connectionType");
        j.Int(v);
    }

    // Focus / flash mode lists: what PackageManager's camera.autofocus and
    // camera.flash features are answered from (design 8.4).  Emitted raw, as
    // OH's own enum values -- the Android-side meaning is decided in Java.
    (void)WriteIntListArray(j, header, OHOS_ABILITY_FOCUS_MODES, "focusModes");
    (void)WriteIntListArray(j, header, OHOS_ABILITY_FLASH_MODES, "flashModes");

    // Geometry: active array is (x, y, w, h) on OH as on Android; pixel array
    // is (w, h).  Both are int32.
    (void)WriteI32Array(j, header, OHOS_SENSOR_INFO_ACTIVE_ARRAY_SIZE, "activeArray", 4);
    (void)WriteI32Array(j, header, OHOS_SENSOR_INFO_PIXEL_ARRAY_SIZE, "pixelArray", 2);
    (void)WriteFloatArray(j, header, OHOS_SENSOR_INFO_PHYSICAL_SIZE, "physicalSize", 2);
    (void)WriteI32Array(j, header, OHOS_SENSOR_INFO_SENSITIVITY_RANGE, "sensitivityRange", 2);
    (void)WriteFloatArray(j, header, OHOS_ABILITY_ZOOM_RATIO_RANGE, "zoomRatioRange", 2);

    // AE controls.
    (void)WriteI32Array(j, header, OHOS_CONTROL_AE_COMPENSATION_RANGE, "aeCompensationRange", 2);
    camera_metadata_item_t step {};
    if (Find(header, OHOS_CONTROL_AE_COMPENSATION_STEP, step) && step.count > 0 &&
        step.data_type == META_TYPE_RATIONAL) {
        j.Key("aeCompensationStep");
        j.ArrayBegin();
        j.Int(step.data.r[0].numerator);
        j.Int(step.data.r[0].denominator);
        j.ArrayEnd();
    }
    (void)WriteI32Pairs(j, header, OHOS_CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES,
                        "aeTargetFpsRanges");

    WriteStreams(j, header);

    j.ObjectEnd();
    // One line, the whole answer: which tags made it in and with what values.
    // Cheaper than another build round every time a field turns out missing.
    LOGW("ability JSON: %{public}s", j.Str().c_str());
    return j.Str();
}

}  // namespace oh_adapter
