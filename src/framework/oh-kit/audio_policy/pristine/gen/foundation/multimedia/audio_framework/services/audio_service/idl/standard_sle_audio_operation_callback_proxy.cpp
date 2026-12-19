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

#include "standard_sle_audio_operation_callback_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

ErrCode StandardSleAudioOperationCallbackProxy::GetSleAudioDeviceList(
    std::vector<AudioDeviceDescriptor>& devices)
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
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SLE_AUDIO_DEVICE_LIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SLE_AUDIO_DEVICE_LIST));
        return errCode;
    }

    int32_t devicesSize = reply.ReadInt32();
    if (devicesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i1 = 0; i1 < devicesSize; ++i1) {
        std::unique_ptr<AudioDeviceDescriptor> value1(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value1) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }

        devices.push_back(*value1);
    }
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::GetSleVirtualAudioDeviceList(
    std::vector<AudioDeviceDescriptor>& devices)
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
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SLE_VIRTUAL_AUDIO_DEVICE_LIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SLE_VIRTUAL_AUDIO_DEVICE_LIST));
        return errCode;
    }

    int32_t devicesSize = reply.ReadInt32();
    if (devicesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < devicesSize; ++i2) {
        std::unique_ptr<AudioDeviceDescriptor> value2(reply.ReadParcelable<AudioDeviceDescriptor>());
        if (!value2) {
            HiLog::Error(LABEL, "Read [AudioDeviceDescriptor] failed!");
            return ERR_INVALID_DATA;
        }

        devices.push_back(*value2);
    }
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::IsInBandRingOpen(
    const std::string& device,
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

    if (!data.WriteString16(Str8ToStr16(device))) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_IS_IN_BAND_RING_OPEN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_IS_IN_BAND_RING_OPEN));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::GetSupportStreamType(
    const std::string& device,
    uint32_t& retType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(device))) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SUPPORT_STREAM_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_SUPPORT_STREAM_TYPE));
        return errCode;
    }

    retType = reply.ReadUint32();
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::SetActiveSinkDevice(
    const std::string& device,
    uint32_t streamType,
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

    if (!data.WriteString16(Str8ToStr16(device))) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(streamType)) {
        HiLog::Error(LABEL, "Write [streamType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_SET_ACTIVE_SINK_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_SET_ACTIVE_SINK_DEVICE));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::StartPlaying(
    const std::string& device,
    uint32_t streamType,
    int32_t timeoutMs,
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

    if (!data.WriteString16(Str8ToStr16(device))) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(streamType)) {
        HiLog::Error(LABEL, "Write [streamType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(timeoutMs)) {
        HiLog::Error(LABEL, "Write [timeoutMs] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_START_PLAYING), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_START_PLAYING));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::StopPlaying(
    const std::string& device,
    uint32_t streamType,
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

    if (!data.WriteString16(Str8ToStr16(device))) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(streamType)) {
        HiLog::Error(LABEL, "Write [streamType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_STOP_PLAYING), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_STOP_PLAYING));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::ConnectAllowedProfiles(
    const std::string& remoteAddr,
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

    if (!data.WriteString16(Str8ToStr16(remoteAddr))) {
        HiLog::Error(LABEL, "Write [remoteAddr] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_CONNECT_ALLOWED_PROFILES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_CONNECT_ALLOWED_PROFILES));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::SetDeviceAbsVolume(
    const std::string& remoteAddr,
    uint32_t volume,
    uint32_t streamType,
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

    if (!data.WriteString16(Str8ToStr16(remoteAddr))) {
        HiLog::Error(LABEL, "Write [remoteAddr] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(volume)) {
        HiLog::Error(LABEL, "Write [volume] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(streamType)) {
        HiLog::Error(LABEL, "Write [streamType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_SET_DEVICE_ABS_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_SET_DEVICE_ABS_VOLUME));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::SendUserSelection(
    const std::string& device,
    uint32_t sleStreamType,
    int32_t eventType,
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

    if (!data.WriteString16(Str8ToStr16(device))) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(sleStreamType)) {
        HiLog::Error(LABEL, "Write [sleStreamType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(eventType)) {
        HiLog::Error(LABEL, "Write [eventType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_SEND_USER_SELECTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_SEND_USER_SELECTION));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::GetRenderPosition(
    const std::string& device,
    uint32_t& delayValue)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(device))) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_RENDER_POSITION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_RENDER_POSITION));
        return errCode;
    }

    delayValue = reply.ReadUint32();
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::GetDeviceProductId(
    const std::string& remoteAddr,
    std::string& productId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(remoteAddr))) {
        HiLog::Error(LABEL, "Write [remoteAddr] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_DEVICE_PRODUCT_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_GET_DEVICE_PRODUCT_ID));
        return errCode;
    }

    productId = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode StandardSleAudioOperationCallbackProxy::IsAudioLoopbackSupported(
    const std::string& remoteAddr,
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

    if (!data.WriteString16(Str8ToStr16(remoteAddr))) {
        HiLog::Error(LABEL, "Write [remoteAddr] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardSleAudioOperationCallbackIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
