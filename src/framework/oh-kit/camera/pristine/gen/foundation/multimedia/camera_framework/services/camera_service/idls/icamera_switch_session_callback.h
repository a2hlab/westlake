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

#ifndef OHOS_CAMERASTANDARD_ICAMERASWITCHSESSIONCALLBACK_H
#define OHOS_CAMERASTANDARD_ICAMERASWITCHSESSIONCALLBACK_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_metadata_info.h"
#include "camera_types.h"

using OHOS::Camera::CameraMetadata;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class ICameraSwitchSessionCallbackIpcCode {
    COMMAND_ON_CAMERA_ACTIVE = 0,
    COMMAND_ON_CAMERA_UNACTIVE = 1,
    COMMAND_ON_CAMERA_SWITCH = 2,
};

class ICameraSwitchSessionCallback : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.ICameraSwitchSessionCallback");

    virtual ErrCode OnCameraActive(
        const std::string& cameraId,
        bool isRegisterCameraSwitchCallback,
        const CaptureSessionInfo& sessionInfo) = 0;

    virtual ErrCode OnCameraUnactive(
        const std::string& cameraId) = 0;

    virtual ErrCode OnCameraSwitch(
        const std::string& oriCameraId,
        const std::string& destCameraId,
        bool status) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ICAMERASWITCHSESSIONCALLBACK_H

