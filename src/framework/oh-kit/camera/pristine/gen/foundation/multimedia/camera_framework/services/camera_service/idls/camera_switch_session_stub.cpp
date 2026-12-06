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

#include "camera_switch_session_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t CameraSwitchSessionStub::OnRemoteRequest(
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

int32_t CameraSwitchSessionStub::OnRemoteRequestInner(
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
    switch (static_cast<ICameraSwitchSessionIpcCode>(code)) {
        case ICameraSwitchSessionIpcCode::COMMAND_SWITCH_CAMERA: {
            std::string oriCameraId = Str16ToStr8(data.ReadString16());
            std::string destCameraId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SwitchCamera(oriCameraId, destCameraId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraSwitchSessionIpcCode::COMMAND_SET_CALLBACK: {
            sptr<ICameraSwitchSessionCallback> cameraSwitchCallback = iface_cast<ICameraSwitchSessionCallback>(data.ReadRemoteObject());
            if (cameraSwitchCallback == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCallback(cameraSwitchCallback);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraSwitchSessionIpcCode::COMMAND_SWITCH_SET_SERVICE: {
            sptr<ICameraDeviceService> cameraDevice = iface_cast<ICameraDeviceService>(data.ReadRemoteObject());
            if (cameraDevice == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SwitchSetService(cameraDevice);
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
