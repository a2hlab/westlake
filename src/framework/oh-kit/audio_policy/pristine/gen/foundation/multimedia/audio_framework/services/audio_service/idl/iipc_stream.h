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

#ifndef OHOS_AUDIOSTANDARD_IIPCSTREAM_H
#define OHOS_AUDIOSTANDARD_IIPCSTREAM_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_info.h"
#include "hilog/log.h"
#include "oh_audio_buffer.h"

using OHOS::AudioStandard::OHAudioBuffer;
using OHOS::AudioStandard::AudioPlaybackCaptureConfig;
using OHOS::AudioStandard::OHAudioBufferBase;
using OHOS::AudioStandard::StaticBufferInfo;

namespace OHOS {
namespace AudioStandard {

enum class IIpcStreamIpcCode {
    COMMAND_REGISTER_STREAM_LISTENER = 0,
    COMMAND_RESOLVE_BUFFER,
    COMMAND_UPDATE_POSITION,
    COMMAND_GET_AUDIO_SESSION_I_D,
    COMMAND_START,
    COMMAND_PAUSE,
    COMMAND_STOP,
    COMMAND_RELEASE,
    COMMAND_FLUSH,
    COMMAND_DRAIN,
    COMMAND_UPDATE_PLAYBACK_CAPTURE_CONFIG,
    COMMAND_REQUEST_HANDLE_DATA,
    COMMAND_GET_AUDIO_TIME,
    COMMAND_GET_AUDIO_POSITION,
    COMMAND_GET_SPEED_POSITION,
    COMMAND_GET_LATENCY,
    COMMAND_SET_RATE,
    COMMAND_GET_RATE,
    COMMAND_SET_LOW_POWER_VOLUME,
    COMMAND_GET_LOW_POWER_VOLUME,
    COMMAND_SET_AUDIO_EFFECT_MODE,
    COMMAND_GET_AUDIO_EFFECT_MODE,
    COMMAND_SET_PRIVACY_TYPE,
    COMMAND_GET_PRIVACY_TYPE,
    COMMAND_SET_OFFLOAD_MODE,
    COMMAND_UNSET_OFFLOAD_MODE,
    COMMAND_GET_OFFLOAD_APPROXIMATELY_CACHE_TIME,
    COMMAND_UPDATE_SPATIALIZATION_STATE,
    COMMAND_GET_STREAM_MANAGER_TYPE,
    COMMAND_SET_SILENT_MODE_AND_MIX_WITH_OTHERS,
    COMMAND_SET_CLIENT_VOLUME,
    COMMAND_SET_LOUDNESS_GAIN,
    COMMAND_SET_MUTE,
    COMMAND_SET_MUTE_HINT,
    COMMAND_SET_DUCK_FACTOR,
    COMMAND_REGISTER_THREAD_PRIORITY,
    COMMAND_SET_DEFAULT_OUTPUT_DEVICE,
    COMMAND_SET_SOURCE_DURATION,
    COMMAND_SET_SPEED,
    COMMAND_SET_OFFLOAD_DATA_CALLBACK_STATE,
    COMMAND_RESOLVE_BUFFER_BASE_AND_GET_SERVER_SPAN_SIZE,
    COMMAND_SET_AUDIO_HAPTICS_SYNC_ID,
    COMMAND_SET_TARGET,
    COMMAND_SET_REBUILD_FLAG,
    COMMAND_SET_LOOP_TIMES,
    COMMAND_GET_LATENCY_WITH_FLAG,
    COMMAND_RESET_STATIC_PLAY_POSITION,
    COMMAND_SET_IN_MAIN_THREAD_STATE,
    COMMAND_CALCULATE_CACHE_COUNT,
    COMMAND_UPDATE_UNDERRUN_INFO,
    COMMAND_SET_PITCH,
};

class IIpcStream : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IIpcStream");

