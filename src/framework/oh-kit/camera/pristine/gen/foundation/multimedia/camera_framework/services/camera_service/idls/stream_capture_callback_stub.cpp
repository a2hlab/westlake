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

#include "stream_capture_callback_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {

int32_t StreamCaptureCallbackStub::OnRemoteRequest(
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
    switch (static_cast<IStreamCaptureCallbackIpcCode>(code)) {
        case IStreamCaptureCallbackIpcCode::COMMAND_ON_CAPTURE_STARTED: {
            int32_t captureId = data.ReadInt32();
            ErrCode errCode = OnCaptureStarted(captureId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureCallbackIpcCode::COMMAND_ON_CAPTURE_ENDED: {
            int32_t captureId = data.ReadInt32();
            int32_t frameCount = data.ReadInt32();
            ErrCode errCode = OnCaptureEnded(captureId, frameCount);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureCallbackIpcCode::COMMAND_ON_CAPTURE_ERROR: {
            int32_t captureId = data.ReadInt32();
            int32_t errorType = data.ReadInt32();
            ErrCode errCode = OnCaptureError(captureId, errorType);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureCallbackIpcCode::COMMAND_ON_FRAME_SHUTTER: {
            int32_t captureId = data.ReadInt32();
            uint64_t timestamp = data.ReadUint64();
            ErrCode errCode = OnFrameShutter(captureId, timestamp);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureCallbackIpcCode::COMMAND_ON_CAPTURE_STARTED_IN_INT_IN_UNSIGNED_INT: {
            int32_t captureId = data.ReadInt32();
            uint32_t exposureTime = data.ReadUint32();
            ErrCode errCode = OnCaptureStarted(captureId, exposureTime);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureCallbackIpcCode::COMMAND_ON_FRAME_SHUTTER_END: {
            int32_t captureId = data.ReadInt32();
            uint64_t timestamp = data.ReadUint64();
            ErrCode errCode = OnFrameShutterEnd(captureId, timestamp);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureCallbackIpcCode::COMMAND_ON_CAPTURE_READY: {
            int32_t captureId = data.ReadInt32();
            uint64_t timestamp = data.ReadUint64();
            ErrCode errCode = OnCaptureReady(captureId, timestamp);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureCallbackIpcCode::COMMAND_ON_OFFLINE_DELIVERY_FINISHED: {
            int32_t captureId = data.ReadInt32();
            ErrCode errCode = OnOfflineDeliveryFinished(captureId);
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
