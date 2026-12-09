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

#include "stream_repeat_callback_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t StreamRepeatCallbackStub::OnRemoteRequest(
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
    switch (static_cast<IStreamRepeatCallbackIpcCode>(code)) {
        case IStreamRepeatCallbackIpcCode::COMMAND_ON_FRAME_STARTED: {
            ErrCode errCode = OnFrameStarted();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatCallbackIpcCode::COMMAND_ON_FRAME_ENDED: {
            int32_t frameCount = data.ReadInt32();
            ErrCode errCode = OnFrameEnded(frameCount);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatCallbackIpcCode::COMMAND_ON_FRAME_ERROR: {
            int32_t errorCode = data.ReadInt32();
            ErrCode errCode = OnFrameError(errorCode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatCallbackIpcCode::COMMAND_ON_SKETCH_STATUS_CHANGED: {
            SketchStatus status;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                status = static_cast<SketchStatus>(enumTmp);
            }
            ErrCode errCode = OnSketchStatusChanged(status);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatCallbackIpcCode::COMMAND_ON_DEFERRED_VIDEO_ENHANCEMENT_INFO: {
            CaptureEndedInfoExt captureEndedInfo;
            if (CaptureEndedInfoExtBlockUnmarshalling(data, captureEndedInfo) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnDeferredVideoEnhancementInfo(captureEndedInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatCallbackIpcCode::COMMAND_ON_FRAME_PAUSED: {
            ErrCode errCode = OnFramePaused();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatCallbackIpcCode::COMMAND_ON_FRAME_RESUMED: {
            ErrCode errCode = OnFrameResumed();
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
