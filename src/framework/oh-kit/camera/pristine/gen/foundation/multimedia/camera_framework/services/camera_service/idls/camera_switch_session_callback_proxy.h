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

#ifndef OHOS_CAMERASTANDARD_CAMERASWITCHSESSIONCALLBACKPROXY_H
#define OHOS_CAMERASTANDARD_CAMERASWITCHSESSIONCALLBACKPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "icamera_switch_session_callback.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class CameraSwitchSessionCallbackProxy : public IRemoteProxy<ICameraSwitchSessionCallback> {
public:
    explicit CameraSwitchSessionCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<ICameraSwitchSessionCallback>(remote)
    {}

    virtual ~CameraSwitchSessionCallbackProxy()
    {}

    ErrCode OnCameraActive(
        const std::string& cameraId,
        bool isRegisterCameraSwitchCallback,
        const CaptureSessionInfo& sessionInfo) override;

    ErrCode OnCameraUnactive(
        const std::string& cameraId) override;

    ErrCode OnCameraSwitch(
        const std::string& oriCameraId,
        const std::string& destCameraId,
        bool status) override;

private:
    static inline BrokerDelegator<CameraSwitchSessionCallbackProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_CAMERASWITCHSESSIONCALLBACKPROXY_H

