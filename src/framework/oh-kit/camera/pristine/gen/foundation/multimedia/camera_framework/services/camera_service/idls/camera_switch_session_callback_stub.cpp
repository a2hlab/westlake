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

#include "camera_switch_session_callback_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t CameraSwitchSessionCallbackStub::OnRemoteRequest(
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
    switch (static_cast<ICameraSwitchSessionCallbackIpcCode>(code)) {
        case ICameraSwitchSessionCallbackIpcCode::COMMAND_ON_CAMERA_ACTIVE: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            bool isRegisterCameraSwitchCallback = data.ReadInt32() == 1 ? true : false;
            CaptureSessionInfo sessionInfo;
            if (CaptureSessionInfoBlockUnmarshalling(data, sessionInfo) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnCameraActive(cameraId, isRegisterCameraSwitchCallback, sessionInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraSwitchSessionCallbackIpcCode::COMMAND_ON_CAMERA_UNACTIVE: {
            std::string cameraId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = OnCameraUnactive(cameraId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraSwitchSessionCallbackIpcCode::COMMAND_ON_CAMERA_SWITCH: {
            std::string oriCameraId = Str16ToStr8(data.ReadString16());
            std::string destCameraId = Str16ToStr8(data.ReadString16());
            bool status = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnCameraSwitch(oriCameraId, destCameraId, status);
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
