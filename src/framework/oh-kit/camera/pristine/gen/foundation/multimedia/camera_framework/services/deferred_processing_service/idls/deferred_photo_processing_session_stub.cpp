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

#include "deferred_photo_processing_session_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

int32_t DeferredPhotoProcessingSessionStub::OnRemoteRequest(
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
    switch (static_cast<IDeferredPhotoProcessingSessionIpcCode>(code)) {
        case IDeferredPhotoProcessingSessionIpcCode::COMMAND_BEGIN_SYNCHRONIZE: {
            ErrCode errCode = BeginSynchronize();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionIpcCode::COMMAND_END_SYNCHRONIZE: {
            ErrCode errCode = EndSynchronize();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionIpcCode::COMMAND_ADD_IMAGE: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            std::unique_ptr<DpsMetadata> metadata(data.ReadParcelable<DpsMetadata>());
            if (!metadata) {
                return ERR_INVALID_DATA;
            }

            bool discardable = data.ReadInt32() == 1 ? true : false;
            std::string bundleName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = AddImage(imageId, *metadata, discardable, bundleName);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionIpcCode::COMMAND_REMOVE_IMAGE: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            bool restorable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = RemoveImage(imageId, restorable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionIpcCode::COMMAND_RESTORE_IMAGE: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = RestoreImage(imageId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionIpcCode::COMMAND_PROCESS_IMAGE: {
            std::string appName = Str16ToStr8(data.ReadString16());
            std::string imageId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = ProcessImage(appName, imageId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionIpcCode::COMMAND_CANCEL_PROCESS_IMAGE: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            ErrCode errCode = CancelProcessImage(imageId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionIpcCode::COMMAND_NOTIFY_PROCESS_IMAGE: {
            ErrCode errCode = NotifyProcessImage();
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
