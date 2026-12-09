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

#ifndef OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDPHOTOPROCESSINGSESSION_H
#define OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDPHOTOPROCESSINGSESSION_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "dps_metadata_info.h"
#include "ideferred_photo_processing_session_callback.h"

using OHOS::CameraStandard::DpsMetadata;

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

enum class IDeferredPhotoProcessingSessionIpcCode {
    COMMAND_BEGIN_SYNCHRONIZE = 0,
    COMMAND_END_SYNCHRONIZE = 1,
    COMMAND_ADD_IMAGE = 2,
    COMMAND_REMOVE_IMAGE = 3,
    COMMAND_RESTORE_IMAGE = 4,
    COMMAND_PROCESS_IMAGE = 5,
    COMMAND_CANCEL_PROCESS_IMAGE = 6,
    COMMAND_NOTIFY_PROCESS_IMAGE = 7,
};

class IDeferredPhotoProcessingSession : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.DeferredProcessing.IDeferredPhotoProcessingSession");

    virtual ErrCode BeginSynchronize() = 0;

    virtual ErrCode EndSynchronize() = 0;

    virtual ErrCode AddImage(
        const std::string& imageId,
        const DpsMetadata& metadata,
        bool discardable,
        const std::string& bundleName) = 0;

    virtual ErrCode RemoveImage(
        const std::string& imageId,
        bool restorable) = 0;

    virtual ErrCode RestoreImage(
        const std::string& imageId) = 0;

    virtual ErrCode ProcessImage(
        const std::string& appName,
        const std::string& imageId) = 0;

    virtual ErrCode CancelProcessImage(
        const std::string& imageId) = 0;

    virtual ErrCode NotifyProcessImage() = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDPHOTOPROCESSINGSESSION_H

