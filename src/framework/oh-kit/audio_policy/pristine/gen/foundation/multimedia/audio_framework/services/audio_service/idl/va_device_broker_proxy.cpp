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

#include "va_device_broker_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

ErrCode VADeviceBrokerProxy::OnDevicesConnected(
    const VADevice& device,
    const sptr<IRemoteObject>& controller)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&device)) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(controller)) {
        HiLog::Error(LABEL, "Write [controller] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IVADeviceBrokerIpcCode::COMMAND_ON_DEVICES_CONNECTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IVADeviceBrokerIpcCode::COMMAND_ON_DEVICES_CONNECTED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode VADeviceBrokerProxy::OnDevicesDisconnected(
    const VADevice& device)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&device)) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IVADeviceBrokerIpcCode::COMMAND_ON_DEVICES_DISCONNECTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IVADeviceBrokerIpcCode::COMMAND_ON_DEVICES_DISCONNECTED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode VADeviceBrokerProxy::SetAssociatedMacAddresses(
    const std::string& macAddress,
    bool isEnable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(macAddress))) {
        HiLog::Error(LABEL, "Write [macAddress] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isEnable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isEnable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IVADeviceBrokerIpcCode::COMMAND_SET_ASSOCIATED_MAC_ADDRESSES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IVADeviceBrokerIpcCode::COMMAND_SET_ASSOCIATED_MAC_ADDRESSES));
        return errCode;
    }

    return ERR_OK;
}

ErrCode VADeviceBrokerProxy::SetNoiseReductionMode(
    const VADevice& device,
    int32_t noiseReductionMode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&device)) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(noiseReductionMode)) {
        HiLog::Error(LABEL, "Write [noiseReductionMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IVADeviceBrokerIpcCode::COMMAND_SET_NOISE_REDUCTION_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IVADeviceBrokerIpcCode::COMMAND_SET_NOISE_REDUCTION_MODE));
        return errCode;
    }

    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
