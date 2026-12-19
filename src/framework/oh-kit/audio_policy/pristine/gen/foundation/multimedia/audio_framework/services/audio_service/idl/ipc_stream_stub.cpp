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

#include "ipc_stream_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t IpcStreamStub::OnRemoteRequest(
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
    switch (static_cast<IIpcStreamIpcCode>(code)) {
        case IIpcStreamIpcCode::COMMAND_REGISTER_STREAM_LISTENER: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterStreamListener(object);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_RESOLVE_BUFFER: {
            std::shared_ptr<OHAudioBuffer> buffer;
            ErrCode errCode = ResolveBuffer(buffer);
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
        case IIpcStreamIpcCode::COMMAND_UPDATE_POSITION: {
            ErrCode errCode = UpdatePosition();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_AUDIO_SESSION_I_D: {
            uint32_t sessionId;
            ErrCode errCode = GetAudioSessionID(sessionId);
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
        case IIpcStreamIpcCode::COMMAND_START: {
            bool hasNoCallback = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = Start(hasNoCallback);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_PAUSE: {
            ErrCode errCode = Pause();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_STOP: {
            ErrCode errCode = Stop();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_RELEASE: {
            bool isSwitchStream = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = Release(isSwitchStream);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_FLUSH: {
            ErrCode errCode = Flush();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_DRAIN: {
            bool stopFlag = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = Drain(stopFlag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_UPDATE_PLAYBACK_CAPTURE_CONFIG: {
            std::unique_ptr<AudioPlaybackCaptureConfig> config(data.ReadParcelable<AudioPlaybackCaptureConfig>());
            if (!config) {
                HiLog::Error(LABEL, "Read [AudioPlaybackCaptureConfig] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdatePlaybackCaptureConfig(*config);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_REQUEST_HANDLE_DATA: {
            uint64_t syncFramePts = data.ReadUint64();
            uint32_t size = data.ReadUint32();
            ErrCode errCode = RequestHandleData(syncFramePts, size);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_AUDIO_TIME: {
            uint64_t framePos;
            uint64_t timestamp;
            ErrCode errCode = GetAudioTime(framePos, timestamp);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(framePos)) {
                    HiLog::Error(LABEL, "Write [framePos] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(timestamp)) {
                    HiLog::Error(LABEL, "Write [timestamp] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_AUDIO_POSITION: {
            uint64_t framePos;
            uint64_t timestamp;
            uint64_t latency;
            int32_t base = data.ReadInt32();
            ErrCode errCode = GetAudioPosition(framePos, timestamp, latency, base);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(framePos)) {
                    HiLog::Error(LABEL, "Write [framePos] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(timestamp)) {
                    HiLog::Error(LABEL, "Write [timestamp] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(latency)) {
                    HiLog::Error(LABEL, "Write [latency] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_SPEED_POSITION: {
            uint64_t framePos;
            uint64_t timestamp;
            uint64_t latency;
            int32_t base = data.ReadInt32();
            ErrCode errCode = GetSpeedPosition(framePos, timestamp, latency, base);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(framePos)) {
                    HiLog::Error(LABEL, "Write [framePos] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(timestamp)) {
                    HiLog::Error(LABEL, "Write [timestamp] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(latency)) {
                    HiLog::Error(LABEL, "Write [latency] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_LATENCY: {
            uint64_t latency;
            ErrCode errCode = GetLatency(latency);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(latency)) {
                    HiLog::Error(LABEL, "Write [latency] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_RATE: {
            int32_t rate = data.ReadInt32();
            ErrCode errCode = SetRate(rate);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_RATE: {
            int32_t rate;
            ErrCode errCode = GetRate(rate);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(rate)) {
                    HiLog::Error(LABEL, "Write [rate] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_LOW_POWER_VOLUME: {
            float volume = data.ReadFloat();
            ErrCode errCode = SetLowPowerVolume(volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_LOW_POWER_VOLUME: {
            float volume;
            ErrCode errCode = GetLowPowerVolume(volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(volume)) {
                    HiLog::Error(LABEL, "Write [volume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_AUDIO_EFFECT_MODE: {
            int32_t effectMode = data.ReadInt32();
            ErrCode errCode = SetAudioEffectMode(effectMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_AUDIO_EFFECT_MODE: {
            int32_t effectMode;
            ErrCode errCode = GetAudioEffectMode(effectMode);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(effectMode)) {
                    HiLog::Error(LABEL, "Write [effectMode] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_PRIVACY_TYPE: {
            int32_t privacyType = data.ReadInt32();
            ErrCode errCode = SetPrivacyType(privacyType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_PRIVACY_TYPE: {
            int32_t privacyType;
            ErrCode errCode = GetPrivacyType(privacyType);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(privacyType)) {
                    HiLog::Error(LABEL, "Write [privacyType] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_OFFLOAD_MODE: {
            int32_t state = data.ReadInt32();
            bool isAppBack = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetOffloadMode(state, isAppBack);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_UNSET_OFFLOAD_MODE: {
            ErrCode errCode = UnsetOffloadMode();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_OFFLOAD_APPROXIMATELY_CACHE_TIME: {
            uint64_t timestamp;
            uint64_t paWriteIndex;
            uint64_t cacheTimeDsp;
            uint64_t cacheTimePa;
            ErrCode errCode = GetOffloadApproximatelyCacheTime(timestamp, paWriteIndex, cacheTimeDsp, cacheTimePa);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(timestamp)) {
                    HiLog::Error(LABEL, "Write [timestamp] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(paWriteIndex)) {
                    HiLog::Error(LABEL, "Write [paWriteIndex] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(cacheTimeDsp)) {
                    HiLog::Error(LABEL, "Write [cacheTimeDsp] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(cacheTimePa)) {
                    HiLog::Error(LABEL, "Write [cacheTimePa] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_UPDATE_SPATIALIZATION_STATE: {
            bool spatializationEnabled = data.ReadInt32() == 1 ? true : false;
            bool headTrackingEnabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = UpdateSpatializationState(spatializationEnabled, headTrackingEnabled);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_STREAM_MANAGER_TYPE: {
            ErrCode errCode = GetStreamManagerType();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_SILENT_MODE_AND_MIX_WITH_OTHERS: {
            bool on = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetSilentModeAndMixWithOthers(on);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_CLIENT_VOLUME: {
            ErrCode errCode = SetClientVolume();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_LOUDNESS_GAIN: {
            float loudnessGain = data.ReadFloat();
            ErrCode errCode = SetLoudnessGain(loudnessGain);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_MUTE: {
            bool isMute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMute(isMute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_MUTE_HINT: {
            bool mute = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMuteHint(mute);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_DUCK_FACTOR: {
            float duckFactor = data.ReadFloat();
            uint32_t durationMs = data.ReadUint32();
            ErrCode errCode = SetDuckFactor(duckFactor, durationMs);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_REGISTER_THREAD_PRIORITY: {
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
        case IIpcStreamIpcCode::COMMAND_SET_DEFAULT_OUTPUT_DEVICE: {
            int32_t defaultOutputDevice = data.ReadInt32();
            bool skipForce = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetDefaultOutputDevice(defaultOutputDevice, skipForce);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_SOURCE_DURATION: {
            int64_t duration = data.ReadInt64();
            ErrCode errCode = SetSourceDuration(duration);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_SPEED: {
            float speed = data.ReadFloat();
            ErrCode errCode = SetSpeed(speed);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_OFFLOAD_DATA_CALLBACK_STATE: {
            int32_t state = data.ReadInt32();
            ErrCode errCode = SetOffloadDataCallbackState(state);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_RESOLVE_BUFFER_BASE_AND_GET_SERVER_SPAN_SIZE: {
            std::shared_ptr<OHAudioBufferBase> buffer;
            uint32_t spanSizeInFrame;
            uint64_t engineTotalSizeInFrame;
            ErrCode errCode = ResolveBufferBaseAndGetServerSpanSize(buffer, spanSizeInFrame, engineTotalSizeInFrame);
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
                if (!reply.WriteUint64(engineTotalSizeInFrame)) {
                    HiLog::Error(LABEL, "Write [engineTotalSizeInFrame] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_AUDIO_HAPTICS_SYNC_ID: {
            int32_t audioHapticsSyncId = data.ReadInt32();
            ErrCode errCode = SetAudioHapticsSyncId(audioHapticsSyncId);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_TARGET: {
            int32_t target = data.ReadInt32();
            int32_t targetUid = data.ReadInt32();
            uint32_t targetStreamId = data.ReadUint32();
            int32_t ret;
            ErrCode errCode = SetTarget(target, targetUid, targetStreamId, ret);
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
        case IIpcStreamIpcCode::COMMAND_SET_REBUILD_FLAG: {
            ErrCode errCode = SetRebuildFlag();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_LOOP_TIMES: {
            int64_t bufferLoopTimes = data.ReadInt64();
            ErrCode errCode = SetLoopTimes(bufferLoopTimes);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_GET_LATENCY_WITH_FLAG: {
            uint64_t latency;
            uint32_t flag = data.ReadUint32();
            ErrCode errCode = GetLatencyWithFlag(latency, flag);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(latency)) {
                    HiLog::Error(LABEL, "Write [latency] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_RESET_STATIC_PLAY_POSITION: {
            ErrCode errCode = ResetStaticPlayPosition();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_IN_MAIN_THREAD_STATE: {
            bool isInMainThread = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetInMainThreadState(isInMainThread);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_CALCULATE_CACHE_COUNT: {
            uint32_t cacheSizeInFrame = data.ReadUint32();
            uint32_t cacheCount;
            ErrCode errCode = CalculateCacheCount(cacheSizeInFrame, cacheCount);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint32(cacheCount)) {
                    HiLog::Error(LABEL, "Write [cacheCount] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_UPDATE_UNDERRUN_INFO: {
            uint32_t underrunInfoKey = data.ReadUint32();
            int32_t underrunInfoVal = data.ReadInt32();
            ErrCode errCode = UpdateUnderrunInfo(underrunInfoKey, underrunInfoVal);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamIpcCode::COMMAND_SET_PITCH: {
            float pitch = data.ReadFloat();
            ErrCode errCode = SetPitch(pitch);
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
