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

#include "ipc_offline_stream_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

ErrCode IpcOfflineStreamProxy::CreateOfflineEffectChain(
    const std::string& chainName)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(chainName))) {
        HiLog::Error(LABEL, "Write [chainName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_CREATE_OFFLINE_EFFECT_CHAIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_CREATE_OFFLINE_EFFECT_CHAIN));
        return errCode;
    }

    return ERR_OK;
}

ErrCode IpcOfflineStreamProxy::ConfigureOfflineEffectChain(
    const AudioStreamInfo& inInfo,
    const AudioStreamInfo& outInfo)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&inInfo)) {
        HiLog::Error(LABEL, "Write [inInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&outInfo)) {
        HiLog::Error(LABEL, "Write [outInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_CONFIGURE_OFFLINE_EFFECT_CHAIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_CONFIGURE_OFFLINE_EFFECT_CHAIN));
        return errCode;
    }

    return ERR_OK;
}

ErrCode IpcOfflineStreamProxy::SetParamOfflineEffectChain(
    const std::vector<uint8_t>& param)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (param.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(param.size());
    for (auto it1 = param.begin(); it1 != param.end(); ++it1) {
        if (!data.WriteUint8((*it1))) {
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
        static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_SET_PARAM_OFFLINE_EFFECT_CHAIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_SET_PARAM_OFFLINE_EFFECT_CHAIN));
        return errCode;
    }

    return ERR_OK;
}

ErrCode IpcOfflineStreamProxy::GetParamOfflineEffectChain(
    std::vector<uint8_t>& param)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (param.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The list size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(param.size());
    for (auto it2 = param.begin(); it2 != param.end(); ++it2) {
        if (!data.WriteUint8((*it2))) {
            HiLog::Error(LABEL, "Write [(*it2)] failed!");
            return ERR_INVALID_DATA;
        }
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_GET_PARAM_OFFLINE_EFFECT_CHAIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_GET_PARAM_OFFLINE_EFFECT_CHAIN));
        return errCode;
    }

    param.clear();
    int32_t paramSize = reply.ReadInt32();
    if (paramSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i3 = 0; i3 < paramSize; ++i3) {
        uint8_t value3 = reply.ReadUint8();
        param.push_back(value3);
    }
    return ERR_OK;
}

ErrCode IpcOfflineStreamProxy::PrepareOfflineEffectChain(
    std::shared_ptr<AudioSharedMemory>& inBuffer,
    std::shared_ptr<AudioSharedMemory>& outBuffer)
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
        static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_PREPARE_OFFLINE_EFFECT_CHAIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_PREPARE_OFFLINE_EFFECT_CHAIN));
        return errCode;
    }

    inBuffer = std::shared_ptr<AudioSharedMemory>(reply.ReadParcelable<AudioSharedMemory>());
    if (!inBuffer) {
        HiLog::Error(LABEL, "Read [AudioSharedMemory] failed!");
        return ERR_INVALID_DATA;
    }
    outBuffer = std::shared_ptr<AudioSharedMemory>(reply.ReadParcelable<AudioSharedMemory>());
    if (!outBuffer) {
        HiLog::Error(LABEL, "Read [AudioSharedMemory] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_OK;
}

ErrCode IpcOfflineStreamProxy::ProcessOfflineEffectChain(
    uint32_t inSize,
    uint32_t outSize)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(inSize)) {
        HiLog::Error(LABEL, "Write [inSize] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(outSize)) {
        HiLog::Error(LABEL, "Write [outSize] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_PROCESS_OFFLINE_EFFECT_CHAIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_PROCESS_OFFLINE_EFFECT_CHAIN));
        return errCode;
    }

    return ERR_OK;
}

ErrCode IpcOfflineStreamProxy::ReleaseOfflineEffectChain()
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
        static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_RELEASE_OFFLINE_EFFECT_CHAIN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IIpcOfflineStreamIpcCode::COMMAND_RELEASE_OFFLINE_EFFECT_CHAIN));
        return errCode;
    }

    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
