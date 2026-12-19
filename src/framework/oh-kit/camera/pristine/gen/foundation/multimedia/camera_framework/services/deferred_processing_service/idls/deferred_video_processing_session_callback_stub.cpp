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

#include "deferred_video_processing_session_callback_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

int32_t DeferredVideoProcessingSessionCallbackStub::OnRemoteRequest(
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
    switch (static_cast<IDeferredVideoProcessingSessionCallbackIpcCode>(code)) {
        case IDeferredVideoProcessingSessionCallbackIpcCode::COMMAND_ON_PROCESS_VIDEO_DONE: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = OnProcessVideoDone(videoId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionCallbackIpcCode::COMMAND_ON_ERROR: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            ErrorCode errorCode;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                errorCode = static_cast<ErrorCode>(enumTmp);
            }
            ErrCode errCode = OnError(videoId, errorCode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionCallbackIpcCode::COMMAND_ON_STATE_CHANGED: {
            StatusCode status;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                status = static_cast<StatusCode>(enumTmp);
            }
            ErrCode errCode = OnStateChanged(status);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionCallbackIpcCode::COMMAND_ON_PROCESSING_PROGRESS: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            float progress = data.ReadFloat();
            ErrCode errCode = OnProcessingProgress(videoId, progress);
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
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
