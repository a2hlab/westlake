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

#ifndef OHOS_CAMERASTANDARD_STREAMREPEATCALLBACKPROXY_H
#define OHOS_CAMERASTANDARD_STREAMREPEATCALLBACKPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "istream_repeat_callback.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class StreamRepeatCallbackProxy : public IRemoteProxy<IStreamRepeatCallback> {
public:
    explicit StreamRepeatCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStreamRepeatCallback>(remote)
    {}

    virtual ~StreamRepeatCallbackProxy()
    {}

    ErrCode OnFrameStarted() override;

    ErrCode OnFrameEnded(
        int32_t frameCount) override;

    ErrCode OnFrameError(
        int32_t errorCode) override;

    ErrCode OnSketchStatusChanged(
        SketchStatus status) override;

    ErrCode OnDeferredVideoEnhancementInfo(
        const CaptureEndedInfoExt& captureEndedInfo) override;

    ErrCode OnFramePaused() override;

    ErrCode OnFrameResumed() override;

private:
    static inline BrokerDelegator<StreamRepeatCallbackProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_STREAMREPEATCALLBACKPROXY_H

