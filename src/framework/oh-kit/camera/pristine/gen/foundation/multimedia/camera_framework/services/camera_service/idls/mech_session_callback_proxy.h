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

#ifndef OHOS_CAMERASTANDARD_MECHSESSIONCALLBACKPROXY_H
#define OHOS_CAMERASTANDARD_MECHSESSIONCALLBACKPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "imech_session_callback.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class MechSessionCallbackProxy : public IRemoteProxy<IMechSessionCallback> {
public:
    explicit MechSessionCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IMechSessionCallback>(remote)
    {}

    virtual ~MechSessionCallbackProxy()
    {}

    ErrCode OnFocusTrackingInfo(
        int32_t streamId,
        bool isNeedMirror,
        bool isNeedFlip,
        const std::shared_ptr<CameraMetadata>& results) override;

    ErrCode OnCaptureSessionConfiged(
        const CaptureSessionInfo& captureSessionInfo) override;

    ErrCode OnZoomInfoChange(
        int32_t sessionid,
        const ZoomInfo& zoomInfo) override;

    ErrCode OnSessionStatusChange(
        int32_t sessionid,
        bool status) override;

    ErrCode OnMetadataInfo(
        const std::shared_ptr<CameraMetadata>& results) override;

private:
    static inline BrokerDelegator<MechSessionCallbackProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_MECHSESSIONCALLBACKPROXY_H

