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

#ifndef OHOS_CAMERASTANDARD_ICAMERADEVICESERVICE_H
#define OHOS_CAMERASTANDARD_ICAMERADEVICESERVICE_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_metadata_info.h"
#include "camera_types.h"
#include "icamera_device_service_callback.h"

using OHOS::Camera::CameraMetadata;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class ICameraDeviceServiceIpcCode {
    COMMAND_OPEN = 0,
    COMMAND_CLOSE = 1,
    COMMAND_RELEASE = 2,
    COMMAND_SET_CALLBACK = 3,
    COMMAND_UPDATE_SETTING = 4,
    COMMAND_GET_ENABLED_RESULTS = 5,
    COMMAND_ENABLE_RESULT = 6,
    COMMAND_DISABLE_RESULT = 7,
    COMMAND_GET_STATUS = 8,
    COMMAND_SET_USED_AS_POSITION = 9,
    COMMAND_CLOSE_DELAYED = 10,
    COMMAND_UN_SET_CALLBACK = 11,
    COMMAND_OPEN_IN_INT = 12,
    COMMAND_SET_DEVICE_RETRY_TIME = 13,
    COMMAND_OPEN_SECURE_CAMERA = 14,
    COMMAND_SET_USE_PHYSICAL_CAMERA_ORIENTATION = 15,
    COMMAND_GET_NATURAL_DIRECTION_CORRECT = 16,
    COMMAND_SET_MDM_CHECK = 17,
    COMMAND_SET_CAMERA_ID_TRANSFORM = 18,
    COMMAND_SET_FIRST_CALLER_TOKEN_I_D = 19,
    COMMAND_OPEN_IN_CALLERDEVICEINFO = 20,
};

class ICameraDeviceService : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.ICameraDeviceService");

    virtual ErrCode Open() = 0;

    virtual ErrCode Close() = 0;

    virtual ErrCode Release() = 0;

    virtual ErrCode SetCallback(
        const sptr<ICameraDeviceServiceCallback>& callbackFunc) = 0;

    virtual ErrCode UpdateSetting(
        const std::shared_ptr<CameraMetadata>& settings) = 0;

    virtual ErrCode GetEnabledResults(
        std::vector<int32_t>& results) = 0;

    virtual ErrCode EnableResult(
        const std::vector<int32_t>& results) = 0;

    virtual ErrCode DisableResult(
        const std::vector<int32_t>& results) = 0;

    virtual ErrCode GetStatus(
        const std::shared_ptr<CameraMetadata>& metaIn,
        std::shared_ptr<CameraMetadata>& metaOut) = 0;

    virtual ErrCode SetUsedAsPosition(
        uint8_t value) = 0;

    virtual ErrCode closeDelayed() = 0;

    virtual ErrCode UnSetCallback() = 0;

    virtual ErrCode Open(
        int32_t concurrentTypeofcamera) = 0;

    virtual ErrCode SetDeviceRetryTime() = 0;

    virtual ErrCode OpenSecureCamera(
        uint64_t& secureSeqId) = 0;

    virtual ErrCode SetUsePhysicalCameraOrientation(
        bool isUsed) = 0;

    virtual ErrCode GetNaturalDirectionCorrect(
        bool& isNaturalDirectionCorrect) = 0;

    virtual ErrCode SetMdmCheck(
        bool mdmCheck) = 0;

    virtual ErrCode SetCameraIdTransform(
        const std::string& originCameraId) = 0;

    virtual ErrCode SetFirstCallerTokenID(
        uint32_t tokenId) = 0;

    virtual ErrCode Open(
        const CallerDeviceInfo& callerInfo) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ICAMERADEVICESERVICE_H

