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

#ifndef OHOS_AUDIOSTANDARD_VADEVICEBROKERPROXY_H
#define OHOS_AUDIOSTANDARD_VADEVICEBROKERPROXY_H

#include <iremote_proxy.h>
#include "iv_a_device_broker.h"

namespace OHOS {
namespace AudioStandard {

class VADeviceBrokerProxy : public IRemoteProxy<IVADeviceBroker> {
public:
    explicit VADeviceBrokerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IVADeviceBroker>(remote)
    {}

    virtual ~VADeviceBrokerProxy()
    {}

    ErrCode OnDevicesConnected(
        const VADevice& device,
        const sptr<IRemoteObject>& controller) override;

    ErrCode OnDevicesDisconnected(
        const VADevice& device) override;

    ErrCode SetAssociatedMacAddresses(
        const std::string& macAddress,
        bool isEnable) override;

    ErrCode SetNoiseReductionMode(
        const VADevice& device,
        int32_t noiseReductionMode) override;

private:
    static inline BrokerDelegator<VADeviceBrokerProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_VADEVICEBROKERPROXY_H

