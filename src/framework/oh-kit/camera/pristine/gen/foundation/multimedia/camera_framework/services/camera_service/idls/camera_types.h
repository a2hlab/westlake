/*
 * Copyright (c) 2025 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#ifndef OHOS_CAMERASTANDARD_CAMERATYPES_H
#define OHOS_CAMERASTANDARD_CAMERATYPES_H

#include <cstdbool>
#include <cstdint>
#include <vector>
#include <iremote_proxy.h>
#include <message_parcel.h>
#include <securec.h>
#include <string_ex.h>

namespace OHOS {
namespace CameraStandard {

enum class RestoreParamTypeOhos : int32_t {
    NO_NEED_RESTORE_PARAM_OHOS = 0,
    PERSISTENT_DEFAULT_PARAM_OHOS = 1,
    TRANSIENT_ACTIVE_PARAM_OHOS = 2,
};

enum class PrelaunchScanModeOhos : int32_t {
    NO_NEED_PRE_CAMERA = 0,
    PRE_CAMERA_NO_STREAM = 1,
    PRE_CAMERA_AND_RESTORE = 2,
};

struct EffectParam {
    int32_t skinSmoothLevel;
    int32_t faceSlender;
    int32_t skinTone;
    int32_t skinToneBright;
    int32_t eyeBigEyes;
    int32_t hairHairline;
    int32_t faceMakeUp;
    int32_t headShrink;
    int32_t noseSlender;
};

enum class PolicyType : int32_t {
    EDM = 0,
    PRIVACY = 1,
};

enum class CaptureSessionState : int32_t {
    SESSION_INIT = 0,
    SESSION_CONFIG_INPROGRESS = 1,
    SESSION_CONFIG_COMMITTED = 2,
    SESSION_RELEASED = 3,
    SESSION_STARTED = 4,
    SESSION_STATE_MAX = 5,
};

enum class MetadataObjectType : int32_t {
    INVALID = -1,
    FACE = 0,
    HUMAN_BODY = 1,
    CAT_FACE = 2,
    CAT_BODY = 3,
    DOG_FACE = 4,
    DOG_BODY = 5,
    SALIENT_DETECTION = 6,
    BAR_CODE_DETECTION = 7,
    BASE_FACE_DETECTION = 8,
    BASE_TRACKING_REGION = 9,
    HUMAN_HEAD = 10,
    TRACKING_MODE = 11,
    TRACKING_OBJECT_ID = 12,
    TIMESTAMP = 13,
    MAX_VALUE = TIMESTAMP,
};

enum class SketchStatus : int32_t {
    STOPED = 0,
    STARTED = 1,
    STOPPING = 2,
    STARTING = 3,
};

struct SketchStatusData {
    SketchStatus status;
    float sketchRatio;
    float offsetx;
    float offsety;
};

struct CaptureEndedInfoExt {
    int32_t streamId;
    int32_t frameCount;
    bool isDeferredVideoEnhancementAvailable;
    std::string videoId;
    uint32_t deferredVideoEnhanceFlag;
    std::string eisStartInfo;
    std::string cinemaKeyPts;
};

enum class StreamType : int32_t {
    CAPTURE = 1,
    REPEAT,
    METADATA,
    DEPTH,
    UNIFY_MOVIE,
};

enum class TorchStatus : int32_t {
    TORCH_STATUS_OFF = 0,
    TORCH_STATUS_ON,
    TORCH_STATUS_UNAVAILABLE,
};

enum class CallbackInvoker : int32_t {
    CAMERA_HOST = 1,
    APPLICATION,
};

enum class FoldStatus : int32_t {
    UNKNOWN_FOLD = 0,
    EXPAND,
    FOLDED,
    HALF_FOLD,
};

enum class PressureStatus : int32_t {
    SYSTEM_PRESSURE_NORMAL = 0,
    SYSTEM_PRESSURE_MILD,
    SYSTEM_PRESSURE_SEVERE,
    SYSTEM_PRESSURE_CRITICAL,
    SYSTEM_PRESSURE_SHUTDOWN,
};

enum class ControlCenterEffectType : int32_t {
    BEAUTY = 0,
    PORTRAIT,
    AUTO_FRAMING,
};

struct ControlCenterStatusInfo {
    ControlCenterEffectType effectType;
    bool isActive;
};

struct IpcVideoProfile {
    int32_t format;
    int32_t width;
    int32_t height;
    int32_t minFrameRate;
    int32_t maxFrameRate;
};

enum class VideoCodecType : int32_t {
    VIDEO_ENCODE_TYPE_AVC = 0,
    VIDEO_ENCODE_TYPE_HEVC,
};

struct Location {
    double latitude;
    double longitude;
    double altitude;
};

struct MovieSettings {
    VideoCodecType videoCodecType;
    int32_t rotation;
    bool isHasLocation;
    Location location;
    bool isBFrameEnabled;
    int32_t videoBitrate;
};

enum class OutputType : int32_t {
    PREVIEW = 0,
    PHOTO = 1,
    VIDEO = 2,
    MOVING_PHOTO = 3,
};

struct OutputInfo {
    OutputType type;
    int32_t minfps;
    int32_t maxfps;
    int32_t width;
    int32_t height;
};

struct ZoomInfo {
    float zoomValue;
    int32_t equivalentFocus;
    bool focusStatus;
    int32_t focusMode;
    int32_t videoStabilizationMode;
};

struct CaptureSessionInfo {
    int32_t sessionId;
    int32_t callerTokenId;
    std::string cameraId;
    int32_t position;
    int32_t sessionMode;
    std::vector<OutputInfo> outputInfos;
    int32_t colorSpace;
    ZoomInfo zoomInfo;
    bool sessionStatus;
};

struct CameraStatusData {
    std::string cameraId;
    int32_t cameraStatus;
    int32_t flashStatus;
};

struct dmDeviceInfo {
    std::string deviceName;
    int32_t deviceTypeId;
    std::string networkId;
};

struct CallerDeviceInfo {
    std::string deviceId;
    std::string deviceName;
};

struct SpectrumCallerInfo {
    std::string cameraId;
    int32_t userId;
};

ErrCode EffectParamBlockMarshalling(OHOS::MessageParcel &data, const EffectParam& dataBlock);

ErrCode EffectParamBlockUnmarshalling(OHOS::MessageParcel &data, EffectParam& dataBlock);

ErrCode SketchStatusDataBlockMarshalling(OHOS::MessageParcel &data, const SketchStatusData& dataBlock);

ErrCode SketchStatusDataBlockUnmarshalling(OHOS::MessageParcel &data, SketchStatusData& dataBlock);

ErrCode CaptureEndedInfoExtBlockMarshalling(OHOS::MessageParcel &data, const CaptureEndedInfoExt& dataBlock);

ErrCode CaptureEndedInfoExtBlockUnmarshalling(OHOS::MessageParcel &data, CaptureEndedInfoExt& dataBlock);

ErrCode ControlCenterStatusInfoBlockMarshalling(OHOS::MessageParcel &data, const ControlCenterStatusInfo& dataBlock);

ErrCode ControlCenterStatusInfoBlockUnmarshalling(OHOS::MessageParcel &data, ControlCenterStatusInfo& dataBlock);

ErrCode IpcVideoProfileBlockMarshalling(OHOS::MessageParcel &data, const IpcVideoProfile& dataBlock);

ErrCode IpcVideoProfileBlockUnmarshalling(OHOS::MessageParcel &data, IpcVideoProfile& dataBlock);

ErrCode LocationBlockMarshalling(OHOS::MessageParcel &data, const Location& dataBlock);

ErrCode LocationBlockUnmarshalling(OHOS::MessageParcel &data, Location& dataBlock);

ErrCode MovieSettingsBlockMarshalling(OHOS::MessageParcel &data, const MovieSettings& dataBlock);

ErrCode MovieSettingsBlockUnmarshalling(OHOS::MessageParcel &data, MovieSettings& dataBlock);

ErrCode OutputInfoBlockMarshalling(OHOS::MessageParcel &data, const OutputInfo& dataBlock);

ErrCode OutputInfoBlockUnmarshalling(OHOS::MessageParcel &data, OutputInfo& dataBlock);

ErrCode ZoomInfoBlockMarshalling(OHOS::MessageParcel &data, const ZoomInfo& dataBlock);

ErrCode ZoomInfoBlockUnmarshalling(OHOS::MessageParcel &data, ZoomInfo& dataBlock);

ErrCode CaptureSessionInfoBlockMarshalling(OHOS::MessageParcel &data, const CaptureSessionInfo& dataBlock);

ErrCode CaptureSessionInfoBlockUnmarshalling(OHOS::MessageParcel &data, CaptureSessionInfo& dataBlock);

ErrCode CameraStatusDataBlockMarshalling(OHOS::MessageParcel &data, const CameraStatusData& dataBlock);

ErrCode CameraStatusDataBlockUnmarshalling(OHOS::MessageParcel &data, CameraStatusData& dataBlock);

ErrCode dmDeviceInfoBlockMarshalling(OHOS::MessageParcel &data, const dmDeviceInfo& dataBlock);

ErrCode dmDeviceInfoBlockUnmarshalling(OHOS::MessageParcel &data, dmDeviceInfo& dataBlock);

ErrCode CallerDeviceInfoBlockMarshalling(OHOS::MessageParcel &data, const CallerDeviceInfo& dataBlock);

ErrCode CallerDeviceInfoBlockUnmarshalling(OHOS::MessageParcel &data, CallerDeviceInfo& dataBlock);

ErrCode SpectrumCallerInfoBlockMarshalling(OHOS::MessageParcel &data, const SpectrumCallerInfo& dataBlock);

ErrCode SpectrumCallerInfoBlockUnmarshalling(OHOS::MessageParcel &data, SpectrumCallerInfo& dataBlock);

} // namespace CameraStandard
} // namespace OHOS

#endif // OHOS_CAMERASTANDARD_CAMERATYPES_H

