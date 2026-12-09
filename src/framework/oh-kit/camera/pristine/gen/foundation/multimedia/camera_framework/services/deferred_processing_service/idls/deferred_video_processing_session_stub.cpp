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

#include "deferred_video_processing_session_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

int32_t DeferredVideoProcessingSessionStub::OnRemoteRequest(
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
    switch (static_cast<IDeferredVideoProcessingSessionIpcCode>(code)) {
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_BEGIN_SYNCHRONIZE: {
            ErrCode errCode = BeginSynchronize();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_END_SYNCHRONIZE: {
            ErrCode errCode = EndSynchronize();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_ADD_VIDEO: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            std::string srcPath = Str16ToStr8(data.ReadString16());
            std::string temp1Path = Str16ToStr8(data.ReadString16());
            std::string temp2Path = Str16ToStr8(data.ReadString16());
            ErrCode errCode = AddVideo(videoId, srcPath, temp1Path, temp2Path);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_REMOVE_VIDEO: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            bool restorable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = RemoveVideo(videoId, restorable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_RESTORE_VIDEO: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = RestoreVideo(videoId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_ADD_VIDEO_IN_STRING_IN_STRING_IN_STRING_IN_STRING_IN_STRING: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            std::string srcPath = Str16ToStr8(data.ReadString16());
            std::string temp1Path = Str16ToStr8(data.ReadString16());
            std::string temp2Path = Str16ToStr8(data.ReadString16());
            std::string editPath = Str16ToStr8(data.ReadString16());
            ErrCode errCode = AddVideo(videoId, srcPath, temp1Path, temp2Path, editPath);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_PROCESS_VIDEO: {
            std::string appName = Str16ToStr8(data.ReadString16());
            std::string videoId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = ProcessVideo(appName, videoId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_CANCEL_PROCESS_VIDEO: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = CancelProcessVideo(videoId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_ADD_VIDEO_IN_STRING_IN_LIST_STRING_IN_STRING_IN_STRING: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            std::vector<std::string> srcPaths;
            int32_t srcPathsSize = data.ReadInt32();
            if (srcPathsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < srcPathsSize; ++i1) {
                std::string value1 = Str16ToStr8(data.ReadString16());
                srcPaths.push_back(value1);
            }
            std::string temp1Path = Str16ToStr8(data.ReadString16());
            std::string temp2Path = Str16ToStr8(data.ReadString16());
            ErrCode errCode = AddVideo(videoId, srcPaths, temp1Path, temp2Path);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredVideoProcessingSessionIpcCode::COMMAND_ADD_VIDEO_IN_STRING_IN_LIST_STRING_IN_STRING_IN_STRING_IN_STRING: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            std::vector<std::string> srcPaths;
            int32_t srcPathsSize = data.ReadInt32();
            if (srcPathsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i2 = 0; i2 < srcPathsSize; ++i2) {
                std::string value2 = Str16ToStr8(data.ReadString16());
                srcPaths.push_back(value2);
            }
            std::string temp1Path = Str16ToStr8(data.ReadString16());
            std::string temp2Path = Str16ToStr8(data.ReadString16());
            std::string editPath = Str16ToStr8(data.ReadString16());
            ErrCode errCode = AddVideo(videoId, srcPaths, temp1Path, temp2Path, editPath);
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
