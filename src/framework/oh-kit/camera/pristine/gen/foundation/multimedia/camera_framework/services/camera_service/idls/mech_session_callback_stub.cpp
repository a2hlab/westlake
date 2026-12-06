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

#include "mech_session_callback_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t MechSessionCallbackStub::OnRemoteRequest(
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
    switch (static_cast<IMechSessionCallbackIpcCode>(code)) {
        case IMechSessionCallbackIpcCode::COMMAND_ON_FOCUS_TRACKING_INFO: {
            int32_t streamId = data.ReadInt32();
            bool isNeedMirror = data.ReadInt32() == 1 ? true : false;
            bool isNeedFlip = data.ReadInt32() == 1 ? true : false;
            std::shared_ptr<CameraMetadata> results = std::shared_ptr<CameraMetadata>(data.ReadParcelable<CameraMetadata>());
            if (!results) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnFocusTrackingInfo(streamId, isNeedMirror, isNeedFlip, results);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMechSessionCallbackIpcCode::COMMAND_ON_CAPTURE_SESSION_CONFIGED: {
            CaptureSessionInfo captureSessionInfo;
            if (CaptureSessionInfoBlockUnmarshalling(data, captureSessionInfo) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnCaptureSessionConfiged(captureSessionInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMechSessionCallbackIpcCode::COMMAND_ON_ZOOM_INFO_CHANGE: {
            int32_t sessionid = data.ReadInt32();
            ZoomInfo zoomInfo;
            if (ZoomInfoBlockUnmarshalling(data, zoomInfo) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnZoomInfoChange(sessionid, zoomInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMechSessionCallbackIpcCode::COMMAND_ON_SESSION_STATUS_CHANGE: {
            int32_t sessionid = data.ReadInt32();
            bool status = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnSessionStatusChange(sessionid, status);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMechSessionCallbackIpcCode::COMMAND_ON_METADATA_INFO: {
            std::shared_ptr<CameraMetadata> results = std::shared_ptr<CameraMetadata>(data.ReadParcelable<CameraMetadata>());
            if (!results) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnMetadataInfo(results);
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
