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

#include "standard_audio_server_manager_listener_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

ErrCode StandardAudioServerManagerListenerProxy::OnAudioParameterChange(
    const std::string& networkId,
    int32_t key,
    const std::string& condition,
    const std::string& value)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(networkId))) {
        HiLog::Error(LABEL, "Write [networkId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(key)) {
        HiLog::Error(LABEL, "Write [key] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(condition))) {
        HiLog::Error(LABEL, "Write [condition] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(value))) {
        HiLog::Error(LABEL, "Write [value] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_AUDIO_PARAMETER_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioServerManagerListenerProxy::OnCapturerState(
    bool isActive)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isActive ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isActive] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_CAPTURER_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_CAPTURER_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServerManagerListenerProxy::OnWakeupClose()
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
        static_cast<uint32_t>(IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_WAKEUP_CLOSE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_WAKEUP_CLOSE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServerManagerListenerProxy::OnDataTransferStateChange(
    int32_t callbackId,
    const AudioRendererDataTransferStateChangeInfo& info)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(callbackId)) {
        HiLog::Error(LABEL, "Write [callbackId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&info)) {
        HiLog::Error(LABEL, "Write [info] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_DATA_TRANSFER_STATE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioServerManagerListenerProxy::OnHdiRouteStateChange(
    const std::string& networkId,
    bool enable)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(networkId))) {
        HiLog::Error(LABEL, "Write [networkId] failed!");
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
        static_cast<uint32_t>(IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_HDI_ROUTE_STATE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioServerManagerListenerProxy::OnMuteStateChange(
    int32_t callbackId,
    int32_t uid,
    uint32_t sessionId,
    bool isMuted)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(callbackId)) {
        HiLog::Error(LABEL, "Write [callbackId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isMuted ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isMuted] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_MUTE_STATE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
