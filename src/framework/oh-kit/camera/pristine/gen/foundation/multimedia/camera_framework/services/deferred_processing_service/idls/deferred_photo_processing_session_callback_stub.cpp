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

#include "deferred_photo_processing_session_callback_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

int32_t DeferredPhotoProcessingSessionCallbackStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    int32_t parcelRet = CallbackParcel(code, data, reply, option);
    if (parcelRet != ERR_NONE) {
        return parcelRet;
    }
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IDeferredPhotoProcessingSessionCallbackIpcCode>(code)) {
        case IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_PROCESS_IMAGE_DONE: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            sptr<IPCFileDescriptor> ipcFd = sptr<IPCFileDescriptor>(data.ReadParcelable<IPCFileDescriptor>());
            if (!ipcFd) {
                return ERR_INVALID_DATA;
            }
            int64_t bytes = data.ReadInt64();
            uint32_t cloudImageEnhanceFlag = data.ReadUint32();
            ErrCode errCode = OnProcessImageDone(imageId, ipcFd, bytes, cloudImageEnhanceFlag);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_ERROR: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            ErrorCode errorCode;
            {
                int32_t enumTmp = 0;
                if (!data.ReadInt32(enumTmp)) {
                    return ERR_INVALID_DATA;
                }
                errorCode = static_cast<ErrorCode>(enumTmp);
            }
            ErrCode errCode = OnError(imageId, errorCode);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_STATE_CHANGED: {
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
        case IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_DELIVERY_LOW_QUALITY_IMAGE: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            std::shared_ptr<PictureIntf> picture = std::shared_ptr<PictureIntf>(data.ReadParcelable<PictureIntf>());
            if (!picture) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnDeliveryLowQualityImage(imageId, picture);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_PROCESS_IMAGE_DONE_IN_STRING_IN_SHARED_PTR_PICTUREINTF_IN_DPSMETADATA: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            std::shared_ptr<PictureIntf> picture = std::shared_ptr<PictureIntf>(data.ReadParcelable<PictureIntf>());
            if (!picture) {
                return ERR_INVALID_DATA;
            }
            std::unique_ptr<DpsMetadata> dpsMetaData(data.ReadParcelable<DpsMetadata>());
            if (!dpsMetaData) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnProcessImageDone(imageId, picture, *dpsMetaData);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_DELIVERY_LOW_QUALITY_LCD: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            std::shared_ptr<PictureIntf> picture = std::shared_ptr<PictureIntf>(data.ReadParcelable<PictureIntf>());
            if (!picture) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnDeliveryLowQualityLcd(imageId, picture);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_PROCESS_IMAGE_DONE_IN_STRING_IN_IMAGEFD_VECTOR_IN_SHARED_PTR_PICTUREINTF_IN_DPSMETADATA: {
            std::string imageId = Str16ToStr8(data.ReadString16());
            std::vector<ImageFd> imageFds;
            int32_t imageFdsSize = data.ReadInt32();
            if (imageFdsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < imageFdsSize; ++i1) {
                std::unique_ptr<ImageFd> value1(data.ReadParcelable<ImageFd>());
                if (!value1) {
                    return ERR_INVALID_DATA;
                }

                imageFds.push_back(*value1);
            }
            std::shared_ptr<PictureIntf> lcdImage = std::shared_ptr<PictureIntf>(data.ReadParcelable<PictureIntf>());
            if (!lcdImage) {
                return ERR_INVALID_DATA;
            }
            std::unique_ptr<DpsMetadata> dpsMetaData(data.ReadParcelable<DpsMetadata>());
            if (!dpsMetaData) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnProcessImageDone(imageId, imageFds, lcdImage, *dpsMetaData);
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
