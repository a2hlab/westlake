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

#ifndef OHOS_AUDIOSTANDARD_STANDARDAUDIOZONECLIENTPROXY_H
#define OHOS_AUDIOSTANDARD_STANDARDAUDIOZONECLIENTPROXY_H

#include <iremote_proxy.h>
#include "istandard_audio_zone_client.h"

namespace OHOS {
namespace AudioStandard {

class StandardAudioZoneClientProxy : public IRemoteProxy<IStandardAudioZoneClient> {
public:
    explicit StandardAudioZoneClientProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStandardAudioZoneClient>(remote)
    {}

    virtual ~StandardAudioZoneClientProxy()
    {}

    ErrCode OnAudioZoneAdd(
        const AudioZoneDescriptor& zoneDescriptor) override;

    ErrCode OnAudioZoneRemove(
        int32_t zoneId) override;

    ErrCode OnAudioZoneChange(
        int32_t zoneId,
        const AudioZoneDescriptor& zoneDescriptor,
        int32_t reason) override;

    ErrCode OnInterruptEvent(
        int32_t zoneId,
        const std::vector<std::map<AudioInterrupt, int32_t>>& ipcInterrupts,
        int32_t reason) override;

    ErrCode OnInterruptEvent(
        int32_t zoneId,
        const std::string& deviceTag,
        const std::vector<std::map<AudioInterrupt, int32_t>>& ipcInterrupts,
        int32_t reason) override;

    ErrCode SetSystemVolume(
        int32_t zoneId,
        int32_t deviceType,
        int32_t volumeType,
        int32_t volumeLevel,
        int32_t volumeDegree,
        int32_t volumeFlag) override;

    ErrCode GetSystemVolume(
        int32_t zoneId,
        int32_t deviceType,
        int32_t volumeType,
        int32_t& outVolume) override;

    ErrCode GetSystemVolumeDegree(
        int32_t zoneId,
        int32_t deviceType,
        int32_t volumeType,
        int32_t& outVolume) override;

private:
    static inline BrokerDelegator<StandardAudioZoneClientProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_STANDARDAUDIOZONECLIENTPROXY_H

