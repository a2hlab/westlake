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

#include "camera_service_callback_proxy.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

ErrCode CameraServiceCallbackProxy::OnCameraStatusChanged(
    const std::string& cameraId,
    int32_t status,
    const std::string& bundleName)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(cameraId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(status)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(bundleName))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICameraServiceCallbackIpcCode::COMMAND_ON_CAMERA_STATUS_CHANGED), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode CameraServiceCallbackProxy::OnFlashlightStatusChanged(
    const std::string& cameraId,
    int32_t status)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(cameraId))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(status)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICameraServiceCallbackIpcCode::COMMAND_ON_FLASHLIGHT_STATUS_CHANGED), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}
} // namespace CameraStandard
} // namespace OHOS
