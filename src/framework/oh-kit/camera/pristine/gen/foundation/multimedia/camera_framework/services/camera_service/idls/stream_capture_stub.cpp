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

#include "stream_capture_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t StreamCaptureStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    int32_t enterRet = CallbackEnter(code);
    if (enterRet != ERR_NONE) {
        return enterRet;
    }
    int32_t ret = OnRemoteRequestInner(code, data, reply, option);

    int32_t exitRet = CallbackExit(code, ret);
    if (exitRet != ERR_NONE) {
        return exitRet;
    }
    return ret;
}

int32_t StreamCaptureStub::OnRemoteRequestInner(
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
    switch (static_cast<IStreamCaptureIpcCode>(code)) {
        case IStreamCaptureIpcCode::COMMAND_CAPTURE: {
            std::shared_ptr<CameraMetadata> captureSettings = std::shared_ptr<CameraMetadata>(data.ReadParcelable<CameraMetadata>());
            if (!captureSettings) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = Capture(captureSettings);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_CANCEL_CAPTURE: {
            ErrCode errCode = CancelCapture();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_SET_CALLBACK: {
            sptr<IStreamCaptureCallback> callbackFunc = iface_cast<IStreamCaptureCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_RELEASE: {
            ErrCode errCode = Release();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_SET_THUMBNAIL: {
            bool isEnabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetThumbnail(isEnabled);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_CONFIRM_CAPTURE: {
            ErrCode errCode = ConfirmCapture();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_DEFER_IMAGE_DELIVERY_FOR: {
            int32_t type = data.ReadInt32();
            ErrCode errCode = DeferImageDeliveryFor(type);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_IS_DEFERRED_PHOTO_ENABLED: {
            ErrCode errCode = IsDeferredPhotoEnabled();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_IS_DEFERRED_VIDEO_ENABLED: {
            ErrCode errCode = IsDeferredVideoEnabled();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_SET_BUFFER_PRODUCER_INFO: {
            std::string bufName = Str16ToStr8(data.ReadString16());
            sptr<IBufferProducer> producer = iface_cast<IBufferProducer>(data.ReadRemoteObject());
            if (producer == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetBufferProducerInfo(bufName, producer);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_SET_MOVING_PHOTO_VIDEO_CODEC_TYPE: {
            int32_t videoCodecType = data.ReadInt32();
            ErrCode errCode = SetMovingPhotoVideoCodecType(videoCodecType);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_ENABLE_RAW_DELIVERY: {
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableRawDelivery(enabled);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_SET_CAMERA_PHOTO_ROTATION: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetCameraPhotoRotation(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_ENABLE_MOVING_PHOTO: {
            bool enabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableMovingPhoto(enabled);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_UN_SET_CALLBACK: {
            ErrCode errCode = UnSetCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_ENABLE_OFFLINE_PHOTO: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableOfflinePhoto(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_SET_PHOTO_AVAILABLE_CALLBACK: {
            sptr<IStreamCapturePhotoCallback> callbackFunc = iface_cast<IStreamCapturePhotoCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetPhotoAvailableCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_SET_PHOTO_ASSET_AVAILABLE_CALLBACK: {
            sptr<IStreamCapturePhotoAssetCallback> callbackFunc = iface_cast<IStreamCapturePhotoAssetCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetPhotoAssetAvailableCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_SET_THUMBNAIL_CALLBACK: {
            sptr<IStreamCaptureThumbnailCallback> callbackFunc = iface_cast<IStreamCaptureThumbnailCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetThumbnailCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_UN_SET_PHOTO_AVAILABLE_CALLBACK: {
            ErrCode errCode = UnSetPhotoAvailableCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_UN_SET_PHOTO_ASSET_AVAILABLE_CALLBACK: {
            ErrCode errCode = UnSetPhotoAssetAvailableCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_UN_SET_THUMBNAIL_CALLBACK: {
            ErrCode errCode = UnSetThumbnailCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamCaptureIpcCode::COMMAND_CREATE_MEDIA_LIBRARY: {
            sptr<CameraPhotoProxy> photoProxy = sptr<CameraPhotoProxy>(data.ReadParcelable<CameraPhotoProxy>());
            if (!photoProxy) {
                return ERR_INVALID_DATA;
            }
            std::string uri;
            int32_t cameraShotType;
            std::string burstKey;
            int64_t timestamp = data.ReadInt64();
            ErrCode errCode = CreateMediaLibrary(photoProxy, uri, cameraShotType, burstKey, timestamp);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(uri))) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(cameraShotType)) {
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteString16(Str8ToStr16(burstKey))) {
                    return ERR_INVALID_DATA;
                }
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