    virtual ErrCode RegisterStreamListener(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode ResolveBuffer(
        std::shared_ptr<OHAudioBuffer>& buffer) = 0;

    virtual ErrCode UpdatePosition() = 0;

    virtual ErrCode GetAudioSessionID(
        uint32_t& sessionId) = 0;

    virtual ErrCode Start(
        bool hasNoCallback) = 0;

    virtual ErrCode Pause() = 0;

    virtual ErrCode Stop() = 0;

    virtual ErrCode Release(
        bool isSwitchStream) = 0;

    virtual ErrCode Flush() = 0;

    virtual ErrCode Drain(
        bool stopFlag) = 0;

    virtual ErrCode UpdatePlaybackCaptureConfig(
        const AudioPlaybackCaptureConfig& config) = 0;

    virtual ErrCode RequestHandleData(
        uint64_t syncFramePts,
        uint32_t size) = 0;

    virtual ErrCode GetAudioTime(
        uint64_t& framePos,
        uint64_t& timestamp) = 0;

    virtual ErrCode GetAudioPosition(
        uint64_t& framePos,
        uint64_t& timestamp,
        uint64_t& latency,
        int32_t base) = 0;

    virtual ErrCode GetSpeedPosition(
        uint64_t& framePos,
        uint64_t& timestamp,
        uint64_t& latency,
        int32_t base) = 0;

    virtual ErrCode GetLatency(
        uint64_t& latency) = 0;

    virtual ErrCode SetRate(
        int32_t rate) = 0;

    virtual ErrCode GetRate(
        int32_t& rate) = 0;

    virtual ErrCode SetLowPowerVolume(
        float volume) = 0;

    virtual ErrCode GetLowPowerVolume(
        float& volume) = 0;

    virtual ErrCode SetAudioEffectMode(
        int32_t effectMode) = 0;

    virtual ErrCode GetAudioEffectMode(
        int32_t& effectMode) = 0;

    virtual ErrCode SetPrivacyType(
        int32_t privacyType) = 0;

    virtual ErrCode GetPrivacyType(
        int32_t& privacyType) = 0;

    virtual ErrCode SetOffloadMode(
        int32_t state,
        bool isAppBack) = 0;

    virtual ErrCode UnsetOffloadMode() = 0;

    virtual ErrCode GetOffloadApproximatelyCacheTime(
        uint64_t& timestamp,
        uint64_t& paWriteIndex,
        uint64_t& cacheTimeDsp,
        uint64_t& cacheTimePa) = 0;

    virtual ErrCode UpdateSpatializationState(
        bool spatializationEnabled,
        bool headTrackingEnabled) = 0;

    virtual ErrCode GetStreamManagerType() = 0;

    virtual ErrCode SetSilentModeAndMixWithOthers(
        bool on) = 0;

    virtual ErrCode SetClientVolume() = 0;

    virtual ErrCode SetLoudnessGain(
        float loudnessGain) = 0;

    virtual ErrCode SetMute(
        bool isMute) = 0;

    virtual ErrCode SetMuteHint(
        bool mute) = 0;

    virtual ErrCode SetDuckFactor(
        float duckFactor,
        uint32_t durationMs) = 0;

    virtual ErrCode RegisterThreadPriority(
        int32_t tid,
        const std::string& bundleName,
        uint32_t method,
        uint32_t threadPriority) = 0;

    virtual ErrCode SetDefaultOutputDevice(
        int32_t defaultOutputDevice,
        bool skipForce) = 0;

    virtual ErrCode SetSourceDuration(
        int64_t duration) = 0;

    virtual ErrCode SetSpeed(
        float speed) = 0;

    virtual ErrCode SetOffloadDataCallbackState(
        int32_t state) = 0;

    virtual ErrCode ResolveBufferBaseAndGetServerSpanSize(
        std::shared_ptr<OHAudioBufferBase>& buffer,
        uint32_t& spanSizeInFrame,
        uint64_t& engineTotalSizeInFrame) = 0;

    virtual ErrCode SetAudioHapticsSyncId(
        int32_t audioHapticsSyncId) = 0;

    virtual ErrCode SetTarget(
        int32_t target,
        int32_t targetUid,
        uint32_t targetStreamId,
        int32_t& ret) = 0;

    virtual ErrCode SetRebuildFlag() = 0;

    virtual ErrCode SetLoopTimes(
        int64_t bufferLoopTimes) = 0;

    virtual ErrCode GetLatencyWithFlag(
        uint64_t& latency,
        uint32_t flag) = 0;

    virtual ErrCode ResetStaticPlayPosition() = 0;

    virtual ErrCode SetInMainThreadState(
        bool isInMainThread) = 0;

    virtual ErrCode CalculateCacheCount(
        uint32_t cacheSizeInFrame,
        uint32_t& cacheCount) = 0;

    virtual ErrCode UpdateUnderrunInfo(
        uint32_t underrunInfoKey,
        int32_t underrunInfoVal) = 0;

    virtual ErrCode SetPitch(
        float pitch) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IIPCSTREAM_H

