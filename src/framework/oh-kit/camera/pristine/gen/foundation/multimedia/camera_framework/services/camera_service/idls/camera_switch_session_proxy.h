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

#ifndef OHOS_CAMERASTANDARD_CAMERASWITCHSESSIONPROXY_H
#define OHOS_CAMERASTANDARD_CAMERASWITCHSESSIONPROXY_H

#include <iremote_proxy.h>
#include "icamera_switch_session.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class CameraSwitchSessionProxy : public IRemoteProxy<ICameraSwitchSession> {
public:
    explicit CameraSwitchSessionProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<ICameraSwitchSession>(remote)
    {}

    virtual ~CameraSwitchSessionProxy()
    {}

    ErrCode SwitchCamera(
        const std::string& oriCameraId,
        const std::string& destCameraId) override;

    ErrCode SetCallback(
        const sptr<ICameraSwitchSessionCallback>& cameraSwitchCallback) override;

    ErrCode SwitchSetService(
        const sptr<ICameraDeviceService>& cameraDevice) override;

private:
    static inline BrokerDelegator<CameraSwitchSessionProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_CAMERASWITCHSESSIONPROXY_H

