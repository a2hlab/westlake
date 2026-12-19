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

#ifndef OHOS_CAMERASTANDARD_ICAPTURESESSION_H
#define OHOS_CAMERASTANDARD_ICAPTURESESSION_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_types.h"
#include "icamera_device_service.h"
#include "icamera_recorder.h"
#include "icamera_switch_session_callback.h"
#include "icapture_session_callback.h"
#include "icontrol_center_effect_status_callback.h"
#include "ipressure_status_callback.h"
#include "istream_common.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class ICaptureSessionIpcCode {
    COMMAND_BEGIN_CONFIG = 0,
    COMMAND_ADD_INPUT = 1,
    COMMAND_CAN_ADD_INPUT = 2,
    COMMAND_ADD_OUTPUT = 3,
    COMMAND_REMOVE_INPUT = 4,
    COMMAND_REMOVE_OUTPUT = 5,
    COMMAND_COMMIT_CONFIG = 6,
    COMMAND_START = 7,
    COMMAND_STOP = 8,
    COMMAND_RELEASE = 9,
    COMMAND_SET_CALLBACK = 10,
    COMMAND_SET_PRESSURE_CALLBACK = 11,
    COMMAND_GET_SESSION_STATE = 12,
    COMMAND_GET_ACTIVE_COLOR_SPACE = 13,
    COMMAND_SET_COLOR_SPACE = 14,
    COMMAND_SET_SMOOTH_ZOOM = 15,
    COMMAND_SET_FEATURE_MODE = 16,
    COMMAND_ENABLE_MOVING_PHOTO = 17,
    COMMAND_ENABLE_MOVING_PHOTO_MIRROR = 18,
    COMMAND_SET_PREVIEW_ROTATION = 19,
    COMMAND_UN_SET_CALLBACK = 20,
    COMMAND_UN_SET_PRESSURE_CALLBACK = 21,
    COMMAND_SET_COMMIT_CONFIG_FLAG = 22,
    COMMAND_SET_HAS_FITED_ROTATION = 23,
    COMMAND_CREATE_RECORDER = 24,
    COMMAND_ADD_MULTI_STREAM_OUTPUT = 25,
    COMMAND_REMOVE_MULTI_STREAM_OUTPUT = 26,
    COMMAND_GET_VIRTUAL_APERTURE_METADATA = 27,
    COMMAND_GET_VIRTUAL_APERTURE_VALUE = 28,
    COMMAND_SET_VIRTUAL_APERTURE_VALUE = 29,
    COMMAND_GET_BEAUTY_METADATA = 30,
    COMMAND_GET_BEAUTY_RANGE = 31,
    COMMAND_GET_BEAUTY_VALUE = 32,
    COMMAND_SET_BEAUTY_VALUE = 33,
    COMMAND_SET_CONTROL_CENTER_EFFECT_STATUS_CALLBACK = 34,
    COMMAND_UN_SET_CONTROL_CENTER_EFFECT_STATUS_CALLBACK = 35,
    COMMAND_ENABLE_KEY_FRAME_REPORT = 36,
    COMMAND_SET_XT_STYLE_STATUS = 37,
    COMMAND_SET_CAMERA_SWITCH_REQUEST_CALLBACK = 38,
    COMMAND_UN_SET_CAMERA_SWITCH_REQUEST_CALLBACK = 39,
    COMMAND_GET_COMPOSITION_STREAM = 40,
    COMMAND_GET_SENSOR_ROTATION_ONCE = 41,
    COMMAND_IS_AUTO_FRAMING_SUPPORTED = 42,
    COMMAND_GET_AUTO_FRAMING_STATUS = 43,
    COMMAND_ENABLE_AUTO_FRAMING = 44,
    COMMAND_GET_COLOR_EFFECTS_METADATA = 46,
    COMMAND_GET_COLOR_EFFECT = 47,
    COMMAND_SET_COLOR_EFFECT = 48,
};

