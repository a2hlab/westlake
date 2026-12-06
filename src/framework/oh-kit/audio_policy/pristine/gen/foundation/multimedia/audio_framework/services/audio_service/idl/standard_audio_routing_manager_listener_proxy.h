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

#ifndef OHOS_AUDIOSTANDARD_STANDARDAUDIOROUTINGMANAGERLISTENERPROXY_H
#define OHOS_AUDIOSTANDARD_STANDARDAUDIOROUTINGMANAGERLISTENERPROXY_H

#include <iremote_proxy.h>
#include "istandard_audio_routing_manager_listener.h"

namespace OHOS {
namespace AudioStandard {

class StandardAudioRoutingManagerListenerProxy : public IRemoteProxy<IStandardAudioRoutingManagerListener> {
public:
    explicit StandardAudioRoutingManagerListenerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStandardAudioRoutingManagerListener>(remote)
    {}

    virtual ~StandardAudioRoutingManagerListenerProxy()
    {}

    ErrCode OnDistributedRoutingRoleChange(
        const std::shared_ptr<AudioDeviceDescriptor>& descriptor,
        int32_t type) override;

    ErrCode OnAudioOutputDeviceRefined(
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
        const FetchDeviceInfo& fetchDeviceInfo) override;

    ErrCode OnAudioInputDeviceRefined(
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
        int32_t routerType,
        int32_t sourceType,
        int32_t clientUid,
        int32_t audioPipeType) override;

    ErrCode GetSplitInfoRefined(
        std::string& splitInfo) override;

    ErrCode OnDistributedOutputChange(
        bool isRemote) override;

    ErrCode OnAudioDupDeviceRefined(
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& descs,
        const FetchDeviceInfo& fetchDeviceInfo) override;

    ErrCode OnDistributedServiceOnline() override;

    ErrCode SetSplitModeReadyRefined() override;

private:
    static inline BrokerDelegator<StandardAudioRoutingManagerListenerProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_STANDARDAUDIOROUTINGMANAGERLISTENERPROXY_H

