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

#ifndef OHOS_AUDIOSTANDARD_STANDARDAUDIOSERVERMANAGERLISTENERPROXY_H
#define OHOS_AUDIOSTANDARD_STANDARDAUDIOSERVERMANAGERLISTENERPROXY_H

#include <iremote_proxy.h>
#include "istandard_audio_server_manager_listener.h"

namespace OHOS {
namespace AudioStandard {

class StandardAudioServerManagerListenerProxy : public IRemoteProxy<IStandardAudioServerManagerListener> {
public:
    explicit StandardAudioServerManagerListenerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStandardAudioServerManagerListener>(remote)
    {}

    virtual ~StandardAudioServerManagerListenerProxy()
    {}

    ErrCode OnAudioParameterChange(
        const std::string& networkId,
        int32_t key,
        const std::string& condition,
        const std::string& value) override;

    ErrCode OnCapturerState(
        bool isActive) override;

    ErrCode OnWakeupClose() override;

    ErrCode OnDataTransferStateChange(
        int32_t callbackId,
        const AudioRendererDataTransferStateChangeInfo& info) override;

    ErrCode OnHdiRouteStateChange(
        const std::string& networkId,
        bool enable) override;

    ErrCode OnMuteStateChange(
        int32_t callbackId,
        int32_t uid,
        uint32_t sessionId,
        bool isMuted) override;

private:
    static inline BrokerDelegator<StandardAudioServerManagerListenerProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_STANDARDAUDIOSERVERMANAGERLISTENERPROXY_H