class ICaptureSession : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.ICaptureSession");

    virtual ErrCode BeginConfig() = 0;

    virtual ErrCode AddInput(
        const sptr<ICameraDeviceService>& cameraDevice) = 0;

    virtual ErrCode CanAddInput(
        const sptr<ICameraDeviceService>& cameraDevice,
        bool& results) = 0;

    virtual ErrCode AddOutput(
        StreamType streamType,
        const sptr<IRemoteObject>& stream) = 0;

    virtual ErrCode RemoveInput(
        const sptr<ICameraDeviceService>& cameraDevice) = 0;

    virtual ErrCode RemoveOutput(
        StreamType streamType,
        const sptr<IRemoteObject>& stream) = 0;

    virtual ErrCode CommitConfig() = 0;

    virtual ErrCode Start() = 0;

    virtual ErrCode Stop() = 0;

    virtual ErrCode Release() = 0;

    virtual ErrCode SetCallback(
        const sptr<ICaptureSessionCallback>& callbackFunc) = 0;

    virtual ErrCode SetPressureCallback(
        const sptr<IPressureStatusCallback>& callbackFunc) = 0;

    virtual ErrCode GetSessionState(
        CaptureSessionState& sessionState) = 0;

    virtual ErrCode GetActiveColorSpace(
        int32_t& colorSpace) = 0;

    virtual ErrCode SetColorSpace(
        int32_t colorSpace,
        bool isNeedUpdate) = 0;

    virtual ErrCode SetSmoothZoom(
        int32_t smoothZoomType,
        int32_t operationMode,
        float targetZoomRatio,
        float& duration) = 0;

    virtual ErrCode SetFeatureMode(
        int32_t featureMode) = 0;

    virtual ErrCode EnableMovingPhoto(
        bool isEnable) = 0;

    virtual ErrCode EnableMovingPhotoMirror(
        bool isMirror,
        bool isConfig) = 0;

    virtual ErrCode SetPreviewRotation(
        const std::string& deviceClass) = 0;

    virtual ErrCode UnSetCallback() = 0;

    virtual ErrCode UnSetPressureCallback() = 0;

    virtual ErrCode SetCommitConfigFlag(
        bool isNeedCommitting) = 0;

    virtual ErrCode SetHasFitedRotation(
        bool isHasFitedRotation) = 0;

    virtual ErrCode CreateRecorder(
        const sptr<IRemoteObject>& stream,
        sptr<ICameraRecorder>& recorder) = 0;

    virtual ErrCode AddMultiStreamOutput(
        const sptr<IRemoteObject>& multiStreamOutput,
        int32_t opMode) = 0;

    virtual ErrCode RemoveMultiStreamOutput(
        const sptr<IRemoteObject>& multiStreamOutput) = 0;

    virtual ErrCode GetVirtualApertureMetadata(
        std::vector<float>& virtualApertureMetadata) = 0;

    virtual ErrCode GetVirtualApertureValue(
        float& value) = 0;

    virtual ErrCode SetVirtualApertureValue(
        float value,
        bool needPersist) = 0;

    virtual ErrCode GetBeautyMetadata(
        std::vector<int32_t>& beautyApertureMetadata) = 0;

    virtual ErrCode GetBeautyRange(
        std::vector<int32_t>& range,
        int32_t type) = 0;

    virtual ErrCode GetBeautyValue(
        int32_t type,
        int32_t& value) = 0;

    virtual ErrCode SetBeautyValue(
        int32_t type,
        int32_t value,
        bool needPersist) = 0;

    virtual ErrCode SetControlCenterEffectStatusCallback(
        const sptr<IControlCenterEffectStatusCallback>& callbackFunc) = 0;

    virtual ErrCode UnSetControlCenterEffectStatusCallback() = 0;

    virtual ErrCode EnableKeyFrameReport(
        bool isKeyFrameReportEnabled) = 0;

    virtual ErrCode SetXtStyleStatus(
        bool status) = 0;

    virtual ErrCode SetCameraSwitchRequestCallback(
        const sptr<ICameraSwitchSessionCallback>& callbackFunc) = 0;

    virtual ErrCode UnSetCameraSwitchRequestCallback() = 0;

    virtual ErrCode GetCompositionStream(
        sptr<IRemoteObject>& compositionStreamRemote) = 0;

    virtual ErrCode GetSensorRotationOnce(
        int32_t& sensorRotation) = 0;

    virtual ErrCode IsAutoFramingSupported(
        bool& value) = 0;

    virtual ErrCode GetAutoFramingStatus(
        bool& value) = 0;

    virtual ErrCode EnableAutoFraming(
        bool value,
        bool needPersist) = 0;

    virtual ErrCode GetColorEffectsMetadata(
        std::vector<int32_t>& colorEffectMetadata) = 0;

    virtual ErrCode GetColorEffect(
        int32_t& colourEffect) = 0;

    virtual ErrCode SetColorEffect(
        int32_t colourEffect) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ICAPTURESESSION_H

