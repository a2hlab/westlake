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

#include "standard_client_tracker_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

ErrCode StandardClientTrackerProxy::SetLowPowerVolumeImpl(
    float volume)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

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
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_SET_LOW_POWER_VOLUME_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardClientTrackerProxy::GetLowPowerVolumeImpl(
    float& volume)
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
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_GET_LOW_POWER_VOLUME_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_GET_LOW_POWER_VOLUME_IMPL));
        return errCode;
    }

    volume = reply.ReadFloat();
    return ERR_OK;
}

ErrCode StandardClientTrackerProxy::PausedStreamImpl(
    const StreamSetStateEventInternal& streamSetStateEventInternal)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamSetStateEventInternal)) {
        HiLog::Error(LABEL, "Write [streamSetStateEventInternal] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_PAUSED_STREAM_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardClientTrackerProxy::ResumeStreamImpl(
    const StreamSetStateEventInternal& streamSetStateEventInternal)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamSetStateEventInternal)) {
        HiLog::Error(LABEL, "Write [streamSetStateEventInternal] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_RESUME_STREAM_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardClientTrackerProxy::MuteStreamImpl(
    const StreamSetStateEventInternal& streamSetStateEventInternal)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamSetStateEventInternal)) {
        HiLog::Error(LABEL, "Write [streamSetStateEventInternal] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_MUTE_STREAM_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardClientTrackerProxy::UnmuteStreamImpl(
    const StreamSetStateEventInternal& streamSetStateEventInternal)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&streamSetStateEventInternal)) {
        HiLog::Error(LABEL, "Write [streamSetStateEventInternal] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_UNMUTE_STREAM_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardClientTrackerProxy::GetSingleStreamVolumeImpl(
    float& volume)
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
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_GET_SINGLE_STREAM_VOLUME_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_GET_SINGLE_STREAM_VOLUME_IMPL));
        return errCode;
    }

    volume = reply.ReadFloat();
    return ERR_OK;
}

ErrCode StandardClientTrackerProxy::SetOffloadModeImpl(
    int32_t state,
    bool isAppBack)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(state)) {
        HiLog::Error(LABEL, "Write [state] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isAppBack ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isAppBack] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_SET_OFFLOAD_MODE_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_SET_OFFLOAD_MODE_IMPL));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardClientTrackerProxy::UnsetOffloadModeImpl()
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
        static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_UNSET_OFFLOAD_MODE_IMPL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardClientTrackerIpcCode::COMMAND_UNSET_OFFLOAD_MODE_IMPL));
        return errCode;
    }

    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
