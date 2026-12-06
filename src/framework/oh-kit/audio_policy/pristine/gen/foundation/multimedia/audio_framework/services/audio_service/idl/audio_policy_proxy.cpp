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

#include "audio_policy_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

ErrCode AudioPolicyProxy::GetMaxVolumeLevel(
    int32_t volumeType,
    int32_t& volumeLevel,
    int32_t deviceType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_VOLUME_LEVEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_VOLUME_LEVEL));
        return errCode;
    }

    volumeLevel = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetMinVolumeLevel(
    int32_t volumeType,
    int32_t& volumeLevel,
    int32_t deviceType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_LEVEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_LEVEL));
        return errCode;
    }

    volumeLevel = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSystemVolumeLevelLegacy(
    int32_t streamTypeIn,
    int32_t volumeLevel)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamTypeIn)) {
        HiLog::Error(LABEL, "Write [streamTypeIn] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeLevel)) {
        HiLog::Error(LABEL, "Write [volumeLevel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL_LEGACY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL_LEGACY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSystemVolumeLevel(
    int32_t volumeType,
    int32_t volumeLevel,
    int32_t volumeFlag,
    int32_t uid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeLevel)) {
        HiLog::Error(LABEL, "Write [volumeLevel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeFlag)) {
        HiLog::Error(LABEL, "Write [volumeFlag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSystemAppVolumePercentageForUid(
    int32_t appUid,
    int32_t volumePercentage)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appUid)) {
        HiLog::Error(LABEL, "Write [appUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumePercentage)) {
        HiLog::Error(LABEL, "Write [volumePercentage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_APP_VOLUME_PERCENTAGE_FOR_UID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_APP_VOLUME_PERCENTAGE_FOR_UID));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAppVolumeMuted(
    int32_t appUid,
    bool muted,
    int32_t volumeFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appUid)) {
        HiLog::Error(LABEL, "Write [appUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(muted ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [muted] failed!");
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_APP_VOLUME_MUTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_APP_VOLUME_MUTED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAppRingMuted(
    int32_t appUid,
    bool muted)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appUid)) {
        HiLog::Error(LABEL, "Write [appUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(muted ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [muted] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_APP_RING_MUTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_APP_RING_MUTED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAdjustVolumeForZone(
    int32_t zoneId)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ADJUST_VOLUME_FOR_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ADJUST_VOLUME_FOR_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsAppVolumeMute(
    int32_t appUid,
    bool muted,
    bool& isMute)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appUid)) {
        HiLog::Error(LABEL, "Write [appUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(muted ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [muted] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_APP_VOLUME_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_APP_VOLUME_MUTE));
        return errCode;
    }

    isMute = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSelfAppVolumeLevel(
    int32_t volumeLevel,
    int32_t volumeFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeLevel)) {
        HiLog::Error(LABEL, "Write [volumeLevel] failed!");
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SELF_APP_VOLUME_LEVEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SELF_APP_VOLUME_LEVEL));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSystemVolumeLevelWithDevice(
    int32_t volumeType,
    int32_t volumeLevel,
    int32_t deviceType,
    int32_t volumeFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeLevel)) {
        HiLog::Error(LABEL, "Write [volumeLevel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL_WITH_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_LEVEL_WITH_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSystemVolumeLevel(
    int32_t volumeType,
    int32_t uid,
    int32_t& volumeLevel)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_LEVEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_LEVEL));
        return errCode;
    }

    volumeLevel = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSystemAppVolumePercentageForUid(
    int32_t appUid,
    int32_t& volumePercentage)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appUid)) {
        HiLog::Error(LABEL, "Write [appUid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_APP_VOLUME_PERCENTAGE_FOR_UID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_APP_VOLUME_PERCENTAGE_FOR_UID));
        return errCode;
    }

    volumePercentage = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSelfAppVolumeLevel(
    int32_t& volumeLevel)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SELF_APP_VOLUME_LEVEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SELF_APP_VOLUME_LEVEL));
        return errCode;
    }

    volumeLevel = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetStreamMuteLegacy(
    int32_t volumeType,
    bool mute,
    int32_t deviceType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(mute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [mute] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_STREAM_MUTE_LEGACY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_STREAM_MUTE_LEGACY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetStreamMute(
    int32_t volumeType,
    bool mute,
    int32_t deviceType,
    int32_t volumeFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(mute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [mute] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_STREAM_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_STREAM_MUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetStreamMute(
    int32_t volumeType,
    bool& retMute)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_MUTE));
        return errCode;
    }

    retMute = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsStreamActive(
    int32_t volumeType,
    bool& retActive)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_STREAM_ACTIVE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_STREAM_ACTIVE));
        return errCode;
    }

    retActive = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsStreamActiveByStreamUsage(
    int32_t streamUsage,
    bool& active)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_STREAM_ACTIVE_BY_STREAM_USAGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_STREAM_ACTIVE_BY_STREAM_USAGE));
        return errCode;
    }

    active = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetDeviceActive(
    int32_t deviceType,
    bool active,
    int32_t uid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(active ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [active] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEVICE_ACTIVE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEVICE_ACTIVE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsDeviceActive(
    int32_t deviceType,
    bool& retActive)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_DEVICE_ACTIVE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_DEVICE_ACTIVE));
        return errCode;
    }

    retActive = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetActiveOutputDevice(
    int32_t& retDeviceType)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_OUTPUT_DEVICE));
        return errCode;
    }

    retDeviceType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetActiveInputDevice(
    int32_t& deviceType)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_INPUT_DEVICE));
        return errCode;
    }

    deviceType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetRingerModeLegacy(
    int32_t ringMode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(ringMode)) {
        HiLog::Error(LABEL, "Write [ringMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_RINGER_MODE_LEGACY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_RINGER_MODE_LEGACY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetRingerMode(
    int32_t ringMode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(ringMode)) {
        HiLog::Error(LABEL, "Write [ringMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_RINGER_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_RINGER_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetRingerMode(
    int32_t& retRingMode)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_RINGER_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_RINGER_MODE));
        return errCode;
    }

    retRingMode = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioScene(
    int32_t scene)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(scene)) {
        HiLog::Error(LABEL, "Write [scene] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SCENE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SCENE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioScene(
    int32_t& retScene)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_SCENE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_SCENE));
        return errCode;
    }

    retScene = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetMicrophoneMute(
    bool isMute)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isMute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isMute] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetMicrophoneMuteAudioConfig(
    bool isMute)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isMute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isMute] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE_AUDIO_CONFIG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE_AUDIO_CONFIG));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsMicrophoneMuteLegacy(
    bool& retIsMute)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_MICROPHONE_MUTE_LEGACY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_MICROPHONE_MUTE_LEGACY));
        return errCode;
    }

    retIsMute = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsMicrophoneMute(
    bool& retIsMute)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_MICROPHONE_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_MICROPHONE_MUTE));
        return errCode;
    }

    retIsMute = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioInterruptCallback(
    uint32_t sessionID,
    const sptr<IRemoteObject>& object,
    uint32_t clientUid,
    int32_t zoneId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sessionID)) {
        HiLog::Error(LABEL, "Write [sessionID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(clientUid)) {
        HiLog::Error(LABEL, "Write [clientUid] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_INTERRUPT_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_INTERRUPT_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnsetAudioInterruptCallback(
    uint32_t sessionID,
    int32_t zoneID)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sessionID)) {
        HiLog::Error(LABEL, "Write [sessionID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(zoneID)) {
        HiLog::Error(LABEL, "Write [zoneID] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_INTERRUPT_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_INTERRUPT_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioRouteCallback(
    uint32_t sessionID,
    const sptr<IRemoteObject>& object,
    uint32_t clientUid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sessionID)) {
        HiLog::Error(LABEL, "Write [sessionID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(clientUid)) {
        HiLog::Error(LABEL, "Write [clientUid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_ROUTE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_ROUTE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnsetAudioRouteCallback(
    uint32_t sessionID)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sessionID)) {
        HiLog::Error(LABEL, "Write [sessionID] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_ROUTE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_ROUTE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetQueryClientTypeCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_QUERY_CLIENT_TYPE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_QUERY_CLIENT_TYPE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioClientInfoMgrCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_CLIENT_INFO_MGR_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_CLIENT_INFO_MGR_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioVKBInfoMgrCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_V_K_B_INFO_MGR_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_V_K_B_INFO_MGR_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::CheckVKBInfo(
    const std::string& bundleName,
    bool& isValid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(bundleName))) {
        HiLog::Error(LABEL, "Write [bundleName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CHECK_V_K_B_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CHECK_V_K_B_INFO));
        return errCode;
    }

    isValid = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetQueryBundleNameListCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_QUERY_BUNDLE_NAME_LIST_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_QUERY_BUNDLE_NAME_LIST_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ActivateAudioInterrupt(
    const AudioInterrupt& audioInterrupt,
    int32_t zoneID,
    bool isUpdatedAudioStrategy)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&audioInterrupt)) {
        HiLog::Error(LABEL, "Write [audioInterrupt] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(zoneID)) {
        HiLog::Error(LABEL, "Write [zoneID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isUpdatedAudioStrategy ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isUpdatedAudioStrategy] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ACTIVATE_AUDIO_INTERRUPT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ACTIVATE_AUDIO_INTERRUPT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::DeactivateAudioInterrupt(
    const AudioInterrupt& audioInterrupt,
    int32_t zoneId,
    bool isRemoveFocusHis)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&audioInterrupt)) {
        HiLog::Error(LABEL, "Write [audioInterrupt] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(zoneId)) {
        HiLog::Error(LABEL, "Write [zoneId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isRemoveFocusHis ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isRemoveFocusHis] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DEACTIVATE_AUDIO_INTERRUPT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DEACTIVATE_AUDIO_INTERRUPT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioManagerInterruptCallback(
    int32_t clientId,
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientId)) {
        HiLog::Error(LABEL, "Write [clientId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_MANAGER_INTERRUPT_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_MANAGER_INTERRUPT_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnsetAudioManagerInterruptCallback(
    int32_t clientId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientId)) {
        HiLog::Error(LABEL, "Write [clientId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_MANAGER_INTERRUPT_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_MANAGER_INTERRUPT_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RequestAudioFocus(
    int32_t clientId,
    const AudioInterrupt& audioInterrupt)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientId)) {
        HiLog::Error(LABEL, "Write [clientId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&audioInterrupt)) {
        HiLog::Error(LABEL, "Write [audioInterrupt] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REQUEST_AUDIO_FOCUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REQUEST_AUDIO_FOCUS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::AbandonAudioFocus(
    int32_t clientId,
    const AudioInterrupt& audioInterrupt)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientId)) {
        HiLog::Error(LABEL, "Write [clientId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&audioInterrupt)) {
        HiLog::Error(LABEL, "Write [audioInterrupt] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ABANDON_AUDIO_FOCUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ABANDON_AUDIO_FOCUS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetStreamInFocus(
    int32_t zoneId,
    int32_t& retStreamType)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_IN_FOCUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_IN_FOCUS));
        return errCode;
    }

    retStreamType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSessionInfoInFocus(
    AudioInterrupt& audioInterrupt,
    int32_t zoneId)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SESSION_INFO_IN_FOCUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SESSION_INFO_IN_FOCUS));
        return errCode;
    }

    std::unique_ptr<AudioInterrupt> audioInterruptInfo(reply.ReadParcelable<AudioInterrupt>());
    if (audioInterruptInfo != nullptr) {
        audioInterrupt = *audioInterruptInfo;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetDevices(
    int32_t deviceFlag,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceFlag)) {
        HiLog::Error(LABEL, "Write [deviceFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DEVICES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DEVICES));
        return errCode;
    }

    int32_t retDevicesListSize = reply.ReadInt32();
    if (retDevicesListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i1 = 0; i1 < retDevicesListSize; ++i1) {
        std::shared_ptr<AudioDeviceDescriptor> value1 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value1) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retDevicesList.push_back(value1);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsEnhancedRoutingSupported(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ENHANCED_ROUTING_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ENHANCED_ROUTING_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SelectOutputDevice(
    const sptr<AudioRendererFilter>& audioRendererFilter,
    const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors,
    int32_t audioDeviceSelectMode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(audioRendererFilter)) {
        HiLog::Error(LABEL, "Write [audioRendererFilter] failed!");
        return ERR_INVALID_DATA;
    }
    if (audioDeviceDescriptors.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(audioDeviceDescriptors.size());
    for (auto it2 = audioDeviceDescriptors.begin(); it2 != audioDeviceDescriptors.end(); ++it2) {
        if (!data.WriteParcelable((*it2).get())) {
            HiLog::Error(LABEL, "Write [(*it2)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(audioDeviceSelectMode)) {
        HiLog::Error(LABEL, "Write [audioDeviceSelectMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SELECT_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SELECT_OUTPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSelectedDeviceInfo(
    int32_t uid,
    int32_t pid,
    int32_t streamType,
    std::string& retStr)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamType)) {
        HiLog::Error(LABEL, "Write [streamType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SELECTED_DEVICE_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SELECTED_DEVICE_INFO));
        return errCode;
    }

    retStr = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SelectInputDevice(
    const sptr<AudioCapturerFilter>& audioCapturerFilter,
    const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(audioCapturerFilter)) {
        HiLog::Error(LABEL, "Write [audioCapturerFilter] failed!");
        return ERR_INVALID_DATA;
    }
    if (audioDeviceDescriptors.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(audioDeviceDescriptors.size());
    for (auto it3 = audioDeviceDescriptors.begin(); it3 != audioDeviceDescriptors.end(); ++it3) {
        if (!data.WriteParcelable((*it3).get())) {
            HiLog::Error(LABEL, "Write [(*it3)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SELECT_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SELECT_INPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::CreateRendererClient(
    std::shared_ptr<AudioStreamDescriptor>& streamDesc,
    uint32_t& flag,
    uint32_t& sessionId,
    std::string& networkId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(streamDesc.get())) {
        HiLog::Error(LABEL, "Write [streamDesc] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CREATE_RENDERER_CLIENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CREATE_RENDERER_CLIENT));
        return errCode;
    }

    streamDesc = std::shared_ptr<AudioStreamDescriptor>(reply.ReadParcelable<AudioStreamDescriptor>());
    if (!streamDesc) {
        HiLog::Error(LABEL, "Read [AudioStreamDescriptor] failed!");
        return ERR_INVALID_DATA;
    }
    flag = reply.ReadUint32();
    sessionId = reply.ReadUint32();
    networkId = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode AudioPolicyProxy::CreateCapturerClient(
    const std::shared_ptr<AudioStreamDescriptor>& streamDesc,
    uint32_t& flag,
    uint32_t& sessionId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(streamDesc.get())) {
        HiLog::Error(LABEL, "Write [streamDesc] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CREATE_CAPTURER_CLIENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CREATE_CAPTURER_CLIENT));
        return errCode;
    }

    flag = reply.ReadUint32();
    sessionId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::RegisterTracker(
    int32_t mode,
    const AudioStreamChangeInfo& streamChangeInfo,
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(mode)) {
        HiLog::Error(LABEL, "Write [mode] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&streamChangeInfo)) {
        HiLog::Error(LABEL, "Write [streamChangeInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REGISTER_TRACKER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REGISTER_TRACKER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UpdateTracker(
    int32_t mode,
    const AudioStreamChangeInfo& streamChangeInfo)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(mode)) {
        HiLog::Error(LABEL, "Write [mode] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&streamChangeInfo)) {
        HiLog::Error(LABEL, "Write [streamChangeInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_TRACKER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_TRACKER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetCurrentRendererChangeInfos(
    std::vector<std::shared_ptr<AudioRendererChangeInfo>>& audioRendererChangeInfos)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CURRENT_RENDERER_CHANGE_INFOS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CURRENT_RENDERER_CHANGE_INFOS));
        return errCode;
    }

    int32_t audioRendererChangeInfosSize = reply.ReadInt32();
    if (audioRendererChangeInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i4 = 0; i4 < audioRendererChangeInfosSize; ++i4) {
        std::shared_ptr<AudioRendererChangeInfo> value4 = std::shared_ptr<AudioRendererChangeInfo>(reply.ReadParcelable<AudioRendererChangeInfo>());
        if (!value4) {
            HiLog::Error(LABEL, "Read [AudioRendererChangeInfo] failed!");
            return ERR_INVALID_DATA;
        }
        audioRendererChangeInfos.push_back(value4);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetCurrentCapturerChangeInfos(
    std::vector<std::shared_ptr<AudioCapturerChangeInfo>>& audioCapturerChangeInfos)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CURRENT_CAPTURER_CHANGE_INFOS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CURRENT_CAPTURER_CHANGE_INFOS));
        return errCode;
    }

    int32_t audioCapturerChangeInfosSize = reply.ReadInt32();
    if (audioCapturerChangeInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i5 = 0; i5 < audioCapturerChangeInfosSize; ++i5) {
        std::shared_ptr<AudioCapturerChangeInfo> value5 = std::shared_ptr<AudioCapturerChangeInfo>(reply.ReadParcelable<AudioCapturerChangeInfo>());
        if (!value5) {
            HiLog::Error(LABEL, "Read [AudioCapturerChangeInfo] failed!");
            return ERR_INVALID_DATA;
        }
        audioCapturerChangeInfos.push_back(value5);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetLowPowerVolume(
    int32_t streamId,
    float volume)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteFloat(volume)) {
        HiLog::Error(LABEL, "Write [volume] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_LOW_POWER_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_LOW_POWER_VOLUME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetLowPowerVolume(
    int32_t streamId,
    float& retVolume)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_LOW_POWER_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_LOW_POWER_VOLUME));
        return errCode;
    }

    retVolume = reply.ReadFloat();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::UpdateStreamState(
    int32_t clientUid,
    int32_t streamSetState,
    int32_t streamUsage)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientUid)) {
        HiLog::Error(LABEL, "Write [clientUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamSetState)) {
        HiLog::Error(LABEL, "Write [streamSetState] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_STREAM_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_STREAM_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSingleStreamVolume(
    int32_t streamId,
    float& retVolume)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SINGLE_STREAM_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SINGLE_STREAM_VOLUME));
        return errCode;
    }

    retVolume = reply.ReadFloat();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetVolumeGroupInfos(
    const std::string& networkId,
    std::vector<sptr<VolumeGroupInfo>>& infos)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(networkId))) {
        HiLog::Error(LABEL, "Write [networkId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_VOLUME_GROUP_INFOS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_VOLUME_GROUP_INFOS));
        return errCode;
    }

    int32_t infosSize = reply.ReadInt32();
    if (infosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i6 = 0; i6 < infosSize; ++i6) {
        sptr<VolumeGroupInfo> value6 = sptr<VolumeGroupInfo>(reply.ReadParcelable<VolumeGroupInfo>());
        if (!value6) {
            HiLog::Error(LABEL, "Read [VolumeGroupInfo] failed!");
            return ERR_INVALID_DATA;
        }
        infos.push_back(value6);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetNetworkIdByGroupId(
    int32_t groupId,
    std::string& networkId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(groupId)) {
        HiLog::Error(LABEL, "Write [groupId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_NETWORK_ID_BY_GROUP_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_NETWORK_ID_BY_GROUP_ID));
        return errCode;
    }

    networkId = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetToneConfig(
    int32_t ltonetype,
    const std::string& countryCode,
    std::shared_ptr<ToneInfo>& config)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(ltonetype)) {
        HiLog::Error(LABEL, "Write [ltonetype] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(countryCode))) {
        HiLog::Error(LABEL, "Write [countryCode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_TONE_CONFIG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_TONE_CONFIG));
        return errCode;
    }

    config = std::shared_ptr<ToneInfo>(reply.ReadParcelable<ToneInfo>());
    if (!config) {
        HiLog::Error(LABEL, "Read [ToneInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSupportedTones(
    const std::string& countryCode,
    std::vector<int32_t>& tones)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(countryCode))) {
        HiLog::Error(LABEL, "Write [countryCode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_TONES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_TONES));
        return errCode;
    }

    int32_t tonesSize = reply.ReadInt32();
    if (tonesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i7 = 0; i7 < tonesSize; ++i7) {
        int32_t value7 = reply.ReadInt32();
        tones.push_back(value7);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetPreferredOutputDeviceDescriptors(
    const AudioRendererInfo& rendererInfo,
    bool forceNoBTPermission,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&rendererInfo)) {
        HiLog::Error(LABEL, "Write [rendererInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(forceNoBTPermission ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [forceNoBTPermission] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_PREFERRED_OUTPUT_DEVICE_DESCRIPTORS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_PREFERRED_OUTPUT_DEVICE_DESCRIPTORS));
        return errCode;
    }

    int32_t retDevListSize = reply.ReadInt32();
    if (retDevListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i8 = 0; i8 < retDevListSize; ++i8) {
        std::shared_ptr<AudioDeviceDescriptor> value8 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value8) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retDevList.push_back(value8);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetPreferredInputDeviceDescriptors(
    const AudioCapturerInfo& captureInfo,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&captureInfo)) {
        HiLog::Error(LABEL, "Write [captureInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_PREFERRED_INPUT_DEVICE_DESCRIPTORS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_PREFERRED_INPUT_DEVICE_DESCRIPTORS));
        return errCode;
    }

    int32_t retDevListSize = reply.ReadInt32();
    if (retDevListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i9 = 0; i9 < retDevListSize; ++i9) {
        std::shared_ptr<AudioDeviceDescriptor> value9 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value9) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retDevList.push_back(value9);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetClientCallbacksEnable(
    int32_t callbackchange,
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(callbackchange)) {
        HiLog::Error(LABEL, "Write [callbackchange] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CLIENT_CALLBACKS_ENABLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CLIENT_CALLBACKS_ENABLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioFocusInfoList(
    std::vector<std::map<AudioInterrupt, int32_t>>& focusInfoList,
    int32_t zoneId)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_FOCUS_INFO_LIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_FOCUS_INFO_LIST));
        return errCode;
    }

    int32_t focusInfoListSize = reply.ReadInt32();
    if (focusInfoListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i10 = 0; i10 < focusInfoListSize; ++i10) {
        std::map<AudioInterrupt, int32_t> value10;
        int32_t value10Size = reply.ReadInt32();
        if (value10Size > static_cast<int32_t>(MAP_MAX_SIZE)) {
            HiLog::Error(LABEL, "The map size exceeds the security limit!");
            return ERR_INVALID_DATA;
        }

        for (int32_t i11 = 0; i11 < value10Size; ++i11) {
            std::unique_ptr<AudioInterrupt> key11(reply.ReadParcelable<AudioInterrupt>());
            if (!key11) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t value11 = reply.ReadInt32();
            value10[*key11] = value11;
        }
        focusInfoList.push_back(value10);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSystemSoundUri(
    const std::string& key,
    const std::string& uri)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(key))) {
        HiLog::Error(LABEL, "Write [key] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(uri))) {
        HiLog::Error(LABEL, "Write [uri] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_SOUND_URI), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_SOUND_URI));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSystemSoundUri(
    const std::string& key,
    std::string& retUri)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(key))) {
        HiLog::Error(LABEL, "Write [key] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_SOUND_URI), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_SOUND_URI));
        return errCode;
    }

    retUri = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSystemSoundPath(
    int32_t systemSoundType,
    std::string& retUri)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(systemSoundType)) {
        HiLog::Error(LABEL, "Write [systemSoundType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_SOUND_PATH), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_SOUND_PATH));
        return errCode;
    }

    retUri = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetMinStreamVolume(
    float& retVolume)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MIN_STREAM_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MIN_STREAM_VOLUME));
        return errCode;
    }

    retVolume = reply.ReadFloat();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetMaxStreamVolume(
    float& retVolume)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_STREAM_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_STREAM_VOLUME));
        return errCode;
    }

    retVolume = reply.ReadFloat();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetMaxRendererInstances(
    int32_t& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_RENDERER_INSTANCES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_RENDERER_INSTANCES));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsVolumeUnadjustable(
    bool& retIsUnadjustable)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_VOLUME_UNADJUSTABLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_VOLUME_UNADJUSTABLE));
        return errCode;
    }

    retIsUnadjustable = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::AdjustVolumeByStep(
    int32_t adjustType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(adjustType)) {
        HiLog::Error(LABEL, "Write [adjustType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADJUST_VOLUME_BY_STEP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADJUST_VOLUME_BY_STEP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::AdjustSystemVolumeByStep(
    int32_t volumeType,
    int32_t adjustType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(adjustType)) {
        HiLog::Error(LABEL, "Write [adjustType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADJUST_SYSTEM_VOLUME_BY_STEP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADJUST_SYSTEM_VOLUME_BY_STEP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSystemVolumeInDb(
    int32_t volumeType,
    int32_t volumeLevel,
    int32_t deviceType,
    float& retVolume)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeLevel)) {
        HiLog::Error(LABEL, "Write [volumeLevel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_IN_DB), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_IN_DB));
        return errCode;
    }

    retVolume = reply.ReadFloat();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::QueryEffectSceneMode(
    SupportedEffectConfig& supportedEffectConfig)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_QUERY_EFFECT_SCENE_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_QUERY_EFFECT_SCENE_MODE));
        return errCode;
    }

    std::unique_ptr<SupportedEffectConfig> supportedEffectConfigInfo(reply.ReadParcelable<SupportedEffectConfig>());
    if (supportedEffectConfigInfo != nullptr) {
        supportedEffectConfig = *supportedEffectConfigInfo;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetHardwareOutputSamplingRate(
    const std::shared_ptr<AudioDeviceDescriptor>& desc,
    int32_t& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(desc.get())) {
        HiLog::Error(LABEL, "Write [desc] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_HARDWARE_OUTPUT_SAMPLING_RATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_HARDWARE_OUTPUT_SAMPLING_RATE));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioCapturerMicrophoneDescriptors(
    int32_t sessionId,
    std::vector<sptr<MicrophoneDescriptor>>& retMicList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_CAPTURER_MICROPHONE_DESCRIPTORS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_CAPTURER_MICROPHONE_DESCRIPTORS));
        return errCode;
    }

    int32_t retMicListSize = reply.ReadInt32();
    if (retMicListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i12 = 0; i12 < retMicListSize; ++i12) {
        sptr<MicrophoneDescriptor> value12 = sptr<MicrophoneDescriptor>(reply.ReadParcelable<MicrophoneDescriptor>());
        if (!value12) {
            HiLog::Error(LABEL, "Read [MicrophoneDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retMicList.push_back(value12);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAvailableMicrophones(
    std::vector<sptr<MicrophoneDescriptor>>& retMicList)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AVAILABLE_MICROPHONES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AVAILABLE_MICROPHONES));
        return errCode;
    }

    int32_t retMicListSize = reply.ReadInt32();
    if (retMicListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i13 = 0; i13 < retMicListSize; ++i13) {
        sptr<MicrophoneDescriptor> value13 = sptr<MicrophoneDescriptor>(reply.ReadParcelable<MicrophoneDescriptor>());
        if (!value13) {
            HiLog::Error(LABEL, "Read [MicrophoneDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retMicList.push_back(value13);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetDeviceAbsVolumeSupported(
    const std::string& macAddress,
    bool support,
    int32_t volume)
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
    if (!data.WriteInt32(support ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [support] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volume)) {
        HiLog::Error(LABEL, "Write [volume] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEVICE_ABS_VOLUME_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEVICE_ABS_VOLUME_SUPPORTED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsAbsVolumeScene(
    bool& retVolume)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ABS_VOLUME_SCENE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ABS_VOLUME_SCENE));
        return errCode;
    }

    retVolume = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetA2dpDeviceVolume(
    const std::string& macAddress,
    int32_t volume,
    bool updateUi)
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
    if (!data.WriteInt32(volume)) {
        HiLog::Error(LABEL, "Write [volume] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(updateUi ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [updateUi] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_A2DP_DEVICE_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_A2DP_DEVICE_VOLUME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetNearlinkDeviceVolume(
    const std::string& macAddress,
    int32_t volumeType,
    int32_t volume,
    bool updateUi)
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
    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volume)) {
        HiLog::Error(LABEL, "Write [volume] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(updateUi ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [updateUi] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_NEARLINK_DEVICE_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_NEARLINK_DEVICE_VOLUME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAvailableDevices(
    int32_t usage,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDeviceList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(usage)) {
        HiLog::Error(LABEL, "Write [usage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AVAILABLE_DEVICES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AVAILABLE_DEVICES));
        return errCode;
    }

    int32_t retDeviceListSize = reply.ReadInt32();
    if (retDeviceListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i14 = 0; i14 < retDeviceListSize; ++i14) {
        std::shared_ptr<AudioDeviceDescriptor> value14 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value14) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retDeviceList.push_back(value14);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAvailableDeviceChangeCallback(
    int32_t clientId,
    int32_t usage,
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientId)) {
        HiLog::Error(LABEL, "Write [clientId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(usage)) {
        HiLog::Error(LABEL, "Write [usage] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AVAILABLE_DEVICE_CHANGE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AVAILABLE_DEVICE_CHANGE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnsetAvailableDeviceChangeCallback(
    int32_t clientId,
    int32_t usage)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientId)) {
        HiLog::Error(LABEL, "Write [clientId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(usage)) {
        HiLog::Error(LABEL, "Write [usage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AVAILABLE_DEVICE_CHANGE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AVAILABLE_DEVICE_CHANGE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsSpatializationEnabled(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsSpatializationEnabled(
    const std::string& address,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(address))) {
        HiLog::Error(LABEL, "Write [address] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED_IN_STRING_OUT_BOOLEAN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED_IN_STRING_OUT_BOOLEAN));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSpatializationEnabled(
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_ENABLED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSpatializationEnabled(
    const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(selectedAudioDevice.get())) {
        HiLog::Error(LABEL, "Write [selectedAudioDevice] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_ENABLED_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR_IN_BOOLEAN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_ENABLED_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR_IN_BOOLEAN));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsHeadTrackingEnabled(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_ENABLED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsHeadTrackingEnabled(
    const std::string& address,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(address))) {
        HiLog::Error(LABEL, "Write [address] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_ENABLED_IN_STRING_OUT_BOOLEAN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_ENABLED_IN_STRING_OUT_BOOLEAN));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetHeadTrackingEnabled(
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_HEAD_TRACKING_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_HEAD_TRACKING_ENABLED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetHeadTrackingEnabled(
    const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(selectedAudioDevice.get())) {
        HiLog::Error(LABEL, "Write [selectedAudioDevice] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_HEAD_TRACKING_ENABLED_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR_IN_BOOLEAN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_HEAD_TRACKING_ENABLED_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR_IN_BOOLEAN));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSpatializationState(
    int32_t streamUsage,
    AudioSpatializationState& retState)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SPATIALIZATION_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SPATIALIZATION_STATE));
        return errCode;
    }

    std::unique_ptr<AudioSpatializationState> retStateInfo(reply.ReadParcelable<AudioSpatializationState>());
    if (retStateInfo != nullptr) {
        retState = *retStateInfo;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsSpatializationSupported(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsSpatializationSupportedForDevice(
    const std::string& address,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(address))) {
        HiLog::Error(LABEL, "Write [address] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_SUPPORTED_FOR_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_SUPPORTED_FOR_DEVICE));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsHeadTrackingSupported(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsHeadTrackingSupportedForDevice(
    const std::string& address,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(address))) {
        HiLog::Error(LABEL, "Write [address] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_SUPPORTED_FOR_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_SUPPORTED_FOR_DEVICE));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::UpdateSpatialDeviceState(
    const AudioSpatialDeviceState& audioSpatialDeviceState)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&audioSpatialDeviceState)) {
        HiLog::Error(LABEL, "Write [audioSpatialDeviceState] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_SPATIAL_DEVICE_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_SPATIAL_DEVICE_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RegisterSpatializationStateEventListener(
    uint32_t sessionID,
    int32_t streamUsage,
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sessionID)) {
        HiLog::Error(LABEL, "Write [sessionID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REGISTER_SPATIALIZATION_STATE_EVENT_LISTENER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REGISTER_SPATIALIZATION_STATE_EVENT_LISTENER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ConfigDistributedRoutingRole(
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CONFIG_DISTRIBUTED_ROUTING_ROLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CONFIG_DISTRIBUTED_ROUTING_ROLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetDistributedRoutingRoleCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DISTRIBUTED_ROUTING_ROLE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DISTRIBUTED_ROUTING_ROLE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnsetDistributedRoutingRoleCallback()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_DISTRIBUTED_ROUTING_ROLE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_DISTRIBUTED_ROUTING_ROLE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnregisterSpatializationStateEventListener(
    uint32_t sessionID)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sessionID)) {
        HiLog::Error(LABEL, "Write [sessionID] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNREGISTER_SPATIALIZATION_STATE_EVENT_LISTENER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNREGISTER_SPATIALIZATION_STATE_EVENT_LISTENER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RegisterPolicyCallbackClient(
    const sptr<IRemoteObject>& object,
    int32_t zoneID)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(zoneID)) {
        HiLog::Error(LABEL, "Write [zoneID] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REGISTER_POLICY_CALLBACK_CLIENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REGISTER_POLICY_CALLBACK_CLIENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RegisterAudioZoneClient(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REGISTER_AUDIO_ZONE_CLIENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REGISTER_AUDIO_ZONE_CLIENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::CreateAudioZone(
    const std::string& name,
    const AudioZoneContext& context,
    int32_t& zoneId,
    int32_t clientPid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(name))) {
        HiLog::Error(LABEL, "Write [name] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&context)) {
        HiLog::Error(LABEL, "Write [context] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(clientPid)) {
        HiLog::Error(LABEL, "Write [clientPid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CREATE_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CREATE_AUDIO_ZONE));
        return errCode;
    }

    zoneId = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::ReleaseAudioZone(
    int32_t zoneId)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RELEASE_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RELEASE_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAllAudioZone(
    std::vector<std::shared_ptr<AudioZoneDescriptor>>& retZoneDesc)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ALL_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ALL_AUDIO_ZONE));
        return errCode;
    }

    int32_t retZoneDescSize = reply.ReadInt32();
    if (retZoneDescSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i15 = 0; i15 < retZoneDescSize; ++i15) {
        std::shared_ptr<AudioZoneDescriptor> value15 = std::shared_ptr<AudioZoneDescriptor>(reply.ReadParcelable<AudioZoneDescriptor>());
        if (!value15) {
            HiLog::Error(LABEL, "Read [AudioZoneDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retZoneDesc.push_back(value15);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioZone(
    int32_t zoneId,
    std::shared_ptr<AudioZoneDescriptor>& desc)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE));
        return errCode;
    }

    desc = std::shared_ptr<AudioZoneDescriptor>(reply.ReadParcelable<AudioZoneDescriptor>());
    if (!desc) {
        HiLog::Error(LABEL, "Read [AudioZoneDescriptor] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::BindDeviceToAudioZone(
    int32_t zoneId,
    const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& devices)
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
    if (devices.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(devices.size());
    for (auto it16 = devices.begin(); it16 != devices.end(); ++it16) {
        if (!data.WriteParcelable((*it16).get())) {
            HiLog::Error(LABEL, "Write [(*it16)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_BIND_DEVICE_TO_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_BIND_DEVICE_TO_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnBindDeviceToAudioZone(
    int32_t zoneId,
    const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& devices)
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
    if (devices.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(devices.size());
    for (auto it17 = devices.begin(); it17 != devices.end(); ++it17) {
        if (!data.WriteParcelable((*it17).get())) {
            HiLog::Error(LABEL, "Write [(*it17)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UN_BIND_DEVICE_TO_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UN_BIND_DEVICE_TO_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::EnableAudioZoneReport(
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_REPORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_REPORT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::EnableAudioZoneChangeReport(
    int32_t zoneId,
    bool enable)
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
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_CHANGE_REPORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_CHANGE_REPORT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::AddUidToAudioZone(
    int32_t zoneId,
    int32_t uid)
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
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_UID_TO_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_UID_TO_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RemoveUidFromAudioZone(
    int32_t zoneId,
    int32_t uid)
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
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_UID_FROM_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_UID_FROM_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::AddStreamToAudioZone(
    int32_t zoneId,
    const AudioZoneStream& stream)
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
    if (!data.WriteParcelable(&stream)) {
        HiLog::Error(LABEL, "Write [stream] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_STREAM_TO_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_STREAM_TO_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RemoveStreamFromAudioZone(
    int32_t zoneId,
    const AudioZoneStream& stream)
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
    if (!data.WriteParcelable(&stream)) {
        HiLog::Error(LABEL, "Write [stream] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_STREAM_FROM_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_STREAM_FROM_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetZoneDeviceVisible(
    bool visible)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(visible ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [visible] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ZONE_DEVICE_VISIBLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ZONE_DEVICE_VISIBLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::EnableSystemVolumeProxy(
    int32_t zoneId,
    int32_t deviceType,
    bool enable)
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
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_SYSTEM_VOLUME_PROXY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_SYSTEM_VOLUME_PROXY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioInterruptForZone(
    int32_t zoneId,
    std::vector<std::map<AudioInterrupt, int32_t>>& interrupts)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_INTERRUPT_FOR_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_INTERRUPT_FOR_ZONE));
        return errCode;
    }

    int32_t interruptsSize = reply.ReadInt32();
    if (interruptsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i18 = 0; i18 < interruptsSize; ++i18) {
        std::map<AudioInterrupt, int32_t> value18;
        int32_t value18Size = reply.ReadInt32();
        if (value18Size > static_cast<int32_t>(MAP_MAX_SIZE)) {
            HiLog::Error(LABEL, "The map size exceeds the security limit!");
            return ERR_INVALID_DATA;
        }

        for (int32_t i19 = 0; i19 < value18Size; ++i19) {
            std::unique_ptr<AudioInterrupt> key19(reply.ReadParcelable<AudioInterrupt>());
            if (!key19) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t value19 = reply.ReadInt32();
            value18[*key19] = value19;
        }
        interrupts.push_back(value18);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioInterruptForZone(
    int32_t zoneId,
    const std::string& deviceTag,
    std::vector<std::map<AudioInterrupt, int32_t>>& interrupts)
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
    if (!data.WriteString16(Str8ToStr16(deviceTag))) {
        HiLog::Error(LABEL, "Write [deviceTag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_INTERRUPT_FOR_ZONE_IN_INT_IN_STRING_OUT_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_INTERRUPT_FOR_ZONE_IN_INT_IN_STRING_OUT_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT));
        return errCode;
    }

    int32_t interruptsSize = reply.ReadInt32();
    if (interruptsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i20 = 0; i20 < interruptsSize; ++i20) {
        std::map<AudioInterrupt, int32_t> value20;
        int32_t value20Size = reply.ReadInt32();
        if (value20Size > static_cast<int32_t>(MAP_MAX_SIZE)) {
            HiLog::Error(LABEL, "The map size exceeds the security limit!");
            return ERR_INVALID_DATA;
        }

        for (int32_t i21 = 0; i21 < value20Size; ++i21) {
            std::unique_ptr<AudioInterrupt> key21(reply.ReadParcelable<AudioInterrupt>());
            if (!key21) {
                HiLog::Error(LABEL, "Read [AudioInterrupt] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t value21 = reply.ReadInt32();
            value20[*key21] = value21;
        }
        interrupts.push_back(value20);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::EnableAudioZoneInterruptReport(
    int32_t zoneId,
    const std::string& deviceTag,
    bool enable)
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
    if (!data.WriteString16(Str8ToStr16(deviceTag))) {
        HiLog::Error(LABEL, "Write [deviceTag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_INTERRUPT_REPORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_AUDIO_ZONE_INTERRUPT_REPORT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::InjectInterruptToAudioZone(
    int32_t zoneId,
    const std::vector<std::map<AudioInterrupt, int32_t>>& interrupts)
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
    if (interrupts.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(interrupts.size());
    for (auto it22 = interrupts.begin(); it22 != interrupts.end(); ++it22) {
        if ((*it22).size() > static_cast<size_t>(MAP_MAX_SIZE)) {
            HiLog::Error(LABEL, "The map size exceeds the security limit!");
            return ERR_INVALID_DATA;
        }

        data.WriteInt32((*it22).size());
        for (auto it23 = (*it22).begin(); it23 != (*it22).end(); ++it23) {
            if (!data.WriteParcelable(&(it23->first))) {
                HiLog::Error(LABEL, "Write [(it23->first)] failed!");
                return ERR_INVALID_DATA;
            }
            if (!data.WriteInt32((it23->second))) {
                HiLog::Error(LABEL, "Write [(it23->second)] failed!");
                return ERR_INVALID_DATA;
            }
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPT_TO_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPT_TO_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::InjectInterruptToAudioZone(
    int32_t zoneId,
    const std::string& deviceTag,
    const std::vector<std::map<AudioInterrupt, int32_t>>& interrupts)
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
    if (!data.WriteString16(Str8ToStr16(deviceTag))) {
        HiLog::Error(LABEL, "Write [deviceTag] failed!");
        return ERR_INVALID_DATA;
    }
    if (interrupts.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(interrupts.size());
    for (auto it24 = interrupts.begin(); it24 != interrupts.end(); ++it24) {
        if ((*it24).size() > static_cast<size_t>(MAP_MAX_SIZE)) {
            HiLog::Error(LABEL, "The map size exceeds the security limit!");
            return ERR_INVALID_DATA;
        }

        data.WriteInt32((*it24).size());
        for (auto it25 = (*it24).begin(); it25 != (*it24).end(); ++it25) {
            if (!data.WriteParcelable(&(it25->first))) {
                HiLog::Error(LABEL, "Write [(it25->first)] failed!");
                return ERR_INVALID_DATA;
            }
            if (!data.WriteInt32((it25->second))) {
                HiLog::Error(LABEL, "Write [(it25->second)] failed!");
                return ERR_INVALID_DATA;
            }
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPT_TO_AUDIO_ZONE_IN_INT_IN_STRING_IN_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPT_TO_AUDIO_ZONE_IN_INT_IN_STRING_IN_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetCallDeviceActive(
    int32_t deviceType,
    bool active,
    const std::string& address,
    int32_t uid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(active ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [active] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(address))) {
        HiLog::Error(LABEL, "Write [address] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CALL_DEVICE_ACTIVE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CALL_DEVICE_ACTIVE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetConverterConfig(
    ConverterConfig& retCnf)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CONVERTER_CONFIG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CONVERTER_CONFIG));
        return errCode;
    }

    std::unique_ptr<ConverterConfig> retCnfInfo(reply.ReadParcelable<ConverterConfig>());
    if (retCnfInfo != nullptr) {
        retCnf = *retCnfInfo;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetActiveBluetoothDevice(
    std::shared_ptr<AudioDeviceDescriptor>& descs)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_BLUETOOTH_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_BLUETOOTH_DEVICE));
        return errCode;
    }

    descs = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
    if (!descs) {
        HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsHighResolutionExist(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HIGH_RESOLUTION_EXIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HIGH_RESOLUTION_EXIST));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetHighResolutionExist(
    bool highResExist)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(highResExist ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [highResExist] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_HIGH_RESOLUTION_EXIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_HIGH_RESOLUTION_EXIST));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSpatializationSceneType(
    int32_t& type)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SPATIALIZATION_SCENE_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SPATIALIZATION_SCENE_TYPE));
        return errCode;
    }

    type = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSpatializationSceneType(
    int32_t spatializationSceneType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(spatializationSceneType)) {
        HiLog::Error(LABEL, "Write [spatializationSceneType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_SCENE_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SPATIALIZATION_SCENE_TYPE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetMaxAmplitude(
    int32_t deviceId,
    float& retMaxAmplitude)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceId)) {
        HiLog::Error(LABEL, "Write [deviceId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_AMPLITUDE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_AMPLITUDE));
        return errCode;
    }

    retMaxAmplitude = reply.ReadFloat();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsHeadTrackingDataRequested(
    const std::string& macAddress,
    bool& ret)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_DATA_REQUESTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_HEAD_TRACKING_DATA_REQUESTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioDeviceRefinerCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_DEVICE_REFINER_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_DEVICE_REFINER_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnsetAudioDeviceRefinerCallback()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_DEVICE_REFINER_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_DEVICE_REFINER_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::TriggerFetchDevice(
    const AudioStreamDeviceChangeReasonExt& reason)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&reason)) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_TRIGGER_FETCH_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_TRIGGER_FETCH_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::DisableSafeMediaVolume()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DISABLE_SAFE_MEDIA_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DISABLE_SAFE_MEDIA_VOLUME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetDevicesInner(
    int32_t deviceFlag,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceFlag)) {
        HiLog::Error(LABEL, "Write [deviceFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DEVICES_INNER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DEVICES_INNER));
        return errCode;
    }

    int32_t retDevicesListSize = reply.ReadInt32();
    if (retDevicesListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i26 = 0; i26 < retDevicesListSize; ++i26) {
        std::shared_ptr<AudioDeviceDescriptor> value26 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value26) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retDevicesList.push_back(value26);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetMicrophoneMutePersistent(
    bool isMute,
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

    if (!data.WriteInt32(isMute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isMute] failed!");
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE_PERSISTENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_MICROPHONE_MUTE_PERSISTENT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetPersistentMicMuteState(
    bool& retMuteState)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_PERSISTENT_MIC_MUTE_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_PERSISTENT_MIC_MUTE_STATE));
        return errCode;
    }

    retMuteState = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSupportedAudioEffectProperty(
    AudioEffectPropertyArray& propertyArray)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_AUDIO_EFFECT_PROPERTY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_AUDIO_EFFECT_PROPERTY));
        return errCode;
    }

    std::unique_ptr<AudioEffectPropertyArray> propertyArrayInfo(reply.ReadParcelable<AudioEffectPropertyArray>());
    if (propertyArrayInfo != nullptr) {
        propertyArray = *propertyArrayInfo;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioEffectProperty(
    AudioEffectPropertyArray& propertyArray)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_EFFECT_PROPERTY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_EFFECT_PROPERTY));
        return errCode;
    }

    std::unique_ptr<AudioEffectPropertyArray> propertyArrayInfo(reply.ReadParcelable<AudioEffectPropertyArray>());
    if (propertyArrayInfo != nullptr) {
        propertyArray = *propertyArrayInfo;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioEffectProperty(
    const AudioEffectPropertyArray& propertyArray)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&propertyArray)) {
        HiLog::Error(LABEL, "Write [propertyArray] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_EFFECT_PROPERTY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_EFFECT_PROPERTY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::InjectInterruption(
    const std::string& networkId,
    const InterruptEvent& event)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(networkId))) {
        HiLog::Error(LABEL, "Write [networkId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&event)) {
        HiLog::Error(LABEL, "Write [event] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_INJECT_INTERRUPTION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ActivateAudioSession(
    int32_t strategy,
    bool stateChangeCallbackFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(strategy)) {
        HiLog::Error(LABEL, "Write [strategy] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(stateChangeCallbackFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [stateChangeCallbackFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ACTIVATE_AUDIO_SESSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ACTIVATE_AUDIO_SESSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::DeactivateAudioSession()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DEACTIVATE_AUDIO_SESSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DEACTIVATE_AUDIO_SESSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsAudioSessionActivated(
    bool& retIsActivated)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_AUDIO_SESSION_ACTIVATED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_AUDIO_SESSION_ACTIVATED));
        return errCode;
    }

    retIsActivated = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetInputDevice(
    int32_t deviceType,
    uint32_t session_ID,
    int32_t sourceType,
    bool isRunning)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(session_ID)) {
        HiLog::Error(LABEL, "Write [session_ID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(sourceType)) {
        HiLog::Error(LABEL, "Write [sourceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isRunning ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isRunning] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_INPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSplitModeReady()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SPLIT_MODE_READY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SPLIT_MODE_READY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::LoadSplitModule(
    const std::string& splitArgs,
    const std::string& networkId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(splitArgs))) {
        HiLog::Error(LABEL, "Write [splitArgs] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(networkId))) {
        HiLog::Error(LABEL, "Write [networkId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_LOAD_SPLIT_MODULE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_LOAD_SPLIT_MODULE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSystemActiveVolumeType(
    int32_t clientUid,
    int32_t& audioStreamType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientUid)) {
        HiLog::Error(LABEL, "Write [clientUid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_ACTIVE_VOLUME_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_ACTIVE_VOLUME_TYPE));
        return errCode;
    }

    audioStreamType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetOutputDevice(
    const sptr<AudioRendererFilter>& audioRendererFilter,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(audioRendererFilter)) {
        HiLog::Error(LABEL, "Write [audioRendererFilter] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_OUTPUT_DEVICE));
        return errCode;
    }

    int32_t retDevicesListSize = reply.ReadInt32();
    if (retDevicesListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i27 = 0; i27 < retDevicesListSize; ++i27) {
        std::shared_ptr<AudioDeviceDescriptor> value27 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value27) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retDevicesList.push_back(value27);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetInputDevice(
    const sptr<AudioCapturerFilter>& audioCapturerFilter,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(audioCapturerFilter)) {
        HiLog::Error(LABEL, "Write [audioCapturerFilter] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_INPUT_DEVICE));
        return errCode;
    }

    int32_t retDevicesListSize = reply.ReadInt32();
    if (retDevicesListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i28 = 0; i28 < retDevicesListSize; ++i28) {
        std::shared_ptr<AudioDeviceDescriptor> value28 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value28) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retDevicesList.push_back(value28);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioDeviceAnahsCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_DEVICE_ANAHS_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_DEVICE_ANAHS_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnsetAudioDeviceAnahsCallback()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_DEVICE_ANAHS_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNSET_AUDIO_DEVICE_ANAHS_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsAllowedPlayback(
    int32_t uid,
    int32_t pid,
    uint32_t sessionId,
    int32_t streamUsage,
    bool& isAllowed,
    bool& silentControl)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ALLOWED_PLAYBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ALLOWED_PLAYBACK));
        return errCode;
    }

    isAllowed = reply.ReadInt32() == 1 ? true : false;
    silentControl = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetVoiceRingtoneMute(
    bool isMute)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isMute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isMute] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_VOICE_RINGTONE_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_VOICE_RINGTONE_MUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetCallbackRendererInfo(
    const AudioRendererInfo& rendererInfo,
    int32_t uid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&rendererInfo)) {
        HiLog::Error(LABEL, "Write [rendererInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_RENDERER_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_RENDERER_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetCallbackCapturerInfo(
    const AudioCapturerInfo& capturerInfo,
    int32_t uid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&capturerInfo)) {
        HiLog::Error(LABEL, "Write [capturerInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_CAPTURER_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_CAPTURER_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetStreamInFocusByUid(
    int32_t uid,
    int32_t zoneId,
    int32_t& retStreamType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_IN_FOCUS_BY_UID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_IN_FOCUS_BY_UID));
        return errCode;
    }

    retStreamType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetPreferredDevice(
    int32_t preferredType,
    const std::shared_ptr<AudioDeviceDescriptor>& desc,
    int32_t uid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(preferredType)) {
        HiLog::Error(LABEL, "Write [preferredType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(desc.get())) {
        HiLog::Error(LABEL, "Write [desc] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_PREFERRED_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_PREFERRED_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetDeviceVolumeBehavior(
    const std::string& networkId,
    int32_t deviceType,
    const VolumeBehavior& volumeBehavior)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(networkId))) {
        HiLog::Error(LABEL, "Write [networkId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&volumeBehavior)) {
        HiLog::Error(LABEL, "Write [volumeBehavior] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEVICE_VOLUME_BEHAVIOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEVICE_VOLUME_BEHAVIOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetVirtualCall(
    bool isVirtual)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isVirtual ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isVirtual] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_VIRTUAL_CALL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_VIRTUAL_CALL));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetDeviceConnectionStatus(
    const std::shared_ptr<AudioDeviceDescriptor>& desc,
    bool isConnected)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(desc.get())) {
        HiLog::Error(LABEL, "Write [desc] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isConnected ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isConnected] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEVICE_CONNECTION_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEVICE_CONNECTION_STATUS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ExcludeOutputDevices(
    int32_t audioDevUsage,
    const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(audioDevUsage)) {
        HiLog::Error(LABEL, "Write [audioDevUsage] failed!");
        return ERR_INVALID_DATA;
    }
    if (audioDeviceDescriptors.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(audioDeviceDescriptors.size());
    for (auto it29 = audioDeviceDescriptors.begin(); it29 != audioDeviceDescriptors.end(); ++it29) {
        if (!data.WriteParcelable((*it29).get())) {
            HiLog::Error(LABEL, "Write [(*it29)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_EXCLUDE_OUTPUT_DEVICES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_EXCLUDE_OUTPUT_DEVICES));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UnexcludeOutputDevices(
    int32_t audioDevUsage,
    const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(audioDevUsage)) {
        HiLog::Error(LABEL, "Write [audioDevUsage] failed!");
        return ERR_INVALID_DATA;
    }
    if (audioDeviceDescriptors.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(audioDeviceDescriptors.size());
    for (auto it30 = audioDeviceDescriptors.begin(); it30 != audioDeviceDescriptors.end(); ++it30) {
        if (!data.WriteParcelable((*it30).get())) {
            HiLog::Error(LABEL, "Write [(*it30)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNEXCLUDE_OUTPUT_DEVICES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UNEXCLUDE_OUTPUT_DEVICES));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetExcludedDevices(
    int32_t audioDevUsage,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(audioDevUsage)) {
        HiLog::Error(LABEL, "Write [audioDevUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_EXCLUDED_DEVICES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_EXCLUDED_DEVICES));
        return errCode;
    }

    int32_t retDevListSize = reply.ReadInt32();
    if (retDevListSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i31 = 0; i31 < retDevListSize; ++i31) {
        std::shared_ptr<AudioDeviceDescriptor> value31 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value31) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        retDevList.push_back(value31);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsSpatializationEnabledForCurrentDevice(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED_FOR_CURRENT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SPATIALIZATION_ENABLED_FOR_CURRENT_DEVICE));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetQueryAllowedPlaybackCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_QUERY_ALLOWED_PLAYBACK_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_QUERY_ALLOWED_PLAYBACK_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ActivatePreemptMode()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ACTIVATE_PREEMPT_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ACTIVATE_PREEMPT_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::DeactivatePreemptMode()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DEACTIVATE_PREEMPT_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DEACTIVATE_PREEMPT_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsFastPlaybackSupported(
    const AudioStreamInfo& streamInfo,
    int32_t usage,
    bool& retSupported)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamInfo)) {
        HiLog::Error(LABEL, "Write [streamInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(usage)) {
        HiLog::Error(LABEL, "Write [usage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_FAST_PLAYBACK_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_FAST_PLAYBACK_SUPPORTED));
        return errCode;
    }

    retSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsFastRecordingSupported(
    const AudioStreamInfo& streamInfo,
    int32_t source,
    bool& retSupported)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamInfo)) {
        HiLog::Error(LABEL, "Write [streamInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(source)) {
        HiLog::Error(LABEL, "Write [source] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_FAST_RECORDING_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_FAST_RECORDING_SUPPORTED));
        return errCode;
    }

    retSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsMultichannelPlaybackSupported(
    const AudioStreamInfo& streamInfo,
    int32_t streamUsage,
    bool& retSupported)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamInfo)) {
        HiLog::Error(LABEL, "Write [streamInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_MULTICHANNEL_PLAYBACK_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_MULTICHANNEL_PLAYBACK_SUPPORTED));
        return errCode;
    }

    retSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsDirectPlaybackSupported(
    const AudioStreamInfo& streamInfo,
    int32_t streamUsage,
    bool& retSupported)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamInfo)) {
        HiLog::Error(LABEL, "Write [streamInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_DIRECT_PLAYBACK_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_DIRECT_PLAYBACK_SUPPORTED));
        return errCode;
    }

    retSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsOffloadPlaybackSupported(
    const AudioStreamInfo& streamInfo,
    int32_t streamUsage,
    bool& retSupported)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamInfo)) {
        HiLog::Error(LABEL, "Write [streamInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_OFFLOAD_PLAYBACK_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_OFFLOAD_PLAYBACK_SUPPORTED));
        return errCode;
    }

    retSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetDmDeviceType(
    uint16_t& retDeviceType)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DM_DEVICE_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DM_DEVICE_TYPE));
        return errCode;
    }

    retDeviceType = reply.ReadUint16();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetDirectPlaybackSupport(
    const AudioStreamInfo& streamInfo,
    int32_t streamUsage,
    int32_t& retMode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamInfo)) {
        HiLog::Error(LABEL, "Write [streamInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DIRECT_PLAYBACK_SUPPORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DIRECT_PLAYBACK_SUPPORT));
        return errCode;
    }

    retMode = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::NotifySessionStateChange(
    int32_t uid,
    int32_t pid,
    bool hasSession)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(hasSession ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [hasSession] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_NOTIFY_SESSION_STATE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_NOTIFY_SESSION_STATE_CHANGE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::NotifyFreezeStateChange(
    const std::set<int32_t>& pidList,
    bool isFreeze)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (pidList.size() > static_cast<size_t>(SET_MAX_SIZE)) {
        HiLog::Error(LABEL, "The set size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(pidList.size());
    for (auto it32 = pidList.begin(); it32 != pidList.end(); ++it32) {
        if (!data.WriteInt32((*it32))) {
            HiLog::Error(LABEL, "Write [(*it32)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(isFreeze ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isFreeze] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_NOTIFY_FREEZE_STATE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_NOTIFY_FREEZE_STATE_CHANGE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ResetAllProxy()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RESET_ALL_PROXY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RESET_ALL_PROXY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::NotifyProcessBackgroundState(
    int32_t uid,
    int32_t pid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_NOTIFY_PROCESS_BACKGROUND_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_NOTIFY_PROCESS_BACKGROUND_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetBackgroundMuteCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_BACKGROUND_MUTE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_BACKGROUND_MUTE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsAcousticEchoCancelerSupported(
    int32_t sourceType,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(sourceType)) {
        HiLog::Error(LABEL, "Write [sourceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ACOUSTIC_ECHO_CANCELER_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ACOUSTIC_ECHO_CANCELER_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::ForceStopAudioStream(
    int32_t audioType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(audioType)) {
        HiLog::Error(LABEL, "Write [audioType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_FORCE_STOP_AUDIO_STREAM), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_FORCE_STOP_AUDIO_STREAM));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsCapturerFocusAvailable(
    const AudioCapturerInfo& capturerInfo,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&capturerInfo)) {
        HiLog::Error(LABEL, "Write [capturerInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_CAPTURER_FOCUS_AVAILABLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_CAPTURER_FOCUS_AVAILABLE));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetMaxVolumeLevelByUsage(
    int32_t streamUsage,
    int32_t& retMaxVolumeLevel)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_VOLUME_LEVEL_BY_USAGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MAX_VOLUME_LEVEL_BY_USAGE));
        return errCode;
    }

    retMaxVolumeLevel = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetMinVolumeLevelByUsage(
    int32_t streamUsage,
    int32_t& retMinVolumeLevel)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_LEVEL_BY_USAGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_LEVEL_BY_USAGE));
        return errCode;
    }

    retMinVolumeLevel = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetVolumeLevelByUsage(
    int32_t streamUsage,
    int32_t& retVolumeLevel)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_VOLUME_LEVEL_BY_USAGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_VOLUME_LEVEL_BY_USAGE));
        return errCode;
    }

    retVolumeLevel = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetStreamMuteByUsage(
    int32_t streamUsage,
    bool& isMute)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_MUTE_BY_USAGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_MUTE_BY_USAGE));
        return errCode;
    }

    isMute = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetVolumeInDbByStream(
    int32_t streamUsage,
    int32_t volumeLevel,
    int32_t deviceType,
    float& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(volumeLevel)) {
        HiLog::Error(LABEL, "Write [volumeLevel] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_VOLUME_IN_DB_BY_STREAM), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_VOLUME_IN_DB_BY_STREAM));
        return errCode;
    }

    ret = reply.ReadFloat();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSupportedAudioVolumeTypes(
    std::vector<int32_t>& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_AUDIO_VOLUME_TYPES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SUPPORTED_AUDIO_VOLUME_TYPES));
        return errCode;
    }

    int32_t retSize = reply.ReadInt32();
    if (retSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i33 = 0; i33 < retSize; ++i33) {
        int32_t value33 = reply.ReadInt32();
        ret.push_back(value33);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioVolumeTypeByStreamUsage(
    int32_t streamUsage,
    int32_t& volumeType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_VOLUME_TYPE_BY_STREAM_USAGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_VOLUME_TYPE_BY_STREAM_USAGE));
        return errCode;
    }

    volumeType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetStreamUsagesByVolumeType(
    int32_t audioVolumeType,
    std::vector<int32_t>& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(audioVolumeType)) {
        HiLog::Error(LABEL, "Write [audioVolumeType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_USAGES_BY_VOLUME_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_STREAM_USAGES_BY_VOLUME_TYPE));
        return errCode;
    }

    int32_t retSize = reply.ReadInt32();
    if (retSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i34 = 0; i34 < retSize; ++i34) {
        int32_t value34 = reply.ReadInt32();
        ret.push_back(value34);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetCallbackStreamUsageInfo(
    const std::set<int32_t>& streamUsages)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (streamUsages.size() > static_cast<size_t>(SET_MAX_SIZE)) {
        HiLog::Error(LABEL, "The set size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(streamUsages.size());
    for (auto it35 = streamUsages.begin(); it35 != streamUsages.end(); ++it35) {
        if (!data.WriteInt32((*it35))) {
            HiLog::Error(LABEL, "Write [(*it35)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_STREAM_USAGE_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CALLBACK_STREAM_USAGE_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UpdateDeviceInfo(
    const std::shared_ptr<AudioDeviceDescriptor>& deviceDesc,
    int32_t command)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(deviceDesc.get())) {
        HiLog::Error(LABEL, "Write [deviceDesc] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(command)) {
        HiLog::Error(LABEL, "Write [command] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_DEVICE_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_DEVICE_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSleAudioOperationCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SLE_AUDIO_OPERATION_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SLE_AUDIO_OPERATION_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetKaraokeParameters(
    int32_t deviceType,
    int32_t paramType,
    int32_t value,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(paramType)) {
        HiLog::Error(LABEL, "Write [paramType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(value)) {
        HiLog::Error(LABEL, "Write [value] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_KARAOKE_PARAMETERS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_KARAOKE_PARAMETERS));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetLoopbackVolume(
    float volume,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteFloat(volume)) {
        HiLog::Error(LABEL, "Write [volume] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_LOOPBACK_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_LOOPBACK_VOLUME));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetLoopbackVolume(
    float& volume,
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_VOLUME));
        return errCode;
    }

    volume = reply.ReadFloat();
    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsAudioLoopbackSupported(
    int32_t mode,
    int32_t deviceType,
    bool& isSupported)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(mode)) {
        HiLog::Error(LABEL, "Write [mode] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED));
        return errCode;
    }

    isSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetLoopbackSupportedDevicePairs(
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& inputDevices,
    std::vector<std::shared_ptr<AudioDeviceDescriptor>>& outputDevices,
    int32_t& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_SUPPORTED_DEVICE_PAIRS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_SUPPORTED_DEVICE_PAIRS));
        return errCode;
    }

    int32_t inputDevicesSize = reply.ReadInt32();
    if (inputDevicesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i36 = 0; i36 < inputDevicesSize; ++i36) {
        std::shared_ptr<AudioDeviceDescriptor> value36 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value36) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        inputDevices.push_back(value36);
    }
    int32_t outputDevicesSize = reply.ReadInt32();
    if (outputDevicesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i37 = 0; i37 < outputDevicesSize; ++i37) {
        std::shared_ptr<AudioDeviceDescriptor> value37 = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value37) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }
        outputDevices.push_back(value37);
    }
    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetLoopbackPreferredDevicePair(
    std::shared_ptr<AudioDeviceDescriptor>& inputDevice,
    std::shared_ptr<AudioDeviceDescriptor>& outputDevice,
    int32_t& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_PREFERRED_DEVICE_PAIR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_LOOPBACK_PREFERRED_DEVICE_PAIR));
        return errCode;
    }

    inputDevice = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
    if (!inputDevice) {
        HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
        return ERR_INVALID_DATA;
    }
    outputDevice = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
    if (!outputDevice) {
        HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
        return ERR_INVALID_DATA;
    }
    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetCollaborativePlaybackEnabledForDevice(
    const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
    bool enabled)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(selectedAudioDevice.get())) {
        HiLog::Error(LABEL, "Write [selectedAudioDevice] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enabled ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enabled] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_COLLABORATIVE_PLAYBACK_ENABLED_FOR_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_COLLABORATIVE_PLAYBACK_ENABLED_FOR_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsCollaborativePlaybackSupported(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsCollaborativePlaybackSupportedForDevice(
    const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
    bool& isSupported)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(selectedAudioDevice.get())) {
        HiLog::Error(LABEL, "Write [selectedAudioDevice] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_SUPPORTED_FOR_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_SUPPORTED_FOR_DEVICE));
        return errCode;
    }

    isSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsCollaborativePlaybackEnabledForDevice(
    const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
    bool& enabled)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(selectedAudioDevice.get())) {
        HiLog::Error(LABEL, "Write [selectedAudioDevice] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_ENABLED_FOR_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_COLLABORATIVE_PLAYBACK_ENABLED_FOR_DEVICE));
        return errCode;
    }

    enabled = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioSessionScene(
    int32_t audioSessionScene)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(audioSessionScene)) {
        HiLog::Error(LABEL, "Write [audioSessionScene] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_SCENE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_SCENE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetDefaultOutputDevice(
    int32_t& deviceType)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DEFAULT_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_DEFAULT_OUTPUT_DEVICE));
        return errCode;
    }

    deviceType = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetDefaultOutputDevice(
    int32_t deviceType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEFAULT_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DEFAULT_OUTPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ForceVolumeKeyControlType(
    int32_t volumeType,
    int32_t duration,
    int32_t& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(duration)) {
        HiLog::Error(LABEL, "Write [duration] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_FORCE_VOLUME_KEY_CONTROL_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_FORCE_VOLUME_KEY_CONTROL_TYPE));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetQueryDeviceVolumeBehaviorCallback(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_QUERY_DEVICE_VOLUME_BEHAVIOR_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_QUERY_DEVICE_VOLUME_BEHAVIOR_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetVADeviceBroker(
    sptr<IRemoteObject>& client)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_V_A_DEVICE_BROKER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_V_A_DEVICE_BROKER));
        return errCode;
    }

    client = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetVADeviceController(
    const std::string& macAddress,
    sptr<IRemoteObject>& controller)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_V_A_DEVICE_CONTROLLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_V_A_DEVICE_CONTROLLER));
        return errCode;
    }

    controller = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAppConcurrencyMode(
    int32_t appUid,
    int32_t mode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appUid)) {
        HiLog::Error(LABEL, "Write [appUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(mode)) {
        HiLog::Error(LABEL, "Write [mode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_APP_CONCURRENCY_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_APP_CONCURRENCY_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAppSilentOnDisplay(
    int32_t displayId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(displayId)) {
        HiLog::Error(LABEL, "Write [displayId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_APP_SILENT_ON_DISPLAY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_APP_SILENT_ON_DISPLAY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsIntelligentNoiseReductionEnabledForCurrentDevice(
    int32_t sourceType,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(sourceType)) {
        HiLog::Error(LABEL, "Write [sourceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_INTELLIGENT_NOISE_REDUCTION_ENABLED_FOR_CURRENT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_INTELLIGENT_NOISE_REDUCTION_ENABLED_FOR_CURRENT_DEVICE));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSystemVolumeDegree(
    int32_t volumeType,
    int32_t volumeDegree,
    int32_t volumeFlag,
    int32_t uid)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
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
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_DEGREE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_DEGREE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSystemVolumeDegree(
    int32_t volumeType,
    int32_t uid,
    int32_t& volumeDegree)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE));
        return errCode;
    }

    volumeDegree = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetMinVolumeDegree(
    int32_t volumeType,
    int32_t deviceType,
    int32_t& volumeDegree)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_DEGREE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_MIN_VOLUME_DEGREE));
        return errCode;
    }

    volumeDegree = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAncoSourceOutputStreamMute(
    int32_t uid,
    bool setMute)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(setMute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [setMute] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ANCO_SOURCE_OUTPUT_STREAM_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ANCO_SOURCE_OUTPUT_STREAM_MUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::UpdateSafeVolumeByStrMode()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_SAFE_VOLUME_BY_STR_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_SAFE_VOLUME_BY_STR_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetOffloadAllowedForUid(
    uint32_t uid,
    bool allowed)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(allowed ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [allowed] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_OFFLOAD_ALLOWED_FOR_UID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_OFFLOAD_ALLOWED_FOR_UID));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RecordBootAnimationClientStateTime(
    const std::vector<int64_t>& info)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (info.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(info.size());
    for (auto it38 = info.begin(); it38 != info.end(); ++it38) {
        if (!data.WriteInt64((*it38))) {
            HiLog::Error(LABEL, "Write [(*it38)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RECORD_BOOT_ANIMATION_CLIENT_STATE_TIME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioDebugInfo(
    uint32_t sessionId,
    std::shared_ptr<AudioDebugInfo>& audioDebugInfo)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_DEBUG_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_DEBUG_INFO));
        return errCode;
    }

    audioDebugInfo = std::shared_ptr<AudioDebugInfo>(reply.ReadParcelable<AudioDebugInfo>());
    if (!audioDebugInfo) {
        HiLog::Error(LABEL, "Read [AudioDebugInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioZoneByName(
    const std::string& name,
    int32_t& zoneId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(name))) {
        HiLog::Error(LABEL, "Write [name] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE_BY_NAME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE_BY_NAME));
        return errCode;
    }

    zoneId = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::AddStreamsToAudioZone(
    int32_t zoneId,
    const std::vector<AudioZoneStream>& streams)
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
    if (streams.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(streams.size());
    for (auto it39 = streams.begin(); it39 != streams.end(); ++it39) {
        if (!data.WriteParcelable(&(*it39))) {
            HiLog::Error(LABEL, "Write [(*it39)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_STREAMS_TO_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_STREAMS_TO_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RemoveStreamsFromAudioZone(
    int32_t zoneId,
    const std::vector<AudioZoneStream>& streams)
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
    if (streams.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(streams.size());
    for (auto it40 = streams.begin(); it40 != streams.end(); ++it40) {
        if (!data.WriteParcelable(&(*it40))) {
            HiLog::Error(LABEL, "Write [(*it40)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_STREAMS_FROM_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_STREAMS_FROM_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SelectInputDevice(
    const std::shared_ptr<AudioDeviceDescriptor>& audioDeviceDescriptor)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(audioDeviceDescriptor.get())) {
        HiLog::Error(LABEL, "Write [audioDeviceDescriptor] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SELECT_INPUT_DEVICE_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SELECT_INPUT_DEVICE_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSelectedInputDevice(
    std::shared_ptr<AudioDeviceDescriptor>& audioDeviceDescriptor)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SELECTED_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SELECTED_INPUT_DEVICE));
        return errCode;
    }

    audioDeviceDescriptor = std::shared_ptr<AudioDeviceDescriptor>(reply.ReadParcelable<AudioDeviceDescriptor>());
    if (!audioDeviceDescriptor) {
        HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::ClearSelectedInputDevice()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CLEAR_SELECTED_INPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CLEAR_SELECTED_INPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::PreferBluetoothAndNearlinkRecord(
    uint32_t category)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(category)) {
        HiLog::Error(LABEL, "Write [category] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_PREFER_BLUETOOTH_AND_NEARLINK_RECORD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_PREFER_BLUETOOTH_AND_NEARLINK_RECORD));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetPreferBluetoothAndNearlinkRecord(
    uint32_t& category)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_PREFER_BLUETOOTH_AND_NEARLINK_RECORD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_PREFER_BLUETOOTH_AND_NEARLINK_RECORD));
        return errCode;
    }

    category = reply.ReadUint32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::RestoreOutputDevice(
    const sptr<AudioRendererFilter>& audioRendererFilter)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(audioRendererFilter)) {
        HiLog::Error(LABEL, "Write [audioRendererFilter] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RESTORE_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RESTORE_OUTPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ReloadLoudVolumeMode(
    int32_t streamInFocus,
    int32_t setVolMode,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(streamInFocus)) {
        HiLog::Error(LABEL, "Write [streamInFocus] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(setVolMode)) {
        HiLog::Error(LABEL, "Write [setVolMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RELOAD_LOUD_VOLUME_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RELOAD_LOUD_VOLUME_MODE));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsSupportInnerCaptureOffload(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SUPPORT_INNER_CAPTURE_OFFLOAD), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_SUPPORT_INNER_CAPTURE_OFFLOAD));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SelectPrivateDevice(
    int32_t devType,
    const std::string& macAddress)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(devType)) {
        HiLog::Error(LABEL, "Write [devType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(macAddress))) {
        HiLog::Error(LABEL, "Write [macAddress] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SELECT_PRIVATE_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SELECT_PRIVATE_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ForceSelectDevice(
    int32_t devType,
    const std::string& macAddress,
    const sptr<AudioRendererFilter>& filter)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(devType)) {
        HiLog::Error(LABEL, "Write [devType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(macAddress))) {
        HiLog::Error(LABEL, "Write [macAddress] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(filter)) {
        HiLog::Error(LABEL, "Write [filter] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_FORCE_SELECT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_FORCE_SELECT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetActiveHfpDevice(
    const std::string& macAddress)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ACTIVE_HFP_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ACTIVE_HFP_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RestoreDistributedDeviceInfo()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RESTORE_DISTRIBUTED_DEVICE_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RESTORE_DISTRIBUTED_DEVICE_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSleVoiceStatusFlag(
    bool isSleVoiceStatus)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isSleVoiceStatus ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isSleVoiceStatus] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SLE_VOICE_STATUS_FLAG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SLE_VOICE_STATUS_FLAG));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetVirtualCall(
    bool& isVirtualCall)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_VIRTUAL_CALL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_VIRTUAL_CALL));
        return errCode;
    }

    isVirtualCall = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::AddUidUsagesToAudioZone(
    int32_t zoneId,
    int32_t uid,
    const std::set<int32_t>& usages)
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
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (usages.size() > static_cast<size_t>(SET_MAX_SIZE)) {
        HiLog::Error(LABEL, "The set size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(usages.size());
    for (auto it41 = usages.begin(); it41 != usages.end(); ++it41) {
        if (!data.WriteInt32((*it41))) {
            HiLog::Error(LABEL, "Write [(*it41)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_UID_USAGES_TO_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_UID_USAGES_TO_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RemoveUidUsagesFromAudioZone(
    int32_t zoneId,
    int32_t uid,
    const std::set<int32_t>& usages)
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
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (usages.size() > static_cast<size_t>(SET_MAX_SIZE)) {
        HiLog::Error(LABEL, "The set size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(usages.size());
    for (auto it42 = usages.begin(); it42 != usages.end(); ++it42) {
        if (!data.WriteInt32((*it42))) {
            HiLog::Error(LABEL, "Write [(*it42)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_UID_USAGES_FROM_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_UID_USAGES_FROM_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::EnableMuteSuggestionWhenMixWithOthers(
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_MUTE_SUGGESTION_WHEN_MIX_WITH_OTHERS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_MUTE_SUGGESTION_WHEN_MIX_WITH_OTHERS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioSessionCapturerMuteHint(
    bool mute)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(mute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [mute] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_CAPTURER_MUTE_HINT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_CAPTURER_MUTE_HINT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsOtherMediaPlaying(
    bool& retIsExistence)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_OTHER_MEDIA_PLAYING), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_OTHER_MEDIA_PLAYING));
        return errCode;
    }

    retIsExistence = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioSceneFromAllZones(
    int32_t& audioScene)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_SCENE_FROM_ALL_ZONES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_SCENE_FROM_ALL_ZONES));
        return errCode;
    }

    audioScene = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::UpdateContextForAudioZone(
    int32_t zoneId,
    const AudioZoneContext& context)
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
    if (!data.WriteParcelable(&context)) {
        HiLog::Error(LABEL, "Write [context] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_CONTEXT_FOR_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_UPDATE_CONTEXT_FOR_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetCustomAudioMix(
    const std::string& zoneName,
    const std::vector<AudioZoneMix>& audioMixes)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(zoneName))) {
        HiLog::Error(LABEL, "Write [zoneName] failed!");
        return ERR_INVALID_DATA;
    }
    if (audioMixes.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(audioMixes.size());
    for (auto it43 = audioMixes.begin(); it43 != audioMixes.end(); ++it43) {
        if (!data.WriteParcelable(&(*it43))) {
            HiLog::Error(LABEL, "Write [(*it43)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CUSTOM_AUDIO_MIX), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_CUSTOM_AUDIO_MIX));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::NotifyStreamSilentChange(
    int32_t clientPid,
    uint32_t streamId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(clientPid)) {
        HiLog::Error(LABEL, "Write [clientPid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_NOTIFY_STREAM_SILENT_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsAdaptiveSpatialRenderingEnabled(
    const std::string& address,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(address))) {
        HiLog::Error(LABEL, "Write [address] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ADAPTIVE_SPATIAL_RENDERING_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_ADAPTIVE_SPATIAL_RENDERING_ENABLED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAdaptiveSpatialRenderingEnabled(
    const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(selectedAudioDevice.get())) {
        HiLog::Error(LABEL, "Write [selectedAudioDevice] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ADAPTIVE_SPATIAL_RENDERING_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_ADAPTIVE_SPATIAL_RENDERING_ENABLED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetCurrentSpatialAudioSourceType(
    int32_t& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CURRENT_SPATIAL_AUDIO_SOURCE_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CURRENT_SPATIAL_AUDIO_SOURCE_TYPE));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioSessionBehavior(
    uint32_t behavior)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(behavior)) {
        HiLog::Error(LABEL, "Write [behavior] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_BEHAVIOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SESSION_BEHAVIOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetDeclaredDeviceTypes(
    const std::set<int32_t>& deviceTypes)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (deviceTypes.size() > static_cast<size_t>(SET_MAX_SIZE)) {
        HiLog::Error(LABEL, "The set size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(deviceTypes.size());
    for (auto it44 = deviceTypes.begin(); it44 != deviceTypes.end(); ++it44) {
        if (!data.WriteInt32((*it44))) {
            HiLog::Error(LABEL, "Write [(*it44)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DECLARED_DEVICE_TYPES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_DECLARED_DEVICE_TYPES));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetActiveStreamsVolumeInfo(
    std::vector<ActiveStreamVolumeInfo>& ActiveStreamsVolumeInfo)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_STREAMS_VOLUME_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_ACTIVE_STREAMS_VOLUME_INFO));
        return errCode;
    }

    int32_t ActiveStreamsVolumeInfoSize = reply.ReadInt32();
    if (ActiveStreamsVolumeInfoSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i45 = 0; i45 < ActiveStreamsVolumeInfoSize; ++i45) {
        std::unique_ptr<ActiveStreamVolumeInfo> value45(reply.ReadParcelable<ActiveStreamVolumeInfo>());
        if (!value45) {
            HiLog::Error(LABEL, "Read [ActiveStreamVolumeInfo] failed!");
            return ERR_INVALID_DATA;
        }

        ActiveStreamsVolumeInfo.push_back(*value45);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioZoneVolumeConfig(
    const std::string& zoneName,
    const std::vector<AudioZoneVolumeConfig>& configs)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(zoneName))) {
        HiLog::Error(LABEL, "Write [zoneName] failed!");
        return ERR_INVALID_DATA;
    }
    if (configs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(configs.size());
    for (auto it46 = configs.begin(); it46 != configs.end(); ++it46) {
        if (!data.WriteParcelable(&(*it46))) {
            HiLog::Error(LABEL, "Write [(*it46)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_ZONE_VOLUME_CONFIG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_ZONE_VOLUME_CONFIG));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::TriggerAudioZoneVolumeSync()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_TRIGGER_AUDIO_ZONE_VOLUME_SYNC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_TRIGGER_AUDIO_ZONE_VOLUME_SYNC));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetMediaOutputDevice(
    int32_t deviceType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_MEDIA_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_MEDIA_OUTPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetRegisterInterruptCallbackFlag(
    uint32_t streamId,
    bool interruptCallbackFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(interruptCallbackFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [interruptCallbackFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_REGISTER_INTERRUPT_CALLBACK_FLAG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_REGISTER_INTERRUPT_CALLBACK_FLAG));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetRegisterStateChangeCallbackFlag(
    bool stateChangeCallbackFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(stateChangeCallbackFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [stateChangeCallbackFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_REGISTER_STATE_CHANGE_CALLBACK_FLAG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_REGISTER_STATE_CHANGE_CALLBACK_FLAG));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSessionDebugInfo(
    std::shared_ptr<AudioSessionDebugInfo>& sessionDebugInfo)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SESSION_DEBUG_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SESSION_DEBUG_INFO));
        return errCode;
    }

    sessionDebugInfo = std::shared_ptr<AudioSessionDebugInfo>(reply.ReadParcelable<AudioSessionDebugInfo>());
    if (!sessionDebugInfo) {
        HiLog::Error(LABEL, "Read [AudioSessionDebugInfo] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetCurrentRendererChangeInfosForZone(
    int32_t zoneId,
    std::vector<std::shared_ptr<AudioRendererChangeInfo>>& infos)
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

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CURRENT_RENDERER_CHANGE_INFOS_FOR_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_CURRENT_RENDERER_CHANGE_INFOS_FOR_ZONE));
        return errCode;
    }

    int32_t infosSize = reply.ReadInt32();
    if (infosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i47 = 0; i47 < infosSize; ++i47) {
        std::shared_ptr<AudioRendererChangeInfo> value47 = std::shared_ptr<AudioRendererChangeInfo>(reply.ReadParcelable<AudioRendererChangeInfo>());
        if (!value47) {
            HiLog::Error(LABEL, "Read [AudioRendererChangeInfo] failed!");
            return ERR_INVALID_DATA;
        }
        infos.push_back(value47);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::CreateLoopback(
    int32_t mode,
    int32_t type,
    const sptr<IRemoteObject>& cbObject,
    sptr<IRemoteObject>& loopback,
    int32_t& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(mode)) {
        HiLog::Error(LABEL, "Write [mode] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(type)) {
        HiLog::Error(LABEL, "Write [type] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(cbObject)) {
        HiLog::Error(LABEL, "Write [cbObject] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CREATE_LOOPBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_CREATE_LOOPBACK));
        return errCode;
    }

    loopback = reply.ReadRemoteObject();

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::DestroyLoopback(
    int32_t type,
    int32_t& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DESTROY_LOOPBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DESTROY_LOOPBACK));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetAudioZoneForApp(
    const std::vector<int32_t>& userIds,
    std::vector<int32_t>& retUserIds)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (userIds.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(userIds.size());
    for (auto it48 = userIds.begin(); it48 != userIds.end(); ++it48) {
        if (!data.WriteInt32((*it48))) {
            HiLog::Error(LABEL, "Write [(*it48)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE_FOR_APP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_AUDIO_ZONE_FOR_APP));
        return errCode;
    }

    int32_t retUserIdsSize = reply.ReadInt32();
    if (retUserIdsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i49 = 0; i49 < retUserIdsSize; ++i49) {
        int32_t value49 = reply.ReadInt32();
        retUserIds.push_back(value49);
    }
    return ERR_OK;
}

ErrCode AudioPolicyProxy::AddStreamIdToAudioZone(
    int32_t zoneId,
    uint32_t streamId)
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
    if (!data.WriteUint32(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_STREAM_ID_TO_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ADD_STREAM_ID_TO_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RemoveStreamIdFromAudioZone(
    int32_t zoneId,
    uint32_t streamId)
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
    if (!data.WriteUint32(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_STREAM_ID_FROM_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_STREAM_ID_FROM_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsPersonalizedSpatializationSupported(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_PERSONALIZED_SPATIALIZATION_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_PERSONALIZED_SPATIALIZATION_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsPersonalizedSpatializationEnabled(
    const std::string& address,
    bool& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(address))) {
        HiLog::Error(LABEL, "Write [address] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_PERSONALIZED_SPATIALIZATION_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_PERSONALIZED_SPATIALIZATION_ENABLED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetPersonalizedSpatializationEnabled(
    const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(selectedAudioDevice.get())) {
        HiLog::Error(LABEL, "Write [selectedAudioDevice] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_PERSONALIZED_SPATIALIZATION_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_PERSONALIZED_SPATIALIZATION_ENABLED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::DownloadPersonalizedHRTF(
    int fd,
    int64_t length)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteFileDescriptor(fd)) {
        HiLog::Error(LABEL, "Write [fd] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt64(length)) {
        HiLog::Error(LABEL, "Write [length] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DOWNLOAD_PERSONALIZED_H_R_T_F), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_DOWNLOAD_PERSONALIZED_H_R_T_F));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::IsAudioSeparationEffectSupported(
    bool& ret)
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_AUDIO_SEPARATION_EFFECT_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_IS_AUDIO_SEPARATION_EFFECT_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioSeparationEffectEnabled(
    bool enabled,
    int32_t uid,
    int64_t streamId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enabled ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enabled] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt64(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SEPARATION_EFFECT_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SEPARATION_EFFECT_ENABLED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetAudioSeparationEffectVolume(
    int32_t type,
    double volume)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(type)) {
        HiLog::Error(LABEL, "Write [type] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteDouble(volume)) {
        HiLog::Error(LABEL, "Write [volume] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SEPARATION_EFFECT_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_AUDIO_SEPARATION_EFFECT_VOLUME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetSystemVolumeChangeCallbackInfo(
    const SystemVolumeFilter& filter)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&filter)) {
        HiLog::Error(LABEL, "Write [filter] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RemoveSystemVolumeChangeCallbackInfo(
    const SystemVolumeFilter& filter)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&filter)) {
        HiLog::Error(LABEL, "Write [filter] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::RemoveAllSystemVolumeChangeCallbackInfo()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_ALL_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_REMOVE_ALL_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::PauseAudioFocusForExtAudioZone()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_PAUSE_AUDIO_FOCUS_FOR_EXT_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_PAUSE_AUDIO_FOCUS_FOR_EXT_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::ResumeAudioFocusForExtAudioZone()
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
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RESUME_AUDIO_FOCUS_FOR_EXT_AUDIO_ZONE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_RESUME_AUDIO_FOCUS_FOR_EXT_AUDIO_ZONE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::EnableSystemRecordController(
    bool show,
    const SystemRecordControllerConfig& config)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(show ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [show] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&config)) {
        HiLog::Error(LABEL, "Write [config] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_SYSTEM_RECORD_CONTROLLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_ENABLE_SYSTEM_RECORD_CONTROLLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::GetSystemVolumeDegreeWithDevice(
    int32_t volumeType,
    int32_t deviceType,
    const std::string& networkId,
    int32_t& volumeDegree)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(volumeType)) {
        HiLog::Error(LABEL, "Write [volumeType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(networkId))) {
        HiLog::Error(LABEL, "Write [networkId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE_WITH_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_GET_SYSTEM_VOLUME_DEGREE_WITH_DEVICE));
        return errCode;
    }

    volumeDegree = reply.ReadInt32();
    return ERR_OK;
}

ErrCode AudioPolicyProxy::SkipDeviceTypes(
    bool skipped,
    const std::vector<int32_t>& deviceTypes)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(skipped ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [skipped] failed!");
        return ERR_INVALID_DATA;
    }
    if (deviceTypes.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(deviceTypes.size());
    for (auto it50 = deviceTypes.begin(); it50 != deviceTypes.end(); ++it50) {
        if (!data.WriteInt32((*it50))) {
            HiLog::Error(LABEL, "Write [(*it50)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SKIP_DEVICE_TYPES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SKIP_DEVICE_TYPES));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetVoipRendererMute(
    int32_t appUid,
    int64_t streamId,
    bool muted,
    const sptr<IRemoteObject>& callerObj)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appUid)) {
        HiLog::Error(LABEL, "Write [appUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt64(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(muted ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [muted] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(callerObj)) {
        HiLog::Error(LABEL, "Write [callerObj] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_VOIP_RENDERER_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_VOIP_RENDERER_MUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode AudioPolicyProxy::SetVoipCapturerMute(
    int32_t appUid,
    int64_t streamId,
    bool muted,
    const sptr<IRemoteObject>& callerObj)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(appUid)) {
        HiLog::Error(LABEL, "Write [appUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt64(streamId)) {
        HiLog::Error(LABEL, "Write [streamId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(muted ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [muted] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(callerObj)) {
        HiLog::Error(LABEL, "Write [callerObj] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_VOIP_CAPTURER_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IAudioPolicyIpcCode::COMMAND_SET_VOIP_CAPTURER_MUTE));
        return errCode;
    }

    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
