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

#ifndef OHOS_AUDIOSTANDARD_VADEVICECONTROLLERPROXY_H
#define OHOS_AUDIOSTANDARD_VADEVICECONTROLLERPROXY_H

#include <iremote_proxy.h>
#include "iv_a_device_controller.h"

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

class VADeviceControllerProxy : public IRemoteProxy<IVADeviceController> {
public:
    explicit VADeviceControllerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IVADeviceController>(remote)
    {}

    virtual ~VADeviceControllerProxy()
    {}

    ErrCode OpenInputStream(
        const VAAudioStreamProperty& prop,
        const VAInputStreamAttribute& attr,
        sptr<IRemoteObject>& inputStream) override;

    ErrCode GetParameters(
        const std::string& key,
        std::string& value) override;

    ErrCode SetParameters(
        const std::string& key,
        const std::string& value) override;

private:
    static inline BrokerDelegator<VADeviceControllerProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_VADEVICECONTROLLERPROXY_H

