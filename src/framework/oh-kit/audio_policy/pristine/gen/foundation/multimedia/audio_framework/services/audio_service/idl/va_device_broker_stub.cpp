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

#include "va_device_broker_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t VADeviceBrokerStub::OnRemoteRequest(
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
    switch (static_cast<IVADeviceBrokerIpcCode>(code)) {
        case IVADeviceBrokerIpcCode::COMMAND_ON_DEVICES_CONNECTED: {
            std::unique_ptr<VADevice> device(data.ReadParcelable<VADevice>());
            if (!device) {
                HiLog::Error(LABEL, "Read [VADevice] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> controller = data.ReadRemoteObject();
            if (!controller) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnDevicesConnected(*device, controller);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IVADeviceBrokerIpcCode::COMMAND_ON_DEVICES_DISCONNECTED: {
            std::unique_ptr<VADevice> device(data.ReadParcelable<VADevice>());
            if (!device) {
                HiLog::Error(LABEL, "Read [VADevice] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnDevicesDisconnected(*device);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IVADeviceBrokerIpcCode::COMMAND_SET_ASSOCIATED_MAC_ADDRESSES: {
            std::string macAddress = Str16ToStr8(data.ReadString16());
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetAssociatedMacAddresses(macAddress, isEnable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IVADeviceBrokerIpcCode::COMMAND_SET_NOISE_REDUCTION_MODE: {
            std::unique_ptr<VADevice> device(data.ReadParcelable<VADevice>());
            if (!device) {
                HiLog::Error(LABEL, "Read [VADevice] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t noiseReductionMode = data.ReadInt32();
            ErrCode errCode = SetNoiseReductionMode(*device, noiseReductionMode);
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
