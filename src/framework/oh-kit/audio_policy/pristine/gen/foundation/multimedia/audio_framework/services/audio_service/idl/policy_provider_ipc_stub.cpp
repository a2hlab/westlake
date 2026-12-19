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

#include "policy_provider_ipc_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t PolicyProviderIpcStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IPolicyProviderIpcIpcCode>(code)) {
        case IPolicyProviderIpcIpcCode::COMMAND_GET_PROCESS_DEVICE_INFO: {
            std::unique_ptr<AudioProcessConfig> config(data.ReadParcelable<AudioProcessConfig>());
            if (!config) {
                HiLog::Error(LABEL, "Read [AudioProcessConfig] failed!");
                return ERR_INVALID_DATA;
            }

            bool lockFlag = data.ReadInt32() == 1 ? true : false;
            AudioDeviceDescriptor deviceInfo;
            ErrCode errCode = GetProcessDeviceInfo(*config, lockFlag, deviceInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&deviceInfo)) {
                    HiLog::Error(LABEL, "Write [deviceInfo] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_GET_REMOTE_DEVICE_NAME: {
            std::string deviceId = Str16ToStr8(data.ReadString16());
            std::string deviceName;
            ErrCode errCode = GetRemoteDeviceName(deviceId, deviceName);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(deviceName))) {
                    HiLog::Error(LABEL, "Write [deviceName] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_INIT_SHARED_VOLUME: {
            std::shared_ptr<AudioSharedMemory> buffer;
            ErrCode errCode = InitSharedVolume(buffer);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(buffer.get())) {
                    HiLog::Error(LABEL, "Write [buffer] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_NOTIFY_CAPTURER_ADDED: {
            std::unique_ptr<AudioCapturerInfo> capturerInfo(data.ReadParcelable<AudioCapturerInfo>());
            if (!capturerInfo) {
                HiLog::Error(LABEL, "Read [AudioCapturerInfo] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<AudioStreamInfo> streamInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!streamInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t sessionId = data.ReadUint32();
            ErrCode errCode = NotifyCapturerAdded(*capturerInfo, *streamInfo, sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_NOTIFY_WAKE_UP_CAPTURER_REMOVED: {
            ErrCode errCode = NotifyWakeUpCapturerRemoved();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_IS_ABS_VOLUME_SUPPORTED: {
            bool isSupported;
            ErrCode errCode = IsAbsVolumeSupported(isSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_OFFLOAD_GET_RENDER_POSITION: {
            uint32_t delayValue;
            uint64_t sendDataSize;
            uint32_t timeStamp;
            ErrCode errCode = OffloadGetRenderPosition(delayValue, sendDataSize, timeStamp);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(delayValue)) {
                    HiLog::Error(LABEL, "Write [delayValue] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(sendDataSize)) {
                    HiLog::Error(LABEL, "Write [sendDataSize] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint32(timeStamp)) {
                    HiLog::Error(LABEL, "Write [timeStamp] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_NEARLINK_GET_RENDER_POSITION: {
            uint32_t delayValue;
            ErrCode errCode = NearlinkGetRenderPosition(delayValue);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(delayValue)) {
                    HiLog::Error(LABEL, "Write [delayValue] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_GET_AND_SAVE_CLIENT_TYPE: {
            uint32_t uid = data.ReadUint32();
            std::string bundleName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = GetAndSaveClientType(uid, bundleName);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_GET_MAX_RENDERER_INSTANCES: {
            int32_t maxInstances;
            ErrCode errCode = GetMaxRendererInstances(maxInstances);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(maxInstances)) {
                    HiLog::Error(LABEL, "Write [maxInstances] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_IS_SUPPORT_INNER_CAPTURE_OFFLOAD: {
            bool isSupported;
            ErrCode errCode = IsSupportInnerCaptureOffload(isSupported);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isSupported ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isSupported] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_NOTIFY_CAPTURER_REMOVED: {
            uint64_t sessionId = data.ReadUint64();
            ErrCode errCode = NotifyCapturerRemoved(sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_LOAD_MODERN_INNER_CAP_SINK: {
            int32_t innerCapId = data.ReadInt32();
            ErrCode errCode = LoadModernInnerCapSink(innerCapId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_UNLOAD_MODERN_INNER_CAP_SINK: {
            int32_t innerCapId = data.ReadInt32();
            ErrCode errCode = UnloadModernInnerCapSink(innerCapId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_LOAD_MODERN_OFFLOAD_CAP_SOURCE: {
            ErrCode errCode = LoadModernOffloadCapSource();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_UNLOAD_MODERN_OFFLOAD_CAP_SOURCE: {
            ErrCode errCode = UnloadModernOffloadCapSource();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_CLEAR_AUDIO_FOCUS_BY_SESSION_I_D: {
            int32_t sessionID = data.ReadInt32();
            ErrCode errCode = ClearAudioFocusBySessionID(sessionID);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_IS_VALID_NETWORK_ID_FOR_SEND_EFFECT_PARAM: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            bool ret;
            ErrCode errCode = IsValidNetworkIdForSendEffectParam(networkId, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IPolicyProviderIpcIpcCode::COMMAND_NOTIFY_UPDATE_PERSONALIZED_SPATIALIZATION_STATE_RESULT: {
            int32_t ret = data.ReadInt32();
            ErrCode errCode = NotifyUpdatePersonalizedSpatializationStateResult(ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace AudioStandard
} // namespace OHOS
