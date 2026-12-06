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

#ifndef OHOS_CAMERASTANDARD_ISTREAMCAPTURE_H
#define OHOS_CAMERASTANDARD_ISTREAMCAPTURE_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_metadata_info.h"
#include "camera_photo_proxy.h"
#include "camera_types.h"
#include "ibuffer_producer.h"
#include "istream_capture_callback.h"
#include "istream_capture_photo_asset_callback.h"
#include "istream_capture_photo_callback.h"
#include "istream_capture_thumbnail_callback.h"
#include "istream_common.h"
#include "picture_interface.h"

using OHOS::Camera::CameraMetadata;
using OHOS::CameraStandard::CameraPhotoProxy;
using OHOS::CameraStandard::PictureIntf;
using OHOS::CameraStandard::IStreamCommon;
using OHOS::IBufferProducer;
using OHOS::CameraStandard::IStreamCapturePhotoCallback;
using OHOS::CameraStandard::IStreamCaptureThumbnailCallback;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class IStreamCaptureIpcCode {
    COMMAND_CAPTURE = 0,
    COMMAND_CANCEL_CAPTURE = 1,
    COMMAND_SET_CALLBACK = 2,
    COMMAND_RELEASE = 3,
    COMMAND_SET_THUMBNAIL = 4,
    COMMAND_CONFIRM_CAPTURE = 5,
    COMMAND_DEFER_IMAGE_DELIVERY_FOR = 6,
    COMMAND_IS_DEFERRED_PHOTO_ENABLED = 7,
    COMMAND_IS_DEFERRED_VIDEO_ENABLED = 8,
    COMMAND_SET_BUFFER_PRODUCER_INFO = 9,
    COMMAND_SET_MOVING_PHOTO_VIDEO_CODEC_TYPE = 10,
    COMMAND_ENABLE_RAW_DELIVERY = 11,
    COMMAND_SET_CAMERA_PHOTO_ROTATION = 12,
    COMMAND_ENABLE_MOVING_PHOTO = 13,
    COMMAND_UN_SET_CALLBACK = 16,
    COMMAND_ENABLE_OFFLINE_PHOTO = 17,
    COMMAND_SET_PHOTO_AVAILABLE_CALLBACK = 18,
    COMMAND_SET_PHOTO_ASSET_AVAILABLE_CALLBACK = 19,
    COMMAND_SET_THUMBNAIL_CALLBACK = 20,
    COMMAND_UN_SET_PHOTO_AVAILABLE_CALLBACK = 21,
    COMMAND_UN_SET_PHOTO_ASSET_AVAILABLE_CALLBACK = 22,
    COMMAND_UN_SET_THUMBNAIL_CALLBACK = 23,
    COMMAND_CREATE_MEDIA_LIBRARY = 24,
};

class IStreamCapture : public IStreamCommon {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.IStreamCapture");

    virtual ErrCode Capture(
        const std::shared_ptr<CameraMetadata>& captureSettings) = 0;

    virtual ErrCode CancelCapture() = 0;

    virtual ErrCode SetCallback(
        const sptr<IStreamCaptureCallback>& callbackFunc) = 0;

    virtual ErrCode Release() = 0;

    virtual ErrCode SetThumbnail(
        bool isEnabled) = 0;

    virtual ErrCode ConfirmCapture() = 0;

    virtual ErrCode DeferImageDeliveryFor(
        int32_t type) = 0;

    virtual ErrCode IsDeferredPhotoEnabled() = 0;

    virtual ErrCode IsDeferredVideoEnabled() = 0;

    virtual ErrCode SetBufferProducerInfo(
        const std::string& bufName,
        const sptr<IBufferProducer>& producer) = 0;

    virtual ErrCode SetMovingPhotoVideoCodecType(
        int32_t videoCodecType) = 0;

    virtual ErrCode EnableRawDelivery(
        bool enabled) = 0;

    virtual ErrCode SetCameraPhotoRotation(
        bool isEnable) = 0;

    virtual ErrCode EnableMovingPhoto(
        bool enabled) = 0;

    virtual ErrCode UnSetCallback() = 0;

    virtual ErrCode EnableOfflinePhoto(
        bool isEnable) = 0;

    virtual ErrCode SetPhotoAvailableCallback(
        const sptr<IStreamCapturePhotoCallback>& callbackFunc) = 0;

    virtual ErrCode SetPhotoAssetAvailableCallback(
        const sptr<IStreamCapturePhotoAssetCallback>& callbackFunc) = 0;

    virtual ErrCode SetThumbnailCallback(
        const sptr<IStreamCaptureThumbnailCallback>& callbackFunc) = 0;

    virtual ErrCode UnSetPhotoAvailableCallback() = 0;

    virtual ErrCode UnSetPhotoAssetAvailableCallback() = 0;

    virtual ErrCode UnSetThumbnailCallback() = 0;

    virtual ErrCode CreateMediaLibrary(
        const sptr<CameraPhotoProxy>& photoProxy,
        std::string& uri,
        int32_t& cameraShotType,
        std::string& burstKey,
        int64_t timestamp) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ISTREAMCAPTURE_H

