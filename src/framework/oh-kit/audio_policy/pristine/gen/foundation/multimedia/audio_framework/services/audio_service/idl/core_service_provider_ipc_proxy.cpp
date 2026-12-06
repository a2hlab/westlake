/*
 * Copyright (c) 2025-2026 Huawei Device Co., Ltd.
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

#include "core_service_provider_ipc_proxy.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

ErrCode CoreServiceProviderIpcProxy::UpdateSessionOperation(
    uint32_t sessionId,
    uint32_t operation,
    uint32_t operationMsg,
    bool needRemoveFromMap)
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
    if (!data.WriteUint32(operation)) {
        HiLog::Error(LABEL, "Write [operation] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(operationMsg)) {
        HiLog::Error(LABEL, "Write [operationMsg] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(needRemoveFromMap ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [needRemoveFromMap] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_UPDATE_SESSION_OPERATION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_UPDATE_SESSION_OPERATION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::SetDefaultOutputDevice(
    int32_t defaultOutputDevice,
    uint32_t sessionID,
    int32_t streamUsage,
    bool isRunning,
    bool skipForce)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(defaultOutputDevice)) {
        HiLog::Error(LABEL, "Write [defaultOutputDevice] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(sessionID)) {
        HiLog::Error(LABEL, "Write [sessionID] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(streamUsage)) {
        HiLog::Error(LABEL, "Write [streamUsage] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isRunning ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isRunning] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(skipForce ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [skipForce] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_SET_DEFAULT_OUTPUT_DEVICE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_SET_DEFAULT_OUTPUT_DEVICE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::GetAdapterNameBySessionId(
    uint32_t sessionID,
    std::string& name)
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GET_ADAPTER_NAME_BY_SESSION_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GET_ADAPTER_NAME_BY_SESSION_ID));
        return errCode;
    }

    name = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::GetProcessDeviceInfoBySessionId(
    uint32_t sessionID,
    AudioDeviceDescriptor& deviceInfo,
    AudioStreamInfo& streamInfo,
    bool& isUltraFast,
    bool isReloadProcess)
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
    if (!data.WriteInt32(isReloadProcess ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isReloadProcess] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GET_PROCESS_DEVICE_INFO_BY_SESSION_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GET_PROCESS_DEVICE_INFO_BY_SESSION_ID));
        return errCode;
    }

    std::unique_ptr<AudioDeviceDescriptor> deviceInfoInfo(reply.ReadParcelable<AudioDeviceDescriptor>());
    if (deviceInfoInfo != nullptr) {
        deviceInfo = *deviceInfoInfo;
    }

    std::unique_ptr<AudioStreamInfo> streamInfoInfo(reply.ReadParcelable<AudioStreamInfo>());
    if (streamInfoInfo != nullptr) {
        streamInfo = *streamInfoInfo;
    }

    isUltraFast = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::GenerateSessionId(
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GENERATE_SESSION_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GENERATE_SESSION_ID));
        return errCode;
    }

    sessionId = reply.ReadUint32();
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::ReloadCaptureSession(
    uint32_t sessionId,
    uint32_t operation)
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
    if (!data.WriteUint32(operation)) {
        HiLog::Error(LABEL, "Write [operation] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_RELOAD_CAPTURE_SESSION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_RELOAD_CAPTURE_SESSION));
        return errCode;
    }

    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::SetWakeUpAudioCapturerFromAudioServer(
    const AudioProcessConfig& config,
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_SET_WAKE_UP_AUDIO_CAPTURER_FROM_AUDIO_SERVER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_SET_WAKE_UP_AUDIO_CAPTURER_FROM_AUDIO_SERVER));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::GetPaIndexByPortName(
    const std::string& portName,
    uint32_t& ret)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(portName))) {
        HiLog::Error(LABEL, "Write [portName] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GET_PA_INDEX_BY_PORT_NAME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GET_PA_INDEX_BY_PORT_NAME));
        return errCode;
    }

    ret = reply.ReadUint32();
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::SetRendererTarget(
    uint32_t target,
    uint32_t lastTarget,
    uint32_t sessionId,
    int32_t targetUid,
    uint32_t targetStreamId,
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

    if (!data.WriteUint32(target)) {
        HiLog::Error(LABEL, "Write [target] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(lastTarget)) {
        HiLog::Error(LABEL, "Write [lastTarget] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(targetUid)) {
        HiLog::Error(LABEL, "Write [targetUid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(targetStreamId)) {
        HiLog::Error(LABEL, "Write [targetStreamId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_SET_RENDERER_TARGET), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_SET_RENDERER_TARGET));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::StartInjection(
    uint32_t target,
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

    if (!data.WriteUint32(target)) {
        HiLog::Error(LABEL, "Write [target] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_START_INJECTION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_START_INJECTION));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::RemoveIdForInjector(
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_REMOVE_ID_FOR_INJECTOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_REMOVE_ID_FOR_INJECTOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::ReleaseCaptureInjector()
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_RELEASE_CAPTURE_INJECTOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_RELEASE_CAPTURE_INJECTOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::RebuildCaptureInjector(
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_REBUILD_CAPTURE_INJECTOR), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_REBUILD_CAPTURE_INJECTOR));
        return errCode;
    }

    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::A2dpOffloadGetRenderPosition(
    uint32_t& delayValue,
    uint64_t& sendDataSize,
    uint32_t& timeStamp,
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_A2DP_OFFLOAD_GET_RENDER_POSITION), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_A2DP_OFFLOAD_GET_RENDER_POSITION));
        return errCode;
    }

    delayValue = reply.ReadUint32();
    sendDataSize = reply.ReadUint64();
    timeStamp = reply.ReadUint32();
    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::OnCheckActiveMusicTime(
    const std::string& reason)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(reason))) {
        HiLog::Error(LABEL, "Write [reason] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_ON_CHECK_ACTIVE_MUSIC_TIME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_ON_CHECK_ACTIVE_MUSIC_TIME));
        return errCode;
    }

    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::CaptureConcurrentCheck(
    uint32_t sessionID)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_CAPTURE_CONCURRENT_CHECK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::GetModuleNameBySessionId(
    uint32_t sessionID,
    std::string& name)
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GET_MODULE_NAME_BY_SESSION_ID), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_GET_MODULE_NAME_BY_SESSION_ID));
        return errCode;
    }

    name = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::SetCapturerMuteHint(
    uint32_t sessionId,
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

    if (!data.WriteUint32(sessionId)) {
        HiLog::Error(LABEL, "Write [sessionId] failed!");
        return ERR_INVALID_DATA;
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_SET_CAPTURER_MUTE_HINT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_SET_CAPTURER_MUTE_HINT));
        return errCode;
    }

    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::RecordBootStateTime(
    int32_t state,
    int32_t uid,
    int64_t curTime)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(state)) {
        HiLog::Error(LABEL, "Write [state] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt64(curTime)) {
        HiLog::Error(LABEL, "Write [curTime] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_RECORD_BOOT_STATE_TIME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::NotifySessionStandbyStatus(
    uint32_t sessionId,
    bool standbyStatus)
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
    if (!data.WriteInt32(standbyStatus ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [standbyStatus] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_SESSION_STANDBY_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::NotifyStreamStandby(
    int32_t pid,
    uint32_t streamId,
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

    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_STREAM_STANDBY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_STREAM_STANDBY));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::NotifyStreamStandbyResume(
    int32_t pid,
    uint32_t streamId,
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

    if (!data.WriteInt32(pid)) {
        HiLog::Error(LABEL, "Write [pid] failed!");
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_STREAM_STANDBY_RESUME), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_STREAM_STANDBY_RESUME));
        return errCode;
    }

    ret = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::IsSupportIndependentPipe(
    bool& support)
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
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_IS_SUPPORT_INDEPENDENT_PIPE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_IS_SUPPORT_INDEPENDENT_PIPE));
        return errCode;
    }

    support = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::NotifyDeviceStateChange(
    const std::string& networkId,
    int32_t role,
    bool isAvailable)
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
    if (!data.WriteInt32(role)) {
        HiLog::Error(LABEL, "Write [role] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isAvailable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isAvailable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_DEVICE_STATE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}

ErrCode CoreServiceProviderIpcProxy::NotifySilentStateChange(
    uint32_t sessionId,
    bool isSilent)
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
    if (!data.WriteInt32(isSilent ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isSilent] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_SILENT_STATE_CHANGE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_SILENT_STATE_CHANGE));
        return errCode;
    }

    return ERR_OK;
}
} // namespace AudioStandard
} // namespace OHOS
