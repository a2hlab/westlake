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

#ifndef OHOS_CAMERASTANDARD_CONTROLCENTEREFFECTSTATUSCALLBACKPROXY_H
#define OHOS_CAMERASTANDARD_CONTROLCENTEREFFECTSTATUSCALLBACKPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "icontrol_center_effect_status_callback.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class ControlCenterEffectStatusCallbackProxy : public IRemoteProxy<IControlCenterEffectStatusCallback> {
public:
    explicit ControlCenterEffectStatusCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IControlCenterEffectStatusCallback>(remote)
    {}

    virtual ~ControlCenterEffectStatusCallbackProxy()
    {}

    ErrCode OnControlCenterEffectStatusChanged(
        const ControlCenterStatusInfo& statusInfo) override;

private:
    static inline BrokerDelegator<ControlCenterEffectStatusCallbackProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_CONTROLCENTEREFFECTSTATUSCALLBACKPROXY_H

