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

#ifndef OHOS_CAMERASTANDARD_PRESSURESTATUSCALLBACKPROXY_H
#define OHOS_CAMERASTANDARD_PRESSURESTATUSCALLBACKPROXY_H

#include <iremote_proxy.h>
#include "ipressure_status_callback.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class PressureStatusCallbackProxy : public IRemoteProxy<IPressureStatusCallback> {
public:
    explicit PressureStatusCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IPressureStatusCallback>(remote)
    {}

    virtual ~PressureStatusCallbackProxy()
    {}

    ErrCode OnPressureStatusChanged(
        PressureStatus status) override;

private:
    static inline BrokerDelegator<PressureStatusCallbackProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_PRESSURESTATUSCALLBACKPROXY_H

