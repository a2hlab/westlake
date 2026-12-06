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

#include "capture_session_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t CaptureSessionStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    int32_t enterRet = CallbackEnter(code);
    if (enterRet != ERR_NONE) {
        return enterRet;
    }
    int32_t ret = OnRemoteRequestInner(code, data, reply, option);

    int32_t exitRet = CallbackExit(code, ret);
    if (exitRet != ERR_NONE) {
        return exitRet;
    }
    return ret;
}

int32_t CaptureSessionStub::OnRemoteRequestInner(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<ICaptureSessionIpcCode>(code)) {
        case ICaptureSessionIpcCode::COMMAND_BEGIN_CONFIG: {
            ErrCode errCode = BeginConfig();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_ADD_INPUT: {
            sptr<ICameraDeviceService> cameraDevice = iface_cast<ICameraDeviceService>(data.ReadRemoteObject());
            if (cameraDevice == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = AddInput(cameraDevice);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_CAN_ADD_INPUT: {
            sptr<ICameraDeviceService> cameraDevice = iface_cast<ICameraDeviceService>(data.ReadRemoteObject());
            if (cameraDevice == nullptr) {
                return ERR_INVALID_DATA;
            }

            bool results = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = CanAddInput(cameraDevice, results);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(results ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_ADD_OUTPUT: {
            StreamType streamType;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                streamType = static_cast<StreamType>(enumTmp);
            }
            sptr<IRemoteObject> stream = data.ReadRemoteObject();
            if (!stream) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = AddOutput(streamType, stream);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_REMOVE_INPUT: {
            sptr<ICameraDeviceService> cameraDevice = iface_cast<ICameraDeviceService>(data.ReadRemoteObject());
            if (cameraDevice == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RemoveInput(cameraDevice);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_REMOVE_OUTPUT: {
            StreamType streamType;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                streamType = static_cast<StreamType>(enumTmp);
            }
            sptr<IRemoteObject> stream = data.ReadRemoteObject();
            if (!stream) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RemoveOutput(streamType, stream);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_COMMIT_CONFIG: {
            ErrCode errCode = CommitConfig();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_START: {
            ErrCode errCode = Start();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_STOP: {
            ErrCode errCode = Stop();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_RELEASE: {
            ErrCode errCode = Release();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_CALLBACK: {
            sptr<ICaptureSessionCallback> callbackFunc = iface_cast<ICaptureSessionCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_PRESSURE_CALLBACK: {
            sptr<IPressureStatusCallback> callbackFunc = iface_cast<IPressureStatusCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetPressureCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_SESSION_STATE: {
            CaptureSessionState sessionState;
            ErrCode errCode = GetSessionState(sessionState);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(static_cast<int32_t>(sessionState))) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_ACTIVE_COLOR_SPACE: {
            int32_t colorSpace;
            ErrCode errCode = GetActiveColorSpace(colorSpace);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(colorSpace)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_COLOR_SPACE: {
            int32_t colorSpace = data.ReadInt32();
            bool isNeedUpdate = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetColorSpace(colorSpace, isNeedUpdate);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_SMOOTH_ZOOM: {
            int32_t smoothZoomType = data.ReadInt32();
            int32_t operationMode = data.ReadInt32();
            float targetZoomRatio = data.ReadFloat();
            float duration;
            ErrCode errCode = SetSmoothZoom(smoothZoomType, operationMode, targetZoomRatio, duration);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(duration)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_FEATURE_MODE: {
            int32_t featureMode = data.ReadInt32();
            ErrCode errCode = SetFeatureMode(featureMode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_ENABLE_MOVING_PHOTO: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableMovingPhoto(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_ENABLE_MOVING_PHOTO_MIRROR: {
            bool isMirror = data.ReadInt32() == 1 ? true : false;
            bool isConfig = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableMovingPhotoMirror(isMirror, isConfig);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_PREVIEW_ROTATION: {
            std::string deviceClass = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetPreviewRotation(deviceClass);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_UN_SET_CALLBACK: {
            ErrCode errCode = UnSetCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_UN_SET_PRESSURE_CALLBACK: {
            ErrCode errCode = UnSetPressureCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_COMMIT_CONFIG_FLAG: {
            bool isNeedCommitting = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetCommitConfigFlag(isNeedCommitting);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_HAS_FITED_ROTATION: {
            bool isHasFitedRotation = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetHasFitedRotation(isHasFitedRotation);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_CREATE_RECORDER: {
            sptr<IRemoteObject> stream = data.ReadRemoteObject();
            if (!stream) {
                return ERR_INVALID_DATA;
            }

            sptr<ICameraRecorder> recorder;
            ErrCode errCode = CreateRecorder(stream, recorder);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (recorder == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(recorder->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_ADD_MULTI_STREAM_OUTPUT: {
            sptr<IRemoteObject> multiStreamOutput = data.ReadRemoteObject();
            if (!multiStreamOutput) {
                return ERR_INVALID_DATA;
            }

            int32_t opMode = data.ReadInt32();
            ErrCode errCode = AddMultiStreamOutput(multiStreamOutput, opMode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_REMOVE_MULTI_STREAM_OUTPUT: {
            sptr<IRemoteObject> multiStreamOutput = data.ReadRemoteObject();
            if (!multiStreamOutput) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RemoveMultiStreamOutput(multiStreamOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_VIRTUAL_APERTURE_METADATA: {
            std::vector<float> virtualApertureMetadata;
            ErrCode errCode = GetVirtualApertureMetadata(virtualApertureMetadata);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (virtualApertureMetadata.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(virtualApertureMetadata.size());
                for (auto it1 = virtualApertureMetadata.begin(); it1 != virtualApertureMetadata.end(); ++it1) {
                    if (!reply.WriteFloat((*it1))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_VIRTUAL_APERTURE_VALUE: {
            float value;
            ErrCode errCode = GetVirtualApertureValue(value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(value)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_VIRTUAL_APERTURE_VALUE: {
            float value = data.ReadFloat();
            bool needPersist = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetVirtualApertureValue(value, needPersist);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_BEAUTY_METADATA: {
            std::vector<int32_t> beautyApertureMetadata;
            ErrCode errCode = GetBeautyMetadata(beautyApertureMetadata);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (beautyApertureMetadata.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(beautyApertureMetadata.size());
                for (auto it2 = beautyApertureMetadata.begin(); it2 != beautyApertureMetadata.end(); ++it2) {
                    if (!reply.WriteInt32((*it2))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_BEAUTY_RANGE: {
            std::vector<int32_t> range;
            int32_t type = data.ReadInt32();
            ErrCode errCode = GetBeautyRange(range, type);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (range.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(range.size());
                for (auto it3 = range.begin(); it3 != range.end(); ++it3) {
                    if (!reply.WriteInt32((*it3))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_BEAUTY_VALUE: {
            int32_t type = data.ReadInt32();
            int32_t value;
            ErrCode errCode = GetBeautyValue(type, value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(value)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_BEAUTY_VALUE: {
            int32_t type = data.ReadInt32();
            int32_t value = data.ReadInt32();
            bool needPersist = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetBeautyValue(type, value, needPersist);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_CONTROL_CENTER_EFFECT_STATUS_CALLBACK: {
            sptr<IControlCenterEffectStatusCallback> callbackFunc = iface_cast<IControlCenterEffectStatusCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetControlCenterEffectStatusCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_UN_SET_CONTROL_CENTER_EFFECT_STATUS_CALLBACK: {
            ErrCode errCode = UnSetControlCenterEffectStatusCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_ENABLE_KEY_FRAME_REPORT: {
            bool isKeyFrameReportEnabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableKeyFrameReport(isKeyFrameReportEnabled);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_XT_STYLE_STATUS: {
            bool status = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetXtStyleStatus(status);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_CAMERA_SWITCH_REQUEST_CALLBACK: {
            sptr<ICameraSwitchSessionCallback> callbackFunc = iface_cast<ICameraSwitchSessionCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCameraSwitchRequestCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_UN_SET_CAMERA_SWITCH_REQUEST_CALLBACK: {
            ErrCode errCode = UnSetCameraSwitchRequestCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_COMPOSITION_STREAM: {
            sptr<IRemoteObject> compositionStreamRemote;
            ErrCode errCode = GetCompositionStream(compositionStreamRemote);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(compositionStreamRemote)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_SENSOR_ROTATION_ONCE: {
            int32_t sensorRotation;
            ErrCode errCode = GetSensorRotationOnce(sensorRotation);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(sensorRotation)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_IS_AUTO_FRAMING_SUPPORTED: {
            bool value;
            ErrCode errCode = IsAutoFramingSupported(value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(value ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_AUTO_FRAMING_STATUS: {
            bool value;
            ErrCode errCode = GetAutoFramingStatus(value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(value ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_ENABLE_AUTO_FRAMING: {
            bool value = data.ReadInt32() == 1 ? true : false;
            bool needPersist = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableAutoFraming(value, needPersist);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_COLOR_EFFECTS_METADATA: {
            std::vector<int32_t> colorEffectMetadata;
            ErrCode errCode = GetColorEffectsMetadata(colorEffectMetadata);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (colorEffectMetadata.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(colorEffectMetadata.size());
                for (auto it4 = colorEffectMetadata.begin(); it4 != colorEffectMetadata.end(); ++it4) {
                    if (!reply.WriteInt32((*it4))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_GET_COLOR_EFFECT: {
            int32_t colourEffect;
            ErrCode errCode = GetColorEffect(colourEffect);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(colourEffect)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICaptureSessionIpcCode::COMMAND_SET_COLOR_EFFECT: {
            int32_t colourEffect = data.ReadInt32();
            ErrCode errCode = SetColorEffect(colourEffect);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace CameraStandard
} // namespace OHOS
