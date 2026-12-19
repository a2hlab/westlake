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

#include "va_device_controller_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

int32_t VADeviceControllerStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IVADeviceControllerIpcCode>(code)) {
        case IVADeviceControllerIpcCode::COMMAND_OPEN_INPUT_STREAM: {
            std::unique_ptr<VAAudioStreamProperty> prop(data.ReadParcelable<VAAudioStreamProperty>());
            if (!prop) {
                HiLog::Error(LABEL, "Read [VAAudioStreamProperty] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<VAInputStreamAttribute> attr(data.ReadParcelable<VAInputStreamAttribute>());
            if (!attr) {
                HiLog::Error(LABEL, "Read [VAInputStreamAttribute] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> inputStream;
            ErrCode errCode = OpenInputStream(*prop, *attr, inputStream);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(inputStream)) {
                    HiLog::Error(LABEL, "Write [inputStream] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IVADeviceControllerIpcCode::COMMAND_GET_PARAMETERS: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::string value;
            ErrCode errCode = GetParameters(key, value);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(value))) {
                    HiLog::Error(LABEL, "Write [value] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IVADeviceControllerIpcCode::COMMAND_SET_PARAMETERS: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::string value = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetParameters(key, value);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace AudioStandard
} // namespace OHOS
