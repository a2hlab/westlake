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

#include "standard_audio_routing_manager_listener_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

ErrCode StandardAudioRoutingManagerListenerProxy::OnDistributedRoutingRoleChange(
    const std::shared_ptr<AudioDeviceDescriptor>& descriptor,
    int32_t type)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(descriptor.get())) {
        HiLog::Error(LABEL, "Write [descriptor] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(type)) {
        HiLog::Error(LABEL, "Write [type] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_ROUTING_ROLE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_ROUTING_ROLE_CHANGE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioRoutingManagerListenerProxy::OnAudioOutputDeviceRefined(
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
    const FetchDeviceInfo& fetchDeviceInfo)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (descs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(descs.size());
    for (auto it1 = descs.begin(); it1 != descs.end(); ++it1) {
        if (!data.WriteParcelable((*it1).get())) {
            HiLog::Error(LABEL, "Write [(*it1)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteParcelable(&fetchDeviceInfo)) {
        HiLog::Error(LABEL, "Write [fetchDeviceInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_OUTPUT_DEVICE_REFINED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_OUTPUT_DEVICE_REFINED));
        return errCode;
    }

    descs.clear();
    int32_t descsSize = reply.ReadInt32();
    if (descsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < descsSize; ++i2) {
        std::shared_ptr<AudioDeviceDescriptor> value2 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value2) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        descs.push_back(value2);
    }
    return ERR_OK;
}

ErrCode StandardAudioRoutingManagerListenerProxy::OnAudioInputDeviceRefined(
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
    int32_t routerType,
    int32_t sourceType,
    int32_t clientUid,
    int32_t audioPipeType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (descs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(descs.size());
    for (auto it3 = descs.begin(); it3 != descs.end(); ++it3) {
        if (!data.WriteParcelable((*it3).get())) {
            HiLog::Error(LABEL, "Write [(*it3)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(routerType)) {
        HiLog::Error(LABEL, "Write [routerType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(sourceType)) {
        HiLog::Error(LABEL, "Write [sourceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(clientUid)) {
        HiLog::Error(LABEL, "Write [clientUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(audioPipeType)) {
        HiLog::Error(LABEL, "Write [audioPipeType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_INPUT_DEVICE_REFINED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_INPUT_DEVICE_REFINED));
        return errCode;
    }

    descs.clear();
    int32_t descsSize = reply.ReadInt32();
    if (descsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i4 = 0; i4 < descsSize; ++i4) {
        std::shared_ptr<AudioDeviceDescriptor> value4 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value4) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        descs.push_back(value4);
    }
    return ERR_OK;
}

ErrCode StandardAudioRoutingManagerListenerProxy::GetSplitInfoRefined(
    std::string& splitInfo)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_GET_SPLIT_INFO_REFINED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_GET_SPLIT_INFO_REFINED));
        return errCode;
    }

    splitInfo = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode StandardAudioRoutingManagerListenerProxy::OnDistributedOutputChange(
    bool isRemote)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isRemote ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isRemote] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_OUTPUT_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_OUTPUT_CHANGE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioRoutingManagerListenerProxy::OnAudioDupDeviceRefined(
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
    const FetchDeviceInfo& fetchDeviceInfo)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (descs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(descs.size());
    for (auto it5 = descs.begin(); it5 != descs.end(); ++it5) {
        if (!data.WriteParcelable((*it5).get())) {
            HiLog::Error(LABEL, "Write [(*it5)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteParcelable(&fetchDeviceInfo)) {
        HiLog::Error(LABEL, "Write [fetchDeviceInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_DUP_DEVICE_REFINED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_AUDIO_DUP_DEVICE_REFINED));
        return errCode;
    }

    descs.clear();
    int32_t descsSize = reply.ReadInt32();
    if (descsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i6 = 0; i6 < descsSize; ++i6) {
        std::shared_ptr<AudioDeviceDescriptor> value6 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value6) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        descs.push_back(value6);
    }
    return ERR_OK;
}

ErrCode StandardAudioRoutingManagerListenerProxy::OnDistributedServiceOnline()
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_SERVICE_ONLINE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_ON_DISTRIBUTED_SERVICE_ONLINE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioRoutingManagerListenerProxy::SetSplitModeReadyRefined()
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_SET_SPLIT_MODE_READY_REFINED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioRoutingManagerListenerIpcCode::COMMAND_SET_SPLIT_MODE_READY_REFINED));
        return errCode;
    }

    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
