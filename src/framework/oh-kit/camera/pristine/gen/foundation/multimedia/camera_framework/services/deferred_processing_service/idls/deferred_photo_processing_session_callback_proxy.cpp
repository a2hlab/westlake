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

#include "deferred_photo_processing_session_callback_proxy.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

ErrCode DeferredPhotoProcessingSessionCallbackProxy::OnProcessImageDone(
    const std::string& imageId,
    const sptr<IPCFileDescriptor>& ipcFd,
    int64_t bytes,
    uint32_t cloudImageEnhanceFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(imageId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(ipcFd)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt64(bytes)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(cloudImageEnhanceFlag)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_PROCESS_IMAGE_DONE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode DeferredPhotoProcessingSessionCallbackProxy::OnError(
    const std::string& imageId,
    ErrorCode errorCode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(imageId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(static_cast<int32_t>(errorCode))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_ERROR), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode DeferredPhotoProcessingSessionCallbackProxy::OnStateChanged(
    StatusCode status)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(static_cast<int32_t>(status))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_STATE_CHANGED), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode DeferredPhotoProcessingSessionCallbackProxy::OnDeliveryLowQualityImage(
    const std::string& imageId,
    const std::shared_ptr<PictureIntf>& picture)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(imageId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(picture.get())) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_DELIVERY_LOW_QUALITY_IMAGE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredPhotoProcessingSessionCallbackProxy::OnProcessImageDone(
    const std::string& imageId,
    const std::shared_ptr<PictureIntf>& picture,
    const DpsMetadata& dpsMetaData)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(imageId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(picture.get())) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&dpsMetaData)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_PROCESS_IMAGE_DONE_IN_STRING_IN_SHARED_PTR_PICTUREINTF_IN_DPSMETADATA), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode DeferredPhotoProcessingSessionCallbackProxy::OnDeliveryLowQualityLcd(
    const std::string& imageId,
    const std::shared_ptr<PictureIntf>& picture)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(imageId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(picture.get())) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_DELIVERY_LOW_QUALITY_LCD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode DeferredPhotoProcessingSessionCallbackProxy::OnProcessImageDone(
    const std::string& imageId,
    const std::vector<ImageFd>& imageFds,
    const std::shared_ptr<PictureIntf>& lcdImage,
    const DpsMetadata& dpsMetaData)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(imageId))) {
        return ERR_INVALID_DATA;
    }
    if (imageFds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(imageFds.size());
    for (auto it1 = imageFds.begin(); it1 != imageFds.end(); ++it1) {
        if (!data.WriteParcelable(&(*it1))) {
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteParcelable(lcdImage.get())) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&dpsMetaData)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IDeferredPhotoProcessingSessionCallbackIpcCode::COMMAND_ON_PROCESS_IMAGE_DONE_IN_STRING_IN_IMAGEFD_VECTOR_IN_SHARED_PTR_PICTUREINTF_IN_DPSMETADATA), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
