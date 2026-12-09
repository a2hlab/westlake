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

#ifndef OHOS_AUDIOSTANDARD_STANDARDAUDIOPOLICYMANAGERLISTENERPROXY_H
#define OHOS_AUDIOSTANDARD_STANDARDAUDIOPOLICYMANAGERLISTENERPROXY_H

#include <iremote_proxy.h>
#include "istandard_audio_policy_manager_listener.h"

namespace OHOS {
namespace AudioStandard {

class StandardAudioPolicyManagerListenerProxy : public IRemoteProxy<IStandardAudioPolicyManagerListener> {
public:
    explicit StandardAudioPolicyManagerListenerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStandardAudioPolicyManagerListener>(remote)
    {}

    virtual ~StandardAudioPolicyManagerListenerProxy()
    {}

    ErrCode OnInterrupt(
        const InterruptEventInternal& interruptEvent) override;

    ErrCode OnRouteUpdate(
        uint32_t routeFlag,
        const std::string& networkId) override;

    ErrCode OnAvailableDeviceChange(
        uint32_t usage,
        const DeviceChangeAction& deviceChangeAction) override;

    ErrCode OnQueryClientType(
        const std::string& bundleName,
        uint32_t uid,
        bool& ret) override;

    ErrCode OnCheckClientInfo(
        const std::string& bundleName,
        int32_t& uid,
        int32_t pid,
        bool& ret) override;

    ErrCode OnCheckMediaControllerBundle(
        const std::string& bundleName,
        bool& ret) override;

    ErrCode OnQueryIsForceGetZoneDevice(
        const std::string& bundleName,
        bool& ret) override;

    ErrCode OnCheckVKBInfo(
        const std::string& bundleName,
        bool& isValid) override;

    ErrCode OnQueryAllowedPlayback(
        int32_t uid,
        int32_t pid,
        bool& ret) override;

    ErrCode OnBackgroundMute(
        int32_t uid) override;

    ErrCode OnQueryBundleNameIsInList(
        const std::string& bundleName,
        const std::string& listType,
        bool& ret) override;

    ErrCode OnQueryDeviceVolumeBehavior(
        VolumeBehavior& volumeBehavior) override;

    ErrCode OnQueryIsForceGetDevByVolumeType(
        const std::string& bundleName,
        bool& ret) override;

    ErrCode OnQueryUseSystemPreferredDeviceForVolume(
        const std::string& bundleName,
        bool& ret) override;

    ErrCode StartVoiceBroadcast(
        uint32_t sessionId,
        const std::string& cellularRecordPhoneNum) override;

private:
    static inline BrokerDelegator<StandardAudioPolicyManagerListenerProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_STANDARDAUDIOPOLICYMANAGERLISTENERPROXY_H

