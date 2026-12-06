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

#ifndef OHOS_CAMERASTANDARD_IMECHSESSIONCALLBACK_H
#define OHOS_CAMERASTANDARD_IMECHSESSIONCALLBACK_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_metadata_info.h"
#include "camera_types.h"

using OHOS::Camera::CameraMetadata;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class IMechSessionCallbackIpcCode {
    COMMAND_ON_FOCUS_TRACKING_INFO = 0,
    COMMAND_ON_CAPTURE_SESSION_CONFIGED = 1,
    COMMAND_ON_ZOOM_INFO_CHANGE = 2,
    COMMAND_ON_SESSION_STATUS_CHANGE = 3,
    COMMAND_ON_METADATA_INFO = 4,
};

class IMechSessionCallback : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.IMechSessionCallback");

    virtual ErrCode OnFocusTrackingInfo(
        int32_t streamId,
        bool isNeedMirror,
        bool isNeedFlip,
        const std::shared_ptr<CameraMetadata>& results) = 0;

    virtual ErrCode OnCaptureSessionConfiged(
        const CaptureSessionInfo& captureSessionInfo) = 0;

    virtual ErrCode OnZoomInfoChange(
        int32_t sessionid,
        const ZoomInfo& zoomInfo) = 0;

    virtual ErrCode OnSessionStatusChange(
        int32_t sessionid,
        bool status) = 0;

    virtual ErrCode OnMetadataInfo(
        const std::shared_ptr<CameraMetadata>& results) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_IMECHSESSIONCALLBACK_H

