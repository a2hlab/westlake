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

#include "core_service_provider_ipc_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

int32_t CoreServiceProviderIpcStub::OnRemoteRequest(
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
    switch (static_cast<ICoreServiceProviderIpcIpcCode>(code)) {
        case ICoreServiceProviderIpcIpcCode::COMMAND_UPDATE_SESSION_OPERATION: {
            uint32_t sessionId = data.ReadUint32();
            uint32_t operation = data.ReadUint32();
            uint32_t operationMsg = data.ReadUint32();
            bool needRemoveFromMap = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = UpdateSessionOperation(sessionId, operation, operationMsg, needRemoveFromMap);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_SET_DEFAULT_OUTPUT_DEVICE: {
            int32_t defaultOutputDevice = data.ReadInt32();
            uint32_t sessionID = data.ReadUint32();
            int32_t streamUsage = data.ReadInt32();
            bool isRunning = data.ReadInt32() == 1 ? true : false;
            bool skipForce = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetDefaultOutputDevice(defaultOutputDevice, sessionID, streamUsage, isRunning, skipForce);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_GET_ADAPTER_NAME_BY_SESSION_ID: {
            uint32_t sessionID = data.ReadUint32();
            std::string name;
            ErrCode errCode = GetAdapterNameBySessionId(sessionID, name);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(name))) {
                    HiLog::Error(LABEL, "Write [name] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_GET_PROCESS_DEVICE_INFO_BY_SESSION_ID: {
            uint32_t sessionID = data.ReadUint32();
            AudioDeviceDescriptor deviceInfo;
            AudioStreamInfo streamInfo;
            bool isUltraFast;
            bool isReloadProcess = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = GetProcessDeviceInfoBySessionId(sessionID, deviceInfo, streamInfo, isUltraFast, isReloadProcess);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&deviceInfo)) {
                    HiLog::Error(LABEL, "Write [deviceInfo] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteParcelable(&streamInfo)) {
                    HiLog::Error(LABEL, "Write [streamInfo] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(isUltraFast ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [isUltraFast] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_GENERATE_SESSION_ID: {
            uint32_t sessionId;
            ErrCode errCode = GenerateSessionId(sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(sessionId)) {
                    HiLog::Error(LABEL, "Write [sessionId] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_RELOAD_CAPTURE_SESSION: {
            uint32_t sessionId = data.ReadUint32();
            uint32_t operation = data.ReadUint32();
            ErrCode errCode = ReloadCaptureSession(sessionId, operation);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_SET_WAKE_UP_AUDIO_CAPTURER_FROM_AUDIO_SERVER: {
            std::unique_ptr<AudioProcessConfig> config(data.ReadParcelable<AudioProcessConfig>());
            if (!config) {
                HiLog::Error(LABEL, "Read [AudioProcessConfig] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t ret;
            ErrCode errCode = SetWakeUpAudioCapturerFromAudioServer(*config, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_GET_PA_INDEX_BY_PORT_NAME: {
            std::string portName = Str16ToStr8(data.ReadString16());
            uint32_t ret;
            ErrCode errCode = GetPaIndexByPortName(portName, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_SET_RENDERER_TARGET: {
            uint32_t target = data.ReadUint32();
            uint32_t lastTarget = data.ReadUint32();
            uint32_t sessionId = data.ReadUint32();
            int32_t targetUid = data.ReadInt32();
            uint32_t targetStreamId = data.ReadUint32();
            int32_t ret;
            ErrCode errCode = SetRendererTarget(target, lastTarget, sessionId, targetUid, targetStreamId, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_START_INJECTION: {
            uint32_t target = data.ReadUint32();
            int32_t ret;
            ErrCode errCode = StartInjection(target, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_REMOVE_ID_FOR_INJECTOR: {
            uint32_t sessionId = data.ReadUint32();
            ErrCode errCode = RemoveIdForInjector(sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_RELEASE_CAPTURE_INJECTOR: {
            ErrCode errCode = ReleaseCaptureInjector();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_REBUILD_CAPTURE_INJECTOR: {
            uint32_t sessionId = data.ReadUint32();
            ErrCode errCode = RebuildCaptureInjector(sessionId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_A2DP_OFFLOAD_GET_RENDER_POSITION: {
            uint32_t delayValue;
            uint64_t sendDataSize;
            uint32_t timeStamp;
            int32_t ret;
            ErrCode errCode = A2dpOffloadGetRenderPosition(delayValue, sendDataSize, timeStamp, ret);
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
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_ON_CHECK_ACTIVE_MUSIC_TIME: {
            std::string reason = Str16ToStr8(data.ReadString16());
            ErrCode errCode = OnCheckActiveMusicTime(reason);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_CAPTURE_CONCURRENT_CHECK: {
            uint32_t sessionID = data.ReadUint32();
            ErrCode errCode = CaptureConcurrentCheck(sessionID);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_GET_MODULE_NAME_BY_SESSION_ID: {
            uint32_t sessionID = data.ReadUint32();
            std::string name;
            ErrCode errCode = GetModuleNameBySessionId(sessionID, name);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteString16(Str8ToStr16(name))) {
                    HiLog::Error(LABEL, "Write [name] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_SET_CAPTURER_MUTE_HINT: {
            uint32_t sessionId = data.ReadUint32();
            bool mute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetCapturerMuteHint(sessionId, mute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_RECORD_BOOT_STATE_TIME: {
            int32_t state = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            int64_t curTime = data.ReadInt64();
            ErrCode errCode = RecordBootStateTime(state, uid, curTime);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_SESSION_STANDBY_STATUS: {
            uint32_t sessionId = data.ReadUint32();
            bool standbyStatus = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifySessionStandbyStatus(sessionId, standbyStatus);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_STREAM_STANDBY: {
            int32_t pid = data.ReadInt32();
            uint32_t streamId = data.ReadUint32();
            int32_t ret;
            ErrCode errCode = NotifyStreamStandby(pid, streamId, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_STREAM_STANDBY_RESUME: {
            int32_t pid = data.ReadInt32();
            uint32_t streamId = data.ReadUint32();
            int32_t ret;
            ErrCode errCode = NotifyStreamStandbyResume(pid, streamId, ret);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(ret)) {
                    HiLog::Error(LABEL, "Write [ret] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_IS_SUPPORT_INDEPENDENT_PIPE: {
            bool support;
            ErrCode errCode = IsSupportIndependentPipe(support);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(support ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [support] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_DEVICE_STATE_CHANGE: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            int32_t role = data.ReadInt32();
            bool isAvailable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifyDeviceStateChange(networkId, role, isAvailable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICoreServiceProviderIpcIpcCode::COMMAND_NOTIFY_SILENT_STATE_CHANGE: {
            uint32_t sessionId = data.ReadUint32();
            bool isSilent = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifySilentStateChange(sessionId, isSilent);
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
