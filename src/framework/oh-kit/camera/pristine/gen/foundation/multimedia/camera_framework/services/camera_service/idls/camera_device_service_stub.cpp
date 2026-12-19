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

#include "camera_device_service_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t CameraDeviceServiceStub::OnRemoteRequest(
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

int32_t CameraDeviceServiceStub::OnRemoteRequestInner(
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
    switch (static_cast<ICameraDeviceServiceIpcCode>(code)) {
        case ICameraDeviceServiceIpcCode::COMMAND_OPEN: {
            ErrCode errCode = Open();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_CLOSE: {
            ErrCode errCode = Close();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_RELEASE: {
            ErrCode errCode = Release();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_SET_CALLBACK: {
            sptr<ICameraDeviceServiceCallback> callbackFunc = iface_cast<ICameraDeviceServiceCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_UPDATE_SETTING: {
            std::shared_ptr<CameraMetadata> settings = std::shared_ptr<CameraMetadata>(data.ReadParcelable<CameraMetadata>());
            if (!settings) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = UpdateSetting(settings);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_GET_ENABLED_RESULTS: {
            std::vector<int32_t> results;
            ErrCode errCode = GetEnabledResults(results);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (results.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(results.size());
                for (auto it1 = results.begin(); it1 != results.end(); ++it1) {
                    if (!reply.WriteInt32((*it1))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_ENABLE_RESULT: {
            std::vector<int32_t> results;
            int32_t resultsSize = data.ReadInt32();
            if (resultsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i2 = 0; i2 < resultsSize; ++i2) {
                int32_t value2 = data.ReadInt32();
                results.push_back(value2);
            }
            ErrCode errCode = EnableResult(results);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_DISABLE_RESULT: {
            std::vector<int32_t> results;
            int32_t resultsSize = data.ReadInt32();
            if (resultsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i3 = 0; i3 < resultsSize; ++i3) {
                int32_t value3 = data.ReadInt32();
                results.push_back(value3);
            }
            ErrCode errCode = DisableResult(results);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_GET_STATUS: {
            std::shared_ptr<CameraMetadata> metaIn = std::shared_ptr<CameraMetadata>(data.ReadParcelable<CameraMetadata>());
            if (!metaIn) {
                return ERR_INVALID_DATA;
            }
            std::shared_ptr<CameraMetadata> metaOut;
            ErrCode errCode = GetStatus(metaIn, metaOut);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(metaOut.get())) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_SET_USED_AS_POSITION: {
            uint8_t value = data.ReadUint8();
            ErrCode errCode = SetUsedAsPosition(value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_CLOSE_DELAYED: {
            ErrCode errCode = closeDelayed();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_UN_SET_CALLBACK: {
            ErrCode errCode = UnSetCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_OPEN_IN_INT: {
            int32_t concurrentTypeofcamera = data.ReadInt32();
            ErrCode errCode = Open(concurrentTypeofcamera);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_SET_DEVICE_RETRY_TIME: {
            ErrCode errCode = SetDeviceRetryTime();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_OPEN_SECURE_CAMERA: {
            uint64_t secureSeqId;
            ErrCode errCode = OpenSecureCamera(secureSeqId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(secureSeqId)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_SET_USE_PHYSICAL_CAMERA_ORIENTATION: {
            bool isUsed = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetUsePhysicalCameraOrientation(isUsed);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_GET_NATURAL_DIRECTION_CORRECT: {
            bool isNaturalDirectionCorrect;
            ErrCode errCode = GetNaturalDirectionCorrect(isNaturalDirectionCorrect);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isNaturalDirectionCorrect ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_SET_MDM_CHECK: {
            bool mdmCheck = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMdmCheck(mdmCheck);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_SET_CAMERA_ID_TRANSFORM: {
            std::string originCameraId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetCameraIdTransform(originCameraId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_SET_FIRST_CALLER_TOKEN_I_D: {
            uint32_t tokenId = data.ReadUint32();
            ErrCode errCode = SetFirstCallerTokenID(tokenId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraDeviceServiceIpcCode::COMMAND_OPEN_IN_CALLERDEVICEINFO: {
            CallerDeviceInfo callerInfo;
            if (CallerDeviceInfoBlockUnmarshalling(data, callerInfo) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = Open(callerInfo);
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
