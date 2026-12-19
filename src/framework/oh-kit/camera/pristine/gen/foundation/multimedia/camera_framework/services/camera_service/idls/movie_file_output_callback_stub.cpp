/*
 * Copyright (c) 2025-2025 Huawei Device Co., Ltd.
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

#include "movie_file_output_callback_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {

int32_t MovieFileOutputCallbackStub::OnRemoteRequest(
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
    switch (static_cast<IMovieFileOutputCallbackIpcCode>(code)) {
        case IMovieFileOutputCallbackIpcCode::COMMAND_ON_RECORDING_START: {
            ErrCode errCode = OnRecordingStart();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputCallbackIpcCode::COMMAND_ON_RECORDING_PAUSE: {
            ErrCode errCode = OnRecordingPause();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputCallbackIpcCode::COMMAND_ON_RECORDING_RESUME: {
            ErrCode errCode = OnRecordingResume();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputCallbackIpcCode::COMMAND_ON_RECORDING_STOP: {
            ErrCode errCode = OnRecordingStop();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputCallbackIpcCode::COMMAND_ON_MOVIE_INFO_AVAILABLE: {
            int32_t captureId = data.ReadInt32();
            std::string uri = Str16ToStr8(data.ReadString16());
            ErrCode errCode = OnMovieInfoAvailable(captureId, uri);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputCallbackIpcCode::COMMAND_ON_ERROR: {
            int32_t errorCode = data.ReadInt32();
            ErrCode errCode = OnError(errorCode);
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
