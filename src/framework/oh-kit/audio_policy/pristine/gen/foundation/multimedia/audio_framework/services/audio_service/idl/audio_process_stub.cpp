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

#include "audio_process_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t AudioProcessStub::OnRemoteRequest(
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
    switch (static_cast<IAudioProcessIpcCode>(code)) {
        case IAudioProcessIpcCode::COMMAND_RESOLVE_BUFFER_BASE_AND_GET_SERVER_SPAN_SIZE: {
            std::shared_ptr<OHAudioBufferBase> buffer;
            uint32_t spanSizeInFrame;
            ErrCode errCode = ResolveBufferBaseAndGetServerSpanSize(buffer, spanSizeInFrame);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(buffer.get())) {
                    HiLog::Error(LABEL, "Write [buffer] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint32(spanSizeInFrame)) {
                    HiLog::Error(LABEL, "Write [spanSizeInFrame] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_GET_SESSION_ID: {
            uint32_t sessionId;
            ErrCode errCode = GetSessionId(sessionId);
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
        case IAudioProcessIpcCode::COMMAND_START: {
            ErrCode errCode = Start();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_PAUSE: {
            bool isFlush = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = Pause(isFlush);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_RESUME: {
            ErrCode errCode = Resume();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_STOP: {
            int32_t stage = data.ReadInt32();
            ErrCode errCode = Stop(stage);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_REQUEST_HANDLE_INFO: {
            ErrCode errCode = RequestHandleInfo();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_REQUEST_HANDLE_INFO_ASYNC: {
            ErrCode errCode = RequestHandleInfoAsync();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_RELEASE: {
            bool isSwitchStream = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = Release(isSwitchStream);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_REGISTER_PROCESS_CB: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterProcessCb(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_REGISTER_THREAD_PRIORITY: {
            int32_t tid = data.ReadInt32();
            std::string bundleName = Str16ToStr8(data.ReadString16());
            uint32_t method = data.ReadUint32();
            uint32_t threadPriority = data.ReadUint32();
            ErrCode errCode = RegisterThreadPriority(tid, bundleName, method, threadPriority);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_DEFAULT_OUTPUT_DEVICE: {
            int32_t defaultOutputDevice = data.ReadInt32();
            bool skipForce = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetDefaultOutputDevice(defaultOutputDevice, skipForce);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_SILENT_MODE_AND_MIX_WITH_OTHERS: {
            bool on = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetSilentModeAndMixWithOthers(on);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_SOURCE_DURATION: {
            int64_t duration = data.ReadInt64();
            ErrCode errCode = SetSourceDuration(duration);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_UNDERRUN_COUNT: {
            uint32_t underrunCnt = data.ReadUint32();
            ErrCode errCode = SetUnderrunCount(underrunCnt);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SAVE_ADJUST_STREAM_VOLUME_INFO: {
            float volume = data.ReadFloat();
            uint32_t sessionId = data.ReadUint32();
            std::string adjustTime = Str16ToStr8(data.ReadString16());
            uint32_t code = data.ReadUint32();
            ErrCode errCode = SaveAdjustStreamVolumeInfo(volume, sessionId, adjustTime, code);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_REBUILD_FLAG: {
            ErrCode errCode = SetRebuildFlag();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_GET_SERVER_KEEP_RUNNING: {
            bool keepRunning;
            ErrCode errCode = GetServerKeepRunning(keepRunning);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(keepRunning ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [keepRunning] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_AUDIO_HAPTICS_SYNC_ID: {
            int32_t audioHapticsSyncId = data.ReadInt32();
            ErrCode errCode = SetAudioHapticsSyncId(audioHapticsSyncId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_LOOP_TIMES: {
            int64_t bufferLoopTimes = data.ReadInt64();
            ErrCode errCode = SetLoopTimes(bufferLoopTimes);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_STATIC_RENDER_RATE: {
            uint32_t renderRate = data.ReadUint32();
            ErrCode errCode = SetStaticRenderRate(renderRate);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_RESET_STATIC_PLAY_POSITION: {
            ErrCode errCode = ResetStaticPlayPosition();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_MUTE_HINT: {
            bool mute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMuteHint(mute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_UPDATE_UNDERRUN_INFO: {
            uint32_t underrunInfoKey = data.ReadUint32();
            int32_t underrunInfoVal = data.ReadInt32();
            ErrCode errCode = UpdateUnderrunInfo(underrunInfoKey, underrunInfoVal);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAudioProcessIpcCode::COMMAND_SET_STATIC_PITCH: {
            float pitch = data.ReadFloat();
            ErrCode errCode = SetStaticPitch(pitch);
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
