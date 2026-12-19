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

#include "standard_audio_zone_client_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

ErrCode StandardAudioZoneClientProxy::OnAudioZoneAdd(
    const AudioZoneDescriptor& zoneDescriptor)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&zoneDescriptor)) {
        HiLog::Error(LABEL, "Write [zoneDescriptor] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_ON_AUDIO_ZONE_ADD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioZoneClientProxy::OnAudioZoneRemove(
    int32_t zoneId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(zoneId)) {
        HiLog::Error(LABEL, "Write [zoneId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_ON_AUDIO_ZONE_REMOVE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioZoneClientProxy::OnAudioZoneChange(
    int32_t zoneId,
    const AudioZoneDescriptor& zoneDescriptor,
    int32_t reason)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(zoneId)) {
        HiLog::Error(LABEL, "Write [zoneId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&zoneDescriptor)) {
        HiLog::Error(LABEL, "Write [zoneDescriptor] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(reason)) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_ON_AUDIO_ZONE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioZoneClientProxy::OnInterruptEvent(
    int32_t zoneId,
    const std::vector<std::map<AudioInterrupt, int32_t>>& ipcInterrupts,
    int32_t reason)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(zoneId)) {
        HiLog::Error(LABEL, "Write [zoneId] failed!");
        return ERR_INVALID_DATA;
    }
    if (ipcInterrupts.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(ipcInterrupts.size());
    for (auto it1 = ipcInterrupts.begin(); it1 != ipcInterrupts.end(); ++it1) {
        if ((*it1).size() > static_cast<size_t>(MAP_MAX_SIZE)) {
            HiLog::Error(LABEL, "The map size exceeds the security limit!");
            return ERR_INVALID_DATA;
        }

        data.WriteInt32((*it1).size());
        for (auto it2 = (*it1).begin(); it2 != (*it1).end(); ++it2) {
            if (!data.WriteParcelable(&(it2->first))) {
                HiLog::Error(LABEL, "Write [(it2->first)] failed!");
                return ERR_INVALID_DATA;
            }
            if (!data.WriteInt32((it2->second))) {
                HiLog::Error(LABEL, "Write [(it2->second)] failed!");
                return ERR_INVALID_DATA;
            }
        }
    }
    if (!data.WriteInt32(reason)) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_ON_INTERRUPT_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioZoneClientProxy::OnInterruptEvent(
    int32_t zoneId,
    const std::string& deviceTag,
    const std::vector<std::map<AudioInterrupt, int32_t>>& ipcInterrupts,
    int32_t reason)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(zoneId)) {
        HiLog::Error(LABEL, "Write [zoneId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(deviceTag))) {
        HiLog::Error(LABEL, "Write [deviceTag] failed!");
        return ERR_INVALID_DATA;
    }
    if (ipcInterrupts.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(ipcInterrupts.size());
    for (auto it3 = ipcInterrupts.begin(); it3 != ipcInterrupts.end(); ++it3) {
        if ((*it3).size() > static_cast<size_t>(MAP_MAX_SIZE)) {
            HiLog::Error(LABEL, "The map size exceeds the security limit!");
            return ERR_INVALID_DATA;
        }

        data.WriteInt32((*it3).size());
        for (auto it4 = (*it3).begin(); it4 != (*it3).end(); ++it4) {
            if (!data.WriteParcelable(&(it4->first))) {
                HiLog::Error(LABEL, "Write [(it4->first)] failed!");
                return ERR_INVALID_DATA;
            }
            if (!data.WriteInt32((it4->second))) {
                HiLog::Error(LABEL, "Write [(it4->second)] failed!");
                return ERR_INVALID_DATA;
            }
        }
    }
    if (!data.WriteInt32(reason)) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_ON_INTERRUPT_EVENT_IN_INT_IN_STRING_IN_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT_IN_INT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioZoneClientProxy::SetSystemVolume(
    int32_t zoneId,
    int32_t deviceType,
    int32_t volumeType,
    int32_t volumeLevel,
    int32_t volumeDegree,
    int32_t volumeFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(zoneId)) {
        HiLog::Error(LABEL, "Write [zoneId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeLevel)) {
        HiLog::Error(LABEL, "Write [volumeLevel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeDegree)) {
        HiLog::Error(LABEL, "Write [volumeDegree] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeFlag)) {
        HiLog::Error(LABEL, "Write [volumeFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_SET_SYSTEM_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioZoneClientProxy::GetSystemVolume(
    int32_t zoneId,
    int32_t deviceType,
    int32_t volumeType,
    int32_t& outVolume)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(zoneId)) {
        HiLog::Error(LABEL, "Write [zoneId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_GET_SYSTEM_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_GET_SYSTEM_VOLUME));
        return errCode;
    }

    outVolume = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardAudioZoneClientProxy::GetSystemVolumeDegree(
    int32_t zoneId,
    int32_t deviceType,
    int32_t volumeType,
    int32_t& outVolume)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(zoneId)) {
        HiLog::Error(LABEL, "Write [zoneId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioZoneClientIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE));
        return errCode;
    }

    outVolume = reply.ReadInt32();
    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
