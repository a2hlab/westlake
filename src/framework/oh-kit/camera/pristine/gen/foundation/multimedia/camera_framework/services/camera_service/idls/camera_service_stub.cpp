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

#include "camera_service_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t CameraServiceStub::OnRemoteRequest(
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

int32_t CameraServiceStub::OnRemoteRequestInner(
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
    switch (static_cast<ICameraServiceIpcCode>(code)) {
        case ICameraServiceIpcCode::COMMAND_CREATE_CAMERA_DEVICE: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            sptr<ICameraDeviceService> device;
            ErrCode errCode = CreateCameraDevice(cameraId, device);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (device == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(device->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_CAMERA_CALLBACK: {
            sptr<ICameraServiceCallback> callbackFunc = iface_cast<ICameraServiceCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            bool executeCallbackNow = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetCameraCallback(callbackFunc, executeCallbackNow);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_MUTE_CALLBACK: {
            sptr<ICameraMuteServiceCallback> callbackFunc = iface_cast<ICameraMuteServiceCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetMuteCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_TORCH_CALLBACK: {
            sptr<ITorchServiceCallback> callbackFunc = iface_cast<ITorchServiceCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetTorchCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_CAMERAS: {
            std::vector<std::string> cameraIds;
            std::vector<std::shared_ptr<CameraMetadata>> cameraAbilityList;
            ErrCode errCode = GetCameras(cameraIds, cameraAbilityList);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (cameraIds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(cameraIds.size());
                for (auto it1 = cameraIds.begin(); it1 != cameraIds.end(); ++it1) {
                    if (!reply.WriteString16(Str8ToStr16((*it1)))) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (cameraAbilityList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(cameraAbilityList.size());
                for (auto it2 = cameraAbilityList.begin(); it2 != cameraAbilityList.end(); ++it2) {
                    if (!reply.WriteParcelable((*it2).get())) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_CAPTURE_SESSION: {
            sptr<ICaptureSession> session;
            int32_t operationMode = data.ReadInt32();
            ErrCode errCode = CreateCaptureSession(session, operationMode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (session == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(session->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_PHOTO_OUTPUT: {
            sptr<IBufferProducer> producer = iface_cast<IBufferProducer>(data.ReadRemoteObject());
            if (producer == nullptr) {
                return ERR_INVALID_DATA;
            }

            int32_t format = data.ReadInt32();
            int32_t width = data.ReadInt32();
            int32_t height = data.ReadInt32();
            sptr<IStreamCapture> photoOutput;
            ErrCode errCode = CreatePhotoOutput(producer, format, width, height, photoOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (photoOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(photoOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_PREVIEW_OUTPUT: {
            sptr<IBufferProducer> producer = iface_cast<IBufferProducer>(data.ReadRemoteObject());
            if (producer == nullptr) {
                return ERR_INVALID_DATA;
            }

            int32_t format = data.ReadInt32();
            int32_t width = data.ReadInt32();
            int32_t height = data.ReadInt32();
            sptr<IStreamRepeat> previewOutput;
            ErrCode errCode = CreatePreviewOutput(producer, format, width, height, previewOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (previewOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(previewOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_DEFERRED_PREVIEW_OUTPUT: {
            int32_t format = data.ReadInt32();
            int32_t width = data.ReadInt32();
            int32_t height = data.ReadInt32();
            sptr<IStreamRepeat> previewOutput;
            ErrCode errCode = CreateDeferredPreviewOutput(format, width, height, previewOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (previewOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(previewOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_VIDEO_OUTPUT: {
            sptr<IBufferProducer> producer = iface_cast<IBufferProducer>(data.ReadRemoteObject());
            if (producer == nullptr) {
                return ERR_INVALID_DATA;
            }

            int32_t format = data.ReadInt32();
            int32_t width = data.ReadInt32();
            int32_t height = data.ReadInt32();
            sptr<IStreamRepeat> videoOutput;
            ErrCode errCode = CreateVideoOutput(producer, format, width, height, videoOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (videoOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(videoOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_LISTENER_OBJECT: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetListenerObject(object);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_METADATA_OUTPUT: {
            sptr<IBufferProducer> producer = iface_cast<IBufferProducer>(data.ReadRemoteObject());
            if (producer == nullptr) {
                return ERR_INVALID_DATA;
            }

            int32_t format = data.ReadInt32();
            std::vector<int32_t> metadataTypes;
            int32_t metadataTypesSize = data.ReadInt32();
            if (metadataTypesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i3 = 0; i3 < metadataTypesSize; ++i3) {
                int32_t value3 = data.ReadInt32();
                metadataTypes.push_back(value3);
            }
            sptr<IStreamMetadata> metadataOutput;
            ErrCode errCode = CreateMetadataOutput(producer, format, metadataTypes, metadataOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (metadataOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(metadataOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_MUTE_CAMERA: {
            bool muteMode = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = MuteCamera(muteMode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_IS_CAMERA_MUTED: {
            bool muteMode = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = IsCameraMuted(muteMode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(muteMode ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_IS_TORCH_SUPPORTED: {
            bool isTorchSupported;
            ErrCode errCode = IsTorchSupported(isTorchSupported);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isTorchSupported ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_IS_CAMERA_MUTE_SUPPORTED: {
            bool isCameraMuteSupported;
            ErrCode errCode = IsCameraMuteSupported(isCameraMuteSupported);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isCameraMuteSupported ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_PRELAUNCH_CAMERA: {
            int32_t flag = data.ReadInt32();
            ErrCode errCode = PrelaunchCamera(flag);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_RESET_RSS_PRIORITY: {
            ErrCode errCode = ResetRssPriority();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_PRELAUNCH_CONFIG: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            RestoreParamTypeOhos restoreParamType;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                restoreParamType = static_cast<RestoreParamTypeOhos>(enumTmp);
            }
            int32_t activeTime = data.ReadInt32();
            EffectParam effectParam;
            if (EffectParamBlockUnmarshalling(data, effectParam) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = SetPrelaunchConfig(cameraId, restoreParamType, activeTime, effectParam);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_TORCH_LEVEL: {
            float level = data.ReadFloat();
            ErrCode errCode = SetTorchLevel(level);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_PRE_SWITCH_CAMERA: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = PreSwitchCamera(cameraId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_DEFERRED_PHOTO_PROCESSING_SESSION: {
            int32_t userId = data.ReadInt32();
            sptr<IDeferredPhotoProcessingSessionCallback> callbackFunc = iface_cast<IDeferredPhotoProcessingSessionCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            sptr<IDeferredPhotoProcessingSession> session;
            ErrCode errCode = CreateDeferredPhotoProcessingSession(userId, callbackFunc, session);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (session == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(session->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_CAMERA_IDS: {
            std::vector<std::string> cameraIds;
            ErrCode errCode = GetCameraIds(cameraIds);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (cameraIds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(cameraIds.size());
                for (auto it4 = cameraIds.begin(); it4 != cameraIds.end(); ++it4) {
                    if (!reply.WriteString16(Str8ToStr16((*it4)))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_CAMERA_ABILITY: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            std::shared_ptr<CameraMetadata> cameraAbility;
            ErrCode errCode = GetCameraAbility(cameraId, cameraAbility);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(cameraAbility.get())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_DESTROY_STUB_OBJ: {
            ErrCode errCode = DestroyStubObj();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_MUTE_CAMERA_PERSIST: {
            PolicyType policyType;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                policyType = static_cast<PolicyType>(enumTmp);
            }
            bool isMute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = MuteCameraPersist(policyType, isMute);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_PROXY_FOR_FREEZE: {
            std::set<int32_t> pidList;
            int32_t pidListSize = data.ReadInt32();
            if (pidListSize > static_cast<int32_t>(SET_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i5 = 0; i5 < pidListSize; ++i5) {
                int32_t value5 = data.ReadInt32();
                pidList.insert(value5);
            }
            bool isProxy = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = ProxyForFreeze(pidList, isProxy);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_RESET_ALL_FREEZE_STATUS: {
            ErrCode errCode = ResetAllFreezeStatus();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_DM_DEVICE_INFO: {
            std::vector<dmDeviceInfo> deviceInfos;
            ErrCode errCode = GetDmDeviceInfo(deviceInfos);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (deviceInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(deviceInfos.size());
                for (auto it6 = deviceInfos.begin(); it6 != deviceInfos.end(); ++it6) {
                    if (dmDeviceInfoBlockMarshalling(reply, (*it6)) != ERR_NONE) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_FOLD_STATUS_CALLBACK: {
            sptr<IFoldServiceCallback> callbackFunc = iface_cast<IFoldServiceCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            bool isInnerCallback = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetFoldStatusCallback(callbackFunc, isInnerCallback);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_CAMERA_OUTPUT_STATUS: {
            int32_t pid = data.ReadInt32();
            int32_t status;
            ErrCode errCode = GetCameraOutputStatus(pid, status);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(status)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_DEPTH_DATA_OUTPUT: {
            sptr<IBufferProducer> producer = iface_cast<IBufferProducer>(data.ReadRemoteObject());
            if (producer == nullptr) {
                return ERR_INVALID_DATA;
            }

            int32_t format = data.ReadInt32();
            int32_t width = data.ReadInt32();
            int32_t height = data.ReadInt32();
            sptr<IStreamDepthData> depthDataOutput;
            ErrCode errCode = CreateDepthDataOutput(producer, format, width, height, depthDataOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (depthDataOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(depthDataOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_DEFERRED_VIDEO_PROCESSING_SESSION: {
            int32_t userId = data.ReadInt32();
            sptr<IDeferredVideoProcessingSessionCallback> callbackFunc = iface_cast<IDeferredVideoProcessingSessionCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            sptr<IDeferredVideoProcessingSession> session;
            ErrCode errCode = CreateDeferredVideoProcessingSession(userId, callbackFunc, session);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (session == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(session->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_REQUIRE_MEMORY_SIZE: {
            int32_t memSize = data.ReadInt32();
            ErrCode errCode = RequireMemorySize(memSize);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_IDFOR_CAMERA_CONCURRENT_TYPE: {
            int32_t cameraPosition = data.ReadInt32();
            std::string cameraId;
            ErrCode errCode = GetIdforCameraConcurrentType(cameraPosition, cameraId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(cameraId))) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_CONCURRENT_CAMERA_ABILITY: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            std::shared_ptr<CameraMetadata> cameraAbility;
            ErrCode errCode = GetConcurrentCameraAbility(cameraId, cameraAbility);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(cameraAbility.get())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_TORCH_STATUS: {
            int32_t status;
            ErrCode errCode = GetTorchStatus(status);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(status)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_UN_SET_CAMERA_CALLBACK: {
            ErrCode errCode = UnSetCameraCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_UN_SET_MUTE_CALLBACK: {
            ErrCode errCode = UnSetMuteCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_UN_SET_TORCH_CALLBACK: {
            ErrCode errCode = UnSetTorchCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_UN_SET_FOLD_STATUS_CALLBACK: {
            ErrCode errCode = UnSetFoldStatusCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CHECK_WHITE_LIST: {
            bool isInWhiteList = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = CheckWhiteList(isInWhiteList);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isInWhiteList ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CLOSE_DELAYED: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = CloseDelayed(cameraId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_PHOTO_OUTPUT_IN_INT_IN_INT_IN_INT_OUT_ISTREAMCAPTURE: {
            int32_t format = data.ReadInt32();
            int32_t width = data.ReadInt32();
            int32_t height = data.ReadInt32();
            sptr<IStreamCapture> photoOutput;
            ErrCode errCode = CreatePhotoOutput(format, width, height, photoOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (photoOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(photoOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_MOVIE_FILE_OUTPUT: {
            int32_t format = data.ReadInt32();
            int32_t width = data.ReadInt32();
            int32_t height = data.ReadInt32();
            sptr<IStreamRepeat> movieFileOutput;
            ErrCode errCode = CreateMovieFileOutput(format, width, height, movieFileOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (movieFileOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(movieFileOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_CAMERA_STORAGE_SIZE: {
            int64_t size;
            ErrCode errCode = GetCameraStorageSize(size);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt64(size)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_MECH_SESSION: {
            int32_t userId = data.ReadInt32();
            sptr<IMechSession> session;
            ErrCode errCode = CreateMechSession(userId, session);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (session == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(session->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_IS_MECH_SUPPORTED: {
            bool isMechSupported;
            ErrCode errCode = IsMechSupported(isMechSupported);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isMechSupported ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_MOVIE_FILE_OUTPUT_IN_IPCVIDEOPROFILE_OUT_IMOVIEFILEOUTPUT: {
            IpcVideoProfile videoProfile;
            if (IpcVideoProfileBlockUnmarshalling(data, videoProfile) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            sptr<IMovieFileOutput> movieFileOutput;
            ErrCode errCode = CreateMovieFileOutput(videoProfile, movieFileOutput);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (movieFileOutput == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(movieFileOutput->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_VIDEO_SESSION_FOR_CONTROL_CENTER: {
            sptr<ICaptureSession> session;
            ErrCode errCode = GetVideoSessionForControlCenter(session);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (session == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(session->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_CONTROL_CENTER_CALLBACK: {
            sptr<IControlCenterStatusCallback> callbackFunc = iface_cast<IControlCenterStatusCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetControlCenterCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_UN_SET_CONTROL_CENTER_STATUS_CALLBACK: {
            ErrCode errCode = UnSetControlCenterStatusCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_ENABLE_CONTROL_CENTER: {
            bool status = data.ReadInt32() == 1 ? true : false;
            bool needPersistEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableControlCenter(status, needPersistEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_CONTROL_CENTER_PRECONDITION: {
            bool condition = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetControlCenterPrecondition(condition);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_DEVICE_CONTROL_CENTER_ABILITY: {
            bool ability = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetDeviceControlCenterAbility(ability);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_CONTROL_CENTER_STATUS: {
            bool status;
            ErrCode errCode = GetControlCenterStatus(status);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(status ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CHECK_CONTROL_CENTER_PERMISSION: {
            ErrCode errCode = CheckControlCenterPermission();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_USE_PHYSICAL_CAMERA_ORIENTATION: {
            bool isUsed = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetUsePhysicalCameraOrientation(isUsed);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_CREATE_CAMERA_SWITCH_SESSION: {
            sptr<ICameraSwitchSession> session;
            ErrCode errCode = CreateCameraSwitchSession(session);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (session == nullptr) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteRemoteObject(session->AsObject())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_DEVICE_CONTROL_CENTER_ABILITY: {
            bool ability;
            ErrCode errCode = GetDeviceControlCenterAbility(ability);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ability ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_IS_TORCH_LEVEL_CONTROL_SUPPORTED: {
            bool isTorchLevelControlSupported;
            ErrCode errCode = IsTorchLevelControlSupported(isTorchLevelControlSupported);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isTorchLevelControlSupported ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_ON_BOARD_DISPLAY_ID: {
            int32_t displayId;
            ErrCode errCode = GetOnBoardDisplayId(displayId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(displayId)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_APP_NATURAL_DIRECTION: {
            int32_t naturalDirection;
            ErrCode errCode = GetAppNaturalDirection(naturalDirection);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(naturalDirection)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_LOGIC_CAMERA_CONFIG: {
            std::string clientName = Str16ToStr8(data.ReadString16());
            std::vector<int32_t> useLogicCamera;
            std::vector<int32_t> customLogicDirection;
            ErrCode errCode = GetLogicCameraConfig(clientName, useLogicCamera, customLogicDirection);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (useLogicCamera.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(useLogicCamera.size());
                for (auto it7 = useLogicCamera.begin(); it7 != useLogicCamera.end(); ++it7) {
                    if (!reply.WriteInt32((*it7))) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (customLogicDirection.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(customLogicDirection.size());
                for (auto it8 = customLogicDirection.begin(); it8 != customLogicDirection.end(); ++it8) {
                    if (!reply.WriteInt32((*it8))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_PARAMETERS: {
            std::unordered_map<std::string, std::string> kvPairs;
            int32_t kvPairsSize = data.ReadInt32();
            if (kvPairsSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i9 = 0; i9 < kvPairsSize; ++i9) {
                std::string key9 = Str16ToStr8(data.ReadString16());
                std::string value9 = Str16ToStr8(data.ReadString16());
                kvPairs[key9] = value9;
            }
            ErrCode errCode = SetParameters(kvPairs);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_PARAMETERS: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::vector<std::string> values;
            ErrCode errCode = GetParameters(key, values);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (values.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(values.size());
                for (auto it10 = values.begin(); it10 != values.end(); ++it10) {
                    if (!reply.WriteString16(Str8ToStr16((*it10)))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_SUPPORTED_KEYS: {
            std::vector<std::string> keys;
            ErrCode errCode = GetSupportedKeys(keys);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (keys.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(keys.size());
                for (auto it11 = keys.begin(); it11 != keys.end(); ++it11) {
                    if (!reply.WriteString16(Str8ToStr16((*it11)))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_ACTIVE_PARAMETER: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::string value;
            ErrCode errCode = GetActiveParameter(key, value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(value))) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_CAMERA_SHARED_STATUS_CALLBACK: {
            sptr<ICameraSharedServiceCallback> callbackFunc = iface_cast<ICameraSharedServiceCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCameraSharedStatusCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_UN_SET_CAMERA_SHARED_STATUS_CALLBACK: {
            ErrCode errCode = UnSetCameraSharedStatusCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_NATURAL_DIRECTION_CORRECT: {
            bool isCorrect;
            ErrCode errCode = GetNaturalDirectionCorrect(isCorrect);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isCorrect ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_ALLOW_OPEN_BY_O_H_SIDE: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            int32_t state = data.ReadInt32();
            bool canOpenCamera = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = AllowOpenByOHSide(cameraId, state, canOpenCamera);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(canOpenCamera ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_NOTIFY_CAMERA_STATE: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            int32_t state = data.ReadInt32();
            ErrCode errCode = NotifyCameraState(cameraId, state);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_PEER_CALLBACK: {
            sptr<ICameraBroker> callbackFunc = iface_cast<ICameraBroker>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetPeerCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_UNSET_PEER_CALLBACK: {
            ErrCode errCode = UnsetPeerCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_PRELAUNCH_SCAN_CAMERA: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            std::string pageName = Str16ToStr8(data.ReadString16());
            PrelaunchScanModeOhos prelaunchScanMode;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                prelaunchScanMode = static_cast<PrelaunchScanModeOhos>(enumTmp);
            }
            ErrCode errCode = PrelaunchScanCamera(bundleName, pageName, prelaunchScanMode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_REQUIRE_MEMORY_SIZE_WITH_REASON: {
            std::string reason = Str16ToStr8(data.ReadString16());
            int32_t requiredMemSizeKB = data.ReadInt32();
            ErrCode errCode = RequireMemorySizeWithReason(reason, requiredMemSizeKB);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_PHYSICAL_CAMERA_IDS: {
            std::vector<std::string> cameraIds;
            ErrCode errCode = GetPhysicalCameraIds(cameraIds);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (cameraIds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(cameraIds.size());
                for (auto it12 = cameraIds.begin(); it12 != cameraIds.end(); ++it12) {
                    if (!reply.WriteString16(Str8ToStr16((*it12)))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_SET_SPECTRUM_CALLBACK: {
            SpectrumCallerInfo info;
            if (SpectrumCallerInfoBlockUnmarshalling(data, info) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            sptr<ICameraSpectrumInfoCallback> callbackFunc = iface_cast<ICameraSpectrumInfoCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetSpectrumCallback(info, callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_UNSET_SPECTRUM_CALLBACK: {
            SpectrumCallerInfo info;
            if (SpectrumCallerInfoBlockUnmarshalling(data, info) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = UnsetSpectrumCallback(info);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraServiceIpcCode::COMMAND_GET_CAMERA_ID_BY_DIS_PLUGIN: {
            int32_t cameraPosition = data.ReadInt32();
            int32_t cameraType = data.ReadInt32();
            std::string cameraId;
            ErrCode errCode = GetCameraIdByDisPlugin(cameraPosition, cameraType, cameraId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(cameraId))) {
                    return ERR_INVALID_DATA;
                }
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
