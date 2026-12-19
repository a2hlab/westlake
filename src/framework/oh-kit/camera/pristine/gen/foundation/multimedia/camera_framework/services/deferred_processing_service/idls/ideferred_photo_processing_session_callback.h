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

#ifndef OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDPHOTOPROCESSINGSESSIONCALLBACK_H
#define OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDPHOTOPROCESSINGSESSIONCALLBACK_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "deferred_processing_types.h"
#include "deferred_type.h"
#include "dps_metadata_info.h"
#include "ipc_file_descriptor.h"
#include "picture_interface.h"

using OHOS::IPCFileDescriptor;
using OHOS::CameraStandard::PictureIntf;
using OHOS::CameraStandard::DpsMetadata;
using OHOS::CameraStandard::ImageFd;

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

enum class IDeferredPhotoProcessingSessionCallbackIpcCode {
    COMMAND_ON_PROCESS_IMAGE_DONE = 0,
    COMMAND_ON_ERROR = 1,
    COMMAND_ON_STATE_CHANGED = 2,
    COMMAND_ON_DELIVERY_LOW_QUALITY_IMAGE = 3,
    COMMAND_ON_PROCESS_IMAGE_DONE_IN_STRING_IN_SHARED_PTR_PICTUREINTF_IN_DPSMETADATA = 4,
    COMMAND_ON_DELIVERY_LOW_QUALITY_LCD = 5,
    COMMAND_ON_PROCESS_IMAGE_DONE_IN_STRING_IN_IMAGEFD_VECTOR_IN_SHARED_PTR_PICTUREINTF_IN_DPSMETADATA = 6,
};

class IDeferredPhotoProcessingSessionCallback : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.DeferredProcessing.IDeferredPhotoProcessingSessionCallback");

    virtual ErrCode OnProcessImageDone(
        const std::string& imageId,
        const sptr<IPCFileDescriptor>& ipcFd,
        int64_t bytes,
        uint32_t cloudImageEnhanceFlag) = 0;

    virtual ErrCode OnError(
        const std::string& imageId,
        ErrorCode errorCode) = 0;

    virtual ErrCode OnStateChanged(
        StatusCode status) = 0;

    virtual ErrCode OnDeliveryLowQualityImage(
        const std::string& imageId,
        const std::shared_ptr<PictureIntf>& picture) = 0;

    virtual ErrCode OnProcessImageDone(
        const std::string& imageId,
        const std::shared_ptr<PictureIntf>& picture,
        const DpsMetadata& dpsMetaData) = 0;

    virtual ErrCode OnDeliveryLowQualityLcd(
        const std::string& imageId,
        const std::shared_ptr<PictureIntf>& picture) = 0;

    virtual ErrCode OnProcessImageDone(
        const std::string& imageId,
        const std::vector<ImageFd>& imageFds,
        const std::shared_ptr<PictureIntf>& lcdImage,
        const DpsMetadata& dpsMetaData) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDPHOTOPROCESSINGSESSIONCALLBACK_H

