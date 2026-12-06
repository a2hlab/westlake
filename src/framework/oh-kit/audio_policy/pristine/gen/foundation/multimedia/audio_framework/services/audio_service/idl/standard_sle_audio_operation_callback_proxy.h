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

#ifndef OHOS_AUDIOSTANDARD_STANDARDSLEAUDIOOPERATIONCALLBACKPROXY_H
#define OHOS_AUDIOSTANDARD_STANDARDSLEAUDIOOPERATIONCALLBACKPROXY_H

#include <iremote_proxy.h>
#include "istandard_sle_audio_operation_callback.h"

namespace OHOS {
namespace AudioStandard {

class StandardSleAudioOperationCallbackProxy : public IRemoteProxy<IStandardSleAudioOperationCallback> {
public:
    explicit StandardSleAudioOperationCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStandardSleAudioOperationCallback>(remote)
    {}

    virtual ~StandardSleAudioOperationCallbackProxy()
    {}

    ErrCode GetSleAudioDeviceList(
        std::vector<AudioDeviceDescriptor>& devices) override;

    ErrCode GetSleVirtualAudioDeviceList(
        std::vector<AudioDeviceDescriptor>& devices) override;

    ErrCode IsInBandRingOpen(
        const std::string& device,
        bool& ret) override;

    ErrCode GetSupportStreamType(
        const std::string& device,
        uint32_t& retType) override;

    ErrCode SetActiveSinkDevice(
        const std::string& device,
        uint32_t streamType,
        int32_t& ret) override;

    ErrCode StartPlaying(
        const std::string& device,
        uint32_t streamType,
        int32_t timeoutMs,
        int32_t& ret) override;

    ErrCode StopPlaying(
        const std::string& device,
        uint32_t streamType,
        int32_t& ret) override;

    ErrCode ConnectAllowedProfiles(
        const std::string& remoteAddr,
        int32_t& ret) override;

    ErrCode SetDeviceAbsVolume(
        const std::string& remoteAddr,
        uint32_t volume,
        uint32_t streamType,
        int32_t& ret) override;

    ErrCode SendUserSelection(
        const std::string& device,
        uint32_t sleStreamType,
        int32_t eventType,
        int32_t& ret) override;

    ErrCode GetRenderPosition(
        const std::string& device,
        uint32_t& delayValue) override;

    ErrCode GetDeviceProductId(
        const std::string& remoteAddr,
        std::string& productId) override;

    ErrCode IsAudioLoopbackSupported(
        const std::string& remoteAddr,
        bool& ret) override;

private:
    static inline BrokerDelegator<StandardSleAudioOperationCallbackProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_STANDARDSLEAUDIOOPERATIONCALLBACKPROXY_H

