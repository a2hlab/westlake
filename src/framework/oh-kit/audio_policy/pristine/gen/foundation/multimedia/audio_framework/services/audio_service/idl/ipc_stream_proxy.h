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

#ifndef OHOS_AUDIOSTANDARD_IPCSTREAMPROXY_H
#define OHOS_AUDIOSTANDARD_IPCSTREAMPROXY_H

#include <iremote_proxy.h>
#include "iipc_stream.h"

namespace OHOS {
namespace AudioStandard {

class IpcStreamProxy : public IRemoteProxy<IIpcStream> {
public:
    explicit IpcStreamProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IIpcStream>(remote)
    {}

    virtual ~IpcStreamProxy()
    {}

    ErrCode RegisterStreamListener(
        const sptr<IRemoteObject>& object) override;

    ErrCode ResolveBuffer(
        std::shared_ptr<OHAudioBuffer>& buffer) override;

    ErrCode UpdatePosition() override;

    ErrCode GetAudioSessionID(
        uint32_t& sessionId) override;

    ErrCode Start(
        bool hasNoCallback) override;

    ErrCode Pause() override;

    ErrCode Stop() override;

    ErrCode Release(
        bool isSwitchStream) override;

    ErrCode Flush() override;

    ErrCode Drain(
        bool stopFlag) override;

    ErrCode UpdatePlaybackCaptureConfig(
        const AudioPlaybackCaptureConfig& config) override;

    ErrCode RequestHandleData(
        uint64_t syncFramePts,
        uint32_t size) override;

    ErrCode GetAudioTime(
        uint64_t& framePos,
        uint64_t& timestamp) override;

    ErrCode GetAudioPosition(
        uint64_t& framePos,
        uint64_t& timestamp,
        uint64_t& latency,
        int32_t base) override;

    ErrCode GetSpeedPosition(
        uint64_t& framePos,
        uint64_t& timestamp,
        uint64_t& latency,
        int32_t base) override;

    ErrCode GetLatency(
        uint64_t& latency) override;

    ErrCode SetRate(
        int32_t rate) override;

    ErrCode GetRate(
        int32_t& rate) override;

    ErrCode SetLowPowerVolume(
        float volume) override;

    ErrCode GetLowPowerVolume(
        float& volume) override;

    ErrCode SetAudioEffectMode(
        int32_t effectMode) override;

    ErrCode GetAudioEffectMode(
        int32_t& effectMode) override;

    ErrCode SetPrivacyType(
        int32_t privacyType) override;

    ErrCode GetPrivacyType(
        int32_t& privacyType) override;

    ErrCode SetOffloadMode(
        int32_t state,
        bool isAppBack) override;

    ErrCode UnsetOffloadMode() override;

    ErrCode GetOffloadApproximatelyCacheTime(
        uint64_t& timestamp,
        uint64_t& paWriteIndex,
        uint64_t& cacheTimeDsp,
        uint64_t& cacheTimePa) override;

    ErrCode UpdateSpatializationState(
        bool spatializationEnabled,
        bool headTrackingEnabled) override;

    ErrCode GetStreamManagerType() override;

    ErrCode SetSilentModeAndMixWithOthers(
        bool on) override;

    ErrCode SetClientVolume() override;

    ErrCode SetLoudnessGain(
        float loudnessGain) override;

    ErrCode SetMute(
        bool isMute) override;

    ErrCode SetMuteHint(
        bool mute) override;

    ErrCode SetDuckFactor(
        float duckFactor,
        uint32_t durationMs) override;

    ErrCode RegisterThreadPriority(
        int32_t tid,
        const std::string& bundleName,
        uint32_t method,
        uint32_t threadPriority) override;

    ErrCode SetDefaultOutputDevice(
        int32_t defaultOutputDevice,
        bool skipForce) override;

    ErrCode SetSourceDuration(
        int64_t duration) override;

    ErrCode SetSpeed(
        float speed) override;

    ErrCode SetOffloadDataCallbackState(
        int32_t state) override;

    ErrCode ResolveBufferBaseAndGetServerSpanSize(
        std::shared_ptr<OHAudioBufferBase>& buffer,
        uint32_t& spanSizeInFrame,
        uint64_t& engineTotalSizeInFrame) override;

    ErrCode SetAudioHapticsSyncId(
        int32_t audioHapticsSyncId) override;

    ErrCode SetTarget(
        int32_t target,
        int32_t targetUid,
        uint32_t targetStreamId,
        int32_t& ret) override;

    ErrCode SetRebuildFlag() override;

    ErrCode SetLoopTimes(
        int64_t bufferLoopTimes) override;

    ErrCode GetLatencyWithFlag(
        uint64_t& latency,
        uint32_t flag) override;

    ErrCode ResetStaticPlayPosition() override;

    ErrCode SetInMainThreadState(
        bool isInMainThread) override;

    ErrCode CalculateCacheCount(
        uint32_t cacheSizeInFrame,
        uint32_t& cacheCount) override;

    ErrCode UpdateUnderrunInfo(
        uint32_t underrunInfoKey,
        int32_t underrunInfoVal) override;

    ErrCode SetPitch(
        float pitch) override;

private:
    static inline BrokerDelegator<IpcStreamProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IPCSTREAMPROXY_H

