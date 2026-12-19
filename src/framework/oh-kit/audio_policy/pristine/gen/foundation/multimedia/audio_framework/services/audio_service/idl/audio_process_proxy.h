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

#ifndef OHOS_AUDIOSTANDARD_AUDIOPROCESSPROXY_H
#define OHOS_AUDIOSTANDARD_AUDIOPROCESSPROXY_H

#include <iremote_proxy.h>
#include "iaudio_process.h"

namespace OHOS {
namespace AudioStandard {

class AudioProcessProxy : public IRemoteProxy<IAudioProcess> {
public:
    explicit AudioProcessProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IAudioProcess>(remote)
    {}

    virtual ~AudioProcessProxy()
    {}

    ErrCode ResolveBufferBaseAndGetServerSpanSize(
        std::shared_ptr<OHAudioBufferBase>& buffer,
        uint32_t& spanSizeInFrame) override;

    ErrCode GetSessionId(
        uint32_t& sessionId) override;

    ErrCode Start() override;

    ErrCode Pause(
        bool isFlush) override;

    ErrCode Resume() override;

    ErrCode Stop(
        int32_t stage) override;

    ErrCode RequestHandleInfo() override;

    ErrCode RequestHandleInfoAsync() override;

    ErrCode Release(
        bool isSwitchStream) override;

    ErrCode RegisterProcessCb(
        const sptr<IRemoteObject>& object) override;

    ErrCode RegisterThreadPriority(
        int32_t tid,
        const std::string& bundleName,
        uint32_t method,
        uint32_t threadPriority) override;

    ErrCode SetDefaultOutputDevice(
        int32_t defaultOutputDevice,
        bool skipForce) override;

    ErrCode SetSilentModeAndMixWithOthers(
        bool on) override;

    ErrCode SetSourceDuration(
        int64_t duration) override;

    ErrCode SetUnderrunCount(
        uint32_t underrunCnt) override;

    ErrCode SaveAdjustStreamVolumeInfo(
        float volume,
        uint32_t sessionId,
        const std::string& adjustTime,
        uint32_t code) override;

    ErrCode SetRebuildFlag() override;

    ErrCode GetServerKeepRunning(
        bool& keepRunning) override;

    ErrCode SetAudioHapticsSyncId(
        int32_t audioHapticsSyncId) override;

    ErrCode SetLoopTimes(
        int64_t bufferLoopTimes) override;

    ErrCode SetStaticRenderRate(
        uint32_t renderRate) override;

    ErrCode ResetStaticPlayPosition() override;

    ErrCode SetMuteHint(
        bool mute) override;

    ErrCode UpdateUnderrunInfo(
        uint32_t underrunInfoKey,
        int32_t underrunInfoVal) override;

    ErrCode SetStaticPitch(
        float pitch) override;

private:
    static inline BrokerDelegator<AudioProcessProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_AUDIOPROCESSPROXY_H

