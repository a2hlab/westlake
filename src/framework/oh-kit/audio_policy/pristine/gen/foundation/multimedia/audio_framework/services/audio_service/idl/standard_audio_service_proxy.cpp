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

#include "standard_audio_service_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

ErrCode StandardAudioServiceProxy::GetAudioParameter(
    const std::string& key,
    std::string& value)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_PARAMETER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_PARAMETER));
        return errCode;
    }

    value = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAudioParameter(
    const std::string& key,
    const std::string& value)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_PARAMETER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_PARAMETER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetExtraParameters(
    const std::string& mainKey,
    const std::vector<std::string>& subKyes,
    std::vector<StringPair>& parameters)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(mainKey))) {
        HiLog::Error(LABEL, "Write [mainKey] failed!");
        return ERR_INVALID_DATA;
    }
    if (subKyes.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(subKyes.size());
    for (auto it1 = subKyes.begin(); it1 != subKyes.end(); ++it1) {
        if (!data.WriteString16(Str8ToStr16((*it1)))) {
            HiLog::Error(LABEL, "Write [(*it1)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_EXTRA_PARAMETERS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_EXTRA_PARAMETERS));
        return errCode;
    }

    int32_t parametersSize = reply.ReadInt32();
    if (parametersSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < parametersSize; ++i2) {
        StringPair value2;
        if (StringPairBlockUnmarshalling(reply, value2) != ERR_NONE) {
            HiLog::Error(LABEL, "Read [value2] failed!");
            return ERR_INVALID_DATA;
        }
        parameters.push_back(value2);
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetExtraParameters(
    const std::string& key,
    const std::vector<StringPair>& kvpairs)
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
    if (kvpairs.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(kvpairs.size());
    for (auto it3 = kvpairs.begin(); it3 != kvpairs.end(); ++it3) {
        if (StringPairBlockMarshalling(data, (*it3)) != ERR_NONE) {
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_EXTRA_PARAMETERS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_EXTRA_PARAMETERS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetMicrophoneMute(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_MICROPHONE_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_MICROPHONE_MUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAudioScene(
    int32_t audioScene,
    int32_t a2dpOffloadFlag,
    bool scoExcludeFlag,
    int32_t phoneCallSceneType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(audioScene)) {
        HiLog::Error(LABEL, "Write [audioScene] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(a2dpOffloadFlag)) {
        HiLog::Error(LABEL, "Write [a2dpOffloadFlag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(scoExcludeFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [scoExcludeFlag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(phoneCallSceneType)) {
        HiLog::Error(LABEL, "Write [phoneCallSceneType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_SCENE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_SCENE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UpdateActiveDevicesRoute(
    const std::vector<IntPair>& activeDevices,
    int32_t a2dpOffloadFlag,
    uint32_t pipeId,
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

    if (activeDevices.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(activeDevices.size());
    for (auto it4 = activeDevices.begin(); it4 != activeDevices.end(); ++it4) {
        if (IntPairBlockMarshalling(data, (*it4)) != ERR_NONE) {
            HiLog::Error(LABEL, "Write [(*it4)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(a2dpOffloadFlag)) {
        HiLog::Error(LABEL, "Write [a2dpOffloadFlag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(pipeId)) {
        HiLog::Error(LABEL, "Write [pipeId] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_ACTIVE_DEVICES_ROUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_ACTIVE_DEVICES_ROUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UpdateDualToneState(
    bool enable,
    int32_t sessionId,
    const std::string& dupSinkName)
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
    if (!data.WriteInt32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(dupSinkName))) {
        HiLog::Error(LABEL, "Write [dupSinkName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_DUAL_TONE_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_DUAL_TONE_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetParameterCallback(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_PARAMETER_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_PARAMETER_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetAudioParameter(
    const std::string& networkId,
    int32_t key,
    const std::string& condition,
    std::string& value)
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
    if (!data.WriteInt32(key)) {
        HiLog::Error(LABEL, "Write [key] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(condition))) {
        HiLog::Error(LABEL, "Write [condition] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_PARAMETER_IN_STRING_IN_INT_IN_STRING_OUT_STRING), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_PARAMETER_IN_STRING_IN_INT_IN_STRING_OUT_STRING));
        return errCode;
    }

    value = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAudioParameter(
    const std::string& networkId,
    int32_t key,
    const std::string& condition,
    const std::string& value)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_PARAMETER_IN_STRING_IN_INT_IN_STRING_IN_STRING), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_PARAMETER_IN_STRING_IN_INT_IN_STRING_IN_STRING));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::NotifyDeviceInfo(
    const std::string& networkId,
    bool connected)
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
    if (!data.WriteInt32(connected ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [connected] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_DEVICE_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_DEVICE_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::NotifyTaskIdProxy(
    const std::string& taskId,
    bool connected)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(taskId))) {
        HiLog::Error(LABEL, "Write [taskId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(connected ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [connected] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_TASK_ID_PROXY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_TASK_ID_PROXY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CheckRemoteDeviceState(
    const std::string& networkId,
    int32_t deviceRole,
    bool isStartDevice)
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
    if (!data.WriteInt32(deviceRole)) {
        HiLog::Error(LABEL, "Write [deviceRole] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isStartDevice ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isStartDevice] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CHECK_REMOTE_DEVICE_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CHECK_REMOTE_DEVICE_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetVoiceVolume(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_VOICE_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_VOICE_VOLUME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAudioMonoState(
    bool audioMono)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(audioMono ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [audioMono] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_MONO_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_MONO_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAudioBalanceValue(
    float audioBalance)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteFloat(audioBalance)) {
        HiLog::Error(LABEL, "Write [audioBalance] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_BALANCE_VALUE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_BALANCE_VALUE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateAudioProcess(
    const AudioProcessConfig& config,
    int32_t& errorCode,
    const AudioPlaybackCaptureConfig& filterConfig,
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

    if (!data.WriteParcelable(&config)) {
        HiLog::Error(LABEL, "Write [config] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&filterConfig)) {
        HiLog::Error(LABEL, "Write [filterConfig] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_AUDIO_PROCESS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_AUDIO_PROCESS));
        return errCode;
    }

    errorCode = reply.ReadInt32();
    client = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::LoadAudioEffectLibraries(
    const std::vector<Library>& libraries,
    const std::vector<Effect>& effects,
    std::vector<Effect>& successEffects,
    bool& hasEffectsLoaded)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (libraries.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(libraries.size());
    for (auto it5 = libraries.begin(); it5 != libraries.end(); ++it5) {
        if (!data.WriteParcelable(&(*it5))) {
            HiLog::Error(LABEL, "Write [(*it5)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (effects.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(effects.size());
    for (auto it6 = effects.begin(); it6 != effects.end(); ++it6) {
        if (!data.WriteParcelable(&(*it6))) {
            HiLog::Error(LABEL, "Write [(*it6)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_LOAD_AUDIO_EFFECT_LIBRARIES), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_LOAD_AUDIO_EFFECT_LIBRARIES));
        return errCode;
    }

    int32_t successEffectsSize = reply.ReadInt32();
    if (successEffectsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i7 = 0; i7 < successEffectsSize; ++i7) {
        std::unique_ptr<Effect> value7(reply.ReadParcelable<Effect>());
        if (!value7) {
            HiLog::Error(LABEL, "Read [Effect] failed!");
            return ERR_INVALID_DATA;
        }

        successEffects.push_back(*value7);
    }
    hasEffectsLoaded = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateEffectChainManager(
    const std::vector<EffectChain>& effectChains,
    const EffectChainManagerParam& effectParam,
    const EffectChainManagerParam& enhanceParam)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (effectChains.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(effectChains.size());
    for (auto it8 = effectChains.begin(); it8 != effectChains.end(); ++it8) {
        if (!data.WriteParcelable(&(*it8))) {
            HiLog::Error(LABEL, "Write [(*it8)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteParcelable(&effectParam)) {
        HiLog::Error(LABEL, "Write [effectParam] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&enhanceParam)) {
        HiLog::Error(LABEL, "Write [enhanceParam] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_EFFECT_CHAIN_MANAGER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_EFFECT_CHAIN_MANAGER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetOutputDeviceSink(
    int32_t device,
    const std::string& sinkName)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(device)) {
        HiLog::Error(LABEL, "Write [device] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(sinkName))) {
        HiLog::Error(LABEL, "Write [sinkName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_OUTPUT_DEVICE_SINK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_OUTPUT_DEVICE_SINK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetActiveOutputDevice(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ACTIVE_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ACTIVE_OUTPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreatePlaybackCapturerManager(
    bool& isSuccess)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_PLAYBACK_CAPTURER_MANAGER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_PLAYBACK_CAPTURER_MANAGER));
        return errCode;
    }

    isSuccess = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RegiestPolicyProvider(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGIEST_POLICY_PROVIDER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RegistCoreServiceProvider(
    const sptr<IRemoteObject>& object)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGIST_CORE_SERVICE_PROVIDER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetWakeupSourceCallback(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_WAKEUP_SOURCE_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_WAKEUP_SOURCE_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UpdateSpatializationState(
    const AudioSpatializationState& spatializationState)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&spatializationState)) {
        HiLog::Error(LABEL, "Write [spatializationState] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_SPATIALIZATION_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_SPATIALIZATION_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UpdateSpatialDeviceType(
    int32_t spatialDeviceType)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(spatialDeviceType)) {
        HiLog::Error(LABEL, "Write [spatialDeviceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_SPATIAL_DEVICE_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_SPATIAL_DEVICE_TYPE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::OffloadSetVolume(
    float volume,
    uint32_t renderId)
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
    if (!data.WriteUint32(renderId)) {
        HiLog::Error(LABEL, "Write [renderId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_OFFLOAD_SET_VOLUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_OFFLOAD_SET_VOLUME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::NotifyStreamVolumeChanged(
    int32_t streamType,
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

    if (!data.WriteInt32(streamType)) {
        HiLog::Error(LABEL, "Write [streamType] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_STREAM_VOLUME_CHANGED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_STREAM_VOLUME_CHANGED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetSpatializationSceneType(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_SPATIALIZATION_SCENE_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_SPATIALIZATION_SCENE_TYPE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetMaxAmplitude(
    bool isOutputDevice,
    const std::string& deviceClass,
    int32_t sourceType,
    float& maxAmplitude)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isOutputDevice ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isOutputDevice] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(deviceClass))) {
        HiLog::Error(LABEL, "Write [deviceClass] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_MAX_AMPLITUDE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_MAX_AMPLITUDE));
        return errCode;
    }

    maxAmplitude = reply.ReadFloat();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetInputMaxAmplitude(
    const std::string& sourceName,
    float& maxAmplitude)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(sourceName))) {
        HiLog::Error(LABEL, "Write [sourceName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_INPUT_MAX_AMPLITUDE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_INPUT_MAX_AMPLITUDE));
        return errCode;
    }

    maxAmplitude = reply.ReadFloat();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::ResetRouteForDisconnect(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RESET_ROUTE_FOR_DISCONNECT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RESET_ROUTE_FOR_DISCONNECT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetEffectLatency(
    const std::string& sessionId,
    uint32_t& latency)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(sessionId))) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_EFFECT_LATENCY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_EFFECT_LATENCY));
        return errCode;
    }

    latency = reply.ReadUint32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UpdateLatencyTimestamp(
    const std::string& timestamp,
    bool isRenderer)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(timestamp))) {
        HiLog::Error(LABEL, "Write [timestamp] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isRenderer ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isRenderer] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_LATENCY_TIMESTAMP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_LATENCY_TIMESTAMP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAsrAecMode(
    int32_t asrAecMode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(asrAecMode)) {
        HiLog::Error(LABEL, "Write [asrAecMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_AEC_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_AEC_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetAsrAecMode(
    int32_t& asrAecMode)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_ASR_AEC_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_ASR_AEC_MODE));
        return errCode;
    }

    asrAecMode = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAsrNoiseSuppressionMode(
    int32_t asrNoiseSuppressionMode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(asrNoiseSuppressionMode)) {
        HiLog::Error(LABEL, "Write [asrNoiseSuppressionMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_NOISE_SUPPRESSION_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_NOISE_SUPPRESSION_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetOffloadMode(
    uint32_t sessionId,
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

    if (!data.WriteUint32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_OFFLOAD_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_OFFLOAD_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UnsetOffloadMode(
    uint32_t sessionId)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UNSET_OFFLOAD_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UNSET_OFFLOAD_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CheckHibernateState(
    bool onHibernate)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(onHibernate ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [onHibernate] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CHECK_HIBERNATE_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CHECK_HIBERNATE_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetAsrNoiseSuppressionMode(
    int32_t& asrNoiseSuppressionMode)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_ASR_NOISE_SUPPRESSION_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_ASR_NOISE_SUPPRESSION_MODE));
        return errCode;
    }

    asrNoiseSuppressionMode = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAsrWhisperDetectionMode(
    int32_t asrWhisperDetectionMode)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(asrWhisperDetectionMode)) {
        HiLog::Error(LABEL, "Write [asrWhisperDetectionMode] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_WHISPER_DETECTION_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_WHISPER_DETECTION_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetAsrWhisperDetectionMode(
    int32_t& asrWhisperDetectionMode)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_ASR_WHISPER_DETECTION_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_ASR_WHISPER_DETECTION_MODE));
        return errCode;
    }

    asrWhisperDetectionMode = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAsrVoiceControlMode(
    int32_t asrVoiceControlMode,
    bool on)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(asrVoiceControlMode)) {
        HiLog::Error(LABEL, "Write [asrVoiceControlMode] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(on ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [on] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_VOICE_CONTROL_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_VOICE_CONTROL_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAsrVoiceMuteMode(
    int32_t asrVoiceMuteMode,
    bool on)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(asrVoiceMuteMode)) {
        HiLog::Error(LABEL, "Write [asrVoiceMuteMode] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(on ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [on] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_VOICE_MUTE_MODE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ASR_VOICE_MUTE_MODE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::IsWhispering(
    int32_t& whisperRes)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_IS_WHISPERING), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_IS_WHISPERING));
        return errCode;
    }

    whisperRes = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetEffectOffloadEnabled(
    bool& isEffectOffloadEnabled)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_EFFECT_OFFLOAD_ENABLED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_EFFECT_OFFLOAD_ENABLED));
        return errCode;
    }

    isEffectOffloadEnabled = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetAudioEffectProperty(
    AudioEffectPropertyArray& propertyArray,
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_EFFECT_PROPERTY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_AUDIO_EFFECT_PROPERTY));
        return errCode;
    }

    std::unique_ptr<AudioEffectPropertyArray> propertyArrayInfo(reply.ReadParcelable<AudioEffectPropertyArray>());
    if (propertyArrayInfo != nullptr) {
        propertyArray = *propertyArrayInfo;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAudioEffectProperty(
    const AudioEffectPropertyArray& propertyArray,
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

    if (!data.WriteParcelable(&propertyArray)) {
        HiLog::Error(LABEL, "Write [propertyArray] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_EFFECT_PROPERTY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_EFFECT_PROPERTY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SuspendRenderSink(
    const std::string& sinkName)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(sinkName))) {
        HiLog::Error(LABEL, "Write [sinkName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SUSPEND_RENDER_SINK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SUSPEND_RENDER_SINK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RestoreRenderSink(
    const std::string& sinkName)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(sinkName))) {
        HiLog::Error(LABEL, "Write [sinkName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RESTORE_RENDER_SINK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RESTORE_RENDER_SINK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::LoadHdiEffectModel()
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_LOAD_HDI_EFFECT_MODEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_LOAD_HDI_EFFECT_MODEL));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UpdateEffectBtOffloadSupported(
    bool isSupported)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isSupported ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isSupported] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_EFFECT_BT_OFFLOAD_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_EFFECT_BT_OFFLOAD_SUPPORTED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetSinkMuteForSwitchDevice(
    const std::string& deviceClass,
    int32_t durationUs,
    bool mute,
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

    if (!data.WriteString16(Str8ToStr16(deviceClass))) {
        HiLog::Error(LABEL, "Write [deviceClass] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(durationUs)) {
        HiLog::Error(LABEL, "Write [durationUs] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(mute ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [mute] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_SINK_MUTE_FOR_SWITCH_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_SINK_MUTE_FOR_SWITCH_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetRotationToEffect(
    uint32_t rotate)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(rotate)) {
        HiLog::Error(LABEL, "Write [rotate] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ROTATION_TO_EFFECT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ROTATION_TO_EFFECT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UpdateSessionConnectionState(
    int32_t sessionID,
    int32_t state)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(sessionID)) {
        HiLog::Error(LABEL, "Write [sessionID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(state)) {
        HiLog::Error(LABEL, "Write [state] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_SESSION_CONNECTION_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UPDATE_SESSION_CONNECTION_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetNonInterruptMute(
    uint32_t sessionId,
    bool muteFlag)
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
    if (!data.WriteInt32(muteFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [muteFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_NON_INTERRUPT_MUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_NON_INTERRUPT_MUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RestoreSession(
    uint32_t sessionID,
    const RestoreInfoIpc& restoreInfoIpc)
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
    if (!data.WriteParcelable(&restoreInfoIpc)) {
        HiLog::Error(LABEL, "Write [restoreInfoIpc] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RESTORE_SESSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RESTORE_SESSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateIpcOfflineStream(
    int32_t& errorCode,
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_IPC_OFFLINE_STREAM), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_IPC_OFFLINE_STREAM));
        return errCode;
    }

    errorCode = reply.ReadInt32();
    client = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetOfflineAudioEffectChains(
    std::vector<std::string>& effectChains)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_OFFLINE_AUDIO_EFFECT_CHAINS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_OFFLINE_AUDIO_EFFECT_CHAINS));
        return errCode;
    }

    int32_t effectChainsSize = reply.ReadInt32();
    if (effectChainsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i9 = 0; i9 < effectChainsSize; ++i9) {
        std::string value9 = Str16ToStr8(reply.ReadString16());
        effectChains.push_back(value9);
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetStandbyStatus(
    uint32_t sessionId,
    bool& isStandby,
    int64_t& enterStandbyTime)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_STANDBY_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_STANDBY_STATUS));
        return errCode;
    }

    isStandby = reply.ReadInt32() == 1 ? true : false;
    enterStandbyTime = reply.ReadInt64();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GenerateSessionId(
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


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GENERATE_SESSION_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GENERATE_SESSION_ID));
        return errCode;
    }

    sessionId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetAllSinkInputs(
    std::vector<SinkInput>& sinkInputs)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_ALL_SINK_INPUTS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_ALL_SINK_INPUTS));
        return errCode;
    }

    int32_t sinkInputsSize = reply.ReadInt32();
    if (sinkInputsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i10 = 0; i10 < sinkInputsSize; ++i10) {
        std::unique_ptr<SinkInput> value10(reply.ReadParcelable<SinkInput>());
        if (!value10) {
            HiLog::Error(LABEL, "Read [SinkInput] failed!");
            return ERR_INVALID_DATA;
        }

        sinkInputs.push_back(*value10);
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::NotifyAccountsChanged()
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_ACCOUNTS_CHANGED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_ACCOUNTS_CHANGED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::NotifyAudioPolicyReady()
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_AUDIO_POLICY_READY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_AUDIO_POLICY_READY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetInnerCapLimit(
    uint32_t innerCapLimit)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(innerCapLimit)) {
        HiLog::Error(LABEL, "Write [innerCapLimit] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_INNER_CAP_LIMIT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_INNER_CAP_LIMIT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::LoadHdiAdapter(
    uint32_t devMgrType,
    const std::string& adapterName)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(devMgrType)) {
        HiLog::Error(LABEL, "Write [devMgrType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(adapterName))) {
        HiLog::Error(LABEL, "Write [adapterName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_LOAD_HDI_ADAPTER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_LOAD_HDI_ADAPTER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UnloadHdiAdapter(
    uint32_t devMgrType,
    const std::string& adapterName,
    bool force)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(devMgrType)) {
        HiLog::Error(LABEL, "Write [devMgrType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(adapterName))) {
        HiLog::Error(LABEL, "Write [adapterName] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(force ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [force] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UNLOAD_HDI_ADAPTER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UNLOAD_HDI_ADAPTER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CheckCaptureLimit(
    const AudioPlaybackCaptureConfig& config,
    int32_t& innerCapId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CHECK_CAPTURE_LIMIT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CHECK_CAPTURE_LIMIT));
        return errCode;
    }

    innerCapId = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::ReleaseCaptureLimit(
    int32_t innerCapId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(innerCapId)) {
        HiLog::Error(LABEL, "Write [innerCapId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RELEASE_CAPTURE_LIMIT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RELEASE_CAPTURE_LIMIT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateHdiSinkPort(
    const std::string& deviceClass,
    const std::string& idInfo,
    const IAudioSinkAttr& attr,
    uint32_t& renderId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(deviceClass))) {
        HiLog::Error(LABEL, "Write [deviceClass] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(idInfo))) {
        HiLog::Error(LABEL, "Write [idInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&attr)) {
        HiLog::Error(LABEL, "Write [attr] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_HDI_SINK_PORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_HDI_SINK_PORT));
        return errCode;
    }

    renderId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateSinkPort(
    uint32_t idBase,
    uint32_t idType,
    const std::string& idInfo,
    const IAudioSinkAttr& attr,
    uint32_t& renderId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(idBase)) {
        HiLog::Error(LABEL, "Write [idBase] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(idType)) {
        HiLog::Error(LABEL, "Write [idType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(idInfo))) {
        HiLog::Error(LABEL, "Write [idInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&attr)) {
        HiLog::Error(LABEL, "Write [attr] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_SINK_PORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_SINK_PORT));
        return errCode;
    }

    renderId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateHdiSourcePort(
    const std::string& deviceClass,
    const std::string& idInfo,
    const IAudioSourceAttr& attr,
    uint32_t& captureId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(deviceClass))) {
        HiLog::Error(LABEL, "Write [deviceClass] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(idInfo))) {
        HiLog::Error(LABEL, "Write [idInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&attr)) {
        HiLog::Error(LABEL, "Write [attr] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_HDI_SOURCE_PORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_HDI_SOURCE_PORT));
        return errCode;
    }

    captureId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateSourcePort(
    uint32_t idBase,
    uint32_t idType,
    const std::string& idInfo,
    const IAudioSourceAttr& attr,
    uint32_t& captureId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(idBase)) {
        HiLog::Error(LABEL, "Write [idBase] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(idType)) {
        HiLog::Error(LABEL, "Write [idType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(idInfo))) {
        HiLog::Error(LABEL, "Write [idInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&attr)) {
        HiLog::Error(LABEL, "Write [attr] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_SOURCE_PORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_SOURCE_PORT));
        return errCode;
    }

    captureId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RegisterVADeviceController(
    const std::string& macAddress,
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

    if (!data.WriteString16(Str8ToStr16(macAddress))) {
        HiLog::Error(LABEL, "Write [macAddress] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGISTER_V_A_DEVICE_CONTROLLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGISTER_V_A_DEVICE_CONTROLLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UnregisterVADeviceController(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UNREGISTER_V_A_DEVICE_CONTROLLER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UNREGISTER_V_A_DEVICE_CONTROLLER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::DestroyHdiPort(
    uint32_t id)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(id)) {
        HiLog::Error(LABEL, "Write [id] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_DESTROY_HDI_PORT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_DESTROY_HDI_PORT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetDeviceConnectedFlag(
    bool flag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(flag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [flag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_DEVICE_CONNECTED_FLAG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_DEVICE_CONNECTED_FLAG));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetDmDeviceType(
    uint16_t dmDeviceType,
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

    if (!data.WriteUint16(dmDeviceType)) {
        HiLog::Error(LABEL, "Write [dmDeviceType] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_DM_DEVICE_TYPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_DM_DEVICE_TYPE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RegisterDataTransferMonitorParam(
    int32_t callbackId,
    const DataTransferMonitorParam& param)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(callbackId)) {
        HiLog::Error(LABEL, "Write [callbackId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&param)) {
        HiLog::Error(LABEL, "Write [param] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGISTER_DATA_TRANSFER_MONITOR_PARAM), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGISTER_DATA_TRANSFER_MONITOR_PARAM));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UnregisterDataTransferMonitorParam(
    int32_t callbackId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(callbackId)) {
        HiLog::Error(LABEL, "Write [callbackId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UNREGISTER_DATA_TRANSFER_MONITOR_PARAM), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UNREGISTER_DATA_TRANSFER_MONITOR_PARAM));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RegisterDataTransferCallback(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGISTER_DATA_TRANSFER_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGISTER_DATA_TRANSFER_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::NotifySettingsDataReady()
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_SETTINGS_DATA_READY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_SETTINGS_DATA_READY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::IsAcousticEchoCancelerSupported(
    int32_t sourceType,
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_IS_ACOUSTIC_ECHO_CANCELER_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_IS_ACOUSTIC_ECHO_CANCELER_SUPPORTED));
        return errCode;
    }

    isSupported = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetLatestMuteState(
    uint32_t sessionId,
    bool muteFlag)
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
    if (!data.WriteInt32(muteFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [muteFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_LATEST_MUTE_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_LATEST_MUTE_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::ForceStopAudioStream(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_FORCE_STOP_AUDIO_STREAM), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_FORCE_STOP_AUDIO_STREAM));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateAudioWorkgroup(
    const sptr<IRemoteObject>& object,
    int32_t& workgroupId)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_AUDIO_WORKGROUP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_AUDIO_WORKGROUP));
        return errCode;
    }

    workgroupId = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::ReleaseAudioWorkgroup(
    int32_t workgroupId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(workgroupId)) {
        HiLog::Error(LABEL, "Write [workgroupId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RELEASE_AUDIO_WORKGROUP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RELEASE_AUDIO_WORKGROUP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::AddThreadToGroup(
    int32_t workgroupId,
    int32_t tokenId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(workgroupId)) {
        HiLog::Error(LABEL, "Write [workgroupId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(tokenId)) {
        HiLog::Error(LABEL, "Write [tokenId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_ADD_THREAD_TO_GROUP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_ADD_THREAD_TO_GROUP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RemoveThreadFromGroup(
    int32_t workgroupId,
    int32_t tokenId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(workgroupId)) {
        HiLog::Error(LABEL, "Write [workgroupId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(tokenId)) {
        HiLog::Error(LABEL, "Write [tokenId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REMOVE_THREAD_FROM_GROUP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REMOVE_THREAD_FROM_GROUP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::StartGroup(
    int32_t workgroupId,
    uint64_t startTime,
    uint64_t deadlineTime)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(workgroupId)) {
        HiLog::Error(LABEL, "Write [workgroupId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(startTime)) {
        HiLog::Error(LABEL, "Write [startTime] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(deadlineTime)) {
        HiLog::Error(LABEL, "Write [deadlineTime] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_START_GROUP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_START_GROUP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::StopGroup(
    int32_t workgroupId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(workgroupId)) {
        HiLog::Error(LABEL, "Write [workgroupId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_STOP_GROUP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_STOP_GROUP));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetBtHdiInvalidState()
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_BT_HDI_INVALID_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_BT_HDI_INVALID_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetKaraokeParameters(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_KARAOKE_PARAMETERS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_KARAOKE_PARAMETERS));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::IsAudioLoopbackSupported(
    int32_t mode,
    int32_t deviceType,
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED));
        return errCode;
    }

    ret = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::ImproveAudioWorkgroupPrio(
    const std::unordered_map<int32_t, bool>& threads)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (threads.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
        HiLog::Error(LABEL, "The map size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }

    data.WriteInt32(threads.size());
    for (auto it11 = threads.begin(); it11 != threads.end(); ++it11) {
        if (!data.WriteInt32((it11->first))) {
            HiLog::Error(LABEL, "Write [(it11->first)] failed!");
            return ERR_INVALID_DATA;
        }
        if (!data.WriteInt32((it11->second) ? 1 : 0)) {
            HiLog::Error(LABEL, "Write [(it11->second)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_IMPROVE_AUDIO_WORKGROUP_PRIO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RestoreAudioWorkgroupPrio(
    const std::unordered_map<int32_t, int32_t>& threads)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (threads.size() > static_cast<size_t>(MAP_MAX_SIZE)) {
        HiLog::Error(LABEL, "The map size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }

    data.WriteInt32(threads.size());
    for (auto it12 = threads.begin(); it12 != threads.end(); ++it12) {
        if (!data.WriteInt32((it12->first))) {
            HiLog::Error(LABEL, "Write [(it12->first)] failed!");
            return ERR_INVALID_DATA;
        }
        if (!data.WriteInt32((it12->second))) {
            HiLog::Error(LABEL, "Write [(it12->second)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RESTORE_AUDIO_WORKGROUP_PRIO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RESTORE_AUDIO_WORKGROUP_PRIO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetRenderWhitelist(
    const std::vector<std::string>& list)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (list.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(list.size());
    for (auto it13 = list.begin(); it13 != list.end(); ++it13) {
        if (!data.WriteString16(Str8ToStr16((*it13)))) {
            HiLog::Error(LABEL, "Write [(*it13)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_RENDER_WHITELIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_RENDER_WHITELIST));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetVolumeBySessionId(
    uint32_t sessionId,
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_VOLUME_BY_SESSION_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_VOLUME_BY_SESSION_ID));
        return errCode;
    }

    volume = reply.ReadFloat();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::AddCaptureInjector(
    uint32_t sinkPortidx,
    std::string& rate,
    std::string& format,
    std::string& channels,
    std::string& bufferSize)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sinkPortidx)) {
        HiLog::Error(LABEL, "Write [sinkPortidx] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_ADD_CAPTURE_INJECTOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_ADD_CAPTURE_INJECTOR));
        return errCode;
    }

    rate = Str16ToStr8(reply.ReadString16());
    format = Str16ToStr8(reply.ReadString16());
    channels = Str16ToStr8(reply.ReadString16());
    bufferSize = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RemoveCaptureInjector(
    uint32_t sinkPortidx)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(sinkPortidx)) {
        HiLog::Error(LABEL, "Write [sinkPortidx] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REMOVE_CAPTURE_INJECTOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REMOVE_CAPTURE_INJECTOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RegisterCallbackHandle(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGISTER_CALLBACK_HANDLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGISTER_CALLBACK_HANDLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetCurrentOutputPipeChangeInfos(
    std::vector<std::shared_ptr<AudioOutputPipeInfo>>& pipeChangeInfos)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_CURRENT_OUTPUT_PIPE_CHANGE_INFOS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_CURRENT_OUTPUT_PIPE_CHANGE_INFOS));
        return errCode;
    }

    int32_t pipeChangeInfosSize = reply.ReadInt32();
    if (pipeChangeInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i14 = 0; i14 < pipeChangeInfosSize; ++i14) {
        std::shared_ptr<AudioOutputPipeInfo> value14 = std::shared_ptr<AudioOutputPipeInfo>(reply.ReadParcelable<AudioOutputPipeInfo>());
        if (!value14) {
            HiLog::Error(LABEL, "Read [AudioOutputPipeInfo] failed!");
            return ERR_INVALID_DATA;
        }
        pipeChangeInfos.push_back(value14);
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetCurrentInputPipeChangeInfos(
    std::vector<std::shared_ptr<AudioInputPipeInfo>>& pipeChangeInfos)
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_CURRENT_INPUT_PIPE_CHANGE_INFOS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_CURRENT_INPUT_PIPE_CHANGE_INFOS));
        return errCode;
    }

    int32_t pipeChangeInfosSize = reply.ReadInt32();
    if (pipeChangeInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i15 = 0; i15 < pipeChangeInfosSize; ++i15) {
        std::shared_ptr<AudioInputPipeInfo> value15 = std::shared_ptr<AudioInputPipeInfo>(reply.ReadParcelable<AudioInputPipeInfo>());
        if (!value15) {
            HiLog::Error(LABEL, "Read [AudioInputPipeInfo] failed!");
            return ERR_INVALID_DATA;
        }
        pipeChangeInfos.push_back(value15);
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetCallbackHandleEnable(
    uint32_t callbackId,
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

    if (!data.WriteUint32(callbackId)) {
        HiLog::Error(LABEL, "Write [callbackId] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_CALLBACK_HANDLE_ENABLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_CALLBACK_HANDLE_ENABLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::ReleaseActiveDeviceRoute(
    int32_t deviceType,
    int32_t deviceFlag,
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

    if (!data.WriteInt32(deviceType)) {
        HiLog::Error(LABEL, "Write [deviceType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(deviceFlag)) {
        HiLog::Error(LABEL, "Write [deviceFlag] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RELEASE_ACTIVE_DEVICE_ROUTE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_RELEASE_ACTIVE_DEVICE_ROUTE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAuxiliarySinkEnable(
    bool isEnabled)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isEnabled ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isEnabled] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUXILIARY_SINK_ENABLE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUXILIARY_SINK_ENABLE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::ReportPlaybackCaptureUserChoice(
    uint32_t sessionId,
    bool choice)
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
    if (!data.WriteInt32(choice ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [choice] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REPORT_PLAYBACK_CAPTURE_USER_CHOICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REPORT_PLAYBACK_CAPTURE_USER_CHOICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::ReportWakeupEvent(
    const AudioWakeupTrackInfo& audioWakeupTrackInfo)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&audioWakeupTrackInfo)) {
        HiLog::Error(LABEL, "Write [audioWakeupTrackInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REPORT_WAKEUP_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAncoRecordingConfigChanged(
    const std::vector<std::string>& bundleNameList)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (bundleNameList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(bundleNameList.size());
    for (auto it16 = bundleNameList.begin(); it16 != bundleNameList.end(); ++it16) {
        if (!data.WriteString16(Str8ToStr16((*it16)))) {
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ANCO_RECORDING_CONFIG_CHANGED), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_ANCO_RECORDING_CONFIG_CHANGED));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetForegroundList(
    const std::vector<std::string>& list)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (list.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(list.size());
    for (auto it17 = list.begin(); it17 != list.end(); ++it17) {
        if (!data.WriteString16(Str8ToStr16((*it17)))) {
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_FOREGROUND_LIST), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_FOREGROUND_LIST));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetVolumeDataCount(
    const std::string& sinkName,
    int64_t& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(sinkName))) {
        HiLog::Error(LABEL, "Write [sinkName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_VOLUME_DATA_COUNT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_VOLUME_DATA_COUNT));
        return errCode;
    }

    ret = reply.ReadInt64();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetPrivacyTypeAudioServer(
    uint32_t sessionId,
    int32_t& privacyType,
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_PRIVACY_TYPE_AUDIO_SERVER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_PRIVACY_TYPE_AUDIO_SERVER));
        return errCode;
    }

    privacyType = reply.ReadInt32();
    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RegistAdapterManagerCallback(
    const sptr<IRemoteObject>& object,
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

    if (!data.WriteRemoteObject(object)) {
        HiLog::Error(LABEL, "Write [object] failed!");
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGIST_ADAPTER_MANAGER_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REGIST_ADAPTER_MANAGER_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::UnRegistAdapterManagerCallback(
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UN_REGIST_ADAPTER_MANAGER_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_UN_REGIST_ADAPTER_MANAGER_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::GetRemoteAudioParameter(
    const std::string& networkId,
    int32_t key,
    const std::string& condition,
    std::string& value)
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
    if (!data.WriteInt32(key)) {
        HiLog::Error(LABEL, "Write [key] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(condition))) {
        HiLog::Error(LABEL, "Write [condition] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_REMOTE_AUDIO_PARAMETER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_GET_REMOTE_AUDIO_PARAMETER));
        return errCode;
    }

    value = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::RequestUserPrivacyAuthority(
    uint32_t sessionId)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_REQUEST_USER_PRIVACY_AUTHORITY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::SetAudioSceneForPipe(
    uint32_t pipeId,
    int32_t audioScene,
    bool scoExcludeFlag)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(pipeId)) {
        HiLog::Error(LABEL, "Write [pipeId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(audioScene)) {
        HiLog::Error(LABEL, "Write [audioScene] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(scoExcludeFlag ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [scoExcludeFlag] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_SCENE_FOR_PIPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_SET_AUDIO_SCENE_FOR_PIPE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::CreateCallTransferProxy()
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
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_CALL_TRANSFER_PROXY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_CREATE_CALL_TRANSFER_PROXY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode StandardAudioServiceProxy::NotifySensitiveRecordPermit(
    uint32_t sessionId,
    bool isPermitted)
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
    if (!data.WriteInt32(isPermitted ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isPermitted] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_SENSITIVE_RECORD_PERMIT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IStandardAudioServiceIpcCode::COMMAND_NOTIFY_SENSITIVE_RECORD_PERMIT));
        return errCode;
    }

    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
